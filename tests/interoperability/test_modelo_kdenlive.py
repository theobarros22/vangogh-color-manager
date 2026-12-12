# SPDX-License-Identifier: Apache-2.0
"""O modelo de quantização explica as medições do MLT em docs/kdenlive/levels.json?

Os testes leem os resultados históricos sem alterá-los. Cada caso compara
níveis distintos, pico e erro médio previstos pelo modelo com os medidos.
"""
import json
import unittest
from pathlib import Path

from vangogh.precisao import desvio_inversao_previsto, erro_em_codigos, niveis_distintos, transportar_luma

RAIZ = Path(__file__).resolve().parents[2]
NIVEIS = RAIZ / "docs" / "kdenlive" / "levels.json"
RAMPA = list(range(64, 941))


@unittest.skipUnless(NIVEIS.exists(), "docs/kdenlive/levels.json ausente (PR 2)")
class ModeloMLT(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.medido = json.loads(NIVEIS.read_text(encoding="utf-8"))

    def conferir(self, arquivo, saida):
        m = self.medido[arquivo]
        e = erro_em_codigos(saida, RAMPA)
        self.assertEqual(niveis_distintos(saida), m["levels"])
        self.assertEqual(e["pico"], m["peak"])
        self.assertAlmostEqual(e["media"], m["mae"], places=4)

    def test_padrao_e_yuv422_equivalem_a_luma_de_8_bits_truncada(self):
        saida = [transportar_luma(y, 10, "limited", 8, "limited", arredondamento="truncar") for y in RAMPA]
        for arq in ("default.mkv", "default_id.mkv", "yuv422.mkv", "yuv422_id.mkv"):
            with self.subTest(arquivo=arq):
                self.conferir(arq, saida)

    def test_rgba_equivale_a_rgb_de_8_bits_arredondado(self):
        saida = [transportar_luma(y, 10, "limited", 8, "full", via="rgb") for y in RAMPA]
        for arq in ("rgba.mkv", "rgba_id.mkv"):
            with self.subTest(arquivo=arq):
                self.conferir(arq, saida)

    def test_rgba64_preserva_a_rampa(self):
        saida = [transportar_luma(y, 10, "limited", 16, "full", via="rgb") for y in RAMPA]
        for arq in ("rgba64.mkv", "rgba64_id.mkv"):
            with self.subTest(arquivo=arq):
                self.conferir(arq, saida)

    def test_inversao_rgba64_e_o_branco_do_conversor(self):
        # Branco de vídeo lido como 0,99615 em ponto flutuante pelo swscale do FFmpeg 6.1.1 e 8.1.1
        # (research/findings/inversao-escala-*.json). Prevê deslocamento constante de 3 códigos.
        previsto = desvio_inversao_previsto(0.9961547255516052)
        self.assertEqual(round(previsto), 3)
        m = self.medido["rgba64_inv.mkv"]
        self.assertEqual((m["peak"], m["mae"], m["levels"]), (3, 3.0, 877))

    def test_arredondamento_ao_mais_proximo_nao_explica_o_padrao(self):
        saida = [transportar_luma(y, 10, "limited", 8, "limited") for y in RAMPA]
        self.assertNotEqual(erro_em_codigos(saida, RAMPA)["pico"], self.medido["default.mkv"]["peak"])
