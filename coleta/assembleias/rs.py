"""Assembleia Legislativa do Rio Grande do Sul (ALRS): deputado estadual por deputado estadual.

Fontes (Portal da Transparência da ALRS, transparencia.al.rs.gov.br; só abre de dentro do Brasil, então este robô roda no Mac):
- Cotas ("Gastos | Cotas"): o que a página /parlamentares/gastos usa: a lista de gabinetes de cada mês
  (/ajax-gastosParlamentaresListarGabinete) e a página de cada gabinete e mês (/parlamentares/gastos/pesquisa), com as
  despesas por rubrica (sem fornecedor).
- Folha: a consulta "Remuneração de Servidores e Parlamentares" (/pessoal/remuneracao-servidores-parlamentares): a busca
  pelo nome completo dá o número funcional e /ajax-remuneracaoModal, os valores do mês (remuneração bruta, parcelas
  indenizatórias, abono, terço de férias, 13º). Descontos e líquido não são guardados.
- Nome completo, gênero e eleito/suplente: TSE (eleição de 2022); partido: candidatura de 2026 no TSE.
Quem está no cargo (desde 19/12/2026): os meses nas Presenças em Plenário (/parlamentares/presencas-plenario: por deputado e
mês, as sessões em cada situação; o licenciado não aparece), com o recesso pelo mês anterior (meses_pelas_presencas). A
folha paga também o titular licenciado (secretário de Estado): o salário dela fica na página nos meses fora do cargo
(manter_pagos, pago_em_licenca). O mês em que a folha pagou o equivalente a até 2 dias (o suplente de uma sessão) fica no total, fora
da média por mês (fora_da_media). Plano de queda: sem presencas.csv, ou com um nome que não se acha, o RS fica com a parte
anterior em assembleias.json, e o motivo vai para a situação (meta "_recusar", vereadores.comum.trava_cadeiras); sem parte
anterior, entram os meses na folha (ou, para quem a busca da folha não acha, os meses com gabinete na lista de cotas). A
folha de cada mês soma todas as linhas do número funcional (o suplente exonerado e nomeado de novo no mesmo mês). Quem
está no cargo hoje: a lista de deputados do site da ALRS (https://ww4.al.rs.gov.br/deputados, que lê LISTA).
"""
import html as H
import re
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from ..config import DADOS
from ..prefeituras.comum import feminino, num
from ..util import TempoEsgotado, _sessao, dado_velho, dormir, gravar_csv, log, normalizar_nome, verificar_prazo
from ..vereadores import comum as vc
from . import comum

UF = "RS"
COD = comum.CODIGOS_UF[UF]
INICIO = 202501
SITE = "https://transparencia.al.rs.gov.br"
PASTA = DADOS / "assembleias" / "rs"
SIMULTANEOS = 3
CFG = {
    "cod": COD, "n": "Rio Grande do Sul", "uf": UF, "casa": "Assembleia Legislativa do Rio Grande do Sul", "vagas": 55, "inicio": INICIO,
    "id_prefixo": "est", "k": "e", "cargo": ("Deputada estadual", "Deputado estadual"),
    "subsidio": [[202402, 33006.39], [202502, 34774.64]],
    "subsidio_folha": True,
    "salario_nota": ("Valores da folha da ALRS (remuneração bruta e, para quem preside a Assembleia, uma parcela indenizatória de "
                     "metade do subsídio), sem descontos. A folha da ALRS mostra o 13º e o terço de férias zerados para todos os "
                     "deputados, também em dezembro: os valores aqui não têm 13º. A parcela de quem preside aparece na folha de "
                     "Adolfo Brito (janeiro e começo de fevereiro de 2025) e de Pepe Vargas (fevereiro de 2025 ao começo de "
                     "fevereiro de 2026). Sérgio Peres, que "
                     "preside a Assembleia em 2026, e Zé Nunes não aparecem na consulta da folha pelo nome: para eles, o salário "
                     "aqui é o subsídio da lei, sem a parcela de quem preside."),
    "verba_nome": "Cota para o exercício da atividade parlamentar",
    "verba_regra": "Valor mensal por gabinete para despesas do mandato (Resoluções de Mesa 419/2001, 784/2007 e 1.352/2015); o saldo passa para o mês seguinte.",
    "verba_notas": ["A ALRS publica as despesas da cota por gabinete, mês e rubrica, sem fornecedor nem CNPJ.",
                    "A cota fica no gabinete do titular: quando ele se licencia (para ser secretário, por exemplo), as despesas do mês "
                    "continuam no nome do gabinete dele, e o suplente que assume aparece sem cota."],
    "pagina": "https://ww4.al.rs.gov.br/deputados",
    "notas": ["Quem está no cargo: os meses na folha como deputado; para quem a busca da folha não acha pelo nome, os meses com "
              "gabinete na lista de cotas. Sem folha, o salário é o subsídio da lei. Quem está no cargo hoje: a lista de deputados "
              "do site da ALRS.",
              "Partido: o da candidatura de 2026 no TSE. Quem não é candidato em 2026 aparece sem partido."],
    "fontes": {"verba": f"{SITE}/parlamentares/gastos", "folha": f"{SITE}/pessoal/remuneracao-servidores-parlamentares"},
}


def _pedir(metodo, caminho, **kw):
    verificar_prazo()
    for tentativa in range(3):
        try:
            r = _sessao().request(metodo, SITE + caminho, timeout=90, **kw)
            r.raise_for_status()
            dormir(1)
            return r
        except TempoEsgotado:
            raise
        except Exception:
            if tentativa == 2:
                raise
            dormir(15)


_CAMPOS_FOLHA = {"bruta": "remuneracaoTotalBruta", "indenizatorias": "parcelasIndenizatorias", "abono": "abonoPermanencia",
                 "ferias": "tercoFerias", "decimo": "gratificacaoNatalina"}


def linha_da_folha(servidores, am, i, n):
    """As linhas de um número funcional no mês -> uma linha, com a soma de cada campo (descontos e líquido não são lidos).
    O mês pode ter mais de uma linha: o suplente exonerado e nomeado de novo no mesmo mês (Dimas Costa em 02/2026: EXONERADO
    R$ 2.483,72 e Deputado Estadual R$ 29.804,67); o cargo é o da linha que não é EXONERADO (até 19/12/2026, só a primeira
    linha era lida)."""
    ls = [s for s in servidores or [] if s]
    if not ls:
        return None
    v = lambda s, k: num((s.get(k) or "0").replace("R$", "").replace("-", "").strip() or "0")
    cargos = [s.get("cargoFuncao", "") for s in ls]
    cargo = next((c for c in cargos if "EXONERAD" not in normalizar_nome(c)), cargos[0])
    return {"ano": am // 100, "mes": am % 100, "id_funcional": i, "nome": n, "cargo": cargo,
            **{campo: round(sum(v(s, k) for s in ls), 2) for campo, k in _CAMPOS_FOLHA.items()}}


def folha_do_mes(am, n, i):
    j = _pedir("POST", "/ajax-remuneracaoModal", data={"idFuncional": i, "ano": am // 100, "mes": am % 100, "situacao": "ativo"}).json()
    return linha_da_folha(j.get("servidores") if isinstance(j, dict) else None, am, i, n)


def _meses():
    h = time.localtime()
    return [a * 100 + m for a in range(INICIO // 100, h.tm_year + 1) for m in range(1, 13) if INICIO <= a * 100 + m < h.tm_year * 100 + h.tm_mon]


def _nome_gabinete(t):
    return re.sub(r"\s+\d{2}$", "", re.sub(r"^Gabinete\s+(?:da\s+|do\s+)?Dep(?:utad[oa])?\.?\s*", "", " ".join(t.split()), flags=re.I)).strip()


ITEM = re.compile(r"([A-Za-zÀ-ú][^:]*?):\s*-\s*R\$\s*([\d.]+,\d{2})\s*-\s*R\$\s*[\d.]+,\d{2}")


def _gastos(t):
    texto = " ".join(H.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style).*?</\1>", " ", t, flags=re.S))).split())
    i, f = texto.find("4- Despesas do Mês"), texto.find("5- Outros Créditos")
    if i < 0:
        return None
    seg = texto[i:f if f > i else None]
    j = seg.find(" Total ")
    seg = seg[j + 7:] if j >= 0 else seg
    return [(r.strip(), num(v)) for r, v in ITEM.findall(seg) if r.strip() != "Total"]


def _tse(nome, tse):
    """Candidato de 2022 pelo nome parlamentar; o site tira o apóstrofo ("Kaká dÁvila" é "KAKÁ D'ÁVILA" no TSE)."""
    return comum.achar(nome, tse) or comum.achar(re.sub(r"\b([dD])([AÁEÉIÍOÓUÚ])", r"\1 \2", nome), tse) or {}


LISTA = "https://ww4.al.rs.gov.br:5000/listarDestaqueDeputados"  # o que a página https://ww4.al.rs.gov.br/deputados usa

# Presenças em Plenário (/parlamentares/presencas-plenario): por deputado e mês, quantas sessões do plenário em cada
# situação (presença, licenças, faltas). Quem estava no cargo em parte do mês aparece com menos sessões; quem não estava,
# não aparece. Não traz o dia de cada sessão.
PRESENCAS = "/parlamentares/presencas-plenario/pesquisa"
SITUACOES = ["presenca", "licencaSaude", "licencaSaudeFamilia", "licencaViagemExterior", "licencaMissaoOficial", "licencaPaterno",
             "licencaMaterno", "licencaMissaoDiplom", "licencaCasamento", "licencaFalecFamilia", "licencaInteresseParticular",
             "faltaJustificada", "faltaNaoJustificada"]


def _presencas_do_mes(am):
    """[{ano, mes, codigo, nome, <situação>: sessões, ...}] de um mês; lista vazia se o mês não teve sessão."""
    import json
    t = _pedir("GET", PRESENCAS, params={"solicitante": "", "ano": am // 100, "mes": am % 100}).text
    if "presencas-plenario" not in t:
        raise ValueError("a página das presenças mudou")
    saida = []
    for bruto in re.findall(r"data-item='([^']*)'", t):
        x = json.loads(H.unescape(bruto))
        if int(x.get("mesNumerico") or 0) != am % 100 or int(x.get("ano") or 0) != am // 100:
            raise ValueError(f"a página das presenças de {am} trouxe outro mês")
        saida.append({"ano": am // 100, "mes": am % 100, "codigo": int(x["codProponente"]), "nome": " ".join(str(x["nomeProponente"]).split()),
                      **{k: int(x.get(k) or 0) for k in SITUACOES}})
    return saida


CARGOS_FOLHA = "DEPUTAD|PRESIDENTE|EXONERADO"
NOTAS_PLENARIO = [
    "Quem estava no cargo em cada mês: quem aparece nas Presenças em Plenário da ALRS naquele mês (presente, com falta ou "
    "licença em alguma sessão). O titular licenciado (para ser secretário de Estado, por exemplo) não aparece, e o suplente "
    "aparece enquanto ocupa a cadeira. Nos meses sem sessão (o recesso de janeiro), fica quem estava no mês anterior. A "
    "folha da ALRS continua pagando o titular licenciado: o salário pago fica na página, também nos meses fora do cargo. "
    "O mês em que a folha pagou o equivalente a até 2 dias (o suplente que ficou uma sessão) entra no total recebido, mas não na média "
    "por mês. Quem está no cargo hoje: a lista de deputados do site da ALRS."]


def meses_pelas_presencas(tse, gab, ultimo_dado, pessoas, motivo=None):
    """{código da pessoa: {AAAAMM no cargo}} pelas Presenças em Plenário (presencas.csv), ou None sem o arquivo ou com
    nome que não se acha (o motivo vai para a lista `motivo`; a montagem fica com os meses da folha, e a gravação, com a
    parte anterior do RS em assembleias.json: vereadores.comum.trava_cadeiras).
    - mês com sessão: no cargo quem aparece na lista do mês, em qualquer situação (presença, licença, falta);
    - mês sem sessão (o recesso de janeiro, e os meses depois da última lista lida até o último mês da folha): quem estava
      no último mês com sessão antes dele; antes da primeira lista (jan/2025), quem estava na primeira.
    A pessoa se acha pelo número do gabinete (codProponente, o mesmo da lista de cotas) e, sem gabinete na lista de cotas,
    pelo nome no TSE; precisa ser uma das `pessoas` (os códigos de quem está na lista de cotas ou na folha)."""
    motivo = [] if motivo is None else motivo
    arq = PASTA / "presencas.csv"
    if not arq.exists():
        motivo.append("sem o arquivo das Presenças em Plenário (presencas.csv)")
        return None
    pre = pd.read_csv(arq)
    pre["am"] = pre.ano * 100 + pre.mes
    pre = pre[pre.am <= ultimo_dado]
    com_sessao = sorted(set(pre[pre.codigo >= 0].am))
    if len(com_sessao) < 6:
        motivo.append(f"Presenças em Plenário com só {len(com_sessao)} meses com sessão")
        return None
    codigo = lambda n: comum.codigo_de(n, _tse(n, tse))
    por_gab = {int(c): codigo(n) for c, n in zip(gab.codigo, gab.nome)}
    presentes, sem_par = {}, set()
    for r in pre[pre.codigo >= 0].itertuples():
        c = por_gab.get(int(r.codigo)) or codigo(r.nome)
        if c not in pessoas:
            sem_par.add(r.nome)
            continue
        presentes.setdefault(c, set()).add(int(r.am))
    if sem_par:
        motivo.append(f"nas Presenças em Plenário e sem deputado identificado: {', '.join(sorted(sem_par))}")
        log(f"  ALRS: {motivo[-1]}; fica a parte anterior do RS")
        return None
    todos = []
    x = INICIO
    while x <= ultimo_dado:
        todos.append(x)
        x = vc.mes_seguinte(x)
    saida = {}
    for c, ms in presentes.items():
        no_cargo = set()
        for am in todos:
            if am in com_sessao:
                ok = am in ms
            else:
                antes = [m for m in com_sessao if m < am]
                ok = (antes[-1] if antes else com_sessao[0]) in ms
            if ok:
                no_cargo.add(am)
        saida[c] = no_cargo
    log(f"  ALRS: no cargo pelas presenças em plenário ({len(com_sessao)} meses com sessão, {len(saida)} deputados)")
    return saida


def presencas(meses):
    """Lê as presenças dos meses que faltam em presencas.csv (o histórico de uma vez; depois, só o mês novo). Um mês lido
    antes do dia 10 do mês seguinte é lido de novo uma vez (a ALRS pode lançar as últimas sessões depois). Mês sem sessão
    fica guardado com uma linha sem deputado, para não ser pedido de novo."""
    arq = PASTA / "presencas.csv"
    pre = pd.read_csv(arq, dtype={"lido": str}) if arq.exists() else pd.DataFrame(columns=["ano", "mes", "codigo", "nome", *SITUACOES, "lido"])
    hoje = time.strftime("%Y-%m-%d")
    lido = {(int(a), int(m)): str(l) for a, m, l in zip(pre.ano, pre.mes, pre.lido)}

    def completo(am):
        a, m = (am // 100, am % 100 + 1) if am % 100 < 12 else (am // 100 + 1, 1)
        return lido.get((am // 100, am % 100), "") >= f"{a}-{m:02d}-10"
    pedir = [am for am in meses if not completo(am)]
    novos = []
    try:
        for am in pedir:
            linhas = _presencas_do_mes(am) or [{"ano": am // 100, "mes": am % 100, "codigo": -1, "nome": "", **{k: 0 for k in SITUACOES}}]
            novos += [dict(x, lido=hoje) for x in linhas]
    finally:
        if novos:
            n = pd.DataFrame(novos)
            chave = set(zip(n.ano, n.mes))
            pre = pd.concat([pre[[k not in chave for k in zip(pre.ano, pre.mes)]], n])
            gravar_csv(pre.sort_values(["ano", "mes", "nome"]), arq)
        log(f"  ALRS: presenças em plenário de {len({(x['ano'], x['mes']) for x in novos})} de {len(pedir)} meses lidas agora")


def _em_exercicio():
    """Nomes da lista de deputados do site da ALRS (quem está em exercício hoje)."""
    verificar_prazo()
    d = _sessao().get(LISTA, timeout=60).json()
    lista = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), [])
    return [x.get("nomeDeputado", "") for x in lista]


def coletar():
    PASTA.mkdir(parents=True, exist_ok=True)
    try:  # de fora do Brasil o portal não responde: desiste logo (o site usa o que já está gravado)
        _sessao().get(SITE + "/ajax-gastosParlamentaresListarMes?ano=2025", timeout=20).raise_for_status()
    except Exception as e:  # noqa: BLE001
        log(f"  ALRS: o portal não abriu ({type(e).__name__}); fica o que já estava gravado (este robô roda no Brasil)")
        return
    try:
        comum.gravar_em_exercicio(PASTA, _em_exercicio(), CFG["vagas"], "https://ww4.al.rs.gov.br/deputados")
    except TempoEsgotado:
        raise
    except Exception as e:  # noqa: BLE001 — sem a lista, fica a que já estava gravada
        log(f"  ALRS: a lista de deputados não abriu ({type(e).__name__}); fica a já gravada")
    meses = _meses()
    try:  # quem estava no cargo em cada mês (ver montar); sem elas, ficam os meses da folha
        presencas(meses)
    except TempoEsgotado:
        raise
    except Exception as e:  # noqa: BLE001
        log(f"  ALRS: as presenças em plenário não abriram ({type(e).__name__}: {e}); fica o que já estava gravado")
    arq_g, arq_v, arq_f, arq_id = PASTA / "gabinetes.csv", PASTA / "cota_rubricas.csv", PASTA / "folha_deputados.csv", PASTA / "funcionais.csv"
    gab = pd.read_csv(arq_g) if arq_g.exists() else pd.DataFrame(columns=["ano", "mes", "codigo", "nome"])
    cot = pd.read_csv(arq_v) if arq_v.exists() else pd.DataFrame(columns=["ano", "mes", "codigo", "rubrica", "valor"])
    fol = pd.read_csv(arq_f, dtype={"id_funcional": str}) if arq_f.exists() else pd.DataFrame(columns=["ano", "mes", "id_funcional"])
    ids = pd.read_csv(arq_id, dtype={"id_funcional": str}).fillna("") if arq_id.exists() else pd.DataFrame(columns=["nome", "nome_busca", "id_funcional", "cargo"])
    ids["id_funcional"] = ids.id_funcional.astype(str).str.replace(r"\.0$", "", regex=True)
    # os dois últimos meses são pedidos de novo, mas só uma vez por dia (a coleta em partes não repete o que acabou de pedir)
    velho = dado_velho
    rev_g, rev_v, rev_f = velho(arq_g), velho(arq_v), velho(arq_f)
    if True:
        # 1. gabinetes de cada mês
        feitos = set(zip(gab.ano, gab.mes))
        for am in meses:
            if (am // 100, am % 100) in feitos and (am < meses[-2] or not rev_g):
                continue
            lista = _pedir("GET", f"/ajax-gastosParlamentaresListarGabinete?ano={am // 100}&mes={am % 100}").json().get("lista") or []
            novos = [{"ano": am // 100, "mes": am % 100, "codigo": int(x["codProponente"]), "nome": _nome_gabinete(x["nomeCota"])}
                     for x in lista if re.match(r"Gabinete\s+(da\s+|do\s+)?Dep", x["nomeCota"], flags=re.I)]
            if novos:
                gab = pd.concat([gab[~((gab.ano == am // 100) & (gab.mes == am % 100))], pd.DataFrame(novos)])
        gravar_csv(gab.sort_values(["ano", "mes", "nome"]), arq_g)
        # 2. cota de cada gabinete e mês
        feitos = set(zip(cot.ano, cot.mes, cot.codigo))
        pedir = [(int(a), int(m), int(c)) for a, m, c in zip(gab.ano, gab.mes, gab.codigo)
                 if (a, m, c) not in feitos or (a * 100 + m >= meses[-2] and rev_v)]

        def cota(item):
            a, m, c = item
            linhas = _gastos(_pedir("GET", "/parlamentares/gastos/pesquisa", params={"ano": a, "mes": m, "solicitante": c}).text)
            if linhas is None:  # página sem o quadro de despesas: guarda o mês vazio para não pedir de novo
                return [{"ano": a, "mes": m, "codigo": c, "rubrica": "", "valor": 0.0}]
            return [{"ano": a, "mes": m, "codigo": c, "rubrica": r, "valor": v} for r, v in linhas] or [{"ano": a, "mes": m, "codigo": c, "rubrica": "", "valor": 0.0}]
        res = []
        try:
            with ThreadPoolExecutor(SIMULTANEOS) as ex:
                for r in ex.map(cota, pedir):
                    res.append(r)
        finally:
            novos = pd.DataFrame([x for r in res for x in r])
            if len(novos):
                chave = set(zip(novos.ano, novos.mes, novos.codigo))
                cot = pd.concat([cot[[k not in chave for k in zip(cot.ano, cot.mes, cot.codigo)]], novos])
                gravar_csv(cot.sort_values(["ano", "mes", "codigo", "rubrica"]), arq_v)
            log(f"  ALRS: cotas de {len(res)} de {len(pedir)} gabinetes e meses pedidas agora")
        # 3. número funcional de cada deputado (busca pelo nome completo do TSE) e a folha de cada mês
        tse = comum.tse_2022(UF)
        nomes = sorted(set(gab.nome))
        # eleitos que nunca aparecem na lista de cotas (em 2025-2026, dez deputados, vários deles secretários de Estado em
        # parte do período): procurados na folha pelo nome do TSE, em todos os meses
        achados_tse = {(_tse(n, tse) or {}).get("sq") for n in nomes}
        extras = {vc.titulo(v["urna"]): v for v in tse.values() if v["eleito"] == "eleito" and v["sq"] not in achados_tse}
        nomes += sorted(extras)
        conhecidos = set(ids[ids.id_funcional.astype(str) != ""].nome)
        meses_de_gab = {n: sorted(set(g.ano * 100 + g.mes)) for n, g in gab.groupby("nome")}
        try:
            for n in nomes:
                if n in conhecidos:
                    continue
                ids = ids[ids.nome != n]
                t = extras.get(n) or _tse(n, tse)
                escolhido, cargo, busca = "", "", ""
                # a busca pede o nome completo exato, sem acento ("ADAO PRETTO FILHO"), num mês em que a pessoa está na folha
                ms = [m for m in meses_de_gab.get(n, []) if m <= meses[-2]] or [meses[-2]]
                tentar_meses = list(dict.fromkeys([ms[-1], ms[0], ms[len(ms) // 2]]))
                sem_titulo = " ".join(w for w in re.sub(r"[^A-Z ]", " ", normalizar_nome(n)).split() if w not in ("PROF", "PROFESSOR", "PROFESSORA", "DR", "DRA", "DELEGADO", "DELEGADA", "CAPITAO"))
                for busca, ult in ((b, m) for m in tentar_meses for b in dict.fromkeys([normalizar_nome(t.get("nome") or ""), normalizar_nome(n), sem_titulo]) if b):
                    r = _pedir("GET", "/pessoal/remuneracao-servidores-parlamentares/pesquisa",
                               params={"ano": ult // 100, "mes": ult % 100, "status": "ativo", "nome": busca})
                    achados = re.findall(r'data-idfuncional="(\d+)"', r.text)
                    for idf in achados[:5]:
                        j = _pedir("POST", "/ajax-remuneracaoModal", data={"idFuncional": idf, "ano": ult // 100, "mes": ult % 100, "situacao": "ativo"}).json()
                        cargos = [s_.get("cargoFuncao", "") for s_ in ((j.get("servidores") or []) if isinstance(j, dict) else []) if s_]
                        cargo = next((c for c in cargos if "DEPUTAD" in normalizar_nome(c)), "")
                        if cargo:
                            escolhido = idf
                            break
                    if escolhido:
                        break
                ids = pd.concat([ids, pd.DataFrame([{"nome": n, "nome_busca": busca, "id_funcional": escolhido, "cargo": cargo}])])
        finally:
            gravar_csv(ids, arq_id)
        feitos = set(zip(fol.ano, fol.mes, fol.id_funcional.astype(str)))
        quem = [(n, str(i)) for n, i in zip(ids.nome, ids.id_funcional) if str(i)]
        meses_de = {n: sorted(set(g.ano * 100 + g.mes)) for n, g in gab.groupby("nome")}
        for n in extras:
            meses_de[n] = [m for m in meses if m <= meses[-2]]
        pedir = [(am, n, i) for n, i in quem for am in meses_de.get(n, []) if (am // 100, am % 100, i) not in feitos or (am >= meses[-2] and rev_f)]

        res = []
        try:
            with ThreadPoolExecutor(SIMULTANEOS) as ex:
                for r in ex.map(lambda item: folha_do_mes(*item), pedir):
                    res.append(r)
        finally:
            novos = pd.DataFrame([r for r in res if r])
            if len(novos):
                chave = set(zip(novos.ano, novos.mes, novos.id_funcional.astype(str)))
                fol = pd.concat([fol[[k not in chave for k in zip(fol.ano, fol.mes, fol.id_funcional.astype(str))]], novos])
                gravar_csv(fol.sort_values(["ano", "mes", "nome"]), arq_f)
            log(f"  ALRS: folha de {len(res)} de {len(pedir)} deputados e meses pedida agora")


_TIPOS = [(r"VE[IÍ]CULO PARTICULAR", "Uso de carro próprio (indenização)"), (r"LOCA[CÇ][AÃ]O DE VE[IÍ]C|VE[IÍ]CULO", "Aluguel de carros"),
          (r"COMBUST", "Combustível"), (r"TELEF", "Telefone e internet"), (r"IMPRESS|GR[AÁ]FIC", "Material gráfico (arte e impressão)"),
          (r"EXPEDIENTE|MATERIA", "Material de escritório"), (r"CORREIO|POSTA", "Correios"), (r"DI[AÁ]RIA|HOSPEDA", "Hospedagem e diárias"),
          (r"PASSAGE|A[EÉ]RE", "Passagens"), (r"DIVULGA|PUBLICIDADE|M[IÍ]DIA", "Divulgação do mandato")]


def _tipo(rubrica):
    u = normalizar_nome(rubrica)
    for rx, nome in _TIPOS:
        if re.search(rx, u):
            return nome
    return vc.tipo_curto(rubrica)


def montar(tipos):
    arq_g = PASTA / "gabinetes.csv"
    if not arq_g.exists():
        return None
    gab = pd.read_csv(arq_g)
    cot = pd.read_csv(PASTA / "cota_rubricas.csv").fillna({"rubrica": ""}) if (PASTA / "cota_rubricas.csv").exists() else pd.DataFrame(columns=["ano", "mes", "codigo", "rubrica", "valor"])
    fol = pd.read_csv(PASTA / "folha_deputados.csv", dtype={"id_funcional": str}) if (PASTA / "folha_deputados.csv").exists() else pd.DataFrame(columns=["ano", "mes", "nome"])
    tse = comum.tse_2022(UF)
    partidos = comum.partido_2026(UF)
    ultimo = vc.ultimo_mes_fechado()
    gab["am"] = gab.ano * 100 + gab.mes
    # o deputado aparece na folha como "Deputado Estadual", "Presidente" (quem preside a ALRS) ou "EXONERADO" (o
    # pagamento do mês da saída do suplente); antes de 19/12/2026 só a primeira entrava
    fol = fol[fol.cargo.fillna("").map(normalizar_nome).str.contains(CARGOS_FOLHA)] if len(fol) else fol
    fol_meses = {n: sorted(set(g.ano * 100 + g.mes)) for n, g in fol.groupby("nome")} if len(fol) else {}
    # o mês a mês vai até o último mês com folha publicada (a lista de gabinetes e a cota saem antes)
    ultimo_dado = int((fol.ano * 100 + fol.mes).max()) if len(fol) else int(gab.am.max())
    gab = gab[gab.am <= ultimo_dado]
    ver, mandatos, cod_nome, cod_gab = [], [], {}, {}
    nomes = [n for n in sorted(set(gab.nome) | set(fol_meses))
             if len(gab[gab.nome == n]) or [m for m in fol_meses.get(n, []) if m <= ultimo_dado]]
    # None: sem as presenças, os meses da folha, e a parte anterior do RS fica no arquivo (motivo -> meta "_recusar")
    motivo = []
    pelo_plenario = meses_pelas_presencas(tse, gab, ultimo_dado, {comum.codigo_de(n, _tse(n, tse)) for n in nomes}, motivo)
    for nome in sorted(set(gab.nome) | set(fol_meses)):  # também quem está na folha e nunca aparece na lista de cotas
        g = gab[gab.nome == nome]
        if not len(g) and not [m for m in fol_meses.get(nome, []) if m <= ultimo_dado]:
            continue
        t = _tse(nome, tse)
        codigo = comum.codigo_de(nome, t)
        cod_nome[nome] = codigo
        for c in g.codigo.unique():
            cod_gab[int(c)] = codigo
        ver.append({"codigo": codigo, "nome": nome, "nome_civil": vc.titulo(t.get("nome") or nome),
                    "partido": partidos.get(normalizar_nome(t.get("nome") or ""), ""),
                    "genero": t.get("genero") or ("F" if feminino(nome) else "M"), "eleito": t.get("eleito", ""), "pagina": CFG["pagina"]})
        # no cargo: os meses na folha como deputado (o titular licenciado sai da folha, mas o gabinete continua na lista
        # de cotas); quem não aparece na busca da folha fica com os meses da lista de gabinetes
        meses_g = [m for m in fol_meses.get(nome, []) if m <= ultimo_dado] or sorted(set(g.am))
        if pelo_plenario is not None:  # os meses nas presenças em plenário (a folha paga também o licenciado)
            meses_p = sorted(pelo_plenario.get(codigo, ()))
            if meses_p:
                for i, f in vc.periodos_de_meses(meses_p, ultimo_dado):
                    mandatos.append({"codigo": codigo, "inicio": i, "fim": f})
            continue
        per = comum.periodos(meses_g, ultimo_dado, ultimo, folga=1)
        fim = max(meses_g)
        if fim < ultimo_dado:
            per = [(i, f or f"{fim // 100}-{fim % 100:02d}-28") for i, f in per]
        for i, f in per:
            mandatos.append({"codigo": codigo, "inicio": i, "fim": f})
    lista, atual = comum.ler_em_exercicio(PASTA), None  # quem está no cargo hoje; a folha diz desde quando
    if lista:
        atual = comum.casar_em_exercicio(lista, ver, UF)
        mandatos = comum.aplicar_hoje(mandatos, atual, ultimo_dado, folga=1)
    ganha, fora_da_media = [], {}
    for r in fol.itertuples():
        c = cod_nome.get(r.nome)
        if c is None:
            continue
        am = r.ano * 100 + r.mes
        if 0.5 <= r.bruta <= 2 * _subsidio(am) / 30 * 1.01:  # a folha pagou o equivalente a até 2 dias (o suplente de uma sessão só)
            fora_da_media.setdefault(c, set()).add(am)
        for cat, v in (("salario", r.bruta), ("auxilios", r.indenizatorias), ("outros_rendimentos", r.abono + r.ferias), ("decimo_terceiro", r.decimo)):
            if abs(v) >= 0.005:
                ganha.append({"ano": r.ano, "mes": r.mes, "codigo": c, "categoria": cat, "valor": round(v, 2)})
    d = cot[(cot.rubrica != "") & (cot.valor.abs() >= 0.005)]
    desp = pd.DataFrame({"ano": d.ano, "mes": d.mes, "codigo": d.codigo.map(cod_gab), "tipo": d.rubrica.map(_tipo), "fornecedor": "",
                         "cnpj_cpf": "", "valor": d.valor}).dropna(subset=["codigo"])
    # os meses em que a lista de gabinetes da cota mostra o gabinete de cada deputado: 9 titulares nunca aparecem nela (em
    # 12/2026), e os meses deles no cargo saem da média da verba como "não publicados" (verba_listada), e não R$ 0
    listada = {c: set() for c in cod_nome.values()}
    for c, am in zip(gab.codigo, gab.am):
        if int(c) in cod_gab:
            listada[cod_gab[int(c)]].add(int(am))
    cfg = dict(CFG, ultimo_mes=min(ultimo, ultimo_dado), fora_hoje=comum.fora_hoje(atual),
               lista_oficial=atual is not None, fora_da_media=fora_da_media,
               verba_listada={c: sorted(v) for c, v in listada.items()}, verba_listada_ate=int(gab.am.max()) if len(gab) else None)
    if pelo_plenario is not None:  # o salário da folha fica também nos meses de licença (não some, nem vira R$ 0)
        # sem historico_oficial: a lista é do mês, sem o dia de cada sessão, e o mês em que o titular sai e volta (ou o
        # suplente fica uma sessão) soma os dois na conta do mês (56 em 10/2025, 02, 03, 08 e 09/2026): fica o aviso da 7b
        cfg.update(manter_pagos=True, pago_em_licenca=True, notas=NOTAS_PLENARIO + CFG["notas"][1:])
    r = vc.montar(cfg, tipos, pd.DataFrame(ver), pd.DataFrame(mandatos), ganha=pd.DataFrame(ganha, columns=["ano", "mes", "codigo", "categoria", "valor"]), despesas=desp)
    if motivo and r:  # sem as presenças, os meses da folha trazem de volta o licenciado no cargo: fica a parte anterior
        r[0]["_recusar"] = "no cargo sem as Presenças em Plenário: " + "; ".join(motivo)
    return r


def _subsidio(am):
    v = 0
    for de, valor in CFG["subsidio"]:
        if am >= de:
            v = valor
    return v
