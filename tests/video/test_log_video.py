# SPDX-License-Identifier: Apache-2.0
"""F3: vídeo em log de câmera (declarado) -> LUT do VanGogh -> Rec.709, medido contra a fórmula."""
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from vangogh import espacos as E
from vangogh import lut as L
from vangogh import precisao as Q
from vangogh import receita as R
from vangogh import video as V

RAIZ = Path(__file__).resolve().parents[2]
W, H = 512, 4


def _ffmpeg_ok():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    f = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return all(f" {x} " in f for x in ("zscale", "lut3d"))


def cena_log(espaco, semente=5):
    """Cores de cena lineares (gama da câmera) de -4 a +6 stops em torno de 18 %, codificadas em log."""
    rnd = random.Random(semente)
    cod = E.de_linear
    px = []
    for i in range(W * H):
        y = 0.18 * 2 ** (-4 + 10 * (i % W) / (W - 1))
        c = tuple(max(0.0, y * (1 + 0.5 * (rnd.random() - 0.5))) for _ in range(3)) if i >= W else (y, y, y)
        px.append(cod(c, espaco))
    return px


def gravar(caminho, px):
    ycc = [Q.rgb_para_ycbcr(p, "bt709") for p in px]
    y = [Q.quantizar(a, 10, "limited", "luma") for a, _, _ in ycc]
    cb = [Q.quantizar(b, 10, "limited", "chroma") for _, b, _ in ycc]
    cr = [Q.quantizar(c, 10, "limited", "chroma") for _, _, c in ycc]
    bruto = struct.pack(f"<{3 * W * H}H", *(y + cb + cr)) * 2
    # Sem etiqueta de transferência: log de câmera precisa ser declarado.
    subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "yuv444p10le",
                    "-s", f"{W}x{H}", "-r", "24", "-i", "-", "-vf", "setparams=colorspace=bt709:range=tv",
                    "-c:v", "ffv1", str(caminho)], input=bruto, check=True, timeout=120)


def ler_rgb(caminho):
    raw = subprocess.check_output([V.ferramenta("ffmpeg"), "-v", "error", "-i", str(caminho), "-frames:v", "1",
                                   "-f", "rawvideo", "-pix_fmt", "yuv444p10le", "-"], timeout=120)
    v = struct.unpack(f"<{3 * W * H}H", raw[:6 * W * H])
    n = W * H
    return [Q.ycbcr_para_rgb((Q.dequantizar(v[i], 10, "limited", "luma"),
                              Q.dequantizar(v[n + i], 10, "limited", "chroma"),
                              Q.dequantizar(v[2 * n + i], 10, "limited", "chroma")), "bt709") for i in range(n)]


@unittest.skipUnless(_ffmpeg_ok(), "FFmpeg com zscale e lut3d ausente")
class LogParaRec709(unittest.TestCase):
    def medir(self, espaco, n, politica):
        rec = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            px = cena_log(espaco)
            gravar(d / "camera.mkv", px)
            with self.assertRaisesRegex(V.VideoInvalido, "declare"):
                V.sinal(V.sondar(d / "camera.mkv"))
            nome, dados, man = L.exportar(rec, n, politica=politica, entrada=espaco, saida="rec709-bt1886")
            (d / nome).write_bytes(dados)
            r = V.aplicar(d / "camera.mkv", d / "rec709.mkv", d / nome, man, codec="ffv1", pix="yuv444p10le",
                          declarado={"espaco": espaco})
            self.assertEqual(r["sinal_saida"]["espaco"], "rec709-bt1886")
            self.assertEqual(V.sondar(d / "rec709.mkv")["transferencia"], "bt709")
            out, ent = ler_rgb(d / "rec709.mkv"), ler_rgb(d / "camera.mkv")
        # Referência: a cadeia exata a partir do sinal que foi de fato gravado em 10 bits.
        f = L.cadeia(rec, espaco, "rec709-bt1886", suave=politica == "suave")
        erros = sorted(max(abs(a - min(1.0, max(0.0, b))) for a, b in zip(o, f(e))) * 876 for o, e in zip(out, ent))
        neutros = out[:W]
        return erros, neutros

    def test_log_para_rec709_65_suave(self):
        """Caminho recomendado para log: 65³ com ombro. p99 ≤ 5 e máximo ≤ 12 códigos (docs/LOG.md)."""
        for espaco in ("arri-logc3-awg3", "sony-slog3-sgamut3cine", "panasonic-vlog-vgamut"):
            with self.subTest(espaco=espaco):
                e, neutros = self.medir(espaco, 65, "suave")
                self.assertLessEqual(e[int(.99 * len(e))], 5)
                self.assertLessEqual(e[-1], 12)
                # Rampa neutra da câmera continua neutra na tela.
                self.assertTrue(all(abs(p[0] - p[1]) < 3 / 876 and abs(p[2] - p[1]) < 3 / 876 for p in neutros))

    def test_recorte_duro_erra_mais_perto_do_branco(self):
        """Achado: recortar em 1,0 cria uma quina que a grade interpola mal (33³: dezenas de códigos)."""
        e33, _ = self.medir("arri-logc3-awg3", 33, "recortar")
        e65s, _ = self.medir("arri-logc3-awg3", 65, "suave")
        self.assertGreater(e33[-1], 20)
        self.assertLess(e65s[-1], e33[-1] / 3)

if __name__ == "__main__":
    unittest.main()
