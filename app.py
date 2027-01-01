import os
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import requests
import xml.etree.ElementTree as ET
import hashlib
import hmac
import tempfile
import barcode
import time
import altair as alt
from barcode.writer import ImageWriter
from fpdf import FPDF
from supabase import create_client
from datetime import datetime, date, timedelta

def fmt_brl(valor) -> str:
    """Formata número no padrão brasileiro: R$ 1.173,00"""
    try:
        v = float(valor or 0.0)
    except Exception:
        v = 0.0
    texto = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"

def fmt_itens(qtd) -> str:
    """Retorna '1 item' no singular ou 'X itens' no plural."""
    n = int(qtd or 0)
    return "1 item" if n == 1 else f"{n} itens"

MAPA_ACOES_AUDITORIA = {
    "CONFERENCIA_PVPS": "Conferência PVPS",
    "AVARIA_REGISTRADA": "Avaria registrada",
    "LOGIN_SUCESSO": "Login realizado",
    "CADASTRO": "Cadastro",
    "IMPORTACAO_LOTE": "Importação em lote",
    "BAIXA": "Baixa",
    "EDICAO": "Edição",
    "EQUIPE": "Equipe",
}

def traduzir_acao(acao: str) -> str:
    chave = str(acao or "").strip().upper()
    return MAPA_ACOES_AUDITORIA.get(chave, str(acao or "—").replace("_", " ").capitalize())

from datetime import timezone

MAX_TENTATIVAS_LOGIN = 5
BLOQUEIO_LOGIN_SEG = 300  # 5 minutos

def _chave_tentativa(modo: str, codigo_loja: str) -> str:
    return f"{modo}:{str(codigo_loja or '').strip().lower()}"

def login_esta_bloqueado(modo: str, codigo_loja: str):
    """Consulta o Supabase e retorna (bloqueado: bool, segundos_restantes: int)."""
    chave = _chave_tentativa(modo, codigo_loja)
    try:
        res = supabase.table("login_tentativas").select("falhas, bloqueado_ate").eq("chave", chave).execute()
        if not res.data:
            return False, 0
        row = res.data[0]
        ate_str = row.get("bloqueado_ate")
        if not ate_str:
            return False, 0
        ate_dt = datetime.fromisoformat(ate_str.replace("Z", "+00:00"))
        agora = datetime.now(timezone.utc)
        if agora < ate_dt:
            return True, int((ate_dt - agora).total_seconds())
        # Bloqueio já expirou: limpa o registro
        supabase.table("login_tentativas").delete().eq("chave", chave).execute()
        return False, 0
    except Exception:
        return False, 0

def registrar_falha_login(modo: str, codigo_loja: str) -> int:
    """Incrementa falhas no Supabase. Retorna quantas tentativas restam."""
    chave = _chave_tentativa(modo, codigo_loja)
    try:
        res = supabase.table("login_tentativas").select("falhas").eq("chave", chave).execute()
        falhas_atuais = int(res.data[0]["falhas"]) if res.data else 0
        novas_falhas = falhas_atuais + 1
        bloqueado_ate = None
        if novas_falhas >= MAX_TENTATIVAS_LOGIN:
            bloqueado_ate = (datetime.now(timezone.utc) + timedelta(seconds=BLOQUEIO_LOGIN_SEG)).isoformat()
        supabase.table("login_tentativas").upsert({
            "chave": chave,
            "falhas": novas_falhas,
            "bloqueado_ate": bloqueado_ate,
            "atualizado_em": datetime.now(timezone.utc).isoformat(),
        }).execute()
        return max(0, MAX_TENTATIVAS_LOGIN - novas_falhas)
    except Exception:
        return MAX_TENTATIVAS_LOGIN

def limpar_falhas_login(modo: str, codigo_loja: str):
    """Zera o contador no Supabase após login bem-sucedido."""
    chave = _chave_tentativa(modo, codigo_loja)
    try:
        supabase.table("login_tentativas").delete().eq("chave", chave).execute()
    except Exception:
        pass

def obter_segredo(chave: str, padrao: str = "") -> str:
    valor = os.getenv(chave)
    if valor:
        return valor
    try:
        return st.secrets.get(chave, padrao)
    except Exception:
        return padrao

def obter_app_secret() -> str:
    salt = obter_segredo("APP_SESSION_SECRET", "").strip()
    if not salt:
        raise RuntimeError(
            "APP_SESSION_SECRET não configurado. Defina essa variável no Railway ou no secrets.toml."
        )
    return salt

def gerar_hash_senha(senha: str) -> str:
    salt = obter_app_secret()
    return hmac.new(salt.encode("utf-8"), senha.encode("utf-8"), hashlib.sha256).hexdigest()

def gerar_token_sessao(modo: str, loja_id: str, usuario_id: str) -> str:
    salt = obter_app_secret()
    msg = f"{modo}|{loja_id}|{usuario_id}".encode("utf-8")
    return hmac.new(salt.encode("utf-8"), msg, hashlib.sha256).hexdigest()[:24]

st.set_page_config(page_title="ValidadePro | Gestão de Estoque", page_icon="📅", layout="wide")

st.markdown(
    """
<style>
/* Ajustes gerais para celular (telas até 768px) */
@media (max-width: 768px) {
    .block-container {
        padding-top: 1.2rem !important;
        padding-bottom: 2rem !important;
        padding-left: 0.9rem !important;
        padding-right: 0.9rem !important;
    }

    /* Títulos um pouco mais compactos */
    h1 {
        font-size: 1.55rem !important;
        line-height: 1.25 !important;
    }
    h2 {
        font-size: 1.25rem !important;
    }
    h3 {
        font-size: 1.05rem !important;
    }

    /* Botões confortáveis para toque */
    div.stButton > button,
    div.stFormSubmitButton > button,
    div.stDownloadButton > button {
        width: 100% !important;
        min-height: 44px !important;
        font-size: 0.95rem !important;
    }

    /* Inputs mais fáceis de digitar (evita zoom automático no iPhone) */
    input, textarea, select {
        font-size: 16px !important;
    }

    /* Tabelas/DataFrames com rolagem lateral suave */
    div[data-testid="stDataFrame"],
    div[data-testid="stTable"] {
        overflow-x: auto !important;
        max-width: 100% !important;
    }

    /* KPIs/Metrics mais equilibrados */
    div[data-testid="stMetric"] {
        padding: 0.65rem 0.75rem !important;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.35rem !important;
    }
}
</style>
""",
    unsafe_allow_html=True,
)

# Bloqueia tradução automática do navegador (evita NotFoundError: removeChild no React/Streamlit)
components.html(
    """
    <script>
        (function() {
            const doc = window.parent.document;
            doc.documentElement.setAttribute("lang", "pt-BR");
            doc.documentElement.setAttribute("translate", "no");
            doc.documentElement.classList.add("notranslate");
            if (!doc.querySelector('meta[name="google"][content="notranslate"]')) {
                const meta = doc.createElement("meta");
                meta.name = "google";
                meta.content = "notranslate";
                doc.head.appendChild(meta);
            }
        })();
    </script>
    """,
    height=0,
    width=0,
)

# --- ESTILO VISUAL LIMPO + RESPONSIVO PARA CELULAR ---
st.markdown("""
    <style>
        /* Esconde menu técnico do Streamlit */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        header {visibility: hidden;}

        /* --- VISUAL GERAL (PC E CELULAR) --- */
        div[data-testid="stMetric"] {
            background-color: #181B29;
            border: 1px solid #2A2F45;
            border-radius: 12px;
            padding: 12px 14px;
        }

        div.stButton > button {
            border-radius: 12px;
            font-weight: 600;
        }

        div.stButton > button[kind="primary"] {
            background-color: #7C3AED;
            border: none;
            color: #FFFFFF;
        }

        /* --- VISUAL EXCLUSIVO PARA CELULAR (<= 768px) --- */
        @media (max-width: 768px) {
            .block-container {
                padding-top: 0.9rem !important;
                padding-left: 0.65rem !important;
                padding-right: 0.65rem !important;
                padding-bottom: 2.5rem !important;
            }

            div.stButton > button {
                width: 100% !important;
                min-height: 48px !important;
                font-size: 0.95rem !important;
                border-radius: 14px !important;
            }

            div[data-testid="stMetric"] {
                padding: 10px 12px !important;
                margin-bottom: 6px !important;
            }

            div[data-testid="stMetricValue"] {
                font-size: 1.35rem !important;
            }

            div[data-testid="stMetricLabel"] {
                font-size: 0.78rem !important;
            }

            input, select, textarea {
                font-size: 16px !important;
            }

            button[data-baseweb="tab"] {
                padding-left: 8px !important;
                padding-right: 8px !important;
                font-size: 0.85rem !important;
            }
        }

        /* --- CLASSES DO SEMÁFORO DE VALIDADE --- */
        .vp-card {
            background: #181B29;
            border: 1px solid #2A2F45;
            border-radius: 14px;
            padding: 12px 14px;
            margin-bottom: 10px;
        }
        .vp-badge-vencido {
            background: rgba(239, 68, 68, 0.16);
            color: #F87171;
            border: 1px solid #EF4444;
            border-radius: 8px;
            padding: 2px 8px;
            font-size: 0.75rem;
            font-weight: 700;
        }
        .vp-badge-alerta {
            background: rgba(245, 158, 11, 0.16);
            color: #FBBF24;
            border: 1px solid #F59E0B;
            border-radius: 8px;
            padding: 2px 8px;
            font-size: 0.75rem;
            font-weight: 700;
        }
        .vp-badge-ok {
            background: rgba(34, 197, 94, 0.16);
            color: #4ADE80;
            border: 1px solid #22C55E;
            border-radius: 8px;
            padding: 2px 8px;
            font-size: 0.75rem;
            font-weight: 700;
        }
        /* Abas horizontais com destaque roxo em vez de vermelho */
button[data-baseweb="tab"] {
    color: #9CA3AF !important;
    font-weight: 600 !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    color: #F9FAFB !important;
}
div[data-baseweb="tab-highlight"] {
    background-color: #7C3AED !important;
    height: 3px !important;
}
div[data-baseweb="tab-border"] {
    background-color: #2A2F45 !important;
}
/* Cabeçalho / Hero compacto */
.vp-header {
    background: linear-gradient(135deg, rgba(124, 58, 237, 0.18) 0%, rgba(17, 24, 39, 0.92) 55%, rgba(15, 23, 42, 0.98) 100%);
    border: 1px solid rgba(124, 58, 237, 0.35);
    border-left: 4px solid #7C3AED;
    border-radius: 14px;
    padding: 16px 20px;
    margin-bottom: 16px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
}
.vp-header-title {
    color: #F9FAFB;
    font-size: 1.45rem;
    font-weight: 800;
    letter-spacing: -0.02em;
    margin: 0;
    line-height: 1.2;
}
.vp-header-title span {
    color: #A78BFA;
}
.vp-header-sub {
    color: #9CA3AF;
    font-size: 0.85rem;
    margin: 4px 0 0 0;
}
.vp-header-badge {
    background: rgba(124, 58, 237, 0.18);
    border: 1px solid rgba(167, 139, 250, 0.4);
    color: #DDD6FE;
    font-size: 0.78rem;
    font-weight: 600;
    padding: 6px 12px;
    border-radius: 999px;
}
/* Botões modernos no padrão roxo */
.stButton > button {
    background-color: #1E2235 !important;
    color: #F3F4F6 !important;
    border: 1px solid #374151 !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    transition: all 0.2s ease !important;
}
.stButton > button:hover {
    border-color: #7C3AED !important;
    color: #FFFFFF !important;
    background-color: rgba(124, 58, 237, 0.22) !important;
}
/* Botão primário (destaque principal) */
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #7C3AED 0%, #6D28D9 100%) !important;
    border: 1px solid #8B5CF6 !important;
    color: #FFFFFF !important;
}
.stButton > button[kind="primary"]:hover {
    background: linear-gradient(135deg, #8B5CF6 0%, #7C3AED 100%) !important;
    box-shadow: 0 4px 12px rgba(124, 58, 237, 0.35) !important;
}

/* Caixas de busca e filtros (inputs e selectbox) */
.stTextInput input,
div[data-baseweb="select"] > div {
    background-color: #181B29 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 10px !important;
    color: #F3F4F6 !important;
}
.stTextInput input:focus,
div[data-baseweb="select"] > div:focus-within {
    border-color: #7C3AED !important;
    box-shadow: 0 0 0 1px #7C3AED !important;
}

/* Expanders (Consultor, Modo Ultrarrápido, Cadastrar Produto) */
div[data-testid="stExpander"] {
    background-color: #181B29 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 12px !important;
}
div[data-testid="stExpander"]:hover {
    border-color: rgba(124, 58, 237, 0.45) !important;
}
/* Barra lateral (Sidebar) no padrão escuro/roxo */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #11131F 0%, #0D0F18 100%) !important;
    border-right: 1px solid #2A2F45 !important;
}
section[data-testid="stSidebar"] .stMarkdown p,
section[data-testid="stSidebar"] label {
    color: #D1D5DB !important;
}

/* Barra de rolagem (Scrollbar) fina e discreta */
::-webkit-scrollbar {
    width: 6px;
    height: 6px;
}
::-webkit-scrollbar-track {
    background: #0D0F18;
}
::-webkit-scrollbar-thumb {
    background: #2A2F45;
    border-radius: 999px;
}
::-webkit-scrollbar-thumb:hover {
    background: #7C3AED;
}

/* Badges de alertas/avisos (st.info, st.warning, st.success, st.error) mais modernos */
div[data-testid="stAlert"] {
    border-radius: 12px !important;
    border-width: 1px !important;
    border-left-width: 4px !important;
}
/* Switch / Toggle (ex: Ver em modo tabela) no tom roxo */
div[data-baseweb="checkbox"] input:checked + div {
    background-color: #7C3AED !important;
    border-color: #7C3AED !important;
}

/* Tabelas / Planilhas com borda arredondada e visual integrado */
div[data-testid="stDataFrame"] {
    border: 1px solid #2A2F45 !important;
    border-radius: 12px !important;
    overflow: hidden !important;
}

/* Divisórias (st.divider) mais sutis */
hr {
    border-color: #2A2F45 !important;
    margin: 14px 0 !important;
}

/* Ajuste fino de espaço no celular: aproveita melhor a tela */
@media (max-width: 768px) {
    .block-container {
        padding-top: 1rem !important;
        padding-left: 0.75rem !important;
        padding-right: 0.75rem !important;
        padding-bottom: 2rem !important;
    }
    .vp-header {
        padding: 12px 14px !important;
        border-radius: 12px !important;
    }
    .vp-header-title {
        font-size: 1.25rem !important;
    }
}
/* Esconde a faixa vazia do topo e o botão Deploy do Streamlit */
[data-testid="stHeader"] {
    background: transparent !important;
    height: 0px !important;
}
[data-testid="stToolbar"] {
    display: none !important;
}

/* Efeito sutil ao passar o mouse nos cards de KPI */
.vp-kpi-card {
    transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease !important;
}
.vp-kpi-card:hover {
    transform: translateY(-2px);
    border-color: rgba(124, 58, 237, 0.55) !important;
    box-shadow: 0 6px 18px rgba(0, 0, 0, 0.28);
}

/* Modais / Diálogos (se usar st.dialog) no tema escuro */
div[data-testid="stDialog"] > div > div {
    background-color: #141724 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 16px !important;
}
/* Campos de número, data e texto longo no padrão escuro/roxo */
.stNumberInput input,
.stDateInput input,
.stTextArea textarea {
    background-color: #181B29 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 10px !important;
    color: #F3F4F6 !important;
}
.stNumberInput input:focus,
.stDateInput input:focus,
.stTextArea textarea:focus {
    border-color: #7C3AED !important;
    box-shadow: 0 0 0 1px #7C3AED !important;
}

/* Efeito sutil ao passar o mouse nos cards de produto */
.vp-card {
    transition: transform 0.16s ease, border-color 0.16s ease, box-shadow 0.16s ease !important;
}
.vp-card:hover {
    transform: translateY(-1px);
    border-color: rgba(124, 58, 237, 0.45) !important;
    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.25);
}

/* Barra de progresso e spinner em roxo */
div[data-testid="stProgress"] > div > div > div > div {
    background: linear-gradient(90deg, #7C3AED 0%, #A78BFA 100%) !important;
}
div[data-testid="stSpinner"] > div > i {
    border-top-color: #7C3AED !important;
}
/* Menus dropdown abertos (lista do selectbox / multiselect) */
ul[data-baseweb="menu"],
div[data-baseweb="popover"] > div {
    background-color: #181B29 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 10px !important;
    color: #F3F4F6 !important;
}
li[role="option"] {
    color: #D1D5DB !important;
}
li[role="option"]:hover,
li[role="option"][aria-selected="true"] {
    background-color: rgba(124, 58, 237, 0.25) !important;
    color: #FFFFFF !important;
}

/* Tags selecionadas no multiselect (pílulas roxas) */
span[data-baseweb="tag"] {
    background-color: rgba(124, 58, 237, 0.22) !important;
    border: 1px solid rgba(167, 139, 250, 0.45) !important;
    color: #DDD6FE !important;
    border-radius: 8px !important;
}

/* Radio buttons e Checkboxes em roxo */
div[data-baseweb="radio"] div[aria-checked="true"] > div:first-child {
    border-color: #7C3AED !important;
}
div[data-baseweb="radio"] div[aria-checked="true"] > div:first-child > div {
    background-color: #7C3AED !important;
}
/* Área de upload de arquivos (st.file_uploader) no padrão escuro/roxo */
div[data-testid="stFileUploader"] section {
    background-color: #181B29 !important;
    border: 1px dashed #374151 !important;
    border-radius: 12px !important;
    transition: border-color 0.2s ease, background-color 0.2s ease !important;
}
div[data-testid="stFileUploader"] section:hover {
    border-color: #7C3AED !important;
    background-color: rgba(124, 58, 237, 0.08) !important;
}

/* Botões de download (exportar relatório / Excel) */
div[data-testid="stDownloadButton"] > button {
    background-color: #1E2235 !important;
    color: #DDD6FE !important;
    border: 1px solid rgba(124, 58, 237, 0.45) !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    transition: all 0.2s ease !important;
}
div[data-testid="stDownloadButton"] > button:hover {
    background: linear-gradient(135deg, #7C3AED 0%, #6D28D9 100%) !important;
    color: #FFFFFF !important;
    border-color: #8B5CF6 !important;
}

/* Notificações rápidas flutuantes (st.toast) */
div[data-testid="stToast"] {
    background-color: #181B29 !important;
    border: 1px solid rgba(124, 58, 237, 0.5) !important;
    border-left: 4px solid #7C3AED !important;
    border-radius: 12px !important;
    color: #F3F4F6 !important;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35) !important;
}
/* Métricas nativas (st.metric) caso use em alguma aba ou no Super-Admin */
div[data-testid="stMetric"] {
    background-color: #181B29 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 14px !important;
    padding: 12px 16px !important;
    transition: border-color 0.18s ease, transform 0.18s ease !important;
}
div[data-testid="stMetric"]:hover {
    border-color: rgba(124, 58, 237, 0.5) !important;
    transform: translateY(-2px);
}
div[data-testid="stMetricLabel"] {
    color: #9CA3AF !important;
    font-size: 0.82rem !important;
}
div[data-testid="stMetricValue"] {
    color: #F3F4F6 !important;
    font-weight: 700 !important;
}

/* Subtítulos (st.subheader) e captions mais legíveis no tema escuro */
.stMarkdown h2, .stMarkdown h3 {
    color: #F9FAFB !important;
    letter-spacing: -0.01em !important;
}
div[data-testid="stCaptionContainer"] {
    color: #9CA3AF !important;
}

/* Links e cor de seleção de texto em roxo */
a {
    color: #A78BFA !important;
    text-decoration: none !important;
}
a:hover {
    color: #C4B5FD !important;
    text-decoration: underline !important;
}
::selection {
    background-color: rgba(124, 58, 237, 0.45) !important;
    color: #FFFFFF !important;
}
/* Formulários (st.form) e containers com borda no padrão escuro */
div[data-testid="stForm"],
div[data-testid="stVerticalBlockBorderWrapper"] {
    background-color: #141724 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 14px !important;
    padding: 14px !important;
}

/* Rótulos (labels) dos campos mais nítidos e organizados */
label[data-testid="stWidgetLabel"] p {
    color: #D1D5DB !important;
    font-size: 0.85rem !important;
    font-weight: 600 !important;
}

/* Botão de abrir/fechar a barra lateral (setinha no topo esquerdo) */
button[data-testid="collapsedControl"],
button[data-testid="stSidebarCollapseButton"] {
    background-color: #181B29 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 10px !important;
    color: #DDD6FE !important;
}
button[data-testid="collapsedControl"]:hover,
button[data-testid="stSidebarCollapseButton"]:hover {
    border-color: #7C3AED !important;
    background-color: rgba(124, 58, 237, 0.22) !important;
}
/* Card da Ronda PVPS com borda lateral por urgência */
.vp-ronda-card {
    background: #181B29;
    border: 1px solid #2A2F45;
    border-left: 4px solid #7C3AED;
    border-radius: 12px;
    padding: 12px 14px;
    margin-bottom: 8px;
}
.vp-ronda-card.vencido {
    border-left-color: #EF4444;
    background: rgba(239, 68, 68, 0.06);
}
.vp-ronda-card.avariado {
    border-left-color: #A855F7;
    background: rgba(168, 85, 247, 0.07);
}
.vp-ronda-card.urgente {
    border-left-color: #F97316;
    background: rgba(249, 115, 22, 0.06);
}
.vp-ronda-card.alerta {
    border-left-color: #EAB308;
    background: rgba(234, 179, 8, 0.05);
}
.vp-ronda-titulo {
    color: #F9FAFB;
    font-size: 0.95rem;
    font-weight: 700;
    margin-bottom: 4px;
}
.vp-ronda-tarefa {
    color: #D1D5DB;
    font-size: 0.84rem;
    line-height: 1.35;
}
.vp-ronda-meta {
    color: #9CA3AF;
    font-size: 0.78rem;
    margin-top: 6px;
}

/* Destaque para o painel/bloco de Baixa */
.vp-baixa-header {
    background: linear-gradient(135deg, rgba(124, 58, 237, 0.16) 0%, rgba(24, 27, 41, 0.95) 100%);
    border: 1px solid rgba(124, 58, 237, 0.35);
    border-radius: 12px;
    padding: 12px 16px;
    margin-bottom: 12px;
}
.vp-baixa-header h4 {
    color: #F9FAFB;
    margin: 0;
    font-size: 1rem;
    font-weight: 700;
}
.vp-baixa-header p {
    color: #9CA3AF;
    margin: 4px 0 0 0;
    font-size: 0.82rem;
}
/* 1. Botões de formulário (Salvar Produto / Confirmar Baixa) em roxo */
div[data-testid="stFormSubmitButton"] > button {
    background: linear-gradient(135deg, #7C3AED 0%, #6D28D9 100%) !important;
    border: 1px solid #8B5CF6 !important;
    color: #FFFFFF !important;
    border-radius: 10px !important;
    font-weight: 600 !important;
    transition: all 0.2s ease !important;
}
div[data-testid="stFormSubmitButton"] > button:hover {
    background: linear-gradient(135deg, #8B5CF6 0%, #7C3AED 100%) !important;
    box-shadow: 0 4px 12px rgba(124, 58, 237, 0.35) !important;
}

/* 2. Abas (Todos, Cadastro, Ronda PVPS, Dar Baixa) em roxo — remove o vermelho */
button[data-baseweb="tab"] {
    color: #9CA3AF !important;
    font-weight: 600 !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    color: #C4B5FD !important;
}
div[data-baseweb="tab-highlight"] {
    background-color: #7C3AED !important;
    height: 3px !important;
    border-radius: 999px !important;
}
div[data-baseweb="tab-border"] {
    background-color: #2A2F45 !important;
}

/* 3. Unifica fundo de Selectbox, Date Input e Number Input (+ / -) */
div[data-baseweb="select"] > div,
div[data-testid="stDateInput"] > div > div,
div[data-testid="stNumberInput"] > div {
    background-color: #181B29 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 10px !important;
    color: #F3F4F6 !important;
}
div[data-testid="stNumberInput"] button {
    background-color: #1E2235 !important;
    color: #DDD6FE !important;
    border-left: 1px solid #2A2F45 !important;
}
div[data-testid="stNumberInput"] button:hover {
    background-color: rgba(124, 58, 237, 0.25) !important;
    color: #FFFFFF !important;
}

/* 4. Caixa da câmera (st.camera_input) integrada ao tema escuro/roxo */
div[data-testid="stCameraInput"] > div {
    background-color: #181B29 !important;
    border: 1px solid #2A2F45 !important;
    border-radius: 12px !important;
    overflow: hidden !important;
}
div[data-testid="stCameraInput"] button {
    background-color: #1E2235 !important;
    color: #DDD6FE !important;
    border-top: 1px solid #2A2F45 !important;
    font-weight: 600 !important;
}
div[data-testid="stCameraInput"] button:hover {
    background-color: rgba(124, 58, 237, 0.28) !important;
    color: #FFFFFF !important;
}
/* Tradução visual da área de upload (st.file_uploader) para Português */
div[data-testid="stFileUploaderDropzoneInstructions"] div span {
    display: none;
}
div[data-testid="stFileUploaderDropzoneInstructions"] div::before {
    content: "Arraste e solte o arquivo aqui";
    display: block;
    color: #E5E7EB;
    font-size: 0.9rem;
    font-weight: 600;
}
div[data-testid="stFileUploaderDropzoneInstructions"] div small {
    display: none;
}
div[data-testid="stFileUploaderDropzoneInstructions"] div::after {
    content: "Formatos aceitos: XML, CSV ou XLSX";
    display: block;
    color: #9CA3AF;
    font-size: 0.78rem;
    margin-top: 2px;
}
div[data-testid="stFileUploader"] button {
    font-size: 0 !important;
}
div[data-testid="stFileUploader"] button::after {
    content: "Selecionar arquivo";
    font-size: 0.85rem !important;
    font-weight: 600;
}
    </style>
""", unsafe_allow_html=True)

# --- CONEXÃO COM O SUPABASE ---
@st.cache_resource
def iniciar_conexao():
    return create_client(
        obter_segredo("SUPABASE_URL"),
        obter_segredo("SUPABASE_KEY"),
    )

supabase = iniciar_conexao()

def obter_senha_super_admin():
    senha = obter_segredo("SUPER_ADMIN_SENHA")
    if senha:
        return str(senha).strip()
    return obter_segredo("ADMIN_MASTER_PASSWORD", "")

SETORES_PADRAO = [
    "🥬 Hortifrúti (FLV)",
    "🥖 Padaria",
    "🥩 Açougue & Peixaria",
    "🥓 Frios & Embutidos",
    "🥛 Laticínios",
    "❄️ Congelados",
    "☕ Café, Chás & Complementos",
    "🥣 Leite em Pó & Matinais",
    "🧃 Longa Vida (UHT)",
    "🍝 Massas & Molhos",
    "🛒 Mercearia",
    "🥤 Bebidas",
    "🧼 Higiene Pessoal",
    "🧹 Limpeza",
    "🐾 Pet Shop",
    "👶 Bebês / Infantil",
    "🏠 Utilidades / Bazar",
    "🚗 Automotivo",
    "📦 Geral",
    "Outro (digitar corredor...)",
]

REGRAS_SETOR = [
    # 1. Café, Chás, Adoçantes e Misturas Prontas
    ("☕ Café, Chás & Complementos", [
        "cafe", "café", "cappuccino", "capuccino", "descafeinado", "soluvel", "solúvel",
        "adocante", "adoçante", "stevia", "zero cal", "cha ", "chá ", "camomila", "erva doce",
        "erva-doce", "infusao", "infusão", "matte", "mate leao", "mate leão", "mistura pronta",
        "creme p/ cafe", "creme para cafe", "coffee mate"
    ]),

    # 2. Leite em Pó, Chocolates em Pó, Cereais e Farinhas Infantis
    ("🥣 Leite em Pó & Matinais", [
        "leite em po", "leite em pó", "leite po", "leite pó", "composto lact", "composto láct",
        "ninho", "itambe", "itambé", "molico", "chocolate em po", "chocolate em pó",
        "achocolatado em po", "achocolatado em pó", "toddy", "nescau", "ovomaltine",
        "mucilon", "farinha lactea", "farinha láctea", "cremogema", "neston", "aveia",
        "granola", "cereal matinal", "sucrilhos", "corn flakes"
    ]),

    # 3. Longa Vida (leite líquido UHT, achocolatado de caixinha, creme de leite, leite condensado)
    ("🧃 Longa Vida (UHT)", [
        "uht", "longa vida", "caixinha", "nescau pront", "toddynho", "chocomilk",
        "bebida lactea", "bebida láctea", "leite condens", "creme de leite", "leite de coco",
        "leite integral", "leite desnatado", "leite semidesnatado", "leite zero lactose"
    ]),

    # 4. Massas, Molhos e Instantâneos
    ("🍝 Massas & Molhos", [
        "molho", "extrato de tomate", "extrato tomate", "polpa de tomate", "passata",
        "macarrao", "macarrão", "espaguete", "parafuso", "penne", "talharim", "lasanha",
        "lamen", "lámen", "miojo", "nissin", "cup noodles", "sopa instant", "caldo knorr",
        "sazon", "maionese", "ketchup", "mostarda", "shoyu"
    ]),

    # 5. Demais setores
    ("🐾 Pet Shop", ["racao", "ração", "petisco", "areia p/gato", "areia", "pedigree", "whiskas", "friskies", "biskrok", "biscrok", "dentastix", "thor", "cao", "cão", "gato", "pet "]),
    ("👶 Bebês / Infantil", ["fralda", "lenco umedecido", "lenço umedecido", "papinha", "formula infantil", "fórmula infantil", "nan ", "aptamil", "nestogeno"]),
    ("🚗 Automotivo", ["lava autos", "lava-autos", "cera automotiva", "silicone", "pneu pretinho", "oleo motor", "óleo motor"]),
    ("🥓 Frios & Embutidos", ["presunto", "mortadela", "salame", "peito de peru", "salsicha", "bacon", "apresuntado"]),
    ("🥛 Laticínios", ["leite", "iogurte", "queijo", "mussarela", "muçarela", "manteiga", "margarina", "requeijao", "requeijão", "danone", "yakult"]),
    ("❄️ Congelados", ["congelado", "congelada", "sorvete", "polpa", "pao de queijo", "pão de queijo", "nuggets", "hamburguer", "hambúrguer", "pizza", "acai", "açaí"]),
    ("🥩 Açougue & Peixaria", ["carne", "bovina", "suina", "suína", "frango", "peito de frango", "coxa", "sobrecoxa", "file", "filé", "picanha", "alcatra", "linguica", "linguiça", "peixe", "tilapia", "tilápia", "salmao", "camarao"]),
    ("🥖 Padaria", ["pao ", "pão ", "bisnaguinha", "bolo", "torrada", "rosquinha", "croissant", "sonho", "salgado", "panetone"]),
    ("🥬 Hortifrúti (FLV)", ["banana", "maca", "maçã", "laranja", "limao", "limão", "mamao", "mamão", "melancia", "uva", "tomate", "cebola", "batata", "cenoura", "alface", "coentro", "alho", "tempero verde"]),
    ("🥤 Bebidas", ["agua", "água", "suco", "refrigerante", "coca", "guarana", "guaraná", "fanta", "sprite", "energetico", "energético", "cerveja", "vinho", "vodka", "whisky", "cachaca", "cachaça"]),
    ("🧼 Higiene Pessoal", ["sabonete", "shampoo", "xampu", "condicionador", "creme dental", "escova dental", "desodorante", "absorvente", "papel higienico", "papel higiênico"]),
    ("🧹 Limpeza", ["detergente", "sabao", "sabão", "agua sanitaria", "água sanitária", "desinfetante", "amaciante", "esponja", "pano de chao", "saco de lixo", "multiuso", "veja", "ypê", "ype", "alvejante"]),
    ("🏠 Utilidades / Bazar", ["pilha", "lampada", "lâmpada", "copo", "prato", "talher", "panela", "vassoura", "rodo", "balde", "prendedor", "fosforo", "fósforo", "carvao", "carvão"]),
    ("🛒 Mercearia", ["arroz", "feijao", "feijão", "farinha", "oleo", "óleo", "azeite", "acucar", "açúcar", "conserva", "atum", "sardinha", "biscoito", "bolacha", "chocolate", "sal "]),
]

def classificar_setor_automatico(nome_produto, setor_salvo=""):
    setor_txt = str(setor_salvo or "").strip()
    if setor_txt and setor_txt.lower() not in ("geral", "📦 geral", "none", "nan"):
        return setor_txt
    nome_lower = f" {str(nome_produto or '').strip().lower()} "
    for setor_destino, palavras in REGRAS_SETOR:
        if any(p in nome_lower for p in palavras):
            return setor_destino
    return "📦 Geral"

# --- HELPERS DE ASSINATURA / VENCIMENTO SAAS ---
DIAS_TOLERANCIA_ASSINATURA = 3

def avaliar_status_assinatura(registro):
    ativo_manual = bool(registro.get("ativo", True))
    if not ativo_manual:
        return False, "🔴 Suspenso Manualmente", None, None

    venc_raw = registro.get("vencimento_assinatura")
    if not venc_raw:
        return True, "🟢 Ativo (Sem vencimento)", None, None

    try:
        if isinstance(venc_raw, date) and not isinstance(venc_raw, datetime):
            d_venc = venc_raw
        else:
            d_venc = datetime.strptime(str(venc_raw)[:10], "%Y-%m-%d").date()
    except Exception:
        return True, "🟢 Ativo", None, None

    dias = (d_venc - date.today()).days
    if dias < -DIAS_TOLERANCIA_ASSINATURA:
        return False, f"🔴 Vencida há {abs(dias)}d", d_venc, dias
    if dias < 0:
        return True, f"🟠 Venceu há {abs(dias)}d (Tolerância)", d_venc, dias
    if dias <= 5:
        return True, f"🟡 Vence em {dias}d", d_venc, dias
    return True, f"🟢 Em dia ({dias}d)", d_venc, dias

# --- HELPERS DE LOTE / MARCAÇÃO DE AVARIA (RETROCOMPATÍVEL COM O BANCO) ---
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

def buscar_por_codigo_ou_ean(produtos, termo):
    termo_limpo = str(termo or "").strip().upper()
    if not termo_limpo:
        return []

    resultados = []
    for p in produtos:
        cod_id = str(p.get("id") or "").strip()
        cod_int = str(p.get("codigo_interno") or "").strip().upper()
        ean = str(p.get("ean") or "").strip()
        cod_red = str(formatar_codigo_reduzido(p.get("id"), p.get("ean")) or "").strip().upper()
        nome = str(p.get("nome") or "").strip().upper()

        # Prioridade 1: bateu exato no código reduzido (6 dígitos, id ou codigo_interno) ou no EAN
        if termo_limpo in (cod_id, cod_int, ean, cod_red):
            resultados.insert(0, p)
        # Prioridade 2: está contido no nome do produto
        elif termo_limpo in nome:
            resultados.append(p)

    return resultados

# --- COMPONENTE DE LEITOR AO VIVO (CÂMERA TRASEIRA CONTÍNUA NO NAVEGADOR) ---
def renderizar_leitor_ao_vivo(alvo_placeholder="bipe aqui", widget_id="reader_cad"):
    html_scanner = f"""
    <div style="font-family: sans-serif; text-align: center; background: #181B29; padding: 12px; border-radius: 14px; border: 1px solid #2A2F45;">
        <div id="status-scan-{widget_id}" style="color: #FBBF24; font-size: 14px; font-weight: 600; margin-bottom: 8px;">
            📷 Iniciando câmera... Aponte para o código de barras
        </div>
        <div id="{widget_id}" style="width: 100%; max-width: 440px; min-height: 220px; margin: 0 auto; border-radius: 10px; overflow: hidden; background: #0F111A;"></div>
        <div style="color: #9CA3AF; font-size: 12px; margin-top: 8px;">
            Mantenha a 12–18 cm de distância. A leitura ocorre automaticamente.
        </div>
    </div>

    <script src="https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js"></script>
    <script>
        (function() {{
            const statusEl = document.getElementById("status-scan-{widget_id}");
            const filtroPlaceholder = "{alvo_placeholder}".trim().toLowerCase();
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
                    const inputs = Array.from(docPai.querySelectorAll('input[type="text"]'));

                    // 1ª tentativa: correspondência EXATA do placeholder
                    let campoAlvo = inputs.find((inp) => {{
                        const ph = (inp.getAttribute("placeholder") || "").trim().toLowerCase();
                        return ph === filtroPlaceholder;
                    }});

                    // 2ª tentativa (fallback): caso tenha sido passado só parte do placeholder
                    if (!campoAlvo) {{
                        campoAlvo = inputs.find((inp) => {{
                            const ph = (inp.getAttribute("placeholder") || "").trim().toLowerCase();
                            return ph.includes(filtroPlaceholder);
                        }});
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

            function iniciarScanner() {{
                if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {{
                    statusEl.style.color = "#F87171";
                    statusEl.innerText = "⚠️ O navegador bloqueou a câmera dentro deste quadro (verifique HTTPS e permissões).";
                    return;
                }}

                if (typeof Html5Qrcode === "undefined") {{
                    statusEl.style.color = "#F87171";
                    statusEl.innerText = "⚠️ Biblioteca da câmera não carregou. Recarregue a página.";
                    return;
                }}

                const html5QrCode = new Html5Qrcode("{widget_id}");
                const config = {{
                    fps: 10,
                    qrbox: function(viewfinderWidth, viewfinderHeight) {{
                        const w = Math.min(260, Math.floor(viewfinderWidth * 0.8));
                        const h = Math.min(130, Math.floor(viewfinderHeight * 0.5));
                        return {{ width: Math.max(120, w), height: Math.max(80, h) }};
                    }},
                    formatsToSupport: [
                        Html5QrcodeSupportedFormats.EAN_13,
                        Html5QrcodeSupportedFormats.EAN_8,
                        Html5QrcodeSupportedFormats.UPC_A,
                        Html5QrcodeSupportedFormats.UPC_E,
                        Html5QrcodeSupportedFormats.CODE_128
                    ]
                }};

                const aoLer = (decodedText) => {{
                    if (jaLeu) return;
                    jaLeu = true;
                    tocarBip();
                    statusEl.style.color = "#34D399";
                    statusEl.innerText = "✅ Código lido: " + decodedText;
                    html5QrCode.stop().catch(() => {{}});
                    enviarEanParaStreamlit(decodedText);
                }};

                const sucesso = () => {{
                    statusEl.style.color = "#60A5FA";
                    statusEl.innerText = "🎯 Câmera ativa! Centralize o código de barras no quadro";
                }};

                const tentarPorLista = () => {{
                    Html5Qrcode.getCameras()
                        .then((cameras) => {{
                            if (!cameras || cameras.length === 0) {{
                                throw new Error("Nenhuma câmera encontrada.");
                            }}
                            let cam = cameras.find((c) => {{
                                const lbl = (c.label || "").toLowerCase();
                                return lbl.includes("back") || lbl.includes("rear") || lbl.includes("traseira") || lbl.includes("environment");
                            }}) || cameras[0];
                            return html5QrCode.start(cam.id, config, aoLer);
                        }})
                        .then(sucesso)
                        .catch((err) => {{
                            statusEl.style.color = "#F87171";
                            statusEl.innerText = "⚠️ Erro ao abrir câmera: " + (err && err.message ? err.message : err);
                        }});
                }};

                // 1ª tentativa: traseira sem travar aspectRatio; se falhar, escolhe pela lista
                html5QrCode.start({{ facingMode: "environment" }}, config, aoLer)
                    .then(sucesso)
                    .catch(() => {{
                        tentarPorLista();
                    }});
            }}

            setTimeout(iniciarScanner, 400);
        }})();
    </script>
    """
    components.html(html_scanner, height=360)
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

FORMATOS_CARTAZ = {
    "A4 — Grade 2×3 (6 etq/folha)": {"paper": "A4", "ori": "P", "cols": 2, "rows": 3},
    "A6H — Horizontal (4 etq/folha A4)": {"paper": "A4", "ori": "L", "cols": 2, "rows": 2},
    "A5V — Vertical (2 cartazes/folha A4)": {"paper": "A4", "ori": "L", "cols": 2, "rows": 1},
    "A4V — Cartaz Inteiro Vertical": {"paper": "A4", "ori": "P", "cols": 1, "rows": 1},
    "A4H — Cartaz Inteiro Horizontal": {"paper": "A4", "ori": "L", "cols": 1, "rows": 1},
    "A3V — Cartaz Grande Vertical": {"paper": "A3", "ori": "P", "cols": 1, "rows": 1},
    "A3H — Cartaz Grande Horizontal": {"paper": "A3", "ori": "L", "cols": 1, "rows": 1},
}

def gerar_imagem_barcode_temp(ean_texto):
    ean_limpo = "".join(c for c in str(ean_texto or "") if c.isdigit())
    if not ean_limpo:
        return None
    try:
        if len(ean_limpo) == 13:
            cls = barcode.get_barcode_class("ean13")
            code = cls(ean_limpo[:12], writer=ImageWriter())
        else:
            cls = barcode.get_barcode_class("code128")
            code = cls(ean_limpo, writer=ImageWriter())

        tmp = tempfile.NamedTemporaryFile(suffix="", delete=False)
        tmp_path = tmp.name
        tmp.close()
        return code.save(
            tmp_path,
            options={
                "write_text": False,
                "module_height": 8.0,
                "module_width": 0.3,
                "quiet_zone": 2.0,
            },
        )
    except Exception:
        return None


def gerar_pdf_etiquetas_a4(lista_itens_etiqueta, formato="A4 — Grade 2×3 (6 etq/folha)"):
    cfg = FORMATOS_CARTAZ.get(formato, FORMATOS_CARTAZ["A4 — Grade 2×3 (6 etq/folha)"])
    pdf = FPDF(orientation=cfg["ori"], unit="mm", format=cfg["paper"])
    pdf.set_auto_page_break(auto=False)

    largura_pagina = pdf.w
    altura_pagina = pdf.h
    margem_x = 8.0
    margem_y = 8.0
    colunas = cfg["cols"]
    linhas = cfg["rows"]
    por_pagina = colunas * linhas

    largura_celula = (largura_pagina - 2 * margem_x) / colunas
    altura_celula = (altura_pagina - 2 * margem_y) / linhas

    escala = min(largura_celula / 97.0, altura_celula / 93.6)

    for idx, item in enumerate(lista_itens_etiqueta):
        pos_na_pagina = idx % por_pagina
        if pos_na_pagina == 0:
            pdf.add_page()
            if por_pagina > 1:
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

        pad_x = 4.5 * escala
        pad_y = 4.0 * escala
        inner_x = x0 + pad_x
        inner_w = largura_celula - 2 * pad_x

        # 1. Faixa do topo (estilo APROVEITE!)
        faixa_h = 13.5 * escala
        faixa_y = y0 + pad_y
        pdf.set_fill_color(217, 30, 24)
        pdf.rect(inner_x, faixa_y, inner_w, faixa_h, style="F")

        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", max(9, int(17 * escala)))
        pdf.set_xy(inner_x, faixa_y + (2.0 * escala))
        pdf.cell(inner_w, 9.5 * escala, _texto_latin1("APROVEITE!"), align="C")

        # Selo % OFF (canto superior direito abaixo da faixa)
        desconto_pct = int(round(float(item.get("Desconto_Pct") or 0)))
        selo_h = 8.5 * escala
        selo_y = faixa_y + faixa_h + (2.0 * escala)
        if desconto_pct > 0:
            selo_w = 28.0 * escala
            selo_x = inner_x + inner_w - selo_w
            pdf.set_fill_color(250, 204, 21)
            pdf.rect(selo_x, selo_y, selo_w, selo_h, style="F")
            pdf.set_text_color(17, 24, 39)
            pdf.set_font("Helvetica", "B", max(7, int(11 * escala)))
            pdf.set_xy(selo_x, selo_y + (1.0 * escala))
            pdf.cell(selo_w, 6.5 * escala, _texto_latin1(f"{desconto_pct}% OFF"), align="C")

        # 2. Descrição do produto no topo (centralizada e em destaque)
        nome_prod = str(item.get("Produto") or "").strip().upper()
        if len(nome_prod) > 48:
            nome_prod = nome_prod[:45] + "..."
        fonte_nome = 14.5 if len(nome_prod) <= 22 else 11.5

        nome_y = selo_y + (selo_h + 2.0 * escala if desconto_pct > 0 else 2.5 * escala)
        pdf.set_text_color(17, 24, 39)
        pdf.set_font("Helvetica", "B", max(8, fonte_nome * escala))
        pdf.set_xy(inner_x, nome_y)
        pdf.multi_cell(inner_w, 5.4 * escala, _texto_latin1(nome_prod), align="C")

        # 3. Preço gigante no centro (R$ menor à esquerda + valor grande + CADA abaixo)
        preco_de = float(item.get("Preco_De") or 0.0)
        preco_por = float(item.get("Preco_Por") or 0.0)

        de_y = y0 + (altura_celula * 0.44)
        if preco_de > 0 and preco_de > preco_por:
            texto_de = f"DE {fmt_brl(preco_de)}"
            pdf.set_text_color(107, 114, 128)
            pdf.set_font("Helvetica", "B", max(7, int(10.5 * escala)))
            pdf.set_xy(inner_x, de_y)
            pdf.cell(inner_w, 5.0 * escala, _texto_latin1(texto_de), align="C")

            largura_txt_de = pdf.get_string_width(_texto_latin1(texto_de))
            cx_de = inner_x + inner_w / 2.0
            pdf.set_draw_color(107, 114, 128)
            pdf.set_line_width(0.35 * escala)
            pdf.line(
                cx_de - largura_txt_de / 2.0 - (1.0 * escala),
                de_y + (2.5 * escala),
                cx_de + largura_txt_de / 2.0 + (1.0 * escala),
                de_y + (2.5 * escala),
            )

        valor_str = fmt_brl(preco_por).replace("R$ ", "") if preco_por > 0 else "OFERTA"
        por_y = y0 + (altura_celula * 0.48)

        # Auto-Fit: maior fonte que cabe em 84% da largura útil da etiqueta
        largura_alvo = inner_w * 0.84
        fonte_preco = int(55 * escala)
        fonte_rs = max(9, int(fonte_preco * 0.30))

        while fonte_preco > 18:
            pdf.set_font("Helvetica", "B", fonte_preco)
            larg_val = pdf.get_string_width(_texto_latin1(valor_str))
            if preco_por > 0:
                fonte_rs = max(9, int(fonte_preco * 0.30))
                pdf.set_font("Helvetica", "B", fonte_rs)
                larg_rs = pdf.get_string_width("R$ ")
            else:
                larg_rs = 0

            if (larg_rs + larg_val) <= largura_alvo:
                break
            fonte_preco -= 2

        altura_linha_preco = fonte_preco * 0.36
        bloco_preco_w = larg_rs + larg_val
        start_x_preco = inner_x + (inner_w - bloco_preco_w) / 2.0

        pdf.set_text_color(17, 24, 39)
        if preco_por > 0:
            pdf.set_font("Helvetica", "B", fonte_rs)
            pdf.set_xy(start_x_preco, por_y + (altura_linha_preco * 0.12))
            pdf.cell(larg_rs, altura_linha_preco * 0.45, "R$ ", align="L")

        pdf.set_font("Helvetica", "B", fonte_preco)
        pdf.set_xy(start_x_preco + larg_rs, por_y)
        pdf.cell(larg_val, altura_linha_preco, _texto_latin1(valor_str), align="L")

        if preco_por > 0:
            pdf.set_font("Helvetica", "B", max(7, int(fonte_preco * 0.18)))
            pdf.set_xy(inner_x, por_y + altura_linha_preco + (1.5 * escala))
            pdf.cell(inner_w, 5.0 * escala, "CADA", align="C")

        # 4. Rodapé direito: Código de barras bipável + EAN + Código Reduzido
        ean_item = str(item.get("EAN") or "").strip()
        cod_red_item = str(item.get("Código Reduzido") or "").strip()

        bc_w = 34.0 * escala
        bc_h = 9.0 * escala
        bc_x = inner_x + inner_w - bc_w
        bc_y = y0 + altura_celula - (18.5 * escala)

        caminho_bc = gerar_imagem_barcode_temp(ean_item)
        if caminho_bc and os.path.exists(caminho_bc):
            try:
                pdf.image(caminho_bc, x=bc_x, y=bc_y, w=bc_w, h=bc_h)
            finally:
                try:
                    os.remove(caminho_bc)
                except Exception:
                    pass

        pdf.set_text_color(17, 24, 39)
        pdf.set_font("Helvetica", "", max(5, int(6.5 * escala)))
        if ean_item:
            pdf.set_xy(bc_x, bc_y + bc_h + (0.6 * escala))
            pdf.cell(bc_w, 3.0 * escala, _texto_latin1(ean_item), align="C")

        if cod_red_item:
            pdf.set_font("Helvetica", "B", max(5, int(6.5 * escala)))
            pdf.set_xy(bc_x, bc_y + bc_h + (3.6 * escala))
            pdf.cell(bc_w, 3.0 * escala, _texto_latin1(f"COD. {cod_red_item}"), align="C")

    saida = pdf.output(dest="S")
    if isinstance(saida, str):
        return saida.encode("latin-1")
    return bytes(saida)

# --- 1. LOGIN MULTI-LOJAS, MATRIZ / REDE E SUPER-ADMIN ---
def buscar_rede_por_codigo(codigo):
    codigo = str(codigo).strip()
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
    codigo = str(codigo_loja).strip()
    if not codigo:
        return None

    try:
        res_cod = supabase.table("lojas").select("*").ilike("codigo_loja", codigo).limit(1).execute()
        if res_cod.data:
            return res_cod.data[0]
    except Exception:
        pass

    if codigo.isdigit():
        res_id = supabase.table("lojas").select("*").eq("id", int(codigo)).limit(1).execute()
        if res_id.data:
            return res_id.data[0]

    return None

def verificar_senha(senha_digitada: str, senha_salva: str) -> bool:
    """Aceita tanto hash (novo padrão) quanto texto puro legado."""
    senha_digitada = str(senha_digitada or "").strip()
    senha_salva = str(senha_salva or "").strip()
    if not senha_digitada or not senha_salva:
        return False
    return senha_digitada == senha_salva or gerar_hash_senha(senha_digitada) == senha_salva


def autenticar_acesso(codigo, senha, modo="loja"):
    senha = str(senha).strip()

    if modo == "super_admin":
        if not senha:
            return None, "Informe a Senha Mestra do Super-Admin."
        if verificar_senha(senha, obter_senha_super_admin()):
            return {
                "tipo": "super_admin",
                "codigo": "SUPERADMIN",
            }, None
        return None, "Senha Mestra incorreta."

    codigo = str(codigo).strip()
    if not codigo or not senha:
        return None, "Informe o Código e a Senha de acesso."

    if modo == "rede":
        rede_obj = buscar_rede_por_codigo(codigo)
        if not rede_obj:
            return None, "Código da Rede não encontrado."
        liberado_rede, status_rede_txt, _, _ = avaliar_status_assinatura(rede_obj)
        if not liberado_rede:
            return None, f"Acesso desta rede está bloqueado ({status_rede_txt}). Regularize sua assinatura."
        if not verificar_senha(senha, str(rede_obj.get("senha_matriz") or "").strip()):
            return None, "Senha da Matriz incorreta."

        res_filiais = (
            supabase.table("lojas")
            .select("*")
            .eq("rede_id", rede_obj["id"])
            .eq("ativo", True)
            .order("id")
            .execute()
        )
        filiais = res_filiais.data or []
        if not filiais:
            return None, "Nenhuma filial ativa vinculada a esta rede ainda."

        return {
            "tipo": "rede",
            "rede": rede_obj,
            "filiais": filiais,
            "codigo": codigo,
            "usuario": "admin",
        }, None

    loja_obj = buscar_loja_por_codigo(codigo)
    if not loja_obj:
        return None, "Código da loja não encontrado. Verifique com o administrador."

    liberado_loja, status_loja_txt, _, _ = avaliar_status_assinatura(loja_obj)
    if not liberado_loja:
        return None, f"Acesso desta loja está bloqueado ({status_loja_txt}). Regularize sua assinatura."

    loja_id = loja_obj["id"]

    # 1. Autenticação de funcionários (usuarios_loja) com hash + migração automática
    try:
        res_usrs = (
            supabase.table("usuarios_loja")
            .select("*")
            .eq("loja_id", loja_id)
            .execute()
        )
        for usr in (res_usrs.data or []):
            senha_salva_usr = str(usr.get("senha") or "").strip()
            if not senha_salva_usr:
                continue

            if verificar_senha(senha, senha_salva_usr):
                if not usr.get("ativo", True):
                    return None, "Este acesso de funcionário está desativado."

                # Migra automaticamente para hash se ainda estiver em texto puro
                if senha_salva_usr == senha:
                    try:
                        supabase.table("usuarios_loja").update(
                            {"senha": gerar_hash_senha(senha)}
                        ).eq("id", usr["id"]).execute()
                    except Exception:
                        pass

                return {
                    "tipo": "loja",
                    "loja": loja_obj,
                    "usuario": {
                        "id": usr["id"],
                        "nome": usr["nome"],
                        "cargo": usr.get("cargo", "repositor").lower(),
                    },
                    "codigo": codigo,
                }, None
    except Exception:
        pass

    # 2. Autenticação da senha principal da loja (admin) com hash + migração automática
    senha_salva_loja = str(loja_obj.get("senha") or "").strip()
    if senha_salva_loja and verificar_senha(senha, senha_salva_loja):
        if senha_salva_loja == senha:
            try:
                supabase.table("lojas").update(
                    {"senha": gerar_hash_senha(senha)}
                ).eq("id", loja_id).execute()
            except Exception:
                pass

        return {
            "tipo": "loja",
            "loja": loja_obj,
            "usuario": {
                "id": None,
                "nome": f"Admin ({loja_obj['nome_loja']})",
                "cargo": "admin",
            },
            "codigo": codigo,
        }, None

    return None, "Senha incorreta para esta loja. Verifique e tente novamente."

def verificar_login():
    if "sessao_vp" in st.session_state and st.session_state["sessao_vp"] is not None:
        return True

    param_modo = st.query_params.get("m", "loja")
    param_cod = st.query_params.get("l", "")
    param_usuario = st.query_params.get("u", "")
    param_token = st.query_params.get("t", "")

    if param_modo and param_usuario and param_token:
        token_esperado = gerar_token_sessao(param_modo, param_cod, param_usuario)
        if hmac.compare_digest(param_token, token_esperado):
            if param_modo == "loja" and param_cod:
                param_cod_limpo = str(param_cod).strip()
                if param_cod_limpo.isdigit():
                    filtro = f"id.eq.{param_cod_limpo},codigo_loja.eq.{param_cod_limpo}"
                else:
                    filtro = f"codigo_loja.eq.{param_cod_limpo}"

                res_loja = (
                    supabase.table("lojas")
                    .select("*")
                    .or_(filtro)
                    .limit(1)
                    .execute()
                )

                if res_loja.data:
                    loja_obj = res_loja.data[0]
                    liberado_loja, _, _, _ = avaliar_status_assinatura(loja_obj)
                    if liberado_loja:
                        if "|" in str(param_usuario):
                            nome_u, cargo_u = str(param_usuario).split("|", 1)
                        else:
                            nome_u, cargo_u = str(param_usuario), "repositor"

                        nome_u_limpo = nome_u.strip()
                        cargo_u_limpo = cargo_u.strip().lower() or "repositor"
                        eh_admin_principal = (
                            cargo_u_limpo == "admin"
                            and nome_u_limpo.startswith("Admin (")
                        )

                        usuario_obj = None
                        if eh_admin_principal:
                            usuario_obj = {
                                "id": None,
                                "nome": nome_u_limpo,
                                "cargo": "admin",
                            }
                        else:
                            res_u = (
                                supabase.table("usuarios_loja")
                                .select("id, nome, cargo, ativo")
                                .eq("loja_id", loja_obj["id"])
                                .eq("nome", nome_u_limpo)
                                .limit(1)
                                .execute()
                            )
                            if res_u.data and res_u.data[0].get("ativo", True):
                                u_db = res_u.data[0]
                                usuario_obj = {
                                    "id": u_db["id"],
                                    "nome": u_db["nome"],
                                    "cargo": str(u_db.get("cargo") or cargo_u_limpo).lower(),
                                }

                        if usuario_obj is not None:
                            st.session_state["sessao_vp"] = {
                                "tipo": "loja",
                                "modo": "loja",
                                "loja": loja_obj,
                                "codigo_loja": param_cod,
                                "usuario": usuario_obj,
                            }
                            return True

            elif param_modo == "rede" and param_cod:
                rede_obj = buscar_rede_por_codigo(param_cod)
                if rede_obj:
                    liberado_rede, _, _, _ = avaliar_status_assinatura(rede_obj)
                    if liberado_rede:
                        res_filiais = (
                            supabase.table("lojas")
                            .select("*")
                            .eq("rede_id", rede_obj["id"])
                            .eq("ativo", True)
                            .order("id")
                            .execute()
                        )
                        filiais = res_filiais.data or []
                        if filiais:
                            st.session_state["sessao_vp"] = {
                                "tipo": "rede",
                                "rede": rede_obj,
                                "filiais": filiais,
                                "codigo": str(param_cod).strip(),
                                "usuario": "admin",
                            }
                            return True

            elif param_modo == "super_admin":
                st.session_state["sessao_vp"] = {
                    "tipo": "super_admin",
                    "codigo": "SUPERADMIN",
                }
                return True

            st.query_params.clear()
        else:
            st.query_params.clear()

    col_esq, col_centro, col_dir = st.columns([1, 2.2, 1])
    with col_centro:
        st.markdown(
            """
            <div class="vp-header" translate="no">
                <div>
                    <h1 class="vp-header-title" style="background: none !important; -webkit-background-clip: border-box !important; -webkit-text-fill-color: #FFFFFF !important; color: #FFFFFF !important;">Validade<span style="background: none !important; -webkit-text-fill-color: #7C3AED !important; color: #7C3AED !important;">Pro</span></h1>
                    <p class="vp-header-sub">Acesso ao Sistema</p>
                </div>
                <div class="vp-header-badge">● Sistema Online</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        CHAVE_ROTA_ADMIN = os.getenv("ADMIN_ROTA_CHAVE", "")
        chave_url = st.query_params.get("acesso", "")
        mostrar_sa = bool(CHAVE_ROTA_ADMIN and hmac.compare_digest(chave_url, CHAVE_ROTA_ADMIN))
        if mostrar_sa:
            aba_loja, aba_rede, aba_sa = st.tabs([
                "🏪 Acesso Loja / Equipe",
                "🏢 Painel Matriz / Rede",
                "👑 Super-Admin",
            ])
        else:
            aba_loja, aba_rede = st.tabs([
                "🏪 Acesso Loja / Equipe",
                "🏢 Painel Matriz / Rede",
            ])
            aba_sa = None

        with aba_loja:
            with st.form("form_login_loja"):
                codigo_digitado = st.text_input(
                    "Código da Loja:", placeholder="Ex: 1 ou mercadinho"
                )
                senha_digitada = st.text_input(
                    "Senha (Loja ou Funcionário):", type="password"
                )
                if st.form_submit_button(
                        "Entrar na Loja", use_container_width=True, type="primary"
                ):
                    bloqueado, seg_rest = login_esta_bloqueado(
                        "loja", codigo_digitado
                    )
                    if bloqueado:
                        mins = max(1, (seg_rest + 59) // 60)
                        st.error(
                            "Acesso bloqueado temporariamente por tentativas"
                            f" inválidas. Aguarde **{mins} min**."
                        )
                    else:
                        sessao_obj, erro_msg = autenticar_acesso(
                            codigo_digitado, senha_digitada, modo="loja"
                        )
                        if sessao_obj:
                            limpar_falhas_login("loja", codigo_digitado)
                            st.session_state["sessao_vp"] = sessao_obj
                            usuario_raw = sessao_obj.get("usuario")
                            if isinstance(usuario_raw, dict):
                                nome_u = str(usuario_raw.get("nome") or "admin")
                                cargo_u = (
                                    str(usuario_raw.get("cargo") or "repositor")
                                    .strip()
                                    .lower()
                                )
                            else:
                                nome_u = str(
                                    usuario_raw or sessao_obj.get("nome") or "admin"
                                )
                                cargo_u = "admin"

                            usuario_id = f"{nome_u}|{cargo_u}"
                            cod_l = str(codigo_digitado).strip()
                            st.query_params["m"] = "loja"
                            st.query_params["l"] = cod_l
                            st.query_params["u"] = usuario_id
                            st.query_params["t"] = gerar_token_sessao(
                                "loja", cod_l, usuario_id
                            )
                            st.query_params.pop("s", None)
                            st.rerun()
                        else:
                            restam = registrar_falha_login("loja", codigo_digitado)
                            if restam == 0:
                                st.error(
                                    "Acesso bloqueado por 5 minutos devido a várias"
                                    " tentativas incorretas."
                                )
                            else:
                                st.error(
                                    f"{erro_msg} (Tentativas restantes: **{restam}**)"
                                )
            st.caption(
                "Esqueceu a senha? Fale com o administrador da sua loja ou"
                " [acione o suporte no"
                " WhatsApp](https://wa.me/5598991936070?text=Ol%C3%A1%2C%20preciso%20redefinir%20a%20senha%20no%20ValidadePro)."
            )

        with aba_rede:
            with st.form("form_login_rede"):
                cod_rede = st.text_input(
                    "Código da Rede:", placeholder="Ex: 1 ou central"
                )
                senha_rede = st.text_input("Senha da Matriz:", type="password")
                if st.form_submit_button(
                        "Entrar no Painel da Rede",
                        use_container_width=True,
                        type="primary",
                ):
                    bloqueado, seg_rest = login_esta_bloqueado("rede", cod_rede)
                    if bloqueado:
                        mins = max(1, (seg_rest + 59) // 60)
                        st.error(
                            f"Acesso bloqueado temporariamente por tentativas inválidas. Aguarde **{mins} min**."
                        )
                    else:
                        sessao_obj, erro_msg = autenticar_acesso(
                            cod_rede, senha_rede, modo="rede"
                        )
                        if sessao_obj:
                            limpar_falhas_login("rede", cod_rede)
                            st.session_state["sessao_vp"] = sessao_obj
                            usuario_id = str(
                                sessao_obj.get("usuario")
                                or sessao_obj.get("nome")
                                or "admin"
                            )
                            cod_r = str(cod_rede).strip()
                            st.query_params["m"] = "rede"
                            st.query_params["l"] = cod_r
                            st.query_params["u"] = usuario_id
                            st.query_params["t"] = gerar_token_sessao(
                                "rede", cod_r, usuario_id
                            )
                            st.query_params.pop("s", None)
                            st.rerun()
                        else:
                            restam = registrar_falha_login("rede", cod_rede)
                            if restam == 0:
                                st.error(
                                    "Acesso bloqueado por 5 minutos devido a várias tentativas incorretas."
                                )
                            else:
                                st.error(
                                    f"{erro_msg} (Tentativas restantes: **{restam}**)"
                                )

        if aba_sa is not None:
            with aba_sa:
                st.caption(
                    "Área exclusiva do proprietário do ValidadePro para gerenciar"
                    " clientes, planos, vencimentos e bloqueios."
                )
                with st.form("form_login_super_admin"):
                    senha_sa = st.text_input(
                        "Senha Mestra Super-Admin:", type="password"
                    )
                    if st.form_submit_button(
                            "Acessar Gestão SaaS",
                            use_container_width=True,
                            type="primary",
                    ):
                        bloqueado, seg_rest = login_esta_bloqueado("super_admin", "SUPERADMIN")
                        if bloqueado:
                            mins = max(1, (seg_rest + 59) // 60)
                            st.error(
                                f"Acesso bloqueado temporariamente por tentativas inválidas. Aguarde **{mins} min**."
                            )
                        else:
                            sessao_obj, erro_msg = autenticar_acesso(
                                "SUPERADMIN", senha_sa, modo="super_admin"
                            )
                            if sessao_obj:
                                limpar_falhas_login("super_admin", "SUPERADMIN")
                                st.session_state["sessao_vp"] = sessao_obj
                                usuario_id = "superadmin"
                                st.query_params["m"] = "super_admin"
                                st.query_params["l"] = "SUPERADMIN"
                                st.query_params["u"] = usuario_id
                                st.query_params["t"] = gerar_token_sessao(
                                    "super_admin", "SUPERADMIN", usuario_id
                                )
                                st.query_params.pop("s", None)
                                st.query_params.pop("admin", None)
                                st.rerun()
                            else:
                                restam = registrar_falha_login("super_admin", "SUPERADMIN")
                                if restam == 0:
                                    st.error(
                                        "Acesso bloqueado por 5 minutos devido a várias tentativas incorretas."
                                    )
                                else:
                                    st.error(
                                        f"{erro_msg} (Tentativas restantes: **{restam}**)"
                                    )
        st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)
        with st.expander("📄 Termos de Uso e Política de Privacidade", expanded=False):
            st.markdown("""
        ### Termos de Uso — ValidadePro
        *Última atualização: 1º de janeiro de 2027*
    
        Ao acessar ou utilizar o **ValidadePro**, você concorda com os termos e condições abaixo.
    
        **1. Objeto e Natureza do Serviço**
        O ValidadePro é uma plataforma SaaS (Software as a Service) voltada à gestão de validades, controle de perdas, ronda PVPS, precificação promocional e monitoramento de estoque para o varejo. A plataforma atua como ferramenta de apoio operacional e não substitui a conferência física de gôndola, nem garante a ausência total de vencimentos ou perdas.
    
        **2. Credenciais e Segurança de Acesso**
        A contratante é integralmente responsável pela veracidade dos dados cadastrados, pela guarda do código da loja, pelo sigilo das senhas e pela gestão dos perfis de acesso concedidos aos seus colaboradores.
    
        **3. Planos, Período de Avaliação e Cobrança**
        - **Avaliação gratuita:** 7 (sete) dias corridos, sem cobrança automática ao término do período.
        - **Plano Loja:** R$ 99,90/mês.
        - **Plano Rede/Matriz:** R$ 299,90/mês.
        - Em caso de inadimplência, o acesso poderá ser suspenso mediante aviso prévio e restabelecido após a confirmação do pagamento.
    
        **4. Cancelamento**
        O cancelamento pode ser solicitado a qualquer momento, sem multa ou fidelidade. O acesso permanece disponível até o encerramento do ciclo já quitado.
    
        **5. Responsabilidades e Uso Adequado**
        Compete exclusivamente ao estabelecimento contratante manter atualizados os registros de produtos, lotes, quantidades, custos, preços e validades, bem como cumprir a legislação sanitária e o Código de Defesa do Consumidor. É estritamente vedado o uso do sistema para práticas fraudulentas ou ocultação da validade real de mercadorias.
    
        **6. Disponibilidade e Atualizações**
        A plataforma poderá passar por manutenções programadas ou interrupções temporárias para melhorias técnicas. Estes Termos podem ser atualizados periodicamente, com comunicação no próprio sistema. Aplica-se a legislação vigente da República Federativa do Brasil.
    
        ---
    
        ### Política de Privacidade e Proteção de Dados (LGPD)
        *Última atualização: 1º de janeiro de 2027*
    
        Esta Política descreve como o **ValidadePro** trata dados pessoais em conformidade com a Lei Geral de Proteção de Dados (Lei nº 13.709/2018).
    
        **1. Dados Tratados**
        Tratamos apenas os dados necessários à prestação do serviço: informações cadastrais dos usuários autorizados, registros operacionais inseridos pela loja (produtos, lotes, custos, preços, validades, avarias, arquivos XML de NF-e e planilhas de PDV) e logs técnicos de auditoria e acesso.
    
        **2. Finalidade do Tratamento**
        Os dados são utilizados exclusivamente para viabilizar o funcionamento do sistema, emitir alertas e relatórios gerenciais, controlar permissões de acesso, processar assinaturas, prestar suporte e cumprir obrigações legais. **O ValidadePro não comercializa nem cede dados pessoais para fins publicitários.**
    
        **3. Compartilhamento e Infraestrutura**
        O compartilhamento ocorre apenas com provedores essenciais à operação tecnológica (hospedagem em nuvem, banco de dados, meios de pagamento e mensageria) ou mediante determinação legal/judicial. Parte da infraestrutura pode operar em servidores internacionais que adotam padrões adequados de proteção de dados.
    
        **4. Cookies e Armazenamento Local**
        Utilizamos apenas mecanismos estritamente necessários para autenticação de sessão e funcionamento técnico da plataforma.
    
        **5. Segurança da Informação**
        Adotamos boas práticas de segurança, incluindo criptografia de senhas (hashing), controle de acesso por perfil (RBAC), transmissão protegida via HTTPS, registros de auditoria e cópias de segurança periódicas. Embora nenhum sistema seja absolutamente invulnerável, eventuais incidentes relevantes serão comunicados aos clientes afetados.
    
        **6. Retenção e Direitos do Titular**
        Os dados são mantidos durante a vigência da contratação e, após o encerramento, apenas pelo prazo exigido para obrigações legais, fiscais ou exercício regular de direitos. Solicitações de acesso, correção, anonimização ou exclusão de dados podem ser encaminhadas pelos **canais oficiais de atendimento** disponibilizados aos clientes.
                """)
    return False

# ==============================================================================
# PAINEL DE ASSINATURAS & GESTÃO SAAS (SUPER-ADMIN)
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
            return True, "Salvo sem colunas de assinatura (rode o SQL de atualização no Supabase para ativar vencimento/valor)."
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
            return True, "Atualizado sem colunas de assinatura (rode o SQL de atualização no Supabase)."
        except Exception as err2:
            return False, str(err2)

def renderizar_painel_super_admin(sessao):
    col_t, col_s = st.columns([5, 1])
    col_t.markdown(
        """
        <div class="vp-header" translate="no">
            <div>
                <div style="font-size: 2rem; font-weight: 800; line-height: 1.15; letter-spacing: -0.02em; margin-bottom: 6px;">
    <span style="color: #FFFFFF !important;">Validade</span><span style="color: #7C3AED !important;">Pro</span>
</div>
                <p class="vp-header-sub">Painel Super-Admin • Controle de Lojas, Redes, Mensalidades (MRR) e Bloqueios Automáticos</p>
            </div>
            <div class="vp-header-badge">👑 Super-Admin</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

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
        val_mensal = float(lj.get("valor_mensal") or 0.0)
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
            "Plano": lj.get("plano") or "Pro",
            "Mensalidade (R$)": val_mensal,
            "Vencimento": d_venc.strftime("%d/%m/%Y") if d_venc else "—",
            "Status Assinatura": status_txt,
            "Equipe": contagem_usr_loja.get(lj["id"], 0),
            "Lotes Ativos": contagem_prod_loja.get(lj["id"], 0),
        })

    redes_ativas = 0
    mrr_redes = 0.0
    linhas_redes_saas = []
    for rd in todas_redes:
        liberado_r, status_r_txt, d_venc_r, dias_venc_r = avaliar_status_assinatura(rd)
        val_mensal_r = float(rd.get("valor_mensal") or 0.0)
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
            "Plano": rd.get("plano") or "Enterprise Rede",
            "Mensalidade (R$)": val_mensal_r,
            "Vencimento": d_venc_r.strftime("%d/%m/%Y") if d_venc_r else "—",
            "Status Assinatura": status_r_txt,
        })

    mrr_total = mrr_lojas + mrr_redes

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("🏪 Lojas Ativas", f"{lojas_ativas} / {len(todas_lojas)}")
    k2.metric("🏢 Redes Ativas", f"{redes_ativas} / {len(todas_redes)}")
    k3.metric("💰 MRR Estimado", fmt_brl(mrr_total))
    k4.metric("⚠️ Vencidas / ≤ 5 dias", lojas_vencidas_ou_alertas)
    k5.metric("👥 Usuários Totais", len(todos_usuarios))

    st.divider()

    aba_sa_lojas, aba_sa_redes, aba_sa_novo = st.tabs([
        "🏪 Gerenciar Lojas Clientes",
        "🏢 Gerenciar Redes / Matrizes",
        "➕ Criar Nova Loja ou Rede (1 Clique)",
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

            b_ren, b_tog, b_ent, b_del = st.columns(4)
            if b_ren.button("💳 Renovar +30 Dias", key=f"sa_ren_lj_{id_lj}", use_container_width=True, type="primary"):
                venc_atual_raw = loja_alvo.get("vencimento_assinatura")
                base_data = date.today()
                if venc_atual_raw:
                    try:
                        d_existente = datetime.strptime(str(venc_atual_raw)[:10], "%Y-%m-%d").date()
                        if d_existente > base_data:
                            base_data = d_existente
                    except Exception:
                        pass
                novo_venc = (base_data + timedelta(days=30)).strftime("%Y-%m-%d")
                ok_up, aviso_up = _executar_update_com_fallback_saas(
                    "lojas",
                    id_lj,
                    {"ativo": True, "vencimento_assinatura": novo_venc},
                    ["vencimento_assinatura"],
                )
                if ok_up:
                    st.toast(f"Assinatura de {loja_alvo['nome_loja']} renovada até {novo_venc}!", icon="💳")
                    if aviso_up:
                        st.warning(aviso_up)
                    st.rerun()
                else:
                    st.error(aviso_up)

            ativo_lj_atual = bool(loja_alvo.get("ativo", True))
            lbl_tog_lj = "⏸️ Suspender Loja" if ativo_lj_atual else "▶️ Reativar Loja"
            if b_tog.button(lbl_tog_lj, key=f"sa_tog_lj_{id_lj}", use_container_width=True):
                supabase.table("lojas").update({"ativo": not ativo_lj_atual}).eq("id", id_lj).execute()
                st.toast(f"Status de {loja_alvo['nome_loja']} alterado!", icon="✅")
                st.rerun()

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
                    supabase.table("produtos").delete().eq("loja_id", id_lj).execute()
                    supabase.table("auditoria_estoque").delete().eq("loja_id", id_lj).execute()
                    supabase.table("usuarios_loja").delete().eq("loja_id", id_lj).execute()
                    supabase.table("lojas").delete().eq("id", id_lj).execute()
                    st.toast(f"Loja {loja_alvo['nome_loja']} removida!", icon="🗑️")
                    st.rerun()

            with st.form(f"form_sa_editar_loja_{id_lj}"):
                e1, e2, e3, e4 = st.columns([2.4, 1.4, 1.4, 1.8])
                ed_nome_lj = e1.text_input("Nome da Loja *", value=loja_alvo["nome_loja"])
                ed_cod_lj = e2.text_input("Código de Acesso *", value=str(loja_alvo.get("codigo_loja") or loja_alvo["id"]))
                ed_senha_lj = e3.text_input(
                    "Nova Senha Admin (opcional)",
                    value="",
                    type="password",
                    placeholder="Em branco mantém a atual",
                )
                ed_tg_lj = e4.text_input("Telegram Chat ID", value=str(loja_alvo.get("telegram_chat_id") or ""))

                e5, e6, e7, e8 = st.columns([2.0, 1.4, 1.4, 1.6])
                opcoes_rede_vinculo = {"Sem Rede (Loja Avulsa)": None}
                for rd in todas_redes:
                    opcoes_rede_vinculo[f"{rd['nome_rede']} (ID {rd['id']})"] = rd["id"]
                rede_atual_id = loja_alvo.get("rede_id")
                idx_rede_atual = 0
                for idx_r, val_r in enumerate(opcoes_rede_vinculo.values()):
                    if val_r == rede_atual_id:
                        idx_rede_atual = idx_r
                        break
                ed_rede_lbl = e5.selectbox("Rede / Matriz vinculada", list(opcoes_rede_vinculo.keys()), index=idx_rede_atual)

                planos_lista = ["Essencial", "Pro", "Enterprise"]
                plano_atual_lj = loja_alvo.get("plano") if loja_alvo.get("plano") in planos_lista else "Pro"
                ed_plano_lj = e6.selectbox("Plano", planos_lista, index=planos_lista.index(plano_atual_lj))
                ed_valor_lj = e7.number_input("Mensalidade (R$)", min_value=0.0, value=float(loja_alvo.get("valor_mensal") or 99.90), step=10.0, format="%.2f")

                venc_padrao_ed = date.today() + timedelta(days=30)
                if loja_alvo.get("vencimento_assinatura"):
                    try:
                        venc_padrao_ed = datetime.strptime(str(loja_alvo["vencimento_assinatura"])[:10], "%Y-%m-%d").date()
                    except Exception:
                        pass
                ed_venc_lj = e8.date_input("Vencimento Assinatura", value=venc_padrao_ed)

                if st.form_submit_button("💾 Salvar Alterações da Loja", type="primary"):
                    if ed_nome_lj.strip() and ed_cod_lj.strip():
                        payload_up = {
                            "nome_loja": ed_nome_lj.strip(),
                            "codigo_loja": ed_cod_lj.strip(),
                            "telegram_chat_id": ed_tg_lj.strip() or None,
                            "rede_id": opcoes_rede_vinculo[ed_rede_lbl],
                            "plano": ed_plano_lj,
                            "valor_mensal": float(ed_valor_lj),
                            "vencimento_assinatura": ed_venc_lj.strftime("%Y-%m-%d"),
                        }
                        if ed_senha_lj.strip():
                            payload_up["senha"] = gerar_hash_senha(ed_senha_lj.strip())

                        ok_up, aviso_up = _executar_update_com_fallback_saas(
                            "lojas",
                            id_lj,
                            payload_up,
                            ["plano", "valor_mensal", "vencimento_assinatura"],
                        )
                        if ok_up:
                            st.success("Dados da loja atualizados!")
                            if aviso_up:
                                st.warning(aviso_up)
                            st.rerun()
                        else:
                            st.error(aviso_up)
                    else:
                        st.error("Nome e Código de Acesso são obrigatórios.")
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

            r_ren, r_tog, r_ent = st.columns(3)
            if r_ren.button("💳 Renovar Rede +30 Dias", key=f"sa_ren_rd_{id_rd}", use_container_width=True, type="primary"):
                venc_r_raw = rede_alvo.get("vencimento_assinatura")
                base_r = date.today()
                if venc_r_raw:
                    try:
                        d_ex_r = datetime.strptime(str(venc_r_raw)[:10], "%Y-%m-%d").date()
                        if d_ex_r > base_r:
                            base_r = d_ex_r
                    except Exception:
                        pass
                novo_venc_r = (base_r + timedelta(days=30)).strftime("%Y-%m-%d")
                ok_up, aviso_up = _executar_update_com_fallback_saas(
                    "redes",
                    id_rd,
                    {"ativo": True, "vencimento_assinatura": novo_venc_r},
                    ["vencimento_assinatura"],
                )
                if ok_up:
                    st.toast(f"Assinatura da rede {rede_alvo['nome_rede']} renovada até {novo_venc_r}!", icon="💳")
                    if aviso_up:
                        st.warning(aviso_up)
                    st.rerun()
                else:
                    st.error(aviso_up)

            ativo_rd_atual = bool(rede_alvo.get("ativo", True))
            lbl_tog_rd = "⏸️ Suspender Rede" if ativo_rd_atual else "▶️ Reativar Rede"
            if r_tog.button(lbl_tog_rd, key=f"sa_tog_rd_{id_rd}", use_container_width=True):
                supabase.table("redes").update({"ativo": not ativo_rd_atual}).eq("id", id_rd).execute()
                st.toast(f"Status da rede {rede_alvo['nome_rede']} alterado!", icon="✅")
                st.rerun()

            filiais_da_rede = [f for f in todas_lojas if f.get("rede_id") == id_rd and f.get("ativo", True)]
            if r_ent.button("🏢 Abrir Painel da Matriz", key=f"sa_ent_rd_{id_rd}", disabled=not filiais_da_rede,
                            use_container_width=True):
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
                rc1, rc2, rc3 = st.columns([2.5, 1.5, 1.5])
                ed_nome_rd = rc1.text_input("Nome da Rede *", value=rede_alvo["nome_rede"])
                ed_cod_rd = rc2.text_input("Código da Rede *",
                                           value=str(rede_alvo.get("codigo_rede") or rede_alvo["id"]))
                ed_senha_rd = rc3.text_input("Senha da Matriz *", value=str(rede_alvo.get("senha_matriz") or ""))

                rc4, rc5, rc6 = st.columns([2, 1.5, 1.5])
                ed_plano_rd = rc4.text_input("Plano", value=str(rede_alvo.get("plano") or "Enterprise Rede"))
                ed_valor_rd = rc5.number_input("Mensalidade Rede (R$)", min_value=0.0,
                                               value=float(rede_alvo.get("valor_mensal") or 299.90), step=25.0,
                                               format="%.2f")
                venc_r_ed = date.today() + timedelta(days=30)
                if rede_alvo.get("vencimento_assinatura"):
                    try:
                        venc_r_ed = datetime.strptime(str(rede_alvo["vencimento_assinatura"])[:10], "%Y-%m-%d").date()
                    except Exception:
                        pass
                ed_venc_rd = rc6.date_input("Vencimento Rede", value=venc_r_ed)

                if st.form_submit_button("💾 Salvar Alterações da Rede", type="primary"):
                    if ed_nome_rd.strip() and ed_cod_rd.strip() and ed_senha_rd.strip():
                        senha_edit_rd = ed_senha_rd.strip()
                        if senha_edit_rd != str(rede_alvo.get("senha_matriz") or "").strip():
                            senha_edit_rd = gerar_hash_senha(senha_edit_rd)

                        payload_rd = {
                            "nome_rede": ed_nome_rd.strip(),
                            "codigo_rede": ed_cod_rd.strip(),
                            "senha_matriz": senha_edit_rd,
                            "plano": ed_plano_rd.strip() or "Enterprise Rede",
                            "valor_mensal": float(ed_valor_rd),
                            "vencimento_assinatura": ed_venc_rd.strftime("%Y-%m-%d"),
                        }
                        ok_up, aviso_up = _executar_update_com_fallback_saas(
                            "redes",
                            id_rd,
                            payload_rd,
                            ["plano", "valor_mensal", "vencimento_assinatura"],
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
        col_novo_lj, col_novo_rd = st.columns(2)

        with col_novo_lj:
            st.subheader("🏪 Nova Loja / Filial")
            with st.form("form_sa_nova_loja"):
                nl_nome = st.text_input("Nome do Mercado / Loja *", placeholder="Ex: Supermercado Bom Preço")
                nl_cod = st.text_input("Código de Login da Loja *", placeholder="Ex: bompreco")
                nl_senha = st.text_input("Senha Admin da Loja *", type="password", placeholder="Mínimo 6 caracteres")
                nl_tg = st.text_input("Chat ID Telegram (opcional)", placeholder="Ex: -100123456789")

                opcoes_rd_novo = {"Sem Rede (Loja Avulsa)": None}
                for rd in todas_redes:
                    opcoes_rd_novo[f"{rd['nome_rede']} (ID {rd['id']})"] = rd["id"]
                nl_rede_lbl = st.selectbox("Vincular a uma Rede (opcional):", list(opcoes_rd_novo.keys()))

                c_pl, c_vl, c_vc = st.columns(3)
                nl_plano = c_pl.selectbox("Plano", ["Essencial", "Pro", "Enterprise"], index=1)
                nl_valor = c_vl.number_input("Mensalidade (R$)", min_value=0.0, value=99.90, step=10.0, format="%.2f")
                nl_venc = c_vc.date_input("1º Vencimento", value=date.today() + timedelta(days=30))

                if st.form_submit_button("➕ Criar Loja Agora", type="primary", use_container_width=True):
                    if nl_nome.strip() and nl_cod.strip() and nl_senha.strip():
                        if len(nl_senha.strip()) < 6:
                            st.error("Use uma senha com pelo menos 6 caracteres.")
                            st.stop()
                        novo_payload_lj = {
                            "nome_loja": nl_nome.strip(),
                            "codigo_loja": nl_cod.strip(),
                            "senha": gerar_hash_senha(nl_senha.strip()),
                            "telegram_chat_id": nl_tg.strip() or None,
                            "rede_id": opcoes_rd_novo[nl_rede_lbl],
                            "ativo": True,
                            "plano": nl_plano,
                            "valor_mensal": float(nl_valor),
                            "vencimento_assinatura": nl_venc.strftime("%Y-%m-%d"),
                        }
                        ok_ins, aviso_ins = _executar_insert_com_fallback_saas(
                            "lojas",
                            novo_payload_lj,
                            ["plano", "valor_mensal", "vencimento_assinatura"],
                        )
                        if ok_ins:
                            st.success(f"Loja '{nl_nome}' criada com sucesso! Login: `{nl_cod}`")
                            if aviso_ins:
                                st.warning(aviso_ins)
                            st.rerun()
                        else:
                            st.error(f"Erro ao criar loja: {aviso_ins}")
                    else:
                        st.error("Preencha Nome, Código de Login e Senha.")

        with col_novo_rd:
            st.subheader("🏢 Nova Rede / Matriz")
            with st.form("form_sa_nova_rede"):
                nr_nome = st.text_input("Nome da Rede *", placeholder="Ex: Grupo SuperCenter")
                nr_cod = st.text_input("Código de Login da Rede *", placeholder="Ex: supercenter")
                nr_senha = st.text_input("Senha da Matriz *", placeholder="Ex: matriz2026")

                r_pl, r_vl, r_vc = st.columns(3)
                nr_plano = r_pl.text_input("Plano", value="Enterprise Rede")
                nr_valor = r_vl.number_input("Mensalidade (R$)", min_value=0.0, value=299.90, step=25.0, format="%.2f")
                nr_venc = r_vc.date_input("1º Vencimento", value=date.today() + timedelta(days=30), key="nr_venc_dt")

                if st.form_submit_button("➕ Criar Rede Agora", type="primary", use_container_width=True):
                    if nr_nome.strip() and nr_cod.strip() and nr_senha.strip():
                        novo_payload_rd = {
                            "nome_rede": nr_nome.strip(),
                            "codigo_rede": nr_cod.strip(),
                            "senha_matriz": gerar_hash_senha(nr_senha.strip()),
                            "ativo": True,
                            "plano": nr_plano.strip() or "Enterprise Rede",
                            "valor_mensal": float(nr_valor),
                            "vencimento_assinatura": nr_venc.strftime("%Y-%m-%d"),
                        }
                        ok_ins, aviso_ins = _executar_insert_com_fallback_saas(
                            "redes",
                            novo_payload_rd,
                            ["plano", "valor_mensal", "vencimento_assinatura"],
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

if not verificar_login():
    st.stop()

sessao_atual = st.session_state["sessao_vp"]

if sessao_atual.get("tipo", sessao_atual.get("modo")) == "super_admin":
    renderizar_painel_super_admin(sessao_atual)
    st.stop()

# ==============================================================================
# VISÃO CONSOLIDADA DA REDE (MATRIZ + FILIAIS)
# ==============================================================================
def renderizar_painel_rede(sessao):
    rede = sessao["rede"]
    filiais = sessao["filiais"]
    hoje = date.today()
    tem_retorno_sa = "retorno_super_admin" in sessao and sessao["retorno_super_admin"] is not None

    if tem_retorno_sa:
        col_t, col_voltar_sa, col_s = st.columns([4.4, 1.5, 1])
        if col_voltar_sa.button("👑 Super-Admin", use_container_width=True):
            st.session_state["sessao_vp"] = sessao["retorno_super_admin"]
            st.rerun()
    else:
        col_t, col_s = st.columns([6, 1])

    with col_t:
        st.markdown(
            f"""
                <div class="vp-header" translate="no" style="margin-bottom: 12px;">
                    <div>
                        <div style="font-size: 2rem; font-weight: 800; line-height: 1.15; letter-spacing: -0.02em; margin-bottom: 6px;">
                            <span style="color: #FFFFFF !important;">Validade</span><span style="color: #7C3AED !important;">Pro</span>
                        </div>
                        <p class="vp-header-sub">
                            🏢 <b>{rede['nome_rede']}</b> • Painel Executivo Multi-Loja • <b>{len(filiais)}</b> filial(is) conectada(s)
                        </p>
                    </div>
                    <div class="vp-header-badge">● Sistema Online</div>
                </div>
                """,
            unsafe_allow_html=True,
        )

    with col_s:
        st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
        if st.button("Sair 🔒", use_container_width=True, key="sair_rede"):
            st.session_state["sessao_vp"] = None
            st.query_params.clear()
            st.rerun()

    ids_filiais = [f["id"] for f in filiais]
    mapa_nomes_filiais = {f["id"]: f["nome_loja"] for f in filiais}

    res_prods = supabase.table("produtos").select("*").in_("loja_id", ids_filiais).execute()
    todos_produtos = res_prods.data or []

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
    c_filt1, c_filt2 = st.columns([2.2, 1.8])
    escopo_selecionado = c_filt1.selectbox("Visualizar indicadores de:", opcoes_escopo)
    periodo_selecionado = c_filt2.selectbox(
        "Período das movimentações (baixas/recuperação):",
        ["Todo o Histórico", "Este Mês", "Últimos 30 dias", "Últimos 7 dias", "Hoje"],
        index=1,
        key="sel_periodo_rede",
    )

    if escopo_selecionado == "🌐 Toda a Rede (Consolidado)":
        ids_filtro = set(ids_filiais)
    else:
        idx_f = opcoes_escopo.index(escopo_selecionado) - 1
        ids_filtro = {filiais[idx_f]["id"]}

    prods_filtrados = [p for p in todos_produtos if p["loja_id"] in ids_filtro]

    def _dentro_do_periodo(registro_aud):
        if periodo_selecionado == "Todo o Histórico":
            return True
        criado = registro_aud.get("criado_em")
        if not criado:
            return False
        try:
            dt_reg = pd.to_datetime(criado)
            if dt_reg.tzinfo is not None:
                dt_reg = dt_reg.tz_convert("America/Sao_Paulo").date()
            else:
                dt_reg = dt_reg.date()
        except Exception:
            return False

        if periodo_selecionado == "Hoje":
            return dt_reg == hoje
        if periodo_selecionado == "Últimos 7 dias":
            return (hoje - dt_reg).days <= 7
        if periodo_selecionado == "Últimos 30 dias":
            return (hoje - dt_reg).days <= 30
        if periodo_selecionado == "Este Mês":
            return dt_reg.year == hoje.year and dt_reg.month == hoje.month
        return True

    aud_periodo = [a for a in todas_auditorias if _dentro_do_periodo(a)]
    aud_filtradas = [a for a in aud_periodo if a["loja_id"] in ids_filtro]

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
        d_val = datetime.strptime(p["validade"], "%Y-%m-%d").date()
        dias = (d_val - hoje).days
        custo = float(p.get("preco_custo") or 0)
        qtd = int(p["quantidade"])
        val_lote = custo * qtd
        eh_avariado, lote_exib = extrair_info_lote(p.get("lote"))
        setor_item = str(p.get("setor") or "Geral").strip() or "Geral"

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
                st_txt = "🟠 URGENTE (≤7d)"
            elif dias <= 30:
                atencao += 1
                risco_30d += val_lote
                st_txt = "🟡 ATENÇÃO (≤30d)"
            else:
                st_txt = None

            if st_txt is not None:
                linhas_criticas_rede.append({
                    "Status": st_txt,
                    "Filial": mapa_nomes_filiais.get(fid, f"ID {fid}"),
                    "Setor": setor_item,
                    "Produto": p.get("nome", ""),
                    "Lote": lote_exib,
                    "Qtd": qtd,
                    "Validade": d_val.strftime("%d/%m/%Y"),
                    "Dias Restantes": dias,
                    "Total Risco (R$)": round(val_lote, 2),
                })

        # Soma as movimentações (Prejuízo Evitado e Perda/Avaria) do período selecionado
    evitado_rede_total = 0.0
    perda_rede_total = 0.0

    for a in aud_periodo:
        if str(a.get("acao") or "") != "BAIXA":
            continue
        fid_a = a.get("loja_id")
        if fid_a not in resumo_por_filial:
            continue
        motivo_a = str(a.get("motivo") or "")
        valor_a = float(a.get("valor_total") or 0.0)

        if "Promoção" in motivo_a:
            resumo_por_filial[fid_a]["Prejuízo Evitado (R$)"] += valor_a
            if fid_a in ids_filtro:
                evitado_rede_total += valor_a
        elif "Perda" in motivo_a or "Avaria" in motivo_a or "Vencido" in motivo_a or "Descarte" in motivo_a:
            resumo_por_filial[fid_a]["Perda Descarte (R$)"] += valor_a
            if fid_a in ids_filtro:
                perda_rede_total += valor_a

    # KPIs executivos no topo do Painel da Rede
    kr1, kr2, kr3, kr4, kr5 = st.columns(5)
    kr1.metric("📦 Lotes Ativos", total_lotes)
    kr2.metric("🔴 Vencidos", vencidos)
    kr3.metric("🟠 Urgentes / Avariados", urgentes)
    kr4.metric("⚠️ Risco ≤30d (R$)", fmt_brl(risco_30d))
    kr5.metric(
        "🛡️ Prejuízo Evitado",
        fmt_brl(evitado_rede_total),
        delta=f"Perdas: {fmt_brl(perda_rede_total)}" if perda_rede_total > 0 else "Sem perdas",
        delta_color="off",
    )

    st.divider()
    st.subheader("🏆 Ranking de Lojas — Desempenho da Rede")
    lista_ranking = []
    for fid, info in resumo_por_filial.items():
        mov_critica = info["Prejuízo Evitado (R$)"] + info["Perda Descarte (R$)"]
        eficiencia = (info["Prejuízo Evitado (R$)"] / mov_critica * 100.0) if mov_critica > 0 else 0.0
        item_rank = dict(info)
        item_rank["Eficiência (%)"] = round(eficiencia, 1)
        lista_ranking.append(item_rank)

    df_rank = pd.DataFrame(lista_ranking).sort_values(
        by=["Eficiência (%)", "Prejuízo Evitado (R$)"],
        ascending=[False, False],
    ).reset_index(drop=True)
    df_rank.insert(
        0,
        "Pos.",
        [
            "🥇 1º" if i == 0 else ("🥈 2º" if i == 1 else ("🥉 3º" if i == 2 else f"{i + 1}º"))
            for i in range(len(df_rank))
        ],
    )

    if not df_rank.empty:
        campea = df_rank.iloc[0]
        alerta = df_rank.iloc[-1]
        c_camp, c_alerta = st.columns(2)

        with c_camp:
            st.markdown(
                f"""
                        <div style="background:rgba(16,185,129,0.12); border:1px solid #10B981; border-left:5px solid #10B981;
                                    border-radius:10px; padding:12px 16px; margin-bottom:10px;">
                            <div style="color:#10B981; font-size:0.78rem; font-weight:700; text-transform:uppercase;">🏆 Loja Campeã</div>
                            <div style="color:#F9FAFB; font-size:1.15rem; font-weight:800; margin-top:2px;">{campea['Filial']}</div>
                            <div style="color:#D1D5DB; font-size:0.84rem; margin-top:4px;">
                                Eficiência: <b>{campea['Eficiência (%)']:.1f}%</b> •
                                Evitado: <b>{fmt_brl(campea['Prejuízo Evitado (R$)'])}</b>
                            </div>
                        </div>
                        """,
                unsafe_allow_html=True,
            )

        with c_alerta:
            if len(df_rank) > 1:
                st.markdown(
                    f"""
                            <div style="background:rgba(239,68,68,0.12); border:1px solid #EF4444; border-left:5px solid #EF4444;
                                        border-radius:10px; padding:12px 16px; margin-bottom:10px;">
                                <div style="color:#EF4444; font-size:0.78rem; font-weight:700; text-transform:uppercase;">🚨 Loja em Alerta</div>
                                <div style="color:#F9FAFB; font-size:1.15rem; font-weight:800; margin-top:2px;">{alerta['Filial']}</div>
                                <div style="color:#D1D5DB; font-size:0.84rem; margin-top:4px;">
                                    Perda: <b>{fmt_brl(alerta['Perda Descarte (R$)'])}</b> •
                                    Risco ≤30d: <b>{fmt_brl(alerta['Risco ≤30d (R$)'])}</b>
                                </div>
                            </div>
                            """,
                    unsafe_allow_html=True,
                )

    st.dataframe(
        df_rank,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Pos.": st.column_config.TextColumn("Pos.", width="small"),
            "Risco ≤30d (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
            "Prejuízo Evitado (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
            "Perda Descarte (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
            "Eficiência (%)": st.column_config.ProgressColumn(min_value=0, max_value=100, format="%.1f%%"),
        },
    )

    st.divider()
    st.subheader("📊 Comparativo Gráfico entre Filiais — Prejuízo Evitado vs. Perda")
    st.caption(
        "Bata o olho para identificar quais unidades estão recuperando mais em promoção e quais estão com a barra de perda mais alta.")

    if not df_rank.empty:


        df_comp_filiais = df_rank[["Filial", "Prejuízo Evitado (R$)", "Perda Descarte (R$)"]].copy()
        df_comp_long = df_comp_filiais.melt(
            id_vars=["Filial"],
            value_vars=["Prejuízo Evitado (R$)", "Perda Descarte (R$)"],
            var_name="Tipo",
            value_name="Valor",
        )
        df_comp_long["Tipo"] = df_comp_long["Tipo"].replace({
            "Prejuízo Evitado (R$)": "Prejuízo Evitado",
            "Perda Descarte (R$)": "Perda / Avaria",
        })
        df_comp_long["Valor_Txt"] = df_comp_long["Valor"].apply(
            lambda v: f"R$ {v:,.0f}".replace(",", ".") if v > 0 else ""
        )

        if df_comp_long["Valor"].sum() > 0:
            escala_filiais = alt.Scale(
                domain=["Prejuízo Evitado", "Perda / Avaria"],
                range=["#10B981", "#EF4444"],
            )

            barras_filiais = (
                alt.Chart(df_comp_long)
                .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, size=36)
                .encode(
                    x=alt.X("Filial:N", title=None, axis=alt.Axis(labelAngle=0, labelColor="#D1D5DB")),
                    xOffset="Tipo:N",
                    y=alt.Y(
                        "Valor:Q",
                        title=None,
                        axis=alt.Axis(
                            labelExpr="'R$ ' + format(datum.value, ',.0f')",
                            labelColor="#9CA3AF",
                            gridColor="#2A2F45",
                        ),
                    ),
                    color=alt.Color(
                        "Tipo:N",
                        scale=escala_filiais,
                        legend=alt.Legend(title=None, orient="bottom", labelColor="#E5E7EB"),
                    ),
                    tooltip=[
                        alt.Tooltip("Filial:N", title="Filial"),
                        alt.Tooltip("Tipo:N", title="Categoria"),
                        alt.Tooltip("Valor:Q", title="Valor (R$)", format=",.2f"),
                    ],
                )
            )

            textos_filiais = (
                alt.Chart(df_comp_long)
                .mark_text(dy=-8, fontSize=11, fontWeight="bold", color="#F9FAFB")
                .encode(
                    x=alt.X("Filial:N"),
                    xOffset="Tipo:N",
                    y=alt.Y("Valor:Q"),
                    text="Valor_Txt:N",
                )
            )

            chart_filiais = (
                (barras_filiais + textos_filiais)
                .properties(height=320)
                .configure_view(strokeOpacity=0)
                .configure(background="transparent")
            )
            st.altair_chart(chart_filiais, use_container_width=True)
        else:
            st.info(
                "Ainda não há baixas registradas (promoção ou perda) nas filiais para exibir o gráfico comparativo."
            )

    with st.expander("🔑 Acessar Operação de uma Filial Específica"):
        col_f1, col_f2 = st.columns([3, 1])
        mapa_filiais_obj = {f"{f['nome_loja']} (Cód: {f.get('codigo_loja') or f['id']})": f for f in filiais}
        filial_escolhida_label = col_f1.selectbox("Escolha a filial para abrir o painel operacional:", list(mapa_filiais_obj.keys()))
        if col_f2.button("Abrir Filial ➡️", use_container_width=True, type="primary"):
            f_obj = mapa_filiais_obj[filial_escolhida_label]
            st.session_state["sessao_vp"] = {
                "tipo": "loja",
                "loja": f_obj,
                "usuario": {
                    "id": None,
                    "nome": f"Diretoria ({rede['nome_rede']})",
                    "cargo": "admin",
                },
                "codigo_loja": str(f_obj.get("codigo_loja") or f_obj["id"]),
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

    st.divider()
    st.subheader("🔄 Alertas de Transferência entre Lojas (Estoque Parado)")
    st.caption(
        "Produtos críticos (≤ 30 dias ou avariados) presentes em **2+ lojas** ou com **maior risco financeiro** na rede para remanejamento antes de virar desconto ou perda."
    )

    if linhas_criticas_rede:
        df_crit_transf = pd.DataFrame(linhas_criticas_rede)
        df_crit_transf["Produto_Key"] = df_crit_transf["Produto"].astype(str).str.strip().str.upper()

        agrupado_transf = (
            df_crit_transf.groupby("Produto_Key", as_index=False)
            .agg(
                Produto=("Produto", "first"),
                Qtd_Lojas=("Filial", "nunique"),
                Lojas=("Filial", lambda s: ", ".join(sorted(set(s)))),
                Qtd_Total=("Qtd", "sum"),
                Risco_Total=("Total Risco (R$)", "sum"),
                Menor_Prazo=("Dias Restantes", "min"),
            )
        )

        # Prioriza produtos em 2+ lojas e, depois, os de maior risco financeiro
        df_em_multiplas = agrupado_transf[agrupado_transf["Qtd_Lojas"] >= 2].sort_values(
            by=["Qtd_Lojas", "Risco_Total"], ascending=[False, False]
        )
        df_maior_risco = agrupado_transf.sort_values(
            by=["Risco_Total", "Menor_Prazo"], ascending=[False, True]
        ).head(5)

        c_t1, c_t2 = st.columns(2)

        with c_t1:
            st.markdown(
                f"""
                    <div style="background:rgba(245,158,11,0.12); border:1px solid #F59E0B; border-left:5px solid #F59E0B;
                                border-radius:10px; padding:12px 16px; margin-bottom:10px;">
                        <div style="color:#F59E0B; font-size:0.78rem; font-weight:700; text-transform:uppercase;">
                            🏬 Críticos em 2+ Lojas
                        </div>
                        <div style="color:#F9FAFB; font-size:1.35rem; font-weight:800; margin-top:2px;">
                            {len(df_em_multiplas)} produto(s)
                        </div>
                        <div style="color:#D1D5DB; font-size:0.82rem; margin-top:2px;">
                            Oportunidade de consolidar ou remanejar entre filiais
                        </div>
                    </div>
                    """,
                unsafe_allow_html=True,
            )

        with c_t2:
            top_risco_val = float(df_maior_risco["Risco_Total"].iloc[0]) if not df_maior_risco.empty else 0.0
            top_risco_nome = str(df_maior_risco["Produto"].iloc[0]) if not df_maior_risco.empty else "—"
            st.markdown(
                f"""
                    <div style="background:rgba(124,58,237,0.12); border:1px solid #7C3AED; border-left:5px solid #7C3AED;
                                border-radius:10px; padding:12px 16px; margin-bottom:10px;">
                        <div style="color:#A78BFA; font-size:0.78rem; font-weight:700; text-transform:uppercase;">
                            🔥 Maior Risco Individual na Rede
                        </div>
                        <div style="color:#F9FAFB; font-size:1.05rem; font-weight:800; margin-top:2px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;">
                            {top_risco_nome}
                        </div>
                        <div style="color:#D1D5DB; font-size:0.82rem; margin-top:2px;">
                            Risco total: <b>{fmt_brl(top_risco_val)}</b>
                        </div>
                    </div>
                    """,
                unsafe_allow_html=True,
            )

        df_exibir_transf = (df_em_multiplas if not df_em_multiplas.empty else df_maior_risco)[
            ["Produto", "Qtd_Lojas", "Lojas", "Qtd_Total", "Risco_Total", "Menor_Prazo"]
        ].rename(
            columns={
                "Qtd_Lojas": "Nº Lojas",
                "Lojas": "Filiais com o Item",
                "Qtd_Total": "Qtd Total",
                "Risco_Total": "Risco (R$)",
                "Menor_Prazo": "Menor Prazo (d)",
            }
        )

        st.dataframe(
            df_exibir_transf,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Risco (R$)": st.column_config.NumberColumn(format="R$ %.2f"),
            },
        )
    else:
        st.success("Nenhum produto crítico para transferência entre lojas no momento!")

    st.divider()
    st.subheader("🕵️ Auditoria de Uso — Última Movimentação & Ronda PVPS")
    st.caption(
        "Acompanhe quais filiais estão utilizando o sistema no dia a dia e quais precisam de cobrança da diretoria.")

    linhas_aud_uso = []
    for f in filiais:
        fid = f["id"]
        nome_f = f["nome_loja"]

        movs_filial = [a for a in todas_auditorias if a["loja_id"] == fid]
        rondas_filial = [a for a in movs_filial if str(a.get("acao") or "") == "CONFERENCIA_PVPS"]

        ultima_mov = movs_filial[0] if movs_filial else None
        ultima_ronda = rondas_filial[0] if rondas_filial else None

        def _fmt_dt_e_dias(reg):
            if not reg or not reg.get("criado_em"):
                return "—", None
            try:
                ts = pd.to_datetime(reg["criado_em"])
                if ts.tzinfo is not None:
                    ts = ts.tz_convert("America/Sao_Paulo")
                dias_atras = (hoje - ts.date()).days
                return ts.strftime("%d/%m/%Y %H:%M"), dias_atras
            except Exception:
                return "—", None

        dt_mov_str, dias_mov = _fmt_dt_e_dias(ultima_mov)
        dt_ronda_str, dias_ronda = _fmt_dt_e_dias(ultima_ronda)

        ref_dias = dias_ronda if dias_ronda is not None else dias_mov
        if ref_dias is None:
            status_uso = "🔴 Sem registros"
        elif ref_dias == 0:
            status_uso = "🟢 Ativa hoje"
        elif ref_dias == 1:
            status_uso = "🟡 Sem ronda há 1 dia"
        elif ref_dias <= 3:
            status_uso = f"🟡 Sem ronda há {ref_dias} dias"
        else:
            status_uso = f"🔴 Parada há {ref_dias} dias"

        linhas_aud_uso.append({
            "Filial": nome_f,
            "Status de Uso": status_uso,
            "Última Ronda PVPS": dt_ronda_str,
            "Responsável (Ronda)": (ultima_ronda.get("usuario_nome") or "—") if ultima_ronda else "—",
            "Última Movimentação": dt_mov_str,
            "Ação": (ultima_mov.get("acao") or "—") if ultima_mov else "—",
        })

    if linhas_aud_uso:
        df_aud_uso = pd.DataFrame(linhas_aud_uso)
        st.dataframe(df_aud_uso, use_container_width=True, hide_index=True)
    else:
        st.info("Nenhuma filial conectada para auditoria de uso.")

if sessao_atual["tipo"] == "rede":
    renderizar_painel_rede(sessao_atual)
    st.stop()

# ==============================================================================
# PAINEL OPERACIONAL DA LOJA (ADMIN / GERENTE / REPOSITOR)
# ==============================================================================
loja = sessao_atual["loja"]
LOJA_ID = loja["id"]

# Garante que 'usuario' exista como dict antes de ler o cargo
usuario = sessao_atual.get("usuario")
if not isinstance(usuario, dict) or not usuario.get("cargo"):
    u_sessao = st.session_state.get("usuario")
    if isinstance(u_sessao, dict) and u_sessao.get("cargo"):
        usuario = u_sessao
    else:
        usuario = {
            "nome": str(sessao_atual.get("nome") or "Usuário"),
            "cargo": "repositor",
        }
    sessao_atual["usuario"] = usuario
    st.session_state["sessao_vp"] = sessao_atual

CARGO = str(usuario.get("cargo") or "repositor").strip().lower()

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

def resolver_setor_escolhido(setor_sel, setor_custom):
    if setor_sel == "Outro (digitar corredor...)":
        limpo = str(setor_custom or "").strip()
        return limpo if limpo else "Geral"
    limpo = str(setor_sel or "").strip()
    return limpo if limpo else "Geral"

# --- 2. AUDITORIA DE MOVIMENTAÇÕES & CONFERÊNCIA PVPS ---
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

def registrar_conferencia_pvps(dados_item, acao_gondola, observacao=""):
    lote_id = int(dados_item["ID"])
    setor_txt = dados_item.get("Setor") or "Geral"
    detalhes = f"LOTE_ID:{lote_id} | Setor: {setor_txt} | Ação: {acao_gondola}"
    if str(observacao or "").strip():
        detalhes += f" | Obs: {observacao.strip()}"

    registrar_auditoria(
        acao="CONFERENCIA_PVPS",
        produto_nome=dados_item["Produto"],
        lote=dados_item["Lote"],
        quantidade=int(dados_item["Qtd"]),
        valor_total=0.0,
        motivo=f"Conferido na gôndola ({setor_txt})",
        detalhes=detalhes,
    )

def obter_conferencias_hoje(logs, data_hoje):
    conferidos_por_id = {}
    for log in logs:
        if str(log.get("acao") or "") != "CONFERENCIA_PVPS":
            continue
        criado = log.get("criado_em")
        if not criado:
            continue
        try:
            ts = pd.to_datetime(criado)
            if ts.tzinfo is not None:
                ts = ts.tz_convert("America/Sao_Paulo")
            if ts.date() != data_hoje:
                continue
            hora_fmt = ts.strftime("%H:%M")
        except Exception:
            continue

        det = str(log.get("detalhes") or "")
        lote_id_encontrado = None
        for parte in det.split("|"):
            p_trim = parte.strip()
            if p_trim.startswith("LOTE_ID:"):
                val_id = p_trim.replace("LOTE_ID:", "").strip()
                if val_id.isdigit():
                    lote_id_encontrado = int(val_id)
                break

        if lote_id_encontrado is not None and lote_id_encontrado not in conferidos_por_id:
            conferidos_por_id[lote_id_encontrado] = {
                "usuario": log.get("usuario_nome") or "Equipe",
                "hora": hora_fmt,
                "detalhes": det,
            }
    return conferidos_por_id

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
    custo = max(0.0, float(custo_unit or 0.0))

    if preco_venda_cadastrado is not None and float(preco_venda_cadastrado) > 0:
        preco_base = float(preco_venda_cadastrado)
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
            f"🏷️ Sugerido {pct_sugerido}% OFF{tag_avaria} → {fmt_brl(preco_promo)} [piso custo]"
            if PODE_VER_CUSTOS
            else f"🏷️ Promoção sugerida{tag_avaria}: {fmt_brl(preco_promo)}"
        )
        pct_exibido = pct_sugerido
    else:
        pct_real = int(round(((preco_base - preco_promo) / preco_base) * 100)) if preco_base > 0 else pct_sugerido
        resumo = f"🏷️ {pct_real}% OFF{tag_avaria}: {fmt_brl(preco_base)} → {fmt_brl(preco_promo)}"
        pct_exibido = pct_real

    return {
        "resumo": resumo,
        "etiqueta": resumo,
        "desconto_pct": pct_exibido,
        "preco_de": preco_base,
        "preco_por": preco_promo,
    }

# --- 4. FUNÇÕES DO BANCO DE DADOS (ISOLADAS POR LOJA) ---
@st.cache_data(ttl=30, show_spinner=False)
def _listar_produtos_cache(loja_id):
    res = supabase.table("produtos").select("*").eq("loja_id", loja_id).execute()
    return res.data or []

def listar_produtos():
    return _listar_produtos_cache(LOJA_ID)

@st.cache_data(ttl=300, show_spinner=False)
def listar_catalogo_ean():
    try:
        res = supabase.table("catalogo_ean").select("*").execute()
        return res.data or []
    except Exception:
        return []



def buscar_imagem_fallback(nome_produto, ean=""):
    return ""

@st.cache_data(ttl=86400, show_spinner=False)
def _consultar_openfoodfacts_cache(ean: str):
    try:
        resp = requests.get(
            f"https://world.openfoodfacts.org/api/v2/product/{ean}.json",
            timeout=4,
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None


def buscar_produto_por_ean(ean, buscar_foto=True):
    ean = str(ean).strip()
    if not ean:
        return {"nome": "", "preco_custo": 0.0, "preco_venda": 0.0, "setor": "Geral", "imagem_url": ""}

    nome_achado = ""
    custo_achado = 0.0
    venda_achado = 0.0
    setor_achado = "Geral"
    imagem_achada = ""

    # 1. Busca nos produtos já cadastrados da loja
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
            nome_achado = row_loja.get("nome", "")
            custo_achado = float(row_loja.get("preco_custo") or 0.0)
            venda_achado = float(row_loja.get("preco_venda") or 0.0)
            setor_achado = str(row_loja.get("setor") or "Geral").strip() or "Geral"
            imagem_achada = row_loja.get("imagem_url") or row_loja.get("foto_url") or ""
    except Exception:
        pass

    # 2. Busca no catalogo_ean (Supabase)
    if not imagem_achada:
        try:
            res_cat = (
                supabase.table("catalogo_ean")
                .select("nome_produto, imagem_url")
                .eq("ean", ean)
                .limit(1)
                .execute()
            )
            if res_cat.data:
                if not nome_achado:
                    nome_achado = res_cat.data[0].get("nome_produto", "")
                imagem_achada = res_cat.data[0].get("imagem_url") or ""
        except Exception:
            pass

    # 3. Se já achou nome e imagem, retorna direto (instantâneo)
    if nome_achado and imagem_achada:
        return {
            "nome": nome_achado,
            "preco_custo": custo_achado,
            "preco_venda": venda_achado,
            "setor": setor_achado,
            "imagem_url": imagem_achada,
        }

    # 4. Tenta Open Food Facts com cache de 24h (não repete HTTP a cada clique)
    if not nome_achado or not imagem_achada:
        payload = _consultar_openfoodfacts_cache(ean)
        if payload and payload.get("status") == 1:
            prod = payload.get("product", {})
            if not nome_achado:
                nome = prod.get("product_name_pt") or prod.get("product_name") or ""
                marca = prod.get("brands", "")
                nome_achado = (
                    f"{nome} {marca}".strip()
                    if marca and marca.lower() not in nome.lower()
                    else nome.strip()
                )
            if not imagem_achada:
                imagem_achada = (
                    prod.get("image_front_small_url")
                    or prod.get("image_front_url")
                    or prod.get("image_url")
                    or ""
                )

    # 5. Fallback automático (SÓ roda se buscar_foto=True)
    if buscar_foto and nome_achado and not imagem_achada:
        imagem_achada = buscar_imagem_fallback(nome_achado, ean)

    # 6. Salva no catalogo_ean para os próximos bips já virem instantâneos
    if nome_achado:
        try:
            supabase.table("catalogo_ean").upsert({
                "ean": ean,
                "nome_produto": nome_achado,
                "imagem_url": imagem_achada,
            }).execute()
            listar_catalogo_ean.clear()
        except Exception:
            pass

    return {
        "nome": nome_achado,
        "preco_custo": custo_achado,
        "preco_venda": venda_achado,
        "setor": setor_achado,
        "imagem_url": imagem_achada,
    }

def on_ean_digitado_ou_bipado():
    ean_lido = str(st.session_state.get("cad_ean") or "").strip()
    if not ean_lido or ean_lido == st.session_state.get("ultimo_ean_buscado"):
        return

    st.session_state["ultimo_ean_buscado"] = ean_lido
    st.session_state["scanner_ativo"] = False
    info = buscar_produto_por_ean(ean_lido)
    if info["nome"]:
        st.session_state["cad_nome"] = info["nome"]
        if info["preco_custo"] > 0:
            st.session_state["cad_custo"] = info["preco_custo"]
        if info["preco_venda"] > 0:
            st.session_state["cad_venda"] = info["preco_venda"]
        setor_achado = info.get("setor") or "Geral"
        if setor_achado in SETORES_PADRAO:
            st.session_state["cad_setor_sel"] = setor_achado
            st.session_state["cad_setor_custom"] = ""
        else:
            st.session_state["cad_setor_sel"] = "Outro (digitar corredor...)"
            st.session_state["cad_setor_custom"] = setor_achado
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
        if info["preco_custo"] > 0:
            st.session_state["av_custo"] = info["preco_custo"]
        st.toast(f"Item identificado para avaria: {info['nome']}", icon="⚠️")
    else:
        st.toast("EAN lido! Informe o nome do produto avariado.", icon="ℹ️")

def on_consulta_gondola_alterada():
    termo = str(st.session_state.get("consulta_gondola_input") or "").strip()
    if termo:
        st.session_state["scanner_consulta_ativo"] = False

def abrir_no_consultador(codigo_alvo):
    st.session_state["consulta_gondola_input"] = str(codigo_alvo).strip()
    st.session_state["scanner_consulta_ativo"] = False
    st.session_state["forcar_abrir_consulta"] = True

def on_edit_ean_alterado():
    st.session_state["scanner_edit_ativo"] = False

def adicionar_produto(nome, lote, qtd, preco_custo, validade, ean="", preco_venda=None, avariado=False, setor="Geral"):
    ean_limpo = str(ean).strip() if ean else ""
    setor_limpo = str(setor or "Geral").strip() or "Geral"
    lote_db = montar_lote_db(lote, avariado=avariado)
    _, lote_exib = extrair_info_lote(lote_db)
    venda_val = float(preco_venda) if preco_venda is not None and float(preco_venda) > 0 else 0.0

    dados_insert = {
        "loja_id": LOJA_ID,
        "nome": nome.strip(),
        "setor": setor_limpo,
        "lote": lote_db,
        "quantidade": int(qtd),
        "preco_custo": float(preco_custo),
        "validade": validade.strftime("%Y-%m-%d"),
    }
    if ean_limpo:
        dados_insert["ean"] = ean_limpo
    if venda_val > 0:
        dados_insert["preco_venda"] = venda_val

    try:
        supabase.table("produtos").insert(dados_insert).execute()
    except Exception:
        dados_fallback = dict(dados_insert)
        dados_fallback.pop("setor", None)
        dados_fallback.pop("preco_venda", None)
        try:
            supabase.table("produtos").insert(dados_fallback).execute()
        except Exception:
            dados_fallback.pop("ean", None)
            supabase.table("produtos").insert(dados_fallback).execute()
    _listar_produtos_cache.clear()

    if ean_limpo:
        try:
            supabase.table("catalogo_ean").upsert({
                "ean": ean_limpo,
                "nome_produto": nome.strip()
            }).execute()
            listar_catalogo_ean.clear()
        except Exception:
            pass

    registrar_auditoria(
        acao="CADASTRO",
        produto_nome=nome.strip(),
        lote=lote_exib,
        quantidade=int(qtd),
        valor_total=float(preco_custo) * int(qtd),
        motivo="Cadastro de produto avariado (promoção)" if avariado else "Entrada manual / leitor ao vivo",
        detalhes=f"Setor: {setor_limpo} | EAN: {ean_limpo or '-'} | Venda: {venda_val:.2f} | Validade: {validade.strftime('%d/%m/%Y')}",
    )

def registrar_avaria_perda_direta(nome, qtd, preco_custo, tipo_avaria, observacao="", ean="", lote_existente=None):
    ean_limpo = str(ean).strip() if ean else ""
    qtd_int = max(1, int(qtd))
    custo_val = max(0.0, float(preco_custo or 0.0))

    if lote_existente is not None:
        if custo_val <= 0:
            custo_val = float(lote_existente["Custo Unit. (R$)"])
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
        if not nome:
            continue

        ean_limpo = str(reg.get("EAN") or "").strip()
        if ean_limpo.upper() in ("", "SEM GTIN", "NONE", "NAN"):
            ean_limpo = ""

        setor_reg = str(reg.get("Setor") or "Geral").strip() or "Geral"
        lote = str(reg.get("Lote") or "-").strip() or "-"
        qtd = max(1, int(float(reg.get("Qtd") or 1)))
        custo = max(0.0, float(reg.get("Custo Unit. (R$)") or 0.0))
        venda_raw = reg.get("Preço Venda (R$)")
        venda = float(venda_raw) if venda_raw is not None and str(venda_raw).strip() != "" else 0.0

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
            "setor": setor_reg,
            "lote": lote,
            "quantidade": qtd,
            "preco_custo": custo,
            "validade": val_str,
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
        _listar_produtos_cache.clear()
    except Exception:
        for item in registros_banco:
            item.pop("setor", None)
            item.pop("ean", None)
            item.pop("preco_venda", None)
        supabase.table("produtos").insert(registros_banco).execute()
        _listar_produtos_cache.clear()

    if catalogo_upsert:
        try:
            lista_cat = [{"ean": k, "nome_produto": v} for k, v in catalogo_upsert.items()]
            supabase.table("catalogo_ean").upsert(lista_cat).execute()
            listar_catalogo_ean.clear()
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
                    "Setor": classificar_setor_automatico(nome),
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
    col_setor = achar_col(["setor", "corredor", "secao", "seção", "categoria"])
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
        if not nome:
            continue

        setor_val = str(row[col_setor]).strip() if col_setor and pd.notna(row[col_setor]) else "Geral"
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

        try:
            venda_str = str(row[col_venda]).replace("R$", "").replace(",", ".").strip()
            venda = round(float(venda_str), 2) if col_venda and pd.notna(row[col_venda]) else 0.0
        except Exception:
            venda = 0.0

        validade = validade_padrao
        if col_val and pd.notna(row[col_val]):
            try:
                validade = pd.to_datetime(row[col_val], dayfirst=True).date()
            except Exception:
                pass

        linhas.append({
            "Importar": True,
            "Setor": setor_val or "Geral",
            "EAN": ean,
            "Produto": nome,
            "Lote": lote or "-",
            "Qtd": qtd,
            "Custo Unit. (R$)": custo,
            "Preço Venda (R$)": venda,
            "Validade": validade,
        })

    return pd.DataFrame(linhas)

def atualizar_produto(prod_id, nome, lote, qtd, preco_custo, validade, preco_venda=None, ean="", avariado=False, setor="Geral"):
    lote_db = montar_lote_db(lote, avariado=avariado)
    _, lote_exib = extrair_info_lote(lote_db)
    ean_limpo = str(ean).strip() if ean else ""
    setor_limpo = str(setor or "Geral").strip() or "Geral"
    venda_val = float(preco_venda) if preco_venda is not None and float(preco_venda) > 0 else 0.0
    dados_update = {
        "nome": nome.strip(),
        "setor": setor_limpo,
        "lote": lote_db,
        "quantidade": int(qtd),
        "preco_custo": float(preco_custo),
        "validade": validade.strftime("%Y-%m-%d"),
        "preco_venda": venda_val,
        "ean": ean_limpo if ean_limpo else None,
    }

    try:
        supabase.table("produtos").update(dados_update).eq("id", prod_id).eq("loja_id", LOJA_ID).execute()
    except Exception:
        dados_fallback = dict(dados_update)
        dados_fallback.pop("setor", None)
        dados_fallback.pop("preco_venda", None)
        try:
            supabase.table("produtos").update(dados_fallback).eq("id", prod_id).eq("loja_id", LOJA_ID).execute()
        except Exception:
            dados_fallback.pop("ean", None)
            supabase.table("produtos").update(dados_fallback).eq("id", prod_id).eq("loja_id", LOJA_ID).execute()

    _listar_produtos_cache.clear()

    if ean_limpo:
        try:
            supabase.table("catalogo_ean").upsert({
                "ean": ean_limpo,
                "nome_produto": nome.strip()
            }).execute()
            listar_catalogo_ean.clear()
        except Exception:
            pass

    registrar_auditoria(
        acao="EDICAO",
        produto_nome=nome.strip(),
        lote=lote_exib,
        quantidade=int(qtd),
        valor_total=float(preco_custo) * int(qtd),
        motivo="Alteração de cadastro (avariado)" if avariado else "Alteração de cadastro",
        detalhes=f"Setor: {setor_limpo} | EAN: {ean_limpo or '-'} | Venda: {venda_val:.2f} | Nova validade: {validade.strftime('%d/%m/%Y')}",
    )

def ler_vendas_pdv(arquivo):
    if arquivo.name.lower().endswith(".csv"):
        try:
            df_v = pd.read_csv(arquivo, sep=None, engine="python")
        except Exception:
            arquivo.seek(0)
            df_v = pd.read_csv(arquivo, sep=";")
    else:
        df_v = pd.read_excel(arquivo)

    cols_map = {str(c).strip().lower(): c for c in df_v.columns}

    def achar_col(possiveis):
        for p in possiveis:
            for k, orig in cols_map.items():
                if p in k:
                    return orig
        return None

    col_ean = achar_col(["ean", "gtin", "barra", "codigo", "código", "cod"])
    col_nome = achar_col(["produto", "nome", "descri"])
    col_qtd = achar_col(["qtd", "quant", "vendid", "saida", "saída"])

    if not col_qtd or (not col_ean and not col_nome):
        return pd.DataFrame()

    linhas = []
    for _, row in df_v.iterrows():
        ean_v = str(row[col_ean]).strip() if col_ean and pd.notna(row[col_ean]) else ""
        if ean_v.endswith(".0"):
            ean_v = ean_v[:-2]
        if ean_v.upper() in ("SEM GTIN", "NONE", "NAN"):
            ean_v = ""

        nome_v = str(row[col_nome]).strip() if col_nome and pd.notna(row[col_nome]) else ""
        try:
            qtd_v = int(round(float(str(row[col_qtd]).replace(",", ".").strip())))
        except Exception:
            qtd_v = 0

        if qtd_v > 0 and (ean_v or nome_v):
            linhas.append({
                "EAN": ean_v,
                "Produto": nome_v,
                "Qtd_Vendida": qtd_v,
            })

    return pd.DataFrame(linhas)


def abater_vendas_pdv_pvps(lista_vendas, dados_estoque):
    estoque_ord = sorted(dados_estoque, key=lambda x: x["Dias Restantes"])
    total_abatido = 0
    itens_processados = 0
    nao_encontrados = []

    for venda in lista_vendas:
        ean_v = str(venda.get("EAN") or "").strip()
        nome_v = str(venda.get("Produto") or "").strip().lower()
        restante = int(venda.get("Qtd_Vendida") or 0)
        if restante <= 0:
            continue

        achou = False
        for lote in estoque_ord:
            if restante <= 0 or int(lote["Qtd"]) <= 0:
                continue

            bate_ean = ean_v and str(lote.get("EAN") or "").strip() == ean_v
            bate_nome = (not ean_v) and nome_v and nome_v in str(lote.get("Produto") or "").lower()

            if bate_ean or bate_nome:
                achou = True
                baixa_agora = min(restante, int(lote["Qtd"]))
                motivo_pdv = (
                    "Vendido em Promoção (Prejuízo Evitado)"
                    if (lote["Dias Restantes"] <= 30 or lote["Avariado"])
                    else "Vendido (Preço Normal)"
                )
                dar_baixa_produto(
                    lote,
                    baixa_agora,
                    motivo_pdv,
                    f"Abatimento automático PDV (PVPS)",
                )
                lote["Qtd"] = int(lote["Qtd"]) - baixa_agora
                restante -= baixa_agora
                total_abatido += baixa_agora

        if achou:
            itens_processados += 1
        else:
            nao_encontrados.append(venda.get("Produto") or ean_v)

    return itens_processados, total_abatido, nao_encontrados

def dar_baixa_produto(dados_item, qtd_baixa, motivo_baixa, observacao=""):
    prod_id = int(dados_item["ID"])
    qtd_atual = int(dados_item["Qtd"])
    qtd_baixa = min(max(1, int(qtd_baixa)), qtd_atual)
    custo_unit = float(dados_item["Custo Unit. (R$)"])
    valor_movimentado = round(custo_unit * qtd_baixa, 2)
    ean_item = str(dados_item.get("EAN") or "").strip()
    setor_item = str(dados_item.get("Setor") or "Geral").strip()

    if qtd_baixa >= qtd_atual:
        supabase.table("produtos").delete().eq("id", prod_id).eq("loja_id", LOJA_ID).execute()
    else:
        nova_qtd = qtd_atual - qtd_baixa
        supabase.table("produtos").update({"quantidade": nova_qtd}).eq("id", prod_id).eq("loja_id", LOJA_ID).execute()

    _listar_produtos_cache.clear()

    prefixo_meta = f"Setor: {setor_item} | " + (f"EAN: {ean_item} | " if ean_item else "")
    detalhes_finais = prefixo_meta + (observacao.strip() or f"Restante no lote: {max(0, qtd_atual - qtd_baixa)}")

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

    hoje = date.today()
    criticos = []
    valor_total_risco = 0.0

    for item in lista_produtos:
        data_val = datetime.strptime(item["validade"], "%Y-%m-%d").date()
        dias = (data_val - hoje).days
        eh_avariado, lote_exib = extrair_info_lote(item.get("lote"))
        setor_item = str(item.get("setor") or "Geral").strip() or "Geral"

        if dias <= 30 or eh_avariado:
            custo_unit = float(item.get("preco_custo") or 0)
            venda_unit = item.get("preco_venda")
            subtotal = custo_unit * int(item["quantidade"])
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
            valor_txt = f" | Risco: {fmt_brl(subtotal)}" if subtotal > 0 else ""
            acao_txt = f"\n   ↳ _{sug['resumo']}_" if sug["resumo"] else ""

            criticos.append((
                dias if not eh_avariado else min(dias, 7),
                f"{tag} [{setor_item}] | *{item['nome']}* (Lote: {lote_exib} | Qtd: {item['quantidade']}{valor_txt}) - Val: {data_val.strftime('%d/%m/%Y')}{acao_txt}"
            ))

    if not criticos:
        return False, "Nenhum produto vencido, avariado ou faltando 30 dias para vencer."

    criticos.sort(key=lambda x: x[0])
    linhas = [texto for _, texto in criticos]

    resumo_financeiro = f"\n💰 *Capital em risco (≤ 30d / avarias): {fmt_brl(valor_total_risco)}*" if valor_total_risco > 0 else ""
    mensagem = (
        f"🚨 *ALERTA DE VALIDADE & AVARIAS — {nome_loja.upper()}*\n"
        f"📅 Data: {hoje.strftime('%d/%m/%Y')}{resumo_financeiro}\n\n"
        + "\n".join(linhas)
    )

    token = os.environ.get("TELEGRAM_TOKEN")
    if not token:
        try:
            token = st.secrets["TELEGRAM_TOKEN"]
        except Exception:
            return False, "Token do Telegram não configurado (TELEGRAM_TOKEN)."

    try:
        resposta = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": mensagem, "parse_mode": "Markdown"},
            timeout=15
        )
    except requests.exceptions.Timeout:
        return False, "Tempo esgotado ao conectar com o Telegram. Verifique a internet da loja."
    except requests.exceptions.RequestException as e:
        return False, f"Erro de conexão ao enviar alerta: {e}"

    if resposta.status_code == 200:
        return True, f"Resumo com {len(criticos)} item(ns) enviado para o Telegram!"
    return False, f"Erro no Telegram: {resposta.text}"

# --- 6. CABEÇALHO DA LOJA ---
codigo_exibicao = loja.get("codigo_loja") or LOJA_ID
tem_retorno_rede = "retorno_rede" in sessao_atual and sessao_atual["retorno_rede"] is not None
tem_retorno_sa = "retorno_super_admin" in sessao_atual and sessao_atual["retorno_super_admin"] is not None

if tem_retorno_rede:
    col_tit, col_voltar, col_sair = st.columns([4.5, 1.3, 1])
    if col_voltar.button("🏢 Voltar p/ Rede", use_container_width=True):
        st.session_state["sessao_vp"] = sessao_atual["retorno_rede"]
        st.rerun()
elif tem_retorno_sa:
    col_tit, col_voltar, col_sair = st.columns([4.4, 1.5, 1])
    if col_voltar.button("👑 Super-Admin", use_container_width=True):
        st.session_state["sessao_vp"] = sessao_atual["retorno_super_admin"]
        st.rerun()
else:
    col_tit, col_sair = st.columns([5, 1])

with col_tit:
    st.markdown(
        f"""
        <div class="vp-header" translate="no" style="margin-bottom: 12px;">
            <div>
                <h1 class="vp-header-title">Validade<span>Pro</span></h1>
                <p class="vp-header-sub">
                    🏪 <b>{loja['nome_loja']}</b> • Código: <b>{codigo_exibicao}</b> • Logado como: <b>{usuario.get('nome', 'Utilizador')}</b> ({LABELS_CARGO.get(CARGO, CARGO)})
                </p>
            </div>
            <div class="vp-header-badge">● Sistema Online</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with col_sair:
    st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
    if st.button("Sair 🔒", use_container_width=True, key="sair_loja"):
        st.session_state["sessao_vp"] = None
        st.query_params.clear()
        st.rerun()

def formatar_codigo_reduzido(prod_id, ean: str = "") -> str:
    ean_limpo = "".join(c for c in str(ean or "") if c.isdigit())
    if ean_limpo:
        h = int(hashlib.md5(ean_limpo.encode()).hexdigest(), 16)
        return str(100000 + (h % 900000))
    try:
        return str(100000 + (int(str(prod_id).strip()) % 900000))
    except Exception:
        return str(prod_id).strip()

# --- 7. PROCESSAMENTO DOS DADOS ---
produtos_salvos = listar_produtos()
catalogo_salvo = listar_catalogo_ean()
logs_auditoria_todos = listar_auditoria()
logs_auditoria = logs_auditoria_todos if PODE_VER_CUSTOS else []
hoje = date.today()
conferencias_hoje_map = obter_conferencias_hoje(logs_auditoria_todos, hoje)
dados_processados = []

mapa_nome_para_ean = {}
mapa_ean_para_nome = {}
mapa_ean_para_img = {}
for cat in catalogo_salvo:
    ean_c = str(cat.get("ean") or "").strip()
    nome_c = str(cat.get("nome_produto") or "").strip().lower()
    img_c = str(cat.get("imagem_url") or "").strip()
    if ean_c and nome_c:
        mapa_nome_para_ean[nome_c] = ean_c
        mapa_ean_para_nome[ean_c] = cat.get("nome_produto", "").strip()
    if ean_c and img_c:
        mapa_ean_para_img[ean_c] = img_c

qtd_vencidos = 0
qtd_urgentes = 0
qtd_atencao = 0
qtd_avariados = 0
risco_financeiro_30d = 0.0

for item in produtos_salvos:
    data_val = datetime.strptime(item["validade"], "%Y-%m-%d").date()
    dias_restantes = (data_val - hoje).days
    custo_unit = float(item.get("preco_custo") or 0)
    venda_unit = float(item.get("preco_venda") or 0)
    valor_lote = custo_unit * int(item["quantidade"])
    eh_avariado, lote_exib = extrair_info_lote(item.get("lote"))
    setor_item = classificar_setor_automatico(item["nome"], item.get("setor"))

    ean_item = str(item.get("ean") or "").strip()
    if not ean_item:
        ean_item = mapa_nome_para_ean.get(str(item["nome"]).strip().lower(), "")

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

    sug = calcular_sugestao_promocao(
        dias_restantes,
        custo_unit,
        venda_unit if venda_unit > 0 else None,
        avariado=eh_avariado,
    )

    info_conf = conferencias_hoje_map.get(int(item["id"]))
    conferido_hoje = info_conf is not None

    dados_processados.append({
        "ID": item["id"],
        "Código Reduzido": formatar_codigo_reduzido(item["id"], ean_item),
        "Setor": setor_item,
        "EAN": ean_item,
        "Criado_Em": item.get("created_at") or item.get("criado_em") or "",
        "Status": status,
        "Avariado": eh_avariado,
        "Conferido_Hoje": conferido_hoje,
        "Info_Conferencia": f"✅ {info_conf['usuario']} ({info_conf['hora']})" if info_conf else "⏳ Pendente",
        "Produto": item["nome"],
        "Lote": lote_exib,
        "Qtd": int(item["quantidade"]),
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
    float(l.get("valor_total") or 0)
    for l in logs_auditoria
    if l.get("acao") == "BAIXA" and "Promoção" in str(l.get("motivo") or "")
)
perda_descarte_total = sum(
    float(l.get("valor_total") or 0)
    for l in logs_auditoria
    if l.get("acao") == "BAIXA" and ("Perda" in str(l.get("motivo") or "") or "Avaria" in str(l.get("motivo") or ""))
)

# --- 8. PAINEL DE INDICADORES (KPIs) NO TOPO ---
total_lotes = len(dados_processados)
sub_total = f"{qtd_avariados} avariado(s)" if qtd_avariados > 0 else "Lotes monitorados"
sub_evitado = f"Perdas/avarias: {fmt_brl(perda_descarte_total)}" if perda_descarte_total > 0 else "Economia acumulada"

st.markdown("""
<style>
.vp-kpi-grid {
    display: grid;
    grid-template-columns: repeat(6, 1fr);
    gap: 10px;
    margin-bottom: 14px;
}
.vp-kpi-grid.cols-5 {
    grid-template-columns: repeat(5, 1fr);
}
.vp-kpi-card {
    background: #181B29;
    border: 1px solid #2A2F45;
    border-radius: 14px;
    padding: 12px 14px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
}
.vp-kpi-label {
    color: #9CA3AF;
    font-size: 0.78rem;
    font-weight: 500;
    margin-bottom: 4px;
}
.vp-kpi-value {
    color: #F3F4F6;
    font-size: 1.35rem;
    font-weight: 700;
    line-height: 1.2;
}
.vp-kpi-sub {
    color: #6B7280;
    font-size: 0.72rem;
    margin-top: 4px;
}
.c-red { color: #F87171 !important; }
.c-orange { color: #FB923C !important; }
.c-yellow { color: #FBBF24 !important; }
.c-green { color: #4ADE80 !important; }
.c-purple { color: #A78BFA !important; }

/* No celular: grade 2x2 estilo aplicativo */
@media (max-width: 768px) {
    .vp-kpi-grid,
    .vp-kpi-grid.cols-5 {
        grid-template-columns: 1fr 1fr !important;
        gap: 8px !important;
    }
    .vp-kpi-card {
        padding: 10px 12px !important;
        border-radius: 12px !important;
    }
    .vp-kpi-value {
        font-size: 1.2rem !important;
    }
}
</style>
""", unsafe_allow_html=True)

if PODE_VER_CUSTOS:
    st.markdown(f"""
    <div class="vp-kpi-grid">
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">R$ em Risco (30d)</div>
            <div class="vp-kpi-value c-yellow"> {fmt_brl(risco_financeiro_30d)}</div>
            <div class="vp-kpi-sub">Vencimento / avaria</div>
        </div>
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Vencidos</div>
            <div class="vp-kpi-value c-red">{fmt_itens(qtd_vencidos)} </div>
            <div class="vp-kpi-sub">Retirar imediatamente</div>
        </div>
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Urgentes (≤ 7d)</div>
            <div class="vp-kpi-value c-orange">{fmt_itens(qtd_urgentes)} </div>
            <div class="vp-kpi-sub">Ação rápida / PVPS</div>
        </div>
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Atenção (≤ 30d)</div>
            <div class="vp-kpi-value c-yellow">{fmt_itens(qtd_atencao)} </div>
            <div class="vp-kpi-sub">Acompanhar validade</div>
        </div>
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Prejuízo Evitado</div>
            <div class="vp-kpi-value c-green"> {fmt_brl(prejuizo_evitado_total)}</div>
            <div class="vp-kpi-sub">{sub_evitado}</div>
        </div>
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Total de Lotes</div>
            <div class="vp-kpi-value">{total_lotes}</div>
            <div class="vp-kpi-sub">{sub_total}</div>
        </div>
    </div>
    """, unsafe_allow_html=True)
    st.caption(
        "ℹ️ **Como calculamos:** *Prejuízo Evitado* soma o custo dos lotes vendidos em promoção antes de vencer. "
        "*Perdas/avarias* soma o custo das baixas por vencimento ou dano físico (total acumulado no histórico)."
    )
else:
    st.markdown(f"""
    <div class="vp-kpi-grid cols-5">
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Vencidos</div>
            <div class="vp-kpi-value c-red">{fmt_itens(qtd_vencidos)} </div>
            <div class="vp-kpi-sub">Retirar imediatamente</div>
        </div>
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Urgentes (≤ 7d)</div>
            <div class="vp-kpi-value c-orange">{fmt_itens(qtd_urgentes)} </div>
            <div class="vp-kpi-sub">Ação rápida / PVPS</div>
        </div>
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Atenção (≤ 30d)</div>
            <div class="vp-kpi-value c-yellow">{fmt_itens(qtd_atencao)} </div>
            <div class="vp-kpi-sub">Acompanhar validade</div>
        </div>
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Avariados</div>
            <div class="vp-kpi-value c-purple">{fmt_itens(qtd_avariados)} </div>
            <div class="vp-kpi-sub">Separar para troca</div>
        </div>
        <div class="vp-kpi-card">
            <div class="vp-kpi-label">Total de Lotes</div>
            <div class="vp-kpi-value">{total_lotes}</div>
            <div class="vp-kpi-sub">Lotes monitorados</div>
        </div>
    </div>
    """, unsafe_allow_html=True)

st.divider()

# --- 8.5. CONSULTADOR DE GÔNDOLA (PREÇO VAREJO + ESTOQUE & MOVIMENTAÇÃO + BAIXA RÁPIDA) ---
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
        ts = pd.to_datetime(valor_data)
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
    if ean_alvo and ean_alvo in det_log:
        return True
    return False

st.session_state.setdefault("forcar_abrir_consulta", False)

expandir_consulta = (
    st.session_state["forcar_abrir_consulta"]
    or st.session_state["scanner_consulta_ativo"]
    or bool(st.session_state["consulta_gondola_input"])
)

with st.expander("🔍 Consultador de Gôndola (Preço Varejo, Estoque, Última Entrada e Baixa Rápida)", expanded=expandir_consulta):
    if st.session_state.get("forcar_abrir_consulta"):
        components.html(
            "<script>window.parent.scrollTo({top: 0, behavior: 'smooth'});</script>",
            height=0,
            width=0,
        )
        st.session_state["forcar_abrir_consulta"] = False

    col_q1, col_q2, col_q3 = st.columns([2.6, 1.3, 1.1])
    with col_q1:
        termo_consulta = st.text_input(
            "Pesquisar por EAN, Cód. Reduzido (ID) ou Nome:",
            placeholder="Consulte aqui por EAN, ID ou nome...",
            key="consulta_gondola_input",
            on_change=on_consulta_gondola_alterada,
        )
    with col_q2:
        st.write("")
        st.write("")
        lbl_cam_q = "⏹️ Fechar Câmera" if st.session_state["scanner_consulta_ativo"] else "📷 Bipar Item"
        if st.button(lbl_cam_q, key="btn_cam_consulta", use_container_width=True, type="secondary" if st.session_state["scanner_consulta_ativo"] else "primary"):
            st.session_state["scanner_consulta_ativo"] = not st.session_state["scanner_consulta_ativo"]
            st.rerun()
    def _limpar_consulta_agora():
        st.session_state["consulta_gondola_input"] = ""
        st.session_state["scanner_consulta_ativo"] = False

    with col_q3:
        st.write("")
        st.write("")
        st.button(
            "🔄 Nova Pesquisa",
            key="btn_nova_pesquisa",
            use_container_width=True,
            on_click=_limpar_consulta_agora,
        )

    if st.session_state["scanner_consulta_ativo"]:
        renderizar_leitor_ao_vivo(alvo_placeholder="consulte aqui", widget_id="reader_consulta")

    termo_limpo = str(termo_consulta or "").strip()
    if termo_limpo:
        termo_digitos = "".join(c for c in termo_limpo if c.isdigit())
        correspondencias = []
        for row in dados_processados:
            cod_red_row = formatar_codigo_reduzido(row["ID"], row.get("EAN", ""))
            if (
                    termo_limpo == row["EAN"]
                    or termo_limpo == str(row["ID"])
                    or termo_limpo == cod_red_row
                    or (termo_digitos and termo_digitos == cod_red_row)
                    or (termo_digitos and termo_digitos == str(row["EAN"]))
                    or termo_limpo.lower() in row["Produto"].lower()
            ):
                correspondencias.append(row)

        nome_catalogo_match = mapa_ean_para_nome.get(termo_limpo, "")
        if not correspondencias and nome_catalogo_match:
            for row in dados_processados:
                if row["Produto"].strip().lower() == nome_catalogo_match.strip().lower():
                    correspondencias.append(row)

        if correspondencias:
            chaves_produtos = []
            mapa_grupos = {}
            for item_m in correspondencias:
                chave_p = item_m["EAN"] if item_m["EAN"] else item_m["Produto"].upper()
                if chave_p not in mapa_grupos:
                    mapa_grupos[chave_p] = []
                    chaves_produtos.append(chave_p)
                mapa_grupos[chave_p].append(item_m)

            if len(chaves_produtos) > 1:
                opcoes_prod_q = {
                    f"{mapa_grupos[k][0]['Produto']} (Setor: {mapa_grupos[k][0]['Setor']} | EAN: {mapa_grupos[k][0]['EAN'] or '—'})": k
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
            setor_prod_q = lote_principal["Setor"]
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
                    ultima_entrada_str = formatar_data_curta_br(max(datas_criacao))

            # --- BADGE DE STATUS DO LOTE PRINCIPAL ---
            status_up = str(lote_principal["Status"]).upper()
            if "VENCIDO" in status_up:
                badge_princ = '<span class="vp-badge-vencido">VENCIDO</span>'
            elif "URGENTE" in status_up or "ATEN" in status_up or "AVARIA" in status_up:
                badge_princ = f'<span class="vp-badge-alerta">{lote_principal["Dias Restantes"]}d</span>'
            else:
                badge_princ = '<span class="vp-badge-ok">NO PRAZO</span>'

            # --- CARD CABEÇALHO COMPACTO (FOTO + NOME + CÓDIGOS) ---
            ean_limpo_q = str(ean_prod_q).strip()
            foto_url_q = (
                    lote_principal.get("imagem_url")
                    or lote_principal.get("foto_url")
                    or mapa_ean_para_img.get(ean_limpo_q, "")
            )

            # Se ainda não tiver foto salva, busca automaticamente e salva no catalogo_ean
            if not foto_url_q and ean_limpo_q and ean_limpo_q.isdigit():
                info_foto = buscar_produto_por_ean(ean_limpo_q, buscar_foto=True)
                foto_url_q = info_foto.get("imagem_url") or ""
                if foto_url_q:
                    mapa_ean_para_img[ean_limpo_q] = foto_url_q

            if foto_url_q:
                foto_html_q = (
                    f'<img src="{foto_url_q}" '
                    f'style="width: 68px; height: 68px; object-fit: contain; border-radius: 10px; '
                    f'background: #FFFFFF; padding: 4px; border: 1px solid #334155;" />'
                )
            else:
                nome_low = str(nome_prod_q or "").lower()
                setor_low = str(setor_prod_q or "").lower()

                # 1. Ícones específicos pelo NOME do produto (prioridade)
                if any(p in nome_low for p in ["café", "cafe", "cappuccino"]):
                    icone_q = "☕"
                elif any(p in nome_low for p in ["leite", "iogurt", "danone", "yakult"]):
                    icone_q = "🥛"
                elif any(p in nome_low for p in
                         ["queij", "mussarela", "muçarela", "requeij", "manteig", "margarin"]):
                    icone_q = "🧀"
                elif any(p in nome_low for p in ["arroz", "feij", "aveia", "granola", "farinh"]):
                    icone_q = "🌾"
                elif any(p in nome_low for p in ["macarr", "lamen", "lámen", "miojo", "espaguete"]):
                    icone_q = "🍝"
                elif any(p in nome_low for p in ["biscoit", "bolach", "cookie", "wafer"]):
                    icone_q = "🍪"
                elif any(p in nome_low for p in ["chocolat", "achocolat", "toddy", "nescau"]):
                    icone_q = "🍫"
                elif any(p in nome_low for p in ["pão", "pao", "bisnaguinha", "torrad", "croissant"]):
                    icone_q = "🍞"
                elif any(p in nome_low for p in ["bolo", "panetone"]):
                    icone_q = "🍰"
                elif any(p in nome_low for p in ["cervej", "chopp"]):
                    icone_q = "🍺"
                elif any(p in nome_low for p in ["vinho"]):
                    icone_q = "🍷"
                elif any(p in nome_low for p in
                         ["refri", "coca", "guaran", "fanta", "sprite", "suco", "energét", "energet", "água",
                          "agua"]):
                    icone_q = "🥤"
                elif any(p in nome_low for p in ["óleo", "oleo", "azeite"]):
                    icone_q = "🫒"
                elif any(p in nome_low for p in ["açúc", "acuc", "sal "]):
                    icone_q = "🧂"

                # 2. Fallback por SETOR
                elif "hortifr" in setor_low or "flv" in setor_low:
                    icone_q = "🥬"
                elif "padaria" in setor_low:
                    icone_q = "🥖"
                elif "açoug" in setor_low or "acoug" in setor_low or "peix" in setor_low:
                    icone_q = "🥩"
                elif "frio" in setor_low or "latic" in setor_low:
                    icone_q = "🧀"
                elif "congelad" in setor_low:
                    icone_q = "❄️"
                elif "bebid" in setor_low:
                    icone_q = "🥤"
                elif "higien" in setor_low or "perfum" in setor_low:
                    icone_q = "🧼"
                elif "limpez" in setor_low:
                    icone_q = "🧹"
                elif "pet" in setor_low:
                    icone_q = "🐾"
                elif "bebê" in setor_low or "bebe" in setor_low or "infantil" in setor_low:
                    icone_q = "👶"
                elif "utilidad" in setor_low or "bazar" in setor_low:
                    icone_q = "🏠"
                elif "automotiv" in setor_low:
                    icone_q = "🚗"
                elif "café" in setor_low or "cafe" in setor_low or "chá" in setor_low:
                    icone_q = "☕"
                elif "leite em pó" in setor_low or "matin" in setor_low:
                    icone_q = "🥣"
                elif "longa vida" in setor_low or "uht" in setor_low:
                    icone_q = "🧃"
                elif "massas" in setor_low or "molhos" in setor_low:
                    icone_q = "🍝"
                elif "mercearia" in setor_low:
                    icone_q = "🛒"
                else:
                    icone_q = "📦"

                foto_html_q = (
                    '<div style="width: 68px; height: 68px; border-radius: 10px; '
                    'background: #1E293B; border: 1px solid #334155; display: flex; '
                    f'align-items: center; justify-content: center; font-size: 28px;">{icone_q}</div>'
                )

            cod_reduzido_fmt = formatar_codigo_reduzido(cod_reduzido_q, ean_prod_q)

            st.markdown(
                f"""
                                    <div class="vp-card" style="margin-top:8px; display:flex; gap:14px; align-items:center;">
                                        <div style="flex-shrink:0;">{foto_html_q}</div>
                                        <div style="flex:1; min-width:0;">
                                            <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px; margin-bottom:8px;">
                                                <div style="font-size:1.05rem; font-weight:800; color:#F3F4F6; line-height:1.25; word-break:break-word;">
                                                    {nome_prod_q}
                                                </div>
                                                <div style="flex-shrink:0;">{badge_princ}</div>
                                            </div>
                                            <div style="display:flex; gap:20px; flex-wrap:wrap; font-size:0.8rem;">
                                                <div>
                                                    <div style="color:#94A3B8; font-size:0.7rem;">Código Reduzido</div>
                                                    <div style="color:#E2E8F0; font-weight:700;">{cod_reduzido_fmt}</div>
                                                </div>
                                                <div>
                                                    <div style="color:#94A3B8; font-size:0.7rem;">Cód. barras</div>
                                                    <div style="color:#E2E8F0; font-weight:700;">{ean_prod_q}</div>
                                                </div>
                                                <div>
                                                    <div style="color:#94A3B8; font-size:0.7rem;">Setor</div>
                                                    <div style="color:#E2E8F0; font-weight:700;">{setor_prod_q}</div>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                    """,
                unsafe_allow_html=True,
            )

            aba_q_preco, aba_q_estoque, aba_q_baixa = st.tabs([
                "💲 PREÇO",
                "📦 ESTOQUE",
                "📤 BAIXA RÁPIDA",
            ])

            with aba_q_preco:
                preco_txt = fmt_brl(preco_varejo_q) if preco_varejo_q > 0 else "Não informado"
                preco_sub = "Por unidade • Emb. 1 und." if preco_varejo_q > 0 else "Cadastre no produto"

                if lote_principal["Desconto_Pct"] > 0 and lote_principal["Preco_Por"] > 0:
                    motivo_desc = "AVARIA / VALIDADE" if lote_principal["Avariado"] else "VALIDADE"
                    card2_lbl = f"PROMOÇÃO {motivo_desc} ({lote_principal['Desconto_Pct']}% OFF)"
                    card2_val = fmt_brl(lote_principal["Preco_Por"])
                    card2_cls = "c-green"
                    card2_sub = f"Até {lote_principal['Validade']} ({lote_principal['Dias Restantes']}d)"
                else:
                    card2_lbl = "STATUS / VALIDADE"
                    card2_val = str(lote_principal["Status"])
                    card2_cls = "c-red" if "VENCIDO" in status_up else ("c-yellow" if lote_principal["Dias Restantes"] <= 30 else "c-green")
                    card2_sub = f"Próx. venc.: {lote_principal['Validade']}"

                st.markdown(f"""
                <div class="vp-kpi-grid" style="grid-template-columns: 1fr 1fr; margin-top:6px;">
                    <div class="vp-kpi-card">
                        <div class="vp-kpi-label">Varejo (R$)</div>
                        <div class="vp-kpi-value c-purple">{preco_txt}</div>
                        <div class="vp-kpi-sub">{preco_sub}</div>
                    </div>
                    <div class="vp-kpi-card">
                        <div class="vp-kpi-label">{card2_lbl}</div>
                        <div class="vp-kpi-value {card2_cls}">{card2_val}</div>
                        <div class="vp-kpi-sub">{card2_sub}</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

            with aba_q_estoque:
                cor_dias = "c-red" if lote_principal["Dias Restantes"] < 0 else ("c-yellow" if lote_principal["Dias Restantes"] <= 30 else "c-green")
                st.markdown(f"""
                <div class="vp-kpi-grid" style="grid-template-columns: 1fr 1fr; margin-top:6px;">
                    <div class="vp-kpi-card">
                        <div class="vp-kpi-label">Disponível</div>
                        <div class="vp-kpi-value">{estoque_total_q} und.</div>
                        <div class="vp-kpi-sub">Total em estoque</div>
                    </div>
                    <div class="vp-kpi-card">
                        <div class="vp-kpi-label">Próx. Vencimento</div>
                        <div class="vp-kpi-value {cor_dias}">{lote_principal['Validade']}</div>
                        <div class="vp-kpi-sub">{lote_principal['Dias Restantes']} dias</div>
                    </div>
                    <div class="vp-kpi-card">
                        <div class="vp-kpi-label">Última Entrada</div>
                        <div class="vp-kpi-value" style="font-size:1.05rem;">{ultima_entrada_str}</div>
                        <div class="vp-kpi-sub">Cadastro / Lote</div>
                    </div>
                    <div class="vp-kpi-card">
                        <div class="vp-kpi-label">Última Saída</div>
                        <div class="vp-kpi-value" style="font-size:1.05rem;">{ultima_saida_str}</div>
                        <div class="vp-kpi-sub">Última baixa</div>
                    </div>
                </div>
                """, unsafe_allow_html=True)

                if len(lotes_ordenados) > 1:
                    st.caption(f"Lotes ativos deste produto ({len(lotes_ordenados)}):")
                    for lt in lotes_ordenados:
                        st_lt = str(lt["Status"]).upper()
                        if "VENCIDO" in st_lt:
                            b_lt = '<span class="vp-badge-vencido">VENCIDO</span>'
                        elif "URGENTE" in st_lt or "ATEN" in st_lt or "AVARIA" in st_lt:
                            b_lt = f'<span class="vp-badge-alerta">{lt["Dias Restantes"]}d</span>'
                        else:
                            b_lt = '<span class="vp-badge-ok">OK</span>'

                        st.markdown(f"""
                        <div class="vp-card" style="padding:10px 12px; margin-bottom:8px;">
                            <div style="display:flex; justify-content:space-between; align-items:center;">
                                <strong style="color:#F3F4F6; font-size:0.88rem;">Lote {lt['Lote']} • {lt['Qtd']} und.</strong>
                                {b_lt}
                            </div>
                            <div style="color:#9CA3AF; font-size:0.76rem; margin-top:4px;">
                                Setor: {lt['Setor']} • Val.: {lt['Validade']} ({lt['Dias Restantes']}d)
                            </div>
                        </div>
                        """, unsafe_allow_html=True)

            with aba_q_baixa:
                with st.container(border=True):
                    if len(lotes_ordenados) > 1:
                        opcoes_lotes_q = {
                            f"{x['Status']} • [{x['Setor']}] Lote: {x['Lote']} | Val: {x['Validade']} ({x['Dias Restantes']}d) | Qtd: {x['Qtd']}": x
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
                            f"Setor: **{lote_alvo_q['Setor']}** • Lote: **{lote_alvo_q['Lote']}** • Validade: **{lote_alvo_q['Validade']}** ({lote_alvo_q['Dias Restantes']}d) • Disponível: **{lote_alvo_q['Qtd']} und.**"
                        )

                    with st.form(f"form_baixa_rapida_q_{lote_alvo_q['ID']}"):
                        bq1, bq2, bq3 = st.columns([1.1, 2.3, 2.4])
                        qtd_baixa_q = bq1.number_input(
                            "Qtd a baixar",
                            min_value=1,
                            max_value=int(lote_alvo_q["Qtd"]),
                            value=1,
                            step=1,
                        )
                        motivo_baixa_q = bq2.selectbox(
                            "Motivo da baixa *",
                            [
                                "Vendido em Promoção (Prejuízo Evitado)",
                                "Vendido (Preço Normal)",
                                "Avaria / Embalagem Danificada (Perda)",
                                "Perda / Vencido / Descarte",
                                "Ajuste de Inventário",
                            ],
                        )
                        obs_baixa_q = bq3.text_input(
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

st.session_state.setdefault("scanner_avaria_ativo", False)
st.session_state.setdefault("limpar_form_avaria", False)
st.session_state.setdefault("ultimo_ean_avaria", "")

if st.session_state["limpar_form_cadastro"]:
    st.session_state["cad_ean"] = ""
    st.session_state["cad_nome"] = ""
    st.session_state["cad_lote"] = ""
    st.session_state["cad_custo"] = 0.0
    st.session_state["cad_venda"] = 0.0
    st.session_state["cad_avariado"] = False
    st.session_state["cad_setor_sel"] = "Geral"
    st.session_state["cad_setor_custom"] = ""
    st.session_state["ultimo_ean_buscado"] = ""
    st.session_state["limpar_form_cadastro"] = False
else:
    st.session_state.setdefault("cad_ean", "")
    st.session_state.setdefault("cad_nome", "")
    st.session_state.setdefault("cad_lote", "")
    st.session_state.setdefault("cad_custo", 0.0)
    st.session_state.setdefault("cad_venda", 0.0)
    st.session_state.setdefault("cad_avariado", False)
    st.session_state.setdefault("cad_setor_sel", "Geral")
    st.session_state.setdefault("cad_setor_custom", "")

if st.session_state["limpar_form_avaria"]:
    st.session_state["av_ean"] = ""
    st.session_state["av_nome"] = ""
    st.session_state["av_custo"] = 0.0
    st.session_state["ultimo_ean_avaria"] = ""
    st.session_state["limpar_form_avaria"] = False
else:
    st.session_state.setdefault("av_ean", "")
    st.session_state.setdefault("av_nome", "")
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
)

# --- MODO ULTRARRÁPIDO: BIPAR EM SÉRIE (AUDITORIA DE CORREDOR / PALETE) ---
with st.expander("⚡ Modo Ultrarrápido — Bipar em Série (Celular / Leitor)"):
    st.caption(
        "Ideal para auditar corredor inteiro ou receber palete: "
        "bipe o código → ajuste Qtd e Validade nos botões grandes → salve e já vai pro próximo."
    )

    st.session_state.setdefault("input_ean_serie", "")
    st.session_state.setdefault("input_nome_serie", "")
    st.session_state.setdefault("input_lote_serie", "-")
    st.session_state.setdefault("num_qtd_serie", 1)
    st.session_state.setdefault("date_val_serie", date.today() + timedelta(days=30))
    st.session_state.setdefault("num_custo_serie", 0.0)
    st.session_state.setdefault("num_venda_serie", 0.0)
    st.session_state.setdefault("serie_contador", 0)
    st.session_state.setdefault("serie_ultimo_ean", "")
    st.session_state.setdefault("serie_limpar_pendente", False)
    st.session_state.setdefault("scanner_rapido_ativo", False)

    if st.session_state["serie_limpar_pendente"]:
        st.session_state["input_ean_serie"] = ""
        st.session_state["input_nome_serie"] = ""
        st.session_state["input_lote_serie"] = "-"
        st.session_state["num_qtd_serie"] = 1
        st.session_state["date_val_serie"] = date.today() + timedelta(days=30)
        st.session_state["num_custo_serie"] = 0.0
        st.session_state["num_venda_serie"] = 0.0
        st.session_state["serie_ultimo_ean"] = ""
        st.session_state["scanner_rapido_ativo"] = False
        st.session_state["serie_limpar_pendente"] = False


    def _serie_add_qtd(delta):
        st.session_state["num_qtd_serie"] = max(1, int(st.session_state["num_qtd_serie"]) + delta)

    def _serie_reset_qtd():
        st.session_state["num_qtd_serie"] = 1

    def _serie_set_val(dias):
        st.session_state["date_val_serie"] = date.today() + timedelta(days=dias)

    def _serie_reset_tudo():
        st.session_state["input_ean_serie"] = ""
        st.session_state["input_nome_serie"] = ""
        st.session_state["input_lote_serie"] = "-"
        st.session_state["num_qtd_serie"] = 1
        st.session_state["date_val_serie"] = date.today() + timedelta(days=30)
        st.session_state["num_custo_serie"] = 0.0
        st.session_state["num_venda_serie"] = 0.0
        st.session_state["serie_ultimo_ean"] = ""

    if st.session_state["serie_contador"] > 0:
        st.success(f"🚀 {st.session_state['serie_contador']} lote(s) bipado(s) nesta sessão!")

    col_er1, col_er2 = st.columns([2.6, 1.4])
    with col_er1:
        ean_serie = st.text_input(
            "1. Bipe ou digite o EAN:",
            key="input_ean_serie",
            placeholder="Aponte o leitor Bluetooth ou digite o código...",
        ).strip()
    with col_er2:
        st.write("")
        st.write("")
        lbl_cam_r = "⏹️ Fechar Câmera" if st.session_state["scanner_rapido_ativo"] else "📷 Bipar Item"
        if st.button(
                lbl_cam_r,
                key="btn_cam_rapido",
                use_container_width=True,
                type="secondary" if st.session_state["scanner_rapido_ativo"] else "primary",
        ):
            st.session_state["scanner_rapido_ativo"] = not st.session_state["scanner_rapido_ativo"]
            st.rerun()

    if st.session_state["scanner_rapido_ativo"]:
        renderizar_leitor_ao_vivo(
            alvo_placeholder="leitor bluetooth ou digite o código",
            widget_id="reader_rapido"
        )

    # Busca automática nos dados carregados pelo EAN
    produto_encontrado = None
    if ean_serie and dados_processados:
        for row in reversed(dados_processados):
            if str(row.get("EAN") or "").strip() == ean_serie:
                produto_encontrado = row
                break

    # Preenche os campos apenas quando um EAN diferente for bipado/digitado
    if ean_serie != st.session_state["serie_ultimo_ean"]:
        st.session_state["serie_ultimo_ean"] = ean_serie
        if produto_encontrado is not None:
            st.session_state["input_nome_serie"] = str(produto_encontrado.get("Produto") or "")
            st.session_state["num_custo_serie"] = float(produto_encontrado.get("Custo Unit. (R$)") or 0.0)
            st.session_state["num_venda_serie"] = float(produto_encontrado.get("Preço Venda (R$)") or 0.0)
            st_achado = str(produto_encontrado.get("Setor") or "🛒 Mercearia")
            if st_achado in SETORES_PADRAO:
                st.session_state["select_setor_serie"] = st_achado
        elif ean_serie:
            info_cat = buscar_produto_por_ean(ean_serie, buscar_foto=False)
            if info_cat.get("nome"):
                st.session_state["input_nome_serie"] = info_cat["nome"]
                st.session_state["num_custo_serie"] = float(info_cat.get("preco_custo") or 0.0)
                st.session_state["num_venda_serie"] = float(info_cat.get("preco_venda") or 0.0)

    if ean_serie:
        if produto_encontrado is not None:
            st.info(
                f"📦 Encontrado no estoque: **{produto_encontrado.get('Produto')}** | Setor: **{produto_encontrado.get('Setor')}**")
        elif st.session_state.get("input_nome_serie", "").strip():
            st.success(
                f"📚 Encontrado no catálogo: **{st.session_state['input_nome_serie']}** (preenchido automaticamente)")
        else:
            st.warning("EAN novo (não encontrado no estoque nem no catálogo). Preencha o nome uma vez abaixo.")

    c_s1, c_s2 = st.columns([2, 1])
    nome_serie = c_s1.text_input(
        "Produto:",
        key="input_nome_serie",
        placeholder="Nome do produto",
    )

    setores_disp = [s for s in SETORES_PADRAO if s != "Outro (digitar corredor...)"]
    setor_serie = c_s2.selectbox(
        "Setor:",
        options=setores_disp,
        key="select_setor_serie",
    )

    st.markdown("**2. Quantidade rápida:**")
    bq1, bq2, bq3, bq4, bq5 = st.columns(5)
    bq1.button("+1", key="serie_q1", use_container_width=True, on_click=_serie_add_qtd, args=(1,))
    bq2.button("+5", key="serie_q5", use_container_width=True, on_click=_serie_add_qtd, args=(5,))
    bq3.button("+10", key="serie_q10", use_container_width=True, on_click=_serie_add_qtd, args=(10,))
    bq4.button("-1", key="serie_qm1", use_container_width=True, on_click=_serie_add_qtd, args=(-1,))
    bq5.button("Reset", key="serie_qr", use_container_width=True, on_click=_serie_reset_qtd)

    qtd_serie = st.number_input(
        "Qtd selecionada:",
        min_value=1,
        step=1,
        key="num_qtd_serie",
    )

    st.markdown("**3. Validade rápida (atalhos):**")
    bv1, bv2, bv3, bv4, bv5 = st.columns(5)
    bv1.button("+7d", key="serie_d7", use_container_width=True, on_click=_serie_set_val, args=(7,))
    bv2.button("+15d", key="serie_d15", use_container_width=True, on_click=_serie_set_val, args=(15,))
    bv3.button("+30d", key="serie_d30", use_container_width=True, on_click=_serie_set_val, args=(30,))
    bv4.button("+60d", key="serie_d60", use_container_width=True, on_click=_serie_set_val, args=(60,))
    bv5.button("+90d", key="serie_d90", use_container_width=True, on_click=_serie_set_val, args=(90,))

    val_serie = st.date_input(
        "Data de validade:",
        format="DD/MM/YYYY",
        key="date_val_serie",
    )

    c_l1, c_l2, c_l3 = st.columns(3)
    lote_serie = c_l1.text_input("Lote (opcional):", key="input_lote_serie")
    custo_serie = c_l2.number_input(
        "Custo Unit. (R$):",
        min_value=0.0,
        step=0.10,
        format="%.2f",
        key="num_custo_serie",
    )
    venda_serie = c_l3.number_input(
        "Preço Venda (R$):",
        min_value=0.0,
        step=0.10,
        format="%.2f",
        key="num_venda_serie",
    )

    b_sav, b_rst = st.columns([3, 1])
    if b_sav.button("💾 Salvar e Bipar Próximo", type="primary", use_container_width=True, key="btn_salvar_serie"):
        if not nome_serie.strip():
            st.error("Informe o nome do produto antes de salvar.")
        else:
            adicionar_produto(
                nome=nome_serie.strip().upper(),
                lote=lote_serie.strip() or "-",
                qtd=int(qtd_serie),
                preco_custo=float(custo_serie),
                validade=val_serie,
                ean=ean_serie or "",
                preco_venda=float(venda_serie) if venda_serie > 0 else None,
                avariado=False,
                setor=setor_serie,
            )

            st.session_state["serie_contador"] += 1
            st.session_state["serie_limpar_pendente"] = True
            st.toast(f"✅ {nome_serie.strip().upper()} ({int(qtd_serie)} un.) salvo! Pode bipar o próximo.", icon="⚡")
            st.rerun()

    b_rst.button("🔄 Resetar", use_container_width=True, key="btn_reset_serie", on_click=_serie_reset_tudo)

with st.expander(titulo_expander, expanded=expandir_cadastro):
    if PODE_IMPORTAR_LOTE:
        aba_unit, aba_avaria_perda, aba_lote = st.tabs([
            "📷 Cadastro",
            "⚠️ Avaria (Perda)",
            "📥 Importar XML / PDV",
        ])
    else:
        aba_unit, aba_avaria_perda = st.tabs([
            "📷 Cadastro",
            "⚠️ Avaria (Perda)",
        ])
        aba_lote = None

    with aba_unit:
        st.markdown("""
        <div class="vp-card" style="padding:10px 12px; margin-bottom:10px;">
            <strong style="color:#F3F4F6; font-size:0.92rem;">Cadastro Unitário / Avaria p/ Promoção</strong>
            <div style="color:#9CA3AF; font-size:0.78rem; margin-top:2px;">
                Bipe o EAN com a câmera ou leitor USB e preencha quantidade e validade.
            </div>
        </div>
        """, unsafe_allow_html=True)

        col_ean_usb, col_cam_btn = st.columns([2.2, 1.8])
        with col_ean_usb:
            ean = st.text_input(
                "📟 Código de Barras / EAN:",
                placeholder="Bipe aqui ou abra o leitor ao vivo...",
                key="cad_ean",
                on_change=on_ean_digitado_ou_bipado,
            )

        with col_cam_btn:
            st.write("")
            st.write("")
            label_cam = "⏹️ Fechar Leitor" if st.session_state["scanner_ativo"] else "📷 Abrir Leitor ao Vivo"
            if st.button(label_cam, use_container_width=True, type="secondary" if st.session_state["scanner_ativo"] else "primary"):
                st.session_state["scanner_ativo"] = not st.session_state["scanner_ativo"]
                st.rerun()

        if st.session_state["scanner_ativo"]:
            renderizar_leitor_ao_vivo(alvo_placeholder="bipe aqui", widget_id="reader_cad")

        with st.form("form_cadastro", clear_on_submit=False):
            if PODE_VER_CUSTOS:
                c1, c2 = st.columns([2.6, 1.4])
                nome = c1.text_input("Nome do Produto *", key="cad_nome")
                lote = c2.text_input("Lote (opcional)", key="cad_lote")

                c3, c4, c5, c6 = st.columns([1.0, 1.3, 1.3, 1.6])
                qtd = c3.number_input("Qtd *", min_value=1, value=1, step=1)
                preco_custo = c4.number_input("Custo (R$)", min_value=0.0, step=0.50, format="%.2f", key="cad_custo")
                preco_venda = c5.number_input("Venda (R$)", min_value=0.0, step=0.50, format="%.2f", key="cad_venda")
                validade = c6.date_input("Validade *", value=date.today())
            else:
                c1, c2 = st.columns([2.6, 1.4])
                nome = c1.text_input("Nome do Produto *", key="cad_nome")
                lote = c2.text_input("Lote (opcional)", key="cad_lote")

                c3, c4 = st.columns([1.2, 2.0])
                qtd = c3.number_input("Qtd *", min_value=1, value=1, step=1)
                validade = c4.date_input("Validade *", value=date.today())
                preco_custo = st.session_state.get("cad_custo", 0.0)
                preco_venda = st.session_state.get("cad_venda", 0.0)

            s_col1, s_col2 = st.columns([2, 2])
            cad_setor_sel = s_col1.selectbox("📍 Setor / Corredor *", SETORES_PADRAO, key="cad_setor_sel")
            cad_setor_custom = s_col2.text_input(
                "Corredor personalizado (se 'Outro'):",
                placeholder="Ex: Corredor 4 - Laticínios",
                key="cad_setor_custom",
            )

            eh_avariado_cad = st.checkbox(
                "📦 Produto Avariado (ativar desconto e etiqueta de promoção imediatamente)",
                key="cad_avariado",
            )

            if st.form_submit_button("💾 Salvar Produto", type="primary", use_container_width=True):
                if nome.strip():
                    setor_final_cad = resolver_setor_escolhido(cad_setor_sel, cad_setor_custom)
                    adicionar_produto(
                        nome,
                        lote,
                        qtd,
                        preco_custo,
                        validade,
                        ean,
                        preco_venda if preco_venda > 0 else None,
                        avariado=eh_avariado_cad,
                        setor=setor_final_cad,
                    )
                    st.session_state["limpar_form_cadastro"] = True
                    st.toast(f"'{nome}' cadastrado no setor {setor_final_cad}!", icon="✅")
                    st.rerun()
                else:
                    st.error("Preencha o nome do produto.")

    with aba_avaria_perda:
        st.markdown("""
        <div class="vp-card" style="padding:10px 12px; margin-bottom:10px; border-color:#7F1D1D;">
            <strong style="color:#F87171; font-size:0.92rem;">⚠️ Perda Direta por Avaria</strong>
            <div style="color:#9CA3AF; font-size:0.78rem; margin-top:2px;">
                Pacote rasgado, lata estufada, produto vazando ou quebrado que não pode ir para venda.
            </div>
        </div>
        """, unsafe_allow_html=True)

        col_av1, col_av2 = st.columns([2.2, 1.8])
        with col_av1:
            av_ean = st.text_input(
                "📟 EAN do item avariado (opcional):",
                placeholder="Bipe o item avariado aqui...",
                key="av_ean",
                on_change=on_avaria_ean_bipado,
            )
        with col_av2:
            st.write("")
            st.write("")
            lbl_cam_av = "⏹️ Fechar Câmera" if st.session_state["scanner_avaria_ativo"] else "📷 Bipar Item Avariado"
            if st.button(lbl_cam_av, key="btn_cam_avaria", use_container_width=True, type="secondary" if st.session_state["scanner_avaria_ativo"] else "primary"):
                st.session_state["scanner_avaria_ativo"] = not st.session_state["scanner_avaria_ativo"]
                st.rerun()

        if st.session_state["scanner_avaria_ativo"]:
            renderizar_leitor_ao_vivo(alvo_placeholder="bipe o item avariado", widget_id="reader_avaria")

        opcoes_lotes_avaria = {"➕ Lançamento avulso (não descontar de lote cadastrado)": None}
        for row_av in dados_processados:
            lbl_lote_av = f"📦 Descontar: [{row_av['Setor']}] {row_av['Produto']} (Lote: {row_av['Lote']} | Disp: {row_av['Qtd']} un.)"
            opcoes_lotes_avaria[lbl_lote_av] = row_av

        lote_vinculado_lbl = st.selectbox(
            "Origem do estoque avariado:",
            list(opcoes_lotes_avaria.keys()),
            key="sel_origem_avaria",
        )
        lote_vinculado_obj = opcoes_lotes_avaria[lote_vinculado_lbl]

        with st.form("form_registro_avaria_direta"):
            if lote_vinculado_obj is not None:
                av_c1, av_c2 = st.columns([1.2, 2.8])
                av_qtd = av_c1.number_input(
                    "Qtd avariada *",
                    min_value=1,
                    max_value=int(lote_vinculado_obj["Qtd"]),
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
                if PODE_VER_CUSTOS:
                    av_c1, av_c2 = st.columns([2.8, 1.2])
                    av_nome_final = av_c1.text_input("Nome do Produto Avariado *", key="av_nome")
                    av_qtd = av_c2.number_input("Qtd *", min_value=1, value=1, step=1)
                    av_c3, av_c4 = st.columns([1.4, 2.6])
                    av_custo_final = av_c3.number_input("Custo Unit. (R$)", min_value=0.0, step=0.50, format="%.2f", key="av_custo")
                    av_tipo = av_c4.selectbox(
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
                    av_c1, av_c2 = st.columns([2.8, 1.2])
                    av_nome_final = av_c1.text_input("Nome do Produto Avariado *", key="av_nome")
                    av_qtd = av_c2.number_input("Qtd *", min_value=1, value=1, step=1)
                    av_tipo = st.selectbox(
                        "Tipo de avaria *",
                        [
                            "Embalagem rasgada / furada",
                            "Lata amassada / estufada",
                            "Produto vazando / quebrado",
                            "Avaria no transporte / descarga",
                            "Outro dano físico",
                        ],
                    )
                    av_custo_final = st.session_state.get("av_custo", 0.0)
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
            st.markdown("""
            <div class="vp-card" style="padding:10px 12px; margin-bottom:10px;">
                <strong style="color:#F3F4F6; font-size:0.92rem;">📥 Importar Nota Fiscal (XML) ou Planilha</strong>
                <div style="color:#9CA3AF; font-size:0.78rem; margin-top:2px;">
                    Envie o XML da NF-e ou planilha (CSV / Excel), ajuste Setor e Validade e importe de uma vez.
                </div>
            </div>
            """, unsafe_allow_html=True)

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
                        st.info(f"**{len(df_importado)} produto(s)** encontrados! Ajuste **Setor** e **Validade** e salve:")
                        opcoes_setor_tabela = [s for s in SETORES_PADRAO if s != "Outro (digitar corredor...)"]
                        df_editado = st.data_editor(
                            df_importado,
                            use_container_width=True,
                            hide_index=True,
                            num_rows="dynamic",
                            column_config={
                                "Importar": st.column_config.CheckboxColumn("Importar?", default=True),
                                "Setor": st.column_config.SelectboxColumn("Setor / Corredor", options=opcoes_setor_tabela, default="Geral"),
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

            st.divider()
            with st.expander("🧾 Abater Vendas do PDV (CSV / Excel) — Baixa Automática PVPS"):
                st.caption(
                    "Suba o relatório simples de vendas do caixa com colunas **EAN** (ou **Produto**) e **Qtd**. "
                    "O sistema desconta primeiro dos lotes com vencimento mais próximo."
                )
                arq_pdv = st.file_uploader(
                    "Planilha de vendas do PDV:",
                    type=["csv", "xlsx"],
                    key="uploader_vendas_pdv",
                )
                if arq_pdv is not None:
                    df_pdv = ler_vendas_pdv(arq_pdv)
                    if df_pdv.empty:
                        st.warning("Não encontrei colunas de EAN/Produto e Quantidade nesta planilha.")
                    else:
                        st.dataframe(df_pdv, use_container_width=True, hide_index=True)
                        if st.button(
                            f"⚡ Abater {int(df_pdv['Qtd_Vendida'].sum())} un. no Estoque (PVPS)",
                            type="primary",
                            use_container_width=True,
                            key="btn_exec_abate_pdv",
                        ):
                            itens_ok, qtd_ok, faltaram = abater_vendas_pdv_pvps(
                                df_pdv.to_dict(orient="records"),
                                dados_processados,
                            )
                            st.success(f"✅ {qtd_ok} unidade(s) abatida(s) em {itens_ok} produto(s)!")
                            if faltaram:
                                st.info(
                                    "Não encontrados no estoque ativo: " + ", ".join(str(x) for x in faltaram[:8])
                                )
                            st.rerun()
# --- 10. TABELA PRINCIPAL, ETIQUETAS EM PDF A4 E OPERAÇÕES ---
if dados_processados:
    df = pd.DataFrame(dados_processados).sort_values(by="Dias Restantes")

    if PODE_ENVIAR_TELEGRAM:
        col_acao1, col_acao2 = st.columns([3, 1])
        with col_acao1:
            if st.button("📲 Enviar Alerta Crítico (≤ 30 dias / Avarias) no Telegram", use_container_width=True):
                ok, msg = enviar_resumo_telegram(produtos_salvos, loja.get("telegram_chat_id"), loja["nome_loja"])
                if ok:
                    st.toast(msg, icon="✅")
                    st.success(msg)
                else:
                    st.warning(msg)

        with col_acao2:
            df_export = df.drop(columns=["Validade_ISO", "Preco_De", "Preco_Por", "Desconto_Pct", "Criado_Em", "Avariado", "Conferido_Hoje"])
            csv = df_export.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig")
            st.download_button(
                label="📥 Baixar Planilha (Excel/CSV)",
                data=csv,
                file_name=f"estoque_{loja['nome_loja'].lower().replace(' ', '_')}_{hoje}.csv",
                mime="text/csv",
                use_container_width=True
            )

    col_busca, col_filtro = st.columns([2.4, 2.0])
    termo_busca = col_busca.text_input("🔍 Buscar produto ou lote:", placeholder="Ex: Leite, Ração, Lote 42...")
    filtro_status = col_filtro.selectbox(
        "Filtrar por situação:",
        [
            "Todos",
            "Apenas Críticos (≤ 30 dias) e Avariados",
            "🔴 VENCIDO",
            "🟣 AVARIADO (Promoção)",
            "🟠 URGENTE (≤ 7d)",
            "🟡 ATENÇÃO (≤ 30d)",
            "🟢 OK",
        ]
    )

    df_filtrado = df.copy()
    if termo_busca.strip():
        mask = (
                df_filtrado["Produto"].str.contains(termo_busca, case=False, na=False) |
                df_filtrado["Lote"].str.contains(termo_busca, case=False, na=False)
        )
        df_filtrado = df_filtrado[mask]

    if filtro_status == "Apenas Críticos (≤ 30 dias) e Avariados":
        df_filtrado = df_filtrado[(df_filtrado["Dias Restantes"] <= 30) | (df_filtrado["Avariado"] == True)]
    elif filtro_status != "Todos":
        df_filtrado = df_filtrado[df_filtrado["Status"] == filtro_status]

    if PODE_VER_CUSTOS:
        colunas_visiveis = [
            "Status", "Setor", "Produto", "Lote", "Qtd", "Custo Unit. (R$)",
            "Total Lote (R$)", "Validade", "Dias Restantes", "Ronda Hoje", "Ação / Etiqueta"
        ]
    else:
        colunas_visiveis = [
            "Status", "Setor", "Produto", "Lote", "Qtd", "Validade", "Dias Restantes", "Ronda Hoje", "Ação / Etiqueta"
        ]


    # --- FUNÇÃO DE CARDS ESTILO APLICATIVO (SEMÁFORO DE VALIDADE) ---
    def renderizar_lista_em_cards(df_alvo, chave="todos"):
        if df_alvo.empty:
            st.info("Nenhum produto encontrado com esses filtros.")
            return

        modo_tabela = st.toggle("📊 Ver em modo tabela (planilha)", value=False, key=f"modo_tab_{chave}")
        if modo_tabela:
            st.dataframe(df_alvo[colunas_visiveis], use_container_width=True, hide_index=True)
            return

        for idx_card, (_, row) in enumerate(df_alvo.iterrows()):
            status = str(row.get("Status", "")).upper()
            dias = int(row.get("Dias Restantes", 0)) if pd.notna(row.get("Dias Restantes")) else 0

            if "VENCIDO" in status:
                badge = '<span class="vp-badge-vencido" translate="no">VENCIDO</span>'
                borda_esq = "#EF4444"
            elif "AVARIADO" in status:
                badge = '<span class="vp-badge-alerta" translate="no" style="border-color:#A855F7; color:#C084FC; background:rgba(168,85,247,0.16);">AVARIADO</span>'
                borda_esq = "#A855F7"
            elif "URGENTE" in status or dias <= 7:
                badge = f'<span class="vp-badge-alerta" translate="no">EM {dias} DIAS</span>'
                borda_esq = "#F59E0B"
            elif "ATEN" in status or dias <= 30:
                badge = f'<span class="vp-badge-alerta" translate="no">{dias} DIAS</span>'
                borda_esq = "#FBBF24"
            else:
                badge = '<span class="vp-badge-ok" translate="no">NO PRAZO</span>'
                borda_esq = "#22C55E"

            produto = row.get("Produto", "")
            setor = row.get("Setor", "")
            lote = row.get("Lote", "-") or "-"
            qtd = row.get("Qtd", 0)
            validade = row.get("Validade", "-")
            acao = row.get("Ação / Etiqueta", "")
            ronda = row.get("Ronda Hoje", "")
            cod_consulta = str(row.get("EAN") or "").strip() or str(row.get("Código Reduzido") or row.get("ID"))

            extra_custo = ""
            if PODE_VER_CUSTOS:
                total_lote = float(row.get("Total Lote (R$)", 0) or 0)
                extra_custo = f' • Total: <b style="color:#E5E7EB;">{fmt_brl(total_lote)}</b>'

            c_card, c_btn = st.columns([5.2, 1.1])
            with c_card:
                st.markdown(
                    f'<div class="vp-card" style="border-left: 4px solid {borda_esq}; margin-bottom:6px; padding:12px 14px;">'
                    f'<div style="display:flex; justify-content:space-between; align-items:flex-start; gap:8px;">'
                    f'<div style="color:#F9FAFB; font-size:0.96rem; font-weight:700; line-height:1.25;">{produto}</div>'
                    f'<div style="flex-shrink:0;">{badge}</div>'
                    f'</div>'
                    f'<div style="color:#9CA3AF; font-size:0.8rem; margin-top:6px;">'
                    f'{setor} • Lote: <b style="color:#D1D5DB;">{lote}</b> • Qtd: <b style="color:#D1D5DB;">{qtd} un.</b>{extra_custo}'
                    f'</div>'
                    f'<div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:6px; margin-top:8px; padding-top:8px; border-top:1px solid #2A2F45; font-size:0.78rem;">'
                    f'<span style="color:#D1D5DB;">📅 Val.: <b>{validade}</b> ({dias}d)</span>'
                    f'<span style="color:#9CA3AF;">{ronda} • {acao}</span>'
                    f'</div>'
                    f'</div>',
                    unsafe_allow_html=True,
                )
            with c_btn:
                st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)
                st.button(
                    "🔍 Ver",
                    key=f"btn_ver_ficha_{chave}_{row['ID']}_{idx_card}",
                    use_container_width=True,
                    on_click=abrir_no_consultador,
                    args=(cod_consulta,),
                )

    # --- ABAS HORIZONTAIS POR SEÇÃO DO MERCADO ---
    df_base_tabs = df_filtrado.rename(columns={"Info_Conferencia": "Ronda Hoje"})
    contagem_setores = df_base_tabs["Setor"].value_counts()
    setores_ativos = contagem_setores.index.tolist()

    labels_tabs = [f"📋 Todos ({len(df_base_tabs)})"] + [
        f"{setor_nm} ({int(contagem_setores[setor_nm])})" for setor_nm in setores_ativos
    ]
    tabs_secoes = st.tabs(labels_tabs)

    with tabs_secoes[0]:
        renderizar_lista_em_cards(df_base_tabs, chave="todos")

    for idx_sec, setor_nm in enumerate(setores_ativos, start=1):
        with tabs_secoes[idx_sec]:
            df_sec = df_base_tabs[df_base_tabs["Setor"] == setor_nm]
            renderizar_lista_em_cards(df_sec, chave=f"setor_{idx_sec}")

    itens_promocao = df[df["Desconto_Pct"] > 0]
    with st.expander(
            f"🏷️ Gerar Etiquetas de Promoção (PDF) — {len(itens_promocao)} automático(s)",
            expanded=False,
    ):
        modo_etq = st.radio(
            "Quais produtos deseja colocar nas etiquetas?",
            [
                "🚨 Apenas em Promoção (≤ 30d / Avariados)",
                "📦 Todos os Produtos do Estoque",
                "✍️ Etiqueta Avulsa (Qualquer Produto)",
            ],
            horizontal=True,
            key="radio_modo_etq",
        )

        st.caption(
            "Edite os valores diretamente na tabela abaixo (**Preço DE**, **Preço POR**, **% OFF** ou **Cópias**) antes de baixar o PDF."
        )

        recalcular_auto_pct = st.checkbox(
            "Recalcular % OFF automaticamente ao alterar Preço DE ou Preço POR",
            value=True,
            key="chk_recalc_pct_etq",
        )

        linhas_iniciais_etq = []
        if modo_etq == "🚨 Apenas em Promoção (≤ 30d / Avariados)":
            df_origem_etq = itens_promocao
            marcar_padrao = True
        elif modo_etq == "📦 Todos os Produtos do Estoque":
            df_origem_etq = df
            marcar_padrao = False
        else:
            df_origem_etq = pd.DataFrame()
            marcar_padrao = True

        if modo_etq == "✍️ Etiqueta Avulsa (Qualquer Produto)":
            linhas_iniciais_etq.append({
                "Imprimir": True,
                "Setor": "Avulso",
                "EAN": "",
                "Código Reduzido": "",
                "Produto": "PRODUTO EM OFERTA",
                "Preco_De": 0.0,
                "Preco_Por": 0.0,
                "Desconto_Pct": 0,
                "Cópias": 1,
            })
        elif not df_origem_etq.empty:
            for _, r in df_origem_etq.iterrows():
                linhas_iniciais_etq.append({
                    "Imprimir": marcar_padrao,
                    "Setor": r["Setor"],
                    "EAN": str(r.get("EAN") or ""),
                    "Código Reduzido": str(r.get("Código Reduzido") or ""),
                    "Produto": r["Produto"],
                    "Preco_De": float(r["Preco_De"]),
                    "Preco_Por": float(r["Preco_Por"]),
                    "Desconto_Pct": int(r["Desconto_Pct"]),
                    "Cópias": 1,
                })

        if not linhas_iniciais_etq:
            st.info(
                "Nenhum produto automático em promoção no momento. "
                "Mude acima para **Todos os Produtos do Estoque** ou **Etiqueta Avulsa** para imprimir qualquer produto!"
            )
        else:
            formato_escolhido = st.selectbox(
                "📐 Formato do Cartaz / Etiqueta:",
                list(FORMATOS_CARTAZ.keys()),
                key="sel_formato_etiqueta",
            )
            df_etq_base = pd.DataFrame(linhas_iniciais_etq)
            df_etq_editado = st.data_editor(
                df_etq_base,
                use_container_width=True,
                hide_index=True,
                num_rows="dynamic",
                column_config={
                    "Imprimir": st.column_config.CheckboxColumn("Imprimir?", default=True),
                    "Setor": st.column_config.TextColumn("Setor"),
                    "Produto": st.column_config.TextColumn("Nome na Etiqueta", required=True),
                    "Preco_De": st.column_config.NumberColumn(
                        "Preço DE (R$)", min_value=0.0, step=0.10, format="R$ %.2f"
                    ),
                    "Preco_Por": st.column_config.NumberColumn(
                        "Preço POR (R$)", min_value=0.0, step=0.10, format="R$ %.2f"
                    ),
                    "Desconto_Pct": st.column_config.NumberColumn(
                        "% OFF", min_value=0, max_value=99, step=1, format="%d%%"
                    ),
                    "Cópias": st.column_config.NumberColumn(
                        "Cópias", min_value=1, max_value=24, step=1
                    ),
                },
                key=f"editor_valores_etiquetas_{modo_etq}",
            )

            itens_marcados_etq = df_etq_editado[df_etq_editado["Imprimir"] == True]
            if not itens_marcados_etq.empty:
                fila_impressao_etq = []
                for _, row_e in itens_marcados_etq.iterrows():
                    p_de = float(row_e["Preco_De"]) if pd.notna(row_e.get("Preco_De")) else 0.0
                    p_por = float(row_e["Preco_Por"]) if pd.notna(row_e.get("Preco_Por")) else 0.0
                    pct_val = int(row_e["Desconto_Pct"]) if pd.notna(row_e.get("Desconto_Pct")) else 0

                    if recalcular_auto_pct and p_de > 0 and p_por > 0 and p_de > p_por:
                        pct_val = int(round(((p_de - p_por) / p_de) * 100))

                    qtd_raw = row_e.get("Cópias")
                    qtd_copias = max(1, int(qtd_raw)) if pd.notna(qtd_raw) else 1
                    nome_etq = str(row_e.get("Produto") or "").strip() or "PRODUTO EM OFERTA"

                    item_final_etq = {
                        "Produto": nome_etq,
                        "EAN": str(row_e.get("EAN") or "").strip(),
                        "Código Reduzido": str(row_e.get("Código Reduzido") or "").strip(),
                        "Preco_De": p_de,
                        "Preco_Por": p_por,
                        "Desconto_Pct": pct_val,
                    }
                    for _ in range(qtd_copias):
                        fila_impressao_etq.append(item_final_etq)

                total_etq = len(fila_impressao_etq)
                cfg_fmt = FORMATOS_CARTAZ[formato_escolhido]
                por_folha = cfg_fmt["cols"] * cfg_fmt["rows"]
                total_folhas = (total_etq + por_folha - 1) // por_folha
                st.info(
                    f"**{total_etq} etiqueta(s)** pronta(s) • **{total_folhas} folha(s) {cfg_fmt['paper']}** ({formato_escolhido})."
                )

                # --- PRÉVIA VISUAL FIEL DA 1ª FOLHA ANTES DE GERAR O PDF ---
                larg_mm = 297 if cfg_fmt["paper"] == "A4" and cfg_fmt["ori"] == "L" else (
                    210 if cfg_fmt["paper"] == "A4" else (420 if cfg_fmt["ori"] == "L" else 297)
                )
                alt_mm = 210 if cfg_fmt["paper"] == "A4" and cfg_fmt["ori"] == "L" else (
                    297 if cfg_fmt["paper"] == "A4" else (297 if cfg_fmt["ori"] == "L" else 420)
                )
                cel_w_mm = round((larg_mm - 16) / cfg_fmt["cols"])
                cel_h_mm = round((alt_mm - 16) / cfg_fmt["rows"])

                aspect_folha = larg_mm / alt_mm
                prev_h = 220
                prev_w = int(prev_h * aspect_folha)
                if prev_w > 340:
                    prev_w = 340
                    prev_h = int(prev_w / aspect_folha)

                celulas_html = ""
                for i_cel in range(por_folha):
                    if i_cel < len(fila_impressao_etq):
                        item_prev = fila_impressao_etq[i_cel]
                        p_de_txt = f"DE {fmt_brl(item_prev['Preco_De'])}" if item_prev["Preco_De"] > item_prev[
                            "Preco_Por"] else ""
                        p_por_txt = fmt_brl(item_prev["Preco_Por"]).replace("R$ ", "") if item_prev[
                                                                                              "Preco_Por"] > 0 else "OFERTA"
                        selo_prev = (
                            f"<span style='background:#FACC15; color:#111827; font-size:0.6rem; font-weight:800; "
                            f"padding:1px 4px; border-radius:3px;'>{item_prev['Desconto_Pct']}% OFF</span>"
                            if item_prev["Desconto_Pct"] > 0 else ""
                        )
                        cod_red_prev = f"COD. {item_prev['Código Reduzido']}" if item_prev.get(
                            "Código Reduzido") else ""
                        ean_prev = item_prev.get("EAN", "")

                        celulas_html += (
                            f"<div style='border:1px dashed #6B7280; background:#FFFFFF; color:#111827; "
                            f"padding:4px; display:flex; flex-direction:column; justify-content:space-between; "
                            f"text-align:center; overflow:hidden; border-radius:2px;'>"
                            f"<div style='background:#D91E18; color:#FFFFFF; font-size:0.55rem; font-weight:800; padding:2px; border-radius:2px;'>APROVEITE!</div>"
                            f"<div style='display:flex; justify-content:flex-end; margin-top:2px;'>{selo_prev}</div>"
                            f"<div style='font-size:0.58rem; font-weight:800; line-height:1.1; margin:2px 0; "
                            f"white-space:nowrap; overflow:hidden; text-overflow:ellipsis;'>{item_prev['Produto']}</div>"
                            f"<div>"
                            f"<div style='font-size:0.48rem; color:#6B7280; text-decoration:line-through;'>{p_de_txt}</div>"
                            f"<div style='font-size:0.85rem; font-weight:900; color:#111827; line-height:1.0;'>{p_por_txt}</div>"
                            f"<div style='font-size:0.42rem; font-weight:700; color:#111827;'>CADA</div>"
                            f"</div>"
                            f"<div style='text-align:right; font-size:0.38rem; color:#374151; line-height:1.1; border-top:1px dotted #D1D5DB; padding-top:2px;'>"
                            f"<div style='font-weight:700;'>|||||||||||||</div>"
                            f"<div>{ean_prev}</div>"
                            f"<div style='font-weight:800;'>{cod_red_prev}</div>"
                            f"</div>"
                            f"</div>"
                        )
                    else:
                        celulas_html += (
                            "<div style='border:1px dashed #9CA3AF; background:#E5E7EB; color:#6B7280; "
                            "display:flex; align-items:center; justify-content:center; font-size:0.5rem; "
                            "border-radius:2px;'>Espaço livre</div>"
                        )

                with st.expander("👁️ Prévia do tamanho e da folha antes de baixar", expanded=True):
                    st.caption(
                        f"Papel: **{cfg_fmt['paper']} ({'Horizontal' if cfg_fmt['ori'] == 'L' else 'Vertical'})** • "
                        f"Folha: **{larg_mm}×{alt_mm} mm** • "
                        f"Cada cartaz/etiqueta: **~{cel_w_mm}×{cel_h_mm} mm** • "
                        f"**{por_folha}** por folha"
                    )
                    st.markdown(
                        f"<div style='display:flex; justify-content:center; padding:12px 0;'>"
                        f"<div style='width:{prev_w}px; height:{prev_h}px; background:#F3F4F6; border:2px solid #7C3AED; "
                        f"border-radius:6px; padding:6px; display:grid; "
                        f"grid-template-columns:repeat({cfg_fmt['cols']}, 1fr); "
                        f"grid-template-rows:repeat({cfg_fmt['rows']}, 1fr); gap:4px; "
                        f"box-shadow:0 8px 20px rgba(0,0,0,0.35);'>"
                        f"{celulas_html}"
                        f"</div></div>",
                        unsafe_allow_html=True,
                    )
                pdf_etiquetas_bytes = gerar_pdf_etiquetas_a4(fila_impressao_etq, formato=formato_escolhido)
                st.download_button(
                    label=f"📄 Baixar PDF {cfg_fmt['paper']} ({total_etq} Etiqueta(s))",
                    data=pdf_etiquetas_bytes,
                    file_name=f"etiquetas_promocao_{loja['nome_loja'].lower().replace(' ', '_')}_{hoje}.pdf",
                    mime="application/pdf",
                    type="primary",
                    use_container_width=True,
                )
            else:
                st.warning("Marque pelo menos 1 item na coluna 'Imprimir?' para gerar o PDF.")
else:
    df = pd.DataFrame()
    st.info("Nenhum produto cadastrado ainda nesta loja. Clique em '➕ Cadastrar Produto' acima para começar.")

st.divider()
# --- 11. OPERAÇÕES DE RONDA PVPS, BAIXA, EDIÇÃO, RELATÓRIO MENSAL, AUDITORIA E EQUIPE ---
st.session_state.setdefault("scanner_edit_ativo", False)
st.session_state.setdefault("ultimo_id_editado", None)

nomes_abas = []
if not df.empty:
    nomes_abas.append("📋 Ronda PVPS & Conferência Diária")
    nomes_abas.append("📤 Dar Baixa no Estoque")
    if PODE_EDITAR:
        nomes_abas.append("✏️ Editar Produto Salvo")
if PODE_VER_CUSTOS:
    nomes_abas.append("📊 Relatório Mensal")
    nomes_abas.append("📜 Histórico & Auditoria")
if PODE_GERENCIAR_EQUIPE:
    nomes_abas.append("👥 Equipe & Permissões")

if nomes_abas:
    opcoes_itens = (
        {
            f"ID {row['ID']} — [{row['Setor']}] {row['Produto']} (Lote: {row['Lote']} | Qtd: {row['Qtd']} | Val: {row['Validade']})": row
            for _, row in df.iterrows()
        }
        if not df.empty
        else {}
    )

    abas_rodape = st.tabs(nomes_abas)
    idx_aba = 0

    if not df.empty:
        # --- ABA 1: LISTA DE CONFERÊNCIA DIÁRIA (CHECKLIST PVPS POR SETOR) ---
        with abas_rodape[idx_aba]:
            idx_aba += 1
            st.subheader("📋 Lista de Conferência Diária — Ronda PVPS na Gôndola")
            st.caption("Audite os lotes críticos por corredor: puxe o vencimento mais próximo para a frente (**PVPS**), confira se a **placa de promoção** está colada ou retire itens vencidos.")

            df_ronda_total = df[(df["Dias Restantes"] <= 30) | (df["Avariado"] == True)].copy()

            if df_ronda_total.empty:
                st.success("🎉 Nenhum lote crítico (≤ 30 dias) ou avariado pendente de ronda hoje!")
            else:
                setores_ronda = sorted(df_ronda_total["Setor"].unique().tolist())
                rf1, rf2 = st.columns([2.2, 1.8])
                setor_ronda_sel = rf1.selectbox(
                    "📍 Filtrar Ronda por Setor / Corredor:",
                    ["Todos os Setores"] + setores_ronda,
                    key="sel_setor_ronda_pvps",
                )
                status_ronda_sel = rf2.selectbox(
                    "Mostrar:",
                    ["⏳ Apenas Pendentes Hoje", "Todos da Ronda", "✅ Já Conferidos Hoje"],
                    key="sel_status_ronda_pvps",
                )

                df_ronda_escopo = df_ronda_total.copy()
                if setor_ronda_sel != "Todos os Setores":
                    df_ronda_escopo = df_ronda_escopo[df_ronda_escopo["Setor"] == setor_ronda_sel]

                total_escopo = len(df_ronda_escopo)
                conferidos_escopo = int(df_ronda_escopo["Conferido_Hoje"].sum())
                pendentes_escopo = total_escopo - conferidos_escopo
                pct_ronda = (conferidos_escopo / total_escopo * 100.0) if total_escopo > 0 else 100.0

                m_r1, m_r2, m_r3, m_r4 = st.columns(4)
                m_r1.metric("📋 Itens na Ronda", total_escopo)
                m_r2.metric("⏳ Pendentes Hoje", pendentes_escopo)
                m_r3.metric("✅ Conferidos Hoje", conferidos_escopo)
                m_r4.metric("📈 Progresso do Setor", f"{pct_ronda:.0f}%")

                if status_ronda_sel == "⏳ Apenas Pendentes Hoje":
                    df_ronda_exibir = df_ronda_escopo[df_ronda_escopo["Conferido_Hoje"] == False]
                elif status_ronda_sel == "✅ Já Conferidos Hoje":
                    df_ronda_exibir = df_ronda_escopo[df_ronda_escopo["Conferido_Hoje"] == True]
                else:
                    df_ronda_exibir = df_ronda_escopo

                st.divider()

                if df_ronda_exibir.empty:
                    st.success("Todos os lotes deste filtro já foram conferidos na gôndola hoje!")
                else:
                    for _, item_r in df_ronda_exibir.iterrows():
                        id_r = int(item_r["ID"])
                        if item_r["Dias Restantes"] < 0:
                            tarefa_pvps = "⛔ RETIRAR IMEDIATAMENTE DA GÔNDOLA (Produto Vencido)"
                            classe_ronda = "vencido"
                        elif item_r["Avariado"]:
                            tarefa_pvps = "🟣 Conferir embalagem avariada e etiqueta de desconto na área de oferta"
                            classe_ronda = "avariado"
                        elif item_r["Dias Restantes"] <= 7:
                            tarefa_pvps = "🟠 Puxar p/ frente (PVPS) + Colar placa de promoção urgente"
                            classe_ronda = "urgente"
                        else:
                            tarefa_pvps = "🟡 Puxar p/ frente (PVPS) + Verificar placa de oferta"
                            classe_ronda = "alerta"

                        with st.container(border=True):
                            c_info_r, c_acao_r = st.columns([3.2, 2.3])
                            with c_info_r:
                                st.markdown(
                                    f"""
                                                        <div class="vp-ronda-card {classe_ronda}" style="margin-bottom:0;">
                                                            <div class="vp-ronda-titulo">{item_r['Status']} • [{item_r['Setor']}] {item_r['Produto']}</div>
                                                            <div class="vp-ronda-meta">
                                                                Lote: <b>{item_r['Lote']}</b> • Qtd: <b>{item_r['Qtd']} un.</b> • Validade: <b>{item_r['Validade']}</b> ({item_r['Dias Restantes']}d) • {item_r['Ação / Etiqueta']}
                                                            </div>
                                                            <div class="vp-ronda-tarefa" style="margin-top:6px;">
                                                                <b>Checklist:</b> {tarefa_pvps}
                                                            </div>
                                                        </div>
                                                        """,
                                    unsafe_allow_html=True,
                                )

                            with c_acao_r:
                                if item_r["Conferido_Hoje"]:
                                    st.success(f"Auditado: {item_r['Info_Conferencia']}")
                                else:
                                    acao_escolhida_r = st.selectbox(
                                        "Resultado na gôndola:",
                                        [
                                            "PVPS ajustado + Placa de promoção OK",
                                            "PVPS ajustado (lote na frente)",
                                            "Retirado da gôndola p/ descarte/avaria",
                                            "Produto já esgotou na gôndola",
                                        ],
                                        key=f"acao_pvps_{id_r}",
                                        label_visibility="collapsed",
                                    )
                                    obs_r = st.text_input(
                                        "Obs rápida",
                                        placeholder="Obs opcional (ex: 2 un. na frente)",
                                        key=f"obs_pvps_{id_r}",
                                        label_visibility="collapsed",
                                    )
                                    # --- PROVA REAL NA RONDA PVPS (ANTI-ATALHO) ---
                                    ean_lote_r = str(item_r.get("EAN") or "").strip()
                                    if ean_lote_r.upper() in ("", "NONE", "NAN", "SEM GTIN"):
                                        ean_lote_r = ""

                                    acao_lower_r = str(acao_escolhida_r or "").lower()
                                    sem_produto_na_gondola_r = any(
                                        p in acao_lower_r
                                        for p in (
                                            "zer",
                                            "retirad",
                                            "descart",
                                            "vendid",
                                            "baixa",
                                            "esgot",  # pega "esgotado", "esgotada", "esgotou"
                                            "acab",  # pega "acabou"
                                            "falta",  # pega "em falta", "faltando"
                                            "ruptura",  # pega "ruptura"
                                            "sem estoque",
                                            "sem produto",
                                            "não encontrad",
                                            "nao encontrad",
                                            "vazi",  # pega "gôndola vazia"
                                        )
                                    )

                                    precisa_foto_r = (
                                            (bool(item_r["Avariado"]) or int(item_r["Dias Restantes"]) <= 7)
                                            and not sem_produto_na_gondola_r
                                    )
                                    precisa_ean_r = bool(ean_lote_r) and not sem_produto_na_gondola_r

                                    ean_ok_r = True
                                    foto_ok_r = True
                                    obs_prova_r = obs_r.strip() if obs_r else ""

                                    if sem_produto_na_gondola_r:
                                        st.caption(
                                            "ℹ️ Foto e EAN dispensados: produto informado como zerado, retirado ou descartado.")

                                    if precisa_ean_r:
                                        st.caption(
                                            "🔒 Prova real: bipe ou digite o EAN completo, os últimos 4 dígitos ou o Código Reduzido (6 dígitos) do produto na gôndola:"
                                        )
                                        ean_digitado_r = st.text_input(
                                            "Confirmar EAN:",
                                            key=f"prova_ean_pvps_{id_r}",
                                            placeholder="EAN completo, 4 últimos dígitos ou Código Reduzido",
                                            label_visibility="collapsed",
                                        ).strip()
                                        cod_red_lote_r = formatar_codigo_reduzido(id_r, ean_lote_r)
                                        ean_digitado_limpo = "".join(c for c in ean_digitado_r if c.isdigit())
                                        ean_ok_r = (
                                                ean_digitado_r == ean_lote_r
                                                or ean_digitado_limpo == cod_red_lote_r
                                                or (len(ean_digitado_limpo) >= 4 and ean_lote_r.endswith(
                                            ean_digitado_limpo))
                                        )
                                        if ean_digitado_r and not ean_ok_r:
                                            st.error("EAN ou Código Reduzido não confere com este lote.")

                                    chave_cam_aberta = f"cam_pvps_aberta_{id_r}"
                                    st.session_state.setdefault(chave_cam_aberta, precisa_foto_r)

                                    foto_ok_r = True
                                    if not sem_produto_na_gondola_r:
                                        btn_foto_lbl = (
                                            "📸 Fechar Câmera"
                                            if st.session_state[chave_cam_aberta]
                                            else (
                                                "📸 Tirar Foto (Obrigatória)" if precisa_foto_r else "📸 Tirar Foto (Opcional)"
                                            )
                                        )
                                        if st.button(
                                                btn_foto_lbl,
                                                key=f"btn_abrir_cam_pvps_{id_r}",
                                                use_container_width=True,
                                        ):
                                            st.session_state[chave_cam_aberta] = not st.session_state[chave_cam_aberta]
                                            st.rerun()

                                        if st.session_state[chave_cam_aberta]:
                                            foto_pvps_r = st.camera_input(
                                                "📸 Aponte e clique no botão abaixo para tirar a foto:",
                                                key=f"prova_foto_pvps_{id_r}",
                                            )
                                            foto_ok_r = (foto_pvps_r is not None) if precisa_foto_r else True
                                            if foto_pvps_r is not None:
                                                obs_prova_r = (obs_prova_r + " | [Foto da gôndola anexada]").strip(" |")
                                        elif precisa_foto_r:
                                            foto_ok_r = False

                                    pode_confirmar_r = ean_ok_r and foto_ok_r
                                    texto_btn_r = (
                                        "✅ Confirmar Baixa / Retirada"
                                        if sem_produto_na_gondola_r
                                        else "✅ Marcar Conferido na Gôndola"
                                    )
                                    if st.button(
                                            texto_btn_r,
                                            key=f"btn_conf_pvps_{id_r}",
                                            type="primary",
                                            use_container_width=True,
                                            disabled=not pode_confirmar_r,
                                    ):
                                        if precisa_ean_r:
                                            obs_prova_r = (obs_prova_r + " | [EAN confirmado na gôndola]").strip(" |")
                                        elif sem_produto_na_gondola_r:
                                            obs_prova_r = (obs_prova_r + " | [Sem foto/EAN: fora de gôndola]").strip(
                                                " |")

                                        try:
                                            registrar_conferencia_pvps(item_r, acao_escolhida_r, obs_prova_r)
                                            st.session_state.pop(f"cam_pvps_aberta_{id_r}", None)
                                            if sem_produto_na_gondola_r:
                                                _listar_produtos_cache.clear()
                                            nome_user = (
                                                    usuario.get("nome")
                                                    or usuario.get("nome_usuario")
                                                    or usuario.get("usuario")
                                                    or "Operador"
                                            )
                                            st.toast(f"{item_r['Produto']} conferido por {nome_user}!", icon="✅")
                                            st.rerun()
                                        except Exception as e:
                                            st.error(f"Erro ao salvar conferência: {e}")
                            # --- AJUSTE RÁPIDO DE ESTOQUE (MATA TRABALHO DUPLO) ---
                            st.caption("Ajuste rápido (se já vendeu no caixa):")
                            aj1, aj2 = st.columns([1.4, 1.4])
                            if aj1.button(
                                    "🧹 Zerar Lote",
                                    key=f"btn_zerar_pvps_{id_r}",
                                    use_container_width=True,
                            ):
                                dar_baixa_produto(
                                    item_r,
                                    int(item_r["Qtd"]),
                                    "Vendido (Preço Normal)" if item_r["Dias Restantes"] > 30 and not
                                    item_r["Avariado"] else "Vendido em Promoção (Prejuízo Evitado)",
                                    "Lote zerado diretamente na Ronda PVPS",
                                )
                                st.toast(f"Lote de {item_r['Produto']} zerado!", icon="🧹")
                                st.rerun()

                            nova_qtd_r = aj2.number_input(
                                "Qtd real",
                                min_value=0,
                                max_value=int(item_r["Qtd"]),
                                value=int(item_r["Qtd"]),
                                step=1,
                                key=f"num_aj_pvps_{id_r}",
                                label_visibility="collapsed",
                            )
                            if st.button(
                                    "📉 Atualizar Qtd",
                                    key=f"btn_aj_pvps_{id_r}",
                                    use_container_width=True,
                                    disabled=(int(nova_qtd_r) == int(item_r["Qtd"])),
                            ):
                                qtd_vendida = int(item_r["Qtd"]) - int(nova_qtd_r)
                                if qtd_vendida > 0:
                                    dar_baixa_produto(
                                        item_r,
                                        qtd_vendida,
                                        "Vendido (Preço Normal)" if item_r["Dias Restantes"] > 30 and not
                                        item_r["Avariado"] else "Vendido em Promoção (Prejuízo Evitado)",
                                        f"Ajuste rápido na Ronda PVPS (restou {int(nova_qtd_r)} un.)",
                                    )
                                    st.toast(f"Abatido {qtd_vendida} un. de {item_r['Produto']}!", icon="📉")
                                    st.rerun()

                if PODE_VER_CUSTOS and conferencias_hoje_map:
                    with st.expander("👑 Resumo de Auditoria da Equipe Hoje"):
                        resumo_aud_eq = {}
                        for info_c in conferencias_hoje_map.values():
                            usr_c = info_c["usuario"]
                            resumo_aud_eq[usr_c] = resumo_aud_eq.get(usr_c, 0) + 1
                        df_res_eq = pd.DataFrame([
                            {"Colaborador": k, "Lotes Conferidos Hoje": v}
                            for k, v in sorted(resumo_aud_eq.items(), key=lambda x: x[1], reverse=True)
                        ])
                        st.dataframe(df_res_eq, use_container_width=True, hide_index=True)

        # --- ABA 2: DAR BAIXA NO ESTOQUE ---
        with abas_rodape[idx_aba]:
            idx_aba += 1
            item_escolhido_baixa = st.selectbox("Selecione o lote para dar baixa:", list(opcoes_itens.keys()), key="sel_baixa")
            dados_baixa = opcoes_itens[item_escolhido_baixa]

            with st.form("form_baixa_motivo"):
                b1, b2, b3 = st.columns([1.2, 2.3, 2.5])
                qtd_baixa = b1.number_input(
                    "Qtd a baixar",
                    min_value=1,
                    max_value=int(dados_baixa["Qtd"]),
                    value=int(dados_baixa["Qtd"]),
                    step=1,
                )
                motivo_baixa = b2.selectbox(
                    "Motivo da baixa *",
                    [
                        "Vendido em Promoção (Prejuízo Evitado)",
                        "Vendido (Preço Normal)",
                        "Avaria / Embalagem Danificada (Perda)",
                        "Perda / Vencido / Descarte",
                        "Ajuste de Inventário",
                    ],
                )
                obs_baixa = b3.text_input("Observação (opcional)", placeholder="Ex: Etiqueta 25% OFF na ponta de gôndola")

                if st.form_submit_button("✅ Confirmar Baixa e Registrar Auditoria", type="primary"):
                    dar_baixa_produto(dados_baixa, qtd_baixa, motivo_baixa, obs_baixa)
                    st.success(f"Baixa de {qtd_baixa} un. registrada ({motivo_baixa})!")
                    st.rerun()

        # --- ABA 3: EDITAR PRODUTO SALVO ---
        if PODE_EDITAR:
            with abas_rodape[idx_aba]:
                idx_aba += 1
                item_escolhido_edit = st.selectbox("Selecione o produto que deseja alterar:", list(opcoes_itens.keys()), key="sel_edit")
                dados_item = opcoes_itens[item_escolhido_edit]
                id_edit_atual = int(dados_item["ID"])

                if st.session_state["ultimo_id_editado"] != id_edit_atual:
                    st.session_state["ultimo_id_editado"] = id_edit_atual
                    st.session_state["edit_ean_input"] = str(dados_item.get("EAN") or "").strip()
                    st.session_state["scanner_edit_ativo"] = False

                col_ee1, col_ee2 = st.columns([2.4, 1.6])
                with col_ee1:
                    novo_ean = st.text_input(
                        "📟 Código de Barras / EAN:",
                        placeholder="Editar EAN aqui ou bipar...",
                        key="edit_ean_input",
                        on_change=on_edit_ean_alterado,
                    )
                with col_ee2:
                    st.write("")
                    st.write("")
                    lbl_cam_edit = "⏹️ Fechar Câmera" if st.session_state["scanner_edit_ativo"] else "📷 Bipar EAN"
                    if st.button(lbl_cam_edit, key="btn_cam_edit", use_container_width=True, type="secondary" if st.session_state["scanner_edit_ativo"] else "primary"):
                        st.session_state["scanner_edit_ativo"] = not st.session_state["scanner_edit_ativo"]
                        st.rerun()

                if st.session_state["scanner_edit_ativo"]:
                    renderizar_leitor_ao_vivo(alvo_placeholder="editar ean aqui", widget_id="reader_edit")

                with st.form("form_edicao"):
                    e1, e2, e3, e4, e5, e6 = st.columns([2.8, 1.8, 1, 1.3, 1.3, 1.8])
                    novo_nome = e1.text_input("Nome do Produto", value=dados_item["Produto"])
                    novo_lote = e2.text_input("Lote", value=dados_item["Lote"])
                    nova_qtd = e3.number_input("Qtd", min_value=1, value=int(dados_item["Qtd"]), step=1)
                    novo_custo = e4.number_input("Custo (R$)", min_value=0.0, value=float(dados_item["Custo Unit. (R$)"]), step=0.50, format="%.2f")
                    nova_venda = e5.number_input("Venda (R$)", min_value=0.0, value=float(dados_item["Preço Venda (R$)"]), step=0.50, format="%.2f")
                    nova_validade = e6.date_input("Validade", value=dados_item["Validade_ISO"])

                    setor_atual_ed = dados_item.get("Setor") or "Geral"
                    if setor_atual_ed in SETORES_PADRAO:
                        idx_setor_ed = SETORES_PADRAO.index(setor_atual_ed)
                        custom_init_ed = ""
                    else:
                        idx_setor_ed = SETORES_PADRAO.index("Outro (digitar corredor...)")
                        custom_init_ed = setor_atual_ed

                    es1, es2 = st.columns([2, 2])
                    ed_setor_sel = es1.selectbox("📍 Setor / Corredor", SETORES_PADRAO, index=idx_setor_ed)
                    ed_setor_custom = es2.text_input("Corredor personalizado (se 'Outro'):", value=custom_init_ed)

                    novo_avariado = st.checkbox(
                        "📦 Marcar como Produto Avariado (destinar para promoção)",
                        value=bool(dados_item["Avariado"]),
                    )

                    if st.form_submit_button("✅ Salvar Alterações", type="primary"):
                        if novo_nome.strip():
                            setor_final_ed = resolver_setor_escolhido(ed_setor_sel, ed_setor_custom)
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
                                setor=setor_final_ed,
                            )
                            st.success("Produto atualizado com sucesso!")
                            st.rerun()
                        else:
                            st.error("O nome do produto não pode ficar em branco.")

    if PODE_VER_CUSTOS:
        # --- ABA: RELATÓRIO MENSAL DE PERDAS VS. PREJUÍZO EVITADO ---
        with abas_rodape[idx_aba]:
            idx_aba += 1
            st.subheader("📊 Fechamento Mensal — Perdas vs. Prejuízo Evitado")

            if logs_auditoria:
                df_rel = pd.DataFrame(logs_auditoria)
                dt_local = pd.to_datetime(df_rel["criado_em"]).dt.tz_convert("America/Sao_Paulo")
                df_rel["Mes_Ano"] = dt_local.dt.strftime("%Y-%m")
                df_rel["Mes_Label"] = dt_local.dt.strftime("%m/%Y")
                df_rel["Data_Fmt"] = dt_local.dt.strftime("%d/%m/%Y %H:%M")
                df_rel["valor_total"] = pd.to_numeric(df_rel["valor_total"], errors="coerce").fillna(0.0)
                df_rel["quantidade"] = pd.to_numeric(df_rel["quantidade"], errors="coerce").fillna(0).astype(int)

                mes_atual_key = hoje.strftime("%Y-%m")
                meses_disponiveis = sorted(df_rel["Mes_Ano"].unique().tolist(), reverse=True)
                if mes_atual_key not in meses_disponiveis:
                    meses_disponiveis.insert(0, mes_atual_key)

                mapa_meses = {m: f"{m[5:7]}/{m[0:4]}" for m in meses_disponiveis}
                col_m1, col_m2 = st.columns([2, 3])
                mes_escolhido = col_m1.selectbox(
                    "Selecione o mês de referência:",
                    meses_disponiveis,
                    format_func=lambda x: mapa_meses[x],
                    key="sel_mes_relatorio",
                )

                df_mes = df_rel[df_rel["Mes_Ano"] == mes_escolhido]
                baixas_mes = df_mes[df_mes["acao"] == "BAIXA"]

                evitado_mes = float(baixas_mes[baixas_mes["motivo"].astype(str).str.contains("Promoção", na=False)][
                                        "valor_total"].sum())
                qtd_evitado_mes = int(
                    baixas_mes[baixas_mes["motivo"].astype(str).str.contains("Promoção", na=False)]["quantidade"].sum())

                mask_avaria_mes = baixas_mes["motivo"].astype(str).str.contains("Avaria", case=False, na=False)
                mask_vencido_mes = baixas_mes["motivo"].astype(str).str.contains("Perda|Vencido|Descarte", case=False,
                                                                                 na=False) & ~mask_avaria_mes
                mask_perdas_totais_mes = mask_avaria_mes | mask_vencido_mes

                avaria_mes = float(baixas_mes[mask_avaria_mes]["valor_total"].sum())
                qtd_avaria_mes = int(baixas_mes[mask_avaria_mes]["quantidade"].sum())

                vencido_mes = float(baixas_mes[mask_vencido_mes]["valor_total"].sum())
                qtd_vencido_mes = int(baixas_mes[mask_vencido_mes]["quantidade"].sum())

                perda_mes = avaria_mes + vencido_mes
                qtd_perda_mes = qtd_avaria_mes + qtd_vencido_mes

                normal_mes = float(
                    baixas_mes[baixas_mes["motivo"].astype(str).str.contains("Normal", na=False)]["valor_total"].sum())
                entradas_mes = float(df_mes[df_mes["acao"].isin(["CADASTRO", "IMPORTACAO_LOTE"])]["valor_total"].sum())

                total_critico_mes = evitado_mes + perda_mes
                taxa_recuperacao = (evitado_mes / total_critico_mes * 100.0) if total_critico_mes > 0 else 100.0

                rm1, rm2, rm3, rm4, rm5 = st.columns(5)
                rm1.metric("🛡️ Prejuízo Evitado", fmt_brl(evitado_mes), delta=f"{qtd_evitado_mes} un. salvas")
                rm2.metric("⛔ Perda (Vencido)", fmt_brl(vencido_mes),
                           delta=f"-{qtd_vencido_mes} un." if qtd_vencido_mes > 0 else "0 un.", delta_color="inverse")
                rm3.metric("💔 Perda (Avaria)", fmt_brl(avaria_mes),
                           delta=f"-{qtd_avaria_mes} un." if qtd_avaria_mes > 0 else "0 un.", delta_color="inverse")
                rm4.metric("📈 Taxa de Recuperação", f"{taxa_recuperacao:.1f}%",
                           help="Percentual do valor crítico/avariado que foi salvo em promoção em vez de virar perda.")
                rm5.metric("📦 Entradas / Venda Normal", fmt_brl(entradas_mes),
                           delta=f"{fmt_brl(normal_mes)} venda normal")

                st.divider()

                col_g1, col_g2 = st.columns([2.2, 1.3])

                with col_g1:
                    st.markdown("**📅 Evolução Mensal (Lado a Lado)**")
                    baixas_todas = df_rel[df_rel["acao"] == "BAIXA"].copy()
                    if not baixas_todas.empty:
                        baixas_todas["Prejuízo Evitado"] = baixas_todas.apply(
                            lambda r: r["valor_total"] if "Promoção" in str(r.get("motivo") or "") else 0.0, axis=1
                        )
                        baixas_todas["Perda (Vencido)"] = baixas_todas.apply(
                            lambda r: r["valor_total"] if (
                                    ("Perda" in str(r.get("motivo") or "") or "Vencido" in str(
                                        r.get("motivo") or "") or "Descarte" in str(r.get("motivo") or ""))
                                    and "Avaria" not in str(r.get("motivo") or "")
                            ) else 0.0, axis=1
                        )
                        baixas_todas["Avaria"] = baixas_todas.apply(
                            lambda r: r["valor_total"] if "Avaria" in str(r.get("motivo") or "") else 0.0, axis=1
                        )
                        df_ev = (
                            baixas_todas.groupby("Mes_Ano", as_index=False)[
                                ["Prejuízo Evitado", "Perda (Vencido)", "Avaria"]]
                            .sum()
                            .sort_values("Mes_Ano")
                        )
                        df_ev["Mês"] = df_ev["Mes_Ano"].apply(lambda x: f"{x[5:7]}/{x[0:4]}")

                        df_long = df_ev.melt(
                            id_vars=["Mês"],
                            value_vars=["Prejuízo Evitado", "Perda (Vencido)", "Avaria"],
                            var_name="Tipo",
                            value_name="Valor",
                        )
                        df_long["Valor_Txt"] = df_long["Valor"].apply(
                            lambda v: f"R$ {v:,.0f}".replace(",", ".") if v > 0 else ""
                        )

                        escala_cor = alt.Scale(
                            domain=["Prejuízo Evitado", "Perda (Vencido)", "Avaria"],
                            range=["#10B981", "#EF4444", "#A855F7"],
                        )

                        barras = (
                            alt.Chart(df_long)
                            .mark_bar(cornerRadiusTopLeft=6, cornerRadiusTopRight=6, size=32)
                            .encode(
                                x=alt.X("Mês:N", title=None, axis=alt.Axis(labelAngle=0, labelColor="#D1D5DB")),
                                xOffset="Tipo:N",
                                y=alt.Y(
                                    "Valor:Q",
                                    title=None,
                                    axis=alt.Axis(
                                        labelExpr="'R$ ' + format(datum.value, ',.0f')",
                                        labelColor="#9CA3AF",
                                        gridColor="#2A2F45",
                                    ),
                                ),
                                color=alt.Color(
                                    "Tipo:N",
                                    scale=escala_cor,
                                    legend=alt.Legend(title=None, orient="bottom", labelColor="#E5E7EB"),
                                ),
                                tooltip=[
                                    alt.Tooltip("Mês:N", title="Mês"),
                                    alt.Tooltip("Tipo:N", title="Categoria"),
                                    alt.Tooltip("Valor:Q", title="Valor (R$)", format=",.2f"),
                                ],
                            )
                        )

                        textos = (
                            alt.Chart(df_long)
                            .mark_text(dy=-8, fontSize=11, fontWeight="bold", color="#F9FAFB")
                            .encode(
                                x=alt.X("Mês:N"),
                                xOffset="Tipo:N",
                                y=alt.Y("Valor:Q"),
                                text="Valor_Txt:N",
                            )
                        )

                        chart_barras = (
                            (barras + textos)
                            .properties(height=300)
                            .configure_view(strokeOpacity=0)
                            .configure(background="transparent")
                        )
                        st.altair_chart(chart_barras, use_container_width=True)
                    else:
                        st.info("Ainda não há baixas registradas para montar o gráfico mensal.")

                with col_g2:
                    st.markdown(f"**🎯 Proporção em {mapa_meses[mes_escolhido]}**")
                    if (evitado_mes + vencido_mes + avaria_mes) > 0:
                        df_donut = pd.DataFrame([
                            {"Categoria": "Prejuízo Evitado", "Valor": evitado_mes},
                            {"Categoria": "Perda (Vencido)", "Valor": vencido_mes},
                            {"Categoria": "Avaria", "Valor": avaria_mes},
                        ])
                        escala_donut = alt.Scale(
                            domain=["Prejuízo Evitado", "Perda (Vencido)", "Avaria"],
                            range=["#10B981", "#EF4444", "#A855F7"],
                        )
                        chart_donut = (
                            alt.Chart(df_donut)
                            .mark_arc(innerRadius=68, outerRadius=105, cornerRadius=4)
                            .encode(
                                theta=alt.Theta("Valor:Q"),
                                color=alt.Color(
                                    "Categoria:N",
                                    scale=escala_donut,
                                    legend=alt.Legend(title=None, orient="bottom", labelColor="#E5E7EB"),
                                ),
                                tooltip=[
                                    alt.Tooltip("Categoria:N", title="Categoria"),
                                    alt.Tooltip("Valor:Q", title="Valor (R$)", format=",.2f"),
                                ],
                            )
                            .properties(height=300)
                            .configure_view(strokeOpacity=0)
                            .configure(background="transparent")
                        )
                        st.altair_chart(chart_donut, use_container_width=True)
                    else:
                        st.info("Sem dados críticos neste mês.")

                # --- DETALHAMENTO DE PERDAS E AVARIAS POR PRODUTO + MOTIVO ---
                st.markdown(f"**🧾 Detalhamento de Perdas & Avarias em {mapa_meses[mes_escolhido]} (Produto + Motivo)**")
                df_perdas_detalhe = baixas_mes[mask_perdas_totais_mes].copy()
                if not df_perdas_detalhe.empty:
                    def _simplificar_motivo(m):
                        m_str = str(m or "").lower()
                        if "avaria" in m_str or "danificad" in m_str:
                            return "Avaria"
                        if "vencid" in m_str or "descarte" in m_str or "perda" in m_str:
                            return "Vencido"
                        return str(m or "Outro")


                    df_perdas_detalhe["Motivo_Curto"] = df_perdas_detalhe["motivo"].apply(_simplificar_motivo)
                    df_det_exib = df_perdas_detalhe[
                        ["Data_Fmt", "produto_nome", "Motivo_Curto", "quantidade", "valor_total", "detalhes"]
                    ].rename(columns={
                        "Data_Fmt": "Data/Hora",
                        "produto_nome": "Produto",
                        "Motivo_Curto": "Motivo",
                        "quantidade": "Qtd",
                        "valor_total": "Perda (R$)",
                        "detalhes": "Detalhes / Obs",
                    }).sort_values(by="Perda (R$)", ascending=False)

                    st.dataframe(
                        df_det_exib,
                        use_container_width=True,
                        hide_index=True,
                        column_config={"Perda (R$)": st.column_config.NumberColumn(format="R$ %.2f")},
                    )
                else:
                    st.success("Nenhuma perda ou avaria registrada neste mês!")

                col_rk1, col_rk2 = st.columns(2)
                with col_rk1:
                    st.markdown(f"**🔴 Top Perdas (Vencimento) em {mapa_meses[mes_escolhido]}**")
                    df_venc_prod = baixas_mes[mask_vencido_mes]
                    if not df_venc_prod.empty:
                        top_venc = (
                            df_venc_prod.groupby("produto_nome", as_index=False)
                            .agg(Qtd=("quantidade", "sum"), Perda_RS=("valor_total", "sum"))
                            .sort_values(by="Perda_RS", ascending=False)
                            .head(10)
                            .rename(columns={"produto_nome": "Produto", "Perda_RS": "Perda (R$)"})
                        )
                        st.dataframe(
                            top_venc,
                            use_container_width=True,
                            hide_index=True,
                            column_config={"Perda (R$)": st.column_config.NumberColumn(format="R$ %.2f")},
                        )
                    else:
                        st.success("Nenhuma perda por vencimento neste mês!")

                with col_rk2:
                    st.markdown(f"**🟣 Top Avarias Físicas em {mapa_meses[mes_escolhido]}**")
                    df_av_prod = baixas_mes[mask_avaria_mes]
                    if not df_av_prod.empty:
                        top_av = (
                            df_av_prod.groupby("produto_nome", as_index=False)
                            .agg(Qtd=("quantidade", "sum"), Perda_RS=("valor_total", "sum"))
                            .sort_values(by="Perda_RS", ascending=False)
                            .head(10)
                            .rename(columns={"produto_nome": "Produto", "Perda_RS": "Avaria (R$)"})
                        )
                        st.dataframe(
                            top_av,
                            use_container_width=True,
                            hide_index=True,
                            column_config={"Avaria (R$)": st.column_config.NumberColumn(format="R$ %.2f")},
                        )
                    else:
                        st.success("Nenhuma avaria registrada neste mês!")

                if not df_mes.empty:
                    csv_mes = df_mes[
                        ["Data_Fmt", "usuario_nome", "acao", "motivo", "produto_nome", "lote", "quantidade",
                         "valor_total", "detalhes"]].rename(columns={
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

        # --- ABA: HISTÓRICO & AUDITORIA (EXCLUSÃO APENAS ADMIN) ---
        with abas_rodape[idx_aba]:
            idx_aba += 1
            if logs_auditoria:
                df_logs = pd.DataFrame(logs_auditoria)
                dt_logs_local = pd.to_datetime(df_logs["criado_em"]).dt.tz_convert("America/Sao_Paulo")
                df_logs["Mes_Ano"] = dt_logs_local.dt.strftime("%Y-%m")
                df_logs["Data/Hora"] = dt_logs_local.dt.strftime("%d/%m/%Y %H:%M")
                df_logs["acao"] = df_logs["acao"].apply(traduzir_acao)
                df_logs["Responsável"] = df_logs["usuario_nome"] + " (" + df_logs["usuario_cargo"].astype(
                    str).str.capitalize() + ")"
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
                                f"#{row_l['id']} • {row_l['Data/Hora']} | {row_l['acao']} | {row_l['produto_nome']} (Qtd: {row_l['quantidade']} | {fmt_brl(row_l['valor_total'])})": int(row_l["id"])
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

    if PODE_GERENCIAR_EQUIPE:
        with abas_rodape[idx_aba]:
            st.caption(f"Para acessar esta loja, a equipe deve informar o **Código da Loja (`{codigo_exibicao}`)** e a **senha individual** cadastrada abaixo.")
            with st.form("form_novo_usuario"):
                u1, u2, u3 = st.columns([2.5, 2, 1.5])
                nome_usr = u1.text_input("Nome do Funcionário *", placeholder="Ex: Carlos (Repositor)")
                senha_usr = u2.text_input("Senha de acesso nesta loja *", type="password", placeholder="Mínimo 6 caracteres")
                cargo_usr = u3.selectbox("Perfil de Acesso", ["repositor", "gerente", "admin"])

                if st.form_submit_button("➕ Cadastrar Funcionário", type="primary"):
                    if nome_usr.strip() and senha_usr.strip():
                        if len(senha_usr.strip()) < 6:
                            st.error("Use uma senha com pelo menos 6 caracteres.")
                            st.stop()
                        try:
                            supabase.table("usuarios_loja").insert({
                                "loja_id": LOJA_ID,
                                "nome": nome_usr.strip(),
                                "senha": gerar_hash_senha(senha_usr.strip()),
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
                        c_info, c_status, c_senha, c_toggle, c_del = st.columns([2.8, 1.3, 1.4, 1.3, 1.1])
                        c_info.write(f"**{emp['nome']}** • `{emp['cargo']}` • Senha: `••••••`")
                        c_status.write("🟢 Ativo" if ativo_atual else "🔴 Desativado")

                        with c_senha.popover("🔑 Redefinir", use_container_width=True):
                            nova_senha_emp = st.text_input(
                                "Nova senha:",
                                type="password",
                                key=f"nova_senha_usr_{emp_id}",
                                placeholder="Digite a nova senha",
                            )
                            if st.button("Salvar senha", key=f"salvar_senha_usr_{emp_id}", type="primary",
                                         use_container_width=True):
                                if nova_senha_emp.strip():
                                    try:
                                        supabase.table("usuarios_loja").update(
                                            {"senha": gerar_hash_senha(nova_senha_emp.strip())}
                                        ).eq("id", emp_id).eq("loja_id", LOJA_ID).execute()
                                        registrar_auditoria(
                                            acao="EQUIPE",
                                            produto_nome=f"Usuário: {emp['nome']}",
                                            motivo="Senha redefinida",
                                            detalhes=f"Perfil: {emp['cargo']}",
                                        )
                                        st.toast(f"Senha de {emp['nome']} redefinida!", icon="🔑")
                                        st.rerun()
                                    except Exception as err_s:
                                        st.error(f"Erro ao redefinir senha: {err_s}")
                                else:
                                    st.warning("Informe a nova senha.")

                        label_toggle = "⏸️ Desativar" if ativo_atual else "▶️ Reativar"
                        if c_toggle.button(label_toggle, key=f"toggle_usr_{emp_id}", use_container_width=True):
                            novo_status = not ativo_atual
                            supabase.table("usuarios_loja").update({"ativo": novo_status}).eq("id", emp_id).eq(
                                "loja_id", LOJA_ID).execute()
                            registrar_auditoria(
                                acao="EQUIPE",
                                produto_nome=f"Usuário: {emp['nome']}",
                                motivo="Acesso reativado" if novo_status else "Acesso desativado",
                                detalhes=f"Perfil: {emp['cargo']}",
                            )
                            st.toast(f"Acesso de {emp['nome']} {'reativado' if novo_status else 'desativado'}!",
                                     icon="✅")
                            st.rerun()

                        if c_del.button("🗑️ Excluir", key=f"del_usr_{emp_id}", use_container_width=True):
                            supabase.table("usuarios_loja").delete().eq("id", emp_id).eq("loja_id", LOJA_ID).execute()
                            registrar_auditoria(
                                acao="EQUIPE",
                                produto_nome=f"Usuário: {emp['nome']}",
                                motivo="Funcionário removido",
                                detalhes=f"Perfil: {emp['cargo']}",
                            )
                            st.toast(f"{emp['nome']} removido da equipe!", icon="🗑️")
                            st.rerun()
                else:
                    st.info("Nenhum funcionário cadastrado além do acesso principal da loja.")
            except Exception as err_eq:
                st.error(f"Erro ao carregar equipe: {err_eq}")