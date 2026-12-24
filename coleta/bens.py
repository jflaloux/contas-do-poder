"""Bens declarados à Justiça Eleitoral na candidatura, por quem está no cargo: Portal de Dados Abertos do TSE, licença
Creative Commons Atribuição (como as fotos das candidaturas).

Fontes: as declarações de bens das candidaturas (https://dadosabertos.tse.jus.br/dataset/candidatos-<ano>, arquivo
bem_candidato_<ano>.zip) cruzadas com o arquivo de candidatos do mesmo ano (consulta_cand_<ano>.zip) pelo SQ do
candidato. A candidatura é a do mandato que a pessoa exerce: 2022 (deputados federais e estaduais da legislatura 57,
senadores eleitos em 2022, governadores e vices até a posse de 06/01/2027), 2018 (senadores eleitos em 2018), 2024
(prefeitos, vices e vereadores das capitais e das cidades do interior que o site mostra pessoa por pessoa ou por cargo
com os nomes) e 2026 (decisão do Jean-François de 18/12/2026: governadores e vices desde a posse de 06/01/2027, pelo dia
de Brasília; deputados federais e senadores eleitos em 2026 quando os dados de cada casa já são da legislatura 58
(meta.legislatura de site/dados/dados.json, e não coleta/config.py); deputados estaduais pela legislatura dos dados de
cada Assembleia, com a troca de 01/02/2027 decidida pessoa a pessoa até os dados de fev/2027 chegarem: ver
_ano_assembleia e _na_troca). O reeleito mostra só a declaração do mandato que exerce: a de 2022 até a posse e a de
2026 depois, nunca as duas. Quem vira governador ou vice fica com a declaração só na página do governo. Só as eleições
ordinárias (nada de eleição suplementar) e, de 2026 em diante, só candidaturas eleitas ou suplentes.

Ligação com as pessoas do site: o mesmo critério das fotos do TSE (coleta/fotos_tse.py): o nome civil exatamente igual
ao de um único candidato do mesmo cargo e lugar (UF; na eleição municipal, também a cidade) ou, sem ele, o nome de urna
exatamente igual ao de um único candidato. Homônimo ou dúvida fica sem.

O que se guarda, por pessoa: o ano da declaração, o total, o número de itens e o total por tipo de bem (imóveis,
veículos, aplicações e depósitos, participações em empresas, outros), e o link da página do candidato no
DivulgaCandContas. Nunca a descrição de cada bem (endereços, contas, nomes de terceiros) nem o CPF: a coluna de CPF do
arquivo de candidatos não é lida. Saída: dados/bens/declaracoes.csv e dados/bens/resumo.json.

O site só mostra a partir de 26/10/2026 (regra eleitoral): exportar_site(), chamado pela etapa `site`, só grava
site/dados/bens.json e site/dados/bens-interior/<uf>.json a partir dessa data. Os do interior se gravam por cidade
(util.gravar_json_por_chave): a cidade que perde nomes só entra com a redução quando quem saiu não está mais no cargo
pela folha da própria fonte (_prova_fora_do_cargo); sem a prova, só ela fica com a parte anterior.

Troca já marcada (a posse dos governadores de 06/01/2027): na véspera dela (EL_DIAS), bens.json traz também o bloco "el":
{"de": dia, "p": {id: registro ou null}}. A partir do dia (em Brasília), o site usa o registro de "el.p" no lugar do de
"p" (o eleito e o reeleito, com a declaração de 2026) e null tira o bloco (quem sai, ou o reeleito sem a declaração de
2026 ligada). A rodada depois da posse já grava "p" assim, sem "el". Os arquivos do TSE da eleição de quem entra vão para o
cache (fora do Git) desde ADIANTAR dias antes: se o TSE não responder no dia da rodada da posse, já estão lá.

Fonte que não responde não derruba as outras pessoas: sem o mandato no Senado ou sem o arquivo do TSE de um ano, cada pessoa
fica com a linha que já tinha em declaracoes.csv para a mesma candidatura (_anteriores), nunca com a de outra, e quem não
tinha fica sem, com o motivo em resumo.json e no log.
"""
import csv
import io
import json
import zipfile
from collections import Counter, defaultdict
from datetime import date, timedelta

import requests

from .config import CACHE, DADOS, RAIZ
from .util import (ArquivoIndisponivel, SiteParado, arquivo_eleitoral, gravar_json, gravar_json_por_chave, gravar_linhas,
                   hoje_brasil, log, normalizar_nome, zip_abre)

TSE = "https://cdn.tse.jus.br/estatistica/sead/odsele"
C = CACHE / "bens"
SAIDA = DADOS / "bens"
SITE = RAIZ / "site" / "dados"
DESDE = date(2026, 10, 26)  # o site só mostra os bens declarados a partir desta data
PAGINA = "https://dadosabertos.tse.jus.br/dataset/candidatos-{ano}"
LICENCA = "CC BY (Creative Commons Atribuição)"
CREDITO = "Tribunal Superior Eleitoral, Portal de Dados Abertos (declarações de bens das candidaturas), licença CC BY"
# eleições ordinárias de cada ano (CD_ELEICAO nos arquivos do TSE) e o código da mesma eleição no DivulgaCandContas
ELEICOES = {2018: {"297", "298"}, 2022: {"546", "547"}, 2024: {"619", "620"}, 2026: {"6259", "6260"}}
# 2026: o código da eleição no DivulgaCandContas não é conhecido (o sistema responde 403 a robôs): sem o link da página
# do candidato; a fonte fica a página do conjunto de dados (meta.fontes)
DIVULGA = {2018: "2022802018", 2022: "2040602022", 2024: "2045202024"}
# de 2026 em diante, só as candidaturas eleitas ou suplentes (DS_SIT_TOT_TURNO): o arquivo traz também quem perdeu, e um
# deputado de antes que perdeu em 2026 não pode ganhar a declaração da candidatura que perdeu (a de 2026 não é a do
# mandato dele); no 2º turno, a linha do 1º diz "2º TURNO" e a do 2º, "ELEITO" ou "NÃO ELEITO"
SITUACOES = {2026: {"ELEITO", "ELEITO POR QP", "ELEITO POR MÉDIA", "SUPLENTE"}}
ELEITOS = {"ELEITO", "ELEITO POR QP", "ELEITO POR MÉDIA"}
# o dia em que começa o mandato dos governadores e vices eleitos em cada ano (EC 111/2021: 06/01 desde 2027) e o das
# Assembleias (1º de fevereiro)
POSSE_GOVERNADORES = {2022: "2023-01-01", 2026: "2027-01-06"}
POSSE_ASSEMBLEIAS = {2022: "2023-02-01", 2026: "2027-02-01"}
# a declaração de quem ainda não tomou posse só entra nos arquivos públicos (declaracoes.csv, no Git, e o bloco "el" de
# bens.json) na véspera da troca, no dia de Brasília, qualquer que seja o motivo da rodada: 05/01/2027, o dia da
# rodada semanal (decisão do Jean-François). Com 7 dias, a rodada de 29/12 que começasse depois da meia-noite (a de
# 15/12/2026 começou às 5h02 UTC do dia seguinte) já gravaria tudo uma semana antes. Só vale para governadores e vices:
# em fevereiro, os deputados e os senadores trocam pela legislatura dos dados (_ano_assembleia, meta.legislatura)
EL_DIAS = 1
# os zips do TSE da eleição de quem entra (até 04/01/2027, nenhuma rodada lia os de 2026) são baixados para o cache desde
# estes dias antes da troca, uma rodada antes da que os usa: em 22/12/2026, o TSE respondeu 403 ao GitHub, e um 403 em
# 05/01 deixaria os 54 eleitos sem a declaração na posse
ADIANTAR = 21


def ano_eleicao(legislatura):
    """O ano da eleição de uma legislatura do Congresso: a 57ª (2023–2027) foi eleita em 2022, a 58ª em 2026."""
    return 2022 + 4 * (int(legislatura) - 57)


def _ano_do_mandato(posses, de):
    """O ano da eleição do mandato em curso no dia `de` (AAAA-MM-DD): a última posse até esse dia."""
    anos = [a for a, d in posses.items() if d <= de]
    return max(anos) if anos else None
# a página do candidato: região (maiúsculas, sem acento), UF, código da eleição, SQ, ano e UE (a UF nas eleições gerais,
# o código TSE do município em 2024), formato conferido num navegador em 03/10/2026
LINK = "https://divulgacandcontas.tse.jus.br/divulga/#/candidato/{regiao}/{uf}/{eleicao}/{sq}/{ano}/{ue}"
REGIOES = {**{u: "NORTE" for u in ("AC", "AM", "AP", "PA", "RO", "RR", "TO")},
           **{u: "NORDESTE" for u in ("AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE")},
           **{u: "CENTROOESTE" for u in ("DF", "GO", "MS", "MT")},
           **{u: "SUDESTE" for u in ("ES", "MG", "RJ", "SP")},
           **{u: "SUL" for u in ("PR", "RS", "SC")}}
# tipo de bem (código da Receita Federal usado pelo TSE) -> grupo; o resto é "outros"
GRUPOS = ["imoveis", "veiculos", "aplicacoes", "participacoes", "outros"]
NOMES_GRUPOS = {"imoveis": "Imóveis", "veiculos": "Veículos", "aplicacoes": "Aplicações e depósitos",
                "participacoes": "Participações em empresas", "outros": "Outros bens e direitos"}
TIPO = {**{c: "imoveis" for c in (1, 2, 3, 11, 12, 13, 14, 15, 16, 17, 18, 19)},
        **{c: "veiculos" for c in (21, 22, 23)},
        **{c: "aplicacoes" for c in (41, 45, 46, 47, 49, 53, 54, 59, 61, 62, 63, 64, 69, 71, 72, 73, 74, 79, 97)},
        **{c: "participacoes" for c in (31, 32, 39)}}
# cargos do TSE: 3 governador, 4 vice, 5 senador, 6 dep. federal, 7 estadual, 8 distrital, 9 e 10 suplentes de senador,
# 11 prefeito, 12 vice-prefeito, 13 vereador
CARGOS = {"dep": {"6"}, "sen": {"5", "9", "10"}, "gov": {"3", "4"}, "est": {"7", "8"}, "pre": {"11", "12"}, "ver": {"13"}}


def _arquivo(tipo, ano):
    """O zip do TSE (consulta_cand ou bem_candidato), guardado no cache por 30 dias; se o TSE não responder, fica a cópia
    que passou do prazo (util.arquivo_eleitoral)."""
    return arquivo_eleitoral(f"{TSE}/{tipo}/{tipo}_{ano}.zip", C / f"{tipo}_{ano}.zip", 30, f"Bens declarados: {tipo}_{ano} do TSE",
                             timeout=900)


def _linhas(arq, prefixo, uf):
    with zipfile.ZipFile(arq) as z:
        nome = f"{prefixo}_{uf}.csv"
        if nome not in z.namelist():
            return
        with z.open(nome) as f:
            yield from csv.DictReader(io.TextIOWrapper(f, encoding="latin1"), delimiter=";")


_cand = {}
# (ano, uf) -> cargos em que nenhuma candidatura tem resultado no arquivo (todas com a situação "#NULO"): em 18/12/2026, os
# deputados federais e estaduais de PE no consulta_cand_2026 (conferir em janeiro de 2027); sem situação não se liga
# ninguém (nada de inventar a situação), e o motivo aparece em resumo.json
_sem_resultado = {}


def _candidatos(ano, uf):
    """{(ue normalizada, cargo): {"civil": {nome: [SQ]}, "urna": {nome: [SQ]}}} e {SQ: (SG_UE, NM_UE, CD_CARGO,
    {situações})}, das eleições ordinárias, com qualquer situação (o filtro é o de _casar). A coluna de CPF não é
    lida."""
    if (ano, uf) in _cand:
        return _cand[(ano, uf)]
    idx, info = defaultdict(lambda: {"civil": defaultdict(list), "urna": defaultdict(list)}), {}
    nulos, com_resultado = set(), set()
    for l in _linhas(_arquivo("consulta_cand", ano), f"consulta_cand_{ano}", uf):
        if l["CD_ELEICAO"] not in ELEICOES[ano]:
            continue
        if ano in SITUACOES:
            if l["DS_SIT_TOT_TURNO"] == "#NULO":
                nulos.add(l["CD_CARGO"])
            else:
                com_resultado.add(l["CD_CARGO"])
        sq = l["SQ_CANDIDATO"]
        ue = normalizar_nome(l["NM_UE"]) if ano == 2024 else uf
        grupo = idx[(ue, l["CD_CARGO"])]
        for chave, campo in (("civil", "NM_CANDIDATO"), ("urna", "NM_URNA_CANDIDATO")):
            lista = grupo[chave][normalizar_nome(l[campo])]
            if sq not in lista:
                lista.append(sq)
        # as situações de todas as linhas do SQ (no 2º turno, a do 1º diz "2º TURNO" e a do 2º, o resultado)
        sits = info[sq][3] if sq in info else set()
        info[sq] = (l["SG_UE"], l["NM_UE"], l["CD_CARGO"], sits | {l["DS_SIT_TOT_TURNO"]})
    _cand[(ano, uf)] = (idx, info)
    _sem_resultado[(ano, uf)] = nulos - com_resultado
    return idx, info


# Nome civil na candidatura do TSE de quem a base conhece por outro nome (conferido à mão em 07/10/2026: o único candidato
# do cargo e do Estado com este nome, no arquivo consulta_cand do TSE). Chave: o id da pessoa no site.
ALIAS_CIVIL = {
    "dep-198783": "EMANUEL PINHEIRO DA SILVA PRIMO TEIXEIRA",
    "dep-220664": "GUILHERME ARISTOTELES UCHOA CAVALCANTI PESSOA DE MELO JUNIOR",
    "dep-160517": "PAULO ROBERTO FOLETTO",
    "gov-ba-jeronimo-rodrigues": "JERONIMO RODRIGUES SOUZA",
    "gov-mg-mateus-simoes": "MATEUS SIMOES DE ALMEIDA",
}


_PADRAO = object()


def _casar(ano, uf, cargos, pessoa, cidade=None, situacoes=_PADRAO):
    """(SQ, motivo): o SQ do único candidato com o nome civil (ou, sem ele, o nome de urna; por último, o nome que o site
    usa contra os nomes civis do TSE) da pessoa, ou (None, por que não). Só as candidaturas com uma das `situacoes`
    (padrão: SITUACOES do ano; None = qualquer uma)."""
    idx, info = _candidatos(ano, uf)
    situacoes = SITUACOES.get(ano) if situacoes is _PADRAO else situacoes
    ue = normalizar_nome(cidade) if cidade else uf
    grupos = [idx[(ue, c)] for c in cargos if (ue, c) in idx]
    if set(cargos) & _sem_resultado.get((ano, uf), set()):
        return None, f"candidaturas de {ano} sem resultado no arquivo do TSE (situação #NULO)"
    if not grupos:
        return None, "cidade não achada no arquivo do TSE" if cidade else "cargo sem candidatos no arquivo"
    for chave, nome in (("civil", pessoa.get("nc")), ("urna", pessoa.get("n")), ("civil", pessoa.get("n"))):
        if not nome:
            continue
        sqs = sorted({sq for g in grupos for sq in g[chave].get(normalizar_nome(nome), [])
                      if situacoes is None or info[sq][3] & situacoes})
        if len(sqs) == 1:
            return sqs[0], None
        if len(sqs) > 1:
            return None, "homônimo (mais de um candidato com o mesmo nome)"
    return None, "nenhum candidato com o mesmo nome"


_bens = {}


def _declaracoes(ano, uf, sqs):
    """{SQ: {"itens", "total", grupos...}} dos SQs pedidos, das eleições ordinárias. A descrição de cada bem não é lida."""
    chave = (ano, uf)
    if chave not in _bens:
        por = {}
        for l in _linhas(_arquivo("bem_candidato", ano), f"bem_candidato_{ano}", uf):
            if l["CD_ELEICAO"] not in ELEICOES[ano]:
                continue
            d = por.setdefault(l["SQ_CANDIDATO"], {"itens": 0, "total": 0.0, **{g: 0.0 for g in GRUPOS}})
            v = float((l["VR_BEM_CANDIDATO"] or "0").replace(".", "").replace(",", ".")) if "," in (l["VR_BEM_CANDIDATO"] or "") \
                else float(l["VR_BEM_CANDIDATO"] or 0)
            g = TIPO.get(int(l["CD_TIPO_BEM_CANDIDATO"] or 0), "outros")
            d["itens"] += 1
            d["total"] += v
            d[g] += v
        _bens[chave] = por
    return {sq: _bens[chave].get(sq) for sq in sqs}


def _slug(nome):
    from .governadores import _slug as slug
    return slug(nome)


def _anteriores(saida):
    """{chave: [linha]} de declaracoes.csv como está em `saida` (a rodada anterior): o que fica quando a fonte não
    responde."""
    antes = defaultdict(list)
    try:
        with open(saida / "declaracoes.csv", encoding="utf-8", newline="") as f:
            for l in csv.DictReader(f):
                antes[l["chave"]].append(l)
    except OSError:
        pass
    return antes


def _mandato_senador(cod, legislatura=None, antes=()):
    """(ano da eleição, cargos no TSE) do mandato atual do senador, pelos mandatos do Senado (dados/cache/senado): se a
    legislatura dos dados (`legislatura`; sem ela, a de coleta/config.py) é a 1ª do mandato, eleito no ano dela (2022
    na 57ª, 2026 na 58ª); se é a 2ª, quatro anos antes; titular = cargo 5, 1º suplente = 9, 2º suplente = 10. Sem o
    mandato, (None, ...): fica sem. Se o Senado não responde (e o mandato não está no cache), vale a candidatura que já
    estava ligada (`antes`: as linhas do senador em declaracoes.csv), se for de uma das duas eleições desta legislatura; até
    12/2026, um senador sem resposta derrubava a coleta dos bens de todo mundo."""
    from .config import LEGISLATURA as LEG_CONFIG
    from .senado import C as CS, _como_lista
    LEGISLATURA = legislatura or LEG_CONFIG
    arq = CS / "mandatos" / f"{cod}.json"
    if not arq.exists():
        from .senado import _exercicios
        try:
            _exercicios(cod)
        except (requests.RequestException, SiteParado) as e:
            anos = {ano_eleicao(LEGISLATURA), ano_eleicao(LEGISLATURA) - 4}
            for l in antes:
                if int(l["ano"]) in anos:
                    log(f"  Bens declarados: o mandato do senador {cod} não abriu ({e}); fica a candidatura de {l['ano']}, já ligada")
                    return int(l["ano"]), {l["cargo_tse"]}
            log(f"  Bens declarados: o mandato do senador {cod} não abriu ({e}); fica sem")
            return None, set()
    try:
        d = json.loads(arq.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, set()
    for m in _como_lista(d.get("MandatoParlamentar", {}).get("Parlamentar", {}).get("Mandatos", {}).get("Mandato")):
        leg1 = str((m.get("PrimeiraLegislaturaDoMandato") or {}).get("NumeroLegislatura"))
        leg2 = str((m.get("SegundaLegislaturaDoMandato") or {}).get("NumeroLegislatura"))
        if str(LEGISLATURA) not in (leg1, leg2):
            continue
        part = (m.get("DescricaoParticipacao") or "").lower()
        cargos = {"9"} if part.startswith("1") else {"10"} if part.startswith("2") else {"5"}
        return ano_eleicao(LEGISLATURA) - (0 if leg1 == str(LEGISLATURA) else 4), cargos
    return None, set()


def _governadores(curado, hoje):
    """[(chave, uf, ano, {n, nc}, de, ate)] dos governadores e vices (e governadores em exercício) no cargo no dia `hoje`
    (date, em Brasília) e de quem entra numa troca já marcada nos próximos EL_DIAS dias (com "de"), pelo arquivo curado e
    pela data, como coleta/governadores.py. O ano é o da eleição do mandato da linha: quem assumiu no meio do mandato (o
    vice que virou governador) é da eleição de 2022; a linha do reeleito que começa na posse é da de 2026. "ate": o fim
    já marcado da linha (o reeleito tem duas linhas: a de 2022 até a posse e a de 2026 desde ela)."""
    from .governadores import _ordem, no_cargo
    dia = hoje.isoformat()
    # quem entra só na véspera da troca (EL_DIAS): antes disso, nada de 2026 de quem ainda não está no cargo, nem
    # em dados/bens/declaracoes.csv (que vai para o Git)
    ate_quando = (hoje + timedelta(days=EL_DIAS)).isoformat()
    saida = []
    for e in curado:
        for o in sorted(e["ocupantes"], key=_ordem):
            if o["cargo"] not in ("gov", "vice", "exercicio") or not (no_cargo(o, dia) or dia < o["de"] <= ate_quando):
                continue
            chave = f"gov-{e['uf'].lower()}-{_slug(o['nome'])}"
            # o nome civil vem do arquivo curado ("civil" ou o nome na folha do Estado, "folha_nome")
            pessoa = {"n": o["nome"], "nc": o.get("civil") or o.get("folha_nome")}
            saida.append((chave, e["uf"], _ano_do_mandato(POSSE_GOVERNADORES, o["de"]), pessoa,
                          o["de"] if o["de"] > dia else "", o.get("ate") or "", _outras_paginas(e["uf"], o)))
    return saida


def _outras_paginas(uf, o):
    """As outras páginas da mesma pessoa no site (senador, deputado, vice-prefeito...), pelo mesmo critério que liga as
    páginas em governadores.json ("rel": o mesmo nome no mesmo estado, sem CPF)."""
    from .governadores import _relacionados
    return [x for x in _relacionados(uf, o) if not x.startswith("gov-")]


def _ano_assembleia(meta_uf, hoje):
    """O ano da eleição dos deputados estaduais de um estado: o da legislatura mais recente que já começou
    (POSSE_ASSEMBLEIAS), quando o site já tem dados dela (o último mês do estado em assembleias.json desde o mês da
    posse). Na troca (a legislatura nova começou e os dados ainda não chegaram): ("troca", ano novo, ano anterior), e a
    decisão é pessoa a pessoa (_na_troca), porque a lista de quem está no cargo pode já ser a nova (no RJ, a página da
    Alerj é lida a cada rodada, e o eleito novo entra antes de ter dados) ou ainda a antiga (quem perdeu continua na
    lista até a Assembleia publicar a de fevereiro). Nunca só pela data."""
    dia, um = hoje.isoformat(), int((meta_uf or {}).get("ultimo_mes") or 0)
    anos = sorted(POSSE_ASSEMBLEIAS)
    a = ([x for x in anos if POSSE_ASSEMBLEIAS[x] <= dia] or anos[:1])[-1]
    d = POSSE_ASSEMBLEIAS[a]
    if a == anos[0] or um >= int(d[:4] + d[5:7]):
        return a
    return ("troca", a, anos[anos.index(a) - 1])


def _na_troca(uf, cargos, pessoa, novo, anterior):
    """(ano, SQ, motivo) de um deputado estadual no cargo durante a troca de legislatura (_ano_assembleia):
    - eleito em `novo` (titular): a declaração de `novo` (exerce o mandato novo, reeleito ou não);
    - suplente em `novo`: nada até os dados da legislatura nova (pode ser quem perdeu e ainda está na lista antiga, ou o
      suplente que já assumiu na nova, e a declaração de `anterior` seria a de outra candidatura);
    - sem candidatura eleita ou suplente em `novo` (não concorreu, ou perdeu): está na lista antiga, com a declaração de
      `anterior`. Homônimo ou cargo sem resultado no arquivo de `novo`: nada (sem deduzir)."""
    sq, motivo = _casar(novo, uf, cargos, pessoa, situacoes=None)
    if sq:
        sits = _candidatos(novo, uf)[1][sq][3]
        if sits & ELEITOS:
            return novo, sq, None
        if "SUPLENTE" in sits:
            return None, None, f"suplente em {novo}, na troca de legislatura (até os dados da legislatura nova)"
    elif not motivo.startswith("nenhum candidato"):
        return None, None, f"{motivo}, na troca de legislatura"
    sq, motivo = _casar(anterior, uf, cargos, pessoa)
    return (anterior if sq else None), sq, motivo


SEM_SENADO = "sem o mandato no Senado para saber o ano da eleição"


def _pessoas(hoje=None, curado=None, antes=None):
    """([(grupo, chave, uf, cidade ou None, ano(s), cargos, {n, nc}, de, ate)] de quem está no cargo, pelos arquivos do
    site (e, nos governadores, pelo arquivo curado e pela data), e as outras páginas dos governadores e vices: {"hoje":
    ids das outras páginas de quem está no cargo hoje, "troca": {id: dia} das de quem entra numa troca já marcada}.
    "de" e "ate": só nos governadores, a troca já marcada. `antes`: as linhas da rodada anterior (_anteriores)."""
    hoje = hoje or hoje_brasil()
    from .config import LEGISLATURA
    ler = lambda n: json.loads((SITE / n).read_text(encoding="utf-8")) if (SITE / n).exists() else {}
    cidades = {str(m[0]): m[1] for m in ler("municipios.json").get("m", [])}
    saida = []
    dados = ler("dados.json")
    # a legislatura dos dados de cada casa (meta.legislatura, gravada pela etapa site), e não a de config.py, que muda
    # antes de os dados da Câmara e do Senado da legislatura nova chegarem (e a etapa bens roda antes da etapa site)
    leg = (dados.get("meta") or {}).get("legislatura") or {}
    for p in dados.get("p", []):
        if p.get("x") not in (1, "1"):
            continue
        if p["k"] == "d":
            saida.append(("deputados federais", p["id"], p["uf"], None, (ano_eleicao(leg.get("d") or LEGISLATURA),),
                          CARGOS["dep"], p, "", ""))
        elif p["k"] == "s":
            ano, cargos = _mandato_senador(p["id"].split("-", 1)[1], leg.get("s"), (antes or {}).get(p["id"], ()))
            saida.append(("senadores", p["id"], p["uf"], None, (ano,) if ano else (), cargos, p, "", ""))
    if curado is None:
        curado = json.loads((DADOS / "governadores" / "governadores.json").read_text(encoding="utf-8"))
    outras = {"hoje": set(), "troca": {}}
    for chave, uf, ano, p, de, ate, rel in _governadores(curado, hoje):
        saida.append(("governadores e vices", chave, uf, None, (ano,) if ano else (), CARGOS["gov"], p, de, ate))
        for x in rel:
            if de:
                outras["troca"][x] = de
            else:
                outras["hoje"].add(x)
    ass = ler("assembleias.json")
    estados = (ass.get("meta") or {}).get("estados") or {}
    for p in ass.get("p", []):
        if p.get("x") in (1, "1"):
            saida.append(("deputados estaduais", p["id"], p["uf"], None, (_ano_assembleia(estados.get(p["uf"]), hoje),),
                          CARGOS["est"], p, "", ""))
    for p in ler("camaras.json").get("p", []):
        if p.get("x") in (1, "1"):
            saida.append(("vereadores das capitais", p["id"], p["uf"], cidades.get(str(p["cid"])), (2024,), CARGOS["ver"], p, "", ""))
    for p in ler("prefeituras.json").get("p", []):
        if p.get("tp") in ("pr", "vp") and p.get("x") in (1, "1"):
            saida.append(("prefeitos e vices das capitais", p["id"], p["uf"], cidades.get(str(p["cid"])), (2024,), CARGOS["pre"], p, "", ""))
    # interior: a chave é "<código IBGE>|<nome como no arquivo do site>"
    for pasta, blocos in (("interior", {"v": "ver", "pf": "pre", "vp": "pre"}), ("interior-cargo", {"c": "ver", "pf": "pre", "vp": "pre"})):
        for arq in sorted((SITE / pasta).glob("*.json")) if (SITE / pasta).exists() else []:
            d = ler(f"{pasta}/{arq.name}")
            uf = d.get("meta", {}).get("uf") or arq.stem.upper()
            for cid, m in d.get("m", {}).items():
                for bloco, cargo in blocos.items():
                    lista = m.get(bloco)
                    if isinstance(lista, dict):  # valor por cargo: os nomes do último mês em "ps"
                        lista = [{**x, "x": 1} for x in lista.get("ps") or []]
                    for p in lista or []:
                        if p.get("x") in (1, "1") and (p.get("nc") or p.get("n")):
                            grupo = "vereadores do interior" if cargo == "ver" else "prefeitos e vices do interior"
                            saida.append((grupo, f"{cid}|{p.get('nc') or p.get('n')}", uf, m.get("n") or cidades.get(cid), (2024,),
                                          CARGOS[cargo], p, "", ""))
    return saida, outras


def coletar():
    """Liga cada pessoa no cargo a uma candidatura e grava dados/bens/declaracoes.csv e resumo.json. Falha aqui não
    para a rodada (o dado é opcional)."""
    try:
        return _coletar()
    except Exception as e:  # noqa: BLE001
        log(f"Bens declarados: a coleta falhou ({type(e).__name__}: {e}); fica o que já estava gravado")
        return 0


def _adiantar(hoje, curado):
    """Baixa para o cache (30 dias, fora do Git) os zips do TSE da eleição de quem toma posse numa troca já marcada nos
    próximos ADIANTAR dias. Nada do que está neles é lido aqui. Se o TSE não responder, o log diz, com uma rodada de folga."""
    dia, ate = hoje.isoformat(), (hoje + timedelta(days=ADIANTAR)).isoformat()
    trocas = {o["de"] for e in curado for o in e["ocupantes"] if o["cargo"] in ("gov", "vice") and dia < o["de"] <= ate}
    for ano in sorted({_ano_do_mandato(POSSE_GOVERNADORES, d) for d in trocas}):
        for tipo in ("consulta_cand", "bem_candidato"):
            try:
                _arquivo(tipo, ano)
            except ArquivoIndisponivel as e:
                log(f"  AVISO: Bens declarados: falta {tipo}_{ano}.zip para a troca de {min(trocas)}: sem ele, quem toma posse fica "
                    f"sem a declaração ({e})")


def falta_na_posse(hoje=None, saida=None, curado=None):
    """(quantos ligados, quantas pessoas, ano, dia) da troca de governadores e vices: na véspera dela, quem entra (as
    linhas com "de"); no mês depois, quem está no cargo. None fora desse tempo. Para a conferência: nenhum ligado quer dizer
    que o arquivo do TSE não foi lido, e as páginas ficam sem o bloco dos bens na posse."""
    hoje = hoje or hoje_brasil()
    if curado is None:
        curado = json.loads((DADOS / "governadores" / "governadores.json").read_text(encoding="utf-8"))
    cedo, tarde = (hoje - timedelta(days=30)).isoformat(), (hoje + timedelta(days=EL_DIAS)).isoformat()
    posse = next((d for d in sorted(POSSE_GOVERNADORES.values(), reverse=True) if cedo <= d <= tarde), None)
    if not posse:
        return None
    ano = _ano_do_mandato(POSSE_GOVERNADORES, posse)
    quem = {chave for chave, _, a, _, de, _, _ in _governadores(curado, hoje) if a == ano and (de or posse <= hoje.isoformat())}
    antes = _anteriores(saida or SAIDA)
    return sum(any(int(l["ano"]) == ano for l in antes.get(c, ())) for c in quem), len(quem), ano, posse


def _coletar(hoje=None, saida=None, curado=None):
    """`hoje`, `saida` (outra pasta para declaracoes.csv e resumo.json) e `curado` (os governadores): para os testes
    simularem um dia."""
    saida = saida or SAIDA
    if curado is None:
        curado = json.loads((DADOS / "governadores" / "governadores.json").read_text(encoding="utf-8"))
    _adiantar(hoje or hoje_brasil(), curado)
    antes = _anteriores(saida)
    pessoas, outras = _pessoas(hoje, curado, antes)
    contagem = defaultdict(Counter)
    linhas, casados = [], []
    fora = {}  # {ano: por que o arquivo do TSE não abriu}

    def sem_arquivo(grupo, chave, ano, de, ate, sq=None):
        """O arquivo do TSE do ano não abriu: fica a linha da rodada anterior da mesma candidatura (o mesmo ano; o mesmo SQ,
        se já se sabe), ou nada. Na troca de legislatura (`ano` é uma tupla), nada: não se sabe qual das duas vale."""
        l = next((l for l in antes.get(chave, ()) if not isinstance(ano, tuple) and l["ano"] == str(ano) and sq in (None, l["sq"])), None)
        contagem[grupo]["o arquivo do TSE não abriu: " + ("fica a declaração já lida" if l else "sem a declaração")] += 1
        if l:
            linhas.append({**l, "de": de, "ate": ate})
    # a chave e o começo: o reeleito tem duas linhas (o mandato de hoje e o que começa na posse)
    vistos = Counter((x[1], x[7]) for x in pessoas)
    for grupo, chave, uf, cidade, anos, cargos, p, de, ate in pessoas:
        contagem[grupo]["no cargo" if not de else "entra numa troca já marcada"] += 1
        if vistos[(chave, de)] > 1:  # duas pessoas com o mesmo nome na mesma cidade (interior): fica sem
            contagem[grupo]["sem: duas pessoas com o mesmo nome no site"] += 1
            continue
        # quem é governador ou vice deixa o outro cargo: a declaração fica só na página do governo (a outra página, a
        # de senador, deputado ou vice-prefeito, fica sem bloco), e, de quem toma posse numa troca já marcada, a outra
        # página tem a declaração até o dia da posse ("ate")
        if chave in outras["hoje"]:
            contagem[grupo]["sem: está no cargo de governador ou vice (a declaração fica na página do governo)"] += 1
            continue
        if chave in outras["troca"] and not ate:
            ate = outras["troca"][chave]
            contagem[grupo]["até a posse como governador ou vice"] += 1
        sq, motivo, ano = None, SEM_SENADO, None
        try:
            for ano in anos:
                pessoa = {**p, "nc": ALIAS_CIVIL.get(chave, p.get("nc"))}
                if isinstance(ano, tuple):  # deputado estadual na troca de legislatura
                    ano, sq, motivo = _na_troca(uf, cargos, pessoa, *ano[1:])
                else:
                    sq, motivo = _casar(ano, uf, cargos, pessoa, cidade)
                if sq:
                    break
        except ArquivoIndisponivel as e:
            fora[ano[1] if isinstance(ano, tuple) else ano] = str(e)
            sem_arquivo(grupo, chave, ano, de, ate)
            continue
        if not sq:
            contagem[grupo][f"sem: {motivo}"] += 1
            continue
        casados.append((grupo, chave, uf, ano, sq, de, ate))
    por_ano_uf = defaultdict(set)
    for _, _, uf, ano, sq, _, _ in casados:
        por_ano_uf[(ano, uf)].add(sq)
    decl, sem_bens = {}, set()
    for (ano, uf), sqs in por_ano_uf.items():
        try:
            for sq, d in _declaracoes(ano, uf, sqs).items():
                decl[(ano, sq)] = d
        except ArquivoIndisponivel as e:
            fora[ano] = str(e)
            sem_bens.add((ano, uf))
    for grupo, chave, uf, ano, sq, de, ate in casados:
        if (ano, uf) in sem_bens:  # nunca "0 itens": o arquivo das declarações não foi lido
            sem_arquivo(grupo, chave, ano, de, ate, sq)
            continue
        _, info = _candidatos(ano, uf)
        ue, nm_ue, cargo = info[sq][:3]
        d = decl.get((ano, sq)) or {"itens": 0, "total": 0.0, **{g: 0.0 for g in GRUPOS}}
        n = "com declaração" if d["itens"] else "candidatura sem bens no arquivo do TSE"
        contagem[grupo][n if not de else f"entra numa troca já marcada, {n}"] += 1
        linhas.append({"chave": chave, "grupo": grupo, "uf": uf, "ano": ano, "sq": sq, "cargo_tse": cargo, "ue": ue,
                       "municipio": nm_ue if ano == 2024 else "", "itens": d["itens"], "total": round(d["total"], 2),
                       **{g: round(d[g], 2) for g in GRUPOS},
                       "link": LINK.format(regiao=REGIOES[uf], uf=uf, eleicao=DIVULGA[ano], sq=sq, ano=ano, ue=ue) if ano in DIVULGA else "",
                       "de": de, "ate": ate})
    for ano, e in sorted(fora.items()):
        log(f"  AVISO: Bens declarados: o arquivo do TSE de {ano} não abriu ({e}): fica a declaração já lida de cada pessoa, e "
            "quem não tinha fica sem")
    saida.mkdir(parents=True, exist_ok=True)
    campos = ["chave", "grupo", "uf", "ano", "sq", "cargo_tse", "ue", "municipio", "itens", "total", *GRUPOS, "link", "de", "ate"]
    if not gravar_linhas(saida / "declaracoes.csv", campos, sorted(linhas, key=lambda l: (l["grupo"], l["chave"], l["de"]))):
        return 0  # recusado por perda de cobertura (util.gravar_com): fica o arquivo anterior
    resumo = {"gerado_em": hoje_brasil().isoformat(), "fonte": [PAGINA.format(ano=a) for a in sorted(ELEICOES)],
              "grupos": {g: dict(c) for g, c in sorted(contagem.items())}}
    # as contagens da troca ("entra numa troca já marcada", "até a posse...") somem depois dela: só então, com o motivo
    try:
        resumo_antes = json.dumps(json.loads((saida / "resumo.json").read_text(encoding="utf-8")).get("grupos"), ensure_ascii=False)
    except (OSError, ValueError):
        resumo_antes = ""
    agora = json.dumps(resumo["grupos"], ensure_ascii=False)
    saiu = lambda *textos: any(x in resumo_antes for x in textos) and not any(x in agora for x in textos)
    motivos = [m for m, textos in (("a troca de cargos já passou: as contagens dela saem", ("troca já marcada", "até a posse")),
                                   ("os arquivos do TSE abriram de novo: a contagem dos que não abriram sai", ("o arquivo do TSE não abriu",)))
               if saiu(*textos)]
    motivo = "; ".join(motivos) or None
    gravar_json(saida / "resumo.json", resumo, compacto=False, indent=1, motivo=motivo)
    for g, c in sorted(contagem.items()):
        log(f"Bens declarados, {g}: {c['no cargo']} no cargo, {c['com declaração']} com declaração")
    return len(linhas)


def _cadeiras():
    """Cadeiras de vereador de cada cidade (os eleitos de 2024 em dados/municipios/vereadores.csv), pelo código do IBGE."""
    try:
        with open(DADOS / "municipios" / "vereadores.csv", encoding="utf-8", newline="") as f:
            return Counter(str(r["cod_ibge"]) for r in csv.DictReader(f))
    except (OSError, KeyError):
        return Counter()


_cargos_2024 = {}  # UF -> {SQ: CD_CARGO} das candidaturas de 2024 (_cargo_da_candidatura)


def _cargo_da_candidatura(uf, reg):
    """O cargo (CD_CARGO: "11" prefeito, "12" vice, "13" vereador) da candidatura de 2024 de um registro dos bens do
    interior ([ano, ..., ue, sq]), pelo que já foi lido nesta execução (_candidatos) ou pelo zip de candidaturas de 2024 que
    já está no cache, sem pedido nenhum; None se não der para saber (aí vale a regra mais exigente)."""
    if not isinstance(reg, (list, tuple)) or len(reg) < 2 or str(reg[0]) != "2024":
        return None
    u = uf.upper()
    if u not in _cargos_2024:
        cargos = {}
        if (2024, u) in _cand:
            cargos = {str(sq): i[2] for sq, i in _cand[(2024, u)][1].items()}
        else:
            arq = C / "consulta_cand_2024.zip"
            try:
                if zip_abre(arq):
                    cargos = {l["SQ_CANDIDATO"]: l["CD_CARGO"] for l in _linhas(arq, "consulta_cand_2024", u)
                              if l["CD_ELEICAO"] in ELEICOES[2024]}
            except Exception as e:  # noqa: BLE001 — sem o cargo, vale a regra mais exigente (a prova da Prefeitura)
                log(f"  Bens declarados ({u}): o cargo das candidaturas de 2024 não se leu ({type(e).__name__}: {e})")
                cargos = {}
        _cargos_2024[u] = cargos
    return _cargos_2024[u].get(str(reg[-1]))


def _prova_fora_do_cargo(site, uf):
    """motivo_da_parte (util.gravar_json_por_chave) dos bens do interior de uma UF. A cidade que perdeu nomes só entra com a
    redução quando todos os que saíram da lista não estão mais no cargo pela folha da própria fonte e a folha do último mês
    da cidade tem tantos vereadores no cargo quanto as cadeiras (uma folha pela metade não prova nada). O prefeito e o vice
    se provam pela folha ou lista da própria Prefeitura: outra pessoa no cargo no último mês dela (a folha da Câmara não diz
    nada sobre eles, e a da Prefeitura que vem sem o prefeito não prova que ele saiu).
    site/dados/interior/<uf>.json (Tribunais de Contas do CE e da PB): cada um que saiu está na folha da cidade com x = 0
    (não está na do último mês dela) e não tem outro registro no cargo; quem saiu do bloco do prefeito (pf) ou do vice (vp)
    precisa de outra pessoa com x = 1 no mesmo bloco. site/dados/interior-cargo/<uf>.json (ES, PE, RJ): não está na lista de
    nomes do último mês (ps) de nenhum cargo; como a lista não diz o cargo de quem saiu, a do prefeito e a do vice também
    precisam ter alguém, a não ser que todos os que saíram tenham sido candidatos a vereador em 2024 (o cargo da
    candidatura do registro). Nos dois, quem está no cargo na Prefeitura precisa ter o nome civil do TSE (nc), diferente do
    de quem saiu (o nome estragado na folha pode ser a mesma pessoa). Sem a prova, None: a cidade fica com a parte anterior.
    Decisões de 22 e 23/12/2026: mostrar os bens só de quem está no cargo já é a regra do projeto (Deputado Irapuan Pinheiro,
    CE: os 5 que saíram têm x = 0 na folha de 10/2026, com 9 vereadores no cargo e 9 cadeiras)."""
    nada = lambda *_: None
    for pasta in ("interior", "interior-cargo"):
        arq = site / pasta / f"{uf}.json"
        if arq.exists():
            try:
                cidades = json.loads(arq.read_text(encoding="utf-8")).get("m") or {}
            except (OSError, ValueError):
                return nada
            break
    else:
        return nada
    cadeiras = _cadeiras()
    nome = lambda p: p.get("nc") or p.get("n")
    no = lambda p: p.get("x") in (1, "1")
    mes_ = lambda am: f"{int(am) % 100:02d}/{int(am) // 100}" if str(am or "").isdigit() else None
    cargo = {"pf": "prefeito", "vp": "vice"}

    def motivo(cid, antes, depois):
        saiu = sorted(set(antes or {}) - set(depois or {}))
        m = cidades.get(str(cid))
        if not saiu or not isinstance(m, dict):
            return None
        saiu_norm = {normalizar_nome(n) for n in saiu}

        def outros_no_cargo(ps):
            """Quem está no cargo na folha da Prefeitura prova que quem saiu não está só se houver alguém e todos tiverem o
            nome civil do TSE (nc), diferente do de quem saiu: o nome estragado na folha (sem nc, como "Larissa Souza Torres
            Camur A" em Pacatuba, CE) pode ser a mesma pessoa (23/12/2026: Granjeiro, Pacatuba, Tabuleiro do Norte)."""
            return bool(ps) and all(p.get("nc") and normalizar_nome(p["nc"]) not in saiu_norm
                                    and normalizar_nome(p.get("n") or "") not in saiu_norm for p in ps)
        if pasta == "interior":
            blocos = {b: [p for p in m.get(b) or [] if isinstance(p, dict)] for b in ("v", "pf", "vp")}
            pessoas = [p for b in blocos.values() for p in b]
            no_cargo = {nome(p) for p in pessoas if no(p)}
            fora = {nome(p) for p in pessoas if p.get("x") in (0, "0")}
            vereadores, mes, cad = sum(1 for p in blocos["v"] if no(p)), m.get("uc"), cadeiras.get(str(cid))
            # o bloco da Prefeitura de onde alguém saiu precisa de outra pessoa no cargo no último mês da Prefeitura (up)
            da_prefeitura = [b for b in ("pf", "vp") if any(nome(p) in saiu for p in blocos[b])]
            prefeitura_ok = all(outros_no_cargo([p for p in blocos[b] if no(p)]) for b in da_prefeitura)
            meses_pref = {m.get("up")} if da_prefeitura else set()
        else:
            no_cargo = {nome(p) for b in ("c", "pf", "vp") for p in (m.get(b) or {}).get("ps") or []}
            fora = set(saiu)
            vereadores = len((m.get("c") or {}).get("ps") or [])
            mes, cad = (m.get("c") or {}).get("pm"), m.get("cad") or cadeiras.get(str(cid))
            # a lista não diz o cargo de quem saiu: quem não foi candidato a vereador em 2024 na cidade (pela candidatura do
            # registro dos bens, _cargo_da_candidatura) pode ser o prefeito ou o vice, e aí o prefeito e o vice da lista da
            # Prefeitura (ps) precisam ser outros; se todos os que saíram foram candidatos a vereador, basta a Câmara
            # (revisão de 12/2026: no ES, só 61 de 78 cidades podiam provar uma saída, e em PE 144 de 184, porque o prefeito
            # ou o vice da lista não tem o nome civil do TSE)
            so_vereadores = all(_cargo_da_candidatura(uf, (antes or {}).get(n)) == "13" for n in saiu)
            da_prefeitura = [] if so_vereadores else ["pf", "vp"]
            prefeitura_ok = all(outros_no_cargo((m.get(b) or {}).get("ps") or []) for b in da_prefeitura)
            meses_pref = {(m.get(b) or {}).get("pm") for b in da_prefeitura}
        if not cad or vereadores < cad or not prefeitura_ok or any(n in no_cargo or n not in fora for n in saiu):
            return None
        quando = f"{mes_(mes)}; " if mes_(mes) else ""
        pref = ""
        if da_prefeitura:
            meses = " e ".join(sorted(x for x in map(mes_, meses_pref) if x))
            pref = (f"; {' e '.join(cargo[b] for b in da_prefeitura)} no cargo pela folha da Prefeitura"
                    + (f" ({meses})" if meses else ""))
        return (f"{len(saiu)} {'saiu da lista e não está' if len(saiu) == 1 else 'saíram da lista e não estão'} no cargo "
                f"pela folha da própria fonte ({quando}{vereadores} vereadores no cargo, {cad} cadeiras{pref})")
    return motivo


def exportar_site(hoje=None, saida=None, site=None):
    """site/dados/bens.json (quem tem página no site) e site/dados/bens-interior/<uf>.json (interior, pela cidade e pelo
    nome), só a partir de DESDE (26/10/2026). Antes disso, não grava nada. `hoje` (date, em Brasília), `saida` (a pasta
    de declaracoes.csv) e `site` (a pasta do site): para os testes simularem um dia. Devolve se bens.json foi gravado."""
    hoje = hoje or hoje_brasil()
    saida, site = saida or SAIDA, site or SITE
    if hoje < DESDE:
        log(f"Bens declarados: o site só mostra a partir de {DESDE:%d/%m/%Y}; arquivo do site não gerado")
        return False
    arq = saida / "declaracoes.csv"
    if not arq.exists():
        return False
    with open(arq, encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    dia = hoje.isoformat()
    vale = lambda l: (not l.get("de") or l["de"] <= dia) and (not l.get("ate") or dia < l["ate"])
    # troca já marcada (a posse): a próxima data de começo ou de fim depois de hoje, se cair nos próximos EL_DIAS dias
    trocas = sorted({x for l in linhas for x in (l.get("de"), l.get("ate")) if x and x > dia})
    troca = trocas[0] if trocas and trocas[0] <= (hoje + timedelta(days=EL_DIAS)).isoformat() else None
    num = lambda v: int(float(v)) if float(v) == int(float(v)) else round(float(v), 2)
    reg = lambda l: [int(l["ano"]), num(l["total"]), int(l["itens"]), *[num(l[g]) for g in GRUPOS], l["ue"], l["sq"]]
    meta = {"gerado_em": hoje_brasil().isoformat(), "credito": CREDITO, "licenca": LICENCA,
            "fontes": {str(a): PAGINA.format(ano=a) for a in sorted(ELEICOES)},
            "campos": ["ano da eleição", "total declarado (R$)", "número de itens", *[NOMES_GRUPOS[g] for g in GRUPOS],
                       "ue (o lugar da candidatura no TSE)", "sq (o número da candidatura no TSE)"],
            "grupos": NOMES_GRUPOS,
            # a página do candidato no DivulgaCandContas: LINK com a região da UF (regiao), a UF, o código da eleição
            # (eleicao[ano]), o SQ, o ano e a UE
            "link": LINK, "eleicao": {str(a): c for a, c in DIVULGA.items()}, "regiao": REGIOES}
    pessoas = {l["chave"]: reg(l) for l in linhas if "|" not in l["chave"] and vale(l)}
    dados = {"meta": meta, "p": pessoas}
    if troca:
        # no dia da troca: quem entra (e o reeleito, com a declaração do mandato novo) e null para quem sai do cargo ou
        # não tem a declaração do mandato novo ligada (o reeleito nunca fica com a do mandato anterior)
        el = {l["chave"]: None for l in linhas if "|" not in l["chave"] and l.get("ate") == troca}
        el.update({l["chave"]: reg(l) for l in linhas if "|" not in l["chave"] and l.get("de") == troca})
        dados["el"] = {"de": troca, "p": el}
    # o bloco "el" sai depois da troca (a gravação segura recusaria o arquivo sem ele): só com o motivo, e só quando a
    # troca do arquivo anterior já passou (sem o bloco antes da troca, a recusa continua)
    try:
        el_antes = (json.loads((site / "bens.json").read_text(encoding="utf-8")).get("el") or {}).get("de")
    except (OSError, ValueError):
        el_antes = None
    motivo = (f"a troca de {el_antes} já passou: o bloco el sai e quem entrou fica em p"
              if el_antes and el_antes <= dia and "el" not in dados else None)
    gravado = gravar_json(site / "bens.json", dados, final="\n", pessoas=("p",), motivo=motivo)
    interior = defaultdict(lambda: defaultdict(dict))
    for l in linhas:
        if "|" in l["chave"]:
            cid, nome = l["chave"].split("|", 1)
            interior[l["uf"].lower()][cid][nome] = reg(l)
    pasta = site / "bens-interior"
    pasta.mkdir(exist_ok=True)
    for uf, m in interior.items():
        # por cidade: a que perde nomes sem a prova de que saíram do cargo fica com a parte anterior, e as outras entram
        gravar_json_por_chave(pasta / f"{uf}.json", {"meta": meta, "m": m}, final="\n",
                              motivo_da_parte=_prova_fora_do_cargo(site, uf))
    log(f"Bens declarados: {len(pessoas)} pessoas em site/dados/bens.json e o interior de {', '.join(sorted(interior)).upper()}"
        + (f"; troca já marcada em {troca}: {len(dados['el']['p'])} registros no bloco \"el\"" if troca else "")
        + ("" if gravado else " (bens.json recusado pela gravação segura: fica o anterior)"))
    return gravado
