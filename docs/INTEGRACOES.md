# Integrações previstas e provas de viabilidade

[Plano geral](PLANO.md) · [Referência experimental](ESTUDO.md)

Nenhum plugin foi implementado ou instalado. O objetivo é manter o núcleo independente do editor, de modo que uma limitação em um aplicativo preserve a utilidade dos demais.

## Três caminhos que podem coexistir

| Caminho | Finalidade | Risco a testar |
|---|---|---|
| Receita e LUT | Trocar operações globais reproduzíveis e registrar domínio, tamanho, hash e revisão em manifesto | Transferência errada, faixa, clipping, interpolação e aplicação duplicada |
| Painel de fluxo | Identificar contexto, selecionar a receita, preparar lote e apresentar a revisão | API do aplicativo não expor os itens ou parâmetros necessários |
| Efeito de imagem | Processar o quadro com controles persistentes e opção de desativar | Formatos de pixels, precisão, desempenho, render em segundo plano e compatibilidade de versões |

A [receita v1](receita-v1.md) é o ponto de partida do intercâmbio. O manifesto de LUT de P3 vai referenciar o hash canônico da receita. Uma LUT 3D não representa máscaras espaciais, decisões temporais ou o histórico editável da pilha. Guardar o JSON junto do artefato e registrar perdas. Quando faltar uma capacidade na API, oferecer intercâmbio manual documentado.

## Kdenlive

O [mapa da integração](kdenlive/README.md) liga Apply LUT ao filtro do MLT. Há medições do backend em Windows para P3. A validação no editor segue o [protocolo de P7](kdenlive/DIRETRIZES.md). Repetir os controles em cada outro destino antes de extrapolar os resultados.

## DaVinci Resolve

Estado em 19/12/2026: o pacote de LUTs por plano e o script do console estão em [EDITORES.md](EDITORES.md) (Fase D.1); falta medir no Resolve real.

A [Blackmagic Design documenta scripting e plugins de integração de fluxo no Resolve Studio](https://www.blackmagicdesign.com/products/davinciresolve/studio). O [manual da Blackmagic sobre o uso de plugins OFX](https://documents.blackmagicdesign.com/UserManuals/BlackmagicCinemaCameraManual.pdf?_v=1694761213000#page=152) descreve o uso de efeitos de terceiros na página de cor.

- **R1 · Intercâmbio.** Testar a mesma rampa e carta em um projeto SDR controlado. Registrar espaço do projeto, posição de um nó de teste e transformações de entrada e saída. Medir o resultado da LUT de identidade e do visual conhecido.
- **R2 · Fluxo.** No Studio, consultar a documentação instalada da versão alvo. Provar quais informações de seleção, clipe, timeline e projeto estão disponíveis. Testar em cópia descartável. Só propor aplicação automática após comprovar alteração, identificação do destino correto e reversão.
- **R3 · Efeito OpenFX.** Validar um efeito de identidade em um nó. A seguir implementar um ajuste simples com parâmetros serializáveis. Comparar render interativo e exportação. Medir processamento por blocos, alfa, bordas e recuperação após reabrir o projeto. Avaliar aceleração só depois da referência CPU.

Registrar separadamente as edições gratuita e Studio, SO e versão. O suporte documentado para Studio não estabelece cobertura da edição gratuita. A janela de automação e o efeito de imagem têm responsabilidades distintas.

## Adobe Premiere Pro

Estado em 19/12/2026: LUTs por plano no dialeto do Lumetri, aplicadas à mão ([EDITORES.md](EDITORES.md)).

O [portal de desenvolvimento do Premiere](https://developer.adobe.com/premiere-pro/) apresenta UXP para Premiere 25.6 em diante e um SDK C++ para integrações nativas. A [documentação de UXP](https://developer.adobe.com/premiere-pro/uxp/) cobre painéis, comandos, acesso ao projeto e extensões híbridas.

- **A1 · Painel UXP.** Exibir projeto e seleção conforme capacidades da versão. Importar uma receita com consentimento local e apresentar escopo e alterações previstas. Confirmar que mudar a seleção invalida uma prévia anterior.
- **A2 · Aplicação.** Investigar os controles de efeito expostos pela API documentada. Não depender de nomes localizados ou da possibilidade de alterar parâmetros internos do Lumetri. Se a operação não for suportada, testar exportação de arquivo e aplicação manual.
- **A3 · Efeito nativo.** Verificar o SDK correspondente e os termos de distribuição. Fazer primeiro passagem neutra, depois exposição e visual de referência. Testar parâmetros, cópia de clipe, proxies, desfazer, reabertura e exportação. Verificar separadamente o fluxo com Media Encoder quando disponível.

Uma biblioteca C++ chamada pelo painel pode ajudar nos cálculos. O acesso aos quadros da timeline depende da extensão de processamento escolhida. O HTML da demonstração não é um painel UXP instalável.

## Cine Studio e Proofer Studio

**Cine Studio.** Propor um adaptador que preserve a precedência de desligamento por plano, substituição explícita, origem exata, prefixo e padrão do projeto. Distinguir LUT técnica da criativa. Antes do filtro tetraédrico, conferir matriz, transferência, primárias e faixa. Compor corretamente a conversão de sinal para luz linear e a volta. Uma etiqueta BT.709 não executa essa transformação. Validar o caminho anterior com a função desligada e invalidar o cache apenas dos planos afetados.

**Proofer Studio.** Criar a ação opcional **Sincronizar visual** com uma lista positiva de chaves alteráveis. Preservar balanço, temperatura, matiz, exposição individual, recorte, perfil e retoque por padrão, inclusive contra remoções por valores nulos. Usar operações de mescla parcial e manter a troca integral de preset como ação separada. Comparar prévia e exportação do revelador com recorte alinhado, antes e depois do retoque. Não converter diretamente uma força de setor em valor XMP sem medir o resultado.

## Matriz de validação para cada destino

Registrar versão do aplicativo, edição, SO, CPU/GPU, domínio, transferência, faixa, perfil, posição do efeito, versão do motor, receita, precisão e codec. Para cada teste preencher **aprovado**, **reprovado**, **indisponível** ou **pendente**, com evidência correspondente.

1. Identidade em rampas, cinzas, primárias, bordas e transparência.
2. Transformação conhecida, comparação com a referência e relatório por canal.
3. Troca de mídia, proxy, redimensionamento, ordem de operações e cache.
4. Reabertura, duplicação, exclusão, desfazer, cancelamento e plugin ausente.
5. Prévia e arquivo final, isolando perdas por codec. Medir tempo, memória e erro.
6. Instalação limpa e remoção em ambiente isolado, sem alterar projetos originais.

Usar adaptadores separados e instruções de build que obtenham SDKs pelos canais oficiais. Não adicionar SDKs restritos ou binários proprietários ao repositório. As APIs e requisitos devem ser reconfirmados na versão efetivamente testada.
