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
from math import copysign, log, log2, log10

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


# --- Curvas log de câmera (F3) ------------------------------------------------------
# Linear = exposição relativa de cena (cinza 18 % = 0,18); sinal = código / 1023 em faixa
# total, como nos documentos dos fabricantes. Não são ímpares: cada uma tem um trecho
# linear abaixo do corte que se estende aos negativos, e o trecho log vale acima dele.
# Constantes copiadas dos documentos publicados (citados em docs/LOG.md) e conferidas
# contra o OpenColorIO 2.6 nos testes.

# ARRI, "ALEXA LogC Curve - Usage in VFX" (2017), tabela para EI 800.
_LC3 = dict(cut=0.010591, a=5.555556, b=0.052272, c=0.247190, d=0.385537, e=5.367655, f=0.092809)


def logc3_codificar(x):
    k = _LC3
    return k["c"] * log10(k["a"] * x + k["b"]) + k["d"] if x > k["cut"] else k["e"] * x + k["f"]


def logc3_decodificar(t):
    k = _LC3
    if t > k["e"] * k["cut"] + k["f"]:
        return (10 ** ((t - k["d"]) / k["c"]) - k["b"]) / k["a"]
    return (t - k["f"]) / k["e"]


# ARRI, "ARRI LogC4 Logarithmic Color Space Specification" (2022).
_LC4_A = (2 ** 18 - 16) / 117.45
_LC4_B = (1023 - 95) / 1023
_LC4_C = 95 / 1023
_LC4_S = (7 * log(2) * 2 ** (7 - 14 * _LC4_C / _LC4_B)) / (_LC4_A * _LC4_B)
_LC4_T = (2 ** (14 * (-_LC4_C / _LC4_B) + 6) - 64) / _LC4_A


def logc4_codificar(x):
    if x >= _LC4_T:
        return (log2(_LC4_A * x + 64) - 6) / 14 * _LC4_B + _LC4_C
    return (x - _LC4_T) / _LC4_S


def logc4_decodificar(e):
    if e >= 0:
        return (2 ** (14 * (e - _LC4_C) / _LC4_B + 6) - 64) / _LC4_A
    return e * _LC4_S + _LC4_T


# Sony, "Technical Summary for S-Gamut3.Cine/S-Log3 and S-Gamut3/S-Log3".
def slog3_codificar(x):
    if x >= 0.01125:
        return (420 + log10((x + 0.01) / (0.18 + 0.01)) * 261.5) / 1023
    return (x * (171.2102946929 - 95) / 0.01125 + 95) / 1023


def slog3_decodificar(y):
    if y >= 171.2102946929 / 1023:
        return 10 ** ((y * 1023 - 420) / 261.5) * (0.18 + 0.01) - 0.01
    return (y * 1023 - 95) * 0.01125 / (171.2102946929 - 95)


# Panasonic, "VARICAM V-Log/V-Gamut" (2014).
_VL_B, _VL_C, _VL_D = 0.00873, 0.241514, 0.598206


def vlog_codificar(x):
    return 5.6 * x + 0.125 if x < 0.01 else _VL_C * log10(x + _VL_B) + _VL_D


def vlog_decodificar(y):
    return (y - 0.125) / 5.6 if y < 0.181 else 10 ** ((y - _VL_D) / _VL_C) - _VL_B


# RED, "White Paper on REDWideGamutRGB and Log3G10" (2017).
_R_A, _R_B, _R_C, _R_G = 0.224282, 155.975327, 0.01, 15.1927


def log3g10_codificar(x):
    x = x + _R_C
    return x * _R_G if x < 0 else _R_A * log10(x * _R_B + 1)


def log3g10_decodificar(y):
    return y / _R_G - _R_C if y < 0 else (10 ** (y / _R_A) - 1) / _R_B - _R_C


# Blackmagic Design, "DaVinci Resolve 17 - DaVinci Wide Gamut Intermediate" (2020).
_DI = dict(A=0.0075, B=7.0, C=0.07329248, M=10.44426855, LIN_CUT=0.00262409, LOG_CUT=0.02740668)


def davinci_codificar(x):
    k = _DI
    return x * k["M"] if x <= k["LIN_CUT"] else (log2(x + k["A"]) + k["B"]) * k["C"]


def davinci_decodificar(y):
    k = _DI
    return y / k["M"] if y <= k["LOG_CUT"] else 2 ** (y / k["C"] - k["B"]) - k["A"]


# Sony, "S-Log2 Technical Paper" (2012). Reflexão de cena: o branco de 90 % vale 1 em x/0,9;
# a câmera multiplica a entrada por 155/219 e grava em faixa legal de 10 bits.
_SL2 = dict(a=0.432699, b=0.037584, c=0.616596 + 0.03, inc=5.0, off=0.030001222851889303)


def slog2_codificar(x):
    k = _SL2
    r = x * 155 / 219 / 0.9
    y = k["a"] * log10(r + k["b"]) + k["c"] if r >= 0 else r * k["inc"] + k["off"]
    return (y * 876 + 64) / 1023


def slog2_decodificar(t):
    k = _SL2
    y = (t * 1023 - 64) / 876
    r = 10 ** ((y - k["c"]) / k["a"]) - k["b"] if y >= k["off"] else (y - k["off"]) / k["inc"]
    return r * 0.9 * 219 / 155


# DJI, "White Paper on D-Log and D-Gamut of DJI Cinema Color System" (Zenmuse X9, 2021).
# A DJI não publica a curva da Osmo Pocket 4; a correspondência foi medida contra a LUT
# oficial "Osmo Pocket 4 D-Log to Rec.709" (docs/CAMERAS.md).
_DL = dict(cut=0.0078, m=6.025, n=0.0929, a=0.9892, b=0.0108, c=0.256663, d=0.584555)


def dlog_codificar(x):
    k = _DL
    return k["m"] * x + k["n"] if x <= k["cut"] else log10(x * k["a"] + k["b"]) * k["c"] + k["d"]


def dlog_decodificar(t):
    k = _DL
    if t <= k["m"] * k["cut"] + k["n"]:
        return (t - k["n"]) / k["m"]
    return (10 ** ((t - k["d"]) / k["c"]) - k["b"]) / k["a"]


# Curvas de câmera: não são ímpares nem limitadas a [0, 1] na luz linear.
LOGS = {
    "arri-logc3": (logc3_codificar, logc3_decodificar),
    "arri-logc4": (logc4_codificar, logc4_decodificar),
    "sony-slog3": (slog3_codificar, slog3_decodificar),
    "sony-slog2": (slog2_codificar, slog2_decodificar),
    "dji-dlog": (dlog_codificar, dlog_decodificar),
    "panasonic-vlog": (vlog_codificar, vlog_decodificar),
    "red-log3g10": (log3g10_codificar, log3g10_decodificar),
    "davinci-intermediate": (davinci_codificar, davinci_decodificar),
}

# nome -> (codificar, decodificar): linear -> sinal e sinal -> linear
TRANSFERENCIAS = {
    "linear": (lambda v: v, lambda s: s),
    "srgb": (srgb_codificar, srgb_decodificar),
    "bt709": (bt709_codificar, bt709_decodificar),
    "bt1886": (lambda v: potencia_codificar(v, 2.4), lambda s: potencia_decodificar(s, 2.4)),
    "gamma22": (lambda v: potencia_codificar(v, 2.2), lambda s: potencia_decodificar(s, 2.2)),
    **LOGS,
}
