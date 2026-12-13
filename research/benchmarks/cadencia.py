# SPDX-License-Identifier: Apache-2.0
"""Cadência 29,97 -> 23,976: erro contra a verdade (PSNR) e velocidade de cada modo.

Fonte testsrc2 de 119,88p em 1920x1080; 29,97p = 1 quadro em 4; verdade 23,976p = 1 em 5.
Uso: python research/benchmarks/cadencia.py saida.json [clipe_real.MP4]
"""
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vangogh import cadencia as C, video as V  # noqa: E402
from tests.video.test_cadencia import hashes, psnr  # noqa: E402


def ff(*a):
    subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-y", *a], check=True, timeout=3600)


def main(destino, real=None):
    res = {"ffmpeg": subprocess.check_output([V.ferramenta("ffmpeg"), "-version"]).decode().splitlines()[0]}
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080:r=120000/1001", "-t", "3", "-c:v", "ffv1", d / "f.mkv")
        for nome, passo, r in (("c30.mp4", 4, "30000/1001"), ("v24.mkv", 5, "24000/1001")):
            cod = ["-c:v", "ffv1"] if nome.endswith(".mkv") else ["-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p"]
            ff("-i", d / "f.mkv", "-vf", f"select='not(mod(n\\,{passo}))',setpts=N/({r})/TB", "-r", r, "-t", "2", *cod,
               "-colorspace", "bt709", "-color_range", "tv", d / nome)
        sint = {}
        for modo in C.MODOS:
            saida = d / f"{modo}.mkv"
            t0 = time.perf_counter()
            m = C.conformar(d / "c30.mp4", saida.with_suffix(".mp4") if modo == "conformar" else saida, modo, codec="ffv1")
            dt = time.perf_counter() - t0
            q = m["saida"]["quadros"]
            item = {"segundos": round(dt, 2), "quadros_por_segundo": round(q / dt, 1), "quadros": q,
                    "velocidade_do_movimento": m["velocidade"]}
            if modo != "conformar":
                item["psnr_db_contra_23976_real"] = psnr(saida, d / "v24.mkv", 40)
            sint[modo] = item
        res["sintetico_1080p_2s_2997"] = sint
        if real:
            saida = d / "real.mp4"
            m = C.conformar(real, saida, "conformar")
            res["real"] = {"clipe": Path(real).name, "entrada_fps": m["entrada"]["fps"], "saida_fps": m["saida"]["fps"],
                           "quadros": [m["entrada"]["quadros"], m["saida"]["quadros"]],
                           "quadros_iniciais_perdidos": m["quadros_iniciais_perdidos"],
                           "demais_quadros_identicos": hashes(real)[m["quadros_iniciais_perdidos"]:] == hashes(saida),
                           "velocidade": m["velocidade"]}
    Path(destino).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
