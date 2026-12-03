"""
Contrato de dados — Export Intelligence Account Sales.

Fonte única da estrutura de cada entidade: aba, nome da tabela Excel,
colunas, tipo, obrigatoriedade, validação, descrição e colunas calculadas
(Calc_*), que são o tratamento dos dados feito por fórmula dentro da planilha.

Daqui saem:
  * os cabeçalhos, formatos, validações e fórmulas Calc_* da planilha (build_workbook.py);
  * a conferência do contrato ao ler a planilha real (fonte_planilha.py / validar_planilha.py);
  * o dicionário de dados (docs/02-dicionario-de-dados.md);
  * o esquema tipado da camada opcional Power Query (powerquery/01_Contrato.pq).

Regra de ouro: qualquer mudança de layout começa AQUI, nunca direto na planilha.
O mesmo contrato vale para as views do ERP (schema ei, prefixo vw_).
"""
from collections import OrderedDict

# tipo lógico -> (tipo M, formato Excel)
TIPOS = {
    "texto": ("type text", "@"),
    "inteiro": ("Int64.Type", "0"),
    "decimal": ("type number", "#,##0.00"),
    "moeda": ("Currency.Type", "#,##0.00"),
    "taxa": ("type number", "0.0000"),
    "percentual": ("Percentage.Type", "0.0%"),
    "data": ("type date", "dd/mm/yyyy"),
    "datahora": ("type datetime", "dd/mm/yyyy hh:mm"),
    "geral": ("type any", "General"),
    "data0": ("type date", "dd/mm/yyyy;;"),          # data calculada: 0 aparece vazio
    "flag": ("Int64.Type", "0"),                     # 1/0
}


def C(nome, tipo, obrig=False, desc="", lista=None, largura=None, valida=None, chave=False):
    """Define uma coluna do contrato.

    lista  : nome definido (lst_*) usado como validação de lista
    valida : regra extra -> 'unico', 'positivo', 'naoneg', 'pct', 'data', 'prev>=pedido', 'ano', 'mes'
    chave  : True = chave primária (validação de unicidade)
    """
    return OrderedDict(nome=nome, tipo=tipo, obrig=obrig, desc=desc, lista=lista,
                       largura=largura, valida=valida, chave=chave)


# Camadas (cor da guia na planilha)
OPERACIONAL, CADASTRO, APOIO, GOVERNANCA = "operacional", "cadastro", "apoio", "governanca"

ENTIDADES = OrderedDict()


def E(entidade, aba, camada, descricao, colunas, calc=None, dono="Comex"):
    ENTIDADES[entidade] = OrderedDict(
        entidade=entidade, aba=aba, tabela=f"tbl_{entidade}", view_erp=f"vw_{entidade}",
        camada=camada, descricao=descricao, colunas=colunas, calc=calc or [], dono=dono)


# ---------------------------------------------------------------- helpers de fórmula
# Colunas Calc_* = camada de TRATAMENTO dentro do Excel. Ficam à direita de cada tabela,
# com cabeçalho cinza, e são recalculadas automaticamente (inclusive no Excel para a Web).
# Funções novas (MAXIFS/MINIFS) levam o prefixo _xlfn. exigido pelo formato .xlsx.
def _r(tabela, coluna):
    """Referência à coluna na mesma linha: tbl_X[[#This Row],[Coluna]]."""
    return f"tbl_{tabela}[[#This Row],[{coluna}]]"


def taxa_brl(moeda, data):
    """BRL por 1 unidade da moeda no mês da data, repetindo a última taxa conhecida (forward fill)."""
    return (f'IF({moeda}="BRL",1,IFERROR(AVERAGEIFS(tbl_Cambio[Taxa_BRL],tbl_Cambio[Moeda],{moeda},'
            f'tbl_Cambio[Mes_Referencia],_xlfn.MAXIFS(tbl_Cambio[Mes_Referencia],tbl_Cambio[Moeda],{moeda},'
            f'tbl_Cambio[Mes_Referencia],"<="&{data})),0))')


def do_pedido(tabela, coluna, padrao='""'):
    """Traz uma coluna de tbl_Pedidos pela linha localizada em Calc_Lin_Pedido."""
    lin = _r(tabela, "Calc_Lin_Pedido")
    return f"IF({lin}=0,{padrao},INDEX(tbl_Pedidos[{coluna}],{lin}))"


def busca(chave, tab_busca, col_chave, col_retorno, padrao):
    return f'IFERROR(INDEX({tab_busca}[{col_retorno}],MATCH({chave},{tab_busca}[{col_chave}],0)),{padrao})'


P = lambda c: _r("Pedidos", c)  # noqa: E731
I = lambda c: _r("PedidoItens", c)  # noqa: E731
EB = lambda c: _r("Embarques", c)  # noqa: E731
CL = lambda c: _r("Clientes", c)  # noqa: E731
MT = lambda c: _r("Metas", c)  # noqa: E731

# Critérios dos painéis (nomes definidos na aba PAINEL): período + filtros de região/AM/família
PAINEL_ITENS = ('tbl_PedidoItens[Calc_Receita],1,tbl_PedidoItens[Calc_Data_Referencia],">="&pnl_Ini,'
                'tbl_PedidoItens[Calc_Data_Referencia],"<="&pnl_Fim,tbl_PedidoItens[Calc_Regiao],pnl_cRegiao,'
                'tbl_PedidoItens[Calc_AM],pnl_cAM,tbl_PedidoItens[Calc_Familia],pnl_cFamilia')

# ---------------------------------------------------------------- operacional
E("Pedidos", "PEDIDOS", OPERACIONAL,
  "Cabeçalho do pedido de exportação — do pipeline (oportunidade/proposta) à liquidação.",
  [
      C("ID_Pedido", "texto", True, "Identificador único do pedido (PEDaa#####).", chave=True, largura=13),
      C("Num_PO_Cliente", "texto", False, "Número do pedido de compra (PO) do importador.", largura=13),
      C("Data_Pedido", "data", True, "Data de confirmação do pedido. No pipeline, data prevista de fechamento.", valida="data", largura=12),
      C("ID_Cliente", "texto", True, "Importador (CAD_CLIENTES).", lista="lst_Clientes", largura=11),
      C("ID_AM", "texto", True, "Account Manager responsável (CAD_EQUIPE).", lista="lst_AM", largura=8),
      C("Status", "texto", True, "Estágio do pedido (LISTAS › tbl_Status).", lista="lst_Status", largura=13),
      C("Incoterm", "texto", True, "Incoterm 2020 negociado.", lista="lst_Incoterm", largura=9),
      C("Moeda", "texto", True, "Moeda da negociação.", lista="lst_Moeda", largura=7),
      C("Cond_Pagto", "texto", True, "Condição de pagamento.", lista="lst_CondPagto", largura=10),
      C("Modal", "texto", True, "Modal de transporte.", lista="lst_Modal", largura=11),
      C("Porto_Origem", "texto", False, "Porto/fronteira de saída.", largura=12),
      C("Porto_Destino", "texto", False, "Porto/cidade de destino.", largura=13),
      C("Data_Prevista_Embarque", "data", True, "Data de embarque prometida (atual).", valida="prev>=pedido", largura=13),
      C("Data_Prevista_Original", "data", False, "Primeira data prometida (base do OTD). Não alterar após confirmação.", valida="data", largura=13),
      C("Motivo_Perda", "texto", False, "Obrigatório para status Perdido/Cancelado.", lista="lst_MotivoPerda", largura=16),
      C("Observacoes", "texto", False, "Livre.", largura=24),
      C("Criado_Por", "texto", True, "Usuário que criou o registro (preenchido pela macro de auditoria).", largura=14),
      C("Criado_Em", "datahora", True, "Data/hora de criação.", largura=16),
      C("Alterado_Por", "texto", False, "Último usuário a alterar.", largura=14),
      C("Alterado_Em", "datahora", False, "Data/hora da última alteração.", largura=16),
      C("Versao", "inteiro", False, "Contador de alterações do registro.", largura=7),
  ],
  calc=[
      ("Calc_Cliente", "texto", busca(P("ID_Cliente"), "tbl_Clientes", "ID_Cliente", "Nome_Fantasia", '"⚠ cliente inválido"'), 20),
      ("Calc_AM", "texto", busca(P("ID_AM"), "tbl_Equipe", "ID_AM", "Nome", '"(sem AM)"'), 18),
      ("Calc_Regiao", "texto", busca(busca(P("ID_Cliente"), "tbl_Clientes", "ID_Cliente", "ISO_Pais", '""'), "tbl_Paises", "ISO_Pais", "Regiao", '"(não informada)"'), 20),
      ("Calc_Grupo", "texto", busca(P("Status"), "tbl_Status", "Status", "Grupo", '""'), 11),
      ("Calc_Probabilidade", "percentual", busca(P("Status"), "tbl_Status", "Status", "Probabilidade", "0"), 11),
      ("Calc_Data_Embarque", "data0", f'IF(COUNTIF(tbl_Embarques[ID_Pedido],{P("ID_Pedido")})=0,0,_xlfn.MINIFS(tbl_Embarques[Data_Embarque],tbl_Embarques[ID_Pedido],{P("ID_Pedido")}))', 13),
      ("Calc_Data_Referencia", "data0", f'IF(AND({P("Calc_Grupo")}="Realizado",{P("Calc_Data_Embarque")}>0),{P("Calc_Data_Embarque")},IF({P("Calc_Grupo")}="Carteira",{P("Data_Prevista_Embarque")},{P("Data_Pedido")}))', 13),
      ("Calc_Taxa_BRL", "taxa", taxa_brl(P("Moeda"), P("Calc_Data_Referencia")), 10),
      ("Calc_Fator_USD", "taxa", f'IFERROR({P("Calc_Taxa_BRL")}/{taxa_brl(chr(34) + "USD" + chr(34), P("Calc_Data_Referencia"))},0)', 10),
      ("Calc_Valor_Total", "moeda", f'SUMIFS(tbl_PedidoItens[Calc_Valor_Liquido],tbl_PedidoItens[ID_Pedido],{P("ID_Pedido")})', 14),
      ("Calc_Valor_USD", "moeda", f'{P("Calc_Valor_Total")}*{P("Calc_Fator_USD")}', 14),
      ("Calc_Valor_BRL", "moeda", f'{P("Calc_Valor_Total")}*{P("Calc_Taxa_BRL")}', 14),
      ("Calc_Dias_Atraso", "inteiro", f'IF({P("Calc_Grupo")}="Carteira",MAX(0,prm_DataCorte-{P("Data_Prevista_Embarque")}),0)', 10),
  ])

E("PedidoItens", "PEDIDO_ITENS", OPERACIONAL,
  "Itens (linhas) do pedido: produto, quantidade e preço na moeda do pedido.",
  [
      C("ID_Pedido", "texto", True, "Pedido ao qual o item pertence.", lista="lst_Pedidos", largura=13),
      C("Item", "inteiro", True, "Sequencial do item dentro do pedido (1, 2, 3…).", valida="positivo", largura=6),
      C("SKU", "texto", True, "Produto (CAD_PRODUTOS).", lista="lst_SKU", largura=10),
      C("Quantidade", "decimal", True, "Quantidade na unidade comercial do produto.", valida="positivo", largura=11),
      C("Preco_Unitario", "moeda", True, "Preço por unidade comercial, na moeda do pedido.", valida="positivo", largura=12),
      C("Desconto_Pct", "percentual", False, "Desconto comercial concedido (0% a 30%).", valida="pct", largura=10),
      C("Lote_Producao", "texto", False, "Lote de produção alocado.", largura=13),
  ],
  calc=[
      ("Calc_Produto", "texto", busca(I("SKU"), "tbl_Produtos", "SKU", "Descricao", '"⚠ SKU inválido"'), 36),
      ("Calc_Familia", "texto", busca(I("SKU"), "tbl_Produtos", "SKU", "Familia", '"(SKU inválido)"'), 11),
      ("Calc_Valor_Liquido", "moeda", f'{I("Quantidade")}*{I("Preco_Unitario")}*(1-N({I("Desconto_Pct")}))', 14),
      ("Calc_Peso_kg", "decimal", f'IFERROR({I("Quantidade")}*INDEX(tbl_Produtos[Kg_por_Unidade],MATCH({I("SKU")},tbl_Produtos[SKU],0)),0)', 12),
      ("Calc_Custo_USD", "moeda", f'IFERROR({I("Quantidade")}*INDEX(tbl_Produtos[Custo_Padrao_USD],MATCH({I("SKU")},tbl_Produtos[SKU],0)),0)', 12),
      ("Calc_Lin_Pedido", "inteiro", f'IFERROR(MATCH({I("ID_Pedido")},tbl_Pedidos[ID_Pedido],0),0)', 9),
      ("Calc_ID_Cliente", "texto", do_pedido("PedidoItens", "ID_Cliente"), 10),
      ("Calc_AM", "texto", do_pedido("PedidoItens", "Calc_AM"), 18),
      ("Calc_Regiao", "texto", do_pedido("PedidoItens", "Calc_Regiao"), 20),
      ("Calc_Grupo", "texto", do_pedido("PedidoItens", "Calc_Grupo"), 11),
      ("Calc_Receita", "flag", f'IF(AND({I("Calc_Grupo")}="Realizado",N({do_pedido("PedidoItens", "Calc_Data_Embarque", "0")})>0),1,0)', 9),
      ("Calc_Data_Referencia", "data0", do_pedido("PedidoItens", "Calc_Data_Referencia", "0"), 13),
      ("Calc_Valor_USD", "moeda", f'{I("Calc_Valor_Liquido")}*{do_pedido("PedidoItens", "Calc_Fator_USD", "0")}', 13),
      ("Calc_Valor_BRL", "moeda", f'{I("Calc_Valor_Liquido")}*{do_pedido("PedidoItens", "Calc_Taxa_BRL", "0")}', 13),
      ("Calc_Ponderado_USD", "moeda", f'{I("Calc_Valor_USD")}*{do_pedido("PedidoItens", "Calc_Probabilidade", "0")}', 13),
      ("Calc_Ponderado_BRL", "moeda", f'{I("Calc_Valor_BRL")}*{do_pedido("PedidoItens", "Calc_Probabilidade", "0")}', 13),
  ])

E("Embarques", "EMBARQUES", OPERACIONAL,
  "Embarque físico e documentos (invoice, BL/AWB, DU-E). Gera a receita exportada na data de embarque.",
  [
      C("ID_Embarque", "texto", True, "Identificador do embarque (EMB#####).", chave=True, largura=10),
      C("ID_Pedido", "texto", True, "Pedido embarcado.", lista="lst_Pedidos", largura=13),
      C("Num_Invoice", "texto", True, "Commercial invoice (chave para o contas a receber).", valida="unico", largura=16),
      C("Data_Embarque", "data", True, "Data do BL/AWB (reconhecimento da receita).", valida="data", largura=12),
      C("Data_Chegada_Prevista", "data", False, "ETA no destino.", valida="data", largura=13),
      C("Data_Chegada", "data", False, "Chegada efetiva (ATA).", valida="data", largura=12),
      C("Modal", "texto", True, "Modal efetivo.", lista="lst_Modal", largura=11),
      C("Porto_Origem", "texto", False, "Porto/fronteira de saída.", largura=12),
      C("Porto_Destino", "texto", False, "Porto de destino.", largura=13),
      C("Num_BL", "texto", False, "Bill of Lading / AWB / CRT.", largura=15),
      C("Num_Container", "texto", False, "Container(es).", largura=13),
      C("Num_DUE", "texto", False, "Declaração Única de Exportação.", largura=16),
      C("Valor_Mercadoria", "moeda", True, "Valor da mercadoria na invoice.", valida="naoneg", largura=14),
      C("Valor_Frete", "moeda", False, "Frete internacional (CFR/CIF/DAP).", valida="naoneg", largura=11),
      C("Valor_Seguro", "moeda", False, "Seguro internacional (CIF/DAP).", valida="naoneg", largura=11),
      C("Moeda", "texto", True, "Moeda da invoice.", lista="lst_Moeda", largura=7),
      C("Peso_Liquido_kg", "decimal", False, "Peso líquido embarcado.", valida="naoneg", largura=13),
  ],
  calc=[
      ("Calc_Lin_Pedido", "inteiro", f'IFERROR(MATCH({EB("ID_Pedido")},tbl_Pedidos[ID_Pedido],0),0)', 9),
      ("Calc_ID_Cliente", "texto", do_pedido("Embarques", "ID_Cliente"), 10),
      ("Calc_Cliente", "texto", do_pedido("Embarques", "Calc_Cliente"), 18),
      ("Calc_AM", "texto", do_pedido("Embarques", "Calc_AM"), 18),
      ("Calc_Regiao", "texto", do_pedido("Embarques", "Calc_Regiao"), 20),
      ("Calc_Data_Prometida", "data0", f'IF(N({do_pedido("Embarques", "Data_Prevista_Original", "0")})>0,{do_pedido("Embarques", "Data_Prevista_Original", "0")},N({do_pedido("Embarques", "Data_Prevista_Embarque", "0")}))', 13),
      ("Calc_Atraso_Dias", "inteiro", f'IF({EB("Calc_Data_Prometida")}=0,"",{EB("Data_Embarque")}-{EB("Calc_Data_Prometida")})', 9),
      ("Calc_No_Prazo", "flag", f'IF({EB("Calc_Data_Prometida")}=0,0,IF({EB("Data_Embarque")}-{EB("Calc_Data_Prometida")}<=prm_ToleranciaOTD,1,0))', 9),
      ("Calc_Lead_Time", "inteiro", f'IF({EB("Calc_Lin_Pedido")}=0,"",{EB("Data_Embarque")}-INDEX(tbl_Pedidos[Data_Pedido],{EB("Calc_Lin_Pedido")}))', 9),
      ("Calc_Valor_Invoice", "moeda", f'{EB("Valor_Mercadoria")}+N({EB("Valor_Frete")})+N({EB("Valor_Seguro")})', 14),
      ("Calc_Taxa_BRL", "taxa", taxa_brl(EB("Moeda"), EB("Data_Embarque")), 10),
      ("Calc_Fator_USD", "taxa", f'IFERROR({EB("Calc_Taxa_BRL")}/{taxa_brl(chr(34) + "USD" + chr(34), EB("Data_Embarque"))},0)', 10),
      ("Calc_Invoice_USD", "moeda", f'{EB("Calc_Valor_Invoice")}*{EB("Calc_Fator_USD")}', 14),
      ("Calc_Invoice_BRL", "moeda", f'{EB("Calc_Valor_Invoice")}*{EB("Calc_Taxa_BRL")}', 14),
      ("Calc_Recebido", "moeda", f'SUMIFS(tbl_Recebimentos[Valor_Recebido],tbl_Recebimentos[Num_Invoice],{EB("Num_Invoice")})', 13),
      ("Calc_Vencimento", "data0", f'IF(COUNTIF(tbl_Recebimentos[Num_Invoice],{EB("Num_Invoice")})>0,_xlfn.MINIFS(tbl_Recebimentos[Data_Vencimento],tbl_Recebimentos[Num_Invoice],{EB("Num_Invoice")}),IF({do_pedido("Embarques", "Cond_Pagto")}="ANT",N({do_pedido("Embarques", "Data_Pedido", "0")})+10,{EB("Data_Embarque")}+{busca(do_pedido("Embarques", "Cond_Pagto"), "tbl_CondPagto", "Cond_Pagto", "Dias", "0")}))', 13),
      ("Calc_Saldo", "moeda", f'MAX(0,ROUND({EB("Calc_Valor_Invoice")}-{EB("Calc_Recebido")},2))', 13),
      ("Calc_Saldo_USD", "moeda", f'{EB("Calc_Saldo")}*{EB("Calc_Fator_USD")}', 13),
      ("Calc_Saldo_BRL", "moeda", f'{EB("Calc_Saldo")}*{EB("Calc_Taxa_BRL")}', 13),
      ("Calc_Dias_Vencido", "inteiro", f'IF(AND({EB("Calc_Saldo")}>0.01,prm_DataCorte>{EB("Calc_Vencimento")}),prm_DataCorte-{EB("Calc_Vencimento")},0)', 9),
      ("Calc_Faixa_Aging", "texto", f'IF({EB("Calc_Saldo")}<=0.01,"Liquidada",IF({EB("Calc_Dias_Vencido")}=0,"A vencer",IF({EB("Calc_Dias_Vencido")}<=30,"1–30 dias",IF({EB("Calc_Dias_Vencido")}<=60,"31–60 dias",IF({EB("Calc_Dias_Vencido")}<=90,"61–90 dias","> 90 dias")))))', 11),
  ])

E("Recebimentos", "RECEBIMENTOS", OPERACIONAL,
  "Liquidação das invoices (contrato de câmbio). Invoice sem recebimento = título em aberto.",
  [
      C("ID_Recebimento", "texto", True, "Identificador (REC#####).", chave=True, largura=11),
      C("Num_Invoice", "texto", True, "Invoice liquidada.", lista="lst_Invoices", largura=16),
      C("Data_Vencimento", "data", True, "Vencimento contratual.", valida="data", largura=12),
      C("Data_Recebimento", "data", True, "Data do crédito/liquidação.", valida="data", largura=12),
      C("Valor_Recebido", "moeda", True, "Valor recebido na moeda da invoice.", valida="positivo", largura=13),
      C("Moeda", "texto", True, "Moeda recebida.", lista="lst_Moeda", largura=7),
      C("Taxa_Cambio_Contrato", "taxa", False, "Taxa do contrato de câmbio (BRL por unidade).", valida="positivo", largura=11),
      C("Num_Contrato_Cambio", "texto", False, "Número do contrato de câmbio.", largura=15),
      C("Banco", "texto", False, "Banco liquidante.", largura=14),
  ])

# ---------------------------------------------------------------- cadastros
E("Clientes", "CAD_CLIENTES", CADASTRO,
  "Cadastro de importadores (contas). Uma linha por conta.",
  [
      C("ID_Cliente", "texto", True, "Código da conta (CLI####).", chave=True, largura=10),
      C("Razao_Social", "texto", True, "Razão social do importador.", largura=30),
      C("Nome_Fantasia", "texto", True, "Nome curto usado nos relatórios.", largura=20),
      C("ISO_Pais", "texto", True, "País (código ISO-2).", lista="lst_Paises", largura=8),
      C("Cidade", "texto", False, "Cidade.", largura=13),
      C("Segmento", "texto", True, "Segmento do importador.", lista="lst_Segmento", largura=20),
      C("Canal", "texto", True, "Canal de venda.", lista="lst_Canal", largura=12),
      C("Classe_ABC", "texto", True, "Curva ABC de relevância (A, B, C).", lista="lst_ABC", largura=8),
      C("ID_AM", "texto", True, "Account Manager dono da conta.", lista="lst_AM", largura=8),
      C("Moeda_Padrao", "texto", True, "Moeda padrão de negociação.", lista="lst_Moeda", largura=8),
      C("Incoterm_Padrao", "texto", True, "Incoterm padrão.", lista="lst_Incoterm", largura=9),
      C("Cond_Pagto_Padrao", "texto", True, "Condição de pagamento padrão.", lista="lst_CondPagto", largura=10),
      C("Limite_Credito_USD", "moeda", False, "Limite de crédito aprovado (USD).", valida="naoneg", largura=14),
      C("Data_Inicio_Relacionamento", "data", False, "Primeiro negócio com a conta.", valida="data", largura=13),
      C("Status_Cadastro", "texto", True, "Ativo / Inativo / Bloqueado.", lista="lst_StatusCadastro", largura=10),
  ],
  calc=[
      ("Calc_Pais", "texto", busca(CL("ISO_Pais"), "tbl_Paises", "ISO_Pais", "Pais", '"⚠ país inválido"'), 16),
      ("Calc_Regiao", "texto", busca(CL("ISO_Pais"), "tbl_Paises", "ISO_Pais", "Regiao", '"(não informada)"'), 20),
      ("Calc_AM", "texto", busca(CL("ID_AM"), "tbl_Equipe", "ID_AM", "Nome", '"(sem AM)"'), 18),
      ("Calc_Primeiro_Embarque", "data0", f'_xlfn.MINIFS(tbl_Embarques[Data_Embarque],tbl_Embarques[Calc_ID_Cliente],{CL("ID_Cliente")})', 13),
      ("Calc_Ultimo_Embarque", "data0", f'_xlfn.MAXIFS(tbl_Embarques[Data_Embarque],tbl_Embarques[Calc_ID_Cliente],{CL("ID_Cliente")})', 13),
      ("Calc_Situacao", "texto", f'IF({CL("Status_Cadastro")}="Bloqueado","Bloqueado",IF({CL("Calc_Ultimo_Embarque")}=0,"Sem compras",IF({CL("Calc_Primeiro_Embarque")}>=prm_DataCorte-365,"Novo (12m)",IF(prm_DataCorte-{CL("Calc_Ultimo_Embarque")}<=120,"Ativo",IF(prm_DataCorte-{CL("Calc_Ultimo_Embarque")}<=365,"Em risco","Inativo")))))', 12),
      ("Calc_Receita_Painel", "moeda", f'IF(pnl_Moeda="BRL",SUMIFS(tbl_PedidoItens[Calc_Valor_BRL],tbl_PedidoItens[Calc_ID_Cliente],{CL("ID_Cliente")},{PAINEL_ITENS}),SUMIFS(tbl_PedidoItens[Calc_Valor_USD],tbl_PedidoItens[Calc_ID_Cliente],{CL("ID_Cliente")},{PAINEL_ITENS}))', 14),
      ("Calc_Ordem_Painel", "decimal", f'IF({CL("Calc_Receita_Painel")}>0,{CL("Calc_Receita_Painel")}+ROW()/1000000,0)', 10),
  ])

E("Produtos", "CAD_PRODUTOS", CADASTRO,
  "Cadastro de produtos exportáveis com NCM, unidade comercial e custo padrão.",
  [
      C("SKU", "texto", True, "Código do produto.", chave=True, largura=10),
      C("Descricao", "texto", True, "Descrição comercial.", largura=50),
      C("Familia", "texto", True, "Família de produto (nível 1).", lista="lst_Familia", largura=11),
      C("Linha", "texto", True, "Linha de produto (nível 2).", largura=20),
      C("NCM", "texto", True, "Classificação fiscal (NCM/SH).", largura=11),
      C("Unidade", "texto", True, "Unidade comercial (SC, CX, TB, FD, FLX).", largura=8),
      C("Kg_por_Unidade", "decimal", True, "Peso líquido por unidade comercial (kg).", valida="positivo", largura=11),
      C("Preco_Lista_USD", "moeda", False, "Preço de lista por unidade (USD).", valida="naoneg", largura=12),
      C("Custo_Padrao_USD", "moeda", False, "Custo padrão por unidade (USD) — base da margem estimada.", valida="naoneg", largura=12),
  ])

E("Equipe", "CAD_EQUIPE", CADASTRO,
  "Account Managers. O e-mail é a chave da segurança em nível de linha (RLS) no Power BI.",
  [
      C("ID_AM", "texto", True, "Código do Account Manager.", chave=True, largura=8),
      C("Nome", "texto", True, "Nome completo.", largura=20),
      C("Email", "texto", True, "E-mail corporativo (login do Power BI).", largura=36),
      C("Regiao_Responsavel", "texto", True, "Região principal.", lista="lst_Regiao", largura=22),
      C("Cargo", "texto", False, "Cargo.", largura=20),
  ])

E("Metas", "METAS", CADASTRO,
  "Metas mensais de receita e volume por Account Manager.",
  [
      C("Ano", "inteiro", True, "Ano da meta.", valida="ano", largura=7),
      C("Mes", "inteiro", True, "Mês da meta (1–12).", valida="mes", largura=6),
      C("ID_AM", "texto", True, "Account Manager.", lista="lst_AM", largura=8),
      C("Meta_Receita_USD", "moeda", True, "Meta de receita exportada (USD).", valida="naoneg", largura=15),
      C("Meta_Volume_t", "decimal", False, "Meta de volume (toneladas).", valida="naoneg", largura=12),
  ],
  calc=[
      ("Calc_Data_Mes", "data0", f'IFERROR(DATE({MT("Ano")},{MT("Mes")},1),0)', 12),
      ("Calc_AM", "texto", busca(MT("ID_AM"), "tbl_Equipe", "ID_AM", "Nome", '"(sem AM)"'), 18),
      ("Calc_Meta_BRL", "moeda", f'{MT("Meta_Receita_USD")}*{taxa_brl(chr(34) + "USD" + chr(34), MT("Calc_Data_Mes"))}', 15),
  ])

E("Cambio", "CAMBIO", CADASTRO,
  "Taxas médias mensais (BRL por unidade da moeda). Base para conversão USD/BRL.",
  [
      C("Mes_Referencia", "data", True, "Primeiro dia do mês.", valida="data", largura=12),
      C("Moeda", "texto", True, "Moeda.", lista="lst_Moeda", largura=7),
      C("Taxa_BRL", "taxa", True, "BRL por 1 unidade da moeda.", valida="positivo", largura=10),
      C("Fonte", "texto", False, "Origem da taxa.", largura=28),
  ])

E("Paises", "CAD_PAISES", CADASTRO,
  "Países de destino com região comercial, bloco econômico e risco.",
  [
      C("ISO_Pais", "texto", True, "Código ISO-2.", chave=True, largura=8),
      C("Pais", "texto", True, "Nome do país (pt-BR).", largura=18),
      C("Regiao", "texto", True, "Região comercial.", lista="lst_Regiao", largura=22),
      C("Bloco_Economico", "texto", False, "Bloco/acordo comercial.", largura=18),
      C("Risco_Pais", "inteiro", False, "1 (baixo) a 5 (alto).", largura=9),
      C("Porto_Padrao", "texto", False, "Porto de destino mais usado.", largura=14),
  ])

# ---------------------------------------------------------------- apoio (listas)
E("Status", "LISTAS", APOIO, "Estágios do pedido, ordem do funil e probabilidade.", [
    C("Status", "texto", True, "Nome do estágio.", chave=True, largura=13),
    C("Ordem", "inteiro", True, "Ordem no funil.", largura=7),
    C("Probabilidade", "percentual", True, "Probabilidade de fechamento (pipeline ponderado).", largura=12),
    C("Grupo", "texto", True, "Pipeline / Carteira / Realizado / Perdido.", largura=10),
    C("Descricao", "texto", False, "Descrição.", largura=40),
])
E("Incoterms", "LISTAS", APOIO, "Incoterms 2020 e responsabilidade por frete e seguro.", [
    C("Incoterm", "texto", True, "Sigla.", chave=True, largura=9),
    C("Descricao", "texto", True, "Descrição.", largura=26),
    C("Frete_Por", "texto", True, "Quem paga o frete principal.", largura=11),
    C("Seguro_Por", "texto", True, "Quem paga o seguro.", largura=11),
])
E("Moedas", "LISTAS", APOIO, "Moedas aceitas.", [
    C("Moeda", "texto", True, "Código ISO 4217.", chave=True, largura=7),
    C("Descricao", "texto", True, "Nome.", largura=16),
])
E("Modais", "LISTAS", APOIO, "Modais de transporte.", [C("Modal", "texto", True, "Modal.", chave=True, largura=11)])
E("CondPagto", "LISTAS", APOIO, "Condições de pagamento.", [
    C("Cond_Pagto", "texto", True, "Código.", chave=True, largura=10),
    C("Descricao", "texto", True, "Descrição.", largura=26),
    C("Dias", "inteiro", True, "Prazo em dias a partir do BL.", largura=6),
    C("Instrumento", "texto", True, "Instrumento financeiro.", largura=20),
])
E("Familias", "LISTAS", APOIO, "Famílias de produto (nível 1 da hierarquia).", [
    C("Familia", "texto", True, "Família.", chave=True, largura=12),
    C("Descricao", "texto", False, "Descrição.", largura=30),
])
E("Canais", "LISTAS", APOIO, "Canais de venda.", [C("Canal", "texto", True, "Canal.", chave=True, largura=12)])
E("Segmentos", "LISTAS", APOIO, "Segmentos de cliente.", [C("Segmento", "texto", True, "Segmento.", chave=True, largura=22)])
E("Regioes", "LISTAS", APOIO, "Regiões comerciais.", [C("Regiao", "texto", True, "Região.", chave=True, largura=22)])
E("MotivosPerda", "LISTAS", APOIO, "Motivos de perda/cancelamento.", [C("Motivo_Perda", "texto", True, "Motivo.", chave=True, largura=22)])
E("StatusCadastro", "LISTAS", APOIO, "Situação cadastral.", [C("Status_Cadastro", "texto", True, "Situação.", chave=True, largura=12)])
E("ABC", "LISTAS", APOIO, "Curva ABC.", [C("Classe_ABC", "texto", True, "Classe.", chave=True, largura=8)])

E("Parametros", "PARAMETROS", APOIO,
  "Parâmetros globais lidos pelo Power Query (fonte de dados, data de corte, moeda).",
  [
      C("Parametro", "texto", True, "Nome do parâmetro (não alterar).", chave=True, largura=18),
      C("Valor", "geral", True, "Valor vigente.", largura=60),
      C("Descricao", "texto", False, "Para que serve.", largura=60),
  ])

# ---------------------------------------------------------------- governança
E("HistSnapshot", "HIST_SNAPSHOT", GOVERNANCA,
  "Fotografia periódica da carteira (append-only). Gerada pela macro/Office Script 'GerarSnapshot'.",
  [
      C("Data_Snapshot", "data", True, "Data da fotografia.", largura=12),
      C("ID_Pedido", "texto", True, "Pedido.", largura=13),
      C("ID_Cliente", "texto", True, "Cliente na data.", largura=10),
      C("ID_AM", "texto", True, "AM na data.", largura=8),
      C("Status", "texto", True, "Status na data.", largura=13),
      C("Data_Prevista_Embarque", "data", False, "Data prometida na data.", largura=13),
      C("Valor_Total", "moeda", False, "Valor do pedido na data (moeda do pedido).", largura=13),
      C("Moeda", "texto", False, "Moeda.", largura=7),
  ], dono="Sistema")

E("LogAuditoria", "LOG_AUDITORIA", GOVERNANCA,
  "Trilha de auditoria campo a campo (append-only). Gravada pela macro de auditoria; nunca editar manualmente.",
  [
      C("ID_Log", "texto", True, "Sequencial do evento.", largura=11),
      C("Data_Hora", "datahora", True, "Momento da alteração.", largura=16),
      C("Usuario", "texto", True, "Usuário do Windows/Microsoft 365.", largura=16),
      C("Tabela", "texto", True, "Tabela alterada.", largura=16),
      C("Chave_Registro", "texto", True, "Chave do registro alterado.", largura=15),
      C("Campo", "texto", True, "Coluna alterada.", largura=22),
      C("Valor_Anterior", "texto", False, "Valor antes.", largura=14),
      C("Valor_Novo", "texto", False, "Valor depois.", largura=14),
      C("Origem", "texto", True, "Excel (VBA) / Office Script / ERP / Snapshot.", largura=13),
  ], dono="Sistema")


def colunas(entidade):
    return [c["nome"] for c in ENTIDADES[entidade]["colunas"]]


# ---------------------------------------------------------------- descrição das colunas calculadas
CALC_DESC = {
    "Calc_Cliente": "Nome fantasia do cliente.",
    "Calc_AM": "Nome do Account Manager (filtro dos painéis).",
    "Calc_Regiao": "Região comercial do país do cliente (filtro dos painéis).",
    "Calc_Grupo": "Grupo do status: Pipeline, Carteira, Realizado ou Perdido.",
    "Calc_Probabilidade": "Probabilidade do status (pipeline ponderado).",
    "Calc_Data_Embarque": "Primeiro embarque lançado para o pedido (vazio = não embarcou).",
    "Calc_Data_Referencia": "Data que posiciona o valor no tempo: embarque (realizado), previsão (carteira) ou data do pedido (pipeline/perdas).",
    "Calc_Taxa_BRL": "BRL por unidade da moeda no mês da data de referência (última taxa conhecida se faltar o mês).",
    "Calc_Fator_USD": "Multiplicador para converter a moeda em USD no mês da data de referência.",
    "Calc_Valor_Total": "Soma dos itens do pedido na moeda do pedido.",
    "Calc_Valor_USD": "Valor convertido em USD.",
    "Calc_Valor_BRL": "Valor convertido em BRL.",
    "Calc_Dias_Atraso": "Dias de atraso da carteira em relação à previsão de embarque (na data de corte).",
    "Calc_Produto": "Descrição do produto.",
    "Calc_Familia": "Família do produto (filtro dos painéis).",
    "Calc_Valor_Liquido": "Quantidade × preço × (1 − desconto), na moeda do pedido.",
    "Calc_Peso_kg": "Peso líquido do item (quantidade × kg por unidade).",
    "Calc_Custo_USD": "Custo padrão do item em USD (base da margem estimada).",
    "Calc_Lin_Pedido": "Posição do pedido em tbl_Pedidos (0 = pedido inexistente). Técnica: evita repetir buscas.",
    "Calc_ID_Cliente": "Cliente do pedido.",
    "Calc_Receita": "1 = conta como receita exportada (pedido Embarcado/Liquidado com embarque lançado).",
    "Calc_Ponderado_USD": "Valor USD × probabilidade do status.",
    "Calc_Ponderado_BRL": "Valor BRL × probabilidade do status.",
    "Calc_Data_Prometida": "1ª data prometida ao cliente (base do OTD).",
    "Calc_Atraso_Dias": "Data de embarque − data prometida (negativo = antecipado).",
    "Calc_No_Prazo": "1 = embarcou até a data prometida + tolerância (PARAMETROS › ToleranciaOTD).",
    "Calc_Lead_Time": "Dias entre o pedido e o embarque.",
    "Calc_Valor_Invoice": "Mercadoria + frete + seguro, na moeda da invoice.",
    "Calc_Invoice_USD": "Valor da invoice em USD (taxa do mês do embarque).",
    "Calc_Invoice_BRL": "Valor da invoice em BRL (taxa do mês do embarque).",
    "Calc_Recebido": "Total recebido para a invoice (RECEBIMENTOS).",
    "Calc_Vencimento": "Vencimento informado no recebimento ou, se não houver, calculado pela condição de pagamento.",
    "Calc_Saldo": "Saldo em aberto da invoice, na moeda da invoice.",
    "Calc_Saldo_USD": "Saldo em aberto em USD.",
    "Calc_Saldo_BRL": "Saldo em aberto em BRL.",
    "Calc_Dias_Vencido": "Dias de atraso do saldo na data de corte (0 = a vencer ou liquidada).",
    "Calc_Faixa_Aging": "Faixa: Liquidada, A vencer, 1–30, 31–60, 61–90, > 90 dias.",
    "Calc_Pais": "Nome do país.",
    "Calc_Primeiro_Embarque": "Primeiro embarque da conta.",
    "Calc_Ultimo_Embarque": "Último embarque da conta.",
    "Calc_Situacao": "Bloqueado, Sem compras, Novo (12m), Ativo (≤ 120 dias), Em risco (≤ 365) ou Inativo.",
    "Calc_Receita_Painel": "Receita da conta no período e filtros escolhidos no PAINEL.",
    "Calc_Ordem_Painel": "Chave de ordenação do top 10 do PAINEL (técnica).",
    "Calc_Data_Mes": "Primeiro dia do mês da meta.",
    "Calc_Meta_BRL": "Meta convertida em BRL pela taxa do dólar do mês.",
}
