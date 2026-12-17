import html
import os
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

import requests
from fpdf import FPDF
from supabase import create_client

BRT = timezone(timedelta(hours=-3))
PREFIXO_AVARIA = "[AVARIADO]"

MESES_PT = {
    1: "janeiro", 2: "fevereiro", 3: "março", 4: "abril",
    5: "maio", 6: "junho", 7: "julho", 8: "agosto",
    9: "setembro", 10: "outubro", 11: "novembro", 12: "dezembro",
}


def fmt_brl(valor: float) -> str:
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def txt_pdf(texto: str) -> str:
    limpo = (
        str(texto or "")
        .replace("—", "-")
        .replace("–", "-")
        .replace("•", "-")
        .replace("≤", "<=")
        .replace("≥", ">=")
    )
    return limpo.encode("latin-1", "replace").decode("latin-1")


def calcular_periodo(mes_ref: str = ""):
    mes_ref = str(mes_ref or "").strip()
    if mes_ref:
        ano_str, mes_str = mes_ref.split("-")
        ano, mes = int(ano_str), int(mes_str)
    else:
        hoje_brt = datetime.now(BRT).date()
        if hoje_brt.month == 1:
            ano, mes = hoje_brt.year - 1, 12
        else:
            ano, mes = hoje_brt.year, hoje_brt.month - 1

    inicio_brt = datetime(ano, mes, 1, 0, 0, 0, tzinfo=BRT)
    if mes == 12:
        fim_brt = datetime(ano + 1, 1, 1, 0, 0, 0, tzinfo=BRT)
    else:
        fim_brt = datetime(ano, mes + 1, 1, 0, 0, 0, tzinfo=BRT)

    inicio_utc = inicio_brt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    fim_utc = fim_brt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    label_mes = f"{MESES_PT[mes]}/{ano}"
    chave_mes = f"{ano:04d}-{mes:02d}"
    return inicio_utc, fim_utc, label_mes, chave_mes


def buscar_auditoria_mes(supabase, loja_id: int, inicio_utc: str, fim_utc: str):
    registros = []
    offset = 0
    tamanho = 1000
    while True:
        res = (
            supabase.table("auditoria_estoque")
            .select("acao,motivo,produto_nome,quantidade,valor_total,criado_em")
            .eq("loja_id", loja_id)
            .gte("criado_em", inicio_utc)
            .lt("criado_em", fim_utc)
            .range(offset, offset + tamanho - 1)
            .execute()
        )
        lote = res.data or []
        registros.extend(lote)
        if len(lote) < tamanho:
            break
        offset += tamanho
    return registros


def buscar_risco_atual(supabase, loja_id: int, hoje_brt: date):
    res = (
        supabase.table("produtos")
        .select("lote,quantidade,preco_custo,validade")
        .eq("loja_id", loja_id)
        .execute()
    )
    produtos = res.data or []

    vencidos = urgentes = atencao = avariados = 0
    risco_rs = 0.0

    for p in produtos:
        try:
            d_val = datetime.strptime(str(p["validade"])[:10], "%Y-%m-%d").date()
        except Exception:
            continue
        dias = (d_val - hoje_brt).days
        qtd = int(p.get("quantidade") or 0)
        custo = float(p.get("preco_custo") or 0.0)
        subtotal = custo * qtd
        eh_avariado = str(p.get("lote") or "").strip().startswith(PREFIXO_AVARIA)

        if eh_avariado:
            avariados += 1

        if dias < 0:
            vencidos += 1
            risco_rs += subtotal
        elif eh_avariado or dias <= 7:
            if not eh_avariado:
                urgentes += 1
            risco_rs += subtotal
        elif dias <= 30:
            atencao += 1
            risco_rs += subtotal

    return {
        "total_lotes": len(produtos),
        "vencidos": vencidos,
        "urgentes": urgentes,
        "atencao": atencao,
        "avariados": avariados,
        "risco_rs": round(risco_rs, 2),
    }


def processar_metricas(logs, risco_atual, valor_mensal: float):
    evitado_rs = 0.0
    evitado_qtd = 0
    perda_rs = 0.0
    perda_qtd = 0
    venda_normal_rs = 0.0
    entradas_rs = 0.0
    entradas_qtd = 0
    conferencias_pvps = 0

    por_evitado = defaultdict(lambda: {"qtd": 0, "valor": 0.0})
    por_perda = defaultdict(lambda: {"qtd": 0, "valor": 0.0})

    for row in logs:
        acao = str(row.get("acao") or "")
        motivo = str(row.get("motivo") or "")
        produto = str(row.get("produto_nome") or "Item sem nome").strip()
        qtd = int(row.get("quantidade") or 0)
        valor = float(row.get("valor_total") or 0.0)

        if acao == "BAIXA":
            if "Promoção" in motivo:
                evitado_rs += valor
                evitado_qtd += qtd
                por_evitado[produto]["qtd"] += qtd
                por_evitado[produto]["valor"] += valor
            elif "Perda" in motivo or "Avaria" in motivo:
                perda_rs += valor
                perda_qtd += qtd
                por_perda[produto]["qtd"] += qtd
                por_perda[produto]["valor"] += valor
            elif "Normal" in motivo:
                venda_normal_rs += valor
        elif acao in ("CADASTRO", "IMPORTACAO_LOTE"):
            entradas_rs += valor
            entradas_qtd += qtd
        elif acao == "CONFERENCIA_PVPS":
            conferencias_pvps += 1

    total_critico = evitado_rs + perda_rs
    taxa_rec = (evitado_rs / total_critico * 100.0) if total_critico > 0 else None
    roi_mult = (evitado_rs / valor_mensal) if (valor_mensal > 0 and evitado_rs > 0) else None

    top_evitados = sorted(
        [{"produto": k, "qtd": v["qtd"], "valor": round(v["valor"], 2)} for k, v in por_evitado.items()],
        key=lambda x: x["valor"],
        reverse=True,
    )[:5]

    top_perdas = sorted(
        [{"produto": k, "qtd": v["qtd"], "valor": round(v["valor"], 2)} for k, v in por_perda.items()],
        key=lambda x: x["valor"],
        reverse=True,
    )[:5]

    return {
        "evitado_rs": round(evitado_rs, 2),
        "evitado_qtd": evitado_qtd,
        "perda_rs": round(perda_rs, 2),
        "perda_qtd": perda_qtd,
        "venda_normal_rs": round(venda_normal_rs, 2),
        "entradas_rs": round(entradas_rs, 2),
        "entradas_qtd": entradas_qtd,
        "conferencias_pvps": conferencias_pvps,
        "taxa_recuperacao": taxa_rec,
        "roi_multiplo": roi_mult,
        "top_evitados": top_evitados,
        "top_perdas": top_perdas,
        "risco_atual": risco_atual,
    }


def _desenhar_tabela_top(pdf: FPDF, titulo: str, itens, cor_header, y_inicial: float, msg_vazio: str):
    x0 = 12.0
    w_total = 186.0

    pdf.set_text_color(17, 24, 39)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_xy(x0, y_inicial)
    pdf.cell(w_total, 6.5, txt_pdf(titulo))

    y_tbl = y_inicial + 7.5
    pdf.set_fill_color(*cor_header)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_xy(x0, y_tbl)
    pdf.cell(124, 7.5, txt_pdf("  Produto"), fill=True)
    pdf.cell(22, 7.5, txt_pdf("Qtd"), align="C", fill=True)
    pdf.cell(40, 7.5, txt_pdf("Valor (R$)  "), align="R", fill=True)

    y_row = y_tbl + 7.5
    if not itens:
        pdf.set_fill_color(249, 250, 251)
        pdf.set_draw_color(229, 231, 235)
        pdf.set_text_color(107, 114, 128)
        pdf.set_font("Helvetica", "I", 9.5)
        pdf.set_xy(x0, y_row)
        pdf.cell(w_total, 9.0, txt_pdf(f"  {msg_vazio}"), border=1, fill=True)
        return

    for i, item in enumerate(itens):
        nome = item["produto"]
        if len(nome) > 58:
            nome = nome[:55] + "..."
        fundo = (249, 250, 251) if i % 2 == 0 else (255, 255, 255)
        pdf.set_fill_color(*fundo)
        pdf.set_draw_color(229, 231, 235)
        pdf.set_text_color(31, 41, 55)
        pdf.set_font("Helvetica", "", 9.2)
        pdf.set_xy(x0, y_row)
        pdf.cell(124, 7.2, txt_pdf(f"  {nome}"), border="LB", fill=True)
        pdf.cell(22, 7.2, str(item["qtd"]), border="B", align="C", fill=True)
        pdf.set_font("Helvetica", "B", 9.2)
        pdf.cell(40, 7.2, txt_pdf(f"{fmt_brl(item['valor'])}  "), border="RB", align="R", fill=True)
        y_row += 7.2


def gerar_pdf_relatorio_mensal(nome_loja: str, label_mes: str, m: dict, valor_mensal: float) -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)
    pdf.add_page()

    # Cabeçalho
    pdf.set_fill_color(17, 24, 39)
    pdf.rect(0, 0, 210, 31, style="F")
    pdf.set_fill_color(220, 38, 38)
    pdf.rect(0, 31, 210, 1.8, style="F")

    pdf.set_text_color(248, 113, 113)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_xy(12, 6.5)
    pdf.cell(186, 5, txt_pdf("VALIDADEPRO  |  RELATORIO MENSAL DE RESULTADO (ROI)"))

    pdf.set_text_color(255, 255, 255)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_xy(12, 12.5)
    pdf.cell(135, 9, txt_pdf(nome_loja.upper()[:34]))

    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(209, 213, 219)
    pdf.set_xy(145, 14)
    pdf.cell(53, 7, txt_pdf(label_mes.upper()), align="R")

    pdf.set_font("Helvetica", "", 8.8)
    pdf.set_xy(12, 22.5)
    pdf.cell(186, 5, txt_pdf("Fechamento automatico de perdas evitadas, avarias, rondas PVPS e risco atual de estoque"))

    # Banner Principal de ROI
    tem_roi = m["evitado_rs"] > 0
    if tem_roi:
        pdf.set_fill_color(236, 253, 245)
        pdf.set_draw_color(16, 185, 129)
        cor_titulo_roi = (6, 95, 70)
        cor_valor_roi = (4, 120, 87)
    else:
        pdf.set_fill_color(243, 244, 246)
        pdf.set_draw_color(156, 163, 175)
        cor_titulo_roi = (55, 65, 81)
        cor_valor_roi = (31, 41, 55)

    pdf.set_line_width(0.45)
    pdf.rect(12, 38, 186, 28, style="DF")

    pdf.set_text_color(*cor_titulo_roi)
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_xy(17, 41.5)
    pdf.cell(176, 5, txt_pdf(f"PREJUIZO EVITADO EM {label_mes.upper()}"))

    pdf.set_text_color(*cor_valor_roi)
    pdf.set_font("Helvetica", "B", 24)
    pdf.set_xy(17, 47.5)
    pdf.cell(110, 10, txt_pdf(fmt_brl(m["evitado_rs"])))

    if m["roi_multiplo"] is not None:
        mult_txt = f"{m['roi_multiplo']:.1f}".replace(".", ",")
        pdf.set_fill_color(16, 185, 129)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 11.5)
        pdf.set_xy(126, 46)
        pdf.cell(67, 9.5, txt_pdf(f"{mult_txt}x a mensalidade"), align="C", fill=True)

        pdf.set_text_color(*cor_titulo_roi)
        pdf.set_font("Helvetica", "", 8.2)
        pdf.set_xy(126, 56.5)
        pdf.cell(67, 4.5, txt_pdf(f"Mensalidade ref.: {fmt_brl(valor_mensal)}"), align="C")
    else:
        pdf.set_text_color(75, 85, 99)
        pdf.set_font("Helvetica", "", 9.2)
        pdf.set_xy(126, 48.5)
        sub_txt = f"{m['evitado_qtd']} unidade(s) salva(s)" if tem_roi else "Nenhuma baixa promocional no mes"
        pdf.cell(67, 6, txt_pdf(sub_txt), align="R")

    # 4 Cards de KPI
    taxa_txt = f"{m['taxa_recuperacao']:.1f}%".replace(".", ",") if m["taxa_recuperacao"] is not None else "--"
    cards = [
        ("UNIDADES SALVAS", str(m["evitado_qtd"]), "Vendidas em promocao", (16, 185, 129)),
        ("PERDAS E AVARIAS", fmt_brl(m["perda_rs"]), f"{m['perda_qtd']} un. descartadas", (220, 38, 38)),
        ("TAXA RECUPERACAO", taxa_txt, "Salvo vs. Total critico", (37, 99, 235)),
        ("RONDAS PVPS", str(m["conferencias_pvps"]), "Conferencias registradas", (124, 58, 237)),
    ]

    card_w = 44.25
    gap = 3.0
    for idx, (titulo_c, val_c, sub_c, cor_topo) in enumerate(cards):
        cx = 12 + idx * (card_w + gap)
        pdf.set_fill_color(249, 250, 251)
        pdf.set_draw_color(229, 231, 235)
        pdf.rect(cx, 72, card_w, 25, style="DF")
        pdf.set_fill_color(*cor_topo)
        pdf.rect(cx, 72, card_w, 2.2, style="F")

        pdf.set_text_color(107, 114, 128)
        pdf.set_font("Helvetica", "B", 7.4)
        pdf.set_xy(cx + 2, 76.5)
        pdf.cell(card_w - 4, 4, txt_pdf(titulo_c), align="C")

        pdf.set_text_color(17, 24, 39)
        pdf.set_font("Helvetica", "B", 13 if len(val_c) <= 11 else 10.5)
        pdf.set_xy(cx + 2, 81.5)
        pdf.cell(card_w - 4, 7.5, txt_pdf(val_c), align="C")

        pdf.set_text_color(107, 114, 128)
        pdf.set_font("Helvetica", "", 7.5)
        pdf.set_xy(cx + 2, 90)
        pdf.cell(card_w - 4, 4, txt_pdf(sub_c), align="C")

    # Resumo operacional e estoque atual
    r = m["risco_atual"]
    pdf.set_fill_color(255, 251, 235)
    pdf.set_draw_color(245, 158, 11)
    pdf.rect(12, 103, 186, 22, style="DF")

    pdf.set_text_color(146, 64, 14)
    pdf.set_font("Helvetica", "B", 9.8)
    pdf.set_xy(16, 106.5)
    pdf.cell(178, 5, txt_pdf("RADAR DO ESTOQUE AGORA  (FOCO DO NOVO MES)"))

    pdf.set_text_color(55, 65, 81)
    pdf.set_font("Helvetica", "", 9.2)
    pdf.set_xy(16, 112.5)
    pdf.cell(
        178, 5,
        txt_pdf(
            f"Capital em risco (<= 30d / avarias): {fmt_brl(r['risco_rs'])}   |   "
            f"Vencidos: {r['vencidos']}   |   Urgentes (<= 7d): {r['urgentes']}   |   "
            f"Atencao (<= 30d): {r['atencao']}   |   Avariados: {r['avariados']}"
        ),
    )
    pdf.set_xy(16, 118)
    pdf.cell(
        178, 4.5,
        txt_pdf(
            f"Movimento do mes: Entradas registradas: {m['entradas_qtd']} un. ({fmt_brl(m['entradas_rs'])})   |   "
            f"Vendas preco normal baixadas: {fmt_brl(m['venda_normal_rs'])}"
        ),
    )

    # Tabelas Top 5
    _desenhar_tabela_top(
        pdf,
        f"TOP 5 - MAIORES RECUPERACOES EM PROMOCAO ({label_mes.upper()})",
        m["top_evitados"],
        (5, 150, 105),
        133.0,
        "Nenhuma venda promocional registrada neste mes.",
    )
    _desenhar_tabela_top(
        pdf,
        f"TOP 5 - MAIORES PERDAS E AVARIAS ({label_mes.upper()})",
        m["top_perdas"],
        (220, 38, 38),
        193.0,
        "Nenhuma perda ou avaria registrada neste mes.",
    )

    # Próximos passos
    pdf.set_fill_color(243, 244, 246)
    pdf.set_draw_color(209, 213, 219)
    pdf.rect(12, 253, 186, 22, style="DF")
    pdf.set_text_color(17, 24, 39)
    pdf.set_font("Helvetica", "B", 9.5)
    pdf.set_xy(16, 256.5)
    pdf.cell(178, 5, txt_pdf("RECOMENDACAO PARA REDUZIR PERDAS NESTE MES"))

    pdf.set_text_color(55, 65, 81)
    pdf.set_font("Helvetica", "", 8.8)
    pdf.set_xy(16, 262.5)
    if r["vencidos"] > 0 or r["urgentes"] > 0:
        dica = (
            f"Priorize hoje os {r['vencidos']} lote(s) vencido(s) e os {r['urgentes']} lote(s) urgentes (<= 7d). "
            "Aplique etiqueta promocional na gondola e registre a baixa ao vender para acompanhar seu ROI."
        )
    else:
        dica = (
            "Estoque controlado! Mantenha as rondas PVPS diarias e registre tanto as baixas em promocao quanto "
            "as avarias para aumentar ainda mais sua taxa de recuperacao."
        )
    pdf.multi_cell(178, 4.6, txt_pdf(dica))

    # Rodapé
    agora_brt = datetime.now(BRT).strftime("%d/%m/%Y as %H:%M")
    pdf.set_text_color(156, 163, 175)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_xy(12, 282)
    pdf.cell(186, 5, txt_pdf(f"Relatorio gerado automaticamente pelo ValidadePro em {agora_brt} (Horario de Brasilia)"), align="C")

    saida = pdf.output(dest="S")
    if isinstance(saida, str):
        return saida.encode("latin-1")
    return bytes(saida)


def montar_mensagem_telegram(nome_loja: str, label_mes: str, m: dict, valor_mensal: float) -> str:
    nome_esc = html.escape(nome_loja)
    r = m["risco_atual"]

    if m["roi_multiplo"] is not None:
        mult_txt = f"{m['roi_multiplo']:.1f}".replace(".", ",")
        destaque = (
            f"Em <b>{label_mes}</b>, o ValidadePro evitou <b>{fmt_brl(m['evitado_rs'])}</b> em perdas "
            f"— <b>{mult_txt}x o valor da mensalidade</b> ({fmt_brl(valor_mensal)})!"
        )
    elif m["evitado_rs"] > 0:
        destaque = (
            f"Em <b>{label_mes}</b>, o ValidadePro evitou <b>{fmt_brl(m['evitado_rs'])}</b> em perdas "
            f"({m['evitado_qtd']} unidade(s) salva(s) em promoção)!"
        )
    else:
        destaque = (
            f"Resumo de <b>{label_mes}</b> pronto! Ainda não houve baixas em promoção registradas "
            f"no mês passado — assim que a equipe baixar vendas promocionais, o cálculo de ROI entra aqui."
        )

    taxa_txt = f"{m['taxa_recuperacao']:.1f}%".replace(".", ",") if m["taxa_recuperacao"] is not None else "—"

    return (
        f"📊 <b>RELATÓRIO MENSAL DE ROI — {nome_esc.upper()}</b>\n"
        f"📅 Referência: <b>{label_mes}</b>\n\n"
        f"🛡️ {destaque}\n\n"
        f"• <b>Prejuízo Evitado:</b> {fmt_brl(m['evitado_rs'])} ({m['evitado_qtd']} un. salvas)\n"
        f"• <b>Perdas &amp; Avarias:</b> {fmt_brl(m['perda_rs'])} ({m['perda_qtd']} un.)\n"
        f"• <b>Taxa de Recuperação:</b> {taxa_txt}\n"
        f"• <b>Rondas PVPS feitas:</b> {m['conferencias_pvps']}\n\n"
        f"⚠️ <b>Estoque em risco agora (≤ 30d / avarias):</b> {fmt_brl(r['risco_rs'])}\n"
        f"({r['vencidos']} vencido(s) | {r['urgentes']} urgente(s) | {r['atencao']} atenção | {r['avariados']} avariado(s))\n\n"
        f"📄 <i>O relatório executivo completo (1 página em PDF) segue anexado abaixo.</i>"
    )


def enviar_telegram(token: str, chat_id: str, texto_html: str, pdf_bytes: bytes, nome_arquivo: str):
    url_msg = f"https://api.telegram.org/bot{token}/sendMessage"
    r1 = requests.post(
        url_msg,
        json={"chat_id": chat_id, "text": texto_html, "parse_mode": "HTML"},
        timeout=20,
    )
    if r1.status_code != 200:
        raise RuntimeError(f"Erro sendMessage: {r1.text}")

    url_doc = f"https://api.telegram.org/bot{token}/sendDocument"
    r2 = requests.post(
        url_doc,
        data={"chat_id": chat_id, "caption": f"📎 {nome_arquivo}"},
        files={"document": (nome_arquivo, pdf_bytes, "application/pdf")},
        timeout=30,
    )
    if r2.status_code != 200:
        raise RuntimeError(f"Erro sendDocument: {r2.text}")


def main():
    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    supabase_key = os.environ.get("SUPABASE_KEY", "").strip()
    telegram_token = (
        os.environ.get("TELEGRAM_TOKEN", "").strip()
        or os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    )
    mes_ref = os.environ.get("MES_REFERENCIA", "").strip()
    loja_id_teste = os.environ.get("LOJA_ID_TESTE", "").strip()

    if not supabase_url or not supabase_key or not telegram_token:
        raise SystemExit("Defina SUPABASE_URL, SUPABASE_KEY e TELEGRAM_TOKEN nos Secrets do GitHub.")

    supabase = create_client(supabase_url, supabase_key)
    inicio_utc, fim_utc, label_mes, chave_mes = calcular_periodo(mes_ref)
    hoje_brt = datetime.now(BRT).date()

    query_lojas = supabase.table("lojas").select("*").order("id")
    if loja_id_teste.isdigit():
        query_lojas = query_lojas.eq("id", int(loja_id_teste))
    lojas = query_lojas.execute().data or []

    if not lojas:
        print("Nenhuma loja encontrada.")
        return

    enviados = 0
    for loja in lojas:
        nome_loja = str(loja.get("nome_loja") or f"Loja {loja['id']}")
        if not loja.get("ativo", True):
            print(f"[SKIP] {nome_loja}: loja suspensa/inativa.")
            continue

        chat_id = str(loja.get("telegram_chat_id") or "").strip()
        if not chat_id:
            print(f"[SKIP] {nome_loja}: sem telegram_chat_id cadastrado.")
            continue

        try:
            valor_mensal = float(loja.get("valor_mensal") or 0.0)
            logs = buscar_auditoria_mes(supabase, int(loja["id"]), inicio_utc, fim_utc)
            risco = buscar_risco_atual(supabase, int(loja["id"]), hoje_brt)
            metricas = processar_metricas(logs, risco, valor_mensal)

            texto_html = montar_mensagem_telegram(nome_loja, label_mes, metricas, valor_mensal)
            pdf_bytes = gerar_pdf_relatorio_mensal(nome_loja, label_mes, metricas, valor_mensal)
            slug_loja = "".join(ch if ch.isalnum() else "_" for ch in nome_loja.lower()).strip("_")
            nome_arquivo = f"relatorio_roi_{slug_loja}_{chave_mes}.pdf"

            enviar_telegram(telegram_token, chat_id, texto_html, pdf_bytes, nome_arquivo)
            enviados += 1
            print(f"[OK] Relatório enviado para {nome_loja} ({label_mes}).")
        except Exception as err:
            print(f"[ERRO] Falha ao enviar para {nome_loja}: {err}")

    print(f"Finalizado: {enviados} relatório(s) enviado(s).")


if __name__ == "__main__":
    main()
