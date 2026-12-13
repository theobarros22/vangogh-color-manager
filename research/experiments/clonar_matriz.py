# SPDX-License-Identifier: Apache-2.0
"""F2, clonar look: matriz de ensaio com verdade conhecida.

Para cada fonte sintética (1080p, yuv422p10le, com e sem grão) e cada codec de saída,
gradua o vídeo pelo pipeline F1 com a LUT Sol de trigo 33³ e tenta recuperar a receita
a partir de 4 quadros antes/depois (modo pares, blocos 4×4). Também:
- um caso que a v1 não representa (Sol de trigo + ganhos de canal 1,08/1/0,92 no sinal),
  que precisa ser recusado;
- o modo só referência com referência do mesmo material (outros quadros) e de material
  diferente, para medir o viés de conteúdo.

Nenhuma mídia real. Uso: python -B research/experiments/clonar_matriz.py [--ffmpeg CAMINHO]
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from vangogh import clonar as C  # noqa: E402
from vangogh import lut as L  # noqa: E402
from vangogh import receita as R  # noqa: E402
from vangogh import video as V  # noqa: E402

ESP = "rec709-bt1886"
TAGS = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
FONTES = {
    "gradientes": "gradients=s=1920x1080:r=24:speed=0.05:n=6:seed=7",
    "mandelbrot": "mandelbrot=s=1920x1080:r=24",
    "testsrc2": "testsrc2=s=1920x1080:r=24",
}
GRAO = {"sem_grao": "", "grao_3": "noise=alls=3:allf=t:all_seed=42,"}
CODECS = (("ffv1", ".mkv"), ("prores", ".mov"), ("dnxhr", ".mov"), ("h264-10", ".mp4"))
QUADROS = [0, 12, 24, 36]
ALVO = {"ev": -0.45, "contraste": 1.12, "saturacao": 0.97}


def fonte(ff, d, nome, grao):
    arq = d / f"{nome}-{grao}.mkv"
    if not arq.exists():
        subprocess.run([ff, "-v", "error", "-f", "lavfi", "-i", FONTES[nome], "-frames:v", "48", "-vf",
                        f"{GRAO[grao]}format=yuv422p10le,{TAGS}", "-c:v", "ffv1", str(arq)], check=True, timeout=600)
    return arq


def resumo(r):
    out = {"veredito": r["veredito"], "motivo": r["motivo"]}
    if r.get("parametros"):
        p = r["parametros"]
        out["parametros"] = {k: round(v, 4) for k, v in p.items()}
        if r.get("modo") == "pares" or "faixa_luminancia_stops" in r:
            out["erro_parametros"] = {k: round(abs(p[k] - ALVO[k]), 4) for k in ALVO}
    for k in ("validacao", "diferenca_quantis_codigos", "dominante", "amostras_ajuste", "amostras_validacao"):
        if k in r:
            v = r[k]
            out[k] = {a: round(b, 3) for a, b in v.items()} if isinstance(v, dict) else (round(v, 3) if isinstance(v, float) else v)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ffmpeg")
    a = ap.parse_args()
    if a.ffmpeg:
        os.environ["VANGOGH_FFMPEG"] = a.ffmpeg
        os.environ["VANGOGH_FFPROBE"] = str(Path(a.ffmpeg).with_name(Path(a.ffmpeg).name.replace("ffmpeg", "ffprobe")))
    ff = V.ferramenta("ffmpeg")
    res = {"ffmpeg": subprocess.check_output([ff, "-version"]).decode().splitlines()[0],
           "cpu": platform.processor() or platform.machine(), "nucleos": os.cpu_count(),
           "receita_alvo": ALVO, "quadros": QUADROS, "amostragem": "grade 120 colunas, blocos 4x4",
           "pares": {}, "fora_da_v1": {}, "so_referencia": {}}
    rec = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
    with tempfile.TemporaryDirectory(dir=os.getcwd()) as pasta:
        d = Path(pasta)
        n, dados, man = L.exportar(rec, 33, entrada=ESP, saida=ESP)
        (d / n).write_bytes(dados)
        # Sol de trigo seguido de ganhos por canal no sinal: algo que a v1 não representa.
        linhas = dados.decode().splitlines()
        gan = []
        for lin in linhas:
            partes = lin.split()
            if len(partes) == 3 and all(p.replace(".", "", 1).replace("-", "", 1).replace("e", "", 1).isdigit()
                                        for p in partes):
                r_, g_, b_ = map(float, partes)
                gan.append(f"{min(1.0, r_ * 1.08):.6f} {g_:.6f} {b_ * 0.92:.6f}")
            else:
                gan.append(lin)
        (d / "quente.cube").write_text("\n".join(gan) + "\n")

        for nome in FONTES:
            for grao in GRAO:
                src = fonte(ff, d, nome, grao)
                _, antes = V.quadros_rgb(src, QUADROS, largura=120, bloco=4)
                for codec, ext in CODECS:
                    saida = d / f"g-{nome}-{grao}-{codec}{ext}"
                    V.aplicar(src, saida, d / n, man, codec=codec)
                    _, depois = V.quadros_rgb(saida, QUADROS, largura=120, bloco=4)
                    t0 = time.perf_counter()
                    r = C.clonar_pares(C.preparar_pares(antes, depois, ESP), ESP)
                    res["pares"][f"{nome}/{grao}/{codec}"] = {**resumo(r), "segundos_ajuste": round(time.perf_counter() - t0, 1)}
                    print(nome, grao, codec, r["veredito"], file=sys.stderr)
                # Fora da v1: render direto pelo grafo F1 com a LUT de ganhos, FFV1.
                quente = d / f"q-{nome}-{grao}.mkv"
                subprocess.run([ff, "-v", "error", "-i", str(src), "-vf",
                                V.filtro_lut({"espaco": ESP, "faixa": "limited", "matriz": "bt709"}, d / "quente.cube"),
                                "-c:v", "ffv1", str(quente)], check=True, timeout=600)
                _, depois = V.quadros_rgb(quente, QUADROS, largura=120, bloco=4)
                r = C.clonar_pares(C.preparar_pares(antes, depois, ESP), ESP)
                res["fora_da_v1"][f"{nome}/{grao}"] = resumo(r)

        # Só referência: origem = quadros 0 e 12 sem grading; referência graduada (ffv1).
        # Mesmos quadros: só a receita muda (limite superior do modo). Outros quadros do mesmo
        # material e outro material: o conteúdo muda junto e entra na estimativa.
        for origem, ref_nome, ref_q in (("mandelbrot", "mandelbrot", [0, 12]), ("gradientes", "gradientes", [0, 12]),
                                        ("mandelbrot", "mandelbrot", [24, 36]), ("gradientes", "gradientes", [24, 36]),
                                        ("mandelbrot", "gradientes", [24, 36]), ("gradientes", "mandelbrot", [24, 36])):
            _, q_origem = V.quadros_rgb(fonte(ff, d, origem, "sem_grao"), [0, 12], largura=240)
            _, q_ref = V.quadros_rgb(d / f"g-{ref_nome}-sem_grao-ffv1.mkv", ref_q, largura=240)
            try:
                r = C.clonar_referencia(q_origem, q_ref, ESP)
            except C.ClonagemInvalida as e:
                res["so_referencia"][f"{origem} <- {ref_nome} {ref_q}"] = {"veredito": "recusado", "motivo": str(e)}
                continue
            out = resumo(r)
            out["erro_parametros"] = {k: round(abs(r["parametros"][k] - ALVO[k]), 4) for k in ALVO}
            res["so_referencia"][f"{origem} <- {ref_nome} {ref_q}"] = out
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
