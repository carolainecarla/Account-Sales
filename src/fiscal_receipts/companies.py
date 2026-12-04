"""Cadastro da carteira de empresas e vínculo com o Domínio."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from . import audit
from . import cnpj as cnpj_mod
from .db import Company, utcnow
from .domain import AuthMode, Obligation
from .security.vault import CertificateVault, owner_ref_for_procurador
from .sources.dominio import DominioClient, DominioError


def _alias(raw: str) -> str:
    return owner_ref_for_procurador(raw).split(":", 1)[1]


def parse_date(raw: str | None) -> date | None:
    """Aceita AAAA-MM-DD ou DD/MM/AAAA; vazio = None."""
    raw = (raw or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"data inválida: {raw!r} (use AAAA-MM-DD ou DD/MM/AAAA)")


def upsert_company(
    sf: sessionmaker,
    cnpj: str,
    name: str,
    obligations: list[Obligation],
    actor: str,
    auth_mode: AuthMode | None = None,
    procurador_alias: str | None = None,
    active: bool = True,
    procuracao_valid_until: date | None = None,
    default_procurador: str | None = None,
) -> tuple[Company, bool]:
    """Cria ou atualiza uma empresa.

    Sem ``auth_mode`` explícito: uma empresa existente mantém o modo atual; uma nova usa
    PROCURADOR com ``default_procurador`` quando ele estiver configurado (padrão do
    escritório) e o A1 da própria empresa caso contrário.
    """
    value = cnpj_mod.validate(cnpj)
    if not obligations:
        raise ValueError("informe ao menos uma obrigação")
    with sf.begin() as s:
        row = s.execute(select(Company).where(Company.cnpj == value)).scalar_one_or_none()
        created = row is None
        if auth_mode is None:
            if procurador_alias:
                auth_mode = AuthMode.PROCURADOR
            elif not created:
                auth_mode = AuthMode(row.auth_mode)
                procurador_alias = row.procurador_alias
            elif default_procurador:
                auth_mode, procurador_alias = AuthMode.PROCURADOR, default_procurador
            else:
                auth_mode = AuthMode.OWN_CERTIFICATE
        if auth_mode is AuthMode.PROCURADOR:
            procurador_alias = procurador_alias or default_procurador
            if not procurador_alias:
                raise ValueError("modo PROCURADOR exige o alias do certificado do procurador")
            procurador_alias = _alias(procurador_alias)
        if created:
            row = Company(cnpj=value)
            s.add(row)
        row.name = name.strip()[:200]
        row.obligations = ",".join(o.value for o in obligations)
        row.auth_mode = auth_mode.value
        row.procurador_alias = procurador_alias if auth_mode is AuthMode.PROCURADOR else None
        if procuracao_valid_until is not None:
            row.procuracao_valid_until = procuracao_valid_until
        row.active = active
        s.flush()
        audit.record(s, actor, "company.create" if created else "company.update", value,
                     obligations=row.obligations, auth_mode=row.auth_mode,
                     procuracao_valid_until=str(row.procuracao_valid_until or ""))
    return row, created


def switch_to_procurador(
    sf: sessionmaker,
    alias: str,
    actor: str,
    cnpjs: list[str] | None = None,
    valid_until: date | None = None,
) -> int:
    """Passa empresas para o modo PROCURADOR (todas as ativas se ``cnpjs`` for None)."""
    alias = _alias(alias)
    wanted = {cnpj_mod.validate(c) for c in cnpjs} if cnpjs else None
    n = 0
    with sf.begin() as s:
        q = select(Company)
        if wanted is None:
            q = q.where(Company.active.is_(True))
        for row in s.execute(q).scalars():
            if wanted is not None and row.cnpj not in wanted:
                continue
            row.auth_mode, row.procurador_alias = AuthMode.PROCURADOR.value, alias
            if valid_until is not None:
                row.procuracao_valid_until = valid_until
            n += 1
            if wanted is not None:
                wanted.discard(row.cnpj)
        if wanted:
            raise ValueError("CNPJ não cadastrado: " + ", ".join(cnpj_mod.fmt(c) for c in sorted(wanted)))
        audit.record(s, actor, "company.switch_to_procurador", f"procurador:{alias}", companies=n)
    return n


@dataclass
class ProcuracaoAlert:
    company: Company
    valid_until: date
    days_left: int

    @property
    def expired(self) -> bool:
        return self.days_left < 0


def procuracao_alerts(sf: sessionmaker, today: date, warning_days: int) -> list[ProcuracaoAlert]:
    """Procurações vencidas ou vencendo em ``warning_days`` (só empresas ativas em modo PROCURADOR)."""
    limit = today + timedelta(days=warning_days)
    with sf() as s:
        rows = s.execute(
            select(Company).where(
                Company.active.is_(True),
                Company.auth_mode == AuthMode.PROCURADOR.value,
                Company.procuracao_valid_until.is_not(None),
                Company.procuracao_valid_until <= limit,
            ).order_by(Company.procuracao_valid_until)
        ).scalars()
        return [ProcuracaoAlert(c, c.procuracao_valid_until, (c.procuracao_valid_until - today).days) for c in rows]


@dataclass
class ImportReport:
    created: int = 0
    updated: int = 0
    errors: list[str] = field(default_factory=list)


def import_csv(sf: sessionmaker, text: str, actor: str, default_procurador: str | None = None) -> ImportReport:
    """Colunas: cnpj, nome, obrigacoes (separadas por '|' ou ','), modo, procurador,
    procuracao_validade (opcional). ``modo`` vazio segue a regra de ``upsert_company``.

    Aceita ';' ou ',' como delimitador (export do Domínio/Excel costuma usar ';').
    """
    report = ImportReport()
    dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=";,")
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    for line_no, row in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        try:
            obligations = Obligation.parse_list(row.get("obrigacoes", "").replace("|", ","))
            mode = AuthMode(row["modo"].upper()) if row.get("modo") else None
            _, created = upsert_company(
                sf, row.get("cnpj", ""), row.get("nome", ""), obligations, actor, mode,
                row.get("procurador") or None,
                procuracao_valid_until=parse_date(row.get("procuracao_validade")),
                default_procurador=default_procurador,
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
