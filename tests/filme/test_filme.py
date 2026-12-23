# SPDX-License-Identifier: Apache-2.0
"""Render do filme inteiro: troca de receita no quadro do corte, áudio, recusas e trabalho do estúdio."""
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from tests.video import sintetico as S
from vangogh import estudio as ES
from vangogh import filme as F
from vangogh import lut as L
from vangogh import receita as R
from vangogh import video as V

FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
SINAL = {"espaco": "rec709-bt1886", "faixa": "limited", "matriz": "bt709"}


def receita(id_, ev=0.0, sat=1.0):
    r = R.identidade(id_, id_)
    r["operations"] = [{"op": "exposure", "ev": ev, "enabled": True}, {"op": "saturation", "amount": sat, "enabled": True}]
    return R.validar(r)


def plano(a, b, rec):
    return {"primeiro": a, "ultimo": b, "receita": rec}


def md5(arquivo, filtro=None, mapa="0:v"):
    vf = ["-vf", filtro] if filtro else []
    pix = ["-pix_fmt", "yuv422p10le"] if mapa == "0:v" else []
    out = subprocess.check_output([V.ferramenta("ffmpeg"), "-v", "error", "-nostdin", "-i", str(arquivo), "-map", mapa, *vf,
                                   *pix, "-f", "framemd5", "-"], timeout=300).decode()
    return [ln.split(",")[-1].strip() for ln in out.splitlines() if not ln.startswith("#")]


class Planejar(unittest.TestCase):
    INFO = {"quadros": 100}

    def test_vazios_e_ordem(self):
        a, b = receita("a", .1), receita("b", .2)
        trechos, vazios = F.planejar(self.INFO, [plano(50, 79, b), plano(10, 29, a)])
        self.assertEqual([t[:2] for t in trechos], [(10, 29), (50, 79)])
        self.assertEqual(vazios, [(0, 9), (30, 49), (80, 99)])

    def test_log_converte_os_vazios(self):
        trechos, vazios = F.planejar(self.INFO, [plano(10, 99, receita("a", .1))], log=True)
        self.assertEqual([(t[0], t[1], R.neutra(t[2])) for t in trechos], [(0, 9, True), (10, 99, False)])
        self.assertEqual(vazios, [(0, 9)])

    def test_recusas(self):
        r = receita("a", .1)
        for planos, texto in (([], "nenhum plano"), ([plano(0, 100, r)], "fora do vídeo"),
                              ([plano(0, 50, r), plano(50, 99, r)], "se sobrepõem")):
            with self.assertRaisesRegex(V.VideoInvalido, texto):
                F.planejar(self.INFO, planos)

    def test_mesma_receita_vira_uma_lut(self):
        a, b = receita("a", .1), receita("b", .2)
        mapa = F._intervalos([(0, 9, a), (10, 19, a), (20, 29, b), (30, 39, a)])
        self.assertEqual([p for _, p in mapa.values()], [[[0, 19], [30, 39]], [[20, 29]]])

    def test_identificador_muda_com_receita_e_corte(self):
        a = receita("a", .1)
        base = F.identificador([(0, 9, a)], 33, False, SINAL)
        self.assertEqual(base, F.identificador([(0, 9, a)], 33, False, SINAL))
        self.assertNotEqual(base, F.identificador([(0, 8, a)], 33, False, SINAL))
        self.assertNotEqual(base, F.identificador([(0, 9, receita("a", .2))], 33, False, SINAL))
        self.assertNotEqual(base, F.identificador([(0, 9, a)], 65, False, SINAL))


@unittest.skipUnless(FFMPEG, "requer ffmpeg e ffprobe")
class Render(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="vg-filme-"))
        mudo = cls.tmp / "mudo.mkv"
        cls.cortes, cls.total = S.gravar_planos(mudo)
        cls.video = cls.tmp / "filme.mkv"
        subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-i", str(mudo), "-f", "lavfi", "-i",
                        "sine=frequency=440:sample_rate=48000", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-c:a", "pcm_s16le", "-shortest", str(cls.video)], check=True, timeout=120)
        bordas = [0, *cls.cortes, cls.total]
        cls.planos = [(a, b - 1) for a, b in zip(bordas, bordas[1:])]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def saida(self, nome):
        s = self.tmp / nome
        self.addCleanup(lambda: [p.unlink() for p in (s, Path(f"{s}.vangogh.json")) if p.exists()])
        return s

    def conferir_quadros(self, saida, receitas, script=False):
        """Cada quadro igual ao do plano renderizado sozinho, com a LUT dele."""
        lido = md5(saida)
        self.assertEqual(len(lido), self.total)
        ida, volta = V.conversoes(SINAL, SINAL, "yuv422p10le")
        for (a, b), rec in zip(self.planos, receitas):
            meio = ""
            if rec is not None:
                cube = self.tmp / "ref.cube"
                cube.write_bytes(L.exportar(rec, 33, "recortar", "tetraedrica", "rec709-bt1886", "rec709-bt1886")[1])
                meio = f"lut3d=file='{V.caminho_filtro(cube)}':interp=tetrahedral,"
            self.assertEqual(lido[a:b + 1], md5(self.video, f"trim=start_frame={a}:end_frame={b + 1},{ida},{meio}{volta}"),
                             f"plano {a}–{b}")

    def test_cada_plano_com_sua_receita_no_quadro_exato(self):
        a, b = receita("a", .4), receita("b", -.3, .5)
        receitas = [a, b, None, a, receita("c", .1, 1.2), b]
        etapas = []
        s = self.saida("ok.mkv")
        man = F.renderizar(self.video, s, [plano(*p, r) for p, r in zip(self.planos, receitas) if r], "ffv1",
                           ao_progresso=lambda *x: etapas.append(x))
        self.conferir_quadros(s, receitas)
        self.assertEqual(md5(s, mapa="0:a"), md5(self.video, mapa="0:a"))
        self.assertEqual(man["sem_receita"], [dict(zip(("primeiro", "ultimo"), self.planos[2]))])
        self.assertEqual(len(man["luts"]), 3)
        self.assertEqual({e[0] for e in etapas}, {"luts", "render", "conferir"})
        self.assertEqual(json.loads(Path(f"{s}.vangogh.json").read_text("utf-8"))["filme"], man["filme"])
        self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.startswith(".")], [])
        with self.assertRaisesRegex(V.VideoInvalido, "aplicação dupla"):
            F.renderizar(s, self.saida("duas.mkv"), [plano(*self.planos[0], a)], "ffv1")
        Path(f"{s}.vangogh.json").unlink()  # a etiqueta do arquivo basta
        with self.assertRaisesRegex(V.VideoInvalido, "aplicação dupla"):
            F.renderizar(s, self.saida("duas.mkv"), [plano(*self.planos[0], a)], "ffv1")

    def test_pacotes_descartados_nao_contam(self):
        """Corte sem recodificar deixa no MP4 quadros que o contêiner manda descartar (edit list)."""
        inteiro, corte = self.tmp / "gop.mp4", self.tmp / "corte.mp4"
        self.addCleanup(lambda: [p.unlink() for p in (inteiro, corte)])
        ff = [V.ferramenta("ffmpeg"), "-v", "error", "-y"]
        subprocess.run([*ff, "-i", str(self.video), "-an", "-c:v", "libx264", "-g", "48", "-pix_fmt", "yuv422p10le",
                        str(inteiro)], check=True, timeout=120)
        subprocess.run([*ff, "-ss", "1", "-i", str(inteiro), "-c", "copy", str(corte)], check=True, timeout=120)
        n = len(md5(corte))
        self.assertGreater(V.sondar(corte)["quadros"], n)
        s = self.saida("corte.mov")
        man = F.renderizar(corte, s, [plano(0, n - 1, receita("a", .4))], "prores", SINAL)
        self.assertEqual((man["saida"]["quadros"], man["sem_receita"]), (n, []))

    def test_grafo_por_arquivo(self):
        receitas = [receita(f"r{i}", .1 * i, .9) for i in range(len(self.planos))]
        s = self.saida("script.mkv")
        with mock.patch.object(F, "GRAFO_MAX", 10), mock.patch.object(F, "ETIQUETA_MAX", 100):
            man = F.renderizar(self.video, s, [plano(*p, r) for p, r in zip(self.planos, receitas)], "ffv1")
        self.conferir_quadros(s, receitas)
        self.assertEqual(V.sondar(s)["vangogh"], [man["filme"]])

    def test_cancelar_e_falhar_nao_deixam_resto(self):
        antes = sorted(p.name for p in self.tmp.iterdir())
        pls = [plano(*self.planos[0], receita("a", .4))]
        vezes = []
        with self.assertRaises(F.FilmeCancelado):
            F.renderizar(self.video, self.saida("c.mkv"), pls, "ffv1", cancelar=lambda: vezes.append(1) or len(vezes) > 2)
        with mock.patch.dict(V.CODECS["ffv1"], {"args": ["-c:v", "nao-existe"]}), self.assertRaisesRegex(V.VideoInvalido, "ffmpeg falhou"):
            F.renderizar(self.video, self.saida("c.mkv"), pls, "ffv1")
        with mock.patch.object(F.shutil, "disk_usage", return_value=mock.Mock(free=10)), self.assertRaisesRegex(V.VideoInvalido, "GB"):
            F.renderizar(self.video, self.saida("c.mov"), pls, "prores")
        self.assertEqual(sorted(p.name for p in self.tmp.iterdir()), antes)

    def test_log_sai_todo_em_rec709(self):
        s = self.saida("log.mkv")
        man = F.renderizar(self.video, s, [plano(*self.planos[0], receita("a", .4))], "ffv1",
                           {"espaco": "sony-slog3-sgamut3"})
        self.assertEqual(man["sinal_saida"]["espaco"], "rec709-bt1886")
        self.assertEqual(len(man["luts"]), 2)
        self.assertNotEqual(md5(s)[-1], md5(self.video)[-1])  # o trecho sem receita também foi convertido

    def test_estudio_em_segundo_plano(self):
        pasta = self.tmp / "estudio"
        pasta.mkdir()
        shutil.copy(self.video, pasta / "filme.mkv")
        est = ES.Estudio(pasta)
        pedido = {"arquivo": "filme.mkv", "codec": "ffv1"}
        with self.assertRaisesRegex(V.VideoInvalido, "nenhum plano"):
            est.renderizar(pedido)
        a, b = self.planos[0]
        est.guardar({"arquivo": "filme.mkv", "planos": [{"primeiro": a, "ultimo": b}], "receita": receita("a", .4)})
        for ruim in ({"codec": "divx"}, {"tamanho": 17}, {"arquivo": "../mudo.mkv"}):
            with self.assertRaises(ES.EstudioInvalido):
                est.renderizar({**pedido, **ruim})
        solta, original = threading.Event(), F.renderizar
        with mock.patch.object(F, "renderizar", side_effect=lambda *x: solta.wait(30) and original(*x)):
            r = est.renderizar(pedido)
            self.assertEqual((r["estado"], r["planos"]), ("rodando", 1))
            with self.assertRaisesRegex(ES.EstudioInvalido, "já há um render"):
                est.renderizar(pedido)
            solta.set()
            est._thread_filme.join(120)
        r = est.filme()
        self.assertEqual((r["estado"], r["quadros"]), ("pronto", self.total), r)
        self.assertTrue((pasta / r["saida"]).is_file())
        with self.assertRaisesRegex(ES.EstudioInvalido, "já foi renderizado"):
            est.renderizar(pedido)


if __name__ == "__main__":
    unittest.main()
