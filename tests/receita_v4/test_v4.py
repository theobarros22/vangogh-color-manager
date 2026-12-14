# SPDX-License-Identifier: Apache-2.0
"""Receita v4 (F4, terceira parte): secundárias com chave por matiz, saturação e luma."""
import random
import unittest
from pathlib import Path

from vangogh import curvas as C
from vangogh import lut as L
from vangogh import receita as R

RAIZ = Path(__file__).resolve().parents[2]
DOM = {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)}
NEUTRA = {"hue": 0.0, "hue_width": 1.0, "sat_min": 0.0, "luma_min": 0.0, "luma_max": 1.0, "softness": 0.05,
          "hue_shift": 0.0, "sat_gain": 1.0, "luma_offset": 0.0, "gains": [1.0, 1.0, 1.0]}
AZUL = {**NEUTRA, "hue": 0.70, "hue_width": 0.1, "sat_min": 0.2, "softness": 0.04, "sat_gain": 0.5}


def v4(camadas, intensidade=1.0):
    return R.validar({"schema": R.ESQUEMA_V4, "id": "teste-v4", "name": "Teste v4", "revision": 1,
                      "domain": DOM, "operations": [{"op": "secondary", "layers": camadas}], "intensity": intensidade})


def sinal(rgb):
    return [C.codificar(c) for c in rgb]


class Chave(unittest.TestCase):
    def test_chave_por_matiz_isola_a_cor(self):
        azul, vermelho, cinza = (0.05, 0.1, 0.6), (0.6, 0.08, 0.05), (0.3, 0.3, 0.3)
        self.assertEqual(C.chave(sinal(azul), R.validar({**v4([AZUL])})["operations"][0]["layers"][0]), 1.0)
        cam = v4([AZUL])["operations"][0]["layers"][0]
        self.assertEqual(C.chave(sinal(vermelho), cam), 0.0)
        self.assertEqual(C.chave(sinal(cinza), cam), 0.0)
        rec = v4([AZUL])
        self.assertEqual(R.aplicar(vermelho, rec), tuple(C.decodificar(s) for s in sinal(vermelho)))

    def test_cinza_fora_de_chave_de_matiz_mesmo_sem_saturacao_minima(self):
        cam = v4([{**AZUL, "sat_min": 0.0, "hue": 0.0}])["operations"][0]["layers"][0]  # matiz 0 = vermelho
        for g in (0.02, 0.18, 0.9):
            self.assertEqual(C.chave(sinal((g, g, g)), cam), 0.0)

    def test_chave_so_de_luma(self):
        cam = v4([{**NEUTRA, "luma_min": 0.5, "softness": 0.01, "luma_offset": 0.1}])["operations"][0]["layers"][0]
        self.assertEqual(C.chave(sinal((0.02, 0.02, 0.02)), cam), 0.0)
        self.assertEqual(C.chave(sinal((0.6, 0.6, 0.6)), cam), 1.0)

    def test_borda_suave_e_continua(self):
        cam = v4([AZUL])["operations"][0]["layers"][0]
        rnd, ant = random.Random(9), None
        # Variação pequena da cor -> variação pequena da chave (sem degrau).
        for _ in range(2000):
            x = [rnd.uniform(0.0, 1.0) for _ in range(3)]
            d = [c + 1e-6 for c in x]
            self.assertLess(abs(C.chave(x, cam) - C.chave(d, cam)), 1e-3)

    def test_correcao_preserva_luma_sem_soma(self):
        rec = v4([{**AZUL, "hue_shift": 0.05}])
        rnd = random.Random(3)
        for _ in range(300):
            x = tuple(rnd.uniform(0.0, 1.0) for _ in range(3))
            self.assertAlmostEqual(C.ycbcr(sinal(R.aplicar(x, rec)))[0], C.ycbcr(sinal(x))[0], delta=1e-12)

    def test_camadas_em_sequencia(self):
        a = {**NEUTRA, "luma_offset": 0.1}
        b = {**NEUTRA, "luma_min": 0.6, "softness": 0.001, "luma_offset": 0.2}
        x = (0.2, 0.2, 0.2)  # sinal ~0,51: a sobe para ~0,61, então b também age
        y1 = C.ycbcr(sinal(R.aplicar(x, v4([a, b]))))[0]
        self.assertAlmostEqual(y1, C.ycbcr(sinal(x))[0] + 0.3, delta=1e-9)
        self.assertAlmostEqual(C.ycbcr(sinal(R.aplicar(x, v4([b, a]))))[0], C.ycbcr(sinal(x))[0] + 0.1, delta=1e-9)


class Contrato(unittest.TestCase):
    def test_v3_recusa_secundaria(self):
        with self.assertRaises(R.ReceitaInvalida) as e:
            R.validar({"schema": R.ESQUEMA_V3, "id": "x", "name": "X", "revision": 1, "domain": DOM,
                       "operations": [{"op": "secondary", "layers": [NEUTRA]}]})
        self.assertIn("só existe em vangogh.recipe/4", str(e.exception))

    def test_campos_estritos(self):
        for camadas, campo in (([], "layers"), ([NEUTRA] * 9, "layers"),
                               ([{k: v for k, v in NEUTRA.items() if k != "hue"}], "layers[0].hue"),
                               ([{**NEUTRA, "cor": 1}], "layers[0].cor"),
                               ([{**NEUTRA, "softness": 0}], "softness"),
                               ([{**NEUTRA, "hue": 1.0}], "layers[0].hue"),
                               ([{**NEUTRA, "gains": [1, 1]}], "gains"),
                               ([{**NEUTRA, "luma_min": 0.8, "luma_max": 0.2}], "maior que luma_max"),
                               ([NEUTRA, {**NEUTRA, "sat_gain": float("inf")}], "layers[1].sat_gain")):
            with self.subTest(campo=campo), self.assertRaises(R.ReceitaInvalida) as e:
                v4(camadas)
            self.assertIn(campo, str(e.exception))

    def test_neutra_e_hash(self):
        self.assertTrue(R.neutra(v4([NEUTRA])))
        self.assertFalse(R.neutra(v4([AZUL])))
        ex = R.ler((RAIZ / "examples" / "v4-secundaria.json").read_bytes())
        self.assertEqual(R.hash_receita(ex), R.hash_receita(R.ler(R.serializar(ex))))

    def test_migracao_para_v4(self):
        r3 = R.ler((RAIZ / "examples" / "v3-curvas.json").read_bytes())
        r4 = R.migrar_v1(r3, alvo=R.ESQUEMA_V4)
        self.assertEqual(r4["provenance"]["migrated_from"], R.ESQUEMA_V3)
        rnd = random.Random(8)
        for _ in range(200):
            x = tuple(rnd.uniform(-0.1, 1.5) for _ in range(3))
            self.assertEqual(R.aplicar(x, r3), R.aplicar(x, r4))


class Lut(unittest.TestCase):
    def test_lut_mede_a_borda_da_chave(self):
        rec = R.ler((RAIZ / "examples" / "v4-secundaria.json").read_bytes())
        res = {}
        for n in (33, 65):
            _, _, man = L.exportar(rec, n, entrada="rec709-bt1886", saida="rec709-bt1886")
            res[n] = man["transform"]["fidelity"]
        self.assertEqual(man["transform"]["operations"], ["curves", "secondary"])
        # A borda da chave é estreita: a LUT erra mais que nas operações globais, e o manifesto diz quanto.
        self.assertLess(res[65]["p99_abs"], res[33]["p99_abs"])
        self.assertLess(res[65]["p99_abs"] * 876, 4.0)


if __name__ == "__main__":
    unittest.main()
