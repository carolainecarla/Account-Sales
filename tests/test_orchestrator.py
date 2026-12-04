from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from conftest import CNPJ_A, CNPJ_B, make_pfx
from fiscal_receipts.companies import import_csv, upsert_company
from fiscal_receipts.db import AuditEvent, FetchJob, Receipt
from fiscal_receipts.domain import AuthMode, FileKind, JobStatus, Obligation
from fiscal_receipts.orchestrator import Orchestrator
from fiscal_receipts.security.vault import owner_ref_for_cnpj, owner_ref_for_procurador
from fiscal_receipts.sources.base import FetchedFile, FetchOutcome, PermanentSourceError, TransientSourceError
from fiscal_receipts.sources.receitanet import DropFolderIngestor

from test_sources import ICMS

NOW = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)


class FakeSource:
    def __init__(self, obligations, behavior, requires_certificate=False):
        self.name = "fake"
        self.requires_certificate = requires_certificate
        self._obl = set(obligations)
        self.behavior = behavior
        self.calls = []

    def supports(self, o):
        return o in self._obl

    def fetch(self, company, obligation, period, credential, resume_token=None):
        self.calls.append((company.cnpj, obligation, str(period), credential is not None))
        return self.behavior(company, obligation, period, credential)


def found(company, obligation, period, cred):
    return FetchOutcome(True, [FetchedFile(f"r_{period}.txt", f"recibo {period}".encode(), FileKind.RECIBO, "text/plain", f"N{period}")])


def make_orch(settings, sf, vault, storage, sources, clock=lambda: NOW, dropfolder=None):
    return Orchestrator(settings, sf, vault, storage, sources, dropfolder, clock=clock)


@pytest.fixture
def small(settings):
    return settings.model_copy(update={"lookback_months": 3, "lookback_years": 1})


def test_plan_is_idempotent(small, sf, vault, storage):
    upsert_company(sf, CNPJ_A, "A", [Obligation.EFD_REINF, Obligation.ECD], "t")
    orch = make_orch(small, sf, vault, storage, [])
    assert orch.plan() == 4  # 3 meses + 1 ano
    assert orch.plan() == 0
    with sf() as s:
        periods = sorted(s.execute(select(FetchJob.period)).scalars())
    assert periods == ["2025", "2026-09", "2026-10", "2026-11"]


def test_cycle_found_stores_receipts_and_dedupes(small, sf, vault, storage):
    upsert_company(sf, CNPJ_A, "A", [Obligation.EFD_ICMS_IPI], "t")
    src = FakeSource([Obligation.EFD_ICMS_IPI], found)
    orch = make_orch(small, sf, vault, storage, [src])
    stats = orch.run_cycle()
    assert stats.found == 3 and stats.executed == 3
    with sf() as s:
        receipts = list(s.execute(select(Receipt)).scalars())
        assert len(receipts) == 3
        assert storage.get(receipts[0].storage_key).startswith(b"recibo")
        assert receipts[0].storage_key.startswith(f"{CNPJ_A}/EFD_ICMS_IPI/")
    # reconsultar o mesmo job não duplica o recibo
    with sf() as s:
        job_id = s.execute(select(FetchJob.id)).scalars().first()
    orch.retry_job(job_id, "tester")
    orch.run_due()
    with sf() as s:
        assert s.execute(select(func.count(Receipt.id))).scalar() == 3


def test_not_found_rechecks_then_missing_after_deadline(small, sf, vault, storage):
    upsert_company(sf, CNPJ_A, "A", [Obligation.EFD_REINF], "t")
    src = FakeSource([Obligation.EFD_REINF], lambda *a: FetchOutcome(False, message="nada"))
    orch = make_orch(small, sf, vault, storage, [src])
    orch.run_cycle()
    with sf() as s:
        status = dict(s.execute(select(FetchJob.period, FetchJob.status)).all())
    # 2026-11 vence 15/12 -> ainda aguardando; 2026-10 venceu 15/11 + 5 dias de carência -> ausente
    assert status["2026-11"] == JobStatus.NOT_FOUND
    assert status["2026-10"] == JobStatus.MISSING
    assert status["2026-09"] == JobStatus.MISSING
    alerts = orch.alerts()
    assert len(alerts["missing"]) == 2
    # NOT_FOUND não é reconsultado antes de recheck_hours
    src.calls.clear()
    orch.run_due()
    assert src.calls == []


def test_transient_errors_backoff_then_fail(small, sf, vault, storage):
    upsert_company(sf, CNPJ_A, "A", [Obligation.ECD], "t")

    def boom(*a):
        raise TransientSourceError("instável")

    clock = {"now": NOW}
    orch = make_orch(small.model_copy(update={"max_attempts": 3}), sf, vault, storage,
                     [FakeSource([Obligation.ECD], boom)], clock=lambda: clock["now"])
    orch.run_cycle()
    with sf() as s:
        job = s.execute(select(FetchJob)).scalar_one()
        assert job.status == JobStatus.PENDING and job.attempts == 1 and job.next_attempt_at > NOW
    for _ in range(2):
        clock["now"] = clock["now"].replace(year=clock["now"].year + 1)  # avança além do backoff
        orch.run_due()
    with sf() as s:
        job = s.execute(select(FetchJob)).scalar_one()
        assert job.status == JobStatus.FAILED and job.attempts == 3


def test_permanent_error_fails_immediately_and_is_audited(small, sf, vault, storage):
    upsert_company(sf, CNPJ_A, "A", [Obligation.ECF], "t")

    def denied(*a):
        raise PermanentSourceError("certificado recusado")

    make_orch(small, sf, vault, storage, [FakeSource([Obligation.ECF], denied)]).run_cycle()
    with sf() as s:
        assert s.execute(select(FetchJob.status)).scalar_one() == JobStatus.FAILED
        assert s.execute(select(func.count()).where(AuditEvent.action == "job.failed")).scalar() == 1


def test_certificate_flow_own_and_procurador(small, sf, vault, storage, rsa_key):
    upsert_company(sf, CNPJ_A, "A", [Obligation.EFD_REINF], "t")
    upsert_company(sf, CNPJ_B, "B", [Obligation.EFD_REINF], "t", AuthMode.PROCURADOR, "escritorio")
    src = FakeSource([Obligation.EFD_REINF], found, requires_certificate=True)
    orch = make_orch(small, sf, vault, storage, [src])

    orch.run_cycle()  # sem certificados: falha definitiva
    with sf() as s:
        assert set(s.execute(select(FetchJob.status)).scalars()) == {JobStatus.FAILED}

    vault.import_certificate(owner_ref_for_cnpj(CNPJ_A), make_pfx(rsa_key, b"pw"), b"pw", "t")
    vault.import_certificate(owner_ref_for_procurador("escritorio"),
                             make_pfx(rsa_key, b"pw", cnpj=None, cpf_pf="12345678909"), b"pw", "t")
    assert orch.reopen_for_credential(owner_ref_for_cnpj(CNPJ_A), "t") == 3
    assert orch.reopen_for_credential(owner_ref_for_procurador("escritorio"), "t") == 3
    src.calls.clear()
    stats = orch.run_due()
    assert stats.found == 6 and all(c[3] for c in src.calls)
    with sf() as s:
        checkouts = s.execute(select(AuditEvent.target).where(AuditEvent.action == "certificate.checkout")).scalars().all()
    assert checkouts.count("procurador:escritorio") == 3 and checkouts.count(f"cnpj:{CNPJ_A}") == 3


def test_no_source_configured_fails(small, sf, vault, storage):
    upsert_company(sf, CNPJ_A, "A", [Obligation.ECD], "t")
    make_orch(small, sf, vault, storage, []).run_cycle()
    with sf() as s:
        assert "nenhuma fonte" in s.execute(select(FetchJob.last_error)).scalar_one()


def test_inactive_company_is_skipped(small, sf, vault, storage):
    upsert_company(sf, CNPJ_A, "A", [Obligation.ECD], "t", active=False)
    assert make_orch(small, sf, vault, storage, []).run_cycle().executed == 0


def test_dropfolder_ingest(small, sf, vault, storage, tmp_path):
    upsert_company(sf, CNPJ_A, "A", [Obligation.EFD_ICMS_IPI], "t")
    df = DropFolderIngestor(tmp_path / "rbx")
    (df.inbox / "efd.txt").write_bytes(ICMS)
    (df.inbox / "efd.rec").write_bytes(b"RECIBO")
    orch = make_orch(small, sf, vault, storage, [], dropfolder=df)
    assert orch.ingest_dropfolder() == (1, 0)
    with sf() as s:
        job = s.execute(select(FetchJob).where(FetchJob.period == "2026-10")).scalar_one()
        assert job.status == JobStatus.FOUND
        assert s.execute(select(func.count(Receipt.id))).scalar() == 2
    assert not list(df.inbox.iterdir()) and len(list(df.processed.iterdir())) == 2


def test_import_csv(sf):
    text = f"cnpj;nome;obrigacoes;modo;procurador\n{CNPJ_A};Alfa;EFD_ICMS_IPI|ECD;;\n{CNPJ_B};Beta;EFD_REINF;PROCURADOR;escritorio\n123;Ruim;ECD;;\n"
    rep = import_csv(sf, text, "t")
    assert (rep.created, rep.updated, len(rep.errors)) == (2, 0, 1)
    assert "linha 4" in rep.errors[0]


def test_concurrent_claims_do_not_overlap(small, sf, vault, storage):
    from concurrent.futures import ThreadPoolExecutor

    upsert_company(sf, CNPJ_A, "A", [Obligation.EFD_REINF, Obligation.EFD_ICMS_IPI, Obligation.EFD_CONTRIBUICOES], "t")
    orchs = [make_orch(small, sf, vault, storage, []) for _ in range(4)]
    assert orchs[0].plan() == 9
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda o: o._claim(5), orchs))
    claimed = [i for r in results for i in r]
    assert len(claimed) == len(set(claimed)) == 9
