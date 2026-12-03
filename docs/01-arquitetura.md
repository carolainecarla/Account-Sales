# 01 · Arquitetura

## Visão geral

```mermaid
flowchart LR
    subgraph OP["Excel · camada operacional (SharePoint)"]
        T1[tbl_Pedidos] --- T2[tbl_PedidoItens]
        T1 --- T3[tbl_Embarques] --- T4[tbl_Recebimentos]
        C[(Cadastros<br/>Clientes · Produtos · Equipe<br/>Metas · Câmbio · Países)]
        L[(Listas<br/>Status · Incoterms · Moedas…)]
        G[(Governança<br/>HIST_SNAPSHOT · LOG_AUDITORIA)]
    end
    ERP[(ERP<br/>views ei.vw_*)]
    subgraph PQ["Power Query · tratamento"]
        F[fnObterTabela] --> K[fnAplicarContrato] --> S[stg_*] --> M[dimensões e fatos]
        S --> Q[regras de qualidade<br/>fAuditoria]
    end
    subgraph PBI["Power BI · inteligência"]
        MS[modelo estrela + 78 medidas] --> R[relatório 6 páginas · RLS]
    end
    OP --> F
    ERP -. migração por entidade .-> F
    M --> MS
    Q --> MS
```

## Princípios de projeto

| Princípio | Como foi aplicado |
|---|---|
| **Uma fonte de verdade para a estrutura** | `scripts/modelo.py` descreve cada entidade: colunas, tipo, obrigatoriedade, lista, regra e descrição. Dele saem a planilha, o contrato do Power Query, o staging e o dicionário. |
| **Tabelas, não abas** | Cada aba operacional tem uma única Tabela do Excel (`tbl_*`) que começa em A1. Não há células soltas, totais no meio dos dados nem linhas em branco. O Power Query lê a *tabela*, não o intervalo. |
| **Chaves explícitas** | `ID_Pedido`, `ID_Cliente`, `SKU`, `ID_AM`, `Num_Invoice`. Os relacionamentos são feitos por chave e nunca por nome. |
| **Validar na entrada e conferir na saída** | Na planilha: listas, unicidade, faixas e datas coerentes. No Power Query: contrato de colunas e tipos mais 14 regras de qualidade que listam registro por registro. |
| **Separar fato de cadastro** | Movimento (pedidos, embarques, recebimentos) fica separado de cadastro (clientes, produtos, metas, câmbio). As listas de apoio ficam numa aba própria. |
| **Histórico ≠ estado atual** | A planilha guarda o estado atual. `HIST_SNAPSHOT` guarda fotografias periódicas da carteira, e `LOG_AUDITORIA` guarda cada alteração campo a campo. |
| **Fonte trocável** | Todo acesso a dados passa por `fnObterTabela(entidade)`. Para mudar de Excel para ERP, altera-se um parâmetro, não as consultas. |
| **Cálculo uma vez, no lugar certo** | Conversão de moeda, datas de referência e aging ficam no Power Query (por linha). Agregações e inteligência de tempo ficam no DAX. As colunas `Calc_*` da planilha servem só para conferência visual e são ignoradas pelo modelo. |

## Camada operacional (Excel)

| Aba | Tabela | Camada | Observação |
|---|---|---|---|
| LEIA-ME | — | — | Regras de uso, fluxo do pedido, contatos |
| CONTROLE | — | — | 8 KPIs e 12 checagens de qualidade (DQ01–DQ12) por fórmula, recalculadas ao abrir |
| PEDIDOS | `tbl_Pedidos` | Operacional | Cabeçalho, do pipeline à liquidação; colunas de controle (Criado/Alterado/Versão) |
| PEDIDO_ITENS | `tbl_PedidoItens` | Operacional | Itens; `Calc_Valor_Liquido` e `Calc_Peso_kg` para conferência |
| EMBARQUES | `tbl_Embarques` | Operacional | Uma linha por invoice/embarque |
| RECEBIMENTOS | `tbl_Recebimentos` | Operacional | Liquidação de câmbio por invoice (aceita parcial) |
| CAD_CLIENTES, CAD_PRODUTOS, CAD_EQUIPE, CAD_PAISES | `tbl_*` | Cadastro | Dados mestres |
| METAS, CAMBIO | `tbl_Metas`, `tbl_Cambio` | Cadastro | Meta mensal por AM; taxa média mensal |
| LISTAS | 11 tabelas | Apoio | Alimentam as listas suspensas (nomes `lst_*`) |
| PARAMETROS | `tbl_Parametros` | Apoio | Data de corte, versão do modelo |
| HIST_SNAPSHOT, LOG_AUDITORIA | `tbl_*` | Governança | Protegidas; gravadas só por macro ou script |
| DICIONARIO | — | — | Dicionário de dados embutido na planilha |

As abas têm cores por camada: azul = operacional, verde = cadastro, cinza = apoio, roxo = governança.

## Camada de tratamento (Power Query)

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

## Camada de inteligência (Power BI)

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
| Colunas `Calc_*` **na planilha, ignoradas no modelo** | Calcular só no Power BI | O usuário confere o valor do pedido na hora, e o modelo continua com uma única regra de cálculo. |
