# Kdenlive 26.08.3 e VanGogh | Engenharia reversa do caminho de cor

**Decisão recomendada** — começar com uma LUT 3D e um manifesto verificável em P3. Usar MLT como destino de teste independente. Só declarar compatibilidade com a interface do Kdenlive em P7, depois de abrir, salvar, reabrir e renderizar um projeto real.

[Resultados e reprodução](ENSAIOS.md) · [Diretrizes e prompt do agente](DIRETRIZES.md) · [Inventário sanitizado](inventory.json) · [Plano geral](../PLANO.md)

## O que foi examinado

Estudo de 12/12/2026 em Windows x64. Há três fontes complementares de evidência.

| Fonte | O que sustenta | Limite |
|---|---|---|
| Dois ZIPs fornecidos | A captura do site tem 18 entradas e a página de roteiro em português. A do manual tem 27 entradas, o índice 26.08 e um HTML raiz sem conteúdo útil. | Não constituem o manual completo. O roadmap descreve intenções. |
| Distribuição standalone | O SHA-256 do EXE externo, a25427b1dff2c17e3b0386e991bb1a719382bb3176d1a90e441cdaeb6e0a967d, coincide com o [registro do KDE](https://download.kde.org/stable/kdenlive/26.08/windows/kdenlive-26.08.3_standalone.exe.mirrorlist). REA identificou PE x86 e fim de imagem em 215040. O 7-Zip confirmou o arquivo nesse deslocamento e extraiu 10.874 arquivos sem iniciar o instalador. | O invólucro tem arquitetura diferente do editor. |
| [Código da revisão 73f290d](https://github.com/KDE/kdenlive/tree/73f290d57a9ec01d5b6513f644f631d9eac4923a) | A tag v26.08.3, o comentário do ZIP de fontes e a revisão consultada coincidem. Sete descritores XML de cor conferidos linha por linha com os instalados, normalizando fins de linha. | Não houve reconstrução binária do editor. A equivalência dos sete arquivos não prova equivalência de toda a compilação. |

REA leu o PE interno de 64 bits (in/kdenlive.exe, 20.310.048 bytes). Encontrou 5.278 importações em 72 DLLs, entre elas Qt 6, KDE Frameworks 6, KDDockWidgets, MLT 7, avcodec 62 e avformat 62. O pacote tem 24 módulos DLL em lib/mlt e 433 XML diretamente em in/data/kdenlive/effects, dos quais 141 começam por avfilter e 110 por frei0r. São arquivos, não uma contagem de efeitos ativos. A única execução do pacote foi de ferramentas de linha de comando. Os dados brutos de REA, binários e fontes de terceiros ficam fora do Git.

## Como o tratamento chega ao quadro

`mermaid
flowchart TD
 A[Mídia e interpretação do clipe] --> B[Produtor ou chain MLT]
 C[Descritor XML e widgets Qt] --> D[Parâmetros e pilha de efeitos]
 D --> E[Filtro MLT avfilter.lut3d]
 B --> E
 F[Arquivo LUT e interpolação] --> E
 E --> G[Quadro processado]
 G --> H[Monitor e instrumentos de análise]
 G --> I[Consumer avformat e preset de saída]
 J[Original ou proxy escolhido para render] --> B
`

Fluxo conceitual de uma LUT aplicada a um clipe. A prévia e a exportação podem preparar grafos e formatos distintos. A pilha completa também depende de trilhas, composições e do master.

### 1. Interpretação do clipe

O [controlador de propriedades](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/mltcontroller/clippropertiescontroller.cpp#L775-L792) trata espaço e faixa como ajustes separados (orce_colorspace e color_range). O [efeito colorspace](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/data/effects/avfilter/avfilter_colorspace.xml) expõe parâmetros próprios para matriz, primárias, transferência, faixa, formato, dithering e adaptação do branco. Definir como interpretar os números de origem e transformar esses números são decisões diferentes. No VanGogh, guardar a leitura dos metadados, a intervenção manual e a transformação escolhida em campos separados.

### 2. Parâmetros, sequência e máscaras

O [modelo da pilha](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/effects/effectstack/model/effectstackmodel.cpp#L1272-L1331) registra operações de mover e desfazer. O [modelo de keyframes](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/assets/keyframes/model/keyframemodel.cpp#L514-L540) atualiza valores no tempo. A existência de animação no editor não implica que toda propriedade seja animável.

| Padrão observado no pacote | Aplicação possível no VanGogh |
|---|---|
| [Lift/gamma/gain](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/data/effects/lift_gamma_gain.xml) tem nove parâmetros RGB em três rodas. [Luma](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/data/effects/lumaliftgaingamma.xml) separa três controles. | Manter nomes e unidades distintos de exposição, contraste e saturação. Só declarar equivalência após medir curvas, canais e ponto neutro. |
| [Color balance](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/data/effects/avfilter/avfilter_colorbalance.xml) agrupa nove ajustes por sombras, médios e altas luzes, com preservação de luminosidade. | Testar uma faixa por vez com rampas e cores neutras antes de oferecer correspondência automática. |
| O [modelo de correção secundária v2](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/data/effects/templates/secondary_color_correction_v2.xml) combina seleção, desfoque, transparência, operações de alfa e aplicação da máscara. | Separar seleção, suavização e mistura. Uma LUT global não consegue tratar dois pixels idênticos de maneira diferente pela posição. |

### 3. Da escolha de uma LUT ao backend

O [descritor de Apply LUT](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/data/effects/avfilter/avfilter_lut3d.xml#L3-L13) associa o seletor a v.file e o modo a v.interp. O seletor lista cube, 3dl, dat e m3d. O padrão declarado é tetraédrico. O [widget de arquivo](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/assets/view/widgets/urllistparamwidget.cpp#L214-L255) consulta pastas de LUT e a pasta recente. O [teste de reconhecimento de CUBE](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/assets/view/widgets/urllistparamwidget.cpp#L397-L413) procura o marcador de tamanho. Isso não certifica cardinalidade, domínio, valores nem compatibilidade do visual.

O [manual de Apply LUT](https://docs.kdenlive.org/en/effects_and_filters/video_effects/color_image_correction/applylut.html) identifica avfilter e indica ausência de keyframes nesse efeito. A consulta local melt -query filter=avfilter.lut3d retornou Lavfi11.14.101, formatos rgb, rgba e rgba64. O MLT aceitou nearest, trilinear, tetrahedral, pyramid e prism no ensaio. O XML oferece apenas os três primeiros. Usar a interseção das capacidades dos destinos. Não inferir que o painel mostre tudo o que o motor processa.

### 4. Monitor, instrumentos e cache

O [monitor](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/monitor/videowidget.cpp#L843-L908) contém caminhos GLSL e YUV422 e decisões de transferência por perfil. Trechos dos shaders [Direct3D](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/monitor/d3dvideowidget.cpp#L235-L255) e [OpenGL](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/monitor/openglvideowidget.cpp#L96-L115) distinguem 601 e um segundo ramo com coeficientes 709. Isso não identifica a rota usada por uma sessão específica nem certifica HDR.

[Waveform](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/scopes/colorscopes/waveformgenerator.cpp#L74-L94) e [histograma](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/scopes/colorscopes/histogramgenerator.cpp#L43-L66) usam componentes RGB, coeficientes 601/709 e amostragem variável. O [vectorscope](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/scopes/colorscopes/vectorscopegenerator.cpp) distingue YUV e YPbPr. Em uma ferramenta de diagnóstico, informar a etapa observada, a matriz, a resolução e a amostragem. Medir clipping antes da limitação e níveis de entrega depois dela.

O [gerenciador de prévia](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/timeline2/view/previewmanager.cpp#L734-L780) invalida intervalos. No VanGogh, indexar prévias pela revisão da receita, hash da LUT, perfil, resolução, origem e intervalo. Descartar respostas atrasadas de uma revisão anterior.

### 5. Exportação

O [pedido de render](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/render/renderrequest.cpp#L171-L191) troca proxies por originais se o projeto usa proxies e a opção de exportar por proxy está desligada. [useOriginals](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/doc/kdenlivedoc.cpp#L2790-L2803) trata producers e chains. [setDocGeneralParams](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/render/renderrequest.cpp#L393-L411) cria um consumer avformat e transfere os parâmetros do preset. A [lista de presets de 10 bits](https://github.com/KDE/kdenlive/blob/73f290d57a9ec01d5b6513f644f631d9eac4923a/src/renderpresets/renderpresetrepository.cpp#L282-L296) é alimentada por perfis do MLT.

O preset instalado share/mlt/presets/consumer/avformat/ten_bit/FFV1 especifica pix_fmt=yuv444p10le e não fixa mlt_image_format. O primeiro descreve a saída do codec. O segundo influencia o processamento interno. Os [ensaios](ENSAIOS.md) isolam a diferença. Ainda falta capturar o XML gerado pelo editor para um projeto salvo e repetir a medição com esse grafo.

## Outros componentes e limites

O pacote também traz scripts para SAM2, Whisper, Vosk e OpenTimelineIO e módulos de estabilização, OpenCV e OpenFX. A presença desses componentes só estabelece distribuição. Não foram baixados pesos nem medidos segmentação, transcrição ou suporte a plugins. O estudo priorizou cor, onde há ligação direta com o VanGogh. Não há evidência aqui de um modelo treinado para copiar estilos.

Esta documentação descreve comportamentos e ensaios próprios. Preservar a separação entre código de pesquisa do VanGogh e as fontes do KDE. Qualquer incorporação de código, redistribuição de DLLs ou produto empacotado exige avaliação específica de licenças e dependências.
