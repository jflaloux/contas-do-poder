"""Assembleia Legislativa de Goiás (Alego): deputado estadual por deputado estadual.

Fontes (o que o Portal da Transparência da Alego, https://transparencia.al.go.leg.br/, usa; sem cadastro):
- Meses publicados da verba indenizatória: .../api/transparencia/verbas_indenizatorias/periodos
- Deputados com prestação no mês: .../verbas_indenizatorias/deputados?ano=AAAA&mes=M
- Prestação de um deputado no mês, por grupo e subgrupo, nota a nota (fornecedor, CNPJ/CPF, data, número, valor
  apresentado e indenizado): .../verbas_indenizatorias/exibir?ano=AAAA&mes=M&deputado_id=N
- Subsídio: Lei 17.253/2011, com a redação da Lei 21.780/2023 (R$ 33.006,39 desde fev/2024 e R$ 34.774,64 desde
  fev/2025).
- Nome completo, gênero e eleito/suplente: TSE (eleição de 2022).
Quem esteve no cargo em cada mês sai da lista de deputados com prestação no mês. Entra o valor indenizado. Quem está no
cargo hoje: a página "Deputados em Exercício" do site da Alego (https://portal.al.go.leg.br/deputados/em-exercicio), menos
quem tem afastamento em aberto em "Deputados fora do exercício" (/deputados/fora-exercicio: licença, falecimento, com a
data). A página dos em exercício continua com quem está licenciado; a dos afastamentos diz desde quando.
Os dias no cargo (desde 19/12/2026): dentro dos meses da verba, pela página dos afastamentos, com as regras de
linha_do_tempo (licenças sobrepostas, a volta do titular, o suplente que sai com ela); o subsídio da lei é proporcional a
esses dias. Se a página faltar ou não se ler, ficam os meses da verba (e o aviso da seção 7b da conferência).
A tela de remuneração da página pede nome e CPF de quem consulta para abrir o detalhe: essa parte não é usada.
"""
import json
import time

import pandas as pd

from ..config import CACHE, DADOS
from ..prefeituras.comum import feminino, num
from ..util import TempoEsgotado, _sessao, dormir, gravar_csv, log, normalizar_nome, verificar_prazo
from ..vereadores import comum as vc
from . import comum

UF = "GO"
COD = comum.CODIGOS_UF[UF]
INICIO = 202501
API = "https://transparencia.al.go.leg.br/api/transparencia/verbas_indenizatorias"
PASTA = DADOS / "assembleias" / "go"
C = CACHE / "assembleias" / "go"
MAX_PRESTACOES = 400
PAUSA = 0.5
SIMULTANEOS = 3
CFG = {
    "cod": COD, "n": "Goiás", "uf": UF, "casa": "Assembleia Legislativa de Goiás", "vagas": 41, "inicio": INICIO,
    "id_prefixo": "est", "k": "e", "cargo": ("Deputada estadual", "Deputado estadual"),
    "subsidio": [[202402, 33006.39], [202502, 34774.64]],
    "salario_nota": ("Subsídio fixado em lei (Lei 17.253/2011, com a redação da Lei 21.780/2023), proporcional aos dias no cargo. "
                     "Na licença, o pagamento depende do tipo (art. 15 da Constituição de Goiás): o deputado licenciado para ser "
                     "secretário pode optar pela remuneração do mandato, e, desde a Emenda Constitucional 87, de 16/10/2025, "
                     "esse pagamento não é ônus da Assembleia; a licença para tratar de interesse particular é sem remuneração. "
                     "Por isso, o site conta o subsídio só nos dias em exercício. O 13º e outros pagamentos não aparecem aqui."),
    "verba_nome": "Verba indenizatória",
    "verba_regra": "Reembolso de despesas do mandato com nota fiscal; entra o valor indenizado (o aprovado), não o apresentado.",
    "verba_notas": ["Cada nota entra no mês da prestação de contas."],
    "pagina": "https://transparencia.al.go.leg.br/",
    "notas": ["Quem estava no cargo em cada mês: os deputados com prestação de contas da verba naquele mês. Dentro desses meses, "
              "os dias seguem a lista de deputados fora do exercício do site da Alego, com a data de cada afastamento e de cada "
              "retorno: o titular sai no dia da licença e volta no dia do retorno; o suplente sai no dia da volta do titular e "
              "conta desde o dia em que o titular se afastou (a lista não traz a data da posse do suplente). Quem está no cargo "
              "hoje: a lista de deputados em exercício do site da Alego, menos quem tem afastamento em aberto; o titular sem "
              "afastamento publicado conta como no cargo nos meses sem prestação de contas."],
    "fontes": {"verba": "https://transparencia.al.go.leg.br/", "subsidio": "https://legisla.casacivil.go.gov.br/api/v2/pesquisa/legislacoes/106697/pdf"},
}


def _json(caminho, params=None):
    verificar_prazo()
    for tentativa in range(3):
        try:
            r = _sessao().get(f"{API}/{caminho}", params=params, timeout=120)
            r.raise_for_status()
            dormir(PAUSA)
            return r.json()
        except TempoEsgotado:
            raise
        except Exception:
            if tentativa == 2:
                raise
            dormir(15)


PORTAL = "https://portal.al.go.leg.br/deputados/"


def _linhas(caminho):
    """Linhas da tabela de uma página de deputados do site da Alego: [(id, [textos das células])]."""
    import html as H
    import re
    verificar_prazo()
    t = _sessao().get(PORTAL + caminho, timeout=60).text
    saida = []
    for linha in re.findall(r"<tr[^>]*>(.*?)</tr>", t, flags=re.S):
        m = re.search(r"/deputados/perfil/(\d+)", linha)
        cel = [" ".join(H.unescape(re.sub(r"<b[^>]*>.*?</b>|<[^>]+>", " ", c)).split()) for c in re.findall(r"<td[^>]*>(.*?)</td>", linha, flags=re.S)]
        if m and cel:
            saida.append((int(m.group(1)), cel))
    return saida


def _situacao_hoje():
    """em_exercicio.csv (id e nome de quem a página "Deputados em Exercício" lista) e afastamentos.csv (as linhas de
    "Deputados fora do exercício": id, nome, tipo, data do afastamento e do retorno)."""
    ex = [{"id": i, "nome": c[0]} for i, c in _linhas("em-exercicio")]
    if 0.8 * CFG["vagas"] <= len(ex) <= 1.2 * CFG["vagas"]:
        gravar_csv(pd.DataFrame(ex).assign(visto_em=time.strftime("%Y-%m-%d"), fonte=PORTAL + "em-exercicio"), PASTA / comum.EM_EXERCICIO)
    af = [{"id": i, "nome": c[0], "tipo": c[1], "afastamento": c[2], "retorno": c[3] if len(c) > 3 else ""} for i, c in _linhas("fora-exercicio") if len(c) >= 3]
    if af:
        gravar_csv(pd.DataFrame(af), PASTA / "afastamentos.csv")


_SAIDA_SUPLENTE = {"RETORNO DO TITULAR", "SUPLENCIA"}  # o suplente sai porque o titular voltou (ou deixou a suplência)
_DEFINITIVO = ("FALEC", "RENUNCIA", "CASSACAO", "PERDA")


def linha_do_tempo(af, mandatos, avisos, meses_verba=None):
    """Os dias em exercício de quem aparece em "Deputados fora do exercício" (`af`: id, tipo, afastamento, retorno, como em
    afastamentos.csv), pelas regras abaixo. `mandatos`: os períodos pela verba (dicts codigo/inicio/fim), que dão o começo
    do suplente que não tem par; `meses_verba`: {codigo: {AAAAMM}}. Devolve ({codigo: [(de, até)] em exercício}, {codigo: último dia} de quem está fora hoje).
    Problema na leitura vai para `avisos` (e aí a meta não ganha historico_oficial).
    Regras (a página só tem o afastamento e, às vezes, o retorno; a posse do suplente não aparece):
    1. Titular é quem tem alguma licença, falecimento, renúncia ou cassação na lista. A licença o tira do cargo no dia do
       afastamento; o retorno o põe de volta no próprio dia (no mesmo dia, o suplente sai por "Retorno do Titular").
    2. Licenças sobrepostas: o titular fica fora enquanto houver uma em aberto, e qualquer volta dele (o retorno de uma
       licença ou um "Retorno do Titular" na linha dele) encerra todas as que começaram antes. O retorno de uma licença que
       uma volta anterior já encerrou não muda nada (a licença de saúde de 120 dias que acabou antes, com o titular de volta).
    3. Falecimento: o último dia é o da data; renúncia e cassação: a véspera. Não há volta.
    4. Suplente é quem só tem "Retorno do Titular" ou "Suplência": sai no dia (o último dia no cargo é a véspera).
    5. Num dia com suplentes saindo por "Retorno do Titular" e nenhuma volta de titular registrada, voltam nesse dia os
       titulares com licença sem retorno, se o número for o mesmo (a licença aberta que acabou sem a data na página); se
       não for, aviso.
    6. O suplente que sai junto com a volta de um titular começou no dia em que esse titular se afastou (ou no começo do
       período dele pela verba, ou no dia da saída anterior dele, o que vier depois). Vários no mesmo dia: os pares seguem
       a ordem das datas; se dois suplentes têm o mesmo começo possível e os titulares se afastaram em dias diferentes, aviso.
       Sem par (a saída por "Suplência"), o começo é o do período pela verba (ou o dia da saída anterior).
    7. Depois da última saída, o suplente só volta a contar se tiver verba num mês seguinte ao da saída: aí, do começo
       desse mês seguinte em diante, nos meses da verba (aviso: a data da volta não está na página)."""
    from datetime import date, datetime, timedelta
    from itertools import groupby
    um, longe = timedelta(days=1), date(9999, 12, 31)
    dia = lambda s: datetime.strptime(str(s).strip(), "%d/%m/%Y").date() if str(s or "").strip() else None
    periodos = {}
    for m in mandatos:
        periodos.setdefault(int(m["codigo"]), []).append((date.fromisoformat(m["inicio"]), date.fromisoformat(m["fim"]) if m["fim"] else longe))
    linhas = []
    for r in af.itertuples():
        a = dia(r.afastamento)
        if a is None:
            avisos.append(f"afastamento sem data: {r.nome} ({r.tipo})")
            continue
        linhas.append((int(r.id), normalizar_nome(r.tipo), a, dia(r.retorno)))
    titulares = {i for i, t, _, _ in linhas if t not in _SAIDA_SUPLENTE}
    ev = []  # (dia, ordem no dia: voltas, saídas de suplente, afastamentos), tipo, id, extra
    for i, t, a, r in linhas:
        if i not in titulares:
            ev.append((a, 1, "sup", i, t))
        elif t == "RETORNO DO TITULAR":
            ev.append((a, 0, "volta", i, ""))
        elif any(x in t for x in _DEFINITIVO):
            ev.append((a, 2, "fim", i, t))
        else:
            ev.append((a, 2, "sai", i, t))
            if r:
                ev.append((r, 0, "volta", i, t))
    fora_desde, fora, fim = {}, {}, {}  # titular: começo da saída em aberto; [(de, até)] fora; último dia (definitivo)
    stints, saida_ant = {}, {}  # suplente: [(de, até)] no cargo; dia da última saída

    def comeco_possivel(i, d):  # o suplente que sai em d: o começo do período pela verba que contém a véspera, ou a saída anterior
        ps = [a for a, b in periodos.get(i, []) if a <= d - um <= b]
        base = ps[0] if ps else d
        return max(base, saida_ant.get(i, base))

    for d, grupo in groupby(sorted(ev), key=lambda e: e[0]):
        grupo = list(grupo)
        voltaram = []
        for _, _, tipo, i, _ in [e for e in grupo if e[2] == "volta"]:
            if i in fora_desde:
                s = fora_desde.pop(i)
                fora.setdefault(i, []).append((s, d - um))
                voltaram.append((s, i))
        sups = [(i, t) for _, _, tipo, i, t in grupo if tipo == "sup"]
        ret = [i for i, t in sups if t == "RETORNO DO TITULAR"]
        pares = {}
        if ret:
            if not voltaram:
                abertos = sorted((s, i) for i, s in fora_desde.items())
                if len(abertos) == len(ret):
                    for s, i in abertos:
                        fora_desde.pop(i)
                        fora.setdefault(i, []).append((s, d - um))
                    voltaram = abertos
            if len(voltaram) != len(ret):
                avisos.append(f"{d:%d/%m/%Y}: {len(ret)} suplente(s) saíram com a volta do titular e {len(voltaram)} titular(es) voltaram")
            else:
                cand = sorted((comeco_possivel(i, d), i) for i in ret)
                inicios = sorted(s for s, _ in voltaram)
                lbs = [c for c, _ in cand]
                if any(lbs[k] == lbs[k + 1] and inicios[k] != inicios[k + 1] for k in range(len(lbs) - 1)):
                    avisos.append(f"{d:%d/%m/%Y}: não dá para saber que suplente ficou no lugar de que titular")
                else:
                    pares = {i: max(c, s) for (c, i), s in zip(cand, inicios)}
        for i, t in sups:
            de = pares.get(i) or comeco_possivel(i, d)
            if de <= d - um:
                stints.setdefault(i, []).append((de, d - um))
            saida_ant[i] = d
        for _, _, tipo, i, t in grupo:
            if tipo == "sai" and i not in fora_desde and i not in fim:
                fora_desde[i] = d
            elif tipo == "fim":
                fim[i] = d if "FALEC" in t else d - um
    exercicio, fora_hoje = {}, {}
    hoje = date.today()
    for i in titulares:
        saidas = sorted(fora.get(i, []) + ([(fora_desde[i], longe)] if i in fora_desde else []))
        dentro, de = [], date(2000, 1, 1)
        for a, b in saidas:
            if de is not None and a > de:
                dentro.append((de, a - um))
            de = None if b >= longe or de is None else max(de, b + um)  # licença em aberto: fora até hoje
        ate = fim.get(i, longe)
        if de is not None and de <= ate:
            dentro.append((de, ate))
        exercicio[i] = [(a, min(b, ate)) for a, b in dentro if a <= ate]
        if i in fim and fim[i] < hoje:
            fora_hoje[i] = fim[i].isoformat()
        elif i in fora_desde and fora_desde[i] <= hoje:
            fora_hoje[i] = (fora_desde[i] - um).isoformat()
    for i in set(saida_ant) - titulares:
        ivs = list(stints.get(i, []))
        ultima = saida_ant[i]
        prox = date(ultima.year + ultima.month // 12, ultima.month % 12 + 1, 1)  # o mês seguinte ao da última saída
        if any(am >= prox.year * 100 + prox.month for am in (meses_verba or {}).get(i, ())):
            avisos.append(f"suplente {i}: meses com verba depois da saída de {ultima:%d/%m/%Y}, sem a data da volta")
            ivs.append((prox, longe))
        exercicio[i] = ivs
    return exercicio, fora_hoje


def _afastamentos():
    """afastamentos.csv (a página "Deputados fora do exercício" lida na última coleta), ou None."""
    arq = PASTA / "afastamentos.csv"
    if not arq.exists():
        return None
    af = pd.read_csv(arq, dtype=str).fillna("")
    return af if len(af) and {"id", "tipo", "afastamento", "retorno"} <= set(af.columns) else None


def _hoje(ids, fora):
    """{id: True/False} de quem está em exercício hoje: na lista dos em exercício e sem afastamento em aberto pela linha do
    tempo (`fora`: {id: último dia}; a página dos em exercício continua com quem está licenciado)."""
    arq_ex = PASTA / comum.EM_EXERCICIO
    if not arq_ex.exists():
        return None
    lista = set(pd.read_csv(arq_ex).id.astype(int))
    return {i: (i in lista and i not in fora) for i in ids}


def coletar():
    PASTA.mkdir(parents=True, exist_ok=True)
    try:
        _situacao_hoje()
    except TempoEsgotado:
        raise
    except Exception as e:  # noqa: BLE001 — sem as listas, ficam as já gravadas
        log(f"  Alego: as listas de deputados em exercício e afastados não abriram ({type(e).__name__}); ficam as já gravadas")
    (C / "prestacoes").mkdir(parents=True, exist_ok=True)
    meses = sorted(p["ano"] * 100 + m for p in _json("periodos") for m in p["meses"] if p["ano"] * 100 + m >= INICIO)
    lista_arq = PASTA / "deputados_por_mes.csv"
    antigos = pd.read_csv(lista_arq) if lista_arq.exists() else pd.DataFrame(columns=["ano", "mes", "id", "nome"])
    feitos = set(antigos.ano * 100 + antigos.mes) if len(antigos) else set()
    novos = []
    for am in meses:
        if am in feitos and am < meses[-2]:
            continue
        for d in _json("deputados", {"ano": am // 100, "mes": am % 100}) or []:
            novos.append({"ano": am // 100, "mes": am % 100, "id": int(d["id"]), "nome": " ".join(d["nome"].split())})
    if novos:
        nv = pd.DataFrame(novos)
        antigos = pd.concat([antigos[~(antigos.ano * 100 + antigos.mes).isin(set(nv.ano * 100 + nv.mes))], nv], ignore_index=True)
    gravar_csv(antigos.sort_values(["ano", "mes", "nome"]), lista_arq)
    baixadas, partidos = 0, {}
    ultimos = set(meses[-2:])
    fila = []
    for p in antigos.sort_values(["ano", "mes"], ascending=False).itertuples():
        arq = C / "prestacoes" / f"{p.ano}{p.mes:02d}_{p.id}.json"
        am = p.ano * 100 + p.mes
        if not (arq.exists() and (am not in ultimos or time.time() - arq.stat().st_mtime < 3 * 86400)):
            fila.append((p.ano, p.mes, p.id, arq))
    fila = fila[:MAX_PRESTACOES]

    def uma(item):
        ano, mes, id_, arq = item
        arq.write_text(json.dumps(_json("exibir", {"ano": ano, "mes": mes, "deputado_id": id_}), ensure_ascii=False), encoding="utf-8")
        return 1

    from concurrent.futures import ThreadPoolExecutor
    try:
        with ThreadPoolExecutor(SIMULTANEOS) as ex:  # a API responde devagar (~2 s por prestação): 3 pedidos por vez
            for _ in ex.map(uma, fila):
                baixadas += 1
    finally:
        linhas = []
        for p in antigos.itertuples():
            arq = C / "prestacoes" / f"{p.ano}{p.mes:02d}_{p.id}.json"
            if not arq.exists():
                continue
            d = json.loads(arq.read_text(encoding="utf-8")) or {}
            if (d.get("deputado") or {}).get("partido"):
                partidos[p.id] = d["deputado"]["partido"]
            for g in d.get("grupos") or []:
                grupo = g.get("descricao", "")
                for s in g.get("subgrupos") or []:
                    for lanc in s.get("lancamentos") or []:
                        f = lanc.get("fornecedor") or {}
                        linhas.append({"ano": p.ano, "mes": p.mes, "id": p.id, "grupo": " ".join(grupo.split()), "subgrupo": " ".join((s.get("descricao") or "").split()),
                                       "fornecedor": (f.get("nome") or "").strip(), "cnpj_cpf": vc.mascarar(f.get("cnpj_cpf") or ""),
                                       "data": (f.get("data") or "")[:10], "numero": f.get("numero", ""), "valor": num(f.get("valor_indenizado"))})
        gravar_csv(pd.DataFrame(linhas).sort_values(["ano", "mes", "id", "data"]), PASTA / "verba_notas.csv")
        if partidos:
            antigo = pd.read_csv(PASTA / "partidos.csv") if (PASTA / "partidos.csv").exists() else pd.DataFrame(columns=["id", "partido"])
            juntos = {**dict(zip(antigo.id, antigo.partido)), **partidos}
            gravar_csv(pd.DataFrame(sorted(juntos.items()), columns=["id", "partido"]), PASTA / "partidos.csv")
        faltam = sum(1 for p in antigos.itertuples() if not (C / "prestacoes" / f"{p.ano}{p.mes:02d}_{p.id}.json").exists())
        log(f"  Alego: {antigos.id.nunique()} deputados com prestação desde {INICIO % 100:02d}/{INICIO // 100}, {baixadas} prestações baixadas agora, {faltam} faltando")


def _tipo(grupo):
    import re
    t = re.sub(r"^\d+\s*-\s*", "", grupo or "").strip()
    return t.capitalize() if t else "Outros"


def montar(tipos):
    arq_l = PASTA / "deputados_por_mes.csv"
    if not arq_l.exists():
        return None
    lista = pd.read_csv(arq_l)
    verba = pd.read_csv(PASTA / "verba_notas.csv", dtype={"cnpj_cpf": str}).fillna("") if (PASTA / "verba_notas.csv").exists() else pd.DataFrame()
    partidos = dict(pd.read_csv(PASTA / "partidos.csv").values) if (PASTA / "partidos.csv").exists() else {}
    tse = comum.tse_2022(UF)
    p2026 = comum.partido_2026(UF)
    ultimo = vc.ultimo_mes_fechado()
    ultimo_dado = int((lista.ano * 100 + lista.mes).max())
    ver, mandatos = [], []
    for id_, g in lista.groupby("id"):
        nome = g.nome.iloc[-1]
        t = comum.achar(nome, tse) or {}
        ver.append({"codigo": int(id_), "nome": nome, "nome_civil": vc.titulo(t.get("nome", "")) if t else "", "partido": partidos.get(id_) or p2026.get(normalizar_nome(t.get("nome", "")), ""),
                    "genero": t.get("genero") or ("F" if feminino(nome.replace("Dra. ", "")) else "M"), "eleito": t.get("eleito", ""),
                    "pagina": "https://portal.al.go.leg.br/deputados/em-exercicio"})
        for i, f in comum.periodos(list(g.ano * 100 + g.mes), ultimo_dado, ultimo):
            mandatos.append({"codigo": int(id_), "inicio": i, "fim": f})
    # os dias de cada licença e de cada volta pela página dos afastamentos (linha_do_tempo); se ela faltar ou não abrir,
    # fica como antes: os meses da verba, a lista de hoje e o aviso da seção 7b da conferência, sem travar a rodada
    af, avisos, exercicio, fins = _afastamentos(), [], {}, {}
    com_verba = {int(i): set(g.ano * 100 + g.mes) for i, g in lista.groupby("id")}
    if af is not None:
        try:
            exercicio, fins = linha_do_tempo(af, mandatos, avisos, com_verba)
        except Exception as e:  # noqa: BLE001
            log(f"  Alego: a lista de afastamentos não foi lida ({type(e).__name__}: {e}); ficam os meses da verba")
            exercicio, fins, avisos = {}, {}, ["leitura"]
    atual = _hoje([v["codigo"] for v in ver], fins)
    if atual:  # o titular sem afastamento publicado está no cargo também nos meses sem prestação de contas
        mandatos = comum.aplicar_hoje(mandatos, atual, ultimo_dado, fins, folga=24)
    if exercicio:
        mandatos = comum.por_dia_oficial(mandatos, exercicio, ultimo_dado, com_verba, avisos, "na lista de afastamentos")
    for a in avisos:
        log(f"  Alego, afastamentos: {a}")
    desp = verba.rename(columns={"id": "codigo"}).assign(tipo=lambda d: d.grupo.map(_tipo)) if len(verba) else None
    cfg = dict(CFG, ultimo_mes=min(ultimo, ultimo_dado), fora_hoje=comum.fora_hoje(atual),
               lista_oficial=atual is not None, historico_oficial=bool(exercicio) and not avisos, oc_por_dia=bool(exercicio))
    return vc.montar(cfg, tipos, pd.DataFrame(ver), pd.DataFrame(mandatos),
                     despesas=desp[["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"]] if desp is not None else None)
