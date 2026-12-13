# SPDX-License-Identifier: Apache-2.0
"""Receita de cor v1: leitura estrita, forma canônica, hash e migração.

Especificação em docs/receita-v1.md. O módulo não depende de interface,
editores, FFmpeg ou MLT. A receita guarda operações globais ordenadas; o
vínculo com um item, o relatório de erro e o manifesto de LUT ficam fora dela.
"""
import hashlib
import json
import re
from math import isfinite

from . import __version__
from .motor import PESOS_BT709, balanco_branco, cdl, contraste, exposicao, misturar, rgb_finito, saturacao

ESQUEMA = "vangogh.recipe/1"
ESQUEMA_V2 = "vangogh.recipe/2"
ESQUEMAS = (ESQUEMA, ESQUEMA_V2)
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
OPS_VETORIAIS = {"white_balance", "cdl"}  # parâmetros dessas operações são [R, G, B]
NEUTROS = {"contrast": {"power": 1.0}, "exposure": {"ev": 0.0}, "saturation": {"amount": 1.0},
           "white_balance": {"gains": [1.0, 1.0, 1.0]},
           "cdl": {"slope": [1.0, 1.0, 1.0], "offset": [0.0, 0.0, 0.0], "power": [1.0, 1.0, 1.0]}}
CHAVES_RAIZ = {"schema", "id", "name", "revision", "domain", "operations", "intensity", "provenance"}
OBRIGATORIAS = {"schema", "id", "name", "revision", "domain", "operations"}
CHAVES_PROVENIENCIA = {"generator", "migrated_from"}
RE_GERADOR = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ._+-]{0,79}$")
MIGRACOES = {"vangogh.preview/0", "vangogh.recipe/1"}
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
        extra = " (só existe em vangogh.recipe/2)" if tipo in OPERACOES_V2 else ""
        erros.append(f"{caminho}.op: operação desconhecida {tipo!r}{extra}")
        return None
    if tipo in vistos:
        erros.append(f"{caminho}.op: {tipo!r} repetida; cada operação aparece uma vez")
    vistos.add(tipo)
    params = tabela[tipo]
    saida = {"op": tipo}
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
    tabela = OPERACOES_V2 if esquema == ESQUEMA_V2 else OPERACOES

    erros = []
    for k in sorted(set(doc) - CHAVES_RAIZ):
        erros.append(f"$.{k}: campo desconhecido")
    for k in sorted(OBRIGATORIAS - set(doc)):
        erros.append(f"$.{k}: campo obrigatório ausente")
    saida = {"schema": esquema}

    ident = doc.get("id")
    if "id" in doc and not (isinstance(ident, str) and RE_ID.match(ident)):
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
        else:  # validar() impede este caso.
            raise AssertionError(op["op"])
    return misturar(origem, x, receita["intensity"])


def neutra(receita):
    """Verdadeiro se nenhuma operação ativa altera a cor."""
    if receita["intensity"] == 0:
        return True
    return all(not op["enabled"] or all(op[k] == v for k, v in NEUTROS[op["op"]].items())
               for op in receita["operations"])


def migrar_v1(doc, gerador=None):
    """v1 -> v2 sem perda: as operações da v1 existem na v2 com o mesmo efeito, bit a bit."""
    r = validar(doc)
    if r["schema"] == ESQUEMA_V2:
        return r
    novo = {k: v for k, v in r.items() if k != "provenance"}
    novo["schema"] = ESQUEMA_V2
    novo["provenance"] = {"generator": gerador or f"vangogh {__version__}", "migrated_from": ESQUEMA}
    return validar(novo)
