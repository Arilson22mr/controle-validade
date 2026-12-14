import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import requests
import xml.etree.ElementTree as ET
from fpdf import FPDF
from supabase import create_client
from datetime import datetime, date, timedelta

st.set_page_config(
    page_title="ValidadePro | Gestão de Estoque",
    page_icon="📅",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# --- ESTILO VISUAL MOBILE-FIRST & LIMPO ---
st.markdown("""
    <style>
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header {visibility: hidden;}

        .block-container {
            padding-top: 0.9rem !important;
            padding-bottom: 4.5rem !important;
            max-width: 1280px !important;
        }

        .stButton > button {
            min-height: 46px !important;
            border-radius: 12px !important;
            font-weight: 700 !important;
            transition: all 0.15s ease;
        }

        div[data-baseweb="input"] input,
        div[data-baseweb="select"] > div {
            min-height: 44px !important;
            border-radius: 10px !important;
        }

        .vp-topbar {
            background: #0F1E28;
            color: #F8FAFC;
            border-radius: 16px;
            padding: 14px 18px;
            margin-bottom: 14px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
            box-shadow: 0 6px 18px rgba(15, 30, 40, 0.12);
        }
        .vp-topbar-left {
            display: flex;
            align-items: center;
            gap: 12px;
            flex-wrap: wrap;
        }
        .vp-logo-box {
            width: 40px;
            height: 40px;
            border-radius: 11px;
            background: #10B981;
            color: #06281E;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.2rem;
            font-weight: 900;
        }
        .vp-brand-title {
            font-size: 1.15rem;
            font-weight: 800;
            line-height: 1.15;
            color: #FFFFFF;
        }
        .vp-store-pill {
            background: rgba(16, 185, 129, 0.18);
            color: #6EE7B7;
            border: 1px solid rgba(110, 231, 183, 0.35);
            font-size: 0.72rem;
            font-weight: 800;
            padding: 2px 8px;
            border-radius: 999px;
            margin-left: 6px;
        }
        .vp-brand-sub {
            font-size: 0.8rem;
            color: #94A3B8;
        }
        .vp-user-chip {
            background: #1B2E3C;
            border: 1px solid #2C4659;
            color: #E2E8F0;
            padding: 7px 12px;
            border-radius: 12px;
            font-size: 0.82rem;
            font-weight: 700;
        }

        .vp-kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-radius: 16px;
            padding: 14px 16px;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
            margin-bottom: 8px;
        }
        .vp-kpi-head {
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 0.76rem;
            font-weight: 800;
            letter-spacing: 0.04em;
            color: #475569;
            text-transform: uppercase;
        }
        .vp-kpi-num {
            font-size: 2rem;
            font-weight: 900;
            line-height: 1.15;
            margin: 6px 0 4px 0;
        }
        .vp-kpi-foot {
            display: flex;
            justify-content: space-between;
            align-items: center;
            font-size: 0.78rem;
            color: #64748B;
            gap: 6px;
            flex-wrap: wrap;
        }
        .vp-kpi-tag {
            font-size: 0.72rem;
            font-weight: 800;
            padding: 2px 8px;
            border-radius: 999px;
            background: #F1F5F9;
            color: #1E293B;
        }

        .vp-mobile-card {
            background: #FFFFFF;
            border: 1.5px solid #E2E8F0;
            border-left: 6px solid #10B981;
            border-radius: 16px;
            padding: 15px 16px;
            margin-bottom: 8px;
            color: #13222E;
            box-shadow: 0 3px 10px rgba(15, 23, 42, 0.04);
        }
        .vp-card-vencido {
            border-color: #FECACA;
            border-left-color: #EF4444;
            background: #FFFDFD;
        }
        .vp-card-avariado {
            border-color: #DDD6FE;
            border-left-color: #7C3AED;
            background: #FEFCFF;
        }
        .vp-card-urgente {
            border-color: #FED7AA;
            border-left-color: #F97316;
            background: #FFFEFC;
        }
        .vp-card-atencao {
            border-color: #FDE68A;
            border-left-color: #EAB308;
            background: #FFFFFF;
        }
        .vp-card-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
            margin-bottom: 8px;
        }
        .vp-status-badge {
            font-size: 0.76rem;
            font-weight: 800;
            padding: 4px 10px;
            border-radius: 999px;
            background: #F1F5F9;
            color: #0F172A;
        }
        .vp-qtd-pill {
            font-size: 0.78rem;
            font-weight: 800;
            padding: 4px 10px;
            border-radius: 999px;
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            color: #1E293B;
        }
        .vp-prod-title {
            font-size: 1.08rem;
            font-weight: 800;
            color: #0F172A;
            margin: 2px 0 5px 0;
        }
        .vp-prod-meta {
            font-size: 0.84rem;
            color: #475569;
        }
        .vp-promo-box {
            margin-top: 10px;
            padding: 9px 12px;
            border-radius: 10px;
            background: #FFFBEB;
            border: 1px solid #FDE68A;
            color: #78350F;
            font-size: 0.85rem;
            font-weight: 700;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 8px;
            flex-wrap: wrap;
        }
        .vp-promo-vencido {
            background: #FEF2F2;
            border-color: #FECACA;
            color: #991B1B;
        }
        .vp-price-strike {
            text-decoration: line-through;
            color: #94A3B8;
            font-weight: 600;
            margin-right: 6px;
        }
        .vp-price-now {
            color: #DC2626;
            font-weight: 900;
            font-size: 0.96rem;
        }
    </style>
""", unsafe_allow_html=True)

# --- CONEXÃO COM O SUPABASE ---
@st.cache_resource
def iniciar_conexao():
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

try:
    supabase = iniciar_conexao()
except Exception as erro_conn:
    st.error(f"Erro ao conectar com o Supabase. Verifique `SUPABASE_URL` e `SUPABASE_KEY` em `secrets.toml`: {erro_conn}")
    st.stop()

def obter_senha_super_admin():
    try:
        return str(st.secrets["SUPER_ADMIN_SENHA"]).strip()
    except Exception:
        return "adminvp2026"

# --- HELPERS GERAIS DE DATA, NÚMEROS E SEGURANÇA ---
def parse_data_segura(valor, padrao=None):
    if padrao is None:
        padrao = date.today() + timedelta(days=30)
    if valor is None:
        return padrao
    try:
        if pd.isna(valor):
            return padrao
    except Exception:
        pass
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    txt = str(valor).strip()
    if not txt or txt.lower() in ("nat", "none", "nan", "null"):
        return padrao
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(txt[:10], fmt).date()
        except ValueError:
            continue
    try:
        ts = pd.to_datetime(txt, dayfirst=True, errors="coerce")
        if pd.notna(ts):
            return ts.date()
    except Exception:
        pass
    return padrao

def float_seguro(valor, padrao=0.0):
    if valor is None:
        return padrao
    try:
        if pd.isna(valor):
            return padrao
    except Exception:
        pass
    if isinstance(valor, (int, float)):
        return float(valor)
    txt = str(valor).replace("R$", "").strip()
    if not txt or txt.lower() in ("nan", "none", "null"):
        return padrao
    if "," in txt and "." in txt:
        if txt.rfind(",") > txt.rfind("."):
            txt = txt.replace(".", "").replace(",", ".")
        else:
            txt = txt.replace(",", "")
    elif "," in txt:
        txt = txt.replace(",", ".")
    try:
        return float(txt)
    except ValueError:
        return padrao

def int_seguro(valor, padrao=1, minimo=1):
    val = int(round(float_seguro(valor, float(padrao))))
    return max(minimo, val)

def _escapar_markdown_telegram(texto):
    s = str(texto or "")
    for ch in ("_", "*", "`", "["):
        s = s.replace(ch, f"\\{ch}")
    return s

# --- HELPERS DE ASSINATURA / VENCIMENTO SAAS ---
DIAS_TOLERANCIA_ASSINATURA = 3

def avaliar_status_assinatura(registro):
    ativo_manual = bool(registro.get("ativo", True))
    if not ativo_manual:
        return False, "🔴 Suspenso Manualmente", None, None

    venc_raw = registro.get("vencimento_assinatura")
    if not venc_raw:
        return True, "🟢 Ativo (Sem vencimento)", None, None

    d_venc = parse_data_segura(venc_raw, padrao=None)
    if d_venc is None:
        return True, "🟢 Ativo", None, None

    dias = (d_venc - date.today()).days
    if dias < -DIAS_TOLERANCIA_ASSINATURA:
        return False, f"🔴 Vencida há {abs(dias)}d", d_venc, dias
    if dias < 0:
        return True, f"🟠 Venceu há {abs(dias)}d (Tolerância)", d_venc, dias
    if dias <= 5:
        return True, f"🟡 Vence em {dias}d", d_venc, dias
    return True, f"🟢 Em dia ({dias}d)", d_venc, dias

# --- HELPERS DE LOTE / MARCAÇÃO DE AVARIA ---
PREFIXO_AVARIA = "[AVARIADO]"

def extrair_info_lote(lote_bruto):
    txt = str(lote_bruto or "").strip()
    if txt.startswith(PREFIXO_AVARIA):
        lote_limpo = txt[len(PREFIXO_AVARIA):].strip() or "-"
        return True, lote_limpo
    return False, (txt if txt else "-")

def montar_lote_db(lote_digitado, avariado=False):
    limpo = str(lote_digitado or "").strip()
    if limpo.startswith(PREFIXO_AVARIA):
        limpo = limpo[len(PREFIXO_AVARIA):].strip()
    limpo = limpo or "-"
    if avariado:
        return f"{PREFIXO_AVARIA} {limpo}"
    return limpo

# --- COMPONENTE DE LEITOR AO VIVO ---
def renderizar_leitor_ao_vivo(alvo_placeholder="bipe aqui", widget_id="reader_cad"):
    html_scanner = f"""
    <div style="font-family: sans-serif; text-align: center; background: #111827; padding: 12px; border-radius: 10px; border: 1px solid #374151;">
        <div id="status-scan-{widget_id}" style="color: #FBBF24; font-size: 14px; font-weight: 600; margin-bottom: 8px;">
            📷 Iniciando câmera traseira... Aponte para o código de barras
        </div>
        <div id="{widget_id}" style="width: 100%; max-width: 440px; margin: 0 auto; border-radius: 8px; overflow: hidden;"></div>
        <div style="color: #9CA3AF; font-size: 12px; margin-top: 8px;">
            Mantenha a 12–18 cm de distância. A leitura ocorre automaticamente.
        </div>
    </div>

    <script src="https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js"></script>
    <script>
        const statusEl = document.getElementById("status-scan-{widget_id}");
        const filtroPlaceholder = "{alvo_placeholder}".toLowerCase();
        let jaLeu = false;

        function tocarBip() {{
            try {{
                const ctx = new (window.AudioContext || window.webkitAudioContext)();
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = "sine";
                osc.frequency.setValueAtTime(1050, ctx.currentTime);
                gain.gain.setValueAtTime(0.15, ctx.currentTime);
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start();
                osc.stop(ctx.currentTime + 0.12);
            }} catch (e) {{}}
        }}

        function enviarEanParaStreamlit(codigo) {{
            try {{
                const docPai = window.parent.document;
                const inputs = docPai.querySelectorAll('input[type="text"]');
                let campoAlvo = null;

                for (const inp of inputs) {{
                    const ph = (inp.getAttribute("placeholder") || "").toLowerCase();
                    if (ph.includes(filtroPlaceholder)) {{
                        campoAlvo = inp;
                        break;
                    }}
                }}

                if (campoAlvo) {{
                    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
                    setter.call(campoAlvo, codigo);
                    campoAlvo.dispatchEvent(new Event("input", {{ bubbles: true }}));
                    campoAlvo.dispatchEvent(new Event("change", {{ bubbles: true }}));
                    campoAlvo.dispatchEvent(new KeyboardEvent("keydown", {{ key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true }}));
                    campoAlvo.blur();
                }}
            }} catch (err) {{}}
        }}

        const html5QrCode = new Html5Qrcode("{widget_id}");
        const config = {{
            fps: 15,
            qrbox: {{ width: 270, height: 120 }},
            aspectRatio: 1.5,
            formatsToSupport: [
                Html5QrcodeSupportedFormats.EAN_13,
                Html5QrcodeSupportedFormats.EAN_8,
                Html5QrcodeSupportedFormats.UPC_A,
                Html5QrcodeSupportedFormats.UPC_E,
                Html5QrcodeSupportedFormats.CODE_128
            ]
        }};

        html5QrCode.start({{ facingMode: "environment" }}, config, (decodedText) => {{
            if (jaLeu) return;
            jaLeu = true;
            tocarBip();
            statusEl.style.color = "#34D399";
            statusEl.innerText = "✅ Código lido: " + decodedText;
            html5QrCode.stop().catch(() => {{}});
            enviarEanParaStreamlit(decodedText);
        }}).then(() => {{
            statusEl.style.color = "#60A5FA";
            statusEl.innerText = "🎯 Câmera ativa! Centralize o código de barras no quadro";
        }}).catch((err) => {{
            statusEl.style.color = "#F87171";
            statusEl.innerText = "⚠️ Não foi possível abrir a câmera automática. Verifique a permissão do navegador.";
        }});
    </script>
    """
    components.html(html_scanner, height=330)

# --- GERADOR DE ETIQUETAS PROMOCIONAIS EM PDF A4 (GRADE 2x3) ---
def _texto_latin1(texto):
    return str(texto or "").encode("latin-1", "replace").decode("latin-1")

def _desenhar_linha_tracejada(pdf, x1, y1, x2, y2, traco=2.5, espaco=2.0):
    pdf.set_draw_color(156, 163, 175)
    pdf.set_line_width(0.35)
    if abs(y1 - y2) < 0.01:
        x = min(x1, x2)
        fim = max(x1, x2)
        while x < fim:
            pdf.line(x, y1, min(x + traco, fim), y1)
            x += traco + espaco
    elif abs(x1 - x2) < 0.01:
        y = min(y1, y2)
        fim = max(y1, y2)
        while y < fim:
            pdf.line(x1, y, x1, min(y + traco, fim))
            y += traco + espaco

def gerar_pdf_etiquetas_a4(lista_itens_etiqueta):
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=False)

    largura_pagina = 210.0
    altura_pagina = 297.0
    margem_x = 8.0
    margem_y = 8.0
    colunas = 2
    linhas = 3
    por_pagina = colunas * linhas

    largura_celula = (largura_pagina - 2 * margem_x) / colunas
    altura_celula = (altura_pagina - 2 * margem_y) / linhas

    for idx, item in enumerate(lista_itens_etiqueta):
        pos_na_pagina = idx % por_pagina
        if pos_na_pagina == 0:
            pdf.add_page()
            for c in range(colunas + 1):
                gx = margem_x + c * largura_celula
                _desenhar_linha_tracejada(pdf, gx, margem_y, gx, altura_pagina - margem_y)
            for r in range(linhas + 1):
                gy = margem_y + r * altura_celula
                _desenhar_linha_tracejada(pdf, margem_x, gy, largura_pagina - margem_x, gy)

        col = pos_na_pagina % colunas
        row = pos_na_pagina // colunas

        x0 = margem_x + col * largura_celula
        y0 = margem_y + row * altura_celula

        pad_x = 4.5
        pad_y = 4.5
        inner_x = x0 + pad_x
        inner_w = largura_celula - 2 * pad_x

        faixa_h = 15.0
        faixa_y = y0 + pad_y
        pdf.set_fill_color(217, 30, 24)
        pdf.rect(inner_x, faixa_y, inner_w, faixa_h, style="F")

        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 19)
        pdf.set_xy(inner_x, faixa_y + 2.5)
        pdf.cell(inner_w, 10.0, _texto_latin1("PROMOÇÃO"), align="C")

        selo_h = 10.5
        selo_y = faixa_y + faixa_h + 3.0
        desconto_pct = int(round(float_seguro(item.get("Desconto_Pct"), 0.0)))

        if desconto_pct > 0:
            selo_w = 34.0
            selo_x = inner_x + inner_w - selo_w
            pdf.set_fill_color(250, 204, 21)
            pdf.rect(selo_x, selo_y, selo_w, selo_h, style="F")

            pdf.set_text_color(17, 24, 39)
            pdf.set_font("Helvetica", "B", 13)
            pdf.set_xy(selo_x, selo_y + 1.5)
            pdf.cell(selo_w, 7.5, _texto_latin1(f"{desconto_pct}% OFF"), align="C")

        nome_prod = str(item.get("Produto") or "PRODUTO EM OFERTA").strip().upper()
        if len(nome_prod) > 44:
            nome_prod = nome_prod[:41] + "..."
        fonte_nome = 15 if len(nome_prod) <= 22 else 12.5

        nome_y = selo_y + selo_h + 4.5
        pdf.set_text_color(17, 24, 39)
        pdf.set_font("Helvetica", "B", fonte_nome)
        pdf.set_xy(inner_x, nome_y)
        pdf.multi_cell(inner_w, 6.2, _texto_latin1(nome_prod), align="C")

        preco_de = float_seguro(item.get("Preco_De"), 0.0)
        preco_por = float_seguro(item.get("Preco_Por"), 0.0)

        de_y = y0 + 53.0
        if preco_de > 0 and preco_de > preco_por:
            texto_de = f"DE R$ {preco_de:,.2f}".replace(".", ",")
            pdf.set_text_color(107, 114, 128)
            pdf.set_font("Helvetica", "B", 13)
            pdf.set_xy(inner_x, de_y)
            pdf.cell(inner_w, 6.5, _texto_latin1(texto_de), align="C")

            largura_txt_de = pdf.get_string_width(_texto_latin1(texto_de))
            cx_de = inner_x + inner_w / 2.0
            pdf.set_draw_color(107, 114, 128)
            pdf.set_line_width(0.45)
            pdf.line(cx_de - largura_txt_de / 2.0 - 1.0, de_y + 3.3, cx_de + largura_txt_de / 2.0 + 1.0, de_y + 3.3)

        texto_por = f"POR R$ {preco_por:,.2f}".replace(".", ",") if preco_por > 0 else "OFERTA"
        por_y = y0 + 63.0
        pdf.set_text_color(217, 30, 24)
        pdf.set_font("Helvetica", "B", 27)
        pdf.set_xy(inner_x, por_y)
        pdf.cell(inner_w, 13.0, _texto_latin1(texto_por), align="C")

    saida = pdf.output(dest="S")
    if isinstance(saida, str):
        return saida.encode("latin-1")
    return bytes(saida)

# --- 1. LOGIN MULTI-LOJAS, MATRIZ / REDE E SUPER-ADMIN ---
def buscar_rede_por_codigo(codigo):
    codigo = str(codigo or "").strip()
    if not codigo:
        return None

    try:
        res_cod = supabase.table("redes").select("*").ilike("codigo_rede", codigo).limit(1).execute()
        if res_cod.data:
            return res_cod.data[0]
    except Exception:
        pass

    if codigo.isdigit():
        try:
            res_id = supabase.table("redes").select("*").eq("id", int(codigo)).limit(1).execute()
            if res_id.data:
                return res_id.data[0]
        except Exception:
            pass

    return None

def buscar_loja_por_codigo(codigo_loja):
    codigo = str(codigo_loja or "").strip()
    if not codigo:
        return None

    try:
        res_cod = supabase.table("lojas").select("*").ilike("codigo_loja", codigo).limit(1).execute()
        if res_cod.data:
            return res_cod.data[0]
    except Exception:
        pass

    if codigo.isdigit():
        try:
            res_id = supabase.table("lojas").select("*").eq("id", int(codigo)).limit(1).execute()
            if res_id.data:
                return res_id.data[0]
        except Exception:
            pass

    return None

def autenticar_acesso(codigo, senha, modo="loja"):
    senha = str(senha or "").strip()

    if modo == "super_admin":
        if not senha:
            return None, "Informe a Senha Mestra do Super-Admin."
        if senha == obter_senha_super_admin():
            return {
                "tipo": "super_admin",
                "codigo": "SUPERADMIN",
                "senha": senha,
            }, None
        return None, "Senha Mestra incorreta."

    codigo = str(codigo or "").strip()
    if not codigo or not senha:
        return None, "Informe o Código e a Senha de acesso."

    if modo == "rede":
        rede_obj = buscar_rede_por_codigo(codigo)
        if not rede_obj:
            return None, "Código da Rede não encontrado."
        liberado_rede, status_rede_txt, _, _ = avaliar_status_assinatura(rede_obj)
        if not liberado_rede:
            return None, f"Acesso desta rede está bloqueado ({status_rede_txt}). Regularize sua mensalidade."
        if str(rede_obj.get("senha_matriz") or "").strip() != senha:
            return None, "Senha da Matriz incorreta."

        try:
            res_filiais = (
                supabase.table("lojas")
                .select("*")
                .eq("rede_id", rede_obj["id"])
                .eq("ativo", True)
                .order("id")
                .execute()
            )
            filiais = res_filiais.data or []
        except Exception as err_f:
            return None, f"Erro ao consultar filiais da rede: {err_f}"

        if not filiais:
            return None, "Nenhuma filial ativa vinculada a esta rede ainda."

        return {
            "tipo": "rede",
            "rede": rede_obj,
            "filiais": filiais,
            "codigo": codigo,
            "senha": senha,
        }, None

    loja_obj = buscar_loja_por_codigo(codigo)
    if not loja_obj:
        return None, "Código da loja não encontrado. Verifique com o administrador."

    liberado_loja, status_loja_txt, _, _ = avaliar_status_assinatura(loja_obj)
    if not liberado_loja:
        return None, f"Acesso desta loja está bloqueado ({status_loja_txt}). Regularize sua mensalidade."

    loja_id = loja_obj["id"]

    try:
        res_usr = (
            supabase.table("usuarios_loja")
            .select("*")
            .eq("loja_id", loja_id)
            .eq("senha", senha)
            .limit(1)
            .execute()
        )
        if res_usr.data:
            usr = res_usr.data[0]
            if not usr.get("ativo", True):
                return None, "Este acesso de funcionário está desativado."
            return {
                "tipo": "loja",
                "loja": loja_obj,
                "usuario": {
                    "id": usr["id"],
                    "nome": usr["nome"],
                    "cargo": str(usr.get("cargo") or "repositor").lower(),
                },
                "codigo": codigo,
                "senha": senha,
            }, None
    except Exception:
        pass

    if str(loja_obj.get("senha") or "").strip() == senha:
        return {
            "tipo": "loja",
            "loja": loja_obj,
            "usuario": {
                "id": None,
                "nome": f"Admin ({loja_obj['nome_loja']})",
                "cargo": "admin",
            },
            "codigo": codigo,
            "senha": senha,
        }, None

    return None, "Senha incorreta para esta loja. Verifique e tente novamente."

def verificar_login():
    if st.session_state.get("sessao_vp") is not None:
        return True

    param_modo = st.query_params.get("m", "loja")
    param_cod = st.query_params.get("l", "")
    param_senha = st.query_params.get("s", "")
    if (param_cod or param_modo == "super_admin") and param_senha:
        sessao_obj, _ = autenticar_acesso(param_cod, param_senha, modo=param_modo)
        if sessao_obj:
            st.session_state["sessao_vp"] = sessao_obj
            return True

    _, col_centro, _ = st.columns([0.2, 2.6, 0.2])
    with col_centro:
        st.markdown("""
        <div class="vp-topbar">
            <div class="vp-topbar-left">
                <div class="vp-logo-box">📅</div>
                <div>
                    <div class="vp-brand-title">ValidadePro <span class="vp-store-pill">GESTÃO DE ESTOQUE</span></div>
                    <div class="vp-brand-sub">Acesso ao Sistema • Validades, Avarias e Etiquetas</div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

        aba_loja, aba_rede, aba_sa = st.tabs([
            "🏪 Acesso Loja / Equipe",
            "🏢 Painel Matriz / Rede",
            "👑 Super-Admin",
        ])

        with aba_loja:
            with st.form("form_login_loja"):
                codigo_digitado = st.text_input("Código da Loja:", placeholder="Ex: 1 ou mercadinho")
                senha_digitada = st.text_input("Senha (Loja ou Funcionário):", type="password")
                if st.form_submit_button("Entrar na Loja", use_container_width=True, type="primary"):
                    sessao_obj, erro_msg = autenticar_acesso(codigo_digitado, senha_digitada, modo="loja")
                    if sessao_obj:
                        st.session_state["sessao_vp"] = sessao_obj
                        st.query_params["m"] = "loja"
                        st.query_params["l"] = str(codigo_digitado).strip()
                        st.query_params["s"] = str(senha_digitada).strip()
                        st.rerun()
                    else:
                        st.error(erro_msg)

        with aba_rede:
            with st.form("form_login_rede"):
                cod_rede = st.text_input("Código da Rede:", placeholder="Ex: 1 ou central")
                senha_rede = st.text_input("Senha da Matriz:", type="password")
                if st.form_submit_button("Entrar no Painel da Rede", use_container_width=True, type="primary"):
                    sessao_obj, erro_msg = autenticar_acesso(cod_rede, senha_rede, modo="rede")
                    if sessao_obj:
                        st.session_state["sessao_vp"] = sessao_obj
                        st.query_params["m"] = "rede"
                        st.query_params["l"] = str(cod_rede).strip()
                        st.query_params["s"] = str(senha_rede).strip()
                        st.rerun()
                    else:
                        st.error(erro_msg)

        with aba_sa:
            st.caption("Área exclusiva do proprietário do ValidadePro para gerenciar clientes, mensalidades e bloqueios.")
            with st.form("form_login_super_admin"):
                senha_sa = st.text_input("Senha Mestra Super-Admin:", type="password")
                if st.form_submit_button("Acessar Gestão de Clientes", use_container_width=True, type="primary"):
                    sessao_obj, erro_msg = autenticar_acesso("SUPERADMIN", senha_sa, modo="super_admin")
                    if sessao_obj:
                        st.session_state["sessao_vp"] = sessao_obj
                        st.query_params["m"] = "super_admin"
                        st.query_params["l"] = "SUPERADMIN"
                        st.query_params["s"] = str(senha_sa).strip()
                        st.rerun()
                    else:
                        st.error(erro_msg)
    return False

if not verificar_login():
    st.stop()

sessao_atual = st.session_state["sessao_vp"]

# ==============================================================================
# PAINEL DE MENSALIDADES & GESTÃO DE CLIENTES (SUPER-ADMIN)
# ==============================================================================
def _executar_insert_com_fallback_saas(tabela, dados_completos, campos_opcionais):
    try:
        supabase.table(tabela).insert(dados_completos).execute()
        return True, None
    except Exception:
        dados_enxutos = dict(dados_completos)
        for campo in campos_opcionais:
            dados_enxutos.pop(campo, None)
        try:
            supabase.table(tabela).insert(dados_enxutos).execute()
            return True, "Salvo sem colunas de mensalidade (rode o SQL de atualização no Supabase para ativar vencimento/valor)."
        except Exception as err2:
            return False, str(err2)

def _executar_update_com_fallback_saas(tabela, reg_id, dados_completos, campos_opcionais):
    try:
        supabase.table(tabela).update(dados_completos).eq("id", reg_id).execute()
        return True, None
    except Exception:
        dados_enxutos = dict(dados_completos)
        for campo in campos_opcionais:
            dados_enxutos.pop(campo, None)
        try:
            supabase.table(tabela).update(dados_enxutos).eq("id", reg_id).execute()
            return True, "Atualizado sem colunas de mensalidade (rode o SQL de atualização no Supabase)."
        except Exception as err2:
            return False, str(err2)

def renderizar_painel_super_admin(sessao):
    col_t, col_s = st.columns([5, 1])
    with col_t:
        st.markdown("""
        <div class="vp-topbar">
            <div class="vp-topbar-left">
                <div class="vp-logo-box">👑</div>
                <div>
                    <div class="vp-brand-title">ValidadePro <span class="vp-store-pill">SUPER-ADMIN</span></div>
                    <div class="vp-brand-sub">Gestão de Clientes • Mensalidades e Bloqueios</div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    if col_s.button("Sair 🔒", use_container_width=True):
        st.session_state["sessao_vp"] = None
        st.query_params.clear()
        st.rerun()

    try:
        todas_lojas = supabase.table("lojas").select("*").order("id").execute().data or []
    except Exception as err_l:
        st.error(f"Erro ao carregar lojas: {err_l}")
        todas_lojas = []

    try:
        todas_redes = supabase.table("redes").select("*").order("id").execute().data or []
    except Exception:
        todas_redes = []

    try:
        todos_usuarios = supabase.table("usuarios_loja").select("id, loja_id, ativo").execute().data or []
    except Exception:
        todos_usuarios = []

    try:
        todos_prods_meta = supabase.table("produtos").select("id, loja_id").execute().data or []
    except Exception:
        todos_prods_meta = []

    mapa_redes_nome = {r["id"]: r["nome_rede"] for r in todas_redes}
    contagem_usr_loja = {}
    for u in todos_usuarios:
        lid = u.get("loja_id")
        contagem_usr_loja[lid] = contagem_usr_loja.get(lid, 0) + 1

    contagem_prod_loja = {}
    for p in todos_prods_meta:
        lid = p.get("loja_id")
        contagem_prod_loja[lid] = contagem_prod_loja.get(lid, 0) + 1

    lojas_ativas = 0
    lojas_vencidas_ou_alertas = 0
    mrr_lojas = 0.0
    linhas_lojas_saas = []

    for lj in todas_lojas:
        liberado, status_txt, d_venc, dias_venc = avaliar_status_assinatura(lj)
        val_mensal = float_seguro(lj.get("valor_mensal"), 0.0)
        if liberado:
            lojas_ativas += 1
            mrr_lojas += val_mensal
        if not liberado or (dias_venc is not None and dias_venc <= 5):
            lojas_vencidas_ou_alertas += 1

        linhas_lojas_saas.append({
            "ID": lj["id"],
            "Código": lj.get("codigo_loja") or str(lj["id"]),
            "Loja": lj["nome_loja"],
            "Rede / Matriz": mapa_redes_nome.get(lj.get("rede_id"), "Avulsa"),
            "Mensalidade (R$)": val_mensal,
            "Vencimento": d_venc.strftime("%d/%m/%Y") if d_venc else "—",
            "Status Acesso": status_txt,
            "Equipe": contagem_usr_loja.get(lj["id"], 0),
            "Lotes Ativos": contagem_prod_loja.get(lj["id"], 0),
        })

    redes_ativas = 0
    mrr_redes = 0.0
    linhas_redes_saas = []
    for rd in todas_redes:
        liberado_r, status_r_txt, d_venc_r, dias_venc_r = avaliar_status_assinatura(rd)
        val_mensal_r = float_seguro(rd.get("valor_mensal"), 0.0)
        if liberado_r:
            redes_ativas += 1
            mrr_redes += val_mensal_r
        if not liberado_r or (dias_venc_r is not None and dias_venc_r <= 5):
            lojas_vencidas_ou_alertas += 1

        qtd_filiais_r = sum(1 for x in todas_lojas if x.get("rede_id") == rd["id"])
        linhas_redes_saas.append({
            "ID": rd["id"],
            "Código Rede": rd.get("codigo_rede") or str(rd["id"]),
            "Nome da Rede": rd["nome_rede"],
            "Filiais": qtd_filiais_r,
            "Mensalidade (R$)": val_mensal_r,
            "Vencimento": d_venc_r.strftime("%d/%m/%Y") if d_venc_r else "—",
            "Status Acesso": status_r_txt,
        })

    mrr_total = mrr_lojas + mrr_redes

    k1, k2, k3 = st.columns(3)
    k1.metric("🏪 Lojas Ativas", f"{lojas_ativas} / {len(todas_lojas)}")
    k2.metric("🏢 Redes Ativas", f"{redes_ativas} / {len(todas_redes)}")
    k3.metric("💰 Receita Mensal", f"R$ {mrr_total:,.2f}")

    k4, k5 = st.columns(2)
    k4.metric("⚠️ Vencidas / ≤ 5 dias", lojas_vencidas_ou_alertas)
    k5.metric("👥 Usuários Totais", len(todos_usuarios))

    st.divider()

    aba_sa_lojas, aba_sa_redes, aba_sa_novo = st.tabs([
        "🏪 Gerenciar Lojas Clientes",
        "🏢 Gerenciar Redes / Matrizes",
        "➕ Cadastrar Nova Loja ou Rede",
    ])

    with aba_sa_lojas:
        if linhas_lojas_saas:
            df_sa_lojas = pd.DataFrame(linhas_lojas_saas)
            st.dataframe(
                df_sa_lojas,
                use_container_width=True,
                hide_index=True,
                column_config={"Mensalidade (R$)": st.column_config.NumberColumn(format="R$ %.2f")},
            )

            st.subheader("⚙️ Ações Rápidas & Edição de Loja")
            mapa_lojas_edit = {
                f"ID {lj['id']} — {lj['nome_loja']} (Cód: {lj.get('codigo_loja') or lj['id']})": lj
                for lj in todas_lojas
            }
            loja_sel_lbl = st.selectbox("Selecione a loja para gerenciar:", list(mapa_lojas_edit.keys()), key="sa_sel_loja")
            loja_alvo = mapa_lojas_edit[loja_sel_lbl]
            id_lj = int(loja_alvo["id"])

            b_ren, b_tog = st.columns(2)
            if b_ren.button("💳 Renovar +30 Dias", key=f"sa_ren_lj_{id_lj}", use_container_width=True, type="primary"):
                base_data = date.today()
                d_existente = parse_data_segura(loja_alvo.get("vencimento_assinatura"), padrao=None)
                if d_existente and d_existente > base_data:
                    base_data = d_existente
                novo_venc = (base_data + timedelta(days=30)).strftime("%Y-%m-%d")
                ok_up, aviso_up = _executar_update_com_fallback_saas(
                    "lojas",
                    id_lj,
                    {"ativo": True, "vencimento_assinatura": novo_venc},
                    ["vencimento_assinatura"],
                )
                if ok_up:
                    st.toast(f"Acesso de {loja_alvo['nome_loja']} renovado até {novo_venc}!", icon="💳")
                    if aviso_up:
                        st.warning(aviso_up)
                    st.rerun()
                else:
                    st.error(aviso_up)

            ativo_lj_atual = bool(loja_alvo.get("ativo", True))
            lbl_tog_lj = "⏸️ Suspender Loja" if ativo_lj_atual else "▶️ Reativar Loja"
            if b_tog.button(lbl_tog_lj, key=f"sa_tog_lj_{id_lj}", use_container_width=True):
                try:
                    supabase.table("lojas").update({"ativo": not ativo_lj_atual}).eq("id", id_lj).execute()
                    st.toast(f"Status de {loja_alvo['nome_loja']} alterado!", icon="✅")
                    st.rerun()
                except Exception as err_tog:
                    st.error(f"Erro ao alterar status da loja: {err_tog}")

            b_ent, b_del = st.columns(2)
            if b_ent.button("🔑 Acessar Painel da Loja", key=f"sa_ent_lj_{id_lj}", use_container_width=True):
                st.session_state["sessao_vp"] = {
                    "tipo": "loja",
                    "loja": loja_alvo,
                    "usuario": {
                        "id": None,
                        "nome": "Suporte Super-Admin",
                        "cargo": "admin",
                    },
                    "codigo": str(loja_alvo.get("codigo_loja") or loja_alvo["id"]),
                    "senha": loja_alvo["senha"],
                    "retorno_super_admin": sessao,
                }
                st.rerun()

            with b_del:
                confirmar_del_lj = st.checkbox("Confirmar exclusão", key=f"sa_chk_del_lj_{id_lj}")
                if st.button("🗑️ Excluir Loja", key=f"sa_del_lj_{id_lj}", disabled=not confirmar_del_lj, use_container_width=True):
                    try:
                        supabase.table("produtos").delete().eq("loja_id", id_lj).execute()
                        supabase.table("auditoria_estoque").delete().eq("loja_id", id_lj).execute()
                        supabase.table("usuarios_loja").delete().eq("loja_id", id_lj).execute()
                        supabase.table("lojas").delete().eq("id", id_lj).execute()
                        st.toast(f"Loja {loja_alvo['nome_loja']} removida!", icon="🗑️")
                        st.rerun()
                    except Exception as err_del_lj:
                        st.error(f"Erro ao excluir loja (verifique permissões DELETE / FK no Supabase): {err_del_lj}")

            with st.form(f"form_sa_editar_loja_{id_lj}"):
                e1, e2 = st.columns([2, 1])
                ed_nome_lj = e1.text_input("Nome da Loja *", value=loja_alvo["nome_loja"])
                ed_cod_lj = e2.text_input("Código de Acesso *", value=str(loja_alvo.get("codigo_loja") or loja_alvo["id"]))

                e3, e4 = st.columns(2)
                ed_senha_lj = e3.text_input("Senha Admin da Loja *", value=str(loja_alvo.get("senha") or ""))
                ed_tg_lj = e4.text_input("Telegram Chat ID", value=str(loja_alvo.get("telegram_chat_id") or ""))

                opcoes_rede_vinculo = {"Sem Rede (Loja Avulsa)": None}
                for rd in todas_redes:
                    opcoes_rede_vinculo[f"{rd['nome_rede']} (ID {rd['id']})"] = rd["id"]
                rede_atual_id = loja_alvo.get("rede_id")
                idx_rede_atual = 0
                for idx_r, val_r in enumerate(opcoes_rede_vinculo.values()):
                    if val_r == rede_atual_id:
                        idx_rede_atual = idx_r
                        break
                ed_rede_lbl = st.selectbox("Rede / Matriz vinculada", list(opcoes_rede_vinculo.keys()), index=idx_rede_atual)

                e6, e7 = st.columns(2)
                ed_valor_lj = e6.number_input("Mensalidade (R$)", min_value=0.0, value=float_seguro(loja_alvo.get("valor_mensal"), 99.90), step=10.0, format="%.2f")
                venc_padrao_ed = parse_data_segura(loja_alvo.get("vencimento_assinatura"), padrao=date.today() + timedelta(days=30))
                ed_venc_lj = e7.date_input("Vencimento Mensalidade", value=venc_padrao_ed)

                if st.form_submit_button("💾 Salvar Alterações da Loja", type="primary", use_container_width=True):
                    if ed_nome_lj.strip() and ed_cod_lj.strip() and ed_senha_lj.strip():
                        payload_up = {
                            "nome_loja": ed_nome_lj.strip(),
                            "codigo_loja": ed_cod_lj.strip(),
                            "senha": ed_senha_lj.strip(),
                            "telegram_chat_id": ed_tg_lj.strip() or None,
                            "rede_id": opcoes_rede_vinculo[ed_rede_lbl],
                            "valor_mensal": float(ed_valor_lj),
                            "vencimento_assinatura": ed_venc_lj.strftime("%Y-%m-%d"),
                        }
                        ok_up, aviso_up = _executar_update_com_fallback_saas(
                            "lojas",
                            id_lj,
                            payload_up,
                            ["valor_mensal", "vencimento_assinatura"],
                        )
                        if ok_up:
                            st.success("Dados da loja atualizados!")
                            if aviso_up:
                                st.warning(aviso_up)
                            st.rerun()
                        else:
                            st.error(aviso_up)
                    else:
                        st.error("Nome, Código de Acesso e Senha são obrigatórios.")
        else:
            st.info("Nenhuma loja cadastrada ainda.")

    with aba_sa_redes:
        if linhas_redes_saas:
            df_sa_redes = pd.DataFrame(linhas_redes_saas)
            st.dataframe(
                df_sa_redes,
                use_container_width=True,
                hide_index=True,
                column_config={"Mensalidade (R$)": st.column_config.NumberColumn(format="R$ %.2f")},
            )

            mapa_redes_edit = {
                f"ID {rd['id']} — {rd['nome_rede']} (Cód: {rd.get('codigo_rede') or rd['id']})": rd
                for rd in todas_redes
            }
            rede_sel_lbl = st.selectbox("Selecione a rede para gerenciar:", list(mapa_redes_edit.keys()), key="sa_sel_rede")
            rede_alvo = mapa_redes_edit[rede_sel_lbl]
            id_rd = int(rede_alvo["id"])

            r_ren, r_tog = st.columns(2)
            if r_ren.button("💳 Renovar Rede +30 Dias", key=f"sa_ren_rd_{id_rd}", use_container_width=True, type="primary"):
                base_r = date.today()
                d_ex_r = parse_data_segura(rede_alvo.get("vencimento_assinatura"), padrao=None)
                if d_ex_r and d_ex_r > base_r:
                    base_r = d_ex_r
                novo_venc_r = (base_r + timedelta(days=30)).strftime("%Y-%m-%d")
                ok_up, aviso_up = _executar_update_com_fallback_saas(
                    "redes",
                    id_rd,
                    {"ativo": True, "vencimento_assinatura": novo_venc_r},
                    ["vencimento_assinatura"],
                )
                if ok_up:
                    st.toast(f"Acesso da rede {rede_alvo['nome_rede']} renovado até {novo_venc_r}!", icon="💳")
                    if aviso_up:
                        st.warning(aviso_up)
                    st.rerun()
                else:
                    st.error(aviso_up)

            ativo_rd_atual = bool(rede_alvo.get("ativo", True))
            lbl_tog_rd = "⏸️ Suspender Rede" if ativo_rd_atual else "▶️ Reativar Rede"
            if r_tog.button(lbl_tog_rd, key=f"sa_tog_rd_{id_rd}", use_container_width=True):
                try:
                    supabase.table("redes").update({"ativo": not ativo_rd_atual}).eq("id", id_rd).execute()
                    st.toast(f"Status da rede {rede_alvo['nome_rede']} alterado!", icon="✅")
                    st.rerun()
                except Exception as err_tr:
                    st.error(f"Erro ao alterar status da rede: {err_tr}")

            filiais_da_rede = [f for f in todas_lojas if f.get("rede_id") == id_rd and f.get("ativo", True)]
            if st.button("🏢 Abrir Painel da Matriz", key=f"sa_ent_rd_{id_rd}", disabled=not filiais_da_rede, use_container_width=True):
                st.session_state["sessao_vp"] = {
                    "tipo": "rede",
                    "rede": rede_alvo,
                    "filiais": filiais_da_rede,
                    "codigo": str(rede_alvo.get("codigo_rede") or rede_alvo["id"]),
                    "senha": rede_alvo["senha_matriz"],
                    "retorno_super_admin": sessao,
                }
                st.rerun()

            with st.form(f"form_sa_editar_rede_{id_rd}"):
                rc1, rc2 = st.columns([2, 1])
                ed_nome_rd = rc1.text_input("Nome da Rede *", value=rede_alvo["nome_rede"])
                ed_cod_rd = rc2.text_input("Código da Rede *", value=str(rede_alvo.get("codigo_rede") or rede_alvo["id"]))

                rc3, rc4, rc5 = st.columns(3)
                ed_senha_rd = rc3.text_input("Senha da Matriz *", value=str(rede_alvo.get("senha_matriz") or ""))
                ed_valor_rd = rc4.number_input("Mensalidade Rede (R$)", min_value=0.0, value=float_seguro(rede_alvo.get("valor_mensal"), 299.90), step=25.0, format="%.2f")
                venc_r_ed = parse_data_segura(rede_alvo.get("vencimento_assinatura"), padrao=date.today() + timedelta(days=30))
                ed_venc_rd = rc5.date_input("Vencimento Rede", value=venc_r_ed)

                if st.form_submit_button("💾 Salvar Alterações da Rede", type="primary", use_container_width=True):
                    if ed_nome_rd.strip() and ed_cod_rd.strip() and ed_senha_rd.strip():
                        payload_rd = {
                            "nome_rede": ed_nome_rd.strip(),
                            "codigo_rede": ed_cod_rd.strip(),
                            "senha_matriz": ed_senha_rd.strip(),
                            "valor_mensal": float(ed_valor_rd),
                            "vencimento_assinatura": ed_venc_rd.strftime("%Y-%m-%d"),
                        }
                        ok_up, aviso_up = _executar_update_com_fallback_saas(
                            "redes",
                            id_rd,
                            payload_rd,
                            ["valor_mensal", "vencimento_assinatura"],
                        )
                        if ok_up:
                            st.success("Dados da rede atualizados!")
                            if aviso_up:
                                st.warning(aviso_up)
                            st.rerun()
                        else:
                            st.error(aviso_up)
                    else:
                        st.error("Nome, Código e Senha da Matriz são obrigatórios.")
        else:
            st.info("Nenhuma rede cadastrada ainda.")

    with aba_sa_novo:
        st.info("✅ **Acesso Único Completo:** todas as lojas e redes cadastradas já recebem 100% das funcionalidades liberadas automaticamente.")
        aba_n_lj, aba_n_rd = st.tabs(["🏪 Nova Loja / Filial", "🏢 Nova Rede / Matriz"])

        with aba_n_lj:
            with st.form("form_sa_nova_loja"):
                nl_nome = st.text_input("Nome do Mercado / Loja *", placeholder="Ex: Supermercado Bom Preço")
                c_l1, c_l2 = st.columns(2)
                nl_cod = c_l1.text_input("Código de Login da Loja *", placeholder="Ex: bompreco")
                nl_senha = c_l2.text_input("Senha Admin da Loja *", placeholder="Ex: 123456")
                nl_tg = st.text_input("Chat ID Telegram (opcional)", placeholder="Ex: -100123456789")

                opcoes_rd_novo = {"Sem Rede (Loja Avulsa)": None}
                for rd in todas_redes:
                    opcoes_rd_novo[f"{rd['nome_rede']} (ID {rd['id']})"] = rd["id"]
                nl_rede_lbl = st.selectbox("Vincular a uma Rede (opcional):", list(opcoes_rd_novo.keys()))

                c_vl, c_vc = st.columns(2)
                nl_valor = c_vl.number_input("Valor Mensalidade (R$)", min_value=0.0, value=99.90, step=10.0, format="%.2f")
                nl_venc = c_vc.date_input("1º Vencimento", value=date.today() + timedelta(days=30))

                if st.form_submit_button("➕ Criar Loja Agora", type="primary", use_container_width=True):
                    if nl_nome.strip() and nl_cod.strip() and nl_senha.strip():
                        novo_payload_lj = {
                            "nome_loja": nl_nome.strip(),
                            "codigo_loja": nl_cod.strip(),
                            "senha": nl_senha.strip(),
                            "telegram_chat_id": nl_tg.strip() or None,
                            "rede_id": opcoes_rd_novo[nl_rede_lbl],
                            "ativo": True,
                            "valor_mensal": float(nl_valor),
                            "vencimento_assinatura": nl_venc.strftime("%Y-%m-%d"),
                        }
                        ok_ins, aviso_ins = _executar_insert_com_fallback_saas(
                            "lojas",
                            novo_payload_lj,
                            ["valor_mensal", "vencimento_assinatura"],
                        )
                        if ok_ins:
                            st.success(f"Loja '{nl_nome}' criada com acesso completo! Login: `{nl_cod}`")
                            if aviso_ins:
                                st.warning(aviso_ins)
                            st.rerun()
                        else:
                            st.error(f"Erro ao criar loja: {aviso_ins}")
                    else:
                        st.error("Preencha Nome, Código de Login e Senha.")

        with aba_n_rd:
            with st.form("form_sa_nova_rede"):
                nr_nome = st.text_input("Nome da Rede *", placeholder="Ex: Grupo SuperCenter")
                c_r1, c_r2 = st.columns(2)
                nr_cod = c_r1.text_input("Código de Login da Rede *", placeholder="Ex: supercenter")
                nr_senha = c_r2.text_input("Senha da Matriz *", placeholder="Ex: matriz2026")

                r_vl, r_vc = st.columns(2)
                nr_valor = r_vl.number_input("Valor Mensalidade (R$)", min_value=0.0, value=299.90, step=25.0, format="%.2f")
                nr_venc = r_vc.date_input("1º Vencimento", value=date.today() + timedelta(days=30), key="nr_venc_dt")

                if st.form_submit_button("➕ Criar Rede Agora", type="primary", use_container_width=True):
                    if nr_nome.strip() and nr_cod.strip() and nr_senha.strip():
                        novo_payload_rd = {
                            "nome_rede": nr_nome.strip(),
                            "codigo_rede": nr_cod.strip(),
                            "senha_matriz": nr_senha.strip(),
                            "ativo": True,
                            "valor_mensal": float(nr_valor),
                            "vencimento_assinatura": nr_venc.strftime("%Y-%m-%d"),
                        }
                        ok_ins, aviso_ins = _executar_insert_com_fallback_saas(
                            "redes",
                            novo_payload_rd,
                            ["valor_mensal", "vencimento_assinatura"],
                        )
                        if ok_ins:
                            st.success(f"Rede '{nr_nome}' criada! Depois vincule as filiais na aba 'Gerenciar Lojas'.")
                            if aviso_ins:
                                st.warning(aviso_ins)
                            st.rerun()
                        else:
                            st.error(f"Erro ao criar rede: {aviso_ins}")
                    else:
                        st.error("Preencha Nome, Código e Senha da Matriz.")

if sessao_atual["tipo"] == "super_admin":
    renderizar_painel_super_admin(sessao_atual)
    st.stop()

# ==============================================================================
# VISÃO CONSOLIDADA DA REDE (MATRIZ + FILIAIS)
# ==============================================================================
def renderizar_painel_rede(sessao):
    rede = sessao["rede"]
    filiais = sessao["filiais"]
    hoje = date.today()
    tem_retorno_sa = sessao.get("retorno_super_admin") is not None

    if tem_retorno_sa:
        col_t, col_voltar_sa, col_s = st.columns([4, 1.4, 1])
        if col_voltar_sa.button("👑 Super-Admin", use_container_width=True):
            st.session_state["sessao_vp"] = sessao["retorno_super_admin"]
            st.rerun()
    else:
        col_t, col_s = st.columns([5, 1])

    with col_t:
        st.markdown(f"""
        <div class="vp-topbar">
            <div class="vp-topbar-left">
                <div class="vp-logo-box">🏢</div>
                <div>
                    <div class="vp-brand-title">{rede['nome_rede']} <span class="vp-store-pill">MATRIZ / REDE</span></div>
                    <div class="vp-brand-sub">Visão Consolidada Multi-Loja • {len(filiais)} filial(is) conectada(s)</div>
                </div>
            </div>
        </div>
        """, unsafe_allow_html=True)

    if col_s.button("Sair 🔒", use_container_width=True):
        st.session_state["sessao_vp"] = None
        st.query_params.clear()
        st.rerun()

    ids_filiais = [f["id"] for f in filiais]
    mapa_nomes_filiais = {f["id"]: f["nome_loja"] for f in filiais}

    try:
        res_prods = supabase.table("produtos").select("*").in_("loja_id", ids_filiais).execute()
        todos_produtos = res_prods.data or []
    except Exception as err_p:
        st.error(f"Erro ao carregar produtos da rede: {err_p}")
        todos_produtos = []

    try:
        res_aud = (
            supabase.table("auditoria_estoque")
            .select("*")
            .in_("loja_id", ids_filiais)
            .order("criado_em", desc=True)
            .limit(2000)
            .execute()
        )
        todas_auditorias = res_aud.data or []
    except Exception:
        todas_auditorias = []

    opcoes_escopo = ["🌐 Toda a Rede (Consolidado)"] + [
        f"🏪 {f['nome_loja']} (Cód: {f.get('codigo_loja') or f['id']})" for f in filiais
    ]
    escopo_selecionado = st.selectbox("Visualizar indicadores de:", opcoes_escopo)

    if escopo_selecionado == "🌐 Toda a Rede (Consolidado)":
        ids_filtro = set(ids_filiais)
    else:
        idx_f = opcoes_escopo.index(escopo_selecionado) - 1
        ids_filtro = {filiais[idx_f]["id"]}

    prods_filtrados = [p for p in todos_produtos if p["loja_id"] in ids_filtro]
    aud_filtradas = [a for a in todas_auditorias if a["loja_id"] in ids_filtro]

    total_lotes = len(prods_filtrados)
    vencidos = 0
    urgentes = 0
    atencao = 0
    risco_30d = 0.0

    linhas_criticas_rede = []
    resumo_por_filial = {
        f["id"]: {
            "Filial": f["nome_loja"],
            "Lotes Ativos": 0,
            "Vencidos": 0,
            "Urgentes (≤7d)": 0,
            "Risco ≤30d (R$)": 0.0,
            "Prejuízo Evitado (R$)": 0.0,
            "Perda Descarte (R$)": 0.0,
        }
        for f in filiais
    }

    for p in todos_produtos:
        fid = p["loja_id"]
        if fid not in resumo_por_filial:
            continue
        d_val = parse_data_segura(p.get("validade"), padrao=hoje)
        dias = (d_val - hoje).days
        custo = float_seguro(p.get("preco_custo"), 0.0)
        qtd = int_seguro(p.get("quantidade"), 1, minimo=0)
        val_lote = custo * qtd
        eh_avariado, lote_exib = extrair_info_lote(p.get("lote"))

        resumo_por_filial[fid]["Lotes Ativos"] += 1
        if dias < 0:
            resumo_por_filial[fid]["Vencidos"] += 1
            resumo_por_filial[fid]["Risco ≤30d (R$)"] += val_lote
        elif eh_avariado or dias <= 7:
            resumo_por_filial[fid]["Urgentes (≤7d)"] += 1
            resumo_por_filial[fid]["Risco ≤30d (R$)"] += val_lote
        elif dias <= 30:
            resumo_por_filial[fid]["Risco ≤30d (R$)"] += val_lote

        if fid in ids_filtro:
            if dias < 0:
                vencidos += 1
                risco_30d += val_lote
                st_txt = "🔴 VENCIDO"
            elif eh_avariado:
                urgentes += 1
                risco_30d += val_lote
                st_txt = "🟣 AVARIADO"
            elif dias <= 7:
                urgentes += 1
                risco_30d += val_lote
                st_txt = "🟠 URGENTE"
            elif dias <= 30:
                atencao += 1
                risco_30d += val_lote
                st_txt = "🟡 ATENÇÃO"
            else:
                st_txt = "🟢 OK"

            if dias <= 30 or eh_avariado:
                linhas_criticas_rede.append({
                    "Filial": mapa_nomes_filiais.get(fid, str(fid)),
                    "Status": st_txt,
                    "Produto": p["nome"],
                    "Lote": lote_exib,
                    "Qtd": qtd,
                    "Total Risco (R$)": val_lote,
                    "Validade": d_val.strftime("%d/%m/%Y"),
                    "Dias Restantes": dias,
                })

    for a in todas_auditorias:
        fid = a["loja_id"]
        if fid not in resumo_por_filial:
            continue
        if a.get("acao") == "BAIXA":
            motivo = str(a.get("motivo") or "")
            val = float_seguro(a.get("valor_total"), 0.0)
            if "Promoção" in motivo:
                resumo_por_filial[fid]["Prejuízo Evitado (R$)"] += val
            elif "Perda" in motivo or "Avaria" in motivo:
                resumo_por_filial[fid]["Perda Descarte (R$)"] += val

    evitado_escopo = sum(
        float_seguro(a.get("valor_total"), 0.0)
        for a in aud_filtradas
        if a.get("acao") == "BAIXA" and "Promoção" in str(a.get("motivo") or "")
    )
    perda_escopo = sum(
        float_seguro(a.get("valor_total"), 0.0)
        for a in aud_filtradas
        if a.get("acao") == "BAIXA" and ("Perda" in str(a.get("motivo") or "") or "Avaria" in str(a.get("motivo") or ""))
    )

    k1, k2, k3 = st.columns(3)
    k1.metric("📦 Lotes Ativos", total_lotes)
    k2.metric("🔴 Vencidos", vencidos)
    k3.metric("🟠 Urgentes / Avarias", urgentes)

    k4, k5, k6 = st.columns(3)
    k4.metric("🟡 Atenção (≤30d)", atencao)
    k5.metric("💰 Capital em Risco", f"R$ {risco_30d:,.2f}")
    k6.metric(
        "🛡️ Prejuízo Evitado",
        f"R$ {evitado_escopo:,.2f}",
        delta=f"-R$ {perda_escopo:,.2f} perda" if perda_escopo > 0 else None,
        delta_color="inverse",
    )

    st.divider()

    st.subheader("📊 Comparativo & Ranking de Eficiência por Filial")
    lista_ranking = []
    for _, info in resumo_por_filial.items():
        mov_critica = info["Prejuízo Evitado (R$)"] + info["Perda Descarte (R$)"]
        eficiencia = (info["Prejuízo Evitado (R$)"] / mov_critica * 100.0) if mov_critica > 0 else 100.0
        info["Eficiência (%)"] = round(eficiencia, 1)
        lista_ranking.append(info)

    df_rank = pd.DataFrame(lista_ranking).sort_values(by=["Risco ≤30d (R$)", "Vencidos"], ascending=[False, False])
    st.dataframe(
        df_rank,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Risco ≤30d (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
            "Prejuízo Evitado (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
            "Perda Descarte (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
            "Eficiência (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
        },
    )

    with st.expander("🔑 Acessar Operação de uma Filial Específica"):
        mapa_filiais_obj = {f"{f['nome_loja']} (Cód: {f.get('codigo_loja') or f['id']})": f for f in filiais}
        filial_escolhida_label = st.selectbox("Escolha a filial para abrir o painel operacional:", list(mapa_filiais_obj.keys()))
        if st.button("Abrir Filial ➡️", use_container_width=True, type="primary"):
            f_obj = mapa_filiais_obj[filial_escolhida_label]
            st.session_state["sessao_vp"] = {
                "tipo": "loja",
                "loja": f_obj,
                "usuario": {
                    "id": None,
                    "nome": f"Diretoria ({rede['nome_rede']})",
                    "cargo": "admin",
                },
                "codigo": str(f_obj.get("codigo_loja") or f_obj["id"]),
                "senha": f_obj["senha"],
                "retorno_rede": sessao,
            }
            st.rerun()

    st.divider()

    st.subheader("🚨 Radar Crítico da Rede (Vencidos, Avariados e ≤ 30 dias)")
    if linhas_criticas_rede:
        df_crit_rede = pd.DataFrame(linhas_criticas_rede).sort_values(by="Dias Restantes")
        st.dataframe(
            df_crit_rede,
            use_container_width=True,
            hide_index=True,
            column_config={"Total Risco (R$)": st.column_config.NumberColumn(format="R$ %.2f")},
        )
    else:
        st.success("Nenhum produto vencido, avariado ou crítico (≤ 30 dias) nas filiais selecionadas!")

if sessao_atual["tipo"] == "rede":
    renderizar_painel_rede(sessao_atual)
    st.stop()

# ==============================================================================
# PAINEL OPERACIONAL DA LOJA (ADMIN / GERENTE / REPOSITOR)
# ==============================================================================
loja = sessao_atual["loja"]
usuario = sessao_atual["usuario"]
LOJA_ID = loja["id"]
CARGO = usuario["cargo"]

PODE_VER_CUSTOS = CARGO in ("admin", "gerente")
PODE_IMPORTAR_LOTE = CARGO in ("admin", "gerente")
PODE_EDITAR = CARGO in ("admin", "gerente")
PODE_ENVIAR_TELEGRAM = CARGO in ("admin", "gerente")
PODE_GERENCIAR_EQUIPE = CARGO == "admin"
PODE_EXCLUIR_AUDITORIA = CARGO == "admin"

LABELS_CARGO = {
    "admin": "👑 Admin / Dono",
    "gerente": "🛡️ Gerente",
    "repositor": "📦 Repositor",
}

st.session_state.setdefault("navegacao_topo", "Estoque")
st.session_state.setdefault("filtro_status_select", "Todos")
st.session_state.setdefault("forcar_abrir_cadastro", False)
st.session_state.setdefault("forcar_abrir_gondola", False)
st.session_state.setdefault("forcar_abrir_etiquetas", False)

# --- 2. AUDITORIA DE MOVIMENTAÇÕES ---
def registrar_auditoria(acao, produto_nome, lote="-", quantidade=0, valor_total=0.0, motivo="", detalhes=""):
    try:
        supabase.table("auditoria_estoque").insert({
            "loja_id": LOJA_ID,
            "usuario_nome": usuario["nome"],
            "usuario_cargo": CARGO,
            "acao": acao,
            "motivo": motivo or None,
            "produto_nome": produto_nome,
            "lote": lote or "-",
            "quantidade": int(quantidade),
            "valor_total": round(float(valor_total), 2),
            "detalhes": detalhes or None,
        }).execute()
    except Exception:
        pass

def listar_auditoria(limite=1500):
    try:
        res = (
            supabase.table("auditoria_estoque")
            .select("*")
            .eq("loja_id", LOJA_ID)
            .order("criado_em", desc=True)
            .limit(limite)
            .execute()
        )
        return res.data or []
    except Exception:
        return []

def excluir_registros_auditoria(ids_registros=None, limpar_tudo=False, label_periodo=""):
    if not PODE_EXCLUIR_AUDITORIA:
        return False, "Apenas administradores podem excluir registros do histórico."
    try:
        if limpar_tudo:
            supabase.table("auditoria_estoque").delete().eq("loja_id", LOJA_ID).execute()
            return True, "Todo o histórico e auditoria desta loja foram excluídos."
        if ids_registros:
            ids_limpos = [int(i) for i in ids_registros]
            supabase.table("auditoria_estoque").delete().eq("loja_id", LOJA_ID).in_("id", ids_limpos).execute()
            if label_periodo:
                return True, f"Histórico de {label_periodo} ({len(ids_limpos)} registro(s)) excluído com sucesso."
            return True, f"{len(ids_limpos)} registro(s) excluído(s) do histórico."
        return False, "Nenhum registro selecionado para exclusão."
    except Exception as err:
        return False, f"Erro ao excluir registros (verifique permissão DELETE no Supabase): {err}"

# --- 3. SUGESTÃO AUTOMÁTICA DE DESCONTO E ETIQUETA ---
def calcular_sugestao_promocao(dias_restantes, custo_unit, preco_venda_cadastrado=None, avariado=False):
    custo = max(0.0, float_seguro(custo_unit, 0.0))
    venda_cad = float_seguro(preco_venda_cadastrado, 0.0)

    if venda_cad > 0:
        preco_base = venda_cad
    elif custo > 0:
        preco_base = round(custo * 1.35, 2)
    else:
        preco_base = 0.0

    if dias_restantes < 0:
        return {
            "resumo": "⛔ Retirar da gôndola (vencido)",
            "etiqueta": "",
            "desconto_pct": 0,
            "preco_de": preco_base,
            "preco_por": preco_base,
        }

    if dias_restantes > 30 and not avariado:
        return {
            "resumo": "— Manter preço normal",
            "etiqueta": "",
            "desconto_pct": 0,
            "preco_de": preco_base,
            "preco_por": preco_base,
        }

    if dias_restantes <= 7:
        pct_sugerido = 40
    elif avariado or dias_restantes <= 15:
        pct_sugerido = 25
    else:
        pct_sugerido = 15

    tag_avaria = " [Avaria]" if avariado else ""

    if preco_base <= 0:
        return {
            "resumo": f"🏷️ Sugerido {pct_sugerido}% OFF{tag_avaria} (informe preço/custo)",
            "etiqueta": f"PROMOÇÃO — {pct_sugerido}% OFF",
            "desconto_pct": pct_sugerido,
            "preco_de": 0.0,
            "preco_por": 0.0,
        }

    preco_promo = round(preco_base * (1 - pct_sugerido / 100.0), 2)
    limitado_pelo_custo = False

    if custo > 0 and preco_promo < custo:
        preco_promo = round(custo, 2)
        limitado_pelo_custo = True

    if limitado_pelo_custo:
        resumo = (
            f"🏷️ Sugerido {pct_sugerido}% OFF{tag_avaria} → R$ {preco_promo:,.2f} [piso custo]"
            if PODE_VER_CUSTOS
            else f"🏷️ Promoção sugerida{tag_avaria}: R$ {preco_promo:,.2f}"
        )
        pct_exibido = pct_sugerido
    else:
        pct_real = int(round(((preco_base - preco_promo) / preco_base) * 100)) if preco_base > 0 else pct_sugerido
        resumo = f"🏷️ {pct_real}% OFF{tag_avaria}: R$ {preco_base:,.2f} → R$ {preco_promo:,.2f}"
        pct_exibido = pct_real

    return {
        "resumo": resumo,
        "etiqueta": resumo,
        "desconto_pct": pct_exibido,
        "preco_de": preco_base,
        "preco_por": preco_promo,
    }

# --- 4. FUNÇÕES DO BANCO DE DADOS ---
def listar_produtos():
    try:
        res = supabase.table("produtos").select("*").eq("loja_id", LOJA_ID).execute()
        return res.data or []
    except Exception as err:
        st.error(f"Erro ao carregar estoque da loja: {err}")
        return []

def listar_catalogo_ean():
    try:
        res = supabase.table("catalogo_ean").select("*").execute()
        return res.data or []
    except Exception:
        return []

def buscar_produto_por_ean(ean):
    ean = str(ean or "").strip()
    if not ean:
        return {"nome": "", "preco_custo": 0.0, "preco_venda": 0.0}

    try:
        res_loja = (
            supabase.table("produtos")
            .select("*")
            .eq("loja_id", LOJA_ID)
            .eq("ean", ean)
            .limit(1)
            .execute()
        )
        if res_loja.data:
            row_loja = res_loja.data[0]
            return {
                "nome": row_loja.get("nome", ""),
                "preco_custo": float_seguro(row_loja.get("preco_custo"), 0.0),
                "preco_venda": float_seguro(row_loja.get("preco_venda"), 0.0),
            }
    except Exception:
        pass

    try:
        res_cat = (
            supabase.table("catalogo_ean")
            .select("nome_produto")
            .eq("ean", ean)
            .limit(1)
            .execute()
        )
        if res_cat.data:
            return {"nome": res_cat.data[0]["nome_produto"], "preco_custo": 0.0, "preco_venda": 0.0}
    except Exception:
        pass

    try:
        resp = requests.get(
            f"https://world.openfoodfacts.org/api/v2/product/{ean}.json",
            timeout=4,
        )
        if resp.status_code == 200:
            payload = resp.json()
            if payload.get("status") == 1:
                prod = payload.get("product", {})
                nome = prod.get("product_name_pt") or prod.get("product_name") or ""
                marca = prod.get("brands", "")
                nome_completo = (
                    f"{nome} {marca}".strip()
                    if marca and marca.lower() not in nome.lower()
                    else nome.strip()
                )
                if nome_completo:
                    try:
                        supabase.table("catalogo_ean").upsert({
                            "ean": ean,
                            "nome_produto": nome_completo,
                        }).execute()
                    except Exception:
                        pass
                    return {"nome": nome_completo, "preco_custo": 0.0, "preco_venda": 0.0}
    except Exception:
        pass

    return {"nome": "", "preco_custo": 0.0, "preco_venda": 0.0}

def on_ean_digitado_ou_bipado():
    ean_lido = str(st.session_state.get("cad_ean") or "").strip()
    if not ean_lido or ean_lido == st.session_state.get("ultimo_ean_buscado"):
        return

    st.session_state["ultimo_ean_buscado"] = ean_lido
    st.session_state["scanner_ativo"] = False
    info = buscar_produto_por_ean(ean_lido)
    if info["nome"]:
        st.session_state["cad_nome"] = info["nome"]
        if PODE_VER_CUSTOS:
            if info["preco_custo"] > 0:
                st.session_state["cad_custo"] = info["preco_custo"]
            if info["preco_venda"] > 0:
                st.session_state["cad_venda"] = info["preco_venda"]
        else:
            st.session_state["cad_custo_oculto"] = info["preco_custo"]
            st.session_state["cad_venda_oculto"] = info["preco_venda"]
        st.toast(f"Produto encontrado: {info['nome']}", icon="✅")
    else:
        st.session_state["cad_nome"] = ""
        st.toast("EAN lido! Digite o nome uma vez para salvar no catálogo.", icon="ℹ️")

def on_avaria_ean_bipado():
    ean_lido = str(st.session_state.get("av_ean") or "").strip()
    if not ean_lido or ean_lido == st.session_state.get("ultimo_ean_avaria"):
        return

    st.session_state["ultimo_ean_avaria"] = ean_lido
    st.session_state["scanner_avaria_ativo"] = False
    info = buscar_produto_por_ean(ean_lido)
    if info["nome"]:
        st.session_state["av_nome"] = info["nome"]
        if PODE_VER_CUSTOS and info["preco_custo"] > 0:
            st.session_state["av_custo"] = info["preco_custo"]
        else:
            st.session_state["av_custo_oculto"] = info["preco_custo"]
        st.toast(f"Item identificado para avaria: {info['nome']}", icon="⚠️")
    else:
        st.toast("EAN lido! Informe o nome do produto avariado.", icon="ℹ️")

def on_consulta_gondola_alterada():
    termo = str(st.session_state.get("consulta_gondola_input") or "").strip()
    if termo:
        st.session_state["scanner_consulta_ativo"] = False

def on_edit_ean_alterado():
    st.session_state["scanner_edit_ativo"] = False

def adicionar_produto(nome, lote, qtd, preco_custo, validade, ean="", preco_venda=None, avariado=False):
    ean_limpo = str(ean or "").strip()
    lote_db = montar_lote_db(lote, avariado=avariado)
    _, lote_exib = extrair_info_lote(lote_db)
    venda_val = float_seguro(preco_venda, 0.0)
    custo_val = float_seguro(preco_custo, 0.0)
    qtd_val = int_seguro(qtd, 1)
    val_date = parse_data_segura(validade)

    dados_insert = {
        "loja_id": LOJA_ID,
        "nome": nome.strip(),
        "lote": lote_db,
        "quantidade": qtd_val,
        "preco_custo": custo_val,
        "validade": val_date.strftime("%Y-%m-%d"),
    }
    if ean_limpo:
        dados_insert["ean"] = ean_limpo
    if venda_val > 0:
        dados_insert["preco_venda"] = venda_val

    try:
        supabase.table("produtos").insert(dados_insert).execute()
    except Exception:
        dados_sem_venda = dict(dados_insert)
        dados_sem_venda.pop("preco_venda", None)
        try:
            supabase.table("produtos").insert(dados_sem_venda).execute()
        except Exception:
            dados_basicos = dict(dados_sem_venda)
            dados_basicos.pop("ean", None)
            supabase.table("produtos").insert(dados_basicos).execute()

    if ean_limpo:
        try:
            supabase.table("catalogo_ean").upsert({
                "ean": ean_limpo,
                "nome_produto": nome.strip()
            }).execute()
        except Exception:
            pass

    registrar_auditoria(
        acao="CADASTRO",
        produto_nome=nome.strip(),
        lote=lote_exib,
        quantidade=qtd_val,
        valor_total=custo_val * qtd_val,
        motivo="Cadastro de produto avariado (promoção)" if avariado else "Entrada manual / leitor ao vivo",
        detalhes=f"EAN: {ean_limpo or '-'} | Venda: {venda_val:.2f} | Validade: {val_date.strftime('%d/%m/%Y')}",
    )

def registrar_avaria_perda_direta(nome, qtd, preco_custo, tipo_avaria, observacao="", ean="", lote_existente=None):
    ean_limpo = str(ean or "").strip()
    qtd_int = int_seguro(qtd, 1)
    custo_val = max(0.0, float_seguro(preco_custo, 0.0))

    if lote_existente is not None:
        if custo_val <= 0:
            custo_val = float_seguro(lote_existente.get("Custo Unit. (R$)"), 0.0)
        obs_final = f"[{tipo_avaria}] {observacao.strip()}".strip()
        dar_baixa_produto(
            lote_existente,
            qtd_int,
            "Avaria / Embalagem Danificada (Perda)",
            obs_final,
        )
        return

    valor_perda = round(custo_val * qtd_int, 2)
    if ean_limpo and nome.strip():
        try:
            supabase.table("catalogo_ean").upsert({
                "ean": ean_limpo,
                "nome_produto": nome.strip()
            }).execute()
        except Exception:
            pass

    detalhes_av = f"EAN: {ean_limpo or '-'} | Tipo: {tipo_avaria}"
    if observacao.strip():
        detalhes_av += f" | {observacao.strip()}"

    registrar_auditoria(
        acao="BAIXA",
        produto_nome=nome.strip(),
        lote="AVARIA-AVULSA",
        quantidade=qtd_int,
        valor_total=valor_perda,
        motivo="Avaria / Embalagem Danificada (Perda)",
        detalhes=detalhes_av,
    )

def adicionar_produtos_em_lote(lista_registros):
    registros_banco = []
    catalogo_upsert = {}
    valor_lote_total = 0.0

    for reg in lista_registros:
        nome = str(reg.get("Produto") or "").strip()
        if not nome or nome.lower() in ("nan", "none"):
            continue

        ean_limpo = str(reg.get("EAN") or "").strip()
        if ean_limpo.endswith(".0"):
            ean_limpo = ean_limpo[:-2]
        if ean_limpo.upper() in ("", "SEM GTIN", "NONE", "NAN"):
            ean_limpo = ""

        lote = str(reg.get("Lote") or "-").strip()
        if not lote or lote.lower() in ("nan", "none"):
            lote = "-"

        qtd = int_seguro(reg.get("Qtd"), 1)
        custo = max(0.0, float_seguro(reg.get("Custo Unit. (R$)"), 0.0))
        venda = max(0.0, float_seguro(reg.get("Preço Venda (R$)"), 0.0))
        val_date = parse_data_segura(reg.get("Validade"))

        item_db = {
            "loja_id": LOJA_ID,
            "nome": nome,
            "lote": lote,
            "quantidade": qtd,
            "preco_custo": custo,
            "validade": val_date.strftime("%Y-%m-%d"),
        }
        if ean_limpo:
            item_db["ean"] = ean_limpo
            catalogo_upsert[ean_limpo] = nome
        if venda > 0:
            item_db["preco_venda"] = venda

        valor_lote_total += custo * qtd
        registros_banco.append(item_db)

    if not registros_banco:
        return 0

    try:
        supabase.table("produtos").insert(registros_banco).execute()
    except Exception:
        for item in registros_banco:
            item.pop("ean", None)
            item.pop("preco_venda", None)
        supabase.table("produtos").insert(registros_banco).execute()

    if catalogo_upsert:
        try:
            lista_cat = [{"ean": k, "nome_produto": v} for k, v in catalogo_upsert.items()]
            supabase.table("catalogo_ean").upsert(lista_cat).execute()
        except Exception:
            pass

    registrar_auditoria(
        acao="IMPORTACAO_LOTE",
        produto_nome=f"{len(registros_banco)} item(ns) importado(s)",
        lote="LOTE-IMPORT",
        quantidade=sum(r["quantidade"] for r in registros_banco),
        valor_total=valor_lote_total,
        motivo="Importação XML NF-e / Planilha",
        detalhes=", ".join(r["nome"] for r in registros_banco[:5]),
    )

    return len(registros_banco)

def ler_xml_nfe(arquivo_bytes):
    root = ET.fromstring(arquivo_bytes)
    itens = []
    validade_padrao = date.today() + timedelta(days=30)

    for det in root.iter():
        if det.tag.endswith("det"):
            prod = None
            rastro = None
            for filho in det:
                if filho.tag.endswith("prod"):
                    prod = filho
                    for sub in filho:
                        if sub.tag.endswith("rastro"):
                            rastro = sub
            if prod is None:
                continue

            dados_prod = {}
            for campo in prod:
                nome_tag = campo.tag.split("}")[-1]
                dados_prod[nome_tag] = (campo.text or "").strip()

            ean = dados_prod.get("cEAN", "")
            if not ean or ean.upper() == "SEM GTIN":
                ean = dados_prod.get("cEANTrib", "")
            if ean.upper() == "SEM GTIN":
                ean = ""

            nome = dados_prod.get("xProd", "")
            qtd = int_seguro(dados_prod.get("qCom", "1"), 1)
            custo = round(float_seguro(dados_prod.get("vUnCom", "0"), 0.0), 2)

            lote = "-"
            validade = validade_padrao
            if rastro is not None:
                dados_rastro = {c.tag.split("}")[-1]: (c.text or "").strip() for c in rastro}
                if dados_rastro.get("nLote"):
                    lote = dados_rastro["nLote"]
                if dados_rastro.get("dVal"):
                    validade = parse_data_segura(dados_rastro["dVal"], padrao=validade_padrao)

            if nome:
                itens.append({
                    "Importar": True,
                    "EAN": ean,
                    "Produto": nome,
                    "Lote": lote,
                    "Qtd": qtd,
                    "Custo Unit. (R$)": custo,
                    "Preço Venda (R$)": 0.0,
                    "Validade": validade,
                })

    return pd.DataFrame(itens)

def ler_planilha_importacao(arquivo):
    if arquivo.name.lower().endswith(".csv"):
        try:
            df_in = pd.read_csv(arquivo, sep=None, engine="python")
        except Exception:
            arquivo.seek(0)
            df_in = pd.read_csv(arquivo, sep=";")
    else:
        df_in = pd.read_excel(arquivo)

    cols_map = {str(c).strip().lower(): c for c in df_in.columns}

    def achar_col(possiveis):
        for p in possiveis:
            for k, orig in cols_map.items():
                if p in k:
                    return orig
        return None

    col_nome = achar_col(["produto", "nome", "descri"])
    col_ean = achar_col(["ean", "barra", "gtin", "codigo"])
    col_lote = achar_col(["lote"])
    col_qtd = achar_col(["qtd", "quant"])
    col_custo = achar_col(["custo", "valor", "preco", "preço"])
    col_venda = achar_col(["venda"])
    col_val = achar_col(["validade", "vencimento", "data"])

    if not col_nome:
        return pd.DataFrame()

    validade_padrao = date.today() + timedelta(days=30)
    linhas = []
    for _, row in df_in.iterrows():
        nome = str(row[col_nome]).strip() if pd.notna(row[col_nome]) else ""
        if not nome or nome.lower() in ("nan", "none"):
            continue

        ean = str(row[col_ean]).strip() if col_ean and pd.notna(row[col_ean]) else ""
        if ean.endswith(".0"):
            ean = ean[:-2]
        if ean.upper() in ("SEM GTIN", "NAN", "NONE"):
            ean = ""

        lote = str(row[col_lote]).strip() if col_lote and pd.notna(row[col_lote]) else "-"
        if not lote or lote.lower() in ("nan", "none"):
            lote = "-"

        qtd = int_seguro(row[col_qtd], 1) if col_qtd and pd.notna(row[col_qtd]) else 1
        custo = round(float_seguro(row[col_custo], 0.0), 2) if col_custo and pd.notna(row[col_custo]) else 0.0
        venda = round(float_seguro(row[col_venda], 0.0), 2) if col_venda and pd.notna(row[col_venda]) else 0.0
        validade = parse_data_segura(row[col_val], padrao=validade_padrao) if col_val and pd.notna(row[col_val]) else validade_padrao

        linhas.append({
            "Importar": True,
            "EAN": ean,
            "Produto": nome,
            "Lote": lote,
            "Qtd": qtd,
            "Custo Unit. (R$)": custo,
            "Preço Venda (R$)": venda,
            "Validade": validade,
        })

    return pd.DataFrame(linhas)

def atualizar_produto(prod_id, nome, lote, qtd, preco_custo, validade, preco_venda=None, ean="", avariado=False):
    lote_db = montar_lote_db(lote, avariado=avariado)
    _, lote_exib = extrair_info_lote(lote_db)
    ean_limpo = str(ean or "").strip()
    venda_val = float_seguro(preco_venda, 0.0)
    custo_val = float_seguro(preco_custo, 0.0)
    qtd_val = int_seguro(qtd, 1)
    val_date = parse_data_segura(validade)

    dados_update = {
        "nome": nome.strip(),
        "lote": lote_db,
        "quantidade": qtd_val,
        "preco_custo": custo_val,
        "validade": val_date.strftime("%Y-%m-%d"),
        "preco_venda": venda_val,
        "ean": ean_limpo if ean_limpo else None,
    }

    try:
        supabase.table("produtos").update(dados_update).eq("id", prod_id).eq("loja_id", LOJA_ID).execute()
    except Exception:
        dados_sem_venda = dict(dados_update)
        dados_sem_venda.pop("preco_venda", None)
        try:
            supabase.table("produtos").update(dados_sem_venda).eq("id", prod_id).eq("loja_id", LOJA_ID).execute()
        except Exception:
            dados_basicos = dict(dados_sem_venda)
            dados_basicos.pop("ean", None)
            supabase.table("produtos").update(dados_basicos).eq("id", prod_id).eq("loja_id", LOJA_ID).execute()

    if ean_limpo:
        try:
            supabase.table("catalogo_ean").upsert({
                "ean": ean_limpo,
                "nome_produto": nome.strip()
            }).execute()
        except Exception:
            pass

    registrar_auditoria(
        acao="EDICAO",
        produto_nome=nome.strip(),
        lote=lote_exib,
        quantidade=qtd_val,
        valor_total=custo_val * qtd_val,
        motivo="Alteração de cadastro (avariado)" if avariado else "Alteração de cadastro",
        detalhes=f"EAN: {ean_limpo or '-'} | Venda: {venda_val:.2f} | Nova validade: {val_date.strftime('%d/%m/%Y')}",
    )

def dar_baixa_produto(dados_item, qtd_baixa, motivo_baixa, observacao=""):
    prod_id = int(dados_item["ID"])
    qtd_atual = int_seguro(dados_item.get("Qtd"), 1)
    qtd_baixa = min(max(1, int_seguro(qtd_baixa, 1)), qtd_atual)
    custo_unit = float_seguro(dados_item.get("Custo Unit. (R$)"), 0.0)
    valor_movimentado = round(custo_unit * qtd_baixa, 2)
    ean_item = str(dados_item.get("EAN") or "").strip()

    if qtd_baixa >= qtd_atual:
        supabase.table("produtos").delete().eq("id", prod_id).eq("loja_id", LOJA_ID).execute()
    else:
        nova_qtd = qtd_atual - qtd_baixa
        supabase.table("produtos").update({"quantidade": nova_qtd}).eq("id", prod_id).eq("loja_id", LOJA_ID).execute()

    prefixo_ean = f"EAN: {ean_item} | " if ean_item else ""
    detalhes_finais = f"{prefixo_ean}" + (observacao.strip() or f"Restante no lote: {max(0, qtd_atual - qtd_baixa)}")

    registrar_auditoria(
        acao="BAIXA",
        produto_nome=dados_item["Produto"],
        lote=dados_item["Lote"],
        quantidade=qtd_baixa,
        valor_total=valor_movimentado,
        motivo=motivo_baixa,
        detalhes=detalhes_finais,
    )

# --- 5. FUNÇÃO DE ALERTA TELEGRAM (FILTRA <= 30 DIAS + AVARIADOS) ---
def enviar_resumo_telegram(lista_produtos, chat_id, nome_loja):
    if not chat_id:
        return False, "Esta loja ainda não possui um Chat ID do Telegram configurado."

    try:
        token = str(st.secrets["TELEGRAM_TOKEN"]).strip()
    except Exception:
        return False, "Token do Telegram (`TELEGRAM_TOKEN`) não configurado em `secrets.toml`."

    hoje = date.today()
    criticos = []
    valor_total_risco = 0.0

    for item in lista_produtos:
        data_val = parse_data_segura(item.get("validade"), padrao=hoje)
        dias = (data_val - hoje).days
        eh_avariado, lote_exib = extrair_info_lote(item.get("lote"))

        if dias <= 30 or eh_avariado:
            custo_unit = float_seguro(item.get("preco_custo"), 0.0)
            venda_unit = item.get("preco_venda")
            qtd_item = int_seguro(item.get("quantidade"), 1, minimo=0)
            subtotal = custo_unit * qtd_item
            valor_total_risco += subtotal

            if dias < 0:
                tag = f"🔴 VENCIDO há {abs(dias)}d"
            elif eh_avariado:
                tag = f"🟣 AVARIADO (Val: {dias}d)"
            elif dias == 0:
                tag = "🔴 VENCE HOJE"
            elif dias <= 7:
                tag = f"🟠 URGENTE ({dias}d)"
            else:
                tag = f"🟡 ATENÇÃO ({dias}d)"

            sug = calcular_sugestao_promocao(dias, custo_unit, venda_unit, avariado=eh_avariado)
            valor_txt = f" | Risco: R$ {subtotal:,.2f}" if subtotal > 0 else ""
            nome_safe = _escapar_markdown_telegram(item.get("nome"))
            lote_safe = _escapar_markdown_telegram(lote_exib)
            resumo_safe = _escapar_markdown_telegram(sug["resumo"])
            acao_txt = f"\n   ↳ _{resumo_safe}_" if resumo_safe else ""

            criticos.append((
                dias if not eh_avariado else min(dias, 7),
                f"{tag} | *{nome_safe}* (Lote: {lote_safe} | Qtd: {qtd_item}{valor_txt}) - Val: {data_val.strftime('%d/%m/%Y')}{acao_txt}"
            ))

    if not criticos:
        return False, "Nenhum produto vencido, avariado ou faltando 30 dias para vencer."

    criticos.sort(key=lambda x: x[0])
    linhas = [texto for _, texto in criticos]

    nome_loja_safe = _escapar_markdown_telegram(nome_loja.upper())
    resumo_financeiro = f"\n💰 *Capital em risco (≤ 30d / avarias): R$ {valor_total_risco:,.2f}*" if valor_total_risco > 0 else ""
    mensagem = (
        f"🚨 *ALERTA DE VALIDADE & AVARIAS — {nome_loja_safe}*\n"
        f"📅 Data: {hoje.strftime('%d/%m/%Y')}{resumo_financeiro}\n\n"
        + "\n".join(linhas)
    )

    try:
        resposta = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": str(chat_id).strip(), "text": mensagem, "parse_mode": "Markdown"},
            timeout=10,
        )
        if resposta.status_code == 200:
            return True, f"Resumo com {len(criticos)} item(ns) enviado para o Telegram!"
        return False, f"Erro no Telegram ({resposta.status_code}): {resposta.text}"
    except Exception as err_tg:
        return False, f"Falha de conexão com o Telegram: {err_tg}"

# --- 6. CABEÇALHO DA LOJA + NAVEGAÇÃO RÁPIDA ---
codigo_exibicao = loja.get("codigo_loja") or LOJA_ID
tem_retorno_rede = sessao_atual.get("retorno_rede") is not None
tem_retorno_sa = sessao_atual.get("retorno_super_admin") is not None

col_bar, col_acao_top = st.columns([5.2, 1.3])
with col_bar:
    st.markdown(f"""
    <div class="vp-topbar">
        <div class="vp-topbar-left">
            <div class="vp-logo-box">📅</div>
            <div>
                <div class="vp-brand-title">ValidadePro <span class="vp-store-pill">LOJA #{codigo_exibicao}</span></div>
                <div class="vp-brand-sub">{loja['nome_loja']}</div>
            </div>
        </div>
        <div class="vp-user-chip">👤 {usuario['nome']} • {LABELS_CARGO.get(CARGO, CARGO)}</div>
    </div>
    """, unsafe_allow_html=True)

with col_acao_top:
    if tem_retorno_rede:
        if st.button("🏢 Rede", use_container_width=True):
            st.session_state["sessao_vp"] = sessao_atual["retorno_rede"]
            st.rerun()
    elif tem_retorno_sa:
        if st.button("👑 Admin", use_container_width=True):
            st.session_state["sessao_vp"] = sessao_atual["retorno_super_admin"]
            st.rerun()
    if st.button("Sair 🔒", key="btn_sair_loja_top", use_container_width=True):
        st.session_state["sessao_vp"] = None
        st.query_params.clear()
        st.rerun()

nav1, nav2, nav3, nav4 = st.columns(4)
if nav1.button("📦 Estoque", key="nav_btn_estoque", use_container_width=True, type="primary" if st.session_state["navegacao_topo"] == "Estoque" else "secondary"):
    st.session_state["navegacao_topo"] = "Estoque"
    st.rerun()
if nav2.button("🔍 Gôndola", key="nav_btn_gondola", use_container_width=True, type="primary" if st.session_state["navegacao_topo"] == "Gôndola" else "secondary"):
    st.session_state["navegacao_topo"] = "Gôndola"
    st.session_state["forcar_abrir_gondola"] = True
    st.rerun()
if nav3.button("🏷️ Placas A4", key="nav_btn_placas", use_container_width=True, type="primary" if st.session_state["navegacao_topo"] == "Placas A4" else "secondary"):
    st.session_state["navegacao_topo"] = "Placas A4"
    st.session_state["forcar_abrir_etiquetas"] = True
    st.rerun()
if nav4.button("📊 Relatório", key="nav_btn_relatorio", use_container_width=True, type="primary" if st.session_state["navegacao_topo"] == "Relatório" else "secondary"):
    st.session_state["navegacao_topo"] = "Relatório"
    st.rerun()

# --- 7. PROCESSAMENTO DOS DADOS ---
produtos_salvos = listar_produtos()
catalogo_salvo = listar_catalogo_ean()
logs_auditoria_todos = listar_auditoria()
logs_auditoria = logs_auditoria_todos if PODE_VER_CUSTOS else []
hoje = date.today()
dados_processados = []

mapa_nome_para_ean = {}
mapa_ean_para_nome = {}
for cat in catalogo_salvo:
    ean_c = str(cat.get("ean") or "").strip()
    nome_c = str(cat.get("nome_produto") or "").strip().lower()
    if ean_c and nome_c:
        mapa_nome_para_ean[nome_c] = ean_c
        mapa_ean_para_nome[ean_c] = str(cat.get("nome_produto") or "").strip()

qtd_vencidos = 0
qtd_urgentes = 0
qtd_atencao = 0
qtd_avariados = 0
qtd_ok = 0
qtd_criticos = 0
risco_financeiro_30d = 0.0

for item in produtos_salvos:
    data_val = parse_data_segura(item.get("validade"), padrao=hoje)
    dias_restantes = (data_val - hoje).days
    custo_unit = float_seguro(item.get("preco_custo"), 0.0)
    venda_unit = float_seguro(item.get("preco_venda"), 0.0)
    qtd_item = int_seguro(item.get("quantidade"), 1, minimo=0)
    valor_lote = custo_unit * qtd_item
    eh_avariado, lote_exib = extrair_info_lote(item.get("lote"))

    ean_item = str(item.get("ean") or "").strip()
    if not ean_item:
        ean_item = mapa_nome_para_ean.get(str(item.get("nome") or "").strip().lower(), "")

    if eh_avariado:
        qtd_avariados += 1

    if dias_restantes < 0:
        status = "🔴 VENCIDO"
        qtd_vencidos += 1
        risco_financeiro_30d += valor_lote
    elif eh_avariado:
        status = "🟣 AVARIADO (Promoção)"
        risco_financeiro_30d += valor_lote
    elif dias_restantes <= 7:
        status = "🟠 URGENTE (≤ 7d)"
        qtd_urgentes += 1
        risco_financeiro_30d += valor_lote
    elif dias_restantes <= 30:
        status = "🟡 ATENÇÃO (≤ 30d)"
        qtd_atencao += 1
        risco_financeiro_30d += valor_lote
    else:
        status = "🟢 OK"
        qtd_ok += 1

    if dias_restantes <= 30 or eh_avariado:
        qtd_criticos += 1

    sug = calcular_sugestao_promocao(
        dias_restantes,
        custo_unit,
        venda_unit if venda_unit > 0 else None,
        avariado=eh_avariado,
    )

    dados_processados.append({
        "ID": item["id"],
        "EAN": ean_item,
        "Criado_Em": item.get("created_at") or item.get("criado_em") or "",
        "Status": status,
        "Avariado": eh_avariado,
        "Produto": item["nome"],
        "Lote": lote_exib,
        "Qtd": qtd_item,
        "Custo Unit. (R$)": custo_unit,
        "Preço Venda (R$)": venda_unit,
        "Total Lote (R$)": valor_lote,
        "Validade": data_val.strftime("%d/%m/%Y"),
        "Validade_ISO": data_val,
        "Dias Restantes": dias_restantes,
        "Ação / Etiqueta": sug["resumo"],
        "Preco_De": sug["preco_de"],
        "Preco_Por": sug["preco_por"],
        "Desconto_Pct": sug["desconto_pct"],
    })

prejuizo_evitado_total = sum(
    float_seguro(l.get("valor_total"), 0.0)
    for l in logs_auditoria
    if l.get("acao") == "BAIXA" and "Promoção" in str(l.get("motivo") or "")
)
perda_descarte_total = sum(
    float_seguro(l.get("valor_total"), 0.0)
    for l in logs_auditoria
    if l.get("acao") == "BAIXA" and ("Perda" in str(l.get("motivo") or "") or "Avaria" in str(l.get("motivo") or ""))
)

# --- 8. PAINEL DE INDICADORES (KPIs) NO TOPO ---
kc1, kc2, kc3, kc4 = st.columns(4)
with kc1:
    st.markdown(f"""
    <div class="vp-kpi-card" style="border-top: 4px solid #EF4444;">
        <div class="vp-kpi-head"><span>VENCIDOS</span><span>🔴</span></div>
        <div class="vp-kpi-num" style="color: #DC2626;">{qtd_vencidos}</div>
        <div class="vp-kpi-foot"><span>Retirar da gôndola</span><span class="vp-kpi-tag">Retirar</span></div>
    </div>
    """, unsafe_allow_html=True)

with kc2:
    st.markdown(f"""
    <div class="vp-kpi-card" style="border-top: 4px solid #F97316;">
        <div class="vp-kpi-head"><span>URGENTES ≤7D</span><span>🟠</span></div>
        <div class="vp-kpi-num" style="color: #EA580C;">{qtd_urgentes}</div>
        <div class="vp-kpi-foot"><span>Liquidação imediata</span><span class="vp-kpi-tag">40% OFF</span></div>
    </div>
    """, unsafe_allow_html=True)

with kc3:
    st.markdown(f"""
    <div class="vp-kpi-card" style="border-top: 4px solid #EAB308;">
        <div class="vp-kpi-head"><span>ATENÇÃO ≤30D</span><span>🟡</span></div>
        <div class="vp-kpi-num" style="color: #CA8A04;">{qtd_atencao}</div>
        <div class="vp-kpi-foot"><span>Promoção preventiva</span><span class="vp-kpi-tag">15-25%</span></div>
    </div>
    """, unsafe_allow_html=True)

with kc4:
    st.markdown(f"""
    <div class="vp-kpi-card" style="border-top: 4px solid #7C3AED;">
        <div class="vp-kpi-head"><span>AVARIADOS</span><span>🟣</span></div>
        <div class="vp-kpi-num" style="color: #7C3AED;">{qtd_avariados}</div>
        <div class="vp-kpi-foot"><span>Destinar para oferta</span><span class="vp-kpi-tag">Promoção</span></div>
    </div>
    """, unsafe_allow_html=True)

if PODE_VER_CUSTOS:
    m_fin1, m_fin2, m_fin3 = st.columns(3)
    m_fin1.metric("📦 Total de Lotes", len(dados_processados))
    m_fin2.metric("💰 Risco (≤ 30d / Avaria)", f"R$ {risco_financeiro_30d:,.2f}")
    m_fin3.metric(
        "🛡️ Prejuízo Evitado",
        f"R$ {prejuizo_evitado_total:,.2f}",
        delta=f"-R$ {perda_descarte_total:,.2f} perda" if perda_descarte_total > 0 else None,
        delta_color="inverse",
    )

# --- 8.5. CONSULTADOR DE GÔNDOLA ---
st.session_state.setdefault("scanner_consulta_ativo", False)
st.session_state.setdefault("limpar_consulta_gondola", False)

if st.session_state["limpar_consulta_gondola"]:
    st.session_state["consulta_gondola_input"] = ""
    st.session_state["scanner_consulta_ativo"] = False
    st.session_state["limpar_consulta_gondola"] = False
else:
    st.session_state.setdefault("consulta_gondola_input", "")

def formatar_data_curta_br(valor_data):
    if not valor_data:
        return "—"
    try:
        ts = pd.to_datetime(valor_data, errors="coerce")
        if pd.isna(ts):
            return "—"
        if ts.tzinfo is not None:
            ts = ts.tz_convert("America/Sao_Paulo")
        return ts.strftime("%d/%m/%Y")
    except Exception:
        return "—"

def log_corresponde_ao_produto(log, nome_prod, ean_prod):
    prod_log = str(log.get("produto_nome") or "").strip().lower()
    det_log = str(log.get("detalhes") or "").lower()
    nome_alvo = str(nome_prod or "").strip().lower()
    ean_alvo = str(ean_prod or "").strip().lower()

    if nome_alvo and (prod_log == nome_alvo or nome_alvo in det_log):
        return True
    if ean_alvo and ean_alvo not in ("não cadastrado", "-") and ean_alvo in det_log:
        return True
    return False

abrir_gondola_exp = (
    st.session_state["scanner_consulta_ativo"]
    or bool(st.session_state["consulta_gondola_input"])
    or st.session_state.pop("forcar_abrir_gondola", False)
)

with st.expander("🔍 Consultador de Gôndola (Preço Varejo, Estoque, Última Entrada e Baixa Rápida)", expanded=abrir_gondola_exp):
    termo_consulta = st.text_input(
        "Pesquisar por EAN, Cód. Reduzido (ID) ou Nome:",
        placeholder="Consulte aqui por EAN, ID ou nome...",
        key="consulta_gondola_input",
        on_change=on_consulta_gondola_alterada,
    )
    col_q2, col_q3 = st.columns(2)
    with col_q2:
        lbl_cam_q = "⏹️ Fechar Câmera" if st.session_state["scanner_consulta_ativo"] else "📷 Bipar Item"
        if st.button(lbl_cam_q, key="btn_cam_consulta", use_container_width=True, type="secondary" if st.session_state["scanner_consulta_ativo"] else "primary"):
            st.session_state["scanner_consulta_ativo"] = not st.session_state["scanner_consulta_ativo"]
            st.rerun()
    with col_q3:
        if st.button("🔄 Nova Pesquisa", key="btn_nova_pesquisa", use_container_width=True):
            st.session_state["limpar_consulta_gondola"] = True
            st.rerun()

    if st.session_state["scanner_consulta_ativo"]:
        renderizar_leitor_ao_vivo(alvo_placeholder="consulte aqui", widget_id="reader_consulta")

    termo_limpo = str(termo_consulta or "").strip()
    if termo_limpo:
        correspondencias = []
        for row in dados_processados:
            if (
                termo_limpo == row["EAN"]
                or termo_limpo == str(row["ID"])
                or termo_limpo.lower() in str(row["Produto"]).lower()
            ):
                correspondencias.append(row)

        nome_catalogo_match = mapa_ean_para_nome.get(termo_limpo, "")
        if not correspondencias and nome_catalogo_match:
            for row in dados_processados:
                if str(row["Produto"]).strip().lower() == nome_catalogo_match.strip().lower():
                    correspondencias.append(row)

        if correspondencias:
            chaves_produtos = []
            mapa_grupos = {}
            for item_m in correspondencias:
                chave_p = item_m["EAN"] if item_m["EAN"] else str(item_m["Produto"]).upper()
                if chave_p not in mapa_grupos:
                    mapa_grupos[chave_p] = []
                    chaves_produtos.append(chave_p)
                mapa_grupos[chave_p].append(item_m)

            if len(chaves_produtos) > 1:
                opcoes_prod_q = {
                    f"{mapa_grupos[k][0]['Produto']} (Cód: {mapa_grupos[k][0]['ID']} | EAN: {mapa_grupos[k][0]['EAN'] or '—'})": k
                    for k in chaves_produtos
                }
                escolhido_q_lbl = st.selectbox("Mais de um produto encontrado. Selecione:", list(opcoes_prod_q.keys()), key="sel_prod_consulta")
                lotes_item = mapa_grupos[opcoes_prod_q[escolhido_q_lbl]]
            else:
                lotes_item = mapa_grupos[chaves_produtos[0]]

            lotes_ordenados = sorted(lotes_item, key=lambda x: x["Dias Restantes"])
            lote_principal = lotes_ordenados[0]

            nome_prod_q = lote_principal["Produto"]
            ean_prod_q = lote_principal["EAN"] or (termo_limpo if termo_limpo.isdigit() else "Não cadastrado")
            cod_reduzido_q = lote_principal["ID"]
            estoque_total_q = sum(x["Qtd"] for x in lotes_ordenados)

            precos_venda_ativos = [x["Preço Venda (R$)"] for x in lotes_ordenados if x["Preço Venda (R$)"] > 0]
            preco_varejo_q = precos_venda_ativos[0] if precos_venda_ativos else 0.0

            ultima_entrada_str = "—"
            ultima_saida_str = "—"
            for log in logs_auditoria_todos:
                acao_log = str(log.get("acao") or "")
                if not log_corresponde_ao_produto(log, nome_prod_q, ean_prod_q):
                    continue
                if ultima_entrada_str == "—" and acao_log in ("CADASTRO", "IMPORTACAO_LOTE"):
                    ultima_entrada_str = formatar_data_curta_br(log.get("criado_em"))
                if ultima_saida_str == "—" and acao_log == "BAIXA":
                    ultima_saida_str = formatar_data_curta_br(log.get("criado_em"))
                if ultima_entrada_str != "—" and ultima_saida_str != "—":
                    break

            if ultima_entrada_str == "—":
                datas_criacao = [x["Criado_Em"] for x in lotes_ordenados if x["Criado_Em"]]
                if datas_criacao:
                    ultima_entrada_str = formatar_data_curta_br(max(str(d) for d in datas_criacao))

            st.markdown(f"### 🏷️ {nome_prod_q}")
            st.caption(f"**Cód. reduzido:** `{cod_reduzido_q}`  •  **Cód. barras (EAN):** `{ean_prod_q}`")

            aba_q_preco, aba_q_estoque, aba_q_baixa = st.tabs([
                "💲 PREÇO",
                "📦 ESTOQUE E MOVIMENTAÇÃO",
                "📤 BAIXA RÁPIDA",
            ])

            with aba_q_preco:
                c_p1, c_p2 = st.columns(2)
                with c_p1:
                    with st.container(border=True):
                        st.caption("VAREJO (R$) • Por unidade")
                        if preco_varejo_q > 0:
                            st.markdown(f"## R$ {preco_varejo_q:,.2f}")
                            st.caption("Emb. 1 und.")
                        else:
                            st.markdown("## Não informado")
                            st.caption("Cadastre o preço de venda no produto")

                with c_p2:
                    with st.container(border=True):
                        if lote_principal["Desconto_Pct"] > 0 and lote_principal["Preco_Por"] > 0:
                            motivo_desconto_txt = "AVARIA / VALIDADE" if lote_principal["Avariado"] else "VALIDADE"
                            st.caption(f"SUGESTÃO PROMOÇÃO {motivo_desconto_txt} ({lote_principal['Desconto_Pct']}% OFF)")
                            st.markdown(f"## R$ {lote_principal['Preco_Por']:,.2f}")
                            st.caption(f"Válido até {lote_principal['Validade']} ({lote_principal['Dias Restantes']}d)")
                        else:
                            st.caption("STATUS COMERCIAL / VALIDADE")
                            st.markdown(f"### {lote_principal['Status']}")
                            st.caption(f"Próximo vencimento: {lote_principal['Validade']}")

            with aba_q_estoque:
                with st.container(border=True):
                    st.markdown("**ESTOQUE FILIAL**")
                    e_col1, e_col2 = st.columns(2)
                    e_col1.metric("Disponível", f"{estoque_total_q} und.")
                    e_col2.metric("Próximo Vencimento", lote_principal["Validade"], delta=f"{lote_principal['Dias Restantes']} dias")

                    m_col1, m_col2 = st.columns(2)
                    m_col1.metric("Última Entrada", ultima_entrada_str)
                    m_col2.metric("Última Saída", ultima_saida_str)

                if len(lotes_ordenados) > 1:
                    st.caption(f"Lotes ativos deste produto ({len(lotes_ordenados)}):")
                    df_lotes_q = pd.DataFrame(lotes_ordenados)[["Status", "Lote", "Qtd", "Validade", "Dias Restantes"]]
                    st.dataframe(df_lotes_q, use_container_width=True, hide_index=True)

            with aba_q_baixa:
                with st.container(border=True):
                    if len(lotes_ordenados) > 1:
                        opcoes_lotes_q = {
                            f"{x['Status']} • Lote: {x['Lote']} | Val: {x['Validade']} ({x['Dias Restantes']}d) | Qtd: {x['Qtd']}": x
                            for x in lotes_ordenados
                        }
                        lote_escolhido_q_lbl = st.selectbox(
                            "Lote para baixar (ordenado pelo vencimento mais próximo):",
                            list(opcoes_lotes_q.keys()),
                            key=f"sel_lote_baixa_q_{cod_reduzido_q}",
                        )
                        lote_alvo_q = opcoes_lotes_q[lote_escolhido_q_lbl]
                    else:
                        lote_alvo_q = lote_principal
                        st.caption(
                            f"Lote selecionado: **{lote_alvo_q['Lote']}** • Validade: **{lote_alvo_q['Validade']}** ({lote_alvo_q['Dias Restantes']}d) • Disponível: **{lote_alvo_q['Qtd']} und.**"
                        )

                    max_q_baixa = max(1, int(lote_alvo_q["Qtd"]))
                    with st.form(f"form_baixa_rapida_q_{lote_alvo_q['ID']}"):
                        qtd_baixa_q = st.number_input(
                            "Qtd a baixar",
                            min_value=1,
                            max_value=max_q_baixa,
                            value=1,
                            step=1,
                        )
                        motivo_baixa_q = st.selectbox(
                            "Motivo da baixa *",
                            [
                                "Vendido em Promoção (Prejuízo Evitado)",
                                "Vendido (Preço Normal)",
                                "Avaria / Embalagem Danificada (Perda)",
                                "Perda / Vencido / Descarte",
                                "Ajuste de Inventário",
                            ],
                        )
                        obs_baixa_q = st.text_input(
                            "Observação (opcional)",
                            placeholder="Ex: Baixa rápida na gôndola",
                        )

                        if st.form_submit_button("✅ Confirmar Baixa", type="primary", use_container_width=True):
                            dar_baixa_produto(lote_alvo_q, qtd_baixa_q, motivo_baixa_q, obs_baixa_q)
                            st.toast(f"Baixa de {qtd_baixa_q} un. registrada ({motivo_baixa_q})!", icon="✅")
                            st.rerun()
        elif nome_catalogo_match:
            st.info(f"O código **{termo_limpo}** consta no catálogo como **{nome_catalogo_match}**, mas não há lotes ativos no estoque desta loja no momento.")
        else:
            st.warning(f"Nenhum produto encontrado no estoque desta loja para **'{termo_limpo}'**.")

# --- 9. CADASTRO DE NOVO LOTE / IMPORTAÇÃO / REGISTRO DE AVARIA ---
st.session_state.setdefault("scanner_ativo", False)
st.session_state.setdefault("limpar_form_cadastro", False)
st.session_state.setdefault("ultimo_ean_buscado", "")
st.session_state.setdefault("cad_validade_data", date.today() + timedelta(days=15))
st.session_state.setdefault("cad_custo_oculto", 0.0)
st.session_state.setdefault("cad_venda_oculto", 0.0)

st.session_state.setdefault("scanner_avaria_ativo", False)
st.session_state.setdefault("limpar_form_avaria", False)
st.session_state.setdefault("ultimo_ean_avaria", "")
st.session_state.setdefault("av_custo_oculto", 0.0)

if st.session_state["limpar_form_cadastro"]:
    st.session_state["cad_ean"] = ""
    st.session_state["cad_nome"] = ""
    st.session_state["cad_lote"] = ""
    if PODE_VER_CUSTOS:
        st.session_state["cad_custo"] = 0.0
        st.session_state["cad_venda"] = 0.0
    st.session_state["cad_custo_oculto"] = 0.0
    st.session_state["cad_venda_oculto"] = 0.0
    st.session_state["cad_avariado"] = False
    st.session_state["cad_validade_data"] = date.today() + timedelta(days=15)
    st.session_state["ultimo_ean_buscado"] = ""
    st.session_state["limpar_form_cadastro"] = False
else:
    st.session_state.setdefault("cad_ean", "")
    st.session_state.setdefault("cad_nome", "")
    st.session_state.setdefault("cad_lote", "")
    if PODE_VER_CUSTOS:
        st.session_state.setdefault("cad_custo", 0.0)
        st.session_state.setdefault("cad_venda", 0.0)
    st.session_state.setdefault("cad_avariado", False)

if st.session_state["limpar_form_avaria"]:
    st.session_state["av_ean"] = ""
    st.session_state["av_nome"] = ""
    if PODE_VER_CUSTOS:
        st.session_state["av_custo"] = 0.0
    st.session_state["av_custo_oculto"] = 0.0
    st.session_state["ultimo_ean_avaria"] = ""
    st.session_state["limpar_form_avaria"] = False
else:
    st.session_state.setdefault("av_ean", "")
    st.session_state.setdefault("av_nome", "")
    if PODE_VER_CUSTOS:
        st.session_state.setdefault("av_custo", 0.0)

titulo_expander = (
    "➕ Cadastrar Produto / Avariados / Importar Nota Fiscal (XML)"
    if PODE_IMPORTAR_LOTE
    else "➕ Cadastrar Produto / Registrar Avaria"
)

expandir_cadastro = (
    st.session_state["scanner_ativo"]
    or bool(st.session_state["cad_ean"])
    or st.session_state["scanner_avaria_ativo"]
    or bool(st.session_state["av_ean"])
    or st.session_state.pop("forcar_abrir_cadastro", False)
)

with st.expander(titulo_expander, expanded=expandir_cadastro):
    if PODE_IMPORTAR_LOTE:
        aba_unit, aba_avaria_perda, aba_lote = st.tabs([
            "📷 Cadastro Unitário / Avaria p/ Promoção",
            "⚠️ Registrar Avaria (Perda Direta)",
            "📥 Importar Nota Fiscal (XML) ou Planilha",
        ])
    else:
        aba_unit, aba_avaria_perda = st.tabs([
            "📷 Cadastro Unitário / Avaria p/ Promoção",
            "⚠️ Registrar Avaria (Perda Direta)",
        ])
        aba_lote = None

    with aba_unit:
        ean = st.text_input(
            "📟 Código de Barras / EAN (Leitor ao vivo, USB ou digite):",
            placeholder="Bipe aqui ou abra o leitor ao vivo...",
            key="cad_ean",
            on_change=on_ean_digitado_ou_bipado,
        )

        label_cam = "⏹️ Fechar Leitor ao Vivo" if st.session_state["scanner_ativo"] else "📷 Abrir Leitor ao Vivo"
        if st.button(label_cam, use_container_width=True, type="secondary" if st.session_state["scanner_ativo"] else "primary"):
            st.session_state["scanner_ativo"] = not st.session_state["scanner_ativo"]
            st.rerun()

        if st.session_state["scanner_ativo"]:
            renderizar_leitor_ao_vivo(alvo_placeholder="bipe aqui", widget_id="reader_cad")

        st.caption("Atalhos rápidos de validade (toque rápido na gôndola):")
        at1, at2, at3, at4 = st.columns(4)
        if at1.button("+5d", key="btn_at_5d", use_container_width=True):
            st.session_state["cad_validade_data"] = date.today() + timedelta(days=5)
        if at2.button("+15d", key="btn_at_15d", use_container_width=True):
            st.session_state["cad_validade_data"] = date.today() + timedelta(days=15)
        if at3.button("+30d", key="btn_at_30d", use_container_width=True):
            st.session_state["cad_validade_data"] = date.today() + timedelta(days=30)
        if at4.button("+60d", key="btn_at_60d", use_container_width=True):
            st.session_state["cad_validade_data"] = date.today() + timedelta(days=60)

        with st.form("form_cadastro", clear_on_submit=False):
            nome = st.text_input("Nome do Produto *", key="cad_nome")
            c_lote, c_qtd, c_val = st.columns([2, 1, 1.6])
            lote = c_lote.text_input("Lote (opcional)", key="cad_lote")
            qtd = c_qtd.number_input("Qtd *", min_value=1, value=1, step=1)
            validade = c_val.date_input("Validade *", value=st.session_state["cad_validade_data"])

            if PODE_VER_CUSTOS:
                c_custo, c_venda = st.columns(2)
                preco_custo = c_custo.number_input("Custo (R$)", min_value=0.0, step=0.50, format="%.2f", key="cad_custo")
                preco_venda = c_venda.number_input("Venda (R$)", min_value=0.0, step=0.50, format="%.2f", key="cad_venda")
            else:
                preco_custo = st.session_state.get("cad_custo_oculto", 0.0)
                preco_venda = st.session_state.get("cad_venda_oculto", 0.0)

            eh_avariado_cad = st.checkbox(
                "📦 Produto Avariado (embalagem amassada/danificada — ativar desconto e etiqueta de promoção imediatamente)",
                key="cad_avariado",
            )

            if st.form_submit_button("💾 Salvar Produto", type="primary", use_container_width=True):
                if nome.strip():
                    adicionar_produto(
                        nome,
                        lote,
                        qtd,
                        preco_custo,
                        validade,
                        ean,
                        preco_venda if preco_venda > 0 else None,
                        avariado=eh_avariado_cad,
                    )
                    st.session_state["limpar_form_cadastro"] = True
                    st.toast(f"'{nome}' cadastrado com sucesso!", icon="✅")
                    st.rerun()
                else:
                    st.error("Preencha o nome do produto.")

    with aba_avaria_perda:
        st.caption("Use esta aba para registrar **perdas imediatas por avaria** (pacote rasgado, lata estufada, produto vazando ou quebrado na loja que não pode ir para venda).")
        av_ean = st.text_input(
            "📟 Código de Barras / EAN do item avariado (opcional):",
            placeholder="Bipe o item avariado aqui...",
            key="av_ean",
            on_change=on_avaria_ean_bipado,
        )
        lbl_cam_av = "⏹️ Fechar Câmera Avaria" if st.session_state["scanner_avaria_ativo"] else "📷 Bipar Item Avariado"
        if st.button(lbl_cam_av, key="btn_cam_avaria", use_container_width=True, type="secondary" if st.session_state["scanner_avaria_ativo"] else "primary"):
            st.session_state["scanner_avaria_ativo"] = not st.session_state["scanner_avaria_ativo"]
            st.rerun()

        if st.session_state["scanner_avaria_ativo"]:
            renderizar_leitor_ao_vivo(alvo_placeholder="bipe o item avariado", widget_id="reader_avaria")

        opcoes_lotes_avaria = {"➕ Lançamento avulso (não descontar de lote cadastrado)": None}
        for row_av in dados_processados:
            if int(row_av["Qtd"]) > 0:
                lbl_lote_av = f"📦 Descontar do estoque: ID {row_av['ID']} — {row_av['Produto']} (Lote: {row_av['Lote']} | Disp: {row_av['Qtd']} un.)"
                opcoes_lotes_avaria[lbl_lote_av] = row_av

        lote_vinculado_lbl = st.selectbox(
            "Origem do estoque avariado:",
            list(opcoes_lotes_avaria.keys()),
            key="sel_origem_avaria",
        )
        lote_vinculado_obj = opcoes_lotes_avaria[lote_vinculado_lbl]

        with st.form("form_registro_avaria_direta"):
            if lote_vinculado_obj is not None:
                max_av_qtd = max(1, int(lote_vinculado_obj["Qtd"]))
                av_c1, av_c2 = st.columns([1.2, 2.8])
                av_qtd = av_c1.number_input(
                    "Qtd avariada *",
                    min_value=1,
                    max_value=max_av_qtd,
                    value=1,
                    step=1,
                )
                av_tipo = av_c2.selectbox(
                    "Tipo de avaria *",
                    [
                        "Embalagem rasgada / furada",
                        "Lata amassada / estufada",
                        "Produto vazando / quebrado",
                        "Avaria no transporte / descarga",
                        "Outro dano físico",
                    ],
                )
                av_obs = st.text_input("Observação (opcional)", placeholder="Ex: Caiu na reposição do corredor 3")
                av_nome_final = lote_vinculado_obj["Produto"]
                av_custo_final = float(lote_vinculado_obj["Custo Unit. (R$)"])
            else:
                av_nome_final = st.text_input("Nome do Produto Avariado *", key="av_nome")
                if PODE_VER_CUSTOS:
                    av_c1, av_c2, av_c3 = st.columns([1.0, 1.4, 2.0])
                    av_qtd = av_c1.number_input("Qtd *", min_value=1, value=1, step=1)
                    av_custo_final = av_c2.number_input("Custo Unit. (R$)", min_value=0.0, step=0.50, format="%.2f", key="av_custo")
                    av_tipo = av_c3.selectbox(
                        "Tipo de avaria *",
                        [
                            "Embalagem rasgada / furada",
                            "Lata amassada / estufada",
                            "Produto vazando / quebrado",
                            "Avaria no transporte / descarga",
                            "Outro dano físico",
                        ],
                    )
                else:
                    av_c1, av_c2 = st.columns([1.2, 2.4])
                    av_qtd = av_c1.number_input("Qtd *", min_value=1, value=1, step=1)
                    av_tipo = av_c2.selectbox(
                        "Tipo de avaria *",
                        [
                            "Embalagem rasgada / furada",
                            "Lata amassada / estufada",
                            "Produto vazando / quebrado",
                            "Avaria no transporte / descarga",
                            "Outro dano físico",
                        ],
                    )
                    av_custo_final = st.session_state.get("av_custo_oculto", 0.0)
                av_obs = st.text_input("Observação (opcional)", placeholder="Ex: Pacote de arroz furado na gôndola")

            if st.form_submit_button("⚠️ Registrar Perda por Avaria", type="primary", use_container_width=True):
                if str(av_nome_final or "").strip():
                    registrar_avaria_perda_direta(
                        nome=av_nome_final,
                        qtd=av_qtd,
                        preco_custo=av_custo_final,
                        tipo_avaria=av_tipo,
                        observacao=av_obs,
                        ean=av_ean,
                        lote_existente=lote_vinculado_obj,
                    )
                    st.session_state["limpar_form_avaria"] = True
                    st.toast(f"Avaria de {av_qtd} un. registrada no relatório!", icon="⚠️")
                    st.rerun()
                else:
                    st.error("Informe o nome do produto avariado.")

    if aba_lote is not None:
        with aba_lote:
            st.caption("Envie o arquivo **XML da Nota Fiscal (NF-e)** do fornecedor ou uma planilha (**CSV / Excel**). Depois, preencha apenas as datas de validade na tabela e salve tudo de uma vez.")
            arquivo_import = st.file_uploader(
                "Selecione o XML da NF-e ou Planilha:",
                type=["xml", "csv", "xlsx"],
                key="uploader_nfe"
            )

            if arquivo_import is not None:
                try:
                    if arquivo_import.name.lower().endswith(".xml"):
                        df_importado = ler_xml_nfe(arquivo_import.read())
                    else:
                        df_importado = ler_planilha_importacao(arquivo_import)

                    if df_importado.empty:
                        st.warning("Não encontrei itens válidos neste arquivo.")
                    else:
                        st.info(f"**{len(df_importado)} produto(s)** encontrados! Ajuste a coluna **Validade** e salve:")
                        df_editado = st.data_editor(
                            df_importado,
                            use_container_width=True,
                            hide_index=True,
                            num_rows="dynamic",
                            column_config={
                                "Importar": st.column_config.CheckboxColumn("Importar?", default=True),
                                "EAN": st.column_config.TextColumn("Código EAN"),
                                "Produto": st.column_config.TextColumn("Nome do Produto", required=True),
                                "Lote": st.column_config.TextColumn("Lote"),
                                "Qtd": st.column_config.NumberColumn("Qtd", min_value=1, step=1),
                                "Custo Unit. (R$)": st.column_config.NumberColumn("Custo Unit. (R$)", min_value=0.0, format="R$ %.2f"),
                                "Preço Venda (R$)": st.column_config.NumberColumn("Preço Venda (R$)", min_value=0.0, format="R$ %.2f"),
                                "Validade": st.column_config.DateColumn("Validade *", format="DD/MM/YYYY", required=True),
                            },
                            key="editor_importacao_nfe"
                        )

                        selecionados = df_editado[df_editado["Importar"] == True]
                        if st.button(f"💾 Importar {len(selecionados)} Produto(s) para o Estoque", type="primary", use_container_width=True):
                            if selecionados.empty:
                                st.warning("Marque pelo menos 1 item na coluna 'Importar?' para salvar.")
                            else:
                                qtd_salvos = adicionar_produtos_em_lote(selecionados.to_dict(orient="records"))
                                st.success(f"✅ {qtd_salvos} lote(s) importado(s) com sucesso!")
                                st.rerun()
                except Exception as erro_xml:
                    st.error(f"Erro ao ler o arquivo: {erro_xml}")

# --- 10. VISUALIZAÇÃO MOBILE-FIRST (CARDS) / TABELA, ETIQUETAS EM PDF A4 ---
def _definir_filtro_status(novo_valor):
    st.session_state["filtro_status_select"] = novo_valor

if dados_processados:
    df = pd.DataFrame(dados_processados).sort_values(by="Dias Restantes")

    b_act1, b_act2, b_act3 = st.columns([2, 1.5, 1.5])
    with b_act1:
        termo_busca = st.text_input(
            "🔍 Buscar produto, EAN ou lote",
            placeholder="Buscar produto, EAN ou lote...",
            label_visibility="collapsed",
        )
    with b_act2:
        if st.button("📷 Bip / Cadastrar", key="btn_rapido_bip_cad", use_container_width=True, type="primary"):
            st.session_state["forcar_abrir_cadastro"] = True
            st.rerun()
    with b_act3:
        modo_visualizacao = st.selectbox(
            "Visualização:",
            ["📱 Cards Mobile", "📊 Tabela Completa"],
            index=0,
            label_visibility="collapsed",
        )

    pills_config = [
        ("Todos", f"Todos ({len(dados_processados)})"),
        ("Apenas Críticos (≤ 30 dias) e Avariados", f"🚨 Críticos ({qtd_criticos})"),
        ("🔴 VENCIDO", f"🔴 Vencidos ({qtd_vencidos})"),
        ("🟠 URGENTE (≤ 7d)", f"🟠 Urgentes ≤7d ({qtd_urgentes})"),
        ("🟣 AVARIADO (Promoção)", f"🟣 Avariados ({qtd_avariados})"),
        ("🟢 OK", f"🟢 Em dia ({qtd_ok})"),
    ]
    pill_cols = st.columns(len(pills_config))
    for idx_p, (val_pill, lbl_pill) in enumerate(pills_config):
        ativo_p = st.session_state["filtro_status_select"] == val_pill
        pill_cols[idx_p].button(
            lbl_pill,
            key=f"pill_filtro_{idx_p}",
            use_container_width=True,
            type="primary" if ativo_p else "secondary",
            on_click=_definir_filtro_status,
            args=(val_pill,),
        )

    c_filt_extra, c_tg, c_csv = st.columns([2.2, 1.4, 1.4])
    opcoes_select_status = [
        "Todos",
        "Apenas Críticos (≤ 30 dias) e Avariados",
        "🔴 VENCIDO",
        "🟣 AVARIADO (Promoção)",
        "🟠 URGENTE (≤ 7d)",
        "🟡 ATENÇÃO (≤ 30d)",
        "🟢 OK",
    ]
    if st.session_state["filtro_status_select"] not in opcoes_select_status:
        st.session_state["filtro_status_select"] = "Todos"

    filtro_status = c_filt_extra.selectbox(
        "Filtrar por situação:",
        opcoes_select_status,
        key="filtro_status_select",
        label_visibility="collapsed",
    )

    if PODE_ENVIAR_TELEGRAM:
        with c_tg:
            if st.button("📲 Telegram", key="btn_tg_topo", use_container_width=True):
                ok, msg = enviar_resumo_telegram(produtos_salvos, loja.get("telegram_chat_id"), loja["nome_loja"])
                if ok:
                    st.toast(msg, icon="✅")
                    st.success(msg)
                else:
                    st.warning(msg)
        with c_csv:
            df_export = df.drop(columns=["Validade_ISO", "Preco_De", "Preco_Por", "Desconto_Pct", "Criado_Em", "Avariado"])
            csv = df_export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
            st.download_button(
                label="📥 CSV",
                data=csv,
                file_name=f"estoque_{loja['nome_loja'].lower().replace(' ', '_')}_{hoje}.csv",
                mime="text/csv",
                use_container_width=True,
            )

    df_filtrado = df.copy()
    if termo_busca.strip():
        mask = (
            df_filtrado["Produto"].astype(str).str.contains(termo_busca, case=False, na=False, regex=False) |
            df_filtrado["Lote"].astype(str).str.contains(termo_busca, case=False, na=False, regex=False) |
            df_filtrado["EAN"].astype(str).str.contains(termo_busca, case=False, na=False, regex=False)
        )
        df_filtrado = df_filtrado[mask]

    if filtro_status == "Apenas Críticos (≤ 30 dias) e Avariados":
        df_filtrado = df_filtrado[(df_filtrado["Dias Restantes"] <= 30) | (df_filtrado["Avariado"] == True)]
    elif filtro_status != "Todos":
        df_filtrado = df_filtrado[df_filtrado["Status"] == filtro_status]

    if modo_visualizacao == "📱 Cards Mobile":
        if df_filtrado.empty:
            st.info("Nenhum produto encontrado para o filtro selecionado.")
        else:
            lista_cards = list(df_filtrado.iterrows())
            for i in range(0, len(lista_cards), 2):
                grid_cols = st.columns(2)
                for j in range(2):
                    if i + j >= len(lista_cards):
                        break
                    _, row_c = lista_cards[i + j]
                    dias_c = int(row_c["Dias Restantes"])
                    if dias_c < 0:
                        card_cls = "vp-card-vencido"
                        dias_badge = f"VENCIDO há {abs(dias_c)}d"
                    elif row_c["Avariado"]:
                        card_cls = "vp-card-avariado"
                        dias_badge = f"AVARIADO ({dias_c}d)"
                    elif dias_c <= 7:
                        card_cls = "vp-card-urgente"
                        dias_badge = f"URGENTE ({dias_c}d)"
                    elif dias_c <= 30:
                        card_cls = "vp-card-atencao"
                        dias_badge = f"ATENÇÃO ({dias_c}d)"
                    else:
                        card_cls = ""
                        dias_badge = f"EM DIA ({dias_c}d)"

                    custo_txt = f" • Custo: R$ {float(row_c['Custo Unit. (R$)']):,.2f}" if PODE_VER_CUSTOS else ""
                    promo_html = ""
                    if dias_c < 0:
                        promo_html = '<div class="vp-promo-box vp-promo-vencido">⛔ Retirar imediatamente da área de venda</div>'
                    elif int(row_c["Desconto_Pct"]) > 0 and float(row_c["Preco_Por"]) > 0 and float(row_c["Preco_De"]) > 0:
                        tag_av_card = " (Avaria)" if row_c["Avariado"] else ""
                        promo_html = (
                            f'<div class="vp-promo-box">'
                            f'<span>🏷️ Sugestão: {int(row_c["Desconto_Pct"])}% OFF{tag_av_card}</span>'
                            f'<span><span class="vp-price-strike">R$ {float(row_c["Preco_De"]):,.2f}</span>'
                            f'<span class="vp-price-now">R$ {float(row_c["Preco_Por"]):,.2f}</span></span>'
                            f'</div>'
                        )
                    elif row_c["Ação / Etiqueta"] and not str(row_c["Ação / Etiqueta"]).startswith("—"):
                        promo_html = f'<div class="vp-promo-box"><span>{row_c["Ação / Etiqueta"]}</span></div>'

                    with grid_cols[j]:
                        st.markdown(f"""
                        <div class="vp-mobile-card {card_cls}">
                            <div class="vp-card-top">
                                <span class="vp-status-badge">{row_c['Status']} • {dias_badge}</span>
                                <span class="vp-qtd-pill">{row_c['Qtd']} un.</span>
                            </div>
                            <div class="vp-prod-title">{row_c['Produto']}</div>
                            <div class="vp-prod-meta">📅 Val: <b>{row_c['Validade']}</b> • Lote: <b>{row_c['Lote']}</b>{custo_txt}</div>
                            {promo_html}
                        </div>
                        """, unsafe_allow_html=True)

                        a_col1, a_col2 = st.columns([3, 1])
                        if a_col1.button("📤 Dar Baixa", key=f"card_baixa_{row_c['ID']}", use_container_width=True):
                            dar_baixa_produto(
                                row_c,
                                1,
                                "Vendido em Promoção (Prejuízo Evitado)" if int(row_c["Desconto_Pct"]) > 0 else "Perda / Vencido / Descarte",
                                "Baixa rápida pelo cartão (1 un.)",
                            )
                            st.toast(f"1 un. de {row_c['Produto']} baixada!", icon="✅")
                            st.rerun()
                        if a_col2.button("🔍", key=f"card_cons_{row_c['ID']}", use_container_width=True, help="Consultar na gôndola"):
                            st.session_state["consulta_gondola_input"] = row_c["EAN"] or str(row_c["ID"])
                            st.session_state["forcar_abrir_gondola"] = True
                            st.rerun()
    else:
        if PODE_VER_CUSTOS:
            colunas_visiveis = [
                "Status", "Produto", "Lote", "Qtd", "Custo Unit. (R$)",
                "Total Lote (R$)", "Validade", "Dias Restantes", "Ação / Etiqueta"
            ]
        else:
            colunas_visiveis = [
                "Status", "Produto", "Lote", "Qtd", "Validade", "Dias Restantes", "Ação / Etiqueta"
            ]

        st.dataframe(
            df_filtrado[colunas_visiveis],
            use_container_width=True,
            hide_index=True,
            column_config={
                "Custo Unit. (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
                "Total Lote (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
            }
        )

    itens_promocao = df[df["Desconto_Pct"] > 0]
    if not itens_promocao.empty:
        with st.expander("🏷️ Gerar Etiquetas de Promoção (PDF A4 — Grade 2×3)", expanded=st.session_state.pop("forcar_abrir_etiquetas", False)):
            st.caption("Edite os valores diretamente na tabela abaixo (**Preço DE**, **Preço POR**, **% OFF** ou **Cópias**) antes de baixar o PDF A4.")

            recalcular_auto_pct = st.checkbox(
                "Recalcular % OFF automaticamente ao alterar Preço DE ou Preço POR",
                value=True,
                key="chk_recalc_pct_etq",
            )

            linhas_iniciais_etq = []
            for _, r in itens_promocao.iterrows():
                linhas_iniciais_etq.append({
                    "Imprimir": True,
                    "Produto": r["Produto"],
                    "Preco_De": float(r["Preco_De"]),
                    "Preco_Por": float(r["Preco_Por"]),
                    "Desconto_Pct": int(r["Desconto_Pct"]),
                    "Cópias": 1,
                })

            df_etq_base = pd.DataFrame(linhas_iniciais_etq)
            df_etq_editado = st.data_editor(
                df_etq_base,
                use_container_width=True,
                hide_index=True,
                column_config={
                    "Imprimir": st.column_config.CheckboxColumn("Imprimir?", default=True),
                    "Produto": st.column_config.TextColumn("Nome na Etiqueta", required=True),
                    "Preco_De": st.column_config.NumberColumn("Preço DE (R$)", min_value=0.0, step=0.10, format="R$ %.2f"),
                    "Preco_Por": st.column_config.NumberColumn("Preço POR (R$)", min_value=0.0, step=0.10, format="R$ %.2f"),
                    "Desconto_Pct": st.column_config.NumberColumn("% OFF", min_value=0, max_value=99, step=1, format="%d%%"),
                    "Cópias": st.column_config.NumberColumn("Cópias", min_value=1, max_value=24, step=1),
                },
                key="editor_valores_etiquetas_a4",
            )

            itens_marcados_etq = df_etq_editado[df_etq_editado["Imprimir"] == True]
            if not itens_marcados_etq.empty:
                fila_impressao_etq = []
                for _, row_e in itens_marcados_etq.iterrows():
                    p_de = float_seguro(row_e.get("Preco_De"), 0.0)
                    p_por = float_seguro(row_e.get("Preco_Por"), 0.0)
                    pct_val = int(round(float_seguro(row_e.get("Desconto_Pct"), 0.0)))

                    if recalcular_auto_pct and p_de > 0 and p_por > 0 and p_de > p_por:
                        pct_val = int(round(((p_de - p_por) / p_de) * 100))

                    qtd_copias = int_seguro(row_e.get("Cópias"), 1)
                    item_final_etq = {
                        "Produto": str(row_e.get("Produto") or "").strip() or "PRODUTO EM OFERTA",
                        "Preco_De": p_de,
                        "Preco_Por": p_por,
                        "Desconto_Pct": pct_val,
                    }
                    for _ in range(qtd_copias):
                        fila_impressao_etq.append(item_final_etq)

                total_etq = len(fila_impressao_etq)
                total_folhas = (total_etq + 5) // 6
                st.info(f"**{total_etq} etiqueta(s)** pronta(s) • **{total_folhas} folha(s) A4** (grade 2×3 com guia de corte).")

                pdf_etiquetas_bytes = gerar_pdf_etiquetas_a4(fila_impressao_etq)
                st.download_button(
                    label=f"📄 Baixar PDF A4 ({total_etq} Etiqueta(s))",
                    data=pdf_etiquetas_bytes,
                    file_name=f"etiquetas_promocao_{loja['nome_loja'].lower().replace(' ', '_')}_{hoje}.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                )
            else:
                st.warning("Marque pelo menos 1 item na coluna 'Imprimir?' para gerar o PDF.")
    elif st.session_state["navegacao_topo"] == "Placas A4":
        st.info("Nenhum item em promoção no momento (≤ 30 dias ou avariado) para gerar etiquetas A4.")
else:
    df = pd.DataFrame()
    st.info("Nenhum produto cadastrado ainda nesta loja. Clique em '➕ Cadastrar Produto' acima para começar.")

st.divider()

# --- 11. OPERAÇÕES DE BAIXA, EDIÇÃO, RELATÓRIO MENSAL, AUDITORIA E EQUIPE ---
st.session_state.setdefault("scanner_edit_ativo", False)
st.session_state.setdefault("ultimo_id_editado", None)

nomes_abas = []
if PODE_VER_CUSTOS and st.session_state["navegacao_topo"] == "Relatório":
    nomes_abas.extend(["📊 Relatório Mensal", "📜 Histórico & Auditoria"])
    if not df.empty:
        nomes_abas.append("📤 Dar Baixa no Estoque")
        if PODE_EDITAR:
            nomes_abas.append("✏️ Editar Produto Salvo")
else:
    if not df.empty:
        nomes_abas.append("📤 Dar Baixa no Estoque")
        if PODE_EDITAR:
            nomes_abas.append("✏️ Editar Produto Salvo")
    if PODE_VER_CUSTOS:
        nomes_abas.extend(["📊 Relatório Mensal", "📜 Histórico & Auditoria"])

if PODE_GERENCIAR_EQUIPE:
    nomes_abas.append("👥 Equipe & Permissões")

def _renderizar_aba_baixa(opcoes_itens):
    item_escolhido_baixa = st.selectbox("Selecione o lote para dar baixa:", list(opcoes_itens.keys()), key="sel_baixa")
    dados_baixa = opcoes_itens[item_escolhido_baixa]
    max_qtd_b = max(1, int(dados_baixa["Qtd"]))

    with st.form("form_baixa_motivo"):
        qtd_baixa = st.number_input(
            "Qtd a baixar",
            min_value=1,
            max_value=max_qtd_b,
            value=max_qtd_b,
            step=1,
        )
        motivo_baixa = st.selectbox(
            "Motivo da baixa *",
            [
                "Vendido em Promoção (Prejuízo Evitado)",
                "Vendido (Preço Normal)",
                "Avaria / Embalagem Danificada (Perda)",
                "Perda / Vencido / Descarte",
                "Ajuste de Inventário",
            ],
        )
        obs_baixa = st.text_input("Observação (opcional)", placeholder="Ex: Etiqueta 25% OFF na ponta de gôndola")

        if st.form_submit_button("✅ Confirmar Baixa e Registrar Auditoria", type="primary", use_container_width=True):
            dar_baixa_produto(dados_baixa, qtd_baixa, motivo_baixa, obs_baixa)
            st.success(f"Baixa de {qtd_baixa} un. registrada ({motivo_baixa})!")
            st.rerun()

def _renderizar_aba_edicao(opcoes_itens):
    item_escolhido_edit = st.selectbox("Selecione o produto que deseja alterar:", list(opcoes_itens.keys()), key="sel_edit")
    dados_item = opcoes_itens[item_escolhido_edit]
    id_edit_atual = int(dados_item["ID"])

    if st.session_state["ultimo_id_editado"] != id_edit_atual:
        st.session_state["ultimo_id_editado"] = id_edit_atual
        st.session_state["edit_ean_input"] = str(dados_item.get("EAN") or "").strip()
        st.session_state["scanner_edit_ativo"] = False

    novo_ean = st.text_input(
        "📟 Código de Barras / EAN:",
        placeholder="Editar EAN aqui ou bipar...",
        key="edit_ean_input",
        on_change=on_edit_ean_alterado,
    )
    lbl_cam_edit = "⏹️ Fechar Câmera" if st.session_state["scanner_edit_ativo"] else "📷 Bipar EAN"
    if st.button(lbl_cam_edit, key="btn_cam_edit", use_container_width=True, type="secondary" if st.session_state["scanner_edit_ativo"] else "primary"):
        st.session_state["scanner_edit_ativo"] = not st.session_state["scanner_edit_ativo"]
        st.rerun()

    if st.session_state["scanner_edit_ativo"]:
        renderizar_leitor_ao_vivo(alvo_placeholder="editar ean aqui", widget_id="reader_edit")

    with st.form("form_edicao"):
        novo_nome = st.text_input("Nome do Produto", value=dados_item["Produto"])
        e_lote, e_qtd, e_val = st.columns([2, 1, 1.6])
        novo_lote = e_lote.text_input("Lote", value=dados_item["Lote"])
        nova_qtd = e_qtd.number_input("Qtd", min_value=1, value=max(1, int(dados_item["Qtd"])), step=1)
        nova_validade = e_val.date_input("Validade", value=dados_item["Validade_ISO"])

        e_custo, e_venda = st.columns(2)
        novo_custo = e_custo.number_input("Custo (R$)", min_value=0.0, value=float(dados_item["Custo Unit. (R$)"]), step=0.50, format="%.2f")
        nova_venda = e_venda.number_input("Venda (R$)", min_value=0.0, value=float(dados_item["Preço Venda (R$)"]), step=0.50, format="%.2f")

        novo_avariado = st.checkbox(
            "📦 Marcar como Produto Avariado (destinar para promoção)",
            value=bool(dados_item["Avariado"]),
        )

        if st.form_submit_button("✅ Salvar Alterações", type="primary", use_container_width=True):
            if novo_nome.strip():
                atualizar_produto(
                    id_edit_atual,
                    novo_nome,
                    novo_lote,
                    nova_qtd,
                    novo_custo,
                    nova_validade,
                    nova_venda if nova_venda > 0 else None,
                    novo_ean,
                    avariado=novo_avariado,
                )
                st.session_state["ultimo_id_editado"] = None
                st.success("Produto atualizado com sucesso!")
                st.rerun()
            else:
                st.error("O nome do produto não pode ficar em branco.")

def _renderizar_aba_relatorio():
    st.subheader("📊 Fechamento Mensal — Perdas vs. Prejuízo Evitado")

    if logs_auditoria:
        df_rel = pd.DataFrame(logs_auditoria)
        dt_parsed = pd.to_datetime(df_rel["criado_em"], errors="coerce")
        if dt_parsed.dt.tz is not None:
            dt_local = dt_parsed.dt.tz_convert("America/Sao_Paulo")
        else:
            dt_local = dt_parsed.dt.tz_localize("UTC").dt.tz_convert("America/Sao_Paulo")

        df_rel["Mes_Ano"] = dt_local.dt.strftime("%Y-%m").fillna(hoje.strftime("%Y-%m"))
        df_rel["Data_Fmt"] = dt_local.dt.strftime("%d/%m/%Y %H:%M").fillna("—")
        df_rel["valor_total"] = pd.to_numeric(df_rel["valor_total"], errors="coerce").fillna(0.0)
        df_rel["quantidade"] = pd.to_numeric(df_rel["quantidade"], errors="coerce").fillna(0).astype(int)

        mes_atual_key = hoje.strftime("%Y-%m")
        meses_disponiveis = sorted(df_rel["Mes_Ano"].unique().tolist(), reverse=True)
        if mes_atual_key not in meses_disponiveis:
            meses_disponiveis.insert(0, mes_atual_key)

        mapa_meses = {m: f"{m[5:7]}/{m[0:4]}" for m in meses_disponiveis}
        mes_escolhido = st.selectbox(
            "Selecione o mês de referência:",
            meses_disponiveis,
            format_func=lambda x: mapa_meses[x],
            key="sel_mes_relatorio",
        )

        df_mes = df_rel[df_rel["Mes_Ano"] == mes_escolhido]
        baixas_mes = df_mes[df_mes["acao"] == "BAIXA"]

        evitado_mes = float(baixas_mes[baixas_mes["motivo"].astype(str).str.contains("Promoção", na=False)]["valor_total"].sum())
        qtd_evitado_mes = int(baixas_mes[baixas_mes["motivo"].astype(str).str.contains("Promoção", na=False)]["quantidade"].sum())

        mask_perdas_mes = baixas_mes["motivo"].astype(str).str.contains("Perda|Avaria", na=False)
        perda_mes = float(baixas_mes[mask_perdas_mes]["valor_total"].sum())
        qtd_perda_mes = int(baixas_mes[mask_perdas_mes]["quantidade"].sum())

        normal_mes = float(baixas_mes[baixas_mes["motivo"].astype(str).str.contains("Normal", na=False)]["valor_total"].sum())
        entradas_mes = float(df_mes[df_mes["acao"].isin(["CADASTRO", "IMPORTACAO_LOTE"])]["valor_total"].sum())

        total_critico_mes = evitado_mes + perda_mes
        taxa_recuperacao = (evitado_mes / total_critico_mes * 100.0) if total_critico_mes > 0 else 100.0

        rm1, rm2 = st.columns(2)
        rm1.metric("🛡️ Prejuízo Evitado", f"R$ {evitado_mes:,.2f}", delta=f"{qtd_evitado_mes} un. salvas")
        rm2.metric("📉 Perda / Avaria / Descarte", f"R$ {perda_mes:,.2f}", delta=f"-{qtd_perda_mes} un. perdidas" if qtd_perda_mes > 0 else "0 un.", delta_color="inverse")

        rm3, rm4 = st.columns(2)
        rm3.metric("📈 Taxa de Recuperação", f"{taxa_recuperacao:.1f}%", help="Percentual do valor crítico/avariado que foi salvo em promoção em vez de virar perda.")
        rm4.metric("📦 Entradas / Venda Normal", f"R$ {entradas_mes:,.2f}", delta=f"R$ {normal_mes:,.2f} venda normal")

        st.divider()

        st.markdown("**📅 Evolução Mensal (Prejuízo Evitado vs. Perdas e Avarias)**")
        baixas_todas = df_rel[df_rel["acao"] == "BAIXA"].copy()
        if not baixas_todas.empty:
            baixas_todas["Prejuízo Evitado (R$)"] = baixas_todas.apply(
                lambda r: r["valor_total"] if "Promoção" in str(r.get("motivo") or "") else 0.0, axis=1
            )
            baixas_todas["Perda / Avaria (R$)"] = baixas_todas.apply(
                lambda r: r["valor_total"] if ("Perda" in str(r.get("motivo") or "") or "Avaria" in str(r.get("motivo") or "")) else 0.0, axis=1
            )
            df_evolucao = (
                baixas_todas.groupby("Mes_Ano", as_index=True)[["Prejuízo Evitado (R$)", "Perda / Avaria (R$)"]]
                .sum()
                .sort_index()
            )
            df_evolucao.index = [f"{idx[5:7]}/{idx[0:4]}" for idx in df_evolucao.index]
            st.bar_chart(df_evolucao, color=["#10B981", "#EF4444"])
        else:
            st.info("Ainda não há baixas registradas para montar o gráfico mensal.")

        st.markdown(f"**🔴 Maiores Perdas & Avarias em {mapa_meses[mes_escolhido]}**")
        df_perdas_prod = baixas_mes[mask_perdas_mes]
        if not df_perdas_prod.empty:
            top_perdas = (
                df_perdas_prod.groupby("produto_nome", as_index=False)
                .agg(Qtd=("quantidade", "sum"), Perda_RS=("valor_total", "sum"))
                .sort_values(by="Perda_RS", ascending=False)
                .head(10)
                .rename(columns={"produto_nome": "Produto", "Perda_RS": "Perda (R$)"})
            )
            st.dataframe(
                top_perdas,
                use_container_width=True,
                hide_index=True,
                column_config={"Perda (R$)": st.column_config.NumberColumn(format="R$ %.2f")},
            )
        else:
            st.success("Nenhuma perda ou avaria registrada neste mês!")

        st.markdown(f"**🟢 Mais Recuperados na Promoção em {mapa_meses[mes_escolhido]}**")
        df_evit_prod = baixas_mes[baixas_mes["motivo"].astype(str).str.contains("Promoção", na=False)]
        if not df_evit_prod.empty:
            top_evit = (
                df_evit_prod.groupby("produto_nome", as_index=False)
                .agg(Qtd=("quantidade", "sum"), Salvo_RS=("valor_total", "sum"))
                .sort_values(by="Salvo_RS", ascending=False)
                .head(10)
                .rename(columns={"produto_nome": "Produto", "Salvo_RS": "Prejuízo Evitado (R$)"})
            )
            st.dataframe(
                top_evit,
                use_container_width=True,
                hide_index=True,
                column_config={"Prejuízo Evitado (R$)": st.column_config.NumberColumn(format="R$ %.2f")},
            )
        else:
            st.info("Nenhuma venda promocional registrada neste mês.")

        if not df_mes.empty:
            csv_mes = df_mes[["Data_Fmt", "usuario_nome", "acao", "motivo", "produto_nome", "lote", "quantidade", "valor_total", "detalhes"]].rename(columns={
                "Data_Fmt": "Data/Hora",
                "usuario_nome": "Responsável",
                "acao": "Ação",
                "motivo": "Motivo",
                "produto_nome": "Produto",
                "lote": "Lote",
                "quantidade": "Qtd",
                "valor_total": "Valor (R$)",
                "detalhes": "Detalhes",
            }).to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")

            st.download_button(
                label=f"📥 Baixar Fechamento de {mapa_meses[mes_escolhido]} (Excel/CSV)",
                data=csv_mes,
                file_name=f"relatorio_mensal_{loja['nome_loja'].lower().replace(' ', '_')}_{mes_escolhido}.csv",
                mime="text/csv",
                use_container_width=True,
            )
    else:
        st.info("Ainda não há movimentações registradas para gerar o relatório mensal.")

def _renderizar_aba_auditoria():
    if logs_auditoria:
        df_logs = pd.DataFrame(logs_auditoria)
        dt_logs_parsed = pd.to_datetime(df_logs["criado_em"], errors="coerce")
        if dt_logs_parsed.dt.tz is not None:
            dt_logs_local = dt_logs_parsed.dt.tz_convert("America/Sao_Paulo")
        else:
            dt_logs_local = dt_logs_parsed.dt.tz_localize("UTC").dt.tz_convert("America/Sao_Paulo")

        df_logs["Mes_Ano"] = dt_logs_local.dt.strftime("%Y-%m").fillna(hoje.strftime("%Y-%m"))
        df_logs["Data/Hora"] = dt_logs_local.dt.strftime("%d/%m/%Y %H:%M").fillna("—")
        df_logs["Responsável"] = df_logs["usuario_nome"].astype(str) + " (" + df_logs["usuario_cargo"].astype(str) + ")"
        cols_log = ["Data/Hora", "Responsável", "acao", "motivo", "produto_nome", "lote", "quantidade", "valor_total", "detalhes"]
        st.dataframe(
            df_logs[cols_log].rename(columns={
                "acao": "Ação",
                "motivo": "Motivo",
                "produto_nome": "Produto",
                "lote": "Lote",
                "quantidade": "Qtd",
                "valor_total": "Valor (R$)",
                "detalhes": "Detalhes",
            }),
            use_container_width=True,
            hide_index=True,
            column_config={"Valor (R$)": st.column_config.NumberColumn(format="R$ %.2f")},
        )

        if PODE_EXCLUIR_AUDITORIA and "id" in df_logs.columns:
            with st.expander("🗑️ Gerenciar / Excluir Registros do Histórico (Exclusivo Admin)"):
                st.warning("⚠️ Atenção: a exclusão remove definitivamente os registros selecionados e recalcula os indicadores financeiros e o relatório mensal.")

                aba_del_sel, aba_del_mes, aba_del_tudo = st.tabs([
                    "🎯 Excluir Registros Específicos",
                    "📅 Excluir por Mês",
                    "🧹 Limpar Todo o Histórico da Loja",
                ])

                with aba_del_sel:
                    mapa_logs_del = {
                        f"#{row_l['id']} • {row_l['Data/Hora']} | {row_l['acao']} | {row_l['produto_nome']} (Qtd: {row_l['quantidade']} | R$ {float_seguro(row_l.get('valor_total'), 0.0):,.2f})": int(row_l["id"])
                        for _, row_l in df_logs.iterrows()
                    }
                    selecionados_del_lbl = st.multiselect(
                        "Selecione os registros que deseja excluir:",
                        list(mapa_logs_del.keys()),
                        key="multi_del_auditoria",
                    )
                    confirma_sel_del = st.checkbox(
                        "Confirmo que desejo excluir permanentemente os registros selecionados.",
                        key="chk_confirma_del_sel",
                    )
                    if st.button(
                        f"🗑️ Excluir {len(selecionados_del_lbl)} Registro(s) Selecionado(s)",
                        type="primary",
                        disabled=not (selecionados_del_lbl and confirma_sel_del),
                        key="btn_exec_del_sel",
                        use_container_width=True,
                    ):
                        ids_alvo = [mapa_logs_del[lbl] for lbl in selecionados_del_lbl]
                        ok_del, msg_del = excluir_registros_auditoria(ids_registros=ids_alvo)
                        if ok_del:
                            st.toast(msg_del, icon="🗑️")
                            st.success(msg_del)
                            st.rerun()
                        else:
                            st.error(msg_del)

                with aba_del_mes:
                    meses_aud_disp = sorted(df_logs["Mes_Ano"].unique().tolist(), reverse=True)
                    mapa_meses_aud = {m: f"{m[5:7]}/{m[0:4]}" for m in meses_aud_disp}
                    mes_del_escolhido = st.selectbox(
                        "Selecione o mês que deseja apagar:",
                        meses_aud_disp,
                        format_func=lambda x: mapa_meses_aud[x],
                        key="sel_mes_del_aud",
                    )
                    df_logs_mes_alvo = df_logs[df_logs["Mes_Ano"] == mes_del_escolhido]
                    qtd_logs_mes = len(df_logs_mes_alvo)
                    label_mes_alvo = mapa_meses_aud[mes_del_escolhido]

                    st.caption(f"Foram encontrados **{qtd_logs_mes}** registro(s) no mês **{label_mes_alvo}**.")
                    confirma_mes_del = st.checkbox(
                        f"Confirmo que desejo apagar todos os {qtd_logs_mes} registro(s) de {label_mes_alvo}.",
                        key="chk_confirma_del_mes",
                    )
                    if st.button(
                        f"📅 Apagar Histórico de {label_mes_alvo}",
                        type="primary",
                        disabled=not (qtd_logs_mes > 0 and confirma_mes_del),
                        key="btn_exec_del_mes",
                        use_container_width=True,
                    ):
                        ids_mes_alvo = df_logs_mes_alvo["id"].astype(int).tolist()
                        ok_del, msg_del = excluir_registros_auditoria(
                            ids_registros=ids_mes_alvo,
                            label_periodo=label_mes_alvo,
                        )
                        if ok_del:
                            st.toast(msg_del, icon="🗑️")
                            st.success(msg_del)
                            st.rerun()
                        else:
                            st.error(msg_del)

                with aba_del_tudo:
                    st.caption(f"Isso removerá todos os **{len(df_logs)}** registro(s) de auditoria da loja **{loja['nome_loja']}**.")
                    confirma_tudo_del = st.checkbox(
                        "Confirmo que desejo apagar TODO o histórico e auditoria desta loja.",
                        key="chk_confirma_del_tudo",
                    )
                    if st.button(
                        "🧹 Apagar Todo o Histórico",
                        type="primary",
                        disabled=not confirma_tudo_del,
                        key="btn_exec_del_tudo",
                        use_container_width=True,
                    ):
                        ok_del, msg_del = excluir_registros_auditoria(limpar_tudo=True)
                        if ok_del:
                            st.toast(msg_del, icon="🗑️")
                            st.success(msg_del)
                            st.rerun()
                        else:
                            st.error(msg_del)
    else:
        st.info("Ainda não há movimentações registradas na auditoria desta loja.")

def _renderizar_aba_equipe():
    st.caption(f"Para acessar esta loja, a equipe deve informar o **Código da Loja (`{codigo_exibicao}`)** e a **senha individual** cadastrada abaixo.")
    with st.form("form_novo_usuario"):
        nome_usr = st.text_input("Nome do Funcionário *", placeholder="Ex: Carlos (Repositor)")
        u2, u3 = st.columns([2, 1.5])
        senha_usr = u2.text_input("Senha de acesso nesta loja *", placeholder="Ex: 1234")
        cargo_usr = u3.selectbox("Perfil de Acesso", ["repositor", "gerente", "admin"])

        if st.form_submit_button("➕ Cadastrar Funcionário", type="primary", use_container_width=True):
            if nome_usr.strip() and senha_usr.strip():
                try:
                    supabase.table("usuarios_loja").insert({
                        "loja_id": LOJA_ID,
                        "nome": nome_usr.strip(),
                        "senha": senha_usr.strip(),
                        "cargo": cargo_usr,
                        "ativo": True,
                    }).execute()
                    registrar_auditoria(
                        acao="EQUIPE",
                        produto_nome=f"Usuário: {nome_usr.strip()}",
                        motivo="Novo acesso criado",
                        detalhes=f"Perfil: {cargo_usr}",
                    )
                    st.success(f"Acesso criado para {nome_usr} ({cargo_usr})!")
                    st.rerun()
                except Exception:
                    st.error("Já existe um funcionário nesta mesma loja usando essa senha. Escolha outra.")
            else:
                st.warning("Preencha nome e senha do funcionário.")

    try:
        equipe = (
            supabase.table("usuarios_loja")
            .select("id, nome, cargo, senha, ativo")
            .eq("loja_id", LOJA_ID)
            .order("id")
            .execute()
            .data
        )
        if equipe:
            st.markdown("**Funcionários cadastrados nesta loja:**")
            for emp in equipe:
                emp_id = emp["id"]
                ativo_atual = bool(emp.get("ativo", True))
                st.write(f"**{emp['nome']}** • `{emp['cargo']}` • Senha: `{emp['senha']}` • {'🟢 Ativo' if ativo_atual else '🔴 Desativado'}")
                c_toggle, c_del = st.columns(2)
                label_toggle = "⏸️ Desativar" if ativo_atual else "▶️ Reativar"
                if c_toggle.button(label_toggle, key=f"toggle_usr_{emp_id}", use_container_width=True):
                    try:
                        novo_status = not ativo_atual
                        supabase.table("usuarios_loja").update({"ativo": novo_status}).eq("id", emp_id).eq("loja_id", LOJA_ID).execute()
                        registrar_auditoria(
                            acao="EQUIPE",
                            produto_nome=f"Usuário: {emp['nome']}",
                            motivo="Acesso reativado" if novo_status else "Acesso desativado",
                            detalhes=f"Perfil: {emp['cargo']}",
                        )
                        st.toast(f"Acesso de {emp['nome']} {'reativado' if novo_status else 'desativado'}!", icon="✅")
                        st.rerun()
                    except Exception as err_t:
                        st.error(f"Erro ao alterar status: {err_t}")

                if c_del.button("🗑️ Excluir", key=f"del_usr_{emp_id}", use_container_width=True):
                    try:
                        supabase.table("usuarios_loja").delete().eq("id", emp_id).eq("loja_id", LOJA_ID).execute()
                        registrar_auditoria(
                            acao="EQUIPE",
                            produto_nome=f"Usuário: {emp['nome']}",
                            motivo="Funcionário removido",
                            detalhes=f"Perfil: {emp['cargo']}",
                        )
                        st.toast(f"{emp['nome']} removido da equipe!", icon="🗑️")
                        st.rerun()
                    except Exception as err_d:
                        st.error(f"Erro ao excluir funcionário: {err_d}")
        else:
            st.info("Nenhum funcionário cadastrado além do acesso principal da loja.")
    except Exception as err_eq:
        st.error(f"Erro ao carregar equipe: {err_eq}")

if nomes_abas:
    opcoes_itens = (
        {
            f"ID {row['ID']} — {row['Produto']} (Lote: {row['Lote']} | Qtd: {row['Qtd']} | Val: {row['Validade']})": row
            for _, row in df.iterrows()
        }
        if not df.empty
        else {}
    )

    abas_rodape = st.tabs(nomes_abas)
    for nome_aba, container_aba in zip(nomes_abas, abas_rodape):
        with container_aba:
            if nome_aba == "📤 Dar Baixa no Estoque":
                _renderizar_aba_baixa(opcoes_itens)
            elif nome_aba == "✏️ Editar Produto Salvo":
                _renderizar_aba_edicao(opcoes_itens)
            elif nome_aba == "📊 Relatório Mensal":
                _renderizar_aba_relatorio()
            elif nome_aba == "📜 Histórico & Auditoria":
                _renderizar_aba_auditoria()
            elif nome_aba == "👥 Equipe & Permissões":
                _renderizar_aba_equipe()