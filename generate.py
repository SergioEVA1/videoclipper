import asyncio
import glob
import json
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
import unicodedata
from datetime import datetime

import edge_tts
import requests
from mutagen.mp3 import MP3
from PIL import Image, ImageDraw, ImageFont

from config import (
    CHAVE_API,
    URL_API,
    PASTA_ENTRADA,
    PASTA_ANALISES,
    PASTA_SAIDA,
    HISTORICO_TEMAS,
    CLIPES_USADOS,
    FONTE_LEGENDA,
    NOMES_PERSONAGENS,
    MARCADORES_TELA,
    FRASES_FINAIS,
    QUANTIDADE_VIDEOS,
    DURACAO_PARTE_SEG,
    VOZ,
    CONFIG,
)

NUM_CENAS = 10
MIN_PALAVRAS_CENA = 10
MIN_PALAVRAS_TOTAL = 100
MIN_SEGUNDOS_VIDEO = 40
MAX_SEGUNDOS_VIDEO = 60
ACELERACAO_MAX_PCT = 25
TEMAS_POR_PESQUISA = 3
MAX_RODADAS_PESQUISA = 30
MINIMO_TRECHOS_LIVRES = 8
MIN_TRECHOS_POR_FOCO = 2
MIN_RELEVANCIA_TRECHO = 1
DURACAO_MIN_TRECHO = 2.0
SEG_MAX = 4.0
AMPLITUDE_ZOOM = 0.35

LARGURA, ALTURA, FPS = 1080, 1920, 30
PALAVRAS_POR_LEGENDA = 4
LARGURA_MAX_TEXTO = 840
TAMANHO_LEGENDA = 88
TAMANHO_TITULO = 76
Y_LEGENDA = 1350
Y_TITULO = 180

STOPWORDS = {
    "o", "a", "os", "as", "de", "do", "da", "dos", "das", "e", "em", "no", "na",
    "um", "uma", "para", "com", "por", "que",
}

PROMPT_PADRAO_TEMAS = """Você cria roteiros curtos de vídeo vertical, em português do Brasil, usando SOMENTE os trechos reais listados abaixo.

Cada trecho está no formato: id | duração | ação | elementos | marcas de tela.
"marcas de tela" são elementos que aparecem naquele trecho no momento marcado.

Elementos que podem ser citados nas falas (são os ÚNICOS permitidos):
{gravados}

Gere exatamente {quantidade} temas. Cada tema tem um PROTAGONISTA obrigatório. Um tema por protagonista, na ordem dada:
{focos}

Temas já produzidos (não repita assunto nem título):
{usados}

Para cada tema, responda com:
- "foco": exatamente o nome do protagonista
- "titulo": até 6 palavras
- "palavras_chave": de 3 a 5 termos relevantes
- "cenas": exatamente {num_cenas} falas, cada uma um TEXTO simples. Cada fala tem de {min_palavras} a 25 palavras. A primeira é um gancho. O total deve ficar entre {min_total} e 150 palavras.
- "clipes": exatamente {num_cenas} listas de ids, com 1 a 2 ids cada. Priorize trechos onde o protagonista aparece.

Regras:
- use apenas ids da lista abaixo e não repita id dentro do mesmo vídeo
- cite apenas elementos da lista de elementos permitidos
- cite apenas o que está registrado no trecho escolhido
- se a fala citar um elemento de marca de tela, o trecho escolhido precisa ter essa marca
- não escreva chamadas para comentar, seguir ou curtir; isso é feito no fim do vídeo

Responda APENAS com um array JSON, sem explicações e sem markdown.

Trechos:
{indice}"""

PROMPT_REESCREVER = """Reescreva a fala abaixo, em português do Brasil, citando apenas o que está registrado no trecho.

O que está registrado no trecho: {registro}

Fala original: {fala}

Nomes que NÃO podem aparecer na nova fala: {proibidos}

Mantenha o mesmo papel na história, com entre {min} e 25 palavras, estilo direto. Responda apenas com o texto da fala, sem aspas e sem explicações."""

PROMPT_ENXUGAR = """Enxugue as falas abaixo, em português do Brasil, para ficarem mais curtas e diretas.

Regras obrigatórias:
- mantenha o mesmo assunto e as mesmas ideias de cada fala
- mantenha a mesma ordem e a mesma quantidade de falas ({n})
- mantenha os mesmos nomes de elementos, sem trocar nem acrescentar nenhum
- não invente informações novas

Falas originais:
{falas}

Responda APENAS com um array JSON com {n} strings, sem explicações e sem markdown."""

PROMPT_TEMAS = CONFIG.get("prompt_roteiro", PROMPT_PADRAO_TEMAS)
HEADERS = {"x-goog-api-key": CHAVE_API}


def mostrar_progresso(pct, etapa):
    pct = max(0.0, min(100.0, pct))
    cheio = int(pct / 100 * 30)
    barra = "#" * cheio + "-" * (30 - cheio)
    print(f"\r  [{barra}] {pct:5.1f}% {etapa:<32}", end="", flush=True)
    if pct >= 100:
        print()


def carregar_json(caminho, padrao):
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            return json.load(f)
    return padrao


def salvar_json(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)


def chave(texto):
    sem_acento = unicodedata.normalize("NFKD", str(texto).lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sem_acento)


def normalizar_texto(texto):
    sem_acento = unicodedata.normalize("NFKD", str(texto).lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", sem_acento).strip()


def palavras_relevantes(texto):
    sem_acento = unicodedata.normalize("NFKD", str(texto).lower()).encode("ascii", "ignore").decode()
    return set(re.findall(r"[a-z0-9]+", sem_acento)) - STOPWORDS


def chave_titulo(titulo):
    return normalizar_texto(titulo)


def nome_arquivo_seguro(texto, limite=90):
    limpo = re.sub(r'[\\/:*?"<>|]+', "", texto).strip()
    limpo = re.sub(r"\s+", " ", limpo)
    return limpo[:limite].rstrip(" .")


def caminho_saida_unico(plano):
    os.makedirs(PASTA_SAIDA, exist_ok=True)
    base = nome_arquivo_seguro(f"{plano['foco']} - {plano['titulo']}")
    caminho = os.path.join(PASTA_SAIDA, base + ".mp4")
    n = 2
    while os.path.exists(caminho):
        caminho = os.path.join(PASTA_SAIDA, f"{base} ({n}).mp4")
        n += 1
    return caminho


def marcas_citadas(fala):
    fala_n = f" {normalizar_texto(fala)} "
    return [k for k, termos in MARCADORES_TELA.items()
            if any(f" {normalizar_texto(t)} " in fala_n for t in [k] + [termos] if isinstance(t, str))]


def marca_da_fala(fala, grupo):
    for k in marcas_citadas(fala):
        for c in grupo:
            if k in c["marcas"]:
                return k
    return None


def carregar_clipes():
    clipes = []
    for caminho in sorted(glob.glob(os.path.join(PASTA_ANALISES, "*.json"))):
        for t in carregar_json(caminho, []):
            if "menu" in str(t.get("acao", "")).lower():
                continue
            arquivo = t["arquivo_origem"]
            caminho_video = os.path.join(PASTA_ENTRADA, arquivo)
            if not os.path.exists(caminho_video):
                continue
            m = re.search(r"_parte(\d+)", arquivo)
            offset = (int(m.group(1)) - 1) * DURACAO_PARTE_SEG if m else 0.0

            fim = float(t["fim"])
            inicio = float(t["inicio"])
            duracao = fim - inicio
            if duracao <
