"""Modo pasta monitorada (ReceitanetBX desktop, sem convênio)."""
import io
import os
import time
import zipfile
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from conftest import CNPJ_A, CNPJ_B
from fiscal_receipts.bootstrap import build_sources
from fiscal_receipts.companies import upsert_company
from fiscal_receipts.db import FetchJob, Receipt
from fiscal_receipts.domain import FileKind, JobStatus, Obligation
from fiscal_receipts.orchestrator import Orchestrator
from fiscal_receipts.sources.dropfolder import REASON_SUFFIX, AwaitingDropFolderSource, DropFolderIngestor
from fiscal_receipts.sources.sped_parser import identify

NOW = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)


def sped(cnpj=CNPJ_A, period="102026", cod_fin="0", extra_lines=0, last_day="31"):
    head = f"|0000|019|{cod_fin}|01{period}|{last_day}{period}|EMPRESA|{cnpj}||SP|123|3550308|||A|1|\n"
    return (head + "|0001|0|\n" * extra_lines + "|9999|3|\n").encode("latin-1")


def old(path, seconds=3600):
    t = time.time() - seconds
    os.utime(path, (t, t))
    return path


def write(df, name, data, age=3600):
    path = df.inbox / name
    path.write_bytes(data)
    return old(path, age)


@pytest.fixture
def df(tmp_path):
    return DropFolderIngestor(tmp_path / "rbx", min_age_seconds=60, recibo_wait_hours=24)


@pytest.fixture
def orch(settings, sf, vault, storage, df):
    small = settings.model_copy(update={"lookback_months": 3, "lookback_years": 1})
    upsert_company(sf, CNPJ_A, "A", [Obligation.EFD_ICMS_IPI], "t")
    sources = [AwaitingDropFolderSource({Obligation.EFD_ICMS_IPI})]
    return Orchestrator(small, sf, vault, storage, sources, df, clock=lambda: NOW)


def test_retificadora_flag():
    assert identify(sped(cod_fin="0")).retificadora is False
    assert identify(sped(cod_fin="1")).retificadora is True


def test_file_still_being_written_is_not_ingested(df):
    write(df, "efd.txt", sped(), age=5)       # modificado há 5 s
    write(df, "outro.txt.part", sped())        # extensão temporária
    res = df.scan()
    assert res.groups == [] and set(res.waiting) == {"efd.txt", "outro.txt.part"}
    assert (df.inbox / "efd.txt").exists()


def test_group_waits_if_any_member_is_incomplete(df):
    write(df, "efd.txt", sped())
    write(df, "efd.rec", b"RECIBO", age=1)
    assert df.scan().groups == []


def test_zip_with_two_companies_and_recibos_by_stem(df):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("pasta/a.txt", sped(CNPJ_A))
        zf.writestr("pasta/a.rec", b"REC A")
        zf.writestr("b.txt", sped(CNPJ_B))
        zf.writestr("b.rec", b"REC B")
        zf.writestr("leiame.txt", b"nao e sped")
    write(df, "lote.zip", buf.getvalue())
    res = df.scan()
    (group,) = res.groups
    by_cnpj = {b.identity.cnpj: sorted(f.kind for f in b.files) for b in group.batches}
    assert by_cnpj == {CNPJ_A: [FileKind.ESCRITURACAO, FileKind.RECIBO], CNPJ_B: [FileKind.ESCRITURACAO, FileKind.RECIBO]}
    assert group.unidentified == ["leiame.txt"]
    assert all(f.path is not None and f.path.is_relative_to(df.staging_dir) for b in group.batches for f in b.files)
    df.mark_processed(group)
    assert not any(df.staging_dir.iterdir()) and (df.processed / "lote.zip").exists()


def test_zip_slip_is_neutralized(df):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("../../../etc/evil.txt", sped())
    write(df, "x.zip", buf.getvalue())
    (group,) = df.scan().groups
    path = group.batches[0].files[0].path
    assert path.parent == group.staging and path.name == "evil.txt"


def test_zip_bomb_limit(tmp_path):
    df = DropFolderIngestor(tmp_path / "r", min_age_seconds=0, max_unzip_bytes=1000)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("big.txt", sped() + b"0" * 100_000)
    write(df, "bomb.zip", buf.getvalue())
    res = df.scan()
    assert res.groups == [] and "zip bomb" in res.quarantined[0][1]


def test_unrecognized_goes_to_quarantine_with_reason_and_can_be_requeued(df):
    write(df, "planilha.txt", b"col1;col2\n")
    res = df.scan()
    assert res.quarantined[0][0] == "planilha.txt"
    reason = (df.quarantine_dir / ("planilha.txt" + REASON_SUFFIX)).read_text()
    assert "|0000|" in reason
    assert df.requeue_quarantine() == 1 and (df.inbox / "planilha.txt").exists()
    assert not list(df.quarantine_dir.iterdir())


def test_orphan_recibo_waits_then_quarantines(tmp_path):
    clock = {"t": time.time()}
    df = DropFolderIngestor(tmp_path / "r", min_age_seconds=0, recibo_wait_hours=24, clock=lambda: clock["t"])
    (df.inbox / "x.rec").write_bytes(b"REC")
    assert df.scan().waiting == ["x.rec"]
    clock["t"] += 25 * 3600
    assert df.scan().quarantined == [("x.rec", "recibo sem escrituração correspondente")]


def test_sped_jobs_wait_instead_of_failing(orch, sf):
    stats = orch.run_cycle()
    assert stats.failed == 0
    with sf() as s:
        statuses = dict(s.execute(select(FetchJob.period, FetchJob.status)).all())
        msg = s.execute(select(FetchJob.last_message).where(FetchJob.period == "2026-11")).scalar_one()
    assert statuses["2026-11"] == JobStatus.NOT_FOUND and "pasta monitorada" in msg
    assert statuses["2026-09"] == JobStatus.MISSING  # prazo 25/10 + carência já passou


def test_ingest_marks_found_streams_files_and_moves_to_processed(orch, sf, storage, df):
    orch.run_cycle()
    big = sped(extra_lines=200_000)  # ~1,8 MB, processado por caminho, não em memória
    write(df, "SPED-EFD.txt", big)
    write(df, "SPED-EFD.rec", b"RECIBO")
    assert orch.ingest_dropfolder() == (1, 0)
    with sf() as s:
        job = s.execute(select(FetchJob).where(FetchJob.period == "2026-10")).scalar_one()
        receipts = list(s.execute(select(Receipt)).scalars())
    assert job.status == JobStatus.FOUND and "(original)" in job.last_message
    esc = next(r for r in receipts if r.kind == FileKind.ESCRITURACAO)
    assert esc.size == len(big) and storage.get(esc.storage_key) == big
    assert not any(df.inbox.iterdir()) and len(list(df.processed.iterdir())) == 2
    # um MISSING antigo também é resolvido quando o arquivo chega
    write(df, "set.txt", sped(period="092026", last_day="30"))
    orch.ingest_dropfolder()
    with sf() as s:
        assert s.execute(select(FetchJob.status).where(FetchJob.period == "2026-09")).scalar_one() == JobStatus.FOUND


def test_unregistered_company_quarantines_group_and_reprocess_works(orch, sf, df):
    write(df, "b.txt", sped(CNPJ_B))
    assert orch.ingest_dropfolder() == (0, 1)
    assert "CNPJ não cadastrado" in df.status()["quarentena"][0]
    upsert_company(sf, CNPJ_B, "B", [Obligation.EFD_ICMS_IPI], "t")
    df.requeue_quarantine()
    assert orch.ingest_dropfolder() == (1, 0)
    with sf() as s:
        assert s.execute(select(func.count(Receipt.id))).scalar() == 1


def test_same_file_twice_is_deduplicated(orch, sf, df):
    write(df, "a.txt", sped())
    orch.ingest_dropfolder()
    write(df, "a.txt", sped())  # baixado de novo
    orch.ingest_dropfolder()
    with sf() as s:
        assert s.execute(select(func.count(Receipt.id))).scalar() == 1
    assert len(list(df.processed.iterdir())) == 2


def test_bootstrap_dropfolder_mode(settings, tmp_path):
    s = settings.model_copy(update={"receitanet_mode": "dropfolder", "receitanet_dropfolder": tmp_path / "p"})
    sources, df = build_sources(s)
    assert df is not None and (tmp_path / "p" / "inbox").is_dir()
    assert all(any(src.supports(o) for src in sources)
               for o in (Obligation.EFD_ICMS_IPI, Obligation.EFD_CONTRIBUICOES, Obligation.ECD, Obligation.ECF))


def test_pendencias_groups_ranges_and_prioritizes_overdue(orch, sf, settings):
    from fiscal_receipts.pendencias import list_pendencias, to_csv

    orch.run_cycle()  # 2026-09..2026-11 sem arquivo; 09 vencido (MISSING)
    (item,) = list_pendencias(sf)
    assert [str(p) for p in item.periods] == ["2026-09", "2026-10", "2026-11"]
    assert item.ranges == [(datetime(2026, 9, 1).date(), datetime(2026, 11, 30).date())]
    assert item.urgent and [str(p) for p in item.overdue] == ["2026-09", "2026-10"]
    csv_text = to_csv([item])
    assert "01/09/2026;30/11/2026;2026-09 2026-10 2026-11;2026-09 2026-10" in csv_text


def test_pendencias_break_ranges_on_gaps():
    from fiscal_receipts.domain import Period
    from fiscal_receipts.pendencias import _ranges

    r = _ranges([Period(2026, 5), Period(2026, 1), Period(2025, 12), Period(2026, 2)])
    assert [(a.isoformat(), b.isoformat()) for a, b in r] == [("2025-12-01", "2026-02-28"), ("2026-05-01", "2026-05-31")]
    r = _ranges([Period(2025), Period(2023)])  # anuais: ECD/ECF
    assert [(a.isoformat(), b.isoformat()) for a, b in r] == [("2023-01-01", "2023-12-31"), ("2025-01-01", "2025-12-31")]
