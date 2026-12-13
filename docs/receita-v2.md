# Receita de cor v2 · `vangogh.recipe/2` (F4, primeira parte)

[Receita v1](receita-v1.md) · [Clonar look](CLONAR.md) · [Arquitetura](ARQUITETURA.md) · [Plano](PLANO.md)

A v2 mantém o contrato da v1: o mesmo domínio (RGB linear BT.709 D65), o mesmo leitor estrito, a mesma forma canônica e o mesmo hash. Ela acrescenta duas operações. O leitor do Python aceita v1 e v2. O painel (`dashboard/receita.js`) continua só na v1 e recusa a v2 como versão desconhecida.

## Operações

| `op` | Parâmetros | Faixa | Efeito em luz linear |
|---|---|---|---|
| `contrast`, `exposure`, `saturation` | os da v1 | os da v1 | idênticos à v1, bit a bit |
| `white_balance` | `gains: [R, G, B]` | 0,25 a 4 | `c · ganho`, por canal (von Kries no RGB de trabalho) |
| `cdl` | `slope`, `offset`, `power: [R, G, B]` | slope 0 a 8; offset −1 a 1; power 0,1 a 4 | ASC CDL sem recorte: `x' = c·slope + offset`; `x'^power` se `x' > 0`, senão `x'` |

- Cada operação aparece no máximo uma vez e a ordem da lista é a ordem de aplicação.
- A ordem faz parte do hash: `[cdl, white_balance]` e `[white_balance, cdl]` são receitas diferentes.
- Um ASC CDL completo (SOP + saturação) é `cdl` seguido de `saturation`. A saturação da ASC usa os mesmos pesos Rec.709 da v1.

```json
{"op": "white_balance", "gains": [1.08, 1.0, 0.9]}
{"op": "cdl", "slope": [1.02, 1.0, 0.97], "offset": [0.002, 0.0, -0.002], "power": [0.97, 1.0, 1.04]}
```

Exemplo completo: [examples/v2-balanco-cdl.json](../examples/v2-balanco-cdl.json).

## Migração

`python -m vangogh migrar-v2 receita-v1.json -o receita-v2.json`.

- A migração troca o esquema e registra `provenance.migrated_from = "vangogh.recipe/1"`. As operações não mudam.
- O efeito é idêntico bit a bit; o teste confere 200 cores por receita de exemplo.
- O hash muda, porque o esquema faz parte dele.

## O que está comprovado

Testes: `tests/receita_v2/test_v2.py` e os novos testes de balanço em `tests/clonar/test_clonar.py`.

- **CDL contra OpenColorIO 2.6:** `CDLTransform` com estilo `CDL_NO_CLAMP` e saturação 0,85, em 2.000 cores de 0 a 1,5. Diferença máxima abaixo de 2e-5; o OCIO calcula em float32.
- **Negativos:** passam lineares no CDL, sem número complexo, como no OCIO sem recorte.
- **LUT:** a exportação funciona sem mudança, e o manifesto traz `recipe.schema = vangogh.recipe/2`. Em 65³, a LUT fica a menos de 2 códigos de 10 bits da fórmula, longe do recorte. Em 33³, o pior caso é 8 códigos, em cores escuras saturadas.
- **Clonar look com balanço de branco** (`clonar --balanco`): quando a v1 não basta, o modo pares tenta a v2 com ganhos de R e B (o G fica em 1, porque a exposição cuida do nível), antes do contraste.

| Look | Erro de validação da v1 (p95) | Erro de validação da v2 (p95) | Parâmetros |
|---|---|---|---|
| Ganhos 1,12 e 0,88 antes do grading (modelo v2) | recusada | ≈ 0 | recuperados a menos de 1e-5 |
| Ganhos 1,12 e 0,88 depois do grading (fora do modelo) | 38,6 códigos | 1,9 códigos, aceita | ganhos 1,120 e 0,879; ev 0,197 |

## Limitações

- **Sem curvas e sem lift/gamma/gain separados.** O CDL cobre lift (`offset`), gain (`slope`) e gamma (`power`) em luz linear. Curvas por pontos ficam para a próxima parte da F4.
- **CDL em luz linear.** Editores costumam aplicar CDL no sinal deles (log ou tela). Um `.cdl` de editor não pode ser importado como está; a conversão exige saber o espaço do editor.
- **Sem temperatura e tint.** O balanço é por ganhos; a conversão de Kelvin e tint para ganhos fica para a interface.
- **Painel só na v1.** O painel ainda não lê nem edita a v2. Falta a paridade Python/JavaScript.
- **Modo só referência.** O clonar só referência continua estimando só a v1.
