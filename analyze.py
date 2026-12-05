import glob
import json
import os
import re
import sys
import time

import requests

from config import (
    CHAVE_API,
    BASE_API,
    URL_API,
    PASTA_ENTRADA,
    PASTA_ANALISES,
    DURACAO_PARTE_SEG,
    CONFIG,
)

PROMPT_ANALISE = CONFIG.get(
    "prompt_analise",
    "Analise o vídeo e liste os trechos relevantes. "
    "Responda APENAS com um array JSON com os campos inicio, fim, acao, tags e elementos_visiveis.",
)
HEADERS = {"x-goog-api-key": CHAVE_API}


def enviar_video(caminho):
    tamanho = os.path.getsize(caminho)
    print(f"Enviando {os.path.basename(caminho)} ({tamanho / 1e6:.0f} MB)...")
    inicio = requests.post(
        f"{BASE_API}/upload/v1beta/files",
        headers={
            **HEADERS,
            "X-Goog-Upload-Protocol": "resumable",
            "X-Goog-Upload-Command": "start",
            "X-Goog-Upload-Header-Content-Length": str(tamanho),
            "X-Goog-Upload-Header-Content-Type": "video/mp4",
            "Content-Type": "application/json",
        },
        json={"file": {"display_name": os.path.basename(caminho)}},
        timeout=120,
    )
    inicio.raise_for_status()
    url_upload = inicio.headers["X-Goog-Upload-URL"]

    with open(caminho, "rb") as f:
        envio = requests.post(
            url_upload,
            headers={
                "Content-Length": str(tamanho),
                "X-Goog-Upload-Offset": "0",
                "X-Goog-Upload-Command": "upload, finalize",
            },
            data=f,
            timeout=1800,
        )
    envio.raise_for_status()
    arquivo = envio.json()["file"]

    while arquivo["state"] == "PROCESSING":
        print("  processando no servidor...")
        time.sleep(5)
        arquivo = requests.get(f"{BASE_API}/v1beta/{arquivo['name']}", headers=HEADERS, timeout=60).json()

    if arquivo["state"] != "ACTIVE":
        raise RuntimeError(f"Arquivo não ficou ativo: {arquivo['state']}")
    return arquivo


def analisar(arquivo):
    corpo = {
        "contents": [{
            "parts": [
                {"fileData": {"mimeType": "video/mp4", "fileUri": arquivo["uri"]}},
                {"text": PROMPT_ANALISE},
            ]
        }],
        "generationConfig": {
            "temperature": 0.2,
            "maxOutputTokens": 16000,
            "responseMimeType": "application/json",
        },
    }
    resposta = requests.post(
        URL_API,
        headers={**HEADERS, "Content-Type": "application/json"},
        json=corpo,
        timeout=900,
    )
    if not resposta.ok:
        raise RuntimeError(f"Gemini respondeu {resposta.status_code}: {resposta.text[:400]}")

    dados = resposta.json()
    texto = "".join(p.get("text", "") for p in dados["candidates"][0]["content"]["parts"])
    return json.loads(texto)


def para_segundos(valor):
    if isinstance(valor, (int, float)):
        return float(valor)
    s = str(valor).strip().lower().replace("s", "").replace(",", ".")
    try:
        total = 0.0
        for parte in s.split(":"):
            total = total * 60 + float(parte)
        return total
    except ValueError:
        raise ValueError(f"tempo inválido na resposta: {valor!r}")


def apagar_arquivo(arquivo):
    requests.delete(f"{BASE_API}/v1beta/{arquivo['name']}", headers=HEADERS, timeout=60)


def deslocamento_da_parte(nome):
    m = re.search(r"_parte(\d+)", nome)
    if not m:
        return 0.0
    return (int(m.group(1)) - 1) * DURACAO_PARTE_SEG


def processar(caminho):
    nome = os.path.basename(caminho)
    os.makedirs(PASTA_ANALISES, exist_ok=True)
    saida = os.path.join(PASTA_ANALISES, os.path.splitext(nome)[0] + ".json")
    deslocamento = deslocamento_da_parte(nome)

    print(f"\n{nome}")
    arquivo = enviar_video(caminho)
    trechos = None
    try:
        for tentativa in range(1, 6):
            try:
                trechos = analisar(arquivo)
                break
            except RuntimeError as erro:
                if "503" not in str(erro) and "429" not in str(erro):
                    raise
                espera = 30 * tentativa
                print(f"Modelo ocupado, tentando de novo em {espera}s ({tentativa}/5)...")
                time.sleep(espera)
        if trechos is None:
            raise RuntimeError("Modelo continuou indisponível após 5 tentativas.")
    finally:
        apagar_arquivo(arquivo)

    with open(saida, "w", encoding="utf-8") as f:
        json.dump(trechos, f, ensure_ascii=False, indent=2)

    for t in trechos:
        t["inicio"] = round(para_segundos(t["inicio"]) + deslocamento, 1)
        t["fim"] = round(para_segundos(t["fim"]) + deslocamento, 1)
        t["arquivo_origem"] = nome

    with open(saida, "w", encoding="utf-8") as f:
        json.dump(trechos, f, ensure_ascii=False, indent=2)

    print(f"Trechos encontrados: {len(trechos)}")
    print(f"Salvo em: {saida}")


if __name__ == "__main__":
    if not CHAVE_API:
        raise SystemExit("Defina a variável GEMINI_API_KEY antes de rodar.")

    if len(sys.argv) > 1:
        alvos = sys.argv[1:]
    else:
        alvos = []
        for caminho in sorted(glob.glob(os.path.join(PASTA_ENTRADA, "*_parte*.mp4"))):
            nome = os.path.splitext(os.path.basename(caminho))[0]
            if not os.path.exists(os.path.join(PASTA_ANALISES, nome + ".json")):
                alvos.append(caminho)

    if not alvos:
        print("Nenhuma parte pendente para analisar.")
    for alvo in alvos:
        processar(alvo)
    print("\nPronto.")
