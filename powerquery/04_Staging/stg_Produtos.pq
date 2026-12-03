// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Produtos — Cadastro de produtos exportáveis com NCM, unidade comercial e custo padrão.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Produtos"),
    Contrato = fnAplicarContrato(Origem, "Produtos")
in
    Contrato
