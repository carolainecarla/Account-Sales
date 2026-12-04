"""Integração com o ReceitanetBX.

Dois modos, escolhidos por FRA_RECEITANET_MODE:

``service`` — ReceitanetBX-Serviço (web service local). O certificado e a senha são
configurados no próprio serviço (manual oficial do serviço). Este cliente cria um
pedido de download, acompanha a situação e baixa os arquivos. As rotas e nomes de
campos são configuráveis porque devem seguir o documento oficial "Interface do web
service do serviço de download do ReceitanetBX" — os padrões aqui são um ponto de
partida e PRECISAM ser conferidos com esse documento na PoC.
Se o pedido ainda estiver em processamento ao fim do tempo de espera, levantamos
``FetchPending`` com o id do pedido: a próxima tentativa retoma o mesmo pedido em vez
de criar outro (idempotência).

``dropfolder`` — o ReceitanetBX (desktop ou serviço) grava os downloads numa pasta;
``DropFolderIngestor`` identifica cada arquivo pelo registro |0000| e o associa à
empresa/obrigação/período. Funciona independentemente da API e é o caminho mais
robusto para começar.
"""

from __future__ import annotations

import hashlib
import shutil
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from ..domain import FileKind, Obligation, Period
from ..security.vault import CertificateMaterial
from .base import (
    CompanyRef,
    FetchedFile,
    FetchOutcome,
    FetchPending,
    PermanentSourceError,
    RateLimiter,
    TransientSourceError,
)
from .sped_parser import NotASpedFile, SpedIdentity, identify, iter_sped_members

_DONE = {"CONCLUIDO", "CONCLUÍDO", "DISPONIVEL", "DISPONÍVEL", "FINALIZADO"}
_EMPTY = {"SEM_ARQUIVOS", "NAO_ENCONTRADO", "NÃO_ENCONTRADO", "NENHUM_ARQUIVO"}
_ERROR = {"ERRO", "FALHA", "CANCELADO"}


def _kind_for(name: str) -> FileKind:
    lower = name.lower()
    if lower.endswith(".rec") or "recibo" in lower or lower.endswith(".pdf"):
        return FileKind.RECIBO
    return FileKind.ESCRITURACAO


class ReceitanetServiceGateway:
    name = "receitanet-service"
    requires_certificate = False  # o certificado é configurado no próprio serviço

    def __init__(
        self,
        base_url: str,
        paths: dict[str, str],
        systems: dict[str, str],
        poll_seconds: float = 5.0,
        poll_timeout: float = 120.0,
        rate_limiter: RateLimiter | None = None,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = httpx.Client(base_url=base_url.rstrip("/"), timeout=60, transport=transport)
        self._paths = paths
        self._systems = systems
        self._poll = poll_seconds
        self._timeout = poll_timeout
        self._rl = rate_limiter or RateLimiter(0)
        self._sleep = sleep

    def supports(self, obligation: Obligation) -> bool:
        return obligation.value in self._systems

    def _call(self, method: str, path: str, **kw: Any) -> httpx.Response:
        self._rl.wait()
        try:
            r = self._client.request(method, path, **kw)
        except httpx.TransportError as exc:
            raise TransientSourceError(f"ReceitanetBX indisponível: {exc.__class__.__name__}") from exc
        if r.status_code in (401, 403):
            raise PermanentSourceError(f"ReceitanetBX recusou a autenticação ({r.status_code}); verifique certificado/procuração configurados no serviço")
        if r.status_code == 429 or r.status_code >= 500:
            raise TransientSourceError(f"ReceitanetBX respondeu {r.status_code}")
        if r.status_code >= 400:
            raise PermanentSourceError(f"ReceitanetBX respondeu {r.status_code}: {r.text[:300]}")
        return r

    def _create_order(self, company: CompanyRef, obligation: Obligation, period: Period) -> str:
        body = {
            "cnpj": company.cnpj,
            "perfil": "PROCURADOR" if company.auth_mode == "PROCURADOR" else "CONTRIBUINTE",
            "sistema": self._systems[obligation.value],
            "dataInicial": period.start.isoformat(),
            "dataFinal": period.end.isoformat(),
            "incluirRecibo": True,
        }
        data = self._call("POST", self._paths["create_order"], json=body).json()
        order_id = data.get("id") or data.get("idPedido") or data.get("pedido")
        if not order_id:
            raise PermanentSourceError(f"resposta de criação de pedido sem id: {list(data)}")
        return str(order_id)

    def fetch(
        self,
        company: CompanyRef,
        obligation: Obligation,
        period: Period,
        credential: CertificateMaterial | None,
        resume_token: str | None = None,
    ) -> FetchOutcome:
        order_id = resume_token or self._create_order(company, obligation, period)
        deadline = time.monotonic() + self._timeout
        while True:
            status = self._call("GET", self._paths["order_status"].format(order_id=order_id)).json()
            situacao = str(status.get("situacao") or status.get("status") or "").upper()
            if situacao in _DONE:
                break
            if situacao in _EMPTY:
                return FetchOutcome(False, message=f"pedido {order_id}: nenhum arquivo para o período")
            if situacao in _ERROR:
                raise TransientSourceError(f"pedido {order_id} terminou com {situacao}: {status.get('mensagem', '')}")
            if time.monotonic() >= deadline:
                raise FetchPending(f"pedido {order_id} ainda em processamento ({situacao or '?'})", order_id)
            self._sleep(self._poll)

        files: list[FetchedFile] = []
        for meta in status.get("arquivos") or []:
            file_id = meta.get("id") or meta.get("idArquivo")
            name = meta.get("nome") or f"{file_id}.bin"
            content = self._call(
                "GET", self._paths["download_file"].format(order_id=order_id, file_id=file_id)
            ).content
            expected_hash = meta.get("hash") or meta.get("sha256")
            if expected_hash and len(expected_hash) == 64 and hashlib.sha256(content).hexdigest() != expected_hash.lower():
                raise TransientSourceError(f"hash divergente no arquivo {name}")
            for member, data in iter_sped_members(name, content):
                files.append(
                    FetchedFile(member, data, _kind_for(member),
                                receipt_number=meta.get("numeroRecibo"),
                                meta={"pedido": order_id, "situacao": meta.get("situacao")})
                )
        if not files:
            return FetchOutcome(False, message=f"pedido {order_id} concluído sem arquivos")
        return FetchOutcome(True, files, message=f"pedido {order_id}: {len(files)} arquivo(s)")


# --------------------------------------------------------------------------- pasta monitorada


@dataclass
class IdentifiedBatch:
    identity: SpedIdentity
    files: list[FetchedFile] = field(default_factory=list)


@dataclass
class ScanResult:
    batches: list[IdentifiedBatch]
    quarantined: list[str]
    consumed: list[Path]


class DropFolderIngestor:
    """Lê ``inbox/``, agrupa escrituração + recibo pelo nome-base e identifica pelo |0000|.

    Arquivos de recibo (.rec/.pdf) sem escrituração correspondente no mesmo lote ficam na
    pasta até a escrituração chegar. Arquivos não reconhecidos vão para ``quarentena/``.
    """

    def __init__(self, root: Path) -> None:
        self.inbox = root / "inbox"
        self.processed = root / "processados"
        self.quarantine = root / "quarentena"
        for d in (self.inbox, self.processed, self.quarantine):
            d.mkdir(parents=True, exist_ok=True)

    def scan(self) -> ScanResult:
        groups: dict[str, list[Path]] = {}
        for p in sorted(self.inbox.iterdir()):
            if p.is_file() and not p.name.startswith("."):
                groups.setdefault(p.name.split(".", 1)[0].lower(), []).append(p)

        batches: list[IdentifiedBatch] = []
        quarantined: list[str] = []
        consumed: list[Path] = []
        for _, paths in groups.items():
            identity: SpedIdentity | None = None
            files: list[FetchedFile] = []
            for p in paths:
                for member, data in iter_sped_members(p.name, p.read_bytes()):
                    kind = _kind_for(member)
                    if kind is FileKind.ESCRITURACAO:
                        try:
                            identity = identity or identify(data)
                        except NotASpedFile:
                            continue
                    files.append(FetchedFile(member, data, kind, meta={"origem": p.name}))
            if identity is None:
                if all(_kind_for(p.name) is FileKind.RECIBO for p in paths):
                    continue  # aguarda a escrituração do mesmo nome-base
                for p in paths:
                    shutil.move(str(p), self.quarantine / p.name)
                    quarantined.append(p.name)
                continue
            batches.append(IdentifiedBatch(identity, files))
            consumed.extend(paths)
        return ScanResult(batches, quarantined, consumed)

    def mark_processed(self, paths: list[Path]) -> None:
        for p in paths:
            target = self.processed / p.name
            if target.exists():
                target = self.processed / f"{int(time.time())}-{p.name}"
            shutil.move(str(p), target)
