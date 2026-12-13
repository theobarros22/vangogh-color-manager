# Pedidos ao agente de engenharia reversa

[Ferramentas](FERRAMENTAS.md) · [Benchmarks de precisão](../benchmarks/PRECISAO.md) · [Ensaios do Kdenlive](../kdenlive/ENSAIOS.md)

Formato: tecnologia, problema, comportamento esperado, evidência, pergunta, impacto, prioridade, estado. O executor continua o trabalho independente enquanto o pedido está aberto. Ao responder, registre a fonte (linha do código oficial, função do Ghidra com endereço e SHA-256 do binário) e um teste que confirme.

## RE-01 · Onde o MLT reduz a luma para 8 bits no caminho padrão

- **Tecnologia.** MLT 7.43.0 e Kdenlive 26.08.3, Windows.
- **Problema.** Sem `mlt_image_format`, uma rampa de 877 códigos de 10 bits volta com 220 níveis.
- **Esperado.** O caminho padrão deveria preservar a profundidade da mídia ou declarar a redução.
- **Evidência.** O modelo `transportar_luma(..., 8, "limited", arredondamento="truncar")` reproduz exatamente 220 níveis, pico 3 e erro médio 1,4983 de `levels.json` (`default.mkv`, `yuv422.mkv`). Arredondar ao mais próximo daria pico 2 e não bate. Teste: [test_modelo_kdenlive.py](../../tests/interoperability/test_modelo_kdenlive.py).
- **Pergunta.** Qual função converte o quadro de 10 bits para o formato interno de 8 bits no producer avformat do MLT, com que flags do swscale, e se o Kdenlive gráfico define `mlt_image_format` no render e no monitor.
- **Impacto.** Define o que o manifesto de P3 deve exigir do consumidor (formato interno mínimo) e o que o relatório deve declarar.
- **Prioridade.** Alta. **Estado.** Aberto.

## RE-02 · Branco de vídeo lido como 0,99615 pelo conversor do FFmpeg

- **Tecnologia.** libswscale, FFmpeg 6.1.1 (Linux) e 8.1.1 (Windows, distribuição Kdenlive).
- **Problema.** A LUT inversora em 16 bits desvia 3 códigos constantes (`rgba64_inv.mkv`).
- **Esperado.** Y = 940 em faixa limitada deveria virar 1,0 em RGB de faixa total.
- **Evidência.** [inversao_escala.py](../../research/experiments/inversao_escala.py) sem MLT: `scale` leva o branco a 0,9961547 em `gbrpf32le`; `zscale` leva a 0,99999994. Com `scale`, a inversão desvia +3 em rgba64, gbrp16 e gbrpf32. Com `zscale` em gbrp16/gbrpf32, desvio 0. A fórmula `876·(1/a − 1) = 3,38` prevê o deslocamento. Resultados idênticos nas duas versões: [findings](../../research/findings/). `accurate_rnd` não muda nada.
- **Pergunta.** Em que ponto da libswscale a escala de faixa limitada para total usa um branco de 65283/65535, se é intencional, e se o MLT permite escolher `zscale` ou outra conversão no producer ou no filtro `avfilter.lut3d`.
- **Impacto.** Uma LUT gerada pelo VanGogh assume branco = 1,0. Num consumidor com esse conversor, operações não simétricas (inversão, curvas fortes, ganho) desviam até ~0,4% no branco, mesmo em ponto flutuante. O manifesto de P3 precisa registrar o branco efetivo e a validação precisa de um caso não simétrico, porque a identidade esconde o problema.
- **Prioridade.** Alta. **Estado.** Causa isolada no conversor; origem no código pendente.

## RE-03 · Identidade em yuv444p10 perde 19 níveis

- **Tecnologia.** MLT 7.43.0, `mlt_image_format=yuv444p10` com `avfilter.lut3d`.
- **Problema.** `yuv444p10_id.mkv` tem 858 níveis e pico 1, enquanto `rgba64_id.mkv` tem 877 e pico 0.
- **Pergunta.** Que conversão o filtro insere entre yuv444p10 e o formato RGB aceito pelo lut3d (rgb, rgba, rgba64) e em que profundidade.
- **Impacto.** Escolha do formato interno recomendado no manifesto. **Prioridade.** Média. **Estado.** Aberto.

## RE-04 · Precisão interna do Daylight

- **Tecnologia.** Daylight 7.0.4 (estudo em [ESTUDO.md](../ESTUDO.md)).
- **Problema.** O estudo cita uma carta de referência em meia precisão, mas não a precisão do processamento.
- **Evidência local.** Em [PRECISAO.md](../benchmarks/PRECISAO.md), guardar etapas em float16 perde níveis em entrega de 12 e 16 bits (2.501 de 2.993 e 2.694 de 4.096 na receita Sol de trigo).
- **Pergunta.** As etapas de correção e visual usam float16, float32 ou outro formato? A carta em meia precisão é só transporte ou também cálculo?
- **Impacto.** Calibra a comparação futura com a referência e a escolha float32 do VanGogh. **Prioridade.** Baixa. **Estado.** Aberto.

## RE-05 · LUT no MLT em `rgba` erra 0,137 e inverte a rampa

- **Tecnologia.** MLT 7.43.0 (Kdenlive 26.08.3, Windows), `avformat` producer com PNG RGB 16 bits, `avfilter.lut3d`, consumer `avformat` em rgb48be.
- **Problema.** Com `mlt_image_format=rgba`, a LUT Sol de trigo 33³ erra até 0,137 (p95 0,094) e a rampa neutra perde a monotonicidade (230 níveis).
- **Esperado.** RGB de 8 bits deveria errar perto de 0,004 e manter a rampa monotônica, como o controle `format=rgb24` sem MLT.
- **Evidência.** [LUT.md](../benchmarks/LUT.md) e [findings Windows](../../research/findings/lut-consumidores-ffmpeg8.1.1-mlt7.43-windows.json), hash da saída `dd3ff7d3…e7ed`. O caminho padrão já é explicado por 4:2:2 de 8 bits (controle sem MLT: 0,665 contra 0,686). O rgba64 bate com o FFmpeg (p95 0).
- **Pergunta.** Que conversões o MLT insere em `rgba` entre o producer, o filtro `avfilter.lut3d` e o consumer (formato negociado com o grafo do libavfilter, passagem por YUV, faixa assumida, alfa pré-multiplicado)? Por que a ordem dos níveis se inverte?
- **Complemento.** Com a LUT sRGB 33³ o rgba erra 0,129 mas a rampa fica monotônica (238 níveis, hash `292ed809…04de`). A inversão depende da LUT; o erro alto não.
- **Impacto.** Decide se o manifesto só aceita rgba64 no MLT (estado atual) ou se rgba pode ser liberado com uma correção. **Prioridade.** Média. **Estado.** Aberto.
