// dRegrasQualidade — catálogo das regras de qualidade de dados (mesmos códigos da aba CONTROLE).
#table(
    type table [Regra = text, Descricao = text, Tabela = text, Severidade = text, Ordem_Severidade = Int64.Type, Como_Corrigir = text],
    {
        {"DQ01", "Itens com SKU inexistente no cadastro",            "tbl_PedidoItens",  "Crítica", 1, "Corrigir o SKU ou cadastrar o produto."},
        {"DQ02", "Itens de pedido inexistente",                      "tbl_PedidoItens",  "Crítica", 1, "Cadastrar o cabeçalho do pedido antes dos itens."},
        {"DQ03", "Pedidos com cliente inexistente",                  "tbl_Pedidos",      "Crítica", 1, "Selecionar um ID_Cliente válido."},
        {"DQ04", "Pedidos sem nenhum item",                          "tbl_Pedidos",      "Alta",    2, "Incluir ao menos um item."},
        {"DQ05", "IDs de pedido duplicados",                         "tbl_Pedidos",      "Crítica", 1, "Renumerar o pedido duplicado."},
        {"DQ06", "Itens com preço unitário zerado ou negativo",      "tbl_PedidoItens",  "Alta",    2, "Informar o preço negociado."},
        {"DQ07", "Previsão de embarque anterior à data do pedido",   "tbl_Pedidos",      "Média",   3, "Ajustar Data_Prevista_Embarque."},
        {"DQ08", "Clientes sem Account Manager",                     "tbl_Clientes",     "Alta",    2, "Atribuir ID_AM (necessário para RLS)."},
        {"DQ09", "Embarques de pedido inexistente",                  "tbl_Embarques",    "Crítica", 1, "Corrigir o ID_Pedido do embarque."},
        {"DQ10", "Recebimentos de invoice inexistente",              "tbl_Recebimentos", "Alta",    2, "Corrigir o número da invoice."},
        {"DQ11", "Pedidos Embarcado/Liquidado sem embarque lançado", "tbl_Pedidos",      "Alta",    2, "Lançar o embarque em EMBARQUES."},
        {"DQ12", "Perdidos/Cancelados sem motivo",                   "tbl_Pedidos",      "Baixa",   4, "Informar Motivo_Perda."},
        {"DQ13", "Itens sem taxa de câmbio para conversão",          "tbl_Cambio",       "Alta",    2, "Cadastrar a taxa média do mês em CAMBIO."},
        {"DQ14", "Campos obrigatórios vazios ou com tipo inválido",  "(várias)",         "Alta",    2, "Preencher o campo conforme o DICIONARIO."}
    })
