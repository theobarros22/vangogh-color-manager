<div align="center">

<img src="docs/assets/branding/vangogh-logo.jpg" alt="VanGogh Color Manager â€” Logo Oficial" width="180" />

# VanGogh Color Manager

**ðŸ‡§ðŸ‡· PortuguÃªs** Â· [ðŸ‡ºðŸ‡¸ English](README.en.md) Â· [ðŸ‡¨ðŸ‡³ ç®€ä½“ä¸­æ–‡](README.zh-CN.md)

[![Testes de cor](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml/badge.svg)](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml) Â· [Apache 2.0](LICENSE) Â· [Como contribuir](CONTRIBUTING.md)

</div>

![VanGogh Color Manager â€” Cor CinematogrÃ¡fica. PrecisÃ£o Aberta.](docs/assets/showcase/pt/hero-pt.jpg)

### ðŸŽ¬ ApresentaÃ§Ã£o Animada do Projeto

![ApresentaÃ§Ã£o Animada â€” VanGogh Color Manager](docs/assets/showcase/vangogh-presentation.gif)

---

**VanGogh Color Manager** Ã© um motor aberto de color grading para filmes e fotografia: clonar um look de referÃªncia, criar receitas editÃ¡veis, controlar a cor com precisÃ£o matemÃ¡tica e exportar LUTs 3D verificadas para editores profissionais. A proposta Ã© aprovar um visual em uma referÃªncia e aplicÃ¡-lo a uma sequÃªncia ou lote, preservando as correÃ§Ãµes individuais de cada cÃ¢mera, foto ou plano.

> Imagine uma cerimÃ´nia filmada por duas cÃ¢meras e fotografada entre a luz da janela e a iluminaÃ§Ã£o do salÃ£o. Cada imagem recebe sua correÃ§Ã£o tÃ©cnica. O visual aprovado une o conjunto. Quando uma foto ou plano precisa de outro ajuste, a exceÃ§Ã£o fica vinculada a ela. Essa Ã© a experiÃªncia que construÃ­mos.

---

## O que o motor faz

![VanGogh Color Manager â€” O Que o Motor Faz](docs/assets/showcase/pt/features-pt.jpg)

| Pilar | Recursos implementados | DocumentaÃ§Ã£o |
|---|---|---|
| **Clonar Looks** | Estima receitas editÃ¡veis a partir de um plano antes e depois do grading (com validaÃ§Ã£o disjunta e suporte a `--balanco`) e sinaliza quando o look exige controles alÃ©m da receita v1. | [CLONAR.md](docs/CLONAR.md) |
| **Receitas EditÃ¡veis (v1â€“v5)** | Contrato estrito, forma canÃ´nica com hash SHA-256 e paridade exata entre Python e JavaScript: **v1** (exposiÃ§Ã£o, contraste, saturaÃ§Ã£o), **v2** (balanÃ§o de branco + ASC CDL), **v3** (curvas de tom e matiz), **v4** (secundÃ¡rias HSL/luma em atÃ© 8 camadas) e **v5** (temperatura/tint por adaptaÃ§Ã£o cromÃ¡tica de Bradford). | [v1](docs/receita-v1.md) Â· [v2](docs/receita-v2.md) Â· [v3](docs/receita-v3.md) Â· [v4](docs/receita-v4.md) Â· [v5](docs/receita-v5.md) |
| **Log de CÃ¢mera & Casamento** | Entrada em **ARRI LogC3/4, Sony S-Log2/3, Panasonic V-Log, RED Log3G10, DaVinci Intermediate e DJI D-Log** saindo em Rec.709 numa Ãºnica LUT; casamento entre cÃ¢meras via carta de cores (matriz 3Ã—3 linear). | [LOG.md](docs/LOG.md) Â· [CASAR-CAMERAS.md](docs/CASAR-CAMERAS.md) Â· [ESPACOS-DE-COR.md](docs/ESPACOS-DE-COR.md) |
| **VÃ­deo 10-bit & CadÃªncia** | Pipeline FFmpeg 10-bit (`zscale` + `lut3d` em `gbrpf32le`), detecÃ§Ã£o de planos por corte seco, preservaÃ§Ã£o de superbrancos Sony (`--superbrancos`, Y 236â€“255) e conversÃ£o de cadÃªncia 29,97p / 59,94p â†’ 23,976p (conformar sem recodificar, descartar ou interpolar). | [VIDEO.md](docs/VIDEO.md) Â· [CADENCIA.md](docs/CADENCIA.md) Â· [LOTE.md](docs/LOTE.md) |
| **EstÃºdio Local & Scopes GPU** | Painel local que abre a pasta do filme, guarda uma receita por plano, roda prÃ©via ao vivo em GPU WebGL2 (LUT 33Â³ tetraÃ©drica) com **Waveform, Parade RGB e Vectorscope**, e empacota como executÃ¡vel para Windows. | [ESTUDIO.md](docs/ESTUDIO.md) Â· [DASHBOARD.md](docs/DASHBOARD.md) |
| **LUTs 3D & Pacotes p/ Editores** | ExportaÃ§Ã£o `.cube` (33Â³ ou 65Â³) com manifesto de fidelidade e proteÃ§Ã£o contra aplicaÃ§Ã£o dupla; pacotes dedicados com uma LUT por plano para **DaVinci Resolve** (com script automÃ¡tico para a timeline) e **Adobe Premiere Pro**. | [EDITORES.md](docs/EDITORES.md) Â· [LUT.md](docs/benchmarks/LUT.md) Â· [INTEGRACOES.md](docs/INTEGRACOES.md) |

---

## Fluxo de trabalho completo

![VanGogh Color Manager â€” Do Log da CÃ¢mera Ã  Entrega Final](docs/assets/showcase/pt/workflow-pt.jpg)

### ðŸ—ºï¸ Arquitetura Interativa (Archify)

> Clique no botÃ£o abaixo para abrir o **diagrama interativo completo** no navegador (zoom, busca de mÃ³dulos, clique em cada nÃ³ para ler o *Semantic Passport*, modo claro/escuro e exportaÃ§Ã£o `.svg` / `.excalidraw`):
>
> [![Explorar Arquitetura Interativa](https://img.shields.io/badge/ðŸ—ºï¸_Explorar_Arquitetura_Interativa-Archify_Live-F3D478?style=for-the-badge)](https://theobarros22.github.io/vangogh-color-manager/interactive/architecture.html)

[![Arquitetura Interativa do VanGogh Color Manager (Archify)](docs/interactive/story.svg)](https://theobarros22.github.io/vangogh-color-manager/interactive/architecture.html)

### 📊 Benchmarks & Precisão Animados (affectUI)

> [![Abrir Telemetria Interativa](https://img.shields.io/badge/📊_Abrir_Telemetria_Interativa-affectUI_Live-F3D478?style=for-the-badge)](https://theobarros22.github.io/vangogh-color-manager/interactive/telemetry.html)

[![Benchmarks Medidos — VanGogh Color Manager](docs/assets/showcase/vangogh-telemetry.gif)](https://theobarros22.github.io/vangogh-color-manager/interactive/telemetry.html)

1. **CÃ¢meras & Log:** Sondagem de mÃ­dia (`ffprobe`), declaraÃ§Ã£o de espaÃ§os de cor/Log de cÃ¢mera e casamento de sensores via carta de cores.
2. **EstÃºdio VanGogh:** Grading interativo por plano no navegador local com prÃ©via WebGL2 33Â³, conta-gotas de branco (Bradford), referÃªncia lado a lado e scopes em tempo real.
3. **LUT 3D + Manifesto:** CÃ¡lculo em `float32`/`float64` com validaÃ§Ã£o por hash SHA-256, erro medido (`fidelity`), superbrancos opcionais e bloqueio contra aplicaÃ§Ã£o dupla.
4. **Editores & Render:** Pacote pronto para **DaVinci Resolve** (com script Python que aplica cada LUT no clipe certo sem tocar na versÃ£o original), **Adobe Premiere Pro** ou render direto em 10 bits via FFmpeg / processamento em lote.

---

## Painel interativo e estÃºdio local

![Painel experimental com comparaÃ§Ã£o lado a lado, controles de exposiÃ§Ã£o, contraste, saturaÃ§Ã£o e histograma RGB](docs/painel.png)

### Experimente agora no navegador (sem instalaÃ§Ã£o)

1. Baixe o [ZIP da main](https://github.com/theobarros22/vangogh-color-manager/archive/refs/heads/main.zip) e extraia a pasta.
2. Abra [dashboard/index.html](dashboard/index.html) no navegador local.
3. Mova a divisÃ£o entre original e ajuste, escolha um dos quatro visuais de partida e ajuste controles, curvas, secundÃ¡rias e temperatura. Observe o histograma, waveform, parade RGB e vectorscope.
4. Use **Baixar receita** para salvar os ajustes em JSON canÃ´nico e **Abrir receita** para reabrir. Arquivos `vangogh.preview/0` sÃ£o migrados automaticamente. **Zerar** restaura a identidade.

> Para abrir seus prÃ³prios vÃ­deos e gravar receitas por plano, execute o **EstÃºdio local**:
> ```sh
> python -m vangogh estudio --pasta ./filme
> ```

---

## Estado tÃ©cnico e documentaÃ§Ã£o

**[Checkpoint e retomada](docs/RETOMADA.md)** Â· [Plano de trabalho](docs/PLANO.md) Â· [Arquitetura e decisÃµes](docs/ARQUITETURA.md) Â· [Estudo tÃ©cnico](docs/ESTUDO.md) Â· [PrecisÃ£o](docs/benchmarks/PRECISAO.md) Â· [Benchmarks de LUT](docs/benchmarks/LUT.md) Â· [EvidÃªncias P0](docs/evidencias/P0.md) Â· [Estudo Kdenlive 26.08.3](docs/kdenlive/README.md) Â· [Avisos de terceiros](THIRD_PARTY_NOTICES.md)

<details>
<summary><strong>Resumo detalhado do progresso tÃ©cnico (P0, P1, P2 concluÃ­das Â· P3 em andamento)</strong></summary>

- **NÃºcleo & Receitas:** A [receita de cor v1](docs/receita-v1.md) tem leitor estrito, forma canÃ´nica com hash, migraÃ§Ã£o do formato antigo do painel e vetores de referÃªncia. O motor vive no pacote sem dependÃªncias `vangogh/`.
- **PrecisÃ£o & EspaÃ§os:** A [linha de base de precisÃ£o](docs/benchmarks/PRECISAO.md) adotou `float32` para processar (`float64` como referÃªncia). Os [espaÃ§os de cor](docs/ESPACOS-DE-COR.md) e [logs de cÃ¢mera](docs/LOG.md) foram validados contra fabricantes, FFmpeg `zscale` e OpenColorIO.
- **Receitas v2â€“v5:** [v2](docs/receita-v2.md) (balanÃ§o de branco + ASC CDL), [v3](docs/receita-v3.md) (curvas de tom/matiz portadas do FilmCraft), [v4](docs/receita-v4.md) (secundÃ¡rias com chave por matiz, saturaÃ§Ã£o e luma) e [v5](docs/receita-v5.md) (temperatura e tint por adaptaÃ§Ã£o cromÃ¡tica de Bradford â€” a 2.700 K, ganhos por canal erram atÃ© 31 Î”E2000; Bradford, 5,1).
- **Painel, EstÃºdio & Editores:** PrÃ©via ao vivo em GPU (WebGL2 LUT 33Â³), resultado exato ao soltar o controle, waveform/parade/vectorscope ([DASHBOARD.md](docs/DASHBOARD.md)), [estÃºdio local](docs/ESTUDIO.md) empacotÃ¡vel como executÃ¡vel Windows e [pacotes para DaVinci Resolve e Premiere Pro](docs/EDITORES.md).
- **Pesquisa Kdenlive & Engenharia Reversa:** [Estudo do Kdenlive 26.08.3](docs/kdenlive/README.md), [ensaios com LUT e rampa de 10 bits](docs/kdenlive/ENSAIOS.md), [diretrizes](docs/kdenlive/DIRETRIZES.md) e [pendÃªncias de pesquisa](docs/research/PENDENCIAS-ENGENHARIA-REVERSA.md).

</details>

---

## Rode os testes, a CLI e os experimentos

**Requisitos:** Python 3.10+ (sem pacotes adicionais obrigatÃ³rios). Comandos de vÃ­deo e `piloto.py` requerem FFmpeg (`zscale`, `lut3d`, `scdet`) no `PATH`. Os testes do painel usam Node 18+.

```sh
# Testes unitÃ¡rios, paridade Python/JS e E2E
python -m unittest -v                                              # 248+ testes (OpenColorIO opcional)
node --test dashboard/receita.test.js dashboard/painel.test.js     # paridade do painel com o Python
node tests/interface/painel_e2e.js                                 # painel no Chromium (requer Playwright)
node tests/interface/estudio_e2e.js                                # estÃºdio local no Chromium (Playwright + FFmpeg)

# EstÃºdio local (abre seus vÃ­deos no navegador)
python -m vangogh estudio --pasta ./filme

# Receitas, lote e exportaÃ§Ã£o de LUTs 3D
python -m vangogh validar examples/wheat.json
python -m vangogh aplicar examples/wheat.json 0.18 0.18 0.18 1 0 0
python -m vangogh migrar vangogh-preview.json --id meu-visual --nome "Meu visual" -o meu-visual.json
python -m vangogh lote-plano examples/wheat.json fotos/ saida/ -o plano.json && python -m vangogh lote-aplicar plano.json --confirmar
python -m vangogh exportar-lut examples/wheat.json -n 33 -o saida/
python -m vangogh exportar-lut examples/wheat.json --entrada srgb --saida srgb -o saida/
python -m vangogh validar-lut saida/sol-de-trigo-r1-33.manifest.json --receita examples/wheat.json

# Pipeline de vÃ­deo 10-bit, log de cÃ¢mera, clonagem, cadÃªncia e casamento
python -m vangogh video-sondar filme.mov
python -m vangogh video-planos filme.mov
python -m vangogh exportar-lut examples/wheat.json --entrada rec709-bt1886 --saida rec709-bt1886 -o luts/
python -m vangogh video-aplicar filme.mov graded.mov luts/sol-de-trigo-r1-33-rec709-bt1886.manifest.json --codec prores
python -m vangogh clonar --antes plano.mov --depois plano-graduado.mov -o look.json
python -m vangogh clonar --origem filme.mov --referencia outro.mov -o look.json
python -m vangogh exportar-lut look.json -n 65 --politica suave --entrada arri-logc3-awg3 --saida rec709-bt1886 -o luts/
python -m vangogh exportar-lut look.json --entrada rec709-bt1886 --saida rec709-bt1886 --superbrancos -o luts/
python -m vangogh video-cadencia clipes/*.MP4
python -m vangogh video-conformar C3876.MP4 C3876-24p.mp4 --modo conformar
python -m vangogh casar-cameras --referencia osmo.MP4 --carta-referencia 0.3,0.25,0.7,0.6 --camera a7iii.MP4 --carta 0.2,0.3,0.65,0.7 -o luts/
python -m vangogh editores --pasta ./filme --alvo resolve          # ou --alvo premiere

# Benchmarks e experimentos
python setores.py
python piloto.py
python -B research/benchmarks/precisao.py
python -B research/benchmarks/lut_espacos.py
python -B research/benchmarks/video.py
python -B research/experiments/lut_consumidores.py
python -B research/experiments/clonar_matriz.py
```

---

## OrganizaÃ§Ã£o do repositÃ³rio

| Pasta | Papel |
|---|---|
| `vangogh/` | NÃºcleo do motor em Python sem dependÃªncias externas (receitas, cor, LUTs, vÃ­deo, log, clonagem, estÃºdio e editores). |
| `dashboard/` | Painel interativo e estÃºdio local em JavaScript + WebGL2 com paridade exata frente ao Python. |
| `empacotar/` | ConfiguraÃ§Ã£o PyInstaller para gerar o executÃ¡vel `VanGogh-Estudio.exe` no Windows. |
| `examples/` | Receitas de exemplo prontas (v1 a v5, identidade e Sol de Trigo). |
| `vetores/` | Vetores canÃ´nicos de conformidade compartilhados entre os testes Python e Node. |
| `tests/` | SuÃ­te de testes por Ã¡rea (espaÃ§os de cor, precisÃ£o, LUTs, vÃ­deo, lote, clonagem, estÃºdio, editores e E2E). |
| `research/` | Experimentos executÃ¡veis, benchmarks e resultados registrados (`findings/`). |
| `docs/` | DocumentaÃ§Ã£o tÃ©cnica, especificaÃ§Ãµes das receitas, evidÃªncias e assets visuais (`docs/assets/`). |

---

## DireÃ§Ã£o do produto

Queremos um motor independente, com caminhos de integraÃ§Ã£o confiÃ¡veis para fotografia, ediÃ§Ã£o de vÃ­deo, **DaVinci Resolve** e **Adobe Premiere Pro**. O objetivo central Ã© garantir â€” com evidÃªncia medida â€” que o visual aprovado sobreviva intacto Ã  passagem de um ambiente para outro.

<div align="center">

[DiscussÃµes](https://github.com/theobarros22/vangogh-color-manager/discussions) Â· [Relatar um problema](https://github.com/theobarros22/vangogh-color-manager/issues/new/choose) Â· [Pull requests](https://github.com/theobarros22/vangogh-color-manager/pulls)

</div>
