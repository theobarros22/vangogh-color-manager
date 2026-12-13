# SPDX-License-Identifier: Apache-2.0
"""Receita v2 (F4, primeira parte): balanço de branco e ASC CDL em luz linear, migração da v1."""
import random
import unittest
from pathlib import Path

from vangogh import lut as L
from vangogh import receita as R

RAIZ = Path(__file__).resolve().parents[2]
DOM = {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)}


def v2(ops, intensidade=1.0):
    return R.validar({"schema": R.ESQUEMA_V2, "id": "teste-v2", "name": "Teste v2", "revision": 1,
                      "domain": DOM, "operations": ops, "intensity": intensidade})


WB = {"op": "white_balance", "gains": [1.12, 1.0, 0.86]}
CDL = {"op": "cdl", "slope": [1.05, 0.98, 0.92], "offset": [0.004, -0.002, 0.01], "power": [0.95, 1.0, 1.08]}


class Contrato(unittest.TestCase):
    def test_v1_recusa_operacoes_novas(self):
        with self.assertRaises(R.ReceitaInvalida) as e:
            R.validar({"schema": R.ESQUEMA, "id": "x", "name": "X", "revision": 1, "domain": DOM, "operations": [WB]})
        self.assertIn("só existe em vangogh.recipe/2", str(e.exception))

    def test_vetores_estritos(self):
        for ruim, campo in (({"op": "white_balance", "gains": [1.0, 1.0]}, "gains"),
                            ({"op": "white_balance", "gains": [1.0, 1.0, 5.0]}, "gains[2]"),
                            ({"op": "white_balance", "gains": 1.0}, "gains"),
                            ({**CDL, "power": [1.0, 0.0, 1.0]}, "power[1]"),
                            ({**CDL, "offset": [0.0, float("nan"), 0.0]}, "offset[1]"),
                            ({**CDL, "extra": 1}, "extra")):
            with self.subTest(campo=campo), self.assertRaises(R.ReceitaInvalida) as e:
                v2([ruim])
            self.assertIn(campo, str(e.exception))

    def test_canonico_e_hash_estaveis(self):
        a = v2([CDL, WB])
        b = R.ler(R.serializar(a))
        self.assertEqual(R.hash_receita(a), R.hash_receita(b))
        self.assertNotEqual(R.hash_receita(a), R.hash_receita(v2([WB, CDL])), "a ordem faz parte da receita")

    def test_neutra(self):
        self.assertTrue(R.neutra(v2([{"op": "white_balance", "gains": [1, 1, 1]},
                                     {"op": "cdl", "slope": [1, 1, 1], "offset": [0, 0, 0], "power": [1, 1, 1]}])))
        self.assertFalse(R.neutra(v2([WB])))


class Operacoes(unittest.TestCase):
    def test_balanco_exato(self):
        self.assertEqual(R.aplicar((0.2, 0.3, 0.4), v2([WB])), (0.2 * 1.12, 0.3, 0.4 * 0.86))

    def test_cdl_formula_e_negativos(self):
        r = R.aplicar((0.18, 0.18, 0.18), v2([CDL]))
        for c, s, o, p in zip(r, CDL["slope"], CDL["offset"], CDL["power"]):
            self.assertAlmostEqual(c, (0.18 * s + o) ** p, delta=1e-15)
        neg = R.aplicar((-0.1, 0.0, 0.5), v2([{"op": "cdl", "slope": [1, 1, 1], "offset": [0, 0, 0],
                                                "power": [2, 2, 2]}]))
        self.assertEqual(neg, (-0.1, 0.0, 0.25))  # negativo passa linear, sem número complexo

    def test_intensidade(self):
        x = (0.3, 0.2, 0.1)
        meio = R.aplicar(x, v2([WB], 0.5))
        cheio = R.aplicar(x, v2([WB]))
        for a, b, c in zip(meio, x, cheio):
            self.assertAlmostEqual(a, (b + c) / 2, delta=1e-15)


class Migracao(unittest.TestCase):
    def test_v1_para_v2_mesmos_bits(self):
        for nome in ("wheat", "piloto-alvo", "identity"):
            with self.subTest(receita=nome):
                r1 = R.ler((RAIZ / "examples" / f"{nome}.json").read_bytes())
                r2 = R.migrar_v1(r1)
                self.assertEqual(r2["schema"], R.ESQUEMA_V2)
                self.assertEqual(r2["provenance"]["migrated_from"], R.ESQUEMA)
                self.assertEqual(r2["operations"], r1["operations"])
                rnd = random.Random(1)
                for _ in range(200):
                    x = tuple(rnd.uniform(-0.1, 2.0) for _ in range(3))
                    self.assertEqual(R.aplicar(x, r1), R.aplicar(x, r2))
                self.assertEqual(R.migrar_v1(r2), r2)


class Lut(unittest.TestCase):
    def test_lut_de_receita_v2(self):
        rec = v2([WB, CDL, {"op": "saturation", "amount": 0.9}])
        nome, dados, man = L.exportar(rec, 65, entrada="rec709-bt1886", saida="rec709-bt1886")
        self.assertEqual(man["recipe"]["schema"], R.ESQUEMA_V2)
        self.assertEqual(man["transform"]["operations"], ["white_balance", "cdl", "saturation"])
        g = L.ler_cube(dados)
        f = L.cadeia(rec, "rec709-bt1886", "rec709-bt1886")
        rnd = random.Random(2)
        pior, n = 0.0, 0
        while n < 500:
            x = tuple(rnd.random() for _ in range(3))
            ref = f(x)
            if not (0.02 < min(ref) and max(ref) < 0.95):  # longe do recorte, onde a grade dobra a quina
                continue
            n += 1
            pior = max(pior, max(abs(a - b) for a, b in zip(L.interpolar(x, g), ref)))
        # Em 33³ o pior caso é 8 códigos, em cores escuras saturadas (BT.1886 curva muito perto do
        # preto e o CDL com potência < 1 acentua); 65³ fica abaixo de 2.
        self.assertLess(pior * 876, 2.0, "LUT 65³ a menos de 2 códigos de 10 bits da fórmula")


try:
    import PyOpenColorIO as OCIO
except ImportError:
    OCIO = None


@unittest.skipUnless(OCIO, "pip install opencolorio")
class ParidadeOCIO(unittest.TestCase):
    def test_cdl_sem_recorte_e_saturacao_asc(self):
        """ASC CDL completo = operação cdl seguida de saturation (mesmos pesos Rec.709 da ASC)."""
        t = OCIO.CDLTransform()
        t.setSlope(CDL["slope"])
        t.setOffset(CDL["offset"])
        t.setPower(CDL["power"])
        t.setSat(0.85)
        t.setStyle(OCIO.CDL_NO_CLAMP)
        cfg = OCIO.Config.CreateRaw()
        p = cfg.getProcessor(t).getDefaultCPUProcessor()
        rec = v2([CDL, {"op": "saturation", "amount": 0.85}])
        rnd = random.Random(3)
        pior = 0.0
        for _ in range(2000):
            x = [rnd.uniform(0.0, 1.5) for _ in range(3)]
            pior = max(pior, max(abs(a - b) for a, b in zip(R.aplicar(x, rec), p.applyRGB(list(x)))))
        self.assertLess(pior, 2e-5, "OCIO calcula em float32")


if __name__ == "__main__":
    unittest.main()
