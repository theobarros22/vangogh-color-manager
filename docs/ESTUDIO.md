# Estúdio local: o filme dentro do painel

[Plano](PLANO.md) · [Painel](DASHBOARD.md) · [Vídeo](VIDEO.md)

Fase B, parte 1 (19/12/2026). O painel abre os vídeos de uma pasta, mostra o quadro escolhido com a mesma conversão de sinal do motor e lista os planos por cortes secos. Todos os editores, scopes e receitas do painel passam a valer sobre quadros do filme.

```sh
python -m vangogh estudio --pasta "L:\PROJETOS\curta"        # abre o navegador em http://127.0.0.1:8765/
python -m vangogh estudio --pasta ./filme --porta 0 --sem-navegador
```

Requer FFmpeg com `zscale` e `scdet` (o mesmo do F1). Nenhum pacote Python adicional.

## O que o painel ganha

- **Seção Filme**, visível só quando o painel vem do estúdio (aberto como arquivo, nada muda).
- **Vídeo**: lista os vídeos da pasta e das subpastas (`.mov`, `.mp4`, `.mxf`, `.mkv`, `.m4v`, `.avi`, `.mts`, `.m2ts`), com codec, tamanho, bits, cadência, número de quadros e sinal.
- **Sinal**: vem das etiquetas do arquivo. Sem etiqueta, ou em log de câmera (que não tem etiqueta), o usuário escolhe o espaço, como no `video-aplicar --espaco`.
- **Quadro**: número do quadro, Enter ou "Abrir quadro".
- **Planos**: `video-planos` no vídeo inteiro; cada plano vira um botão que abre o quadro do meio.

## Decisões

| # | Decisão | Motivo | Alternativa recusada |
|---|---|---|---|
| D60 | Servidor HTTP da biblioteca padrão, só em 127.0.0.1, só leitura, recusa `Host` diferente de `127.0.0.1:porta` ou `localhost:porta` | Sem dependências; uma página externa não consegue ler a API nem por DNS rebinding | Servidor em 0.0.0.0; framework web |
| D61 | Só arquivos dentro de `--pasta`, resolvidos depois de seguir links | Um caminho com `..` ou absoluto não lê nada fora do filme | Aceitar caminho absoluto vindo do navegador |
| D62 | Quadro entregue como PNG sRGB de 8 bits: zscale leva Y'CbCr a R'G'B' planar de 16 bits (`gbrp16le`), Python decodifica pelo espaço do sinal, converte primárias e codifica sRGB | A cadeia do painel (cor.js, gpu.js) parte de sRGB 8 bits; assim a receita vê a mesma luz linear da LUT exportada, a menos da quantização | Deixar o navegador decodificar o vídeo (sem 10 bits, sem controle de matriz e faixa); `rgb48le` (o FFmpeg insere o swscale e desvia até 224 códigos em bordas, medido) |
| D63 | Na resolução original, o grafo é o mesmo de `video.quadros_rgb`; reduzido (lado maior > 1.600 px), escala no zscale com spline36 | Paridade exata no tamanho original; redução só para a prévia | Reduzir no Python |

## Medições

- Paridade com o motor (`tests/estudio`): no tamanho original, o PNG difere de `quadros_rgb` + `espacos.Conversor` em no máximo 1 código de 8 bits (16 bits contra float32 na leitura).
- Chromium 158 ([estudio_e2e.js](../tests/interface/estudio_e2e.js), [resultado](evidencias/b1-estudio-chromium.json)): pixels do canvas iguais ao PNG da API (0 códigos), 2 planos encontrados, plano abre o quadro do meio, quadro por teclado, zero erros no console, zero requisições fora do servidor local.
- Tempo por quadro no contêiner (Python puro, 4 núcleos): ProRes 1080p, 0,6 s reduzido a 1.600 px e 0,8 s em 1.920 px; S-Log3 (passa pela matriz de gamut) 0,65 s e 1,0 s.

## Limitações

- **8 bits e sRGB na exibição.** O painel mostra o quadro codificado em sRGB; os scopes medem esse sinal, não o Rec.709 de saída. Próxima parte: transformação de exibição BT.1886 e scopes em códigos de vídeo.
- **Superbrancos e log acima do branco são cortados na prévia.** O zscale grava 16 bits inteiros (corta em 1) e a luz linear acima de 1 é cortada na exibição; a contagem aparece no status. A LUT exportada continua com `--superbrancos` e política `suave`.
- **Sem referência ao lado, sem receita por plano, sem LUT por plano.** São as partes seguintes da Fase B.
- **Detecção de planos lê o vídeo inteiro** a cada abertura do servidor (cache só em memória).
- Testado em Chromium e Linux. Windows (laboratório no L:) falta.
