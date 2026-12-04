"""Configuração por variáveis de ambiente (prefixo FRA_).

Segredos aceitam também a forma ``FRA_<NOME>_FILE`` apontando para um arquivo
(Docker/Kubernetes secrets), para que nunca precisem aparecer em texto plano no
ambiente do processo nem em arquivos versionados.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, SecretStr, field_validator

from .fiscal_calendar import DeadlineRules

SECRET_FIELDS = {
    "database_url",  # contém a senha do banco
    "master_key",
    "vault_token",
    "dominio_client_secret",
    "dashboard_secret",
    "dashboard_users",
    "smtp_password",
}


class Settings(BaseModel):
    # Banco
    database_url: str = "sqlite:///./data/fra.db"

    # Cofre de certificados
    vault_backend: Literal["local", "hashicorp"] = "local"
    master_key: SecretStr | None = None          # base64 de 32 bytes (KEK) para o backend local
    vault_addr: str = "http://127.0.0.1:8200"
    vault_token: SecretStr | None = None
    vault_namespace: str | None = None
    vault_mount: str = "secret"
    vault_path_prefix: str = "fiscal-receipts"

    # Armazenamento dos recibos
    storage_backend: Literal["local", "s3"] = "local"
    storage_root: Path = Path("./data/recibos")
    s3_bucket: str | None = None
    s3_prefix: str = "recibos"
    s3_endpoint_url: str | None = None  # MinIO
    s3_region: str | None = None
    s3_sse: str | None = "AES256"       # ou "aws:kms"
    s3_kms_key_id: str | None = None

    # ReceitanetBX
    receitanet_mode: Literal["service", "dropfolder", "simulated", "disabled"] = "disabled"
    receitanet_base_url: str = "http://127.0.0.1:8080/receitanetbx"
    # Rotas do web service: ajuste conforme "Interface do web service do serviço de
    # download do ReceitanetBX" (documento oficial que acompanha o manual do serviço).
    receitanet_paths: dict[str, str] = Field(
        default_factory=lambda: {
            "create_order": "/pedidos",
            "order_status": "/pedidos/{order_id}",
            "download_file": "/pedidos/{order_id}/arquivos/{file_id}",
        }
    )
    receitanet_systems: dict[str, str] = Field(
        default_factory=lambda: {
            "EFD_ICMS_IPI": "EFD ICMS IPI",
            "EFD_CONTRIBUICOES": "EFD-Contribuições",
            "ECD": "ECD",
            "ECF": "ECF",
        }
    )
    receitanet_poll_seconds: float = 5.0
    receitanet_poll_timeout: float = 120.0
    receitanet_dropfolder: Path = Path("./data/receitanet")  # contém inbox/, processados/, quarentena/
    dropfolder_min_age_seconds: int = 120   # arquivo "parado" há N s = download concluído
    dropfolder_scan_seconds: int = 60       # frequência de leitura da pasta no worker
    dropfolder_recibo_wait_hours: int = 24  # recibo sem escrituração espera antes da quarentena
    dropfolder_max_unzip_gb: int = 20

    # EFD-Reinf
    reinf_mode: Literal["api", "simulated", "disabled"] = "disabled"
    reinf_environment: Literal["producao", "producao_restrita"] = "producao_restrita"
    reinf_base_url: str | None = None
    reinf_ca_bundle: Path | None = None
    # Endpoints de consulta de recibo por evento (MOD EFD-Reinf, "Consulta a Recibo de
    # Entrega de Evento"). Os padrões cobrem os eventos de fechamento do período;
    # CONFIRA os nomes/ordem dos parâmetros na versão vigente do manual.
    reinf_event_endpoints: dict[str, str] = Field(
        default_factory=lambda: {
            "R-2099": "R2099/{tpInsc}/{nrInsc}/{perApur}",
            "R-4099": "R4099/{tpInsc}/{nrInsc}/{perApur}",
        }
    )

    # Domínio (Thomson Reuters / Onvio)
    dominio_client_id: str | None = None
    dominio_client_secret: SecretStr | None = None
    dominio_token_url: str = "https://auth.thomsonreuters.com/oauth/token"
    dominio_audience: str = "409f91f6-dc17-44c8-a5d8-e0a1bafd8b67"
    dominio_api_base: str = "https://api.onvio.com.br/dominio"

    # Orquestração
    lookback_months: int = 13
    lookback_years: int = 2
    recheck_hours: int = 24
    grace_days: int = 5
    max_attempts: int = 6
    backoff_base_seconds: int = 300
    backoff_max_seconds: int = 6 * 3600
    lease_minutes: int = 15
    workers: int = 4
    worker_interval_minutes: int = 60
    min_seconds_between_calls: float = 2.0  # por fonte; evita bloqueio por excesso de requisições
    due_day_efd_icms_ipi: int = 25
    cert_expiry_warning_days: int = 30
    # Modo procurador: alias do certificado do escritório usado por padrão nas empresas
    # novas (ex.: "escritorio"). Vazio = empresas novas usam o A1 da própria empresa.
    default_procurador: str | None = None
    procuracao_expiry_warning_days: int = 45

    # Guarda dos documentos: anos contados de 1º/jan do ano seguinte ao prazo de entrega.
    retention_years: int = Field(default=5, ge=5)  # menos que 5 anos fica abaixo do prazo decadencial
    retention_purge: Literal["auto", "manual"] = "auto"  # auto: o worker descarta uma vez por dia

    # Alertas por e-mail (vazio = desligado)
    alert_email_to: str | None = None        # destinatários separados por vírgula
    alert_email_from: str | None = None
    alert_digest_hour: int = Field(default=8, ge=0, le=23)  # lembrete diário enquanto houver pendência
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    timezone: str = "America/Sao_Paulo"
    dashboard_url: str | None = None          # link no e-mail (ex.: https://recibos.escritorio.local)

    # Dashboard
    dashboard_users: SecretStr | None = None   # "ana:scrypt$...;joao:scrypt$..."
    dashboard_secret: SecretStr | None = None  # chave HMAC para CSRF

    @field_validator("receitanet_paths", "receitanet_systems", "reinf_event_endpoints", mode="before")
    @classmethod
    def _json_dict(cls, v: Any) -> Any:
        return json.loads(v) if isinstance(v, str) else v

    @property
    def deadline_rules(self) -> DeadlineRules:
        return DeadlineRules(efd_icms_ipi_due_day=self.due_day_efd_icms_ipi)

    @property
    def reinf_url(self) -> str:
        if self.reinf_base_url:
            return self.reinf_base_url.rstrip("/")
        return {
            "producao": "https://reinf.receita.economia.gov.br",
            "producao_restrita": "https://pre-reinf.receita.economia.gov.br",
        }[self.reinf_environment]


def load_settings(environ: dict[str, str] | None = None, **overrides: Any) -> Settings:
    env = os.environ if environ is None else environ
    values: dict[str, Any] = {}
    for name in Settings.model_fields:
        key = f"FRA_{name.upper()}"
        if key in env:
            values[name] = env[key]
        elif f"{key}_FILE" in env and name in SECRET_FIELDS:
            values[name] = Path(env[f"{key}_FILE"]).read_text().strip()
    values.update(overrides)
    return Settings(**values)
