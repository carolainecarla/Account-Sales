// GERADO por scripts/build_powerquery.py a partir de scripts/modelo.py — não editar à mão.

// Esquema de cada entidade: {Coluna, Tipo M, Obrigatória}.
// O mesmo contrato vale para as tabelas tbl_<Entidade> (Excel) e as views ei.vw_<Entidade> (ERP).
[
    Pedidos = {
        {"ID_Pedido", type text, true},
        {"Num_PO_Cliente", type text, false},
        {"Data_Pedido", type date, true},
        {"ID_Cliente", type text, true},
        {"ID_AM", type text, true},
        {"Status", type text, true},
        {"Incoterm", type text, true},
        {"Moeda", type text, true},
        {"Cond_Pagto", type text, true},
        {"Modal", type text, true},
        {"Porto_Origem", type text, false},
        {"Porto_Destino", type text, false},
        {"Data_Prevista_Embarque", type date, true},
        {"Data_Prevista_Original", type date, false},
        {"Motivo_Perda", type text, false},
        {"Observacoes", type text, false},
        {"Criado_Por", type text, true},
        {"Criado_Em", type datetime, true},
        {"Alterado_Por", type text, false},
        {"Alterado_Em", type datetime, false},
        {"Versao", Int64.Type, false}
    },
    PedidoItens = {
        {"ID_Pedido", type text, true},
        {"Item", Int64.Type, true},
        {"SKU", type text, true},
        {"Quantidade", type number, true},
        {"Preco_Unitario", Currency.Type, true},
        {"Desconto_Pct", Percentage.Type, false},
        {"Lote_Producao", type text, false}
    },
    Embarques = {
        {"ID_Embarque", type text, true},
        {"ID_Pedido", type text, true},
        {"Num_Invoice", type text, true},
        {"Data_Embarque", type date, true},
        {"Data_Chegada_Prevista", type date, false},
        {"Data_Chegada", type date, false},
        {"Modal", type text, true},
        {"Porto_Origem", type text, false},
        {"Porto_Destino", type text, false},
        {"Num_BL", type text, false},
        {"Num_Container", type text, false},
        {"Num_DUE", type text, false},
        {"Valor_Mercadoria", Currency.Type, true},
        {"Valor_Frete", Currency.Type, false},
        {"Valor_Seguro", Currency.Type, false},
        {"Moeda", type text, true},
        {"Peso_Liquido_kg", type number, false}
    },
    Recebimentos = {
        {"ID_Recebimento", type text, true},
        {"Num_Invoice", type text, true},
        {"Data_Vencimento", type date, true},
        {"Data_Recebimento", type date, true},
        {"Valor_Recebido", Currency.Type, true},
        {"Moeda", type text, true},
        {"Taxa_Cambio_Contrato", type number, false},
        {"Num_Contrato_Cambio", type text, false},
        {"Banco", type text, false}
    },
    Clientes = {
        {"ID_Cliente", type text, true},
        {"Razao_Social", type text, true},
        {"Nome_Fantasia", type text, true},
        {"ISO_Pais", type text, true},
        {"Cidade", type text, false},
        {"Segmento", type text, true},
        {"Canal", type text, true},
        {"Classe_ABC", type text, true},
        {"ID_AM", type text, true},
        {"Moeda_Padrao", type text, true},
        {"Incoterm_Padrao", type text, true},
        {"Cond_Pagto_Padrao", type text, true},
        {"Limite_Credito_USD", Currency.Type, false},
        {"Data_Inicio_Relacionamento", type date, false},
        {"Status_Cadastro", type text, true}
    },
    Produtos = {
        {"SKU", type text, true},
        {"Descricao", type text, true},
        {"Familia", type text, true},
        {"Linha", type text, true},
        {"NCM", type text, true},
        {"Unidade", type text, true},
        {"Kg_por_Unidade", type number, true},
        {"Preco_Lista_USD", Currency.Type, false},
        {"Custo_Padrao_USD", Currency.Type, false}
    },
    Equipe = {
        {"ID_AM", type text, true},
        {"Nome", type text, true},
        {"Email", type text, true},
        {"Regiao_Responsavel", type text, true},
        {"Cargo", type text, false}
    },
    Metas = {
        {"Ano", Int64.Type, true},
        {"Mes", Int64.Type, true},
        {"ID_AM", type text, true},
        {"Meta_Receita_USD", Currency.Type, true},
        {"Meta_Volume_t", type number, false}
    },
    Cambio = {
        {"Mes_Referencia", type date, true},
        {"Moeda", type text, true},
        {"Taxa_BRL", type number, true},
        {"Fonte", type text, false}
    },
    Paises = {
        {"ISO_Pais", type text, true},
        {"Pais", type text, true},
        {"Regiao", type text, true},
        {"Bloco_Economico", type text, false},
        {"Risco_Pais", Int64.Type, false},
        {"Porto_Padrao", type text, false}
    },
    Status = {
        {"Status", type text, true},
        {"Ordem", Int64.Type, true},
        {"Probabilidade", Percentage.Type, true},
        {"Grupo", type text, true},
        {"Descricao", type text, false}
    },
    Incoterms = {
        {"Incoterm", type text, true},
        {"Descricao", type text, true},
        {"Frete_Por", type text, true},
        {"Seguro_Por", type text, true}
    },
    Moedas = {
        {"Moeda", type text, true},
        {"Descricao", type text, true}
    },
    Modais = {
        {"Modal", type text, true}
    },
    CondPagto = {
        {"Cond_Pagto", type text, true},
        {"Descricao", type text, true},
        {"Dias", Int64.Type, true},
        {"Instrumento", type text, true}
    },
    Familias = {
        {"Familia", type text, true},
        {"Descricao", type text, false}
    },
    Canais = {
        {"Canal", type text, true}
    },
    Segmentos = {
        {"Segmento", type text, true}
    },
    Regioes = {
        {"Regiao", type text, true}
    },
    MotivosPerda = {
        {"Motivo_Perda", type text, true}
    },
    StatusCadastro = {
        {"Status_Cadastro", type text, true}
    },
    ABC = {
        {"Classe_ABC", type text, true}
    },
    Parametros = {
        {"Parametro", type text, true},
        {"Valor", type any, true},
        {"Descricao", type text, false}
    },
    HistSnapshot = {
        {"Data_Snapshot", type date, true},
        {"ID_Pedido", type text, true},
        {"ID_Cliente", type text, true},
        {"ID_AM", type text, true},
        {"Status", type text, true},
        {"Data_Prevista_Embarque", type date, false},
        {"Valor_Total", Currency.Type, false},
        {"Moeda", type text, false}
    },
    LogAuditoria = {
        {"ID_Log", type text, true},
        {"Data_Hora", type datetime, true},
        {"Usuario", type text, true},
        {"Tabela", type text, true},
        {"Chave_Registro", type text, true},
        {"Campo", type text, true},
        {"Valor_Anterior", type text, false},
        {"Valor_Novo", type text, false},
        {"Origem", type text, true}
    }
]
