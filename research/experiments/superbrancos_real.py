# SPDX-License-Identifier: Apache-2.0
"""Superbrancos num clipe real (lacuna 9 de docs/CAMERAS.md).

Aplica a receita identidade com três LUTs (0..1 recortar, 0..1,1 recortar, 0..1,1 suave)
aos primeiros segundos do clipe e compara a luma de saída (10 bits) com a de entrada (8 bits).
Grava só números; nenhum quadro é salvo fora da pasta temporária.

Uso: python research/experiments/superbrancos_real.py clipe.MP4 saida.json [segundos]
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from vangogh import lut as L, receita as R, video as V  # noqa: E402

RAIZ = Path(__file__).resolve().parents[2]


def luma(arquivo, fmt, quadro=0):
    info = V.sondar(arquivo)
    w, h = info["largura"], info["altura"]
    raw = subprocess.check_output([V.ferramenta("ffmpeg"), "-v", "error", "-i", str(arquivo), "-vf",
                                   f"select=eq(n\\,{quadro}),extractplanes=y", "-frames:v", "1",
                                   "-f", "rawvideo", "-pix_fmt", fmt, "-"], timeout=600)
    if fmt == "gray":
        return list(raw[:w * h])
    import struct
    return list(struct.unpack(f"<{w * h}H", raw[:2 * w * h]))


def main(clipe, destino, segundos="2"):
    rec = R.ler((RAIZ / "examples" / "identity.json").read_bytes())
    ent = luma(clipe, "gray")
    acima = [i for i, y in enumerate(ent) if y > 235]
    abaixo = [i for i, y in enumerate(ent) if y < 200]
    res = {"clipe": Path(clipe).name, "ffmpeg": subprocess.check_output([V.ferramenta("ffmpeg"), "-version"])
           .decode().splitlines()[0], "pixels": len(ent), "fracao_acima_235": len(acima) / len(ent),
           "niveis_entrada_acima_235": len({ent[i] for i in acima}), "casos": {}}
    with tempfile.TemporaryDirectory() as t:
        d = Path(t)
        for rotulo, pol, sb in (("lut-0-1-recortar", "recortar", False), ("lut-0-1.1-recortar", "recortar", True),
                                ("lut-0-1.1-suave", "suave", True)):
            nome, dados, man = L.exportar(rec, 33, pol, entrada="rec709-bt1886", saida="rec709-bt1886",
                                          superbrancos=sb)
            (d / nome).write_bytes(dados)
            saida = d / f"{rotulo}.mkv"
            V.aplicar(clipe, saida, d / nome, man, codec="ffv1", ffmpeg_extra=("-t", segundos))
            out = luma(saida, "gray10le")
            err = lambda idx: sum(abs(out[i] / 4 - ent[i]) for i in idx) / max(1, len(idx))  # noqa: E731
            res["casos"][rotulo] = {
                "erro_medio_codigos8_entrada_abaixo_200": round(err(abaixo), 3),
                "erro_medio_codigos8_entrada_acima_235": round(err(acima), 3),
                "media_saida8_acima_235": round(sum(out[i] for i in acima) / max(1, len(acima)) / 4, 2),
                "niveis_saida_acima_235": len({out[i] for i in acima}),
                "max_saida10": max(out)}
            saida.unlink()
    Path(destino).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
