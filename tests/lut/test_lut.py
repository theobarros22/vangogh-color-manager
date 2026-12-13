# SPDX-License-Identifier: Apache-2.0
"""LUT CUBE e manifesto: geração, leitura estrita, interpolação, vínculo com a receita."""
import json
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from vangogh import lut as L
from vangogh import receita as R

RAIZ = Path(__file__).resolve().parents[2]
WHEAT = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
IDENT = R.ler((RAIZ / "examples" / "identity.json").read_bytes())
PILOTO = R.ler((RAIZ / "examples" / "piloto-alvo.json").read_bytes())
PONTOS = [tuple(random.Random(33).random() for _ in range(3)) for _ in range(1)]
RND = random.Random(20261212)
AMOSTRAS = [tuple(RND.random() for _ in range(3)) for _ in range(2000)]


def cruzada(n=2):
    """LUT diagnóstica não separável: R -> R·G. Distingue ordem e interpolação."""
    p = [i / (n - 1) for i in range(n)]
    return [[[(r * g, g, b) for r in p] for g in p] for b in p]


class Geracao(unittest.TestCase):
    def test_identidade_e_exata_em_qualquer_ponto(self):
        _, dados, _ = L.exportar(IDENT, 17)
        g = L.ler_cube(dados)
        for x in AMOSTRAS[:300]:
            for modo in L.INTERPOLACOES:
                for a, b in zip(L.interpolar(x, g, modo), x):
                    self.assertAlmostEqual(a, b, delta=1e-12)

    def test_vertices_reproduzem_a_receita(self):
        _, dados, _ = L.exportar(WHEAT, 17)
        g = L.ler_cube(dados)
        for r, gg, b in [(0, 0, 0), (16, 0, 0), (0, 16, 0), (3, 7, 11), (16, 16, 16)]:
            x = (r / 16, gg / 16, b / 16)
            for a, e in zip(L.interpolar(x, g), R.aplicar(x, WHEAT)):
                self.assertAlmostEqual(a, e, delta=1e-10)

    def test_erro_cai_com_a_grade_e_33_passa_o_limite_do_piloto(self):
        erros = {}
        for n in (17, 33, 65):
            g = L.ler_cube(L.exportar(PILOTO, n)[1])
            erros[n] = max(max(abs(a - b) for a, b in zip(L.interpolar(x, g), R.aplicar(x, PILOTO))) for x in AMOSTRAS)
        self.assertLess(erros[65], erros[33])
        self.assertLess(erros[33], erros[17])
        self.assertLess(erros[33], 0.002)

    def test_ordem_r_mais_rapido(self):
        texto = L.serializar_cube(cruzada(), "diag").decode().splitlines()[4:]
        # Segunda linha: r=1, g=0, b=0 -> (0, 0, 0) porque R·G = 0. Terceira: r=0, g=1.
        self.assertEqual(texto[1], "0.0000000000 0.0000000000 0.0000000000")
        self.assertEqual(texto[3], "1.0000000000 1.0000000000 0.0000000000")

    def test_tetraedrica_e_trilinear_diferem_em_lut_nao_separavel(self):
        g = cruzada()
        x = (0.75, 0.25, 0.5)
        self.assertAlmostEqual(L.interpolar(x, g, "trilinear")[0], 0.75 * 0.25, delta=1e-15)
        # No tetraedro r > b > g, o peso do vértice (1,1,1) é g: R·G vira min(r, g) = 0,25.
        self.assertAlmostEqual(L.interpolar(x, g, "tetraedrica")[0], 0.25, delta=1e-15)

    def test_politica_de_dominio(self):
        claro = R.validar(dict(json.loads(R.serializar(IDENT)), operations=[{"op": "exposure", "ev": 1.0}]))
        with self.assertRaises(L.LutInvalida):
            L.exportar(claro, 17, politica="recusar")
        _, _, man = L.exportar(claro, 17)
        self.assertGreater(man["transform"]["clipped_grid_points"], 0)
        self.assertEqual(L.exportar(WHEAT, 33)[2]["transform"]["clipped_grid_points"], 0)

    def test_saida_deterministica(self):
        self.assertEqual(L.exportar(WHEAT, 33)[1], L.exportar(WHEAT, 33)[1])


class Leitura(unittest.TestCase):
    def setUp(self):
        self.dados = L.exportar(WHEAT, 17)[1]

    def test_recusas(self):
        t = self.dados.decode()
        casos = {
            "sem tamanho": t.replace("LUT_3D_SIZE 17\n", ""),
            "linhas a menos": "\n".join(t.splitlines()[:-1]) + "\n",
            "linhas a mais": t + "0 0 0\n",
            "vírgula decimal": t.replace("0.0000000000 0.0000000000 0.0000000000", "0,0 0,0 0,0", 1),
            "nan": t.replace("0.0000000000 0.0000000000 0.0000000000", "nan 0 0", 1),
            "domínio diferente": t.replace("DOMAIN_MAX 1 1 1", "DOMAIN_MAX 2 2 2"),
            "lut 1d": "LUT_1D_SIZE 2\n0 0 0\n1 1 1\n",
            "tamanho repetido": t.replace("DOMAIN_MIN", "LUT_3D_SIZE 17\nDOMAIN_MIN"),
        }
        for nome, texto in casos.items():
            with self.subTest(caso=nome), self.assertRaises((L.LutInvalida, ValueError)):
                L.ler_cube(texto.encode())

    def test_releitura_conserva_os_valores(self):
        g = L.ler_cube(self.dados)
        self.assertEqual(L.serializar_cube(g, "sol-de-trigo r1"), self.dados)


class Manifesto(unittest.TestCase):
    def setUp(self):
        self.nome, self.dados, self.man = L.exportar(WHEAT, 33)

    def test_par_valido_e_vinculado_a_receita(self):
        self.assertEqual(self.nome, "sol-de-trigo-r1-33.cube")
        self.assertEqual(self.man["recipe"]["hash"], R.hash_receita(WHEAT))
        L.validar_par(self.man, self.dados, WHEAT)
        m = json.loads(L.serializar_manifesto(self.man))
        self.assertEqual(m, self.man)

    def test_detecta_arquivo_trocado_ou_alterado(self):
        outro = L.exportar(PILOTO, 33)[1]
        with self.assertRaises(L.LutInvalida):
            L.validar_par(self.man, outro)
        alterado = self.dados.replace(b"0.0000000000 0.0000000000 0.0000000000", b"0.0000000001 0.0000000000 0.0000000000", 1)
        with self.assertRaises(L.LutInvalida):
            L.validar_par(self.man, alterado)

    def test_detecta_receita_diferente(self):
        with self.assertRaises(L.LutInvalida):
            L.validar_par(self.man, self.dados, PILOTO)

    def test_recusa_aplicacao_dupla(self):
        outra = L.exportar(PILOTO, 33)[2]
        self.assertTrue(L.verificar_cadeia([self.man, outra]))
        with self.assertRaises(L.LutInvalida):
            L.verificar_cadeia([self.man, outra, self.man])

    def test_sem_caminhos_absolutos(self):
        texto = L.serializar_manifesto(self.man)
        self.assertNotIn("/home", texto)
        self.assertNotIn(":\\\\", texto)
        self.assertEqual(self.man["artifact"]["file"], Path(self.man["artifact"]["file"]).name)


@unittest.skipUnless(shutil.which("ffmpeg"), "FFmpeg ausente")
class FFmpeg(unittest.TestCase):
    """O filtro lut3d do FFmpeg, em float32, coincide com a interpolação própria."""

    def test_paridade_float32(self):
        _, dados, _ = L.exportar(WHEAT, 33)
        g = L.ler_cube(dados)
        pts = AMOSTRAS[:1024]
        planos = [[x[1] for x in pts], [x[2] for x in pts], [x[0] for x in pts]]
        entrada = b"".join(struct.pack(f"<{len(p)}f", *p) for p in planos)
        with tempfile.TemporaryDirectory() as pasta:
            (Path(pasta) / "l.cube").write_bytes(dados)
            for interp, modo in (("tetrahedral", "tetraedrica"), ("trilinear", "trilinear")):
                p = subprocess.run(["ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "gbrpf32le", "-s", "32x32",
                                    "-i", "-", "-vf", f"lut3d=file=l.cube:interp={interp}", "-f", "rawvideo",
                                    "-pix_fmt", "gbrpf32le", "-"], input=entrada, capture_output=True, cwd=pasta,
                                   timeout=60)
                if p.returncode:
                    self.skipTest(p.stderr.decode()[:120])
                n = len(pts)
                G, B, Rr = (struct.unpack(f"<{n}f", p.stdout[4 * n * k:4 * n * (k + 1)]) for k in range(3))
                pior = max(max(abs(a - b) for a, b in zip((Rr[i], G[i], B[i]), L.interpolar(pts[i], g, modo)))
                           for i in range(n))
                with self.subTest(interp=interp):
                    self.assertLess(pior, 1e-6)


if __name__ == "__main__":
    unittest.main()
