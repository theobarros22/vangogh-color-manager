# SPDX-License-Identifier: Apache-2.0
"""Casamento entre câmeras por carta, contra transformação de câmera conhecida.

Câmera de referência (como a Osmo Pocket 4): 10 bits 4:2:0. Câmera a casar (como a A7 III):
8 bits 4:2:0, com outra mistura de canais (sensor), outro balanço de branco e -0,23 stop.
Quadro 0: carta de calibração. Quadro 1: carta de validação com outras 24 cores, nunca vista
no ajuste. A carta está em posição e tamanho diferentes em cada câmera.
"""
import random
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from vangogh import casar as K
from vangogh import espacos as E
from vangogh import precisao as Q
from vangogh import receita as R
from vangogh import video as V

W, H = 640, 360
FUNDO = 0.18
SENSOR = ((0.92, 0.10, -0.02), (0.05, 0.88, 0.07), (0.01, -0.06, 1.05))
GANHOS = (1.10, 1.0, 0.85)
EXPOSICAO = 0.85
RET_REF = (0.08, 0.10, 0.62, 0.62)
RET_CAM = (0.35, 0.30, 0.95, 0.92)
RAIZ = Path(__file__).resolve().parents[2]


def _ffmpeg_ok():
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe")) and " zscale " in subprocess.run(
        ["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout


def cores_carta(semente):
    """6 cinzas e 18 cores em luz linear BT.709, dentro da gama nas duas câmeras."""
    rnd = random.Random(semente)
    cinzas = [(v, v, v) for v in (0.03, 0.06, 0.12, 0.2, 0.36, 0.6)]
    cores = []
    while len(cores) < 18:
        c = tuple(0.02 + 0.6 * rnd.random() for _ in range(3))
        if max(camera(c)) < 0.9 and min(camera(c)) > 0.01:
            cores.append(c)
    return cinzas + cores


def camera(lin):
    v = tuple(sum(SENSOR[i][j] * lin[j] for j in range(3)) for i in range(3))
    return tuple(EXPOSICAO * g * c for g, c in zip(GANHOS, v))


def quadro(cores, ret, bits, transformar, semente=0):
    """Planos Y, Cb, Cr 4:4:4 do quadro: fundo cinza e a carta de 6×4 dentro de `ret`.

    Ruído de sensor gaussiano de 1 código (na profundidade da câmera) em cada plano. Sem ruído, uma
    câmera de 8 bits grava cada célula com o mesmo erro de arredondamento (até 2 códigos de 10 bits
    por canal) e a média não o desfaz; com o ruído que toda câmera tem, a média da célula volta a ter
    precisão abaixo de um código.
    """
    rnd = random.Random(semente)
    topo = (1 << bits) - 1
    def codigo(lin):
        s = E.converter(transformar(lin), "linear-bt709", "rec709-bt1886")
        ycc = Q.rgb_para_ycbcr([min(1.0, max(0.0, c)) for c in s], "bt709")
        # Valor contínuo em códigos; o arredondamento acontece depois do ruído, como no sensor.
        esc = 1 << (bits - 8)
        return (16 * esc + ycc[0] * 219 * esc, 128 * esc + ycc[1] * 224 * esc, 128 * esc + ycc[2] * 224 * esc)
    fundo = codigo((FUNDO,) * 3)
    cel = [codigo(c) for c in cores]
    x0, y0, x1, y1 = ret[0] * W, ret[1] * H, ret[2] * W, ret[3] * H
    planos = ([], [], [])
    for y in range(H):
        for x in range(W):
            v = fundo
            if x0 <= x < x1 and y0 <= y < y1:
                col = int((x - x0) / (x1 - x0) * K.COLUNAS)
                lin = int((y - y0) / (y1 - y0) * K.LINHAS)
                v = cel[lin * K.COLUNAS + col]
            for p, c in zip(planos, v):
                p.append(min(topo, max(0, round(c + rnd.gauss(0, 1.0)))))
    return planos


def gravar(caminho, bits, ret, transformar):
    fmt = "yuv444p10le" if bits == 10 else "yuv444p"
    saida = "yuv420p10le" if bits == 10 else "yuv420p"
    bruto = b""
    for semente in (11, 23):
        y, cb, cr = quadro(cores_carta(semente), ret, bits, transformar, semente=semente + bits)
        tipo = "H" if bits == 10 else "B"
        bruto += struct.pack(f"<{3 * W * H}{tipo}", *(y + cb + cr))
    subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", fmt, "-s", f"{W}x{H}",
                    "-r", "24", "-i", "-", "-vf",
                    f"setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv,format={saida}",
                    "-c:v", "ffv1", str(caminho)], input=bruto, check=True, timeout=300)


class Ajuste(unittest.TestCase):
    def test_recupera_matriz_exata(self):
        cores = cores_carta(11)
        cam = [camera(c) for c in cores]
        m = K.ajustar_matriz(cam, cores)
        for c in cores_carta(23):
            for a, b in zip(K._aplicar(m, camera(c)), c):
                self.assertAlmostEqual(a, b, delta=1e-9)

    def test_plano_comum_so_ganho(self):
        rnd = random.Random(4)
        cena = [tuple(0.02 + 0.5 * rnd.random() for _ in range(3)) for _ in range(3000)]
        cod = lambda c: E.converter(c, "linear-bt709", "rec709-bt1886")  # noqa: E731
        r = K.casar_plano([cod(tuple(g * v for g, v in zip((1.2, 1.0, 0.8), c))) for c in cena],
                          [cod(c) for c in cena], "rec709-bt1886", "rec709-bt1886")
        for g, esperado in zip(r["ganhos"], (1 / 1.2, 1.0, 1 / 0.8)):
            self.assertAlmostEqual(g, esperado, delta=0.03)
        self.assertEqual(r["veredito"], "estimado")


@unittest.skipUnless(_ffmpeg_ok(), "FFmpeg com zscale ausente")
class PontaAPonta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.d = Path(cls.tmp.name)
        gravar(d / "ref.mkv", 10, RET_REF, lambda c: c)
        gravar(d / "cam.mkv", 8, RET_CAM, camera)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_carta_aceita_e_valida_em_cores_novas(self):
        e = "rec709-bt1886"
        _, ref, _ = K.amostrar_carta(self.d / "ref.mkv", 0, RET_REF)
        _, cam, _ = K.amostrar_carta(self.d / "cam.mkv", 0, RET_CAM)
        r = K.casar_carta(cam, ref, e, e)
        self.assertEqual(r["veredito"], "aceito", r)
        self.assertGreater(r["erro_antes"]["p95"], 20)
        nome, dados, man = K.exportar(r["matriz"], e, n=33, id_="a7iii-para-osmo")
        (self.d / nome).write_bytes(dados)
        saida = self.d / "cam-casada.mkv"
        V.aplicar(self.d / "cam.mkv", saida, self.d / nome, man, codec="ffv1")
        # Validação: carta do quadro 1, cores que o ajuste não viu.
        _, ref1, _ = K.amostrar_carta(self.d / "ref.mkv", 1, RET_REF)
        _, cam1, _ = K.amostrar_carta(self.d / "cam.mkv", 1, RET_CAM)
        _, cas1, _ = K.amostrar_carta(saida, 1, RET_CAM)
        antes = max(max(abs(a - b) for a, b in zip(x, y)) for x, y in zip(cam1, ref1)) * K.CODIGOS_10_BITS
        depois = sorted(max(abs(a - b) for a, b in zip(x, y)) * K.CODIGOS_10_BITS for x, y in zip(cas1, ref1))
        self.__class__.medidas = {"antes_max": antes, "depois_p95": depois[22], "depois_max": depois[-1]}
        self.assertGreater(antes, 20)
        self.assertLessEqual(depois[22], 4.0, self.medidas)

    def test_look_composto_na_mesma_lut(self):
        e = "rec709-bt1886"
        _, ref, _ = K.amostrar_carta(self.d / "ref.mkv", 0, RET_REF)
        _, cam, _ = K.amostrar_carta(self.d / "cam.mkv", 0, RET_CAM)
        m = K.casar_carta(cam, ref, e, e)["matriz"]
        wheat = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
        nome, dados, man = K.exportar(m, e, n=17, receita=wheat)
        self.assertEqual(man["recipe"]["hash"], R.hash_receita(wheat))
        self.assertEqual(man["camera_match"]["hash"], K.hash_casamento(m))
        self.assertIn("camera-match-3x3", man["transform"]["operations"])


if __name__ == "__main__":
    unittest.main()
