# SPDX-License-Identifier: Apache-2.0
"""Estúdio local (Fase B, parte 1): API de leitura, segurança e paridade do quadro com o motor."""
import base64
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
from vangogh import lut as L
from vangogh import receita as R
from vangogh import png as P
from vangogh import video as V

RAIZ = Path(__file__).resolve().parents[2]
WHEAT = json.loads((RAIZ / "examples" / "wheat.json").read_text(encoding="utf8"))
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

    def test_exibicao_bt1886_igual_ao_conversor(self):
        conv = E.Conversor("sony-slog3-sgamut3", "rec709-bt1886")
        amostras = [0, 1, 4096, 20000, 32768, 45000, 60000, 65535, 12345]
        rgb8, _ = ES.sinal16_para_srgb8(amostras, "sony-slog3-sgamut3", "bt1886")
        lin = E.Conversor("sony-slog3-sgamut3", "linear-bt709")
        for i in range(0, len(amostras), 3):
            esperado = [0 if not v > 0 else 255 if v >= 1 else int(c * 255 + 0.5)
                        for v, c in zip(lin(tuple(x / 65535 for x in amostras[i:i + 3])),
                                        conv(tuple(x / 65535 for x in amostras[i:i + 3])))]
            self.assertEqual(list(rgb8[i:i + 3]), esperado)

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

    def pedir(self, caminho, host=None, metodo="GET", corpo=None, cabecalhos=None):
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=120)
        c.request(metodo, caminho, body=corpo,
                  headers={"Host": host or f"127.0.0.1:{self.porta}", **(cabecalhos or {})})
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

    def post_lut(self, pedido, token=None, origem=None, tipo="application/json"):
        cab = {"Origin": origem or f"http://127.0.0.1:{self.porta}", "Content-Type": tipo,
               "X-VanGogh-Token": self.srv.estudio.token if token is None else token}
        r, corpo = self.pedir("/api/lut", metodo="POST", corpo=json.dumps(pedido).encode(), cabecalhos=cab)
        return r.status, json.loads(corpo)

    def test_gravacao_exige_token_origem_e_json(self):
        pedido = {"arquivo": "cena 1/plano.mkv", "receita": WHEAT}
        self.assertEqual(self.post_lut(pedido, token="errado")[0], 403)
        self.assertEqual(self.post_lut(pedido, token="")[0], 403)
        self.assertEqual(self.post_lut(pedido, origem="https://exemplo.com")[0], 403)
        self.assertEqual(self.post_lut(pedido, tipo="text/plain")[0], 415)
        r, _ = self.pedir("/api/midias", metodo="PUT")
        self.assertEqual(r.status, 405)

    def test_token_so_pelo_proprio_servidor(self):
        st, j = self.json("/api/estudio")
        self.assertEqual(j["token"], self.srv.estudio.token)
        r, _ = self.pedir("/api/estudio", host="exemplo.com")
        self.assertEqual(r.status, 403)

    def test_exporta_lut_do_plano_igual_a_cli(self):
        st, j = self.post_lut({"arquivo": "cena 1/plano.mkv", "receita": WHEAT, "tamanho": 33,
                               "plano": {"primeiro": 24, "ultimo": 47}})
        self.assertEqual(st, 200, j)
        self.assertTrue(j["lut"].startswith("vangogh/plano/plano-000024-000047/"))
        self.assertEqual((j["entrada"], j["saida"]), ("rec709-bt1886", "rec709-bt1886"))
        nome, dados, _ = L.exportar(R.validar(WHEAT), 33, "recortar", "tetraedrica", "rec709-bt1886", "rec709-bt1886")
        self.assertEqual((self.pasta / j["lut"]).read_bytes(), dados)
        man = json.loads((self.pasta / j["manifesto"]).read_text(encoding="utf8"))
        self.assertEqual(man["source"]["shot"], {"first_frame": 24, "last_frame": 47})
        self.assertEqual(R.hash_receita(R.ler((self.pasta / j["receita"]).read_text(encoding="utf8"))),
                         R.hash_receita(R.validar(WHEAT)))
        # Exportar de novo a mesma receita não duplica nem falha; outra receita vai para outra pasta.
        st2, j2 = self.post_lut({"arquivo": "cena 1/plano.mkv", "receita": WHEAT, "tamanho": 33,
                                 "plano": {"primeiro": 24, "ultimo": 47}})
        self.assertEqual((st2, j2["lut"]), (200, j["lut"]))
        outra = json.loads(json.dumps(WHEAT))
        outra["operations"][-1]["amount"] = 0.5
        st3, j3 = self.post_lut({"arquivo": "cena 1/plano.mkv", "receita": outra, "tamanho": 33,
                                 "plano": {"primeiro": 24, "ultimo": 47}})
        self.assertEqual(st3, 200, j3)
        self.assertNotEqual(Path(j3["lut"]).parent, Path(j["lut"]).parent)

    def test_lut_de_log_sai_em_rec709_suave(self):
        st, j = self.post_lut({"arquivo": "sem-etiqueta.mkv", "receita": WHEAT, "espaco": "sony-slog3-sgamut3",
                               "faixa": "limited", "matriz": "bt709"})
        self.assertEqual(st, 200, j)
        self.assertEqual((j["entrada"], j["saida"]), ("sony-slog3-sgamut3", "rec709-bt1886"))
        self.assertIn("video-inteiro", j["lut"])
        self.assertTrue(any("ombro" in t for t in j["nao_levado"]))

    def post(self, rota, pedido):
        cab = {"Origin": f"http://127.0.0.1:{self.porta}", "Content-Type": "application/json",
               "X-VanGogh-Token": self.srv.estudio.token}
        r, corpo = self.pedir(rota, metodo="POST", corpo=json.dumps(pedido).encode(), cabecalhos=cab)
        return r.status, json.loads(corpo)

    def test_receita_por_plano_e_lote_de_luts(self):
        video = "cena 1/plano.mkv"
        outra = json.loads(json.dumps(WHEAT))
        outra["id"], outra["operations"][-1]["amount"] = "frio", 0.6
        st, j = self.post("/api/projeto", {"arquivo": video, "receita": WHEAT,
                                           "planos": [{"primeiro": 0, "ultimo": 23}, {"primeiro": 24, "ultimo": 47}]})
        self.assertEqual(st, 200, j)
        st, j = self.post("/api/projeto", {"arquivo": video, "receita": outra, "planos": [{"primeiro": 24, "ultimo": 47}]})
        self.assertEqual(sorted(j["planos"]), ["0-23", "24-47"])
        st, g = self.json("/api/projeto?arquivo=cena%201/plano.mkv")
        self.assertEqual(g["planos"]["24-47"]["hash"], R.hash_receita(R.validar(outra)))
        self.assertEqual(g["planos"]["0-23"]["receita"], R.validar(WHEAT))
        doc = json.loads((self.pasta / "vangogh" / "projeto.json").read_text(encoding="utf8"))
        self.assertEqual(doc["schema"], "vangogh.estudio-projeto/1")
        self.assertTrue((self.pasta / "vangogh" / "projeto.anterior.json").exists())
        st, j = self.post("/api/luts", {"arquivo": video, "tamanho": 33})
        self.assertEqual(st, 200, j)
        self.assertEqual([(x["primeiro"], x["ultimo"]) for x in j["luts"]], [(0, 23), (24, 47)])
        self.assertIn("/frio-r1-33-", j["luts"][1]["lut"])
        for x in j["luts"]:
            self.assertTrue((self.pasta / x["lut"]).exists())
        # Remover a receita de todos os planos tira o vídeo do projeto e o lote passa a recusar.
        st, j = self.post("/api/projeto", {"arquivo": video, "receita": None,
                                           "planos": [{"primeiro": 0, "ultimo": 23}, {"primeiro": 24, "ultimo": 47}]})
        self.assertEqual(j["planos"], {})
        st, j = self.post("/api/luts", {"arquivo": video})
        self.assertEqual(st, 400)

    def test_clonar_de_imagens_devolve_receita_sem_gravar(self):
        w, h = 64, 36
        img = {"largura": w, "altura": h, "rgb": base64.b64encode(
            bytes(min(255, c) for y in range(h) for x in range(w) for c in (x * 4, x * 3 + 20, 60 + y))).decode()}
        antes = sorted(self.pasta.rglob("*"))
        pedido = {"arquivo": "cena 1/plano.mkv", "referencias": [img, img],
                  "planos": [{"primeiro": 0, "ultimo": 23}, {"primeiro": 24, "ultimo": 47}]}
        st, j = self.post("/api/clonar", pedido)
        self.assertEqual(st, 200, j)
        self.assertEqual((j["quadros_origem"], j["quadros_referencia"], j["veredito"]), (2, 2, "estimado"))
        self.assertEqual(R.validar(j["receita"])["schema"], R.ESQUEMA_V3)
        self.assertEqual(sorted(self.pasta.rglob("*")), antes)
        for ruim in ({"referencias": []}, {"referencias": [img] * 16}, {"referencias": [{**img, "largura": 65}]},
                     {"referencias": [{**img, "rgb": "não é base64"}]}, {"referencias": [7]},
                     {"planos": [{"primeiro": 40, "ultimo": 99}]}, {"planos": 3}, {"arquivo": "../fora.mkv"}):
            st, j = self.post("/api/clonar", {**pedido, **ruim})
            self.assertEqual(st, 400, (ruim, j))

    def test_pacote_para_editores(self):
        video = "sem-etiqueta.mkv"
        st, j = self.post("/api/projeto", {"arquivo": video, "receita": WHEAT, "planos": [{"primeiro": 0, "ultimo": 23}],
                                           "espaco": "rec709-bt1886", "faixa": "limited", "matriz": "bt709"})
        self.assertEqual(st, 200, j)
        try:
            st, j = self.post("/api/editores", {"alvo": "resolve", "tamanho": 33})
            self.assertEqual(st, 400, j)  # único vídeo com receita não tem etiqueta: precisa declarar
            self.assertIn("declare", j["erro"])
            st, j = self.post("/api/editores", {"alvo": "resolve", "espaco": "rec709-bt1886", "faixa": "limited",
                                                "matriz": "bt709"})
            self.assertEqual(st, 200, j)
            self.assertEqual(j["recusados"], [])
            indice = json.loads((self.pasta / j["pasta"] / "pacote.json").read_text(encoding="utf8"))
            plano = next(p for p in indice["planos"] if p["video"] == video)
            self.assertEqual((plano["primeiro"], plano["ultimo"], plano["dominio"]), (0, 23, 1.1))
            self.assertTrue(Path(j["script"]).exists())
            st, j = self.post("/api/editores", {"alvo": "premiere", "espaco": "rec709-bt1886", "faixa": "limited",
                                                "matriz": "bt709"})
            self.assertEqual(st, 200, j)
            self.assertIsNone(j["script"])
            self.assertTrue((self.pasta / j["pasta"] / "LEIA-ME.txt").exists())
            st, j = self.post("/api/editores", {"alvo": "kdenlive"})
            self.assertEqual(st, 400)
        finally:
            self.post("/api/projeto", {"arquivo": video, "receita": None, "planos": [{"primeiro": 0, "ultimo": 23}],
                                       "espaco": "rec709-bt1886", "faixa": "limited", "matriz": "bt709"})

    def test_projeto_recusa_invalidos(self):
        base = {"arquivo": "cena 1/plano.mkv", "receita": WHEAT, "planos": [{"primeiro": 0, "ultimo": 23}]}
        for extra in ({"planos": []}, {"planos": [{"primeiro": 5, "ultimo": 2}]}, {"planos": [{"primeiro": True, "ultimo": 3}]},
                      {"receita": {"schema": "x"}}, {"arquivo": "../segredo.mkv"}):
            st, j = self.post("/api/projeto", {**base, **extra})
            self.assertEqual(st, 400, extra)
        cab = {"Origin": f"http://127.0.0.1:{self.porta}", "Content-Type": "application/json", "X-VanGogh-Token": "x"}
        r, _ = self.pedir("/api/projeto", metodo="POST", corpo=json.dumps(base).encode(), cabecalhos=cab)
        self.assertEqual(r.status, 403)

    def test_recusa_pedidos_invalidos(self):
        base = {"arquivo": "cena 1/plano.mkv", "receita": WHEAT}
        for extra, trecho in (({"tamanho": 17}, "tamanho"), ({"plano": {"primeiro": 30, "ultimo": 10}}, "plano"),
                              ({"plano": {"primeiro": 0, "ultimo": 48}}, "plano"), ({"receita": {"schema": "x"}}, "receita"),
                              ({"arquivo": "../segredo.mkv"}, "fora da pasta"), ({"espaco": "inventado"}, "espaco")):
            st, j = self.post_lut({**base, **extra})
            self.assertEqual(st, 400, extra)
            self.assertIn(trecho, j["erro"])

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

    def test_exibicao_rec709_entrega_o_sinal(self):
        """Em BT.1886, um vídeo Rec.709 chega ao painel como o próprio sinal (decodificar e recodificar)."""
        r, corpo = self.pedir("/api/quadro?arquivo=cena%201/plano.mkv&n=5&largura=320&exibicao=bt1886")
        self.assertEqual(r.status, 200)
        self.assertEqual(json.loads(r.getheader("X-VanGogh-Quadro"))["exibicao"], "bt1886")
        img = P.ler(corpo)
        _, (q,) = V.quadros_rgb(self.pasta / "cena 1" / "plano.mkv", [5], largura=320)
        dif = max(abs(o - min(255, max(0, int(c * 255 + 0.5)))) for k, rgb in enumerate(q["rgb"])
                  for o, c in zip(img["amostras"][3 * k:3 * k + 3], rgb))
        self.assertLessEqual(dif, 1)
        r, _ = self.pedir("/api/quadro?arquivo=cena%201/plano.mkv&n=5&exibicao=pq")
        self.assertEqual(r.status, 400)

    def test_conta_superbrancos_antes_do_corte(self):
        """B.5: o contador usa o sinal em ponto flutuante (gbrp16le já chega cortado)."""
        contagens = {}
        for n in (5, 30):
            r, corpo = self.pedir(f"/api/quadro?arquivo=cena%201/plano.mkv&n={n}&largura=320")
            fora = int(r.getheader("X-VanGogh-Fora"))
            _, (q,) = V.quadros_rgb(self.pasta / "cena 1" / "plano.mkv", [n], largura=320)
            esperado = sum(1 for rgb in q["rgb"] if any(c < 0.0 or c > 1.0 for c in rgb))
            self.assertEqual(fora, esperado, n)
            contagens[n] = fora
        self.assertGreater(contagens[5], 0)  # testsrc2 tem cores fora da gama BT.709

    def test_salto_igual_a_decodificar_desde_o_inicio(self):
        """B.5 (D68): -ss antes de -i devolve o mesmo quadro que select pela contagem."""
        clipe = self.tmp / "gop.mp4"
        subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
                        "testsrc2=s=320x180:r=24000/1001:d=5", "-vf",
                        "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv,format=yuv420p",
                        "-c:v", "libx264", "-g", "12", "-bf", "3", "-x264-params", "open-gop=1", str(clipe)],
                       check=True, timeout=300)
        info = V.sondar(clipe)
        for n in (1, 11, 12, 13, 59, 60, info["quadros"] - 1):
            a, _ = ES.quadro_png(clipe, n, 320, info=info)
            b, _ = ES.quadro_png(clipe, n, 320, info=info, saltar=False)
            self.assertEqual(a, b, f"quadro {n}")

    def test_quadro_fora_do_video(self):
        r, corpo = self.pedir("/api/quadro?arquivo=cena%201/plano.mkv&n=48")
        self.assertEqual(r.status, 400)
        r, corpo = self.pedir("/api/quadro?arquivo=cena%201/plano.mkv&n=-1")
        self.assertEqual(r.status, 400)


if __name__ == "__main__":
    unittest.main()
