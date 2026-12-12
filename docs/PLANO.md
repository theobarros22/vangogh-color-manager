# Plano de produto, implementação e melhoria

[Retomada para agentes](RETOMADA.md) · [Base experimental](ESTUDO.md) · [Dashboard](DASHBOARD.md) · [Integrações](INTEGRACOES.md)

## Objetivo

Criar, comparar e reutilizar um tratamento de cor entre fotos e vídeos sem perder correções locais. O usuário deve conseguir ver o que será alterado, rejeitar a proposta e desfazer um lote. O motor deve identificar quando os controles disponíveis são insuficientes.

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

## Situação em 12/12/2026

| Etapa | Situação | Evidência |
|---|---|---|
| P0 | **Concluída.** Pilotos reproduzidos no Linux. Sondas do Kdenlive reproduzidas no Windows com 0 campos diferentes da referência | [evidencias/P0.md](evidencias/P0.md) |
| P1 | **Concluída.** Receita v1, leitor estrito, hash canônico, migração de preview/0, identidade, Sol de trigo, alvo do piloto, 30 recusas compartilhadas com o painel | [receita-v1.md](receita-v1.md), [test_receita.py](../test_receita.py) |
| P2 | **Concluída.** Motor, medição e ajuste em `vangogh/` sem mudar resultados históricos. `propor_receita` devolve receita v1, ajuste, validação disjunta e veredito. `vangogh/pilha.py` separa item, visual e exceção, com revisões, desfazer e refazer | [ARQUITETURA.md](ARQUITETURA.md), [test_ajuste_pilha.py](../tests/test_ajuste_pilha.py) |
| P3 | **Concluída para SDR D65.** CUBE + manifesto com hashes e guarda contra aplicação dupla. Sete espaços (BT.709, BT.2020, P3; linear, sRGB, OETF BT.709, BT.1886) validados contra tabelas publicadas, zscale e OCIO. LUT para sinal codificado comprovada no FFmpeg e no MLT em rgba64. Fora do escopo por ora: PQ/HLG, ACES e adaptação cromática; rgba do MLT em RE-05 | [ESPACOS-DE-COR.md](ESPACOS-DE-COR.md), [LUT.md](benchmarks/LUT.md), [pendências](research/PENDENCIAS-ENGENHARIA-REVERSA.md) |
| P4 | **Concluída no Chromium.** Painel renderiza pela cadeia v1 com sRGB e bate com o Python em 0 de 13.824 canais; abre imagem local sem rede; histórico com desfazer/refazer e restauração exata; intensidade; hash canônico igual ao do Python; tudo alcançável por teclado. Falta Firefox/Safari, leitor de tela, waveform e vectorscope | [DASHBOARD.md](DASHBOARD.md), [evidência](evidencias/p4-painel-chromium.json) |
| P5 | **Concluída na CLI para PNG.** Plano com previsão de diferenças, aplicação atômica sem sobrescrever, conflito se o original mudar, cancelamento sem arquivo parcial, manifesto e reversão. Pixels iguais ao motor e ao painel. NumPy opcional, 19× a 31× mais rápido com os mesmos bytes. Falta agrupamento por câmera e iluminação, exceções por item e outros formatos | [LOTE.md](LOTE.md) |
| P6 a P8 | Pendentes | — |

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
