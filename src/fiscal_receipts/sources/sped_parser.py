"""Identificação de arquivos SPED pelo registro |0000| (abertura).

Usado na integração por pasta monitorada do ReceitanetBX: em vez de depender do nome
do arquivo, lemos a primeira linha da escrituração para saber de qual empresa,
obrigação e período ela é. Leiautes de referência (campos após "|0000|"):

* EFD ICMS/IPI:      COD_VER|COD_FIN|DT_INI|DT_FIN|NOME|CNPJ|CPF|UF|IE|...
* EFD-Contribuições: COD_VER|TIPO_ESCRIT|IND_SIT_ESP|NUM_REC_ANTERIOR|DT_INI|DT_FIN|NOME|CNPJ|UF|...
* ECD:               LECD|DT_INI|DT_FIN|NOME|CNPJ|UF|...
* ECF:               LECF|COD_VER|CNPJ|NOME|IND_SIT_INI_PER|SIT_ESPECIAL|PAT_REMAN_CIS|DT_SIT_ESP|DT_INI|DT_FIN|...
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date

from .. import cnpj as cnpj_mod
from ..domain import Obligation, Period

_DATE = re.compile(r"^\d{8}$")


@dataclass(frozen=True)
class SpedIdentity:
    obligation: Obligation
    cnpj: str
    period: Period
    dt_ini: date
    dt_fin: date
    retificadora: bool | None = None  # None = leiaute não informa no |0000| (ou não lido)


class NotASpedFile(ValueError):
    pass


def _d(raw: str) -> date:
    return date(int(raw[4:8]), int(raw[2:4]), int(raw[0:2]))


def _first_line(content: bytes) -> str:
    head = content[:4096].lstrip(b"\xef\xbb\xbf")
    line = head.split(b"\n", 1)[0].rstrip(b"\r")
    return line.decode("latin-1")


def identify(content: bytes) -> SpedIdentity:
    line = _first_line(content)
    if not line.startswith("|0000|"):
        raise NotASpedFile("primeira linha não é registro |0000|")
    f = line.strip("|").split("|")  # f[0] == "0000"

    def ident(obl: Obligation, cnpj_raw: str, ini: str, fin: str, retif: str | None = None) -> SpedIdentity:
        if not (_DATE.match(ini) and _DATE.match(fin)):
            raise NotASpedFile("datas de início/fim não encontradas no |0000|")
        cnpj = cnpj_mod.validate(cnpj_raw)
        dt_ini, dt_fin = _d(ini), _d(fin)
        period = Period(dt_fin.year) if obl.periodicity.value == "ANNUAL" else Period(dt_ini.year, dt_ini.month)
        retificadora = {"0": False, "1": True}.get(retif) if retif is not None else None
        return SpedIdentity(obl, cnpj, period, dt_ini, dt_fin, retificadora)

    try:
        if len(f) > 5 and f[1] == "LECD":
            return ident(Obligation.ECD, f[5], f[2], f[3])
        if len(f) > 10 and f[1] == "LECF":
            return ident(Obligation.ECF, f[3], f[9], f[10])
        if len(f) > 9 and _DATE.match(f[5]) and _DATE.match(f[6]) and cnpj_mod.is_valid(f[8]):
            return ident(Obligation.EFD_CONTRIBUICOES, f[8], f[5], f[6], f[2])
        if len(f) > 6 and _DATE.match(f[3]) and _DATE.match(f[4]) and cnpj_mod.is_valid(f[6]):
            return ident(Obligation.EFD_ICMS_IPI, f[6], f[3], f[4], f[2])
    except (cnpj_mod.InvalidCNPJ, ValueError) as exc:
        raise NotASpedFile(str(exc)) from exc
    raise NotASpedFile("leiaute de |0000| não reconhecido")


def iter_sped_members(filename: str, content: bytes) -> list[tuple[str, bytes]]:
    """Expande .zip (como o ReceitanetBX entrega) em (nome, conteúdo)."""
    if filename.lower().endswith(".zip") or content[:4] == b"PK\x03\x04":
        out: list[tuple[str, bytes]] = []
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            for info in zf.infolist():
                if info.is_dir() or info.file_size > 2 * 1024**3:
                    continue
                name = info.filename.replace("\\", "/").rsplit("/", 1)[-1]
                out.append((name, zf.read(info)))
        return out
    return [(filename, content)]
