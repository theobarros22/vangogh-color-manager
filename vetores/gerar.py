# SPDX-License-Identifier: Apache-2.0
"""Gera vetores de referência da receita v1 com uma fórmula independente do motor.

A fórmula fechada abaixo não importa vangogh.motor. Ela escreve a sequência
contraste -> exposição -> saturação como 2^ev * pivo^(1-p) * c^p, a mesma
álgebra usada como oráculo em piloto.py. Rode com: python vetores/gerar.py
"""
import json
import re
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from vangogh import receita as R  # noqa: E402  (só para ler as receitas de exemplo)


def referencia(rgb, ev, p, sat, pivo=0.18, w=(0.2126, 0.7152, 0.0722)):
    t = [2.0 ** ev * pivo ** (1 - p) * c ** p for c in rgb]
    y = w[0]*t[0] + w[1]*t[1] + w[2]*t[2]
    return [sat*c + (1 - sat)*y for c in t]


def entradas():
    fixas = [[0, 0, 0], [0.18, 0.18, 0.18], [0.5, 0.5, 0.5], [1, 1, 1], [2, 2, 2],
             [1, 0, 0], [0, 1, 0], [0, 0, 1], [0, 1, 1], [1, 0, 1], [1, 1, 0],
             [0.9, 0.55, 0.4], [0.05, 0.02, 0.01]]
    rnd = random.Random(20261212)
    fora_da_grade = [[round(rnd.uniform(0.001, 0.999), 6) for _ in range(3)] for _ in range(16)]
    return [[float(c) for c in x] for x in fixas + fora_da_grade]


def parametros(rec):
    ev, p, sat, pivo = 0.0, 1.0, 1.0, 0.18
    ordem = [op["op"] for op in rec["operations"] if op["enabled"]]
    assert ordem in ([], ["contrast", "exposure", "saturation"]), ordem
    for op in rec["operations"]:
        ev = op.get("ev", ev); p = op.get("power", p)
        sat = op.get("amount", sat); pivo = op.get("pivot", pivo)
    return ev, p, sat, pivo


def main():
    casos = {}
    for nome in ("identity", "wheat", "piloto-alvo"):
        rec = R.ler((RAIZ / "examples" / f"{nome}.json").read_bytes())
        ev, p, sat, pivo = parametros(rec)
        casos[nome] = dict(arquivo=f"examples/{nome}.json", hash=R.hash_receita(rec),
                           saidas=[referencia(x, ev, p, sat, pivo) for x in entradas()])
    doc = dict(descricao="Vetores da receita v1. Saídas pela fórmula fechada de vetores/gerar.py.",
               dominio="RGB linear, primárias BT.709/sRGB, D65, ponto flutuante, sem recorte",
               tolerancia_absoluta=1e-12, entradas=entradas(), casos=casos)
    texto = json.dumps(doc, indent=1, ensure_ascii=False, allow_nan=False)
    # Uma cor por linha, para diffs legíveis.
    texto = re.sub(r"\[\s+([-0-9.e+]+),\s+([-0-9.e+]+),\s+([-0-9.e+]+)\s+\]", r"[\1, \2, \3]", texto)
    (RAIZ / "vetores" / "receita-v1.json").write_text(texto + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
