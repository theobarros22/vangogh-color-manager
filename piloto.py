# SPDX-License-Identifier: Apache-2.0
"""Ajuste de uma transformação RGB sintética, com validação independente e teste de LUTs."""
from pathlib import Path
from itertools import product
from statistics import linear_regression
from math import log2, sqrt, ceil, isfinite
import json
import random
import shutil
import struct
import subprocess
import tempfile

NEUTRO = (0., 1., 1.)
CINZA = 0.18
LIMITE = 0.002
PESOS = (0.2126, 0.7152, 0.0722)


def luma(rgb):
    return sum(c*w for c, w in zip(rgb, PESOS))


def aplicar(rgb, receita):
    ev, contraste, sat = receita
    t = [CINZA * 2**ev * (x/CINZA)**contraste for x in rgb]
    y = luma(t)
    return tuple(y + sat*(x-y) for x in t)


def ajustar(carta):
    # Cinzas identificam ganho e expoente. As diferenças para o neutro
    # identificam a saturação por mínimos quadrados, sem pesos treinados.
    xy = [(log2(r[0]/CINZA), log2(luma(v)/CINZA)) for r, v in carta
          if max(r)==min(r) and r[0]>0 and luma(v)>0]
    if len(set(x for x,y in xy)) < 2:
        raise ValueError("Cinzas insuficientes")
    contraste, ev = linear_regression(*zip(*xy))
    num = den = 0.
    for r, v in carta:
        base = aplicar(r, (ev, contraste, 1.))
        y = luma(base)
        for a,b in zip(base,v):
            num += (a-y)*(b-y)
            den += (a-y)**2
    if den < 1e-9:
        raise ValueError("Amostra sem diversidade cromática")
    return ev, contraste, num/den


def medir(real, ref):
    erros = []
    for x, y in zip(real, ref, strict=True):
        if len(x) != 3 or len(y) != 3 or not all(map(isfinite, (*x, *y))):
            raise ValueError('Esperadas duas cores RGB finitas')
        erros.append(max(abs(a-b) for a,b in zip(x,y)))
    erros.sort()
    if not erros or not all(map(isfinite, erros)):
        raise ValueError("Medição inválida")
    n = len(erros)
    return dict(n=n, rmse_pior_canal=sqrt(sum(e*e for e in erros)/n),
                p95=erros[ceil(.95*n)-1], maximo=max(erros))


def avaliar(transformacao, pontos):
    carta = list(product((0., .06, .18, .45, .8, 1.), repeat=3))
    assert set(carta).isdisjoint(pontos)
    receita = ajustar([(x, transformacao(x)) for x in carta])
    ref = [transformacao(x) for x in pontos]
    final = medir([aplicar(x, receita) for x in pontos],ref)
    ativos = {k:v for k,v,n in zip(("ev","contraste","saturacao"),receita,NEUTRO)
              if abs(v-n)>1e-8}
    return dict(ajuste=len(carta), controles=ativos, inicial=medir(pontos,ref),
                final=final, aceito=final["maximo"]<=LIMITE), receita


def ffmpeg(exe, pasta, pontos, receita, n):
    arquivo = pasta / "piloto.cube"
    with arquivo.open("w", encoding="ascii", newline="\n") as out:
        out.write(f"LUT_3D_SIZE {n}\n")
        for b,g,r in product((i/(n-1) for i in range(n)), repeat=3):
            v = aplicar((r,g,b), receita)
            if min(v)<0 or max(v)>1:
                raise ValueError("Fora do domínio do piloto")
            out.write("%.10f %.10f %.10f\n"%v)
    dados = b"".join(struct.pack("<3H",*(round(c*65535) for c in x)) for x in pontos)
    cmd = [exe,"-v","error","-f","rawvideo","-pix_fmt","rgb48le","-s","64x64",
           "-i","pipe:0","-vf","format=gbrp16le,lut3d=file=piloto.cube:interp=tetrahedral,format=rgb48le",
           "-frames:v","1","-f","rawvideo","-pix_fmt","rgb48le","pipe:1"]
    raw = subprocess.run(cmd,cwd=pasta,input=dados,stdout=subprocess.PIPE,check=True,timeout=30).stdout
    leitura = [tuple(c/65535 for c in x) for x in struct.iter_unpack("<3H",raw)]
    m = medir(leitura, [aplicar(x,receita) for x in pontos])
    return dict(grade=n, passa=m["maximo"]<=LIMITE, **m)


def main():
    rnd = random.Random(26776)
    pontos = [tuple(rnd.randrange(1,65535)/65535 for _ in range(3)) for _ in range(4096)]
    # Referência artificial conhecida somente pelo gerador. Não há conversão de gama.
    alvo = (-.45,1.12,.78)
    def oraculo(x):
        r,g,b = [2**(-.45)*.18**(-.12)*c**1.12 for c in x]
        y = .2126*r+.7152*g+.0722*b
        return tuple(.78*c+.22*y for c in (r,g,b))
    def seletivo(x):
        r,g,b = oraculo(x)
        return (r-.35*max(0,r-max(g,b)),g,b)
    positivo, rec = avaliar(oraculo,pontos)
    neutro,_ = avaliar(lambda x:x,pontos)
    negativo,_ = avaliar(seletivo,pontos)
    if not (positivo["aceito"] and max(abs(a-b) for a,b in zip(rec,alvo))<1e-9
            and neutro["aceito"] and not neutro["controles"] and not negativo["aceito"]):
        raise RuntimeError("Falha nos controles")
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("FFmpeg ausente")
    with tempfile.TemporaryDirectory() as pasta:
        testes = [ffmpeg(exe,Path(pasta),pontos,rec,n) for n in (17,33,65)]
    if not testes[-1]["passa"]:
        raise RuntimeError(testes)
    print(json.dumps(dict(dominio="RGB linear sintetico 0 a 1", limite_maximo=LIMITE,
            conhecido=positivo, identidade=neutro, vermelho_seletivo=negativo,
            ffmpeg=subprocess.check_output([exe,"-version"]).decode().splitlines()[0],
            lut3d=testes),indent=2,allow_nan=False))


if __name__=="__main__":
    main()
