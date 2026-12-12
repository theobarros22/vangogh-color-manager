# SPDX-License-Identifier: Apache-2.0
"""Isola o desvio de 3 códigos da LUT inversora em 16 bits (docs/kdenlive/ENSAIOS.md, seção B).

Hipótese: a LUT não erra. O conversor de Y'CbCr de faixa limitada para RGB leva o
branco (Y=940 em 10 bits) a ~0,99615 em vez de 1,0. Identidade cancela o desvio
na volta; a inversão o expõe como deslocamento constante de 876·(1/a − 1) ≈ 3,4.

Uso: python -B inversao_escala.py [caminho/do/ffmpeg]   (padrão: ffmpeg do PATH)
Escreve JSON em stdout. Usa só a biblioteca padrão e mídia sintética em memória.
"""
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

W = 1024
RAMPA = [min(940, max(64, x)) for x in range(W)]
QUADRO = struct.pack(f"<{W}H", *RAMPA) + struct.pack("<H", 512) * W * 2


def cube(caminho, inverter):
    linhas = [f"{(1 - i % 2) if inverter else i % 2} {(1 - i // 2 % 2) if inverter else i // 2 % 2} "
              f"{(1 - i // 4) if inverter else i // 4}\n" for i in range(8)]
    Path(caminho).write_text("LUT_3D_SIZE 2\n" + "".join(linhas), encoding="ascii", newline="\n")


def rodar(ffmpeg, pasta, filtro):
    p = subprocess.run([ffmpeg, "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv444p10le", "-s", f"{W}x1",
                        "-color_range", "tv", "-colorspace", "bt709", "-i", "-", "-vf", filtro,
                        "-f", "rawvideo", "-pix_fmt", "yuv444p10le", "-"],
                       input=QUADRO, capture_output=True, cwd=pasta, timeout=60)
    if p.returncode:
        return dict(erro=p.stderr.decode("utf8", "replace")[:200])
    return struct.unpack(f"<{W}H", p.stdout[:2 * W])[64:941]


def medir(y, ref):
    d = [a - b for a, b in zip(y, ref)]
    return dict(niveis=len(set(y)), pico=max(map(abs, d)), media=round(sum(map(abs, d)) / len(d), 4),
                desvio_min=min(d), desvio_max=max(d))


def branco(ffmpeg, conversor):
    filtro = {"scale": "scale=in_range=tv:in_color_matrix=bt709,format=gbrpf32le",
              "zscale": "zscale=rangein=limited:matrixin=709:range=full:matrix=709,format=gbrpf32le"}[conversor]
    p = subprocess.run([ffmpeg, "-v", "error", "-f", "rawvideo", "-pix_fmt", "yuv444p10le", "-s", "2x1",
                        "-color_range", "tv", "-colorspace", "bt709", "-i", "-", "-vf", filtro,
                        "-f", "rawvideo", "-pix_fmt", "gbrpf32le", "-"],
                       input=struct.pack("<6H", 940, 64, 512, 512, 512, 512), capture_output=True, timeout=30)
    return None if p.returncode else struct.unpack("<2f", p.stdout[:8])[0]


def main():
    ffmpeg = sys.argv[1] if len(sys.argv) > 1 else shutil.which("ffmpeg")
    versao = subprocess.check_output([ffmpeg, "-version"]).decode().splitlines()[0]
    res = dict(ffmpeg=versao, branco_float={}, casos={})
    with tempfile.TemporaryDirectory() as pasta:
        cube(Path(pasta) / "id.cube", False)
        cube(Path(pasta) / "inv.cube", True)
        for conv in ("scale", "zscale"):
            res["branco_float"][conv] = branco(ffmpeg, conv)
        volta = {"scale": "scale=out_range=tv:out_color_matrix=bt709,format=yuv444p10le",
                 "zscale": "zscale=rangein=full:matrixin=709:range=limited:matrix=709,format=yuv444p10le"}
        ida = {"scale": "scale=in_range=tv:in_color_matrix=bt709",
               "zscale": "zscale=rangein=limited:matrixin=709:range=full:matrix=709"}
        for conv in ("scale", "zscale"):
            for fmt in ("rgb24", "rgba64le", "gbrp16le", "gbrpf32le"):
                for lut in ("id", "inv"):
                    y = rodar(ffmpeg, pasta, f"{ida[conv]},format={fmt},lut3d=file={lut}.cube:interp=tetrahedral,{volta[conv]}")
                    ref = range(940, 63, -1) if lut == "inv" else range(64, 941)
                    res["casos"][f"{conv}/{fmt}/{lut}"] = y if isinstance(y, dict) else medir(y, ref)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
