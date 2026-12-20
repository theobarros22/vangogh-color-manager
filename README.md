<div align="center">

<img src="docs/assets/branding/vangogh-logo.jpg" alt="VanGogh Color Manager — Logo Oficial" width="180" />

# VanGogh Color Manager

**🇧🇷 Português** · [🇺🇸 English](README.en.md) · [🇨🇳 简体中文](README.zh-CN.md)

[![Testes de cor](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml/badge.svg)](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml) · [Apache 2.0](LICENSE) · [Como contribuir](CONTRIBUTING.md)

</div>

![VanGogh Color Manager — Cor Cinematográfica. Precisão Aberta.](docs/assets/showcase/pt/hero-pt.jpg)

---

**VanGogh Color Manager** é um motor aberto de color grading para filmes e fotografia: clonar um look de referência, criar receitas editáveis, controlar a cor com precisão matemática e exportar LUTs 3D verificadas para editores profissionais. A proposta é aprovar um visual em uma referência e aplicá-lo a uma sequência ou lote, preservando as correções individuais de cada câmera, foto ou plano.

> Imagine uma cerimônia filmada por duas câmeras e fotografada entre a luz da janela e a iluminação do salão. Cada imagem recebe sua correção técnica. O visual aprovado une o conjunto. Quando uma foto ou plano precisa de outro ajuste, a exceção fica vinculada a ela. Essa é a experiência que construímos.

---

## O que o motor faz

![VanGogh Color Manager — O Que o Motor Faz](docs/assets/showcase/pt/features-pt.jpg)

| Pilar | Recursos implementados | Documentação |
|---|---|---|
| **Clonar Looks** | Estima receitas editáveis a partir de um plano antes e depois do grading (com validação disjunta e suporte a `--balanco`) e sinaliza quando o look exige controles além da receita v1. | [CLONAR.md](docs/CLONAR.md) |
| **Receitas Editáveis (v1–v5)** | Contrato estrito, forma canônica com hash SHA-256 e paridade exata entre Python e JavaScript: **v1** (exposição, contraste, saturação), **v2** (balanço de branco + ASC CDL), **v3** (curvas de tom e matiz), **v4** (secundárias HSL/luma em até 8 camadas) e **v5** (temperatura/tint por adaptação cromática de Bradford). | [v1](docs/receita-v1.md) · [v2](docs/receita-v2.md) · [v3](docs/receita-v3.md) · [v4](docs/receita-v4.md) · [v5](docs/receita-v5.md) |
| **Log de Câmera & Casamento** | Entrada em **ARRI LogC3/4, Sony S-Log2/3, Panasonic V-Log, RED Log3G10, DaVinci Intermediate e DJI D-Log** saindo em Rec.709 numa única LUT; casamento entre câmeras via carta de cores (matriz 3×3 linear). | [LOG.md](docs/LOG.md) · [CASAR-CAMERAS.md](docs/CASAR-CAMERAS.md) · [ESPACOS-DE-COR.md](docs/ESPACOS-DE-COR.md) |
| **Vídeo 10-bit & Cadência** | Pipeline FFmpeg 10-bit (`zscale` + `lut3d` em `gbrpf32le`), detecção de planos por corte seco, preservação de superbrancos Sony (`--superbrancos`, Y 236–255) e conversão de cadência 29,97p / 59,94p → 23,976p (conformar sem recodificar, descartar ou interpolar). | [VIDEO.md](docs/VIDEO.md) · [CADENCIA.md](docs/CADENCIA.md) · [LOTE.md](docs/LOTE.md) |
| **Estúdio Local & Scopes GPU** | Painel local que abre a pasta do filme, guarda uma receita por plano, roda prévia ao vivo em GPU WebGL2 (LUT 33³ tetraédrica) com **Waveform, Parade RGB e Vectorscope**, e empacota como executável para Windows. | [ESTUDIO.md](docs/ESTUDIO.md) · [DASHBOARD.md](docs/DASHBOARD.md) |
| **LUTs 3D & Pacotes p/ Editores** | Exportação `.cube` (33³ ou 65³) com manifesto de fidelidade e proteção contra aplicação dupla; pacotes dedicados com uma LUT por plano para **DaVinci Resolve** (com script automático para a timeline) e **Adobe Premiere Pro**. | [EDITORES.md](docs/EDITORES.md) · [LUT.md](docs/benchmarks/LUT.md) · [INTEGRACOES.md](docs/INTEGRACOES.md) |

---

## Fluxo de trabalho completo

![VanGogh Color Manager — Do Log da Câmera à Entrega Final](docs/assets/showcase/pt/workflow-pt.jpg)

### 🗺️ Arquitetura Interativa (Archify)

> Clique no botão abaixo para abrir o **diagrama interativo completo** no navegador (zoom, busca de módulos, clique em cada nó para ler o *Semantic Passport*, modo claro/escuro e exportação `.svg` / `.excalidraw`):
>
> [![Explorar Arquitetura Interativa](https://img.shields.io/badge/🗺️_Explorar_Arquitetura_Interativa-Archify_Live-F3D478?style=for-the-badge)](https://theobarros22.github.io/vangogh-color-manager/interactive/architecture.html)

[![Arquitetura Interativa do VanGogh Color Manager (Archify)](docs/interactive/architecture.svg)](https://theobarros22.github.io/vangogh-color-manager/interactive/architecture.html)

1. **Câmeras & Log:** Sondagem de mídia (`ffprobe`), declaração de espaços de cor/Log de câmera e casamento de sensores via carta de cores.
2. **Estúdio VanGogh:** Grading interativo por plano no navegador local com prévia WebGL2 33³, conta-gotas de branco (Bradford), referência lado a lado e scopes em tempo real.
3. **LUT 3D + Manifesto:** Cálculo em `float32`/`float64` com validação por hash SHA-256, erro medido (`fidelity`), superbrancos opcionais e bloqueio contra aplicação dupla.
4. **Editores & Render:** Pacote pronto para **DaVinci Resolve** (com script Python que aplica cada LUT no clipe certo sem tocar na versão original), **Adobe Premiere Pro** ou render direto em 10 bits via FFmpeg / processamento em lote.

---

## Painel interativo e estúdio local

![Painel experimental com comparação lado a lado, controles de exposição, contraste, saturação e histograma RGB](docs/painel.png)

### Experimente agora no navegador (sem instalação)

1. Baixe o [ZIP da main](https://github.com/theobarros22/vangogh-color-manager/archive/refs/heads/main.zip) e extraia a pasta.
2. Abra [dashboard/index.html](dashboard/index.html) no navegador local.
3. Mova a divisão entre original e ajuste, escolha um dos quatro visuais de partida e ajuste controles, curvas, secundárias e temperatura. Observe o histograma, waveform, parade RGB e vectorscope.
4. Use **Baixar receita** para salvar os ajustes em JSON canônico e **Abrir receita** para reabrir. Arquivos `vangogh.preview/0` são migrados automaticamente. **Zerar** restaura a identidade.

> Para abrir seus próprios vídeos e gravar receitas por plano, execute o **Estúdio local**:
> ```sh
> python -m vangogh estudio --pasta ./filme
> ```

---

## Estado técnico e documentação

**[Checkpoint e retomada](docs/RETOMADA.md)** · [Plano de trabalho](docs/PLANO.md) · [Arquitetura e decisões](docs/ARQUITETURA.md) · [Estudo técnico](docs/ESTUDO.md) · [Precisão](docs/benchmarks/PRECISAO.md) · [Benchmarks de LUT](docs/benchmarks/LUT.md) · [Evidências P0](docs/evidencias/P0.md) · [Estudo Kdenlive 26.08.3](docs/kdenlive/README.md) · [Avisos de terceiros](THIRD_PARTY_NOTICES.md)

<details>
<summary><strong>Resumo detalhado do progresso técnico (P0, P1, P2 concluídas · P3 em andamento)</strong></summary>

- **Núcleo & Receitas:** A [receita de cor v1](docs/receita-v1.md) tem leitor estrito, forma canônica com hash, migração do formato antigo do painel e vetores de referência. O motor vive no pacote sem dependências `vangogh/`.
- **Precisão & Espaços:** A [linha de base de precisão](docs/benchmarks/PRECISAO.md) adotou `float32` para processar (`float64` como referência). Os [espaços de cor](docs/ESPACOS-DE-COR.md) e [logs de câmera](docs/LOG.md) foram validados contra fabricantes, FFmpeg `zscale` e OpenColorIO.
- **Receitas v2–v5:** [v2](docs/receita-v2.md) (balanço de branco + ASC CDL), [v3](docs/receita-v3.md) (curvas de tom/matiz portadas do FilmCraft), [v4](docs/receita-v4.md) (secundárias com chave por matiz, saturação e luma) e [v5](docs/receita-v5.md) (temperatura e tint por adaptação cromática de Bradford — a 2.700 K, ganhos por canal erram até 31 ΔE2000; Bradford, 5,1).
- **Painel, Estúdio & Editores:** Prévia ao vivo em GPU (WebGL2 LUT 33³), resultado exato ao soltar o controle, waveform/parade/vectorscope ([DASHBOARD.md](docs/DASHBOARD.md)), [estúdio local](docs/ESTUDIO.md) empacotável como executável Windows e [pacotes para DaVinci Resolve e Premiere Pro](docs/EDITORES.md).
- **Pesquisa Kdenlive & Engenharia Reversa:** [Estudo do Kdenlive 26.08.3](docs/kdenlive/README.md), [ensaios com LUT e rampa de 10 bits](docs/kdenlive/ENSAIOS.md), [diretrizes](docs/kdenlive/DIRETRIZES.md) e [pendências de pesquisa](docs/research/PENDENCIAS-ENGENHARIA-REVERSA.md).

</details>

---

## Rode os testes, a CLI e os experimentos

**Requisitos:** Python 3.10+ (sem pacotes adicionais obrigatórios). Comandos de vídeo e `piloto.py` requerem FFmpeg (`zscale`, `lut3d`, `scdet`) no `PATH`. Os testes do painel usam Node 18+.

```sh
# Testes unitários, paridade Python/JS e E2E
python -m unittest -v                                              # 248+ testes (OpenColorIO opcional)
node --test dashboard/receita.test.js dashboard/painel.test.js     # paridade do painel com o Python
node tests/interface/painel_e2e.js                                 # painel no Chromium (requer Playwright)
node tests/interface/estudio_e2e.js                                # estúdio local no Chromium (Playwright + FFmpeg)

# Estúdio local (abre seus vídeos no navegador)
python -m vangogh estudio --pasta ./filme

# Receitas, lote e exportação de LUTs 3D
python -m vangogh validar examples/wheat.json
python -m vangogh aplicar examples/wheat.json 0.18 0.18 0.18 1 0 0
python -m vangogh migrar vangogh-preview.json --id meu-visual --nome "Meu visual" -o meu-visual.json
python -m vangogh lote-plano examples/wheat.json fotos/ saida/ -o plano.json && python -m vangogh lote-aplicar plano.json --confirmar
python -m vangogh exportar-lut examples/wheat.json -n 33 -o saida/
python -m vangogh exportar-lut examples/wheat.json --entrada srgb --saida srgb -o saida/
python -m vangogh validar-lut saida/sol-de-trigo-r1-33.manifest.json --receita examples/wheat.json

# Pipeline de vídeo 10-bit, log de câmera, clonagem, cadência e casamento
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

## Organização do repositório

| Pasta | Papel |
|---|---|
| `vangogh/` | Núcleo do motor em Python sem dependências externas (receitas, cor, LUTs, vídeo, log, clonagem, estúdio e editores). |
| `dashboard/` | Painel interativo e estúdio local em JavaScript + WebGL2 com paridade exata frente ao Python. |
| `empacotar/` | Configuração PyInstaller para gerar o executável `VanGogh-Estudio.exe` no Windows. |
| `examples/` | Receitas de exemplo prontas (v1 a v5, identidade e Sol de Trigo). |
| `vetores/` | Vetores canônicos de conformidade compartilhados entre os testes Python e Node. |
| `tests/` | Suíte de testes por área (espaços de cor, precisão, LUTs, vídeo, lote, clonagem, estúdio, editores e E2E). |
| `research/` | Experimentos executáveis, benchmarks e resultados registrados (`findings/`). |
| `docs/` | Documentação técnica, especificações das receitas, evidências e assets visuais (`docs/assets/`). |

---

## Direção do produto

Queremos um motor independente, com caminhos de integração confiáveis para fotografia, edição de vídeo, **DaVinci Resolve** e **Adobe Premiere Pro**. O objetivo central é garantir — com evidência medida — que o visual aprovado sobreviva intacto à passagem de um ambiente para outro.

<div align="center">

[Discussões](https://github.com/theobarros22/vangogh-color-manager/discussions) · [Relatar um problema](https://github.com/theobarros22/vangogh-color-manager/issues/new/choose) · [Pull requests](https://github.com/theobarros22/vangogh-color-manager/pulls)

</div>
