from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

from fiscal_receipts.config import load_settings
from fiscal_receipts.db import Base, init_db, make_engine, make_session_factory
from fiscal_receipts.security.vault import (
    CertificateVault,
    LocalEncryptedStore,
    decode_master_key,
    generate_master_key,
)
from fiscal_receipts.storage import LocalStorage

CNPJ_A = "11222333000181"
CNPJ_B = "44555666000181"


@pytest.fixture(scope="session")
def rsa_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def make_pfx(key, password: bytes, *, cnpj: str | None = CNPJ_A, cpf_pf: str | None = None,
             days_valid: int = 365, not_before_days: int = 1, cn: str | None = None) -> bytes:
    now = datetime.now(timezone.utc)
    cn = cn or (f"EMPRESA TESTE LTDA:{cnpj}" if cnpj else "FULANO DE TAL:12345678909")
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    san: list[x509.GeneralName] = []
    if cnpj:
        san.append(x509.OtherName(x509.ObjectIdentifier("2.16.76.1.3.3"), b"\x04\x0e" + cnpj.encode()))
    if cpf_pf:
        payload = ("01011980" + cpf_pf + "0" * 11 + "000000000000000").encode()
        san.append(x509.OtherName(x509.ObjectIdentifier("2.16.76.1.3.1"), bytes([0x04, len(payload)]) + payload))
    builder = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "AC TESTE")]))
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(days=not_before_days)).not_valid_after(now + timedelta(days=days_valid))
    )
    if san:
        builder = builder.add_extension(x509.SubjectAlternativeName(san), critical=False)
    cert = builder.sign(key, hashes.SHA256())
    return pkcs12.serialize_key_and_certificates(
        b"teste", key, cert, None, serialization.BestAvailableEncryption(password)
    )


@pytest.fixture
def master_key() -> str:
    return generate_master_key()


@pytest.fixture
def settings(tmp_path, master_key):
    return load_settings(
        environ={},
        # Defina FRA_TEST_DATABASE_URL (ex.: postgresql+psycopg://...) para rodar no PostgreSQL.
        database_url=os.environ.get("FRA_TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}",
        storage_root=tmp_path / "recibos",
        master_key=master_key,
        receitanet_mode="disabled",
        reinf_mode="disabled",
        min_seconds_between_calls=0,
        workers=2,
    )


@pytest.fixture
def sf(settings):
    engine = make_engine(settings.database_url)
    if not settings.database_url.startswith("sqlite"):
        Base.metadata.drop_all(engine)
    init_db(engine)
    yield make_session_factory(engine)
    engine.dispose()


@pytest.fixture
def store(sf, master_key):
    return LocalEncryptedStore(sf, decode_master_key(master_key))


@pytest.fixture
def vault(store, sf):
    return CertificateVault(store, sf)


@pytest.fixture
def storage(settings):
    return LocalStorage(settings.storage_root)
