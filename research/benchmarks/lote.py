# SPDX-License-Identifier: Apache-2.0
"""Desempenho do lote em Python puro (P5): tempo por imagem e por megapixel.

Duas imagens sintéticas por profundidade: ruído (pior caso para o cache de cores) e
gradiente suave (muitas cores repetidas, mais próximo de fotografia). Mede só o
processamento e a gravação PNG; sem disco lento nem decodificação de outros formatos.
Uso: python -B research/benchmarks/lote.py [--lado 960x540]
"""
import argparse
import json
import platform
import random
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from vangogh import lote as B  # noqa: E402
from vangogh import png as P  # noqa: E402
from vangogh import receita as R  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lado", default="960x540")
    a = ap.parse_args()
    w, h = map(int, a.lado.split("x"))
    rec = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
    res = {"python": platform.python_version(), "numpy": B._np.__version__ if B._np is not None else None, "maquina": platform.machine(), "lado": [w, h], "casos": {}}
    for bits in (8, 16):
        m = (1 << bits) - 1
        rnd = random.Random(bits)
        ruido = [rnd.randrange(m + 1) for _ in range(w * h * 3)]
        grad = []
        for y in range(h):
            for x in range(w):
                grad += [round(m * x / (w - 1)), round(m * y / (h - 1)), round(m * (x + y) / (w + h - 2))]
        for nome, vals in (("ruido", ruido), ("gradiente", grad)):
            img = P.ler(P.gravar(w, h, bits, 3, vals))
            t0 = time.perf_counter()
            pr = B.Processador(rec, bits)
            t1 = time.perf_counter()
            puro = B.processar(img, pr, numpy=False)
            t2 = time.perf_counter()
            caso = {"tabela_s": round(t1 - t0, 3), "puro_s": round(t2 - t1, 2),
                    "puro_s_por_megapixel": round((t2 - t1) / (w * h / 1e6), 2),
                    "cores_distintas": len(set(zip(vals[::3], vals[1::3], vals[2::3])))}
            if B._np is not None:
                t3 = time.perf_counter()
                rapido = B.processar(img, pr, numpy=True)
                t4 = time.perf_counter()
                caso.update(numpy_s=round(t4 - t3, 3), numpy_s_por_megapixel=round((t4 - t3) / (w * h / 1e6), 3),
                            ganho=round((t2 - t1) / (t4 - t3), 1), bytes_identicos=rapido == puro)
            res["casos"][f"{bits}bits/{nome}"] = caso
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
