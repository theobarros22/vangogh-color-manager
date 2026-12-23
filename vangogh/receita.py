# SPDX-License-Identifier: Apache-2.0
"""Receita de cor v1: leitura estrita, forma canônica, hash e migração.

Especificação em docs/receita-v1.md. O módulo não depende de interface,
editores, FFmpeg ou MLT. A receita guarda operações globais ordenadas; o
vínculo com um item, o relatório de erro e o manifesto de LUT ficam fora dela.
"""
import hashlib
import json
import re
from functools import lru_cache
from math import isfinite

from . import __version__
from . import adaptacao as A
from . import curvas as C
from .motor import PESOS_BT709, balanco_branco, cdl, contraste, exposicao, misturar, rgb_finito, saturacao

ESQUEMA = "vangogh.recipe/1"
ESQUEMA_V2 = "vangogh.recipe/2"
ESQUEMA_V3 = "vangogh.recipe/3"
ESQUEMA_V4 = "vangogh.recipe/4"
ESQUEMA_V5 = "vangogh.recipe/5"
ESQUEMAS = (ESQUEMA, ESQUEMA_V2, ESQUEMA_V3, ESQUEMA_V4, ESQUEMA_V5)
ESQUEMA_PREVIEW = "vangogh.preview/0"
PREFIXO = "vangogh.recipe/"

# Único domínio aceito em v1. Faixa de vídeo e profundidade pertencem ao
# manifesto e ao adaptador, não à receita, que opera em ponto flutuante.
DOMINIO_V1 = {"model": "rgb", "primaries": "bt709", "white": "d65", "transfer": "linear"}

# Limites de parâmetros. O painel usa faixas menores; a receita aceita as
# maiores para não depender de uma interface específica.
OPERACOES = {
    "contrast": {"power": (1e-3, 4.0), "pivot": (1e-3, 1.0)},
    "exposure": {"ev": (-10.0, 10.0)},
    "saturation": {"amount": (0.0, 4.0)},
}
# v2 (F4): as operações da v1 mais balanço de branco e ASC CDL, todas em luz linear BT.709.
# Parâmetros vetoriais são listas [R, G, B].
OPERACOES_V2 = {
    **OPERACOES,
    "white_balance": {"gains": (0.25, 4.0)},
    "cdl": {"slope": (0.0, 8.0), "offset": (-1.0, 1.0), "power": (0.1, 4.0)},
}
# v3 (F4, segunda parte): v2 mais curvas por pontos no sinal BT.1886 (docs/receita-v3.md).
# Cada curva é uma lista [[x, y], ...] com x estritamente crescente: (faixa de x, faixa de y,
# mínimo de pontos, valor neutro de y ou None quando o neutro é a identidade y = x).
MAX_PONTOS = 16
CURVAS_TOM = {k: ((0.0, 1.0), (0.0, 1.1), 2, None) for k in ("master", "red", "green", "blue")}
CURVAS_MATIZ = {
    "hue_vs_hue": ((0.0, 0.999999), (-0.5, 0.5), 1, 0.0),
    "hue_vs_sat": ((0.0, 0.999999), (0.0, 4.0), 1, 1.0),
    "hue_vs_luma": ((0.0, 0.999999), (-0.5, 0.5), 1, 0.0),
    "luma_vs_sat": ((0.0, 1.0), (0.0, 4.0), 1, 1.0),
}
OPS_CURVAS = {"curves": CURVAS_TOM, "hue_curves": CURVAS_MATIZ}
OPERACOES_V3 = {**OPERACOES_V2, "curves": CURVAS_TOM, "hue_curves": CURVAS_MATIZ}
# v4 (F4, terceira parte): v3 mais secundárias com chave (docs/receita-v4.md). Uma operação
# `secondary` com 1 a 8 camadas, aplicadas em sequência; todos os campos são obrigatórios.
MAX_CAMADAS = 8
CAMPOS_CAMADA = {
    "hue": (0.0, 0.999999), "hue_width": (0.0, 1.0), "sat_min": (0.0, 1.0),
    "luma_min": (0.0, 1.0), "luma_max": (0.0, 1.0), "softness": (0.001, 0.5),
    "hue_shift": (-0.5, 0.5), "sat_gain": (0.0, 4.0), "luma_offset": (-0.5, 0.5),
    "gains": (0.25, 4.0),
}
OPERACOES_V4 = {**OPERACOES_V3, "secondary": {"layers": None}}
# v5 (F4, quarta parte): v4 mais adaptação cromática de Bradford (docs/receita-v5.md). O branco
# da cena em xy CIE 1931; a interface converte temperatura e tint nesse xy.
FAIXA_BRANCO = ((0.2, 0.6), (0.2, 0.5))
METODOS_ADAPTACAO = ("bradford",)
OPERACOES_V5 = {**OPERACOES_V4, "chromatic_adaptation": {"source_white": None, "method": None}}
OPS_VETORIAIS = {"white_balance", "cdl"}  # parâmetros dessas operações são [R, G, B]
NEUTROS = {"contrast": {"power": 1.0}, "exposure": {"ev": 0.0}, "saturation": {"amount": 1.0},
           "white_balance": {"gains": [1.0, 1.0, 1.0]},
           "cdl": {"slope": [1.0, 1.0, 1.0], "offset": [0.0, 0.0, 0.0], "power": [1.0, 1.0, 1.0]}}
CHAVES_RAIZ = {"schema", "id", "name", "revision", "domain", "operations", "intensity", "provenance"}
OBRIGATORIAS = {"schema", "id", "name", "revision", "domain", "operations"}
CHAVES_PROVENIENCIA = {"generator", "migrated_from"}
RE_GERADOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,79}$")
MIGRACOES = {"vangogh.preview/0", "vangogh.recipe/1", "vangogh.recipe/2", "vangogh.recipe/3",
             "vangogh.recipe/4"}
RE_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MAX_NOME = 120


class ReceitaInvalida(ValueError):
    """Agrupa todos os problemas encontrados, com o caminho de cada campo."""

    def __init__(self, erros):
        self.erros = list(erros)
        super().__init__("; ".join(self.erros))


def _numero(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _num_finito(valor, caminho, faixa, erros):
    if not _numero(valor):
        erros.append(f"{caminho}: esperado número")
        return None
    if not isfinite(valor):
        erros.append(f"{caminho}: valor não finito")
        return None
    lo, hi = faixa
    if not lo <= valor <= hi:
        erros.append(f"{caminho}: {valor!r} fora de [{lo}, {hi}]")
        return None
    v = float(valor)
    return 0.0 if v == 0 else v  # Normaliza -0.0.


def _dominio(d, caminho, erros):
    if not isinstance(d, dict):
        erros.append(f"{caminho}: esperado objeto")
        return
    extras = set(d) - set(DOMINIO_V1)
    faltam = set(DOMINIO_V1) - set(d)
    for k in sorted(extras):
        erros.append(f"{caminho}.{k}: campo desconhecido")
    for k in sorted(faltam):
        erros.append(f"{caminho}.{k}: campo obrigatório ausente")
    for k in sorted(set(DOMINIO_V1) & set(d)):
        if d[k] != DOMINIO_V1[k]:
            erros.append(f"{caminho}.{k}: {d[k]!r} não suportado em v1 (esperado {DOMINIO_V1[k]!r})")


def _operacao(op, caminho, erros, vistos, tabela=OPERACOES):
    if not isinstance(op, dict):
        erros.append(f"{caminho}: esperado objeto")
        return None
    tipo = op.get("op")
    if tipo not in tabela:
        extra = (" (só existe em vangogh.recipe/2 e posteriores)" if tipo in OPERACOES_V2 else
                 " (só existe em vangogh.recipe/3 e posteriores)" if tipo in OPERACOES_V3 else
                 " (só existe em vangogh.recipe/4 e posteriores)" if tipo in OPERACOES_V4 else
                 " (só existe em vangogh.recipe/5)" if tipo in OPERACOES_V5 else "")
        erros.append(f"{caminho}.op: operação desconhecida {tipo!r}{extra}")
        return None
    if tipo in vistos:
        erros.append(f"{caminho}.op: {tipo!r} repetida; cada operação aparece uma vez")
    vistos.add(tipo)
    params = tabela[tipo]
    saida = {"op": tipo}
    if tipo in OPS_CURVAS:
        return _operacao_curvas(op, caminho, erros, params, saida)
    if tipo == "secondary":
        return _operacao_secundaria(op, caminho, erros, saida)
    if tipo == "chromatic_adaptation":
        return _operacao_adaptacao(op, caminho, erros, saida)
    for k in sorted(set(op) - set(params) - {"op", "enabled"}):
        erros.append(f"{caminho}.{k}: parâmetro desconhecido para {tipo!r}")
    for k, faixa in params.items():
        if k not in op:
            erros.append(f"{caminho}.{k}: parâmetro obrigatório ausente")
            continue
        if tipo in OPS_VETORIAIS:
            v = op[k]
            if not (isinstance(v, list) and len(v) == 3):
                erros.append(f"{caminho}.{k}: esperada lista [R, G, B]")
                saida[k] = None
                continue
            saida[k] = [_num_finito(c, f"{caminho}.{k}[{i}]", faixa, erros) for i, c in enumerate(v)]
        else:
            saida[k] = _num_finito(op[k], f"{caminho}.{k}", faixa, erros)
    ativo = op.get("enabled", True)
    if not isinstance(ativo, bool):
        erros.append(f"{caminho}.enabled: esperado booleano")
    saida["enabled"] = ativo is not False
    return saida


def _pontos(v, caminho, fx, fy, minimo, erros):
    if not (isinstance(v, list) and minimo <= len(v) <= MAX_PONTOS):
        erros.append(f"{caminho}: esperada lista de {minimo} a {MAX_PONTOS} pontos [x, y]")
        return None
    pts = []
    for i, p in enumerate(v):
        if not (isinstance(p, list) and len(p) == 2):
            erros.append(f"{caminho}[{i}]: esperado ponto [x, y]")
            return None
        x = _num_finito(p[0], f"{caminho}[{i}][0]", fx, erros)
        y = _num_finito(p[1], f"{caminho}[{i}][1]", fy, erros)
        if x is None or y is None:
            return None
        if pts and x <= pts[-1][0]:
            erros.append(f"{caminho}[{i}][0]: x deve ser estritamente crescente")
            return None
        pts.append([x, y])
    return pts


def _operacao_curvas(op, caminho, erros, params, saida):
    for k in sorted(set(op) - set(params) - {"op", "enabled"}):
        erros.append(f"{caminho}.{k}: curva desconhecida para {op['op']!r}")
    presentes = [k for k in params if k in op]
    if not presentes:
        erros.append(f"{caminho}: informe ao menos uma curva ({', '.join(params)})")
    for k in presentes:
        fx, fy, minimo, _ = params[k]
        saida[k] = _pontos(op[k], f"{caminho}.{k}", fx, fy, minimo, erros)
    ativo = op.get("enabled", True)
    if not isinstance(ativo, bool):
        erros.append(f"{caminho}.enabled: esperado booleano")
    saida["enabled"] = ativo is not False
    return saida


def _operacao_secundaria(op, caminho, erros, saida):
    for k in sorted(set(op) - {"op", "enabled", "layers"}):
        erros.append(f"{caminho}.{k}: parâmetro desconhecido para 'secondary'")
    camadas = op.get("layers")
    lista = []
    if not (isinstance(camadas, list) and 1 <= len(camadas) <= MAX_CAMADAS):
        erros.append(f"{caminho}.layers: esperada lista de 1 a {MAX_CAMADAS} camadas")
    else:
        for i, cam in enumerate(camadas):
            p = f"{caminho}.layers[{i}]"
            if not isinstance(cam, dict):
                erros.append(f"{p}: esperado objeto")
                continue
            for k in sorted(set(cam) - set(CAMPOS_CAMADA)):
                erros.append(f"{p}.{k}: campo desconhecido")
            out = {}
            for k, faixa in CAMPOS_CAMADA.items():
                if k not in cam:
                    erros.append(f"{p}.{k}: campo obrigatório ausente")
                elif k == "gains":
                    v = cam[k]
                    if not (isinstance(v, list) and len(v) == 3):
                        erros.append(f"{p}.gains: esperada lista [R, G, B]")
                    else:
                        out[k] = [_num_finito(c, f"{p}.gains[{j}]", faixa, erros) for j, c in enumerate(v)]
                else:
                    out[k] = _num_finito(cam[k], f"{p}.{k}", faixa, erros)
            if isinstance(out.get("luma_min"), float) and isinstance(out.get("luma_max"), float) \
                    and out["luma_min"] > out["luma_max"]:
                erros.append(f"{p}.luma_min: maior que luma_max")
            lista.append(out)
    saida["layers"] = lista
    ativo = op.get("enabled", True)
    if not isinstance(ativo, bool):
        erros.append(f"{caminho}.enabled: esperado booleano")
    saida["enabled"] = ativo is not False
    return saida


def _operacao_adaptacao(op, caminho, erros, saida):
    for k in sorted(set(op) - {"op", "enabled", "source_white", "method"}):
        erros.append(f"{caminho}.{k}: parâmetro desconhecido para 'chromatic_adaptation'")
    metodo = op.get("method")
    if "method" not in op:
        erros.append(f"{caminho}.method: parâmetro obrigatório ausente")
    elif metodo not in METODOS_ADAPTACAO:
        erros.append(f"{caminho}.method: {metodo!r} não suportado (use {', '.join(METODOS_ADAPTACAO)})")
    saida["method"] = metodo
    v = op.get("source_white")
    if "source_white" not in op:
        erros.append(f"{caminho}.source_white: parâmetro obrigatório ausente")
        saida["source_white"] = None
    elif not (isinstance(v, list) and len(v) == 2):
        erros.append(f"{caminho}.source_white: esperada lista [x, y]")
        saida["source_white"] = None
    else:
        saida["source_white"] = [_num_finito(c, f"{caminho}.source_white[{i}]", FAIXA_BRANCO[i], erros)
                                 for i, c in enumerate(v)]
    ativo = op.get("enabled", True)
    if not isinstance(ativo, bool):
        erros.append(f"{caminho}.enabled: esperado booleano")
    saida["enabled"] = ativo is not False
    return saida


def validar(doc):
    """Recebe um objeto já decodificado e devolve a forma canônica (dict novo).

    Levanta ReceitaInvalida com todos os erros encontrados.
    """
    if not isinstance(doc, dict):
        raise ReceitaInvalida(["$: esperado objeto JSON"])
    esquema = doc.get("schema")
    if esquema == ESQUEMA_PREVIEW:
        raise ReceitaInvalida([f"$.schema: {ESQUEMA_PREVIEW} exige migração explícita (migrar_preview0)"])
    if not isinstance(esquema, str) or not esquema.startswith(PREFIXO):
        raise ReceitaInvalida([f"$.schema: esquema desconhecido {esquema!r}"])
    if esquema not in ESQUEMAS:
        raise ReceitaInvalida([f"$.schema: versão não suportada {esquema!r}; este leitor aceita "
                               f"{' e '.join(ESQUEMAS)}"])
    tabela = {ESQUEMA: OPERACOES, ESQUEMA_V2: OPERACOES_V2, ESQUEMA_V3: OPERACOES_V3,
              ESQUEMA_V4: OPERACOES_V4, ESQUEMA_V5: OPERACOES_V5}[esquema]

    erros = []
    for k in sorted(set(doc) - CHAVES_RAIZ):
        erros.append(f"$.{k}: campo desconhecido")
    for k in sorted(OBRIGATORIAS - set(doc)):
        erros.append(f"$.{k}: campo obrigatório ausente")
    saida = {"schema": esquema}

    ident = doc.get("id")
    if "id" in doc and not (isinstance(ident, str) and RE_ID.fullmatch(ident)):
        erros.append("$.id: use 1 a 64 caracteres a-z, 0-9 e hífen, iniciando por letra ou dígito")
    saida["id"] = ident

    nome = doc.get("name")
    if "name" in doc and not (isinstance(nome, str) and nome.strip() and len(nome) <= MAX_NOME
                              and nome == nome.strip()):
        erros.append(f"$.name: texto de 1 a {MAX_NOME} caracteres, sem espaços nas pontas")
    saida["name"] = nome

    rev = doc.get("revision")
    if isinstance(rev, float) and isfinite(rev) and rev.is_integer():
        rev = int(rev)  # JSON não distingue 1 de 1.0 em todos os leitores.
    if "revision" in doc and not (isinstance(rev, int) and not isinstance(rev, bool) and 1 <= rev <= 2**53):
        erros.append("$.revision: inteiro positivo")
    saida["revision"] = rev

    if "domain" in doc:
        d = doc["domain"]
        if not isinstance(d, dict) or set(d) != {"input", "output"}:
            erros.append("$.domain: esperado objeto com exatamente input e output")
        else:
            _dominio(d["input"], "$.domain.input", erros)
            _dominio(d["output"], "$.domain.output", erros)
    saida["domain"] = {"input": dict(DOMINIO_V1), "output": dict(DOMINIO_V1)}

    ops = doc.get("operations")
    lista = []
    if "operations" in doc:
        if not isinstance(ops, list):
            erros.append("$.operations: esperado lista ordenada")
        else:
            vistos = set()
            for i, op in enumerate(ops):
                lista.append(_operacao(op, f"$.operations[{i}]", erros, vistos, tabela))
    saida["operations"] = lista

    saida["intensity"] = _num_finito(doc.get("intensity", 1.0), "$.intensity", (0.0, 1.0), erros)

    if "provenance" in doc:
        p = doc["provenance"]
        if not isinstance(p, dict):
            erros.append("$.provenance: esperado objeto")
        else:
            for k in sorted(set(p) - CHAVES_PROVENIENCIA):
                erros.append(f"$.provenance.{k}: campo desconhecido")
            g = p.get("generator")
            if g is not None and not (isinstance(g, str) and RE_GERADOR.match(g)):
                erros.append("$.provenance.generator: 1 a 80 caracteres A-Z, a-z, 0-9, espaço, ponto, + ou -; sem caminhos")
            m = p.get("migrated_from")
            if m is not None and m not in MIGRACOES:
                erros.append(f"$.provenance.migrated_from: valor não reconhecido {m!r}")
            saida["provenance"] = {k: p[k] for k in sorted(p)}

    if erros:
        raise ReceitaInvalida(erros)
    return saida


def _sem_duplicatas(pares):
    obj = {}
    for k, v in pares:
        if k in obj:
            raise ReceitaInvalida([f"chave duplicada {k!r}"])
        obj[k] = v
    return obj


def _rejeitar_constante(nome):
    raise ReceitaInvalida([f"valor não finito {nome} no JSON"])


def decodificar(texto):
    """JSON estrito: sem NaN/Infinity e sem chaves duplicadas."""
    if isinstance(texto, bytes):
        try:
            texto = texto.decode("utf-8")
        except UnicodeDecodeError as e:
            raise ReceitaInvalida([f"arquivo não está em UTF-8: {e}"]) from None
    try:
        return json.loads(texto, object_pairs_hook=_sem_duplicatas, parse_constant=_rejeitar_constante)
    except json.JSONDecodeError as e:
        raise ReceitaInvalida([f"JSON inválido: {e}"]) from None
    except RecursionError:
        raise ReceitaInvalida(["JSON inválido: aninhamento profundo demais"]) from None


def ler(texto):
    return validar(decodificar(texto))


def canonico(receita):
    """Bytes canônicos: chaves ordenadas, sem espaços, UTF-8, floats em repr curto."""
    r = validar(receita)
    return json.dumps(r, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      allow_nan=False).encode("utf-8")


def hash_receita(receita):
    return "sha256:" + hashlib.sha256(canonico(receita)).hexdigest()


def serializar(receita):
    """Texto legível para arquivo. Mesmo conteúdo que a forma canônica."""
    r = validar(receita)
    return json.dumps(r, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def identidade(id_="identidade", nome="Identidade"):
    return validar({"schema": ESQUEMA, "id": id_, "name": nome, "revision": 1,
                    "domain": {"input": dict(DOMINIO_V1), "output": dict(DOMINIO_V1)},
                    "operations": []})


def migrar_preview0(doc, id_="preview", nome="Receita do painel", gerador=None):
    """Converte vangogh.preview/0 em v1, preservando a ordem do painel.

    O painel calcula pivo * 2^ev * (c / pivo)^contraste e depois a saturação.
    Isso equivale a contraste -> exposição -> saturação.
    """
    if isinstance(doc, (str, bytes)):
        doc = decodificar(doc)
    erros = []
    esperadas = {"schema", "domain", "pivot", "ev", "contrast", "saturation"}
    if not isinstance(doc, dict):
        raise ReceitaInvalida(["$: esperado objeto JSON"])
    if doc.get("schema") != ESQUEMA_PREVIEW:
        raise ReceitaInvalida([f"$.schema: esperado {ESQUEMA_PREVIEW}"])
    for k in sorted(set(doc) - esperadas):
        erros.append(f"$.{k}: campo desconhecido em {ESQUEMA_PREVIEW}")
    for k in sorted(esperadas - set(doc)):
        erros.append(f"$.{k}: campo obrigatório ausente")
    if doc.get("domain", "linear-srgb") != "linear-srgb":
        erros.append(f"$.domain: {doc.get('domain')!r} não tem migração definida")
    if erros:
        raise ReceitaInvalida(erros)
    return validar({
        "schema": ESQUEMA, "id": id_, "name": nome, "revision": 1,
        "domain": {"input": dict(DOMINIO_V1), "output": dict(DOMINIO_V1)},
        "operations": [
            {"op": "contrast", "power": doc["contrast"], "pivot": doc["pivot"]},
            {"op": "exposure", "ev": doc["ev"]},
            {"op": "saturation", "amount": doc["saturation"]},
        ],
        "provenance": {"generator": gerador or f"vangogh {__version__}", "migrated_from": ESQUEMA_PREVIEW},
    })


def _congelar(pts):
    return tuple(tuple(p) for p in pts)


@lru_cache(maxsize=256)
def _curva(pts, periodica):
    return C.CurvaPeriodica(pts) if periodica else C.Curva(pts)


def _curvas_op(op, tabela):
    """Objetos de curva de uma operação validada (em cache: a LUT chama milhares de vezes)."""
    return {k: _curva(_congelar(op[k]), k.startswith("hue_")) for k in tabela if k in op}


def _curva_neutra(op, k, tabela):
    neutro = tabela[k][3]
    if neutro is None:
        return all(x == y for x, y in op[k])
    return all(y == neutro for _, y in op[k])


def aplicar(rgb, receita):
    """Aplica uma receita validada a uma cor RGB linear. Sempre parte da origem."""
    if not rgb_finito(rgb):
        raise ValueError("Esperada cor RGB com três valores finitos")
    origem = tuple(float(c) for c in rgb)
    x = origem
    for op in receita["operations"]:
        if not op["enabled"]:
            continue
        if op["op"] == "contrast":
            x = contraste(x, op["power"], op["pivot"])
        elif op["op"] == "exposure":
            x = exposicao(x, op["ev"])
        elif op["op"] == "saturation":
            x = saturacao(x, op["amount"], PESOS_BT709)
        elif op["op"] == "white_balance":
            x = balanco_branco(x, op["gains"])
        elif op["op"] == "cdl":
            x = cdl(x, op["slope"], op["offset"], op["power"])
        elif op["op"] == "curves":
            x = C.aplicar_tom(x, _curvas_op(op, CURVAS_TOM))
        elif op["op"] == "hue_curves":
            x = C.aplicar_matiz(x, _curvas_op(op, CURVAS_MATIZ))
        elif op["op"] == "secondary":
            x = C.aplicar_secundaria(x, op["layers"])
        elif op["op"] == "chromatic_adaptation":
            if tuple(op["source_white"]) != A.D65:
                x = A.aplicar(x, _matriz_adaptacao(tuple(op["source_white"])))
        else:  # validar() impede este caso.
            raise AssertionError(op["op"])
    return misturar(origem, x, receita["intensity"])


@lru_cache(maxsize=64)
def _matriz_adaptacao(branco):
    return A.matriz(branco)


def neutra(receita):
    """Verdadeiro se nenhuma operação ativa altera a cor."""
    if receita["intensity"] == 0:
        return True
    def op_neutra(op):
        if not op["enabled"]:
            return True
        if op["op"] in OPS_CURVAS:
            t = OPS_CURVAS[op["op"]]
            return all(_curva_neutra(op, k, t) for k in t if k in op)
        if op["op"] == "chromatic_adaptation":
            return tuple(op["source_white"]) == A.D65
        if op["op"] == "secondary":
            return all(c["hue_shift"] == 0 and c["sat_gain"] == 1 and c["luma_offset"] == 0
                       and c["gains"] == [1.0, 1.0, 1.0] for c in op["layers"])
        return all(op[k] == v for k, v in NEUTROS[op["op"]].items())
    return all(op_neutra(op) for op in receita["operations"])


def migrar_v1(doc, gerador=None, alvo=ESQUEMA_V2):
    """v1 (ou v2) -> esquema `alvo` sem perda: as operações existem no alvo com o mesmo efeito,
    bit a bit. Uma receita já no alvo volta como está; não há rebaixamento."""
    r = validar(doc)
    if alvo not in (ESQUEMA_V2, ESQUEMA_V3, ESQUEMA_V4, ESQUEMA_V5):
        raise ValueError(f"alvo de migração não suportado {alvo!r}")
    if ESQUEMAS.index(r["schema"]) >= ESQUEMAS.index(alvo):
        if r["schema"] != alvo:
            raise ReceitaInvalida([f"$.schema: {r['schema']} não pode ser rebaixada para {alvo}"])
        return r
    novo = {k: v for k, v in r.items() if k != "provenance"}
    novo["schema"] = alvo
    novo["provenance"] = {"generator": gerador or f"vangogh {__version__}", "migrated_from": r["schema"]}
    return validar(novo)
