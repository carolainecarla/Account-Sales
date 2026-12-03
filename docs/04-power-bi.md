# 04 · Power BI: modelo, medidas, relatório e segurança

> **Camada opcional.** A gestão do dia a dia acontece na própria planilha (abas PAINEL, OPERACAO
> e CONTROLE, ver [06](06-excel-tratamento-e-paineis.md)). Use o Power BI quando precisar de
> segurança por linha (RLS), distribuição para muitos leitores, volume acima de ~20 mil itens ou
> dados vindos do ERP. As regras são as mesmas dos indicadores `k_*` da planilha.

## Modelo estrela

```mermaid
erDiagram
    dCalendario ||--o{ fVendas : "Data → Data_Referencia (ativo)"
    dCalendario ||--o{ fVendas : "Data → Data_Pedido (INATIVO)"
    dCalendario ||--o{ fEmbarques : "Data → Data_Embarque"
    dCalendario ||--o{ fContasReceber : "Data → Data_Embarque"
    dCalendario ||--o{ fMetas : "Data → Data_Mes"
    dCalendario ||--o{ fHistoricoPedidos : "Data → Data_Snapshot"
    dCalendario ||--o{ fAuditoria : "Data → Data"
    dCliente ||--o{ fVendas : ID_Cliente
    dCliente ||--o{ fEmbarques : ID_Cliente
    dCliente ||--o{ fContasReceber : ID_Cliente
    dCliente ||--o{ fHistoricoPedidos : ID_Cliente
    dAccountManager ||--o{ fVendas : ID_AM
    dAccountManager ||--o{ fEmbarques : ID_AM
    dAccountManager ||--o{ fContasReceber : ID_AM
    dAccountManager ||--o{ fMetas : ID_AM
    dAccountManager ||--o{ fHistoricoPedidos : ID_AM
    dProduto ||--o{ fVendas : SKU
    dStatus ||--o{ fVendas : Status
    dStatus ||--o{ fHistoricoPedidos : Status
    dRegrasQualidade ||--o{ fOcorrenciasQualidade : Regra
```

**Relacionamentos.** Todos são 1:N e filtram **numa só direção**, da dimensão para o fato.
`dMoedaExibicao` (seletor USD/BRL) e `dParametro` (metadados da carga) ficam **desconectadas**.

| Tabela | Grão | Destaques |
|---|---|---|
| `fVendas` | item de pedido, todo o ciclo | `Eh_Receita`, `Data_Referencia`, `Valor_USD/BRL`, `Valor_Ponderado_USD`, `Peso_kg`, `Custo_USD` |
| `fEmbarques` | embarque (invoice) | `No_Prazo`, `Atraso_Dias`, `Lead_Time_Dias`, `Transit_Time_Dias`, `Faixa_Atraso`, `Frete_Seguro_USD` |
| `fContasReceber` | invoice | `Saldo_Aberto_USD`, `Situacao`, `Faixa_Aging`/`Ordem_Aging`, `Resultado_Cambial_BRL` |
| `fMetas` | AM × mês | `Meta_Receita_USD`, `Meta_Volume_t` |
| `fHistoricoPedidos` | pedido × data do snapshot | `Valor_USD`, `Valor_Ponderado_USD`, `Grupo_Status` |
| `fAuditoria` | evento (log + diff de snapshots) | `Usuario`, `Campo`, `Valor_Anterior`, `Valor_Novo`, `Categoria`, `Tipo_Evento` |
| `fOcorrenciasQualidade` | registro × regra violada | `Regra`, `Tabela`, `Chave_Registro`, `Detalhe` |
| `dCalendario` | dia | `Eh_Ate_DataCorte`, `Eh_Periodo_YTD`, `Meses_Relativos`, `Periodo_Relativo`, nomes em pt-BR |
| `dCliente` | conta | País, região, AM, `Situacao_Comercial` (Novo, Ativo, Em risco, Inativo, Sem compras, Bloqueado) |

**Passos no Power BI Desktop**

1. Crie as consultas (ver [powerquery/README.md](../powerquery/README.md)) e feche e aplique.
2. **Exibição de modelo**: crie os relacionamentos acima. O de `fVendas[Data_Pedido]` deve ficar
   **inativo**.
3. `dCalendario` › *Marcar como tabela de datas* (coluna `Data`). Ordene `Nome_Mes` por `Mes`,
   `Mes_Ano` por `Ano_Mes_Num` e `dStatus[Status]` por `Ordem`.
4. Oculte as chaves e colunas técnicas dos fatos (`ID_*`, `Fator_USD`, `Taxa_BRL`, `Ordem_*`).
5. Medidas: siga o passo a passo no cabeçalho de `powerbi/medidas.dax` (exibição de consulta DAX
   › *Atualizar modelo com alterações*). Depois aplique pastas e formatos do
   [catálogo de medidas](../powerbi/catalogo-medidas.md).
6. Formato dinâmico da medida `[Receita]`: `IF([Moeda Selecionada]="BRL","R$ #,0","US$ #,0")`.
7. Exibir › Temas › Procurar temas › `powerbi/tema-export-intelligence.json`.

## Convenções de cálculo

| Conceito | Regra |
|---|---|
| **Receita exportada** | Valor da mercadoria (sem frete e seguro) dos itens de pedidos *Embarcado/Liquidado* com embarque lançado, na **data de embarque**. |
| **Conversão** | Taxa média do mês da data de referência (`aux_CambioMensal`). Se faltar o mês, usa-se a última taxa conhecida. |
| **YTD / ano anterior** | YTD vai até a **data de corte** (`dCalendario[Eh_Ate_DataCorte]`). O YTD do ano anterior usa o mesmo intervalo de dias (`Eh_Periodo_YTD`). |
| **Meta** | Proporcional aos dias decorridos no mês da data de corte. Com filtro de cliente ou produto, o atingimento fica **em branco** (`ISFILTERED`). |
| **Pipeline** | Oportunidade + Proposta, na data do pedido. **Ponderado** = valor × probabilidade do status. |
| **Carteira** | Confirmado + Em Produção, na previsão de embarque. As medidas **"Posição"** ignoram o filtro de datas e mostram o estoque na data de corte. |
| **Booking / conversão** | Pela **data do pedido** (`USERELATIONSHIP` com o relacionamento inativo). Conversão = pedidos ganhos (confirmados em diante, inclusive os cancelados depois da confirmação) ÷ (ganhos + perdidos). |
| **OTD** | Embarque até `pToleranciaOTD` dias após a **1ª data prometida** (`Data_Prevista_Original`). |
| **DSO** | Saldo a receber ÷ faturamento dos últimos 90 dias × 90. |
| **Resultado cambial** | BRL liquidado na taxa do contrato − BRL na taxa média do mês do embarque. |

São **78 medidas** em 10 pastas (00 Base … 09 Governança). A lista completa, com formato, está em
[`powerbi/catalogo-medidas.md`](../powerbi/catalogo-medidas.md). O fim de `medidas.dax` traz uma
consulta `EVALUATE` de teste rápido.

## Páginas do relatório

O protótipo `dashboard/index.html` serve de especificação visual de cada página.

| Página | Visuais | Medidas principais |
|---|---|---|
| **Visão executiva** | 5 cartões (Receita YTD, Var % YTD, Atingimento, Pipeline ponderado, OTD); linha mensal × ano anterior; bullet de meta por AM; barras por família | Receita USD YTD, Var % YTD, Atingimento Meta %, Gap Meta USD |
| **Clientes & mercados** | Barras por região e país; top 10 clientes; matriz de situação comercial; concentração | Clientes Ativos/Novos/Em Risco, Concentração Top 10 %, Ranking Cliente |
| **Pipeline & carteira** | Funil por status; carteira por mês de previsão; pedidos em atraso (tabela); booking × receita | Pipeline Ponderado USD Posição, Carteira USD Posição, Taxa de Conversão %, Book-to-Bill, Forecast Ano USD |
| **Logística** | OTD mensal; faixas de atraso; lead e transit time por modal | OTD %, Lead Time Médio, Transit Time Médio, Frete % Invoice |
| **Financeiro** | Aging (colunas ordenadas por `Ordem_Aging`); vencido por cliente; resultado cambial | Contas a Receber USD, Vencido USD, % Vencido, DSO (dias), Resultado Cambial BRL |
| **Governança** | Regras de qualidade com situação; ocorrências (tabela); alterações por categoria e usuário; evolução da carteira por snapshot | Índice de Conformidade %, Regras com Falha, Alterações (30 dias), Carteira no Snapshot USD |

**Padrões visuais:**
- os segmentadores ficam numa única linha no topo (Período, Região, AM, Família, Moeda), sincronizados entre as páginas;
- no rodapé de toda página aparece a medida `[Texto Atualização]`;
- cores de status (verde, âmbar, vermelho) só para situação, sempre com ícone ou texto;
- nunca use gráfico de dois eixos: medidas de escala diferente vão em visuais separados.

## Segurança em nível de linha (RLS)

Definida em `powerbi/rls-funcoes.dax`:

| Função | Filtro | Para quem |
|---|---|---|
| **Account Manager** | `dAccountManager[Email] = LOWER(USERPRINCIPALNAME())` e `dCliente[ID_AM]` do próprio usuário | Cada AM |
| **Gestão** | sem filtro | Diretoria, comercial, controladoria |
| **Auditoria** | sem filtro (o app publica só a página Governança) | Auditoria interna |

- O e-mail em `CAD_EQUIPE` precisa ser **igual ao UPN** do Microsoft Entra ID.
- A regra DQ08 (cliente sem AM) é crítica para a RLS: um cliente sem AM não aparece para nenhum AM.
- Para testar no Desktop, use *Modelagem › Exibir como* › *Account Manager* + *Outro usuário*.

## Publicação e atualização

| Item | Configuração |
|---|---|
| Workspace | Um workspace por ambiente (DEV/PRD) ou pipeline de implantação |
| Credenciais | Planilha no SharePoint: OAuth2 da conta de serviço. ERP: gateway on-premises com usuário somente leitura |
| Atualização | 2× ao dia em dias úteis (por exemplo 7h e 13h) |
| Distribuição | App do Power BI com os públicos AM, Gestão e Auditoria |
| Alertas | Assinatura de e-mail da página Governança para o dono dos dados (segunda, 8h) |
