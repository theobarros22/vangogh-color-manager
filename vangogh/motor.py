# SPDX-License-Identifier: Apache-2.0
"""Funções de cor determinísticas em ponto flutuante de 64 bits.

O motor não lê arquivos, não conhece a interface nem editores. Cada função
recebe e devolve trincas RGB em RGB linear com primárias BT.709/sRGB e branco
D65. Valores negativos ou acima de 1 não são limitados: a política de recorte
pertence à saída.
"""
from math import copysign, isfinite

PESOS_BT709 = (0.2126, 0.7152, 0.0722)
PIVO_PADRAO = 0.18


def luma(rgb, pesos=PESOS_BT709):
    return sum(c * w for c, w in zip(rgb, pesos))


def exposicao(rgb, ev):
    """Ganho linear de 2^ev. Independe do pivô."""
    g = 2.0 ** ev
    return tuple(c * g for c in rgb)


def contraste(rgb, potencia, pivo=PIVO_PADRAO):
    """Potência em torno do pivô: pivo * (c / pivo) ^ potencia.

    Para c < 0 a função é estendida de forma ímpar (espelhada), o que mantém
    continuidade em zero e evita números complexos. Valores negativos só
    aparecem fora do domínio da carta e são registrados como tal pelas medições.
    """
    return tuple(copysign(pivo * (abs(c) / pivo) ** potencia, c) for c in rgb)


def saturacao(rgb, fator, pesos=PESOS_BT709):
    """Interpola cada canal em relação à luminância: y + fator * (c - y)."""
    y = luma(rgb, pesos)
    return tuple(y + fator * (c - y) for c in rgb)


def balanco_branco(rgb, ganhos):
    """Ganho por canal em luz linear (von Kries no RGB de trabalho)."""
    return tuple(c * g for c, g in zip(rgb, ganhos))


def cdl(rgb, slope, offset, power):
    """ASC CDL (slope, offset, power) sem recorte: x' = x·slope + offset; x'^power se x' ≥ 0.

    Abaixo de zero o valor passa linear, como o estilo CDL_NO_CLAMP do OpenColorIO. A versão
    1.2 da ASC recorta em [0, 1]; aqui o recorte é decisão da saída, como no resto do motor.
    """
    out = []
    for c, s, o, p in zip(rgb, slope, offset, power):
        x = c * s + o
        out.append(x ** p if x > 0 else x)
    return tuple(out)


def misturar(origem, resultado, intensidade):
    """Intensidade 0 devolve a origem e 1 devolve o resultado, exatamente."""
    if intensidade == 0:
        return tuple(origem)
    if intensidade == 1:
        return tuple(resultado)
    return tuple(a + intensidade * (b - a) for a, b in zip(origem, resultado))


def aplicar_global(rgb, receita):
    """Transformação histórica do piloto: (ev, contraste, saturação).

    Mantém a mesma ordem de operações em ponto flutuante de piloto.py para que
    os resultados registrados no estudo continuem reproduzíveis bit a bit.
    Equivale à sequência contraste -> exposição -> saturação com pivô 0,18.
    """
    ev, pot, sat = receita
    t = [PIVO_PADRAO * 2 ** ev * (x / PIVO_PADRAO) ** pot for x in rgb]
    y = luma(t)
    return tuple(y + sat * (x - y) for x in t)


def rgb_finito(rgb):
    return len(rgb) == 3 and all(isinstance(c, (int, float)) and not isinstance(c, bool)
                                 and isfinite(c) for c in rgb)
