import glob
import json
import os
import re
import subprocess
import tempfile
import time

import requests

from config import (
    CHAVE_API,
    URL_API,
    BASE_API,
    PASTA_ENTRADA,
    PASTA_ANALISES,
    DURACAO_PARTE_SEG,
    CONFIG,
)

HEADERS = {"x-goog-api-key": CHAVE_API}
PAUSA = 3
MAX_SEG = 25.0
MARCADORES = CONFIG.get("marcadores_tela", {})

PROMPT_MARCADOR = """Este é um trecho curto de vídeo.
Procure o elemento: NOME.
Diga em qual segundo, contando a partir do início deste trecho, esse elemento aparece de forma clara na tela.
Se não aparecer claramente, responda null.
Responda APENAS com um objeto JSON neste formato: {"segundo": 3.5} ou {"segundo": null}"""


def offset_do_arquivo(nome):
    m = re.search(r"_parte(\d+)", nome)
    return (int(m.group(1)) - 1) * DURACAO_PARTE_SEG if m else 0.0


def extrair(origem, ini_local, dur, saida):
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", f"{ini_local:.3f}", "-i", origem,
        "-t", f"{dur:.3f}",
        "-vf", "scale=480:-2", "-an",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "32",
        saida,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falhou: {r.stderr[-300:]}")


def enviar(caminho):
    tamanho = os.path.getsize(caminho)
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
            timeout=600,
        )
    envio.raise_for_status()
    arquivo = envio.json()["file"]
    while arquivo["state"] == "PROCESSING":
        time.sleep(3)
        arquivo = requests.get(f"{BASE_API}/v1beta/{arquivo['name']}", headers=HEADERS, timeout=60).json()
    if arquivo["state"] != "ACTIVE":
        raise RuntimeError(f"arquivo não ficou ativo: {arquivo['state']}")
    return arquivo


def apagar(arquivo):
    requests.delete(f"{BASE_API}/v1beta/{arquivo['name']}", headers=HEADERS, timeout=60)


def json_seguro(texto):
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip())
    ini, fim = texto.find("{"), texto.rfind("}")
    return json.loads(texto[ini:fim + 1])


def perguntar(arquivo, nome_elemento):
    corpo = {
        "contents": [{"role": "user", "parts": [
            {"fileData": {"mimeType": "video/mp4", "fileUri": arquivo["uri"]}},
            {"text": PROMPT_MARCADOR.replace("NOME", nome_elemento)},
        ]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 512,
                             "responseMimeType": "application/json"},
    }
    for tentativa in range(1, 4):
        r = requests.post(URL_API, headers={**HEADERS, "Content-Type": "application/json"},
                          json=corpo, timeout=300)
        if r.status_code in (429, 503) and tentativa < 3:
            time.sleep(30 * tentativa)
            continue
        if not r.ok:
            raise RuntimeError(f"Gemini {r.status_code}: {r.text[:200]}")
        partes = r.json()["candidates"][0]["content"]["parts"]
        seg = json_seguro("".join(p.get("text", "") for p in partes)).get("segundo")
        return None if seg is None else float(seg)
    raise RuntimeError("Gemini indisponível")


def processar_arquivo(caminho):
    with open(caminho, encoding="utf-8") as f:
        trechos = json.load(f)
    alterou = False
    tmp = tempfile.mkdtemp(prefix="refine_")
    try:
        for t in trechos:
            if t.get("refinado") or "menu" in str(t.get("acao", "")).lower():
                continue
            chaves = [n for n in t.get("elementos_visiveis", []) if n in MARCADORES]
            if not chaves:
                t["refinado"] = True
                alterou = True
                continue

            origem = os.path.join(PASTA_ENTRADA, t["arquivo_origem"])
            ini = float(t["inicio"]) - offset_do_arquivo(t["arquivo_origem"])
            dur = min(float(t["fim"]) - float(t["inicio"]), MAX_SEG)
            recorte = os.path.join(tmp, "recorte.mp4")
            arq = None
            try:
                extrair(origem, ini, dur, recorte)
                arq = enviar(recorte)
                resumo = []
                for nome in chaves:
                    seg = perguntar(arq, MARCADORES[nome])
                    if seg is not None:
                        t.setdefault("marcas", {})[nome] = round(float(t["inicio"]) + seg, 1)
                        resumo.append(f"{nome} em {t['marcas'][nome]}s")
                    else:
                        resumo.append(f"{nome}: não visível")
                t["refinado"] = True
                alterou = True
                print(f"  {t['inicio']}s: " + "; ".join(resumo))
            except Exception as erro:
                print(f"  {t['inicio']}s: falhou ({erro}), tentando depois")
            finally:
                if arq is not None:
                    apagar(arq)
            if alterou:
                with open(caminho, "w", encoding="utf-8") as f:
                    json.dump(trechos, f, ensure_ascii=False, indent=2)
            time.sleep(PAUSA)
    finally:
        for nome in os.listdir(tmp):
            os.remove(os.path.join(tmp, nome))
        os.rmdir(tmp)


if __name__ == "__main__":
    if not CHAVE_API:
        raise SystemExit("Defina a variável GEMINI_API_KEY antes de rodar.")
    for caminho in sorted(glob.glob(os.path.join(PASTA_ANALISES, "*.json"))):
        if caminho.endswith(".bak"):
            continue
        print(f"\n{os.path.basename(caminho)}")
        processar_arquivo(caminho)
    print("\nPronto.")
