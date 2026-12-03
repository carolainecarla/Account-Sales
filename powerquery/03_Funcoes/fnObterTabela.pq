// fnObterTabela — ponto ÚNICO de acesso à fonte de dados.
// Devolve a tabela bruta de uma entidade do contrato, vinda do Excel ou do ERP.
// Trocar a origem = mudar parâmetros. Nenhuma outra consulta conhece a fonte.
//
// Exemplo: fnObterTabela("Pedidos")
let
    Funcao = (Entidade as text) as table =>
        let
            UsarERP =
                Text.Upper(pFonteDados) = "ERP"
                and List.Contains(
                    List.Transform(Text.Split(pEntidadesERP, ","), Text.Trim),
                    Entidade,
                    Comparer.OrdinalIgnoreCase
                ),

            DoERP = () =>
                let
                    Banco = Sql.Database(pERP_Servidor, pERP_Banco, [CreateNavigationProperties = false]),
                    View  = Banco{[Schema = pERP_Schema, Item = "vw_" & Entidade]}[Data]
                in
                    View,

            DoExcel = () =>
                let
                    Binario =
                        if Text.StartsWith(Text.Lower(pCaminhoArquivo), "http")
                        then Web.Contents(pCaminhoArquivo)
                        else File.Contents(pCaminhoArquivo),
                    Livro   = Excel.Workbook(Binario, null, true),
                    Linha   = Table.SelectRows(Livro, each [Kind] = "Table" and [Item] = "tbl_" & Entidade),
                    Tabela  =
                        if Table.IsEmpty(Linha)
                        then error Error.Record(
                            "Tabela não encontrada",
                            "A planilha não possui a tabela tbl_" & Entidade & ". Verifique a versão do arquivo.",
                            pCaminhoArquivo)
                        else Linha{0}[Data]
                in
                    Tabela,

            Resultado = if UsarERP then DoERP() else DoExcel()
        in
            Resultado,

    Documentacao = [
        Documentation.Name        = "fnObterTabela",
        Documentation.Description = "Lê a entidade do contrato de dados no Excel (tbl_<Entidade>) ou no ERP (<schema>.vw_<Entidade>), conforme pFonteDados e pEntidadesERP.",
        Documentation.Examples    = {[Description = "Pedidos", Code = "fnObterTabela(""Pedidos"")", Result = "Tabela bruta de pedidos"]}
    ]
in
    Value.ReplaceType(Funcao, Value.ReplaceMetadata(Value.Type(Funcao), Documentacao))
