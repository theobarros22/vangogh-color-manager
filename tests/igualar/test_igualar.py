# SPDX-License-Identifier: Apache-2.0
"""Igualar planos: recuperação de diferença conhecida, composição com o look e gravação no projeto."""
import contextlib
import io
import json
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from vangogh import estudio as ES
from vangogh import igualar as G
from vangogh import receita as R
from vangogh import video as V
from vangogh.__main__ import _lista_planos, main

RAIZ = Path(__file__).resolve().parents[2]
WHEAT = json.loads((RAIZ / "examples" / "wheat.json").read_text(encoding="utf8"))
FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
TONS = [(.18, .16, .13), (.35, .24, .18), (.05, .07, .10), (.12, .20, .08), (.45, .44, .42)]


def cena(semente, tons=TONS, n=900):
    rnd = random.Random(semente)
    return [tuple(c * 2 ** (rnd.gauss(0, .35) + rnd.gauss(0, .05)) for c in t) for t in tons for _ in range(n)]


def look(ops, esquema=R.ESQUEMA_V5, **extra):
    dom = {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)}
    return R.validar({"schema": esquema, "id": "look", "name": "Look", "revision": 1, "domain": dom,
                      "operations": ops, **extra})


class Estimar(unittest.TestCase):
    def test_recupera_diferenca_conhecida(self):
        ref = G.Nuvem(cena(1))
        for ev, r, b in ((.7, 1.2, .85), (-.6, .85, 1.15), (0, 1.25, 1)):
            outro = [(p[0] * 2 ** ev * r, p[1] * 2 ** ev, p[2] * 2 ** ev * b) for p in cena(2)]
            c = G.estimar(G.Nuvem(outro), ref)
            # O freio segura a correção aquém do alvo: o sentido tem de ser certo e o que sobra, menor.
            self.assertAlmostEqual(c["ev"], -ev, delta=.2)
            self.assertAlmostEqual(c["ganhos"][0] * r, 1, delta=.17)
            self.assertAlmostEqual(c["ganhos"][2] * b, 1, delta=.12)
            self.assertEqual(c["confianca"], "boa")

    def test_objeto_que_so_existe_num_plano_nao_puxa(self):
        """O close tem 40 % de uma cor que a referência não tem: a média mudaria, a correção não."""
        close = cena(2) + cena(3, [(.5, .06, .05)], 3000)
        c = G.estimar(G.Nuvem(close), G.Nuvem(cena(1)))
        self.assertAlmostEqual(c["ev"], 0, delta=.1)
        self.assertAlmostEqual(c["ganhos"][0], 1, delta=.05)

    def test_planos_sem_cor_em_comum_pedem_revisao(self):
        a = G.Nuvem(cena(1, [(.02, .03, .3)], 3000))
        b = G.Nuvem(cena(1, [(.6, .1, .01)], 3000))
        c = G.estimar(a, b)
        self.assertEqual(c["confianca"], "baixa")

    def test_plano_preto_recusado(self):
        with self.assertRaises(G.IgualarInvalido):
            G.Nuvem([(0.0, 0.0, 0.0)] * 5000)


class Pontos(unittest.TestCase):
    def test_um_ponto_fica_igual_e_varios_fazem_media(self):
        ref, plano = (.30, .20, .12), (.12, .10, .08)
        c = G.de_pontos([(ref, plano)])
        for a, b, g in zip(ref, plano, c["ganhos"]):
            self.assertAlmostEqual(b * g * 2 ** c["ev"], a, delta=2e-4)
        c = G.de_pontos([((.2, .2, .2), (.1, .1, .1)), ((.2, .2, .2), (.2, .2, .2))])
        self.assertEqual(c, {"ev": .5, "ganhos": [1.0, 1.0, 1.0]})

    def test_recusas(self):
        cinza = (.2, .2, .2)
        for ruim in ([], [(cinza, cinza)] * 9, [(cinza, (0, 0, 0))], [((1, 1, 1), cinza)]):
            with self.assertRaises(G.IgualarInvalido):
                G.de_pontos(ruim)
        for ruim in (None, [[1]], [[[.1, .1], [.1, .1, .1]]], [[[.1, .1, 2], [.1, .1, .1]]], [[[.1, .1, True], [.1, .1, .1]]]):
            with self.assertRaises(ES.EstudioInvalido):
                ES.Estudio.igualar_pontos({"pares": ruim, "receita": WHEAT})
        r = ES.Estudio.igualar_pontos({"pares": [[[.2, .2, .2], [.1, .1, .1]]], "receita": WHEAT})
        self.assertEqual(R.validar(r["receita"])["name"], WHEAT["name"])


class Compor(unittest.TestCase):
    C = {"ev": .5, "ganhos": [1.2, 1.0, .9]}

    def exato(self, lk, delta=1e-5):
        rec = G.compor(self.C, lk)
        for x in ((.2, .3, .1), (.8, .05, .4), (.18, .18, .18)):
            y = tuple(c * g * 2 ** .5 for c, g in zip(x, self.C["ganhos"]))
            for u, v in zip(R.aplicar(x, rec), R.aplicar(y, lk)):
                self.assertAlmostEqual(u, v, delta=delta)
        return rec

    def test_igual_a_corrigir_e_depois_aplicar_o_look(self):
        rec = self.exato(R.validar(WHEAT))
        self.assertEqual([o["op"] for o in rec["operations"]][0], "white_balance")
        self.exato(look([{"op": "white_balance", "gains": [.9, 1, 1.1]}, {"op": "contrast", "power": 1.3, "pivot": .18},
                         {"op": "exposure", "ev": -.2}, {"op": "curves", "red": [[0, .1], [1, .9]]}]))
        self.exato(look([{"op": "curves", "red": [[0, .1], [1, .9]]}]))  # sem exposição: tudo no balanço
        self.exato(look([{"op": "curves", "red": [[0, .1], [1, .9]]}, {"op": "exposure", "ev": .3}]))

    def test_adaptacao_cromatica_fica_na_ordem_do_painel_e_preserva_neutros(self):
        lk = look([{"op": "chromatic_adaptation", "method": "bradford", "source_white": [.40, .39]},
                   {"op": "contrast", "power": 1.1, "pivot": .18}, {"op": "exposure", "ev": .1}])
        rec = G.compor(self.C, lk)
        self.assertEqual([o["op"] for o in rec["operations"]],
                         ["chromatic_adaptation", "white_balance", "contrast", "exposure"])
        y = tuple(.18 * g * 2 ** .5 for g in self.C["ganhos"])
        for a, b in zip(R.aplicar((.18, .18, .18), rec), R.aplicar(y, lk)):
            self.assertAlmostEqual(a, b, delta=1e-5)

    def test_recusas(self):
        with self.assertRaisesRegex(G.IgualarInvalido, "intensidade"):
            G.compor(self.C, look([], intensity=.5))
        with self.assertRaisesRegex(G.IgualarInvalido, "balanço"):
            G.compor(self.C, look([{"op": "saturation", "amount": .5}, {"op": "white_balance", "gains": [1, 1, 1.1]}]))


@unittest.skipUnless(FFMPEG, "requer ffmpeg e ffprobe")
class Projeto(unittest.TestCase):
    """Vídeo com três planos: o mesmo material, ele com menos luz e mais azul, e outro assunto."""

    @classmethod
    def setUpClass(cls):
        cls.pasta = Path(tempfile.mkdtemp(prefix="vg-igualar-"))
        # Rampas com cinco tons; o plano 2 leva, em luz linear, 0,6x em tudo e 1,2x no azul.
        def fonte(k, a):
            g = lambda c, m: f"255*pow(clip({c}*{m}*(0.4+1.2*X/W)\\,0\\,1)\\,1/2.4)"  # noqa: E731
            canal = lambda i, m: "'" + "+".join(f"eq(floor(5*Y/H)\\,{n})*{g(t[i], m)}" for n, t in enumerate(TONS)) + "'"  # noqa: E731
            return f"nullsrc=s=160x90:r=24:d=1,format=gbrp,geq=r={canal(0, k)}:g={canal(1, k)}:b={canal(2, k * a)}"
        for nome, partes in (("cena.mkv", [fonte(1, 1), fonte(.6, 1.2), "color=c=0x2030c0:s=160x90:r=24:d=1,format=gbrp"]),
                             ("outra.mkv", [fonte(.6, 1.2)])):
            args = [x for p in partes for x in ("-f", "lavfi", "-i", p)]
            subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-y", *args, "-filter_complex",
                            "".join(f"[{i}]" for i in range(len(partes))) + f"concat=n={len(partes)}:v=1,"
                            "zscale=matrixin=gbr:matrix=709:rangein=full:range=limited,format=yuv444p10le,"
                            "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv",
                            "-c:v", "ffv1", str(cls.pasta / nome)], check=True, timeout=300)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.pasta, ignore_errors=True)

    def setUp(self):
        shutil.rmtree(self.pasta / "vangogh", ignore_errors=True)
        self.est = ES.Estudio(self.pasta)
        self.planos = [{"primeiro": 24 * i, "ultimo": 24 * i + 23} for i in range(3)]

    def pedir(self, arquivo="cena.mkv", planos=None, **extra):
        return self.est.igualar({"referencia": {"arquivo": "cena.mkv", **self.planos[0]}, "receita": WHEAT,
                                 "alvo": {"arquivo": arquivo, "planos": planos}, **extra})

    def test_corrige_guarda_e_marca(self):
        r = self.pedir(planos=self.planos)
        self.assertEqual([p["estado"] for p in r["resultados"]], ["igualado", "igualado"])  # a referência não entra
        p2, p3 = r["resultados"]
        self.assertAlmostEqual(p2["ev"], 0.737, delta=.12)  # 1/0,6
        self.assertAlmostEqual(p2["ganhos"][2], 1 / 1.2, delta=.05)
        self.assertEqual((p2["confianca"], p3["confianca"]), ("boa", "baixa"))
        self.assertEqual(r["planos"]["0-23"]["hash"], R.hash_receita(WHEAT))
        self.assertNotIn("igualado", r["planos"]["0-23"])
        self.assertEqual(r["planos"]["24-47"]["igualado"]["referencia"]["primeiro"], 0)
        self.assertEqual(len(self.est.exportar_luts({"arquivo": "cena.mkv"})["luts"]), 3)

    def test_repetir_nao_acumula_e_nao_toca_no_que_foi_feito_a_mao(self):
        a = self.pedir(planos=self.planos)
        self.assertEqual(self.pedir(planos=self.planos)["planos"], a["planos"])
        self.est.guardar({"arquivo": "cena.mkv", "receita": WHEAT, "planos": [self.planos[1]]})
        r = self.pedir(planos=self.planos)
        self.assertEqual([p["estado"] for p in r["resultados"]], ["mantido", "igualado"])
        self.assertEqual(r["planos"]["24-47"]["hash"], R.hash_receita(WHEAT))
        r = self.pedir(planos=self.planos, substituir=True)
        self.assertEqual(r["planos"]["24-47"], a["planos"]["24-47"])

    def test_outro_video_e_recusas(self):
        r = self.pedir("outra.mkv")
        self.assertAlmostEqual(r["resultados"][0]["ev"], 0.737, delta=.12)
        self.assertEqual(list(self.est.projeto("outra.mkv")), ["0-23"])
        for ruim in ({"planos": [{"primeiro": 0, "ultimo": 999}]}, {"planos": []}, {"arquivo": "../x.mkv"}):
            with self.assertRaises(ES.EstudioInvalido):
                self.pedir(**ruim)

    def test_cli(self):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            cod = main(["igualar", "--pasta", str(self.pasta), "--referencia", "cena.mkv", "--plano", "1", "--planos",
                        "1-3", "--videos", "outra.mkv", "--receita", str(RAIZ / "examples" / "wheat.json")])
        self.assertEqual(cod, 0)
        self.assertEqual(saida.getvalue().count("igualado"), 3)
        self.assertIn("REVISAR", saida.getvalue())
        self.assertEqual(_lista_planos("3,5,7-9", 9), [3, 5, 7, 8, 9])
        for ruim in ("0", "4-2", "x", "10"):
            with self.assertRaises(ValueError):
                _lista_planos(ruim, 9)


if __name__ == "__main__":
    unittest.main()
