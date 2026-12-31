"""Segura, adia ou solta a posse de UM governador (06/01/2027, EC 111/2021), sem mexer nos outros 26 estados.

Por que existe: o site troca os governadores pela data que está nos dados, sem esperar a confirmação da posse. Se uma posse
atrasar ou não acontecer, o estado tem de continuar com quem está no cargo, o texto e os valores de antes. Só os dados
mudam, nenhum código; quem faz o commit e o push é quem cuida do projeto.

Uso, na raiz do projeto (com o Python do projeto):
  python3 rotina/segurar_posse.py AL sem-data      ainda não há dia: sai a linha sobre o eleito, e nada troca sozinho
  python3 rotina/segurar_posse.py AL 2027-01-08    a posse passou (ou aconteceu) nesse dia: a troca fica marcada para ele
  python3 rotina/segurar_posse.py AL 2027-01-06    desfaz tudo: o estado volta a ser o planejado
Cada comando parte do que foi planejado, guardado em "posse_segurada" do estado: a ordem deles não importa.

O que muda: em dados/governadores/governadores.json, as linhas de "ocupantes" e as notas presas à troca (as datas e os textos
com o dia); em site/dados/governadores.json, só o estado, pela montagem do dia; e em site/dados/bens.json, só as pessoas do
estado no bloco "el", se ele existir. O salário que uma lei fixa a partir de um dia (Mato Grosso do Sul) não espera a posse.

Arquivo temporário: sai do projeto junto com rotina/posse_2027.py e os testes dela, que os testes daqui usam, e só se nenhum estado
estiver segurado (README, "O que sai em 08/01/2027"). Testes: python3 -m coleta.testes_posse"""
import copy
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from coleta import governadores as G  # noqa: E402
from coleta.util import gravar_json, gravar_texto, hoje_brasil  # noqa: E402

POSSE = "2027-01-06"
SEM_DATA = "sem-data"
BENS = G.SAIDA.parent / "bens.json"


def _br(dia):
    return f"{dia[8:]}/{dia[5:7]}/{dia[:4]}"


def _do(estados, uf):
    return next(e for e in estados if e["uf"] == uf)


def segurar(e, quando):
    """O estado `e` do arquivo curado com a posse em `quando` (AAAA-MM-DD ou SEM_DATA), a partir do planejado."""
    plano = copy.deepcopy(G.como_planejado([e])[0])
    novo = copy.deepcopy(plano)
    if quando == POSSE:
        return novo
    notas = [n for n in novo.get("notas") or [] if isinstance(n, dict)]
    if quando == SEM_DATA:
        novo["ocupantes"] = [o for o in novo["ocupantes"] if o["de"] != POSSE]
        novo["notas"] = [n for n in novo.get("notas") or [] if not (isinstance(n, dict) and n.get("de") == POSSE)]
        for x in [*novo["ocupantes"], *notas]:
            if x.get("ate") == POSSE:
                del x["ate"]
                x.pop("obs_depois", None)
    else:
        for x in [*novo["ocupantes"], *notas]:
            if POSSE not in (x.get("de"), x.get("ate")):
                continue
            x.update({k: quando for k in ("de", "ate") if x.get(k) == POSSE})
            x.update({k: x[k].replace(_br(POSSE), _br(quando)) for k in ("obs", "obs_depois", "texto") if x.get(k)})
    novo["posse_segurada"] = {**{k: v for k, v in (e.get("posse_segurada") or {}).items() if k in ("fotos", "bens")},
                              "dia": None if quando == SEM_DATA else quando, "ocupantes": plano["ocupantes"], "notas": plano.get("notas") or []}
    return novo


def _pessoas(e):
    """As linhas de pessoa do estado no arquivo do site, as de hoje e as do bloco "el"."""
    return [p for b in (e, e.get("el") or {}) for p in [b.get("gov"), b.get("vice"), *(b.get("oc") or [])] if p]


def montar_estado(novo, no_site, dia, guardadas=None):
    """(estado no formato do site no dia `dia`, fotos): a montagem do dia, com as fotos que o arquivo do site já tinha e as que o
    estado segurado guardou (o eleito que espera a posse não está no arquivo do site)."""
    fotos = {**(guardadas or {}), **{p["id"]: [p["f"], p.get("fc")] for p in _pessoas(no_site) if p.get("f")}}
    pronto = json.loads(json.dumps(G.montar([novo], dia)[0]))
    for p in _pessoas(pronto):
        if p["id"] in fotos:
            p["f"], p["fc"] = fotos[p["id"]]
    return pronto, fotos


def diferencas(a, b, onde=""):
    if isinstance(a, dict) and isinstance(b, dict):
        for k in {**a, **b}:
            yield from diferencas(a.get(k), b.get(k), f"{onde}.{k}")
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b)):
            yield from diferencas(x, y, f"{onde}[{i}]")
    elif a != b:
        yield onde, a, b


def executar(uf, quando, dia=None, dizer=print):
    dia = dia or hoje_brasil()
    estados = json.loads(G.ARQUIVO.read_text(encoding="utf-8"))
    velho = _do(estados, uf)
    novo = segurar(velho, quando)
    site = json.loads(G.SAIDA.read_text(encoding="utf-8"))
    site_velho = _do(site["e"], uf)
    site_novo, fotos = montar_estado(novo, site_velho, dia, (velho.get("posse_segurada") or {}).get("fotos"))
    # os bens do mandato novo (bloco "el" de bens.json, da rodada da véspera) esperam com a posse e voltam no dia dela
    bens = json.loads(BENS.read_text(encoding="utf-8")) if BENS.exists() else {}
    guardados = dict((velho.get("posse_segurada") or {}).get("bens") or {})
    bloco = (bens.get("el") or {}).get("p")
    mudou_bens = False
    if bloco is not None:
        if quando == SEM_DATA or quando > max(POSSE, dia.isoformat()):
            saem = [i for i in bloco if i.startswith(f"gov-{uf.lower()}-")]
            guardados.update({i: bloco.pop(i) for i in saem})
            mudou_bens = bool(saem)
        elif guardados:
            bloco.update(guardados)
            guardados, mudou_bens = {}, True
    if "posse_segurada" in novo:
        novo["posse_segurada"].pop("bens", None)
        novo["posse_segurada"].update(fotos=fotos, **({"bens": guardados} if guardados else {}))
    estados[estados.index(velho)] = novo
    erros = G._conferir(estados, dia)
    if erros:
        raise ValueError("a conferência do arquivo recusou:\n  " + "\n  ".join(erros))
    site["e"][site["e"].index(site_velho)] = site_novo
    motivo = f"a posse de {uf} passou para {quando}"
    if not (gravar_texto(G.ARQUIVO, json.dumps(estados, ensure_ascii=False), motivo=motivo, tipo="json") and gravar_json(G.SAIDA, site, motivo=motivo)
            and (not mudou_bens or gravar_json(BENS, bens, motivo=motivo))):
        raise ValueError("a gravação segura recusou um dos arquivos: desfaça com o git e veja o log")
    sem = lambda e: {k: v for k, v in e.items() if k != "posse_segurada"}
    for nome, a, b in (("dados/governadores/governadores.json", sem(velho), sem(novo)), (f"site/dados/governadores.json (montagem de {_br(dia.isoformat())})", site_velho, site_novo)):
        dizer(f"{nome}, {uf}:")
        for onde, x, y in diferencas(a, b):
            dizer(f"  {onde}: {str(x)[:90]} -> {str(y)[:90]}")
    dizer(f"site/dados/bens.json: {'mudou só ' + uf if mudou_bens else 'nada a mudar'}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if (len(args) != 2 or args[0].upper() not in G.UFS or not (args[1] == SEM_DATA or re.match(r"^2027-\d{2}-\d{2}$", args[1]))
            or (args[1] != SEM_DATA and date.fromisoformat(args[1]).isoformat() < POSSE)):
        sys.exit("uso: segurar_posse.py UF sem-data | UF AAAA-MM-DD (de 2027-01-06 em diante)")
    executar(args[0].upper(), args[1])
