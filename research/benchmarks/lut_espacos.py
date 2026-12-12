# SPDX-License-Identifier: Apache-2.0
"""Erro da LUT por domínio da grade: linear contra sinal codificado.

Pergunta: para um consumidor que entrega e espera sinal codificado (sRGB ou
Rec.709 com BT.1886), é melhor exportar a LUT no espaço de trabalho linear (o
consumidor linearizaria antes e codificaria depois) ou já no sinal codificado?
Mede o erro no sinal de saída, em 4.096 cores aleatórias (semente 26083) e numa
rampa de 1.024 neutros, contra a cadeia exata recortada a [0, 1].

Uso: python -B research/benchmarks/lut_espacos.py [--receita examples/wheat.json]
Escreve JSON em stdout.
"""
import argparse
import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from vangogh import espacos as E  # noqa: E402
from vangogh import lut as L  # noqa: E402
from vangogh import receita as R  # noqa: E402


def recorta(v):
    return tuple(min(1.0, max(0.0, c)) for c in v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--receita", default=str(RAIZ / "examples" / "wheat.json"))
    a = ap.parse_args()
    rec = R.ler(Path(a.receita).read_bytes())
    rnd = random.Random(26083)
    amostras = [tuple(rnd.random() for _ in range(3)) for _ in range(4096)] + [(i / 1023,) * 3 for i in range(1024)]
    res = {"receita": rec["id"], "hash_receita": R.hash_receita(rec), "amostras": len(amostras), "casos": {}}
    for nome in ("srgb", "rec709-bt1886"):
        exata = L.cadeia(rec, nome, nome)
        ref = [recorta(exata(x)) for x in amostras]
        para_lin, de_lin = E.Conversor(nome, E.TRABALHO_V1), E.Conversor(E.TRABALHO_V1, nome)
        for n in (17, 33, 65):
            g_cod = L.ler_cube(L.exportar(rec, n, entrada=nome, saida=nome)[1])
            g_lin = L.ler_cube(L.exportar(rec, n)[1])
            erros = {"codificada": [], "linear": []}
            for x, r in zip(amostras, ref):
                erros["codificada"].append(max(abs(p - q) for p, q in zip(L.interpolar(x, g_cod), r)))
                y = recorta(de_lin(L.interpolar(para_lin(x), g_lin)))
                erros["linear"].append(max(abs(p - q) for p, q in zip(y, r)))
            for k, e in erros.items():
                e.sort()
                res["casos"][f"{nome}/{n}/{k}"] = {"maximo": round(e[-1], 6), "p95": round(e[int(.95 * len(e)) - 1], 6),
                                                   "media": round(sum(e) / len(e), 7),
                                                   "codigos_8bits_max": round(e[-1] * 255, 2),
                                                   "codigos_10bits_max": round(e[-1] * 1023, 2)}
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
