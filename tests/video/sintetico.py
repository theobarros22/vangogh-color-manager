# SPDX-License-Identifier: Apache-2.0
"""Vídeos sintéticos para os testes e experimentos do pipeline de vídeo. Nenhuma mídia real."""
import random
import struct
import subprocess

from vangogh import precisao as Q
from vangogh.video import ferramenta

W, H = 1024, 8
CB_CR_NEUTRO = 512


def quadro444(semente=1):
    """Planos Y, Cb, Cr de 10 bits: linha 0 = rampa neutra 64..940; demais linhas = cores de R'G'B' em [0, 1]
    (dentro da gama, então a LUT não recorta a entrada)."""
    rnd = random.Random(semente)
    y, cb, cr = [], [], []
    for lin in range(H):
        for x in range(W):
            if lin == 0:
                y.append(min(940, max(64, x))); cb.append(CB_CR_NEUTRO); cr.append(CB_CR_NEUTRO)
            else:
                yy, b, r = Q.rgb_para_ycbcr([rnd.random() for _ in range(3)], "bt709")
                y.append(Q.quantizar(yy, 10, "limited", "luma"))
                cb.append(Q.quantizar(b, 10, "limited", "chroma"))
                cr.append(Q.quantizar(r, 10, "limited", "chroma"))
    return y, cb, cr


def gravar_444(caminho, quadros=3, semente=1, faixa="tv", com_etiquetas=True, sementes=None):
    """Grava `quadros` cópias do quadro `semente`, ou um quadro diferente por semente em `sementes`."""
    planos = [quadro444(s) for s in (sementes or [semente])]
    if sementes:
        bruto = b"".join(struct.pack(f"<{3 * W * H}H", *(y + cb + cr)) for y, cb, cr in planos)
    else:
        y, cb, cr = planos[0]
        bruto = struct.pack(f"<{3 * W * H}H", *(y + cb + cr)) * quadros
    tags = ["-vf", f"setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range={faixa}"
            ] if com_etiquetas else []
    subprocess.run([ferramenta("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv444p10le",
                    "-s", f"{W}x{H}", "-r", "24", "-i", "-", *tags, "-c:v", "ffv1", "-level", "3", str(caminho)],
                   input=bruto, check=True, timeout=120)
    return planos[0]


def ler_444(caminho):
    raw = subprocess.check_output([ferramenta("ffmpeg"), "-v", "error", "-i", str(caminho), "-frames:v", "1",
                                   "-f", "rawvideo", "-pix_fmt", "yuv444p10le", "-"], timeout=120)
    v = struct.unpack(f"<{3 * W * H}H", raw[:6 * W * H])
    return list(v[:W * H]), list(v[W * H:2 * W * H]), list(v[2 * W * H:])


# Planos com cortes conhecidos: (fonte lavfi, quadros). 24 fps, 320x180.
PLANOS = [("testsrc2=s=320x180:r=24", 30), ("smptehdbars=s=320x180:r=24", 18),
          ("mandelbrot=s=320x180:r=24", 40), ("color=c=0x5a3a22:s=320x180:r=24", 12),
          ("cellauto=s=320x180:r=24:rule=110", 26), ("testsrc=s=320x180:r=24", 20)]


def gravar_planos(caminho, planos=PLANOS):
    entradas, filtros = [], []
    for i, (fonte, n) in enumerate(planos):
        entradas += ["-f", "lavfi", "-i", f"{fonte},trim=end_frame={n},setpts=PTS-STARTPTS,format=yuv422p10le"]
        filtros.append(f"[{i}:v]")
    grafo = ("".join(filtros) + f"concat=n={len(planos)}:v=1:a=0,"
             "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[v]")
    subprocess.run([ferramenta("ffmpeg"), "-v", "error", "-y", *entradas, "-filter_complex", grafo, "-map", "[v]",
                    "-c:v", "ffv1", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                    "-color_range", "tv", str(caminho)], check=True, timeout=300)
    cortes, q = [], 0
    for _, n in planos[:-1]:
        q += n
        cortes.append(q)
    return cortes, sum(n for _, n in planos)
