"""Fonte simulada para demonstração e testes — NUNCA use em produção.

Comportamento determinístico: períodos encerrados há mais de ~20 dias têm recibo;
os mais recentes ainda "não foram entregues". Uma empresa cujo CNPJ termina em dígito
ímpar "esquece" a entrega de um período antigo para demonstrar o alerta MISSING.
"""

from __future__ import annotations

import hashlib
from datetime import date, timedelta

from ..domain import FileKind, Obligation, Period
from ..security.vault import CertificateMaterial
from .base import CompanyRef, FetchedFile, FetchOutcome


class SimulatedSource:
    requires_certificate = False

    def __init__(self, name: str, obligations: set[Obligation], today: date | None = None) -> None:
        self.name = name
        self._obligations = obligations
        self._today = today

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
        today = self._today or date.today()
        if period.end > today - timedelta(days=20):
            return FetchOutcome(False, message="simulado: ainda não entregue")
        seed = hashlib.sha256(f"{company.cnpj}|{obligation}|{period}".encode()).hexdigest()
        if int(company.cnpj[-1]) % 2 == 1 and int(seed[:2], 16) < 8:
            return FetchOutcome(False, message="simulado: entrega não localizada")
        number = str(int(seed[:15], 16))[:20].rjust(20, "0")
        body = (
            f"RECIBO DE ENTREGA (SIMULADO)\n{obligation.label}\nCNPJ: {company.cnpj}\n"
            f"Período: {period}\nNúmero do recibo: {number}\n"
        ).encode()
        return FetchOutcome(
            True,
            [FetchedFile(f"recibo_{obligation.value}_{period}.txt", body, FileKind.RECIBO, "text/plain", number)],
            message="simulado",
        )
