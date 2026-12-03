// fAuditoria — trilha de auditoria unificada:
//   (a) eventos gravados campo a campo pela macro/Office Script (LOG_AUDITORIA);
//   (b) diferenças detectadas entre snapshots consecutivos da carteira (HIST_SNAPSHOT),
//       que cobrem também alterações feitas fora do Excel (ex.: no ERP).
let
    TextoData = (d) => if d = null then null else Date.ToText(d, "yyyy-MM-dd"),

    Log = Table.AddColumn(stg_LogAuditoria, "Tipo_Evento", each "Edição registrada", type text),
    LogSel = Table.SelectColumns(Log, {"ID_Log", "Data_Hora", "Usuario", "Tabela", "Chave_Registro", "Campo",
                                       "Valor_Anterior", "Valor_Novo", "Origem", "Tipo_Evento"}),

    Snap  = Table.Sort(stg_HistSnapshot, {{"ID_Pedido", Order.Ascending}, {"Data_Snapshot", Order.Ascending}}),
    Idx   = Table.AddIndexColumn(Snap, "i", 0, 1, Int64.Type),
    Ant   = Table.RenameColumns(Idx[[i], [ID_Pedido], [Status], [Data_Prevista_Embarque], [Valor_Total]], {
                {"i", "i_ant"}, {"ID_Pedido", "ID_ant"}, {"Status", "Status_ant"},
                {"Data_Prevista_Embarque", "Prev_ant"}, {"Valor_Total", "Valor_ant"}}),
    Atual = Table.AddColumn(Idx, "i_ant", each [i] - 1, Int64.Type),
    Junta = Table.NestedJoin(Atual, {"i_ant"}, Ant, {"i_ant"}, "A", JoinKind.Inner),
    Exp   = Table.ExpandTableColumn(Junta, "A", {"ID_ant", "Status_ant", "Prev_ant", "Valor_ant"}),
    Mesmo = Table.SelectRows(Exp, each [ID_ant] = [ID_Pedido]),
    Lista = Table.AddColumn(Mesmo, "Mudanca", each List.RemoveNulls({
                if [Status] <> [Status_ant] then {"Status", [Status_ant], [Status]} else null,
                if [Data_Prevista_Embarque] <> [Prev_ant]
                    then {"Data_Prevista_Embarque", TextoData([Prev_ant]), TextoData([Data_Prevista_Embarque])} else null,
                if Number.Round(List.Sum({[Valor_Total], 0}), 2) <> Number.Round(List.Sum({[Valor_ant], 0}), 2)
                    then {"Valor_Total", Number.ToText([Valor_ant], "F2", "en-US"), Number.ToText([Valor_Total], "F2", "en-US")} else null})),
    Linhas = Table.ExpandListColumn(Lista, "Mudanca"),
    SoMud  = Table.SelectRows(Linhas, each [Mudanca] <> null),
    Diff   = Table.FromRecords(Table.TransformRows(SoMud, (r) => [
                ID_Log         = "SNP" & Text.PadStart(Text.From(r[i]), 7, "0") & "-" & r[Mudanca]{0},
                Data_Hora      = DateTime.From(r[Data_Snapshot]),
                Usuario        = "(snapshot)",
                Tabela         = "tbl_Pedidos",
                Chave_Registro = r[ID_Pedido],
                Campo          = r[Mudanca]{0},
                Valor_Anterior = r[Mudanca]{1},
                Valor_Novo     = r[Mudanca]{2},
                Origem         = "Snapshot",
                Tipo_Evento    = "Diferença entre snapshots"]),
             type table [ID_Log = text, Data_Hora = datetime, Usuario = text, Tabela = text, Chave_Registro = text,
                         Campo = text, Valor_Anterior = nullable text, Valor_Novo = nullable text, Origem = text, Tipo_Evento = text]),

    Uniao = Table.Combine({LogSel, Diff}),
    Data  = Table.AddColumn(Uniao, "Data", each Date.From([Data_Hora]), type date),
    Categ = Table.AddColumn(Data, "Categoria", each
                if [Campo] = "Status" then "Status"
                else if Text.StartsWith([Campo], "Data_") then "Prazo"
                else if List.Contains({"Preco_Unitario", "Desconto_Pct", "Quantidade", "Valor_Total"}, [Campo]) then "Preço / valor"
                else if Text.StartsWith([Tabela], "tbl_Clientes") or Text.StartsWith([Tabela], "tbl_Produtos") then "Cadastro"
                else "Outros", type text)
in
    Categ
