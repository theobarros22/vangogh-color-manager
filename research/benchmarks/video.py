# SPDX-License-Identifier: Apache-2.0
"""Pipeline de vídeo (F1): quadros por segundo e erro por codec em 1080p 10 bits.

Fonte sintética: testsrc2 1920×1080 24p, 10 s, convertida para yuv422p10le e gravada em
FFV1 (sem perda). Aplica a LUT Sol de trigo 33³ (rec709-bt1886) pelo grafo de
vangogh.video (zscale -> lut3d -> zscale) e grava em cada codec. O erro de cada codec é
medido contra a saída FFV1 do mesmo grafo, em códigos de luma de 10 bits, em 24 quadros.

Uso: python -B research/benchmarks/video.py [--ffmpeg CAMINHO] [--segundos 10]
"""
import argparse
import json
import os
import platform
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from vangogh import lut as L  # noqa: E402
from vangogh import receita as R  # noqa: E402
from vangogh import video as V  # noqa: E402

W, H = 1920, 1080


def luma(ffmpeg, arq, n):
    raw = subprocess.check_output([ffmpeg, "-v", "error", "-i", str(arq), "-frames:v", str(n), "-f", "rawvideo",
                                   "-pix_fmt", "yuv422p10le", "-"], timeout=600)
    q = W * H * 2  # amostras por quadro em 4:2:2
    out = []
    for f in range(n):
        out.append(struct.unpack_from(f"<{W * H}H", raw, f * q * 2))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ffmpeg")
    ap.add_argument("--segundos", type=int, default=10)
    a = ap.parse_args()
    if a.ffmpeg:
        os.environ["VANGOGH_FFMPEG"] = a.ffmpeg
        os.environ["VANGOGH_FFPROBE"] = str(Path(a.ffmpeg).with_name(Path(a.ffmpeg).name.replace("ffmpeg", "ffprobe")))
    ff = V.ferramenta("ffmpeg")
    res = {"ffmpeg": subprocess.check_output([ff, "-version"]).decode().splitlines()[0],
           "cpu": platform.processor() or platform.machine(), "nucleos": os.cpu_count(),
           "fonte": f"testsrc2 {W}x{H} 24p {a.segundos} s, yuv422p10le", "casos": {}}
    rec = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
    with tempfile.TemporaryDirectory(dir=os.getcwd()) as pasta:
        d = Path(pasta)
        n, dados, man = L.exportar(rec, 33, entrada="rec709-bt1886", saida="rec709-bt1886")
        (d / n).write_bytes(dados)
        subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:r=24:d={a.segundos}",
                        "-vf", "format=yuv422p10le", "-c:v", "ffv1", "-level", "3", "-color_primaries", "bt709",
                        "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv", str(d / "fonte.mkv")],
                       check=True, timeout=1200)
        quadros = 24 * a.segundos
        ref = None
        for codec, ext in (("ffv1", ".mkv"), ("prores", ".mov"), ("dnxhr", ".mov"), ("h264-10", ".mp4")):
            t0 = time.perf_counter()
            try:
                V.aplicar(d / "fonte.mkv", d / f"saida-{codec}{ext}", d / n, man, codec=codec)
            except V.VideoInvalido as e:
                res["casos"][codec] = {"erro": str(e)[:200]}
                continue
            dt = time.perf_counter() - t0
            caso = {"segundos": round(dt, 2), "fps": round(quadros / dt, 1),
                    "tempo_real_24p": round(quadros / dt / 24, 2),
                    "megabytes": round((d / f"saida-{codec}{ext}").stat().st_size / 1e6, 1)}
            y = luma(ff, d / f"saida-{codec}{ext}", 24)
            if codec == "ffv1":
                ref = y
            else:
                dif = sorted(abs(p - q) for fa, fb in zip(y, ref) for p, q in zip(fa, fb))
                caso.update(erro_luma_max=dif[-1], erro_luma_p99=dif[int(.99 * len(dif))],
                            erro_luma_medio=round(sum(dif) / len(dif), 3))
            res["casos"][codec] = caso
        t0 = time.perf_counter()
        subprocess.run([ff, "-v", "error", "-i", str(d / "fonte.mkv"), "-vf",
                        V.filtro_lut({"espaco": "rec709-bt1886", "faixa": "limited", "matriz": "bt709"}, d / n),
                        "-f", "null", "-"], check=True, timeout=1200)
        dt = time.perf_counter() - t0
        res["casos"]["so_grafo_sem_codificar"] = {"fps": round(quadros / dt, 1), "tempo_real_24p": round(quadros / dt / 24, 2)}
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
