// dCalendario — dimensão de datas (marcar como Tabela de Datas na coluna Data).
// Cobre do 1º ano com movimento até o fim do ano de DataCorte + 12 meses.
let
    DataCorte = aux_DataCorte,
    Datas = List.RemoveNulls(List.Combine({
                stg_Pedidos[Data_Pedido], stg_Pedidos[Data_Prevista_Embarque],
                stg_Embarques[Data_Embarque], stg_Recebimentos[Data_Recebimento],
                {DataCorte}})),
    Inicio = Date.StartOfYear(List.Min(Datas)),
    Fim    = Date.EndOfYear(List.Max({List.Max(Datas), Date.AddMonths(DataCorte, 12)})),
    Lista  = List.Dates(Inicio, Duration.Days(Fim - Inicio) + 1, #duration(1, 0, 0, 0)),
    Base   = Table.FromList(Lista, Splitter.SplitByNothing(), type table [Data = date]),
    Colunas = Table.AddColumn(Base, "R", each
        let
            d    = [Data],
            ano  = Date.Year(d),
            mes  = Date.Month(d),
            abrev = Text.Proper(Text.Start(Date.ToText(d, [Format = "MMMM", Culture = "pt-BR"]), 3)),
            relM = (ano * 12 + mes) - (Date.Year(DataCorte) * 12 + Date.Month(DataCorte))
        in [
            Ano               = ano,
            Mes               = mes,
            Nome_Mes          = Text.Proper(Date.ToText(d, [Format = "MMMM", Culture = "pt-BR"])),
            Mes_Abrev         = abrev,
            Mes_Ano           = abrev & "/" & Text.End(Text.From(ano), 2),
            Ano_Mes_Num       = ano * 100 + mes,
            Inicio_Mes        = Date.StartOfMonth(d),
            Trimestre         = "T" & Text.From(Date.QuarterOfYear(d)),
            Ano_Trimestre     = Text.From(ano) & "-T" & Text.From(Date.QuarterOfYear(d)),
            Semestre          = if mes <= 6 then "S1" else "S2",
            Dia               = Date.Day(d),
            Dia_Semana_Num    = Date.DayOfWeek(d, Day.Monday) + 1,
            Dia_Semana        = Text.Proper(Date.ToText(d, [Format = "dddd", Culture = "pt-BR"])),
            Eh_Dia_Util       = Date.DayOfWeek(d, Day.Monday) < 5,
            Eh_Ate_DataCorte  = d <= DataCorte,
            // mesmo intervalo do ano (jan/01 até o dia/mês da data de corte) — base dos comparativos YTD
            Eh_Periodo_YTD    = (mes * 100 + Date.Day(d)) <= (Date.Month(DataCorte) * 100 + Date.Day(DataCorte)),
            Meses_Relativos   = relM,
            Anos_Relativos    = ano - Date.Year(DataCorte),
            Periodo_Relativo  =
                if d > DataCorte then "Futuro"
                else if relM = 0 then "Mês atual"
                else if relM = -1 then "Mês anterior"
                else if ano = Date.Year(DataCorte) then "Ano atual"
                else if ano = Date.Year(DataCorte) - 1 then "Ano anterior"
                else "Anteriores"
        ]),
    Expandida = Table.ExpandRecordColumn(Colunas, "R",
        {"Ano", "Mes", "Nome_Mes", "Mes_Abrev", "Mes_Ano", "Ano_Mes_Num", "Inicio_Mes", "Trimestre", "Ano_Trimestre",
         "Semestre", "Dia", "Dia_Semana_Num", "Dia_Semana", "Eh_Dia_Util", "Eh_Ate_DataCorte", "Eh_Periodo_YTD",
         "Meses_Relativos", "Anos_Relativos", "Periodo_Relativo"}),
    Tipos = Table.TransformColumnTypes(Expandida, {
        {"Ano", Int64.Type}, {"Mes", Int64.Type}, {"Nome_Mes", type text}, {"Mes_Abrev", type text}, {"Mes_Ano", type text},
        {"Ano_Mes_Num", Int64.Type}, {"Inicio_Mes", type date}, {"Trimestre", type text}, {"Ano_Trimestre", type text},
        {"Semestre", type text}, {"Dia", Int64.Type}, {"Dia_Semana_Num", Int64.Type}, {"Dia_Semana", type text},
        {"Eh_Dia_Util", type logical}, {"Eh_Ate_DataCorte", type logical}, {"Eh_Periodo_YTD", type logical},
        {"Meses_Relativos", Int64.Type}, {"Anos_Relativos", Int64.Type}, {"Periodo_Relativo", type text}})
in
    Tipos
