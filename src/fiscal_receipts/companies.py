"""Cadastro da carteira de empresas e vínculo com o Domínio."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from . import audit
from . import cnpj as cnpj_mod
from .db import Company, utcnow
from .domain import AuthMode, Obligation
from .security.vault import CertificateVault, owner_ref_for_procurador
from .sources.dominio import DominioClient, DominioError


def upsert_company(
    sf: sessionmaker,
    cnpj: str,
    name: str,
    obligations: list[Obligation],
    actor: str,
    auth_mode: AuthMode = AuthMode.OWN_CERTIFICATE,
    procurador_alias: str | None = None,
    active: bool = True,
) -> tuple[Company, bool]:
    value = cnpj_mod.validate(cnpj)
    if not obligations:
        raise ValueError("informe ao menos uma obrigação")
    if auth_mode is AuthMode.PROCURADOR:
        if not procurador_alias:
            raise ValueError("modo PROCURADOR exige o alias do certificado do procurador")
        procurador_alias = owner_ref_for_procurador(procurador_alias).split(":", 1)[1]
    with sf.begin() as s:
        row = s.execute(select(Company).where(Company.cnpj == value)).scalar_one_or_none()
        created = row is None
        if created:
            row = Company(cnpj=value)
            s.add(row)
        row.name = name.strip()[:200]
        row.obligations = ",".join(o.value for o in obligations)
        row.auth_mode = auth_mode.value
        row.procurador_alias = procurador_alias if auth_mode is AuthMode.PROCURADOR else None
        row.active = active
        s.flush()
        audit.record(s, actor, "company.create" if created else "company.update", value,
                     obligations=row.obligations, auth_mode=row.auth_mode)
    return row, created


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    errors: list[str] = field(default_factory=list)


def import_csv(sf: sessionmaker, text: str, actor: str) -> ImportReport:
    """Colunas: cnpj, nome, obrigacoes (separadas por '|' ou ','), modo, procurador.

    Aceita ';' ou ',' como delimitador (export do Domínio/Excel costuma usar ';').
    """
    report = ImportReport()
    dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=";,")
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    for line_no, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        try:
            obligations = Obligation.parse_list(row.get("obrigacoes", "").replace("|", ","))
            mode = AuthMode((row.get("modo") or AuthMode.OWN_CERTIFICATE.value).upper())
            _, created = upsert_company(
                sf, row.get("cnpj", ""), row.get("nome", ""), obligations, actor, mode, row.get("procurador") or None
            )
            if created:
                report.created += 1
            else:
                report.updated += 1
        except (ValueError, KeyError) as exc:
            report.errors.append(f"linha {line_no}: {exc}")
    return report


def dominio_secret_ref(cnpj: str) -> str:
    return f"dominio-integration-key:{cnpj_mod.validate(cnpj)}"


def link_dominio(sf: sessionmaker, vault: CertificateVault, client: DominioClient, cnpj: str, client_key: str, actor: str) -> None:
    integration_key = client.enable_activation(client_key)
    vault.put_secret(dominio_secret_ref(cnpj), integration_key.encode(), actor)
    with sf.begin() as s:
        company = s.execute(select(Company).where(Company.cnpj == cnpj_mod.validate(cnpj))).scalar_one()
        company.dominio_linked = True
        company.dominio_status = "vinculado"
        company.dominio_last_check = utcnow()


def check_dominio(sf: sessionmaker, vault: CertificateVault, client: DominioClient, actor: str) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    with sf() as s:
        companies = list(s.execute(select(Company).where(Company.dominio_linked.is_(True))).scalars())
    for c in companies:
        try:
            with vault.get_secret(dominio_secret_ref(c.cnpj), actor, "dominio.activation_info") as key:
                info = client.activation_info(key.reveal().decode())
            status = "ok: " + ", ".join(f"{k}={v}" for k, v in list(info.items())[:3])
        except (DominioError, Exception) as exc:  # noqa: BLE001
            status = f"erro: {exc}"
        with sf.begin() as s:
            row = s.get(Company, c.id)
            row.dominio_status = status[:200]
            row.dominio_last_check = utcnow()
        results.append((c.cnpj, status))
    return results
