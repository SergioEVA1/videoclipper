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
            if duracao < DURACAO_MIN_TRECHO:
                continue

            ini_local = inicio - offset
            marcas = {}
            for k, v in (t.get("marcas") or {}).items():
                if k not in MARCADORES_TELA or v is None:
                    continue
                local = float(v) - offset
                if ini_local <= local <= ini_local + duracao - 0.5:
                    marcas[k] = local

            clipes.append({
                "id": f"c{len(clipes)}",
                "chave": f"{arquivo}@{t['inicio']}-{t['fim']}",
                "arquivo": caminho_video,
                "ini_local": ini_local,
                "dur": duracao,
                "acao": t.get("acao", ""),
                "tags": t.get("tags", []),
                "elementos": [e for e in t.get("elementos_visiveis", []) if isinstance(e, str)],
                "marcas": marcas,
            })
    return clipes


def linha_indice(c):
    tags = ", ".join(c["tags"])
    marcas = ", ".join(sorted(c["marcas"])) or "-"
    return f"{c['id']} | {c['dur']:.0f}s | {c['acao']} | {tags} | marcas: {marcas}"


def contar_elementos(clipes):
    total, nomes = {}, {}
    for c in clipes:
        for nome in c["elementos"]:
            k = chave(nome)
            total[k] = total.get(k, 0) + 1
            nomes.setdefault(k, nome)
    return total, nomes


def focos_disponiveis(clipes, livres):
    total, nomes = contar_elementos(clipes)
    livres_por, _ = contar_elementos(livres)
    return sorted(
        [nomes[k] for k in total if total[k] >= MIN_TRECHOS_POR_FOCO and livres_por.get(k, 0) > 0],
        key=str.lower,
    )


def escolher_focos(clipes, livres, historico, quantidade):
    aparicoes = {}
    for h in historico:
        for f in h.get("focos", []):
            aparicoes[chave(f)] = aparicoes.get(chave(f), 0) + 1
    disponiveis = focos_disponiveis(clipes, livres)
    random.shuffle(disponiveis)
    disponiveis.sort(key=lambda n: aparicoes.get(chave(n), 0) + random.random() * 2)
    return disponiveis[:quantidade]


def chamar_gemini(partes, json_mode=True, temperatura=0.9, max_tokens=8192):
    generation = {"temperature": temperatura, "maxOutputTokens": max_tokens}
    if json_mode:
        generation["responseMimeType"] = "application/json"
    corpo = {"contents": [{"role": "user", "parts": partes}], "generationConfig": generation}
    for tentativa in range(1, 6):
        resposta = requests.post(URL_API, headers={**HEADERS, "Content-Type": "application/json"},
                                 json=corpo, timeout=300)
        if resposta.status_code in (429, 503) and tentativa < 5:
            espera = 30 * tentativa
            print(f"  Modelo ocupado ({resposta.status_code}), tentando em {espera}s...")
            time.sleep(espera)
            continue
        if not resposta.ok:
            raise RuntimeError(f"Modelo respondeu {resposta.status_code}: {resposta.text[:300]}")
        partes_resp = resposta.json()["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in partes_resp)
    raise RuntimeError("Modelo indisponível após as tentativas")


def extrair_json(texto, abre="[", fecha="]"):
    texto = re.sub(r"^```(?:json)?\s*|\s*```$", "", texto.strip())
    ini, fim = texto.find(abre), texto.rfind(fecha)
    if ini == -1 or fim == -1:
        raise ValueError("JSON não encontrado na resposta")
    return json.loads(texto[ini:fim + 1])


def pesquisar_temas(focos, livres, historico, clipes):
    usados = "\n".join(f"- {h['titulo']}" for h in historico[-150:]) or "(nenhum)"
    indice = "\n".join(linha_indice(c) for c in livres)
    _, nomes = contar_elementos(clipes)
    gravados = ", ".join(sorted(nomes.values()))
    instrucao = PROMPT_TEMAS.format(
        quantidade=len(focos),
        gravados=gravados,
        focos="\n".join(f"- {f}" for f in focos),
        num_cenas=NUM_CENAS,
        min_palavras=MIN_PALAVRAS_CENA,
        min_total=MIN_PALAVRAS_TOTAL,
        usados=usados,
        indice=indice,
    )
    return extrair_json(chamar_gemini([{"text": instrucao}]))


def relevancia_trecho(fala, c, foco):
    base = set()
    for txt in [c["acao"]] + list(c["tags"]) + list(c["elementos"]):
        base |= palavras_relevantes(txt)
    pontos = len(palavras_relevantes(fala) & base)
    if marcas_citadas(fala) and any(k in c["marcas"] for k in marcas_citadas(fala)):
        pontos += 3
    if any(chave(e) == chave(foco) for e in c["elementos"]):
        pontos += 2
    return pontos


def escolher_clipes_por_cena(foco, cenas, mapa_ids, reservados):
    livres_todos = [c for c in mapa_ids.values() if c["chave"] not in reservados]
    usados = set()
    resultado = []
    for i, fala in enumerate(cenas, 1):
        candidatos = []
        for c in livres_todos:
            if c["id"] in usados:
                continue
            candidatos.append((relevancia_trecho(fala, c, foco), random.random(), c))
        if not candidatos:
            return None, f"cena {i}: não há trechos livres"
        candidatos.sort(key=lambda x: (-x[0], x[1]))
        melhor_pontos, _, melhor = candidatos[0]
        if melhor_pontos < MIN_RELEVANCIA_TRECHO:
            return None, f"cena {i}: nenhum trecho livre combina com a fala"
        usados.add(melhor["id"])
        resultado.append([melhor])
    return resultado, None


def texto_da_cena(c):
    if isinstance(c, str):
        return c
    if isinstance(c, dict):
        for k in ("texto", "fala", "text", "narracao"):
            if isinstance(c.get(k), str):
                return c[k]
    return None


def validar_tema(bruto, mapa_ids, reservados, focos_pendentes):
    try:
        titulo = bruto["titulo"]
        cenas_brutas = bruto["cenas"]
        foco = bruto["foco"]
    except (KeyError, TypeError) as erro:
        return None, f"faltou {erro}"
    if not isinstance(titulo, str) or not titulo.strip():
        return None, "título vazio"
    if foco not in focos_pendentes:
        return None, f"foco '{foco}' não foi pedido"
    if not isinstance(cenas_brutas, list) or len(cenas_brutas) != NUM_CENAS:
        return None, f"cenas: esperado {NUM_CENAS}"
    cenas = [texto_da_cena(c) for c in cenas_brutas]
    if not all(isinstance(c, str) and c.strip() for c in cenas):
        return None, "cena sem texto"
    cenas = [c.strip() for c in cenas]
    if any(len(c.split()) < MIN_PALAVRAS_CENA for c in cenas):
        return None, f"fala com menos de {MIN_PALAVRAS_CENA} palavras"
    if sum(len(c.split()) for c in cenas) < MIN_PALAVRAS_TOTAL:
        return None, f"roteiro com menos de {MIN_PALAVRAS_TOTAL} palavras"

    clipes, motivo = escolher_clipes_por_cena(foco, cenas, mapa_ids, reservados)
    if clipes is None:
        return None, motivo

    for i, grupo in enumerate(clipes):
        for k in marcas_citadas(cenas[i]):
            if not any(k in c["marcas"] for c in grupo):
                return None, f"cena {i + 1} cita {k} sem trecho que mostre a marca"

    return {
        "titulo": titulo.strip(),
        "foco": foco,
        "palavras_chave": bruto.get("palavras_chave", []),
        "cenas": cenas,
        "clipes": clipes,
    }, None


def registro_do_grupo(grupo):
    partes = []
    for c in grupo:
        partes.extend(c["elementos"])
        partes.extend(c["tags"])
        partes.append(c["acao"])
    return partes


def nomes_proibidos_na_fala(fala, grupo, nomes_gravados):
    fala_n = f" {normalizar_texto(fala)} "
    registro_n = f" {' '.join(normalizar_texto(p) for p in registro_do_grupo(grupo))} "
    erros = []
    for nome in nomes_gravados:
        n = normalizar_texto(nome)
        if len(n) < 4:
            continue
        if f" {n} " in fala_n and f" {n} " not in registro_n:
            erros.append(nome)
    return erros


def revisar_plano(plano, nomes_gravados):
    print("  Conferindo narração com o registro dos trechos...")
    for i, grupo in enumerate(plano["clipes"]):
        fala = plano["cenas"][i]
        erros = nomes_proibidos_na_fala(fala, grupo, nomes_gravados)
        if not erros:
            continue
        print(f"  Cena {i + 1} cita {', '.join(erros)} fora do registro. Reescrevendo.")
        nova = reescrever_fala(fala, grupo, erros)
        if nova is None or nomes_proibidos_na_fala(nova, grupo, nomes_gravados):
            print("  Não foi possível corrigir a cena. Tema descartado.")
            return False
        plano["cenas"][i] = nova
    if sum(len(c.split()) for c in plano["cenas"]) < MIN_PALAVRAS_TOTAL:
        print("  Roteiro ficou curto após a revisão. Tema descartado.")
        return False
    return True


def reescrever_fala(fala, grupo, proibidos):
    registro = "; ".join(p for p in registro_do_grupo(grupo) if p) or "(sem registro)"
    prompt = (PROMPT_REESCREVER.replace("{registro}", registro)
              .replace("{fala}", fala)
              .replace("{proibidos}", ", ".join(proibidos))
              .replace("{min}", str(MIN_PALAVRAS_CENA)))
    texto = chamar_gemini([{"text": prompt}], json_mode=False, temperatura=0.7, max_tokens=400).strip().strip('"')
    n = len(texto.split())
    if n < MIN_PALAVRAS_CENA or n > 30:
        return None
    return texto


def obter_temas(quantidade, clipes, usados, foco_manual=None):
    historico = carregar_json(HISTORICO_TEMAS, [])
    reservados = set(usados)
    aceitos = []
    titulos_usados = {chave_titulo(h.get("titulo", "")) for h in historico}
    _, nomes_map = contar_elementos(clipes)
    nomes_gravados = list(nomes_map.values())

    for _ in range(MAX_RODADAS_PESQUISA):
        if len(aceitos) >= quantidade:
            break
        livres = [c for c in clipes if c["chave"] not in reservados]
        if len(livres) < MINIMO_TRECHOS_LIVRES:
            print("Poucos trechos livres para novos vídeos.")
            break

        if foco_manual:
            if foco_manual not in focos_disponiveis(clipes, livres):
                print(f"  '{foco_manual}' não tem trechos livres suficientes.")
                break
            focos = [foco_manual]
            if aceitos:
                break
        else:
            ja = {p["foco"] for p in aceitos}
            focos = [f for f in escolher_focos(clipes, livres, historico, quantidade + 3) if f not in ja]
            focos = focos[:min(TEMAS_POR_PESQUISA, quantidade - len(aceitos))]
        if not focos:
            print("Sem protagonistas disponíveis com trechos livres.")
            break

        print(f"  Pedindo temas para: {', '.join(focos)}")
        try:
            brutos = pesquisar_temas(focos, livres, historico, clipes)
        except Exception as erro:
            print(f"Pesquisa de temas falhou ({erro}). Tentando de novo...")
            time.sleep(10)
            continue

        mapa_ids = {c["id"]: c for c in livres}
        pendentes = set(focos)
        for bruto in brutos:
            if len(aceitos) >= quantidade:
                break
            titulo_bruto = bruto.get("titulo", "?") if isinstance(bruto, dict) else "?"
            plano, motivo = validar_tema(bruto, mapa_ids, reservados, pendentes)
            if plano is None:
                print(f"  Tema '{titulo_bruto}' descartado: {motivo}.")
                continue
            if chave_titulo(plano["titulo"]) in titulos_usados:
                print(f"  Tema '{plano['titulo']}' descartado: título repetido.")
                continue
            if not revisar_plano(plano, nomes_gravados):
                continue

            titulos_usados.add(chave_titulo(plano["titulo"]))
            historico.append({"titulo": plano["titulo"], "focos": [plano["foco"]]})
            salvar_json(HISTORICO_TEMAS, historico)
            for grupo in plano["clipes"]:
                for c in grupo:
                    if not c["marcas"]:
                        reservados.add(c["chave"])
            pendentes.discard(plano["foco"])
            aceitos.append(plano)
            print(f"Tema aceito: {plano['titulo']} (protagonista: {plano['foco']})")
    return aceitos


async def sintetizar_uma_vez(texto, arquivo_audio, rate):
    comunicado = edge_tts.Communicate(texto, VOZ, rate=rate, boundary="WordBoundary")
    palavras = []
    with open(arquivo_audio, "wb") as f:
        async for chunk in comunicado.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                inicio = chunk["offset"] / 1e7
                fim = inicio + chunk["duration"] / 1e7
                palavras.append({"texto": chunk["text"], "inicio": inicio, "fim": fim})
    if os.path.getsize(arquivo_audio) == 0:
        raise RuntimeError("edge-tts não devolveu áudio")
    return palavras


def sintetizar(texto, arquivo_audio, rate="+0%"):
    for tentativa in range(1, 6):
        try:
            return asyncio.run(sintetizar_uma_vez(texto, arquivo_audio, rate))
        except Exception as erro:
            if tentativa == 5:
                raise
            print(f"\n  narração falhou ({erro}), tentando de novo ({tentativa}/5)...")
            time.sleep(5 * tentativa)


def narrar(cenas, tmp, rate="+0%", prefixo="", mostrar=True):
    palavras_por_cena, duracoes, arquivos_audio = [], [], []
    for i, texto in enumerate(cenas):
        nome = f"{prefixo}cena_{i}.mp3"
        arq = os.path.join(tmp, nome)
        palavras = sintetizar(texto, arq, rate)
        d = MP3(arq).info.length
        if not palavras:
            passo = d / max(1, len(texto.split()))
            palavras = [{"texto": t, "inicio": k * passo, "fim": (k + 1) * passo}
                        for k, t in enumerate(texto.split())]
        palavras_por_cena.append(palavras)
        duracoes.append(d)
        arquivos_audio.append(nome)
        if mostrar:
            mostrar_progresso(10 * (i + 1) / len(cenas), f"narração {i + 1}/{len(cenas)}")
    if mostrar:
        print()
    return palavras_por_cena, duracoes, arquivos_audio


def pct_aceleracao(total_s, limite):
    fator = total_s / (limite - 2)
    pct = math.ceil((fator - 1) * 100) + 2
    return max(5, min(ACELERACAO_MAX_PCT, pct))


def enxugar_plano(plano, nomes_gravados):
    try:
        falas = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(plano["cenas"]))
        prompt = PROMPT_ENXUGAR.replace("{n}", str(len(plano["cenas"]))).replace("{falas}", falas)
        novas = extrair_json(chamar_gemini([{"text": prompt}], json_mode=True, temperatura=0.5, max_tokens=4096))
        if not isinstance(novas, list) or len(novas) != len(plano["cenas"]):
            return False
        novas = [str(n).strip() for n in novas]
        if not all(novas):
            return False
        for i, nova in enumerate(novas):
            if nomes_proibidos_na_fala(nova, plano["clipes"][i], nomes_gravados):
                return False
        plano["cenas"] = novas
        return True
    except Exception:
        return False


def ajustar_duracao(plano, tmp, nomes_gravados, limite):
    palavras, duracoes, audios = narrar(plano["cenas"], tmp, "+0%")
    if sum(duracoes) > limite:
        pct = pct_aceleracao(sum(duracoes), limite)
        print(f"  Narração com {sum(duracoes):.1f}s. Acelerando a voz em +{pct}%.")
        palavras, duracoes, audios = narrar(plano["cenas"], tmp, f"+{pct}%")
    if sum(duracoes) > limite:
        print("  Enxugando o texto mantendo o mesmo assunto.")
        if enxugar_plano(plano, nomes_gravados):
            palavras, duracoes, audios = narrar(plano["cenas"], tmp, "+0%")
            if sum(duracoes) > limite:
                pct = pct_aceleracao(sum(duracoes), limite)
                palavras, duracoes, audios = narrar(plano["cenas"], tmp, f"+{pct}%")
        else:
            print("  Não foi possível enxugar sem trocar nomes. Mantendo a versão acelerada.")
    return palavras, duracoes, audios


def planejar(grupo, duracao, marca=None):
    pos = {c["id"]: 0.0 for c in grupo}
    k = 0
    if marca:
        for idx, c in enumerate(grupo):
            if marca in c["marcas"]:
                k = idx
                pos[c["id"]] = max(0.0, min(c["dur"] - 0.5, c["marcas"][marca] - c["ini_local"] - 0.4))
                break
    plano, restante = [], duracao
    while restante > 0.05:
        if all(c["dur"] - pos[c["id"]] < 0.3 for c in grupo):
            pos = {c["id"]: 0.0 for c in grupo}
        c = grupo[k % len(grupo)]
        k += 1
        livre = c["dur"] - pos[c["id"]]
        if livre < 0.3:
            continue
        dur = min(restante, SEG_MAX, livre)
        plano.append((c, pos[c["id"]], dur))
        pos[c["id"]] += dur
        restante -= dur
    return plano


def rodar(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError(f"FFmpeg falhou: {r.stderr[-600:]}")


def cortar_segmento(clip, inicio_no_clipe, dur, saida, zoom_in=True):
    seek = clip["ini_local"] + inicio_no_clipe
    n = max(1, round(dur * FPS))
    if zoom_in:
        expr_zoom = f"1+{AMPLITUDE_ZOOM}*on/{n}"
    else:
        expr_zoom = f"{1 + AMPLITUDE_ZOOM}-{AMPLITUDE_ZOOM}*on/{n}"
    filtro = (
        "[0:v]setpts=PTS-STARTPTS,split=2[bgsrc][fgsrc];"
        f"[bgsrc]scale={LARGURA}:{ALTURA}:force_original_aspect_ratio=increase,"
        f"crop={LARGURA}:{ALTURA},boxblur=20:2[bg];"
        f"[fgsrc]scale={LARGURA}:-2[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2,fps={FPS},"
        f"zoompan=z='{expr_zoom}':x='iw/2-(iw/zoom)/2':y='ih/2-(ih/zoom)/2'"
        f":d=1:s={LARGURA}x{ALTURA}:fps={FPS},"
        "format=yuv420p[v]"
    )
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-ss", f"{seek:.3f}", "-i", clip["arquivo"],
        "-t", f"{dur:.3f}",
        "-filter_complex", filtro,
        "-map", "[v]", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        saida,
    ]
    rodar(cmd)


def ass_tempo(s):
    h = int(s // 3600)
    m = int(s % 3600 // 60)
    return f"{h}:{m:02d}:{s % 60:05.2f}"


def quebrar_texto(texto, fonte, largura_max, draw):
    linhas, atual = [], []
    for palavra in texto.split():
        teste = " ".join(atual + [palavra])
        if draw.textlength(teste, font=fonte) <= largura_max or not atual:
            atual.append(palavra)
        else:
            linhas.append(" ".join(atual))
            atual = [palavra]
    if atual:
        linhas.append(" ".join(atual))
    return linhas


def destacar_linha(linha, destaques):
    partes = []
    for palavra in linha.split():
        limpa = chave(palavra)
        if limpa and (limpa in destaques or limpa.isdigit()):
            partes.append("{\\c&H0000FFFF&}" + palavra + "{\\c&H00FFFFFF&}")
        else:
            partes.append(palavra)
    return " ".join(partes)


def gerar_ass(caminho, palavras_por_cena, duracoes, titulo, total, extras=()):
    draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    fonte_leg = ImageFont.truetype(FONTE_LEGENDA, TAMANHO_LEGENDA)
    fonte_tit = ImageFont.truetype(FONTE_LEGENDA, TAMANHO_TITULO)

    destaques = set()
    for e in list(extras) + [n for n in NOMES_PERSONAGENS]:
        for w in str(e).split():
            k = chave(w)
            if k:
                destaques.add(k)

    cabecalho = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {LARGURA}
PlayResY: {ALTURA}
WrapStyle: 2

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Legenda,Anton,{TAMANHO_LEGENDA},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,8,0,5,40,40,0,1
Style: Titulo,Anton,{TAMANHO_TITULO},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,7,0,8,40,40,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    linhas_ass = []
    titulo_linhas = "\\N".join(quebrar_texto(titulo.upper(), fonte_tit, LARGURA_MAX_TEXTO, draw))
    linhas_ass.append(
        f"Dialogue: 0,{ass_tempo(0)},{ass_tempo(total)},Titulo,,0,0,0,,"
        f"{{\\pos(540,{Y_TITULO})}}{titulo_linhas}"
    )

    legendas = []
    inicio_cena = 0.0
    for palavras, d in zip(palavras_por_cena, duracoes):
        for i in range(0, len(palavras), PALAVRAS_POR_LEGENDA):
            grupo = palavras[i:i + PALAVRAS_POR_LEGENDA]
            texto = " ".join(p["texto"] for p in grupo).upper()
            legendas.append([inicio_cena + grupo[0]["inicio"], inicio_cena + grupo[-1]["fim"] + 0.15, texto])
        inicio_cena += d

    for idx, (ini, fim, texto) in enumerate(legendas):
        if idx + 1 < len(legendas):
            fim = min(fim, legendas[idx + 1][0])
        fim = max(fim, ini + 0.05)
        texto = texto.replace("{", "(").replace("}", ")")
        linhas = quebrar_texto(texto, fonte_leg, LARGURA_MAX_TEXTO, draw)
        conteudo = "\\N".join(destacar_linha(l, destaques) for l in linhas)
        linhas_ass.append(
            f"Dialogue: 0,{ass_tempo(ini)},{ass_tempo(fim)},Legenda,,0,0,0,,"
            f"{{\\pos(540,{Y_LEGENDA})}}{conteudo}"
        )

    with open(caminho, "w", encoding="utf-8") as f:
        f.write(cabecalho + "\n".join(linhas_ass) + "\n")


def gerar_legenda_txt(caminho_video, plano, total_s):
    print(f"  Gerando título, descrição e #s para {os.path.basename(caminho_video)}...")
    try:
        narracao = " ".join(plano["cenas"])
        prompt = (
            "Você escreve legendas para um vídeo curto de redes sociais, em português do Brasil.\n\n"
            f"Título do vídeo: {plano['titulo']}\n"
            f"Resumo da narração: {narracao}\n\n"
            "Responda APENAS com um objeto JSON, sem markdown, neste formato: "
            '{"titulo": "título chamativo com até 60 caracteres", '
            '"descricao": "uma ou duas frases curtas", '
            '"hashtags": ["até 11 hashtags relevantes para o tema, sem inventar nomes"]}'
        )
        texto = chamar_gemini([{"text": prompt}], json_mode=True, temperatura=0.8, max_tokens=512)
        dados = extrair_json(texto, abre="{", fecha="}")
        hashtags_modelo = [h if h.startswith("#") else "#" + h for h in dados.get("hashtags", [])]
        todas = []
        for h in ["#shorts"] + hashtags_modelo:
            h = h.lower().replace(" ", "")
            if h not in todas:
                todas.append(h)
        caminho_txt = os.path.splitext(caminho_video)[0] + ".txt"
        with open(caminho_txt, "w", encoding="utf-8") as f:
            f.write(f"TÍTULO:\n{dados.get('titulo', plano['titulo'])}\n\n"
                    f"DESCRIÇÃO:\n{dados.get('descricao', '')}\n\n"
                    f"#s:\n{' '.join(todas[:12])}\n")
        print(f"  Legenda salva: {os.path.basename(caminho_txt)}")
    except Exception as erro:
        print(f"  Aviso: não foi possível gerar a legenda ({erro}). O vídeo foi salvo mesmo assim.")


def processar_video(indice, total, plano, nomes_gravados):
    saida = caminho_saida_unico(plano)
    tmp = tempfile.mkdtemp(prefix="gen_")
    print(f"\n[{indice}/{total}] {plano['titulo']} (protagonista: {plano['foco']})")
    try:
        mostrar_progresso(0, "gerando narração")
        cta = random.choice(FRASES_FINAIS).replace("{foco}", plano["foco"]) if FRASES_FINAIS else ""
        cta_palavras, cta_duracoes, cta_arquivos = (
            narrar([cta], tmp, "+0%", prefixo="cta_", mostrar=False) if cta else ([], [], [])
        )
        limite_historia = MAX_SEGUNDOS_VIDEO - sum(cta_duracoes)

        palavras_por_cena, duracoes, arquivos_audio = ajustar_duracao(plano, tmp, nomes_gravados, limite_historia)
        while len(duracoes) > 1 and sum(duracoes) > limite_historia:
            duracoes.pop()
            palavras_por_cena.pop()
            arquivos_audio.pop()
            plano["cenas"].pop()
            plano["clipes"].pop()

        palavras_por_cena += cta_palavras
        duracoes += cta_duracoes
        arquivos_audio += cta_arquivos
        total_s = sum(duracoes)
        print(f"Narração: {total_s:.1f}s")
        if total_s < MIN_SEGUNDOS_VIDEO:
            raise RuntimeError(f"narração com {total_s:.1f}s, abaixo de {MIN_SEGUNDOS_VIDEO}s")

        falas_por_cena = list(plano["cenas"]) + ([cta] if cta else [])
        clipes_por_cena = list(plano["clipes"]) + ([plano["clipes"][0]] if cta else [])

        segmentos = []
        for i, d in enumerate(duracoes):
            marca = marca_da_fala(falas_por_cena[i], clipes_por_cena[i])
            for clip, ini, dur in planejar(clipes_por_cena[i], d, marca):
                segmentos.append((clip, ini, dur))
        total_seg = max(1, len(segmentos))

        nomes_segs = []
        for n, (clip, ini, dur) in enumerate(segmentos):
            nome = f"seg_{n:03d}.mp4"
            cortar_segmento(clip, ini, dur, os.path.join(tmp, nome), zoom_in=(n % 2 == 0))
            nomes_segs.append(nome)
            mostrar_progresso(10 + 60 * (n + 1) / total_seg, f"cortando trecho {n + 1}/{total_seg}")

        mostrar_progresso(70, "juntando os cortes")
        with open(os.path.join(tmp, "lista_video.txt"), "w", encoding="utf-8") as f:
            for n in nomes_segs:
                f.write(f"file '{n}'\n")
        rodar(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
               "-i", "lista_video.txt", "-c", "copy", "video_base.mp4"], cwd=tmp)

        mostrar_progresso(80, "montando o áudio")
        with open(os.path.join(tmp, "lista_audio.txt"), "w", encoding="utf-8") as f:
            for n in arquivos_audio:
                f.write(f"file '{n}'\n")
        rodar(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
               "-i", "lista_audio.txt", "-ar", "44100", "-ac", "2", "audio.wav"], cwd=tmp)

        mostrar_progresso(85, "criando legendas")
        shutil.copy(FONTE_LEGENDA, os.path.join(tmp, "fonte.ttf"))
        extras = list(plano.get("palavras_chave", [])) + ["comentarios", "segue", "curte", "inscreva"]
        gerar_ass(os.path.join(tmp, "legendas.ass"), palavras_por_cena, duracoes, plano["titulo"], total_s, extras)

        mostrar_progresso(90, "renderizando vídeo final")
        rodar([
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", "video_base.mp4", "-i", "audio.wav",
            "-vf", "subtitles=legendas.ass:fontsdir=.",
            "-map", "0:v", "-map", "1:a",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
            saida,
        ], cwd=tmp)
        mostrar_progresso(100, "concluído")

        gerar_legenda_txt(saida, plano, total_s)
        print(f"CONCLUÍDO: {saida}")
        return saida
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    if not CHAVE_API:
        raise SystemExit("Defina a variável GEMINI_API_KEY antes de rodar.")
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise SystemExit("FFmpeg/ffprobe não encontrados no PATH.")
    if not os.path.exists(FONTE_LEGENDA):
        raise SystemExit(f"Fonte não encontrada: {FONTE_LEGENDA}. Adicione um arquivo .ttf e aponte em config.py.")

    os.makedirs(PASTA_SAIDA, exist_ok=True)
    clipes = carregar_clipes()
    if not clipes:
        raise SystemExit("Nenhum trecho utilizável em analises. Rode split_videos.py, analyze.py, normalize.py e refine.py.")
    usados = carregar_json(CLIPES_USADOS, [])
    print(f"Trechos utilizáveis: {len(clipes)} | já usados: {len(usados)}")

    foco_manual = None
    if input("Quer escolher um protagonista específico? (s/n): ").strip().lower() in ("s", "sim"):
        livres_inicio = [c for c in clipes if c["chave"] not in set(usados)]
        opcoes = focos_disponiveis(clipes, livres_inicio)
        for i, nome in enumerate(opcoes, 1):
            print(f"  {i:2d}. {nome}")
        escolha = input("Escolha o número ou digite o nome: ").strip()
        if escolha.isdigit() and 1 <= int(escolha) <= len(opcoes):
            foco_manual = opcoes[int(escolha) - 1]
        elif escolha:
            foco_manual = escolha

    temas = obter_temas(QUANTIDADE_VIDEOS, clipes, usados, foco_manual)
    print(f"\n{len(temas)} tema(s) aceito(s) de {QUANTIDADE_VIDEOS} pedido(s).")

    sucessos, falhas = 0, []
    for i, plano in enumerate(temas, 1):
        try:
            processar_video(i, len(temas), plano, [n for n in contar_elementos(clipes)[1].values()])
            for grupo in plano["clipes"]:
                for c in grupo:
                    if not c["marcas"]:
                        usados.append(c["chave"])
            salvar_json(CLIPES_USADOS, usados)
            sucessos += 1
        except Exception as erro:
            falhas.append((plano["titulo"], str(erro)))
            print(f"\nFALHA em '{plano['titulo']}': {erro}")

    print(f"\nResumo: {sucessos} vídeo(s) gerado(s), {len(falhas)} falha(s).")
    for titulo, erro in falhas:
        print(f"  - {titulo}: {erro}")
