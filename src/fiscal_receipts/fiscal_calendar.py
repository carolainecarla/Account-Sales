"""Prazos de entrega e janela de períodos a consultar.

ATENÇÃO: os prazos abaixo são aproximações conservadoras usadas apenas para decidir
quando "recibo não encontrado" vira ALERTA. Não consideram feriados e a EFD ICMS/IPI
varia por UF — ajuste via configuração (FRA_DUE_DAY_EFD_ICMS_IPI) por carteira.
"""

from __future__ import annotations

import calendar as _cal
from dataclasses import dataclass
from datetime import date, timedelta

from .domain import Obligation, Period, Periodicity


@dataclass(frozen=True)
class DeadlineRules:
    efd_icms_ipi_due_day: int = 25   # dia do mês seguinte (varia por UF)
    reinf_due_day: int = 15          # dia 15 do mês seguinte
    contribuicoes_business_day: int = 10  # 10º dia útil do 2º mês subsequente


def _add_months(year: int, month: int, n: int) -> tuple[int, int]:
    idx = year * 12 + (month - 1) + n
    return idx // 12, idx % 12 + 1


def _nth_business_day(year: int, month: int, n: int) -> date:
    d = date(year, month, 1)
    count = 0
    while True:
        if d.weekday() < 5:
            count += 1
            if count == n:
                return d
        d += timedelta(days=1)


def _last_business_day(year: int, month: int) -> date:
    d = date(year, month, _cal.monthrange(year, month)[1])
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def delivery_deadline(obligation: Obligation, period: Period, rules: DeadlineRules | None = None) -> date:
    r = rules or DeadlineRules()
    if obligation.periodicity is Periodicity.ANNUAL:
        if not period.is_annual:
            raise ValueError(f"{obligation} é anual; período {period} é mensal")
        # ECD: último dia útil de junho do ano seguinte; ECF: último dia útil de julho.
        return _last_business_day(period.year + 1, 6 if obligation is Obligation.ECD else 7)

    if period.is_annual:
        raise ValueError(f"{obligation} é mensal; período {period} é anual")
    assert period.month is not None
    if obligation is Obligation.EFD_CONTRIBUICOES:
        y, m = _add_months(period.year, period.month, 2)
        return _nth_business_day(y, m, r.contribuicoes_business_day)
    y, m = _add_months(period.year, period.month, 1)
    day = r.reinf_due_day if obligation is Obligation.EFD_REINF else r.efd_icms_ipi_due_day
    return date(y, m, min(day, _cal.monthrange(y, m)[1]))


def periods_to_check(
    obligation: Obligation, today: date, lookback_months: int = 13, lookback_years: int = 2
) -> list[Period]:
    """Períodos já encerrados dentro da janela de observação, do mais recente ao mais antigo.

    Um período só entra quando terminou (não faz sentido buscar recibo de mês corrente).
    """
    out: list[Period] = []
    if obligation.periodicity is Periodicity.ANNUAL:
        p = Period(today.year - 1)
        for _ in range(lookback_years):
            out.append(p)
            p = p.previous()
        return out
    p = Period(today.year, today.month).previous()
    for _ in range(lookback_months):
        out.append(p)
        p = p.previous()
    return out
