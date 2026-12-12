# VanGogh Color Manager

[![Testes de cor](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml/badge.svg)](https://github.com/theobarros22/vangogh-color-manager/actions/workflows/testes.yml) · [Apache 2.0](LICENSE) · [Como contribuir](CONTRIBUTING.md)

**VanGogh Color Manager** é um projeto aberto para criar, comparar e reutilizar tratamentos de cor em fotografia e vídeo. A proposta é aprovar um visual em uma referência e aplicá-lo a uma sequência ou lote, preservando as correções individuais de cada câmera, foto ou plano.

Imagine uma cerimônia filmada por duas câmeras e fotografada entre a luz da janela e a iluminação do salão. Cada imagem recebe sua correção técnica. O visual aprovado une o conjunto. Quando uma foto precisa de outro ajuste, a exceção fica vinculada a ela. Essa é a experiência que queremos construir.

![Painel experimental com comparação lado a lado, controles de exposição, contraste, saturação e histograma RGB](docs/painel.png)

## Comece por aqui

**[Checkpoint e prompt para o próximo agente](docs/RETOMADA.md)** · [Plano de trabalho e melhorias](docs/PLANO.md) · [Estudo técnico e validação](docs/ESTUDO.md) · [Desenho do dashboard](docs/DASHBOARD.md) · [Integrações com DaVinci Resolve, Premiere Pro, Cine Studio e Proofer Studio](docs/INTEGRACOES.md)

O próximo agente começa reproduzindo os ensaios de referência (P0). A primeira entrega de implementação é definir e validar o formato da receita de cor v1 (P1).

**[Estudo do Kdenlive 26.08.3](docs/kdenlive/README.md)** · [Ensaios com LUT e rampa de 10 bits](docs/kdenlive/ENSAIOS.md) · [Diretrizes para o próximo agente](docs/kdenlive/DIRETRIZES.md)

## Experimente agora

1. Baixe o [ZIP da main](https://github.com/theobarros22/vangogh-color-manager/archive/refs/heads/main.zip) e extraia a pasta.
2. Abra [dashboard/index.html](dashboard/index.html) no navegador local. O GitHub mostra o código quando o arquivo é aberto no site.
3. Mova a divisão entre original e ajuste, escolha um dos quatro visuais e altere os três controles. Observe o histograma e a taxa de pixels fora da faixa.
4. Use **Baixar receita** para salvar os ajustes em JSON. **Zerar** restaura a identidade.

A prévia é local e usa uma cena sintética. O código JavaScript calcula as cores no navegador. O ajuste automático em Python ainda é um experimento separado. A interface não importa mídia, não salva projetos e não instala plugins.

## Rode os experimentos

Python 3.10 ou mais recente, sem pacotes adicionais. O último comando também requer FFmpeg com o filtro `lut3d` no PATH.

```sh
python -m unittest -v
python setores.py
python piloto.py
```

O [piloto global](piloto.py) estima exposição, contraste e saturação a partir de uma carta de cores antes e depois do tratamento. O [ensaio de setores](setores.py) testa se um controle adicional reduz o erro e rejeita uma aproximação insuficiente. As LUTs do ensaio são temporárias.

## Direção do produto

Queremos um motor independente, com caminhos de integração para fotografia, edição de vídeo, DaVinci Resolve e Adobe Premiere Pro. O primeiro objetivo é medir se o resultado sobrevive à passagem de um ambiente para outro. A versão atual é experimental. Os plugins e a validação com imagens reais continuam em planejamento.

[Discussões](https://github.com/theobarros22/vangogh-color-manager/discussions) · [Relatar um problema](https://github.com/theobarros22/vangogh-color-manager/issues/new/choose) · [Pull requests](https://github.com/theobarros22/vangogh-color-manager/pulls)
