"""Modelo relacional (SQLAlchemy 2). SQLite para desenvolvimento, PostgreSQL em produção."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    inspect,
    text,
)
from sqlalchemy.engine import Engine
from sqlalchemy.types import TypeDecorator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from .domain import AuthMode, JobStatus


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass




class TZDateTime(TypeDecorator):
    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is not None and value.tzinfo is None:
            raise ValueError("datetime sem fuso horário")
        return value

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is not None and value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cnpj: Mapped[str] = mapped_column(String(14), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    obligations: Mapped[str] = mapped_column(String(200))  # CSV de Obligation
    auth_mode: Mapped[str] = mapped_column(String(20), default=AuthMode.OWN_CERTIFICATE.value)
    procurador_alias: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # Validade da procuração eletrônica outorgada no e-CAC (o cliente pode revogá-la antes).
    procuracao_valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Guarda suspensa (fiscalização, processo): nada desta empresa é descartado.
    retention_hold_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)
    dominio_linked: Mapped[bool] = mapped_column(Boolean, default=False)
    dominio_last_check: Mapped[datetime | None] = mapped_column(TZDateTime, nullable=True)
    dominio_status: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)

    jobs: Mapped[list["FetchJob"]] = relationship(back_populates="company")

    @property
    def credential_ref(self) -> str:
        if self.auth_mode == AuthMode.PROCURADOR.value:
            if not self.procurador_alias:
                raise ValueError(f"empresa {self.cnpj} em modo PROCURADOR sem alias de procurador")
            return f"procurador:{self.procurador_alias}"
        return f"cnpj:{self.cnpj}"


class StoredSecret(Base):
    """Segredos cifrados (envelope AES-256-GCM) do backend de cofre local."""

    __tablename__ = "stored_secrets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ref: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    kek_id: Mapped[str] = mapped_column(String(32))
    wrapped_dek: Mapped[bytes] = mapped_column(LargeBinary)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow, onupdate=utcnow)


class Certificate(Base):
    """Metadados (não sensíveis) dos certificados guardados no cofre."""

    __tablename__ = "certificates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_ref: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    subject_cn: Mapped[str] = mapped_column(String(300))
    issuer_cn: Mapped[str] = mapped_column(String(300))
    serial_hex: Mapped[str] = mapped_column(String(80))
    fingerprint_sha256: Mapped[str] = mapped_column(String(64))
    cert_cnpj: Mapped[str | None] = mapped_column(String(14), nullable=True)
    cert_cpf: Mapped[str | None] = mapped_column(String(11), nullable=True)
    not_before: Mapped[datetime] = mapped_column(TZDateTime)
    not_after: Mapped[datetime] = mapped_column(TZDateTime)
    imported_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)
    imported_by: Mapped[str] = mapped_column(String(120))
    last_used_at: Mapped[datetime | None] = mapped_column(TZDateTime, nullable=True)


class FetchJob(Base):
    __tablename__ = "fetch_jobs"
    __table_args__ = (UniqueConstraint("company_id", "obligation", "period", name="uq_job"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    obligation: Mapped[str] = mapped_column(String(30))
    period: Mapped[str] = mapped_column(String(7))
    status: Mapped[str] = mapped_column(String(20), default=JobStatus.PENDING.value, index=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    resume_token: Mapped[str | None] = mapped_column(String(200), nullable=True)  # ex.: id do pedido no ReceitanetBX
    next_attempt_at: Mapped[datetime | None] = mapped_column(TZDateTime, nullable=True, index=True)
    lease_until: Mapped[datetime | None] = mapped_column(TZDateTime, nullable=True)
    deadline: Mapped[datetime | None] = mapped_column(TZDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow, onupdate=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(TZDateTime, nullable=True)

    company: Mapped[Company] = relationship(back_populates="jobs")


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = (UniqueConstraint("company_id", "sha256", name="uq_receipt_content"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), index=True)
    obligation: Mapped[str] = mapped_column(String(30))
    period: Mapped[str] = mapped_column(String(7))
    kind: Mapped[str] = mapped_column(String(20))
    receipt_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    filename: Mapped[str] = mapped_column(String(255))
    content_type: Mapped[str] = mapped_column(String(100))
    storage_key: Mapped[str] = mapped_column(String(500))
    sha256: Mapped[str] = mapped_column(String(64))
    size: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(40))
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    fetched_at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow)

    company: Mapped[Company] = relationship()


class AlertNotification(Base):
    """Alertas já avisados por e-mail (evita repetir o mesmo aviso a cada ciclo)."""

    __tablename__ = "alert_notifications"

    key: Mapped[str] = mapped_column(String(300), primary_key=True)
    first_sent_at: Mapped[datetime] = mapped_column(TZDateTime)
    last_sent_at: Mapped[datetime] = mapped_column(TZDateTime)


class AuditEvent(Base):
    """Trilha de auditoria encadeada por hash (evidência de adulteração)."""

    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(TZDateTime, default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(80), index=True)
    target: Mapped[str] = mapped_column(String(200))
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


def make_engine(url: str) -> Engine:
    kwargs: dict[str, Any] = {"future": True}
    if url.startswith("sqlite"):
        path = url.split("///", 1)[-1]
        if path and path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        kwargs["connect_args"] = {"check_same_thread": False}
        if path in ("", ":memory:"):
            from sqlalchemy.pool import StaticPool

            kwargs["poolclass"] = StaticPool
    engine = create_engine(url, **kwargs)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _pragmas(dbapi_conn: Any, _: Any) -> None:  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=10000")
            cur.close()

    return engine


def make_session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


# Colunas adicionadas depois da primeira versão: (tabela, coluna, DDL do tipo).
_ADDED_COLUMNS = [
    ("companies", "procuracao_valid_until", "DATE"),
    ("companies", "retention_hold_reason", "VARCHAR(300)"),
]


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, column, ddl in _ADDED_COLUMNS:
            if column not in {c["name"] for c in insp.get_columns(table)}:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
