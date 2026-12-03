// fOcorrenciasQualidade — uma linha por registro que viola uma regra de dRegrasQualidade.
// Regra sem linhas = OK. Relaciona com dRegrasQualidade[Regra].
let
    Ocorr = (regra as text, tabela as text, chaves as list, optional detalhe as nullable text) as table =>
        #table(type table [Regra = text, Tabela = text, Chave_Registro = text, Detalhe = nullable text],
               List.Transform(List.Distinct(chaves), each {regra, tabela, Text.From(_), detalhe})),

    Ped  = stg_Pedidos,
    Itn  = stg_PedidoItens,
    Emb  = stg_Embarques,
    Rec  = stg_Recebimentos,
    Cli  = stg_Clientes,
    SKUs     = List.Buffer(stg_Produtos[SKU]),
    IdsPed   = List.Buffer(Ped[ID_Pedido]),
    IdsCli   = List.Buffer(Cli[ID_Cliente]),
    IdsItens = List.Buffer(Itn[ID_Pedido]),
    IdsEmbP  = List.Buffer(Emb[ID_Pedido]),
    Invoices = List.Buffer(Emb[Num_Invoice]),
    Nz        = (v, padrao) => if v = null then padrao else v,
    ChaveItem = (r) => Nz(r[ID_Pedido], "?") & "-" & Nz(Text.From(r[Item]), "?"),

    DQ01 = Ocorr("DQ01", "tbl_PedidoItens", List.Transform(Table.ToRecords(Table.SelectRows(Itn, each not List.Contains(SKUs, [SKU]))), ChaveItem)),
    DQ02 = Ocorr("DQ02", "tbl_PedidoItens", List.Transform(Table.ToRecords(Table.SelectRows(Itn, each not List.Contains(IdsPed, [ID_Pedido]))), ChaveItem)),
    DQ03 = Ocorr("DQ03", "tbl_Pedidos", Table.SelectRows(Ped, each not List.Contains(IdsCli, [ID_Cliente]))[ID_Pedido]),
    DQ04 = Ocorr("DQ04", "tbl_Pedidos", Table.SelectRows(Ped, each not List.Contains(IdsItens, [ID_Pedido]))[ID_Pedido]),
    DQ05 = Ocorr("DQ05", "tbl_Pedidos", Table.SelectRows(Table.Group(Ped, {"ID_Pedido"}, {{"n", Table.RowCount, Int64.Type}}), each [n] > 1)[ID_Pedido]),
    DQ06 = Ocorr("DQ06", "tbl_PedidoItens", List.Transform(Table.ToRecords(Table.SelectRows(Itn, each [Preco_Unitario] <> null and [Preco_Unitario] <= 0)), ChaveItem)),
    DQ07 = Ocorr("DQ07", "tbl_Pedidos", Table.SelectRows(Ped, each [Data_Prevista_Embarque] <> null and [Data_Pedido] <> null and [Data_Prevista_Embarque] < [Data_Pedido])[ID_Pedido]),
    DQ08 = Ocorr("DQ08", "tbl_Clientes", Table.SelectRows(Cli, each [ID_AM] = null)[ID_Cliente]),
    DQ09 = Ocorr("DQ09", "tbl_Embarques", Table.SelectRows(Emb, each not List.Contains(IdsPed, [ID_Pedido]))[ID_Embarque]),
    DQ10 = Ocorr("DQ10", "tbl_Recebimentos", Table.SelectRows(Rec, each not List.Contains(Invoices, [Num_Invoice]))[ID_Recebimento]),
    DQ11 = Ocorr("DQ11", "tbl_Pedidos", Table.SelectRows(Ped, each List.Contains({"Embarcado", "Liquidado"}, [Status]) and not List.Contains(IdsEmbP, [ID_Pedido]))[ID_Pedido]),
    DQ12 = Ocorr("DQ12", "tbl_Pedidos", Table.SelectRows(Ped, each List.Contains({"Perdido", "Cancelado"}, [Status]) and [Motivo_Perda] = null)[ID_Pedido]),
    DQ13 = Ocorr("DQ13", "tbl_PedidoItens", Table.SelectRows(fVendas, each [Fator_USD] = null)[ID_Item]),

    Obrigatorias = (ent as text, tabela as table, chave as function) as list =>
        let
            Cols  = List.Transform(List.Select(Record.Field(Contrato, ent), each _{2}), each _{0}),
            Ruins = Table.SelectRows(tabela, (r) => List.AnyTrue(List.Transform(Cols, (c) => Record.Field(r, c) = null)))
        in
            List.Transform(Table.ToRecords(Ruins), chave),
    DQ14 = Table.Combine({
        Ocorr("DQ14", "tbl_Pedidos",      Obrigatorias("Pedidos", Ped, each Nz([ID_Pedido], "(sem ID)"))),
        Ocorr("DQ14", "tbl_PedidoItens",  Obrigatorias("PedidoItens", Itn, ChaveItem)),
        Ocorr("DQ14", "tbl_Embarques",    Obrigatorias("Embarques", Emb, each Nz([ID_Embarque], "(sem ID)"))),
        Ocorr("DQ14", "tbl_Recebimentos", Obrigatorias("Recebimentos", Rec, each Nz([ID_Recebimento], "(sem ID)"))),
        Ocorr("DQ14", "tbl_Clientes",     Obrigatorias("Clientes", Cli, each Nz([ID_Cliente], "(sem ID)")))
    }),

    Todas = Table.Combine({DQ01, DQ02, DQ03, DQ04, DQ05, DQ06, DQ07, DQ08, DQ09, DQ10, DQ11, DQ12, DQ13, DQ14}),
    Carimbo = Table.AddColumn(Todas, "Data_Verificacao", each aux_DataCorte, type date)
in
    Carimbo
