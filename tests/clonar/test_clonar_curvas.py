# SPDX-License-Identifier: Apache-2.0
"""Fase C: clonar com curvas, em pares e só com referência, e leitura de imagens paradas."""
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from tests.clonar.test_clonar import ESP, cena, graduar, quadro
from vangogh import clonar as C
from vangogh import clonar_curvas as CC
from vangogh import curvas as K
from vangogh import espacos as E
from vangogh import receita as R
from vangogh import video as V

FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def look(ops):
    return R.validar({"schema": R.ESQUEMA_V3, "id": "x", "name": "x", "revision": 1, "operations": ops,
                      "domain": {"input": dict(R.DOMINIO_V1), "output": dict(R.DOMINIO_V1)}})


TEAL = look([{"op": "curves", "red": [[0, 0], [.25, .2], [.5, .52], [.75, .81], [1, 1]],
              "green": [[0, .02], [.25, .24], [.5, .5], [.75, .76], [1, .97]],
              "blue": [[0, .05], [.25, .29], [.5, .49], [.75, .68], [1, .88]]}, {"op": "saturation", "amount": .85}])


def sinais(semente, n=3000, rec=None):
    cores = cena(n, semente, sigma=1.2)
    return quadro(graduar(cores, rec) if rec else cores)["rgb"]


class Pares(unittest.TestCase):
    def test_look_com_curvas_e_aceito_so_com_curvas(self):
        cs = cena(4000, 21, sigma=1.4)
        antes = [quadro(cs[:2000], quantizar=True), quadro(cs[2000:], indice=1, quantizar=True)]
        depois = [quadro(graduar(cs[:2000], TEAL), quantizar=True),
                  quadro(graduar(cs[2000:], TEAL), indice=1, quantizar=True)]
        pares = C.preparar_pares(antes, depois, ESP)
        self.assertEqual(C.clonar_pares(pares, ESP, balanco=True)["veredito"], "recusado")
        r = C.clonar_pares(pares, ESP, curvas=True)
        self.assertEqual(r["veredito"], "aceito", r["motivo"])
        self.assertEqual(r["receita"]["schema"], R.ESQUEMA_V3)
        self.assertLessEqual(r["validacao"]["p95"], C.LIMITE_P95_CODIGOS)

    def test_desalinhado_continua_recusado_com_curvas(self):
        cs = cena(2000, 6)
        d = graduar(cs, TEAL)
        r = C.clonar_pares(C.preparar_pares([quadro(cs)], [quadro(d[37:] + d[:37])], ESP), ESP, curvas=True)
        self.assertEqual(r["veredito"], "recusado")
        self.assertIsNone(r["receita"])
        self.assertEqual(r["v3"]["veredito"], "recusado")


class Referencia(unittest.TestCase):
    def erro(self, origem, rec, verdade):
        def f(s, q):
            return E.de_linear(tuple(min(1, max(0, c)) for c in R.aplicar(E.para_linear(s, ESP), q)), ESP)
        ps = [p for q in origem for p in q[::10]]
        return sum(max(abs(a - b) for a, b in zip(f(p, rec), f(p, verdade))) for p in ps) / len(ps) * 876

    def test_aproxima_o_look_com_conteudo_parecido(self):
        origem = [sinais(i) for i in range(8)]
        r = CC.de_referencia(origem, [sinais(50 + i, rec=TEAL) for i in range(12)])
        self.assertEqual(r["veredito"], "estimado")
        self.assertEqual(r["avisos"], [])
        nada = self.erro(origem, R.identidade(), TEAL)
        self.assertLess(self.erro(origem, r["receita"], TEAL), 0.8 * nada)

    def test_mesma_distribuicao_fica_perto_da_identidade(self):
        origem = [sinais(i) for i in range(8)]
        r = CC.de_referencia(origem, origem + origem[:4])
        self.assertLess(self.erro(origem, r["receita"], R.identidade()), 3)

    def test_curvas_crescentes_e_uma_referencia_mexe_menos(self):
        origem = [sinais(i) for i in range(4)]
        escura = [[tuple(c * 0.4 for c in p) for p in sinais(9)]]
        uma = CC.de_referencia(origem, escura)
        muitas = CC.de_referencia(origem, escura * 12)
        self.assertTrue(any("1 quadro de referência" in a for a in uma["avisos"]))
        for r in (uma, muitas):
            for k in ("red", "green", "blue"):
                ys = [y for _, y in r["receita"]["operations"][0][k]]
                self.assertEqual(ys, sorted(ys))
        ident = R.identidade()
        self.assertLess(self.erro(origem, uma["receita"], ident), self.erro(origem, muitas["receita"], ident))

    def test_cinza_puro_e_poucas_amostras(self):
        cinza = [[(v / 999,) * 3 for v in range(1000)]]
        r = CC.de_referencia(cinza, cinza)
        self.assertEqual(r["parametros"]["croma"], 1.0)
        with self.assertRaises(CC.CurvasInvalidas):
            CC.de_referencia([[(.5, .5, .5)] * 10], cinza)
        with self.assertRaises(CC.CurvasInvalidas):
            CC.de_referencia(cinza, [])


class Tarjas(unittest.TestCase):
    def quadro(self, topo, base, lado=0, w=40, h=30):
        rnd = random.Random(1)
        return {"largura": w, "altura": h, "rgb": [
            (0.0, 0.0, 0.0) if y < topo or y >= h - base or x < lado or x >= w - lado
            else (0.3 + rnd.random() / 2,) * 3 for y in range(h) for x in range(w)]}

    def test_letterbox_e_pillarbox_saem(self):
        for q in (self.quadro(4, 4), self.quadro(0, 0, 5)):
            self.assertGreater(min(min(p) for p in V.sem_tarjas(q)), 0.2)

    def test_escuro_de_um_lado_so_e_imagem(self):
        q = self.quadro(10, 0)
        self.assertEqual(V.sem_tarjas(q), q["rgb"])

    def test_quadro_todo_preto_fica(self):
        q = self.quadro(30, 0)
        self.assertEqual(len(V.sem_tarjas(q)), 1200)


@unittest.skipUnless(FFMPEG, "requer ffmpeg e ffprobe")
class Arquivos(unittest.TestCase):
    def ff(self, *a):
        subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-y", *a], check=True, timeout=120)

    def test_reduzidas_imagem_e_cli(self):
        from vangogh.__main__ import main
        tags = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            self.ff("-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=1", "-vf", f"{tags},format=yuv422p10le",
                    "-c:v", "ffv1", str(d / "filme.mkv"))
            for nome, cor in (("a.png", "0x4080c0"), ("b.jpg", "0x4080c0")):
                self.ff("-f", "lavfi", "-i", f"color=c={cor}:s=200x100", "-frames:v", "1", str(d / nome))
                sig, q = V.amostras_reduzidas(d / nome)
                self.assertIsNone(sig)
                self.assertEqual((q[0]["largura"], q[0]["altura"]), (128, 64))
                for c, e in zip(q[0]["rgb"][500], (64, 128, 192)):
                    self.assertLess(abs(c * 255 - e), 3)
            # O salto lê o mesmo quadro que a leitura completa: médias iguais a menos da redução.
            _, r = V.amostras_reduzidas(d / "filme.mkv", [17])
            _, c = V.quadros_rgb(d / "filme.mkv", [17], largura=320)
            for k in range(3):
                m = [sum(p[k] for p in x[0]["rgb"]) / len(x[0]["rgb"]) for x in (r, c)]
                self.assertLess(abs(m[0] - m[1]), 0.02)
            self.assertEqual(len(V.amostras_reduzidas(d / "filme.mkv")[1]), 8)
            with self.assertRaises(V.VideoInvalido):
                V.amostras_reduzidas(d / "filme.mkv", [24])
            refs = [str(d / "a.png"), str(d / "b.jpg")]
            base = ["clonar", "--origem", str(d / "filme.mkv"), "--referencia", *refs]
            self.assertEqual(main([*base, "--curvas", "-o", str(d / "look.json")]), 0)
            self.assertEqual(R.ler((d / "look.json").read_bytes())["schema"], R.ESQUEMA_V3)
            self.assertTrue((d / "look.json.relatorio.json").exists())
            with self.assertRaises(SystemExit):
                main([*base, "-o", str(d / "outro.json")])

    def test_log_chega_ao_sinal_das_curvas(self):
        with tempfile.TemporaryDirectory() as t:
            arq = Path(t) / "log.mkv"
            self.ff("-f", "lavfi", "-i", "color=c=0x696969:s=64x64:r=24:d=1", "-vf",
                    "format=yuv422p10le,setparams=colorspace=bt709:range=tv", "-c:v", "ffv1", str(arq))
            dec = {"espaco": "sony-slog3-sgamut3cine", "faixa": "limited", "matriz": "bt709"}
            _, q = V.amostras_reduzidas(arq, [3], declarado=dec)
            _, cheio = V.quadros_rgb(arq, [3], declarado=dec)
            lin = E.Conversor(dec["espaco"], "linear-bt709")(cheio[0]["rgb"][0])
            for a, b in zip(q[0]["rgb"][0], lin):
                self.assertAlmostEqual(a, K.codificar(b), places=3)


if __name__ == "__main__":
    unittest.main()
