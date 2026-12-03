// fHistoricoPedidos — snapshots periódicos da carteira (HIST_SNAPSHOT). Permite responder
// "como estava o pipeline/carteira em 31/08?" e medir reprogramações e evolução de status.
let
    Base    = stg_HistSnapshot,
    Status  = Table.Distinct(stg_Status, {"Status"})[[Status], [Grupo], [Probabilidade]],
    J1      = Table.NestedJoin(Base, {"Status"}, Status, {"Status"}, "S", JoinKind.LeftOuter),
    X1      = Table.ExpandTableColumn(J1, "S", {"Grupo", "Probabilidade"}, {"Grupo_Status", "Probabilidade"}),
    Cambio  = fnAdicionarCambio(X1, "Data_Snapshot", "Moeda"),
    USD     = Table.AddColumn(Cambio, "Valor_USD", each [Valor_Total] * [Fator_USD], type nullable number),
    Pond    = Table.AddColumn(USD, "Valor_Ponderado_USD", each [Valor_USD] * [Probabilidade], type nullable number),
    Final   = Table.RemoveColumns(Pond, {"Taxa_BRL", "Fator_USD"})
in
    Final
