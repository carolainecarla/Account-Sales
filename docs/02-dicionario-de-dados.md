# 02 · Dicionário de dados

> Gerado por `scripts/build_docs.py` a partir de `scripts/modelo.py` — **não editar à mão**.
> O mesmo contrato vale para a tabela Excel `tbl_<Entidade>` e para a view do ERP `ei.vw_<Entidade>`.

Legenda: **PK** = chave primária · **Obr.** = obrigatória · `lst_*` = lista suspensa (nome definido na planilha) · **calculada** = coluna `Calc_*` (tratamento feito por fórmula na planilha; não digitar, não exportar para o ERP).

| Entidade | Aba | Camada | Dono | Descrição |
|---|---|---|---|---|
| [`tbl_Pedidos`](#tbl_pedidos) | PEDIDOS | Operacional | Comex | Cabeçalho do pedido de exportação — do pipeline (oportunidade/proposta) à liquidação. |
| [`tbl_PedidoItens`](#tbl_pedidoitens) | PEDIDO_ITENS | Operacional | Comex | Itens (linhas) do pedido: produto, quantidade e preço na moeda do pedido. |
| [`tbl_Embarques`](#tbl_embarques) | EMBARQUES | Operacional | Comex | Embarque físico e documentos (invoice, BL/AWB, DU-E). Gera a receita exportada na data de embarque. |
| [`tbl_Recebimentos`](#tbl_recebimentos) | RECEBIMENTOS | Operacional | Comex | Liquidação das invoices (contrato de câmbio). Invoice sem recebimento = título em aberto. |
| [`tbl_Clientes`](#tbl_clientes) | CAD_CLIENTES | Cadastro | Comex | Cadastro de importadores (contas). Uma linha por conta. |
| [`tbl_Produtos`](#tbl_produtos) | CAD_PRODUTOS | Cadastro | Comex | Cadastro de produtos exportáveis com NCM, unidade comercial e custo padrão. |
| [`tbl_Equipe`](#tbl_equipe) | CAD_EQUIPE | Cadastro | Comex | Account Managers. O e-mail é a chave da segurança em nível de linha (RLS) no Power BI. |
| [`tbl_Metas`](#tbl_metas) | METAS | Cadastro | Comex | Metas mensais de receita e volume por Account Manager. |
| [`tbl_Cambio`](#tbl_cambio) | CAMBIO | Cadastro | Comex | Taxas médias mensais (BRL por unidade da moeda). Base para conversão USD/BRL. |
| [`tbl_Paises`](#tbl_paises) | CAD_PAISES | Cadastro | Comex | Países de destino com região comercial, bloco econômico e risco. |
| [`tbl_Status`](#tbl_status) | LISTAS | Apoio (listas) | Comex | Estágios do pedido, ordem do funil e probabilidade. |
| [`tbl_Incoterms`](#tbl_incoterms) | LISTAS | Apoio (listas) | Comex | Incoterms 2020 e responsabilidade por frete e seguro. |
| [`tbl_Moedas`](#tbl_moedas) | LISTAS | Apoio (listas) | Comex | Moedas aceitas. |
| [`tbl_Modais`](#tbl_modais) | LISTAS | Apoio (listas) | Comex | Modais de transporte. |
| [`tbl_CondPagto`](#tbl_condpagto) | LISTAS | Apoio (listas) | Comex | Condições de pagamento. |
| [`tbl_Familias`](#tbl_familias) | LISTAS | Apoio (listas) | Comex | Famílias de produto (nível 1 da hierarquia). |
| [`tbl_Canais`](#tbl_canais) | LISTAS | Apoio (listas) | Comex | Canais de venda. |
| [`tbl_Segmentos`](#tbl_segmentos) | LISTAS | Apoio (listas) | Comex | Segmentos de cliente. |
| [`tbl_Regioes`](#tbl_regioes) | LISTAS | Apoio (listas) | Comex | Regiões comerciais. |
| [`tbl_MotivosPerda`](#tbl_motivosperda) | LISTAS | Apoio (listas) | Comex | Motivos de perda/cancelamento. |
| [`tbl_StatusCadastro`](#tbl_statuscadastro) | LISTAS | Apoio (listas) | Comex | Situação cadastral. |
| [`tbl_ABC`](#tbl_abc) | LISTAS | Apoio (listas) | Comex | Curva ABC. |
| [`tbl_Parametros`](#tbl_parametros) | PARAMETROS | Apoio (listas) | Comex | Parâmetros globais lidos pelo Power Query (fonte de dados, data de corte, moeda). |
| [`tbl_HistSnapshot`](#tbl_histsnapshot) | HIST_SNAPSHOT | Governança | Sistema | Fotografia periódica da carteira (append-only). Gerada pela macro/Office Script 'GerarSnapshot'. |
| [`tbl_LogAuditoria`](#tbl_logauditoria) | LOG_AUDITORIA | Governança | Sistema | Trilha de auditoria campo a campo (append-only). Gravada pela macro de auditoria; nunca editar manualmente. |

## tbl_Pedidos

Cabeçalho do pedido de exportação — do pipeline (oportunidade/proposta) à liquidação.  
Aba `PEDIDOS` · view ERP `ei.vw_Pedidos` · camada Operacional

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `ID_Pedido` | texto | ✔ | PK | Identificador único do pedido (PEDaa#####). |
| `Num_PO_Cliente` | texto |  |  | Número do pedido de compra (PO) do importador. |
| `Data_Pedido` | data | ✔ | data 2015–2035 | Data de confirmação do pedido. No pipeline, data prevista de fechamento. |
| `ID_Cliente` | texto | ✔ | `lst_Clientes` | Importador (CAD_CLIENTES). |
| `ID_AM` | texto | ✔ | `lst_AM` | Account Manager responsável (CAD_EQUIPE). |
| `Status` | texto | ✔ | `lst_Status` | Estágio do pedido (LISTAS › tbl_Status). |
| `Incoterm` | texto | ✔ | `lst_Incoterm` | Incoterm 2020 negociado. |
| `Moeda` | texto | ✔ | `lst_Moeda` | Moeda da negociação. |
| `Cond_Pagto` | texto | ✔ | `lst_CondPagto` | Condição de pagamento. |
| `Modal` | texto | ✔ | `lst_Modal` | Modal de transporte. |
| `Porto_Origem` | texto |  |  | Porto/fronteira de saída. |
| `Porto_Destino` | texto |  |  | Porto/cidade de destino. |
| `Data_Prevista_Embarque` | data | ✔ | ≥ Data_Pedido | Data de embarque prometida (atual). |
| `Data_Prevista_Original` | data |  | data 2015–2035 | Primeira data prometida (base do OTD). Não alterar após confirmação. |
| `Motivo_Perda` | texto |  | `lst_MotivoPerda` | Obrigatório para status Perdido/Cancelado. |
| `Observacoes` | texto |  |  | Livre. |
| `Criado_Por` | texto | ✔ |  | Usuário que criou o registro (preenchido pela macro de auditoria). |
| `Criado_Em` | datahora | ✔ |  | Data/hora de criação. |
| `Alterado_Por` | texto |  |  | Último usuário a alterar. |
| `Alterado_Em` | datahora |  |  | Data/hora da última alteração. |
| `Versao` | inteiro |  |  | Contador de alterações do registro. |
| `Calc_Cliente` | texto |  | calculada | Nome fantasia do cliente. |
| `Calc_AM` | texto |  | calculada | Nome do Account Manager (filtro dos painéis). |
| `Calc_Regiao` | texto |  | calculada | Região comercial do país do cliente (filtro dos painéis). |
| `Calc_Grupo` | texto |  | calculada | Grupo do status: Pipeline, Carteira, Realizado ou Perdido. |
| `Calc_Probabilidade` | percentual |  | calculada | Probabilidade do status (pipeline ponderado). |
| `Calc_Data_Embarque` | data0 |  | calculada | Primeiro embarque lançado para o pedido (vazio = não embarcou). |
| `Calc_Data_Referencia` | data0 |  | calculada | Data que posiciona o valor no tempo: embarque (realizado), previsão (carteira) ou data do pedido (pipeline/perdas). |
| `Calc_Taxa_BRL` | taxa |  | calculada | BRL por unidade da moeda no mês da data de referência (última taxa conhecida se faltar o mês). |
| `Calc_Fator_USD` | taxa |  | calculada | Multiplicador para converter a moeda em USD no mês da data de referência. |
| `Calc_Valor_Total` | moeda |  | calculada | Soma dos itens do pedido na moeda do pedido. |
| `Calc_Valor_USD` | moeda |  | calculada | Valor convertido em USD. |
| `Calc_Valor_BRL` | moeda |  | calculada | Valor convertido em BRL. |
| `Calc_Dias_Atraso` | inteiro |  | calculada | Dias de atraso da carteira em relação à previsão de embarque (na data de corte). |

## tbl_PedidoItens

Itens (linhas) do pedido: produto, quantidade e preço na moeda do pedido.  
Aba `PEDIDO_ITENS` · view ERP `ei.vw_PedidoItens` · camada Operacional

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `ID_Pedido` | texto | ✔ | `lst_Pedidos` | Pedido ao qual o item pertence. |
| `Item` | inteiro | ✔ | > 0 | Sequencial do item dentro do pedido (1, 2, 3…). |
| `SKU` | texto | ✔ | `lst_SKU` | Produto (CAD_PRODUTOS). |
| `Quantidade` | decimal | ✔ | > 0 | Quantidade na unidade comercial do produto. |
| `Preco_Unitario` | moeda | ✔ | > 0 | Preço por unidade comercial, na moeda do pedido. |
| `Desconto_Pct` | percentual |  | 0% a 30% | Desconto comercial concedido (0% a 30%). |
| `Lote_Producao` | texto |  |  | Lote de produção alocado. |
| `Calc_Produto` | texto |  | calculada | Descrição do produto. |
| `Calc_Familia` | texto |  | calculada | Família do produto (filtro dos painéis). |
| `Calc_Valor_Liquido` | moeda |  | calculada | Quantidade × preço × (1 − desconto), na moeda do pedido. |
| `Calc_Peso_kg` | decimal |  | calculada | Peso líquido do item (quantidade × kg por unidade). |
| `Calc_Custo_USD` | moeda |  | calculada | Custo padrão do item em USD (base da margem estimada). |
| `Calc_Lin_Pedido` | inteiro |  | calculada | Posição do pedido em tbl_Pedidos (0 = pedido inexistente). Técnica: evita repetir buscas. |
| `Calc_ID_Cliente` | texto |  | calculada | Cliente do pedido. |
| `Calc_AM` | texto |  | calculada | Nome do Account Manager (filtro dos painéis). |
| `Calc_Regiao` | texto |  | calculada | Região comercial do país do cliente (filtro dos painéis). |
| `Calc_Grupo` | texto |  | calculada | Grupo do status: Pipeline, Carteira, Realizado ou Perdido. |
| `Calc_Receita` | flag |  | calculada | 1 = conta como receita exportada (pedido Embarcado/Liquidado com embarque lançado). |
| `Calc_Data_Referencia` | data0 |  | calculada | Data que posiciona o valor no tempo: embarque (realizado), previsão (carteira) ou data do pedido (pipeline/perdas). |
| `Calc_Valor_USD` | moeda |  | calculada | Valor convertido em USD. |
| `Calc_Valor_BRL` | moeda |  | calculada | Valor convertido em BRL. |
| `Calc_Ponderado_USD` | moeda |  | calculada | Valor USD × probabilidade do status. |
| `Calc_Ponderado_BRL` | moeda |  | calculada | Valor BRL × probabilidade do status. |

## tbl_Embarques

Embarque físico e documentos (invoice, BL/AWB, DU-E). Gera a receita exportada na data de embarque.  
Aba `EMBARQUES` · view ERP `ei.vw_Embarques` · camada Operacional

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `ID_Embarque` | texto | ✔ | PK | Identificador do embarque (EMB#####). |
| `ID_Pedido` | texto | ✔ | `lst_Pedidos` | Pedido embarcado. |
| `Num_Invoice` | texto | ✔ | único | Commercial invoice (chave para o contas a receber). |
| `Data_Embarque` | data | ✔ | data 2015–2035 | Data do BL/AWB (reconhecimento da receita). |
| `Data_Chegada_Prevista` | data |  | data 2015–2035 | ETA no destino. |
| `Data_Chegada` | data |  | data 2015–2035 | Chegada efetiva (ATA). |
| `Modal` | texto | ✔ | `lst_Modal` | Modal efetivo. |
| `Porto_Origem` | texto |  |  | Porto/fronteira de saída. |
| `Porto_Destino` | texto |  |  | Porto de destino. |
| `Num_BL` | texto |  |  | Bill of Lading / AWB / CRT. |
| `Num_Container` | texto |  |  | Container(es). |
| `Num_DUE` | texto |  |  | Declaração Única de Exportação. |
| `Valor_Mercadoria` | moeda | ✔ | ≥ 0 | Valor da mercadoria na invoice. |
| `Valor_Frete` | moeda |  | ≥ 0 | Frete internacional (CFR/CIF/DAP). |
| `Valor_Seguro` | moeda |  | ≥ 0 | Seguro internacional (CIF/DAP). |
| `Moeda` | texto | ✔ | `lst_Moeda` | Moeda da invoice. |
| `Peso_Liquido_kg` | decimal |  | ≥ 0 | Peso líquido embarcado. |
| `Calc_Lin_Pedido` | inteiro |  | calculada | Posição do pedido em tbl_Pedidos (0 = pedido inexistente). Técnica: evita repetir buscas. |
| `Calc_ID_Cliente` | texto |  | calculada | Cliente do pedido. |
| `Calc_Cliente` | texto |  | calculada | Nome fantasia do cliente. |
| `Calc_AM` | texto |  | calculada | Nome do Account Manager (filtro dos painéis). |
| `Calc_Regiao` | texto |  | calculada | Região comercial do país do cliente (filtro dos painéis). |
| `Calc_Data_Prometida` | data0 |  | calculada | 1ª data prometida ao cliente (base do OTD). |
| `Calc_Atraso_Dias` | inteiro |  | calculada | Data de embarque − data prometida (negativo = antecipado). |
| `Calc_No_Prazo` | flag |  | calculada | 1 = embarcou até a data prometida + tolerância (PARAMETROS › ToleranciaOTD). |
| `Calc_Lead_Time` | inteiro |  | calculada | Dias entre o pedido e o embarque. |
| `Calc_Valor_Invoice` | moeda |  | calculada | Mercadoria + frete + seguro, na moeda da invoice. |
| `Calc_Taxa_BRL` | taxa |  | calculada | BRL por unidade da moeda no mês da data de referência (última taxa conhecida se faltar o mês). |
| `Calc_Fator_USD` | taxa |  | calculada | Multiplicador para converter a moeda em USD no mês da data de referência. |
| `Calc_Invoice_USD` | moeda |  | calculada | Valor da invoice em USD (taxa do mês do embarque). |
| `Calc_Invoice_BRL` | moeda |  | calculada | Valor da invoice em BRL (taxa do mês do embarque). |
| `Calc_Recebido` | moeda |  | calculada | Total recebido para a invoice (RECEBIMENTOS). |
| `Calc_Vencimento` | data0 |  | calculada | Vencimento informado no recebimento ou, se não houver, calculado pela condição de pagamento. |
| `Calc_Saldo` | moeda |  | calculada | Saldo em aberto da invoice, na moeda da invoice. |
| `Calc_Saldo_USD` | moeda |  | calculada | Saldo em aberto em USD. |
| `Calc_Saldo_BRL` | moeda |  | calculada | Saldo em aberto em BRL. |
| `Calc_Dias_Vencido` | inteiro |  | calculada | Dias de atraso do saldo na data de corte (0 = a vencer ou liquidada). |
| `Calc_Faixa_Aging` | texto |  | calculada | Faixa: Liquidada, A vencer, 1–30, 31–60, 61–90, > 90 dias. |

## tbl_Recebimentos

Liquidação das invoices (contrato de câmbio). Invoice sem recebimento = título em aberto.  
Aba `RECEBIMENTOS` · view ERP `ei.vw_Recebimentos` · camada Operacional

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `ID_Recebimento` | texto | ✔ | PK | Identificador (REC#####). |
| `Num_Invoice` | texto | ✔ | `lst_Invoices` | Invoice liquidada. |
| `Data_Vencimento` | data | ✔ | data 2015–2035 | Vencimento contratual. |
| `Data_Recebimento` | data | ✔ | data 2015–2035 | Data do crédito/liquidação. |
| `Valor_Recebido` | moeda | ✔ | > 0 | Valor recebido na moeda da invoice. |
| `Moeda` | texto | ✔ | `lst_Moeda` | Moeda recebida. |
| `Taxa_Cambio_Contrato` | taxa |  | > 0 | Taxa do contrato de câmbio (BRL por unidade). |
| `Num_Contrato_Cambio` | texto |  |  | Número do contrato de câmbio. |
| `Banco` | texto |  |  | Banco liquidante. |

## tbl_Clientes

Cadastro de importadores (contas). Uma linha por conta.  
Aba `CAD_CLIENTES` · view ERP `ei.vw_Clientes` · camada Cadastro

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `ID_Cliente` | texto | ✔ | PK | Código da conta (CLI####). |
| `Razao_Social` | texto | ✔ |  | Razão social do importador. |
| `Nome_Fantasia` | texto | ✔ |  | Nome curto usado nos relatórios. |
| `ISO_Pais` | texto | ✔ | `lst_Paises` | País (código ISO-2). |
| `Cidade` | texto |  |  | Cidade. |
| `Segmento` | texto | ✔ | `lst_Segmento` | Segmento do importador. |
| `Canal` | texto | ✔ | `lst_Canal` | Canal de venda. |
| `Classe_ABC` | texto | ✔ | `lst_ABC` | Curva ABC de relevância (A, B, C). |
| `ID_AM` | texto | ✔ | `lst_AM` | Account Manager dono da conta. |
| `Moeda_Padrao` | texto | ✔ | `lst_Moeda` | Moeda padrão de negociação. |
| `Incoterm_Padrao` | texto | ✔ | `lst_Incoterm` | Incoterm padrão. |
| `Cond_Pagto_Padrao` | texto | ✔ | `lst_CondPagto` | Condição de pagamento padrão. |
| `Limite_Credito_USD` | moeda |  | ≥ 0 | Limite de crédito aprovado (USD). |
| `Data_Inicio_Relacionamento` | data |  | data 2015–2035 | Primeiro negócio com a conta. |
| `Status_Cadastro` | texto | ✔ | `lst_StatusCadastro` | Ativo / Inativo / Bloqueado. |
| `Calc_Pais` | texto |  | calculada | Nome do país. |
| `Calc_Regiao` | texto |  | calculada | Região comercial do país do cliente (filtro dos painéis). |
| `Calc_AM` | texto |  | calculada | Nome do Account Manager (filtro dos painéis). |
| `Calc_Primeiro_Embarque` | data0 |  | calculada | Primeiro embarque da conta. |
| `Calc_Ultimo_Embarque` | data0 |  | calculada | Último embarque da conta. |
| `Calc_Situacao` | texto |  | calculada | Bloqueado, Sem compras, Novo (12m), Ativo (≤ 120 dias), Em risco (≤ 365) ou Inativo. |
| `Calc_Receita_Painel` | moeda |  | calculada | Receita da conta no período e filtros escolhidos no PAINEL. |
| `Calc_Ordem_Painel` | decimal |  | calculada | Chave de ordenação do top 10 do PAINEL (técnica). |

## tbl_Produtos

Cadastro de produtos exportáveis com NCM, unidade comercial e custo padrão.  
Aba `CAD_PRODUTOS` · view ERP `ei.vw_Produtos` · camada Cadastro

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `SKU` | texto | ✔ | PK | Código do produto. |
| `Descricao` | texto | ✔ |  | Descrição comercial. |
| `Familia` | texto | ✔ | `lst_Familia` | Família de produto (nível 1). |
| `Linha` | texto | ✔ |  | Linha de produto (nível 2). |
| `NCM` | texto | ✔ |  | Classificação fiscal (NCM/SH). |
| `Unidade` | texto | ✔ |  | Unidade comercial (SC, CX, TB, FD, FLX). |
| `Kg_por_Unidade` | decimal | ✔ | > 0 | Peso líquido por unidade comercial (kg). |
| `Preco_Lista_USD` | moeda |  | ≥ 0 | Preço de lista por unidade (USD). |
| `Custo_Padrao_USD` | moeda |  | ≥ 0 | Custo padrão por unidade (USD) — base da margem estimada. |

## tbl_Equipe

Account Managers. O e-mail é a chave da segurança em nível de linha (RLS) no Power BI.  
Aba `CAD_EQUIPE` · view ERP `ei.vw_Equipe` · camada Cadastro

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `ID_AM` | texto | ✔ | PK | Código do Account Manager. |
| `Nome` | texto | ✔ |  | Nome completo. |
| `Email` | texto | ✔ |  | E-mail corporativo (login do Power BI). |
| `Regiao_Responsavel` | texto | ✔ | `lst_Regiao` | Região principal. |
| `Cargo` | texto |  |  | Cargo. |

## tbl_Metas

Metas mensais de receita e volume por Account Manager.  
Aba `METAS` · view ERP `ei.vw_Metas` · camada Cadastro

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Ano` | inteiro | ✔ | 2020–2040 | Ano da meta. |
| `Mes` | inteiro | ✔ | 1–12 | Mês da meta (1–12). |
| `ID_AM` | texto | ✔ | `lst_AM` | Account Manager. |
| `Meta_Receita_USD` | moeda | ✔ | ≥ 0 | Meta de receita exportada (USD). |
| `Meta_Volume_t` | decimal |  | ≥ 0 | Meta de volume (toneladas). |
| `Calc_Data_Mes` | data0 |  | calculada | Primeiro dia do mês da meta. |
| `Calc_AM` | texto |  | calculada | Nome do Account Manager (filtro dos painéis). |
| `Calc_Meta_BRL` | moeda |  | calculada | Meta convertida em BRL pela taxa do dólar do mês. |

## tbl_Cambio

Taxas médias mensais (BRL por unidade da moeda). Base para conversão USD/BRL.  
Aba `CAMBIO` · view ERP `ei.vw_Cambio` · camada Cadastro

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Mes_Referencia` | data | ✔ | data 2015–2035 | Primeiro dia do mês. |
| `Moeda` | texto | ✔ | `lst_Moeda` | Moeda. |
| `Taxa_BRL` | taxa | ✔ | > 0 | BRL por 1 unidade da moeda. |
| `Fonte` | texto |  |  | Origem da taxa. |

## tbl_Paises

Países de destino com região comercial, bloco econômico e risco.  
Aba `CAD_PAISES` · view ERP `ei.vw_Paises` · camada Cadastro

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `ISO_Pais` | texto | ✔ | PK | Código ISO-2. |
| `Pais` | texto | ✔ |  | Nome do país (pt-BR). |
| `Regiao` | texto | ✔ | `lst_Regiao` | Região comercial. |
| `Bloco_Economico` | texto |  |  | Bloco/acordo comercial. |
| `Risco_Pais` | inteiro |  |  | 1 (baixo) a 5 (alto). |
| `Porto_Padrao` | texto |  |  | Porto de destino mais usado. |

## tbl_Status

Estágios do pedido, ordem do funil e probabilidade.  
Aba `LISTAS` · view ERP `ei.vw_Status` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Status` | texto | ✔ | PK | Nome do estágio. |
| `Ordem` | inteiro | ✔ |  | Ordem no funil. |
| `Probabilidade` | percentual | ✔ |  | Probabilidade de fechamento (pipeline ponderado). |
| `Grupo` | texto | ✔ |  | Pipeline / Carteira / Realizado / Perdido. |
| `Descricao` | texto |  |  | Descrição. |

## tbl_Incoterms

Incoterms 2020 e responsabilidade por frete e seguro.  
Aba `LISTAS` · view ERP `ei.vw_Incoterms` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Incoterm` | texto | ✔ | PK | Sigla. |
| `Descricao` | texto | ✔ |  | Descrição. |
| `Frete_Por` | texto | ✔ |  | Quem paga o frete principal. |
| `Seguro_Por` | texto | ✔ |  | Quem paga o seguro. |

## tbl_Moedas

Moedas aceitas.  
Aba `LISTAS` · view ERP `ei.vw_Moedas` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Moeda` | texto | ✔ | PK | Código ISO 4217. |
| `Descricao` | texto | ✔ |  | Nome. |

## tbl_Modais

Modais de transporte.  
Aba `LISTAS` · view ERP `ei.vw_Modais` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Modal` | texto | ✔ | PK | Modal. |

## tbl_CondPagto

Condições de pagamento.  
Aba `LISTAS` · view ERP `ei.vw_CondPagto` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Cond_Pagto` | texto | ✔ | PK | Código. |
| `Descricao` | texto | ✔ |  | Descrição. |
| `Dias` | inteiro | ✔ |  | Prazo em dias a partir do BL. |
| `Instrumento` | texto | ✔ |  | Instrumento financeiro. |

## tbl_Familias

Famílias de produto (nível 1 da hierarquia).  
Aba `LISTAS` · view ERP `ei.vw_Familias` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Familia` | texto | ✔ | PK | Família. |
| `Descricao` | texto |  |  | Descrição. |

## tbl_Canais

Canais de venda.  
Aba `LISTAS` · view ERP `ei.vw_Canais` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Canal` | texto | ✔ | PK | Canal. |

## tbl_Segmentos

Segmentos de cliente.  
Aba `LISTAS` · view ERP `ei.vw_Segmentos` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Segmento` | texto | ✔ | PK | Segmento. |

## tbl_Regioes

Regiões comerciais.  
Aba `LISTAS` · view ERP `ei.vw_Regioes` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Regiao` | texto | ✔ | PK | Região. |

## tbl_MotivosPerda

Motivos de perda/cancelamento.  
Aba `LISTAS` · view ERP `ei.vw_MotivosPerda` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Motivo_Perda` | texto | ✔ | PK | Motivo. |

## tbl_StatusCadastro

Situação cadastral.  
Aba `LISTAS` · view ERP `ei.vw_StatusCadastro` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Status_Cadastro` | texto | ✔ | PK | Situação. |

## tbl_ABC

Curva ABC.  
Aba `LISTAS` · view ERP `ei.vw_ABC` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Classe_ABC` | texto | ✔ | PK | Classe. |

## tbl_Parametros

Parâmetros globais lidos pelo Power Query (fonte de dados, data de corte, moeda).  
Aba `PARAMETROS` · view ERP `ei.vw_Parametros` · camada Apoio (listas)

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Parametro` | texto | ✔ | PK | Nome do parâmetro (não alterar). |
| `Valor` | geral | ✔ |  | Valor vigente. |
| `Descricao` | texto |  |  | Para que serve. |

## tbl_HistSnapshot

Fotografia periódica da carteira (append-only). Gerada pela macro/Office Script 'GerarSnapshot'.  
Aba `HIST_SNAPSHOT` · view ERP `ei.vw_HistSnapshot` · camada Governança

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `Data_Snapshot` | data | ✔ |  | Data da fotografia. |
| `ID_Pedido` | texto | ✔ |  | Pedido. |
| `ID_Cliente` | texto | ✔ |  | Cliente na data. |
| `ID_AM` | texto | ✔ |  | AM na data. |
| `Status` | texto | ✔ |  | Status na data. |
| `Data_Prevista_Embarque` | data |  |  | Data prometida na data. |
| `Valor_Total` | moeda |  |  | Valor do pedido na data (moeda do pedido). |
| `Moeda` | texto |  |  | Moeda. |

## tbl_LogAuditoria

Trilha de auditoria campo a campo (append-only). Gravada pela macro de auditoria; nunca editar manualmente.  
Aba `LOG_AUDITORIA` · view ERP `ei.vw_LogAuditoria` · camada Governança

| Coluna | Tipo | Obr. | Regra | Descrição |
|---|---|:-:|---|---|
| `ID_Log` | texto | ✔ |  | Sequencial do evento. |
| `Data_Hora` | datahora | ✔ |  | Momento da alteração. |
| `Usuario` | texto | ✔ |  | Usuário do Windows/Microsoft 365. |
| `Tabela` | texto | ✔ |  | Tabela alterada. |
| `Chave_Registro` | texto | ✔ |  | Chave do registro alterado. |
| `Campo` | texto | ✔ |  | Coluna alterada. |
| `Valor_Anterior` | texto |  |  | Valor antes. |
| `Valor_Novo` | texto |  |  | Valor depois. |
| `Origem` | texto | ✔ |  | Excel (VBA) / Office Script / ERP / Snapshot. |
