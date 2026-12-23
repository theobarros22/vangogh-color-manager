# SPDX-License-Identifier: Apache-2.0
"""Estúdio local (Fase B, parte 1): o painel abre o filme por um servidor só da máquina.

`python -m vangogh estudio --pasta L:\\filme` serve o painel (dashboard/) e uma API de
leitura sobre os vídeos daquela pasta. Nada sai da máquina; a única gravação é a LUT
exportada e o projeto (receita por plano), dentro de <pasta>/vangogh/.

Decisões (docs/ESTUDIO.md):
- Escuta só em 127.0.0.1 e recusa pedidos cujo cabeçalho Host não seja o do próprio
  servidor (defesa contra DNS rebinding: uma página externa não lê a API).
- Só arquivos dentro da pasta declarada, resolvidos depois de seguir links simbólicos.
- O quadro chega ao painel como PNG de 8 bits na exibição pedida: sRGB ou Rec.709 BT.1886
  (B.4; cor.js decodifica com a mesma transferência, e os scopes medem códigos Rec.709). A conversão de sinal é a do motor: o FFmpeg (zscale) leva
  Y'CbCr ao R'G'B' planar de faixa total em 16 bits (gbrp16le, sem
  passar pelo swscale), e o Python decodifica pelo espaço do sinal
  (BT.1886, sRGB ou log de câmera), converte as primárias e codifica na exibição (sRGB ou BT.1886). Assim a
  receita vê a mesma luz linear que veria na LUT exportada, a menos da quantização.
- POST /api/clonar e POST /api/pontos calculam uma receita e só a devolvem (não gravam).
- Gravação só por POST (/api/lut, /api/luts, /api/projeto, /api/igualar, /api/editores, /api/filme), com o token que o servidor sorteia ao iniciar (lido pelo
  painel em /api/estudio; outra origem não o lê), Origin igual à do servidor e corpo JSON.
  As LUTs vão para <pasta>/vangogh/ e nunca sobrescrevem um arquivo diferente. A receita de
  cada plano fica em <pasta>/vangogh/projeto.json (a versão anterior em projeto.anterior.json).
- Valores fora de [0, 1] na luz linear (superbrancos, log acima do branco, cores fora do
  BT.709) são cortados na exibição e contados no cabeçalho X-VanGogh-Fora.
"""
import atexit
import base64
import json
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
from array import array
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import __version__
from . import espacos as E
from . import filme as F
from . import lut as L
from . import png as P
from . import receita as R
from . import transferencia as T
from . import video as V

# No executável (PyInstaller), o painel vai junto, em sys._MEIPASS/dashboard.
PAINEL = (Path(getattr(sys, "_MEIPASS")) / "dashboard" if getattr(sys, "frozen", False)
          else Path(__file__).resolve().parent.parent / "dashboard")
EXTENSOES = {".mov", ".mp4", ".mxf", ".mkv", ".m4v", ".avi", ".mts", ".m2ts"}
LARGURA_PADRAO = 1600
LARGURA_MAX = 3840
# Espaços que o painel sabe exibir: os de tela e os de câmera (log só como entrada).
ESPACOS_ENTRADA = tuple(V.TRC)


class EstudioInvalido(ValueError):
    pass


def _tabela_decodificar(espaco_sinal):
    """Código de 16 bits (0..65535) -> luz linear do canal, pela transferência do espaço."""
    dec = T.TRANSFERENCIAS[E.espaco(espaco_sinal)["transfer"]][1]
    return [dec(i / 65535.0) for i in range(65536)]


# Exibição do painel: sRGB (padrão das imagens) ou Rec.709 BT.1886 (sinal de vídeo, scopes
# em códigos Rec.709). Mesmos nomes de vangogh.espacos e de VanGoghCor.setTransfer.
EXIBICOES = {"srgb": "srgb", "bt1886": "rec709-bt1886"}


def _codificador8(exibicao):
    cod = T.TRANSFERENCIAS[E.espaco(EXIBICOES[exibicao])["transfer"]][0]

    def c8(v):
        if not v > 0.0:  # também pega NaN
            return 0
        if v >= 1.0:
            return 255
        return int(cod(v) * 255.0 + 0.5)
    return c8


def _codificar_srgb8(v):
    return _codificador8("srgb")(v)


_TABELAS = {}
_TRAVA_TABELAS = threading.Lock()


def _tabelas(espaco_sinal, exibicao="srgb"):
    """(decodificação 16 bits -> linear, tabela direta 16 bits -> 8 bits exibidos ou None), em cache."""
    with _TRAVA_TABELAS:
        if (espaco_sinal, exibicao) not in _TABELAS:
            dec = _tabela_decodificar(espaco_sinal)
            mesmo_gamut = E.espaco(espaco_sinal)["primaries"] == "bt709"
            c8 = _codificador8(exibicao)
            direta = bytes(c8(v) for v in dec) if mesmo_gamut else None
            _TABELAS[espaco_sinal, exibicao] = (dec, direta)
        return _TABELAS[espaco_sinal, exibicao]


def sinal16_para_srgb8(amostras, espaco_sinal, exibicao="srgb"):
    """R'G'B' de 16 bits intercalado -> (bytes de 8 bits da exibição, pixels fora de [0, 1] no linear).

    Mesma cadeia de `espacos.Conversor(espaco_sinal, EXIBICOES[exibicao])`, com a saída
    cortada e arredondada para 8 bits. Para primárias BT.709 a conversão é por canal
    (tabela direta); nas gamas de câmera passa pela matriz para BT.709.
    """
    if exibicao not in EXIBICOES:
        raise EstudioInvalido(f"exibição {exibicao!r} inválida; aceitas: {', '.join(EXIBICOES)}")
    dec, direta = _tabelas(espaco_sinal, exibicao)
    c8 = _codificador8(exibicao)
    fora = 0
    if direta is not None:
        saida = bytes(direta[c] for c in amostras)
        for i in range(0, len(amostras), 3):
            if (not 0.0 <= dec[amostras[i]] <= 1.0 or not 0.0 <= dec[amostras[i + 1]] <= 1.0
                    or not 0.0 <= dec[amostras[i + 2]] <= 1.0):
                fora += 1
        return saida, fora
    (a, b, c), (d, e, f), (g, h, k) = E.matriz_conversao(espaco_sinal, "srgb")
    saida = bytearray(len(amostras))
    for i in range(0, len(amostras), 3):
        r, gg, bb = dec[amostras[i]], dec[amostras[i + 1]], dec[amostras[i + 2]]
        lr, lg, lb = a * r + b * gg + c * bb, d * r + e * gg + f * bb, g * r + h * gg + k * bb
        if not (0.0 <= lr <= 1.0 and 0.0 <= lg <= 1.0 and 0.0 <= lb <= 1.0):
            fora += 1
        saida[i], saida[i + 1], saida[i + 2] = c8(lr), c8(lg), c8(lb)
    return bytes(saida), fora


def dimensoes(largura, altura, maximo):
    """Reduz para o lado maior <= `maximo`, mantendo a proporção e dimensões pares."""
    s = min(1.0, maximo / max(largura, altura))
    w = max(2, int(round(largura * s / 2)) * 2)
    h = max(2, int(round(altura * s / 2)) * 2)
    return w, h


def quadro_png(arquivo, indice, largura=LARGURA_PADRAO, declarado=None, info=None, exibicao="srgb", saltar=True):
    """Quadro `indice` como PNG de 8 bits na exibição pedida. Devolve (png, metadados)."""
    info = info or V.sondar(arquivo)
    sig = V.sinal(info, declarado)
    indice = int(indice)
    if indice < 0 or (info.get("quadros") and indice >= info["quadros"]):
        raise V.VideoInvalido(f"quadro {indice} fora do vídeo ({info.get('quadros')} quadros)")
    w, h = dimensoes(info["largura"], info["altura"], max(16, min(LARGURA_MAX, int(largura))))
    t = V.TRC[sig["espaco"]][0]
    # Na resolução original, o grafo é o mesmo de video.quadros_rgb (mesma conversão de croma).
    # Reduzido, escala no próprio zscale (spline36), só para a prévia; a LUT exportada
    # continua valendo para a resolução cheia.
    tamanho = "" if (w, h) == (info["largura"], info["altura"]) else f"w={w}:h={h}:filter=spline36:"
    conv = (f"zscale={tamanho}primariesin=709:primaries=709:"
            f"transferin={t}:transfer={t}:matrixin={V.MATRIZ_ZSCALE[sig['matriz']]}:"
            f"rangein={sig['faixa']}:range=full")
    # Salto: com -ss antes de -i o FFmpeg decodifica a partir do quadro-chave anterior, em vez
    # de decodificar o clipe inteiro até o quadro pedido (9,8 s para o fim de um clipe de 53 s
    # da ZV-E10, medido). Pede meio quadro antes do alvo, para o arredondamento do tempo não
    # pular o quadro; o primeiro quadro que sai é o pedido (D68). Sem cadência conhecida, ou
    # no quadro 0, usa select pela contagem de quadros.
    fps = Fraction(info.get("fps") or "0/1")
    if saltar and indice > 0 and fps > 0:
        entrada = ["-ss", f"{float((indice - Fraction(1, 2)) / fps):.6f}", "-i", str(arquivo)]
        selecao = ""
    else:
        entrada = ["-i", str(arquivo)]
        selecao = f"select='eq(n\\,{indice})',"
    # Contagem de fora da faixa: em transferências de tela (sRGB, BT.1886) a luz linear sai de
    # [0, 1] só quando o sinal sai, mas gbrp16le já chega cortado. Uma segunda saída em
    # gbrpf32le (mesma decodificação, split) conta superbrancos e negativos antes do corte.
    # Em log, o sinal cortado em [0, 1] já decodifica fora de [0, 1] e a tabela conta.
    contar_float = sig["espaco"] not in E.LOG_CAMERA
    tmp_float = None
    if contar_float:
        fd, tmp_float = tempfile.mkstemp(prefix="vangogh-quadro-", suffix=".f32")
        os.close(fd)
        # Um zscale por ramo: com um só, o FFmpeg negocia um formato inteiro e o ramo float
        # chegaria cortado (medido). O vídeo é decodificado uma vez só.
        grafo = (f"[0:v:0]{selecao}split=2[a][b];[a]{conv},format=gbrp16le[o16];"
                 f"[b]{conv},format=gbrpf32le[o32]")
        saidas = ["-filter_complex", grafo, "-map", "[o16]", "-fps_mode", "passthrough", "-frames:v", "1",
                  "-f", "rawvideo", "-", "-map", "[o32]", "-fps_mode", "passthrough", "-frames:v", "1",
                  "-f", "rawvideo", "-y", tmp_float]
    else:
        saidas = ["-map", "0:v:0", "-vf", f"{selecao}{conv},format=gbrp16le", "-fps_mode", "passthrough",
                  "-frames:v", "1", "-f", "rawvideo", "-"]
    try:
        p = subprocess.run([V.ferramenta("ffmpeg"), "-v", "error", "-nostdin", *entrada, *saidas],
                           capture_output=True, timeout=600)
        if p.returncode:
            raise V.VideoInvalido(f"ffmpeg falhou: {p.stderr.decode('utf8', 'replace')[-300:]}")
        if len(p.stdout) != w * h * 6:
            raise V.VideoInvalido(f"quadro {indice} não foi lido ({len(p.stdout)} bytes)")
        n = w * h
        fora_sinal = None
        if contar_float:
            f32 = array("f")
            with open(tmp_float, "rb") as fh:
                f32.frombytes(fh.read())
            if len(f32) != 3 * n:
                raise V.VideoInvalido(f"quadro {indice}: leitura em ponto flutuante incompleta")
            if sys.byteorder == "big":
                f32.byteswap()
            fora_idx = set()
            for k in range(3):
                plano = f32[k * n:(k + 1) * n]
                if min(plano) < 0.0 or max(plano) > 1.0:
                    fora_idx.update(i for i, v in enumerate(plano) if v < 0.0 or v > 1.0)
            fora_sinal = len(fora_idx)
    finally:
        if tmp_float and os.path.exists(tmp_float):
            os.unlink(tmp_float)
    planos = array("H")
    planos.frombytes(p.stdout)
    if sys.byteorder == "big":
        planos.byteswap()
    # gbrp16le: planos na ordem G, B, R; o painel quer R, G, B intercalados.
    amostras = array("H", bytes(6 * n))
    amostras[0::3], amostras[1::3], amostras[2::3] = planos[2 * n:], planos[:n], planos[n:2 * n]
    rgb8, fora = sinal16_para_srgb8(amostras, sig["espaco"], exibicao)
    if fora_sinal is not None:
        fora = fora_sinal
    meta = {"arquivo": Path(arquivo).name, "quadro": indice, "largura": w, "altura": h, "exibicao": exibicao,
            "largura_original": info["largura"], "altura_original": info["altura"],
            "sinal": sig, "fora_da_faixa": fora}
    return P.gravar(w, h, 8, 3, rgb8), meta


TAMANHOS_LUT = (33, 65)
SAIDA_TELA = "rec709-bt1886"
CORPO_MAX = 1 << 20
MAX_REFERENCIAS = 15  # 128 px de lado em base64: cabem no corpo máximo
MAX_NUVENS = 64  # cada uma ocupa alguns MB
ESQUEMA_PROJETO = "vangogh.estudio-projeto/1"


def _gravar_novo(destino, dados):
    """Grava `dados` em `destino` sem sobrescrever outro conteúdo; mesmo conteúdo é aceito."""
    if destino.exists():
        if destino.read_bytes() == dados:
            return destino
        raise EstudioInvalido(f"{destino.name} já existe com outro conteúdo")
    tmp = destino.with_name(f".{destino.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_bytes(dados)
    try:
        os.link(tmp, destino)  # falha se o destino surgiu nesse meio tempo: nada é sobrescrito
    except FileExistsError:
        if destino.read_bytes() != dados:
            raise EstudioInvalido(f"{destino.name} já existe com outro conteúdo") from None
    finally:
        tmp.unlink()
    return destino


def _segmento(texto):
    """Nome de pasta seguro a partir do nome do vídeo."""
    limpo = re.sub(r"[^\w.-]+", "_", texto, flags=re.UNICODE).strip("._")
    return limpo[:80] or "video"


class Estudio:
    """Estado do servidor: pasta raiz, token de gravação e caches (sondagem e planos)."""

    def __init__(self, pasta):
        self.pasta = Path(pasta).resolve(strict=True)
        if not self.pasta.is_dir():
            raise EstudioInvalido(f"{pasta} não é uma pasta")
        self.token = secrets.token_urlsafe(24)
        self._sondas, self._planos, self._nuvens = {}, {}, {}
        self._trava = threading.Lock()
        self._trava_projeto = threading.Lock()
        self._filme, self._parar_filme = {"estado": "nenhum"}, threading.Event()

    def pasta_saida(self, *partes):
        """<pasta>/vangogh/...; recusa se um link ou junção levar a gravação para fora da pasta."""
        alvo = self.pasta.joinpath("vangogh", *partes)
        if self.pasta not in alvo.resolve().parents:
            raise EstudioInvalido("a pasta vangogh é um link para fora da pasta do estúdio; nada foi gravado")
        return alvo

    # --- Projeto do filme: receita por plano -------------------------------------------
    @property
    def arquivo_projeto(self):
        return self.pasta_saida() / "projeto.json"

    def _ler_projeto(self):
        if not self.arquivo_projeto.exists():
            return {"schema": ESQUEMA_PROJETO, "videos": {}}
        doc = json.loads(self.arquivo_projeto.read_text(encoding="utf8"))
        if not isinstance(doc, dict) or doc.get("schema") != ESQUEMA_PROJETO or not isinstance(doc.get("videos"), dict):
            raise EstudioInvalido(f"{self.arquivo_projeto.name} não é um projeto {ESQUEMA_PROJETO}")
        return doc

    def _gravar_projeto(self, doc):
        """Grava o projeto atomicamente; a versão anterior fica em projeto.anterior.json."""
        self.arquivo_projeto.parent.mkdir(parents=True, exist_ok=True)
        dados = (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1, allow_nan=False) + "\n").encode("utf8")
        tmp = self.arquivo_projeto.with_name(f".projeto.{secrets.token_hex(4)}.tmp")
        tmp.write_bytes(dados)
        if self.arquivo_projeto.exists():
            os.replace(self.arquivo_projeto, self.arquivo_projeto.with_name("projeto.anterior.json"))
        os.replace(tmp, self.arquivo_projeto)

    def projeto(self, relativo):
        """Receitas guardadas para os planos de um vídeo: {"a-b": {primeiro, ultimo, hash, receita}}."""
        self.resolver(relativo)
        with self._trava_projeto:
            return self._ler_projeto()["videos"].get(relativo, {}).get("planos", {})

    def guardar(self, pedido):
        """Guarda (ou remove, com receita null) a mesma receita em um ou mais planos do vídeo."""
        if not isinstance(pedido, dict) or not isinstance(pedido.get("arquivo"), str):
            raise EstudioInvalido("informe o arquivo")
        relativo = pedido["arquivo"]
        info = self.sondar(relativo)
        planos = pedido.get("planos")
        if not isinstance(planos, list) or not 0 < len(planos) <= 10000:
            raise EstudioInvalido("informe a lista de planos")
        for plano in planos:
            self._conferir_plano(plano, info)
        rec = None if pedido.get("receita") is None else R.validar(pedido["receita"])
        with self._trava_projeto:
            doc = self._ler_projeto()
            mapa = doc["videos"].setdefault(relativo, {"planos": {}})["planos"]
            for plano in planos:
                chave = f"{plano['primeiro']}-{plano['ultimo']}"
                if rec is None:
                    mapa.pop(chave, None)
                else:
                    mapa[chave] = {"primeiro": plano["primeiro"], "ultimo": plano["ultimo"],
                                   "hash": R.hash_receita(rec), "receita": rec}
            if not mapa:
                doc["videos"].pop(relativo, None)
            self._gravar_projeto(doc)
            return doc["videos"].get(relativo, {}).get("planos", {})

    def exportar_luts(self, pedido):
        """LUT de cada plano do vídeo que tem receita guardada no projeto."""
        if not isinstance(pedido, dict) or not isinstance(pedido.get("arquivo"), str):
            raise EstudioInvalido("informe o arquivo")
        guardados = self.projeto(pedido["arquivo"])
        if not guardados:
            raise EstudioInvalido("nenhum plano deste vídeo tem receita guardada")
        base = {k: pedido[k] for k in ("arquivo", "tamanho", "superbrancos", "espaco", "faixa", "matriz") if k in pedido}
        saida = []
        for item in sorted(guardados.values(), key=lambda p: p["primeiro"]):
            r = self.exportar_lut({**base, "receita": item["receita"],
                                   "plano": {"primeiro": item["primeiro"], "ultimo": item["ultimo"]}})
            saida.append({"primeiro": item["primeiro"], "ultimo": item["ultimo"], **r})
        return {"luts": saida}

    # --- Render do filme: um por vez, em segundo plano ------------------------------------
    def filme(self):
        """Andamento do último render pedido."""
        with self._trava:
            return dict(self._filme)

    def _marcar_filme(self, **campos):
        with self._trava:
            self._filme.update(campos)

    def renderizar(self, pedido, esperar=False):
        """Começa o render do vídeo inteiro com a receita guardada de cada plano.

        Grava em <pasta>/vangogh/filmes/. As receitas são as do projeto neste instante: mexer
        nelas durante o render só vale para o próximo. `esperar` roda na própria thread (CLI).
        """
        if not isinstance(pedido, dict) or not isinstance(pedido.get("arquivo"), str):
            raise EstudioInvalido("informe o arquivo")
        relativo, codec, tamanho = pedido["arquivo"], pedido.get("codec", "prores"), pedido.get("tamanho", 33)
        if not isinstance(codec, str) or codec not in V.CODECS:
            raise EstudioInvalido(f"codec deve ser um de {', '.join(V.CODECS)}")
        if type(tamanho) is not int or tamanho not in TAMANHOS_LUT:
            raise EstudioInvalido(f"tamanho deve ser {' ou '.join(map(str, TAMANHOS_LUT))}")
        alvo = self.resolver(relativo)
        info = F.sondar(alvo)
        declarado = {k: pedido[k] for k in ("espaco", "faixa", "matriz") if pedido.get(k)}
        _declarado({k: [v] for k, v in declarado.items()})
        sig = V.sinal(info, declarado or None)
        log = sig["espaco"] in E.LOG_CAMERA
        superbrancos = bool(pedido.get("superbrancos")) and not log
        planos = list(self.projeto(relativo).values())
        trechos, vazios = F.planejar(info, planos, log)
        marca = F.identificador(trechos, tamanho, superbrancos, sig).split(":")[1][:12]
        pasta = self.pasta_saida("filmes")
        saida = pasta / f"{_segmento(Path(relativo).stem)}-{marca}-{codec}{V.CODECS[codec]['ext'][0]}"
        rel = saida.relative_to(self.pasta).as_posix()
        if saida.exists():
            raise EstudioInvalido(f"este filme já foi renderizado com estas receitas: {rel}")
        with self._trava:
            if self._filme["estado"] == "rodando":
                raise EstudioInvalido(f"já há um render em andamento ({self._filme['arquivo']})")
            self._parar_filme.clear()
            self._filme = {"estado": "rodando", "arquivo": relativo, "saida": rel, "etapa": "luts", "feito": 0, "total": 0,
                           "planos": len(planos), "sem_receita": [{"primeiro": a, "ultimo": b} for a, b in vazios]}

        def rodar():
            try:
                pasta.mkdir(parents=True, exist_ok=True)
                man = F.renderizar(alvo, saida, planos, codec, declarado or None, None, tamanho, superbrancos,
                                   lambda e, f, t: self._marcar_filme(etapa=e, feito=f, total=t), self._parar_filme.is_set)
                self._marcar_filme(estado="pronto", tempo_s=man["tempo_s"], bytes=man["saida"]["bytes"],
                                   quadros=man["saida"]["quadros"], sem_receita=man["sem_receita"])
            except F.FilmeCancelado as e:
                self._marcar_filme(estado="cancelado", erro=str(e))
            except (EstudioInvalido, V.VideoInvalido, L.LutInvalida, E.EspacoInvalido) as e:
                self._marcar_filme(estado="falhou", erro=str(e))
            except Exception as e:  # noqa: BLE001 - o painel precisa saber que o render parou
                self._marcar_filme(estado="falhou", erro=f"{type(e).__name__}: {e}")
        if esperar:
            rodar()
        else:
            self._thread_filme = threading.Thread(target=rodar, name="vangogh-filme", daemon=True)
            self._thread_filme.start()
            atexit.register(self.cancelar_filme, True)  # fechar o estúdio não deixa o FFmpeg órfão
        return self.filme()

    def cancelar_filme(self, esperar=False):
        self._parar_filme.set()
        if esperar:
            self._thread_filme.join(10)
        return self.filme()

    def pacote_editor(self, pedido):
        """Pacote de LUTs por plano para Resolve ou Premiere (Fase D.1, vangogh/editores.py)."""
        from . import editores as ED
        if not isinstance(pedido, dict):
            raise EstudioInvalido("corpo deve ser um objeto JSON")
        declarado = {k: pedido[k] for k in ("espaco", "faixa", "matriz") if pedido.get(k)}
        _declarado({k: [v] for k, v in declarado.items()})
        with self._trava_projeto:
            destino, indice = ED.pacote(self.pasta, pedido.get("alvo"), pedido.get("tamanho", 33),
                                        declarado or None, sondar=self.sondar)
        return {"pasta": destino.relative_to(self.pasta).as_posix(), "planos": len(indice["planos"]),
                "recusados": indice["recusados"], "avisos": indice["avisos"],
                "script": (destino / "aplicar_no_resolve.py").as_posix() if indice["alvo"] == "resolve" else None}

    def clonar(self, pedido):
        """Receita v3 estimada das referências enviadas pelo painel (imagens reduzidas).

        `referencias`: [{"largura", "altura", "rgb": base64 de R, G, B em 8 bits}]. A origem são
        os `planos` informados (o quadro do meio de cada um, até 12) ou 8 quadros espalhados pelo
        vídeo. Não grava nada: a receita volta para o painel.
        """
        from . import clonar_curvas as CC
        if not isinstance(pedido, dict) or not isinstance(pedido.get("arquivo"), str):
            raise EstudioInvalido("informe o arquivo")
        refs = pedido.get("referencias")
        if not isinstance(refs, list) or not 1 <= len(refs) <= MAX_REFERENCIAS:
            raise EstudioInvalido(f"envie de 1 a {MAX_REFERENCIAS} imagens de referência")
        quadros_ref = []
        for i, ref in enumerate(refs):
            w, h = (ref.get("largura"), ref.get("altura")) if isinstance(ref, dict) else (None, None)
            if not all(type(v) is int and 1 <= v <= 256 for v in (w, h)) or not isinstance(ref.get("rgb"), str):
                raise EstudioInvalido(f"referência {i + 1} inválida")
            try:
                dados = base64.b64decode(ref["rgb"], validate=True)
            except ValueError:
                raise EstudioInvalido(f"referência {i + 1}: base64 inválido") from None
            if len(dados) != 3 * w * h:
                raise EstudioInvalido(f"referência {i + 1}: esperados {3 * w * h} bytes, vieram {len(dados)}")
            v = [b / 255 for b in dados]
            quadros_ref.append(V.sem_tarjas({"largura": w, "altura": h, "rgb": list(zip(v[::3], v[1::3], v[2::3]))}))
        info = self.sondar(pedido["arquivo"])
        declarado = {k: pedido[k] for k in ("espaco", "faixa", "matriz") if pedido.get(k)}
        _declarado({k: [v] for k, v in declarado.items()})
        planos, indices = pedido.get("planos"), None
        if planos:
            if not isinstance(planos, list):
                raise EstudioInvalido("planos deve ser uma lista")
            for p in planos:
                self._conferir_plano(p, info)
            passo = max(1.0, len(planos) / 12)
            escolhidos = [planos[int(i * passo)] for i in range(int(len(planos) / passo))]
            indices = [(p["primeiro"] + p["ultimo"]) // 2 for p in escolhidos]
        _, origem = V.amostras_reduzidas(self.resolver(pedido["arquivo"]), indices, declarado=declarado or None)
        r = CC.de_referencia([V.sem_tarjas(q) for q in origem], quadros_ref)
        return {k: r[k] for k in ("receita", "veredito", "motivo", "avisos", "quadros_origem", "quadros_referencia")}

    def _nuvem(self, relativo, plano, declarado):
        """Cores de um plano para `igualar`, em cache: a referência serve a todos os planos da cena."""
        from . import igualar as G
        alvo = self.resolver(relativo)
        chave = (self._chave(alvo), plano["primeiro"], plano["ultimo"], tuple(sorted((declarado or {}).items())))
        with self._trava:
            if chave in self._nuvens:
                return self._nuvens[chave]
        nuvem = G.nuvem_do_plano(alvo, plano["primeiro"], plano["ultimo"], declarado)
        with self._trava:
            while len(self._nuvens) >= MAX_NUVENS:
                self._nuvens.pop(next(iter(self._nuvens)))
            self._nuvens[chave] = nuvem
        return nuvem

    def igualar(self, pedido):
        """Leva o look do plano de referência aos planos da cena, cada um com a própria correção.

        `referencia`: {"arquivo", "primeiro", "ultimo"}; `receita`: o look aprovado nela, que também
        fica guardado nela. `alvo`: {"arquivo", "planos"}; sem `planos`, todos os do vídeo. Planos
        com receita guardada à mão só mudam com `substituir`; os igualados antes são refeitos. A
        correção sai sempre do material original, então repetir não acumula.
        """
        from . import igualar as G
        ref, alvo = (pedido.get("referencia"), pedido.get("alvo")) if isinstance(pedido, dict) else (None, None)
        if not all(isinstance(d, dict) and isinstance(d.get("arquivo"), str) for d in (ref, alvo)):
            raise EstudioInvalido("informe a referência e o alvo")
        look = R.validar(pedido.get("receita"))
        declarado = {k: pedido[k] for k in ("espaco", "faixa", "matriz") if pedido.get(k)}
        _declarado({k: [v] for k, v in declarado.items()})
        ref = {k: ref.get(k) for k in ("arquivo", "primeiro", "ultimo")}
        info_ref = self.sondar(ref["arquivo"])
        self._conferir_plano(ref, info_ref)
        info = self.sondar(alvo["arquivo"])
        # O sinal declarado vale para o vídeo da referência; outro vídeo só o usa se não tiver etiquetas.
        dec_alvo = declarado if alvo["arquivo"] == ref["arquivo"] or not info["sinal"] else None
        planos = alvo.get("planos")
        if planos is None:
            planos = self.planos(alvo["arquivo"])
        if not isinstance(planos, list) or not 0 < len(planos) <= 10000:
            raise EstudioInvalido("informe a lista de planos")
        for p in planos:
            self._conferir_plano(p, info)
        G.compor({"ev": 0.0, "ganhos": [1.0, 1.0, 1.0]}, look)  # recusa um look incompatível antes de ler vídeo
        nuvem_ref = self._nuvem(ref["arquivo"], ref, declarado or None)
        guardados = self.projeto(alvo["arquivo"])
        resultados, novos = [], {}
        for p in planos:
            item = {"primeiro": p["primeiro"], "ultimo": p["ultimo"]}
            chave = f"{p['primeiro']}-{p['ultimo']}"
            if alvo["arquivo"] == ref["arquivo"] and (p["primeiro"], p["ultimo"]) == (ref["primeiro"], ref["ultimo"]):
                continue
            resultados.append(item)
            if self._feito_a_mao(guardados.get(chave)) and not pedido.get("substituir"):
                item.update(estado="mantido", motivo="receita guardada à mão")
                continue
            try:
                c = G.estimar(self._nuvem(alvo["arquivo"], p, dec_alvo or None), nuvem_ref)
                rec = G.compor(c, look)
            except (G.IgualarInvalido, V.VideoInvalido) as e:
                item.update(estado="recusado", motivo=str(e))
                continue
            item.update(estado="igualado", **c)
            novos[chave] = {**{k: item[k] for k in ("primeiro", "ultimo")}, "hash": R.hash_receita(rec), "receita": rec,
                            "igualado": {"referencia": ref, **c}}
        with self._trava_projeto:
            doc = self._ler_projeto()
            mapa = doc["videos"].setdefault(alvo["arquivo"], {"planos": {}})["planos"]
            for chave, novo in novos.items():
                # O usuário pode ter guardado o plano à mão durante a conta.
                if mapa.get(chave) != guardados.get(chave) and self._feito_a_mao(mapa.get(chave)):
                    item = next(r for r in resultados if f"{r['primeiro']}-{r['ultimo']}" == chave)
                    item.update(estado="mantido", motivo="receita guardada à mão durante a conta")
                    continue
                mapa[chave] = novo
            chave_ref = f"{ref['primeiro']}-{ref['ultimo']}"
            da_ref = doc["videos"].setdefault(ref["arquivo"], {"planos": {}})["planos"]
            if da_ref.get(chave_ref, {}).get("hash") != R.hash_receita(look) or "igualado" in da_ref[chave_ref]:
                da_ref[chave_ref] = {"primeiro": ref["primeiro"], "ultimo": ref["ultimo"],
                                     "hash": R.hash_receita(look), "receita": look}
            doc["videos"] = {k: v for k, v in doc["videos"].items() if v.get("planos")}
            self._gravar_projeto(doc)
        return {"arquivo": alvo["arquivo"], "resultados": resultados, "planos": self.projeto(ref["arquivo"])}

    @staticmethod
    def igualar_pontos(pedido):
        """Look com a correção que iguala as superfícies apontadas. Não grava: a receita volta para o painel.

        `pares`: [[cor na referência, cor no plano]], em luz linear BT.709 do material original.
        """
        from . import igualar as G
        pares = pedido.get("pares") if isinstance(pedido, dict) else None
        if not isinstance(pares, list) or not all(
                isinstance(par, list) and len(par) == 2 and all(
                    isinstance(cor, list) and len(cor) == 3 and all(type(c) in (int, float) and 0 <= c <= 1 for c in cor)
                    for cor in par) for par in pares):
            raise EstudioInvalido("pares deve ser uma lista de [[R, G, B], [R, G, B]] entre 0 e 1")
        c = G.de_pontos(pares)
        return {**c, "receita": G.compor(c, R.validar(pedido.get("receita")))}

    @staticmethod
    def _feito_a_mao(guardado):
        return guardado is not None and "igualado" not in guardado

    @staticmethod
    def _conferir_plano(plano, info):
        if (not isinstance(plano, dict) or not all(type(plano.get(k)) is int and plano[k] >= 0
                                                   for k in ("primeiro", "ultimo"))
                or plano["ultimo"] < plano["primeiro"]
                or (info.get("quadros") and plano["ultimo"] >= info["quadros"])):
            raise EstudioInvalido("plano deve ter primeiro <= último dentro do vídeo")

    def exportar_lut(self, pedido):
        """LUT da receita para o sinal do vídeo (ou do plano), gravada em <pasta>/vangogh/.

        Entrada = sinal do vídeo (etiqueta ou declarado). Saída = o mesmo sinal, ou Rec.709
        BT.1886 com altas luzes suaves quando a entrada é log de câmera (log só entra).
        Grava a LUT, o manifesto e a receita; devolve os caminhos relativos à pasta.
        """
        if not isinstance(pedido, dict):
            raise EstudioInvalido("corpo deve ser um objeto JSON")
        relativo = pedido.get("arquivo")
        if not isinstance(relativo, str):
            raise EstudioInvalido("informe o arquivo")
        info = self.sondar(relativo)
        declarado = {k: pedido[k] for k in ("espaco", "faixa", "matriz") if pedido.get(k)}
        _declarado({k: [v] for k, v in declarado.items()})
        sig = V.sinal(info, declarado or None)
        tamanho = pedido.get("tamanho", 33)
        if tamanho not in TAMANHOS_LUT:
            raise EstudioInvalido(f"tamanho deve ser {' ou '.join(map(str, TAMANHOS_LUT))}")
        plano = pedido.get("plano")
        if plano is not None:
            self._conferir_plano(plano, info)
        rec = R.validar(pedido.get("receita"))
        entrada = sig["espaco"]
        log = entrada in E.LOG_CAMERA
        saida = SAIDA_TELA if log else entrada
        superbrancos = bool(pedido.get("superbrancos")) and not log
        nome, dados, man = L.exportar(rec, tamanho, "suave" if log else "recortar", "tetraedrica",
                                      entrada, saida, superbrancos=superbrancos)
        man["source"] = {"video": relativo, "signal": sig,
                         "shot": None if plano is None else {"first_frame": plano["primeiro"],
                                                             "last_frame": plano["ultimo"]}}
        trecho = "video-inteiro" if plano is None else f"plano-{plano['primeiro']:06d}-{plano['ultimo']:06d}"
        # Uma pasta por receita (hash canônico): editar e exportar de novo nunca colide.
        marca = man["recipe"]["hash"].split(":")[1][:12]
        pasta = self.pasta_saida(_segmento(Path(relativo).stem), trecho, marca)
        pasta.mkdir(parents=True, exist_ok=True)
        cube = _gravar_novo(pasta / nome, dados)
        manifesto = _gravar_novo(pasta / (nome[:-5] + ".manifest.json"),
                                 L.serializar_manifesto(man).encode("utf8"))
        receita = _gravar_novo(pasta / f"{rec['id']}-r{rec['revision']}.vangogh.json",
                               R.serializar(rec).encode("utf8"))
        rel = lambda c: c.relative_to(self.pasta).as_posix()  # noqa: E731
        return {"lut": rel(cube), "manifesto": rel(manifesto), "receita": rel(receita),
                "entrada": entrada, "saida": saida, "tamanho": tamanho,
                "fidelidade": man["transform"]["fidelity"], "nao_levado": man["transform"]["not_carried"]}

    def resolver(self, relativo):
        """Caminho relativo à pasta -> arquivo real; recusa o que sair dela."""
        if not relativo or "\x00" in relativo:
            raise EstudioInvalido("informe o arquivo")
        alvo = (self.pasta / relativo).resolve()
        if alvo != self.pasta and self.pasta not in alvo.parents:
            raise EstudioInvalido("arquivo fora da pasta do estúdio")
        if not alvo.is_file():
            raise EstudioInvalido(f"{relativo} não existe")
        return alvo

    def _chave(self, alvo):
        st = alvo.stat()
        return (str(alvo), st.st_size, st.st_mtime_ns)

    def midias(self):
        itens = []
        for raiz, pastas, arquivos in os.walk(self.pasta):
            pastas[:] = sorted(p for p in pastas if not p.startswith("."))
            for nome in sorted(arquivos):
                if Path(nome).suffix.lower() in EXTENSOES and not nome.startswith("."):
                    relativo = (Path(raiz) / nome).relative_to(self.pasta).as_posix()
                    try:
                        itens.append({"arquivo": relativo, "bytes": self.resolver(relativo).stat().st_size})
                    except (EstudioInvalido, OSError):
                        continue  # link quebrado ou para fora da pasta: não abriria mesmo
        return itens

    def sondar(self, relativo):
        alvo = self.resolver(relativo)
        chave = self._chave(alvo)
        with self._trava:
            if chave in self._sondas:
                return self._sondas[chave]
        info = V.sondar(alvo)
        info["arquivo"] = relativo
        try:
            info["sinal"], info["sinal_erro"] = V.sinal(info), None
        except V.VideoInvalido as e:
            info["sinal"], info["sinal_erro"] = None, str(e)
        with self._trava:
            self._sondas[chave] = info
        return info

    def planos(self, relativo):
        alvo = self.resolver(relativo)
        chave = self._chave(alvo)
        with self._trava:
            if chave in self._planos:
                return self._planos[chave]
        self.sondar(relativo)  # recusa listas que apontam para outros arquivos
        lista = [{"primeiro": a, "ultimo": b} for a, b in V.planos(alvo)]
        with self._trava:
            self._planos[chave] = lista
        return lista

    def quadro(self, relativo, indice, largura, declarado, exibicao="srgb"):
        alvo = self.resolver(relativo)
        info = dict(self.sondar(relativo))
        return quadro_png(alvo, indice, largura, declarado, info, exibicao)


def _declarado(q):
    d = {}
    for chave, valores in (("espaco", ESPACOS_ENTRADA), ("faixa", ("limited", "full")),
                           ("matriz", tuple(V.MATRIZ_ZSCALE))):
        v = q.get(chave, [""])[0]
        if v:
            if v not in valores:
                raise EstudioInvalido(f"{chave} {v!r} inválido; aceitos: {', '.join(valores)}")
            d[chave] = v
    return d or None


# O painel só carrega o que o próprio estúdio serve, não fala com a rede e não abre em iframe.
CSP = ("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; img-src 'self' blob: data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")


def criar_handler(estudio, painel=PAINEL):
    painel = Path(painel).resolve()

    class Handler(BaseHTTPRequestHandler):
        server_version = f"VanGogh/{__version__}"
        timeout = 60  # espera no socket (não na conta): conexão parada não prende a thread

        def log_message(self, fmt, *args):  # silencioso; o terminal mostra só erros
            pass

        def _host_ok(self):
            porta = self.server.server_address[1]
            return self.headers.get("Host", "") in (f"127.0.0.1:{porta}", f"localhost:{porta}")

        def _outro_site(self):
            """O navegador avisa quando o pedido parte de outra página (<img>, <iframe>, link)."""
            return self.headers.get("Sec-Fetch-Site", "none") not in ("same-origin", "none")

        def _enviar(self, status, corpo, tipo, extra=None):
            self.send_response(status)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(corpo)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(corpo)

        def _json(self, status, obj):
            corpo = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf8")
            self._enviar(status, corpo, "application/json; charset=utf-8")

        def do_GET(self):
            if not self._host_ok():
                return self._json(403, {"erro": "Host não autorizado"})
            url = urlsplit(self.path)
            if url.path.startswith("/api/") and self._outro_site():
                return self._json(403, {"erro": "pedido de outro site não autorizado"})
            q = parse_qs(url.query)
            try:
                if url.path == "/api/estudio":
                    return self._json(200, {"versao": __version__, "pasta": estudio.pasta.name,
                                            "espacos": list(ESPACOS_ENTRADA), "token": estudio.token,
                                            "tamanhos_lut": list(TAMANHOS_LUT),
                                            "exibicoes": list(EXIBICOES), "codecs": list(V.CODECS)})
                if url.path == "/api/filme":
                    return self._json(200, estudio.filme())
                if url.path == "/api/midias":
                    return self._json(200, {"midias": estudio.midias()})
                arquivo = q.get("arquivo", [""])[0]
                if url.path == "/api/sondar":
                    return self._json(200, estudio.sondar(arquivo))
                if url.path == "/api/projeto":
                    return self._json(200, {"arquivo": arquivo, "planos": estudio.projeto(arquivo)})
                if url.path == "/api/planos":
                    return self._json(200, {"arquivo": arquivo, "planos": estudio.planos(arquivo)})
                if url.path == "/api/quadro":
                    n = q.get("n", ["0"])[0]
                    lg = q.get("largura", [str(LARGURA_PADRAO)])[0]
                    if not re.fullmatch(r"\d{1,9}", n) or not re.fullmatch(r"\d{1,5}", lg):
                        raise EstudioInvalido("n e largura devem ser inteiros")
                    exib = q.get("exibicao", ["srgb"])[0]
                    if exib not in EXIBICOES:
                        raise EstudioInvalido(f"exibição {exib!r} inválida; aceitas: {', '.join(EXIBICOES)}")
                    dados, meta = estudio.quadro(arquivo, int(n), int(lg), _declarado(q), exib)
                    return self._enviar(200, dados, "image/png",
                                        {"X-VanGogh-Quadro": json.dumps(meta, ensure_ascii=True),
                                         "X-VanGogh-Fora": str(meta["fora_da_faixa"])})
                if url.path.startswith("/api/"):
                    return self._json(404, {"erro": "rota desconhecida"})
                return self._estatico(url.path)
            except (EstudioInvalido, V.VideoInvalido, E.EspacoInvalido) as e:
                return self._json(400, {"erro": str(e)})
            except Exception as e:  # noqa: BLE001 - o painel precisa de uma resposta legível
                return self._json(500, {"erro": f"{type(e).__name__}: {e}"})

        def _estatico(self, caminho):
            nome = "index.html" if caminho in ("/", "") else caminho.lstrip("/")
            alvo = (painel / nome).resolve()
            if painel not in alvo.parents or not alvo.is_file():
                return self._json(404, {"erro": "não encontrado"})
            tipo = mimetypes.guess_type(alvo.name)[0] or "application/octet-stream"
            if tipo.startswith("text/") or tipo.endswith("javascript"):
                tipo += "; charset=utf-8"
            self._enviar(200, alvo.read_bytes(), tipo)

        def do_POST(self):
            porta = self.server.server_address[1]
            origens = (f"http://127.0.0.1:{porta}", f"http://localhost:{porta}")
            if not self._host_ok() or self.headers.get("Origin") not in origens:
                return self._json(403, {"erro": "origem não autorizada"})
            if not secrets.compare_digest(self.headers.get("X-VanGogh-Token", "").encode("utf8"),
                                          estudio.token.encode("utf8")):
                return self._json(403, {"erro": "token ausente ou errado"})
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                return self._json(415, {"erro": "corpo deve ser application/json"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                n = -1
            if not 0 < n <= CORPO_MAX:
                return self._json(413, {"erro": "corpo ausente ou maior que 1 MB"})
            try:
                pedido = json.loads(self.rfile.read(n).decode("utf8"))
                rota = urlsplit(self.path).path
                if rota == "/api/lut":
                    return self._json(200, estudio.exportar_lut(pedido))
                if rota == "/api/luts":
                    return self._json(200, estudio.exportar_luts(pedido))
                if rota == "/api/projeto":
                    return self._json(200, {"arquivo": pedido.get("arquivo"), "planos": estudio.guardar(pedido)})
                if rota == "/api/igualar":
                    return self._json(200, estudio.igualar(pedido))
                if rota == "/api/pontos":
                    return self._json(200, estudio.igualar_pontos(pedido))
                if rota == "/api/clonar":
                    return self._json(200, estudio.clonar(pedido))
                if rota == "/api/filme":
                    return self._json(200, estudio.renderizar(pedido))
                if rota == "/api/filme/cancelar":
                    return self._json(200, estudio.cancelar_filme())
                if rota == "/api/editores":
                    return self._json(200, estudio.pacote_editor(pedido))
                return self._json(404, {"erro": "rota desconhecida"})
            except R.ReceitaInvalida as e:
                return self._json(400, {"erro": "receita inválida: " + "; ".join(e.erros[:5])})
            except (EstudioInvalido, V.VideoInvalido, E.EspacoInvalido, L.LutInvalida, ValueError) as e:
                return self._json(400, {"erro": str(e)})
            except Exception as e:  # noqa: BLE001
                return self._json(500, {"erro": f"{type(e).__name__}: {e}"})

        def do_PUT(self):
            self._json(405, {"erro": "método não suportado"})

        do_DELETE = do_PATCH = do_PUT

    return Handler


def servidor(pasta, porta=0, painel=PAINEL):
    """Cria o servidor (sem iniciar). Porta 0 escolhe uma livre."""
    estudio = Estudio(pasta)
    srv = ThreadingHTTPServer(("127.0.0.1", porta), criar_handler(estudio, painel))
    srv.daemon_threads = True
    srv.estudio = estudio
    return srv


def endereco(srv):
    return f"http://127.0.0.1:{srv.server_address[1]}/"
