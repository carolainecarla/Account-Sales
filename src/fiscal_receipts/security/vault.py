"""Cofre de certificados A1 e segredos de integração.

Duas camadas:

* ``SecretStore`` — guarda bytes opacos por referência. Implementações:
  - ``LocalEncryptedStore``: envelope encryption no banco. Cada segredo tem uma DEK
    AES-256-GCM aleatória; a DEK é cifrada pela KEK (chave mestra fora do banco, via
    variável/arquivo de segredo ou KMS). A referência entra como AAD, então um
    ciphertext copiado para outra linha não decifra. Rotação de KEK só re-cifra DEKs.
  - ``HashiCorpVaultStore``: KV v2 do HashiCorp Vault (a cifragem e o controle de
    acesso ficam com o Vault; aqui guardamos apenas metadados não sensíveis).

* ``CertificateVault`` — regras de negócio: valida o PFX na importação (senha,
  validade, CNPJ do titular x empresa), registra metadados e auditoria, e entrega o
  material apenas dentro de um ``with`` que o descarta ao final.
"""

from __future__ import annotations

import base64
import hashlib
import os
import struct
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import quote

import httpx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from .. import audit
from .. import cnpj as cnpj_mod
from ..db import Certificate, StoredSecret, utcnow
from .pfx import CertificateInfo, InvalidCertificate, inspect_pfx
from .secrets import SecretBuffer


class VaultError(RuntimeError):
    pass


class SecretNotFound(VaultError):
    pass


class TamperedSecret(VaultError):
    pass


class CertificateMismatch(InvalidCertificate):
    pass


class CertificateExpired(InvalidCertificate):
    pass


# --------------------------------------------------------------------------- stores


class SecretStore(ABC):
    @abstractmethod
    def put(self, ref: str, data: bytes) -> None: ...

    @abstractmethod
    def get(self, ref: str) -> bytes: ...

    @abstractmethod
    def delete(self, ref: str) -> None: ...


def decode_master_key(b64: str) -> bytes:
    try:
        key = base64.b64decode(b64, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise VaultError("FRA_MASTER_KEY deve estar em base64") from exc
    if len(key) != 32:
        raise VaultError("FRA_MASTER_KEY deve ter 32 bytes (AES-256)")
    return key


def generate_master_key() -> str:
    return base64.b64encode(AESGCM.generate_key(bit_length=256)).decode()


def _kek_id(kek: bytes) -> str:
    return hashlib.sha256(b"fra-kek-id|" + kek).hexdigest()[:16]


class LocalEncryptedStore(SecretStore):
    def __init__(
        self,
        session_factory: sessionmaker,
        master_key: bytes,
        previous_keys: list[bytes] | None = None,
    ) -> None:
        self._sf = session_factory
        self._kek = master_key
        self._kek_id = _kek_id(master_key)
        self._keys = {_kek_id(k): k for k in (previous_keys or [])}
        self._keys[self._kek_id] = master_key

    @staticmethod
    def _seal(key: bytes, data: bytes, aad: bytes) -> bytes:
        nonce = os.urandom(12)
        return nonce + AESGCM(key).encrypt(nonce, data, aad)

    @staticmethod
    def _open(key: bytes, blob: bytes, aad: bytes) -> bytes:
        return AESGCM(key).decrypt(blob[:12], blob[12:], aad)

    def put(self, ref: str, data: bytes) -> None:
        dek = AESGCM.generate_key(bit_length=256)
        ct = self._seal(dek, data, ref.encode())
        wrapped = self._seal(self._kek, dek, b"dek|" + ref.encode())
        with self._sf.begin() as s:
            row = s.execute(select(StoredSecret).where(StoredSecret.ref == ref)).scalar_one_or_none()
            if row is None:
                s.add(StoredSecret(ref=ref, kek_id=self._kek_id, wrapped_dek=wrapped, ciphertext=ct))
            else:
                row.kek_id, row.wrapped_dek, row.ciphertext = self._kek_id, wrapped, ct

    def get(self, ref: str) -> bytes:
        with self._sf() as s:
            row = s.execute(select(StoredSecret).where(StoredSecret.ref == ref)).scalar_one_or_none()
        if row is None:
            raise SecretNotFound(ref)
        kek = self._keys.get(row.kek_id)
        if kek is None:
            raise VaultError(f"segredo {ref} cifrado com KEK desconhecida ({row.kek_id})")
        try:
            dek = self._open(kek, row.wrapped_dek, b"dek|" + ref.encode())
            return self._open(dek, row.ciphertext, ref.encode())
        except InvalidTag as exc:
            raise TamperedSecret(f"falha de integridade ao decifrar {ref}") from exc

    def delete(self, ref: str) -> None:
        with self._sf.begin() as s:
            row = s.execute(select(StoredSecret).where(StoredSecret.ref == ref)).scalar_one_or_none()
            if row is not None:
                s.delete(row)

    def rotate_master_key(self, new_key: bytes) -> int:
        """Re-cifra todas as DEKs com a nova KEK. Os dados em si não são re-cifrados."""
        new_id = _kek_id(new_key)
        count = 0
        with self._sf.begin() as s:
            for row in s.execute(select(StoredSecret)).scalars():
                old = self._keys.get(row.kek_id)
                if old is None:
                    raise VaultError(f"KEK desconhecida para {row.ref}")
                dek = self._open(old, row.wrapped_dek, b"dek|" + row.ref.encode())
                row.wrapped_dek = self._seal(new_key, dek, b"dek|" + row.ref.encode())
                row.kek_id = new_id
                count += 1
        self._kek, self._kek_id = new_key, new_id
        self._keys[new_id] = new_key
        return count


class HashiCorpVaultStore(SecretStore):
    """KV secrets engine v2. Recomenda-se token de curta duração (AppRole/Kubernetes auth)
    com política restrita ao prefixo usado aqui."""

    def __init__(
        self,
        addr: str,
        token: str,
        mount: str = "secret",
        prefix: str = "fiscal-receipts",
        namespace: str | None = None,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        headers = {"X-Vault-Token": token}
        if namespace:
            headers["X-Vault-Namespace"] = namespace
        self._client = httpx.Client(base_url=addr.rstrip("/"), headers=headers, timeout=15, transport=transport)
        self._mount = mount.strip("/")
        self._prefix = prefix.strip("/")

    def _path(self, kind: str, ref: str) -> str:
        safe = "/".join(quote(p, safe="") for p in ref.split(":"))
        return f"/v1/{self._mount}/{kind}/{self._prefix}/{safe}"

    def put(self, ref: str, data: bytes) -> None:
        r = self._client.post(self._path("data", ref), json={"data": {"value": base64.b64encode(data).decode()}})
        if r.status_code >= 300:
            raise VaultError(f"Vault recusou escrita ({r.status_code})")

    def get(self, ref: str) -> bytes:
        r = self._client.get(self._path("data", ref))
        if r.status_code == 404:
            raise SecretNotFound(ref)
        if r.status_code >= 300:
            raise VaultError(f"Vault recusou leitura ({r.status_code})")
        return base64.b64decode(r.json()["data"]["data"]["value"])

    def delete(self, ref: str) -> None:
        r = self._client.delete(self._path("metadata", ref))
        if r.status_code >= 300 and r.status_code != 404:
            raise VaultError(f"Vault recusou exclusão ({r.status_code})")


# --------------------------------------------------------------------------- cofre


_MAGIC = b"FRA1"


def _pack(pfx: bytes, password: bytes) -> bytes:
    return _MAGIC + struct.pack(">H", len(password)) + password + pfx


def _unpack(blob: bytes) -> tuple[bytes, bytes]:
    if blob[:4] != _MAGIC:
        raise VaultError("formato de segredo de certificado desconhecido")
    (n,) = struct.unpack(">H", blob[4:6])
    return blob[6 + n :], blob[6 : 6 + n]


@dataclass
class CertificateMaterial:
    owner_ref: str
    info: CertificateInfo
    pfx: SecretBuffer
    password: SecretBuffer

    def wipe(self) -> None:
        self.pfx.wipe()
        self.password.wipe()


def _check_holder(info: CertificateInfo, expected: str) -> None:
    doc = cnpj_mod.normalize(expected)
    if len(doc) == 11 and doc.isdigit():
        if info.cpf != doc:
            raise CertificateMismatch(f"titular do certificado ({info.cpf or 'sem CPF'}) não é o CPF {doc}")
        return
    cnpj_mod.validate(doc)
    if not info.cnpj or cnpj_mod.root(info.cnpj) != cnpj_mod.root(doc):
        found = cnpj_mod.fmt(info.cnpj) if info.cnpj else "sem CNPJ"
        raise CertificateMismatch(f"titular do certificado ({found}) não é o CNPJ {cnpj_mod.fmt(doc)}")


def owner_ref_for_cnpj(cnpj: str) -> str:
    return f"cnpj:{cnpj_mod.validate(cnpj)}"


def owner_ref_for_procurador(alias: str) -> str:
    alias = alias.strip().lower()
    if not alias or not all(c.isalnum() or c in "-_." for c in alias):
        raise ValueError("alias de procurador deve conter apenas letras, números, '-', '_' ou '.'")
    return f"procurador:{alias}"


class CertificateVault:
    def __init__(
        self,
        store: SecretStore,
        session_factory: sessionmaker,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self.store = store
        self._sf = session_factory
        self._clock = clock

    # -- certificados -------------------------------------------------------

    def import_certificate(
        self,
        owner_ref: str,
        pfx: bytes,
        password: bytes,
        actor: str,
        allow_expired: bool = False,
        expected_holder: str | None = None,
    ) -> CertificateInfo:
        """Valida e guarda um PFX.

        ``expected_holder`` (CPF ou CNPJ) confere o titular do certificado do procurador:
        deve ser exatamente o documento que recebeu as procurações no e-CAC.
        """
        info = inspect_pfx(pfx, password)
        now = self._clock()
        if not allow_expired and not info.is_valid_at(now):
            raise CertificateExpired(f"certificado fora da validade ({info.not_before:%d/%m/%Y} a {info.not_after:%d/%m/%Y})")
        if owner_ref.startswith("cnpj:"):
            expected = owner_ref.split(":", 1)[1]
            if not info.cnpj:
                raise CertificateMismatch("certificado não contém CNPJ (não é e-CNPJ ICP-Brasil)")
            if cnpj_mod.root(info.cnpj) != cnpj_mod.root(expected):
                raise CertificateMismatch(
                    f"certificado pertence a {cnpj_mod.fmt(info.cnpj)}, não a {cnpj_mod.fmt(expected)}"
                )
        if expected_holder:
            _check_holder(info, expected_holder)
        self.store.put(owner_ref, _pack(pfx, password))
        with self._sf.begin() as s:
            row = s.execute(select(Certificate).where(Certificate.owner_ref == owner_ref)).scalar_one_or_none()
            if row is None:
                row = Certificate(owner_ref=owner_ref)
                s.add(row)
            row.subject_cn = info.subject_cn
            row.issuer_cn = info.issuer_cn
            row.serial_hex = info.serial_hex
            row.fingerprint_sha256 = info.fingerprint_sha256
            row.cert_cnpj = info.cnpj
            row.cert_cpf = info.cpf
            row.not_before = info.not_before
            row.not_after = info.not_after
            row.imported_by = actor
            row.imported_at = now
            audit.record(
                s, actor, "certificate.import", owner_ref,
                fingerprint=info.fingerprint_sha256, not_after=info.not_after.isoformat(),
            )
        return info

    @contextmanager
    def checkout(self, owner_ref: str, actor: str, purpose: str) -> Iterator[CertificateMaterial]:
        now = self._clock()
        denied: str | None = None
        with self._sf.begin() as s:
            meta = s.execute(select(Certificate).where(Certificate.owner_ref == owner_ref)).scalar_one_or_none()
            if meta is None:
                denied = "not_found"
            elif meta.not_after < now:
                denied = "expired"
            if denied:  # registra a negativa numa transação que é efetivada
                audit.record(s, actor, "certificate.checkout_denied", owner_ref, reason=denied, purpose=purpose)
        if denied == "not_found":
            raise SecretNotFound(f"nenhum certificado cadastrado para {owner_ref}")
        if denied == "expired":
            raise CertificateExpired(f"certificado de {owner_ref} venceu em {meta.not_after:%d/%m/%Y}")
        with self._sf.begin() as s:
            meta = s.execute(select(Certificate).where(Certificate.owner_ref == owner_ref)).scalar_one()
            meta.last_used_at = now
            audit.record(s, actor, "certificate.checkout", owner_ref, purpose=purpose, fingerprint=meta.fingerprint_sha256)
            info = CertificateInfo(
                subject_cn=meta.subject_cn, issuer_cn=meta.issuer_cn, serial_hex=meta.serial_hex,
                fingerprint_sha256=meta.fingerprint_sha256, not_before=meta.not_before,
                not_after=meta.not_after, cnpj=meta.cert_cnpj, cpf=meta.cert_cpf,
            )
        blob = bytearray(self.store.get(owner_ref))
        try:
            pfx, password = _unpack(bytes(blob))
        finally:
            for i in range(len(blob)):
                blob[i] = 0
        material = CertificateMaterial(owner_ref, info, SecretBuffer(pfx), SecretBuffer(password))
        del pfx, password
        try:
            yield material
        finally:
            material.wipe()

    def remove(self, owner_ref: str, actor: str) -> None:
        self.store.delete(owner_ref)
        with self._sf.begin() as s:
            row = s.execute(select(Certificate).where(Certificate.owner_ref == owner_ref)).scalar_one_or_none()
            if row is not None:
                s.delete(row)
            audit.record(s, actor, "certificate.remove", owner_ref)

    def list(self) -> list[Certificate]:
        with self._sf() as s:
            return list(s.execute(select(Certificate).order_by(Certificate.not_after)).scalars())

    def expiring(self, days: int) -> list[Certificate]:
        limit = self._clock() + timedelta(days=days)
        return [c for c in self.list() if c.not_after <= limit]

    # -- segredos genéricos (ex.: chave de integração do Domínio) ------------

    def put_secret(self, ref: str, value: bytes, actor: str) -> None:
        self.store.put(f"secret:{ref}", value)
        with self._sf.begin() as s:
            audit.record(s, actor, "secret.put", ref)

    def get_secret(self, ref: str, actor: str, purpose: str) -> SecretBuffer:
        value = self.store.get(f"secret:{ref}")
        with self._sf.begin() as s:
            audit.record(s, actor, "secret.read", ref, purpose=purpose)
        return SecretBuffer(value)


def build_store(settings: object, session_factory: sessionmaker) -> SecretStore:
    from ..config import Settings

    assert isinstance(settings, Settings)
    if settings.vault_backend == "hashicorp":
        if settings.vault_token is None:
            raise VaultError("FRA_VAULT_TOKEN (ou FRA_VAULT_TOKEN_FILE) é obrigatório para o backend hashicorp")
        return HashiCorpVaultStore(
            settings.vault_addr,
            settings.vault_token.get_secret_value(),
            settings.vault_mount,
            settings.vault_path_prefix,
            settings.vault_namespace,
        )
    if settings.master_key is None:
        raise VaultError("FRA_MASTER_KEY (ou FRA_MASTER_KEY_FILE) é obrigatório para o cofre local. Gere com: fra gen-master-key")
    return LocalEncryptedStore(session_factory, decode_master_key(settings.master_key.get_secret_value()))

