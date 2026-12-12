# Receita de cor v1 · `vangogh.recipe/1`

[Arquitetura](ARQUITETURA.md) · [Plano](PLANO.md) · [Retomada](RETOMADA.md)

Contrato portátil de um tratamento global. Implementação de referência em [vangogh/receita.py](../vangogh/receita.py). Leitor do painel em [dashboard/receita.js](../dashboard/receita.js). Ambos passam pelos mesmos [vetores](../vetores/receita-v1.json) e pela mesma [lista de recusas](../vetores/receitas-invalidas.json).

## O que a receita é e o que ela não é

A receita guarda operações globais ordenadas, seus parâmetros, a intensidade e a proveniência. Não guarda imagem, caminho de arquivo, vínculo com um item do lote, relatório de erro, máscara, keyframe nem manifesto de LUT. Esses dados têm donos próprios (item, lote, manifesto de P3) e não alteram o hash da receita.

## Exemplo: Sol de trigo

```json
{
  "domain": {
    "input":  {"model": "rgb", "primaries": "bt709", "transfer": "linear", "white": "d65"},
    "output": {"model": "rgb", "primaries": "bt709", "transfer": "linear", "white": "d65"}
  },
  "id": "sol-de-trigo",
  "intensity": 1.0,
  "name": "Sol de trigo",
  "operations": [
    {"enabled": true, "op": "contrast", "pivot": 0.18, "power": 1.12},
    {"enabled": true, "ev": -0.45, "op": "exposure"},
    {"amount": 0.97, "enabled": true, "op": "saturation"}
  ],
  "provenance": {"generator": "vangogh 0.1.0"},
  "revision": 1,
  "schema": "vangogh.recipe/1"
}
```

Arquivos completos: [identity.json](../examples/identity.json), [wheat.json](../examples/wheat.json), [piloto-alvo.json](../examples/piloto-alvo.json) e o [preview/0 do painel](../examples/preview0-sol-de-trigo.json).

**Sol de trigo** usa os valores do painel: −0,45 EV, contraste 1,12, saturação **0,97**. O alvo sintético do piloto e da LUT 33³ dos ensaios do Kdenlive usa saturação **0,78**. São receitas diferentes e ficam em arquivos separados. O painel recalibrou o visual depois de medir 35,95% de pixels fora da faixa ([DASHBOARD.md](DASHBOARD.md)).

## Campos

| Campo | Regra |
|---|---|
| `schema` | Exatamente `vangogh.recipe/1`. Outra versão `vangogh.recipe/N` é recusada como não suportada. `vangogh.preview/0` é recusado pelo leitor e exige migração explícita. |
| `id` | 1 a 64 caracteres `a-z`, `0-9` e `-`, iniciando por letra ou dígito. |
| `name` | Texto de 1 a 120 caracteres, sem espaços nas pontas. |
| `revision` | Inteiro ≥ 1. `1.0` é aceito como `1` porque leitores JSON não distinguem os dois. |
| `domain.input`, `domain.output` | Exatamente `{"model":"rgb","primaries":"bt709","white":"d65","transfer":"linear"}`. Qualquer outro valor é recusado em v1. |
| `operations` | Lista ordenada. Cada tipo aparece no máximo uma vez. Lista vazia é a identidade. |
| `intensity` | Opcional, padrão 1. Faixa [0, 1]. |
| `provenance` | Opcional. `generator` (1 a 80 caracteres `A-Za-z0-9 ._+-`, sem caminhos) e `migrated_from` (`vangogh.preview/0`). |

Campos desconhecidos são recusados em todos os níveis. Números precisam ser finitos. `NaN`, `Infinity`, números que estouram para infinito e chaves duplicadas são recusados no próprio JSON. Booleanos não valem como números. O leitor relata todos os erros encontrados, cada um com o caminho do campo.

## Operações

Todas em RGB linear, ponto flutuante de 64 bits, sem recorte.

| `op` | Parâmetros e faixa | Fórmula por canal `c` |
|---|---|---|
| `contrast` | `power` ∈ [0,001; 4], `pivot` ∈ [0,001; 1] | `pivot × (c / pivot)^power`. Para `c < 0`, extensão ímpar: `−f(−c)`. |
| `exposure` | `ev` ∈ [−10; 10] | `c × 2^ev` |
| `saturation` | `amount` ∈ [0; 4] | `y + amount × (c − y)`, `y = 0,2126 R + 0,7152 G + 0,0722 B` |

Cada operação aceita `enabled` (padrão `true`). Desligar equivale a remover, testado em [test_motor.py](../test_motor.py).

A ordem é a da lista e importa. Contraste → exposição dá `2^ev × pivot × (c/pivot)^p`. Exposição → contraste dá `2^(ev·p) × pivot × (c/pivot)^p`. O teste `test_exposicao_e_contraste_nao_comutam_conforme_formula` confere os dois resultados. O piloto e o painel sempre usaram contraste → exposição → saturação.

## Intensidade

`saída = origem + intensidade × (receita(origem) − origem)`, em luz linear. Zero devolve a origem bit a bit e um devolve o resultado completo bit a bit. A função sempre parte da origem. Reaplicar sobre o resultado acumula, e o teste `test_reaplicar_a_partir_da_origem_nao_acumula` documenta isso para que lote e interface guardem a revisão inicial do item.

## Forma canônica e hash

`canonico()` gera JSON UTF-8 com chaves ordenadas, sem espaços, números como `float` no `repr` mais curto do Python, `-0.0` normalizado para `0.0`, `enabled` e `intensity` explícitos. `hash_receita()` devolve `sha256:` mais o hexadecimal desses bytes. O hash não muda com indentação, ordem das chaves ou omissão de campos com padrão. Muda com qualquer diferença de parâmetro, inclusive de 1 ulp.

O hash de referência é o do Python. O leitor JavaScript valida e serializa com o mesmo conteúdo, mas ainda não calcula o hash. A formatação de números do JavaScript difere da do Python (`1` versus `1.0`).

## Migração de `vangogh.preview/0`

O painel antigo gravava `{schema, domain:"linear-srgb", pivot, ev, contrast, saturation}`. `migrar_preview0()` (Python) e `migratePreview0()` (painel) produzem `contrast(power=contrast, pivot) → exposure(ev) → saturation(amount=saturation)` e registram `provenance.migrated_from`. Os pixels coincidem com o Sol de trigo v1 bit a bit. Domínio diferente de `linear-srgb`, campos extras, ausentes ou valores inválidos são recusados.

```sh
python -m vangogh migrar examples/preview0-sol-de-trigo.json --id sol-de-trigo --nome "Sol de trigo" -o sol.json
python -m vangogh validar sol.json
python -m vangogh aplicar sol.json 0.18 0.18 0.18 1 0 0
```

## Restrições de v1 e evolução

- Um domínio só. Transferências de vídeo, faixa limitada, matriz YCbCr e profundidade ficam para o manifesto de P3 e para os adaptadores. A receita não deve ser ampliada para acomodar um editor.
- Cada operação uma vez. Repetições exigem nova versão do esquema e uma justificativa medida.
- Nenhuma operação local, temporal ou de setor. O ajuste de um setor continua experimental em [vangogh/ajuste.py](../vangogh/ajuste.py).
- Uma v2 precisa de um migrador explícito v1 → v2 e de vetores próprios. O leitor v1 continua recusando versões que não conhece.
