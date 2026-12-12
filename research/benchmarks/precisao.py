# SPDX-License-Identifier: Apache-2.0
"""Linha de base de precisão intermediária e desempenho do motor.

Parte A (só biblioteca padrão): aplica receitas v1 guardando cada etapa em
float64, float32, float16 e inteiros de 16, 12, 10 e 8 bits. Compara com
float64 em luz linear e depois de codificar em sRGB e quantizar para entrega
em 8, 10, 12 e 16 bits (faixa total).

Parte B (opcional, NumPy): tempo e memória de float64 contra float32 num quadro
1080p e 4K. Pulada se NumPy não estiver instalado.

Uso: python -B research/benchmarks/precisao.py > research/findings/precisao-<data>.json
"""
import json
import platform
import random
import statistics
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from vangogh import receita as R  # noqa: E402
from vangogh.precisao import PRECISOES, aplicar_com_precisao, monotonica, niveis_distintos  # noqa: E402
from vangogh.transferencia import srgb_codificar  # noqa: E402

ENTREGAS = (8, 10, 12, 16)


def entrega(rgb, bits):
    m = 2 ** bits - 1
    return tuple(min(m, max(0, round(srgb_codificar(c) * m))) for c in rgb)


def parte_a():
    rnd = random.Random(20261212)
    cores = [tuple(rnd.random() for _ in range(3)) for _ in range(4096)]
    rampa = [((i / 4095),) * 3 for i in range(4096)]
    saida = {}
    for nome in ("identity", "wheat", "piloto-alvo"):
        rec = R.ler((RAIZ / "examples" / f"{nome}.json").read_bytes())
        ref_c = [R.aplicar(x, rec) for x in cores]
        ref_r = [R.aplicar(x, rec) for x in rampa]
        por_prec = {}
        for p in PRECISOES:
            obt_c = [aplicar_com_precisao(x, rec, p) for x in cores]
            obt_r = [aplicar_com_precisao(x, rec, p) for x in rampa]
            linha = dict(erro_linear_max=max(max(abs(a - b) for a, b in zip(u, v)) for u, v in zip(obt_c, ref_c)))
            for d in ENTREGAS:
                ec = [entrega(x, d) for x in obt_c]
                rc = [entrega(x, d) for x in ref_c]
                er = [entrega(x, d)[1] for x in obt_r]
                rr = [entrega(x, d)[1] for x in ref_r]
                linha[f"entrega{d}"] = dict(
                    pico_codigos=max(max(abs(a - b) for a, b in zip(u, v)) for u, v in zip(ec, rc)),
                    cores_diferentes=sum(1 for u, v in zip(ec, rc) if u != v),
                    niveis_rampa=niveis_distintos(er), niveis_rampa_referencia=niveis_distintos(rr),
                    rampa_monotonica=monotonica(er))
            por_prec[p] = linha
        saida[nome] = por_prec
    return dict(amostras_cor=len(cores), amostras_rampa=len(rampa), entrega="sRGB, faixa total, RGB 4:4:4",
                receitas=saida)


def parte_b():
    try:
        import numpy as np
    except ImportError:
        return dict(pulada="NumPy não instalado")
    rec = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
    ops = {o["op"]: o for o in rec["operations"]}
    ev, p, piv, s = ops["exposure"]["ev"], ops["contrast"]["power"], ops["contrast"]["pivot"], ops["saturation"]["amount"]
    w = (0.2126, 0.7152, 0.0722)

    def aplicar(img, dt):
        piv_, g = dt(piv), dt(2.0 ** ev)
        x = piv_ * (img / piv_) ** dt(p) * g
        y = x[..., 0] * dt(w[0]) + x[..., 1] * dt(w[1]) + x[..., 2] * dt(w[2])
        return y[..., None] + dt(s) * (x - y[..., None])

    res = dict(numpy=np.__version__)
    rng = np.random.default_rng(20261212)
    for nome, (h, wd) in {"1080p": (1080, 1920), "4k": (2160, 3840)}.items():
        base = rng.random((h, wd, 3))
        linha = {}
        ref = aplicar(base, np.float64)
        for dt in (np.float64, np.float32):
            img = base.astype(dt)
            tempos = []
            for _ in range(7):
                t = time.perf_counter()
                out = aplicar(img, dt)
                tempos.append(time.perf_counter() - t)
            linha[dt.__name__] = dict(mediana_s=round(statistics.median(tempos), 4),
                                      p95_s=round(sorted(tempos)[-1], 4),
                                      bytes_quadro=int(img.nbytes),
                                      erro_max_vs_float64=float(np.max(np.abs(out.astype(np.float64) - ref))))
        res[nome] = linha
    return res


def main():
    info = dict(python=platform.python_version(), sistema=platform.platform(), processador=platform.processor() or platform.machine())
    print(json.dumps(dict(ambiente=info, precisao=parte_a(), desempenho=parte_b()), indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
