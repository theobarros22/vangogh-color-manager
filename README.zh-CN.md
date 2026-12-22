<div align="center">

<img src="docs/assets/branding/vangogh-logo.jpg" alt="VanGogh Color Manager — 官方标志" width="180" />

# VanGogh Color Manager

[🇧🇷 Português](README.md) · [🇺🇸 English](README.en.md) · **🇨🇳 简体中文**

[![色彩测试](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml/badge.svg)](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml) · [Apache 2.0](LICENSE) · [参与贡献](CONTRIBUTING.md)

</div>

![VanGogh Color Manager — 电影级色彩 · 开源精准调色](docs/assets/showcase/zh/hero-zh.jpg)

---

**VanGogh Color Manager** 是一款面向影视与摄影的开源专业调色引擎：支持从参考画面克隆电影风格、创建可编辑调色配方、以数学精度管理色彩空间，并导出经校验的 3D LUT 至专业剪辑软件。核心理念是在参考帧上敲定视觉风格后，将其统一应用到整段序列或批量素材中，同时完整保留每台摄影机、每张照片或每个镜头的独立技术校正。

> 想象一场由双机位拍摄、同时横跨自然窗光与室内暖光的婚礼仪式。每段画面先完成各自的技术校正，再由审核通过的电影风格统一整体观感；当某个镜头需要微调时，例外调整会自动绑定到该镜头。这正是 VanGogh 所构建的调色体验。

---

## 核心功能一览

![VanGogh Color Manager — 核心功能一览](docs/assets/showcase/zh/features-zh.jpg)

| 核心模块 | 功能特性 | 技术文档 (PT) |
|---|---|---|
| **风格克隆** | 根据调色前后的参考片段反推可编辑调色配方（支持独立验证集与 `--balanco` 白平衡估算），并在风格超出 v1 控制能力时明确提示。 | [CLONAR.md](docs/CLONAR.md) |
| **可编辑配方 (v1–v5)** | 严格结构校验、规范化 SHA-256 哈希，Python 与 JavaScript 像素级一致：**v1**（曝光/对比度/饱和度）、**v2**（白平衡 + ASC CDL）、**v3**（影调与色相曲线）、**v4**（最多 8 层 HSL/亮度二级调色）、**v5**（Bradford 色适应色温与色调）。 | [v1](docs/receita-v1.md) · [v2](docs/receita-v2.md) · [v3](docs/receita-v3.md) · [v4](docs/receita-v4.md) · [v5](docs/receita-v5.md) |
| **电影机 Log 与匹配** | 支持 **ARRI LogC3/4、Sony S-Log2/3、松下 V-Log、RED Log3G10、DaVinci Intermediate 与 DJI D-Log** 单 LUT 直出 Rec.709；支持基于色卡的线性 3×3 矩阵多机位匹配。 | [LOG.md](docs/LOG.md) · [CASAR-CAMERAS.md](docs/CASAR-CAMERAS.md) · [ESPACOS-DE-COR.md](docs/ESPACOS-DE-COR.md) |
| **10-bit 视频与帧率** | 10-bit FFmpeg 管线（`zscale` + `gbrpf32le` `lut3d`）、硬切镜头自动检测、Sony 超白保留（`--superbrancos`，Y 236–255），以及 29.97p / 59.94p → 23.976p 帧率转换（无损重定基准、抽帧或插帧）。 | [VIDEO.md](docs/VIDEO.md) · [CADENCIA.md](docs/CADENCIA.md) · [LOTE.md](docs/LOTE.md) |
| **本地工作室与 GPU 示波器** | 本地浏览器工作室可直接打开影片目录、按镜头保存独立配方，提供 WebGL2 33³ 四面体实时预览与 **波形图、RGB 分量图、矢量示波器**，并可打包为 Windows 独立可执行程序。 | [ESTUDIO.md](docs/ESTUDIO.md) · [DASHBOARD.md](docs/DASHBOARD.md) |
| **3D LUT 与剪辑软件调色包** | 导出 `.cube`（33³ / 65³）及保真度校验清单，防止重复套用 LUT；一键生成面向 **达芬奇 DaVinci Resolve**（附带时间线自动应用脚本）与 **Adobe Premiere Pro** 的分镜头调色包。 | [EDITORES.md](docs/EDITORES.md) · [LUT.md](docs/benchmarks/LUT.md) · [INTEGRACOES.md](docs/INTEGRACOES.md) |

---

## 全流程电影调色管线

![VanGogh Color Manager — 从电影机 Log 到成片交付](docs/assets/showcase/zh/workflow-zh.jpg)

### 🗺️ 交互式系统架构图（Archify）

> 点击下方按钮在浏览器中体验 **在线交互式架构图**（自由缩放、模块搜索、点击任意节点查看详情卡片、亮暗主题切换及 `.svg` / `.excalidraw` 导出）：
>
> [![体验交互式架构图](https://img.shields.io/badge/🗺️_体验交互式架构图-Archify_Live-F3D478?style=for-the-badge)](https://theobarros22.github.io/vangogh-color-manager/interactive/architecture.html)

[![VanGogh Color Manager 交互式架构图 (Archify)](docs/interactive/story.svg)](https://theobarros22.github.io/vangogh-color-manager/interactive/architecture.html)

### 📊 色彩科学实测基准动画（affectUI）

> [![体验交互式遥测图](https://img.shields.io/badge/📊_体验交互式遥测图-affectUI_Live-F3D478?style=for-the-badge)](https://theobarros22.github.io/vangogh-color-manager/interactive/telemetry.html)

[![实测色彩科学基准 — VanGogh Color Manager](docs/assets/showcase/vangogh-telemetry.gif)](https://theobarros22.github.io/vangogh-color-manager/interactive/telemetry.html)

1. **电影机 Log 导入：** 自动探测媒体编码与色彩标签（`ffprobe`），声明摄影机 Log 色彩空间，并通过色卡完成多机位色彩匹配。
2. **VanGogh 本地工作室：** 在浏览器中逐镜头交互式调色，内置 WebGL2 33³ 实时预览、Bradford 白平衡吸管、参考画面分屏对比与专业示波器。
3. **3D LUT + 校验清单：** `float32`/`float64` 精度计算、SHA-256 哈希校验、实测 LUT 误差声明（`fidelity`）、可选超白域（`0..1.1`）与防重复套用保护。
4. **剪辑软件与渲染：** 一键交付 **DaVinci Resolve**（Python 脚本自动为每个片段创建独立 “VanGogh” 本地版本并加载对应 LUT，不破坏原有调色）、**Adobe Premiere Pro** 或直接通过 10-bit FFmpeg ProRes / 批处理渲染成片。

---

## 交互式面板与本地工作室

![支持分屏对比、曝光/对比度/饱和度调节与 RGB 直方图的实验性调色面板](docs/painel.png)

### 立即在浏览器中体验（免安装）

1. 下载 [main 分支压缩包](https://github.com/theobarros22/vangogh-color-manager/archive/refs/heads/main.zip) 并解压。
2. 在本地浏览器中打开 [dashboard/index.html](dashboard/index.html)。
3. 拖动前后对比分割线，选择内置起始风格，调节滑块、曲线、二级调色与色温，实时观察直方图、波形图、RGB 分量与矢量示波器。
4. 点击 **Baixar receita** 导出规范化 JSON 配方，点击 **Abrir receita** 重新载入；旧版 `vangogh.preview/0` 文件会自动迁移。

> 如需加载本地影片目录并按镜头保存配方，请启动 **本地工作室**：
> ```sh
> python -m vangogh estudio --pasta ./film
> ```

---

## 运行测试、命令行与实验

**运行环境：** Python 3.10+（核心零第三方依赖）。视频命令与 `piloto.py` 需要将包含 `zscale`、`lut3d`、`scdet` 的 FFmpeg 加入 `PATH`。前端测试需要 Node 18+。

```sh
# 单元测试、Python/JS 一致性与端到端测试
python -m unittest -v                                              # 248+ 项测试（OpenColorIO 可选）
node --test dashboard/receita.test.js dashboard/painel.test.js     # 前端面板与 Python 像素级一致校验
node tests/interface/painel_e2e.js                                 # Chromium 面板 E2E（需 Playwright）
node tests/interface/estudio_e2e.js                                # Chromium 本地工作室 E2E（Playwright + FFmpeg）

# 启动本地工作室（在浏览器中为影片目录逐镜头调色）
python -m vangogh estudio --pasta ./film

# 配方校验、批处理与 3D LUT 导出
python -m vangogh validar examples/wheat.json
python -m vangogh aplicar examples/wheat.json 0.18 0.18 0.18 1 0 0
python -m vangogh lote-plano examples/wheat.json photos/ out/ -o plan.json && python -m vangogh lote-aplicar plan.json --confirmar
python -m vangogh exportar-lut examples/wheat.json -n 33 -o out/
python -m vangogh exportar-lut examples/wheat.json --entrada srgb --saida srgb -o out/
python -m vangogh validar-lut out/sol-de-trigo-r1-33.manifest.json --receita examples/wheat.json

# 10-bit 视频管线、电影机 Log、风格克隆、帧率与多机位匹配
python -m vangogh video-sondar movie.mov
python -m vangogh video-planos movie.mov
python -m vangogh video-aplicar movie.mov graded.mov luts/sol-de-trigo-r1-33-rec709-bt1886.manifest.json --codec prores
python -m vangogh clonar --antes shot.mov --depois graded-shot.mov -o look.json
python -m vangogh exportar-lut look.json -n 65 --politica suave --entrada arri-logc3-awg3 --saida rec709-bt1886 -o luts/
python -m vangogh exportar-lut look.json --entrada rec709-bt1886 --saida rec709-bt1886 --superbrancos -o luts/
python -m vangogh video-cadencia clips/*.MP4
python -m vangogh video-conformar C3876.MP4 C3876-24p.mp4 --modo conformar
python -m vangogh casar-cameras --referencia osmo.MP4 --carta-referencia 0.3,0.25,0.7,0.6 --camera a7iii.MP4 --carta 0.2,0.3,0.65,0.7 -o luts/
python -m vangogh editores --pasta ./film --alvo resolve           # 或 --alvo premiere
```

---

## 仓库目录结构

| 目录 | 职责说明 |
|---|---|
| `vangogh/` | 零依赖 Python 核心引擎（配方、色彩数学、LUT、视频、Log、克隆、工作室与剪辑包）。 |
| `dashboard/` | 基于 JavaScript + WebGL2 的交互式面板与本地工作室，与 Python 核心像素级一致。 |
| `empacotar/` | PyInstaller 打包配置，用于构建 Windows 独立程序 `VanGogh-Estudio.exe`。 |
| `examples/` | 开箱即用的调色配方示例（v1 至 v5、基准恒等与麦田暖阳）。 |
| `vetores/` | Python 与 Node 测试套件共享的规范化一致性测试向量。 |
| `tests/` | 按模块划分的完整测试套件（色彩空间、精度、LUT、视频、批处理、克隆、工作室、剪辑软件与 E2E）。 |
| `research/` | 可复现实验脚本、性能基准测试及实测数据记录（`findings/`）。 |
| `docs/` | 架构决策、配方规范、基准报告、验证证据与视觉展示素材（`docs/assets/`）。 |

---

## 产品愿景

我们致力于打造独立、可验证的开源色彩引擎，并与摄影后期、视频剪辑、**DaVinci Resolve** 及 **Adobe Premiere Pro** 建立可靠桥梁。核心目标是以实测证据确保：经审核通过的电影视觉风格在跨平台流转后依然分毫不差。

<div align="center">

[讨论区](https://github.com/theobarros22/vangogh-color-manager/discussions) · [提交问题](https://github.com/theobarros22/vangogh-color-manager/issues/new/choose) · [Pull Requests](https://github.com/theobarros22/vangogh-color-manager/pulls)

</div>
