# SPDX-License-Identifier: Apache-2.0
"""Receita v5 (F4, quarta parte): adaptação cromática de Bradford (temperatura e tint)."""
import json
import random
import unittest
from pathlib import Path

from vangogh import adaptacao as A
from vangogh import espacos as E
from vangogh import lote as LT
from vangogh import lut as L
from vangogh import receita as R

RAIZ = Path(__file__).resolve().parents[2]
DOM = {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)}
# colour-science 0.4.7: XYZ_to_RGB(BT.709) · Bradford(branco -> D65) · RGB_to_XYZ(BT.709)
REF_3200 = [[0.809900713692461, -0.341122589013053, -0.08211870548306134],
            [0.01582900356053074, 1.1159844314666014, -0.03412265447605513],
            [0.03994292980383888, 0.1496275062674408, 2.711958227765001]]
REF_FRIO = [[1.060711431936484, 0.07476646330694978, 0.014703868886895198],
            [-0.003524052919048741, 0.9932611571313255, 0.005640794758401241],
            [-0.006924855400217346, -0.0252815470537986, 0.7277717386025073]]
# colour-science 0.4.7, CCT_to_uv_Krystek1985
KRYSTEK = {2000: (0.30501915220674, 0.35906626568499017), 3200: (0.24395225084017555, 0.3449474842003699),
           10000: (0.19025006572684097, 0.2933710210511574)}


def op(branco, metodo="bradford", **extra):
    return {"op": "chromatic_adaptation", "method": metodo, "source_white": branco, **extra}


def v5(ops, intensidade=1.0):
    return {"schema": R.ESQUEMA_V5, "id": "teste-v5", "name": "Teste v5", "revision": 1,
            "domain": DOM, "operations": ops, "intensity": intensidade}


def rgb_do_branco(xy):
    """RGB linear BT.709 de um branco xy com Y = 1."""
    m = E._inversa(E.matriz_rgb_para_xyz("bt709"))
    return E.aplicar_matriz(m, E._xyz(xy))


class Matriz(unittest.TestCase):
    def test_bate_com_colour_science(self):
        for branco, ref in (((0.423919, 0.406238), REF_3200), ((0.28, 0.29), REF_FRIO)):
            m = A.matriz(branco)
            for i in range(3):
                for j in range(3):
                    self.assertAlmostEqual(m[i][j], ref[i][j], delta=1e-13)

    def test_branco_da_cena_vira_neutro_com_mesma_luminancia(self):
        rnd = random.Random(5)
        for _ in range(50):
            xy = (rnd.uniform(0.27, 0.5), rnd.uniform(0.28, 0.42))
            rec = R.validar(v5([op(list(xy))]))
            for c in R.aplicar(rgb_do_branco(xy), rec):
                self.assertAlmostEqual(c, 1.0, delta=1e-12)

    def test_d65_e_identidade_exata_e_neutra(self):
        rec = R.validar(v5([op([0.3127, 0.329])]))
        self.assertTrue(R.neutra(rec))
        rnd = random.Random(1)
        for _ in range(100):
            x = tuple(rnd.uniform(-0.1, 1.5) for _ in range(3))
            self.assertEqual(R.aplicar(x, rec), x)

    def test_linear_e_intensidade(self):
        rec = R.validar(v5([op([0.42, 0.40])], 0.5))
        a, b = (0.2, 0.3, 0.1), (0.4, 0.6, 0.2)
        ya, yb = R.aplicar(a, rec), R.aplicar(b, rec)
        for i in range(3):
            self.assertAlmostEqual(yb[i], 2 * ya[i], delta=1e-15)


class Temperatura(unittest.TestCase):
    def test_krystek_igual_ao_colour_science(self):
        for t, uv in KRYSTEK.items():
            u, v = A.planck_uv(t)
            self.assertAlmostEqual(u, uv[0], delta=1e-15)
            self.assertAlmostEqual(v, uv[1], delta=1e-15)

    def test_ponto_neutro_e_d65(self):
        self.assertEqual(A.branco_de_temperatura(A.T_NEUTRA, 0), A.D65)
        x, y = A.branco_de_temperatura(6504.0001, 0.0)
        self.assertAlmostEqual(x, 0.3127, delta=1e-7)
        self.assertAlmostEqual(y, 0.3290, delta=1e-7)

    def test_mais_quente_e_tint(self):
        frio, quente = A.branco_de_temperatura(9000), A.branco_de_temperatura(3200)
        self.assertGreater(quente[0], A.D65[0])
        self.assertLess(frio[0], A.D65[0])
        # Tint positivo = magenta: o branco desce (y menor) em relação ao locus.
        self.assertLess(A.branco_de_temperatura(5000, 10)[1], A.branco_de_temperatura(5000, 0)[1])
        # Distância perpendicular em uv = |Duv|.
        u0, v0 = A.xy_para_uv(*A.branco_de_temperatura(5000, 0))
        u1, v1 = A.xy_para_uv(*A.branco_de_temperatura(5000, 10))
        self.assertAlmostEqual(((u1 - u0) ** 2 + (v1 - v0) ** 2) ** 0.5, 0.010, delta=1e-12)

    def test_cena_de_tungstenio_fica_neutra(self):
        # Declarar a cena a 3200 K e aplicar a receita deixa neutro o branco de 3200 K.
        xy = A.branco_de_temperatura(3200)
        rec = R.validar(v5([op(list(xy))]))
        out = R.aplicar(rgb_do_branco(xy), rec)
        self.assertLess(max(out) - min(out), 1e-12)


class Leitor(unittest.TestCase):
    def erros(self, d):
        with self.assertRaises(R.ReceitaInvalida) as c:
            R.validar(d)
        return " ".join(c.exception.erros)

    def test_recusas(self):
        self.assertIn("não suportado", self.erros(v5([op([0.4, 0.4], "cat02")])))
        self.assertIn("fora de", self.erros(v5([op([0.7, 0.4])])))
        self.assertIn("[x, y]", self.erros(v5([op([0.4, 0.4, 0.2])])))
        self.assertIn("ausente", self.erros(v5([{"op": "chromatic_adaptation", "source_white": [0.4, 0.4]}])))
        self.assertIn("desconhecido", self.erros(v5([op([0.4, 0.4], kelvin=3200)])))
        self.assertIn("repetida", self.erros(v5([op([0.4, 0.4]), op([0.3, 0.3])])))
        e = self.erros({**v5([op([0.4, 0.4])]), "schema": R.ESQUEMA_V4})
        self.assertIn("só existe em vangogh.recipe/5", e)

    def test_hash_e_ida_e_volta(self):
        rec = R.ler((RAIZ / "examples" / "v5-adaptacao.json").read_bytes())
        self.assertEqual(R.ler(R.serializar(rec).encode()), rec)
        self.assertEqual(rec["operations"][0]["method"], "bradford")

    def test_migrar_v4_para_v5_sem_mudar_efeito(self):
        r4 = R.ler((RAIZ / "examples" / "v4-secundaria.json").read_bytes())
        r5 = R.migrar_v1(r4, alvo=R.ESQUEMA_V5)
        self.assertEqual(r5["schema"], R.ESQUEMA_V5)
        self.assertEqual(r5["provenance"]["migrated_from"], R.ESQUEMA_V4)
        rnd = random.Random(2)
        for _ in range(200):
            x = tuple(rnd.uniform(0, 1.2) for _ in range(3))
            self.assertEqual(R.aplicar(x, r4), R.aplicar(x, r5))


class Consumidores(unittest.TestCase):
    def test_lut_carrega_a_matriz(self):
        rec = R.ler((RAIZ / "examples" / "v5-adaptacao.json").read_bytes())
        nome, dados, man = L.exportar(rec, 33, entrada="srgb", saida="srgb")
        self.assertEqual(man["recipe"]["schema"], R.ESQUEMA_V5)
        self.assertIn("fidelity", man["transform"])

    def test_lote_nao_usa_tabela_por_canal(self):
        self.assertNotIn("chromatic_adaptation", LT.POR_CANAL)


if __name__ == "__main__":
    unittest.main()
