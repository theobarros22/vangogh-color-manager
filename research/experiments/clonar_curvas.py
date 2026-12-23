# SPDX-License-Identifier: Apache-2.0
"""Fase C: clonar só com referência, em fotos reais e com verdade conhecida.

Cada ensaio sorteia fotos disjuntas: umas fazem o filme a graduar, outras a referência, que
recebe um look conhecido. O método vê só o filme sem grading e a referência graduada. O erro é
medido no filme: média por pixel do maior desvio entre canais, em códigos de 10 bits, contra o
filme graduado pelo look verdadeiro. "nada" é o filme sem grading.

As fotos não entram no repositório. O registro usou o conjunto val2017 do COCO. A primeira
metade (ordem alfabética) serviu para escolher o método e as constantes; use --parte 2 para a
conferência em fotos que não participaram da escolha.

Uso: python -B research/experiments/clonar_curvas.py PASTA --parte 2 > research/findings/clonar-curvas.json
"""
import argparse
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from vangogh import clonar as C  # noqa: E402
from vangogh import clonar_curvas as CC  # noqa: E402
from vangogh import espacos as E  # noqa: E402
from vangogh import receita as R  # noqa: E402
from vangogh import video as V  # noqa: E402

ESP = "rec709-bt1886"


def _look(ops):
    dom = {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)}
    return R.validar({"schema": R.ESQUEMA_V3, "id": "look", "name": "look", "revision": 1, "domain": dom,
                      "operations": ops})


def _canais(r, g, b):
    return {"op": "curves", "red": r, "green": g, "blue": b}


LOOKS = {
    "sol-de-trigo": _look([{"op": "contrast", "power": 1.12, "pivot": 0.18}, {"op": "exposure", "ev": -0.45},
                           {"op": "saturation", "amount": 0.97}]),
    "teal-laranja": _look([_canais([[0, 0], [.25, .2], [.5, .52], [.75, .81], [1, 1]],
                                   [[0, .02], [.25, .24], [.5, .5], [.75, .76], [1, .97]],
                                   [[0, .05], [.25, .29], [.5, .49], [.75, .68], [1, .88]]),
                           {"op": "saturation", "amount": 0.95}]),
    "desbotado-quente": _look([_canais([[0, .07], [.5, .54], [1, .96]], [[0, .06], [.5, .51], [1, .93]],
                                       [[0, .06], [.5, .46], [1, .85]]), {"op": "saturation", "amount": 0.75}]),
    "prata-retida": _look([{"op": "curves", "master": [[0, 0], [.25, .17], [.5, .52], [.75, .85], [1, 1]]},
                           {"op": "saturation", "amount": 0.45}]),
    "noite-fria": _look([_canais([[0, 0], [.5, .36], [1, .8]], [[0, .01], [.5, .41], [1, .86]],
                                 [[0, .03], [.5, .49], [1, .95]]), {"op": "saturation", "amount": 0.8}]),
}


def aplicar(sinais, rec):
    return [C._codificar(R.aplicar(E.para_linear(s, ESP), rec), ESP) for s in sinais]


def erro(a, b):
    return sum(max(abs(x - y) for x, y in zip(p, q)) for p, q in zip(a, b)) / len(a) * C.CODIGOS_10_BITS


def ensaio(t):
    nome, origem, ref = t
    look = LOOKS[nome]
    ref_g = [aplicar(q, look) for q in ref]
    teste = [p for q in origem for p in q[::4]]
    alvo = aplicar(teste, look)
    r = CC.de_referencia(origem, ref_g)
    cautela, CC.CAUTELA = CC.CAUTELA, 0.0
    livre = CC.de_referencia(origem, ref_g)  # sem encolher por falta de quadros
    CC.CAUTELA = cautela
    try:
        v1 = C.clonar_referencia([{"rgb": q} for q in origem], [{"rgb": q} for q in ref_g], ESP, maximo=1500)
        com_v1 = aplicar(teste, v1["receita"])
    except C.ClonagemInvalida:  # a v1 recusa; o filme fica sem grading
        com_v1 = teste
    return {"look": nome, "nada": erro(teste, alvo), "v1": erro(com_v1, alvo),
            "curvas": erro(aplicar(teste, r["receita"]), alvo),
            "curvas-sem-cautela": erro(aplicar(teste, livre["receita"]), alvo)}


def mediana(v):
    v = sorted(v)
    return round((v[(len(v) - 1) // 2] + v[len(v) // 2]) / 2, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta")
    ap.add_argument("--parte", type=int, choices=(1, 2), default=2)
    ap.add_argument("--ensaios", type=int, default=12)
    a = ap.parse_args()
    fotos = sorted(p for p in Path(a.pasta).iterdir() if p.suffix.lower() in V.IMAGENS)
    meio = len(fotos) // 2
    fotos = fotos[:meio] if a.parte == 1 else fotos[meio:]
    im = [V.amostras_reduzidas(f, largura=40)[1][0]["rgb"] for f in fotos]
    rnd = random.Random(2026)
    saida = {"metrica": "erro médio no filme graduado, códigos de 10 bits; mediana dos ensaios",
             "fotos": [f.name for f in fotos], "parte": a.parte, "ensaios_por_look": a.ensaios, "casos": {}}
    with ProcessPoolExecutor() as ex:
        for no, nr in ((1, 1), (4, 1), (4, 6), (8, 12)):
            if no + nr > len(im):
                continue
            tarefas = []
            for nome in LOOKS:
                for _ in range(a.ensaios):
                    s = rnd.sample(im, no + nr)
                    tarefas.append((nome, s[:no], s[no:]))
            res = list(ex.map(ensaio, tarefas, chunksize=4))
            caso = {"pior_caso": round(max(r["curvas"] - r["nada"] for r in res), 1),
                    "pior_caso_sem_cautela": round(max(r["curvas-sem-cautela"] - r["nada"] for r in res), 1),
                    "melhora_sem_cautela_em_%": round(100 * sum(r["curvas-sem-cautela"] < r["nada"] for r in res) / len(res)),
                    "melhora_em_%": round(100 * sum(r["curvas"] < r["nada"] for r in res) / len(res)),
                    "vence_v1_em_%": round(100 * sum(r["curvas"] < r["v1"] for r in res) / len(res))}
            for k in ("nada", "v1", "curvas", "curvas-sem-cautela"):
                caso[k] = {n: mediana([r[k] for r in res if r["look"] == n]) for n in LOOKS}
                caso[k]["todos"] = mediana([r[k] for r in res])
            saida["casos"][f"{no} do filme, {nr} de referência"] = caso
            print(no, nr, {k: v for k, v in caso.items() if not isinstance(v, dict)},
                  {k: caso[k]["todos"] for k in ("nada", "v1", "curvas", "curvas-sem-cautela")}, file=sys.stderr)
    print(json.dumps(saida, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
