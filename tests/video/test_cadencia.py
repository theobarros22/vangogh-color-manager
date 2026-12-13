# SPDX-License-Identifier: Apache-2.0
"""Cadência 29,97/59,94 -> 23,976 contra verdade sintética.

Uma fonte de 119,88p (testsrc2, com objetos em movimento) gera os clipes de 29,97p (1 em 4)
e 59,94p (1 em 2) e a verdade de 23,976p em tempo real (1 em 5). Assim dá para medir o erro de
cada modo contra o quadro que uma câmera de 23,976p teria gravado.
"""
import re
import shutil
import subprocess
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from vangogh import cadencia as C
from vangogh import video as V

W, H, SEG = 320, 180, 2


def _ffmpeg_ok():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    f = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    e = subprocess.run(["ffmpeg", "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    return " minterpolate " in f and "libx264" in e


def _ff(*a):
    subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-y", *a], check=True, timeout=600)


def hashes(arquivo):
    out = subprocess.check_output([V.ferramenta("ffmpeg"), "-v", "error", "-i", str(arquivo), "-map", "0:v:0", "-f", "framemd5", "-"],
                                  timeout=600).decode()
    return [linha.split(",")[-1].strip() for linha in out.splitlines() if linha and not linha.startswith("#")]


def duracoes(arquivo):
    out = subprocess.check_output([V.ferramenta("ffprobe"), "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "packet=duration_time", "-of", "csv=p=0", str(arquivo)], timeout=120).decode()
    return [float(x) for x in out.split()]


def psnr(a, b, quadros):
    p = subprocess.run([V.ferramenta("ffmpeg"), "-v", "info", "-i", str(a), "-i", str(b), "-frames:v", str(quadros),
                        "-lavfi", "[0:v]format=yuv420p[x];[1:v]format=yuv420p[y];[x][y]psnr", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=600)
    return float(re.search(r"average:([\d.]+|inf)", p.stderr).group(1))


class Recomendar(unittest.TestCase):
    def test_regras(self):
        self.assertEqual(C.recomendar("60000/1001")[0], "conformar")
        self.assertEqual(C.recomendar("30000/1001")[0], "interpolar")
        self.assertIsNone(C.recomendar("24000/1001")[0])
        self.assertIsNone(C.recomendar("15/1")[0])

    def test_atempo(self):
        self.assertEqual(C._atempo(0.8), "atempo=0.8")
        self.assertEqual(C._atempo(0.4), "atempo=0.5,atempo=0.8")


@unittest.skipUnless(_ffmpeg_ok(), "FFmpeg com libx264 e minterpolate ausente")
class Modos(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.d = Path(cls.tmp.name)
        _ff("-f", "lavfi", "-i", f"testsrc2=s={W}x{H}:r=120000/1001", "-t", str(SEG + 1), "-c:v", "ffv1", d / "f120.mkv")
        for nome, passo, r in (("c30.mp4", 4, "30000/1001"), ("c60.mp4", 2, "60000/1001"), ("v24.mkv", 5, "24000/1001")):
            cod = ["-c:v", "ffv1"] if nome.endswith(".mkv") else ["-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p"]
            # Etiquetas pelo setparams: no FFmpeg 8.1 as opções de saída não chegam ao libx264.
            _ff("-i", d / "f120.mkv", "-vf", f"select='not(mod(n\\,{passo}))',setpts=N/({r})/TB,"
                "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv", "-r", r,
                "-t", str(SEG), *cod, d / nome)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_conformar_copia_quadros_identicos(self):
        for nome, vel in (("c30.mp4", 0.8), ("c60.mp4", 0.4)):
            with self.subTest(clipe=nome):
                saida = self.d / f"conf-{nome}"
                man = C.conformar(self.d / nome, saida, "conformar")
                perdidos = man["quadros_iniciais_perdidos"]
                self.assertEqual(hashes(saida), hashes(self.d / nome)[perdidos:])
                self.assertEqual(man["saida"]["quadros"], len(hashes(saida)))
                info = V.sondar(saida)
                self.assertEqual(info["fps"], "24000/1001")
                self.assertEqual(info["primarias"], "bt709")
                self.assertTrue(all(abs(x - 1001 / 24000) < 1e-6 for x in duracoes(saida)))
                self.assertAlmostEqual(man["velocidade"], vel, places=6)
                self.assertEqual(man["codec"], "h264 (cópia)")
                with self.assertRaises(C.CadenciaInvalida):
                    C.conformar(self.d / nome, saida, "conformar")  # nunca sobrescreve

    def test_tempo_real_contra_verdade(self):
        """Descartar e interpolar mantêm a velocidade; a interpolação chega mais perto da verdade."""
        r = {}
        for modo in ("descartar", "interpolar"):
            saida = self.d / f"{modo}.mkv"
            man = C.conformar(self.d / "c30.mp4", saida, modo, codec="ffv1")
            n = V.sondar(saida)["quadros"]
            self.assertEqual(V.sondar(saida)["fps"], "24000/1001")
            self.assertLessEqual(abs(n - round(SEG * 24000 / 1001)), 1)
            self.assertEqual(man["velocidade"], 1.0)
            r[modo] = psnr(saida, self.d / "v24.mkv", 40)
        self.__class__.medidas = r
        self.assertGreater(r["interpolar"], r["descartar"], r)

    def test_recusa_aumentar_cadencia(self):
        with self.assertRaises(C.CadenciaInvalida):
            C.conformar(self.d / "v24.mkv", self.d / "x.mkv", "conformar", alvo=Fraction(30000, 1001), codec="ffv1")


if __name__ == "__main__":
    unittest.main()
