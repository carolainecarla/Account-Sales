import io
import json
import zipfile

import httpx
import pytest

from conftest import CNPJ_A, make_pfx
from fiscal_receipts.domain import FileKind, Obligation, Period
from fiscal_receipts.security.secrets import SecretBuffer
from fiscal_receipts.security.vault import CertificateMaterial
from fiscal_receipts.security.pfx import inspect_pfx
from fiscal_receipts.sources.base import CompanyRef, FetchPending, PermanentSourceError, TransientSourceError
from fiscal_receipts.sources.dominio import DominioClient
from fiscal_receipts.sources.receitanet import DropFolderIngestor, ReceitanetServiceGateway
from fiscal_receipts.sources.reinf import ReinfReceiptClient, parse_reinf_response
from fiscal_receipts.sources.sped_parser import NotASpedFile, identify

ICMS = f"|0000|019|0|01102026|31102026|EMPRESA TESTE|{CNPJ_A}||SP|123456789|3550308|||A|1|\n|0001|0|\n".encode("latin-1")
CONTRIB = f"|0000|006|0|||01102026|31102026|EMPRESA TESTE|{CNPJ_A}|SP|3550308||00|1|\n".encode("latin-1")
ECD = f"|0000|LECD|01012025|31122025|EMPRESA TESTE|{CNPJ_A}|SP|123|3550308|||0|1|0||0|0||N|N|0|0|1|\n".encode()
ECF = f"|0000|LECF|0011|{CNPJ_A}|EMPRESA TESTE|0|0|||01012025|31122025|N||1||\n".encode()
COMPANY = CompanyRef(CNPJ_A, "Empresa Teste", "OWN_CERTIFICATE")


@pytest.mark.parametrize("content,obl,period", [
    (ICMS, Obligation.EFD_ICMS_IPI, "2026-10"),
    (CONTRIB, Obligation.EFD_CONTRIBUICOES, "2026-10"),
    (ECD, Obligation.ECD, "2025"),
    (ECF, Obligation.ECF, "2025"),
])
def test_identify_sped(content, obl, period):
    ident = identify(content)
    assert (ident.obligation, str(ident.period), ident.cnpj) == (obl, period, CNPJ_A)


def test_identify_rejects_garbage():
    with pytest.raises(NotASpedFile):
        identify(b"hello")


# ------------------------------------------------------------ ReceitanetBX serviço

def _receitanet(handler, **kw):
    return ReceitanetServiceGateway(
        "http://rbx/api", {"create_order": "/pedidos", "order_status": "/pedidos/{order_id}",
                           "download_file": "/pedidos/{order_id}/arquivos/{file_id}"},
        {"EFD_ICMS_IPI": "EFD ICMS IPI"}, poll_seconds=0, transport=httpx.MockTransport(handler),
        sleep=lambda _: None, **kw,
    )


def test_receitanet_service_happy_path():
    polls = {"n": 0}
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as zf:
        zf.writestr("SPED-ICMS.txt", ICMS)
        zf.writestr("SPED-ICMS.rec", b"RECIBO")

    def handler(req: httpx.Request) -> httpx.Response:
        if req.method == "POST":
            body = json.loads(req.content)
            assert body["sistema"] == "EFD ICMS IPI" and body["dataInicial"] == "2026-10-01"
            return httpx.Response(201, json={"id": "P1"})
        if req.url.path == "/api/pedidos/P1":
            polls["n"] += 1
            if polls["n"] < 2:
                return httpx.Response(200, json={"situacao": "PROCESSANDO"})
            return httpx.Response(200, json={"situacao": "CONCLUIDO", "arquivos": [{"id": "F1", "nome": "lote.zip", "numeroRecibo": "REC-1"}]})
        if req.url.path == "/api/pedidos/P1/arquivos/F1":
            return httpx.Response(200, content=zbuf.getvalue())
        return httpx.Response(404)

    out = _receitanet(handler).fetch(COMPANY, Obligation.EFD_ICMS_IPI, Period(2026, 10), None)
    assert out.found
    kinds = sorted(f.kind for f in out.files)
    assert kinds == [FileKind.ESCRITURACAO, FileKind.RECIBO]


def test_receitanet_pending_returns_resume_token_and_resumes():
    created = {"n": 0}

    def handler(req):
        if req.method == "POST":
            created["n"] += 1
            return httpx.Response(201, json={"id": "P9"})
        return httpx.Response(200, json={"situacao": "PROCESSANDO"})

    gw = _receitanet(handler, poll_timeout=0)
    with pytest.raises(FetchPending) as exc:
        gw.fetch(COMPANY, Obligation.EFD_ICMS_IPI, Period(2026, 10), None)
    assert exc.value.resume_token == "P9"
    with pytest.raises(FetchPending):
        gw.fetch(COMPANY, Obligation.EFD_ICMS_IPI, Period(2026, 10), None, resume_token="P9")
    assert created["n"] == 1  # não criou pedido duplicado


def test_receitanet_error_classification():
    gw = _receitanet(lambda r: httpx.Response(503))
    with pytest.raises(TransientSourceError):
        gw.fetch(COMPANY, Obligation.EFD_ICMS_IPI, Period(2026, 10), None)
    gw = _receitanet(lambda r: httpx.Response(403))
    with pytest.raises(PermanentSourceError):
        gw.fetch(COMPANY, Obligation.EFD_ICMS_IPI, Period(2026, 10), None)


def test_receitanet_empty_order():
    def handler(req):
        if req.method == "POST":
            return httpx.Response(201, json={"idPedido": 5})
        return httpx.Response(200, json={"situacao": "SEM_ARQUIVOS"})
    out = _receitanet(handler).fetch(COMPANY, Obligation.EFD_ICMS_IPI, Period(2026, 10), None)
    assert not out.found


# ------------------------------------------------------------ pasta monitorada

def test_dropfolder_groups_and_quarantines(tmp_path):
    ing = DropFolderIngestor(tmp_path)
    (ing.inbox / "ICMS-102026.txt").write_bytes(ICMS)
    (ing.inbox / "ICMS-102026.rec").write_bytes(b"RECIBO")
    (ing.inbox / "lixo.txt").write_bytes(b"nada")
    (ing.inbox / "orfao.rec").write_bytes(b"RECIBO sem escrituracao")
    res = ing.scan()
    assert len(res.batches) == 1
    assert {f.kind for f in res.batches[0].files} == {FileKind.ESCRITURACAO, FileKind.RECIBO}
    assert res.quarantined == ["lixo.txt"]
    assert (ing.inbox / "orfao.rec").exists()


# ------------------------------------------------------------ EFD-Reinf

REINF_OK = b"""<?xml version="1.0" encoding="UTF-8"?>
<Reinf xmlns="http://www.reinf.esocial.gov.br/schemas/retornoRecibosChaveEvento/v1_00_00">
 <retornoRecibosChaveEvento><ideStatus><cdRetorno>0</cdRetorno><descRetorno>SUCESSO</descRetorno></ideStatus>
 <retornoEventos><evento><nrRecibo>12345-07-2099-2610-12345</nrRecibo></evento></retornoEventos>
 </retornoRecibosChaveEvento></Reinf>"""
REINF_NONE = b"""<Reinf><retornoRecibosChaveEvento><ideStatus><cdRetorno>1</cdRetorno><descRetorno>Nenhum evento</descRetorno></ideStatus></retornoRecibosChaveEvento></Reinf>"""


def _material(rsa_key):
    pfx = make_pfx(rsa_key, b"pw")
    return CertificateMaterial("cnpj:" + CNPJ_A, inspect_pfx(pfx, b"pw"), SecretBuffer(pfx), SecretBuffer(b"pw"))


def _reinf(handler):
    return ReinfReceiptClient(
        "https://pre-reinf.receita.economia.gov.br",
        {"R-2099": "R2099/{tpInsc}/{nrInsc}/{perApur}", "R-4099": "R4099/{tpInsc}/{nrInsc}/{perApur}"},
        client_factory=lambda m: httpx.Client(transport=httpx.MockTransport(handler)),
    )


def test_parse_reinf_response():
    receipts, cd, desc = parse_reinf_response(REINF_OK)
    assert receipts == ["12345-07-2099-2610-12345"] and cd == "0"
    with pytest.raises(PermanentSourceError):
        parse_reinf_response(b'<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')


def test_reinf_fetch(rsa_key):
    seen = []

    def handler(req):
        seen.append(req.url.path)
        return httpx.Response(200, content=REINF_OK) if "R2099" in req.url.path else httpx.Response(422, content=REINF_NONE)

    out = _reinf(handler).fetch(COMPANY, Obligation.EFD_REINF, Period(2026, 10), _material(rsa_key))
    assert out.found and out.files[0].receipt_number == "12345-07-2099-2610-12345"
    assert seen == ["/consulta/reciboevento/R2099/1/11222333/2026-10", "/consulta/reciboevento/R4099/1/11222333/2026-10"]


def test_reinf_certificate_rejected_is_permanent(rsa_key):
    with pytest.raises(PermanentSourceError):
        _reinf(lambda r: httpx.Response(495)).fetch(COMPANY, Obligation.EFD_REINF, Period(2026, 10), _material(rsa_key))
    with pytest.raises(TransientSourceError):
        _reinf(lambda r: httpx.Response(500)).fetch(COMPANY, Obligation.EFD_REINF, Period(2026, 10), _material(rsa_key))


def test_reinf_not_found(rsa_key):
    out = _reinf(lambda r: httpx.Response(422, content=REINF_NONE)).fetch(
        COMPANY, Obligation.EFD_REINF, Period(2026, 10), _material(rsa_key))
    assert not out.found and "Nenhum evento" in out.message


# ------------------------------------------------------------ Domínio

def test_dominio_token_cache_and_headers():
    calls = []

    def handler(req):
        calls.append(req)
        if req.url.host == "auth.example":
            assert req.headers["Authorization"].startswith("Basic ")
            assert b"grant_type=client_credentials" in req.content and b"audience=aud" in req.content
            return httpx.Response(200, json={"access_token": "T1", "expires_in": 3600})
        assert req.headers["Authorization"] == "Bearer T1"
        if req.url.path.endswith("/activation/enable"):
            assert req.headers["x-integration-key"] == "client-key"
            return httpx.Response(200, json={"integrationKey": "INT-KEY"})
        assert req.headers["x-integration-key"] == "INT-KEY"
        return httpx.Response(200, json={"clientName": "Empresa"})

    c = DominioClient("id", "secret", "https://auth.example/oauth/token", "aud", "https://api.example/dominio",
                      transport=httpx.MockTransport(handler))
    assert c.enable_activation("client-key") == "INT-KEY"
    assert c.activation_info("INT-KEY") == {"clientName": "Empresa"}
    assert sum(1 for r in calls if r.url.host == "auth.example") == 1
