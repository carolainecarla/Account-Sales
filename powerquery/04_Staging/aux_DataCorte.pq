// aux_DataCorte — data de referência para atraso, aging e status (valor escalar).
// Usa PARAMETROS › DataCorte da planilha; se vazio ou "HOJE", usa a data atual.
// Não carregar no modelo (a data chega ao modelo pela tabela dParametro).
let
    Valor   = try Table.SelectRows(stg_Parametros, each [Parametro] = "DataCorte"){0}[Valor] otherwise null,
    Hoje    = Date.From(DateTime.LocalNow()),
    Convert =
        if Valor = null then null
        else if Valor is date then Valor
        else if Valor is datetime then Date.From(Valor)
        else if Valor is number then Date.From(Valor)
        else if Text.Upper(Text.Trim(Text.From(Valor))) = "HOJE" then null
        else try Date.FromText(Text.From(Valor), [Culture = "pt-BR"]) otherwise null,
    DataCorte = if Convert = null then Hoje else Convert
in
    DataCorte
