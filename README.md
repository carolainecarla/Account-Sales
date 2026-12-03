# Export Intelligence · Account Sales

Sistema de gestão compartilhada de exportações. Em três camadas:

| Camada | Ferramenta | Papel |
|---|---|---|
| **Operacional** | Excel (SharePoint/OneDrive) | Onde a equipe registra pedidos, itens, embarques, recebimentos, cadastros e metas, em **tabelas relacionadas e validadas**. |
| **Tratamento** | Power Query | Lê a planilha (ou, no futuro, o ERP). Aplica o **contrato de dados**, tipa, converte moeda, monta o modelo estrela e checa a qualidade. |
| **Inteligência** | Power BI | Modelo semântico, 78 medidas DAX, RLS por Account Manager e relatório de 6 páginas. |

> **A decisão central:** não é uma planilha com abas soltas. É um pequeno sistema com
> chaves, relacionamentos, listas controladas, regras de validação, histórico (snapshots)
> e trilha de auditoria. Um único contrato de dados (`scripts/modelo.py`) define cada
> entidade. O mesmo contrato vale para a tabela do Excel e para a view do ERP, então trocar
> a fonte não exige refazer o modelo.

![camadas](https://img.shields.io/badge/Excel-operacional-217346) ![pq](https://img.shields.io/badge/Power%20Query-tratamento-F2C811) ![pbi](https://img.shields.io/badge/Power%20BI-intelig%C3%AAncia-E8A33D)

---

## O que está no repositório

```
excel/
  Export_Intelligence_Account_Sales.xlsx   planilha operacional (17 abas, 24 tabelas, dados de exemplo)
  vba/                                     trilha de auditoria e snapshot (Excel desktop, .xlsm)
  officescripts/GerarSnapshot.ts           snapshot para Excel na Web / Power Automate
powerquery/                                consultas M organizadas por grupo (01 → 07)
powerbi/
  medidas.dax                              78 medidas (colar na exibição de consulta DAX)
  catalogo-medidas.md                      pasta de exibição e formato de cada medida
  rls-funcoes.dax                          funções de segurança (RLS)
  tema-export-intelligence.json            tema do relatório
dashboard/index.html                       protótipo navegável do relatório (abre no navegador, sem instalar nada)
docs/                                      arquitetura, dicionário, governança, Power BI, integração ERP
scripts/                                   geradores (contrato → planilha, Power Query, docs, protótipo)
```

## Comece por aqui

| Você é… | Leia |
|---|---|
| Gestor / patrocinador | Este README e o protótipo `dashboard/index.html` |
| Usuário da planilha (AM, Comex) | Aba **LEIA-ME** da planilha e [03 · Governança](docs/03-governanca.md) |
| Quem monta o Power BI | [powerquery/README.md](powerquery/README.md) e [04 · Power BI](docs/04-power-bi.md) |
| TI / responsável pelo ERP | [05 · Integração com o ERP](docs/05-integracao-erp.md) |
| Todos | [01 · Arquitetura](docs/01-arquitetura.md) e [02 · Dicionário de dados](docs/02-dicionario-de-dados.md) |

## Protótipo do painel

`dashboard/index.html` é um arquivo único e autocontido. Ele reproduz as páginas e as regras de
cálculo do relatório Power BI sobre os dados de exemplo:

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

## Como gerar tudo de novo

Requer Python 3.10+.

```bash
pip install -r requirements.txt
python scripts/build.py            # planilha com dados de exemplo + Power Query + docs + protótipo
python scripts/build.py --vazio    # planilha de go-live, só com cadastros de apoio
```

O contrato `scripts/modelo.py` é a **fonte única de verdade**. Para incluir uma coluna, inclua-a
lá e rode o build. A coluna aparece na planilha (com validação e comentário), no contrato do Power
Query, no staging e no dicionário de dados.

## Implantação em 6 passos

1. **Planilha.** Gere a versão vazia (`--vazio`) e publique-a numa biblioteca do SharePoint com
   histórico de versões ativo. Carregue os cadastros (clientes, produtos, equipe, países,
   câmbio, metas).
2. **Auditoria.** Para quem usa o Excel desktop: salve como `.xlsm` e importe `excel/vba`. Para
   o Excel na Web: agende `GerarSnapshot.ts` no Power Automate (último dia útil do mês). Ver
   [03 · Governança](docs/03-governanca.md).
3. **Power BI: consultas.** Crie as consultas de `powerquery/`, na ordem e nos grupos descritos
   em [powerquery/README.md](powerquery/README.md). Aponte `pCaminhoArquivo` para a planilha.
4. **Power BI: modelo.** Crie os relacionamentos, marque `dCalendario` como tabela de datas,
   cole `medidas.dax`, aplique o tema e as funções RLS. Ver [04 · Power BI](docs/04-power-bi.md).
5. **Publicação.** Publique no workspace. Configure a atualização agendada e associe os e-mails
   às funções RLS. Distribua o relatório por um app.
6. **ERP (quando chegar a hora).** Crie as views `ei.vw_<Entidade>` seguindo o contrato. Mude
   `pFonteDados` para `ERP` e liste em `pEntidadesERP` as entidades migradas. Ver
   [05 · Integração com o ERP](docs/05-integracao-erp.md).
