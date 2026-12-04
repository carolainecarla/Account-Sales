"""Consulta de recibos da EFD-Reinf via API REST da RFB (autenticação mútua TLS).

Padrão de URL (MOD EFD-Reinf, "Consulta a Recibo de Entrega de Evento"):
    GET https://[dominio]/consulta/reciboevento/[endpoint]/[parametros]
Domínios: produção ``reinf.receita.economia.gov.br``; produção restrita
``pre-reinf.receita.economia.gov.br``.

Códigos tratados conforme o manual: 200 (retorno XML), 422 (consulta com
ocorrências — XML no corpo), 495/496 (certificado recusado/ausente — erro
definitivo até trocar o certificado), 5xx (instabilidade — nova tentativa).

O retorno é guardado integralmente (XML) como evidência; os números de recibo são
extraídos de forma tolerante a namespace (``nrRecibo``/``nrRecArqBase``).
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

import httpx

from .. import cnpj as cnpj_mod
from ..domain import FileKind, Obligation, Period
from ..security.pfx import ssl_context_from_pfx
from ..security.vault import CertificateMaterial
from .base import (
    CompanyRef,
    FetchedFile,
    FetchOutcome,
    PermanentSourceError,
    RateLimiter,
    TransientSourceError,
)

_RECEIPT_TAGS = {"nrRecibo", "nrRecArqBase", "nrRecEvt"}


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_reinf_response(xml: bytes) -> tuple[list[str], str | None, str | None]:
    """Retorna (números de recibo, cdRetorno, descRetorno)."""
    if b"<!DOCTYPE" in xml[:2048].upper() or b"<!ENTITY" in xml.upper():
        raise PermanentSourceError("retorno da Reinf com DTD/entidades — rejeitado por segurança")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise TransientSourceError(f"XML de retorno inválido: {exc}") from exc
    receipts: list[str] = []
    cd = desc = None
    for el in root.iter():
        name = _local(el.tag)
        text = (el.text or "").strip()
        if name in _RECEIPT_TAGS and text and text not in receipts:
            receipts.append(text)
        elif name == "cdRetorno" and cd is None:
            cd = text
        elif name == "descRetorno" and desc is None:
            desc = text
    return receipts, cd, desc


ClientFactory = Callable[[CertificateMaterial], httpx.Client]


class ReinfReceiptClient:
    name = "efd-reinf-api"
    requires_certificate = True

    def __init__(
        self,
        base_url: str,
        event_endpoints: dict[str, str],
        ca_bundle: Path | None = None,
        rate_limiter: RateLimiter | None = None,
        client_factory: ClientFactory | None = None,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._events = event_endpoints
        self._ca = ca_bundle
        self._rl = rate_limiter or RateLimiter(0)
        self._factory = client_factory or self._default_client

    def _default_client(self, material: CertificateMaterial) -> httpx.Client:
        ctx = ssl_context_from_pfx(material.pfx.reveal(), material.password.reveal(), self._ca)
        return httpx.Client(verify=ctx, timeout=60, headers={"Accept": "application/xml"})

    def supports(self, obligation: Obligation) -> bool:
        return obligation is Obligation.EFD_REINF

    def build_url(self, event: str, company: CompanyRef, period: Period) -> str:
        template = self._events[event]
        params = {
            "tpInsc": "1",  # 1 = CNPJ
            "nrInsc": cnpj_mod.root(company.cnpj),
            "nrInscCompleto": company.cnpj,
            "perApur": str(period),  # AAAA-MM
        }
        return f"{self._base}/consulta/reciboevento/{template.format(**params)}"

    def fetch(
        self,
        company: CompanyRef,
        obligation: Obligation,
        period: Period,
        credential: CertificateMaterial | None,
        resume_token: str | None = None,
    ) -> FetchOutcome:
        if credential is None:
            raise PermanentSourceError("consulta Reinf exige certificado A1")
        files: list[FetchedFile] = []
        notes: list[str] = []
        with self._factory(credential) as client:
            for event in self._events:
                url = self.build_url(event, company, period)
                self._rl.wait()
                try:
                    r = client.get(url)
                except httpx.TransportError as exc:
                    raise TransientSourceError(f"Reinf indisponível ({event}): {exc.__class__.__name__}") from exc
                if r.status_code in (495, 496):
                    raise PermanentSourceError(
                        f"Reinf recusou o certificado ({r.status_code}) — verifique validade, revogação "
                        "e, no modo procurador, a procuração eletrônica para EFD-Reinf"
                    )
                if r.status_code == 429 or r.status_code >= 500:
                    raise TransientSourceError(f"Reinf respondeu {r.status_code} em {event}")
                if r.status_code == 404:
                    notes.append(f"{event}: endpoint não encontrado (404) — confira FRA_REINF_EVENT_ENDPOINTS")
                    continue
                if r.status_code not in (200, 422):
                    raise PermanentSourceError(f"Reinf respondeu {r.status_code} em {event}: {r.text[:300]}")
                receipts, cd, desc = parse_reinf_response(r.content)
                notes.append(f"{event}: {len(receipts)} recibo(s){f' [{cd}] {desc}' if cd else ''}")
                if receipts:
                    files.append(
                        FetchedFile(
                            filename=f"reinf_{event}_{period}.xml",
                            content=r.content,
                            kind=FileKind.RETORNO_XML,
                            content_type="application/xml",
                            receipt_number=receipts[0],
                            meta={"evento": event, "recibos": receipts, "cdRetorno": cd, "http": r.status_code},
                        )
                    )
        return FetchOutcome(bool(files), files, "; ".join(notes))
