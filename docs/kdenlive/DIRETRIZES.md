# Diretrizes para o agente implementador

[Plano principal](../PLANO.md) · [Checkpoint de entrada](../RETOMADA.md) · [Engenharia reversa](README.md) · [Medições](ENSAIOS.md)

## Decisão de arquitetura proposta

O VanGogh mantém uma receita editável independente. A LUT é um derivado de operações globais, vinculada a uma revisão. O Kdenlive é um destino de referência para intercâmbio. Não inserir dependências de Qt, MLT ou FFmpeg no leitor da receita. Não iniciar uma bifurcação do editor para testar uma transformação de cor.

Separar quatro perguntas na interface e nos logs. Qual arquivo e interpretação entraram? Quais transformações foram aplicadas e em que ordem? Em que formato o quadro passou pelo motor? Qual sinal chegou ao arquivo e quais metadados ficaram gravados?

## Entregas e critérios de aceite

| Fase do plano | Trabalho | Evidência mínima |
|---|---|---|
| P0 | Reproduzir os pilotos existentes. Em Windows com a distribuição conferida, repetir [as sondas](ENSAIOS.md). | Versões e resultados por caso. Onde o editor estiver indisponível, registrar não testado sem bloquear os testes portáveis. |
| P1 | Definir a receita v1, migração de preview/0, identidade e Sol de trigo. Delimitar RGB linear, primárias sRGB, D65 e pivô 0,18. | Reabrir conserva parâmetros e vetores. Recusar dados não finitos, ordem ambígua e versões desconhecidas. Não ampliar o contrato só para acomodar um editor. |
| P2 | Garantir funções de referência com precisão explícita. Separar exposição técnica por clipe, visual compartilhado e transformação de saída. | Comprovar que mover operações não comutativas altera o resultado conforme referência. Desfazer restaura a revisão anterior. |
| P3 | Gerar CUBE e manifesto juntos. Testar somente identidade, transformação diagnóstica e receita sintética antes de abrir o escopo. | Validar cardinalidade N³, ordem R mais rápido, domínio, extremos, ponto decimal, hash, interpolação e correspondência entre os dois arquivos. Rejeitar dupla aplicação. |
| P4 | Exibir etapa de amostragem, histograma, waveform, parade e comparação sincronizada. | Uma linha de rampa deve aparecer monotônica. Conferir barras 601 e 709, extremos, pixels negativos e acima do branco. Marcar quando houver amostragem parcial. |
| P5–P6 | Separar visual comum de correções individuais. Vincular cada exportação à mídia original ou a uma exceção explícita. | Mudar um clipe mantém o restante do lote. Trocar a revisão do visual invalida apenas os intervalos dependentes. Incluir cancelamento, restauração e ausência de mídia. |
| P7 | Validar intercâmbio manual no Kdenlive, depois comparar com outros editores. | Arquivos de teste autorizados, projeto reaberto, perfil, parâmetros reais do consumer, quadros decodificados, desvio, avisos e versão por editor. |
| P8 | Estudar rodas, zonas, seleção por cor, máscaras e automação temporal. | Uma máscara deve alterar só a região designada em dois objetos de cor idêntica. Medir tremulação em sequência e avaliar custo no mesmo hardware. |

## Manifesto de intercâmbio proposto para P3

Campos agrupados por finalidade. Estes nomes são sugestões para o agente, sem alterar a versão pública da receita.

- **Origem** — versão do esquema, identificador e revisão da receita, hash da receita canônica e versão do gerador. Sem caminhos absolutos.
- **Entrada e saída** — modelo RGB ou YCbCr, primárias, transferência, branco, matriz quando aplicável, intervalo numérico, faixa de vídeo e localização da conversão. Campo desconhecido gera pedido de interpretação explícita.
- **Transformação** — etapas incorporadas, ordem, espaço de trabalho, modo de interpolação, política para valores fora do domínio e estágio em que aplicar o arquivo. Recusar exportação silenciosa de máscaras, ajustes locais ou variação temporal como LUT global.
- **Artefato** — nome relativo, SHA-256 dos bytes, dimensão, ordem de varredura, precisão e limites da grade. Usar nomes por revisão. Nunca trocar a LUT sob um projeto existente sem confirmação.
- **Relatório do consumidor**, separado do manifesto — editor, versão, tipo de mídia, perfil, formato interno solicitado e observado, codec, formato de pixel, matriz, transferência, faixa reportada e medições. Usar desconhecido quando não observável.

Não enviar uma LUT calculada em RGB linear diretamente para um clipe codificado sem validar o espaço no ponto de aplicação. Se o editor não garantir o domínio, limitar o piloto a uma transformação de códigos declarada. A exportação para outros editores requer testes próprios.

## Painel de validação para o dashboard

`	ext
Projeto / Cena / Revisão           Origem [original | proxy]    [Desfazer]
┌───────────────────┬──────────────────────────────────┬───────────────────┐
│ Mídia e perfil    │ Referência  |  Resultado         │ Ordem de efeitos  │
│ Matriz e faixa    │ Mesmo quadro e mesmo zoom        │ Entrada           │
│ Transferência     │ [Original] [Look] [Entrega]      │ Ajuste individual │
│ Metadados ausentes│ [Divisão] [Diferença ampliada]   │ Visual / Saída    │
├───────────────────┴──────────────────────────────────┴───────────────────┤
│ Waveform / RGB parade / Histograma / Vectorscope       Etapa e amostra  │
│ LUT / revisão / interpolação   Níveis / pico / média   [Validar entrega]│
└─────────────────────────────────────────────────────────────────────────┘
`

O painel mostra separadamente prévia, resultado decodificado e estado da validação. A troca de proxy não deve trocar a receita. Desabilitar selo de validação quando mudar qualquer entrada relevante. Oferecer inspeção textual e por teclado. Se a tela for estreita, manter o quadro visível e recolher as laterais em abas.

## Protocolo manual de P7

1. Gerar uma sequência sintética com rampa, primárias, neutros, bordas saturadas, áreas suaves e dois objetos da mesma cor. Incluir movimento e cortes. Salvar o hash do original.
2. Fixar resolução, frequência de quadro, perfil e interpretação da faixa. Renderizar sem efeito e com identidade usando a mesma configuração. Extrair o XML de render do próprio editor quando disponível. Registrar o que de fato foi observado.
3. Aplicar a LUT 33³ uma vez, tetraédrica, com domínio compatível. Salvar, fechar, reabrir e renderizar. Repetir com a LUT diagnóstica trilinear e tetraédrica para confirmar que o modo persistiu.
4. Repetir com proxy na edição e original na entrega. Em cópia descartável, mover a LUT, substituí-la por outra com o mesmo nome e testar recuperação por hash. Detectar aplicação duplicada em clipe e master.
5. Medir diferenças por canal contra a referência e contra o controle sem efeito. Para reproduzir o ambiente fixo deste laboratório, esperar pico zero em RGB8 RGBA contra FFmpeg e 877 níveis com pico zero em RGBA64 com identidade. Tratar esses números como referência restrita à mesma sonda. Estabelecer tolerâncias separadas antes de testar codecs com perdas.
6. Manter a inversão marcada como divergente até explicar o desvio de três códigos. Não aprovar HDR por extensão de resultados SDR. Se houver divergência, guardar o caso mínimo e permitir retornar à receita anterior sem sobrescrever mídia.

## Prompt de continuidade

`	ext
Assuma a implementação no repositório https://github.com/theobarros22/vangogh-color-manager.
Confira a main atual e as PRs abertas. Leia docs/RETOMADA.md, docs/PLANO.md e docs/kdenlive/README.md, ENSAIOS.md e DIRETRIZES.md na mesma pasta do estudo.
Identifique a primeira fase ainda pendente. Preserve todo o trabalho já feito. Reproduza P0 e, se P1 estiver pendente, entregue primeiro o contrato v1, migração e vetores em uma PR focada. Considere os requisitos de domínio e ordem de operações sem antecipar a implantação de plugins.
Quando alcançar P3, execute os ensaios do Kdenlive em distribuição verificada e registre diferenças em relação à referência. Em P7, teste o editor gráfico antes de anunciar suporte. Não confunda a precisão do arquivo com a precisão interna. Não distribua binários, mídia privada ou código de terceiros. Atualize o checkpoint com evidências, limites, comandos e a próxima ação.
`
