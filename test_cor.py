# SPDX-License-Identifier: Apache-2.0
"""Controles numéricos independentes de FFmpeg, mídia externa e modelos."""

import math
import unittest
from itertools import product

from piloto import aplicar, ajustar, medir
from setores import base, duplo, ensaio, vermelho


class TestesCor(unittest.TestCase):
    def test_identidade(self):
        for rgb in product((0, 0.18, 0.5, 1), repeat=3):
            for obtido, esperado in zip(aplicar(rgb, (0, 1, 1)), rgb):
                self.assertAlmostEqual(obtido, esperado)

    def test_recupera_controles(self):
        esperado = (-0.45, 1.12, 0.78)
        carta = [(x, base(x)) for x in product((0, 0.18, 0.4, 1), repeat=3)]
        for obtido, referencia in zip(ajustar(carta), esperado):
            self.assertAlmostEqual(obtido, referencia)

    def test_rejeita_carta_de_cinzas(self):
        with self.assertRaises(ValueError):
            ajustar([((v, v, v), (v, v, v)) for v in (0.1, 0.2, 0.6)])

    def test_rejeita_medicoes_incompletas(self):
        origem = [(0, 0, 0)]
        for alvo in [[], [(0, 0)], [(0, math.nan, 1)], [(0, 1, math.inf)]]:
            with self.subTest(alvo=alvo), self.assertRaises(ValueError):
                medir(origem, alvo)

    def test_global_dispensa_setor(self):
        resultado = ensaio(base)
        self.assertTrue(resultado["aceito"])
        self.assertIsNone(resultado["setor"])

    def test_identifica_setor_vermelho(self):
        resultado = ensaio(vermelho)
        self.assertTrue(resultado["aceito"])
        self.assertEqual(resultado["setor"], "R")
        self.assertAlmostEqual(resultado["forca"], 0.35)

    def test_recusa_dois_setores(self):
        self.assertFalse(ensaio(duplo)["aceito"])


if __name__ == "__main__":
    unittest.main()
