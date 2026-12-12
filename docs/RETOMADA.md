# 🧠 AI Brain: Handover de Contexto

**Projeto** [theobarros22/vangogh-color-manager](https://github.com/theobarros22/vangogh-color-manager) · **Branch de referência** [main](https://github.com/theobarros22/vangogh-color-manager/tree/main) · **Licença** Apache 2.0

## 🎯 Objetivo

Permitir que uma equipe aprove um tratamento de cor e o reutilize em fotos e vídeos sem perder os ajustes específicos de cada imagem. O primeiro marco é conseguir salvar, reabrir e reproduzir a mesma receita de cor.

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
- **Painel.** Abre e salva v1, migra preview/0 e recusa receitas que não representa sem perda.

Não há plugin, HDR, ACES, leitura de mídia real ou processamento em lote. Sol de trigo usa saturação 0,97 (painel). O alvo do piloto e dos ensaios do Kdenlive usa 0,78. São receitas diferentes.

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
Continue a implementação do VanGogh Color Manager em https://github.com/theobarros22/vangogh-color-manager. Confira a main, as PRs abertas e a branch claude/project-thread-noa6xv. Leia docs/RETOMADA.md, docs/ARQUITETURA.md, docs/receita-v1.md, docs/ESPACOS-DE-COR.md, docs/benchmarks/LUT.md e docs/DASHBOARD.md.

Rode python -m unittest -v, node --test dashboard/receita.test.js, python setores.py e python piloto.py. Compare com docs/evidencias/P0.md.

Faça P4: ligue o painel à referência. A prévia do painel deve usar a mesma cadeia da receita v1 (receita.js) e a conversão sRGB de ESPACOS-DE-COR.md, conferida pelos vetores compartilhados. Abra uma imagem de teste local sem enviá-la a nenhum servidor, mostre antes/depois, histórico com desfazer/refazer equivalente a vangogh/pilha.py e recusa visível. Meça paridade com o Python em pixels e navegação por teclado.

Acompanhe RE-01, RE-02 e RE-05 em docs/research/PENDENCIAS-ENGENHARIA-REVERSA.md. Não altere resultados históricos. Não publique mídia privada nem binários de terceiros. Atualize este checkpoint, docs/PLANO.md e as evidências no mesmo PR.
```
