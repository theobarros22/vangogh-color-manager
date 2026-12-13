# SPDX-License-Identifier: Apache-2.0
"""Lote (P5): PNG, paridade de pixels, plano, gravação atômica, conflitos, cancelamento e reversão."""
import contextlib
import io
import json
import random
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from vangogh import espacos as E
from vangogh import lote as B
from vangogh import png as P
from vangogh import receita as R
from vangogh.__main__ import main

RAIZ = Path(__file__).resolve().parents[2]
TRIGO = R.ler((RAIZ / "examples" / "wheat.json").read_bytes())
VEC = json.loads((RAIZ / "vetores" / "pixels-srgb8.json").read_text("utf-8"))


def imagem(w, h, bits=8, canais=3, semente=1):
    rnd = random.Random(semente)
    return [rnd.randrange(1 << bits) for _ in range(w * h * canais)]


def com_chunk(dados, tipo, corpo):
    """Insere um chunk logo depois do IHDR."""
    c = struct.pack(">I", len(corpo)) + tipo + corpo + struct.pack(">I", zlib.crc32(tipo + corpo))
    return dados[:33] + c + dados[33:]


def referencia(c3, rec, bits):
    m = (1 << bits) - 1
    lin = R.aplicar(E.converter(tuple(c / m for c in c3), "srgb", "linear-bt709"), rec)
    return tuple(int(m * E.converter((min(1.0, max(0.0, v)),) * 3, "linear-bt709", "srgb")[0] + 0.5) for v in lin)


class Png(unittest.TestCase):
    def test_ida_e_volta(self):
        for bits in (8, 16):
            for canais in (3, 4):
                v = imagem(13, 7, bits, canais)
                img = P.ler(P.gravar(13, 7, bits, canais, v))
                self.assertEqual(P.valores(img), v)
                self.assertTrue(img["cor"]["srgb"])

    def test_recusas(self):
        d = P.gravar(4, 4, 8, 3, imagem(4, 4))
        self.assertIsNone(P.motivo_de_cor(P.ler(d)))
        self.assertIn("ICC", P.motivo_de_cor(P.ler(com_chunk(d[:33] + d[46:], b"iCCP", b"x\x00\x00"))))
        sem_srgb = d[:33] + d[46:]
        self.assertIsNone(P.motivo_de_cor(P.ler(com_chunk(sem_srgb, b"gAMA", struct.pack(">I", 45455)))))
        self.assertIn("gAMA", P.motivo_de_cor(P.ler(com_chunk(sem_srgb, b"gAMA", struct.pack(">I", 100000)))))
        with self.assertRaises(P.PngInvalido):
            P.ler(b"nada")
        ruim = bytearray(d); ruim[40] ^= 1
        with self.assertRaises(P.PngInvalido):
            P.ler(bytes(ruim))


class Pixels(unittest.TestCase):
    def test_8_bits_igual_aos_vetores_do_painel(self):
        for nome, c in VEC["casos"].items():
            pr = B.Processador(c["receita"], 8)
            with self.subTest(receita=nome, rapido=pr.rapido):
                self.assertEqual([list(pr.pixel(tuple(x))[0]) for x in VEC["entradas"]], c["saidas"])

    def test_16_bits_igual_a_cadeia_exata(self):
        rnd = random.Random(5)
        cores = [tuple(rnd.randrange(65536) for _ in range(3)) for _ in range(400)]
        for nome in ("wheat", "ordem-invertida", "meia-intensidade"):
            rec = R.validar(VEC["casos"][nome]["receita"])
            pr = B.Processador(rec, 16)
            with self.subTest(receita=nome):
                self.assertEqual([pr.pixel(c)[0] for c in cores], [referencia(c, rec, 16) for c in cores])


@unittest.skipUnless(B._np is not None, "NumPy ausente (aceleração opcional)")
class AceleracaoNumpy(unittest.TestCase):
    def test_mesmos_bytes_que_o_python_puro(self):
        for bits in (8, 16):
            img = P.ler(P.gravar(64, 48, bits, 4, imagem(64, 48, bits, 4, bits)))
            for nome, c in VEC["casos"].items():
                pr = B.Processador(c["receita"], bits)
                if pr.rapido:
                    with self.subTest(bits=bits, receita=nome):
                        self.assertEqual(B.processar(img, pr, numpy=True), B.processar(img, pr, numpy=False))


class Lote(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.org, self.dst = base / "originais", base / "saida"
        (self.org / "sub").mkdir(parents=True)
        self.arquivos = {
            "a8.png": P.gravar(16, 9, 8, 3, imagem(16, 9, 8, 3, 1)),
            "sub/b16.png": P.gravar(8, 5, 16, 3, imagem(8, 5, 16, 3, 2)),
            "c_alfa.png": P.gravar(6, 6, 8, 4, imagem(6, 6, 8, 4, 3)),
        }
        d = P.gravar(4, 4, 8, 3, imagem(4, 4))
        self.arquivos["perfil.png"] = com_chunk(d[:33] + d[46:], b"iCCP", b"p\x00\x00")
        self.arquivos["quebrado.png"] = b"\x89PNG\r\n\x1a\nlixo"
        for nome, dados in self.arquivos.items():
            (self.org / nome).write_bytes(dados)
        (self.org / "notas.txt").write_text("ignorado")

    def tearDown(self):
        self.tmp.cleanup()

    def originais_intactos(self):
        for nome, dados in self.arquivos.items():
            self.assertEqual((self.org / nome).read_bytes(), dados, nome)

    def test_plano_nao_grava_e_recusa_com_motivo(self):
        plano = B.planejar(TRIGO, self.org, self.dst)
        self.assertFalse(self.dst.exists())
        est = {i["arquivo"]: i["estado"] for i in plano["itens"]}
        self.assertEqual(est, {"a8.png": "pronto", "c_alfa.png": "pronto", "perfil.png": "recusado",
                               "quebrado.png": "recusado", "sub/b16.png": "pronto"})
        a8 = next(i for i in plano["itens"] if i["arquivo"] == "a8.png")
        self.assertGreater(a8["previsao"]["mudanca_max_codigos"], 0)

    def test_destino_dentro_da_origem_recusado(self):
        with self.assertRaises(B.LoteInvalido):
            B.planejar(TRIGO, self.org, self.org / "saida")
        with self.assertRaises(B.LoteInvalido):
            B.planejar(TRIGO, self.org, self.org)

    def test_aplicar_grava_igual_a_referencia_e_preserva_alfa(self):
        man = B.aplicar(B.planejar(TRIGO, self.org, self.dst))
        self.assertEqual(man["estado"], "concluído")
        self.originais_intactos()
        gravados = {i["arquivo"]: i for i in man["itens"] if i["estado"] == "gravado"}
        self.assertEqual(set(gravados), {"a8.png", "c_alfa.png", "sub/b16.png"})
        for nome, it in gravados.items():
            dados = (self.dst / nome).read_bytes()
            self.assertEqual(B._sha(dados), it["hash_saida"])
            ent, sai = P.ler(self.arquivos[nome]), P.ler(dados)
            v_ent, v_sai, c = P.valores(ent), P.valores(sai), ent["canais"]
            for i in range(0, len(v_ent), c * 7):
                self.assertEqual(tuple(v_sai[i:i + 3]), referencia(tuple(v_ent[i:i + 3]), TRIGO, ent["bits"]))
                if c == 4:
                    self.assertEqual(v_sai[i + 3], v_ent[i + 3])
        self.assertEqual(sorted(p.name for p in self.dst.rglob(".*")), [])
        self.assertTrue((self.dst / "vangogh-lote.json").exists())

    def test_nunca_sobrescreve(self):
        self.dst.mkdir()
        (self.dst / "a8.png").write_bytes(b"meu arquivo")
        plano = B.planejar(TRIGO, self.org, self.dst)
        self.assertIn("nunca sobrescreve", next(i for i in plano["itens"] if i["arquivo"] == "a8.png")["motivo"])
        (self.dst / "sub").mkdir()
        (self.dst / "sub" / "b16.png").write_bytes(b"apareceu depois")
        man = B.aplicar(plano)
        self.assertEqual((self.dst / "a8.png").read_bytes(), b"meu arquivo")
        self.assertEqual((self.dst / "sub" / "b16.png").read_bytes(), b"apareceu depois")
        self.assertEqual(next(i for i in man["itens"] if i["arquivo"] == "sub/b16.png")["estado"], "conflito")

    def test_original_alterado_depois_do_plano_vira_conflito(self):
        plano = B.planejar(TRIGO, self.org, self.dst)
        (self.org / "a8.png").write_bytes(P.gravar(16, 9, 8, 3, imagem(16, 9, 8, 3, 99)))
        man = B.aplicar(plano)
        self.assertEqual(next(i for i in man["itens"] if i["arquivo"] == "a8.png")["estado"], "conflito")
        self.assertFalse((self.dst / "a8.png").exists())

    def test_cancelar_entre_itens(self):
        plano = B.planejar(TRIGO, self.org, self.dst)

        def parar(i, item):
            if item["arquivo"] == "perfil.png":
                raise KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            B.aplicar(plano, parar)
        man = json.loads((self.dst / "vangogh-lote.json").read_text("utf-8"))
        self.assertEqual(man["estado"], "cancelado")
        self.assertEqual([i["arquivo"] for i in man["itens"]], ["a8.png", "c_alfa.png"])
        self.assertEqual(sorted(p.relative_to(self.dst).as_posix() for p in self.dst.rglob("*")),
                         ["a8.png", "c_alfa.png", "vangogh-lote.json"])
        self.originais_intactos()

    def test_cancelar_no_meio_da_gravacao_nao_deixa_parcial(self):
        plano = B.planejar(TRIGO, self.org, self.dst)
        original = P.gravar

        def gravar_e_parar(*a):
            original(*a)
            raise KeyboardInterrupt
        P.gravar = gravar_e_parar
        try:
            with self.assertRaises(KeyboardInterrupt):
                B.aplicar(plano)
        finally:
            P.gravar = original
        self.assertEqual(sorted(p.name for p in self.dst.rglob("*")), ["vangogh-lote.json"])

    def test_reverter_apaga_so_o_que_confere(self):
        B.aplicar(B.planejar(TRIGO, self.org, self.dst))
        (self.dst / "c_alfa.png").write_bytes(b"editado depois")
        r = B.reverter(self.dst)
        self.assertEqual(sorted(r["apagados"]), ["a8.png", "sub/b16.png"])
        self.assertEqual(r["mantidos_por_alteracao_ou_ausencia"], ["c_alfa.png"])
        self.assertEqual((self.dst / "c_alfa.png").read_bytes(), b"editado depois")
        self.originais_intactos()

    def test_cli_exige_confirmacao(self):
        plano = Path(self.tmp.name) / "plano.json"
        receita = str(RAIZ / "examples" / "wheat.json")
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["lote-plano", receita, str(self.org), str(self.dst), "-o", str(plano)]), 0)
            self.assertEqual(main(["lote-aplicar", str(plano)]), 3)
            self.assertFalse(self.dst.exists())
            self.assertEqual(main(["lote-aplicar", str(plano), "--confirmar"]), 0)
            self.assertTrue((self.dst / "a8.png").exists())
            self.assertEqual(main(["lote-reverter", str(self.dst)]), 3)
            self.assertEqual(main(["lote-reverter", str(self.dst), "--confirmar"]), 0)
            self.assertFalse((self.dst / "a8.png").exists())


if __name__ == "__main__":
    unittest.main()
