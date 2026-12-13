# SPDX-License-Identifier: Apache-2.0
"""Cadência: levar clipes de 29,97p e 59,94p para a timeline de 23,976p (docs/CADENCIA.md).

Três modos, escolhidos por clipe:
- conformar: todos os quadros, cada um passa a durar 1/23,976 s. É câmera lenta (59,94 -> 40 %)
  ou desaceleração leve (29,97 -> 80 %). H.264 e HEVC são copiados sem recodificar: os
  quadros saem idênticos aos da câmera (conferido por hash de cada quadro decodificado).
- descartar: velocidade real, mantém o quadro mais próximo de cada instante (filtro fps).
  29,97 -> 23,976 descarta 1 de cada 5 quadros e trepida em panorâmicas.
- interpolar: velocidade real, quadros novos por compensação de movimento (minterpolate).
  Suave em movimento simples; erra em oclusões e movimento rápido. Lento.

O VanGogh não decide sozinho o que é intenção do diretor: `recomendar` sugere, o usuário
escolhe e o manifesto registra o modo usado.
"""
import json
import os
import subprocess
from fractions import Fraction
from pathlib import Path

from . import __version__
from . import video as V

ESQUEMA = "vangogh.cadencia-manifest/1"
MODOS = ("conformar", "descartar", "interpolar")
ALVO_PADRAO = Fraction(24000, 1001)
BSF_TICK = {"h264": "h264_metadata=tick_rate={t}", "hevc": "hevc_metadata=tick_rate={t}"}


class CadenciaInvalida(ValueError):
    pass


def recomendar(fps, alvo=ALVO_PADRAO):
    """Modo sugerido para um clipe com `fps` numa timeline `alvo`, com o motivo."""
    fps, alvo = Fraction(fps), Fraction(alvo)
    r = fps / alvo
    if r == 1:
        return None, "já está na cadência da timeline"
    if r >= 2:
        return "conformar", f"{float(fps):.3f}p é captura para câmera lenta: conformado vira {float(1 / r):.0%} da velocidade"
    if r > 1:
        return "interpolar", (f"{float(fps):.3f}p em tempo real: interpolar mantém a velocidade sem trepidar; "
                              f"use 'conformar' ({float(1 / r):.0%}) se a desaceleração for aceitável, "
                              "ou 'descartar' em plano parado")
    return None, f"{float(fps):.3f}p é mais lento que a timeline: fora do escopo (só reduzimos cadência)"


def _atempo(fator):
    """Cadeia de atempo para um fator de velocidade (o filtro aceita 0,5 a 2 por etapa)."""
    partes = []
    while fator < 0.5:
        partes.append(0.5)
        fator /= 0.5
    partes.append(fator)
    return ",".join(f"atempo={p:.10g}" for p in partes)


def _descartados(arquivo):
    """Pacotes marcados para descarte (flag D) no início do arquivo, sem decodificar."""
    out = subprocess.check_output([V.ferramenta("ffprobe"), "-v", "error", "-select_streams", "v:0",
                                   "-show_entries", "packet=flags", "-of", "csv=p=0", str(arquivo)], timeout=600).decode()
    return sum(1 for f in out.split() if "D" in f)


def _conferir_duracoes(arquivo, alvo):
    """Todo pacote de vídeo dura exatamente 1/alvo (até 1 µs)."""
    out = subprocess.check_output([V.ferramenta("ffprobe"), "-v", "error", "-select_streams", "v:0",
                                   "-show_entries", "packet=duration_time", "-of", "csv=p=0", str(arquivo)],
                                  timeout=600).decode().split()
    alvo_s = float(1 / alvo)
    return bool(out) and all(abs(float(x) - alvo_s) < 1e-6 for x in out)


def conformar(entrada, saida, modo, alvo=ALVO_PADRAO, codec="prores", audio=False, ffmpeg_extra=(), copiar=True):
    """Gera `saida` na cadência `alvo`. Nunca sobrescreve. Devolve o manifesto (também gravado ao lado)."""
    entrada, saida, alvo = Path(entrada), Path(saida), Fraction(alvo)
    if modo not in MODOS:
        raise CadenciaInvalida(f"modo {modo!r}; use um de {', '.join(MODOS)}")
    if saida.exists():
        raise CadenciaInvalida(f"{saida} já existe; o VanGogh nunca sobrescreve")
    if saida.resolve() == entrada.resolve():
        raise CadenciaInvalida("saída igual à entrada")
    info = V.sondar(entrada)
    fps = Fraction(info["fps"])
    if fps <= alvo:
        raise CadenciaInvalida(f"o clipe tem {info['fps']} quadros/s; só reduzimos para {alvo}")
    ff = V.ferramenta("ffmpeg")
    etiquetas = []
    for opc, chave in (("-color_primaries", "primarias"), ("-color_trc", "transferencia"), ("-colorspace", "matriz")):
        if info.get(chave):
            etiquetas += [opc, info[chave]]
    if info.get("faixa"):
        etiquetas += ["-color_range", "tv" if info["faixa"] == "limited" else "pc"]
    copia = copiar and modo == "conformar" and info["codec"] in BSF_TICK
    if copia:
        # Sem recodificar: o mesmo carimbo de tempo, lido numa base de tempo maior (setts). Com
        # 29,97p em 1/30000 a base vira 1/24000 e cada quadro passa a durar 1001/24000 s exatos;
        # -itsscale arredondava em ponto flutuante e deixava o último quadro sem escala.
        # O FFmpeg mudou a semântica: até a 6.x a nova base só reinterpreta os valores; na 8.x o
        # valor da expressão é convertido para a nova base. As duas formas são tentadas e a saída
        # é conferida pacote a pacote (_conferir_duracoes).
        escala = fps / alvo
        base = Fraction(info["base_tempo"]) * escala
        tb = f"time_base={base.numerator}/{base.denominator}"
        e = f"*{escala.numerator}/{escala.denominator}"
        tick = alvo * 2 if info["codec"] == "h264" else alvo
        meta = BSF_TICK[info["codec"]].format(t=f"{tick.numerator}/{tick.denominator}")
        variantes = [("reinterpreta", f"setts=pts=PTS:dts=DTS:duration=DURATION:{tb},{meta}"),
                     ("reescala", f"setts=pts=PTS{e}:dts=DTS{e}:duration=DURATION{e}:{tb},{meta}")]
        cmd = [ff, "-v", "error", "-nostdin", "-i", str(entrada), "-map", "0:v:0", "-c:v", "copy", "-bsf:v", None]
        if audio:
            if saida.suffix.lower() == ".mp4":
                raise CadenciaInvalida("áudio PCM desacelerado precisa de .mov ou .mkv")
            cmd += ["-map", "0:a?", "-c:a", "pcm_s24le", "-af", _atempo(float(alvo / fps))]
        if saida.suffix.lower() not in (".mov", ".mp4", ".mkv"):
            raise CadenciaInvalida("conformar sem recodificar grava em .mov, .mp4 ou .mkv")
        codec_usado = f"{info['codec']} (cópia)"
    else:
        if codec not in V.CODECS:
            raise CadenciaInvalida(f"codec {codec!r}; use um de {', '.join(V.CODECS)}")
        if saida.suffix.lower() not in V.CODECS[codec]["ext"]:
            raise CadenciaInvalida(f"{codec} grava em {'/'.join(V.CODECS[codec]['ext'])}")
        a = f"{alvo.numerator}/{alvo.denominator}"
        if modo == "conformar":
            filtro = f"setpts=PTS*{float(fps / alvo)!r}"
            cmd_r = ["-r", a]
        elif modo == "descartar":
            filtro, cmd_r = f"fps={a}", []
        else:
            filtro, cmd_r = f"minterpolate=fps={a}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1", []
        cmd = [ff, "-v", "error", "-nostdin", "-i", str(entrada), "-map", "0:v:0", "-vf", filtro, *cmd_r,
               *V.CODECS[codec]["args"], "-pix_fmt", V.CODECS[codec]["pix"]]
        if audio:
            cmd += ["-map", "0:a?", "-c:a", "pcm_s24le"]
            if modo == "conformar":
                cmd += ["-af", _atempo(float(alvo / fps))]
        codec_usado = codec
    if not audio:
        cmd.append("-an")
    tmp = saida.with_name(f".{saida.stem}.parcial-{os.getpid()}{saida.suffix}")
    cmd += [*etiquetas, "-map_metadata", "0", *ffmpeg_extra, str(tmp)]
    semantica = None
    try:
        for semantica, bsf in (variantes if copia else [(None, None)]):
            if copia:
                cmd[cmd.index("-bsf:v") + 1] = bsf
            if tmp.exists():
                tmp.unlink()
            p = subprocess.run(cmd, capture_output=True, timeout=48 * 3600)
            if p.returncode:
                raise CadenciaInvalida(f"ffmpeg falhou: {p.stderr.decode('utf8', 'replace')[-400:]}")
            if not copia or _conferir_duracoes(tmp, alvo):
                break
        else:
            raise CadenciaInvalida("o FFmpeg instalado não gerou durações exatas de quadro na cópia; use --recodificar")
        if saida.exists():
            raise CadenciaInvalida(f"{saida} apareceu durante o processamento; não sobrescrevo")
        os.replace(tmp, saida)
    finally:
        if tmp.exists():
            tmp.unlink()
    out = V.sondar(saida)
    perdidos = _descartados(saida) if copia else 0
    velocidade = float(alvo / fps) if modo == "conformar" else 1.0
    man = {"schema": ESQUEMA, "generator": f"vangogh {__version__}", "modo": modo,
           "entrada": {"arquivo": entrada.name, "fps": info["fps"], "quadros": info["quadros"], "codec": info["codec"],
                       "hash": V._sha_arquivo(entrada)},
           "alvo_fps": f"{alvo.numerator}/{alvo.denominator}", "velocidade": round(velocidade, 6),
           "codec": codec_usado, "audio": ("mantido" + (f", velocidade {velocidade:.0%} com atempo" if
                                                       velocidade != 1 else "")) if audio else "removido",
           "saida": {"arquivo": saida.name, "fps": out["fps"], "quadros": out["quadros"] - perdidos,
                     "hash": V._sha_arquivo(saida)},
           # GOP aberto (Sony XAVC): os quadros "leading" antes do primeiro I em ordem de exibição
           # ficam fora da lista de edição que o muxer do FFmpeg grava; uma cópia simples perde o
           # mesmo número. Os demais saem idênticos aos da câmera.
           "quadros_iniciais_perdidos": perdidos,
           "setts": semantica,
           "comando": [c for c in cmd[1:-1]]}
    Path(str(saida) + ".cadencia.json").write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n", "utf-8")
    return man
