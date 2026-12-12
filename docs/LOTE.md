# Lote: aplicar uma receita a uma pasta (P5)

[Plano](PLANO.md) · [Arquitetura](ARQUITETURA.md) · [Espaços de cor](ESPACOS-DE-COR.md)

## Uso

```sh
python -m vangogh lote-plano examples/wheat.json fotos/ saida/ -o plano.json   # não grava imagens
python -m vangogh lote-aplicar plano.json                                       # só mostra as diferenças
python -m vangogh lote-aplicar plano.json --confirmar                           # grava em saida/
python -m vangogh lote-reverter saida/ --confirmar                              # apaga só o que o lote gravou
```

O plano lista cada PNG da origem (subpastas incluídas), com o hash do original e uma previsão por amostra de até 20.000 pixels: quantos códigos a imagem muda no máximo e em média, e quantos pixels recortam. Arquivos que não podem ser tratados aparecem como recusados, com o motivo.

## Garantias e como foram testadas

Testes em [test_lote.py](../tests/batch/test_lote.py).

| Garantia | Como funciona | Teste |
|---|---|---|
| Originais nunca mudam | Origem e destino não podem coincidir nem estar um dentro do outro; a origem só é lida | Bytes dos originais conferidos depois de aplicar, cancelar e reverter |
| Nunca sobrescreve | Destino existente é recusado no plano e vira conflito se aparecer depois | Arquivo do usuário continua igual |
| Original alterado depois do plano | O hash é conferido de novo antes de processar; diferença vira conflito | Item não é gravado |
| Cancelar não deixa arquivo parcial | Cada saída é escrita em `.nome.parcial-PID`, sincronizada e renomeada com `os.replace`; o temporário é apagado em qualquer saída | Interrupção entre itens e durante a gravação |
| Manifesto do lote | `vangogh-lote.json`, gravado também no cancelamento, com hash do plano, da receita, de cada original e de cada saída | Estado "cancelado" registra só os itens completos |
| Reversível | `lote-reverter` apaga só as saídas cujo hash ainda confere | Saída editada depois do lote é mantida |
| Mesmos pixels do motor e do painel | sRGB → RGB linear BT.709 → receita v1 → sRGB, arredondamento `floor(máx·v + 0,5)` | 8 bits igual a `vetores/pixels-srgb8.json` (6 receitas); 16 bits igual à cadeia exata |
| Alfa preservado | O canal alfa é copiado sem alteração | RGBA conferido |

## Formatos

PNG RGB ou RGBA de 8 e 16 bits, sem entrelaçamento, lido e gravado por um módulo próprio sem dependências ([png.py](../vangogh/png.py)). Conferido contra o FFmpeg com todos os filtros de linha. Cinza, paleta, entrelaçado, JPEG, TIFF e formatos de câmera são recusados ou ignorados.

O sinal é tratado como sRGB. Um PNG com perfil ICC, ou com gAMA diferente de 1/2,2 sem chunk sRGB, é recusado, para não converter em silêncio. A saída declara sRGB.

## Desempenho

[lote.py](../research/benchmarks/lote.py), 1920 × 1080, receita Sol de trigo, Python 3.13 ([resultado](../research/findings/lote-python-2026-12-12-linux.json)):

| Caso | Python puro | NumPy 2.5 (opcional) | Ganho | Bytes iguais |
|---|---:|---:|---:|---|
| 8 bits, ruído (1,95 milhão de cores) | 18,8 s | 0,61 s | 31× | sim |
| 8 bits, gradiente (120 mil cores) | 1,8 s | 0,46 s | 3,9× | sim |
| 16 bits, ruído | 25,1 s | 1,0 s | 25× | sim |
| 16 bits, gradiente | 25,1 s | 1,35 s | 19× | sim |

Os tempos incluem a gravação do PNG e excluem a leitura. Em Python puro, um cache por cor torna fotos com cores repetidas mais rápidas. Com NumPy instalado, o lote usa o caminho vetorizado sempre que a receita permite a tabela por canal (D19), e os bytes de saída são idênticos aos do Python puro em todos os testes. Sem NumPy, nada muda além do tempo.

## Limites

- **Leitura lenta em Python puro.** A remoção dos filtros do PNG é feita byte a byte e não entrou no benchmark.
- **Formatos.** Sem JPEG, TIFF ou RAW, que exigiriam dependências ou decodificadores próprios.
- **Agrupamento.** Não há agrupamento por câmera ou iluminação: os PNG sintéticos não têm metadados para testar. Entra quando houver um conjunto real autorizado.
- **Sem retomada.** Um lote cancelado não é retomado automaticamente; basta gerar um plano novo, porque as saídas existentes viram recusas.
- **Exceções e camadas.** Exceções por item e as camadas da pilha (item, visual, exceção) ainda não entram no lote: hoje é uma receita para todos os itens.
