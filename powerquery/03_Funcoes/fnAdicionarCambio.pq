// fnAdicionarCambio — acrescenta Taxa_BRL (BRL por unidade da moeda) e Fator_USD (multiplicador para USD)
// usando a taxa média do mês da data informada. Meses sem taxa herdam a última taxa conhecida
// (ver aux_CambioMensal). Valores sem taxa ficam nulos e são apontados pela regra DQ13.
(Tabela as table, ColunaData as text, ColunaMoeda as text) as table =>
let
    ComMes = Table.AddColumn(Tabela, "__Mes", each fnPrimeiroDoMes(Record.Field(_, ColunaData)), type nullable date),
    Juncao = Table.NestedJoin(ComMes, {"__Mes", ColunaMoeda}, aux_CambioMensal, {"Mes_Referencia", "Moeda"}, "__Cambio", JoinKind.LeftOuter),
    Expand = Table.ExpandTableColumn(Juncao, "__Cambio", {"Taxa_BRL", "Fator_USD"}),
    Tipos  = Table.TransformColumnTypes(Expand, {{"Taxa_BRL", type number}, {"Fator_USD", type number}}),
    Final  = Table.RemoveColumns(Tipos, {"__Mes"})
in
    Final
