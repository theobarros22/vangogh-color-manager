# LUT CUBE nos consumidores: ensaio de 12/12/2026

[Precisão](PRECISAO.md) · [Pendências de engenharia reversa](../research/PENDENCIAS-ENGENHARIA-REVERSA.md) · [Arquitetura](../ARQUITETURA.md)

## O que foi medido

Receita Sol de trigo (`examples/wheat.json`, hash `cd2082dd…3176`) exportada por `python -m vangogh exportar-lut` como `sol-de-trigo-r1-33.cube` (33³, tetraédrica, hash `f8750c4b…eb89`). O quadro de teste é um PNG RGB de 16 bits com 128×64 pixels: duas linhas de rampa neutra e 8.064 cores aleatórias (semente 26083). Cores vizinhas aleatórias são o pior caso para subamostragem de croma, de propósito. Material real tem croma mais suave, então o erro do caminho 4:2:2 em vídeo real será menor; o ensaio mede o limite, não a média esperada.

Script: [lut_consumidores.py](../../research/experiments/lut_consumidores.py). Resultados: [Linux, FFmpeg 6.1.1](../../research/findings/lut-consumidores-ffmpeg6.1.1-linux.json) e [Windows, FFmpeg 8.1.1 + MLT 7.43.0 da distribuição Kdenlive 26.08.3](../../research/findings/lut-consumidores-ffmpeg8.1.1-mlt7.43-windows.json).

## Resultados contra a fórmula da receita

| Caminho | Erro máx. | p95 | Níveis da rampa (de 256) | Rampa monotônica |
|---|---:|---:|---:|---|
| Interpolação própria (`vangogh.lut.interpolar`) | 0,000771 | 0,000524 | 256 | sim |
| FFmpeg `lut3d` em gbrp16 | 0,000765 | 0,000521 | 256 | sim |
| **MLT `mlt_image_format=rgba64`** | **0,000765** | **0,000521** | **256** | **sim** |
| Controle FFmpeg via rgb24 | 0,004068 | 0,002072 | 255 | sim |
| Controle FFmpeg via yuv444p (8 bits, faixa limitada) | 0,01124 | 0,00736 | 175 | sim |
| Controle FFmpeg via yuv422p (8 bits, faixa limitada) | 0,66474 | 0,420771 | 175 | sim |
| MLT padrão (sem `mlt_image_format`) | 0,686438 | 0,461436 | 173 | sim |
| MLT `mlt_image_format=rgba` | 0,136562 | 0,093815 | 230 | **não** |

FFmpeg 6.1.1 e 8.1.1 deram números idênticos em todos os casos sem MLT. A interpolação própria difere do FFmpeg em no máximo 1,5e-5 (um código de 16 bits). O MLT em rgba64 difere do FFmpeg direto em no máximo 1,5e-5 com p95 0.

## O que está comprovado e o que é hipótese

- **Comprovado.** A LUT exportada, aplicada no FFmpeg ou no MLT em rgba64, reproduz a receita dentro de 0,000765, abaixo do limite do piloto (0,002). O erro restante é da grade 33³, não do consumidor.
- **Comprovado por controle.** O caminho padrão do MLT se comporta como uma passagem por Y'CbCr 4:2:2 de 8 bits antes da LUT: o controle sem MLT dá erro 0,665 e 175 níveis contra 0,686 e 173 no MLT. A diferença restante (0,02 e 2 níveis) é compatível com a truncagem já medida em RE-01, mas não foi isolada.
- **Hipótese, aberta como RE-05.** O caminho `rgba` não é explicado por 8 bits: o controle rgb24 erra 0,004 e é monotônico, o MLT rgba erra 0,137 e inverte a rampa. Algo além da profundidade acontece entre o producer, o `avfilter.lut3d` e o consumer nesse modo.

## LUT para sinal codificado

Editores aplicam LUTs sobre o sinal codificado (Rec.709 ou sRGB), não sobre luz linear. `exportar-lut --entrada srgb --saida srgb` gera uma LUT que já inclui a linearização, a receita e a codificação de volta.

**Qual domínio dá menos erro?** [lut_espacos.py](../../research/benchmarks/lut_espacos.py) compara, no sinal de saída e contra a cadeia exata, a LUT codificada com a LUT linear aplicada entre uma linearização e uma codificação exatas. 4.096 cores aleatórias e 1.024 neutros ([resultado](../../research/findings/lut-espacos-2026-12-12.json)):

| Sinal | Tamanho | LUT codificada: máx. (códigos de 10 bits) | LUT linear: máx. (códigos de 10 bits) |
|---|---:|---:|---:|
| sRGB | 17³ | 0,0025 (2,6) | 0,0115 (11,8) |
| sRGB | 33³ | 0,0011 (1,1) | 0,0080 (8,2) |
| sRGB | 65³ | 0,0003 (0,3) | 0,0046 (4,7) |
| Rec.709 BT.1886 | 33³ | 0,0024 (2,4) | 0,0079 (8,1) |
| Rec.709 BT.1886 | 65³ | 0,0011 (1,1) | 0,0057 (5,9) |

A grade no sinal codificado espaça melhor as sombras. Com o mesmo tamanho, erra de 3 a 15 vezes menos. Por isso a LUT codificada é a recomendada para editores (D15).

**Nos consumidores**, a LUT sRGB 33³ (hash `fb2fde65…9d36`) dá ([Linux](../../research/findings/lut-consumidores-srgb-ffmpeg6.1.1-linux.json), [Windows](../../research/findings/lut-consumidores-srgb-ffmpeg8.1.1-mlt7.43-windows.json)):

| Caminho | Erro máx. | p95 | Níveis da rampa |
|---|---:|---:|---:|
| Interpolação própria | 0,001062 | 0,000415 | 256 |
| FFmpeg 6.1.1 e 8.1.1 | 0,001051 | 0,000406 | 256 |
| MLT rgba64 | 0,001051 | 0,000406 | 256 |
| MLT padrão | 0,745611 | 0,474193 | 184 |
| MLT rgba | 0,128696 | 0,093802 | 238 |

O padrão se repete: rgba64 igual ao FFmpeg, padrão e rgba inaceitáveis. No caso sRGB a rampa do rgba continua monotônica, então a perda de monotonicidade de RE-05 depende da LUT. O MLT é determinístico: duas execuções em commits diferentes deram os mesmos hashes de saída.

## Consequências para o produto

1. O manifesto (`vangogh.lut-manifest/1`) passa a exigir croma 4:4:4 antes da LUT e, no MLT, `mlt_image_format=rgba64`.
2. Uma integração com Kdenlive (P7) que não fixe rgba64 não pode ser declarada compatível. Isso vale para render e monitor, que ainda não foram medidos separadamente.
3. A validação de consumidor continua exigindo caso não simétrico (D11). Este ensaio usa a receita Sol de trigo, que já não é simétrica, e o caso da inversão segue em [PRECISAO.md](PRECISAO.md).
