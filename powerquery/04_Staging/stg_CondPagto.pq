// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_CondPagto — Condições de pagamento.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("CondPagto"),
    Contrato = fnAplicarContrato(Origem, "CondPagto")
in
    Contrato
