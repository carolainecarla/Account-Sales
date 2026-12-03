// fContasReceber — fato no grão INVOICE: valor faturado, recebido, saldo e aging na data de corte.
// Resultado cambial = BRL efetivamente liquidado (taxa do contrato) - BRL na data do embarque (taxa média do mês).
let
    DataCorte = aux_DataCorte,
    Pedidos = Table.Distinct(stg_Pedidos, {"ID_Pedido"})[[ID_Pedido], [ID_Cliente], [ID_AM], [Cond_Pagto], [Data_Pedido]],
    Cond    = Table.Distinct(stg_CondPagto, {"Cond_Pagto"})[[Cond_Pagto], [Dias]],
    Base    = fEmbarques[[Num_Invoice], [ID_Pedido], [Data_Embarque], [Moeda], [Valor_Invoice], [Valor_Invoice_USD], [Taxa_BRL]],
    J1 = Table.NestedJoin(Base, {"ID_Pedido"}, Pedidos, {"ID_Pedido"}, "P", JoinKind.LeftOuter),
    X1 = Table.ExpandTableColumn(J1, "P", {"ID_Cliente", "ID_AM", "Cond_Pagto", "Data_Pedido"}),
    J2 = Table.NestedJoin(X1, {"Cond_Pagto"}, Cond, {"Cond_Pagto"}, "C", JoinKind.LeftOuter),
    X2 = Table.ExpandTableColumn(J2, "C", {"Dias"}, {"Prazo_Dias"}),

    Receb = Table.Group(stg_Recebimentos, {"Num_Invoice"}, {
                {"Valor_Recebido", each List.Sum([Valor_Recebido]), type number},
                {"Data_Recebimento", each List.Max([Data_Recebimento]), type nullable date},
                {"Data_Vencimento_Informada", each List.Min([Data_Vencimento]), type nullable date},
                {"BRL_Liquidado", each List.Sum(List.Transform(Table.ToRecords(_), (r) =>
                    r[Valor_Recebido] * (if r[Taxa_Cambio_Contrato] = null then 0 else r[Taxa_Cambio_Contrato]))), type number}}),
    J3 = Table.NestedJoin(X2, {"Num_Invoice"}, Receb, {"Num_Invoice"}, "R", JoinKind.LeftOuter),
    X3 = Table.ExpandTableColumn(J3, "R", {"Valor_Recebido", "Data_Recebimento", "Data_Vencimento_Informada", "BRL_Liquidado"}),

    Venc = Table.AddColumn(X3, "Data_Vencimento", each
              if [Data_Vencimento_Informada] <> null then [Data_Vencimento_Informada]
              else if [Cond_Pagto] = "ANT" then Date.AddDays([Data_Pedido], 10)
              else Date.AddDays([Data_Embarque], if [Prazo_Dias] = null then 0 else [Prazo_Dias]), type date),
    Recebido = Table.ReplaceValue(Venc, null, 0, Replacer.ReplaceValue, {"Valor_Recebido"}),
    Saldo    = Table.AddColumn(Recebido, "Saldo_Aberto", each Number.Round([Valor_Invoice] - [Valor_Recebido], 2), type number),
    Fator    = Table.AddColumn(Saldo, "Fator_USD_Inv", each if [Valor_Invoice] = 0 then null else [Valor_Invoice_USD] / [Valor_Invoice], type nullable number),
    SaldoUSD = Table.AddColumn(Fator, "Saldo_Aberto_USD", each [Saldo_Aberto] * [Fator_USD_Inv], type nullable number),
    RecUSD   = Table.AddColumn(SaldoUSD, "Valor_Recebido_USD", each [Valor_Recebido] * [Fator_USD_Inv], type nullable number),
    Situacao = Table.AddColumn(RecUSD, "Situacao", each
                  if [Saldo_Aberto] <= 0.01 then "Liquidada"
                  else if [Data_Vencimento] >= DataCorte then "A vencer"
                  else "Vencida", type text),
    DiasVenc = Table.AddColumn(Situacao, "Dias_Vencido", each
                  if [Situacao] = "Vencida" then Duration.Days(DataCorte - [Data_Vencimento]) else 0, Int64.Type),
    Aging    = Table.AddColumn(DiasVenc, "Faixa_Aging", each
                  if [Situacao] = "Liquidada" then "Liquidada"
                  else if [Situacao] = "A vencer" then "A vencer"
                  else if [Dias_Vencido] <= 30 then "1–30 dias"
                  else if [Dias_Vencido] <= 60 then "31–60 dias"
                  else if [Dias_Vencido] <= 90 then "61–90 dias"
                  else "> 90 dias", type text),
    OrdemAg  = Table.AddColumn(Aging, "Ordem_Aging", each
                  List.PositionOf({"A vencer", "1–30 dias", "31–60 dias", "61–90 dias", "> 90 dias", "Liquidada"}, [Faixa_Aging]) + 1, Int64.Type),
    DiasRec  = Table.AddColumn(OrdemAg, "Dias_Para_Receber", each
                  if [Situacao] = "Liquidada" and [Data_Recebimento] <> null then Duration.Days([Data_Recebimento] - [Data_Embarque]) else null, Int64.Type),
    AtrPag   = Table.AddColumn(DiasRec, "Atraso_Pagamento_Dias", each
                  if [Situacao] = "Liquidada" and [Data_Recebimento] <> null then Duration.Days([Data_Recebimento] - [Data_Vencimento]) else null, Int64.Type),
    VarCamb  = Table.AddColumn(AtrPag, "Resultado_Cambial_BRL", each
                  if [Situacao] = "Liquidada" and [BRL_Liquidado] <> null and [BRL_Liquidado] > 0 and [Taxa_BRL] <> null
                  then [BRL_Liquidado] - [Valor_Recebido] * [Taxa_BRL] else null, type nullable number),
    Final    = Table.RemoveColumns(VarCamb, {"Data_Vencimento_Informada", "Fator_USD_Inv", "BRL_Liquidado", "Taxa_BRL"})
in
    Final
