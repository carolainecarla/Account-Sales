"""Trilha de auditoria com encadeamento de hash.

Cada evento guarda ``hash = sha256(prev_hash || json canônico do evento)``. Alterar ou
apagar um registro antigo quebra a cadeia, o que ``verify_chain`` detecta. Isso não
impede adulteração por quem tem acesso de escrita ao banco, mas a torna evidente —
para garantia forte, exporte os hashes periodicamente para armazenamento WORM
(ex.: S3 Object Lock).

Nunca coloque segredos (senhas, conteúdo de PFX, chaves) em ``detail``.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .db import AuditEvent, utcnow

GENESIS = "0" * 64
_FORBIDDEN_KEYS = {"password", "senha", "pfx", "secret", "token", "key", "chave"}


def _canonical(at: datetime, actor: str, action: str, target: str, detail: dict[str, Any]) -> bytes:
    return json.dumps(
        {"at": at.isoformat(), "actor": actor, "action": action, "target": target, "detail": detail},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    ).encode()


def _digest(prev_hash: str, payload: bytes) -> str:
    return hashlib.sha256(prev_hash.encode() + payload).hexdigest()


def record(session: Session, actor: str, action: str, target: str, **detail: Any) -> AuditEvent:
    for k in detail:
        if k.lower() in _FORBIDDEN_KEYS:
            raise ValueError(f"campo sensível não pode ir para a auditoria: {k}")
    if session.bind is not None and session.bind.dialect.name == "postgresql":
        # serializa a leitura do último hash entre transações concorrentes
        session.execute(text("SELECT pg_advisory_xact_lock(727274)"))
    last = session.execute(select(AuditEvent.hash).order_by(AuditEvent.id.desc()).limit(1)).scalar()
    prev = last or GENESIS
    at = utcnow()
    ev = AuditEvent(
        at=at,
        actor=actor,
        action=action,
        target=target,
        detail=detail,
        prev_hash=prev,
        hash=_digest(prev, _canonical(at, actor, action, target, detail)),
    )
    session.add(ev)
    session.flush()
    return ev


def verify_chain(session: Session) -> tuple[bool, int | None]:
    """Retorna (ok, id do primeiro evento inconsistente)."""
    prev = GENESIS
    for ev in session.execute(select(AuditEvent).order_by(AuditEvent.id)).scalars():
        expected = _digest(prev, _canonical(ev.at, ev.actor, ev.action, ev.target, ev.detail or {}))
        if ev.prev_hash != prev or ev.hash != expected:
            return False, ev.id
        prev = ev.hash
    return True, None
