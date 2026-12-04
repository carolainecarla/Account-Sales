"""Orquestrador: planeja (empresa × obrigação × período), executa com retentativas e
armazena os recibos.

Ciclo (``run_cycle``):
1. ``plan``     — cria jobs que ainda não existem para os períodos encerrados na janela.
2. ``ingest``   — (modo pasta) importa o que o ReceitanetBX deixou na pasta monitorada.
3. ``run_due``  — reivindica jobs vencidos (lease), consulta a fonte e grava o resultado.

Garantias:
* Idempotência: um job por (empresa, obrigação, período) (constraint única); recibos
  deduplicados por SHA-256; pedidos do ReceitanetBX em andamento são retomados pelo
  ``resume_token`` em vez de duplicados.
* Concorrência: reivindicação por UPDATE condicional + lease; um worker que morre
  libera o job quando o lease expira.
* Certificado: retirado do cofre só para a chamada e descartado no fim do ``with``.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from . import audit
from . import cnpj as cnpj_mod
from .config import Settings
from .db import Company, FetchJob, Receipt, utcnow
from .domain import AuthMode, JobStatus, Obligation, Period
from .fiscal_calendar import delivery_deadline, periods_to_check
from .security.pfx import InvalidCertificate
from .security.vault import CertificateVault, SecretNotFound, VaultError
from .sources.base import CompanyRef, FetchedFile, FetchPending, ReceiptSource, SourceError
from .sources.dropfolder import DropFolderIngestor
from .storage import ReceiptStorage, build_key

log = logging.getLogger("fiscal_receipts.orchestrator")

_CLAIMABLE = (JobStatus.PENDING.value, JobStatus.NOT_FOUND.value)


@dataclass
class CycleStats:
    planned: int = 0
    executed: int = 0
    found: int = 0
    not_found: int = 0
    missing: int = 0
    failed: int = 0
    retry_scheduled: int = 0
    ingested: int = 0
    quarantined: int = 0
    messages: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        d = dict(self.__dict__)
        d.pop("messages")
        return d


class Orchestrator:
    def __init__(
        self,
        settings: Settings,
        session_factory: sessionmaker,
        vault: CertificateVault | None,
        storage: ReceiptStorage,
        sources: list[ReceiptSource],
        dropfolder: DropFolderIngestor | None = None,
        clock: Callable[[], datetime] = utcnow,
        actor: str = "worker",
    ) -> None:
        self.settings = settings
        self._sf = session_factory
        self.vault = vault
        self.storage = storage
        self.sources = sources
        self.dropfolder = dropfolder
        self._clock = clock
        self.actor = actor

    # ------------------------------------------------------------------ planejamento

    def _source_for(self, obligation: Obligation) -> ReceiptSource | None:
        return next((s for s in self.sources if s.supports(obligation)), None)

    def _deadline_dt(self, obligation: Obligation, period: Period) -> datetime:
        d = delivery_deadline(obligation, period, self.settings.deadline_rules)
        return datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=self._clock().tzinfo)

    def plan(self) -> int:
        today = self._clock().date()
        now = self._clock()
        created = 0
        with self._sf() as s:
            companies = list(s.execute(select(Company).where(Company.active.is_(True))).scalars())
        for company in companies:
            with self._sf.begin() as s:
                existing = {
                    (o, p)
                    for o, p in s.execute(
                        select(FetchJob.obligation, FetchJob.period).where(FetchJob.company_id == company.id)
                    )
                }
                for obligation in Obligation.parse_list(company.obligations):
                    for period in periods_to_check(
                        obligation, today, self.settings.lookback_months, self.settings.lookback_years
                    ):
                        if (obligation.value, str(period)) in existing:
                            continue
                        try:
                            with s.begin_nested():
                                s.add(FetchJob(
                                    company_id=company.id, obligation=obligation.value, period=str(period),
                                    status=JobStatus.PENDING.value, next_attempt_at=now,
                                    deadline=self._deadline_dt(obligation, period),
                                ))
                            created += 1
                        except IntegrityError:  # outro planejador criou em paralelo
                            pass
        return created

    # ------------------------------------------------------------------ pasta monitorada

    def ingest_dropfolder(self) -> tuple[int, int]:
        """Importa o que o ReceitanetBX deixou na pasta. Retorna (lotes importados, arquivos em quarentena)."""
        if self.dropfolder is None:
            return 0, 0
        result = self.dropfolder.scan()
        quarantined = len(result.quarantined)
        ingested = 0
        with self._sf() as s:
            companies = list(s.execute(select(Company)).scalars())
        by_cnpj = {c.cnpj: c for c in companies}

        def company_for(cnpj: str) -> Company | None:
            if cnpj in by_cnpj:
                return by_cnpj[cnpj]
            same_root = [c for c in companies if cnpj_mod.root(c.cnpj) == cnpj_mod.root(cnpj)]
            return same_root[0] if len(same_root) == 1 else None

        from .retention import is_expired

        today = self._clock().date()
        for group in result.groups:
            unknown: set[str] = set()
            expired: set[str] = set()
            try:
                for batch in group.batches:
                    ident = batch.identity
                    company = company_for(ident.cnpj)
                    if company is None:
                        unknown.add(cnpj_mod.fmt(ident.cnpj))
                        continue
                    if not company.retention_hold_reason and is_expired(
                            ident.obligation, ident.period, today, self.settings.retention_years,
                            self.settings.deadline_rules):
                        expired.add(f"{cnpj_mod.fmt(ident.cnpj)} {ident.period}")
                        continue
                    with self._sf.begin() as s:
                        job = self._get_or_create_job(s, company.id, ident.obligation, ident.period)
                        n = self._store_files(s, company, ident.obligation, ident.period, batch.files,
                                              "receitanet-pasta")
                        kind = {True: " (retificadora)", False: " (original)"}.get(ident.retificadora, "")
                        self._finish(job, JobStatus.FOUND, f"importado da pasta: {len(batch.files)} arquivo(s){kind}")
                        audit.record(s, self.actor, "receipt.ingest",
                                     f"{company.cnpj}/{ident.obligation}/{ident.period}",
                                     files=len(batch.files), new_files=n, origin=group.key)
                    ingested += 1
            except Exception:  # noqa: BLE001 - erro de storage/banco: fica na inbox e tenta no próximo ciclo
                log.exception("falha ao importar o grupo %s; ficará na inbox", group.key)
                self.dropfolder.discard_staging(group)
                continue
            reasons = []
            if unknown:
                reasons.append("CNPJ não cadastrado: " + ", ".join(sorted(unknown))
                               + " — cadastre a empresa e rode 'fra pasta reprocessar'")
            if expired:
                reasons.append(f"fora do prazo de guarda ({self.settings.retention_years} anos): "
                               + ", ".join(sorted(expired))
                               + " — se a empresa está sob fiscalização, rode 'fra empresa reter' e reprocesse")
            if reasons:
                # O que era válido já foi gravado (e é deduplicado no reprocessamento).
                self.dropfolder.quarantine_group(group, "; ".join(reasons))
                quarantined += len(group.origins)
            else:
                self.dropfolder.mark_processed(group)
        return ingested, quarantined

    def _get_or_create_job(self, s: Any, company_id: int, obligation: Obligation, period: Period) -> FetchJob:
        job = s.execute(select(FetchJob).where(
            FetchJob.company_id == company_id, FetchJob.obligation == obligation.value, FetchJob.period == str(period)
        )).scalar_one_or_none()
        if job is None:
            job = FetchJob(company_id=company_id, obligation=obligation.value, period=str(period),
                           status=JobStatus.PENDING.value, deadline=self._deadline_dt(obligation, period))
            s.add(job)
            s.flush()
        return job

    # ------------------------------------------------------------------ execução

    def _claim(self, limit: int) -> list[int]:
        now = self._clock()
        due = or_(
            and_(FetchJob.status.in_(_CLAIMABLE), or_(FetchJob.next_attempt_at.is_(None), FetchJob.next_attempt_at <= now)),
            and_(FetchJob.status == JobStatus.RUNNING.value, FetchJob.lease_until < now),
        )
        claimed: list[int] = []
        with self._sf.begin() as s:
            query = (
                select(FetchJob.id).join(Company).where(due, Company.active.is_(True))
                .order_by(FetchJob.next_attempt_at, FetchJob.id).limit(limit)
            )
            if s.bind is not None and s.bind.dialect.name == "postgresql":
                # workers concorrentes pulam as linhas já travadas em vez de disputá-las
                query = query.with_for_update(skip_locked=True, of=FetchJob)
            candidates = list(s.execute(query).scalars())
            for job_id in candidates:
                res = s.execute(
                    update(FetchJob).where(FetchJob.id == job_id, due)
                    .values(status=JobStatus.RUNNING.value,
                            lease_until=now + timedelta(minutes=self.settings.lease_minutes))
                )
                if res.rowcount == 1:
                    claimed.append(job_id)
        return claimed

    def run_due(self, limit: int = 500) -> CycleStats:
        stats = CycleStats()
        ids = self._claim(limit)
        if not ids:
            return stats
        with ThreadPoolExecutor(max_workers=max(1, self.settings.workers), thread_name_prefix="fra-job") as pool:
            for status in pool.map(self._execute_safe, ids):
                stats.executed += 1
                if status is JobStatus.FOUND:
                    stats.found += 1
                elif status is JobStatus.NOT_FOUND:
                    stats.not_found += 1
                elif status is JobStatus.MISSING:
                    stats.missing += 1
                elif status is JobStatus.FAILED:
                    stats.failed += 1
                else:
                    stats.retry_scheduled += 1
        return stats

    def _execute_safe(self, job_id: int) -> JobStatus:
        try:
            return self.execute(job_id)
        except Exception:  # noqa: BLE001 - nunca derrubar o worker por um job
            log.exception("erro inesperado no job %s", job_id)
            with self._sf.begin() as s:
                job = s.get(FetchJob, job_id)
                if job is not None:
                    return self._retry(job, "erro interno inesperado (ver logs)")
            return JobStatus.FAILED

    def execute(self, job_id: int) -> JobStatus:
        with self._sf() as s:
            job = s.get(FetchJob, job_id)
            if job is None:
                return JobStatus.FAILED
            company = s.get(Company, job.company_id)
            assert company is not None
            obligation, period, resume = Obligation(job.obligation), Period.parse(job.period), job.resume_token
            ref = CompanyRef(company.cnpj, company.name, company.auth_mode)

        source = self._source_for(obligation)
        target = f"{company.cnpj}/{obligation}/{period}"
        try:
            if source is None:
                raise _Permanent(f"nenhuma fonte habilitada para {obligation.label}")
            if source.requires_certificate:
                if self.vault is None:
                    raise _Permanent("cofre de certificados não configurado")
                with self.vault.checkout(company.credential_ref, self.actor, f"{source.name}:{target}") as material:
                    outcome = source.fetch(ref, obligation, period, material, resume)
            else:
                outcome = source.fetch(ref, obligation, period, None, resume)
        except FetchPending as exc:
            with self._sf.begin() as s:
                job = s.get(FetchJob, job_id)
                job.resume_token = exc.resume_token
                return self._retry(job, str(exc), pending=True)
        except SourceError as exc:
            with self._sf.begin() as s:
                job = s.get(FetchJob, job_id)
                if exc.transient:
                    return self._retry(job, str(exc))
                message = str(exc)
                if company.auth_mode == AuthMode.PROCURADOR.value:
                    message += (" | Modo procurador: se só esta empresa falhou, confira se a procuração "
                                "eletrônica dela continua válida no e-CAC; se todas falharam, o problema "
                                "é o certificado do escritório.")
                return self._fail(s, job, message, target)
        except (_Permanent, SecretNotFound, InvalidCertificate, VaultError, ValueError) as exc:
            with self._sf.begin() as s:
                return self._fail(s, s.get(FetchJob, job_id), str(exc), target)

        with self._sf.begin() as s:
            job = s.get(FetchJob, job_id)
            company = s.get(Company, job.company_id)
            if outcome.found:
                n = self._store_files(s, company, obligation, period, outcome.files, source.name)
                self._finish(job, JobStatus.FOUND, outcome.message or f"{n} arquivo(s)")
                audit.record(s, self.actor, "receipt.fetch", target, source=source.name, files=len(outcome.files))
                return JobStatus.FOUND
            return self._not_found(job, outcome.message)

    # ------------------------------------------------------------------ transições

    def _finish(self, job: FetchJob, status: JobStatus, message: str) -> None:
        job.status = status.value
        job.last_message = message[:2000]
        job.last_error = None
        job.lease_until = None
        job.next_attempt_at = None
        job.resume_token = None
        job.completed_at = self._clock()

    def _not_found(self, job: FetchJob, message: str) -> JobStatus:
        now = self._clock()
        job.attempts = 0
        job.lease_until = None
        job.last_error = None
        job.resume_token = None
        job.last_message = (message or "recibo não localizado")[:2000]
        grace = timedelta(days=self.settings.grace_days)
        if job.deadline is not None and now > job.deadline + grace:
            job.status = JobStatus.MISSING.value
            job.next_attempt_at = None
            job.completed_at = now
            return JobStatus.MISSING
        job.status = JobStatus.NOT_FOUND.value
        job.next_attempt_at = now + timedelta(hours=self.settings.recheck_hours)
        return JobStatus.NOT_FOUND

    def _retry(self, job: FetchJob, error: str, pending: bool = False) -> JobStatus:
        now = self._clock()
        job.attempts += 1
        job.last_error = error[:2000]
        job.lease_until = None
        if job.attempts >= self.settings.max_attempts and not pending:
            job.status = JobStatus.FAILED.value
            job.next_attempt_at = None
            job.completed_at = now
            return JobStatus.FAILED
        if pending:
            delay = 600.0
        else:
            delay = min(self.settings.backoff_base_seconds * 2 ** (job.attempts - 1), self.settings.backoff_max_seconds)
            delay *= random.uniform(0.8, 1.2)
        job.status = JobStatus.PENDING.value
        job.next_attempt_at = now + timedelta(seconds=delay)
        return JobStatus.PENDING

    def _fail(self, s: Any, job: FetchJob, error: str, target: str) -> JobStatus:
        job.status = JobStatus.FAILED.value
        job.last_error = error[:2000]
        job.lease_until = None
        job.next_attempt_at = None
        job.completed_at = self._clock()
        audit.record(s, self.actor, "job.failed", target, error=error[:300])
        return JobStatus.FAILED

    def _store_files(
        self, s: Any, company: Company, obligation: Obligation, period: Period,
        files: list[FetchedFile], source: str,
    ) -> int:
        def put(key: str, f: FetchedFile) -> None:
            if f.path is not None:
                self.storage.put_file(key, f.path, f.content_type)
            else:
                self.storage.put(key, f.content, f.content_type)

        stored = 0
        for f in files:
            sha = f.sha256()
            existing = s.execute(
                select(Receipt).where(Receipt.company_id == company.id, Receipt.sha256 == sha)
            ).scalar_one_or_none()
            if existing is not None:
                if not self.storage.exists(existing.storage_key):  # autocorreção se o objeto sumiu do storage
                    put(existing.storage_key, f)
                continue
            key = build_key(company.cnpj, obligation.value, str(period), f.filename, sha)
            if not self.storage.exists(key):
                put(key, f)
            s.add(Receipt(
                company_id=company.id, obligation=obligation.value, period=str(period), kind=f.kind.value,
                receipt_number=f.receipt_number, filename=f.filename, content_type=f.content_type,
                storage_key=key, sha256=sha, size=f.size, source=source, meta=f.meta,
            ))
            stored += 1
        return stored

    # ------------------------------------------------------------------ operações

    def run_cycle(self) -> CycleStats:
        planned = self.plan()
        ingested, quarantined = self.ingest_dropfolder()
        stats = self.run_due()
        stats.planned, stats.ingested, stats.quarantined = planned, ingested, quarantined
        log.info("ciclo concluído: %s", stats.as_dict())
        return stats

    def retry_job(self, job_id: int, actor: str) -> None:
        with self._sf.begin() as s:
            job = s.get(FetchJob, job_id)
            if job is None:
                raise KeyError(job_id)
            job.status = JobStatus.PENDING.value
            job.attempts = 0
            job.next_attempt_at = self._clock()
            job.lease_until = None
            audit.record(s, actor, "job.retry", f"job:{job_id}")

    def reopen_for_credential(self, credential_ref: str, actor: str) -> int:
        """Após trocar/renovar um certificado, reabre os jobs que falharam por causa dele."""
        n = 0
        with self._sf.begin() as s:
            for company in s.execute(select(Company)).scalars():
                try:
                    if company.credential_ref != credential_ref:
                        continue
                except ValueError:
                    continue
                for job in s.execute(select(FetchJob).where(
                    FetchJob.company_id == company.id, FetchJob.status == JobStatus.FAILED.value
                )).scalars():
                    job.status, job.attempts, job.next_attempt_at = JobStatus.PENDING.value, 0, self._clock()
                    n += 1
            if n:
                audit.record(s, actor, "job.reopen", credential_ref, jobs=n)
        return n

    def alerts(self) -> dict[str, Any]:
        with self._sf() as s:
            rows = s.execute(
                select(FetchJob, Company).join(Company)
                .where(FetchJob.status.in_([JobStatus.MISSING.value, JobStatus.FAILED.value]), Company.active.is_(True))
                .order_by(Company.name, FetchJob.obligation, FetchJob.period)
            ).all()
            active = list(s.execute(select(Company).where(Company.active.is_(True))).scalars())
        missing = [(c, j) for j, c in rows if j.status == JobStatus.MISSING.value]
        failed = [(c, j) for j, c in rows if j.status == JobStatus.FAILED.value]
        expiring = self.vault.expiring(self.settings.cert_expiry_warning_days) if self.vault else []

        from .companies import procuracao_alerts

        dependents: dict[str, list[Company]] = {}
        for c in active:
            try:
                dependents.setdefault(c.credential_ref, []).append(c)
            except ValueError:
                continue
        return {
            "missing": missing,
            "failed": failed,
            "expiring_certificates": expiring,
            "procuracoes": procuracao_alerts(
                self._sf, self._clock().date(), self.settings.procuracao_expiry_warning_days
            ),
            "certificate_dependents": {ref: len(cs) for ref, cs in dependents.items()},
            "diagnoses": self._diagnose(failed, dependents),
        }

    @staticmethod
    def _diagnose(failed: list[tuple[Company, FetchJob]], dependents: dict[str, list[Company]]) -> list[str]:
        """Distingue falha do certificado do escritório de falha de procuração de um cliente."""
        out: list[str] = []
        failing: dict[str, set[str]] = {}
        for c, _ in failed:
            if c.auth_mode == AuthMode.PROCURADOR.value:
                failing.setdefault(c.credential_ref, set()).add(c.cnpj)
        for ref, cnpjs in failing.items():
            total = len(dependents.get(ref, []))
            if total >= 2 and len(cnpjs) >= 0.8 * total:
                out.append(f"{ref}: {len(cnpjs)} de {total} empresas com erro — provável problema no "
                           "certificado do escritório (validade, revogação ou senha).")
            else:
                names = ", ".join(cnpj_mod.fmt(c) for c in sorted(cnpjs))
                out.append(f"{ref}: erro em {len(cnpjs)} de {total} empresas ({names}) — confira as "
                           "procurações dessas empresas no e-CAC.")
        return out


class _Permanent(Exception):
    pass
