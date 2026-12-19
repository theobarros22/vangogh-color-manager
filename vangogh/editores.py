# SPDX-License-Identifier: Apache-2.0
"""Fase D, parte 1: pacote de LUTs por plano para DaVinci Resolve e Premiere Pro.

`python -m vangogh editores --pasta L:\\filme --alvo resolve` lê o projeto do estúdio
(<pasta>/vangogh/projeto.json, receita por plano) e grava em
<pasta>/vangogh/editores/<alvo>/<marca>/ uma LUT por plano, no dialeto que o editor lê,
mais um índice (pacote.json). Para o Resolve vai junto aplicar_no_resolve.py, que roda no
console do Resolve e põe a LUT de cada plano no nó 1 de cada clipe da timeline atual, numa
versão local nova chamada "VanGogh" (a versão anterior do grade fica intacta).

Decisões (docs/EDITORES.md):
- D69. Os números da LUT são os mesmos da LUT do motor (mesmas linhas de dados, byte a
  byte); só o cabeçalho muda. Resolve: título em comentário, LUT_3D_SIZE e
  LUT_3D_INPUT_RANGE (formato documentado pela Blackmagic; o leitor resolve_cube do
  OpenColorIO recusa TITLE e DOMAIN_*). Premiere: TITLE e LUT_3D_SIZE, domínio 0..1.
- D70. Superbrancos: no Resolve, LUT de domínio 0..1,1 (o Resolve processa em ponto
  flutuante e não deveria cortar acima de 1,0 antes do nó; a medir). No Premiere o domínio é 0..1 até medirmos se o Lumetri
  respeita DOMAIN_MAX; superbrancos são cortados e o pacote diz isso.
- D71. O script do Resolve casa clipe e plano pelo caminho do arquivo (ou pelo nome, se
  único) e pelo trecho de origem; usa o plano com maior sobreposição e avisa quando o
  clipe cruza um corte. Recusa projeto com gerenciamento de cor (RCM/ACES), porque aí o
  nó não recebe o sinal da câmera que a LUT espera.
"""
import hashlib
import json
import os
import re
from fractions import Fraction
from pathlib import Path

from . import __version__
from . import espacos as E
from . import lut as L
from . import receita as R
from . import video as V

ALVOS = ("resolve", "premiere")
ESQUEMA_PACOTE = "vangogh.editores-pacote/1"
SAIDA_TELA = "rec709-bt1886"


class EditoresInvalido(ValueError):
    pass


def _dados(cube):
    """Separa cabeçalho e linhas de dados de um CUBE do motor (validado pelo leitor estrito)."""
    L.ler_cube_dominio(cube)
    linhas = cube.decode("ascii").splitlines()
    i = next(k for k, t in enumerate(linhas) if t and (t[0].isdigit() or t[0] in "-."))
    cab = {t.split(None, 1)[0]: t.split(None, 1)[1] for t in linhas[:i] if t.strip()}
    return cab, linhas[i:]


def cube_resolve(cube):
    """Mesma LUT no formato .cube documentado pela Blackmagic (LUT_3D_INPUT_RANGE)."""
    cab, dados = _dados(cube)
    titulo = cab.get("TITLE", '""').strip('"')
    dom = float(cab.get("DOMAIN_MAX", "1 1 1").split()[0])
    linhas = [f"# TITLE {titulo}", f"# vangogh {__version__}", f"LUT_3D_SIZE {cab['LUT_3D_SIZE']}",
              f"LUT_3D_INPUT_RANGE 0.0 {dom:.1f}"]
    return ("\n".join(linhas + dados) + "\n").encode("ascii")


def cube_premiere(cube):
    """Mesma LUT só com TITLE e LUT_3D_SIZE: o Lumetri recusa cabeçalhos extras (fórum Adobe)."""
    cab, dados = _dados(cube)
    if float(cab.get("DOMAIN_MAX", "1 1 1").split()[0]) != 1.0:
        raise EditoresInvalido("Premiere: domínio diferente de 0..1 não é suportado (D70)")
    return ("\n".join([f"TITLE {cab['TITLE']}", f"LUT_3D_SIZE {cab['LUT_3D_SIZE']}"] + dados) + "\n").encode("ascii")


def ler_dialeto(dados):
    """Lê .cube do Resolve ou do Premiere: (tamanho, domínio, grade) com os números do arquivo."""
    texto = dados.decode("ascii").splitlines()
    n, dom, valores = None, 1.0, []
    for t in texto:
        t = t.strip()
        if not t or t.startswith("#"):
            continue
        p = t.split()
        if p[0] == "LUT_3D_SIZE":
            n = int(p[1])
        elif p[0] == "LUT_3D_INPUT_RANGE":
            if float(p[1]) != 0.0:
                raise EditoresInvalido("LUT_3D_INPUT_RANGE deve começar em 0")
            dom = float(p[2])
        elif p[0] == "TITLE":
            continue
        else:
            valores.append(tuple(float(x) for x in p))
    if n is None or len(valores) != n ** 3 or any(len(v) != 3 for v in valores):
        raise EditoresInvalido("LUT incompleta")
    return n, dom, valores


def timecode(quadro, fps):
    """HH:MM:SS:FF a partir do início do arquivo (sem drop frame; fps arredondado)."""
    base = round(fps)
    s, f = divmod(quadro, base)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d}:{f:02d}"


def _nome(texto):
    return (re.sub(r"[^A-Za-z0-9._-]+", "_", texto).strip("._") or "video")[:60]


def pacote(pasta, alvo, tamanho=33, declarado=None, sondar=None):
    """Grava o pacote do editor e devolve (pasta_do_pacote, índice).

    `declarado` (espaco/faixa/matriz) vale só para vídeos sem etiqueta de cor. `sondar`
    permite trocar a sondagem nos testes. Vídeos que não dá para converter são listados em
    "recusados" com o motivo; nada é gravado se nenhum plano sobrar.
    """
    from . import estudio as ES
    if alvo not in ALVOS:
        raise EditoresInvalido(f"alvo deve ser {' ou '.join(ALVOS)}")
    if tamanho not in (33, 65):
        raise EditoresInvalido("tamanho deve ser 33 ou 65")
    est = ES.Estudio(pasta)
    sondar = sondar or est.sondar
    doc = est._ler_projeto()
    entradas, recusados, arquivos = [], [], {}
    for relativo in sorted(doc["videos"]):
        planos = doc["videos"][relativo].get("planos", {})
        try:
            alvo_arq = est.resolver(relativo)
            info = sondar(relativo)
            sig = V.sinal(info, declarado or None)
        except (ES.EstudioInvalido, V.VideoInvalido, OSError) as e:
            recusados.append({"video": relativo, "motivo": str(e)})
            continue
        fps = float(Fraction(info["fps"])) if info.get("fps") else None
        entrada = sig["espaco"]
        log = entrada in E.LOG_CAMERA
        saida = SAIDA_TELA if log else entrada
        superbrancos = alvo == "resolve" and not log
        for plano in sorted(planos.values(), key=lambda p: p["primeiro"]):
            rec = R.validar(plano["receita"])
            _, cube, man = L.exportar(rec, tamanho, "suave" if log else "recortar", "tetraedrica",
                                      entrada, saida, superbrancos=superbrancos)
            dados = cube_resolve(cube) if alvo == "resolve" else cube_premiere(cube)
            nome = f"{_nome(Path(relativo).stem)}_{plano['primeiro']:06d}-{plano['ultimo']:06d}.cube"
            if nome in arquivos:
                nome = f"{_nome(relativo)}_{plano['primeiro']:06d}-{plano['ultimo']:06d}.cube"
            arquivos[nome] = dados
            entradas.append({
                "video": relativo, "arquivo": str(alvo_arq), "nome_arquivo": alvo_arq.name,
                "primeiro": plano["primeiro"], "ultimo": plano["ultimo"], "fps": info.get("fps"),
                "tc_entrada": timecode(plano["primeiro"], fps) if fps else None,
                "tc_saida": timecode(plano["ultimo"] + 1, fps) if fps else None,
                "lut": nome, "sha256": L.sha256(dados), "receita": man["recipe"],
                "entrada": entrada, "saida": saida, "dominio": man["domain"]["numeric_range"][1],
                "fidelidade": man["transform"]["fidelity"], "nao_levado": man["transform"]["not_carried"]})
    if not entradas:
        raise EditoresInvalido("nenhum plano com receita guardada pôde ser exportado"
                               + "".join(f"; {r['video']}: {r['motivo']}" for r in recusados))
    indice = {"schema": ESQUEMA_PACOTE, "generator": f"vangogh {__version__}", "alvo": alvo,
              "tamanho": tamanho, "planos": entradas, "recusados": recusados,
              "avisos": _avisos(alvo)}
    texto = json.dumps(indice, ensure_ascii=False, sort_keys=True, indent=1, allow_nan=False) + "\n"
    marca = hashlib.sha256(texto.encode("utf8")).hexdigest()[:12]
    destino = est.pasta / "vangogh" / "editores" / alvo / marca
    destino.mkdir(parents=True, exist_ok=True)
    for nome, dados in arquivos.items():
        ES._gravar_novo(destino / nome, dados)
    ES._gravar_novo(destino / "pacote.json", texto.encode("utf8"))
    if alvo == "resolve":
        ES._gravar_novo(destino / "aplicar_no_resolve.py", script_resolve(destino / "pacote.json").encode("utf8"))
    else:
        ES._gravar_novo(destino / "LEIA-ME.txt", leia_me_premiere(indice).encode("utf8"))
    return destino, indice


def _avisos(alvo):
    if alvo == "resolve":
        return ["LUT para o nó 1 em projeto DaVinci YRGB sem gerenciamento de cor; o script recusa RCM e ACES.",
                "Clipe com níveis de dados 'Auto' ou 'Video': o nó recebe 64-940 como 0-1, como a LUT espera.",
                "Superbrancos (acima de 940 em 10 bits) entram na LUT, que vai até 1,1."]
    return ["Lumetri: aplicar como Input LUT (Básico) do clipe, uma vez; não repetir em camada de ajuste.",
            "Superbrancos são cortados em 1,0 nesta LUT (D70): o Premiere ainda não foi medido com DOMAIN_MAX.",
            "Sequência com 'Profundidade de bits máxima' ligada; sem isso o Lumetri trabalha em 8 bits."]


def leia_me_premiere(indice):
    linhas = ["VanGogh: LUTs por plano para o Premiere Pro", "",
              "Para cada clipe da timeline: Lumetri Color > Básico > Input LUT > Procurar, e escolha",
              "a LUT do plano abaixo (o trecho é contado do início do arquivo).", ""]
    linhas += [f"- {a}" for a in indice["avisos"]] + [""]
    for p in indice["planos"]:
        linhas.append(f"{p['nome_arquivo']}  {p['tc_entrada'] or p['primeiro']} - {p['tc_saida'] or p['ultimo']}"
                      f"  (quadros {p['primeiro']}-{p['ultimo']})  ->  {p['lut']}")
    for r in indice["recusados"]:
        linhas.append(f"RECUSADO {r['video']}: {r['motivo']}")
    return "\r\n".join(linhas) + "\r\n"


def script_resolve(caminho_pacote):
    return SCRIPT_RESOLVE.replace("@@PACOTE@@", repr(str(caminho_pacote)))


# Roda no Python do Resolve (Workspace > Console > Py3: exec(open(r"...aplicar_no_resolve.py").read())).
# Não importa nada do VanGogh: só a biblioteca padrão e o objeto `resolve` do console.
SCRIPT_RESOLVE = r'''# aplicar_no_resolve.py, gerado pelo VanGogh (docs/EDITORES.md)
# No Resolve: Workspace > Console > Py3 (também na versão gratuita), e digite
#   exec(open(r"<caminho deste arquivo>", encoding="utf8").read())
# Põe a LUT de cada plano no nó 1 de cada clipe da timeline atual, numa versão local nova
# "VanGogh" (a versão anterior do grade fica como estava). SIMULAR = True só mostra o plano.
import json, os, re, shutil, sys

PACOTE = @@PACOTE@@
SIMULAR = globals().get("VANGOGH_SIMULAR", False)
VERSAO = "VanGogh"


def pasta_luts():
    if os.environ.get("VANGOGH_RESOLVE_LUTS"):
        return os.environ["VANGOGH_RESOLVE_LUTS"]
    if sys.platform.startswith("win"):
        return os.path.join(os.environ.get("PROGRAMDATA", r"C:\ProgramData"), "Blackmagic Design", "DaVinci Resolve", "Support", "LUT")
    if sys.platform == "darwin":
        return "/Library/Application Support/Blackmagic Design/DaVinci Resolve/LUT"
    return "/opt/resolve/LUT"


def normal(caminho):
    return os.path.normcase(os.path.normpath(caminho or ""))


def trecho(item):
    if hasattr(item, "GetSourceStartFrame"):
        ini, fim = item.GetSourceStartFrame(), item.GetSourceEndFrame()
        if isinstance(ini, int) and isinstance(fim, int) and fim >= ini:
            return ini, fim, "GetSourceStartFrame"
    ini = item.GetLeftOffset()
    return ini, ini + item.GetDuration() - 1, "GetLeftOffset"


def aplicar_lut(item, lut):
    # Resolve 21: SetLUT mora no Graph do clipe; TimelineItem.SetLUT ficou obsoleto.
    grafo = item.GetNodeGraph() if hasattr(item, "GetNodeGraph") else None
    if grafo is not None and hasattr(grafo, "SetLUT"):
        return grafo.SetLUT(1, lut)
    return item.SetLUT(1, lut)


def principal(resolve):
    with open(PACOTE, encoding="utf8") as f:
        pacote = json.load(f)
    if pacote.get("schema") != "vangogh.editores-pacote/1" or pacote.get("alvo") != "resolve":
        raise SystemExit("pacote.json não é um pacote VanGogh para o Resolve")
    projeto = resolve.GetProjectManager().GetCurrentProject()
    timeline = projeto and projeto.GetCurrentTimeline()
    if not timeline:
        raise SystemExit("abra um projeto com uma timeline")
    # Resolve 21: GetSetting ficou obsoleto; GetSettings() devolve o dicionário.
    ajustes = projeto.GetSettings() if hasattr(projeto, "GetSettings") else None
    modo = str((ajustes or {}).get("colorScienceMode") or projeto.GetSetting("colorScienceMode") or "")
    if modo != "davinciYRGB":
        raise SystemExit("o projeto usa %r; a LUT espera DaVinci YRGB sem gerenciamento de cor (D71)" % modo)
    por_caminho, por_nome = {}, {}
    for p in pacote["planos"]:
        por_caminho.setdefault(normal(p["arquivo"]), []).append(p)
        por_nome.setdefault(p["nome_arquivo"].lower(), []).append(p)
    nomes = {k: {normal(p["arquivo"]) for p in v} for k, v in por_nome.items()}
    origem = os.path.dirname(PACOTE)
    destino = os.path.join(pasta_luts(), "VanGogh", os.path.basename(origem))
    if not SIMULAR:
        os.makedirs(destino, exist_ok=True)
        for p in pacote["planos"]:
            alvo = os.path.join(destino, p["lut"])
            if not os.path.exists(alvo):
                shutil.copyfile(os.path.join(origem, p["lut"]), alvo)
        projeto.RefreshLUTList()
    rel = {"aplicados": 0, "sem_plano": 0, "cruza_corte": 0, "falhas": 0}
    for faixa in range(1, timeline.GetTrackCount("video") + 1):
        for item in timeline.GetItemListInTrack("video", faixa) or []:
            mpi = item.GetMediaPoolItem()
            caminho = mpi.GetClipProperty("File Path") if mpi else ""
            candidatos = por_caminho.get(normal(caminho))
            if not candidatos:
                nome = re.split(r"[\\/]", caminho)[-1].lower()
                if len(nomes.get(nome, ())) == 1:
                    candidatos = por_nome[nome]
            if not candidatos:
                rel["sem_plano"] += 1
                continue
            ini, fim, como = trecho(item)
            melhor, sobra = None, 0
            for p in candidatos:
                s = min(fim, p["ultimo"]) - max(ini, p["primeiro"]) + 1
                if s > sobra:
                    melhor, sobra = p, s
            if not melhor:
                rel["sem_plano"] += 1
                print("sem plano: %s quadros %d-%d (%s)" % (item.GetName(), ini, fim, como))
                continue
            if sobra < fim - ini + 1:
                rel["cruza_corte"] += 1
                print("aviso: %s quadros %d-%d cruza um corte; usei o plano %d-%d" % (item.GetName(), ini, fim, melhor["primeiro"], melhor["ultimo"]))
            lut = os.path.join(destino, melhor["lut"])
            print("%s %s quadros %d-%d -> %s" % ("simular" if SIMULAR else "aplicar", item.GetName(), ini, fim, melhor["lut"]))
            if SIMULAR:
                continue
            if VERSAO not in (item.GetVersionNameList(0) or []):
                item.AddVersion(VERSAO, 0)
            if item.LoadVersionByName(VERSAO, 0) and aplicar_lut(item, lut):
                rel["aplicados"] += 1
            else:
                rel["falhas"] += 1
                print("falhou: %s" % item.GetName())
    print("VanGogh: %(aplicados)d aplicados, %(cruza_corte)d cruzam corte, %(sem_plano)d sem plano, %(falhas)d falhas" % rel)
    return rel


if __name__ == "__main__" or "resolve" in globals():
    _r = globals().get("resolve")
    if _r is None:
        import DaVinciResolveScript as _dvr
        _r = _dvr.scriptapp("Resolve")
    VANGOGH_RESULTADO = principal(_r)
'''
