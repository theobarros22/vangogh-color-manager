# Precisão interna: linha de base de 12/12/2026

[Arquitetura](../ARQUITETURA.md) · [Pendências de pesquisa](../research/PENDENCIAS-ENGENHARIA-REVERSA.md) · [Dados brutos](../../research/findings/precisao-2026-12-12-linux.json)

Comando: `python -B research/benchmarks/precisao.py`. Ubuntu 24.04, Python 3.13.18, NumPy 2.5.3, Xeon 2,1 GHz com 4 vCPU. Foi executado uma vez nesta máquina. Ainda falta repetir em outro hardware.

## A. Fidelidade por formato intermediário

Cada etapa da receita (contraste, exposição, saturação e mistura) foi guardada no formato indicado. Depois o resultado foi codificado em sRGB e quantizado em faixa total. A referência é float64. As amostras são 4.096 cores aleatórias (semente 20261212) mais uma rampa neutra de 4.096 passos. Cada célula traz o **pico de erro em códigos** nas cores e os **níveis distintos da rampa / níveis da referência**.

**Sol de trigo** (−0,45 EV, contraste 1,12, saturação 0,97)

| Intermediário | Erro linear máx. | Entrega 8 bits | 10 bits | 12 bits | 16 bits |
|---|---:|---:|---:|---:|---:|
| float64 | 0 | 0 · 244/244 | 0 · 949/949 | 0 · 2993/2993 | 0 · 4096/4096 |
| **float32** | 1,1e-7 | 0 · 244/244 | 1 · 949/949 | 0 · 2993/2993 | 1 · 4096/4096 |
| float16 | 9,3e-4 | 1 · 244/244 | 1 · 949/949 | 2 · 2501/2993 | 33 · 2694/4096 |
| int16 | 1,7e-1 | 21 · 223/244 | 85 · 864/949 | 337 · 2648/2993 | 5399 · 3409/4096 |
| int12 | 1,7e-1 | 21 · 223/244 | 85 · 819/949 | 337 · 2253/2993 | 5394 · 2672/4096 |
| int10 | 1,7e-1 | 21 · 205/244 | 85 · 558/949 | 337 · 664/2993 | 5393 · 664/4096 |
| int8 | 1,7e-1 | 21 · 139/244 | 85 · 169/949 | 338 · 169/2993 | 5420 · 169/4096 |

**Identidade**

| Intermediário | Erro linear máx. | 8 bits | 10 bits | 12 bits | 16 bits |
|---|---:|---:|---:|---:|---:|
| float32 | 3,0e-8 | 0 · 256/256 | 0 · 950/950 | 0 · 2920/2920 | 1 · 4096/4096 |
| float16 | 2,4e-4 | 1 · 256/256 | 1 · 950/950 | 1 · 2834/2920 | 10 · 3073/4096 |
| int16 | 7,6e-6 | 1 · 256/256 | 1 · 950/950 | 1 · 2920/2920 | 6 · 4096/4096 |
| int10 | 4,9e-4 | 2 · 238/256 | 6 · 730/950 | 25 · 1024/2920 | 396 · 1024/4096 |
| int8 | 2,0e-3 | 6 · 183/256 | 23 · 256/950 | 92 · 256/2920 | 1478 · 256/4096 |

Leituras:

1. **float32 preserva todos os níveis da rampa** em todas as entregas. O pior caso nas cores é 1 código, em 1 de 4.096 cores (10 bits) e em 13 de 4.096 (16 bits).
2. **float16 não serve como intermediário** para entrega de 12 e 16 bits, porque perde de 16% a 34% dos níveis da rampa.
3. **Buffers inteiros falham por falta de margem, não por profundidade.** Na ordem contraste → exposição, o contraste 1,12 leva entradas acima de ~0,835 a valores maiores que 1 antes da exposição. Um buffer inteiro recorta esses valores e o erro fica em 0,17 com qualquer profundidade, de 8 a 16 bits. O teste `test_buffer_inteiro_perde_altas_luzes_intermediarias` cobre isso.
4. **Guardar luz linear em inteiros perde as sombras.** Mesmo na identidade, int10 linear entrega só 730 dos 950 níveis em 10 bits sRGB.

## B. Desempenho, NumPy, receita Sol de trigo

Mediana de 7 execuções.

| Quadro | float64 | float32 | Ganho | Memória float64 → float32 | Erro máx. float32 |
|---|---:|---:|---:|---:|---:|
| 1080p | 0,166 s | 0,058 s | 2,9× | 49,8 → 24,9 MB | 2,9e-7 |
| 4K | 0,747 s | 0,330 s | 2,3× | 199 → 99,5 MB | 2,8e-7 |

São números de NumPy em CPU, sem paralelismo explícito. Servem para comparar os formatos entre si. Não estimam o desempenho de um motor nativo ou de GPU.

## Decisão

**D10.** O processamento usa **float32** e a validação compara com a **referência float64**. Os dois mantêm margem acima de 1 e abaixo de 0. float16 e buffers inteiros ficam fora como formato intermediário. Inteiros só entram como formato de entrada ou de entrega, com faixa e profundidade declaradas. A decisão será revista se um destino de 16 bits exigir pico 0 em cores, o que hoje falha em 13 de 4.096 cores por 1 código.

## Modelo de transporte confirmado pelos ensaios do Kdenlive

[vangogh/precisao.py](../../vangogh/precisao.py) reproduz as medições do MLT em [levels.json](../kdenlive/levels.json) com os mesmos números ([teste](../../tests/interoperability/test_modelo_kdenlive.py)):

| Caminho MLT medido | Modelo | Níveis · pico · erro médio |
|---|---|---|
| padrão, yuv422 | luma limitada truncada de 10 para 8 bits e expandida por deslocamento | 220 · 3 · 1,4983 |
| rgba | RGB de 8 bits em faixa total, arredondamento ao mais próximo | 256 · 2 · 0,8347 |
| rgba64 | RGB de 16 bits | 877 · 0 · 0 |
| rgba64 com LUT inversora | branco do conversor em 0,9961547, desvio previsto `876·(1/a − 1)` = 3,38 | 877 · 3 · 3,0 |

O desvio de 3 códigos vem da conversão de Y'CbCr limitado para RGB no swscale, não da LUT. O [experimento](../../research/experiments/inversao_escala.py) reproduz o desvio sem MLT, com FFmpeg 6.1.1 no Linux e 8.1.1 no Windows. Com `zscale` em gbrp16 ou gbrpf32, o desvio cai a zero. A origem exata no código fica como pedido [RE-02](../research/PENDENCIAS-ENGENHARIA-REVERSA.md#re-02--branco-de-vídeo-lido-como-099615-pelo-conversor-do-ffmpeg).
