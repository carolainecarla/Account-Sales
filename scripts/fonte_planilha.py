"""
Lê a planilha operacional (a base hospedada no Excel) e devolve os dados no mesmo
formato de dados_exemplo.py, conferindo o contrato de dados (modelo.py) no caminho.

    from fonte_planilha import carregar
    D = carregar("excel/Export_Intelligence_Account_Sales.xlsx")
    D.PEDIDOS[0]["ID_Pedido"], D.HOJE, D.ESTRUTURA, D.TIPO_INVALIDO

Somente leitura: o arquivo nunca é alterado. As colunas Calc_* são ignoradas
(o Python recalcula as regras de forma independente, o que serve de conferência).
"""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

from openpyxl import load_workbook

import modelo as M

# entidades lidas como tuplas posicionais (mesma ordem das colunas do contrato)
TUPLAS = {"Status": "STATUS", "Paises": "PAISES", "Produtos": "PRODUTOS", "Equipe": "EQUIPE", "CondPagto": "COND_PAGTO"}
# entidades lidas como lista de dicionários
DICTS = {"Pedidos": "PEDIDOS", "PedidoItens": "ITENS", "Embarques": "EMBARQUES", "Recebimentos": "RECEBIMENTOS",
         "Clientes": "CLIENTES", "Cambio": "CAMBIO", "Metas": "METAS", "HistSnapshot": "HIST", "LogAuditoria": "LOG"}
CHAVE = {"Pedidos": lambda r: r["ID_Pedido"], "PedidoItens": lambda r: f"{r['ID_Pedido']}-{r['Item']}",
         "Embarques": lambda r: r["ID_Embarque"], "Recebimentos": lambda r: r["ID_Recebimento"],
         "Clientes": lambda r: r["ID_Cliente"]}


def _converter(valor, tipo):
    """Converte a célula para o tipo do contrato. Devolve (valor, ok)."""
    if valor is None or (isinstance(valor, str) and valor.strip() == ""):
        return None, True
    if isinstance(valor, str):
        valor = valor.strip()
    if tipo in ("data", "data0"):
        if isinstance(valor, datetime):
            return valor.date(), True
        if isinstance(valor, date):
            return valor, True
        try:
            return datetime.strptime(str(valor), "%d/%m/%Y").date(), True
        except ValueError:
            return None, False
    if tipo == "datahora":
        if isinstance(valor, datetime):
            return valor, True
        if isinstance(valor, date):
            return datetime.combine(valor, datetime.min.time()), True
        return None, False
    if tipo in ("inteiro", "flag"):
        try:
            return int(float(str(valor).replace(",", "."))), True
        except ValueError:
            return None, False
    if tipo in ("decimal", "moeda", "taxa", "percentual"):
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            return float(valor), True
        txt = str(valor)
        if "," in txt:  # formato pt-BR: 1.234,56
            txt = txt.replace(".", "").replace(",", ".")
        try:
            return float(txt), True
        except ValueError:
            return None, False
    if tipo == "texto":
        if isinstance(valor, float) and valor.is_integer():
            valor = int(valor)
        return str(valor), True
    return valor, True  # geral


def _ler_tabela(wb, ent, estrutura, tipo_invalido):
    """Lê tbl_<Entidade> e devolve lista de dicionários com as colunas do contrato."""
    for ws in wb.worksheets:
        if ent["tabela"] in ws.tables:
            tab = ws.tables[ent["tabela"]]
            break
    else:
        estrutura.append(f"Tabela {ent['tabela']} não encontrada (aba {ent['aba']}).")
        return []
    linhas = list(ws[tab.ref])
    cab = [c.value for c in linhas[0]]
    cols = ent["colunas"]
    faltam = [c["nome"] for c in cols if c["nome"] not in cab]
    if faltam:
        estrutura.append(f"{ent['tabela']}: faltam as colunas {', '.join(faltam)}.")
    extras = [h for h in cab if h and h not in {c['nome'] for c in cols} and not str(h).startswith("Calc_")]
    if extras:
        estrutura.append(f"{ent['tabela']}: colunas fora do contrato (serão ignoradas): {', '.join(map(str, extras))}.")
    pos = {h: i for i, h in enumerate(cab)}
    saida = []
    for linha in linhas[1:]:
        brutos = [c.value for c in linha]
        if all(v is None or (isinstance(v, str) and not v.strip()) for v in brutos):
            continue  # linha totalmente vazia
        reg, ruins = {}, []
        for c in cols:
            v = brutos[pos[c["nome"]]] if c["nome"] in pos else None
            reg[c["nome"]], ok = _converter(v, c["tipo"])
            if not ok:
                ruins.append(c["nome"])
        if ruins and ent["entidade"] in CHAVE:
            try:
                tipo_invalido.append(f"{CHAVE[ent['entidade']](reg)} ({', '.join(ruins)})")
            except (KeyError, TypeError):
                tipo_invalido.append(f"{ent['tabela']} linha sem chave ({', '.join(ruins)})")
        saida.append(reg)
    return saida


def carregar(caminho):
    caminho = Path(caminho)
    wb = load_workbook(caminho, data_only=True)
    estrutura, tipo_invalido = [], []
    D = SimpleNamespace(ARQUIVO=caminho.name)
    for entidade, atributo in {**TUPLAS, **DICTS}.items():
        ent = M.ENTIDADES[entidade]
        regs = _ler_tabela(wb, ent, estrutura, tipo_invalido)
        if entidade in TUPLAS:
            setattr(D, atributo, [tuple(r[c["nome"]] for c in ent["colunas"]) for r in regs])
        else:
            setattr(D, atributo, regs)
    # strings vazias no lugar de None onde o gerador de exemplo usa "" (ex.: ID_AM sem dono)
    for c in D.CLIENTES:
        c["ID_AM"] = c["ID_AM"] or ""
    params = {r["Parametro"]: r["Valor"] for r in _ler_tabela(wb, M.ENTIDADES["Parametros"], estrutura, tipo_invalido)}
    corte = params.get("DataCorte")
    if isinstance(corte, datetime):
        corte = corte.date()
    D.HOJE = corte if isinstance(corte, date) else date.today()
    datas = [p["Data_Pedido"] for p in D.PEDIDOS if p["Data_Pedido"]]
    D.INICIO = min(datas) if datas else D.HOJE
    D.PARAMETROS = params
    D.ESTRUTURA = estrutura
    D.TIPO_INVALIDO = tipo_invalido
    return D
