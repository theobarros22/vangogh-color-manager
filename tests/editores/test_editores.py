# SPDX-License-Identifier: Apache-2.0
"""Fase D.1: dialetos .cube do Resolve e do Premiere, pacote por plano e script do Resolve."""
import json
import os
import tempfile
import unittest
from pathlib import Path

from vangogh import editores as ED
from vangogh import estudio as ES
from vangogh import lut as L
from vangogh import receita as R

RAIZ = Path(__file__).resolve().parents[2]
WHEAT = json.loads((RAIZ / "examples" / "wheat.json").read_text(encoding="utf8"))
V4 = json.loads((RAIZ / "examples" / "v4-secundaria.json").read_text(encoding="utf8"))
INFO = {"fps": "24000/1001", "primarias": "bt709", "transferencia": "bt709", "faixa": "limited",
        "matriz": "bt709", "quadros": 200}


def _lut(superbrancos):
    _, cube, _ = L.exportar(R.validar(V4), 17, "recortar", "tetraedrica", "rec709-bt1886", "rec709-bt1886",
                            superbrancos=superbrancos)
    return cube


def _numeros(cube):
    return [l for l in cube.decode("ascii").splitlines() if l[:1].isdigit() or l[:1] == "-"]


class Dialetos(unittest.TestCase):
    def test_resolve_mesmos_numeros_e_input_range(self):
        for sb, dom in ((False, 1.0), (True, 1.1)):
            cube = _lut(sb)
            res = ED.cube_resolve(cube)
            self.assertEqual(_numeros(res), _numeros(cube))
            texto = res.decode("ascii")
            self.assertNotIn("TITLE \"", texto.split("LUT_3D_SIZE")[0].replace("# TITLE", ""))
            self.assertNotIn("DOMAIN_", texto)
            self.assertIn(f"LUT_3D_INPUT_RANGE 0.0 {dom:.1f}\n", texto)
            n, d, valores = ED.ler_dialeto(res)
            grade, dmotor = L.ler_cube_dominio(cube)
            self.assertEqual((n, d), (17, dmotor))
            plano = [tuple(v) for b in grade for g in b for v in g]
            self.assertEqual(valores, plano)

    def test_premiere_so_title_e_tamanho(self):
        cube = _lut(False)
        pr = ED.cube_premiere(cube)
        cab = [l for l in pr.decode("ascii").splitlines() if not (l[:1].isdigit() or l[:1] == "-")]
        self.assertEqual(cab, ['TITLE "exemplo-v4 r1"', "LUT_3D_SIZE 17"])
        self.assertEqual(_numeros(pr), _numeros(cube))
        with self.assertRaises(ED.EditoresInvalido):
            ED.cube_premiere(_lut(True))

    def test_timecode(self):
        self.assertEqual(ED.timecode(0, 23.976), "00:00:00:00")
        self.assertEqual(ED.timecode(24 * 61 + 5, 23.976), "00:01:01:05")


def _projeto(pasta, planos_por_video):
    (pasta / "vangogh").mkdir(exist_ok=True)
    doc = {"schema": ES.ESQUEMA_PROJETO, "videos": {}}
    for video, planos in planos_por_video.items():
        (pasta / video).parent.mkdir(parents=True, exist_ok=True)
        (pasta / video).write_bytes(b"x")
        doc["videos"][video] = {"planos": {f"{a}-{b}": {"primeiro": a, "ultimo": b, "hash": R.hash_receita(R.validar(r)),
                                                        "receita": r} for a, b, r in planos}}
    (pasta / "vangogh" / "projeto.json").write_text(json.dumps(doc), encoding="utf8")


class Pacote(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name)
        _projeto(self.pasta, {"A001.mov": [(0, 99, WHEAT), (100, 199, V4)], "sem/B002.mov": [(0, 49, WHEAT)]})

    def tearDown(self):
        self.tmp.cleanup()

    def _sondar(self, relativo):
        if relativo.startswith("sem/"):
            return {**INFO, "primarias": None, "transferencia": None}
        return dict(INFO)

    def test_resolve_pacote(self):
        destino, ind = ED.pacote(self.pasta, "resolve", 33, sondar=self._sondar)
        self.assertEqual([(p["primeiro"], p["ultimo"]) for p in ind["planos"]], [(0, 99), (100, 199)])
        self.assertEqual(len(ind["recusados"]), 1)  # vídeo sem etiqueta e sem declaração
        for p in ind["planos"]:
            dados = (destino / p["lut"]).read_bytes()
            self.assertEqual(L.sha256(dados), p["sha256"])
            self.assertEqual(ED.ler_dialeto(dados)[:2], (33, 1.1))
        self.assertEqual(ind["planos"][1]["tc_entrada"], "00:00:04:04")
        self.assertTrue((destino / "aplicar_no_resolve.py").exists())
        # Mesmo projeto: mesmo pacote, sem erro e sem duplicar.
        destino2, _ = ED.pacote(self.pasta, "resolve", 33, sondar=self._sondar)
        self.assertEqual(destino, destino2)

    def test_premiere_com_declaracao(self):
        destino, ind = ED.pacote(self.pasta, "premiere", 33, {"espaco": "rec709-bt1886", "faixa": "limited",
                                                             "matriz": "bt709"}, sondar=self._sondar)
        self.assertEqual(len(ind["planos"]), 3)
        self.assertEqual({p["dominio"] for p in ind["planos"]}, {1.0})
        leia = (destino / "LEIA-ME.txt").read_text(encoding="utf8")
        self.assertIn("B002.mov", leia)
        self.assertIn("Superbrancos são cortados", leia)

    def test_recusa_sem_planos(self):
        (self.pasta / "vangogh" / "projeto.json").write_text(json.dumps({"schema": ES.ESQUEMA_PROJETO, "videos": {}}))
        with self.assertRaises(ED.EditoresInvalido):
            ED.pacote(self.pasta, "resolve", sondar=self._sondar)
        with self.assertRaises(ED.EditoresInvalido):
            ED.pacote(self.pasta, "kdenlive")


try:
    import numpy as np
    import PyOpenColorIO as OCIO
except ImportError:
    OCIO = None


@unittest.skipUnless(OCIO, "pip install opencolorio numpy")
class LeitoresOCIO(unittest.TestCase):
    """O leitor resolve_cube do OCIO (formato da Blackmagic) e o iridas_cube (Adobe) leem os
    arquivos do pacote e devolvem o mesmo que a LUT do motor, inclusive acima de 1,0."""

    def _aplicar(self, dados, x):
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "l.cube"
            arq.write_bytes(dados)
            cfg = OCIO.Config.CreateRaw()
            proc = cfg.getProcessor(OCIO.FileTransform(src=str(arq), interpolation=OCIO.INTERP_TETRAHEDRAL))
            y = x.copy()
            proc.getDefaultCPUProcessor().applyRGB(y)
            return y

    def test_resolve_e_premiere_iguais_ao_motor(self):
        rng = np.random.default_rng(0)
        for sb, alto in ((True, 1.1), (False, 1.0)):
            cube = _lut(sb)
            x = (rng.random((4000, 3)) * alto).astype(np.float32)
            motor = self._aplicar(cube, x)
            ref = np.array([L.interpolar(tuple(map(float, v)), L.ler_cube_dominio(cube)[0], dominio=alto)
                            for v in x[:300]])
            self.assertLess(np.abs(motor[:300] - ref).max(), 2e-6)
            self.assertLess(np.abs(self._aplicar(ED.cube_resolve(cube), x) - motor).max(), 1e-7)
            if not sb:
                self.assertLess(np.abs(self._aplicar(ED.cube_premiere(cube), x) - motor).max(), 1e-7)

    def test_cabecalho_do_motor_recusado_pelo_leitor_resolve(self):
        # Achado (19/12): TITLE e DOMAIN_* não são do formato da Blackmagic; o OCIO lê o motor
        # pelo leitor iridas. A versão do pacote passa pelo leitor resolve_cube.
        self.assertIn("LUT_3D_INPUT_RANGE", ED.cube_resolve(_lut(True)).decode())


# --- Resolve simulado: só os métodos que o script usa, com o comportamento documentado ---
class Item:
    def __init__(self, nome, caminho, ini, fim):
        self.nome, self.caminho, self.ini, self.fim = nome, caminho, ini, fim
        self.versoes, self.atual, self.luts = ["Version 1"], "Version 1", {}

    def GetName(self): return self.nome
    def GetMediaPoolItem(self): return self if self.caminho else None
    def GetClipProperty(self, k): return self.caminho if k == "File Path" else None
    def GetSourceStartFrame(self): return self.ini  # noqa: E301
    def GetSourceEndFrame(self): return self.fim
    def GetLeftOffset(self): return self.ini
    def GetDuration(self): return self.fim - self.ini + 1
    def GetVersionNameList(self, t): return list(self.versoes)

    def AddVersion(self, nome, t):
        if nome in self.versoes:
            return False
        self.versoes.append(nome)
        return True

    def LoadVersionByName(self, nome, t):
        if nome not in self.versoes:
            return False
        self.atual = nome
        return True

    def SetLUT(self, no, caminho):
        if not (no == 1 and caminho in Resolve.descobertas):
            return False
        self.luts[self.atual] = caminho
        return True


class Grafo:
    def __init__(self, item):
        self.item = item

    def SetLUT(self, no, caminho):
        return Item.SetLUT(self.item, no, caminho)


class Item21(Item):
    """Resolve 21: SetLUT no Graph; o do TimelineItem fica obsoleto (aqui, falha)."""
    def GetNodeGraph(self):
        return Grafo(self)

    def SetLUT(self, no, caminho):
        return False


class ItemAntigo(Item):
    """Resolve sem GetSourceStartFrame: o script cai em GetLeftOffset."""
    @property
    def GetSourceStartFrame(self):
        raise AttributeError("GetSourceStartFrame")


class Resolve:
    descobertas = set()

    def __init__(self, itens, modo="davinciYRGB", pasta_luts=None):
        self.itens, self.modo, self.pasta_luts = itens, modo, pasta_luts

    def GetProjectManager(self): return self
    def GetCurrentProject(self): return self
    def GetCurrentTimeline(self): return self
    def GetSetting(self, k): return self.modo if k == "colorScienceMode" else ""
    def GetSettings(self): return {"colorScienceMode": self.modo}
    def GetTrackCount(self, t): return 2
    def GetItemListInTrack(self, t, i): return self.itens if i == 1 else []

    def RefreshLUTList(self):
        Resolve.descobertas = {os.path.join(r, f) for r, _, fs in os.walk(self.pasta_luts) for f in fs}
        return True


class ScriptResolve(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pasta = Path(self.tmp.name) / "filme"
        self.pasta.mkdir()
        _projeto(self.pasta, {"A001.mov": [(0, 99, WHEAT), (100, 199, V4)]})
        self.destino, self.ind = ED.pacote(self.pasta, "resolve", 33, sondar=lambda r: dict(INFO))
        self.luts = Path(self.tmp.name) / "LUT"
        os.environ["VANGOGH_RESOLVE_LUTS"] = str(self.luts)

    def tearDown(self):
        os.environ.pop("VANGOGH_RESOLVE_LUTS", None)
        self.tmp.cleanup()

    def _rodar(self, resolve, simular=False):
        g = {"__name__": "__console__", "resolve": resolve, "VANGOGH_SIMULAR": simular}
        exec(compile((self.destino / "aplicar_no_resolve.py").read_text(encoding="utf8"), "aplicar", "exec"), g)
        return g["VANGOGH_RESULTADO"]

    def test_aplica_por_plano_em_versao_nova(self):
        a = str(self.pasta / "A001.mov")
        itens = [Item("dentro", a, 10, 60), Item("cruza", a, 90, 130), Item21("nome", r"X:\outro\a001.MOV", 150, 180),
                 Item("outro", "/x/C.mov", 0, 10), Item("sem-midia", "", 0, 5), Item("fora", a, 500, 510),
                 ItemAntigo("antigo", a, 120, 140)]
        rel = self._rodar(Resolve(itens, pasta_luts=str(self.luts)))
        self.assertEqual(rel, {"aplicados": 4, "sem_plano": 3, "cruza_corte": 1, "falhas": 0})
        lut = lambda i: Path(itens[i].luts["VanGogh"]).name  # noqa: E731
        self.assertEqual(lut(0), "A001_000000-000099.cube")
        self.assertEqual(lut(1), "A001_000100-000199.cube")  # 31 quadros no plano 2 contra 10 no 1
        self.assertEqual(lut(2), "A001_000100-000199.cube")
        self.assertEqual(lut(6), "A001_000100-000199.cube")
        self.assertEqual(itens[0].luts.get("Version 1"), None)  # grade original intacto
        copiada = self.luts / "VanGogh" / self.destino.name / "A001_000000-000099.cube"
        self.assertEqual(copiada.read_bytes(), (self.destino / "A001_000000-000099.cube").read_bytes())
        # Rodar de novo reaproveita a versão e não falha.
        self.assertEqual(self._rodar(Resolve(itens, pasta_luts=str(self.luts)))["aplicados"], 4)

    def test_simular_nao_grava(self):
        a = str(self.pasta / "A001.mov")
        itens = [Item("dentro", a, 10, 60)]
        rel = self._rodar(Resolve(itens, pasta_luts=str(self.luts)), simular=True)
        self.assertEqual(rel["aplicados"], 0)
        self.assertFalse(self.luts.exists())
        self.assertEqual(itens[0].luts, {})

    def test_recusa_gerenciamento_de_cor(self):
        for modo in ("davinciYRGBColorManagedv2", "acescct"):
            with self.assertRaises(SystemExit):
                self._rodar(Resolve([], modo=modo, pasta_luts=str(self.luts)))


if __name__ == "__main__":
    unittest.main()
