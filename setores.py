# SPDX-License-Identifier: Apache-2.0
"""Extensão independente. Seleciona um setor dominante usando só a carta de ajuste."""
from piloto import aplicar, ajustar, medir, LIMITE
from itertools import product
from random import Random
import json

def margem(rgb,i):
    return max(0.,rgb[i]-max(rgb[(i+1)%3],rgb[(i+2)%3]))

def modificar(rgb,i,k):
    return tuple(c-k*margem(rgb,i) if j==i else c for j,c in enumerate(rgb))

def candidato(carta,i):
    # Para saturação positiva, a ordem dos canais é mantida pelo ajuste global.
    # Estimamos os controles globais nas regiões não atingidas pelo setor candidato.
    rec=ajustar([(x,y) for x,y in carta if margem(x,i)==0])
    antes=[(aplicar(x,rec),y) for x,y in carta]
    den=sum(margem(a,i)**2 for a,_ in antes)
    if den<1e-9: raise ValueError("Canal sem amostras")
    k=sum(margem(a,i)*(a[i]-b[i]) for a,b in antes)/den
    k=min(1,max(0,k))
    return rec,i,k

def prever(x,modelo):
    rec,i,k=modelo
    return modificar(aplicar(x,rec),i,k)

def ensaio(alvo):
    carta=[(x,alvo(x)) for x in product((0.,.06,.18,.45,.8,1.),repeat=3)]
    simples=ajustar(carta),0,0
    def custo(modelo):
        return medir([prever(x,modelo) for x,y in carta],[y for x,y in carta])["maximo"]
    modelo=simples
    if custo(simples)>LIMITE:
        modelo=min([simples]+[candidato(carta,i) for i in range(3)],key=custo)
    # Uma nova semente evita usar as amostras do ensaio anterior para selecionar o modelo.
    rng=Random(7004)
    pts=[tuple(rng.random() for _ in range(3)) for _ in range(4096)]
    assert set(pts).isdisjoint(x for x,_ in carta)
    def avaliar(m):return medir([prever(x,m) for x in pts],[alvo(x) for x in pts])
    res=avaliar(modelo)
    return dict(setor="RGB"[modelo[1]] if modelo[2]>1e-8 else None,forca=modelo[2],
                global_apenas=avaliar(simples),com_selecao=res,aceito=res["maximo"]<=LIMITE)

def base(x):return aplicar(x,(-.45,1.12,.78))
def vermelho(x):
    r,g,b=base(x)
    return r-.35*max(0,r-max(g,b)),g,b
def duplo(x):
    r,g,b=vermelho(x)
    return r,g,b-.25*max(0,b-max(r,g))

if __name__=="__main__":
    a,b,c=map(ensaio,(base,vermelho,duplo))
    if not (a["aceito"] and a["setor"] is None and b["aceito"] and b["setor"]=="R"
            and abs(b["forca"]-.35)<1e-8 and not c["aceito"]):
        raise RuntimeError((a,b,c))
    print(json.dumps(dict(global_simples=a,vermelho=b,dois_setores=c),indent=2))
