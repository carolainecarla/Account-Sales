"""Leitura e validação de certificados A1 (PKCS#12) e criação de contexto mTLS.

- Extrai CNPJ/CPF do titular segundo o padrão ICP-Brasil (DOC-ICP-04):
  SubjectAltName/otherName 2.16.76.1.3.3 = CNPJ (e-CNPJ) e
  2.16.76.1.3.1 = dados do titular PF, cujas posições 9..19 são o CPF (e-CPF).
- Cria ``ssl.SSLContext`` para autenticação mútua sem gravar a chave em disco:
  a chave é recifrada com uma senha efêmera e entregue ao OpenSSL via ``memfd``
  (arquivo anônimo em memória, Linux). Fallback: arquivo temporário 0600 apagado
  imediatamente após a carga.
"""

from __future__ import annotations

import hashlib
import os
import re
import secrets
import ssl
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.serialization import pkcs12
from cryptography.x509.oid import NameOID

from .. import cnpj as cnpj_mod

OID_ICP_CNPJ = x509.ObjectIdentifier("2.16.76.1.3.3")
OID_ICP_PF = x509.ObjectIdentifier("2.16.76.1.3.1")


class InvalidCertificate(ValueError):
    pass


@dataclass(frozen=True)
class CertificateInfo:
    subject_cn: str
    issuer_cn: str
    serial_hex: str
    fingerprint_sha256: str
    not_before: datetime
    not_after: datetime
    cnpj: str | None
    cpf: str | None

    def is_valid_at(self, when: datetime) -> bool:
        return self.not_before <= when <= self.not_after

    def days_left(self, when: datetime) -> int:
        return (self.not_after - when).days


def _der_value(data: bytes) -> bytes:
    """Decodifica um TLV DER simples, descendo por wrappers [0] EXPLICIT."""
    if len(data) < 2:
        return data
    tag = data[0]
    length = data[1]
    idx = 2
    if length & 0x80:
        n = length & 0x7F
        length = int.from_bytes(data[2 : 2 + n], "big")
        idx = 2 + n
    content = data[idx : idx + length]
    if tag == 0xA0:  # [0] EXPLICIT
        return _der_value(content)
    return content


def _ascii(raw: bytes) -> str:
    return raw.decode("latin-1", errors="ignore")


def _first_cn(name: x509.Name) -> str:
    attrs = name.get_attributes_for_oid(NameOID.COMMON_NAME)
    return str(attrs[0].value) if attrs else name.rfc4514_string()


def _extract_ids(cert: x509.Certificate) -> tuple[str | None, str | None]:
    found_cnpj: str | None = None
    found_cpf: str | None = None
    try:
        san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        for other in san.get_values_for_type(x509.OtherName):
            value = _ascii(_der_value(other.value)).strip()
            if other.type_id == OID_ICP_CNPJ:
                candidate = cnpj_mod.normalize(value)[:14]
                if cnpj_mod.is_valid(candidate):
                    found_cnpj = candidate
            elif other.type_id == OID_ICP_PF and len(value) >= 19:
                cpf = value[8:19]
                if cpf.isdigit():
                    found_cpf = cpf
    except x509.ExtensionNotFound:
        pass
    if found_cnpj is None:
        # Fallback: muitos e-CNPJ trazem "RAZAO SOCIAL:CNPJ" no CN.
        m = re.search(r":([0-9A-Z]{12}[0-9]{2})\b", _first_cn(cert.subject).upper())
        if m and cnpj_mod.is_valid(m.group(1)):
            found_cnpj = m.group(1)
    return found_cnpj, found_cpf


def load_pfx(pfx: bytes, password: bytes) -> pkcs12.PKCS12KeyAndCertificates:
    try:
        bundle = pkcs12.load_pkcs12(pfx, password)
    except (ValueError, TypeError) as exc:
        raise InvalidCertificate("não foi possível abrir o PFX (arquivo corrompido ou senha incorreta)") from exc
    if bundle.key is None or bundle.cert is None:
        raise InvalidCertificate("PFX não contém chave privada e certificado")
    return bundle


def inspect_pfx(pfx: bytes, password: bytes) -> CertificateInfo:
    bundle = load_pfx(pfx, password)
    cert = bundle.cert.certificate  # type: ignore[union-attr]
    found_cnpj, found_cpf = _extract_ids(cert)
    return CertificateInfo(
        subject_cn=_first_cn(cert.subject),
        issuer_cn=_first_cn(cert.issuer),
        serial_hex=format(cert.serial_number, "x"),
        fingerprint_sha256=cert.fingerprint(hashes.SHA256()).hex(),
        not_before=cert.not_valid_before_utc,
        not_after=cert.not_valid_after_utc,
        cnpj=found_cnpj,
        cpf=found_cpf,
    )


def _pem_bundle(pfx: bytes, password: bytes, ephemeral: bytes) -> bytes:
    bundle = load_pfx(pfx, password)
    key_pem = bundle.key.private_bytes(  # type: ignore[union-attr]
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(ephemeral),
    )
    parts = [key_pem, bundle.cert.certificate.public_bytes(serialization.Encoding.PEM)]  # type: ignore[union-attr]
    parts += [c.certificate.public_bytes(serialization.Encoding.PEM) for c in bundle.additional_certs]
    return b"".join(parts)


def ssl_context_from_pfx(pfx: bytes, password: bytes, ca_bundle: Path | None = None) -> ssl.SSLContext:
    """Contexto TLS cliente com verificação do servidor e certificado A1 para mTLS."""
    ctx = ssl.create_default_context(cafile=str(ca_bundle) if ca_bundle else None)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ephemeral = secrets.token_bytes(32).hex().encode()
    pem = bytearray(_pem_bundle(pfx, password, ephemeral))
    try:
        if hasattr(os, "memfd_create"):
            fd = os.memfd_create("fra-a1", 0)
            try:
                os.write(fd, pem)
                ctx.load_cert_chain(f"/proc/self/fd/{fd}", password=ephemeral)
            finally:
                os.close(fd)
        else:  # pragma: no cover - plataformas sem memfd
            with tempfile.TemporaryDirectory(prefix="fra-") as tmp:
                path = Path(tmp) / "a1.pem"
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                try:
                    os.write(fd, pem)
                finally:
                    os.close(fd)
                try:
                    ctx.load_cert_chain(str(path), password=ephemeral)
                finally:
                    path.unlink(missing_ok=True)
    finally:
        for i in range(len(pem)):
            pem[i] = 0
    return ctx


def fingerprint(pfx: bytes) -> str:
    return hashlib.sha256(pfx).hexdigest()


def now_utc() -> datetime:
    return datetime.now(timezone.utc)
