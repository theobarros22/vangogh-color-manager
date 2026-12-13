# SPDX-License-Identifier: Apache-2.0
"""Casamento entre câmeras (docs/CASAR-CAMERAS.md): levar a cor de uma câmera à de uma câmera
de referência (no projeto, a Osmo Pocket 4 em 10 bits).

Por que não a receita v1 nem o modo pares do F2: câmeras diferentes têm sensibilidades
espectrais diferentes, o que aparece como mistura entre canais (a pele puxa para o magenta
numa e para o verde na outra). Exposição, contraste e saturação não expressam isso; uma
matriz 3×3 em luz linear expressa a maior parte (é o que o fabricante usa para ir do sensor
à gama). O F2 continua útil para clonar o look depois que as câmeras estão casadas.

Dois modos, com graus de prova diferentes (como no F2):
- **carta** (`casar_carta`): as duas câmeras filmam a mesma carta de cores em grade (24
  cores, 6×4, como a ColorChecker). Ajuste da matriz por mínimos quadrados, validação
  deixando cada cor de fora, veredito em códigos de 10 bits. Comprovável.
- **plano comum** (`casar_plano`): as duas filmam a mesma cena, sem correspondência de
  pixels. Casa quantis por canal: só ganho por canal (balanço de branco e exposição), nunca
  "aceito". Estimativa.

A saída é uma LUT do sinal da câmera para o mesmo sinal (ou para a saída de tela, com uma
receita de look composta na mesma LUT) com manifesto `vangogh.lut-manifest/1`.
"""
import hashlib
import json
from array import array
from math import ceil, log
import subprocess
import sys

from . import __version__
from . import espacos as E
from . import lut as L
from . import receita as R
from . import video as V

ESQUEMA = "vangogh.camera-match/1"
CODIGOS_10_BITS = 876
LIMITE_P95_CODIGOS = 4.0
COLUNAS, LINHAS = 6, 4
SINAL_MIN, SINAL_MAX = 0.01, 0.98


class CasamentoInvalido(ValueError):
    pass


# --- leitura -------------------------------------------------------------------------

def _quadro_float(arquivo, indice, declarado=None):
    """Um quadro inteiro como R'G'B' codificado de faixa total (float), pelo zscale do render."""
    info = V.sondar(arquivo)
    sig = V.sinal(info, declarado)
    w, h = info["largura"], info["altura"]
    t = V.TRC[sig["espaco"]][0]
    grafo = (f"select='eq(n\\,{int(indice)})',zscale=primariesin=709:primaries=709:transferin={t}:transfer={t}:"
             f"matrixin={V.MATRIZ_ZSCALE[sig['matriz']]}:rangein={sig['faixa']}:range=full,format=gbrpf32le")
    p = subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-nostdin", "-i", str(arquivo), "-map", "0:v:0",
                        "-vf", grafo, "-fps_mode", "passthrough", "-frames:v", "1", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=3600)
    if p.returncode or len(p.stdout) != 12 * w * h:
        raise CasamentoInvalido(f"não consegui ler o quadro {indice} de {arquivo}: "
                                f"{p.stderr.decode('utf8', 'replace')[-200:]}")
    v = array("f")
    v.frombytes(p.stdout)
    if sys.byteorder == "big":
        v.byteswap()
    n = w * h
    return sig, w, h, (v[2 * n:], v[:n], v[n:2 * n])  # R, G, B


def amostrar_carta(arquivo, indice, retangulo, declarado=None, colunas=COLUNAS, linhas=LINHAS, miolo=0.5):
    """Médias do sinal no miolo de cada célula da carta, linha a linha (da esquerda para a direita).

    `retangulo` = (x0, y0, x1, y1) em fração da imagem, bordas externas das células da carta.
    Devolve (sinal, [(R', G', B')], [desvio padrão máximo por célula]).
    """
    x0, y0, x1, y1 = (float(c) for c in retangulo)
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise CasamentoInvalido("retângulo da carta deve ser x0,y0,x1,y1 em [0, 1] com x0 < x1 e y0 < y1")
    sig, w, h, (r, g, b) = _quadro_float(arquivo, indice, declarado)
    cw, ch = (x1 - x0) * w / colunas, (y1 - y0) * h / linhas
    if min(cw, ch) * miolo < 4:
        raise CasamentoInvalido(f"carta pequena demais na imagem ({cw:.0f}×{ch:.0f} px por célula)")
    medias, desvios = [], []
    for lin in range(linhas):
        for col in range(colunas):
            cx, cy = x0 * w + (col + 0.5) * cw, y0 * h + (lin + 0.5) * ch
            xa, xb = int(cx - cw * miolo / 2), int(cx + cw * miolo / 2)
            ya, yb = int(cy - ch * miolo / 2), int(cy + ch * miolo / 2)
            soma, soma2, k = [0.0] * 3, [0.0] * 3, 0
            for yy in range(ya, yb):
                base = yy * w
                for xx in range(xa, xb):
                    i = base + xx
                    for c, plano in enumerate((r, g, b)):
                        soma[c] += plano[i]
                        soma2[c] += plano[i] * plano[i]
                    k += 1
            m = tuple(s / k for s in soma)
            medias.append(m)
            desvios.append(max(max(0.0, s2 / k - mm * mm) ** 0.5 for s2, mm in zip(soma2, m)))
    return sig, medias, desvios


# --- ajuste ---------------------------------------------------------------------------

def _resolver(a, b):
    """Resolve a·x = b (3×3) por Cramer."""
    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    d = det(a)
    if abs(d) < 1e-18:
        raise CasamentoInvalido("cores da carta não bastam para a matriz (sistema singular)")
    out = []
    for k in range(3):
        m = [list(lin) for lin in a]
        for i in range(3):
            m[i][k] = b[i]
        out.append(det(m) / d)
    return out


def ajustar_matriz(origem, alvo):
    """Matriz M (3×3) com M·origem ≈ alvo, em luz linear, por mínimos quadrados ponderados.

    O peso 1/luminância do alvo equilibra cores escuras e claras (erro relativo, como o olho);
    sem ele, as cores claras decidiriam a matriz.
    """
    if len(origem) < 4:
        raise CasamentoInvalido("são precisas ao menos 4 cores úteis")
    ata = [[0.0] * 3 for _ in range(3)]
    atb = [[0.0] * 3 for _ in range(3)]
    for x, y in zip(origem, alvo):
        lum = max(1e-3, 0.2126 * y[0] + 0.7152 * y[1] + 0.0722 * y[2])
        w = 1 / lum ** 2
        for i in range(3):
            for j in range(3):
                ata[i][j] += w * x[i] * x[j]
            for c in range(3):
                atb[c][i] += w * x[i] * y[c]
    return [_resolver(ata, atb[c]) for c in range(3)]


def _aplicar(m, v):
    return tuple(m[i][0] * v[0] + m[i][1] * v[1] + m[i][2] * v[2] for i in range(3))


def _resumo(erros):
    erros = sorted(erros)
    n = len(erros)
    return {"n": n, "medio": round(sum(erros) / n, 3), "p95": round(erros[ceil(.95 * n) - 1], 3),
            "maximo": round(erros[-1], 3)}


def _erro_cod(a_lin, b_lin, espaco):
    ca = E.converter(a_lin, "linear-bt709", espaco)
    cb = E.converter(b_lin, "linear-bt709", espaco)
    return max(abs(x - y) for x, y in zip(ca, cb)) * CODIGOS_10_BITS


def casar_carta(cam, ref, espaco_cam, espaco_ref, limite_p95=LIMITE_P95_CODIGOS):
    """`cam` e `ref`: listas de cores do sinal (mesma ordem de células). Devolve o resultado com a matriz."""
    if len(cam) != len(ref):
        raise CasamentoInvalido("as duas cartas precisam ter o mesmo número de células")
    usar = [i for i in range(len(cam))
            if all(SINAL_MIN < c < SINAL_MAX for c in cam[i]) and all(SINAL_MIN < c < SINAL_MAX for c in ref[i])]
    if len(usar) < 8:
        raise CasamentoInvalido(f"só {len(usar)} células sem recorte; exponha a carta sem estourar nem afundar")
    x = [E.converter(cam[i], espaco_cam, "linear-bt709") for i in usar]
    y = [E.converter(ref[i], espaco_ref, "linear-bt709") for i in usar]
    m = ajustar_matriz(x, y)
    antes = _resumo([_erro_cod(a, b, espaco_ref) for a, b in zip(x, y)])
    ajuste = _resumo([_erro_cod(_aplicar(m, a), b, espaco_ref) for a, b in zip(x, y)])
    loo = []
    for k in range(len(x)):
        mk = ajustar_matriz(x[:k] + x[k + 1:], y[:k] + y[k + 1:])
        loo.append(_erro_cod(_aplicar(mk, x[k]), y[k], espaco_ref))
    validacao = _resumo(loo)
    veredito = "aceito" if validacao["p95"] <= limite_p95 else "parcial"
    return {"modo": "carta", "matriz": m, "celulas_usadas": usar, "erro_antes": antes, "erro_ajuste": ajuste,
            "validacao_deixando_uma_de_fora": validacao, "veredito": veredito, "limite_p95_codigos": limite_p95,
            "nota": None if veredito == "aceito" else
            "a diferença entre as câmeras não é linear nesta carta (ou a carta tem reflexo/sombra): "
            "a matriz reduz o erro, mas não chega ao limite"}


def _quantis(valores, probs):
    v = sorted(valores)
    return [v[min(len(v) - 1, int(p * len(v)))] for p in probs]


def casar_plano(cam_cores, ref_cores, espaco_cam, espaco_ref):
    """Mesma cena, sem correspondência: ganho por canal casando quantis de 20 % a 80 % em luz linear."""
    if min(len(cam_cores), len(ref_cores)) < 500:
        raise CasamentoInvalido("amostras insuficientes (mínimo 500 por câmera)")
    xc = [E.converter(c, espaco_cam, "linear-bt709") for c in cam_cores if all(SINAL_MIN < v < SINAL_MAX for v in c)]
    yr = [E.converter(c, espaco_ref, "linear-bt709") for c in ref_cores if all(SINAL_MIN < v < SINAL_MAX for v in c)]
    probs = [k / 20 for k in range(4, 17)]
    ganhos = []
    for c in range(3):
        qa, qb = _quantis([v[c] for v in xc], probs), _quantis([v[c] for v in yr], probs)
        razoes = sorted(log(b / a) for a, b in zip(qa, qb) if a > 0 and b > 0)
        if not razoes:
            raise CasamentoInvalido("canal sem amostras úteis")
        ganhos.append(2.718281828459045 ** razoes[len(razoes) // 2])
    m = [[ganhos[0], 0.0, 0.0], [0.0, ganhos[1], 0.0], [0.0, 0.0, ganhos[2]]]
    return {"modo": "plano", "matriz": m, "ganhos": ganhos, "veredito": "estimado",
            "nota": "só ganho por canal; diferença de conteúdo entre os quadros entra no resultado"}


# --- exportação -----------------------------------------------------------------------

def hash_casamento(m):
    texto = json.dumps({"schema": ESQUEMA, "matriz": [[round(v, 10) for v in lin] for lin in m]},
                       sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(texto.encode()).hexdigest()


def exportar(m, espaco, n=33, receita=None, saida=None, politica="recortar", superbrancos=False, id_="casamento"):
    """LUT sinal da câmera -> (matriz em luz linear BT.709) -> [receita] -> sinal de `saida`.

    Sem receita, `saida` = `espaco`: a câmera passa a se parecer com a referência no mesmo sinal.
    """
    saida = saida or espaco
    rec = R.validar(receita) if receita is not None else None
    if politica not in L.POLITICAS:
        raise CasamentoInvalido(f"política {politica!r}")
    dominio = L.DOMINIO_ESTENDIDO if superbrancos else L.DOMINIO_PADRAO
    ida, volta = E.Conversor(espaco, "linear-bt709"), E.Conversor("linear-bt709", saida)
    para_saida_lin = E.Conversor("linear-bt709", {**E.espaco(saida), "transfer": "linear"})
    codificar = E.Conversor({**E.espaco(saida), "transfer": "linear"}, saida)

    def f(rgb):
        lin = _aplicar(m, ida(rgb))
        if rec is not None:
            lin = R.aplicar(lin, rec)
        if politica == "suave":
            return codificar(tuple(L.ombro(c) for c in para_saida_lin(lin)))
        return volta(lin)
    passos = [dominio * i / (n - 1) for i in range(n)]
    grade, recortados = [], 0
    for b in passos:
        plano = []
        for g in passos:
            linha = []
            for r in passos:
                v = f((r, g, b))
                if min(v) < 0 or max(v) > dominio:
                    if politica == "recusar":
                        raise CasamentoInvalido(f"saída {v} fora do domínio em {(r, g, b)}")
                    recortados += 1
                    v = tuple(min(dominio, max(0.0, c)) for c in v)
                linha.append(v)
            plano.append(linha)
        grade.append(plano)
    h = hash_casamento(m)
    nome = f"{id_}{'-' + rec['id'] + '-r' + str(rec['revision']) if rec else ''}-{n}-{espaco}" + (
        f"-para-{saida}" if saida != espaco else "") + ("-sb" if superbrancos else "") + ".cube"
    dados = L.serializar_cube(grade, id_[:80], dominio)
    receita_info = ({"id": rec["id"], "revision": rec["revision"], "hash": R.hash_receita(rec), "schema": rec["schema"]}
                    if rec else {"id": id_, "revision": 1, "hash": h, "schema": ESQUEMA})
    manifesto = {
        "schema": L.ESQUEMA_MANIFESTO, "generator": f"vangogh {__version__}", "recipe": receita_info,
        "camera_match": {"schema": ESQUEMA, "hash": h, "matrix_linear_bt709": m,
                         "order": "sinal da câmera -> linear BT.709 -> matriz -> receita -> saída"},
        "domain": {"input": L._dominio(espaco), "output": L._dominio(saida), "working": dict(E.espaco("linear-bt709")),
                   "numeric_range": [0.0, dominio],
                   "stage": "sinal RGB codificado de faixa total; a LUT inclui as conversões de entrada e saída"},
        "transform": {"operations": ["camera-match-3x3"] + ([op["op"] for op in rec["operations"] if op["enabled"]]
                                                            if rec else []),
                      "intensity": rec["intensity"] if rec else 1.0, "interpolation": "tetraedrica",
                      "out_of_domain": politica, "clipped_grid_points": recortados},
        "consumer_requirements": {"chroma": "4:4:4 antes da LUT", "apply_once": True},
        "artifact": {"file": nome, "format": "cube", "size": n, "order": "r-fastest", "decimals": L.CASAS,
                     "bytes": len(dados), "hash": L.sha256(dados)},
    }
    return nome, dados, manifesto
