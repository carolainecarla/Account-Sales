// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Cambio — Taxas médias mensais (BRL por unidade da moeda). Base para conversão USD/BRL.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Cambio"),
    Contrato = fnAplicarContrato(Origem, "Cambio")
in
    Contrato
