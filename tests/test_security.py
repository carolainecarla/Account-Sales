import ssl
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import update

from conftest import CNPJ_A, CNPJ_B, make_pfx
from fiscal_receipts import audit
from fiscal_receipts.db import AuditEvent, StoredSecret
from fiscal_receipts.security.pfx import InvalidCertificate, inspect_pfx, ssl_context_from_pfx
from fiscal_receipts.security.secrets import SecretBuffer
from fiscal_receipts.security.vault import (
    CertificateExpired,
    CertificateMismatch,
    HashiCorpVaultStore,
    LocalEncryptedStore,
    SecretNotFound,
    TamperedSecret,
    VaultError,
    decode_master_key,
    generate_master_key,
    owner_ref_for_cnpj,
    owner_ref_for_procurador,
)


def test_inspect_pfx_extracts_icp_brasil_ids(rsa_key):
    info = inspect_pfx(make_pfx(rsa_key, b"s3nha"), b"s3nha")
    assert info.cnpj == CNPJ_A
    assert info.subject_cn.startswith("EMPRESA TESTE")
    pf = inspect_pfx(make_pfx(rsa_key, b"x", cnpj=None, cpf_pf="12345678909"), b"x")
    assert pf.cpf == "12345678909" and pf.cnpj is None


def test_inspect_pfx_wrong_password(rsa_key):
    with pytest.raises(InvalidCertificate):
        inspect_pfx(make_pfx(rsa_key, b"certa"), b"errada")


def test_ssl_context_from_pfx(rsa_key):
    ctx = ssl_context_from_pfx(make_pfx(rsa_key, b"pw"), b"pw")
    assert isinstance(ctx, ssl.SSLContext)
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname


def test_secret_buffer_wipes_and_redacts():
    buf = SecretBuffer(b"segredo")
    assert "segredo" not in repr(buf)
    buf.wipe()
    with pytest.raises(RuntimeError):
        buf.reveal()


def test_local_store_roundtrip_and_aad_binding(store, sf):
    store.put("a", b"dados-a")
    store.put("b", b"dados-b")
    assert store.get("a") == b"dados-a"
    with sf.begin() as s:  # copia o ciphertext de "a" para "b": AAD impede
        a = s.query(StoredSecret).filter_by(ref="a").one()
        s.execute(update(StoredSecret).where(StoredSecret.ref == "b")
                  .values(ciphertext=a.ciphertext, wrapped_dek=a.wrapped_dek))
    with pytest.raises(TamperedSecret):
        store.get("b")
    with pytest.raises(SecretNotFound):
        store.get("nao-existe")


def test_ciphertext_does_not_contain_plaintext(store, sf):
    store.put("x", b"PLAINTEXT-MARKER")
    with sf() as s:
        row = s.query(StoredSecret).filter_by(ref="x").one()
    assert b"PLAINTEXT-MARKER" not in row.ciphertext


def test_wrong_master_key_cannot_decrypt(store, sf):
    store.put("x", b"1")
    other = LocalEncryptedStore(sf, decode_master_key(generate_master_key()))
    with pytest.raises(VaultError):
        other.get("x")


def test_master_key_rotation(store, sf, master_key):
    store.put("x", b"valor")
    new = decode_master_key(generate_master_key())
    assert store.rotate_master_key(new) == 1
    assert LocalEncryptedStore(sf, new).get("x") == b"valor"
    with pytest.raises(VaultError):  # chave antiga já não abre
        LocalEncryptedStore(sf, decode_master_key(master_key)).get("x")


def test_vault_import_checkout_and_audit(vault, sf, rsa_key):
    ref = owner_ref_for_cnpj(CNPJ_A)
    vault.import_certificate(ref, make_pfx(rsa_key, b"pw"), b"pw", actor="tester")
    with vault.checkout(ref, "worker", "teste") as material:
        assert inspect_pfx(material.pfx.reveal(), material.password.reveal()).cnpj == CNPJ_A
        held = material
    assert held.pfx.wiped and held.password.wiped
    with sf() as s:
        actions = [e.action for e in s.query(AuditEvent).order_by(AuditEvent.id)]
        assert actions == ["certificate.import", "certificate.checkout"]
        assert audit.verify_chain(s) == (True, None)


def test_vault_rejects_cert_of_other_company(vault, rsa_key):
    with pytest.raises(CertificateMismatch):
        vault.import_certificate(owner_ref_for_cnpj(CNPJ_B), make_pfx(rsa_key, b"pw"), b"pw", "t")


def test_vault_accepts_branch_with_same_root(vault, rsa_key):
    filial = "11222333000262"
    vault.import_certificate(owner_ref_for_cnpj(filial), make_pfx(rsa_key, b"pw"), b"pw", "t")


def test_vault_rejects_expired(vault, rsa_key):
    pfx = make_pfx(rsa_key, b"pw", days_valid=-1, not_before_days=10)
    with pytest.raises(CertificateExpired):
        vault.import_certificate(owner_ref_for_cnpj(CNPJ_A), pfx, b"pw", "t")


def test_checkout_denied_when_expired_is_audited(store, sf, rsa_key):
    from fiscal_receipts.security.vault import CertificateVault

    ref = owner_ref_for_procurador("escritorio")
    CertificateVault(store, sf).import_certificate(ref, make_pfx(rsa_key, b"pw", cnpj=None, cpf_pf="12345678909"), b"pw", "t")
    future = CertificateVault(store, sf, clock=lambda: datetime.now(timezone.utc) + timedelta(days=400))
    with pytest.raises(CertificateExpired):
        with future.checkout(ref, "worker", "x"):
            pass
    with sf() as s:
        assert s.query(AuditEvent).filter_by(action="certificate.checkout_denied").count() == 1


def test_audit_chain_detects_tampering(sf):
    with sf.begin() as s:
        audit.record(s, "a", "x.y", "t1", n=1)
        audit.record(s, "a", "x.y", "t2", n=2)
    with sf.begin() as s:
        s.execute(update(AuditEvent).where(AuditEvent.target == "t1").values(actor="intruso"))
    with sf() as s:
        ok, bad = audit.verify_chain(s)
    assert not ok and bad == 1


def test_audit_refuses_secret_fields(sf):
    with sf.begin() as s, pytest.raises(ValueError):
        audit.record(s, "a", "x", "t", password="123")


def test_hashicorp_store_kv2():
    calls = []
    store_data = {}

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path, request.headers.get("X-Vault-Token")))
        if request.method == "POST":
            store_data[request.url.path] = __import__("json").loads(request.content)["data"]["value"]
            return httpx.Response(200, json={})
        if request.method == "GET":
            if request.url.path not in store_data:
                return httpx.Response(404)
            return httpx.Response(200, json={"data": {"data": {"value": store_data[request.url.path]}}})
        return httpx.Response(204)

    s = HashiCorpVaultStore("http://vault:8200", "tok", transport=httpx.MockTransport(handler))
    s.put("cnpj:11222333000181", b"\x00pfx")
    assert s.get("cnpj:11222333000181") == b"\x00pfx"
    assert calls[0] == ("POST", "/v1/secret/data/fiscal-receipts/cnpj/11222333000181", "tok")
    with pytest.raises(SecretNotFound):
        s.get("cnpj:outro")
    s.delete("cnpj:11222333000181")
    assert calls[-1][1] == "/v1/secret/metadata/fiscal-receipts/cnpj/11222333000181"
