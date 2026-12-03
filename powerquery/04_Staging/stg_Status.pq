// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Status — Estágios do pedido, ordem do funil e probabilidade.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Status"),
    Contrato = fnAplicarContrato(Origem, "Status")
in
    Contrato
