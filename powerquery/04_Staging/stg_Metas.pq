// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Metas — Metas mensais de receita e volume por Account Manager.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Metas"),
    Contrato = fnAplicarContrato(Origem, "Metas")
in
    Contrato
