# 03 · Governança: validação, histórico e auditoria

A governança funciona em camadas. Cada uma pega o que a anterior deixou passar.

| # | Camada | Onde | O que garante |
|---|---|---|---|
| 1 | **Estrutura** | Excel | Tabelas com chave e cabeçalhos fixos, comentários com a regra de cada coluna, abas de governança protegidas. |
| 2 | **Validação de entrada** | Excel | Listas suspensas (`lst_*`), chave única, valores > 0, percentuais de 0 a 30%, previsão de embarque ≥ data do pedido. |
| 3 | **Sinalização visual** | Excel | Formatação condicional: pedido atrasado, perdido sem motivo, preço ≤ 0, cliente sem AM. |
| 4 | **Painel de controle** | Aba CONTROLE | 13 checagens por fórmula (DQ01–DQ13) com status ✔ OK / ✖ Corrigir, recalculadas a cada lançamento. |
| 5 | **Trilha de auditoria** | VBA / Office Script | Antes/depois de cada campo alterado, carimbo de criação/alteração e versão do registro. |
| 6 | **Histórico** | HIST_SNAPSHOT | Fotografia da carteira no fim de cada mês (ou semana). |
| 7 | **Contrato e qualidade** | `validar_planilha.py` (e Power Query, se usado) | Contrato de colunas e tipos mais 14 regras, com a lista dos registros que falham, e conferência dos indicadores do PAINEL. |
| 8 | **Acesso** | SharePoint (e Power BI, se usado) | Permissões da biblioteca, histórico de versões e, no Power BI, RLS por Account Manager. |

## Regras de qualidade

As mesmas regras aparecem na aba CONTROLE (DQ01–DQ13, contagem), em `scripts/validar_planilha.py`
(DQ01–DQ14, com **todos** os registros que falham) e, se a camada opcional for usada, no modelo
Power BI (`dRegrasQualidade`). A DQ14 (tipo inválido) só existe fora da planilha, porque depende
de ler o arquivo com o contrato.

| Regra | Descrição | Severidade | Ação |
|---|---|---|---|
| DQ01 | Itens com SKU inexistente no cadastro | Crítica | Corrigir o SKU ou cadastrar o produto |
| DQ02 | Itens de pedido inexistente | Crítica | Cadastrar o cabeçalho antes dos itens |
| DQ03 | Pedidos com cliente inexistente | Crítica | Selecionar um ID_Cliente válido |
| DQ04 | Pedidos sem nenhum item | Alta | Incluir ao menos um item |
| DQ05 | IDs de pedido duplicados | Crítica | Renumerar o pedido duplicado |
| DQ06 | Itens com preço zerado ou negativo | Alta | Informar o preço negociado |
| DQ07 | Previsão de embarque anterior à data do pedido | Média | Ajustar a previsão |
| DQ08 | Clientes sem Account Manager | Alta | Atribuir ID_AM (necessário para a RLS) |
| DQ09 | Embarques de pedido inexistente | Crítica | Corrigir o ID_Pedido |
| DQ10 | Recebimentos de invoice inexistente | Alta | Corrigir o número da invoice |
| DQ11 | Pedido Embarcado/Liquidado sem embarque lançado | Alta | Lançar o embarque |
| DQ12 | Perdidos/Cancelados sem motivo | Baixa | Informar o motivo |
| DQ13 | Itens sem taxa de câmbio para conversão | Alta | Cadastrar a taxa do mês |
| DQ14 | Campos obrigatórios vazios ou com tipo inválido | Alta | Preencher conforme o dicionário |

**Política sugerida:** nenhuma regra **Crítica** pode estar aberta no fechamento do mês. As regras
**Altas** devem ser resolvidas em até 5 dias úteis.

## Trilha de auditoria

### Excel desktop (`.xlsm`, VBA)

Arquivos em `excel/vba/`:

| Arquivo | Função |
|---|---|
| `modAuditoria.bas` | Guarda o valor antes da edição (`SelectionChange`) e grava o antes/depois em `tbl_LogAuditoria` (`SheetChange`). Carimba `Criado_Por/Em`, `Alterado_Por/Em` e incrementa `Versao` em `tbl_Pedidos`. Protege as abas de governança. |
| `modSnapshot.bas` | `GerarSnapshot`: grava em `HIST_SNAPSHOT` os pedidos abertos e os encerrados alterados nos últimos 60 dias. Não grava duas fotografias na mesma data. |
| `EstaPasta_de_trabalho.cls` | Eventos da pasta de trabalho que chamam os módulos acima. |

**Instalação (uma vez):**

1. Salve a planilha como `.xlsm`.
2. `Alt+F11` › Arquivo › Importar arquivo… › `modAuditoria.bas` e `modSnapshot.bas`.
3. Cole o conteúdo de `EstaPasta_de_trabalho.cls` no módulo **EstaPasta_de_trabalho**.
4. Troque a constante `SENHA_GOVERNANCA` e proteja o projeto VBA com senha
   (Ferramentas › Propriedades › Proteção).

Os arquivos `.bas` e `.cls` estão em Windows-1252, a codificação que o editor VBA espera.

### Excel na Web / coautoria (Office Script + Power Automate)

Macros VBA **não rodam** no Excel para a Web. Nesse cenário:

- `excel/officescripts/GerarSnapshot.ts` faz o snapshot e registra o evento em `tbl_LogAuditoria`.
  Agende-o num fluxo do Power Automate: Recorrência › *Excel Online (Business) – Executar script*.
- O **histórico de versões do SharePoint** registra quem salvou e quando, e permite restaurar
  versões anteriores.
- A consulta **`fAuditoria`** compara snapshots consecutivos e gera eventos de mudança de status,
  previsão de embarque, valor, AM e cliente. Isso também vale para mudanças feitas no ERP.

### Limitações conhecidas (e como mitigar)

| Limitação | Mitigação |
|---|---|
| A proteção de aba do Excel não é segurança forte. Um usuário avançado consegue remover. | Restrinja quem edita a biblioteca. Use o histórico de versões do SharePoint como prova. Para auditoria regulatória, a fonte de verdade é o ERP. |
| O VBA não registra edições na Web nem de quem abre sem habilitar macros. | O diff de snapshots (`fAuditoria`) e o histórico de versões. |
| Edições em massa (> 500 células) viram um único evento. | Prefira importar lotes por Power Query ou pelo ERP. |
| O snapshot só vê o estado no momento em que roda. | Rode-o semanalmente se a carteira mudar muito. |

## Papéis e responsabilidades

| Papel | Pode | Não pode |
|---|---|---|
| **Account Manager** | Criar e editar pedidos, itens e status das próprias contas; ver no Power BI só a própria carteira (RLS). | Alterar cadastros, metas, câmbio, governança. |
| **Comex / Backoffice** | Lançar embarques, recebimentos, documentos; manter países e câmbio. | Alterar metas. |
| **Dono dos dados (Gerente Comercial)** | Aprovar cadastros de clientes e produtos, metas, motivos de perda. | — |
| **Controladoria** | Conferir o fechamento, as regras de qualidade e o resultado cambial; função "Gestão" no Power BI. | Editar movimento. |
| **Administrador BI** | Manter consultas, modelo, RLS, atualização agendada e o contrato (`modelo.py`). | Editar dados operacionais. |
| **Auditoria** | Ler a página Governança, o log e os snapshots. | Editar qualquer coisa. |

## Rotina operacional

| Quando | Quem | O quê |
|---|---|---|
| Diário | AMs / Comex | Lançar pedidos, mudanças de status, embarques e recebimentos. Conferir a aba CONTROLE antes de fechar o arquivo. |
| Semanal (sexta) | Gerente Comercial | Rever o PAINEL, a OPERACAO, o pipeline e os pedidos em atraso. Opcional: `GerarSnapshot`. |
| Semanal (sexta) | Dono dos dados | `python scripts/validar_planilha.py <planilha>` e corrigir os registros listados no relatório. |
| Mensal (dia útil 1–3) | Comex | Cadastrar a taxa média do mês em CAMBIO. |
| Último dia útil do mês | Automático / Admin | `GerarSnapshot` (Power Automate ou macro). |
| Fechamento (dia útil 1–5) | Controladoria + Dono dos dados | Zerar as regras Críticas, rodar `validar_planilha.py` (saída 0 e conferência cruzada OK), conferir a receita com a contabilidade e fixar `DataCorte` em PARAMETROS (ou deixar "HOJE"). |
| Trimestral | Admin | Rever a lista de usuários da biblioteca, a versão do contrato e, se houver Power BI, os acessos RLS. |

## Validação automática (`validar_planilha.py`)

```bash
python scripts/validar_planilha.py "Export_Intelligence_Account_Sales.xlsx"
```

Só lê o arquivo. Gera `relatorio_qualidade_<data>.md` ao lado da planilha, com:

1. **Estrutura:** tabelas e colunas do contrato, colunas fora do contrato, valores de tipo inválido.
2. **Regras DQ01–DQ14:** quantidade e a lista completa dos registros que falham.
3. **Conferência cruzada:** recalcula em Python 10 indicadores do PAINEL e compara com os valores
   gravados pelo Excel (tolerância de 0,5%). Exige que o arquivo tenha sido salvo pelo Excel com os
   filtros do PAINEL no padrão.

| Código de saída | Significado |
|---|---|
| 0 | Tudo certo (pode haver regras de severidade Média/Baixa com ocorrências) |
| 1 | Há regra **Crítica** com ocorrências |
| 2 | Problema de **estrutura** (tabela ou coluna do contrato ausente) |

O código de saída permite agendar a validação (Agendador de Tarefas, cron, pipeline) e alertar
quando não for 0.

## Mudanças de estrutura

1. Altere `scripts/modelo.py`: inclua a coluna com tipo, regra e descrição.
2. Rode `python scripts/build.py`.
3. Em produção, inclua a coluna **no fim** da tabela correspondente da planilha (não a recrie).
   Se a coluna for calculada (`Calc_*`), copie a fórmula da planilha gerada para a linha 2 da tabela
   (o Excel replica na coluna toda). Se usar o Power BI, copie as consultas `Contrato` e `stg_*` regeneradas.
4. Atualize a versão em PARAMETROS (`VersaoModelo`) e registre a mudança no histórico do repositório.
