"""
Gera um relatório HTML navegável (6 páginas) a partir da base.

Reproduz em Python as MESMAS regras das colunas Calc_* da planilha e das consultas
Power Query (receita, câmbio, OTD, aging, situação do cliente, auditoria e qualidade).
Serve de relatório para quem não abre o Excel e de conferência independente dos painéis.

    python scripts/build_dashboard.py                                  # dados de exemplo -> dashboard/index.html
    python scripts/build_dashboard.py --planilha caminho/arquivo.xlsx  # base real (somente leitura)
    python scripts/build_dashboard.py --planilha arq.xlsx --saida relatorio.html
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import modelo as M  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
TEMPLATE = RAIZ / "dashboard" / "src" / "template.html"
SAIDA = RAIZ / "dashboard" / "index.html"
iso = lambda d: d.isoformat() if d else None  # noqa: E731
r2 = lambda v: None if v is None else round(v, 2)  # noqa: E731


def calcular(D, fonte="EXCEL (dados fictícios)"):
    """Aplica as regras (iguais às do Power Query e das colunas Calc_*) e devolve o dicionário DADOS."""
    CORTE = D.HOJE
    PARAMS = getattr(D, "PARAMETROS", {})
    if isinstance(PARAMS, list):  # dados_exemplo: lista de tuplas (nome, valor, descrição)
        PARAMS = {p[0]: p[1] for p in PARAMS}
    try:
        TOLERANCIA_OTD = int(PARAMS.get("ToleranciaOTD") or 0)
    except (TypeError, ValueError):
        TOLERANCIA_OTD = 0

    # ------------------------------------------------------------------ dimensões
    STATUS = {s[0]: {"ordem": s[1], "prob": s[2], "grupo": s[3]} for s in D.STATUS}
    PAIS = {p[0]: p for p in D.PAISES}
    PROD = {p[0]: p for p in D.PRODUTOS}
    AM = {e[0]: e for e in D.EQUIPE}
    COND = {c[0]: c for c in D.COND_PAGTO}
    PED = {}
    for p in D.PEDIDOS:
        PED.setdefault(p["ID_Pedido"], p)  # Table.Distinct mantém o primeiro


    _CAMB = {}
    for c in D.CAMBIO:
        if c["Mes_Referencia"] and c["Moeda"] and c["Taxa_BRL"]:
            _CAMB.setdefault(c["Moeda"], {})[date(c["Mes_Referencia"].year, c["Mes_Referencia"].month, 1)] = c["Taxa_BRL"]

    def taxa(moeda, d):
        """Taxa média do mês com forward fill (igual a aux_CambioMensal e às colunas Calc_Taxa_BRL)."""
        if moeda == "BRL":
            return 1.0
        if d is None or moeda not in _CAMB:
            return None
        mes = date(d.year, d.month, 1)
        anteriores = [m for m in _CAMB[moeda] if m <= mes]
        return _CAMB[moeda][max(anteriores)] if anteriores else None

    def fator_usd(moeda, d):
        t, u = taxa(moeda, d), taxa("USD", d)
        return t / u if t is not None and u else None


    # ------------------------------------------------------------------ fVendas (grão item)
    emb_por_ped = {}
    for e in D.EMBARQUES:
        if not e["Data_Embarque"]:
            continue
        atual = emb_por_ped.get(e["ID_Pedido"])
        emb_por_ped[e["ID_Pedido"]] = min(atual, e["Data_Embarque"]) if atual else e["Data_Embarque"]

    VENDAS = []
    for it in D.ITENS:
        p = PED.get(it["ID_Pedido"])
        if not p:
            continue
        st = STATUS.get(p["Status"], {"grupo": None, "prob": None})
        d_emb = emb_por_ped.get(p["ID_Pedido"])
        eh_receita = st["grupo"] == "Realizado" and d_emb is not None
        d_ref = d_emb if eh_receita else (p["Data_Prevista_Embarque"] if st["grupo"] == "Carteira" else p["Data_Pedido"])
        qtd = it["Quantidade"] or 0
        v_moeda = qtd * (it["Preco_Unitario"] or 0) * (1 - (it["Desconto_Pct"] or 0))
        fu = fator_usd(p["Moeda"], d_ref)
        tb = taxa(p["Moeda"], d_ref)
        prod = PROD.get(it["SKU"])
        kg = qtd * (prod[6] or 0) if prod else None
        custo = qtd * (prod[8] or 0) if prod else None
        VENDAS.append(dict(
            ped=p["ID_Pedido"], item=it["Item"], sku=it["SKU"], cli=p["ID_Cliente"], am=p["ID_AM"], st=p["Status"],
            grupo=st["grupo"], dped=iso(p["Data_Pedido"]), dprev=iso(p["Data_Prevista_Embarque"]), demb=iso(d_emb),
            dref=iso(d_ref), rec=eh_receita, usd=r2(v_moeda * fu) if fu is not None else None,
            brl=r2(v_moeda * tb) if tb is not None else None,
            pond=r2(v_moeda * fu * (st["prob"] or 0)) if fu is not None else None, kg=kg, custo=r2(custo), modal=p["Modal"]))

    # ------------------------------------------------------------------ fEmbarques
    EMBARQUES = []
    for e in D.EMBARQUES:
        if not e["Data_Embarque"]:
            continue  # sem data de embarque: apontado pela DQ14
        p = PED.get(e["ID_Pedido"], {})
        prometida = p.get("Data_Prevista_Original") or p.get("Data_Prevista_Embarque")
        atraso = (e["Data_Embarque"] - prometida).days if prometida else None
        fu = fator_usd(e["Moeda"], e["Data_Embarque"]) or 0
        inv = (e["Valor_Mercadoria"] or 0) + (e["Valor_Frete"] or 0) + (e["Valor_Seguro"] or 0)
        EMBARQUES.append(dict(
            id=e["ID_Embarque"], ped=e["ID_Pedido"], inv=e["Num_Invoice"], cli=p.get("ID_Cliente"), am=p.get("ID_AM"),
            demb=iso(e["Data_Embarque"]), dprom=iso(prometida), atraso=atraso,
            prazo=atraso is not None and atraso <= TOLERANCIA_OTD,
            lead=(e["Data_Embarque"] - p["Data_Pedido"]).days if p and p.get("Data_Pedido") else None,
            transit=(e["Data_Chegada"] - e["Data_Embarque"]).days if e["Data_Chegada"] else None,
            modal=e["Modal"], destino=e["Porto_Destino"], kg=e["Peso_Liquido_kg"],
            inv_usd=r2(inv * fu), frete_usd=r2(((e["Valor_Frete"] or 0) + (e["Valor_Seguro"] or 0)) * fu),
            _inv=inv, _taxa=taxa(e["Moeda"], e["Data_Embarque"]) or 0, _moeda=e["Moeda"]))

    # ------------------------------------------------------------------ fContasReceber
    rec_por_inv = defaultdict(list)
    for r in D.RECEBIMENTOS:
        rec_por_inv[r["Num_Invoice"]].append(r)
    RECEBER = []
    for e in EMBARQUES:
        p = PED.get(e["ped"], {})
        recs = rec_por_inv.get(e["inv"], [])
        recebido = sum(r["Valor_Recebido"] or 0 for r in recs)
        d_rec = max((r["Data_Recebimento"] for r in recs if r["Data_Recebimento"]), default=None)
        venc_inf = min((r["Data_Vencimento"] for r in recs if r["Data_Vencimento"]), default=None)
        d_emb = date.fromisoformat(e["demb"])
        if venc_inf:
            venc = venc_inf
        elif p.get("Cond_Pagto") == "ANT" and p.get("Data_Pedido"):
            venc = p["Data_Pedido"] + timedelta(days=10)
        else:
            venc = d_emb + timedelta(days=COND.get(p.get("Cond_Pagto"), (0, 0, 0))[2] or 0)
        saldo = round(e["_inv"] - recebido, 2)
        fator = e["inv_usd"] / e["_inv"] if e["_inv"] else None
        if saldo <= 0.01:
            situacao = "Liquidada"
        elif venc >= CORTE:
            situacao = "A vencer"
        else:
            situacao = "Vencida"
        dias_venc = (CORTE - venc).days if situacao == "Vencida" else 0
        if situacao != "Vencida":
            faixa = situacao
        elif dias_venc <= 30:
            faixa = "1–30 dias"
        elif dias_venc <= 60:
            faixa = "31–60 dias"
        elif dias_venc <= 90:
            faixa = "61–90 dias"
        else:
            faixa = "> 90 dias"
        brl_liq = sum((r["Valor_Recebido"] or 0) * (r["Taxa_Cambio_Contrato"] or 0) for r in recs)
        RECEBER.append(dict(
            inv=e["inv"], ped=e["ped"], cli=e["cli"], am=e["am"], demb=e["demb"], venc=iso(venc), drec=iso(d_rec),
            inv_usd=e["inv_usd"], saldo_usd=r2(saldo * fator) if fator else None, sit=situacao, faixa=faixa,
            dias_venc=dias_venc, dias_receber=(d_rec - d_emb).days if situacao == "Liquidada" and d_rec else None,
            atraso_pg=(d_rec - venc).days if situacao == "Liquidada" and d_rec else None,
            res_cambial=r2(brl_liq - recebido * e["_taxa"]) if situacao == "Liquidada" and brl_liq > 0 else None))

    # ------------------------------------------------------------------ dCliente
    prim, ult = {}, {}
    for e in EMBARQUES:
        if not e["cli"]:
            continue
        d = date.fromisoformat(e["demb"])
        prim[e["cli"]] = min(prim.get(e["cli"], d), d)
        ult[e["cli"]] = max(ult.get(e["cli"], d), d)
    CLIENTES = []
    for c in D.CLIENTES:
        pais = PAIS.get(c["ISO_Pais"])
        p1, u = prim.get(c["ID_Cliente"]), ult.get(c["ID_Cliente"])
        dias = (CORTE - u).days if u else None
        if c["Status_Cadastro"] == "Bloqueado":
            sit = "Bloqueado"
        elif u is None:
            sit = "Sem compras"
        elif p1 >= CORTE - timedelta(days=365):
            sit = "Novo (12m)"
        elif dias <= 120:
            sit = "Ativo"
        elif dias <= 365:
            sit = "Em risco"
        else:
            sit = "Inativo"
        CLIENTES.append(dict(id=c["ID_Cliente"], nome=c["Nome_Fantasia"], iso=c["ISO_Pais"],
                             pais=pais[1] if pais else "Não informado", regiao=pais[2] if pais else "Não informado",
                             am=c["ID_AM"] or None, classe=c["Classe_ABC"], canal=c["Canal"], segmento=c["Segmento"],
                             prim=iso(p1), ult=iso(u), dias=dias, sit=sit))

    # ------------------------------------------------------------------ fHistoricoPedidos (agregado)
    CLI_REG = {c["id"]: c["regiao"] for c in CLIENTES}
    snap = defaultdict(lambda: [0.0, 0.0, 0])
    for h in D.HIST:
        g = STATUS.get(h["Status"], {}).get("grupo")
        fu = fator_usd(h["Moeda"], h["Data_Snapshot"])
        if g not in ("Carteira", "Pipeline") or fu is None:
            continue
        usd = (h["Valor_Total"] or 0) * fu
        k = (iso(h["Data_Snapshot"]), h["ID_AM"], CLI_REG.get(h["ID_Cliente"]), g)
        snap[k][0] += usd
        snap[k][1] += usd * STATUS[h["Status"]]["prob"]
        snap[k][2] += 1
    SNAPSHOTS = [dict(data=k[0], am=k[1], regiao=k[2], grupo=k[3], usd=round(v[0], 2), pond=round(v[1], 2), n=v[2])
                 for k, v in sorted(snap.items())]

    # ------------------------------------------------------------------ fAuditoria
    AUD = []
    for l in D.LOG:
        if not l["Data_Hora"]:
            continue
        AUD.append(dict(dh=l["Data_Hora"].isoformat(timespec="minutes"), usuario=l["Usuario"], tabela=l["Tabela"],
                        chave=l["Chave_Registro"], campo=l["Campo"], antes=l["Valor_Anterior"], depois=l["Valor_Novo"],
                        origem=l["Origem"]))
    hist_ord = sorted(D.HIST, key=lambda h: (h["ID_Pedido"], h["Data_Snapshot"]))
    for a, b in zip(hist_ord, hist_ord[1:]):
        if a["ID_Pedido"] != b["ID_Pedido"]:
            continue
        muds = []
        if a["Status"] != b["Status"]:
            muds.append(("Status", a["Status"], b["Status"]))
        if a["Data_Prevista_Embarque"] != b["Data_Prevista_Embarque"]:
            muds.append(("Data_Prevista_Embarque", iso(a["Data_Prevista_Embarque"]), iso(b["Data_Prevista_Embarque"])))
        if round(a["Valor_Total"] or 0, 2) != round(b["Valor_Total"] or 0, 2):
            muds.append(("Valor_Total", f"{a['Valor_Total'] or 0:.2f}", f"{b['Valor_Total'] or 0:.2f}"))
        for campo, antes, depois in muds:
            AUD.append(dict(dh=datetime.combine(b["Data_Snapshot"], datetime.min.time()).isoformat(timespec="minutes"),
                            usuario="(snapshot)", tabela="tbl_Pedidos", chave=b["ID_Pedido"], campo=campo,
                            antes=antes, depois=depois, origem="Snapshot"))
    for a in AUD:
        c = a["campo"]
        a["categoria"] = ("Status" if c == "Status" else "Prazo" if c.startswith("Data_") else
                          "Preço / valor" if c in ("Preco_Unitario", "Desconto_Pct", "Quantidade", "Valor_Total") else
                          "Cadastro" if a["tabela"] in ("tbl_Clientes", "tbl_Produtos") else "Outros")
    AUD.sort(key=lambda a: a["dh"], reverse=True)

    # ------------------------------------------------------------------ qualidade (DQ01–DQ14)
    REGRAS = [
        ("DQ01", "Itens com SKU inexistente no cadastro", "tbl_PedidoItens", "Crítica"),
        ("DQ02", "Itens de pedido inexistente", "tbl_PedidoItens", "Crítica"),
        ("DQ03", "Pedidos com cliente inexistente", "tbl_Pedidos", "Crítica"),
        ("DQ04", "Pedidos sem nenhum item", "tbl_Pedidos", "Alta"),
        ("DQ05", "IDs de pedido duplicados", "tbl_Pedidos", "Crítica"),
        ("DQ06", "Itens com preço unitário zerado ou negativo", "tbl_PedidoItens", "Alta"),
        ("DQ07", "Previsão de embarque anterior à data do pedido", "tbl_Pedidos", "Média"),
        ("DQ08", "Clientes sem Account Manager", "tbl_Clientes", "Alta"),
        ("DQ09", "Embarques de pedido inexistente", "tbl_Embarques", "Crítica"),
        ("DQ10", "Recebimentos de invoice inexistente", "tbl_Recebimentos", "Alta"),
        ("DQ11", "Pedidos Embarcado/Liquidado sem embarque lançado", "tbl_Pedidos", "Alta"),
        ("DQ12", "Perdidos/Cancelados sem motivo", "tbl_Pedidos", "Baixa"),
        ("DQ13", "Itens sem taxa de câmbio para conversão", "tbl_Cambio", "Alta"),
        ("DQ14", "Campos obrigatórios vazios ou com tipo inválido", "(várias)", "Alta"),
    ]
    skus = {p[0] for p in D.PRODUTOS}
    ids_ped = {p["ID_Pedido"] for p in D.PEDIDOS}
    ids_cli = {c["ID_Cliente"] for c in D.CLIENTES}
    ped_itens = {i["ID_Pedido"] for i in D.ITENS}
    ped_emb = {e["ID_Pedido"] for e in D.EMBARQUES}
    invs = {e["Num_Invoice"] for e in D.EMBARQUES}
    cont = defaultdict(int)
    for p in D.PEDIDOS:
        cont[p["ID_Pedido"]] += 1
    ck = lambda i: f"{i['ID_Pedido']}-{i['Item']}"  # noqa: E731


    def obrig(ent, linhas, chave):
        cols = [c["nome"] for c in M.ENTIDADES[ent]["colunas"] if c["obrig"]]
        return [chave(r) for r in linhas if any(r.get(c) in (None, "") for c in cols)]


    OCORR = {
        "DQ01": [ck(i) for i in D.ITENS if i["SKU"] not in skus],
        "DQ02": [ck(i) for i in D.ITENS if i["ID_Pedido"] not in ids_ped],
        "DQ03": [p["ID_Pedido"] for p in D.PEDIDOS if p["ID_Cliente"] not in ids_cli],
        "DQ04": [p["ID_Pedido"] for p in D.PEDIDOS if p["ID_Pedido"] not in ped_itens],
        "DQ05": [k for k, n in cont.items() if n > 1],
        "DQ06": [ck(i) for i in D.ITENS if i["Preco_Unitario"] is not None and i["Preco_Unitario"] <= 0],
        "DQ07": [p["ID_Pedido"] for p in D.PEDIDOS if p["Data_Prevista_Embarque"] and p["Data_Pedido"]
                 and p["Data_Prevista_Embarque"] < p["Data_Pedido"]],
        "DQ08": [c["ID_Cliente"] for c in D.CLIENTES if not c["ID_AM"]],
        "DQ09": [e["ID_Embarque"] for e in D.EMBARQUES if e["ID_Pedido"] not in ids_ped],
        "DQ10": [r["ID_Recebimento"] for r in D.RECEBIMENTOS if r["Num_Invoice"] not in invs],
        "DQ11": [p["ID_Pedido"] for p in D.PEDIDOS if p["Status"] in ("Embarcado", "Liquidado") and p["ID_Pedido"] not in ped_emb],
        "DQ12": [p["ID_Pedido"] for p in D.PEDIDOS if p["Status"] in ("Perdido", "Cancelado") and not p["Motivo_Perda"]],
        "DQ13": [f"{v['ped']}-{v['item']}" for v in VENDAS if v["usd"] is None],
        "DQ14": (obrig("Pedidos", D.PEDIDOS, lambda r: r["ID_Pedido"]) + obrig("PedidoItens", D.ITENS, ck)
                 + obrig("Embarques", D.EMBARQUES, lambda r: r["ID_Embarque"])
                 + obrig("Recebimentos", D.RECEBIMENTOS, lambda r: r["ID_Recebimento"])
                 + obrig("Clientes", D.CLIENTES, lambda r: r["ID_Cliente"]) + list(getattr(D, "TIPO_INVALIDO", []))),
    }
    QUALIDADE = [dict(regra=r, desc=d, tabela=t, sev=s, n=len(set(OCORR[r])), exemplos=sorted(set(OCORR[r]))[:5],
                      _todos=sorted(set(map(str, OCORR[r])))) for r, d, t, s in REGRAS]


    # ------------------------------------------------------------------ montagem
    def tabela(linhas, campos=None):
        """Formato colunar compacto {c: [colunas], r: [[...]]}"""
        if not linhas:
            return {"c": campos or [], "r": []}
        campos = campos or [k for k in linhas[0] if not k.startswith("_")]
        return {"c": campos, "r": [[l.get(k) for k in campos] for l in linhas]}


    DADOS = {
        "meta": {"corte": iso(CORTE), "gerado": datetime.now().isoformat(timespec="minutes"), "fonte": fonte,
                 "inicio": iso(D.INICIO), "versao": str(PARAMS.get("VersaoModelo", "2.0.0"))},
        "status": [[s[0], s[1], s[2], s[3]] for s in D.STATUS],
        "am": [[e[0], e[1], e[3]] for e in D.EQUIPE],
        "produtos": [[p[0], p[1], p[2], p[3]] for p in D.PRODUTOS],
        "clientes": tabela(CLIENTES),
        "vendas": tabela(VENDAS),
        "embarques": tabela(EMBARQUES),
        "receber": tabela(RECEBER),
        "metas": [[m["Ano"], m["Mes"], m["ID_AM"], m["Meta_Receita_USD"]] for m in D.METAS],
        "cambio": [[c["Mes_Referencia"].isoformat()[:7], c["Moeda"], c["Taxa_BRL"]] for c in D.CAMBIO],
        "snapshots": tabela(SNAPSHOTS),
        "auditoria": tabela(AUD),
        "qualidade": [{k: v for k, v in q.items() if not k.startswith("_")} for q in QUALIDADE],
        "_qualidade_completa": QUALIDADE,
    }
    return DADOS


def gerar_html(dados, saida):
    publico = {k: v for k, v in dados.items() if not k.startswith("_")}
    js = json.dumps(publico, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = TEMPLATE.read_text(encoding="utf-8").replace("/*__DADOS__*/{}", js)
    Path(saida).write_text(html, encoding="utf-8")


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--planilha", help="arquivo .xlsx/.xlsm da base (somente leitura)")
    ap.add_argument("--saida", help="arquivo HTML de saída (padrão: dashboard/index.html)")
    args = ap.parse_args()
    if args.planilha:
        from fonte_planilha import carregar
        D = carregar(args.planilha)
        for aviso in D.ESTRUTURA:
            print("Estrutura:", aviso)
        dados = calcular(D, fonte=f"EXCEL · {D.ARQUIVO}")
    else:
        import dados_exemplo as D
        dados = calcular(D)
    saida = Path(args.saida) if args.saida else SAIDA
    gerar_html(dados, saida)
    print(f"OK -> {saida} ({saida.stat().st_size / 1024:.0f} KB)")
    print("Qualidade:", {q["regra"]: q["n"] for q in dados["qualidade"] if q["n"]})
