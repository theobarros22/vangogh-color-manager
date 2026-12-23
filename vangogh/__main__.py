# SPDX-License-Identifier: Apache-2.0
"""Linha de comando: python -m vangogh {validar,migrar,hash,aplicar,exportar-lut,validar-lut,lote-*} ..."""
import argparse
from fractions import Fraction
import json
import sys
from pathlib import Path

from . import __version__, cadencia as CAD, casar as K, espacos as E, lote as B, lut as L, receita as R, video as V


def _ler(caminho):
    return Path(caminho).read_bytes()


def _saida_tolerante():
    """No Windows, stdout redirecionado usa cp1252, que não tem "≤", "³" e outros: um print
    derrubava o comando depois do trabalho feito. Troca o caractere em vez de falhar."""
    for fluxo in (sys.stdout, sys.stderr):
        try:
            fluxo.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None):
    _saida_tolerante()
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
    m2 = sub.add_parser("migrar-v2", help="converte uma receita v1 em v2 sem mudar o efeito")
    m2.add_argument("arquivo")
    m2.add_argument("-o", "--saida")
    m3 = sub.add_parser("migrar-v3", help="converte uma receita v1 ou v2 em v3 (curvas) sem mudar o efeito")
    m3.add_argument("arquivo")
    m3.add_argument("-o", "--saida")
    m4 = sub.add_parser("migrar-v4", help="converte uma receita v1, v2 ou v3 em v4 (secundárias) sem mudar o efeito")
    m4.add_argument("arquivo")
    m4.add_argument("-o", "--saida")
    m5 = sub.add_parser("migrar-v5", help="converte uma receita v1 a v4 em v5 (adaptação cromática) sem mudar o efeito")
    m5.add_argument("arquivo")
    m5.add_argument("-o", "--saida")
    br = sub.add_parser("branco", help="converte temperatura (K) e tint em branco xy para chromatic_adaptation")
    br.add_argument("kelvin", type=float)
    br.add_argument("--tint", type=float, default=0.0, help="Duv × 1000, positivo puxa para o magenta")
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
    e.add_argument("--superbrancos", action="store_true",
                   help="domínio 0..1,1: códigos acima do branco legal (Sony Rec.709 vai a 109 %%) não são cortados")
    e.add_argument("-o", "--pasta", default=".")
    vl = sub.add_parser("validar-lut", help="confere manifesto, LUT e, opcionalmente, a receita")
    vl.add_argument("manifesto")
    vl.add_argument("--receita")
    lp = sub.add_parser("lote-plano", help="planeja aplicar uma receita a uma pasta de PNG, sem gravar imagens")
    lp.add_argument("receita")
    lp.add_argument("origem")
    lp.add_argument("destino")
    lp.add_argument("-o", "--plano", default="vangogh-plano.json")
    la = sub.add_parser("lote-aplicar", help="executa um plano; sem --confirmar só mostra as diferenças")
    la.add_argument("plano")
    la.add_argument("--confirmar", action="store_true")
    lr = sub.add_parser("lote-reverter", help="apaga as saídas de um lote cujo hash ainda confere")
    lr.add_argument("destino")
    lr.add_argument("--confirmar", action="store_true")
    vs = sub.add_parser("video-sondar", help="mostra codec, bits, faixa, primárias, transferência e matriz de um vídeo")
    vs.add_argument("video")
    es = sub.add_parser("estudio", help="abre o painel com os vídeos de uma pasta (servidor só desta máquina)")
    es.add_argument("--pasta", required=True, help="pasta com os vídeos do filme; nada fora dela é lido")
    es.add_argument("--porta", type=int, default=8765, help="porta local (0 escolhe uma livre)")
    es.add_argument("--sem-navegador", action="store_true", help="não abre o navegador")
    ed = sub.add_parser("editores", help="pacote de LUTs por plano para DaVinci Resolve ou Premiere Pro")
    ed.add_argument("--pasta", required=True, help="pasta do estúdio (com vangogh/projeto.json)")
    ed.add_argument("--alvo", required=True, choices=["resolve", "premiere"])
    ed.add_argument("-n", "--tamanho", type=int, default=33, choices=[33, 65])
    ed.add_argument("--espaco", help="declara o espaço dos vídeos sem etiqueta (ex.: rec709-bt1886)")
    ed.add_argument("--faixa", choices=["limited", "full"])
    ed.add_argument("--matriz", choices=list(V.MATRIZ_ZSCALE))
    ig = sub.add_parser("igualar", help="leva o look de um plano aos outros da cena, corrigindo exposição e balanço de cada um")
    ig.add_argument("--pasta", required=True, help="pasta do estúdio; as receitas vão para vangogh/projeto.json")
    ig.add_argument("--referencia", required=True, help="vídeo do plano aprovado, relativo à pasta")
    ig.add_argument("--plano", type=int, default=1, help="número do plano aprovado (como em video-planos)")
    ig.add_argument("--receita", help="look aprovado (.json); sem isto, usa a receita já guardada nesse plano")
    ig.add_argument("--planos", help="planos da cena no mesmo vídeo, como 3-9 ou 3,5,7-9")
    ig.add_argument("--videos", nargs="+", default=[], help="outros vídeos da cena, relativos à pasta (todos os planos deles)")
    ig.add_argument("--substituir", action="store_true", help="refaz também os planos com receita guardada à mão")
    ig.add_argument("--espaco", help="declara o espaço dos vídeos sem etiqueta (ex.: rec709-bt1886)")
    ig.add_argument("--faixa", choices=["limited", "full"])
    ig.add_argument("--matriz", choices=list(V.MATRIZ_ZSCALE))
    rf = sub.add_parser("renderizar", help="renderiza o vídeo inteiro, cada plano com a receita guardada no projeto")
    rf.add_argument("--pasta", required=True, help="pasta do estúdio (com vangogh/projeto.json)")
    rf.add_argument("--videos", nargs="+", help="vídeos, relativos à pasta (padrão: todos os que têm receita guardada)")
    rf.add_argument("--codec", default="prores", choices=list(V.CODECS))
    rf.add_argument("-n", "--tamanho", type=int, default=33, choices=[33, 65])
    rf.add_argument("--superbrancos", action="store_true", help="LUTs com domínio 0..1,1")
    rf.add_argument("--espaco", help="declara o espaço dos vídeos sem etiqueta (ex.: rec709-bt1886)")
    rf.add_argument("--faixa", choices=["limited", "full"])
    rf.add_argument("--matriz", choices=list(V.MATRIZ_ZSCALE))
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
    vc = sub.add_parser("video-cadencia", help="sugere como levar cada vídeo à cadência da timeline (não grava nada)")
    vc.add_argument("videos", nargs="+")
    vc.add_argument("--alvo", default="24000/1001", help="quadros/s da timeline (padrão 24000/1001)")
    vf = sub.add_parser("video-conformar", help="converte a cadência de um vídeo: conformar, descartar ou interpolar")
    vf.add_argument("entrada")
    vf.add_argument("saida")
    vf.add_argument("--modo", required=True, choices=CAD.MODOS)
    vf.add_argument("--alvo", default="24000/1001")
    vf.add_argument("--codec", default="prores", choices=list(V.CODECS),
                    help="usado quando há recodificação (descartar, interpolar, ou conformar codec sem cópia)")
    vf.add_argument("--audio", action="store_true", help="mantém o áudio (em conformar, desacelerado com atempo)")
    vf.add_argument("--recodificar", action="store_true",
                    help="em conformar, recodifica em vez de copiar (não perde os quadros iniciais de GOP aberto)")
    cc = sub.add_parser("casar-cameras", help="LUT que leva uma câmera à cor da câmera de referência (carta ou plano comum)")
    cc.add_argument("--referencia", required=True, help="vídeo da câmera de referência (ex.: Osmo Pocket 4)")
    cc.add_argument("--camera", required=True, help="vídeo da câmera a casar")
    cc.add_argument("--modo", choices=["carta", "plano"], default="carta")
    cc.add_argument("--quadro-referencia", type=int, default=0)
    cc.add_argument("--quadro", type=int, default=0)
    cc.add_argument("--carta-referencia", help="x0,y0,x1,y1 da carta 6×4 na referência, em fração da imagem")
    cc.add_argument("--carta", help="x0,y0,x1,y1 da carta 6×4 na câmera")
    cc.add_argument("--espaco-referencia", help="declara o espaço da referência (padrão: etiquetas do arquivo)")
    cc.add_argument("--espaco", help="declara o espaço da câmera (padrão: etiquetas do arquivo)")
    cc.add_argument("--receita", help="receita v1 de look a compor na mesma LUT (aplicada depois do casamento)")
    cc.add_argument("--saida-espaco", choices=list(E.ESPACOS), help="sinal de saída (padrão: o da câmera)")
    cc.add_argument("-n", "--tamanho", type=int, default=33, choices=L.TAMANHOS)
    cc.add_argument("--politica", default="recortar", choices=L.POLITICAS)
    cc.add_argument("--superbrancos", action="store_true")
    cc.add_argument("--id", default="casamento")
    cc.add_argument("-o", "--pasta", default=".")
    cl = sub.add_parser("clonar", help="estima uma receita v1 a partir de quadros de referência de vídeo")
    modo = cl.add_mutually_exclusive_group(required=True)
    modo.add_argument("--antes", help="vídeo original (modo pares: com --depois, o mesmo material graduado)")
    modo.add_argument("--origem", help="vídeo a graduar (modo só referência: com --referencia)")
    cl.add_argument("--depois")
    cl.add_argument("--referencia", nargs="+",
                    help="material com o look desejado, sem correspondência com a origem: um vídeo ou, com --curvas, "
                         "vários vídeos e imagens paradas (JPEG, PNG)")
    cl.add_argument("--balanco", action="store_true",
                    help="modo pares: se a v1 não bastar, tenta a receita v2 com balanço de branco")
    cl.add_argument("--curvas", action="store_true",
                    help="estima também curvas por canal e de matiz (receita v3)")
    cl.add_argument("--quadros", help="índices separados por vírgula (padrão: 4 espalhados pelo vídeo)")
    cl.add_argument("--quadros-referencia", help="índices na referência (modo só referência)")
    cl.add_argument("--id", default="look-clonado")
    cl.add_argument("--nome", default="Look clonado")
    cl.add_argument("--espaco", help="declara o espaço quando o arquivo não tem etiqueta (ex.: rec709-bt1886)")
    cl.add_argument("--faixa", choices=["limited", "full"])
    cl.add_argument("--matriz", choices=list(V.MATRIZ_ZSCALE))
    cl.add_argument("-o", "--saida", required=True, help="receita (.json); o relatório vai em <saida>.relatorio.json")
    args = ap.parse_args(argv)
    try:
        if args.cmd == "clonar":
            return _clonar(args, ap)
        if args.cmd == "casar-cameras":
            return _casar(args, ap)
        if args.cmd.startswith("lote-"):
            return _lote(args)
        if args.cmd == "estudio":
            return _estudio(args)
        if args.cmd == "igualar":
            return _igualar(args, ap)
        if args.cmd == "renderizar":
            return _renderizar(args)
        if args.cmd == "editores":
            return _editores(args)
        if args.cmd.startswith("video-"):
            return _video(args)
        if args.cmd in ("migrar-v2", "migrar-v3", "migrar-v4", "migrar-v5"):
            alvo = {"migrar-v2": R.ESQUEMA_V2, "migrar-v3": R.ESQUEMA_V3, "migrar-v4": R.ESQUEMA_V4,
                    "migrar-v5": R.ESQUEMA_V5}[args.cmd]
            texto = R.serializar(R.migrar_v1(R.ler(_ler(args.arquivo)), alvo=alvo))
            if args.saida:
                Path(args.saida).write_text(texto, encoding="utf-8", newline="\n")
                print(f"gravado {args.saida}", file=sys.stderr)
            else:
                sys.stdout.write(texto)
            return 0
        if args.cmd == "branco":
            from . import adaptacao as AD
            x, y = AD.branco_de_temperatura(args.kelvin, args.tint)
            print(json.dumps({"op": "chromatic_adaptation", "method": "bradford",
                              "source_white": [round(x, 6), round(y, 6)]}))
            return 0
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
            cube = L.cubo_do_manifesto(args.manifesto, man)
            rec = R.ler(_ler(args.receita)) if args.receita else None
            L.validar_par(man, _ler(cube), rec)
            print(f"válida: {man['artifact']['file']} {man['artifact']['size']}³ · receita {man['recipe']['id']} "
                  f"rev {man['recipe']['revision']}{' (conferida)' if rec else ''}")
            return 0
        rec = R.ler(_ler(args.arquivo))
        if args.cmd == "exportar-lut":
            nome, dados, man = L.exportar(rec, args.tamanho, args.politica, args.interpolacao,
                                       args.entrada, args.saida, superbrancos=args.superbrancos)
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
        r = C.clonar_pares(C.preparar_pares(antes, depois, sig["espaco"]), sig["espaco"], id_=args.id, nome=args.nome,
                           balanco=args.balanco, curvas=args.curvas)
        r["quadros"] = q
    else:
        if not args.referencia:
            ap.error("--origem exige --referencia")
        imagens = [a for a in args.referencia if Path(a).suffix.lower() in V.IMAGENS]
        if args.curvas or imagens or len(args.referencia) > 1:
            if not args.curvas:
                ap.error("imagens paradas ou mais de uma referência exigem --curvas")
            return _gravar_clone(_clonar_curvas(args, declarado), saida)
        args.referencia = args.referencia[0]
        sig, origem = V.quadros_rgb(args.origem, _indices(args.quadros, args.origem), largura=240, declarado=declarado)
        sig2, ref = V.quadros_rgb(args.referencia, _indices(args.quadros_referencia, args.referencia), largura=240,
                                  declarado=declarado)
        r = C.clonar_referencia(origem, ref, sig["espaco"], id_=args.id, nome=args.nome)
        if sig2["espaco"] != sig["espaco"]:
            r["motivo"] += f"; a referência é {sig2['espaco']}, comparada como sinal {sig['espaco']}"
    return _gravar_clone(r, saida)


def _clonar_curvas(args, declarado):
    from . import clonar_curvas as CC
    lista = [int(x) for x in args.quadros.split(",")] if args.quadros else None
    sig, origem = V.amostras_reduzidas(args.origem, lista, declarado=declarado)
    ref = []
    for arq in args.referencia:
        lista = [int(x) for x in args.quadros_referencia.split(",")] if args.quadros_referencia else None
        ref += V.amostras_reduzidas(arq, lista, quantos=12)[1]
    r = CC.de_referencia([V.sem_tarjas(q) for q in origem], [V.sem_tarjas(q) for q in ref], args.id, args.nome)
    return {**r, "espaco_sinal": sig["espaco"], "quadros": [q["indice"] for q in origem]}


def _gravar_clone(r, saida):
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


def _resumo(plano):
    print(f"receita {plano['receita']['id']} rev {plano['receita']['revision']} · {plano['hash_receita'][:19]}…")
    print(f"origem  {plano['origem']}\ndestino {plano['destino']} (originais não são alterados)")
    for it in plano["itens"]:
        if it["estado"] == "pronto":
            pv = it["previsao"]
            print(f"  pronto   {it['arquivo']}  {it['largura']}×{it['altura']} {it['bits']} bits · muda até "
                  f"{pv['mudanca_max_codigos']} códigos (média {pv['mudanca_media_codigos']}) · "
                  f"{pv['fora_da_faixa_pct']}% recorta")
        else:
            print(f"  recusado {it['arquivo']}  {it['motivo']}")
    r = plano["resumo"]
    print(f"{r['prontos']} prontos, {r['recusados']} recusados")


def _lote(args):
    if args.cmd == "lote-plano":
        plano = B.planejar(R.ler(_ler(args.receita)), args.origem, args.destino)
        Path(args.plano).write_text(json.dumps(plano, indent=1, ensure_ascii=False) + "\n", "utf-8")
        _resumo(plano)
        print(f"plano gravado em {args.plano}; aplique com: python -m vangogh lote-aplicar {args.plano} --confirmar")
        return 0
    if args.cmd == "lote-aplicar":
        plano = json.loads(_ler(args.plano))
        _resumo(plano)
        if not args.confirmar:
            print("nada gravado: repita com --confirmar para aplicar", file=sys.stderr)
            return 3
        try:
            man = B.aplicar(plano, ao_item=lambda i, it: print(f"[{i + 1}/{len(plano['itens'])}] {it['arquivo']}",
                                                                 file=sys.stderr))
        except KeyboardInterrupt:
            print("cancelado: itens já gravados estão completos e no manifesto; nenhum arquivo parcial", file=sys.stderr)
            return 130
        cont = {}
        for it in man["itens"]:
            cont[it["estado"]] = cont.get(it["estado"], 0) + 1
        print(f"lote {man['estado']}: " + ", ".join(f"{v} {k}" for k, v in sorted(cont.items()))
              + f" · manifesto em {Path(plano['destino']) / 'vangogh-lote.json'}")
        return 0 if all(it["estado"] in ("gravado", "recusado") for it in man["itens"]) else 4
    if not args.confirmar:
        print("nada apagado: repita com --confirmar", file=sys.stderr)
        return 3
    r = B.reverter(args.destino)
    print(f"{len(r['apagados'])} saídas apagadas; {len(r['mantidos_por_alteracao_ou_ausencia'])} mantidas "
          "(alteradas ou ausentes)")
    return 0


def _casar(args, ap):
    dec_ref = {"espaco": args.espaco_referencia} if args.espaco_referencia else None
    dec_cam = {"espaco": args.espaco} if args.espaco else None
    if args.modo == "carta":
        if not (args.carta and args.carta_referencia):
            ap.error("modo carta precisa de --carta e --carta-referencia")
        ler = lambda txt: [float(v) for v in txt.split(",")]  # noqa: E731
        sig_r, ref, _ = K.amostrar_carta(args.referencia, args.quadro_referencia, ler(args.carta_referencia), dec_ref)
        sig_c, cam, _ = K.amostrar_carta(args.camera, args.quadro, ler(args.carta), dec_cam)
        r = K.casar_carta(cam, ref, sig_c["espaco"], sig_r["espaco"])
    else:
        sig_r, qr = V.quadros_rgb(args.referencia, [args.quadro_referencia], declarado=dec_ref)
        sig_c, qc = V.quadros_rgb(args.camera, [args.quadro], declarado=dec_cam)
        r = K.casar_plano(qc[0]["rgb"], qr[0]["rgb"], sig_c["espaco"], sig_r["espaco"])
    rec = R.ler(_ler(args.receita)) if args.receita else None
    nome, dados, man = K.exportar(r["matriz"], sig_c["espaco"], args.tamanho, rec, args.saida_espaco,
                                  args.politica, args.superbrancos, args.id)
    man["camera_match"]["report"] = r
    pasta = Path(args.pasta)
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / nome).write_bytes(dados)
    manifesto = pasta / (nome[:-5] + ".manifest.json")
    manifesto.write_text(L.serializar_manifesto(man), encoding="utf-8", newline="\n")
    if r["modo"] == "carta":
        v = r["validacao_deixando_uma_de_fora"]
        print(f"{r['veredito']}: erro antes p95 {r['erro_antes']['p95']:.1f} códigos; "
              f"validação p95 {v['p95']:.2f} (limite {r['limite_p95_codigos']:g})")
    else:
        print(f"{r['veredito']}: ganhos R G B {', '.join(f'{g:.3f}' for g in r['ganhos'])} ({r['nota']})")
    print(f"gravados {pasta / nome} e {manifesto}")
    return 0 if r["veredito"] != "parcial" else 2


def _editores(args):
    from . import editores as ED
    declarado = {k: getattr(args, k) for k in ("espaco", "faixa", "matriz") if getattr(args, k)}
    destino, indice = ED.pacote(args.pasta, args.alvo, args.tamanho, declarado or None)
    print(f"{len(indice['planos'])} planos -> {destino}")
    for r in indice["recusados"]:
        print(f"recusado {r['video']}: {r['motivo']}", file=sys.stderr)
    for a in indice["avisos"]:
        print(f"- {a}")
    return 0


def _lista_planos(texto, total):
    """"3,5,7-9" -> [3, 5, 7, 8, 9], de 1 a `total`."""
    saida = set()
    for parte in texto.split(","):
        a, _, b = parte.strip().partition("-")
        if not a.isdigit() or (b and not b.isdigit()):
            raise ValueError(f"lista de planos inválida: {texto!r}")
        a, b = int(a), int(b or a)
        if not 1 <= a <= b <= total:
            raise ValueError(f"planos {parte.strip()} fora de 1 a {total}")
        saida.update(range(a, b + 1))
    return sorted(saida)


def _igualar(args, ap):
    from . import estudio as ES
    if not (args.planos or args.videos):
        ap.error("diga os planos da cena com --planos, --videos ou os dois")
    est = ES.Estudio(args.pasta)
    planos = est.planos(args.referencia)
    ref = planos[_lista_planos(str(args.plano), len(planos))[0] - 1]
    if args.receita:
        look = R.ler(_ler(args.receita))
    else:
        guardado = est.projeto(args.referencia).get(f"{ref['primeiro']}-{ref['ultimo']}")
        if not guardado:
            raise ValueError("esse plano não tem receita guardada; informe --receita")
        look = guardado["receita"]
    alvos = [{"arquivo": v} for v in args.videos]
    if args.planos:
        alvos.insert(0, {"arquivo": args.referencia,
                         "planos": [planos[i - 1] for i in _lista_planos(args.planos, len(planos))]})
    base = {k: getattr(args, k) for k in ("espaco", "faixa", "matriz", "substituir")}
    revisar = 0
    for alvo in alvos:
        r = est.igualar({**base, "referencia": {"arquivo": args.referencia, **ref}, "receita": look, "alvo": alvo})
        for p in r["resultados"]:
            txt = p.get("motivo")
            if p["estado"] == "igualado":
                baixa = p["confianca"] == "baixa"
                txt = (f"{p['ev']:+.2f} stop, R {p['ganhos'][0]:.3f}, B {p['ganhos'][2]:.3f}"
                       + (" · REVISAR: os planos têm pouca cor em comum" if baixa else ""))
                revisar += baixa
            revisar += p["estado"] == "recusado"
            print(f"{alvo['arquivo']} {p['primeiro']}–{p['ultimo']}: {p['estado']} · {txt}")
    print(f"receitas em {est.arquivo_projeto}; {revisar} para revisar. É uma estimativa: confira todos ao lado da referência")
    return 0


def _renderizar(args):
    from . import estudio as ES
    est = ES.Estudio(args.pasta)
    videos = args.videos or sorted(est._ler_projeto()["videos"])
    if not videos:
        raise ValueError("nenhum plano tem receita guardada nesta pasta")
    base = {k: getattr(args, k) for k in ("codec", "tamanho", "superbrancos", "espaco", "faixa", "matriz")}
    falhas = 0
    for v in videos:
        try:
            r = est.renderizar({**base, "arquivo": v}, esperar=True)
        except (ES.EstudioInvalido, V.VideoInvalido) as e:
            r = {"estado": "recusado", "erro": str(e)}
        if r["estado"] != "pronto":
            falhas += 1
            print(f"{v}: {r['estado']} · {r['erro']}", file=sys.stderr)
            continue
        print(f"{v} -> {r['saida']} · {r['planos']} planos, {r['quadros']} quadros, {r['bytes'] / 1e6:.0f} MB, {r['tempo_s']:.0f} s")
        for s in r["sem_receita"]:
            print(f"  atenção: quadros {s['primeiro']}–{s['ultimo']} sem receita saíram sem look")
    return 1 if falhas else 0


def _estudio(args):
    from . import estudio as ES
    srv = ES.servidor(args.pasta, args.porta)
    url = ES.endereco(srv)
    print(f"estúdio em {url} · pasta {srv.estudio.pasta} · Ctrl+C encerra", flush=True)
    if not args.sem_navegador:
        import webbrowser
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def _video(args):
    if args.cmd == "video-sondar":
        info = V.sondar(args.video)
        print(json.dumps(info, indent=1, ensure_ascii=False))
        try:
            print("sinal:", json.dumps(V.sinal(info), ensure_ascii=False))
        except V.VideoInvalido as e:
            print(f"sinal: {e}")
        return 0
    if args.cmd == "video-cadencia":
        for v in args.videos:
            info = V.sondar(v)
            modo, motivo = CAD.recomendar(info["fps"], Fraction(args.alvo))
            print(f"{v}: {info['fps']} → {modo or 'nada a fazer'} · {motivo}")
        return 0
    if args.cmd == "video-conformar":
        r = CAD.conformar(args.entrada, args.saida, args.modo, Fraction(args.alvo), args.codec, args.audio,
                        copiar=not args.recodificar)
        print(f"gravado {args.saida}: {r['saida']['quadros']} quadros a {r['saida']['fps']} · {r['codec']} · "
              f"velocidade {r['velocidade']:.0%} · manifesto em {args.saida}.cadencia.json")
        if r.get("quadros_iniciais_perdidos"):
            print(f"atenção: {r['quadros_iniciais_perdidos']} quadros iniciais de GOP aberto ficaram de fora; "
                  "use --recodificar se precisar deles")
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
    r = V.aplicar(args.entrada, args.saida, L.cubo_do_manifesto(man_path, man), man, args.codec,
                  declarado or None, args.pix)
    print(f"gravado {args.saida} ({r['codec']}, {r['pix_fmt']}) · receita {r['receita']['id']} · "
          f"manifesto em {args.saida}.vangogh.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
