# SPDX-License-Identifier: Apache-2.0
"""F3, log de câmera: curvas e gamas contra valores publicados pelos fabricantes e contra OpenColorIO."""
import random
import unittest

from vangogh import espacos as E
from vangogh import lut as L
from vangogh import receita as R
from vangogh import transferencia as T

# Cinza 18 % no sinal (código/1023), como publicado por cada fabricante.
CINZA_18 = {
    "arri-logc3": 0.391007,          # ARRI, LogC EI 800: 400 de 1023 em 10 bits
    "arri-logc4": 0.278396,          # ARRI LogC4: cinza médio ≈ 0,2784
    "sony-slog3": 420 / 1023,        # Sony: 18 % -> 420 em 10 bits
    "panasonic-vlog": 0.423311,      # Panasonic V-Log: 18 % -> 433 em 10 bits
    "red-log3g10": 1 / 3,            # RED Log3G10: 18 % -> 1/3
    "davinci-intermediate": 0.336043,  # Blackmagic: 18 % -> 0,336
    "sony-slog2": 0.3395325,         # Sony S-Log2: 18 % -> 347 em 10 bits (32 % IRE)
    "dji-dlog": 0.3987646,           # DJI D-Log (X9): 18 % -> 408 em 10 bits
}

# Matrizes RGB -> XYZ publicadas pelos fabricantes (as nossas são derivadas das primárias).
RGB_XYZ_PUBLICADAS = {
    "arri-awg3": ((0.638008, 0.214704, 0.097744), (0.291954, 0.823841, -0.115795), (0.002798, -0.067034, 1.153294)),
    "arri-awg4": ((0.704858320407232, 0.129760295170463, 0.115837311473976),
                  (0.254524176404027, 0.781477732712002, -0.036001909116029), (0, 0, 1.089057750759878)),
    "sony-sgamut3": ((0.7064827132, 0.1288010498, 0.1151721641), (0.2709796708, 0.7866064112, -0.0575860820),
                     (-0.0096778454, 0.0046000375, 1.0941355587)),
    "sony-sgamut3cine": ((0.5990839208, 0.2489255161, 0.1024464902), (0.2150758201, 0.8850685017, -0.1001443219),
                         (-0.0320658495, -0.0276583907, 1.1487819910)),
    # S-Gamut: mesma matriz do S-Gamut3 (Sony, Technical Summary S-Gamut3, nota sobre S-Gamut).
    "sony-sgamut": ((0.7064827132, 0.1288010498, 0.1151721641), (0.2709796708, 0.7866064112, -0.0575860820),
                    (-0.0096778454, 0.0046000375, 1.0941355587)),
    "davinci-wg": ((0.70062239, 0.14877482, 0.10105872), (0.27411851, 0.87363190, -0.14775041),
                   (-0.09896291, -0.13789533, 1.32591599)),
}


class Curvas(unittest.TestCase):
    def test_cinza_publicado(self):
        for nome, ref in CINZA_18.items():
            with self.subTest(curva=nome):
                cod, dec = T.LOGS[nome]
                self.assertAlmostEqual(cod(0.18), ref, delta=1e-6)
                self.assertAlmostEqual(dec(ref), 0.18, delta=2e-6)

    def test_ida_e_volta_continua_e_monotonica(self):
        for nome, (cod, dec) in T.LOGS.items():
            with self.subTest(curva=nome):
                xs = sorted({-0.02 + i * 1e-4 for i in range(400)} | {2 ** (k / 16) for k in range(-80, 100)})
                ys = [cod(x) for x in xs]
                self.assertTrue(all(b > a for a, b in zip(ys, ys[1:])))
                # V-Log publicado: o limiar de decodificação (0,181) fica 5,6e-8 acima do valor do trecho
                # log no corte (0,1809999...); sinais nesse intervalo voltam pelo trecho linear.
                tol = 1e-7 if nome == "panasonic-vlog" else 1e-12
                self.assertLess(max(abs(dec(y) - x) / max(1.0, abs(x)) for x, y in zip(xs, ys)), tol)
                # Continuidade no corte: com passo constante em x, a inclinação nunca sobe mais que 1 %
                # (o trecho linear é constante e o log só diminui); um degrau no corte apareceria aqui.
                ini = [y for x, y in zip(xs, ys) if x < 0.02]
                passos = [b - a for a, b in zip(ini, ini[1:])]
                self.assertTrue(all(q <= p * 1.01 for p, q in zip(passos, passos[1:])))


class Gamas(unittest.TestCase):
    def test_matrizes_publicadas(self):
        for prim, ref in RGB_XYZ_PUBLICADAS.items():
            with self.subTest(gama=prim):
                m = E.matriz_rgb_para_xyz(prim)
                self.assertLess(max(abs(m[i][j] - ref[i][j]) for i in range(3) for j in range(3)), 1e-6)

    def test_neutro_continua_neutro(self):
        for nome in E.LOG_CAMERA:
            with self.subTest(espaco=nome):
                cod = T.LOGS[E.ESPACOS[nome]["transfer"]][0]
                v = cod(0.18)
                for c in E.converter((v, v, v), nome, "linear-bt709"):
                    self.assertAlmostEqual(c, 0.18, delta=1e-9)


class LutLog(unittest.TestCase):
    def test_lut_log_para_rec709(self):
        with open("examples/identity.json", "rb") as f:
            rec = R.ler(f.read())
        for nome in E.LOG_CAMERA:
            with self.subTest(espaco=nome):
                _, dados, man = L.exportar(rec, 33, entrada=nome, saida="rec709-bt1886")
                self.assertEqual(man["domain"]["input"]["name"], nome)
                self.assertEqual(man["domain"]["output"]["name"], "rec709-bt1886")
                # O cinza 18 % da câmera sai como 0,18 de tela BT.1886 (identidade técnica).
                v = T.LOGS[E.ESPACOS[nome]["transfer"]][0](0.18)
                esperado = E.converter((v, v, v), nome, "rec709-bt1886")
                self.assertAlmostEqual(esperado[0], 0.18 ** (1 / 2.4), delta=1e-9)
                self.assertGreater(man["transform"]["clipped_grid_points"], 0)  # altas luzes acima do branco


try:
    import PyOpenColorIO as OCIO
except ImportError:
    OCIO = None

OCIO_LOG = {"arri-logc3-awg3": ("ARRI LogC3 (EI800)", "Linear ARRI Wide Gamut 3"),
            "arri-logc4-awg4": ("ARRI LogC4", "Linear ARRI Wide Gamut 4"),
            "sony-slog3-sgamut3": ("S-Log3 S-Gamut3", "Linear S-Gamut3"),
            "sony-slog3-sgamut3cine": ("S-Log3 S-Gamut3.Cine", "Linear S-Gamut3.Cine"),
            "panasonic-vlog-vgamut": ("V-Log V-Gamut", "Linear V-Gamut"),
            "red-log3g10-rwg": ("Log3G10 REDWideGamutRGB", "Linear REDWideGamutRGB"),
            "davinci-intermediate-dwg": ("DaVinci Intermediate WideGamut", "Linear DaVinci WideGamut")}


try:
    import colour
    import numpy
except ImportError:
    colour = None

COLOUR_LOG = {"sony-slog2-sgamut": ("log_encoding_SLog2", "S-Gamut"),
              "dji-dlog-dgamut": ("log_encoding_DJIDLog", "DJI D-Gamut")}


@unittest.skipUnless(colour, "pip install colour-science")
class ParidadeColour(unittest.TestCase):
    def test_curvas(self):
        xs = [-0.02 + i * 1e-4 for i in range(700)] + [0.05 * 1.02 ** k for k in range(330)]
        for nome, (func, _) in COLOUR_LOG.items():
            with self.subTest(espaco=nome):
                ref = getattr(colour.models, func)(numpy.array(xs))
                cod = T.LOGS[E.ESPACOS[nome]["transfer"]][0]
                self.assertLess(max(abs(cod(x) - float(r)) for x, r in zip(xs, ref)), 1e-12)

    def test_gamas(self):
        for nome, (_, gama) in COLOUR_LOG.items():
            with self.subTest(espaco=nome):
                ref = colour.RGB_COLOURSPACES[gama].matrix_RGB_to_XYZ
                m = E.matriz_rgb_para_xyz(E.ESPACOS[nome]["primaries"])
                # A DJI publica a matriz do D-Gamut com 4 casas; a nossa, derivada das primárias, difere
                # 1,8e-4 (arredondamento). S-Gamut sai das primárias nos dois lados.
                tol = 2e-4 if nome == "dji-dlog-dgamut" else 1e-9
                self.assertLess(max(abs(m[i][j] - ref[i][j]) for i in range(3) for j in range(3)), tol)


@unittest.skipUnless(OCIO, "pip install opencolorio")
class ParidadeOCIO(unittest.TestCase):
    cfg = OCIO.Config.CreateFromBuiltinConfig("studio-config-latest") if OCIO else None
    xs = None

    @classmethod
    def setUpClass(cls):
        rnd = random.Random(3)
        cls.xs = [tuple(rnd.random() for _ in range(3)) for _ in range(1000)] + [(i / 64,) * 3 for i in range(65)]

    def test_cobre_todos(self):
        # S-Log2 e D-Log não existem na configuração do OCIO 2.6: conferidos com colour-science.
        self.assertEqual(set(OCIO_LOG) | set(COLOUR_LOG), set(E.LOG_CAMERA))

    def test_curvas(self):
        """Sinal -> linear na gama da câmera: só a curva. OCIO calcula em float32."""
        for nome, (log, lin) in OCIO_LOG.items():
            with self.subTest(espaco=nome):
                p = self.cfg.getProcessor(log, lin).getDefaultCPUProcessor()
                err = max(abs(a - b) / max(1.0, abs(b)) for x in self.xs
                          for a, b in zip(E.para_linear(x, nome), p.applyRGB(list(x))))
                self.assertLess(err, 2e-5)

    def test_gamas(self):
        """Gama da câmera -> BT.709 linear. A configuração do OCIO passa por ACES2065-1; os fabricantes
        publicaram as matrizes para ACES com CAT02 (ARRI, Sony, Blackmagic), e o OCIO volta para D65 com
        Bradford, o que deixa até 0,007 de diferença. V-Gamut e REDWideGamut usam Bradford e batem exato."""
        for nome, (_, lin) in OCIO_LOG.items():
            with self.subTest(espaco=nome):
                p = self.cfg.getProcessor(lin, "Linear Rec.709 (sRGB)").getDefaultCPUProcessor()
                m = E.matriz_conversao({**E.ESPACOS[nome], "transfer": "linear"}, "linear-bt709")
                err = max(abs(p.applyRGB([float(k == j) for k in range(3)])[i] - m[i][j])
                          for i in range(3) for j in range(3))
                tol = 1e-6 if nome in ("panasonic-vlog-vgamut", "red-log3g10-rwg") else 7e-3
                self.assertLess(err, tol)


if __name__ == "__main__":
    unittest.main()
