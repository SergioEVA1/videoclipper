import glob
import os
import re
import subprocess

from config import PASTA_ENTRADA, DURACAO_PARTE_SEG


def duracao(caminho):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", caminho],
        capture_output=True, text=True,
    )
    return float(r.stdout.strip())


def dividir(caminho):
    base, ext = os.path.splitext(caminho)
    total = duracao(caminho)
    partes = int(-(-total // DURACAO_PARTE_SEG))
    for i in range(partes):
        inicio = i * DURACAO_PARTE_SEG
        saida = f"{base}_parte{i + 1}{ext}"
        if os.path.exists(saida):
            print(f"  já existe: {os.path.basename(saida)}")
            continue
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(inicio),
               "-i", caminho, "-t", str(DURACAO_PARTE_SEG), "-c", "copy", saida]
        subprocess.run(cmd, check=True)
        print(f"  criado: {os.path.basename(saida)}")


if __name__ == "__main__":
    for caminho in sorted(glob.glob(os.path.join(PASTA_ENTRADA, "*.mp4"))):
        nome = os.path.basename(caminho)
        if re.search(r"_parte\d+\.mp4$", nome):
            continue
        if duracao(caminho) <= DURACAO_PARTE_SEG:
            print(f"{nome}: não precisa dividir")
            continue
        print(f"\n{nome}")
        dividir(caminho)
    print("\nPronto.")
