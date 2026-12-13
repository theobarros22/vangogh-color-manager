# SPDX-License-Identifier: Apache-2.0
"""Linha de comando: python -m vangogh {validar,migrar,hash,aplicar} ..."""
import argparse
import json
import sys
from pathlib import Path

from . import __version__, espacos as E, lut as L, receita as R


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
    except (OSError, ValueError, KeyError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
