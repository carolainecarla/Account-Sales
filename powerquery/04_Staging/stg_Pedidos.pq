// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Pedidos — Cabeçalho do pedido de exportação — do pipeline (oportunidade/proposta) à liquidação.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Pedidos"),
    Contrato = fnAplicarContrato(Origem, "Pedidos")
in
    Contrato
