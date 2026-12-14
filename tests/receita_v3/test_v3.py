# SPDX-License-Identifier: Apache-2.0
"""Receita v3 (F4, segunda parte): curvas de tom, de matiz e luma vs saturação."""
import random
import unittest
from pathlib import Path

from vangogh import curvas as C
from vangogh import lut as L
from vangogh import receita as R

RAIZ = Path(__file__).resolve().parents[2]
DOM = {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)}
S = [[0.0, 0.0], [0.25, 0.2], [0.5, 0.5], [0.75, 0.8], [1.0, 1.0]]


def v3(ops, intensidade=1.0):
    return R.validar({"schema": R.ESQUEMA_V3, "id": "teste-v3", "name": "Teste v3", "revision": 1,
                      "domain": DOM, "operations": ops, "intensity": intensidade})


def luma_sinal(rgb):
    return C.ycbcr([C.codificar(c) for c in rgb])[0]


class Interpolacao(unittest.TestCase):
    def test_passa_pelos_pontos_e_reproduz_reta(self):
        c = C.Curva(S)
        for x, y in S:
            self.assertAlmostEqual(c.interna(x), y, delta=1e-15)
        reta = C.Curva([[0.0, 0.1], [0.4, 0.3], [1.0, 0.6]])
        for i in range(101):
            self.assertAlmostEqual(reta.interna(i / 100), 0.1 + 0.5 * i / 100, delta=1e-12)

    def test_monotonica_sem_ultrapassar(self):
        rnd = random.Random(7)
        for _ in range(300):
            xs = sorted(rnd.sample(range(1, 100), rnd.randint(1, 6)))
            ys = sorted(rnd.random() for _ in xs)
            pts = [[0.0, 0.0]] + [[x / 100, y] for x, y in zip(xs, ys)] + [[1.0, 1.0]]
            ys_all = [p[1] for p in pts]
            if any(b < a for a, b in zip(ys_all, ys_all[1:])):
                continue
            c = C.Curva(pts)
            ant = -1.0
            for i in range(1001):
                v = c.interna(i / 1000)
                self.assertGreaterEqual(v, ant - 1e-12)
                ant = v
        # Pontos não monotônicos: cada trecho fica entre os seus dois pontos (sem ultrapassar).
        c = C.Curva([[0.0, 0.2], [0.3, 0.8], [0.6, 0.1], [1.0, 0.9]])
        for i in range(1001):
            x = i / 1000
            j = 0 if x < 0.3 else 1 if x < 0.6 else 2
            a, b = c.p[j][1], c.p[j + 1][1]
            self.assertTrue(min(a, b) - 1e-12 <= c.interna(x) <= max(a, b) + 1e-12)

    def test_extrapolacao(self):
        c = C.Curva([[0.1, 0.05], [0.9, 0.95]])
        self.assertEqual(c(0.0), 0.05)  # plano dentro de [0, 1]
        self.assertEqual(c(1.0), 0.95)
        self.assertAlmostEqual(c(1.08), 0.95 + 0.08, delta=1e-15)  # superbranco: inclinação 1
        self.assertAlmostEqual(c(-0.02), 0.05 - 0.02, delta=1e-15)

    def test_periodica_sem_emenda_no_vermelho(self):
        h = C.CurvaPeriodica([[0.05, 0.8], [0.3, 0.5], [0.6, 0.2], [0.95, 0.3]])
        self.assertAlmostEqual(h(0.0), h(1.0 - 1e-12), delta=1e-9)
        self.assertAlmostEqual(h(0.999), h(-0.001), delta=1e-12)
        self.assertEqual(C.CurvaPeriodica([[0.4, 1.3]])(0.9), 1.3)


class Matiz(unittest.TestCase):
    def test_ordem_das_cores(self):
        cores = [(1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 1, 1), (0, 0, 1), (1, 0, 1)]
        hs = [C.matiz_de(c) for c in cores]
        self.assertEqual(hs[0], 0.0)
        self.assertEqual(hs, sorted(hs), f"vermelho, amarelo, verde, ciano, azul, magenta: {hs}")

    def test_matiz_e_saturacao_preservam_luma(self):
        rec = v3([{"op": "hue_curves", "hue_vs_hue": [[0.0, 0.1], [0.5, -0.2]],
                   "hue_vs_sat": [[0.1, 1.6], [0.6, 0.4]], "luma_vs_sat": [[0.2, 0.7], [0.8, 1.2]]}])
        rnd = random.Random(4)
        for _ in range(500):
            x = tuple(rnd.uniform(0.0, 1.2) for _ in range(3))
            self.assertAlmostEqual(luma_sinal(R.aplicar(x, rec)), luma_sinal(x), delta=1e-12)

    def test_saturacao_zero_vira_cinza(self):
        rec = v3([{"op": "hue_curves", "hue_vs_sat": [[0.0, 0.0]]}])
        r = [C.codificar(c) for c in R.aplicar((0.6, 0.2, 0.05), rec)]
        self.assertAlmostEqual(max(r) - min(r), 0.0, delta=1e-12)

    def test_luma_por_matiz_nao_mexe_em_cinza(self):
        rec = v3([{"op": "hue_curves", "hue_vs_luma": [[0.0, 0.3]]}])
        for g in (0.0, 0.05, 0.18, 0.9, 1.1):
            for a, b in zip(R.aplicar((g, g, g), rec), (g, g, g)):
                self.assertAlmostEqual(a, b, delta=1e-12)
        vermelho = R.aplicar((0.5, 0.05, 0.05), rec)
        self.assertGreater(luma_sinal(vermelho), luma_sinal((0.5, 0.05, 0.05)) + 0.2)

    def test_giro_de_matiz(self):
        rec = v3([{"op": "hue_curves", "hue_vs_hue": [[0.0, 0.25]]}])
        x = (0.4, 0.1, 0.2)
        h0, h1 = C.matiz_de([C.codificar(c) for c in x]), C.matiz_de([C.codificar(c) for c in R.aplicar(x, rec)])
        self.assertAlmostEqual((h1 - h0) % 1.0, 0.25, delta=1e-12)


class Contrato(unittest.TestCase):
    def test_v2_recusa_curvas(self):
        with self.assertRaises(R.ReceitaInvalida) as e:
            R.validar({"schema": R.ESQUEMA_V2, "id": "x", "name": "X", "revision": 1, "domain": DOM,
                       "operations": [{"op": "curves", "master": S}]})
        self.assertIn("só existe em vangogh.recipe/3", str(e.exception))

    def test_pontos_estritos(self):
        for ruim, campo in (({"op": "curves"}, "ao menos uma curva"),
                            ({"op": "curves", "master": [[0, 0]]}, "master"),
                            ({"op": "curves", "master": [[0, 0], [0, 1]]}, "estritamente crescente"),
                            ({"op": "curves", "master": [[0.5, 0], [0.2, 1]]}, "estritamente crescente"),
                            ({"op": "curves", "master": [[0, 0], [1, 1.5]]}, "master[1][1]"),
                            ({"op": "curves", "master": [[0, 0], [1.2, 1]]}, "master[1][0]"),
                            ({"op": "curves", "luma": S}, "luma"),
                            ({"op": "curves", "red": [[0, 0], [1, float("nan")]]}, "red[1][1]"),
                            ({"op": "curves", "red": [[0, 0, 0], [1, 1]]}, "red[0]"),
                            ({"op": "curves", "red": [[i / 20, i / 20] for i in range(21)]}, "red"),
                            ({"op": "hue_curves", "hue_vs_hue": [[1.0, 0.1]]}, "hue_vs_hue[0][0]"),
                            ({"op": "hue_curves", "hue_vs_sat": [[0.2, -1]]}, "hue_vs_sat[0][1]"),
                            ({"op": "hue_curves", "sat_vs_sat": [[0.2, 1]]}, "sat_vs_sat")):
            with self.subTest(campo=campo), self.assertRaises(R.ReceitaInvalida) as e:
                v3([ruim])
            self.assertIn(campo, str(e.exception))

    def test_hash_e_ida_e_volta(self):
        a = v3([{"op": "curves", "master": S, "blue": [[0, 0.02], [1, 0.97]]},
                {"op": "hue_curves", "hue_vs_sat": [[0.1, 1.2]]}])
        b = R.ler(R.serializar(a))
        self.assertEqual(R.hash_receita(a), R.hash_receita(b))
        self.assertEqual(R.aplicar((0.3, 0.2, 0.1), a), R.aplicar((0.3, 0.2, 0.1), b))

    def test_neutra(self):
        self.assertTrue(R.neutra(v3([{"op": "curves", "master": [[0, 0], [0.5, 0.5], [1, 1]]},
                                     {"op": "hue_curves", "hue_vs_hue": [[0.3, 0]], "hue_vs_sat": [[0.1, 1]],
                                      "hue_vs_luma": [[0.2, 0]], "luma_vs_sat": [[0.5, 1]]}])))
        self.assertFalse(R.neutra(v3([{"op": "curves", "master": S}])))

    def test_curva_identidade_quase_exata(self):
        rec = v3([{"op": "curves", "master": [[0, 0], [1, 1]]}])
        for x in ((0.18, 0.5, 0.9), (-0.01, 0.0, 1.08)):
            for a, b in zip(R.aplicar(x, rec), x):
                self.assertAlmostEqual(a, b, delta=1e-14)


class Migracao(unittest.TestCase):
    def test_v1_e_v2_para_v3_mesmos_bits(self):
        r1 = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
        r2 = R.ler((RAIZ / "examples" / "v2-balanco-cdl.json").read_bytes())
        for r in (r1, r2):
            r3 = R.migrar_v1(r, alvo=R.ESQUEMA_V3)
            self.assertEqual(r3["schema"], R.ESQUEMA_V3)
            self.assertEqual(r3["provenance"]["migrated_from"], r["schema"])
            rnd = random.Random(5)
            for _ in range(200):
                x = tuple(rnd.uniform(-0.1, 2.0) for _ in range(3))
                self.assertEqual(R.aplicar(x, r), R.aplicar(x, r3))
            with self.assertRaises(R.ReceitaInvalida):
                R.migrar_v1(r3, alvo=R.ESQUEMA_V2)


class Lut(unittest.TestCase):
    def test_lut_de_receita_v3(self):
        rec = v3([{"op": "curves", "master": S, "red": [[0, 0], [0.5, 0.53], [1, 1]]},
                  {"op": "hue_curves", "hue_vs_sat": [[0.05, 1.3], [0.5, 0.8]], "hue_vs_hue": [[0.6, 0.03]]}])
        _, dados, man = L.exportar(rec, 65, entrada="rec709-bt1886", saida="rec709-bt1886")
        self.assertEqual(man["recipe"]["schema"], R.ESQUEMA_V3)
        self.assertEqual(man["transform"]["operations"], ["curves", "hue_curves"])
        g = L.ler_cube(dados)
        f = L.cadeia(rec, "rec709-bt1886", "rec709-bt1886")
        rnd = random.Random(6)
        pior, n = 0.0, 0
        while n < 500:
            x = tuple(rnd.random() for _ in range(3))
            ref = f(x)
            if not (0.02 < min(ref) and max(ref) < 0.95):
                continue
            n += 1
            pior = max(pior, max(abs(a - b) for a, b in zip(L.interpolar(x, g), ref)))
        self.assertLess(pior * 876, 2.0, "LUT 65³ a menos de 2 códigos de 10 bits da fórmula")


if __name__ == "__main__":
    unittest.main()
