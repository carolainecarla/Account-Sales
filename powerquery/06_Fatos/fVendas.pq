// fVendas — fato no grão ITEM DE PEDIDO (todo o ciclo: pipeline, carteira, realizado, perdas).
//
// Data_Referencia (relacionamento ATIVO com dCalendario):
//   realizado (Embarcado/Liquidado) -> Data_Embarque  (reconhecimento da receita)
//   carteira  (Confirmado/Em Produção) -> Data_Prevista_Embarque
//   pipeline / perdas               -> Data_Pedido
// Data_Pedido tem relacionamento INATIVO (medidas de booking usam USERELATIONSHIP).
// Conversão de moeda pela taxa média do mês de Data_Referencia.
let
    Itens    = stg_PedidoItens,
    Pedidos  = Table.Distinct(stg_Pedidos, {"ID_Pedido"})[[ID_Pedido], [Data_Pedido], [ID_Cliente], [ID_AM], [Status],
                   [Incoterm], [Moeda], [Cond_Pagto], [Modal], [Data_Prevista_Embarque], [Data_Prevista_Original]],
    Embarque = Table.Group(stg_Embarques, {"ID_Pedido"}, {{"Data_Embarque", each List.Min([Data_Embarque]), type nullable date}}),
    Produtos = Table.Distinct(stg_Produtos, {"SKU"})[[SKU], [Kg_por_Unidade], [Custo_Padrao_USD]],
    Status   = Table.Distinct(stg_Status, {"Status"})[[Status], [Grupo], [Probabilidade]],

    J1 = Table.NestedJoin(Itens, {"ID_Pedido"}, Pedidos, {"ID_Pedido"}, "P", JoinKind.Inner),
    X1 = Table.ExpandTableColumn(J1, "P", {"Data_Pedido", "ID_Cliente", "ID_AM", "Status", "Incoterm", "Moeda", "Cond_Pagto",
                                           "Modal", "Data_Prevista_Embarque", "Data_Prevista_Original"}),
    J2 = Table.NestedJoin(X1, {"ID_Pedido"}, Embarque, {"ID_Pedido"}, "E", JoinKind.LeftOuter),
    X2 = Table.ExpandTableColumn(J2, "E", {"Data_Embarque"}),
    J3 = Table.NestedJoin(X2, {"SKU"}, Produtos, {"SKU"}, "PR", JoinKind.LeftOuter),
    X3 = Table.ExpandTableColumn(J3, "PR", {"Kg_por_Unidade", "Custo_Padrao_USD"}),
    J4 = Table.NestedJoin(X3, {"Status"}, Status, {"Status"}, "S", JoinKind.LeftOuter),
    X4 = Table.ExpandTableColumn(J4, "S", {"Grupo", "Probabilidade"}, {"Grupo_Status", "Probabilidade"}),

    Chave   = Table.AddColumn(X4, "ID_Item", each [ID_Pedido] & "-" & Text.From([Item]), type text),
    Receita = Table.AddColumn(Chave, "Eh_Receita", each [Grupo_Status] = "Realizado" and [Data_Embarque] <> null, type logical),
    DataRef = Table.AddColumn(Receita, "Data_Referencia", each
                  if [Eh_Receita] then [Data_Embarque]
                  else if [Grupo_Status] = "Carteira" then [Data_Prevista_Embarque]
                  else [Data_Pedido], type date),
    Valor   = Table.AddColumn(DataRef, "Valor_Moeda", each
                  [Quantidade] * [Preco_Unitario] * (1 - (if [Desconto_Pct] = null then 0 else [Desconto_Pct])), type number),
    Bruto   = Table.AddColumn(Valor, "Valor_Bruto_Moeda", each [Quantidade] * [Preco_Unitario], type number),
    Peso    = Table.AddColumn(Bruto, "Peso_kg", each [Quantidade] * [Kg_por_Unidade], type nullable number),
    Custo   = Table.AddColumn(Peso, "Custo_USD", each [Quantidade] * [Custo_Padrao_USD], type nullable number),

    Cambio  = fnAdicionarCambio(Custo, "Data_Referencia", "Moeda"),
    USD     = Table.AddColumn(Cambio, "Valor_USD", each [Valor_Moeda] * [Fator_USD], type nullable number),
    BRL     = Table.AddColumn(USD, "Valor_BRL", each [Valor_Moeda] * [Taxa_BRL], type nullable number),
    Desc    = Table.AddColumn(BRL, "Desconto_USD", each ([Valor_Bruto_Moeda] - [Valor_Moeda]) * [Fator_USD], type nullable number),
    Pond    = Table.AddColumn(Desc, "Valor_Ponderado_USD", each [Valor_USD] * [Probabilidade], type nullable number),

    Final = Table.SelectColumns(Pond, {
        "ID_Item", "ID_Pedido", "Item", "SKU", "ID_Cliente", "ID_AM", "Status", "Grupo_Status", "Incoterm", "Moeda", "Cond_Pagto", "Modal",
        "Data_Pedido", "Data_Prevista_Embarque", "Data_Prevista_Original", "Data_Embarque", "Data_Referencia", "Eh_Receita",
        "Quantidade", "Preco_Unitario", "Desconto_Pct", "Valor_Moeda", "Taxa_BRL", "Fator_USD",
        "Valor_USD", "Valor_BRL", "Desconto_USD", "Valor_Ponderado_USD", "Peso_kg", "Custo_USD"})
in
    Final
