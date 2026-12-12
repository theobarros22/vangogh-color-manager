# SPDX-License-Identifier: Apache-2.0
"""Propriedades do motor: ordem, intensidade, extensão negativa e paridade com OCIO."""
import json
import unittest
from itertools import product
from pathlib import Path

from vangogh import motor as M
from vangogh import receita as R

RAIZ = Path(__file__).resolve().parent


def com_ops(ops, intensidade=1.0):
    return R.validar({"schema": R.ESQUEMA, "id": "teste", "name": "Teste", "revision": 1,
                      "domain": {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)},
                      "operations": ops, "intensity": intensidade})


EXP = {"op": "exposure", "ev": 1.0}
CON = {"op": "contrast", "power": 1.5, "pivot": 0.18}
SAT = {"op": "saturation", "amount": 0.5}
CORES = [x for x in product((0.0, 0.03, 0.18, 0.6, 1.0), repeat=3)]


class Ordem(unittest.TestCase):
    def test_exposicao_e_contraste_nao_comutam_conforme_formula(self):
        a, b = com_ops([CON, EXP]), com_ops([EXP, CON])
        for x in [(0.05, 0.05, 0.05), (0.5, 0.5, 0.5)]:
            # contraste -> exposição: 2 * 0,18 * (c/0,18)^1,5
            # exposição -> contraste: 0,18 * (2c/0,18)^1,5 = 2^1,5 * 0,18 * (c/0,18)^1,5
            ca, cb = R.aplicar(x, a)[0], R.aplicar(x, b)[0]
            base = 0.18 * (x[0] / 0.18) ** 1.5
            self.assertAlmostEqual(ca, 2 * base, delta=1e-14)
            self.assertAlmostEqual(cb, 2 ** 1.5 * base, delta=1e-14)
            self.assertNotAlmostEqual(ca, cb, delta=1e-6)

    def test_saturacao_antes_ou_depois_do_contraste_difere(self):
        a, b = com_ops([CON, SAT]), com_ops([SAT, CON])
        diferencas = [max(abs(p - q) for p, q in zip(R.aplicar(x, a), R.aplicar(x, b))) for x in CORES]
        self.assertGreater(max(diferencas), 1e-3)
        # Em cinzas a saturação é neutra e a ordem não importa.
        for v in (0.03, 0.18, 0.6):
            self.assertEqual(R.aplicar((v, v, v), a), R.aplicar((v, v, v), b))

    def test_operacao_desligada_equivale_a_remover(self):
        desligada = com_ops([CON, dict(EXP, enabled=False), SAT])
        sem = com_ops([CON, SAT])
        for x in CORES:
            self.assertEqual(R.aplicar(x, desligada), R.aplicar(x, sem))


class Intensidade(unittest.TestCase):
    def test_zero_preserva_e_um_aplica_tudo(self):
        for x in CORES:
            self.assertEqual(R.aplicar(x, com_ops([CON, EXP, SAT], 0.0)), tuple(map(float, x)))
            self.assertEqual(R.aplicar(x, com_ops([CON, EXP, SAT], 1.0)),
                             M.saturacao(M.exposicao(M.contraste(x, 1.5, 0.18), 1.0), 0.5))

    def test_meio_e_interpolacao_linear(self):
        total = com_ops([CON, EXP, SAT])
        meio = com_ops([CON, EXP, SAT], 0.5)
        for x in CORES:
            for o, t, m in zip(x, R.aplicar(x, total), R.aplicar(x, meio)):
                self.assertAlmostEqual(m, (o + t) / 2, delta=1e-15)

    def test_reaplicar_a_partir_da_origem_nao_acumula(self):
        rec = com_ops([CON, EXP, SAT], 0.7)
        for x in CORES:
            uma = R.aplicar(x, rec)
            self.assertEqual(R.aplicar(x, rec), uma)
        # Aplicar sobre o resultado acumula: por isso o contrato exige partir da revisão inicial.
        x = (0.6, 0.3, 0.1)
        self.assertNotAlmostEqual(R.aplicar(R.aplicar(x, rec), rec)[0], R.aplicar(x, rec)[0], delta=1e-3)


class Dominio(unittest.TestCase):
    def test_contraste_espelhado_para_negativos(self):
        for v in (0.01, 0.18, 0.7, 1.3):
            p, n = M.contraste((v, v, v), 1.3, 0.18), M.contraste((-v, -v, -v), 1.3, 0.18)
            self.assertEqual(n, tuple(-c for c in p))
        self.assertEqual(M.contraste((0.0, -0.0, 0.0), 2.0, 0.18)[0], 0.0)

    def test_sem_recorte_acima_de_um(self):
        rec = com_ops([{"op": "exposure", "ev": 2.0}])
        self.assertEqual(R.aplicar((0.5, 0.5, 0.5), rec), (2.0, 2.0, 2.0))

    def test_pivo_e_ponto_fixo_do_contraste(self):
        for pot in (0.5, 1.0, 1.12, 3.0):
            self.assertAlmostEqual(M.contraste((0.18,) * 3, pot, 0.18)[0], 0.18, delta=1e-16)


class OCIO(unittest.TestCase):
    """Referência externa opcional (OpenColorIO, BSD-3). Pulado quando ausente."""

    def setUp(self):
        try:
            import PyOpenColorIO  # noqa: F401
        except ImportError:
            self.skipTest("PyOpenColorIO não instalado (pip install opencolorio)")

    def test_paridade_com_ocio(self):
        import PyOpenColorIO as OCIO
        vet = json.loads((RAIZ / "vetores" / "receita-v1.json").read_text(encoding="utf-8"))
        for nome in ("wheat", "piloto-alvo"):
            rec = R.ler((RAIZ / "examples" / f"{nome}.json").read_bytes())
            ops = {op["op"]: op for op in rec["operations"]}
            ev, p, s = ops["exposure"]["ev"], ops["contrast"]["power"], ops["saturation"]["amount"]
            ec = OCIO.ExposureContrastTransform()
            ec.setStyle(OCIO.EXPOSURE_CONTRAST_LINEAR)
            # OCIO aplica a exposição antes do contraste; ev/p reproduz contraste -> exposição.
            ec.setExposure(ev / p)
            ec.setContrast(p)
            ec.setPivot(0.18)
            w = M.PESOS_BT709
            mat = [w[c] * (1 - s) + (s if c == r else 0) for r in range(3) for c in range(3)]
            grupo = OCIO.GroupTransform([ec, OCIO.MatrixTransform(
                [*mat[0:3], 0, *mat[3:6], 0, *mat[6:9], 0, 0, 0, 0, 1])])
            cpu = OCIO.Config.CreateRaw().getProcessor(grupo).getDefaultCPUProcessor()
            pior = 0.0
            for x in vet["entradas"]:
                o = cpu.applyRGB([float(c) for c in x])
                pior = max(pior, max(abs(a - b) for a, b in zip(o, R.aplicar(x, rec))))
            with self.subTest(receita=nome):
                # OCIO processa em float32: tolerância relativa ao valor máximo 2,0 das entradas.
                self.assertLess(pior, 2e-5)


if __name__ == "__main__":
    unittest.main()
