"""Alertas por e-mail.

Política (para não virar spam nem deixar problema esquecido):

* **Novo problema** (empresa/obrigação/período que passou a ausente ou com erro,
  certificado ou procuração vencendo) → e-mail no ciclo em que aparece.
* **Lembrete diário** no horário ``FRA_ALERT_DIGEST_HOUR`` enquanto houver algo em
  aberto, mesmo sem novidade.
* Problema resolvido sai da lista; se voltar, é avisado de novo.

Cada envio vai para a auditoria (destinatários e contagens, nunca o conteúdo). O
e-mail traz CNPJ, nome, obrigação e período — o mínimo para agir — e aponta para o
dashboard para o resto. Se o SMTP falhar, nada é marcado como avisado e o próximo
ciclo tenta de novo.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import sessionmaker

from . import audit
from . import cnpj as cnpj_mod
from .config import Settings
from .db import AlertNotification, utcnow
from .domain import Obligation

log = logging.getLogger(__name__)

DIGEST_KEY = "__lembrete_diario__"
MAX_LINES_PER_SECTION = 60

SECTIONS = (
    ("missing", "Ausentes (prazo vencido)"),
    ("failed", "Erros na consulta"),
    ("certificate", "Certificados vencendo"),
    ("procuracao", "Procurações vencidas ou vencendo"),
)


@dataclass(frozen=True)
class AlertItem:
    key: str
    section: str
    text: str


def _obligation_label(value: str) -> str:
    try:
        return Obligation(value).label
    except ValueError:
        return value


def collect_items(alerts: dict[str, Any]) -> list[AlertItem]:
    """Transforma ``Orchestrator.alerts()`` em itens com chave estável (para deduplicar)."""
    items: list[AlertItem] = []
    for section in ("missing", "failed"):
        for company, job in alerts[section]:
            text = (f"{cnpj_mod.fmt(company.cnpj)}  {company.name} — "
                    f"{_obligation_label(job.obligation)} {job.period}")
            if section == "failed" and (job.last_error or job.last_message):
                text += f": {(job.last_error or job.last_message)[:160]}"
            items.append(AlertItem(f"{section}:{company.cnpj}:{job.obligation}:{job.period}", section, text))
    dependents = alerts.get("certificate_dependents", {})
    for cert in alerts["expiring_certificates"]:
        n = dependents.get(cert.owner_ref, 0)
        items.append(AlertItem(
            f"certificate:{cert.owner_ref}:{cert.fingerprint_sha256}", "certificate",
            f"{cert.owner_ref} ({cert.subject_cn}) vence em {cert.not_after:%d/%m/%Y}"
            + (f" — {n} empresa(s) dependem dele" if n else ""),
        ))
    for p in alerts["procuracoes"]:
        state = "vencida" if p.expired else "vencendo"
        items.append(AlertItem(
            f"procuracao:{p.company.cnpj}:{p.valid_until.isoformat()}:{state}", "procuracao",
            f"{cnpj_mod.fmt(p.company.cnpj)}  {p.company.name} — procuração {state} em {p.valid_until:%d/%m/%Y}",
        ))
    return items


def render(items: list[AlertItem], new_keys: set[str], diagnoses: list[str],
           dashboard_url: str | None) -> tuple[str, str]:
    """Assunto e corpo (texto puro: lê bem em qualquer cliente e não carrega imagens externas)."""
    n_new = len(new_keys)
    subject = f"[Recibos fiscais] {len(items)} alerta(s) em aberto"
    if n_new:
        subject += f", {n_new} novo(s)"
    lines = ["Automatizador de recibos fiscais — alertas em aberto.", ""]
    if n_new:
        lines += [f"Itens marcados com * são novos desde o último aviso ({n_new}).", ""]
    if diagnoses:
        lines += ["DIAGNÓSTICO", *[f"  - {d}" for d in diagnoses], ""]
    for section, title in SECTIONS:
        sec = [i for i in items if i.section == section]
        if not sec:
            continue
        sec.sort(key=lambda i: (i.key not in new_keys, i.text))
        lines.append(f"{title.upper()} ({len(sec)})")
        for i in sec[:MAX_LINES_PER_SECTION]:
            lines.append(f"  {'*' if i.key in new_keys else ' '} {i.text}")
        if len(sec) > MAX_LINES_PER_SECTION:
            lines.append(f"    ... e mais {len(sec) - MAX_LINES_PER_SECTION} (veja o dashboard)")
        lines.append("")
    if any(i.section == "missing" for i in items):
        lines += [
            "SPED ausente: peça no ReceitanetBX (lista pronta no menu Pendências ou `fra pendencias --csv`).",
            "EFD-Reinf ausente: confira com o cliente se o fechamento (R-2099/R-4099) foi transmitido.",
            "",
        ]
    if dashboard_url:
        lines += [f"Dashboard: {dashboard_url.rstrip('/')}/", ""]
    lines.append("Mensagem automática. Para parar ou mudar destinatários, ajuste FRA_ALERT_EMAIL_TO.")
    return subject, "\n".join(lines) + "\n"


class SmtpSender:
    def __init__(self, settings: Settings) -> None:
        if not settings.smtp_host or not settings.alert_email_from:
            raise ValueError("defina FRA_SMTP_HOST e FRA_ALERT_EMAIL_FROM")
        self.s = settings

    def send(self, to: list[str], subject: str, body: str) -> None:
        s = self.s
        msg = EmailMessage()
        msg["From"] = s.alert_email_from
        msg["To"] = ", ".join(to)
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=False)
        msg["Message-ID"] = make_msgid(domain=s.alert_email_from.rsplit("@", 1)[-1])
        msg["Auto-Submitted"] = "auto-generated"
        msg.set_content(body)
        tls = ssl.create_default_context()
        password = s.smtp_password.get_secret_value() if s.smtp_password else None
        if s.smtp_security == "ssl":
            client: smtplib.SMTP = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=30, context=tls)
        else:
            client = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=30)
        with client:
            if s.smtp_security == "starttls":
                client.starttls(context=tls)
            if s.smtp_user and password:
                client.login(s.smtp_user, password)
            client.send_message(msg)


@dataclass
class NotifyResult:
    sent: bool
    open_items: int
    new_items: int
    reason: str


class AlertNotifier:
    def __init__(self, settings: Settings, sf: sessionmaker, alerts: Callable[[], dict[str, Any]],
                 sender: Any = None, clock: Callable[[], datetime] = utcnow, actor: str = "worker") -> None:
        self.settings = settings
        self.recipients = [a.strip() for a in (settings.alert_email_to or "").replace(";", ",").split(",") if a.strip()]
        if not self.recipients:
            raise ValueError("defina FRA_ALERT_EMAIL_TO")
        self._sf = sf
        self._alerts = alerts
        self.sender = sender or SmtpSender(settings)
        self._clock = clock
        self._tz = ZoneInfo(settings.timezone)
        self.actor = actor

    def _reminder_due(self, now: datetime, last_digest: datetime | None) -> bool:
        local = now.astimezone(self._tz)
        if local.hour < self.settings.alert_digest_hour:
            return False
        return last_digest is None or last_digest.astimezone(self._tz).date() < local.date()

    def run(self, force: bool = False) -> NotifyResult:
        now = self._clock()
        alerts = self._alerts()
        items = collect_items(alerts)
        current = {i.key for i in items}
        with self._sf.begin() as s:
            known = {r.key: r for r in s.execute(select(AlertNotification)).scalars()}
            # resolvidos saem; se voltarem, contam como novos
            gone = [k for k in known if k != DIGEST_KEY and k not in current]
            if gone:
                s.execute(delete(AlertNotification).where(AlertNotification.key.in_(gone)))
        digest = known.get(DIGEST_KEY)
        new_keys = current - set(known)
        if not items:
            return NotifyResult(False, 0, 0, "nada em aberto")
        reminder = self._reminder_due(now, digest.last_sent_at if digest else None)
        if not (force or new_keys or reminder):
            return NotifyResult(False, len(items), 0, "sem novidade; lembrete diário já enviado")

        subject, body = render(items, new_keys, alerts.get("diagnoses", []), self.settings.dashboard_url)
        self.sender.send(self.recipients, subject, body)  # exceção: nada é marcado, tenta no próximo ciclo

        with self._sf.begin() as s:
            for key in current | {DIGEST_KEY}:
                row = s.get(AlertNotification, key)
                if row is None:
                    s.add(AlertNotification(key=key, first_sent_at=now, last_sent_at=now))
                else:
                    row.last_sent_at = now  # todo e-mail traz a lista completa: vale como lembrete do dia
            audit.record(s, self.actor, "alert.email", ",".join(self.recipients)[:200],
                         open_items=len(items), new_items=len(new_keys), reminder=reminder, forced=force)
        log.info("alerta enviado para %s: %s em aberto, %s novo(s)", len(self.recipients), len(items), len(new_keys))
        return NotifyResult(True, len(items), len(new_keys), "enviado")

    def send_test(self) -> None:
        self.sender.send(
            self.recipients, "[Recibos fiscais] teste de alerta",
            "Teste do automatizador de recibos fiscais. Se você recebeu, os alertas chegarão aqui.\n",
        )
        with self._sf.begin() as s:
            audit.record(s, self.actor, "alert.email_test", ",".join(self.recipients)[:200])


def build_notifier(settings: Settings, sf: sessionmaker, alerts: Callable[[], dict[str, Any]],
                   actor: str = "worker") -> AlertNotifier | None:
    if not settings.alert_email_to:
        return None
    return AlertNotifier(settings, sf, alerts, actor=actor)
