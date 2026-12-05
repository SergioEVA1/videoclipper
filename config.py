import json
import os

RAIZ = os.path.dirname(os.path.abspath(__file__))
CAMINHO_CONFIG = os.path.join(RAIZ, "config.json")

PASTA_ENTRADA = os.path.join(RAIZ, "entrada")
PASTA_ANALISES = os.path.join(RAIZ, "analises")
PASTA_SAIDA = os.path.join(RAIZ, "saida")
HISTORICO_TEMAS = os.path.join(RAIZ, "historico_temas.json")
CLIPES_USADOS = os.path.join(RAIZ, "clipes_usados.json")
FONTE_LEGENDA = os.path.join(RAIZ, "fonte.ttf")

CHAVE_API = os.environ.get("GEMINI_API_KEY")
MODELO = "gemini-3.5-flash-lite"
BASE_API = "https://generativelanguage.googleapis.com"
URL_API = f"{BASE_API}/v1beta/models/{MODELO}:generateContent"


def carregar_config():
    if not os.path.exists(CAMINHO_CONFIG):
        raise SystemExit(f"config.json não encontrado em {CAMINHO_CONFIG}")
    with open(CAMINHO_CONFIG, encoding="utf-8") as f:
        return json.load(f)


CONFIG = carregar_config()

NOMES_PERSONAGENS = CONFIG.get("nomes_personagens", [])
SINONIMOS = CONFIG.get("sinonimos", {})
IGNORAR_NOMES = CONFIG.get("ignorar_nomes", [])
MARCADORES_TELA = CONFIG.get("marcadores_tela", {})
FRASES_FINAIS = CONFIG.get("frases_finais", [])
MAPAS_POR_ARQUIVO = CONFIG.get("mapas_por_arquivo", {})

QUANTIDADE_VIDEOS = CONFIG.get("quantidade_videos", 2)
DURACAO_PARTE_SEG = CONFIG.get("duracao_parte_seg", 540.0)
VOZ = CONFIG.get("voz", "pt-BR-AntonioNeural")
