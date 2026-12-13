# SPDX-License-Identifier: Apache-2.0
"""Pipeline de vídeo: sondagem, sinal, LUT em 10 bits, aplicação dupla, planos. Requer FFmpeg com zscale e scdet."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from vangogh import lut as L
from vangogh import precisao as Q
from vangogh import receita as R
from vangogh import video as V

from . import sintetico as S

RAIZ = Path(__file__).resolve().parents[2]


def _ffmpeg_ok():
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return False
    f = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return all(f" {x} " in f for x in ("zscale", "scdet", "lut3d"))


def receita(nome):
    return R.ler((RAIZ / "examples" / f"{nome}.json").read_bytes())


def referencia(rec):
    f = L.cadeia(rec, "rec709-bt1886", "rec709-bt1886")

    def ref(y, cb, cr):
        ycc = (Q.dequantizar(y, 10, "limited", "luma"), Q.dequantizar(cb, 10, "limited", "chroma"),
               Q.dequantizar(cr, 10, "limited", "chroma"))
        rgb = [min(1, max(0, c)) for c in Q.ycbcr_para_rgb(ycc, "bt709")]
        yy, b, r = Q.rgb_para_ycbcr([min(1, max(0, c)) for c in f(rgb)], "bt709")
        return (Q.quantizar(yy, 10, "limited", "luma"), Q.quantizar(b, 10, "limited", "chroma"),
                Q.quantizar(r, 10, "limited", "chroma"))
    return ref


class Sinal(unittest.TestCase):
    def test_etiquetas_e_declaracao(self):
        info = {"primarias": "bt709", "transferencia": "bt709", "faixa": "limited", "matriz": "bt709"}
        self.assertEqual(V.sinal(info), {"espaco": "rec709-bt1886", "faixa": "limited", "matriz": "bt709"})
        sem = {"primarias": None, "transferencia": None, "faixa": None, "matriz": None}
        with self.assertRaises(V.VideoInvalido):
            V.sinal(sem)
        self.assertEqual(V.sinal(sem, {"espaco": "rec709-bt1886", "faixa": "limited", "matriz": "bt709"})["espaco"],
                         "rec709-bt1886")

    def test_recusa_hdr_e_2020(self):
        for prim, trc in (("bt2020", "smpte2084"), ("bt2020", "arib-std-b67"), ("bt2020", "bt2020-10")):
            with self.assertRaises(V.VideoInvalido):
                V.sinal({"primarias": prim, "transferencia": trc, "faixa": "limited", "matriz": "bt2020nc"})


class Cortes(unittest.TestCase):
    def test_pico_isolado_e_eco(self):
        p = [0.0] * 40
        p[10], p[11] = 50.0, 11.0      # corte com eco no quadro seguinte
        p[25] = 8.0                    # corte fraco entre planos quietos
        self.assertEqual(V.detectar_cortes(p), [10, 25])

    def test_movimento_constante_nao_e_corte(self):
        p = [6.0 + (i % 3) for i in range(60)]
        self.assertEqual(V.detectar_cortes(p), [])


@unittest.skipUnless(_ffmpeg_ok(), "FFmpeg com zscale, scdet e lut3d ausente")
class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.d = Path(cls.tmp.name)
        cls.y, cls.cb, cls.cr = S.gravar_444(cls.d / "rampa.mkv")
        cls.luts = {}
        for nome in ("identity", "wheat"):
            n, dados, man = L.exportar(receita(nome), 33, entrada="rec709-bt1886", saida="rec709-bt1886")
            (cls.d / n).write_bytes(dados)
            cls.luts[nome] = (cls.d / n, man)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def render(self, nome, saida, **kw):
        cube, man = self.luts[nome]
        return V.aplicar(self.d / "rampa.mkv", self.d / saida, cube, man, codec="ffv1", pix="yuv444p10le", **kw)

    def test_sondagem(self):
        info = V.sondar(self.d / "rampa.mkv")
        self.assertEqual((info["bits"], info["faixa"], info["primarias"], info["quadros"]), (10, "limited", "bt709", 3))

    def test_identidade_exata_em_10_bits(self):
        self.render("identity", "id.mkv")
        y, cb, cr = S.ler_444(self.d / "id.mkv")
        self.assertEqual((y, cb, cr), (self.y, self.cb, self.cr))
        self.assertEqual(len(set(y[64:941])), 877)

    def test_lut_inversora_sem_desvio_do_branco(self):
        """RE-02: com zscale, inverter a rampa dá 1004 − Y exato (o swscale desviaria +3)."""
        cube = self.d / "inv.cube"
        cube.write_text("LUT_3D_SIZE 2\n" + "".join(f"{1 - i % 2} {1 - i // 2 % 2} {1 - i // 4}\n" for i in range(8)))
        sig = {"espaco": "rec709-bt1886", "faixa": "limited", "matriz": "bt709"}
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(self.d / "rampa.mkv"), "-vf",
                        V.filtro_lut(sig, cube, pix_saida="yuv444p10le"), "-c:v", "ffv1", str(self.d / "inv.mkv")],
                       check=True, timeout=120)
        y = S.ler_444(self.d / "inv.mkv")[0]
        self.assertEqual(max(abs(y[x] - (1004 - self.y[x])) for x in range(64, 941)), 0)

    def test_sol_de_trigo_igual_a_referencia(self):
        man = self.render("wheat", "trigo.mkv")
        y, cb, cr = S.ler_444(self.d / "trigo.mkv")
        ref = referencia(receita("wheat"))
        pior = 0
        for i in range(len(y)):
            e = ref(self.y[i], self.cb[i], self.cr[i])
            pior = max(pior, *(abs(a - b) for a, b in zip((y[i], cb[i], cr[i]), e)))
        self.assertLessEqual(pior, 2)  # interpolação da grade 33³ (docs/VIDEO.md)
        rampa_ref = [ref(v, 512, 512)[0] for v in range(64, 941)]
        self.assertLessEqual(max(abs(a - b) for a, b in zip(y[64:941], rampa_ref)), 1)
        self.assertEqual(len(set(y[64:941])), len(set(rampa_ref)))
        lado = json.loads((self.d / "trigo.mkv.vangogh.json").read_text("utf-8"))
        self.assertEqual(lado["receitas_aplicadas"], [man["receita"]["hash"]])

    def test_aplicacao_dupla_recusada(self):
        self.render("wheat", "uma.mkv")
        cube, man = self.luts["wheat"]
        self.assertIn(man["recipe"]["hash"], V.sondar(self.d / "uma.mkv")["vangogh"][0])
        with self.assertRaisesRegex(V.VideoInvalido, "aplicação dupla"):
            V.aplicar(self.d / "uma.mkv", self.d / "duas.mkv", cube, man, codec="ffv1")
        # Mesmo sem o manifesto ao lado, a etiqueta no contêiner basta.
        (self.d / "uma.mkv.vangogh.json").unlink()
        with self.assertRaisesRegex(V.VideoInvalido, "aplicação dupla"):
            V.aplicar(self.d / "uma.mkv", self.d / "duas.mkv", cube, man, codec="ffv1")
        self.assertFalse((self.d / "duas.mkv").exists())

    def test_dominio_errado_e_sobrescrita_recusados(self):
        n, dados, man = L.exportar(receita("wheat"), 17)  # LUT em luz linear
        (self.d / n).write_bytes(dados)
        with self.assertRaisesRegex(V.VideoInvalido, "rec709-bt1886"):
            V.aplicar(self.d / "rampa.mkv", self.d / "x.mkv", self.d / n, man, codec="ffv1")
        (self.d / "existe.mkv").write_bytes(b"meu")
        with self.assertRaisesRegex(V.VideoInvalido, "sobrescreve"):
            self.render("wheat", "existe.mkv")
        self.assertEqual((self.d / "existe.mkv").read_bytes(), b"meu")

    def test_falha_do_ffmpeg_nao_deixa_parcial(self):
        with self.assertRaises(V.VideoInvalido):
            self.render("identity", "falha.mkv", ffmpeg_extra=["-frames:v", "abc"])
        self.assertEqual([p.name for p in self.d.glob(".falha*")], [])
        self.assertFalse((self.d / "falha.mkv").exists())

    def test_caminho_com_dois_pontos_e_separadores(self):
        """Windows: 'L:/...' tem ':' no caminho da LUT; no Linux, o mesmo com pasta 'a:b,c;[d]'."""
        self.assertEqual(V.caminho_filtro("L:\\lab\\x.cube"), "L\\:/lab/x.cube")
        with self.assertRaisesRegex(V.VideoInvalido, "aspa"):
            V.caminho_filtro("/tmp/o'neil/x.cube")
        if os.name == "nt":
            return
        pasta = self.d / "a:b,c;[d]"
        pasta.mkdir()
        cube, man = self.luts["identity"]
        r = V.aplicar(self.d / "rampa.mkv", pasta / "id.mkv", cube, man, codec="ffv1", pix="yuv444p10le")
        self.assertEqual(S.ler_444(pasta / "id.mkv"), (self.y, self.cb, self.cr))
        self.assertNotIn(".lut-", r["filtro"])  # o manifesto cita a LUT pelo nome, não pela cópia
        self.assertEqual(sorted(x.name for x in pasta.iterdir()), ["id.mkv", "id.mkv.vangogh.json"])

    def test_planos_sinteticos(self):
        cortes, n = S.gravar_planos(self.d / "planos.mkv")
        esperado = list(zip([0] + cortes, [c - 1 for c in cortes] + [n - 1]))
        self.assertEqual(V.planos(self.d / "planos.mkv"), esperado)


if __name__ == "__main__":
    unittest.main()
