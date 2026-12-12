# 🧠 AI Brain: Handover de Contexto

**Projeto** [theobarros22/vangogh-color-manager](https://github.com/theobarros22/vangogh-color-manager) · **Branch de referência** [main](https://github.com/theobarros22/vangogh-color-manager/tree/main) · **Licença** Apache 2.0

## 🎯 Objetivo

Permitir que uma equipe aprove um tratamento de cor e o reutilize em fotos e vídeos sem perder os ajustes específicos de cada imagem. O primeiro marco é conseguir salvar, reabrir e reproduzir a mesma receita de cor.

## 🛑 Regras e parâmetros definidos

- A pesquisa e as diretrizes ficam registradas aqui. O agente receptor assume a implementação em uma branch própria.
- Manter o motor independente dos editores e separar resultados medidos de hipóteses.
- Publicar apenas código, dados e documentação que possam ser redistribuídos. Manter materiais privados e binários de terceiros fora do repositório.

## 💾 Estado atual em 12 de dezembro de 2026

A etapa de pesquisa produziu um estudo estático, dois ensaios numéricos, sete testes e um painel navegável de demonstração. A [base experimental cdf6b7c](https://github.com/theobarros22/vangogh-color-manager/commit/cdf6b7c12eb057e11d3c4b6098ae44acac648d5e) passou na [execução de referência](https://github.com/theobarros22/vangogh-color-manager/actions/runs/48979430068). O plano foi acrescentado depois. Sempre iniciar pela main atual para incluir estes documentos.

A pesquisa está encerrada nesta entrega. O próximo agente assume a construção. Não há plugin instalado, núcleo de produção, contrato v1, suporte RAW validado ou serviço remoto. Os experimentos públicos podem ser reproduzidos sem software proprietário.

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

Copie o prompt abaixo para a sessão de implementação.

```text
Assuma a implementação do VanGogh Color Manager a partir da main atual de https://github.com/theobarros22/vangogh-color-manager. Comece em docs/RETOMADA.md e siga a ordem de leitura indicada. Confira a branch, o HEAD e alterações locais. Preserve trabalhos em andamento. Trabalhe em branch própria e abra uma PR focada.

Primeiro reproduza P0 com python -m unittest -v, python setores.py e python piloto.py. O último precisa de FFmpeg com lut3d. Abra dashboard/index.html no navegador e confira o formato que o botão Baixar receita produz. Registre versões e qualquer divergência.

Sua primeira entrega é P1 de docs/PLANO.md. Especifique a receita v1, dê exemplos de identidade e do visual Sol de trigo, teste entradas inválidas e implemente a leitura e migração explícita de vangogh.preview/0. Valide que salvar e reabrir mantém os parâmetros e o resultado nos vetores de referência. Documente as decisões e atualize este checkpoint com testes e próximos passos.

Preserve a independência do núcleo em relação aos editores. Consulte docs/INTEGRACOES.md antes de fechar o contrato. Mantenha os plugins como etapas futuras. Use somente código e dados redistribuíveis. Não publique mídia de clientes, credenciais, SDKs restritos ou arquivos internos de outros produtos. Diferencie resultados medidos de hipóteses. Entregue o link da PR e informe o que ainda falta validar.
```
