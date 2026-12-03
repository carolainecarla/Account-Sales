"""
Gera excel/Export_Intelligence_Account_Sales.xlsx a partir do contrato
(modelo.py) e dos dados de exemplo (dados_exemplo.py).

    python scripts/build_workbook.py            # com dados de exemplo
    python scripts/build_workbook.py --vazio    # estrutura limpa (go-live)
"""
from __future__ import annotations

import sys
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

sys.path.insert(0, str(Path(__file__).parent))
import build_paineis  # noqa: E402
import dados_exemplo as D  # noqa: E402
import modelo as M  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
SAIDA = RAIZ / "excel" / "Export_Intelligence_Account_Sales.xlsx"
VAZIO = "--vazio" in sys.argv
LINHAS_DV = 20000  # alcance das validações (tabela pode crescer até aqui)

# ---------------------------------------------------------------- estilo
AZUL = "1B3A5C"
COR_CAMADA = {M.OPERACIONAL: "257DE0", M.CADASTRO: "008A17", M.APOIO: "8C8C8C", M.GOVERNANCA: "6A4CE2"}
F_TITULO = Font(name="Segoe UI", size=18, bold=True, color=AZUL)
F_SUB = Font(name="Segoe UI", size=10, color="666666")
F_H2 = Font(name="Segoe UI", size=12, bold=True, color=AZUL)
F_TXT = Font(name="Segoe UI", size=10, color="191919")
F_BOLD = Font(name="Segoe UI", size=10, bold=True, color="191919")
F_CALC_HDR = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
FILL_CALC = PatternFill("solid", fgColor="F2F2F2")
FILL_CALC_HDR = PatternFill("solid", fgColor="7F7F7F")
FILL_OK = PatternFill("solid", fgColor="E3F4E6")
FILL_ERRO = PatternFill("solid", fgColor="FBE3E3")
FILL_ALERTA = PatternFill("solid", fgColor="FFF2CC")
FILL_CARD = PatternFill("solid", fgColor="F4F7FB")
LINHA = Side(style="thin", color="D9D9D9")
BORDA = Border(top=LINHA, bottom=LINHA, left=LINHA, right=LINHA)

# ---------------------------------------------------------------- dados -> linhas
TUPLAS = {  # entidades cujos dados de exemplo são tuplas posicionais
    "Status": D.STATUS, "Incoterms": D.INCOTERMS, "Moedas": D.MOEDAS, "Modais": D.MODAIS,
    "CondPagto": D.COND_PAGTO, "Canais": D.CANAIS, "Segmentos": D.SEGMENTOS, "Paises": D.PAISES,
    "Equipe": D.EQUIPE, "Produtos": D.PRODUTOS, "Parametros": D.PARAMETROS,
}
FIXAS = {  # listas de apoio sem gerador
    "Regioes": [(r,) for r in ["América do Norte", "América do Sul", "Europa", "Ásia-Pacífico", "Oriente Médio & África"]],
    "MotivosPerda": [(m,) for m in ["Preço", "Prazo de entrega", "Concorrente local", "Especificação técnica", "Crédito não aprovado", "Desistência do cliente"]],
    "StatusCadastro": [("Ativo",), ("Inativo",), ("Bloqueado",)],
    "ABC": [("A",), ("B",), ("C",)],
    "Familias": [("Café", "Café verde e industrializado"), ("Cacau", "Derivados de cacau"),
                 ("Sucos", "Sucos concentrados e polpas"), ("Óleos", "Óleos vegetais e essenciais"), ("Proteínas", "Proteínas vegetais")],
}
DICTS = {"Clientes": D.CLIENTES, "Pedidos": D.PEDIDOS, "PedidoItens": D.ITENS, "Embarques": D.EMBARQUES,
         "Recebimentos": D.RECEBIMENTOS, "Cambio": D.CAMBIO, "Metas": D.METAS,
         "HistSnapshot": D.HIST, "LogAuditoria": D.LOG}
SEMPRE_PREENCHIDAS = set(TUPLAS) | set(FIXAS) | {"Cambio"}  # mesmo no modo --vazio
SEMPRE_PREENCHIDAS -= {"Equipe", "Produtos"}
SEMPRE_PREENCHIDAS |= {"Paises", "Parametros"}


def linhas(entidade):
    cols = M.colunas(entidade)
    if VAZIO and entidade not in SEMPRE_PREENCHIDAS:
        return []
    if entidade in TUPLAS:
        return [list(t) for t in TUPLAS[entidade]]
    if entidade in FIXAS:
        return [list(t) for t in FIXAS[entidade]]
    return [[r.get(c) for c in cols] for r in DICTS[entidade]]


# ---------------------------------------------------------------- construção
wb = Workbook()
wb.remove(wb.active)
ORDEM_ABAS = ["LEIA-ME", "PAINEL", "OPERACAO", "CONTROLE", "PEDIDOS", "PEDIDO_ITENS", "EMBARQUES", "RECEBIMENTOS",
              "CAD_CLIENTES", "CAD_PRODUTOS", "CAD_EQUIPE", "METAS", "CAMBIO", "CAD_PAISES",
              "LISTAS", "PARAMETROS", "HIST_SNAPSHOT", "LOG_AUDITORIA", "AUX_PAINEL", "DICIONARIO"]
for aba in ORDEM_ABAS:
    wb.create_sheet(aba)

posicao = {}        # entidade -> (aba, col_inicial, linha_cabecalho, n_linhas, colunas_total)
cursor_listas = 1   # LISTAS: tabelas lado a lado


def escrever_tabela(entidade):
    global cursor_listas
    ent = M.ENTIDADES[entidade]
    ws = wb[ent["aba"]]
    cols = ent["colunas"]
    calc = ent["calc"]
    dados = linhas(entidade)
    linha_hdr = 1
    col0 = 1
    if ent["aba"] == "LISTAS":
        col0 = cursor_listas
        cursor_listas += len(cols) + 1
    ncols = len(cols) + len(calc)

    for j, c in enumerate(cols):
        cell = ws.cell(row=linha_hdr, column=col0 + j, value=c["nome"])
        ws.column_dimensions[get_column_letter(col0 + j)].width = max(c["largura"] or 12, len(c["nome"]) + 3)
    for k, (nome, tipo, formula, larg) in enumerate(calc):
        ws.cell(row=linha_hdr, column=col0 + len(cols) + k, value=nome)
        ws.column_dimensions[get_column_letter(col0 + len(cols) + k)].width = max(larg, len(nome) + 3)

    n = max(len(dados), 1)  # tabela Excel precisa de ao menos 1 linha
    for i in range(n):
        r = linha_hdr + 1 + i
        valores = dados[i] if dados else [None] * len(cols)
        for j, c in enumerate(cols):
            v = valores[j]
            if v == "":
                v = None
            cell = ws.cell(row=r, column=col0 + j, value=v)
            cell.number_format = M.TIPOS[c["tipo"]][1] if c["tipo"] != "geral" else (
                "dd/mm/yyyy" if isinstance(v, (date, datetime)) else "General")
        for k, (nome, tipo, formula, _l) in enumerate(calc):
            cell = ws.cell(row=r, column=col0 + len(cols) + k, value="=" + formula)
            cell.number_format = M.TIPOS[tipo][1]
            cell.fill = FILL_CALC

    ref = f"{get_column_letter(col0)}{linha_hdr}:{get_column_letter(col0 + ncols - 1)}{linha_hdr + n}"
    tab = Table(displayName=ent["tabela"], ref=ref)
    tab.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2" if ent["camada"] != M.GOVERNANCA else "TableStyleMedium7",
                                        showRowStripes=True)
    tab._initialise_columns()
    for k, (nome, tipo, formula, _l) in enumerate(calc):
        tc = tab.tableColumns[len(cols) + k]
        from openpyxl.worksheet.table import TableFormula
        tc.calculatedColumnFormula = TableFormula(attr_text=formula)
    ws.add_table(tab)
    # cabeçalhos das colunas calculadas em cinza (sinal visual de "não editar")
    for k in range(len(calc)):
        h = ws.cell(row=linha_hdr, column=col0 + len(cols) + k)
        h.fill = FILL_CALC_HDR
        h.font = F_CALC_HDR
    # comentários com a descrição de cada coluna
    from openpyxl.comments import Comment
    for j, c in enumerate(cols):
        txt = c["desc"] + (" [obrigatório]" if c["obrig"] else "")
        cm = Comment(txt, "Contrato de dados")
        cm.width, cm.height = 260, 70
        ws.cell(row=linha_hdr, column=col0 + j).comment = cm
    for k, (nome_c, _t, _f, _l) in enumerate(calc):
        cm = Comment("CALCULADA — não digitar. " + M.CALC_DESC.get(nome_c, ""), "Contrato de dados")
        cm.width, cm.height = 260, 70
        ws.cell(row=linha_hdr, column=col0 + len(cols) + k).comment = cm
    posicao[entidade] = (ws, col0, linha_hdr, n, len(cols))


for ent in M.ENTIDADES:
    escrever_tabela(ent)

# ---------------------------------------------------------------- nomes definidos
def nome(n, ref):
    wb.defined_names[n] = DefinedName(n, attr_text=ref)


LISTAS = {
    "lst_Status": "tbl_Status[Status]", "lst_Incoterm": "tbl_Incoterms[Incoterm]", "lst_Moeda": "tbl_Moedas[Moeda]",
    "lst_Modal": "tbl_Modais[Modal]", "lst_CondPagto": "tbl_CondPagto[Cond_Pagto]", "lst_Canal": "tbl_Canais[Canal]",
    "lst_Segmento": "tbl_Segmentos[Segmento]", "lst_Regiao": "tbl_Regioes[Regiao]", "lst_MotivoPerda": "tbl_MotivosPerda[Motivo_Perda]",
    "lst_StatusCadastro": "tbl_StatusCadastro[Status_Cadastro]", "lst_ABC": "tbl_ABC[Classe_ABC]",
    "lst_Paises": "tbl_Paises[ISO_Pais]", "lst_Clientes": "tbl_Clientes[ID_Cliente]", "lst_AM": "tbl_Equipe[ID_AM]",
    "lst_SKU": "tbl_Produtos[SKU]", "lst_Familia": "tbl_Familias[Familia]", "lst_Pedidos": "tbl_Pedidos[ID_Pedido]", "lst_Invoices": "tbl_Embarques[Num_Invoice]",
}
for k, v in LISTAS.items():
    nome(k, v)
# parâmetro DataCorte como nome absoluto (usado em fórmulas e formatação condicional)
_ws_p = wb["PARAMETROS"]
_lin_corte = next(r for r in range(2, 30) if _ws_p.cell(row=r, column=1).value == "DataCorte")
nome("prm_DataCorte", f"PARAMETROS!$B${_lin_corte}")
_ws_p.cell(row=_lin_corte, column=2).number_format = "dd/mm/yyyy"
_lin_tol = next(r for r in range(2, 30) if _ws_p.cell(row=r, column=1).value == "ToleranciaOTD")
nome("prm_ToleranciaOTD", f"PARAMETROS!$B${_lin_tol}")

# ---------------------------------------------------------------- validações
def letra(entidade, coluna):
    ws, col0, _h, _n, _nc = posicao[entidade]
    idx = M.colunas(entidade).index(coluna)
    return get_column_letter(col0 + idx)


MSG_ERRO = "Valor fora do contrato de dados. Consulte a aba DICIONARIO ou as listas em LISTAS."
for entidade, ent in M.ENTIDADES.items():
    if ent["camada"] in (M.APOIO, M.GOVERNANCA):
        continue
    ws = posicao[entidade][0]
    for c in ent["colunas"]:
        L = letra(entidade, c["nome"])
        rng_ = f"{L}2:{L}{LINHAS_DV}"
        dv = None
        if c["lista"]:
            dv = DataValidation(type="list", formula1=f"={c['lista']}", allow_blank=not c["obrig"])
        elif c["chave"] or c["valida"] == "unico":
            dv = DataValidation(type="custom", formula1=f"=COUNTIF(${L}:${L},{L}2)=1", allow_blank=False)
            dv.error = "Chave duplicada: este identificador já existe na tabela."
        elif c["valida"] == "positivo":
            dv = DataValidation(type="decimal", operator="greaterThan", formula1="0")
            dv.error = "Informe um número maior que zero."
        elif c["valida"] == "naoneg":
            dv = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0")
            dv.error = "Informe um número maior ou igual a zero."
        elif c["valida"] == "pct":
            dv = DataValidation(type="decimal", operator="between", formula1="0", formula2="0.3")
            dv.error = "Desconto deve ficar entre 0% e 30%. Acima disso, exige aprovação fora da planilha."
        elif c["valida"] == "data":
            dv = DataValidation(type="date", operator="between", formula1="DATE(2015,1,1)", formula2="DATE(2035,12,31)")
            dv.error = "Data inválida (use dd/mm/aaaa entre 2015 e 2035)."
        elif c["valida"] == "prev>=pedido":
            Lp = letra(entidade, "Data_Pedido")
            dv = DataValidation(type="custom", formula1=f"=AND(ISNUMBER({L}2),{L}2>={Lp}2)")
            dv.error = "A data prevista de embarque não pode ser anterior à data do pedido."
        elif c["valida"] == "ano":
            dv = DataValidation(type="whole", operator="between", formula1="2020", formula2="2040")
        elif c["valida"] == "mes":
            dv = DataValidation(type="whole", operator="between", formula1="1", formula2="12")
        if dv is None:
            continue
        dv.showErrorMessage = True
        dv.errorStyle = "stop"
        dv.errorTitle = f"{ent['tabela']} › {c['nome']}"
        dv.error = dv.error or MSG_ERRO
        dv.promptTitle = c["nome"]
        dv.prompt = c["desc"][:250]
        dv.showInputMessage = True
        dv.add(rng_)
        ws.add_data_validation(dv)

# ---------------------------------------------------------------- formatação condicional
ws = wb["PEDIDOS"]
Ls, Lpv = letra("Pedidos", "Status"), letra("Pedidos", "Data_Prevista_Embarque")
ultima = get_column_letter(len(M.colunas("Pedidos")) + len(M.ENTIDADES["Pedidos"]["calc"]))
ws.conditional_formatting.add(
    f"A2:{ultima}{LINHAS_DV}",
    FormulaRule(formula=[f'AND(OR(${Ls}2="Confirmado",${Ls}2="Em Produção"),${Lpv}2<prm_DataCorte)'], fill=FILL_ERRO))
ws.conditional_formatting.add(
    f"{letra('Pedidos', 'Motivo_Perda')}2:{letra('Pedidos', 'Motivo_Perda')}{LINHAS_DV}",
    FormulaRule(formula=[f'AND(OR(${Ls}2="Perdido",${Ls}2="Cancelado"),LEN({letra("Pedidos", "Motivo_Perda")}2)=0)'], fill=FILL_ALERTA))
ws = wb["PEDIDO_ITENS"]
Lp = letra("PedidoItens", "Preco_Unitario")
ws.conditional_formatting.add(f"{Lp}2:{Lp}{LINHAS_DV}", FormulaRule(formula=[f"AND(ISNUMBER({Lp}2),{Lp}2<=0)"], fill=FILL_ERRO))
ws = wb["CAD_CLIENTES"]
La = letra("Clientes", "ID_AM")
ws.conditional_formatting.add(f"{La}2:{La}{LINHAS_DV}", FormulaRule(formula=[f'AND($A2<>"",LEN({La}2)=0)'], fill=FILL_ERRO))

# ---------------------------------------------------------------- guias, congelar, zoom
for entidade, ent in M.ENTIDADES.items():
    ws = wb[ent["aba"]]
    ws.sheet_properties.tabColor = COR_CAMADA[ent["camada"]]
    if ent["aba"] != "LISTAS":
        ws.freeze_panes = "B2"
    ws.sheet_view.zoomScale = 90
wb["LISTAS"].freeze_panes = "A2"

# ---------------------------------------------------------------- CONTROLE
ws = wb["CONTROLE"]
ws.sheet_properties.tabColor = AZUL
ws.sheet_view.showGridLines = False
ws.column_dimensions["A"].width = 3
ws.column_dimensions["B"].width = 8
ws.column_dimensions["C"].width = 58
ws.column_dimensions["D"].width = 16
ws.column_dimensions["E"].width = 16
ws.column_dimensions["F"].width = 46
ws["B2"] = "Painel de controle operacional"
ws["B2"].font = F_TITULO
ws["B3"] = "Indicadores de operação e regras de qualidade recalculados a cada alteração. Data de corte:"
ws["B3"].font = F_SUB
ws["F3"] = "=prm_DataCorte"
ws["F3"].number_format = "dd/mm/yyyy"
ws["F3"].font = F_BOLD

ws["B5"] = "Operação"
ws["B5"].font = F_H2
KPIS = [
    ("Pedidos cadastrados", "=ROWS(tbl_Pedidos[ID_Pedido])", "0"),
    ("Pipeline aberto (Oportunidade + Proposta)", '=COUNTIF(tbl_Pedidos[Status],"Oportunidade")+COUNTIF(tbl_Pedidos[Status],"Proposta")', "0"),
    ("Carteira a embarcar (Confirmado + Em Produção)", '=COUNTIF(tbl_Pedidos[Status],"Confirmado")+COUNTIF(tbl_Pedidos[Status],"Em Produção")', "0"),
    ("Carteira com embarque atrasado", '=COUNTIFS(tbl_Pedidos[Status],"Confirmado",tbl_Pedidos[Data_Prevista_Embarque],"<"&prm_DataCorte)+COUNTIFS(tbl_Pedidos[Status],"Em Produção",tbl_Pedidos[Data_Prevista_Embarque],"<"&prm_DataCorte)', "0"),
    ("Embarques no mês da data de corte", '=COUNTIFS(tbl_Embarques[Data_Embarque],">="&DATE(YEAR(prm_DataCorte),MONTH(prm_DataCorte),1),tbl_Embarques[Data_Embarque],"<="&prm_DataCorte)', "0"),
    ("Invoices em aberto (sem recebimento)", "=SUMPRODUCT(--(COUNTIF(tbl_Recebimentos[Num_Invoice],tbl_Embarques[Num_Invoice])=0))", "0"),
    ("Último evento de auditoria", "=MAX(tbl_LogAuditoria[Data_Hora])", "dd/mm/yyyy hh:mm"),
    ("Último snapshot de histórico", "=MAX(tbl_HistSnapshot[Data_Snapshot])", "dd/mm/yyyy"),
]
r = 6
for rotulo, formula, fmt in KPIS:
    ws.cell(row=r, column=3, value=rotulo).font = F_TXT
    c = ws.cell(row=r, column=4, value=formula)
    c.number_format = fmt
    c.font = F_BOLD
    for col in (3, 4):
        ws.cell(row=r, column=col).fill = FILL_CARD
        ws.cell(row=r, column=col).border = BORDA
    r += 1

r += 1
ws.cell(row=r, column=2, value="Qualidade de dados").font = F_H2
r += 1
hdr = ["Regra", "Descrição", "Ocorrências", "Situação", "Como corrigir"]
for j, h in enumerate(hdr):
    c = ws.cell(row=r, column=2 + j, value=h)
    c.font = F_CALC_HDR
    c.fill = PatternFill("solid", fgColor=AZUL)
REGRAS = [
    ("DQ01", "Itens com SKU inexistente no cadastro", "=SUMPRODUCT(--(COUNTIF(tbl_Produtos[SKU],tbl_PedidoItens[SKU])=0))", "Corrigir o SKU em PEDIDO_ITENS ou cadastrar o produto."),
    ("DQ02", "Itens de pedido inexistente", "=SUMPRODUCT(--(COUNTIF(tbl_Pedidos[ID_Pedido],tbl_PedidoItens[ID_Pedido])=0))", "Cadastrar o cabeçalho em PEDIDOS antes dos itens."),
    ("DQ03", "Pedidos com cliente inexistente", "=SUMPRODUCT(--(COUNTIF(tbl_Clientes[ID_Cliente],tbl_Pedidos[ID_Cliente])=0))", "Selecionar um ID_Cliente válido."),
    ("DQ04", "Pedidos sem nenhum item", "=SUMPRODUCT(--(COUNTIF(tbl_PedidoItens[ID_Pedido],tbl_Pedidos[ID_Pedido])=0))", "Incluir ao menos um item em PEDIDO_ITENS."),
    ("DQ05", "IDs de pedido duplicados", "=ROWS(tbl_Pedidos[ID_Pedido])-SUMPRODUCT((tbl_Pedidos[ID_Pedido]<>\"\")/COUNTIF(tbl_Pedidos[ID_Pedido],tbl_Pedidos[ID_Pedido]&\"\"))", "Renumerar o pedido duplicado."),
    ("DQ06", "Itens com preço unitário zerado ou negativo", '=COUNTIF(tbl_PedidoItens[Preco_Unitario],"<=0")', "Informar o preço negociado."),
    ("DQ07", "Previsão de embarque anterior à data do pedido", "=SUMPRODUCT(--(tbl_Pedidos[Data_Prevista_Embarque]<tbl_Pedidos[Data_Pedido]))", "Ajustar Data_Prevista_Embarque."),
    ("DQ08", "Clientes sem Account Manager", "=SUMPRODUCT(--(LEN(tbl_Clientes[ID_AM])=0))", "Atribuir um ID_AM (obrigatório para RLS)."),
    ("DQ09", "Embarques de pedido inexistente", "=SUMPRODUCT(--(COUNTIF(tbl_Pedidos[ID_Pedido],tbl_Embarques[ID_Pedido])=0))", "Corrigir o ID_Pedido do embarque."),
    ("DQ10", "Recebimentos de invoice inexistente", "=SUMPRODUCT(--(COUNTIF(tbl_Embarques[Num_Invoice],tbl_Recebimentos[Num_Invoice])=0))", "Corrigir o número da invoice."),
    ("DQ11", "Pedidos Embarcado/Liquidado sem registro de embarque", '=SUMPRODUCT(((tbl_Pedidos[Status]="Embarcado")+(tbl_Pedidos[Status]="Liquidado"))*(COUNTIF(tbl_Embarques[ID_Pedido],tbl_Pedidos[ID_Pedido])=0))', "Lançar o embarque em EMBARQUES."),
    ("DQ12", "Perdidos/Cancelados sem motivo", '=COUNTIFS(tbl_Pedidos[Status],"Perdido",tbl_Pedidos[Motivo_Perda],"")+COUNTIFS(tbl_Pedidos[Status],"Cancelado",tbl_Pedidos[Motivo_Perda],"")', "Informar Motivo_Perda."),
    ("DQ13", "Itens sem taxa de câmbio para conversão", '=COUNTIFS(tbl_PedidoItens[Calc_Valor_Liquido],">0",tbl_PedidoItens[Calc_Valor_USD],0)', "Cadastrar a taxa média do mês em CAMBIO."),
]
r += 1
lin_regra0 = r
for cod, desc, formula, acao in REGRAS:
    ws.cell(row=r, column=2, value=cod).font = F_BOLD
    ws.cell(row=r, column=3, value=desc).font = F_TXT
    c = ws.cell(row=r, column=4, value=formula)
    c.font = F_BOLD
    c.number_format = "0"
    ws.cell(row=r, column=5, value=f'=IF(D{r}=0,"✔ OK","✖ Corrigir")').font = F_BOLD
    ws.cell(row=r, column=6, value=acao).font = F_TXT
    for col in range(2, 7):
        ws.cell(row=r, column=col).border = BORDA
    r += 1
ws.conditional_formatting.add(f"E{lin_regra0}:E{r - 1}", FormulaRule(formula=[f"D{lin_regra0}=0"], fill=FILL_OK))
ws.conditional_formatting.add(f"E{lin_regra0}:E{r - 1}", FormulaRule(formula=[f"D{lin_regra0}>0"], fill=FILL_ERRO))
r += 1
ws.cell(row=r, column=2, value="Lista registro a registro: python scripts/validar_planilha.py <arquivo.xlsx>. As mesmas regras existem no Power Query (fOcorrenciasQualidade), se o Power BI for usado.").font = F_SUB

# ---------------------------------------------------------------- LEIA-ME
ws = wb["LEIA-ME"]
ws.sheet_properties.tabColor = AZUL
ws.sheet_view.showGridLines = False
ws.column_dimensions["A"].width = 3
ws.column_dimensions["B"].width = 24
ws.column_dimensions["C"].width = 18
ws.column_dimensions["D"].width = 96
ws["B2"] = "Export Intelligence · Account Sales"
ws["B2"].font = Font(name="Segoe UI", size=22, bold=True, color=AZUL)
ws["B3"] = ("Sistema de gestão de exportações hospedado no Excel: tabelas relacionadas (base) · colunas Calc_* (tratamento) · "
            "PAINEL, OPERACAO e CONTROLE (gestão). Python gera a estrutura e valida a base; Power BI é opcional.")
ws["B3"].font = F_SUB
ws["B4"] = f"Versão da estrutura 2.0.0 · gerado em {date.today():%d/%m/%Y}" + (" · estrutura vazia" if VAZIO else " · contém DADOS FICTÍCIOS de demonstração")
ws["B4"].font = F_SUB

r = 6
ws.cell(row=r, column=2, value="Regras de uso").font = F_H2
REGRAS_USO = [
    "1. Cada aba contém UMA tabela Excel (tbl_*). Digite sempre dentro da tabela: a linha nova herda validações e fórmulas.",
    "2. Não renomeie, não reordene e não insira colunas no meio das tabelas. O layout é um contrato com o Power Query e o ERP (aba DICIONARIO).",
    "3. Colunas com cabeçalho cinza (Calc_*) são o tratamento dos dados (câmbio, status, aging…): não digite nelas. Elas alimentam os painéis.",
    "4. Use as listas suspensas: os valores válidos vivem na aba LISTAS e nos cadastros (CAD_*). Para um valor novo, cadastre primeiro.",
    "5. IDs são únicos e nunca reaproveitados. Pedido cancelado continua na base com Status = Cancelado (não apague linhas).",
    "6. Mudou um status, data prometida ou preço? A macro de auditoria grava o antes/depois em LOG_AUDITORIA (versão .xlsm).",
    "7. Antes de fechar o arquivo, confira a aba CONTROLE: todas as regras de qualidade devem estar em ✔ OK.",
    "9. Painéis: escolha ano, mês, região, AM, família e moeda nas células amarelas do PAINEL. A OPERACAO usa os mesmos filtros.",
    "10. A data de referência de tudo (atrasos, aging, posição) é DataCorte, na aba PARAMETROS.",
    "8. HIST_SNAPSHOT e LOG_AUDITORIA são somente-inclusão (append-only). Não edite nem apague linhas dessas abas.",
]
for t in REGRAS_USO:
    r += 1
    ws.cell(row=r, column=2, value=t).font = F_TXT

r += 2
ws.cell(row=r, column=2, value="Mapa das abas").font = F_H2
r += 1
for j, h in enumerate(["Aba", "Camada", "Conteúdo"]):
    c = ws.cell(row=r, column=2 + j, value=h)
    c.font = F_CALC_HDR
    c.fill = PatternFill("solid", fgColor=AZUL)
NOME_CAMADA = {M.OPERACIONAL: "Operacional", M.CADASTRO: "Cadastro", M.APOIO: "Apoio", M.GOVERNANCA: "Governança"}
vistas = set()
mapa = [("PAINEL", "Gestão", "Painel executivo com filtros: receita × ano anterior × meta, AMs, famílias, regiões, top 10 clientes.", AZUL),
        ("OPERACAO", "Gestão", "Pipeline por estágio, carteira por mês, clientes por situação, OTD mensal e aging de recebíveis.", AZUL),
        ("CONTROLE", "Gestão", "Indicadores operacionais e regras de qualidade de dados (DQ01–DQ13).", AZUL)]
for ent in M.ENTIDADES.values():
    if ent["aba"] in vistas:
        continue
    vistas.add(ent["aba"])
    desc = ent["descricao"] if ent["aba"] != "LISTAS" else "Tabelas de apoio às listas suspensas (status, incoterms, moedas, modais, condições de pagamento…)."
    mapa.append((ent["aba"], NOME_CAMADA[ent["camada"]], desc, COR_CAMADA[ent["camada"]]))
mapa.append(("AUX_PAINEL", "Apoio", "Listas dos filtros e indicadores nomeados (k_*) com a regra de cálculo de cada um.", COR_CAMADA[M.APOIO]))
mapa.append(("DICIONARIO", "Governança", "Dicionário de dados: todas as colunas, tipos, obrigatoriedade e regras.", COR_CAMADA[M.GOVERNANCA]))
for aba, camada, desc, cor in mapa:
    r += 1
    c = ws.cell(row=r, column=2, value=aba)
    c.hyperlink = f"#'{aba}'!A1"
    c.font = Font(name="Segoe UI", size=10, bold=True, color="1757AC", underline="single")
    ws.cell(row=r, column=3, value=camada).font = Font(name="Segoe UI", size=10, bold=True, color="FFFFFF")
    ws.cell(row=r, column=3).fill = PatternFill("solid", fgColor=cor)
    ws.cell(row=r, column=4, value=desc).font = F_TXT
    for col in range(2, 5):
        ws.cell(row=r, column=col).border = BORDA

r += 2
ws.cell(row=r, column=2, value="Fluxo de status do pedido").font = F_H2
r += 1
ws.cell(row=r, column=2, value="Oportunidade → Proposta → Confirmado → Em Produção → Embarcado → Liquidado   (saídas: Perdido, Cancelado)").font = F_TXT
r += 1
ws.cell(row=r, column=2, value="Receita exportada = valor da mercadoria dos pedidos Embarcado/Liquidado, na data de embarque (BL). Carteira = Confirmado + Em Produção. Pipeline ponderado = valor × probabilidade do status.").font = F_SUB

# ---------------------------------------------------------------- DICIONARIO
ws = wb["DICIONARIO"]
ws.sheet_properties.tabColor = COR_CAMADA[M.GOVERNANCA]
cab = ["Tabela", "Aba", "View ERP", "Coluna", "Tipo", "Obrigatória", "Chave", "Lista/Regra", "Descrição"]
larg = [18, 15, 18, 26, 11, 11, 7, 22, 80]
dic = []
for ent in M.ENTIDADES.values():
    for c in ent["colunas"]:
        dic.append([ent["tabela"], ent["aba"], f"ei.{ent['view_erp']}", c["nome"], c["tipo"], "Sim" if c["obrig"] else "Não",
                    "PK" if c["chave"] else "", c["lista"] or (c["valida"] or ""), c["desc"]])
    for nome_, tipo, formula, _l in ent["calc"]:
        dic.append([ent["tabela"], ent["aba"], "— (não exportar)", nome_, tipo, "Calculada", "", "fórmula", M.CALC_DESC.get(nome_, "Tratamento calculado na planilha (alimenta os painéis).")])
for j, h in enumerate(cab):
    ws.cell(row=1, column=j + 1, value=h)
    ws.column_dimensions[get_column_letter(j + 1)].width = larg[j]
for i, row in enumerate(dic):
    for j, v in enumerate(row):
        ws.cell(row=2 + i, column=j + 1, value=v)
t = Table(displayName="tbl_Dicionario", ref=f"A1:{get_column_letter(len(cab))}{len(dic) + 1}")
t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
ws.add_table(t)
ws.freeze_panes = "E2"

# ---------------------------------------------------------------- painéis nativos (PAINEL, OPERACAO, AUX_PAINEL)
build_paineis.construir(wb)

# ---------------------------------------------------------------- finalização
for ws in wb.worksheets:
    for row in ws.iter_rows(min_row=1, max_row=1):
        for c in row:
            if c.value and ws.title not in ("LEIA-ME", "CONTROLE", "PAINEL", "OPERACAO", "AUX_PAINEL"):
                c.alignment = Alignment(vertical="center")
wb.calculation.fullCalcOnLoad = True
wb.active = 0
SAIDA.parent.mkdir(parents=True, exist_ok=True)
wb.save(SAIDA)
print(f"OK -> {SAIDA.relative_to(RAIZ)}  ({SAIDA.stat().st_size / 1024:.0f} KB)")
