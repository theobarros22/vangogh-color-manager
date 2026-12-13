# Pipeline de vídeo (F1)

[Plano](PLANO.md) · [Arquitetura](ARQUITETURA.md) · [LUT](benchmarks/LUT.md) · [Espaços de cor](ESPACOS-DE-COR.md)

O VanGogh é uma ferramenta de color grading para filmes. Este documento cobre a primeira camada de vídeo: ler um arquivo de 10 bits, separar os planos por corte e aplicar uma LUT exportada pelo VanGogh, com manifesto e sem aplicação dupla. O render é feito pelo FFmpeg (processo externo, não incluído no repositório). O Python só monta o grafo, valida e mede.

## Comandos

```sh
python -m vangogh video-sondar filme.mov                      # codec, bits, fps, quadros, etiquetas de cor
python -m vangogh video-planos filme.mov                      # planos (primeiro e último quadro) por corte seco
python -m vangogh exportar-lut examples/wheat.json --entrada rec709-bt1886 --saida rec709-bt1886 -o luts/
python -m vangogh video-aplicar filme.mov filme-graded.mov luts/sol-de-trigo-r1-33.manifest.json --codec prores
```

`VANGOGH_FFMPEG` e `VANGOGH_FFPROBE` apontam para outro FFmpeg (por exemplo, o que vem com o Kdenlive). Sem elas, o PATH é usado. O FFmpeg precisa de `zscale`, `lut3d` e `scdet`.

Se o arquivo não declarar primárias, transferência, faixa ou matriz, o comando recusa e pede `--espaco`, `--faixa` e `--matriz`. Nada é presumido em silêncio, exceto a faixa limitada do ProRes (o MOV do ProRes não grava faixa; ProRes é faixa limitada por especificação).

## Grafo

```
zscale (Y'CbCr -> R'G'B' em faixa total, mesmas primárias e transferência)
 -> format=gbrpf32le
 -> lut3d tetraédrica (LUT no sinal codificado, D15)
 -> zscale (R'G'B' -> Y'CbCr na faixa e matriz de origem)
 -> setparams (etiquetas de cor no quadro)
```

O FFmpeg lê uma cópia dos bytes já validados da LUT, gravada ao lado da saída e apagada no fim. O caminho entra no grafo entre aspas com `:` escapado uma vez (`L\:/...`); caminho com aspa simples é recusado.

## O que está comprovado

| Teste | Resultado | Onde |
|---|---|---|
| Identidade 33³ em 10 bits 4:4:4 | Igual código a código nos três planos; 877 níveis de luma preservados | `tests/video/test_video.py` |
| LUT inversora (RE-02) | `1004 − Y` exato: o desvio de +3 códigos do swscale não aparece com zscale | idem |
| Sol de trigo contra a referência Python | Até 2 códigos em qualquer plano; rampa de luma até 1 código, mesmo número de níveis | idem |
| Aplicação dupla | Recusada pelo manifesto ao lado e, sem ele, pela etiqueta `vangogh_receitas` no contêiner | idem |
| Domínio errado, sobrescrita, falha do FFmpeg | Recusados; nenhum arquivo parcial fica no disco | idem |
| Caminho com `:` `,` `;` `[ ]` | Render correto (Windows `L:\`; no Linux, pasta `a:b,c;[d]`) | idem |
| Planos sintéticos (6 planos, 146 quadros) | Cortes `[30, 48, 88, 100, 126]` exatos | idem |

Os mesmos testes passam no Linux (FFmpeg 6.1.1) e no Windows com o FFmpeg 8.1.1 do Kdenlive 26.08.3.

## Desempenho e erro por codec

1080p, 24p, 10 s, `testsrc2` em yuv422p10le, LUT Sol de trigo 33³. Erro em códigos de luma de 10 bits contra a saída FFV1 do mesmo grafo (24 quadros).

| Codec | Linux, 4 núcleos (fps) | Windows i5-13450HX, 16 núcleos (fps) | Erro máx. | p99 | Médio |
|---|---|---|---|---|---|
| FFV1 (sem perda) | 21,6 | 92,0 | referência | — | — |
| ProRes 422 HQ | 13,7 | 42,6 | 128 | 3 | 0,125 |
| DNxHR HQX | 26,0 | 19,3 | 5 | 1 | 0,032 |
| H.264 10 bits CRF 10 | 12,6 | 39,8 | 100 | 7 | 0,267 |
| Só o grafo, sem codificar | 39,1 | 172,3 | — | — | — |

Dados: [Linux](../research/findings/video-ffmpeg6.1.1-linux.json), [Windows](../research/findings/video-ffmpeg8.1.1-windows.json). Reproduzir: `python -B research/benchmarks/video.py [--ffmpeg CAMINHO]`.

Leitura: o grafo de cor não é o gargalo (172 fps no Windows, 7× tempo real em 24p); o codificador é. O máximo de 128 no ProRes e 100 no H.264 vem de bordas finas do `testsrc2` (texto, linhas de 1 pixel), não da cor: o p99 fica em 3 e 7 códigos. Para entrega, DNxHR HQX foi o mais fiel; ProRes é o mais rápido entre os intermediários no Windows. Material de câmera real ainda não foi medido.

## Superbrancos (Sony Rec.709 e similares)

Câmeras Sony em perfis Rec.709 gravam luma de 236 a 255 (8 bits), acima do branco legal, com etiqueta de faixa limitada. Depois da conversão para faixa total esses códigos valem de 1,005 a 1,091, e uma LUT de domínio 0..1 os corta em 1: céus e janelas viram um só nível.

```
python -m vangogh exportar-lut receita.json --entrada rec709-bt1886 --saida rec709-bt1886 --superbrancos            # preserva (identidade devolve 236-255)
python -m vangogh exportar-lut receita.json --entrada rec709-bt1886 --saida rec709-bt1886 --superbrancos --politica suave  # traz para o branco legal sem achatar
```

A LUT sai com `DOMAIN_MAX 1.1 1.1 1.1` e o manifesto declara `numeric_range [0, 1.1]` e o bloco `superwhites`. O manifesto do render diz se os superbrancos foram preservados ou cortados.

Medido no clipe C3876 da A7 IV (HD 59,94p, céu nublado, 57 % dos pixels acima de 235 no quadro 0, 20 níveis de entrada), FFmpeg 6.1.1, receita identidade ([dados](../research/findings/superbrancos-a7iv-ffmpeg6.1.1-linux.json)):

| LUT | Erro médio acima de 235 (códigos de 8 bits) | Média de saída | Níveis de saída (10 bits) | Máximo (10 bits) |
|---|---|---|---|---|
| 0..1, recortar (antes) | 16,9 | 235,0 | 22 (só ruído de croma) | 940 |
| 0..1,1, recortar | 0,04 | 251,9 | 83 | 1020 |
| 0..1,1, suave | — (comprime de propósito) | 231,3 | 31 | 928 |

Abaixo de 200 o erro é 0 nos três casos. O consumidor precisa respeitar `DOMAIN_MAX`: FFmpeg `lut3d` e MLT respeitam; um editor que ignore o campo lê a LUT esticada. `DOMAIN_MIN` continua 0 porque o `lut3d` não subtrai o mínimo: sub-pretos (abaixo de 16) continuam cortados, e nenhum clipe da diária de 27/11 os tem.

## Limitações conhecidas

- **Superbrancos e fora de gama são cortados.** O `lut3d` limita a entrada a [0, 1]. Códigos acima de 940 (faixa limitada) e cores fora da gama BT.709 saem cortados. Material de câmera com superbrancos precisa de tratamento antes (F3).
- **Saída só SDR BT.709 D65** (`rec709-bt1886` e `srgb`). Log de câmera entra se declarado (`--espaco`, ver [LOG.md](LOG.md)). HDR (PQ/HLG), BT.2020 e ACES são recusados com mensagem, não convertidos.
- **Cortes secos apenas.** Dissolves, fusões e cortes em movimento rápido não são detectados de forma confiável. O detector é adaptativo (pico 8× a mediana dos 12 quadros anteriores e máximo local em 6 quadros) e foi testado só em material sintético.
- **ProRes sem etiqueta de faixa** é tratado como faixa limitada.
- **Uma LUT por arquivo.** Ainda não há correção por plano nem casamento entre planos (F5).
- A interpolação 33³ custa até 2 códigos de 10 bits contra a fórmula; o manifesto registra o tamanho.
