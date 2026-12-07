import streamlit as st
import pandas as pd
import requests
from PIL import Image
from pyzbar.pyzbar import decode as ler_codigo_barras
from supabase import create_client
from datetime import datetime, date

st.set_page_config(page_title="ValidadePro | Gestão de Estoque", page_icon="📅", layout="wide")

# --- ESTILO VISUAL LIMPO (ESCONDE MENU TÉCNICO DO STREAMLIT) ---
st.markdown("""
    <style>
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header {visibility: hidden;}
    </style>
""", unsafe_allow_html=True)

# --- CONEXÃO COM O SUPABASE ---
@st.cache_resource
def iniciar_conexao():
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"])

supabase = iniciar_conexao()

# --- 1. LOGIN MULTI-LOJAS ---
def verificar_login():
    if "loja_atual" in st.session_state and st.session_state["loja_atual"] is not None:
        return True

    col_esq, col_centro, col_dir = st.columns([1, 2, 1])
    with col_centro:
        st.title("📅 ValidadePro")
        st.subheader("Acesso ao Painel da Loja")
        senha_digitada = st.text_input("Digite a senha exclusiva da sua loja:", type="password")

        if st.button("Entrar no Sistema", use_container_width=True, type="primary"):
            if senha_digitada.strip():
                res = supabase.table("lojas").select("*").eq("senha", senha_digitada.strip()).execute()
                if res.data:
                    loja = res.data[0]
                    if not loja.get("ativo", True):
                        st.error("Acesso suspenso. Entre em contato com o suporte para regularizar sua assinatura.")
                    else:
                        st.session_state["loja_atual"] = loja
                        st.rerun()
                else:
                    st.error("Senha não encontrada. Verifique e tente novamente.")
            else:
                st.warning("Informe a senha de acesso.")
    return False

if not verificar_login():
    st.stop()

loja = st.session_state["loja_atual"]
LOJA_ID = loja["id"]

# --- 2. FUNÇÕES DO BANCO DE DADOS (ISOLADAS POR LOJA) ---
def listar_produtos():
    res = supabase.table("produtos").select("*").eq("loja_id", LOJA_ID).execute()
    return res.data

def buscar_produto_por_ean(ean):
    ean = str(ean).strip()
    if not ean:
        return {"nome": "", "preco_custo": 0.0}

    # 1. Histórico da própria loja
    try:
        res_loja = (
            supabase.table("produtos")
            .select("nome, preco_custo")
            .eq("loja_id", LOJA_ID)
            .eq("ean", ean)
            .limit(1)
            .execute()
        )
        if res_loja.data:
            return {
                "nome": res_loja.data[0].get("nome", ""),
                "preco_custo": float(res_loja.data[0].get("preco_custo") or 0.0),
            }
    except Exception:
        pass

    # 2. Catálogo compartilhado no Supabase
    try:
        res_cat = (
            supabase.table("catalogo_ean")
            .select("nome_produto")
            .eq("ean", ean)
            .limit(1)
            .execute()
        )
        if res_cat.data:
            return {"nome": res_cat.data[0]["nome_produto"], "preco_custo": 0.0}
    except Exception:
        pass

    # 3. API pública Open Food Facts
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
                    supabase.table("catalogo_ean").upsert({
                        "ean": ean,
                        "nome_produto": nome_completo,
                    }).execute()
                    return {"nome": nome_completo, "preco_custo": 0.0}
    except Exception:
        pass

    return {"nome": "", "preco_custo": 0.0}

def adicionar_produto(nome, lote, qtd, preco_custo, validade, ean=""):
    ean_limpo = str(ean).strip() if ean else ""
    dados_insert = {
        "loja_id": LOJA_ID,
        "nome": nome.strip(),
        "lote": lote.strip() if lote else "-",
        "quantidade": int(qtd),
        "preco_custo": float(preco_custo),
        "validade": validade.strftime("%Y-%m-%d")
    }
    if ean_limpo:
        dados_insert["ean"] = ean_limpo

    try:
        supabase.table("produtos").insert(dados_insert).execute()
    except Exception:
        dados_insert.pop("ean", None)
        supabase.table("produtos").insert(dados_insert).execute()

    if ean_limpo:
        try:
            supabase.table("catalogo_ean").upsert({
                "ean": ean_limpo,
                "nome_produto": nome.strip()
            }).execute()
        except Exception:
            pass

def atualizar_produto(prod_id, nome, lote, qtd, preco_custo, validade):
    supabase.table("produtos").update({
        "nome": nome.strip(),
        "lote": lote.strip() if lote else "-",
        "quantidade": int(qtd),
        "preco_custo": float(preco_custo),
        "validade": validade.strftime("%Y-%m-%d")
    }).eq("id", prod_id).eq("loja_id", LOJA_ID).execute()

def remover_produto(prod_id):
    supabase.table("produtos").delete().eq("id", prod_id).eq("loja_id", LOJA_ID).execute()

# --- 3. FUNÇÃO DE ALERTA TELEGRAM (FILTRA <= 30 DIAS) ---
def enviar_resumo_telegram(lista_produtos, chat_id, nome_loja):
    if not chat_id:
        return False, "Esta loja ainda não possui um Chat ID do Telegram configurado."

    hoje = date.today()
    criticos = []
    valor_total_risco = 0.0

    for item in lista_produtos:
        data_val = datetime.strptime(item["validade"], "%Y-%m-%d").date()
        dias = (data_val - hoje).days

        if dias <= 30:
            custo_unit = float(item.get("preco_custo") or 0)
            subtotal = custo_unit * int(item["quantidade"])
            valor_total_risco += subtotal

            if dias < 0:
                tag = f"🔴 VENCIDO há {abs(dias)}d"
            elif dias == 0:
                tag = "🔴 VENCE HOJE"
            elif dias <= 7:
                tag = f"🟠 URGENTE ({dias}d)"
            else:
                tag = f"🟡 ATENÇÃO ({dias}d)"

            valor_txt = f" | Risco: R$ {subtotal:,.2f}" if subtotal > 0 else ""
            criticos.append((
                dias,
                f"{tag} | *{item['nome']}* (Lote: {item['lote']} | Qtd: {item['quantidade']}{valor_txt}) - Val: {data_val.strftime('%d/%m/%Y')}"
            ))

    if not criticos:
        return False, "Nenhum produto vencido ou faltando 30 dias para vencer."

    criticos.sort(key=lambda x: x[0])
    linhas = [texto for _, texto in criticos]

    resumo_financeiro = f"\n💰 *Capital em risco (≤ 30d): R$ {valor_total_risco:,.2f}*" if valor_total_risco > 0 else ""
    mensagem = (
        f"🚨 *ALERTA DE VALIDADE — {nome_loja.upper()}*\n"
        f"📅 Data: {hoje.strftime('%d/%m/%Y')}{resumo_financeiro}\n\n"
        + "\n".join(linhas)
    )

    token = st.secrets["TELEGRAM_TOKEN"]
    resposta = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": mensagem, "parse_mode": "Markdown"}
    )

    if resposta.status_code == 200:
        return True, f"Resumo com {len(criticos)} item(ns) enviado para o Telegram!"
    return False, f"Erro no Telegram: {resposta.text}"

# --- 4. CABEÇALHO DA LOJA ---
col_tit, col_sair = st.columns([5, 1])
col_tit.title(f"📅 {loja['nome_loja']}")
col_tit.caption("Controle Inteligente de Validade e Prevenção de Perdas")

if col_sair.button("Sair 🔒", use_container_width=True):
    st.session_state["loja_atual"] = None
    st.rerun()

# --- 5. PROCESSAMENTO DOS DADOS ---
produtos_salvos = listar_produtos()
hoje = date.today()
dados_processados = []

qtd_vencidos = 0
qtd_urgentes = 0
qtd_atencao = 0
risco_financeiro_30d = 0.0

for item in produtos_salvos:
    data_val = datetime.strptime(item["validade"], "%Y-%m-%d").date()
    dias_restantes = (data_val - hoje).days
    custo_unit = float(item.get("preco_custo") or 0)
    valor_lote = custo_unit * int(item["quantidade"])

    if dias_restantes < 0:
        status = "🔴 VENCIDO"
        qtd_vencidos += 1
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

    dados_processados.append({
        "ID": item["id"],
        "Status": status,
        "Produto": item["nome"],
        "Lote": item["lote"],
        "Qtd": int(item["quantidade"]),
        "Custo Unit. (R$)": custo_unit,
        "Total Lote (R$)": valor_lote,
        "Validade": data_val.strftime("%d/%m/%Y"),
        "Validade_ISO": data_val,
        "Dias Restantes": dias_restantes
    })

# --- 6. PAINEL DE INDICADORES (KPIs) NO TOPO ---
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("📦 Total de Lotes", len(dados_processados))
k2.metric("🔴 Vencidos", qtd_vencidos)
k3.metric("🟠 Urgentes (≤ 7d)", qtd_urgentes)
k4.metric("🟡 Atenção (≤ 30d)", qtd_atencao)
k5.metric("💰 Risco (≤ 30d)", f"R$ {risco_financeiro_30d:,.2f}")

st.divider()

# --- 7. CADASTRO DE NOVO LOTE (COM CÂMERA NATIVA DO STREAMLIT) ---
st.session_state.setdefault("scanner_ativo", False)
st.session_state.setdefault("cad_ean", "")
st.session_state.setdefault("cad_nome", "")
st.session_state.setdefault("cad_custo", 0.0)

with st.expander("➕ Cadastrar Novo Produto / Lote", expanded=st.session_state["scanner_ativo"] or bool(st.session_state["cad_ean"])):
    label_cam = "Fechar Câmera" if st.session_state["scanner_ativo"] else "📷 Ler Código de Barras pela Câmera"
    if st.button(label_cam, use_container_width=True):
        st.session_state["scanner_ativo"] = not st.session_state["scanner_ativo"]
        st.rerun()

    if st.session_state["scanner_ativo"]:
        foto_codigo = st.camera_input("Aponte para o código de barras e tire a foto")
        if foto_codigo is not None:
            imagem = Image.open(foto_codigo)
            codigos = ler_codigo_barras(imagem)
            if codigos:
                ean_lido = codigos[0].data.decode("utf-8").strip()
                st.session_state["cad_ean"] = ean_lido
                st.session_state["scanner_ativo"] = False

                with st.spinner(f"Buscando produto {ean_lido}..."):
                    info = buscar_produto_por_ean(ean_lido)
                    if info["nome"]:
                        st.session_state["cad_nome"] = info["nome"]
                        if info["preco_custo"] > 0:
                            st.session_state["cad_custo"] = info["preco_custo"]
                        st.toast(f"Produto encontrado: {info['nome']}", icon="✅")
                    else:
                        st.session_state["cad_nome"] = ""
                        st.toast("Código lido! Digite o nome uma vez para salvar no catálogo.", icon="ℹ️")
                st.rerun()
            else:
                st.warning("Não consegui ler o código de barras. Tente aproximar mais e focar bem nas barras.")

    with st.form("form_cadastro", clear_on_submit=False):
        c0, c1, c2, c3, c4, c5 = st.columns([2, 3, 1.5, 1, 1.5, 2])
        ean = c0.text_input("Código EAN (opcional)", key="cad_ean")
        nome = c1.text_input("Nome do Produto *", key="cad_nome")
        lote = c2.text_input("Lote (opcional)")
        qtd = c3.number_input("Qtd *", min_value=1, value=1, step=1)
        preco_custo = c4.number_input("Custo Unit. (R$)", min_value=0.0, step=0.50, format="%.2f", key="cad_custo")
        validade = c5.date_input("Validade *", value=date.today())

        if st.form_submit_button("💾 Salvar Produto", type="primary"):
            if nome.strip():
                adicionar_produto(nome, lote, qtd, preco_custo, validade, ean)
                st.session_state["cad_ean"] = ""
                st.session_state["cad_nome"] = ""
                st.session_state["cad_custo"] = 0.0
                st.success(f"'{nome}' cadastrado com sucesso!")
                st.rerun()
            else:
                st.error("Preencha o nome do produto.")

# --- 8. TABELA, BUSCA, FILTROS E EXPORTAÇÃO ---
if dados_processados:
    df = pd.DataFrame(dados_processados).sort_values(by="Dias Restantes")

    col_acao1, col_acao2 = st.columns([3, 1])
    with col_acao1:
        if st.button("📲 Enviar Alerta Crítico (≤ 30 dias) no Telegram", use_container_width=True):
            ok, msg = enviar_resumo_telegram(produtos_salvos, loja.get("telegram_chat_id"), loja["nome_loja"])
            if ok:
                st
