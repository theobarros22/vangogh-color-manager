# VanGogh Color Manager

[![Testes de cor](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml/badge.svg)](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml) · [Apache 2.0](LICENSE) · [Como contribuir](CONTRIBUTING.md)

**VanGogh Color Manager** é um projeto aberto de color grading para filmes: clonar um look de referência, criar looks, controlar a cor e exportar LUTs para editores. A proposta é aprovar um visual em uma referência e aplicá-lo a uma sequência ou lote, preservando as correções individuais de cada câmera, foto ou plano.

Imagine uma cerimônia filmada por duas câmeras e fotografada entre a luz da janela e a iluminação do salão. Cada imagem recebe sua correção técnica. O visual aprovado une o conjunto. Quando uma foto precisa de outro ajuste, a exceção fica vinculada a ela. Essa é a experiência que queremos construir.

![Painel experimental com comparação lado a lado, controles de exposição, contraste, saturação e histograma RGB](docs/painel.png)

## Comece por aqui

**[Checkpoint e prompt para o próximo agente](docs/RETOMADA.md)** · [Plano de trabalho e melhorias](docs/PLANO.md) · [Estudo técnico e validação](docs/ESTUDO.md) · [Desenho do dashboard](docs/DASHBOARD.md) · [Integrações com DaVinci Resolve, Premiere Pro, Cine Studio e Proofer Studio](docs/INTEGRACOES.md)

P0, P1 e P2 estão concluídas e P3 está em andamento: a [receita de cor v1](docs/receita-v1.md) tem leitor estrito, forma canônica com hash, migração do formato antigo do painel e vetores de referência. O motor saiu dos experimentos para o pacote `vangogh/`. Veja a [arquitetura e as decisões](docs/ARQUITETURA.md) e as [evidências de P0](docs/evidencias/P0.md). A [linha de base de precisão](docs/benchmarks/PRECISAO.md) adotou float32 para processar, explicou os níveis medidos no Kdenlive e isolou o desvio da LUT inversora no conversor do FFmpeg. Pedidos ao agente de engenharia reversa ficam em [docs/research](docs/research/PENDENCIAS-ENGENHARIA-REVERSA.md). A exportação de [LUT CUBE com manifesto](docs/benchmarks/LUT.md), inclusive para sinal sRGB ou Rec.709, foi comprovada no FFmpeg e no MLT em rgba64. Os [espaços de cor suportados](docs/ESPACOS-DE-COR.md) foram validados contra tabelas publicadas, FFmpeg zscale e OpenColorIO. O [painel](docs/DASHBOARD.md) usa a mesma cadeia do motor, abre imagem local e tem histórico com desfazer; seus pixels batem com o Python código a código. O [pipeline de vídeo](docs/VIDEO.md) lê e grava 10 bits pelo FFmpeg, separa planos por corte e aplica a LUT com manifesto, com identidade exata e erro medido por codec. O [lote](docs/LOTE.md) aplica uma receita a uma pasta de PNG sem tocar nos originais, com plano, manifesto e reversão (infraestrutura para sequências de quadros). O [clonar look](docs/CLONAR.md) estima a receita a partir de um plano antes e depois do grading e diz quando o look exige controles que a receita v1 não tem. O [log de câmera](docs/LOG.md) (ARRI, Sony, Panasonic, RED, DaVinci) entra por declaração e sai em Rec.709 numa única LUT, validado contra os fabricantes e o OpenColorIO; S-Log2 e DJI D-Log também entram. Os superbrancos das Sony (Y 236 a 255) são preservados com `--superbrancos`. A [cadência](docs/CADENCIA.md) leva 29,97p e 59,94p para 23,976p por conformar (sem recodificar), descartar ou interpolar. O [casamento entre câmeras](docs/CASAR-CAMERAS.md) leva cada câmera à cor da referência por uma carta de cores. A [receita v2](docs/receita-v2.md) acrescenta balanço de branco e ASC CDL, e o clonar look estima o balanço com `--balanco`. A [receita v3](docs/receita-v3.md) acrescenta curvas de tom e de matiz, portadas do FilmCraft ([avisos](THIRD_PARTY_NOTICES.md)), e o manifesto da LUT passou a declarar o erro medido. A [receita v4](docs/receita-v4.md) acrescenta secundárias com chave por matiz, saturação e luma, e o painel abre receitas v2 a v4 com os mesmos pixels do Python. O objetivo é um painel profissional, entregue como executável e como plugin para Premiere Pro e DaVinci Resolve; o núcleo de cor do painel já é separado da interface. O painel edita curvas e secundárias com prévia ao vivo em GPU (LUT 33³, a mesma que vai para o editor) e mostra o resultado exato ao soltar o controle ([detalhes](docs/DASHBOARD.md#editores-de-curvas-e-secundárias-com-prévia-em-gpu-14122026)). A [receita v5](docs/receita-v5.md) acrescenta temperatura e tint por adaptação cromática de Bradford (medido: a 2.700 K, ganhos por canal erram até 31 ΔE2000; Bradford, 5,1), com conta-gotas de branco no painel. O painel tem waveform, parade RGB e vectorscope ([detalhes](docs/DASHBOARD.md#scopes-waveform-parade-e-vectorscope-14122026)). O [estúdio](docs/ESTUDIO.md) abre o filme no painel, guarda uma receita por plano e roda como executável no Windows. O [pacote para editores](docs/EDITORES.md) leva uma LUT por plano ao DaVinci Resolve (com script que aplica na timeline) e ao Premiere Pro; falta medir nos editores reais.

**[Estudo do Kdenlive 26.08.3](docs/kdenlive/README.md)** · [Ensaios com LUT e rampa de 10 bits](docs/kdenlive/ENSAIOS.md) · [Diretrizes para o próximo agente](docs/kdenlive/DIRETRIZES.md)

## Experimente agora

1. Baixe o [ZIP da main](https://github.com/theobarros22/vangogh-color-manager/archive/refs/heads/main.zip) e extraia a pasta.
2. Abra [dashboard/index.html](dashboard/index.html) no navegador local. O GitHub mostra o código quando o arquivo é aberto no site.
3. Mova a divisão entre original e ajuste, escolha um dos quatro visuais e altere os três controles. Observe o histograma e a taxa de pixels fora da faixa.
4. Use **Baixar receita** para salvar os ajustes como receita v1 e **Abrir receita** para reabrir. Arquivos `vangogh.preview/0` são migrados ao abrir. Receitas que o painel não consegue representar sem perda são recusadas com o motivo. **Zerar** restaura a identidade.

A prévia é local e usa uma cena sintética. O código JavaScript calcula as cores no navegador. O ajuste automático em Python ainda é um experimento separado. A interface não importa mídia, não guarda histórico e não instala plugins.

## Rode os testes, a CLI e os experimentos

Python 3.10 ou mais recente, sem pacotes adicionais. `piloto.py` também requer FFmpeg com o filtro `lut3d` no PATH. Os testes do painel usam Node 18 ou mais recente.

```sh
python -m unittest -v          # 248 testes (vídeo requer FFmpeg com zscale, lut3d e scdet); o de paridade com OpenColorIO é pulado sem `pip install opencolorio`
node --test dashboard/receita.test.js dashboard/painel.test.js   # paridade do painel com o Python
node tests/interface/painel_e2e.js   # painel no Chromium; requer Playwright
node tests/interface/estudio_e2e.js  # estúdio local no Chromium; requer Playwright e FFmpeg
python setores.py
python piloto.py
python -B research/benchmarks/precisao.py     # linha de base de precisão; NumPy opcional

python -m vangogh estudio --pasta ./filme   # painel com os vídeos da pasta (servidor só desta máquina)
python -m vangogh validar examples/wheat.json
python -m vangogh aplicar examples/wheat.json 0.18 0.18 0.18 1 0 0
python -m vangogh migrar vangogh-preview.json --id meu-visual --nome "Meu visual" -o meu-visual.json
python -m vangogh lote-plano examples/wheat.json fotos/ saida/ -o plano.json && python -m vangogh lote-aplicar plano.json --confirmar
python -m vangogh exportar-lut examples/wheat.json -n 33 -o saida/   # .cube + .manifest.json
python -m vangogh exportar-lut examples/wheat.json --entrada srgb --saida srgb -o saida/   # LUT para editor
python -m vangogh validar-lut saida/sol-de-trigo-r1-33.manifest.json --receita examples/wheat.json
python -B research/experiments/lut_consumidores.py [--dist PASTA_KDENLIVE] [--espaco srgb]   # FFmpeg e MLT contra a fórmula
python -B research/benchmarks/lut_espacos.py      # LUT codificada contra LUT linear

python -m vangogh video-sondar filme.mov            # codec, bits, etiquetas de cor
python -m vangogh video-planos filme.mov            # planos por corte seco
python -m vangogh exportar-lut examples/wheat.json --entrada rec709-bt1886 --saida rec709-bt1886 -o luts/
python -m vangogh video-aplicar filme.mov graded.mov luts/sol-de-trigo-r1-33-rec709-bt1886.manifest.json --codec prores
python -B research/benchmarks/video.py [--ffmpeg CAMINHO]   # fps e erro por codec
python -m vangogh clonar --antes plano.mov --depois plano-graduado.mov -o look.json   # clonar look (pares)
python -m vangogh clonar --origem filme.mov --referencia outro.mov -o look.json      # protótipo, sem pares
python -B research/experiments/clonar_matriz.py      # matriz de ensaio da clonagem
python -m vangogh exportar-lut look.json -n 65 --politica suave --entrada arri-logc3-awg3 --saida rec709-bt1886 -o luts/   # log -> Rec.709
python -m vangogh exportar-lut look.json --entrada rec709-bt1886 --saida rec709-bt1886 --superbrancos -o luts/   # Sony Rec.709 sem cortar 236-255
python -m vangogh video-cadencia clipes/*.MP4                                                # sugere o modo por clipe
python -m vangogh video-conformar C3876.MP4 C3876-24p.mp4 --modo conformar                   # 59,94p -> câmera lenta 40 %
python -m vangogh casar-cameras --referencia osmo.MP4 --carta-referencia 0.3,0.25,0.7,0.6 --camera a7iii.MP4 --carta 0.2,0.3,0.65,0.7 -o luts/
```

O [piloto global](piloto.py) estima exposição, contraste e saturação a partir de uma carta de cores antes e depois do tratamento. O [ensaio de setores](setores.py) testa se um controle adicional reduz o erro e rejeita uma aproximação insuficiente. As LUTs do ensaio são temporárias. Os [vetores](vetores/) são gerados por uma fórmula independente do motor com `python vetores/gerar.py`.

## Direção do produto

Queremos um motor independente, com caminhos de integração para fotografia, edição de vídeo, DaVinci Resolve e Adobe Premiere Pro. O primeiro objetivo é medir se o resultado sobrevive à passagem de um ambiente para outro. A versão atual é experimental. Os plugins e a validação com imagens reais continuam em planejamento.

[Discussões](https://github.com/theobarros22/vangogh-color-manager/discussions) · [Relatar um problema](https://github.com/theobarros22/vangogh-color-manager/issues/new/choose) · [Pull requests](https://github.com/theobarros22/vangogh-color-manager/pulls)
