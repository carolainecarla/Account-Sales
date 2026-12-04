import pytest
from pydantic import SecretStr
from fastapi.testclient import TestClient
from sqlalchemy import select

from conftest import CNPJ_A
from fiscal_receipts.bootstrap import build_context
from fiscal_receipts.companies import upsert_company
from fiscal_receipts.db import AuditEvent, Receipt
from fiscal_receipts.domain import AuthMode, Obligation
from fiscal_receipts.web.app import create_app
from fiscal_receipts.web.auth import csrf_token, hash_password, verify_password

PW = "senha-muito-forte-123"


@pytest.fixture
def client(settings, sf):
    s = settings.model_copy(update={
        "receitanet_mode": "simulated", "reinf_mode": "simulated", "lookback_months": 6,
        "dashboard_users": SecretStr(f"ana:{hash_password(PW)}"), "dashboard_secret": SecretStr("segredo-csrf"),
    })
    ctx = build_context(s, actor="test")
    upsert_company(ctx.session_factory, CNPJ_A, "Empresa Alfa", [Obligation.EFD_ICMS_IPI, Obligation.EFD_REINF], "t")
    ctx.orchestrator.run_cycle()
    return TestClient(create_app(ctx)), ctx


def test_password_hash():
    h = hash_password("abc")
    assert verify_password("abc", h) and not verify_password("abd", h)


def test_requires_auth(client):
    c, _ = client
    assert c.get("/").status_code == 401
    assert c.get("/", auth=("ana", "errada")).status_code == 401
    assert c.get("/health").json() == {"status": "ok"}


def test_pages_render(client):
    c, _ = client
    r = c.get("/", auth=("ana", PW))
    assert r.status_code == 200 and "Empresa Alfa" in r.text
    assert r.headers["X-Frame-Options"] == "DENY"
    r = c.get(f"/empresas/{CNPJ_A}", auth=("ana", PW))
    assert r.status_code == 200 and "Recibo obtido" in r.text
    assert c.get("/certificados", auth=("ana", PW)).status_code == 200
    r = c.get("/auditoria", auth=("ana", PW))
    assert "Cadeia de hashes íntegra" in r.text


def test_download_is_audited(client):
    c, ctx = client
    with ctx.session_factory() as s:
        rid = s.execute(select(Receipt.id)).scalars().first()
    r = c.get(f"/recibos/{rid}/download", auth=("ana", PW))
    assert r.status_code == 200 and b"RECIBO" in r.content
    assert "attachment" in r.headers["Content-Disposition"]
    with ctx.session_factory() as s:
        ev = s.execute(select(AuditEvent).where(AuditEvent.action == "receipt.download")).scalar_one()
        assert ev.actor == "ana"


def test_retry_requires_csrf(client):
    c, ctx = client
    from fiscal_receipts.db import FetchJob
    with ctx.session_factory() as s:
        jid = s.execute(select(FetchJob.id)).scalars().first()
    assert c.post(f"/jobs/{jid}/retry", data={"csrf": "x"}, auth=("ana", PW)).status_code == 403
    r = c.post(f"/jobs/{jid}/retry", data={"csrf": csrf_token(b"segredo-csrf", "ana")}, auth=("ana", PW),
               follow_redirects=False)
    assert r.status_code == 303


def test_bruteforce_throttle(client):
    c, _ = client
    for _ in range(10):
        c.get("/", auth=("ana", "x"))
    assert c.get("/", auth=("ana", PW)).status_code == 429


def test_company_page_shows_procuracao(client):
    from datetime import date
    c, ctx = client
    upsert_company(ctx.session_factory, CNPJ_A, "Empresa Alfa", [Obligation.EFD_ICMS_IPI], "t",
                   AuthMode.PROCURADOR, "escritorio", procuracao_valid_until=date(2020, 1, 1))
    r = c.get(f"/empresas/{CNPJ_A}", auth=("ana", PW))
    assert "procuração" in r.text and "vencida em 01/01/2020" in r.text
    r = c.get("/", auth=("ana", PW))
    assert "renovar no e-CAC" in r.text


def test_pendencias_page_and_csv(client):
    c, _ = client
    r = c.get("/pendencias", auth=("ana", PW))
    assert r.status_code == 200 and "O que solicitar no ReceitanetBX" in r.text
    r = c.get("/pendencias.csv", auth=("ana", PW))
    assert r.status_code == 200 and "data_inicial" in r.text and "attachment" in r.headers["Content-Disposition"]
