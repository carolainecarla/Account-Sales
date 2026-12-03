// fEmbarques — fato no grão EMBARQUE (invoice). Base dos indicadores logísticos.
//   OTD          : embarque em até pToleranciaOTD dias após a 1ª data prometida (Data_Prevista_Original)
//   Lead time    : Data_Pedido -> Data_Embarque
//   Transit time : Data_Embarque -> Data_Chegada
let
    Pedidos = Table.Distinct(stg_Pedidos, {"ID_Pedido"})[[ID_Pedido], [ID_Cliente], [ID_AM], [Incoterm], [Data_Pedido],
                  [Data_Prevista_Embarque], [Data_Prevista_Original]],
    J1 = Table.NestedJoin(stg_Embarques, {"ID_Pedido"}, Pedidos, {"ID_Pedido"}, "P", JoinKind.LeftOuter),
    X1 = Table.ExpandTableColumn(J1, "P", {"ID_Cliente", "ID_AM", "Incoterm", "Data_Pedido", "Data_Prevista_Embarque", "Data_Prevista_Original"}),
    Promessa = Table.AddColumn(X1, "Data_Prometida", each
                  if [Data_Prevista_Original] <> null then [Data_Prevista_Original] else [Data_Prevista_Embarque], type nullable date),
    Atraso   = Table.AddColumn(Promessa, "Atraso_Dias", each
                  if [Data_Prometida] = null then null else Duration.Days([Data_Embarque] - [Data_Prometida]), Int64.Type),
    NoPrazo  = Table.AddColumn(Atraso, "No_Prazo", each [Atraso_Dias] <> null and [Atraso_Dias] <= pToleranciaOTD, type logical),
    Lead     = Table.AddColumn(NoPrazo, "Lead_Time_Dias", each
                  if [Data_Pedido] = null then null else Duration.Days([Data_Embarque] - [Data_Pedido]), Int64.Type),
    Transit  = Table.AddColumn(Lead, "Transit_Time_Dias", each
                  if [Data_Chegada] = null then null else Duration.Days([Data_Chegada] - [Data_Embarque]), Int64.Type),
    Faixa    = Table.AddColumn(Transit, "Faixa_Atraso", each
                  if [Atraso_Dias] = null then "Sem promessa"
                  else if [Atraso_Dias] <= pToleranciaOTD then "No prazo"
                  else if [Atraso_Dias] <= 7 then "1–7 dias"
                  else if [Atraso_Dias] <= 15 then "8–15 dias"
                  else "> 15 dias", type text),
    Cambio   = fnAdicionarCambio(Faixa, "Data_Embarque", "Moeda"),
    Invoice  = Table.AddColumn(Cambio, "Valor_Invoice", each
                  [Valor_Mercadoria] + List.Sum({[Valor_Frete], [Valor_Seguro], 0}), type number),
    USD      = Table.AddColumn(Invoice, "Valor_Invoice_USD", each [Valor_Invoice] * [Fator_USD], type nullable number),
    MercUSD  = Table.AddColumn(USD, "Valor_Mercadoria_USD", each [Valor_Mercadoria] * [Fator_USD], type nullable number),
    FreteUSD = Table.AddColumn(MercUSD, "Frete_Seguro_USD", each List.Sum({[Valor_Frete], [Valor_Seguro], 0}) * [Fator_USD], type nullable number),
    Final    = Table.RemoveColumns(FreteUSD, {"Fator_USD"})
in
    Final
