"""Contrato comum das fontes de recibos."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..domain import FileKind, Obligation, Period
from ..security.vault import CertificateMaterial


@dataclass(frozen=True)
class CompanyRef:
    cnpj: str
    name: str
    auth_mode: str


@dataclass
class FetchedFile:
    filename: str
    content: bytes
    kind: FileKind
    content_type: str = "application/octet-stream"
    receipt_number: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class FetchOutcome:
    found: bool
    files: list[FetchedFile] = field(default_factory=list)
    message: str = ""


class SourceError(Exception):
    """Erro de fonte. ``transient`` define se vale a pena tentar de novo."""

    transient: bool = True


class TransientSourceError(SourceError):
    transient = True


class PermanentSourceError(SourceError):
    transient = False


class FetchPending(TransientSourceError):
    """Pedido aceito mas ainda em processamento: retomar depois com ``resume_token``."""

    def __init__(self, message: str, resume_token: str) -> None:
        super().__init__(message)
        self.resume_token = resume_token


class ReceiptSource(Protocol):
    name: str
    requires_certificate: bool

    def supports(self, obligation: Obligation) -> bool: ...

    def fetch(
        self,
        company: CompanyRef,
        obligation: Obligation,
        period: Period,
        credential: CertificateMaterial | None,
        resume_token: str | None = None,
    ) -> FetchOutcome: ...


class RateLimiter:
    """Intervalo mínimo entre chamadas a uma mesma fonte (thread-safe)."""

    def __init__(self, min_interval: float) -> None:
        self._min = min_interval
        self._lock = threading.Lock()
        self._next = 0.0

    def wait(self) -> None:
        if self._min <= 0:
            return
        with self._lock:
            now = time.monotonic()
            delay = self._next - now
            self._next = max(now, self._next) + self._min
        if delay > 0:
            time.sleep(delay)
