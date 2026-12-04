"""Linha de comando ``fra``."""

from __future__ import annotations

import getpass
import json
import logging
import os
import signal
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import click
from sqlalchemy import select

from . import audit
from . import cnpj as cnpj_mod
from .bootstrap import AppContext, build_context
from .companies import (
    check_dominio,
    import_csv,
    link_dominio,
    parse_date,
    switch_to_procurador,
    upsert_company,
)
from .config import load_settings
from .db import Company
from .domain import AuthMode, Obligation
from .security.pfx import InvalidCertificate
from .security.vault import (
    LocalEncryptedStore,
    decode_master_key,
    generate_master_key,
    owner_ref_for_cnpj,
    owner_ref_for_procurador,
)
from .web.auth import hash_password


def _actor() -> str:
    return f"cli:{getpass.getuser()}"


def _ctx() -> AppContext:
    try:
        return build_context(actor=_actor())
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(str(exc)) from exc


@click.group()
@click.option("-v", "--verbose", is_flag=True)
def main(verbose: bool) -> None:
    """Automatizador de recibos de obrigações acessórias (SPED, ECD, ECF, EFD-Reinf)."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)


# ---------------------------------------------------------------- utilitários


@main.command("gen-master-key")
def gen_master_key() -> None:
    """Gera uma chave mestra AES-256 (base64) para o cofre local."""
    click.echo(generate_master_key())
    click.echo("Guarde-a num gerenciador de segredos/KMS e entregue via FRA_MASTER_KEY_FILE.", err=True)


@main.command("hash-password")
@click.argument("username")
def hash_pw(username: str) -> None:
    """Gera a entrada usuario:hash para FRA_DASHBOARD_USERS."""
    pw = click.prompt("Senha", hide_input=True, confirmation_prompt=True)
    if len(pw) < 12:
        raise click.ClickException("use ao menos 12 caracteres")
    click.echo(f"{username}:{hash_password(pw)}")


@main.command("init-db")
def init_db_cmd() -> None:
    """Cria as tabelas."""
    _ctx()
    click.echo("banco inicializado")


# ---------------------------------------------------------------- empresas


@main.group()
def empresa() -> None:
    """Cadastro da carteira."""


@empresa.command("add")
@click.argument("cnpj")
@click.option("--nome", required=True)
@click.option("--obrigacoes", required=True, help="Ex.: EFD_ICMS_IPI,EFD_CONTRIBUICOES,ECD,ECF,EFD_REINF")
@click.option("--modo", type=click.Choice([m.value for m in AuthMode]),
              help="Padrão: PROCURADOR se FRA_DEFAULT_PROCURADOR estiver definido; senão OWN_CERTIFICATE")
@click.option("--procurador", help="Alias do certificado do procurador (modo PROCURADOR)")
@click.option("--procuracao-validade", help="Validade da procuração no e-CAC (AAAA-MM-DD ou DD/MM/AAAA)")
@click.option("--inativa", is_flag=True)
def empresa_add(cnpj: str, nome: str, obrigacoes: str, modo: str | None, procurador: str | None,
                procuracao_validade: str | None, inativa: bool) -> None:
    ctx = _ctx()
    try:
        row, created = upsert_company(
            ctx.session_factory, cnpj, nome, Obligation.parse_list(obrigacoes), _actor(),
            AuthMode(modo) if modo else None, procurador, active=not inativa,
            procuracao_valid_until=parse_date(procuracao_validade),
            default_procurador=ctx.settings.default_procurador,
        )
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    mode = f"procurador:{row.procurador_alias}" if row.procurador_alias else "A1 próprio"
    click.echo(f"{'criada' if created else 'atualizada'}: {cnpj_mod.fmt(row.cnpj)} {row.name} [{mode}]")


@empresa.command("usar-procurador")
@click.argument("alias")
@click.argument("cnpjs", nargs=-1)
@click.option("--todas", is_flag=True, help="Todas as empresas ativas")
@click.option("--procuracao-validade", help="Validade comum das procurações (AAAA-MM-DD ou DD/MM/AAAA)")
def empresa_usar_procurador(alias: str, cnpjs: tuple[str, ...], todas: bool, procuracao_validade: str | None) -> None:
    """Passa empresas para o modo PROCURADOR com o certificado ALIAS."""
    if bool(cnpjs) == todas:
        raise click.ClickException("informe os CNPJs OU --todas")
    ctx = _ctx()
    try:
        n = switch_to_procurador(ctx.session_factory, alias, _actor(), list(cnpjs) or None,
                                 parse_date(procuracao_validade))
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"{n} empresa(s) agora usam procurador:{alias}")
    if ctx.vault and not any(c.owner_ref == f"procurador:{alias}" for c in ctx.vault.list()):
        click.echo(f"Atenção: importe o certificado: fra cert import --procurador {alias} --pfx <arquivo>", err=True)


@empresa.command("import-csv")
@click.argument("path", type=click.Path(exists=True, dir_okay=False, path_type=Path))
def empresa_import(path: Path) -> None:
    """Importa CSV (cnpj;nome;obrigacoes;modo;procurador;procuracao_validade)."""
    ctx = _ctx()
    report = import_csv(ctx.session_factory, path.read_text(encoding="utf-8-sig"), _actor(),
                        ctx.settings.default_procurador)
    click.echo(f"criadas={report.created} atualizadas={report.updated} erros={len(report.errors)}")
    for e in report.errors:
        click.echo(f"  {e}", err=True)


@empresa.command("list")
def empresa_list() -> None:
    ctx = _ctx()
    with ctx.session_factory() as s:
        for c in s.execute(select(Company).order_by(Company.name)).scalars():
            flag = "" if c.active else " (inativa)"
            mode = f"procurador:{c.procurador_alias}" if c.procurador_alias else "A1 próprio"
            if c.procurador_alias:
                mode += f" até {c.procuracao_valid_until:%d/%m/%Y}" if c.procuracao_valid_until else " (validade ?)"
            if c.retention_hold_reason:
                flag += f" [guarda suspensa: {c.retention_hold_reason}]"
            click.echo(f"{cnpj_mod.fmt(c.cnpj):20} {c.name[:36]:36} {mode:36} {c.obligations}{flag}")


def _set_hold(cnpj: str, reason: str | None) -> None:
    ctx = _ctx()
    with ctx.session_factory.begin() as s:
        c = s.execute(select(Company).where(Company.cnpj == cnpj_mod.normalize(cnpj))).scalar_one_or_none()
        if c is None:
            raise click.ClickException(f"empresa {cnpj} não cadastrada")
        c.retention_hold_reason = reason
        audit.record(s, _actor(), "retention.hold" if reason else "retention.release", c.cnpj,
                     reason=reason or "")


@empresa.command("reter")
@click.argument("cnpj")
@click.option("--motivo", required=True, help='Ex.: "fiscalização ICMS TVI 123/2026"')
def empresa_reter(cnpj: str, motivo: str) -> None:
    """Suspende o descarte dos documentos da empresa (fiscalização ou processo em curso)."""
    _set_hold(cnpj, motivo.strip()[:300])
    click.echo("guarda suspensa: nada desta empresa será descartado até 'fra empresa liberar'")


@empresa.command("liberar")
@click.argument("cnpj")
def empresa_liberar(cnpj: str) -> None:
    """Volta a aplicar a política de guarda normal à empresa."""
    _set_hold(cnpj, None)
    click.echo("guarda normal restabelecida; documentos vencidos serão descartados na próxima rotina")


# ---------------------------------------------------------------- certificados


@main.group()
def cert() -> None:
    """Cofre de certificados A1."""


def _read_password(password_env: str | None) -> bytes:
    if password_env:
        value = os.environ.get(password_env)
        if value is None:
            raise click.ClickException(f"variável {password_env} não definida")
        return value.encode()
    return click.prompt("Senha do PFX", hide_input=True).encode()


@cert.command("import")
@click.option("--cnpj", help="Certificado e-CNPJ da própria empresa")
@click.option("--procurador", help="Alias para o certificado do procurador (escritório)")
@click.option("--pfx", "pfx_path", required=True, type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--password-env", help="Ler a senha desta variável de ambiente (automação). Padrão: prompt oculto.")
@click.option("--titular", help="CNPJ/CPF que recebeu as procurações (obrigatório com --procurador)")
def cert_import(cnpj: str | None, procurador: str | None, pfx_path: Path, password_env: str | None,
                titular: str | None) -> None:
    """Importa e valida um PFX (senha, validade, titular)."""
    if bool(cnpj) == bool(procurador):
        raise click.ClickException("informe --cnpj OU --procurador")
    if procurador and not titular:
        raise click.ClickException("com --procurador informe --titular (CNPJ/CPF outorgado nas procurações)")
    ctx = _ctx()
    try:
        ref = owner_ref_for_cnpj(cnpj) if cnpj else owner_ref_for_procurador(procurador or "")
        info = ctx.vault.import_certificate(ref, pfx_path.read_bytes(), _read_password(password_env), _actor(),
                                            expected_holder=titular)
    except (InvalidCertificate, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    reopened = ctx.orchestrator.reopen_for_credential(ref, _actor())
    click.echo(f"importado {ref}: {info.subject_cn} — válido até {info.not_after:%d/%m/%Y}")
    if reopened:
        click.echo(f"{reopened} job(s) com erro foram reabertos")
    click.echo(f"Recomendado: apague com segurança o arquivo de origem ({pfx_path}).", err=True)


@cert.command("list")
@click.option("--expiring", type=int, help="Somente os que vencem em N dias")
def cert_list(expiring: int | None) -> None:
    ctx = _ctx()
    rows = ctx.vault.expiring(expiring) if expiring is not None else ctx.vault.list()
    for c in rows:
        click.echo(f"{c.owner_ref:32} {c.not_after:%d/%m/%Y}  {c.subject_cn[:50]}")


@cert.command("remove")
@click.argument("owner_ref")
@click.confirmation_option(prompt="Remover o certificado do cofre?")
def cert_remove(owner_ref: str) -> None:
    _ctx().vault.remove(owner_ref, _actor())
    click.echo("removido")


@main.command("rotate-master-key")
@click.option("--new-key-env", required=True, help="Variável com a NOVA chave mestra (base64)")
def rotate_master_key(new_key_env: str) -> None:
    """Re-cifra as DEKs do cofre local com uma nova chave mestra."""
    ctx = _ctx()
    store = ctx.vault.store
    if not isinstance(store, LocalEncryptedStore):
        raise click.ClickException("rotação disponível apenas para o cofre local (no Vault use a rotação nativa)")
    new_key = decode_master_key(os.environ.get(new_key_env, ""))
    n = store.rotate_master_key(new_key)
    with ctx.session_factory.begin() as s:
        audit.record(s, _actor(), "vault.rotate_master_key", "local", secrets_rewrapped=n)
    click.echo(f"{n} segredo(s) re-cifrados. Atualize FRA_MASTER_KEY para a nova chave AGORA.")


# ---------------------------------------------------------------- Domínio


@main.group()
def dominio() -> None:
    """Integração com o Domínio (Thomson Reuters)."""


@dominio.command("vincular")
@click.argument("cnpj")
def dominio_link(cnpj: str) -> None:
    """Ativa a integração da empresa com a chave do cliente gerada no Onvio."""
    ctx = _ctx()
    if ctx.dominio is None:
        raise click.ClickException("configure FRA_DOMINIO_CLIENT_ID e FRA_DOMINIO_CLIENT_SECRET")
    key = click.prompt("Chave do cliente (Onvio > API)", hide_input=True)
    link_dominio(ctx.session_factory, ctx.vault, ctx.dominio, cnpj, key, _actor())
    click.echo("vinculado; chave de integração guardada no cofre")


@dominio.command("verificar")
def dominio_check() -> None:
    ctx = _ctx()
    if ctx.dominio is None:
        raise click.ClickException("configure FRA_DOMINIO_CLIENT_ID e FRA_DOMINIO_CLIENT_SECRET")
    for cnpj, status in check_dominio(ctx.session_factory, ctx.vault, ctx.dominio, _actor()):
        click.echo(f"{cnpj_mod.fmt(cnpj)}  {status}")


# ---------------------------------------------------------------- execução


@main.command("run-once")
def run_once() -> None:
    """Executa um ciclo: planejar, importar pasta, consultar fontes."""
    stats = _ctx().orchestrator.run_cycle()
    click.echo(json.dumps(stats.as_dict(), ensure_ascii=False))


@main.command("worker")
@click.option("--interval", type=int, help="Minutos entre ciclos (padrão: FRA_WORKER_INTERVAL_MINUTES)")
def worker(interval: int | None) -> None:
    """Executa ciclos periodicamente até receber SIGTERM/SIGINT."""
    ctx = _ctx()
    minutes = interval or ctx.settings.worker_interval_minutes
    scan = ctx.settings.dropfolder_scan_seconds if ctx.orchestrator.dropfolder else None
    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    log = logging.getLogger("fiscal_receipts.worker")
    log.info("worker iniciado; ciclo completo a cada %s min%s%s", minutes,
             f"; pasta monitorada a cada {scan} s" if scan else "",
             f"; alertas por e-mail para {len(ctx.notifier.recipients)} destinatário(s)" if ctx.notifier else "")
    next_cycle = 0.0
    last_purge = None
    while not stop.is_set():
        now = time.monotonic()
        try:
            if now >= next_cycle:
                ctx.orchestrator.run_cycle()
                next_cycle = now + minutes * 60
                today = datetime.now(timezone.utc).date()
                if ctx.settings.retention_purge == "auto" and last_purge != today:
                    from .retention import purge

                    purge(ctx.session_factory, ctx.storage, today, ctx.settings.retention_years, "worker",
                          ctx.settings.deadline_rules)
                    last_purge = today
                if ctx.notifier:
                    try:
                        ctx.notifier.run()
                    except Exception:  # noqa: BLE001
                        log.exception("falha ao enviar alerta por e-mail; nova tentativa no próximo ciclo")
            elif scan:
                ingested, quarantined = ctx.orchestrator.ingest_dropfolder()
                if ingested or quarantined:
                    log.info("pasta: %s lote(s) importado(s), %s em quarentena", ingested, quarantined)
        except Exception:  # noqa: BLE001
            log.exception("falha no ciclo; nova tentativa no próximo intervalo")
            next_cycle = max(next_cycle, now + 60)
        stop.wait(min(scan or minutes * 60, max(next_cycle - time.monotonic(), 1)))
    log.info("worker encerrado")


@main.command("pendencias")
@click.option("--csv", "csv_path", type=click.Path(dir_okay=False, path_type=Path),
              help="Grava a lista em CSV (para o operador do ReceitanetBX)")
def pendencias_cmd(csv_path: Path | None) -> None:
    """O que solicitar no ReceitanetBX: períodos sem recibo, agrupados em intervalos de datas."""
    from .pendencias import list_pendencias, to_csv

    items = list_pendencias(_ctx().session_factory)
    if csv_path:
        csv_path.write_text(to_csv(items), encoding="utf-8-sig")
        click.echo(f"{len(items)} pendência(s) gravada(s) em {csv_path}")
        return
    for it in items:
        ranges = ", ".join(f"{a:%d/%m/%Y} a {b:%d/%m/%Y}" for a, b in it.ranges)
        flag = f"VENCIDO ({len(it.overdue)})" if it.urgent else "no prazo"
        click.echo(f"{flag:13} {cnpj_mod.fmt(it.cnpj):20} {it.company[:28]:28} {it.obligation.label:28} {ranges}")
    if not items:
        click.echo("nada a solicitar")


@main.group()
def pasta() -> None:
    """Pasta monitorada do ReceitanetBX."""


def _dropfolder(ctx: AppContext):  # noqa: ANN202
    if ctx.orchestrator.dropfolder is None:
        raise click.ClickException("defina FRA_RECEITANET_MODE=dropfolder")
    return ctx.orchestrator.dropfolder


@pasta.command("status")
def pasta_status() -> None:
    """Arquivos na inbox, em quarentena (com motivo) e já processados."""
    df = _dropfolder(_ctx())
    st = df.status()
    click.echo(f"pasta: {df.root.resolve()}")
    click.echo(f"inbox: {len(st['inbox'])}  quarentena: {len(st['quarentena'])}  processados: {len(st['processados'])}")
    for item in st["quarentena"]:
        click.echo(f"  QUARENTENA  {item}")
    for item in st["inbox"]:
        click.echo(f"  INBOX       {item}")


@pasta.command("importar")
def pasta_importar() -> None:
    """Lê a pasta agora (sem esperar o worker)."""
    ingested, quarantined = _ctx().orchestrator.ingest_dropfolder()
    click.echo(f"importados={ingested} quarentena={quarantined}")


@pasta.command("reprocessar")
def pasta_reprocessar() -> None:
    """Devolve a quarentena para a inbox (ex.: depois de cadastrar a empresa que faltava)."""
    ctx = _ctx()
    n = _dropfolder(ctx).requeue_quarantine()
    with ctx.session_factory.begin() as s:
        audit.record(s, _actor(), "dropfolder.requeue", "quarentena", files=n)
    click.echo(f"{n} arquivo(s) devolvido(s) para a inbox; serão lidos no próximo ciclo (ou: fra pasta importar)")


@main.command("alerts")
def alerts_cmd() -> None:
    """Lista alertas (recibos ausentes, erros, certificados e procurações vencendo). Sai com 2 se houver."""
    a = _ctx().orchestrator.alerts()
    for d in a["diagnoses"]:
        click.echo(f"DIAGNÓSTICO  {d}")
    for c, j in a["missing"]:
        click.echo(f"AUSENTE  {cnpj_mod.fmt(c.cnpj)} {c.name[:30]:30} {j.obligation:18} {j.period}")
    for c, j in a["failed"]:
        click.echo(f"ERRO     {cnpj_mod.fmt(c.cnpj)} {c.name[:30]:30} {j.obligation:18} {j.period}  {j.last_error}")
    for cert_row in a["expiring_certificates"]:
        n = a["certificate_dependents"].get(cert_row.owner_ref, 0)
        click.echo(f"CERT     {cert_row.owner_ref} vence em {cert_row.not_after:%d/%m/%Y} (usado por {n} empresa(s))")
    for p in a["procuracoes"]:
        state = "VENCIDA" if p.expired else f"vence em {p.days_left} dia(s)"
        click.echo(f"PROCUR.  {cnpj_mod.fmt(p.company.cnpj)} {p.company.name[:30]:30} {p.valid_until:%d/%m/%Y} {state}")
    if any(a[k] for k in ("missing", "failed", "expiring_certificates", "procuracoes")):
        sys.exit(2)


@main.command("retencao")
@click.option("--aplicar", is_flag=True, help="Descarta de fato (sem isto, só lista)")
def retencao(aplicar: bool) -> None:
    """Documentos com prazo de guarda vencido (FRA_RETENTION_YEARS, padrão 5 anos)."""
    from .db import utcnow
    from .retention import find_expired, purge

    ctx = _ctx()
    st = ctx.settings
    today = utcnow().date()
    items = find_expired(ctx.session_factory, today, st.retention_years, st.deadline_rules)
    for e in items:
        click.echo(f"{cnpj_mod.fmt(e.cnpj):20} {e.company[:30]:30} {e.obligation.label:28} {e.period!s:8} "
                   f"guardar até {e.keep_until:%d/%m/%Y}  {len(e.receipt_ids)} arquivo(s), {e.size / 1e6:.1f} MB")
    if not items:
        click.echo(f"nada com prazo de guarda vencido ({st.retention_years} anos)")
        return
    if not aplicar:
        click.echo(f"\n{len(items)} período(s). Nada foi apagado; para descartar: fra retencao --aplicar")
        return
    r = purge(ctx.session_factory, ctx.storage, today, st.retention_years, _actor(), st.deadline_rules)
    click.echo(f"descartados: {r.periods} período(s), {r.files} arquivo(s), {r.bytes / 1e6:.1f} MB"
               + (f"; {r.errors} falha(s), veja o log" if r.errors else ""))


@main.command("notificar")
@click.option("--teste", is_flag=True, help="Só envia um e-mail de teste (confere SMTP e destinatários)")
def notificar(teste: bool) -> None:
    """Envia agora, por e-mail, a lista de alertas em aberto (o worker faz isso sozinho)."""
    ctx = _ctx()
    if ctx.notifier is None:
        raise click.ClickException("defina FRA_ALERT_EMAIL_TO, FRA_ALERT_EMAIL_FROM e FRA_SMTP_HOST")
    try:
        if teste:
            ctx.notifier.send_test()
            click.echo(f"e-mail de teste enviado para {', '.join(ctx.notifier.recipients)}")
            return
        r = ctx.notifier.run(force=True)
    except Exception as exc:  # noqa: BLE001
        raise click.ClickException(f"falha no envio: {exc}") from exc
    click.echo(f"{r.reason}: {r.open_items} alerta(s) em aberto, {r.new_items} novo(s)")


@main.command("audit-verify")
def audit_verify() -> None:
    """Verifica a integridade da cadeia de auditoria."""
    ctx = _ctx()
    with ctx.session_factory() as s:
        ok, bad = audit.verify_chain(s)
    if not ok:
        raise click.ClickException(f"cadeia de auditoria inconsistente a partir do evento #{bad}")
    click.echo("cadeia íntegra")


@main.command("serve")
@click.option("--host", default="127.0.0.1")
@click.option("--port", default=8000, type=int)
def serve(host: str, port: int) -> None:
    """Sobe o dashboard (coloque atrás de um proxy HTTPS)."""
    import uvicorn

    from .web.app import create_app

    uvicorn.run(create_app(_ctx()), host=host, port=port, proxy_headers=True, server_header=False)


@main.command("demo")
@click.option("--data-dir", default="./data/demo", type=click.Path(path_type=Path))
def demo(data_dir: Path) -> None:
    """Cria uma carteira fictícia com fontes SIMULADAS e roda um ciclo (para conhecer o dashboard)."""
    settings = load_settings(
        database_url=f"sqlite:///{data_dir / 'demo.db'}",
        storage_root=data_dir / "recibos",
        receitanet_mode="simulated",
        reinf_mode="simulated",
        master_key=os.environ.get("FRA_MASTER_KEY") or generate_master_key(),
        min_seconds_between_calls=0,
    )
    ctx = build_context(settings, actor="demo")
    companies = [
        (cnpj_mod.with_check_digits("112223330001"), "Comércio Alfa Ltda", "EFD_ICMS_IPI,EFD_CONTRIBUICOES,ECD,ECF,EFD_REINF"),
        (cnpj_mod.with_check_digits("445556660001"), "Serviços Beta S.A.", "EFD_CONTRIBUICOES,ECD,ECF,EFD_REINF"),
        (cnpj_mod.with_check_digits("12ABC34501DE"), "Gama Tecnologia (CNPJ alfanumérico)", "EFD_CONTRIBUICOES,ECD,ECF"),
    ]
    from datetime import date, timedelta

    today = date.today()
    validity = [today + timedelta(days=700), today + timedelta(days=20), today + timedelta(days=400)]
    for (cnpj, name, obl), valid_until in zip(companies, validity, strict=True):
        upsert_company(ctx.session_factory, cnpj, name, Obligation.parse_list(obl), "demo",
                       procuracao_valid_until=valid_until, default_procurador="escritorio")
    stats = ctx.orchestrator.run_cycle()
    click.echo(json.dumps(stats.as_dict(), ensure_ascii=False))
    click.echo(f"\nPara abrir o dashboard:\n  export FRA_DATABASE_URL=sqlite:///{data_dir / 'demo.db'} "
               f"FRA_STORAGE_ROOT={data_dir / 'recibos'}\n  export FRA_MASTER_KEY=... FRA_DASHBOARD_USERS=$(fra hash-password admin)\n  fra serve")


if __name__ == "__main__":  # pragma: no cover
    main()
