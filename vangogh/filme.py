# SPDX-License-Identifier: Apache-2.0
"""Render do filme inteiro: um arquivo de saída, cada plano com a própria receita (docs/FILME.md).

Uma decodificação e uma codificação só. O grafo tem uma LUT por receita, e cada `lut3d` fica
ligado apenas nos quadros dos seus planos (`enable` por número de quadro, o mesmo que a
detecção de planos conta). Não há emenda de trechos: o áudio é copiado inteiro e a troca de
receita cai no quadro exato do corte.

Quadro sem receita passa sem LUT. Em log de câmera ele recebe só a conversão para Rec.709,
porque a saída é um arquivo de tela. Os trechos assim ficam em `sem_receita` no manifesto.
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import time
from fractions import Fraction
from pathlib import Path

from . import __version__
from . import cadencia as CAD
from . import espacos as E
from . import lut as L
from . import receita as R
from . import video as V

ESQUEMA = "vangogh.filme-manifest/1"
SAIDA_TELA = "rec709-bt1886"
# Bits por pixel dos codecs de taxa quase fixa, com folga: servem para recusar antes de começar
# um render que não cabe no disco. ProRes 422 HQ e DNxHR HQX ficam perto de 3,5.
BITS_POR_PIXEL = {"prores": 3.8, "dnxhr": 3.8}
GRAFO_MAX = 12000    # acima disto o grafo vai por arquivo (o Windows aceita 32 mil caracteres por comando)
ETIQUETA_MAX = 8000  # idem, para a lista de receitas na etiqueta


class FilmeCancelado(Exception):
    pass


def sondar(arquivo):
    """`video.sondar` com os quadros que saem de fato: pacotes que o contêiner manda descartar não contam.

    O índice dos planos também conta quadros decodificados.
    """
    info = V.sondar(arquivo)
    return {**info, "quadros": info["quadros"] - CAD._descartados(arquivo)}


def planejar(info, planos, log=False):
    """Trechos em ordem [(primeiro, último, receita)] e os intervalos sem receita.

    `planos`: itens do projeto ({"primeiro", "ultimo", "receita"}). Recusa planos sobrepostos:
    um quadro não pode ter duas receitas.
    """
    trechos = sorted(((p["primeiro"], p["ultimo"], R.validar(p["receita"])) for p in planos), key=lambda t: t[:2])
    if not trechos:
        raise V.VideoInvalido("nenhum plano deste vídeo tem receita guardada")
    total, vazios, proximo = info["quadros"], [], 0
    for i, (a, b, _) in enumerate(trechos):
        if not 0 <= a <= b < total:
            raise V.VideoInvalido(f"plano {a}–{b} fora do vídeo ({total} quadros)")
        if a < proximo:
            ant = trechos[i - 1]
            raise V.VideoInvalido(f"os planos {ant[0]}–{ant[1]} e {a}–{b} se sobrepõem; tire a receita de um deles")
        if a > proximo:
            vazios.append((proximo, a - 1))
        proximo = b + 1
    if proximo < total:
        vazios.append((proximo, total - 1))
    if log:
        neutra = R.identidade("conversao", "Só conversão para Rec.709")
        trechos = sorted(trechos + [(a, b, neutra) for a, b in vazios], key=lambda t: t[:2])
    return trechos, vazios


def identificador(trechos, tamanho, superbrancos, sinal):
    """Hash do que define a cor do filme: mesma decupagem e mesmas receitas, mesmo nome."""
    doc = {"trechos": [[a, b, R.hash_receita(r)] for a, b, r in trechos], "lut": tamanho,
           "superbrancos": bool(superbrancos), "sinal": sinal}
    return "filme:" + hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()


def _intervalos(trechos):
    """Hash da receita -> intervalos de quadros, juntando planos vizinhos com a mesma receita."""
    mapa = {}
    for a, b, rec in trechos:
        partes = mapa.setdefault(R.hash_receita(rec), (rec, []))[1]
        if partes and partes[-1][1] == a - 1:
            partes[-1][1] = b
        else:
            partes.append([a, b])
    return mapa


def _opcao_grafo(grafo, pasta):
    if len(grafo) <= GRAFO_MAX:
        return ["-vf", grafo]
    arquivo = pasta / "grafo.txt"
    arquivo.write_text(grafo, "utf-8")
    ajuda = subprocess.run([V.ferramenta("ffmpeg"), "-hide_banner", "-h", "full"], capture_output=True, timeout=120).stdout
    # -filter_script foi substituído por -/opção no FFmpeg 7.
    return ["-filter_script:v" if b"-filter_script" in ajuda else "-/filter:v", str(arquivo)]


def _rodar(cmd, total, ao_progresso, cancelar):
    """Roda o FFmpeg lendo o andamento. Cancelar encerra o processo."""
    cmd = [cmd[0], "-progress", "pipe:1", "-nostats", *cmd[1:]]
    with tempfile.TemporaryFile() as erros:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=erros, stdin=subprocess.DEVNULL)
        try:
            for linha in p.stdout:
                if cancelar and cancelar():
                    raise FilmeCancelado("render cancelado; nada foi gravado")
                chave, _, valor = linha.decode("ascii", "replace").strip().partition("=")
                if chave == "frame" and valor.strip().isdigit() and ao_progresso:
                    ao_progresso("render", min(int(valor), total), total)
            p.wait()
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
            p.stdout.close()
        if cancelar and cancelar():
            raise FilmeCancelado("render cancelado; nada foi gravado")
        if p.returncode:
            erros.seek(0)
            raise V.VideoInvalido(f"ffmpeg falhou: {erros.read().decode('utf8', 'replace')[-400:]}")


def renderizar(entrada, saida, planos, codec="prores", declarado=None, pix=None, tamanho=33,
               superbrancos=False, ao_progresso=None, cancelar=None):
    """Renderiza `entrada` inteira, cada plano com sua receita. Devolve o manifesto (gravado ao lado).

    `ao_progresso(etapa, feito, total)` recebe as etapas "luts", "render" e "conferir";
    `cancelar()` verdadeiro interrompe e apaga o parcial.
    """
    entrada, saida = Path(entrada), Path(saida)
    pix = V.conferir_saida(entrada, saida, codec, pix)
    if tamanho not in (33, 65):
        raise V.VideoInvalido("o tamanho da LUT deve ser 33 ou 65")
    info = sondar(entrada)
    sig = V.sinal(info, declarado)
    log = sig["espaco"] in E.LOG_CAMERA
    superbrancos = bool(superbrancos) and not log
    trechos, vazios = planejar(info, planos, log)
    sig_out = {**sig, "espaco": SAIDA_TELA if log else sig["espaco"]}
    filme = identificador(trechos, tamanho, superbrancos, sig)
    mapa = _intervalos(trechos)
    hashes = [h for h, (rec, _) in mapa.items() if not R.neutra(rec)]
    anteriores = V.receitas_aplicadas(entrada, info)
    if filme in anteriores or set(hashes) & set(anteriores):
        raise V.VideoInvalido("este vídeo já tem uma destas receitas aplicada (aplicação dupla recusada); "
                              "renderize a partir do original")
    fps = Fraction(info["fps"])
    if codec in BITS_POR_PIXEL:
        precisa = info["largura"] * info["altura"] * info["quadros"] * BITS_POR_PIXEL[codec] / 8
        livre = shutil.disk_usage(saida.parent).free
        if precisa > livre:
            raise V.VideoInvalido(f"o arquivo pode chegar a {precisa / 1e9:.1f} GB e o disco tem {livre / 1e9:.1f} GB "
                                  "livres; libere espaço, escolha outra pasta ou use h264-10")
    cadeia = anteriores + [filme] + hashes
    etiqueta = ",".join(cadeia)
    if len(etiqueta) > ETIQUETA_MAX:  # a lista completa fica no manifesto ao lado
        etiqueta = ",".join(anteriores + [filme])
    inicio = time.monotonic()
    tmp = saida.with_name(f".{saida.stem}.parcial-{os.getpid()}{saida.suffix}")
    pasta_luts = Path(tempfile.mkdtemp(prefix=".vangogh-luts-", dir=saida.parent)).resolve()
    try:
        filtros, luts = [], {}
        for i, (h, (rec, partes)) in enumerate(mapa.items()):
            if cancelar and cancelar():
                raise FilmeCancelado("render cancelado; nada foi gravado")
            if ao_progresso:
                ao_progresso("luts", i, len(mapa))
            _, dados, man = L.exportar(rec, tamanho, "suave" if log else "recortar", "tetraedrica",
                                       sig["espaco"], sig_out["espaco"], superbrancos=superbrancos)
            cube = pasta_luts / f"{i:04d}.cube"
            cube.write_bytes(dados)
            quando = "+".join(f"between(n,{a},{b})" for a, b in partes)
            filtros.append(f"lut3d=file='{V.caminho_filtro(cube)}':interp=tetrahedral:enable='{quando}'")
            luts[h] = {"hash": man["artifact"]["hash"], "receita": man["recipe"],
                       "fidelidade": man["transform"]["fidelity"], "nao_levado": man["transform"]["not_carried"]}
        ida, volta = V.conversoes(sig, sig_out, pix)
        grafo = ",".join([ida, *filtros, volta])
        cmd = V.comando_render(entrada, tmp, _opcao_grafo(grafo, pasta_luts), sig_out, codec, pix, etiqueta,
                               ["-fps_mode", "passthrough"])
        _rodar(cmd, info["quadros"], ao_progresso, cancelar)
        if ao_progresso:
            ao_progresso("conferir", 0, 1)
        feito = V.sondar(tmp)
        if feito["quadros"] != info["quadros"]:
            raise V.VideoInvalido(f"o render saiu com {feito['quadros']} quadros e o original tem {info['quadros']}; "
                                  "o arquivo foi descartado")
        man = {"schema": ESQUEMA, "generator": f"vangogh {__version__}",
               "ffmpeg": subprocess.check_output([V.ferramenta("ffmpeg"), "-version"]).decode().splitlines()[0],
               "filme": filme, "entrada": {**info, "hash": V._sha_arquivo(entrada)}, "sinal": sig, "sinal_saida": sig_out,
               "lut": {"size": tamanho, "superbrancos": superbrancos}, "luts": luts,
               "planos": [{"primeiro": a, "ultimo": b, "receita": R.hash_receita(rec)} for a, b, rec in trechos],
               "sem_receita": [{"primeiro": a, "ultimo": b} for a, b in vazios],
               "receitas_aplicadas": cadeia, "codec": codec, "sem_perda": V.CODECS[codec]["sem_perda"], "pix_fmt": pix,
               "duracao_s": round(float(info["quadros"] / fps), 3) if fps else None,
               "saida": {"arquivo": saida.name, "quadros": feito["quadros"], "bytes": tmp.stat().st_size,
                         "hash": V._sha_arquivo(tmp)},
               "tempo_s": round(time.monotonic() - inicio, 1)}
        if saida.exists():
            raise V.VideoInvalido(f"{saida} apareceu durante o render; não sobrescrevo")
        os.replace(tmp, saida)
        Path(f"{saida}.vangogh.json").write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n", "utf-8")
        return man
    finally:
        if tmp.exists():
            tmp.unlink()
        shutil.rmtree(pasta_luts, ignore_errors=True)
