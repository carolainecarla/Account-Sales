// dProduto — produtos com família/linha (hierarquia Família › Linha › SKU) e NCM.
let
    Produtos = Table.Distinct(Table.SelectRows(stg_Produtos, each [SKU] <> null), {"SKU"}),
    Rotulo   = Table.AddColumn(Produtos, "Produto", each [SKU] & " · " & Text.BeforeDelimiter([Descricao], " — "), type text)
in
    Rotulo
