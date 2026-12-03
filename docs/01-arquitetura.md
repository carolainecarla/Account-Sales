# 01 · Arquitetura

## Visão geral

**O Excel hospeda a base, o tratamento e o controle.** O Python constrói e confere a planilha.
O Power Query e o Power BI ficam prontos como camada **opcional**, para quando o volume ou o número
de usuários pedir, ou quando o ERP entrar.

```mermaid
flowchart LR
    subgraph XL["Excel (SharePoint) · núcleo do sistema"]
        direction TB
        B["BASE<br/>tabelas tbl_* relacionadas<br/>listas e validações"]
        T["TRATAMENTO<br/>colunas Calc_*<br/>câmbio · status · aging"]
        G["GESTÃO<br/>PAINEL · OPERACAO · CONTROLE<br/>indicadores k_* (AUX_PAINEL)"]
        H["GOVERNANÇA<br/>LOG_AUDITORIA · HIST_SNAPSHOT"]
        B --> T --> G
        B --> H
    end
    subgraph PY["Python · automação"]
        M["modelo.py<br/>contrato de dados"] --> W["build_workbook<br/>gera a estrutura"]
        V["validar_planilha<br/>qualidade + conferência"]
        R["build_dashboard<br/>relatório HTML"]
    end
    W --> XL
    XL -. leitura .-> V
    XL -. leitura .-> R
    subgraph OPC["Opcional"]
        PQ["Power Query"] --> PBI["Power BI"]
    end
    XL -. mesmo contrato .-> PQ
    ERP[("ERP<br/>views ei.vw_*")] -. futuro .-> PQ
```

| Camada | Onde | Papel |
|---|---|---|
| **Base** | Tabelas `tbl_*` | Lançamentos e cadastros, com chaves, listas suspensas e validações. |
| **Tratamento** | Colunas `Calc_*` | Conversão de moeda, data de referência, grupo de status, OTD, vencimento, aging e situação do cliente, por fórmula e linha a linha. |
| **Gestão** | PAINEL, OPERACAO, CONTROLE | Filtros, cartões, tabelas, gráficos nativos e regras de qualidade. |
| **Automação** | `scripts/*.py` | Gera a estrutura a partir do contrato, valida a base, gera o relatório HTML e o dicionário. |
| **Opcional** | `powerquery/`, `powerbi/` | O mesmo contrato num modelo Power BI, com RLS e migração para o ERP. |

Detalhes da camada Excel: [06 · Excel: tratamento e painéis](06-excel-tratamento-e-paineis.md).

## Princípios de projeto

| Princípio | Como foi aplicado |
|---|---|
| **Uma fonte de verdade para a estrutura** | `scripts/modelo.py` descreve cada entidade: colunas, tipo, obrigatoriedade, lista, regra, descrição e fórmulas `Calc_*`. Dele saem a planilha, o dicionário e o contrato do Power Query. |
| **Tabelas, não abas** | Cada aba operacional tem uma única Tabela do Excel (`tbl_*`) que começa em A1. Não há células soltas, totais no meio dos dados nem linhas em branco. As fórmulas usam referências estruturadas (`tbl_Pedidos[Status]`), nunca intervalos fixos. |
| **Digitado separado do calculado** | Colunas digitadas à esquerda; colunas `Calc_*` à direita, com cabeçalho cinza, comentário e fórmula que se replica sozinha nas linhas novas. |
| **Chaves explícitas** | `ID_Pedido`, `ID_Cliente`, `SKU`, `ID_AM`, `Num_Invoice`. Os relacionamentos são feitos por chave e nunca por nome. |
| **Validar na entrada e conferir na saída** | Na planilha: listas, unicidade, faixas e datas coerentes, mais as 13 regras da aba CONTROLE. No Python: contrato, tipos e 14 regras com a lista de registros. |
| **Regra com nome** | Todo indicador dos painéis é um nome `k_*` na AUX_PAINEL, com a regra escrita ao lado. Cartões e tabelas apenas referenciam esses nomes. |
| **Duas implementações que se conferem** | As regras existem em fórmulas (Excel) e em Python. `validar_planilha.py` compara os dois resultados. |
| **Histórico ≠ estado atual** | A planilha guarda o estado atual. `HIST_SNAPSHOT` guarda fotografias periódicas da carteira, e `LOG_AUDITORIA` guarda cada alteração campo a campo. |
| **Fonte trocável** | O mesmo contrato vale para as views do ERP. A camada opcional Power Query já lê Excel ou ERP por entidade. |

## Abas da planilha

| Aba | Tabela | Camada | Observação |
|---|---|---|---|
| LEIA-ME | — | — | Regras de uso, mapa das abas com links, fluxo do pedido |
| PAINEL | — | Gestão | Painel executivo com filtros (ano, mês, região, AM, família, moeda) |
| OPERACAO | — | Gestão | Pipeline por estágio, carteira por mês, clientes por situação, OTD, aging |
| CONTROLE | — | Gestão | 8 KPIs operacionais e 13 regras de qualidade (DQ01–DQ13) |
| PEDIDOS | `tbl_Pedidos` | Operacional | Cabeçalho, do pipeline à liquidação; colunas de controle (Criado/Alterado/Versão) |
| PEDIDO_ITENS | `tbl_PedidoItens` | Operacional | Itens (base da receita, volume e margem) |
| EMBARQUES | `tbl_Embarques` | Operacional | Uma linha por invoice/embarque; OTD e contas a receber calculados |
| RECEBIMENTOS | `tbl_Recebimentos` | Operacional | Liquidação de câmbio por invoice (aceita parcial) |
| CAD_CLIENTES, CAD_PRODUTOS, CAD_EQUIPE, CAD_PAISES | `tbl_*` | Cadastro | Dados mestres |
| METAS, CAMBIO | `tbl_Metas`, `tbl_Cambio` | Cadastro | Meta mensal por AM; taxa média mensal |
| LISTAS | 12 tabelas | Apoio | Alimentam as listas suspensas (nomes `lst_*`), inclusive famílias de produto |
| PARAMETROS | `tbl_Parametros` | Apoio | Data de corte, tolerância do OTD, versão do modelo |
| HIST_SNAPSHOT, LOG_AUDITORIA | `tbl_*` | Governança | Protegidas; gravadas só por macro ou script |
| AUX_PAINEL | — | Apoio | Listas dos filtros e indicadores `k_*` com a regra de cálculo |
| DICIONARIO | — | — | Dicionário de dados embutido na planilha |

As abas têm cores por camada: azul escuro = gestão, azul = operacional, verde = cadastro,
cinza = apoio, roxo = governança.

## Camada opcional: Power Query

| Grupo | Consultas | Carrega no modelo? |
|---|---|---|
| 01 Parâmetros | `pFonteDados`, `pCaminhoArquivo`, `pERP_*`, `pEntidadesERP`, `pToleranciaOTD` | Não |
| 02 Contrato | `Contrato` | Não |
| 03 Funções | `fnObterTabela`, `fnAplicarContrato`, `fnAdicionarCambio`, `fnPrimeiroDoMes` | Não |
| 04 Staging | `stg_<Entidade>` (16), `aux_DataCorte`, `aux_CambioMensal` | Não |
| 05 Dimensões | `dCalendario`, `dCliente`, `dProduto`, `dAccountManager`, `dStatus`, `dMoedaExibicao`, `dParametro` | Sim |
| 06 Fatos | `fVendas`, `fEmbarques`, `fContasReceber`, `fMetas`, `fHistoricoPedidos` | Sim |
| 07 Governança | `fAuditoria`, `dRegrasQualidade`, `fOcorrenciasQualidade` | Sim |

**Contrato de dados (`fnAplicarContrato`)**

1. Confere se as colunas obrigatórias existem. Se faltar alguma, a atualização falha com uma
   mensagem que diz qual coluna falta. É melhor falhar do que publicar um número errado.
2. Descarta colunas fora do contrato, como as `Calc_*` e colunas de trabalho que alguém tenha criado.
3. Limpa texto (`Trim`/`Clean`) e remove linhas totalmente vazias.
4. Aplica o tipo do contrato. Um valor inválido vira `null`, e a regra **DQ14** lista onde isso aconteceu.

**Câmbio.** `aux_CambioMensal` monta uma grade mensal contínua por moeda. Se faltar um mês, repete a
última taxa conhecida (*forward fill*). `fnAdicionarCambio` acrescenta `Taxa_BRL` e `Fator_USD`
a qualquer tabela, a partir da data de referência. Todos os fatos ficam em **moeda original,
USD e BRL**.

## Camada opcional: Power BI

Modelo estrela com 7 dimensões e 5 fatos, mais 3 tabelas de governança. Os detalhes estão em
[04 · Power BI](04-power-bi.md).

## Decisões e trade-offs

| Decisão | Alternativa descartada | Motivo |
|---|---|---|
| Grão do fato de vendas = **item** do pedido | Grão pedido | Permite margem por produto e mix por família sem rateio. |
| Receita reconhecida na **data de embarque** | Data do pedido ou da invoice | Prática usual de exportação (transferência de risco/DU-E). O booking usa a data do pedido por relacionamento inativo. |
| OTD contra a **1ª data prometida** (`Data_Prevista_Original`) | Contra a previsão atual | Reprogramar a data não pode "limpar" o atraso. |
| Metas **por AM × mês** | Meta por cliente/produto | Reflete como a meta é negociada. Com filtro de cliente ou família, o atingimento fica em branco em vez de mostrar um número enganoso. |
| Auditoria em **duas fontes** (log + diff de snapshots) | Só VBA | O VBA não roda na Web nem captura mudanças feitas no ERP. O diff de snapshots cobre os dois casos. |
| **Tratamento por fórmula na própria planilha** (`Calc_*`) | Power Query como motor principal | Não depende de atualizar consultas: o número muda no momento do lançamento, inclusive na Web e em coautoria. O Power Query fica para volumes maiores e para o ERP. |
| Painéis com **fórmulas e gráficos nativos** | Tabelas dinâmicas | Fórmulas recalculam sozinhas (tabela dinâmica precisa de "Atualizar"), aceitam regras como a meta pro-rata e ficam legíveis na AUX_PAINEL. |
| Funções compatíveis (`SUMIFS`, `INDEX/MATCH`, `MAXIFS`) | Matrizes dinâmicas (`FILTER`, `LET`) | Funcionam no Excel 2019+, no Excel para a Web e no LibreOffice, que foi usado nos testes automáticos. |
