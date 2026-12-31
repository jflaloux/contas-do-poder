"""Testes da troca de mandatos: o fim da legislatura (as etapas que param e as que seguem) e a posse dos governadores
(quem está no cargo pela data, o valor da lei que vale desde o dia da posse, o bloco "el" dos eleitos, as marcas da folha no mês da posse, a folha estadual sem quem
ainda não tomou posse, os endereços, o critério da lei do índice e o que quem entra não herda de quem sai) e a troca de mandato do governo federal em 05/01. Não coleta nada nem abre a internet.

    python3 -m coleta.testes_posse
"""
import contextlib
import ast
import copy
import io
import json
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

POSSE = "2027-01-06"
ANTES, DEPOIS = date(2026, 12, 18), date(2027, 1, 6)


def _legislatura(caso):
    import coletar
    for etapa in ("camara", "senado", "atividade"):
        caso(f"legislatura encerrada: {etapa} fica parada", coletar.parada_pela_legislatura(etapa, encerrada=True))
        caso(f"legislatura em curso: {etapa} roda", not coletar.parada_pela_legislatura(etapa, encerrada=False))
    # o governo federal segue: o mandato do Presidente troca em 05/01/2027 e não para no fim da legislatura
    for etapa in ("executivo", "municipios", "vereadores", "prefeituras", "governadores", "assembleias", "tce", "judiciario", "indice",
                  "renda", "padronizar", "fotos", "bens", "site", "situacao", "conferir"):
        caso(f"legislatura encerrada: {etapa} segue", not coletar.parada_pela_legislatura(etapa, encerrada=True))
    # coletar.py camara depois do fim: a etapa não roda, e a saída é 0 (sem SystemExit)
    chamadas = []
    antes = (coletar.LEGISLATURA_ENCERRADA, dict(coletar.ETAPAS), sys.argv)
    try:
        coletar.LEGISLATURA_ENCERRADA = True
        for k in ("camara", "judiciario"):
            coletar.ETAPAS[k] = lambda k=k: chamadas.append(k)
        for etapa in ("camara", "judiciario"):
            sys.argv = ["coletar.py", etapa]
            try:
                coletar.main()
                saiu = 0
            except SystemExit as e:
                saiu = e.code
            caso(f"coletar.py {etapa} com a legislatura encerrada sai com 0", saiu in (0, None))
        caso("a Câmara não roda e o Judiciário roda", chamadas == ["judiciario"])
    finally:
        coletar.LEGISLATURA_ENCERRADA, sys.argv = antes[0], antes[2]
        coletar.ETAPAS.clear()
        coletar.ETAPAS.update(antes[1])
    texto = open(coletar.__file__, encoding="utf-8").read()
    caso("coletar.py não sai mais com código 5 no fim da legislatura", "sys.exit(5)" not in texto)


def _posse_dados(caso):
    """Conferência e montagem com o arquivo de verdade, em dias fixos (o resultado não muda com a data da rodada)."""
    from . import governadores as G
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    caso("arquivo dos governadores sem erros na véspera da posse", G._conferir(est, date(2027, 1, 5)) == [])
    caso("arquivo dos governadores sem erros no dia da posse", G._conferir(est, DEPOIS) == [])
    # um governador a mais (ou a menos) no dia da posse é erro, mesmo antes dela
    if any(e["uf"] == "AL" for e in est):
        e2 = copy.deepcopy(est)
        al = next(e for e in e2 if e["uf"] == "AL")
        novos = [o for o in al["ocupantes"] if o["cargo"] == "gov" and o["de"] == POSSE]
        al["ocupantes"].append({**novos[0], "nome": "Outra Pessoa"} if novos else {})
        caso("dois governadores no dia da posse: erro", any("2 governadores no cargo em 06/01/2027" in x for x in G._conferir(e2, ANTES)))
        al["ocupantes"] = [o for o in al["ocupantes"] if not (o["cargo"] == "gov" and o["de"] == POSSE)]
        caso("nenhum governador no dia da posse: erro", any("0 governadores no cargo em 06/01/2027" in x for x in G._conferir(e2, ANTES)))
    hoje = G.montar(est, ANTES)
    posse = {e["uf"]: e for e in G.montar(est, DEPOIS)}
    caso("27 estados", len(hoje) == 27)
    caso("antes da posse, todo estado tem o bloco dos eleitos", all(e.get("el", {}).get("de") == POSSE for e in hoje))
    caso("antes da posse, ninguém de depois dela em oc", all(o["de"] <= ANTES.isoformat() for e in hoje for o in e["oc"]))
    caso("antes da posse, quem sai ainda está no cargo (ate vazio)",
         all(not o["ate"] or o["ate"] <= ANTES.isoformat() for e in hoje for o in e["oc"]))
    caso("antes da posse, o governador de hoje não é de depois da posse", all(e["gov"]["de"] <= ANTES.isoformat() for e in hoje))
    caso("oc é o começo de el.oc (as linhas da folha apontam para o mesmo índice)",
         all([o["id"] for o in e["el"]["oc"][:len(e["oc"])]] == [o["id"] for o in e["oc"]] for e in hoje))
    caso("no dia da posse, o governador é o do bloco dos eleitos",
         all(posse[e["uf"]]["gov"]["id"] == e["el"]["gov"]["id"] for e in hoje))
    caso("no dia da posse, o vice é o do bloco dos eleitos",
         all((posse[e["uf"]]["vice"] or {}).get("id") == (e["el"]["vice"] or {}).get("id") for e in hoje))
    caso("no dia da posse, sem bloco dos eleitos", not any("el" in e for e in posse.values()))
    caso("no dia da posse, quem saiu tem ate = dia da posse",
         all(any(o["ate"] == POSSE for o in e["oc"]) for e in posse.values()))
    caso("o valor do bloco dos eleitos é o do mês da posse (PE: Lei 19.381/2026)",
         next(e for e in hoje if e["uf"] == "PE")["el"]["v"][0] == 35000.0 and next(e for e in hoje if e["uf"] == "PE")["v"][0] == 22000.0)
    caso("reeleito tem o mesmo id antes e depois da posse",
         next(e for e in hoje if e["uf"] == "SP")["el"]["gov"]["id"] == next(e for e in hoje if e["uf"] == "SP")["gov"]["id"])


def _posse_serie(caso):
    """As marcas da folha no mês da posse, com uma folha de mentira: quem sai no dia 6 e quem entra ("s" e "e"), e o vice
    reeleito (sem marca, mesmo com o 13º no salário de dezembro)."""
    from . import governadores as G
    from .folhas_estaduais import comum as FC
    e = {"uf": "XX", "subsidio": [{"cargo": "gov", "desde": "2023-01", "valor": 30000.0, "confianca": "lei", "norma": "x", "fonte": "x"},
                                  {"cargo": "vice", "desde": "2023-01", "valor": 20000.0, "confianca": "lei", "norma": "x", "fonte": "x"}],
         "ocupantes": sorted([
             {"nome": "Quem Sai", "cargo": "gov", "de": "2023-01-01", "ate": POSSE, "folha_nome": "QUEM SAI"},
             {"nome": "Quem Entra", "cargo": "gov", "de": POSSE, "folha_nome": "QUEM ENTRA"},
             {"nome": "Vice Reeleito", "cargo": "vice", "de": "2023-01-01", "ate": POSSE, "folha_nome": "VICE REELEITO"},
             {"nome": "Vice Reeleito", "cargo": "vice", "de": POSSE, "folha_nome": "VICE REELEITO"}], key=G._ordem)}
    linhas = [(202611, "gov", "QUEM SAI", 30000), (202612, "gov", "QUEM SAI", 30000), (202701, "gov", "QUEM SAI", 4838.71),
              (202701, "gov", "QUEM ENTRA", 25161.29), (202702, "gov", "QUEM ENTRA", 30000),
              (202611, "vice", "VICE REELEITO", 20000), (202612, "vice", "VICE REELEITO", 40000),
              (202701, "vice", "VICE REELEITO", 20000), (202702, "vice", "VICE REELEITO", 20000)]
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "xx.csv"
        arq.write_text("aaaamm,tp,nome,cargo,salario,decimo,ferias,beneficios,outros,redutor,bruto\n" + "".join(
            f"{am},{tp},{n},X,{v},,,,0,0,{v}\n" for am, tp, n, v in linhas), encoding="utf-8")
        orig = FC.arquivo
        FC.arquivo = lambda uf: arq if uf == "XX" else orig(uf)
        try:
            depois = G._serie(e, date(2027, 2, 10))
            antes = G._serie({**e}, date(2026, 12, 20))
        finally:
            FC.arquivo = orig
    nomes = {i: o["nome"] for i, o in enumerate(e["ocupantes"])}
    marca = lambda serie, am, nome: next((r[-1] for r in serie if r[0] == am and nomes.get(r[2]) == nome), None)
    valor = lambda serie, am, nome: next((r[3] for r in serie if r[0] == am and nomes.get(r[2]) == nome), None)
    caso("mês da posse: quem sai no dia 6 fica com a marca de saída", marca(depois, 202701, "Quem Sai") == "s")
    caso("mês da posse: quem entra no dia 6 fica com a marca de entrada", marca(depois, 202701, "Quem Entra") == "e")
    caso("mês da posse: o valor de quem entra é o da folha (tolerância de 1 centavo)",
         abs((valor(depois, 202701, "Quem Entra") or 0) - 25161.29) < 0.01)
    caso("o mês cheio depois da posse fica sem marca", marca(depois, 202702, "Quem Entra") == "")
    caso("vice reeleito: dezembro com o 13º no salário não vira mês da saída", marca(depois, 202612, "Vice Reeleito") == "")
    caso("vice reeleito: o mês da posse fica sem marca", marca(depois, 202701, "Vice Reeleito") == "")
    caso("antes da posse, ninguém tem marca de saída", all("s" not in r[-1] for r in antes))
    # a folha de janeiro sem uma parte que os meses anteriores tinham (célula vazia só em alguns meses)
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "xx.csv"
        arq.write_text("aaaamm,tp,nome,cargo,salario,decimo,ferias,beneficios,outros,redutor,bruto\n"
                       "202612,gov,QUEM SAI,X,30000,0,0,0,0,0,30000\n202701,gov,QUEM ENTRA,X,30000,,,,,0,30000\n", encoding="utf-8")
        FC.arquivo = lambda uf: arq if uf == "XX" else orig(uf)
        try:
            vazia = G._serie(e, date(2027, 2, 10))
        finally:
            FC.arquivo = orig
    caso("parte vazia só em janeiro: null, nunca NaN (o navegador recusaria o arquivo inteiro)",
         next(r for r in vazia if r[0] == 202701)[4:9] == [30000.0, None, None, None, None] and "NaN" not in json.dumps(vazia))
    caso("parte vazia só em janeiro: quem recebeu o mês inteiro fica sem marca", marca(vazia, 202701, "Quem Entra") == "")


def _posse_folha_estadual(caso):
    """folhas_estaduais.comum.ocupantes: quem ainda não tomou posse fica de fora, e o reeleito vem numa linha só."""
    from .folhas_estaduais import comum as FC
    curado = [{"uf": "XX", "ocupantes": [
        {"nome": "Quem Sai", "cargo": "gov", "de": "2023-01-01", "ate": POSSE, "folha_nome": "QUEM SAI"},
        {"nome": "Quem Entra", "cargo": "gov", "de": POSSE, "folha_nome": "QUEM ENTRA"},
        {"nome": "Vice Reeleito", "cargo": "vice", "de": "2023-01-01", "ate": POSSE, "folha_nome": "VICE REELEITO"},
        {"nome": "Vice Reeleito", "cargo": "vice", "de": POSSE, "folha_nome": "VICE REELEITO"}]}]
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "g.json"
        arq.write_text(json.dumps(curado), encoding="utf-8")
        orig = FC.CURADO
        FC.CURADO = arq
        try:
            antes = FC.ocupantes("XX", ANTES)
            depois = FC.ocupantes("XX", date(2027, 2, 1))
            nomes_jan = FC.nomes_folha("XX", 202701)
        finally:
            FC.CURADO = orig
    caso("folha estadual: antes da posse, sem quem ainda não tomou posse", [o["nome"] for o in antes] == ["Quem Sai", "Vice Reeleito"])
    caso("folha estadual: o reeleito vem numa linha só, sem fim", sum(o["nome"] == "Vice Reeleito" for o in depois) == 1
         and next(o for o in depois if o["nome"] == "Vice Reeleito").get("ate") is None)
    caso("folha estadual: depois da posse, quem sai e quem entra", {o["nome"] for o in depois} == {"Quem Sai", "Quem Entra", "Vice Reeleito"})
    caso("folha estadual: a lista de nomes não muda o arquivo de verdade", isinstance(nomes_jan, dict))


def _posse_enderecos(caso):
    """enderecos._governadores: os eleitos do bloco "el" já ganham página (e endereço) antes da posse."""
    from . import enderecos
    dados = {"e": [{"uf": "XX", "oc": [{"id": "gov-xx-quem-sai", "n": "Quem Sai", "c": "gov", "de": "2023-01-01", "ate": None}],
                    "el": {"de": POSSE, "oc": [{"id": "gov-xx-quem-sai", "n": "Quem Sai", "c": "gov", "de": "2023-01-01", "ate": POSSE},
                                               {"id": "gov-xx-quem-entra", "n": "Quem Entra", "c": "gov", "de": POSSE, "ate": None, "fem": 1}]}}]}
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "governadores.json"
        arq.write_text(json.dumps(dados), encoding="utf-8")
        orig = enderecos.GOVERNADORES
        enderecos.GOVERNADORES = arq
        try:
            p = enderecos._governadores()
        finally:
            enderecos.GOVERNADORES = orig
    caso("endereços: quem sai e quem entra", set(p) == {"gov-xx-quem-sai", "gov-xx-quem-entra"})
    caso("endereços: o cargo de quem entra", p.get("gov-xx-quem-entra", {}).get("g") == "Governadora")


def _posse_indice(caso):
    """indice._lei: a lei que só vale a partir de 2027 não conta antes de 2027."""
    from . import indice
    e = {"subsidio": [{"cargo": "gov", "desde": "2023-01", "valor": 20000.0, "confianca": "tabela", "norma": "Tabela oficial", "fonte": "x"},
                      {"cargo": "gov", "desde": "2027-01", "valor": 30000.0, "confianca": "lei", "norma": "Lei nº 1/2026", "fonte": "y"}]}
    caso("índice: antes de 2027, vale a tabela de hoje", indice._lei(e, ANTES)[0] == 0)
    caso("índice: em 2027, vale a lei nova", indice._lei(e, DEPOIS)[0] == 1)
    e["subsidio"][1]["desde"] = "2027-01-06"  # a lei que vale desde o dia da posse
    caso("índice: a lei que vale desde 06/01 não conta em 05/01", indice._lei(e, date(2027, 1, 5))[0] == 0)
    caso("índice: a lei que vale desde 06/01 conta em 06/01", indice._lei(e, DEPOIS)[0] == 1)


def _indice_lei_citada(caso):
    """indice._lei: a lei conta em qualquer ponto do texto da norma, também entre parênteses; a frase que diz que a lei não foi
    achada continua valendo 0. Com o arquivo do projeto, os 27 estados têm a lei do valor de hoje, antes e depois da posse."""
    from . import governadores as G
    from . import indice
    fim = date(2026, 12, 31)

    def nota(norma, confianca="folha"):
        return indice._lei({"subsidio": [{"cargo": "gov", "desde": "2026-01", "valor": 1.0, "confianca": confianca, "norma": norma,
                                          "fonte": "https://exemplo.gov.br"}]}, fim)
    mt = ("Revisão geral de 2026: 5,40% sobre o valor de dezembro de 2025 (Lei nº 13.220, de 21/01/2026): R$ 32.353,46 × 1,054 = "
          "R$ 34.100,55, o valor da folha de ago/2026. A lei não cita o governador, cujo subsídio foi fixado pela Lei nº 10.247/2014, "
          "com a revisão anual da Constituição (art. 37, X)")
    caso("índice, lei citada: Mato Grosso, com a lei entre parênteses", nota(mt) == (1, mt, "https://exemplo.gov.br"))
    caso("índice, lei citada: outras formas", all(nota(n)[0] == 1 for n in (
        "Lei nº 9.852, de 31/03/2026, art. 1º", "Reajuste das Leis nº 18.744/2014 e 21.250/2022", "Subsídio fixado pela Lei Complementar nº 10/2020",
        "Lei nº 12.282, de 23/05/2024, art. 1º (originária do Projeto de Lei nº 217/2024)")))
    rj = "Lei nº 6.939, de 22/12/2014, art. 1º (valor para 2015 em diante); não achamos lei posterior que mude o valor (conferido na folha)"
    caso("índice, lei citada: «não achamos lei posterior» não é recusa", nota(rj)[0] == 1)
    recusas = ("Lei não localizada (o valor base é da Lei nº 7.357/2012, que não está no sistema da Assembleia)",
               "Norma não localizada; valor conferido na folha. A revisão geral de 2026 (Lei nº 9.852/2026, 6% desde maio) não chegou ao cargo",
               "Lei nº 1.234/2020 (não confirmada)", "Valor da folha; não achamos a lei que o fixa (a Lei nº 1.234/2020 é de outro cargo)",
               "Valor da folha (Lei nº 1.234/2020 não encontrada)")
    caso("índice, lei citada: a que não foi achada vale 0", [n for n in recusas if nota(n)[0] != 0] == [])
    caso("índice, lei citada: sem lei, vale 0", [n for n in (
        "Tabela oficial de remuneração do Tesouro do Estado", "Valor da folha (Projeto de Lei nº 5/2026, em tramitação)",
        "Decisão da Mesa sobre a eleição de 2026") if nota(n, "tabela")[0] != 0] == [])
    caso("índice, lei citada: a lei lida (confiança «lei») vale 1", nota("Decreto Legislativo nº 01/2023, art. 2º", "lei")[0] == 1)
    est = json.loads(G.ARQUIVO.read_text(encoding="utf-8"))
    for dia in (fim, date(2027, 1, 1), date(2027, 1, 5), DEPOIS, date(2027, 1, 12)):
        notas = {e["uf"]: indice._lei(e, dia)[0] for e in est}
        caso(f"índice, lei citada: os 27 estados em {dia:%d/%m/%Y}", len(notas) == 27 and [uf for uf, n in notas.items() if n != 1] == [])


def _posse_valor(caso):
    """O valor que só vale desde o dia da posse (MS: Lei nº 6.684/2026, a partir de 06/01/2027) não aparece de 1º a 5 de
    janeiro para quem está no cargo; no bloco "el" e desde o dia 6, sim. O mês da folha usa o último valor do mês."""
    from . import governadores as G
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    v = {}
    for dia in (date(2026, 12, 29), date(2027, 1, 1), date(2027, 1, 5), DEPOIS):
        v[dia] = next(e for e in G.montar(est, dia) if e["uf"] == "MS")
    antes = [v[d] for d in (date(2026, 12, 29), date(2027, 1, 1), date(2027, 1, 5))]
    caso("MS até 05/01: o valor da lei de antes", all([e["v"][0], e["vv"][0], e["vs"][0]] == [35462.27, 35462.27, 34398.40] for e in antes))
    caso("MS até 05/01: o valor novo só no bloco da posse",
         all([e["el"]["v"][0], e["el"]["vv"][0], e["el"]["vs"][0]] == [41845.48, 41845.48, 40590.11] for e in antes))
    caso("MS desde 06/01: o valor da lei nova", [v[DEPOIS][k][0] for k in ("v", "vv", "vs")] == [41845.48, 41845.48, 40590.11])
    caso("MS: o mês em que o valor passou a valer vai como AAAAMM para o site", v[DEPOIS]["v"][1] == 202701)
    sub = [{"cargo": "gov", "desde": "2023-01", "valor": 1.0}, {"cargo": "gov", "desde": "2027-01-06", "valor": 2.0}]
    caso("valor em vigor: por dia", [G._vigente(sub, "gov", d)["valor"] for d in ("2026-12-31", "2027-01-05", "2027-01-06")] == [1.0, 1.0, 2.0])
    caso("valor em vigor: por mês, o último do mês", [G._vigente(sub, "gov", m)["valor"] for m in (202612, 202701, 202702)] == [1.0, 2.0, 2.0])
    ruim = copy.deepcopy(est)
    ruim[0]["subsidio"][0]["desde"] = "2027-1-6"
    caso("arquivo com a data do valor malfeita: erro", any("data ou valor estranhos" in x for x in G._conferir(ruim, ANTES)))


def _desde_do_valor(caso):
    """O "desde" do valor em vigor (v, vv, vs e os do bloco "el") é o começo do valor: o da primeira de uma sequência de
    linhas seguidas do mesmo cargo com o mesmo valor, com a confiança, a norma e a fonte da linha mais nova. Até 12/2026
    era o da linha mais nova, e o site dizia "desde jan/2026" onde a linha de 2026 só repetia o valor (SP, RJ, RN, RS, AC).
    A data de cada linha de h não muda."""
    from . import governadores as G
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    dia = date(2026, 12, 26)
    linha = lambda c, d, v, n: {"cargo": c, "desde": d, "valor": v, "confianca": "lei", "norma": n, "fonte": f"https://x/{n}"}
    sp = copy.deepcopy(next(e for e in est if e["uf"] == "SP"))
    sp["subsidio"] = [linha("gov", "2023-01", 30000.0, "Lei 1"), linha("gov", "2025-07", 36000.0, "Lei 2"),
                      linha("gov", "2026-01", 36000.0, "Lei 3"),
                      linha("vice", "2023-01", 20000.0, "Lei 1"), linha("vice", "2024-01", 21000.0, "Lei 2"),
                      linha("vice", "2025-01", 20000.0, "Lei 3"), linha("sec", "2024-03", 15000.0, "Lei 1")]
    e = G.montar([sp], dia)[0]
    caso("desde do valor: duas linhas seguidas com o mesmo valor, o desde da primeira", e["v"][1] == 202507)
    caso("desde do valor: a confiança, a norma e a fonte da linha mais nova", e["v"][2:] == ["lei", "Lei 3", "https://x/Lei 3"])
    caso("desde do valor: o valor que volta ao de antes começa de novo na volta", e["vv"][1] == 202501)
    caso("desde do valor: uma linha só, o desde dela", e["vs"][1] == 202403)
    caso("desde do valor: h com todas as linhas, cada uma com a sua data", [x[1] for x in e["h"] if x[0] == "gov"] == [202301, 202507, 202601])
    caso("desde do valor: o mesmo no bloco dos eleitos", e["el"]["v"][1] == 202507)
    sp["subsidio"] += [linha("gov", "2027-01-06", 40000.0, "Lei 4"), linha("vice", "2027-01-06", 20000.0, "Lei 4")]
    e = G.montar([sp], dia)[0]
    caso("desde do valor: o valor novo da posse começa na posse", e["el"]["v"][1] == 202701)
    caso("desde do valor: a lei da posse que repete o valor não muda o começo", e["el"]["vv"][1] == 202501 and e["el"]["vv"][3] == "Lei 4")
    caso("desde do valor: antes da posse, o valor de hoje", e["v"][1] == 202507 and e["v"][0] == 36000.0)
    reais = {x["uf"]: x for x in G.montar(est, dia)}
    caso("SP: desde jul/2025 (Lei nº 18.152/2025), com a norma da Lei nº 18.385/2025, que prorroga o valor",
         [reais["SP"][k][1] for k in ("v", "vv", "vs")] == [202507] * 3 and "18.385" in reais["SP"]["v"][3])
    caso("AC: desde fev/2025", [reais["AC"][k][1] for k in ("v", "vv")] == [202502] * 2)
    caso("RJ e RN: desde jan/2015", [reais[uf][k][1] for uf in ("RJ", "RN") for k in ("v", "vv")] == [201501] * 4)
    caso("RS: desde jan/2023", [reais["RS"][k][1] for k in ("v", "vv", "vs")] == [202301] * 3)
    caso("PR: governador desde jul/2019 (Lei nº 19.901/2019, em vigor em 22/07/2019) e vice desde jan/2023 (Lei nº 21.348/2022)",
         [reais["PR"][k][1] for k in ("v", "vv")] == [201907, 202301])
    # "começo não confirmado" (as normas que lemos não mostram desde quando o valor vale): a marca da primeira linha do valor
    # vai como 6º elemento (1) em v, vv, vs e no bloco "el", e como 7º na linha de h; some quando o valor muda
    sp = copy.deepcopy(next(x for x in est if x["uf"] == "SP"))
    sp["subsidio"] = [linha("gov", "2023-01", 30000.0, "Lei 1"), {**linha("gov", "2025-07", 36000.0, "Lei 2"), "comeco_nao_confirmado": True},
                      linha("gov", "2026-01", 36000.0, "Lei 3"), {**linha("vice", "2024-01", 21000.0, "Lei 2"), "comeco_nao_confirmado": True}]
    e = G.montar([sp], dia)[0]
    caso("começo não confirmado: a marca da primeira linha do valor vai em v, mesmo com uma linha nova que repete o valor",
         e["v"] == [36000.0, 202507, "lei", "Lei 3", "https://x/Lei 3", 1])
    caso("começo não confirmado: a marca vai em vv e no bloco dos eleitos", e["vv"][5:] == [1] and e["el"]["v"][5:] == [1] and e["el"]["vv"][5:] == [1])
    caso("começo não confirmado: na história, só a linha marcada leva o 7º elemento",
         [len(x) for x in e["h"]] == [6, 7, 7, 6] and e["h"][1][6] == 1)
    sp["subsidio"] += [linha("gov", "2026-06", 37000.0, "Lei 4"), linha("vice", "2027-01-06", 22000.0, "Lei 5")]
    e = G.montar([sp], dia)[0]
    caso("começo não confirmado: com uma linha nova de outro valor, a marca some", e["v"] == [37000.0, 202606, "lei", "Lei 4", "https://x/Lei 4"])
    caso("começo não confirmado: o valor novo da posse vem sem a marca; antes da posse, o de hoje com ela",
         e["el"]["vv"] == [22000.0, 202701, "lei", "Lei 5", "https://x/Lei 5"] and e["vv"][5:] == [1])
    marcados = {(uf, k) for uf, x in reais.items() for k in ("v", "vv", "vs") if x.get(k) and x[k][5:] == [1]}
    caso("começo não confirmado em 12/2026: AP e MT (governador e vice), governador do PR, RJ (governador e vice), vice de AL e de"
         " RO e secretário do PI",
         marcados == {("AP", "v"), ("AP", "vv"), ("MT", "v"), ("MT", "vv"), ("PR", "v"), ("RJ", "v"), ("RJ", "vv"), ("AL", "vv"),
                      ("RO", "vv"), ("PI", "vs")})
    caso("começo não confirmado em 12/2026: no bloco dos eleitos, os mesmos",
         {(uf, k) for uf, x in reais.items() for k in ("v", "vv", "vs") if (x["el"].get(k) or [])[5:] == [1]} == marcados)
    ruim = copy.deepcopy(est)
    ruim[0]["subsidio"][0]["comeco_nao_confirmado"] = False
    caso("arquivo com \"comeco_nao_confirmado\" diferente de true: erro", any("comeco_nao_confirmado" in x for x in G._conferir(ruim, ANTES)))

def _posse_outro_orgao(caso):
    """Quem entra não herda o que é de quem sai: o "recebe" (recebe por outro órgão ou cargo), o e.ot (a folha do órgão de
    origem, no RJ) e as notas no presente ("governa em exercício", "o cargo de vice está vago")."""
    import re
    from . import governadores as G
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    hoje = {e["uf"]: e for e in G.montar(est, ANTES)}
    posse = {e["uf"]: e for e in G.montar(est, DEPOIS)}
    for uf, e in posse.items():
        r, ot = e.get("recebe"), e.get("ot")
        caso(f"{uf}, dia da posse: o \"recebe\" é do governador do dia", not r or r.get("ocupante") == e["gov"]["n"])
        if ot:
            caso(f"{uf}, dia da posse: e.ot é da pessoa da linha que ele aponta", ot["id"] == e["oc"][ot["i"]]["id"])
            caso(f"{uf}, dia da posse: e.ot de quem saiu tem a data da saída", ot["id"] == e["gov"]["id"] or bool(ot["ate"]))
        caso(f"{uf}, dia da posse: nenhuma nota no presente sobre quem saiu",
             not any(re.search(r"governa em exercício|governa interinamente|está vago|está sem vice", n) for n in e["notas"]))
        el = hoje[uf]["el"]
        caso(f"{uf}: as notas do bloco dos eleitos são as do dia da posse", el["notas"] == e["notas"])
        caso(f"{uf}: o \"recebe\" do bloco dos eleitos é o do dia da posse", el.get("recebe") == e.get("recebe"))
    rj0, rj1 = hoje["RJ"], posse["RJ"]
    caso("RJ hoje: o governador em exercício recebe pelo Tribunal (recebe e e.ot)",
         rj0.get("recebe", {}).get("ocupante") == "Ricardo Couto" and rj0["ot"]["id"] == rj0["gov"]["id"] and rj0["ot"]["ate"] is None)
    caso("RJ na posse: o eleito não herda o recebe", "recebe" not in rj1 and "recebe" not in rj0["el"])
    caso("RJ na posse: e.ot continua de Ricardo Couto, com a saída e a nota no passado",
         rj1["ot"]["id"] == "gov-rj-ricardo-couto" != rj1["gov"]["id"] and rj1["ot"]["ate"] == POSSE
         and rj1["ot"]["nota"].startswith("Governou em exercício de 23/03/2026 a 05/01/2027"))
    caso("PE na posse: a reeleita segue com o recebe", posse["PE"].get("recebe", {}).get("ocupante") == "Raquel Lyra")
    # de mentira: outra pessoa, e a mesma pessoa num mandato que não é seguido
    ocs = [{"nome": "A", "cargo": "gov", "de": "2015-01-01", "ate": "2019-01-01"}, {"nome": "B", "cargo": "gov", "de": "2019-01-01", "ate": POSSE},
           {"nome": "A", "cargo": "gov", "de": POSSE}]
    e = {"ocupantes": ocs, "recebe": {"texto": "x", "ocupante": "A", "desde": "2016-05-01"}}
    caso("recebe: outra pessoa no cargo não herda", G._recebe(e, "2020-01-01", ocs[1]) is None)
    caso("recebe: a mesma pessoa, de volta depois de outro mandato, não herda", G._recebe(e, "2027-02-01", ocs[2]) is None)
    caso("recebe: a pessoa no mandato em que foi visto", G._recebe(e, "2017-01-01", ocs[0]) is not None)
    e2 = {"ocupantes": [{"nome": "A", "cargo": "gov", "de": "2023-01-01", "ate": POSSE}, {"nome": "A", "cargo": "gov", "de": POSSE}],
          "recebe": {"texto": "x", "ocupante": "A", "mes": "2026-08"}}
    caso("recebe: o reeleito segue com ele", G._recebe(e2, "2027-02-01", e2["ocupantes"][1]) is not None)
    e3 = {"notas": ["sempre", {"texto": "até", "ate": POSSE}, {"texto": "depois", "de": POSSE}]}
    caso("notas com prazo: antes e depois da troca", G._notas(e3, "2027-01-05") == ["sempre", "até"] and G._notas(e3, POSSE) == ["sempre", "depois"])


def _saida_so_mes(caso):
    """Quem saiu sem um dia que o site possa mostrar ("ate_so_mes": o vice de Alagoas, que renunciou em outubro de 2026) vai
    para o site com "am", e o ato oficial da troca ("fonte"), com "u". Em Alagoas, desde 06/12/2026, quem governa é o
    presidente da Assembleia, em exercício, sem vice, e o site não diz quanto ele recebe (o "recebe" do estado)."""
    import copy
    from . import governadores as G
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    al = lambda dia: next(e for e in G.montar(est, dia) if e["uf"] == "AL")
    lessa = lambda e: next(o for o in e["oc"] if o["n"] == "Ronaldo Lessa")
    hoje, antes, posse = al(ANTES), al(date(2026, 10, 1)), al(DEPOIS)
    caso("AL: a saída do vice vai só com o mês (am)", lessa(hoje).get("am") == 1 and lessa(hoje)["ate"])
    caso("AL: antes da saída, nem a data nem o am", lessa(antes)["ate"] is None and "am" not in lessa(antes))
    # a renúncia do governador, pela notícia da Assembleia Legislativa; o vice, sem link: a fonte está no texto da nota
    links = {o["n"]: o.get("u") for o in hoje["oc"] if o["n"] in ("Paulo Dantas", "Ronaldo Lessa", "Marcelo Victor")}
    caso("AL: o link da fonte oficial vai em u (a notícia da Assembleia; o exercício e o vice sem link, com a fonte no texto)",
         len(links) == 3 and str(links["Paulo Dantas"]).startswith("https://www.al.al.leg.br/comunicacao/noticias/")
         and links["Marcelo Victor"] is None and links["Ronaldo Lessa"] is None)
    mv = [next(o for o in b["oc"] if o["n"] == "Marcelo Victor") for b in (hoje, hoje["el"])]
    caso("Alagoas: o exercício cita o termo de assunção e o número do Diário Oficial, antes e depois da posse",
         all("termo de assunção no Diário Oficial do Estado nº 2941" in o["obs"] for o in mv) and "esteve no exercício" in mv[1]["obs"])
    nota = lambda dia: next(o["obs"] for o in al(dia)["oc"] if o["n"] == "Marcelo Victor")
    caso("Alagoas: a nota no passado entra pela data da posse (06/01/2027), nem na véspera nem só na rodada seguinte",
         "desde 06/12/2026" in nota(date(2027, 1, 5)) and "esteve" not in nota(date(2027, 1, 5)) and hoje["el"]["de"] == "2027-01-06"
         and nota(date(2027, 1, 6)) == nota(date(2027, 2, 2)) == mv[1]["obs"])
    caso("AL hoje: o presidente da Assembleia em exercício, sem vice",
         hoje["gov"]["n"] == "Marcelo Victor" and hoje["gov"]["ex"] == 1 and hoje.get("vice") is None)
    caso("AL hoje: o site não diz quanto o governador em exercício recebe (recebe)",
         hoje.get("recebe", {}).get("ocupante") == "Marcelo Victor" and "não sabemos" in hoje["recebe"]["texto"].lower())
    caso("AL na posse: JHC e Célia Rocha, sem o recebe de quem saiu",
         posse["gov"]["n"] == "JHC" and posse["vice"]["n"] == "Célia Rocha" and "recebe" not in posse and "recebe" not in hoje["el"])
    ruim = copy.deepcopy(est)
    o = next(o for e in ruim if e["uf"] == "AL" for o in e["ocupantes"] if o["nome"] == "JHC")
    o["ate_so_mes"] = True
    caso("conferência: ate_so_mes sem ate é erro", any("ate_so_mes" in x for x in G._conferir(ruim, ANTES)))
    o.pop("ate_so_mes"); o["fonte"] = "http://exemplo.gov.br/ato.pdf"
    caso("conferência: fonte de ocupante sem https é erro", any("fonte" in x for x in G._conferir(ruim, ANTES)))


def _mato_grosso_pela_lei(caso):
    """Mato Grosso: o valor de 2026 de governador e vice tem como fonte a Lei nº 13.220/2026 no Diário Oficial do Estado (a
    consulta da folha pede CAPTCHA), com a conta na norma; o valor não muda e continua marcado como conferido na folha."""
    from . import governadores as G
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    mt = next(e for e in G.montar(est, ANTES) if e["uf"] == "MT")
    lei = ("https://app1.sefaz.mt.gov.br/sistema/legislacao/legislacaotribut.nsf/"
           "173e6c0d2202fdcb03258b1700659f1e/6188d1fce74eaf6f03258d87004f57b0?OpenDocument")
    caso("MT: governador, R$ 34.100,55 de 2026, pela Lei nº 13.220/2026 na página de legislação do Estado, com a conta",
         mt["v"][0] == 34100.55 and mt["v"][1] == 202601 and mt["v"][2] == "folha" and mt["v"][4] == lei
         and "Lei nº 13.220" in mt["v"][3] and "32.353,46 × 1,054 = R$ 34.100,55" in mt["v"][3])
    caso("MT: vice, R$ 34.100,54 da folha, com a mesma fonte, e o centavo de diferença explicado",
         mt["vv"][0] == 34100.54 and mt["vv"][4] == lei and "R$ 0,01 a menos que a conta" in mt["vv"][3])
    caso("MT: as duas normas cabem numa linha curta (até 300 caracteres)", len(mt["v"][3]) <= 300 and len(mt["vv"][3]) <= 300)


def _recebe_incerto_e_a_folha(caso):
    """O "recebe" incerto (não sabemos se a pessoa recebe o subsídio do cargo ou o do cargo de origem: o presidente da
    Assembleia de Alagoas em exercício, desde 06/12/2026) sai quando a folha do Estado já tem a pessoa como governador, com
    valor, a partir do "desde"; o "recebe" que não é incerto (PE, RJ) fica, com ou sem a folha."""
    import shutil
    import tempfile
    from pathlib import Path
    from unittest import mock

    from . import governadores as G
    from .folhas_estaduais import comum as FC
    ocs = [{"nome": "P", "cargo": "gov", "de": "2023-01-01", "ate": "2026-12-06"}, {"nome": "M", "cargo": "exercicio", "de": "2026-12-06", "ate": POSSE}]
    e = {"uf": "XX", "ocupantes": ocs, "recebe": {"texto": "x", "incerto": True, "ocupante": "M", "desde": "2026-12-06"},
         "subsidio": [{"cargo": "gov", "desde": "2026-05", "valor": 34262.58, "confianca": "folha", "norma": "x", "fonte": "x"}]}
    linha = lambda am, i, v: [am, "gov", i, v, v, 0.0, 0.0, 0.0, 0.0, 0.0, ""]
    try:
        r = lambda serie, recebe=None: G._recebe({**e, **({"recebe": recebe} if recebe else {})}, "2026-12-18", ocs[1], serie)
        caso("recebe incerto: sem a pessoa na folha, fica", r([linha(202611, 0, 34262.58), linha(202612, 0, 9000.0)]) is not None)
        caso("recebe incerto: a pessoa na folha como governador, com valor, a partir do desde: sai", r([linha(202612, 1, 30000.0)]) is None)
        caso("recebe incerto: linha da pessoa sem valor ou antes do desde não basta",
             r([linha(202612, 1, 0.0)]) is not None and r([linha(202611, 1, 30000.0)]) is not None)
        caso("recebe que não é incerto: fica, com a pessoa na folha",
             r([linha(202612, 1, 30000.0)], {"texto": "x", "ocupante": "M", "desde": "2026-12-06"}) is not None)
        # dezembro de 2026 em Alagoas: 26 dias no exercício (de 06 a 31/12); o limite é 90% de 34.262,58 × 26/31
        caso("recebe incerto: 26 dias pagos em dezembro (26/31, 25/30 ou 26/30 do subsídio): sai",
             all(r([linha(202612, 1, round(34262.58 * f, 2))]) is None for f in (26 / 31, 25 / 30, 26 / 30)))
        caso("recebe incerto: o mês inteiro pago: sai", r([linha(202612, 1, 34262.58)]) is None)
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            fica = r([linha(202612, 1, 2000.0)])
        caso("recebe incerto: R$ 2.000 em dezembro (uma diferença, poucos dias): fica, e o log pede para conferir",
             fica is not None and "conferir" in saida.getvalue() and "2.000,00" in saida.getvalue())
        caso("recebe incerto: o salário separado vale mais que o total (R$ 2.000 de salário e outros pagamentos): fica",
             r([[202612, "gov", 1, 40000.0, 2000.0, 0.0, 0.0, 0.0, 38000.0, 0.0, ""]]) is not None)
        sem_partes = lambda v: [202612, "gov", 1, v, None, None, None, None, None, 0.0, ""]
        caso("recebe incerto: folha sem as partes, o recebido sem 13º e férias: 26 dias saem, R$ 2.000 fica",
             r([sem_partes(28736.68)]) is None and r([sem_partes(2000.0)]) is not None)
    except TypeError as erro:  # no código de antes, _recebe não lê a folha
        caso(f"recebe incerto: _recebe lê a folha ({erro})", False)
    # Alagoas de verdade, com a folha gravada mais uma linha de dez/2026 do governador em exercício (cópia temporária)
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    with tempfile.TemporaryDirectory() as tmp:
        copia = Path(tmp) / "al.csv"
        shutil.copy(FC.arquivo("AL"), copia)
        with open(copia, "a", encoding="utf-8") as f:
            f.write("202612,gov,MARCELO VICTOR CORREIA DOS SANTOS,GOVERNADOR DE ESTADO,34262.58,0.0,0.0,0.0,0.0,0.0,34262.58\n")
        original = FC.arquivo
        with mock.patch.object(FC, "arquivo", lambda uf: copia if uf == "AL" else original(uf)):
            al = next(x for x in G.montar(est, ANTES) if x["uf"] == "AL")
    caso("AL: com o governador em exercício na folha de dez/2026, o site deixa de dizer que não sabe quanto ele recebe",
         "recebe" not in al and any(x[0] == 202612 and al["oc"][x[2]]["n"] == "Marcelo Victor" for x in al.get("m", [])))


# Nota solta (sem prazo nem pessoa) vale para quem estiver no cargo, inclusive quem entra na posse. Por isso, no presente,
# ela não pode falar de quem está no cargo: "o governador tem um segundo vínculo" (RO), "o governador e o vice recebem"
# (PI), "governa em exercício" (RJ, RR), "o cargo de vice está vago" (GO). A conferência abaixo é por frase.
_LETRA = r"[\wÀ-ÿ]"
_PAPEL = re.compile(rf"(?<!{_LETRA})(?:o|a)\s+(?:governador|governadora|vice|vice-governador|vice-governadora)(?![\wÀ-ÿ-])", re.I)
_PRESENTE = re.compile(rf"(?<!{_LETRA})(?:recebe|recebem|tem|têm|é|está|estão|governa|governam|aparece|aparecem|acumula|"
                       rf"ganha|ganham|continua|continuam|segue|seguem|exerce|mantém)(?!{_LETRA})", re.I)
_SITUACAO = re.compile(rf"(?<!{_LETRA})(?:está|estão|fica|ficam)\s+(?:vago|vaga|sem vice|sem governador)(?!{_LETRA})", re.I)
_NO_CARGO = re.compile(rf"(?<!{_LETRA})(?:governa|governam|exerce|está no cargo|segue no cargo|continua no cargo|"
                       rf"é o governador|é a governadora|é o vice|é a vice)(?!{_LETRA})", re.I)
# notas soltas que citam o cargo no presente, conferidas em 18/12/2026: falam do valor da lei, que vale para quem estiver
# no cargo (mudou o texto, a nota sai daqui e tem de ser conferida de novo)
_DO_CARGO = {
    "BA": "Pela Lei 14.728/2024, o vice e os secretários recebem 95% do subsídio do governador. Nenhuma lei nova de 2024 a set/2026.",
    "CE": "O governador do Ceará tem um dos menores subsídios do país. A lei de 2026 dá dois aumentos: em janeiro e em maio.",
    "RS": "A Lei nº 15.940/2023 fixou os valores, que continuam os mesmos nas tabelas oficiais do Tesouro do Estado em 2026. "
          "O vice e os secretários recebem o mesmo valor.",
}


def _notas_soltas_no_presente(e):
    """As frases das notas soltas de um estado (curado) que falam no presente de quem está no cargo, ou de quem sai na
    posse pelo nome."""
    saem = {o["nome"] for o in e["ocupantes"] if o.get("ate") == POSSE} - {o["nome"] for o in e["ocupantes"] if o["de"] == POSSE}
    achadas = []
    for n in e.get("notas") or []:
        texto = n if isinstance(n, str) else n["texto"]
        if isinstance(n, dict) and (n.get("ate") or n.get("ocupante")):
            continue  # tem prazo ou é da pessoa
        if texto == _DO_CARGO.get(e["uf"]):
            continue
        for frase in re.split(r"(?<=[.;])\s+", texto):
            if ((_PAPEL.search(frase) and _PRESENTE.search(frase)) or _SITUACAO.search(frase)
                    or any(nome in frase for nome in saem) and _NO_CARGO.search(frase)):
                achadas.append(f"{e['uf']}: {frase[:90]}")
    return achadas


# a observação de quem saiu: nada no presente, e o exercício interino com a data em que acabou
_OBS_PRESENTE = re.compile(rf"{_PRESENTE.pattern}|(?<!{_LETRA})(?:aguarda|aguardam|ocupa)(?!{_LETRA})", re.I)
_INTERINO = re.compile(r"em exercício|interin[oa]", re.I)
_ATE_O_DIA = re.compile(r"\ba(?:té)?\b[^.;]*?\d{2}/\d{2}/\d{4}", re.I)


def _saiu_no_presente(ocs, *linhas):
    """As observações no presente de quem já saiu ("oc" ou "el.oc" do site) e as normas (linhas "v", "vv" e "vs") que dizem
    que o cargo está vago."""
    achadas = []
    for o in ocs:
        obs = o.get("obs") or ""
        interino = _INTERINO.search(obs)
        if o["ate"] and (_OBS_PRESENTE.search(obs) or interino and not _ATE_O_DIA.search(obs[interino.end():])):
            achadas.append(f"{o['n']}: {obs}")
    return achadas + [x[3] for x in linhas if x and _SITUACAO.search(x[3])]


# notas da folha (folhas_estaduais.NOTAS) que citam o cargo no presente, conferidas em 24/12/2026 (mudou o texto, a nota sai
# daqui e tem de ser conferida de novo): em AL, a coluna em que a folha paga o governador, seja quem for
_FOLHA_CONFERIDA = {
    "AL": "A folha de Alagoas separa a remuneração base, a comissão (é por ela que o governador recebe), os benefícios, as verbas "
          "eventuais e o abate-teto;",
}


def _folha_no_presente(uf, nota):
    """As frases da nota da folha que falam no presente de quem está no cargo. A nota não tem versão por data (vale para a
    série inteira): o que é de uma pessoa leva o nome e as datas, e o exercício interino, o dia em que acaba."""
    achadas = []
    for frase in re.split(r"(?<=[.;])\s+", nota):
        interino = _INTERINO.search(frase)
        if frase != _FOLHA_CONFERIDA.get(uf) and (_PAPEL.search(frase) and _OBS_PRESENTE.search(frase)
                                                  or interino and not _ATE_O_DIA.search(frase[interino.end():])):
            achadas.append(f"{uf}: {frase}")
    return achadas


def _posse_folha(caso):
    """As notas da folha servem antes e depois da posse."""
    from .folhas_estaduais import NOTAS
    achadas = [x for uf, n in NOTAS.items() for x in _folha_no_presente(uf, n)]
    caso(f"notas da folha: nenhuma no presente sobre quem está no cargo ({'; '.join(achadas)})", not achadas)
    # a conferência pega as notas como eram até 24/12/2026
    antigas = {"MA": "O governador e o vice (este, em 2025) também recebem R$ 8.850 por mês como conselheiros, que entram em \"outros\".",
               "PA": "Desde abril de 2026 ninguém em mandato eletivo aparece mais na consulta pública: nem a governadora Hana Ghassan, nem o vice.",
               "RJ": "O governador em exercício desde março de 2026, presidente do Tribunal de Justiça, é pago pelo Tribunal e não aparece nesta folha."}
    for uf, texto in antigas.items():
        caso(f"notas da folha: a conferência pega a antiga de {uf}", _folha_no_presente(uf, texto) != [])


def _posse_obs(caso):
    """O que se lê de quem saiu, na tabela de quem governou, fica no passado no dia da posse; até a véspera, é o de hoje."""
    from . import governadores as G
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    por_dia = {d: {e["uf"]: e for e in G.montar(est, d)} for d in (ANTES, date(2027, 1, 5), date(2027, 1, 6), date(2027, 1, 12))}
    antes, vespera, posse, depois = por_dia.values()
    achadas = [f"{uf}: {x}" for uf, e in antes.items() if e.get("el")
               for x in _saiu_no_presente(e["el"]["oc"], e["el"]["v"], e["el"]["vv"], e["el"]["vs"])]
    caso(f"observações: no bloco dos eleitos, nenhuma no presente sobre quem saiu ({'; '.join(achadas)})", not achadas)
    achadas = [f"{uf}: {x}" for d in (posse, depois) for uf, e in d.items() for x in _saiu_no_presente(e["oc"], e["v"], e["vv"], e["vs"])]
    caso(f"observações: em 06 e 12/01, nenhuma no presente sobre quem saiu ({'; '.join(achadas)})", not achadas)
    curado = {e["uf"]: e for e in est}
    obs = lambda ocs, nome: next(o.get("obs") for o in ocs if o["n"] == nome)
    for uf, nome in (("RR", "Soldado Sampaio"), ("RJ", "Ricardo Couto")):
        de_hoje = next(o["obs"] for o in curado[uf]["ocupantes"] if o["nome"] == nome)
        caso(f"observações: {uf}, até 05/01 a de hoje, também na ficha do governador",
             all(obs(d[uf]["oc"], nome) == de_hoje == d[uf]["gov"]["obs"] for d in (antes, vespera)))
        caso(f"observações: {uf}, o bloco dos eleitos traz a de 06/01, com a data da saída",
             obs(antes[uf]["el"]["oc"], nome) == obs(posse[uf]["oc"], nome) != de_hoje and "06/01/2027" in obs(posse[uf]["oc"], nome))
        # sem a versão no passado (como era até 24/12/2026), a conferência acusa
        sem = [{k: v for k, v in o.items() if k != "obs_depois"} for o in curado[uf]["ocupantes"]]
        velho = next(e for e in G.montar([{**curado[uf], "ocupantes": sem}], ANTES))
        caso(f"observações: {uf}, a conferência pega a antiga", any(x.startswith(nome) for x in _saiu_no_presente(velho["el"]["oc"])))
    caso("observações: a conferência pega a norma que diz que o cargo está vago",
         _saiu_no_presente([], [1, 202607, "lei", "Lei nº 1 (o cargo está vago desde 02/04/2026)", ""]) != [])
    sem_ate = copy.deepcopy(est)
    next(o for o in sem_ate[0]["ocupantes"] if o["de"] == POSSE)["obs_depois"] = "x"
    caso("observações: \"obs_depois\" de quem não tem data de saída é erro", any("obs_depois" in x for x in G._conferir(sem_ate, ANTES)))


def _posse_notas(caso):
    """Nenhuma nota no presente sobre quem está no cargo passa para quem entra: ou tem prazo, ou fica presa à pessoa."""
    from . import governadores as G
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    soltas = [x for e in est for x in _notas_soltas_no_presente(e)]
    caso(f"notas: nenhuma solta no presente sobre quem está no cargo ({'; '.join(soltas)})", not soltas)
    # a conferência pega as notas como eram antes de 18/12/2026
    antigas = {"RO": "Conferido na folha (API aberta do Estado). O governador tem um segundo vínculo, como coronel reformado da "
                     "Polícia Militar, com o desconto do teto; aqui entra só o subsídio.",
               "PI": "Na folha de pagamento do Estado, o governador e o vice recebem R$ 35.574,64 por mês, R$ 800 a mais que o valor da lei.",
               "AC": "Na folha, além do subsídio, a governadora recebe auxílio-alimentação.",
               "GO": "Desde abril de 2026, com a saída de Ronaldo Caiado, o cargo de vice está vago.",
               "RR": "Antonio Denarium renunciou, e o presidente da Assembleia, Soldado Sampaio, governa interinamente."}
    for uf, texto in antigas.items():
        e = next(x for x in est if x["uf"] == uf)
        caso(f"notas: a conferência pega a nota antiga de {uf}", bool(_notas_soltas_no_presente({**e, "notas": [texto]})))
    caso("notas: a conferência deixa passar o valor da lei (MS)", not _notas_soltas_no_presente(
        {"uf": "MS", "ocupantes": [], "notas": ["Governador e vice recebem o mesmo valor desde 2023."]}))
    # nota presa à pessoa: vale enquanto ela está no cargo
    ocs = [{"nome": "A", "cargo": "gov", "de": "2023-01-01", "ate": POSSE}, {"nome": "B", "cargo": "gov", "de": POSSE},
           {"nome": "C", "cargo": "vice", "de": "2023-01-01", "ate": POSSE}, {"nome": "C", "cargo": "vice", "de": POSSE}]
    e = {"ocupantes": ocs, "notas": [{"texto": "de A", "ocupante": "A"}, {"texto": "de C", "ocupante": "C"}, "do cargo"]}
    caso("notas presas à pessoa: antes da posse", G._notas(e, "2027-01-05") == ["de A", "de C", "do cargo"])
    caso("notas presas à pessoa: na posse, sai a de quem saiu e fica a de quem segue", G._notas(e, POSSE) == ["de C", "do cargo"])
    caso("notas presas à pessoa: nome fora de ocupantes é erro", any("nota presa a quem não está em ocupantes" in x for x in G._conferir(
        [{**copy.deepcopy(est[0]), "notas": [{"texto": "x", "ocupante": "Ninguém"}]}] + copy.deepcopy(est[1:]), ANTES)))
    hoje = {e["uf"]: e for e in G.montar(est, ANTES)}
    posse = {e["uf"]: e for e in G.montar(est, DEPOIS)}
    caso("notas: AC e PE, reeleitas, seguem com as notas delas na posse",
         any("auxílio-alimentação" in n for n in posse["AC"]["notas"]) and any("procuradora" in n for n in posse["PE"]["notas"]))
    caso("notas: RO na posse, o segundo vínculo é de Marcos Rocha", any(n.startswith("Conferido na folha") and "Marcos Rocha" in n
                                                                        for n in posse["RO"]["notas"]))
    caso("notas: PI na posse, o valor da folha é de quem recebeu", any("Themístocles Filho receberam" in n for n in posse["PI"]["notas"])
         and not any("o vice recebem" in n for n in posse["PI"]["notas"]))
    caso("notas: o bloco dos eleitos traz as notas do dia da posse (RO, PI, AL, SC)",
         all(hoje[uf]["el"]["notas"] == posse[uf]["notas"] for uf in ("RO", "PI", "AL", "SC")))


def _bens_no_site(d, chave, dia):
    """O registro de bens que o site mostra no dia (o contrato com o site): a partir de el.de, o de el.p (null = nada)."""
    el = d.get("el")
    if el and dia >= el["de"] and chave in el["p"]:
        return el["p"][chave]
    return d["p"].get(chave)


def _posse_bens(caso):
    """Bens declarados (decisão de 18/12/2026, a de 2026 liberada): o governador e o vice mostram a declaração da
    candidatura do mandato que exercem, a de 2022 até a posse e a de 2026 desde 06/01/2027 (dia de Brasília); o reeleito
    nunca as duas; quem entra só aparece no arquivo na véspera da posse; os deputados pelo ano da legislatura."""
    import csv
    import zipfile
    from . import bens as B, util
    from . import governadores as G
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    caso("bens: legislatura 57 = eleição de 2022, 58 = 2026", B.ano_eleicao(57) == 2022 and B.ano_eleicao(58) == 2026)
    caso("bens: Assembleias, 2022 até 31/01/2027 e 2026 desde 01/02/2027",
         B._ano_do_mandato(B.POSSE_ASSEMBLEIAS, "2027-01-31") == 2022 and B._ano_do_mandato(B.POSSE_ASSEMBLEIAS, "2027-02-01") == 2026)
    longe = B._governadores(est, date(2026, 12, 22))
    vespera = B._governadores(est, date(2027, 1, 5))
    posse = B._governadores(est, DEPOIS)
    caso("bens: em 22/12, ninguém de depois da posse (nem em declaracoes.csv)", not any(x[4] for x in longe) and all(x[2] == 2022 for x in longe))
    caso("bens: em 05/01, quem entra vem com a eleição de 2026 e a data da posse",
         [x for x in vespera if x[4]] and all(x[2] == 2026 and x[4] == POSSE for x in vespera if x[4]))
    caso("bens: em 05/01, quem está no cargo, com a eleição de 2022", all(x[2] == 2022 for x in vespera if not x[4]))
    caso("bens: em 06/01, só a eleição de 2026", posse and all(x[2] == 2026 and not x[4] for x in posse))
    sp = [x for x in vespera if x[0] == "gov-sp-tarcisio-de-freitas"]
    caso("bens: reeleito (SP), duas linhas: a de 2022 até a posse e a de 2026 desde ela",
         sorted((x[2], x[4], x[5]) for x in sp) == [(2022, "", POSSE), (2026, POSSE, "")])
    # o arquivo do site em rodadas seguidas, na mesma pasta (como na rodada de verdade, em que a gravação segura compara
    # cada arquivo com o anterior), cada uma com a declaracoes.csv que a coleta daquele dia gravaria
    campos = ["chave", "grupo", "uf", "ano", "sq", "cargo_tse", "ue", "municipio", "itens", "total", *B.GRUPOS, "link", "de", "ate"]
    linha = lambda chave, ano, total, de="", ate="": {"chave": chave, "grupo": "g", "uf": "SP", "ano": ano, "sq": "1", "cargo_tse": "3",
                                                     "ue": "SP", "municipio": "", "itens": 1, "total": total, "imoveis": total,
                                                     "veiculos": 0, "aplicacoes": 0, "participacoes": 0, "outros": 0, "link": "",
                                                     "de": de, "ate": ate}
    estaduais = lambda nomes, ano: [linha(f"est-{i}", ano, 50) for i in nomes]
    antes = [linha("gov-xx-reeleito", 2022, 100), linha("gov-xx-sai", 2022, 300), linha("gov-xx-reeleito-sem-2026", 2022, 500),
             linha("dep-1", 2022, 600), linha("sen-1", 2022, 700), *estaduais(range(20), 2022)]
    # 05/01: sen-1 toma posse como governador em 06/01 (a outra página tem a declaração até a posse)
    vespera = [linha("gov-xx-reeleito", 2022, 100, ate=POSSE), linha("gov-xx-reeleito", 2026, 200, de=POSSE),
               linha("gov-xx-sai", 2022, 300, ate=POSSE), linha("gov-xx-entra", 2026, 400, de=POSSE),
               linha("gov-xx-reeleito-sem-2026", 2022, 500, ate=POSSE), linha("dep-1", 2022, 600),
               linha("sen-1", 2022, 700, ate=POSSE), *estaduais(range(20), 2022)]
    depois = [linha("gov-xx-reeleito", 2026, 200), linha("gov-xx-entra", 2026, 400), linha("dep-1", 2022, 600),
              *estaduais(range(20), 2022)]
    fevereiro = [linha("gov-xx-reeleito", 2026, 200), linha("gov-xx-entra", 2026, 400), linha("dep-1", 2022, 600),
                 *estaduais(range(10), 2026), *estaduais(range(20, 30), 2026)]
    rodadas = [("18/12", date(2026, 12, 18), antes), ("05/01", date(2027, 1, 5), vespera),
               ("05/01, coleta quebrada sem a troca", date(2027, 1, 5), antes), ("06/01", DEPOIS, vespera),
               ("12/01", date(2027, 1, 12), depois), ("01/02", date(2027, 2, 1), fevereiro)]
    arquivos, gravou = {}, {}
    arquivo_eventos, eventos, recusas = util._arquivo_eventos, util._eventos, len(util._recusas)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        util._arquivo_eventos = lambda lugar_: tmp / f"recusas_{lugar_}.json"
        util._eventos = None
        try:
            for nome, dia, decl in rodadas:
                with open(tmp / "declaracoes.csv", "w", encoding="utf-8", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=campos)
                    w.writeheader()
                    w.writerows(decl)
                gravou[nome] = B.exportar_site(dia, tmp, tmp / "site")
                arquivos[nome] = json.loads((tmp / "site" / "bens.json").read_text(encoding="utf-8"))
        finally:
            util._arquivo_eventos, util._eventos = arquivo_eventos, eventos
            del util._recusas[recusas:]
        # a situação da candidatura em 2026: quem perdeu não liga (um zip de mentira no lugar do arquivo do TSE)
        zarq = tmp / "consulta_cand_2026.zip"
        cab = "CD_ELEICAO;SQ_CANDIDATO;NM_UE;SG_UE;CD_CARGO;NM_CANDIDATO;NM_URNA_CANDIDATO;DS_SIT_TOT_TURNO\n"
        with zipfile.ZipFile(zarq, "w") as z:
            z.writestr("consulta_cand_2026_XX.csv", (cab + "6259;11;XX;XX;7;FULANO DE TAL;FULANO;NÃO ELEITO\n"
                                                     "6259;12;XX;XX;7;BELTRANO DE TAL;BELTRANO;ELEITO POR QP\n"
                                                     "6259;13;XX;XX;3;CICRANO;CICRANO;2º TURNO\n"
                                                     "6260;13;XX;XX;3;CICRANO;CICRANO;NÃO ELEITO\n"
                                                     "6259;14;XX;XX;6;FULANA DE TAL;FULANA;#NULO\n"
                                                     "6259;15;XX;XX;6;BELTRANA DE TAL;BELTRANA;#NULO\n").encode("latin1"))
        orig = B._arquivo
        B._arquivo = lambda tipo, ano: zarq if (tipo, ano) == ("consulta_cand", 2026) else orig(tipo, ano)
        B._cand.pop((2026, "XX"), None)
        try:
            perdeu = B._casar(2026, "XX", {"7"}, {"n": "FULANO", "nc": "FULANO DE TAL"})
            ganhou = B._casar(2026, "XX", {"7"}, {"n": "BELTRANO", "nc": "BELTRANO DE TAL"})
            segundo = B._casar(2026, "XX", {"3"}, {"n": "CICRANO", "nc": "CICRANO"})
            sem_resultado = B._casar(2026, "XX", {"6"}, {"n": "FULANA", "nc": "FULANA DE TAL"})
        finally:
            B._arquivo = orig
            B._cand.pop((2026, "XX"), None)
            B._sem_resultado.pop((2026, "XX"), None)
        # quem está no cargo: a legislatura pelos dados (dados.json) e as Assembleias pelo último mês com dados
        (tmp / "pessoas").mkdir()
        escrever = lambda nome, d: (tmp / "pessoas" / nome).write_text(json.dumps(d), encoding="utf-8")
        escrever("assembleias.json", {"meta": {"estados": {"SP": {"ultimo_mes": 202612}, "RJ": {"ultimo_mes": 202702}}},
                                      "p": [{"id": "est-sp", "uf": "SP", "x": 1, "n": "A"}, {"id": "est-rj", "uf": "RJ", "x": 1, "n": "B"}]})
        site_orig = B.SITE
        B.SITE = tmp / "pessoas"
        try:
            ano = lambda pes, chave: next(x[4] for x in pes if x[1] == chave)
            escrever("dados.json", {"meta": {"legislatura": {"d": 57, "s": 57}}, "p": [{"id": "dep-1", "k": "d", "uf": "SP", "x": 1, "n": "C"}]})
            fev, _ = B._pessoas(date(2027, 2, 1), curado=est)
            jan, _ = B._pessoas(date(2027, 1, 31), curado=est)
            escrever("dados.json", {"meta": {"legislatura": {"d": 58, "s": 58}}, "p": [{"id": "dep-1", "k": "d", "uf": "SP", "x": 1, "n": "C"}]})
            fev58, _ = B._pessoas(date(2027, 2, 1), curado=est)
            _, outras_vespera = B._pessoas(date(2027, 1, 5), curado=est)
            _, outras_posse = B._pessoas(DEPOIS, curado=est)
        finally:
            B.SITE = site_orig
    r = {nome: arquivos[nome] for nome, _, _ in rodadas}
    caso("bens no site: rodadas seguidas na mesma pasta, todas gravadas (menos a quebrada)",
         [n for n, g in gravou.items() if not g] == ["05/01, coleta quebrada sem a troca"])
    a, b, c = r["18/12"], r["05/01"], r["06/01"]
    caso("bens no site: em 18/12, sem o bloco da posse", "el" not in a and a["p"].keys() == b["p"].keys())
    caso("bens no site: em 05/01, só as declarações de 2022 em p",
         sorted(k for k in b["p"] if not k.startswith("est-")) == ["dep-1", "gov-xx-reeleito", "gov-xx-reeleito-sem-2026", "gov-xx-sai", "sen-1"]
         and all(r_[0] == 2022 for r_ in b["p"].values()))
    caso("bens no site: em 05/01, o bloco da posse (a outra página de quem toma posse fica sem)",
         b.get("el", {}).get("de") == POSSE and b["el"]["p"] == {
             "gov-xx-reeleito": [2026, 200, 1, 200, 0, 0, 0, 0, "SP", "1"], "gov-xx-entra": [2026, 400, 1, 400, 0, 0, 0, 0, "SP", "1"],
             "gov-xx-sai": None, "gov-xx-reeleito-sem-2026": None, "sen-1": None})
    caso("bens no site: a coleta quebrada de 05/01 (sem a troca) é recusada e fica o bloco", r["05/01, coleta quebrada sem a troca"] == b)
    caso("bens no site, 05/01: o governador de hoje com a de 2022, o eleito sem nada",
         _bens_no_site(b, "gov-xx-reeleito", "2027-01-05")[0] == 2022 and _bens_no_site(b, "gov-xx-entra", "2027-01-05") is None)
    caso("bens no site, arquivo de 05/01 visto em 06/01: o eleito e o reeleito só com a de 2026, quem sai sem nada",
         _bens_no_site(b, "gov-xx-entra", POSSE)[0] == 2026 and _bens_no_site(b, "gov-xx-reeleito", POSSE)[0] == 2026
         and _bens_no_site(b, "gov-xx-sai", POSSE) is None and _bens_no_site(b, "gov-xx-reeleito-sem-2026", POSSE) is None
         and _bens_no_site(b, "sen-1", POSSE) is None and _bens_no_site(b, "sen-1", "2027-01-05")[0] == 2022)
    caso("bens no site: em 06/01, o bloco sai (gravado, com o motivo) e fica só a de 2026",
         "el" not in c and sorted(k for k in c["p"] if not k.startswith("est-")) == ["dep-1", "gov-xx-entra", "gov-xx-reeleito"]
         and c["p"]["gov-xx-reeleito"][0] == 2026)
    caso("bens no site: em 12/01, gravado e sem o bloco", "el" not in r["12/01"] and r["12/01"]["p"] == c["p"])
    caso("bens no site: em 01/02, gravado com os estaduais da legislatura nova",
         sorted(k for k in r["01/02"]["p"] if k.startswith("est-")) == sorted(f"est-{i}" for i in (*range(10), *range(20, 30))))
    caso("bens: Assembleia sem os dados de fev/2027 em 01/02: a troca pessoa a pessoa (nunca só pela data)",
         ano(fev, "est-sp") == (("troca", 2026, 2022),) and ano(fev, "est-rj") == (2026,) and ano(jan, "est-rj") == (2022,))
    caso("bens: deputados federais pela legislatura dos dados (dados.json), e não pela de config.py",
         ano(fev, "dep-1") == (2022,) and ano(fev58, "dep-1") == (2026,))
    outras13 = {"sen-5525", "sen-6337", "sen-6331", "sen-5422", "dep-220552", "dep-137070", "est-13-40001618658", "est-33-102",
                "est-11-220001635546", "est-43-210001647177", "est-28-260001636411", "est-17-270001654140",
                "pre-2304400-gabriella-pequeno-costa-gomes-de-aguiar"}
    caso("bens: em 05/01, as outras páginas de quem toma posse como governador ou vice vão até a posse",
         all(outras_vespera["troca"].get(x) == POSSE for x in outras13) and not outras13 & outras_vespera["hoje"])
    caso("bens: desde 06/01, as outras páginas de quem é governador ou vice ficam sem", outras13 <= outras_posse["hoje"]
         and not outras_posse["troca"])
    caso("bens: 2026 sem resultado no arquivo do TSE (#NULO): não liga e diz o motivo",
         sem_resultado[0] is None and "#NULO" in sem_resultado[1])
    caso("bens: 2026, quem perdeu não liga", perdeu[0] is None)
    caso("bens: 2026, o eleito liga", ganhou[0] == "12")
    caso("bens: 2026, quem perdeu no 2º turno não liga", segundo[0] is None)
    caso("bens: declaracoes.csv sem CPF nem descrição do bem", not any(x in c.lower() for c in campos for x in ("cpf", "descri", "ds_")))


def _posse_bens_troca(caso):
    """Deputados estaduais na troca de legislatura (01/02/2027, antes de os dados de fev/2027 chegarem), com arquivos do
    TSE de mentira: a lista de quem está no cargo pode já ser a nova (no RJ, a página da Alerj é lida a cada rodada, e o
    eleito novo entra antes de ter dados) ou ainda a antiga. O eleito em 2026 fica com a de 2026, nunca com a de 2022 (que
    pode ser de uma candidatura derrotada); o suplente de 2026 fica sem nada até os dados novos; quem não foi eleito nem
    suplente em 2026 está na lista antiga e fica com a de 2022."""
    import csv
    import zipfile
    from . import bens as B, util
    cab = "CD_ELEICAO;SQ_CANDIDATO;NM_UE;SG_UE;CD_CARGO;NM_CANDIDATO;NM_URNA_CANDIDATO;DS_SIT_TOT_TURNO\n"
    cand = {2026: [("6259", "26001", "NOVO DA SILVA", "ELEITO POR QP"), ("6259", "26002", "REELEITO DA SILVA", "ELEITO POR MÉDIA"),
                   ("6259", "26003", "PERDEU DA SILVA", "SUPLENTE"), ("6259", "26004", "SAIU DA SILVA", "NÃO ELEITO")],
            2022: [("546", "22001", "NOVO DA SILVA", "NÃO ELEITO"), ("546", "22002", "REELEITO DA SILVA", "ELEITO POR QP"),
                   ("546", "22003", "PERDEU DA SILVA", "ELEITO POR QP"), ("546", "22004", "SAIU DA SILVA", "ELEITO POR MÉDIA"),
                   ("546", "22005", "NAO CONCORREU DA SILVA", "SUPLENTE")]}
    pessoas = [{"id": f"est-{n}", "uf": "RJ", "x": 1, "n": f"{n.upper()} DA SILVA"} for n in ("novo", "reeleito", "perdeu", "saiu")]
    pessoas.append({"id": "est-nao", "uf": "RJ", "x": 1, "n": "NAO CONCORREU DA SILVA"})
    chaves = [(a, "RJ") for a in (2022, 2026)]
    guardado = {nome: {k: getattr(B, nome).pop(k) for k in chaves if k in getattr(B, nome)} for nome in ("_cand", "_bens", "_sem_resultado")}
    orig, site_orig = B._arquivo, B.SITE
    arquivo_eventos, eventos = util._arquivo_eventos, util._eventos
    res = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        zips = {}
        for ano, linhas in cand.items():
            zips[("consulta_cand", ano)] = tmp / f"consulta_cand_{ano}.zip"
            zips[("bem_candidato", ano)] = tmp / f"bem_candidato_{ano}.zip"
            with zipfile.ZipFile(zips[("consulta_cand", ano)], "w") as z:
                z.writestr(f"consulta_cand_{ano}_RJ.csv", (cab + "".join(f"{e};{sq};RIO DE JANEIRO;RJ;7;{n};{n};{s}\n"
                                                                         for e, sq, n, s in linhas)).encode("latin1"))
            with zipfile.ZipFile(zips[("bem_candidato", ano)], "w") as z:
                z.writestr(f"bem_candidato_{ano}_RJ.csv", ("CD_ELEICAO;SQ_CANDIDATO;CD_TIPO_BEM_CANDIDATO;VR_BEM_CANDIDATO\n"
                                                           + "".join(f"{e};{sq};1;1000,00\n" for e, sq, _, _ in linhas)).encode("latin1"))
        B._arquivo = lambda tipo, ano: zips.get((tipo, ano)) or orig(tipo, ano)
        B.SITE = tmp / "site"
        B.SITE.mkdir()
        util._arquivo_eventos = lambda lugar_: tmp / f"recusas_{lugar_}.json"
        util._eventos = None
        try:
            (B.SITE / "dados.json").write_text(json.dumps({"meta": {"legislatura": {"d": 57, "s": 57}}, "p": []}), encoding="utf-8")
            for nome, dia, um in (("antes", date(2027, 1, 31), 202612), ("troca", date(2027, 2, 1), 202612),
                                  ("depois", date(2027, 3, 15), 202702)):
                (B.SITE / "assembleias.json").write_text(json.dumps({"meta": {"estados": {"RJ": {"ultimo_mes": um}}}, "p": pessoas}),
                                                         encoding="utf-8")
                (tmp / nome).mkdir()
                B._coletar(dia, tmp / nome, curado=[])
                with open(tmp / nome / "declaracoes.csv", encoding="utf-8", newline="") as f:
                    res[nome] = {l["chave"]: int(l["ano"]) for l in csv.DictReader(f)}
        finally:
            B._arquivo, B.SITE = orig, site_orig
            util._arquivo_eventos, util._eventos = arquivo_eventos, eventos
            for nome in ("_cand", "_bens", "_sem_resultado"):
                for k in chaves:
                    getattr(B, nome).pop(k, None)
                getattr(B, nome).update(guardado[nome])
    caso("bens, estaduais antes da troca: a de 2022 (a candidatura do mandato que exercem)",
         res["antes"] == {"est-novo": 2022, "est-reeleito": 2022, "est-perdeu": 2022, "est-saiu": 2022, "est-nao": 2022})
    caso("bens, estaduais na troca: o eleito em 2026 com a de 2026 (o novo nunca com a de 2022, derrotada), o suplente de "
         "2026 sem nada, quem não foi eleito nem suplente em 2026 com a de 2022",
         res["troca"] == {"est-novo": 2026, "est-reeleito": 2026, "est-saiu": 2022, "est-nao": 2022})
    caso("bens, estaduais com os dados de fev/2027: só a de 2026, de eleitos e suplentes",
         res["depois"] == {"est-novo": 2026, "est-reeleito": 2026, "est-perdeu": 2026})


@contextlib.contextmanager
def _bens_de_mentira():
    """A coleta dos bens com zips do TSE, Senado e pessoas de mentira, numa pasta só: devolve o que os testes usam (rodar uma
    data, os zips pedidos, o que está fechado). Repõe tudo no fim."""
    import csv
    import zipfile
    from types import SimpleNamespace
    from . import bens as B, senado as S, util
    from .util import ArquivoIndisponivel, RobotsInacessivel
    cab = "CD_ELEICAO;SQ_CANDIDATO;NM_UE;SG_UE;CD_CARGO;NM_CANDIDATO;NM_URNA_CANDIDATO;DS_SIT_TOT_TURNO\n"
    cand = {2018: [("297", "18005", "5", "SENADORA UM DE TESTE", "ELEITO")],
            2022: [("546", "22003", "3", "REELEITO UM DE TESTE", "ELEITO"), ("546", "22004", "3", "SAI UM DE TESTE", "ELEITO"),
                   ("546", "22005", "5", "SENADOR DOIS DE TESTE", "ELEITO"),
                   *[("546", f"2210{i}", "6", f"DEPUTADO {n} DE TESTE", "ELEITO POR QP") for i, n in enumerate(("UM", "DOIS", "TRES"))]],
            2026: [("6259", "26003", "3", "REELEITO UM DE TESTE", "ELEITO"), ("6259", "26004", "4", "ENTRA UM DE TESTE", "ELEITO")]}
    oc = lambda nome, cargo, de, ate=None: {"nome": nome, "cargo": cargo, "de": de, "ate": ate, "folha_nome": nome.upper()}
    curado = [{"uf": "RJ", "ocupantes": [oc("Reeleito Um de Teste", "gov", "2023-01-01", POSSE), oc("Reeleito Um de Teste", "gov", POSSE),
                                         oc("Sai Um de Teste", "vice", "2023-01-01", POSSE), oc("Entra Um de Teste", "vice", POSSE)]}]
    pessoas = [{"id": "sen-901", "k": "s", "uf": "RJ", "x": 1, "n": "SENADORA UM DE TESTE"},
               {"id": "sen-902", "k": "s", "uf": "RJ", "x": 1, "n": "SENADOR DOIS DE TESTE"},
               *[{"id": f"dep-90{i}", "k": "d", "uf": "RJ", "x": 1, "n": f"DEPUTADO {n} DE TESTE"} for i, n in enumerate(("UM", "DOIS", "TRES"))]]
    chaves = [(a, "RJ") for a in (2018, 2022, 2026)]
    guardado = {nome: {k: getattr(B, nome).pop(k) for k in chaves if k in getattr(B, nome)} for nome in ("_cand", "_bens", "_sem_resultado")}
    limpar = lambda: [getattr(B, nome).pop(k, None) for nome in ("_cand", "_bens", "_sem_resultado") for k in chaves]
    orig, site_orig, exe, cs = B._arquivo, B.SITE, S._exercicios, S.C
    arquivo_eventos, eventos, recusas = util._arquivo_eventos, util._eventos, len(util._recusas)
    f = SimpleNamespace(curado=curado, pedidos=[], fechado=set(), senado=True, z26={("consulta_cand", 2026), ("bem_candidato", 2026)})
    with tempfile.TemporaryDirectory() as tmp:
        tmp = f.tmp = Path(tmp)
        zips = {}
        for ano, linhas in cand.items():
            zips[("consulta_cand", ano)], zips[("bem_candidato", ano)] = tmp / f"c{ano}.zip", tmp / f"b{ano}.zip"
            with zipfile.ZipFile(zips[("consulta_cand", ano)], "w") as z:
                z.writestr(f"consulta_cand_{ano}_RJ.csv", (cab + "".join(f"{e};{sq};RIO DE JANEIRO;RJ;{c};{n};{n};{s}\n"
                                                                         for e, sq, c, n, s in linhas)).encode("latin1"))
            with zipfile.ZipFile(zips[("bem_candidato", ano)], "w") as z:
                z.writestr(f"bem_candidato_{ano}_RJ.csv", ("CD_ELEICAO;SQ_CANDIDATO;CD_TIPO_BEM_CANDIDATO;VR_BEM_CANDIDATO\n"
                                                           + "".join(f"{e};{sq};1;{ano},00\n" for e, sq, _, _, _ in linhas)).encode("latin1"))

        def arquivo(tipo, ano):
            f.pedidos.append((tipo, ano))
            if (tipo, ano) in f.fechado:
                raise ArquivoIndisponivel(f"{tipo}_{ano}: 403 (de mentira)")
            return zips[(tipo, ano)]

        def exercicios(cod):
            if not f.senado:
                raise RobotsInacessivel("o robots.txt de legis.senado.leg.br não abriu (de mentira)", "legis.senado.leg.br")
            (tmp / "senado" / "mandatos").mkdir(parents=True, exist_ok=True)
            m = {"DescricaoParticipacao": "Titular", "PrimeiraLegislaturaDoMandato": {"NumeroLegislatura": "56" if cod == "901" else "57"},
                 "SegundaLegislaturaDoMandato": {"NumeroLegislatura": "57" if cod == "901" else "58"}}
            (tmp / "senado" / "mandatos" / f"{cod}.json").write_text(json.dumps(
                {"MandatoParlamentar": {"Parlamentar": {"Mandatos": {"Mandato": m}}}}), encoding="utf-8")

        def rodar(dia=None, pasta=None, fechado=(), senado=True):
            """Uma coleta (sem `dia`, a de util.hoje_brasil()), com os caches de memória e os mandatos zerados: as linhas de
            declaracoes.csv depois dela."""
            f.fechado, f.senado = set(fechado), senado
            limpar()
            f.pedidos.clear()
            for a in (tmp / "senado").glob("mandatos/*.json"):
                a.unlink()
            pasta = pasta or tmp
            try:
                B._coletar(dia, pasta, curado=curado)
            finally:
                with open(pasta / "declaracoes.csv", encoding="utf-8", newline="") as arq:
                    f.linhas = {(l["chave"], int(l["ano"])): (int(l["itens"]), float(l["total"]), l["de"], l["ate"])
                                for l in csv.DictReader(arq)}
            return f.linhas

        f.rodar = rodar
        f.recusados = lambda: [r["arquivo"] for r in util._recusas[recusas:]]
        B._arquivo, B.SITE, S._exercicios, S.C = arquivo, tmp / "site", exercicios, tmp / "senado"
        B.SITE.mkdir()
        (B.SITE / "dados.json").write_text(json.dumps({"meta": {"legislatura": {"d": 57, "s": 57}}, "p": pessoas}), encoding="utf-8")
        util._arquivo_eventos = lambda lugar_: tmp / f"recusas_{lugar_}.json"
        util._eventos = None
        try:
            yield f
        finally:
            B._arquivo, B.SITE, S._exercicios, S.C = orig, site_orig, exe, cs
            util._arquivo_eventos, util._eventos = arquivo_eventos, eventos
            del util._recusas[recusas:]
            limpar()
            for nome in guardado:
                getattr(B, nome).update(guardado[nome])


# as linhas de declaracoes.csv de _bens_de_mentira: quem não muda, os governadores de hoje, a posse e depois dela
_BENS_RE, _BENS_SAI, _BENS_ENTRA = "gov-rj-reeleito-um-de-teste", "gov-rj-sai-um-de-teste", "gov-rj-entra-um-de-teste"
_BENS_FIXOS = {("sen-901", 2018): (1, 2018.0, "", ""), ("sen-902", 2022): (1, 2022.0, "", ""),
               **{(f"dep-90{i}", 2022): (1, 2022.0, "", "") for i in range(3)}}
_BENS_HOJE = {**_BENS_FIXOS, (_BENS_RE, 2022): (1, 2022.0, "", POSSE), (_BENS_SAI, 2022): (1, 2022.0, "", POSSE)}
_BENS_VESPERA = {**_BENS_HOJE, (_BENS_RE, 2026): (1, 2026.0, POSSE, ""), (_BENS_ENTRA, 2026): (1, 2026.0, POSSE, "")}
_BENS_DEPOIS = {**_BENS_FIXOS, (_BENS_RE, 2026): (1, 2026.0, "", ""), (_BENS_ENTRA, 2026): (1, 2026.0, "", "")}


def _posse_bens_sem_fonte(caso):
    """A rodada de 05/01/2027 com fontes que não respondem (em 22/12/2026, o Senado não abriu e o TSE respondeu 403 ao
    GitHub): os zips da eleição de 2026 vão para o cache uma rodada antes; sem eles ou sem o Senado, cada pessoa fica com a
    declaração que já tinha, da mesma candidatura; nunca "0 itens" sem ler o arquivo; e a conferência avisa quando ninguém da
    posse tem a de 2026. Rodadas em sequência, na mesma pasta."""
    from . import conferir as C
    res, erros, avisos = {}, {}, {}
    with _bens_de_mentira() as f:
        for nome, dia, fechado, senado in (
                ("10/12", date(2026, 12, 10), (), True), ("29/12", date(2026, 12, 29), f.z26, True),
                ("05/01 sem o TSE de 2026 e sem o Senado", date(2027, 1, 5), f.z26, False),
                ("05/01", date(2027, 1, 5), (), True),
                ("05/01 sem as declarações de 2026", date(2027, 1, 5), {("bem_candidato", 2026)}, True),
                ("12/01 sem o TSE de 2026", date(2027, 1, 12), f.z26, True), ("19/01", date(2027, 1, 19), (), True)):
            try:
                f.rodar(dia, fechado=fechado, senado=senado)
            except Exception as e:  # noqa: BLE001 (o código de antes de 24/12/2026 cai aqui)
                erros[nome] = f"{type(e).__name__}: {e}"
            res[nome] = f.linhas
            res[nome, "pedidos"] = {x for x in f.pedidos if x[1] == 2026}
            avisos[nome] = C.falta_dos_bens(dia, f.tmp, f.curado)
        recusados = f.recusados()
    caso("bens sem a fonte: nenhuma rodada cai inteira, nenhuma recusa", (erros, recusados) == ({}, []))
    caso("bens: os zips de 2026 só são pedidos perto da posse, uma rodada antes da que os usa",
         res["10/12", "pedidos"] == set() and res["29/12", "pedidos"] == {("consulta_cand", 2026), ("bem_candidato", 2026)})
    caso("bens: em 29/12, com o TSE sem responder pelos de 2026, tudo o mais entra e nada de 2026", res["29/12"] == _BENS_HOJE)
    caso("bens: em 05/01, sem o TSE de 2026 e sem o Senado, os senadores ficam com a candidatura já ligada e nada se perde",
         res["05/01 sem o TSE de 2026 e sem o Senado"] == _BENS_HOJE)
    caso("bens: a conferência avisa em 05/01 que ninguém da posse tem a declaração de 2026",
         "Nenhum dos 2 governadores e vices da posse de 06/01/2027" in (avisos["05/01 sem o TSE de 2026 e sem o Senado"] or ""))
    caso("bens: com o TSE respondendo, a de 2026 entra na mesma pasta", res["05/01"] == _BENS_VESPERA)
    caso("bens: sem o arquivo das declarações, fica a linha já lida, nunca \"0 itens\"",
         res["05/01 sem as declarações de 2026"] == _BENS_VESPERA)
    caso("bens: em 12/01, sem o TSE de 2026, quem tomou posse fica com a já lida, e a de 2022 sai",
         res["12/01 sem o TSE de 2026"] == _BENS_DEPOIS == res["19/01"])
    caso("bens: a conferência não avisa fora do tempo da posse nem com alguém ligado",
         [n for n, a in avisos.items() if a] == ["05/01 sem o TSE de 2026 e sem o Senado"])


def _posse_bens_prazo(caso):
    """O dia em que as declarações de 2026 de quem toma posse entram nos arquivos públicos (declaracoes.csv, no Git, e
    bens.json): só em 05/01/2027, no dia de Brasília, pelo relógio (o GitHub roda em UTC e começa com horas de atraso), e
    não uma semana antes. Duas sequências, cada uma na sua pasta: a rodada de 05/01 no dia e a que só começa em 06/01."""
    from datetime import datetime, timezone
    from . import bens as B, conferir as C, util
    utc = lambda *a: datetime(*a, tzinfo=timezone.utc)
    quando = {"29/12": utc(2026, 12, 29, 16), "30/12 às 2h": utc(2026, 12, 30, 5), "04/01 às 23h": utc(2027, 1, 5, 2),
              "05/01 à 0h": utc(2027, 1, 5, 3), "05/01 às 23h59": utc(2027, 1, 6, 2, 59), "06/01 à 0h": utc(2027, 1, 6, 3),
              "06/01 às 5h": utc(2027, 1, 6, 8)}
    sequencias = (["29/12", "30/12 às 2h", "04/01 às 23h", "05/01 à 0h", "05/01 às 23h59", "06/01 à 0h"],
                  ["29/12", "30/12 às 2h", "06/01 às 5h"])
    res, publico, pedidos, avisos, gravou = {}, {}, {}, {}, {}
    agora = util._agora
    with _bens_de_mentira() as f:
        try:
            for i, seq in enumerate(sequencias):
                pasta, site = f.tmp / f"seq{i}", f.tmp / f"site{i}"
                pasta.mkdir()
                for nome in seq:
                    util._agora = lambda nome=nome: quando[nome]
                    res[i, nome] = f.rodar(pasta=pasta)
                    pedidos[i, nome] = {x for x in f.pedidos if x[1] == 2026}
                    gravou[i, nome] = B.exportar_site(saida=pasta, site=site)
                    b = json.loads((site / "bens.json").read_text(encoding="utf-8"))
                    # o que fica público: as linhas de 2026 do CSV, os registros de 2026 do site e quem ainda não tomou posse
                    publico[i, nome] = (sorted(k for k, ano in res[i, nome] if ano == 2026), b,
                                        _BENS_ENTRA in (site / "bens.json").read_text(encoding="utf-8")
                                        or "troca já marcada" in (pasta / "resumo.json").read_text(encoding="utf-8"))
                    avisos[i, nome] = C.falta_dos_bens(None, pasta, f.curado)
            # fevereiro não usa o prazo: quem está no cargo pelos deputados e senadores, com qualquer valor dele
            prazo, fev = B.EL_DIAS, []
            for dias in (1, 7, 40):
                B.EL_DIAS = dias
                fev.append([[x for x in B._pessoas(d, f.curado)[0] if x[0] != "governadores e vices"]
                            for d in (date(2027, 1, 26), date(2027, 1, 31), date(2027, 2, 1), date(2027, 2, 2))])
            B.EL_DIAS = prazo
        finally:
            util._agora = agora
        recusados = f.recusados()
    antes = [(0, "29/12"), (0, "30/12 às 2h"), (0, "04/01 às 23h"), (1, "29/12"), (1, "30/12 às 2h")]
    nada = lambda n: publico[n][0] == [] and not publico[n][2] and "el" not in publico[n][1] and all(r[0] != 2026 for r in publico[n][1]["p"].values())
    caso("bens, prazo: a rodada de 29/12 que começa em 30/12 às 2h de Brasília não grava nada dos eleitos",
         nada((0, "30/12 às 2h")) and res[0, "30/12 às 2h"] == _BENS_HOJE)
    caso("bens, prazo: a rodada à mão de 04/01 às 23h de Brasília (já 05/01 em UTC) não grava nada dos eleitos",
         nada((0, "04/01 às 23h")) and res[0, "04/01 às 23h"] == _BENS_HOJE)
    caso("bens, prazo: até 04/01, os zips de 2026 vão para o cache e a conferência não reclama",
         all(pedidos[n] == {("consulta_cand", 2026), ("bem_candidato", 2026)} and not avisos[n] for n in antes))
    caso("bens, prazo: em 05/01, da 0h às 23h59 de Brasília, entram no CSV e no bloco \"el\", e p continua com a de 2022",
         all(res[0, n] == _BENS_VESPERA and publico[0, n][1]["el"]["de"] == POSSE
             and {k: r and r[0] for k, r in publico[0, n][1]["el"]["p"].items()} == {_BENS_RE: 2026, _BENS_ENTRA: 2026, _BENS_SAI: None}
             and all(r[0] != 2026 for r in publico[0, n][1]["p"].values()) for n in ("05/01 à 0h", "05/01 às 23h59")))
    caso("bens, prazo: as páginas só trocam em 06/01 com o arquivo de 05/01",
         _bens_no_site(publico[0, "05/01 à 0h"][1], _BENS_RE, "2027-01-05")[0] == 2022
         and _bens_no_site(publico[0, "05/01 à 0h"][1], _BENS_ENTRA, "2027-01-05") is None
         and _bens_no_site(publico[0, "05/01 à 0h"][1], _BENS_ENTRA, POSSE)[0] == 2026)
    caso("bens, prazo: a rodada de 05/01 que só começa em 06/01 (sem o bloco antes) grava direto só a de 2026",
         res[1, "06/01 às 5h"] == _BENS_DEPOIS and "el" not in publico[1, "06/01 às 5h"][1]
         and publico[1, "06/01 às 5h"][1]["p"] == publico[0, "06/01 à 0h"][1]["p"] and not avisos[1, "06/01 às 5h"])
    caso("bens, prazo: nenhuma recusa nas duas sequências", recusados == [] and all(gravou.values()))
    caso("bens, prazo: deputados e senadores não dependem dele (fevereiro)", fev[0] == fev[1] == fev[2] and all(fev[0]))


def _posse_fuso(caso):
    """O dia que decide a posse é o de Brasília, não o da máquina: o GitHub roda em UTC, e 06/01 01:00 (UTC) ainda é 05/01 no
    Brasil (22:00). Sem dia dado, montar, a conferência, a folha estadual, o e.ot e o índice usam util.hoje_brasil()."""
    from datetime import datetime, timezone
    from . import governadores as G
    from . import indice, util
    from .folhas_estaduais import comum as FC
    est = G.como_planejado(json.loads(G.ARQUIVO.read_text(encoding="utf-8")))
    orig, curado = util._agora, FC.CURADO
    pasta = tempfile.TemporaryDirectory()
    FC.CURADO = Path(pasta.name) / "governadores.json"
    FC.CURADO.write_text(json.dumps(est, ensure_ascii=False), encoding="utf-8")
    try:
        util._agora = lambda: datetime(2027, 1, 6, 1, 0, tzinfo=timezone.utc)
        caso("fuso: 06/01 01:00 UTC é 05/01 no Brasil", util.hoje_brasil() == date(2027, 1, 5))
        caso("fuso: 06/01 01:00 UTC, a conferência é a da véspera", G._conferir(est) == [])
        noite = {e["uf"]: e for e in G.montar(est)}
        vespera = {e["uf"]: e for e in G.montar(est, date(2027, 1, 5))}
        caso("fuso: 06/01 01:00 UTC, o site é o da véspera (com o bloco dos eleitos)",
             all("el" in e for e in noite.values()) and json.dumps(noite, sort_keys=True) == json.dumps(vespera, sort_keys=True))
        caso("fuso: 06/01 01:00 UTC, o governador de AL ainda não é o eleito", noite["AL"]["gov"]["id"] != noite["AL"]["el"]["gov"]["id"])
        caso("fuso: 06/01 01:00 UTC, a folha estadual de AL ainda sem o eleito",
             not any(o["de"] == POSSE for o in FC.ocupantes("AL")))
        caso("fuso: 06/01 01:00 UTC, o e.ot do RJ sem data de saída", (noite["RJ"].get("ot") or {}).get("ate") is None)
        util._agora = lambda: datetime(2027, 1, 6, 3, 30, tzinfo=timezone.utc)  # 00:30 de 06/01 no Brasil
        caso("fuso: 06/01 03:30 UTC já é o dia da posse no Brasil", util.hoje_brasil() == DEPOIS)
        madrugada = {e["uf"]: e for e in G.montar(est)}
        caso("fuso: 06/01 03:30 UTC, o site é o do dia da posse (sem o bloco dos eleitos)",
             not any("el" in e for e in madrugada.values()) and madrugada["AL"]["gov"]["id"] == noite["AL"]["el"]["gov"]["id"])
        caso("fuso: 06/01 03:30 UTC, a folha estadual de AL já com o eleito", any(o["de"] == POSSE for o in FC.ocupantes("AL")))
        e = {"subsidio": [{"cargo": "gov", "desde": "2023-01", "valor": 20000.0, "confianca": "tabela", "norma": "x", "fonte": "x"},
                          {"cargo": "gov", "desde": "2027-01", "valor": 30000.0, "confianca": "lei", "norma": "Lei nº 1/2026", "fonte": "y"}]}
        util._agora = lambda: datetime(2027, 1, 1, 1, 0, tzinfo=timezone.utc)  # 31/12/2026, 22:00 no Brasil
        caso("fuso: índice em 01/01 01:00 UTC ainda com a lei de 2026", indice._lei(e)[0] == 0)
        util._agora = lambda: datetime(2027, 1, 1, 3, 30, tzinfo=timezone.utc)
        caso("fuso: índice em 01/01 03:30 UTC já com a lei de 2027", indice._lei(e)[0] == 1)
    finally:
        util._agora, FC.CURADO = orig, curado
        pasta.cleanup()
    for arq in ("governadores.py", "governadores_tribunal.py", "indice.py", "folhas_estaduais/comum.py"):
        texto = (Path(__file__).parent / arq).read_text(encoding="utf-8")
        caso(f"fuso: {arq} sem date.today()", "date.today()" not in texto)


def _posse_segurada(caso):
    """rotina/segurar_posse.py: se a posse de um estado atrasar, ele continua como na véspera, e os outros 26 trocam em 06/01. AL
    (governador em exercício), RJ (em exercício, pago pelo tribunal), SP (os dois reeleitos) e MS (a lei fixa o valor pelo dia)."""
    from . import governadores as G
    sys.path.insert(0, str(G.RAIZ / "rotina"))
    try:
        import posse_2027 as T
        import segurar_posse as S
        import testes_posse_2027 as TT
    finally:
        sys.path.pop(0)
    real = json.loads(G.ARQUIVO.read_text(encoding="utf-8"))
    for dia in (date(2027, 1, 5), DEPOIS, date(2027, 1, 7), date(2027, 1, 12)):
        caso(f"o arquivo como está, com ou sem estado segurado, passa na conferência de {dia}", G._conferir(real, dia) == [])
    est = G.como_planejado(real)
    caso("sem estado segurado, o planejado é o próprio arquivo", G.como_planejado(est) == est and not any("posse_segurada" in e for e in est))
    montar = lambda estados, dia: {e["uf"]: json.loads(json.dumps(e)) for e in G.montar(estados, dia)}
    sem_el = lambda e: {**{k: v for k, v in e.items() if k != "el"}, "mf": {k: v for k, v in (e.get("mf") or {}).items() if k != "nota"}}
    vespera, dias = montar(est, date(2027, 1, 5)), (DEPOIS, date(2027, 1, 7))
    for uf in ("AL", "RJ", "SP", "MS"):
        plano = next(e for e in est if e["uf"] == uf)
        for quando in (S.SEM_DATA, "2027-01-08"):
            preso = S.segurar(plano, quando)
            com = [preso if e is plano else e for e in est]
            caso(f"{uf} {quando}: a conferência do arquivo passa", G._conferir(com, DEPOIS) == [])
            for dia in dias:
                m, certo = montar(com, dia), montar(est, dia)
                quem = lambda e: json.dumps([e["gov"], e["vice"], e["oc"], e.get("recebe"), e["notas"]], sort_keys=True)
                caso(f"{uf} {quando}, {dia}: quem governa, as notas e a história são os da véspera",
                     quem(m[uf]) == quem(vespera[uf]))
                if uf != "MS":  # em MS, a lei fixa o valor desde 06/01, com ou sem posse
                    caso(f"{uf} {quando}, {dia}: o estado inteiro é o da véspera, fora o bloco dos eleitos", sem_el(m[uf]) == sem_el(vespera[uf]))
                caso(f"{uf} {quando}, {dia}: os outros 26 já trocaram", all(m[u] == certo[u] and m[u]["gov"]["de"] >= POSSE for u in m if u != uf))
                caso(f"{uf} {quando}, {dia}: o eleito só com a data nova", (m[uf].get("el") or {}).get("de") == (None if quando == S.SEM_DATA else quando))
                caso(f"{uf} {quando}, {dia}: 06/01/2027 não sobra como dia da posse",
                     not re.search("2027-01-06|06/01/2027", re.sub(r"a partir de 06/01/2027", "", json.dumps(m[uf]))))
            if uf != "MS":  # o ensaio no GitHub segura AL, RJ e SP sem os pacotes do projeto: tem de dar o mesmo que o comando
                sem_nota = lambda e: {**sem_el(e), "el": e.get("el")}
                caso(f"{uf} {quando}: o ensaio da tarefa (testes_posse_2027.como_segurado) segura como o comando",
                     sem_nota(TT.como_segurado(vespera[uf], None if quando == S.SEM_DATA else quando)) == sem_nota(montar(com, date(2027, 1, 5))[uf]))
            caso(f"{uf} {quando}: desfazer devolve o planejado", S.segurar(preso, POSSE) == plano and G.como_planejado(com) == est)
            caso(f"{uf} {quando}: a outra ordem parte sempre do planejado",
                 S.segurar(preso, "2027-01-15")["ocupantes"] == S.segurar(plano, "2027-01-15")["ocupantes"])
        dia8 = montar([S.segurar(plano, "2027-01-08") if e is plano else e for e in est], date(2027, 1, 8))[uf]
        caso(f"{uf}: no dia novo, troca para o eleito, com o dia certo", dia8["gov"]["id"] == vespera[uf]["el"]["gov"]["id"] and dia8["gov"]["de"] == "2027-01-08" and "el" not in dia8)
    from .folhas_estaduais import NOTAS
    citam = sorted(uf for uf, n in NOTAS.items() if "06/01/2027" in n)
    caso(f"as notas da folha com o dia da posse ({citam}) são as que o estado segurado troca", bool(citam) and all(
        "06/01/2027" not in G.nota_segurada({"posse_segurada": {"dia": d}}, NOTAS[uf]) and G.nota_segurada({}, NOTAS[uf]) == NOTAS[uf]
        for uf in citam for d in (None, "2027-01-08")))
    # os três arquivos, a tarefa de 06/01 e os bens, numa cópia
    orig = G.ARQUIVO, G.SAIDA, S.BENS
    with tempfile.TemporaryDirectory() as tmp:
        raiz = Path(tmp)
        G.ARQUIVO, G.SAIDA = raiz / "dados/governadores/governadores.json", raiz / "site/dados/governadores.json"
        S.BENS = raiz / "site/dados/bens.json"
        G.ARQUIVO.parent.mkdir(parents=True), G.SAIDA.parent.mkdir(parents=True)
        try:
            G.ARQUIVO.write_text(json.dumps(est, ensure_ascii=False), encoding="utf-8")
            site = {"meta": {}, "e": json.loads(json.dumps(G.montar(est, date(2027, 1, 5))))}
            for e in site["e"]:
                for p in S._pessoas(e):
                    p["f"], p["fc"] = f"fotos/{p['id']}.jpg", "crédito"
            G.SAIDA.write_text(json.dumps(site, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            do = lambda uf: next(e for e in json.loads(G.SAIDA.read_text(encoding="utf-8"))["e"] if e["uf"] == uf)
            entra = do("AL")["el"]["gov"]["id"]
            bens = {"meta": {}, "p": {}, "el": {"de": POSSE, "p": {entra: {"t": 1}, "gov-al-marcelo-victor": None, "gov-sp-tarcisio-de-freitas": {"t": 2}}}}
            S.BENS.write_text(json.dumps(bens, separators=(",", ":")), encoding="utf-8")
            antes = [a.read_bytes() for a in (G.ARQUIVO, G.SAIDA, S.BENS)]
            calado = lambda *a: None
            S.executar("AL", S.SEM_DATA, DEPOIS, calado)
            outros = lambda b: [e for e in json.loads(b)["e"] if e["uf"] != "AL"]
            caso("AL segurado: os outros 26 não mudam no arquivo do site", outros(G.SAIDA.read_bytes()) == outros(antes[1]))
            caso("AL segurado: as fotos ficam", all(p.get("f") for p in S._pessoas(do("AL"))))
            caso("AL segurado: os bens do mandato novo saem só de AL",
                 json.loads(S.BENS.read_text())["el"]["p"] == {"gov-sp-tarcisio-de-freitas": {"t": 2}})
            nomes = T.eleitos(raiz)
            caso("AL segurado: a tarefa de 06/01 publica com os 27 nomes, e o de AL é quem está no cargo",
                 len(nomes) == 27 and nomes["al"] == do("AL")["gov"]["n"] and nomes["rj"] == do("RJ")["el"]["gov"]["n"])
            S.executar("AL", "2027-01-08", date(2027, 1, 7), calado)
            caso("AL com dia novo: a tarefa e os bens seguem como sem data", T.eleitos(raiz) == nomes and entra not in json.loads(S.BENS.read_text())["el"]["p"])
            S.executar("AL", "2027-01-08", date(2027, 1, 8), calado)
            caso("AL no dia novo: o eleito no cargo, com foto, e os bens de volta",
                 do("AL")["gov"]["id"] == entra and do("AL")["gov"].get("f") and json.loads(S.BENS.read_text())["el"]["p"] == bens["el"]["p"])
            S.executar("AL", POSSE, date(2027, 1, 5), calado)
            caso("desfeito na véspera: os três arquivos voltam, byte por byte", [a.read_bytes() for a in (G.ARQUIVO, G.SAIDA)] == antes[:2]
                 and json.loads(S.BENS.read_text()) == bens)
            for dia in (date(2027, 1, 5), DEPOIS):  # sem passar por um dia novo: as fotos só estão no que o comando guardou
                S.executar("AL", S.SEM_DATA, dia, calado)
                S.executar("AL", POSSE, dia, calado)
                volta = [do("AL")[c] for c in ("gov", "vice")] if dia == DEPOIS else [do("AL")["el"][c] for c in ("gov", "vice")]
                caso(f"segurado sem data e solto em {dia}: o eleito e a vice com foto", volta[0]["id"] == entra and all(p.get("f") for p in volta)
                     and json.loads(S.BENS.read_text()) == bens)
                caso(f"segurado sem data e solto em {dia}: o arquivo de origem volta, byte por byte", G.ARQUIVO.read_bytes() == antes[0])
                if dia != DEPOIS:
                    caso("segurado sem data e solto na véspera: o arquivo do site volta, byte por byte", G.SAIDA.read_bytes() == antes[1])
            faltou = json.loads(antes[1])
            next(e for e in faltou["e"] if e["uf"] == "SE").pop("el")
            G.SAIDA.write_text(json.dumps(faltou), encoding="utf-8")
            try:
                T.eleitos(raiz)
                parou = False
            except T.Falha:
                parou = True
            caso("estado sem o eleito e sem estar segurado: a tarefa continua a parar", parou)
        finally:
            G.ARQUIVO, G.SAIDA, S.BENS = orig


def _chama_o_comando(nome, texto):
    """O arquivo chama rotina/segurar_posse.py? Num .py, em qualquer forma de import ou num texto do código (um comando, um caminho);
    comentário e docstring não contam. Nos outros tipos, basta o nome aparecer."""
    if not nome.endswith(".py"):
        return "segurar_posse" in texto
    arvore = ast.parse(texto)
    blocos = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    docstrings = {id(n.body[0].value) for n in ast.walk(arvore) if isinstance(n, blocos) and n.body and isinstance(n.body[0], ast.Expr)}
    citados = []
    for n in ast.walk(arvore):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            citados += [f"{getattr(n, 'module', '') or ''}.{a.name}" for a in n.names]
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings:
            citados.append(n.value)
    return any("segurar_posse" in c for c in citados)


def _so_o_comando_segura(caso):
    """O código nunca segura um estado sozinho: só quem roda rotina/segurar_posse.py. Nada mais escreve "posse_segurada" nem chama
    o comando, e a conferência, a montagem e a folha não mudam o arquivo de origem."""
    import subprocess
    from . import governadores as G
    from .folhas_estaduais import comum as FC
    pastas = (("coleta", "*.py"), ("rotina", "*.py"), ("rotina", "*.sh"), (".github", "*.yml"), ("publicacao", "*.mjs"), ("site", "*.js"))
    codigo = {a.relative_to(G.RAIZ).as_posix(): a.read_text(encoding="utf-8")
              for a in [G.RAIZ / "coletar.py", *(a for pasta, tipo in pastas for a in (G.RAIZ / pasta).rglob(tipo))]}
    # só estes testes ficam de fora, um por um: seguram estados numa cópia temporária ou na memória. Um teste novo entra na conferência
    for teste in ("coleta/testes_posse.py", "rotina/testes_posse_2027.py", "rotina/testes_trava_virada.py", "publicacao/testes/posse.mjs"):
        codigo.pop(teste, None)
    comando, leem = "rotina/segurar_posse.py", {"coleta/governadores.py", "rotina/posse_2027.py"}
    caso("a marca do estado segurado só aparece no comando e em quem a lê", {k for k, v in codigo.items() if "posse_segurada" in v} == {comando, *leem})
    escreve = re.compile(r"""["']posse_segurada["']\]\s*=(?!=)|["']posse_segurada["']\s*:|setdefault\(\s*["']posse_segurada|posse_segurada\s*=(?!=)""")
    caso("quem lê a marca não a escreve", not [k for k in leem if escreve.search(codigo[k])])
    caso("nenhum robô, rotina ou workflow chama o comando", not [k for k, v in codigo.items() if k != comando and _chama_o_comando(k, v)])
    for forma in ("import segurar_posse", "import json, rotina.segurar_posse as s", "from segurar_posse import executar", "from rotina.segurar_posse import executar",
                  "from rotina import segurar_posse", "from rotina import (\n    posse_2027,\n    segurar_posse as s,\n)", "def f():\n    from . import segurar_posse",
                  "importlib.import_module('rotina.segurar_posse')", "subprocess.run(['python3', 'rotina/segurar_posse.py', uf])",
                  "os.system(f'python3 rotina/segurar_posse.py {uf} sem-data')"):
        caso(f"chamada inventada num .py: a conferência pega ({forma[:60]!r})", _chama_o_comando("rotina/testes_novo.py", forma))
    for nome in ("rotina/nova.sh", ".github/workflows/nova.yml", "publicacao/nova.mjs"):
        caso(f"chamada inventada em {nome}: a conferência pega", _chama_o_comando(nome, "python3 rotina/segurar_posse.py AL sem-data"))
    caso("citar o comando num comentário ou numa docstring não é chamar",
         not _chama_o_comando("coleta/x.py", '"""Ver rotina/segurar_posse.py."""\n# rotina/segurar_posse.py\nx = 1\ndef f():\n    """segurar_posse"""\n'))
    caso("só o comando grava o arquivo de origem dos governadores", not [k for k in ("coleta/governadores.py", "coleta/folhas_estaduais/comum.py")
         if re.search(r"gravar_\w+\(\s*(ARQUIVO|CURADO)\b|\b(ARQUIVO|CURADO)\.(write_|open)", codigo[k])])
    antes = G.ARQUIVO.read_bytes()
    est = json.loads(antes)
    copia = copy.deepcopy(est)
    for dia in (date(2027, 1, 5), DEPOIS, date(2027, 1, 7), date(2027, 1, 12)):
        G._conferir(est, dia)
        G.montar(est, dia)
        FC.ocupantes("AL", dia)
    caso("a conferência, a montagem e a folha não seguram nem soltam estado nenhum", est == copia and G.ARQUIVO.read_bytes() == antes)
    r = subprocess.run([sys.executable, str(G.RAIZ / comando)], cwd=G.RAIZ, capture_output=True, text=True, timeout=120)
    caso("o comando sem estado e sem dia não faz nada", r.returncode != 0 and "uso:" in r.stderr and G.ARQUIVO.read_bytes() == antes)


def _periodos_2027(caso):
    """2027 nos períodos: o ano sem o salário mínimo publicado não derruba o resumo da base (a conta em salários mínimos
    sai vazia e o site mostra só reais), e os anos do site vão até o ano de hoje em Brasília."""
    from datetime import datetime, timezone
    import pandas as pd
    from . import padronizar, site, util
    lanc = [{"id_politico": "dep-1", "ano": a, "mes": m, "grupo": "ganha", "categoria": "salario", "valor": 46366.19, "descricao": ""}
            for a, m in ((2026, 12), (2027, 1))]
    equipe = pd.DataFrame({"id_politico": pd.Series(dtype=str), "ano": pd.Series(dtype="int64"),
                           "mes": pd.Series(dtype="int64"), "pessoas": pd.Series(dtype="int64")})
    sm = dict(padronizar.SALARIO_MINIMO)
    try:
        padronizar.SALARIO_MINIMO.pop(2027, None)
        r = padronizar._resumo([{"id": "dep-1", "casa": "camara", "uf": "XX"}], lanc, equipe)["dep-1"]["por_ano"]
    except Exception as e:  # noqa: BLE001
        r = {"erro": str(e)}
    finally:
        padronizar.SALARIO_MINIMO.clear()
        padronizar.SALARIO_MINIMO.update(sm)
    caso("2027 sem o salário mínimo: o resumo da base sai", "2027" in r)
    caso("2027 sem o salário mínimo: sem a conta em salários mínimos", (r.get("2027") or {}).get("salarios_minimos_ganha_por_mes", 0) is None)
    caso("2026: a conta em salários mínimos continua (tolerância de 0,1)",
         abs(((r.get("2026") or {}).get("salarios_minimos_ganha_por_mes") or 0) - 46366.19 / sm[2026]) < 0.1)
    caso("salário mínimo de 2027: Decreto nº 13.219/2026", padronizar.SALARIO_MINIMO.get(2027) == 1743.00)
    caso("todo salário mínimo tem o link do ato oficial", set(padronizar.SALARIO_MINIMO) == set(padronizar.SALARIO_MINIMO_FONTES))
    orig = util._agora
    try:
        util._agora = lambda: datetime(2027, 1, 1, 1, 0, tzinfo=timezone.utc)  # 31/12/2026 no Brasil
        antes = site.anos_do_site([2023, 2024, 2025, 2026])
        util._agora = lambda: datetime(2027, 1, 1, 3, 30, tzinfo=timezone.utc)
        depois = site.anos_do_site([2023, 2024, 2025, 2026])
        com_jan = site.anos_do_site([2023, 2024, 2025, 2026, 2027])
    finally:
        util._agora = orig
    caso("anos do site: em 31/12/2026 (Brasília), até 2026", antes == ["2023", "2024", "2025", "2026"])
    caso("anos do site: em 01/01/2027 (Brasília), 2027 entra antes do primeiro mês do Congresso", depois == ["2023", "2024", "2025", "2026", "2027"])
    caso("anos do site: sem ano repetido", com_jan == depois)


def _governo_federal(caso):
    """O governo federal na troca de mandato de 05/01/2027, com meses do Portal da Transparência de mentira, numa pasta
    temporária e sem rede: a coleta segue depois de janeiro; o Presidente reeleito é uma pessoa só, sem buraco; ministro que
    sai, que entra, que troca de pasta e que fica; pastas novas; e quem saiu por ato publicado, antes de o Portal mostrar."""
    import pandas as pd
    from datetime import datetime, timezone
    from . import config, executivo, padronizar, util
    ANO1 = "01/01/2023"
    salario = {k: 0.0 for k in executivo.REMUNERACAO.values()} | {"bruta": 46366.19}

    def pessoa(nome, *cargos):  # cargos: (cargo, unidade, nomeação)
        return {"nome": nome, "cpf": "***.000.000-**", "remuneracao": dict(salario),
                "cargos": [{"cargo": c, "cod_orgao": "1", "orgao": u, "uorg": u, "nomeacao": n} for c, u, n in cargos]}
    lula = lambda n: pessoa("LUIZ INACIO LULA DA SILVA", ("presidente", "GAB PESSOAL PRESIDENTE REPUBLICA", n))
    vice = lambda n: pessoa("GERALDO JOSE RODRIGUES ALCKMIN FILHO", ("vice", "VICE-PRESIDENCIA DA REPUBLICA", n))
    S, C, T, X = "MINISTERIO DA SAUDE", "MINISTERIO DA CULTURA", "MINISTERIO DO TURISMO", "MINISTERIO DO ESPORTE"
    N1, N2 = "MINISTERIO NOVO UM", "MINISTERIO NOVO DOIS"  # pastas que PASTAS não conhece
    antes = {"1": lula(ANO1), "2": vice(ANO1), "3": pessoa("SAI DA SAUDE", ("ministro", S, ANO1)),
             "4": pessoa("FICA NA CULTURA", ("ministro", C, ANO1)), "5": pessoa("PASTA QUE ACABA", ("ministro", T, ANO1)),
             "7": pessoa("NOVA UM", ("ministro", N1, "01/04/2026")), "8": pessoa("NOVA DOIS", ("ministro", N2, "02/04/2026")),
             "9": pessoa("BENTO QUE TROCA DE PASTA", ("ministro", X, ANO1))}
    # janeiro no Portal: os reeleitos com nomeação nova; quem saiu da Saúde e da pasta extinta segue no cadastro (quarentena)
    depois = {**antes, "1": lula("05/01/2027"), "2": vice("05/01/2027"), "6": pessoa("ENTRA NA SAUDE", ("ministro", S, "05/01/2027")),
              "9": pessoa("BENTO QUE TROCA DE PASTA", ("ministro", "MINISTERIO DOS TRANSPORTES", "05/01/2027"))}
    saidas = [{"nome": "Sai da Saúde", "saida": "2027-01-05", "fonte": "https://www.in.gov.br/a"},
              {"nome": "PASTA QUE ACABA", "saida": "2027-01-05", "fonte": "https://www.in.gov.br/b"},
              {"nome": "BENTO QUE TROCA DE PASTA", "saida": "2027-01-05", "fonte": "https://www.in.gov.br/c"},
              {"nome": "FICA NA CULTURA", "saida": "2027-01-05"}]  # sem a fonte: a linha não vale

    def montar(meses, agora, com_saidas=True):
        """{id: pessoa} da parte do governo federal da base, com o Portal até o último de `meses` e o relógio em `agora`."""
        guarda = {(m, a): getattr(m, a, None) for m, a in (
            (executivo, "C"), (executivo, "BRUTOS"), (padronizar, "BRUTOS"), (executivo, "_baixar_zip"), (config, "HOJE"),
            (config, "ULTIMO_MES"), (padronizar, "SAIDAS_EXECUTIVO"), (util, "_agora"))}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            try:
                executivo.C, executivo.BRUTOS, padronizar.BRUTOS = tmp / "portal", tmp, tmp
                executivo.C.mkdir()
                config.HOJE = agora.date()
                config.ULTIMO_MES = min((agora.year, agora.month), config.FIM_LEGISLATURA)
                util._agora = lambda: agora
                padronizar.SAIDAS_EXECUTIVO = tmp / "saidas.json"
                padronizar.SAIDAS_EXECUTIVO.write_text(json.dumps(saidas if com_saidas else []), encoding="utf-8")

                def fora_do_ar(caminho, tentativas=3):
                    raise executivo.NaoPublicado(caminho)
                executivo._baixar_zip = fora_do_ar
                for (a, m), pessoas in meses.items():
                    (executivo.C / f"{a}{m:02d}.json").write_text(json.dumps({"ano": a, "mes": m, "pessoas": pessoas}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):  # o log de cada mês não interessa aqui
                    executivo.coletar()
                    politicos, _ = padronizar._executivo([], pd.DataFrame(columns=["grupo", "rateado", "id_politico"]))
                return {p["id"][4:]: p for p in politicos}
            except Exception as e:  # noqa: BLE001
                return {"erro": repr(e)}
            finally:
                for (m, a), x in guarda.items():
                    if x is not None:
                        setattr(m, a, x)
                    elif hasattr(m, a):
                        delattr(m, a)
    x = lambda r, i: bool((r.get(i) or {}).get("em_exercicio"))
    ate = lambda r, i: max((r.get(i) or {}).get("meses_no_cargo") or [0])
    portal_nov = {(2026, m): antes for m in (9, 10, 11)}
    portal_jan = {**portal_nov, (2026, 12): antes, (2027, 1): depois}

    r = montar(portal_nov, datetime(2027, 1, 4, 12, 0, tzinfo=timezone.utc))
    caso("governo, 04/01: todos os ministros de novembro no cargo", all(x(r, i) for i in "12345789"))
    r = montar(portal_nov, datetime(2027, 1, 5, 2, 0, tzinfo=timezone.utc))
    caso("governo, 05/01 02:00 UTC (ainda dia 4 em Brasília): a saída do dia 5 espera", x(r, "3"))
    r = montar(portal_nov, datetime(2027, 1, 6, 1, 30, tzinfo=timezone.utc))
    caso("governo, noite de 05/01: Presidente e vice reeleitos seguem no cargo", x(r, "1") and x(r, "2"))
    caso("governo, noite de 05/01: quem saiu por ato publicado não está no cargo, com o Portal ainda em novembro",
         not x(r, "3") and not x(r, "5"))
    caso("governo, noite de 05/01: quem ficou está no cargo (linha sem a fonte não vale)", x(r, "4"))

    r = montar(portal_jan, datetime(2027, 3, 9, 12, 0, tzinfo=timezone.utc))
    caso("governo, Portal até janeiro: Presidente é uma pessoa só, sem buraco",
         r.get("1", {}).get("meses_no_cargo") == [202609, 202610, 202611, 202612, 202701] and x(r, "1") and r["1"]["tipo"] == "presidente")
    caso("governo, Portal até janeiro: o vice também", ate(r, "2") == 202701 and x(r, "2") and r["2"]["tipo"] == "vice")
    caso("governo, Portal até janeiro: quem saiu da Saúde até dezembro, quem entrou em janeiro",
         (ate(r, "3"), x(r, "3"), ate(r, "6"), x(r, "6")) == (202612, False, 202701, True))
    caso("governo, Portal até janeiro: quem trocou de pasta segue no cargo, na pasta nova",
         x(r, "9") and r["9"]["cargo"] == "Ministro dos Transportes")
    caso("governo, Portal até janeiro: duas pastas novas não se confundem", x(r, "7") and x(r, "8") and ate(r, "7") == 202701)

    # a coleta não para com a legislatura: em abril, fevereiro publicado entra
    portal_fev = {**portal_jan, (2027, 2): depois}
    r = montar(portal_fev, datetime(2027, 4, 6, 12, 0, tzinfo=timezone.utc))
    caso("governo, abril de 2027: fevereiro entra (a coleta não para no fim da legislatura)", ate(r, "1") == 202702 and r["1"]["ultimo_mes_publicado"] == 202702)
    caso("governo, abril de 2027: ministro de pasta que acabou fica em janeiro, o mês em que saiu", ate(r, "5") == 202701 and not x(r, "5"))
    # quem ainda aparece no cadastro mais de 7 meses depois de sair (acertos) não volta ao cargo
    trocou = {**antes, "6": pessoa("ENTRA NA SAUDE", ("ministro", S, "01/02/2026"))}
    longa = {(2026, 1): antes, **{(2026, m): trocou for m in range(2, 12)}}
    r = montar(longa, datetime(2026, 12, 29, 12, 0, tzinfo=timezone.utc), com_saidas=False)
    caso("governo: 10 meses no cadastro depois da troca, e o último mês no cargo continua o de antes dela", ate(r, "3") == 202601 and not x(r, "3"))

    arq = Path(padronizar.REFERENCIA) / "executivo_saidas.json"
    linhas = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else None
    caso("saídas de ministros: o arquivo existe, e toda linha tem nome, dia e o link do Diário Oficial",
         linhas is not None and all(s.get("nome") and re.fullmatch(r"\d{4}-\d{2}-\d{2}", s.get("saida") or "")
                                    and re.match(r"https://(www\.)?in\.gov\.br/|https://www\.planalto\.gov\.br/", s.get("fonte") or "") for s in linhas))


def executar():
    falhas, total = [], 0

    def caso(nome, ok):
        nonlocal total
        total += 1
        if not ok:
            falhas.append(nome)

    _legislatura(caso)
    _posse_dados(caso)
    _posse_serie(caso)
    _posse_folha_estadual(caso)
    _posse_enderecos(caso)
    _posse_indice(caso)
    _indice_lei_citada(caso)
    _posse_valor(caso)
    _desde_do_valor(caso)
    _posse_outro_orgao(caso)
    _saida_so_mes(caso)
    _mato_grosso_pela_lei(caso)
    _recebe_incerto_e_a_folha(caso)
    _posse_notas(caso)
    _posse_obs(caso)
    _posse_folha(caso)
    _posse_bens(caso)
    _posse_bens_troca(caso)
    _posse_bens_sem_fonte(caso)
    _posse_bens_prazo(caso)
    _posse_fuso(caso)
    _posse_segurada(caso)
    _so_o_comando_segura(caso)
    _periodos_2027(caso)
    _governo_federal(caso)
    for f in falhas:
        print(f"FALHOU: {f}")
    print(f"Testes da troca de mandatos: {total - len(falhas)} de {total} certos")
    return not falhas


if __name__ == "__main__":
    sys.exit(0 if executar() else 1)
