"""
Gerador de dados de exemplo — Export Intelligence Account Sales.

Produz um conjunto FICTÍCIO, coerente e determinístico (seed fixa) para
todas as tabelas do modelo. É a única fonte dos dados de demonstração:
a planilha (build_workbook.py) e o protótipo do painel (build_dashboard.py)
leem daqui, então os números batem entre as duas saídas.

Nenhum nome de empresa ou pessoa corresponde a entidades reais.
"""
from __future__ import annotations

import math
import random
from collections import OrderedDict
from datetime import date, datetime, timedelta

SEED = 20261203
HOJE = date(2026, 12, 3)          # data de corte da demonstração
INICIO = date(2025, 1, 1)

rng = random.Random(SEED)

# ---------------------------------------------------------------------------
# Listas de domínio (tabelas de apoio / validação)
# ---------------------------------------------------------------------------
STATUS = [
    # Status, Ordem, Probabilidade, Grupo, Descricao
    ("Oportunidade", 1, 0.10, "Pipeline", "Demanda identificada, sem proposta formal"),
    ("Proposta", 2, 0.35, "Pipeline", "Proposta comercial enviada ao importador"),
    ("Confirmado", 3, 1.00, "Carteira", "Pedido/PO confirmado, aguardando produção"),
    ("Em Produção", 4, 1.00, "Carteira", "Pedido em produção ou separação"),
    ("Embarcado", 5, 1.00, "Realizado", "Mercadoria embarcada, invoice emitida"),
    ("Liquidado", 6, 1.00, "Realizado", "Invoice recebida e câmbio liquidado"),
    ("Cancelado", 7, 0.00, "Perdido", "Pedido confirmado e depois cancelado"),
    ("Perdido", 8, 0.00, "Perdido", "Proposta não convertida"),
]

INCOTERMS = [
    ("EXW", "Ex Works", "Importador", "Importador"),
    ("FCA", "Free Carrier", "Importador", "Importador"),
    ("FOB", "Free on Board", "Importador", "Importador"),
    ("CFR", "Cost and Freight", "Exportador", "Importador"),
    ("CIF", "Cost, Insurance and Freight", "Exportador", "Exportador"),
    ("DAP", "Delivered at Place", "Exportador", "Exportador"),
]

MOEDAS = [("USD", "Dólar americano"), ("EUR", "Euro"), ("BRL", "Real")]

MODAIS = [("Marítimo",), ("Aéreo",), ("Rodoviário",)]

COND_PAGTO = [
    # Codigo, Descricao, Dias, Instrumento
    ("ANT", "Pagamento antecipado", 0, "Remessa"),
    ("CAD", "Cash against documents", 0, "Cobrança documentária"),
    ("D30", "30 dias da data do BL", 30, "Cobrança"),
    ("D60", "60 dias da data do BL", 60, "Cobrança"),
    ("D90", "90 dias da data do BL", 90, "Cobrança"),
    ("LC60", "Carta de crédito 60 dias", 60, "Carta de crédito"),
]

CANAIS = [("Direto",), ("Distribuidor",), ("Trading",)]
SEGMENTOS = [("Indústria de alimentos",), ("Varejo",), ("Food service",), ("Bebidas",), ("Cosméticos",)]

PAISES = [
    # ISO2, Pais, Regiao, Bloco, Risco_Pais (1-5), Porto_Destino_Padrao
    ("US", "Estados Unidos", "América do Norte", "USMCA", 1, "Savannah"),
    ("CA", "Canadá", "América do Norte", "USMCA", 1, "Montreal"),
    ("MX", "México", "América do Norte", "USMCA", 2, "Veracruz"),
    ("AR", "Argentina", "América do Sul", "Mercosul", 4, "Buenos Aires"),
    ("CL", "Chile", "América do Sul", "Aliança do Pacífico", 2, "San Antonio"),
    ("CO", "Colômbia", "América do Sul", "Aliança do Pacífico", 3, "Cartagena"),
    ("PE", "Peru", "América do Sul", "Aliança do Pacífico", 3, "Callao"),
    ("UY", "Uruguai", "América do Sul", "Mercosul", 2, "Montevidéu"),
    ("DE", "Alemanha", "Europa", "União Europeia", 1, "Hamburgo"),
    ("NL", "Países Baixos", "Europa", "União Europeia", 1, "Roterdã"),
    ("ES", "Espanha", "Europa", "União Europeia", 1, "Valência"),
    ("IT", "Itália", "Europa", "União Europeia", 2, "Gênova"),
    ("BE", "Bélgica", "Europa", "União Europeia", 1, "Antuérpia"),
    ("GB", "Reino Unido", "Europa", "Outros", 1, "Felixstowe"),
    ("CN", "China", "Ásia-Pacífico", "Outros", 2, "Xangai"),
    ("JP", "Japão", "Ásia-Pacífico", "Outros", 1, "Yokohama"),
    ("KR", "Coreia do Sul", "Ásia-Pacífico", "Outros", 1, "Busan"),
    ("AU", "Austrália", "Ásia-Pacífico", "Outros", 1, "Melbourne"),
    ("AE", "Emirados Árabes", "Oriente Médio & África", "Outros", 2, "Jebel Ali"),
    ("SA", "Arábia Saudita", "Oriente Médio & África", "Outros", 2, "Jeddah"),
    ("ZA", "África do Sul", "Oriente Médio & África", "Outros", 3, "Durban"),
]
PAIS_IDX = {p[0]: p for p in PAISES}
PORTOS_ORIGEM = ["Santos", "Paranaguá", "Itajaí", "Rio Grande"]

EQUIPE = [
    # ID_AM, Nome, Email, Regiao_Responsavel, Cargo
    ("AM01", "Marina Coutinho", "marina.coutinho@exportintel.example", "América do Norte", "Key Account Manager"),
    ("AM02", "Rafael Antunes", "rafael.antunes@exportintel.example", "Europa", "Key Account Manager"),
    ("AM03", "Juliana Prado", "juliana.prado@exportintel.example", "Europa", "Account Manager"),
    ("AM04", "Diego Albuquerque", "diego.albuquerque@exportintel.example", "América do Sul", "Account Manager"),
    ("AM05", "Helena Siqueira", "helena.siqueira@exportintel.example", "Ásia-Pacífico", "Key Account Manager"),
    ("AM06", "Tiago Moreira", "tiago.moreira@exportintel.example", "Oriente Médio & África", "Account Manager"),
]
AM_POR_REGIAO = {
    "América do Norte": ["AM01"],
    "Europa": ["AM02", "AM03"],
    "América do Sul": ["AM04"],
    "Ásia-Pacífico": ["AM05"],
    "Oriente Médio & África": ["AM06"],
}

PRODUTOS = [
    # SKU, Descricao, Familia, Linha, NCM, Unidade, Kg_por_Unidade, Preco_Lista_USD, Custo_Padrao_USD
    ("CAF-001", "Café verde arábica tipo 2 — saca 60 kg", "Café", "Café verde", "0901.11.10", "SC", 60, 312.0, 228.0),
    ("CAF-002", "Café verde arábica especial 84+ — saca 60 kg", "Café", "Café verde", "0901.11.10", "SC", 60, 468.0, 318.0),
    ("CAF-003", "Café verde conilon — saca 60 kg", "Café", "Café verde", "0901.11.10", "SC", 60, 228.0, 171.0),
    ("CAF-004", "Café torrado em grão — fardo 10 kg", "Café", "Café industrializado", "0901.21.00", "FD", 10, 98.0, 61.0),
    ("CAF-005", "Café solúvel spray dried — caixa 25 kg", "Café", "Café industrializado", "2101.11.10", "CX", 25, 365.0, 248.0),
    ("CAC-001", "Manteiga de cacau desodorizada — caixa 25 kg", "Cacau", "Derivados de cacau", "1804.00.11", "CX", 25, 205.0, 151.0),
    ("CAC-002", "Cacau em pó alcalino 10/12 — saco 25 kg", "Cacau", "Derivados de cacau", "1805.00.00", "SC", 25, 118.0, 83.0),
    ("CAC-003", "Liquor de cacau — caixa 25 kg", "Cacau", "Derivados de cacau", "1803.10.00", "CX", 25, 162.0, 120.0),
    ("SUC-001", "Suco de laranja concentrado congelado 66 °Brix — tambor 260 kg", "Sucos", "Concentrados", "2009.11.00", "TB", 260, 905.0, 655.0),
    ("SUC-002", "Suco de maracujá concentrado 50 °Brix — tambor 250 kg", "Sucos", "Concentrados", "2009.89.90", "TB", 250, 1260.0, 860.0),
    ("SUC-003", "Polpa de açaí pasteurizada — caixa 20 kg", "Sucos", "Polpas", "2008.99.00", "CX", 20, 92.0, 61.0),
    ("OLE-001", "Óleo de soja refinado — flexitank 22 t", "Óleos", "Óleos vegetais", "1507.90.11", "FLX", 22000, 25740.0, 21120.0),
    ("OLE-002", "Óleo de palma refinado — tambor 190 kg", "Óleos", "Óleos vegetais", "1511.90.00", "TB", 190, 232.0, 186.0),
    ("OLE-003", "Óleo essencial de laranja — tambor 180 kg", "Óleos", "Óleos essenciais", "3301.12.10", "TB", 180, 1150.0, 742.0),
    ("PRO-001", "Proteína isolada de soja 90% — saco 20 kg", "Proteínas", "Proteínas vegetais", "3504.00.90", "SC", 20, 96.0, 68.0),
    ("PRO-002", "Proteína texturizada de soja — saco 20 kg", "Proteínas", "Proteínas vegetais", "2106.10.00", "SC", 20, 42.0, 29.0),
    ("PRO-003", "Proteína de ervilha 80% — saco 20 kg", "Proteínas", "Proteínas vegetais", "3504.00.90", "SC", 20, 104.0, 75.0),
]
SKU_IDX = {p[0]: p for p in PRODUTOS}

# afinidade região -> famílias (peso)
AFINIDADE = {
    "América do Norte": {"Café": 5, "Sucos": 4, "Cacau": 2, "Óleos": 1, "Proteínas": 3},
    "Europa": {"Café": 5, "Sucos": 4, "Cacau": 4, "Óleos": 2, "Proteínas": 2},
    "América do Sul": {"Café": 1, "Sucos": 1, "Cacau": 3, "Óleos": 4, "Proteínas": 3},
    "Ásia-Pacífico": {"Café": 4, "Sucos": 2, "Cacau": 2, "Óleos": 3, "Proteínas": 4},
    "Oriente Médio & África": {"Café": 2, "Sucos": 3, "Cacau": 1, "Óleos": 5, "Proteínas": 2},
}

# ---------------------------------------------------------------------------
# Clientes (importadores) — nomes sintéticos combinados
# ---------------------------------------------------------------------------
_PREF = ["Aurora", "Meridian", "Northgate", "Solvia", "Bluecrest", "Verdana", "Ostra", "Kestrel",
         "Lumen", "Pampas", "Harbor", "Cardinal", "Tessera", "Altamar", "Quarzo", "Brisa",
         "Orion", "Sakura", "Delta Sul", "Oasis", "Monsoon", "Linden", "Corvo", "Atalaia"]
_SUF = ["Foods", "Ingredients", "Trading", "Commodities", "Imports", "Provisions", "Naturals", "Supply"]
_TIPO = {"US": "LLC", "CA": "Inc.", "MX": "S.A. de C.V.", "AR": "S.R.L.", "CL": "SpA", "CO": "S.A.S.",
         "PE": "S.A.C.", "UY": "S.A.", "DE": "GmbH", "NL": "B.V.", "ES": "S.L.", "IT": "S.r.l.",
         "BE": "BV", "GB": "Ltd", "CN": "Co., Ltd.", "JP": "K.K.", "KR": "Co., Ltd.", "AU": "Pty Ltd",
         "AE": "FZE", "SA": "LLC", "ZA": "(Pty) Ltd"}

# quantos clientes por país (peso comercial)
CLIENTES_POR_PAIS = {"US": 5, "CA": 2, "MX": 2, "AR": 2, "CL": 2, "CO": 1, "PE": 1, "UY": 1, "DE": 4,
                     "NL": 3, "ES": 2, "IT": 2, "BE": 2, "GB": 2, "CN": 3, "JP": 2, "KR": 2, "AU": 1,
                     "AE": 2, "SA": 1, "ZA": 1}


def _gerar_clientes():
    usados = set()
    clientes = []
    n = 1
    for iso, qtd in CLIENTES_POR_PAIS.items():
        pais = PAIS_IDX[iso]
        regiao = pais[2]
        for _ in range(qtd):
            while True:
                nome = f"{rng.choice(_PREF)} {rng.choice(_SUF)}"
                if nome not in usados:
                    usados.add(nome)
                    break
            ams = AM_POR_REGIAO[regiao]
            am = ams[(n - 1) % len(ams)]
            moeda = "EUR" if (pais[3] == "União Europeia" and rng.random() < 0.55) else "USD"
            incoterm = rng.choices(["FOB", "CFR", "CIF", "FCA", "DAP"], [5, 3, 3, 1, 1])[0]
            if regiao == "América do Sul":
                incoterm = rng.choice(["FCA", "CFR", "DAP"])
            cond = rng.choices(["ANT", "CAD", "D30", "D60", "D90", "LC60"],
                               [1, 3, 3, 3, 1, 1] if pais[4] <= 2 else [3, 3, 1, 1, 0, 3])[0]
            porte = rng.choices(["A", "B", "C"], [2, 4, 4])[0]
            # data de início do relacionamento: maioria antiga, alguns novos em 2025/2026
            if rng.random() < 0.18:
                inicio = INICIO + timedelta(days=rng.randint(60, 640))
            else:
                inicio = date(rng.randint(2014, 2024), rng.randint(1, 12), rng.randint(1, 28))
            limite = {"A": 2_500_000, "B": 1_200_000, "C": 500_000}[porte]
            clientes.append(OrderedDict(
                ID_Cliente=f"CLI{n:04d}",
                Razao_Social=f"{nome} {_TIPO[iso]}",
                Nome_Fantasia=nome,
                ISO_Pais=iso,
                Cidade=pais[5],
                Segmento=rng.choice([s[0] for s in SEGMENTOS]),
                Canal=rng.choices(["Direto", "Distribuidor", "Trading"], [6, 3, 1])[0],
                Classe_ABC=porte,
                ID_AM=am,
                Moeda_Padrao=moeda,
                Incoterm_Padrao=incoterm,
                Cond_Pagto_Padrao=cond,
                Limite_Credito_USD=limite,
                Data_Inicio_Relacionamento=inicio,
                Status_Cadastro="Ativo",
            ))
            n += 1
    # 2 clientes inativos (sem compra recente) para a análise de churn
    clientes[7]["Status_Cadastro"] = "Inativo"
    clientes[29]["Status_Cadastro"] = "Inativo"
    return clientes


CLIENTES = _gerar_clientes()
CLI_IDX = {c["ID_Cliente"]: c for c in CLIENTES}

# ---------------------------------------------------------------------------
# Câmbio médio mensal (BRL por unidade da moeda) — trajetória sintética
# ---------------------------------------------------------------------------

def _meses(inicio: date, fim: date):
    y, m = inicio.year, inicio.month
    while (y, m) <= (fim.year, fim.month):
        yield date(y, m, 1)
        m += 1
        if m == 13:
            y, m = y + 1, 1


CAMBIO = []
_usd = 5.92
for i, mes in enumerate(_meses(date(2024, 12, 1), date(2027, 3, 1))):
    _usd = _usd + rng.uniform(-0.11, 0.09) + 0.05 * math.sin(i / 3)
    _usd = min(max(_usd, 5.05), 6.25)
    eur_usd = 1.04 + 0.06 * math.sin(i / 7) + rng.uniform(-0.012, 0.012)
    CAMBIO.append(OrderedDict(Mes_Referencia=mes, Moeda="USD", Taxa_BRL=round(_usd, 4), Fonte="PTAX média mensal (simulada)"))
    CAMBIO.append(OrderedDict(Mes_Referencia=mes, Moeda="EUR", Taxa_BRL=round(_usd * eur_usd, 4), Fonte="PTAX média mensal (simulada)"))
_CAMBIO_IDX = {(c["Mes_Referencia"], c["Moeda"]): c["Taxa_BRL"] for c in CAMBIO}


def taxa_brl(moeda: str, d: date) -> float:
    if moeda == "BRL":
        return 1.0
    return _CAMBIO_IDX[(date(d.year, d.month, 1), moeda)]


def para_usd(valor: float, moeda: str, d: date) -> float:
    return valor * taxa_brl(moeda, d) / taxa_brl("USD", d)


# ---------------------------------------------------------------------------
# Pedidos, itens, embarques, recebimentos
# ---------------------------------------------------------------------------
USUARIOS = ["marina.coutinho", "rafael.antunes", "juliana.prado", "diego.albuquerque",
            "helena.siqueira", "tiago.moreira", "patricia.lemos", "bruno.taveira"]
USUARIO_AM = {e[0]: e[2].split("@")[0] for e in EQUIPE}
BACKOFFICE = ["patricia.lemos", "bruno.taveira"]  # comex / back-office


def _sazonal(d: date) -> float:
    # pico no 2º semestre (safra café/laranja), crescimento ~9% a.a.
    return (1 + 0.22 * math.sin((d.month - 4) / 12 * 2 * math.pi)) * (1 + 0.09 * (d.year - 2025 + d.month / 12))


PEDIDOS, ITENS, EMBARQUES, RECEBIMENTOS = [], [], [], []
LINHA_TEMPO = {}  # ID_Pedido -> dict de datas de cada estágio (para snapshots)


def _dt(d: date, h: int = 9) -> datetime:
    return datetime(d.year, d.month, d.day, h, rng.randint(0, 59), rng.randint(0, 59))


def _gerar_movimento():
    seq_ped = 1
    seq_emb = 1
    seq_inv = 1
    seq_rec = 1
    dia = INICIO
    fim_pipeline = HOJE + timedelta(days=120)
    ativos = [c for c in CLIENTES]
    while dia <= fim_pipeline:
        if dia.weekday() < 5:
            futuro = dia > HOJE
            # intensidade: pedidos/dia útil ~2,0 com sazonalidade; futuro = só pipeline
            lam = 1.55 * _sazonal(dia) * (0.45 if futuro else 1.0)
            n = sum(1 for _ in range(6) if rng.random() < lam / 6)
            for _ in range(n):
                peso = []
                for c in ativos:
                    w = {"A": 6, "B": 3, "C": 1.3}[c["Classe_ABC"]]
                    if c["Data_Inicio_Relacionamento"] > dia:
                        w = 0
                    if c["Status_Cadastro"] == "Inativo" and dia > date(2025, 6, 30):
                        w = 0
                    peso.append(w)
                cli = rng.choices(ativos, peso)[0]
                _criar_pedido(cli, dia, futuro, seq_ped)
                seq_ped += 1
        dia += timedelta(days=1)

    # embarques / recebimentos a partir da linha do tempo
    for p in PEDIDOS:
        lt = LINHA_TEMPO[p["ID_Pedido"]]
        if lt.get("embarque") is None:
            continue
        itens = [i for i in ITENS if i["ID_Pedido"] == p["ID_Pedido"]]
        valor = sum(i["Quantidade"] * i["Preco_Unitario"] * (1 - i["Desconto_Pct"]) for i in itens)
        kg = sum(i["Quantidade"] * SKU_IDX[i["SKU"]][6] for i in itens)
        frete = seguro = 0.0
        if p["Incoterm"] in ("CFR", "CIF", "DAP"):
            frete = round(kg / 1000 * rng.uniform(55, 120) * (1.9 if p["Modal"] == "Aéreo" else 1), 2)
            if p["Moeda"] == "EUR":
                frete = round(frete / 1.08, 2)
        if p["Incoterm"] in ("CIF", "DAP"):
            seguro = round(valor * 0.0018, 2)
        transit = {"Marítimo": rng.randint(18, 42), "Aéreo": rng.randint(2, 5), "Rodoviário": rng.randint(4, 9)}[p["Modal"]]
        d_emb = lt["embarque"]
        chegada_prev = d_emb + timedelta(days=transit)
        chegada = chegada_prev + timedelta(days=rng.choice([0, 0, 0, 1, 2, 3, 5, -1])) if chegada_prev <= HOJE else None
        inv = f"INV-{d_emb.year}-{seq_inv:05d}"
        seq_inv += 1
        container = rng.choice(["MSKU", "MSCU", "HLXU", "CMAU", "TGHU"]) + f"{rng.randint(1000000, 9999999)}" if p["Modal"] == "Marítimo" else ""
        EMBARQUES.append(OrderedDict(
            ID_Embarque=f"EMB{seq_emb:05d}",
            ID_Pedido=p["ID_Pedido"],
            Num_Invoice=inv,
            Data_Embarque=d_emb,
            Data_Chegada_Prevista=chegada_prev,
            Data_Chegada=chegada,
            Modal=p["Modal"],
            Porto_Origem=p["Porto_Origem"],
            Porto_Destino=p["Porto_Destino"],
            Num_BL=(f"BL{d_emb.strftime('%y%m')}{rng.randint(10000, 99999)}" if p["Modal"] != "Aéreo" else f"AWB{rng.randint(1000000, 9999999)}"),
            Num_Container=container,
            Num_DUE=f"{d_emb.strftime('%y')}BR{rng.randint(100000000, 999999999)}",
            Valor_Mercadoria=round(valor, 2),
            Valor_Frete=frete,
            Valor_Seguro=seguro,
            Moeda=p["Moeda"],
            Peso_Liquido_kg=round(kg, 1),
        ))
        seq_emb += 1
        total_inv = round(valor + frete + seguro, 2)
        dias = [c for c in COND_PAGTO if c[0] == p["Cond_Pagto"]][0][2]
        venc = d_emb + timedelta(days=dias) if p["Cond_Pagto"] != "ANT" else p["Data_Pedido"] + timedelta(days=10)
        receb = lt.get("liquidacao")
        if receb is not None:
            RECEBIMENTOS.append(OrderedDict(
                ID_Recebimento=f"REC{seq_rec:05d}",
                Num_Invoice=inv,
                Data_Vencimento=venc,
                Data_Recebimento=receb,
                Valor_Recebido=total_inv,
                Moeda=p["Moeda"],
                Taxa_Cambio_Contrato=round(taxa_brl(p["Moeda"], receb) * rng.uniform(0.992, 1.008), 4),
                Num_Contrato_Cambio=f"CC{receb.strftime('%y%m')}{rng.randint(100000, 999999)}",
                Banco=rng.choice(["Banco Alfa", "Banco Atlântico", "Banco Cerrado"]),
            ))
            seq_rec += 1
        lt["vencimento"] = venc
        lt["valor_invoice"] = total_inv


def _criar_pedido(cli, d_ped: date, futuro: bool, seq: int):
    pais = PAIS_IDX[cli["ISO_Pais"]]
    regiao = pais[2]
    idp = f"PED{d_ped.year % 100:02d}{seq:05d}"
    moeda = cli["Moeda_Padrao"]
    modal = "Marítimo"
    if regiao == "América do Sul" and cli["ISO_Pais"] in ("AR", "UY", "CL") and rng.random() < 0.45:
        modal = "Rodoviário"
    elif rng.random() < 0.05:
        modal = "Aéreo"
    prazo_prod = rng.randint(18, 45)
    prev_emb = d_ped + timedelta(days=prazo_prod)

    # ---- linha do tempo (status ao longo do tempo) ----
    lt = {"criacao": d_ped}
    destino_final = None
    r = rng.random()
    if futuro:
        destino_final = "pipeline"
    if destino_final is None:
        # Todo pedido nasce como oportunidade/proposta; 70% convertem
        if r < 0.15:
            destino_final = "perdido"
        elif r < 0.19:
            destino_final = "cancelado"
        else:
            destino_final = "embarque"
    d_prop = d_ped - timedelta(days=rng.randint(8, 25))
    lt["oportunidade"] = d_prop - timedelta(days=rng.randint(5, 20))
    lt["proposta"] = d_prop
    if destino_final == "perdido":
        lt["perdido"] = d_ped
    elif destino_final == "pipeline":
        # pipeline: Data_Pedido = data prevista de fechamento; registro já existe hoje
        lt["oportunidade"] = HOJE - timedelta(days=rng.randint(0, 45))
        lt["proposta"] = None if rng.random() < 0.45 else min(HOJE, lt["oportunidade"] + timedelta(days=rng.randint(2, 20)))
    else:
        lt["confirmado"] = d_ped
        lt["producao"] = d_ped + timedelta(days=rng.randint(6, 16))
        if destino_final == "cancelado":
            lt["cancelado"] = d_ped + timedelta(days=rng.randint(5, 30))
        else:
            atraso = rng.choices([0, rng.randint(-6, -1), rng.randint(1, 6), rng.randint(7, 25)], [55, 22, 13, 10])[0]
            d_emb = prev_emb + timedelta(days=atraso)
            # metade dos atrasos ainda não embarcados fica sem reprogramação -> carteira atrasada
            if atraso > 6 and not (d_emb > HOJE and seq % 2 == 0):
                lt["reprogramacao"] = (d_ped + timedelta(days=rng.randint(8, max(9, prazo_prod - 2))), d_emb)
            if d_emb <= HOJE:
                lt["embarque"] = d_emb
                dias = [c for c in COND_PAGTO if c[0] == cli["Cond_Pagto_Padrao"]][0][2]
                venc = d_emb + timedelta(days=dias)
                atraso_pg = rng.choices([0, rng.randint(1, 15), rng.randint(16, 45), rng.randint(46, 120)], [70, 18, 8, 4])[0]
                d_rec = venc + timedelta(days=atraso_pg - rng.randint(0, 3))
                if cli["Cond_Pagto_Padrao"] == "ANT":
                    d_rec = d_emb - timedelta(days=rng.randint(1, 5))
                # inadimplência deliberada (~4% dos embarques desde mai/2026) para popular o aging
                inadimplente = d_emb >= date(2026, 5, 1) and seq % 23 == 0
                if d_rec <= HOJE and not inadimplente:
                    lt["liquidacao"] = max(d_rec, d_emb) if cli["Cond_Pagto_Padrao"] != "ANT" else d_emb
    LINHA_TEMPO[idp] = lt

    status = status_em(lt, HOJE)
    data_pedido = d_ped
    criado_por = USUARIO_AM[cli["ID_AM"]]
    prev_atual = lt["reprogramacao"][1] if "reprogramacao" in lt else prev_emb
    if status in ("Oportunidade", "Proposta"):
        prev_atual = d_ped + timedelta(days=prazo_prod + 15)
    alterado_em = max([v for v in lt.values() if isinstance(v, date) and v <= HOJE] or [d_ped])
    PEDIDOS.append(OrderedDict(
        ID_Pedido=idp,
        Num_PO_Cliente=(f"PO-{rng.randint(10000, 99999)}" if status not in ("Oportunidade", "Proposta", "Perdido") else ""),
        Data_Pedido=data_pedido,
        ID_Cliente=cli["ID_Cliente"],
        ID_AM=cli["ID_AM"],
        Status=status,
        Incoterm=cli["Incoterm_Padrao"],
        Moeda=moeda,
        Cond_Pagto=cli["Cond_Pagto_Padrao"],
        Modal=modal,
        Porto_Origem=rng.choice(PORTOS_ORIGEM) if modal != "Rodoviário" else "Uruguaiana",
        Porto_Destino=pais[5],
        Data_Prevista_Embarque=prev_atual,
        Data_Prevista_Original=prev_emb,
        Motivo_Perda=(rng.choice(["Preço", "Prazo de entrega", "Concorrente local", "Especificação técnica"]) if status in ("Perdido", "Cancelado") else ""),
        Observacoes="",
        Criado_Por=criado_por,
        Criado_Em=_dt(min(d_ped, HOJE) if status not in ("Oportunidade", "Proposta") else lt["oportunidade"] if lt["oportunidade"] <= HOJE else HOJE),
        Alterado_Por=rng.choice(BACKOFFICE) if status in ("Embarcado", "Liquidado") else criado_por,
        Alterado_Em=_dt(alterado_em, 15),
        Versao=1 + sum(1 for k in ("proposta", "confirmado", "producao", "embarque", "liquidacao", "cancelado", "perdido", "reprogramacao")
                       if lt.get(k) is not None and (isinstance(lt[k], tuple) or lt[k] <= HOJE)),
    ))

    # ---- itens ----
    fam_peso = AFINIDADE[regiao]
    familias = list(fam_peso)
    n_itens = rng.choices([1, 2, 3], [60, 30, 10])[0]
    escolhidos = set()
    for k in range(1, n_itens + 1):
        fam = rng.choices(familias, [fam_peso[f] for f in familias])[0]
        candidatos = [p for p in PRODUTOS if p[2] == fam and p[0] not in escolhidos]
        if not candidatos:
            continue
        prod = rng.choice(candidatos)
        escolhidos.add(prod[0])
        kg_un = prod[6]
        # meta ~ 8 a 24 t por item (um container), flexitank = 1 un
        alvo_kg = rng.uniform(8000, 24000) * {"A": 1.25, "B": 1.0, "C": 0.7}[cli["Classe_ABC"]] / n_itens ** 0.4
        qtd = max(1, round(alvo_kg / kg_un))
        if prod[5] == "FLX":
            qtd = rng.randint(1, 2)
        preco_usd = prod[7] * rng.uniform(0.93, 1.08) * (1 + 0.045 * (d_ped.year - 2025))
        preco = preco_usd if moeda == "USD" else preco_usd / (taxa_brl("EUR", d_ped) / taxa_brl("USD", d_ped))
        desconto = rng.choices([0, 0.02, 0.03, 0.05], [70, 15, 10, 5])[0]
        ITENS.append(OrderedDict(
            ID_Pedido=idp,
            Item=k,
            SKU=prod[0],
            Quantidade=qtd,
            Preco_Unitario=round(preco, 2),
            Desconto_Pct=desconto,
            Lote_Producao=(f"L{d_ped.strftime('%y%m')}-{rng.randint(100, 999)}" if status not in ("Oportunidade", "Proposta", "Perdido") else ""),
        ))


ORDEM_ESTAGIOS = [("liquidacao", "Liquidado"), ("cancelado", "Cancelado"), ("perdido", "Perdido"),
                  ("embarque", "Embarcado"), ("producao", "Em Produção"), ("confirmado", "Confirmado"),
                  ("proposta", "Proposta"), ("oportunidade", "Oportunidade")]


def status_em(lt: dict, d: date):
    """Status do pedido na data d (None se ainda não existia)."""
    for chave, nome in ORDEM_ESTAGIOS:
        v = lt.get(chave)
        if v is not None and v <= d:
            return nome
    return None


def prevista_em(p, lt, d: date):
    rep = lt.get("reprogramacao")
    if rep and rep[0] <= d:
        return rep[1]
    return p["Data_Prevista_Original"]


_gerar_movimento()

# Problemas de qualidade injetados de propósito (para demonstrar as regras)
PEDIDOS[37]["Data_Prevista_Embarque"] = PEDIDOS[37]["Data_Pedido"] - timedelta(days=4)
ITENS[112]["Preco_Unitario"] = 0
_orfao = OrderedDict(ITENS[205])
_orfao["SKU"] = "CAF-099"
ITENS[205] = _orfao
CLIENTES[33]["ID_AM"] = ""

# ---------------------------------------------------------------------------
# Metas mensais por Account Manager (USD) — base 2025 realizado + crescimento
# ---------------------------------------------------------------------------
_REAL_AM_MES = {}
for p in PEDIDOS:
    lt = LINHA_TEMPO[p["ID_Pedido"]]
    if lt.get("embarque"):
        v = sum(para_usd(i["Quantidade"] * i["Preco_Unitario"] * (1 - i["Desconto_Pct"]), p["Moeda"], lt["embarque"])
                for i in ITENS if i["ID_Pedido"] == p["ID_Pedido"])
        k = (p["ID_AM"], lt["embarque"].month)
        _REAL_AM_MES[k] = _REAL_AM_MES.get(k, 0) + v

METAS = []
for ano, fator in ((2025, 0.93), (2026, 1.17)):
    for am in EQUIPE:
        ajuste_am = {"AM01": 0.84, "AM02": 1.12, "AM03": 0.96, "AM04": 0.94, "AM05": 0.98, "AM06": 1.06}[am[0]]
        base_ano = sum(v for (a, m), v in _REAL_AM_MES.items() if a == am[0]) / 2
        for mes in range(1, 13):
            saz = (1 + 0.22 * math.sin((mes - 4) / 12 * 2 * math.pi))
            meta = base_ano / 12 * saz * fator * ajuste_am
            METAS.append(OrderedDict(Ano=ano, Mes=mes, ID_AM=am[0], Meta_Receita_USD=round(meta, -3),
                                     Meta_Volume_t=round(meta / 3200, 1)))

# ---------------------------------------------------------------------------
# Histórico (snapshots de fim de mês) e log de auditoria
# ---------------------------------------------------------------------------

def _valor_pedido(idp):
    return round(sum(i["Quantidade"] * i["Preco_Unitario"] * (1 - i["Desconto_Pct"]) for i in ITENS if i["ID_Pedido"] == idp), 2)


VALOR_PEDIDO = {p["ID_Pedido"]: _valor_pedido(p["ID_Pedido"]) for p in PEDIDOS}

HIST = []
_datas_snap = []
for mes in _meses(date(2026, 1, 1), date(2026, 11, 1)):
    prox = date(mes.year + (mes.month == 12), mes.month % 12 + 1, 1)
    _datas_snap.append(prox - timedelta(days=1))
_datas_snap.append(HOJE)
for ds in _datas_snap:
    for p in PEDIDOS:
        lt = LINHA_TEMPO[p["ID_Pedido"]]
        st = status_em(lt, ds)
        if st is None:
            continue
        # só pedidos "vivos" ou fechados nos últimos 60 dias entram no snapshot
        fechado = st in ("Liquidado", "Cancelado", "Perdido")
        dt_fech = lt.get("liquidacao") or lt.get("cancelado") or lt.get("perdido")
        if fechado and dt_fech and (ds - dt_fech).days > 60:
            continue
        HIST.append(OrderedDict(
            Data_Snapshot=ds,
            ID_Pedido=p["ID_Pedido"],
            ID_Cliente=p["ID_Cliente"],
            ID_AM=p["ID_AM"],
            Status=st,
            Data_Prevista_Embarque=prevista_em(p, lt, ds) if st not in ("Oportunidade", "Proposta") else p["Data_Prevista_Embarque"],
            Valor_Total=VALOR_PEDIDO[p["ID_Pedido"]],
            Moeda=p["Moeda"],
        ))

LOG = []
_seq_log = 1
_eventos = []
for p in PEDIDOS:
    lt = LINHA_TEMPO[p["ID_Pedido"]]
    anterior = "Oportunidade"
    for chave, nome in reversed(ORDEM_ESTAGIOS):
        v = lt.get(chave)
        if chave == "oportunidade" or v is None or v > HOJE or v < date(2026, 9, 1):
            if v is not None and chave != "oportunidade":
                anterior = nome
            continue
        usuario = rng.choice(BACKOFFICE) if chave in ("embarque", "liquidacao", "producao") else USUARIO_AM[p["ID_AM"]]
        _eventos.append((v, usuario, "tbl_Pedidos", p["ID_Pedido"], "Status", anterior, nome))
        anterior = nome
    rep = lt.get("reprogramacao")
    if rep and date(2026, 9, 1) <= rep[0] <= HOJE:
        _eventos.append((rep[0], rng.choice(BACKOFFICE), "tbl_Pedidos", p["ID_Pedido"], "Data_Prevista_Embarque",
                         p["Data_Prevista_Original"].isoformat(), rep[1].isoformat()))
# alguns ajustes de preço e cadastro
for it in rng.sample(ITENS[-260:], 14):
    p = next(x for x in PEDIDOS if x["ID_Pedido"] == it["ID_Pedido"])
    d = min(p["Data_Pedido"] + timedelta(days=rng.randint(0, 4)), HOJE)
    if d >= date(2026, 9, 1):
        _eventos.append((d, USUARIO_AM[p["ID_AM"]], "tbl_PedidoItens", f"{it['ID_Pedido']}-{it['Item']}", "Preco_Unitario",
                         f"{it['Preco_Unitario'] * 1.03:.2f}", f"{it['Preco_Unitario']:.2f}"))
for c in rng.sample(CLIENTES, 5):
    _eventos.append((HOJE - timedelta(days=rng.randint(3, 80)), "patricia.lemos", "tbl_Clientes", c["ID_Cliente"],
                     "Limite_Credito_USD", f"{c['Limite_Credito_USD'] * 0.8:.0f}", f"{c['Limite_Credito_USD']:.0f}"))
_eventos.sort(key=lambda e: (e[0], e[3]))
for e in _eventos:
    LOG.append(OrderedDict(
        ID_Log=f"LOG{_seq_log:06d}",
        Data_Hora=_dt(e[0], rng.randint(8, 18)),
        Usuario=e[1],
        Tabela=e[2],
        Chave_Registro=e[3],
        Campo=e[4],
        Valor_Anterior=e[5],
        Valor_Novo=e[6],
        Origem="Excel (VBA)",
    ))
    _seq_log += 1

PARAMETROS = [
    ("FonteDados", "EXCEL", "EXCEL = esta planilha; ERP = views do banco do ERP (schema ei)"),
    ("CaminhoArquivo", "https://<tenant>.sharepoint.com/sites/Comex/Documentos/Export_Intelligence_Account_Sales.xlsx", "URL do arquivo no SharePoint/OneDrive (ou caminho local)"),
    ("ERP_Servidor", "erp-sql.suaempresa.local", "Servidor SQL do ERP (usado quando FonteDados = ERP)"),
    ("ERP_Banco", "ERP_PROD", "Banco de dados do ERP"),
    ("ERP_Schema", "ei", "Schema das views do contrato de dados"),
    ("MoedaRelatorio", "USD", "Moeda padrão dos relatórios (USD ou BRL)"),
    ("DataCorte", HOJE, "Data de referência para aging, atraso e status"),
    ("ToleranciaOTD", 0, "Dias de tolerância após a 1ª data prometida para o embarque contar como no prazo (OTD)"),
    ("InicioAnoFiscal", 1, "Mês de início do ano fiscal (1 = janeiro)"),
    ("VersaoModelo", "2.0.0", "Versão da estrutura (alterar a cada mudança de layout)"),
]

TABELAS = OrderedDict(
    Parametros=PARAMETROS,
    Status=STATUS,
    Incoterms=INCOTERMS,
    Moedas=MOEDAS,
    Modais=MODAIS,
    CondPagto=COND_PAGTO,
    Canais=CANAIS,
    Segmentos=SEGMENTOS,
    Paises=PAISES,
    Equipe=EQUIPE,
    Produtos=PRODUTOS,
    Clientes=CLIENTES,
    Pedidos=PEDIDOS,
    PedidoItens=ITENS,
    Embarques=EMBARQUES,
    Recebimentos=RECEBIMENTOS,
    Cambio=CAMBIO,
    Metas=METAS,
    HistSnapshot=HIST,
    LogAuditoria=LOG,
)

if __name__ == "__main__":
    for k, v in TABELAS.items():
        print(f"{k:14s} {len(v):6d}")
