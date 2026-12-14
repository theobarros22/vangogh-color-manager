# Receita de cor v4 · `vangogh.recipe/4` (F4, terceira parte: secundárias)

[Receita v3](receita-v3.md) · [Receita v2](receita-v2.md) · [Painel](DASHBOARD.md) · [Arquitetura](ARQUITETURA.md)

A v4 é a v3 mais uma operação: `secondary`, a correção secundária com chave (qualificador). Ela isola uma faixa de cor por matiz, saturação e luma e corrige só dentro dela. O contrato é o mesmo das versões anteriores: domínio linear BT.709 D65, leitor estrito, forma canônica e hash. O Python e o painel leem de v1 a v4.

A chave é adaptada do HSL Secondary do FilmCraft (MIT, [avisos](../THIRD_PARTY_NOTICES.md)). As diferenças estão abaixo.

## Operação

```json
{"op": "secondary", "layers": [
  {"hue": 0.68, "hue_width": 0.12, "sat_min": 0.15, "luma_min": 0.3, "luma_max": 1.0, "softness": 0.06,
   "hue_shift": 0.01, "sat_gain": 1.15, "luma_offset": -0.04, "gains": [0.97, 1.0, 1.04]}
]}
```

| Campo | Faixa | Significado |
|---|---|---|
| `hue` | 0 a <1 volta | Centro da chave de matiz. A escala é a da v3: vermelho 0, amarelo 0,20, verde 0,35, ciano 0,50, azul 0,70, magenta 0,85 |
| `hue_width` | 0 a 1 | Largura total da faixa de matiz. Com 1, a chave ignora o matiz e vale para cinzas também |
| `sat_min` | 0 a 1 | Saturação mínima, (máx − mín)/máx do sinal. Com 0, não há limite |
| `luma_min`, `luma_max` | 0 a 1 | Faixa de luma Y' do sinal. Nas pontas (0 e 1), o limite é desligado |
| `softness` | 0,001 a 0,5 | Largura da rampa de cada limite |
| `hue_shift` | −0,5 a 0,5 volta | Giro de matiz dentro da chave |
| `sat_gain` | 0 a 4 | Ganho de croma dentro da chave |
| `luma_offset` | −0,5 a 0,5 | Soma à luma dentro da chave |
| `gains` | 0,25 a 4 por canal | Ganhos R', G', B' no sinal dentro da chave (puxar para quente ou frio) |

- De 1 a 8 camadas, todos os campos obrigatórios. As camadas são aplicadas **em sequência**: cada uma recorta a sua chave na saída da anterior. A ordem faz parte do hash.
- O sinal é o mesmo das curvas da v3, `c^(1/2,4)`. A saída é `v + chave · (v corrigido − v)`, sem recorte.
- `luma_min > luma_max` é recusado.

Exemplo: [examples/v4-secundaria.json](../examples/v4-secundaria.json), com curvas e duas camadas (céu mais fundo, verdes contidos). Migração: `python -m vangogh migrar-v4`.

## Diferenças em relação ao FilmCraft

- **Matiz e luma do Y'CbCr, não do HSL.** Giro de matiz e ganho de croma preservam Y' exatamente (teste em 300 cores a 1e-12).
- **Cinzas ficam fora de uma chave de matiz.** No HSL do FilmCraft, o cinza tem matiz 0 (vermelho) e entra numa chave de vermelho com saturação mínima 0. Aqui o peso de matiz cresce com o raio de croma até 0,025.
- **A chave não tem refino espacial** (Denoise e Blur do FilmCraft). Esses filtros olham os pixels vizinhos e não cabem numa LUT 3D. A receita só guarda operações por pixel, e o refino fica para o render de quadros, quando houver.
- **Não há modo "mostrar máscara"** ainda. Ele é de interface e entra no editor de secundárias.

## LUT

A borda da chave é estreita, então a LUT erra mais aqui do que nas operações globais. O manifesto mede esse erro (`transform.fidelity`, v3). No exemplo, a 65³ o p99 fica abaixo de 4 códigos de 10 bits e menor do que a 33³ (teste). Para secundárias, use 65³.

## Painel

O núcleo do painel (`dashboard/receita.js` e `cor.js`, sem interface) lê, valida, calcula o hash e aplica v1 a v4, com a mesma matemática do Python. Esse núcleo é a peça que o executável e os futuros plugins reaproveitam.

- **Paridade:** hash idêntico ao do Python para os exemplos v2 a v4 ([canonicos.json](../vetores/canonicos.json)). Valores em ponto flutuante a 1e-12 em 205 cores com negativos e superbrancos ([receitas-v2-v4.json](../vetores/receitas-v2-v4.json)). Pixels sRGB de 8 bits idênticos ao Python nos dois caminhos de renderização: 0 de 23.040 canais diferentes.
- **Abrir receita v2 a v4:** a imagem é desenhada exatamente como a receita manda, e os controles ficam travados com a lista de operações. "Baixar" devolve a mesma receita (mesmo hash). Desfazer, refazer e Zerar entram e saem desse modo. Ensaio no Chromium: [f4-painel-v4-chromium.json](evidencias/f4-painel-v4-chromium.json), 19 de 19 verificações.
- **Caminho rápido por canal:** balanço, CDL e curvas por canal têm uma tabela por canal. Antes havia uma tabela só, o que estaria errado para essas operações. Curvas de matiz e secundárias misturam canais e vão pelo caminho por pixel.

## Correção no lote (bug na main)

O caminho rápido do lote em Python (`vangogh/lote.py`) usava uma tabela só, a do canal R, para os três canais. Com uma receita v2 com balanço de branco, o lote gravava cor errada. Medido na main com `examples/v2-balanco-cdl.json`, no pixel (200, 120, 60): o lote dava (206, 131, 78), e o certo é (206, 122, 65). Agora são três tabelas, e só para operações por canal. Os testes do lote passam a cobrir receitas v2 a v4 pelos vetores do painel.

## Limitações

- **O painel ainda não edita v2 a v4.** Ele só visualiza. Editores de curvas, rodas e secundárias são o próximo passo da interface.
- **O caminho por pixel do painel é lento.** Leva de 0,6 a 0,9 s por quadro de 960 × 540 em JavaScript puro, contra 0,09 s no caminho por tabela. Para edição ao vivo, a prévia precisa de GPU (WebGL) ou de LUT 3D no navegador. A medição exata continua no caminho por pixel.
- **Sem refino espacial da chave** e sem máscara de visualização.
- **O clonar não estima secundárias.**
