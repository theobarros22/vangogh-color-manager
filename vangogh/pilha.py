# SPDX-License-Identifier: Apache-2.0
"""Pilha de um item: correção técnica do item -> visual compartilhado -> exceção do item.

Cada camada é uma receita v1 independente. O visual é referenciado pelo hash,
para que trocar a revisão do visual seja detectável. O histórico guarda estados
imutáveis e permite desfazer e refazer sem perder revisões.
"""
from . import receita as R

CAMADAS = ("item", "visual", "excecao")


def estado(item=None, visual=None, excecao=None):
    """Valida e congela as camadas. Camada ausente equivale à identidade."""
    s = {}
    for nome, rec in zip(CAMADAS, (item, visual, excecao)):
        s[nome] = None if rec is None else R.validar(rec)
    s["hashes"] = {k: (None if s[k] is None else R.hash_receita(s[k])) for k in CAMADAS}
    return s


def aplicar(rgb, st):
    """Sempre parte da origem e aplica as camadas na ordem fixa."""
    x = tuple(rgb)
    for nome in CAMADAS:
        if st[nome] is not None:
            x = R.aplicar(x, st[nome])
    return x


class Historico:
    """Lista linear de estados. Uma alteração depois de desfazer descarta o ramo refazível."""

    def __init__(self, inicial):
        self._estados = [inicial]
        self._pos = 0

    @property
    def atual(self):
        return self._estados[self._pos]

    @property
    def revisao(self):
        return self._pos + 1

    def alterar(self, **camadas):
        base = {k: self.atual[k] for k in CAMADAS}
        base.update(camadas)
        novo = estado(**base)
        if novo["hashes"] == self.atual["hashes"]:
            return self.atual  # Sem mudança, sem nova revisão.
        del self._estados[self._pos + 1:]
        self._estados.append(novo)
        self._pos += 1
        return novo

    def desfazer(self):
        if self._pos == 0:
            raise IndexError("nada para desfazer")
        self._pos -= 1
        return self.atual

    def refazer(self):
        if self._pos + 1 >= len(self._estados):
            raise IndexError("nada para refazer")
        self._pos += 1
        return self.atual
