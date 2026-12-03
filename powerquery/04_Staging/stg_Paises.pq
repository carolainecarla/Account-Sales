// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Paises — Países de destino com região comercial, bloco econômico e risco.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Paises"),
    Contrato = fnAplicarContrato(Origem, "Paises")
in
    Contrato
