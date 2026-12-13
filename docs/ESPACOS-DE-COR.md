# Espaços de cor: o que é suportado e como foi validado

[Arquitetura](ARQUITETURA.md) · [LUT nos consumidores](benchmarks/LUT.md) · [Precisão](benchmarks/PRECISAO.md)

A receita v1 continua operando num único espaço de trabalho: RGB linear com primárias BT.709 e branco D65. Os espaços abaixo descrevem **o sinal que entra e sai** de um consumidor (editor, arquivo, monitor). A conversão fica fora da receita, em [vangogh/espacos.py](../vangogh/espacos.py), e entra na LUT exportada quando o consumidor trabalha com sinal codificado.

## Espaços com suporte validado

| Nome | Primárias | Branco | Transferência (sinal → luz) | Referência OCIO (studio-config) |
|---|---|---|---|---|
| `linear-bt709` | BT.709 | D65 | linear | Linear Rec.709 (sRGB) |
| `srgb` | BT.709 | D65 | sRGB, IEC 61966-2-1 | sRGB Encoded Rec.709 (sRGB) |
| `rec709` | BT.709 | D65 | inversa da OETF BT.709 (cena) | Camera Rec.709 |
| `rec709-bt1886` | BT.709 | D65 | EOTF BT.1886 com Lb = 0 (potência 2,4) | Gamma 2.4 Encoded Rec.709 |
| `linear-bt2020` | BT.2020 | D65 | linear | Linear Rec.2020 |
| `linear-p3d65` | P3 | D65 | linear | Linear P3-D65 |
| `display-p3` | P3 | D65 | sRGB | sRGB Encoded P3-D65 |

Todo o sinal é RGB normalizado de faixa total. Faixa limitada e matrizes Y'CbCr ficam com o consumidor e estão modeladas em [precisao.py](../vangogh/precisao.py).

## Evidência

Testes em [test_espacos.py](../tests/color_spaces/test_espacos.py).

1. **Tabelas publicadas, 4 casas, tolerância 5e-5.** Matriz sRGB → XYZ (IEC 61966-2-1), P3-D65 → XYZ (SMPTE EG 432-1), BT.709 → BT.2020 (ITU-R BT.2087) e BT.2020 → BT.709 (ITU-R BT.2407). A linha Y das matrizes coincide com os pesos de luma do motor (BT.709) e da tabela 4 do BT.2020. As matrizes são derivadas das coordenadas xy, não copiadas.
2. **zimg (FFmpeg `zscale`), float32 nos dois lados.** BT.709 → BT.2020 e → P3 linear: até 1e-7. sRGB → linear: 4,9e-6 e `rec709-bt1886` → linear: 2,6e-7 numa máquina; 3,4e-5 e 3,6e-5 no runner do GitHub. As primárias batem igual nos dois, então a variação vem das potências do zimg, que dependem da CPU (hipótese, não isolada). Tolerância do teste: 1e-4, abaixo de meio código de 12 bits. Roda no CI.
3. **OpenColorIO 2.5+, config de estúdio embutida.** Todos os sete espaços dentro de 3e-5, exceto `rec709` (2,5e-4, ver abaixo). Opcional: `pip install opencolorio`.
4. **Invariantes.** Branco (1, 1, 1) preservado em todas as 49 combinações; ida e volta abaixo de 1e-12; transferências monotônicas e com extensão ímpar para cores fora da gama.

## Achados que mudam decisões

- **"709" não quer dizer a mesma coisa em todo lugar.** No `zscale`, `transfer=709` lineariza pela EOTF BT.1886 (potência 2,4), não pela inversa da OETF. A diferença chega a 0,072 em luz linear. Por isso existem dois nomes (`rec709` e `rec709-bt1886`) e nenhum chamado só "709". Um teste fixa esse comportamento do zimg para detectar mudança.
- **Degrau da OETF BT.709.** Com as constantes publicadas (1,099 e 0,018), a curva salta 2,48e-4 em L = 0,018. O OCIO usa a versão contínua e por isso difere de `rec709` em até 2,5e-4 perto desse ponto. Fica abaixo de meio código de 10 bits (4,9e-4). Mantivemos as constantes publicadas.
- **Brancos diferentes são recusados.** Converter D65 ↔ D60 ou DCI exige adaptação cromática (Bradford, CAT02), uma decisão de aparência que ainda não foi tomada. Isso exclui por enquanto ACES (AP0/AP1, D60) e DCI-P3 com branco DCI.

## Log de câmera

Sete espaços de câmera (ARRI LogC3/LogC4, Sony S-Log3 com S-Gamut3 e S-Gamut3.Cine, Panasonic V-Log, RED Log3G10, DaVinci Intermediate) entram só como sinal de entrada. Curvas, gamas, validação e a política de altas luzes estão em [LOG.md](LOG.md).

## Ainda não suportado

PQ e HLG (HDR), ACES, adaptação cromática, gama 2,6 de cinema e perfis ICC. Cada um entra só com a mesma evidência: tabela publicada, conversor independente e teste.
