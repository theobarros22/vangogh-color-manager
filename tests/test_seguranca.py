# SPDX-License-Identifier: Apache-2.0
"""Arquivos e pedidos hostis: cada teste reproduz uma falha que existia antes da correção (SECURITY.md)."""
import http.client
import json
import os
import shutil
import struct
import sys
import tempfile
import threading
import tracemalloc
import unittest
import zlib
from pathlib import Path
from unittest import mock

from vangogh import estudio as ES
from vangogh import lote as B
from vangogh import lut as L
from vangogh import png as P
from vangogh import receita as R
from vangogh import video as V

RAIZ = Path(__file__).resolve().parents[1]
WHEAT = json.loads((RAIZ / "examples" / "wheat.json").read_text(encoding="utf8"))


class ComPasta(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="vg-seg-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def link(self, link, alvo):
        try:
            os.symlink(alvo, link, target_is_directory=Path(alvo).is_dir())
        except OSError:
            self.skipTest("o sistema não permite criar links")


class Lote(ComPasta):
    def plano(self):
        (self.tmp / "o").mkdir()
        (self.tmp / "o" / "a.png").write_bytes(P.gravar(2, 2, 8, 3, [10] * 12))
        return B.planejar(WHEAT, self.tmp / "o", self.tmp / "d" / "saida")

    def test_plano_nao_grava_fora_do_destino(self):
        plano = self.plano()
        shutil.copy(self.tmp / "o" / "a.png", self.tmp / "a.png")
        for ruim in ("../a.png", str(self.tmp / "a.png"), "", None):
            plano["itens"][0]["arquivo"] = ruim
            with self.assertRaises(B.LoteInvalido):
                B.aplicar(plano)
        self.assertFalse((self.tmp / "d").exists())

    def test_destino_com_link_para_fora(self):
        plano = self.plano()
        fora = self.tmp / "fora"
        fora.mkdir()
        (self.tmp / "d" / "saida").mkdir(parents=True)
        self.link(self.tmp / "d" / "saida" / "sub", fora)
        plano["itens"][0]["arquivo"] = "sub/a.png"
        with self.assertRaises(B.LoteInvalido):
            B.aplicar(plano)
        self.assertEqual(list(fora.iterdir()), [])

    def test_reverter_nao_apaga_fora_nem_apaga_parte(self):
        pasta = self.tmp / "r"
        pasta.mkdir()
        vitima, dentro = self.tmp / "vitima.txt", pasta / "ok.png"
        vitima.write_bytes(b"x")
        dentro.write_bytes(b"x")
        itens = [{"estado": "gravado", "arquivo": a, "hash_saida": B._sha(b"x")} for a in ("ok.png", "../vitima.txt")]
        (pasta / "vangogh-lote.json").write_text(json.dumps({"schema": B.ESQUEMA_MANIFESTO, "itens": itens}))
        with self.assertRaises(B.LoteInvalido):
            B.reverter(pasta)
        self.assertTrue(vitima.exists() and dentro.exists())


class Arquivos(ComPasta):
    @staticmethod
    def png(w, h, idat):
        def chunk(t, d):
            return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        return (P.ASSINATURA + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", idat) + chunk(b"IEND", b""))

    def test_png_que_se_expande_nao_enche_a_memoria(self):
        dados = self.png(1, 1, zlib.compress(bytes(64 << 20)))
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        with self.assertRaises(P.PngInvalido):
            P.ler(dados)
        self.assertLess(tracemalloc.get_traced_memory()[1], 4 << 20)

    def test_png_com_dimensoes_absurdas(self):
        for w, h in ((100000, 100000), (0, 5)):
            with self.assertRaises(P.PngInvalido):
                P.ler(self.png(w, h, zlib.compress(b"\0")))

    def test_receita_aninhada_e_id_com_quebra_de_linha(self):
        with self.assertRaises(R.ReceitaInvalida):
            R.decodificar("[" * 200000)
        with self.assertRaises(R.ReceitaInvalida):
            R.validar({**WHEAT, "id": "trigo\n"})

    def test_manifesto_so_cita_lut_ao_lado(self):
        self.assertEqual(L.cubo_do_manifesto(self.tmp / "m.json", {"artifact": {"file": "a.cube"}}), self.tmp / "a.cube")
        for ruim in ("../a.cube", "/etc/x", "\\\\servidor\\x\\a.cube", "C:a.cube", "..", "", None):
            with self.assertRaises(L.LutInvalida):
                L.cubo_do_manifesto(self.tmp / "m.json", {"artifact": {"file": ruim}})
        with self.assertRaises(L.LutInvalida):
            L.cubo_do_manifesto(self.tmp / "m.json", [])

    def test_ffmpeg_da_pasta_atual_nao_e_executado(self):
        nome = "ffmpeg.exe" if sys.platform == "win32" else "ffmpeg"
        for pasta in ("filme", "bin"):
            (self.tmp / pasta).mkdir()
            (self.tmp / pasta / nome).write_bytes(b"")
            (self.tmp / pasta / nome).chmod(0o755)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.tmp / "filme")
        ambiente = {"PATH": os.pathsep.join([".", "", str(self.tmp / "bin")]), "VANGOGH_FFMPEG": ""}
        with mock.patch.dict(os.environ, ambiente):
            self.assertEqual(Path(V.ferramenta("ffmpeg")), self.tmp / "bin" / nome)
            os.environ["PATH"] = "."
            with self.assertRaises(V.VideoInvalido):
                V.ferramenta("ffmpeg")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requer ffmpeg e ffprobe")
    def test_lista_com_extensao_de_video(self):
        V.subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=64x64:d=0.2",
                          "-c:v", "ffv1", str(self.tmp / "outro.mkv")], check=True, timeout=60)
        (self.tmp / "falso.mp4").write_text("ffconcat version 1.0\nfile outro.mkv\n")
        est = ES.Estudio(self.tmp)
        for ler in (est.sondar, est.planos):
            with self.assertRaisesRegex(V.VideoInvalido, "lista"):
                ler("falso.mp4")


class Estudio(ComPasta):
    def setUp(self):
        super().setUp()
        self.pasta = self.tmp / "filme"
        self.pasta.mkdir()
        (self.pasta / "a.mov").write_bytes(b"x")
        srv = ES.servidor(self.pasta)
        self.porta = srv.server_address[1]
        self.srv = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)

    def pedir(self, caminho, metodo="GET", corpo=None, **cab):
        c = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=20)
        self.addCleanup(c.close)
        c.request(metodo, caminho, corpo, {"Host": f"127.0.0.1:{self.porta}",
                                           **{k.replace("_", "-"): v for k, v in cab.items()}})
        r = c.getresponse()
        return r, r.read()

    def test_api_recusa_pedido_de_outro_site(self):
        for origem, status in (("cross-site", 403), ("same-site", 403), ("same-origin", 200), ("none", 200)):
            r, _ = self.pedir("/api/midias", Sec_Fetch_Site=origem)
            self.assertEqual(r.status, status, origem)
        r, _ = self.pedir("/", Sec_Fetch_Site="cross-site")  # link para o painel continua abrindo
        self.assertEqual(r.status, 200)

    def test_painel_nao_abre_em_iframe(self):
        r, _ = self.pedir("/")
        self.assertIn("frame-ancestors 'none'", r.getheader("Content-Security-Policy"))
        self.assertEqual(r.getheader("X-Frame-Options"), "DENY")
        self.assertEqual(r.getheader("Cross-Origin-Resource-Policy"), "same-origin")

    def test_token_com_acento_e_recusado_sem_derrubar(self):
        r, _ = self.pedir("/api/lut", "POST", b"{}", Origin=f"http://127.0.0.1:{self.porta}", X_VanGogh_Token="\xe9")
        self.assertEqual(r.status, 403)

    def test_conexao_parada_tem_limite(self):
        self.assertTrue(0 < self.srv.RequestHandlerClass.timeout <= 60)

    def test_link_quebrado_ou_para_fora_nao_derruba_a_lista(self):
        (self.tmp / "segredo.mov").write_bytes(b"x")
        self.link(self.pasta / "quebrado.mov", self.tmp / "nada.mov")
        self.link(self.pasta / "fora.mov", self.tmp / "segredo.mov")
        r, corpo = self.pedir("/api/midias")
        self.assertEqual(r.status, 200)
        self.assertEqual([m["arquivo"] for m in json.loads(corpo)["midias"]], ["a.mov"])

    def test_pasta_vangogh_como_link_nao_grava_fora(self):
        fora = self.tmp / "fora"
        fora.mkdir()
        self.link(self.pasta / "vangogh", fora)
        with self.assertRaises(ES.EstudioInvalido):
            self.srv.estudio._gravar_projeto({"schema": ES.ESQUEMA_PROJETO, "videos": {}})
        with self.assertRaises(ES.EstudioInvalido):
            self.srv.estudio.pasta_saida("editores", "resolve", "x")
        self.assertEqual(list(fora.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
