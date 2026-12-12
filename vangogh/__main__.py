# SPDX-License-Identifier: Apache-2.0
"""Linha de comando: python -m vangogh {validar,migrar,hash,aplicar} ..."""
import argparse
import json
import sys
from pathlib import Path

from . import __version__, receita as R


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
    args = ap.parse_args(argv)
    try:
        if args.cmd == "migrar":
            texto = R.serializar(R.migrar_preview0(_ler(args.arquivo), args.id, args.nome))
            if args.saida:
                Path(args.saida).write_text(texto, encoding="utf-8", newline="\n")
                print(f"gravado {args.saida}", file=sys.stderr)
            else:
                sys.stdout.write(texto)
            return 0
        rec = R.ler(_ler(args.arquivo))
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
    except (OSError, ValueError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
