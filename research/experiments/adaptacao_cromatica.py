# SPDX-License-Identifier: Apache-2.0
"""Experimento: qual adaptação cromática a receita v5 deve usar para temperatura e tint.

Verdade espectral: as 24 cores da carta (refletâncias médias da BabelColor, em colour-science)
iluminadas por corpo negro de 2.700 a 10.000 K e pelo D65, integradas com o observador CIE 1931.
A câmera é colorimétrica e fica balanceada em D65 (o caso de quem filma com balanço fixo). A
correção recebe só o branco da cena e precisa aproximar a carta sob D65. Erro: ΔE2000 contra a
carta sob D65 (Lab com branco D65).

Métodos: ganhos por canal no RGB BT.709 (o `white_balance` da v2), Von Kries (cones de
Hunt-Pointer-Estévez), Bradford, CAT02 e CAT16, todos levando o branco da cena ao D65.

Também confere a matriz de `vangogh.adaptacao` contra a do colour-science e a aproximação de
Krystek contra o locus de Ohno (2013).

Exige colour-science 0.4.7 e scipy (fora do núcleo). Uso:
python -B research/experiments/adaptacao_cromatica.py > research/findings/adaptacao-cromatica.json
"""
import json
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
import colour  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vangogh import adaptacao as A  # noqa: E402

FORMA = colour.SpectralShape(380, 780, 5)
CMFS = colour.MSDS_CMFS["CIE 1931 2 Degree Standard Observer"].copy().align(FORMA)
CARTA = colour.SDS_COLOURCHECKERS["BabelColor Average"]
M709 = colour.models.RGB_COLOURSPACE_BT709
D65_XY = np.array(A.D65)


def render(iluminante):
    xyz = np.array([colour.sd_to_XYZ(CARTA[n].copy().align(FORMA), CMFS, iluminante) for n in CARTA]) / 100
    branco = colour.sd_to_XYZ(colour.sd_ones(FORMA), CMFS, iluminante) / 100
    return xyz / branco[1], branco / branco[1]


def main():
    ref, ref_w = render(colour.SDS_ILLUMINANTS["D65"].copy().align(FORMA))
    lab_ref = colour.XYZ_to_Lab(ref, colour.XYZ_to_xy(ref_w))
    resultados = []
    for t in (2700, 3200, 4300, 5600, 8000, 10000):
        xyz, w = render(colour.sd_blackbody(t, FORMA))
        rgb = xyz @ M709.matrix_XYZ_to_RGB.T
        ganhos = (M709.matrix_XYZ_to_RGB @ ref_w) / (M709.matrix_XYZ_to_RGB @ w)
        saidas = {"ganhos_rgb709": (rgb * ganhos) @ M709.matrix_RGB_to_XYZ.T}
        for m in ("Von Kries", "Bradford", "CAT02", "CAT16"):
            cat = colour.adaptation.matrix_chromatic_adaptation_VonKries(w, ref_w, transform=m)
            saidas[m.lower().replace(" ", "_")] = xyz @ cat.T
        # O próprio motor: branco da cena em xy -> receita v5 em RGB BT.709 linear.
        mv = np.array(A.matriz(tuple(colour.XYZ_to_xy(w))))
        saidas["vangogh_v5"] = (rgb @ mv.T) @ M709.matrix_RGB_to_XYZ.T
        linha = {"kelvin": t}
        for k, v in saidas.items():
            d = colour.delta_E(colour.XYZ_to_Lab(v, colour.XYZ_to_xy(ref_w)), lab_ref, method="CIE 2000")
            linha[k] = {"de2000_media": round(float(d.mean()), 3), "de2000_max": round(float(d.max()), 3)}
        resultados.append(linha)
    matriz = []
    for w in ([0.423919, 0.406238], [0.28, 0.29]):
        cat = colour.adaptation.matrix_chromatic_adaptation_VonKries(
            colour.xy_to_XYZ(w), colour.xy_to_XYZ(D65_XY), transform="Bradford")
        ref_m = M709.matrix_XYZ_to_RGB @ cat @ M709.matrix_RGB_to_XYZ
        matriz.append({"branco": w, "dif_max": float(np.abs(np.array(A.matriz(tuple(w))) - ref_m).max())})
    locus = [{"kelvin": t, "krystek_vs_ohno_uv": float(np.abs(np.array(A.planck_uv(t)) - colour.temperature.CCT_to_uv_Ohno2013(
        np.array([t, 0.0]))).max())} for t in (2000, 3200, 5600, 6504, 10000, 15000)]
    print(json.dumps({"colour_science": colour.__version__, "carta": "BabelColor Average, 24 cores",
                      "erro_contra_carta_em_d65": resultados, "matriz_vs_colour": matriz, "locus": locus},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
