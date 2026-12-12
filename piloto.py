# SPDX-License-Identifier: Apache-2.0
"""Ajuste de uma transformação RGB sintética, com validação independente e teste de LUTs."""
from pathlib import Path
from itertools import product
import json
import random
import shutil
import struct
import subprocess
import tempfile

from vangogh.motor import PESOS_BT709 as PESOS, PIVO_PADRAO as CINZA, luma
from vangogh.motor import aplicar_global as aplicar
from vangogh.ajuste import NEUTRO, ajustar_global as ajustar
from vangogh.medicao import LIMITE_PILOTO as LIMITE, medir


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
