// dAccountManager — equipe comercial. A coluna Email alimenta a segurança em nível de linha (RLS).
let
    Equipe = Table.Distinct(Table.SelectRows(stg_Equipe, each [ID_AM] <> null), {"ID_AM"}),
    Email  = Table.TransformColumns(Equipe, {{"Email", Text.Lower, type text}})
in
    Email
