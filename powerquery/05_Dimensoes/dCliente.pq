// dCliente — contas (importadores) com geografia, dono da conta e situação comercial.
// A situação é calculada contra a data de corte a partir do último embarque.
let
    DataCorte = aux_DataCorte,
    Clientes  = Table.Distinct(Table.SelectRows(stg_Clientes, each [ID_Cliente] <> null), {"ID_Cliente"}),
    Paises    = Table.Distinct(stg_Paises, {"ISO_Pais"}),
    Equipe    = Table.Distinct(stg_Equipe, {"ID_AM"}),
    J1 = Table.NestedJoin(Clientes, {"ISO_Pais"}, Paises, {"ISO_Pais"}, "P", JoinKind.LeftOuter),
    X1 = Table.ExpandTableColumn(J1, "P", {"Pais", "Regiao", "Bloco_Economico", "Risco_Pais"}),
    J2 = Table.NestedJoin(X1, {"ID_AM"}, Equipe, {"ID_AM"}, "E", JoinKind.LeftOuter),
    X2 = Table.ExpandTableColumn(J2, "E", {"Nome"}, {"Account_Manager"}),

    // primeiro/último embarque por cliente
    EmbCli = Table.NestedJoin(stg_Embarques, {"ID_Pedido"}, stg_Pedidos[[ID_Pedido], [ID_Cliente]], {"ID_Pedido"}, "P", JoinKind.Inner),
    EmbX   = Table.ExpandTableColumn(EmbCli, "P", {"ID_Cliente"}),
    PorCli = Table.Group(EmbX, {"ID_Cliente"}, {
                 {"Data_Primeiro_Embarque", each List.Min([Data_Embarque]), type nullable date},
                 {"Data_Ultimo_Embarque", each List.Max([Data_Embarque]), type nullable date}}),
    J3 = Table.NestedJoin(X2, {"ID_Cliente"}, PorCli, {"ID_Cliente"}, "H", JoinKind.LeftOuter),
    X3 = Table.ExpandTableColumn(J3, "H", {"Data_Primeiro_Embarque", "Data_Ultimo_Embarque"}),

    Dias = Table.AddColumn(X3, "Dias_Sem_Embarque", each
               if [Data_Ultimo_Embarque] = null then null else Duration.Days(DataCorte - [Data_Ultimo_Embarque]), Int64.Type),
    Situacao = Table.AddColumn(Dias, "Situacao_Comercial", each
               if [Status_Cadastro] = "Bloqueado" then "Bloqueado"
               else if [Data_Ultimo_Embarque] = null then "Sem compras"
               else if [Data_Primeiro_Embarque] >= Date.AddDays(DataCorte, -365) then "Novo (12m)"
               else if [Dias_Sem_Embarque] <= 120 then "Ativo"
               else if [Dias_Sem_Embarque] <= 365 then "Em risco"
               else "Inativo", type text),
    Nulos = Table.ReplaceValue(Situacao, null, "Não informado", Replacer.ReplaceValue, {"Regiao", "Pais", "Account_Manager"}),
    Final = Table.TransformColumnTypes(Nulos, {{"Pais", type text}, {"Regiao", type text}, {"Bloco_Economico", type text},
               {"Risco_Pais", Int64.Type}, {"Account_Manager", type text},
               {"Data_Primeiro_Embarque", type date}, {"Data_Ultimo_Embarque", type date}})
in
    Final
