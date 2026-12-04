"""Política de guarda: 5 anos contados de 1º/jan do ano seguinte ao prazo de entrega."""
import hashlib
import os
import time
from datetime import date, datetime, timezone

import pytest
from conftest import CNPJ_A, CNPJ_B
from pydantic import ValidationError
from sqlalchemy import func, select

from fiscal_receipts.companies import upsert_company
from fiscal_receipts.db import AuditEvent, Company, FetchJob, Receipt
from fiscal_receipts.domain import FileKind, JobStatus, Obligation, Period
from fiscal_receipts.orchestrator import Orchestrator
from fiscal_receipts.retention import find_expired, keep_until, purge
from fiscal_receipts.sources.dropfolder import DropFolderIngestor
from fiscal_receipts.storage import build_key


def test_keep_until_counts_from_year_after_deadline():
    ef = Obligation.EFD_ICMS_IPI
    assert keep_until(ef, Period(2026, 11), 5) == date(2031, 12, 31)  # prazo 25/12/2026
    assert keep_until(ef, Period(2026, 12), 5) == date(2032, 12, 31)  # prazo 25/01/2027
    assert keep_until(Obligation.ECD, Period(2025), 5) == date(2031, 12, 31)  # prazo jun/2026
    assert keep_until(Obligation.EFD_CONTRIBUICOES, Period(2026, 11), 5) == date(2032, 12, 31)  # prazo jan/2027


def test_retention_below_five_years_is_rejected(settings):
    with pytest.raises(ValidationError):
        settings.model_validate({**settings.model_dump(), "retention_years": 3})


def _add_receipt(sf, storage, cnpj, period, data=b"RECIBO"):
    sha = hashlib.sha256(data + period.encode()).hexdigest()
    key = build_key(cnpj, "EFD_ICMS_IPI", period, "recibo.rec", sha)
    storage.put(key, data, "application/octet-stream")
    with sf.begin() as s:
        c = s.execute(select(Company).where(Company.cnpj == cnpj)).scalar_one()
        s.add(FetchJob(company_id=c.id, obligation="EFD_ICMS_IPI", period=period, status=JobStatus.FOUND.value))
        s.add(Receipt(company_id=c.id, obligation="EFD_ICMS_IPI", period=period, kind=FileKind.RECIBO.value,
                      filename="recibo.rec", content_type="application/octet-stream", storage_key=key,
                      sha256=sha, size=len(data), source="teste"))
    return key


@pytest.fixture
def carteira(sf, storage):
    upsert_company(sf, CNPJ_A, "A", [Obligation.EFD_ICMS_IPI], "t")
    upsert_company(sf, CNPJ_B, "B", [Obligation.EFD_ICMS_IPI], "t")
    keys = {
        "a_old": _add_receipt(sf, storage, CNPJ_A, "2026-11"),
        "a_new": _add_receipt(sf, storage, CNPJ_A, "2026-12"),
        "b_old": _add_receipt(sf, storage, CNPJ_B, "2026-11"),
    }
    with sf.begin() as s:
        s.execute(select(Company).where(Company.cnpj == CNPJ_B)).scalar_one().retention_hold_reason = "fiscalização"
    return keys


def test_purge_removes_only_expired_and_respects_hold(sf, storage, carteira):
    today = date(2032, 6, 1)
    expired = find_expired(sf, today, 5)
    assert [(e.cnpj, str(e.period)) for e in expired] == [(CNPJ_A, "2026-11")]  # B está com guarda suspensa

    r = purge(sf, storage, today, 5, "teste")
    assert (r.periods, r.files, r.errors) == (1, 1, 0)
    assert not storage.exists(carteira["a_old"])
    assert storage.exists(carteira["a_new"]) and storage.exists(carteira["b_old"])
    assert not (storage.root / CNPJ_A / "EFD_ICMS_IPI" / "2026-11").exists()  # pasta vazia removida
    with sf() as s:
        assert sorted(s.execute(select(Receipt.period)).scalars()) == ["2026-11", "2026-12"]
        assert s.execute(select(func.count(FetchJob.id)).where(FetchJob.period == "2026-11")).scalar() == 1
        ev = s.execute(select(AuditEvent).where(AuditEvent.action == "retention.purge")).scalar_one()
    assert ev.target == f"{CNPJ_A}/EFD_ICMS_IPI/2026-11" and ev.detail["kept_until"] == "2031-12-31"

    assert purge(sf, storage, today, 5, "teste").periods == 0  # idempotente


def test_purge_survives_object_already_gone(sf, storage, carteira):
    storage.delete(carteira["a_old"])  # alguém apagou à mão / execução anterior caiu no meio
    assert purge(sf, storage, date(2032, 6, 1), 5, "teste").periods == 1


def test_nothing_expires_today(sf, storage, carteira):
    assert find_expired(sf, date(2026, 12, 4), 5) == []


def _sped(cnpj, period, last_day):
    head = f"|0000|019|0|01{period}|{last_day}{period}|EMPRESA|{cnpj}||SP|123|3550308|||A|1|\n"
    return (head + "|9999|2|\n").encode("latin-1")


def test_dropfolder_quarantines_files_past_retention_unless_on_hold(settings, sf, vault, storage, tmp_path):
    upsert_company(sf, CNPJ_A, "A", [Obligation.EFD_ICMS_IPI], "t")
    df = DropFolderIngestor(tmp_path / "rbx", min_age_seconds=0)
    now = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
    orch = Orchestrator(settings, sf, vault, storage, [], df, clock=lambda: now)
    old = time.time() - 3600
    path = df.inbox / "efd-2020.txt"
    path.write_bytes(_sped(CNPJ_A, "052020", "31"))  # guardar até 31/12/2025: já venceu
    os.utime(path, (old, old))

    assert orch.ingest_dropfolder() == (0, 1)
    assert "fora do prazo de guarda" in df.status()["quarentena"][0]

    with sf.begin() as s:
        s.execute(select(Company)).scalar_one().retention_hold_reason = "processo 123"
    df.requeue_quarantine()
    assert orch.ingest_dropfolder() == (1, 0)
    with sf() as s:
        assert s.execute(select(Receipt.period)).scalar_one() == "2020-05"
