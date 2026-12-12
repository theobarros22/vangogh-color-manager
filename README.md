# VanGogh Color Manager

VanGogh Color Manager é um projeto aberto para criar, comparar e reutilizar tratamentos de cor em fotografia e vídeo.

## A proposta

Aprovar um visual em uma referência e aplicá-lo a uma sequência ou a um lote, preservando as correções individuais de cada câmera, foto ou plano.

- **Look aprovado, correções preservadas:** o tratamento criativo é separado das correções técnicas de cada arquivo, para que o mesmo visual funcione em câmeras e condições de luz diferentes.
- **Comparação:** um painel mostra o antes e o depois de cada item do lote.
- **Revisão guiada:** o painel indica onde o resultado precisa de atenção, em vez de exigir que tudo seja conferido à mão.

## Arquitetura

O projeto começa com um **motor independente**, que não depende de nenhum editor. As integrações vêm depois, conectadas ao motor:

- Cine Studio
- Proofer Studio
- DaVinci Resolve
- Premiere Pro

## Estado

Fase inicial. A estrutura do motor ainda será definida.

## Licença

Apache License 2.0. Veja [LICENSE](LICENSE).
