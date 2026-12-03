// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_Equipe — Account Managers. O e-mail é a chave da segurança em nível de linha (RLS) no Power BI.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("Equipe"),
    Contrato = fnAplicarContrato(Origem, "Equipe")
in
    Contrato
