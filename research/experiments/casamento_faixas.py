# SPDX-License-Identifier: Apache-2.0
# Portions derived from FilmCraft (https://github.com/storytold/filmcraft, commit 7319257,
# crates/render/src/color_match.rs: oklab, tonal_weights, skin_weight, stats, residuals), used
# under the MIT License: Copyright (c) 2026 ArtCraft Team and the FilmCraft contributors.
# See THIRD_PARTY_NOTICES.md.
"""Experimento: casamento só referência por faixas tonais em Oklab (ideia do FilmCraft) contra
o casamento por quantis atual (`clonar.clonar_referencia`).

Métodos comparados, todos sem pares pixel a pixel:
- quantis-v1: o atual. Quantis de R', G', B' e croma; estima ev, contraste, saturação.
- quantis-v2: os mesmos quantis, estimando também ganhos de R e B (comparação justa com
  faixas-v2, que tem os mesmos 5 parâmetros).
- faixas-v2: FilmCraft adaptado. Médias de L, a, b de Oklab por faixa (sombras, médios, altas)
  e croma média; estima ev, contraste, saturação e ganhos de R e B (receita v2).
- faixas-v2-pele: o mesmo, com a proteção de pele do FilmCraft (pixels de pele pesam 0,2 nas
  médias de cor). O limite de 8° do FilmCraft age nos discos de cor dele; aqui não há discos,
  então ele não foi portado.

Verdade conhecida: a referência é outro material graduado pela receita alvo, aplicada pela
fórmula (sem codec), e o erro é medido na ORIGEM: p95, em códigos de 10 bits, entre a origem
graduada pela estimativa e a origem graduada pela receita alvo.

Uso: python -B research/experiments/casamento_faixas.py > research/findings/casamento-faixas.json
"""
import json
import random
import sys
from math import atan2, degrees, sqrt
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from vangogh import clonar as C  # noqa: E402
from vangogh import espacos as E  # noqa: E402
from vangogh import video as V  # noqa: E402

ESP = "rec709-bt1886"
# Alvos: Sol de trigo (v1) e Sol de trigo com balanço quente antes (v2).
ALVOS = {"sol-de-trigo": (-0.45, 1.12, 0.97, 1.0, 1.0),
         "sol-de-trigo-quente": (-0.45, 1.12, 0.97, 1.10, 0.88)}


# ---- porte de crates/render/src/color_match.rs ----
def oklab(c):
    r, g, b = (max(v, 0.0) for v in c)
    l_ = 0.41222147 * r + 0.53633255 * g + 0.051445995 * b
    m_ = 0.2119035 * r + 0.6806995 * g + 0.10739696 * b
    s_ = 0.08830246 * r + 0.28171885 * g + 0.6299787 * b
    l_, m_, s_ = l_ ** (1 / 3), m_ ** (1 / 3), s_ ** (1 / 3)
    return (0.21045426 * l_ + 0.7936178 * m_ - 0.004072047 * s_,
            1.9779985 * l_ - 2.4285922 * m_ + 0.4505937 * s_,
            0.025904037 * l_ + 0.78277177 * m_ - 0.80867577 * s_)


def _smooth(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def tonal(l):
    s, h = _smooth(0.55, 0.15, l), _smooth(0.45, 0.85, l)
    return s, max(0.0, 1 - s - h), h


def pele(lab):
    c = sqrt(lab[1] ** 2 + lab[2] ** 2)
    if not (0.02 <= c <= 0.2 and 0.25 <= lab[0] <= 0.92):
        return 0.0
    h = degrees(atan2(lab[2], lab[1]))
    d = 20 - h if h < 20 else h - 75 if h > 75 else 0.0
    return min(1.0, max(0.0, 1 - d / 10))


def estatisticas(cores, proteger):
    acc = [[0.0] * 4 for _ in range(3)]
    cw_soma = [0.0] * 3
    croma = [0.0, 0.0]
    for c in cores:
        lab = oklab(c)
        cw = 1 - 0.8 * pele(lab) if proteger else 1.0
        w = tonal(lab[0])
        for k in range(3):
            acc[k][0] += w[k]
            acc[k][1] += w[k] * lab[0]
            acc[k][2] += w[k] * cw * lab[1]
            acc[k][3] += w[k] * cw * lab[2]
            cw_soma[k] += w[k] * cw
        croma[0] += cw * sqrt(lab[1] ** 2 + lab[2] ** 2)
        croma[1] += cw
    n = len(cores)
    faixas = [(a[0] / n, a[1] / max(a[0], 1e-9), a[2] / max(s, 1e-9), a[3] / max(s, 1e-9))
              for a, s in zip(acc, cw_soma)]
    return faixas, croma[0] / max(croma[1], 1e-9)


def residuos(cur, ref):
    r = []
    for a, b in zip(cur[0], ref[0]):
        w = sqrt(min(1.0, max(0.0, min(a[0], b[0]) * 3)))
        r += [(a[1] - b[1]) * w, (a[2] - b[2]) * w * 2, (a[3] - b[3]) * w * 2]
    r.append((cur[1] - ref[1]) * 2)
    return r
# ---- fim do porte ----


def faixas_v2(origem, referencia, proteger):
    ref = estatisticas(referencia, proteger)

    def res(p):
        return residuos(estatisticas([C._modelo_v2(c, *p) for c in origem], proteger), ref)
    return C._lm_n(res, (0.0, 1.0, 1.0, 1.0, 1.0),
                   ((-10, 10), (1e-3, 4), (0, 4), (0.25, 4), (0.25, 4)), h=1e-4)


def quantis_v1(q_origem, q_ref):
    r = C.clonar_referencia(q_origem, q_ref, ESP)
    p = r["parametros"]
    return (p["ev"], p["contraste"], p["saturacao"], 1.0, 1.0)


def quantis_v2(origem, referencia):
    alvo = C._assinatura(C._sinais(referencia, ESP))

    def res(p):
        return [a - b for a, b in zip(C._assinatura([C._codificar(C._modelo_v2(c, *p), ESP) for c in origem]), alvo)]
    return C._lm_n(res, (0.0, 1.0, 1.0, 1.0, 1.0),
                   ((-10, 10), (1e-3, 4), (0, 4), (0.25, 4), (0.25, 4)), h=1e-4)


def erro_p95(origem, est, alvo):
    e = sorted(max(abs(a - b) for a, b in zip(C._codificar(C._modelo_v2(c, *est), ESP),
                                               C._codificar(C._modelo_v2(c, *alvo), ESP))) * C.CODIGOS_10_BITS
               for c in origem)
    return round(e[int(0.95 * (len(e) - 1))], 1)


def lineares(quadros):
    return [E.para_linear(tuple(min(max(c, 0.0), 1.0) for c in s), ESP) for q in quadros for s in q["rgb"]]


def para_quadros(cores):
    return [{"rgb": [E.de_linear(c, ESP) for c in cores]}]


def cena_pele(semente, fundo):
    """Cena sintética: 35 % de pele (tons medidos de cartas: claro a escuro) sobre um fundo."""
    rnd = random.Random(semente)
    peles = [(0.45, 0.30, 0.24), (0.36, 0.22, 0.17), (0.20, 0.12, 0.09), (0.11, 0.065, 0.05)]
    out = []
    for i in range(6000):
        if rnd.random() < 0.35:
            base, k = rnd.choice(peles), rnd.uniform(0.6, 1.4)
            out.append(tuple(v * k * rnd.uniform(0.97, 1.03) for v in base))
        else:
            out.append(fundo(rnd))
    return out


def main():
    ff = V.ferramenta("ffmpeg")
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import clonar_matriz as M  # fontes iguais às da matriz F2
    res = {"metrica": "p95 em códigos de 10 bits da origem graduada pela estimativa contra a receita alvo",
           "alvos": ALVOS, "casos": {}}
    with tempfile.TemporaryDirectory() as pasta:
        d = Path(pasta)
        fontes = {}
        for nome in ("mandelbrot", "gradientes"):
            arq = M.fonte(ff, d, nome, "sem_grao")
            _, qa = V.quadros_rgb(arq, [0, 12], largura=160)
            _, qb = V.quadros_rgb(arq, [24, 36], largura=160)
            fontes[nome] = (C._subamostrar(lineares(qa), 6000), C._subamostrar(lineares(qb), 6000))
    ceu = lambda r: (r.uniform(0.05, 0.3), r.uniform(0.1, 0.4), r.uniform(0.3, 0.8))  # noqa: E731
    mato = lambda r: (r.uniform(0.02, 0.2), r.uniform(0.08, 0.4), r.uniform(0.01, 0.1))  # noqa: E731
    fontes["pele-ceu"] = (cena_pele(1, ceu), cena_pele(2, ceu))
    fontes["pele-mato"] = (cena_pele(3, mato), cena_pele(4, mato))
    combos = [("mandelbrot", "mesmos quadros"), ("pele-ceu", "mesmos quadros"), ("mandelbrot", "mandelbrot"), ("gradientes", "gradientes"), ("mandelbrot", "gradientes"),
              ("gradientes", "mandelbrot"), ("pele-ceu", "pele-ceu"), ("pele-ceu", "pele-mato"),
              ("pele-mato", "pele-ceu")]
    for alvo_nome, alvo in ALVOS.items():
        for o, r in combos:
            origem = fontes[o][0]
            ref_bruta = origem if r == "mesmos quadros" else fontes[r][1]
            referencia = [C._modelo_v2(c, *alvo) for c in ref_bruta]
            caso = {}
            for metodo, f in (("quantis-v1", lambda: quantis_v1(para_quadros(origem), para_quadros(referencia))),
                              ("quantis-v2", lambda: quantis_v2(origem, referencia)),
                              ("faixas-v2", lambda: faixas_v2(origem, referencia, False)),
                              ("faixas-v2-pele", lambda: faixas_v2(origem, referencia, True))):
                try:
                    est = f()
                    caso[metodo] = {"p95_codigos": erro_p95(origem, est, alvo),
                                    "parametros": [round(v, 3) for v in est]}
                except C.ClonagemInvalida as e:
                    caso[metodo] = {"recusado": str(e)}
            res["casos"][f"{alvo_nome}: {o} <- {r}"] = caso
            print(alvo_nome, o, r, {k: v.get("p95_codigos") for k, v in caso.items()}, file=sys.stderr)
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
