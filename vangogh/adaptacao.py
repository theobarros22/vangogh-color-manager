"""Adaptação cromática (receita v5, docs/receita-v5.md).

A operação `chromatic_adaptation` diz qual era o branco da cena (cromaticidade xy CIE 1931)
e leva esse branco para o D65 do espaço de trabalho pela transformação de Bradford, em luz
linear BT.709. O efeito é uma matriz 3×3 fixa por receita: cabe numa LUT 3D e nos plugins.

Por que Bradford e não ganhos por canal: com a carta de 24 cores renderizada espectralmente
sob corpo negro (research/experiments/adaptacao_cromatica.py), ganhos no RGB BT.709 deixam
ΔE2000 médio de 8,2 a 2.700 K (máximo 31); Bradford deixa 2,2 (máximo 5,1). Bradford também
venceu Von Kries, CAT02 e CAT16 de 2.700 a 10.000 K.

Temperatura e tint são só da interface: `branco_de_temperatura` converte (K, tint) em xy pelo
locus de Planck de Krystek (1985) no plano uv CIE 1960. Tint é o desvio perpendicular ao locus
(Duv) em milésimos, com sinal trocado: tint positivo puxa para o magenta, como nos editores. A
receita guarda só o xy, que é o que define o efeito.
"""
from math import hypot

from .espacos import BRANCOS, _inversa, _mul, _xyz, aplicar_matriz, matriz_rgb_para_xyz

# Bradford (Lam 1985), como na CIE 159 / ICC v4. Linhas = cones L, M, S.
BRADFORD = ((0.8951, 0.2664, -0.1614),
            (-0.7502, 1.7135, 0.0367),
            (0.0389, -0.0685, 1.0296))
D65 = BRANCOS["d65"]
T_NEUTRA = 6504.0  # temperatura que o painel mostra quando não há adaptação
FAIXA_T = (2000.0, 15000.0)  # validade da aproximação de Krystek (1.000 a 15.000 K)
FAIXA_TINT = (-30.0, 30.0)   # Duv × 1000, sinal trocado


def matriz(branco):
    """Matriz RGB linear BT.709 -> RGB linear BT.709 que leva o branco `branco` (xy) ao D65."""
    rgb_xyz = matriz_rgb_para_xyz("bt709")
    xyz_rgb = _inversa(rgb_xyz)
    origem = aplicar_matriz(BRADFORD, _xyz(branco))
    destino = aplicar_matriz(BRADFORD, _xyz(D65))
    escala = tuple(destino[i] / origem[i] for i in range(3))
    cat = _mul(_inversa(BRADFORD), tuple(tuple(BRADFORD[i][j] * escala[i] for j in range(3))
                                         for i in range(3)))
    return _mul(xyz_rgb, _mul(cat, rgb_xyz))


def aplicar(rgb, m):
    return aplicar_matriz(m, rgb)


def planck_uv(t):
    """Locus de Planck em uv CIE 1960 (Krystek 1985, erro < 1e-4 de 1.000 a 15.000 K)."""
    u = (0.860117757 + 1.54118254e-4 * t + 1.28641212e-7 * t * t) / (1 + 8.42420235e-4 * t + 7.08145163e-7 * t * t)
    v = (0.317398726 + 4.22806245e-5 * t + 4.20481691e-8 * t * t) / (1 - 2.89741816e-5 * t + 1.61456053e-7 * t * t)
    return u, v


def _normal(t):
    """Normal unitária ao locus em t, apontando para Duv positivo (acima do locus, verde)."""
    h = t * 1e-4
    u1, v1 = planck_uv(t - h)
    u2, v2 = planck_uv(t + h)
    du, dv = u2 - u1, v2 - v1
    n = hypot(du, dv)
    return dv / n, -du / n  # tangente (T crescente) girada 90° no sentido horário


def uv_para_xy(u, v):
    d = 2 * u - 8 * v + 4
    return 3 * u / d, 2 * v / d


def xy_para_uv(x, y):
    d = -2 * x + 12 * y + 3
    return 4 * x / d, 6 * y / d


def branco_de_temperatura(t, tint=0.0):
    """(K, tint) da interface -> xy. Em (6504 K, 0) devolve exatamente o D65.

    O locus de Planck passa a 0,0032 Duv do D65; para que o ponto neutro dos controles seja o
    branco de trabalho, todo o locus é deslocado pela diferença medida em 6504 K."""
    if t == T_NEUTRA and tint == 0:
        return D65
    u0, v0 = planck_uv(T_NEUTRA)
    ud, vd = xy_para_uv(*D65)
    u, v = planck_uv(t)
    nu, nv = _normal(t)
    duv = -tint / 1000.0
    return uv_para_xy(u + duv * nu + (ud - u0), v + duv * nv + (vd - v0))
