"""
Painéis nativos do Excel: PAINEL (executivo), OPERACAO (pipeline, logística, recebíveis)
e AUX_PAINEL (listas dos filtros + indicadores nomeados k_*).

Tudo é fórmula sobre as colunas Calc_* das tabelas: o painel recalcula sozinho a cada
lançamento, inclusive no Excel para a Web, sem macro, Power Query ou Power BI.

Organização das fórmulas:
  * filtros    -> nomes pnl_* (células amarelas do PAINEL)
  * período    -> pnl_Ini / pnl_Fim (e o mesmo período do ano anterior: pnl_IniAA / pnl_FimAA)
  * critérios  -> pnl_cRegiao / pnl_cAM / pnl_cFamilia ("<>(todas)" quando não há filtro)
  * indicadores-> nomes k_* na aba AUX_PAINEL, cada um com a explicação ao lado
Chamado por build_workbook.py.
"""
from __future__ import annotations

from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.formatting.rule import CellIsRule, DataBarRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

# ---------------------------------------------------------------- estilo (mesma paleta do protótipo)
AZUL = "1B3A5C"
S1, S2, S3, S4 = "257DE0", "F47230", "00B894", "F2A600"
CINZA_EIXO = "C2C2C2"
FONTE = "Segoe UI"
F_TIT = Font(name=FONTE, size=18, bold=True, color=AZUL)
F_SUB = Font(name=FONTE, size=10, color="666666")
F_H2 = Font(name=FONTE, size=12, bold=True, color=AZUL)
F_TXT = Font(name=FONTE, size=10, color="191919")
F_BOLD = Font(name=FONTE, size=10, bold=True, color="191919")
F_ROT = Font(name=FONTE, size=9, color="666666")
F_KPI = Font(name=FONTE, size=20, bold=True, color="191919")
F_HDR = Font(name=FONTE, size=10, bold=True, color="FFFFFF")
F_FILTRO = Font(name=FONTE, size=11, bold=True, color="191919")
FILL_HDR = PatternFill("solid", fgColor=AZUL)
FILL_CARD = PatternFill("solid", fgColor="F4F7FB")
FILL_FILTRO = PatternFill("solid", fgColor="FFF4CC")
FILL_TOTAL = PatternFill("solid", fgColor="E8EEF6")
FILL_OK = PatternFill("solid", fgColor="E3F4E6")
FILL_ALERTA = PatternFill("solid", fgColor="FFF2CC")
FILL_ERRO = PatternFill("solid", fgColor="FBE3E3")
LINHA = Side(style="thin", color="D9D9D9")
BORDA = Border(top=LINHA, bottom=LINHA, left=LINHA, right=LINHA)
BORDA_BAIXO = Border(bottom=LINHA)

FMT_VALOR = "#,##0"
FMT_MI = '#,##0.0,," mi"'
FMT_PCT = "0.0%"
FMT_VAR = "+0.0%;-0.0%;0.0%"
FMT_DATA = "dd/mm/yyyy"

MESES = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]
STATUS_ABERTOS = ["Oportunidade", "Proposta", "Confirmado", "Em Produção", "Embarcado"]
FAIXAS_AGING = ["A vencer", "1–30 dias", "31–60 dias", "61–90 dias", "> 90 dias"]
SITUACOES = ["Novo (12m)", "Ativo", "Em risco", "Inativo", "Sem compras", "Bloqueado"]

IT = "tbl_PedidoItens"


# ---------------------------------------------------------------- utilitários de fórmula
def nome(wb, n, ref):
    wb.defined_names[n] = DefinedName(n, attr_text=ref)


def moeda(usd, brl):
    """Escolhe a expressão em USD ou BRL conforme o filtro de moeda."""
    return f'IF(pnl_Moeda="BRL",{brl},{usd})'


def crit_itens(ini=None, fim=None, receita=True, grupo=None, regiao="pnl_cRegiao", am="pnl_cAM",
               familia="pnl_cFamilia", extra=""):
    """Critérios SUMIFS sobre tbl_PedidoItens (período pela Calc_Data_Referencia)."""
    c = []
    if receita:
        c.append(f"{IT}[Calc_Receita],1")
    if grupo:
        c.append(f'{IT}[Calc_Grupo],"{grupo}"')
    if ini:
        c.append(f'{IT}[Calc_Data_Referencia],">="&{ini}')
    if fim:
        c.append(f'{IT}[Calc_Data_Referencia],"<="&{fim}')
    if regiao:
        c.append(f"{IT}[Calc_Regiao],{regiao}")
    if am:
        c.append(f"{IT}[Calc_AM],{am}")
    if familia:
        c.append(f"{IT}[Calc_Familia],{familia}")
    if extra:
        c.append(extra)
    return ",".join(c)


def soma_itens(crit, usd="Calc_Valor_USD", brl="Calc_Valor_BRL"):
    return moeda(f"SUMIFS({IT}[{usd}],{crit})", f"SUMIFS({IT}[{brl}],{crit})")


def meta(ini, fim_exclusivo, am="pnl_cAM"):
    """Meta (na moeda do painel) dos meses com Calc_Data_Mes em [ini, fim_exclusivo)."""
    c = (f'tbl_Metas[Calc_Data_Mes],">="&{ini},tbl_Metas[Calc_Data_Mes],"<"&{fim_exclusivo},'
         f"tbl_Metas[Calc_AM],{am}")
    return moeda(f"SUMIFS(tbl_Metas[Meta_Receita_USD],{c})", f"SUMIFS(tbl_Metas[Calc_Meta_BRL],{c})")


def meta_pro_rata(ini, fim, am="pnl_cAM"):
    """Meta de [ini, fim]: meses completos + fração (dias) do mês de 'fim'."""
    m0 = f"DATE(YEAR({fim}),MONTH({fim}),1)"
    m1 = f"EDATE({m0},1)"
    return (f"({meta(ini, m0, am)}+({meta(m0, m1, am)})*DAY({fim})/DAY(EOMONTH({fim},0)))")


# ---------------------------------------------------------------- utilitários de layout
def celula(ws, ref, valor, fonte=F_TXT, fmt=None, fill=None, alinhar=None, borda=None):
    c = ws[ref]
    c.value = valor
    c.font = fonte
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill
    if alinhar:
        c.alignment = alinhar
    if borda:
        c.border = borda
    return c


def cabecalho(ws, linha, col0, titulos, larguras=None):
    for j, t in enumerate(titulos):
        c = ws.cell(row=linha, column=col0 + j, value=t)
        c.font = F_HDR
        c.fill = FILL_HDR
        c.alignment = Alignment(horizontal="left" if j == 0 else "right", vertical="center", wrap_text=True)
    ws.row_dimensions[linha].height = 30


def linha_tabela(ws, linha, col0, valores, fmts, total=False):
    for j, (v, f) in enumerate(zip(valores, fmts)):
        c = ws.cell(row=linha, column=col0 + j, value=v)
        c.font = F_BOLD if (total or j == 0) else F_TXT
        if f:
            c.number_format = f
        c.border = BORDA_BAIXO
        c.alignment = Alignment(horizontal="right" if (f and j > 0) else "left")
        if total:
            c.fill = FILL_TOTAL


def ocultar_na(ws, faixa):
    """#N/A (meses futuros, meta não aplicável) fica invisível — o gráfico mostra lacuna."""
    primeira = faixa.split(":")[0]
    ws.conditional_formatting.add(faixa, FormulaRule(formula=[f"ISNA({primeira})"], font=Font(color="FFFFFF")))


def titulo_secao(ws, ref, texto, nota=None):
    celula(ws, ref, texto, F_H2)
    if nota:
        col = ''.join(ch for ch in ref if ch.isalpha())
        lin = int(''.join(ch for ch in ref if ch.isdigit())) + 1
        celula(ws, f"{col}{lin}", nota, F_SUB)


def cartao(ws, col, linha, rotulo, valor, fmt, sub_rotulo, sub_valor, sub_fmt):
    """Cartão de KPI de 2 colunas x 3 linhas."""
    a, b = get_column_letter(col), get_column_letter(col + 1)
    ws.merge_cells(f"{a}{linha}:{b}{linha}")
    ws.merge_cells(f"{a}{linha + 1}:{b}{linha + 1}")
    celula(ws, f"{a}{linha}", rotulo, F_ROT, alinhar=Alignment(vertical="bottom", wrap_text=True))
    celula(ws, f"{a}{linha + 1}", valor, F_KPI, fmt, alinhar=Alignment(vertical="center"))
    celula(ws, f"{a}{linha + 2}", sub_rotulo, F_ROT, alinhar=Alignment(vertical="center"))
    celula(ws, f"{b}{linha + 2}", sub_valor, Font(name=FONTE, size=9, bold=True, color="191919"), sub_fmt,
           alinhar=Alignment(horizontal="right", vertical="center"))
    for r in range(linha, linha + 3):
        for cc in (col, col + 1):
            ws.cell(row=r, column=cc).fill = FILL_CARD
    for cc in (col, col + 1):
        ws.cell(row=linha, column=cc).border = Border(top=Side(style="medium", color=S1))


def estilo_grafico(ch, titulo, altura=7.2, largura=16.5):
    ch.title = titulo
    ch.height, ch.width = altura, largura
    ch.legend.position = "b"
    ch.y_axis.majorGridlines.spPr = None
    try:
        from openpyxl.chart.shapes import GraphicalProperties
        from openpyxl.drawing.line import LineProperties
        ch.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="E7E7E7"))
    except Exception:  # pragma: no cover
        pass
    ch.x_axis.delete = False
    ch.y_axis.delete = False
    return ch


def cor_serie(serie, cor, linha=False):
    if linha:
        serie.graphicalProperties.line.solidFill = cor
        serie.graphicalProperties.line.width = 28575  # 2,25 pt
        serie.smooth = False
    else:
        serie.graphicalProperties.solidFill = cor
        serie.graphicalProperties.line.solidFill = cor


def preparar_aba(ws, cor_guia, n_colunas=17, largura=12.3):
    ws.sheet_view.showGridLines = False
    ws.sheet_view.zoomScale = 90
    ws.sheet_properties.tabColor = cor_guia
    ws.column_dimensions["A"].width = 2.5
    for j in range(2, n_colunas + 1):
        ws.column_dimensions[get_column_letter(j)].width = largura
    # impressão/PDF: A4 paisagem, ajustado à largura
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.print_options.horizontalCentered = True


# ==================================================================================================
def construir(wb):
    ws_aux = wb["AUX_PAINEL"]
    _aux(wb, ws_aux)
    _painel(wb, wb["PAINEL"])
    _operacao(wb, wb["OPERACAO"])


# ---------------------------------------------------------------- AUX_PAINEL
def _aux(wb, ws):
    preparar_aba(ws, "8C8C8C", 9, 14)
    ws.column_dimensions["B"].width = 20
    ws.column_dimensions["C"].width = 22
    ws.column_dimensions["D"].width = 3
    ws.column_dimensions["E"].width = 24
    ws.column_dimensions["F"].width = 16
    ws.column_dimensions["G"].width = 90
    celula(ws, "B2", "Apoio dos painéis", F_TIT)
    celula(ws, "B3", "Listas dos filtros e indicadores nomeados (k_*) usados no PAINEL e na OPERACAO. "
                     "Não digite nesta aba: tudo é fórmula.", F_SUB)

    # listas dos filtros (coluna B..C) ------------------------------------------------------
    listas = [
        ("Anos", [f"=YEAR(prm_DataCorte)-{i}" for i in range(3, -2, -1)], "lst_pnlAno"),
        ("Meses", list(range(1, 13)), "lst_pnlMes"),
        ("Regiões", ["Todas"] + [f'=IFERROR(INDEX(tbl_Regioes[Regiao],{i}),"")' for i in range(1, 16)], "lst_pnlRegiao"),
        ("Account Managers", ["Todos"] + [f'=IFERROR(INDEX(tbl_Equipe[Nome],{i}),"")' for i in range(1, 31)], "lst_pnlAM"),
        ("Famílias", ["Todas"] + [f'=IFERROR(INDEX(tbl_Familias[Familia],{i}),"")' for i in range(1, 21)], "lst_pnlFamilia"),
        ("Moedas", ["USD", "BRL"], "lst_pnlMoeda"),
    ]
    r = 5
    celula(ws, f"B{r}", "Listas dos filtros", F_H2)
    r += 1
    for titulo, itens, nm in listas:
        celula(ws, f"B{r}", titulo, F_HDR, fill=FILL_HDR)
        celula(ws, f"C{r}", "", F_HDR, fill=FILL_HDR)
        ini = r + 1
        for v in itens:
            r += 1
            celula(ws, f"C{r}", v, F_TXT)
        fim = r
        # lista dinâmica: corta as linhas vazias do fim (OFFSET + COUNTIF de texto/numero)
        nome(wb, nm, f'OFFSET(AUX_PAINEL!$C${ini},0,0,MAX(1,SUMPRODUCT(--(LEN(AUX_PAINEL!$C${ini}:$C${fim})>0))),1)')
        r += 2

    # indicadores (E..G) --------------------------------------------------------------------
    per = crit_itens("pnl_Ini", "pnl_Fim")
    per_aa = crit_itens("pnl_IniAA", "pnl_FimAA")
    pos_pipe = crit_itens(receita=False, grupo="Pipeline")
    pos_cart = crit_itens(receita=False, grupo="Carteira")
    emb = ('tbl_Embarques[Data_Embarque],">="&pnl_Ini,tbl_Embarques[Data_Embarque],"<="&pnl_Fim,'
           "tbl_Embarques[Calc_Regiao],pnl_cRegiao,tbl_Embarques[Calc_AM],pnl_cAM")
    rec = "tbl_Embarques[Calc_Regiao],pnl_cRegiao,tbl_Embarques[Calc_AM],pnl_cAM"
    ped = "tbl_Pedidos[Calc_Regiao],pnl_cRegiao,tbl_Pedidos[Calc_AM],pnl_cAM"
    ped_per = f'tbl_Pedidos[Data_Pedido],">="&pnl_Ini,tbl_Pedidos[Data_Pedido],"<="&pnl_Fim,{ped}'
    ano_ini, ano_fim = "DATE(YEAR(prm_DataCorte),1,1)", "DATE(YEAR(prm_DataCorte),12,31)"
    ganhos = '{"Confirmado","Em Produção","Embarcado","Liquidado","Cancelado"}'

    K = [
        ("k_Receita", "Receita exportada no período", soma_itens(per), FMT_VALOR,
         "Itens de pedidos Embarcado/Liquidado com embarque lançado, pela data de embarque, entre pnl_Ini e pnl_Fim."),
        ("k_ReceitaAA", "Receita no mesmo período do ano anterior", soma_itens(per_aa), FMT_VALOR,
         "Mesma regra, de 1º/jan a pnl_Fim do ano anterior."),
        ("k_VarAA", "Variação vs ano anterior", 'IFERROR(k_Receita/k_ReceitaAA-1,"")', FMT_VAR, "k_Receita ÷ k_ReceitaAA − 1."),
        ("k_Meta", "Meta do período (pro-rata)", f'IF(pnl_MetaValida,{meta_pro_rata("pnl_Ini", "pnl_Fim")},"")', FMT_VALOR,
         "Metas mensais por AM; o mês da data final entra proporcional aos dias. Em branco com filtro de região ou família (a meta é por AM)."),
        ("k_Ating", "Atingimento da meta", 'IFERROR(k_Receita/k_Meta,"")', FMT_PCT, "k_Receita ÷ k_Meta."),
        ("k_Gap", "Gap para a meta", 'IFERROR(k_Receita-k_Meta,"")', FMT_VALOR, "k_Receita − k_Meta."),
        ("k_Volume_t", "Volume embarcado (t)", f"SUMIFS({IT}[Calc_Peso_kg],{per})/1000", "#,##0.0", "Peso líquido dos itens da receita."),
        ("k_PrecoKg", "Preço médio por kg", 'IFERROR(k_Receita/(k_Volume_t*1000),"")', "#,##0.00", "k_Receita ÷ kg."),
        ("k_Margem", "Margem bruta estimada", f'IFERROR(1-SUMIFS({IT}[Calc_Custo_USD],{per})/SUMIFS({IT}[Calc_Valor_USD],{per}),"")', FMT_PCT,
         "1 − custo padrão ÷ receita (em USD)."),
        ("k_Pipeline", "Pipeline aberto (posição)", soma_itens(pos_pipe), FMT_VALOR, "Oportunidade + Proposta, sem filtro de período."),
        ("k_PipelinePond", "Pipeline ponderado (posição)", soma_itens(pos_pipe, "Calc_Ponderado_USD", "Calc_Ponderado_BRL"), FMT_VALOR,
         "Valor × probabilidade do status."),
        ("k_Carteira", "Carteira a embarcar (posição)", soma_itens(pos_cart), FMT_VALOR, "Confirmado + Em Produção, sem filtro de período."),
        ("k_PedAtraso", "Pedidos da carteira com embarque atrasado", f'COUNTIFS(tbl_Pedidos[Calc_Grupo],"Carteira",tbl_Pedidos[Data_Prevista_Embarque],"<"&prm_DataCorte,{ped})', "0",
         "Previsão de embarque anterior à data de corte (família não se aplica)."),
        ("k_Forecast", "Forecast do ano da data de corte", "("
         + soma_itens(crit_itens(ano_ini, "prm_DataCorte")) + ")+(" + soma_itens(crit_itens(ano_ini, ano_fim, receita=False, grupo="Carteira"))
         + ")+(" + soma_itens(crit_itens(ano_ini, ano_fim, receita=False, grupo="Pipeline"), "Calc_Ponderado_USD", "Calc_Ponderado_BRL") + ")", FMT_VALOR,
         "Receita do ano até a data de corte + carteira prevista no ano + pipeline ponderado com fechamento no ano."),
        ("k_MetaAno", "Meta do ano da data de corte", f'IF(pnl_MetaValida,{meta(ano_ini, "DATE(YEAR(prm_DataCorte)+1,1,1)")},"")', FMT_VALOR, "Soma das 12 metas mensais."),
        ("k_ForecastMeta", "Forecast ÷ meta do ano", 'IFERROR(k_Forecast/k_MetaAno,"")', FMT_PCT, "k_Forecast ÷ k_MetaAno."),
        ("k_Ganhos", "Pedidos ganhos no período", f"SUMPRODUCT(COUNTIFS(tbl_Pedidos[Status],{ganhos},{ped_per}))", "0",
         "Pedidos de Confirmado em diante (inclui cancelados depois de confirmados), pela data do pedido."),
        ("k_Perdidos", "Pedidos perdidos no período", f'COUNTIFS(tbl_Pedidos[Status],"Perdido",{ped_per})', "0", "Status Perdido, pela data do pedido."),
        ("k_Conversao", "Taxa de conversão", 'IFERROR(k_Ganhos/(k_Ganhos+k_Perdidos),"")', FMT_PCT, "Ganhos ÷ (ganhos + perdidos)."),
        ("k_Embarques", "Embarques no período", f"COUNTIFS({emb})", "0", "Embarques (invoices) com data no período."),
        ("k_EmbPrazo", "Embarques no prazo", f"COUNTIFS({emb},tbl_Embarques[Calc_No_Prazo],1)", "0",
         "Embarque até prm_ToleranciaOTD dias após a 1ª data prometida."),
        ("k_OTD", "OTD (on-time delivery)", 'IFERROR(k_EmbPrazo/k_Embarques,"")', FMT_PCT, "k_EmbPrazo ÷ k_Embarques."),
        ("k_LeadTime", "Lead time médio (dias)", f'IFERROR(AVERAGEIFS(tbl_Embarques[Calc_Lead_Time],{emb}),"")', "0", "Pedido → embarque."),
        ("k_AReceber", "Contas a receber (posição)", moeda(f"SUMIFS(tbl_Embarques[Calc_Saldo_USD],{rec})", f"SUMIFS(tbl_Embarques[Calc_Saldo_BRL],{rec})"), FMT_VALOR,
         "Saldo em aberto das invoices na data de corte (família não se aplica)."),
        ("k_Vencido", "Vencido (posição)", moeda(f'SUMIFS(tbl_Embarques[Calc_Saldo_USD],{rec},tbl_Embarques[Calc_Dias_Vencido],">0")',
                                                f'SUMIFS(tbl_Embarques[Calc_Saldo_BRL],{rec},tbl_Embarques[Calc_Dias_Vencido],">0")'), FMT_VALOR,
         "Saldo com vencimento anterior à data de corte."),
        ("k_PctVencido", "% vencido", 'IFERROR(k_Vencido/k_AReceber,"")', FMT_PCT, "k_Vencido ÷ k_AReceber."),
        ("k_ClientesAtivos", "Clientes com receita no período", 'COUNTIF(tbl_Clientes[Calc_Receita_Painel],">0")', "0",
         "Contas com receita no período e nos filtros (coluna Calc_Receita_Painel)."),
    ]
    r = 5
    celula(ws, f"E{r}", "Indicadores", F_H2)
    r += 1
    for j, t in enumerate(["Nome", "Valor", "Regra de cálculo"]):
        celula(ws, f"{'EFG'[j]}{r}", t, F_HDR, fill=FILL_HDR)
    for k, rot, formula, fmt, regra in K:
        r += 1
        celula(ws, f"E{r}", k, F_BOLD, borda=BORDA_BAIXO)
        celula(ws, f"F{r}", "=" + formula, F_TXT, fmt, borda=BORDA_BAIXO)
        celula(ws, f"G{r}", f"{rot}. {regra}", F_SUB, borda=BORDA_BAIXO)
        nome(wb, k, f"AUX_PAINEL!$F${r}")


# ---------------------------------------------------------------- PAINEL (executivo)
def _painel(wb, ws):
    preparar_aba(ws, AZUL)
    celula(ws, "B2", "Painel executivo · Export Intelligence", F_TIT)
    celula(ws, "B3", "Receita exportada, metas, pipeline, logística e recebíveis — recalculado a cada lançamento nas tabelas.", F_SUB)
    celula(ws, "O2", "Dados até", F_ROT, alinhar=Alignment(horizontal="right"))
    ws.merge_cells("P2:Q2")
    celula(ws, "P2", "=prm_DataCorte", F_BOLD, FMT_DATA, alinhar=Alignment(horizontal="right"))

    # filtros --------------------------------------------------------------------------------
    filtros = [  # (rótulo, col_ini, col_fim, nome, padrão, lista)
        ("Ano", "B", "C", "pnl_Ano", "=YEAR(prm_DataCorte)", "lst_pnlAno"),
        ("Até o mês", "D", "E", "pnl_Mes", "=MONTH(prm_DataCorte)", "lst_pnlMes"),
        ("Região", "F", "G", "pnl_Regiao", "Todas", "lst_pnlRegiao"),
        ("Account Manager", "H", "J", "pnl_AM", "Todos", "lst_pnlAM"),
        ("Família de produto", "K", "L", "pnl_Familia", "Todas", "lst_pnlFamilia"),
        ("Moeda", "M", "N", "pnl_Moeda", "USD", "lst_pnlMoeda"),
    ]
    for rot, a, b, nm, padrao, lst in filtros:
        celula(ws, f"{a}5", rot, F_ROT)
        ws.merge_cells(f"{a}6:{b}6")
        celula(ws, f"{a}6", padrao, F_FILTRO, fill=FILL_FILTRO, borda=BORDA, alinhar=Alignment(horizontal="left", vertical="center"))
        for col in range(ord(a), ord(b) + 1):
            ws[f"{chr(col)}6"].fill = FILL_FILTRO
            ws[f"{chr(col)}6"].border = BORDA
        nome(wb, nm, f"PAINEL!${a}$6")
        dv = DataValidation(type="list", formula1=f"={lst}", allow_blank=False, showErrorMessage=True)
        dv.error, dv.errorTitle = "Escolha um valor da lista.", rot
        dv.add(f"{a}6")
        ws.add_data_validation(dv)
    ws.row_dimensions[6].height = 22
    ws.merge_cells("O6:Q6")
    celula(ws, "O6", "◀ altere os campos amarelos", F_SUB, alinhar=Alignment(vertical="center"))
    celula(ws, "B7", '="Período: "&TEXT(pnl_Ini,"dd/mm")&" a "&TEXT(pnl_Fim,"dd/mm")&" · comparação com o mesmo período de "&(pnl_Ano-1)', F_SUB)
    # TEXT com "dd/mm" funciona em qualquer idioma (dia e mês têm o mesmo código)

    for n, ref in {
        "pnl_Ini": "DATE(pnl_Ano,1,1)",
        "pnl_Fim": "MIN(DATE(pnl_Ano,pnl_Mes+1,0),prm_DataCorte)",
        "pnl_IniAA": "DATE(pnl_Ano-1,1,1)",
        "pnl_FimAA": "EDATE(pnl_Fim,-12)",
        "pnl_cRegiao": 'IF(pnl_Regiao="Todas","<>(todas)",pnl_Regiao)',
        "pnl_cAM": 'IF(pnl_AM="Todos","<>(todos)",pnl_AM)',
        "pnl_cFamilia": 'IF(pnl_Familia="Todas","<>(todas)",pnl_Familia)',
        "pnl_MetaValida": 'AND(pnl_Regiao="Todas",pnl_Familia="Todas")',
        "pnl_Simbolo": 'IF(pnl_Moeda="BRL","R$","US$")',
    }.items():
        nome(wb, n, ref)

    # cartões --------------------------------------------------------------------------------
    L = 9
    cartao(ws, 2, L, '="Receita exportada ("&pnl_Simbolo&")"', "=k_Receita", FMT_MI, "Ano anterior", "=k_ReceitaAA", FMT_MI)
    cartao(ws, 4, L, "Variação vs ano anterior", "=k_VarAA", FMT_VAR, "Volume (t)", "=k_Volume_t", "#,##0")
    cartao(ws, 6, L, "Atingimento da meta", '=IF(k_Ating="","—",k_Ating)', FMT_PCT, "Meta", '=IF(k_Meta="","n/a",k_Meta)', FMT_MI)
    cartao(ws, 8, L, "Margem bruta estimada", "=k_Margem", FMT_PCT, "Preço/kg", "=k_PrecoKg", "#,##0.00")
    cartao(ws, 10, L, "Pipeline ponderado (hoje)", "=k_PipelinePond", FMT_MI, "Pipeline bruto", "=k_Pipeline", FMT_MI)
    cartao(ws, 12, L, "Carteira a embarcar (hoje)", "=k_Carteira", FMT_MI, "Atrasados", "=k_PedAtraso", "0")
    cartao(ws, 14, L, "OTD no período", "=k_OTD", FMT_PCT, "Embarques", "=k_Embarques", "0")
    cartao(ws, 16, L, "Contas a receber vencidas", "=k_Vencido", FMT_MI, "% do saldo", "=k_PctVencido", FMT_PCT)
    ws.row_dimensions[L].height = 26
    ws.row_dimensions[L + 1].height = 34
    ws.conditional_formatting.add("F10", CellIsRule(operator="greaterThanOrEqual", formula=["1"], font=Font(color="008A17", bold=True, size=20)))
    ws.conditional_formatting.add("F10", FormulaRule(formula=["AND(ISNUMBER(F10),F10<0.9)"], font=Font(color="C62828", bold=True, size=20)))
    ws.conditional_formatting.add("D10", CellIsRule(operator="lessThan", formula=["0"], font=Font(color="C62828", bold=True, size=20)))

    # receita mensal -------------------------------------------------------------------------
    T = 14
    titulo_secao(ws, f"B{T}", "Receita mensal", "Mês da data de corte: parcial nos três valores.")
    h = T + 2
    cabecalho(ws, h, 2, ["Mês", '="Receita "&pnl_Ano', '="Receita "&(pnl_Ano-1)', "Meta", "Atingimento", "Var. vs ano ant."])
    for i in range(12):
        r = h + 1 + i
        m = i + 1
        ini, fim = f"DATE(pnl_Ano,{m},1)", f"MIN(DATE(pnl_Ano,{m + 1},0),prm_DataCorte)"
        ini_aa = f"DATE(pnl_Ano-1,{m},1)"
        fim_aa = f"IF(DATE(pnl_Ano,{m + 1},0)>prm_DataCorte,EDATE(prm_DataCorte,-12),DATE(pnl_Ano-1,{m + 1},0))"
        atual = f"=IF(OR({m}>pnl_Mes,{ini}>prm_DataCorte),NA(),{soma_itens(crit_itens(ini, fim))})"
        anterior = "=" + soma_itens(crit_itens(ini_aa, fim_aa))
        mt = f"=IF(OR(NOT(pnl_MetaValida),{ini}>prm_DataCorte),NA(),{meta_pro_rata(ini, fim)})"
        linha_tabela(ws, r, 2, [MESES[i], atual, anterior, mt, f'=IFERROR(C{r}/E{r},"")', f'=IFERROR(C{r}/D{r}-1,"")'],
                     [None, FMT_VALOR, FMT_VALOR, FMT_VALOR, FMT_PCT, FMT_VAR])
    rt = h + 13
    linha_tabela(ws, rt, 2, ["Acumulado*", "=k_Receita", "=k_ReceitaAA", "=k_Meta", "=k_Ating", "=k_VarAA"],
                 [None, FMT_VALOR, FMT_VALOR, FMT_VALOR, FMT_PCT, FMT_VAR], total=True)
    celula(ws, f"B{rt + 1}", "* até o mês escolhido; ano anterior no mesmo período; meta proporcional aos dias.", F_SUB)
    ocultar_na(ws, f"C{h + 1}:E{h + 12}")

    bar = BarChart()
    bar.type, bar.grouping, bar.overlap, bar.gapWidth = "col", "clustered", -10, 60
    bar.add_data(Reference(ws, min_col=3, max_col=4, min_row=h, max_row=h + 12), titles_from_data=True)
    bar.set_categories(Reference(ws, min_col=2, min_row=h + 1, max_row=h + 12))
    cor_serie(bar.series[0], S1)
    cor_serie(bar.series[1], "A8CBF2")
    linha_meta = LineChart()
    linha_meta.add_data(Reference(ws, min_col=5, min_row=h, max_row=h + 12), titles_from_data=True)
    cor_serie(linha_meta.series[0], S2, linha=True)
    linha_meta.series[0].marker.symbol = "circle"
    linha_meta.series[0].marker.size = 6
    linha_meta.series[0].marker.graphicalProperties.solidFill = S2
    linha_meta.series[0].marker.graphicalProperties.line.solidFill = S2
    bar.y_axis.number_format = '#,##0,," mi"'
    bar += linha_meta
    estilo_grafico(bar, "Receita mensal × ano anterior × meta", 8.2, 19.5)
    ws.add_chart(bar, f"I{T}")

    # account managers -----------------------------------------------------------------------
    A = rt + 4
    titulo_secao(ws, f"B{A}", "Desempenho por Account Manager",
                 "Período e filtros de região/família aplicados; lista todos os AMs (o filtro de AM não se aplica aqui).")
    h = A + 2
    cabecalho(ws, h, 2, ["Account Manager", "", "Receita", "Meta", "Atingimento", "Situação", "Gap", "Pipeline pond.", "Carteira"])
    ws.merge_cells(start_row=h, start_column=2, end_row=h, end_column=3)
    n_am = 8
    for i in range(n_am):
        r = h + 1 + i
        nm = f"$B{r}"
        crit = crit_itens("pnl_Ini", "pnl_Fim", am=nm)
        vals = [
            f'=IFERROR(INDEX(tbl_Equipe[Nome],{i + 1}),"")', None,
            f'=IF({nm}="","",{soma_itens(crit)})',
            f'=IF(OR({nm}="",NOT(pnl_MetaValida)),"",{meta_pro_rata("pnl_Ini", "pnl_Fim", nm)})',
            f'=IFERROR(D{r}/E{r},"")',
            f'=IF(F{r}="","",IF(F{r}>=1,"✔ acima",IF(F{r}>=0.9,"▲ próximo","✖ abaixo")))',
            f'=IFERROR(D{r}-E{r},"")',
            f'=IF({nm}="","",{soma_itens(crit_itens(receita=False, grupo="Pipeline", am=nm), "Calc_Ponderado_USD", "Calc_Ponderado_BRL")})',
            f'=IF({nm}="","",{soma_itens(crit_itens(receita=False, grupo="Carteira", am=nm))})',
        ]
        linha_tabela(ws, r, 2, vals, [None, None, FMT_VALOR, FMT_VALOR, FMT_PCT, None, FMT_VALOR, FMT_VALOR, FMT_VALOR])
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
    rng_sit = f"G{h + 1}:G{h + n_am}"
    ws.conditional_formatting.add(rng_sit, FormulaRule(formula=[f'LEFT(G{h + 1},1)="✔"'], fill=FILL_OK))
    ws.conditional_formatting.add(rng_sit, FormulaRule(formula=[f'LEFT(G{h + 1},1)="▲"'], fill=FILL_ALERTA))
    ws.conditional_formatting.add(rng_sit, FormulaRule(formula=[f'LEFT(G{h + 1},1)="✖"'], fill=FILL_ERRO))
    ws.conditional_formatting.add(f"D{h + 1}:D{h + n_am}", DataBarRule(start_type="num", start_value=0, end_type="max", color=S1, showValue=True))

    ch = BarChart()
    ch.type, ch.gapWidth = "bar", 50
    ch.add_data(Reference(ws, min_col=6, min_row=h, max_row=h + n_am), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=2, min_row=h + 1, max_row=h + n_am))
    cor_serie(ch.series[0], S1)
    ch.y_axis.number_format = "0%"
    ch.y_axis.scaling.min = 0
    ch.x_axis.scaling.orientation = "maxMin"
    ch.dataLabels = DataLabelList()
    ch.dataLabels.showVal = True
    for k in ("showSerName", "showCatName", "showLegendKey", "showPercent"):
        setattr(ch.dataLabels, k, False)
    ch.dataLabels.numFmt = "0%"
    estilo_grafico(ch, "Atingimento da meta por AM", 7.6, 12.5)
    ch.legend = None
    ws.add_chart(ch, f"K{A}")

    # família e região -----------------------------------------------------------------------
    F = h + n_am + 3
    titulo_secao(ws, f"B{F}", "Receita por família de produto", "Ignora o filtro de família.")
    titulo_secao(ws, f"J{F}", "Receita por região", "Ignora o filtro de região.")
    hf = F + 2
    cabecalho(ws, hf, 2, ["Família", "", "Receita", "% do total", "Volume (t)", "Margem"])
    ws.merge_cells(start_row=hf, start_column=2, end_row=hf, end_column=3)
    cabecalho(ws, hf, 10, ["Região", "", "Receita", "% do total", "Clientes c/ receita"])
    ws.merge_cells(start_row=hf, start_column=10, end_row=hf, end_column=11)
    n_lin = 7
    for i in range(n_lin):
        r = hf + 1 + i
        fam = f"$B{r}"
        crit_f = crit_itens("pnl_Ini", "pnl_Fim", familia=fam)
        linha_tabela(ws, r, 2, [
            f'=IFERROR(INDEX(tbl_Familias[Familia],{i + 1}),"")', None,
            f'=IF({fam}="","",{soma_itens(crit_f)})',
            f'=IF({fam}="","",IFERROR(D{r}/SUM($D${hf + 1}:$D${hf + n_lin}),0))',
            f'=IF({fam}="","",SUMIFS({IT}[Calc_Peso_kg],{crit_f})/1000)',
            f'=IF({fam}="","",IFERROR(1-SUMIFS({IT}[Calc_Custo_USD],{crit_f})/SUMIFS({IT}[Calc_Valor_USD],{crit_f}),""))',
        ], [None, None, FMT_VALOR, FMT_PCT, "#,##0.0", FMT_PCT])
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
        reg = f"$J{r}"
        crit_r = crit_itens("pnl_Ini", "pnl_Fim", regiao=reg)
        linha_tabela(ws, r, 10, [
            f'=IFERROR(INDEX(tbl_Regioes[Regiao],{i + 1}),"")', None,
            f'=IF({reg}="","",{soma_itens(crit_r)})',
            f'=IF({reg}="","",IFERROR(L{r}/SUM($L${hf + 1}:$L${hf + n_lin}),0))',
            f'=IF({reg}="","",COUNTIFS(tbl_Clientes[Calc_Regiao],{reg},tbl_Clientes[Calc_Receita_Painel],">0"))',
        ], [None, None, FMT_VALOR, FMT_PCT, "0"])
        ws.merge_cells(start_row=r, start_column=10, end_row=r, end_column=11)
    ws.conditional_formatting.add(f"E{hf + 1}:E{hf + n_lin}", DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color=S1, showValue=True))
    ws.conditional_formatting.add(f"M{hf + 1}:M{hf + n_lin}", DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color=S1, showValue=True))

    # top 10 clientes ------------------------------------------------------------------------
    C = hf + n_lin + 3
    titulo_secao(ws, f"B{C}", "Top 10 clientes no período", "Todos os filtros aplicados. Situação comercial: dias desde o último embarque.")
    hc = C + 2
    cabecalho(ws, hc, 2, ["#", "Cliente", "", "País", "Account Manager", "", "Receita", "% da receita", "Situação"])
    ws.merge_cells(start_row=hc, start_column=3, end_row=hc, end_column=4)
    ws.merge_cells(start_row=hc, start_column=6, end_row=hc, end_column=7)
    for i in range(10):
        r = hc + 1 + i
        lin = f"MATCH(LARGE(tbl_Clientes[Calc_Ordem_Painel],{i + 1}),tbl_Clientes[Calc_Ordem_Painel],0)"
        ok = f"LARGE(tbl_Clientes[Calc_Ordem_Painel],{i + 1})>0"
        pega = lambda col: f'=IFERROR(IF({ok},INDEX(tbl_Clientes[{col}],{lin}),""),"")'  # noqa: E731
        linha_tabela(ws, r, 2, [
            f'=IF(C{r}="","",{i + 1})', pega("Nome_Fantasia"), None, pega("Calc_Pais"), pega("Calc_AM"), None,
            pega("Calc_Receita_Painel"), f'=IFERROR(H{r}/k_Receita,"")', pega("Calc_Situacao"),
        ], ["0", None, None, None, None, None, FMT_VALOR, FMT_PCT, None])
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
        ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=7)
        ws.cell(row=r, column=2).alignment = Alignment(horizontal="center")
    ws.conditional_formatting.add(f"I{hc + 1}:I{hc + 10}", DataBarRule(start_type="num", start_value=0, end_type="max", color=S1, showValue=True))
    ws.conditional_formatting.add(f"J{hc + 1}:J{hc + 10}", FormulaRule(formula=[f'J{hc + 1}="Em risco"'], fill=FILL_ALERTA))
    ws.conditional_formatting.add(f"J{hc + 1}:J{hc + 10}", FormulaRule(formula=[f'OR(J{hc + 1}="Inativo",J{hc + 1}="Bloqueado")'], fill=FILL_ERRO))
    celula(ws, f"B{hc + 12}", "Valores na moeda escolhida, convertidos pela taxa média do mês (aba CAMBIO). Regras de cada indicador: aba AUX_PAINEL.", F_SUB)
    ws.freeze_panes = "A8"


# ---------------------------------------------------------------- OPERACAO
def _operacao(wb, ws):
    preparar_aba(ws, AZUL)
    celula(ws, "B2", "Operação · pipeline, logística e recebíveis", F_TIT)
    celula(ws, "B3", '="Filtros definidos no PAINEL: "&pnl_Ano&" até o mês "&pnl_Mes&" · região "&pnl_Regiao&" · AM "&pnl_AM&" · família "&pnl_Familia&" · moeda "&pnl_Moeda', F_SUB)
    celula(ws, "B4", "Posições (pipeline, carteira, recebíveis) são da data de corte e não dependem do período.", F_SUB)
    celula(ws, "O2", "Dados até", F_ROT, alinhar=Alignment(horizontal="right"))
    ws.merge_cells("P2:Q2")
    celula(ws, "P2", "=prm_DataCorte", F_BOLD, FMT_DATA, alinhar=Alignment(horizontal="right"))

    L = 6
    cartao(ws, 2, L, "Pipeline aberto", "=k_Pipeline", FMT_MI, "Ponderado", "=k_PipelinePond", FMT_MI)
    cartao(ws, 4, L, "Carteira a embarcar", "=k_Carteira", FMT_MI, "Atrasados", "=k_PedAtraso", "0")
    cartao(ws, 6, L, "Taxa de conversão", "=k_Conversao", FMT_PCT, "Ganhos/perd.", '=k_Ganhos&" / "&k_Perdidos', None)
    cartao(ws, 8, L, "Forecast do ano", "=k_Forecast", FMT_MI, "vs meta ano", '=IF(k_ForecastMeta="","n/a",k_ForecastMeta)', FMT_PCT)
    cartao(ws, 10, L, "OTD no período", "=k_OTD", FMT_PCT, "Lead time (d)", "=k_LeadTime", "0")
    cartao(ws, 12, L, "Contas a receber", "=k_AReceber", FMT_MI, "Vencido", "=k_Vencido", FMT_MI)
    cartao(ws, 14, L, "% vencido", "=k_PctVencido", FMT_PCT, "Clientes", "=k_ClientesAtivos", "0")
    cartao(ws, 16, L, "Margem bruta estimada", "=k_Margem", FMT_PCT, "Volume (t)", "=k_Volume_t", "#,##0")
    ws.row_dimensions[L].height = 26
    ws.row_dimensions[L + 1].height = 34
    ped = "tbl_Pedidos[Calc_Regiao],pnl_cRegiao,tbl_Pedidos[Calc_AM],pnl_cAM"

    # funil -------------------------------------------------------------------------------------
    T = 11
    titulo_secao(ws, f"B{T}", "Pedidos em aberto por estágio", "Posição na data de corte · região e AM aplicados (família não se aplica ao pedido).")
    h = T + 2
    cabecalho(ws, h, 2, ["Estágio", "", "Pedidos", "Valor", "Prob.", "Ponderado"])
    ws.merge_cells(start_row=h, start_column=2, end_row=h, end_column=3)
    for i, st in enumerate(STATUS_ABERTOS):
        r = h + 1 + i
        linha_tabela(ws, r, 2, [
            st, None, f'=COUNTIFS(tbl_Pedidos[Status],"="&$B{r},{ped})',
            "=" + moeda(f'SUMIFS(tbl_Pedidos[Calc_Valor_USD],tbl_Pedidos[Status],"="&$B{r},{ped})',
                        f'SUMIFS(tbl_Pedidos[Calc_Valor_BRL],tbl_Pedidos[Status],"="&$B{r},{ped})'),
            f'=IFERROR(INDEX(tbl_Status[Probabilidade],MATCH($B{r},tbl_Status[Status],0)),0)', f"=E{r}*F{r}",
        ], [None, None, "0", FMT_VALOR, "0%", FMT_VALOR])
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
    rt = h + len(STATUS_ABERTOS) + 1
    linha_tabela(ws, rt, 2, ["Total", None, f"=SUM(D{h + 1}:D{rt - 1})", f"=SUM(E{h + 1}:E{rt - 1})", None, f"=SUM(G{h + 1}:G{rt - 1})"],
                 [None, None, "0", FMT_VALOR, None, FMT_VALOR], total=True)
    ch = BarChart()
    ch.type, ch.gapWidth = "col", 60
    ch.add_data(Reference(ws, min_col=5, min_row=h, max_row=rt - 1), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=2, min_row=h + 1, max_row=rt - 1))
    cor_serie(ch.series[0], S1)
    ch.y_axis.number_format = '#,##0.0,," mi"'
    estilo_grafico(ch, "Valor em aberto por estágio", 6.2, 11.5)
    ch.legend = None
    ws.add_chart(ch, f"I{T}")

    # carteira por mês previsto -----------------------------------------------------------------
    CT = rt + 4
    titulo_secao(ws, f"B{CT}", "Carteira por mês previsto de embarque", "Confirmado + Em Produção · todos os filtros aplicados.")
    h = CT + 2
    cabecalho(ws, h, 2, ["Mês previsto", "", "Valor", "% da carteira"])
    ws.merge_cells(start_row=h, start_column=2, end_row=h, end_column=3)
    mes0 = "DATE(YEAR(prm_DataCorte),MONTH(prm_DataCorte),1)"
    linhas = [("Atrasada", None, "prm_DataCorte-1")]
    for k in range(6):
        ini = f"MAX(prm_DataCorte,EDATE({mes0},{k}))"
        fim = f"EDATE({mes0},{k + 1})-1"
        linhas.append((f'=TEXT(EDATE({mes0},{k}),"mm")&"/"&YEAR(EDATE({mes0},{k}))', ini, fim))
    linhas.append(("Depois", f"EDATE({mes0},6)", None))
    for i, (rot, ini, fim) in enumerate(linhas):
        r = h + 1 + i
        linha_tabela(ws, r, 2, [rot, None, "=" + soma_itens(crit_itens(ini, fim, receita=False, grupo="Carteira")),
                                f'=IFERROR(D{r}/k_Carteira,"")'], [None, None, FMT_VALOR, FMT_PCT])
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
    ws.conditional_formatting.add(f"D{h + 1}", CellIsRule(operator="greaterThan", formula=["0"], fill=FILL_ERRO))
    ws.conditional_formatting.add(f"E{h + 1}:E{h + len(linhas)}", DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color=S1, showValue=True))

    # clientes por situação (à direita) ---------------------------------------------------------
    titulo_secao(ws, f"I{CT}", "Clientes por situação comercial", "Região e AM da conta aplicados.")
    cabecalho(ws, h, 9, ["Situação", "", "Clientes", "% das contas"])
    ws.merge_cells(start_row=h, start_column=9, end_row=h, end_column=10)
    cli = "tbl_Clientes[Calc_Regiao],pnl_cRegiao,tbl_Clientes[Calc_AM],pnl_cAM"
    for i, s in enumerate(SITUACOES):
        r = h + 1 + i
        linha_tabela(ws, r, 9, [s, None, f'=COUNTIFS(tbl_Clientes[Calc_Situacao],"="&$I{r},{cli})',
                                f'=IFERROR(K{r}/SUM($K${h + 1}:$K${h + len(SITUACOES)}),"")'], [None, None, "0", FMT_PCT])
        ws.merge_cells(start_row=r, start_column=9, end_row=r, end_column=10)
    ws.conditional_formatting.add(f"I{h + 3}:L{h + 3}", FormulaRule(formula=[f"$K${h + 3}>0"], fill=FILL_ALERTA))
    ws.conditional_formatting.add(f"I{h + 4}:L{h + 4}", FormulaRule(formula=[f"$K${h + 4}>0"], fill=FILL_ERRO))

    # logística ---------------------------------------------------------------------------------
    LG = h + len(linhas) + 3
    titulo_secao(ws, f"B{LG}", "Logística: pontualidade dos embarques", '="Meses de "&pnl_Ano&" · OTD = embarque até a 1ª data prometida (+ tolerância de "&prm_ToleranciaOTD&" dia(s))"')
    h = LG + 2
    cabecalho(ws, h, 2, ["Mês", "Embarques", "No prazo", "OTD", "Atraso médio (dias)", "Lead time (dias)"])
    for i in range(12):
        r = h + 1 + i
        m = i + 1
        e = (f'tbl_Embarques[Data_Embarque],">="&DATE(pnl_Ano,{m},1),tbl_Embarques[Data_Embarque],"<="&DATE(pnl_Ano,{m + 1},0),'
             "tbl_Embarques[Calc_Regiao],pnl_cRegiao,tbl_Embarques[Calc_AM],pnl_cAM")
        linha_tabela(ws, r, 2, [
            MESES[i], f"=COUNTIFS({e})", f"=COUNTIFS({e},tbl_Embarques[Calc_No_Prazo],1)",
            f"=IF(C{r}=0,NA(),D{r}/C{r})", f'=IFERROR(AVERAGEIFS(tbl_Embarques[Calc_Atraso_Dias],{e}),"")',
            f'=IFERROR(AVERAGEIFS(tbl_Embarques[Calc_Lead_Time],{e}),"")',
        ], [None, "0", "0", FMT_PCT, "0.0", "0"])
    ocultar_na(ws, f"E{h + 1}:E{h + 12}")
    ws.conditional_formatting.add(f"E{h + 1}:E{h + 12}", FormulaRule(formula=[f"AND(ISNUMBER(E{h + 1}),E{h + 1}<0.85)"], fill=FILL_ERRO))
    ch = LineChart()
    ch.add_data(Reference(ws, min_col=5, min_row=h, max_row=h + 12), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=2, min_row=h + 1, max_row=h + 12))
    cor_serie(ch.series[0], S1, linha=True)
    ch.series[0].marker.symbol = "circle"
    ch.series[0].marker.size = 6
    ch.series[0].marker.graphicalProperties.solidFill = S1
    ch.series[0].marker.graphicalProperties.line.solidFill = S1
    ch.y_axis.number_format = "0%"
    ch.y_axis.scaling.min = 0
    ch.y_axis.scaling.max = 1
    estilo_grafico(ch, "OTD mensal", 6.6, 11.5)
    ch.legend = None
    ws.add_chart(ch, f"I{LG}")

    # recebíveis --------------------------------------------------------------------------------
    RC = h + 16
    titulo_secao(ws, f"B{RC}", "Contas a receber por faixa de atraso (aging)", "Posição na data de corte · região e AM aplicados.")
    h = RC + 2
    cabecalho(ws, h, 2, ["Faixa", "", "Invoices", "Saldo", "% do saldo"])
    ws.merge_cells(start_row=h, start_column=2, end_row=h, end_column=3)
    rec = "tbl_Embarques[Calc_Regiao],pnl_cRegiao,tbl_Embarques[Calc_AM],pnl_cAM"
    for i, fx in enumerate(FAIXAS_AGING):
        r = h + 1 + i
        c = f'tbl_Embarques[Calc_Faixa_Aging],"="&$B{r},{rec}'
        linha_tabela(ws, r, 2, [fx, None, f"=COUNTIFS({c})",
                                "=" + moeda(f"SUMIFS(tbl_Embarques[Calc_Saldo_USD],{c})", f"SUMIFS(tbl_Embarques[Calc_Saldo_BRL],{c})"),
                                f'=IFERROR(E{r}/k_AReceber,"")'], [None, None, "0", FMT_VALOR, FMT_PCT])
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
    rt = h + len(FAIXAS_AGING) + 1
    linha_tabela(ws, rt, 2, ["Total em aberto", None, f"=SUM(D{h + 1}:D{rt - 1})", f"=SUM(E{h + 1}:E{rt - 1})", f'=IFERROR(E{rt}/k_AReceber,"")'],
                 [None, None, "0", FMT_VALOR, FMT_PCT], total=True)
    ch = BarChart()
    ch.type, ch.gapWidth = "col", 60
    ch.add_data(Reference(ws, min_col=5, min_row=h, max_row=rt - 1), titles_from_data=True)
    ch.set_categories(Reference(ws, min_col=2, min_row=h + 1, max_row=rt - 1))
    cor_serie(ch.series[0], S1)
    ch.y_axis.number_format = '#,##0,"k"'
    estilo_grafico(ch, "Saldo por faixa de atraso", 6.2, 11.5)
    ch.legend = None
    ws.add_chart(ch, f"I{RC}")
    celula(ws, f"B{rt + 2}", "Detalhe por invoice: aba EMBARQUES, colunas Calc_Saldo, Calc_Vencimento e Calc_Faixa_Aging (use o filtro da tabela).", F_SUB)
    ws.freeze_panes = "A5"
