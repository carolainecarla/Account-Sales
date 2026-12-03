// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Clientes — Cadastro de importadores (contas). Uma linha por conta.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Clientes"),
    Contrato = fnAplicarContrato(Origem, "Clientes")
in
    Contrato
