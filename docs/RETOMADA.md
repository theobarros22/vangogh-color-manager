# 🧠 AI Brain: Handover de Contexto

**Projeto** [theobarros22/vangogh-color-manager](https://github.com/theobarros22/vangogh-color-manager) · **Branch de referência** [main](https://github.com/theobarros22/vangogh-color-manager/tree/main) · **Licença** Apache 2.0

## 🎯 Objetivo

**Color grading de filmes** (decisão do dono, 12/12/2026): clonar um look de referência, criar looks, controlar todos os aspectos de cor e exportar LUT para editores, preservando os ajustes de cada plano. Fotografia não é objetivo. O primeiro marco é conseguir salvar, reabrir e reproduzir a mesma receita de cor.

## 🛑 Regras e parâmetros definidos

- A pesquisa e as diretrizes ficam registradas aqui. O agente receptor assume a implementação em uma branch própria.
- Manter o motor independente dos editores e separar resultados medidos de hipóteses.
- Publicar apenas código, dados e documentação que possam ser redistribuídos. Manter materiais privados e binários de terceiros fora do repositório.

## 💾 Estado atual em 12 de dezembro de 2026

A pesquisa produziu um estudo estático, dois ensaios numéricos, um painel de demonstração e o [estudo do Kdenlive](kdenlive/README.md). As PRs 2 (Kdenlive) e 3 (P0, P1, P2 inicial) estão na main. A branch `claude/project-thread-noa6xv` carrega o fechamento de P2 e a primeira parte de P3.

- **P0 concluída.** Pilotos, testes e sondas do Kdenlive reproduzidos sem divergência. [Evidências](evidencias/P0.md).
- **P1 concluída.** [Receita v1](receita-v1.md) em [vangogh/receita.py](../vangogh/receita.py), exemplos em [examples/](../examples/), vetores e recusas em [vetores/](../vetores/).
- **P2 concluída.** Motor, medição, ajuste com veredito (`propor_receita`), pilha item/visual/exceção com revisões, CLI. [Arquitetura e decisões](ARQUITETURA.md).
- **P3 concluída para SDR D65.** `exportar-lut` com `--entrada/--saida` gera LUT para sinal codificado, com manifesto. Sete espaços validados ([ESPACOS-DE-COR.md](ESPACOS-DE-COR.md)). No MLT só rgba64 é correto ([LUT.md](benchmarks/LUT.md), RE-05).
- **Precisão.** [Linha de base](benchmarks/PRECISAO.md): float32 para processar e float64 como referência. O modelo reproduz os níveis do MLT. O desvio de 3 códigos vem do swscale (branco 0,99615), e não da LUT. Ferramentas de pesquisa e pedidos ao agente de engenharia reversa em [docs/research](research/FERRAMENTAS.md).
- **P5 (lote de PNG) concluída na CLI**, infraestrutura para sequências de quadros. [LOTE.md](LOTE.md).
- **P4 concluída no Chromium.** Painel com a mesma cadeia do motor (0 canais diferentes do Python), imagem local sem rede, histórico com desfazer/refazer, intensidade e hash canônico. [DASHBOARD.md](DASHBOARD.md).

- **F1 (pipeline de vídeo) concluída para SDR BT.709**, na branch `claude/video-pipeline`, empilhada sobre a PR 4: `video-sondar`, `video-planos`, `video-aplicar`, testes no Linux e no FFmpeg 8.1.1 do Kdenlive. [VIDEO.md](VIDEO.md).

- **F2 (clonar look)**: modo pares concluído e modo só referência como protótipo, na branch `claude/f2-clonar`, empilhada sobre a PR 6. [CLONAR.md](CLONAR.md).

- **F3 (log de câmera)**: 9 espaços de câmera como entrada (inclui S-Log2 e DJI D-Log X9), LUT log → Rec.709 com política de altas luzes. [LOG.md](LOG.md).
- **Câmeras do projeto (13/12)**: superbrancos Sony preservados (`--superbrancos`), cadência 29,97/59,94 → 23,976 ([CADENCIA.md](CADENCIA.md)), casamento entre câmeras por carta ([CASAR-CAMERAS.md](CASAR-CAMERAS.md)). Estudo das câmeras em [CAMERAS.md](CAMERAS.md).

Não há plugin, HDR, ACES nem receita com balanço de branco ou curvas. Sol de trigo usa saturação 0,97 (painel). O alvo do piloto e dos ensaios do Kdenlive usa 0,78. São receitas diferentes.

## Ordem de leitura

1. [Visão geral e comandos](../README.md)
2. [Estudo, evidências e limitações](ESTUDO.md)
3. [Plano de trabalho e critérios de aceite](PLANO.md)
4. [Dashboard e interface](DASHBOARD.md)
5. [Integrações com produtos e editores](INTEGRACOES.md)
6. [Contribuição e regras de publicação](../CONTRIBUTING.md)

## Complemento de pesquisa do Kdenlive

Leia o [estudo](kdenlive/README.md), os [ensaios reproduzíveis](kdenlive/ENSAIOS.md) e as [diretrizes com prompt](kdenlive/DIRETRIZES.md). A medição é do MLT e FFmpeg da distribuição Windows. A integração gráfica continua pendente. Preserve a ordem das fases do plano.

## 🚀 Próxima ação para o agente receptor

```text
Continue a implementação do VanGogh Color Manager em https://github.com/theobarros22/vangogh-color-manager. O produto é color grading de FILMES, não de fotos. Confira a main e as PRs abertas (até a PR 10, tudo mesclado na main). Leia docs/RETOMADA.md, docs/PLANO.md (ordem F1-F7), docs/VIDEO.md, docs/CLONAR.md, docs/LOG.md, docs/CAMERAS.md, docs/CADENCIA.md, docs/CASAR-CAMERAS.md, docs/ARQUITETURA.md e docs/ESPACOS-DE-COR.md.

Rode python -m unittest -v (requer FFmpeg com zscale, lut3d e scdet), node --test dashboard/receita.test.js dashboard/painel.test.js e python -B research/benchmarks/video.py.

Continue F4 (docs/receita-v2.md e docs/receita-v3.md: balanço de branco, ASC CDL e curvas de tom e de matiz já existem no Python, com migração e clonar --balanco): (feito: secundárias na receita v4, painel visualizando v1 a v4 e editores de curvas e secundárias com prévia em GPU, docs/DASHBOARD.md) feito também: temperatura e tint por adaptação de Bradford, receita v5, docs/receita-v5.md. Também feito: scopes (waveform, parade, vectorscope; dashboard/scopes.js). Plano aprovado em 19/12 (docs/PLANO.md, cenário moderado: fases A a D). Fase B.1 feita: estúdio local (docs/ESTUDIO.md, python -m vangogh estudio --pasta). B.2 feita: referência ao lado e LUT por plano (POST /api/lut com token). B.3 feita: receita por plano no projeto do filme (vangogh/projeto.json) e LUTs em lote. B.4 feita: exibição Rec.709 BT.1886 e scopes em códigos de vídeo. B.5 feita (PR 21): executável Windows (empacotar/, docs/ESTUDIO.md), medido nos 3 clipes reais, com contador de superbrancos e salto de quadro (D68) corrigidos. D.1 feita: pacote para editores (docs/EDITORES.md, python -m vangogh editores, D69-D71): LUT por plano nos dialetos do Resolve e do Premiere e script do console do Resolve. Próximo: medir D.1 no Resolve/Premiere do dono; DCTL (D.2); Cinelume avaliado em outra thread. Fase A espera a carta gravada pelo dono. Depois, F5: casamento entre planos (o casamento entre câmeras por carta já existe) e o teste com carta nas quatro câmeras.

Acompanhe RE-01, RE-02 e RE-05. Não altere resultados históricos. Não publique mídia privada nem binários de terceiros. Atualize este checkpoint, docs/PLANO.md e as evidências no mesmo PR.
```
