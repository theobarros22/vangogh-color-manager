# SPDX-License-Identifier: Apache-2.0
"""Quantização por faixa, matrizes Y'CbCr e transferência sRGB."""
import random
import unittest

from vangogh.precisao import MATRIZES, dequantizar, quantizar, rgb_para_ycbcr, ycbcr_para_rgb
from vangogh.transferencia import srgb_codificar, srgb_decodificar


class Faixas(unittest.TestCase):
    def test_pontos_de_referencia_bt709(self):
        self.assertEqual((quantizar(0, 8, "limited"), quantizar(1, 8, "limited")), (16, 235))
        self.assertEqual((quantizar(-0.5, 8, "limited", "chroma"), quantizar(0.5, 8, "limited", "chroma")), (16, 240))
        self.assertEqual((quantizar(0, 10, "limited"), quantizar(1, 10, "limited")), (64, 940))
        self.assertEqual((quantizar(0, 16, "limited"), quantizar(1, 16, "limited")), (4096, 60160))
        self.assertEqual((quantizar(0, 8, "full"), quantizar(1, 8, "full")), (0, 255))
        self.assertEqual(quantizar(0, 10, "full", "chroma"), 512)

    def test_recorte_aos_codigos_validos(self):
        self.assertEqual(quantizar(2.0, 10, "limited"), 1023)
        self.assertEqual(quantizar(-1.0, 10, "limited"), 0)

    def test_ida_e_volta_exata_em_todos_os_codigos(self):
        for bits in (8, 10, 12):
            for faixa in ("full", "limited"):
                for comp in ("luma", "chroma"):
                    for c in range(2 ** bits):
                        self.assertEqual(quantizar(dequantizar(c, bits, faixa, comp), bits, faixa, comp), c)

    def test_parametros_invalidos(self):
        for args in [(0.5, 7), (0.5, 17), (0.5, 10, "tv"), (0.5, 10, "full", "alfa"), (float("nan"), 10)]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                quantizar(*args)


class YCbCr(unittest.TestCase):
    def test_branco_preto_e_primarias(self):
        for nome, (kr, kb) in MATRIZES.items():
            with self.subTest(matriz=nome):
                y, cb, cr = rgb_para_ycbcr((1, 1, 1), nome)
                self.assertAlmostEqual(y, 1, delta=1e-15)
                self.assertAlmostEqual(cb, 0, delta=1e-15)
                self.assertAlmostEqual(cr, 0, delta=1e-15)
                y, cb, cr = rgb_para_ycbcr((1, 0, 0), nome)
                self.assertAlmostEqual(y, kr, delta=1e-15)
                self.assertAlmostEqual(cr, 0.5, delta=1e-15)
                self.assertAlmostEqual(rgb_para_ycbcr((0, 0, 1), nome)[1], 0.5, delta=1e-15)

    def test_ida_e_volta_em_ponto_flutuante(self):
        rnd = random.Random(709)
        for nome in MATRIZES:
            for _ in range(2000):
                rgb = tuple(rnd.uniform(-0.1, 1.1) for _ in range(3))
                for a, b in zip(ycbcr_para_rgb(rgb_para_ycbcr(rgb, nome), nome), rgb):
                    self.assertAlmostEqual(a, b, delta=1e-14)

    def test_matriz_errada_muda_a_cor(self):
        # Decodificar BT.709 como BT.601 desloca o vermelho de forma mensurável.
        rgb = ycbcr_para_rgb(rgb_para_ycbcr((1, 0, 0), "bt709"), "bt601")
        self.assertGreater(max(abs(a - b) for a, b in zip(rgb, (1, 0, 0))), 0.05)


class SRGB(unittest.TestCase):
    def test_valores_conhecidos(self):
        self.assertAlmostEqual(srgb_codificar(0.0031308), 0.04045, delta=1e-6)
        self.assertAlmostEqual(srgb_codificar(1.0), 1.0, delta=1e-15)
        self.assertEqual(srgb_codificar(0.0), 0.0)
        self.assertAlmostEqual(srgb_codificar(0.18), 0.46135612950044164, delta=1e-12)
        self.assertEqual(srgb_codificar(-0.5), -srgb_codificar(0.5))

    def test_ida_e_volta(self):
        for i in range(-100, 1201):
            v = i / 1000
            self.assertAlmostEqual(srgb_decodificar(srgb_codificar(v)), v, delta=1e-14)

    def test_monotonica(self):
        vals = [srgb_codificar(i / 10000) for i in range(10001)]
        self.assertTrue(all(b > a for a, b in zip(vals, vals[1:])))
