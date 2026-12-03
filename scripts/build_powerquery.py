"""
Gera as consultas Power Query derivadas do contrato de dados:

  powerquery/02_Contrato/Contrato.pq        esquema tipado de todas as entidades
  powerquery/04_Staging/stg_<Entidade>.pq   leitura + aplicação do contrato

As demais consultas (parâmetros, funções, dimensões, fatos, qualidade) são
escritas à mão e ficam versionadas em powerquery/.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
import modelo as M  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent / "powerquery"
CAB = "// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.\n"

# ---------------------------------------------------------------- Contrato
linhas = [CAB, "// Esquema de cada entidade: {Coluna, Tipo M, Obrigatória}.",
          "// O mesmo contrato vale para as tabelas tbl_<Entidade> (Excel) e as views ei.vw_<Entidade> (ERP).", "["]
ents = list(M.ENTIDADES.values())
for i, ent in enumerate(ents):
    linhas.append(f"    {ent['entidade']} = {{")
    cols = ent["colunas"]
    for j, c in enumerate(cols):
        sep = "," if j < len(cols) - 1 else ""
        obrig = "true" if c["obrig"] else "false"
        linhas.append(f'        {{"{c["nome"]}", {M.TIPOS[c["tipo"]][0]}, {obrig}}}{sep}')
    linhas.append("    }" + ("," if i < len(ents) - 1 else ""))
linhas.append("]")
(RAIZ / "02_Contrato").mkdir(parents=True, exist_ok=True)
(RAIZ / "02_Contrato" / "Contrato.pq").write_text("\n".join(linhas) + "\n", encoding="utf-8")

# ---------------------------------------------------------------- Staging
# listas puramente de validação (Canais, Modais…) ficam só no Excel
USADAS_NO_MODELO = {"Pedidos", "PedidoItens", "Embarques", "Recebimentos", "Clientes", "Produtos", "Equipe",
                    "Metas", "Cambio", "Paises", "Status", "CondPagto", "Incoterms", "Parametros",
                    "HistSnapshot", "LogAuditoria"}
STG = RAIZ / "04_Staging"
STG.mkdir(parents=True, exist_ok=True)
for f in STG.glob("stg_*.pq"):
    f.unlink()
for ent in ents:
    if ent["entidade"] not in USADAS_NO_MODELO:
        continue
    nome = ent["entidade"]
    txt = f"""{CAB}// stg_{nome} — {ent['descricao']}
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("{nome}"),
    Contrato = fnAplicarContrato(Origem, "{nome}")
in
    Contrato
"""
    (STG / f"stg_{nome}.pq").write_text(txt, encoding="utf-8")

print(f"OK -> {len(ents)} entidades no contrato; staging em {STG.relative_to(RAIZ.parent)}")
