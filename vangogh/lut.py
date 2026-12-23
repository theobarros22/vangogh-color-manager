# SPDX-License-Identifier: Apache-2.0
"""LUT 3D em formato CUBE com manifesto verificável (P3).

A LUT é um derivado de uma receita v1 e nunca a substitui. O manifesto liga os
bytes da LUT ao hash canônico da receita, declara domínio, ordem, tamanho,
precisão e política fora do domínio, e permite detectar troca de arquivo e
aplicação duplicada. Interpolação tetraédrica e trilinear próprias, sem
dependências, para validar consumidores.
"""
import hashlib
import json
import re
from math import isfinite, tanh
from pathlib import Path

from . import __version__
from . import espacos as E
from . import receita as R

ESQUEMA_MANIFESTO = "vangogh.lut-manifest/1"
TAMANHOS = (2, 17, 33, 65)
CASAS = 10
POLITICAS = ("recortar", "recusar", "suave")
OMBRO_INICIO = 0.6  # política "suave": luz linear de tela a partir da qual o ombro começa
INTERPOLACOES = ("tetraedrica", "trilinear")
# Domínio estendido para superbrancos (lacuna 9, docs/CAMERAS.md). Em faixa limitada, o
# código 255 de 8 bits é (255 − 16)/219 = 1,0913 e o 1023 de 10 bits é (1023 − 64)/876 =
# 1,0947 depois da conversão para faixa total. Com DOMAIN_MAX 1,1 a LUT cobre os dois e o
# lut3d do FFmpeg escala a entrada em vez de cortá-la em 1 (medido em 6.1.1 e 8.1.1).
DOMINIO_PADRAO = 1.0
DOMINIO_ESTENDIDO = 1.1
DOMINIOS = (DOMINIO_PADRAO, DOMINIO_ESTENDIDO)


class LutInvalida(ValueError):
    pass


def ombro(x, k=OMBRO_INICIO):
    """Compressão das altas luzes por canal, em luz linear de tela: identidade até `k`, depois
    k + (1 − k)·tanh((x − k)/(1 − k)). Contínua com a primeira derivada em `k`, monotônica,
    tende a 1 sem atingir. Abaixo de 0 não mexe (o recorte em 0 continua)."""
    return x if x <= k else k + (1 - k) * tanh((x - k) / (1 - k))


def cadeia(receita, entrada=E.TRABALHO_V1, saida=E.TRABALHO_V1, suave=False):
    """Função exata sinal de `entrada` -> receita no espaço de trabalho v1 -> sinal de `saida`.

    Com entrada e saída iguais ao espaço de trabalho, é a própria receita (mesmos bits).
    Com `suave`, aplica `ombro` na luz linear do espaço de saída antes de codificar.
    """
    rec = R.validar(receita)
    if entrada == E.TRABALHO_V1 and saida == E.TRABALHO_V1 and not suave:
        return lambda rgb: R.aplicar(rgb, rec)
    ida, volta = E.Conversor(entrada, E.TRABALHO_V1), E.Conversor(E.TRABALHO_V1, saida)
    if not suave:
        return lambda rgb: volta(R.aplicar(ida(rgb), rec))
    para_saida_lin = E.Conversor(E.TRABALHO_V1, {**E.espaco(saida), "transfer": "linear"})
    codificar = E.Conversor({**E.espaco(saida), "transfer": "linear"}, saida)
    return lambda rgb: codificar(tuple(ombro(c) for c in para_saida_lin(R.aplicar(ida(rgb), rec))))


def gerar_grade(receita, n, politica="recortar", entrada=E.TRABALHO_V1, saida=E.TRABALHO_V1,
                dominio=DOMINIO_PADRAO):
    """Amostra a cadeia nos n³ vértices de [0, dominio]³ do sinal de entrada. Devolve (grade, recortados).

    A grade é indexada [b][g][r] -> (R, G, B); na serialização R varia mais rápido.
    Com domínio estendido, "recortar" limita a saída a [0, dominio]: a identidade preserva os
    superbrancos; "suave" os comprime abaixo de 1 (branco legal) sem achatá-los.
    """
    if dominio not in DOMINIOS:
        raise LutInvalida(f"domínio {dominio} fora de {DOMINIOS}")
    if dominio != DOMINIO_PADRAO and (E.espaco(entrada)["transfer"] == "linear"
                                      or E.espaco(saida)["transfer"] == "linear"):
        raise LutInvalida("superbrancos só existem em sinal codificado; entrada e saída não podem ser lineares")
    if n not in TAMANHOS:
        raise LutInvalida(f"tamanho {n} fora de {TAMANHOS}")
    if politica not in POLITICAS:
        raise LutInvalida(f"política desconhecida {politica!r}")
    if politica == "suave" and (E.espaco(saida)["transfer"] == "linear" or saida in E.LOG_CAMERA):
        raise LutInvalida("a política suave só vale para saída de tela (sinal codificado)")
    f = cadeia(receita, entrada, saida, suave=politica == "suave")
    passos = [dominio * i / (n - 1) for i in range(n)]
    grade, recortados = [], 0
    for b in passos:
        plano = []
        for g in passos:
            linha = []
            for r in passos:
                v = f((r, g, b))
                if min(v) < 0 or max(v) > dominio:
                    if politica == "recusar":
                        raise LutInvalida(f"saída {v} fora de [0, {dominio:g}] em {(r, g, b)}")
                    recortados += 1
                    v = tuple(min(dominio, max(0.0, c)) for c in v)
                linha.append(v)
            plano.append(linha)
        grade.append(plano)
    return grade, recortados


def serializar_cube(grade, titulo, dominio=DOMINIO_PADRAO):
    n = len(grade)
    if not re.fullmatch(r"[A-Za-z0-9 ._-]{1,80}", titulo):
        raise LutInvalida("título com caracteres não permitidos")
    if dominio not in DOMINIOS:
        raise LutInvalida(f"domínio {dominio} fora de {DOMINIOS}")
    linhas = [f'TITLE "{titulo}"', f"LUT_3D_SIZE {n}", "DOMAIN_MIN 0 0 0", "DOMAIN_MAX " + " ".join([f"{dominio:g}"] * 3)]
    fmt = f"%.{CASAS}f %.{CASAS}f %.{CASAS}f"
    for plano in grade:
        for linha in plano:
            for v in linha:
                linhas.append(fmt % v)
    return ("\n".join(linhas) + "\n").encode("ascii")


def ler_cube(dados):
    """Leitor estrito: um LUT_3D_SIZE, domínio 0..1 (ou 0..1,1), exatamente N³ linhas finitas."""
    return ler_cube_dominio(dados)[0]


def ler_cube_dominio(dados):
    """Como `ler_cube`, devolvendo (grade, dominio)."""
    dominio = DOMINIO_PADRAO
    try:
        texto = dados.decode("ascii") if isinstance(dados, bytes) else dados
    except UnicodeDecodeError:
        raise LutInvalida("CUBE deve ser ASCII") from None
    n = None
    valores = []
    for i, bruta in enumerate(texto.splitlines(), 1):
        linha = bruta.strip()
        if not linha or linha.startswith("#"):
            continue
        chave = linha.split()[0]
        if chave == "TITLE":
            continue
        if chave == "LUT_3D_SIZE":
            if n is not None or valores:
                raise LutInvalida(f"linha {i}: LUT_3D_SIZE repetido ou depois dos dados")
            n = int(linha.split()[1])
            if not 2 <= n <= 256:
                raise LutInvalida(f"linha {i}: tamanho {n} inválido")
            continue
        if chave in ("DOMAIN_MIN", "DOMAIN_MAX"):
            try:
                lidos = [float(x) for x in linha.split()[1:]]
            except ValueError:
                raise LutInvalida(f"linha {i}: domínio inválido") from None
            if chave == "DOMAIN_MIN":
                if lidos != [0.0] * 3:
                    raise LutInvalida(f"linha {i}: DOMAIN_MIN diferente de 0 não suportado")
            elif len(lidos) != 3 or len(set(lidos)) != 1 or lidos[0] not in DOMINIOS:
                raise LutInvalida(f"linha {i}: DOMAIN_MAX deve ser {' ou '.join(f'{d:g}' for d in DOMINIOS)} nos três canais")
            else:
                dominio = lidos[0]
            continue
        if chave in ("LUT_1D_SIZE", "LUT_3D_INPUT_RANGE", "LUT_1D_INPUT_RANGE"):
            raise LutInvalida(f"linha {i}: {chave} não suportado")
        partes = linha.split()
        if len(partes) != 3 or any("," in p for p in partes):
            raise LutInvalida(f"linha {i}: esperados três números com ponto decimal")
        try:
            v = tuple(float(p) for p in partes)
        except ValueError:
            raise LutInvalida(f"linha {i}: número inválido") from None
        if not all(isfinite(c) for c in v):
            raise LutInvalida(f"linha {i}: valor não finito")
        valores.append(v)
    if n is None:
        raise LutInvalida("LUT_3D_SIZE ausente")
    if len(valores) != n ** 3:
        raise LutInvalida(f"esperadas {n ** 3} linhas, encontradas {len(valores)}")
    it = iter(valores)
    return [[[next(it) for _ in range(n)] for _ in range(n)] for _ in range(n)], dominio


def interpolar(rgb, grade, modo="tetraedrica", dominio=DOMINIO_PADRAO):
    """Interpolação própria. Entradas fora de [0, dominio] são limitadas à borda da grade."""
    if modo not in INTERPOLACOES:
        raise LutInvalida(f"interpolação desconhecida {modo!r}")
    n = len(grade)
    pos = [min(1.0, max(0.0, c / dominio)) * (n - 1) for c in rgb]
    i0 = [min(int(p), n - 2) for p in pos]
    f = [p - i for p, i in zip(pos, i0)]
    r0, g0, b0 = i0

    def c(dr, dg, db):
        return grade[b0 + db][g0 + dg][r0 + dr]
    fr, fg, fb = f
    if modo == "trilinear":
        out = [0.0, 0.0, 0.0]
        for dr, wr in ((0, 1 - fr), (1, fr)):
            for dg, wg in ((0, 1 - fg), (1, fg)):
                for db, wb in ((0, 1 - fb), (1, fb)):
                    w = wr * wg * wb
                    v = c(dr, dg, db)
                    for k in range(3):
                        out[k] += w * v[k]
        return tuple(out)
    # Tetraédrica: mesma partição do cubo usada por FFmpeg lut3d e OCIO.
    c000, c111 = c(0, 0, 0), c(1, 1, 1)
    if fr > fg:
        if fg > fb:
            a, b_, w = c(1, 0, 0), c(1, 1, 0), (1 - fr, fr - fg, fg - fb, fb)
        elif fr > fb:
            a, b_, w = c(1, 0, 0), c(1, 0, 1), (1 - fr, fr - fb, fb - fg, fg)
        else:
            a, b_, w = c(0, 0, 1), c(1, 0, 1), (1 - fb, fb - fr, fr - fg, fg)
    else:
        if fb > fg:
            a, b_, w = c(0, 0, 1), c(0, 1, 1), (1 - fb, fb - fg, fg - fr, fr)
        elif fb > fr:
            a, b_, w = c(0, 1, 0), c(0, 1, 1), (1 - fg, fg - fb, fb - fr, fr)
        else:
            a, b_, w = c(0, 1, 0), c(1, 1, 0), (1 - fg, fg - fr, fr - fb, fb)
    return tuple(w[0] * c000[k] + w[1] * a[k] + w[2] * b_[k] + w[3] * c111[k] for k in range(3))


AMOSTRAS_FIDELIDADE = 4096


def fidelidade(receita, grade, politica="recortar", interpolacao="tetraedrica",
               entrada=E.TRABALHO_V1, saida=E.TRABALHO_V1, dominio=DOMINIO_PADRAO):
    """Quanto a LUT se afasta da fórmula que ela representa, entre os vértices da grade.

    Ideia do FilmCraft (lumetri_cube.rs): a LUT declara o que não carrega. Aqui todas as
    operações são por pixel, então o que fica de fora é o erro de interpolação e o recorte.
    Mede em AMOSTRAS_FIDELIDADE pontos fixos (semente 0) de [0, dominio]³ do sinal de entrada,
    contra a fórmula já recortada pela mesma política, para separar interpolação de recorte.
    """
    import random
    f = cadeia(receita, entrada, saida, suave=politica == "suave")
    rnd = random.Random(0)
    erros = []
    for _ in range(AMOSTRAS_FIDELIDADE):
        x = tuple(rnd.random() * dominio for _ in range(3))
        ref = tuple(min(dominio, max(0.0, c)) for c in f(x))
        v = interpolar(x, grade, interpolacao, dominio)
        erros.append(max(abs(a - b) for a, b in zip(v, ref)))
    erros.sort()
    return erros[int(0.99 * len(erros))], erros[-1]


def sha256(dados):
    return "sha256:" + hashlib.sha256(dados).hexdigest()


def _dominio(nome):
    return {"model": "rgb", **E.espaco(nome), "name": nome, "signal_range": "full"}


def exportar(receita, n=33, politica="recortar", interpolacao="tetraedrica",
             entrada=E.TRABALHO_V1, saida=E.TRABALHO_V1, superbrancos=False):
    """Gera (nome_cube, bytes_cube, manifesto_dict) para uma receita v1.

    `entrada` e `saida` são nomes de `espacos.ESPACOS`. O padrão (linear-bt709 nos dois)
    mantém os bytes da LUT de antes de P3. `superbrancos` estende o domínio a 0..1,1.
    """
    rec = R.validar(receita)
    if interpolacao not in INTERPOLACOES:
        raise LutInvalida(f"interpolação desconhecida {interpolacao!r}")
    for e in (entrada, saida):
        if not isinstance(e, str) or e not in E.ESPACOS:
            raise LutInvalida(f"espaço {e!r} desconhecido; use um de {', '.join(E.ESPACOS)}")
    dominio = DOMINIO_ESTENDIDO if superbrancos else DOMINIO_PADRAO
    grade, recortados = gerar_grade(rec, n, politica, entrada, saida, dominio)
    sufixo = "" if entrada == saida == E.TRABALHO_V1 else (
        f"-{entrada}" if entrada == saida else f"-{entrada}-para-{saida}")
    nome = f"{rec['id']}-r{rec['revision']}-{n}{sufixo}{'-sb' if superbrancos else ''}.cube"
    dados = serializar_cube(grade, f"{rec['id']} r{rec['revision']}", dominio)
    ops = [op["op"] for op in rec["operations"] if op["enabled"]]
    p99, maximo = fidelidade(rec, grade, politica, interpolacao, entrada, saida, dominio)
    fora = []
    if recortados:
        fora.append(f"{recortados} vértices com saída fora de [0, {dominio:g}] foram recortados")
    if politica == "suave":
        fora.append("compressão das altas luzes (ombro) aplicada na saída; não faz parte da receita")
    manifesto = {
        "schema": ESQUEMA_MANIFESTO,
        "generator": f"vangogh {__version__}",
        "recipe": {"id": rec["id"], "revision": rec["revision"], "hash": R.hash_receita(rec),
                   "schema": rec["schema"]},
        "domain": {"input": _dominio(entrada), "output": _dominio(saida),
                   "working": dict(rec["domain"]["input"]),
                   "numeric_range": [0.0, dominio],
                   "stage": ("espaço de trabalho linear, depois da conversão de entrada e antes da saída"
                             if entrada == saida == E.TRABALHO_V1 else
                             "sinal RGB codificado de faixa total; a LUT inclui as conversões de entrada e saída")},
        "transform": {"operations": ops, "intensity": rec["intensity"],
                      "interpolation": interpolacao, "out_of_domain": politica,
                      "clipped_grid_points": recortados,
                      "fidelity": {"samples": AMOSTRAS_FIDELIDADE, "seed": 0,
                                   "p99_abs": round(p99, 7), "max_abs": round(maximo, 7),
                                   "unit": ("luz linear do espaço de saída" if E.espaco(saida)["transfer"] == "linear"
                                            else "sinal de saída de 0 a 1; × 876 ≈ códigos de 10 bits de vídeo"),
                                   "reference": "fórmula da receita com o mesmo recorte"},
                      "not_carried": fora},
        "consumer_requirements": {
            "internal_format": "16 bits por canal ou ponto flutuante; 8 bits reduz níveis (docs/benchmarks/PRECISAO.md)",
            "chroma": "4:4:4 antes da LUT; 4:2:2 mistura cores vizinhas e erra até 0,66 (docs/benchmarks/LUT.md)",
            "mlt": "mlt_image_format=rgba64; o caminho padrão e o rgba falham (docs/benchmarks/LUT.md)",
            "range_conversion": "branco de vídeo deve chegar a 1,0; validar com a LUT inversora, não só com a identidade",
            "apply_once": True},
        **({"superwhites": {
            "domain_max": dominio,
            "note": ("CUBE com DOMAIN_MAX 1,1: códigos acima do branco legal (Y 236-255 em 8 bits, "
                     "941-1019 em 10 bits) entram na LUT em vez de serem cortados em 1"),
            "consumer": ("o consumidor precisa respeitar DOMAIN_MAX (FFmpeg lut3d e MLT avfilter respeitam); "
                         "para o Resolve use `vangogh editores`, que escreve LUT_3D_INPUT_RANGE")}}
           if superbrancos else {}),
        "artifact": {"file": nome, "format": "cube", "size": n, "order": "r-fastest",
                     "decimals": CASAS, "bytes": len(dados), "hash": sha256(dados)},
    }
    return nome, dados, manifesto


def serializar_manifesto(m):
    return json.dumps(m, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def cubo_do_manifesto(caminho_manifesto, manifesto):
    """Caminho do CUBE, sempre ao lado do manifesto.

    O nome vem de um JSON que pode ser de outra pessoa: caminho relativo ou de rede é recusado
    (no Windows, abrir \\\\servidor\\x já envia as credenciais do usuário ao servidor).
    """
    try:
        nome = manifesto["artifact"]["file"]
    except (KeyError, TypeError):
        nome = None
    if not isinstance(nome, str) or nome in ("", ".", "..") or re.search(r"[/\\:\x00]", nome):
        raise LutInvalida(f"o manifesto deve citar só o nome da LUT ao lado dele, não {nome!r}")
    return Path(caminho_manifesto).parent / nome


def validar_par(manifesto, dados_cube, receita=None):
    """Confere manifesto e LUT juntos. Devolve a grade. Levanta LutInvalida."""
    if not isinstance(manifesto, dict) or manifesto.get("schema") != ESQUEMA_MANIFESTO:
        raise LutInvalida("manifesto ausente ou de esquema desconhecido")
    art = manifesto["artifact"]
    if sha256(dados_cube) != art["hash"] or len(dados_cube) != art["bytes"]:
        raise LutInvalida("bytes da LUT não correspondem ao manifesto (arquivo trocado ou alterado)")
    grade, dominio = ler_cube_dominio(dados_cube)
    if len(grade) != art["size"] or art["order"] != "r-fastest":
        raise LutInvalida("tamanho ou ordem diferentes do manifesto")
    if dominio != manifesto["domain"].get("numeric_range", [0.0, 1.0])[1]:
        raise LutInvalida("domínio da LUT diferente do manifesto")
    if receita is not None and R.hash_receita(receita) != manifesto["recipe"]["hash"]:
        raise LutInvalida("a LUT foi gerada de outra receita ou revisão")
    return grade


def verificar_cadeia(manifestos):
    """Recusa a mesma receita incorporada mais de uma vez numa cadeia (ex.: clipe e master)."""
    vistos = {}
    for i, m in enumerate(manifestos):
        chave = m["recipe"]["hash"]
        if chave in vistos:
            raise LutInvalida(f"receita {m['recipe']['id']} aplicada duas vezes (posições {vistos[chave]} e {i})")
        vistos[chave] = i
    return True
