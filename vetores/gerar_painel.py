# SPDX-License-Identifier: Apache-2.0
"""Vetores de paridade entre o painel (JavaScript) e a referência Python (P4).

1. pixels-srgb8.json (e pixels-bt1886-8.json, exibição Rec.709 do estúdio): códigos sRGB de 8 bits -> receita no espaço de trabalho linear
   -> códigos sRGB de 8 bits, como o painel desenha. Usa vangogh.espacos (validado contra
   tabelas, zscale e OCIO) e vangogh.receita. Arredondamento: floor(255·v + 0,5) depois
   de limitar a [0, 1], o mesmo do painel.
2. canonicos.json: forma canônica e hash SHA-256 de receitas, para o painel calcular o
   mesmo hash que o Python.
3. receitas-v2-v5.json: saídas em ponto flutuante de R.aplicar para os exemplos v2 a v5, em
   cores com negativos e superbrancos; o painel precisa bater a 1e-12.

Rode com: python vetores/gerar_painel.py
"""
import json
import random
import sys
from math import floor
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from vangogh import espacos as E  # noqa: E402
from vangogh import receita as R  # noqa: E402

DOM = {"model": "rgb", "primaries": "bt709", "white": "d65", "transfer": "linear"}


def doc(id_, ops, intensidade=1.0):
    return {"schema": R.ESQUEMA, "id": id_, "name": id_, "revision": 1,
            "domain": {"input": dict(DOM), "output": dict(DOM)}, "operations": ops, "intensity": intensidade}


EXEMPLOS = ("identity", "wheat", "piloto-alvo", "v2-balanco-cdl", "v3-curvas", "v4-secundaria", "v5-adaptacao")


def receitas():
    ex = {n: json.loads((RAIZ / "examples" / f"{n}.json").read_text("utf-8")) for n in EXEMPLOS}
    return {
        **ex,
        # Ordem diferente: força o caminho genérico do painel (saturação antes de operação por canal).
        "ordem-invertida": doc("ordem-invertida", [{"op": "saturation", "amount": 1.6},
                                                    {"op": "exposure", "ev": 0.7},
                                                    {"op": "contrast", "power": 0.85, "pivot": 0.18}]),
        "meia-intensidade": doc("meia-intensidade", [{"op": "contrast", "power": 1.3, "pivot": 0.18},
                                                      {"op": "exposure", "ev": -0.3},
                                                      {"op": "saturation", "amount": 0.0}], 0.5),
        "desligada": doc("desligada", [{"op": "exposure", "ev": 1.5, "enabled": False},
                                       {"op": "saturation", "amount": 1.4}]),
        # v2 por canal com ganhos diferentes: o caminho rápido precisa de uma tabela por canal.
        "v2-por-canal": {**doc("v2-por-canal", [{"op": "white_balance", "gains": [1.2, 1.0, 0.8]},
                                                {"op": "curves", "red": [[0.0, 0.05], [0.5, 0.55], [1.0, 1.0]]},
                                                {"op": "saturation", "amount": 1.1}]), "schema": R.ESQUEMA_V3},
    }


def pixel8(c, rec, ida, volta):
    lin = R.aplicar(ida(tuple(x / 255 for x in c)), rec)
    return [int(floor(255 * min(1.0, max(0.0, v)) + 0.5)) for v in volta(lin)]


def main():
    rnd = random.Random(26084)
    cores = [[g, g, g] for g in range(256)] + [[rnd.randrange(256) for _ in range(3)] for _ in range(512)]
    ida, volta = E.Conversor("srgb", "linear-bt709"), E.Conversor("linear-bt709", "srgb")
    casos = {}
    for nome, d in receitas().items():
        rec = R.validar(d)
        casos[nome] = {"receita": d, "saidas": [pixel8(c, rec, ida, volta) for c in cores]}
    (RAIZ / "vetores" / "pixels-srgb8.json").write_text(json.dumps(
        {"descricao": "sRGB 8 bits -> receita (v1 a v5) em RGB linear BT.709 -> sRGB 8 bits; gerado por vetores/gerar_painel.py",
         "entradas": cores, "casos": casos}, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")
    # Exibição Rec.709 do estúdio (B.4): mesmo caminho com o sinal BT.1886 (potência 2,4).
    ida, volta = E.Conversor("rec709-bt1886", "linear-bt709"), E.Conversor("linear-bt709", "rec709-bt1886")
    casos = {}
    for nome, d in receitas().items():
        rec = R.validar(d)
        casos[nome] = {"receita": d, "saidas": [pixel8(c, rec, ida, volta) for c in cores]}
    (RAIZ / "vetores" / "pixels-bt1886-8.json").write_text(json.dumps(
        {"descricao": "Rec.709 BT.1886 8 bits -> receita (v1 a v5) em RGB linear BT.709 -> BT.1886 8 bits; gerado por vetores/gerar_painel.py",
         "entradas": cores, "casos": casos}, ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")

    extras = [doc("pequenos", [{"op": "exposure", "ev": 5e-05}, {"op": "contrast", "power": 0.001, "pivot": 0.001}]),
              doc("inteiros", [{"op": "exposure", "ev": 2}, {"op": "saturation", "amount": 0}], 1),
              dict(doc("acentuacao", [{"op": "saturation", "amount": 0.1 + 0.2}]), name="Acentuação ç \"aspas\" \\ barra"),
              doc("limites", [{"op": "exposure", "ev": -10}, {"op": "contrast", "power": 4, "pivot": 1},
                              {"op": "saturation", "amount": 4}], 0.0001)]
    rnd2 = random.Random(4242)
    flutuantes = [[0.0, 0.0, 0.0], [0.18, 0.18, 0.18], [1.0, 1.0, 1.0], [1.2, 1.1, 1.05], [-0.01, 0.02, 0.5]] + \
        [[round(rnd2.uniform(-0.02, 1.2), 6) for _ in range(3)] for _ in range(200)]
    casos_f = {}
    for nome in ("v2-balanco-cdl", "v3-curvas", "v4-secundaria", "v5-adaptacao"):
        rec = R.ler((RAIZ / "examples" / f"{nome}.json").read_bytes())
        casos_f[nome] = {"arquivo": f"examples/{nome}.json", "saidas": [list(R.aplicar(x, rec)) for x in flutuantes]}
    (RAIZ / "vetores" / "receitas-v2-v5.json").write_text(json.dumps(
        {"descricao": "Saídas de vangogh.receita.aplicar (referência) para receitas v2 a v5; gerado por vetores/gerar_painel.py",
         "tolerancia_absoluta": 1e-12, "entradas": flutuantes, "casos": casos_f},
        ensure_ascii=False, separators=(",", ":")) + "\n", "utf-8")
    canon = []
    for d in list(receitas().values()) + extras:
        rec = R.validar(d)
        canon.append({"documento": d, "canonico": R.canonico(rec).decode("utf-8"), "hash": R.hash_receita(rec)})
    (RAIZ / "vetores" / "canonicos.json").write_text(json.dumps(canon, ensure_ascii=False, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
