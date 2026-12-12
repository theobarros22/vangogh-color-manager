# Pesquisa, experimentos e benchmarks

Código e dados de pesquisa ficam aqui, separados do produto. Nada nesta pasta é importado por `vangogh/`. Usuários do VanGogh não precisam de nenhuma ferramenta citada abaixo.

| Pasta | Conteúdo |
|---|---|
| [experiments/](experiments/) | Ensaios que isolam uma pergunta. Ex.: [inversao_escala.py](experiments/inversao_escala.py) |
| [benchmarks/](benchmarks/) | Medições de fidelidade e desempenho. Ex.: [precisao.py](benchmarks/precisao.py) |
| [findings/](findings/) | Saídas JSON registradas, com versão e plataforma no próprio arquivo. Não reescrever; adicionar um novo arquivo por execução relevante |

Os estudos de referência continuam em [docs/ESTUDO.md](../docs/ESTUDO.md) (Daylight) e [docs/kdenlive/](../docs/kdenlive/README.md). Os pedidos ao agente de engenharia reversa ficam em [docs/research/PENDENCIAS-ENGENHARIA-REVERSA.md](../docs/research/PENDENCIAS-ENGENHARIA-REVERSA.md). As ferramentas e seu estado estão em [docs/research/FERRAMENTAS.md](../docs/research/FERRAMENTAS.md).

```sh
python -B research/experiments/inversao_escala.py [ffmpeg]   # FFmpeg com lut3d e zscale
python -B research/benchmarks/precisao.py                    # NumPy opcional para a parte de desempenho
```
