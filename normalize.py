import glob
import json
import os
import re
import shutil
import subprocess
import unicodedata

from config import (
    PASTA_ENTRADA,
    PASTA_ANALISES,
    NOMES_PERSONAGENS,
    SINONIMOS,
    IGNORAR_NOMES,
    MAPAS_POR_ARQUIVO,
    DURACAO_PARTE_SEG,
)


def chave(texto):
    sem_acento = unicodedata.normalize("NFKD", str(texto).lower()).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[_\-]+", " ", sem_acento)).strip()


MAPA_PERSONAGENS = {chave(n): n for n in NOMES_PERSONAGENS}
MAPA_SINONIMOS = {chave(k): v for k, v in SINONIMOS.items()}
CONJUNTO_IGNORAR = {chave(n) for n in IGNORAR_NOMES}
_cache_limite = {}


def limite_global(nome_video):
    if nome_video in _cache_limite:
        return _cache_limite[nome_video]
    caminho = os.path.join(PASTA_ENTRADA, nome_video)
    limite = None
    if os.path.exists(caminho):
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", caminho],
            capture_output=True, text=True,
        )
        try:
            m = re.search(r"_parte(\d+)", nome_video)
            offset = (int(m.group(1)) - 1) * DURACAO_PARTE_SEG if m else 0.0
            limite = offset + float(r.stdout.strip())
        except ValueError:
            limite = None
    _cache_limite[nome_video] = limite
    return limite


def canonizar(nome):
    k = chave(nome)
    return MAPA_SINONIMOS.get(k) or MAPA_PERSONAGENS.get(k)


def tipo_e_mapa(stem):
    for prefixo, info in MAPAS_POR_ARQUIVO.items():
        if stem.startswith(prefixo):
            return info.get("tipo"), info.get("mapa")
    return None, None


def limpar_lista(valores):
    vistos = []
    for v in valores:
        limpo = chave(str(v))
        if limpo and limpo not in vistos:
            vistos.append(limpo)
    return vistos


def processar(caminho):
    stem = os.path.splitext(os.path.basename(caminho))[0]
    tipo, mapa = tipo_e_mapa(stem)

    with open(caminho, encoding="utf-8") as f:
        trechos = json.load(f)

    alertas = []
    validos = []
    descartados = 0
    for t in trechos:
        limite = limite_global(t.get("arquivo_origem", ""))
        if limite is not None:
            if float(t["inicio"]) >= limite:
                descartados += 1
                continue
            t["fim"] = min(float(t["fim"]), limite)
        validos.append(t)
    trechos = validos
    if descartados:
        alertas.append(f"  {descartados} trecho(s) começavam depois do fim da parte e foram removidos.")

    for t in trechos:
        if tipo:
            t["tipo_video"] = tipo
            t["mapa"] = mapa

        nomes = t.get("elementos_visiveis", []) + t.pop("revisar", [])
        reconhecidos, revisar = [], []
        for nome in nomes:
            if chave(nome) in CONJUNTO_IGNORAR:
                continue
            canon = canonizar(nome)
            if canon:
                if canon not in reconhecidos:
                    reconhecidos.append(canon)
            elif str(nome) not in revisar:
                revisar.append(str(nome))
        t["elementos_visiveis"] = reconhecidos
        if revisar:
            t["revisar"] = revisar
            alertas.append(f"  {t['inicio']}s: nome fora da lista -> {', '.join(revisar)}")

        t["tags"] = limpar_lista(t.get("tags", []))

    bak = caminho + ".bak"
    if not os.path.exists(bak):
        shutil.copyfile(caminho, bak)
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(trechos, f, ensure_ascii=False, indent=2)

    return alertas


if __name__ == "__main__":
    arquivos = glob.glob(os.path.join(PASTA_ANALISES, "*.json"))
    if not arquivos:
        raise SystemExit("Nenhum JSON encontrado em analises.")

    for caminho in sorted(arquivos):
        print(f"\n{os.path.basename(caminho)}")
        alertas = processar(caminho)
        if alertas:
            print("  Conferir manualmente:")
            print("\n".join(alertas))
        else:
            print("  Sem alertas.")
    print("\nPronto.")
