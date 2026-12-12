# SPDX-License-Identifier: Apache-2.0
"""Precisão intermediária: float64, float32, float16 e buffers inteiros."""
import json
import unittest
from pathlib import Path

from vangogh import receita as R
from vangogh.precisao import PRECISOES, aplicar_com_precisao, armazenar, monotonica

RAIZ = Path(__file__).resolve().parents[2]
VET = json.loads((RAIZ / "vetores" / "receita-v1.json").read_text(encoding="utf-8"))
WHEAT = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())


class Armazenamento(unittest.TestCase):
    def test_float64_e_identico_ao_motor(self):
        for x in VET["entradas"]:
            self.assertEqual(aplicar_com_precisao(x, WHEAT, "float64"), R.aplicar(x, WHEAT))

    def test_float32_fica_abaixo_de_um_milionesimo(self):
        for x in VET["entradas"]:
            for a, b in zip(aplicar_com_precisao(x, WHEAT, "float32"), R.aplicar(x, WHEAT)):
                self.assertLess(abs(a - b), 1e-6)

    def test_inteiro_recorta_e_float_preserva_fora_de_0_1(self):
        self.assertEqual(armazenar((1.5, -0.25, 0.5), "int16"), (1.0, 0.0, 32768 / 65535))
        self.assertEqual(armazenar((1.5, -0.25, 0.5), "float32"), (1.5, -0.25, 0.5))
        self.assertEqual(armazenar((70000.0, 0.0, 0.0), "float16")[0], float("inf"))

    def test_buffer_inteiro_perde_altas_luzes_intermediarias(self):
        # Contraste 1,12 antes da exposição leva 0,9 a ~1,09 no meio da cadeia.
        # Um buffer inteiro recorta esse valor em qualquer profundidade; float não.
        x = (0.9, 0.1, 0.2)
        ref = R.aplicar(x, WHEAT)
        for p in ("int8", "int10", "int12", "int16"):
            erro = max(abs(a - b) for a, b in zip(aplicar_com_precisao(x, WHEAT, p), ref))
            self.assertGreater(erro, 0.05, p)
        erro32 = max(abs(a - b) for a, b in zip(aplicar_com_precisao(x, WHEAT, "float32"), ref))
        self.assertLess(erro32, 1e-6)

    def test_rampa_continua_monotonica_em_todas_as_precisoes(self):
        rampa = [(i / 1023,) * 3 for i in range(1024)]
        for p in PRECISOES:
            with self.subTest(precisao=p):
                self.assertTrue(monotonica([aplicar_com_precisao(x, WHEAT, p)[1] for x in rampa]))

    def test_precisao_desconhecida(self):
        with self.assertRaises(ValueError):
            armazenar((0, 0, 0), "int9")
