# SPDX-License-Identifier: Apache-2.0
"""Clonar um look (F2): estimar uma receita v1 a partir de quadros de referência.

Dois modos, com graus de prova diferentes:

- **Pares** (`clonar_pares`): o mesmo quadro antes e depois do grading. Ajuste por
  mínimos quadrados (Levenberg-Marquardt, sem pesos treinados) do erro no sinal
  codificado, validação em amostras disjuntas (outros quadros ou outra metade da
  imagem) e veredito em códigos de 10 bits. Comprovável: há verdade de referência.
- **Só referência** (`clonar_referencia`): quadros do filme a graduar e quadros de um
  filme com o look desejado, sem correspondência. Casa quantis de luminância e a
  saturação relativa. É uma estimativa: diferença de conteúdo entre as cenas entra
  no resultado. Nunca devolve "aceito"; devolve "estimado" ou "parcial".

Todas as cores entram e saem em RGB linear BT.709 D65 (domínio da receita v1). Pixels
recortados (perto de 0 ou de 1 no sinal) ficam fora do ajuste: o recorte não é um
controle da receita.
"""
from math import ceil, log2, sqrt

from . import clonar_curvas as CC
from . import espacos as E
from . import receita as R
from .motor import PESOS_BT709, PIVO_PADRAO, luma

CODIGOS_10_BITS = 876          # 1,0 de sinal = 876 códigos de 10 bits em faixa limitada (64..940)
LIMITE_P95_CODIGOS = 4.0       # Ruído de codec medido: p99 de 1 (DNxHR) a 7 (H.264) códigos (docs/VIDEO.md)
MIN_AMOSTRAS = 500
MIN_FAIXA_STOPS = 1.0          # luminância precisa cobrir ao menos 1 stop para separar ganho e contraste
SINAL_MIN, SINAL_MAX = 0.002, 0.995


class ClonagemInvalida(ValueError):
    pass


def _modelo(x, ev, pot, sat):
    """Mesma ordem da receita v1 (contraste -> exposição -> saturação), só para x >= 0."""
    g = 2.0 ** ev
    t = [PIVO_PADRAO * (c / PIVO_PADRAO) ** pot * g for c in x]
    y = luma(t)
    return tuple(y + sat * (c - y) for c in t)


def _modelo_v2(x, ev, pot, sat, gr, gb):
    """Receita v2 estimada: balanço de branco (ganhos de R e B; G fica em 1, a exposição cuida do
    nível) -> contraste -> exposição -> saturação."""
    return _modelo((x[0] * gr, x[1], x[2] * gb), ev, pot, sat)


def _codificar(rgb, espaco):
    return E.de_linear(tuple(min(max(c, 0.0), 1.0) for c in rgb), espaco)


def _util(sinal_rgb):
    return all(SINAL_MIN < c < SINAL_MAX for c in sinal_rgb)


def documento(ev, pot, sat, id_="look-clonado", nome="Look clonado"):
    doc = {"schema": R.ESQUEMA, "id": id_, "name": nome, "revision": 1,
           "domain": {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)},
           "operations": [{"op": "contrast", "power": pot, "pivot": PIVO_PADRAO},
                          {"op": "exposure", "ev": ev},
                          {"op": "saturation", "amount": sat}]}
    return R.validar(doc)


def _erro_blocos(pares, rec, espaco):
    """Erro da receita validada (R.aplicar, não o modelo do ajuste) nas médias dos blocos."""
    erros = []
    for xs, s, _ in pares:
        soma = [0.0, 0.0, 0.0]
        for x in xs:
            for k, c in enumerate(_codificar(R.aplicar(x, rec), espaco)):
                soma[k] += c
        erros.append(max(abs(a / len(xs) - b) for a, b in zip(soma, s)) * CODIGOS_10_BITS)
    return _resumo(erros)


def _resumo(erros):
    erros = sorted(erros)
    if not erros:
        raise ClonagemInvalida("nenhuma amostra para medir")
    n = len(erros)
    return {"n": n, "medio": sum(erros) / n, "p95": erros[ceil(.95 * n) - 1],
            "p99": erros[ceil(.99 * n) - 1], "maximo": erros[-1]}


def erro_codigos(previsto_lin, alvo_sinal, espaco):
    """Erro por amostra = maior desvio entre canais, em códigos de 10 bits, no sinal codificado."""
    erros = sorted(max(abs(a - b) for a, b in zip(_codificar(p, espaco), s)) * CODIGOS_10_BITS
                   for p, s in zip(previsto_lin, alvo_sinal, strict=True))
    if not erros:
        raise ClonagemInvalida("nenhuma amostra para medir")
    n = len(erros)
    return {"n": n, "medio": sum(erros) / n, "p95": erros[ceil(.95 * n) - 1],
            "p99": erros[ceil(.99 * n) - 1], "maximo": erros[-1]}


def _subamostrar(seq, maximo):
    if len(seq) <= maximo:
        return list(seq)
    passo = len(seq) / maximo
    return [seq[int(i * passo)] for i in range(maximo)]


def documento_v2(ev, pot, sat, gr, gb, id_="look-clonado", nome="Look clonado"):
    doc = {"schema": R.ESQUEMA_V2, "id": id_, "name": nome, "revision": 1,
           "domain": {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)},
           "operations": [{"op": "white_balance", "gains": [gr, 1.0, gb]},
                          {"op": "contrast", "power": pot, "pivot": PIVO_PADRAO},
                          {"op": "exposure", "ev": ev},
                          {"op": "saturation", "amount": sat}]}
    return R.validar(doc)


def _resolver(a, b):
    """Eliminação de Gauss com pivotamento parcial (n×n). Devolve None se singular."""
    n = len(b)
    m = [list(a[i]) + [b[i]] for i in range(n)]
    for c in range(n):
        piv = max(range(c, n), key=lambda i: abs(m[i][c]))
        if abs(m[piv][c]) < 1e-300:
            return None
        m[c], m[piv] = m[piv], m[c]
        for i in range(c + 1, n):
            f = m[i][c] / m[c][c]
            for j in range(c, n + 1):
                m[i][j] -= f * m[c][j]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (m[i][n] - sum(m[i][j] * x[j] for j in range(i + 1, n))) / m[i][i]
    return x


def _lm_n(residuos, inicio, limites, iteracoes=60, h=1e-6):
    """Levenberg-Marquardt em n parâmetros (usado pela receita v2). O de 3 parâmetros (`_lm`)
    fica intocado para não mudar resultados registrados da v1."""
    n = len(inicio)

    def prender(q):
        return [min(hi, max(lo, v)) for v, (lo, hi) in zip(q, limites)]
    p = prender(list(inicio))
    r = residuos(p)
    custo = sum(v * v for v in r)
    lam = 1e-3
    for _ in range(iteracoes):
        jac = []
        for k in range(n):
            q = list(p)
            q[k] += h
            jac.append([(a - b) / h for a, b in zip(residuos(q), r)])
        jtj = [[sum(a * b for a, b in zip(jac[i], jac[j])) for j in range(n)] for i in range(n)]
        jtr = [sum(a * b for a, b in zip(jac[i], r)) for i in range(n)]
        melhorou = False
        for _ in range(10):
            m = [[jtj[i][j] * (1 + lam if i == j else 1) + (1e-12 if i == j else 0) for j in range(n)]
                 for i in range(n)]
            passo = _resolver(m, [-v for v in jtr])
            if passo is None:
                lam *= 10
                continue
            q = prender([a + b for a, b in zip(p, passo)])
            rq = residuos(q)
            cq = sum(v * v for v in rq)
            if cq < custo:
                p, r, lam = q, rq, max(lam / 10, 1e-9)
                melhorou = custo - cq > 1e-12 * max(custo, 1e-30)
                custo = cq
                break
            lam *= 10
        if not melhorou:
            break
    return tuple(p)


def _ajustar_v2(pares, espaco, inicio):
    def residuos(p):
        r = []
        for xs, s in pares:
            soma = [0.0, 0.0, 0.0]
            for x in xs:
                for k, c in enumerate(_codificar(_modelo_v2(x, *p), espaco)):
                    soma[k] += c
            r.extend(a / len(xs) - b for a, b in zip(soma, s))
        return r
    lim = ((-10.0, 10.0), (1e-3, 4.0), (0.0, 4.0), (0.25, 4.0), (0.25, 4.0))
    return _lm_n(residuos, inicio, lim)


def _resolver3(a, b):
    """Resolve o sistema 3x3 a·x = b (Cramer). Devolve None se singular."""
    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    d = det(a)
    if abs(d) < 1e-300:
        return None
    sol = []
    for k in range(3):
        m = [list(lin) for lin in a]
        for i in range(3):
            m[i][k] = b[i]
        sol.append(det(m) / d)
    return sol


def _prever_bloco(xs, espaco, ev, pot, sat):
    """Média, no sinal codificado, da receita aplicada a cada pixel do bloco."""
    soma = [0.0, 0.0, 0.0]
    for x in xs:
        for k, c in enumerate(_codificar(_modelo(x, ev, pot, sat), espaco)):
            soma[k] += c
    return tuple(c / len(xs) for c in soma)


def _lm(residuos, inicio, iteracoes=40, h=1e-6, limites=((-10.0, 10.0), (1e-3, 4.0), (0.0, 4.0))):
    """Levenberg-Marquardt em 3 parâmetros com jacobiana numérica, dentro dos limites da v1."""
    def prender(q):
        return [min(hi, max(lo, v)) for v, (lo, hi) in zip(q, limites)]

    p = prender(list(inicio))
    r = residuos(p)
    custo = sum(v * v for v in r)
    lam = 1e-3
    for _ in range(iteracoes):
        jac = []
        for k in range(3):
            q = list(p)
            q[k] += h
            rk = residuos(q)
            jac.append([(a - b) / h for a, b in zip(rk, r)])
        jtj = [[sum(a * b for a, b in zip(jac[i], jac[j])) for j in range(3)] for i in range(3)]
        jtr = [sum(a * b for a, b in zip(jac[i], r)) for i in range(3)]
        melhorou = False
        for _ in range(10):
            m = [[jtj[i][j] * (1 + lam if i == j else 1) + (1e-12 if i == j else 0) for j in range(3)]
                 for i in range(3)]
            passo = _resolver3(m, [-v for v in jtr])
            if passo is None:
                lam *= 10
                continue
            q = prender([a + b for a, b in zip(p, passo)])
            rq = residuos(q)
            cq = sum(v * v for v in rq)
            if cq < custo:
                p, r, lam = q, rq, max(lam / 10, 1e-9)
                melhorou = custo - cq > 1e-12 * max(custo, 1e-30)
                custo = cq
                break
            lam *= 10
        if not melhorou:
            break
    return tuple(p)


def _ajustar_lm(pares, espaco, inicio, iteracoes=40):
    """Resíduo da média do bloco no sinal codificado."""
    def residuos(p):
        r = []
        for xs, s in pares:
            y = _prever_bloco(xs, espaco, *p)
            r.extend(a - b for a, b in zip(y, s))
        return r
    return _lm(residuos, inicio, iteracoes)


def _inicio_por_luminancia(pares):
    xs, ys = [], []
    for bloco, s_lin in pares:
        yx, yy = sum(luma(x) for x in bloco) / len(bloco), luma(s_lin)
        if yx > 0 and yy > 0:
            xs.append(log2(yx / PIVO_PADRAO))
            ys.append(log2(yy / PIVO_PADRAO))
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((a - mx) ** 2 for a in xs)
    pot = sum((a - mx) * (b - my) for a, b in zip(xs, ys)) / sxx if sxx > 0 else 1.0
    return my - pot * mx, max(pot, 0.05), 1.0


def preparar_pares(antes, depois, espaco):
    """Pares (bloco de origem linear, média do destino em sinal), sem amostras recortadas.

    `antes` e `depois` são listas de quadros de `video.quadros_rgb` (sinal codificado).
    Com "blocos", compara a média de cada bloco: em 4:2:2 e 4:2:0 (e com grão) o valor
    graduado de um pixel depende dos vizinhos, mas a média do bloco é preservada pela
    reamostragem da croma, que é linear no sinal. Sem "blocos", cada pixel é um bloco.
    Devolve uma lista por quadro: [([x_linear], média_sinal, coluna_relativa)].
    """
    if len(antes) != len(depois):
        raise ClonagemInvalida("número de quadros diferente entre antes e depois")
    saida = []
    for a, d in zip(antes, depois):
        if (a["largura"], a["altura"]) != (d["largura"], d["altura"]):
            raise ClonagemInvalida(f"quadro {a['indice']}: tamanhos diferentes antes/depois")
        w = a["largura"]
        ba = a.get("blocos") or [[c] for c in a["rgb"]]
        bd = d.get("blocos") or [[c] for c in d["rgb"]]
        q = []
        for i, (xa, xd) in enumerate(zip(ba, bd)):
            if len(xa) != len(xd):
                raise ClonagemInvalida("blocos de tamanhos diferentes antes/depois")
            if all(_util(c) for c in xa) and all(_util(c) for c in xd):
                media = tuple(sum(c[k] for c in xd) / len(xd) for k in range(3))
                q.append(([E.para_linear(c, espaco) for c in xa], media, (i % w) / w))
        saida.append(q)
    return saida


def clonar_pares(quadros_pares, espaco="rec709-bt1886", limite_p95=LIMITE_P95_CODIGOS, max_ajuste=6000,
                 id_="look-clonado", nome="Look clonado", balanco=False, curvas=False):
    """Estima a receita v1 que leva `antes` a `depois`, com validação disjunta.

    Se a v1 não basta, `balanco` tenta a v2 e `curvas` tenta a v2 e depois a v3.

    `quadros_pares` vem de `preparar_pares`. Com dois quadros ou mais, ajusta nos quadros
    de ordem par e valida nos de ordem ímpar; com um quadro, ajusta na metade esquerda e
    valida na direita.
    """
    if len(quadros_pares) >= 2:
        ajuste = [p for k, q in enumerate(quadros_pares) if k % 2 == 0 for p in q]
        valid = [p for k, q in enumerate(quadros_pares) if k % 2 == 1 for p in q]
        separacao = "quadros alternados"
    elif quadros_pares:
        ajuste = [p for p in quadros_pares[0] if p[2] < 0.5]
        valid = [p for p in quadros_pares[0] if p[2] >= 0.5]
        separacao = "metades esquerda e direita"
    else:
        raise ClonagemInvalida("nenhum quadro")
    base = {"modo": "pares", "separacao": separacao, "espaco_sinal": espaco, "limite_p95_codigos": limite_p95,
            "amostras_ajuste": len(ajuste), "amostras_validacao": len(valid)}
    if min(len(ajuste), len(valid)) < MIN_AMOSTRAS:
        return {**base, "veredito": "recusado", "receita": None,
                "motivo": f"amostras úteis insuficientes (mínimo {MIN_AMOSTRAS} em cada parte; pixels recortados ficam fora)"}
    lums = sorted(log2(luma(x) / PIVO_PADRAO) for xs, _, _ in ajuste for x in xs[:1])
    faixa = lums[int(.95 * (len(lums) - 1))] - lums[int(.05 * (len(lums) - 1))]
    base["faixa_luminancia_stops"] = faixa
    if faixa < MIN_FAIXA_STOPS:
        return {**base, "veredito": "recusado", "receita": None,
                "motivo": f"luminância cobre {faixa:.2f} stop; contraste e exposição não se separam (mínimo {MIN_FAIXA_STOPS})"}
    # `max_ajuste` limita pixels avaliados por iteração (custo do Python puro), não blocos.
    amostra = [(x, s) for x, s, _ in _subamostrar(ajuste, max(MIN_AMOSTRAS, max_ajuste // len(ajuste[0][0])))]
    inicio = _inicio_por_luminancia([(x, E.para_linear(s, espaco)) for x, s in amostra])
    ev, pot, sat = _ajustar_lm(amostra, espaco, inicio)
    try:
        rec = documento(ev, pot, sat, id_, nome)
    except R.ReceitaInvalida as e:
        return {**base, "veredito": "recusado", "receita": None, "parametros": [ev, pot, sat],
                "motivo": f"parâmetros fora do contrato v1: {e}"}
    m_aj = _erro_blocos(ajuste, rec, espaco)
    m_va = _erro_blocos(valid, rec, espaco)
    aceito = m_va["p95"] <= limite_p95
    motivo = (f"p95 da validação {m_va['p95']:.2f} códigos ≤ {limite_p95}" if aceito else
              f"p95 da validação {m_va['p95']:.2f} códigos > {limite_p95}: o look usa controles que a receita v1 "
              "não tem (balanço de branco, curvas, secundárias) ou os quadros não estão alinhados")
    v1 = {**base, "veredito": "aceito" if aceito else "recusado", "receita": rec if aceito else None,
          "candidata": rec, "parametros": {"ev": ev, "contraste": pot, "saturacao": sat},
          "motivo": motivo, "ajuste": m_aj, "validacao": m_va}
    if aceito or not (balanco or curvas):
        return v1
    # Receita v2: balanço de branco antes do contraste. Começa da v1 com ganhos que igualam as
    # médias de R/G e B/G entre origem e destino.
    lin = [(x, E.para_linear(s, espaco)) for x, s in amostra]
    med = lambda k, ys: sum(ys[k] for ys in ys) / len(ys)  # noqa: E731
    xo = [tuple(sum(c[k] for c in xs) / len(xs) for k in range(3)) for xs, _ in lin]
    yo = [s for _, s in lin]
    gr0 = (med(0, yo) / med(1, yo)) / (med(0, xo) / med(1, xo))
    gb0 = (med(2, yo) / med(1, yo)) / (med(2, xo) / med(1, xo))
    p2 = _ajustar_v2(amostra, espaco, (ev, pot, sat, min(4.0, max(0.25, gr0)), min(4.0, max(0.25, gb0))))
    try:
        rec2 = documento_v2(*p2, id_, nome)
    except R.ReceitaInvalida as e:
        v1["v2"] = {"veredito": "recusado", "motivo": f"parâmetros fora do contrato v2: {e}"}
        return _com_curvas(v1, rec, ajuste, valid, espaco, limite_p95, id_, nome) if curvas else v1
    m_aj2, m_va2 = _erro_blocos(ajuste, rec2, espaco), _erro_blocos(valid, rec2, espaco)
    aceito2 = m_va2["p95"] <= limite_p95
    par2 = {"ev": p2[0], "contraste": p2[1], "saturacao": p2[2], "ganho_r": p2[3], "ganho_b": p2[4]}
    if not aceito2:
        v1["v2"] = {"veredito": "recusado", "candidata": rec2, "parametros": par2, "validacao": m_va2,
                    "motivo": f"com balanço de branco, p95 {m_va2['p95']:.2f} > {limite_p95}: curvas ou "
                              "secundárias, ou quadros desalinhados"}
        return _com_curvas(v1, rec2, ajuste, valid, espaco, limite_p95, id_, nome) if curvas else v1
    return {**base, "veredito": "aceito", "receita": rec2, "candidata": rec2, "parametros": par2,
            "motivo": f"receita v2 (balanço de branco): p95 da validação {m_va2['p95']:.2f} códigos ≤ {limite_p95}; "
                      f"a v1 sozinha ficava em {m_va['p95']:.2f}",
            "ajuste": m_aj2, "validacao": m_va2, "v1": {"parametros": v1["parametros"], "validacao": m_va}}


AMOSTRAS_CURVAS = 1500


def _pares_lisos(ajuste, base, espaco):
    """Pares (sinal depois de `base`, sinal alvo) para o ajuste das curvas.

    Usa a média de cada bloco como um pixel. Isso só vale em blocos lisos (aí a curva da média é
    a média da curva), então ficam os de menor variação em cada faixa de luminância. A validação
    continua em todos os blocos, pixel a pixel.
    """
    def sinal(x):
        return _codificar(x, "rec709-bt1886")
    faixas = [[] for _ in range(16)]
    for xs, s, _ in ajuste:
        ys = [sinal(x) for x in (xs if len(xs) <= 4 else xs[::5])]
        variacao = max(max(y[k] for y in ys) - min(y[k] for y in ys) for k in range(3))
        medio = tuple(sum(x[k] for x in xs) / len(xs) for k in range(3))
        faixas[min(15, int(16 * luma(sinal(medio))))].append((variacao, medio, s))
    pares = []
    for f in faixas:
        if len(ajuste[0][0]) > 1:
            f = sorted(f, key=lambda t: t[0])[:max(1, len(f) // 2)]
        pares += [(sinal(R.aplicar(m, base)) if base else sinal(m), sinal(E.para_linear(s, espaco)))
                  for _, m, s in _subamostrar(f, AMOSTRAS_CURVAS // 8)]
    return _subamostrar(pares, AMOSTRAS_CURVAS)


def _com_curvas(anterior, base, ajuste, valid, espaco, limite_p95, id_, nome):
    """Receita v3: curvas por canal e de matiz, sozinhas ou depois de `base` (v1 ou v2 ajustada).

    As duas formas são ajustadas e fica a de menor erro no próprio ajuste; a validação não
    participa da escolha.
    """
    melhor = None
    for b in (None, base):
        canais, matizes, sat = CC.ajustar_pares(_pares_lisos(ajuste, b, espaco), saturar=b is None)
        cand = CC.documento(canais, matizes, b["operations"] if b else (), id_, nome, sat)
        m = _erro_blocos(ajuste, cand, espaco)
        if melhor is None or m["p95"] < melhor[1]["p95"]:
            melhor = cand, m
    rec, m_aj = melhor
    m_va = _erro_blocos(valid, rec, espaco)
    if m_va["p95"] > limite_p95:
        return {**anterior, "v3": {"veredito": "recusado", "candidata": rec, "ajuste": m_aj, "validacao": m_va,
                                   "motivo": f"com curvas, p95 {m_va['p95']:.2f} > {limite_p95}: secundárias, "
                                             "máscaras, ou quadros desalinhados"}}
    antes = (anterior["v2"].get("validacao") or anterior["validacao"])["p95"]
    return {**anterior, "veredito": "aceito", "receita": rec, "candidata": rec, "ajuste": m_aj, "validacao": m_va,
            "motivo": f"receita v3 (curvas): p95 da validação {m_va['p95']:.2f} códigos ≤ {limite_p95}; "
                      f"sem curvas ficava em {antes:.2f}",
            "v1": {"parametros": anterior["parametros"], "validacao": anterior["validacao"]}}


# --- Modo só referência -------------------------------------------------------------

PROBS = tuple(k / 20 for k in range(1, 20))   # quantis 5 %, 10 %, ..., 95 %
LIMITE_DOMINANTE = 0.02    # diferença de mediana de R'−G' ou B'−G' no sinal (≈ 17 códigos de 10 bits)
LIMITE_QUANTIS_CODIGOS = 12.0


def _todas(quadros, espaco, maximo):
    cores = [E.para_linear(tuple(min(max(c, 0.0), 1.0) for c in s), espaco) for q in quadros for s in q["rgb"]]
    return _subamostrar(cores, maximo)


def _sinais(cores, espaco, params=None):
    """Cores (lineares) -> sinal codificado recortado em [0, 1], opcionalmente graduadas."""
    if params is None:
        return [_codificar(c, espaco) for c in cores]
    return [_codificar(_modelo(c, *params), espaco) for c in cores]  # c >= 0: 0 ** pot = 0


def _assinatura(sinais):
    """Quantis de R', G', B' e da croma (max − min) do sinal, em PROBS."""
    canais = [sorted(s[k] for s in sinais) for k in range(3)]
    croma = sorted(max(s) - min(s) for s in sinais)
    return [_quantil(c, q) for c in (*canais, croma) for q in PROBS]


def _dominante(sinais):
    """Medianas de R'−G' e B'−G' nos pixels sem recorte."""
    rg = sorted(s[0] - s[1] for s in sinais if _util(s))
    bg = sorted(s[2] - s[1] for s in sinais if _util(s))
    if len(rg) < MIN_AMOSTRAS:
        raise ClonagemInvalida(f"pixels sem recorte insuficientes ({len(rg)} < {MIN_AMOSTRAS})")
    return _quantil(rg, .5), _quantil(bg, .5)


def _quantil(ordenados, q):
    return ordenados[min(len(ordenados) - 1, max(0, round(q * (len(ordenados) - 1))))]


def clonar_referencia(origem, referencia, espaco="rec709-bt1886", maximo=6000,
                      id_="look-de-referencia", nome="Look de referência"):
    """Estima ev, contraste e saturação que aproximam a distribuição de cor de `origem` à de `referencia`.

    `origem` e `referencia` são quadros de `video.quadros_rgb`, sem correspondência pixel a
    pixel. Ajusta (Levenberg-Marquardt) os quantis de R', G', B' e da croma do sinal da
    origem graduada aos da referência. Com o mesmo conteúdo dos dois lados, o ótimo é a
    receita verdadeira; com conteúdos diferentes, a diferença de conteúdo entra no
    resultado e não há como separá-la. Por isso o veredito nunca é "aceito".
    """
    src = _todas(origem, espaco, maximo)
    ref_sinais = _sinais(_todas(referencia, espaco, maximo), espaco)
    alvo = _assinatura(ref_sinais)
    if len(src) < MIN_AMOSTRAS or len(ref_sinais) < MIN_AMOSTRAS:
        raise ClonagemInvalida(f"amostras insuficientes (mínimo {MIN_AMOSTRAS})")

    def residuos(p):
        return [a - b for a, b in zip(_assinatura(_sinais(src, espaco, p)), alvo)]

    ev, pot, sat = _lm(residuos, (0.0, 1.0, 1.0), h=1e-4)
    rec = documento(ev, pot, sat, id_, nome)
    graduada = _sinais(src, espaco, (ev, pot, sat))
    dif = [abs(v) * CODIGOS_10_BITS for v in residuos((ev, pot, sat))]
    n = len(PROBS)
    dif_tons, dif_croma = max(dif[:3 * n]), max(dif[3 * n:])
    rg_r, bg_r = _dominante(ref_sinais)
    rg_o, bg_o = _dominante(graduada)
    dominante = {"r_menos_g": rg_r - rg_o, "b_menos_g": bg_r - bg_o}
    faltando = []
    if max(abs(v) for v in dominante.values()) > LIMITE_DOMINANTE:
        quente = dominante["r_menos_g"] - dominante["b_menos_g"]
        faltando.append(f"dominante de cor: a referência é mais {'quente' if quente > 0 else 'fria'} "
                        f"(Δ R'−G' {dominante['r_menos_g'] * CODIGOS_10_BITS:+.0f}, Δ B'−G' "
                        f"{dominante['b_menos_g'] * CODIGOS_10_BITS:+.0f} códigos); a receita v1 não tem "
                        "balanço de branco (receita v2, F4)")
    if max(dif_tons, dif_croma) > LIMITE_QUANTIS_CODIGOS:
        faltando.append(f"distribuição: quantis diferem até {max(dif_tons, dif_croma):.0f} códigos depois do ajuste "
                        "(curvas ou conteúdo diferente; curvas na receita v2, F4)")
    return {"modo": "referencia", "espaco_sinal": espaco, "veredito": "parcial" if faltando else "estimado",
            "receita": rec, "parametros": {"ev": ev, "contraste": pot, "saturacao": sat},
            "motivo": ("; ".join(faltando) if faltando else
                       "distribuições casadas; estimativa sem verdade de referência (o conteúdo das cenas influi)"),
            "diferenca_quantis_codigos": {"tons": dif_tons, "croma": dif_croma},
            "dominante": dominante, "amostras_origem": len(src), "amostras_referencia": len(ref_sinais)}
