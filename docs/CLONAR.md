# Clonar um look (F2 e Fase C)

[Plano](PLANO.md) · [Vídeo](VIDEO.md) · [Receita v1](receita-v1.md) · [Arquitetura](ARQUITETURA.md)

O VanGogh estima uma receita v1 (exposição, contraste, saturação) a partir de quadros de vídeo. A receita gerada vira LUT (`exportar-lut`) e é aplicada ao filme (`video-aplicar`). Há dois modos. Eles não têm o mesmo grau de prova.

| Modo | Entrada | O que está provado | Veredito |
|---|---|---|---|
| **Pares** | O mesmo material antes e depois do grading (por exemplo, um plano de referência que o colorista já graduou) | Recupera a receita com erro ≤ 0,003 em todos os parâmetros, em 4:2:2, com e sem grão, em FFV1, ProRes, DNxHR e H.264. Recusa looks que a v1 não representa | `aceito` ou `recusado` |
| **Só referência** | Quadros do filme a graduar e quadros de outro material com o look desejado | Exato quando o conteúdo é o mesmo. Com conteúdo diferente, a diferença de conteúdo entra no resultado e não há como separá-la | `estimado` ou `parcial`, nunca `aceito` |

## Com curvas (Fase C, 22/12/2026)

A receita v1 não separa sombras, médios e altas, que é o que define o look de um filme. Com `--curvas` a clonagem entrega uma receita v3: curvas de vermelho, verde e azul mais croma.

```sh
# O filme a graduar e imagens (ou vídeos) do filme de referência
python -m vangogh clonar --origem curta.mov --referencia still1.jpg still2.png trailer.mov --curvas -o look.json

# O mesmo plano antes e depois do grading
python -m vangogh clonar --antes plano.mov --depois plano-graduado.mov --curvas -o look.json
```

No estúdio: **Clonar look de imagens** aceita até 15 imagens do filme de referência e abre a receita estimada nos controles. Nada é gravado até "Guardar no plano". Com os planos separados, a origem é o quadro do meio de até 12 planos.

**Só referência.** Casa a curva de luma por quantis, mede a tonalidade de cada faixa de luma nas cores quase neutras e iguala a croma. Forma fechada, 0,5 s para 12 + 15 quadros (sem contar a leitura), sem NumPy. Tudo é puxado para a identidade, e quanto menos quadros, mais puxado (D72). Tarjas pretas são descartadas. Imagem parada é lida como sinal Rec.709.

Medição em 48 fotos que não participaram da escolha do método ([resultado](../research/findings/clonar-curvas.json), `research/experiments/clonar_curvas.py --parte 2`). Cinco looks conhecidos, 60 ensaios por linha, fotos de assuntos sem relação entre si. Erro médio por pixel em códigos de 10 bits, mediana:

| Quadros do filme / de referência | Sem grading | v1 (antes) | Com curvas | Ficou mais perto do look que sem grading | Pior caso |
|---|---|---|---|---|---|
| 1 / 1 | 53,8 | 171,4 | 51,8 | 63 % | +18 |
| 4 / 1 | 61,8 | 132,2 | 53,9 | 82 % | +16 |
| 4 / 6 | 57,9 | 100,3 | 53,3 | 83 % | +20 |
| 8 / 12 | 62,9 | 78,2 | 49,5 | 90 % | +17 |

Leitura: acerta a direção do look, não o valor. Mesmo com 12 imagens sobra cerca de 80 % do erro. A v1 só com referência piora o filme em relação a não fazer nada. **O resultado é um ponto de partida para ajustar à mão, não uma cópia.** Fotos sem relação são um teste duro; cenas parecidas com as do curta podem ajudar, mas isso não foi medido em filme real.

**Pares.** Só entra se v1 e v2 falham. Mínimos quadrados sobre 7 nós por canal, saturação e curvas de matiz, com a mesma validação disjunta e o mesmo limite de 4 códigos. Em fotos reais com look sintético, 3 de 3 looks com curvas aceitos, p95 de 1,7 a 3,6 códigos, de 9 a 18 s. Falta medir em vídeo de câmera comprimido.

## Comandos

```sh
# Pares: o mesmo material antes e depois do grading
python -m vangogh clonar --antes plano.mov --depois plano-graduado.mov -o look.json [--quadros 0,48,96,144]

# Só referência: o filme a graduar e um material com o look desejado
python -m vangogh clonar --origem filme.mov --referencia referencia.mov -o look.json

# Daí para o filme
python -m vangogh exportar-lut look.json --entrada rec709-bt1886 --saida rec709-bt1886 -o luts/
python -m vangogh video-aplicar filme.mov filme-graduado.mov luts/look-clonado-r1-33-rec709-bt1886.manifest.json
```

A receita só é gravada quando o veredito permite. O relatório (`<saida>.relatorio.json`) é sempre gravado, com os parâmetros, o erro de ajuste e de validação, o motivo e o hash da receita. Nada é sobrescrito. Sem `--quadros`, são usados 4 quadros espalhados pelo vídeo.

## Como funciona

**Leitura.** Os quadros são convertidos para R'G'B' pela mesma cadeia do render (zscale, D23), em resolução cheia. O Python escolhe uma grade de pontos sem misturar pixels no sinal não linear.

**Pares.** Cada amostra é um bloco de 4×4 pixels. Em 4:2:2 e 4:2:0, a croma de um pixel graduado depende dos vizinhos; com grão, também. A média do bloco, porém, é preservada pela reamostragem da croma, que é linear no sinal (D29). O ajuste é Levenberg-Marquardt nos três parâmetros. O resíduo é a diferença entre a média do bloco graduado e a média prevista, no sinal codificado. Não há pesos treinados.

- Validação disjunta: ajusta nos quadros de ordem par e valida nos de ordem ímpar. Com um quadro só, ajusta na metade esquerda e valida na direita.
- Veredito: `aceito` se o p95 da validação fica em até 4 códigos de 10 bits. O limite vem do ruído medido dos codecs ([VIDEO.md](VIDEO.md): p99 de 1 a 7 códigos). Não é um limiar perceptivo.
- Blocos com qualquer pixel recortado (sinal < 0,002 ou > 0,995) ficam fora, porque o recorte não é um controle da receita. Se sobrarem menos de 500 blocos em cada parte, ou se a luminância cobrir menos de 1 stop, a estimativa é recusada.

**Só referência.** Ajusta, por Levenberg-Marquardt, os quantis de 5 % a 95 % de R', G', B' e da croma (máx − mín) da origem graduada aos da referência (D30). Depois mede:
- a dominante de cor que sobra (medianas de R'−G' e B'−G'). Acima de 17 códigos, o look pede balanço de branco, que a v1 não tem;
- a diferença de quantis que sobra. Acima de 12 códigos, o look pede curvas, ou o conteúdo difere.

Em qualquer dos dois casos o veredito é `parcial`, e a receita entregue é só a parte que a v1 representa.

## Resultados

Matriz completa em [research/findings/clonar-ffmpeg6.1.1-linux.json](../research/findings/clonar-ffmpeg6.1.1-linux.json). Para reproduzir: `python -B research/experiments/clonar_matriz.py`.

Condições: Sol de trigo (ev −0,45, contraste 1,12, saturação 0,97), LUT 33³, 1080p yuv422p10le, 4 quadros, grade de 120 colunas.

| Caso | Resultado |
|---|---|
| Pares, gradientes e mandelbrot × sem grão e grão 3 × FFV1, ProRes, DNxHR, H.264 (16 casos) | 16 aceitos. Erro máximo de parâmetro 0,0032. p95 de validação de 0,6 a 3,7 códigos (H.264 com grão é o pior) |
| Pares, testsrc2 (barras saturadas com canais em 0) | Recusado: blocos sem recorte insuficientes |
| Fora da v1 (Sol de trigo + ganhos 1,08/1/0,92 no sinal), 4 casos | 4 recusados, p95 de 47 a 70 códigos |
| Só referência, mesmos quadros | `estimado`, erro de parâmetro ≤ 0,004 |
| Só referência, outros quadros do mesmo material animado | `parcial`; ev errado em até 0,27 |
| Só referência, outro material | `parcial`; ev errado em até 0,42 e saturação em até 0,33 |

Leitura dos resultados:
- O modo pares é o caminho confiável. Com um plano graduado como referência, ele clona o look e diz quando a v1 não basta. O erro de parâmetro de 0,003 equivale a cerca de 0,2 % de exposição.
- O modo só referência é um protótipo. O casamento por faixas tonais do FilmCraft foi medido como alternativa e não melhorou ([receita-v3.md](receita-v3.md)). Ele casa distribuições e não sabe o que é conteúdo e o que é grading. Serve como ponto de partida quando não há pares, e o relatório diz quanto ficou sem casar.

## Limitações

- A receita v1 só tem exposição, contraste em torno de 0,18 e saturação. Balanço de branco, curvas, lift/gamma/gain e secundárias ficam para a receita v2 (F4). Até lá, um look com esses controles é recusado (pares) ou marcado `parcial` (só referência).
- Os pares precisam estar alinhados quadro a quadro: mesmo corte, mesmo tamanho, sem reenquadramento nem estabilização entre antes e depois.
- Só SDR BT.709 (`rec709-bt1886`, `srgb`), como no F1.
- Testado só em material sintético. Material de câmera real ainda não foi medido.
- Python puro: a leitura de um quadro 1080p leva cerca de 1 s e o ajuste de 3 a 5 s.
