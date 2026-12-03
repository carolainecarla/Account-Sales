// fMetas — metas mensais por Account Manager (grão mês x AM). Relaciona com dCalendario pelo 1º dia do mês.
let
    Base  = Table.SelectRows(stg_Metas, each [Ano] <> null and [Mes] <> null and [ID_AM] <> null),
    Data  = Table.AddColumn(Base, "Data_Mes", each #date([Ano], [Mes], 1), type date),
    Grupo = Table.Group(Data, {"Data_Mes", "ID_AM"}, {
                {"Meta_Receita_USD", each List.Sum([Meta_Receita_USD]), type number},
                {"Meta_Volume_t", each List.Sum([Meta_Volume_t]), type nullable number}})
in
    Grupo
