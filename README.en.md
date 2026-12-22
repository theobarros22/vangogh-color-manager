<div align="center">

<img src="docs/assets/branding/vangogh-logo.jpg" alt="VanGogh Color Manager â€” Official Logo" width="180" />

# VanGogh Color Manager

[ðŸ‡§ðŸ‡· PortuguÃªs](README.md) Â· **ðŸ‡ºðŸ‡¸ English** Â· [ðŸ‡¨ðŸ‡³ ç®€ä½“ä¸­æ–‡](README.zh-CN.md)

[![Color Tests](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml/badge.svg)](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml) Â· [Apache 2.0](LICENSE) Â· [Contributing](CONTRIBUTING.md)

</div>

![VanGogh Color Manager â€” Cinema Color. Open Precision.](docs/assets/showcase/en/hero-en.jpg)

### ðŸŽ¬ Animated Project Tour

![Animated Tour â€” VanGogh Color Manager](docs/assets/showcase/vangogh-presentation.gif)

---

**VanGogh Color Manager** is an open-source color grading engine for film and photography: clone reference looks, craft editable color recipes, control color with mathematical precision, and export verified 3D LUTs for professional NLEs. The core philosophy is approving a look on a reference frame and applying it across a sequence or batch while preserving individual technical corrections for every camera, photo, or shot.

> Picture a ceremony filmed with two cameras and photographed between window daylight and warm hall tungsten. Every image gets its own technical correction. The approved look unifies the entire set. Whenever a shot needs a custom adjustment, the exception stays bound to it. That is the workflow we are building.

---

## Core capabilities

![VanGogh Color Manager â€” Core Capabilities](docs/assets/showcase/en/features-en.jpg)

| Pillar | What it does | Docs (PT) |
|---|---|---|
| **Clone Looks** | Estimates editable color recipes from before/after graded reference footage (with disjoint validation and `--balanco` white balance estimation) and reports when a look exceeds recipe v1 controls. | [CLONAR.md](docs/CLONAR.md) |
| **Editable Recipes (v1â€“v5)** | Strict schema, canonical SHA-256 hashing, and bit-exact parity between Python and JavaScript: **v1** (exposure, contrast, saturation), **v2** (white balance + ASC CDL), **v3** (tone & hue curves), **v4** (HSL/luma secondaries up to 8 layers), and **v5** (Bradford chromatic adaptation temperature & tint). | [v1](docs/receita-v1.md) Â· [v2](docs/receita-v2.md) Â· [v3](docs/receita-v3.md) Â· [v4](docs/receita-v4.md) Â· [v5](docs/receita-v5.md) |
| **Camera Log & Matching** | Native input transforms for **ARRI LogC3/4, Sony S-Log2/3, Panasonic V-Log, RED Log3G10, DaVinci Intermediate, and DJI D-Log** straight to Rec.709 in a single LUT; multi-camera matching via color charts (linear 3Ã—3 matrix). | [LOG.md](docs/LOG.md) Â· [CASAR-CAMERAS.md](docs/CASAR-CAMERAS.md) Â· [ESPACOS-DE-COR.md](docs/ESPACOS-DE-COR.md) |
| **10-bit Video & Cadence** | 10-bit FFmpeg pipeline (`zscale` + `lut3d` in `gbrpf32le`), hard-cut shot detection, Sony superwhite preservation (`--superbrancos`, Y 236â€“255), and 29.97p / 59.94p â†’ 23.976p cadence conversion (lossless conform, drop, or interpolate). | [VIDEO.md](docs/VIDEO.md) Â· [CADENCIA.md](docs/CADENCIA.md) Â· [LOTE.md](docs/LOTE.md) |
| **Local Studio & GPU Scopes** | Local browser studio that opens a film folder, stores a recipe per shot, renders real-time WebGL2 33Â³ tetrahedral 3D LUT previews with **Waveform, RGB Parade, and Vectorscope**, and packages as a standalone Windows executable. | [ESTUDIO.md](docs/ESTUDIO.md) Â· [DASHBOARD.md](docs/DASHBOARD.md) |
| **3D LUTs & Editor Packages** | `.cube` export (33Â³ or 65Â³) with fidelity manifests and double-application protection; dedicated per-shot LUT packages for **DaVinci Resolve** (including an automated timeline script) and **Adobe Premiere Pro**. | [EDITORES.md](docs/EDITORES.md) Â· [LUT.md](docs/benchmarks/LUT.md) Â· [INTEGRACOES.md](docs/INTEGRACOES.md) |

---

## End-to-end cinema workflow

![VanGogh Color Manager â€” From Camera Log to Final Delivery](docs/assets/showcase/en/workflow-en.jpg)

### ðŸ—ºï¸ Interactive Architecture Diagram (Archify)

> Click below to explore the **live interactive architecture diagram** in your browser (zoom & pan, node search, click any module for its *Semantic Passport*, light/dark theme, and `.svg` / `.excalidraw` export):
>
> [![Explore Interactive Architecture](https://img.shields.io/badge/ðŸ—ºï¸_Explore_Interactive_Architecture-Archify_Live-F3D478?style=for-the-badge)](https://theobarros22.github.io/vangogh-color-manager/interactive/architecture.html)

[![VanGogh Color Manager Interactive Architecture (Archify)](docs/interactive/story.svg)](https://theobarros22.github.io/vangogh-color-manager/interactive/architecture.html)

### 📊 Animated Color-Science Benchmarks (affectUI)

> [![Open Interactive Telemetry](https://img.shields.io/badge/📊_Open_Interactive_Telemetry-affectUI_Live-F3D478?style=for-the-badge)](https://theobarros22.github.io/vangogh-color-manager/interactive/telemetry.html)

[![Measured Color-Science Benchmarks — VanGogh Color Manager](docs/assets/showcase/vangogh-telemetry.gif)](https://theobarros22.github.io/vangogh-color-manager/interactive/telemetry.html)

1. **Camera Log Ingest:** Media probing (`ffprobe`), explicit camera Log / color-space declaration, and multi-camera color chart matching.
2. **VanGogh Studio:** Interactive per-shot grading in a local browser with WebGL2 33Â³ GPU preview, Bradford white-balance eyedropper, split reference comparison, and real-time scopes.
3. **3D LUT + Manifest:** `float32`/`float64` math with SHA-256 verification, measured LUT fidelity error, optional superwhite domain (`0..1.1`), and double-grading guardrails.
4. **Editors & Render:** Ready-to-use packages for **DaVinci Resolve** (Python script applies each shot's LUT to a clean local "VanGogh" version without touching your existing grade), **Adobe Premiere Pro**, or direct 10-bit FFmpeg ProRes / batch rendering.

---

## Interactive dashboard & local studio

![Experimental dashboard with side-by-side split view, exposure, contrast, saturation controls, and RGB histogram](docs/painel.png)

### Try it now in your browser (zero install)

1. Download the [main branch ZIP](https://github.com/theobarros22/vangogh-color-manager/archive/refs/heads/main.zip) and extract the folder.
2. Open [dashboard/index.html](dashboard/index.html) locally in your browser.
3. Drag the before/after divider, pick one of the starter looks, and tweak sliders, curves, secondaries, and color temperature while watching the Histogram, Waveform, RGB Parade, and Vectorscope.
4. Use **Download recipe** to save canonical JSON recipes and **Open recipe** to reload them. Legacy `vangogh.preview/0` files migrate automatically.

> To grade your own video folder and store one recipe per shot, launch the **Local Studio**:
> ```sh
> python -m vangogh estudio --pasta ./film
> ```

---

## Run tests, CLI & experiments

**Requirements:** Python 3.10+ (zero mandatory third-party packages). Video commands and `piloto.py` require FFmpeg (`zscale`, `lut3d`, `scdet`) on your `PATH`. Dashboard tests require Node 18+.

```sh
# Unit tests, Python/JS parity & E2E
python -m unittest -v                                              # 248+ tests (OpenColorIO optional)
node --test dashboard/receita.test.js dashboard/painel.test.js     # JS dashboard parity with Python
node tests/interface/painel_e2e.js                                 # Chromium dashboard E2E (Playwright)
node tests/interface/estudio_e2e.js                                # Chromium local studio E2E (Playwright + FFmpeg)

# Local Studio (grade a folder of film clips in your browser)
python -m vangogh estudio --pasta ./film

# Recipes, batch processing & 3D LUT export
python -m vangogh validar examples/wheat.json
python -m vangogh aplicar examples/wheat.json 0.18 0.18 0.18 1 0 0
python -m vangogh lote-plano examples/wheat.json photos/ out/ -o plan.json && python -m vangogh lote-aplicar plan.json --confirmar
python -m vangogh exportar-lut examples/wheat.json -n 33 -o out/
python -m vangogh exportar-lut examples/wheat.json --entrada srgb --saida srgb -o out/
python -m vangogh validar-lut out/sol-de-trigo-r1-33.manifest.json --receita examples/wheat.json

# 10-bit video pipeline, camera Log, look cloning, cadence & camera matching
python -m vangogh video-sondar movie.mov
python -m vangogh video-planos movie.mov
python -m vangogh video-aplicar movie.mov graded.mov luts/sol-de-trigo-r1-33-rec709-bt1886.manifest.json --codec prores
python -m vangogh clonar --antes shot.mov --depois graded-shot.mov -o look.json
python -m vangogh exportar-lut look.json -n 65 --politica suave --entrada arri-logc3-awg3 --saida rec709-bt1886 -o luts/
python -m vangogh exportar-lut look.json --entrada rec709-bt1886 --saida rec709-bt1886 --superbrancos -o luts/
python -m vangogh video-cadencia clips/*.MP4
python -m vangogh video-conformar C3876.MP4 C3876-24p.mp4 --modo conformar
python -m vangogh casar-cameras --referencia osmo.MP4 --carta-referencia 0.3,0.25,0.7,0.6 --camera a7iii.MP4 --carta 0.2,0.3,0.65,0.7 -o luts/
python -m vangogh editores --pasta ./film --alvo resolve           # or --alvo premiere
```

---

## Repository structure

| Folder | Role |
|---|---|
| `vangogh/` | Zero-dependency Python core engine (recipes, color math, LUTs, video, Log, cloning, studio, editors). |
| `dashboard/` | Interactive dashboard & local studio in JavaScript + WebGL2 with bit-exact Python parity. |
| `empacotar/` | PyInstaller spec to build the standalone Windows `VanGogh-Estudio.exe`. |
| `examples/` | Ready-to-use color recipes (v1 through v5, identity, and Wheat Sun). |
| `vetores/` | Canonical conformance vectors shared across Python and Node test suites. |
| `tests/` | Test suite organized by domain (color spaces, precision, LUTs, video, batch, cloning, studio, editors, E2E). |
| `research/` | Executable experiments, benchmarks, and recorded findings (`findings/`). |
| `docs/` | Architecture decisions, recipe specifications, benchmarks, evidence logs, and visual assets (`docs/assets/`). |

---

## Product direction

We are building an independent, verifiable color engine with dependable bridges into photography, video editing, **DaVinci Resolve**, and **Adobe Premiere Pro**. Our primary goal is provingâ€”with measured evidenceâ€”that an approved look survives intact as it moves from one environment to another.

<div align="center">

[Discussions](https://github.com/theobarros22/vangogh-color-manager/discussions) Â· [Report an Issue](https://github.com/theobarros22/vangogh-color-manager/issues/new/choose) Â· [Pull Requests](https://github.com/theobarros22/vangogh-color-manager/pulls)

</div>
