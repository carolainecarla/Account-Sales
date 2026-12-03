// dStatus — estágios do pedido, ordem do funil, grupo e probabilidade (pipeline ponderado).
let
    Status = Table.Distinct(Table.SelectRows(stg_Status, each [Status] <> null), {"Status"})
in
    Status
