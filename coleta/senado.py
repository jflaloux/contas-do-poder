"""Robô do Senado Federal.

Fontes:
- Dados abertos legislativos (lista e dados dos senadores): https://legis.senado.leg.br/dadosabertos/docs/
- Dados abertos administrativos: https://adm.senado.gov.br/adm-dadosabertos/swagger-ui/index.html
  * folha de pagamento mensal (inclui os senadores)
  * cota parlamentar (CEAPS)
  * recursos utilizados (outros gastos, auxílio-moradia/imóvel funcional, pessoal) — só senadores em exercício
"""
import csv
import io
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import requests

import html as H

from . import ano_novo
from .config import (ANO_ABERTO, ANOS, BRUTOS, CACHE, DADOS, HOJE, INICIO_LEGISLATURA, LEGISLATURA, PARALELO,
                     meses_da_legislatura)
from .util import (TempoEsgotado, baixar, cache_valido, dormir, gravar_csv, ler_json, log, normalizar_nome,
                   numero_br, salvar_json)

LEGIS = "https://legis.senado.leg.br/dadosabertos"
ADM = "https://adm.senado.gov.br/adm-dadosabertos/api/v1"
C = CACHE / "senado"
JSON = {"Accept": "application/json"}


def _como_lista(x):
    if x is None:
        return []
    return x if isinstance(x, list) else [x]


# ---------------------------------------------------------------- senadores
def _detalhe(cod):
    arq = C / "detalhe" / f"{cod}.json"
    if cache_valido(arq, 30):
        return ler_json(arq)
    d = baixar(f"{LEGIS}/senador/{cod}", headers=JSON).json()["DetalheParlamentar"]["Parlamentar"]
    salvar_json(arq, d)
    return d


def _exercicios(cod):
    """Períodos em que a pessoa de fato exerceu o mandato de senador, recortados para a legislatura."""
    arq = C / "mandatos" / f"{cod}.json"
    if cache_valido(arq, 7):
        d = ler_json(arq)
    else:
        d = baixar(f"{LEGIS}/senador/{cod}/mandatos", headers=JSON).json()
        salvar_json(arq, d)
    inicio_leg = f"{INICIO_LEGISLATURA[0]}-{INICIO_LEGISLATURA[1]:02d}-01"
    hoje = HOJE.isoformat()
    periodos = []
    mandatos = _como_lista(d.get("MandatoParlamentar", {}).get("Parlamentar", {}).get("Mandatos", {}).get("Mandato"))
    for m in mandatos:
        for e in _como_lista((m.get("Exercicios") or {}).get("Exercicio")):
            ini, fim = e.get("DataInicio"), e.get("DataFim") or hoje
            if not ini or fim < inicio_leg or ini > hoje:
                continue
            periodos.append({"inicio": max(ini, inicio_leg), "fim": min(fim, hoje),
                             "motivo_saida": e.get("DescricaoCausaAfastamento")})
    return sorted(periodos, key=lambda x: x["inicio"])


def senadores():
    """Todos com mandato na legislatura (titulares e suplentes), com os períodos em que de fato exerceram."""
    arq = C / "senadores_v2.json"
    if cache_valido(arq, 1):
        return ler_json(arq)
    log("Senado: lista de senadores")
    leg = baixar(f"{LEGIS}/senador/lista/legislatura/{LEGISLATURA}", headers=JSON).json()
    leg = _como_lista(leg["ListaParlamentarLegislatura"]["Parlamentares"]["Parlamentar"])
    atual = baixar(f"{LEGIS}/senador/lista/atual", headers=JSON).json()
    atual = {p["IdentificacaoParlamentar"]["CodigoParlamentar"]: p["IdentificacaoParlamentar"]
             for p in _como_lista(atual["ListaParlamentarEmExercicio"]["Parlamentares"]["Parlamentar"])}

    base = {}
    for p in leg:
        ident = p["IdentificacaoParlamentar"]
        mandatos = _como_lista(p.get("Mandatos", {}).get("Mandato"))
        uf = mandatos[0].get("UfParlamentar") if mandatos else None
        participacao = mandatos[0].get("DescricaoParticipacao") if mandatos else None
        base[ident["CodigoParlamentar"]] = {"ident": ident, "uf": uf, "participacao": participacao}

    detalhes, exercicios = {}, {}
    with ThreadPoolExecutor(PARALELO) as ex:
        futuros = {ex.submit(_detalhe, cod): cod for cod in base}
        for f in as_completed(futuros):
            try:
                detalhes[futuros[f]] = f.result()
            except requests.HTTPError:
                detalhes[futuros[f]] = {}
        futuros = {ex.submit(_exercicios, cod): cod for cod in base}
        for f in as_completed(futuros):
            exercicios[futuros[f]] = f.result()

    saida = []
    for cod, b in base.items():
        det = detalhes.get(cod, {})
        ident = {**b["ident"], **(det.get("IdentificacaoParlamentar") or {}), **(atual.get(cod) or {})}
        basicos = det.get("DadosBasicosParlamentar") or {}
        saida.append({
            "id": int(cod),
            "nome": ident.get("NomeParlamentar"),
            "nome_civil": ident.get("NomeCompletoParlamentar"),
            "sexo": {"Masculino": "M", "Feminino": "F"}.get(ident.get("SexoParlamentar")),
            "partido": ident.get("SiglaPartidoParlamentar"),
            "uf": ident.get("UfParlamentar") or b["uf"],
            "foto": (ident.get("UrlFotoParlamentar") or "").replace("http://", "https://") or None,
            "em_exercicio": cod in atual,
            "participacao": b["participacao"],
            "exercicios": exercicios.get(cod, []),
            "exerceu_na_legislatura": bool(exercicios.get(cod)),
            "data_nascimento": basicos.get("DataNascimento"),
            "municipio_nascimento": basicos.get("Naturalidade"),
            "uf_nascimento": basicos.get("UfNaturalidade"),
            "pagina_oficial": f"https://www25.senado.leg.br/web/senadores/senador/-/perfil/{cod}",
        })
    saida.sort(key=lambda s: s["nome"] or "")
    salvar_json(arq, saida)
    log(f"Senado: {len(saida)} com mandato na legislatura, "
        f"{sum(x['exerceu_na_legislatura'] for x in saida)} exerceram, {len(atual)} em exercício hoje")
    return saida


# ---------------------------------------------------------------- assessores dos gabinetes
RX_GABINETE = re.compile(r"^(?:Gabinete|Escrit[oó]rio de Apoio(?: \d+)?)\s+d[oa]\s+Senador[a]?\s+(.+)$", re.I)


def assessores(lista):
    """Mapa: nome do servidor comissionado -> código do senador em cujo gabinete/escritório ele está lotado.
    ATENÇÃO: a API só informa a lotação atual (ou a última, para quem saiu). É uma aproximação."""
    arq = C / "comissionados.json"
    if not cache_valido(arq, 7):
        log("Senado: lista de servidores comissionados")
        salvar_json(arq, baixar(f"{ADM}/servidores/servidores/comissionados", timeout=300).json())
    servidores = ler_json(arq)

    exato, parcial = {}, []
    for sen in lista:
        if not sen["exercicios"]:
            continue
        for n in (sen.get("nome"), sen.get("nome_civil")):
            if n:
                exato.setdefault(normalizar_nome(n), sen["id"])
        parcial.append((chave_nome(sen.get("nome_civil") or sen["nome"]).split(), sen["id"]))

    def senador_da_lotacao(nome_lotacao):
        m = RX_GABINETE.match((nome_lotacao or "").strip())
        if not m:
            return None
        alvo = normalizar_nome(m.group(1))
        if alvo in exato:
            return exato[alvo]
        tokens = chave_nome(m.group(1)).split()
        candidatos = [cod for civil, cod in parcial
                      if tokens and all(t in civil for t in tokens) and civil[0] == tokens[0]]
        return candidatos[0] if len(candidatos) == 1 else None

    # O "sequencial" desta lista NÃO é o mesmo da folha de pagamento; por isso ligamos pelo nome.
    # Nomes repetidos (homônimos) com lotações diferentes são descartados.
    mapa, conflito = {}, set()
    for x in servidores:
        cod = senador_da_lotacao((x.get("lotacao") or {}).get("nome"))
        chave = normalizar_nome(x.get("nome"))
        if not chave:
            continue
        if chave in mapa and mapa[chave] != cod:
            conflito.add(chave)
        mapa.setdefault(chave, cod)
    mapa = {k: v for k, v in mapa.items() if v and k not in conflito}
    log(f"Senado: {len(mapa)} assessores comissionados ligados a {len(set(mapa.values()))} senadores")
    return mapa


# ---------------------------------------------------------------- folha de pagamento
COLUNAS_FOLHA = {
    "REMUNERAÇÃO BÁSICA": "remuneracao_basica",
    "VANTAGENS PESSOAIS": "vantagens_pessoais",
    "FUNÇÃO COMISSIONADA": "funcao_comissionada",
    "GRATIFICAÇÃO NATALINA": "gratificacao_natalina",
    "HORAS EXTRAS": "horas_extras",
    "OUTRAS EVENTUAIS": "outras_eventuais",
    "ABONO PERMANÊNCIA": "abono_permanencia",
    "REVERSÃO TETO CONSTITUCIONAL": "reversao_teto",
    "IMPOSTO DE RENDA": "imposto_renda",
    "PREVIDÊNCIA": "previdencia",
    "FALTAS": "faltas",
    "REMUNERAÇÃO LÍQUIDA": "remuneracao_liquida",
    "DIÁRIAS": "diarias",
    "AUXÍLIOS": "auxilios",
    "VANTAGENS INDENIZATÓRIAS": "vantagens_indenizatorias",
}


PARTICULAS = {"DE", "DA", "DO", "DAS", "DOS", "E"}


def chave_nome(nome):
    return " ".join(t for t in normalizar_nome(nome).split() if t not in PARTICULAS)


def _janela(periodos):
    """(ano, mês) do primeiro mês de exercício até 3 meses depois do último."""
    ini = periodos[0]["inicio"]
    fim = max(p["fim"] for p in periodos)
    a, m = int(fim[:4]), int(fim[5:7]) + 3
    while m > 12:
        a, m = a + 1, m - 12
    return (int(ini[:4]), int(ini[5:7])), (a, m)


REMUNERATIVAS = ["remuneracao_basica", "vantagens_pessoais", "funcao_comissionada", "gratificacao_natalina",
                 "horas_extras", "outras_eventuais", "abono_permanencia", "reversao_teto"]


def _folha_mes(tarefa, nomes, mapa_assessores, janelas):
    ano, mes = tarefa
    arq = C / "folha_v4" / f"{ano}-{mes:02d}.json"
    recente = (ano, mes) >= ((HOJE.year, HOJE.month - 1) if HOJE.month > 1 else (HOJE.year - 1, 12))
    if cache_valido(arq, 3 if recente else None):
        return
    try:
        texto = baixar(f"{ADM}/servidores/remuneracoes/{ano}/{mes}/csv", timeout=180).content.decode("utf-8-sig")
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            salvar_json(arq, {"senadores": [], "gabinetes": []})
            return
        raise
    linhas = []
    gabinetes = {}
    for row in csv.DictReader(io.StringIO(texto), delimiter=";"):
        cod_gab = mapa_assessores.get(normalizar_nome(row.get("NOME")))
        if cod_gab is not None:
            ini, fim = janelas[cod_gab]
            if ini <= (ano, mes) <= fim:
                bruto = sum(numero_br(row.get(orig)) or 0.0 for orig, novo in COLUNAS_FOLHA.items() if novo in REMUNERATIVAS)
                g = gabinetes.setdefault(cod_gab, {"id_senador": cod_gab, "ano": ano, "mes": mes, "valor": 0.0, "pessoas": set()})
                g["valor"] += bruto
                if bruto > 0:
                    g["pessoas"].add(row.get("SEQUENCIAL"))
        alvo = nomes.get(chave_nome(row.get("NOME")))
        if alvo is None:
            continue
        cod, (ini, fim) = alvo
        if not (ini <= (ano, mes) <= fim):
            continue
        item = {"id_senador": cod, "ano": ano, "mes": mes, "tipo_folha": row.get("TIPO FOLHA"),
                "nome_folha": row.get("NOME")}
        for original, novo in COLUNAS_FOLHA.items():
            item[novo] = numero_br(row.get(original)) or 0.0
        linhas.append(item)
    for g in gabinetes.values():
        g["valor"] = round(g["valor"], 2)
        g["pessoas"] = len(g["pessoas"])
    salvar_json(arq, {"senadores": linhas, "gabinetes": list(gabinetes.values())})


def folha(lista):
    nomes = {}
    for s in lista:
        if not s["exercicios"]:
            continue  # suplente que nunca assumiu: não é senador na folha
        for n in (s.get("nome_civil"), s.get("nome")):
            if n:
                nomes.setdefault(chave_nome(n), (s["id"], _janela(s["exercicios"])))
    janelas = {s["id"]: _janela(s["exercicios"]) for s in lista if s["exercicios"]}
    mapa = assessores(lista)
    tarefas = meses_da_legislatura()
    log(f"Senado: folha de pagamento ({len(tarefas)} meses)")
    with ThreadPoolExecutor(2) as ex:  # arquivos grandes: 2 de cada vez
        futuros = [ex.submit(_folha_mes, t, nomes, mapa, janelas) for t in tarefas]
        try:
            for f in as_completed(futuros):
                f.result()
        except TempoEsgotado:
            ex.shutdown(wait=True, cancel_futures=True)
            raise
    linhas, gabs = [], []
    for ano, mes in tarefas:
        d = ler_json(C / "folha_v4" / f"{ano}-{mes:02d}.json")
        linhas += d["senadores"]
        gabs += d["gabinetes"]
    df = pd.DataFrame(linhas)
    df.to_csv(BRUTOS / "senado_folha.csv", index=False)
    pd.DataFrame(gabs).to_csv(BRUTOS / "senado_assessores_gabinete.csv", index=False)
    log(f"Senado: folha ok ({len(df)} linhas, {df['id_senador'].nunique()} senadores encontrados)")
    return df


# ---------------------------------------------------------------- cota (CEAPS)
def ceaps():
    partes, leitura = [], ano_novo.Leitura("Senado", HOJE)

    def ler(ano):
        arq = C / "ceaps" / f"{ano}.json"
        # o ano passado ainda muda (créditos e estornos de passagens: nov/2025 de Ana Paula Lobato mudou depois da cópia)
        if not cache_valido(arq, 1 if ano >= ANO_ABERTO else 7 if ano == ANO_ABERTO - 1 else 30):
            log(f"Senado: baixando cota parlamentar (CEAPS) {ano}")
            lista = baixar(f"{ADM}/senadores/despesas_ceaps/{ano}", timeout=300).json()
            if not isinstance(lista, list) or not all(isinstance(x, dict) for x in lista):  # a cópia que já havia fica
                raise RuntimeError(f"a CEAPS de {ano} não veio como lista de despesas")
            if lista:
                nome, d = f"CEAPS de {ano}", pd.DataFrame(lista)
                ano_novo.exigir_colunas(nome, d.columns, ("id", "codSenador", "ano", "mes", "tipoDespesa", "valorReembolsado"))
                ano_novo.exigir_ano(nome, ano, d["ano"])
                ano_novo.exigir_numeros(nome, d["valorReembolsado"])
            salvar_json(arq, lista)
        df = pd.DataFrame(ler_json(arq))
        if df.empty:
            return
        df["valorReembolsado"] = pd.to_numeric(df["valorReembolsado"], errors="coerce").fillna(0.0)
        partes.append(df.groupby(["codSenador", "ano", "mes", "tipoDespesa"], as_index=False)
                        .agg(valor=("valorReembolsado", "sum"), documentos=("id", "size")))

    for ano in ANOS:
        na_base = lambda a=ano: ano_novo.cota_na_base("sen-", a, "codSenador").rename(columns={"tipo": "tipoDespesa"})
        leitura.ler(ano, "cota parlamentar (CEAPS)", lambda a=ano: ler(a), tem_dado=lambda: len(na_base()) > 0,
                    anterior=lambda: partes.append(na_base()))
    out = pd.concat(partes, ignore_index=True).rename(columns={"codSenador": "id_senador", "tipoDespesa": "tipo"})
    out["valor"] = out["valor"].round(2)
    out = out.sort_values(["id_senador", "ano", "mes", "tipo"])
    out.to_csv(BRUTOS / "senado_ceaps.csv", index=False)
    log(f"Senado: CEAPS ok ({len(out)} linhas, R$ {out['valor'].sum():,.2f})")
    return leitura


# ---------------------------------------------------------------- recursos utilizados
# O Senado lança créditos e estornos também em anos fechados: entre 09 e 12/2026 entraram na lista da cota (CEAPS) 63 créditos de
# 2023 e 2024, e o total de "recursos utilizados" guardado desses anos (que não era relido nunca) ficou com o valor antigo; a
# conferência deu 8 diferenças em 29/12/2026 (relido o total, as 8 batem). O ano fechado passa a ser relido quando o arquivo dele
# é mais velho que a lista da cota do mesmo ano (que ceaps() baixa de novo a cada 30 dias).
def recursos_antigos(cod, ano):
    """True se o total guardado do senador no ano fechado é mais velho que a lista da cota (CEAPS) daquele ano. A releitura
    que a API respondeu com 404 (marca {cod}_{ano}.404, ler_recursos) conta como leitura: não se pede de novo até a lista mudar."""
    arq, ceaps_ano = C / "recursos" / f"{cod}_{ano}.json", C / "ceaps" / f"{ano}.json"
    if not (ano < HOJE.year and arq.exists() and ceaps_ano.exists()):
        return False
    marca = arq.with_suffix(".404")
    lido = max(arq.stat().st_mtime, marca.stat().st_mtime if marca.exists() else 0)
    return lido < ceaps_ano.stat().st_mtime


def _recursos(tarefa):
    cod, ano = tarefa
    arq = C / "recursos" / f"{cod}_{ano}.json"
    # o ano passado ainda muda (créditos e estornos), e qualquer ano fechado é relido quando a lista da cota dele é mais nova
    if not recursos_antigos(cod, ano) and cache_valido(arq, 3 if ano >= ANO_ABERTO else 7 if ano == ANO_ABERTO - 1 else None):
        return
    ler_recursos(cod, ano)


def ler_recursos(cod, ano):
    """Lê de novo o "recursos utilizados" do senador no ano e guarda no cache. Devolve o que leu. A API responde 404 para quem
    não está em exercício: num ano fechado com o total já guardado, o 404 não grava a lista vazia por cima (o guardado fica,
    a marca {cod}_{ano}.404 anota a tentativa para recursos_antigos) e devolve None."""
    arq = C / "recursos" / f"{cod}_{ano}.json"
    try:
        d = baixar(f"{ADM}/senadores/{cod}/recursos-utilizados", params={"ano": ano}).json()
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            if ano < HOJE.year and arq.exists():
                arq.with_suffix(".404").write_text(HOJE.isoformat(), encoding="utf-8")
                return None
            d = {"data": []}
        else:
            raise
    salvar_json(arq, d.get("data") or [])
    return d.get("data") or []


# Outros gastos do mandato de quem não está em exercício: a API de recursos responde 404, mas a página de transparência do
# senador (o mesmo quadro "Gastos não inclusos nas Cotas") continua no ar. Até 10/11/2026 só entravam os senadores em
# exercício no dia da coleta, e quem tinha saído (ou estava de licença) ficava sem os outros gastos do mandato todo.
# O que já foi lido fica em dados/senado/outros_gastos.csv (no Git): a API para de responder quando o senador sai.
PAGINA_SEN = "https://www6g.senado.leg.br/transparencia/sen/{cod}/"
OUTROS_GUARDADOS = DADOS / "senado" / "outros_gastos.csv"


def outros_da_pagina(html):
    """[(recurso, valor)] do quadro "Gastos não inclusos nas Cotas" da página do senador, com os nomes da API
    ("Viagens Oficiais - Diárias", "Consumo de Material - Outros materiais", "Correios"...). Grupo com itens embaixo vale
    pelos itens; "consulte" (combustíveis, passagens emitidas) não tem valor."""
    i = html.find("Gastos não inclusos nas Cotas")
    if i < 0:
        return None
    corpo = html[i:]
    corpo = corpo[corpo.find("<tbody>"):corpo.find("</tbody>")]
    linhas = []
    for tr in re.findall(r"<tr([^>]*)>(.*?)</tr>", corpo, flags=re.S):
        grupo = "sen_tabela_linha_grupo" in tr[0]
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr[1], flags=re.S)
        if len(tds) < 2:
            continue
        nome = " ".join(H.unescape(re.sub(r"<div.*?</div>|<[^>]+>", " ", tds[0], flags=re.S)).split())
        valor = " ".join(H.unescape(re.sub(r"<[^>]+>", " ", tds[1])).split())
        linhas.append((grupo, nome, numero_br(valor) if re.fullmatch(r"-?[\d.]+,\d{2}", valor) else None))
    saida = []
    for k, (grupo, nome, valor) in enumerate(linhas):
        filhos = grupo and k + 1 < len(linhas) and not linhas[k + 1][0]
        if grupo and not filhos and valor is not None:
            saida.append((nome, valor))
        elif not grupo and valor is not None:
            pai = next((n for g, n, _ in reversed(linhas[:k]) if g), "")
            saida.append((f"{pai} - {nome}" if pai else nome, valor))
    return saida


def _anos_no_cargo(s):
    anos = set()
    for e in s.get("exercicios") or []:
        ini = int((e.get("inicio") or "0000")[:4])
        fim = int((e.get("fim") or str(HOJE.year))[:4])
        anos |= set(range(ini, fim + 1))
    return sorted(a for a in anos if a in ANOS)


def recursos(lista):
    """Outros gastos do mandato, benefícios e pessoal. A API só responde para quem está em exercício; de quem não está, os
    outros gastos vêm da página de transparência (uma vez por senador e ano, guardados em dados/senado/)."""
    atuais = [s["id"] for s in lista if s["em_exercicio"]]
    tarefas = [(cod, ano) for cod in atuais for ano in ANOS]
    log(f"Senado: recursos utilizados ({len(tarefas)} consultas)")
    with ThreadPoolExecutor(PARALELO) as ex:
        futuros = [ex.submit(_recursos, t) for t in tarefas]
        try:
            for f in as_completed(futuros):
                f.result()
        except TempoEsgotado:
            ex.shutdown(wait=True, cancel_futures=True)
            raise
    outros, beneficios, pessoal = [], [], []
    for cod, ano in tarefas:
        for d in ler_json(C / "recursos" / f"{cod}_{ano}.json"):
            for x in (d.get("gastosNaoInclusos") or {}).get("despesas", []):
                outros.append({"id_senador": cod, "ano": ano, "tipo": x["recurso"], "valor": x["valor"] or 0.0, "origem": "api"})
            for x in d.get("beneficios") or []:
                beneficios.append({"id_senador": cod, "ano": ano, "beneficio": x["beneficio"], "utilizacao": x["utilizacao"]})
            for x in d.get("pessoal") or []:
                pessoal.append({"id_senador": cod, "ano": ano, "local": x["local"], "quantidade": x["quantidade"]})
    outros = _outros_de_quem_saiu(lista, set(atuais), outros)
    pd.DataFrame(outros).to_csv(BRUTOS / "senado_outros_gastos.csv", index=False)
    pd.DataFrame(beneficios).to_csv(BRUTOS / "senado_beneficios.csv", index=False)
    pd.DataFrame(pessoal).to_csv(BRUTOS / "senado_pessoal.csv", index=False)
    log(f"Senado: recursos ok ({len(outros)} linhas de outros gastos)")


def _outros_de_quem_saiu(lista, atuais, outros):
    """Junta os outros gastos lidos agora (API) com os guardados e, de quem não está em exercício, lê a página de
    transparência dos anos que ainda não foram lidos. Grava dados/senado/outros_gastos.csv e devolve as linhas."""
    cols = ["id_senador", "ano", "tipo", "valor", "origem"]
    guardado = pd.read_csv(OUTROS_GUARDADOS) if OUTROS_GUARDADOS.exists() else pd.DataFrame(columns=cols)
    novos = pd.DataFrame(outros, columns=cols)
    # da API, o ano corrente de quem está em exercício (e o que veio agora); o resto, o guardado
    lidos = set(zip(novos.id_senador.astype(int), novos.ano.astype(int)))
    if len(guardado):
        guardado = guardado.loc[[(int(c), int(a)) not in lidos for c, a in zip(guardado.id_senador, guardado.ano)]]
    tem = lidos | set(zip(guardado.id_senador.astype(int), guardado.ano.astype(int)))
    # anos sem nada guardado, de quem não está em exercício hoje (lidos uma vez: a página não muda depois da saída)
    pedir = [(s["id"], a) for s in lista if s["id"] not in atuais for a in _anos_no_cargo(s)
             if (s["id"], a) not in tem]
    paginas = []
    for cod, ano in pedir:
        try:
            linhas = outros_da_pagina(baixar(PAGINA_SEN.format(cod=cod), params={"ano": ano}).text)
        except (TempoEsgotado, KeyboardInterrupt):
            raise
        except Exception as e:  # noqa: BLE001 — fica para a próxima rodada
            log(f"Senado: página de transparência de {cod} ({ano}) não abriu ({type(e).__name__})")
            continue
        if linhas is None:
            log(f"Senado: página de transparência de {cod} ({ano}) sem o quadro de outros gastos")
            continue
        paginas += [{"id_senador": cod, "ano": ano, "tipo": t, "valor": v, "origem": "pagina"} for t, v in linhas]
        paginas.append({"id_senador": cod, "ano": ano, "tipo": "(lido)", "valor": 0.0, "origem": "pagina"})  # ano lido, mesmo sem gasto
        dormir(1)
    if pedir:
        log(f"Senado: outros gastos de quem não está em exercício, {len(pedir)} páginas de transparência")
    tudo = pd.concat([guardado, novos, pd.DataFrame(paginas, columns=cols)], ignore_index=True)
    tudo = tudo.sort_values(["id_senador", "ano", "tipo"])
    OUTROS_GUARDADOS.parent.mkdir(parents=True, exist_ok=True)
    gravar_csv(tudo, OUTROS_GUARDADOS)
    return tudo[tudo.tipo != "(lido)"].to_dict("records")


def coletar():
    lista = senadores()
    leitura = ceaps()
    folha(lista)
    recursos(lista)
    log("Senado: coleta completa.")
    leitura.terminar()  # o arquivo do ano corrente que falhou: erro só agora, com o resto gravado
