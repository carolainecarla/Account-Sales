// Parâmetro — entidades que passam a vir do ERP quando pFonteDados = "ERP" (separadas por vírgula).
// Permite migração em ondas: o que não estiver listado continua vindo da planilha
// (ex.: Metas, Equipe, Status e Parametros normalmente permanecem no Excel).
"Pedidos,PedidoItens,Embarques,Recebimentos,Clientes,Produtos,Cambio,Paises" meta [IsParameterQuery = true, Type = "Text", IsParameterQueryRequired = true]
