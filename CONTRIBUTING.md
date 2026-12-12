# Como contribuir

Para propor um fluxo de trabalho, abra uma [discussão](https://github.com/theobarros22/vangogh-color-manager/discussions). Para um erro reproduzível ou um experimento com critério de aprovação, abra uma [issue](https://github.com/theobarros22/vangogh-color-manager/issues/new/choose).

1. Crie um fork e uma branch curta a partir da `main` atual.
2. Registre o comportamento anterior e escreva um teste que separe o resultado esperado de uma aproximação ruim.
3. Rode `python -m unittest -v` e `node --test dashboard/receita.test.js`. Testes novos vão em `tests/<área>/`. Pesquisa executável vai em `research/`, e os resultados ficam em `research/findings/` sem sobrescrever execuções anteriores. Ao mudar o contrato da receita, atualize [docs/receita-v1.md](docs/receita-v1.md), os vetores em `vetores/` e os dois leitores no mesmo PR. Para mudanças de cor, rode `python setores.py` e `python piloto.py` com FFmpeg instalado. Para interface, teste teclado, larguras reduzidas, comparação, reset e receita.
4. Abra uma pull request para `main` com objetivo, comandos, resultados e limitações. Informe o domínio das cores e a versão do editor quando pertinente. A revisão acontece pelo GitHub.

Use exemplos sintéticos ou dados redistribuíveis com origem e permissão documentadas. Deixe mídia de clientes, arquivos de projeto privados, segredos, dados de terceiros, SDKs com distribuição restrita, LUTs comerciais e modelos sem autorização fora do repositório. Remova metadados identificáveis de capturas.

Ao propor uma integração, apresente um teste de identidade e um caso não neutro com comparação numérica. Se o aplicativo não estiver disponível, registre o teste como pendente.

O projeto utiliza a [licença Apache 2.0](LICENSE). Envie apenas contribuições que você tenha autorização para licenciar nesses termos.
