// aux_CambioMensal — grade mensal completa de câmbio por moeda (forward fill).
// Garante taxa para todo mês entre a primeira cotação e DataCorte + 24 meses,
// inclusive para pedidos futuros do pipeline. Não carregar no modelo.
let
    Fonte    = Table.SelectColumns(stg_Cambio, {"Mes_Referencia", "Moeda", "Taxa_BRL"}),
    Validas  = Table.SelectRows(Fonte, each [Mes_Referencia] <> null and [Moeda] <> null and [Taxa_BRL] <> null and [Taxa_BRL] > 0),
    Normal   = Table.TransformColumns(Validas, {{"Mes_Referencia", fnPrimeiroDoMes, type date}}),
    Media    = Table.Group(Normal, {"Mes_Referencia", "Moeda"}, {{"Taxa_BRL", each List.Average([Taxa_BRL]), type number}}),
    Inicio   = List.Min(Media[Mes_Referencia]),
    Fim      = Date.StartOfMonth(Date.AddMonths(aux_DataCorte, 24)),
    Meses    = List.Generate(() => Inicio, each _ <= Fim, each Date.AddMonths(_, 1)),
    Moedas   = List.Distinct(List.Select(Media[Moeda], each _ <> "BRL")),
    Grade    = #table(
                   type table [Mes_Referencia = date, Moeda = text],
                   List.Combine(List.Transform(Moedas, (m) => List.Transform(Meses, (d) => {d, m})))),
    Juncao   = Table.NestedJoin(Grade, {"Mes_Referencia", "Moeda"}, Media, {"Mes_Referencia", "Moeda"}, "T", JoinKind.LeftOuter),
    Expand   = Table.ExpandTableColumn(Juncao, "T", {"Taxa_BRL"}),
    PorMoeda = Table.Group(Expand, {"Moeda"}, {{"Linhas", each
                   Table.FillDown(Table.Sort(_, {{"Mes_Referencia", Order.Ascending}}), {"Taxa_BRL"}),
                   type table [Mes_Referencia = date, Moeda = text, Taxa_BRL = nullable number]}}),
    Preenc   = Table.ExpandTableColumn(PorMoeda, "Linhas", {"Mes_Referencia", "Taxa_BRL"}),
    Real     = #table(type table [Moeda = text, Mes_Referencia = date, Taxa_BRL = number],
                   List.Transform(Meses, each {"BRL", _, 1})),
    Todas    = Table.Combine({Preenc, Real}),
    USD      = Table.RenameColumns(Table.SelectRows(Todas, each [Moeda] = "USD")[[Mes_Referencia], [Taxa_BRL]], {{"Taxa_BRL", "Taxa_USD"}}),
    ComUSD   = Table.NestedJoin(Todas, {"Mes_Referencia"}, USD, {"Mes_Referencia"}, "U", JoinKind.LeftOuter),
    ExpUSD   = Table.ExpandTableColumn(ComUSD, "U", {"Taxa_USD"}),
    Fator    = Table.AddColumn(ExpUSD, "Fator_USD", each if [Taxa_BRL] = null or [Taxa_USD] = null then null else [Taxa_BRL] / [Taxa_USD], type nullable number),
    Final    = Table.TransformColumnTypes(Table.RemoveColumns(Fator, {"Taxa_USD"}),
                   {{"Mes_Referencia", type date}, {"Moeda", type text}, {"Taxa_BRL", type number}}),
    Buffer   = Table.Buffer(Final)
in
    Buffer
