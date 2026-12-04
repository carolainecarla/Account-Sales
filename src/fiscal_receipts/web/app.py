"""Dashboard web (FastAPI + Jinja2, renderizado no servidor).

Segurança: HTTP Basic sobre TLS (coloque atrás de um proxy HTTPS), senhas scrypt,
bloqueio após tentativas falhas, CSRF em POST, cabeçalhos restritivos e auditoria de
todo download de recibo (LGPD: quem acessou dados de qual cliente e quando).
"""

from __future__ import annotations

import secrets
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select

from .. import audit
from .. import cnpj as cnpj_mod
from ..bootstrap import AppContext
from ..db import AuditEvent, Certificate, Company, FetchJob, Receipt, utcnow
from ..domain import JobStatus, Obligation
from .auth import csrf_token, parse_users, verify_password

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
TEMPLATES.env.filters["cnpj"] = cnpj_mod.fmt

STATUS_LABEL = {
    "FOUND": "Recibo obtido", "NOT_FOUND": "Aguardando entrega", "MISSING": "Ausente (prazo vencido)",
    "FAILED": "Erro", "PENDING": "Na fila", "RUNNING": "Executando",
}
TEMPLATES.env.globals["STATUS_LABEL"] = STATUS_LABEL
TEMPLATES.env.globals["Obligation"] = Obligation
TEMPLATES.env.globals["now"] = utcnow


class _Throttle:
    def __init__(self, limit: int = 10, window: float = 900) -> None:
        self._limit, self._window = limit, window
        self._fails: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def blocked(self, key: str) -> bool:
        with self._lock:
            now = time.monotonic()
            self._fails[key] = [t for t in self._fails[key] if now - t < self._window]
            return len(self._fails[key]) >= self._limit

    def fail(self, key: str) -> None:
        with self._lock:
            self._fails[key].append(time.monotonic())


def create_app(ctx: AppContext) -> FastAPI:
    app = FastAPI(title="Automatizador de Recibos Fiscais", docs_url=None, redoc_url=None, openapi_url=None)
    users = parse_users(ctx.settings.dashboard_users.get_secret_value() if ctx.settings.dashboard_users else None)
    csrf_secret = (
        ctx.settings.dashboard_secret.get_secret_value().encode()
        if ctx.settings.dashboard_secret else secrets.token_bytes(32)
    )
    basic = HTTPBasic(auto_error=False)
    throttle = _Throttle()
    sf = ctx.session_factory

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        response: Response = await call_next(request)
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; form-action 'self'"
        response.headers["Cache-Control"] = "no-store"
        return response

    def current_user(request: Request, creds: HTTPBasicCredentials | None = Depends(basic)) -> str:
        challenge = {"WWW-Authenticate": 'Basic realm="recibos"'}
        if not users:
            raise HTTPException(503, "Dashboard sem usuários. Configure FRA_DASHBOARD_USERS (fra hash-password).")
        ip = request.client.host if request.client else "?"
        if throttle.blocked(ip):
            raise HTTPException(429, "Muitas tentativas. Aguarde alguns minutos.")
        if creds is None:
            raise HTTPException(401, headers=challenge)
        encoded = users.get(creds.username)
        if encoded is None or not verify_password(creds.password, encoded):
            throttle.fail(ip)
            raise HTTPException(401, headers=challenge)
        return creds.username

    def render(request: Request, name: str, user: str, **kw: Any) -> HTMLResponse:
        return TEMPLATES.TemplateResponse(request, name, {"user": user, "csrf": csrf_token(csrf_secret, user), **kw})

    @app.get("/health")
    def health() -> dict[str, str]:
        with sf() as s:
            s.execute(select(1))
        return {"status": "ok"}

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, user: str = Depends(current_user)) -> HTMLResponse:
        with sf() as s:
            companies = list(s.execute(select(Company).order_by(Company.name)).scalars())
            counts: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
            for cid, status, n in s.execute(
                select(FetchJob.company_id, FetchJob.status, func.count()).group_by(FetchJob.company_id, FetchJob.status)
            ):
                counts[cid][status] = n
            totals = dict(s.execute(select(FetchJob.status, func.count()).group_by(FetchJob.status)).all())
            certs = {c.owner_ref: c for c in s.execute(select(Certificate)).scalars()}
        alerts = ctx.orchestrator.alerts()
        return render(request, "index.html", user, companies=companies, counts=counts, totals=totals,
                      certs=certs, alerts=alerts)

    @app.get("/empresas/{cnpj}", response_class=HTMLResponse)
    def company(request: Request, cnpj: str, user: str = Depends(current_user)) -> HTMLResponse:
        with sf() as s:
            c = s.execute(select(Company).where(Company.cnpj == cnpj_mod.normalize(cnpj))).scalar_one_or_none()
            if c is None:
                raise HTTPException(404)
            jobs = list(s.execute(select(FetchJob).where(FetchJob.company_id == c.id)
                                  .order_by(FetchJob.obligation, FetchJob.period.desc())).scalars())
            receipts = list(s.execute(select(Receipt).where(Receipt.company_id == c.id)
                                      .order_by(Receipt.period.desc(), Receipt.obligation)).scalars())
            try:
                cert = s.execute(select(Certificate).where(Certificate.owner_ref == c.credential_ref)).scalar_one_or_none()
            except ValueError:
                cert = None
        by_obligation: dict[str, list[FetchJob]] = defaultdict(list)
        for j in jobs:
            by_obligation[j.obligation].append(j)
        return render(request, "company.html", user, company=c, by_obligation=by_obligation,
                      receipts=receipts, cert=cert, today=utcnow().date(),
                      proc_warn=ctx.settings.procuracao_expiry_warning_days)

    @app.get("/recibos/{receipt_id}/download")
    def download(receipt_id: int, user: str = Depends(current_user)) -> Response:
        with sf.begin() as s:
            r = s.get(Receipt, receipt_id)
            if r is None:
                raise HTTPException(404)
            company = s.get(Company, r.company_id)
            audit.record(s, user, "receipt.download", f"{company.cnpj}/{r.obligation}/{r.period}",
                         receipt_id=r.id, sha256=r.sha256)
            key, filename, ctype = r.storage_key, r.filename, r.content_type
        data = ctx.storage.get(key)
        safe = "".join(ch for ch in filename if ch.isalnum() or ch in "._-") or "recibo"
        return Response(data, media_type=ctype, headers={"Content-Disposition": f'attachment; filename="{safe}"'})

    @app.post("/jobs/{job_id}/retry")
    def retry(job_id: int, csrf: str = Form(...), user: str = Depends(current_user)) -> RedirectResponse:
        if not secrets.compare_digest(csrf, csrf_token(csrf_secret, user)):
            raise HTTPException(403, "token CSRF inválido")
        with sf() as s:
            job = s.get(FetchJob, job_id)
            if job is None:
                raise HTTPException(404)
            cnpj = s.get(Company, job.company_id).cnpj
        ctx.orchestrator.retry_job(job_id, user)
        return RedirectResponse(f"/empresas/{cnpj}", status_code=303)

    @app.get("/pendencias", response_class=HTMLResponse)
    def pendencias(request: Request, user: str = Depends(current_user)) -> HTMLResponse:
        from ..pendencias import list_pendencias

        df = ctx.orchestrator.dropfolder
        return render(request, "pendencias.html", user, items=list_pendencias(sf),
                      folder=df.status() if df else None)

    @app.get("/pendencias.csv")
    def pendencias_csv(user: str = Depends(current_user)) -> Response:
        from ..pendencias import list_pendencias, to_csv

        data = to_csv(list_pendencias(sf)).encode("utf-8-sig")
        return Response(data, media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="pendencias-receitanetbx.csv"'})

    @app.get("/certificados", response_class=HTMLResponse)
    def certificates(request: Request, user: str = Depends(current_user)) -> HTMLResponse:
        return render(request, "certificates.html", user, certs=ctx.vault.list(),
                      warn_days=ctx.settings.cert_expiry_warning_days,
                      dependents=ctx.orchestrator.alerts()["certificate_dependents"])

    @app.get("/auditoria", response_class=HTMLResponse)
    def audit_view(request: Request, user: str = Depends(current_user)) -> HTMLResponse:
        with sf() as s:
            events = list(s.execute(select(AuditEvent).order_by(AuditEvent.id.desc()).limit(300)).scalars())
            ok, bad = audit.verify_chain(s)
        return render(request, "audit.html", user, events=events, chain_ok=ok, chain_bad=bad)

    app.state.ctx = ctx
    app.state.status_values = [s.value for s in JobStatus]
    return app
