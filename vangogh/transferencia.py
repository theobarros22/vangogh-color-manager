# SPDX-License-Identifier: Apache-2.0
"""Funções de transferência. Só sRGB (IEC 61966-2-1) por enquanto.

Usadas nos ensaios de precisão para quantizar o sinal codificado, como num
arquivo de entrega SDR. A receita v1 continua operando em luz linear; as
transferências entrarão no contrato só em P3, com vetores próprios.
"""
from math import copysign


def srgb_codificar(v):
    """Luz linear -> sinal sRGB. Extensão ímpar para negativos; acima de 1 segue a curva."""
    a = abs(v)
    s = 12.92 * a if a <= 0.0031308 else 1.055 * a ** (1 / 2.4) - 0.055
    return copysign(s, v)


def srgb_decodificar(s):
    a = abs(s)
    v = a / 12.92 if a <= 0.04045 else ((a + 0.055) / 1.055) ** 2.4
    return copysign(v, s)
