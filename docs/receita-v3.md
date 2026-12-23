# Receita de cor v3 · `vangogh.recipe/3` (F4, segunda parte: curvas)

[Receita v2](receita-v2.md) · [Receita v1](receita-v1.md) · [Clonar look](CLONAR.md) · [Arquitetura](ARQUITETURA.md)

A v3 é a v2 mais duas operações de curva. O contrato não muda: domínio RGB linear BT.709 D65, leitor estrito, forma canônica e hash. O leitor do Python aceita v1, v2 e v3. O painel continua só na v1.

A interpolação e a regra de extrapolação foram portadas do FilmCraft (MIT, aviso em [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)). A decomposição de matiz é nossa: ela troca o HSL do FilmCraft por Y'CbCr, pelos motivos abaixo.

## Sinal das curvas

As curvas não trabalham em luz linear. Cada operação codifica a cor com `s = c^(1/2,4)` (BT.1886 com Lb = 0, a mesma potência do espaço `rec709-bt1886`), aplica as curvas e decodifica. Esse é o sinal em que o colorista lê a imagem, e a receita continua linear por fora.

## Operações

| `op` | Curvas (todas opcionais, ao menos uma) | x | y | Neutro |
|---|---|---|---|---|
| `curves` | `master`, `red`, `green`, `blue` | sinal 0 a 1 | sinal 0 a 1,1 | `y = x` |
| `hue_curves` | `hue_vs_hue` | matiz, 0 a <1 volta | deslocamento de matiz, −0,5 a 0,5 volta | 0 |
| | `hue_vs_sat` | matiz | ganho de croma, 0 a 4 | 1 |
| | `hue_vs_luma` | matiz | soma à luma no sinal, −0,5 a 0,5 | 0 |
| | `luma_vs_sat` | luma no sinal, 0 a 1 | ganho de croma, 0 a 4 | 1 |

- Cada curva é uma lista de pontos `[x, y]` com x estritamente crescente. Máximo de 16 pontos. Uma curva de tom tem ao menos 2 pontos; uma de matiz pode ter 1 (valor constante).
- Em `curves`, `master` vale para os três canais e depois cada canal recebe a sua.
- Em `hue_curves`, todas as curvas leem o matiz e a luma de entrada. A ordem é: ganhos de croma (`hue_vs_sat` × `luma_vs_sat`), depois o giro de matiz, depois a soma à luma.

Exemplo: [examples/v3-curvas.json](../examples/v3-curvas.json). Migração sem mudar bits: `python -m vangogh migrar-v3 receita.json -o receita-v3.json` (aceita v1 e v2; não rebaixa).

### Interpolação

Hermite cúbica monotônica (Fritsch e Carlson, 1980), a mesma do FilmCraft. Entre dois pontos a curva fica entre os valores dos dois. Isso garante duas coisas: uma curva crescente não inverte tons, e um ganho de croma nunca fica negativo.

- **Dentro de [0, 1], antes do primeiro ponto e depois do último**, a curva fica plana, como nos editores.
- **Abaixo de 0 e acima de 1** (negativos e superbrancos), a curva segue com inclinação 1 a partir do valor dela na borda. Nada é recortado, e o recorte continua sendo decisão da saída.
- **As curvas de matiz são periódicas.** Os pontos são repetidos uma volta antes e outra depois, então não há emenda no vermelho.

### Matiz

O matiz é o ângulo de (Cb, Cr) do Y'CbCr BT.709 no mesmo sinal. Ele vale 0 no vermelho primário e cresce para o amarelo. Referências: vermelho 0, amarelo 0,20, verde 0,35, ciano 0,50, azul 0,70 e magenta 0,85.

- Girar ou escalar (Cb, Cr) não muda Y'. Por isso `hue_vs_hue`, `hue_vs_sat` e `luma_vs_sat` preservam a luma exatamente (teste em 500 cores a 1e-12). O HSL do FilmCraft não preserva a luma.
- **Cinzas não têm matiz.** No FilmCraft, o HSL dá matiz 0 (vermelho) ao cinza, e uma soma de luma no vermelho clareia também os cinzas. Aqui `hue_vs_luma` entra proporcional ao raio de croma até 0,025, e o cinza fica intacto (teste).
- Não há recorte em [0, 1] antes da conversão, ao contrário do HSL. Superbrancos e negativos atravessam.

## Manifesto: o que a LUT não carrega

Ideia do FilmCraft: a LUT diz o que ficou de fora. No VanGogh todas as operações são por pixel, então o que fica de fora é o erro de interpolação e o recorte. Todo manifesto passou a ter:

- `transform.fidelity`: p99 e máximo da diferença entre a LUT (com a interpolação declarada) e a fórmula com o mesmo recorte. São 4.096 pontos fixos (semente 0) do domínio de entrada.
- `transform.not_carried`: lista em texto. Ela informa os vértices recortados e o ombro da política `suave`, quando existirem.

## O que está comprovado

Testes: `tests/receita_v3/test_v3.py` (16 testes).

- **Paridade com o FilmCraft:** [research/experiments/curvas_filmcraft.py](../research/experiments/curvas_filmcraft.py) compila as funções originais em Rust e compara 1001 pontos por caso. A diferença máxima é 2,4e-7 nas curvas de tom e 1,1e-6 na de matiz. O FilmCraft calcula em float32. Resultado em [research/findings/curvas-filmcraft.json](../research/findings/curvas-filmcraft.json).
- **Monotonicidade:** 300 curvas crescentes aleatórias nunca descem. Uma curva não monotônica nunca sai do intervalo entre os seus pontos.
- **LUT:** uma receita com `curves` e `hue_curves` foi medida em 3.000 cores longe do recorte. Em 65³: p99 0,13 e máximo 0,9 código de 10 bits. Em 33³: p99 0,5 e máximo 1,9.
- **Migração v1/v2 → v3:** mesmos bits em 200 cores. Rebaixar é recusado.

## Casamento por faixa tonal (FilmCraft): medido e não adotado

O FilmCraft casa um plano a uma referência pelas médias Oklab por faixa tonal, com proteção de pele. Comparamos esse método ao nosso casamento por quantis em [research/experiments/casamento_faixas.py](../research/experiments/casamento_faixas.py), com a verdade conhecida. O erro é o p95 em códigos de 10 bits da origem graduada. Resultado em [research/findings/casamento-faixas.json](../research/findings/casamento-faixas.json).

| Método | Mesmos quadros (4 casos) | Conteúdo diferente (14 casos), mediana |
|---|---|---|
| quantis-v1 (o atual) | 0 sem balanço; 42 a 55 com balanço, que a v1 não representa | 158 |
| quantis-v2 | 0 | 335 |
| faixas-v2 (FilmCraft) | 0 | 232 |
| faixas-v2 com proteção de pele | 0 | 376 |

- Com o mesmo conteúdo, todos recuperam a receita, então o porte está correto.
- Com conteúdo diferente, nenhum serve: todos erram mais de 100 códigos. O método por faixas vence os quantis com os mesmos 5 parâmetros em 9 de 14 casos, mas perde para a v1 de 3 parâmetros em 11 de 14.
- A proteção de pele piorou 12 de 14 casos. Ela tira peso justamente da cor que mais carrega o look.
- Ressalva: a fonte `gradients` do FFmpeg 6.1.1 não saiu igual em duas execuções. Os casos com gradientes variaram até 95 códigos. Nos casos sem balanço, a v1 por quantis ficou à frente do método por faixas nas duas rodadas.

Decisão: o motor não muda. O modo só referência continua um protótipo, como diz [CLONAR.md](CLONAR.md).

## Limitações

- O painel não lê v2 nem v3. Falta a paridade Python/JavaScript das curvas.
- O clonar estima curvas desde a Fase C (`--curvas`, [CLONAR.md](CLONAR.md)).
- `sat_vs_sat` do FilmCraft ficou de fora. Ele precisa de uma saturação normalizada de 0 a 1, que o Y'CbCr não tem sem uma escala arbitrária.
- A posição do matiz é a do Y'CbCr, não a do HSL. Um giro de 1/3 de volta não leva exatamente o vermelho ao verde.
- O sinal das curvas é fixo (potência 2,4). Curvas em log ficam para quando houver pedido concreto.
