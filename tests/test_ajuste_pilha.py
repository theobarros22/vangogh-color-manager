# SPDX-License-Identifier: Apache-2.0
"""P2: ajuste com veredito e pilha item -> visual -> exceção com histórico."""
import json
import random
import unittest
from itertools import product
from pathlib import Path

from vangogh import ajuste, pilha
from vangogh import receita as R
from vangogh.motor import aplicar_global

RAIZ = Path(__file__).resolve().parents[1]
WHEAT = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
GRADE = list(product((0., .06, .18, .45, .8, 1.), repeat=3))
RND = random.Random(9)
VALID = [tuple(RND.random() for _ in range(3)) for _ in range(1000)]


def pares(f, pts):
    return [(x, f(x)) for x in pts]


def receita_ev(ev, id_="item"):
    d = json.loads(R.serializar(R.identidade(id_, "Item")))
    d["operations"] = [{"op": "exposure", "ev": ev}]
    return R.validar(d)


class Proposta(unittest.TestCase):
    def test_aceita_e_recupera_sol_de_trigo(self):
        f = lambda x: R.aplicar(x, WHEAT)  # noqa: E731
        p = ajuste.propor_receita(pares(f, GRADE), pares(f, VALID))
        self.assertEqual(p["veredito"], "aceito")
        self.assertLess(p["validacao"]["maximo"], 1e-9)
        ops = {o["op"]: o for o in p["receita"]["operations"]}
        self.assertAlmostEqual(ops["saturation"]["amount"], 0.97, places=9)
        self.assertAlmostEqual(ops["exposure"]["ev"], -0.45, places=9)

    def test_recusa_transformacao_seletiva(self):
        def seletiva(x):
            r, g, b = aplicar_global(x, (-.45, 1.12, .78))
            return r - .35 * max(0, r - max(g, b)), g, b
        p = ajuste.propor_receita(pares(seletiva, GRADE), pares(seletiva, VALID))
        self.assertEqual(p["veredito"], "recusado")
        self.assertIsNone(p["receita"])
        self.assertGreater(p["validacao"]["maximo"], 0.1)

    def test_validacao_precisa_ser_disjunta(self):
        f = lambda x: x  # noqa: E731
        with self.assertRaises(ValueError):
            ajuste.propor_receita(pares(f, GRADE), pares(f, GRADE[:5]))
        with self.assertRaises(ValueError):
            ajuste.propor_receita(pares(f, GRADE), [])

    def test_cinzas_insuficientes_viram_recusa(self):
        cores = [(0.1, 0.2, 0.3), (0.5, 0.1, 0.9)]
        p = ajuste.propor_receita(pares(lambda x: x, cores), pares(lambda x: x, VALID[:3]))
        self.assertEqual(p["veredito"], "recusado")


class Pilha(unittest.TestCase):
    def test_ordem_item_visual_excecao(self):
        st = pilha.estado(item=receita_ev(1.0), visual=WHEAT, excecao=receita_ev(-0.5, "excecao"))
        x = (0.3, 0.2, 0.1)
        esperado = R.aplicar(R.aplicar(R.aplicar(x, receita_ev(1.0)), WHEAT), receita_ev(-0.5, "excecao"))
        self.assertEqual(pilha.aplicar(x, st), esperado)

    def test_trocar_o_visual_muda_so_o_hash_do_visual(self):
        a = pilha.estado(item=receita_ev(0.3), visual=WHEAT)
        outro = R.ler((RAIZ / "examples" / "piloto-alvo.json").read_bytes())
        b = pilha.estado(item=receita_ev(0.3), visual=outro)
        self.assertEqual(a["hashes"]["item"], b["hashes"]["item"])
        self.assertNotEqual(a["hashes"]["visual"], b["hashes"]["visual"])

    def test_desfazer_e_refazer_restauram_bit_a_bit(self):
        h = pilha.Historico(pilha.estado(visual=WHEAT))
        x = (0.6, 0.4, 0.2)
        r1 = pilha.aplicar(x, h.atual)
        h.alterar(item=receita_ev(0.5))
        r2 = pilha.aplicar(x, h.atual)
        self.assertNotEqual(r1, r2)
        self.assertEqual(h.revisao, 2)
        h.desfazer()
        self.assertEqual(pilha.aplicar(x, h.atual), r1)
        h.refazer()
        self.assertEqual(pilha.aplicar(x, h.atual), r2)

    def test_alteracao_apos_desfazer_descarta_ramo(self):
        h = pilha.Historico(pilha.estado())
        h.alterar(item=receita_ev(0.5))
        h.desfazer()
        h.alterar(item=receita_ev(0.25))
        with self.assertRaises(IndexError):
            h.refazer()
        self.assertEqual(h.revisao, 2)

    def test_sem_mudanca_nao_cria_revisao(self):
        h = pilha.Historico(pilha.estado(visual=WHEAT))
        h.alterar(visual=WHEAT)
        self.assertEqual(h.revisao, 1)
        with self.assertRaises(IndexError):
            h.desfazer()


if __name__ == "__main__":
    unittest.main()
