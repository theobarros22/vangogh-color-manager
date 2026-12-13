# SPDX-License-Identifier: Apache-2.0
"""Espaços de cor: matrizes contra tabelas publicadas, transferências, e paridade com
conversores independentes (FFmpeg zscale, OpenColorIO) quando disponíveis."""
import random
import shutil
import struct
import subprocess
import unittest

from vangogh import espacos as E
from vangogh import lut as L
from vangogh import receita as R
from vangogh import transferencia as T
from vangogh.motor import PESOS_BT709

# Tabelas publicadas com 4 casas; tolerância de meia unidade da última casa.
PUBLICADAS = {
    # IEC 61966-2-1, matriz sRGB -> XYZ
    ("rgb_xyz", "bt709"): ((0.4124, 0.3576, 0.1805), (0.2126, 0.7152, 0.0722), (0.0193, 0.1192, 0.9505)),
    # SMPTE EG 432-1 com D65 (Display P3)
    ("rgb_xyz", "p3"): ((0.4866, 0.2657, 0.1982), (0.2290, 0.6917, 0.0793), (0.0000, 0.0451, 1.0439)),
    # ITU-R BT.2087-0, BT.709 -> BT.2020 em luz linear
    ("conv", "linear-bt709", "linear-bt2020"): ((0.6274, 0.3293, 0.0433), (0.0691, 0.9195, 0.0114),
                                               (0.0164, 0.0880, 0.8956)),
    # ITU-R BT.2407-0, BT.2020 -> BT.709 em luz linear
    ("conv", "linear-bt2020", "linear-bt709"): ((1.6605, -0.5876, -0.0728), (-0.1246, 1.1329, -0.0083),
                                               (-0.0182, -0.1006, 1.1187)),
}
LUMA_BT2020 = (0.2627, 0.6780, 0.0593)  # ITU-R BT.2020-2, tabela 4


def amostras(n=500, semente=7):
    rnd = random.Random(semente)
    return [tuple(rnd.random() for _ in range(3)) for _ in range(n)] + [(i / 64,) * 3 for i in range(65)]


def maxdif(a, b):
    return max(abs(x - y) for p, q in zip(a, b) for x, y in zip(p, q))


class Matrizes(unittest.TestCase):
    def assertMatriz(self, m, ref, tol=5e-5):
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(m[i][j], ref[i][j], delta=tol, msg=f"[{i}][{j}]")

    def test_tabelas_publicadas(self):
        for chave, ref in PUBLICADAS.items():
            with self.subTest(chave=chave):
                m = E.matriz_rgb_para_xyz(chave[1]) if chave[0] == "rgb_xyz" else E.matriz_conversao(*chave[1:])
                self.assertMatriz(m, ref)

    def test_linha_y_e_a_luma_do_motor_e_do_bt2020(self):
        for prim, ref in (("bt709", PESOS_BT709), ("bt2020", LUMA_BT2020)):
            for c, r in zip(E.matriz_rgb_para_xyz(prim)[1], ref):
                self.assertAlmostEqual(c, r, delta=5e-5, msg=prim)

    def test_branco_preservado_e_ida_e_volta(self):
        # Log de câmera: o sinal 1,0 não é o branco (testes próprios em test_log.py).
        tela_e_cena = [n for n in E.ESPACOS if n not in E.LOG_CAMERA]
        for o in tela_e_cena:
            for d in tela_e_cena:
                with self.subTest(o=o, d=d):
                    for c, v in zip(E.converter((1.0, 1.0, 1.0), o, d), (1, 1, 1)):
                        self.assertAlmostEqual(c, v, delta=1e-12)
                    xs = amostras(50)
                    self.assertLess(maxdif([E.converter(E.converter(x, o, d), d, o) for x in xs], xs), 1e-12)

    def test_recusas(self):
        with self.assertRaises(E.EspacoInvalido):
            E.espaco("aces")
        with self.assertRaises(E.EspacoInvalido):
            E.espaco({"primaries": "bt709", "white": "d50", "transfer": "linear"})
        with self.assertRaises(E.EspacoInvalido):
            E.espaco({"primaries": "bt709", "white": "d65"})


class Transferencias(unittest.TestCase):
    def test_pontos_publicados(self):
        self.assertAlmostEqual(T.srgb_decodificar(0.5), 0.2140411, delta=1e-7)
        self.assertAlmostEqual(T.srgb_codificar(0.0031308), 0.04045, delta=1e-6)  # limiar do sinal
        self.assertAlmostEqual(T.bt709_codificar(0.01), 0.045, delta=1e-15)
        # Com as constantes publicadas (1,099 e 0,018) a curva tem um degrau de 2,5e-4 em L = 0,018.
        degrau = T.bt709_codificar(0.018) - 4.5 * 0.018
        self.assertAlmostEqual(degrau, 2.48e-4, delta=1e-6)
        self.assertAlmostEqual(T.bt709_codificar(1.0), 1.0, delta=1e-15)
        self.assertAlmostEqual(T.potencia_decodificar(0.5, 2.4), 0.5 ** 2.4, delta=1e-15)

    def test_ida_e_volta_e_extensao_impar(self):
        for nome, (cod, dec) in T.TRANSFERENCIAS.items():
            if nome in T.LOGS:  # curvas de câmera não são ímpares (test_log.py)
                continue
            for v in [i / 200 for i in range(-50, 301)]:
                with self.subTest(t=nome, v=v):
                    self.assertAlmostEqual(dec(cod(v)), v, delta=1e-12)
                    self.assertEqual(cod(-v), -cod(v))

    def test_monotonicas(self):
        for nome, (cod, _) in T.TRANSFERENCIAS.items():
            xs = [cod(i / 4096) for i in range(4097)]
            self.assertTrue(all(b > a for a, b in zip(xs, xs[1:])), nome)


class LutCodificada(unittest.TestCase):
    rec = R.ler(open("examples/wheat.json", "rb").read())

    def test_padrao_mantem_os_bytes_de_antes(self):
        _, dados, _ = L.exportar(self.rec, 33)
        self.assertEqual(L.sha256(dados), "sha256:f8750c4bebab8ebb6746c9af0fbda8eaf3904d33d99878b6f2608705b108eb89")

    def test_lut_srgb_segue_a_cadeia(self):
        nome, dados, man = L.exportar(self.rec, 33, entrada="srgb", saida="srgb")
        self.assertEqual(nome, "sol-de-trigo-r1-33-srgb.cube")
        self.assertEqual(man["domain"]["input"]["transfer"], "srgb")
        self.assertEqual(man["domain"]["working"]["transfer"], "linear")
        g = L.ler_cube(dados)
        f = L.cadeia(self.rec, "srgb", "srgb")
        xs = amostras(300)
        ref = [tuple(min(1, max(0, c)) for c in f(x)) for x in xs]
        self.assertLess(maxdif([L.interpolar(x, g) for x in xs], ref), 0.0011)
        # vértice exato
        self.assertLess(maxdif([g[16][16][16]], [f((0.5, 0.5, 0.5))]), 1e-10)

    def test_entrada_e_saida_diferentes(self):
        nome, _, man = L.exportar(self.rec, 17, entrada="rec709-bt1886", saida="srgb")
        self.assertEqual(nome, "sol-de-trigo-r1-17-rec709-bt1886-para-srgb.cube")
        self.assertEqual(man["domain"]["output"]["name"], "srgb")

    def test_espaco_desconhecido_recusado(self):
        with self.assertRaises(L.LutInvalida):
            L.exportar(self.rec, 17, entrada="aces")


def _zscale():
    ff = shutil.which("ffmpeg")
    if not ff:
        return None
    filtros = subprocess.run([ff, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return ff if " zscale " in filtros else None


@unittest.skipUnless(_zscale(), "FFmpeg com zscale ausente")
class ParidadeZscale(unittest.TestCase):
    """zimg (via FFmpeg zscale) é implementação independente. Float32 nos dois sentidos."""
    W = H = 32

    def rodar(self, xs, vf):
        dados = b"".join(struct.pack(f"<{len(xs)}f", *[p[k] for p in xs]) for k in (1, 2, 0))  # gbrpf32le
        out = subprocess.check_output([_zscale(), "-v", "error", "-f", "rawvideo", "-pix_fmt", "gbrpf32le", "-s",
                                       f"{self.W}x{self.H}", "-i", "-", "-vf", vf + ",format=gbrpf32le",
                                       "-f", "rawvideo", "-"], input=dados, timeout=60)
        n = len(xs)
        g, b, r = (struct.unpack_from(f"<{n}f", out, 4 * n * k) for k in range(3))
        return list(zip(r, g, b))

    def test_primarias_e_transferencias(self):
        xs = amostras(self.W * self.H - 65)
        casos = [("pin=709:p=2020:tin=linear:t=linear", "linear-bt709", "linear-bt2020", 1e-6),
                 ("pin=709:p=smpte432:tin=linear:t=linear", "linear-bt709", "linear-p3d65", 1e-6),
                 # Transferências: o zimg calcula potências por aproximação própria e o resultado varia com a
                 # CPU (4,9e-6 e 2,6e-7 numa máquina, 3,4e-5 e 3,6e-5 no runner do GitHub). 1e-4 fica abaixo
                 # de meio código de 12 bits (1,2e-4); a forma da curva já é fixada contra OCIO e tabelas.
                 ("pin=709:p=709:tin=iec61966-2-1:t=linear", "srgb", "linear-bt709", 1e-4),
                 ("pin=709:p=709:tin=709:t=linear", "rec709-bt1886", "linear-bt709", 1e-4)]
        for vf, o, d, tol in casos:
            with self.subTest(o=o, d=d):
                z = self.rodar(xs, f"zscale={vf}:rin=full:r=full")
                self.assertLess(maxdif(z, [E.converter(x, o, d) for x in xs]), tol)

    def test_zscale_trata_709_como_bt1886(self):
        """Achado: no zscale, transfer=709 lineariza pela EOTF BT.1886 (2,4), não pela inversa da OETF."""
        xs = amostras(self.W * self.H - 65)
        z = self.rodar(xs, "zscale=tin=709:t=linear:rin=full:r=full")
        self.assertGreater(maxdif(z, [E.para_linear(x, "rec709") for x in xs]), 0.05)


try:
    import PyOpenColorIO as OCIO
except ImportError:
    OCIO = None

OCIO_NOMES = {"linear-bt709": "Linear Rec.709 (sRGB)", "srgb": "sRGB Encoded Rec.709 (sRGB)",
              "rec709": "Camera Rec.709", "rec709-bt1886": "Gamma 2.4 Encoded Rec.709",
              "linear-bt2020": "Linear Rec.2020", "linear-p3d65": "Linear P3-D65",
              "display-p3": "sRGB Encoded P3-D65"}


@unittest.skipUnless(OCIO, "pip install opencolorio")
class ParidadeOCIO(unittest.TestCase):
    def test_config_de_estudio(self):
        self.assertEqual(set(OCIO_NOMES), set(E.ESPACOS) - set(E.LOG_CAMERA))
        cfg = OCIO.Config.CreateFromBuiltinConfig("studio-config-latest")
        xs = amostras()
        for nome, ocio in OCIO_NOMES.items():
            # A OETF do BT.709 publicada tem um degrau de 2,5e-4 em 0,018; o OCIO usa a curva contínua.
            tol = 3e-4 if nome == "rec709" else 3e-5
            with self.subTest(espaco=nome):
                p = cfg.getProcessor("Linear Rec.709 (sRGB)", ocio).getDefaultCPUProcessor()
                lin = [E.converter(x, nome, "linear-bt709") for x in xs]
                self.assertLess(maxdif([p.applyRGB(list(v)) for v in lin], xs), tol)


if __name__ == "__main__":
    unittest.main()
