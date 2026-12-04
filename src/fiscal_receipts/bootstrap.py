"""Montagem das dependências a partir da configuração (composition root)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from .config import Settings, load_settings
from .db import init_db, make_engine, make_session_factory
from .domain import Obligation
from .notify import AlertNotifier, build_notifier
from .orchestrator import Orchestrator
from .security.vault import CertificateVault, build_store
from .sources.base import RateLimiter, ReceiptSource
from .sources.dominio import DominioClient
from .sources.dropfolder import AwaitingDropFolderSource, DropFolderIngestor
from .sources.receitanet import ReceitanetServiceGateway
from .sources.reinf import ReinfReceiptClient
from .sources.simulated import SimulatedSource
from .storage import ReceiptStorage, build_storage

SPED_OBLIGATIONS = {Obligation.EFD_ICMS_IPI, Obligation.EFD_CONTRIBUICOES, Obligation.ECD, Obligation.ECF}


@dataclass
class AppContext:
    settings: Settings
    engine: Engine
    session_factory: sessionmaker
    vault: CertificateVault
    storage: ReceiptStorage
    orchestrator: Orchestrator
    dominio: DominioClient | None
    notifier: AlertNotifier | None = None


def build_sources(settings: Settings) -> tuple[list[ReceiptSource], DropFolderIngestor | None]:
    sources: list[ReceiptSource] = []
    dropfolder = None
    if settings.receitanet_mode == "service":
        sources.append(ReceitanetServiceGateway(
            settings.receitanet_base_url, settings.receitanet_paths, settings.receitanet_systems,
            settings.receitanet_poll_seconds, settings.receitanet_poll_timeout,
            RateLimiter(settings.min_seconds_between_calls),
        ))
    elif settings.receitanet_mode == "dropfolder":
        dropfolder = DropFolderIngestor(
            settings.receitanet_dropfolder,
            min_age_seconds=settings.dropfolder_min_age_seconds,
            recibo_wait_hours=settings.dropfolder_recibo_wait_hours,
            max_unzip_bytes=settings.dropfolder_max_unzip_gb * 1024**3,
        )
        sources.append(AwaitingDropFolderSource(SPED_OBLIGATIONS))
    elif settings.receitanet_mode == "simulated":
        sources.append(SimulatedSource("receitanet-simulado", SPED_OBLIGATIONS))

    if settings.reinf_mode == "api":
        sources.append(ReinfReceiptClient(
            settings.reinf_url, settings.reinf_event_endpoints, settings.reinf_ca_bundle,
            RateLimiter(settings.min_seconds_between_calls),
        ))
    elif settings.reinf_mode == "simulated":
        sources.append(SimulatedSource("reinf-simulado", {Obligation.EFD_REINF}))
    return sources, dropfolder


def build_context(settings: Settings | None = None, actor: str = "worker") -> AppContext:
    settings = settings or load_settings()
    engine = make_engine(settings.database_url)
    init_db(engine)
    sf = make_session_factory(engine)
    vault = CertificateVault(build_store(settings, sf), sf)
    storage = build_storage(settings)
    sources, dropfolder = build_sources(settings)
    orch = Orchestrator(settings, sf, vault, storage, sources, dropfolder, actor=actor)
    dominio = None
    if settings.dominio_client_id and settings.dominio_client_secret:
        dominio = DominioClient(
            settings.dominio_client_id, settings.dominio_client_secret.get_secret_value(),
            settings.dominio_token_url, settings.dominio_audience, settings.dominio_api_base,
        )
    notifier = build_notifier(settings, sf, orch.alerts, actor=actor)
    return AppContext(settings, engine, sf, vault, storage, orch, dominio, notifier)
