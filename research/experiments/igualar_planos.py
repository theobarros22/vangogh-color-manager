# SPDX-License-Identifier: Apache-2.0
"""Igualar planos: erro em cenas de um filme real, com diferença conhecida.

Material: Tears of Steel (Blender Foundation, CC BY 3.0), já graduado. O colorista do filme deixou
os planos de cada cena combinando, então o plano original serve de verdade. O ensaio sorteia pares
da mesma cena, estraga a exposição (desvio 0,5 stop) e o balanço (desvio 0,2 stop em R e B) de um
deles, com corte e arredondamento de 8 bits, e pede a correção. O outro plano é a referência.

Erro: média por pixel do maior desvio entre canais contra o plano original, códigos de 10 bits.
"melhora" e "piora" contam mudanças de mais de 1 código. "sem diferença" é o mesmo par sem estrago: ali o certo é não mexer. As cenas `ponte` e `sala` serviram
para escolher o método; `quarto`, `lab` e `igreja` são a conferência. Ressalva: a forma do freio (de
linear para quadrática) foi trocada depois de ver as cinco cenas, porque a primeira não corrigia um
vermelho 25 % acima num teste sintético. A conferência, portanto, não é totalmente cega.

Uso: python -B research/experiments/igualar_planos.py tears_h264_main_480p_2000.mp4 > research/findings/igualar-planos.json
Arquivo: https://storage.googleapis.com/wvmedia/clear/h264/tears/tears_h264_main_480p_2000.mp4
"""
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vangogh import casar as K  # noqa: E402
from vangogh import igualar as G  # noqa: E402
from vangogh import video as V  # noqa: E402

SINAL = {"espaco": "rec709-bt1886", "faixa": "limited", "matriz": "bt709"}
# Números dos planos em `video-planos`, agrupados à mão por cena.
CENAS = {
    "ponte": [5, 43, 48, 49, 55, 58, 60, 61, 63, 68, 69, 72, 73, 84, 85, 86, 87, 89, 94, 127],
    "sala": [32, 35, 37, 41, 44, 46, 50, 75, 78, 91, 93, 98, 125, 135],
    "quarto": [17, 18, 22, 24, 25, 26, 27, 28, 29],
    "lab": [10, 11, 12, 40, 56, 81, 83, 90, 96, 132],
    "igreja": [105, 107, 115, 116, 117, 118, 119, 120, 121, 122],
}
ESCOLHA = ("ponte", "sala")
PARES = 30


def ler(arquivo, plano):
    """Sinal de três quadros, sem os 16 % de cima, onde o arquivo traz um texto gravado."""
    _, qs = V.amostras_reduzidas(arquivo, G.quadros_do_plano(*plano), declarado=SINAL)
    return [p for q in qs for p in q["rgb"][int(.16 * q["altura"]) * q["largura"]:]]


def sinal(c):
    return min(1.0, max(0.0, c)) ** (1 / 2.4)


def ganhar(pixels, g):
    return [tuple(c * k for c, k in zip(p, g)) for p in pixels]


def erro(pixels, g, certo):
    return 876 * sum(max(abs(sinal(c * k) - v) for c, k, v in zip(p, g, q)) for p, q in zip(pixels, certo)) / len(certo)


def ensaio(t):
    cena, ref, alvo, semente = t
    rnd = random.Random(semente)
    r_lin = [tuple(c ** 2.4 for c in p) for p in ref]
    original = [tuple(c ** 2.4 for c in p) for p in alvo]
    nuvem = G.Nuvem(r_lin)
    saida = {"cena": cena}
    ev = rnd.gauss(0, .5)
    for nome, estrago in (("igual", (1, 1, 1)), ("diferente", (2 ** (ev + rnd.gauss(0, .2)), 2 ** ev, 2 ** (ev + rnd.gauss(0, .2))))):
        feito = [tuple((round(sinal(c) * 255) / 255) ** 2.4 for c in p) for p in ganhar(original, estrago)]
        teste, certo = feito[::5], alvo[::5]
        e = G.estimar(G.Nuvem(feito), nuvem)
        q = K.casar_plano([tuple(sinal(c) for c in p) for p in feito], ref, SINAL["espaco"], SINAL["espaco"])["ganhos"]
        saida[nome] = {"nada": erro(teste, (1, 1, 1), certo), "quantis": erro(teste, q, certo),
                       "igualar": erro(teste, [g * 2 ** e["ev"] for g in e["ganhos"]], certo),
                       "confianca": e["confianca"]}
    return saida


def quantil(v, q):
    v = sorted(v)
    return round(v[min(len(v) - 1, int(q * len(v)))], 1)


def resumo(res):
    if not res:
        return None
    d = [r["diferente"] for r in res]
    return {"pares": len(res), "mediana": {m: quantil([x[m] for x in d], .5) for m in ("nada", "quantis", "igualar")},
            "p90": {m: quantil([x[m] for x in d], .9) for m in ("nada", "quantis", "igualar")},
            "melhora_em_%": {m: round(100 * sum(x[m] < x["nada"] - 1 for x in d) / len(d)) for m in ("quantis", "igualar")},
            "piora_em_%": {m: round(100 * sum(x[m] > x["nada"] + 1 for x in d) / len(d)) for m in ("quantis", "igualar")},
            "sem_diferenca_mediana": {m: quantil([r["igual"][m] for r in res], .5) for m in ("quantis", "igualar")},
            "sem_diferenca_p90": {m: quantil([r["igual"][m] for r in res], .9) for m in ("quantis", "igualar")}}


def main():
    arquivo = sys.argv[1]
    planos = V.planos(arquivo)
    ns = sorted({n for v in CENAS.values() for n in v})
    with ThreadPoolExecutor(4) as ex:
        dados = dict(zip(ns, ex.map(partial(ler, arquivo), [planos[n - 1] for n in ns])))
    rnd, tarefas = random.Random(2026), []
    for cena, lista in CENAS.items():
        pares = [(a, b) for a in lista for b in lista if a != b]
        rnd.shuffle(pares)
        tarefas += [(cena, dados[a], dados[b], i) for i, (a, b) in enumerate(pares[:PARES])]
    with ProcessPoolExecutor() as ex:
        res = list(ex.map(ensaio, tarefas, chunksize=2))
    saida = {"metrica": "erro médio por pixel, códigos de 10 bits", "arquivo": Path(arquivo).name, "cenas": {}}
    for cena in CENAS:
        saida["cenas"][cena] = resumo([r for r in res if r["cena"] == cena])
    for nome, dentro in (("escolha", True), ("conferencia", False)):
        g = [r for r in res if (r["cena"] in ESCOLHA) == dentro]
        saida[nome] = resumo(g)
        for conf in ("boa", "baixa"):
            saida[f"{nome}_confianca_{conf}"] = resumo([r for r in g if r["diferente"]["confianca"] == conf])
    print(json.dumps(saida, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
