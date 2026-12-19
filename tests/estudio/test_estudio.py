# SPDX-License-Identifier: Apache-2.0
"""Estúdio local (Fase B, parte 1): API de leitura, segurança e paridade do quadro com o motor."""
import http.client
import json
import os
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from vangogh import espacos as E
from vangogh import estudio as ES
from vangogh import png as P
from vangogh import video as V

FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


def _gerar(caminho, cor_tag=True):
    tags = ",setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv" if cor_tag else ""
    subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=24:d=1",
                    "-f", "lavfi", "-i", "color=c=0x3060a0:s=320x180:r=24:d=1",
                    "-filter_complex", f"[0][1]concat=n=2:v=1{tags},format=yuv422p10le",
                    "-c:v", "ffv1", "-level", "3", str(caminho)], check=True, timeout=300)


class Conversao(unittest.TestCase):
    def test_tabela_igual_ao_conversor_do_motor(self):
        for espaco in ("rec709-bt1886", "srgb", "sony-slog3-sgamut3", "dji-dlog-dgamut"):
            conv = E.Conversor(espaco, "linear-bt709")
            amostras = [0, 1, 4096, 20000, 32768, 45000, 60000, 65535, 12345, 54321, 30000, 777]
            rgb8, _ = ES.sinal16_para_srgb8(amostras, espaco)
            for i in range(0, len(amostras), 3):
                lin = conv(tuple(c / 65535 for c in amostras[i:i + 3]))
                esperado = [ES._codificar_srgb8(v) for v in lin]
                self.assertEqual(list(rgb8[i:i + 3]), esperado, (espaco, amostras[i:i + 3]))

    def test_conta_fora_da_faixa(self):
        _, fora = ES.sinal16_para_srgb8([65535] * 3 + [0] * 3, "sony-slog3-sgamut3")
        self.assertEqual(fora, 2)  # branco do S-Log3 está muito acima de 1 na luz linear; preto, abaixo de 0
        _, fora = ES.sinal16_para_srgb8([65535, 0, 32768], "rec709-bt1886")
        self.assertEqual(fora, 0)

    def test_dimensoes_pares_e_limitadas(self):
        self.assertEqual(ES.dimensoes(3840, 2160, 1600), (1600, 900))
        self.assertEqual(ES.dimensoes(1920, 1080, 4000), (1920, 1080))
        self.assertEqual(ES.dimensoes(1000, 1001, 333)[1] % 2, 0)


@unittest.skipUnless(FFMPEG, "requer ffmpeg e ffprobe")
class Servidor(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="vg-estudio-"))
        cls.pasta = cls.tmp / "filme"
        (cls.pasta / "cena 1").mkdir(parents=True)
        _gerar(cls.pasta / "cena 1" / "plano.mkv")
        _gerar(cls.pasta / "sem-etiqueta.mkv", cor_tag=False)
        (cls.tmp / "segredo.mkv").write_bytes(b"x")
        (cls.pasta / "notas.txt").write_text("não é vídeo")
        cls.srv = ES.servidor(cls.pasta, 0)
        cls.porta = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def pedir(self, caminho, host=None, metodo="GET"):
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=60)
        c.request(metodo, caminho, headers={"Host": host or f"127.0.0.1:{self.porta}"})
        r = c.getresponse()
        corpo = r.read()
        c.close()
        return r, corpo

    def json(self, caminho):
        r, corpo = self.pedir(caminho)
        return r.status, json.loads(corpo)

    def test_escuta_so_na_maquina(self):
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

    def test_recusa_host_de_outro_site(self):
        r, _ = self.pedir("/api/midias", host="exemplo.com")
        self.assertEqual(r.status, 403)
        r, _ = self.pedir("/api/midias", host=f"localhost:{self.porta}")
        self.assertEqual(r.status, 200)

    def test_so_leitura(self):
        r, _ = self.pedir("/api/midias", metodo="POST")
        self.assertEqual(r.status, 405)

    def test_lista_so_videos_da_pasta(self):
        st, j = self.json("/api/midias")
        self.assertEqual(st, 200)
        self.assertEqual(sorted(m["arquivo"] for m in j["midias"]), ["cena 1/plano.mkv", "sem-etiqueta.mkv"])

    def test_recusa_arquivo_fora_da_pasta(self):
        for alvo in ("../segredo.mkv", str(self.tmp / "segredo.mkv"), "cena 1/../../segredo.mkv"):
            st, j = self.json("/api/sondar?arquivo=" + alvo.replace(" ", "%20"))
            self.assertEqual(st, 400, alvo)
            self.assertIn("fora da pasta", j["erro"])

    def test_painel_servido_e_fora_do_painel_recusado(self):
        r, corpo = self.pedir("/")
        self.assertEqual(r.status, 200)
        self.assertIn(b'id="film"', corpo)
        r, _ = self.pedir("/../vangogh/estudio.py")
        self.assertEqual(r.status, 404)

    def test_sondar_e_planos(self):
        st, i = self.json("/api/sondar?arquivo=cena%201/plano.mkv")
        self.assertEqual(st, 200)
        self.assertEqual(i["sinal"], {"espaco": "rec709-bt1886", "faixa": "limited", "matriz": "bt709"})
        self.assertEqual(i["quadros"], 48)
        st, p = self.json("/api/planos?arquivo=cena%201/plano.mkv")
        self.assertEqual(p["planos"], [{"primeiro": 0, "ultimo": 23}, {"primeiro": 24, "ultimo": 47}])

    def test_sem_etiqueta_pede_declaracao(self):
        st, i = self.json("/api/sondar?arquivo=sem-etiqueta.mkv")
        self.assertIsNone(i["sinal"])
        self.assertIn("declare", i["sinal_erro"])
        r, corpo = self.pedir("/api/quadro?arquivo=sem-etiqueta.mkv&n=0")
        self.assertEqual(r.status, 400)
        r, corpo = self.pedir("/api/quadro?arquivo=sem-etiqueta.mkv&n=0&espaco=rec709-bt1886&faixa=limited&matriz=bt709")
        self.assertEqual(r.status, 200)
        r, corpo = self.pedir("/api/quadro?arquivo=sem-etiqueta.mkv&n=0&espaco=inventado")
        self.assertEqual(r.status, 400)

    def test_quadro_igual_ao_motor(self):
        """O PNG do painel é o quadro do motor (quadros_rgb) passado pelo Conversor para sRGB 8 bits."""
        r, corpo = self.pedir("/api/quadro?arquivo=cena%201/plano.mkv&n=5&largura=320")
        self.assertEqual(r.status, 200)
        meta = json.loads(r.getheader("X-VanGogh-Quadro"))
        self.assertEqual((meta["largura"], meta["altura"]), (320, 180))
        img = P.ler(corpo)
        _, (q,) = V.quadros_rgb(self.pasta / "cena 1" / "plano.mkv", [5], largura=320)
        self.assertEqual((q["largura"], q["altura"]), (320, 180))
        conv = E.Conversor("rec709-bt1886", "linear-bt709")
        dif = 0
        for k, rgb in enumerate(q["rgb"]):
            esperado = [ES._codificar_srgb8(v) for v in conv(rgb)]
            obtido = img["amostras"][3 * k:3 * k + 3]
            dif = max(dif, max(abs(a - b) for a, b in zip(esperado, obtido)))
        # O motor lê em float32; o estúdio, em 16 bits: no máximo 1 código de 8 bits de diferença.
        self.assertLessEqual(dif, 1)

    def test_quadro_fora_do_video(self):
        r, corpo = self.pedir("/api/quadro?arquivo=cena%201/plano.mkv&n=48")
        self.assertEqual(r.status, 400)
        r, corpo = self.pedir("/api/quadro?arquivo=cena%201/plano.mkv&n=-1")
        self.assertEqual(r.status, 400)


if __name__ == "__main__":
    unittest.main()
