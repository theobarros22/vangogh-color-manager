# SPDX-License-Identifier: Apache-2.0
"""Linha de comando: python -m vangogh {validar,migrar,hash,aplicar} ..."""
import argparse
from fractions import Fraction
import json
import sys
from pathlib import Path

from . import __version__, espacos as E, lut as L, receita as R, video as V


def _ler(caminho):
    return Path(caminho).read_bytes()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m vangogh", description="Receitas de cor VanGogh v1")
    ap.add_argument("--version", action="version", version=f"vangogh {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validar", help="valida uma receita v1 e mostra o hash canônico")
    v.add_argument("arquivo")
    m = sub.add_parser("migrar", help="converte vangogh.preview/0 em v1")
    m.add_argument("arquivo")
    m.add_argument("--id", default="preview")
    m.add_argument("--nome", default="Receita do painel")
    m.add_argument("-o", "--saida")
    h = sub.add_parser("hash", help="imprime o hash canônico")
    h.add_argument("arquivo")
    a = sub.add_parser("aplicar", help="aplica a receita a cores RGB lineares")
    a.add_argument("arquivo")
    a.add_argument("rgb", nargs="+", type=float, help="trincas R G B")
    e = sub.add_parser("exportar-lut", help="gera LUT CUBE e manifesto a partir de uma receita v1")
    e.add_argument("arquivo")
    e.add_argument("-n", "--tamanho", type=int, default=33, choices=L.TAMANHOS)
    e.add_argument("--politica", default="recortar", choices=L.POLITICAS)
    e.add_argument("--interpolacao", default="tetraedrica", choices=L.INTERPOLACOES)
    e.add_argument("--entrada", default=E.TRABALHO_V1, choices=list(E.ESPACOS), help="sinal que o consumidor entrega")
    e.add_argument("--saida", default=E.TRABALHO_V1, choices=list(E.ESPACOS), help="sinal que o consumidor espera")
    e.add_argument("-o", "--pasta", default=".")
    vl = sub.add_parser("validar-lut", help="confere manifesto, LUT e, opcionalmente, a receita")
    vl.add_argument("manifesto")
    vl.add_argument("--receita")
    vs = sub.add_parser("video-sondar", help="mostra codec, bits, faixa, primárias, transferência e matriz de um vídeo")
    vs.add_argument("video")
    vp = sub.add_parser("video-planos", help="lista os planos de um vídeo por cortes secos")
    vp.add_argument("video")
    va = sub.add_parser("video-aplicar", help="aplica uma LUT do VanGogh (com manifesto) a um vídeo, sem sobrescrever")
    va.add_argument("entrada")
    va.add_argument("saida")
    va.add_argument("manifesto", help="arquivo .manifest.json; a LUT é lida da mesma pasta")
    va.add_argument("--codec", default="prores", choices=list(V.CODECS))
    va.add_argument("--pix", help="yuv422p10le (padrão), yuv444p10le, yuv422p12le ou yuv444p12le")
    va.add_argument("--espaco", help="declara o espaço quando o arquivo não tem etiqueta (ex.: rec709-bt1886)")
    va.add_argument("--faixa", choices=["limited", "full"], help="declara a faixa quando falta etiqueta")
    va.add_argument("--matriz", choices=list(V.MATRIZ_ZSCALE), help="declara a matriz quando falta etiqueta")
    cl = sub.add_parser("clonar", help="estima uma receita v1 a partir de quadros de referência de vídeo")
    modo = cl.add_mutually_exclusive_group(required=True)
    modo.add_argument("--antes", help="vídeo original (modo pares: com --depois, o mesmo material graduado)")
    modo.add_argument("--origem", help="vídeo a graduar (modo só referência: com --referencia)")
    cl.add_argument("--depois")
    cl.add_argument("--referencia", help="vídeo com o look desejado, sem correspondência com a origem")
    cl.add_argument("--quadros", help="índices separados por vírgula (padrão: 4 espalhados pelo vídeo)")
    cl.add_argument("--quadros-referencia", help="índices na referência (modo só referência)")
    cl.add_argument("--id", default="look-clonado")
    cl.add_argument("--nome", default="Look clonado")
    cl.add_argument("--espaco", help="declara o espaço quando o arquivo não tem etiqueta (ex.: rec709-bt1886)")
    cl.add_argument("--faixa", choices=["limited", "full"])
    cl.add_argument("--matriz", choices=list(V.MATRIZ_ZSCALE))
    cl.add_argument("-o", "--saida", required=True, help="receita v1 (.json); o relatório vai em <saida>.relatorio.json")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "clonar":
            return _clonar(args, ap)
        if args.cmd.startswith("video-"):
            return _video(args)
        if args.cmd == "migrar":
            texto = R.serializar(R.migrar_preview0(_ler(args.arquivo), args.id, args.nome))
            if args.saida:
                Path(args.saida).write_text(texto, encoding="utf-8", newline="\n")
                print(f"gravado {args.saida}", file=sys.stderr)
            else:
                sys.stdout.write(texto)
            return 0
        if args.cmd == "validar-lut":
            man = json.loads(_ler(args.manifesto))
            cube = Path(args.manifesto).parent / man["artifact"]["file"]
            rec = R.ler(_ler(args.receita)) if args.receita else None
            L.validar_par(man, _ler(cube), rec)
            print(f"válida: {man['artifact']['file']} {man['artifact']['size']}³ · receita {man['recipe']['id']} "
                  f"rev {man['recipe']['revision']}{' (conferida)' if rec else ''}")
            return 0
        rec = R.ler(_ler(args.arquivo))
        if args.cmd == "exportar-lut":
            nome, dados, man = L.exportar(rec, args.tamanho, args.politica, args.interpolacao,
                                       args.entrada, args.saida)
            pasta = Path(args.pasta)
            pasta.mkdir(parents=True, exist_ok=True)
            (pasta / nome).write_bytes(dados)
            manifesto = pasta / (nome[:-5] + ".manifest.json")
            manifesto.write_text(L.serializar_manifesto(man), encoding="utf-8", newline="\n")
            print(f"gravados {pasta / nome} e {manifesto}; {man['transform']['clipped_grid_points']} vértices recortados")
            return 0
        if args.cmd == "validar":
            neutra = " (neutra)" if R.neutra(rec) else ""
            print(f"válida: {rec['id']} rev {rec['revision']} · {len(rec['operations'])} operações{neutra}")
            print(R.hash_receita(rec))
        elif args.cmd == "hash":
            print(R.hash_receita(rec))
        elif args.cmd == "aplicar":
            if len(args.rgb) % 3:
                ap.error("informe valores em trincas R G B")
            cores = [tuple(args.rgb[i:i+3]) for i in range(0, len(args.rgb), 3)]
            print(json.dumps([R.aplicar(c, rec) for c in cores], allow_nan=False))
        return 0
    except R.ReceitaInvalida as e:
        for erro in e.erros:
            print(f"erro: {erro}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError) as e:  # inclui VideoInvalido e ClonagemInvalida
        print(f"erro: {e}", file=sys.stderr)
        return 2


def _quadros_padrao(arquivo, n=4):
    total = V.sondar(arquivo).get("quadros") or 1
    return sorted({min(total - 1, round((k + 0.5) * total / n)) for k in range(n)})


def _indices(texto, arquivo):
    return [int(x) for x in texto.split(",")] if texto else _quadros_padrao(arquivo)


def _clonar(args, ap):
    from . import clonar as C
    declarado = {k: v for k, v in (("espaco", args.espaco), ("faixa", args.faixa), ("matriz", args.matriz)) if v} or None
    saida = Path(args.saida)
    if saida.exists():
        raise ValueError(f"{saida} já existe; o VanGogh nunca sobrescreve")
    if args.antes:
        if not args.depois:
            ap.error("--antes exige --depois")
        q = _indices(args.quadros, args.antes)
        sig, antes = V.quadros_rgb(args.antes, q, largura=120, declarado=declarado, bloco=4)
        sig2, depois = V.quadros_rgb(args.depois, q, largura=120, declarado=declarado, bloco=4)
        if sig2["espaco"] != sig["espaco"]:
            raise ValueError(f"antes é {sig['espaco']} e depois é {sig2['espaco']}")
        r = C.clonar_pares(C.preparar_pares(antes, depois, sig["espaco"]), sig["espaco"], id_=args.id, nome=args.nome)
        r["quadros"] = q
    else:
        if not args.referencia:
            ap.error("--origem exige --referencia")
        sig, origem = V.quadros_rgb(args.origem, _indices(args.quadros, args.origem), largura=240, declarado=declarado)
        sig2, ref = V.quadros_rgb(args.referencia, _indices(args.quadros_referencia, args.referencia), largura=240,
                                  declarado=declarado)
        r = C.clonar_referencia(origem, ref, sig["espaco"], id_=args.id, nome=args.nome)
        if sig2["espaco"] != sig["espaco"]:
            r["motivo"] += f"; a referência é {sig2['espaco']}, comparada como sinal {sig['espaco']}"
    relatorio = {k: v for k, v in r.items() if k not in ("receita", "candidata")}
    relatorio["receita_hash"] = R.hash_receita(r["receita"]) if r.get("receita") else None
    Path(str(saida) + ".relatorio.json").write_text(json.dumps(relatorio, indent=1, ensure_ascii=False) + "\n", "utf-8")
    p = r.get("parametros") or {}
    resumo = ", ".join(f"{k} {v:.4f}" for k, v in p.items())
    print(f"{r['veredito']}: {r['motivo']}")
    if resumo:
        print(f"parâmetros: {resumo}")
    if r.get("receita"):
        saida.write_text(R.serializar(r["receita"]), encoding="utf-8", newline="\n")
        print(f"gravados {saida} e {saida}.relatorio.json")
        return 0
    print(f"receita não gravada; relatório em {saida}.relatorio.json")
    return 3


def _video(args):
    if args.cmd == "video-sondar":
        info = V.sondar(args.video)
        print(json.dumps(info, indent=1, ensure_ascii=False))
        try:
            print("sinal:", json.dumps(V.sinal(info), ensure_ascii=False))
        except V.VideoInvalido as e:
            print(f"sinal: {e}")
        return 0
    if args.cmd == "video-planos":
        info = V.sondar(args.video)
        fps = float(Fraction(info["fps"]))
        for i, (a, b) in enumerate(V.planos(args.video), 1):
            dur = f" · {(b - a + 1) / fps:.2f} s" if fps else ""
            print(f"plano {i:3d}: quadros {a}–{b} ({b - a + 1}){dur}")
        return 0
    man_path = Path(args.manifesto)
    man = json.loads(_ler(man_path))
    declarado = {k: v for k, v in (("espaco", args.espaco), ("faixa", args.faixa), ("matriz", args.matriz)) if v}
    r = V.aplicar(args.entrada, args.saida, man_path.parent / man["artifact"]["file"], man, args.codec,
                  declarado or None, args.pix)
    print(f"gravado {args.saida} ({r['codec']}, {r['pix_fmt']}) · receita {r['receita']['id']} · "
          f"manifesto em {args.saida}.vangogh.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
