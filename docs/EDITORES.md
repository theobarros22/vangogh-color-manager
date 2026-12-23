# Editores: DaVinci Resolve e Premiere Pro (Fase D)

[Plano](PLANO.md) · [Estúdio](ESTUDIO.md) · [Integrações](INTEGRACOES.md) · [LUT](benchmarks/LUT.md)

Este documento cobre a Fase D, parte 1, de 19/12/2026. O colorista grada o filme no estúdio e guarda uma receita por plano. Depois leva essas receitas ao editor como uma LUT por plano, no dialeto que o editor lê. No Resolve, um script põe cada LUT no clipe certo da timeline.

## Como usar

No painel do estúdio, os botões **Pacote para o Resolve** e **Pacote para o Premiere** fazem o pacote. Pela linha de comando:

```
python -m vangogh editores --pasta L:\filme --alvo resolve      # ou --alvo premiere; -n 65 para 65³
```

O pacote vai para `<pasta>/vangogh/editores/<alvo>/<marca>/`. A marca é o hash do índice, então o mesmo projeto gera sempre a mesma pasta e nada é sobrescrito. A pasta tem:

- **Uma LUT por plano com receita**, com o nome `<vídeo>_<primeiro>-<último>.cube`.
- **`pacote.json`**: para cada plano, o vídeo, o caminho absoluto, os quadros, o timecode a partir do início do arquivo, a LUT com seu SHA-256, a receita (id, revisão e hash), a entrada e a saída, o domínio, a fidelidade medida e o que a LUT não leva. Também lista os vídeos recusados, com o motivo.
- **Resolve**: o script `aplicar_no_resolve.py`.
- **Premiere**: um `LEIA-ME.txt` com a LUT de cada trecho.

Um vídeo sem etiqueta de cor só entra se você declarar o sinal: `--espaco/--faixa/--matriz` na linha de comando, ou o campo Sinal no painel.

### No Resolve

1. Abra o projeto e a timeline.
2. Abra Workspace > Console > Py3 e digite:

   ```
   exec(open(r"L:\filme\vangogh\editores\resolve\<marca>\aplicar_no_resolve.py", encoding="utf8").read())
   ```

   O painel mostra essa linha pronta.
3. O script faz quatro coisas:
   - copia as LUTs para `<pasta de LUTs do Resolve>/VanGogh/<marca>/` e chama `RefreshLUTList`;
   - para cada clipe de vídeo, cria e carrega uma versão local chamada **VanGogh**;
   - põe a LUT do plano no nó 1 dessa versão;
   - imprime o que fez com cada clipe.
4. A versão anterior do grade fica intacta. Para voltar, carregue "Version 1" no clipe.
5. Para só ver o que ele faria, rode antes `VANGOGH_SIMULAR = True` no console.

**Como clipe e plano são casados:**
- O clipe é ligado ao vídeo pelo caminho do arquivo. Se o caminho não bater, vale o nome do arquivo, desde que só um vídeo do pacote tenha esse nome.
- O trecho do clipe vem de `GetSourceStartFrame`/`GetSourceEndFrame`, ou de `GetLeftOffset` e da duração em versões que não têm esses métodos.
- O plano escolhido é o que tem mais quadros em comum com o clipe. Se o clipe cruza um corte, o script avisa.

**O script recusa projetos com gerenciamento de cor** (RCM ou ACES; `colorScienceMode` diferente de `davinciYRGB`). Nesses modos, o nó 1 recebe o espaço da timeline, e não o sinal da câmera que a LUT espera.

### No Premiere

O Premiere não permite trocar a LUT do Lumetri por script. A Adobe confirmou isso para UXP em maio de 2026 ([INTEGRACOES.md](INTEGRACOES.md)). A aplicação é manual:

1. Para cada clipe, abra Lumetri Color > Básico > Input LUT e escolha a LUT do trecho, conforme o `LEIA-ME.txt`.
2. Aplique uma vez só. Não repita a LUT numa camada de ajuste.
3. Ligue "Profundidade de bits máxima" na sequência. Sem isso, o Lumetri trabalha em 8 bits.

## Decisões

| Id | Decisão | Por quê | Alternativa descartada |
|---|---|---|---|
| D69 | A LUT do editor tem as mesmas linhas de dados da LUT do motor; só o cabeçalho muda | Um só cálculo. O dialeto é conferido por um leitor independente | Gerar uma grade por editor |
| D70 | Superbrancos: Resolve com domínio 0..1,1; Premiere com 0..1 até medir | O Resolve processa em ponto flutuante e não deveria cortar acima de 1,0 antes do nó (a medir). O suporte a `DOMAIN_MAX` no Lumetri não está documentado | Mesmo domínio nos dois |
| D71 | O script grava numa versão local nova, casa por caminho e por sobreposição de quadros, e recusa RCM/ACES | Não destrói o grade e não aplica a LUT a um sinal que ela não espera | Mexer na versão atual |

**Dialetos:**
- **Resolve:** `# TITLE ...`, `LUT_3D_SIZE N` e `LUT_3D_INPUT_RANGE 0.0 1.1` (ou `1.0`). É o formato que a Blackmagic documenta ([fórum da Blackmagic](https://forum.blackmagicdesign.com/viewtopic.php?p=232952)): dados com vermelho variando mais rápido e `#` só antes do cabeçalho.
- **Premiere:** só `TITLE` e `LUT_3D_SIZE`. Usuários relatam que o Lumetri recusa cabeçalhos extras ([fórum da Adobe](https://community.adobe.com/t5/premiere-pro/blackmagic-gen-5-lut-not-loading-into-premiere-pro/m-p/12026779)).

## Medições (19/12)

- **Achado:** o leitor `resolve_cube` do OpenColorIO 2.6 recusa a LUT do motor. `TITLE` é "Unsupported tag", e `DOMAIN_MIN`/`DOMAIN_MAX` não fazem parte desse formato. O manifesto do motor dizia que o Resolve respeita `DOMAIN_MAX`; isso nunca foi medido e o texto foi corrigido.
- **Leitores do OCIO** (`tests/editores/test_editores.py::LeitoresOCIO`, 4.000 amostras):
  - o dialeto do Resolve, lido pelo `resolve_cube` (o `iridas_cube` recusa `LUT_3D_INPUT_RANGE`), e o do Premiere, lido pelo `iridas_cube`, devolvem o mesmo que a LUT do motor, com diferença < 1e-7;
  - isso vale também acima de 1,0, no domínio 0..1,1;
  - a LUT do motor lida pelo OCIO bate com a interpolação tetraédrica do VanGogh em 2e-6.
- **Script do Resolve** contra uma API simulada que reproduz os métodos documentados (`SetLUT` só aceita LUT descoberta por `RefreshLUTList`):
  - 4 clipes aplicados, 1 aviso de corte cruzado e 3 sem plano (outro arquivo, sem mídia, fora dos planos);
  - casamento pelo nome com caminho Windows, e caída para `GetLeftOffset`;
  - grade original intacto; rodar de novo reaproveita a versão;
  - `SIMULAR` não grava nada; RCM e ACES são recusados.
- **Chromium** ([evidência](evidencias/d1-editores-chromium.json)): os dois botões gravam os pacotes do projeto de teste, sem erros no console e sem requisições fora do servidor local.

## Resolve 21.1 no computador do dono (19/12)

O computador do dono tem o DaVinci Resolve 21.1.1, pelos indícios a edição gratuita: nem o produto nem o instalador dizem "Studio". Não há Premiere Pro. A documentação de scripting que vem com essa versão (README.md e DaVinciResolveScript.pyi) mudou duas coisas que o script usa:
- `SetLUT` passou para o `Graph` do clipe (`GetNodeGraph().SetLUT(nó, caminho)`); `TimelineItem.SetLUT` ficou obsoleto.
- `GetSetting` ficou obsoleto; o modo de cor está em `GetSettings()["colorScienceMode"]`.

O script tenta primeiro as formas novas e cai para as antigas. O README diz que a API atende a versão gratuita e a Studio. Já o scripting externo aparece como preferência do Studio, então o caminho seguro na gratuita é o console ou Workspace > Scripts. O DCTL não roda na versão gratuita, por isso fica fora enquanto o dono não tiver o Studio.

## Limitações e próximos passos

- **Nada foi medido no Resolve nem no Premiere reais.** O aceite da Fase D (render do editor a ≤ 2 códigos da referência em 10 bits) depende de rodar o pacote nos editores instalados no computador do usuário. Itens a medir:
  - se o Resolve aceita o caminho absoluto em `SetLUT` depois de `RefreshLUTList`;
  - se `GetSourceStartFrame` conta a partir de 0 ou do timecode do arquivo (o pacote usa quadros a partir de 0);
  - em que níveis o nó 1 recebe o sinal;
  - se o Lumetri respeita `DOMAIN_MAX`, o que permitiria levar superbrancos ao Premiere.
- **DCTL** (Resolve Studio) com a fórmula da receita, sem o erro da grade 33³/65³, fica para a parte 2.
- **Timecode do Premiere:** conta do início do arquivo, sem drop frame. Clipes com timecode embutido mostram outro número no editor.
