# SPDX-License-Identifier: Apache-2.0
# Portions derived from FilmCraft (https://github.com/storytold/filmcraft, commit 7319257,
# crates/render/src/effects.rs: curve_lut, hue_lut, vs_sat_lut, hsl_key), used under the MIT License:
# Copyright (c) 2026 ArtCraft Team and the FilmCraft contributors. See THIRD_PARTY_NOTICES.md.
"""Curvas por pontos (F4, segunda parte): RGB, matiz e luma vs saturação.

As curvas trabalham no sinal s = c^(1/2,4) (BT.1886 com Lb = 0, a mesma potência do
espaço `rec709-bt1886`), não na luz linear: é nesse sinal que o colorista lê a imagem.
A receita continua em luz linear; cada operação codifica, aplica e decodifica.

Interpolação: Hermite cúbica monotônica (Fritsch e Carlson, SIAM J. Numer. Anal. 17(2),
1980). Entre dois pontos a curva nunca passa do maior nem do menor dos dois, então uma
curva crescente continua crescente e um ganho de saturação nunca fica negativo.

Fora dos pontos:
- dentro de [0, 1], a curva fica plana no valor do ponto da ponta (convenção de editor);
- abaixo de 0 e acima de 1 (negativos e superbrancos), segue com inclinação 1 a partir do
  valor da curva na borda, como o FilmCraft faz acima do branco HDR. Nada é recortado.

Matiz: decomposição Y'CbCr do BT.709 no mesmo sinal. Girar ou escalar (Cb, Cr) não muda
Y', então as curvas de matiz e de saturação preservam a luma exatamente. Matiz 0 é o
vermelho primário do BT.709 e cresce na direção do amarelo; a unidade é volta (0 a 1).
"""
from math import atan2, copysign, cos, hypot, pi, sin

GAMA = 2.4
KR, KB = 0.2126, 0.0722
KG = 1.0 - KR - KB
ESCALA_CB = 2.0 * (1.0 - KB)  # 1,8556
ESCALA_CR = 2.0 * (1.0 - KR)  # 1,5748
# Abaixo deste raio de croma (no plano CbCr, sinal) o matiz é ruído: o deslocamento de luma
# por matiz entra proporcional ao raio, para não mexer em cinzas. Equivale a ~5 % de saturação.
RAIO_CINZA = 0.025


def codificar(v):
    return copysign(abs(v) ** (1.0 / GAMA), v)


def decodificar(s):
    return copysign(abs(s) ** GAMA, s)


def tangentes(pts):
    """Tangentes de Fritsch-Carlson para pontos com x estritamente crescente."""
    m = len(pts)
    d = [(pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]) for i in range(m - 1)]
    t = [0.0] * m
    t[0], t[m - 1] = d[0], d[m - 2]
    for i in range(1, m - 1):
        t[i] = 0.0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2.0
    for i in range(m - 1):
        if d[i] == 0:
            t[i] = t[i + 1] = 0.0
            continue
        a, b = t[i] / d[i], t[i + 1] / d[i]
        h = a * a + b * b
        if h > 9.0:
            k = 3.0 / h ** 0.5
            t[i], t[i + 1] = k * a * d[i], k * b * d[i]
    return t


class Curva:
    """Curva monotônica por pontos [[x, y], ...] (x estritamente crescente, ao menos 1 ponto)."""

    def __init__(self, pontos):
        self.p = [(float(x), float(y)) for x, y in pontos]
        if not self.p:
            raise ValueError("curva sem pontos")
        if any(b[0] <= a[0] for a, b in zip(self.p, self.p[1:])):
            raise ValueError("x deve ser estritamente crescente")
        self.t = tangentes(self.p) if len(self.p) > 1 else [0.0]

    def interna(self, x):
        """Valor em x, plano fora dos pontos das pontas."""
        p, t = self.p, self.t
        if x <= p[0][0]:
            return p[0][1]
        if x >= p[-1][0]:
            return p[-1][1]
        lo, hi = 0, len(p) - 1
        while hi - lo > 1:
            meio = (lo + hi) // 2
            if p[meio][0] <= x:
                lo = meio
            else:
                hi = meio
        (x0, y0), (x1, y1) = p[lo], p[hi]
        h = x1 - x0
        u = (x - x0) / h
        u2, u3 = u * u, u * u * u
        return ((2 * u3 - 3 * u2 + 1) * y0 + (u3 - 2 * u2 + u) * h * t[lo]
                + (-2 * u3 + 3 * u2) * y1 + (u3 - u2) * h * t[hi])

    def __call__(self, s):
        """Curva de tom no sinal: inclinação 1 abaixo de 0 e acima de 1."""
        if s < 0.0:
            return self.interna(0.0) + s
        if s > 1.0:
            return self.interna(1.0) + (s - 1.0)
        return self.interna(s)


class CurvaPeriodica:
    """Curva de matiz: período 1, pontos repetidos uma volta antes e depois (sem emenda no vermelho)."""

    def __init__(self, pontos):
        pts = sorted((float(x), float(y)) for x, y in pontos)
        if len(pts) == 1:
            self.const, self.c = pts[0][1], None
            return
        self.const = None
        self.c = Curva([(x + k, y) for k in (-1.0, 0.0, 1.0) for x, y in pts])

    def __call__(self, h):
        if self.c is None:
            return self.const
        return self.c.interna(h % 1.0)


def ycbcr(v):
    y = KR * v[0] + KG * v[1] + KB * v[2]
    return y, (v[2] - y) / ESCALA_CB, (v[0] - y) / ESCALA_CR


def rgb(y, cb, cr):
    r = y + ESCALA_CR * cr
    b = y + ESCALA_CB * cb
    return r, (y - KR * r - KB * b) / KG, b


# Ângulo de (Cb, Cr) do vermelho primário e sentido em que o amarelo cresce.
_, _CB_R, _CR_R = ycbcr((1.0, 0.0, 0.0))
ANGULO_VERMELHO = atan2(_CR_R, _CB_R)
_, _CB_Y, _CR_Y = ycbcr((1.0, 1.0, 0.0))
SENTIDO = 1.0 if ((atan2(_CR_Y, _CB_Y) - ANGULO_VERMELHO) % (2 * pi)) < pi else -1.0


def matiz(cb, cr):
    """Matiz em voltas (0 = vermelho BT.709, crescendo para o amarelo)."""
    return (SENTIDO * (atan2(cr, cb) - ANGULO_VERMELHO) / (2 * pi)) % 1.0


def matiz_de(rgb_sinal):
    _, cb, cr = ycbcr(rgb_sinal)
    return matiz(cb, cr)


def aplicar_tom(rgb_lin, curvas):
    """`curvas`: dict com master, red, green, blue (objetos Curva, todos opcionais)."""
    v = [codificar(c) for c in rgb_lin]
    m = curvas.get("master")
    if m is not None:
        v = [m(s) for s in v]
    for i, k in enumerate(("red", "green", "blue")):
        c = curvas.get(k)
        if c is not None:
            v[i] = c(v[i])
    return tuple(decodificar(s) for s in v)


def aplicar_matiz(rgb_lin, curvas):
    """`curvas`: hue_vs_hue (deslocamento em voltas), hue_vs_sat (ganho), hue_vs_luma
    (soma à luma, no sinal), luma_vs_sat (ganho pela luma). Todas lidas no matiz e na luma
    de entrada, como no FilmCraft."""
    y, cb, cr = ycbcr([codificar(c) for c in rgb_lin])
    raio = hypot(cb, cr)
    if raio == 0.0:
        h0 = 0.0
    else:
        h0 = matiz(cb, cr)
    ganho = 1.0
    c = curvas.get("hue_vs_sat")
    if c is not None:
        ganho *= c(h0)
    c = curvas.get("luma_vs_sat")
    if c is not None:
        ganho *= c.interna(y)
    cb, cr = cb * ganho, cr * ganho
    c = curvas.get("hue_vs_hue")
    if c is not None:
        a = SENTIDO * 2 * pi * c(h0)
        ca, sa = cos(a), sin(a)
        cb, cr = cb * ca - cr * sa, cb * sa + cr * ca
    c = curvas.get("hue_vs_luma")
    if c is not None:
        y += c(h0) * min(1.0, raio / RAIO_CINZA)
    return tuple(decodificar(s) for s in rgb(y, cb, cr))


# --- Secundárias (receita v4) ------------------------------------------------------
# Chave por matiz, saturação e luma, adaptada do HSL Secondary do FilmCraft (hsl_key em
# crates/render/src/effects.rs, MIT). Diferenças: matiz e luma do Y'CbCr acima (não HSL),
# saturação (máx − mín)/máx do sinal, e cinzas fora de uma chave de matiz.
def saturacao_sinal(v):
    m = max(v)
    return 0.0 if m <= 0.0 else min(1.0, max(0.0, (m - min(v)) / m))


def chave(v, camada):
    """Peso 0..1 de uma cor de sinal `v` na chave de `camada` (dict validado)."""
    y, cb, cr = ycbcr(v)
    soft = camada["softness"]
    largura = camada["hue_width"]
    if largura >= 1.0:
        mh = 1.0
    else:
        raio = hypot(cb, cr)
        h = matiz(cb, cr) if raio > 0.0 else 0.0
        dh = abs(h - camada["hue"])
        dh = min(dh, 1.0 - dh)
        mh = (1.0 - min(1.0, max(0.0, (dh - largura / 2.0) / soft))) * min(1.0, raio / RAIO_CINZA)
    smin = camada["sat_min"]
    ms = 1.0 if smin <= 0.0 else min(1.0, max(0.0, (saturacao_sinal(v) - smin) / soft))
    lmin, lmax = camada["luma_min"], camada["luma_max"]
    acima = 1.0 if lmin <= 0.0 else min(1.0, max(0.0, (y - lmin) / soft))
    abaixo = 1.0 if lmax >= 1.0 else min(1.0, max(0.0, (lmax - y) / soft))
    return mh * ms * min(acima, abaixo)


def aplicar_secundaria(rgb_lin, camadas):
    """Camadas em sequência: cada uma recorta a sua chave na saída da anterior e corrige
    dentro dela (giro de matiz, ganho de croma, soma à luma e ganhos por canal no sinal)."""
    v = [codificar(c) for c in rgb_lin]
    for cam in camadas:
        k = chave(v, cam)
        if k == 0.0:
            continue
        y, cb, cr = ycbcr(v)
        g = cam["sat_gain"]
        cb, cr = cb * g, cr * g
        a = SENTIDO * 2 * pi * cam["hue_shift"]
        if a != 0.0:
            ca, sa = cos(a), sin(a)
            cb, cr = cb * ca - cr * sa, cb * sa + cr * ca
        y += cam["luma_offset"]
        c = [s * ganho for s, ganho in zip(rgb(y, cb, cr), cam["gains"])]
        v = [a0 + k * (b0 - a0) for a0, b0 in zip(v, c)]
    return tuple(decodificar(s) for s in v)
