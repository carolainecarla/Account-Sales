// fnAplicarContrato — aplica o contrato de dados a uma tabela bruta:
//   1. falha com mensagem clara se faltar coluna do contrato (layout quebrado);
//   2. descarta colunas extras (ex.: Calc_* da planilha ou colunas a mais na view do ERP);
//   3. remove linhas totalmente vazias;
//   4. limpa textos (Trim/Clean, vazio -> null);
//   5. tipa as colunas; células com valor inválido viram null (e são apontadas pela qualidade de dados).
let
    Funcao = (Tabela as table, Entidade as text) as table =>
        let
            Esquema   = Record.Field(Contrato, Entidade),
            Colunas   = List.Transform(Esquema, each _{0}),
            Faltando  = List.Difference(Colunas, Table.ColumnNames(Tabela)),
            Validada  =
                if List.IsEmpty(Faltando) then Tabela
                else error Error.Record(
                    "Contrato de dados violado",
                    "Entidade " & Entidade & ": colunas ausentes na origem.",
                    Text.Combine(Faltando, ", ")),
            Selecao   = Table.SelectColumns(Validada, Colunas),
            SemVazias = Table.SelectRows(Selecao, each
                            not List.IsEmpty(List.RemoveMatchingItems(Record.FieldValues(_), {null, ""}))),
            ColTexto  = List.Transform(List.Select(Esquema, each _{1} = type text), each _{0}),
            Limpa     = Table.TransformColumns(
                            SemVazias,
                            List.Transform(ColTexto, (c) => {c, each
                                let t = if _ = null then null else Text.Trim(Text.Clean(Text.From(_)))
                                in if t = "" then null else t, type nullable text})),
            Tipada    = Table.TransformColumnTypes(Limpa, List.Transform(Esquema, each {_{0}, _{1}}), "pt-BR"),
            SemErros  = Table.ReplaceErrorValues(Tipada, List.Transform(Colunas, each {_, null}))
        in
            SemErros
in
    Funcao
