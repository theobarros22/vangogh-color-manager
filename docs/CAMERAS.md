# Câmeras iniciais: ciência de cor e captura para o VanGogh

[Log de câmera](LOG.md) · [Espaços de cor](ESPACOS-DE-COR.md) · [Vídeo](VIDEO.md) · [Plano](PLANO.md)

Estudo de 13/12/2026 para as quatro câmeras com que o projeto começa: **DJI Osmo Pocket 4, Sony A7 III, Sony A7 IV e Sony ZV-E10**. Fontes primárias no fim. Onde a fonte primária não confirma um dado, o texto diz isso.

## Resumo

| Câmera | Melhor gravação para grading | Bits e croma | O motor já lê? | Veredito |
|---|---|---|---|---|
| A7 IV | S-Log3 + S-Gamut3.Cine (PP8), XAVC S-I 4K ou XAVC S 4K 4:2:2 10 bits | 10 bits 4:2:2 | **Sim**: `sony-slog3-sgamut3cine` | Câmera principal. Pronta hoje. |
| Osmo Pocket 4 | D-Log 10 bits, H.265, taxa máxima (180 Mbps) | 10 bits (croma não publicado) | **Não**: falta DJI D-Log/D-Gamut | Boa fonte, mas a curva da Pocket 4 não tem documento público. Validar contra a LUT oficial antes de confiar. |
| A7 III | S-Log2 + S-Gamut (PP7) ou S-Log3 (PP8), XAVC S 4K 100 Mbps | **8 bits 4:2:0** | S-Log3 sim; **S-Log2 não** | Limitada pelos 8 bits. Grading leve; nada de empurrar contraste. |
| ZV-E10 | Igual à A7 III | **8 bits 4:2:0** | S-Log3 sim; **S-Log2 não** | Mesma limitação, sensor APS-C menor e mais ruído. Câmera B/C. |

A conclusão que importa: **só a A7 IV e a Pocket 4 gravam 10 bits**. A A7 III e a ZV-E10 gravam 8 bits internamente. Isso limita quanto grading o material aguenta, e nenhum software recupera o que a câmera não gravou.

## Por que 8 bits em log é o problema central

Script: [`research/codigos_por_stop.py`](research/codigos_por_stop.py). Ele calcula quantos códigos de 8 bits cada curva gasta por stop de exposição (faixa limitada, como grava a câmera):

| Curva | −4 stops | −2 | cinza 18 % | +2 | +4 | Cinza (código 10 bits) |
|---|---|---|---|---|---|---|
| S-Log3 | 11,2 | 16,0 | **18,6** | 19,3 | 19,6 | 420 |
| S-Log2 | 5,5 | 13,8 | **22,4** | 26,6 | 28,0 | 347 |
| DJI D-Log (white paper X9) | 10,0 | 15,8 | **18,6** | 19,4 | 19,6 | 408 |
| Rec.709 (perfil comum) | 7,8 | 18,6 | **34,7** | 62,9 | corta | 422 |

Leitura:

- Em 8 bits, o S-Log3 tem **cerca de 19 códigos por stop nos meios-tons**, metade do Rec.709 no cinza. Um grading típico de log para Rec.709 estica o contraste cerca de 1,8 vez nessa região, e cada código de entrada vira um degrau de ~2 códigos na saída. Em céu, parede lisa e pele, isso é **banding visível**. Em 10 bits são ~75 códigos por stop e o problema some.
- O S-Log2 gasta **mais códigos nos meios-tons e altas luzes** (22 a 28) e **menos nas sombras** (5,5 a −4 stops). Em 8 bits, isso é o trade-off certo para a maioria das cenas: as sombras do log em 8 bits são ruído de qualquer forma. É por isso que o S-Log2 faz falta no motor (lacuna 1).
- O S-Log3 foi desenhado para 10 bits ou mais. Sony coloca o cinza em 420/1023 (41 % IRE) e reserva quase 8 stops acima dele, que um sensor de câmera fotográfica não usa por completo.
- Gravar em HDMI externo (A7 III e ZV-E10 saem 4:2:2 8 bits) melhora o croma e a compressão, **não a profundidade de bits**.

## Câmera por câmera

### Sony A7 IV (ILCE-7M4)

- **Perfis:** PP7 S-Log2, PP8 S-Log3 + S-Gamut3.Cine, PP9 S-Log3 + S-Gamut3, PP10 HLG2, PP11 S-Cinetone (Help Guide da Sony).
- **Codecs** (tabela oficial de Record Setting): XAVC S-I 4K intra 4:2:2 10 bits (240 Mbps em 24p, 300/250 em 30/25p, 600/500 em 60/50p); XAVC S 4K Long GOP com opção 4:2:2 10 bits (100 Mbps em 24p, 140 em 30/25p, 200 em 60/50p) ou 4:2:0 8 bits; XAVC HS (H.265) 4:2:2 ou 4:2:0 10 bits.
- **Gravação recomendada:**
  1. PP8: S-Log3 + **S-Gamut3.Cine**. A gama menor que S-Gamut3 concentra os códigos nas cores que a cena tem e é a que a Sony orienta para cinema.
  2. **XAVC S-I 4K 24p (240 Mbps, 4:2:2 10 bits)** quando houver cartão e espaço. Alternativa: XAVC S 4K 4:2:2 10 bits. Evitar todas as opções "4:2:0 8bit" da tabela.
  3. Exposição: o cinza "de manual" do S-Log3 é 41 % IRE. Na prática, expor **+1 a +1,7 stop** (cinza a ~48–55 % IRE) reduz o ruído das sombras ao custo de altas luzes; o motor desfaz isso na LUT. Usar Gamma Display Assist para enquadrar, zebras para as altas luzes.
  4. Balanço de branco fixo em Kelvin. Nunca automático entre planos de uma mesma cena.
- **No VanGogh:** `--entrada sony-slog3-sgamut3cine` (PR 8), LUT 65³ com `--politica suave`.
- **Não verificado aqui:** a ISO mínima exata em S-Log3 (a Sony diz só que "a faixa de ISO muda com a gama"; a prática corrente é ISO 800) e o recorte Super 35 em 4K 60p.

### Osmo Pocket 4

- **Fonte primária:** manual oficial v1.0 (04/2026) fala em "**D-Log 10 bit**" para grading e na opção Color Recovery para pré-visualizar. A página de especificações da DJI confirma **sensor de 1″, MP4 (HEVC), taxa máxima de 180 Mbps, ISO de vídeo 50–12800**. O firmware 01.03.14.04 (09/2026) adicionou D-Log em câmera lenta até 4K 240 fps e um modo "HDR 10-bit".
- **O que não se sabe por fonte primária:**
  - A DJI **não publicou** a curva e o gamut do D-Log da Pocket 4. Os guias de terceiros usam o par DJI D-Log + D-Gamut do Resolve, que vem do white paper da Zenmuse X7/X9. O próprio white paper da X9 diz que a curva mudou entre X7 e X9, então "D-Log" não é uma curva única na DJI.
  - A DJI nomeia o mesmo arquivo como "D-Log M to Rec.709 V2.0" no título da página e "D-Log to Rec.709 V2.0" na lista. Fontes de imprensa dizem que a Pocket 4 trocou D-Log M por D-Log; o manual confirma D-Log. A nomenclatura da própria DJI é inconsistente.
  - Croma (4:2:0 ou 4:2:2) e faixa (limitada ou total) não estão na especificação. Precisam ser lidos de um arquivo real com `ffprobe`.
- **Gravação recomendada:** D-Log 10 bits, taxa de bits alta, 4K 24/25p, ISO o mais baixo possível (o sensor de 1″ é o mais ruidoso do grupo depois da ZV-E10), ND em externa para manter o obturador em 180°. Nitidez e redução de ruído no mínimo, se o menu oferecer.
- **No VanGogh:** **não suportado ainda** (lacuna 2).

### Sony A7 III (ILCE-7M3)

- **Perfis:** PP7 S-Log2, PP8 S-Log3 + S-Gamut3.Cine, PP9 S-Log3 + S-Gamut3, PP10 HLG2. HLG1 reduz ruído com menos alcance; HLG3 o contrário (Help Guide).
- **Codecs:** XAVC S 4K a 100 ou 60 Mbps (24/25/30p), XAVC S HD até 100 Mbps em 120p, AVCHD. Não existe opção de 10 bits: H.264 **8 bits 4:2:0** interno.
- **Gravação recomendada:**
  1. **4K 24p a 100 Mbps** sempre, mesmo para entrega em HD: o downscale 4K→HD ganha precisão de croma e reduz o banding.
  2. Perfil:
     - **S-Log2 (PP7)** para cenas de alto contraste com céu e gradientes, assim que o motor ler S-Log2. Exposição +1 a +1,5 stop acima do cinza de manual (32 % IRE).
     - **S-Log3 (PP8)** já funciona hoje no motor, com exposição generosa (+1,5 a +2 stops) e grading sem esticar contraste.
     - Sem necessidade real de alcance dinâmico, um perfil não log (Cine/ITU709) tem mais códigos por stop no meio. Mas não tem curva publicada para o motor desfazer (lacuna 5).
  3. Evitar quedas de exposição na pós: levantar sombras em 8 bits revela ruído e blocos.
- **No VanGogh:** S-Log3 sim; S-Log2 não.

### Sony ZV-E10

- **Perfis:** idênticos à A7 III (PP7 S-Log2, PP8/PP9 S-Log3, PP10 HLG2). Em HLG, a cor fica limitada a BT.2020 ou 709 (Help Guide).
- **Codecs:** XAVC S 4K a 100 ou 60 Mbps, XAVC S HD até 100 Mbps. **8 bits 4:2:0** interno; HDMI 4:2:2 8 bits. 4K com leitura de todos os pixels (≈2,4× o necessário, segundo a Sony) e recorte leve em 4K 30p.
- **Gravação recomendada:** igual à A7 III, preferindo **4K 24/25p** (sem o recorte de 30p) e S-Log2 assim que suportado. Sensor APS-C: espere mais ruído que nas full frame a igual ISO, o que pesa contra log em pouca luz. Em interiores escuros, um perfil Rec.709 bem exposto pode render mais que S-Log em 8 bits. Isso deve ser medido com material real (proposta abaixo).
- **No VanGogh:** S-Log3 sim; S-Log2 não.

## Estado em 13/12 (depois das PRs 8 a 10)

| Lacuna | Situação |
|---|---|
| 1 · S-Log2 + S-Gamut | **Feito**: `sony-slog2-sgamut`, conferido com colour-science (curva idêntica até 1e-12; cinza 347/1023) |
| 2 · DJI D-Log + D-Gamut | **Curva X9 implementada** (`dji-dlog-dgamut`). Comparada com as LUTs oficiais "Osmo Pocket 4 D-Log to Rec.709" V1 e V2: o cinza do X9 (408) sai a +0,03 e −0,05 stop do esperado, e o D-Gamut é a gama que melhor explica as cores (2,4° contra 2,9° ou mais das outras). As LUTs da DJI têm curva de tom própria (contraste 0,87, resíduo em S de 0,12 stop), então o eixo neutro não separa D-Log de LogC3 ou S-Log3. **Compatível, não comprovado**: [dados V2](../research/findings/dlog-lut-oficial-pocket4-V2.0.json), [V1](../research/findings/dlog-lut-oficial-pocket4-V1.0.json) |
| 7 · Casamento entre câmeras | **Feito no sintético** (carta 6×4, matriz 3×3): [CASAR-CAMERAS.md](CASAR-CAMERAS.md) |
| 9 · Superbrancos | **Feito**: `--superbrancos` (LUT 0..1,1), [VIDEO.md](VIDEO.md#superbrancos-sony-rec709-e-similares) |
| Cadência 29,97/59,94 | **Feito**: [CADENCIA.md](CADENCIA.md) |

## Lacunas do motor (estado da PR 8)

| # | Lacuna | Câmeras afetadas | Fonte pública? | Esforço | Prioridade |
|---|---|---|---|---|---|
| 1 | **S-Log2 + S-Gamut** | A7 III, ZV-E10 (e A7 IV) | Sim: Sony *S-Log2 Technical Paper* (2012). S-Gamut tem as mesmas primárias de S-Gamut3, que já estão no motor; falta só a curva. | Baixo (uma curva, mesmo padrão das 6 atuais) | **Alta**: é o melhor log para 8 bits |
| 2 | **DJI D-Log + D-Gamut** | Pocket 4 | Parcial: fórmula no white paper X9. **A correspondência com a Pocket 4 não é documentada.** | Baixo para implementar; validação exige a LUT oficial da DJI | **Alta**, condicionada à validação |
| 3 | DJI D-Log M | Pocket 3, drones (não a Pocket 4) | **Não**: a DJI só publica LUTs | Engenharia reversa a partir da LUT | Baixa para estas câmeras |
| 4 | HLG (Sony HLG/HLG1–3, Pocket 4 "HDR 10-bit") como entrada | Todas | HLG BT.2100 sim; as variantes HLG1–3 da Sony não | Médio (HDR e BT.2020 estão fora do motor) | Baixa: para grading, log é melhor |
| 5 | Perfis de tela (S-Cinetone, Cine, ITU709, D-Log M "vivid") | Todas | Não | Tratar como Rec.709 aproximado | Baixa |
| 6 | **Antibanding em 8 bits** (dither ou deband antes da LUT, saída em 10 bits) | A7 III, ZV-E10 | Filtros do FFmpeg (`deband`, `gradfun`) | Baixo a médio, precisa de medição | Média |
| 7 | **Casamento entre câmeras** por cartela (ColorChecker) | Todas, em multicâmera | Método conhecido (matriz 3×3 por mínimos quadrados) | Médio; liga com F5 | Alta para filmes com mais de uma câmera |
| 8 | Medição com **arquivos reais** (faixa, matriz, croma via `ffprobe`; erro do motor contra as LUTs oficiais) | Todas | — | Baixo | **Alta**: hoje tudo foi testado só com material sintético |

Sobre a lacuna 7: as quatro câmeras têm sensibilidades espectrais diferentes. A mesma receita aplicada a S-Log3 da A7 IV e a D-Log da Pocket 4 **não** produz a mesma pele. Ter a curva e o gamut certos põe as câmeras no mesmo espaço, mas não as iguala. Para um filme multicâmera, é preciso uma cartela por cena e uma matriz de correção por câmera.

## Teste com material real (gravação de 27/11/2026)

Pasta do Drive com 83 clipes de uma diária de curta: Osmo Pocket 4 (12), A7 III (30), A7 IV (37) e ZV-E10 (4). Os metadados foram lidos de todos os 83 clipes, pelo fim de cada arquivo (onde ficam o `moov`, o XML da Sony e as etiquetas da DJI). Cinco clipes foram baixados inteiros para medir níveis e passar pelo motor. Script dos níveis: [`research/niveis_y.py`](research/niveis_y.py).

### O que foi gravado

| Câmera | Clipes | Duração | Codec | Bits e croma | Resolução e cadência | Gama gravada (metadado da câmera) |
|---|---|---|---|---|---|---|
| Osmo Pocket 4 (OP-041) | 12 | 24,4 min | HEVC Main 10, ~83 Mbps | 10 bits 4:2:0 | 3840×2160, 23,976p | `ColorGammaSxS=Rec.709` (modo Normal, **não D-Log**) |
| A7 III | 30 | 48,5 min | XAVC S 4K, AVC High, ~98 Mbps | 8 bits 4:2:0 | 3840×2160, 23,976p | `rec709` |
| A7 IV | 30 + 7 | 39,5 + 1,3 min | XAVC S 4K AVC High (~100 Mbps) e XAVC S HD AVC High (50 Mbps) | **8 bits 4:2:0** | 4K **29,97p** e HD **59,94p** | `rec709` |
| ZV-E10 | 4 | 15,4 min | XAVC S 4K, AVC High, ~99 Mbps | 8 bits 4:2:0 | 3840×2160, 23,976p | `rec709` |

Leitura direta:

1. **Nenhum clipe foi gravado em log.** A Sony grava no XML `CaptureGammaEquation`: `s-log3-cine`, `s-log2` etc. quando o perfil é log. Aqui é `rec709` em todos os clipes. Isso inclui Standard, Cine, ITU709 e S-Cinetone; o XML não diz qual. Na Osmo, a etiqueta da DJI diz `Rec.709`, ou seja, modo Normal e não D-Log.
2. **A A7 IV gravou em 8 bits 4:2:0**, apesar de oferecer 4:2:2 10 bits. É a câmera com mais margem do grupo, usada no modo de menor margem.
3. **Cadência misturada:** A7 III, ZV-E10 e Osmo em 23,976p; A7 IV em 29,97p (4K) e 59,94p (HD). Numa timeline de 23,976, o 29,97p perde quadros e trepida. O 59,94p só serve como câmera lenta a 40 %. Se não foi intencional, é o problema mais caro desta diária, porque não se corrige na cor.
4. A Osmo é o material de maior qualidade de sinal da diária (10 bits, faixa legal sem estouro nas amostras), mesmo sem D-Log.

### Níveis medidos (luma, escala de 8 bits)

| Clipe | Cena | Abaixo de 16 | **Acima de 235** | No teto | Mediana | p99 |
|---|---|---|---|---|---|---|
| Osmo 0029 | interior, dois atores | 0 % | 0,01 % | 0 % | 81 | 152 |
| A7 III C0032 | corredor, dois atores | 0 % | 0,74 % | 0 % | 109 | 228 |
| A7 IV C3876 (HD 59,94p) | céu nublado | 0 % | **83 %** | **27–29 %** em 255 | 250 | 255 |
| ZV-E10 C9070 | jantar à luz de vela | 0 % | 0,3 % | 0,1 % | 77 | 217 |

As Sony gravam **superbrancos**: códigos de 236 a 255, acima do branco legal de 235, com a etiqueta de faixa limitada. É o comportamento normal dos perfis Rec.709 da Sony, que vão a ~109 %.

### Como o motor trata esse material hoje

- Os quatro formatos abrem com `video-sondar` e são lidos como `rec709-bt1886`, faixa limitada, matriz BT.709. Isso é uma aproximação: os perfis Cine e S-Cinetone não são BT.1886, e não existe curva publicada para desfazê-los.
- **Achado: o motor corta os superbrancos.** LUT identidade aplicada com `video-aplicar` ao clipe C3876 da A7 IV: os pixels de entrada abaixo de 200 saem com erro médio de 0,44 código. Os pixels entre 236 e 255 (82,6 % da imagem) saem achatados em 235 (média 234,9): erro médio de 15,7 códigos, e os 20 níveis de detalhe das nuvens viram um só. A causa é o `lut3d`, que limita a entrada a [0, 1] depois da conversão de faixa limitada para total. Nos clipes normais, a perda é pequena (0,3 % a 0,7 % dos pixels, em reflexos e janelas). Em céus e janelas estourando, é exatamente a informação que o colorista quer recuperar.
- A Osmo em 10 bits passa sem perda mensurável nesse aspecto.

### O que isso muda na recomendação

- A recomendação de captura das seções acima continua valendo. Esta diária mostra o custo de não segui-la: o material da A7 IV teria quatro vezes mais níveis por canal com o mesmo cartão, mudando só o Record Setting.
- **Nova lacuna 9 (alta prioridade): superbrancos.** Antes da LUT, mapear 16–255 (8 bits) ou 64–1019 (10 bits) para 0–1,09 e estender o domínio da LUT, ou fazer a política `suave` atuar sobre eles. Afeta todo material Rec.709 da Sony, que é o que existe hoje.
- O teste que eu tinha proposto (30 s por câmera, com cartela, nas configurações recomendadas) continua necessário para medir log, ruído e banding. Este material não serve para isso porque não há log nele.

## Próximos passos propostos (decisão do dono do projeto)

1. **Gravar um teste de 30 segundos por câmera**, com cartela de cores, cinza 18 % e uma janela estourada, nas configurações acima. Sem isso, qualquer número sobre ruído e banding é teórico.
2. Implementar **S-Log2/S-Gamut** (lacuna 1). Fórmula pública, esforço baixo, destrava as duas câmeras de 8 bits.
3. Implementar **DJI D-Log/D-Gamut** (lacuna 2) e **validar contra a LUT oficial "Osmo Pocket 4 D-Log to Rec.709"** da DJI: comparar o eixo neutro da LUT com a curva do white paper. Se não bater, a Pocket 4 usa outra curva e a entrada fica só por LUT oficial até a DJI publicar. Baixar a LUT exige a sua autorização (o host da DJI não está liberado no contêiner).
4. Tratar superbrancos (lacuna 9), medido com os clipes da diária de 27/11.
5. Depois: casamento por cartela (7) e antibanding (6), medidos no teste do passo 1.

## Fontes

Primárias:

- Sony, Help Guide ILCE-7M4, *Picture Profile*: <https://helpguide.sony.net/ilc/2110/v1/en/contents/TP1000649066.html>
- Sony, Help Guide ILCE-7M4, *Movie Settings (Record Setting)*: <https://helpguide.sony.net/ilc/2110/v1/en/contents/TP1000640834.html>
- Sony, Help Guide ILCE-7M3, *Picture Profile*: <https://helpguide.sony.net/ilc/1720/v1/en/contents/TP0001661955.html>
- Sony, Help Guide ILCE-7M3, *Recordable movie times* (tabela de Record Setting): <https://helpguide.sony.net/ilc/1720/v1/en/contents/TP0001653203.html>
- Sony, Help Guide ZV-E10, *Picture Profile*: <https://helpguide.sony.net/ilc/2070/v1/en/contents/TP0001211745.html>
- Sony, ZV-E10, página de recursos (leitura de todos os pixels, HLG, S-Log3): <https://www.sony.co.in/interchangeable-lens-cameras/products/zv-e10/features7>
- Sony, artigo de suporte sobre ISO mínima em S-Log: <https://www.sony.co.uk/electronics/support/articles/00146206>
- Sony, *Technical Summary for S-Gamut3.Cine/S-Log3 and S-Gamut3/S-Log3* (já usado no motor; ver [LOG.md](LOG.md))
- Sony, *S-Log2 Technical Paper* (2012), via referências da biblioteca colour-science: <https://colour.readthedocs.io/en/v0.4.6/_modules/colour/models/rgb/transfer_functions/sony.html>
- DJI, *Osmo Pocket 4 User Manual* v1.0: <https://dl.djicdn.com/downloads/DJI_Osmo_Pocket_4/UM/v1.0/Osmo_Pocket_4_User_Manual_en.pdf>
- DJI, Osmo Pocket 4, especificações: <https://www.dji.com/osmo-pocket-4/specs>
- DJI, Central de downloads, LUT "Osmo Pocket 4 D-Log to Rec.709 V2.0": <https://www.dji.com/br/downloads/softwares/osmo-pocket-4-dlog-to-rec709-lut-2>
- DJI, *White Paper on D-Log and D-Gamut of DJI Cinema Color System* (Zenmuse X9): <https://dl.djicdn.com/downloads/DJI_Ronin_4D/X9_D_Log_D_Gamut_Whitepaper.pdf>

Secundárias (usadas só onde a DJI não publica):

- Newsshooter, resumo de firmware da Pocket 4/4P (09–10/2026): <https://www.newsshooter.com/2026/10/05/dji-osmo-pocket-4-and-4p-firmware-roundup/>
- Notebookcheck, Pocket 4 vs Pocket 3 (D-Log no lugar de D-Log M e HLG): <https://www.notebookcheck.net/DJI-Osmo-Pocket-4-vs-Osmo-Pocket-3-All-the-differences-240fps-37MP-sensor-true-D-Log-ActiveTrack-7-0-more.1275742.0.html>
- DroneXL, guia de grading da Pocket 4P (CST DJI D-Log/D-Gamut no Resolve): <https://dronexl.co/2026/08/28/dji-pocket-4p-color-grading-guide/>
