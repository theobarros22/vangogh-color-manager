# Evidências de laboratório | LUT, interpolação e precisão

[Estudo](README.md) · [Próxima entrega](DIRETRIZES.md) · [Dados RGB](results.json) · [Dados de 10 bits](levels.json)

Windows x64, Python 3.14, Kdenlive standalone 26.08.3, melt 7.43.0, FFmpeg 8.1.1 incluído no pacote. Os resultados são de processamento por linha de comando. A interface do Kdenlive não foi acionada. Cada bateria foi executada duas vezes e produziu o mesmo conteúdo JSON nas duas execuções.

## Reprodução

Use uma pasta temporária de trabalho num disco de dados com espaço livre. Obtenha a distribuição confiável indicada no [estudo](README.md), confira o SHA-256 e extraia-a. Aponte o argumento para a pasta que contém bin, lib e share. Execute na pasta deste documento, sem a opção de otimização do Python. Os scripts usam apenas a biblioteca padrão e as ferramentas dessa distribuição. Criam mídia sintética em subpasta temporária e escrevem o JSON em stdout.

`powershell
$dist = 'D:\laboratorio\kdenlive-26.08.3_standalone'
python -B probe.py $dist > rgb-local.json
python -B depth.py $dist > niveis-local.json
`

Compare os campos numéricos com [results.json](results.json) e [levels.json](levels.json). Para outra versão, registre hashes novos. Não sobrescreva os resultados desta referência. Os scripts são instrumentos de pesquisa e retornam medições, sem aprovar uma versão do produto.

## A. A mesma LUT em dois consumidores

[probe.py](probe.py) cria uma imagem PNG RGB8 de 256 × 144 (36.864 pixels). As 16 primeiras linhas são uma rampa cinza. O restante combina rampas e variações abruptas em azul para expor perda de resolução cromática. Perfil MLT 709, 25 fps, um quadro, PNG RGB24 de saída. O FFmpeg direto e o avfilter do MLT compartilham a família de filtros. Por isso a fórmula independente também serve como referência.

Oito casos, cada qual com FFmpeg direto e três caminhos MLT. São 32 saídas por execução. O modelo de teste 2³ transforma R em R×G nos vértices e conserva G e B. A LUT 33³ usa a referência de [piloto.py](../../piloto.py), exposição −0,45 EV, pivô 0,18, contraste 1,12 e saturação 0,78. Os valores RGB são números normalizados, sem linearização de uma câmera. A interpretação colorimétrica de uma imagem real exige uma etapa adicional.

**Diferença contra FFmpeg direto para a mesma operação**. MAE é a média da diferença absoluta sobre todos os componentes. Pico é o maior erro absoluto em um canal, na escala 0–255. Pixels diferentes contam ao menos um canal desigual.

| Operação | MAE MLT padrão | Pico | Pixels diferentes | Pico MLT RGBA |
|---|---:|---:|---:|---:|
| Sem filtro | 3,93043 | 114 | 33.344 | 0 |
| Identidade 2³ | 4,63499 | 124 | 33.213 | 0 |
| Nearest 2³ | 5,76750 | 255 | 23.411 | 0 |
| Trilinear 2³ | 4,73173 | 123 | 36.182 | 0 |
| Tetraédrica 2³ | 4,66455 | 123 | 33.176 | 0 |
| Pyramid 2³ | 5,09034 | 123 | 36.248 | 0 |
| Prism 2³ | 4,73173 | 123 | 36.182 | 0 |
| VanGogh 33³ tetraédrica | 3,40619 | 94 | 33.613 | 0 |

- O formato YUV422 solicitado explicitamente repetiu as métricas do padrão. Isso é compatível com perdas na conversão e na resolução cromática. As métricas não localizam sozinhas a etapa exata nem provam que o padrão sempre será YUV422.
- Para isolar a identidade dentro do próprio MLT, compare com o caminho sem efeito. No padrão, a identidade alterou 13.744 pixels com pico 26. Em RGBA, alterou 314 com pico 1. Comparar somente com a imagem de entrada mistura efeitos de transporte com efeitos da LUT.
- A diferença direta entre trilinear e tetraédrica teve pico de 64 e afetou 36.321 pixels. É um caso deliberadamente extremo de grade mínima, não uma previsão de erro para 33³.
- Contra a fórmula arredondada para 8 bits, VanGogh 33³ teve MAE 0,48265 e pico 1 em FFmpeg e MLT RGBA. No padrão, MAE 3,51939 e pico 95. Na rampa cinza, o pico do padrão foi só 2. Avaliar apenas cinzas esconderia boa parte do problema.
- A igualdade com FFmpeg não equivale a erro zero contra o resultado matemático. O limite de 0,002 do piloto em ponto flutuante não deve ser transposto automaticamente para códigos de 8 bits.

## B. O arquivo de 10 bits preserva a rampa?

[depth.py](depth.py) cria um quadro neutro de 1024 × 64 com Cb e Cr em 512. Mede na primeira linha os 877 códigos Y entre 64 e 940, inclusive. A referência é FFV1 4:4:4 de 10 bits em faixa de vídeo e matriz BT.709. A sonda passa explicitamente os parâmetros de vídeo do preset FFV1 para evitar dependência da resolução de caminhos de presets. O áudio é desativado.

O FFprobe confirmou FFV1 e yuv444p10le em todas as 15 saídas MLT. Cada célula informa **níveis distintos de Y / pico de erro em códigos de 10 bits**. Na inversão a referência numérica é 1004 − Y, para testar os extremos da faixa legal. É uma convenção de ensaio, não uma declaração de que o filtro implemente essa função em Y.

| Formato interno solicitado | Sem filtro | LUT identidade | LUT inversora |
|---|---:|---:|---:|
| Omitido | 220 / 3 | 220 / 3 | 190 / 4 |
| yuv422 | 220 / 3 | 220 / 3 | 190 / 4 |
| rgba | 256 / 2 | 256 / 2 | 232 / 5 |
| rgba64 | 877 / 0 | 877 / 0 | 877 / 3 |
| yuv444p10 | 877 / 0 | 858 / 1 | 731 / 3 |

O hash de todo o quadro decodificado em RGBA64 sem efeito e com identidade coincidiu com a referência. A inversão preservou 877 níveis com erro absoluto médio de 3 e pico de 3. Portanto, a contagem de níveis é necessária e insuficiente. Registrar também o desvio e os metadados. A faixa estava explícita na referência, mas não foi reportada em todas as saídas pelo FFprobe.

**Atualização de 12/12/2026.** A reprodução no Windows deu os mesmos números. O desvio de 3 códigos da inversão também aparece sem o MLT, com FFmpeg 6.1.1 e 8.1.1. O conversor `scale` lê o branco de vídeo como 0,9961547, e com `zscale` o desvio cai a zero. Veja [PRECISAO.md](../benchmarks/PRECISAO.md) e o pedido RE-02. Os resultados acima não foram alterados.

## Advertências e limites

- O MLT avisou que não conseguiu carregar libmltsox. Esses ensaios não processaram áudio. A causa do aviso segue em aberto.
- O filtro emitiu avisos sobre mudança de propriedades entre contexto BT.709 e quadro GBR em caminhos RGB. Os números medidos continuam reproduzíveis. Não é possível atribuir o desvio da inversão a esse aviso sem um ensaio isolado de matriz, faixa e conversão.
- Não foram medidos velocidade, memória de GPU, HDR, câmera Log, transparência, multicâmera, qualidade perceptual, ingestão RAW ou estabilidade temporal. Uma carta adversarial não representa estatisticamente um filme.
- Próximo controle independente: usar carta de cores em 10 bits com patches planos, bordas e legendas, comparar o XML efetivamente gerado pela interface com o ensaio e guardar hashes dos quadros antes e depois de reabrir.
