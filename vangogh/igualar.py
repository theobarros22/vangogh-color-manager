# SPDX-License-Identifier: Apache-2.0
"""Igualar os planos de uma cena: exposição e balanço de um plano levados aos do plano de referência.

O colorista trata um plano (a referência). Para cada outro plano da mesma cena, `estimar` acha
a correção técnica (exposição e dois ganhos de cor) que leva o material original dele ao material
original da referência, e `compor` põe essa correção antes do look aprovado. O look é o mesmo em
todos os planos; só a correção muda.

Em logaritmo da luz linear, exposição e balanço são uma translação da nuvem de cores. O método
procura a translação em que as duas nuvens mais se sobrepõem, com um piso de densidade: cores que
só existem num dos planos (o rosto no close, a janela no geral) contam pouco, em vez de puxar o
resultado como puxam médias e quantis. Um freio quadrático segura a
correção perto da identidade quando o indício é fraco, e por isso ela costuma ficar um pouco aquém. Forma direta, sem aleatoriedade e sem pesos treinados.

`sobreposicao` mede quanto as nuvens coincidem no ponto achado. Baixa quer dizer que os planos
mostram coisas diferentes e que o resultado precisa de revisão (docs/IGUALAR.md, com as medições).
"""
from math import exp, isfinite, log, log2

from . import receita as R
from .motor import luma

# Constantes escolhidas em duas cenas e conferidas em outras três (research/experiments/igualar_planos.py).
PASSO = (0.2, 0.08, 0.08)        # célula: stops de nível, log2(R/G), log2(B/G)
NUCLEO = (0.3, 0.11, 0.11)       # desvio da gaussiana que alisa a densidade
PISO = 0.03                      # densidade mínima: limita o peso do que só existe num plano
ESCALA = (1.0, 0.35, 0.35)       # tamanho típico da diferença entre planos
FREIO = 0.5                      # quanto custa afastar-se da identidade
ALCANCE = (2.0, 0.88, 0.88)      # correção máxima procurada
SOBREPOSICAO_BOA = 1.8           # abaixo disso o plano sai marcado para revisão
PESOS_NIVEL = (0.25, 0.6, 0.15)
SOMBRA, LUZ = 0.004, 0.92        # fora disso o pixel é ruído ou recorte
LUZ_PONTO = 0.98                 # num ponto escolhido à mão, só o recorte impede a conta
MAX_PONTOS = 8
MIN_AMOSTRAS = 500
MAX_AMOSTRAS = 6000
GANHOS_RECEITA = R.OPERACOES_V2["white_balance"]["gains"]
EV_RECEITA = R.OPERACOES["exposure"]["ev"]


class IgualarInvalido(ValueError):
    pass


class Nuvem:
    """Cores de um plano em (nível, log2 R/G, log2 B/G): histograma e log da densidade alisada."""

    def __init__(self, lineares):
        celulas, n = {}, 0
        salto = max(1.0, len(lineares) / MAX_AMOSTRAS)
        for r, g, b in (lineares[int(i * salto)] for i in range(int(len(lineares) / salto))):
            if max(r, g, b) >= LUZ or min(r, g, b) <= SOMBRA * 0.15 or luma((r, g, b)) <= SOMBRA:
                continue
            lr, lg, lb = log2(r), log2(g), log2(b)
            nivel = PESOS_NIVEL[0] * lr + PESOS_NIVEL[1] * lg + PESOS_NIVEL[2] * lb
            c = (round(nivel / PASSO[0]), round((lr - lg) / PASSO[1]), round((lb - lg) / PASSO[2]))
            celulas[c] = celulas.get(c, 0) + 1
            n += 1
        if n < MIN_AMOSTRAS:
            raise IgualarInvalido(f"plano escuro ou estourado demais: {n} amostras úteis (mínimo {MIN_AMOSTRAS})")
        self.celulas = [(*c, k / n) for c, k in celulas.items()]
        self.ganho = self._densidade()
        # Para a varredura: blocos de 2×2×2 células com o peso somado, cerca de 5 vezes menos contas.
        blocos = {}
        for i, j, k, p in self.celulas:
            c = (i // 2 * 2, j // 2 * 2, k // 2 * 2)
            blocos[c] = blocos.get(c, 0.0) + p
        self.blocos = [(*c, p) for c, p in blocos.items()]

    def _densidade(self):
        """{célula: ln(densidade + piso) - ln(piso)}; ausente = 0. Gaussiana separável, um eixo por vez."""
        atual = {(i, j, k): p for i, j, k, p in self.celulas}
        for eixo in range(3):
            s = NUCLEO[eixo] / PASSO[eixo]
            raio = int(3 * s + 0.5)
            pesos = [exp(-0.5 * (d / s) ** 2) for d in range(-raio, raio + 1)]
            total = sum(pesos)
            toques = [(d, w / total) for d, w in zip(range(-raio, raio + 1), pesos)]
            novo = {}
            for c, p in atual.items():
                resto = list(c)
                for d, w in toques:
                    resto[eixo] = c[eixo] + d
                    chave = tuple(resto)
                    novo[chave] = novo.get(chave, 0.0) + p * w
            atual = novo
        volume = PASSO[0] * PASSO[1] * PASSO[2]
        return {c: log(p / volume / PISO + 1.0) for c, p in atual.items() if p / volume > 1e-3 * PISO}


def _sobreposicao(alvo, ref, d, rapida=False):
    """Sobreposição nos dois sentidos quando `alvo` anda `d` células."""
    de_alvo, de_ref = (alvo.blocos, ref.blocos) if rapida else (alvo.celulas, ref.celulas)
    a, b, c = d
    ida, volta = ref.ganho.get, alvo.ganho.get
    return (sum(p * ida((i + a, j + b, k + c), 0.0) for i, j, k, p in de_alvo)
            + sum(p * volta((i - a, j - b, k - c), 0.0) for i, j, k, p in de_ref))


def _custo(d):
    return FREIO * sum((n * p / e) ** 2 for n, p, e in zip(d, PASSO, ESCALA))


def estimar(alvo, referencia):
    """Correção que leva `alvo` a `referencia` (duas `Nuvem`)."""
    lim = [int(a / p) for a, p in zip(ALCANCE, PASSO)]
    memo = {}

    def nota(d):
        if d not in memo:
            memo[d] = (_sobreposicao(alvo, referencia, d) - _custo(d)
                       if all(abs(v) <= m for v, m in zip(d, lim)) else float("-inf"))
        return memo[d]
    # Varredura em malha grossa e subida até o máximo local, dos 4 melhores.
    grossa = [(i, j, k) for i in range(-lim[0], lim[0] + 1, 2) for j in range(-lim[1] + 1, lim[1] + 1, 2)
              for k in range(-lim[2] + 1, lim[2] + 1, 2)]
    partidas = sorted(grossa, key=lambda d: _sobreposicao(alvo, referencia, d, True) - _custo(d),
                      reverse=True)[:4] + [(0, 0, 0)]
    vizinhos = [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1) if abs(i) + abs(j) + abs(k) in (1, 2)]
    melhor = (0, 0, 0)
    for d in partidas:
        while True:
            prox = max((tuple(u + v for u, v in zip(d, viz)) for viz in vizinhos), key=nota)
            if nota(prox) <= nota(d):
                break
            d = prox
        if nota(d) > nota(melhor):
            melhor = d
    # Fração de célula por parábola em cada eixo.
    desloc = [n * p for n, p in zip(melhor, PASSO)]
    for e in range(3):
        antes, depois = list(melhor), list(melhor)
        antes[e] -= 1
        depois[e] += 1
        a, m, b = nota(tuple(antes)), nota(melhor), nota(tuple(depois))
        curva = a - 2 * m + b
        if isfinite(a) and isfinite(b) and curva < 0:
            desloc[e] += min(0.5, max(-0.5, 0.5 * (a - b) / curva)) * PASSO[e]
    nivel, rg, bg = desloc
    ev = nivel - PESOS_NIVEL[0] * rg - PESOS_NIVEL[2] * bg  # stops do canal verde
    sob = _sobreposicao(alvo, referencia, melhor)
    return {"ev": round(ev, 4), "ganhos": [round(2.0 ** rg, 4), 1.0, round(2.0 ** bg, 4)],
            "sobreposicao": round(sob, 3), "confianca": "boa" if sob >= SOBREPOSICAO_BOA else "baixa"}


def de_pontos(pares):
    """Correção que iguala as superfícies apontadas: [(cor na referência, cor no plano)], luz linear.

    Com um par, a superfície fica exatamente igual. Com vários, vale a média em stops.
    """
    if not 1 <= len(pares) <= MAX_PONTOS:
        raise IgualarInvalido(f"aponte de 1 a {MAX_PONTOS} superfícies")
    soma = [0.0, 0.0, 0.0]
    for par in pares:
        for cor in par:
            if min(cor) < SOMBRA * 0.15 or luma(cor) < SOMBRA:
                raise IgualarInvalido("superfície escura demais para medir a cor; escolha outra")
            if max(cor) >= LUZ_PONTO:
                raise IgualarInvalido("superfície estourada: a cor original se perdeu; escolha outra")
        for k in range(3):
            soma[k] += log2(par[0][k] / par[1][k]) / len(pares)
    return {"ev": round(soma[1], 4),
            "ganhos": [round(2.0 ** (soma[0] - soma[1]), 4), 1.0, round(2.0 ** (soma[2] - soma[1]), 4)]}


def compor(correcao, look):
    """Receita = correção do plano seguida do look, nos controles e na ordem do painel.

    A exposição atravessa o contraste (potência) sem erro: k antes dele vale k^potência depois.
    O balanço entra em `white_balance`. Se o look começa por adaptação cromática, o balanço passa
    para depois dela com os ganhos que preservam os neutros; nas cores saturadas é aproximado.
    """
    look = R.validar(look)
    if look["intensity"] != 1.0:
        raise IgualarInvalido("o look está com intensidade abaixo de 100 %, que mistura o material sem correção; "
                              "leve a intensidade a 100 % antes de igualar")
    ops = [dict(o) for o in look["operations"] if o["enabled"]]
    ganhos, ev = list(correcao["ganhos"]), correcao["ev"]
    pos = 0
    if ops and ops[0]["op"] == "chromatic_adaptation":
        so_adaptacao = {**look, "operations": ops[:1]}
        ganhos = [d / a for d, a in zip(R.aplicar(ganhos, so_adaptacao), R.aplicar((1.0, 1.0, 1.0), so_adaptacao))]
        pos = 1
    # Onde está a exposição e que potência existe antes dela.
    potencia, onde = 1.0, None
    for i, o in enumerate(ops):
        if o["op"] == "exposure":
            onde = i
            break
        if o["op"] == "contrast":
            potencia *= o["power"]
        elif o["op"] not in ("chromatic_adaptation", "white_balance"):
            break
    if onde is not None:
        ops[onde]["ev"] = _dentro(ops[onde]["ev"] + potencia * ev, EV_RECEITA, "exposição")
    elif ev:
        ganhos = [g * 2.0 ** ev for g in ganhos]
    if any(g != 1.0 for g in ganhos):
        tem = [i for i, o in enumerate(ops) if o["op"] == "white_balance"]
        if tem and tem[0] != pos:
            raise IgualarInvalido("o look tem balanço de branco depois de outras operações; a correção não cabe antes dele")
        if tem:
            ganhos = [g * h for g, h in zip(ganhos, ops[pos]["gains"])]
            ops.pop(pos)
        ops.insert(pos, {"op": "white_balance", "gains": [_dentro(g, GANHOS_RECEITA, "balanço") for g in ganhos]})
    esquema = R.ESQUEMA_V2 if look["schema"] == R.ESQUEMA else look["schema"]
    return R.validar({**look, "schema": esquema, "operations": ops})


def _dentro(v, faixa, nome):
    if not faixa[0] <= v <= faixa[1]:
        raise IgualarInvalido(f"{nome} resultante {v:.2f} fora do que a receita aceita ({faixa[0]:g} a {faixa[1]:g})")
    return round(v, 6)


def quadros_do_plano(primeiro, ultimo):
    """Três quadros longe das bordas, onde pode haver transição."""
    return sorted({primeiro + int((ultimo - primeiro) * f) for f in (0.2, 0.5, 0.8)})


def nuvem_do_plano(arquivo, primeiro, ultimo, declarado=None):
    """`Nuvem` de um plano de vídeo, lida em quadros reduzidos."""
    from . import video as V
    _, quadros = V.amostras_reduzidas(arquivo, quadros_do_plano(primeiro, ultimo), declarado=declarado)
    # amostras_reduzidas entrega BT.1886 (potência 2,4), qualquer que seja o sinal do arquivo.
    return Nuvem([tuple(c ** 2.4 for c in p) for q in quadros for p in V.sem_tarjas(q)])
