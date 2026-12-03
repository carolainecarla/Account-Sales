"""
Valida a base hospedada no Excel e gera um relatório de qualidade em Markdown.

    python scripts/validar_planilha.py excel/Export_Intelligence_Account_Sales.xlsx
    python scripts/validar_planilha.py base.xlsx --saida relatorios/qualidade.md

O que confere (somente leitura, o arquivo não é alterado):
  1. Estrutura: tabelas e colunas do contrato (modelo.py), colunas fora do contrato, tipos inválidos.
  2. Regras de qualidade DQ01–DQ14, listando TODOS os registros que falham (a aba CONTROLE mostra só a contagem).
  3. Conferência cruzada: recalcula em Python os indicadores do PAINEL e compara com os valores
     que o Excel gravou (aba AUX_PAINEL). Só é possível quando o arquivo foi salvo pelo Excel
     com os filtros do PAINEL no padrão (ano e mês da data de corte, sem filtros, USD).

Código de saída: 0 = ok · 1 = há regra Crítica com ocorrências · 2 = problema de estrutura.
"""
from __future__ import annotations

import argparse
import sys
import warnings
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
warnings.filterwarnings("ignore", category=UserWarning, module="openpyxl")

from openpyxl import load_workbook  # noqa: E402

from build_dashboard import calcular  # noqa: E402
from fonte_planilha import carregar  # noqa: E402

TOLERANCIA = 0.005  # 0,5%


def br(v, casas=2):
    """1234567.8 -> 1.234.567,80"""
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def linhas(t):
    return [dict(zip(t["c"], r)) for r in t["r"]]


def indicadores_python(dados, corte):
    """Mesmos indicadores do PAINEL, com os filtros no padrão."""
    ini, fim = date(corte.year, 1, 1).isoformat(), corte.isoformat()
    ini_aa = date(corte.year - 1, 1, 1).isoformat()
    try:
        fim_aa = corte.replace(year=corte.year - 1).isoformat()
    except ValueError:  # 29/02
        fim_aa = date(corte.year - 1, 2, 28).isoformat()
    v, e, r = linhas(dados["vendas"]), linhas(dados["embarques"]), linhas(dados["receber"])
    receita = [x for x in v if x["rec"] and x["dref"] and ini <= x["dref"] <= fim]
    emb = [x for x in e if ini <= x["demb"] <= fim]
    aberto = [x for x in r if x["sit"] != "Liquidada"]
    return {
        "k_Receita": sum(x["usd"] or 0 for x in receita),
        "k_ReceitaAA": sum(x["usd"] or 0 for x in v if x["rec"] and x["dref"] and ini_aa <= x["dref"] <= fim_aa),
        "k_Pipeline": sum(x["usd"] or 0 for x in v if x["grupo"] == "Pipeline"),
        "k_PipelinePond": sum(x["pond"] or 0 for x in v if x["grupo"] == "Pipeline"),
        "k_Carteira": sum(x["usd"] or 0 for x in v if x["grupo"] == "Carteira"),
        "k_Embarques": len(emb),
        "k_EmbPrazo": sum(1 for x in emb if x["prazo"]),
        "k_AReceber": sum(x["saldo_usd"] or 0 for x in aberto),
        "k_Vencido": sum(x["saldo_usd"] or 0 for x in aberto if x["sit"] == "Vencida"),
        "k_ClientesAtivos": len({x["cli"] for x in receita if (x["usd"] or 0) > 0}),
    }


def indicadores_excel(caminho, corte):
    """Valores gravados pelo Excel na AUX_PAINEL (None se o arquivo nunca foi recalculado/salvo pelo Excel)."""
    wb = load_workbook(caminho, data_only=True)
    if "AUX_PAINEL" not in wb.sheetnames or "PAINEL" not in wb.sheetnames:
        return None, "abas PAINEL/AUX_PAINEL ausentes"
    p = wb["PAINEL"]
    filtros = [p["B6"].value, p["D6"].value, p["F6"].value, p["H6"].value, p["K6"].value, p["M6"].value]
    if filtros[0] is None:
        return None, "o arquivo não tem valores calculados (abra e salve no Excel para habilitar a conferência)"
    padrao = [corte.year, corte.month, "Todas", "Todos", "Todas", "USD"]
    if [int(filtros[0]), int(filtros[1])] + filtros[2:] != padrao:
        return None, f"filtros do PAINEL fora do padrão ({filtros}); volte-os ao padrão para conferir"
    ws = wb["AUX_PAINEL"]
    k = {}
    for r in range(1, ws.max_row + 1):
        nome = ws.cell(row=r, column=5).value
        if isinstance(nome, str) and nome.startswith("k_"):
            k[nome] = ws.cell(row=r, column=6).value
    return k, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("planilha")
    ap.add_argument("--saida", help="arquivo .md do relatório (padrão: relatorio_qualidade_<data>.md ao lado da planilha)")
    a = ap.parse_args()
    caminho = Path(a.planilha)
    D = carregar(caminho)
    dados = calcular(D, fonte=f"EXCEL · {D.ARQUIVO}")
    regras = dados["_qualidade_completa"]

    md = [f"# Relatório de qualidade · {D.ARQUIVO}", "",
          f"- Data de corte: **{D.HOJE:%d/%m/%Y}**",
          f"- Gerado em: {datetime.now():%d/%m/%Y %H:%M}",
          f"- Registros: {len(D.PEDIDOS)} pedidos · {len(D.ITENS)} itens · {len(D.EMBARQUES)} embarques · "
          f"{len(D.RECEBIMENTOS)} recebimentos · {len(D.CLIENTES)} clientes", ""]

    md += ["## 1. Estrutura (contrato de dados)", ""]
    md += [f"- ✖ {x}" for x in D.ESTRUTURA] or ["- ✔ Todas as tabelas e colunas do contrato estão presentes."]
    md.append("")

    md += ["## 2. Regras de qualidade", "", "| Regra | Descrição | Severidade | Ocorrências | Situação |", "|---|---|---|--:|---|"]
    for q in regras:
        md.append(f"| {q['regra']} | {q['desc']} | {q['sev']} | {q['n']} | {'✔ OK' if q['n'] == 0 else '✖ Corrigir'} |")
    md.append("")
    for q in regras:
        if q["n"]:
            md += [f"### {q['regra']} · {q['desc']} ({q['tabela']})", "", ", ".join(f"`{x}`" for x in q["_todos"]), ""]

    md += ["## 3. Conferência cruzada Excel × Python", ""]
    excel, motivo = indicadores_excel(caminho, D.HOJE)
    divergencias = 0
    if excel is None:
        md += [f"Não realizada: {motivo}.", ""]
    else:
        py = indicadores_python(dados, D.HOJE)
        md += ["| Indicador | Excel (PAINEL) | Python | Situação |", "|---|--:|--:|---|"]
        for k, vp in py.items():
            ve = excel.get(k)
            ok = isinstance(ve, (int, float)) and abs(ve - vp) <= max(1.0, abs(vp) * TOLERANCIA)
            divergencias += not ok
            casas = 0 if k in ("k_Embarques", "k_EmbPrazo", "k_ClientesAtivos") else 2
            md.append(f"| {k} | {br(ve, casas) if isinstance(ve, (int, float)) else ve} | {br(vp, casas)} | {'✔' if ok else '✖ divergente'} |")
        md.append("")

    criticas = [q for q in regras if q["sev"] == "Crítica" and q["n"]]
    md += ["## Resumo", "",
           f"- Estrutura: {'OK' if not D.ESTRUTURA else f'{len(D.ESTRUTURA)} problema(s)'}",
           f"- Regras com ocorrências: {sum(1 for q in regras if q['n'])} de {len(regras)} (críticas: {len(criticas)})",
           f"- Conferência cruzada: {'não realizada' if excel is None else ('OK' if not divergencias else f'{divergencias} divergência(s)')}", ""]

    saida = Path(a.saida) if a.saida else caminho.with_name(f"relatorio_qualidade_{date.today():%Y%m%d}.md")
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text("\n".join(md), encoding="utf-8")

    print(f"Relatório: {saida}")
    for x in D.ESTRUTURA:
        print("  Estrutura ✖", x)
    for q in regras:
        if q["n"]:
            print(f"  {q['regra']} ({q['sev']}): {q['n']} → {', '.join(q['_todos'][:5])}{' …' if q['n'] > 5 else ''}")
    print(f"  Conferência cruzada: {motivo if excel is None else ('OK' if not divergencias else f'{divergencias} divergência(s)')}")
    sys.exit(2 if D.ESTRUTURA else 1 if criticas else 0)


if __name__ == "__main__":
    main()
