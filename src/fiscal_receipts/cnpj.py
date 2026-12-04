"""Validação de CNPJ numérico e alfanumérico.

A partir de julho/2026 a RFB passou a emitir CNPJ alfanumérico (IN RFB 2.229/2024):
as 12 primeiras posições aceitam [0-9A-Z] e os 2 dígitos verificadores continuam
numéricos. O cálculo do DV usa o valor ASCII do caractere menos 48, com os mesmos
pesos do módulo 11 já usados no CNPJ numérico — portanto o mesmo algoritmo valida
os dois formatos.
"""

from __future__ import annotations

import re

_STRIP = re.compile(r"[.\-/\s]")
_SHAPE = re.compile(r"^[0-9A-Z]{12}[0-9]{2}$")
_W1 = (5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
_W2 = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)


class InvalidCNPJ(ValueError):
    pass


def normalize(raw: str) -> str:
    return _STRIP.sub("", raw or "").upper()


def _dv(chars: str, weights: tuple[int, ...]) -> int:
    total = sum((ord(c) - 48) * w for c, w in zip(chars, weights, strict=False))
    rest = total % 11
    return 0 if rest < 2 else 11 - rest


def is_valid(raw: str) -> bool:
    value = normalize(raw)
    if not _SHAPE.match(value):
        return False
    if len(set(value)) == 1:
        return False
    d1 = _dv(value[:12], _W1)
    d2 = _dv(value[:12] + str(d1), _W2)
    return value[12:] == f"{d1}{d2}"


def validate(raw: str) -> str:
    """Retorna o CNPJ normalizado (14 caracteres) ou levanta InvalidCNPJ."""
    value = normalize(raw)
    if not is_valid(value):
        raise InvalidCNPJ(f"CNPJ inválido: {raw!r}")
    return value


def root(cnpj: str) -> str:
    """Raiz (8 primeiras posições) — identifica a empresa; matriz e filiais compartilham."""
    return normalize(cnpj)[:8]


def fmt(cnpj: str) -> str:
    v = normalize(cnpj)
    if len(v) != 14:
        return v
    return f"{v[:2]}.{v[2:5]}.{v[5:8]}/{v[8:12]}-{v[12:]}"


def with_check_digits(base12: str) -> str:
    """Completa 12 posições com os DVs (útil para testes e dados sintéticos)."""
    base = normalize(base12)
    if not re.match(r"^[0-9A-Z]{12}$", base):
        raise InvalidCNPJ(base12)
    d1 = _dv(base, _W1)
    d2 = _dv(base + str(d1), _W2)
    return f"{base}{d1}{d2}"
