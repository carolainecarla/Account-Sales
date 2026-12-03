// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Parametros — Parâmetros globais lidos pelo Power Query (fonte de dados, data de corte, moeda).
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Parametros"),
    Contrato = fnAplicarContrato(Origem, "Parametros")
in
    Contrato
