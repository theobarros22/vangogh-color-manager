# SPDX-License-Identifier: Apache-2.0
"""Aplicação de uma receita a uma pasta de imagens (P5), em duas etapas.

1. `planejar`: lista os PNG da origem, recusa com motivo o que não pode tratar, calcula
   o hash de cada original e prevê as diferenças (quanto muda, quanto recorta) sem gravar.
2. `aplicar`: só com o plano. Confere de novo o hash de cada original; se mudou, o item
   é interrompido como conflito. Grava cada saída num arquivo temporário na pasta de
   destino e renomeia ao terminar (os.replace), então um cancelamento nunca deixa
   arquivo pela metade. Nunca sobrescreve: destino existente é conflito. O manifesto do
   lote registra cada item gravado e permite `reverter`, que apaga só as saídas cujo
   hash ainda confere.

Sinal: PNG tratado como sRGB (ver png.motivo_de_cor); a receita v1 opera em RGB linear
BT.709 (espacos.py). Saída na mesma profundidade, arredondamento floor(máx·v + 0,5),
alfa preservado.
"""
import hashlib
import json
import os
import time
from pathlib import Path

from . import __version__
from . import espacos as E
from . import png as P
from . import receita as R

ESQUEMA_PLANO = "vangogh.batch-plan/1"
ESQUEMA_MANIFESTO = "vangogh.batch-manifest/1"
AMOSTRA_PREVISAO = 20000  # pixels por imagem na previsão


class LoteInvalido(ValueError):
    pass


def _sha(dados):
    return "sha256:" + hashlib.sha256(dados).hexdigest()


POR_CANAL = ("contrast", "exposure", "white_balance", "cdl", "curves")  # = PER_CHANNEL do painel


class Processador:
    """Cadeia sRGB -> receita -> sRGB com tabela por canal quando a ordem permite.

    Mesma ideia e mesmos resultados do painel (dashboard/cor.js, D19): a parte por canal
    é calculada uma vez por código de entrada; a saturação, se for a última, por pixel.
    """

    def __init__(self, receita, bits):
        self.rec = R.validar(receita)
        self.max = (1 << bits) - 1
        self.ida = E.Conversor("srgb", E.TRABALHO_V1)
        self.volta = E.Conversor(E.TRABALHO_V1, "srgb")
        dec = lambda c: self.ida((c / self.max,) * 3)[0]  # noqa: E731
        self.lin = [dec(c) for c in range(self.max + 1)]
        ops = [o for o in self.rec["operations"] if o["enabled"]]
        sat = [i for i, o in enumerate(ops) if o["op"] == "saturation"]
        cabeca = ops[:-1] if sat else ops
        # Tabela só para operações que agem em cada canal sem olhar os outros. Uma tabela por
        # canal: balanço de branco, CDL e curvas por canal diferem entre R, G e B.
        self.rapido = (not sat or sat == [len(ops) - 1]) and all(o["op"] in POR_CANAL for o in cabeca)
        if self.rapido:
            parcial = dict(self.rec, intensity=1.0, operations=cabeca)
            trios = [R.aplicar((a, a, a), parcial) for a in self.lin]
            self.tab = [[t[k] for t in trios] for k in range(3)]
            self.sat = ops[-1]["amount"] if sat else None
        self.k = self.rec["intensity"]

    def linear(self, c3):
        a = (self.lin[c3[0]], self.lin[c3[1]], self.lin[c3[2]])
        if not self.rapido:
            return R.aplicar(a, self.rec)
        x0, x1, x2 = self.tab[0][c3[0]], self.tab[1][c3[1]], self.tab[2][c3[2]]
        if self.sat is not None:
            y = 0.2126 * x0 + 0.7152 * x1 + 0.0722 * x2
            s = self.sat
            x0, x1, x2 = y + s * (x0 - y), y + s * (x1 - y), y + s * (x2 - y)
        k = self.k
        if k == 0:
            return a
        if k != 1:
            return (a[0] + k * (x0 - a[0]), a[1] + k * (x1 - a[1]), a[2] + k * (x2 - a[2]))
        return (x0, x1, x2)

    def codigo(self, v):
        v = 0.0 if v < 0 else 1.0 if v > 1 else v
        return int(self.max * self.volta((v, v, v))[0] + 0.5)

    def pixel(self, c3):
        """Devolve (códigos de saída, fora_da_faixa)."""
        x = self.linear(c3)
        fora = any(v < -1e-10 or v > 1 + 1e-10 for v in x)
        return tuple(self.codigo(v) for v in x), fora


def _listar(origem):
    return sorted(p for p in Path(origem).rglob("*") if p.is_file() and p.suffix.lower() == ".png")


def _dentro(a, b):
    a, b = Path(a).resolve(), Path(b).resolve()
    return a == b or b in a.parents


def _caminho_item(base, relativo, seguir_links):
    """Item de um plano ou manifesto -> caminho dentro de `base`. O JSON pode ter vindo de outra pessoa."""
    rel = Path(relativo) if isinstance(relativo, str) else None
    if rel is None or not rel.parts or rel.anchor or ".." in rel.parts or "\x00" in relativo:
        raise LoteInvalido(f"caminho inválido no lote: {relativo!r}")
    alvo = Path(base) / rel
    if seguir_links and Path(base).resolve() not in alvo.resolve().parents:
        raise LoteInvalido(f"{relativo!r} sai da pasta do lote por um link")
    return alvo


def planejar(receita, origem, destino):
    rec = R.validar(receita)
    origem, destino = Path(origem), Path(destino)
    if not origem.is_dir():
        raise LoteInvalido(f"origem {origem} não é pasta")
    if _dentro(destino, origem) or _dentro(origem, destino):
        raise LoteInvalido("destino e origem não podem ser a mesma pasta nem uma dentro da outra")
    itens, proc = [], {}
    for arq in _listar(origem):
        rel = arq.relative_to(origem).as_posix()
        dados = arq.read_bytes()
        item = {"arquivo": rel, "hash_origem": _sha(dados), "bytes": len(dados)}
        try:
            img = P.ler(dados)
            motivo = P.motivo_de_cor(img)
        except P.PngInvalido as e:
            img, motivo = None, str(e)
        if (destino / rel).exists():
            motivo = "destino já existe; o lote nunca sobrescreve"
        if motivo:
            item.update(estado="recusado", motivo=motivo)
            itens.append(item)
            continue
        b = img["bits"]
        pr = proc.setdefault(b, Processador(rec, b))
        item.update(estado="pronto", largura=img["largura"], altura=img["altura"], bits=b, canais=img["canais"],
                    previsao=_prever(img, pr))
        itens.append(item)
    plano = {"schema": ESQUEMA_PLANO, "generator": f"vangogh {__version__}", "criado": _agora(),
             "origem": str(origem.resolve()), "destino": str(destino.resolve()),
             "receita": rec, "hash_receita": R.hash_receita(rec), "espaco": "srgb",
             "resumo": {"prontos": sum(i["estado"] == "pronto" for i in itens),
                        "recusados": sum(i["estado"] == "recusado" for i in itens)},
             "itens": itens}
    plano["hash_plano"] = _sha(json.dumps({k: v for k, v in plano.items() if k != "criado"},
                                          sort_keys=True, ensure_ascii=False).encode())
    return plano


def _prever(img, pr):
    vals = P.valores(img)
    c, n = img["canais"], img["largura"] * img["altura"]
    passo = max(1, n // AMOSTRA_PREVISAO)
    dif_max = dif_soma = fora = cont = 0
    for i in range(0, n, passo):
        px = tuple(vals[i * c:i * c + 3])
        out, f = pr.pixel(px)
        d = max(abs(a - b) for a, b in zip(out, px))
        dif_max, dif_soma, fora, cont = max(dif_max, d), dif_soma + d, fora + f, cont + 1
    return {"pixels_amostrados": cont, "mudanca_max_codigos": dif_max,
            "mudanca_media_codigos": round(dif_soma / cont, 3), "fora_da_faixa_pct": round(100 * fora / cont, 2)}


def _agora():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _gravar_atomico(caminho, dados):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_name(f".{caminho.name}.parcial-{os.getpid()}")
    try:
        with open(tmp, "xb") as f:
            f.write(dados)
            f.flush()
            os.fsync(f.fileno())
        if caminho.exists():
            raise LoteInvalido(f"{caminho} apareceu durante o lote; não sobrescrevo")
        os.replace(tmp, caminho)
    finally:
        if tmp.exists():
            tmp.unlink()


try:  # Aceleração opcional (D20). O núcleo não depende de NumPy; os resultados são os mesmos bytes.
    import numpy as _np
except ImportError:  # pragma: no cover - depende do ambiente
    _np = None


def _processar_numpy(img, pr):
    np = _np
    tipo = ">u2" if img["bits"] == 16 else "u1"
    c = img["canais"]
    a = np.frombuffer(img["amostras"], dtype=tipo).astype(np.int64).reshape(-1, c)
    tab = np.asarray(pr.tab, dtype=np.float64)
    x = np.stack([tab[k][a[:, k]] for k in range(3)], axis=1)
    if pr.sat is not None:
        y = 0.2126 * x[:, 0] + 0.7152 * x[:, 1] + 0.0722 * x[:, 2]
        x = y[:, None] + pr.sat * (x - y[:, None])
    if pr.k != 1:
        o = np.asarray(pr.lin, dtype=np.float64)[a[:, :3]]
        x = o if pr.k == 0 else o + pr.k * (x - o)
    v = np.clip(x, 0.0, 1.0)
    enc = np.where(v <= 0.0031308, 12.92 * v, 1.055 * np.power(v, 1 / 2.4) - 0.055)
    out = a.copy()
    out[:, :3] = np.floor(pr.max * enc + 0.5).astype(np.int64)
    return P.gravar(img["largura"], img["altura"], img["bits"], c, out.reshape(-1).tolist())


def processar(img, pr, numpy=None):
    """Grava a imagem processada. `numpy=None` usa NumPy se instalado e a receita permitir a tabela."""
    if numpy is None:
        numpy = _np is not None
    if numpy and pr.rapido:
        if _np is None:
            raise LoteInvalido("NumPy não instalado")
        return _processar_numpy(img, pr)
    vals = P.valores(img)
    c, n = img["canais"], img["largura"] * img["altura"]
    out = list(vals)
    cache = {}
    for i in range(n):
        px = tuple(vals[i * c:i * c + 3])
        r = cache.get(px)
        if r is None:
            r = cache[px] = pr.pixel(px)[0]
        out[i * c:i * c + 3] = r
    return P.gravar(img["largura"], img["altura"], img["bits"], c, out)


def aplicar(plano, ao_item=None):
    """Executa um plano. `ao_item(indice, item)` é chamado antes de cada item (progresso/cancelamento).

    KeyboardInterrupt (ou exceção de `ao_item`) encerra o lote como cancelado: itens já
    gravados ficam completos e registrados; o item em curso não deixa arquivo.
    """
    if plano.get("schema") != ESQUEMA_PLANO:
        raise LoteInvalido("plano de esquema desconhecido")
    rec = R.validar(plano["receita"])
    if R.hash_receita(rec) != plano["hash_receita"]:
        raise LoteInvalido("receita do plano não confere com o hash")
    origem, destino = Path(plano["origem"]), Path(plano["destino"])
    # Confere todos os caminhos antes de gravar o primeiro arquivo.
    for item in plano["itens"]:
        _caminho_item(origem, item["arquivo"], seguir_links=False)
        _caminho_item(destino, item["arquivo"], seguir_links=True)
    man = {"schema": ESQUEMA_MANIFESTO, "generator": f"vangogh {__version__}", "inicio": _agora(),
           "hash_plano": plano["hash_plano"], "hash_receita": plano["hash_receita"],
           "receita": {"id": rec["id"], "revision": rec["revision"]}, "espaco": plano["espaco"],
           "origem": plano["origem"], "destino": plano["destino"], "estado": "em andamento", "itens": []}
    proc = {}
    try:
        for i, item in enumerate(plano["itens"]):
            if ao_item:
                ao_item(i, item)
            reg = {"arquivo": item["arquivo"], "hash_origem": item["hash_origem"]}
            if item["estado"] != "pronto":
                man["itens"].append(dict(reg, estado="recusado", motivo=item["motivo"]))
                continue
            dados = (origem / item["arquivo"]).read_bytes() if (origem / item["arquivo"]).exists() else None
            if dados is None or _sha(dados) != item["hash_origem"]:
                man["itens"].append(dict(reg, estado="conflito", motivo="original mudou ou sumiu depois do plano"))
                continue
            alvo = destino / item["arquivo"]
            if alvo.exists():
                man["itens"].append(dict(reg, estado="conflito", motivo="destino já existe"))
                continue
            img = P.ler(dados)
            pr = proc.setdefault(img["bits"], Processador(rec, img["bits"]))
            saida = processar(img, pr)
            _gravar_atomico(alvo, saida)
            man["itens"].append(dict(reg, estado="gravado", hash_saida=_sha(saida), bits=img["bits"]))
        man["estado"] = "concluído"
    except (KeyboardInterrupt, Exception) as e:
        man["estado"] = "cancelado" if isinstance(e, KeyboardInterrupt) else "falhou"
        man["erro"] = f"{type(e).__name__}: {e}"
        raise
    finally:
        man["fim"] = _agora()
        _gravar_manifesto(destino, man)  # também no cancelamento: registra o que ficou completo
    return man


def _gravar_manifesto(destino, man):
    destino.mkdir(parents=True, exist_ok=True)
    caminho = destino / "vangogh-lote.json"
    tmp = destino / f".vangogh-lote.json.parcial-{os.getpid()}"
    tmp.write_text(json.dumps(man, indent=1, ensure_ascii=False) + "\n", "utf-8")
    os.replace(tmp, caminho)


def reverter(destino):
    """Apaga as saídas registradas no manifesto cujo hash ainda confere. Originais nunca são tocados."""
    destino = Path(destino)
    man = json.loads((destino / "vangogh-lote.json").read_text("utf-8"))
    if man.get("schema") != ESQUEMA_MANIFESTO:
        raise LoteInvalido("manifesto de lote desconhecido")
    for it in man["itens"]:  # antes de apagar o primeiro
        _caminho_item(destino, it["arquivo"], seguir_links=True)
    apagados, mantidos = [], []
    for it in man["itens"]:
        if it["estado"] != "gravado":
            continue
        alvo = destino / it["arquivo"]
        if alvo.exists() and _sha(alvo.read_bytes()) == it["hash_saida"]:
            alvo.unlink()
            apagados.append(it["arquivo"])
        else:
            mantidos.append(it["arquivo"])
    return {"apagados": apagados, "mantidos_por_alteracao_ou_ausencia": mantidos}
