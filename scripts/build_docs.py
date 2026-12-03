"""Gera docs/02-dicionario-de-dados.md a partir do contrato (scripts/modelo.py)."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
import modelo as M  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
NOME_CAMADA = {M.OPERACIONAL: "Operacional", M.CADASTRO: "Cadastro", M.APOIO: "Apoio (listas)", M.GOVERNANCA: "Governança"}
REGRA = {"unico": "único", "positivo": "> 0", "naoneg": "≥ 0", "pct": "0% a 30%", "data": "data 2015–2035",
         "prev>=pedido": "≥ Data_Pedido", "ano": "2020–2040", "mes": "1–12"}

out = ["# 02 · Dicionário de dados", "",
       "> Gerado por `scripts/build_docs.py` a partir de `scripts/modelo.py` — **não editar à mão**.",
       "> O mesmo contrato vale para a tabela Excel `tbl_<Entidade>` e para a view do ERP `ei.vw_<Entidade>`.", "",
       "Legenda: **PK** = chave primária · **Obr.** = obrigatória · `lst_*` = lista suspensa (nome definido na planilha) · "
       "**calculada** = coluna `Calc_*` (tratamento feito por fórmula na planilha; não digitar, não exportar para o ERP).", ""]
out.append("| Entidade | Aba | Camada | Dono | Descrição |")
out.append("|---|---|---|---|---|")
for e in M.ENTIDADES.values():
    out.append(f"| [`{e['tabela']}`](#{e['tabela'].lower()}) | {e['aba']} | {NOME_CAMADA[e['camada']]} | {e['dono']} | {e['descricao']} |")
out.append("")
for e in M.ENTIDADES.values():
    out += [f"## {e['tabela']}", "", f"{e['descricao']}  ", f"Aba `{e['aba']}` · view ERP `ei.{e['view_erp']}` · camada {NOME_CAMADA[e['camada']]}", "",
            "| Coluna | Tipo | Obr. | Regra | Descrição |", "|---|---|:-:|---|---|"]
    for c in e["colunas"]:
        regra = " ".join(x for x in ["PK" if c["chave"] else "", f"`{c['lista']}`" if c["lista"] else "", REGRA.get(c["valida"] or "", "")] if x)
        out.append(f"| `{c['nome']}` | {c['tipo']} | {'✔' if c['obrig'] else ''} | {regra} | {c['desc']} |")
    for nome, tipo, formula, _ in e["calc"]:
        out.append(f"| `{nome}` | {tipo} |  | calculada | {M.CALC_DESC.get(nome, 'Calculada na planilha.')} |")
    out.append("")
(RAIZ / "docs").mkdir(exist_ok=True)
(RAIZ / "docs" / "02-dicionario-de-dados.md").write_text("\n".join(out), encoding="utf-8")
print("OK -> docs/02-dicionario-de-dados.md")


# ---------------------------------------------------------------- catálogo de medidas DAX
import re  # noqa: E402

def formato(nome: str) -> str:
    n = nome.lower()
    if nome in ("Texto Atualização", "Moeda Selecionada", "Situação da Regra"):
        return "Texto"
    if nome in ("Data de Corte", "Último Snapshot"):
        return "dd/mm/aaaa"
    if nome == "Última Atualização":
        return "dd/mm/aaaa hh:nn"
    if nome == "Receita":
        return "Dinâmico (US$ ou R$ conforme dMoedaExibicao)"
    if "%" in nome:
        return "0,0%"
    if "book-to-bill" in n:
        return "0,00"
    if "(dias)" in n:
        return "0"
    if "brl" in n:
        return "R$ #.##0"
    if "usd/kg" in n:
        return "US$ 0,00"
    if "usd" in n:
        return "US$ #.##0"
    if n.endswith(" t"):
        return "#.##0,0"
    return "#.##0"

dax = (RAIZ / "powerbi" / "medidas.dax").read_text(encoding="utf-8")
pasta, linhas = "", []
for l in dax.splitlines():
    m = re.match(r"\s*// -+ (\d\d .+)$", l)
    if m:
        pasta = m.group(1).strip()
    m = re.match(r"\s*MEASURE '_Medidas'\[(.+?)\]", l)
    if m:
        linhas.append(f"| {m.group(1)} | {pasta} | {formato(m.group(1))} |")
cat = ["# Catálogo de medidas", "",
       "> Gerado por `scripts/build_docs.py` a partir de `powerbi/medidas.dax`.",
       "> Depois de gravar as medidas no modelo, aplique a **pasta de exibição** e o **formato** abaixo",
       "> (painel Propriedades da medida ou Exibição de modelo, com várias medidas selecionadas).", "",
       f"Total: **{len(linhas)} medidas**.", "",
       "| Medida | Pasta de exibição | Formato |", "|---|---|---|"] + linhas + [""]
(RAIZ / "powerbi" / "catalogo-medidas.md").write_text("\n".join(cat), encoding="utf-8")
print(f"OK -> powerbi/catalogo-medidas.md ({len(linhas)} medidas)")
