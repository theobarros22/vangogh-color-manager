# Segurança

## Como relatar uma falha

Não publique os detalhes numa issue. Use **Security > Report a vulnerability** neste repositório. Se o botão não aparecer, abra uma issue pedindo um canal privado, sem descrever a falha. Só a versão atual da `main` recebe correções.

## O que o VanGogh protege

O VanGogh roda na sua máquina, sem conta e sem enviar nada para a rede. O risco está nos arquivos que chegam de outras pessoas (vídeos, PNG, receitas, planos de lote, manifestos, pasta de filme compartilhada) e nas páginas abertas no mesmo navegador do estúdio.

| Entrada | Proteção |
|---|---|
| Outra página no navegador | O estúdio escuta só em 127.0.0.1, confere `Host`, recusa pedidos de outro site à API (`Sec-Fetch-Site`), exige `Origin` e token para gravar, e não abre dentro de outra página (CSP e `X-Frame-Options`) |
| Pasta do filme | Leitura e gravação só dentro da pasta, mesmo com links simbólicos ou junções |
| Plano e manifesto de lote | Todos os caminhos são conferidos antes do primeiro arquivo gravado ou apagado |
| Manifesto de LUT | Só o nome de um arquivo ao lado do manifesto; caminhos relativos e de rede são recusados |
| PNG | Descompressão limitada ao tamanho que o cabeçalho declara, até 200 megapixels |
| Vídeo | Listas que apontam para outros arquivos (concat, HLS, DASH) são recusadas, mesmo com extensão de vídeo |
| FFmpeg | Procurado só nas pastas absolutas do `PATH`, em `VANGOGH_FFMPEG`/`VANGOGH_FFPROBE` ou ao lado do executável; nunca na pasta atual |

## O que fica fora

- Outro programa rodando com o seu usuário pode ler o que você lê, inclusive o token do estúdio.
- Um vídeo malformado pode explorar uma falha do próprio FFmpeg. Mantenha o FFmpeg atualizado.
- O executável do Windows ainda não tem assinatura digital. Baixe só de fonte em que confia.
- `aplicar_no_resolve.py` é código Python que roda dentro do Resolve. Rode só o que você mesmo gerou.
- Um plano de lote define as pastas de origem e destino. Confira as duas antes de aplicar um plano feito por outra pessoa.
