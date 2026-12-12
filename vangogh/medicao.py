# SPDX-License-Identifier: Apache-2.0
"""Medição de erro entre duas listas de cores RGB."""
from math import ceil, isfinite, sqrt

LIMITE_PILOTO = 0.002  # Limite do ensaio sintético. Não é tolerância perceptiva.


def medir(real, ref):
    """Erro por amostra = maior desvio absoluto entre os três canais."""
    erros = []
    for x, y in zip(real, ref, strict=True):
        if len(x) != 3 or len(y) != 3 or not all(map(isfinite, (*x, *y))):
            raise ValueError('Esperadas duas cores RGB finitas')
        erros.append(max(abs(a-b) for a, b in zip(x, y)))
    erros.sort()
    if not erros or not all(map(isfinite, erros)):
        raise ValueError("Medição inválida")
    n = len(erros)
    return dict(n=n, rmse_pior_canal=sqrt(sum(e*e for e in erros)/n),
                p95=erros[ceil(.95*n)-1], maximo=max(erros))
