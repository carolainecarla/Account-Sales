"""Política de guarda dos recibos e escriturações (padrão: 5 anos).

Contagem (leitura conservadora do prazo decadencial, CTN art. 173, I): os 5 anos
começam em **1º de janeiro do ano seguinte ao prazo de entrega** da obrigação. Assim
nenhum documento é descartado enquanto o Fisco ainda pode lançar sobre o período.
Exemplos com 5 anos:

* EFD ICMS/IPI 2026-11 (prazo 25/12/2026) → guardado até 31/12/2031;
* EFD ICMS/IPI 2026-12 (prazo 25/01/2027) → guardado até 31/12/2032;
* ECD 2025 (prazo jun/2026) → guardado até 31/12/2031.

**Guarda suspensa** (``fra empresa reter``): empresa sob fiscalização ou com processo
administrativo/judicial não tem nada descartado — os documentos devem ser mantidos
até a solução (CTN art. 195, parágrafo único).

O descarte apaga o objeto no storage e o registro no banco, e vai para a auditoria
(empresa, obrigação, período, quantidade; nunca o conteúdo). A trilha de auditoria em
si não é apagada.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from . import audit
from .db import Company, FetchJob, Receipt
from .domain import Obligation, Period
from .fiscal_calendar import DeadlineRules, delivery_deadline
from .storage import ReceiptStorage

log = logging.getLogger(__name__)


def keep_until(obligation: Obligation, period: Period, years: int, rules: DeadlineRules | None = None) -> date:
    """Último dia em que o documento ainda deve ser guardado."""
    deadline = delivery_deadline(obligation, period, rules)
    return date(deadline.year + years, 12, 31)


def is_expired(obligation: Obligation, period: Period, today: date, years: int,
               rules: DeadlineRules | None = None) -> bool:
    return today > keep_until(obligation, period, years, rules)


@dataclass
class ExpiredPeriod:
    company_id: int
    cnpj: str
    company: str
    obligation: Obligation
    period: Period
    keep_until: date
    receipt_ids: list[int] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)
    size: int = 0
    jobs: int = 0


@dataclass
class PurgeResult:
    periods: int = 0
    files: int = 0
    bytes: int = 0
    errors: int = 0


def find_expired(sf: sessionmaker, today: date, years: int, rules: DeadlineRules | None = None) -> list[ExpiredPeriod]:
    """Períodos com prazo de guarda vencido, exceto de empresas com guarda suspensa."""
    out: dict[tuple[int, str, str], ExpiredPeriod] = {}
    with sf() as s:
        companies = {c.id: c for c in s.execute(select(Company)).scalars()}
        receipts = s.execute(select(Receipt.id, Receipt.company_id, Receipt.obligation, Receipt.period,
                                    Receipt.storage_key, Receipt.size)).all()
        jobs = s.execute(select(FetchJob.company_id, FetchJob.obligation, FetchJob.period)).all()

    def entry(company_id: int, obligation: str, period: str) -> ExpiredPeriod | None:
        key = (company_id, obligation, period)
        if key in out:
            return out[key]
        c = companies[company_id]
        if c.retention_hold_reason:
            return None
        try:
            ob, per = Obligation(obligation), Period.parse(period)
            until = keep_until(ob, per, years, rules)
        except ValueError:
            return None  # registro malformado: não descarta por via das dúvidas
        if today <= until:
            return None
        out[key] = ExpiredPeriod(company_id, c.cnpj, c.name, ob, per, until)
        return out[key]

    for rid, cid, ob, per, key, size in receipts:
        if (e := entry(cid, ob, per)) is not None:
            e.receipt_ids.append(rid)
            e.keys.append(key)
            e.size += size
    for cid, ob, per in jobs:
        if (e := entry(cid, ob, per)) is not None:
            e.jobs += 1
    return sorted(out.values(), key=lambda e: (e.company, e.obligation.value, e.period))


def purge(sf: sessionmaker, storage: ReceiptStorage, today: date, years: int, actor: str,
          rules: DeadlineRules | None = None) -> PurgeResult:
    """Descarta o que passou do prazo de guarda. Idempotente: uma falha é retomada na próxima execução."""
    result = PurgeResult()
    for e in find_expired(sf, today, years, rules):
        try:
            # Objeto primeiro, registro depois: se cair no meio, a próxima execução apaga o
            # que sobrou (delete é idempotente) em vez de deixar arquivo sem dono no storage.
            for key in e.keys:
                storage.delete(key)
            with sf.begin() as s:
                if e.receipt_ids:
                    s.execute(delete(Receipt).where(Receipt.id.in_(e.receipt_ids)))
                s.execute(delete(FetchJob).where(FetchJob.company_id == e.company_id,
                                                 FetchJob.obligation == e.obligation.value,
                                                 FetchJob.period == str(e.period)))
                audit.record(s, actor, "retention.purge", f"{e.cnpj}/{e.obligation.value}/{e.period}",
                             files=len(e.receipt_ids), bytes=e.size, kept_until=e.keep_until.isoformat())
        except Exception:
            log.exception("falha ao descartar %s/%s/%s", e.cnpj, e.obligation.value, e.period)
            result.errors += 1
            continue
        result.periods += 1
        result.files += len(e.receipt_ids)
        result.bytes += e.size
    if result.periods:
        log.info("guarda vencida: %s período(s), %s arquivo(s) descartado(s)", result.periods, result.files)
    return result
