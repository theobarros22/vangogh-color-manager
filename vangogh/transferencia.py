# SPDX-License-Identifier: Apache-2.0
"""Funções de transferência: sRGB, BT.709/BT.2020 (OETF) e potência pura (BT.1886 com Lb = 0).

Todas usam extensão ímpar para negativos (cores fora da gama depois de uma troca de
primárias) e seguem a curva acima de 1, sem recorte. Recortar é decisão da saída.

Fontes das constantes:
- sRGB: IEC 61966-2-1:1999, limiar linear 0,0031308 e codificado 0,04045.
- BT.709: ITU-R BT.709-6, item 1.2: V = 1,099 L^0,45 − 0,099 para L ≥ 0,018; V = 4,5 L abaixo.
  BT.2020 usa a mesma forma (ITU-R BT.2020-2, tabela 4); para 10 bits as constantes são as
  mesmas do BT.709.
- BT.1886: ITU-R BT.1886, anexo 1, com Lw = 1 e Lb = 0, o que reduz a EOTF a L = V^2,4.
"""
from math import copysign

ALFA_709 = 1.099
BETA_709 = 0.018


def srgb_codificar(v):
    """Luz linear -> sinal sRGB."""
    a = abs(v)
    s = 12.92 * a if a <= 0.0031308 else 1.055 * a ** (1 / 2.4) - 0.055
    return copysign(s, v)


def srgb_decodificar(s):
    a = abs(s)
    v = a / 12.92 if a <= 0.04045 else ((a + 0.055) / 1.055) ** 2.4
    return copysign(v, s)


def bt709_codificar(v):
    """OETF do BT.709: luz de cena -> sinal."""
    a = abs(v)
    s = 4.5 * a if a < BETA_709 else ALFA_709 * a ** 0.45 - (ALFA_709 - 1)
    return copysign(s, v)


def bt709_decodificar(s):
    """Inversa da OETF do BT.709. O limiar é 4,5 × 0,018 = 0,081."""
    a = abs(s)
    v = a / 4.5 if a < 4.5 * BETA_709 else ((a + (ALFA_709 - 1)) / ALFA_709) ** (1 / 0.45)
    return copysign(v, s)


def potencia_codificar(v, gama):
    return copysign(abs(v) ** (1 / gama), v)


def potencia_decodificar(s, gama):
    return copysign(abs(s) ** gama, s)


# nome -> (codificar, decodificar): linear -> sinal e sinal -> linear
TRANSFERENCIAS = {
    "linear": (lambda v: v, lambda s: s),
    "srgb": (srgb_codificar, srgb_decodificar),
    "bt709": (bt709_codificar, bt709_decodificar),
    "bt1886": (lambda v: potencia_codificar(v, 2.4), lambda s: potencia_decodificar(s, 2.4)),
    "gamma22": (lambda v: potencia_codificar(v, 2.2), lambda s: potencia_decodificar(s, 2.2)),
}
