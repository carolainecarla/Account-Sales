"""Pasta monitorada do ReceitanetBX (desktop).

Sem o ReceitanetBX-Serviço (exclusivo de entidades conveniadas), o fluxo é:

1. O operador solicita os arquivos no ReceitanetBX (perfil procurador, certificado do
   escritório). ``fra pendencias`` diz exatamente o que pedir.
2. O ReceitanetBX baixa para a pasta configurada como ``<raiz>/inbox`` (local ou
   compartilhamento de rede montado no servidor do worker).
3. Este ingestor identifica cada escrituração pelo registro |0000| (CNPJ, obrigação,
   período, original/retificadora) — o nome do arquivo não importa.

Garantias:

* **Arquivo completo:** só processa arquivos cujo tamanho e data de modificação não
  mudam há ``min_age_seconds`` e que não têm extensão temporária (.part, .tmp...).
  Um grupo com qualquer arquivo ainda em gravação espera o próximo ciclo.
* **Arquivos grandes:** nada é carregado inteiro na memória. Zips são extraídos em
  streaming para ``.staging/``, com proteção contra zip-slip e zip bomb.
* **Nada se perde:** cada arquivo termina em ``processados/`` ou em ``quarentena/``
  (com um ``.motivo.txt`` explicando). ``fra pasta reprocessar`` devolve a quarentena
  para a inbox, por exemplo depois de cadastrar uma empresa que faltava.
"""

from __future__ import annotations

import logging
import shutil
import time
import uuid
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..domain import FileKind, Obligation, Period
from ..security.vault import CertificateMaterial
from .base import CompanyRef, FetchedFile, FetchOutcome
from .sped_parser import NotASpedFile, SpedIdentity, identify

log = logging.getLogger("fiscal_receipts.dropfolder")

TEMP_SUFFIXES = (".part", ".tmp", ".crdownload", ".download", ".partial", "~")
REASON_SUFFIX = ".motivo.txt"


def kind_for(name: str) -> FileKind:
    lower = name.lower()
    if lower.endswith(".rec") or "recibo" in lower or lower.endswith(".pdf"):
        return FileKind.RECIBO
    return FileKind.ESCRITURACAO


def _is_zip(path: Path) -> bool:
    if path.suffix.lower() == ".zip":
        return True
    with path.open("rb") as fh:
        return fh.read(4) == b"PK\x03\x04"


def _head(path: Path, n: int = 8192) -> bytes:
    with path.open("rb") as fh:
        return fh.read(n)


@dataclass
class IdentifiedBatch:
    identity: SpedIdentity
    files: list[FetchedFile] = field(default_factory=list)


@dataclass
class Group:
    """Arquivos da inbox com o mesmo nome-base (ex.: X.txt + X.rec, ou um X.zip)."""

    key: str
    origins: list[Path]
    batches: list[IdentifiedBatch] = field(default_factory=list)
    unidentified: list[str] = field(default_factory=list)
    staging: Path | None = None


@dataclass
class ScanResult:
    groups: list[Group]
    quarantined: list[tuple[str, str]]  # (arquivo, motivo)
    waiting: list[str]                  # em gravação ou recibo aguardando escrituração


class DropFolderIngestor:
    def __init__(
        self,
        root: Path,
        min_age_seconds: float = 60,
        recibo_wait_hours: float = 24,
        max_unzip_bytes: int = 20 * 1024**3,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.root = root
        self.inbox = root / "inbox"
        self.processed = root / "processados"
        self.quarantine_dir = root / "quarentena"
        self.staging_dir = root / ".staging"
        for d in (self.inbox, self.processed, self.quarantine_dir, self.staging_dir):
            d.mkdir(parents=True, exist_ok=True)
        self._min_age = min_age_seconds
        self._recibo_wait = recibo_wait_hours * 3600
        self._max_unzip = max_unzip_bytes
        self._clock = clock

    # ----------------------------------------------------------------- varredura

    def _ready(self, p: Path) -> bool:
        if p.name.lower().endswith(TEMP_SUFFIXES):
            return False
        st = p.stat()
        return st.st_size > 0 and (self._clock() - st.st_mtime) >= self._min_age

    def _extract(self, zpath: Path, dest: Path) -> list[Path]:
        """Extração em streaming; usa só o nome-base do membro (anti zip-slip)."""
        out: list[Path] = []
        total = 0
        with zipfile.ZipFile(zpath) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                name = info.filename.replace("\\", "/").rsplit("/", 1)[-1]
                if not name or name.startswith("."):
                    continue
                target = dest / name
                if target.exists():
                    target = dest / f"{uuid.uuid4().hex[:6]}-{name}"
                with zf.open(info) as src, target.open("wb") as dst:
                    while chunk := src.read(1024 * 1024):
                        total += len(chunk)
                        if total > self._max_unzip:
                            raise ValueError("zip excede o limite de descompactação (possível zip bomb)")
                        dst.write(chunk)
                out.append(target)
        return out

    def scan(self) -> ScanResult:
        by_key: dict[str, list[Path]] = {}
        for p in sorted(self.inbox.iterdir()):
            if p.is_file() and not p.name.startswith("."):
                by_key.setdefault(p.stem.lower(), []).append(p)

        groups: list[Group] = []
        quarantined: list[tuple[str, str]] = []
        waiting: list[str] = []
        for key, paths in by_key.items():
            if not all(self._ready(p) for p in paths):
                waiting.extend(p.name for p in paths)
                continue
            try:
                group = self._build_group(key, paths)
            except (zipfile.BadZipFile, ValueError, OSError) as exc:
                reason = f"arquivo ilegível: {exc}"
                self.quarantine(paths, reason)
                quarantined.extend((p.name, reason) for p in paths)
                continue
            if group.batches:
                groups.append(group)
                continue
            self.discard_staging(group)
            only_recibos = all(kind_for(p.name) is FileKind.RECIBO for p in paths)
            oldest = min(p.stat().st_mtime for p in paths)
            if only_recibos and self._clock() - oldest < self._recibo_wait:
                waiting.extend(p.name for p in paths)  # a escrituração pode chegar depois
                continue
            reason = ("recibo sem escrituração correspondente" if only_recibos
                      else "nenhuma escrituração SPED reconhecida (registro |0000|)")
            self.quarantine(paths, reason)
            quarantined.extend((p.name, reason) for p in paths)
        return ScanResult(groups, quarantined, waiting)

    def _build_group(self, key: str, paths: list[Path]) -> Group:
        group = Group(key, paths)
        files: list[tuple[str, Path, str]] = []  # (nome, caminho, origem)
        for p in paths:
            if _is_zip(p):
                if group.staging is None:
                    group.staging = self.staging_dir / uuid.uuid4().hex
                    group.staging.mkdir()
                files.extend((m.name, m, p.name) for m in self._extract(p, group.staging))
            else:
                files.append((p.name, p, p.name))

        by_identity: dict[tuple[str, str, str], IdentifiedBatch] = {}
        stem_to_identity: dict[str, tuple[str, str, str]] = {}
        recibos: list[tuple[str, Path, str]] = []
        for name, path, origin in files:
            if kind_for(name) is FileKind.RECIBO:
                recibos.append((name, path, origin))
                continue
            try:
                ident = identify(_head(path))
            except NotASpedFile:
                group.unidentified.append(name)
                continue
            k = (ident.cnpj, ident.obligation.value, str(ident.period))
            batch = by_identity.setdefault(k, IdentifiedBatch(ident))
            batch.files.append(FetchedFile(
                name, b"", FileKind.ESCRITURACAO, "text/plain", path=path,
                meta={"origem": origin, "retificadora": ident.retificadora},
            ))
            stem_to_identity[Path(name).stem.lower()] = k

        for name, path, origin in recibos:
            k = stem_to_identity.get(Path(name).stem.lower())
            if k is None and len(by_identity) == 1:
                k = next(iter(by_identity))
            if k is None:
                group.unidentified.append(name)
                continue
            ctype = "application/pdf" if name.lower().endswith(".pdf") else "application/octet-stream"
            by_identity[k].files.append(FetchedFile(name, b"", FileKind.RECIBO, ctype, path=path,
                                                    meta={"origem": origin}))
        group.batches = list(by_identity.values())
        return group

    # ----------------------------------------------------------------- destino dos arquivos

    def _move(self, p: Path, target_dir: Path) -> Path:
        target = target_dir / p.name
        if target.exists():
            target = target_dir / f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}-{p.name}"
        shutil.move(str(p), target)
        return target

    def mark_processed(self, group: Group) -> None:
        for p in group.origins:
            if p.exists():
                self._move(p, self.processed)
        self.discard_staging(group)

    def quarantine(self, paths: list[Path], reason: str) -> None:
        for p in paths:
            if not p.exists():
                continue
            target = self._move(p, self.quarantine_dir)
            target.with_name(target.name + REASON_SUFFIX).write_text(
                f"{time.strftime('%Y-%m-%d %H:%M:%S')} {reason}\n", encoding="utf-8"
            )
            log.warning("quarentena: %s — %s", p.name, reason)

    def quarantine_group(self, group: Group, reason: str) -> None:
        self.quarantine(group.origins, reason)
        self.discard_staging(group)

    def discard_staging(self, group: Group) -> None:
        if group.staging is not None:
            shutil.rmtree(group.staging, ignore_errors=True)
            group.staging = None

    def requeue_quarantine(self) -> int:
        n = 0
        for p in sorted(self.quarantine_dir.iterdir()):
            if p.name.endswith(REASON_SUFFIX):
                p.unlink()
            elif p.is_file():
                self._move(p, self.inbox)
                n += 1
        return n

    def status(self) -> dict[str, list[str]]:
        def names(d: Path) -> list[str]:
            return sorted(p.name for p in d.iterdir() if p.is_file() and not p.name.endswith(REASON_SUFFIX))

        reasons = {}
        for r in self.quarantine_dir.glob(f"*{REASON_SUFFIX}"):
            reasons[r.name[: -len(REASON_SUFFIX)]] = r.read_text(encoding="utf-8").strip()
        return {
            "inbox": names(self.inbox),
            "quarentena": [f"{n} — {reasons.get(n, '?')}" for n in names(self.quarantine_dir)],
            "processados": names(self.processed),
        }


class AwaitingDropFolderSource:
    """Fonte "passiva" das obrigações SPED no modo pasta.

    Não consulta nada: informa que o recibo ainda não chegou à pasta. Assim o job fica
    *aguardando* (e vira *ausente* após o prazo) em vez de falhar por falta de fonte; a
    ingestão da pasta é quem marca o job como encontrado.
    """

    name = "receitanet-pasta"
    requires_certificate = False

    def __init__(self, obligations: set[Obligation]) -> None:
        self._obligations = obligations

    def supports(self, obligation: Obligation) -> bool:
        return obligation in self._obligations

    def fetch(
        self,
        company: CompanyRef,
        obligation: Obligation,
        period: Period,
        credential: CertificateMaterial | None,
        resume_token: str | None = None,
    ) -> FetchOutcome:
        return FetchOutcome(False, message="aguardando o arquivo na pasta monitorada — solicite no ReceitanetBX "
                                           "(veja 'fra pendencias')")
