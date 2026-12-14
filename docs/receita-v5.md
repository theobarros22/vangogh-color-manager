# Receita de cor v5 · `vangogh.recipe/5` (F4, quarta parte)

[Receita v4](receita-v4.md) · [Painel](DASHBOARD.md) · [Arquitetura](ARQUITETURA.md) · [Plano](PLANO.md)

A v5 é a v4 mais uma operação: **adaptação cromática** pela transformação de Bradford. Ela responde "sob que luz esta cena foi filmada?" e leva essa luz ao branco D65 do espaço de trabalho. Temperatura e tint são só a forma de dizer isso na interface; a receita guarda o branco da cena em xy CIE 1931, que é o que define o efeito. O leitor Python e o do painel aceitam v1 a v5.

## Operação

| `op` | Parâmetros | Faixa | Efeito em luz linear BT.709 |
|---|---|---|---|
| `chromatic_adaptation` | `source_white: [x, y]`, `method: "bradford"` | x 0,2 a 0,6; y 0,2 a 0,5 | matriz 3×3: RGB → XYZ → cones de Bradford → escala branco da cena → D65 → XYZ → RGB |

```json
{"op": "chromatic_adaptation", "method": "bradford", "source_white": [0.423919, 0.406238]}
```

- `source_white` igual ao D65 (0,3127; 0,3290) é a identidade exata (o motor nem multiplica).
- O branco da cena, com qualquer luminância, sai neutro (R = G = B) e com a mesma luminância.
- A matriz é linear e fixa por receita: cabe na LUT 3D e nos plugins. Não é por canal, então o lote e o painel usam o caminho genérico para ela.
- Exemplo: [examples/v5-adaptacao.json](../examples/v5-adaptacao.json). Migração sem perda: `python -m vangogh migrar-v5 receita.json`.

## Temperatura e tint

`python -m vangogh branco 3200 --tint 0` imprime a operação para uma cena de 3.200 K.

- **Temperatura**: locus de Planck pela aproximação de Krystek (1985) no plano uv CIE 1960, válida de 1.000 a 15.000 K; o painel usa 2.000 a 15.000 K, com o controle em mired (10⁶/K), que é como a diferença é percebida.
- **Tint**: deslocamento perpendicular ao locus (Duv) em milésimos, com o sinal dos editores: positivo puxa para o magenta.
- **Ponto neutro**: o D65 fica 0,0032 Duv acima do locus. Para que 6.504 K e tint 0 sejam exatamente o D65, o locus inteiro é deslocado por essa diferença. Consequência: "tint 0" em outras temperaturas também carrega esse 0,0032 (o desvio da luz do dia em relação ao corpo negro).
- **Sentido**: declarar uma cena mais quente (3.200 K) deixa a imagem mais fria, e vice-versa. Arrastar o controle para a direita esquenta a imagem, como no Lightroom e no Resolve.
- **Conta-gotas de branco** (painel): a média 5×5 do original em torno do clique vira o branco da cena. Cores longe de um branco (fora da faixa acima) são recusadas.

## Por que Bradford e não ganhos por canal (medido)

Verdade espectral: as 24 cores da carta (refletâncias médias da BabelColor) sob corpo negro e sob D65, observador CIE 1931, câmera colorimétrica balanceada em D65. A correção recebe só o branco da cena e precisa reproduzir a carta sob D65. Erro em ΔE2000 ([script](../research/experiments/adaptacao_cromatica.py), [resultado](../research/findings/adaptacao-cromatica.json), colour-science 0.4.7):

| Cena | Ganhos RGB (v2) média / máx | Von Kries | Bradford (v5) média / máx | CAT02 | CAT16 |
|---|---|---|---|---|---|
| 2.700 K | 8,16 / 31,4 | 4,50 / 9,6 | **2,23 / 5,1** | 2,63 / 5,9 | 3,53 / 7,2 |
| 3.200 K | 4,49 / 18,7 | 3,37 / 6,9 | **1,65 / 3,7** | 1,92 / 4,3 | 2,59 / 5,3 |
| 4.300 K | 1,58 / 5,3 | 1,74 / 3,2 | **0,84 / 1,8** | 0,94 / 2,2 | 1,29 / 2,8 |
| 5.600 K | 0,63 / 1,7 | 0,63 / 1,2 | **0,32 / 0,7** | 0,34 / 0,7 | 0,47 / 1,0 |
| 8.000 K | 0,52 / 1,5 | 0,59 / 1,5 | **0,53 / 1,2** | 0,60 / 1,3 | 0,53 / 1,2 |
| 10.000 K | 0,87 / 2,9 | 1,10 / 2,5 | **0,84 / 2,0** | 0,96 / 2,2 | 0,90 / 2,0 |

Ganhos por canal servem perto do D65 e falham sob tungstênio: 31 ΔE na pior cor a 2.700 K, contra 5,1 com Bradford. Por isso a v5 tem uma matriz em vez de converter temperatura em `white_balance`. O `white_balance` da v2 continua existindo, para ajustes finos e para receitas antigas.

## O que está comprovado

- Matriz igual à do colour-science 0.4.7: 3e-15 medido no Python; os testes Python e JavaScript exigem 1e-13. Krystek igual ao do colour-science a 1e-15; distância ao locus de Ohno (2013) até 1,1e-4 em uv.
- Painel = Python: vetores em ponto flutuante a 1e-12 e pixels de 8 bits idênticos (exemplo v5 incluído). Chromium 158: 31 de 31 verificações ([evidência](evidencias/f4-painel-temperatura-chromium.json)), inclusive temperatura pelo teclado com resultado exato e conta-gotas que neutraliza a média 5×5 a 1e-9.
- Testes: `tests/receita_v5/test_v5.py` (13), `dashboard/receita.test.js`, `dashboard/editor.test.js`.

## Limitações

- **Câmera colorimétrica.** O experimento supõe que a câmera vê como o observador padrão. Sensores reais não são, e o erro real é maior; só um teste com carta nas câmeras do projeto mede isso.
- **Adaptação completa.** Bradford sem fator de adaptação parcial (D = 1): o branco da cena vira branco puro. Manter um pouco do calor (adaptação incompleta) se faz hoje com temperatura menos extrema ou com o `white_balance`.
- **Um só método.** Só `bradford` é aceito; o campo `method` existe para acrescentar outros sem nova versão de esquema de operação.
- **Sem leitura de metadados.** O painel não lê a temperatura gravada pela câmera; ela é declarada ou escolhida com o conta-gotas.
