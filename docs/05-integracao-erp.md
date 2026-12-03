# 05 · Integração com o ERP

O projeto foi desenhado para que a chegada do ERP **troque a fonte sem reconstruir o modelo**.
Três peças garantem isso:

1. **Contrato único** (`powerquery/02_Contrato/Contrato.pq`, gerado de `scripts/modelo.py`):
   define os nomes, tipos e obrigatoriedade das colunas de cada entidade.
2. **Ponto único de acesso** (`fnObterTabela`): todas as consultas `stg_*` leem
   `fnObterTabela("<Entidade>")`. Nenhuma consulta abre a planilha ou o banco diretamente.
3. **Roteamento por entidade** (`pFonteDados` + `pEntidadesERP`): cada entidade vem do Excel
   ou do ERP. Isso permite migrar por partes.

```mermaid
flowchart LR
    STG["stg_Pedidos<br/>= fnAplicarContrato(fnObterTabela(&quot;Pedidos&quot;))"]
    F{{"fnObterTabela"}}
    X["Excel<br/>tbl_Pedidos"]
    E["ERP<br/>ei.vw_Pedidos"]
    F -- "pFonteDados = EXCEL<br/>ou entidade fora de pEntidadesERP" --> X
    F -- "pFonteDados = ERP<br/>e entidade em pEntidadesERP" --> E
    STG --> F
```

## Contrato das views

Para cada entidade migrada, o time do ERP publica uma view **`<pERP_Schema>.vw_<Entidade>`**
(padrão `ei.vw_Pedidos`, `ei.vw_PedidoItens` …). A view deve seguir estas regras:

| Regra | Detalhe |
|---|---|
| Nomes de coluna | **Idênticos** aos do [dicionário](02-dicionario-de-dados.md), inclusive maiúsculas e minúsculas e `_`. Colunas extras são ignoradas. |
| Tipos | Texto, data (`date`, sem hora), datetime, inteiro ou decimal, conforme o dicionário. |
| Obrigatórias | As colunas marcadas ✔ precisam existir. Sem elas, a atualização falha e diz qual coluna falta. |
| Domínios | Status, Incoterm, Moeda, Modal, Cond_Pagto, Canal e Segmento usam **os mesmos códigos** das listas da planilha. Faça o de-para na view. |
| Chaves | `ID_Pedido`, `ID_Cliente`, `SKU`, `ID_AM`, `Num_Invoice` são estáveis e únicos. Se o ERP usa chave numérica, converta-a em texto na view. |
| Colunas `Calc_*` | Não fazem parte do contrato e não devem ser publicadas. Na planilha elas são o tratamento por fórmula; com o ERP, o mesmo tratamento é feito pelo Power Query (ou pela própria view, se preferir). |
| Permissão | Usuário técnico **somente leitura**, com `SELECT` apenas no schema `ei`. |

**Exemplo de view (SQL Server):**

```sql
CREATE OR ALTER VIEW ei.vw_Pedidos AS
SELECT
    CAST(p.numero_pedido AS varchar(20))            AS ID_Pedido,
    p.po_cliente                                    AS Num_PO_Cliente,
    CAST(p.dt_emissao   AS date)                    AS Data_Pedido,
    CAST(p.cod_cliente  AS varchar(20))             AS ID_Cliente,
    v.cod_am                                        AS ID_AM,
    st.status_ei                                    AS Status,        -- de-para p/ lista tbl_Status
    p.incoterm                                      AS Incoterm,
    p.moeda                                         AS Moeda,
    cp.cond_ei                                      AS Cond_Pagto,
    p.modal                                         AS Modal,
    p.porto_origem                                  AS Porto_Origem,
    p.porto_destino                                 AS Porto_Destino,
    CAST(p.dt_prev_embarque AS date)                AS Data_Prevista_Embarque,
    CAST(p.dt_prev_embarque_original AS date)       AS Data_Prevista_Original,
    p.motivo_perda                                  AS Motivo_Perda,
    p.observacao                                    AS Observacoes,
    p.usuario_inclusao                              AS Criado_Por,
    p.dt_inclusao                                   AS Criado_Em,
    p.usuario_alteracao                             AS Alterado_Por,
    p.dt_alteracao                                  AS Alterado_Em,
    p.versao                                        AS Versao
FROM erp.pedido_venda p
JOIN erp.vendedor v            ON v.id = p.id_vendedor
JOIN ei.depara_status st       ON st.status_erp = p.situacao
LEFT JOIN ei.depara_condpagto cp ON cp.cond_erp = p.cond_pagamento
WHERE p.tipo = 'EXPORTACAO';
```

> Confira a lista exata de colunas de cada view no [dicionário](02-dicionario-de-dados.md). O
> exemplo acima mostra o padrão de conversão e de de-para, não substitui o dicionário.

## Migração por etapas

| Etapa | `pFonteDados` | `pEntidadesERP` | Fica no Excel |
|---|---|---|---|
| 0 · Hoje | `EXCEL` | (ignorado) | Tudo |
| 1 · Cadastros | `ERP` | `Clientes,Produtos,Paises,Cambio` | Movimento, metas, equipe, listas |
| 2 · Movimento | `ERP` | `+ Pedidos,PedidoItens,Embarques,Recebimentos` | Metas, equipe, listas, parâmetros, histórico/log |
| 3 · Estável | `ERP` | idem | **Metas, Equipe, Status, Parametros** (decisões de gestão, não transações) |

Em cada etapa:

1. **Paralelo** (2–4 semanas). Publique uma cópia do relatório com `pFonteDados = ERP` e compare
   com a versão Excel: receita por mês, carteira, recebíveis e a página Governança. As regras
   DQ01–DQ14 apontam as diferenças de chave e de domínio.
2. **Virada**. Altere os parâmetros no serviço (*Configurações do modelo semântico › Parâmetros*).
   Não é preciso republicar o `.pbix`.
3. **Congelamento**. Proteja na planilha as abas das entidades migradas (somente leitura) ou
   remova-as numa nova versão do arquivo, mantendo os cabeçalhos para o histórico.

## Histórico e auditoria depois do ERP

- **Snapshots**: o ERP passa a ser a fonte de `ei.vw_HistSnapshot`, por exemplo um job mensal que
  grava a carteira numa tabela `ei.hist_snapshot`. Até lá, o Office Script continua gerando o
  snapshot a partir da planilha. Inclua `HistSnapshot` em `pEntidadesERP` só quando a view existir.
- **Log**: a trilha do ERP (tabelas de log do próprio sistema) pode ser exposta como
  `ei.vw_LogAuditoria` com as mesmas colunas. `fAuditoria` continua somando log e diff de
  snapshots, sem mudança.

## Desempenho

| Situação | Recomendação |
|---|---|
| Views grandes (mais de 1 milhão de itens) | Garanta *query folding*. `fnObterTabela` usa `Sql.Database` e retorna a view sem passos que quebrem o folding antes do contrato. Configure **atualização incremental** em `fVendas` por `Data_Referencia`, com os parâmetros `RangeStart`/`RangeEnd` filtrando `stg_PedidoItens` via `Data_Pedido`. |
| Gateway | Gateway on-premises em modo padrão, com o usuário técnico do ERP. |
| Câmbio | Prefira a tabela oficial de taxas do ERP (média mensal). Se ela só tiver taxa diária, agregue por mês na view. |
