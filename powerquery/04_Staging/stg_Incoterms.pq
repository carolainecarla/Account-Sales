// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Incoterms — Incoterms 2020 e responsabilidade por frete e seguro.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Incoterms"),
    Contrato = fnAplicarContrato(Origem, "Incoterms")
in
    Contrato
