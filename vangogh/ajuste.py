# SPDX-License-Identifier: Apache-2.0
"""Ajuste determinístico de controles a partir de pares (origem, destino).

Sem pesos treinados. Os cinzas identificam ganho e expoente; as diferenças
para o neutro identificam a saturação por mínimos quadrados. Um setor de matiz
opcional é testado só quando o ajuste global excede o limite.
"""
from math import log2
from statistics import linear_regression

from .motor import PIVO_PADRAO, aplicar_global, luma
from .medicao import LIMITE_PILOTO, medir

NEUTRO = (0., 1., 1.)


def ajustar_global(carta):
    xy = [(log2(r[0]/PIVO_PADRAO), log2(luma(v)/PIVO_PADRAO)) for r, v in carta
          if max(r) == min(r) and r[0] > 0 and luma(v) > 0]
    if len(set(x for x, y in xy)) < 2:
        raise ValueError("Cinzas insuficientes")
    contraste, ev = linear_regression(*zip(*xy))
    num = den = 0.
    for r, v in carta:
        base = aplicar_global(r, (ev, contraste, 1.))
        y = luma(base)
        for a, b in zip(base, v):
            num += (a-y)*(b-y)
            den += (a-y)**2
    if den < 1e-9:
        raise ValueError("Amostra sem diversidade cromática")
    return ev, contraste, num/den


def margem(rgb, i):
    return max(0., rgb[i]-max(rgb[(i+1) % 3], rgb[(i+2) % 3]))


def modificar_setor(rgb, i, k):
    return tuple(c-k*margem(rgb, i) if j == i else c for j, c in enumerate(rgb))


def candidato_setor(carta, i):
    # Para saturação positiva, a ordem dos canais é mantida pelo ajuste global.
    # Estimamos os controles globais nas regiões não atingidas pelo setor candidato.
    rec = ajustar_global([(x, y) for x, y in carta if margem(x, i) == 0])
    antes = [(aplicar_global(x, rec), y) for x, y in carta]
    den = sum(margem(a, i)**2 for a, _ in antes)
    if den < 1e-9:
        raise ValueError("Canal sem amostras")
    k = sum(margem(a, i)*(a[i]-b[i]) for a, b in antes)/den
    k = min(1, max(0, k))
    return rec, i, k


def prever_setor(x, modelo):
    rec, i, k = modelo
    return modificar_setor(aplicar_global(x, rec), i, k)


def selecionar_modelo(carta, limite=LIMITE_PILOTO):
    """Global primeiro; um setor só se o global exceder o limite na carta."""
    simples = ajustar_global(carta), 0, 0

    def custo(modelo):
        return medir([prever_setor(x, modelo) for x, y in carta], [y for x, y in carta])["maximo"]
    if custo(simples) <= limite:
        return simples, simples
    return min([simples]+[candidato_setor(carta, i) for i in range(3)], key=custo), simples


def propor_receita(carta, validacao, limite=LIMITE_PILOTO, id_="proposta", nome="Proposta do ajuste"):
    """Ajusta uma receita v1 global em `carta` e valida em `validacao`, sem sobreposição.

    `carta` e `validacao` são listas de pares (origem, destino) em RGB linear.
    Devolve dict com a receita v1 (ou None), medições de ajuste e validação,
    veredito "aceito" ou "recusado" e o motivo. Nunca devolve uma receita aceita
    cujo pior erro na validação exceda o limite.
    """
    from . import receita as R  # import tardio: receita depende de motor, não de ajuste
    origens_carta = {tuple(x) for x, _ in carta}
    if not validacao or any(tuple(x) in origens_carta for x, _ in validacao):
        raise ValueError("validação vazia ou com amostras da carta de ajuste")
    try:
        ev, pot, sat = ajustar_global(carta)
    except ValueError as e:
        return dict(receita=None, veredito="recusado", motivo=f"ajuste impossível: {e}",
                    ajuste=None, validacao=None)
    doc = {"schema": R.ESQUEMA, "id": id_, "name": nome, "revision": 1,
           "domain": {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)},
           "operations": [{"op": "contrast", "power": pot, "pivot": PIVO_PADRAO},
                          {"op": "exposure", "ev": ev},
                          {"op": "saturation", "amount": sat}]}
    try:
        rec = R.validar(doc)
    except R.ReceitaInvalida as e:
        return dict(receita=None, veredito="recusado", motivo=f"parâmetros fora do contrato v1: {e}",
                    ajuste=None, validacao=None)
    m_ajuste = medir([R.aplicar(x, rec) for x, _ in carta], [y for _, y in carta])
    m_valid = medir([R.aplicar(x, rec) for x, _ in validacao], [y for _, y in validacao])
    aceito = m_valid["maximo"] <= limite
    motivo = "erro de validação dentro do limite" if aceito else (
        f"erro máximo de validação {m_valid['maximo']:.6g} acima do limite {limite}; "
        "a transformação exige controles que a receita v1 não tem")
    return dict(receita=rec if aceito else None, candidata=rec, veredito="aceito" if aceito else "recusado",
                motivo=motivo, limite=limite, ajuste=m_ajuste, validacao=m_valid)
