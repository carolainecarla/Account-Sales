// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Recebimentos — Liquidação das invoices (contrato de câmbio). Invoice sem recebimento = título em aberto.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Recebimentos"),
    Contrato = fnAplicarContrato(Origem, "Recebimentos")
in
    Contrato
