import glob
import os
import re
import subprocess
import sys
import time

from config import PASTA_ENTRADA, PASTA_ANALISES, CHAVE_API, DURACAO_PARTE_SEG

RAIZ = os.path.dirname(os.path.abspath(__file__))
PYTHON = sys.executable
PAUSA_ENTRE_ETAPAS = 20
TENTATIVAS_ETAPA = 2


def executar(nome, script, argumentos=()):
    cmd = [PYTHON, script, *argumentos]
    print(f"\n=== {nome} ===")
    for tentativa in range(1, TENTATIVAS_ETAPA + 1):
        r = subprocess.run(cmd, cwd=RAIZ)
        if r.returncode == 0:
            return True
        print(f"  {nome} terminou com erro (tentativa {tentativa}/{TENTATIVAS_ETAPA}).")
        if tentativa < TENTATIVAS_ETAPA:
            time.sleep(PAUSA_ENTRE_ETAPAS)
    return False


def partes_sem_analise():
    pendentes = []
    for caminho in sorted(glob.glob(os.path.join(PASTA_ENTRADA, "*_parte*.mp4"))):
        nome = os.path.basename(caminho)
        if not re.search(r"_parte\d+\.mp4$", nome):
            continue
        base = os.path.splitext(nome)[0]
        if not os.path.exists(os.path.join(PASTA_ANALISES, base + ".json")):
            pendentes.append(nome)
    return pendentes


def analisar_pendentes():
    for nome in partes_sem_analise():
        ok = executar(f"Analisar {nome}", "analyze.py", [os.path.join("entrada", nome)])
        if not ok:
            print("  Pulando esta parte. Será tentada na próxima execução.")


def main(gerar=False):
    if not CHAVE_API:
        raise SystemExit("Defina a variável GEMINI_API_KEY antes de rodar.")

    executar("Dividir vídeos", "split_videos.py")
    analisar_pendentes()
    executar("Normalizar análises", "normalize.py")

    time.sleep(PAUSA_ENTRE_ETAPAS)
    executar("Refinar marcas de tela", "refine.py")

    if gerar:
        time.sleep(PAUSA_ENTRE_ETAPAS)
        executar("Gerar vídeos", "generate.py")
        print("\nPipeline concluído.")
    else:
        print("\nMaterial atualizado. Para gerar vídeos, rode: python generate.py")


if __name__ == "__main__":
    main(gerar="--gerar" in sys.argv)
