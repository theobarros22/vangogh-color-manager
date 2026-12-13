# Cadência: 29,97p e 59,94p numa timeline de 23,976p

[Vídeo](VIDEO.md) · [Câmeras iniciais](CAMERAS.md) · [Plano](PLANO.md)

Na diária de 27/11, a A7 IV gravou em 29,97p (4K) e 59,94p (HD), e as outras câmeras em 23,976p. O VanGogh leva cada clipe para a cadência da timeline por um de três modos. A escolha é feita por clipe, porque depende da intenção do plano.

| Modo | O que faz | Velocidade do movimento | Recodifica? | Quando usar |
|---|---|---|---|---|
| `conformar` | Mantém todos os quadros; cada um passa a durar 1/23,976 s | 59,94 → **40 %**; 29,97 → **80 %** | Não, em H.264 e HEVC (`--recodificar` força) | 59,94p gravado para câmera lenta; 29,97p quando 80 % for aceitável |
| `descartar` | Pega o quadro mais próximo de cada instante (`fps`) | 100 % | Sim | Plano parado ou com pouco movimento; rápido |
| `interpolar` | Cria quadros por compensação de movimento (`minterpolate`) | 100 % | Sim | 29,97p em tempo real com movimento; lento |

```
python -m vangogh video-cadencia pasta/*.MP4                      # só sugere, não grava
python -m vangogh video-conformar C3876.MP4 C3876-24p.mp4 --modo conformar
python -m vangogh video-conformar C0010.MP4 C0010-24p.mov --modo interpolar --codec prores --audio
```

A sugestão é: 59,94p ou mais → `conformar` (câmera lenta); 29,97p → `interpolar`, com `conformar` e `descartar` como alternativas declaradas. A saída nunca sobrescreve e grava `<saída>.cadencia.json` com modo, velocidade, hashes e comando.

## O que está comprovado

Teste `tests/video/test_cadencia.py` e benchmark `research/benchmarks/cadencia.py` ([dados](../research/findings/cadencia-ffmpeg6.1.1-linux.json)). A verdade vem de uma fonte sintética de 119,88p: 29,97p é 1 quadro em 4, 59,94p é 1 em 2 e o 23,976p real é 1 em 5.

- **Conformar sem recodificar** troca a base de tempo do fluxo (`setts`) e o tempo declarado no H.264/HEVC (`h264_metadata`/`hevc_metadata`). Os quadros decodificados saem com o mesmo hash dos da câmera. Cada pacote dura exatamente 1001/24000 s, e `avg_frame_rate` é 24000/1001. O `-itsscale` do FFmpeg foi descartado porque arredonda em ponto flutuante e deixa o último quadro sem escala.
- Clipe real C3876 da A7 IV (HD 59,94p): 448 de 450 quadros idênticos aos da câmera, a 40 % da velocidade.
  - Os **2 quadros iniciais** se perdem: são quadros "leading" de GOP aberto, que o muxer MP4/MOV do FFmpeg deixa fora da lista de edição. Uma cópia simples sem o VanGogh perde os mesmos dois.
  - O manifesto registra `quadros_iniciais_perdidos`. Com `--recodificar` (ProRes), os 450 quadros saem.
- Tempo real, 1080p, 2 s de 29,97p, PSNR contra o 23,976p que a câmera teria gravado:

| Modo | PSNR | Velocidade de processamento (4 vCPU) |
|---|---|---|
| descartar | 30,4 dB | 27 quadros/s |
| interpolar | **35,2 dB** | **1,1 quadro/s** |
| conformar (cópia) | — (muda a velocidade) | 190 quadros/s |

## Limitações

- A interpolação é ~25 vezes mais lenta que descartar. Em 4K, espere menos de 0,5 quadro/s neste hardware: um clipe de 1 minuto leva horas.
- O sinal sintético tem movimento simples. Em oclusões, fumaça, água e movimento rápido, o `minterpolate` gera artefatos que o PSNR médio não mostra. Revise o plano antes de entregar.
- O áudio só é mantido com `--audio`. Em `conformar`, ele é desacelerado com `atempo`, que preserva o tom; a 40 % soa artificial. Para câmera lenta, o normal é descartar o áudio.
- Só reduzimos cadência. Clipes mais lentos que a timeline são recusados.
