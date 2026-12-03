# 03 · Governança: validação, histórico e auditoria

A governança funciona em camadas. Cada uma pega o que a anterior deixou passar.

| # | Camada | Onde | O que garante |
|---|---|---|---|
| 1 | **Estrutura** | Excel | Tabelas com chave e cabeçalhos fixos, comentários com a regra de cada coluna, abas de governança protegidas. |
| 2 | **Validação de entrada** | Excel | Listas suspensas (`lst_*`), chave única, valores > 0, percentuais de 0 a 30%, previsão de embarque ≥ data do pedido. |
| 3 | **Sinalização visual** | Excel | Formatação condicional: pedido atrasado, perdido sem motivo, preço ≤ 0, cliente sem AM. |
| 4 | **Painel de controle** | Aba CONTROLE | 12 checagens por fórmula (DQ01–DQ12) com status ✔ OK / ✖ Corrigir, recalculadas ao abrir. |
| 5 | **Trilha de auditoria** | VBA / Office Script | Antes/depois de cada campo alterado, carimbo de criação/alteração e versão do registro. |
| 6 | **Histórico** | HIST_SNAPSHOT | Fotografia da carteira no fim de cada mês (ou semana). |
| 7 | **Contrato e qualidade** | Power Query | Contrato de colunas e tipos mais 14 regras, com a lista dos registros que falham. |
| 8 | **Acesso** | Power BI / SharePoint | RLS por Account Manager, permissões da biblioteca, histórico de versões. |

## Regras de qualidade

As mesmas regras aparecem na aba CONTROLE (DQ01–DQ12) e no modelo (`dRegrasQualidade`, DQ01–DQ14).
A página **Governança** do relatório mostra cada regra com severidade, quantidade e exemplos de
registros.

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
| Semanal (sexta) | Gerente Comercial | Rever o pipeline e os pedidos em atraso. Opcional: `GerarSnapshot`. |
| Mensal (dia útil 1–3) | Comex | Cadastrar a taxa média do mês em CAMBIO. |
| Último dia útil do mês | Automático / Admin | `GerarSnapshot` (Power Automate ou macro). |
| Fechamento (dia útil 1–5) | Controladoria + Dono dos dados | Zerar as regras Críticas, conferir a receita com a contabilidade e fixar `DataCorte` em PARAMETROS (ou deixar "HOJE"). |
| Trimestral | Admin BI | Rever os acessos RLS, a lista de usuários da biblioteca e a versão do contrato. |

## Mudanças de estrutura

1. Altere `scripts/modelo.py`: inclua a coluna com tipo, regra e descrição.
2. Rode `python scripts/build.py`.
3. Em produção, inclua a coluna **no fim** da tabela correspondente da planilha (não a recrie).
   Copie as consultas `Contrato` e `stg_*` regeneradas para o Power BI.
4. Atualize a versão em PARAMETROS (`VersaoModelo`) e registre a mudança no histórico do repositório.
