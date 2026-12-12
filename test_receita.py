# SPDX-License-Identifier: Apache-2.0
"""Contrato da receita v1: vetores, persistência, migração e recusas."""
import json
import math
import unittest
from pathlib import Path

from vangogh import receita as R
from vangogh.motor import aplicar_global

RAIZ = Path(__file__).resolve().parent
VETORES = json.loads((RAIZ / "vetores" / "receita-v1.json").read_text(encoding="utf-8"))
INVALIDAS = json.loads((RAIZ / "vetores" / "receitas-invalidas.json").read_text(encoding="utf-8"))["casos"]


def exemplo(nome):
    return R.ler((RAIZ / "examples" / f"{nome}.json").read_bytes())


class Vetores(unittest.TestCase):
    def test_saidas_batem_com_formula_independente(self):
        tol = VETORES["tolerancia_absoluta"]
        for nome, caso in VETORES["casos"].items():
            rec = R.ler((RAIZ / caso["arquivo"]).read_bytes())
            self.assertEqual(R.hash_receita(rec), caso["hash"], nome)
            for x, esperado in zip(VETORES["entradas"], caso["saidas"], strict=True):
                with self.subTest(receita=nome, rgb=x):
                    for a, b in zip(R.aplicar(x, rec), esperado):
                        self.assertLessEqual(abs(a - b), tol)

    def test_identidade_e_exata(self):
        rec = exemplo("identity")
        self.assertTrue(R.neutra(rec))
        for x in VETORES["entradas"]:
            self.assertEqual(R.aplicar(x, rec), tuple(x))

    def test_sol_de_trigo_tem_valores_do_painel(self):
        ops = {op["op"]: op for op in exemplo("wheat")["operations"]}
        self.assertEqual((ops["exposure"]["ev"], ops["contrast"]["power"], ops["saturation"]["amount"]),
                         (-0.45, 1.12, 0.97))
        self.assertEqual([op["op"] for op in exemplo("wheat")["operations"]],
                         ["contrast", "exposure", "saturation"])

    def test_equivale_ao_piloto(self):
        rec = exemplo("piloto-alvo")
        for x in VETORES["entradas"]:
            for a, b in zip(R.aplicar(x, rec), aplicar_global(x, (-0.45, 1.12, 0.78))):
                self.assertAlmostEqual(a, b, delta=1e-12)


class Persistencia(unittest.TestCase):
    def test_arquivos_de_exemplo_estao_na_forma_serializada(self):
        for arq in ("identity", "wheat", "piloto-alvo"):
            texto = (RAIZ / "examples" / f"{arq}.json").read_text(encoding="utf-8")
            self.assertEqual(R.serializar(R.ler(texto)), texto, arq)

    def test_salvar_e_reabrir_conserva_parametros_hash_e_pixels(self):
        for arq in ("identity", "wheat", "piloto-alvo"):
            rec = exemplo(arq)
            atual = rec
            for _ in range(3):
                atual = R.ler(R.serializar(atual))
                self.assertEqual(atual, rec)
                self.assertEqual(R.hash_receita(atual), R.hash_receita(rec))
                self.assertEqual(R.canonico(atual), R.canonico(rec))
            for x in VETORES["entradas"]:
                self.assertEqual(R.aplicar(x, atual), R.aplicar(x, rec))

    def test_hash_ignora_formatacao_e_ordem_das_chaves(self):
        rec = exemplo("wheat")
        bagunca = json.dumps(json.loads(R.serializar(rec)), indent=7, sort_keys=False)
        invertido = json.dumps(dict(reversed(list(json.loads(bagunca).items()))))
        self.assertEqual(R.hash_receita(R.ler(invertido)), R.hash_receita(rec))

    def test_hash_muda_com_qualquer_parametro(self):
        rec = exemplo("wheat")
        outro = json.loads(R.serializar(rec))
        outro["operations"][1]["ev"] = -0.4500000000000001
        self.assertNotEqual(R.hash_receita(R.validar(outro)), R.hash_receita(rec))

    def test_inteiros_e_menos_zero_viram_float_canonico(self):
        doc = json.loads(R.serializar(exemplo("wheat")))
        doc["operations"][1]["ev"] = -0.0
        doc["operations"][0]["power"] = 1
        r = R.validar(doc)
        self.assertEqual(json.loads(R.canonico(r))["operations"][1]["ev"], 0.0)
        self.assertIn(b'"ev":0.0', R.canonico(r))
        self.assertIn(b'"power":1.0', R.canonico(r))

    def test_enabled_padrao_e_explicito_na_forma_canonica(self):
        doc = json.loads(R.serializar(exemplo("wheat")))
        for op in doc["operations"]:
            op.pop("enabled")
        self.assertEqual(R.validar(doc), exemplo("wheat"))

    def test_campos_padrao(self):
        doc = json.loads(R.serializar(exemplo("identity")))
        doc.pop("intensity")
        self.assertEqual(R.validar(doc)["intensity"], 1.0)


class Migracao(unittest.TestCase):
    def test_preview0_do_painel_vira_sol_de_trigo(self):
        texto = (RAIZ / "examples" / "preview0-sol-de-trigo.json").read_bytes()
        mig = R.migrar_preview0(texto, "sol-de-trigo", "Sol de trigo")
        self.assertEqual(mig["provenance"]["migrated_from"], "vangogh.preview/0")
        self.assertEqual(mig["operations"], exemplo("wheat")["operations"])
        for x in VETORES["entradas"]:
            self.assertEqual(R.aplicar(x, mig), R.aplicar(x, exemplo("wheat")))

    def test_preview0_neutro_produz_pixels_da_identidade(self):
        neutro = {"schema": "vangogh.preview/0", "domain": "linear-srgb", "pivot": 0.18,
                  "ev": 0, "contrast": 1, "saturation": 1}
        mig = R.migrar_preview0(neutro)
        self.assertTrue(R.neutra(mig))
        for x in VETORES["entradas"]:
            for a, b in zip(R.aplicar(x, mig), x):
                self.assertAlmostEqual(a, b, delta=1e-15)

    def test_preview0_recusas(self):
        ok = {"schema": "vangogh.preview/0", "domain": "linear-srgb", "pivot": 0.18,
              "ev": 0, "contrast": 1, "saturation": 1}
        ruins = [dict(ok, domain="rec709"), dict(ok, extra=1), {k: v for k, v in ok.items() if k != "ev"},
                 dict(ok, ev=math.inf), dict(ok, schema="vangogh.preview/1"), dict(ok, contrast=-1)]
        for doc in ruins:
            with self.subTest(doc=doc), self.assertRaises(R.ReceitaInvalida):
                R.migrar_preview0(doc)

    def test_leitor_v1_nao_migra_sozinho(self):
        with self.assertRaises(R.ReceitaInvalida):
            R.ler((RAIZ / "examples" / "preview0-sol-de-trigo.json").read_bytes())


class Recusas(unittest.TestCase):
    def test_documentos_invalidos(self):
        self.assertGreaterEqual(len(INVALIDAS), 25)
        for caso in INVALIDAS:
            with self.subTest(caso=caso["caso"]):
                with self.assertRaises(R.ReceitaInvalida) as ctx:
                    R.ler(caso["texto"])
                self.assertIn(caso["campo"], str(ctx.exception))

    def test_relata_todos_os_erros(self):
        doc = json.loads(R.serializar(exemplo("wheat")))
        doc["operations"][1]["ev"] = "x"
        doc["operations"][2]["amount"] = -1
        doc["revision"] = 0
        with self.assertRaises(R.ReceitaInvalida) as ctx:
            R.validar(doc)
        self.assertEqual(len(ctx.exception.erros), 3)

    def test_aplicar_recusa_cor_invalida(self):
        rec = exemplo("wheat")
        for cor in [(1, 2), (math.nan, 0, 0), (0, math.inf, 0), (True, 0, 0)]:
            with self.subTest(cor=cor), self.assertRaises(ValueError):
                R.aplicar(cor, rec)

    def test_utf8_invalido(self):
        with self.assertRaises(R.ReceitaInvalida):
            R.ler(b"\xff\xfe{}")


if __name__ == "__main__":
    unittest.main()
