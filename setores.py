# SPDX-License-Identifier: Apache-2.0
"""Extensão independente. Seleciona um setor dominante usando só a carta de ajuste."""
from vangogh.ajuste import ajustar_global as ajustar, prever_setor as prever, selecionar_modelo
from vangogh.medicao import LIMITE_PILOTO as LIMITE, medir
from vangogh.motor import aplicar_global as aplicar
from itertools import product
from random import Random
import json

def ensaio(alvo):
    carta=[(x,alvo(x)) for x in product((0.,.06,.18,.45,.8,1.),repeat=3)]
    modelo,simples=selecionar_modelo(carta,LIMITE)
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
