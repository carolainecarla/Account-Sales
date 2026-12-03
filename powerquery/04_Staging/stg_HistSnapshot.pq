// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_HistSnapshot — Fotografia periódica da carteira (append-only). Gerada pela macro/Office Script 'GerarSnapshot'.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("HistSnapshot"),
    Contrato = fnAplicarContrato(Origem, "HistSnapshot")
in
    Contrato
