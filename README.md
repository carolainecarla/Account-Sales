# Export Intelligence · Account Sales

Sistema de gestão compartilhada de exportações, **hospedado no Excel**. A base, o tratamento
e o controle ficam na planilha. O Python constrói a estrutura, valida os dados e gera relatórios.

| Camada | Onde | Papel |
|---|---|---|
| **Base** | Excel · tabelas `tbl_*` | A equipe registra pedidos, itens, embarques, recebimentos, cadastros e metas em **tabelas relacionadas e validadas**. |
| **Tratamento** | Excel · colunas `Calc_*` | Fórmulas que se replicam sozinhas: conversão USD/BRL, data de referência, grupo de status, OTD, vencimento, aging e situação do cliente. |
| **Gestão e controle** | Excel · PAINEL, OPERACAO, CONTROLE | Painel executivo com filtros (ano, mês, região, AM, família, moeda), visão operacional e 13 regras de qualidade. Sem macros e funciona no Excel para a Web. |
| **Automação** | Python · `scripts/` | Gera a planilha a partir do contrato, valida a base registro a registro, confere os indicadores do PAINEL e gera relatório HTML e dicionário. |
| *Opcional* | Power Query + Power BI | O mesmo contrato num modelo estrela com 78 medidas DAX e RLS, para quando o volume crescer ou o ERP entrar. |

> **A decisão central:** não é uma planilha com abas soltas. É um pequeno sistema com
> chaves, relacionamentos, listas controladas, regras de validação, histórico (snapshots)
> e trilha de auditoria. Um único contrato de dados (`scripts/modelo.py`) define cada
> entidade, suas colunas calculadas e as regras. O mesmo contrato vale para a view do ERP,
> então trocar a fonte não exige refazer a estrutura.

![excel](https://img.shields.io/badge/Excel-base%20·%20tratamento%20·%20gestão-217346) ![py](https://img.shields.io/badge/Python-geração%20·%20validação-3776AB) ![pbi](https://img.shields.io/badge/Power%20BI-opcional-lightgrey)

---

## O que está no repositório

```
excel/
  Export_Intelligence_Account_Sales.xlsx   a planilha (20 abas, 26 tabelas, painéis e dados de exemplo)
  vba/                                     trilha de auditoria e snapshot (Excel desktop, .xlsm)
  officescripts/GerarSnapshot.ts           snapshot para Excel na Web / Power Automate
scripts/
  modelo.py                                contrato de dados: entidades, colunas, regras e fórmulas Calc_*
  build_workbook.py                        gera a planilha (tabelas, validações, CONTROLE, dicionário)
  build_paineis.py                         gera PAINEL, OPERACAO e AUX_PAINEL (indicadores k_*)
  fonte_planilha.py                        lê a planilha real conferindo o contrato
  validar_planilha.py                      relatório de qualidade + conferência Excel × Python
  build_dashboard.py                       relatório HTML (dados de exemplo ou --planilha)
  build.py                                 gera tudo
dashboard/index.html                       relatório HTML navegável (abre no navegador, sem instalar nada)
docs/                                      arquitetura, dicionário, governança, Power BI, ERP, Excel
powerquery/, powerbi/                      camada opcional (consultas M, medidas DAX, RLS, tema)
```

## Comece por aqui

| Você é… | Leia |
|---|---|
| Gestor / patrocinador | Este README e as abas **PAINEL** e **OPERACAO** da planilha |
| Usuário da planilha (AM, Comex) | Aba **LEIA-ME** e [03 · Governança](docs/03-governanca.md) |
| Quem mantém a planilha | [06 · Excel: tratamento e painéis](docs/06-excel-tratamento-e-paineis.md) e [02 · Dicionário](docs/02-dicionario-de-dados.md) |
| TI / responsável pelo ERP | [05 · Integração com o ERP](docs/05-integracao-erp.md) |
| Quem for montar o Power BI (opcional) | [powerquery/README.md](powerquery/README.md) e [04 · Power BI](docs/04-power-bi.md) |
| Todos | [01 · Arquitetura](docs/01-arquitetura.md) |

## A planilha

| Aba | Para quê |
|---|---|
| **PAINEL** | Cartões (receita, vs ano anterior, meta, margem, pipeline, carteira, OTD, vencido), receita mensal × ano anterior × meta, desempenho por AM, família, região e top 10 clientes. |
| **OPERACAO** | Funil de pedidos em aberto, carteira por mês previsto, clientes por situação, OTD mensal e aging. |
| **CONTROLE** | 8 KPIs operacionais e as regras DQ01–DQ13 com ✔/✖. |
| PEDIDOS … CAMBIO | Tabelas de lançamento e cadastro. Colunas cinza (`Calc_*`) são calculadas e não se digitam. |
| AUX_PAINEL | Cada indicador `k_*` com valor e a regra de cálculo em português. |
| HIST_SNAPSHOT, LOG_AUDITORIA | Histórico e trilha de auditoria (protegidas). |

Requer **Excel 2019, 2021, Microsoft 365 ou Excel para a Web** (usa `MAXIFS`/`MINIFS`).

## Relatório HTML

`dashboard/index.html` é um arquivo único e autocontido, para quem não abre o Excel. Ele é gerado
em Python com as mesmas regras da planilha (dados de exemplo, ou a base real com
`build_dashboard.py --planilha`):

| Página | Pergunta que responde |
|---|---|
| **Visão executiva** | Quanto exportamos, contra a meta e contra o ano anterior? Quem está acima e abaixo da meta? |
| **Clientes & mercados** | Onde está a receita (região, país, família)? Quais contas estão em risco ou inativas? |
| **Pipeline & carteira** | O que está por vir, ponderado pela probabilidade? Qual a conversão? O que já está atrasado? |
| **Logística** | Embarcamos no prazo prometido? Qual o lead time e o transit time? |
| **Financeiro** | Quanto está a receber, vencido e em qual faixa de aging? Qual o resultado cambial? |
| **Governança** | Quem alterou o quê? Quais regras de qualidade estão falhando e em quais registros? |

Os filtros (período, região, Account Manager, família, moeda USD/BRL) valem para todas as
páginas. Todo gráfico tem tooltip e um botão **Ver tabela**. Há tema claro e escuro.
O mês corrente, ainda parcial, fica fora das séries mensais.

> Os dados são **fictícios**, gerados por `scripts/dados_exemplo.py`, com data de corte
> 03/12/2026. A planilha traz de propósito alguns erros de cadastro para demonstrar as regras
> de qualidade (DQ01, DQ06, DQ07, DQ08 e DQ14).

## Comandos

Requer Python 3.10+.

```bash
pip install -r requirements.txt
python scripts/build.py            # planilha com dados de exemplo + docs + relatório HTML + Power Query
python scripts/build.py --vazio    # planilha de go-live, só com cadastros de apoio

python scripts/validar_planilha.py caminho/base.xlsx                      # relatório de qualidade (.md)
python scripts/build_dashboard.py --planilha caminho/base.xlsx --saida relatorio.html
```

Os scripts que leem a planilha **nunca gravam nela**. `validar_planilha.py` devolve código de saída
0 (ok), 1 (regra crítica com ocorrências) ou 2 (estrutura fora do contrato), o que permite agendá-lo.

O contrato `scripts/modelo.py` é a **fonte única de verdade**. Para incluir uma coluna, inclua-a
lá e rode o build. A coluna aparece na planilha (com validação e comentário), no dicionário de
dados e no contrato do Power Query.

## Implantação

1. **Planilha.** Gere a versão vazia (`--vazio`) e publique-a numa biblioteca do SharePoint com
   histórico de versões ativo. Carregue os cadastros (clientes, produtos, equipe, países,
   câmbio, metas) e ajuste `DataCorte` e `ToleranciaOTD` em PARAMETROS.
2. **Auditoria.** Para quem usa o Excel desktop: salve como `.xlsm` e importe `excel/vba`. Para
   o Excel na Web: agende `GerarSnapshot.ts` no Power Automate (último dia útil do mês). Ver
   [03 · Governança](docs/03-governanca.md).
3. **Rotina.** A equipe lança nas tabelas e acompanha PAINEL, OPERACAO e CONTROLE. Toda semana e
   no fechamento, rode `validar_planilha.py` e corrija os registros listados.
4. **Power BI (opcional).** Quando precisar de RLS, muitos leitores ou mais volume: crie as
   consultas de `powerquery/` e o modelo de [04 · Power BI](docs/04-power-bi.md).
5. **ERP (quando chegar a hora).** Crie as views `ei.vw_<Entidade>` seguindo o contrato. Ver
   [05 · Integração com o ERP](docs/05-integracao-erp.md).
