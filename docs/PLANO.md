# Plano de produto, implementação e melhoria

[Retomada para agentes](RETOMADA.md) · [Vídeo](VIDEO.md) · [Base experimental](ESTUDO.md) · [Dashboard](DASHBOARD.md) · [Integrações](INTEGRACOES.md)

## Objetivo

**Foco decidido pelo dono do projeto em 12/12/2026: color grading de filmes** (longa, curta, sequências de planos). Clonar um look a partir de quadros de referência, criar looks, controlar todos os aspectos de cor e exportar LUT para editores. Fotografia não é objetivo; o lote de PNG (P5) fica como infraestrutura para sequências de quadros.

Criar, comparar e reutilizar um tratamento de cor entre planos sem perder correções locais. O usuário deve conseguir ver o que será alterado, rejeitar a proposta e desfazer um lote. O motor deve identificar quando os controles disponíveis são insuficientes.

## Arquitetura proposta

```mermaid
flowchart TD
  A[Origem e domínio conhecido] --> B[Compensação técnica]
  B --> C[Visual criativo versionado]
  C --> D[Exceções do item]
  D --> E[Transformação de saída]
  E --> F[Prévia e medição]
  F --> G{Aprovação}
  G -->|Revisar| C
  G -->|Aprovar| H[Adaptadores e exportação]
  I[Carta sintética antes e depois] --> J[Ajuste e validação independente]
  J -->|Proposta| C
  H --> K[Foto e vídeo]
  H --> L[DaVinci Resolve]
  H --> M[Premiere Pro]
```

A biblioteca calcula a transformação sem depender da interface. Um executor de linha de comando torna os resultados reproduzíveis. O painel apresenta receitas, prévias e decisões. Cada adaptador declara seus limites de representação e mede os desvios produzidos pelo destino. Usar Python como referência numérica. Só escolher uma implementação nativa compartilhada depois de medir os requisitos dos editores.

## Backlog em ordem de execução

As fases são propostas. Os scripts em Python e o painel atual são experimentos de referência.

| Etapa | Trabalho | Dependência | Aceite |
|---|---|---|---|
| P0 · Referência | Executar os sete testes, os dois pilotos e o painel local. Registrar SO, Python e FFmpeg. | Repositório público | Reproduzir controles e recusas do estudo. Documentar qualquer diferença por plataforma. |
| P1 · Receita | Especificar JSON v1, parser, migração do formato de prévia e vetores de teste. | P0 | Aceitar identidade e visual de referência, rejeitar valores inválidos ou versão desconhecida. Mesma saída após salvar e reabrir. |
| P2 · Motor | Separar cálculo de CLI e arquivos. Implementar aplicação e medição de cartas, ajuste global e tentativa de um setor. | P1 | Testes sem rede, pontos de ajuste e validação disjuntos. Expor falha por domínio ou erro alto. |
| P3 · Cor e LUT | Explicitar primárias, transferência, faixa, matriz e ponto branco. Fazer o ciclo de exportar e reler LUT e manifesto. | P2 | Identidade, rampas, neutros e saturados. Impedir aplicação dupla e saída sem domínio definido. |
| P4 · Interface | Conectar o painel à referência, importar receita e abrir imagem de teste local. Criar histórico e prévia reversível. | P1 e P2 | Paridade em vetores, comparação antes/depois, restauração exata, recusa visível e navegação por teclado. |
| P5 · Lote | Agrupar por iluminação e câmera. Preservar branco, exposição, enquadramento e exceções. Mostrar diferenças antes de confirmar. | P3 e P4 | Lote de teste reversível, sem sobrescrever originais. Cancelar não deixa gravações parciais. |
| P6 · Consumidores | Adaptadores de fotografia e vídeo, um por vez. | P3 e P5 | Medir pixels no destino, com e sem correção local. Comparar proxy, original e exportação. |
| P7 · Editores | Provas separadas de intercâmbio por arquivo, painel de automação e efeito nativo. | P3 para intercâmbio | Matriz de versões e evidências de render, persistência, desfazer e ausência do plugin. |
| P8 · Pesquisa | Zonas, setores adicionais, otimização e eventual aprendizado de máquina. | Referência medida em material autorizado | Ganho medido em eventos inéditos com custo e taxa de rejeição conhecidos. |

## Ordem para filmes (a partir de 12/12/2026)

P0 a P4 continuam valendo (receita, motor, LUT, espaços, painel). A sequência seguinte substitui P5 a P8 na prioridade:

| Etapa | Trabalho | Aceite |
|---|---|---|
| F1 · Pipeline de vídeo | Ler e gravar 10 bits pelo FFmpeg, separar planos por corte, aplicar LUT com manifesto | Identidade exata em 10 bits, erro medido contra a referência, aplicação dupla recusada, planos sintéticos exatos, fps por codec. **Concluída para SDR BT.709**: [VIDEO.md](VIDEO.md) |
| F2 · Clonar look | Estimar a receita a partir de quadros de referência: pares (antes/depois) e sem pares (só o look de outro filme) | Erro em validação disjunta, recusa quando os controles não bastam. **Pares concluído; só referência é protótipo**: [CLONAR.md](CLONAR.md) |
| F3 · Log de câmera e ACES | Entradas log (por fabricante, com tabelas publicadas), superbrancos, ACES | Validação contra documentos dos fabricantes e OCIO. **Log concluído para 7 espaços; ACES pendente**: [LOG.md](LOG.md) |
| F4 · Primária e secundária (receita v2) | Lift/gamma/gain, curvas, balanço, HSL por faixa, chaves | Vetores e paridade Python/painel/LUT. **Primeira parte feita**: balanço de branco e ASC CDL, migração, clonar com balanço ([receita-v2.md](receita-v2.md)). **Segunda parte feita**: curvas de tom e de matiz na receita v3 ([receita-v3.md](receita-v3.md)). **Terceira parte feita**: secundárias com chave na v4 e painel visualizando v2 a v4 ([receita-v4.md](receita-v4.md)). **Quarta parte feita**: painel edita curvas e secundárias, com prévia em GPU ([DASHBOARD.md](DASHBOARD.md#editores-de-curvas-e-secundárias-com-prévia-em-gpu-14122026)). **Quinta parte feita**: temperatura e tint por adaptação de Bradford na receita v5 ([receita-v5.md](receita-v5.md)) |
| F5 · Casamento entre planos | Igualar planos da mesma cena e câmeras diferentes, estabilidade temporal | Erro entre planos e cintilação medidos. **Câmeras por carta concluído no sintético**: [CASAR-CAMERAS.md](CASAR-CAMERAS.md) |
| F6 · Painel de vídeo | Quadros do filme, waveform, vectorscope, lista de planos | Paridade com o motor, teclado. **Primeira parte feita (Fase B.1)**: estúdio local abre os vídeos de uma pasta, quadro com a conversão do motor e lista de planos ([ESTUDIO.md](ESTUDIO.md)) |
| F7 · Editores | Kdenlive/MLT (rgba64), Resolve, Premiere | Evidência de render por versão |

## Plano de evolução aprovado em 19/12/2026

O dono escolheu o cenário moderado, em quatro fases com portão:

| Fase | Trabalho | Portão |
|---|---|---|
| A · Medir em material real | Carta de cor gravada nas quatro câmeras; casar-cameras, D-Log e clonar sobre ela e sobre 10 planos do curta; tempo atual por plano | ΔE2000 médio ≤ 3 (10 bits) e ≤ 5 (8 bits); D-Log da Pocket 4 confirmado ou corrigido |
| B · Filme no painel, executável | Estúdio local, lista de planos, referência ao lado, receita por plano, LUT por plano, empacotamento Windows | Colorir 10 planos do curta e exportar as LUTs sem sair do VanGogh |
| C · Clonar com o motor inteiro (**curvas feitas em 22/12, igualar planos e render do filme em 23/12**, falta par de câmera real) | Pares estimando curvas e CDL; só referência restrito ao recuperável; casamento entre planos; NumPy opcional | p95 ≤ 4 códigos (10 bits) em looks com curvas, em pares reais |
| D · Editores | Resolve: DCTL (Studio) e .cube (gratuito), script por plano; Premiere: .cube no Lumetri; Kdenlive como está | Render do editor ≤ 2 códigos da referência em 10 bits |

Parar de adicionar controles de cor até A e B fecharem.

## Situação em 12/12/2026

| Etapa | Situação | Evidência |
|---|---|---|
| P0 | **Concluída.** Pilotos reproduzidos no Linux. Sondas do Kdenlive reproduzidas no Windows com 0 campos diferentes da referência | [evidencias/P0.md](evidencias/P0.md) |
| P1 | **Concluída.** Receita v1, leitor estrito, hash canônico, migração de preview/0, identidade, Sol de trigo, alvo do piloto, 30 recusas compartilhadas com o painel | [receita-v1.md](receita-v1.md), [test_receita.py](../test_receita.py) |
| P2 | **Concluída.** Motor, medição e ajuste em `vangogh/` sem mudar resultados históricos. `propor_receita` devolve receita v1, ajuste, validação disjunta e veredito. `vangogh/pilha.py` separa item, visual e exceção, com revisões, desfazer e refazer | [ARQUITETURA.md](ARQUITETURA.md), [test_ajuste_pilha.py](../tests/test_ajuste_pilha.py) |
| P3 | **Concluída para SDR D65.** CUBE + manifesto com hashes e guarda contra aplicação dupla. Sete espaços (BT.709, BT.2020, P3; linear, sRGB, OETF BT.709, BT.1886) validados contra tabelas publicadas, zscale e OCIO. LUT para sinal codificado comprovada no FFmpeg e no MLT em rgba64. Fora do escopo por ora: PQ/HLG, ACES e adaptação cromática; rgba do MLT em RE-05 | [ESPACOS-DE-COR.md](ESPACOS-DE-COR.md), [LUT.md](benchmarks/LUT.md), [pendências](research/PENDENCIAS-ENGENHARIA-REVERSA.md) |
| P4 | **Concluída no Chromium.** Painel renderiza pela cadeia v1 com sRGB e bate com o Python em 0 de 13.824 canais; abre imagem local sem rede; histórico com desfazer/refazer e restauração exata; intensidade; hash canônico igual ao do Python; tudo alcançável por teclado. Falta Firefox/Safari, leitor de tela, waveform e vectorscope | [DASHBOARD.md](DASHBOARD.md), [evidência](evidencias/p4-painel-chromium.json) |
| P5 | **Concluída na CLI para PNG.** Plano com previsão de diferenças, aplicação atômica sem sobrescrever, conflito se o original mudar, cancelamento sem arquivo parcial, manifesto e reversão. Pixels iguais ao motor e ao painel. NumPy opcional, 19× a 31× mais rápido com os mesmos bytes. Falta agrupamento por câmera e iluminação, exceções por item e outros formatos | [LOTE.md](LOTE.md) |
| F1 | **Concluída para SDR BT.709 D65.** `video-sondar`, `video-planos`, `video-aplicar`; identidade exata em 10 bits, Sol de trigo até 2 códigos da referência, inversora sem o desvio do swscale, planos sintéticos exatos. Linux (FFmpeg 6.1.1) e Windows (FFmpeg 8.1.1 do Kdenlive). HDR, 2020 e log recusados | [VIDEO.md](VIDEO.md) |
| F2 | **Modo pares concluído**: `clonar --antes --depois` recupera a receita com erro ≤ 0,003 em 16 de 16 casos (4:2:2, grão, quatro codecs) e recusa 4 de 4 looks fora da v1. **Modo só referência é protótipo**: exato com o mesmo conteúdo, enviesado pelo conteúdo quando ele muda; nunca diz "aceito" | [CLONAR.md](CLONAR.md) |
| F3 | **Log de câmera concluído** para ARRI LogC3/LogC4, Sony S-Log3 (S-Gamut3 e .Cine), Panasonic V-Log, RED Log3G10 e DaVinci Intermediate: cinza 18 % e matrizes dos fabricantes conferidos, curvas iguais ao OCIO. LUT log → Rec.709 com política de altas luzes `suave`; 65³ erra p99 ≤ 4,5 códigos no FFmpeg. ACES e HDR pendentes | [LOG.md](LOG.md) |
| F3b · Câmeras do projeto (13/12) | **Concluído com limitações.** Superbrancos Sony preservados por LUT de domínio 0..1,1 (clipe real A7 IV: erro 16,9 → 0,04 códigos). S-Log2/S-Gamut e DJI D-Log/D-Gamut (X9) conferidos com colour-science; D-Log da Pocket 4 compatível com as LUTs oficiais, mas não comprovado. Cadência 29,97/59,94 → 23,976 por conformar (sem recodificar), descartar ou interpolar | [VIDEO.md](VIDEO.md), [CADENCIA.md](CADENCIA.md), [CAMERAS.md](CAMERAS.md) |
| F5 (parcial) | **Casamento entre câmeras por carta**: matriz 3×3 em luz linear, validação deixando uma cor de fora, LUT com o look composto. Sintético: carta nunca vista de 89,5 → 1,2 códigos. Plano comum (sem carta) só estima ganho por canal. Falta material real com carta e a estabilidade entre planos | [CASAR-CAMERAS.md](CASAR-CAMERAS.md) |
| F4 (parte 1) | **Receita v2 com balanço de branco e ASC CDL.** Migração da v1 sem mudar bits; CDL igual ao OCIO em 2e-5; LUT 65³ a menos de 2 códigos; `clonar --balanco` recupera ganhos (v1 38,6 → v2 1,9 códigos no p95). Faltam curvas, secundárias e o painel em v2 | [receita-v2.md](receita-v2.md) |
| F4 (parte 2) | **Receita v3 com curvas** (porte do FilmCraft, MIT). Tom (master, R, G, B), matiz vs matiz/sat/luma e luma vs sat; paridade com o FilmCraft 2e-7; LUT 65³ com máx 0,9 código; manifesto com fidelidade medida. Casamento por faixas do FilmCraft medido e não adotado | [receita-v3.md](receita-v3.md) |
| F4 (parte 3) | **Receita v4 com secundárias** (chave por matiz, saturação e luma, até 8 camadas). Painel lê e desenha v1 a v4 com hash e pixels idênticos ao Python (0 de 23.040 canais diferentes); Chromium 19 de 19. Corrige o lote rápido, que errava receitas v2 com balanço | [receita-v4.md](receita-v4.md) |
| F4 (parte 4) | **Editores no painel**: curvas de tom e de matiz, secundárias com conta-gotas e "ver chave", balanço R/B. Prévia ao vivo em WebGL2 por LUT 33³ e exato ao soltar. Prévia GPU = LUT simulada (0 códigos); exato = Python (0 códigos); Chromium 29 de 29 | [DASHBOARD.md](DASHBOARD.md) |
| F4 (parte 5) | **Temperatura e tint com adaptação de Bradford** (receita v5). Medido com carta espectral: a 2.700 K, ganhos por canal deixam ΔE2000 médio 8,2 (máx. 31); Bradford 2,2 (máx. 5,1). Painel com temperatura em mired, tint e conta-gotas de branco; Chromium 31 de 31 | [receita-v5.md](receita-v5.md) |
| F4 (parte 6) | **Scopes**: waveform de luma, parade RGB e vectorscope com alvos de 75 % e linha de pele, do sinal exibido em Y'CbCr BT.709. 24 ms por quadro 960 × 540 com todos os pixels; 12 ms amostrado durante a prévia GPU. Chromium 35 de 35 | [DASHBOARD.md](DASHBOARD.md) |
| B.1 · Estúdio local (19/12) | **Filme dentro do painel.** `python -m vangogh estudio --pasta`: servidor só desta máquina e só leitura; lista vídeos, abre quadro com a conversão do motor (0 códigos entre API e canvas; ≤ 1 código contra `quadros_rgb`), lista planos. Exibição ainda sRGB 8 bits |
| B.2 · Referência e LUT por plano (19/12) | Referência fixa ao lado (resultado atual ou still de arquivo); exportar LUT, manifesto e receita do plano para `<pasta>/vangogh/`, protegido por token; LUT igual byte a byte à da CLI | [ESTUDIO.md](ESTUDIO.md), [evidência](evidencias/b2-estudio-chromium.json) |
| B.3 · Receita por plano (19/12) | Projeto do filme em `vangogh/projeto.json`: guardar, reabrir ao trocar de plano, aplicar aos planos sem receita, exportar LUTs em lote | [ESTUDIO.md](ESTUDIO.md), [evidência](evidencias/b3-estudio-chromium.json) |
| B.4 · Exibição Rec.709 (19/12) | Painel exibe o vídeo em BT.1886 e os scopes medem códigos Rec.709 (escala com 64 a 940 em 10 bits); paridade JS/Python em vetor próprio | [ESTUDIO.md](ESTUDIO.md), [evidência](evidencias/b4-estudio-chromium.json) |
| B.5 · Executável Windows (19/12) | `VanGogh-Estudio.exe` (PyInstaller, FFmpeg fora do pacote); medido em 3 clipes reais do curta; corrigidos contador de superbrancos e salto de quadro (D68) | [ESTUDIO.md](ESTUDIO.md), [evidência](evidencias/b5-executavel-windows.json) |
| D.1 · Pacote para editores (19/12) | `python -m vangogh editores` e botões no painel: uma LUT por plano no dialeto do Resolve (LUT_3D_INPUT_RANGE, até 1,1) ou do Premiere (TITLE e tamanho, 0..1), índice `pacote.json` e script do console do Resolve que põe a LUT de cada plano no nó 1, numa versão local "VanGogh". Números iguais aos do motor (OCIO lê os dois dialetos com erro < 1e-7). **Falta medir no Resolve e no Premiere reais** | [EDITORES.md](EDITORES.md), [evidência](evidencias/d1-editores-chromium.json) |
| P6 a P8 | Substituídas por F2 a F7 | — |

## Validação de precisão por consumidor

Os [ensaios de Kdenlive](kdenlive/ENSAIOS.md) mostram por que P3 e P7 devem medir níveis, erro e metadados separadamente. Aplicar a [matriz de aceite por fase](kdenlive/DIRETRIZES.md) sem vincular o núcleo a um editor.

## Primeira entrega de engenharia

1. Propor `docs/receita-v1.md`, `examples/identity.json` e `examples/wheat.json`. Registrar a conversão do `vangogh.preview/0` gerado no painel. A imagem não faz parte do JSON.
2. Criar testes antes do parser. Usar preto, cinza 18%, branco, primárias e cores fora da grade. Tratar parâmetros ausentes, valores não finitos, versões futuras e etapas desconhecidas.
3. Modelar versão, domínio de entrada e saída, revisão, operações ordenadas, parâmetros, intensidade e proveniência. Separar o relatório de erro e o vínculo ao item da receita compartilhada. Não guardar caminhos absolutos no documento portátil.
4. Provar que abrir, salvar e reabrir conserva o resultado. Para P1, manter domínio limitado ao RGB linear com primárias sRGB, pivô 0,18 e três controles globais. Propor migração explícita para outros domínios.
5. Abrir uma PR pequena com o contrato e testes. Deixar integrações e reescrita do motor para as fases próprias.

## Regras de comportamento

- **Separação.** O balanço de branco e a exposição de aquisição pertencem ao item. Uma mudança criativa de luminosidade pertence à receita. Identificar a intenção antes de propagar.
- **Intensidade.** Calcular sempre contra a revisão inicial do item. Zero preserva a entrada, cem aplica a receita inteira. Especificar a interpolação e provar que a segunda aplicação não acumula.
- **Reversão.** Congelar identificador de revisão, parâmetros e exceções antes da prévia. Se o item mudar, interromper a aplicação nele, mostrar o conflito e oferecer nova prévia. Confirmar por lote e oferecer reversão seletiva.
- **Cache.** Usar assinatura da mídia, domínio, revisão, ordem, exceções, versão do motor, LUT e destino. Invalidar somente itens afetados. Marcar proxies com transformações já aplicadas.
- **Incerteza.** Separar correspondência de duas áreas, ajuste de uma transformação observável e sugestão a partir de uma imagem isolada. Exibir o erro residual. Uma aproximação recusada precisa de revisão manual.
- **Dados.** Trabalhar localmente por padrão. Logs públicos usam IDs de ensaio e dados sintéticos. Guardar mídia e metadados de clientes exclusivamente em ambientes autorizados.

## Programa de melhoria e validação

| Tema | Experimento | Evidência para decidir |
|---|---|---|
| Zonas tonais | Quatro regiões com transições suaves em luminância logarítmica e tratamento explícito de preto | Rampa monotônica, continuidade, neutralidade e efeito localizado |
| Matizes | Ajustar primeiro um setor e depois dois. Testar passagem angular por 0° | Erro nos limites e nas cores vizinhas, atenção à pele e aos verdes |
| Correspondência | Amostrar áreas equivalentes, excluir pixels recortados e comparar dispersão | Recusar regiões ambíguas e medir estabilidade nas tomadas seguintes |
| Consistência temporal | Um ajuste por plano e comparação ao redor de cortes | Oscilação, quadros de transição, exceções em mudanças de luz |
| Desempenho | Comparar referência, vetorização e candidato nativo em 1080p e 4K | Registrar hardware, memória, latência mediana e p95, imagens por segundo e erro |
| Aprendizado | Comparar contra ajuste analítico com divisão por evento, sem repetir sessões entre conjuntos | Tempo até aprovação, correções manuais, rejeições e erro em eventos inéditos |

Começar com SDR conhecido. Manter Log, HDR, gamut amplo e perfis de impressão como pesquisas separadas até existirem transformações, visualização e ensaios adequados. Avaliar pele, vestido branco, sombras profundas e luz mista com material autorizado. Medir antes e depois do codec. Registrar erro máximo e p95 por região, clipping, tempo e revisão humana. Estabelecer limites para cada destino antes do ensaio. O limiar sintético do piloto não é critério de aprovação artística.

Cada entrega deve informar versão, comando, entrada reproduzível, resultado, limites e forma de desfazer. Atualizar [o checkpoint](RETOMADA.md) no mesmo PR.
