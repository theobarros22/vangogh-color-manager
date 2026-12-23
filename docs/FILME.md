# Renderizar o filme inteiro

[Estúdio](ESTUDIO.md) · [Igualar planos](IGUALAR.md) · [Vídeo](VIDEO.md) · [Plano](PLANO.md)

Um vídeo já montado entra, um arquivo sai: cada plano com a receita guardada dele, o áudio original e a troca de look no quadro do corte. O VanGogh não monta o filme. Se a pasta tem clipes soltos da câmera, cada clipe vira um arquivo colorido.

## Usar

No estúdio: **Planos**, guarde a receita de cada plano, escolha o formato e clique em **Renderizar o filme**. O render roda em segundo plano, com andamento e botão de cancelar. Mudanças feitas durante o render valem para o próximo.

```sh
python -m vangogh renderizar --pasta ./filme --videos corte-final.mov               # ProRes 422 HQ
python -m vangogh renderizar --pasta ./filme --codec h264-10                        # todos os vídeos com receita guardada
```

O arquivo vai para `<pasta>/vangogh/filmes/<vídeo>-<hash>-<codec>`, com um manifesto `.vangogh.json` ao lado. O hash muda com qualquer corte ou receita: versões diferentes nunca se sobrescrevem, e pedir a mesma de novo é recusado.

| Formato | Para quê |
|---|---|
| ProRes 422 HQ, DNxHR HQX | Entrega e edição. O render confere antes se cabe no disco |
| H.264 10 bits 4:2:2 | Cópia menor. Muitos celulares e TVs não abrem 4:2:2 de 10 bits |
| FFV1 | Sem perda, para arquivo e conferência |

## O que ele recusa ou avisa

- **Plano sem receita** sai sem look e é listado no aviso e no manifesto. Em log de câmera, recebe só a conversão para Rec.709.
- **Planos sobrepostos** (guardados com cortes diferentes): recusado, com os dois intervalos.
- **Vídeo que já tem uma das receitas**: recusado, para o look não entrar duas vezes.
- **Número de quadros diferente do original** no fim: o arquivo é descartado.
- Cancelar, falhar ou fechar o estúdio com Ctrl+C apaga o parcial.

## Medido

Contêiner Linux de 4 núcleos, FFmpeg 6.1.1 ([dados](../research/findings/filme-render.json)):

- **Exatidão**: Tears of Steel (Blender Foundation, CC BY 3.0), 12 minutos, 151 planos, 149 receitas diferentes e 2 planos sem receita. Os 17.616 quadros saíram idênticos aos do mesmo plano isolado e renderizado com uma LUT só. Zero diferentes.
- **Velocidade**: 1080p em ProRes a 20 quadros por segundo, igual com 1, 10 ou 150 receitas. Um curta de 15 minutos leva perto de 18 minutos, mais 0,35 s por receita para gerar as LUTs.
- **Áudio**: cópia idêntica nos testes (PCM).

## Limites

- **Não medido**: 4K de câmera, filme em log inteiro e Windows (o FFmpeg 8 recebe o grafo longo por outra opção, `-/filter:v`, ainda não exercitada).
- **Fusões** não são corte: o plano detectado cobre as duas cenas e recebe uma receita só. Na passagem entre dois planos com receitas diferentes, a troca é seca.
- O áudio é copiado sem converter. Se o contêiner não aceita o formato (PCM em MP4), o render falha e diz por quê; use ProRes.
- Fechar a janela do executável no Windows durante o render pode deixar o FFmpeg terminando sozinho e um arquivo parcial oculto na pasta. Cancele antes de fechar.
