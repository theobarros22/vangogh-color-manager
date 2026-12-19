# Dashboard e experiência de edição

[Voltar ao plano](PLANO.md) · [Abrir o código do protótipo](../dashboard/index.html)

![Prévia do protótipo de cor](painel.png)

## O que o protótipo demonstra

A pasta `dashboard` usa HTML, CSS, JavaScript e Canvas, sem dependências externas. Abra `index.html` localmente com `receita.js` e `studio.js` na mesma pasta. O painel desenha uma paisagem sintética determinística, divide a tela entre original e ajuste, processa sRGB em luz linear, mede pixels fora da faixa antes de limitar a exibição e calcula o histograma RGB da imagem ajustada. A altura do histograma usa escala logarítmica. **Baixar receita** grava uma [receita v1](receita-v1.md). **Abrir receita** lê v1 a v4 e migra `vangogh.preview/0`, com aviso. Receitas que os controles não representam (v2 a v4, ou v1 fora das faixas) abrem em visualização exata, com os controles travados ([receita-v4.md](receita-v4.md#painel)).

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

## P4: painel ligado à referência (12/12/2026)

- **Mesma cadeia do motor.** [cor.js](../dashboard/cor.js) faz sRGB 8 bits → RGB linear BT.709 → receita v1 (via `receita.js`) → sRGB 8 bits. [vetores/pixels-srgb8.json](../vetores/pixels-srgb8.json), gerado pelo Python com `vangogh.espacos`, tem 768 cores × 6 receitas (inclui ordem invertida, operação desligada e intensidade 0,5). Resultado: **0 canais diferentes** em 13.824, nos dois caminhos de renderização.
- **Otimização medida.** Quando a saturação é a última operação ativa, a parte por canal vira tabela de 256 entradas. Em 960 × 540 com Sol de trigo: 101 ms contra 467 ms do caminho genérico (4,6×, Node 22). O caminho genérico é usado sempre que a ordem não permite a tabela, e os dois dão os mesmos bytes.
- **Hash canônico no painel.** `receita.js` gera a mesma forma canônica e o mesmo SHA-256 do Python ([vetores/canonicos.json](../vetores/canonicos.json): 10 receitas, inclusive 5e-05, 0.0001, inteiros e acentos). SHA-256 próprio, conferido contra o do Node, para funcionar em `file://`.
- **Histórico.** [historico.js](../dashboard/historico.js) segue a regra de `vangogh.pilha.Historico`: revisão nova só quando o hash muda; alterar depois de desfazer descarta o refazer. Botões Desfazer/Refazer e Ctrl+Z, Ctrl+Shift+Z, Ctrl+Y. Uma revisão por gesto concluído, não por quadro. Desfazer restaura o valor exato, não o do controle.
- **Imagem local.** PNG, JPEG ou WebP lidos no navegador, nunca enviados. Tratados como sRGB de 8 bits, com o perfil ICC ignorado (`colorSpaceConversion: "none"`). Lado maior limitado a 1.600 px na prévia. Botão para voltar à cena sintética.
- **Intensidade.** Novo controle de 0 a 100%. O painel deixou de recusar receitas por intensidade.

Ensaio no Chromium 158 ([painel_e2e.js](../tests/interface/painel_e2e.js), [resultado](evidencias/p4-painel-chromium.json)): pixels da imagem aberta iguais ao Python, teclado altera e Ctrl+Z restaura bytes idênticos, receita com intensidade 0,5 igual ao Python, todos os controles ativos alcançáveis por Tab, zero requisições de rede e zero erros no console.

Limites: só Chromium foi testado; Firefox e Safari faltam. Imagens com perfil ICC diferente de sRGB aparecem com cores erradas, por decisão (sem conversão silenciosa). 10 e 16 bits não passam pelo canvas de 8 bits. Leitor de tela não foi validado.

## Receita no painel (12/12/2026)

[dashboard/receita.js](../dashboard/receita.js) espelha o leitor Python e passa pelos mesmos vetores e recusas ([teste Node](../dashboard/receita.test.js)). O estado guarda o valor exato; o controle deslizante só exibe. Uma receita válida que os controles não representam sem perda abre em visualização exata (antes era recusada). Isso acontece com ordem diferente de contraste → exposição → saturação, operação desligada, pivô diferente de 0,18 ou valor fora das faixas dos controles (EV ±2, contraste 0,5 a 1,5, saturação 0 a 2). Arquivos acima de 64 KB são recusados antes da leitura. A conferência em navegador está em [evidencias/P0.md](evidencias/P0.md#painel).

Pendências desta seção resolvidas em P4 (acima), exceto waveform, parade e vectorscope. Uma captura de tela não comprova fidelidade dos pixels; a paridade vem dos vetores.

## Editores de curvas e secundárias com prévia em GPU (14/12/2026)

O painel edita receitas v1 a v4. O modelo de edição fica em [dashboard/editor.js](../dashboard/editor.js), sem interface: converte estado em receita e receita em estado, e diz por que uma receita não é editável (ordem diferente, operação desligada, pivô diferente de 0,18, CDL, curva sem pontos em 0 e 1, valor fora das faixas). O esquema emitido é o mínimo que contém as operações usadas (D52): só exposição, contraste e saturação geram v1 com os mesmos bytes de antes.

- **Balanço**: ganhos R e B (0,5 a 2).
- **Curvas**: Mestre, R, G, B, Matiz × matiz, Matiz × saturação, Matiz × luma e Luma × saturação. Clique adiciona ponto, arrastar move, duplo clique remove. Teclado: setas movem (Shift = passo maior), N adiciona, Delete remove. Pontos das pontas das curvas de tom ficam presos em x = 0 e x = 1.
- **Secundárias**: até 8 camadas, cada uma com chave (matiz, largura, saturação mínima, luma mínima e máxima, suavidade) e correção (desvio de matiz, ganho de saturação, deslocamento de luma, ganhos RGB). "Conta-gotas" pega o matiz clicando no quadro (medido depois das operações anteriores à secundária). "Ver chave" mostra a máscara em cinza (branco = dentro), pelo caminho exato.

**Prévia em GPU** ([dashboard/gpu.js](../dashboard/gpu.js)): enquanto o controle se move, a receita é assada numa LUT 3D 33³ (40 a 75 ms) e desenhada por WebGL2 com interpolação tetraédrica, a mesma partição do cubo de `lut.py` e do FFmpeg. Ao soltar, o painel desenha o resultado exato. A tela diz qual dos dois está à vista. Sem WebGL2, o painel usa só o caminho exato.

Medido no Chromium 158 ([evidência](evidencias/f4-painel-editores-chromium.json), 29 de 29 verificações):

| Comparação | Canais diferentes | Máx. códigos (8 bits) |
| --- | --- | --- |
| Prévia GPU vs LUT simulada em JS | 0 | 0 |
| Prévia GPU vs exato (receita v4 com saturação 1,3 e camadas) | 267 de 2.304 | 20 |
| Exato após soltar vs Python | 0 | 0 |
| Receita v4 aberta vs Python | 0 de 23.040 | 0 |

Os 20 códigos são do tamanho da grade 33³, não da GPU: é o mesmo erro da LUT exportada para o editor, e o manifesto da LUT já o declara (`fidelity`). Nos exemplos do repositório a LUT fica em até 5 códigos ([teste](../dashboard/editor.test.js)).

Limitações: sem refino espacial da chave (D49). Os scopes vieram depois (seção abaixo).

## Temperatura, tint e conta-gotas de branco (14/12/2026)

Os primeiros controles do painel dizem a luz da cena: **Temperatura da cena** (2.000 a 15.000 K, em mired) e **Tint** (±30, positivo = magenta). O botão **Conta-gotas de branco** usa a média 5×5 do original em torno do clique como branco da cena. A receita ganha a operação `chromatic_adaptation` (Bradford) e passa a v5; o detalhe e a medição que levou à matriz estão em [receita-v5.md](receita-v5.md). Em 6.504 K e tint 0 não há operação e o esquema continua o menor possível.

Chromium 158, 31 de 31 verificações ([evidência](evidencias/f4-painel-temperatura-chromium.json)): receita v5 aberta igual ao Python (0 canais diferentes), salva sem edição com o mesmo hash, temperatura pelo teclado com resultado exato e conta-gotas que deixa a região clicada neutra a 1e-9.

## Scopes: waveform, parade e vectorscope (14/12/2026)

Abaixo da imagem, o painel mostra o **waveform** de luma ou a **parade** R, G, B (alterna pelos botões) e, ao lado, o **vectorscope**. O núcleo fica em [dashboard/scopes.js](../dashboard/scopes.js), sem interface, para servir também ao executável e aos plugins.

- **O que é medido**: o sinal exibido (sRGB de 8 bits), lido como Y'CbCr BT.709 de faixa completa: Y' = 0,2126 R' + 0,7152 G' + 0,0722 B'; Cb = (B' − Y')/1,8556; Cr = (R' − Y')/1,5748. 0 % = código 0, 100 % = código 255. É o que um scope de editor mostra para um sinal de tela, não luz linear.
- **Vectorscope**: Cb para a direita, Cr para cima; círculo = 100 % de croma (|Cb| ou |Cr| = 0,5). Quadrados grandes = alvos das barras de 75 %; pequenos = 100 %. A linha cor de pele fica a 123°.
- **Durante a prévia em GPU** os scopes leem a própria prévia, amostrando 1 de cada 2 linhas e colunas; ao soltar, leem todos os pixels do resultado exato.

Custo medido no Chromium 158, quadro 960 × 540, mediana de 12 execuções (4 núcleos): waveform + vectorscope 24 ms com todos os pixels e 12 ms amostrados; parade + vectorscope 15 ms e 8 ms.

Conferência ([teste Node](../dashboard/scopes.test.js), [evidência](evidencias/f4-painel-scopes-chromium.json), Chromium 35 de 35): rampa de cinza vira a diagonal exata nos quatro traços; os 256 cinzas caem no centro do vectorscope; vermelho puro fica a 103° com Cr = 0,5; os alvos de 75 % ficam a 3/4 do raio de 100 %; os scopes do painel são idênticos aos do núcleo aplicados aos pixels exibidos.

Limitações: 8 bits (o painel exibe 8 bits; níveis acima de 100 % e abaixo de 0 % não aparecem, ficam no aviso "fora da faixa" do histograma); faixa completa, sem marcas de 16 a 235; sem zoom nem escolha de região.

## Estúdio local (19/12/2026)

Servido por `python -m vangogh estudio --pasta`, o painel ganha a seção Filme: vídeos da pasta, quadro com a conversão do motor e lista de planos. Detalhes, decisões D60 a D63 e medições em [ESTUDIO.md](ESTUDIO.md).
