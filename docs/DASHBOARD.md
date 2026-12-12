# Dashboard e experiência de edição

[Voltar ao plano](PLANO.md) · [Abrir o código do protótipo](../dashboard/index.html)

![Prévia do protótipo de cor](painel.png)

## O que o protótipo demonstra

A pasta `dashboard` usa HTML, CSS, JavaScript e Canvas, sem dependências externas. Abra `index.html` localmente com `receita.js` e `studio.js` na mesma pasta. O painel desenha uma paisagem sintética determinística, divide a tela entre original e ajuste, processa sRGB em luz linear, mede pixels fora da faixa antes de limitar a exibição e calcula o histograma RGB da imagem ajustada. A altura do histograma usa escala logarítmica. **Baixar receita** grava uma [receita v1](receita-v1.md). **Abrir receita** lê v1 e migra `vangogh.preview/0`, com aviso.

A escolha do visual substitui os três ajustes. **Zerar** leva à identidade. A divisão muda somente a área visível. A prévia tem resolução fixa de 960 × 540 e não é um monitor de referência calibrado. Não houve conexão com o executor Python.

## Desenho proposto para o produto

```text
┌ Projeto · Grupo atual · Revisão ───── Desfazer · Refazer · Exportar ┐
│ Biblioteca     │ Original      │ Resultado      │ Ajuste do item   │
│ Câmeras        │               │                │ Branco e EV      │
│ Fotos e planos │        Comparação A/B          │ Visual do grupo  │
│ Referências    │               │                │ Etapas e zonas   │
│ Exceções       │ Zoom · Amostras · Diagnóstico  │ Setores e mistura│
├────────────────┴────────────────────────────────┴───────────────────┤
│ Sequência ou lote · miniaturas · aprovados · alertas · excluídos   │
│ Escopos · diferença por região · revisar alterações · aplicar lote  │
└────────────────────────────────────────────────────────────────────┘
```

1. **Biblioteca.** Abrir um projeto local, organizar por câmera, cena e iluminação. Marcar referência e seleção. Mostrar origem, espaço de entrada, transformação já aplicada e status de cada arquivo.
2. **Comparador.** Alternar divisão móvel, lado a lado, imagem inteira e diferença. Manter zoom e posição sincronizados. Permitir amostragem de áreas correspondentes, com indicação da dispersão.
3. **Inspetor.** Distinguir ajuste individual, visual comum e exceção. Cada etapa tem nome, parâmetros, escopo, controle de ativação e restauração. Explicar em texto os controles que o destino não suporta.
4. **Diagnóstico.** Oferecer histograma, waveform, vectorscope e indicação textual de recorte. Mostrar erro por região somente quando houver referência comparável. Nunca usar zero para uma medida ausente.
5. **Lote.** Revisar amostras representativas, ordenar por erro e excluir exceções. Mostrar quantos itens mudam, quais campos permanecem bloqueados e o destino da gravação.
6. **Exportação.** Separar receita, LUT com manifesto e imagem renderizada. Informar quais etapas serão incorporadas aos pixels. Prever cancelamento, repetição, falha parcial e recuperação.

## Estados e tamanhos

Sem mídia, oferecer uma cena sintética e a opção de abrir arquivo. Durante processamento, mostrar o item, progresso e cancelamento. Se o domínio for desconhecido, pedir identificação antes de aplicar. Se o erro exceder o limite, oferecer comparação e revisão. Se uma revisão externa mudar, exigir recálculo antes de confirmar.

Na tela ampla, manter a comparação no centro. Em janela estreita, empilhar controles ou recolher painéis com botões nomeados. Nos editores, priorizar seleção, visual, intensidade, diagnóstico e envio. Reservar operações longas para o aplicativo independente quando necessário.

## Conferência da prévia

Referência visual em Chrome a 1360 × 900. Testes de DOM verificaram seleção única de visual, identidade de todos os canais após zerar, divisão em 90%, visual monocromático e ausência de rolagem horizontal em larguras internas de 320, 664 e 1344 pixels. O visual inicial foi recalibrado após apresentar 35,95% dos pixels fora da faixa. A cena padrão passou a exibir 0,00% com os controles atuais.

| Área | Cobertura |
|---|---|
| Acessibilidade | Controles nativos, rótulos e foco definidos. Ainda falta validar leitor de tela e sequência de teclado em cada destino. |
| Layout | Comparador e inspetor em grade, empilhamento em telas estreitas. Conferir zoom de 200% na implementação. |
| Redação | Ações indicam que o download contém uma receita e que o material é sintético. |
| Interface | Captura da cena, seleção dos visuais, limites e estados. Cobertura restrita ao protótipo local. |
| Tipografia, cores e movimento | Sem revisão especializada dessas três áreas. Calibração de tela e paridade entre navegadores permanecem em aberto. |

## Receita no painel (12/12/2026)

[dashboard/receita.js](../dashboard/receita.js) espelha o leitor Python e passa pelos mesmos vetores e recusas ([teste Node](../dashboard/receita.test.js)). O estado guarda o valor exato; o controle deslizante só exibe. O painel recusa, com o motivo, toda receita válida que não consegue representar sem perda: ordem diferente de contraste → exposição → saturação, operação desligada, intensidade diferente de 1, pivô diferente de 0,18 ou valor fora das faixas dos controles (EV ±2, contraste 0,5 a 1,5, saturação 0 a 2). Arquivos acima de 64 KB são recusados antes da leitura. A conferência em navegador está em [evidencias/P0.md](evidencias/P0.md#painel).

Pendências: a renderização ainda usa a fórmula própria em tabela de 256 entradas, equivalente em matemática mas não roteada pelo leitor v1; não há histórico, desfazer, waveform, parade ou vectorscope; o hash canônico só existe no Python. Uma captura de tela não comprova fidelidade dos pixels.
