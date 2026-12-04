"""O que solicitar no ReceitanetBX.

No modo pasta, alguém precisa pedir os arquivos no ReceitanetBX desktop. Esta lista diz
o quê: por empresa e obrigação, os períodos sem recibo, já agrupados em intervalos de
datas contínuos (o ReceitanetBX pesquisa por data inicial/final), com os vencidos
primeiro.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from . import cnpj as cnpj_mod
from .db import Company, FetchJob
from .domain import JobStatus, Obligation, Period

SPED = (Obligation.EFD_ICMS_IPI, Obligation.EFD_CONTRIBUICOES, Obligation.ECD, Obligation.ECF)
_OPEN = (JobStatus.PENDING.value, JobStatus.NOT_FOUND.value, JobStatus.MISSING.value, JobStatus.RUNNING.value)


@dataclass
class Pendencia:
    cnpj: str
    company: str
    obligation: Obligation
    periods: list[Period]
    overdue: list[Period]
    ranges: list[tuple[date, date]]

    @property
    def urgent(self) -> bool:
        return bool(self.overdue)


def _ranges(periods: list[Period]) -> list[tuple[date, date]]:
    out: list[tuple[date, date]] = []
    for p in sorted(periods):
        if out and (p.start - out[-1][1]).days == 1:
            out[-1] = (out[-1][0], p.end)
        else:
            out.append((p.start, p.end))
    return out


def list_pendencias(sf: sessionmaker, obligations: tuple[Obligation, ...] = SPED) -> list[Pendencia]:
    with sf() as s:
        rows = s.execute(
            select(Company.cnpj, Company.name, FetchJob.obligation, FetchJob.period, FetchJob.status)
            .join(Company)
            .where(Company.active.is_(True), FetchJob.status.in_(_OPEN),
                   FetchJob.obligation.in_([o.value for o in obligations]))
        ).all()
    grouped: dict[tuple[str, str], Pendencia] = {}
    for cnpj, name, obligation, period, status in rows:
        key = (cnpj, obligation)
        if key not in grouped:
            grouped[key] = Pendencia(cnpj, name, Obligation(obligation), [], [], [])
        p = Period.parse(period)
        grouped[key].periods.append(p)
        if status == JobStatus.MISSING.value:
            grouped[key].overdue.append(p)
    result = list(grouped.values())
    for item in result:
        item.periods.sort()
        item.overdue.sort()
        item.ranges = _ranges(item.periods)
    result.sort(key=lambda x: (not x.urgent, x.company, x.obligation.value))
    return result


def to_csv(items: list[Pendencia]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["cnpj", "empresa", "obrigacao", "data_inicial", "data_final", "periodos", "vencidos"])
    for it in items:
        for start, end in it.ranges:
            inside = [str(p) for p in it.periods if start <= p.start <= end]
            late = [str(p) for p in it.overdue if start <= p.start <= end]
            w.writerow([cnpj_mod.fmt(it.cnpj), it.company, it.obligation.label, start.strftime("%d/%m/%Y"),
                        end.strftime("%d/%m/%Y"), " ".join(inside), " ".join(late)])
    return buf.getvalue()
