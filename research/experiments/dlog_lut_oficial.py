# SPDX-License-Identifier: Apache-2.0
"""Confere a curva e a gama DJI D-Log/D-Gamut (white paper X9) contra uma LUT oficial da DJI.

A LUT oficial não acompanha o repositório (é da DJI); o script só lê o arquivo local e grava
números. Hipótese testada: a LUT faz decodificar(log) -> matriz de gama -> curva de tela. Se a
curva de entrada for a certa, a luz de cena implícita na saída é função afim da luz de cena
decodificada em escala log (uma reta em stops); a curva errada deixa resíduo em forma de S.
O mesmo vale para a gama: a cor de saída deve seguir a matriz D-Gamut -> BT.709.

Uso: python research/experiments/dlog_lut_oficial.py LUT.cube saida.json
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vangogh import espacos as E, lut as L, transferencia as T  # noqa: E402


def ler(caminho):
    # A LUT da DJI tem comentários e linhas com tabulação; o leitor estrito do VanGogh aceita.
    texto = Path(caminho).read_text("ascii", errors="strict").replace("\t", " ")
    return L.ler_cube(texto)


def reta(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    a = my - b * mx
    res = [y - (a + b * x) for x, y in zip(xs, ys)]
    return a, b, math.sqrt(sum(r * r for r in res) / n), max(abs(r) for r in res)


def main(cube, destino):
    g = ler(cube)
    lut = lambda rgb: L.interpolar(rgb, g)  # noqa: E731
    saida_lin = lambda s: T.bt709_decodificar(s)  # noqa: E731  saída Rec.709 lida pela OETF
    res = {"lut": Path(cube).name, "tamanho": len(g)}

    # 1) Eixo neutro: preto, cinza e reta em stops para cada curva candidata.
    candidatas = {"dji-dlog": "D-Log X9", "sony-slog3": "S-Log3", "arri-logc3": "LogC3",
                  "panasonic-vlog": "V-Log", "sony-slog2": "S-Log2"}
    res["neutro"] = {"cinza_dlog_408": [round(c, 5) for c in lut((408 / 1023,) * 3)],
                     "entrada_preto_dlog_95": [round(c, 5) for c in lut((95 / 1023,) * 3)]}
    ajustes = {}
    for nome, rotulo in candidatas.items():
        cod, dec = T.LOGS[nome]
        xs, ys = [], []
        for k in range(-40, 21):  # -4 a +2 stops em torno de 18 %, passo 0,1 stop
            cena = 0.18 * 2 ** (k / 10)
            s = cod(cena)
            out = lut((s, s, s))[1]
            lo = saida_lin(out)
            if 0.002 < out < 0.98 and lo > 0:
                xs.append(math.log2(cena / 0.18))
                ys.append(math.log2(lo / 0.18))
        a, b, rms, mx = reta(xs, ys)
        ajustes[rotulo] = {"pontos": len(xs), "exposicao_stops": round(a, 3), "contraste": round(b, 4),
                           "residuo_rms_stops": round(rms, 4), "residuo_max_stops": round(mx, 4)}
    res["eixo_neutro_reta_em_stops"] = ajustes

    # 2) Gama: cores saturadas em luz de cena, codificadas em D-Log; ângulo entre a cor de saída e
    #    a prevista por cada matriz candidata (mesmo eixo neutro, só a gama muda).
    hip = {"D-Gamut -> BT.709": "dji-dgamut", "sem conversão (BT.709)": "bt709",
           "S-Gamut3.Cine -> BT.709": "sony-sgamut3cine", "ARRI AWG3 -> BT.709": "arri-awg3"}
    cod, _ = T.LOGS["dji-dlog"]
    cores = []
    for r in (0.05, 0.18, 0.4):
        for g_ in (0.05, 0.18, 0.4):
            for b in (0.05, 0.18, 0.4):
                if len({r, g_, b}) > 1:
                    cores.append((r, g_, b))
    angulos = {}
    mats = {r: E.matriz_conversao({"primaries": p, "white": "d65", "transfer": "linear"}, "linear-bt709")
            for r, p in hip.items()}
    # Mesmo conjunto de cores para todas as hipóteses: fora da faixa útil da saída ou com
    # previsão negativa em qualquer hipótese, a cor sai da comparação.
    validas = []
    for c in cores:
        out = lut(tuple(cod(v) for v in c))
        if max(out) <= 0.97 and min(out) >= 0.02 and all(min(E.aplicar_matriz(m, c)) > 0 for m in mats.values()):
            validas.append((c, [saida_lin(v) for v in out]))
    for rotulo, m in mats.items():
        erros = []
        for c, obt in validas:
            prev = E.aplicar_matriz(m, c)

            # Compara a direção em log (cromaticidade em stops), sem a curva de tom do eixo neutro.
            def dirc(v):
                lg = [math.log2(x) for x in v]
                mlg = sum(lg) / 3
                return [x - mlg for x in lg]
            d1, d2 = dirc(obt), dirc(prev)
            n1, n2 = math.sqrt(sum(x * x for x in d1)), math.sqrt(sum(x * x for x in d2))
            cos = sum(x * y for x, y in zip(d1, d2)) / (n1 * n2)
            erros.append(math.degrees(math.acos(max(-1.0, min(1.0, cos)))))
        angulos[rotulo] = {"cores": len(erros), "angulo_medio_graus": round(sum(erros) / len(erros), 2),
                           "angulo_max_graus": round(max(erros), 2)}
    res["gama_angulo_da_cor"] = angulos
    Path(destino).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
