# Catálogo de medidas

> Gerado por `scripts/build_docs.py` a partir de `powerbi/medidas.dax`.
> Depois de gravar as medidas no modelo, aplique a **pasta de exibição** e o **formato** abaixo
> (painel Propriedades da medida ou Exibição de modelo, com várias medidas selecionadas).

Total: **78 medidas**.

| Medida | Pasta de exibição | Formato |
|---|---|---|
| Data de Corte | 00 Base | dd/mm/aaaa |
| Última Atualização | 00 Base | dd/mm/aaaa hh:nn |
| Moeda Selecionada | 00 Base | Texto |
| Texto Atualização | 00 Base | Texto |
| Receita USD | 01 Receita | US$ #.##0 |
| Receita BRL | 01 Receita | R$ #.##0 |
| Receita | 01 Receita | Dinâmico (US$ ou R$ conforme dMoedaExibicao) |
| Volume t | 01 Receita | #.##0,0 |
| Pedidos Embarcados | 01 Receita | #.##0 |
| Ticket Médio USD | 01 Receita | US$ #.##0 |
| Preço Médio USD/kg | 01 Receita | US$ 0,00 |
| Descontos Concedidos USD | 01 Receita | US$ #.##0 |
| Receita USD AA | 02 Comparativos | US$ #.##0 |
| Var % Receita AA | 02 Comparativos | 0,0% |
| Receita USD YTD | 02 Comparativos | US$ #.##0 |
| Receita USD YTD AA | 02 Comparativos | US$ #.##0 |
| Var % YTD | 02 Comparativos | 0,0% |
| Receita USD 12M | 02 Comparativos | US$ #.##0 |
| Receita USD 12M Anterior | 02 Comparativos | US$ #.##0 |
| Crescimento 12M % | 02 Comparativos | 0,0% |
| Custo Padrão USD | 03 Margem | US$ #.##0 |
| Margem Bruta Estimada USD | 03 Margem | US$ #.##0 |
| Margem Bruta % | 03 Margem | 0,0% |
| Meta USD | 04 Metas | US$ #.##0 |
| Meta USD até Data de Corte | 04 Metas | US$ #.##0 |
| Atingimento Meta % | 04 Metas | 0,0% |
| Gap Meta USD | 04 Metas | US$ #.##0 |
| Meta Volume t | 04 Metas | #.##0,0 |
| Pipeline USD | 05 Pipeline e carteira | US$ #.##0 |
| Pipeline Ponderado USD | 05 Pipeline e carteira | US$ #.##0 |
| Carteira USD | 05 Pipeline e carteira | US$ #.##0 |
| Pipeline USD Posição | 05 Pipeline e carteira | US$ #.##0 |
| Pipeline Ponderado USD Posição | 05 Pipeline e carteira | US$ #.##0 |
| Carteira USD Posição | 05 Pipeline e carteira | US$ #.##0 |
| Pedidos em Carteira | 05 Pipeline e carteira | #.##0 |
| Pedidos em Atraso | 05 Pipeline e carteira | #.##0 |
| Booking USD | 05 Pipeline e carteira | US$ #.##0 |
| Book-to-Bill | 05 Pipeline e carteira | 0,00 |
| Taxa de Conversão % | 05 Pipeline e carteira | 0,0% |
| Forecast Ano USD | 05 Pipeline e carteira | US$ #.##0 |
| Forecast vs Meta Ano % | 05 Pipeline e carteira | 0,0% |
| Clientes Ativos | 06 Clientes | #.##0 |
| Clientes Novos | 06 Clientes | #.##0 |
| Clientes em Risco | 06 Clientes | #.##0 |
| Receita por Cliente Ativo USD | 06 Clientes | US$ #.##0 |
| Concentração Top 10 % | 06 Clientes | 0,0% |
| Ranking Cliente | 06 Clientes | #.##0 |
| Participação na Receita % | 06 Clientes | 0,0% |
| Embarques | 07 Logística | #.##0 |
| Embarques no Prazo | 07 Logística | #.##0 |
| OTD % | 07 Logística | 0,0% |
| Lead Time Médio (dias) | 07 Logística | 0 |
| Atraso Médio (dias) | 07 Logística | 0 |
| Transit Time Médio (dias) | 07 Logística | 0 |
| Volume Embarcado t | 07 Logística | #.##0,0 |
| Frete e Seguro USD | 07 Logística | US$ #.##0 |
| Frete % Invoice | 07 Logística | 0,0% |
| Faturado USD | 08 Financeiro | US$ #.##0 |
| Contas a Receber USD | 08 Financeiro | US$ #.##0 |
| Vencido USD | 08 Financeiro | US$ #.##0 |
| % Vencido | 08 Financeiro | 0,0% |
| DSO (dias) | 08 Financeiro | 0 |
| Prazo Médio de Recebimento (dias) | 08 Financeiro | 0 |
| Atraso Médio de Pagamento (dias) | 08 Financeiro | 0 |
| Recebido USD | 08 Financeiro | US$ #.##0 |
| Resultado Cambial BRL | 08 Financeiro | R$ #.##0 |
| Ocorrências de Qualidade | 09 Governança | #.##0 |
| Regras Avaliadas | 09 Governança | #.##0 |
| Regras com Falha | 09 Governança | #.##0 |
| Índice de Conformidade % | 09 Governança | 0,0% |
| Situação da Regra | 09 Governança | Texto |
| Alterações Registradas | 09 Governança | #.##0 |
| Alterações (30 dias) | 09 Governança | #.##0 |
| Reprogramações de Embarque | 09 Governança | #.##0 |
| Usuários Ativos | 09 Governança | #.##0 |
| Último Snapshot | 09 Governança | dd/mm/aaaa |
| Carteira no Snapshot USD | 09 Governança | US$ #.##0 |
| Pipeline Ponderado no Snapshot USD | 09 Governança | US$ #.##0 |
