"""Tipos de domínio: obrigações, períodos de apuração, estados de job."""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class Periodicity(StrEnum):
    MONTHLY = "MONTHLY"
    ANNUAL = "ANNUAL"


class Obligation(StrEnum):
    EFD_ICMS_IPI = "EFD_ICMS_IPI"            # "SPED Fiscal"
    EFD_CONTRIBUICOES = "EFD_CONTRIBUICOES"  # PIS/COFINS
    ECD = "ECD"                              # SPED Contábil
    ECF = "ECF"                              # Escrituração Contábil Fiscal
    EFD_REINF = "EFD_REINF"

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def periodicity(self) -> Periodicity:
        return Periodicity.ANNUAL if self in (Obligation.ECD, Obligation.ECF) else Periodicity.MONTHLY

    @property
    def source(self) -> str:
        """Fonte oficial do recibo: ReceitanetBX (lote SPED) ou API REST da EFD-Reinf."""
        return "reinf" if self is Obligation.EFD_REINF else "receitanet"

    @classmethod
    def parse_list(cls, raw: str) -> list["Obligation"]:
        items = [p.strip().upper() for p in (raw or "").split(",") if p.strip()]
        return [cls(i) for i in items]


_LABELS = {
    Obligation.EFD_ICMS_IPI: "EFD ICMS/IPI (SPED Fiscal)",
    Obligation.EFD_CONTRIBUICOES: "EFD-Contribuições",
    Obligation.ECD: "ECD (SPED Contábil)",
    Obligation.ECF: "ECF",
    Obligation.EFD_REINF: "EFD-Reinf",
}

ALL_OBLIGATIONS = list(Obligation)

_PERIOD_RE = re.compile(r"^(\d{4})(?:-(\d{2}))?$")


@dataclass(frozen=True, order=True)
class Period:
    """Período de apuração: mensal ("2026-10") ou anual ("2025")."""

    year: int
    month: int | None = None

    def __post_init__(self) -> None:
        if not 1990 <= self.year <= 2100:
            raise ValueError(f"ano fora do intervalo: {self.year}")
        if self.month is not None and not 1 <= self.month <= 12:
            raise ValueError(f"mês inválido: {self.month}")

    @classmethod
    def parse(cls, raw: str) -> "Period":
        m = _PERIOD_RE.match(raw.strip())
        if not m:
            raise ValueError(f"período inválido: {raw!r} (use AAAA ou AAAA-MM)")
        return cls(int(m.group(1)), int(m.group(2)) if m.group(2) else None)

    @property
    def is_annual(self) -> bool:
        return self.month is None

    @property
    def start(self) -> date:
        return date(self.year, self.month or 1, 1)

    @property
    def end(self) -> date:
        if self.month is None:
            return date(self.year, 12, 31)
        return date(self.year, self.month, calendar.monthrange(self.year, self.month)[1])

    def previous(self) -> "Period":
        if self.month is None:
            return Period(self.year - 1)
        return Period(self.year - 1, 12) if self.month == 1 else Period(self.year, self.month - 1)

    def __str__(self) -> str:
        return f"{self.year}" if self.month is None else f"{self.year}-{self.month:02d}"


class JobStatus(StrEnum):
    PENDING = "PENDING"        # aguardando execução (inclui retentativas agendadas)
    RUNNING = "RUNNING"        # em execução (com lease)
    FOUND = "FOUND"            # recibo obtido e armazenado
    NOT_FOUND = "NOT_FOUND"    # fonte respondeu sem recibo; ainda dentro do prazo — será reconsultado
    MISSING = "MISSING"        # prazo legal + carência vencidos sem recibo: ALERTA
    FAILED = "FAILED"          # erro definitivo (ex.: certificado recusado) ou tentativas esgotadas

    @property
    def is_final(self) -> bool:
        return self in (JobStatus.FOUND, JobStatus.MISSING, JobStatus.FAILED)


class AuthMode(StrEnum):
    OWN_CERTIFICATE = "OWN_CERTIFICATE"  # A1 (e-CNPJ) da própria empresa
    PROCURADOR = "PROCURADOR"            # A1 do escritório + procuração eletrônica no e-CAC


class FileKind(StrEnum):
    RECIBO = "RECIBO"                # recibo de entrega
    ESCRITURACAO = "ESCRITURACAO"    # arquivo da escrituração transmitida
    RETORNO_XML = "RETORNO_XML"      # retorno XML de API (ex.: consulta Reinf)
