// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_PedidoItens — Itens (linhas) do pedido: produto, quantidade e preço na moeda do pedido.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("PedidoItens"),
    Contrato = fnAplicarContrato(Origem, "PedidoItens")
in
    Contrato
