# SPDX-License-Identifier: Apache-2.0
"""Clonar um look com curvas (Fase C): receita v3 a partir de referência.

- **Só referência** (`de_referencia`): quadros do filme a graduar e quadros (ou stills) de
  outro filme. Casa a curva de luma por quantis, leva a tonalidade de sombras, médios e altas
  medida nas cores quase neutras, e iguala a croma. Tudo encolhido em direção à identidade,
  porque diferença de conteúdo entre as cenas também aparece nas estatísticas. Forma fechada,
  sem iteração e sem pesos treinados. É ponto de partida: o veredito nunca é "aceito".
- **Pares** (`ajustar_pares`): o mesmo material antes e depois. Mínimos quadrados sobre as
  curvas por canal e de matiz, somadas à receita v2 já ajustada. Usado por
  `clonar.clonar_pares(..., curvas=True)`, que faz a validação disjunta e o veredito.

O sinal aqui é sempre R'G'B' de faixa total em BT.1886 (o mesmo das curvas da receita).
"""
from math import cos, exp, hypot, sin, sqrt

from . import curvas as K
from . import motor as M
from . import receita as R

NOS = (0.0, 0.12, 0.3, 0.5, 0.7, 0.88, 1.0)
QUANTIS = tuple(0.02 + 0.03 * i for i in range(33))
# Escolhidos em 48 fotos e conferidos em outras 48 (research/experiments/clonar_curvas.py).
RIGIDEZ = 0.4             # puxa a curva para a identidade
CAUTELA = 20.0            # quanto a falta de quadros aproxima o resultado da identidade
SUAVIDADE = 0.3           # penaliza a segunda diferença entre nós
CROMA_NEUTRA = 0.06       # peso das cores quase neutras ao medir a tonalidade
CENTROS = (0.05, 0.275, 0.5, 0.725, 0.95)
LARGURA_FAIXA = 0.15
PRESENCA_MINIMA = 0.05    # uma faixa tonal com pouca área pesa pouco
EXPOENTE_CROMA = 0.8
LIMITES_CROMA = (0.3, 2.0)
AMOSTRAS_QUADRO = 1500
MIN_AMOSTRAS = 500
QUADROS_BONS = (8, 12)    # origem e referência: abaixo disso o erro sobe (docs/CLONAR.md)


class CurvasInvalidas(ValueError):
    pass


def _reta(xs, ys, x):
    """Interpolação linear com pontas planas."""
    if x <= xs[0]:
        return ys[0]
    for i in range(1, len(xs)):
        if x <= xs[i]:
            u = (x - xs[i - 1]) / (xs[i] - xs[i - 1])
            return ys[i - 1] + u * (ys[i] - ys[i - 1])
    return ys[-1]


def _quantil(ordenados, q):
    p = q * (len(ordenados) - 1)
    i = min(len(ordenados) - 2, int(p))
    return ordenados[i] + (p - i) * (ordenados[i + 1] - ordenados[i])


def _resolver(a, b):
    """Eliminação de Gauss com pivotamento; `a` simétrica definida positiva."""
    n = len(b)
    m = [list(a[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        p = max(range(c, n), key=lambda i: abs(m[i][c]))
        if abs(m[p][c]) < 1e-300:
            return None
        m[c], m[p] = m[p], m[c]
        for i in range(c + 1, n):
            f = m[i][c] / m[c][c]
            if f:
                m[i] = [u - f * v for u, v in zip(m[i], m[c])]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (m[i][n] - sum(m[i][j] * x[j] for j in range(i + 1, n))) / m[i][i]
    return x


def _curva_luma(origem, referencia, cautela):
    """Valores nos NOS da curva que leva os quantis de luma da origem aos da referência."""
    yo, yr = sorted(p[0] for p in origem), sorted(p[0] for p in referencia)
    n = len(NOS)
    a = [[0.0] * n for _ in range(n)]
    b = [0.0] * n
    for q in QUANTIS:
        x, alvo = _quantil(yo, q), _quantil(yr, q)
        base = [_reta(NOS, [float(j == k) for k in range(n)], x) for j in range(n)]
        for i in range(n):
            b[i] += base[i] * (alvo - x) / len(QUANTIS)
            for j in range(n):
                a[i][j] += base[i] * base[j] / len(QUANTIS)
    for i in range(n):
        a[i][i] += RIGIDEZ * cautela
    for i in range(n - 2):
        d = {i: 1.0, i + 1: -2.0, i + 2: 1.0}
        for r, u in d.items():
            for c, v in d.items():
                a[r][c] += SUAVIDADE ** 2 * u * v
    return _crescente([x + d for x, d in zip(NOS, _resolver(a, b))])


def _crescente(ys, passo=0.0):
    saida = []
    for y in ys:
        saida.append(max(y, saida[-1] + passo) if saida else y)
    return saida


def _tonalidade(pontos):
    """Por faixa de luma: presença e médias de Cb e Cr, com peso nas cores quase neutras."""
    s = [[0.0, 0.0, 0.0] for _ in CENTROS]
    for y, cb, cr in pontos:
        neutro = exp(-0.5 * (cb * cb + cr * cr) / CROMA_NEUTRA ** 2)
        for acc, c in zip(s, CENTROS):
            w = neutro * exp(-0.5 * ((y - c) / LARGURA_FAIXA) ** 2)
            acc[0] += w
            acc[1] += w * cb
            acc[2] += w * cr
    return [(w / len(pontos), b / (w + 1e-9), r / (w + 1e-9)) for w, b, r in s]


def _espalhamento(pontos):
    """Raiz da soma das variâncias de Cb e Cr."""
    n = len(pontos)
    mb, mr = sum(p[1] for p in pontos) / n, sum(p[2] for p in pontos) / n
    return sqrt(sum((p[1] - mb) ** 2 + (p[2] - mr) ** 2 for p in pontos) / n)


def _reunir(quadros):
    """Junta os quadros com o mesmo número de amostras de cada um, em Y'CbCr."""
    saida = []
    for q in quadros:
        passo = max(1.0, len(q) / AMOSTRAS_QUADRO)
        saida += [K.ycbcr(q[int(i * passo)]) for i in range(int(len(q) / passo))]
    if len(saida) < MIN_AMOSTRAS:
        raise CurvasInvalidas(f"amostras insuficientes ({len(saida)}; mínimo {MIN_AMOSTRAS})")
    return saida


def _estimar(origem, referencia, cautela):
    luma = _curva_luma(origem, referencia, cautela)
    to = _tonalidade([(_reta(NOS, luma, y), b, r) for y, b, r in origem])
    tr = _tonalidade(referencia)
    desvio = []
    for (po, bo, ro), (pr, br, rr) in zip(to, tr):
        k = min(po, pr) / (min(po, pr) + PRESENCA_MINIMA * cautela)
        desvio.append((k * (br - bo), k * (rr - ro)))
    nos = [K.rgb(y, _reta(CENTROS, [d[0] for d in desvio], y), _reta(CENTROS, [d[1] for d in desvio], y))
           for y in luma]
    canais = [_crescente([min(1.1, max(0.0, n[k])) for n in nos]) for k in range(3)]
    curvas = [K.Curva(zip(NOS, c)) for c in canais]
    depois = [K.ycbcr([c(v) for c, v in zip(curvas, K.rgb(*p))]) for p in origem]
    alvo, atual = _espalhamento(referencia), _espalhamento(depois)
    croma = 1.0 if atual < 1e-4 else min(LIMITES_CROMA[1], max(LIMITES_CROMA[0], alvo / atual)) ** (EXPOENTE_CROMA / sqrt(cautela))
    return canais, croma


def documento(canais, matizes, base=(), id_="look-clonado", nome="Look clonado", saturacao=None):
    """Receita v3: operações de `base`, curvas por canal nos NOS, saturação e curvas de matiz."""
    ops = [{k: v for k, v in o.items() if k != "enabled"} for o in base]
    ops.append({"op": "curves", **{k: [[x, y] for x, y in zip(NOS, c)]
                                   for k, c in zip(("red", "green", "blue"), canais)}})
    if saturacao is not None:
        ops.append({"op": "saturation", "amount": saturacao})
    ops.append({"op": "hue_curves", **matizes})
    return R.validar({"schema": R.ESQUEMA_V3, "id": id_, "name": nome, "revision": 1,
                      "domain": {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)}, "operations": ops})


def _divergencia(origem, a, b):
    """Diferença média entre duas estimativas aplicadas à origem, em códigos de 10 bits."""
    def f(est):
        curvas = [K.Curva(zip(NOS, c)) for c in est[0]]

        def g(p):
            y, cb, cr = K.ycbcr([c(v) for c, v in zip(curvas, K.rgb(*p))])
            return K.rgb(y, cb * est[1], cr * est[1])
        return g
    fa, fb = f(a), f(b)
    pontos = origem[::max(1, len(origem) // 1500)]
    return 876 * sum(max(abs(u - v) for u, v in zip(fa(p), fb(p))) for p in pontos) / len(pontos)


def de_referencia(origem, referencia, id_="look-de-referencia", nome="Look de referência"):
    """`origem` e `referencia`: listas de quadros; cada quadro é uma lista de R'G'B' em [0, 1]."""
    if not origem or not referencia:
        raise CurvasInvalidas("informe ao menos um quadro de origem e um de referência")
    o, r = _reunir(origem), _reunir(referencia)
    # Com poucos quadros o conteúdo pesa mais que o look: quanto menos quadros, mais perto da identidade.
    cautela = 1 + CAUTELA * (1 / len(origem) + 1 / len(referencia)) / 2
    canais, croma = _estimar(o, r, cautela)
    avisos = []
    for nome_lado, n, bom in (("do filme", len(origem), QUADROS_BONS[0]),
                              ("de referência", len(referencia), QUADROS_BONS[1])):
        if n < bom:
            avisos.append(f"{n} quadro{'s' if n > 1 else ''} {nome_lado}; com {bom} ou mais, de cenas "
                          "variadas, o erro cai")
    estab = None
    if len(referencia) >= 4:
        estab = _divergencia(o, _estimar(o, _reunir(referencia[::2]), cautela), _estimar(o, _reunir(referencia[1::2]), cautela))
    return {"modo": "referencia-curvas", "veredito": "estimado",
            "receita": documento(canais, {"hue_vs_sat": [[0.0, croma]]}, id_=id_, nome=nome),
            "parametros": {"croma": croma}, "divergencia_metades_codigos": estab,
            "quadros_origem": len(origem), "quadros_referencia": len(referencia), "avisos": avisos,
            "motivo": "ponto de partida sem verdade de referência: o conteúdo das cenas influi; "
                      "ajuste e aprove em quadros-chave" + ("; " + "; ".join(avisos) if avisos else "")}


# --- Pares: curvas sobre a receita v2 -----------------------------------------------

MATIZES = tuple(i / 6 for i in range(6))
LUMAS = (0.0, 0.25, 0.5, 0.75, 1.0)
PESO_NEUTRO = 2e-3        # segura parâmetros sem amostras sem enviesar os que têm


def _matizes(p):
    n = 3 * len(NOS)
    m = len(MATIZES)
    return {"hue_vs_sat": [[h, v] for h, v in zip(MATIZES, p[n:n + m])],
            "hue_vs_hue": [[h, v] for h, v in zip(MATIZES, p[n + m:n + 2 * m])],
            "luma_vs_sat": [[x, v] for x, v in zip(LUMAS, p[n + 2 * m:n + 2 * m + len(LUMAS)])]}


def _canais(p):
    n = len(NOS)
    return [_crescente(p[k * n:(k + 1) * n]) for k in range(3)]


def _prever(p, amostras, saturar):
    curvas = [K.Curva(zip(NOS, c)) for c in _canais(p)]
    mz = _matizes(p)
    sat, giro, por_luma = (K.CurvaPeriodica(mz["hue_vs_sat"]), K.CurvaPeriodica(mz["hue_vs_hue"]),
                           K.Curva(mz["luma_vs_sat"]))
    saida = []
    for x in amostras:
        v = [c(s) for c, s in zip(curvas, x)]
        if saturar:
            v = [K.codificar(c) for c in M.saturacao([K.decodificar(c) for c in v], p[-1])]
        y, cb, cr = K.ycbcr(v)
        if hypot(cb, cr) > 0.0:
            h = K.matiz(cb, cr)
            g, a = sat(h) * por_luma.interna(y), K.SENTIDO * 6.283185307179586 * giro(h)
            ca, sa = cos(a) * g, sin(a) * g
            cb, cr = cb * ca - cr * sa, cb * sa + cr * ca
        saida += [min(1.0, max(0.0, v)) for v in K.rgb(y, cb, cr)]
    return saida


def ajustar_pares(pares, saturar=True, iteracoes=12):
    """Curvas que levam `pares` [(sinal depois da receita v2, sinal alvo)] ao alvo.

    Com `saturar`, inclui a saturação em luz linear entre as curvas de tom e as de matiz (a do
    controle principal, que a croma no sinal não reproduz). Devolve (canais, matizes, saturação
    ou None) para `documento`. Gauss-Newton amortecido, jacobiana numérica.
    """
    xs = [p[0] for p in pares]
    alvo = [v for p in pares for v in p[1]]
    neutro = list(NOS) * 3 + [1.0] * len(MATIZES) + [0.0] * len(MATIZES) + [1.0] * len(LUMAS)
    if saturar:
        neutro.append(1.0)
    n = len(neutro)
    lim = [(0.0, 1.1)] * (3 * len(NOS)) + [(0.0, 4.0)] * len(MATIZES) + [(-0.4, 0.4)] * len(MATIZES) \
        + [(0.0, 4.0)] * (len(LUMAS) + 1)
    peso = PESO_NEUTRO ** 2 * len(alvo)
    # Regularização: matiz e croma puxam para o neutro; nos nós de tom, penaliza a mudança de
    # inclinação, para um nó sem amostras (o branco, por exemplo) seguir os vizinhos.
    regras = [({k: 1.0}, neutro[k]) for k in range(3 * len(NOS), n)]
    regras += [({k: 0.01}, 0.01 * neutro[k]) for k in range(3 * len(NOS))]
    for c in range(3):
        for i in range(len(NOS) - 2):
            e, d = NOS[i + 1] - NOS[i], NOS[i + 2] - NOS[i + 1]
            k = c * len(NOS) + i
            regras.append(({k: 0.2 / e, k + 1: -0.2 / e - 0.2 / d, k + 2: 0.2 / d}, 0.0))
    reg = [[0.0] * n for _ in range(n)]
    for f, _ in regras:
        for i, u in f.items():
            for j, v in f.items():
                reg[i][j] += peso * u * v

    def faltas(p):
        return [sum(u * p[i] for i, u in f.items()) - v for f, v in regras]

    def medir(p):
        r = [a - b for a, b in zip(_prever(p, xs, saturar), alvo)]
        return r, sum(v * v for v in r) + peso * sum(v * v for v in faltas(p))
    p = list(neutro)
    r, custo = medir(p)
    lam, h = 1e-3, 1e-4
    for _ in range(iteracoes):
        jac = []
        for k in range(n):
            q = list(p)
            passo = h if q[k] + h <= lim[k][1] else -h
            q[k] += passo
            alto = [a - b for a, b in zip(_prever(q, xs, saturar), alvo)]
            jac.append([(a - b) / passo for a, b in zip(alto, r)])
        a = [[0.0] * n for _ in range(n)]
        for i in range(n):
            for j in range(i, n):
                a[i][j] = a[j][i] = sum(u * v for u, v in zip(jac[i], jac[j]))
        a = [[u + v for u, v in zip(la, lr)] for la, lr in zip(a, reg)]
        b = [-sum(u * v for u, v in zip(jac[i], r)) for i in range(n)]
        for (f, _), falta in zip(regras, faltas(p)):
            for i, u in f.items():
                b[i] -= peso * u * falta
        anterior = custo
        for _ in range(8):
            d = _resolver([[a[i][j] * (1 + lam if i == j else 1) for j in range(n)] for i in range(n)], b)
            if d is not None:
                q = [min(hi, max(lo, u + v)) for u, v, (lo, hi) in zip(p, d, lim)]
                rq, cq = medir(q)
                if cq < custo:
                    p, r, custo, lam = q, rq, cq, max(lam / 10, 1e-9)
                    break
            lam *= 10
        if anterior - custo < 1e-4 * anterior:
            break
    return _canais(p), _matizes(p), (p[-1] if saturar else None)
