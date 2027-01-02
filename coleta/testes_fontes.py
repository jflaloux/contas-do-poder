"""Testes de leitura de formatos de fontes que já mudaram sem aviso (com texto inventado, sem rede).

    python3 -m coleta.testes_fontes
"""
import sys

import pandas as pd

from . import padronizar
from .assembleias import ms

CABECALHO = "Deputado;Ano;Mês;Categoria;CPF/CNPJ;Fornecedor;Documento;Emissão;\"Valor (R$)\";Comprovante"
LINHA = '"DEP. FULANO";2026;Janeiro;"Combustível";16.551.514/0001-75;"Posto";NF 1;02/01/2026;"1.234,50";http://x'


def executar():
    falhas, total = [], 0

    def caso(nome, ok):
        nonlocal total
        total += 1
        if not ok:
            falhas.append(nome)

    antigo = ms._registros(f"{CABECALHO}\n{LINHA}\n")
    caso("Alems: formato antigo (sem cabeçalho de título)", len(antigo) == 1 and antigo[0]["Ano"] == "2026")
    novo = ms._registros('"Portal da Transparência da Assembleia Legislativa de Mato Grosso do Sul"\n"CEAP — Cota do Exercício da Atividade Parlamentar"\n'
                         '"Gerado em 07/10/2026 às 15:56 (horário de Mato Grosso do Sul)"\n"Filtros aplicados: Período: 2026 (todos os meses)"\n\n'
                         f"{CABECALHO}\n{LINHA}\n{LINHA}\n")
    caso("Alems: formato de 07/10/2026 (5 linhas antes das colunas)", len(novo) == 2 and novo[0]["Fornecedor"] == "Posto")
    caso("Alems: arquivo sem a linha de colunas não quebra a leitura", ms._registros("só um aviso\n") == [])
    # cota da Câmara completada pelo total mensal do site (padronizar.completar_cota_com_site)
    compl = "COMPLEMENTAÇÃO DO AUXÍLIO-MORADIA"
    # deputado 1: jan a jul batem com o site (complementação de 1.000 que vira positiva no arquivo tratado); ago com SIGEPA a mais;
    #   set com créditos (site 500 abaixo); deputado 2: o site fica 300 abaixo todo mês (consulta que omite um tipo): não confiável
    linhas = []
    for mes in range(1, 13):
        linhas += [(1, 2025, mes, "COMBUSTÍVEIS", 10000.0), (1, 2025, mes, compl, 1000.0), (2, 2025, mes, "COMBUSTÍVEIS", 20000.0)]
    cota = pd.DataFrame(linhas, columns=["id_deputado", "ano", "mes", "tipo", "valor"])
    # total do site = arquivo com a complementação positiva (consulta nova da Câmara, desde 11/2026)
    site_linhas = []
    for mes in range(1, 13):
        t1 = 11000.0 + (3000.0 if mes == 8 else 0) - (500.0 if mes == 9 else 0)
        site_linhas += [(1, 2025, mes, t1), (2, 2025, mes, 19700.0 - (500.0 if mes == 9 else 0))]
    site = pd.DataFrame(site_linhas, columns=["id_deputado", "ano", "mes", "total_site"])
    r = padronizar.completar_cota_com_site(cota, site, {1: "a", 2: "b"})
    por = {(i, a, m): v for i, a, m, _, v in r}
    caso("cota: meses em que o site e o arquivo concordam (com a complementação positiva nos dois) não ganham linha", (1, 2025, 3) not in por)
    caso("cota: mês com passagem a mais no site é completado", por.get((1, 2025, 8)) == 3000.0)
    caso("cota: crédito só no site (depois de ago/2025) desconta quando o deputado é confiável", por.get((1, 2025, 9)) == -500.0)
    caso("cota: deputado com diferença fixa antes da lacuna não é confiável: sem desconto", (2, 2025, 9) not in por and (2, 2025, 10) not in por)
    caso("cota: antes da lacuna, diferença negativa nunca desconta", all(k[2] >= 8 for k, v in por.items() if v < 0))
    # a mesma conta sem a complementação, com o site abaixo antes de ago/2025: nada
    s0 = pd.DataFrame([(3, 2025, 3, 5000.0)], columns=["id_deputado", "ano", "mes", "total_site"])
    c0 = pd.DataFrame([(3, 2025, 3, "COMBUSTÍVEIS", 6000.0)], columns=["id_deputado", "ano", "mes", "tipo", "valor"])
    caso("cota: site abaixo do arquivo antes da lacuna é ignorado", padronizar.completar_cota_com_site(c0, s0, {3: "c"}) == [])
    # mês só com crédito: a consulta mensal do site mostra o total sem o sinal (Euclydes Pettersen, jun/2025: 1.413,02 no mês,
    # -1.413,02 no detalhe); até 12/2026, a diferença de 2.826,04 virava gasto. Deputado 4: jun e out só com crédito, e um
    # crédito do SIGEPA só no site em set (continua confiável: os meses de jan a jul batem)
    c4 = pd.DataFrame([(4, 2025, m, "COMBUSTÍVEIS", 2000.0) for m in range(1, 13) if m not in (6, 10)]
                      + [(4, 2025, 6, "PASSAGEM AÉREA - SIGEPA", -1413.02), (4, 2025, 10, "PASSAGEM AÉREA - SIGEPA", -300.0)],
                      columns=["id_deputado", "ano", "mes", "tipo", "valor"])
    s4 = pd.DataFrame([(4, 2025, m, 1413.02 if m == 6 else 300.0 if m == 10 else 1500.0 if m == 9 else 2000.0) for m in range(1, 13)],
                      columns=["id_deputado", "ano", "mes", "total_site"])
    por4 = {(i, a, m): v for i, a, m, _, v in padronizar.completar_cota_com_site(c4, s4, {4: "d"})}
    caso("cota: mês só com crédito, que o site mostra sem o sinal, fica com a soma dos arquivos (antes e depois de ago/2025)",
         (4, 2025, 6) not in por4 and (4, 2025, 10) not in por4)
    caso("cota: o deputado com mês só de crédito continua confiável (o crédito só no site desconta)",
         abs(por4.get((4, 2025, 9), 0) + 500.0) < 0.005)
    caso("cota: total do site sem o sinal só vale quando bate com a soma dos arquivos com o sinal trocado",
         padronizar.total_do_site(1413.02, -1413.02) == -1413.02 and padronizar.total_do_site(900.0, -1413.02) == 900.0
         and padronizar.total_do_site(1413.02, 1413.02) == 1413.02)

    # fornecedor pessoa física: o nome nunca vai para o site (08/10/2026: desde 01/10, o CPF tirado deixava o documento
    # vazio, e o site mostrava o nome de quem não tinha CNPJ)
    from .assembleias import ro
    from .vereadores import comum as vc

    def cpf_inventado(base9):
        """Os 11 algarismos de um CPF inventado (os 9 de base e os dois verificadores calculados), sem número no arquivo."""
        d = [int(c) for c in base9]
        for n in (9, 10):
            d.append(sum(d[i] * (n + 1 - i) for i in range(n)) * 10 % 11 % 10)
        return "".join(map(str, d))
    cpf = cpf_inventado("011122233")  # começa com zero: sem ele, fica com 10 algarismos
    caso("mascarar: CPF vira a marca PF", vc.mascarar(f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}") == "PF" and vc.mascarar("***.111.222-**") == "PF")
    caso("mascarar: CNPJ fica e vazio fica vazio", vc.mascarar("12.345.678/0001-90") == "12.345.678/0001-90" and vc.mascarar("") == "")
    # nomes inventados, com as mesmas armadilhas dos nomes reais: sobrenome que é palavra de empresa ("Câmara", "Sá", "Mei")
    pf = [("PF", "XYZ COMERCIAL LTDA"), ("***.111.222*-**", "Fulano"), (cpf, "Fulano"), ("", "Carlos Pereira"),
          ("", "Fulana Câmara da Costa"), ("", "MARIA NOGUEIRA SÁ DE ALMEIDA"), ("", "REGINA MARIA MEI SOUZA"),
          ("", "TAXI - JOSE DA SILVA"), ("", "Fulano de Tal e Beltrana de Tal - SEI 26.0.000012345-6"), (None, "José")]
    caso("pessoa física: sem CNPJ e com nome de pessoa, ou com CPF, não mostra o nome", all(vc.fornecedor_pf(d, n) for d, n in pf))
    empresas = [("12.345.678/0001-90", "Fulano de Tal"), ("1234567800019", "X"), ("", "ABC VEÍCULOS LTDA"), ("", "Energia DistribuiçãoS/A"),
                ("", "Prefeitura Municipal de Exemplo"), ("", "ZOOM COMMUNICATIONS INC"), ("", "Silva & Souza Ltda 10.111.222/0001 50")]
    caso("empresa: com CNPJ, ou sem CNPJ e com nome de empresa, mostra o nome", not any(vc.fornecedor_pf(d, n) for d, n in empresas))
    caso("nome sem o começo de um CPF", vc.sem_cpf_curto(f"Fulana de Tal {cpf[:9]}") == "Fulana de Tal"
         and vc.sem_cpf_curto("XYZ LTDA 1112223000144") == "XYZ LTDA 1112223000144" and vc.empresa(f"Fulano Silva {cpf[1:]}") == "Fulano Silva")
    caso("Alero: nome e documento do prestador", ro._prestador("XYZ LTDA ME 1112223000144 AVENIDA BRASIL 352 - Cacoal - RO")
         == ("XYZ LTDA ME", "1112223000144") and ro._prestador(f"FULANO SILVA {cpf[1:]} AV. BRASIL") == ("FULANO SILVA", "PF")
         and ro._prestador("FULANO ***.111.222*-** RUA X") == ("FULANO", "PF"))
    ver = pd.DataFrame([{"codigo": 1, "nome": "Ver A", "nome_civil": "", "partido": "", "genero": "M", "eleito": "eleito", "pagina": ""}])
    mand = pd.DataFrame([{"codigo": 1, "inicio": "2025-01-01", "fim": ""}])
    desp = pd.DataFrame([(2025, 1, 1, "Aluguel", "Maria da Silva Souza", "", 1000.0), (2025, 1, 1, "Aluguel", "Beltrano Souza", "PF", 900.0),
                         (2025, 1, 1, "Combustível", "Posto Bom Ltda", "", 500.0), (2025, 1, 1, "Assessoria", "Fulano de Tal", "12.345.678/0001-90", 800.0)],
                        columns=["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"])
    tipos = vc.Tipos()
    _, ps = vc.montar({"cod": 1, "n": "Teste", "uf": "XX", "casa": "Câmara", "inicio": 202501, "ultimo_mes": 202501}, tipos, ver, mand, despesas=desp)
    nomes = [tipos.lista[i] for i, _ in ps[0]["dt"]["leg"]["fornecedores"]]
    caso("montar: o site mostra 'Pessoa física' e nunca o nome de quem não tem CNPJ",
         "Pessoa física" in nomes and "Posto Bom Ltda" in nomes and "Fulano de Tal" in nomes
         and not any(n in tipos.lista for n in ("Maria da Silva Souza", "Beltrano Souza")))
    # 18/12/2026: mês no cargo com a verba ainda não publicada (Alerj): conta no salário, fica fora da média da verba e vai
    # para o site em "va"
    desp2 = pd.DataFrame([(2025, 1, 1, "Aluguel", "Posto Bom Ltda", "", 1000.0)],
                         columns=["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"])
    _, ps = vc.montar({"cod": 1, "n": "Teste", "uf": "XX", "casa": "Câmara", "inicio": 202501, "ultimo_mes": 202503,
                       "subsidio": [[202501, 3100.0]], "verba_pendente": {1: [202502, 202503]}}, vc.Tipos(), ver, mand, despesas=desp2)
    leg = ps[0]["per"]["leg"]
    caso("montar: mês com a verba pendente conta no salário e fica fora da média da verba",
         leg["m"] == 3 and leg["mc"] == 1 and abs(leg["g"] - 9300) < 1 and abs(leg["c"] - 1000) < 0.01 and ps[0]["va"] == [202502, 202503])
    # 19/12/2026: o mês do equivalente a até 2 dias (fora_da_media) fica no total e fora das médias (o valor vai em gf, cf e
    # catsf, que o site desconta antes de dividir); a observação da pessoa (obs)
    ganha_fm = pd.DataFrame([(2025, m, 1, "salario", v) for m, v in ((1, 3100.0), (2, 3100.0), (3, 100.0))],
                            columns=["ano", "mes", "codigo", "categoria", "valor"])
    # (verba em janeiro e fevereiro: o mês sem a verba de ninguém, entre meses com verba, fica como não publicado)
    desp_fm = pd.DataFrame([(2025, 1, 1, "Aluguel", "Posto Bom Ltda", "", 500.0), (2025, 2, 1, "Aluguel", "Posto Bom Ltda", "", 500.0),
                            (2025, 3, 1, "Aluguel", "Posto Bom Ltda", "", 40.0)],
                           columns=["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"])
    _, ps = vc.montar({"cod": 1, "n": "Teste", "uf": "XX", "casa": "Câmara", "inicio": 202501, "ultimo_mes": 202503,
                       "fora_da_media": {1: [202503]}, "obs": {1: "Licenciado desde março de 2023."}}, vc.Tipos(), ver, mand,
                      ganha=ganha_fm, despesas=desp_fm)
    leg = ps[0]["per"]["leg"]
    caso("montar: o mês do equivalente a até 2 dias entra no total e sai das médias (salário 3.100 e verba 500 por mês, não 3.150 "
         "e 520); a observação vai para a pessoa",
         abs(leg["g"] - 6300) < 0.01 and abs(leg["c"] - 1040) < 0.01 and leg["mg"] == 2 and leg["mc"] == 2 and leg["m"] == 3
         and abs((leg["g"] - leg["gf"]) / leg["mg"] - 3100) < 0.01 and abs((leg["c"] - leg["cf"]) / leg["mc"] - 500) < 0.01
         and leg["catsf"] == {"salario": 100, "verba_gabinete": 40} and "gf" not in ps[0]["per"].get("2024", {})
         and ps[0].get("obs") == "Licenciado desde março de 2023.")
    # verba da Câmara do Recife congelada (27/10/2026): a fonte não é pulada (a folha continua) e o robô não chama a verba
    from unittest import mock
    from . import onde, situacao
    from .vereadores import recife
    caso("Recife: congelamento só da verba não pula a fonte", onde.CONGELADAS["vereadores/recife"].get("so_a_verba") and not onde.congelada("vereadores/recife"))
    with mock.patch.object(recife, "mandatos"), mock.patch.object(recife, "folha"), mock.patch.object(recife, "presenca"), \
            mock.patch.object(recife, "verba") as v:
        recife.coletar()
    caso("Recife: coletar() não chama a verba", not v.called)
    # 16/12/2026: Cuiabá e Recife só do Brasil; a Alep (PR) parada por bloqueio (403 ao robô), sem nova tentativa
    from . import util
    caso("Cuiabá e Recife só do Brasil: o GitHub não tenta e a falha antiga de fora não conta no aviso",
         onde._so_brasil("vereadores/cuiaba") and onde._so_brasil("vereadores/recife") and not onde.conta_no_aviso("vereadores/recife"))
    caso("Alep parada por bloqueio: nunca é a vez de tentar de novo e não conta no aviso",
         onde.CONGELADAS["assembleias/pr"].get("bloqueio") and onde.congelada("assembleias/pr") and not onde.conta_no_aviso("assembleias/pr"))
    with mock.patch.object(onde, "_ultima_tentativa", return_value=None):
        caso("Alep parada mesmo sem tentativa anotada", onde.congelada("assembleias/pr"))
    caso("Alep: nenhum pedido sai para o portal (SITES_PARADOS)", bool(util.site_parado("https://transparencia.assembleia.pr.leg.br/api/remuneracao")))
    caso("fonte comum que falha de fora conta no aviso", onde.conta_no_aviso("assembleias/sp"))
    from .assembleias import pr as alep
    with mock.patch.object(onde, "LUGAR", "exterior"):
        de_fora = onde.pular("assembleias", alep)
    with mock.patch.object(onde, "LUGAR", "brasil"), mock.patch.object(onde, "SO_O_QUE_FALTA", False):
        do_brasil = onde.pular("assembleias", alep)
    caso("Alep: as duas rodadas (e a etapa rodada à mão no Brasil) pulam a fonte parada", de_fora and do_brasil)
    # 17/12/2026: a Prefeitura de Curitiba parada por bloqueio (desafio anti-robô do firewall, 403 de fora)
    from .prefeituras import curitiba
    caso("Curitiba parada por bloqueio: nunca é a vez de tentar de novo e não conta no aviso",
         onde.congelada("prefeituras/curitiba") and not onde.conta_no_aviso("prefeituras/curitiba")
         and bool(util.site_parado(curitiba.PAGINA)))
    with mock.patch.object(onde, "LUGAR", "brasil"), mock.patch.object(onde, "SO_O_QUE_FALTA", False):
        caso("Curitiba: a etapa rodada à mão no Brasil pula a fonte parada", onde.pular("prefeituras", curitiba))
    # 17/12/2026: Power BI mudou de endereço (o antigo responde 421); o endereço vem do embedUrl do painel
    from .folhas_estaduais import powerbi
    caso("Power BI: endereço do serviço lido do embedUrl",
         powerbi.cluster_da_url("https://app.powerbi.com/reportEmbed?reportId=x&config=eyJjbHVzdGVyVXJsIjoiaHR0cHM6Ly9XQUJJLUJSQVpJTC1TT1VUSC1ELVBSSU1BUlktcmVkaXJlY3QuYW5hbHlzaXMud2luZG93cy5uZXQiLCJlbWJlZEZlYXR1cmVzIjp7InVzYWdlTWV0cmljc1ZOZXh0Ijp0cnVlfX0%3d")
         == "https://wabi-brazil-south-d-primary-redirect.analysis.windows.net"
         and powerbi.cluster_da_url("https://app.powerbi.com/reportEmbed?reportId=x", "https://Padrao/") == "https://padrao")
    # 17/12/2026: Natal, resposta das ações de servidor do portal novo (formato RSC)
    from .prefeituras import natal
    caso("Natal: dados da resposta da ação (linha apontada pela linha 0)",
         natal._resposta('0:{"a":"$@1","q":"","i":false}\n1:{"dados":[{"x":1}]}\n') == {"dados": [{"x": 1}]})
    soma = natal._contracheque([{"detalhamento": [
        {"tipo": "PROVENTO", "origem": "gerfsal", "descricao": "SUBSIDIO", "categoria": "outros_proventos", "valor": 26000},
        {"tipo": "PROVENTO", "origem": "gerfsal", "descricao": "JETON INDENIZATORIO LEI 7274/21", "categoria": "indenizacoes", "valor": 15600},
        {"tipo": "PROVENTO", "origem": "gerfs13", "descricao": "13 SALARIO", "categoria": "decimo_terceiro", "valor": 26000},
        {"tipo": "DESCONTO", "origem": "gerfsal", "descricao": "IRRF", "categoria": "x", "valor": 999}]}])
    caso("Natal: rubricas do contracheque (subsídio, jeton, 13º; desconto fora)",
         soma[0] == "salario,13salario" and abs(soma[1]["basica"] - 26000) < 0.01 and abs(soma[1]["jetons"] - 15600) < 0.01
         and abs(soma[1]["decimo"] - 26000) < 0.01 and abs(soma[1]["outros"]) < 0.01)
    # 18/12/2026: Alerj, a tabela de lançamentos da página nova do DOCIGP (Livewire)
    from .assembleias import rj
    linha = ('wire:key="entries-table-row-%s" dusk="x"><td>30/06/2026</td><td>\n Locação de veículo<br />\n<span><small class="a">'
             '\n %s -\n %s\n</small></span></td><td>\n %s\n<span><br /><small class="b">%s<b></b></small></span></td>'
             '<td>1</td><td>%s</td><td></td></tr>')
    h = (linha % (1, "VIII", "Divulgação de sua atividade parlamentar, respeitadas as veda...", "EMPRESA LTDA",
                  "CNPJ: 09.382.775/0001-43", "R$ -12.000,00")
         + linha % (2, "X", "Diárias para Parlamentar e seus assessores", "Fulano", "CPF: ***.***.***-**", "R$ -733,92"))
    es = rj._entradas(h)
    caso("Alerj: lançamentos da página nova (nome do centro inteiro, CNPJ só com algarismos, pessoa física como PF)",
         len(es) == 2 and es[0]["centro_custo"] == rj.CENTROS["VIII"] and es[0]["cnpj_cpf"] == "09382775000143"
         and abs(es[0]["valor"] + 12000) < 0.01 and es[1]["cnpj_cpf"] == "PF" and abs(es[1]["valor"] + 733.92) < 0.01
         and es[0]["data"] == "30/06/2026" and es[0]["codigo_centro"] == "VIII")
    caso("Alerj: valores em reais da página", abs(rj._reais("R$ 31.165,33") - 31165.33) < 0.001 and abs(rj._reais("R$ -93,00") + 93) < 0.001)
    # 18/12/2026: Goiás republicou a folha com outros nomes de colunas, em minúsculas e com ponto decimal
    from .folhas_estaduais import go
    novo = go._linha({"NUMR_ANO_MES": "202611", "NOME_SERVIDOR": "fulano de tal", "NOME_CARGO": "vice-governador - dse-2",
                      "VALR_PROVENTO": "40000.5", "VLR_PROVENTO_FERIAS_COM_DESCONTOS": "30000.5", "VALR_DECIMO_TERCEIRO": "10000.0",
                      "VLR_FERIAS_MAIS_UM_TERCO_FERIAS": "0.0", "VALR_CORTE_TETO": "-12.5"})
    velho = go._linha({"ANOMES": "202501", "NOMESERVIDOR": "FULANO", "NOMECARGO": "Governador - DSE-1", "VALORPROVENTO": "100,00",
                       "VALORPROVENTOMES": "100,00", "VALORDECIMOTERCEIRO": "0", "VALORFERIAS": "0", "VALORCORTETETO": "0"})
    caso("Goiás: folha nos dois formatos de colunas (até out/2026 e desde nov/2026)",
         novo["aaaamm"] == 202611 and novo["tp"] == "vice" and novo["nome"] == "FULANO DE TAL" and novo["cargo"] == "Vice-Governador - DSE-2"
         and abs(novo["bruto"] - 40000.5) < 0.01 and abs(novo["salario"] - 30000.5) < 0.01 and abs(novo["decimo"] - 10000) < 0.01
         and abs(novo["redutor"] - 12.5) < 0.01 and velho["tp"] == "gov" and abs(velho["bruto"] - 100) < 0.01)
    # 18/12/2026: Natal, o abate-teto do contracheque sai dos outros pagamentos
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "natal.csv"
        pd.DataFrame([{"aaaamm": 202611, "folha": "salario", "tp": "se", "nome": "FULANO", "cargo": "SECRETARIA MUNIC DE FINANCAS",
                       "lotacao": "SEFIN", "basica": 17360.34, "decimo": 0.0, "ferias": 0.0, "jetons": 9360.0, "outros": 24366.28,
                       "abate_teto": 7359.57}]).to_csv(arq, index=False)
        with mock.patch.object(natal, "LINHAS", arq), mock.patch.object(natal.comum, "montar", lambda cfg, df: df):
            m = natal.montar()
    caso("Natal: abate-teto descontado do bruto (51.086,62 - 7.359,57)",
         len(m) == 1 and abs(float(m.bruta.iloc[0]) - 43727.05) < 0.01 and abs(float(m.salario.iloc[0]) - 17360.34) < 0.01)
    # 18/12/2026: Alema, quem está em exercício pela página de deputados (sem a seção dos licenciados)
    from .assembleias import ma
    card = '<div><a href="https://www.al.ma.leg.br/sitealema/deputado/%s/"><img src="x.jpg"></a><a href="/sitealema/deputado/%s/"><h3>%s</h3></a></div>'
    h = (card % ("a", "a", "Ana do G&aacute;s") + card % ("b", "b", "Dr.  Yglésio") + card % ("a", "a", "Ana do G&aacute;s")
         + "<h2>Deputados licenciados</h2>" + card % ("c", "c", "Edson Araújo"))
    caso("Alema: nomes da página de deputados, sem os licenciados e sem repetir", ma._em_exercicio(h) == ["Ana do Gás", "Dr. Yglésio"])
    # 18/12/2026: lista oficial de exercício velha não decide (60 dias, ou lida antes da legislatura em curso)
    from datetime import date
    from .assembleias import comum as acomum
    from .vereadores import comum as vc
    caso("Legislatura em curso: Assembleias desde 01/02 (2023, 2027), Câmaras desde 01/01 (2025, 2029)",
         acomum.inicio_legislatura(date(2027, 1, 31)) == date(2023, 2, 1) and acomum.inicio_legislatura(date(2027, 2, 1)) == date(2027, 2, 1)
         and acomum.inicio_legislatura(date(2026, 12, 18), municipal=True) == date(2025, 1, 1)
         and acomum.inicio_legislatura(date(2029, 1, 1), municipal=True) == date(2029, 1, 1))
    with tempfile.TemporaryDirectory() as tmp:
        def lista(visto, hoje, municipal=False):
            (Path(tmp) / acomum.EM_EXERCICIO).write_text(f"nome,visto_em,fonte\nFulano,{visto},x\n", encoding="utf-8")
            with mock.patch.object(vc, "HOJE", hoje):
                return acomum.ler_em_exercicio(Path(tmp), municipal=municipal)
        caso("Lista de exercício: a recente vale; a de mais de 60 dias não",
             lista("2026-12-18", date(2026, 12, 20)) == ["Fulano"] and lista("2026-10-01", date(2026, 12, 20)) is None)
        caso("Lista de exercício: a lida antes da posse de 01/02/2027 não vale depois dela (nas Câmaras, a legislatura segue)",
             lista("2027-01-20", date(2027, 2, 2)) is None and lista("2027-02-01", date(2027, 2, 2)) == ["Fulano"]
             and lista("2027-01-20", date(2027, 2, 2), municipal=True) == ["Fulano"])
    # 18/12/2026: paginação do SAPL com limite fixo e conferindo que a página avançou
    from .vereadores import sapl
    def paginas(respostas):
        pedidos = []
        def falso(base, caminho, params=None, pausa=2):
            pedidos.append(params["page"])
            return respostas(params["page"])
        return falso, pedidos
    def ok_ou_erro(f):
        try:
            return f()
        except RuntimeError:
            return "erro"
    falso, ped = paginas(lambda n: {"results": [{"id": n}], "pagination": {"page": n, "next_page": n + 1 if n < 2 else None}})
    with mock.patch.object(sapl, "_get", falso):
        caso("SAPL: duas páginas lidas e juntadas", sapl._todas("b", "c", {}, 0) == [{"id": 1}, {"id": 2}] and ped == [1, 2])
    falso, ped = paginas(lambda n: {"results": [{"id": 1}], "pagination": {"page": 1, "next_page": 2}})
    with mock.patch.object(sapl, "_get", falso):
        caso("SAPL: página que repete a anterior para com erro", ok_ou_erro(lambda: sapl._todas("b", "c", {}, 0)) == "erro" and ped == [1, 2])
    falso, ped = paginas(lambda n: {"results": [{"id": n}], "pagination": {"next_page": n + 1}})
    with mock.patch.object(sapl, "_get", falso):
        caso("SAPL: consulta sem fim para no limite de páginas", ok_ou_erro(lambda: sapl._todas("b", "c", {}, 0, max_paginas=3)) == "erro"
             and ped == [1, 2, 3])
    # 19/11/2026: a lista oficial também põe no cargo (titular que voltou, fora da folha do último mês), sem mudar valores
    lm = [{"codigo": 1, "inicio": "2025-01-01", "fim": "2026-08-31"}, {"codigo": 2, "inicio": "2025-01-01", "fim": ""}]
    caso("Câmaras: quem está na lista e sem período aberto ganha um a partir do mês seguinte ao da folha",
         vc.voltou_sem_folha(lm, {1, 2}, 202610) == [1] and lm[-1] == {"codigo": 1, "inicio": "2026-11-01", "fim": ""})
    caso("Câmaras: lista oficial de mais de 60 dias não vale", not vc.lista_recente("2026-01-01") and vc.lista_recente(vc.hoje_iso()))
    caso("Recife: a verba mostrada vai até o mês congelado (dez/2025)", recife.VERBA_ATE == 202512)
    # conferência: a verba de gabinete da Câmara sai com atraso (03/11/2026: último mês julho, quatro meses de atraso)
    from . import conferir
    def verba(*meses):  # (ano, mês, deputados com verba) -> lançamentos
        return pd.DataFrame([{"id_politico": f"dep-{i}", "ano": a, "mes": m, "categoria": "assessores_gabinete", "valor": 1000.0}
                             for a, m, n in meses for i in range(n)])
    lanc = pd.concat([verba((2026, 6, 500), (2026, 7, 514), (2026, 8, 3)),
                      pd.DataFrame([{"id_politico": "sen-1", "ano": 2026, "mes": 10, "categoria": "assessores_gabinete", "valor": 1.0}]
                                   + [{"id_politico": "dep-1", "ano": 2026, "mes": 10, "categoria": "cota_parlamentar", "valor": 1.0}])])
    # 18/12/2026: no cargo <= cadeiras. Com a lista oficial de exercício, passar é erro nosso e trava a rodada; sem ela, é
    # a troca de titular e suplente na folha: 3 alertas, que sozinhos não travam (--max-alertas 8)
    com_lista = conferir.checagem_cadeiras("Vereadores de Goiânia", 37, 38, True, False)
    sem_lista = conferir.checagem_cadeiras("Vereadores de Maceió", 27, 28, False, False)
    al, linhas, trocas = conferir.contar_checagens(com_lista + sem_lista + conferir.checagem_cadeiras("Vereadores de X", 27, 27, False, False))
    caso("Conferência: acima das cadeiras com lista oficial falha (10), sem lista é alerta (3) com o nome do lugar",
         al == 13 and "FALHOU" in linhas[0] and "ALERTA (3)" in linhas[1] and linhas[2].endswith("| OK |")
         and trocas == ["Vereadores de Maceió (1 acima das cadeiras)"])
    caso("Conferência: cidade sem lista acima das cadeiras não passa sozinha do limite da rodada (8)",
         conferir.contar_checagens(sem_lista)[0] <= 8 and conferir.contar_checagens(com_lista)[0] > 8)
    caso("Conferência: a cidade com a nota do site (Aracaju) fica de fora; checagem sem peso vale 10",
         conferir.checagem_cadeiras("Vereadores de Aracaju", 24, 27, False, True) == []
         and conferir.contar_checagens([("x", 1, 2)])[0] == 10)
    # 19/12/2026: no cargo <= cadeiras também mês a mês, nos meses que a lista de exercício preencheu ("va"). Os períodos
    # vêm em meses inteiros: quem sai e quem entra no mesmo mês aparecem no mês todo, e a conta desconta essas trocas.
    troca = {"a": [("20250201", "20250731")], "b": [("20250701", None)], "c": [("20250201", None)]}
    caso("Ocupação mínima: troca no mês (um sai, outro entra) não passa das cadeiras; os dois no mês seguinte passam",
         vc.ocupacao_minima(troca, 202506, 202508) == {202506: 2, 202507: 2, 202508: 2}
         and vc.ocupacao_minima({**troca, "a": [("20250201", "2025-08-31")]}, 202508, 202508) == {202508: 3}
         and vc.ocupacao_minima({"a": [("2025-02-01", "")], "b": [("20250201", "")]}, 202502, 202502) == {202502: 2})
    julho = [{"id": "t", "oc": [["20250201", None]], "va": [202507, 202508]}, {"id": "s", "oc": [["20250701", "20250828"]]},
             {"id": "c", "oc": [["20250201", None]]}]
    caso("Conferência: titular posto no cargo pela lista no mês em que a suplente ocupava a cadeira (Alerj, jul/2026) falha",
         conferir.pior_mes_preenchido(julho) == (3, 202508)
         and conferir.contar_checagens(conferir.checagem_cadeiras_mes("Assembleia X", 2, (3, 202508), True, False))[0] == 10
         and conferir.contar_checagens(conferir.checagem_cadeiras_mes("Vereadores de X", 2, (3, 202508), False, False))[0] == 3
         and conferir.checagem_cadeiras_mes("Vereadores de Aracaju", 2, (3, 202508), False, True) == []
         and conferir.checagem_cadeiras_mes("Assembleia X", 2, None, True, False) == []
         and conferir.pior_mes_preenchido([{"id": "t", "oc": [["20250201", None]]}]) is None)
    # Alerj: a suplente que passa a ter verba no DOCIGP entra na cadeira de alguém do mesmo partido de 2022 que parou de ter
    # verba logo antes (Fabiani Vasconcellos na de Julio Rocha); quem saiu de vez vem antes de quem está em exercício sem a
    # prestação publicada (Wellington José na de Thiago Rangel, não na de Arthur Monteiro)
    from .assembleias import rj as alerj
    def lin(todos, partido, eleito="eleito", ex=True):
        return {"todos": set(todos), "partido": partido, "eleito": eleito, "ex": ex}
    ocup = alerj._ocupados({111: lin([202605, 202606], "AGIR"), 139: lin([202607, 202608, 202609], "AGIR", "suplente", False),
                            97: lin([202512, 202601], "PODE"), 121: lin([202603, 202604], "PODE", ex=False),
                            87: lin([202606, 202607, 202608], "PODE", "suplente"), 1: lin([202502, 202503], "PL"),
                            2: lin([202502, 202503], "PL", "suplente")}, 202502)
    caso("Alerj: a suplente ocupa a cadeira de quem parou de ter verba antes da chegada, do mesmo partido de 2022",
         ocup == {111: {202607, 202608, 202609}, 121: {202606, 202607, 202608}})
    linhas = {1: {"meses": {202606, 202607}, "dados": {202606, 202607}, "ex": True},
              2: {"meses": {202606, 202607}, "dados": {202606}, "ex": True},
              3: {"meses": {202607}, "dados": {202607}, "ex": False}}
    alerj._dentro_das_cadeiras(linhas, 2, 202606, 202607, 202607)
    # 19/12/2026: no cargo mês a mês em todos os meses. Com os meses passados pela fonte oficial de exercício
    # (historico_oficial), passar das cadeiras falha; sem ela, só vai para o relatório (seção 7b), sem alerta
    h = {"lugar": "Vereadores de X", "vagas": 2, "pior": (3, 202508), "acima": 1, "oficial": True, "nota": False}
    caso("Conferência: no cargo mês a mês com a fonte oficial de exercício falha (10); sem ela ou com a nota do site, sem alerta",
         conferir.contar_checagens(conferir.checagem_historico(h))[0] == 10
         and conferir.checagem_historico({**h, "oficial": False}) == []
         and conferir.checagem_historico({**h, "nota": True}) == []
         and conferir.contar_checagens(conferir.checagem_historico({**h, "pior": (2, 202508)}))[0] == 0)
    # Fortaleza: posses e licenças pela observação dos mandatos no SAPL; o titular licenciado sai do cargo mesmo pago
    from datetime import date as dia
    from .vereadores import fortaleza as cmfor
    mand = pd.DataFrame([
        {"parlamentar": 1, "nome": "Julio Brizzi", "fim": "2028-12-01",
         "observacao": "Vereador se licenciou para assumir cargo de Secretário, por meio do Requerimento nº 452/2025."},
        {"parlamentar": 2, "nome": "Dr. Vicente", "fim": "2028-12-31",
         "observacao": "Vereador tomou posse no dia 03 de Janeiro de 2025, em virtude da licença para assumir o cargo de Secretário, "
                       "do Vereador Júlio Brizzi, por meio do Requerimento nº 452/2025. | Vereador tomou posse no dia 1ºde abril de "
                       "2026, em virtude da licença por interesse particular do Vereador Aguiar Toba, por meio do Requerimento nº 9.000/2026."},
        {"parlamentar": 3, "nome": "Aguiar Toba", "fim": "2028-12-31", "observacao": ""},
        {"parlamentar": 4, "nome": "Lael Sena", "fim": "2027-12-12",
         "observacao": "Vereador tomou posse no dia 7 de agosto de 2026, em virtude da renúncia da Vereadora Priscila Costa, por meio do Protocolo nº 584/2026."},
        {"parlamentar": 5, "nome": "Priscila Costa", "fim": "2028-12-01", "observacao": ""}])
    ev = cmfor.licencas(mand)
    caso("Fortaleza: a posse do suplente acha o titular pelo requerimento ou pelo nome; renúncia sai como renúncia",
         [(e["s"], e["de"], e["t"], e["tipo"]) for e in ev] == [(2, dia(2025, 1, 3), 1, "licenca"), (2, dia(2026, 4, 1), 3, "licenca"),
                                                                 (4, dia(2026, 8, 7), 5, "renuncia")])
    folha = {1: [(dia(2025, 1, 1), dia(2025, 2, 28)), (dia(2025, 10, 1), dia(2025, 10, 31))], 2: [(dia(2025, 1, 1), None)],
             3: [(dia(2025, 1, 1), None)], 4: [(dia(2026, 3, 1), None)], 5: [(dia(2025, 1, 1), dia(2026, 8, 31))]}
    novos, usadas = cmfor.exercicio_pelo_sapl(folha, ev, {}, dia(2026, 12, 19), dia(2026, 11, 30))
    caso("Fortaleza: o titular licenciado sai do cargo no dia da posse do suplente, mesmo pago pela folha; o suplente entra no dia da posse",
         usadas == 3 and novos[1] == [(dia(2025, 1, 1), dia(2025, 1, 2))] and novos[2] == [(dia(2025, 1, 3), None)]
         and novos[3] == [(dia(2025, 1, 1), dia(2026, 3, 31))] and novos[5] == [(dia(2025, 1, 1), dia(2026, 8, 6))]
         and novos[4] == [(dia(2026, 3, 1), None)])
    # 19/12/2026: contagem dia a dia onde a fonte dá o dia de cada troca (meta oc_por_dia); no dia da troca, quem sai e quem
    # entra contam como um só
    from .vereadores import comum as vcm
    caso("Ocupação dia a dia: o titular que volta por 2 dias e o suplente que sai nesses dias não passam de 1 cadeira",
         vcm.ocupacao_por_dia({"t": [("20250101", "20250131"), ("20251202", "20251203")], "s": [("20250201", "20251201"), ("20251204", "")]},
                              202512, 202512) == {202512: 1}
         and vcm.ocupacao_minima({"t": [("20250101", "20250131"), ("20251202", "20251203")], "s": [("20250201", "20251201"), ("20251204", "")]},
                                 202512, 202512) == {202512: 2})
    caso("Ocupação dia a dia: a saída registrada no dia seguinte ao da volta conta um só; dois dias juntos contam os dois",
         vcm.ocupacao_por_dia({"t": [("20250602", "")], "s": [("20250101", "20250602")]}, 202506, 202506) == {202506: 1}
         and vcm.ocupacao_por_dia({"t": [("20250602", "")], "s": [("20250101", "20250603")]}, 202506, 202506) == {202506: 2})
    # Alepi (PI): afastamentos e retornos pela observação de cada mandato no SAPL
    from .assembleias import pi as alepi
    av = []
    obs = ("Sec. de Justiça | Afastamento - 03/02/2023 | Retorno - 02/12/25 (assinatura de emendas) | Afastamento - 04/12/25  (Sec. de Justiça)"
           " | Retorno - 01/04/26")
    sup = ("13/12/24 - Saída (dep. suplente) para retorno da deputada X. | 16/12/24 - Retorno (dep. suplente) devido ao afastamento do dep. Y."
           " | 02/12/25 -Saída (dep. suplente) para retorno de Y. | 04/12/25 Retorno como suplente após saída do dep. Y."
           " | 01/04/26 - Afastamento para retorno do dep. Y. | 13/07/26 - Convocado como dep. suplente, mas não tomou posse.")
    caso("Alepi: \"Afastamento\" e \"Saída para retorno de X\" tiram do cargo; \"Retorno\" e \"Retorno após saída de Y\" põem; quem não tomou posse fica fora",
         alepi.exercicio_sapl("2023-02-02", "2026-12-31", "Y", obs, av) == [(dia(2023, 2, 2), dia(2023, 2, 2)), (dia(2025, 12, 2), dia(2025, 12, 3)),
                                                                           (dia(2026, 4, 1), dia(2026, 12, 31))]
         and alepi.exercicio_sapl("2023-03-06", "2026-12-31", "Z", sup, av) == [(dia(2023, 3, 6), dia(2024, 12, 12)), (dia(2024, 12, 16), dia(2025, 12, 1)),
                                                                              (dia(2025, 12, 4), dia(2026, 3, 31))]
         and av == [])
    alepi.exercicio_sapl("2023-02-02", "2026-12-31", "W", "Retorno - 13/12/24 | Afastamento - 18/12/2023", av)
    caso("Alepi: data fora de ordem no texto vira aviso (e a conferência não trata os meses como fonte oficial)",
         len(av) == 1 and "fora de ordem" in av[0])
    av = []
    mand = [{"codigo": 1, "inicio": "2025-01-01", "fim": "2026-03-31"}, {"codigo": 2, "inicio": "2025-12-01", "fim": "2025-12-31"},
            {"codigo": 3, "inicio": "2025-11-01", "fim": "2026-01-31"}, {"codigo": 4, "inicio": "2025-01-01", "fim": ""},
            {"codigo": 5, "inicio": "2026-04-01", "fim": ""}]
    ex = {1: [(dia(2025, 1, 1), dia(2025, 12, 1)), (dia(2025, 12, 4), dia(2026, 3, 31))], 2: [(dia(2025, 12, 2), dia(2025, 12, 3))],
          3: [(dia(2025, 11, 1), dia(2025, 11, 26))], 4: [(dia(2025, 1, 1), dia(2025, 6, 30))],
          5: [(dia(2025, 12, 2), dia(2025, 12, 3)), (dia(2026, 4, 1), dia(2026, 12, 31))]}
    novos = alepi.por_dia_sapl(mand, ex, 202608, {4: {202607}}, av)
    por = lambda c: [(m["inicio"], m["fim"]) for m in novos if m["codigo"] == c]
    caso("Alepi: os dias do SAPL nos meses que a verba já dava; mês sem verba nem dia no SAPL sai; mês com verba e sem dia fica (aviso); "
         "nenhum mês é acrescentado",
         por(1) == [("2025-01-01", "2025-12-01"), ("2025-12-04", "2026-03-31")] and por(2) == [("2025-12-02", "2025-12-03")]
         and por(3) == [("2025-11-01", "2025-11-26")] and por(4) == [("2025-01-01", "2025-06-30"), ("2026-07-01", "2026-07-31")]
         and por(5) == [("2026-04-01", "")] and len(av) == 1)
    # Recife: os dias no cargo pelos mandatos de suplente e pela lista de presença das reuniões (e-processo)
    from .vereadores import recife as cmrec
    linhas_m = [{"codigo": 1, "inicio": "2025-01-01", "fim": ""}, {"codigo": 2, "inicio": "2026-06-01", "fim": "2026-10-31"},
                {"codigo": 3, "inicio": "2025-01-01", "fim": ""}]
    exer = pd.DataFrame([{"parlamentar": "1", "inicio": "2025-01-01", "fim": "2028-12-31", "natureza": "Titular"},
                         {"parlamentar": "2", "inicio": "2026-05-23", "fim": "2026-09-21", "natureza": "Suplente"},
                         {"parlamentar": "3", "inicio": "2025-04-14", "fim": "2028-04-03", "natureza": "Suplente"}])
    ses = pd.DataFrame([{"parlamentar": p, "data": d} for d in ("2026-05-12", "2026-05-19", "2026-06-02", "2026-09-22") for p in (1, 3)
                        if not (p == 1 and d in ("2026-05-19", "2026-06-02"))] + [{"parlamentar": 2, "data": "2026-06-02"}])
    novos, mudou, av = cmrec.exercicio_oficial(linhas_m, 202611, exer, ses, {})
    por = lambda c: [(m["inicio"], m["fim"]) for m in novos if m["codigo"] == c]
    caso("Recife: o titular fora da lista das reuniões sai do cargo; o suplente fica nas datas do mandato e o mês do pagamento da saída sai; "
         "o mês pago antes do primeiro mandato fica (aviso)",
         por(1) == [("2025-01-01", "2026-05-12"), ("2026-09-22", "")] and por(2) == [("2026-06-01", "2026-09-21")]
         and por(3) == [("2025-01-01", "")] and mudou == 2 and len(av) == 3)
    # Recife (revisão de 19/12/2026): consulta sem reunião nenhuma, sem erro, de quem tinha reuniões: fica a leitura anterior
    import tempfile as _tf
    from pathlib import Path as _P
    with _tf.TemporaryDirectory() as tmp_r:
        tmp_r = _P(tmp_r)
        pd.DataFrame([{"parlamentar": 1, "ultima_reuniao": "2026-12-01", "completa": False},
                      {"parlamentar": 2, "ultima_reuniao": "2026-12-01", "completa": False}]).to_csv(tmp_r / "presenca.csv", index=False)
        pd.DataFrame([{"parlamentar": 1, "inicio": "2025-01-01", "fim": "2028-12-31", "natureza": "Titular"},
                      {"parlamentar": 2, "inicio": "2025-01-01", "fim": "2028-12-31", "natureza": "Titular"}]).to_csv(tmp_r / "exercicio.csv", index=False)
        pd.DataFrame([{"parlamentar": 1, "data": "2026-12-01"}, {"parlamentar": 2, "data": "2026-12-01"}]).to_csv(tmp_r / "sessoes.csv", index=False)

        class _Resp:
            def __init__(self, d):
                self.d = d

            def json(self):
                return self.d

        def _get(url, **k):
            if url.endswith("/1"):  # o titular 1: a consulta volta vazia, sem erro
                return _Resp({"frequencia": {"items": [], "total": 0}, "mandatos": []})
            return _Resp({"frequencia": {"items": [{"data_sessao": "2026-12-08"}], "total": 1},
                          "mandatos": [{"start": "2025-01-01", "end": "2028-12-31", "natureza": "Titular"}]})
        sess = mock.Mock()
        sess.get.side_effect = _get
        with mock.patch.object(cmrec, "PASTA", tmp_r), mock.patch.object(cmrec, "_sessao", return_value=sess), \
                mock.patch.object(cmrec.time, "sleep"):
            cmrec.presenca(pd.DataFrame({"parlamentar": [1, 2]}))
        pr = pd.read_csv(tmp_r / "presenca.csv").set_index("parlamentar")
        ex_r = pd.read_csv(tmp_r / "exercicio.csv")
        se_r = pd.read_csv(tmp_r / "sessoes.csv", dtype={"data": str})
        caso("Recife: consulta sem reunião nenhuma de quem tinha reuniões fica com a leitura anterior (última reunião, mandatos e reuniões, "
             "lida até a última reunião guardada quando o arquivo antigo não diz o dia da leitura)",
             pr.loc[1, "ultima_reuniao"] == "2026-12-01" and pr.loc[2, "ultima_reuniao"] == "2026-12-08"
             and pr.loc[1, "lido_ate"] == "2026-12-01" and pr.loc[2, "lido_ate"] == __import__("time").strftime("%Y-%m-%d")
             and (ex_r.parlamentar == 1).sum() == 1 and set(se_r[se_r.parlamentar == 1].data) == {"2026-12-01"}
             and set(se_r[se_r.parlamentar == 2].data) == {"2026-12-08", "2026-12-01"})
        # e o titular que ficou com a leitura anterior não sai do cargo pelas reuniões de depois dela (2ª revisão, 19/12/2026):
        # o titular 111, com reuniões até 17/11 lidas em 19/11, e os outros com reuniões até 15/12
        datas_r = ("2026-11-10", "2026-11-17", "2026-11-24", "2026-12-01", "2026-12-08", "2026-12-15")
        ses_r = pd.DataFrame([{"parlamentar": p_, "data": d_} for p_ in range(100, 135) for d_ in datas_r if p_ != 111 or d_ <= "2026-11-17"])
        exer_r = pd.DataFrame([{"parlamentar": str(p_), "inicio": "2025-01-01", "fim": "2028-12-31", "natureza": "Titular"} for p_ in range(100, 135)])
        lin_r = [{"codigo": p_, "inicio": "2025-01-01", "fim": ""} for p_ in range(100, 135)]
        sem_dia, _, _ = cmrec.exercicio_oficial(lin_r, 202612, exer_r, ses_r, {})
        com_dia, _, _ = cmrec.exercicio_oficial(lin_r, 202612, exer_r, ses_r, {}, {111: "2026-11-19"})
        pd.DataFrame([{"parlamentar": p_, "ultima_reuniao": "2026-11-17" if p_ == 111 else "2026-12-15", "completa": False,
                       "lido_ate": "2026-11-19" if p_ == 111 else "2026-12-16"} for p_ in range(100, 135)]).to_csv(tmp_r / "presenca.csv", index=False)
        with mock.patch.object(cmrec, "PASTA", tmp_r), mock.patch.object(cmrec.comum, "lista_recente", return_value=True):
            dentro_r, fora_r = cmrec._em_exercicio()
        caso("Recife: o titular lido só até 19/11 não sai do cargo pelas reuniões de depois (nem nos meses passados nem hoje); sem o dia "
             "da leitura, sairia em 17/11",
             [(m["inicio"], m["fim"]) for m in com_dia if m["codigo"] == 111] == [("2025-01-01", "")]
             and [(m["inicio"], m["fim"]) for m in sem_dia if m["codigo"] == 111] == [("2025-01-01", "2026-11-17")]
             and 111 not in dentro_r and 111 not in fora_r and len(dentro_r) == 34)
    # Fortaleza (revisão de 19/12/2026): o mês inteiro sem SDP sai do cargo (a posse sem observação no SAPL); nada entra
    from datetime import date as _d
    from .vereadores import fortaleza as cmfor
    per = {1: [(_d(2025, 1, 3), None)], 2: [(_d(2026, 2, 1), _d(2026, 4, 30))], 3: [(_d(2026, 2, 5), None)]}
    novos_f, tir, _ = cmfor.sem_sdp(per, {1: {202601, 202604}, 2: {202602, 202603}, 3: {202603, 202604}}, {202601, 202602, 202603, 202604})
    caso("Fortaleza: o mês inteiro sem SDP (publicado) sai do cargo; o mês da posse e o mês sem SDP publicado ficam; nada entra",
         novos_f[1] == [(_d(2025, 1, 3), _d(2026, 1, 31)), (_d(2026, 4, 1), None)] and novos_f[2] == [(_d(2026, 2, 1), _d(2026, 3, 31))]
         and novos_f[3] == [(_d(2026, 2, 5), None)] and tir == {1: [202602, 202603], 2: [202604]})
    # Fortaleza (2ª revisão, 19/12/2026): o titular da cadeira do suplente que perde o mês volta, se tem o SDP do mês
    meses_f = {10: {202601, 202607, 202608}, 20: {202603, 202604, 202605, 202606, 202608}, 11: set(),
               21: {202603, 202604, 202606}, 12: set(range(202603, 202609)), 22: {202602, *range(202604, 202609)}}
    per_f = {10: [(_d(2025, 1, 1), _d(2026, 3, 4)), (_d(2026, 8, 7), None)], 20: [(_d(2026, 3, 5), _d(2026, 8, 6))],
             11: [(_d(2025, 1, 1), _d(2026, 2, 28))], 21: [(_d(2026, 3, 1), None)],
             12: [(_d(2026, 3, 18), None)], 22: [(_d(2025, 6, 27), None)]}
    folha_f = {10: [(_d(2025, 1, 1), None)], 11: [(_d(2025, 1, 1), None)], 12: [(_d(2026, 3, 1), None)]}
    ev_f = [{"s": 20, "de": _d(2026, 3, 5), "t": 10, "tipo": "licenca"}, {"s": 21, "de": _d(2026, 3, 1), "t": 11, "tipo": "licenca"},
            {"s": 22, "de": _d(2025, 6, 27), "t": 12, "tipo": "licenca"}, {"s": 22, "de": _d(2026, 3, 18), "t": 13, "tipo": "licenca"}]
    nf, tf, vf = cmfor.sem_sdp(per_f, meses_f, {202603, 202604, 202605, 202606, 202607, 202608}, ev_f, folha_f)
    caso("Fortaleza: o titular com o SDP do mês que o suplente perdeu volta do dia 1º até a volta do suplente (Julierme Sena e Lael "
         "Sena, jul/2026); sem o SDP do titular, ele não volta; o suplente em duas cadeiras no mês devolve a da posse anterior "
         "(Emanuel Acrízio, mar/2026)",
         nf[10] == [(_d(2025, 1, 1), _d(2026, 3, 4)), (_d(2026, 7, 1), _d(2026, 7, 31)), (_d(2026, 8, 7), None)]
         and nf[20] == [(_d(2026, 3, 5), _d(2026, 6, 30)), (_d(2026, 8, 1), _d(2026, 8, 6))]
         and nf[11] == [(_d(2025, 1, 1), _d(2026, 2, 28))] and tf[21] == [202605, 202607, 202608]
         and nf[12] == [(_d(2026, 3, 1), None)] and tf[22] == [202603] and vf == {10: [202607], 12: [202603]})
    # trava das cadeiras (revisão de 19/12/2026): o lugar que passaria das cadeiras na montagem nova fica com a parte anterior
    import json as _j
    from . import util as _u
    with _tf.TemporaryDirectory() as tmp_t:
        tmp_t = _P(tmp_t)
        guardados_t = _u._arquivo_eventos, _u._eventos
        _u._arquivo_eventos, _u._eventos = (lambda lugar_: tmp_t / f"recusas_{lugar_}.json"), None
        try:
            def ass(oc_pi, x_go, valor):
                return {"meta": {"tipos": ["A"], "estados": {
                    "PI": {"vagas": 2, "inicio": 202501, "ultimo_mes": 202603, "historico_oficial": True, "oc_por_dia": True, "v": valor},
                    "GO": {"vagas": 2, "inicio": 202501, "ultimo_mes": 202603, "lista_oficial": True, "v": valor}}},
                    "p": [{"id": f"est-22-{i}", "uf": "PI", "x": int(o[-1][1] is None), "oc": o, "v": valor} for i, o in enumerate(oc_pi)]
                         + [{"id": f"est-52-{i}", "uf": "GO", "x": int(i < x_go), "oc": [["20250101", None]], "v": valor} for i in range(3)]}
            arq_t = tmp_t / "assembleias.json"
            arq_t.write_text(_j.dumps(ass([[["20250101", None]], [["20250101", None]]], 2, 1)), encoding="utf-8")
            # PI: um terceiro no cargo de 10 a 12/03/2026 (3 num dia, 2 cadeiras); GO: 3 no cargo hoje pela lista, 2 cadeiras
            novo_t = ass([[["20250101", None]], [["20250101", None]], [["20260310", "20260312"]]], 3, 2)
            saida_t = vc.trava_cadeiras(novo_t, arq_t, "uf", ("meta", "estados"))
            ev_t = _u.ler_recusas()
            caso("Trava das cadeiras: o estado acima das cadeiras (num dia, pela fonte oficial; ou hoje, pela lista) fica com a parte anterior",
                 saida_t["meta"]["estados"]["PI"]["v"] == 1 and sum(1 for x in saida_t["p"] if x["uf"] == "PI") == 2
                 and saida_t["meta"]["estados"]["GO"]["v"] == 1 and sum(x["x"] for x in saida_t["p"] if x["uf"] == "GO") == 2
                 and ev_t.get(f"{_u._rel(arq_t)}#uf=PI", {}).get("estado") == "recusado"
                 and ev_t.get(f"{_u._rel(arq_t)}#uf=GO", {}).get("estado") == "recusado")
            # no mesmo dia o suplente que sai e o titular que volta contam como um só: passa, e a recusa vira aceite
            ok_t = ass([[["20250101", None]], [["20250101", "20260310"]], [["20260310", None]]], 2, 3)
            saida_ok = vc.trava_cadeiras(ok_t, arq_t, "uf", ("meta", "estados"))
            caso("Trava das cadeiras: a troca no mesmo dia passa, o estado entra com o dado novo e a recusa vira aceite",
                 saida_ok["meta"]["estados"]["PI"]["v"] == 3 and _u.ler_recusas()[f"{_u._rel(arq_t)}#uf=PI"]["estado"] == "aceito")
            # RS (19/12/2026): um nome novo nas Presenças em Plenário que não se acha -> a montagem marca "_recusar" e o RS
            # fica com a parte anterior (e não volta aos meses da folha, que trariam o licenciado de volta ao cargo)
            from .assembleias import rs as alrs_t
            with _tf.TemporaryDirectory() as tmp_p:
                linhas_p = [{"ano": am // 100, "mes": am % 100, "codigo": 1, "nome": "A", **{k: 0 for k in alrs_t.SITUACOES},
                             "presenca": 2, "lido": "2025-09-15"} for am in range(202502, 202509)]
                linhas_p.append(dict(linhas_p[-1], codigo=77, nome="Nome Novo"))
                pd.DataFrame(linhas_p).to_csv(_P(tmp_p) / "presencas.csv", index=False)
                motivo_p = []
                with mock.patch.object(alrs_t, "PASTA", _P(tmp_p)), mock.patch.object(alrs_t, "_tse", lambda n, tse: {"A": {"sq": "100"}}.get(n, {})):
                    sem_p = alrs_t.meses_pelas_presencas({}, pd.DataFrame([{"codigo": 1, "nome": "A"}]), 202509, {100}, motivo_p)
            novo_r = ass([[["20250101", None]], [["20250101", None]]], 2, 3)
            novo_r["meta"]["estados"]["PI"]["_recusar"] = "no cargo sem as Presenças em Plenário: " + "; ".join(motivo_p)
            saida_r = vc.trava_cadeiras(novo_r, arq_t, "uf", ("meta", "estados"))
            ev_r = _u.ler_recusas().get(f"{_u._rel(arq_t)}#uf=PI", {})
            caso("Trava: a fonte de exercício com um nome novo que não se acha (presenças do RS) deixa o estado com a parte anterior, "
                 "com o motivo na situação, e a marca não vai para o arquivo",
                 sem_p is None and "Nome Novo" in motivo_p[0] and saida_r["meta"]["estados"]["PI"]["v"] == 1
                 and ev_r.get("estado") == "recusado" and "Nome Novo" in ev_r.get("texto", "")
                 and saida_r["meta"]["estados"]["GO"]["v"] == 3 and "_recusar" not in saida_r["meta"]["estados"]["PI"])
            # 19/12/2026: três capitais sem lista oficial, cada uma com um a mais no cargo (a troca na folha, 3 alertas cada:
            # 9, acima do limite de 8 da rodada do GitHub), e uma abaixo do mínimo de 85% das cadeiras (10 alertas): as
            # quatro ficam com a parte anterior, a recusa de cada uma vai para a situação, e as outras entram
            def cam(x_por_cidade, valor, sem_anterior=()):
                metas, ps = {}, []
                for cid, (vagas, x) in x_por_cidade.items():
                    if cid in sem_anterior:
                        continue
                    metas[cid] = {"n": f"C{cid}", "vagas": vagas, "ultimo_mes": 202611, "v": valor}
                    ps += [{"id": f"ver-{cid}-{i}", "cid": cid, "x": 1, "oc": [["20250101", None]], "v": valor,
                            "t": [[202610, 1000, 500, 0, 0, 0]]} for i in range(x)]
                    ps += [{"id": f"ver-{cid}-f{i}", "cid": cid, "x": 0, "oc": [["20250101", "20251231"]], "v": valor, "t": []}
                           for i in range(vagas - x)]
                return {"meta": {"tipos": ["A"], "cidades": metas}, "p": ps}
            arq_c = tmp_t / "camaras.json"
            antes_c = {"1": (10, 10), "2": (10, 10), "3": (10, 10), "4": (20, 20), "5": (10, 10)}
            arq_c.write_text(_j.dumps(cam(antes_c, 1)), encoding="utf-8")
            depois_c = {"1": (10, 11), "2": (10, 11), "3": (10, 11), "4": (20, 16), "5": (10, 10), "6": (10, 11)}
            novo_c = cam(depois_c, 2)
            alertas_novo = conferir.contar_checagens([c for cid, m in novo_c["meta"]["cidades"].items() for c in
                                                      conferir.checagens_do_lugar("cid", cid, m, [x for x in novo_c["p"] if x["cid"] == cid])])[0]
            saida_c = vc.trava_cadeiras(novo_c, arq_c, "cid", ("meta", "cidades"))
            alertas_c = conferir.contar_checagens([c for cid, m in saida_c["meta"]["cidades"].items() for c in
                                                   conferir.checagens_do_lugar("cid", cid, m, [x for x in saida_c["p"] if x["cid"] == cid])])
            ev_c = _u.ler_recusas()
            rec_c = {cid for cid in depois_c if ev_c.get(f"{_u._rel(arq_c)}#cid={cid}", {}).get("estado") == "recusado"}
            caso("Trava das cadeiras: três capitais sem lista com um a mais (3 alertas cada) e uma abaixo de 85% das cadeiras (10) "
                 "ficam com a parte anterior, com a recusa na situação; a que passa entra; a nova, sem parte anterior, fica para a "
                 "conferência (3 alertas, abaixo do limite de 8)",
                 alertas_novo == 3 * 4 + 10 and rec_c == {"1", "2", "3", "4"}
                 and all(saida_c["meta"]["cidades"][c]["v"] == 1 for c in "1234") and saida_c["meta"]["cidades"]["5"]["v"] == 2
                 and sum(x["x"] for x in saida_c["p"] if x["cid"] == "4") == 20
                 and alertas_c[0] == 3 and alertas_c[2] == ["Vereadores de C6 (1 acima das cadeiras)"]
                 and "C4 no cargo (camaras.json): 16 (mínimo 17)" in ev_c[f"{_u._rel(arq_c)}#cid=4"]["texto"]
                 and "sem lista oficial de exercício): -1 (mínimo 0)" in ev_c[f"{_u._rel(arq_c)}#cid=1"]["texto"]
                 and {a for a, _ in conferir.partes_recusadas()} >= {f"{_u._rel(arq_c)}#cid={c}" for c in "1234"})
            # Assembleia abaixo de 90% das cadeiras pela lista (a lista veio pela metade): fica a parte anterior
            arq_m = tmp_t / "assembleias-min.json"
            arq_m.write_text(_j.dumps(ass([[["20250101", None]], [["20250101", None]]], 2, 1)), encoding="utf-8")
            baixo = ass([[["20250101", None]], [["20250101", None]]], 0, 4)
            saida_m = vc.trava_cadeiras(baixo, arq_m, "uf", ("meta", "estados"))
            caso("Trava das cadeiras: a Assembleia com menos no cargo hoje que o mínimo (90% das cadeiras) fica com a parte anterior",
                 saida_m["meta"]["estados"]["GO"]["v"] == 1 and sum(x["x"] for x in saida_m["p"] if x["uf"] == "GO") == 2
                 and saida_m["meta"]["estados"]["PI"]["v"] == 4
                 and _u.ler_recusas()[f"{_u._rel(arq_m)}#uf=GO"]["estado"] == "recusado"
                 and vc.fora_dos_limites("uf", "GO", baixo["meta"]["estados"]["GO"], [x for x in baixo["p"] if x["uf"] == "GO"])
                 == ["Assembleia GO: deputados estaduais no cargo: 0 (mínimo 1)"])
            # 19/12/2026: as outras checagens de um lugar só também ficam na trava. Capital com poucos gabinetes com gastos no
            # mês retrasado (a verba veio pela metade): fica a parte anterior
            meio = cam({"7": (10, 10)}, 2)
            for x in meio["p"][:5]:
                x["t"] = []
            arq_g = tmp_t / "camaras-gastos.json"
            arq_g.write_text(_j.dumps(cam({"7": (10, 10)}, 1)), encoding="utf-8")
            saida_g = vc.trava_cadeiras(meio, arq_g, "cid", ("meta", "cidades"))
            caso("Trava: a capital com gastos do gabinete no mês retrasado de menos de 60% das cadeiras fica com a parte anterior",
                 saida_g["meta"]["cidades"]["7"]["v"] == 1
                 and "com gastos do gabinete no mês retrasado (10/2026): 5 (mínimo 6)" in _u.ler_recusas()[f"{_u._rel(arq_g)}#cid=7"]["texto"])

            # Prefeituras do Rio (sem o cargo na folha: só o prefeito e o vice) e do Natal (27 secretários em jan/2025, a troca
            # de equipe no começo do mandato; 17 a 19 depois)
            def pref(cid, secret_ult, com_prefeito=True, valor=1, sem_sec=None):
                meses = list(range(202501, 202513)) + list(range(202601, 202610))
                ult = meses[-1]
                ps = [{"id": f"pre-{cid}-p", "cid": cid, "tp": "pr", "x": int(com_prefeito), "v": valor,
                       "t": [[m, 30000, 0, 0, 0, 0] for m in (meses if com_prefeito else meses[:-1])]}]
                if not sem_sec:
                    por_mes = {m: (27 if m == 202501 else 18) for m in meses}
                    por_mes[ult] = secret_ult
                    for i in range(max(por_mes.values())):
                        ms = [m for m in meses if i < por_mes[m]]
                        ps.append({"id": f"pre-{cid}-s{i}", "cid": cid, "tp": "se", "x": int(ult in ms), "v": valor,
                                   "t": [[m, 20000, 0, 0, 0, 0] for m in ms]})
                meta = {"n": f"P{cid}", "de": f"de P{cid}", "ultimo_mes": ult, "v": valor,
                        **({"sem_secretarios": sem_sec} if sem_sec else {})}
                return {"meta": {"tipos": [], "cidades": {cid: meta}}, "p": ps}

            def juntar(*ds):
                return {"meta": {"tipos": [], "cidades": {k: v for d in ds for k, v in d["meta"]["cidades"].items()}},
                        "p": [x for d in ds for x in d["p"]]}
            regra_rio = "o CSV da folha não traz o cargo"
            arq_p = tmp_t / "prefeituras.json"
            arq_p.write_text(_j.dumps(juntar(pref("33", 0, sem_sec=regra_rio), pref("24", 17))), encoding="utf-8")
            notas_p = []
            ch_rio = conferir.checagens_do_lugar("prefeitura", "33", pref("33", 0, sem_sec=regra_rio)["meta"]["cidades"]["33"],
                                                 pref("33", 0, sem_sec=regra_rio)["p"], notas_p)
            ch_nat = conferir.checagens_do_lugar("prefeitura", "24", pref("24", 15)["meta"]["cidades"]["24"], pref("24", 15)["p"])
            # Natal com 15 secretários no último mês (duas pastas vagas): passa pela mediana (18 -> mínimo 10); pelo maior mês
            # (27, jan/2025) o mínimo seria 16 e falharia. O Rio com o prefeito na folha: passa, sem checagem de secretários.
            ok_p = vc.trava_cadeiras(juntar(pref("33", 0, sem_sec=regra_rio, valor=2), pref("24", 15, valor=2)), arq_p, "cid",
                                     ("meta", "cidades"), tipo="prefeitura")
            caso("Prefeituras: o Rio (sem o cargo na folha) só tem a checagem do prefeito, com o motivo nas notas; o Natal com 15 "
                 "secretários passa (60% da mediana de 18, e não do maior mês, 27, o da troca de equipe em jan/2025); os dois entram",
                 [c[0] for c in ch_rio] == ["Prefeitura de P33: prefeito na folha do último mês"] and regra_rio in notas_p[0]
                 and conferir.contar_checagens(ch_rio)[0] == 0 and conferir.contar_checagens(ch_nat)[0] == 0
                 and [c[1:3] for c in ch_nat] == [(1, 1), (15, 10)]
                 and ok_p["meta"]["cidades"]["33"]["v"] == 2 and ok_p["meta"]["cidades"]["24"]["v"] == 2)
            # o Rio sem o prefeito na folha do último mês (o nome não se achou) e o Natal com 9 secretários (metade da folha):
            # os dois ficam com a parte anterior, com a recusa na situação; uma capital nova sem parte anterior fica com o dado
            # novo e com o alerta da conferência (10)
            arq_p.write_text(_j.dumps(juntar(pref("33", 0, sem_sec=regra_rio), pref("24", 17))), encoding="utf-8")
            ruim_p = juntar(pref("33", 0, com_prefeito=False, sem_sec=regra_rio, valor=3), pref("24", 9, valor=3),
                            pref("99", 9, valor=3))
            saida_p = vc.trava_cadeiras(ruim_p, arq_p, "cid", ("meta", "cidades"), tipo="prefeitura")
            ev_p = _u.ler_recusas()
            al_p = conferir.contar_checagens([c for k, m in saida_p["meta"]["cidades"].items() for c in conferir.checagens_do_lugar(
                "prefeitura", k, m, [x for x in saida_p["p"] if x["cid"] == k])])[0]
            caso("Trava das prefeituras: o Rio sem o prefeito na folha e o Natal com 9 secretários ficam com a parte anterior, com a "
                 "recusa na situação; a cidade nova sem parte anterior fica com o dado novo e o alerta (10)",
                 saida_p["meta"]["cidades"]["33"]["v"] == 1 and saida_p["meta"]["cidades"]["24"]["v"] == 1
                 and saida_p["meta"]["cidades"]["99"]["v"] == 3 and al_p == 10
                 and "prefeito na folha do último mês: 0 (mínimo 1)" in ev_p[f"{_u._rel(arq_p)}#cid=33"]["texto"]
                 and "secretários na folha do último mês (60% da mediana por mês, 18): 9 (mínimo 10)" in ev_p[f"{_u._rel(arq_p)}#cid=24"]["texto"]
                 and f"{_u._rel(arq_p)}#cid=99" not in ev_p)
            # 19/12/2026 (revisão): a recusa repetida guarda o dia em que começou ("desde"); a situação e a conferência mostram
            # esse dia, e não o da última rodada; depois do aceite, a recusa seguinte começa de novo
            from . import situacao as _sit
            rel_d = f"{_u._rel(tmp_t / 'camaras-desde.json')}#cid=8"
            ev_base = {"estado": "recusado", "fonte": None, "tipo": "trava", "texto": "teste", "perdas": [["p/cid=8", 0, 0, "teste"]]}
            _u._anotar(rel_d, {**ev_base, "quando": "2026-11-20T10:00:00"})
            _u._anotar(rel_d, {**ev_base, "quando": "2026-12-19T10:00:00"})
            ev_d1 = dict(_u.ler_recusas()[rel_d])
            _, sem_fonte_d = _sit.recusas_ativas()
            _u._anotar(rel_d, {"estado": "aceito", "quando": "2026-12-20T10:00:00", "fonte": None})
            _u._anotar(rel_d, {**ev_base, "quando": "2026-12-27T10:00:00"})
            ev_d2 = _u.ler_recusas()[rel_d]
            caso("Recusa repetida: fica o dia em que começou (situação e conferência), a data da última vai em quando; depois do "
                 "aceite, a nova recusa começa no dia dela; o rótulo da situação diz que é a trava da montagem",
                 ev_d1["desde"] == "2026-11-20T10:00:00" and ev_d1["quando"] == "2026-12-19T10:00:00"
                 and ev_d2["desde"] == "2026-12-27T10:00:00"
                 and any(t.startswith("Segurado pela trava da montagem") and "(desde 2026-11-20)" in t for t in sem_fonte_d)
                 and _u.tipo_da_recusa({"perdas": [["p/cid=8", 0, 0, "x"]]}) == "trava"
                 and _u.tipo_da_recusa({"perdas": [["cid=8", 40, 0, "x"]]}) == "cobertura")
            # lugares segurados: 3 ou mais nas rodadas dos últimos 7 dias trava a rodada (10); um segurado há mais de 14 dias é
            # aviso (1 alerta por todos, não trava sozinho)
            from datetime import datetime as _dt
            agora_s = _dt(2026, 12, 22, 12)
            def seg(n_recentes, n_velhos=0, n_antigos_quietos=0):
                partes = [(f"a#cid={i}", {"estado": "recusado", "quando": "2026-12-22T09:00:00", "desde": "2026-12-22T09:00:00"})
                          for i in range(n_recentes)]
                partes += [(f"a#cid=v{i}", {"estado": "recusado", "quando": "2026-12-22T09:00:00", "desde": "2026-12-01T09:00:00"})
                           for i in range(n_velhos)]
                partes += [(f"a#cid=q{i}", {"estado": "recusado", "quando": "2026-12-08T09:00:00"}) for i in range(n_antigos_quietos)]
                return conferir.contar_checagens(conferir.checagens_segurados(partes, agora_s))[0]
            caso("Lugares segurados: 2 nesta semana não alertam; 3 travam a rodada (10), também os que continuam segurados; 1 há "
                 "mais de 14 dias é aviso (1), e 2 também (1 por todos); um segurado há 14 dias sem rodada que o segure de novo nesta "
                 "semana não conta como desta semana",
                 seg(2) == 0 and seg(3) == 10 and seg(0, 1) == 1 and seg(0, 2) == 1 and seg(0, 9) == 10 + 1 and seg(2, 1) == 10 + 1
                 and seg(1, 0, 1) == 1 and conferir.checagens_segurados([], agora_s)
                 and conferir.contar_checagens(conferir.checagens_segurados([], agora_s))[0] == 0
                 and conferir.contar_checagens(conferir.checagens_segurados(partes=[("a#cid=v", {"estado": "recusado",
                     "quando": "2026-12-22T09:00:00", "desde": "2026-12-01T09:00:00"})], agora=agora_s))[2] == [])
            # 19/12/2026 (revisão): nas Câmaras e nas Prefeituras, a trava e depois a gravação por partes (como em escrever): a
            # gravação não pode dar como aceita a parte que a trava segurou (a anterior dela voltou para os dados)
            pasta_g = tmp_t / "gravacao"
            pasta_g.mkdir()
            arq_cg, arq_pg = pasta_g / "camaras.json", pasta_g / "prefeituras.json"
            _u.gravar_json(arq_cg, cam({"1": (10, 10), "2": (10, 10)}, 1))
            _u.gravar_json(arq_pg, juntar(pref("33", 0, sem_sec=regra_rio), pref("24", 17)))
            seg_c = vc.trava_cadeiras(cam({"1": (10, 11), "2": (10, 10)}, 2), arq_cg, "cid", ("meta", "cidades"))
            seg_p = vc.trava_cadeiras(juntar(pref("33", 0, sem_sec=regra_rio, valor=2), pref("24", 9, valor=2)), arq_pg, "cid",
                                      ("meta", "cidades"), tipo="prefeitura")
            ok_cg = _u.gravar_json_por_parte(arq_cg, seg_c)
            ok_pg = _u.gravar_json_por_parte(arq_pg, seg_p)
            ev_g = _u.ler_recusas()
            k_c, k_p = f"{_u._rel(arq_cg)}#cid=1", f"{_u._rel(arq_pg)}#cid=24"
            presas_g = [(a, e) for a, e in conferir.partes_recusadas() if a in (k_c, k_p)]
            caso("Trava e gravação juntas (camaras.json e prefeituras.json): a parte segurada continua recusada depois da "
                 "gravação, a outra entra, e a checagem dos lugares segurados conta as duas",
                 ok_cg and ok_pg and ev_g[k_c]["estado"] == "recusado" and ev_g[k_p]["estado"] == "recusado"
                 and _j.loads(arq_cg.read_text())["meta"]["cidades"]["1"]["v"] == 1
                 and _j.loads(arq_cg.read_text())["meta"]["cidades"]["2"]["v"] == 2
                 and _j.loads(arq_pg.read_text())["meta"]["cidades"]["24"]["v"] == 1
                 and _j.loads(arq_pg.read_text())["meta"]["cidades"]["33"]["v"] == 2
                 and len(presas_g) == 2 and conferir.checagens_segurados(presas_g)[0][1] == 0)
            # na rodada seguinte, a cidade passa: a trava aceita e a gravação também
            vc.trava_cadeiras(cam({"1": (10, 10), "2": (10, 10)}, 3), arq_cg, "cid", ("meta", "cidades"))
            _u.gravar_json_por_parte(arq_cg, cam({"1": (10, 10), "2": (10, 10)}, 3))
            caso("Trava e gravação: na rodada seguinte, a cidade que passa é aceita",
                 _u.ler_recusas()[k_c]["estado"] == "aceito" and _j.loads(arq_cg.read_text())["meta"]["cidades"]["1"]["v"] == 3)
            # o Mac grava a hora de Brasília e o GitHub, UTC: sem o fuso, a recusa do Mac às 22h (01h UTC) parecia mais velha
            # que o aceite do GitHub às 00h30 UTC do dia seguinte
            k_f = "site/dados/camaras.json#cid=fuso"
            _u._eventos = None
            (tmp_t / "recusas_brasil.json").write_text(_j.dumps({k_f: {"estado": "recusado", "quando": "2026-12-19T22:00:00"}}))
            (tmp_t / "recusas_exterior.json").write_text(_j.dumps({k_f: {"estado": "aceito", "quando": "2026-12-20T00:30:00"}}))
            fuso_1 = _u.ler_recusas()[k_f]["estado"]
            (tmp_t / "recusas_exterior.json").write_text(_j.dumps({k_f: {"estado": "aceito", "quando": "2026-12-20T01:30:00"}}))
            fuso_2 = _u.ler_recusas()[k_f]["estado"]
            caso("Recusas: a ordem dos eventos dos dois lugares é pelo instante em UTC (Mac na hora de Brasília, GitHub em UTC; "
                 "os novos com o fuso)",
                 fuso_1 == "recusado" and fuso_2 == "aceito" and _dt.fromisoformat(_u._agora_iso()).tzinfo is not None
                 and _u.instante("2026-12-19T22:00:00-03:00") == _u.instante("2026-12-20T01:00:00", "exterior"))
            # a recusa de um lugar que saiu da base (não está mais no arquivo) não fica para sempre
            _u._eventos = None
            (tmp_t / "recusas_exterior.json").write_text(_j.dumps({}))
            (tmp_t / "recusas_brasil.json").write_text(_j.dumps({f"{_u._rel(arq_cg)}#cid=999": {"estado": "recusado",
                                                                  "quando": "2026-11-01T10:00:00"}}))
            caso("Recusas: o lugar que não está mais no arquivo fica de fora da conferência e da situação",
                 conferir.partes_recusadas() == [] and _sit.recusas_ativas() == ({}, [])
                 and conferir.contar_checagens(conferir.checagens_segurados())[0] == 0)
        finally:
            _u._arquivo_eventos, _u._eventos = guardados_t
    # Goiás (19/12/2026): os dias no cargo pela página "Deputados fora do exercício" da Alego (go.linha_do_tempo)
    from datetime import date as _dg
    from .assembleias import go as alego
    af_go = pd.DataFrame([  # como a página, em 12/2026 (1 e 2 titulares, 11 e 12 suplentes, 3 o que morreu, 4 e 13 outra troca)
        {"id": "1", "nome": "T1", "tipo": "Licença para tratamento de saúde", "afastamento": "02/04/2026", "retorno": "03/08/2026"},
        {"id": "1", "nome": "T1", "tipo": "Licença para Tratar de Interesses Particulares", "afastamento": "02/05/2026", "retorno": ""},
        {"id": "1", "nome": "T1", "tipo": "Retorno do Titular", "afastamento": "04/08/2026", "retorno": "04/08/2026"},
        {"id": "1", "nome": "T1", "tipo": "Licença para Tratar de Interesses Particulares", "afastamento": "21/08/2026", "retorno": ""},
        {"id": "2", "nome": "T2", "tipo": "Licença para Tratar de Interesses Particulares", "afastamento": "13/05/2026", "retorno": "03/08/2026"},
        {"id": "2", "nome": "T2", "tipo": "Licença para tratamento de saúde", "afastamento": "13/06/2026", "retorno": "12/10/2026"},
        {"id": "2", "nome": "T2", "tipo": "Licença para Tratar de Interesses Particulares", "afastamento": "21/08/2026", "retorno": ""},
        {"id": "11", "nome": "S1", "tipo": "Retorno do Titular", "afastamento": "03/08/2026", "retorno": ""},
        {"id": "12", "nome": "S2", "tipo": "Retorno do Titular", "afastamento": "03/08/2026", "retorno": ""},
        {"id": "11", "nome": "S1", "tipo": "Retorno do Titular", "afastamento": "07/10/2026", "retorno": ""},
        {"id": "12", "nome": "S2", "tipo": "Retorno do Titular", "afastamento": "07/10/2026", "retorno": ""},
        {"id": "3", "nome": "T3", "tipo": "Falecimento", "afastamento": "26/09/2026", "retorno": ""},
        {"id": "13", "nome": "S3", "tipo": "Suplência", "afastamento": "30/09/2025", "retorno": ""},
        {"id": "4", "nome": "T4", "tipo": "Licença para Tratar de Interesses Particulares", "afastamento": "01/09/2025", "retorno": "17/11/2025"},
        {"id": "14", "nome": "S4", "tipo": "Retorno do Titular", "afastamento": "17/11/2025", "retorno": ""}])
    mand_go = [{"codigo": 11, "inicio": "2026-04-01", "fim": ""}, {"codigo": 12, "inicio": "2026-05-01", "fim": ""},
               {"codigo": 13, "inicio": "2025-09-01", "fim": "2025-09-30"}, {"codigo": 14, "inicio": "2025-10-01", "fim": "2025-11-30"}]
    av_go = []
    ex_go, fora_go = alego.linha_do_tempo(af_go, mand_go, av_go, {11: {202604, 202610}, 12: {202605, 202609}})
    longe = _dg(9999, 12, 31)
    caso("Goiás: licenças sobrepostas acabam na volta do titular; licença sem retorno acaba quando os suplentes saem com a volta "
         "dos titulares; o suplente começa no dia do afastamento do seu titular (na ordem das datas); falecimento; Suplência sem par",
         ex_go[1] == [(_dg(2000, 1, 1), _dg(2026, 4, 1)), (_dg(2026, 8, 3), _dg(2026, 8, 20)), (_dg(2026, 10, 7), longe)]
         and ex_go[2] == [(_dg(2000, 1, 1), _dg(2026, 5, 12)), (_dg(2026, 8, 3), _dg(2026, 8, 20)), (_dg(2026, 10, 7), longe)]
         and ex_go[11] == [(_dg(2026, 4, 2), _dg(2026, 8, 2)), (_dg(2026, 8, 21), _dg(2026, 10, 6))]
         and ex_go[12] == [(_dg(2026, 5, 13), _dg(2026, 8, 2)), (_dg(2026, 8, 21), _dg(2026, 10, 6))]
         and ex_go[3] == [(_dg(2000, 1, 1), _dg(2026, 9, 26))] and ex_go[13] == [(_dg(2025, 9, 1), _dg(2025, 9, 29))]
         and ex_go[14] == [(_dg(2025, 10, 1), _dg(2025, 11, 16))] and fora_go == {3: "2026-09-26"} and av_go == [])
    av_go2 = []
    alego.linha_do_tempo(af_go[af_go.id != "2"], mand_go, av_go2, {})
    caso("Goiás: dois suplentes saem com a volta do titular e só um titular volta: aviso (sem historico_oficial)",
         any("2 suplente(s)" in a for a in av_go2))
    mand_go3 = mand_go + [{"codigo": 1, "inicio": "2025-01-01", "fim": ""}]
    from .assembleias import comum as comum_ass
    novos_go = comum_ass.por_dia_oficial(mand_go3, ex_go, 202610, {1: {202608}}, [], "na lista")
    caso("Goiás: o mês inteiro de licença sai do período (nunca fica com R$ 0), e os dias do mês de volta ficam",
         [(m["inicio"], m["fim"]) for m in novos_go if m["codigo"] == 1]
         == [("2025-01-01", "2026-04-01"), ("2026-08-03", "2026-08-20"), ("2026-10-07", "")])
    # ALRS (19/12/2026): no cargo pelas Presenças em Plenário (rs.meses_pelas_presencas e a leitura da página)
    from .assembleias import rs as alrs
    with _tf.TemporaryDirectory() as tmp_rs:
        tmp_rs = _P(tmp_rs)
        sit = {k: 0 for k in alrs.SITUACOES}
        linhas_rs = [{"ano": 2025, "mes": 1, "codigo": -1, "nome": "", **sit, "lido": "2025-02-15"}]
        for am in range(202502, 202508):
            for cod_rs, nome_rs, de, ate in ((1, "A", 202502, 202507), (2, "B", 202502, 202504), (9, "Carlos C", 202505, 202507)):
                if de <= am <= ate:
                    linhas_rs.append({"ano": am // 100, "mes": am % 100, "codigo": cod_rs, "nome": nome_rs, **dict(sit, presenca=3), "lido": "2025-09-15"})
        pd.DataFrame(linhas_rs).to_csv(tmp_rs / "presencas.csv", index=False)
        gab_rs = pd.DataFrame([{"codigo": 1, "nome": "A"}, {"codigo": 2, "nome": "B"}])
        sq_rs = {"A": {"sq": "100"}, "B": {"sq": "200"}, "Carlos C": {"sq": "300"}}
        with mock.patch.object(alrs, "PASTA", tmp_rs), mock.patch.object(alrs, "_tse", lambda n, tse: sq_rs.get(n, {})):
            mp_rs = alrs.meses_pelas_presencas({}, gab_rs, 202509, {100, 200, 300})
            pd.DataFrame(linhas_rs + [dict(linhas_rs[-1], codigo=77, nome="Zé")]).to_csv(tmp_rs / "presencas.csv", index=False)
            sem_rs = alrs.meses_pelas_presencas({}, gab_rs, 202509, {100, 200, 300})
        caso("ALRS: no cargo nos meses em que aparece nas presenças (pelo gabinete ou, sem ele, pelo nome no TSE); o mês sem sessão "
             "fica como o anterior (jan/2025, como o primeiro); nome que não se acha: ficam os meses da folha",
             mp_rs == {100: set(range(202501, 202510)), 200: set(range(202501, 202505)), 300: set(range(202505, 202510))}
             and sem_rs is None)
    html_rs = ("<div>presencas-plenario</div><article data-item='" + __import__("html").escape(__import__("json").dumps(
        {"ano": 2026, "mes": "agosto", "mesNumerico": 8, "presenca": 2, "faltaJustificada": 1, "codProponente": "2163",
         "nomeProponente": "Professor  Bonatto"})) + "'>")
    with mock.patch.object(alrs, "_pedir", return_value=mock.Mock(text=html_rs)):
        lido_rs = alrs._presencas_do_mes(202608)
        try:
            alrs._presencas_do_mes(202609)
            outro_mes = False
        except ValueError:
            outro_mes = True
    caso("ALRS: a página das presenças dá o deputado, o número do gabinete e as sessões em cada situação; página de outro mês é erro",
         lido_rs == [{"ano": 2026, "mes": 8, "codigo": 2163, "nome": "Professor Bonatto", **dict({k: 0 for k in alrs.SITUACOES},
                                                                                                  presenca=2, faltaJustificada=1)}]
         and outro_mes)
    # Alece (19/12/2026): os atos de licença, posse, volta e saída das atas do plenário (ce.atos_da_ata) e os dias no cargo
    from coleta.assembleias import ce as alece
    from datetime import date as _d
    ata_ce = ("ATA DA 50ª SESSÃO ORDINÁRIA. Às nove horas do dia cinco de agosto do ano de dois mil e vinte e cinco, compareceram "
              "os Senhores Deputados. LEITURA DE ATOS DA PRESIDÊNCIA: 170/2025 - Concede ao Deputado David Durand, na forma do § 2.º do "
              "art. 151 do Regimento Interno, licença para tratar de interesse particular pelo período de 120 (cento e vinte) dias, "
              "com início no dia 5 de agosto do corrente ano. 171/2025 - Concede à Deputada Dra. Silvana, na forma do § 2.º do art. "
              "151 do Regimento Interno, licença para investitura no cargo de Secretária de Estado, a partir do dia 1.º de agosto do "
              "corrente ano. LEITURA DE CORRESPONDÊNCIAS: Memo S/N - Gabinete da Deputada Lia Gomes - Comunica a exoneração da "
              "Deputada Lia Gomes do cargo de Secretária de Estado e seu retorno, a partir do dia 2 de agosto, ao exercício de suas "
              "atividades parlamentares nesta Casa Legislativa. COMUNICADO DA PRESIDÊNCIA O Senhor Presidente comunicou que foi "
              "concedida ao Deputado David Durand licença, a partir desta data. Desta forma, informou que retorna ao exercício "
              "parlamentar o Deputado Manoel Duca, ficando dispensado de prestar o Termo de compromisso de posse. O Senhor "
              "Presidente informou que o Deputado Léo Suricate manifestou-se, momentaneamente, impossibilitado de dar continuidade "
              "ao exercício parlamentar. In continenti, convocou a suplente, a Senhora Zuleide Fernandes de Queiroz (nome "
              "parlamentar - Deputada Professora Zuleide). Formalizada a leitura do Termo de Compromisso de Posse, o Senhor "
              "Presidente declarou empossada a Deputada Professora Zuleide no exercício Parlamentar. Nada mais havendo a tratar.")
    sessao_ce = alece.data_da_sessao(ata_ce)
    atos_ce = alece.atos_da_ata(ata_ce, sessao_ce)
    caso("Alece: na ata, a data da sessão por extenso, a licença (início e dias), a volta do secretário, a posse e a saída do suplente, "
         "com o par de quem entra; nada além de nome e datas",
         sessao_ce == _d(2025, 8, 5)
         and {(a["ato"], a["nome"], a["inicio"], a["dias"], a["par"]) for a in atos_ce} == {
             ("licenca", "David Durand", "2025-08-05", 120, ""), ("licenca", "Dra. Silvana", "2025-08-01", "", ""),
             ("volta", "Lia Gomes", "2025-08-02", "", ""), ("licenca", "David Durand", "2025-08-05", "", ""),
             ("entra", "Manoel Duca", "2025-08-05", "", "David Durand"), ("sai", "Léo Suricate", "2025-08-05", "", ""),
             ("entra", "Professora Zuleide", "2025-08-05", "", "Léo Suricate")}
         and alece.data_da_sessao("Às nove horas do dia 3 (três) de dezembro do ano de dois mil e vinte cinco, compareceram") == _d(2025, 12, 3))
    atos_m = [{"ata": "1", "sessao": "2025-03-13", "ato": "licenca", "nome": "T1", "inicio": "2025-03-13", "dias": "120", "par": ""},
              {"ata": "1", "sessao": "2025-03-13", "ato": "entra", "nome": "S1", "inicio": "2025-03-13", "dias": "", "par": "T1"},
              {"ata": "2", "sessao": "2025-03-20", "ato": "licenca", "nome": "T1", "inicio": "", "dias": "120", "par": ""},
              {"ata": "3", "sessao": "2025-07-01", "ato": "prorrogacao", "nome": "T1", "inicio": "", "dias": "30", "par": ""},
              {"ata": "4", "sessao": "2026-04-01", "ato": "volta", "nome": "T2", "inicio": "2026-04-01", "dias": "", "par": ""},
              {"ata": "5", "sessao": "2025-08-07", "ato": "sai", "nome": "S2", "inicio": "2025-08-07", "dias": "", "par": ""}]
    av_m = []
    tit_m, sup_m = alece.exercicio_pelas_atas(atos_m, av_m)
    caso("Alece: o titular fica fora do início ao fim da licença, com a prorrogação (a licença citada de novo é a mesma); a volta sem "
         "licença nas atas quer dizer fora desde antes delas; o suplente sai na véspera da volta do titular; quem só sai já estava",
         tit_m["T1"] == [(alece.INICIO_ATAS, _d(2025, 3, 12)), (_d(2025, 8, 10), None)]
         and tit_m["T2"] == [(_d(2026, 4, 1), None)] and len(av_m) == 1
         and sup_m["S1"] == [(_d(2025, 3, 13), "entra"), (_d(2025, 8, 10), "sai")] and sup_m["S2"] == [(_d(2025, 8, 7), "sai")])
    caso("Alece: o suplente fica nos meses da folha, com o dia da posse no primeiro e a véspera da saída no último",
         alece.dias_dos_suplentes({202503, 202504, 202505, 202506, 202507, 202508}, sup_m["S1"]) == [(_d(2025, 3, 13), _d(2025, 8, 9))]
         and alece.dias_dos_suplentes({202501, 202502, 202508}, sup_m["S2"]) == [(_d(2025, 1, 1), _d(2025, 2, 28)), (_d(2025, 8, 1), _d(2025, 8, 6))])
    antes_m = [{"codigo": 1, "inicio": "2025-01-01", "fim": None}, {"codigo": 2, "inicio": "2025-01-01", "fim": None}]
    av_l = []
    fica = alece._licenciado_o_tempo_todo(antes_m, [], {1: [(_d(2023, 2, 1), _d(2023, 3, 1))]}, av_l)
    caso("Alece: o titular pago pela folha e licenciado em todos os meses com dados não some (fica o último período no cargo, de "
         "antes); sem nenhum dia no cargo nas atas, ficam os meses na folha",
         fica == [{"codigo": 1, "inicio": "2023-02-01", "fim": "2023-03-01"}, {"codigo": 2, "inicio": "2025-01-01", "fim": None}]
         and len(av_l) == 1)
    obs_l = {}
    alece._licenciado_o_tempo_todo(antes_m, [], {1: [(_d(2023, 2, 1), _d(2023, 3, 1))]}, [], obs_l, {1: "Oriel Filho"})
    caso("Alece: o licenciado o tempo todo ganha a observação, com o mês da licença",
         obs_l == {1: "Licenciado para ser secretário de Estado desde março de 2023; a folha da Alece continua pagando."})
    # o suplente sem o ato de posse começa no início da licença do titular que ninguém mais ocupou (Tin Gomes, 02/2025)
    tit_s = {"Fernando Santana": [(alece.INICIO_ATAS, _d(2025, 2, 2))], "Outro": [(alece.INICIO_ATAS, _d(2025, 2, 9))]}
    atos_s = [{"ato": "entra", "nome": "Fulano", "inicio": "2025-02-10", "sessao": "2025-02-10", "par": "Outro"}]
    sup_s = {"Tin Gomes": [(_d(2026, 8, 11), "entra")], "Fulano": [(_d(2025, 2, 10), "entra")]}
    mats_s = {"Tin Gomes": {"mat": 7}, "Fulano": {"mat": 8}}
    ini_s = alece._inicios_sem_posse(tit_s, sup_s, atos_s, {7: {202501 + i for i in range(3)} - {202501}, 8: {202502}}, mats_s.get)
    caso("Alece: o suplente sem a posse nas atas começa no início da licença que nenhum outro suplente ocupou",
         ini_s == {"Tin Gomes": {202502: _d(2025, 2, 3)}}
         and alece.dias_dos_suplentes({202502, 202503}, sup_s["Tin Gomes"], ini_s["Tin Gomes"]) == [(_d(2025, 2, 3), _d(2025, 3, 31))])
    ata_r = ("COMUNICADO DA PRESIDÊNCIA O Senhor Presidente informou que na última sexta, dia 7 de agosto, retornaram as atividades "
             "parlamentares os Deputados Sérgio Aguiar e Sargento Reginauro. Informou também que nesta data foi concedido licença para "
             "tratar de interesse particular pelo prazo de 120 (cento e vinte) dias ao Deputado Sargento Reginauro, retornando ao "
             "exercício parlamentar o Deputado Tony Brito. PRIMEIRO EXPEDIENTE")
    atos_r = alece.atos_da_ata(ata_r, _d(2026, 8, 11))
    caso("Alece: \"retornaram ... os Deputados X e Y\" (com o dia citado antes) e \"retornando ao exercício parlamentar o Deputado Z\"",
         {(a["ato"], a["nome"], a["inicio"], a["par"]) for a in atos_r} >= {
             ("volta", "Sérgio Aguiar", "2026-08-07", ""), ("volta", "Sargento Reginauro", "2026-08-07", ""),
             ("entra", "Tony Brito", "2026-08-11", "Sargento Reginauro")})
    atos_t = [{"ata": "1", "sessao": "2026-03-24", "ato": "licenca", "nome": "T", "inicio": "2026-03-09", "dias": "151", "par": ""},
              {"ata": "1", "sessao": "2026-03-24", "ato": "entra", "nome": "S", "inicio": "2026-03-24", "dias": "", "par": "T"},
              {"ata": "2", "sessao": "2026-08-11", "ato": "volta", "nome": "T", "inicio": "2026-08-07", "dias": "", "par": ""},
              {"ata": "2", "sessao": "2026-08-11", "ato": "licenca", "nome": "T", "inicio": "2026-08-11", "dias": "120", "par": ""},
              {"ata": "2", "sessao": "2026-08-11", "ato": "entra", "nome": "S", "inicio": "2026-08-11", "dias": "", "par": "T"}]
    _, sup_t = alece.exercicio_pelas_atas(atos_t, [])
    caso("Alece: o suplente sai na volta do titular e entra de novo na licença seguinte quando a ata registra a nova entrada "
         "(Tony Brito fora de 07 a 10/08/2026); os dias ficam com a interrupção, no meio dos meses da folha",
         sup_t["S"][:3] == [(_d(2026, 3, 24), "entra"), (_d(2026, 8, 7), "sai"), (_d(2026, 8, 11), "entra")]
         and alece.dias_dos_suplentes({202603 + i for i in range(9)}, sup_t["S"]) == [(_d(2026, 3, 24), _d(2026, 8, 6)), (_d(2026, 8, 11), _d(2026, 11, 30))])
    # ALRS: o mês com mais de uma linha na folha soma todas (Dimas Costa, 02/2026)
    l_rs = alrs.linha_da_folha([{"cargoFuncao": "EXONERADO", "remuneracaoTotalBruta": "R$ 2.483,72", "parcelasIndenizatorias": "R$ 0,00"},
                                {"cargoFuncao": "Deputado Estadual", "remuneracaoTotalBruta": "R$ 29.804,67", "parcelasIndenizatorias": "R$ 0,00"}],
                               202602, "3617050", "Dimas Costa")
    caso("ALRS: a folha do mês soma todas as linhas do número funcional, com o cargo da que não é de exonerado",
         abs(l_rs["bruta"] - 32288.39) < 0.01 and l_rs["cargo"] == "Deputado Estadual" and l_rs["mes"] == 2
         and alrs.linha_da_folha([], 202602, "1", "X") is None)
    caso("Alerj: mês que passaria das cadeiras perde os meses sem verba no DOCIGP, nunca os com verba",
         linhas[2]["meses"] == {202606} and linhas[1]["meses"] == {202606, 202607} and linhas[3]["meses"] == {202607})
    caso("Conferência: o último mês da verba é o último com deputados de verdade (não conta mês de poucos casos, senador nem outra categoria)",
         conferir.ultimo_mes_da_verba(lanc, (2026, 11)) == ((2026, 7), 4))
    caso("Conferência: atraso de 6 meses ainda passa, de 7 não",
         conferir.ATRASO_MAXIMO_VERBA - conferir.ultimo_mes_da_verba(lanc, (2027, 1))[1] >= 0
         and conferir.ATRASO_MAXIMO_VERBA - conferir.ultimo_mes_da_verba(lanc, (2027, 2))[1] < 0)
    caso("Conferência: sem nenhuma verba de gabinete, o atraso é enorme (falha)",
         conferir.ultimo_mes_da_verba(lanc[lanc.mes != 7].query("mes != 6"), (2026, 11)) == ((None, None), 99))
    caso("Conferência: mês novo publicado vira o mês conferido", conferir.ultimo_mes_da_verba(
         pd.concat([lanc, verba((2026, 8, 520))]), (2026, 11)) == ((2026, 8), 3))
    # 03/11/2026: portaltp devolveu um objeto com a "mensagem" para o mês que ainda não saiu (Porto Velho, 10/2026) e o robô
    # tentou ler a frase como se fosse registro; o portal de SP devolveu HTTP 503 e o max() da lista vazia derrubou a etapa
    from .folhas_estaduais import sp
    from .vereadores import portaltp
    msg = {"mensagem": "Informamos que, no período consultado, não houve informações disponibilizadas pelo Município."}
    caso("portaltp: mês sem dados (objeto com a mensagem) vale como lista vazia", portaltp._lista(msg, "/api/x", 202610) == [])
    caso("portaltp: lista de registros passa como está", portaltp._lista([{"nome": "A"}], "/api/x", 202601) == [{"nome": "A"}])
    try:
        portaltp._lista({"erro": "outro formato"}, "/api/x", 202610)
        caso("portaltp: objeto de outro formato é erro, não mês vazio", False)
    except RuntimeError:
        caso("portaltp: objeto de outro formato é erro, não mês vazio", True)
    try:
        sp._arquivos("<html><h2>Service Unavailable</h2></html>")
        caso("SP: página sem a lista de arquivos dá erro claro (e não max() de lista vazia)", False)
    except RuntimeError:
        caso("SP: página sem a lista de arquivos dá erro claro (e não max() de lista vazia)", True)
    arq = sp._arquivos('<a href="historico/remuneracao_Setembro_2026.rar"></a><a href="txt/RemuneracaoAtivos.csv"></a>')
    caso("SP: a lista traz a série histórica e o mês atual (o seguinte ao último)", sorted(arq) == [202609, 202610])
    # 09/11/2026 (balanço): o histórico da Câmara põe "SUPLENCIA" e "Exercício" no mesmo dia (vale a ordem da API) e o
    # suplente convocado às vezes não ganha o evento "Exercício"; ordenar por (data, situação) deixava Marcos Braz sem
    # nenhum mês no cargo
    from datetime import date
    from . import balanco
    ev = [["2023-02-01", 57, None], ["2026-05-28", 57, "SUPLENCIA"], ["2026-05-28", 57, "CONVOCADO"], ["2026-05-28", 57, "Exercício"],
          ["2026-10-10", 57, "SUPLENCIA"]]
    caso("Balanço: SUPLENCIA e Exercício no mesmo dia, na ordem da API", balanco._intervalos_camara(ev, date(2026, 10, 31))
         == [(date(2026, 5, 28), date(2026, 10, 10))])
    ev = [["2024-12-04", 57, "CONVOCADO"], ["2025-11-13", 57, "SUPLENCIA"]]
    caso("Balanço: CONVOCADO sem 'Exercício' depois conta como exercício", balanco.meses_em_exercicio(ev, date(2026, 10, 31))
         == {a * 100 + m for a in (2024, 2025) for m in range(1, 13) if 202412 <= a * 100 + m <= 202511})
    fr = balanco._fracoes([(date(2024, 6, 16), date(2024, 7, 31))], date(2026, 10, 31))
    caso("Balanço: meio mês no cargo conta 0,5", fr == {202406: 0.5, 202407: 1.0})
    vig = [(date(2023, 2, 1), 100.0), (date(2026, 2, 20), 128.0)]
    caso("Balanço: limite da cota no mês da mudança, pelos dias", abs(balanco.limite_do_mes(vig, 202602) - (100 * 19 + 128 * 9) / 28) < 1e-9
         # com tolerância: a soma dia a dia dá 100,00000000000001 sem a soma compensada do Python 3.12 (o GitHub usa outra versão)
         and abs(balanco.limite_do_mes(vig, 202601) - 100.0) < 1e-9 and abs(balanco.limite_do_mes(vig, 202603) - 128.0) < 1e-9)
    # 03/11/2026: a folha de out/2026 de Salvador saiu com 1 dos 19 secretários (o portal publica aos poucos)
    from .prefeituras import salvador
    ant = pd.DataFrame([{"aaaamm": 202609, "tp": "pr" if i == 0 else "se"} for i in range(19)])
    caso("Salvador: mês com 1 de 19 pessoas é folha incompleta", salvador.incompleto([{"tp": "se"}], ant, 202610))
    caso("Salvador: mês completo passa", not salvador.incompleto([{"tp": "pr"}] + [{"tp": "se"}] * 17, ant, 202610))
    caso("Salvador: primeiro mês guardado não tem com o que comparar", not salvador.incompleto([{"tp": "se"}], ant.iloc[0:0], 202501))
    # 04/11/2026: a Alepi recebe as notas da verba aos poucos; ago/2026 ficou com 2 deputados porque só os 2 últimos meses
    # eram relidos
    from .assembleias import pi
    vb = pd.DataFrame([{"ano": 2026, "mes": m, "parlamentar": f"D{i}"} for m in range(1, 8) for i in range(30)]
                      + [{"ano": 2026, "mes": 8, "parlamentar": f"D{i}"} for i in range(2)]
                      + [{"ano": 2026, "mes": 9, "parlamentar": f"D{i}"} for i in range(20)])
    caso("Alepi: meses com a verba pela metade são relidos", pi.incompletos(vb, [202600 + m for m in range(1, 11)]) == [202608, 202609, 202610])
    # revisão de 10/11/2026: convocação com posse depois (Priscila Costa: convocada 9/7/2026, posse 6/8/2026); limite da
    # cota em fev/2026 (mudou no dia 20) para quem esteve no cargo só parte do mês (Soldado Noelio, 11 a 28/02)
    ev = [["2026-07-09", 57, "CONVOCADO"], ["2026-07-09", 57, "CONVOCADO"], ["2026-08-06", 57, "Exercício"]]
    caso("Balanço: com posse depois da convocação, vale a posse", balanco._intervalos_camara(ev, date(2026, 10, 31))
         == [(date(2026, 8, 6), date(2026, 10, 31))])
    dias = [date(2026, 2, d) for d in range(11, 29)]
    esperado = (100 * 9 + 128 * 9) / 28  # 11 a 19/02 no valor antigo, 20 a 28/02 no novo
    caso("Balanço: limite da cota pelos dias em exercício, com a mudança no meio do mês",
         abs(balanco.limite_dos_dias(vig, dias) - esperado) < 1e-9)
    # terceira revisão (10/11/2026): pesos da equipe, da cota e dos outros gastos do Senado; convocação de um dia
    def lin(pid, am, grupo, cat, v, rat=False):
        return {"id_politico": pid, "ano": am // 100, "mes": am % 100, "grupo": grupo, "categoria": cat, "descricao": "x",
                "valor": v, "fonte": "f", "rateado": rat}
    L = []
    for pid in ("dep-1", "dep-2"):
        L += [lin(pid, 202500 + m, "ganha", "salario", 46366.19) for m in range(1, 6)]
        L += [lin(pid, 202500 + m, "custa", "cota_parlamentar", 40000) for m in range(1, 6)]
        L += [lin(pid, 202500 + m, "equipe", "assessores_gabinete", 130000) for m in range(1, 6)]
    L.append(lin("dep-1", 202506, "equipe", "assessores_gabinete", 130000))  # 1 dia no cargo, o resto de licença
    L.append(lin("dep-2", 202506, "custa", "cota_parlamentar", 3000))  # nota depois da saída, sem licença
    L += [lin("sen-9", 202500 + m, "ganha", "salario", 46366.19) for m in range(1, 4)]
    L += [lin("sen-9", 202500 + m, "custa", "outros_gastos_mandato", 1000, True) for m in range(1, 7)]
    L.append(lin("sen-9", 202502, "equipe", "assessores_gabinete", -500))  # estimativa negativa (0 assessores)
    pol = [{"id": "dep-1", "casa": "camara", "nome": "A", "uf": "SP"}, {"id": "dep-2", "casa": "camara", "nome": "B", "uf": "SP"},
           {"id": "dep-3", "casa": "camara", "nome": "C", "uf": "SP"},
           {"id": "sen-9", "casa": "senado", "nome": "D", "uf": "SP", "exercicios": [{"inicio": "2025-01-01", "fim": "2025-03-31"}]}]
    hist = {"1": [["2025-01-01", 57, "Exercício"], ["2025-06-01", 57, "Licença"]],
            "2": [["2025-01-01", 57, "Exercício"], ["2025-05-31", 57, "SUPLENCIA"]],
            "3": [["2025-03-10", 57, "CONVOCADO"], ["2025-03-10", 57, "SUPLENCIA"]]}
    df = balanco.calcular(pd.DataFrame(L), pol, hist, hoje=date(2025, 6, 30))[0].set_index("id")
    caso("Balanço: verba de gabinete do mês com 1 dia no cargo pesa o gasto ÷ o disponível (não passa de 100%)",
         df.loc["dep-1", "e_n"] > 5.9 and df.loc["dep-1", "e_pct"] <= 100)
    caso("Balanço: nota da cota num mês sem exercício nem licença fica no gasto, sem contar o mês",
         abs(df.loc["dep-2", "c_n"] - 5) < 0.01 and df.loc["dep-2", "c"] == 203000)
    caso("Balanço: outros gastos do Senado (valor anual repartido) contam só os meses no cargo", abs(df.loc["sen-9", "o_n"] - 3) < 0.01)
    caso("Balanço: convocação e suplência no mesmo dia, sem pagamento, não contam como mês no cargo", "dep-3" not in df.index)
    caso("Balanço: equipe estimada negativa do Senado conta zero", df.loc["sen-9", "e"] == 0)
    # 18/11/2026: nov/2026 (mês em curso, folha até out) entrava no gasto da cota sem limite nem meses no divisor
    L2 = L + [lin(pid, 202506, "custa", "cota_parlamentar", 9000) for pid in ("dep-1", "dep-2")]
    df2, faixas2 = balanco.calcular(pd.DataFrame(L2), pol, hist, hoje=date(2025, 6, 30))[:2]
    df2 = df2.set_index("id")
    caso("Balanço: cota só até o último mês da folha (o mês em curso fica fora da % do limite e da média)",
         faixas2["d"]["c"][1] == 202505 and abs(df2.loc["dep-1", "c_m"] - df.loc["dep-1", "c_m"]) < 1e-9
         and df2.loc["dep-1", "c"] == df.loc["dep-1", "c"] + 9000)
    caso("Balanço: meses sem pagamento e de licença com subsídio em fração, sem passar dos meses no cargo",
         (df.r_sem_pagamento <= df.mc + 1e-9).all() and (df.r_n <= df.mc + df.r_licenca + 1e-6).all())
    # 25/12/2026: o balanço com o mesmo corte das páginas (site.meses_fechados): a cota depois do último mês fechado fica no total
    try:
        df3, faixas3 = balanco.calcular(pd.DataFrame(L), pol, hist, hoje=date(2025, 6, 30),
                                        fechados={"d": {"g": 202505, "c": 202503, "e": 202505}})[:2]
        df3 = df3.set_index("id")
        ok3 = (faixas3["d"]["c"][1] == 202503 and faixas3["d"]["o"][1] == 202503 and faixas3["d"]["r"][1] == 202505
               and df3.loc["dep-1", "c"] == df.loc["dep-1", "c"] and df3.loc["dep-1", "c_n"] < df.loc["dep-1", "c_n"])
    except TypeError:
        ok3 = False
    caso("Balanço: com o último mês fechado de cada parte (meta.media_ate), os meses seguintes ficam no total e fora da média",
         ok3)
    # revisão de 25/12/2026: o corte é só da média; os dias no cargo, a equipe estimada do Senado e os totais vão até o último mês
    # publicado (antes, o último mês da folha saía das faixas já cortadas, e dezembro sumia dos dias e da equipe do Senado), e a
    # ajuda de custo paga num mês em curso não sai da média (ela não está nos meses da média)
    L4 = L + [lin("sen-8", 202500 + m, "ganha", "salario", 46366.19) for m in range(1, 7)]
    L4 += [lin("sen-8", 202500 + m, "equipe", "assessores_gabinete", 100000 + m) for m in range(1, 7)]
    L4.append(lin("sen-8", 202506, "ganha", "ajuda_de_custo", 46366.19))
    pol4 = pol + [{"id": "sen-8", "casa": "senado", "nome": "E", "uf": "RJ",
                   "exercicios": [{"inicio": "2025-01-01", "fim": "2025-12-31"}]}]
    corte4 = {"d": {"g": 202505, "c": 202503, "e": 202505}, "s": {"g": 202505, "c": 202505, "e": 202505}}
    try:
        sem4 = balanco.calcular(pd.DataFrame(L4), pol4, hist, hoje=date(2025, 6, 30))[0].set_index("id")
        com4, faixas4 = balanco.calcular(pd.DataFrame(L4), pol4, hist, hoje=date(2025, 6, 30), fechados=corte4)[:2]
        com4 = com4.set_index("id")
        tot_iguais = all(abs(com4.loc[i, c] - sem4.loc[i, c]) < 0.005 for i in sem4.index for c in ("r", "c", "e", "o", "mc"))
        ok4 = (tot_iguais and faixas4["s"]["r"][1] == 202505 and abs(com4.loc["sen-8", "e"] - sum(100000 + m for m in range(1, 7))) < 0.01
               and abs(com4.loc["sen-8", "r_m"] - 46366.19) < 0.01 and abs(sem4.loc["sen-8", "r_m"] - 46366.19) < 0.01)
    except TypeError:
        ok4 = False
    caso("Balanço: com o corte da média, os totais, os meses no cargo e a equipe do Senado ficam iguais aos de sem corte", ok4)
    # a % do limite da cota (25/12/2026): só os anos fechados, com o gasto e o limite dos mesmos meses (cortar no meio do ano
    # muda a %: o gasto acumulado passa do limite acumulado num mês e fica abaixo dele depois); o ano entra quando o dezembro
    # fechar, pela data, e a contagem de quem passa de 100% não vai mais no arquivo
    caso("Balanço: o último mês da % do limite é o último dezembro fechado (a virada pela data)",
         getattr(balanco, "limite_ate", lambda x: 0)(202608) == 202512 and balanco.limite_ate(202611) == 202512
         and balanco.limite_ate(202612) == 202612 and balanco.limite_ate(202701) == 202612 and balanco.limite_ate(None) is None)
    L6 = [lin("dep-7", 202400 + m, "custa", "cota_parlamentar", 40000) for m in range(1, 13)]
    L6 += [lin("dep-7", 202500 + m, "custa", "cota_parlamentar", 90000) for m in range(1, 6)]
    L6 += [lin("dep-8", 202500 + m, "custa", "cota_parlamentar", 30000) for m in range(2, 6)]
    L6 += [lin(i, am, "ganha", "salario", 46366.19) for i, ms in (("dep-7", [202400 + m for m in range(1, 13)] + [202500 + m for m in range(1, 6)]),
                                                                    ("dep-8", [202500 + m for m in range(2, 6)])) for am in ms]
    pol6 = [{"id": "dep-7", "casa": "camara", "nome": "F", "uf": "SP"}, {"id": "dep-8", "casa": "camara", "nome": "G", "uf": "SP"}]
    hist6 = {"7": [["2024-01-01", 57, "Exercício"]], "8": [["2025-02-01", 57, "Exercício"]]}
    try:
        vig6 = balanco._vigencias()[0]["SP"]
        lim24 = sum(balanco.limite_do_mes(vig6, 202400 + m) for m in range(1, 13))
        df6 = balanco.calcular(pd.DataFrame(L6), pol6, hist6, hoje=date(2025, 6, 30),
                               fechados={"d": {"g": 202505, "c": 202505, "e": 202505}})[0]
        d6 = df6.set_index("id")
        bl6 = balanco._bloco(df6, "c", lim=True)
        ok6 = (abs(d6.loc["dep-7", "c_lim"] - lim24) < 0.01 and abs(d6.loc["dep-7", "c_pct"] - 480000 / lim24 * 100) < 1e-6
               and pd.isna(d6.loc["dep-8", "c_pct"]) and abs(bl6["pct"] - round(480000 / lim24 * 100, 1)) < 0.05
               and abs(d6.loc["dep-7", "c"] - (480000 + 450000)) < 0.01)
    except (AttributeError, TypeError, KeyError):
        ok6 = False
    caso("Balanço: a % do limite da cota conta só os anos fechados (por pessoa e na Casa); quem só tem o ano em curso fica sem %", ok6)
    # terceira revisão (25/12/2026): com menos de 3 meses no cargo nos anos fechados, sem % própria (a de quem ficou poucos dias
    # saía 0,0% ou negativa por um estorno de antes da posse), mas o gasto e o limite entram na % da Casa; o estorno de um mês
    # fora do cargo entra no gasto; sem mês no cargo nos anos fechados, o limite fica vazio no CSV
    L8 = L6 + [lin("dep-9", 202405, "custa", "cota_parlamentar", -2000), lin("dep-9", 202411, "custa", "cota_parlamentar", 10000),
               lin("dep-9", 202412, "custa", "cota_parlamentar", 20000), lin("dep-10", 202402, "custa", "cota_parlamentar", -5000)]
    L8 += [lin("dep-10", 202400 + m, "custa", "cota_parlamentar", 30000) for m in range(3, 13)]
    L8 += [lin("dep-9", am, "ganha", "salario", 46366.19) for am in (202411, 202412, 202501)]
    L8 += [lin("dep-10", 202400 + m, "ganha", "salario", 46366.19) for m in range(3, 13)]
    pol8 = pol6 + [{"id": "dep-9", "casa": "camara", "nome": "H", "uf": "SP"}, {"id": "dep-10", "casa": "camara", "nome": "I", "uf": "SP"}]
    hist8 = {**hist6, "9": [["2024-11-15", 57, "Exercício"], ["2025-01-10", 57, "SUPLENCIA"]],
             "10": [["2024-03-01", 57, "Exercício"], ["2025-01-01", 57, "SUPLENCIA"]]}
    try:
        df8 = balanco.calcular(pd.DataFrame(L8), pol8, hist8, hoje=date(2025, 6, 30),
                               fechados={"d": {"g": 202505, "c": 202505, "e": 202505}})[0]
        d8 = df8.set_index("id")
        from datetime import timedelta
        lim9 = balanco.limite_dos_dias(vig6, [date(2024, 11, 15) + timedelta(days=i) for i in range(47)])
        lim10 = sum(balanco.limite_do_mes(vig6, 202400 + m) for m in range(3, 13))
        bl8 = balanco._bloco(df8, "c", lim=True)
        csv8 = balanco._csv(df8, {}).set_index("nome")
        ok8 = (pd.isna(d8.loc["dep-9", "c_pct"]) and abs(d8.loc["dep-9", "c_lim"] - lim9) < 0.01
               and abs(d8.loc["dep-9", "c_gasto_lim"] - 28000) < 0.01
               and abs(d8.loc["dep-10", "c_gasto_lim"] - 295000) < 0.01 and abs(d8.loc["dep-10", "c_pct"] - 295000 / lim10 * 100) < 1e-6
               and abs(bl8["pct"] - round((480000 + 28000 + 295000) / (lim24 + lim9 + lim10) * 100, 1)) < 0.05
               and abs(bl8["pmd"] - round((480000 / lim24 + 295000 / lim10) / 2 * 100, 1)) < 0.05
               and csv8.loc["G", "cota_limite_no_periodo"] == "" and csv8.loc["H", "cota_pct_do_limite"] == ""
               and csv8.loc["H", "cota_limite_no_periodo"] != "")
    except (AttributeError, TypeError, KeyError):
        ok8 = False
    caso("Balanço: a % do limite só com 3 meses no cargo nos anos fechados; o estorno fora do cargo entra no gasto; a Casa soma todos", ok8)
    # o meta.limite_ate do dados.json e o do balanco.json: a mesma conta, com e sem o corte dos fechados (sem corte, a 58ª
    # legislatura dizia None num arquivo e 202512 no outro)
    try:
        from . import site as site_mod
        lim_site = getattr(site_mod, "limite_da_cota",
                           lambda lanc, f: balanco.limite_ate(((f or {}).get("d") or {}).get("c")))
        iguais = []
        for f8 in (None, {"d": {"g": 202505, "c": 202505, "e": 202505}}, {"d": {"g": 202505, "c": 202412, "e": 202505}}):
            fx = balanco.calcular(pd.DataFrame(L8), pol8, hist8, hoje=date(2025, 6, 30), fechados=f8)[1]
            iguais.append((lim_site(pd.DataFrame(L8), f8 or {}), balanco.meta_cota(fx)["limite_ate"]))
        ok9 = all(a == b for a, b in iguais) and [b for _, b in iguais] == [202412, 202412, 202412]
    except (AttributeError, TypeError, KeyError):
        ok9 = False
    caso("Balanço e site: meta.limite_ate sai da mesma função e da mesma entrada nos dois arquivos, com e sem o corte", ok9)
    try:
        mc4 = balanco.meta_cota(faixas4)
        ok7 = (not isinstance(mc4.get("acima_100"), (int, float)) and mc4.get("acima_100") == "alguns"
               and mc4.get("limite_ate") == 202412)
    except AttributeError:
        ok7 = False
    caso("Balanço: meta.acima_100 nunca é número (a página antiga conta sozinha se faltar) e meta.limite_ate vem das faixas", ok7)
    try:
        res4 = balanco._ressalvas(faixas4, {}, [(202302, 133170.54)],
                                  {"d": {"r": [202501, 202505], "c": [202501, 202505], "e": [202501, 202506]},
                                   "s": {"r": [202501, 202506], "c": [202501, 202506], "e": [202501, 202506]}})[0]
        ok_r = ("de fev/2023 a jun/2025" in res4 and "Senado: folha até jun/2025" in res4
                and "A média por mês vai até o último mês fechado de cada parte (Câmara: folha até mai/2025, cota até mar/2025" in res4)
    except TypeError:
        ok_r = False
    caso("Balanço: a ressalva diz até onde vai o total (o último mês publicado) e até onde vai a média (o último fechado)", ok_r)
    # segunda revisão (25/12/2026): meta.faixas continua sendo os meses publicados (as páginas leem "até onde a fonte publicou"),
    # e os da média vão em meta.faixas_media; a ressalva da média e a da % do limite dizem que a conta para no último mês fechado,
    # com o mês tirado das faixas da média
    try:
        pub4 = balanco.calcular(pd.DataFrame(L4), pol4, hist, hoje=date(2025, 6, 30), fechados=corte4)[3]
        fm = balanco.faixas_do_meta(pub4, faixas4)
        ok_f = (fm["faixas"]["d"]["c"] == [202501, 202505] and fm["faixas"]["s"]["r"] == [202501, 202506]
                and fm["faixas_media"] == faixas4 and fm["faixas_media"]["d"]["c"] == [202501, 202503])
    except (AttributeError, TypeError, KeyError):
        ok_f = False
    caso("Balanço: meta.faixas são os meses publicados (como antes do corte) e meta.faixas_media, os da média", ok_f)
    try:
        pub_f = {"d": {"r": [202501, 202506], "c": [202501, 202506], "e": [202501, 202506]},
                 "s": {"r": [202501, 202506], "c": [202501, 202506], "e": [202501, 202506]}}
        r_a = [x for x in balanco._ressalvas(faixas4, {}, [(202302, 133170.54)], pub_f) if x]
        media = "Média por mês: a soma de cada parte até o último mês fechado, dividida pelos meses no cargo até esse mês."
        lim_a = ("A % conta só os anos fechados (hoje, de fev/2023 a dez/2024): no gasto, tudo o que foi lançado neles, com os "
                 "estornos, também em meses fora do cargo (antes da posse, na licença ou depois da saída); no limite, só os dias "
                 "no cargo. Quem tem menos de 3 meses no cargo nesse período fica sem ela. A % é sobre o limite-base do estado; a "
                 "regra paga, além dele, até quatro trechos aéreos por mês entre Brasília e o estado (art. 2º, § 3º), um adicional "
                 "para alguns cargos (art. 1º, § 1º) e as missões do Parlasul (art. 1º, § 3º), e o que passa do saldo do ano é "
                 "descontado da remuneração (art. 13, § 2º). Por isso a % pode passar de 100%. Ela é do período todo, não de um "
                 "ano, e a fonte não diz o motivo em cada caso.")
        f_d = {"d": {**faixas4["d"], "c": [202501, 202612]}, "s": faixas4["s"]}
        r_d = [x for x in balanco._ressalvas(f_d, {}, [(202302, 133170.54)], pub_f) if x]
        ok_t = (any(media in x for x in r_a) and not any("dentro dos meses que a fonte já publicou" in x for x in r_a)
                and any(lim_a in x for x in r_a) and any("(hoje, de fev/2023 a dez/2026)" in x for x in r_d)
                and not any("passa para o seguinte" in x for x in r_a) and not any("Dentro do ano" in x for x in r_a)
                and any("O saldo não usado se acumula ao longo do ano e não passa para o ano seguinte (art. 13)." in x for x in r_a))
    except (AttributeError, TypeError, KeyError):
        ok_t = False
    caso("Balanço: a ressalva da média para no último mês fechado, e a da % do limite, no último ano fechado (pelas faixas)", ok_t)
    from .site import _salario_repetido
    caso("Site: no mês seguinte à saída, sai o salário igual (±R$ 1) ao de um mês que já sai",
         _salario_repetido({202605: 29144.46, 202608: 5000.0}, [29144.46, 29144.0]) == {202605})
    seg = pd.DataFrame([{"aaaamm": 202611, "tp": "se"} for _ in range(10)])
    caso("Salvador: mês menor confirmado pelo mês seguinte é aceito",
         salvador.confirmado([{"tp": "pr"}] + [{"tp": "se"}] * 9, seg, 202610) and not salvador.confirmado([{"tp": "se"}], seg, 202610))
    # gravação por parte (util.gravar_json_por_parte): os dois casos reais, em cópias num diretório temporário
    import json as _json
    import tempfile
    from pathlib import Path
    from . import util
    from .vereadores import comum as vcomum
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        guardados = util._arquivo_eventos, util._eventos
        util._arquivo_eventos, util._eventos = (lambda lugar_: tmp / f"recusas_{lugar_}.json"), None
        try:
            # 03/11/2026: Salvador com a folha pela metade (1 de 19 no cargo) segurava os meses novos do Recife
            arq = tmp / "prefeituras.json"
            def pref(n_sal, x_sal, n_rec, ult_rec):
                return {"meta": {"tipos": [], "cidades": {"2927408": {"n": "Salvador", "ultimo_mes": 202610 if x_sal == 1 else 202609},
                                                          "2611606": {"n": "Recife", "ultimo_mes": ult_rec}}},
                        "p": [{"id": f"pre-2927408-{i}", "cid": "2927408", "x": 1 if i < x_sal else 0} for i in range(n_sal)]
                             + [{"id": f"pre-2611606-{i}", "cid": "2611606", "x": 1} for i in range(n_rec)]}
            arq.write_text(_json.dumps(pref(19, 19, 23, 202606)), encoding="utf-8")
            ok = util.gravar_json_por_parte(arq, pref(19, 1, 26, 202610))
            r = _json.loads(arq.read_text(encoding="utf-8"))
            sal = [x for x in r["p"] if x["cid"] == "2927408"]
            ev = util.ler_recusas()
            caso("Gravação por parte: Salvador pela metade fica com a parte anterior, e o Recife entra",
                 ok and sum(x["x"] for x in sal) == 19 and r["meta"]["cidades"]["2927408"]["ultimo_mes"] == 202609
                 and sum(1 for x in r["p"] if x["cid"] == "2611606") == 26 and r["meta"]["cidades"]["2611606"]["ultimo_mes"] == 202610
                 and ev.get(f"{util._rel(arq)}#cid=2927408", {}).get("estado") == "recusado")
            ok2 = util.gravar_json_por_parte(arq, pref(19, 19, 26, 202610))
            caso("Gravação por parte: a parte que volta ao normal entra e a recusa dela vira aceite",
                 ok2 and util.ler_recusas()[f"{util._rel(arq)}#cid=2927408"]["estado"] == "aceito")
            # 20 a 27/10/2026: a verba do Recife com erro 500 (dt vazio nos 37 vereadores) segurava o camaras.json inteiro
            arq = tmp / "camaras.json"
            def cam(dt_recife, tipos, idx, valor_jp):
                return {"meta": {"tipos": tipos, "cidades": {"2611606": {"n": "Recife"}, "2507507": {"n": "João Pessoa", "v": valor_jp}}},
                        "p": [{"id": f"ver-2611606-{i}", "cid": "2611606", "dt": {"2026": {"verba_gabinete": [[idx, 100]]}} if dt_recife else {}}
                              for i in range(37)]
                             + [{"id": f"ver-2507507-{i}", "cid": "2507507", "dt": {}, "v": valor_jp} for i in range(29)]}
            arq.write_text(_json.dumps(cam(True, ["Aluguel", "Combustível"], 0, 1)), encoding="utf-8")
            ok = util.gravar_json_por_parte(arq, cam(False, ["Combustível", "Telefone"], 0, 2), ajustar=vcomum.remapear_tipos)
            r = _json.loads(arq.read_text(encoding="utf-8"))
            rec = [x for x in r["p"] if x["cid"] == "2611606"]
            i = rec[0]["dt"]["2026"]["verba_gabinete"][0][0] if rec and rec[0]["dt"] else None
            caso("Gravação por parte: o Recife sem a verba fica com a parte anterior (índices dos tipos refeitos), e João Pessoa entra",
                 ok and len(rec) == 37 and i is not None and r["meta"]["tipos"][i] == "Aluguel"
                 and all(x["v"] == 2 for x in r["p"] if x["cid"] == "2507507") and r["meta"]["cidades"]["2507507"]["v"] == 2)
        finally:
            util._arquivo_eventos, util._eventos = guardados
    # viagens dos governadores de BA, ES e RS (10/11/2026): fontes sem o nome (cargo) ou com as datas só no histórico
    from .viagens_governadores import ba as vba
    from .viagens_governadores import es as ves
    from .viagens_governadores import rs as vrs

    def em_ms(dia):
        import datetime
        return int(datetime.datetime.fromisoformat(dia + "T00:00:00+00:00").timestamp() * 1000)
    bil = [[1, "Governador", em_ms("2026-03-05"), em_ms("2026-02-24"), "AÉREO", "POA - CGH", "Porto Alegre", "São Paulo", 1000],
           [2, "Governador", em_ms("2026-03-07"), em_ms("2026-02-24"), "AÉREO", "CGH - BSB", "São Paulo", "Brasília", 500],
           [3, "Governador", em_ms("2026-03-09"), em_ms("2026-02-24"), "AÉREO", "BSB - POA", "Brasília", "Porto Alegre", 700],
           [4, "Governador", em_ms("2026-03-09"), em_ms("2026-03-20"), "AÉREO", "BSB - POA", "Brasília", "Porto Alegre", 90],
           [5, "Governador", em_ms("2026-04-01"), em_ms("2026-03-20"), "SEGURO", "", None, None, 300],
           [6, "Governador", em_ms("2026-04-01"), em_ms("2026-03-20"), "AÉREO", "POA - GRU - JFK", "Porto Alegre", "New York", 20000],
           [7, "Governador", em_ms("2026-04-10"), em_ms("2026-03-20"), "AÉREO", "POA - CGH", "Porto Alegre", "São Paulo", 800],
           [8, "Vice-Governador", em_ms("2026-03-05"), em_ms("2026-03-01"), "AÉREO", "POA - CGH", "Porto Alegre", "São Paulo", 400],
           [9, "Governador", em_ms("2024-12-30"), em_ms("2024-12-01"), "AÉREO", "POA - CGH", "Porto Alegre", "São Paulo", 999]]
    desp = [["Governador", em_ms("2026-03-08"), em_ms("2026-03-08"), "Brasília", "Hospedagem", 200],
            ["Governador", em_ms("2026-09-10"), em_ms("2026-09-10"), "Caxias do Sul", "Hospedagem", 300],
            ["Governador", em_ms("2026-09-11"), em_ms("2026-09-11"), "Portão", "Alimentação", 50],
            ["Governador", em_ms("2026-09-14"), em_ms("2026-09-14"), "Santa Rosa", "Alimentação", 0.0]]
    rsv = {v["inicio"]: v for v in vrs.viagens(bil, desp) if v["cargo"] == "Governador"}
    caso("RS viagens: ida, conexão e volta a Porto Alegre são uma viagem (com a remarcação do mesmo dia)",
         rsv["2026-03-05"]["passagens"] == 2290 and rsv["2026-03-05"]["fim"] == "2026-03-09"
         and rsv["2026-03-05"]["destino"] == "São Paulo; Brasília")
    caso("RS viagens: despesa dentro de uma viagem de avião entra em outros dela", rsv["2026-03-05"]["outros"] == 200)
    caso("RS viagens: seguro-viagem em outros, e bilhete novo saindo de Porto Alegre abre outra viagem",
         rsv["2026-04-01"]["outros"] == 300 and rsv["2026-04-01"]["passagens"] == 20000 and "2026-04-10" in rsv)
    caso("RS viagens: despesas de dias seguidos sem avião são uma viagem por terra; valor zero não conta",
         rsv["2026-09-10"]["outros"] == 350 and rsv["2026-09-10"]["fim"] == "2026-09-11" and "2026-09-14" not in rsv)
    caso("RS viagens: a pessoa sai do cargo e da data (vice à parte), e nada antes de 2025",
         rsv["2026-03-05"]["nome"] == "Eduardo Leite" and any(v["cargo"] == "Vice-Governador" and v["nome"] == "Gabriel Souza"
                                                              for v in vrs.viagens(bil, desp)) and "2024-12-30" not in rsv)
    linhas_ba = [["Vice Governador", "s1", em_ms("2026-01-21"), em_ms("2026-01-25"), "ILHEUS", "BA", "nob1", em_ms("2026-02-27"), 1000.0],
                 ["Vice Governador", "s1", em_ms("2026-01-21"), em_ms("2026-01-25"), "ILHEUS", "BA", "nob2", em_ms("2026-03-10"), 200.0],
                 ["Vice Governador", "s2", em_ms("2924-08-26"), em_ms("2924-08-27"), "SALVADOR", "BA", "nob3", em_ms("2026-03-10"), 50.0],
                 ["Assessor", "s3", em_ms("2026-01-21"), em_ms("2026-01-25"), "ILHEUS", "BA", "nob4", em_ms("2026-02-27"), 70.0]]
    bav = vba.viagens(linhas_ba)
    caso("BA viagens: a diária paga em duas ordens bancárias soma; data errada da fonte (2924) e outro cargo ficam fora",
         len(bav) == 1 and bav[0]["diarias"] == 1200.0 and bav[0]["destino"] == "Ilheus/BA" and bav[0]["nome"] == "Geraldo Júnior")
    caso("ES viagens: período do histórico ('no período de 04.03.2025 a 14.03.2025'), sem a data da cotação nem a do decreto",
         ves.periodo_do_historico("viagem para o Vietnam, no período de 04.03.2025 a 14.03.2025. Decreto de 27.10.2023. Cotação do "
                                  "dólar na data de 13.02.2025, processo 2025-LPGKV", 2025) == ("2025-03-04", "2025-03-14"))
    caso("ES viagens: período do histórico ('nos dias 16 e 17/08/2026'; número de processo não vira data)",
         ves.periodo_do_historico("nos dias 16 e 17/08/2026. Processo nº 2026-SMK72 e 12345678", 2026) == ("2026-08-16", "2026-08-17"))
    caso("ES viagens: período do histórico ('no dia 08/07/2026, com retorno no mesmo dia'; sem período: None)",
         ves.periodo_do_historico("SAINDO DE VITÓRIA, NO DIA 08/07/2026, COM RETORNO NO MESMO DIA", 2026) == ("2026-07-08", "2026-07-08")
         and ves.periodo_do_historico("Reforço de empenho. RD-030/2025/SCM", 2025) is None)
    es_l = [{"Ano": "2025", "Data": "10/02/2025 00:00:00", "ValorPago": "0,0000", "Favorecido": "RICARDO REZENDE FERRACO",
             "HistoricoDocumento": "viagem no período de 04.03.2025 a 14.03.2025", "Documento": "2025NE00001", "DocumentoEmpenho": "2025NE00001",
             "UnidadeGestora": "SECRETARIA DA CASA MILITAR", "CargoFuncaoDiaria": "|SCM/#VICE-GOVERNADOR DO ESTADO#"},
            {"Ano": "2025", "Data": "19/02/2025 00:00:00", "ValorPago": "26.684,9900", "Favorecido": "RICARDO REZENDE FERRACO",
             "HistoricoDocumento": " ", "Documento": "2025OB00002", "DocumentoEmpenho": "2025NE00001",
             "UnidadeGestora": "SECRETARIA DA CASA MILITAR", "CargoFuncaoDiaria": ""},
            {"Ano": "2025", "Data": "01/04/2025 00:00:00", "ValorPago": "0,0000", "Favorecido": "RICARDO REZENDE FERRACO",
             "HistoricoDocumento": "sem pagamento", "Documento": "2025NE00009", "DocumentoEmpenho": "2025NE00009",
             "UnidadeGestora": "SECRETARIA DA CASA MILITAR", "CargoFuncaoDiaria": ""}]
    esv = ves.montar_viagens(es_l)
    caso("ES viagens: um empenho é uma viagem (valor pago das ordens bancárias, datas do histórico); empenho sem pagamento fica fora",
         len(esv) == 1 and esv[0]["diarias"] == 26684.99 and esv[0]["inicio"] == "2025-03-04" and esv[0]["fim"] == "2025-03-14"
         and esv[0]["cargo"] == "VICE-GOVERNADOR DO ESTADO")
    # 11/11/2026: em Porto Velho, o suplente que saiu em 26/10/2026 ainda estava na folha de outubro (24 no cargo para 23 vagas)
    dem = pd.Timestamp("2026-10-26")
    caso("portaltp: data de demissão no último mês fecha o período nessa data",
         portaltp.fim_pela_demissao("2026-08-17", None, dem, "2026-11-11") == "2026-10-26")
    caso("portaltp: sem demissão, o período segue aberto; demissão futura ou antes do início não conta",
         portaltp.fim_pela_demissao("2026-08-17", None, pd.NaT, "2026-11-11") is None
         and portaltp.fim_pela_demissao("2026-08-17", None, pd.Timestamp("2026-12-01"), "2026-11-11") is None
         and portaltp.fim_pela_demissao("2026-08-17", None, pd.Timestamp("2025-03-01"), "2026-11-11") is None
         and portaltp.fim_pela_demissao("2026-08-17", "2026-09-30", dem, "2026-11-11") == "2026-09-30")
    # viagens do governador e da vice do DF (11/11/2026): destino e datas na descrição do empenho
    from .viagens_governadores import df as vdf
    caso("DF viagens: período e destino da descrição ('com destino à cidade de São Paulo/SP, no período de 06/08/2025 a 10/08/2025')",
         vdf.periodo("CONCESSÃO DE DIÁRIAS DA VICE GOVERNADORA, MATRÍCULA Nº 1.710.686-9, COM DESTINO À CIDADE DE SÃO PAULO/SP, NO "
                     "PERÍODO DE 06/08/2025 A 10/08/2025, CONFORME CONVITE (176979834)", 2025) == ("2025-08-06", "2025-08-10")
         and vdf.destino("COM DESTINO A CIDADE DO RIO DE JANEIRO/RJ, NO PERÍODO") == "Rio de Janeiro/RJ")
    caso("DF viagens: 'no dia 31/07/2026' vale, e não a data da publicação no DODF ('de 12 de agosto de 2026')",
         vdf.periodo("VIAGEM À CIDADE DE SÃO PAULO/SP, REALIZADA NO DIA 31/07/2026, AUTORIZAÇÃO PUBLICADA NO DODF Nº 148, DE 12 DE "
                     "AGOSTO DE 2026, PG. 22", 2026) == ("2026-07-31", "2026-07-31")
         and vdf.periodo("PUBLICADA EM 20/08/2026, VIAGEM A SÃO PAULO (SP), NO DIA 18 DE AGOSTO DE 2026", 2026) == ("2026-08-18", "2026-08-18")
         and vdf.destino("PARA CUSTEAR VIAGEM A SÃO PAULO (SP), NO DIA 18") == "São Paulo/SP")
    caso("DF viagens: datas por extenso entre dois meses e mais de um destino; sem data nem UF: None e destino vazio",
         vdf.periodo("NOS DIAS 30 DE JULHO A 2 DE AGOSTO DE 2026", 2026) == ("2026-07-30", "2026-08-02")
         and vdf.destino("VIAGEM PARA BELO HORIZONTE/MG E À CIDADE DE SALVADOR/BA, NOS DIAS") == "Belo Horizonte/MG; Salvador/BA"
         and vdf.periodo("REFORÇO DE EMPENHO", 2026) is None and vdf.destino("VIAGEM A LISBOA, PORTUGAL") == "")
    ne_df = {"numeroNotaEmpenho": "2025NE00364", "codigoUnidadeGestora": 100101, "anoNotaEmpenho": 2025, "codigoGestao": 1,
             "nomeCredor": "CELINA LEAO HIZIM FERREIRA", "nomeUnidadeGestora": "GABINETE DO VICE-GOVERNADOR DO DISTRITO FEDERAL",
             "dataEmissao": "29/07/2025", "valorNeFinal": 4396.79}
    dfv = vdf.montar_viagens([
        {"ne": ne_df, "descricao": [{"descricao": "COM DESTINO À CIDADE DE SÃO PAULO/SP, NO PERÍODO DE 06/08/2025 A 10/08/2025"}],
         "obs": [{"valorFinal": 0.0}, {"valorFinal": 4000.0}, {"valorFinal": 396.79}]},
        {"ne": dict(ne_df, numeroNotaEmpenho="2025NE00400"), "descricao": [{"descricao": "COM DESTINO A GOIÂNIA/GO"}], "obs": [{"valorFinal": 0.0}]},
        {"ne": dict(ne_df, numeroNotaEmpenho="2025NE00401", dataEmissao="2025-09-02"), "descricao": [{"descricao": "DIÁRIAS DA VICE"}],
         "obs": [{"valorFinal": 100.0}]}])
    caso("DF viagens: um empenho é uma viagem (soma das ordens bancárias); sem pagamento fica fora; sem período, data do empenho",
         len(dfv) == 2 and abs(dfv[0]["diarias"] - 4396.79) < 0.005 and dfv[0]["inicio"] == "2025-08-06" and dfv[0]["destino"] == "São Paulo/SP"
         and dfv[1]["inicio"] == "2025-09-02" and "data do empenho" in dfv[1]["obs"] and "Vice-Governador" in dfv[0]["obs"])
    try:
        vdf.montar_viagens([{"ne": ne_df, "descricao": [], "obs": [{"valorFinal": 9000.0}]}])
        caso("DF viagens: ordem bancária maior que o empenho faz a coleta falhar", False)
    except RuntimeError:
        caso("DF viagens: ordem bancária maior que o empenho faz a coleta falhar", True)
    # endereços: nome de pessoa nunca ocupa uma rota do site (páginas por cargo, 30/11/2026)
    import json as _json
    import tempfile
    from pathlib import Path as _Path
    from . import enderecos
    with tempfile.TemporaryDirectory() as tmp:
        fonte, arq = _Path(tmp) / "dados.json", _Path(tmp) / "enderecos.json"
        fonte.write_text(_json.dumps({"p": [{"id": "sen-1", "n": "Senadores", "k": "s", "g": "Senador", "uf": "RN"},
                                             {"id": "dep-2", "n": "Deputados Federais", "k": "d", "g": "Deputado Federal", "uf": "SP"},
                                             {"id": "dep-3", "n": "Cidades", "k": "d", "g": "Deputado Federal", "uf": "MG"}]}))
        with mock.patch.object(enderecos, "FONTES", [fonte]), mock.patch.object(enderecos, "ARQ", arq), \
                mock.patch.object(enderecos, "GOVERNADORES", _Path(tmp) / "nada.json"):
            enderecos.executar()
        end = _json.loads(arq.read_text())["p"] if arq.exists() else {}
    caso("endereços: nome igual a página por cargo ou a /cidades ganha o cargo (senadores-senador, cidades-deputado)",
         end.get("sen-1") == "senadores-senador" and end.get("dep-2") == "deputados-federais-deputado"
         and end.get("dep-3") == "cidades-deputado"
         and {"deputados-federais", "senadores", "ministros", "governadores", "deputados-estaduais", "cidades"} <= enderecos.RESERVADOS)
    # ministro que voltou ao Congresso: o Portal atrasa, mas a lista de quem está em exercício na Câmara ou no Senado vale
    pol = [{"id": "dep-1", "casa": "camara", "em_exercicio": True, "relacionado": "exe-1"},
           {"id": "exe-1", "casa": "executivo", "em_exercicio": True, "relacionado": "dep-1"},
           {"id": "sen-2", "casa": "senado", "em_exercicio": False, "relacionado": "exe-2"},
           {"id": "exe-2", "casa": "executivo", "em_exercicio": True, "relacionado": "sen-2"}]
    padronizar.ministro_fora_se_no_congresso(pol)
    caso("ministro de volta ao Congresso sai do cargo de ministro; o licenciado continua ministro",
         [p["em_exercicio"] for p in pol] == [True, False, False, True])
    # Câmara: a consulta nova da cota (11/2026) escreve "Janeiro/2025 8.780,39", sem o "R$" da antiga
    from coleta import camara
    novo = camara.RX_MES.findall("Valor gasto da cota por Mês/ano Mês/ano Valor gasto (R$) Janeiro/2025 8.780,39 Fevereiro/2025 -6.103,62")
    antigo = camara.RX_MES.findall("Janeiro/2025 R$ 8.780,39")
    caso("Câmara: total mensal da cota na consulta nova e na antiga",
         novo == [("Janeiro", "2025", "8.780,39"), ("Fevereiro", "2025", "-6.103,62")] and antigo == [("Janeiro", "2025", "8.780,39")])
    # arquivo de dados do Git: no GitHub Actions, a data é a do checkout, e o arquivo conta sempre como velho
    import os
    import tempfile
    import time
    from pathlib import Path
    from coleta.util import dado_velho
    with tempfile.TemporaryDirectory() as tmp:
        novo_arq = Path(tmp) / "a.csv"
        novo_arq.write_text("x\n", encoding="utf-8")
        antes_env = os.environ.pop("GITHUB_ACTIONS", None)
        try:
            fora = (dado_velho(novo_arq), dado_velho(Path(tmp) / "nao.csv"))
            os.utime(novo_arq, (time.time() - 2 * 86400, time.time() - 2 * 86400))
            fora += (dado_velho(novo_arq), dado_velho(novo_arq, dias=3))
            os.utime(novo_arq, None)
            os.environ["GITHUB_ACTIONS"] = "true"
            no_github = dado_velho(novo_arq)
        finally:
            os.environ.pop("GITHUB_ACTIONS", None)
            if antes_env is not None:
                os.environ["GITHUB_ACTIONS"] = antes_env
    caso("dado_velho: no Mac, pela data do arquivo (recém-gravado não, 2 dias sim, ausente sim); no GitHub, sem a data da "
         "gravação, velho", fora == (False, True, True, False) and no_github is True)
    # no GitHub, com janela de até uma semana, só não relê o que esta mesma execução do workflow (id e tentativa) já gravou e
    # continua igual: o arquivo gravado ontem (ou há uma hora) por outra execução, como uma coleta manual, é relido; com
    # janela de mais de uma semana (fonte mensal), vale a gravação de outra execução dentro da janela
    import json as json_g
    import coleta.util as util_g
    # (ETAPAS: o workflow põe a entrada da segunda tentativa no ambiente de todos os passos, inclusive o dos testes)
    variaveis = ("GITHUB_ACTIONS", "GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT", "ETAPAS")
    with tempfile.TemporaryDirectory() as tmp:
        arq_g, arq_anot = Path(tmp) / "b.csv", Path(tmp) / "gravados_em.json"
        arq_g.write_text("x\n", encoding="utf-8")
        antes_g = (util_g._arquivo_gravados, dict(util_g._gravados), {v: os.environ.get(v) for v in variaveis})
        gh, gh2 = {}, {}
        try:
            os.environ.pop("ETAPAS", None)
            util_g._arquivo_gravados = lambda: arq_anot
            util_g._gravados.clear()
            os.environ.update({"GITHUB_ACTIONS": "true", "GITHUB_RUN_ID": "111", "GITHUB_RUN_ATTEMPT": "1"})
            gh["sem anotação"] = dado_velho(arq_g)
            util_g._anotar_gravado(arq_g)
            gh["neste processo"] = dado_velho(arq_g)
            util_g._salvar_gravados()
            util_g._gravados.clear()  # o passo seguinte da mesma execução: só a anotação do cache
            gh["passo seguinte"] = dado_velho(arq_g)
            arq_g.write_text("y\n", encoding="utf-8")
            gh["conteúdo diferente"] = dado_velho(arq_g)
            arq_g.write_text("x\n", encoding="utf-8")
            os.environ["GITHUB_RUN_ATTEMPT"] = "2"
            gh["nova tentativa"] = dado_velho(arq_g)
            os.environ.update({"GITHUB_RUN_ID": "222", "GITHUB_RUN_ATTEMPT": "1"})  # gravado ontem por outra execução
            anot = json_g.loads(arq_anot.read_text(encoding="utf-8"))
            for v in anot.values():
                v["quando"] -= 86400
            arq_anot.write_text(json_g.dumps(anot), encoding="utf-8")
            gh["ontem, outra execução"] = dado_velho(arq_g)
            for v in anot.values():
                v["quando"] += 86400 - 3600
            arq_anot.write_text(json_g.dumps(anot), encoding="utf-8")
            gh["há 1 h, outra execução"] = dado_velho(arq_g)
            gh["há 1 h, outra execução, janela de 7 dias"] = dado_velho(arq_g, 7)
            gh["há 1 h, outra execução, janela de 30 dias"] = dado_velho(arq_g, 30)
            # segunda tentativa (24/12/2026): o que a rodada de terça gravou, dentro da janela e igual, não é lido de novo
            os.environ["ETAPAS"] = "camara senado"
            gh2["segunda tentativa: há 1 h, outra execução, janela de 6 dias"] = dado_velho(arq_g, 6)
            gh2["segunda tentativa: há 1 h, outra execução, janela de 1 hora"] = dado_velho(arq_g, 1 / 48)
            arq_g.write_text("w\n", encoding="utf-8")
            gh2["segunda tentativa: outro conteúdo"] = dado_velho(arq_g, 6)
            arq_g.write_text("x\n", encoding="utf-8")
            os.environ.pop("ETAPAS")
            for v in anot.values():
                v["quando"] -= 31 * 86400
            arq_anot.write_text(json_g.dumps(anot), encoding="utf-8")
            gh["há 31 dias, janela de 30 dias"] = dado_velho(arq_g, 30)
            arq_g.write_text("y\n", encoding="utf-8")
            for v in anot.values():
                v["quando"] += 31 * 86400
            arq_anot.write_text(json_g.dumps(anot), encoding="utf-8")
            gh["janela de 30 dias, outro conteúdo"] = dado_velho(arq_g, 30)
            arq_g.write_text("x\n", encoding="utf-8")
            outro_g = Path(tmp) / "c.csv"
            outro_g.write_text("z\n", encoding="utf-8")
            util_g._anotar_gravado(outro_g)  # a execução 222 grava outro arquivo: a anotação da 111 fica
            util_g._salvar_gravados()
            gh["as duas execuções no arquivo"] = sorted(v["execucao"] for v in json_g.loads(arq_anot.read_text(encoding="utf-8")).values())
            util_g._gravados.clear()
            for v in variaveis:
                os.environ.pop(v, None)
            util_g._anotar_gravado(arq_g)
            gh["fora do GitHub, anotados"] = len(util_g._gravados)
        finally:
            util_g._arquivo_gravados = antes_g[0]
            util_g._gravados.clear()
            util_g._gravados.update(antes_g[1])
            for v, valor in antes_g[2].items():
                os.environ.pop(v, None)
                if valor is not None:
                    os.environ[v] = valor
    caso("dado_velho no GitHub: com janela de até 7 dias, só não relê o que a mesma execução (id e tentativa) já gravou e "
         "continua igual (gravado ontem ou há 1 h por outra execução, numa nova tentativa ou com outro conteúdo, relê); com "
         "janela de 30 dias, vale a gravação de outra execução dentro da janela e com o mesmo conteúdo; fora do GitHub, nada é "
         "anotado", gh == {"sem anotação": True, "neste processo": False, "passo seguinte": False, "conteúdo diferente": True,
                           "nova tentativa": True, "ontem, outra execução": True, "há 1 h, outra execução": True,
                           "há 1 h, outra execução, janela de 7 dias": True, "há 1 h, outra execução, janela de 30 dias": False,
                           "há 31 dias, janela de 30 dias": True, "janela de 30 dias, outro conteúdo": True,
                           "as duas execuções no arquivo": ["111.1", "222.1"], "fora do GitHub, anotados": 0})
    if gh.get("ontem, outra execução") is not True:
        print("   dado_velho:", gh)
    caso("dado_velho na segunda tentativa: o que outra execução (a rodada de terça) gravou dentro da janela de até 7 dias e "
         "continua igual não é lido de novo; fora da janela ou com outro conteúdo, é",
         gh2 == {"segunda tentativa: há 1 h, outra execução, janela de 6 dias": False,
                 "segunda tentativa: há 1 h, outra execução, janela de 1 hora": True, "segunda tentativa: outro conteúdo": True})
    # governo federal (executivo.py) no GitHub: quais anos de viagens são lidos de novo (em duas datas: 19/12/2026 e
    # 15/01/2027); ano fechado já gravado, não (a não ser que falte alguém com mês no cargo nele); dos meses recentes da
    # remuneração já gravados, só MAX_RELEITURAS por coleta; 404 ou erro de rede numa releitura deixa o gravado, com aviso na
    # situação (nada é baixado: o pedido ao Portal é trocado por um que só anota)
    from coleta import executivo as ex_g, onde as onde_g
    import requests as requests_g

    class TempoFixo:
        def __init__(self, data):
            self.agora = time.strptime(data, "%Y-%m-%d")

        def localtime(self, *a):
            return self.agora

        def __getattr__(self, nome):
            return getattr(time, nome)
    with tempfile.TemporaryDirectory() as tmp:
        antes_ex = (ex_g.C, ex_g._baixar_zip, ex_g._releituras[0], util_g._arquivo_gravados, dict(util_g._gravados),
                    {v: os.environ.get(v) for v in variaveis}, ex_g.time, util_g._fonte_atual, list(ex_g._falhas_releitura))
        pedidos_ex, erro_ex = [], [ex_g.NaoPublicado]

        def falso_zip(caminho, tentativas=3):
            pedidos_ex.append(caminho)
            raise erro_ex[0](caminho)
        try:
            ex_g.C, ex_g._baixar_zip = Path(tmp), falso_zip
            util_g._arquivo_gravados = lambda: Path(tmp) / "gravados_em.json"
            util_g._gravados.clear()
            os.environ.update({"GITHUB_ACTIONS": "true", "GITHUB_RUN_ID": "333", "GITHUB_RUN_ATTEMPT": "1"})
            linha_g = {"id": "1", "ano": 0, "mes": 1, "viagens": 1, "diarias": 1.0, "passagens": 0.0, "outros": 0.0, "devolucao": 0.0}
            for a in range(2021, 2028):
                (Path(tmp) / f"viagens_{a}.json").write_text(json_g.dumps({"quem": ["X|FULANO"], "linhas": [dict(linha_g, ano=a)]}),
                                                             encoding="utf-8")
            quem_g = {("X", "FULANO"): "1"}
            relidos_ex, linhas_ex = {}, []
            for data in ("2026-12-19", "2027-01-15"):
                ex_g.time = TempoFixo(data)
                pedidos_ex.clear()
                for a in range(2021, int(data[:4]) + 1):
                    linhas_ex.append(len(ex_g._viagens(a, quem_g, {"X|FULANO"} | ({"Y|BELTRANO"} if a == 2021 else set()))))
                relidos_ex[data] = sorted(int(c.split("/")[1]) for c in pedidos_ex)
            ex_g.time = antes_ex[6]
            # erro de rede numa releitura: fica o gravado, com aviso na situação; na primeira leitura, o erro sobe
            erro_ex[0] = requests_g.ConnectionError
            util_g._fonte_atual = "federal/executivo"
            del ex_g._falhas_releitura[:]
            rede = {"viagens": len(ex_g._viagens(time.localtime().tm_year, quem_g, {"X|FULANO"}))}
            try:
                ex_g._viagens(1999, quem_g, set())
                rede["primeira leitura"] = "sem erro"
            except requests_g.ConnectionError:
                rede["primeira leitura"] = "erro"
            aviso_ex = onde_g._avisos.pop("federal/executivo", "")
            erro_ex[0] = ex_g.NaoPublicado
            pedidos_ex.clear()
            ex_g._releituras[0] = 0
            hoje_g = time.localtime()
            recentes_g = []
            for k in range(3):  # 3 meses recentes já gravados, sem anotação: 2 são lidos de novo
                t = hoje_g.tm_year * 12 + hoje_g.tm_mon - 1 - k
                recentes_g.append((t // 12, t % 12 + 1))
                (Path(tmp) / f"{t // 12}{t % 12 + 1:02d}.json").write_text(json_g.dumps({"ano": t // 12, "mes": t % 12 + 1, "pessoas": {}}),
                                                                           encoding="utf-8")
            meses_lidos = [ex_g._mes(a, m) is not None for a, m in recentes_g]
            meses_pedidos = len(pedidos_ex)
            erro_ex[0] = requests_g.ConnectionError
            ex_g._releituras[0] = 0
            rede["mês"] = ex_g._mes(*recentes_g[0]) is not None
        finally:
            (ex_g.C, ex_g._baixar_zip, ex_g._releituras[0], util_g._arquivo_gravados) = antes_ex[:4]
            ex_g.time, util_g._fonte_atual = antes_ex[6], antes_ex[7]
            ex_g._falhas_releitura[:] = antes_ex[8]
            onde_g._avisos.pop("federal/executivo", None)
            util_g._gravados.clear()
            util_g._gravados.update(antes_ex[4])
            for v, valor in antes_ex[5].items():
                os.environ.pop(v, None)
                if valor is not None:
                    os.environ[v] = valor
    caso("governo federal no GitHub: viagens lidas de novo em 19/12/2026 (2021, que tem alguém a mais, 2025 e 2026) e em "
         "15/01/2027 (2021, 2025 até junho, 2026 e 2027); 2022 a 2024 fechados ficam; 404 ou erro de rede na releitura deixa "
         f"o gravado, com aviso na situação; dos meses recentes já gravados, {ex_g.MAX_RELEITURAS} por coleta",
         relidos_ex == {"2026-12-19": [2021, 2025, 2026], "2027-01-15": [2021, 2025, 2026, 2027]} and set(linhas_ex) == {1}
         and rede == {"viagens": 1, "primeira leitura": "erro", "mês": True} and "viagens de " in aviso_ex
         and meses_pedidos == ex_g.MAX_RELEITURAS == 2 and meses_lidos == [True, True, True])
    if relidos_ex.get("2026-12-19") != [2021, 2025, 2026]:
        print("   executivo:", relidos_ex, rede, aviso_ex)
    # STF pela consulta oficial (coleta/judiciario/stf.py): a lista (com aposentados e o líquido, que não é lido) e o
    # "Mais Informações", que vem como JavaScript com o HTML do modal; os descontos (H a M) não entram (valores inventados)
    from coleta.judiciario import dadosjusbr, stf as jstf
    cab_stf = ("<h5>Remuneração</h5><table><thead><tr><th>Referência: {}</th></tr><tr>"
               + "".join(f"<th>{c}</th>" for c in jstf.CABECALHO_LISTA) + "<th>Remuneração Liquida</th><th>Ações</th></tr></thead><tbody>")

    def lista_stf(linhas, primeiro=1, total=None, mes="Novembro/2026", botao="<a href=\"/transparencia/show_detalhes?id={}\">Mais Informações</a>"):
        """Uma página da lista do STF: linhas = [(id, nome, situação, bruto somado)]; total None = a página sem contagem."""
        trs = "".join(f"<tr><td>{i}</td><td>{nome}</td><td>MINISTRO</td><td></td><td></td><td>GABINETE</td><td>{sit}</td>"
                      f"<td>R$ {som}</td><td>R$ 1,00</td><td>{botao.format(i)}</td></tr>" for i, nome, sit, som in linhas)
        conta = (f"<div class='pagination pull-left'>Exibindo {primeiro} - {primeiro + len(linhas) - 1} de {total} "
                 f"registro{'s' if total > 1 else ''}</div>") if total is not None else ""
        return cab_stf.format(mes) + trs + "</tbody></table>" + conta

    lista = lista_stf([(11, "FULANO DE TAL", "MINISTRO", "62.594,36"), (12, "BELTRANO", "APOSENTADO MINISTRO", "60.000,00")], total=2)
    pg_l = jstf.ler_lista(lista)
    ref_l, total_l, linhas_l = pg_l["ref"], pg_l["total"], pg_l["linhas"]
    letras = {"A": ("Vencimentos / Subsídios", "46.366,19"), "B": ("Vantagens Pessoais", "0,00"),
              "C": ("Vantagens de natureza periódica/eventual ou relativas às lotações dos servidores", "0,00"),
              "D": ("Exercício de cargo em comissão/função comissionada", "0,00"),
              "E": ("Rendimento Bruto antes do teto constitucional", "46.366,19"), "F": ("Total bruto após teto constitucional", "46.366,19"),
              "G": ("Abono de Permanência", "7.552,67"), "H": ("Contribuição previdenciária", "-5.000,00"), "I": ("Imposto de Renda", "-9.000,00"),
              "J": ("Total de descontos compulsórios", "14.000,00"), "K": ("Abate teto", "0,00"), "L": ("Descontos diversos", "123,45"),
              "M": ("Total de descontos", "14.123,45"), "N": ("Férias", "0,00"), "O": ("Gratificação natalina e antecipação", "0,00"),
              "P": ("Auxílios e benefícios", "0,00"), "Q": ("Indenizações", "16.228,17"),
              "R": ("Exercícios Anteriores e licença prêmio convertida em pecúnia", "0,00"), "S": ("Auxílio Moradia", "0,00")}
    secoes = [("A", "B", "C", "D", "E", "F", "G"), ("H", "I", "J", "K", "L", "M"), ("N", "O", "P", "Q", "R", "S")]
    modal = ("<table><tr><td>Mês/Ano</td><td>Novembro/2026</td><td>Nome</td><td>FULANO DE TAL</td><td>Data de Admissão:</td>"
             "<td>01/01/2020</td></tr><tr><td>Lotação</td><td>GABINETE MINISTRO FULANO</td><td>Cargo Efetivo</td><td>MINISTRO</td></tr></table>"
             + "".join("<table><tr>" + "".join(f"<th>({l}) {letras[l][0]}</th>" for l in s) + "</tr><tr>"
                       + "".join(f"<td>R$ {letras[l][1]}</td>" for l in s) + "</tr></table>" for s in secoes)
             + "<p>Legenda:</p><p>(A) Vencimentos / Subsídios: texto</p>")
    js = '$("#modal_content_full").html("' + modal.replace('"', '\\"').replace("/", "\\/") + '");'
    det = jstf.ler_detalhe(js)
    det_ok = (det["Nome"] == "FULANO DE TAL" and det["Mês/Ano"] == "Novembro/2026" and abs(det["Indenizações"] - 16228.17) < 0.005
              and abs(det["Abono de Permanência"] - 7552.67) < 0.005 and "Imposto de Renda" not in det
              and "Descontos diversos" not in det and "Contribuição previdenciária" not in det and "Data de Admissão" not in det)
    linhas_stf = dadosjusbr.linhas_stf(202611, [dict(det, **{"Situação Funcional": "MINISTRO", jstf.SOMADA: linhas_l[0]["somada"]})],
                                       jstf.CONSULTA, jstf.NOTA, grupo="Consulta do STF")
    caso("STF (consulta oficial): lista com a referência, o total e só id, nome, situação e bruto (sem o líquido); detalhe por "
         "letra, sem os descontos; mesma conta da cópia do DadosJusBr (total = subsídio + abono + indenizações)",
         ref_l == 202611 and total_l == 2 and [x["id"] for x in linhas_l] == ["11", "12"] and "liquid" not in str(linhas_l[0]).lower()
         and abs(linhas_l[0]["somada"] - 62594.36) < 0.005 and det_ok and len(linhas_stf) == 1
         and abs(float(linhas_stf[0]["total_bruto"]) - 70147.03) < 0.005 and "nota" in linhas_stf[0]
         and linhas_stf[0]["itens"] == "Consulta do STF: Indenizações = 16228.17" and "conferir" not in linhas_stf[0]["nota"])
    modal_mudou = modal.replace("(Q) Indenizações", "(Q) Outra coisa")
    try:
        jstf.ler_detalhe('$("#m").html("' + modal_mudou.replace('"', '\\"') + '");')
        mudou_falha = False
    except RuntimeError:
        mudou_falha = True
    caso("STF (consulta oficial): coluna com outro nome no detalhe para a coleta (leiaute novo), em vez de ler valor trocado",
         mudou_falha)
    # a folha inteira, conferida pela contagem da própria consulta: numa simulação da revisão de 12/2026, a folha normal certa
    # seguida de uma complementar com leiaute novo dava só a normal, e o mês entrava (com menos dinheiro e os mesmos ministros)
    import json as json_mod
    # a folha normal com 8 ministros em exercício (MIN_MINISTROS) e um aposentado; o primeiro é o FULANO do detalhe acima
    oito = [(11 + k, "FULANO DE TAL" if k == 0 else f"MINISTRO {k}", "MINISTRO", "62.594,36") for k in range(8)]
    normal = lista_stf(oito + [(30, "BELTRANO", "APOSENTADO MINISTRO", "60.000,00")], total=9)
    vinte = [(100 + k, f"PESSOA {k}", "APOSENTADO MINISTRO", "1,00") for k in range(20)]
    tipos_dois = [[{"id": 0, "id_aux": 0, "nme_folha": "FOLHA NORMAL (0)"}, {"id": 1, "id_aux": 7, "nme_folha": "FOLHA COMPLEMENTAR (7)"}]]
    complementar_certa = {1: lista_stf([(21, "FULANO DE TAL", "MINISTRO", "62.594,36")], total=1)}
    casos_stf = {
        "leiaute novo (botão sem show_detalhes)": {1: lista_stf([(21, "FULANO DE TAL", "MINISTRO", "9.000,00")], total=1,
                                                                botao="<button data-id=\"{}\">Ver</button>")},
        "leiaute novo (linhas fora da tabela)": {1: cab_stf.format("Novembro/2026") + "</tbody></table><div class='lista'>"
                                                 "<span>FULANO DE TAL</span><a href=\"/transparencia/show_detalhes?id=21\">Mais "
                                                 "Informações</a></div><div class='pagination'>Mostrando 1 a 1 de 1</div>"},
        "outra coluna no lugar do bruto": {1: lista_stf([(21, "FULANO DE TAL", "MINISTRO", "9.000,00")], total=1).replace(
            "<th>" + jstf.SOMADA + "</th>", "<th>Remuneração Liquida</th>")},
        "página repetida": {1: lista_stf(vinte, total=25), 2: lista_stf(vinte, total=25)},
        "para antes do fim": {1: lista_stf(vinte[:2], total=3), 2: lista_stf([])},
        "contagem que não bate com as linhas": {1: lista_stf(vinte[:2], total=2).replace("Exibindo 1 - 2", "Exibindo 1 - 3")},
        "sem a contagem": {1: lista_stf([(21, "FULANO DE TAL", "MINISTRO", "9.000,00")])},
        "mais de MAX_PAGINAS páginas": {k: lista_stf([(1000 + 20 * k + n, "X", "APOSENTADO MINISTRO", "1,00") for n in range(20)],
                                                     primeiro=20 * (k - 1) + 1, total=500) for k in range(1, 8)},
        # simulação da segunda revisão: a complementar com a situação vazia ou "ATIVO" sumia como se fosse de aposentado
        "situação vazia": {1: lista_stf([(21, "FULANO DE TAL", "", "10,00")], total=1)},
        "situação ATIVO": {1: lista_stf([(21, "FULANO DE TAL", "ATIVO", "10,00")], total=1)},
        # terceira revisão: a folha normal vazia por erro deixava o mês só com a complementar
        "normal vazia": (complementar_certa, lista_stf([]), tipos_dois),
        "normal com 7 ministros": (complementar_certa, lista_stf(oito[:7], total=7), tipos_dois),
        "sem a folha normal": (complementar_certa, normal, [[{"id": 1, "id_aux": 7, "nme_folha": "FOLHA COMPLEMENTAR (7)"}]]),
        "certa, vazia": {1: lista_stf([])},
        "certa, só aposentado": {1: lista_stf([(22, "BELTRANO", "APOSENTADO MINISTRO", "10,00")], total=1)},
        "certa, com o ministro de novo": complementar_certa,
    }
    get_antes = jstf._get
    resultado_stf = {}
    try:
        for caso_stf, montagem in casos_stf.items():
            paginas, pg_normal, tipos_json = montagem if isinstance(montagem, tuple) else (montagem, normal, tipos_dois)

            def falso_get(caminho, params=None, ajax=False, paginas=paginas, pg_normal=pg_normal, tipos_json=tipos_json):
                if caminho == "tipos_folhas_referencia":
                    return json_mod.dumps(tipos_json)
                if caminho == "show_detalhes":
                    return js
                if params["q[id_aux_eq]"] == 0:
                    return pg_normal if params["page"] == 1 else lista_stf([])
                return paginas.get(params["page"], lista_stf([]))
            jstf._get = falso_get
            try:
                ls = jstf.mes(202611)
                resultado_stf[caso_stf] = round(sum(float(x["total_bruto"]) for x in ls), 2)
            except RuntimeError:
                resultado_stf[caso_stf] = "erro"
        # tipos de folha num formato novo: erro, e não "mês sem folha"
        jstf._get = lambda caminho, params=None, ajax=False: json_mod.dumps([[{"id": 0, "folha": "FOLHA NORMAL (0)"}]])
        try:
            jstf.tipos(202611)
            resultado_stf["tipos novos"] = "lido"
        except RuntimeError:
            resultado_stf["tipos novos"] = "erro"
    finally:
        jstf._get = get_antes
    certos = {"certa, vazia": 8 * 70147.03, "certa, só aposentado": 8 * 70147.03, "certa, com o ministro de novo": 9 * 70147.03}
    caso("STF (consulta oficial): cada folha do mês só vale inteira (pela contagem \"Exibindo A - B de N registros\" da consulta); "
         "leiaute novo, página repetida ou que para antes do fim, situação funcional fora da lista (vazia, ATIVO), mês sem a "
         "folha normal ou com menos de 8 ministros nela (vazia por erro) param o mês; a complementar vazia, só de aposentado ou "
         "certa passa", all(resultado_stf[k] == "erro" for k in casos_stf if k not in certos)
         and resultado_stf["tipos novos"] == "erro"
         and all(isinstance(resultado_stf[k], float) and abs(resultado_stf[k] - v) < 0.01 for k, v in certos.items()))
    if not all(resultado_stf[k] == "erro" for k in casos_stf if k not in certos):
        print("   STF:", resultado_stf)
    # na coleta: o mês que ganhou um tipo de folha desde a leitura (a complementar publicada depois) é lido de novo, o que não
    # mudou não; na falha de um mês, os anteriores ficam gravados e ele não entra (ficam os meses do DadosJusBr)
    import tempfile
    from datetime import datetime as datetime_stf
    antes_stf = (jstf.mes, jstf.tipos, jstf.comum.gravar, jstf.comum.ler_fontes, jstf.dadosjusbr.disponiveis,
                 jstf.ultimo_mes_fechado, jstf.FOLHAS_LIDAS)
    gravado, pedidos_tipos, lidos_mes = {}, [], []

    def falso_tipos(am):
        pedidos_tipos.append(am)
        return [(0, "FOLHA NORMAL (0)")] + ([(7, "FOLHA COMPLEMENTAR (7)")] if am == 202608 else [])

    def falso_mes(am, folhas=None):
        lidos_mes.append(am)
        if am == 202610:
            raise RuntimeError("folha incompleta")
        return [{"ano_mes": am, "nome": "FULANO DE TAL", "total_bruto": "1"}]
    agora_stf = datetime_stf.now().strftime("%Y-%m-%dT%H:%M")
    with tempfile.TemporaryDirectory() as tmp:
        try:
            jstf.FOLHAS_LIDAS = Path(tmp) / "folhas.json"
            jstf.FOLHAS_LIDAS.write_text(json_mod.dumps({"202607": ["0"], "202608": ["0"]}), encoding="utf-8")
            jstf.mes, jstf.tipos = falso_mes, falso_tipos
            jstf.comum.ler_fontes = lambda sigla: [{"ano_mes": m, "pessoas": 10, "url": jstf.CONSULTA, "lido_em": agora_stf}
                                                   for m in (202607, 202608)]
            jstf.dadosjusbr.disponiveis = lambda sigla: [m for m in jstf.comum.meses(jstf.comum.INICIO, 202611) if m < 202607]
            jstf.ultimo_mes_fechado = lambda: 202611
            jstf.comum.gravar = lambda sigla, linhas, lidos: gravado.update(linhas=linhas, lidos=lidos) or len(linhas)
            try:
                jstf.coletar()
                coletar_falhou = False
            except RuntimeError:
                coletar_falhou = True
            registro_stf = json_mod.loads(jstf.FOLHAS_LIDAS.read_text(encoding="utf-8"))
        finally:
            (jstf.mes, jstf.tipos, jstf.comum.gravar, jstf.comum.ler_fontes, jstf.dadosjusbr.disponiveis,
             jstf.ultimo_mes_fechado, jstf.FOLHAS_LIDAS) = antes_stf
    caso("STF (consulta oficial): o mês lido que ganhou a folha complementar é lido de novo (o que não mudou, não); o mês com "
         "a folha incompleta não entra; o que veio antes dele fica gravado e o erro vai para a situação",
         coletar_falhou and lidos_mes == [202608, 202609, 202610] and 202607 in pedidos_tipos
         and [x["ano_mes"] for x in gravado.get("lidos", [])] == [202608, 202609]
         and registro_stf == {"202607": ["0"], "202608": ["0", "7"], "202609": ["0"]})
    _arquivos_do_tse(caso)
    _nota_do_mes(caso)
    _nomes_da_situacao(caso)
    _retrato_dos_cargos(caso)
    _lista_do_tce_pe(caso)
    _executivo_do_tse(caso)
    _segunda_tentativa(caso)
    _viagens_sem_resposta(caso)
    _verba_sp(caso)
    _verba_rio(caso)
    _verba_se(caso)
    _verba_do_fim(caso)
    _cota_nao_listada(caso)
    _releitura_vazios(caso)
    _conferencia_verba_ate(caso)
    _porto_velho_janeiro(caso)
    _equipe_senado_segurada(caso)
    _lista_vista(caso)
    _viagens_sem_cpf(caso)
    _rio_combustivel_fora_do_cargo(caso)
    _rio_nunca_achado(caso)
    _mes_em_curso(caso)
    _lista_que_nao_abriu(caso)
    _situacao_da_lista_antiga(caso)
    _lista_do_piaui_que_nao_abre(caso)
    _piaui_casos_que_ficavam_escondidos(caso)
    _fortaleza_pela_lista(caso)
    _folha_de_outro_mes(caso)
    _cedido_pago_como_os_outros(caso)
    _primeira_pagina_que_nao_abre(caso)
    _limpeza_de_cpf_na_falha(caso)
    _limpeza_ampla(caso)
    _lista_curta_do_rn(caso)
    _cota_formatos(caso)
    _cota_total_do_site(caso)
    _trava_da_cota(caso)
    _partes_seguradas(caso)
    _senado_ano_fechado(caso)
    print(f"{total - len(falhas)}/{total} casos certos" + (f"; falharam: {falhas}" if falhas else ""))
    return 1 if falhas else 0


def _nota_do_mes(caso):
    """Porto Velho (portaltp._notas): a nota sobre a folha de nov/2026 só entra quando o site mostra novembro e a equipe dos
    gabinetes de cada mês citado é a que a nota descreve (417, 531 e 208 pessoas); Rio Branco, sem nota do mês, fica com as
    notas de sempre."""
    import re
    from unittest import mock
    from .vereadores import portaltp, porto_velho, rio_branco
    cfg = porto_velho.CFG
    fixas = cfg["site"]["notas"]
    nota = cfg["notas_do_mes"][0][2]
    certos = {202609: 417, 202610: 531, 202611: 208}
    avisos = []
    with mock.patch.object(portaltp, "log", lambda *a: avisos.append(" ".join(map(str, a)))):
        caso("Porto Velho: com novembro no site e os três meses como na nota, a nota entra",
             portaltp._notas(cfg, 202611, certos) == fixas + [nota])
        caso("Porto Velho: com a parte anterior (até outubro), sem a nota",
             portaltp._notas(cfg, 202610, {202609: 417, 202610: 531}) == fixas)
        caso("Porto Velho: a equipe de novembro existe, mas o site vai até outubro: sem a nota",
             portaltp._notas(cfg, 202610, certos) == fixas)
        caso("Porto Velho: a folha de novembro publicada de novo com outros números: sem a nota, com aviso",
             portaltp._notas(cfg, 202611, {**certos, 202611: 230}) == fixas and "11/2026: 208 na nota, 230 na folha" in avisos[-1])
        caso("Porto Velho: outubro com outro número na folha: sem a nota",
             portaltp._notas(cfg, 202611, {**certos, 202610: 500}) == fixas)
    caso("Porto Velho: os números da nota são os do equipe.csv (208 em nov, 531 em out e 417 em set de 2026)",
         sorted(re.findall(r"\d+", nota), key=int) == ["208", "417", "531", "2026"]
         and all(x in nota for x in ("208 pessoas", "531 em outubro", "417 em setembro"))
         and cfg["notas_do_mes"][0][1] == certos)
    caso("Rio Branco (o mesmo robô, sem nota do mês): as notas de sempre",
         portaltp._notas(rio_branco.CFG, 202611, {202611: 1}) == list(rio_branco.CFG["site"].get("notas") or []))


def _arquivos_do_tse(caso):
    """22/12/2026: o zip de candidatos do TSE passou do prazo e o TSE respondeu 403 ao GitHub; 18 capitais ficaram sem montar
    com a cópia no cache. Agora: a cópia velha serve (util.arquivo_eleitoral), sem cópia vale a do Git (candidatos_tse), o
    403 não se repete na mesma rodada e, com a cópia (e nas fotos), só 30 dias depois, baixar não repete 403 nem o
    robots.txt que não abriu, e a etapa que cai por um site anota o site (contagem por causa no workflow). Também: o CNJ
    congelado com os dados até out/2026."""
    import os
    import tempfile
    import time
    import zipfile
    from datetime import datetime, timedelta
    from pathlib import Path
    from unittest import mock

    import requests

    from . import config, fotos_tse, municipios, onde, util
    from .vereadores import comum as vc

    def resposta(codigo, url, conteudo=b""):
        r = requests.Response()
        r.status_code, r.url, r._content = codigo, url, conteudo
        return r

    pedidos, logs = [], []

    def falso_403(url, **kw):
        pedidos.append(url)
        raise requests.HTTPError(f"403 Client Error: Forbidden for url: {url}", response=resposta(403, url))

    cab = ["CD_CARGO", "DS_SIT_TOT_TURNO", "DT_ELEICAO", "SG_UE", "SG_UF", "NM_UE", "SQ_CANDIDATO", "NM_URNA_CANDIDATO",
           "NM_CANDIDATO", "SG_PARTIDO", "DS_GENERO"]
    linhas = [["13", "ELEITO POR QP", "06/10/2024", "12190", "PI", "TERESINA", "1001", "ANA DA SAÚDE", "ANA MARIA SILVA", "PT", "FEMININO"],
              ["13", "SUPLENTE", "06/10/2024", "12190", "PI", "TERESINA", "1002", "JOÃO", "JOÃO PEDRO SOUSA", "PL", "MASCULINO"],
              ["13", "NÃO ELEITO", "06/10/2024", "12190", "PI", "TERESINA", "1003", "ZÉ", "JOSÉ NUNES", "PL", "MASCULINO"],
              ["13", "ELEITO POR MÉDIA", "06/10/2024", "12000", "PI", "ALTOS", "1004", "BIA", "BEATRIZ LIMA", "MDB", "FEMININO"]]
    csv_t = "\n".join(";".join(f'"{c}"' for c in l) for l in [cab] + linhas) + "\n"

    def zip_tse(caminho, dias_atras):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(caminho, "w") as z:
            z.writestr("consulta_cand_2024_PI.csv", csv_t.encode("latin1"))
            z.writestr("consulta_cand_2024_BRASIL.csv", csv_t.encode("latin1"))
        quando = time.time() - dias_atras * 86400
        os.utime(caminho, (quando, quando))

    url = "https://cdn.tse.jus.br/x/consulta_cand_2024.zip"
    with tempfile.TemporaryDirectory() as tmp, \
            mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "77", "GITHUB_RUN_ATTEMPT": "1"}), \
            mock.patch.object(util, "_arquivo_403", lambda: Path(tmp) / "recusas_403.json"), \
            mock.patch.object(util, "_recusados_403", set()), mock.patch.object(util, "_falhou_nesta_execucao", set()), \
            mock.patch.object(util, "log", lambda *a: logs.append(" ".join(map(str, a)))), \
            mock.patch.object(util, "baixar", falso_403):
        tmp = Path(tmp)
        velho = tmp / "c" / "consulta.zip"
        zip_tse(velho, 70)
        antes = velho.read_bytes()
        devolvido = util.arquivo_eleitoral(url, velho, 60, "Teste")
        caso("TSE: cópia que passou do prazo + 403: fica a cópia, intacta, com aviso no log",
             devolvido == velho and velho.read_bytes() == antes and pedidos == [url] and any("fica a cópia de" in l for l in logs))
        util.arquivo_eleitoral(url, velho, 60, "Teste")
        caso("TSE: depois do 403, o mesmo processo não pede de novo", pedidos == [url] and util.recusado_403(url))
        util._recusados_403.clear()
        util._falhou_nesta_execucao.clear()
        util.arquivo_eleitoral(url, velho, 60, "Teste")
        caso("TSE: outra etapa da mesma execução do workflow não pede de novo (anotação no cache)", pedidos == [url])
        quando = util.quando_403(url)
        with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "78"}):
            util._recusados_403.clear()
            util._falhou_nesta_execucao.clear()
            logs.clear()
            util.arquivo_eleitoral(url, velho, 60, "Teste")
        caso("TSE: a rodada seguinte (outra execução), com a cópia, não pede: espera 30 dias depois do 403",
             pedidos == [url] and velho.read_bytes() == antes and any("o pedido espera 30 dias" in l for l in logs))
        caso("TSE: a espera conta do 403, não da rodada que esperou", util.quando_403(url) == quando)
        with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "79"}):
            util._recusados_403.clear()
            util._falhou_nesta_execucao.clear()
            util.salvar_json(util._arquivo_403(), {url: {"execucao": "70", "quando": time.time() - 31 * 86400}})
            util.arquivo_eleitoral(url, velho, 60, "Teste")
        caso("TSE: 30 dias depois do 403, a rodada pede de novo, uma vez", pedidos == [url, url])
        with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": ""}):
            util._recusados_403.clear()
            caso("TSE: fora do GitHub, o 403 vale por 12 horas", util.recusado_403(url))
            util.salvar_json(util._arquivo_403(), {url: {"execucao": "", "quando": time.time() - 13 * 3600}})
            caso("TSE: fora do GitHub, depois de 12 horas pode pedir de novo (sem cópia)", not util.recusado_403(url))
            caso("TSE: fora do GitHub, com a cópia, a espera também é de 30 dias", util.recusado_403(url, util.RECUSA_403_DIAS))
            util.salvar_json(util._arquivo_403(), {url: {"execucao": "", "quando": time.time() - 31 * 86400},
                                                   url + "?b": {"execucao": "", "quando": time.time() - 86400}})
            util.anotar_403(url + "?c")
            caso("TSE: a anotação de mais de 30 dias sai do arquivo na próxima", sorted(util._ler_403()) == [url + "?b", url + "?c"])
        novo = tmp / "c" / "nao_existe.zip"
        try:
            util.arquivo_eleitoral(url.replace(".zip", "2.zip"), novo, 60, "Teste")
            sem_copia = False
        except util.ArquivoIndisponivel:
            sem_copia = True
        caso("TSE: sem cópia nenhuma + 403: ArquivoIndisponivel, e nada é gravado", sem_copia and not novo.exists())
        with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "80"}):
            util._recusados_403.clear()
            util._falhou_nesta_execucao.clear()
            n = len(pedidos)
            try:
                util.arquivo_eleitoral(url.replace(".zip", "2.zip"), novo, 60, "Teste")
            except util.ArquivoIndisponivel:
                pass
        caso("TSE: sem cópia, a rodada seguinte (outra execução) pede de novo, uma vez", len(pedidos) == n + 1)
        with mock.patch.object(util, "baixar", lambda u, **kw: resposta(200, u, b"<html>erro</html>")):
            util._falhou_nesta_execucao.clear()
            util.arquivo_eleitoral(url.replace(".zip", "3.zip"), velho, 60, "Teste")
        caso("TSE: resposta que não é zip não troca a cópia", velho.read_bytes() == antes)
        with mock.patch.object(util, "baixar", lambda u, **kw: resposta(200, u, b"PK\x03\x04cortado")):
            util.arquivo_eleitoral(url.replace(".zip", "5.zip"), velho, 60, "Teste")
        caso("TSE: download que começa como zip mas não abre (cortado) não troca a cópia",
             velho.read_bytes() == antes and not list(velho.parent.glob(".novo.*")))
        bom = tmp / "bom.zip"
        zip_tse(bom, 0)
        with mock.patch.object(util, "baixar", lambda u, **kw: resposta(200, u, bom.read_bytes())):
            util.arquivo_eleitoral(url.replace(".zip", "4.zip"), velho, 60, "Teste")
        caso("TSE: download certo troca a cópia", velho.read_bytes() == bom.read_bytes())

        # zip estragado no cache (cortado no meio): não serve como cópia, nem quando está no prazo
        estragado = tmp / "c" / "estragado.zip"
        estragado.write_bytes(bom.read_bytes()[: len(bom.read_bytes()) // 2])
        util._falhou_nesta_execucao.clear()
        util._recusados_403.clear()
        n, logs[:] = len(pedidos), []
        try:
            util.arquivo_eleitoral(url.replace(".zip", "6.zip"), estragado, 60, "Teste")
            devolveu = True
        except util.ArquivoIndisponivel:
            devolveu = False
        caso("TSE: zip estragado no prazo + 403: pede de novo e dá ArquivoIndisponivel (não devolve o estragado), com aviso",
             not devolveu and len(pedidos) == n + 1 and any("não abre" in l for l in logs) and not util.zip_abre(estragado))
        with mock.patch.object(util, "baixar", lambda u, **kw: resposta(200, u, bom.read_bytes())):
            util._falhou_nesta_execucao.clear()
            util.arquivo_eleitoral(url.replace(".zip", "7.zip"), estragado, 60, "Teste")
        caso("TSE: zip estragado + download certo: fica o novo", util.zip_abre(estragado))

        # candidatos_tse (capitais): com o zip, grava a cópia no Git; sem zip e com 403, usa a cópia; sem as duas, erro
        cache, dados = tmp / "cache", tmp / "dados"
        (dados / "municipios" / "teresina").mkdir(parents=True)
        zip_tse(cache / "municipios" / "consulta_cand_2024.zip", 1)
        with mock.patch.object(config, "CACHE", cache), mock.patch.object(config, "DADOS", dados), \
                mock.patch.object(vc, "log", lambda *a: logs.append(" ".join(map(str, a)))):
            do_zip = vc.candidatos_tse("PI", "Teresina")
            copia = dados / "municipios" / "teresina" / "candidatos_tse_2024.csv"
            caso("candidatos_tse: do zip, eleito e suplente da cidade, e a cópia no Git sem CPF",
                 sorted(do_zip.sq) == [1001, 1002] and copia.exists() and "CPF" not in copia.read_text(encoding="utf-8")
                 and list(do_zip.situacao) == ["eleito", "suplente"])
            (cache / "municipios" / "consulta_cand_2024.zip").unlink()
            util._falhou_nesta_execucao.clear()
            util._recusados_403.clear()
            n = len(pedidos)
            da_copia = vc.candidatos_tse("PI", "Teresina")
            caso("candidatos_tse: sem o zip e com 403, a capital monta com a cópia (igual ao que o zip dava)",
                 len(pedidos) == n + 1 and da_copia.equals(do_zip) and str(da_copia.sq.dtype) == str(do_zip.sq.dtype))
            copia.unlink()
            try:
                vc.candidatos_tse("PI", "Teresina")
                sem_nada = False
            except util.ArquivoIndisponivel:
                sem_nada = True
            caso("candidatos_tse: sem zip e sem cópia, o erro sobe (a trava da gravação segura a cidade)", sem_nada)
            # zip estragado no cache: cortado (não abre) ou com o arquivo da UF estragado no meio (abre, mas não se lê)
            zipado = cache / "municipios" / "consulta_cand_2024.zip"
            zip_tse(zipado, 1)
            vc.candidatos_tse("PI", "Teresina")  # refaz a cópia no Git
            inteiro = zipado.read_bytes()
            zipado.write_bytes(inteiro[: len(inteiro) // 2])
            util._falhou_nesta_execucao.clear()
            util._recusados_403.clear()
            logs.clear()
            cortado = vc.candidatos_tse("PI", "Teresina")
            caso("candidatos_tse: zip cortado no cache + 403: a capital monta com a cópia do Git",
                 cortado.equals(do_zip) and any("não abre" in l for l in logs))
            zipado.write_bytes(inteiro.replace("TERESINA".encode("latin1"), "TERESINX".encode("latin1"), 1))
            util._falhou_nesta_execucao.clear()
            logs.clear()
            no_meio = vc.candidatos_tse("PI", "Teresina")
            caso("candidatos_tse: zip que abre mas está estragado no meio (CRC): a cópia do Git, sem falha na situação",
                 util.zip_abre(zipado) and not util.zip_inteiro(zipado) and no_meio.equals(do_zip)
                 and any("está estragado" in l for l in logs))
            # zip inteiro (testzip certo) que não se lê: mudança no arquivo do TSE ou erro nosso. A cópia (o mesmo conteúdo) e
            # a falha na situação da cidade (recusa do tipo "leitura", que não conta como lugar segurado); a leitura que volta
            # tira a falha; o fim do tempo da etapa (TempoEsgotado) sobe
            zip_tse(zipado, 1)
            outros, eventos = {}, []
            with mock.patch.object(util, "_anotar", lambda rel, ev: eventos.append((rel, ev))):
                for erro in (KeyError("DS_GENERO"), AttributeError("x"), util.TempoEsgotado("fim do tempo")):
                    util._falhou_nesta_execucao.clear()
                    logs.clear()
                    with mock.patch("csv.DictReader", side_effect=erro):
                        try:
                            outros[type(erro).__name__] = (vc.candidatos_tse("PI", "Teresina").equals(do_zip)
                                                           and any(l.startswith("  ERRO") for l in logs))
                        except util.TempoEsgotado:
                            outros[type(erro).__name__] = "subiu"
                recusas = [ev for _, ev in eventos if ev["estado"] == "recusado"]
                caso("candidatos_tse: zip inteiro que não se lê (coluna mudada, erro nosso): a cópia, ERRO no log e a falha "
                     "na situação da cidade; TempoEsgotado sobe",
                     util.zip_inteiro(zipado) and outros == {"KeyError": True, "AttributeError": True, "TempoEsgotado": "subiu"}
                     and len(recusas) == 2 and all(ev["tipo"] == "leitura" and ev["fonte"] == "vereadores/teresina"
                                                   and "DS_GENERO" in recusas[0]["texto"] for ev in recusas)
                     and all(rel.endswith("teresina/candidatos_tse_2024.csv") for rel, _ in eventos))
                eventos.clear()
                util._falhou_nesta_execucao.clear()
                vc.candidatos_tse("PI", "Teresina")
                caso("candidatos_tse: a leitura que volta marca a falha como resolvida",
                     [ev["estado"] for _, ev in eventos] == ["aceito"])

        # municipios.vereadores: o caso de 22/12 (cópia velha + 403) e sem cópia nenhuma
        pasta = tmp / "muni"
        pasta.mkdir()
        muni = pd.DataFrame([{"cod_ibge": 2211001, "uf": "PI", "nome": "Teresina"}, {"cod_ibge": 2200400, "uf": "PI", "nome": "Altos"}])
        util._falhou_nesta_execucao.clear()
        util._recusados_403.clear()
        zip_tse(pasta / "consulta_cand_2024.zip", 70)
        with mock.patch.object(municipios, "PASTA", pasta), mock.patch.object(municipios, "C", pasta), \
                mock.patch.object(municipios, "dado_velho", lambda arq, dias: True), \
                mock.patch.object(municipios, "log", lambda *a: logs.append(" ".join(map(str, a)))):
            v = municipios.vereadores(muni)
            caso("municípios: com a cópia velha e 403, os eleitos saem da cópia",
                 sorted(v.cod_ibge.unique()) == [2200400, 2211001] and len(v) == 2 and (pasta / "vereadores.csv").exists())
            (pasta / "consulta_cand_2024.zip").unlink()
            util._falhou_nesta_execucao.clear()
            util._recusados_403.clear()
            v2 = municipios.vereadores(muni)
            caso("municípios: sem zip e com 403, fica o vereadores.csv que já estava (a etapa não cai)",
                 v2.reset_index(drop=True).equals(v.reset_index(drop=True)))

        # fotos do TSE: zip que respondeu 403 na rodada não é pedido de novo
        abertos = []
        with mock.patch.object(fotos_tse, "ZipRemoto", lambda u: abertos.append(u) or (_ for _ in ()).throw(
                requests.HTTPError("403", response=resposta(403, u)))), \
                mock.patch("coleta.fotos.salvar_creditos", lambda d: None), \
                mock.patch.object(fotos_tse, "log", lambda *a: logs.append(" ".join(map(str, a)))):
            fotos_tse.baixar(2022, "GO", {"teste-sem-foto-tse": "1"})
            fotos_tse.baixar(2022, "GO", {"teste-sem-foto-tse": "1"})
            with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "81"}):
                util._recusados_403.clear()
                fotos_tse.baixar(2022, "GO", {"teste-sem-foto-tse": "1"})
        caso("fotos do TSE: depois do 403, o mesmo zip não é pedido de novo, nem na rodada seguinte (30 dias)", len(abertos) == 1)

    # baixar: 403 e robots.txt que não abriu não se repetem; 503 sim
    chamadas = []

    class Sessao:
        def __init__(self, fazer):
            self.fazer = fazer

        def get(self, url, **kw):
            chamadas.append(url)
            return self.fazer(url)

    def robots(u):
        raise util.RobotsInacessivel("o robots.txt de x.gov.br não abriu", host="x.gov.br")
    for nome, fazer, esperado in (("403", lambda u: resposta(403, u), 1), ("robots.txt que não abriu", robots, 1),
                                  ("503", lambda u: resposta(503, u), 3)):
        chamadas.clear()
        with mock.patch.object(util, "_sessao", lambda f=fazer: Sessao(f)), mock.patch.object(util.time, "sleep", lambda s: None):
            try:
                util.baixar("https://x.gov.br/a", tentativas=3)
            except requests.RequestException:
                pass
        caso(f"baixar: {nome} pede {esperado} vez(es)", len(chamadas) == esperado)

    # o site da falha (contagem das etapas por causa no workflow)
    con = requests.ConnectionError("caiu", request=requests.Request("GET", "https://dadosabertos.camara.leg.br/api/v2/x").prepare())
    caso("host_da_falha: robots.txt, disjuntor, conexão, 403 e 503 dão o site; 404 e erro de código, nada",
         util.host_da_falha(util.RobotsInacessivel("x", host="legis.senado.leg.br")) == "legis.senado.leg.br"
         and util.host_da_falha(util.HostIndisponivel("x", host="a.gov.br")) == "a.gov.br"
         and util.host_da_falha(con) == "dadosabertos.camara.leg.br"
         and util.host_da_falha(requests.HTTPError("x", response=resposta(403, "https://cdn.tse.jus.br/z.zip"))) == "cdn.tse.jus.br"
         and util.host_da_falha(requests.HTTPError("x", response=resposta(503, "https://www.cnj.jus.br/r"))) == "www.cnj.jus.br"
         and util.host_da_falha(requests.HTTPError("x", response=resposta(404, "https://a.gov.br/r"))) is None
         and util.host_da_falha(KeyError("ANOMES")) is None)
    import coletar
    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"RUNNER_TEMP": tmp}):
        coletar.anotar_causa("camara", util.RobotsInacessivel("x", host="dadosabertos.camara.leg.br"))
        coletar.anotar_causa("tce", KeyError("x"))
        causas = (Path(tmp) / "causas.txt").read_text(encoding="utf-8")
    caso("coletar.anotar_causa: só a etapa que caiu por um site vai para causas.txt", causas == "camara dadosabertos.camara.leg.br\n")

    # CNJ congelado (22/12/2026): dados até out/2026, tenta de novo a cada 90 dias (não é bloqueio)
    cg = onde.CONGELADAS.get("judiciario/cnj", {})
    with mock.patch.object(onde, "_ultima_tentativa", return_value=datetime.now()):
        agora = onde.congelada("judiciario/cnj")
    with mock.patch.object(onde, "_ultima_tentativa", return_value=datetime.now() - timedelta(days=91)):
        depois = onde.congelada("judiciario/cnj")
    caso("CNJ congelado com os dados até 10/2026, sem bloqueio: tenta de novo depois de 90 dias",
         cg.get("ate") == 202610 and not cg.get("bloqueio") and agora and not depois)



def _nomes_da_situacao(caso):
    """/atualizacao (site/dados/situacao.json): toda fonte da situação tem nome legível, nunca a chave interna (até 12/2026,
    "federal/municipios" e "federal/renda" apareciam assim)."""
    from . import onde, situacao
    nomes = situacao._nomes_e_links()
    ids = (set(situacao._ultimos_meses()) | set(onde.ler("exterior")) | set(onde.ler("brasil"))
           | set(situacao.recusas_ativas()[0]))
    sem = sorted(i for i in ids if i not in nomes or not nomes[i][0] or nomes[i][0] == i)
    caso("situação: toda fonte tem nome legível no site, nunca a chave interna" + (f" (sem nome: {', '.join(sem)})" if sem else ""),
         len(ids) > 50 and not sem)
    caso("situação: as Câmaras de todas as cidades e a renda (IBGE) têm nome e link",
         all(nomes[k][0] != k and str(nomes[k][2] or "").startswith("https://") for k in ("federal/municipios", "federal/renda")))
    caso("situação: o link das Câmaras de todas as cidades é a página de consulta do Siconfi, não a API (JSON cru)",
         "siconfi.tesouro.gov.br/siconfi/pages/public/" in nomes["federal/municipios"][2] and "apidatalake" not in nomes["federal/municipios"][2])
    # a recusa do tipo "leitura" (a cópia no Git que ficou: util.anotar_leitura) aparece na fonte certa, com o rótulo dela, e
    # não conta como lugar segurado na conferência
    from unittest import mock

    from . import conferir, util
    ev = {"dados/municipios/teresina/candidatos_tse_2024.csv": {"estado": "recusado", "quando": "2026-12-23T10:00:00+00:00",
                                                               "fonte": "vereadores/teresina", "tipo": "leitura", "texto": "x"}}
    with mock.patch.object(situacao, "ler_recusas", lambda: ev), mock.patch.object(util, "ler_recusas", lambda: ev):
        por_fonte, sem_fonte = situacao.recusas_ativas()
        partes = conferir.partes_recusadas()
    caso("situação: a cópia do TSE que ficou aparece na cidade, com o rótulo da leitura, e não é lugar segurado",
         list(por_fonte) == ["vereadores/teresina"] and por_fonte["vereadores/teresina"][0][2] == "leitura"
         and "leitura" in situacao.ROTULO_RECUSA and not sem_fonte and partes == [])


def _retrato_dos_cargos(caso):
    """portaltp (Porto Velho, Rio Branco): o retrato dos cargos (equipe_cargos.csv, só o último mês) entra com menos linhas
    quando a queda é a mesma da equipe.csv gravada (_motivo_cargos); senão, a gravação segura decide, como antes. Números
    inventados."""
    import tempfile
    from pathlib import Path

    import pandas as pd

    from .vereadores import portaltp

    def equipe(**meses):
        return pd.DataFrame([{"ano": am // 100, "mes": am % 100, "gabinete": g, "pessoas": n, "custo": 1000.0 * n}
                             for am, gabs in ((int(k[1:]), v) for k, v in meses.items()) for g, n in gabs.items()])

    def retrato(am, linhas):
        return pd.DataFrame([{"ano": am // 100, "mes": am % 100, "gabinete": g, "cargo": c, "pessoas": n} for g, c, n in linhas],
                            columns=portaltp.COLUNAS_CARGOS)
    # outubro: 30 pessoas em 2 gabinetes, 12 cargos (o gabinete A com uma pessoa em dois cargos: 21 nos cargos, 20 na equipe)
    out = [("GAB. A", f"CARGO {i}", n) for i, n in enumerate([3, 3, 2, 2, 2, 2, 2, 2, 1, 2])] + [("GAB. B", "CARGO 1", 5), ("GAB. B", "CARGO 2", 5)]
    nov = [("GAB. A", "CARGO 0", 3), ("GAB. A", "CARGO 1", 2), ("GAB. B", "CARGO 1", 3)]
    eq = equipe(m202610={"GAB. A": 20, "GAB. B": 10}, m202611={"GAB. A": 5, "GAB. B": 3})
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "equipe_cargos.csv"
        retrato(202610, out).to_csv(arq, index=False)
        m = portaltp._motivo_cargos(arq, eq, retrato(202611, nov))
        caso("portaltp: retrato dos cargos com a mesma queda da equipe.csv (out -> nov) entra, com o motivo",
             bool(m) and "10/2026 para 11/2026" in m and "8 pessoas nos gabinetes em 11/2026, contra 30 em 10/2026" in m)
        caso("portaltp: retrato com mais gente que a equipe do mês (fora da folga de 2 por gabinete) não tem motivo",
             portaltp._motivo_cargos(arq, eq, retrato(202611, nov + [("GAB. A", "CARGO 9", 3)])) is None)
        caso("portaltp: retrato com um gabinete que a equipe do mês não tem não tem motivo",
             portaltp._motivo_cargos(arq, eq, retrato(202611, nov + [("GAB. C", "CARGO 1", 1)])) is None)
        caso("portaltp: retrato de um mês que não está na equipe.csv não tem motivo",
             portaltp._motivo_cargos(arq, eq, retrato(202612, nov)) is None)
        caso("portaltp: retrato do mesmo mês com menos linhas não tem motivo (a queda não vem de um mês novo)",
             portaltp._motivo_cargos(arq, equipe(m202610={"GAB. A": 5, "GAB. B": 3}), retrato(202610, nov)) is None)
        caso("portaltp: retrato anterior que não bate com a equipe do mês dele não tem motivo",
             portaltp._motivo_cargos(arq, equipe(m202610={"GAB. A": 40, "GAB. B": 10}, m202611={"GAB. A": 5, "GAB. B": 3}),
                                     retrato(202611, nov)) is None)
        caso("portaltp: retrato sem queda de linhas não precisa de motivo",
             portaltp._motivo_cargos(arq, eq, retrato(202611, out)) is None)
        arq.unlink()
        caso("portaltp: sem retrato anterior, sem motivo", portaltp._motivo_cargos(arq, eq, retrato(202611, nov)) is None)
    # a ligação na folha(): o motivo só vale se a equipe.csv acabou de ser gravada
    import inspect
    fonte = inspect.getsource(portaltp.folha)
    caso("portaltp: a folha só dá o motivo ao retrato quando a equipe.csv foi gravada",
         "equipe_ok = gravar_csv(" in fonte and "motivo=_motivo_cargos(arq_c, de, dc) if equipe_ok else None" in fonte)


def _lista_do_tce_pe(caso):
    """TCE-PE: sem a lista de unidades, o link de cada cidade pede a lista uma vez por processo (até 12/2026, uma vez por
    cidade: 184 pedidos, até ~46 min); a cópia que passou dos 30 dias serve se o pedido falhar."""
    import json
    import os
    import tempfile
    import time
    from pathlib import Path
    from unittest import mock

    from . import util
    from .tce import pe

    pedidos = []

    def falha(*a, **k):
        pedidos.append(1)
        raise RuntimeError("HTTP 503")
    with mock.patch.object(pe, "unidades", falha), mock.patch.object(pe, "_links", {}), \
            mock.patch.object(pe, "_links_pedidos", []), mock.patch.object(pe, "log", lambda *a: None):
        links = [pe._link_cidade(c) for c in ("2611606", "2600054", "2600104")]
    caso("TCE-PE: sem a lista de unidades, um pedido só no processo, e as cidades ficam com o link geral",
         pedidos == [1] and links == [None, None, None])

    def tempo(*a, **k):
        raise util.TempoEsgotado("fim do tempo")
    with mock.patch.object(pe, "unidades", tempo), mock.patch.object(pe, "_links", {}), mock.patch.object(pe, "_links_pedidos", []):
        try:
            pe._link_cidade("2611606")
            subiu = False
        except util.TempoEsgotado:
            subiu = True
    caso("TCE-PE: o fim do tempo da etapa, na lista de unidades, sobe", subiu)

    lista = [{"NATUREZA": "Prefeitura Municipal", "SITUACAO": "Ativa", "UNIDADEFEDERATIVA": "PE", "MUNICIPIO": "RECIFE",
              "ID_UNIDADE_GESTORA": 1, "CODIGOMUNICIPIO": "P001"}]
    with tempfile.TemporaryDirectory() as tmp, mock.patch.object(pe, "CACHE", Path(tmp)), mock.patch.object(pe, "_pedir", falha), \
            mock.patch.object(pe, "log", lambda *a: None):
        arq = Path(tmp) / "unidades.json"
        arq.write_text(json.dumps(lista), encoding="utf-8")
        velho = time.time() - 40 * 86400
        os.utime(arq, (velho, velho))
        n = len(pedidos)
        u = pe.unidades()
        caso("TCE-PE: lista de unidades vencida + pedido que falha: fica a cópia (Recife, prefeitura)",
             len(pedidos) == n + 1 and [(x[1], x[2], x[4]) for x in u] == [("Recife", "prefeitura", "P001")])
        arq.unlink()
        try:
            pe.unidades()
            sem_copia = False
        except RuntimeError:
            sem_copia = True
        caso("TCE-PE: sem a cópia, o erro da lista de unidades sobe", sem_copia)


def _executivo_do_tse(caso):
    """Prefeituras (prefeituras.comum.eleitos_executivo): o prefeito e o vice eleitos saem do zip do TSE e ficam numa cópia
    no Git (sem CPF); sem o zip, ou com o zip cortado ou estragado no meio, a cópia; sem a cópia, como antes. Nomes
    inventados."""
    import tempfile
    import zipfile
    from pathlib import Path
    from unittest import mock

    from . import util
    from .prefeituras import comum as pc

    cab = ["CD_CARGO", "DS_SIT_TOT_TURNO", "NM_UE", "NM_CANDIDATO", "NM_URNA_CANDIDATO", "SG_PARTIDO",
           "DS_SITUACAO_CANDIDATURA", "NR_CPF_CANDIDATO"]
    linhas = [["11", "ELEITO", "TERESINA", "ANA MARIA SILVA", "ANA DA SAÚDE", "PT", "#NE", "11111111111"],
              ["12", "ELEITO", "TERESINA", "JOÃO PEDRO SOUSA", "JOÃO", "PL", "#NE", "22222222222"],
              ["11", "NÃO ELEITO", "TERESINA", "JOSÉ NUNES", "ZÉ", "MDB", "APTO", "33333333333"],
              ["11", "ELEITO", "ALTOS", "BEATRIZ LIMA", "BIA", "MDB", "#NE", "44444444444"]]
    texto = ("\n".join(";".join(f'"{c}"' for c in l) for l in [cab] + linhas) + "\n").encode("latin1")
    esperado = {"ANA MARIA SILVA": ("ANA DA SAÚDE", "PT"), "JOAO PEDRO SOUSA": ("JOÃO", "PL")}

    def zip_tse(caminho):
        with zipfile.ZipFile(caminho, "w") as z:
            z.writestr("consulta_cand_2024_PI.csv", texto)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        zipado, copia = tmp / "consulta_cand_2024.zip", tmp / "teresina" / pc.COPIA_TSE
        copia.parent.mkdir()
        logs = []
        with mock.patch.object(pc, "TSE_ZIP", zipado), mock.patch.object(pc, "_copia_executivo", lambda cod: copia), \
                mock.patch.object(pc, "log", lambda *a: logs.append(" ".join(map(str, a)))):
            caso("prefeituras: sem o zip e sem a cópia, nada (como antes)", pc.eleitos_executivo("PI", "Teresina", 2211001) == {})
            zip_tse(zipado)
            do_zip = pc.eleitos_executivo("PI", "Teresina", 2211001)
            conteudo = copia.read_text(encoding="utf-8") if copia.exists() else ""
            caso("prefeituras: do zip, o prefeito e o vice eleitos, e a cópia no Git sem CPF",
                 {util.normalizar_nome(k): v for k, v in do_zip.items()} == esperado
                 and conteudo.splitlines()[0] == "nome,nome_urna,partido" and "1111" not in conteudo and "JOSÉ" not in conteudo)
            inteiro = zipado.read_bytes()
            zipado.unlink()
            caso("prefeituras: sem o zip, a cópia do Git", pc.eleitos_executivo("PI", "Teresina", 2211001) == do_zip)
            zipado.write_bytes(inteiro[: len(inteiro) // 2])
            caso("prefeituras: zip cortado (não abre), a cópia do Git",
                 pc.eleitos_executivo("PI", "Teresina", 2211001) == do_zip and any("não abre" in l for l in logs))
            zipado.write_bytes(inteiro.replace("TERESINA".encode("latin1"), "TERESINX".encode("latin1"), 1))
            logs.clear()
            caso("prefeituras: zip que abre mas está estragado no meio (CRC), a cópia do Git",
                 util.zip_abre(zipado) and pc.eleitos_executivo("PI", "Teresina", 2211001) == do_zip
                 and any("está estragado" in l for l in logs))
            zip_tse(zipado)
            outros, eventos = {}, []
            with mock.patch.object(util, "_anotar", lambda rel, ev: eventos.append((rel, ev))), \
                    mock.patch.object(pc, "_fonte_da_prefeitura", lambda cod: "prefeituras/teste"):
                for erro in (KeyError("NM_UE"), AttributeError("x"), util.TempoEsgotado("fim do tempo")):
                    with mock.patch("csv.DictReader", side_effect=erro):
                        try:
                            outros[type(erro).__name__] = pc.eleitos_executivo("PI", "Teresina", 2211001) == do_zip
                        except util.TempoEsgotado:
                            outros[type(erro).__name__] = "subiu"
                recusas = [ev for _, ev in eventos if ev["estado"] == "recusado"]
                caso("prefeituras: zip inteiro que não se lê, a cópia e a falha na situação da Prefeitura; TempoEsgotado sobe",
                     outros == {"KeyError": True, "AttributeError": True, "TempoEsgotado": "subiu"} and len(recusas) == 2
                     and all(ev["tipo"] == "leitura" and ev["fonte"] == "prefeituras/teste" for ev in recusas))
            copia.unlink()
            zipado.write_bytes(inteiro[: len(inteiro) // 2])
            try:
                pc.eleitos_executivo("PI", "Teresina", 2211001)
                sobe = False
            except zipfile.BadZipFile:
                sobe = True
            caso("prefeituras: zip estragado e sem a cópia, o erro sobe (fica a parte anterior da cidade, como antes)", sobe)
    # cada Prefeitura do site tem a pasta da cópia (a cópia é gravada quando o zip se lê)
    from . import prefeituras
    caso("prefeituras: toda cidade tem a pasta da cópia do TSE",
         all(pc._copia_executivo(m.CFG.get("cod")) is not None for m in prefeituras.CIDADES))



def _segunda_tentativa(caso):
    """24/12/2026: segunda tentativa no GitHub (onde.repetir, ETAPAS) e as fontes federais que nunca passam para a rodada do
    Brasil (onde.pular); a parte da base anterior que já tem a última leitura (situacao.parte_anterior_em_dia)."""
    import os
    from unittest import mock
    from . import onde, situacao
    for erro, bloq in (("HTTPError: 403 Client Error: Forbidden for url: https://cdn.tse.jus.br/x.zip", True),
                       ("ConnectionError: o robots.txt de x.leg.br não abriu (conexão cortada pelo servidor)", True),
                       ("ConnectionError: o robots.txt de x.leg.br não abriu (conexão recusada)", True),
                       ("ConnectionError: ('Connection aborted.', RemoteDisconnected('Remote end closed connection without response'))", True),
                       ("ConnectionError: o robots.txt de x.leg.br não abriu (HTTP 403)", True),
                       ("ConnectionError: o robots.txt de x.leg.br não abriu (prazo da conexão esgotado (o servidor não respondeu))", False),
                       ("ReadTimeout: HTTPSConnectionPool(host='x', port=443): Read timed out. (read timeout=120)", False),
                       ("HTTPError: 503 Server Error: Service Unavailable for url: https://x", False),
                       ("ConnectionError: o robots.txt de x.leg.br não abriu (site fora do ar ou bloqueado)", False),
                       ("HostIndisponivel: https://x não responde (várias falhas seguidas)", False),
                       ("RuntimeError: 4030 páginas com erro", False), ("", False)):
        caso(f"segunda tentativa: bloqueio({erro[:60]!r}) = {bloq}", onde.bloqueio(erro) == bloq)
    sem_resposta = "ConnectionError: o robots.txt de x não abriu (prazo da conexão esgotado (o servidor não respondeu))"
    base = {"ultima_tentativa": "2026-12-29T15:00:07", "ultima_falha": "2026-12-29T15:00:07", "falhas": 2,
            "ultimo_sucesso": "2026-12-12T20:07:13", "ultimo_erro": sem_resposta}
    coletas = lambda item: (lambda lugar: {"federal/camara": item} if lugar == "exterior" and item is not None else {})
    for nome, item, etapa, pode in (
            ("falta de resposta na terça: roda", base, "camara", True),
            ("bloqueio na terça: não roda", {**base, "ultimo_erro": "HTTPError: 403 Client Error: Forbidden"}, "camara", False),
            ("deu certo na terça: não roda (uma leitura por semana)", {**base, "falhas": 0, "ultimo_sucesso": base["ultima_tentativa"]}, "camara", False),
            ("a segunda tentativa já falhou: não roda de novo", {**base, "segunda_tentativa": base["ultima_falha"]}, "camara", False),
            ("a marca é de uma falha anterior: roda", {**base, "segunda_tentativa": "2026-12-22T18:00:07"}, "camara", True),
            ("sem tentativa anotada: não roda", None, "camara", False),
            ("etapa de várias fontes: não roda", base, "vereadores", False)):
        with mock.patch.object(onde, "ler", coletas(item)):
            caso(f"segunda tentativa: {nome}", onde.repetir(etapa)[0] == pode)
    # revisão de 24/12/2026: a regra só libera o que o erro anotado mostra ser falta de resposta (prazo, DNS, 5xx) e nada mais
    prazo = "prazo da conexão esgotado (o servidor não respondeu)"
    for erro, livre in ((sem_resposta, True),
                        ("ReadTimeout: HTTPSConnectionPool(host='x', port=443): Read timed out. (read timeout=120)", True),
                        ("HTTPError: 503 Server Error: Service Unavailable for url: https://x", True),
                        ("ConnectionError: o robots.txt de x não abriu (DNS (o nome do site não resolveu))", True),
                        (f"HostIndisponivel: https://x não responde (várias falhas seguidas: {prazo}); sem novos pedidos por 15 min", True),
                        ("HostIndisponivel: https://x não responde (várias falhas seguidas: conexão cortada pelo servidor); sem novos", False),
                        ("HostIndisponivel: https://x não responde (várias falhas seguidas); sem novos pedidos por 15 min", False),
                        ("ConnectionError: o robots.txt de x.leg.br não abriu (site fora do ar ou bloqueado)", False),
                        ("ConnectionError: o robots.txt de x.leg.br não abriu (tipo desconhecido)", False),
                        ("RuntimeError: Algumas páginas falharam; rode de novo.", False),
                        (f"RuntimeError: 12 páginas de pessoal falharam (2 HTTP 403, 10 {prazo}); rode de novo.", False),
                        (f"HostIndisponivel: https://x não responde (várias falhas seguidas: não só falta de resposta: 1 "
                         f"ConnectionError, 5 {prazo}); sem novos pedidos por 15 min", False),
                        (f"RuntimeError: 12 páginas de pessoal falharam (não só falta de resposta: 1 KeyError, 11 {prazo}); "
                         "rode de novo.", False),
                        ("RuntimeError: 12 páginas de pessoal falharam (12 prazo da resposta esgotado (conectou, mas não respondeu a "
                         "tempo)); rode de novo.", True),
                        (f"RuntimeError: 403 páginas de pessoal falharam (403 {prazo}); rode de novo.", True),
                        ("HTTPError: 404 Client Error: Not Found for url: https://x", False),
                        ("HTTPError: 429 Client Error: Too Many Requests for url: https://x", False),
                        (f"tempo máximo da rodada (continua na próxima); antes: {sem_resposta}", False),
                        ("SSLError: certificate verify failed", False), ("KeyError: 'ANOMES'", False), ("", False)):
        caso(f"segunda tentativa: sem_resposta({erro[:70]!r}) = {livre}", onde.sem_resposta(erro) == livre)
    for nome, erro, pode in (("o texto de 22/12 (sem o tipo): não roda",
                              "ConnectionError: o robots.txt de dadosabertos.camara.leg.br não abriu (site fora do ar ou bloqueado)", False),
                             ("a Câmara sem o tipo das páginas: não roda", "RuntimeError: Algumas páginas falharam; rode de novo.", False),
                             ("a Câmara com um 403 entre as falhas: não roda",
                              f"RuntimeError: 12 páginas de pessoal falharam (2 HTTP 403, 10 {prazo}); rode de novo.", False),
                             ("a Câmara só com prazo esgotado: roda",
                              f"RuntimeError: 12 páginas de pessoal falharam (12 {prazo}); rode de novo.", True),
                             ("o fim do tempo da rodada: não roda", "tempo máximo da rodada (continua na próxima)", False)):
        with mock.patch.object(onde, "ler", coletas({**base, "ultimo_erro": erro})):
            caso(f"segunda tentativa: {nome}", onde.repetir("camara")[0] == pode)
    # o fim do tempo da rodada guarda o erro anterior (a regra lê o tipo dele) e, na segunda tentativa, conta como a tentativa
    from .util import TempoEsgotado

    def tempo_esgotado(item, etapas=""):
        gravado = {}
        with mock.patch.object(onde, "ler", lambda lugar: {"federal/camara": dict(item)}), mock.patch.dict(os.environ, {"ETAPAS": etapas}), \
                mock.patch.object(onde, "_gravar", lambda lugar, dados: gravado.update(dados)), mock.patch.object(onde, "LUGAR", "exterior"):
            try:
                with onde.registrar("federal", "camara"):
                    raise TempoEsgotado("fim")
            except TempoEsgotado:
                pass
        return gravado["federal/camara"]

    depois = tempo_esgotado(base)
    caso("tempo esgotado: o erro anterior fica no texto", depois["ultimo_erro"] == f"tempo máximo da rodada (continua na próxima); "
         f"antes: {sem_resposta}" and depois["falhas"] == 2)
    caso("tempo esgotado duas vezes: o erro anterior não se repete no texto",
         tempo_esgotado(depois)["ultimo_erro"] == depois["ultimo_erro"])
    caso("tempo esgotado sem falha anterior: só o fim do tempo",
         tempo_esgotado({**base, "falhas": 0})["ultimo_erro"] == "tempo máximo da rodada (continua na próxima)")
    caso("tempo esgotado na segunda tentativa: conta como a tentativa da falha",
         tempo_esgotado(base, "camara").get("segunda_tentativa") == base["ultima_falha"])
    with mock.patch.object(onde, "ler", coletas(tempo_esgotado(base))):
        caso("tempo esgotado: a segunda tentativa não roda (até 12/2026 o texto do fim do tempo apagava um 403 anotado)",
             onde.repetir("camara")[0] is False)
    # o disjuntor e o robots.txt dizem o tipo das falhas; a Câmara conta os erros por tipo
    import requests
    from . import camara, util

    def http(codigo):
        r = requests.Response()
        r.status_code, r.url = codigo, "https://x/y"
        return requests.HTTPError(f"{codigo} Client Error", response=r)

    origem = "https://teste-disjuntor.invalid"
    util._disjuntor.pop(origem, None)
    for _ in range(util.DISJUNTOR_FALHAS):
        util._disjuntor_depois(origem, False, "conexão cortada pelo servidor")
    try:
        util._disjuntor_antes(origem)
        aberto = None
    except util.HostIndisponivel as e:
        aberto = e
    caso("disjuntor: a mensagem e o tipo dizem as falhas que o abriram",
         aberto is not None and aberto.tipos == ("conexão cortada pelo servidor",) and onde.bloqueio(f"HostIndisponivel: {aberto}")
         and util.tipo_do_erro(aberto) == "várias falhas seguidas: não só falta de resposta: 6 conexão cortada pelo servidor")
    util._disjuntor.pop(origem, None)
    for _ in range(util.DISJUNTOR_FALHAS):
        util._disjuntor_depois(origem, False, prazo)
    try:
        util._disjuntor_antes(origem)
    except util.HostIndisponivel as e:
        aberto = e
    caso("disjuntor: aberto só por prazo esgotado, a segunda tentativa pode repetir",
         onde.sem_resposta(f"HostIndisponivel: {aberto}") and onde.sem_resposta(util.tipo_do_erro(aberto)))
    util._disjuntor_depois(origem, True)
    caso("disjuntor: a resposta limpa os tipos", "tipos" not in util._disjuntor[origem])
    util._disjuntor.pop(origem, None)
    caso("robots.txt que não abriu: o tipo vem do erro",
         util.tipo_do_erro(util.RobotsInacessivel("o robots.txt de x não abriu (DNS)", host="x", tipo="DNS (o nome do site não resolveu)"))
         == "robots.txt não abriu: DNS (o nome do site não resolveu)")
    lento = lambda: requests.exceptions.ConnectTimeout("Connection to x timed out")
    caso("resumo dos tipos: o que não é falta de resposta vem primeiro",
         util.resumo_dos_tipos([lento(), http(403), lento(), lento()]) == f"não só falta de resposta: 1 HTTP 403, 3 {prazo}")
    caso("resumo dos tipos: um erro de código no meio também marca",
         not onde.sem_resposta(util.resumo_dos_tipos([lento(), KeyError("ANOMES"), lento()])))
    erros_camara = {}
    for nome, excecoes in (("só prazo", [lento(), lento()]), ("com 403", [lento(), http(403), lento()])):
        fila = list(excecoes)

        def pagina(t, fila=fila):
            raise fila.pop(0)

        try:
            with mock.patch.object(camara, "PARALELO", 1), mock.patch.object(camara, "log", lambda *a: None):
                camara._em_paralelo(pagina, list(range(len(excecoes))), "teste")
            erros_camara[nome] = ""
        except RuntimeError as e:
            erros_camara[nome] = f"RuntimeError: {e}"
    caso("Câmara: a mensagem conta os erros por tipo, e só prazo esgotado libera a segunda tentativa",
         erros_camara["só prazo"] == f"RuntimeError: 2 páginas de teste falharam (2 {prazo}); rode de novo."
         and onde.sem_resposta(erros_camara["só prazo"]) and not onde.sem_resposta(erros_camara["com 403"])
         and "não só falta de resposta: 1 HTTP 403" in erros_camara["com 403"])
    # o caminho inteiro de 22/12/2026: o robots.txt não responde (prazo da conexão), as páginas da Câmara, a lista do Senado e
    # a presença falham com RobotsInacessivel, a etapa anota o erro, e a segunda tentativa pode repetir (até a revisão de
    # 24/12, o erro do robots.txt saía sem o tipo, e a Câmara anotava "não só falta de resposta: ... tipo desconhecido")
    import tempfile
    from datetime import date
    from pathlib import Path
    from . import atividade, senado
    sem_robots = lambda: requests.exceptions.ConnectTimeout("HTTPSConnectionPool: Max retries exceeded (Caused by "
                                                           "ConnectTimeoutError(..., 'Connection to x timed out. (connect timeout=20)'))")
    pedidos = []

    def rede(self, metodo, url, *a, **kw):
        pedidos.append(url)
        if str(url).endswith("/robots.txt"):
            raise sem_robots()
        raise AssertionError(f"pedido que não devia sair: {url}")

    origens = {"https://www.camara.leg.br", "https://legis.senado.leg.br"}
    limpar_origens = lambda: [d.pop(o, None) for o in origens for d in (util._robots, util._robots_falhou, util._disjuntor)]
    caminho = {}
    with tempfile.TemporaryDirectory() as tmp:
        limpar_origens()
        try:
            with mock.patch.object(requests.Session, "request", rede), mock.patch.object(util, "log", lambda *a: None), \
                    mock.patch.object(camara, "log", lambda *a: None), mock.patch.object(senado, "C", Path(tmp) / "senado"), \
                    mock.patch.object(senado, "log", lambda *a: None), mock.patch.object(atividade, "C", Path(tmp) / "atividade"), \
                    mock.patch.object(atividade, "SAIDA", Path(tmp) / "saida"), mock.patch.object(atividade, "log", lambda *a: None), \
                    mock.patch.object(atividade, "dormir", lambda *a: None), \
                    mock.patch.object(atividade, "dias_de_sessao", lambda leitura: [date(2026, 12, 15), date(2026, 12, 16)]):
                for etapa, rodar_etapa in (
                        ("camara", lambda: camara._em_paralelo(lambda t: camara._pagina(t, "verba-gabinete"), [1, 2, 3], "verba")),
                        ("senado", senado.senadores),
                        ("atividade", lambda: (atividade._FALHAS.clear(), atividade.camara_presenca(None),
                                               atividade._FALHAS and (_ for _ in ()).throw(atividade.erro_das_falhas())))):
                    gravado = {}
                    with mock.patch.object(onde, "ler", lambda lugar: {}), mock.patch.object(onde, "LUGAR", "exterior"), \
                            mock.patch.object(onde, "_gravar", lambda lugar, dados: gravado.update(dados)), \
                            mock.patch.dict(os.environ, {"ETAPAS": ""}):
                        try:
                            with onde.registrar("federal", etapa):
                                rodar_etapa()
                        except Exception:  # noqa: BLE001 - a etapa falha, como em 22/12
                            pass
                    item = gravado.get(f"federal/{etapa}") or {}
                    with mock.patch.object(onde, "ler", lambda lugar, item=item: {f"federal/{etapa}": item}):
                        caminho[etapa] = (item.get("ultimo_erro", ""), onde.repetir(etapa)[0])
        finally:
            limpar_origens()
            atividade._FALHAS.clear()
    for etapa in ("camara", "senado", "atividade"):
        erro, pode = caminho.get(etapa, ("", None))
        caso(f"robots.txt sem resposta, {etapa}: o erro anotado traz o tipo e a segunda tentativa pode repetir ({erro[:90]!r})",
             pode is True and "prazo da conexão esgotado" in erro and "tipo desconhecido" not in erro)
    caso("robots.txt sem resposta: só os robots.txt foram pedidos", bool(pedidos) and all(u.endswith("/robots.txt") for u in pedidos))
    # a falha da segunda tentativa fica marcada; a da rodada normal tira a marca; o sucesso também
    with mock.patch.dict(os.environ, {"ETAPAS": "camara senado"}):
        item = {"ultima_tentativa": "2026-12-30T10:00:00", "falhas": 2}
        onde._falhou(item, sem_resposta)
    caso("segunda tentativa: a falha dela fica marcada com a data", item.get("segunda_tentativa") == "2026-12-30T10:00:00"
         and item["ultima_falha"] == "2026-12-30T10:00:00" and item["falhas"] == 3)
    with mock.patch.dict(os.environ, {"ETAPAS": ""}):
        item2 = {**item, "ultima_tentativa": "2027-01-05T15:00:00"}
        onde._falhou(item2, sem_resposta)
    caso("segunda tentativa: a falha da rodada normal tira a marca (a falha nova pode ser repetida)", "segunda_tentativa" not in item2)
    gravado = {}
    with mock.patch.object(onde, "ler", lambda lugar: {"federal/camara": {**item}}), \
            mock.patch.object(onde, "_gravar", lambda lugar, dados: gravado.update(dados)), mock.patch.object(onde, "LUGAR", "exterior"):
        with onde.registrar("federal", "camara"):
            pass
    caso("segunda tentativa: o sucesso tira a marca", gravado["federal/camara"]["falhas"] == 0
         and "segunda_tentativa" not in gravado["federal/camara"])
    # pular: só as fontes dos grupos da rodada do Brasil passam para ela; as federais nunca (a rodada do Brasil não as lê)
    fora = {"falhas": 3, "ultima_tentativa": "2026-12-29T15:00:00", "ultimo_erro": sem_resposta}
    br = {"falhas": 0, "ultimo_sucesso": "2026-12-30T10:00:00", "ultima_tentativa": "2026-12-30T10:00:00"}
    tudo = {"exterior": {"federal/camara": fora, "assembleias/zz": fora}, "brasil": {"federal/camara": br, "assembleias/zz": br}}
    with mock.patch.object(onde, "ler", lambda lugar: tudo[lugar]), mock.patch.object(onde, "LUGAR", "exterior"), \
            mock.patch.object(onde, "log", lambda *a: None), mock.patch.object(onde, "_agora", lambda: "2026-12-31T10:00:00"), \
            mock.patch.object(onde, "datetime", mock.Mock(now=lambda: __import__("datetime").datetime(2026, 12, 31, 10),
                                                         fromisoformat=__import__("datetime").datetime.fromisoformat)):
        caso("pular: a Câmara lida do Mac depois de 2 falhas de fora continua no GitHub (a rodada do Brasil não lê a Câmara)",
             onde.pular("federal", "camara") is False)
        caso("pular: a fonte de Assembleia nas mesmas condições passa para a rodada do Brasil", onde.pular("assembleias", "zz") is True)
    # em dia: o último mês no site não basta; a fonte sem coleta certa há mais de 25 dias se lê de novo (Câmaras de BH e do Rio,
    # paradas de 02/10 a 12/2026 porque o último mês do site é o do subsídio da lei)
    velha = {"vereadores/bh": {"falhas": 0, "ultimo_sucesso": "2026-10-02T14:45:56"}, "vereadores/poa": {"falhas": 0, "ultimo_sucesso": "2026-12-15T13:25:49"}}
    with mock.patch.object(onde, "ler", lambda lugar: velha if lugar == "brasil" else {}), \
            mock.patch.object(onde, "_meses_no_site", ({"vereadores/bh": 202611, "vereadores/poa": 202611, "vereadores/rec": 202610}, 202611)), \
            mock.patch.object(onde, "datetime", mock.Mock(now=lambda: __import__("datetime").datetime(2026, 12, 29, 10),
                                                         fromisoformat=__import__("datetime").datetime.fromisoformat)):
        caso("em dia: com o último mês no site e coleta certa há 14 dias, a rodada do Brasil pula a fonte", onde.em_dia("vereadores/poa"))
        caso("em dia: com o último mês no site, mas sem coleta certa desde 02/10, a fonte se lê de novo", not onde.em_dia("vereadores/bh"))
        caso("em dia: sem o último mês no site, a fonte se lê", not onde.em_dia("vereadores/rec"))
    agora = __import__("datetime").datetime(2026, 12, 25, 8)
    caso("situação: fonte sem coleta certa há mais de 40 dias não aparece como ok (BH, desde 02/10)",
         "sem coleta certa desde 02/10/2026" in (situacao.sem_coleta_recente("2026-10-02T14:45:56", agora) or "")
         and situacao.sem_coleta_recente("2026-12-15T13:25:49", agora) is None and situacao.sem_coleta_recente(None, agora) is None)
    # a parte da base anterior que já tem a última leitura (a segunda tentativa que releu só o Senado) não é falha
    ba = {"motivo": "faltam camara_deputados.json", "dados_de": "2026-12-29T18:40:00"}
    caso("situação: a parte anterior montada depois do último sucesso, sem falha, está em dia",
         situacao.parte_anterior_em_dia(ba, "2026-12-29T15:02:04", False))
    caso("situação: a parte anterior com a coleta falhando não está em dia", not situacao.parte_anterior_em_dia(ba, "2026-12-29T15:02:04", True))
    caso("situação: a parte anterior de antes do último sucesso (erro ao montar) não está em dia",
         not situacao.parte_anterior_em_dia({**ba, "dados_de": "2026-12-22T19:00:00"}, "2026-12-29T15:02:04", False))
    caso("situação: sem sucesso anotado, a parte anterior não está em dia", not situacao.parte_anterior_em_dia(ba, None, False))


def _viagens_sem_resposta(caso):
    """24/12/2026: a consulta de um mês já lido que não responde fica com a leitura anterior (com aviso); o mês nunca lido que
    não responde é falha; o 403 não se repete nem usa a leitura anterior (viagens_governadores.comum.obter)."""
    import json as json_mod
    import os
    import tempfile
    import requests
    from pathlib import Path
    from unittest import mock
    from .viagens_governadores import comum as vc

    class Sessao:
        def __init__(self, respostas):
            self.respostas, self.pedidos = list(respostas), 0

        def request(self, metodo, url, **kw):
            self.pedidos += 1
            r = self.respostas.pop(0)
            if isinstance(r, Exception):
                raise r
            return r

    def resposta(status, corpo=None):
        r = requests.Response()
        r.status_code, r._content, r.url = status, json_mod.dumps(corpo or {}).encode(), "https://x/api"
        return r

    lento = lambda: requests.exceptions.ReadTimeout("Read timed out. (read timeout=120)")
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "202609_131011_1.json"

        def obter(respostas, com_copia=True, limpar=True, mes=None):
            if limpar:
                vc._sem_resposta.clear()
                vc._anteriores.clear()
            arq.unlink(missing_ok=True)
            if com_copia:
                arq.write_text(json_mod.dumps({"data": [{"id": 1}], "totalPages": 1}), encoding="utf-8")
                velho = 1763300000  # 16/11/2025: passou do prazo de 5 dias
                os.utime(arq, (velho, velho))
            s, avisos = Sessao(respostas), []
            with mock.patch.object(vc, "_sessao", lambda: s), mock.patch.object(vc, "dormir", lambda x: None), \
                    mock.patch.object(vc, "log", lambda *a: None, create=True), mock.patch("coleta.onde.avisar", avisos.append):
                try:
                    return vc.obter("https://x/api?mes=9", arq, 5, **({"mes": mes} if mes else {})), s.pedidos, avisos, None
                except Exception as e:  # noqa: BLE001
                    return None, s.pedidos, avisos, e

        d, n, avisos, erro = obter([lento(), lento(), lento()])
        caso("viagens: mês já lido sem resposta fica com a leitura anterior, com aviso na situação",
             d == {"data": [{"id": 1}], "totalPages": 1} and n == 3 and erro is None and len(avisos) == 1
             and "fica a leitura de" in avisos[0])
        d, n, avisos, erro = obter([lento(), lento(), lento()], com_copia=False)
        caso("viagens: mês nunca lido sem resposta é falha", d is None and n == 3 and isinstance(erro, requests.exceptions.ReadTimeout))
        d, n, avisos, erro = obter([resposta(403)])
        caso("viagens: 403 não se repete e não usa a leitura anterior", d is None and n == 1 and isinstance(erro, requests.HTTPError)
             and not avisos)
        d, n, avisos, erro = obter([lento(), resposta(200, {"data": [{"id": 2}], "totalPages": 1})])
        caso("viagens: a resposta que vem na segunda tentativa vale e vai para o cache",
             d == {"data": [{"id": 2}], "totalPages": 1} and n == 2 and not avisos and erro is None
             and json_mod.loads(arq.read_text(encoding="utf-8"))["data"] == [{"id": 2}])
        # depois de um mês sem resposta, o outro mês já lido do mesmo site fica com a leitura anterior sem pedido; o mês nunca
        # lido é pedido, e a resposta tira o site da lista
        obter([lento(), lento(), lento()])
        d, n, avisos, erro = obter([], limpar=False)
        caso("viagens: o site que não respondeu não é pedido de novo para outro mês já lido", n == 0 and d is not None and len(avisos) == 1)
        d, n, avisos, erro = obter([resposta(200, {"data": [], "totalPages": 1})], com_copia=False, limpar=False)
        caso("viagens: o mês nunca lido é pedido mesmo assim, e a resposta tira o site da lista",
             n == 1 and d == {"data": [], "totalPages": 1} and "x" not in vc._sem_resposta)
        vc._sem_resposta.clear()

        # conexão cortada ou recusada é bloqueio, como o 403 (onde.bloqueio): um pedido só, sem a leitura anterior
        cortada = requests.exceptions.ConnectionError(
            "('Connection aborted.', ConnectionResetError(54, 'Connection reset by peer'))")
        cortada.__context__ = ConnectionResetError(54, "Connection reset by peer")
        d, n, avisos, erro = obter([cortada, lento(), lento()])
        caso("viagens: conexão cortada não se repete e não usa a leitura anterior",
             d is None and n == 1 and isinstance(erro, requests.exceptions.ConnectionError) and not avisos)
        recusada = requests.exceptions.ConnectionError(
            "HTTPSConnectionPool(host='x', port=443): Max retries exceeded (Caused by NewConnectionError("
            "'<urllib3.connection.HTTPSConnection>: Failed to establish a new connection: [Errno 61] Connection refused'))")
        d, n, avisos, erro = obter([recusada, lento(), lento()])
        caso("viagens: conexão recusada não se repete e não usa a leitura anterior",
             d is None and n == 1 and isinstance(erro, requests.exceptions.ConnectionError) and not avisos)
        vc._sem_resposta.clear()

        # o mês lido (o "até" do site) só avança se o último mês fechado foi lido de verdade (revisão de 24/12/2026: com a API
        # parada, todas as consultas ficavam com a leitura anterior, a coleta "dava certo" e o site dizia que leu até o mês novo)
        pasta = Path(tmp) / "viagens"
        pasta.mkdir()
        lidos = pasta / "lidos.json"

        def gravar(anteriores):
            lidos.write_text(json_mod.dumps({"SE": 202610}), encoding="utf-8")
            vc._anteriores[:] = list(anteriores)
            avisos = []
            with mock.patch.object(vc, "PASTA", pasta), mock.patch.object(vc, "LIDOS", lidos), \
                    mock.patch.object(vc, "ultimo_mes", lambda: 202611), mock.patch.object(vc, "gravar_linhas", lambda *a, **k: True), \
                    mock.patch.object(vc, "log", lambda *a: None, create=True), mock.patch("coleta.onde.avisar", avisos.append):
                n = vc.gravar("SE", [{"id": 1, "inicio": "2026-11-03", "diarias": 100.0}])
            return json_mod.loads(lidos.read_text(encoding="utf-8"))["SE"], n, avisos, list(vc._anteriores)

        ate, n, avisos, resto = gravar([])
        caso("viagens: tudo lido de verdade, o mês lido avança", ate == 202611 and n == 1 and not avisos)
        ate, n, avisos, resto = gravar([("https://x/api?mes=11", 202611)])
        caso("viagens: o último mês fechado com a leitura anterior segura o mês lido, com aviso",
             ate == 202610 and n == 1 and len(avisos) == 1 and "o mês lido fica em 202610" in avisos[0] and resto == [])
        ate, *_ = gravar([("https://x/api?mes=9", 202609)])
        caso("viagens: um mês anterior com a leitura anterior não segura o mês lido", ate == 202611)
        ate, *_ = gravar([("https://x/api?ano=2026", 202612)])
        caso("viagens: a consulta do ano corrente com a leitura anterior segura o mês lido (SP, DF)", ate == 202610)
        ate, *_ = gravar([("https://x/api?ano=2025", 202512)])
        caso("viagens: a consulta de um ano passado com a leitura anterior não segura o mês lido", ate == 202611)
        ate, *_ = gravar([("https://x/api/descricao", None)])
        caso("viagens: a consulta sem o mês, com a leitura anterior, segura o mês lido", ate == 202610)
        # obter + gravar: a leitura anterior do último mês fechado anota a consulta, e o mês lido fica
        vc._sem_resposta.clear()
        vc._anteriores.clear()
        d, n, avisos, erro = obter([lento(), lento(), lento()], mes=202611, limpar=False)
        anotada = list(vc._anteriores)
        ate, *_ = gravar(anotada)
        caso("viagens: a consulta do último mês que ficou com a leitura anterior segura o mês lido",
             d is not None and anotada == [("https://x/api?mes=9", 202611)] and ate == 202610)
        vc._sem_resposta.clear()
        vc._anteriores.clear()

    # coletar() conta as consultas com a leitura anterior por estado: a de um estado que falhou não segura o mês lido do seguinte
    import contextlib
    import types
    from . import viagens_governadores as vg
    vistos = []

    def falha(nomes):
        vc._anteriores.append(("https://a/api", None))
        raise RuntimeError("falhou depois de uma leitura anterior")

    def certo(nomes):
        vistos.append(list(vc._anteriores))
        return 0

    estados = {"AA": types.SimpleNamespace(coletar=falha), "BB": types.SimpleNamespace(coletar=certo)}
    with mock.patch.object(vg, "ESTADOS", estados), mock.patch.object(vg, "_curado", lambda: {"AA": {}, "BB": {}}), \
            mock.patch.object(vg, "nomes", lambda uf, e: set()), mock.patch.object(vg.onde, "pular", lambda *a: False), \
            mock.patch.object(vg.onde, "registrar", lambda *a: contextlib.nullcontext()), mock.patch.object(vg, "log", lambda *a: None):
        vg.coletar()
    caso("viagens: a leitura anterior de um estado não segura o mês lido do estado seguinte", vistos == [[]])
    vc._anteriores.clear()


def _verba_sp(caso):
    """25/12/2026: a Câmara de SP trocou o nome de um vereador, e os gastos com o nome antigo ficavam de fora (R$ 0)."""
    import tempfile
    from pathlib import Path
    from unittest import mock
    from .vereadores import comum as vc
    from .vereadores import sp

    # SP: a Câmara trocou o nome do vereador; os gastos antigos vêm com o nome antigo, que só a página guarda
    gab = pd.DataFrame({"gabinete": [47, 3], "codigo": [2206, 10], "vereador": ["PROFESSORA SILVIA FERRARO", "FULANO DE TAL"],
                        "inicio": ["2025-01-01", "2025-01-01"], "fim": ["", ""]})
    ver = pd.DataFrame({"codigo": [2206, 10], "nome": ["Professora Silvia Ferraro", "Fulano de Tal"],
                        "nome_cmsp": ["PROFESSORA SILVIA FERRARO", "FULANO DE TAL"], "nome_civil": ["", ""], "genero": ["F", "M"],
                        "eleito": ["eleito", "eleito"], "partido": ["PSOL", "X"],
                        "pagina": ["https://www.saopaulo.sp.leg.br/vereador/silvia-da-bancada-feminista/",
                                   "https://www.saopaulo.sp.leg.br/vereador/fulano-de-tal/"], "foto": ["", ""]})
    avisos = []
    with mock.patch.object(sp, "log", avisos.append):
        cod = sp.codigos_da_verba({"SILVIA DA BANCADA FEMINISTA", "PROFESSORA SILVIA FERRARO", "Fulano de Tal", "NINGUÉM AQUI"}, gab, ver)
    caso("SP: gasto com o nome antigo do vereador casa pelo endereço da página dele",
         cod.get("SILVIA DA BANCADA FEMINISTA") == 2206 and cod.get("PROFESSORA SILVIA FERRARO") == 2206 and cod.get("Fulano de Tal") == 10)
    caso("SP: gasto sem vereador fica de fora, com aviso no log", "NINGUÉM AQUI" not in cod and any("NINGUÉM AQUI" in a for a in avisos))
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp)
        gab.to_csv(pasta / "gabinetes.csv", index=False)
        ver.to_csv(pasta / "vereadores.csv", index=False)
        pd.DataFrame([(2025, 3, "SILVIA DA BANCADA FEMINISTA", "LOCAÇÃO DE MOVEIS E EQUIPAMENTOS", "", "Empresa A", 1000.0),
                      (2026, 8, "PROFESSORA SILVIA FERRARO", "LOCAÇÃO DE MOVEIS E EQUIPAMENTOS", "", "Empresa A", 500.0)],
                     columns=["ano", "mes", "vereador", "despesa", "cnpj_cpf", "fornecedor", "valor"]).to_csv(pasta / "despesas.csv", index=False)
        pd.DataFrame([(2025, 3, "SILVIA DA BANCADA FEMINISTA", "credito", 34706.25), (2026, 8, "PROFESSORA SILVIA FERRARO", "credito", 36018.75)],
                     columns=["ano", "mes", "vereador", "movimento", "valor"]).to_csv(pasta / "verba.csv", index=False)
        with mock.patch.object(sp, "PASTA", pasta), mock.patch.object(sp, "log", lambda *a: None):
            _, ps = sp.montar(vc.Tipos())
    silvia = next((x for x in ps if x["id"].endswith("-2206")), None)
    caso("SP: a verba de 2025 com o nome antigo entra na montagem (não fica R$ 0)",
         silvia is not None and abs(silvia["per"]["2025"]["c"] - 1000) < 0.01 and abs(silvia["per"]["2026"]["c"] - 500) < 0.01)

    # SP: com o nome novo, vereadores.csv ficou sem o TSE (gênero, nome civil e eleição vazios): a montagem acha a candidatura
    # pelo nome anterior do mesmo código (NOMES_ANTIGOS), e a página volta a dizer "Vereadora" com o nome civil (e os bens)
    tse_sp = pd.DataFrame([("SILVIA DA BANCADA FEMINISTA", "SILVIA ANDREA FERRARO", "PSOL", "F", "ELEITO POR QP"),
                           ("BELTRANA", "BELTRANA DE TAL", "X", "F", "ELEITO POR QP")],
                          columns=["nome_urna", "nome", "partido", "genero", "situacao"])
    with mock.patch.object(sp, "log", lambda *a: None):
        por_urna = {vc.normalizar_nome(r.nome_urna): r for r in tse_sp.itertuples()}
        t_novo = sp._no_tse_pelo_codigo(2206, "PROFESSORA SILVIA FERRARO", por_urna, tse_sp) if hasattr(sp, "_no_tse_pelo_codigo") else None
        t_outro = sp._no_tse_pelo_codigo(10, "PROFESSORA SILVIA FERRARO", por_urna, tse_sp) if hasattr(sp, "_no_tse_pelo_codigo") else "x"
    caso("SP: sem o nome de hoje no TSE, a candidatura sai pelo nome anterior do mesmo código, e só dele",
         t_novo is not None and t_novo.nome == "SILVIA ANDREA FERRARO" and t_outro is None)
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp)
        gab.to_csv(pasta / "gabinetes.csv", index=False)
        ver.assign(nome_civil=["", ""], genero=["", ""], eleito=["", ""]).to_csv(pasta / "vereadores.csv", index=False)
        tse_sp.to_csv(pasta / "candidatos_tse.csv", index=False)
        pd.DataFrame(columns=["ano", "mes", "vereador", "despesa", "cnpj_cpf", "fornecedor", "valor"]).to_csv(pasta / "despesas.csv", index=False)
        pd.DataFrame([(2026, 8, "PROFESSORA SILVIA FERRARO", "credito", 36018.75)],
                     columns=["ano", "mes", "vereador", "movimento", "valor"]).to_csv(pasta / "verba.csv", index=False)
        with mock.patch.object(sp, "PASTA", pasta), mock.patch.object(sp, "log", lambda *a: None):
            _, ps2 = sp.montar(vc.Tipos())
    s2 = next((x for x in ps2 if x["id"].endswith("-2206")), {})
    f2 = next((x for x in ps2 if x["id"].endswith("-10")), {})
    caso("SP (montagem): a vereadora renomeada volta a ter o cargo no feminino e o nome civil do TSE",
         s2.get("g") == "Vereadora" and s2.get("nc") == "SILVIA ANDREA FERRARO")
    caso("SP (montagem): quem não está no TSE com nenhum nome continua sem o nome civil do TSE (o nome da Câmara)",
         f2.get("nc") == "FULANO DE TAL" and f2.get("g") == "Vereador")

    # SP: a página de Silvia Ferraro passa a ter o nome novo: o nome antigo continua casando pela lista conferida
    ver_novo = ver.assign(pagina=["https://www.saopaulo.sp.leg.br/vereador/professora-silvia-ferraro/", ver.pagina[1]])
    with mock.patch.object(sp, "log", lambda *a: None):
        cod = sp.codigos_da_verba({"SILVIA DA BANCADA FEMINISTA"}, gab, ver_novo)
        sem_fixos = sp.codigos_da_verba({"SILVIA DA BANCADA FEMINISTA"}, gab, ver_novo, fixos={})
    caso("SP: o nome antigo casa pela lista conferida (NOMES_ANTIGOS) mesmo se a página trocar de endereço",
         cod.get("SILVIA DA BANCADA FEMINISTA") == 2206 and "SILVIA DA BANCADA FEMINISTA" not in sem_fixos)
    # SP: o mesmo endereço em dois códigos (dois vereadores com a mesma página): o nome não casa com nenhum dos dois, e vai
    # para a conferência como gasto sem dono
    dois = pd.DataFrame({"gabinete": [3, 9], "codigo": [10, 11], "vereador": ["FULANO", "CICRANO"], "inicio": ["2025-01-01"] * 2, "fim": [""] * 2})
    ver_dois = pd.DataFrame({"codigo": [10, 11], "pagina": ["https://www.saopaulo.sp.leg.br/vereador/fulano-de-tal/"] * 2})
    with mock.patch.object(sp, "log", lambda *a: None):
        cod2 = sp.codigos_da_verba({"FULANO DE TAL", "CICRANO"}, dois, ver_dois, fixos={})
    caso("SP: o mesmo endereço de página em dois códigos não casa com nenhum dos dois (o nome do gabinete continua casando)",
         "FULANO DE TAL" not in cod2 and cod2.get("CICRANO") == 11)
    desp_sd = pd.DataFrame([(2025, 3, "FULANO DE TAL JR", 800.0), (2025, 4, "FULANO DE TAL JR", -300.0), (2026, 1, "AMAURI SILVA", 0.0),
                            (2024, 12, "VELHO", 9000.0), (2026, 2, "CICRANO", 0.75)], columns=["ano", "mes", "vereador", "valor"])
    verba_sd = pd.DataFrame([(2025, 3, "AMAURI SILVA", 0.0)], columns=["ano", "mes", "vereador", "valor"])
    sd, pequenos = sp.sem_dono(desp_sd, verba_sd, {}, 202501)
    caso("SP: gasto sem dono de R$ 1.000 ou mais no mandato (a soma sem o sinal) vai para a meta; R$ 0 e mês de antes do mandato não",
         sd == ["FULANO DE TAL JR"])
    caso("SP: gasto sem dono abaixo de R$ 1.000 no mandato só vira aviso (não vai para a meta nem segura a cidade)",
         pequenos == ["CICRANO"] and sp.sem_dono(desp_sd, verba_sd, {"FULANO DE TAL JR": 1}, 202501) == ([], ["CICRANO"]))
    from . import conferir
    from .vereadores.comum import fora_dos_limites
    meta_sd = {"n": "São Paulo", "ultimo_mes": 202611, "vagas": 55, "verba_sem_dono": sd, "conferir_gastos": False}
    ch = [x for x in conferir.checagens_do_lugar("cid", "3550308", meta_sd, []) if "não casam" in x[0]]
    caso("SP: a conferência avisa o gasto sem dono (peso 3) e a trava da montagem fica com a parte anterior",
         len(ch) == 1 and ch[0][1] < ch[0][2] and ch[0][3] == 3 and any("não casam" in m for m in fora_dos_limites("cid", "3550308", meta_sd, []))
         and not conferir.checagem_verba_sem_dono("cid", "3550308", {"n": "São Paulo"}))


def _verba_rio(caso):
    """25/12/2026: os meses depois do último da tabela de combustível do Rio contavam como R$ 0 na média."""
    from .vereadores import comum as vc
    from .vereadores import rio_de_janeiro as rio

    # Rio: a tabela de combustível vai até um mês antes da folha; os meses seguintes não contam na média da verba
    tabela = pd.DataFrame([(2026, m, "Fulano", 0.0 if m == 3 else 6000.0) for m in (1, 2, 3)] + [(2026, 3, "Beltrano", 900.0)],
                          columns=["ano", "mes", "nome", "valor"])
    caso("Rio: o último mês da tabela de combustível é o último com algum valor (a linha de R$ 0 de quem não usou não atrapalha)",
         rio.ultimo_mes_da_tabela(tabela) == 202603)
    so_zeros = pd.concat([tabela, pd.DataFrame([(2026, 4, n, 0.0) for n in ("Fulano", "Beltrano")], columns=tabela.columns)])
    caso("Rio: um mês publicado só com R$ 0 não avança o último mês da tabela",
         rio.ultimo_mes_da_tabela(so_zeros) == 202603 and rio.ultimo_mes_da_tabela(so_zeros[so_zeros.valor == 0]) is None)
    caso("Rio: verba_ate quando a tabela acaba antes do último mês, e nada quando chega até ele",
         rio.verba_ate_da_tabela(202603, 202611) == {"verba_ate": 202603} and rio.verba_ate_da_tabela(202611, 202611) == {}
         and rio.verba_ate_da_tabela(None, 202611) == {})
    ver1 = pd.DataFrame([{"codigo": 1, "nome": "Ver A", "nome_civil": "", "partido": "", "genero": "M", "eleito": "eleito", "pagina": ""}])
    mand1 = pd.DataFrame([{"codigo": 1, "inicio": "2026-01-01", "fim": ""}])
    desp1 = pd.DataFrame([(2026, m, 1, "Combustível", "", "", 6000.0) for m in (1, 2, 3)],
                         columns=["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"])
    cfg1 = {"cod": 1, "n": "Teste", "uf": "XX", "casa": "Câmara", "inicio": 202601, "ultimo_mes": 202611, "subsidio": [[202601, 3100.0]]}
    meta1, ps1 = vc.montar(dict(cfg1, **rio.verba_ate_da_tabela(202603, 202611)), vc.Tipos(), ver1, mand1, despesas=desp1)
    b = ps1[0]["per"]["2026"]
    caso("Rio: com verba_ate, a média de 2026 é 6.000 por mês (3 meses), não 18.000/11",
         b["mc"] == 3 and abs(b["c"] / b["mc"] - 6000) < 0.01 and meta1.get("verba_ate") == 202603)


def _verba_se(caso):
    """25/12/2026: arquivo de um mês que é cópia do de outro (Alese, 05/2026) e meses sem ressarcimento publicado."""
    from unittest import mock
    from .assembleias import se

    # Sergipe: o arquivo pago em 05/2026 é cópia do de 04/2026
    linhas = []
    for pag, comp in ((202603, 202602), (202604, 202603), (202605, 202603)):
        linhas += [(pag, "Fulano", comp, 1, "Combustível", 1000.0 + (pag == 202603) * 10), (pag, "Beltrano", comp, 2, "Aluguel", 2500.0)]
    ver_se = pd.DataFrame(linhas, columns=["pagamento", "deputado", "competencia", "item", "descricao", "valor"])
    avisos = []
    with mock.patch.object(se, "log", avisos.append):
        rep = se.pagamentos_repetidos(ver_se)
    caso("Sergipe: o arquivo de um mês com as mesmas linhas de um mês anterior sai (fica o primeiro), com aviso",
         rep == {202605} and any("05/2026" in a and "04/2026" in a for a in avisos))
    outro = ver_se.copy()
    outro.loc[(outro.pagamento == 202605) & (outro.deputado == "Beltrano"), "valor"] = 2600.0
    with mock.patch.object(se, "log", lambda *a: None):
        caso("Sergipe: arquivo parecido, mas com um valor diferente, não sai", se.pagamentos_repetidos(outro) == set())
    caso("Sergipe: o último mês com o ressarcimento publicado é a competência mais recente",
         se.ultima_competencia(ver_se) == 202603 and se.ultima_competencia(ver_se.iloc[0:0]) is None)
    caso("Sergipe: sem aviso, a busca das cópias (na coleta) não escreve no log",
         se.pagamentos_repetidos(ver_se, avisar=False) == {202605})
    caso("Sergipe: ressarcimento em atraso só depois da última competência do deputado e nas 3 últimas competências",
         se.verba_em_atraso({1: {202512, 202601, 202602, 202603}, 2: {202601, 202602, 202603}, 3: set(range(202510, 202513)) | {202601, 202602, 202603}},
                            {1: {202512, 202601, 202602, 202603}, 2: {202601, 202602}, 3: {202510}}, 202603)
         == {2: [202603], 3: [202601, 202602, 202603]} and se.verba_em_atraso({1: {202603}}, {}, None) == {})
    # quem não usa o ressarcimento (Jorginho Araujo: nenhuma competência de jan a nov/2025) não fica à espera para sempre;
    # o deputado que acabou de assumir (menos de 3 meses na folha antes da janela) fica
    jorginho = {1: set(range(202501, 202512)), 2: {202508, 202509, 202510, 202511}}
    caso("Sergipe: sem competência nos 6 meses na folha antes da janela, continua R$ 0 (não fica à espera); o recém-chegado fica",
         se.verba_em_atraso(jorginho, {1: {202412}}, 202511) == {2: [202509, 202510, 202511]})

    # Sergipe: o arquivo marcado como cópia se baixa de novo a cada rodada, mesmo fora dos 2 últimos meses
    import tempfile
    from pathlib import Path as _P
    with tempfile.TemporaryDirectory() as tmp:
        baixados = []

        class _R:
            content = b"%PDF-1.4 novo"
        with mock.patch.object(se, "C", _P(tmp)), mock.patch.object(se, "_get", lambda u: baixados.append(u) or _R()):
            (_P(tmp) / "pdf").mkdir()
            (_P(tmp) / "pdf" / "ressarcimento_202605.pdf").write_bytes(b"%PDF-1.4 velho")
            _, novo1 = se._pdf("ressarcimento", 202605, "u1", recente=False)
            _, novo2 = se._pdf("ressarcimento", 202605, "u2", recente=False, sempre=True)
        caso("Sergipe: o PDF do cache não se baixa de novo fora dos 2 últimos meses, e o da cópia (sempre) se baixa",
             not novo1 and novo2 and baixados == ["u2"])

    # Sergipe pela montagem: a cópia sai, os meses depois da última competência não contam, e o deputado com o pagamento
    # atrasado fica com o mês à espera ("ve"), média de 45.000, e não 30.000 (Marcelo Sobral, competência 03/2026)
    with tempfile.TemporaryDirectory() as tmp:
        pasta = _P(tmp)
        folha = []
        for nome, lot in (("FULANO DE TAL", "GABINETE DO DEPUTADO FULANO"), ("BELTRANO DA SILVA", "GABINETE DO DEPUTADO BELTRANO")):
            for m in range(1, 7):
                folha.append({"ano": 2026, "mes": m, "nome": nome, "cargo": "Deputado", "lotacao": lot, "c01": 34774.64, "c02": 0.0,
                              "c03": 0.0, "c04": 0.0, "c05": 0.0, "c06": 0.0, "c07": 0.0, "c08": 0.0, "c09": 0.0, "c10": 34774.64})
        pd.DataFrame(folha).to_csv(pasta / "folha_deputados.csv", index=False)
        pd.DataFrame([{"ano": 2026, "mes": m, "lotacao": lot, "pessoas": 10, "rendimentos": 50000.0}
                      for m in range(1, 7) for lot in ("GABINETE DO DEPUTADO FULANO", "GABINETE DO DEPUTADO BELTRANO")]).to_csv(pasta / "gabinetes.csv", index=False)
        ress = [(202602, "Fulano", 202601, 1, "Combustível", 45000.0), (202603, "Fulano", 202602, 1, "Combustível", 45000.0),
                (202604, "Fulano", 202603, 1, "Combustível", 45000.0), (202605, "Fulano", 202603, 1, "Combustível", 45000.0),
                (202603, "Beltrano", 202601, 1, "Aluguel", 45000.0), (202603, "Beltrano", 202602, 1, "Aluguel", 45000.0)]
        # o pagamento de 05/2026 é cópia do de 04/2026 (só Fulano, competência 03/2026)
        pd.DataFrame(ress, columns=["pagamento", "deputado", "competencia", "item", "descricao", "valor"]).to_csv(pasta / "ressarcimento.csv", index=False)
        from .vereadores import comum as vc
        with mock.patch.object(se, "PASTA", pasta), mock.patch.object(se, "log", lambda *a: None), \
                mock.patch.object(se.comum, "tse_2022", lambda uf: {}), mock.patch.object(se.comum, "partido_2026", lambda uf: {}), \
                mock.patch.object(se.vc, "ultimo_mes_fechado", lambda: 202606):
            meta, ps = se.montar(vc.Tipos())
    por = {x["n"]: x for x in ps}
    f, b = por.get("Fulano", {}).get("per", {}).get("2026", {}), por.get("Beltrano", {}).get("per", {}).get("2026", {})
    caso("Sergipe (montagem): a cópia sai e os meses depois da última competência ficam fora (verba_ate 03/2026)",
         meta.get("verba_ate") == 202603 and abs(f.get("c", 0) - 135000) < 0.01 and f.get("mc") == 3 and not por["Fulano"].get("ve"))
    caso("Sergipe (montagem): o deputado com o pagamento atrasado fica com 03/2026 à espera (ve) e média de 45.000",
         por["Beltrano"].get("ve") == [202603] and b.get("mc") == 2 and abs(b["c"] / b["mc"] - 45000) < 0.01)


def _verba_do_fim(caso):
    """25/12/2026: os meses do fim em que a Casa ainda não publicou a verba de todos não contam como R$ 0 na média
    (vereadores.comum.verba_incompleta): sem verba de ninguém, a Casa ganha verba_ate; com a verba de só alguns, quem ainda
    não tem fica com o mês à espera ("ve", que a checagem das cadeiras não conta), e quem não usa a verba continua com R$ 0.
    Também (revisão de 25/12/2026): a Casa em que pouca gente usa a verba fica fora da regra; o mês do meio sem verba de
    ninguém fica como não publicado; quem acabou de assumir não fica com mês à espera antes de um mês já publicado; e o mês
    depois de ganha_ate sai da média do que vai para o bolso."""
    from .vereadores import comum as vc
    cols = ["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"]
    ver = pd.DataFrame([{"codigo": c, "nome": f"Pessoa {c}", "nome_civil": "", "partido": "", "genero": "M", "eleito": "eleito",
                         "pagina": ""} for c in range(1, 12)])
    mand = pd.DataFrame([{"codigo": c, "inicio": "2025-01-01", "fim": ""} for c in range(1, 12)])
    cfg = {"cod": 1, "n": "Teste", "uf": "XX", "casa": "Câmara", "inicio": 202501, "subsidio": [[202501, 3100.0]]}
    # 10 pessoas com verba todo mês de jan/2025 a jun/2026; a 11ª nunca usa a verba
    base = [(a, m, c, "Aluguel", "", "", 1000.0) for c in range(1, 11) for a, m in vc.meses(202501, 202606)]
    # a) ninguém tem verba depois de jun/2026 e a folha vai até ago/2026: a média vai até jun
    meta, ps = vc.montar(dict(cfg, ultimo_mes=202608), vc.Tipos(), ver, mand, despesas=pd.DataFrame(base, columns=cols))
    p1 = next(x for x in ps if x["id"].endswith("-1"))
    caso("verba do fim: sem verba de ninguém depois de jun/2026, a média de 2026 vai até jun (6 meses, não 8)",
         meta.get("verba_ate") == 202606 and p1["per"]["2026"]["mc"] == 6 and abs(p1["per"]["2026"]["c"] / p1["per"]["2026"]["mc"] - 1000) < 0.01)
    # b) jul/2026 com a verba de só 2 das 10 pessoas, numa Casa que publica a verba aos poucos (verba_aos_poucos): quem não
    # tem fica com jul à espera; quem tem conta jul
    parcial = base + [(2026, 7, c, "Aluguel", "", "", 1000.0) for c in (1, 2)]
    aos_poucos = dict(cfg, verba_aos_poucos=True)
    meta, ps = vc.montar(dict(aos_poucos, ultimo_mes=202607), vc.Tipos(), ver, mand, despesas=pd.DataFrame(parcial, columns=cols))
    por = {x["id"].rsplit("-", 1)[1]: x for x in ps}
    caso("verba do fim: mês com a verba de só 2 de 10: quem não tem fica com o mês à espera (ve, e não va), quem tem conta o mês",
         "verba_ate" not in meta and por["1"]["per"]["2026"]["mc"] == 7 and por["3"]["per"]["2026"]["mc"] == 6
         and por["3"].get("ve") == [202607] and not por["1"].get("ve") and not any(x.get("va") for x in ps)
         and meta.get("verba_completo") == 202606)
    caso("verba do fim: quem não teve verba nos seus 6 últimos meses continua com R$ 0 (sem mês à espera)",
         not por["11"].get("ve") and por["11"]["per"]["2026"]["mc"] == 7)
    # c) jul/2026 com 9 de 10: mês completo, nada muda
    quase = base + [(2026, 7, c, "Aluguel", "", "", 1000.0) for c in range(1, 10)]
    meta, ps = vc.montar(dict(aos_poucos, ultimo_mes=202607), vc.Tipos(), ver, mand, despesas=pd.DataFrame(quase, columns=cols))
    caso("verba do fim: mês com 9 de 10 está completo: R$ 0 de quem não lançou conta como sempre",
         "verba_ate" not in meta and not any(x.get("ve") for x in ps) and "verba_completo" not in meta)
    # d) o cfg que já diz o último mês (verba_ate) e os anos fora (verba_fora) não mudam
    meta, ps = vc.montar(dict(cfg, ultimo_mes=202608, verba_ate=202605), vc.Tipos(), ver, mand, despesas=pd.DataFrame(base, columns=cols))
    caso("verba do fim: o verba_ate do cfg vale", meta.get("verba_ate") == 202605)
    meta, ps = vc.montar(dict(cfg, ultimo_mes=202608, verba_fora=["2026"]), vc.Tipos(), ver, mand,
                         despesas=pd.DataFrame([x for x in base if x[0] == 2025], columns=cols))
    caso("verba do fim: ano inteiro fora (verba_fora) não ganha verba_ate", "verba_ate" not in meta)
    p1 = next(x for x in ps if x["id"].endswith("-1"))
    caso("verba do fim: os meses do ano de fora (verba_fora) não entram no divisor da verba, nem no mandato todo (Recife)",
         p1["per"]["leg"]["mc"] == 12 and p1["per"]["2026"]["mc"] == 0 and abs(p1["per"]["leg"]["c"] / p1["per"]["leg"]["mc"] - 1000) < 0.01)
    # e) o recesso: janeiro com menos gente que os meses anteriores, mas como no janeiro do ano anterior, está completo
    completo = getattr(vc, "ultimo_mes_completo", lambda *a: None)
    cont = {202501: 5, 202502: 10, 202503: 10, 202504: 10, 202505: 10, 202506: 10, 202507: 10, 202508: 10, 202509: 10,
            202510: 10, 202511: 10, 202512: 10, 202601: 5}
    caso("verba do fim: janeiro com a mesma gente do janeiro anterior não parece atraso", completo(cont, sorted(cont)) == 202601)
    cont2 = {**cont, 202601: 2}
    caso("verba do fim: janeiro bem abaixo do janeiro anterior é atraso", completo(cont2, sorted(cont2)) == 202512)
    # f) Casa em que pouca gente usa a verba (mediana de quem usa abaixo de 60% das cadeiras): a regra fica de fora (Belo Horizonte)
    meta, ps = vc.montar(dict(aos_poucos, ultimo_mes=202607, vagas=20), vc.Tipos(), ver, mand, despesas=pd.DataFrame(parcial, columns=cols))
    caso("verba do fim: com 10 de 20 cadeiras usando a verba, mês com menos gente não vira atraso",
         "verba_completo" not in meta and not any(x.get("ve") for x in ps))
    meta, ps = vc.montar(dict(aos_poucos, ultimo_mes=202607, vagas=11), vc.Tipos(), ver, mand, despesas=pd.DataFrame(parcial, columns=cols))
    caso("verba do fim: com 10 de 11 cadeiras usando a verba, a regra vale", meta.get("verba_completo") == 202606)
    # Casa que não publica aos poucos (Porto Alegre, 09/2026 no período eleitoral): o mês com menos gente é o que a fonte publicou
    meta, ps = vc.montar(dict(cfg, ultimo_mes=202607), vc.Tipos(), ver, mand, despesas=pd.DataFrame(parcial, columns=cols))
    por = {x["id"].rsplit("-", 1)[1]: x for x in ps}
    caso("verba do fim: sem verba_aos_poucos, mês com 2 de 10 não fica à espera (R$ 0 de quem não tem conta)",
         "verba_completo" not in meta and "verba_ate" not in meta and not any(x.get("ve") for x in ps)
         and por["3"]["per"]["2026"]["mc"] == 7)
    # g) mês do meio sem verba de ninguém: não publicado (verba_sem), fora da média; a exceção do cfg (Porto Velho) conta R$ 0
    meio = [x for x in base if (x[0], x[1]) != (2026, 3)]
    meta, ps = vc.montar(dict(cfg, ultimo_mes=202606), vc.Tipos(), ver, mand, despesas=pd.DataFrame(meio, columns=cols))
    p1 = next(x for x in ps if x["id"].endswith("-1"))
    caso("verba do fim: mês do meio sem verba de ninguém fica como não publicado (verba_sem) e fora da média",
         meta.get("verba_sem") == [202603] and p1["per"]["2026"]["mc"] == 5)
    meta, ps = vc.montar(dict(cfg, ultimo_mes=202606, verba_vazio_da_fonte=[202603]), vc.Tipos(), ver, mand,
                         despesas=pd.DataFrame(meio, columns=cols))
    p1 = next(x for x in ps if x["id"].endswith("-1"))
    caso("verba do fim: o mês vazio que é zero da fonte (verba_vazio_da_fonte) conta R$ 0", "verba_sem" not in meta and p1["per"]["2026"]["mc"] == 6)
    caso("verba do fim: meses vazios só entre o primeiro e o último com verba",
         vc.meses_vazios_no_meio({202502: 3, 202504: 2}, [202501, 202502, 202503, 202504, 202505]) == {202503})
    # h) quem acabou de assumir (menos de 3 meses até o completo): mês à espera só depois do último já publicado
    serie = lambda *xs: [(am, 3100.0, v, 0.0, 0, 30) for am, v in xs]
    caso("verba do fim: suplente que assumiu depois do completo, sem verba ainda: os meses dele ficam à espera",
         vc.meses_a_espera(serie((202607, 0.0), (202608, 0.0)), 202606, 202608) == {202607, 202608})
    caso("verba do fim: suplente novo com o mês seguinte já publicado: o mês sem verba antes dele é R$ 0 da fonte",
         vc.meses_a_espera(serie((202607, 0.0), (202608, 500.0)), 202606, 202608) == set())
    caso("verba do fim: quem usa a verba e tem jul publicado fica à espera só em ago",
         vc.meses_a_espera(serie((202605, 900.0), (202606, 900.0), (202607, 900.0), (202608, 0.0)), 202606, 202608) == {202608})
    caso("verba do fim: quem tem 3 meses ou mais até o completo sem verba nenhuma não fica à espera",
         vc.meses_a_espera(serie((202604, 0.0), (202605, 0.0), (202606, 0.0), (202607, 0.0)), 202606, 202607) == set())
    # i) ganha_ate (vale-alimentação do Rio publicado até antes da folha): os meses seguintes saem da média do bolso
    ganha = pd.DataFrame([(a, m, 1, "salario", 3000.0) for a, m in vc.meses(202601, 202604)]
                         + [(a, m, 1, "auxilio_alimentacao", 500.0) for a, m in vc.meses(202601, 202602)],
                         columns=["ano", "mes", "codigo", "categoria", "valor"])
    meta, ps = vc.montar(dict(cfg, inicio=202601, ultimo_mes=202604, ganha_ate=202602, ganha_falta="o vale-alimentação"), vc.Tipos(),
                         ver.iloc[:1], mand.iloc[:1], ganha=ganha)
    b = ps[0]["per"]["2026"]
    caso("verba do fim: com ganha_ate, a média do bolso fica com os meses do vale (3.500), e não 3.250",
         b["mg"] == 2 and abs((b["g"] - b.get("gf", 0)) / b["mg"] - 3500) < 0.01 and abs(b["g"] - 13000) < 0.01
         and meta.get("ganha_ate") == 202602 and meta.get("ganha_falta") == "o vale-alimentação"
         and abs(b.get("catsf", {}).get("salario", 0) - 6000) < 0.01 and abs(b.get("cf", 0)) < 0.01)
    # quem tomou posse depois do último vale publicado (Professor Marcelo Martins, Rio, 26/11/2026): sem nenhum mês na média, a
    # página diria R$ 0; ganha_ate não tira os meses dele (entram com o salário achado, sem o vale). No mandato, quem tem meses
    # antes de ganha_ate continua com os seguintes fora.
    try:
        cols_g = ["ano", "mes", "codigo", "categoria", "valor"]
        ganha2 = pd.DataFrame([(a, m, 1, "salario", 3000.0) for a, m in vc.meses(202601, 202604)]
                              + [(a, m, 1, "auxilio_alimentacao", 500.0) for a, m in vc.meses(202601, 202602)]
                              + [(2026, 4, 2, "salario", 1200.0)], columns=cols_g)
        mand_b = mand.iloc[:2].copy()
        mand_b.loc[mand_b.codigo == 2, "inicio"] = "2026-04-20"
        _, ps2 = vc.montar(dict(cfg, inicio=202601, ultimo_mes=202604, ganha_ate=202602, ganha_falta="o vale-alimentação"), vc.Tipos(),
                           ver.iloc[:2], mand_b, ganha=ganha2)
        novo = next(p_ for p_ in ps2 if str(p_["id"]).endswith("-2"))["per"]
        velho = next(p_ for p_ in ps2 if str(p_["id"]).endswith("-1"))["per"]["2026"]
        ok = (novo["2026"]["mg"] == 1 and not novo["2026"].get("gf") and abs(novo["2026"]["g"] - 1200) < 0.01
              and novo["leg"]["mg"] == 1 and velho["mg"] == 2)
    except Exception as e:  # noqa: BLE001
        print("   erro:", type(e).__name__, e)
        ok = False
    caso("verba do fim: quem só tem meses depois de ganha_ate fica com eles na média do bolso (sem o vale), e não sem média nenhuma; "
         "quem tem meses antes continua com os seguintes fora", ok)


def _cota_nao_listada(caso):
    """25/12/2026: a ALRS não lista o gabinete de 9 titulares na cota; os meses deles no cargo contavam como R$ 0. Com
    verba_listada, o mês no cargo fora da lista sai da média da verba e vai para o site em "vn" ("não publicados")."""
    from .vereadores import comum as vc
    cols = ["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"]
    ver = pd.DataFrame([{"codigo": c, "nome": f"Pessoa {c}", "nome_civil": "", "partido": "", "genero": "M", "eleito": "eleito",
                         "pagina": ""} for c in (1, 2, 3)])
    mand = pd.DataFrame([{"codigo": c, "inicio": "2026-01-01", "fim": ""} for c in (1, 2, 3)])
    desp = pd.DataFrame([(2026, m, 1, "Aluguel", "", "", 1000.0) for m in (1, 2, 3)], columns=cols)
    cfg = {"cod": 1, "n": "Teste", "uf": "XX", "casa": "Assembleia", "inicio": 202601, "ultimo_mes": 202603,
           "subsidio": [[202601, 3100.0]], "verba_listada": {1: [202601, 202602, 202603], 2: [202601, 202602, 202603], 3: []},
           "verba_listada_ate": 202603}
    _, ps = vc.montar(cfg, vc.Tipos(), ver, mand, despesas=desp)
    por = {x["id"].rsplit("-", 1)[1]: x for x in ps}
    caso("RS: quem a fonte nunca lista fica com os meses no cargo fora da média da verba (vn), sem R$ 0",
         por["3"].get("vn") == [202601, 202602, 202603] and por["3"]["per"]["2026"]["mc"] == 0 and por["3"]["per"]["2026"]["mg"] == 3)
    caso("RS: quem está na lista e não gastou continua com R$ 0 contado (sem vn)",
         not por["2"].get("vn") and por["2"]["per"]["2026"]["mc"] == 3)
    caso("RS: quem está na lista e gastou conta como sempre", not por["1"].get("vn") and por["1"]["per"]["2026"]["mc"] == 3)
    _, ps = vc.montar({k: v for k, v in cfg.items() if not k.startswith("verba_listada")}, vc.Tipos(), ver, mand, despesas=desp)
    caso("RS: sem verba_listada nada muda (outras Casas)", not any(x.get("vn") for x in ps))


def _conferencia_verba_ate(caso):
    """25/12/2026: na conferência dos gastos das capitais, o verba_ate automático (o último mês com verba de alguém) recua no
    máximo 2 meses antes do último mês; passou disso, a verba parou e o retrasado se confere como antes (dá o alerta)."""
    from . import conferir
    pessoas = [{"t": [[m, 1000.0, 500.0 if m <= 202607 else 0.0] for m in (202606, 202607, 202608, 202609, 202610, 202611)]}
               for _ in range(10)]
    base = {"n": "Teste", "ultimo_mes": 202611, "vagas": 10}
    mes = lambda c: conferir.checagem_gastos_capital("9999999", c, pessoas)[0]
    r1 = mes(dict(base, verba_ate=202607, verba_ate_auto=True))
    caso("conferência: verba automática parada há 4 meses confere o retrasado (out/2026) e dá o alerta",
         "10/2026" in r1[0] and r1[1] == 0 and r1[2] == 6)
    r2 = mes(dict(base, verba_ate=202607))
    caso("conferência: o verba_ate do módulo (a verba sai depois da folha) continua valendo", "07/2026" in r2[0] and r2[1] == 10)
    com_out = [{"t": [[m, 1000.0, 500.0 if m <= 202609 else 0.0] for m in (202608, 202609, 202610, 202611)]} for _ in range(10)]
    r3 = conferir.checagem_gastos_capital("9999999", dict(base, verba_ate=202609, verba_ate_auto=True), com_out)[0]
    caso("conferência: verba automática até 2 meses antes do último confere esse mês", "09/2026" in r3[0] and r3[1] == 10)


def _porto_velho_janeiro(caso):
    """25/12/2026: a exceção de jan/2026 de Porto Velho (verba liquidada em dezembro) é fixa; outro janeiro assim vira aviso."""
    from .vereadores import porto_velho
    fn = getattr(porto_velho, "janeiros_em_dezembro", None)
    if fn is None:
        caso("Porto Velho: janeiros_em_dezembro existe", False)
        return
    linhas = [(a, m, 1_100_000.0) for a, m in ((2025, x) for x in range(2, 13))] + [(2026, m, 1_100_000.0) for m in range(2, 13)]
    linhas = [(a, m, 2_300_000.0 if (a, m) in ((2025, 12), (2026, 12)) else v) for a, m, v in linhas] + [(2027, 2, 1_000_000.0)]
    verba = pd.DataFrame(linhas, columns=["ano", "mes", "valor"])
    caso("Porto Velho: jan/2027 sem verba e dez/2026 dobrado viram aviso; jan/2026 (já na exceção) não",
         fn(verba, [202601]) == [2027] and fn(verba, [202601, 202701]) == [])
    caso("Porto Velho: antes de sair um mês depois de janeiro, não há aviso", fn(verba[verba.ano < 2027], [202601]) == [])
    normal = verba.assign(valor=[1_100_000.0 if (a, m) == (2026, 12) else v for a, m, v in zip(verba.ano, verba.mes, verba.valor)])
    caso("Porto Velho: janeiro sem verba com dezembro normal não é o caso (fica como não publicado)", fn(normal, [202601]) == [])


def _releitura_vazios(caso):
    """25/12/2026: mês do meio que o robô leu sem ninguém (Aleam 09/2026) ou com a exportação incompleta (Porto Velho
    06/2026) se lê de novo, uma vez por semana."""
    import json as _json
    import tempfile
    from pathlib import Path as _P
    from .assembleias import am
    from .vereadores import portaltp
    res = pd.DataFrame([(2026, 8, 1, 1), (2026, 8, 2, 1), (2026, 9, 1, 0), (2026, 9, 2, 0), (2026, 10, 1, 1), (2026, 11, 1, 0)],
                       columns=["ano", "mes", "id", "achou"])
    caso("Aleam: mês antes do último com resumo, sem resumo de ninguém, se pede de novo (o último mês vazio não)",
         am.meses_sem_resumo(res) == {202609} and am.meses_sem_resumo(res.iloc[0:0]) == set())
    with tempfile.TemporaryDirectory() as tmp:
        pasta = _P(tmp)
        for m, n in ((202601, 93), (202602, 90), (202603, 95), (202604, 88), (202605, 91), (202606, 33), (202607, 40)):
            (pasta / f"liquidacoes_{m}.json").write_text(_json.dumps([{"i": i} for i in range(n)]))
        inc = portaltp.liquidacoes_incompletas(pasta, feitos={202601, 202602, 202603, 202604, 202605}, recentes=202607)
    caso("Porto Velho: exportação de liquidações com menos da metade de um mês comum se lê de novo (só mês antigo sem verba)",
         inc == {202606})


def _equipe_senado_segurada(caso):
    """25/12/2026: na montagem, enquanto a regra da equipe do Senado for a mesma, todo mês fechado que está na base do último
    commit fica como nela, subindo ou caindo (padronizar.segurar_equipe_senado): a releitura com o cache folha_v4 perdido e a
    lista de comissionados de hoje perde quem saiu e põe na cadeira nova quem mudou de gabinete (contaria duas vezes). O mês
    fechado que falta nessa base entra pela releitura, com aviso; sem a base (git show falhou), log e aviso na situação."""
    import gzip
    import json
    import tempfile
    from datetime import date
    from pathlib import Path
    from unittest import mock
    seg_fn = getattr(padronizar, "segurar_equipe_senado", None)
    if seg_fn is None or "hoje" not in seg_fn.__code__.co_varnames[:seg_fn.__code__.co_argcount]:
        caso("Senado: a equipe dos meses fechados fica como na base do último commit (função ausente ou antiga)", False)
        return
    hoje = date(2026, 12, 25)  # meses fechados: até 10/2026 (a coleta ainda relê 11 e 12)
    col = ["id_senador", "ano", "mes", "valor", "pessoas"]
    # a base do último commit: cadeiras 1 a 4, de 01 a 11/2026, sem 06/2026 (o mês em que a parte do Senado falhou)
    ant = pd.DataFrame([(s, 2026, m, v, p) for s, v, p in ((1, 400_000.0, 40), (2, 300_000.0, 30), (3, 200_000.0, 20),
                                                           (4, 310_000.0, 31)) for m in range(1, 12) if m != 6], columns=col)
    # a releitura com o cache vazio e a lista de hoje: o 1 perde quem saiu (-40%) até 09; a equipe do 2 aparece no nome do 9
    # (Leila Barros e Leany Lemos); o 3 cai 5% em 03 e sobe 20% em 04; a da 4 vai para a 8, com menos gente; o 5 ganha o
    # assessor que veio de outra cadeira (já contado lá na base)
    novo = []
    for m in range(1, 12):
        novo.append((1, 2026, m, 400_000.0 * (0.6 if m <= 9 or m == 11 else 1), 24 if m <= 9 else 40))
        novo.append((9, 2026, m, 300_000.0, 30))
        novo.append((3, 2026, m, 200_000.0 * (0.95 if m == 3 else 1.2 if m == 4 else 1), 20))
        novo.append((8, 2026, m, 120_000.0, 12))
        novo.append((5, 2026, m, 50_000.0, 5))
    novo = pd.DataFrame(novo, columns=col)
    gab, info = seg_fn(novo, ant, hoje=hoje)
    v = {(int(r.id_senador), int(r.mes)): (round(float(r.valor), 2), int(r.pessoas)) for r in gab.itertuples()}
    linhas = lambda df, m: sorted((int(r.id_senador), round(float(r.valor), 2), int(r.pessoas)) for r in df[df.mes == m].itertuples())
    guardados = [m for m in range(1, 11) if m != 6]
    caso("Senado: todo mês fechado da base do último commit fica com as linhas dela (valor e pessoas de cada senador)",
         all(linhas(gab, m) == linhas(ant, m) for m in guardados))
    caso("Senado: no mês fechado, a releitura que cai (quem saiu fora da lista de hoje) não muda nada",
         all(v.get((1, m)) == (400_000.0, 40) for m in guardados))
    caso("Senado: no mês fechado, a releitura que sobe (20%) também não muda nada", v.get((3, 4)) == (200_000.0, 20)
         and v.get((3, 3)) == (200_000.0, 20))
    caso("Senado: o assessor que passou para outra cadeira não conta duas vezes no mês fechado (a cadeira nova não ganha)",
         all((5, m) not in v and (8, m) not in v and (9, m) not in v for m in guardados))
    caso("Senado: o mês fechado que falta na base do último commit entra pela releitura e vai para o aviso",
         linhas(gab, 6) == linhas(novo, 6) and info["novos"] == [202606])
    caso("Senado: os 2 últimos meses (ainda relidos pela coleta) vêm da releitura", linhas(gab, 11) == linhas(novo, 11)
         and len(gab[gab.mes == 11]) == 5)
    dif = info["diferentes"]
    tot = lambda df, ms: float(df[df.mes.isin(ms)].valor.sum())
    caso("Senado: as diferenças da releitura vêm na lista, por senador e mês, com o valor da base e o da releitura",
         len(dif) == 8 + 9 * 5 + 2 and set(dif.id_senador) == {1, 2, 3, 4, 5, 8, 9}
         and abs(float((dif.valor_novo - dif.valor_anterior).sum()) - (tot(novo, guardados) - tot(ant, guardados))) < 0.01)
    gab2, info2 = seg_fn(novo, None, hoje=hoje)
    caso("Senado: sem a base anterior, nada é segurado", len(info2["diferentes"]) == 0 and len(gab2) == len(novo)
         and abs(float(gab2.valor.sum()) - float(novo.valor.sum())) < 0.01)
    gab3, info3 = seg_fn(ant, ant, hoje=hoje)
    caso("Senado: a releitura igual à base não gera aviso", padronizar._resumo_segurada(info3) == {} and len(gab3) == len(ant))
    resumo = padronizar._resumo_segurada(info)
    caso("Senado: o resumo para os metadados (meses, senadores, diferença, maiores e meses novos)",
         resumo.get("meses") == 9 and resumo.get("senadores") == 7 and resumo.get("novos") == [202606]
         and resumo["maiores"][0][0] in ("sen-2", "sen-4", "sen-9") and padronizar._resumo_segurada(info2) == {})

    # de ponta a ponta: a base do último commit (lancamentos, equipe e metadados) e o bruto da releitura
    def lanc_gz(df):
        l = df.assign(id_politico="sen-" + df.id_senador.astype(str), categoria="assessores_gabinete")
        return gzip.compress(l[["id_politico", "ano", "mes", "categoria", "valor"]].to_csv(index=False).encode())
    def equipe_csv(df):
        return df.assign(id_politico="sen-" + df.id_senador.astype(str), cne=0)[["id_politico", "ano", "mes", "pessoas", "cne"]].to_csv(index=False).encode()
    def rodar(regra, sem_head=False):
        head = {"dados/processados/lancamentos.csv.gz": lanc_gz(ant), "dados/processados/equipe.csv": equipe_csv(ant),
                "dados/processados/metadados.json": json.dumps({"senado_equipe": regra} if regra else {}).encode()}
        logs = []
        with tempfile.TemporaryDirectory() as d:
            novo.to_csv(Path(d) / "senado_assessores_gabinete.csv", index=False)
            with mock.patch.object(padronizar, "BRUTOS", Path(d)), \
                    mock.patch.object(padronizar, "_do_head", (lambda c: None) if sem_head else head.get), \
                    mock.patch.object(padronizar, "log", lambda *a: logs.append(" ".join(map(str, a)))), \
                    mock.patch.object(padronizar, "hoje_brasil", lambda: hoje):
                padronizar._EQUIPE_SENADO.clear()
                g = padronizar._gab_senado()
                r = padronizar._resumo_segurada(padronizar._EQUIPE_SENADO["info"])
                padronizar._EQUIPE_SENADO.clear()
        return g, r, logs
    g4, r4, _ = rodar(None)
    g5, r5, _ = rodar(padronizar.REGRA_EQUIPE_SENADO)
    g6, r6, _ = rodar("outra_regra")
    g7, r7, l7 = rodar(None, sem_head=True)
    caso("Senado: a montagem fica com a base do último commit (sem a regra anotada ou com a mesma regra)",
         r4.get("meses") == 9 and r5.get("meses") == 9 and abs(float(g4.valor.sum()) - float(gab.valor.sum())) < 0.01)
    caso("Senado: com outra regra na base do último commit (a regra mudou de propósito), tudo vem da releitura",
         r6 == {} and abs(float(g6.valor.sum()) - float(novo.valor.sum())) < 0.01)
    caso("Senado: sem a base do último commit (git show falhou), tudo vem da releitura, com linha no log e aviso nos metadados",
         bool(r7.get("sem_head")) and any("ATENÇÃO Senado" in x for x in l7)
         and abs(float(g7.valor.sum()) - float(novo.valor.sum())) < 0.01)
    from . import situacao
    av = situacao.aviso_equipe_senado(r7) if hasattr(situacao, "aviso_equipe_senado") else []
    av4 = situacao.aviso_equipe_senado(r4) if hasattr(situacao, "aviso_equipe_senado") else []
    caso("Senado: a situação avisa quando a equipe ficou sem a proteção, quando a releitura difere e quando entra mês novo",
         len(av) == 1 and "sem a proteção" in av[0] and len(av4) == 2 and "9 meses fechados" in av4[0] and "06/2026" in av4[1])


def _lista_vista(caso):
    """25/12/2026: a lista de vereadores da Câmara (site_vereadores.csv) só traz quem está nela hoje; quem saiu (Leonardo
    Ângelo e Lucas Ganem em BH, sem nome no TSE de 2024) ficava sem partido ou com o da eleição. lista_vista.csv guarda o
    último nome e o último partido que a lista mostrou, e a montagem de BH, Goiânia, João Pessoa, Natal e Teresina usa esse
    partido para quem saiu, antes do da eleição."""
    import tempfile
    from pathlib import Path
    from unittest import mock
    from .vereadores import comum as vc
    juntar = getattr(vc, "juntar_lista_vista", None)
    if juntar is None or not hasattr(vc, "guardar_lista_vista") or not hasattr(vc, "vistos_fora_da_lista"):
        caso("lista vista: quem saiu da lista da Câmara fica com o último partido que ela mostrou (funções ausentes)", False)
        return
    l1 = pd.DataFrame([{"pagina": "/a", "nome": "Fulano", "partido": "AAA"}, {"pagina": "/b", "nome": "Beltrana", "partido": "BBB"},
                       {"pagina": "/c", "nome": "Sicrano", "partido": "-"}])
    l2 = pd.DataFrame([{"pagina": "/b", "nome": "Beltrana", "partido": "CCC"}, {"pagina": "/d", "nome": "Novo", "partido": "DDD"}])
    v = juntar(juntar(None, l1, "pagina"), l2, "pagina")
    d = {r.chave: (r.nome, r.partido) for r in v.itertuples()}
    caso("lista vista: quem saiu fica com o último partido; quem está na lista de hoje, com o de hoje; '-' não é partido",
         d == {"/a": ("Fulano", "AAA"), "/b": ("Beltrana", "CCC"), "/d": ("Novo", "DDD")})
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp)
        grava = lambda df, arq, **k: (df.to_csv(arq, index=False), True)[1]
        with mock.patch.object(vc, "gravar_csv", grava):
            vazio = vc.vistos_fora_da_lista(pasta, l2, "pagina")
            vc.guardar_lista_vista(pasta, l1, "pagina")
            vc.guardar_lista_vista(pasta, l2, "pagina")
            fora = vc.vistos_fora_da_lista(pasta, l2, "pagina")
            antes = (pasta / vc.LISTA_VISTA).read_text()
            vc.guardar_lista_vista(pasta, l2, "pagina")
            depois = (pasta / vc.LISTA_VISTA).read_text()
        caso("lista vista: gravada antes da lista de hoje, devolve só quem saiu, com o último partido; sem o arquivo, ninguém",
             len(vazio) == 0 and list(zip(fora.chave, fora.nome, fora.partido)) == [("/a", "Fulano", "AAA")] and antes == depois)
    # as cinco Câmaras usam o partido de quem saiu da lista (antes do da eleição) e gravam a lista vista antes da de hoje
    import inspect
    from .vereadores import belo_horizonte, goiania, joao_pessoa, natal, teresina
    usam = all("vistos_fora_da_lista" in inspect.getsource(m.montar) and "guardar_lista_vista" in inspect.getsource(m)
               for m in (belo_horizonte, goiania, joao_pessoa, natal, teresina))
    caso("lista vista: BH, Goiânia, João Pessoa, Natal e Teresina gravam a lista vista e usam o último partido de quem saiu", usam)


def _viagens_sem_cpf(caso):
    """25/12/2026: no arquivo de viagens do Portal, as de Simone Tebet ("SIMONE NASSAR TEBET"; no SIAPE, "... TEBET ROCHA"),
    Margareth Menezes e José Guimarães vêm sem CPF, e ficavam sem nenhuma viagem. A viagem sem CPF casa só pela lista conferida
    (VIAGENS_SEM_CPF: nome exato, órgão e mês no cargo); a de nome parecido fora dela vira aviso, com o nome e o órgão; com CPF,
    só o CPF e o nome iguais. O órgão abreviado do cadastro casa com o da viagem. O ano anota quem tem linha ("com_linha"), e o
    site diz que o Portal não traz viagens em nome de quem não tem (vsr), em vez de R$ 0."""
    import io as io_v
    import json as json_v
    import tempfile
    import zipfile as zipfile_v
    from pathlib import Path as P_v
    from unittest import mock
    from . import executivo as ex_v, util as util_v
    cab = ["IDENTIFICADOR DO PROCESSO DE VIAGEM", "SITUACAO", "NOME DO ORGAO SUPERIOR", "NOME ORGAO SOLICITANTE", "CPF VIAJANTE",
           "NOME", "CARGO", "PERIODO - DATA DE INICIO", "VALOR DIARIAS", "VALOR PASSAGENS", "VALOR DEVOLUCAO", "VALOR OUTROS GASTOS"]
    plan, unid = "Ministério do Planejamento e Orçamento", "Ministério do Planejamento e Orçamento - Unidades com vínculo direto"
    saude = "Ministério da Saúde - Unidades com vínculo direto"

    def linha(i, nome, cpf, orgao, data, diarias, situacao="Realizada", superior=plan):
        return [str(i), situacao, superior, orgao, cpf, nome, "", data, f"{diarias:.2f}".replace(".", ","), "100,00", "0,00", "0,00"]
    linhas = [
        linha(1, "SIMONE NASSAR TEBET", "", unid, "10/03/2026", 1000.0),                      # da lista: casa
        linha(2, "SIMONE NASSAR TEBET", "", unid, "10/04/2026", 500.0, "Não realizada"),      # casa, mas não conta
        linha(3, "SIMONE NASSAR TEBET", "", saude, "10/03/2026", 700.0, superior="Ministério da Saúde"),  # outro órgão
        linha(4, "SIMONE NASSAR TEBET", "", unid, "10/03/2027", 800.0),                       # fora do cargo
        linha(5, "SIMONE NASSAR TEBET ROCHA", "***.999.888-**", unid, "10/03/2026", 900.0),   # outro CPF
        linha(6, "MARIA SIMONE NASSAR TEBET", "", unid, "10/03/2026", 600.0),                 # outro nome
        linha(7, "JOAO DA SILVA", "", unid, "10/03/2026", 400.0),                             # dois candidatos
        linha(8, "FULANO DE TAL", "***.111.222-**", "Presidência da República", "05/05/2026", 300.0, superior="Presidência da República"),
        linha(9, "CICRANO PEREIRA LIMA", "", saude, "10/06/2026", 250.0, superior="Ministério da Saúde"),  # parecido, fora da lista
    ]
    buf = io_v.BytesIO()
    with zipfile_v.ZipFile(buf, "w") as z:
        z.writestr("2026_Viagem.csv", "\n".join(";".join(f'"{c}"' for c in l) for l in [cab] + linhas).encode("latin1"))
    quem = {("***.123.456-**", "SIMONE NASSAR TEBET ROCHA"): "10", ("***.111.222-**", "FULANO DE TAL"): "20",
            ("***.333.444-**", "JOAO DA SILVA SANTOS"): "30", ("***.555.666-**", "JOAO DA SILVA SOUZA"): "40",
            ("***.777.888-**", "BELTRANO DE SOUZA"): "50", ("***.999.000-**", "CICRANO PEREIRA LIMA ALVES"): "60"}
    plan_siape = "MINISTERIO DO PLANEJAMENTO E ORCAMENTO"
    pessoas = {"10": {"meses": {202601, 202602, 202603, 202604, 202605, 202606}, "orgaos": {plan_siape}},
               "20": {"meses": {202605}, "orgaos": {"PRESIDENCIA DA REPUBLICA"}},
               "30": {"meses": {202603}, "orgaos": {plan_siape}}, "40": {"meses": {202603}, "orgaos": {plan_siape}},
               "50": {"meses": set(range(202601, 202613)), "orgaos": {"MINISTERIO DA SAUDE"}},
               "60": {"meses": {202606}, "orgaos": {"MINISTERIO DA SAUDE"}}}
    lista = {"10": [("SIMONE NASSAR TEBET", plan)]}
    gravados_antes = dict(util_v._gravados)
    avisos_parecidos, logs_v = [], []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = P_v(tmp)
        try:
            with mock.patch.object(ex_v, "C", tmp), mock.patch.object(ex_v, "_baixar_zip", lambda c, tentativas=3: zipfile_v.ZipFile(io_v.BytesIO(buf.getvalue()))), \
                    mock.patch.object(ex_v, "log", lambda *a: logs_v.append(" ".join(map(str, a)))), \
                    mock.patch("coleta.util._arquivo_gravados", lambda: tmp / "gravados.json"), mock.patch.object(ex_v, "VIAGENS_SEM_CPF", lista, create=True), mock.patch("coleta.onde.avisar", avisos_parecidos.append):
                import inspect as inspect_v
                extra = (pessoas,) if "pessoas" in inspect_v.signature(ex_v._viagens).parameters else ()
                saida = ex_v._viagens(2026, quem, set(f"{c}|{n}" for c, n in quem), *extra)
                gravado = json_v.loads((tmp / "viagens_2026.json").read_text(encoding="utf-8"))
                (tmp / "viagens_2025.json").write_text(json_v.dumps({"quem": [], "linhas": [], "com_linha": ["20"]}), encoding="utf-8")
                (tmp / "viagens_2024.json").write_text(json_v.dumps({"quem": [], "linhas": []}), encoding="utf-8")
                fn_sr, fn_av = getattr(ex_v, "viagens_sem_registro", None), getattr(ex_v, "_avisar_sem_viagem", None)
                sem_reg = {i: fn_sr(i, {202401, 202503, 202603}) for i in ("10", "20", "50")} if fn_sr else None
                avisos = []
                with mock.patch("coleta.onde.avisar", avisos.append):
                    if fn_av:
                        fn_av({i: {"nome": f"PESSOA {i}", "meses": sorted(pessoas[i]["meses"])} for i in pessoas}, [2026])
        except Exception as e:
            print("   erro:", type(e).__name__, e)
            caso("Viagens sem CPF: a regra nova roda", False)
            return
        finally:
            util_v._gravados.clear()
            util_v._gravados.update(gravados_antes)
    por_id = {}
    for l in saida:
        t = por_id.setdefault(l["id"], [0, 0.0])
        t[0] += l["viagens"]
        t[1] += l["diarias"] + l["passagens"]
    caso("Viagens sem CPF: a da lista conferida (nome exato, órgão, mês no cargo) casa (Tebet: 1 viagem realizada, R$ 1.100); "
         "outro órgão, fora do cargo, outro CPF, outro nome, dois candidatos e o nome parecido fora da lista, não; com CPF, como antes",
         set(por_id) == {"10", "20"} and por_id["10"][0] == 1 and abs(por_id["10"][1] - 1100.0) < 0.01
         and por_id["20"][0] == 1 and abs(por_id["20"][1] - 400.0) < 0.01)
    caso("Viagens: o nome parecido fora da lista, no mês no cargo e no órgão, vira aviso só com quem é do governo, o órgão e o "
         "número de viagens; o nome da viagem (talvez de um servidor) fica só no log",
         len(avisos_parecidos) == 1 and "Cicrano Pereira Lima Alves, Ministério da Saúde" in avisos_parecidos[0]
         and "1 viagem" in avisos_parecidos[0] and '"CICRANO PEREIRA LIMA"' not in avisos_parecidos[0]
         and any('"CICRANO PEREIRA LIMA"' in l for l in logs_v))
    caso("Viagens: o ano anota quem tem alguma linha, realizada ou não (com_linha)", gravado.get("com_linha") == ["10", "20"])
    caso("Viagens: os anos no cargo sem nenhuma linha no arquivo vão para o site (vsr); o ano lido antes da anotação, não",
         sem_reg == {"10": ["2025"], "20": [], "50": ["2025", "2026"]})
    caso("Viagens: aviso na situação para quem tem 6 meses ou mais no cargo no ano e nenhuma linha (só Beltrano, 12 meses; os "
         "candidatos de 1 mês não)", len(avisos) == 1 and "Pessoa 50 em 2026 (12 meses no cargo)" in avisos[0]
         and "Pessoa 30" not in avisos[0])
    orgao = getattr(ex_v, "_mesmo_orgao", None)
    pares = [("Ministério do Desenvolvimento, Indústria, Comércio e Serviços - Unidades com vínculo direto", "MIN DESENVOLV IND COMERCIO E SERVICOS", True),
             ("Gabinete da Vice-Presidência da República", "VICE PRESIDENCIA DA REPUBLICA", True),
             ("Gabinete da Vice-Presidência da República", "PRESIDENCIA DA REPUBLICA", False),
             ("Ministério da Agricultura e Pecuária - Unidades com vínculo direto", "MIN DO DESENV AGR E AGRIC FAMILIAR", False),
             ("Ministério do Desenvolvimento Agrário e Agricultura Familiar", "MIN DO DESENV AGR E AGRIC FAMILIAR", True)]
    caso("Viagens: o órgão abreviado do cadastro casa com o da viagem; Vice-Presidência não é Presidência",
         orgao is not None and all(orgao([v], [o]) == e for v, o, e in pares))


def _rio_nunca_achado(caso):
    """25/12/2026: quem a folha da Câmara do Rio nunca achou (Professor Marcelo Martins, posse em 26/11/2026) ficava com o
    subsídio da lei pelos dias no cargo no mês parcial. A regra é a mesma para todos: o mês com só parte no cargo e sem
    contracheque fica fora do total e da média; o mês inteiro no cargo sem contracheque fica com o subsídio."""
    from unittest import mock
    from .vereadores import rio_de_janeiro as rj
    cc = pd.DataFrame([
        {"codigo": 1, "nome_civil": "ACHADO", "ano": 2026, "mes": 10, "rubrica": "subsidio", "valor": 27902.0},
        {"codigo": 1, "nome_civil": "ACHADO", "ano": 2026, "mes": 11, "rubrica": "nao_encontrado", "valor": 0.0},
        {"codigo": 2, "nome_civil": "NUNCA", "ano": 2026, "mes": 11, "rubrica": "nao_encontrado", "valor": 0.0},
        {"codigo": 2, "nome_civil": "NUNCA", "ano": 2026, "mes": 12, "rubrica": "nao_encontrado", "valor": 0.0},
    ])
    with mock.patch.object(rj, "_ler", lambda nome, **k: cc.copy() if nome == "contracheques.csv" else None), \
            mock.patch.object(rj, "log", lambda *a: None):
        f = rj._folha()
    caso("Rio: o \"nome não encontrado\" de quem a folha nunca achou entra como mês sem contracheque (o parcial fica fora do "
         "total; o inteiro, com o subsídio), como o de quem a folha achou em outro mês",
         f.get((2, 202611)) == {"nao_encontrado": 0.0} and f.get((2, 202612)) == {"nao_encontrado": 0.0}
         and f.get((1, 202611)) == {"nao_encontrado": 0.0} and f.get((1, 202610)) == {"subsidio": 27902.0}
         and rj._CATEGORIA_RUBRICA.get("nao_encontrado", "x") is None)


def _rio_combustivel_fora_do_cargo(caso):
    """25/12/2026: a tabela de combustível da Câmara do Rio é por nome do vereador e lança valor em meses em que ele não
    esteve no cargo nem um dia (pelos períodos da página de mandatos). Esse combustível fica fora da página dele, como o mês
    fora do mandato na Câmara dos Deputados; o mês com um dia no cargo fica. O log e a conferência (seção 6e, que vai para o
    Git) mostram só o número de pessoas, de meses e o total, sem nome nem código; a lista por pessoa fica no cache."""
    import inspect
    import json as _json
    import tempfile
    from datetime import date
    from pathlib import Path as _P
    from unittest import mock
    from . import conferir
    from .vereadores import rio_de_janeiro as rj
    faltam = [f for f in ("separar_fora_do_cargo", "combustivel_fora_do_cargo", "lista_fora", "resumo_fora", "registrar_fora")
              if not hasattr(rj, f)] + ([] if hasattr(conferir, "secao_combustivel_rio") else ["secao_combustivel_rio"])
    if faltam:
        caso(f"Rio: combustível em mês sem nenhum dia no cargo fica fora do site, sem nome no log (faltam {faltam})", False)
        return
    periodos = {1: [(date(2025, 1, 2), date(2026, 3, 30))], 2: [(date(2026, 3, 30), None)]}
    comb = pd.DataFrame([(1, 2026, 3, 5000.0), (1, 2026, 4, 5100.0), (1, 2026, 5, 5200.0), (2, 2026, 3, 10.0), (2, 2026, 4, 6000.0),
                         (2, 2026, 2, 7.0)], columns=["codigo", "ano", "mes", "valor"])
    dentro, fora = rj.separar_fora_do_cargo(comb, periodos)
    caso("Rio: o mês com um dia no cargo fica; o mês sem nenhum dia vai para fora (de quem saiu e de quem ainda não tinha entrado)",
         sorted(zip(dentro.codigo, dentro.mes)) == [(1, 3), (2, 3), (2, 4)] and sorted(zip(fora.codigo, fora.mes)) == [(1, 4), (1, 5), (2, 2)])
    arquivos = {"combustivel.csv": pd.DataFrame([(2026, 3, "Fulano Silva", 5000.0), (2026, 4, "Fulano Silva", 5100.0),
                                                 (2026, 5, "Fulano Silva", 5200.0), (2026, 4, "Beltrana Souza", 6000.0),
                                                 (2026, 2, "Beltrana Souza", 0.0)], columns=["ano", "mes", "nome", "valor"]),
                "mandatos.csv": pd.DataFrame([("1", "2025-01-02", "2026-03-30"), ("2", "2026-03-30", "")], columns=["codigo", "inicio", "fim"]),
                "vereadores.csv": pd.DataFrame([("1", "Fulano Silva"), ("2", "Beltrana Souza")], columns=["codigo", "nome"])}
    with mock.patch.object(rj, "_ler", lambda nome, **k: arquivos.get(nome).copy() if nome in arquivos else None):
        lista = rj.combustivel_fora_do_cargo()
    caso("Rio: a lista de quem teve combustível fora do cargo traz os meses e o total (R$ 0 não conta)",
         len(lista) == 1 and lista[0][0] == "Fulano Silva" and lista[0][2] == [202604, 202605] and abs(lista[0][3] - 10300.0) < 0.01)
    lista2 = lista + [("Beltrana Souza", 2, [202602], 7.0)]
    texto = rj.resumo_fora(lista2)
    caso("Rio: o texto da contagem diz pessoas, meses e total, sem nome nem código",
         texto.startswith("2 pessoa(s), 3 mês(es), R$ 10.307,00") and "Fulano" not in texto and "Beltrana" not in texto)
    logs = []
    with tempfile.TemporaryDirectory() as d, mock.patch.object(rj, "log", logs.append):
        arq = _P(d) / "cmrj" / "fora.json"
        rj.registrar_fora(lista2, arq)
        guardado = _json.loads(arq.read_text(encoding="utf-8"))
    caso("Rio: o log da montagem só conta (sem nome); a lista por pessoa vai para o arquivo do cache",
         len(logs) == 1 and "Fulano" not in logs[0] and "Beltrana" not in logs[0] and "2 pessoa(s)" in logs[0]
         and [x["nome"] for x in guardado["pessoas"]] == ["Fulano Silva", "Beltrana Souza"])
    caso("Rio: a lista por pessoa fica no cache, fora do Git", "cache" in rj.ARQ_FORA.parts)
    with mock.patch.object(rj, "combustivel_fora_do_cargo", lambda: lista2):
        secao = "\n".join(conferir.secao_combustivel_rio())
    caso("Rio: a seção 6e da conferência (no Git) só conta, sem nome",
         "6e." in secao and "2 pessoa(s)" in secao and "Fulano" not in secao and "Beltrana" not in secao)
    fonte = inspect.getsource(rj.montar)
    caso("Rio: a montagem tira do site o combustível fora do cargo e registra só a contagem",
         "separar_fora_do_cargo" in fonte and "registrar_fora" in fonte and "nomes_f" not in fonte)


def _mes_em_curso(caso):
    """25/12/2026: o último mês fechado de cada parte no Congresso (site.meses_fechados): os meses seguintes ficam fora da
    média por mês (até 12/2026, o mês em curso contava como um mês inteiro)."""
    from datetime import date
    from . import site
    meses = [a * 100 + m for a in (2025, 2026) for m in range(1, 13)]
    caso("mês em curso: com 23/12/2026, o último mês com os 90 dias do prazo da cota é ago/2026 (setembro, só em 30/12)",
         site._fechado_90(meses, date(2026, 12, 23)) == 202608 and site._fechado_90(meses, date(2026, 12, 29)) == 202608
         and site._fechado_90(meses, date(2026, 12, 30)) == 202609)
    caso("mês em curso: na virada do ano (20/01/2027), o último com os 90 dias é set/2026",
         site._fechado_90(meses + [202701], date(2027, 1, 20)) == 202609)
    # 10 pessoas com salário, cota e equipe de jan/2025 a nov/2026; em dez/2026, salário de 10 e equipe de 3 (um terço do mês);
    # em nov/2026, a cota de só 6
    ms = [m for m in meses if m <= 202612]
    linhas = [(f"p{i}", m // 100, m % 100, 1000.0, (1000.0 if m < 202612 or i < 3 else 0.0)) for i in range(10) for m in ms]
    mensal = pd.DataFrame(linhas, columns=["id_politico", "ano", "mes", "ganha", "equipe"])
    cota = pd.DataFrame([(f"p{i}", m // 100, m % 100, 500.0) for i in range(10) for m in ms if m < 202611 or (m == 202611 and i < 6)],
                        columns=["id_politico", "ano", "mes", "valor"])
    vazio = pd.DataFrame(columns=["id_politico", "ano", "mes", "valor"])
    f = site.meses_fechados(mensal, cota, vazio, date(2026, 12, 23))
    caso("mês em curso: salário completo em dez/2026 fecha; a equipe de dez com 3 de 10 não; a cota fecha pelos 90 dias (ago)",
         f == {"g": 202612, "e": 202611, "c": 202608})
    outros = pd.DataFrame([(f"p{i}", m // 100, m % 100, 200.0) for i in range(10) for m in ms if m < 202607],
                          columns=["id_politico", "ano", "mes", "valor"])
    f2 = site.meses_fechados(mensal, cota, outros, date(2026, 12, 23))
    caso("mês em curso: no Senado, os gastos do mandato fecham no menor entre a cota e os outros gastos", f2["c"] == 202606)
    # as duas versões da cota: pelo total (o último completo pela contagem e pelo total) e pelo prazo (também só até os 90 dias)
    try:
        ft = site.meses_fechados(mensal, cota, vazio, date(2026, 12, 23), cota_fecha="total")
        fp = site.meses_fechados(mensal, cota, vazio, date(2026, 12, 23), cota_fecha="prazo")
        ok_v = ft["c"] == 202610 and fp["c"] == 202608 and ft["g"] == fp["g"] == 202612
    except TypeError:
        ok_v = False
    caso("mês em curso: a cota pelo total fecha em out/2026 (nov com 6 de 10); pelo prazo, em ago/2026", ok_v)
    # o prazo de 90 dias conta do dia em que a cota foi lida, não do dia da montagem: a parte que deixou de ser lida não fecha
    # mês só porque o tempo passou (a 57ª, lida até 31/01/2027 e montada em junho, fica fechada em out/2026)
    try:
        dia = site.dia_da_leitura({"gerado_em": "2027-06-02T10:00:00",
                                   "base_anterior": {"camara": {"dados_de": "2027-01-31T22:00:00"}}}, "camara", date(2027, 6, 2))
        ok_d = (dia == date(2027, 1, 31)
                and site.dia_da_leitura({"gerado_em": "2026-12-29T15:00:00"}, "senado", date(2026, 12, 29)) == date(2026, 12, 29)
                and site.dia_da_leitura({"gerado_em": "2027-01-05T03:00:00"}, "camara", date(2027, 1, 4)) == date(2027, 1, 4)
                and site.dia_da_leitura({}, "camara", date(2027, 1, 4)) == date(2027, 1, 4)
                and site._fechado_90([202610, 202611, 202612, 202701], dia) == 202610
                and site._fechado_90([202610, 202611, 202612, 202701], date(2027, 6, 2)) == 202701)
    except AttributeError:
        ok_d = False
    caso("mês em curso: o prazo da cota conta do dia em que ela foi lida (a parte da base anterior não fecha mês só pela data)",
         ok_d)
    # virada do ano: em 20/01/2027, janeiro só com o salário de 4 de 10 não fecha
    jan = pd.concat([mensal, pd.DataFrame([(f"p{i}", 2027, 1, 1000.0, 0.0) for i in range(4)], columns=mensal.columns)])
    f3 = site.meses_fechados(jan, cota, vazio, date(2027, 1, 20))
    caso("mês em curso: na virada do ano, janeiro em curso não fecha (fica o de dezembro)", f3["g"] == 202612)
    # o período de uma pessoa: set a dez/2026, com salário fechado até nov, cota até ago e equipe até out; em dez, a ajuda de
    # custo (pagamento único, que o site já tira do "por mês") não entra em gf nem em catsf
    mm = pd.DataFrame([(2026, m, 46366.0 * (2 if m == 12 else 1), 40000.0 + m, 100000.0 + m) for m in (9, 10, 11, 12)],
                      columns=["ano", "mes", "ganha", "custa", "equipe"])
    cats = {(2026, 12, "ganha"): {"salario": 46366.0, "ajuda_de_custo": 46366.0}}
    for m in (9, 10, 11, 12):
        cats[(2026, m, "custa")] = {"cota_parlamentar": 40000.0 + m}
        cats[(2026, m, "equipe")] = {"assessores_gabinete": 100000.0 + m}
    em, extra = site.em_curso_do_periodo(mm, {"g": 202611, "c": 202608, "e": 202610}, lambda a, m, g: cats.get((a, m, g), {}))
    caso("mês em curso: gfv, cfv e efv são o valor dos meses depois do último fechado de cada parte, sem a ajuda de custo",
         abs(extra.get("gfv", 0) - 46366) < 0.01 and abs(extra.get("cfv", 0) - (160000 + 9 + 10 + 11 + 12)) < 0.01
         and abs(extra.get("efv", 0) - (200000 + 11 + 12)) < 0.01 and "ajuda_de_custo" not in extra.get("catsfv", {})
         and abs(extra.get("catsfv", {}).get("salario", 0) - 46366) < 0.01
         and abs(extra.get("catsfv", {}).get("assessores_gabinete", 0) - (200000 + 11 + 12)) < 0.01
         and list(em["g"]) == [False, False, False, True] and list(em["e"]) == [False, False, True, True] and em["c"].all())
    # revisão de 25/12/2026: os nomes não podem ser gf, cf e catsf (o app.js anterior os desconta de g e c e divide por mg e mc,
    # que continuam com os meses em curso); e o mês como ministro ("tudo junto") nunca fica em curso
    caso("mês em curso: os campos não usam os nomes gf, cf, ef e catsf", not {"gf", "cf", "ef", "catsf"} & set(extra))
    try:
        emm, extram = site.em_curso_do_periodo(mm, {"g": 202611, "c": 202608, "e": 202610},
                                               lambda a, m, g: cats.get((a, m, g), {}), forcar={202609, 202610})
        ok_m = (list(emm["c"]) == [False, False, True, True]
                and abs(extram.get("cfv", 0) - (80000 + 11 + 12)) < 0.01 and list(emm["e"]) == [False, False, True, True])
    except TypeError:
        ok_m = False
    caso("mês em curso: os meses como ministro (forcar) não ficam em curso no \"tudo junto\"", ok_m)
    em0, extra0 = site.em_curso_do_periodo(mm, None, lambda a, m, g: cats.get((a, m, g), {}))
    caso("mês em curso: sem os meses fechados (governo federal), nada fica de fora", extra0 == {} and not any(v.any() for v in em0.values()))


def _primeira_pagina_que_nao_abre(caso):
    """Leitura falsa (12/2026): a primeira página que não abria (em Roraima, qualquer das três partes) só ia para o log, a coleta
    saía como certa e a página de atualização mostrava o dia da rodada como o da última coleta (Câmaras de Aracaju e de Boa
    Vista, 22/12/2026). A coleta de verdade, dentro de onde.registrar, sem rede: a fonte falha, os arquivos gravados ficam
    iguais, a última coleta certa não avança e a situação mostra a falha."""
    import contextlib
    import hashlib
    import json
    import shutil
    import tempfile
    from pathlib import Path
    from unittest import mock

    import requests

    from . import onde, situacao, util
    from .assembleias import pa, rn, rr
    from .vereadores import aracaju, boa_vista
    from .vereadores import comum as vc

    class Fora:  # o site não responde
        def get(self, *a, **k):
            raise requests.ConnectionError("sem resposta (teste)")
        post = request = get

    def md5s(pasta):
        return {str(a.relative_to(pasta)): hashlib.md5(a.read_bytes()).hexdigest() for a in sorted(pasta.rglob("*")) if a.is_file()}

    certa = "2026-12-12T20:27:23"
    robos = [("vereadores", aracaju), ("vereadores", boa_vista), ("assembleias", pa), ("assembleias", rn), ("assembleias", rr)]
    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as pilha:
        tmp = Path(tmp)
        chaves = [onde.chave(g, m) for g, m in robos]
        (tmp / "coletas_exterior.json").write_text(json.dumps({ch: {"ultima_tentativa": certa, "falhas": 0, "ultimo_sucesso": certa}
                                                               for ch in chaves}), encoding="utf-8")
        for alvo, nome, valor in ((onde, "_arquivo", lambda lugar_: tmp / f"coletas_{lugar_}.json"), (onde, "LUGAR", "exterior"),
                                  (util, "_arquivo_eventos", lambda lugar_: tmp / f"recusas_{lugar_}.json"),
                                  (util, "_eventos", None), (util, "_fonte_atual", None), (util, "_recusas", [])):
            pilha.enter_context(mock.patch.object(alvo, nome, valor))
        for (g, m), ch in zip(robos, chaves):
            pasta = tmp / ch
            shutil.copytree(m.PASTA, pasta)
            for nome, valor in (("PASTA", pasta), ("_sessao", lambda: Fora()), ("log", lambda *a, **k: None),
                                ("dormir", lambda *a, **k: None), ("C", tmp / "cache" / ch), ("dado_velho", lambda *a, **k: True)):
                if hasattr(m, nome):
                    pilha.enter_context(mock.patch.object(m, nome, valor))
            antes = md5s(pasta)
            try:
                with onde.registrar(g, m):
                    m.coletar()
                erro = None
            except Exception as e:  # noqa: BLE001
                erro = e
            r = onde.ler("exterior").get(ch) or {}
            caso(f"{ch}: o site que não abre faz a fonte falhar, sem mexer no gravado nem na última coleta certa",
                 isinstance(erro, requests.ConnectionError) and r.get("falhas") == 1 and r.get("ultimo_sucesso") == certa
                 and (r.get("ultimo_erro") or "").startswith("ConnectionError") and md5s(pasta) == antes)
        fechado = vc.ultimo_mes_fechado()
        pilha.enter_context(mock.patch.object(situacao, "_ultimos_meses", lambda: {ch: fechado for ch in chaves}))
        for nome, valor in (("PROCESSADOS", tmp), ("SAIDA_MD", tmp / "situacao.md"), ("SAIDA_JSON", tmp / "situacao.json"),
                            ("SAIDA_SITE", tmp / "situacao-site.json"), ("SAIDA_RODADA", tmp / "rodada-resumo.json")):
            pilha.enter_context(mock.patch.object(situacao, nome, valor))
        situacao.executar()
        site = {f["id"]: f for f in json.loads((tmp / "situacao-site.json").read_text(encoding="utf-8"))["fontes"]}
        caso("situação: as cinco fontes aparecem como falha, com a última coleta certa de antes",
             all(site.get(ch, {}).get("situacao") == "falhou" and site[ch].get("ultima_coleta") == certa[:10]
                 and site[ch].get("texto", "").startswith("A coleta falhou desde") for ch in chaves))


def _limpeza_de_cpf_na_falha(caso):
    """A limpeza de CPF (vereadores.comum.limpar_cpfs) roda no fim de toda coleta, também na que cai depois de gravar uma
    parte. Os laços de verdade das capitais e das Assembleias, com um robô de teste que grava um CSV com um CPF inventado no
    nome do fornecedor e cai: o arquivo sai limpo, com a falha registrada; a limpeza que falha aparece como erro."""
    import contextlib
    import csv
    import json
    import tempfile
    import types
    from pathlib import Path
    from unittest import mock

    import requests

    from . import assembleias, onde, util, vereadores
    from .util import TempoEsgotado
    from .vereadores import comum as vc

    d = [int(c) for c in "022233344"]
    for n in (9, 10):
        d.append(sum(d[i] * (n + 1 - i) for i in range(n)) * 10 % 11 % 10)
    cpf = "".join(map(str, d))  # inventado, sem número no arquivo

    def robo(pasta, nome, erro):
        m = types.ModuleType(f"coleta.teste.{nome}")
        m.PASTA, m.CFG = pasta, {"n": nome, "uf": nome}

        def coletar():
            pasta.mkdir(parents=True, exist_ok=True)
            with open(pasta / "verba.csv", "w", encoding="utf-8", newline="") as f:
                csv.writer(f).writerows([["mes", "fornecedor", "valor"], ["2026-11", f"FULANO DE TAL {cpf}", "100.0"]])
            if erro:
                raise erro
        m.coletar = coletar
        return m

    def rodar(pacote, nome, erro, limpar=None):
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as pilha:
            tmp = Path(tmp)
            m = robo(tmp / nome, nome, erro)
            lista = "CIDADES" if pacote is vereadores else "ESTADOS"
            for alvo, attr, valor in ((onde, "_arquivo", lambda lugar_: tmp / f"coletas_{lugar_}.json"), (onde, "LUGAR", "exterior"),
                                      (onde, "pular", lambda *a: False), (util, "_arquivo_eventos", lambda lugar_: tmp / f"r_{lugar_}.json"),
                                      (util, "_eventos", None), (util, "_fonte_atual", None), (util, "_recusas", []),
                                      (pacote, lista, [m]), (pacote, "executar_site", lambda *a, **k: None),
                                      (pacote, "log", lambda *a, **k: None)):
                pilha.enter_context(mock.patch.object(alvo, attr, valor))
            if limpar:
                pilha.enter_context(mock.patch.object(vc, "limpar_cpfs", limpar))
            try:
                pacote.coletar()
                saiu = None
            except BaseException as e:  # noqa: BLE001
                saiu = e
            texto = (tmp / nome / "verba.csv").read_text(encoding="utf-8")
            grupo = "vereadores" if pacote is vereadores else "assembleias"
            reg = onde.ler("exterior").get(f"{grupo}/{nome}") or {}
            return texto, reg, saiu

    for pacote, grupo in ((vereadores, "capitais"), (assembleias, "Assembleias")):
        texto, reg, saiu = rodar(pacote, "teste_cai", requests.ConnectionError("sem resposta (teste)"))
        caso(f"limpeza de CPF ({grupo}): a coleta que grava e cai sai limpa, com a falha registrada",
             cpf not in texto and "FULANO DE TAL" in texto and reg.get("falhas") == 1 and saiu is None
             and (reg.get("ultimo_erro") or "").startswith("ConnectionError"))
        texto, reg, saiu = rodar(pacote, "teste_ok", None)
        caso(f"limpeza de CPF ({grupo}): a coleta que dá certo continua limpa", cpf not in texto and reg.get("falhas") == 0)
    texto, reg, saiu = rodar(vereadores, "teste_prazo", TempoEsgotado("prazo (teste)"))
    caso("limpeza de CPF: o prazo esgotado depois de gravar também sai limpo, e o prazo continua parando a rodada",
         cpf not in texto and isinstance(saiu, TempoEsgotado))

    def quebra(pasta):
        raise OSError("disco cheio (teste)")
    texto, reg, saiu = rodar(assembleias, "teste_limpeza", requests.ConnectionError("sem resposta (teste)"), limpar=quebra)
    caso("limpeza de CPF: se a própria limpeza falha, o erro dela aparece na situação, com o da coleta junto",
         reg.get("falhas") == 1 and "limpeza de CPF" in (reg.get("ultimo_erro") or "") and "disco cheio" in (reg.get("ultimo_erro") or ""))
    texto, reg, saiu = rodar(vereadores, "teste_limpeza_ok", None, limpar=quebra)
    caso("limpeza de CPF: a limpeza que falha depois da coleta certa também é falha", reg.get("falhas") == 1
         and "disco cheio" in (reg.get("ultimo_erro") or ""))
    for pacote, grupo in ((vereadores, "capitais"), (assembleias, "Assembleias")):
        texto, reg, saiu = rodar(pacote, "teste_limpeza_prazo", TempoEsgotado("prazo (teste)"), limpar=quebra)
        caso(f"limpeza de CPF ({grupo}): a limpeza que falha no prazo esgotado deixa o prazo parar a rodada, e a falha dela vai "
             "para a situação", isinstance(saiu, TempoEsgotado) and reg.get("falhas") == 1
             and "limpeza de CPF" in (reg.get("ultimo_erro") or "") and "disco cheio" in (reg.get("ultimo_erro") or "")
             and "tempo máximo" in (reg.get("ultimo_erro") or ""))



def _limpeza_ampla(caso):
    """A limpeza dos nomes de fornecedor e dos textos livres (vereadores.comum.limpar_cpfs, empresa, parece_empresa) com números
    inventados: o número com cara de CPF sai do nome (com um algarismo a mais ou a menos, com pontuação ou espaços no meio) e,
    no texto, o que vem logo depois do rótulo "CPF"; o CNPJ, a data, o número com o ano e o número sem rótulo no texto ficam.
    Só a célula do texto muda: valores, documentos e a quantidade de linhas, não. E a montagem das capitais e das Assembleias
    passa todas as pastas pela limpeza antes de montar."""
    import csv
    import tempfile
    from pathlib import Path
    from unittest import mock

    from . import assembleias, vereadores
    from .vereadores import comum as vc

    def cpf_de(base):  # 9 algarismos inventados -> com os dois dígitos verificadores do CPF
        d = [int(c) for c in base]
        for n in (9, 10):
            d.append(sum(d[i] * (n + 1 - i) for i in range(n)) * 10 % 11 % 10)
        return "".join(map(str, d))

    def cnpj_de(base):  # 12 algarismos inventados -> com os dois dígitos verificadores do CNPJ (pesos da Receita)
        d = [int(c) for c in base]
        for pesos in ([5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2], [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]):
            r = sum(x * w for x, w in zip(d, pesos)) % 11
            d.append(0 if r < 2 else 11 - r)
        return "".join(map(str, d))

    def e_cnpj(num):
        d = num.zfill(14)
        return len(num) <= 14 and cnpj_de(d[:12]) == d

    cpf = cpf_de("271828182")
    mais_um = next(c for i in range(1, 11) for x in "0123456789" if not e_cnpj(c := cpf[:i] + x + cpf[i:]))
    sem_zero = cpf_de("031415926")[1:]  # o CPF sem o zero da frente: 10 algarismos
    nove = cpf[:9]
    c14, c13, c12 = cnpj_de("112233440001"), cnpj_de("012345670001")[1:], cnpj_de("003456780001")[2:]
    fmt = lambda c: f"{c[:2]}.{c[2:5]}.{c[5:8]}/{c[8:12]}-{c[12:]}"  # noqa: E731
    casos_nome = [  # (fornecedor, como deve ficar)
        (f"FULANO DE TAL {mais_um}", "FULANO DE TAL"),
        (f"FULANO DE TAL {mais_um[:3]}.{mais_um[3:6]}.{mais_um[6:10]}-{mais_um[10:]}", "FULANO DE TAL"),
        (f"FULANO DE TAL {mais_um[:3]} {mais_um[3:6]} {mais_um[6:9]} {mais_um[9:]}", "FULANO DE TAL"),
        (f"BELTRANO {sem_zero[:2]}.{sem_zero[2:5]}.{sem_zero[5:8]}-{sem_zero[8:]}", "BELTRANO"),
        (f"BELTRANO {nove[:3]}.{nove[3:6]}.{nove[6:]}", "BELTRANO"),
        (f"EMPRESA EXEMPLO LTDA {fmt(c14)}", None),
        (f"EMPRESA EXEMPLO LTDA {c14[:2]}.{c14[2:5]}.{c14[5:8]}/{c14[8:12]} {c14[12:]}", None),
        (f"EMPRESA EXEMPLO LTDA {c14[:2]}.{c14[2:5]}.{c14[5:8]}/{c14[8:12]}", None),
        (f"EMPRESA EXEMPLO LTDA {c13}", None),
        (f"EMPRESA EXEMPLO LTDA {c12}", None),
        ("HOTEL EXEMPLO PROCESSO 12345/2025", None),
        ("HOTEL EXEMPLO 12/05/20251", None),
        ("HOTEL EXEMPLO 123/456/789", None),
    ]
    casos_texto = [  # (descrição, como deve ficar)
        (f"REEMBOLSO A FULANO DE TAL CPF {nove[:3]}.{nove[3:6]}.{nove[6:]}", "REEMBOLSO A FULANO DE TAL"),
        (f"REEMBOLSO A FULANO DE TAL CPF: {mais_um}", "REEMBOLSO A FULANO DE TAL"),
        (f"NOTA {nove}", None),
        (f"REEMBOLSO CPF/CNPJ {fmt(c14)}", None),
    ]
    cab = ["mes", "fornecedor", "cnpj_cpf", "descricao", "documento", "valor"]
    linhas = [["2026-11", f, c14, "PASSAGEM", "NF 123", f"{100 + i}.50"] for i, (f, _) in enumerate(casos_nome)]
    linhas += [["2026-11", "EMPRESA EXEMPLO LTDA", c14, d, "NF 123", f"{200 + i}.25"] for i, (d, _) in enumerate(casos_texto)]
    esperado = [[*l] for l in linhas]
    for i, (_, novo) in enumerate(casos_nome):
        if novo:
            esperado[i][1] = novo
    for i, (_, novo) in enumerate(casos_texto):
        if novo:
            esperado[len(casos_nome) + i][3] = novo
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "verba.csv"
        with open(arq, "w", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows([cab, *linhas])
        vc.limpar_cpfs(tmp)
        with open(arq, encoding="utf-8", newline="") as f:
            saiu = list(csv.reader(f))
    caso("limpeza ampla: o cabeçalho e a quantidade de linhas não mudam", saiu[0] == cab and len(saiu) == len(linhas) + 1)
    for i, ((f, novo), lin) in enumerate(zip(casos_nome, saiu[1:])):
        caso(f"limpeza ampla: nome {i + 1} ({'sai o número' if novo else 'fica como está'})", lin[1] == (novo or f))
    for i, ((d, novo), lin) in enumerate(zip(casos_texto, saiu[1 + len(casos_nome):])):
        caso(f"limpeza ampla: texto {i + 1} ({'sai o número com o rótulo' if novo else 'fica como está'})", lin[3] == (novo or d))
    caso("limpeza ampla: só a célula do texto muda (valores, CNPJ e documentos iguais)", saiu[1:] == esperado)
    caso("limpeza ampla: empresa() não mostra o número com um algarismo a mais", vc.empresa(f"FULANO DE TAL {mais_um}") == "Fulano de Tal")
    caso("limpeza ampla: o nome com o número de 12 algarismos que não é CNPJ não parece de empresa (fica \"Pessoa física\")",
         not vc.parece_empresa(f"FULANO DE TAL {mais_um}") and vc.fornecedor_pf("", f"FULANO DE TAL {mais_um}"))
    caso("limpeza ampla: o nome com um CNPJ continua de empresa", vc.parece_empresa(f"EMPRESA EXEMPLO {c14}")
         and vc.parece_empresa(f"EXEMPLO {c12}") and vc.empresa(f"EMPRESA EXEMPLO {fmt(c14)}").endswith(fmt(c14)))

    # todas as pastas passam pela limpeza; a que falha não impede as outras, e o erro sobe no fim com o nome dela
    limpar_pastas = getattr(vc, "limpar_pastas", None)
    with tempfile.TemporaryDirectory() as tmp:
        pastas = [Path(tmp) / n for n in ("pasta_a", "pasta_b", "pasta_c")]
        for pasta in pastas:
            pasta.mkdir()
            with open(pasta / "verba.csv", "w", encoding="utf-8", newline="") as f:
                csv.writer(f, lineterminator="\n").writerows([cab, ["2026-11", f"FULANO DE TAL {mais_um}", "", "", "", "1.0"]])
        real = vc.limpar_cpfs

        def limpar(pasta):
            if Path(pasta).name == "pasta_b":
                raise OSError("disco cheio (teste)")
            return real(pasta)
        erro = None
        with mock.patch.object(vc, "limpar_cpfs", limpar), mock.patch.object(vc, "log", lambda *a, **k: None):
            try:
                limpar_pastas and limpar_pastas(pastas)
            except RuntimeError as e:
                erro = str(e)
        limpos = [mais_um not in (p / "verba.csv").read_text(encoding="utf-8") for p in pastas]
    caso("limpeza ampla: a montagem limpa todas as pastas e, se uma falha, o erro sobe com o nome dela depois das outras",
         limpar_pastas is not None and limpos == [True, False, True] and erro is not None and "pasta_b" in erro and "disco cheio" in erro)

    class Parou(Exception):
        pass

    for pacote, lista in ((vereadores, "CIDADES"), (assembleias, "ESTADOS")):
        chamadas = []

        def parar(*a, **k):
            raise Parou()
        with mock.patch.object(vc, "limpar_pastas", lambda pastas: chamadas.append(list(pastas)) or 0, create=True), \
                mock.patch.object(vc, "Tipos", parar):
            try:
                pacote.executar_site()
            except Parou:
                pass
        caso(f"limpeza ampla: a montagem ({lista}) passa todas as pastas pela limpeza antes de montar",
             chamadas == [[x.PASTA for x in getattr(pacote, lista)]])

def _lista_curta_do_rn(caso):
    """ALRN: a lista que vinha com menos de 20 deputados só ia para o log, e a coleta saía como certa (até 12/2026)."""
    import hashlib
    import shutil
    import tempfile
    from pathlib import Path
    from unittest import mock

    from .assembleias import rn

    class Resposta:
        def __init__(self, dados=None, texto=""):
            self.dados, self.text = dados, texto

        def json(self):
            return {"dados": self.dados}

    curta = [{"id": i, "nomeParlamentar": f"DEPUTADO TESTE {i}", "vigencia": {"inicio": "2023-02-01"}} for i in range(5)]
    with tempfile.TemporaryDirectory() as tmp:
        pasta = Path(tmp) / "rn"
        shutil.copytree(rn.PASTA, pasta)
        arq = pasta / "deputados.csv"
        antes = hashlib.md5(arq.read_bytes()).hexdigest() if arq.exists() else None
        with mock.patch.object(rn, "PASTA", pasta), mock.patch.object(rn, "dado_velho", lambda *a, **k: True), \
                mock.patch.object(rn, "log", lambda *a, **k: None), \
                mock.patch.object(rn, "_pedir", lambda url, **k: Resposta(curta) if url == rn.LISTA else Resposta(texto="")):
            try:
                rn.coletar()
                erro = None
            except Exception as e:  # noqa: BLE001
                erro = e
        depois = hashlib.md5(arq.read_bytes()).hexdigest() if arq.exists() else None
    caso("ALRN: a lista com menos de 20 deputados faz a coleta falhar, e fica a lista gravada",
         isinstance(erro, RuntimeError) and "5 deputados" in str(erro) and antes == depois)


def _lista_do_piaui_que_nao_abre(caso):
    """O caso que motivou o aviso, como a coleta do Piauí o grava de verdade: o SAPL da Alepi não responde (ConnectionError, como
    na rodada do GitHub de 22/12/2026), e a coleta anota duas recusas de leitura, a da lista (em_exercicio.csv) e a dos mandatos
    (mandatos_sapl.csv). Prova que (1) a coleta, chamada dentro do registro de verdade (onde.registrar), segue sem erro e fica
    anotada como certa (falhas 0), e nem a trava da montagem nem a conferência barram; (2) os dados ficam como estavam (os dois
    arquivos e quem está no cargo na montagem); (3) a situação pública diz desde quando a lista não abre e de que dia é a que
    o site usa. E os dois casos em que a falha continua como "A coleta falhou": a lista cai e os mandatos perdem cobertura (a
    gravação recusada marca a falha da coleta); a lista abre e só os mandatos falham. Sem rede: o SAPL, o portal e os arquivos
    do TSE são de teste, e tudo é gravado numa pasta temporária (a cópia da pasta do Piauí, as recusas e o registro)."""
    try:
        r = _piaui_sem_sapl("tudo")
    except Exception as e:  # noqa: BLE001 — no código de antes, o caso falha em vez de derrubar a suíte
        caso(f"lista do PI: o teste monta ({type(e).__name__}: {str(e)[:100]})", False)
        return
    caso("lista do PI: sem o SAPL, a coleta segue (sem erro) e grava as duas recusas de leitura, a da lista e a dos mandatos",
         r["erro"] is None and r["recusas"] == {"em_exercicio.csv": "leitura", "mandatos_sapl.csv": "leitura"})
    caso("lista do PI: o registro da coleta (onde.registrar, de verdade) sai como coleta certa, com falhas 0",
         r["registro"].get("falhas") == 0 and r["registro"].get("ultimo_sucesso") == r["registro"].get("ultima_tentativa")
         and r["registro"].get("ultimo_sucesso", "")[:10] == r["hoje_iso"] and "ultimo_erro" not in r["registro"])
    caso("lista do PI: nem a trava da montagem nem a conferência barram (as mesmas checagens do lugar, nenhuma parte recusada)",
         r["checagens_depois"] == r["checagens_antes"] and r["partes_recusadas"] == [])
    caso("lista do PI: a lista e os mandatos gravados ficam como estavam, e a montagem põe no cargo as mesmas pessoas",
         r["arquivos_antes"] == r["arquivos_depois"] and r["no_cargo_antes"] == r["no_cargo_depois"]
         and sum(r["no_cargo_depois"].values()) > 0)
    caso("lista do PI: a situação diz desde quando a lista não abre e de que dia é a que o site usa (\"lista antiga\")",
         r["site"]["situacao"] == "lista_antiga" and r["site"]["texto"]
         == f"A lista oficial de quem está em exercício não abriu desde {r['hoje']}: o site usa a de {r['lista_de']}.")
    caso("lista do PI: fora dos problemas da rodada, e em \"listas_antigas\" do resumo",
         "assembleias/pi" not in r["problemas"] and [i["fonte"] for i in r["listas_antigas"]] == ["assembleias/pi"])
    falhou = lambda r: (r["site"]["situacao"] == "falhou" and r["site"]["texto"].startswith(f"A coleta falhou desde {r['hoje']}")
                        and "assembleias/pi" in r["problemas"] and r["listas_antigas"] == [])
    try:
        a = _piaui_sem_sapl("mandatos_curtos")
        b = _piaui_sem_sapl("so_mandatos")
    except Exception as e:  # noqa: BLE001
        caso(f"lista do PI: os casos de falha montam ({type(e).__name__}: {str(e)[:100]})", False)
        return
    caso("lista do PI: a lista cai e os mandatos perdem cobertura: a gravação é recusada (fica o arquivo), a coleta fica com a "
         "falha no registro e a situação diz \"A coleta falhou\", não \"lista antiga\"",
         a["erro"] is None and a["recusas"] == {"em_exercicio.csv": "leitura", "mandatos_sapl.csv": "cobertura"}
         and a["registro"].get("falhas") == 1 and "perda de cobertura" in a["registro"].get("ultimo_erro", "")
         and a["arquivos_antes"] == a["arquivos_depois"] and falhou(a))
    caso("lista do PI: a lista abre e só os mandatos falham: a lista é gravada, a recusa dos mandatos fica sozinha e a situação "
         "diz \"A coleta falhou\", não \"lista antiga\"",
         b["erro"] is None and b["recusas"] == {"mandatos_sapl.csv": "leitura"} and b["registro"].get("falhas") == 0
         and b["arquivos_antes"]["mandatos_sapl.csv"] == b["arquivos_depois"]["mandatos_sapl.csv"]
         and b["lista_de"] == b["hoje"] and falhou(b))


def _piaui_casos_que_ficavam_escondidos(caso):
    """Dois casos em que a falha dos mandatos do SAPL do Piauí ficava escondida como "lista antiga" (até 12/2026): (1) a lista
    cai pela rede e, no mesmo dia, os mandatos vêm vazios (a tabela vazia dava KeyError, anotado como leitura): agora a
    gravação recusa, a falha vai para o registro da coleta e a situação diz "A coleta falhou"; (2) os mandatos já falhavam
    antes da lista: só contam com ela quando a falha deles começou junto com a da lista ou depois. Sem rede."""
    try:
        r = _piaui_sem_sapl("mandatos_vazios")
    except Exception as e:  # noqa: BLE001
        caso(f"PI escondido: a coleta de teste monta ({type(e).__name__}: {str(e)[:100]})", False)
        return
    caso("PI escondido (1): a lista cai e os mandatos vêm vazios: a gravação recusa, o arquivo fica, a falha vai para o "
         "registro e a situação diz \"A coleta falhou\", não \"lista antiga\"",
         r["erro"] is None and r["recusas"] == {"em_exercicio.csv": "leitura", "mandatos_sapl.csv": "cobertura"}
         and r["registro"].get("falhas") == 1 and r["arquivos_antes"] == r["arquivos_depois"]
         and r["site"]["situacao"] == "falhou" and r["site"]["texto"].startswith(f"A coleta falhou desde {r['hoje']}")
         and "assembleias/pi" in r["problemas"] and r["listas_antigas"] == [])
    try:
        pub = _situacao_mandatos_e_lista()
    except Exception as e:  # noqa: BLE001
        caso(f"PI escondido: a situação de teste monta ({type(e).__name__}: {str(e)[:100]})", False)
        return
    caso("PI escondido (2): os mandatos que já falhavam antes da lista não contam com ela: a fonte fica \"A coleta falhou\"",
         pub["assembleias/pi"]["situacao"] == "falhou")
    caso("PI escondido (2): os mandatos que falham junto com a lista, ou depois, contam com ela: \"lista antiga\", com as datas da lista",
         pub["assembleias/ce"]["situacao"] == "lista_antiga" and pub["assembleias/ce"]["texto"]
         == "A lista oficial de quem está em exercício não abriu desde 22/12/2026: o site usa a de 18/12/2026.")


def _situacao_mandatos_e_lista():
    """{fonte: item público} de situacao.executar com duas fontes de coleta certa e só recusas de leitura da lista e dos
    mandatos: no Piauí, os mandatos falham desde 10/12/2026 e a lista desde 22/12/2026; na outra, os dois no mesmo dia, os
    mandatos segundos depois da lista (como a coleta grava)."""
    import contextlib
    import json
    import tempfile
    from pathlib import Path
    from unittest import mock

    from . import onde, situacao, util
    from .vereadores.comum import ultimo_mes_fechado

    agora = situacao.datetime.now().isoformat(timespec="seconds")
    fontes = ("assembleias/pi", "assembleias/ce")
    coleta = {f: {"ultimo_sucesso": agora, "falhas": 0} for f in fontes}
    fechado = ultimo_mes_fechado()
    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as pilha:
        tmp = Path(tmp)
        pilha.enter_context(mock.patch.object(util, "_arquivo_eventos", lambda lugar_: tmp / f"recusas_{lugar_}.json"))
        pilha.enter_context(mock.patch.object(util, "_eventos", None))
        pilha.enter_context(mock.patch.object(onde, "ler", lambda lugar_: coleta if lugar_ == "brasil" else {}))
        pilha.enter_context(mock.patch.object(situacao, "_ultimos_meses", lambda: {f: fechado for f in fontes}))
        for nome, valor in (("PROCESSADOS", tmp), ("SAIDA_MD", tmp / "situacao.md"), ("SAIDA_JSON", tmp / "situacao.json"),
                            ("SAIDA_SITE", tmp / "situacao-site.json"), ("SAIDA_RODADA", tmp / "rodada-resumo.json")):
            pilha.enter_context(mock.patch.object(situacao, nome, valor))
        for uf, arquivo, quando in (("pi", "mandatos_sapl.csv", "2026-12-10T10:00:00-03:00"),
                                    ("pi", "em_exercicio.csv", "2026-12-22T10:00:00-03:00"),
                                    ("ce", "em_exercicio.csv", "2026-12-22T10:00:00-03:00"),
                                    ("ce", "mandatos_sapl.csv", "2026-12-22T10:00:05-03:00")):
            extra = {"lista_de": "2026-12-18"} if arquivo == "em_exercicio.csv" else {}
            util._anotar(f"dados/assembleias/{uf}/{arquivo}", {"estado": "recusado", "quando": quando, "fonte": f"assembleias/{uf}",
                                                               "tipo": "leitura", "texto": "SAPL sem resposta (teste)", **extra})
        situacao.executar()
        site = json.loads((tmp / "situacao-site.json").read_text(encoding="utf-8"))
    return {f["id"]: f for f in site["fontes"] if f["id"] in fontes}


def _piaui_sem_sapl(sapl_caso):
    """A coleta do Piauí de verdade, dentro de onde.registrar, com o SAPL de teste (`sapl_caso`): "tudo" (nada responde),
    "mandatos_curtos" (as legislaturas respondem, a lista não, e os mandatos vêm com 2 linhas: a gravação perde cobertura),
    "mandatos_vazios" (as legislaturas respondem, a lista não, e os mandatos vêm sem nenhuma linha) ou "so_mandatos" (a
    lista vem inteira, com os nomes da lista gravada, e os mandatos não respondem)."""
    import contextlib
    import csv
    import hashlib
    import json
    import shutil
    import tempfile
    from pathlib import Path
    from unittest import mock

    import pandas as pd
    import requests

    from . import conferir, onde, situacao, util
    from .assembleias import comum as ac
    from .assembleias import pi
    from .vereadores import comum as vc
    from .vereadores import sapl

    def sem_resposta(*a, **k):
        raise requests.ConnectionError("SAPL sem resposta (teste)")

    class Portal:  # a página da verba abre (a coleta só confere que o portal responde)
        def get(self, *a, **k):
            return mock.Mock(raise_for_status=lambda: None)

    agora = situacao.datetime.now()
    md5 = lambda arq: hashlib.md5(arq.read_bytes()).hexdigest()
    legs = {"results": [{"id": 20, "numero": 20, "data_inicio": "2023-02-01", "data_fim": "2099-01-31"}]}
    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as pilha:
        tmp = Path(tmp)
        pasta = tmp / "pi"
        shutil.copytree(pi.PASTA, pasta)
        with open(pasta / "em_exercicio.csv", encoding="utf-8") as f:
            nomes = [l["nome"] for l in csv.DictReader(f)]
        curtos = pd.DataFrame([{"nome": n, "titular": True, "inicio": "2023-02-01", "fim": "", "observacao": ""} for n in nomes[:2]])
        get, todas, mandatos = {
            "tudo": (sem_resposta, sem_resposta, sem_resposta),
            "mandatos_curtos": (lambda *a, **k: legs, sem_resposta, lambda *a, **k: curtos.copy()),
            "mandatos_vazios": (lambda *a, **k: legs, sem_resposta, lambda *a, **k: pd.DataFrame()),  # como sapl.mandatos sem mandato
            "so_mandatos": (lambda *a, **k: legs, lambda *a, **k: [{"nome_parlamentar": n, "ativo": True} for n in nomes],
                            sem_resposta)}[sapl_caso]
        for alvo, nome, valor in (
                (pi, "PASTA", pasta), (util, "_arquivo_eventos", lambda lugar_: tmp / f"recusas_{lugar_}.json"),
                (util, "_eventos", None), (util, "_fonte_atual", None), (util, "_recusas", []),
                (onde, "_arquivo", lambda lugar_: tmp / f"coletas_{lugar_}.json"),
                (sapl, "_get", get), (sapl, "_todas", todas), (sapl, "mandatos", mandatos),
                (pi, "_sessao", lambda: Portal()), (pi, "_meses", lambda: []), (pi, "_coletar_verba", lambda meses: None),
                (pi, "_coletar_folha", lambda meses, alvos: None), (pi, "_alvos", lambda vb, tse: []),
                (ac, "tse_2022", lambda uf: {}), (ac, "partido_2026", lambda uf: {}), (pi, "log", lambda *a, **k: None)):
            pilha.enter_context(mock.patch.object(alvo, nome, valor))
        arquivos = ("em_exercicio.csv", "mandatos_sapl.csv")

        def montagem():
            meta, pessoas = pi.montar(vc.Tipos())
            return {p["id"]: p["x"] for p in pessoas}, conferir.checagens_do_lugar("uf", "PI", meta, pessoas)

        arquivos_antes = {a: md5(pasta / a) for a in arquivos}
        no_cargo_antes, checagens_antes = montagem()
        erro = None
        try:
            with onde.registrar("assembleias", pi):
                pi.coletar()
        except Exception as e:  # noqa: BLE001
            erro = e
        registro = dict(onde.ler(onde.LUGAR).get("assembleias/pi") or {})
        arquivos_depois = {a: md5(pasta / a) for a in arquivos}
        no_cargo_depois, checagens_depois = montagem()
        recusas = {Path(arq).name: util.tipo_da_recusa(ev) for arq, ev in util.ler_recusas().items() if ev.get("estado") == "recusado"}
        partes = conferir.partes_recusadas()
        with open(pasta / "em_exercicio.csv", encoding="utf-8") as f:
            visto = max(l["visto_em"] for l in csv.DictReader(f))[:10]
        fechado = vc.ultimo_mes_fechado()
        pilha.enter_context(mock.patch.object(situacao, "_ultimos_meses", lambda: {"assembleias/pi": fechado}))
        for nome, valor in (("PROCESSADOS", tmp), ("SAIDA_MD", tmp / "situacao.md"), ("SAIDA_JSON", tmp / "situacao.json"),
                            ("SAIDA_SITE", tmp / "situacao-site.json"), ("SAIDA_RODADA", tmp / "rodada-resumo.json")):
            pilha.enter_context(mock.patch.object(situacao, nome, valor))
        situacao.executar()
        site = next(f for f in json.loads((tmp / "situacao-site.json").read_text(encoding="utf-8"))["fontes"]
                    if f["id"] == "assembleias/pi")
        resumo = json.loads((tmp / "rodada-resumo.json").read_text(encoding="utf-8"))
    br = lambda iso: f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"
    return {"erro": erro, "registro": registro, "recusas": recusas, "partes_recusadas": partes, "arquivos_antes": arquivos_antes,
            "arquivos_depois": arquivos_depois, "no_cargo_antes": no_cargo_antes, "no_cargo_depois": no_cargo_depois,
            "checagens_antes": checagens_antes, "checagens_depois": checagens_depois, "site": site,
            "hoje": br(agora.date().isoformat()), "hoje_iso": agora.date().isoformat(), "lista_de": br(visto),
            "problemas": resumo["historico"][-1]["problemas"], "listas_antigas": resumo.get("listas_antigas", [])}


def _situacao_da_lista_antiga(caso):
    """Só a lista oficial de quem está em exercício não abriu, e a coleta deu certo: a fonte fica como "lista antiga", com a
    frase própria no site ("A lista oficial ... não abriu desde DD/MM/AAAA: o site usa a de DD/MM/AAAA."), fora de "quebrou" e
    "continua" (em "listas_antigas" do resumo). Com outra recusa na fonte ou a coleta falhando, continua "falhando". Sem rede:
    situacao.executar com as coletas, os meses e as recusas de teste, gravando só numa pasta temporária."""
    from . import situacao
    from .vereadores.comum import ultimo_mes_fechado

    agora = situacao.datetime.now().isoformat(timespec="seconds")  # como em coletas_*.json (sem fuso)
    fechado = ultimo_mes_fechado()
    fontes = ("assembleias/pi", "assembleias/ce", "assembleias/sc", "assembleias/ro")
    coleta = {f: {"ultimo_sucesso": agora, "falhas": 0} for f in fontes}
    coleta["assembleias/sc"] = {"ultimo_sucesso": "2026-12-01T10:00:00", "falhas": 1, "ultimo_erro": "HTTP 503 (teste)",
                                "primeira_falha": "2026-12-20T10:00:00"}
    try:
        linhas, site, resumo, md, desde = _situacao_de_teste(coleta, fontes, fechado, agora)
    except Exception as e:  # noqa: BLE001 — no código de antes (sem lista_de), o caso falha em vez de derrubar a suíte
        caso(f"lista antiga: a situação de teste monta ({type(e).__name__}: {str(e)[:80]})", False)
        return
    pub = {f["id"]: f for f in site["fontes"]}
    dia = f"{desde[8:10]}/{desde[5:7]}/{desde[:4]}"
    caso("lista antiga: só a lista oficial não abriu, e a coleta deu certo: a fonte fica como \"lista antiga\", e não falhando",
         {f: linhas[f]["situacao"] for f in fontes} == {"assembleias/pi": "lista antiga", "assembleias/ce": "falhando",
                                                         "assembleias/sc": "falhando", "assembleias/ro": "lista antiga"})
    caso("lista antiga: no site, a frase própria, com o dia em que a lista deixou de abrir e o da lista que o site usa",
         pub["assembleias/pi"]["situacao"] == "lista_antiga" and pub["assembleias/pi"]["texto"]
         == f"A lista oficial de quem está em exercício não abriu desde {dia}: o site usa a de 18/12/2026."
         and site["situacoes"].get("lista_antiga") == "Lista oficial antiga")
    caso("lista antiga: recusa de antes do campo lista_de, o dia da lista sai do texto da recusa",
         pub["assembleias/ro"]["texto"].endswith("o site usa a de 10/12/2026."))
    caso("lista antiga: com outra recusa na fonte ou com a coleta falhando, a fonte continua como \"A coleta falhou\"",
         pub["assembleias/ce"]["situacao"] == pub["assembleias/sc"]["situacao"] == "falhou")
    ultima = resumo["historico"][-1]
    caso("lista antiga: fora dos problemas da rodada (quebrou e continua), e em \"listas_antigas\" do resumo e no situacao.md",
         set(ultima["problemas"]) == {"assembleias/ce", "assembleias/sc"}
         and [i["fonte"] for i in resumo.get("listas_antigas", [])] == ["assembleias/pi", "assembleias/ro"]
         and resumo["listas_antigas"][0]["lista_de"] == "2026-12-18" and "2 com a lista oficial de exercício antiga" in md
         and "| assembleias/pi" in md and "| lista antiga |" in md)


def _situacao_de_teste(coleta, fontes, fechado, agora):
    """(linhas, JSON do site, resumo, situacao.md, dia em que a recusa da lista do PI começou) de situacao.executar com as
    coletas, os meses e as recusas de teste, gravando só numa pasta temporária."""
    import contextlib
    import json
    import tempfile
    from pathlib import Path
    from unittest import mock

    from . import onde, situacao, util
    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as pilha:
        tmp = Path(tmp)
        pilha.enter_context(mock.patch.object(util, "_arquivo_eventos", lambda lugar_: tmp / f"recusas_{lugar_}.json"))
        pilha.enter_context(mock.patch.object(util, "_eventos", None))
        pilha.enter_context(mock.patch.object(onde, "ler", lambda lugar_: coleta if lugar_ == "brasil" else {}))
        pilha.enter_context(mock.patch.object(situacao, "_ultimos_meses", lambda: {f: fechado for f in fontes}))
        for nome, valor in (("PROCESSADOS", tmp), ("SAIDA_MD", tmp / "situacao.md"), ("SAIDA_JSON", tmp / "situacao.json"),
                            ("SAIDA_SITE", tmp / "situacao-site.json"), ("SAIDA_RODADA", tmp / "rodada-resumo.json")):
            pilha.enter_context(mock.patch.object(situacao, nome, valor))
        for uf in ("pi", "ce", "sc"):
            util.anotar_leitura(Path(f"dados/assembleias/{uf}/em_exercicio.csv"), erro="fica a lista de 18/12/2026 (HTTP 403)",
                                fonte=f"assembleias/{uf}", lista_de="2026-12-18")
        # recusa de antes do campo lista_de: o dia da lista sai do texto
        util.anotar_leitura(Path("dados/assembleias/ro/em_exercicio.csv"), erro="fica a lista de 10/12/2026 (prazo da resposta esgotado)",
                            fonte="assembleias/ro")
        # no Ceará, também uma gravação recusada por perda de cobertura: a fonte continua falhando
        util._anotar("dados/assembleias/ce/verba.csv", {"estado": "recusado", "quando": agora, "fonte": "assembleias/ce",
                                                         "tipo": "cobertura", "texto": "perdeu 40% das linhas (teste)"})
        desde = util.desde_da_recusa(util.ler_recusas()["dados/assembleias/pi/em_exercicio.csv"])
        situacao.executar()
        linhas = {l["fonte"]: l for l in json.loads((tmp / "situacao.json").read_text(encoding="utf-8"))["fontes"]}
        site = json.loads((tmp / "situacao-site.json").read_text(encoding="utf-8"))
        resumo = json.loads((tmp / "rodada-resumo.json").read_text(encoding="utf-8"))
        md = (tmp / "situacao.md").read_text(encoding="utf-8")
    return linhas, site, resumo, md, desde


def _lista_que_nao_abriu(caso):
    """A lista oficial de quem está em exercício que não abre (403, prazo esgotado, lista vazia, legislatura que falta) fica
    a gravada e vai para o log e a situação da fonte, com o dia da última lista lida, sem parar a coleta e sem contar como
    lugar segurado na conferência; volta, e a falha sai. O 403 da API de um SAPL não se repete na mesma rodada. No Piauí, a
    lista e os mandatos do SAPL, um pedido só. Sem rede, nomes inventados."""
    import contextlib
    import inspect
    import tempfile
    from pathlib import Path
    from unittest import mock

    import requests

    from . import conferir, situacao, util
    from .assembleias import ap, ce, ma, pi, ro, rs, sc
    from .assembleias import comum as ac
    from .vereadores import sapl

    def http(codigo, url="https://sapl.exemplo.leg.br/api/x"):
        r = requests.Response()
        r.status_code, r.url = codigo, url
        return requests.HTTPError(f"HTTP {codigo} em {url}", response=r)

    def levanta(e):
        def f(*a, **k):
            raise e
        return f

    with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as pilha:
        tmp = Path(tmp)
        pasta = tmp / "pi"
        pasta.mkdir()
        arq = pasta / ac.EM_EXERCICIO
        nomes = [f"Deputado Inventado {i:02d}" for i in range(30)]
        arq.write_text("nome,visto_em,fonte\n" + "".join(f"{n},2026-12-18,https://x/\n" for n in nomes), encoding="utf-8")
        antes = arq.read_bytes()
        pilha.enter_context(mock.patch.object(util, "_arquivo_eventos", lambda lugar_: tmp / f"recusas_{lugar_}.json"))
        pilha.enter_context(mock.patch.object(util, "_eventos", None))
        pilha.enter_context(mock.patch.object(util, "_fonte_atual", "assembleias/pi"))
        ev = lambda a=arq: util.ler_recusas().get(util._rel(a)) or {}
        atualizar = getattr(ac, "atualizar_em_exercicio", None)
        try:
            # 403: fica a gravada, a falha vai para a fonte, com o dia da última lista; nenhum alerta na conferência
            r = atualizar(pasta, levanta(http(403)), 30, "https://x/", "Alepi") if atualizar else None
            e1 = ev()
            por_fonte, _ = situacao.recusas_ativas()
            caso("lista oficial: o 403 deixa a lista gravada e vai para a situação da fonte, com o dia da última lista",
                 r is False and arq.read_bytes() == antes and e1.get("estado") == "recusado" and e1.get("tipo") == "leitura"
                 and e1.get("fonte") == "assembleias/pi" and "HTTP 403" in e1.get("texto", "") and "18/12/2026" in e1.get("texto", "")
                 and [t for _, _, t in por_fonte.get("assembleias/pi", [])] == ["leitura"])
            caso("lista oficial: a lista que não abriu não é lugar segurado (nenhum alerta na conferência)", conferir.partes_recusadas() == [])
            # prazo esgotado: a mesma falha, com o dia em que começou
            r = atualizar(pasta, levanta(requests.ReadTimeout("lenta")), 30, "https://x/", "Alepi") if atualizar else None
            e2 = ev()
            caso("lista oficial: prazo esgotado também vai para a situação, e a falha guarda o dia em que começou",
                 r is False and arq.read_bytes() == antes and "prazo da resposta esgotado" in e2.get("texto", "")
                 and e2.get("desde") == util.desde_da_recusa(e1))
            # lista vazia (ou fora de 80% a 120% das vagas): fica a gravada, com a falha
            r = atualizar(pasta, lambda: [], 30, "https://x/", "Alepi") if atualizar else None
            caso("lista oficial: a lista vazia fica de fora e vai para a situação",
                 r is False and arq.read_bytes() == antes and "veio com 0 nomes para 30 vagas" in ev().get("texto", ""))
            # o fim do tempo da rodada segue para cima, sem anotar nada
            quando = ev().get("quando")
            try:
                atualizar(pasta, levanta(util.TempoEsgotado("fim")), 30, "https://x/", "Alepi")
                subiu = False
            except util.TempoEsgotado:
                subiu = True
            except Exception:  # noqa: BLE001
                subiu = False
            caso("lista oficial: o fim do tempo da rodada segue para cima e não vira falha da lista", subiu and ev().get("quando") == quando)
            # a lista volta: grava, e a falha sai da situação
            r = atualizar(pasta, lambda: nomes, 30, "https://x/", "Alepi") if atualizar else None
            por_fonte, _ = situacao.recusas_ativas()
            caso("lista oficial: quando a lista volta, ela é gravada e a falha sai da situação",
                 r is True and ev().get("estado") == "aceito" and "assembleias/pi" not in por_fonte
                 and arq.read_bytes() != antes)
        except Exception as e:  # noqa: BLE001 — código sem o registro comum: os casos falham, a suíte segue
            caso(f"lista oficial: o registro comum da lista que não abriu existe ({type(e).__name__})", False)
        finally:
            arq.write_bytes(antes)
        # SAPL: depois de um 403, nenhum outro pedido à API do mesmo SAPL nesta rodada; outro SAPL segue
        pedidos = []

        def baixar_falso(url, params=None, **kw):
            pedidos.append(url)
            if "bloqueado" in url:
                raise http(403, url)
            return mock.Mock(json=lambda: {"results": []})
        erros = []
        with mock.patch.object(sapl, "baixar", baixar_falso), mock.patch.object(sapl.time, "sleep", lambda s: None), \
                mock.patch.object(util, "_arquivo_403", lambda: tmp / "recusas_403.json"), mock.patch.object(util, "_recusados_403", set()):
            for c in ("parlamentares/legislatura/", "parlamentares/mandato/"):
                try:
                    sapl._get("https://bloqueado.leg.br", c)
                except requests.HTTPError as e:
                    erros.append(e)
            sapl._get("https://aberto.leg.br", "parlamentares/legislatura/")
        caso("SAPL: depois de um 403, a API do mesmo SAPL não é pedida de novo na rodada; outro SAPL segue",
             len(erros) == 2 and pedidos == ["https://bloqueado.leg.br/api/parlamentares/legislatura/", "https://aberto.leg.br/api/parlamentares/legislatura/"])

        # Piauí: o SAPL responde 403. Um pedido só; a lista e os mandatos ficam e vão para a situação; a verba e a folha seguem
        mandatos = pasta / "mandatos_sapl.csv"
        mandatos.write_text("legislatura,nome,titular,inicio,fim,observacao\n", encoding="utf-8")
        pedidos.clear()
        feito = []
        portal = mock.Mock(get=lambda *a, **k: mock.Mock(raise_for_status=lambda: None))

        def rodar_pi(baixar, sessao=portal):
            util._eventos = None
            for x in tmp.glob("recusas_*.json"):
                x.unlink()
            with mock.patch.object(pi, "PASTA", pasta), mock.patch.object(pi, "_sessao", lambda: sessao), \
                    mock.patch.object(sapl, "baixar", baixar), mock.patch.object(sapl.time, "sleep", lambda s: None), \
                    mock.patch.object(util, "_arquivo_403", lambda: tmp / "recusas_403.json"), mock.patch.object(util, "_recusados_403", set()), \
                    mock.patch.object(pi, "_meses", lambda: []), mock.patch.object(pi, "_coletar_verba", lambda m: feito.append("verba")), \
                    mock.patch.object(pi, "_alvos", lambda vb, t: []), mock.patch.object(pi, "_coletar_folha", lambda m, a: feito.append("folha")), \
                    mock.patch.object(ac, "tse_2022", lambda uf: None):
                pi.coletar()

        def sapl_403(url, params=None, **kw):
            pedidos.append(url)
            raise http(403, url)
        try:
            rodar_pi(sapl_403)
            erro_pi = None
        except Exception as e:  # noqa: BLE001
            erro_pi = e
        em, mn = ev(), ev(mandatos)
        caso("Piauí: o 403 do SAPL não para a coleta; a verba e a folha seguem, com um pedido só ao SAPL",
             erro_pi is None and feito == ["verba", "folha"] and len(pedidos) == 1)
        caso("Piauí: com o 403, a lista e os mandatos do SAPL ficam e vão para a situação",
             arq.read_bytes() == antes and em.get("estado") == "recusado" and "HTTP 403" in em.get("texto", "") and "18/12/2026" in em.get("texto", "")
             and mn.get("estado") == "recusado" and "HTTP 403" in mn.get("texto", ""))

        # Piauí: a legislatura em curso ainda não está no SAPL (a de fev/2027, por exemplo): a lista não é lida, e a situação mostra
        def sapl_sem_legislatura(url, params=None, **kw):
            pedidos.append(url)
            return mock.Mock(json=lambda: {"results": [{"id": 1, "numero": 20, "data_inicio": "2019-02-01", "data_fim": "2023-01-31"}]})
        feito.clear()
        try:
            rodar_pi(sapl_sem_legislatura)
            erro_pi = None
        except Exception as e:  # noqa: BLE001
            erro_pi = e
        caso("Piauí: sem a legislatura em curso no SAPL, fica a lista gravada, e a situação diz por quê",
             erro_pi is None and arq.read_bytes() == antes and "nenhuma legislatura em curso" in ev().get("texto", "")
             and ev(mandatos).get("estado") == "recusado" and feito == ["verba", "folha"])

        # Piauí: o portal da transparência não abre: a fonte falha (vai para a situação), sem pedir nada ao SAPL
        pedidos.clear()
        feito.clear()
        try:
            rodar_pi(sapl_403, mock.Mock(get=levanta(requests.ConnectionError("fora do ar"))))
            subiu = False
        except requests.ConnectionError:
            subiu = True
        caso("Piauí: o portal fora do ar faz a fonte falhar, sem pedido ao SAPL", subiu and not pedidos and not feito)
    # as Assembleias com lista oficial que engoliam a falha passam pelo registro comum
    sem = [m.__name__.rsplit(".", 1)[1] for m in (ap, ce, ma, pi, ro, rs, sc)
           if not any(x in inspect.getsource(m.coletar) for x in ("atualizar_em_exercicio(", "lista_nao_abriu("))]
    caso("lista oficial: AP, CE, MA, PI, RO, RS e SC mandam a lista que não abriu para a situação", sem == [])


def _fortaleza_pela_lista(caso):
    """02/01/2027: em Fortaleza, a lista de quem está em exercício (o "ativo" do SAPL) vale mais que a data de fim do mandato,
    que é a prevista. Com a data vencida, a montagem tirava do cargo quem a Câmara ainda lista e, do titular que já tinha
    voltado, os dias até ela. A lista vazia, incompleta ou que não abre não é gravada e vai para a situação; com a lista
    velha, fica a parte anterior da cidade. Sem rede, nomes inventados, 5 cadeiras."""
    import contextlib
    import json
    import tempfile
    from datetime import date
    from pathlib import Path
    from unittest import mock

    import requests

    from . import situacao, util
    from .util import TempoEsgotado
    from .vereadores import comum as vc
    from .vereadores import fortaleza as cmfor

    posse = lambda dia_, titular, n: (f"Vereador tomou posse no dia {dia_}, em virtude da licença por interesse particular do Vereador "
                                      f"{titular}, por meio do Requerimento nº {n}/2026.")
    licenca = "Vereador se licenciou por interesse particular, por meio do Requerimento nº {}/2026."
    gente = [  # código, nome, titular, início e fim no SAPL, observação, primeiro e último mês na folha, na lista de 15/12/2026
        (1, "Alda Ramos", True, "2025-01-01", "2028-12-01", "", 202501, 202611, True),
        (2, "Beto Lima", False, "2026-02-02", "2026-12-31", posse("02 de fevereiro de 2026", "Ciro Prado", 11), 202602, 202611, True),
        (3, "Ciro Prado", True, "2025-01-01", "2028-12-01", licenca.format(11), 202501, 202611, False),
        (4, "Davi Nunes", True, "2025-01-01", "2028-12-01", licenca.format(12), 202501, 202608, True),
        (5, "Elza Moura", False, "2026-09-01", "2026-12-30", posse("1º de setembro de 2026", "Davi Nunes", 12), 202609, 202611, False),
        (6, "Fausto Serra", True, "2025-01-01", "2028-12-01", licenca.format(13), 202501, 202608, True),
        (7, "Gilda Torres", False, "2026-09-01", "2026-12-12", posse("1º de setembro de 2026", "Fausto Serra", 13), 202609, 202611, False),
        (8, "Hugo Pires", True, "2025-01-01", "2028-12-01", "", 202501, 202611, False),
        (9, "Iara Campos", True, "2026-05-07", "2026-12-24", "Vereadora tomou posse no dia 7 de maio de 2026, em virtude da sua "
         "diplomação pelo TRE-CE.", 202605, 202611, True),
        (10, "Jonas Teles", False, "2026-09-01", "2026-12-31", "", 202609, 202611, False)]
    sapl_ = lambda ativos: [{"id": g[0], "nome_parlamentar": g[1], "titular": "Sim" if g[2] else "Não", "ativo": g[0] in ativos} for g in gente]
    todos = [g[0] for g in gente if g[8]]  # 1, 2, 4, 6 e 9

    def folha(pasta, ate, pagos_depois=()):
        """A folha até `ate`: cada um nos meses dele e, em dezembro, também quem está em `pagos_depois`."""
        linhas = [{"ano": a, "mes": m, "nome": g[1].upper(), "admissao": g[3], "exoneracao": ""} for g in gente for a, m in vc.meses(202501, ate)
                  if g[6] <= a * 100 + m <= (ate if g[0] in pagos_depois else g[7])]
        pd.DataFrame(linhas).to_csv(pasta / "folha_vereadores.csv", index=False)
        pd.DataFrame([{"ano": a, "mes": m, "valor": 1000.0} for a, m in vc.meses(202501, ate)]).to_csv(pasta / "subsidio_mes.csv", index=False)

    @contextlib.contextmanager
    def cidade():
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as pilha:
            tmp = Path(tmp)
            sem_tse = pd.DataFrame(columns=["sq", "nome_urna", "nome", "partido", "genero", "situacao"])
            for alvo, nome, valor in ((cmfor, "PASTA", tmp), (vc, "candidatos_tse", lambda *a: sem_tse), (util, "_eventos", None),
                                      (util, "_fonte_atual", "vereadores/fortaleza"),
                                      (util, "_arquivo_eventos", lambda lugar_: tmp / f"recusas_{lugar_}.json")):
                pilha.enter_context(mock.patch.object(alvo, nome, valor))
            pilha.enter_context(mock.patch.dict(cmfor.CFG, vagas=5))
            pd.DataFrame([{"parlamentar": g[0], "nome": g[1], "inicio": g[3], "fim": g[4], "titular": g[2], "votos": "", "observacao": g[5]}
                          for g in gente]).to_csv(tmp / "mandatos.csv", index=False)
            pd.DataFrame([{"parlamentar": g[0], "nome": g[1], "titular": "Sim" if g[2] else "Não", "ativo": g[8], "lido_em": "2026-12-15"}
                          for g in gente]).to_csv(tmp / "em_exercicio.csv", index=False)
            folha(tmp, 202611)
            yield tmp

    def montar(hoje):
        """A cidade montada em `hoje`: (meta, {código: pessoa}, [códigos no cargo])."""
        with mock.patch.object(vc, "HOJE", hoje):
            meta, ps = cmfor.montar(vc.Tipos())
        por = {int(p["id"].rsplit("-", 1)[1]): p for p in ps}
        return meta, por, sorted(c for c, p in por.items() if p["x"])

    def ler(hoje, resposta):
        """A leitura da lista em `hoje`, com a resposta (ou o erro) do SAPL."""
        pedido = mock.Mock(side_effect=resposta) if isinstance(resposta, BaseException) else mock.Mock(return_value=resposta)
        with mock.patch.object(vc, "HOJE", hoje), mock.patch.object(cmfor.sapl, "_todas", pedido):
            cmfor.em_exercicio(20)

    evento = lambda: next((ev for arq, ev in util.ler_recusas().items() if arq.endswith("em_exercicio.csv")), {})
    antes_de_vencer, depois = date(2026, 12, 23), date(2027, 1, 5)

    with cidade() as tmp:
        _, antes, no_antes = montar(antes_de_vencer)
        meta, por, no = montar(depois)
        caso("Fortaleza, 1: o mandato com a data de fim vencida e ainda ativo na lista continua no cargo, e o titular dele fica fora",
             no == no_antes == todos and por[2]["oc"] == [["20260202", None]] and por[9]["oc"] == [["20260507", None]]
             and por[3]["oc"] == [["20250101", "20260201"]])
        caso("Fortaleza, 2: o titular que a lista já dava em exercício antes da data de fim do suplente não perde dias com ela vencida; a data "
             "de antes da lista continua valendo", por[4]["oc"] == antes[4]["oc"] == [["20250101", "20260831"], ["20261201", None]]
             and por[6]["oc"] == [["20250101", "20260831"], ["20261213", None]])
        caso("Fortaleza, 2: com a data vencida, nada muda para ninguém (dias, valores e meses)", por == antes and "_recusar" not in meta)
        # relida depois de 31/12, a lista não perde o dia em que mostrou cada um: a data vencida continua desmentida
        ler(depois, sapl_(todos))
        caso("Fortaleza, 2: a lista relida depois da data vencida não devolve os dias ao suplente", montar(depois)[1] == antes)
        # a folha de dezembro paga o suplente que saiu, sem dizer o dia: a lista de 15/12 já o mostrava fora
        folha(tmp, 202612, {1, 2, 3, 4, 5, 6, 7, 9})
        _, dez, no = montar(date(2027, 1, 20))
        oc = lambda c: dez[c]["oc"][-1]
        caso("Fortaleza, 2: na folha do mês da troca, o titular volta no dia em que a lista o mostrou, e o suplente sai na véspera; nenhum "
             "dia passa das 5 cadeiras", no == todos and oc(4) == ["20261215", None] and oc(5) == ["20260901", "20261214"]
             and oc(6) == ["20261213", None] and oc(7) == ["20260901", "20261212"]
             and max(vc.ocupacao_por_dia({c: [(i, f or "") for i, f in p["oc"]] for c, p in dez.items()}, 202612, 202612).values()) <= 5)
        folha(tmp, 202701, {1, 2, 3, 4, 6, 9})  # a folha paga o titular licenciado depois da data de fim do suplente
        caso("Fortaleza, 1: o titular licenciado, pago depois da data de fim do suplente que continua na lista, segue fora do cargo",
             montar(date(2027, 2, 10))[1][3]["oc"] == [["20250101", "20260201"]])
    with cidade():
        _, por, no = montar(depois)
        ler(depois, sapl_([1, 3, 4, 6, 8]))  # a lista nova: saíram o 2 e o 9, e voltaram o 3 e o 8
        _, nova, no_nova = montar(depois)
        caso("Fortaleza, 3: quem a lista não marca sai, com a data de fim vencida ou não, e quem ela passa a marcar volta",
             not {3, 5, 7, 8, 10} & set(no) and por[8]["oc"][-1][1] == por[10]["oc"][-1][1] == "20261130"
             and no_nova == [1, 3, 4, 6, 8])

    fora_do_ar = requests.Response()
    fora_do_ar.status_code = 503
    for n, rotulo, resposta, motivo in ((4, "vazia", [], "veio com 0 em exercício para 5 cadeiras"),
                                        (5, "incompleta", sapl_([1, 2, 4]), "veio com 3 em exercício para 5 cadeiras"),
                                        (6, "que não abre", requests.HTTPError("HTTP 503", response=fora_do_ar), "503"),
                                        (6, "com outro formato", [{"parlamentar": 1}], "KeyError")):
        with cidade() as tmp:
            arq = tmp / "em_exercicio.csv"
            gravada, (_, antes, _) = arq.read_bytes(), montar(antes_de_vencer)
            try:
                ler(depois, resposta)
                subiu = False
            except Exception:  # noqa: BLE001 — a falha da lista não pode parar a folha e o SDP
                subiu = True
            ev = evento()
            caso(f"Fortaleza, {n}: a lista {rotulo} não é gravada nem para a coleta; fica a anterior, e ninguém entra nem sai",
                 not subiu and arq.read_bytes() == gravada and montar(antes_de_vencer)[1] == antes)
            caso(f"Fortaleza, {n}: a lista {rotulo} vai para a situação, com o dia da que ficou, e sai quando a lista volta",
                 ev.get("estado") == "recusado" and ev.get("tipo") == "leitura" and ev.get("lista_de") == "2026-12-15"
                 and ev["texto"].startswith("fica a lista de 15/12/2026") and motivo in ev["texto"]
                 and situacao.listas_antigas().get("vereadores/fortaleza", {}).get("lista_de") == "2026-12-15"
                 and (ler(depois, sapl_(todos)), evento().get("estado"))[1] == "aceito" and not situacao.listas_antigas())
    with cidade():
        try:
            ler(depois, TempoEsgotado("prazo (teste)"))
            subiu = False
        except TempoEsgotado:
            subiu = True
        caso("Fortaleza, 6: o fim do tempo da rodada segue para cima, sem marcar falha da lista", subiu and not evento())

    for rotulo, estragar in (("velha (mais de 60 dias)", None), ("que sumiu", lambda arq: arq.unlink()),
                             ("gravada vazia", lambda arq: arq.write_text("", encoding="utf-8"))):
        with cidade() as tmp:
            junto = lambda meta, por, valor: {"meta": {"tipos": [], "cidades": {"2304400": {**meta, "v": valor}}}, "p": list(por.values())}
            meta, por, _ = montar(antes_de_vencer)
            arq = tmp / "camaras.json"
            arq.write_text(json.dumps(junto(meta, por, "anterior")), encoding="utf-8")
            if estragar:
                estragar(tmp / "em_exercicio.csv")
            meta_n, por_n, _ = montar(date(2027, 3, 1) if estragar is None else depois)
            saida = vc.trava_cadeiras(junto(meta_n, por_n, "nova"), arq, "cid", ("meta", "cidades"))
            ev = next((e for a, e in util.ler_recusas().items() if a.endswith("#cid=2304400")), {})
            caso(f"Fortaleza, 7: com a lista {rotulo}, a montagem não entra: fica a parte anterior da cidade, e o motivo vai para a situação",
                 saida["meta"]["cidades"]["2304400"]["v"] == "anterior" and "_recusar" not in saida["meta"]["cidades"]["2304400"]
                 and sorted(p["id"] for p in saida["p"] if p["x"]) == sorted(p["id"] for p in por.values() if p["x"])
                 and ev.get("estado") == "recusado" and "sem a lista de quem está em exercício" in ev.get("texto", ""))


def _folha_de_outro_mes(caso):
    """27/12/2026: o arquivo de Minas listado como abril de 2026 trazia Romeu Zema como governador e Mateus Simões como vice,
    com os valores da lei de fev/2024 a jan/2025 (a troca foi em 22/03/2026). O mês com os dois sinais na mesma linha (fora do
    período no cargo e o subsídio de uma lei que não vigorava) não entra e não conta como lido; cada sinal sozinho fica, com
    aviso. Com o governador e o vice de Minas como estão em dados/governadores/governadores.json."""
    import json
    import tempfile
    from datetime import date
    from pathlib import Path
    from unittest import mock
    from .folhas_estaduais import comum as fc
    mg = next(e for e in json.loads(fc.CURADO.read_text(encoding="utf-8")) if e["uf"] == "MG")
    L = lambda am, tp, nome, sal: fc.linha(am, tp, nome, "VICE GOVERNADOR DO ESTADO" if tp == "vice" else "GOVERNADOR DO ESTADO",
                                           sal, {"salario": sal, "decimo": 0.0, "ferias": 0.0, "beneficios": None, "outros": 0.0})
    zema, simoes = "ROMEU ZEMA NETO", "MATEUS SIMOES DE ALMEIDA"
    with tempfile.TemporaryDirectory() as tmp:
        curado = Path(tmp) / "governadores.json"
        curado.write_text(json.dumps([mg], ensure_ascii=False), encoding="utf-8")
        avisos = []

        recusados_json = Path(tmp) / "meses_recusados.json"
        recusados = lambda: json.loads(recusados_json.read_text(encoding="utf-8")) if recusados_json.exists() else {}
        sem_dado = lambda meses: getattr(fc, "meses_sem_dado", lambda *a: [])("MG", meses)

        def gravar(linhas, meses, antes=(), limpar=True, dia=date(2026, 10, 22)):
            arq = Path(tmp) / "mg.csv"
            arq.unlink(missing_ok=True)
            if limpar:
                recusados_json.unlink(missing_ok=True)
            getattr(fc, "_avisos_mes", {}).clear()
            avisos.clear()
            with mock.patch.object(fc, "PASTA", Path(tmp)), mock.patch.object(fc, "CURADO", curado), \
                    mock.patch.object(fc, "log", lambda *a: None), mock.patch("coleta.onde.avisar", avisos.append), \
                    mock.patch("coleta.util._arquivo_gravados", lambda: Path(tmp) / "gravados.json"), \
                    mock.patch.object(fc, "_lido_em", lambda: dia, create=True):
                if antes:
                    fc.gravar("MG", list(antes), sorted({l["aaaamm"] for l in antes}))
                    getattr(fc, "_avisos_mes", {}).clear()
                    avisos.clear()
                fc.gravar("MG", linhas, meses)
                df = fc.ler("MG")
                falta = fc.a_fazer("MG", 202605, refazer=0)
            return {(int(r.aaaamm), r.tp, r.nome): float(r.salario) for r in df.itertuples()}, falta

        marco = [L(202603, "gov", zema, 30686.69), L(202603, "vice", simoes, 37660.94)]
        abril = [L(202604, "gov", zema, 39717.69), L(202604, "vice", simoes, 35745.92)]
        maio = [L(202605, "gov", simoes, 41845.49)]
        g, falta = gravar(abril + maio, [202604, 202605], antes=marco)
        caso("Folha de outro mês: abril de 2026 de Minas (quem saiu em 22/03, com a lei antiga) não entra e é pedido de novo",
             not any(k[0] == 202604 for k in g) and (202605, "gov", simoes) in g and (202603, "gov", zema) in g
             and 202604 in falta and any("04/2026 recusado" in a for a in avisos))
        motivo = ("O arquivo que o portal de dados abertos lista como abril de 2026, lido em 22/10/2026, trazia no cargo quem "
                  "tinha saído em 22/03/2026, com os valores da lei antiga. Por isso, não o usamos.")
        caso("Folha de outro mês: o motivo do mês recusado fica em meses_recusados.json, com o dia da leitura",
             recusados() == {"MG": {"202604": motivo}})
        with mock.patch.object(fc, "PASTA", Path(tmp)):
            caso("Folha de outro mês: o mês recusado no meio da folha vai para o site (mf.sd); depois do último mês, não",
                 sem_dado({202603, 202605}) == [[202604, motivo]] and sem_dado({202602, 202603}) == []
                 and sem_dado({202603, 202604, 202605}) == [])
            from . import governadores as G
            with mock.patch.object(fc, "CURADO", curado):
                mf = G.montar([mg], date(2026, 12, 23))[0].get("mf", {})
            caso("Folha de outro mês: a montagem dos governadores põe o mês recusado em mf.sd", mf.get("sd") == [[202604, motivo]])
        # a rodada seguinte, com o mesmo arquivo da fonte, sobre a lista da anterior: o texto fica o da primeira leitura
        primeira = recusados_json.read_bytes() if recusados_json.exists() else b""
        g, _ = gravar(abril + maio, [202604, 202605], antes=marco, limpar=False, dia=date(2026, 12, 29))
        caso("Folha de outro mês: recusado de novo em outra rodada (29/12), o motivo fica com o dia da primeira leitura (22/10)",
             recusados() == {"MG": {"202604": motivo}} and recusados_json.read_bytes() == primeira)
        # a terceira rodada: o portal trocou o arquivo, e o novo também não serve, por outro motivo (quem só entrou no cargo depois)
        g, _ = gravar([L(202604, "gov", "CLEITON GONTIJO DE AZEVEDO", 39717.69)] + maio, [202604, 202605], antes=marco,
                      limpar=False, dia=date(2027, 1, 12))
        caso("Folha de outro mês: recusado de novo com outro motivo (o arquivo mudou), entra o texto novo, com a data nova",
             recusados() == {"MG": {"202604": "O arquivo que o portal de dados abertos lista como abril de 2026, lido em 12/01/2027, "
                                               "trazia no cargo quem só entrou no cargo em 06/01/2027, com os valores da lei antiga. "
                                               "Por isso, não o usamos."}})
        g, _ = gravar([L(202604, "gov", simoes, 41845.49)], [202604], limpar=False)
        caso("Folha de outro mês: o mês recusado que entra sai de meses_recusados.json",
             (202604, "gov", simoes) in g and recusados_json.exists() and recusados() == {})
        g, _ = gravar(abril, [202604], antes=marco + [L(202604, "gov", simoes, 41845.49)])
        caso("Folha de outro mês: o que já estava gravado do mês recusado continua",
             set(k for k in g if k[0] == 202604) == {(202604, "gov", simoes)})
        jan = [L(202501, "gov", zema, 39717.69), L(202501, "vice", simoes, 35745.92)]
        g, _ = gravar(jan, [202501])
        caso("Folha de outro mês: janeiro de 2025 de Minas (a lei de fev/2024 ainda valia) entra, sem aviso",
             len(g) == 2 and abs(g[(202501, "gov", zema)] - 39717.69) < 0.01 and not avisos)
        g, _ = gravar([L(202604, "gov", zema, 12345.67)] + maio, [202604, 202605])
        caso("Folha de outro mês: acerto de quem saiu, no mês seguinte, entra (um sinal só), com aviso",
             (202604, "gov", zema) in g and any("fora do período" in a for a in avisos))
        g, _ = gravar([L(202605, "gov", simoes, 39717.69)], [202605])
        caso("Folha de outro mês: o valor de uma lei antiga com quem está no cargo entra (um sinal só), com aviso",
             (202605, "gov", simoes) in g and any("não vigorava" in a for a in avisos))
        g, _ = gravar(abril + [L(202604, "gov", simoes, 41845.49)], [202604])
        caso("Folha de outro mês: com quem ocupou o cargo no mês inteiro no arquivo, o mês entra, com aviso",
             (202604, "gov", simoes) in g and (202604, "gov", zema) in g and avisos)


def _cedido_pago_como_os_outros(caso):
    """28/12/2026: em Salvador, a marca de cedido saía só do vínculo ("regime especial outra esfera"), e uma secretária com
    esse vínculo, paga pela Prefeitura como os colegas em todos os meses, ficava fora das comparações, com o aviso de que a
    Prefeitura pagava só uma parte. A marca só vale no mês pago abaixo de 95% da mediana dos outros secretários, ou sem
    pagamento. Nomes inventados."""
    from unittest import mock
    from .prefeituras import comum as pc
    pago_a_menos = getattr(pc, "cedido_pago_a_menos", lambda linhas: linhas)  # no código antigo, a marca fica como veio
    L = lambda am, nome, sal, ced, tp="se": {"aaaamm": am, "tp": tp, "nome": nome, "pasta": "Secretaria Municipal de Teste",
                                            "salario": sal, "decimo": 0.0, "outros": 0.0, "bruta": sal, "cedido": ced}
    colegas = [L(am, f"SECRETARIO {i}", 30440.23, 0) for am in (202601, 202602) for i in range(4)]
    linhas = pd.DataFrame(colegas + [
        L(202601, "ANA PAGA INTEIRO", 30440.23, 1), L(202602, "ANA PAGA INTEIRO", 30440.23, 1),
        L(202601, "BETO SEM PAGAMENTO", 0.0, 1), L(202602, "BETO SEM PAGAMENTO", 0.0, 1),
        L(202601, "CIDA PAGA EM PARTE", 24352.18, 1), L(202602, "CIDA PAGA EM PARTE", 28300.00, 1),  # 80% e 93%
        L(202601, "DECIO DA SILVA", 30440.23, 1), L(202602, "DECIO SILVA", 12000.00, 1),  # o mesmo nome sem o "da"
        L(202601, "EVA EM DOIS CARGOS", 15220.12, 1), L(202601, "EVA EM DOIS CARGOS", 15220.11, 1),  # duas linhas no mês
    ])
    r = pago_a_menos(linhas)
    marca = lambda nome, am: int(r[(r.nome == nome) & (r.aaaamm == am)].cedido.max())
    caso("Cedido: pago como os outros secretários em todos os meses, a marca sai",
         marca("ANA PAGA INTEIRO", 202601) == 0 and marca("ANA PAGA INTEIRO", 202602) == 0)
    caso("Cedido: sem pagamento da Prefeitura, a marca fica", marca("BETO SEM PAGAMENTO", 202601) == 1 and marca("BETO SEM PAGAMENTO", 202602) == 1)
    caso("Cedido: pago abaixo dos outros (80% e 93% da mediana), a marca fica",
         marca("CIDA PAGA EM PARTE", 202601) == 1 and marca("CIDA PAGA EM PARTE", 202602) == 1)
    caso("Cedido: mês a mês, com o nome escrito de dois jeitos", marca("DECIO DA SILVA", 202601) == 0 and marca("DECIO SILVA", 202602) == 1)
    caso("Cedido: duas linhas no mesmo mês somam", marca("EVA EM DOIS CARGOS", 202601) == 0)
    caso("Cedido: os outros números não mudam", len(r) == len(linhas) and abs(r.salario.sum() - linhas.salario.sum()) < 0.01)
    poucos = pd.DataFrame([L(202601, "SECRETARIO 1", 30440.23, 0), L(202601, "SECRETARIO 2", 30440.23, 0),
                           L(202601, "ANA PAGA INTEIRO", 30440.23, 1)])
    caso("Cedido: com menos de 3 outros secretários pagos no mês, a marca fica",
         int(pago_a_menos(poucos).cedido.max()) == 1)
    vice = pd.DataFrame(colegas + [L(202601, "FABIO VICE", 30440.23, 1, tp="vp")])
    caso("Cedido: só o secretário perde a marca (o prefeito e o vice ficam como vieram)",
         int(pago_a_menos(vice).query("tp == 'vp'").cedido.max()) == 1)
    # pela montagem inteira: a página de quem é pago como os outros fica sem "ced" (sem o aviso e com as comparações)
    cfg = {"cod": 9999999, "n": "Teste", "uf": "BA", "de": "de Teste", "casa": "Prefeitura de Teste", "inicio": 202501,
           "fonte": "https://exemplo.gov.br", "pagina": "https://exemplo.gov.br", "notas": []}
    with mock.patch.object(pc, "eleitos_executivo", lambda *a, **k: {}), mock.patch.object(pc, "_vereadores", lambda cod: {}):
        _, pessoas = pc.montar(cfg, linhas)
    ced = {p["id"].removeprefix("pre-9999999-"): p.get("ced", 0) for p in pessoas}
    caso("Cedido: na montagem, sem a marca quem é pago como os outros, com ela quem não recebe ou recebe menos",
         ced.get("ana-paga-inteiro") == 0 and ced.get("beto-sem-pagamento") == 2 and ced.get("cida-paga-em-parte") == 2
         and ced.get("decio-silva") == 1 and ced.get("eva-em-dois-cargos") == 0)


def _cota_formatos(caso):
    """Sinal da cota da Câmara (12/2026): nos arquivos baixados em 29/12/2026, vlrLiquido passou a vir negativo nos
    reembolsos, positivo nas compras da Câmara (SIGEPA) e na complementação do auxílio-moradia; a soma dos quatro anos deu
    -624 milhões e a conferência barrou a rodada. coleta/camara.cota() de verdade, com arquivos montados aqui nos dois
    formatos: os mesmos valores nos dois, o estorno desconta, a glosa fica de fora, a complementação é positiva; o formato é
    reconhecido em cada arquivo, e o arquivo que não está em nenhum dos dois para a coleta antes de gravar."""
    import io
    import os
    import tempfile
    import zipfile
    from pathlib import Path
    from unittest import mock

    import pandas as pd

    from . import camara
    from .config import LEGISLATURA

    reemb = "COMBUSTÍVEIS E LUBRIFICANTES."
    divulg = "DIVULGAÇÃO DA ATIVIDADE PARLAMENTAR."
    locacao = "LOCAÇÃO OU FRETAMENTO DE VEÍCULOS AUTOMOTORES"
    # (deputado, mês, tipo, documento, glosa, líquido no formato "documento", líquido no formato "reembolso negativo")
    base = ([(1, 3, reemb, 100.0, 0.0, 100.0, -100.0)] * 60 + [  # 60: a parcela abaixo é 1 linha em 68 (MAX_OUTRAS_LINHAS)
        (1, 3, divulg, 1000.0, 200.0, 800.0, -800.0),  # glosa: fica de fora do líquido
        (1, 3, camara.SIGEPA, 1500.0, 0.0, 1500.0, 1500.0),
        (1, 3, camara.SIGEPA, -1500.0, 0.0, -1500.0, -1500.0),  # o estorno da passagem acima
        (1, 3, camara.SIGEPA, 700.0, 0.0, 700.0, 700.0),
        (1, 4, camara.SIGEPA, -350.5, 0.0, -350.5, -350.5),  # mês só com o crédito: negativo
        (1, 3, camara.COMPLEMENTACAO, 1200.0, 0.0, -1200.0, 1200.0),
        (2, 1, locacao, 6805.82, 528.49, 6277.33, -6277.33),  # parcela do documento com glosa (Câmara, jan/2025) ...
        (2, 1, locacao, 6805.82, 528.49, 528.49, 528.49),  # ... e a glosa paga depois, positiva nos dois
    ])
    esperado = {(1, 3, reemb): 6000.0, (1, 3, divulg): 800.0, (1, 3, camara.SIGEPA): 700.0, (1, 4, camara.SIGEPA): -350.5,
                (1, 3, camara.COMPLEMENTACAO): 1200.0, (2, 1, locacao): 6805.82}

    def arquivo(pasta, ano, linhas, formato, sem_legislatura=()):
        col = 5 if formato == "documento" else 6
        df = pd.DataFrame([{"ideCadastro": str(d), "codLegislatura": "" if i in sem_legislatura else str(LEGISLATURA),
                            "numAno": str(ano), "numMes": str(m), "txtDescricao": tp, "vlrDocumento": str(doc),
                            "vlrGlosa": str(gl), "vlrLiquido": str(l[col - 5])}
                           for i, (d, m, tp, doc, gl, *l) in enumerate(linhas)])
        arq = pasta / "cota" / f"Ano-{ano}.csv.zip"
        arq.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(arq, "w") as z:
            texto = io.StringIO()
            df.to_csv(texto, sep=";", index=False)
            z.writestr(f"Ano-{ano}.csv", texto.getvalue())
        os.utime(arq)  # recém-baixado: cota() não baixa de novo

    def rodar(arquivos):
        """(camara_cota.csv lido como {(ano, deputado, mês, tipo): valor} ou None, o erro ou None, o log)."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for ano, linhas, formato, *sem in arquivos:
                arquivo(tmp / "cache", ano, linhas, formato, *sem)
            (tmp / "brutos").mkdir()
            (tmp / "brutos" / "camara_cota.csv").write_text("o anterior\n", encoding="utf-8")
            msgs = []
            with mock.patch.object(camara, "C", tmp / "cache"), mock.patch.object(camara, "BRUTOS", tmp / "brutos"), \
                    mock.patch.object(camara, "ANOS", [a[0] for a in arquivos]), mock.patch.object(camara, "log", msgs.append), \
                    mock.patch.object(camara, "baixar", mock.Mock(side_effect=AssertionError("sem rede no teste"))):
                try:
                    camara.cota()
                    erro = None
                except Exception as e:  # noqa: BLE001
                    erro = e
            texto = (tmp / "brutos" / "camara_cota.csv").read_text(encoding="utf-8")
            if texto == "o anterior\n":
                return None, erro, msgs
            out = pd.read_csv(tmp / "brutos" / "camara_cota.csv")
            return {(r.ano, r.id_deputado, r.mes, r.tipo): r.valor for r in out.itertuples()}, erro, msgs

    def do_ano(r, ano=2025):
        return None if r is None else {k[1:]: v for k, v in r.items() if k[0] == ano}

    def igual(a, b):
        return a is not None and set(a) == set(b) and all(abs(a[k] - b[k]) < 0.005 for k in b)

    antigo, e1, log1 = rodar([(2025, base, "documento")])
    novo, e2, log2 = rodar([(2025, base, "reembolso negativo")])
    antigo, novo = do_ano(antigo), do_ano(novo)
    caso("cota, formato antigo (sinal do documento): reconhecido, com os valores certos", e1 is None and igual(antigo, esperado)
         and any("2025 documento" in m for m in log1))
    caso("cota, formato novo (reembolso negativo): reconhecido, com os mesmos valores", e2 is None and igual(novo, esperado)
         and any("2025 reembolso negativo" in m for m in log2))
    caso("cota: o estorno e o crédito das passagens continuam descontando nos dois formatos",
         all(r is not None and abs(r[(1, 3, camara.SIGEPA)] - 700.0) < 0.005 and abs(r[(1, 4, camara.SIGEPA)] + 350.5) < 0.005
             for r in (antigo, novo)))
    caso("cota: a complementação do auxílio-moradia é positiva nos dois formatos, e a glosa fica de fora",
         all(r is not None and abs(r[(1, 3, camara.COMPLEMENTACAO)] - 1200.0) < 0.005 and abs(r[(1, 3, divulg)] - 800.0) < 0.005
             for r in (antigo, novo)))
    juntos, e3, log3 = rodar([(2025, base, "documento"), (2026, base, "reembolso negativo")])
    caso("cota: na mesma leitura, um arquivo em cada formato (o do cache e o baixado agora): os dois aceitos",
         e3 is None and igual(do_ano(juntos, 2025), esperado) and igual(do_ano(juntos, 2026), esperado)
         and any("2025 documento, 2026 reembolso negativo" in m for m in log3))
    # metade dos reembolsos em cada formato: não é nenhum dos dois
    mist = [(d, m, tp, doc, gl, l1, l1 if i % 2 else l2) for i, (d, m, tp, doc, gl, l1, l2) in enumerate(base)]
    r4, e4, _ = rodar([(2025, mist, "reembolso negativo")])
    caso("cota: arquivo com os dois sinais misturados para a coleta antes de gravar (camara_cota.csv fica como estava)",
         r4 is None and isinstance(e4, camara.FormatoDaCota) and "nenhum formato conhecido" in str(e4))
    poucas = [l for l in base if l[2] != reemb][:4]
    r5, e5, log5 = rodar([(2025, base, "reembolso negativo"), (2026, poucas, "documento")])
    caso("cota: o arquivo do ano que começa, com poucas linhas, vale se outro arquivo da leitura tem o formato reconhecido",
         e5 is None and r5 is not None and any("2026 poucas linhas" in m for m in log5))
    # a complementação de fev/2023 veio sem o código da legislatura nos arquivos de 29/12/2026; a de antes da legislatura, não
    inicio = camara.INICIO_LEGISLATURA
    extra = [(3, inicio[1], camara.COMPLEMENTACAO, 3947.0, 0.0, -3947.0, 3947.0),
             (3, inicio[1] - 1, camara.COMPLEMENTACAO, 1000.0, 0.0, -1000.0, 1000.0)]
    r7, e7, _ = rodar([(inicio[0], base + extra, "reembolso negativo", {len(base), len(base) + 1})])
    caso("cota: a linha sem o código da legislatura entra pelo mês (a complementação de fev/2023), e a de antes dela não",
         e7 is None and r7 is not None and abs(r7.get((inicio[0], 3, inicio[1], camara.COMPLEMENTACAO), 0) - 3947.0) < 0.005
         and (inicio[0], 3, inicio[1] - 1, camara.COMPLEMENTACAO) not in r7)
    r6, e6, _ = rodar([(2026, poucas, "documento")])
    caso("cota: sem nenhum arquivo com linhas que bastem para reconhecer o formato, a coleta para", r6 is None
         and isinstance(e6, camara.FormatoDaCota))



def _cota_total_do_site(caso):
    """Cota da Câmara completada pelo total mensal do site (padronizar.completar_cota_com_site, camara._cota_site_ano):
    o total lido antes do arquivo anual não completa nada, e a coleta o relê; o total sem o sinal vale com o sinal de menos
    também quando difere um pouco da soma negativa dos arquivos; e a glosa estranha vira aviso (camara.glosas_estranhas)."""
    import os
    import tempfile
    import time
    import zipfile
    from pathlib import Path
    from unittest import mock

    from . import camara, padronizar
    from .util import ler_json

    # o total sem o sinal, com uma nota lançada entre as leituras (R$ 13,01 de diferença): vale com o sinal de menos
    caso("cota: total do site sem o sinal e um pouco diferente da soma negativa dos arquivos vale negativo",
         abs(padronizar.total_do_site(1524.59, -1511.58) + 1524.59) < 0.005
         and abs(padronizar.total_do_site(1000.0, -960.0) + 1000.0) < 0.005)
    caso("cota: com mais de 5% de diferença (o mês da lacuna), fica o total do site",
         abs(padronizar.total_do_site(1000.0, -850.0) - 1000.0) < 0.005 and abs(padronizar.total_do_site(0.5, -0.4) - 0.5) < 0.005)

    # deputado 6: jan a jul/2025 batem com o site; em out/2025 o arquivo (baixado em 29/12) tem uma nota que o total do site,
    # lido antes dele, não tinha: o total velho desconta o que existe
    cota = pd.DataFrame([(6, 2025, m, "COMBUSTÍVEIS", 2000.0) for m in range(1, 13)] + [(6, 2025, 10, "HOSPEDAGEM", 1739.83)],
                        columns=["id_deputado", "ano", "mes", "tipo", "valor"])

    def site(lido_em):
        s = pd.DataFrame([(6, 2025, m, 2000.0) for m in range(1, 13)], columns=["id_deputado", "ano", "mes", "total_site"])
        if lido_em is not None:
            s["lido_em"] = lido_em
        return s
    arquivos = {"2025": "2026-12-29T18:55:00"}

    def completar(s, arq):
        try:
            return {(i, a, m): v for i, a, m, _, v in padronizar.completar_cota_com_site(cota, s, {6: "f"}, arq)}
        except TypeError:
            return None
    velho = completar(site("2026-12-12T20:19:00"), arquivos)
    caso("cota: o total do site lido antes do arquivo anual não completa nada, e fica anotado",
         velho == {} and padronizar._COTA_SITE_VELHO == {"2025": 1})
    caso("cota: sem a hora da leitura do total ou sem a do arquivo, também não",
         completar(site(None), arquivos) == {} and completar(site("2026-12-30T10:00:00"), {}) == {})
    novo = completar(site("2026-12-30T10:00:00"), arquivos)
    caso("cota: o total lido depois do arquivo completa como antes", novo is not None and abs(novo.get((6, 2025, 10), 0) + 1739.83) < 0.005
         and padronizar._COTA_SITE_VELHO == {})

    # a coleta relê o total guardado que é mais velho que o arquivo anual, também num ano que já não é relido
    ano = camara.HOJE.year - 2
    html = (f"<table><tr><td>Valor gasto da cota por Mês/ano</td></tr><tr><td>Março/{ano}</td><td>R$ 1.234,56</td></tr></table>")
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "cota_site_v2" / f"7_{ano}.json"
        arq.parent.mkdir()
        arq.write_text('[{"mes": 3, "total_site": 999.0}]', encoding="utf-8")
        antes = time.time() - 86400
        os.utime(arq, (antes, antes))
        pedidos = []

        def baixar(url, params=None, **k):
            pedidos.append(params)
            return mock.Mock(text=html)
        with mock.patch.object(camara, "C", Path(tmp)), mock.patch.object(camara, "baixar", baixar):
            try:
                camara._cota_site_ano((7, ano, 77, antes - 3600))
                ficou = camara._cota_site_ano((7, ano, 77, time.time() - 60)) or ler_json(arq)
            except ValueError:
                ficou = None
        caso("cota: o total guardado depois do arquivo anual não é lido de novo, e o mais velho é",
             len(pedidos) == 1 and ficou == [{"mes": 3, "total_site": 1234.56}])

    # o arquivo anual baixado de novo, com o mesmo conteúdo: a hora que vale é a da cópia anterior (o total do site lido depois
    # dela não é lido de novo); com outro conteúdo, a da cópia nova
    hora = getattr(camara, "hora_do_conteudo", None)

    def zipar(arq, texto, quando):
        with zipfile.ZipFile(arq, "w") as z:
            z.writestr(f"Ano-{ano}.csv", texto)
        os.utime(arq, (quando, quando))
    with tempfile.TemporaryDirectory() as tmp:
        arq = Path(tmp) / "cota" / f"Ano-{ano}.csv.zip"
        arq.parent.mkdir()
        t0 = time.time() - 10 * 86400
        with mock.patch.object(camara, "C", Path(tmp)), \
                mock.patch.object(camara, "CONTEUDO_COTA", Path(tmp) / "cota" / "conteudo.json", create=True):
            try:
                sem = hora(ano) if hora else "sem a função"
                zipar(arq, "a;b\n1;2\n", t0)
                primeira = hora(ano) if hora else None
                zipar(arq, "a;b\n1;2\n", t0 + 86400)  # baixado de novo, igual
                igual = hora(ano) if hora else None
                zipar(arq, "a;b\n1;3\n", t0 + 2 * 86400)  # baixado de novo, com outro conteúdo
                outro = hora(ano) if hora else None
            except Exception as e:  # noqa: BLE001
                sem = primeira = igual = outro = repr(e)
        caso("cota: sem o arquivo anual não há hora; a primeira cópia vale pela hora dela",
             sem is None and primeira is not None and abs(primeira - t0) < 1)
        caso("cota: o arquivo anual baixado de novo e igual fica com a hora da cópia anterior",
             igual is not None and abs(igual - t0) < 1)
        caso("cota: o arquivo anual com outro conteúdo vale pela hora da cópia nova",
             outro is not None and abs(outro - (t0 + 2 * 86400)) < 1)

    glosa = pd.DataFrame({"vlrDocumento": ["100", "100", "100", "-50", "100"], "vlrGlosa": ["150", "100", "100", "0", "10"],
                          "vlrLiquido": ["0", "5", "0", "-50", "90"]})
    contar = getattr(camara, "glosas_estranhas", None)
    caso("cota: glosa maior que o documento, ou igual a ele com valor líquido, conta para o aviso",
         contar is not None and contar(glosa) == 2)


def _trava_da_cota(caso):
    """Trava da cota (padronizar.conferir_soma_da_cota): a soma de um ano nos arquivos que foge do oficial de um jeito que só
    um erro de leitura explica (o sinal trocado) para a montagem da Câmara; a diferença pequena passa (fica para a conferência)."""
    from . import padronizar

    def dados(fator, anos=(2025,), por_mes=40000.0):
        cota = pd.DataFrame([(d, a, m, "COMBUSTÍVEIS", por_mes * fator) for d in range(1, 31) for a in anos for m in range(1, 13)],
                            columns=["id_deputado", "ano", "mes", "tipo", "valor"])
        site = pd.DataFrame([(d, a, m, por_mes) for d in range(1, 31) for a in anos if a >= 2025 for m in range(1, 13)],
                            columns=["id_deputado", "ano", "mes", "total_site"])
        return cota, site

    conferir_soma = getattr(padronizar, "conferir_soma_da_cota", lambda *a: None)
    fora = getattr(padronizar, "CotaForaDoOficial", RuntimeError)

    def trava(cota, site, anterior=None):
        try:
            conferir_soma(cota, site, anterior)
            return None
        except fora as e:
            return str(e)
    caso("trava da cota: arquivos iguais ao total do site passam", trava(*dados(1.0)) is None)
    caso("trava da cota: diferença pequena (3%) passa e fica para a conferência", trava(*dados(0.97)) is None)
    caso("trava da cota: o mês da lacuna (arquivos 30% abaixo do site) passa", trava(*dados(0.7)) is None)
    erro = trava(*dados(-1.0))
    caso("trava da cota: soma com o sinal trocado para a montagem, com o ano e os dois totais",
         erro is not None and "2025:" in erro and "R$ -14,4 mi nos arquivos" in erro and "R$ 14,4 mi no total do site" in erro)
    cota, site = dados(1.0, anos=(2023, 2025))
    caso("trava da cota: ano sem o total do site perto da base anterior (1%) passa",
         trava(cota, site, {2023: 14.4e6 * 1.01, 2025: 1.0}) is None)
    erro = trava(cota, site, {2023: 14.4e6 * 2})
    caso("trava da cota: ano sem o total do site longe da base anterior para a montagem", erro is not None and "2023:" in erro
         and "na base anterior" in erro)
    caso("trava da cota: ano pequeno (o que começa) e ano sem nenhum oficial não são comparados",
         trava(*dados(-1.0, por_mes=100.0)) is None and trava(dados(-1.0, anos=(2024,))[0], dados(1.0)[1].iloc[0:0], {}) is None)


def _partes_seguradas(caso):
    """A parte da base que ficou como na base anterior tem de ser a publicada (a do último commit), linha por linha e valor
    por valor (conferir.partes_seguradas): diferente é erro nosso e trava a publicação."""
    from . import conferir
    comparar = getattr(conferir, "partes_seguradas", None)

    def base(*linhas):
        return pd.DataFrame(linhas, columns=["id_politico", "ano", "mes", "grupo", "categoria", "descricao", "valor", "rateado"])
    publicada = base(("dep-1", 2025, 1, "custa", "cota_parlamentar", "Combustíveis", 0.3, False),
                     ("dep-1", 2025, None, "ganha", "salario", "Subsídio", 100.0, True),
                     ("sen-2", 2025, 2, "custa", "cota_parlamentar", "Passagens", 50.0, False))
    seg = {"camara": {"dados_de": "2026-12-12T10:00:00"}}

    def rodar(agora, ant=seg, pub=publicada):
        if comparar is None:
            return None
        return {c: (igual, texto) for c, igual, texto in comparar(ant, agora, pub)}
    # a mesma base, com o valor de outra conta (0,1 + 0,2) e o rateado como texto: igual
    mesma = base(("dep-1", 2025, 1, "custa", "cota_parlamentar", "Combustíveis", 0.1 + 0.2, "False"),
                 ("dep-1", 2025, None, "ganha", "salario", "Subsídio", 100.0, "True"),
                 ("sen-2", 2025, 2, "custa", "cota_parlamentar", "Passagens", 51.0, False))
    r = rodar(mesma)
    caso("partes seguradas: a Câmara igual à publicada passa (o Senado, que não ficou segurado, pode mudar)",
         r is not None and r["camara"][0] is True and "12/" not in r["camara"][1] and "2026-12-12" in r["camara"][1])
    um_centavo = mesma.assign(valor=[0.31, 100.0, 51.0])
    r = rodar(um_centavo)
    caso("partes seguradas: um centavo de diferença na parte segurada é diferente", r is not None and r["camara"][0] is False
         and "DIFERENTE" in r["camara"][1] and "dep-1" in r["camara"][1])
    r = rodar(mesma.iloc[[0, 2]])
    caso("partes seguradas: uma linha a menos na parte segurada é diferente", r is not None and r["camara"][0] is False)
    r = rodar(mesma, ant={"senado": {"dados_de": "2026-12-12"}})
    caso("partes seguradas: o Senado segurado e diferente da publicada também", r is not None and r["senado"][0] is False)
    r = rodar(mesma, pub=None)
    caso("partes seguradas: sem a base publicada, não comparada (None)", r is not None and r["camara"][0] is None)
    r = rodar(mesma, ant={"tribunal": {}})
    caso("partes seguradas: parte desconhecida não passa", r is not None and r["tribunal"][0] is False)

def _senado_ano_fechado(caso):
    """Senado (12/2026): o total de "recursos utilizados" de um ano fechado não era relido nunca, e os créditos que o Senado
    lançou depois na lista da cota (63, de 2023 e 2024, entre 09 e 12/2026) deram 8 diferenças na conferência de 29/12/2026.
    A coleta relê o ano fechado quando o arquivo é mais velho que a lista da cota do ano; a conferência, diante de uma
    diferença num ano fechado com o total guardado antigo, relê aquele senador e ano uma vez e compara de novo."""
    import json
    import os
    import tempfile
    import time
    from pathlib import Path
    from unittest import mock

    import pandas as pd
    import requests

    from . import conferir, senado
    from .config import ANO_ABERTO, HOJE

    # fechado: dois anos antes do que ainda recebe notas (em janeiro, o do ano anterior): o ano logo antes dele é relido toda
    # semana, com ou sem 404 (senado._recursos)
    fechado, atual = ANO_ABERTO - 2, HOJE.year

    class Resposta:
        def __init__(self, total):
            self.total = total

        def json(self):
            return {"data": [] if self.total is None else [{"cotas": {"totalValor": self.total}}]}

    def montar(tmp, ano, total_guardado, recursos_mais_velho=True):
        for pasta in ("ceaps", "recursos"):
            (tmp / "senado" / pasta).mkdir(parents=True, exist_ok=True)
        ceaps, rec = tmp / "senado" / "ceaps" / f"{ano}.json", tmp / "senado" / "recursos" / f"1_{ano}.json"
        ceaps.write_text("[]", encoding="utf-8")
        rec.write_text(json.dumps([{"cotas": {"totalValor": total_guardado}}]), encoding="utf-8")
        agora = time.time()
        os.utime(rec, (agora - 10 * 86400,) * 2 if recursos_mais_velho else (agora,) * 2)
        os.utime(ceaps, (agora - 86400,) * 2)
        return rec

    def conferir_um(ano, em_exercicio=True, resposta=900.0, recursos_mais_velho=True):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            rec = montar(tmp, ano, 1000.0, recursos_mais_velho)
            bruto = pd.DataFrame([{"id_senador": 1, "ano": ano, "valor": 900.0}])
            erro = resposta if isinstance(resposta, Exception) else None
            pedido = mock.Mock(side_effect=erro) if erro else mock.Mock(return_value=Resposta(resposta))
            with mock.patch.object(senado, "C", tmp / "senado"), mock.patch.object(conferir, "CACHE", tmp), \
                    mock.patch.object(senado, "baixar", pedido):
                r = conferir.comparar_cota_senado([{"id": "sen-1", "nome": "Fulano", "em_exercicio": em_exercicio}], bruto)[:5]
            return r, pedido.call_count, json.loads(rec.read_text(encoding="utf-8"))

    (total, difs, _, _, relidos), pedidos, guardado = conferir_um(fechado)
    caso("Senado: diferença num ano fechado com o total guardado antigo: relido uma vez, e a diferença some",
         total == 1 and difs == 0 and pedidos == 1 and len(relidos) == 1 and guardado[0]["cotas"]["totalValor"] == 900.0)
    (total, difs, _, _, _), pedidos, _ = conferir_um(fechado, resposta=1000.0)
    caso("Senado: relido e ainda diferente: vale a diferença", difs == 1 and pedidos == 1)
    (total, difs, _, _, relidos), pedidos, _ = conferir_um(fechado, resposta=requests.ConnectionError("fora (teste)"))
    caso("Senado: o Senado não responde à releitura: vale a diferença, e a conferência segue",
         difs == 1 and pedidos == 1 and "não pôde ser lido" in relidos[0])
    (total, difs, _, _, _), pedidos, _ = conferir_um(fechado, resposta=None)
    caso("Senado: a releitura sem total não apaga a diferença", difs == 1 and total == 1)
    for nome, kw in (("o total guardado mais novo que a lista da cota", {"recursos_mais_velho": False}),
                     ("o ano em andamento", {"ano": atual})):
        kw.setdefault("ano", fechado)
        (total, difs, _, _, _), pedidos, _ = conferir_um(**kw)
        caso(f"Senado: sem releitura na conferência para {nome} (a diferença fica)", pedidos == 0 and difs == 1)
    (total, difs, _, ignorados, _), pedidos, _ = conferir_um(fechado, em_exercicio=False)
    caso("Senado: sem releitura de quem não está em exercício (a API responde 404; continua fora da comparação)",
         pedidos == 0 and ignorados == 1)
    # a coleta: o ano fechado é relido quando o arquivo é mais velho que a lista da cota; o mais novo, não
    for mais_velho, esperado in ((True, 1), (False, 0)):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            montar(tmp, fechado, 1000.0, mais_velho)
            pedido = mock.Mock(return_value=Resposta(900.0))
            with mock.patch.object(senado, "C", tmp / "senado"), mock.patch.object(senado, "baixar", pedido):
                senado._recursos(("1", fechado))
        caso(f"Senado: a coleta {'relê' if esperado else 'não relê'} o ano fechado com o total "
             f"{'mais velho' if mais_velho else 'mais novo'} que a lista da cota", pedido.call_count == esperado)
    # a API responde 404 (o senador saiu entre as leituras): num ano fechado, o total guardado não vira uma lista vazia
    def nao_achou():
        e = requests.HTTPError("404 (teste)")
        e.response = mock.Mock(status_code=404)
        return e
    (total, difs, _, _, relidos), pedidos, guardado = conferir_um(fechado, resposta=nao_achou())
    caso("Senado: 404 na releitura de um ano fechado na conferência: o total guardado fica, e a diferença vale",
         pedidos == 1 and difs == 1 and guardado == [{"cotas": {"totalValor": 1000.0}}] and "não deu o total" in relidos[0])
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rec = montar(tmp, fechado, 1000.0, True)
        pedido = mock.Mock(side_effect=nao_achou())
        with mock.patch.object(senado, "C", tmp / "senado"), mock.patch.object(senado, "baixar", pedido):
            senado._recursos(("1", fechado))
            senado._recursos(("1", fechado))
        guardado = json.loads(rec.read_text(encoding="utf-8"))
    caso("Senado: 404 na releitura de um ano fechado na coleta: o total guardado fica, e não se pede de novo na mesma lista",
         guardado == [{"cotas": {"totalValor": 1000.0}}] and pedido.call_count == 1)


if __name__ == "__main__":
    sys.exit(executar())
