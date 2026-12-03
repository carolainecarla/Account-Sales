# 06 · Excel: tratamento e painéis

A base, o tratamento e o controle ficam **dentro da planilha**. Os painéis recalculam sozinhos a
cada lançamento, inclusive no Excel para a Web, sem macro, Power Query ou Power BI.

```
Tabelas tbl_*  (colunas digitadas)          ← BASE: o usuário lança aqui
   └─ colunas Calc_* (cabeçalho cinza)       ← TRATAMENTO: câmbio, status, datas, aging, situação
        └─ AUX_PAINEL  (indicadores k_*)    ← REGRAS: cada indicador com nome e explicação
             └─ PAINEL · OPERACAO · CONTROLE ← GESTÃO: filtros, cartões, tabelas, gráficos, qualidade
```

## Requisitos

- **Excel 2019, Excel 2021, Microsoft 365 ou Excel para a Web.** Usa `MAXIFS` e `MINIFS`.
- Não usa matrizes dinâmicas, macros nem conexões externas. Funciona em coautoria no SharePoint.
- O arquivo é entregue com *recalcular ao abrir* ligado. Na primeira abertura o Excel calcula tudo
  (alguns segundos).

## Colunas calculadas (tratamento)

Ficam à direita de cada tabela, com cabeçalho **cinza** e comentário "CALCULADA — não digitar".
Como são colunas calculadas da Tabela do Excel, **uma linha nova herda as fórmulas
automaticamente**. A descrição de cada uma está no [dicionário](02-dicionario-de-dados.md) e na
aba DICIONARIO.

| Tabela | O que é calculado |
|---|---|
| `tbl_Pedidos` | cliente, AM e região; grupo e probabilidade do status; 1º embarque; data de referência; taxa BRL e fator USD; valor total em moeda, USD e BRL; dias de atraso |
| `tbl_PedidoItens` | produto e família; valor líquido; peso; custo; dados do pedido (cliente, AM, região, grupo, data de referência); indicador de receita; valores em USD/BRL e ponderados |
| `tbl_Embarques` | cliente, AM e região; data prometida, atraso, no prazo, lead time; invoice em USD/BRL; recebido, vencimento, saldo, dias vencidos e faixa de aging |
| `tbl_Clientes` | país, região e AM; 1º e último embarque; situação comercial; receita no período do PAINEL |
| `tbl_Metas` | data do mês, nome do AM, meta em BRL |

**Câmbio.** A taxa vem de CAMBIO pelo mês da data de referência. Se faltar o mês, vale a
**última taxa conhecida**. Assim o painel não "zera" quando alguém esquece de cadastrar a taxa, e
a regra **DQ13** avisa quando não há taxa nenhuma.

## PAINEL (executivo)

**Filtros:** as células amarelas no topo.

| Filtro | Nome definido | Efeito |
|---|---|---|
| Ano | `pnl_Ano` | Ano analisado (padrão: ano da data de corte) |
| Até o mês | `pnl_Mes` | Acumulado de janeiro até este mês (padrão: mês da data de corte) |
| Região | `pnl_Regiao` | Região do país do cliente |
| Account Manager | `pnl_AM` | AM do pedido |
| Família | `pnl_Familia` | Família do produto (itens) |
| Moeda | `pnl_Moeda` | USD ou BRL. Todos os valores (inclusive metas) são convertidos. |

**Conteúdo:**
- **Cartões:** receita, variação vs ano anterior, atingimento da meta, margem, pipeline ponderado,
  carteira, OTD e vencido.
- **Receita mensal:** ano × ano anterior × meta, com gráfico de colunas e linha de meta.
- **Desempenho por AM:** receita, meta, atingimento com situação (✔ acima, ▲ próximo, ✖ abaixo), gap,
  pipeline e carteira.
- **Receita por família** e **por região**, com barras de participação.
- **Top 10 clientes** com país, AM, participação e situação comercial.

**Regras importantes:**
- A **meta** é por AM e por mês. Com filtro de **região ou família** ela fica em branco, porque
  não existe meta nesse nível e um percentual seria enganoso.
- O mês da data de corte é **parcial** nos três valores: receita até o dia, ano anterior até o
  mesmo dia e meta proporcional aos dias.
- Posições (pipeline, carteira, recebíveis) são da **data de corte** e não dependem do período.

## OPERACAO

Usa os mesmos filtros do PAINEL. Traz:
- pedidos em aberto por estágio (valor e ponderado);
- carteira por mês previsto, com destaque para o que já está atrasado;
- clientes por situação comercial;
- OTD, atraso médio e lead time por mês;
- aging dos recebíveis.

## AUX_PAINEL

Esta aba mostra **como cada número é calculado**:
- **Listas dos filtros:** dinâmicas, crescem quando você cadastra uma região, um AM ou uma família.
- **Indicadores `k_*`:** cada um com nome, valor e regra de cálculo em português. Os cartões e
  tabelas do PAINEL e da OPERACAO apenas referenciam esses nomes.

Para conferir um número do painel, procure o `k_*` correspondente na AUX_PAINEL e leia a regra.

## Como incluir um indicador

1. Em `scripts/build_paineis.py`, acrescente uma linha na lista `K`, com nome, rótulo, fórmula,
   formato e regra.
2. Use os auxiliares existentes:
   - `soma_itens(crit_itens(...))` para valores de itens na moeda do painel;
   - `meta_pro_rata(...)` para meta;
   - os nomes `pnl_*` para filtros e período.
3. Referencie `=k_NovoIndicador` num cartão ou numa tabela e rode `python scripts/build.py`.

Para colunas novas de tratamento, acrescente a tupla em `calc=[...]` da entidade em
`scripts/modelo.py` e a descrição em `CALC_DESC`.

## Python sobre a planilha

| Comando | O que faz |
|---|---|
| `python scripts/validar_planilha.py base.xlsx` | Confere o contrato (tabelas, colunas e tipos) e lista **registro a registro** as regras DQ01–DQ14. Também recalcula os indicadores em Python e compara com o PAINEL salvo pelo Excel. Gera `relatorio_qualidade_<data>.md`. |
| `python scripts/build_dashboard.py --planilha base.xlsx --saida relatorio.html` | Gera o relatório HTML de 6 páginas a partir da base real. Serve para quem não abre o Excel. |

Os scripts **só leem** a planilha e nunca gravam nela. A conferência cruzada usa as mesmas regras
implementadas duas vezes, uma em fórmulas do Excel e outra em Python. Se as duas concordam, o
painel está correto.

## Desempenho

Com os dados de exemplo (cerca de 900 pedidos e 1.400 itens), o recálculo completo leva poucos
segundos. Até **20 mil itens** o desempenho segue bom. Acima disso, ou com muitos usuários
simultâneos, migre o tratamento para o Power Query/Power BI (camada opcional, já pronta em
`powerquery/` e `powerbi/`) ou para o ERP.
