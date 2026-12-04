"""Alertas por e-mail: quando envia, o que envia e o que fica registrado."""
from datetime import datetime, timedelta, timezone

import pytest
from conftest import CNPJ_A
from sqlalchemy import select

from fiscal_receipts.companies import upsert_company
from fiscal_receipts.db import AuditEvent, FetchJob
from fiscal_receipts.domain import JobStatus, Obligation
from fiscal_receipts.notify import AlertNotifier, SmtpSender
from fiscal_receipts.orchestrator import Orchestrator
from fiscal_receipts.sources.dropfolder import AwaitingDropFolderSource

NOW = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)  # 09:00 em São Paulo


class FakeSender:
    def __init__(self, fail: bool = False) -> None:
        self.sent: list[tuple[list[str], str, str]] = []
        self.fail = fail

    def send(self, to, subject, body):
        if self.fail:
            raise OSError("smtp fora do ar")
        self.sent.append((to, subject, body))


@pytest.fixture
def env(settings, sf, vault, storage):
    s = settings.model_copy(update={
        "lookback_months": 3, "lookback_years": 1, "alert_email_to": "fiscal@example.com; socio@example.com",
        "alert_email_from": "recibos@example.com", "smtp_host": "smtp.example.com",
        "dashboard_url": "https://recibos.example.com",
    })
    upsert_company(sf, CNPJ_A, "Empresa A", [Obligation.EFD_ICMS_IPI], "t")
    orch = Orchestrator(s, sf, vault, storage, [AwaitingDropFolderSource({Obligation.EFD_ICMS_IPI})],
                        clock=lambda: NOW)
    orch.run_cycle()  # 2026-09 e 2026-10 viram MISSING (prazo dia 25 do mês seguinte + carência)
    clock = {"now": NOW}
    sender = FakeSender()
    notifier = AlertNotifier(s, sf, orch.alerts, sender=sender, clock=lambda: clock["now"])
    return notifier, sender, clock, sf


def test_new_problem_is_emailed_once_with_actionable_content(env):
    notifier, sender, clock, sf = env
    r = notifier.run()
    assert r.sent and r.new_items == r.open_items == 2
    (to, subject, body) = sender.sent[0]
    assert to == ["fiscal@example.com", "socio@example.com"]
    assert subject == "[Recibos fiscais] 2 alerta(s) em aberto, 2 novo(s)"
    assert "* 11.222.333/0001-81  Empresa A" in body and "2026-09" in body and "2026-10" in body
    assert "fra pendencias --csv" in body and "https://recibos.example.com/" in body
    clock["now"] += timedelta(hours=1)
    assert not notifier.run().sent  # nada novo e lembrete do dia já foi
    with sf() as s:
        ev = s.execute(select(AuditEvent).where(AuditEvent.action == "alert.email")).scalar_one()
    assert ev.detail["open_items"] == 2 and "Empresa A" not in str(ev.detail)


def test_daily_reminder_while_problem_persists(env):
    notifier, sender, clock, _ = env
    notifier.run()
    clock["now"] = NOW + timedelta(days=1) - timedelta(hours=3)  # 06:00 local: antes do horário
    assert not notifier.run().sent
    clock["now"] = NOW + timedelta(days=1)                       # 09:00 local do dia seguinte
    r = notifier.run()
    assert r.sent and r.new_items == 0 and "novo" not in sender.sent[-1][1]


def test_resolved_then_reappearing_is_new_again(env):
    notifier, sender, _, sf = env
    notifier.run()
    with sf.begin() as s:
        job = s.execute(select(FetchJob).where(FetchJob.period == "2026-09")).scalar_one()
        job.status = JobStatus.FOUND.value
    r = notifier.run()
    assert not r.sent and r.open_items == 1  # resolvido saiu; o outro já foi avisado
    with sf.begin() as s:
        s.execute(select(FetchJob).where(FetchJob.period == "2026-09")).scalar_one().status = JobStatus.MISSING.value
    r = notifier.run()
    assert r.sent and r.new_items == 1 and len(sender.sent) == 2
    assert "* 11.222.333/0001-81  Empresa A — EFD ICMS/IPI (SPED Fiscal) 2026-09" in sender.sent[-1][2]


def test_smtp_failure_marks_nothing_and_retries(env):
    notifier, sender, _, _ = env
    notifier.sender = FakeSender(fail=True)
    with pytest.raises(OSError):
        notifier.run()
    notifier.sender = sender
    assert notifier.run().new_items == 2


def test_smtp_sender_uses_starttls_and_login(settings, monkeypatch):
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            calls.append(("quit",))

        def starttls(self, context):
            calls.append(("starttls",))

        def login(self, user, password):
            calls.append(("login", user, password))

        def send_message(self, msg):
            calls.append(("send", msg["To"], msg["Subject"], msg["Auto-Submitted"]))

    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    from pydantic import SecretStr

    s = settings.model_copy(update={"smtp_host": "smtp.example.com", "alert_email_from": "r@example.com",
                                    "smtp_user": "r@example.com", "smtp_password": SecretStr("pw")})
    SmtpSender(s).send(["a@example.com"], "assunto", "corpo")
    assert [c[0] for c in calls] == ["connect", "starttls", "login", "send", "quit"]
    assert calls[3] == ("send", "a@example.com", "assunto", "auto-generated")


def test_notifier_disabled_without_recipients(settings, sf):
    from fiscal_receipts.notify import build_notifier

    assert build_notifier(settings, sf, dict) is None
