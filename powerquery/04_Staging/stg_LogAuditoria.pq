// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.
// stg_LogAuditoria — Trilha de auditoria campo a campo (append-only). Gravada pela macro de auditoria; nunca editar manualmente.
// Camada de staging: NÃO carregar no modelo (Habilitar carga = desligado).
let
    Origem   = fnObterTabela("LogAuditoria"),
    Contrato = fnAplicarContrato(Origem, "LogAuditoria")
in
    Contrato
