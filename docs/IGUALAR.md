# Igualar os planos de uma cena

[Estúdio](ESTUDIO.md) · [Clonar look](CLONAR.md) · [Casar câmeras](CASAR-CAMERAS.md) · [Plano](PLANO.md)

Você trata um plano da cena. O VanGogh leva esse look aos outros planos e corrige, em cada um, a exposição e o balanço para que combinem com o primeiro. É uma estimativa: poupa parte do trabalho, não a conferência.

## Usar

No estúdio: **Planos**, abra o plano de referência, faça o look, preencha "Cena: do plano X ao Y" (ou escolha outros vídeos da mesma cena) e clique em **Igualar a este plano**. Depois "Fixar como referência" e passe pelos planos.

```sh
python -m vangogh igualar --pasta ./filme --referencia cena3.mov --plano 4 --planos 3-9 --receita look.json
python -m vangogh igualar --pasta ./filme --referencia C0012.MP4 --videos C0013.MP4 C0015.MP4   # look já guardado no plano 1
```

- **≈** igualado; **≈ revisar** quando os planos têm pouca cor em comum; **✓** guardado à mão.
- O que você guardou à mão não muda, a menos que peça ("refazer os guardados à mão", `--substituir`). Um plano igualado que você ajusta e guarda passa a ser seu.
- Repetir não acumula: a conta parte sempre do material original.
- O resultado fica em `vangogh/projeto.json` e sai nas LUTs e nos pacotes para editores como qualquer receita.

## Igualar por ponto

Para o plano que o automático não acertou. Abra a referência com o look pronto, clique em **Fixar como referência**, abra o outro plano, clique em **Igualar por ponto** e aponte a mesma superfície na referência e no plano. Repetir soma outra superfície (até 8) e usa a média. Nada é gravado até **Guardar no plano**. A cor sai de uma média de 11×11 pixels do material original; superfície estourada ou escura demais é recusada.

**Aponte o que o olho vai comparar**: a pele, a roupa ou a parede junto do personagem. A superfície apontada fica igual, mas o resto só acompanha se receber a mesma luz. Medido nas mesmas 15 superfícies da Pocket 4 descritas abaixo:

| Diferença mediana, códigos de 10 bits | Sem corrigir | Automático | Por um ponto |
|---|---|---|---|
| Camisa medida pela parede ao lado dela, e vice-versa (6 casos) | 60 | 38 | **18** |
| Todas as combinações: aponta uma superfície, mede as outras do quadro | 55 | **45** | 64 |

Com uma superfície distante ou em outra luz (a cortina, a calça), o resto do quadro piorou. A primeira linha foi separada depois de ver os resultados: é um indício, não uma prova.

## Como funciona

1. Lê três quadros de cada plano (a 20, 50 e 80 % da duração), reduzidos, em luz linear BT.709.
2. Em log2, exposição e balanço são uma translação da nuvem de cores. Procura a translação em que as nuvens dos dois planos mais se sobrepõem, nos dois sentidos. Um piso de densidade limita o peso do que só aparece num dos planos.
3. Um freio quadrático puxa para "não mexer". Por isso a correção costuma ficar um pouco aquém da diferença real.
4. Funde a correção no look: a exposição soma no controle de exposição (multiplicada pela potência do contraste, sem erro) e o balanço entra nos ganhos. Com temperatura no look, os neutros ficam exatos e as cores saturadas, aproximadas.

Ensaio do estúdio no Chromium: [aprovado](evidencias/c2-igualar-chromium.json). Python puro, 1 a 2 s de conta por plano no contêiner, mais a leitura dos quadros. Em outro vídeo da pasta, também a detecção de cortes, que lê o arquivo inteiro.

## Medição

Material substituto: *Tears of Steel* (Blender Foundation, CC BY 3.0), filme com atores, já graduado. Como os planos de cada cena já combinam, um deles é estragado com diferença conhecida (exposição com desvio de 0,5 stop, R e B com 0,2 stop) e o método tenta recuperar o original vendo só outro plano da cena. 30 pares por cena. Erro médio por pixel em códigos de 10 bits, mediana ([resultado](../research/findings/igualar-planos.json), [ensaio](../research/experiments/igualar_planos.py)).

| | Sem corrigir | Quantis por canal | **Igualar** | Melhora | Piora |
|---|---|---|---|---|---|
| Cenas da escolha (ponte, sala) | 55,3 | 73,4 | **31,8** | 78 % | 20 % |
| Cenas de conferência (quarto, laboratório, igreja) | 48,2 | 94,0 | **35,2** | 61 % | 36 % |
| Conferência, confiança boa (39 de 90) | 39,8 | 98,3 | **23,3** | 72 % | 26 % |
| Conferência, "revisar" (51 de 90) | 56,8 | 87,7 | **50,5** | 53 % | 43 % |

- Quando os planos já combinam, a correção mexe sem precisar: 14 códigos na mediana e 40 no p90 das cenas de conferência.
- Mesmo com confiança boa, um em cada quatro planos piorou. Por isso o painel pede para conferir todos.
- A igreja foi a pior cena (piora em 53 %): os planos mostram coisas muito diferentes.
- A forma do freio foi trocada depois de ver as cinco cenas, então a conferência não é totalmente cega.

### Primeiros clipes de câmera (Osmo Pocket 4, Rec.709)

Cinco clipes de duas cenas do curta, sem grading (os clipes não entram no repositório). Sem verdade conhecida: comparadas 15 superfícies fixas ou de roupa que aparecem nos dois planos (parede, cortina, camisa, calça), escolhidas à mão, em quatro pares.

- A diferença mediana caiu de 55 para 45 códigos. 12 superfícies se aproximaram e 3 se afastaram (a cortina, nos três pares do quarto).
- A correção foi pequena: 0,04 a 0,27 stop, onde várias superfícies pediam de 0,3 a 1 stop. A luz também muda de um ponto a outro do quarto, então nenhuma correção única acertaria todas.
- Os quatro pares saíram com confiança boa. Em material de câmera, ela não basta para dispensar a conferência.

## Limites

- Só cinco clipes da Pocket 4 medidos. Falta A7 III, A7 IV, ZV-E10, pares entre câmeras diferentes e log.
- Só exposição e dois ganhos. Contraste, saturação e curvas diferentes entre câmeras pedem [carta de cor](CASAR-CAMERAS.md).
- Uma correção por plano: luz que muda dentro do plano não é seguida.
- O look precisa estar com intensidade 100 %.
- Você diz quais planos formam a cena; o VanGogh não separa cenas.
