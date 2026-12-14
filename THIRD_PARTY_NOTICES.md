# Avisos de terceiros

O VanGogh é distribuído sob a Apache License 2.0 (`LICENSE`). Partes abaixo derivam de projetos de terceiros e mantêm o aviso original.

## FilmCraft

- Origem: https://github.com/storytold/filmcraft, commit `7319257b97163394d2c7217c0a37e8ea59f78f8b` (2026-12-14). Licença do projeto: MIT OR Apache-2.0; o VanGogh usa a opção MIT.
- O que foi portado de Rust para Python, com reescrita e testes próprios:
  - `vangogh/curvas.py`: interpolação das curvas (`curve_lut`, `hue_lut`, `vs_sat_lut` em `crates/render/src/effects.rs`) e a regra de inclinação 1 fora de [0, 1].
  - `research/experiments/casamento_faixas.py`: estatísticas Oklab por faixa tonal, peso de pele e resíduos (`crates/render/src/color_match.rs`). Só experimento; não entra no motor.
  - `vangogh/curvas.py` (`chave`) e `dashboard/receita.js` (`key`): a chave de secundária, adaptada de `hsl_key` em `crates/render/src/effects.rs` (rampas de matiz, saturação mínima e faixa de luma com suavidade; limites nas pontas desligados). `dashboard/receita.js` também espelha as curvas.
  - Ideia, sem código: o manifesto da LUT declara o que ela não carrega (`crates/render/src/lumetri_cube.rs`).
- Nada da interface, da GPU, dos presets nem das marcas do FilmCraft ou do ArtCraft foi copiado.

```
MIT License

Copyright (c) 2026 ArtCraft Team and the FilmCraft contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```
