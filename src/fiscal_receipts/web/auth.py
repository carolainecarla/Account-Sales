"""Senhas (scrypt) e CSRF para o dashboard."""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, salt_b64, dk_b64 = encoded.split("$")
        if scheme != "scrypt":
            return False
        salt, expected = base64.b64decode(salt_b64), base64.b64decode(dk_b64)
    except ValueError:
        return False
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=len(expected))
    return hmac.compare_digest(dk, expected)


def parse_users(raw: str | None) -> dict[str, str]:
    users: dict[str, str] = {}
    for item in (raw or "").split(";"):
        if ":" in item:
            name, encoded = item.split(":", 1)
            users[name.strip()] = encoded.strip()
    return users


def csrf_token(secret: bytes, username: str) -> str:
    return hmac.new(secret, f"csrf|{username}".encode(), hashlib.sha256).hexdigest()
