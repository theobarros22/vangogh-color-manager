# Casar câmeras: levar cada câmera à cor da referência

[Câmeras iniciais](CAMERAS.md) · [Clonar look](CLONAR.md) · [Vídeo](VIDEO.md) · [Plano](PLANO.md)

Num filme com várias câmeras, a mesma pele sai diferente em cada uma, mesmo com a curva e a gama certas: os sensores têm sensibilidades espectrais diferentes. A câmera de referência do projeto é a **Osmo Pocket 4** (10 bits); as Sony são casadas a ela.

## Por que uma matriz, e não a receita v1 do F2

A receita v1 tem exposição, contraste e saturação. A diferença entre sensores é **mistura entre canais**: um pouco de verde no vermelho de uma câmera, e assim por diante. Isso não cabe em exposição, contraste e saturação, mas cabe numa **matriz 3×3 em luz linear**, a mesma ferramenta que o fabricante usa para ir do sensor à gama. Por isso o casamento é uma etapa própria, antes do look. O modo pares do F2 continua servindo para clonar o look depois que as câmeras estão casadas. A LUT pode levar o casamento e o look juntos (`--receita`).

## Modos

| Modo | O que as câmeras filmam | O que ajusta | Veredito |
|---|---|---|---|
| `carta` | A mesma carta de 24 cores (6×4, como a ColorChecker), no mesmo lugar e com a mesma luz | Matriz 3×3 completa | `aceito` se o p95 da validação, deixando cada cor de fora, for ≤ 4 códigos de 10 bits; senão `parcial` (sai com código 2) |
| `plano` | A mesma cena, de posições diferentes, sem carta | Só ganho por canal (balanço de branco e exposição), casando quantis de 20 % a 80 % | Sempre `estimado`: diferença de conteúdo entre os quadros entra no resultado |

```
python -m vangogh casar-cameras --referencia osmo.MP4 --quadro-referencia 120 --carta-referencia 0.30,0.25,0.70,0.60 \
    --camera a7iii.MP4 --quadro 95 --carta 0.20,0.30,0.65,0.70 --id a7iii-para-osmo -o luts/
python -m vangogh video-aplicar a7iii.MP4 a7iii-casada.mov luts/a7iii-para-osmo-33-rec709-bt1886.manifest.json
```

O retângulo da carta é `x0,y0,x1,y1`, em fração da imagem, marcando a borda externa das 24 células. São lidas as médias do miolo de cada célula (metade central), em R'G'B' de faixa total, pelo mesmo `zscale` do render. Células com algum canal abaixo de 1 % ou acima de 98 % ficam fora. Os erros são medidos no sinal da referência, em códigos de 10 bits.

## O que está comprovado

Teste `tests/casar/test_casar.py`, com transformação de câmera conhecida:

- **Referência:** 10 bits 4:2:0.
- **Câmera a casar:** 8 bits 4:2:0, com mistura de canais (sensor), outro balanço de branco e −0,23 stop.
- **Posição da carta:** diferente em cada câmera.
- **Ruído de sensor:** 1 código por pixel.

| Medida | Antes | Depois |
|---|---|---|
| Carta de calibração, p95 | 89,6 códigos | ajuste 1,1; validação deixando uma de fora 1,24 |
| **Carta de validação** (24 cores que o ajuste não viu), depois do `video-aplicar` no FFmpeg | máximo 89,5 | **p95 1,10, máximo 1,21** |

- Plano comum, mesma cena com ganhos (1,2; 1,0; 0,8): os ganhos recuperados erram no máximo 0,03.
- Sem matriz entre canais, a CLI estima ganhos de 1,065, 1,165 e 1,381 contra os 1,07, 1,18 e 1,38 verdadeiros.
- **Achado:** sem ruído, uma câmera de 8 bits grava cada célula com o mesmo erro de arredondamento, até 2 códigos de 10 bits por canal. Fazer a média não desfaz esse erro: o p95 sobe para 6,6. Câmeras reais têm ruído, que funciona como pontilhamento. Mesmo assim, para casar uma câmera de 8 bits, use carta grande no quadro, sem superfície brilhante, e prefira um quadro com ISO normal a um quadro limpo demais.

## Limitações

- **Nada foi medido com material real.** A diária de 27/11 não tem carta e não tem plano gravado ao mesmo tempo por duas câmeras identificado. O passo seguinte é o teste de 30 s por câmera com carta, proposto em [CAMERAS.md](CAMERAS.md).
- A matriz é linear. Diferenças não lineares entre câmeras, como as curvas de perfis Cine e S-Cinetone e a saturação que depende do brilho, ficam no resíduo. O veredito `parcial` aponta isso.
- A matriz vale para a luz em que a carta foi filmada. Com luz de outra temperatura, a carta precisa ser filmada de novo.
- O modo `plano` não corrige a mistura entre canais; só deixa as câmeras com o mesmo branco e a mesma exposição.
