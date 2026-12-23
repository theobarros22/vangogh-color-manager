# SPDX-License-Identifier: Apache-2.0
"""Pipeline de vídeo para filmes (F1): sondar, separar planos e aplicar LUT com manifesto.

O VanGogh não decodifica vídeo: chama o FFmpeg instalado (processo externo, sem
vínculo de código). O motor gera a LUT e o FFmpeg a aplica; Python não processa
quadros no render.

Decisões (docs/VIDEO.md):
- Y'CbCr <-> R'G'B' sempre pelo zscale (zimg), em gbrpf32le. O conversor padrão do FFmpeg
  (swscale) leva o branco de vídeo a 0,99615 (RE-02) e desvia +3 códigos numa LUT inversora.
- O espaço do sinal vem das etiquetas do arquivo. Etiqueta ausente ou desconhecida exige
  declaração explícita; nada é suposto em silêncio.
- A LUT só é aplicada se o manifesto confere com os bytes, se o domínio de entrada e saída
  bate com o vídeo e se a mesma receita ainda não foi aplicada (etiqueta no arquivo e
  manifesto ao lado).
- Saída nunca sobrescreve; é gravada em temporário e renomeada.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

from . import __version__
from . import espacos as E
from . import lut as L

ESQUEMA_RENDER = "vangogh.render-manifest/1"

# Etiquetas do FFmpeg -> nomes de vangogh.espacos para o sinal R'G'B'.
# Rec.709 SDR é interpretado como sinal de tela BT.1886 (D17), como faz o zscale.
ESPACO_POR_ETIQUETA = {("bt709", "bt709"): "rec709-bt1886", ("bt709", "iec61966-2-1"): "srgb"}
MATRIZ_ZSCALE = {"bt709": "709", "bt470bg": "470bg", "smpte170m": "170m", "bt2020nc": "2020_ncl"}
CODECS = {
    "ffv1": {"ext": (".mkv",), "args": ["-c:v", "ffv1", "-level", "3", "-g", "1", "-slicecrc", "1"],
             "pix": "yuv422p10le", "sem_perda": True},
    "prores": {"ext": (".mov",), "args": ["-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0"],  # 422 HQ
               "pix": "yuv422p10le", "sem_perda": False},
    "dnxhr": {"ext": (".mov", ".mxf"), "args": ["-c:v", "dnxhd", "-profile:v", "dnxhr_hqx"],
              "pix": "yuv422p10le", "sem_perda": False},
    "h264-10": {"ext": (".mp4", ".mov", ".mkv"), "args": ["-c:v", "libx264", "-crf", "10", "-preset", "slow"],
                "pix": "yuv422p10le", "sem_perda": False},
}


# Formatos de texto que fazem o FFmpeg abrir outros arquivos; ele os reconhece pelo conteúdo,
# mesmo com extensão de vídeo.
LISTAS = {"concat", "hls", "dash", "imf", "sdp"}


class VideoInvalido(ValueError):
    pass


def _no_path(nome):
    """Procura só nas pastas absolutas do PATH.

    No Windows, shutil.which olha antes a pasta atual: um ffmpeg.exe deixado na pasta do filme
    seria executado no lugar do instalado.
    """
    if sys.platform == "win32":
        nome += ".exe"
    for pasta in os.environ.get("PATH", "").split(os.pathsep):
        pasta = pasta.strip('"')
        if os.path.isabs(pasta):
            achado = shutil.which(os.path.join(pasta, nome))
            if achado:
                return achado
    return None


def ferramenta(nome):
    caminho = os.environ.get(f"VANGOGH_{nome.upper()}") or _no_path(nome)
    if not caminho:
        raise VideoInvalido(f"{nome} não encontrado; instale o FFmpeg ou defina VANGOGH_{nome.upper()}")
    return caminho


def _bits(pix_fmt):
    m = re.search(r"(\d+)(le|be)$", pix_fmt or "")
    if pix_fmt in ("p010le", "p010be", "y210le"):
        return 10
    return int(m.group(1)) if m and int(m.group(1)) in (9, 10, 12, 14, 16) else 8


def sondar(arquivo):
    """Metadados do primeiro fluxo de vídeo, pelo ffprobe."""
    p = subprocess.run([ferramenta("ffprobe"), "-v", "error", "-select_streams", "v:0", "-count_packets",
                        "-show_streams", "-show_format", "-of", "json", str(arquivo)],
                       capture_output=True, timeout=300)
    if p.returncode:
        raise VideoInvalido(f"ffprobe falhou: {p.stderr.decode('utf8', 'replace')[:300]}")
    j = json.loads(p.stdout)
    formato = j.get("format", {}).get("format_name", "")
    if LISTAS.intersection(formato.split(",")):
        raise VideoInvalido(f"o arquivo é uma lista que aponta para outros arquivos ({formato}), não um vídeo")
    if not j.get("streams"):
        raise VideoInvalido("nenhum fluxo de vídeo")
    s = j["streams"][0]
    fps = Fraction(s.get("r_frame_rate", "0/1"))
    tags = {**j.get("format", {}).get("tags", {}), **s.get("tags", {})}
    return {"arquivo": str(arquivo), "codec": s.get("codec_name"), "pix_fmt": s.get("pix_fmt"),
            "bits": _bits(s.get("pix_fmt")), "largura": s.get("width"), "altura": s.get("height"),
            "fps": f"{fps.numerator}/{fps.denominator}", "base_tempo": s.get("time_base"), "quadros": int(s.get("nb_read_packets") or 0),
            # ProRes é sempre faixa de vídeo (limitada); o MOV não guarda essa etiqueta.
            "faixa": {"tv": "limited", "pc": "full"}.get(s.get("color_range"),
                                                       "limited" if s.get("codec_name") == "prores" else None),
            "primarias": s.get("color_primaries"), "transferencia": s.get("color_transfer"),
            "matriz": s.get("color_space"),
            "vangogh": [v for k, v in tags.items() if k.lower() == "vangogh_receitas"]}


def sinal(info, declarado=None):
    """Resolve (espaco, faixa, matriz) do sinal. `declarado` sobrepõe etiquetas ausentes.

    Recusa o que não sabe tratar: HDR, Rec.2020 e etiquetas ausentes sem declaração. Log de
    câmera não tem etiqueta padrão no FFmpeg: precisa ser declarado (ex.: arri-logc3-awg3).
    """
    d = dict(declarado or {})
    faixa = d.get("faixa") or info.get("faixa")
    matriz = d.get("matriz") or info.get("matriz")
    espaco = d.get("espaco") or ESPACO_POR_ETIQUETA.get((info.get("primarias"), info.get("transferencia")))
    falta = []
    if not espaco:
        falta.append(f"espaço (primárias {info.get('primarias')!r}, transferência {info.get('transferencia')!r}"
                     " não suportadas ou ausentes)")
    elif espaco not in TRC:
        falta.append(f"espaço {espaco!r} (vídeo aceita {', '.join(TRC)})")
    if faixa not in ("limited", "full"):
        falta.append("faixa (limited ou full)")
    if matriz not in MATRIZ_ZSCALE:
        falta.append(f"matriz ({matriz!r})")
    if falta:
        raise VideoInvalido("declare ou corrija: " + "; ".join(falta))
    return {"espaco": espaco, "faixa": faixa, "matriz": matriz}


# (transferência no zscale, etiqueta de saída). No grafo a transferência é a mesma dos dois
# lados do zscale, então ele não converte a curva; para log de câmera qualquer valor serve
# e não há etiqueta: log só entra, nunca sai (a LUT leva para uma saída de tela).
SAIDAS_TELA = {"rec709-bt1886": ("709", "bt709"), "srgb": ("iec61966-2-1", "iec61966-2-1")}
TRC = {**SAIDAS_TELA, **{n: ("709", None) for n in E.LOG_CAMERA}}


def caminho_filtro(caminho):
    """Caminho como valor de opção entre aspas simples num grafo do FFmpeg.

    Há dois níveis de leitura: o do grafo (dentro de '...' tudo é literal) e o das
    opções do filtro (':' separa opções e precisa de uma barra). Em Windows, "L:/x"
    vira 'L\\:/x'. Aspa simples não tem escape dentro de aspas: recusada.
    """
    texto = str(caminho).replace("\\", "/")
    if "'" in texto:
        raise VideoInvalido(f"caminho com aspa simples não é aceito no grafo do FFmpeg: {texto}")
    return texto.replace(":", "\\:")


def conversoes(sinal_in, sinal_out, pix_saida):
    """As duas pontas do grafo: Y'CbCr -> R'G'B' float, e a volta com as etiquetas.

    Primárias e transferência são declaradas iguais dos dois lados do zscale (nenhuma
    conversão de transferência); só matriz e faixa mudam. O setparams final grava as
    etiquetas no quadro, porque o FFmpeg 8 prefere as do quadro às opções de saída.
    """
    so = sinal_out
    t_in, t_out = TRC[sinal_in["espaco"]][0], TRC[so["espaco"]][0]
    ida = (f"zscale=primariesin=709:primaries=709:transferin={t_in}:transfer={t_in}:"
           f"matrixin={MATRIZ_ZSCALE[sinal_in['matriz']]}:rangein={sinal_in['faixa']}:range=full,"
           "format=gbrpf32le")
    volta = (f"zscale=primariesin=709:primaries=709:transferin={t_out}:transfer={t_out}:"
             f"matrix={MATRIZ_ZSCALE[so['matriz']]}:rangein=full:range={so['faixa']},format={pix_saida}")
    tags = (f"setparams=color_primaries=bt709:color_trc={TRC[so['espaco']][1]}:colorspace={so['matriz']}:"
            f"range={'tv' if so['faixa'] == 'limited' else 'pc'}")
    return ida, f"{volta},{tags}"


def filtro_lut(sinal_in, cube, sinal_out=None, pix_saida="yuv422p10le", interp="tetrahedral"):
    """Grafo: Y'CbCr -> R'G'B' float (zscale) -> lut3d -> Y'CbCr (zscale) -> etiquetas."""
    ida, volta = conversoes(sinal_in, sinal_out or sinal_in, pix_saida)
    return f"{ida},lut3d=file='{caminho_filtro(cube)}':interp={interp},{volta}"


def _sha_arquivo(caminho):
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return "sha256:" + h.hexdigest()


def receitas_aplicadas(arquivo, info=None):
    """Hashes de receitas já incorporadas: etiqueta no contêiner e manifesto ao lado."""
    info = info or sondar(arquivo)
    hashes = set()
    for v in info.get("vangogh", []):
        hashes.update(x for x in v.split(",") if x)
    lado = Path(str(arquivo) + ".vangogh.json")
    if lado.exists():
        try:
            hashes.update(json.loads(lado.read_text("utf-8")).get("receitas_aplicadas", []))
        except (ValueError, OSError):
            raise VideoInvalido(f"manifesto ao lado ilegível: {lado}") from None
    return sorted(hashes)


def conferir_saida(entrada, saida, codec, pix=None):
    """Recusa codec, extensão ou destino que o render não pode usar. Devolve o formato de pixel."""
    if codec not in CODECS:
        raise VideoInvalido(f"codec {codec!r}; use um de {', '.join(CODECS)}")
    if saida.suffix.lower() not in CODECS[codec]["ext"]:
        raise VideoInvalido(f"{codec} grava em {'/'.join(CODECS[codec]['ext'])}")
    if saida.exists():
        raise VideoInvalido(f"{saida} já existe; o VanGogh nunca sobrescreve")
    if saida.resolve() == entrada.resolve():
        raise VideoInvalido("saída igual à entrada")
    pix = pix or CODECS[codec]["pix"]
    if pix not in ("yuv422p10le", "yuv444p10le", "yuv422p12le", "yuv444p12le"):
        raise VideoInvalido(f"formato de pixel {pix} não suportado na saída")
    return pix


def comando_render(entrada, destino, grafo_args, sig_out, codec, pix, etiqueta, extra=()):
    """Comando do FFmpeg de um render: vídeo pelo grafo, áudio copiado, etiquetas de cor e receitas."""
    cmd = [ferramenta("ffmpeg"), "-v", "error", "-nostdin", "-i", str(entrada), "-map", "0:v:0", "-map", "0:a?",
           "-c:a", "copy", *grafo_args, *CODECS[codec]["args"], "-pix_fmt", pix,
           "-color_primaries", "bt709", "-color_trc", SAIDAS_TELA[sig_out["espaco"]][1],
           "-colorspace", sig_out["matriz"], "-color_range", "tv" if sig_out["faixa"] == "limited" else "pc",
           "-metadata", f"vangogh_receitas={etiqueta}", "-map_metadata", "0", *extra]
    if destino.suffix.lower() in (".mov", ".mp4"):
        cmd += ["-movflags", "use_metadata_tags"]
    return cmd + [str(destino)]


def aplicar(entrada, saida, cube, manifesto, codec="prores", declarado=None, pix=None, ffmpeg_extra=()):
    """Aplica uma LUT exportada pelo VanGogh a um vídeo. Devolve o manifesto do render."""
    entrada, saida, cube = Path(entrada), Path(saida), Path(cube)
    pix = conferir_saida(entrada, saida, codec, pix)
    dados = cube.read_bytes()
    L.validar_par(manifesto, dados)
    dominio = manifesto["domain"].get("numeric_range", [0.0, 1.0])[1]
    info = sondar(entrada)
    anteriores = receitas_aplicadas(entrada, info)
    rec_hash = manifesto["recipe"]["hash"]
    if rec_hash in anteriores:
        raise VideoInvalido("esta receita já foi aplicada a este vídeo (aplicação dupla recusada)")
    sig = sinal(info, declarado)
    dom_in, dom_out = manifesto["domain"]["input"].get("name"), manifesto["domain"]["output"].get("name")
    log = sig["espaco"] in E.LOG_CAMERA
    if dom_in != sig["espaco"] or (dom_out != sig["espaco"] if not log else dom_out not in SAIDAS_TELA):
        alvo = "rec709-bt1886" if log else sig["espaco"]
        raise VideoInvalido(f"a LUT espera {dom_in} -> {dom_out}, mas o vídeo é {sig['espaco']}; "
                            f"exporte com --entrada {sig['espaco']} --saida {alvo}")
    sig_out = {**sig, "espaco": dom_out}
    cadeia = anteriores + [rec_hash]
    tmp = saida.with_name(f".{saida.stem}.parcial-{os.getpid()}{saida.suffix}")
    # O FFmpeg lê uma cópia dos bytes já validados, ao lado da saída (mesmo disco):
    # o arquivo .cube não pode mudar entre a validação e o render.
    lut_tmp = saida.with_name(f".{saida.stem}.lut-{os.getpid()}.cube").resolve()
    grafo = filtro_lut(sig, lut_tmp, sinal_out=sig_out, pix_saida=pix)
    cmd = comando_render(entrada, tmp, ["-vf", grafo], sig_out, codec, pix, ",".join(cadeia), ffmpeg_extra)
    try:
        lut_tmp.write_bytes(dados)
        p = subprocess.run(cmd, capture_output=True, timeout=24 * 3600)
        if p.returncode:
            raise VideoInvalido(f"ffmpeg falhou: {p.stderr.decode('utf8', 'replace')[-400:]}")
        if saida.exists():
            raise VideoInvalido(f"{saida} apareceu durante o render; não sobrescrevo")
        os.replace(tmp, saida)
    finally:
        for resto in (tmp, lut_tmp):
            if resto.exists():
                resto.unlink()
    grafo = grafo.replace(caminho_filtro(lut_tmp), caminho_filtro(cube.name))
    versao = subprocess.check_output([ferramenta("ffmpeg"), "-version"]).decode().splitlines()[0]
    man = {"schema": ESQUEMA_RENDER, "generator": f"vangogh {__version__}", "ffmpeg": versao,
           "entrada": {**info, "hash": _sha_arquivo(entrada)}, "sinal": sig, "sinal_saida": sig_out,
           # Faixa limitada guarda códigos acima do branco legal; só a LUT de domínio 1,1 os lê.
           "superbrancos": ("sem faixa de sobra" if sig["faixa"] == "full" else
                            "preservados (LUT 0..1,1)" if dominio > 1 else "cortados em 1 pela LUT 0..1"),
           "lut": {"arquivo": cube.name, "hash": manifesto["artifact"]["hash"], "size": manifesto["artifact"]["size"]},
           "receita": manifesto["recipe"], "receitas_aplicadas": cadeia,
           "codec": codec, "sem_perda": CODECS[codec]["sem_perda"], "pix_fmt": pix, "filtro": grafo,
           "saida": {"arquivo": saida.name, "hash": _sha_arquivo(saida)}}
    lado = Path(str(saida) + ".vangogh.json")
    lado.write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n", "utf-8")
    return man


def pontuacoes(arquivo):
    """Pontuação de mudança de cena de cada quadro (filtro scdet do FFmpeg, 0 a 100)."""
    p = subprocess.run([ferramenta("ffmpeg"), "-v", "error", "-nostdin", "-i", str(arquivo), "-map", "0:v:0",
                        "-vf", "scdet=threshold=100,metadata=mode=print:key=lavfi.scd.score:file=-",
                        "-f", "null", "-"], capture_output=True, timeout=24 * 3600)
    if p.returncode:
        raise VideoInvalido(f"ffmpeg falhou: {p.stderr.decode('utf8', 'replace')[-300:]}")
    return [float(m.group(1)) for m in re.finditer(rb"lavfi\.scd\.score=([0-9.]+)", p.stdout)]


def detectar_cortes(pont, minimo=3.0, razao=8.0, janela=12, distancia=6):
    """Cortes secos a partir das pontuações, sem limiar fixo único.

    Um quadro é corte se a pontuação passa de `minimo`, é `razao` vezes maior que a mediana
    dos `janela` quadros anteriores (adapta a planos com muito movimento) e é a maior num
    raio de `distancia` quadros (um corte gera um pico; o quadro seguinte pode ter um eco).
    """
    cortes = []
    for i in range(1, len(pont)):
        v = pont[i]
        if v < minimo:
            continue
        ant = sorted(pont[max(0, i - janela):i])
        med = ant[len(ant) // 2] if ant else 0.0
        if v < razao * max(med, 0.05):
            continue
        viz = pont[max(1, i - distancia):i + distancia + 1]
        if v < max(viz):
            continue
        if cortes and i - cortes[-1] < distancia:
            continue
        cortes.append(i)
    return cortes


def planos(arquivo, **opcoes):
    """Planos como lista de (primeiro_quadro, último_quadro), por cortes secos.

    Dissolvências e fusões não são detectadas como corte (limitação documentada).
    """
    pont = pontuacoes(arquivo)
    cortes = detectar_cortes(pont, **opcoes)
    bordas = [0] + cortes + [len(pont)]
    return [(a, b - 1) for a, b in zip(bordas, bordas[1:]) if b > a]


def quadros_rgb(arquivo, indices, largura=480, declarado=None, bloco=1):
    """Lê quadros escolhidos como R'G'B' codificado de faixa total, em float.

    A conversão Y'CbCr -> R'G'B' é a mesma do render (zscale, D23), na resolução cheia.
    Depois o Python escolhe uma grade (passo = largura original / `largura`), sem média
    no sinal não linear. Com `bloco` > 1, cada amostra é o bloco de `bloco`×`bloco`
    pixels que começa no ponto da grade (lista de cores em "blocos"): em 4:2:2 e 4:2:0
    a croma de um pixel depende dos vizinhos, mas a média do bloco é preservada.
    Devolve (sinal, [quadro]), quadro = {"indice", "largura", "altura", "rgb"[, "blocos"]}.
    """
    from array import array
    info = sondar(arquivo)
    sig = sinal(info, declarado)
    indices = sorted(set(int(i) for i in indices))
    if not indices or indices[0] < 0:
        raise VideoInvalido("informe quadros com índice >= 0")
    if info.get("quadros") and indices[-1] >= info["quadros"]:
        raise VideoInvalido(f"o vídeo tem {info['quadros']} quadros; pedido o {indices[-1]}")
    w0, h0 = info["largura"], info["altura"]
    passo = max(bloco, w0 // max(1, largura))
    t = TRC[sig["espaco"]][0]
    sel = "+".join(f"eq(n\\,{i})" for i in indices)
    grafo = (f"select='{sel}',zscale=primariesin=709:primaries=709:"
             f"transferin={t}:transfer={t}:matrixin={MATRIZ_ZSCALE[sig['matriz']]}:"
             f"rangein={sig['faixa']}:range=full,format=gbrpf32le")
    p = subprocess.run([ferramenta("ffmpeg"), "-v", "error", "-nostdin", "-i", str(arquivo), "-map", "0:v:0",
                        "-vf", grafo, "-fps_mode", "passthrough", "-f", "rawvideo", "-"],
                       capture_output=True, timeout=3600)
    if p.returncode:
        raise VideoInvalido(f"ffmpeg falhou: {p.stderr.decode('utf8', 'replace')[-300:]}")
    n = w0 * h0
    por_quadro = 3 * n * 4
    if len(p.stdout) != por_quadro * len(indices):
        raise VideoInvalido(f"esperados {len(indices)} quadros, lidos {len(p.stdout) / por_quadro:g}")
    margem = (passo - bloco) // 2
    xs = range(margem, w0 - bloco + 1, passo)
    ys = range(margem, h0 - bloco + 1, passo)
    quadros = []
    for k, idx in enumerate(indices):
        v = array("f")
        v.frombytes(p.stdout[k * por_quadro:(k + 1) * por_quadro])
        if sys.byteorder == "big":
            v.byteswap()
        g, b, r = v[:n], v[n:2 * n], v[2 * n:]  # gbrp: planos na ordem G, B, R
        q = {"indice": idx, "largura": len(xs), "altura": len(ys), "rgb": []}
        if bloco > 1:
            q["blocos"] = []
        for y in ys:
            for x in xs:
                i = y * w0 + x
                q["rgb"].append((r[i], g[i], b[i]))
                if bloco > 1:
                    q["blocos"].append([(r[j], g[j], b[j]) for yy in range(y, y + bloco)
                                        for j in range(yy * w0 + x, yy * w0 + x + bloco)])
        quadros.append(q)
    return sig, quadros


IMAGENS = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".bmp"}


def _reduzidas(arquivo, entrada, filtro, w, h):
    """Um quadro reduzido a w×h, como lista de R'G'B' em [0, 1]."""
    from array import array
    p = subprocess.run([ferramenta("ffmpeg"), "-v", "error", "-nostdin", *entrada, "-map", "0:v:0", "-vf", filtro,
                        "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True, timeout=600)
    if p.returncode:
        raise VideoInvalido(f"ffmpeg falhou: {p.stderr.decode('utf8', 'replace')[-300:]}")
    n = w * h
    v = array("f")
    if len(p.stdout) != 3 * n * v.itemsize:
        raise VideoInvalido(f"{Path(arquivo).name}: quadro não foi lido")
    v.frombytes(p.stdout)
    if sys.byteorder == "big":
        v.byteswap()
    return [tuple(min(1.0, max(0.0, c)) for c in t) for t in zip(v[2 * n:], v[:n], v[n:2 * n])]


def amostras_reduzidas(arquivo, indices=None, largura=128, declarado=None, quantos=8):
    """Quadros reduzidos para estatística de cor (clonar só com referência).

    Devolve (sinal, [{"indice", "largura", "altura", "rgb"}]) com R'G'B' em BT.1886/BT.709, o
    sinal das curvas da receita. Salta direto para cada quadro (D68), então serve para um filme
    inteiro. Imagem parada (JPEG, PNG...) vira um quadro só, com os códigos lidos como sinal de
    vídeo Rec.709: é o que um still tirado de um filme guarda.
    """
    info = sondar(arquivo)
    w = max(16, min(largura, info["largura"]))
    h = max(16, round(info["altura"] * w / info["largura"]))
    if Path(arquivo).suffix.lower() in IMAGENS:
        rgb = _reduzidas(arquivo, ["-i", str(arquivo)], f"scale={w}:{h}:flags=area,format=rgb48,format=gbrpf32le", w, h)
        return None, [{"indice": 0, "largura": w, "altura": h, "rgb": rgb}]
    sig = sinal(info, declarado)
    total = info.get("quadros") or 1
    if indices is None:
        indices = [int((i + 0.5) * total / quantos) for i in range(quantos)]
    indices = sorted(set(int(i) for i in indices))
    if not indices or indices[0] < 0 or indices[-1] >= total:
        raise VideoInvalido(f"quadros devem ficar entre 0 e {total - 1}")
    t = TRC[sig["espaco"]][0]
    fps = Fraction(info.get("fps") or "0/1")
    conv = E.Conversor(sig["espaco"], E.TRABALHO_V1)
    quadros = []
    for i in indices:
        entrada, sel = ["-i", str(arquivo)], f"select='eq(n\\,{i})',"
        if i > 0 and fps > 0:
            entrada, sel = ["-ss", f"{float((i - Fraction(1, 2)) / fps):.6f}", *entrada], ""
        rgb = _reduzidas(arquivo, entrada, f"{sel}zscale=w={w}:h={h}:filter=bilinear:primariesin=709:primaries=709:"
                         f"transferin={t}:transfer={t}:matrixin={MATRIZ_ZSCALE[sig['matriz']]}:"
                         f"rangein={sig['faixa']}:range=full,format=gbrpf32le", w, h)
        if sig["espaco"] != "rec709-bt1886":
            rgb = [tuple(min(1.0, max(0.0, c)) ** (1 / 2.4) for c in conv(p)) for p in rgb]
        quadros.append({"indice": i, "largura": w, "altura": h, "rgb": rgb})
    return sig, quadros


def sem_tarjas(quadro, escuro=0.05, variacao=0.02):
    """Tira as tarjas pretas (letterbox e pillarbox) e devolve só as cores da imagem.

    Tarja é uma sequência de linhas (ou colunas) escuras e uniformes nos dois lados opostos, com
    até 40 % de cada lado. Sem isso, o preto das tarjas puxaria a curva do look.
    """
    w, h, rgb = quadro["largura"], quadro["altura"], quadro["rgb"]

    def tarja(linha):
        v = [c for p in linha for c in p]
        return max(v) <= escuro and max(v) - min(v) <= variacao

    def bordas(linhas):
        n = len(linhas)
        a = b = 0
        while a < n and tarja(linhas[a]):
            a += 1
        while b < n and tarja(linhas[n - 1 - b]):
            b += 1
        if not a or not b or max(a, b) > 0.4 * n:
            return 0, n
        return min(a + 1, n), max(0, n - b - 1)  # a linha vizinha mistura tarja e imagem na redução
    y0, y1 = bordas([rgb[y * w:(y + 1) * w] for y in range(h)])
    x0, x1 = bordas([[rgb[y * w + x] for y in range(y0, y1)] for x in range(w)])
    return [rgb[y * w + x] for y in range(y0, y1) for x in range(x0, x1)]
