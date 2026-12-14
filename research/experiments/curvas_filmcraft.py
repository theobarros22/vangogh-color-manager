# SPDX-License-Identifier: Apache-2.0
"""Paridade das curvas de vangogh/curvas.py com as do FilmCraft (origem do porte).

Extrai `curve_lut` e `hue_lut` de crates/render/src/effects.rs de um clone do FilmCraft,
compila com rustc e compara 1001 amostras de cada caso com Curva.interna e CurvaPeriodica.
O FilmCraft calcula em float32; o VanGogh em float64.

Uso: python -B research/experiments/curvas_filmcraft.py CAMINHO_DO_FILMCRAFT
Precisa de rustc. Nada do FilmCraft é gravado no repositório.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
from vangogh.curvas import Curva, CurvaPeriodica  # noqa: E402

CASOS = {"s": [[0.0, 0.0], [0.25, 0.18], [0.5, 0.5], [0.75, 0.85], [1.0, 1.0]],
         "ingreme": [[0.0, 0.0], [0.1, 0.6], [0.2, 0.65], [1.0, 1.0]],
         "pontas_soltas": [[0.1, 0.05], [0.5, 0.5], [0.9, 1.0]],
         "nao_monotonica": [[0.0, 0.2], [0.3, 0.8], [0.6, 0.1], [1.0, 0.9]]}
MATIZ = [[0.05, 0.8], [0.3, 0.5], [0.6, 0.2], [0.95, 0.3]]
N = 1001


def main():
    fc = Path(sys.argv[1])
    src = (fc / "crates/render/src/effects.rs").read_text(encoding="utf-8")
    corpo = src[src.index("pub fn curve_lut"):src.index("/// Color Grading's other \"vs Sat\"")]
    casos = ",".join(f'("{k}", vec![{",".join(f"[{x}f32,{y}f32]" for x, y in v)}])' for k, v in CASOS.items())
    principal = f"""
fn main() {{
    let casos: Vec<(&str, Vec<[f32; 2]>)> = vec![{casos}];
    print!("{{{{");
    for (name, p) in casos.iter() {{ print!("\\"{{}}\\":{{:?}},", name, curve_lut(p, {N})); }}
    let h = hue_lut(&[{",".join(f"[{x}f32,{y}f32]" for x, y in MATIZ)}], {N}).unwrap();
    println!("\\"matiz\\":{{:?}}}}}}", h);
}}
"""
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "m.rs").write_text(corpo + principal)
        subprocess.run(["rustc", "-O", "m.rs", "-o", "m"], cwd=d, check=True)
        ref = json.loads(subprocess.check_output([str(Path(d) / "m")]))
    commit = subprocess.check_output(["git", "-C", str(fc), "rev-parse", "HEAD"]).decode().strip()
    res = {"filmcraft_commit": commit, "amostras": N, "diferenca_maxima": {}}
    for k, v in CASOS.items():
        c = Curva(v)
        res["diferenca_maxima"][k] = max(abs(c.interna(i / (N - 1)) - y) for i, y in enumerate(ref[k]))
    h = CurvaPeriodica(MATIZ)
    res["diferenca_maxima"]["matiz"] = max(abs(h(i / (N - 1)) - y) for i, y in enumerate(ref["matiz"]))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
