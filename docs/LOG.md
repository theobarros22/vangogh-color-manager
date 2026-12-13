# Log de câmera (F3)

[Plano](PLANO.md) · [Espaços de cor](ESPACOS-DE-COR.md) · [Vídeo](VIDEO.md) · [Clonar look](CLONAR.md) · [Câmeras iniciais](CAMERAS.md)

O VanGogh lê material de câmera em log e o leva para Rec.709 numa única LUT. A LUT inclui a decodificação do log, a troca de gama para BT.709, a receita e a codificação de tela. Log só entra no pipeline: a saída é sempre um sinal de tela (`rec709-bt1886` ou `srgb`).

## Espaços suportados

| Nome | Curva | Gama | Fonte | Validação |
|---|---|---|---|---|
| `arri-logc3-awg3` | ARRI LogC3, EI 800 | ARRI Wide Gamut 3 | ARRI, *ALEXA LogC Curve – Usage in VFX* | Cinza 18 % = 0,391007; matriz RGB→XYZ da ARRI (≤ 5e-7); OCIO |
| `arri-logc4-awg4` | ARRI LogC4 | ARRI Wide Gamut 4 | ARRI, *LogC4 Logarithmic Color Space Specification* | Cinza 0,278396; matriz da ARRI (exata); OCIO |
| `sony-slog3-sgamut3` | Sony S-Log3 | S-Gamut3 | Sony, *Technical Summary for S-Gamut3.Cine/S-Log3 and S-Gamut3/S-Log3* | Cinza 420/1023; matriz da Sony (≤ 5e-11); OCIO |
| `sony-slog3-sgamut3cine` | Sony S-Log3 | S-Gamut3.Cine | idem | idem |
| `panasonic-vlog-vgamut` | Panasonic V-Log | V-Gamut | Panasonic, *VARICAM V-Log/V-Gamut* | Cinza 0,423311; OCIO (matriz exata) |
| `red-log3g10-rwg` | RED Log3G10 | REDWideGamutRGB | RED, *White Paper on REDWideGamutRGB and Log3G10* | Cinza 1/3; OCIO (matriz exata) |
| `davinci-intermediate-dwg` | DaVinci Intermediate | DaVinci Wide Gamut | Blackmagic, *DaVinci Wide Gamut Intermediate* | Cinza 0,336043; matriz da Blackmagic (≤ 5e-9); OCIO |

Todas as gamas têm branco D65. As matrizes são derivadas das primárias publicadas e conferidas contra as matrizes RGB→XYZ publicadas pelos fabricantes. As curvas batem com o OpenColorIO 2.6 com erro relativo de até 2e-5, que é o limite do float32 dele.

**Diferença de 0,007 contra o OCIO nas gamas ARRI, Sony e Blackmagic.** O OCIO passa por ACES2065-1. Esses fabricantes publicaram as matrizes para ACES com CAT02, e o OCIO volta para D65 com Bradford. A ida e a volta, portanto, não se anulam. V-Gamut e REDWideGamut usam Bradford e batem exato (1e-6). As nossas matrizes batem com as dos próprios fabricantes, por isso seguimos os fabricantes.

## Como usar

O FFmpeg não tem etiqueta para log de câmera: o espaço precisa ser declarado. A faixa e a matriz vêm do arquivo (ProRes e XAVC costumam ser faixa limitada, matriz BT.709).

```sh
python -m vangogh exportar-lut look.json -n 65 --politica suave --entrada arri-logc3-awg3 --saida rec709-bt1886 -o luts/
python -m vangogh video-aplicar camera.mov graduado.mov luts/look-r1-65-arri-logc3-awg3-para-rec709-bt1886.manifest.json --espaco arri-logc3-awg3
```

Se a LUT foi feita para outro log, ou se o vídeo não declara o espaço, o comando recusa e diz o que exportar.

## Altas luzes: `recortar` ou `suave`

Um log de câmera guarda de 6 a 9 stops acima do cinza; o Rec.709 termina no branco. Há duas políticas para o que passa do branco:

- `recortar` (padrão): corta em 1,0 de luz linear de tela. A imagem não muda abaixo do branco. Na grade da LUT, porém, o corte vira uma quina, e a interpolação erra perto dela.
- `suave`: aplica um ombro por canal em luz linear de tela. Até 0,6 nada muda; acima disso, `0,6 + 0,4·tanh((x − 0,6)/0,4)`. A curva é contínua com a derivada, monotônica e tende ao branco sem bater nele. **Muda a imagem**: escurece levemente as altas luzes e as dessatura perto do branco, como fazem as transformações de tela de câmera. É uma escolha de look, declarada no manifesto (`out_of_domain`).

Erro medido no FFmpeg (lut3d tetraédrica, 10 bits, 4:4:4), em códigos de 10 bits, contra a cadeia exata em Python. Cena de −4 a +6 stops, Sol de trigo:

| Log | Política, grade | p50 | p95 | p99 | máximo |
|---|---|---|---|---|---|
| LogC3 | recortar, 33³ | 0,6 | 14,3 | 27,9 | 34,8 |
| LogC3 | recortar, 65³ | 0,4 | 1,4 | 10,4 | 17,9 |
| LogC3 | suave, 33³ | 0,8 | 7,1 | 12,9 | 19,9 |
| LogC3 | suave, 65³ | 0,5 | 1,9 | 3,3 | 7,0 |
| S-Log3 | suave, 65³ | 0,5 | 1,8 | 3,2 | 5,9 |
| V-Log | recortar, 33³ | 0,7 | 17,8 | 31,7 | 62,3 |
| V-Log | suave, 65³ | 0,5 | 2,2 | 4,5 | 10,9 |

Por faixa de exposição (LogC3, 33³), o erro fica entre 1 e 4,4 códigos até +1 stop acima do cinza. Ele dispara de +2 a +4 stops, onde a cena cruza o branco: 38 códigos com `recortar` e 23 com `suave`.

**Recomendação para log:** 65³ com `suave`. O p99 fica entre 3 e 4,5 códigos, perto do ruído dos codecs de entrega ([VIDEO.md](VIDEO.md)). A geração leva 3,6 s em Python puro (33³: 0,4 s).

## Limitações

- Só o branco D65. Canon Cinema Gamut (o OCIO usa uma variante D55), Apple Log e BMD Film Gen5 ainda não entram.
- O ombro é um só, fixo. Transformações de tela de fabricante (ARRI K1S1, LUTs oficiais da Sony) e o ACES Output Transform não estão implementados e não são imitados.
- O log é tratado como sinal de faixa total depois da decodificação Y'CbCr. Material gravado em faixa total ("data levels") precisa de `--faixa full`.
- Clonar look (F2) com antes em log e depois em Rec.709 ainda não está implementado: os dois lados precisam estar no mesmo espaço.
- Testado com material sintético gerado pelas fórmulas. Ainda não foi medido com arquivos reais de câmera.
- HDR (PQ/HLG) e saída BT.2020 continuam fora.
