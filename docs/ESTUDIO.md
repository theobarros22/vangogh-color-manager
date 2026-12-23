# Estúdio local: o filme dentro do painel

[Plano](PLANO.md) · [Painel](DASHBOARD.md) · [Vídeo](VIDEO.md)

Fase B, partes 1 a 4 (19/12/2026). O painel abre os vídeos de uma pasta, mostra o quadro escolhido com a mesma conversão de sinal do motor e lista os planos por cortes secos. Todos os editores, scopes e receitas do painel passam a valer sobre quadros do filme.

```sh
python -m vangogh estudio --pasta "L:\PROJETOS\curta"        # abre o navegador em http://127.0.0.1:8765/
python -m vangogh estudio --pasta ./filme --porta 0 --sem-navegador
```

Requer FFmpeg com `zscale` e `scdet` (o mesmo do F1). Nenhum pacote Python adicional.

## Executável para Windows (B.5)

```bat
python -m venv L:\vangogh-lab\venv-pyinstaller
L:\vangogh-lab\venv-pyinstaller\Scripts\pip install pyinstaller
pyinstaller --noconfirm empacotar\vangogh-estudio.spec
dist\VanGogh-Estudio\VanGogh-Estudio.exe              &:: pede a pasta do filme numa janela
dist\VanGogh-Estudio\VanGogh-Estudio.exe --pasta L:\filme --porta 8765
```

A pasta `VanGogh-Estudio` (cerca de 27 MB, 30 arquivos) precisa ficar junta. O FFmpeg não vai no executável, porque os builds comuns com x264/x265 são GPL: o estúdio usa o do PATH, `VANGOGH_FFMPEG`/`VANGOGH_FFPROBE`, ou `ffmpeg.exe` e `ffprobe.exe` copiados ao lado do `.exe`. Medido no Windows 11 com PyInstaller 6.22.3 e o FFmpeg 8.1.1 do Kdenlive ([evidência](evidencias/b5-executavel-windows.json)): build em 13 s, executável de 2,5 MB, 34 MB de memória; quadro 1080p ProRes em BT.1886 reduzido a 1.600 px em 0,6 a 0,76 s. Nos clipes reais do curta (um por câmera, 4K, baixados e apagados depois): A7 IV H.264 8 bits 29,97p, ZV-E10 H.264 8 bits 23,976p e Pocket 4 HEVC 10 bits 23,976p, todos Rec.709 de faixa limitada. Quadro 0 em 0,9 a 1,8 s; LUT exportada em 0,5 a 0,75 s; projeto em até 23 ms; as 8 LUTs foram aceitas pelo `lut3d` do FFmpeg 8.1.1. Esse teste achou dois defeitos, corrigidos na B.5:

- **Contador de fora da faixa sempre 0 em Rec.709**: o `gbrp16le` chega cortado em [0, 1]. Havia superbrancos em 1,76 % (A7 IV, pico 1,25) e 1,68 % (ZV-E10, pico 1,40) do quadro 0. Agora uma segunda saída em `gbrpf32le` (mesma decodificação, um zscale por ramo) conta antes do corte; em log a tabela já contava.
- **Quadros do fim demoravam** (9,8 s no último quadro de um clipe de 53 s): o FFmpeg decodificava desde o início. Agora salta com `-ss` antes de `-i`, meio quadro antes do alvo (D68). No Windows, o mesmo comando deu 1,6 s e o mesmo quadro byte a byte; nos testes, o salto devolve os mesmos bytes que a decodificação desde o início em H.264 com GOP aberto e quadros B.

## O que o painel ganha

- **Seção Filme**, visível só quando o painel vem do estúdio (aberto como arquivo, nada muda).
- **Vídeo**: lista os vídeos da pasta e das subpastas (`.mov`, `.mp4`, `.mxf`, `.mkv`, `.m4v`, `.avi`, `.mts`, `.m2ts`), com codec, tamanho, bits, cadência, número de quadros e sinal.
- **Sinal**: vem das etiquetas do arquivo. Sem etiqueta, ou em log de câmera (que não tem etiqueta), o usuário escolhe o espaço, como no `video-aplicar --espaco`.
- **Exibição** (B.4): Rec.709 BT.1886 por padrão no estúdio; sRGB como opção. Em Rec.709 o painel decodifica e codifica com potência 2,4 (mesma de `vangogh.transferencia`), então um vídeo Rec.709 chega como o próprio sinal e os scopes medem códigos Rec.709; a escala do waveform mostra também os códigos de 10 bits da faixa limitada (0 % = 64, 100 % = 940). Imagem local e cena sintética voltam a sRGB.
- **Quadro**: número do quadro, Enter ou "Abrir quadro".
- **Planos**: `video-planos` no vídeo inteiro; cada plano vira um botão que abre o quadro do meio. O plano do quadro aberto passa a ser o alvo da LUT.
- **Referência ao lado** (B.2): "Fixar como referência" guarda o resultado exato atual (receita aplicada) ao lado do quadro em edição; "Referência de arquivo" abre um still (PNG, JPEG ou WebP, tratado como sRGB). Serve para casar os planos seguintes contra um plano aprovado ou contra o quadro de outro filme.
- **Clonar look de imagens** (Fase C): até 15 imagens do filme de referência; abre uma receita com curvas estimada. Ponto de partida para ajustar, com o erro medido em [CLONAR.md](CLONAR.md#com-curvas-fase-c-22122026).
- **Igualar a este plano**: leva o look do plano aberto aos outros planos da cena (do plano X ao Y, e outros vídeos da pasta), cada um com a própria correção de exposição e balanço. Planos igualados aparecem com ≈, os duvidosos com "revisar"; os guardados à mão não mudam, a menos que se marque a caixa. Método e erro medido em [IGUALAR.md](IGUALAR.md).
- **Igualar por ponto**: um clique na mesma superfície na referência fixada e no plano aberto; abre a receita corrigida, que só é gravada em "Guardar no plano" ([IGUALAR.md](IGUALAR.md#igualar-por-ponto)).
- **Exportar LUT do plano** (B.2): grava em `<pasta>/vangogh/<vídeo>/plano-<primeiro>-<último>/<hash da receita>/` a LUT .cube (33³ ou 65³), o manifesto (com vídeo, sinal e quadros do plano em `source`) e a receita. Sem plano escolhido, a pasta é `video-inteiro`. Entrada e saída são o sinal do vídeo; com log de câmera, a saída é Rec.709 BT.1886 com altas luzes suaves. Superbrancos opcionais (domínio 0..1,1, D36).
- **Receita por plano** (B.3): "Guardar no plano" grava a receita atual no projeto do filme, `<pasta>/vangogh/projeto.json` (esquema `vangogh.estudio-projeto/1`, receita completa e hash por plano; a versão anterior fica em `projeto.anterior.json`). Ao abrir um quadro de outro plano, a receita guardada dele é reaberta; um plano sem receita mantém o look atual, para levá-lo adiante. "Aplicar aos planos sem receita" espalha o look da cena; "Tirar receita do plano" remove. Os planos com receita aparecem com ✓.
- **Renderizar o filme**: um arquivo só, com a receita guardada de cada plano e o áudio original, em `<pasta>/vangogh/filmes/`. Roda em segundo plano, com andamento e cancelamento ([FILME.md](FILME.md)).
- **Exportar LUTs dos planos** (B.3): uma LUT por plano com receita, nas mesmas pastas da exportação individual.

## Decisões

| # | Decisão | Motivo | Alternativa recusada |
|---|---|---|---|
| D60 | Servidor HTTP da biblioteca padrão, só em 127.0.0.1, recusa `Host` diferente de `127.0.0.1:porta` ou `localhost:porta` | Sem dependências; uma página externa não consegue ler a API nem por DNS rebinding | Servidor em 0.0.0.0; framework web |
| D61 | Só arquivos dentro de `--pasta`, resolvidos depois de seguir links | Um caminho com `..` ou absoluto não lê nada fora do filme | Aceitar caminho absoluto vindo do navegador |
| D62 | Quadro entregue como PNG sRGB de 8 bits: zscale leva Y'CbCr a R'G'B' planar de 16 bits (`gbrp16le`), Python decodifica pelo espaço do sinal, converte primárias e codifica sRGB | A cadeia do painel (cor.js, gpu.js) parte de sRGB 8 bits; assim a receita vê a mesma luz linear da LUT exportada, a menos da quantização | Deixar o navegador decodificar o vídeo (sem 10 bits, sem controle de matriz e faixa); `rgb48le` (o FFmpeg insere o swscale e desvia até 224 códigos em bordas, medido) |
| D64 | Gravação só por POST /api/lut com token sorteado na partida (lido em /api/estudio, que outra origem não lê), Origin do próprio servidor, corpo JSON até 1 MB | Uma página externa não consegue gravar nem com formulário nem com fetch | Servidor só leitura para sempre; gravação sem token |
| D65 | Uma pasta por hash canônico da receita; nunca sobrescreve arquivo diferente (link atômico) | Editar e exportar de novo não colide nem apaga a LUT anterior; a mesma receita exportada duas vezes dá os mesmos bytes | Nome só com id e revisão (o painel mantém revisão 1) |
| D66 | Projeto do filme em JSON na pasta (`vangogh/projeto.json`), gravado de forma atômica com a versão anterior guardada; receita completa por plano, chave = quadros do plano | Legível, versionável e sem banco de dados; desfazer o último gravar é trocar dois arquivos | Guardar só no navegador (some com o cache); um arquivo por plano |
| D67 | Exibição Rec.709 como transferência trocável do painel (`VanGoghCor.setTransfer`), com vetores próprios (`vetores/pixels-bt1886-8.json`), sem mudar os vetores sRGB | Scopes medem o sinal que vai para o arquivo; a cadeia sRGB e seus testes ficam intactos | Converter para sRGB no servidor (scopes em códigos errados); trocar a cadeia inteira para BT.1886 |
| D68 | Quadro por salto (`-ss` antes de `-i`, meio quadro antes do alvo) quando a cadência é conhecida; `select` só no quadro 0 ou sem cadência | Tempo constante pela posição; mesmo quadro (testado com GOP aberto e quadros B) | Decodificar desde o início; cache de quadros |
| D63 | Na resolução original, o grafo é o mesmo de `video.quadros_rgb`; reduzido (lado maior > 1.600 px), escala no zscale com spline36 | Paridade exata no tamanho original; redução só para a prévia | Reduzir no Python |

## Medições

- Paridade com o motor (`tests/estudio`): no tamanho original, o PNG difere de `quadros_rgb` + `espacos.Conversor` em no máximo 1 código de 8 bits (16 bits contra float32 na leitura).
- B.2: LUT gravada pelo estúdio igual byte a byte à de `L.exportar` com o mesmo sinal; reexportar não duplica; outra receita vai para outra pasta; token errado, Origin externa e corpo não JSON recusados. Chromium: referência ao lado, LUT do plano 2 gravada na pasta certa ([resultado B.2](evidencias/b2-estudio-chromium.json)).
- B.3: receita por plano gravada e relida pela API, remoção, lote de LUTs (uma por plano com receita), recusas. Chromium: plano 1 sem receita mantém o look; cada plano reabre a própria receita; 2 LUTs no lote ([resultado B.3](evidencias/b3-estudio-chromium.json)).
- B.4: JavaScript igual ao Python em `pixels-bt1886-8.json` (11 receitas, rápido e genérico, 0 canais diferentes); quadro em BT.1886 a até 1 código do sinal lido pelo motor. Chromium: exibição padrão Rec.709, troca para sRGB, cena sintética volta a sRGB ([resultado B.4](evidencias/b4-estudio-chromium.json)).
- Chromium 158 ([estudio_e2e.js](../tests/interface/estudio_e2e.js), [resultado](evidencias/b1-estudio-chromium.json)): pixels do canvas iguais ao PNG da API (0 códigos), 2 planos encontrados, plano abre o quadro do meio, quadro por teclado, zero erros no console, zero requisições fora do servidor local.
- Tempo por quadro no contêiner (Python puro, 4 núcleos): ProRes 1080p, 0,6 s reduzido a 1.600 px e 0,8 s em 1.920 px; S-Log3 (passa pela matriz de gamut) 0,65 s e 1,0 s.

## Levar ao editor

Os botões **Pacote para o Resolve** e **Pacote para o Premiere** gravam uma LUT por plano com receita, no dialeto de cada editor, mais o script do Resolve (POST /api/editores, com o mesmo token). Detalhes em [EDITORES.md](EDITORES.md).

## Limitações

- **8 bits na exibição.** Rec.709 BT.1886 desde a B.4, mas o canvas é de 8 bits; os códigos de 10 bits da escala são a conversão da porcentagem, não uma leitura em 10 bits. O monitor do computador mostra o sinal sem gestão de cor (como um monitor Rec.709 sem calibração).
- **Superbrancos e log acima do branco são cortados na prévia.** O zscale grava 16 bits inteiros (corta em 1) e a luz linear acima de 1 é cortada na exibição; a contagem aparece no status. A LUT exportada continua com `--superbrancos` e política `suave`.
- **Look da cena copiado, não herdado.** Cada plano guarda a receita inteira; mudar o look da cena depois exige reaplicar. A pilha item, visual, exceção do motor (`vangogh/pilha.py`) ainda não está no estúdio.
- **Planos mudam se a detecção mudar.** A chave é o intervalo de quadros; se os cortes forem detectados de outro jeito, a receita guardada não é encontrada (fica no arquivo).
- **Referência sem scopes** e sem divisão com o quadro atual.
- **Detecção de planos lê o vídeo inteiro** a cada abertura do servidor (cache só em memória).
- Testado em Chromium e Linux. Windows (laboratório no L:) falta.
