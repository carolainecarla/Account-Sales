"""
Contrato de dados — Export Intelligence Account Sales.

Fonte única da estrutura de cada entidade: aba, nome da tabela Excel,
colunas, tipo, obrigatoriedade, validação e descrição.

Daqui saem:
  * os cabeçalhos, formatos e validações da planilha (build_workbook.py);
  * o dicionário de dados (docs/02-dicionario-de-dados.md);
  * o esquema tipado usado pelo Power Query (powerquery/01_Contrato.pq).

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
      ("Calc_Cliente", "texto", 'IFERROR(INDEX(tbl_Clientes[Nome_Fantasia],MATCH(tbl_Pedidos[[#This Row],[ID_Cliente]],tbl_Clientes[ID_Cliente],0)),"⚠ cliente inválido")', 20),
      ("Calc_Valor_Total", "moeda", 'SUMIFS(tbl_PedidoItens[Calc_Valor_Liquido],tbl_PedidoItens[ID_Pedido],tbl_Pedidos[[#This Row],[ID_Pedido]])', 14),
      ("Calc_Dias_Atraso", "inteiro", 'IF(OR(tbl_Pedidos[[#This Row],[Status]]="Confirmado",tbl_Pedidos[[#This Row],[Status]]="Em Produção"),MAX(0,prm_DataCorte-tbl_Pedidos[[#This Row],[Data_Prevista_Embarque]]),0)', 10),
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
      ("Calc_Produto", "texto", 'IFERROR(INDEX(tbl_Produtos[Descricao],MATCH(tbl_PedidoItens[[#This Row],[SKU]],tbl_Produtos[SKU],0)),"⚠ SKU inválido")', 36),
      ("Calc_Valor_Liquido", "moeda", 'tbl_PedidoItens[[#This Row],[Quantidade]]*tbl_PedidoItens[[#This Row],[Preco_Unitario]]*(1-tbl_PedidoItens[[#This Row],[Desconto_Pct]])', 14),
      ("Calc_Peso_kg", "decimal", 'IFERROR(tbl_PedidoItens[[#This Row],[Quantidade]]*INDEX(tbl_Produtos[Kg_por_Unidade],MATCH(tbl_PedidoItens[[#This Row],[SKU]],tbl_Produtos[SKU],0)),0)', 12),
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
      ("Calc_Pais", "texto", 'IFERROR(INDEX(tbl_Paises[Pais],MATCH(tbl_Clientes[[#This Row],[ISO_Pais]],tbl_Paises[ISO_Pais],0)),"⚠ país inválido")', 16),
  ])

E("Produtos", "CAD_PRODUTOS", CADASTRO,
  "Cadastro de produtos exportáveis com NCM, unidade comercial e custo padrão.",
  [
      C("SKU", "texto", True, "Código do produto.", chave=True, largura=10),
      C("Descricao", "texto", True, "Descrição comercial.", largura=50),
      C("Familia", "texto", True, "Família de produto (nível 1).", largura=11),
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
