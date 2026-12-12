# SPDX-License-Identifier: Apache-2.0
"""Modelos explícitos de precisão: quantização, faixa, YCbCr e ponto flutuante reduzido.

Serve para responder, antes de testar um consumidor, quantos níveis e quanto
erro uma cadeia de formatos deveria produzir. Tudo é determinístico e usa só a
biblioteca padrão. Não substitui medir o consumidor real.

Convenções:
- Sinal normalizado: luma e RGB em [0, 1], croma em [-0,5; 0,5].
- Faixa total: código = round(v * (2^bits - 1)).
- Faixa limitada (vídeo, BT.601/709/2020): luma = round((16 + 219 v) * 2^(bits-8)),
  croma = round((128 + 224 c) * 2^(bits-8)).
- Arredondamento ao par mais próximo (round do Python), recorte aos códigos válidos.
"""
import struct
from math import isfinite

from .motor import contraste, exposicao, misturar, saturacao, PESOS_BT709

# Coeficientes (Kr, Kb) das matrizes Y'CbCr. Kg = 1 - Kr - Kb.
MATRIZES = {
    "bt601": (0.299, 0.114),
    "bt709": (0.2126, 0.0722),
    "bt2020": (0.2627, 0.0593),
}
FAIXAS = ("full", "limited")
PRECISOES = ("float64", "float32", "float16", "int16", "int12", "int10", "int8")


def _faixa(bits, faixa, componente):
    if faixa not in FAIXAS:
        raise ValueError(f"faixa desconhecida {faixa!r}")
    if componente not in ("luma", "chroma", "rgb"):
        raise ValueError(f"componente desconhecido {componente!r}")
    if not isinstance(bits, int) or isinstance(bits, bool) or not 8 <= bits <= 16:
        raise ValueError("bits entre 8 e 16")
    maximo = 2 ** bits - 1
    if faixa == "full":
        # Croma em faixa total: 0,5 vira o código central (2^(b-1)), como em JPEG/JFIF.
        if componente == "chroma":
            return maximo, 2 ** (bits - 1), maximo
        return maximo, 0, maximo
    escala = 2 ** (bits - 8)
    if componente == "chroma":
        return 224 * escala, 128 * escala, maximo
    return 219 * escala, 16 * escala, maximo


def quantizar(v, bits, faixa="full", componente="luma"):
    """Valor normalizado -> código inteiro, com recorte aos limites do formato."""
    if not isfinite(v):
        raise ValueError("valor não finito")
    escala, base, maximo = _faixa(bits, faixa, componente)
    return min(maximo, max(0, round(base + v * escala)))


def dequantizar(codigo, bits, faixa="full", componente="luma"):
    escala, base, _ = _faixa(bits, faixa, componente)
    return (codigo - base) / escala


def rgb_para_ycbcr(rgb, matriz="bt709"):
    """R'G'B' codificado (não linear) -> Y'CbCr normalizado."""
    kr, kb = MATRIZES[matriz]
    r, g, b = rgb
    y = kr * r + (1 - kr - kb) * g + kb * b
    return y, (b - y) / (2 * (1 - kb)), (r - y) / (2 * (1 - kr))


def ycbcr_para_rgb(ycc, matriz="bt709"):
    kr, kb = MATRIZES[matriz]
    y, cb, cr = ycc
    r = y + 2 * (1 - kr) * cr
    b = y + 2 * (1 - kb) * cb
    g = (y - kr * r - kb * b) / (1 - kr - kb)
    return r, g, b


def _arredonda_float(fmt):
    empacota = struct.Struct(fmt)

    def f(x):
        try:
            return empacota.unpack(empacota.pack(x))[0]
        except OverflowError:
            return float("inf") if x > 0 else float("-inf")
    return f


PARA_FLOAT32 = _arredonda_float("<f")
PARA_FLOAT16 = _arredonda_float("<e")


def armazenar(rgb, precisao):
    """Simula guardar um resultado intermediário no formato indicado.

    Inteiros usam faixa total e recortam [0, 1], como um buffer RGBA de N bits.
    Floats só arredondam a mantissa e preservam valores fora de [0, 1].
    """
    if precisao == "float64":
        return tuple(rgb)
    if precisao == "float32":
        return tuple(PARA_FLOAT32(c) for c in rgb)
    if precisao == "float16":
        return tuple(PARA_FLOAT16(c) for c in rgb)
    if precisao.startswith("int") and precisao in PRECISOES:
        bits = int(precisao[3:])
        m = 2 ** bits - 1
        return tuple(min(m, max(0, round(c * m))) / m for c in rgb)
    raise ValueError(f"precisão desconhecida {precisao!r}")


def aplicar_com_precisao(rgb, receita, precisao="float64"):
    """Aplica uma receita v1 guardando entrada, cada etapa e a mistura na precisão dada.

    Com "float64" o resultado é idêntico a vangogh.receita.aplicar.
    """
    origem = armazenar(tuple(float(c) for c in rgb), precisao)
    x = origem
    for op in receita["operations"]:
        if not op["enabled"]:
            continue
        if op["op"] == "contrast":
            x = contraste(x, op["power"], op["pivot"])
        elif op["op"] == "exposure":
            x = exposicao(x, op["ev"])
        elif op["op"] == "saturation":
            x = saturacao(x, op["amount"], PESOS_BT709)
        x = armazenar(x, precisao)
    return armazenar(misturar(origem, x, receita["intensity"]), precisao)


# Métricas sobre sequências de códigos ou valores.

def niveis_distintos(valores):
    return len(set(valores))


def monotonica(valores, crescente=True):
    pares = zip(valores, valores[1:])
    return all(b >= a for a, b in pares) if crescente else all(b <= a for a, b in pares)


def erro_em_codigos(obtido, referencia):
    if len(obtido) != len(referencia) or not obtido:
        raise ValueError("sequências de mesmo tamanho e não vazias")
    d = [abs(a - b) for a, b in zip(obtido, referencia)]
    return dict(pico=max(d), media=sum(d) / len(d), diferentes=sum(1 for x in d if x))


def fracao_recortada(valores, lo=0.0, hi=1.0):
    """Fração de amostras fora de [lo, hi] antes de qualquer limitação."""
    n = 0
    total = 0
    for v in valores:
        total += 1
        if v < lo or v > hi:
            n += 1
    return n / total if total else 0.0


def transportar_luma(codigo_y, bits_entrada, faixa_entrada, bits_meio, faixa_meio, via="ycbcr",
                     arredondamento="proximo"):
    """Passa um código Y neutro por um formato intermediário e volta ao formato de entrada.

    via="ycbcr": o intermediário é Y'CbCr com a faixa indicada.
    via="rgb": o intermediário é R'G'B' neutro (R=G=B), sempre faixa total.
    arredondamento="truncar" (só ycbcr na mesma faixa): reduz a profundidade
    descartando bits (código >> n) e expande por deslocamento (código << n).
    Modela apenas quantização, faixa e profundidade. Não modela subamostragem
    de croma nem dithering.
    """
    if arredondamento not in ("proximo", "truncar"):
        raise ValueError(f"arredondamento desconhecido {arredondamento!r}")
    if arredondamento == "truncar":
        if via != "ycbcr" or faixa_meio != faixa_entrada or bits_meio > bits_entrada:
            raise ValueError("truncar exige ycbcr na mesma faixa e redução de profundidade")
        n = bits_entrada - bits_meio
        return (codigo_y >> n) << n
    y = dequantizar(codigo_y, bits_entrada, faixa_entrada, "luma")
    if via == "ycbcr":
        meio = dequantizar(quantizar(y, bits_meio, faixa_meio, "luma"), bits_meio, faixa_meio, "luma")
    elif via == "rgb":
        meio = dequantizar(quantizar(y, bits_meio, "full", "rgb"), bits_meio, "full", "rgb")
    else:
        raise ValueError(f"via desconhecida {via!r}")
    return quantizar(meio, bits_entrada, faixa_entrada, "luma")


def desvio_inversao_previsto(branco, bits=10):
    """Deslocamento constante, em códigos de luma limitada, de uma LUT inversora
    quando o conversor leva o branco de vídeo a `branco` (< 1) em vez de 1,0.

    Ida: v = a·(Y−base)/escala. LUT: 1 − v. Volta: Y' = base + escala·(1 − v)/a.
    Y' − (2·base + escala − Y) = escala·(1/a − 1).
    """
    escala = 219 * 2 ** (bits - 8)
    return escala * (1 / branco - 1)
