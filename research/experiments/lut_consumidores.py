# SPDX-License-Identifier: Apache-2.0
"""Aplica uma LUT exportada pelo VanGogh no FFmpeg e no MLT e mede contra a receita.

Uso:
  python -B lut_consumidores.py [--dist PASTA_KDENLIVE] [--ffmpeg FFMPEG] [--receita examples/wheat.json] [-n 33]
                                [--espaco srgb]

--espaco gera a LUT para sinal codificado (entrada = saída = esse espaço) e mede
contra a cadeia exata recortada a [0, 1]. Sem ele, a LUT é a do espaço linear.

--dist aponta para a distribuição com bin/melt(.exe) e bin/ffmpeg(.exe) (ex.: Kdenlive standalone).
Sem --dist, só o FFmpeg é testado. Entrada: PNG RGB de 16 bits gerado aqui (rampa
neutra + 4.096 cores com semente fixa), tratado como RGB normalizado no domínio
da receita, sem conversão de transferência. Escreve JSON em stdout.
"""
import argparse
import hashlib
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from vangogh import lut as L  # noqa: E402
from vangogh import receita as R  # noqa: E402

W, H = 128, 64  # 8.192 pixels: 2 linhas de rampa + cores aleatórias


def pixels():
    rnd = random.Random(26083)
    px = []
    for y in range(H):
        for x in range(W):
            if y < 2:
                v = round((y * W + x) / (2 * W - 1) * 65535)
                px.append((v, v, v))
            else:
                px.append(tuple(rnd.randrange(65536) for _ in range(3)))
    return px


def png16(caminho, px):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    linhas = b"".join(b"\x00" + b"".join(struct.pack(">3H", *px[y * W + x]) for x in range(W)) for y in range(H))
    Path(caminho).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 16, 2, 0, 0, 0))
                              + chunk(b"IDAT", zlib.compress(linhas)) + chunk(b"IEND", b""))


def decodificar(ffmpeg, arquivo, env):
    raw = subprocess.check_output([ffmpeg, "-v", "error", "-i", arquivo, "-frames:v", "1", "-f", "rawvideo",
                                   "-pix_fmt", "rgb48le", "-"], env=env, timeout=60)
    return [struct.unpack_from("<3H", raw, 6 * i) for i in range(W * H)]


def medir(saida, ref):
    erros = sorted(max(abs(a / 65535 - b) for a, b in zip(s, r)) for s, r in zip(saida, ref))
    rampa = [s[1] for s in saida[:2 * W]]
    return dict(maximo=round(erros[-1], 6), p95=round(erros[int(.95 * len(erros)) - 1], 6),
                media=round(sum(erros) / len(erros), 7), niveis_rampa=len(set(rampa)),
                rampa_monotonica=all(b >= a for a, b in zip(rampa, rampa[1:])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dist")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--receita", default=str(RAIZ / "examples" / "wheat.json"))
    ap.add_argument("-n", type=int, default=33)
    ap.add_argument("--espaco", default="linear-bt709")
    a = ap.parse_args()
    exe = ".exe" if os.name == "nt" else ""
    env = dict(os.environ)
    melt = None
    ffmpeg = a.ffmpeg or "ffmpeg"
    if a.dist:
        b = Path(a.dist).resolve() / "bin"
        melt, ffmpeg = str(b / f"melt{exe}"), str(b / f"ffmpeg{exe}")
        env.update(MLT_REPOSITORY=str(b.parent / "lib/mlt"), MLT_DATA=str(b.parent / "share/mlt"),
                   MLT_PROFILES_PATH=str(b.parent / "share/mlt/profiles"), MLT_NO_VDPAU="1",
                   PATH=str(b) + os.pathsep + env["PATH"])
    rec = R.ler(Path(a.receita).read_bytes())
    nome, dados, man = L.exportar(rec, a.n, entrada=a.espaco, saida=a.espaco)
    exata = L.cadeia(rec, a.espaco, a.espaco)
    grade = L.ler_cube(dados)
    px = pixels()
    norm = [tuple(c / 65535 for c in p) for p in px]
    formula = [tuple(min(1.0, max(0.0, c)) for c in exata(x)) if a.espaco != "linear-bt709" else exata(x)
               for x in norm]
    propria = [L.interpolar(x, grade) for x in norm]
    res = dict(receita=rec["id"], espaco=a.espaco, hash_receita=man["recipe"]["hash"], lut=nome, hash_lut=man["artifact"]["hash"],
               ffmpeg=subprocess.check_output([ffmpeg, "-version"], env=env).decode().splitlines()[0],
               melt=None, pixels=W * H,
               interpolacao_propria_vs_formula=medir([tuple(round(c * 65535) for c in v) for v in propria], formula),
               casos={})
    with tempfile.TemporaryDirectory(dir=os.getcwd()) as pasta:
        p = Path(pasta)
        (p / "vg.cube").write_bytes(dados)
        png16(p / "src.png", px)
        assert decodificar(ffmpeg, str(p / "src.png"), env) == px
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", "src.png", "-vf",
                        "format=gbrp16le,lut3d=file=vg.cube:interp=tetrahedral,format=rgb48be",
                        "-frames:v", "1", "ff.png"], cwd=p, env=env, check=True, timeout=60)
        ff = decodificar(ffmpeg, str(p / "ff.png"), env)
        res["casos"]["ffmpeg_direto"] = dict(contra_formula=medir(ff, formula), contra_propria=medir(ff, propria))
        # Controles sem MLT: o mesmo quadro passa por um formato intermediário antes da LUT.
        # Servem para separar o efeito do formato (profundidade, subamostragem) do efeito do MLT.
        for caso, fmt in (("ffmpeg_via_yuv422p", "yuv422p"), ("ffmpeg_via_yuv444p", "yuv444p"),
                          ("ffmpeg_via_rgb24", "rgb24")):
            subprocess.run([ffmpeg, "-v", "error", "-y", "-i", "src.png", "-vf",
                            f"format={fmt},format=gbrp16le,lut3d=file=vg.cube:interp=tetrahedral,format=rgb48be",
                            "-frames:v", "1", f"{caso}.png"], cwd=p, env=env, check=True, timeout=60)
            res["casos"][caso] = dict(contra_formula=medir(decodificar(ffmpeg, str(p / f"{caso}.png"), env), formula))
        if melt:
            res["melt"] = subprocess.run([melt, "-version"], env=env, capture_output=True, timeout=30).stdout.decode(
                "utf8", "replace").splitlines()[0]
            (p / "profile").write_text(f"description=VG\nframe_rate_num=25\nframe_rate_den=1\nwidth={W}\nheight={H}\n"
                                       "progressive=1\nsample_aspect_num=1\nsample_aspect_den=1\n"
                                       f"display_aspect_num={W}\ndisplay_aspect_den={H}\ncolorspace=709\n", "ascii")
            for caso, extra in (("mlt_padrao", []), ("mlt_rgba", ["mlt_image_format=rgba"]),
                                ("mlt_rgba64", ["mlt_image_format=rgba64"])):
                subprocess.run([melt, "-profile", "profile", "avformat:src.png", "in=0", "out=0", "-filter",
                                "avfilter.lut3d", "av.file=vg.cube", "av.interp=tetrahedral", "-consumer",
                                f"avformat:{caso}%02d.png", "f=image2", "vcodec=png", "pix_fmt=rgb48be",
                                "real_time=-1", "threads=1", *extra], cwd=p, env=env, capture_output=True,
                               check=True, timeout=120)
                out = decodificar(ffmpeg, str(p / f"{caso}01.png"), env)
                res["casos"][caso] = dict(contra_formula=medir(out, formula), contra_ffmpeg=medir(out, [
                    tuple(c / 65535 for c in v) for v in ff]), sha256=hashlib.sha256(
                        b"".join(struct.pack("<3H", *v) for v in out)).hexdigest())
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
