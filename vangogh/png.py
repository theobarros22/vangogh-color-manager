# SPDX-License-Identifier: Apache-2.0
"""Leitura e gravação de PNG RGB/RGBA de 8 e 16 bits, sem dependências (P5).

Escopo deliberadamente estreito: tipos de cor 2 (RGB) e 6 (RGBA), sem entrelaçamento,
filtros 0 a 4. Cinza, paleta e Adam7 são recusados com motivo. O alfa é preservado
sem alteração.

Cor: o lote trata o sinal como sRGB. Um arquivo que declara outra coisa (iCCP, ou gAMA
diferente de 1/2,2 sem chunk sRGB) é recusado, para não converter em silêncio.
"""
import struct
import zlib

ASSINATURA = b"\x89PNG\r\n\x1a\n"
PIXELS_MAX = 200_000_000  # acima de qualquer quadro de cinema ou foto de médio formato
GAMA_SRGB = 45455  # 1/2,2 em unidades de 1e-5


class PngInvalido(ValueError):
    pass


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def ler(dados):
    """Devolve dict(largura, altura, bits, canais, amostras: bytes cruas de linhas sem filtro, cor)."""
    if dados[:8] != ASSINATURA:
        raise PngInvalido("não é PNG")
    pos, ihdr, idat, cor = 8, None, [], {"srgb": False, "gama": None, "icc": False}
    while pos < len(dados):
        if pos + 8 > len(dados):
            raise PngInvalido("chunk truncado")
        n, tipo = struct.unpack(">I4s", dados[pos:pos + 8])
        corpo = dados[pos + 8:pos + 8 + n]
        if len(corpo) != n or zlib.crc32(tipo + corpo) != struct.unpack(">I", dados[pos + 8 + n:pos + 12 + n])[0]:
            raise PngInvalido(f"chunk {tipo!r} corrompido")
        pos += 12 + n
        if tipo == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", corpo)
        elif tipo == b"IDAT":
            idat.append(corpo)
        elif tipo == b"sRGB":
            cor["srgb"] = True
        elif tipo == b"gAMA":
            cor["gama"] = struct.unpack(">I", corpo)[0]
        elif tipo == b"iCCP":
            cor["icc"] = True
        elif tipo == b"IEND":
            break
    if ihdr is None:
        raise PngInvalido("IHDR ausente")
    w, h, bits, tipo_cor, comp, filtro, entrelace = ihdr
    if tipo_cor not in (2, 6):
        raise PngInvalido(f"tipo de cor {tipo_cor} não suportado (só RGB e RGBA)")
    if bits not in (8, 16):
        raise PngInvalido(f"profundidade {bits} não suportada")
    if comp or filtro or entrelace:
        raise PngInvalido("compressão, filtro ou entrelaçamento não padrão")
    if not 0 < w * h <= PIXELS_MAX:
        raise PngInvalido(f"dimensões {w}x{h} não suportadas (até {PIXELS_MAX // 10**6} megapixels)")
    canais = 3 if tipo_cor == 2 else 4
    bpp = canais * bits // 8
    linha = w * bpp
    try:
        # Para no tamanho que o cabeçalho declara: um arquivo de 1 MB pode se expandir para 1 GB.
        bruto = zlib.decompressobj().decompress(b"".join(idat), h * (linha + 1) + 1)
    except zlib.error as e:
        raise PngInvalido(f"IDAT inválido: {e}") from None
    if len(bruto) != h * (linha + 1):
        raise PngInvalido("tamanho dos dados não confere com o cabeçalho")
    out = bytearray(h * linha)
    ant = bytearray(linha)
    for y in range(h):
        f = bruto[y * (linha + 1)]
        cur = bytearray(bruto[y * (linha + 1) + 1:(y + 1) * (linha + 1)])
        if f == 1:
            for i in range(bpp, linha):
                cur[i] = (cur[i] + cur[i - bpp]) & 255
        elif f == 2:
            for i in range(linha):
                cur[i] = (cur[i] + ant[i]) & 255
        elif f == 3:
            for i in range(linha):
                cur[i] = (cur[i] + ((cur[i - bpp] if i >= bpp else 0) + ant[i]) // 2) & 255
        elif f == 4:
            for i in range(linha):
                a = cur[i - bpp] if i >= bpp else 0
                c = ant[i - bpp] if i >= bpp else 0
                cur[i] = (cur[i] + _paeth(a, ant[i], c)) & 255
        elif f != 0:
            raise PngInvalido(f"filtro de linha {f} inválido")
        out[y * linha:(y + 1) * linha] = cur
        ant = cur
    return {"largura": w, "altura": h, "bits": bits, "canais": canais, "amostras": bytes(out), "cor": cor}


def motivo_de_cor(img):
    """None se o arquivo pode ser tratado como sRGB; senão o motivo da recusa."""
    c = img["cor"]
    if c["icc"] and not c["srgb"]:
        return "perfil ICC embutido; converta para sRGB antes ou aguarde suporte a perfis"
    if c["gama"] is not None and not c["srgb"] and abs(c["gama"] - GAMA_SRGB) > 50:
        return f"gAMA {c['gama'] / 1e5:.5f} declara uma transferência diferente de sRGB"
    return None


def valores(img):
    """Lista de inteiros por amostra (8 ou 16 bits)."""
    a = img["amostras"]
    if img["bits"] == 8:
        return list(a)
    return list(struct.unpack(f">{len(a) // 2}H", a))


def gravar(largura, altura, bits, canais, amostras):
    """`amostras`: sequência de inteiros em ordem de linha. Filtro 0, chunk sRGB declarado."""
    if bits not in (8, 16) or canais not in (3, 4):
        raise PngInvalido("só RGB/RGBA de 8 ou 16 bits")
    n = largura * canais
    if len(amostras) != altura * n:
        raise PngInvalido("número de amostras não confere")
    linhas = []
    for y in range(altura):
        seg = amostras[y * n:(y + 1) * n]
        linhas.append(b"\x00" + (bytes(seg) if bits == 8 else struct.pack(f">{n}H", *seg)))

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    ihdr = struct.pack(">IIBBBBB", largura, altura, bits, 2 if canais == 3 else 6, 0, 0, 0)
    return (ASSINATURA + chunk(b"IHDR", ihdr) + chunk(b"sRGB", b"\x00")
            + chunk(b"IDAT", zlib.compress(b"".join(linhas), 6)) + chunk(b"IEND", b""))
