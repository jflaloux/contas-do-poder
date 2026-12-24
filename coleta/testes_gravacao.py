"""Testes da gravação segura (util.gravar_csv, gravar_json, gravar_linhas e o registro da falha em onde.registrar), com
casos inventados numa pasta temporária. Não abre a internet nem mexe nos arquivos de dados.

    python3 -m coleta.testes_gravacao
"""
import json
import sys
import tempfile
from pathlib import Path

import pandas as pd

from . import onde, util


def _folha(meses, pessoas):
    """Uma folha inventada: cada mês com as pessoas dadas (lista de nomes ou número de pessoas)."""
    linhas = []
    for am in meses:
        nomes = pessoas if isinstance(pessoas, list) else [f"PESSOA {i}" for i in range(pessoas)]
        linhas += [{"ano": am // 100, "mes": am % 100, "nome": n, "valor": 1000.0} for n in nomes]
    return pd.DataFrame(linhas)


def executar():
    falhas, total = [], 0

    def caso(nome, obtido, esperado):
        nonlocal total
        total += 1
        ok = obtido == esperado
        print(f"{'ok ' if ok else 'ERRO'} {nome}: {obtido}" + ("" if ok else f" (esperado {esperado})"))
        if not ok:
            falhas.append(nome)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        arquivo_eventos, eventos = util._arquivo_eventos, util._eventos
        arquivo_coletas, lugar = onde._arquivo, onde.LUGAR
        util._arquivo_eventos = lambda lugar_: tmp / f"recusas_{lugar_}.json"
        onde._arquivo = lambda lugar_: tmp / f"coletas_{lugar_}.json"
        util._eventos = None
        try:
            arq = tmp / "folha.csv"
            meses = [202601, 202602, 202603]
            caso("arquivo anterior inexistente: grava", util.gravar_csv(_folha(meses, 30), arq), True)
            caso("mês novo: grava", util.gravar_csv(_folha(meses + [202604], 30), arq), True)
            caso("perda pequena normal (30 para 29 pessoas num mês): grava",
                 util.gravar_csv(pd.concat([_folha(meses, 30), _folha([202604], 29)]), arq), True)
            caso("vazio: recusa", util.gravar_csv(pd.DataFrame(columns=["ano", "mes", "nome", "valor"]), arq), False)
            caso("o arquivo anterior fica depois da recusa", len(pd.read_csv(arq)), 119)
            caso("perda parcial grande (um mês de 30 para 10 pessoas): recusa",
                 util.gravar_csv(pd.concat([_folha(meses, 30), _folha([202604], 10)]), arq), False)
            caso("um mês inteiro some: recusa", util.gravar_csv(_folha([202601, 202602, 202604], 30), arq), False)
            caso("redução com motivo: grava", util.gravar_csv(_folha(meses, 30), arq, motivo="teste: o mês 04 era cópia do 03"),
                 True)
            caso("perda de 2 pessoas num mês de 5 (abaixo do mínimo de 3): grava",
                 util.gravar_csv(_folha([202601], 5), tmp / "pequena.csv") and
                 util.gravar_csv(_folha([202601], 3), tmp / "pequena.csv"), True)
            r = tmp / "retrato.csv"
            util.gravar_csv(_folha([202608], 40), r)
            caso("retrato do último mês (08 vira 09, mesmas pessoas): grava", util.gravar_csv(_folha([202609], 40), r), True)
            caso("retrato com metade das pessoas: recusa", util.gravar_csv(_folha([202610], 20), r), False)
            sem_mes = tmp / "cadastro.csv"
            util.gravar_csv(pd.DataFrame({"id": range(50), "nome": [f"N{i}" for i in range(50)]}), sem_mes)
            caso("cadastro sem mês perdendo 30 de 50: recusa",
                 util.gravar_csv(pd.DataFrame({"id": range(20), "nome": [f"N{i}" for i in range(20)]}), sem_mes), False)
            pv = tmp / "presenca.csv"
            util.gravar_linhas(pv, ["data", "id_deputado"], [{"data": f"2026-0{m}-1{d}", "id_deputado": i}
                                                            for m in (3, 4) for d in range(3) for i in range(100)],
                               delimiter=";")
            caso("CSV com ; e mês pela data, um mês some: recusa",
                 util.gravar_linhas(pv, ["data", "id_deputado"], [{"data": f"2026-03-1{d}", "id_deputado": i}
                                                                  for d in range(3) for i in range(100)], delimiter=";"),
                 False)
            js = tmp / "camaras.json"
            p = [{"id": f"v{c}{i}", "cid": c, "n": "X"} for c in (1, 2) for i in range(40)]
            util.gravar_json(js, {"meta": {"cidades": {}}, "p": p})
            caso("JSON do site: uma cidade some: recusa", util.gravar_json(js, {"meta": {}, "p": [x for x in p if x["cid"] == 1]}),
                 False)
            caso("JSON do site: uma cidade com 1 pessoa a menos: grava", util.gravar_json(js, {"meta": {}, "p": p[:-1]}), True)
            caso("JSON: o novo não se lê: recusa", util.gravar_texto(js, "{quebrado", tipo="json"), False)
            caso("JSON: arquivo anterior intacto", len(json.loads(js.read_text())["p"]), 79)
            caso("nenhum arquivo temporário sobrou", sorted(x.name for x in tmp.glob(".novo.*")), [])
            ev = util.ler_recusas()
            caso("a recusa fica registrada para a situação", ev.get(util._rel(js), {}).get("estado"), "recusado")
            util.gravar_json(js, {"meta": {}, "p": p})
            caso("depois de gravar certo, o arquivo deixa de estar recusado", util.ler_recusas()[util._rel(js)]["estado"],
                 "aceito")
            # a fonte em coleta é marcada como falhando, sem erro, e o arquivo anterior fica
            onde.LUGAR = "brasil"
            f = tmp / "verba.csv"
            util.gravar_csv(_folha(meses, 30), f)
            with onde.registrar("vereadores", "teste"):
                util.gravar_csv(_folha(meses, 30).iloc[:0], f)
            item = onde.ler("brasil")["vereadores/teste"]
            caso("onde.registrar: falha anotada", (item.get("falhas"), item.get("ultimo_erro", "")[:31]),
                 (1, "Recusado por perda de cobertura"))
            with onde.registrar("vereadores", "teste"):
                util.gravar_csv(_folha(meses, 30), f)
            caso("onde.registrar: gravação certa zera as falhas", onde.ler("brasil")["vereadores/teste"].get("falhas"), 0)
            _viagens(tmp, caso)
            _tce_pe(tmp, caso)
            _tce_es(tmp, caso)
            _conteudo(tmp, caso)
            _juntos(tmp, caso)
            _tce_vazio(tmp, caso)
            _formatos(tmp, caso)
            _por_chave(tmp, caso)
            _bens_interior(tmp, caso)
            _nan(tmp, caso)
        finally:
            util._arquivo_eventos, util._eventos = arquivo_eventos, eventos
            onde._arquivo, onde.LUGAR = arquivo_coletas, lugar
            util._eventos = None
    print(f"{total - len(falhas)} de {total} casos certos")
    return 1 if falhas else 0


def _viagens(tmp, caso):
    """Viagens dos governadores: o estado com 1 viagem gravada não aceita 0, e o mês lido não avança."""
    from .viagens_governadores import comum as vg
    pasta, lidos = vg.PASTA, vg.LIDOS
    vg.PASTA, vg.LIDOS = tmp / "viagens", tmp / "viagens" / "lidos.json"
    try:
        v = {"id": "1", "inicio": "2026-03-02", "fim": "2026-03-04", "nome": "FULANO", "cargo": "Governador",
             "destino": "Brasília", "diarias": 100.0, "passagens": 0.0, "outros": 0.0, "devolucoes": 0.0, "obs": "",
             "fonte": "x"}
        vg.gravar("SP", [v])
        vg.LIDOS.write_text(json.dumps({"SP": 202601}))
        try:
            vg.gravar("SP", [])
            recusou = False
        except vg.MenosQueOGravado:
            recusou = True
        caso("viagens: 1 viagem gravada e a fonte traz 0: recusa", recusou, True)
        caso("viagens: a viagem continua gravada", len(vg.ler("SP")), 1)
        caso("viagens: o mês lido não avança", json.loads(vg.LIDOS.read_text())["SP"], 202601)
    finally:
        vg.PASTA, vg.LIDOS = pasta, lidos


def _tce_pe(tmp, caso):
    """TCE-PE: duas listas de nomes vazias (sem erro da página) não trocam a quantidade nem apagam os nomes gravados."""
    from .tce import comum as tc, pe
    nomes_ok = {"h1": [(f"VEREADOR {i}", "VEREADOR") for i in range(8)], "h2": [("VEREADOR 0", "PRESIDENTE DA CAMARA")]}
    leitura = {"nomes": nomes_ok}
    salvos = {k: getattr(pe, k) for k in ("unidades", "tabela", "nomes", "disponiveis")}
    pasta, blocos = tc.PASTA, tc.blocos_a_fazer
    tc.PASTA = tmp / "tce"
    pe.unidades = lambda: [(2600054, "Abreu e Lima", "camara", 1, 1)]
    pe.disponiveis = lambda: [202608]
    tc.blocos_a_fazer = lambda *a, **k: [(2600054, "camara", 202608)]
    pe.tabela = lambda cm, idu, am: (40, [("VEREADOR", 9, 90000.0, "h1"), ("PRESIDENTE DA CAMARA", 1, 15000.0, "h2")])
    pe.nomes = lambda href: leitura["nomes"][href]
    try:
        pe.coletar()
        q1 = pe.cargo.ler("PE").quantidade.tolist()
        n1 = len(pe.cargo.ler_nomes("PE"))
        leitura["nomes"] = {"h1": [], "h2": []}
        pe.coletar()
        caso("TCE-PE: listas de nomes vazias: a quantidade fica", (q1, pe.cargo.ler("PE").quantidade.tolist()), (q1, q1))
        caso("TCE-PE: listas de nomes vazias: os nomes gravados ficam", (n1, len(pe.cargo.ler_nomes("PE"))), (9, 9))
        leitura["nomes"] = {"h1": nomes_ok["h1"][:3], "h2": nomes_ok["h2"]}
        pe.coletar()
        caso("TCE-PE: lista com 3 nomes para 9 no cargo (incompleta): os nomes gravados ficam",
             len(pe.cargo.ler_nomes("PE")), 9)
    finally:
        for k, f in salvos.items():
            setattr(pe, k, f)
        tc.PASTA, tc.blocos_a_fazer = pasta, blocos


def _tce_es(tmp, caso):
    """TCE-ES: o arquivo de vínculo que vem só com o cabeçalho (ou sem um mês) não troca o extrato anterior."""
    from .tce import es
    arq = tmp / "vinculo-2026-1.eletivos.csv"
    linhas = [{"esfera": f"Cidade {c}", "ug": f"Câmara {c}", "ano_mes": m, "cargo": "VEREADOR", "nome": f"N{c}-{i}"}
              for m in (202601, 202602, 202603) for c in range(10) for i in range(9)]
    es.trocar_extratos("vinculo-2026-1", [(pd.DataFrame(linhas), arq)])
    antes = arq.read_text()
    for nome, df in (("só o cabeçalho", pd.DataFrame(columns=["esfera", "ug", "ano_mes", "cargo", "nome"])),
                     ("sem um mês", pd.DataFrame([l for l in linhas if l["ano_mes"] != 202603])),
                     ("sem 3 das 10 cidades num mês", pd.DataFrame([l for l in linhas if not (l["ano_mes"] == 202602 and
                                                                                          l["esfera"] in ("Cidade 1", "Cidade 2", "Cidade 3"))]))):
        try:
            es.trocar_extratos("vinculo-2026-1", [(df, arq)])
            recusou = False
        except RuntimeError:
            recusou = True
        caso(f"TCE-ES: vínculo {nome}: recusa e o extrato anterior fica", (recusou, arq.read_text() == antes), (True, True))


def _conteudo(tmp, caso):
    """O conteúdo, não só a contagem: valor que vira zero ou vazio, série esvaziada, cidade que some de dentro de "m"."""
    arq = tmp / "conteudo.csv"
    base = _folha([202601, 202602], 30)
    util.gravar_csv(base, arq)
    caso("valores: as mesmas pessoas e meses, com valor zero: recusa", util.gravar_csv(base.assign(valor=0.0), arq), False)
    caso("valores: as mesmas pessoas e meses, com valor vazio: recusa", util.gravar_csv(base.assign(valor=""), arq), False)
    caso("valores: um valor corrigido para zero (de 60): grava",
         util.gravar_csv(base.assign(valor=[0.0] + [1000.0] * 59), arq), True)
    js = tmp / "dados.json"
    p = [{"id": f"d{i}", "k": "d", "t": [[202601, 10.0]], "per": {"2026": {"g": 1}}} for i in range(40)]
    util.gravar_json(js, {"meta": {}, "p": p}, grupo="k")
    caso("JSON: séries \"t\" esvaziadas, as mesmas pessoas: recusa",
         util.gravar_json(js, {"meta": {}, "p": [{**x, "t": []} for x in p]}, grupo="k"), False)
    caso("JSON: \"per\" esvaziado, as mesmas pessoas: recusa",
         util.gravar_json(js, {"meta": {}, "p": [{**x, "per": {}} for x in p]}, grupo="k"), False)
    ce = tmp / "ce.json"
    m = {str(2300000 + i): {"ver": [["A", 1]], "pre": [["B", 2]]} for i in range(184)}
    util.gravar_json(ce, {"meta": {}, "m": m})
    caso("JSON: uma cidade some de dentro de \"m\": recusa",
         util.gravar_json(ce, {"meta": {}, "m": {k: v for k, v in m.items() if k != "2300005"}}), False)
    v = tmp / "vereadores_uf.json"
    cidades = {str(1200000 + i): [["N", "P", "F"]] * 9 for i in range(50)}
    util.gravar_json(v, cidades)
    caso("JSON: de 50 para 51 cidades (chaves com listas): grava",
         util.gravar_json(v, {**cidades, "1200999": [["N", "P", "F"]] * 9}), True)


def _juntos(tmp, caso):
    """Dados e controle juntos (gravar_varios): se os detalhes são recusados, o controle não avança."""
    det, ctl = tmp / "despesas.csv", tmp / "resumo.csv"
    util.gravar_varios([(_folha([202601, 202602], 30), det), (pd.DataFrame({"ano": [2026, 2026], "mes": [1, 2]}), ctl)])
    antes = ctl.read_text()
    ok = util.gravar_varios([(_folha([202601], 30), det), (pd.DataFrame({"ano": [2026] * 3, "mes": [1, 2, 3]}), ctl)])
    caso("juntos: detalhes recusados, o controle (gravado por último) não muda", (ok, ctl.read_text() == antes), (False, True))


def _tce_vazio(tmp, caso):
    """TCE: blocos lidos de novo que voltam vazios passam pela comparação, e os blocos não contam como lidos."""
    from .tce import comum as tc
    pasta = tc.PASTA
    tc.PASTA = tmp / "tce_vazio"
    try:
        linhas = [{"cod_ibge": 2900000 + c, "municipio": f"C{c}", "orgao": "camara", "ano_mes": 202601, "nome": f"V{c}-{i}",
                   "cargo": "VEREADOR", "papel": "vereador", "valor_bruto": 1000.0} for c in range(10) for i in range(9)]
        blocos = [{"cod_ibge": 2900000 + c, "orgao": "camara", "ano_mes": 202601, "linhas_fonte": 9, "pessoas": 9, "url": "x",
                   "lido_em": "2026-10-01T00:00"} for c in range(10)]
        tc.gravar("BA", linhas, blocos)
        fontes_antes = tc.pasta("BA").joinpath("fontes.csv").read_text()
        r = tc.gravar("BA", [], [{**b, "lido_em": "2026-10-04T00:00", "linhas_fonte": 0, "pessoas": 0} for b in blocos])
        caso("TCE: os blocos voltam vazios: recusa e as fontes (o controle) não mudam",
             (r, tc.pasta("BA").joinpath("fontes.csv").read_text() == fontes_antes), ((0, 0), True))
    finally:
        tc.PASTA = pasta


def _formatos(tmp, caso):
    """Arquivo corrompido, mês em outro formato e o grupo do dados.json para a situação."""
    import gzip
    a = tmp / "invalido.json"
    a.write_text("{quebrado")
    caso("JSON: o anterior e o novo inválidos: recusa", util.gravar_texto(a, "{também quebrado", tipo="json"), False)
    caso("JSON sem anterior e inválido: recusa", util.gravar_texto(tmp / "novo_invalido.json", "{x", tipo="json"), False)
    gz = tmp / "base.csv.gz"
    gz.write_bytes(b"\x1f\x8b isto nao e gzip")
    caso("gzip anterior corrompido: não derruba e grava", util.gravar_csv(_folha([202601], 30), gz), True)
    gz.write_bytes(gzip.compress(b"ano,mes,nome\n2026,1,A\n")[:15])
    util.gravar_csv(_folha([202601], 30), tmp / "bom.csv.gz")
    ruim = tmp / "bom.csv.gz"
    caso("gzip novo corrompido: recusa",
         util.gravar_com(ruim, lambda t: Path(t).write_bytes(b"\x1f\x8b corrompido"), tipo="csv"), False)
    m = tmp / "mes.csv"
    util.gravar_csv(pd.DataFrame({"ano": [2026] * 30, "mes": ["08"] * 30, "nome": [f"N{i}" for i in range(30)], "valor": 1.0}), m)
    caso("mês \"08\" vira \"2026-08\" na coluna do mês: grava",
         util.gravar_csv(pd.DataFrame({"ano": [2026] * 30, "mes": ["2026-08"] * 30, "nome": [f"N{i}" for i in range(30)],
                                       "valor": 1.0}), m), True)
    from . import situacao
    fontes = situacao._fontes_da_recusa("site/dados/dados.json", {"perdas": [["p/k=s", 105, 0, "itens"]]})
    caso("dados.json pelo tipo (grupo \"k\"): a recusa vai para o Senado na situação", fontes, ["federal/senado"])



def _nan(tmp, caso):
    """24/12/2026: o json.dumps do Python escreve NaN e Infinity (valor que falta numa conta do pandas), e o navegador não
    abre o arquivo (JSON.parse dá erro). A gravação recusa, nem com motivo, e o anterior fica; a fonte em coleta é marcada."""
    a = tmp / "nan" / "governadores.json"
    bom = {"e": [{"uf": "AC", "v": 1.5}, {"uf": "AL", "v": 2.5}]}
    caso("NaN: o JSON bom grava", util.gravar_json(a, bom), True)
    caso("NaN: o JSON com NaN é recusado", util.gravar_json(a, {"e": [{"uf": "AC", "v": float("nan")}, {"uf": "AL", "v": 2.5}]}),
         False)
    caso("NaN: o anterior fica", json.loads(a.read_text(encoding="utf-8")), bom)
    caso("NaN: a recusa vai para a situação", (util.ler_recusas().get(util._rel(a)) or {}).get("estado"), "recusado")
    caso("NaN: o texto da recusa diz o motivo", "NaN no arquivo" in (util.ler_recusas().get(util._rel(a)) or {}).get("texto", ""),
         True)
    caso("NaN: nem com motivo", util.gravar_json(a, {"e": [{"uf": "AC", "v": float("nan")}]}, motivo="teste: redução"), False)
    caso("NaN: Infinity também", util.gravar_json(a, {"e": [{"uf": "AC", "v": float("inf")}, {"uf": "AL", "v": 2.5}]},
                                                  compacto=False, indent=1), False)
    caso("NaN: -Infinity também", util.gravar_texto(a, '{"e": [{"uf": "AC", "v": -Infinity}, {"uf": "AL", "v": 2.5}]}', tipo="json"),
         False)
    caso("NaN: o anterior continua o bom", json.loads(a.read_text(encoding="utf-8")), bom)
    sem = tmp / "nan" / "novo.json"
    caso("NaN: sem anterior, não grava", (util.gravar_json(sem, {"v": float("nan")}), sem.exists()), (False, False))
    caso("NaN: o texto \"NaN\" dentro de uma string não é recusa", util.gravar_json(sem, {"n": "NaN", "t": "Infinity"}), True)
    # o anterior com NaN (gravado antes desta regra) dá lugar ao novo certo
    a.write_text('{"e": [{"uf": "AC", "v": NaN}]}', encoding="utf-8")
    caso("NaN: o anterior com NaN é trocado pelo novo certo", util.gravar_json(a, bom), True)
    # por parte e por chave: o arquivo inteiro é recusado
    pp = tmp / "nan" / "camaras.json"
    p = [{"id": f"v{c}{i}", "cid": c, "n": "X"} for c in (1, 2) for i in range(5)]
    util.gravar_json_por_parte(pp, {"meta": {"cidades": {}}, "p": p})
    caso("NaN: por parte, recusa", util.gravar_json_por_parte(pp, {"meta": {"cidades": {}}, "p": p + [{"id": "x", "cid": 1, "v": float("nan")}]}),
         False)
    caso("NaN: por parte, nem com motivo",
         util.gravar_json_por_parte(pp, {"meta": {"cidades": {}}, "p": p + [{"id": "x", "cid": 1, "v": float("nan")}]},
                                    motivo="teste"), False)
    caso("NaN: por parte, o anterior fica", len(json.loads(pp.read_text(encoding="utf-8"))["p"]), 10)
    pc = tmp / "nan" / "ce.json"
    util.gravar_json_por_chave(pc, {"m": {"1": [{"v": 1}], "2": [{"v": 2}]}})
    caso("NaN: por chave, recusa", util.gravar_json_por_chave(pc, {"m": {"1": [{"v": float("nan")}], "2": [{"v": 2}]}}), False)
    caso("NaN: por chave, o anterior fica", json.loads(pc.read_text(encoding="utf-8")), {"m": {"1": [{"v": 1}], "2": [{"v": 2}]}})
    # a fonte em coleta fica marcada (onde.registrar), sem erro
    with onde.registrar("governadores", "teste_nan"):
        util.gravar_json(a, {"e": [{"uf": "AC", "v": float("nan")}, {"uf": "AL", "v": 2.5}]})
    item = onde.ler(onde.LUGAR)["governadores/teste_nan"]
    caso("NaN: a fonte em coleta fica com a falha", (item.get("falhas"), "NaN no arquivo" in item.get("ultimo_erro", "")), (1, True))
    caso("NaN: nenhum temporário sobrou", sorted(x.name for x in (tmp / "nan").glob(".novo.*")), [])


def _por_chave(tmp, caso):
    """util.gravar_json_por_chave: cada chave de "m" é uma parte (as cidades dos bens do interior)."""
    from unittest import mock
    from . import conferir
    arq = tmp / "por_chave.json"
    nomes = lambda *ns: {n: [2024, 1000, 1] for n in ns}
    util.gravar_json(arq, {"meta": {"x": 1}, "m": {"1": nomes(*"ABCDEF"), "2": nomes(*"GHIJK"), "3": nomes(*"LM")}})
    rel = util._rel(arq)
    novo = {"meta": {"x": 2}, "m": {"1": nomes(*"ABC"), "2": nomes(*"GHIJKN"), "3": nomes(*"LMO")}}
    caso("por chave: uma cidade perde 3 de 6 nomes, sem prova: grava as outras", util.gravar_json_por_chave(arq, novo), True)
    d = json.loads(arq.read_text())
    caso("por chave: a cidade sem prova fica com a parte anterior", sorted(d["m"]["1"]), list("ABCDEF"))
    caso("por chave: as outras cidades e o meta entram", (sorted(d["m"]["2"]), sorted(d["m"]["3"]), d["meta"]["x"]),
         (list("GHIJKN"), list("LMO"), 2))
    ev = util.ler_recusas()
    caso("por chave: a recusa da cidade vai para a situação com \"#m=\"",
         (ev.get(f"{rel}#m=1", {}).get("estado"), ev.get(f"{rel}#m=1", {}).get("texto"), rel in ev),
         ("recusado", "m/1: 6 para 3 itens", False))
    caso("por chave: a parte recusada existe no arquivo (util.parte_no_arquivo)",
         (util.parte_no_arquivo(f"{arq}#m=1"), util.parte_no_arquivo(f"{arq}#m=9")), (True, False))
    vistos = []
    prova = lambda k, antes, depois: vistos.append((k, sorted(antes), sorted(depois))) or "os 3 saíram do cargo (teste)"
    caso("por chave: com o motivo da parte, a redução entra", util.gravar_json_por_chave(arq, novo, motivo_da_parte=prova), True)
    caso("por chave: o motivo recebe a cidade, a parte anterior e a nova", vistos, [("1", list("ABCDEF"), list("ABC"))])
    caso("por chave: a cidade aceita deixa de estar recusada",
         (sorted(json.loads(arq.read_text())["m"]["1"]), util.ler_recusas()[f"{rel}#m=1"]["estado"]), (list("ABC"), "aceito"))
    sem = {"meta": {}, "m": {"2": nomes(*"GHIJKN"), "3": nomes(*"LMO")}}
    caso("por chave: a cidade que some sem prova fica", (util.gravar_json_por_chave(arq, sem),
                                                        sorted(json.loads(arq.read_text())["m"])), (True, ["1", "2", "3"]))
    outro = tmp / "por_chave_outro.json"
    util.gravar_json(outro, {"meta": {}, "m": {"1": nomes(*"AB")}, "e": {"a": nomes(*"ABCD"), "b": nomes(*"EF")}})
    caso("por chave: perda fora das partes (outro dicionário): recusa o arquivo",
         (util.gravar_json_por_chave(outro, {"meta": {}, "m": {"1": nomes(*"ABC")}, "e": {"b": nomes(*"EF")}}),
          sorted(json.loads(outro.read_text())["m"]["1"])), (False, ["A", "B"]))
    caso("por chave: nenhum arquivo temporário sobrou", sorted(x.name for x in tmp.glob(".novo.*")), [])
    # os lugares segurados pela montagem (conferir.checagens_segurados) são só os das Câmaras, Prefeituras e Assembleias
    eventos = {"site/dados/bens-interior/ce.json#m=2304269": {"estado": "recusado", "quando": "2026-12-22T10:00:00"},
               "site/dados/camaras.json#cid=2611606": {"estado": "recusado", "quando": "2026-12-22T10:00:00"}}
    with mock.patch.object(util, "ler_recusas", lambda: eventos), mock.patch.object(util, "parte_no_arquivo", lambda *a: True):
        caso("conferir: a cidade dos bens do interior não conta como lugar segurado pela montagem",
             [a for a, _ in conferir.partes_recusadas()], ["site/dados/camaras.json#cid=2611606"])
    from . import situacao
    caso("situação: a cidade segurada dos bens do interior aparece na fonte do interior da UF (tce/ce)",
         situacao._fontes_da_recusa("site/dados/bens-interior/ce.json#m=2304269",
                                    {"perdas": [["m/2304269", 15, 10, "itens"]]}), ["tce/ce"])


def _bens_interior(tmp, caso):
    """bens.exportar_site: os bens do interior por cidade, com a prova de que quem saiu não está mais no cargo pela folha da
    própria fonte (bens._prova_fora_do_cargo). Cidades e nomes inventados."""
    import csv
    from collections import Counter
    from datetime import date
    from unittest import mock
    from . import bens as B
    pasta = tmp / "bens"
    site = pasta / "site"
    (site / "interior").mkdir(parents=True)
    (site / "bens-interior").mkdir()
    campos = ["chave", "grupo", "uf", "ano", "sq", "cargo_tse", "ue", "municipio", "itens", "total", *B.GRUPOS, "link", "de", "ate"]
    reg = [2024, 1000, 1, 1000, 0, 0, 0, 0, "1", "1"]

    def rodada(bens_por_cidade, interior):
        with open(pasta / "declaracoes.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=campos)
            w.writeheader()
            for cid, ns in bens_por_cidade.items():
                for n in ns:
                    w.writerow({"chave": f"{cid}|{n}", "grupo": "vereadores do interior", "uf": "XX", "ano": 2024, "sq": "1",
                                "cargo_tse": "13", "ue": "1", "municipio": "X", "itens": 1, "total": 1000, "imoveis": 1000,
                                "veiculos": 0, "aplicacoes": 0, "participacoes": 0, "outros": 0, "link": "", "de": "", "ate": ""})
        (site / "interior" / "xx.json").write_text(json.dumps({"meta": {}, "m": {
            cid: {"uc": 202610, "v": [{"n": n, "x": x} for n, x in v]} for cid, v in interior.items()}}), encoding="utf-8")
        with mock.patch.object(B, "_cadeiras", lambda: Counter({"1": 4, "2": 5, "3": 3})):
            B.exportar_site(date(2026, 12, 22), pasta, site)
        return {cid: sorted(ns) for cid, ns in json.loads((site / "bens-interior" / "xx.json").read_text())["m"].items()}

    (site / "bens-interior" / "xx.json").write_text(json.dumps({"meta": {}, "m": {
        "1": {n: reg for n in "ABCEFG"}, "2": {n: reg for n in "PQRST"}, "3": {n: reg for n in "UV"}}}), encoding="utf-8")
    rel = util._rel(site / "bens-interior" / "xx.json")
    no = lambda ns, x=1: [(n, x) for n in ns]
    # cidade 1: E, F e G saíram do cargo (x = 0) e a folha tem os 4 no cargo; cidade 2: R, S e T continuam no cargo
    r = rodada({"1": "ABC", "2": "PQ", "3": "UVW"},
               {"1": no("ABCD") + no("EFG", 0), "2": no("PQRST"), "3": no("UVW")})
    caso("bens do interior: quem saiu do cargo pela folha da fonte sai da lista (a redução entra)", r["1"], list("ABC"))
    caso("bens do interior: quem continua no cargo pela folha não sai (a cidade fica com a parte anterior)", r["2"], list("PQRST"))
    caso("bens do interior: a cidade sem perda entra", r["3"], list("UVW"))
    ev = util.ler_recusas()
    caso("bens do interior: só a cidade sem prova fica recusada",
         sorted(k.split("#")[1] for k, e in ev.items() if k.startswith(rel + "#") and e["estado"] == "recusado"), ["m=2"])
    r = rodada({"1": "ABC", "2": "PQ", "3": "UVW"}, {"1": no("ABCD") + no("EFG", 0), "2": no("PQ") + no("RST", 0), "3": no("UVW")})
    caso("bens do interior: folha do último mês com menos vereadores que as cadeiras não prova (2 de 5)", r["2"], list("PQRST"))
    r = rodada({"1": "ABC", "2": "PQ", "3": "UVW"},
               {"1": no("ABCD") + no("EFG", 0), "2": no("PQXYZ") + no("RS", 0), "3": no("UVW")})
    caso("bens do interior: quem saiu sem estar na folha da fonte (T) não prova", r["2"], list("PQRST"))
    r = rodada({"1": "ABC", "2": "PQXY", "3": "UVW"},
               {"1": no("ABCD") + no("EFG", 0), "2": no("PQXYZ") + no("RST", 0), "3": no("UVW")})
    caso("bens do interior: com a prova, a cidade entra e deixa de estar recusada",
         (r["2"], util.ler_recusas()[f"{rel}#m=2"]["estado"]), (list("PQXY"), "aceito"))
    # interior-cargo (ES, PE, RJ): a lista de nomes do último mês (ps) de cada cargo e as cadeiras (cad)
    (site / "interior-cargo").mkdir()
    (site / "interior-cargo" / "yy.json").write_text(json.dumps({"meta": {}, "m": {
        "5": {"cad": 3, "c": {"pm": 202610, "ps": [{"n": "A"}, {"n": "Bê", "nc": "B"}, {"n": "C"}]},
              "pf": {"pm": 202609, "ps": [{"n": "P", "nc": "P"}]}, "vp": {"pm": 202609, "ps": [{"n": "V", "nc": "V"}]}},
        "6": {"cad": 3, "c": {"pm": 202610, "ps": [{"n": "A"}, {"n": "B"}]}},
        "7": {"cad": 3, "c": {"pm": 202610, "ps": [{"n": "A"}, {"n": "B"}, {"n": "C"}]},
              "pf": {"pm": 202610, "ps": []}, "vp": {"pm": 202610, "ps": [{"n": "V", "nc": "V"}]}},
        "8": {"cad": 3, "c": {"pm": 202610, "ps": [{"n": "A"}, {"n": "B"}, {"n": "C"}]},
              "pf": {"pm": 202610, "ps": [{"n": "P", "nc": "P"}]}},
        "9": {"cad": 3, "c": {"pm": 202610, "ps": [{"n": "A"}, {"n": "B"}, {"n": "C"}]},
              "pf": {"pm": 202610, "ps": [{"n": "Pe Dr O"}]}, "vp": {"pm": 202610, "ps": [{"n": "V", "nc": "V"}]}}}}),
        encoding="utf-8")
    with mock.patch.object(B, "_cadeiras", lambda: Counter()):
        prova = B._prova_fora_do_cargo(site, "yy")
        caso("bens do interior, valor por cargo: quem não está na lista do último mês de nenhum cargo saiu",
             prova("5", dict.fromkeys("ABCDEF"), dict.fromkeys("ABC")),
             "3 saíram da lista e não estão no cargo pela folha da própria fonte (10/2026; 3 vereadores no cargo, 3 cadeiras; "
             "prefeito e vice no cargo pela folha da Prefeitura (09/2026))")
        # 23/12/2026: a lista não diz o cargo de quem saiu; com a lista do prefeito ou a do vice vazia (a folha da Prefeitura
        # que veio sem eles), quem saiu pode ser o prefeito ou o vice, e a folha da Câmara não prova nada sobre eles
        caso("bens do interior, valor por cargo: lista do prefeito vazia (mesmo mês da Câmara) não prova",
             prova("7", dict.fromkeys("ABCDE"), dict.fromkeys("ABC")), None)
        caso("bens do interior, valor por cargo: sem a lista do vice não prova",
             prova("8", dict.fromkeys("ABCDE"), dict.fromkeys("ABC")), None)
        caso("bens do interior, valor por cargo: o prefeito na lista sem o nome civil (nc) não prova (pode ser quem saiu, "
             "com o nome estragado)", prova("9", dict.fromkeys(["A", "B", "C", "Pedro"]), dict.fromkeys("ABC")), None)
        # revisão de 12/2026: quem saiu e foi candidato a vereador em 2024 na cidade (o cargo da candidatura do registro)
        # se prova pela Câmara, sem a lista da Prefeitura; quem foi candidato a prefeito ou vice, ou de cargo desconhecido, não
        com_cargo = lambda **sq: {n: [2024, 1000, 1, 1000, 0, 0, 0, 0, "1", s] for n, s in sq.items()}
        with mock.patch.object(B, "_cargos_2024", {"YY": {"s13": "13", "s11": "11"}}):
            caso("bens do interior, valor por cargo: o candidato a vereador que saiu se prova pela Câmara, mesmo com o "
                 "prefeito sem o nome civil", prova("9", {**dict.fromkeys("ABC"), **com_cargo(D="s13")}, dict.fromkeys("ABC")),
                 "1 saiu da lista e não está no cargo pela folha da própria fonte (10/2026; 3 vereadores no cargo, 3 cadeiras)")
            caso("bens do interior, valor por cargo: o candidato a prefeito que saiu ainda precisa da lista da Prefeitura",
                 prova("9", {**dict.fromkeys("ABC"), **com_cargo(D="s11")}, dict.fromkeys("ABC")), None)
            caso("bens do interior, valor por cargo: candidatura sem cargo conhecido precisa da lista da Prefeitura",
                 prova("9", {**dict.fromkeys("ABC"), **com_cargo(D="s99")}, dict.fromkeys("ABC")), None)
            caso("bens do interior, valor por cargo: um vereador e um prefeito saindo juntos precisam da Prefeitura",
                 prova("9", {**dict.fromkeys("ABC"), **com_cargo(D="s13", E="s11")}, dict.fromkeys("ABC")), None)
        caso("bens do interior, valor por cargo: quem está na lista (pelo nome civil, nc) não saiu",
             prova("5", dict.fromkeys("ABDEF"), dict.fromkeys("A")), None)
        caso("bens do interior, valor por cargo: o prefeito na lista do cargo dele não saiu",
             prova("5", dict.fromkeys("ACDEP"), dict.fromkeys("AC")), None)
        caso("bens do interior, valor por cargo: lista do último mês menor que as cadeiras não prova",
             prova("6", dict.fromkeys("ABDEF"), dict.fromkeys("AB")), None)
        caso("bens do interior: UF sem o arquivo da fonte não prova",
             B._prova_fora_do_cargo(site, "zz")("1", dict.fromkeys("ABCD"), {}), None)

    # interior (CE, PB): o prefeito e o vice que saíram se provam pela folha da Prefeitura (outra pessoa com x = 1 no mesmo
    # bloco, no último mês dela), nunca só pela da Câmara (23/12/2026)
    def interior_pref(v, pf, vp):
        # (nome na folha, x) ou (nome na folha, x, nome civil do TSE): sem o terceiro, nc = o nome na folha
        pessoa = lambda t: {"n": t[0], "x": t[1], "nc": t[2] if len(t) > 2 else t[0]}
        (site / "interior" / "xp.json").write_text(json.dumps({"meta": {}, "m": {"4": {
            "uc": "202610", "up": "202610", "v": [{"n": n, "x": x} for n, x in v],
            "pf": [pessoa(t) for t in pf], "vp": [pessoa(t) for t in vp]}}}), encoding="utf-8")
        with mock.patch.object(B, "_cadeiras", lambda: Counter({"4": 3})):
            return B._prova_fora_do_cargo(site, "xp")
    camara = no("ABC")
    antes = dict.fromkeys(["A", "B", "C", "Pref", "Vice"])
    caso("bens do interior: o prefeito com x = 0 e ninguém no cargo na folha da Prefeitura (veio sem ele) não prova",
         interior_pref(camara, [("Pref", 0)], [("Vice", 1)])("4", antes, dict.fromkeys(["A", "B", "C", "Vice"])), None)
    caso("bens do interior: o prefeito que saiu, com outro prefeito no cargo pela folha da Prefeitura, prova",
         interior_pref(camara, [("Pref", 0), ("Novo", 1)], [("Vice", 1)])("4", antes, dict.fromkeys(["A", "B", "C", "Novo", "Vice"])),
         "1 saiu da lista e não está no cargo pela folha da própria fonte (10/2026; 3 vereadores no cargo, 3 cadeiras; prefeito "
         "no cargo pela folha da Prefeitura (10/2026))")
    # 23/12/2026 (Granjeiro, Pacatuba e Tabuleiro do Norte, CE): o "outro" no cargo é a mesma pessoa, com o nome estragado
    # na folha e sem o nome civil do TSE
    larissa = "Larissa Souza Torres Camurca"
    antes_l = dict.fromkeys(["A", "B", "C", "Vice", larissa])
    caso("bens do interior: o outro prefeito no cargo sem o nome civil (nc) não prova (pode ser quem saiu, com o nome "
         "estragado)", interior_pref(camara, [("Larissa Camurca", 0, larissa), ("Larissa Souza Torres Camur A", 1, None)],
                                     [("Vice", 1)])("4", antes_l, dict.fromkeys(["A", "B", "C", "Vice"])), None)
    caso("bens do interior: o outro prefeito com o mesmo nome na folha de quem saiu não prova",
         interior_pref(camara, [("Larissa Camurca", 0, larissa), (larissa, 1, "Outra Pessoa")], [("Vice", 1)])(
             "4", antes_l, dict.fromkeys(["A", "B", "C", "Vice"])), None)
    caso("bens do interior: o outro prefeito no cargo com o nome civil diferente prova",
         bool(interior_pref(camara, [("Larissa Camurca", 0, larissa), ("Outra", 1, "Outra Pessoa")], [("Vice", 1)])(
             "4", antes_l, dict.fromkeys(["A", "B", "C", "Vice"]))), True)
    caso("bens do interior: o vice que saiu sem outro vice no cargo na folha da Prefeitura não prova",
         interior_pref(camara, [("Pref", 1)], [("Vice", 0)])("4", antes, dict.fromkeys(["A", "B", "C", "Pref"])), None)
    caso("bens do interior: o vereador que saiu se prova pela Câmara, mesmo com o cargo de vice vago",
         bool(interior_pref(camara + no("D", 0), [("Pref", 1)], [("Vice", 0)])(
             "4", dict.fromkeys(["A", "B", "C", "D", "Pref"]), dict.fromkeys(["A", "B", "C", "Pref"]))), True)


if __name__ == "__main__":
    sys.exit(executar())
