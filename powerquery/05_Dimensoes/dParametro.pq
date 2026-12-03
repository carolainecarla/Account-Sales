// dParametro — uma linha com metadados da carga: data de corte, momento da atualização e origem.
let
    Linha = #table(
        type table [Data_Corte = date, Data_Atualizacao = datetime, Fonte_Dados = text, Entidades_ERP = text, Versao_Modelo = text],
        {{
            aux_DataCorte,
            DateTime.LocalNow(),
            Text.Upper(pFonteDados),
            if Text.Upper(pFonteDados) = "ERP" then pEntidadesERP else "—",
            try Text.From(Table.SelectRows(stg_Parametros, each [Parametro] = "VersaoModelo"){0}[Valor]) otherwise "1.0.0"
        }})
in
    Linha
