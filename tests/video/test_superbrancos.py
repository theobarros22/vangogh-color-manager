# SPDX-License-Identifier: Apache-2.0
"""Superbrancos (docs/CAMERAS.md, lacuna 9): Sony Rec.709 grava Y 236-255 em faixa limitada.

LUT 0..1 corta tudo isso em 235; LUT de domínio 1,1 preserva (recortar) ou comprime sem
achatar (suave). Medido no FFmpeg com vídeo sintético de 8 bits, como o das câmeras.
"""
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from vangogh import lut as L
from vangogh import receita as R
from vangogh import video as V

RAIZ = Path(__file__).resolve().parents[2]
W, H = 256, 8
ENTRADA = [180 + (i * 76) // W for i in range(W)]  # Y 180..255, cinza (Cb = Cr = 128)


def _ffmpeg_ok():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    f = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return all(f" {x} " in f for x in ("zscale", "lut3d"))


def identidade():
    return R.ler((RAIZ / "examples" / "identity.json").read_bytes())


class Lut(unittest.TestCase):
    def test_dominio_no_cube_e_manifesto(self):
        nome, dados, man = L.exportar(identidade(), 33, entrada="rec709-bt1886", saida="rec709-bt1886",
                                      superbrancos=True)
        self.assertTrue(nome.endswith("-sb.cube"))
        self.assertIn(b"DOMAIN_MAX 1.1 1.1 1.1\n", dados)
        self.assertEqual(man["domain"]["numeric_range"], [0.0, 1.1])
        grade, dom = L.ler_cube_dominio(dados)
        self.assertEqual(dom, 1.1)
        for x in (0.0, 0.5, 1.0, 1.05, 1.0913):
            self.assertAlmostEqual(L.interpolar((x, x, x), grade, dominio=dom)[0], x, delta=1e-9)
        L.validar_par(man, dados)
        outro = L.exportar(identidade(), 33, entrada="rec709-bt1886", saida="rec709-bt1886")[1]
        with self.assertRaises(L.LutInvalida):
            L.validar_par(man, outro)

    def test_padrao_inalterado(self):
        _, dados, man = L.exportar(identidade(), 17, entrada="rec709-bt1886", saida="rec709-bt1886")
        self.assertIn(b"DOMAIN_MAX 1 1 1\n", dados)
        self.assertNotIn("superwhites", man)

    def test_recusas(self):
        with self.assertRaises(L.LutInvalida):
            L.exportar(identidade(), 17, superbrancos=True)  # linear não tem superbranco
        ruim = L.exportar(identidade(), 2, entrada="srgb", saida="srgb")[1].replace(b"DOMAIN_MAX 1 1 1",
                                                                                     b"DOMAIN_MAX 1.2 1.2 1.2")
        with self.assertRaises(L.LutInvalida):
            L.ler_cube(ruim)

    def test_suave_comprime_sem_achatar(self):
        _, dados, _ = L.exportar(identidade(), 65, "suave", entrada="rec709-bt1886", saida="rec709-bt1886",
                                 superbrancos=True)
        grade, dom = L.ler_cube_dominio(dados)
        ys = [L.interpolar((x, x, x), grade, dominio=dom)[0] for x in [0.9 + 0.19 * i / 50 for i in range(51)]]
        self.assertTrue(all(b > a for a, b in zip(ys, ys[1:])), "monotônica estrita")
        self.assertLess(ys[-1], 1.0)


def gravar_8bits(caminho):
    y = bytes(ENTRADA) * H
    c = bytes([128] * (W // 2)) * H
    subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv422p",
                    "-s", f"{W}x{H}", "-r", "24", "-i", "-", "-vf",
                    "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv",
                    "-c:v", "ffv1", str(caminho)], input=(y + c + c) * 2, check=True, timeout=120)


def luma10(caminho):
    raw = subprocess.check_output([V.ferramenta("ffmpeg"), "-v", "error", "-i", str(caminho), "-frames:v", "1",
                                   "-f", "rawvideo", "-pix_fmt", "yuv444p10le", "-"], timeout=120)
    return struct.unpack(f"<{W}H", raw[:2 * W])


@unittest.skipUnless(_ffmpeg_ok(), "FFmpeg com zscale e lut3d ausente")
class Video(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        gravar_8bits(cls.d / "sony.mkv")
        cls.saidas = {}
        for rotulo, pol, sb in (("corta", "recortar", False), ("preserva", "recortar", True),
                                ("suave", "suave", True)):
            nome, dados, man = L.exportar(identidade(), 33, pol, entrada="rec709-bt1886",
                                          saida="rec709-bt1886", superbrancos=sb)
            pasta = cls.d / rotulo
            pasta.mkdir()
            (pasta / nome).write_bytes(dados)
            saida = pasta / "saida.mkv"
            cls.man = V.aplicar(cls.d / "sony.mkv", saida, pasta / nome, man, codec="ffv1")
            cls.saidas[rotulo] = (luma10(saida), cls.man)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_lut_padrao_corta_em_235(self):
        y, man = self.saidas["corta"]
        acima = [v for e, v in zip(ENTRADA, y) if e > 235]
        self.assertEqual(max(acima), 940)
        self.assertEqual(len(set(acima)), 1, "todos os superbrancos viram um nível")
        self.assertEqual(man["superbrancos"], "cortados em 1 pela LUT 0..1")

    def test_dominio_estendido_preserva(self):
        y, man = self.saidas["preserva"]
        erro = max(abs(v - 4 * e) for e, v in zip(ENTRADA, y))
        self.assertLessEqual(erro, 1, "identidade em 8 bits -> 10 bits: Y·4 ± 1 código, superbrancos inclusos")
        self.assertEqual(len({v for e, v in zip(ENTRADA, y) if e > 235}), len({e for e in ENTRADA if e > 235}))
        self.assertEqual(man["superbrancos"], "preservados (LUT 0..1,1)")

    def test_suave_leva_ao_branco_legal_sem_achatar(self):
        y, _ = self.saidas["suave"]
        acima = [v for e, v in zip(ENTRADA, y) if e > 235]
        self.assertLessEqual(max(y), 940)
        self.assertGreaterEqual(len(set(acima)), 15, "os 20 níveis acima de 235 continuam distintos")
        self.assertTrue(all(b >= a for a, b in zip(y, y[1:])), "monotônica")


if __name__ == "__main__":
    unittest.main()
