import streamlit as st
import pandas as pd
import requests
import xml.etree.ElementTree as ET
from supabase import create_client
from datetime import datetime, date, timedelta

try:
    from PIL import Image
    from pyzbar.pyzbar import decode as ler_codigo_barras
    CAMERA_DISPONIVEL = True
except Exception:
    CAMERA_DISPONIVEL = False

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

    loja_token = st.query_params.get("s", "")
    if loja_token:
        res_auto = supabase.table("lojas").select("*").eq("senha", loja_token).execute()
        if res_auto.data and res_auto.data[0].get("ativo", True):
            st.session_state["loja_atual"] = res_auto.data[0]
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
                        st.query_params["s"] = loja["senha"]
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

def adicionar_produtos_em_lote(lista_registros):
    """Insere vários produtos de uma só vez no Supabase e atualiza o catálogo EAN."""
    registros_banco = []
    catalogo_upsert = {}

    for reg in lista_registros:
        nome = str(reg.get("Produto") or "").strip()
        if not nome:
            continue

        ean_limpo = str(reg.get("EAN") or "").strip()
        if ean_limpo.upper() in ("", "SEM GTIN", "NONE", "NAN"):
            ean_limpo = ""

        lote = str(reg.get("Lote") or "-").strip() or "-"
        qtd = max(1, int(float(reg.get("Qtd") or 1)))
        custo = max(0.0, float(reg.get("Custo Unit. (R$)") or 0.0))

        val_raw = reg.get("Validade")
        if isinstance(val_raw, datetime):
            val_str = val_raw.strftime("%Y-%m-%d")
        elif isinstance(val_raw, date):
            val_str = val_raw.strftime("%Y-%m-%d")
        else:
            val_str = pd.to_datetime(val_raw, dayfirst=True).strftime("%Y-%m-%d")

        item_db = {
            "loja_id": LOJA_ID,
            "nome": nome,
            "lote": lote,
            "quantidade": qtd,
            "preco_custo": custo,
            "validade": val_str,
        }
        if ean_limpo:
            item_db["ean"] = ean_limpo
            catalogo_upsert[ean_limpo] = nome

        registros_banco.append(item_db)

    if not registros_banco:
        return 0

    try:
        supabase.table("produtos").insert(registros_banco).execute()
    except Exception:
        for item in registros_banco:
            item.pop("ean", None)
        supabase.table("produtos").insert(registros_banco).execute()

    if catalogo_upsert:
        try:
            lista_cat = [{"ean": k, "nome_produto": v} for k, v in catalogo_upsert.items()]
            supabase.table("catalogo_ean").upsert(lista_cat).execute()
        except Exception:
            pass

    return len(registros_banco)

def ler_xml_nfe(arquivo_bytes):
    """Extrai os itens de um arquivo XML de NF-e (padrão SEFAZ Brasil)."""
    root = ET.fromstring(arquivo_bytes)
    itens = []
    validade_padrao = date.today() + timedelta(days=30)

    # Ignora namespaces XML usando local-name via endswith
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
            try:
                qtd = max(1, int(round(float(dados_prod.get("qCom", "1")))))
            except ValueError:
                qtd = 1

            try:
                custo = round(float(dados_prod.get("vUnCom", "0")), 2)
            except ValueError:
                custo = 0.0

            lote = "-"
            validade = validade_padrao
            if rastro is not None:
                dados_rastro = {c.tag.split("}")[-1]: (c.text or "").strip() for c in rastro}
                if dados_rastro.get("nLote"):
                    lote = dados_rastro["nLote"]
                if dados_rastro.get("dVal"):
                    try:
                        validade = datetime.strptime(dados_rastro["dVal"], "%Y-%m-%d").date()
                    except ValueError:
                        pass

            if nome:
                itens.append({
                    "Importar": True,
                    "EAN": ean,
                    "Produto": nome,
                    "Lote": lote,
                    "Qtd": qtd,
                    "Custo Unit. (R$)": custo,
                    "Validade": validade,
                })

    return pd.DataFrame(itens)

def ler_planilha_importacao(arquivo):
    """Lê planilha CSV ou Excel (.xlsx) e padroniza as colunas para importação."""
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
    col_val = achar_col(["validade", "vencimento", "data"])

    if not col_nome:
        return pd.DataFrame()

    validade_padrao = date.today() + timedelta(days=30)
    linhas = []
    for _, row in df_in.iterrows():
        nome = str(row[col_nome]).strip() if pd.notna(row[col_nome]) else ""
        if not nome:
            continue

        ean = str(row[col_ean]).strip() if col_ean and pd.notna(row[col_ean]) else ""
        if ean.endswith(".0"):
            ean = ean[:-2]
        if ean.upper() == "SEM GTIN":
            ean = ""

        lote = str(row[col_lote]).strip() if col_lote and pd.notna(row[col_lote]) else "-"
        try:
            qtd = max(1, int(float(row[col_qtd]))) if col_qtd and pd.notna(row[col_qtd]) else 1
        except Exception:
            qtd = 1

        try:
            custo_str = str(row[col_custo]).replace("R$", "").replace(",", ".").strip()
            custo = round(float(custo_str), 2) if col_custo and pd.notna(row[col_custo]) else 0.0
        except Exception:
            custo = 0.0

        validade = validade_padrao
        if col_val and pd.notna(row[col_val]):
            try:
                validade = pd.to_datetime(row[col_val], dayfirst=True).date()
            except Exception:
                pass

        linhas.append({
            "Importar": True,
            "EAN": ean,
            "Produto": nome,
            "Lote": lote or "-",
            "Qtd": qtd,
            "Custo Unit. (R$)": custo,
            "Validade": validade,
        })

    return pd.DataFrame(linhas)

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
    st.query_params.clear()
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

# --- 7. CADASTRO DE NOVO LOTE (CÂMERA + MANUAL + IMPORTAÇÃO XML/PLANILHA) ---
st.session_state.setdefault("scanner_ativo", False)
st.session_state.setdefault("cad_ean", "")
st.session_state.setdefault("cad_nome", "")
st.session_state.setdefault("cad_custo", 0.0)

with st.expander("➕ Cadastrar Novo Produto / Importar Nota Fiscal (XML)", expanded=st.session_state["scanner_ativo"] or bool(st.session_state["cad_ean"])):
    aba_unit, aba_lote = st.tabs(["📷 Cadastro Unitário / Código de Barras", "📥 Importar Nota Fiscal (XML) ou Planilha"])

    # --- ABA 1: CADASTRO UNITÁRIO + CÂMERA ---
    with aba_unit:
        if CAMERA_DISPONIVEL:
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

    # --- ABA 2: IMPORTAÇÃO EM MASSA (XML NF-e / CSV / EXCEL) ---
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
                    st.warning("Não encontrei itens válidos neste arquivo. Verifique se é um XML de NF-e válido ou uma planilha com coluna 'Produto'.")
                else:
                    st.info(f"**{len(df_importado)} produto(s)** encontrados! Desmarque itens que não têm validade (ex: sacolas) e ajuste a coluna **Validade**:")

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
                            st.success(f"✅ {qtd_salvos} lote(s) importado(s) com sucesso para o estoque!")
                            st.rerun()
            except Exception as erro_xml:
                st.error(f"Erro ao ler o arquivo: {erro_xml}")

# --- 8. TABELA, BUSCA, FILTROS E EXPORTAÇÃO ---
if dados_processados:
    df = pd.DataFrame(dados_processados).sort_values(by="Dias Restantes")

    # Barra de ações superiores (Telegram + Exportar CSV)
    col_acao1, col_acao2 = st.columns([3, 1])
    with col_acao1:
        if st.button("📲 Enviar Alerta Crítico (≤ 30 dias) no Telegram", use_container_width=True):
            ok, msg = enviar_resumo_telegram(produtos_salvos, loja.get("telegram_chat_id"), loja["nome_loja"])
            if ok:
                st.toast(msg, icon="✅")
                st.success(msg)
            else:
                st.warning(msg)

    with col_acao2:
        df_export = df.drop(columns=["Validade_ISO"])
        csv = df_export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
        st.download_button(
            label="📥 Baixar Planilha (Excel/CSV)",
            data=csv,
            file_name=f"estoque_{loja['nome_loja'].lower().replace(' ', '_')}_{hoje}.csv",
            mime="text/csv",
            use_container_width=True
        )

    # Busca rápida e filtro por status
    col_busca, col_filtro = st.columns([3, 2])
    termo_busca = col_busca.text_input("🔍 Buscar por nome do produto ou lote:", placeholder="Ex: Leite, Lote 42...")
    filtro_status = col_filtro.selectbox(
        "Filtrar por situação:",
        ["Todos", "Apenas Críticos (≤ 30 dias)", "🔴 VENCIDO", "🟠 URGENTE (≤ 7d)", "🟡 ATENÇÃO (≤ 30d)", "🟢 OK"]
    )

    df_filtrado = df.copy()
    if termo_busca.strip():
        mask = (
            df_filtrado["Produto"].str.contains(termo_busca, case=False, na=False) |
            df_filtrado["Lote"].str.contains(termo_busca, case=False, na=False)
        )
        df_filtrado = df_filtrado[mask]

    if filtro_status == "Apenas Críticos (≤ 30 dias)":
        df_filtrado = df_filtrado[df_filtrado["Dias Restantes"] <= 30]
    elif filtro_status != "Todos":
        df_filtrado = df_filtrado[df_filtrado["Status"] == filtro_status]

    # Exibição da tabela formatada
    colunas_visiveis = ["Status", "Produto", "Lote", "Qtd", "Custo Unit. (R$)", "Total Lote (R$)", "Validade", "Dias Restantes"]
    st.dataframe(
        df_filtrado[colunas_visiveis],
        use_container_width=True,
        hide_index=True,
        column_config={
            "Custo Unit. (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
            "Total Lote (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
        }
    )

    st.divider()

    # --- 9. EDITAR OU EXCLUIR PRODUTO SALVO ---
    tab_editar, tab_excluir = st.tabs(["✏️ Editar Produto Salvo", "🗑️ Dar Baixa / Excluir Lote"])

    opcoes_itens = {
        f"ID {row['ID']} — {row['Produto']} (Lote: {row['Lote']} | Val: {row['Validade']})": row
        for _, row in df.iterrows()
    }

    with tab_editar:
        item_escolhido_edit = st.selectbox("Selecione o produto que deseja alterar:", list(opcoes_itens.keys()), key="sel_edit")
        dados_item = opcoes_itens[item_escolhido_edit]

        with st.form("form_edicao"):
            e1, e2, e3, e4, e5 = st.columns([3, 2, 1, 1.5, 2])
            novo_nome = e1.text_input("Nome do Produto", value=dados_item["Produto"])
            novo_lote = e2.text_input("Lote", value=dados_item["Lote"])
            nova_qtd = e3.number_input("Quantidade", min_value=1, value=int(dados_item["Qtd"]), step=1)
            novo_custo = e4.number_input("Custo Unit. (R$)", min_value=0.0, value=float(dados_item["Custo Unit. (R$)"]), step=0.50, format="%.2f")
            nova_validade = e5.date_input("Data de Validade", value=dados_item["Validade_ISO"])

            if st.form_submit_button("✅ Salvar Alterações", type="primary"):
                if novo_nome.strip():
                    atualizar_produto(int(dados_item["ID"]), novo_nome, novo_lote, nova_qtd, novo_custo, nova_validade)
                    st.success("Produto atualizado com sucesso!")
                    st.rerun()
                else:
                    st.error("O nome do produto não pode ficar em branco.")

    with tab_excluir:
        col_del1, col_del2 = st.columns([3, 1])
        item_escolhido_del = col_del1.selectbox("Selecione o lote vendido ou descartado:", list(opcoes_itens.keys()), key="sel_del")
        if col_del2.button("🗑️ Remover Definitivamente", use_container_width=True):
            remover_produto(int(opcoes_itens[item_escolhido_del]["ID"]))
            st.warning("Lote removido do estoque!")
            st.rerun()
else:
    st.info("Nenhum produto cadastrado ainda nesta loja. Clique em '➕ Cadastrar Novo Produto / Importar Nota Fiscal (XML)' acima para começar.")
