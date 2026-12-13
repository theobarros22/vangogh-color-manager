# SPDX-License-Identifier: Apache-2.0
"""F2, clonar look: pares antes/depois (com verdade) e só referência (estimativa)."""
import random
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from vangogh import clonar as C
from vangogh import espacos as E
from vangogh import lut as L
from vangogh import receita as R
from vangogh import video as V

RAIZ = Path(__file__).resolve().parents[2]
ESP = "rec709-bt1886"


def cena(n, semente, sigma=1.6):
    """Cores lineares com luminância log-normal em torno de 0,18 e croma moderada."""
    rnd = random.Random(semente)
    out = []
    for _ in range(n):
        y = 0.18 * 2 ** rnd.gauss(0, sigma)
        h = [rnd.random() for _ in range(3)]
        m = sum(h) / 3
        out.append(tuple(max(1e-4, y * (1 + 0.8 * (v - m))) for v in h))
    return out


def quadro(cores, w=100, indice=0, quantizar=False):
    rgb = []
    for c in cores:
        s = E.de_linear(tuple(min(max(v, 0.0), 1.0) for v in c), ESP)
        if quantizar:  # 10 bits de faixa limitada, como num arquivo
            s = tuple(round(v * 876) / 876 for v in s)
        rgb.append(s)
    return {"indice": indice, "largura": w, "altura": len(cores) // w, "rgb": rgb}


def graduar(cores, rec):
    return [R.aplicar(c, rec) for c in cores]


class Pares(unittest.TestCase):
    def test_recupera_receita_exata(self):
        rec = C.documento(0.4, 1.25, 0.8)
        cs = cena(8000, 3)
        antes = [quadro(cs[:4000]), quadro(cs[4000:], indice=1)]
        depois = [quadro(graduar(cs[:4000], rec)), quadro(graduar(cs[4000:], rec), indice=1)]
        r = C.clonar_pares(C.preparar_pares(antes, depois, ESP), ESP)
        self.assertEqual(r["veredito"], "aceito")
        p = r["parametros"]
        self.assertAlmostEqual(p["ev"], 0.4, places=6)
        self.assertAlmostEqual(p["contraste"], 1.25, places=6)
        self.assertAlmostEqual(p["saturacao"], 0.8, places=6)
        self.assertLess(r["validacao"]["maximo"], 1e-6)
        self.assertEqual(r["separacao"], "quadros alternados")

    def test_um_quadro_quantizado_em_10_bits(self):
        rec = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
        cs = cena(6000, 4)
        antes, depois = [quadro(cs, quantizar=True)], [quadro(graduar(cs, rec), quantizar=True)]
        r = C.clonar_pares(C.preparar_pares(antes, depois, ESP), ESP)
        self.assertEqual((r["veredito"], r["separacao"]), ("aceito", "metades esquerda e direita"))
        p = r["parametros"]
        self.assertLess(abs(p["ev"] + 0.45), 0.01)
        self.assertLess(abs(p["contraste"] - 1.12), 0.01)
        self.assertLess(abs(p["saturacao"] - 0.97), 0.01)
        self.assertLessEqual(r["validacao"]["p95"], 1.0)  # só o arredondamento de 10 bits

    def test_balanco_de_branco_e_recusado(self):
        rec = C.documento(0.2, 1.1, 0.9)
        cs = cena(8000, 5)
        depois_c = [(c[0] * 1.12, c[1], c[2] * 0.88) for c in graduar(cs, rec)]
        r = C.clonar_pares(C.preparar_pares([quadro(cs)], [quadro(depois_c)], ESP), ESP)
        self.assertEqual(r["veredito"], "recusado")
        self.assertIsNone(r["receita"])
        self.assertIn("balanço de branco", r["motivo"])
        self.assertGreater(r["validacao"]["p95"], C.LIMITE_P95_CODIGOS)

    def test_balanco_de_branco_com_receita_v2(self):
        """Com balanco=True, um look com balanço de branco antes do contraste é recuperado em v2."""
        rec = C.documento_v2(0.2, 1.1, 0.9, 1.12, 0.88)
        cs = cena(8000, 5)
        antes = [quadro(cs[:4000]), quadro(cs[4000:], indice=1)]
        depois = [quadro(graduar(cs[:4000], rec)), quadro(graduar(cs[4000:], rec), indice=1)]
        pares = C.preparar_pares(antes, depois, ESP)
        self.assertEqual(C.clonar_pares(pares, ESP)["veredito"], "recusado")  # padrão continua v1
        r = C.clonar_pares(pares, ESP, balanco=True)
        self.assertEqual(r["veredito"], "aceito", r["motivo"])
        self.assertEqual(r["receita"]["schema"], R.ESQUEMA_V2)
        for k, v in (("ev", 0.2), ("contraste", 1.1), ("saturacao", 0.9), ("ganho_r", 1.12), ("ganho_b", 0.88)):
            self.assertAlmostEqual(r["parametros"][k], v, places=5)
        self.assertGreater(r["v1"]["validacao"]["p95"], C.LIMITE_P95_CODIGOS)

    def test_balanco_depois_do_grading_vira_aproximacao_v2(self):
        """Ganho aplicado depois da saturação não é exatamente o modelo v2; o veredito mede isso."""
        rec = C.documento(0.2, 1.1, 0.9)
        cs = cena(8000, 5)
        depois_c = [(c[0] * 1.12, c[1], c[2] * 0.88) for c in graduar(cs, rec)]
        r = C.clonar_pares(C.preparar_pares([quadro(cs)], [quadro(depois_c)], ESP), ESP, balanco=True)
        p95_v1 = r["v1"]["validacao"]["p95"] if r["veredito"] == "aceito" else r["validacao"]["p95"]
        p95_v2 = r["validacao"]["p95"] if r["veredito"] == "aceito" else r["v2"]["validacao"]["p95"]
        self.assertLess(p95_v2, p95_v1 / 2, "o balanço de branco explica a maior parte do erro")

    def test_quadros_desalinhados_sao_recusados(self):
        cs = cena(6000, 6)
        rec = C.documento(0.3, 1.2, 1.1)
        depois = graduar(cs, rec)
        depois = depois[37:] + depois[:37]  # deslocado
        r = C.clonar_pares(C.preparar_pares([quadro(cs)], [quadro(depois)], ESP), ESP)
        self.assertEqual(r["veredito"], "recusado")

    def test_cena_sem_faixa_de_luminancia_e_recusada(self):
        cs = cena(6000, 7, sigma=0.1)
        rec = C.documento(0.3, 1.2, 1.1)
        r = C.clonar_pares(C.preparar_pares([quadro(cs)], [quadro(graduar(cs, rec))], ESP), ESP)
        self.assertEqual(r["veredito"], "recusado")
        self.assertIn("stop", r["motivo"])

    def test_tamanhos_diferentes(self):
        with self.assertRaises(C.ClonagemInvalida):
            C.preparar_pares([quadro(cena(400, 1), w=100)], [quadro(cena(400, 1), w=50)], ESP)


class Referencia(unittest.TestCase):
    def test_mesma_distribuicao_recupera_aproximado(self):
        rec = C.documento(0.4, 1.25, 0.8)
        r = C.clonar_referencia([quadro(cena(8000, 5))], [quadro(graduar(cena(8000, 9), rec))], ESP)
        self.assertEqual(r["veredito"], "estimado")
        p = r["parametros"]
        self.assertLess(abs(p["ev"] - 0.4), 0.05)
        self.assertLess(abs(p["contraste"] - 1.25), 0.03)
        self.assertLess(abs(p["saturacao"] - 0.8), 0.03)

    def test_dominante_de_cor_e_apontada(self):
        rec = C.documento(0.1, 1.1, 1.0)
        ref = [(c[0] * 1.15, c[1], c[2] * 0.85) for c in graduar(cena(8000, 9), rec)]
        r = C.clonar_referencia([quadro(cena(8000, 5))], [quadro(ref)], ESP)
        self.assertEqual(r["veredito"], "parcial")
        self.assertIn("mais quente", r["motivo"])
        self.assertIsNotNone(r["receita"])  # entrega a parte que a v1 representa

    def test_referencia_identica_da_identidade(self):
        q = [quadro(cena(8000, 5))]
        p = C.clonar_referencia(q, q, ESP)["parametros"]
        self.assertLess(max(abs(p["ev"]), abs(p["contraste"] - 1), abs(p["saturacao"] - 1)), 1e-9)


def _ffmpeg_ok():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    f = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return all(f" {x} " in f for x in ("zscale", "lut3d"))


@unittest.skipUnless(_ffmpeg_ok(), "FFmpeg com zscale e lut3d ausente")
class PontaAPonta(unittest.TestCase):
    """Gradua um vídeo com a LUT Sol de trigo pelo pipeline F1 e recupera a receita dos quadros."""

    def test_clonar_sol_de_trigo_de_um_video_graduado(self):
        from tests.video import sintetico as S
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            S.gravar_444(d / "bruto.mkv", sementes=[11, 12, 13, 14])
            rec = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
            n, dados, man = L.exportar(rec, 33, entrada=ESP, saida=ESP)
            (d / n).write_bytes(dados)
            V.aplicar(d / "bruto.mkv", d / "graduado.mkv", d / n, man, codec="ffv1", pix="yuv444p10le")
            _, antes = V.quadros_rgb(d / "bruto.mkv", range(4), largura=1024)
            _, depois = V.quadros_rgb(d / "graduado.mkv", range(4), largura=1024)
        r = C.clonar_pares(C.preparar_pares(antes, depois, ESP), ESP)
        self.assertEqual(r["veredito"], "aceito", r["motivo"])
        p = r["parametros"]
        self.assertLess(abs(p["ev"] + 0.45), 0.01)
        self.assertLess(abs(p["contraste"] - 1.12), 0.01)
        self.assertLess(abs(p["saturacao"] - 0.97), 0.01)
        self.assertLessEqual(r["validacao"]["p95"], 2.0)  # 10 bits + grade 33³ (VIDEO.md: até 2 códigos)

    def test_cli_pares_em_422_prores(self):
        """CLI: material 4:2:2 com bordas (mandelbrot), graduado em ProRes; grava receita e relatório."""
        from vangogh.__main__ import main
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "mandelbrot=s=640x360:r=24",
                            "-frames:v", "24", "-vf", "format=yuv422p10le,setparams=color_primaries=bt709:"
                            "color_trc=bt709:colorspace=bt709:range=tv", "-c:v", "ffv1", str(d / "m.mkv")],
                           check=True, timeout=120)
            rec = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
            n, dados, man = L.exportar(rec, 33, entrada=ESP, saida=ESP)
            (d / n).write_bytes(dados)
            V.aplicar(d / "m.mkv", d / "g.mov", d / n, man, codec="prores")
            self.assertEqual(main(["clonar", "--antes", str(d / "m.mkv"), "--depois", str(d / "g.mov"),
                                   "-o", str(d / "look.json")]), 0)
            look = R.ler((d / "look.json").read_bytes())
            ops = {o["op"]: o for o in look["operations"]}
            self.assertLess(abs(ops["exposure"]["ev"] + 0.45), 0.01)
            self.assertLess(abs(ops["contrast"]["power"] - 1.12), 0.01)
            self.assertLess(abs(ops["saturation"]["amount"] - 0.97), 0.01)
            self.assertTrue((d / "look.json.relatorio.json").exists())
            self.assertEqual(main(["clonar", "--antes", str(d / "m.mkv"), "--depois", str(d / "g.mov"),
                                   "-o", str(d / "look.json")]), 2)  # não sobrescreve


if __name__ == "__main__":
    unittest.main()
