"""Testes da virada do ano: as rodadas de janeiro, com o relógio simulado e sem rede (as fontes são de mentira).

O que não pode acontecer (varredura de 30/12/2026): o arquivo do ano novo que ainda não existe derrubar a coleta inteira; um erro
nele levar junto os dados do ano que acabou; o ano que acabou deixar de ser relido em janeiro; e o site mostrar o ano novo com
R$ 0 de salário. As datas são sempre dadas aqui, nunca a de hoje.

    python3 -m coleta.testes_virada
"""
import io
import json
import os
import sys
import tempfile
import time
import zipfile
from contextlib import ExitStack, contextmanager
from datetime import date
from pathlib import Path
from unittest import mock

import pandas as pd
import requests

from . import ano_novo, assembleias, atividade, camara, conferir, config, onde, padronizar, senado, site, util
from .assembleias import ms, sc
from .tce import comum as tce_comum
from .tce import rj

JAN = date(2027, 1, 5)
SITE = "https://www.camara.leg.br"
DEPUTADOS = [{"id": 1, "nome": "Ana", "uf": "SP"}, {"id": 2, "nome": "Beto", "uf": "RJ"}]
CAB_COTA = "ideCadastro;nuDeputadoId;codLegislatura;numAno;numMes;txtDescricao;vlrDocumento;vlrGlosa;vlrLiquido"


# ---------------------------------------------------------------- respostas de mentira
def _resposta(codigo=200, conteudo=b"", url="https://fonte/x"):
    r = requests.Response()
    r.status_code, r.url = codigo, url
    r._content = conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8")
    r.encoding = "utf-8"
    return r


def _zip(texto):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("Ano.csv", texto)
    return b.getvalue()


def _erro(codigo, url):
    """Como util.baixar: a resposta de erro vira HTTPError com a resposta junto."""
    return requests.HTTPError(f"HTTP {codigo} em {url}", response=_resposta(codigo, url=url))


def _base(pasta, linhas):
    """dados/processados de mentira: linhas = [(id, ano, mes, categoria, descrição, valor)]."""
    pasta.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(linhas, columns=["id_politico", "ano", "mes", "categoria", "descricao", "valor"])
    df.to_csv(pasta / "lancamentos.csv.gz", index=False)
    (pasta / "politicos.json").write_text(json.dumps([{"id": "dep-1", "casa": "camara", "imovel_funcional_dias": {"2027": 4}}]), encoding="utf-8")


@contextmanager
def _ambiente(tmp, modulos, hoje=JAN):
    """O relógio em `hoje` (config e os robôs, que leem as datas do config ao serem importados), as pastas em `tmp` e sem log.
    create=True: os nomes que só existem depois do conserto não atrapalham rodar estes testes no código anterior."""
    ultimo = min((hoje.year, hoje.month), config.FIM_LEGISLATURA)
    anos = list(range(2023, ultimo[0] + 1))
    aberto = hoje.year - 1 if hoje.month == 1 else hoje.year
    with ExitStack() as p:
        for m in (config, ano_novo, *modulos):
            for nome, valor in (("HOJE", hoje), ("ULTIMO_MES", ultimo), ("ANOS", anos), ("ANO_ABERTO", aberto),
                                ("ANOS_DAS_PAGINAS", [a for a in anos if a <= aberto]), ("PROCESSADOS", tmp / "processados"),
                                ("BRUTOS", tmp / "brutos")):
                if hasattr(m, nome) or m in (camara, senado):
                    p.enter_context(mock.patch.object(m, nome, valor, create=True))
            if hasattr(m, "log"):
                p.enter_context(mock.patch.object(m, "log", lambda *a: None))
            if hasattr(m, "C"):
                p.enter_context(mock.patch.object(m, "C", tmp / "cache"))
        p.enter_context(mock.patch.object(util, "_fonte_atual", "federal/teste"))
        p.enter_context(mock.patch.dict(onde._avisos, clear=True))
        (tmp / "brutos").mkdir(exist_ok=True)
        yield


def _rodar(funcao):
    """(o erro com que a coleta terminou ou None, o aviso que vai para a situação)."""
    try:
        funcao()
        erro = None
    except Exception as e:  # noqa: BLE001
        erro = e
    return erro, onde._avisos.get("federal/teste", "")


# ---------------------------------------------------------------- a regra (ano_novo.Leitura)
def _regra(caso):
    def ler(hoje, ano, erro, tem=False, anterior=lambda: "o da base"):
        leitura = ano_novo.Leitura("Fonte", hoje)

        def funcao():
            if erro:
                raise erro
            return "lido"
        with mock.patch.object(ano_novo, "log", lambda *a: None):
            try:
                return leitura.ler(ano, "arquivo", funcao, tem_dado=lambda: tem, anterior=anterior), leitura
            except Exception as e:  # noqa: BLE001
                return e, leitura
    e404, e403, e500 = (_erro(c, "https://fonte/2027.csv") for c in (404, 403, 500))
    r, l = ler(JAN, 2027, e404)
    caso("regra: o 404 do ano corrente em janeiro, sem dado dele na base, é aviso, não falha", r is None and l.avisos and not l.falhas)
    for hoje, ok in ((date(2027, 2, 28), True), (date(2027, 3, 1), False), (date(2028, 2, 28), True), (date(2028, 2, 29), False)):
        _, l = ler(hoje, hoje.year, e404)
        caso(f"regra: em {hoje:%d/%m/%Y}, o 404 do ano corrente é {'aviso' if ok else 'falha'} (o prazo é 28/02 de cada ano)",
             bool(l.avisos) == ok and bool(l.falhas) != ok)
    r, l = ler(JAN, 2027, e404, tem=True)
    caso("regra: o 404 do ano corrente com dado dele já na base é falha, e o ano fica como na base", r == "o da base" and l.falhas and not l.avisos)
    for nome, erro in (("403", e403), ("500", e500), ("prazo esgotado", requests.ReadTimeout("x")), ("arquivo que não abre", zipfile.BadZipFile("x"))):
        r, l = ler(JAN, 2027, erro)
        caso(f"regra: {nome} no ano corrente é falha, sem parar a leitura", r is None and l.falhas and not l.avisos)
        r, l = ler(JAN, 2026, erro)
        caso(f"regra: {nome} num ano anterior sobe na hora", r is erro)
    caso("regra: o 404 de um ano anterior sobe na hora", ler(JAN, 2026, e404)[0] is e404)
    caso("regra: com dado do ano na base e sem jeito de repor, o erro sobe", ler(JAN, 2027, e500, tem=True, anterior=None)[0] is e500)
    caso("regra: o fim do tempo da rodada sobe na hora", isinstance(ler(JAN, 2027, util.TempoEsgotado())[0], util.TempoEsgotado))
    # o fim da coleta: a falha conta como falha, e o site dela continua contando uma causa só na rodada do GitHub
    _, l = ler(JAN, 2027, e500)
    erro = _rodar(l.terminar)[0]
    caso("regra: a falha do ano corrente termina a coleta com erro, com o tipo e a fonte",
         isinstance(erro, ano_novo.AnoCorrenteFalhou) and "HTTP 500" in str(erro) and util.host_da_falha(erro) == "fonte")
    caso("regra: 403 no ano corrente continua sendo bloqueio na anotação da fonte",
         onde.bloqueio(f"AnoCorrenteFalhou: {_rodar(ler(JAN, 2027, e403)[1].terminar)[0]}"))


# ---------------------------------------------------------------- Câmara
def _tabela(linhas, id_=""):
    return (f'<table id="{id_}"><tbody>' + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in linhas) + "</tbody></table>")


def _site_da_camara(cota_2027, pedidos):
    """util.baixar com um site da Câmara de mentira; `cota_2027` é a resposta do arquivo do ano novo (bytes ou erro)."""
    linha = lambda id_, ano, mes, v: f"{id_};{id_ * 10};57;{ano};{mes};COMBUSTÍVEIS;{v};0;{v}"
    meses = ["JAN", "FEV", "MAR", "ABR", "MAI", "JUN", "JUL", "AGO", "SET", "OUT", "NOV", "DEZ"]

    def baixar(url, params=None, **k):
        params = params or {}
        pedidos.append((url.replace(SITE, ""), params))
        if "/cotas/Ano-" in url:
            ano = int(url.split("Ano-")[1][:4])
            if ano < 2027:
                # 25 linhas por ano: o mínimo para reconhecer o formato do arquivo, onde o código o confere
                return _resposta(conteudo=_zip("\n".join([CAB_COTA, *(linha(1 + i % 2, ano, 1 + i % 12, 100) for i in range(26))])))
            if isinstance(cota_2027, Exception):
                raise cota_2027
            return _resposta(conteudo=cota_2027)
        if url.endswith("/moradia/detalhamento"):
            corpo = ('<table><tbody><tr><td><a href="/deputados/1">Ana</a></td><td>0 dias</td><td>R$ 4.253,00</td><td>R$ 0,00</td></tr>'
                     "</tbody></table>") if params["pagina"] == 1 else ""
            return _resposta(conteudo=corpo)
        if url.endswith("/remuneracao"):
            return _resposta(conteudo=_tabela([[f"{m:02d}", "46.366,19"] for m in range(1, 13)]) if params["ano"] < 2027 else "")
        if url.endswith("/remuneracao-deputado-detalhado"):
            return _resposta(conteudo="<table><caption>Tipo Folha: 1 - NORMAL</caption><tbody><tr><td>Remuneração fixa</td><td>46.366,19</td>"
                                      "</tr></tbody></table>")
        if url.endswith("/pessoal-gabinete"):
            return _resposta(conteudo=_tabela([["Fulano", "Secretário Parlamentar", "x", "Desde 01/02/2023"]]))
        if "/deputados/" in url:
            return _resposta(conteudo=_tabela([[m, "100.000,00", "90,00%"] for m in meses], "gastomensalverbagabinete"))
        if "resultado-pesquisa" in url:
            return _resposta(conteudo="Valor gasto da cota por Mês/ano <td>Janeiro/2026</td><td>R$ 100,00</td>")
        raise AssertionError(f"pedido inesperado: {url}")
    return baixar


def _camara(caso):
    def rodada(cota_2027, base=(), cache=None, hora=None):
        """(erro, aviso, pedidos, soma da cota por ano, brutos que faltam) de uma coleta da Câmara em 05/01/2027. hora: no lugar
        de camara.hora_do_conteudo."""
        pedidos = []
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            _base(tmp / "processados", base)
            with _ambiente(tmp, [camara]), mock.patch.object(camara, "CONGELADO", tmp / "congelado"), \
                    mock.patch.object(camara, "baixar", _site_da_camara(cota_2027, pedidos)), \
                    mock.patch.object(camara, "deputados", lambda: DEPUTADOS), \
                    mock.patch.object(camara, "hora_do_conteudo", hora or camara.hora_do_conteudo):
                (tmp / "congelado").mkdir()
                if cache:
                    cache(tmp)
                erro, aviso = _rodar(camara.coletar)
                arq = tmp / "brutos" / "camara_cota.csv"
                soma = pd.read_csv(arq).groupby("ano").valor.sum().round(2).to_dict() if arq.exists() else {}
                from .padronizar import BRUTOS_CAMARA
                faltam = [n for n in BRUTOS_CAMARA if n != "camara_deputados.json" and not (tmp / "brutos" / n).exists()]
                return erro, aviso, pedidos, soma, faltam

    url = f"{SITE}/cotas/Ano-2027.csv.zip"
    inteira = {2023: 2600.0, 2024: 2600.0, 2025: 2600.0, 2026: 2600.0}
    erro, aviso, pedidos, soma, faltam = rodada(_erro(404, url))
    caso(f"Câmara: em 05/01, sem o arquivo da cota de 2027, a coleta termina sem erro ({erro!r:.80})", erro is None and not faltam)
    caso("Câmara: a cota de 2026 é gravada inteira, sem 2027", soma == inteira)
    caso("Câmara: a situação diz que o arquivo de 2027 ainda não existe", "cota parlamentar de 2027" in aviso and "2026" in aviso)

    for nome, resposta in (("500", _erro(500, url)), ("403", _erro(403, url)), ("prazo esgotado", requests.ReadTimeout("x")),
                           ("arquivo que não abre", b"<html>fora do ar</html>")):
        erro, _, _, soma, faltam = rodada(resposta)
        caso(f"Câmara: {nome} no arquivo de 2027 é falha, com 2026 lido e gravado",
             isinstance(erro, ano_novo.AnoCorrenteFalhou) and soma == inteira and not faltam)
    erro, _, _, soma, _ = rodada(_zip(CAB_COTA + "\n"))
    caso(f"Câmara: o arquivo de 2027 só com o cabeçalho não é falha ({erro!r:.80})", erro is None and soma == inteira)
    erro, _, _, soma, _ = rodada(_zip(f"{CAB_COTA}\n1;10;57;2027;1;TELEFONIA;80,5;0;80.5\n"))
    caso(f"Câmara: o arquivo de 2027 com uma nota só entra na base ({erro!r:.80})", erro is None and soma == {**inteira, 2027: 80.5})
    base = [("dep-1", 2027, 1, "cota_parlamentar", "Telefonia", 80.5), ("dep-1", 2027, 1, "auxilio_moradia", "Auxílio-moradia", 4253.0),
            ("dep-1", 2027, 1, "cota_parlamentar", "Passagens aéreas e outros itens sem detalhe nos dados abertos (diferença para o site oficial)", 9.0)]
    for nome, resposta in (("404", _erro(404, url)), ("500", _erro(500, url))):
        erro, aviso, _, soma, _ = rodada(resposta, base)
        caso(f"Câmara: {nome} no arquivo de 2027 com a cota dele já na base é falha, e 2027 fica como na base",
             isinstance(erro, ano_novo.AnoCorrenteFalhou) and soma == {**inteira, 2027: 80.5} and not aviso)
    # a hora do arquivo de 2027 que não se lê (a anotação do cache quebrada, o disco): o ano não entra duas vezes
    nota_2027, de_verdade = _zip(f"{CAB_COTA}\n1;10;57;2027;1;TELEFONIA;80,5;0;80.5\n"), camara.hora_do_conteudo
    for nome, vezes in (("uma vez", 1), ("sempre", 99)):
        faltas = []

        def hora(ano):
            if ano == 2027 and len(faltas) < vezes:
                faltas.append(ano)
                raise ValueError("anotação quebrada (teste)")
            return de_verdade(ano)
        for na_base in (base, ()):
            faltas.clear()
            erro, _, _, soma, _ = rodada(nota_2027, na_base, hora=hora)
            certo = soma == ({**inteira, 2027: 80.5} if na_base else inteira) or (vezes > 1 and not soma)  # sempre: a etapa para, sem gravar a cota
            caso(f"Câmara: a hora do arquivo de 2027 que falha {nome}, {'com' if na_base else 'sem'} a cota de 2027 na base, é falha, e o ano não "
                 f"entra em dobro nem pela metade ({soma.get(2027)})", bool(erro) and faltas and certo)

    # respostas com código 200 que não são o arquivo de 2027, e o redirecionamento sem fim
    nota = "1;10;57;2027;1;TELEFONIA;80,5;0;80.5\n"
    for nome, resposta in (("arquivo cortado", _zip(f"{CAB_COTA}\n" + nota * 99)[:-40]),
                           ("arquivo com uma coluna de outro nome", _zip(CAB_COTA.replace("vlrLiquido", "valorLiquido") + "\n" + nota)),
                           ("redirecionamento sem fim", requests.TooManyRedirects("x"))):
        erro, _, _, soma, faltam = rodada(resposta)
        caso(f"Câmara: {nome} em 2027 é falha com o nome da fonte, com 2026 lido e gravado",
             isinstance(erro, ano_novo.AnoCorrenteFalhou) and "cota parlamentar de 2027" in str(erro) and soma == inteira and not faltam)

    # respostas que abrem e passariam por boas: antes, contavam em silêncio
    for nome, resposta in (("o arquivo de 2026 no lugar do", _zip(f"{CAB_COTA}\n" + "1;10;57;2026;1;TELEFONIA;80,5;0;80.5\n" * 3)),
                           ("valores em outro formato no", _zip(f"{CAB_COTA}\n" + "1;10;57;2027;1;TELEFONIA;80,5;0;80,5\n" * 3))):
        for na_base, fica in (((), {}), (base, {2027: 80.5})):
            erro, _, _, soma, _ = rodada(resposta, na_base)
            caso(f"Câmara: {nome} de 2027 {'com' if na_base else 'sem'} dado dele na base é falha com o nome da fonte, e 2026 fica igual",
                 isinstance(erro, ano_novo.AnoCorrenteFalhou) and "cota parlamentar de 2027" in str(erro) and soma == {**inteira, **fica})
    for nome, valor, ok in (("menos do que a base já tem", 9000.0, False), ("o que a base tem", 4253.0, True)):
        # as páginas de 2026 trazem R$ 4.253,00 (Ana); a página que não abre direito vem sem linhas
        erro, _, _, _, faltam = rodada(_erro(404, url), [("dep-1", 2026, 1, "auxilio_moradia", "Auxílio-moradia", valor)])
        caso(f"Câmara: o auxílio-moradia de 2026 com {nome} {'é gravado' if ok else 'não é gravado, e a coleta para'}",
             (erro is None and not faltam) if ok else ("auxílio-moradia de 2026" in str(erro) and "camara_moradia.csv" in faltam))

    # o que já estava no cache: as páginas e os arquivos de 2026 lidos em 29/12 (7 dias antes) são lidos de novo; os de 2025, não
    def lidos_em_29_12(tmp):
        velho = time.time() - 7 * 86400
        arqs = []
        for ano in (2024, 2025, 2026):
            for pasta, conteudo in (("principal", {"verba_gabinete": []}), ("pessoal_v2", []), ("remuneracao", [{"mes": 1, "valor": 1.0}]),
                                    ("cota_site_v2", [])):
                arqs += [(tmp / "cache" / pasta / f"{d['id']}_{ano}.json", json.dumps(conteudo).encode()) for d in DEPUTADOS]
            arqs += [(tmp / "cache" / "moradia" / f"{ano}.json", b"[]"),
                     (tmp / "cache" / "cota" / f"Ano-{ano}.csv.zip", _zip("\n".join([CAB_COTA, *([f"1;10;57;{ano};1;TELEFONIA;5;0;5"] * 26)])))]
        for arq, conteudo in arqs:
            arq.parent.mkdir(parents=True, exist_ok=True)
            arq.write_bytes(conteudo)
            os.utime(arq, (velho, velho))
        pd.DataFrame([(d["id"], a, m, 46366.19) for d in DEPUTADOS for a in (2023, 2024, 2025, 2026) for m in range(1, 12 if a == 2026 else 13)],
                     columns=["id_deputado", "ano", "mes", "valor"]).to_csv(tmp / "congelado" / "remuneracao.csv", index=False)
    # (com o arquivo de 2027 já publicado: aqui, o que se confere é a releitura)
    erro, _, pedidos, soma, _ = rodada(_zip(CAB_COTA + "\n"), cache=lidos_em_29_12)
    paginas = [p["ano"] for u, p in pedidos if u.startswith("/deputados/") and "ano" in p]
    caso("Câmara: em janeiro, nenhuma página de 2027 por deputado é pedida", erro is None and paginas and 2027 not in paginas)
    pedidas = lambda final, ano: sum(1 for u, p in pedidos if u.startswith("/deputados/") and u.endswith(final) and p.get("ano") == ano)
    for nome, final in (("verba de gabinete", "/1"), ("salário", "/1/remuneracao"), ("equipe", "/1/pessoal-gabinete")):
        caso(f"Câmara: em janeiro, a página de 2026 ({nome}) lida em 29/12 é lida de novo, e a de 2025, não",
             pedidas(final, 2026) == 1 and pedidas(final, 2025) == 0)
    caso("Câmara: em janeiro, o arquivo da cota de 2026 lido em 29/12 é baixado de novo, e o de 2025, não",
         {u for u, _ in pedidos if "/cotas/" in u} == {"/cotas/Ano-2023.csv.zip", "/cotas/Ano-2026.csv.zip", "/cotas/Ano-2027.csv.zip"}
         and soma.get(2026) == 2600.0 and soma.get(2025) == 130.0)
    caso("Câmara: em janeiro, o auxílio-moradia e o total da cota de 2026 no site são lidos de novo",
         any(u == "/moradia/detalhamento" and p["dataFinal"] == "12/2026" for u, p in pedidos)
         and any("resultado-pesquisa" in u and p["dataFinal"] == "12/2026" for u, p in pedidos))
    caso("Câmara: o contracheque detalhado de dezembro é pedido em janeiro",
         any(u.endswith("/remuneracao-deputado-detalhado") and p["mesAno"] == "122026" for u, p in pedidos))


# ---------------------------------------------------------------- Senado
def _senado(caso):
    nota = lambda ano, v: {"id": 1, "codSenador": 7, "ano": ano, "mes": 1, "tipoDespesa": "Aluguel", "valorReembolsado": v}

    def rodada(de_2027, base=(), velho=False):
        feitas, pedidos = [], []

        def baixar(url, **k):
            ano = int(url.rsplit("/", 1)[1])
            pedidos.append(ano)
            if ano < 2027:
                return _resposta(conteudo=json.dumps([nota(ano, 100.0)]))
            if isinstance(de_2027, Exception):
                raise de_2027
            return _resposta(conteudo=de_2027 if isinstance(de_2027, bytes) else json.dumps(de_2027))
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            _base(tmp / "processados", base)
            with _ambiente(tmp, [senado]), mock.patch.object(senado, "baixar", baixar), mock.patch.object(senado, "senadores", lambda: []), \
                    mock.patch.object(senado, "folha", lambda l: feitas.append("folha")), mock.patch.object(senado, "recursos", lambda l: feitas.append("recursos")):
                if velho:  # as cópias lidas em 29/12 (7 dias menos uma hora antes)
                    for ano in (2025, 2026):
                        arq = tmp / "cache" / "ceaps" / f"{ano}.json"
                        arq.parent.mkdir(parents=True, exist_ok=True)
                        arq.write_text(json.dumps([nota(ano, 1.0)]), encoding="utf-8")
                        os.utime(arq, (time.time() - 7 * 86400 + 3600,) * 2)
                erro, aviso = _rodar(senado.coletar)
                arq = tmp / "brutos" / "senado_ceaps.csv"
                return erro, aviso, feitas, pd.read_csv(arq).groupby("ano").valor.sum().to_dict() if arq.exists() else {}, pedidos
    url = "https://adm.senado.gov.br/adm-dadosabertos/api/v1/senadores/despesas_ceaps/2027"
    inteira, tudo = {2023: 100.0, 2024: 100.0, 2025: 100.0, 2026: 100.0}, ["folha", "recursos"]
    erro, aviso, feitas, soma, _ = rodada(_erro(404, url))
    caso(f"Senado: em 05/01, sem a CEAPS de 2027, a coleta termina sem erro, com a folha e os recursos ({erro!r:.60})",
         erro is None and feitas == tudo and soma == inteira and "(CEAPS) de 2027" in aviso)
    for nome, r in (("500", _erro(500, url)), ("resposta que não é lista", {"erro": "x"}), ("uma página", b"<html>fora do ar</html>"),
                    ("arquivo cortado", json.dumps([nota(2027, 9.0)] * 9).encode()[:-20]), ("lista com um campo de outro nome", [{"codigoSenador": 7, "ano": 2027, "mes": 1, "tipoDespesa": "Aluguel", "valorReembolsado": 9.0}]),
                    ("lista de textos", ["a", "b"]), ("redirecionamento sem fim", requests.TooManyRedirects("x"))):
        erro, _, feitas, soma, _ = rodada(r)
        caso(f"Senado: {nome} na CEAPS de 2027 é falha com o nome da fonte, com 2026, a folha e os recursos gravados",
             isinstance(erro, ano_novo.AnoCorrenteFalhou) and "(CEAPS) de 2027" in str(erro) and feitas == tudo and soma == inteira)
    caso("Senado: a CEAPS de 2027 vazia não é falha", rodada([])[0] is None and rodada([])[3] == inteira)
    caso("Senado: a CEAPS de 2027 com uma nota entra", rodada([nota(2027, 9.0)])[3] == {**inteira, 2027: 9.0})
    erro, _, _, soma, _ = rodada(_erro(500, url), [("sen-7", 2027, 1, "cota_parlamentar", "Aluguel", 9.0)])
    caso("Senado: 500 na CEAPS de 2027 com a cota dele já na base: 2027 fica como na base", bool(erro) and soma == {**inteira, 2027: 9.0})
    for nome, r in (("a lista de 2026 no lugar da", [nota(2026, 9.0)] * 3), ("valores em outro formato na", [nota(2027, "1.234,56")] * 3)):
        for na_base, fica in (((), {}), ([("sen-7", 2027, 1, "cota_parlamentar", "Aluguel", 9.0)], {2027: 9.0})):
            erro, _, feitas, soma, _ = rodada(r, na_base)
            caso(f"Senado: {nome} CEAPS de 2027 {'com' if na_base else 'sem'} dado dele na base é falha com o nome da fonte, e 2026 fica igual",
                 isinstance(erro, ano_novo.AnoCorrenteFalhou) and "(CEAPS) de 2027" in str(erro) and feitas == tudo and soma == {**inteira, **fica})
    _, _, _, soma, pedidos = rodada([], velho=True)
    caso("Senado: em janeiro, a CEAPS de 2026 lida na rodada anterior é lida de novo, e a de 2025, não",
         2026 in pedidos and 2025 not in pedidos and soma.get(2026) == 100.0)
    # a conferência não compara, no ano corrente, o total da API com uma CEAPS que não foi lida
    with tempfile.TemporaryDirectory() as t:
        rec, ceaps = Path(t) / "7_2027.json", Path(t) / "2027.json"
        rec.write_text("[]", encoding="utf-8")
        sem = getattr(conferir, "sem_ceaps_do_ano", lambda r, c: None)
        falta = sem(rec, ceaps)
        ceaps.write_text("[]", encoding="utf-8")
        junto = sem(rec, ceaps)
        os.utime(ceaps, (time.time() - 7 * 86400,) * 2)
        caso("conferência: a cota do Senado do ano corrente só se compara com a CEAPS lida na mesma rodada",
             falta is True and junto is False and sem(rec, ceaps) is True)


def _conferencia_da_ceaps(caso):
    """A parte 3 da conferência de verdade (conferir.executar, parada logo depois dela), em 05/01: só o ano corrente fica sem
    comparar por falta da CEAPS da rodada. O ano que acabou é comparado mesmo com a CEAPS dele lida dias antes do total da API."""
    class Basta(Exception):
        pass
    comparados, avisos = [], []

    def ler(arq):
        if arq.parent.name == "recursos":
            comparados.append(arq.stem)
        return util.ler_json(arq)

    def log(texto):
        avisos.append(texto)
        if "auxílio-moradia" in texto:  # a parte 4 começa
            raise Basta
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        with _ambiente(tmp, [conferir]), mock.patch.object(conferir, "CACHE", tmp / "cache"), mock.patch.object(conferir, "ler_json", ler), \
                mock.patch.object(conferir, "log", log):
            _base(tmp / "processados", [("sen-7", 2026, 12, "cota_parlamentar", "Aluguel", 9.0)])
            (tmp / "processados" / "politicos.json").write_text(json.dumps([{"id": "sen-7", "nome": "Ana", "casa": "senado", "uf": "SP", "em_exercicio": True}]), encoding="utf-8")
            pd.DataFrame([[7, 2026, 9.0]], columns=["id_senador", "ano", "valor"]).to_csv(tmp / "brutos" / "senado_ceaps.csv", index=False)
            for pasta in ("recursos", "ceaps"):
                (tmp / "cache" / "senado" / pasta).mkdir(parents=True)
            for ano in (2025, 2026, 2027):
                (tmp / "cache" / "senado" / "recursos" / f"7_{ano}.json").write_text('[{"cotas": {"totalValor": 9.0}}]', encoding="utf-8")
                if ano < 2027:
                    ceaps = tmp / "cache" / "senado" / "ceaps" / f"{ano}.json"
                    ceaps.write_text("[]", encoding="utf-8")
                    os.utime(ceaps, (time.time() - 7 * 86400,) * 2)
            try:
                conferir.executar()
            except Basta:
                pass
    caso(f"conferência: sem a CEAPS de 2027, só 2027 fica sem comparar; 2025 e 2026 são comparados ({sorted(comparados)})",
         sorted(comparados) == ["7_2025", "7_2026"] and any("auxílio-moradia" in x for x in avisos))


# ---------------------------------------------------------------- presença e projetos
def _atividade(caso):
    cab = {"eventos": '"descricaoTipo";"localCamara.nome";"situacao";"dataHoraInicio"',
           "proposicoes": '"id";"siglaTipo";"numero";"ano";"ementa";"dataApresentacao";"ultimoStatus_descricaoSituacao";"ultimoStatus_dataHora"',
           "proposicoesAutores": '"idProposicao";"codTipoAutor";"idDeputadoAutor";"proponente";"ordemAssinatura"'}
    linhas = {"eventos": lambda a: f'"Sessão Deliberativa";"Plenário da Câmara dos Deputados";"Encerrada";"{a}-12-15T10:00"',
              "proposicoes": lambda a: f'"{a}1";"PL";"1";"{a}";"Dispõe sobre o crédito rural";"{a}-12-20T10:00";"Tramitando";""',
              "proposicoesAutores": lambda a: f'"{a}1";"10000";"1";"1";"1"'}

    def rodada(de_2027, publicado=None, presencas_2027=False):
        def baixar(url, params=None, **k):
            if "/arquivos/" in url:
                conjunto, ano = url.rsplit("/", 1)[1][:-4].rsplit("-", 1)
                if int(ano) < 2027:
                    return _resposta(conteudo=de_2027["2026"] if isinstance(de_2027, dict) and (ano, conjunto) == ("2026", "proposicoesAutores")
                                     and "2026" in de_2027 else f"{cab[conjunto]}\n{linhas[conjunto](ano)}\n")
                r = de_2027.get(conjunto, cab[conjunto] + "\n") if isinstance(de_2027, dict) else de_2027
                if isinstance(r, Exception):
                    raise r
                return _resposta(conteudo=r)
            if "ListarPresencasDia" in url:
                return _resposta(conteudo="<d><qtdeSessoesDia>1</qtdeSessoesDia><parlamentar><carteiraParlamentar>5</carteiraParlamentar>"
                                          "<nomeParlamentar>Ana-X/SP</nomeParlamentar><siglaUF>SP</siglaUF><descricaoFrequenciaDia>Presença"
                                          "</descricaoFrequenciaDia></parlamentar></d>")
            if "ObterDeputados" in url:
                return _resposta(conteudo="<d><deputado><matricula>5</matricula><ideCadastro>1</ideCadastro></deputado></d>")
            if "tiposComparecimento" in url:
                return _resposta(conteudo=json.dumps({"ListaTiposComparecimento": {"TiposComparecimento": {"TipoComparecimento": []}}}))
            if url.endswith("/votacao"):
                if params["dataInicio"].startswith("2027") and isinstance(de_2027, Exception):
                    raise de_2027
                if params["dataInicio"].startswith("2027") and "votacao" in de_2027:
                    return _resposta(conteudo=json.dumps(de_2027["votacao"]))
                return _resposta(conteudo="[]")
            raise AssertionError(url)
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t).resolve()
            saida = tmp / "saida"
            saida.mkdir()
            if publicado:
                (tmp / "atividade.json").write_text(json.dumps(publicado), encoding="utf-8")
            if presencas_2027:
                (saida / "camara-presenca-2027.csv").write_text("data;carteira;id_deputado;frequencia;justificativa\n2027-01-04;5;1;P;\n", encoding="utf-8")
            with _ambiente(tmp, [atividade]), mock.patch.object(atividade, "baixar", baixar), mock.patch.object(atividade, "dormir", lambda *a: None), \
                    mock.patch.object(atividade, "SAIDA", saida), mock.patch.object(atividade, "SITE", tmp / "atividade.json"), \
                    mock.patch.object(atividade, "RAIZ", tmp), mock.patch.object(camara, "deputados", lambda: DEPUTADOS), \
                    mock.patch.object(senado, "senadores", lambda: []):
                erro, aviso = _rodar(atividade.coletar)
                atividade._FALHAS.clear()
                d = json.loads((tmp / "atividade.json").read_text(encoding="utf-8")) if (tmp / "atividade.json").exists() else {"p": {}, "meta": {}}
                return erro, aviso, d["p"].get("dep-1", {}), d["meta"]
    url = "https://dadosabertos.camara.leg.br/arquivos/eventos/csv/eventos-2027.csv"
    erro, aviso, ana, meta = rodada(_erro(404, url))
    caso(f"atividade: em 05/01, sem os arquivos de 2027, a etapa termina sem erro ({erro!r:.80})", erro is None)
    caso("atividade: a presença e os projetos até 2026 são gravados", ana.get("pr") == [4, 4, 0, 0] and ana.get("pj") == {"PL": [4, 0, 0, 0, 0]})
    caso("atividade: a situação diz o que ainda não existe", all(x in aviso for x in ("eventos", "proposições", "autores", "votações")))
    caso("atividade: a data do último projeto vai para o arquivo do site", meta.get("camara_projetos_ate") == "2026-12-20")
    erro, _, ana, _ = rodada(_erro(500, url))
    caso("atividade: 500 nos arquivos de 2027 é falha, com 2026 gravado",
         "HTTP 500" in str(erro) and ana.get("pr") == [4, 4, 0, 0] and ana.get("pj") == {"PL": [4, 0, 0, 0, 0]})
    erro, _, ana, _ = rodada({})
    caso(f"atividade: os arquivos de 2027 só com o cabeçalho não são falha ({erro!r:.80})", erro is None and ana.get("pj") == {"PL": [4, 0, 0, 0, 0]})
    erro, _, ana, meta = rodada({"proposicoes": f"{cab['proposicoes']}\n" + linhas["proposicoes"](2027).replace("2027-12-20", "2027-01-04") + "\n",
                                 "proposicoesAutores": f"{cab['proposicoesAutores']}\n{linhas['proposicoesAutores'](2027)}\n"})
    caso("atividade: um projeto de 2027 entra na conta", erro is None and ana.get("pj") == {"PL": [5, 0, 0, 0, 0]} and meta.get("camara_projetos_ate") == "2027-01-04")
    antes = {"meta": {"camara_projetos_ate": "2027-01-04"}, "p": {"dep-1": {"pj": {"PL": [5, 0, 0, 0, 0]}}}}
    erro, _, ana, meta = rodada({"proposicoes": _erro(500, url)}, publicado=antes)
    caso("atividade: 500 nas proposições de 2027 com os projetos dele já contados: a conta fica como está no site",
         bool(erro) and ana.get("pj") == {"PL": [5, 0, 0, 0, 0]} and meta.get("camara_projetos_ate") == "2027-01-04")
    erro, _, ana, _ = rodada({"eventos": _erro(500, url)}, presencas_2027=True)
    caso("atividade: 500 nos eventos de 2027 com a presença dele já gravada: os dias gravados continuam",
         bool(erro) and ana.get("pa", {}).get("2027", [0])[0] == 1)
    for conjunto, nome in (("eventos", "eventos da Câmara"), ("proposicoes", "proposições da Câmara"), ("proposicoesAutores", "autores das proposições")):
        erro, _, ana, _ = rodada({conjunto: "<html>fora do ar</html>"})
        caso(f"atividade: uma página no lugar do CSV de {conjunto} de 2027 é falha com o nome da fonte, com 2026 gravado",
             f"{nome} de 2027" in str(erro) and ana.get("pr") == [4, 4, 0, 0] and ana.get("pj") == {"PL": [4, 0, 0, 0, 0]})
    outro = lambda conjunto, de, para, ano=2027: f"{cab[conjunto].replace(de, para)}\n{linhas[conjunto](ano)}\n"
    votacao = {"dataSessao": "2027-01-04", "casaSessao": "SF", "codigoSessaoVotacao": 1, "votos": []}
    for nome, fonte, r in (
            ("uma coluna de outro nome nos eventos", "eventos da Câmara", {"eventos": outro("eventos", "situacao", "situacaoEvento")}),
            ("os eventos cortados", "eventos da Câmara", {"eventos": outro("eventos", "", "")[:-30]}),
            ("uma coluna de outro nome nas proposições", "proposições da Câmara", {"proposicoes": outro("proposicoes", "ementa", "ementaDetalhada")}),
            ("as proposições cortadas", "proposições da Câmara", {"proposicoes": outro("proposicoes", "", "")[:-40]}),
            ("uma coluna de outro nome nos autores", "autores das proposições", {"proposicoesAutores": outro("proposicoesAutores", "proponente", "prop")}),
            ("os autores de 2026 no lugar dos", "autores das proposições", {"proposicoesAutores": outro("proposicoesAutores", "", "", 2026)}),
            ("um objeto no lugar da lista de votações", "votações do Senado", {"votacao": {"votacoes": []}}),
            ("um campo de outro nome nas votações", "votações do Senado", {"votacao": [{**votacao, "dataSessao": None, "data": "2027-01-04"}]}),
            ("as votações de 2026 no lugar das", "votações do Senado", {"votacao": [{**votacao, "dataSessao": "2026-12-15"}]})):
        if "campo de outro nome" in nome:
            del r["votacao"][0]["dataSessao"]
        erro, _, ana, _ = rodada(r)
        caso(f"atividade: {nome} de 2027 é falha com o nome da fonte, com 2026 gravado ({erro!r:.60})",
             f"{fonte} de 2027" in str(erro) and ana.get("pr") == [4, 4, 0, 0] and ana.get("pj") == {"PL": [4, 0, 0, 0, 0]})
    erro, _, ana, _ = rodada({"proposicoesAutores": outro("proposicoesAutores", "", "", 2026)}, publicado=antes)
    caso("atividade: os autores de 2026 no lugar dos de 2027, com projetos de 2027 já contados: a conta fica como está no site",
         bool(erro) and ana.get("pj") == {"PL": [5, 0, 0, 0, 0]})
    # as proposições de 2026 no lugar das de 2027: 2026 é lido e gravado, e a falha é de 2027 (antes, a etapa parava culpando 2026)
    props_2026 = outro("proposicoes", "", "", 2026)
    for nome, r in (("com os autores de 2027 vazios", {"proposicoes": props_2026}), ("com os autores de 2026 também", {
            "proposicoes": props_2026, "proposicoesAutores": outro("proposicoesAutores", "", "", 2026)}),
                    ("só uma repetida entre as novas", {"proposicoes": outro("proposicoes", "", "") + linhas["proposicoes"](2026) + "\n",
                                                        "proposicoesAutores": outro("proposicoesAutores", "", "")})):
        erro, _, ana, meta = rodada(r)
        caso(f"atividade: as proposições de 2026 no lugar das de 2027, {nome}, são falha de 2027, com 2026 gravado ({erro!r:.60})",
             "proposições da Câmara de 2027" in str(erro) and "2026" not in str(erro)
             and ana.get("pr") == [4, 4, 0, 0] and ana.get("pj") == {"PL": [4, 0, 0, 0, 0]} and meta.get("camara_projetos_ate") == "2026-12-20")
    erro, _, ana, meta = rodada({"proposicoes": props_2026}, publicado=antes)
    caso("atividade: as proposições de 2026 no lugar das de 2027, com projetos de 2027 já contados: a conta fica como está no site",
         "proposições da Câmara de 2027" in str(erro) and ana.get("pj") == {"PL": [5, 0, 0, 0, 0]} and meta.get("camara_projetos_ate") == "2027-01-04")
    erro, _, ana, _ = rodada({"2026": outro("proposicoesAutores", "", "", 2025)})
    caso("atividade: os autores de 2025 no lugar dos de 2026 param a etapa, sem gravar 2026 pela metade", "autores das proposições de 2026" in str(erro) and not ana)
    erro, _, ana, _ = rodada({"votacao": [votacao]})
    caso(f"atividade: uma votação de 2027 entra sem falha ({erro!r:.60})", erro is None)


# ---------------------------------------------------------------- Assembleias de MS e SC e TCE-RJ
class _Sessao:
    def __init__(self, responder):
        self.responder, self.pedidos = responder, []

    def get(self, url, params=None, timeout=None):
        self.pedidos.append((url, params))
        r = self.responder(url, params or {})
        if isinstance(r, Exception):
            raise r
        return r


def _assembleias(caso):
    cab_ms = "Deputado;Ano;Mês;Categoria;CPF/CNPJ;Fornecedor;Documento;Emissão;Valor (R$);Comprovante"
    nota_ms = lambda a, m, v: f"DEP. ANA;{a};{m};Telefone;11.485.532/0001-82;Posto Ltda;NF-1;04/02/{a};{v};http://x"
    cab_sc = "Verba;Descrição;Conta;Favorecido;Data de Referência;Valor"
    nota_sc = lambda a, m, v: f"TELEFONE;Telefone;Ana;Posto Ltda;01/{m}/{a};{v}"

    def rodada(mod, de_2027, gravados=None):
        cab, nota, mes = (cab_ms, nota_ms, "Janeiro") if mod is ms else (cab_sc, nota_sc, "01")
        ano_de = lambda url, params: int(params.get("ano") or url.rsplit("/", 1)[1])

        def responder(url, params):
            ano = ano_de(url, params)
            return _resposta(conteudo=f"{cab}\n{nota(ano, mes, '10,00')}\n", url=url) if ano < 2027 else (
                _resposta(de_2027, url=url) if isinstance(de_2027, int) else de_2027 if isinstance(de_2027, Exception) else _resposta(conteudo=de_2027, url=url))
        sessao = _Sessao(responder)
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            arq = tmp / "pasta" / ("ceap_notas.csv" if mod is ms else "gastos_gabinete.csv")
            arq.parent.mkdir()
            if gravados:
                pd.DataFrame(gravados).to_csv(arq, index=False)
            relogio = mock.Mock(strftime=lambda f, *a: JAN.strftime(f), time=time.time)
            with _ambiente(tmp, [mod]), mock.patch.object(mod, "PASTA", arq.parent), mock.patch.object(mod, "_sessao", lambda: sessao), \
                    mock.patch.object(mod, "dormir", lambda *a: None), mock.patch.object(mod, "time", relogio), \
                    mock.patch.object(mod.comum, "gravar_em_exercicio", lambda *a, **k: None), \
                    (mock.patch.object(sc, "_em_exercicio", lambda: []) if mod is sc else mock.MagicMock()), \
                    (mock.patch.object(sc, "_na_folha", lambda: []) if mod is sc else mock.MagicMock()):
                erro, aviso = _rodar(mod.coletar)
                df = pd.read_csv(arq) if arq.exists() else pd.DataFrame(columns=["ano", "valor"])
                n27 = sum(1 for u, p in sessao.pedidos if ano_de(u, p or {}) == 2027)
                return erro, aviso, df.groupby("ano").valor.sum().to_dict(), n27
    for mod, casa, nota, cab in ((ms, "Alems", nota_ms(2027, "Janeiro", "7,00"), cab_ms), (sc, "Alesc", nota_sc(2027, "01", "7,00"), cab_sc)):
        ate_2026 = {2025: 10.0, 2026: 10.0}
        erro, aviso, soma, n = rodada(mod, 404)
        caso(f"{casa}: em 05/01, sem o arquivo de 2027, as notas de 2026 são gravadas, sem falha ({erro!r:.60})", erro is None and soma == ate_2026 and "2027" in aviso)
        caso(f"{casa}: o 404 não é pedido de novo", n == 1)
        for nome, r in (("500", 500), ("403", 403), ("uma página no lugar do CSV", "<html>erro</html>")):
            erro, _, soma, _ = rodada(mod, r)
            caso(f"{casa}: {nome} em 2027 é falha, com as notas de 2026 gravadas", isinstance(erro, ano_novo.AnoCorrenteFalhou) and soma == ate_2026)
        caso(f"{casa}: o arquivo de 2027 só com o cabeçalho não é falha", rodada(mod, cab + "\n")[0] is None)
        caso(f"{casa}: a nota de 2027 entra", rodada(mod, f"{cab}\n{nota}\n")[2] == {**ate_2026, 2027: 7.0})
        for nome, r in (("uma coluna de outro nome", f"{cab.replace('Valor', 'Total')}\n{nota}\n"),
                        ("o mês em outra coluna", f"{cab.replace('Mês', 'Competência').replace('Data de Referência', 'Data')}\n{nota}\n"),
                        ("o mês em outro formato", f"{cab}\n{nota.replace('Janeiro', 'M01').replace('01/01/2027', '01/2027')}\n"),
                        ("uma mensagem no lugar do arquivo", '{"erro": "sem dados"}'), ("uma resposta vazia", ""),
                        ("o arquivo cortado", f"{cab}\n{nota}\n{nota}"[:-22]), ("o arquivo de 2026", f"{cab}\n{nota.replace('2027', '2026')}\n")):
            erro, _, soma, _ = rodada(mod, r)
            caso(f"{casa}: {nome} em 2027 é falha com o nome da fonte, e 2026 fica igual",
                 isinstance(erro, ano_novo.AnoCorrenteFalhou) and "de 2027" in str(erro) and soma == ate_2026)
        antes = [{"ano": a, "mes": 1, "deputado": "Ana", "tipo": "Telefone", "fornecedor": "Posto Ltda", "cnpj_cpf": "11.485.532/0001-82", "documento": "NF-1",
                  "data": "04/02/2027", "valor": v, "comprovante": "http://x", "verba": "TELEFONE", "descricao": "Telefone"} for a, v in ((2025, 10.0), (2026, 9.0), (2027, 7.0))]
        erro, _, soma, _ = rodada(mod, 500, antes)
        caso(f"{casa}: 500 em 2027 com notas dele já gravadas: elas ficam, e 2026 é relido", bool(erro) and soma == {**ate_2026, 2027: 7.0})


def _limpeza_dos_textos(caso):
    """MS e SC gravam o CSV e só depois terminam com erro (Leitura.terminar): a limpeza dos textos livres tem de rodar assim
    mesmo. O laço de verdade das Assembleias (assembleias.coletar) com os dois robôs de verdade; o CPF é inventado, montado aqui."""
    d = list(range(1, 10))
    for n in (9, 10):
        d.append(sum(d[i] * (n + 1 - i) for i in range(n)) * 10 % 11 % 10)
    cpf = "".join(map(str, d))
    com_pontos = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
    linha = {ms: ("Deputado;Ano;Mês;Categoria;CPF/CNPJ;Fornecedor;Documento;Emissão;Valor (R$);Comprovante",
                  lambda a: f"DEP. ANA;{a};Janeiro;Telefone;{com_pontos};FULANO DE TAL {cpf};{cpf};04/02/{a};10,00;http://x"),
             sc: ("Verba;Descrição;Conta;Favorecido;Data de Referência;Valor",
                  lambda a: f"TELEFONE;Conta de {com_pontos};Ana;FULANO DE TAL {cpf};01/01/{a};10,00")}

    def rodada(mod, gravar=None, antes=False):
        def responder(url, params):
            ano = int((params or {}).get("ano") or url.rsplit("/", 1)[1])
            return _resposta(500, url=url) if ano == 2027 else _resposta(conteudo=f"{linha[mod][0]}\n{linha[mod][1](ano)}\n", url=url)
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            pasta = tmp / "pasta"
            pasta.mkdir()
            arq = pasta / ("ceap_notas.csv" if mod is ms else "gastos_gabinete.csv")
            if antes:
                arq.write_text(f"ano,mes,deputado,fornecedor,valor\n2025,1,Ana,FULANO DE TAL {cpf},10.0\n", encoding="utf-8")
            relogio = mock.Mock(strftime=lambda f, *a: JAN.strftime(f), time=time.time)
            trocas = [(mod, "PASTA", pasta), (mod, "_sessao", lambda: _Sessao(responder)), (mod, "dormir", lambda *a: None), (mod, "time", relogio),
                      (mod.comum, "gravar_em_exercicio", lambda *a, **k: None), (assembleias, "ESTADOS", [mod]), (assembleias, "log", lambda *a: None),
                      (assembleias, "executar_site", lambda *a, **k: None), (onde, "_arquivo", lambda lugar: tmp / f"coletas_{lugar}.json"),
                      (onde, "LUGAR", "exterior"), (onde, "pular", lambda *a: False), (util, "_arquivo_eventos", lambda lugar: tmp / f"recusas_{lugar}.json"),
                      (util, "_eventos", None), (util, "_recusas", []), (util, "log", lambda *a: None)]
            trocas += [(sc, "_em_exercicio", lambda: []), (sc, "_na_folha", lambda: [])] if mod is sc else []
            trocas += [(mod, "gravar_csv", lambda *a, **k: gravar(util.gravar_csv, *a, **k))] if gravar else []
            with _ambiente(tmp, [mod]), ExitStack() as p:
                for alvo, nome, valor in trocas:
                    p.enter_context(mock.patch.object(alvo, nome, valor))
                try:
                    assembleias.coletar()
                    saiu = None
                except BaseException as e:  # noqa: BLE001 - o TempoEsgotado para a rodada
                    saiu = e
                textos = {a.name: a.read_text(encoding="utf-8") for a in pasta.iterdir()}  # também o temporário que tivesse ficado
                reg = json.loads((tmp / "coletas_exterior.json").read_text(encoding="utf-8")) if (tmp / "coletas_exterior.json").exists() else {}
                return textos, (reg.get(f"assembleias/{mod.__name__.rsplit('.', 1)[1]}") or {}), saiu

    def limpo(textos):
        return list(textos) and not any(cpf in x or com_pontos in x for x in textos.values()) and all("FULANO DE TAL" in x for x in textos.values())

    def grava_e_cai(erro):
        def gravar(de_verdade, *a, **k):
            de_verdade(*a, **k)
            raise erro
        return gravar

    def cai_no_meio(de_verdade, df, caminho, **k):
        def escrever(tmp):
            df.head(1).to_csv(tmp, index=False)  # uma parte já está no disco
            raise OSError("disco cheio (teste)")
        return util.gravar_com(caminho, escrever, tipo="csv")
    for mod, casa in ((ms, "Alems"), (sc, "Alesc")):
        textos, reg, saiu = rodada(mod)
        caso(f"limpeza ({casa}): com 500 em 2027, o CSV gravado com 2025 e 2026 sai limpo, com a falha registrada",
             limpo(textos) and saiu is None and reg.get("falhas") == 1 and "AnoCorrenteFalhou" in reg.get("ultimo_erro", ""))
        textos, reg, saiu = rodada(mod, grava_e_cai(RuntimeError("erro qualquer (teste)")))
        caso(f"limpeza ({casa}): um erro qualquer logo depois de gravar também sai limpo", limpo(textos) and saiu is None and "erro qualquer" in reg.get("ultimo_erro", ""))
        textos, reg, saiu = rodada(mod, cai_no_meio, antes=True)
        caso(f"limpeza ({casa}): o erro no meio da gravação não deixa o arquivo pela metade, e o anterior sai limpo",
             limpo(textos) and len(textos) == 1 and "disco cheio" in reg.get("ultimo_erro", ""))
        textos, reg, saiu = rodada(mod, grava_e_cai(util.TempoEsgotado("prazo (teste)")))
        caso(f"limpeza ({casa}): o prazo esgotado depois de gravar sai limpo, e continua parando a rodada", limpo(textos) and isinstance(saiu, util.TempoEsgotado))


def _tce_rj(caso):
    reg = lambda ano, mes: {"Ente": "NITEROI", "Anomes": f"{ano}{mes:02d}", "UnidadeGestora": "CAMARA NITEROI", "SituacaoFuncional": "Agente Político",
                            "Quantidade": 21, "Remuneracao": 100.0}

    def rodada(de_2027):
        def responder(url, params):
            ano = params["ano"]
            if ano < 2027:
                return _resposta(conteudo=json.dumps([reg(ano, 12)]), url=url)
            return _resposta(de_2027, url=url) if isinstance(de_2027, int) else _resposta(conteudo=de_2027, url=url)
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            with _ambiente(tmp, [rj]), mock.patch.object(rj, "_sessao", lambda: _Sessao(responder)), mock.patch.object(rj, "dormir", lambda *a: None), \
                    mock.patch.object(tce_comum, "pasta", lambda uf: tmp / uf.lower()):
                erro, aviso = _rodar(rj.coletar)
                arq = tmp / "rj" / "cargos.csv"
                return erro, aviso, sorted(pd.read_csv(arq).ano_mes) if arq.exists() else []
    erro, aviso, meses = rodada(404)
    caso(f"TCE-RJ: em 05/01, sem 2027 na fonte, dezembro de 2026 é gravado, sem falha ({erro!r:.60})", erro is None and meses == [202512, 202612] and "2027" in aviso)
    for nome, r in (("500", 500), ("resposta que não é lista", "{}"), ("uma página", "<html>fora do ar</html>"),
                    ("arquivo cortado", json.dumps([reg(2027, 1)] * 9)[:-20])):
        erro, _, meses = rodada(r)
        caso(f"TCE-RJ: {nome} em 2027 é falha com o nome da fonte, com 2026 gravado",
             isinstance(erro, ano_novo.AnoCorrenteFalhou) and "situação funcional de 2027" in str(erro) and meses == [202512, 202612])
    sem = lambda campo, outro: json.dumps([{(outro if k == campo else k): v for k, v in reg(2027, 1).items()}])
    for nome, r in (("o mês com outro nome", sem("Anomes", "Competencia")), ("a cidade com outro nome", sem("Ente", "Municipio")),
                    ("o valor com outro nome", sem("Remuneracao", "Valor")), ("os registros de 2026", json.dumps([reg(2026, 12)])), ("uma lista de textos", '["a"]')):
        erro, _, meses = rodada(r)
        caso(f"TCE-RJ: {nome} em 2027 é falha com o nome da fonte, e 2026 fica igual",
             isinstance(erro, ano_novo.AnoCorrenteFalhou) and "situação funcional de 2027" in str(erro) and meses == [202512, 202612])
    caso("TCE-RJ: 2027 vazio não é falha", rodada("[]")[0] is None)


# ---------------------------------------------------------------- o site não mostra o ano novo antes do primeiro salário
def _site(caso):
    cols = ["id_politico", "ano", "mes", "categoria", "valor"]
    base = [("dep-1", 2026, 12, "salario", 46366.19), ("dep-1", 2026, 12, "cota_parlamentar", 10.0), ("sen-7", 2026, 12, "salario", 46366.19), ("exe-3", 2026, 11, "salario", 1.0)]
    novas = [("dep-1", 2027, 1, "cota_parlamentar", 80.5), ("dep-1", 2027, 1, "auxilio_moradia", 4253.0), ("sen-7", 2027, 1, "cota_parlamentar", 9.0)]
    filtro = getattr(site, "sem_ano_sem_salario", lambda l: l)
    with mock.patch.object(site, "log", lambda *a: None):
        r = lambda linhas: sorted(filtro(pd.DataFrame(linhas, columns=cols)).itertuples(index=False, name=None))
        caso("site: as primeiras notas de 2027 esperam o primeiro salário do ano na Casa", r(base + novas) == sorted(base))
        com = base + novas + [("sen-7", 2027, 1, "salario", 46366.19)]
        caso("site: com o primeiro salário do Senado, 2027 entra no Senado e continua esperando na Câmara", r(com) == sorted(l for l in com if not (l[0] == "dep-1" and l[1] == 2027)))
        caso("site: sem nada do ano novo, nada muda", r(base) == sorted(base))


# ---------------------------------------------------------------- a trava da soma da cota da Câmara
def _trava_da_cota(caso):
    """O ano novo sem o total mensal do site: a soma dele cresce toda semana, e isso não pode segurar a parte da Câmara."""
    novo = "ano_aberto" in padronizar.conferir_soma_da_cota.__code__.co_varnames

    def trava(nossa, antes, ano=2027, aberto=2026):
        cota = pd.DataFrame([(1, ano, 1, "TELEFONIA", nossa)], columns=["id_deputado", "ano", "mes", "tipo", "valor"])
        site_ = pd.DataFrame(columns=["id_deputado", "ano", "mes", "total_site"])
        try:
            padronizar.conferir_soma_da_cota(cota, site_, {ano: antes}, **({"ano_aberto": aberto} if novo else {}))
            return False
        except padronizar.CotaForaDoOficial:
            return True
    caso("trava da cota: sem o total do site, 2027 pode crescer de uma semana para a outra", not trava(9e6, 2e6))
    caso("trava da cota: em janeiro, 2026 também ainda cresce", not trava(250e6, 240e6, ano=2026))
    caso("trava da cota: a queda do ano corrente continua parando a montagem", trava(1.5e6, 2e6) and trava(-9e6, 2e6))
    caso("trava da cota: o ano fechado que cresce mais de 2% continua parando a montagem", trava(250e6, 240e6, ano=2025))


def executar():
    falhas, total = [], 0

    def caso(nome, ok):
        nonlocal total
        total += 1
        if not ok:
            falhas.append(nome)
    for grupo in (_regra, _camara, _senado, _conferencia_da_ceaps, _atividade, _assembleias, _limpeza_dos_textos, _tce_rj, _trava_da_cota, _site):
        try:
            grupo(caso)
        except Exception as e:  # noqa: BLE001 - um grupo que quebra é falha, e os outros rodam
            caso(f"{grupo.__name__}: quebrou ({type(e).__name__}: {e})", False)
    print(f"virada do ano: {total - len(falhas)}/{total} casos certos" + ("; falharam:\n- " + "\n- ".join(falhas) if falhas else ""))
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(executar())
