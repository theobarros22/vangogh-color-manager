# Arquitetura e registro de decisões

[Receita v1](receita-v1.md) · [Plano](PLANO.md) · [Retomada](RETOMADA.md) · [Kdenlive](kdenlive/README.md) · [Precisão](benchmarks/PRECISAO.md) · [Pesquisa](research/FERRAMENTAS.md)

## Estado em 12/12/2026

| Módulo | Situação | Onde |
|---|---|---|
| Motor matemático de cor | **Implementado** para contraste, exposição, saturação e intensidade em float64 | [vangogh/motor.py](../vangogh/motor.py) |
| Receitas editáveis | **Implementado**: v1, validação, forma canônica, hash, migração de preview/0 | [vangogh/receita.py](../vangogh/receita.py), [receita-v1.md](receita-v1.md) |
| Medição e validação de qualidade | **Implementado** para cartas sintéticas | [vangogh/medicao.py](../vangogh/medicao.py) |
| Correspondência de cores | **Implementado** para ajuste global com veredito (`propor_receita`, validação disjunta). Setores seguem **experimentais** | [vangogh/ajuste.py](../vangogh/ajuste.py) |
| Pilha item/visual/exceção e revisões | **Implementado** em memória: hashes por camada, desfazer, refazer, revisão nova só quando algo muda | [vangogh/pilha.py](../vangogh/pilha.py) |
| CLI | **Implementado**: `validar`, `migrar`, `hash`, `aplicar`, `exportar-lut`, `validar-lut` | [vangogh/\_\_main\_\_.py](../vangogh/__main__.py) |
| Dashboard | **Implementado no Chromium**: prévia pela cadeia v1 + sRGB com paridade exata de pixels, imagem local, histórico, intensidade, hash canônico. Firefox e Safari não testados | [dashboard/](../dashboard/) |
| Modelos de precisão | **Implementado**: quantização 8 a 16 bits, faixa total e limitada, Y'CbCr BT.601/709/2020, float32/float16 e buffers inteiros simulados | [vangogh/precisao.py](../vangogh/precisao.py), [PRECISAO.md](benchmarks/PRECISAO.md) |
| Funções de transferência | **Implementado**: sRGB, OETF BT.709, BT.1886 (Lb = 0), gama 2,2, com extensão ímpar | [vangogh/transferencia.py](../vangogh/transferencia.py) |
| Gerenciamento de espaços de cor | **Implementado** para 7 espaços D65 (BT.709, BT.2020, P3), validados contra tabelas publicadas, zscale e OCIO. A receita v1 segue em RGB linear BT.709; PQ, HLG, ACES e adaptação cromática pendentes | [vangogh/espacos.py](../vangogh/espacos.py), [ESPACOS-DE-COR.md](ESPACOS-DE-COR.md) |
| Motor de LUTs e manifesto | **Implementado**: CUBE 3D, interpolação tetraédrica e trilinear própria, manifesto com hashes, requisitos do consumidor e cadeia contra aplicação dupla. Comprovado no FFmpeg e no MLT em rgba64 | [vangogh/lut.py](../vangogh/lut.py), [LUT.md](benchmarks/LUT.md) |
| Leitura de mídia | **Parcial**: PNG RGB/RGBA 8 e 16 bits, próprio e sem dependências | [vangogh/png.py](../vangogh/png.py) |
| Lote | **Implementado na CLI**: plano, aplicação atômica, manifesto, cancelamento, reversão | [vangogh/lote.py](../vangogh/lote.py), [LOTE.md](LOTE.md) |
| Pipeline de vídeo (F1) | **Implementado para SDR BT.709**: sondagem por ffprobe, separação de planos por corte seco, aplicação de LUT em 10 bits pelo FFmpeg (zscale, lut3d, zscale) com manifesto de render e bloqueio de aplicação dupla. Comprovado no Linux e no FFmpeg do Kdenlive | [vangogh/video.py](../vangogh/video.py), [VIDEO.md](VIDEO.md) |
| Clonar look (F2) | **Implementado** com pares antes/depois (comprovado em material sintético com verdade conhecida). Modo só referência é **protótipo** | [vangogh/clonar.py](../vangogh/clonar.py), [CLONAR.md](CLONAR.md) |
| Render do filme com receita por plano | **Implementado**, todos os quadros conferidos em um filme de 151 planos; falta 4K de câmera e Windows | [vangogh/filme.py](../vangogh/filme.py), [FILME.md](FILME.md) |
| Igualar planos da cena (Fase C) | **Implementado**, estimativa com erro medido em um filme já graduado; falta material de câmera | [vangogh/igualar.py](../vangogh/igualar.py), [IGUALAR.md](IGUALAR.md) |
| Log de câmera (F3) | **Implementado** para 7 espaços (ARRI, Sony, Panasonic, RED, DaVinci), só como entrada, validados contra fabricantes e OCIO | [vangogh/transferencia.py](../vangogh/transferencia.py), [LOG.md](LOG.md) |
| ACES, HDR, secundárias, casamento entre planos, GPU, integrações | Pendentes (F3 a F7) | [PLANO.md](PLANO.md) |

```mermaid
flowchart LR
  subgraph nucleo[vangogh, sem dependências]
    M[motor] --> R[receita]
    M --> A[ajuste]
    Me[medicao] --> A
  end
  R --> CLI[python -m vangogh]
  R -. contrato e vetores .-> JS[dashboard/receita.js]
  JS --> UI[dashboard/studio.js]
  P[piloto.py e setores.py] --> A
  V[vetores/*.json] --> T1[testes Python]
  V --> T2[testes Node]
  O[OpenColorIO opcional] -. paridade .-> T1
```

O núcleo não importa interface, MLT, Qt ou OCIO. FFmpeg é chamado como processo externo só por `vangogh/video.py` e pelos ensaios; nunca é incluído no repositório. OCIO aparece só num teste opcional.

## Política de precisão

Os [ensaios do Kdenlive](kdenlive/ENSAIOS.md) mostraram 220 níveis distintos de Y no caminho padrão do MLT, 256 em RGBA e 877 em RGBA64 para uma rampa de 877 códigos, com o arquivo final sempre em 10 bits. O formato do arquivo não diz qual precisão o quadro teve no meio do caminho. Por isso o VanGogh separa quatro grandezas e nunca infere uma da outra.

1. **Precisão de cálculo.** float64 na referência Python; float32 como formato de processamento ([D10](benchmarks/PRECISAO.md#decisão)). Nenhuma operação arredonda ou limita, e os intermediários mantêm margem fora de [0, 1].
2. **Domínio numérico.** Declarado na receita (v1: RGB linear BT.709 D65). Valores fora de [0, 1] são preservados. O recorte é decisão da saída.
3. **Precisão de transporte.** Formato interno de cada consumidor (por exemplo `mlt_image_format`). Vai para o relatório do consumidor de P3, separado do manifesto.
4. **Formato de entrega.** Codec, `pix_fmt`, faixa e matriz do arquivo. Também no relatório do consumidor.

A tolerância 0,002 do piloto vale para float. Códigos de 8 ou 10 bits terão tolerâncias próprias definidas antes de cada ensaio.

## Decisões

| # | Decisão | Motivo e evidência | Alternativa descartada |
|---|---|---|---|
| D1 | Python 3.10+ sem pacotes como referência numérica | Já reproduz o estudo. Saídas de `piloto.py` e `setores.py` idênticas byte a byte antes e depois da extração para `vangogh/` | Reescrever em C++ ou Rust antes de medir os requisitos dos editores |
| D2 | Receita como lista ordenada de operações separadas | Ordem não comutativa medida em teste. Permite ligar e desligar etapas e mapear para nós ou efeitos | Objeto único `{ev, contrast, saturation}` como no preview/0 |
| D3 | Leitura estrita e erros com caminho | Campos desconhecidos, NaN e chaves duplicadas são as falhas silenciosas mais prováveis em intercâmbio | Ignorar campos extras para "compatibilidade futura" |
| D4 | Hash sobre a forma canônica do Python | Determinístico entre execuções e plataformas, independente de formatação | Hash do arquivo como gravado |
| D5 | `aplicar_global` mantém a aritmética original do piloto | Resultados históricos não podem mudar. A cadeia de operações v1 difere dela no máximo 1 ulp, coberto por teste com tolerância 1e-12 | Trocar o piloto para a cadeia v1 e regravar resultados |
| D6 | Painel com leitor próprio em JS e conformidade por vetores compartilhados | O painel roda de `file://` sem servidor. Divergências aparecem nos mesmos 30 casos de recusa e 29 cores de referência | Chamar o Python a partir do navegador |
| D7 | Painel recusa receita que não representa sem perda | Controle deslizante arredonda ao passo e limita à faixa. Estado guarda o valor exato | Aproximar silenciosamente ao controle mais próximo |
| D8 | OCIO como referência externa opcional, fora do núcleo | BSD-3, compatível com Apache 2.0. Erro máximo 1,7e-5 nas 29 cores (float32 do OCIO, entrada até 2,0) | Dependência obrigatória |
| D9 | Base desta branch na PR 2 (Kdenlive) | O plano e as diretrizes de precisão dependem dela. Se a PR 2 entrar na main antes, o diff desta PR fica só com o trabalho novo | Duplicar os documentos do Kdenlive |
| D10 | float32 para processar e float64 como referência de teste | Mesmos níveis de rampa em entregas de 8 a 16 bits; 2,3× a 2,9× mais rápido e metade da memória em NumPy ([PRECISAO.md](benchmarks/PRECISAO.md)) | float16, que perde até 34% dos níveis em 16 bits; buffers inteiros, que recortam a margem |
| D11 | Validar consumidores sempre com um caso não simétrico, além da identidade | A identidade esconde o branco 0,99615 do swscale; a inversão o expõe como +3 códigos ([RE-02](research/PENDENCIAS-ENGENHARIA-REVERSA.md)) | Aprovar um destino só com a LUT identidade |
| D12 | Ghidra e REA só na pesquisa, com hipóteses confirmadas por teste próprio | Pseudocódigo é reconstrução; o produto não pode depender de ferramenta nem de código de terceiros ([FERRAMENTAS.md](research/FERRAMENTAS.md)) | Portar pseudocódigo para o motor |
| D13 | LUT e manifesto saem juntos; o manifesto exige 16 bits ou float, croma 4:4:4 e, no MLT, `mlt_image_format=rgba64` | rgba64 reproduz o FFmpeg (p95 0); o caminho padrão erra 0,686 por 4:2:2 de 8 bits e o rgba 0,137 sem monotonicidade ([LUT.md](benchmarks/LUT.md)) | Entregar só o `.cube` e confiar no padrão do editor |
| D15 | LUT para editores no sinal codificado (`--entrada/--saida`), com as conversões dentro dela | Erra de 3 a 15 vezes menos que a LUT linear com o mesmo tamanho; 33³ sRGB fica em 1,1 código de 10 bits ([LUT.md](benchmarks/LUT.md)) | Exigir que o editor linearize antes da LUT |
| D16 | Espaços de cor fora da receita; a receita v1 mantém um único espaço de trabalho | Não muda o contrato nem o hash das receitas existentes; o mesmo visual serve qualquer saída | Receita com domínio variável antes de existir migração |
| D17 | Nenhum espaço chamado só "709"; `rec709` (cena) e `rec709-bt1886` (tela) são distintos | O zscale lineariza "709" pela BT.1886; a diferença chega a 0,072 ([ESPACOS-DE-COR.md](ESPACOS-DE-COR.md)) | Escolher um significado implícito |
| D18 | Painel calcula forma canônica e SHA-256 próprios, iguais aos do Python | O painel roda de `file://`, onde `crypto.subtle` não é garantido; o histórico precisa do mesmo hash que a pilha Python. Vetores com números pequenos, inteiros e acentos | Hash só no Python ou hash do texto serializado em JS |
| D19 | Prévia em 8 bits com tabela por canal quando a ordem permite, caminho genérico caso contrário | 4,6× mais rápido em 960 × 540 com os mesmos bytes; o arredondamento é `floor(255·v + 0,5)` dos dois lados | Aproximar a codificação sRGB por tabela, o que quebraria a paridade exata |
| D20 | NumPy como aceleração opcional do lote, nunca obrigatória | Mesmos bytes do Python puro em 8 e 16 bits; 19× a 31× mais rápido em 1080p ([LOTE.md](LOTE.md)) | Exigir NumPy, ou aceitar resultado diferente do caminho de referência |
| D21 | Lote em duas etapas (plano e aplicação) com hash do original conferido de novo | Mostra as diferenças antes de gravar e transforma mudança no original em conflito, não em saída errada | Aplicar direto sobre a pasta |
| D22 | Render de vídeo = receita → LUT → FFmpeg; Python só valida, monta o grafo e mede | `lut3d` 33³ faz 118 fps em gbrpf32le; o Python puro levaria cerca de 8 s por quadro 1080p | Aplicar a receita quadro a quadro em Python |
| D23 | Conversão Y'CbCr ↔ R'G'B' pelo `zscale` em gbrpf32le, com primárias e transferência iguais dos dois lados | O swscale desvia o branco (0,99615, RE-02); com zscale a inversora dá `1004 − Y` exato | swscale com `-sws_flags` |
| D24 | Etiquetas de cor gravadas por `setparams` no fim do grafo | O FFmpeg 8 prefere as propriedades do quadro às opções de saída; sem isso o arquivo sai sem primárias | Só `-color_primaries` na saída |
| D25 | Aplicação dupla bloqueada por etiqueta `vangogh_receitas` no contêiner e manifesto ao lado | A etiqueta viaja com o arquivo; o manifesto guarda hashes de entrada, saída e grafo | Só o manifesto ao lado, que se perde ao copiar |
| D26 | Cortes por pontuação do `scdet` com limiar adaptativo (pico 8× a mediana anterior e máximo local) | Limiar fixo perdeu um corte e criou um falso nos planos sintéticos | Limiar fixo do `scdet` |
| D27 | FFmpeg lê uma cópia dos bytes validados da LUT, ao lado da saída | A LUT não pode mudar entre validar e renderizar; evita caminhos com `:` no Windows | Passar o caminho original |
| D28 | Clonagem estima a receita v1 por mínimos quadrados (Levenberg-Marquardt) no sinal codificado, sem modelo treinado | Determinístico, auditável e com verdade conhecida nos testes; o erro fica na mesma escala do veredito (códigos de 10 bits) | Rede neural sem referência determinística (proibido pelas diretrizes) |
| D29 | Pares comparados por média de blocos 4×4, não por pixel | Em 4:2:2 o pixel graduado depende dos vizinhos (croma reamostrada) e o grão muda por pixel; a média do bloco é preservada. Por pixel, mandelbrot 4:2:2 dava p95 de 23 a 53 códigos com a receita certa | Máscara de bordas por vizinhança, que descartava quase tudo com grão |
| D30 | Só referência casa quantis de R', G', B' e da croma, e nunca devolve "aceito" | Mesmos quadros: erro ≤ 0,004. Casar só log-luminância e croma relativa errava até com os mesmos quadros (contraste 0,39 no mandelbrot). Conteúdo diferente não se separa do grading | Prometer clonagem sem pares |
| D31 | Veredito de pares: p95 de validação ≤ 4 códigos de 10 bits, validação em quadros ou metades disjuntas | Limite na escala do ruído de codec medido (p99 de 1 a 7); separa receita certa (≤ 3,7) de look fora da v1 (≥ 47) com folga | Limite linear 0,002 do piloto, que o ruído de codec estoura |
| D32 | Matrizes de câmera derivadas das primárias publicadas e conferidas contra as matrizes RGB→XYZ dos fabricantes, não contra o caminho ACES do OCIO | O caminho do OCIO mistura CAT02 (matrizes publicadas para ACES) com Bradford e difere em até 0,007; as dos fabricantes batem com as nossas em ≤ 5e-7 | Copiar o resultado do OCIO |
| D33 | Log de câmera só como entrada; a LUT vai de log para sinal de tela e o vídeo de saída sai etiquetado como BT.709 | Log não tem etiqueta no FFmpeg; sair em log exigiria declarar o destino de novo e abriria aplicação dupla sem rastro | Permitir log nos dois lados |
| D34 | Política `suave` (ombro tanh a partir de 0,6 de luz de tela) opcional, `recortar` continua padrão | O recorte duro vira quina na grade (33³: p99 28 a 32 códigos); o ombro muda a imagem, então é escolha declarada no manifesto, não padrão silencioso | Ombro sempre ligado; imitar transformações de tela de fabricante |
| D35 | Recomendação para log: 65³ | 33³ cobre cerca de 0,4 stop por célula; 65³ com ombro leva o p99 a 3 a 4,5 códigos; a geração custa 3,6 s | Shaper 1D separado, que nem todo consumidor aceita |
| D36 | Superbrancos por `DOMAIN_MAX 1.1` no CUBE (`--superbrancos`), opcional | O `lut3d` do FFmpeg (e o MLT, que o usa) escala a entrada pelo domínio em vez de cortá-la em 1: no clipe real da A7 IV a identidade passa de erro médio 16,9 códigos (tudo em 235) para 0,04, com 83 níveis preservados. Opcional para não mudar os bytes das LUTs já exportadas | Pré-escala no grafo; DOMAIN_MIN negativo para sub-pretos (o FFmpeg não subtrai o mínimo) |
| D37 | Cadência: `conformar` copia H.264/HEVC trocando a base de tempo (`setts`), sem recodificar; `descartar` e `interpolar` recodificam; o modo é escolha por clipe | Quadros idênticos aos da câmera e duração exata de 1001/24000 s; `-itsscale` arredondava e deixava o último quadro sem escala. Interpolar ganha 4,8 dB de PSNR sobre descartar, mas é 25 vezes mais lento | Decidir o modo automaticamente; recodificar sempre |
| D38 | Casamento entre câmeras por matriz 3×3 em luz linear, com carta, em LUT própria (pode compor o look) | A diferença entre sensores é mistura entre canais, que a receita v1 não expressa; no teste, a matriz leva a carta de validação de 89,5 para 1,2 códigos | Estender a receita v1; ajustar o F2 em pares entre câmeras sem correspondência de pixels |
| D39 | S-Log2 e DJI D-Log entram conferidos com colour-science 0.4.7 (OCIO 2.6 não tem essas curvas); D-Log da Pocket 4 declarado como "curva X9, compatível, não comprovada" | As LUTs oficiais da Pocket 4 têm curva de tom (contraste 0,87) e não separam o D-Log X9 do LogC3 ou do S-Log3 no eixo neutro; na cor, o D-Gamut é a hipótese mais próxima (2,4° contra 2,9° ou mais) | Omitir o D-Log até a DJI publicar; anunciar como validado |
| D40 | Receita v2 é a v1 mais operações; o mesmo leitor aceita as duas e a migração não muda bits | Nenhum resultado registrado da v1 muda; a v1 continua válida no painel e nos manifestos. O vetor de "versão futura" passou de `recipe/2` para `recipe/3` porque a 2 passou a existir | Contrato novo do zero; v2 com domínio diferente |
| D41 | Balanço de branco por ganhos e ASC CDL sem recorte, em luz linear; parâmetros vetoriais `[R, G, B]` | Ganhos são o que o F2 e o casamento de câmeras estimam; o CDL é padrão da indústria e bate com o OCIO (`CDL_NO_CLAMP`) em 2e-5 | Temperatura/tint no contrato; curvas antes de haver vetores e paridade |
| D42 | `clonar --balanco` só tenta a v2 quando a v1 falha, com LM de n parâmetros separado | A v1 continua a resposta preferida (menos parâmetros) e os resultados do F2 registrados não mudam; o `_lm` de 3 parâmetros fica intocado | Sempre ajustar 5 parâmetros |
| D43 | Receita v3 = v2 + `curves` e `hue_curves`; vetor de "versão futura" passa a `recipe/4` | Mesmo padrão da D40: nenhuma receita v1/v2 muda de efeito; a migração não muda bits | Acrescentar curvas à v2 já publicada |
| D44 | Curvas no sinal BT.1886 (potência 2,4), Hermite monotônica de Fritsch-Carlson, plana dentro de [0, 1] e inclinação 1 fora | É onde o colorista lê a imagem; monotônica não inverte tons nem cria ganho negativo; superbrancos atravessam (porte do FilmCraft, paridade 2e-7) | Curvas em luz linear; spline natural (ultrapassa os pontos) |
| D45 | Matiz por Y'CbCr BT.709 no sinal, não HSL; luma por matiz proporcional à croma | Preserva a luma exatamente, não recorta superbrancos e não mexe em cinzas (o HSL do FilmCraft clareia cinzas com um ponto no vermelho) | HSL como no FilmCraft; Oklab (mais caro, sem ganho medido) |
| D46 | Manifesto declara `fidelity` (erro medido da LUT) e `not_carried` | Ideia do FilmCraft: a LUT diz o que não carrega; com 4.096 pontos fixos o número é reproduzível | Só `clipped_grid_points` |
| D47 | Casamento por faixas Oklab com proteção de pele (FilmCraft) fica como experimento | Medido: não supera os quantis e a proteção de pele piora 12 de 14 casos ([receita-v3.md](receita-v3.md)) | Trocar o modo só referência |
| D48 | Receita v4 = v3 + `secondary` (1 a 8 camadas em sequência); versão futura passa a `recipe/5` | Secundária é a peça que falta para controle de cor completo; camadas em sequência são determinísticas e entram no hash pela ordem | Camadas em paralelo (nós); acrescentar à v3 já mesclada |
| D49 | Chave sem refino espacial na receita | A receita só guarda operações por pixel, que cabem numa LUT 3D e nos plugins; blur/denoise da chave dependem de vizinhos | Guardar blur na receita e marcar a LUT como incompleta |
| D50 | Painel abre v2 a v4 em visualização exata, com controles travados; núcleo JS sem interface reaproveitável | Nunca mostrar uma aproximação da receita; o mesmo núcleo serve ao executável e aos plugins (Premiere e Resolve) | Recusar v2+ (antes); converter para sliders v1 com perda |
| D51 | Caminho rápido (painel e lote) com uma tabela por canal e só para operações por canal | Balanço, CDL e curvas por canal diferem entre R, G e B; a tabela única errava o lote com receita v2 | Manter a tabela única e desviar v2+ para o caminho lento |
| D52 | Painel edita v1 a v4 com estado próprio e emite o esquema mínimo que contém as operações usadas | Ajuste só global continua gerando v1 byte a byte; curvas geram v3; camadas geram v4. Receita aberta sem edição é baixada com o mesmo hash (receita "intacta") | Sempre emitir v4; reconstruir a receita aberta a partir do estado |
| D53 | Prévia ao vivo pela GPU com LUT 3D 33³ (WebGL2, interpolação tetraédrica igual a lut.py/FFmpeg); resultado exato ao soltar o controle | O caminho exato por pixel em JS leva 0,6 a 0,9 s por quadro 960x540; a LUT assa em 40 a 75 ms e a GPU desenha em tempo real. A prévia mostra o mesmo que a LUT exportada (0 códigos de diferença) e o modo é sinalizado na tela | Prévia exata em JS (lenta); shader com a cadeia inteira (duplicaria o núcleo em GLSL) |
| D54 | Camadas neutras são mantidas na receita e a máscara da chave é desenhada pelo caminho exato | Desfazer/refazer não perde uma camada recém-criada; a chave vista é a mesma que o motor aplica | Descartar camadas neutras; máscara aproximada na GPU |
| D55 | Receita v5 = v4 + `chromatic_adaptation` (Bradford, branco da cena em xy); versão futura passa a `recipe/6` | Medido com carta espectral: ganhos por canal deixam ΔE2000 31 (máx.) a 2.700 K, Bradford 5,1; Bradford venceu Von Kries, CAT02 e CAT16 de 2.700 a 10.000 K ([receita-v5.md](receita-v5.md)) | Converter temperatura em `white_balance` (ganhos); CAT02/CAT16 |
| D56 | A receita guarda xy, não kelvin e tint | O xy define o efeito sem depender da aproximação do locus; kelvin/tint são da interface e podem mudar de fórmula sem mudar receitas | Guardar kelvin e tint e calcular o branco no leitor |
| D57 | Neutro dos controles = D65 exato, com o locus deslocado pela diferença em 6.504 K; controle em mired | 6.504 K e tint 0 não alteram a imagem; mired distribui a percepção ao longo do controle | Locus sem deslocamento (o neutro teria tint ≈ −3,2) |
| D58 | Scopes leem o sinal exibido (sRGB 8 bits) como Y'CbCr BT.709 de faixa completa, num módulo sem interface | O colorista julga o que vê; o mesmo núcleo serve aos plugins, onde o host entrega o sinal do monitor | Scopes em luz linear; fórmulas dentro da interface |
| D59 | Durante a prévia GPU os scopes amostram 1/4 dos pixels; no exato, todos | Mantém a prévia interativa (12 ms contra 24 ms) sem esconder o resultado final | Scopes só no exato; sempre todos os pixels |
| D60 | Estúdio local: servidor da biblioteca padrão só em 127.0.0.1, só leitura, recusa Host diferente do próprio | Sem dependências; uma página externa não lê a API nem por DNS rebinding | Servidor em 0.0.0.0; framework web |
| D61 | O estúdio só lê arquivos dentro de `--pasta`, resolvidos depois de seguir links | Nenhum caminho vindo do navegador sai do filme | Aceitar caminho absoluto |
| D62 | Quadro do estúdio: zscale para `gbrp16le`, Python decodifica pelo espaço do sinal e entrega PNG sRGB 8 bits | Mesma luz linear da LUT exportada; `rgb48le` faz o FFmpeg inserir o swscale (até 224 códigos de desvio, medido) | Decodificar no navegador; `rgb48le` |
| D63 | Na resolução original o grafo do estúdio é o de `quadros_rgb`; reduzido, spline36 no zscale | Paridade exata no tamanho original; redução só para a prévia | Reduzir no Python |
| D64 | Estúdio grava só por POST /api/lut com token da partida, Origin própria e JSON | Página externa não grava | Sem gravação; sem token |
| D65 | LUT do estúdio numa pasta por hash da receita, sem sobrescrever (link atômico) | Reexportar não colide nem apaga | Nome só com id e revisão |
| D66 | Projeto do filme em vangogh/projeto.json, atômico, versão anterior guardada, receita completa por plano | Legível e versionável, sem banco | Só no navegador; um arquivo por plano |
| D67 | Exibição Rec.709 do estúdio como transferência trocável do painel, com vetor próprio | Scopes no sinal do arquivo; vetores sRGB intactos | Converter para sRGB no servidor |
| D68 | Quadro do estúdio por salto -ss antes de -i, meio quadro antes do alvo | Tempo constante; mesmos bytes que decodificar desde o início | Decodificar desde o início |
| D69 | LUT do editor = mesmas linhas de dados da LUT do motor, só o cabeçalho muda (Resolve: LUT_3D_INPUT_RANGE; Premiere: TITLE e LUT_3D_SIZE) | Um único cálculo; dialeto conferido por leitor independente (OCIO resolve_cube e iridas_cube) | Gerar uma grade por editor |
| D70 | Superbrancos: Resolve com domínio 0..1,1; Premiere com 0..1 até medir o Lumetri | Resolve em ponto flutuante não deveria cortar acima de 1,0 (a medir); suporte a DOMAIN_MAX no Lumetri não está documentado | Mesmo domínio nos dois |
| D71 | Script do Resolve casa clipe e plano por caminho (ou nome único) e maior sobreposição de quadros; grava numa versão local "VanGogh"; recusa RCM e ACES | Não destrói o grade existente; a LUT espera o sinal da câmera no nó 1 | Mexer na versão atual; aplicar em projeto gerenciado |
| D72 | Clonar só com referência: quantis de luma + tonalidade das cores quase neutras + croma, encolhidos para a identidade conforme faltam quadros | Em fotos fora da escolha, 1 imagem sem o encolhimento piorava o filme em 67 % dos ensaios; com ele, 37 %. Com 12 imagens melhora em 90 % ([CLONAR.md](CLONAR.md)) | Casar cada canal por histograma (copia o conteúdo); prior bayesiano (sem ganho medido) |
| D73 | Imagem parada de referência lida como sinal Rec.709, sem conversão | Um still tirado de um filme guarda os códigos do vídeo | Tratar como sRGB e converter |
| D74 | Igualar planos: translação das cores em log da luz linear que maximiza a sobreposição das nuvens dos dois planos, com piso de densidade e freio quadrático | Em cenas de um filme real, reduz o erro mediano de 48 para 35 códigos nas cenas de conferência; casar quantis (como `casar-cameras --modo plano`) sobe para 94 ([IGUALAR.md](IGUALAR.md)) | Quantis ou médias por canal (o conteúdo de cada plano puxa); alinhar a cena inteira em conjunto (sem ganho medido) |
| D75 | A correção é fundida nos controles do look (exposição e balanço) e marcada no projeto como `igualado`; o que foi guardado à mão só muda com pedido explícito | O plano igualado continua editável no painel e a LUT sai pelo caminho de sempre | Camada separada no projeto (exigiria mudar painel, LUT e pacotes); sobrescrever tudo |
| D76 | Render do filme numa passada só: um `lut3d` por receita, ligado por número de quadro (`enable`) | Uma decodificação e uma codificação, áudio copiado inteiro, troca no quadro exato; 150 receitas na mesma velocidade de uma ([FILME.md](FILME.md)) | Renderizar plano a plano e emendar (áudio e GOP nas emendas); trocar o arquivo da LUT por `sendcmd` (depende do tempo, não do quadro) |
| D77 | Quadro sem receita sai sem look, com aviso no painel, na linha de comando e no manifesto; em log, só com a conversão para Rec.709 | O filme sai completo para conferir antes de terminar todos os planos | Recusar o render; repetir a receita do plano anterior |
| D14 | Revisão nova só quando o hash de alguma camada muda; alterar depois de desfazer descarta o ramo de refazer | Histórico linear e determinístico, testável por hash | Árvore de revisões antes de haver interface que a mostre |

## Benchmark de referência

Aplicação da receita Sol de trigo, Python puro, 200 mil cores, mediana de 5 execuções, Xeon 2,1 GHz em contêiner de 4 vCPU: 0,803 s, cerca de 249 mil cores por segundo. Um quadro 1080p levaria cerca de 8 s. É uma linha de base para medir ganho de vetorização ou de implementação nativa em P4, não um alvo de produto.

## Organização do repositório

| Pasta | Papel |
|---|---|
| `vangogh/` | Produto: núcleo sem dependências |
| `dashboard/` | Protótipo de interface |
| `test_*.py` na raiz | Testes do contrato e do motor, anteriores a esta organização |
| `tests/color_spaces`, `tests/precision`, `tests/interoperability`, `tests/lut`, `tests/batch`, `tests/interface` | Testes novos por área. `regression` ainda sem testes |
| `vetores/`, `examples/` | Dados de conformidade compartilhados por Python e JavaScript |
| `research/experiments`, `research/benchmarks`, `research/findings` | Pesquisa executável e resultados registrados |
| `docs/benchmarks`, `docs/research`, `docs/kdenlive` | Leitura e decisões a partir dos resultados |

Os testes antigos continuam na raiz para não quebrar comandos e links existentes. `python -m unittest` encontra os dois grupos.
