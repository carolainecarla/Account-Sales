"""Modo procurador como padrão do escritório."""
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import create_engine, select, text

from conftest import CNPJ_A, CNPJ_B, make_pfx
from fiscal_receipts.cnpj import with_check_digits
from fiscal_receipts.companies import import_csv, procuracao_alerts, switch_to_procurador, upsert_company
from fiscal_receipts.db import Company, FetchJob, init_db
from fiscal_receipts.domain import AuthMode, JobStatus, Obligation
from fiscal_receipts.orchestrator import Orchestrator
from fiscal_receipts.security.vault import CertificateMismatch, owner_ref_for_procurador
from fiscal_receipts.sources.base import PermanentSourceError

NOW = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
CNPJ_C = with_check_digits("778889990001")
OFFICE_CNPJ = with_check_digits("998887770001")


def _company(sf, cnpj):
    with sf() as s:
        return s.execute(select(Company).where(Company.cnpj == cnpj)).scalar_one()


def test_new_companies_default_to_office_procurador(sf):
    upsert_company(sf, CNPJ_A, "A", [Obligation.ECD], "t", default_procurador="escritorio")
    c = _company(sf, CNPJ_A)
    assert (c.auth_mode, c.procurador_alias, c.credential_ref) == ("PROCURADOR", "escritorio", "procurador:escritorio")
    # sem padrão configurado continua no A1 próprio
    upsert_company(sf, CNPJ_B, "B", [Obligation.ECD], "t")
    assert _company(sf, CNPJ_B).auth_mode == "OWN_CERTIFICATE"


def test_update_without_mode_keeps_current_mode(sf):
    upsert_company(sf, CNPJ_A, "A", [Obligation.ECD], "t", AuthMode.OWN_CERTIFICATE)
    upsert_company(sf, CNPJ_A, "A novo nome", [Obligation.ECD], "t", default_procurador="escritorio")
    assert _company(sf, CNPJ_A).auth_mode == "OWN_CERTIFICATE"


def test_switch_to_procurador_bulk_and_selected(sf):
    for cnpj in (CNPJ_A, CNPJ_B, CNPJ_C):
        upsert_company(sf, cnpj, cnpj, [Obligation.ECD], "t")
    assert switch_to_procurador(sf, "escritorio", "t", [CNPJ_A], date(2028, 1, 31)) == 1
    assert _company(sf, CNPJ_A).procuracao_valid_until == date(2028, 1, 31)
    assert _company(sf, CNPJ_B).auth_mode == "OWN_CERTIFICATE"
    assert switch_to_procurador(sf, "escritorio", "t") == 3
    with pytest.raises(ValueError):
        switch_to_procurador(sf, "escritorio", "t", [with_check_digits("111111110001")])


def test_csv_default_and_validity_column(sf):
    text_csv = (f"cnpj;nome;obrigacoes;modo;procurador;procuracao_validade\n"
                f"{CNPJ_A};A;ECD;;;31/12/2027\n{CNPJ_B};B;ECD;OWN_CERTIFICATE;;\n")
    rep = import_csv(sf, text_csv, "t", default_procurador="escritorio")
    assert rep.errors == []
    a, b = _company(sf, CNPJ_A), _company(sf, CNPJ_B)
    assert a.auth_mode == "PROCURADOR" and a.procuracao_valid_until == date(2027, 12, 31)
    assert b.auth_mode == "OWN_CERTIFICATE"


def test_procuracao_alerts(sf):
    upsert_company(sf, CNPJ_A, "A", [Obligation.ECD], "t", procurador_alias="esc", procuracao_valid_until=date(2026, 11, 30))
    upsert_company(sf, CNPJ_B, "B", [Obligation.ECD], "t", procurador_alias="esc", procuracao_valid_until=date(2026, 12, 20))
    upsert_company(sf, CNPJ_C, "C", [Obligation.ECD], "t", procurador_alias="esc", procuracao_valid_until=date(2028, 1, 1))
    alerts = procuracao_alerts(sf, date(2026, 12, 4), 45)
    assert [(a.company.cnpj, a.expired) for a in alerts] == [(CNPJ_A, True), (CNPJ_B, False)]


def test_office_certificate_holder_check(vault, rsa_key):
    ref = owner_ref_for_procurador("escritorio")
    pfx_cnpj = make_pfx(rsa_key, b"pw", cnpj=OFFICE_CNPJ)
    vault.import_certificate(ref, pfx_cnpj, b"pw", "t", expected_holder=OFFICE_CNPJ)
    with pytest.raises(CertificateMismatch):
        vault.import_certificate(ref, pfx_cnpj, b"pw", "t", expected_holder=CNPJ_A)
    pfx_cpf = make_pfx(rsa_key, b"pw", cnpj=None, cpf_pf="12345678909")
    vault.import_certificate(ref, pfx_cpf, b"pw", "t", expected_holder="123.456.789-09")
    with pytest.raises(CertificateMismatch):
        vault.import_certificate(ref, pfx_cpf, b"pw", "t", expected_holder="98765432100")


class _Src:
    name, requires_certificate = "fake", True

    def __init__(self, deny):
        self.deny = deny

    def supports(self, o):
        return True

    def fetch(self, company, obligation, period, credential, resume_token=None):
        if company.cnpj in self.deny:
            raise PermanentSourceError("acesso negado (403)")
        from fiscal_receipts.sources.base import FetchOutcome
        return FetchOutcome(False, message="nada")


@pytest.mark.parametrize("deny,expect", [
    ({CNPJ_B}, "confira as procurações"),
    ({CNPJ_A, CNPJ_B, CNPJ_C}, "certificado do escritório"),
])
def test_diagnosis_distinguishes_procuracao_from_office_cert(settings, sf, vault, storage, rsa_key, deny, expect):
    small = settings.model_copy(update={"lookback_months": 1})
    for cnpj in (CNPJ_A, CNPJ_B, CNPJ_C):
        upsert_company(sf, cnpj, cnpj, [Obligation.EFD_REINF], "t", default_procurador="escritorio")
    vault.import_certificate(owner_ref_for_procurador("escritorio"), make_pfx(rsa_key, b"pw", cnpj=OFFICE_CNPJ), b"pw", "t")
    orch = Orchestrator(small, sf, vault, storage, [_Src(deny)], clock=lambda: NOW)
    orch.run_cycle()
    with sf() as s:
        errors = s.execute(select(FetchJob.last_error).where(FetchJob.status == JobStatus.FAILED.value)).scalars().all()
    assert len(errors) == len(deny) and all("procuração" in e for e in errors)
    alerts = orch.alerts()
    assert alerts["certificate_dependents"]["procurador:escritorio"] == 3
    assert len(alerts["diagnoses"]) == 1 and expect in alerts["diagnoses"][0]


def test_init_db_adds_new_column_to_existing_database(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:  # tabela da versão anterior, sem a coluna nova
        conn.execute(text("CREATE TABLE companies (id INTEGER PRIMARY KEY, cnpj VARCHAR(14), name VARCHAR(200), "
                          "active BOOLEAN, obligations VARCHAR(200), auth_mode VARCHAR(20), procurador_alias VARCHAR(80), "
                          "dominio_linked BOOLEAN, dominio_last_check DATETIME, dominio_status VARCHAR(200), created_at DATETIME)"))
    init_db(engine)
    init_db(engine)  # idempotente
    with engine.connect() as conn:
        cols = [r[1] for r in conn.execute(text("PRAGMA table_info(companies)"))]
    assert "procuracao_valid_until" in cols
