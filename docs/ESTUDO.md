# O que aprendemos sobre tratamento de cor

[Plano de implementação](PLANO.md) · [Integrações](INTEGRACOES.md) · [Retomada](RETOMADA.md)

## Referência e limites

Análise estática local do Daylight 7.0.4.26776 para macOS, com REA e Ghidra 12.2. Referências complementares no manual distribuído com o aplicativo, `FL-DL-UG-1055-v70UserGuide.pdf`, páginas impressas 187, 491–495 e 591–603, e nas notas da mesma versão, seção Chromogen ML. O aplicativo não foi iniciado. Não foram medidos o tempo de inferência, a qualidade do modelo ou a execução em ARM64.

O REA identificou 1.160 inícios de função em quatro fatias Intel. A contagem divide-se em 526 para o ajuste, 489 para a biblioteca, 98 para a correção base e 47 para a carta. O conector do Ghidra no ambiente de origem recusou Mach-O. A leitura direta no Ghidra permitiu cruzar as entradas das funções de origem de 44 referências selecionadas. São indicadores estruturais, sem estimativa de cobertura funcional.

| Observação | Evidência | Decisão para o projeto |
|---|---|---|
| Correção técnica e visual criativo têm objetivos diferentes | O guia descreve um espaço interno linear da correção base e controles em quatro zonas. A construção do visual opera com etapas ordenadas e canais oponentes. | Separar compensação técnica, visual do grupo e exceção individual. Registrar ordem, domínio e versão. |
| Igualar duas áreas é um fluxo específico | A ferramenta de correspondência amostra uma região da origem tratada e outra do destino. | Medir média, dispersão e recorte. Uma amostra neutra pode orientar um ajuste local, sem determinar toda a curva. |
| É possível medir uma transformação conhecida | O gerador de carta descreve uma referência de meia precisão. O módulo de ajuste decodifica a carta processada e monta pares de amostras. | Gerar cartas próprias e medir o que a transformação faz com valores conhecidos. |
| Existe uma rota de inferência | O ajuste referencia pacotes de modelo, descrições das etapas e carregamento dinâmico do ONNX Runtime. As notas descrevem três complexidades de LUX v1. | Comparar um ajuste determinístico com uma futura abordagem aprendida. A rede, o treinamento e os pesos permanecem desconhecidos. |
| A análise gera parâmetros | O componente descreve a devolução de metadados e a remoção de operações quase neutras. | Separar estimativa, revisão e aplicação. Manter apenas os controles que fazem diferença mensurável. |

A referência documenta saturação por eixo, mistura entre eixos, dessaturação de altas luzes, reforço de contraste, redução de brilho cromático, coloração de neutros e quatro operações por setor de matiz. Nestas últimas, investigar brilho, saturação, desvio e compressão ou expansão angular. Cada operador novo exige um caso onde melhora o resultado e um caso onde deve ficar neutro.

O estudo sugere que podemos ajustar uma aproximação ao observar uma carta passar por uma pilha conhecida. Uma fotografia isolada contém também a influência de câmera, luz e conteúdo. A recuperação exata de uma edição desconhecida permanece indeterminada. O espaço oponente da referência não foi reproduzido. Os experimentos públicos usam matemática própria, cores sintéticas e nenhum dado extraído do produto.

## Linha de base reproduzível

Execute os [comandos do README](../README.md). O ajuste usa uma grade de 6³ amostras. A validação usa 4.096 cores fora da grade. O gerador do ensaio global usa semente 26776. O de setores usa 7004. A exposição e o expoente são estimados nos cinzas e a saturação é ajustada por mínimos quadrados.

Para cada canal linear `c`, o piloto calcula `t = 0,18 × 2^EV × (c / 0,18)^contraste`. A luminância usa pesos RGB 0,2126, 0,7152 e 0,0722. A saturação interpola a distância entre o canal transformado e essa luminância. O erro de uma amostra é o maior desvio absoluto entre os três canais. O limite de 0,002 para o pior erro foi escolhido para este ensaio. Não representa uma tolerância perceptiva universal.

| Ensaio | Resultado da execução de referência |
|---|---|
| Identidade | Zero controles ativos |
| Alvo global conhecido | −0,45 EV, contraste 1,12, saturação 0,78. Erro máximo inferior a 0,000001 |
| Vermelho seletivo com ajuste global | Erro máximo 0,19367. Recusado |
| Nova amostra com um setor | Selecionou vermelho, força 0,35. Erro máximo caiu de 0,19094 para menos de 0,000001 |
| Dois setores com o modelo de um setor | Erro máximo 0,12068. Recusado |

O teste de setor reduz o canal dominante proporcionalmente à distância até o segundo canal. A família do gerador é conhecida e foi escolhida para testar a seleção. O resultado não estima desempenho em cenas reais.

| LUT tetraédrica no FFmpeg 9.0, RGB de 16 bits | p95 | Máximo |
|---|---:|---:|
| 17³ | 0,001329 | 0,001635 |
| 33³ | 0,000488 | 0,000732 |
| 65³ | 0,000074 | 0,000331 |

Escolher o menor tamanho aprovado por receita. Incluir pontos próximos a transições. O cenário mediu interpolação e quantização, sem câmera, codec de entrega ou tela.

## Evidência dos consumidores

- **Vídeo.** Em teste externo com filtros de um motor de edição, 12 faixas Y neutras em 1080p 4:2:0 tiveram erro de até um nível com uma LUT de ganho no sinal. A substituição por identidade e o desligamento por plano mantiveram os 12 níveis. Falta validar cores, transferência e mídia real.
- **Foto.** Seis testes externos em Rust verificaram a mescla parcial de parâmetros, incluindo preservação de exposição, recorte e balanço de branco. Uma troca completa de preset pode remover correções anteriores. A dependência de revelação estava sem fontes no checkout estudado. Nenhum resultado de pixels RAW foi validado.

Esses ensaios externos orientam requisitos. Não integram a suíte pública nem exigem acesso aos projetos de origem. Não redistribuímos arquivos proprietários, saídas de descompilação, modelos de terceiros ou dados de clientes.
