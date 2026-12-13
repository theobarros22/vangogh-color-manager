# SPDX-License-Identifier: Apache-2.0
"""Espaços de cor RGB: primárias, ponto branco, transferência e conversões (P3).

Cada espaço é descrito explicitamente por primárias xy, branco xy e transferência.
A matriz RGB -> XYZ é derivada das coordenadas (SMPTE RP 177), não copiada de
tabelas; as tabelas publicadas entram só nos testes, como referência independente.

Limites deliberados:
- Só brancos iguais. Converter entre brancos exige adaptação cromática (Bradford,
  CAT02...), que muda a aparência e precisa de decisão própria; aqui é recusada.
- Faixa (total ou limitada) e matriz Y'CbCr ficam em `precisao.py`: o espaço RGB
  opera sobre sinal normalizado de faixa total.
- Só entram em ESPACOS os espaços com teste contra referência publicada e contra um
  conversor independente (docs/ESPACOS-DE-COR.md).
"""
from . import transferencia as T

PRIMARIAS = {
    # ITU-R BT.709-6, item 1.3; idênticas às do sRGB (IEC 61966-2-1)
    "bt709": ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060)),
    # ITU-R BT.2020-2, tabela 3
    "bt2020": ((0.708, 0.292), (0.170, 0.797), (0.131, 0.046)),
    # SMPTE EG 432-1 (P3); com branco D65 forma o Display P3
    "p3": ((0.680, 0.320), (0.265, 0.690), (0.150, 0.060)),
    # Gamas de câmera (F3), todas com branco D65. Fontes em docs/LOG.md.
    "arri-awg3": ((0.6840, 0.3130), (0.2210, 0.8480), (0.0861, -0.1020)),
    "arri-awg4": ((0.7347, 0.2653), (0.1424, 0.8576), (0.0991, -0.0308)),
    "sony-sgamut3": ((0.730, 0.280), (0.140, 0.855), (0.100, -0.050)),
    "sony-sgamut3cine": ((0.766, 0.275), (0.225, 0.800), (0.089, -0.087)),
    "panasonic-vgamut": ((0.730, 0.280), (0.165, 0.840), (0.100, -0.030)),
    "red-wg": ((0.780308, 0.304253), (0.121595, 1.493994), (0.095612, -0.084589)),
    "davinci-wg": ((0.8000, 0.3130), (0.1682, 0.9877), (0.0790, -0.1155)),
    # S-Gamut (S-Log2) tem as mesmas primárias do S-Gamut3 (Sony, Technical Summary S-Gamut3).
    "sony-sgamut": ((0.730, 0.280), (0.140, 0.855), (0.100, -0.050)),
    # DJI D-Gamut, white paper X9.
    "dji-dgamut": ((0.71, 0.31), (0.21, 0.88), (0.09, -0.08)),
}
BRANCOS = {"d65": (0.3127, 0.3290)}

# Espaços nomeados. "transfer" diz como o sinal vira luz linear.
ESPACOS = {
    "linear-bt709": {"primaries": "bt709", "white": "d65", "transfer": "linear"},
    "srgb": {"primaries": "bt709", "white": "d65", "transfer": "srgb"},
    "rec709": {"primaries": "bt709", "white": "d65", "transfer": "bt709"},
    "rec709-bt1886": {"primaries": "bt709", "white": "d65", "transfer": "bt1886"},
    "linear-bt2020": {"primaries": "bt2020", "white": "d65", "transfer": "linear"},
    "linear-p3d65": {"primaries": "p3", "white": "d65", "transfer": "linear"},
    "display-p3": {"primaries": "p3", "white": "d65", "transfer": "srgb"},
    # Log de câmera (F3): sinal da câmera, só como entrada. Validados contra OCIO 2.6.
    "arri-logc3-awg3": {"primaries": "arri-awg3", "white": "d65", "transfer": "arri-logc3"},
    "arri-logc4-awg4": {"primaries": "arri-awg4", "white": "d65", "transfer": "arri-logc4"},
    "sony-slog3-sgamut3": {"primaries": "sony-sgamut3", "white": "d65", "transfer": "sony-slog3"},
    "sony-slog3-sgamut3cine": {"primaries": "sony-sgamut3cine", "white": "d65", "transfer": "sony-slog3"},
    "panasonic-vlog-vgamut": {"primaries": "panasonic-vgamut", "white": "d65", "transfer": "panasonic-vlog"},
    "red-log3g10-rwg": {"primaries": "red-wg", "white": "d65", "transfer": "red-log3g10"},
    "davinci-intermediate-dwg": {"primaries": "davinci-wg", "white": "d65", "transfer": "davinci-intermediate"},
    # Validados contra colour-science 0.4.7 (OCIO 2.6 não tem S-Log2 nem D-Log).
    "sony-slog2-sgamut": {"primaries": "sony-sgamut", "white": "d65", "transfer": "sony-slog2"},
    "dji-dlog-dgamut": {"primaries": "dji-dgamut", "white": "d65", "transfer": "dji-dlog"},
}
LOG_CAMERA = tuple(n for n, e in ESPACOS.items() if e["transfer"] in T.LOGS)
TRABALHO_V1 = "linear-bt709"


class EspacoInvalido(ValueError):
    pass


def _xyz(xy):
    x, y = xy
    return (x / y, 1.0, (1 - x - y) / y)


def _inversa(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        raise EspacoInvalido("primárias degeneradas")
    return ((( e * i - f * h) / det, -(b * i - c * h) / det, ( b * f - c * e) / det),
            (-(d * i - f * g) / det, ( a * i - c * g) / det, -(a * f - c * d) / det),
            (( d * h - e * g) / det, -(a * h - b * g) / det, ( a * e - b * d) / det))


def _mul(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def aplicar_matriz(m, v):
    return tuple(m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2] for i in range(3))


def matriz_rgb_para_xyz(primarias, branco="d65"):
    """Matriz normalizada para Y(branco) = 1."""
    if primarias not in PRIMARIAS or branco not in BRANCOS:
        raise EspacoInvalido(f"primárias {primarias!r} ou branco {branco!r} desconhecidos")
    cols = [_xyz(p) for p in PRIMARIAS[primarias]]
    p = tuple(tuple(cols[j][i] for j in range(3)) for i in range(3))
    s = aplicar_matriz(_inversa(p), _xyz(BRANCOS[branco]))
    return tuple(tuple(p[i][j] * s[j] for j in range(3)) for i in range(3))


def espaco(e):
    """Aceita nome de ESPACOS ou dicionário {primaries, white, transfer}; devolve o dicionário."""
    if isinstance(e, str):
        if e not in ESPACOS:
            raise EspacoInvalido(f"espaço {e!r} desconhecido; conhecidos: {', '.join(ESPACOS)}")
        return dict(ESPACOS[e])
    if not isinstance(e, dict) or set(e) != {"primaries", "white", "transfer"}:
        raise EspacoInvalido("espaço deve ter exatamente primaries, white e transfer")
    if e["primaries"] not in PRIMARIAS or e["white"] not in BRANCOS or e["transfer"] not in T.TRANSFERENCIAS:
        raise EspacoInvalido(f"espaço {e!r} fora do suportado")
    return dict(e)


def nome_de(e):
    e = espaco(e)
    for nome, d in ESPACOS.items():
        if d == e:
            return nome
    return None


def matriz_conversao(origem, destino):
    """Matriz RGB linear -> RGB linear entre primárias com o mesmo branco."""
    o, d = espaco(origem), espaco(destino)
    if o["white"] != d["white"]:
        raise EspacoInvalido("brancos diferentes exigem adaptação cromática, que não é suportada")
    if o["primaries"] == d["primaries"]:
        return ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
    return _mul(_inversa(matriz_rgb_para_xyz(d["primaries"], d["white"])),
                matriz_rgb_para_xyz(o["primaries"], o["white"]))


def para_linear(rgb, e):
    dec = T.TRANSFERENCIAS[espaco(e)["transfer"]][1]
    return tuple(dec(c) for c in rgb)


def de_linear(rgb, e):
    cod = T.TRANSFERENCIAS[espaco(e)["transfer"]][0]
    return tuple(cod(c) for c in rgb)


class Conversor:
    """Converte sinal codificado de `origem` em sinal codificado de `destino`."""

    def __init__(self, origem, destino):
        self.origem, self.destino = espaco(origem), espaco(destino)
        self.m = matriz_conversao(self.origem, self.destino)
        self.identidade_m = self.origem["primaries"] == self.destino["primaries"]

    def __call__(self, rgb):
        lin = para_linear(rgb, self.origem)
        if not self.identidade_m:
            lin = aplicar_matriz(self.m, lin)
        return de_linear(lin, self.destino)


def converter(rgb, origem, destino):
    return Conversor(origem, destino)(rgb)
