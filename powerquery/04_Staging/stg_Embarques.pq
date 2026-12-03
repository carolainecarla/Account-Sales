// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Embarques — Embarque físico e documentos (invoice, BL/AWB, DU-E). Gera a receita exportada na data de embarque.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Embarques"),
    Contrato = fnAplicarContrato(Origem, "Embarques")
in
    Contrato
