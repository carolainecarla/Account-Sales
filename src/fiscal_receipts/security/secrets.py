"""Buffer de segredo com limpeza explícita.

Em Python não há garantia de zeroização (o interpretador pode ter copiado os bytes),
então isto é *melhor esforço*: reduz a janela em que PFX/senha ficam na memória e
evita que segredos vazem por ``repr``/logs. A proteção real vem do isolamento do
processo (usuário dedicado, sem core dumps — veja docs/SEGURANCA.md).
"""

from __future__ import annotations

from typing import Any


class SecretBuffer:
    __slots__ = ("_buf", "_wiped")

    def __init__(self, data: bytes | bytearray) -> None:
        self._buf = bytearray(data)
        self._wiped = False

    def reveal(self) -> bytes:
        if self._wiped:
            raise RuntimeError("segredo já descartado")
        return bytes(self._buf)

    def wipe(self) -> None:
        for i in range(len(self._buf)):
            self._buf[i] = 0
        self._wiped = True

    @property
    def wiped(self) -> bool:
        return self._wiped

    def __len__(self) -> int:
        return len(self._buf)

    def __enter__(self) -> "SecretBuffer":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.wipe()

    def __repr__(self) -> str:
        return "SecretBuffer(<redacted>)"

    __str__ = __repr__

    def __reduce__(self) -> Any:  # impede pickle acidental (ex.: fila de tarefas)
        raise TypeError("SecretBuffer não pode ser serializado")
