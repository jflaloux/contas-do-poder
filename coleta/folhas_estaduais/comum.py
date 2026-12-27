"""O que é comum às folhas de pagamento dos estados: o arquivo de cada estado, os meses que faltam, os nomes a procurar
e a classificação das rubricas (salário, 13º, férias, auxílios, outros, abate-teto).

Cada estado grava dados/governadores/folha/<uf>.csv (vai para o Git), uma linha por pessoa e mês, só do governador, do
vice e de quem governou interinamente (e, quando a pessoa recebe por outro cargo, como a governadora de Pernambuco,
pelo nome). Nunca guardamos CPF (nem mascarado) nem descontos pessoais (empréstimos, pensão alimentícia...): só o que
a pessoa recebe (o bruto e as partes dele) e o abate-teto, que é o corte feito para ninguém passar do teto.
"""
import json
import re

import pandas as pd

from ..config import DADOS
from ..util import gravar_csv, hoje_brasil, log, normalizar_nome
from ..vereadores.comum import menos_meses, meses, ultimo_mes_fechado

PASTA = DADOS / "governadores" / "folha"
CURADO = DADOS / "governadores" / "governadores.json"
INICIO = 202501
# salario: subsídio (ou vencimento) do mês; decimo: 13º; ferias: 1/3 de férias e férias vendidas; beneficios: auxílios
# (alimentação, saúde...); outros: o resto do que é pago (atrasados, diferenças, verbas eventuais); redutor: abate-teto
# (positivo; já descontado do bruto); bruto: o total pago no mês, como a folha mostra. Parte desconhecida = vazio.
COLUNAS = ["aaaamm", "tp", "nome", "cargo", "salario", "decimo", "ferias", "beneficios", "outros", "redutor", "bruto"]
PARTES = ["salario", "decimo", "ferias", "beneficios", "outros"]


def arquivo(uf):
    return PASTA / f"{uf.lower()}.csv"


def ler(uf):
    a = arquivo(uf)
    return pd.read_csv(a) if a.exists() else pd.DataFrame(columns=COLUNAS)


def gravar(uf, linhas, meses_feitos, motivo=None):
    """Troca, no arquivo do estado, os meses processados agora pelas linhas novas (gravação segura: se a fonte trouxe
    bem menos do que o gravado, fica o arquivo anterior, que é o que volta). O mês cujo arquivo não traz a folha daquele
    mês (sem_mes_trocado) fica de fora: o que já estava gravado dele continua, e o mês é lido de novo na próxima rodada.
    O motivo da recusa vai para meses_recusados.json (o site diz por que o mês falta) e sai de lá quando o mês entra."""
    _recusados_agora.pop(uf, None)
    linhas, meses_feitos = sem_mes_trocado(uf, linhas, meses_feitos)
    velhas = ler(uf)
    # a mesma pessoa pode aparecer duas vezes na lista de ocupantes (a vice que vira governadora): linhas iguais contam uma vez
    novas = pd.DataFrame(linhas, columns=COLUNAS).drop_duplicates()
    if len(velhas):
        velhas = velhas[~velhas.aaaamm.isin(set(meses_feitos))]
    df = pd.concat([velhas, novas], ignore_index=True) if len(velhas) else novas
    PASTA.mkdir(parents=True, exist_ok=True)
    if not gravar_csv(df.sort_values(["aaaamm", "tp", "nome"]), arquivo(uf), motivo=motivo):
        _anotar_recusados(uf, ())
        return ler(uf)
    _anotar_recusados(uf, meses_feitos)
    return df


def arquivo_recusados():
    """{uf: {aaaamm: motivo}}: os meses que sem_mes_trocado deixou de fora, com a frase que o site mostra (mf.sd)."""
    return PASTA / "meses_recusados.json"


def _ler_recusados():
    try:
        return json.loads(arquivo_recusados().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _anotar_recusados(uf, gravados):
    """Põe os meses recusados agora (com o motivo) e tira os meses que acabam de ser gravados. O mês que já está na lista, com
    o mesmo motivo (o texto sem o "lido em"), fica com o texto da primeira leitura: recusado de novo numa rodada seguinte, com
    o mesmo arquivo, o site não passa a dizer "lido em" a data de cada rodada (nem muda a data da página toda semana). Com
    outro motivo (o portal trocou o arquivo, e o novo também não serve), entra o texto novo, com a data nova."""
    from ..util import gravar_json
    todos = _ler_recusados()
    antes = todos.get(uf, {})
    mesmo = lambda velho, texto: velho is not None and _sem_data(velho) == _sem_data(texto)
    novo = {**{k: v for k, v in antes.items() if int(k) not in set(gravados)},
            **{str(am): antes[str(am)] if mesmo(antes.get(str(am)), texto) else texto
               for am, texto in _recusados_agora.get(uf, {}).items()}}
    if novo == antes:
        return
    if novo:
        todos[uf] = dict(sorted(novo.items()))
    else:
        todos.pop(uf, None)
    gravar_json(arquivo_recusados(), dict(sorted(todos.items())), compacto=False, indent=1, final="\n",
                motivo="o mês recusado que entrou na folha sai da lista dos meses recusados")


def _sem_data(texto):
    """O motivo sem o "lido em dd/mm/aaaa" (para comparar a recusa de uma rodada com a da anterior)."""
    return re.sub(r",? lido em \d{2}/\d{2}/\d{4},?", "", texto)


def meses_sem_dado(uf, meses):
    """[[aaaamm, motivo]] dos meses recusados (meses_recusados.json) que faltam no meio da folha do estado (`meses`: os
    meses que estão nela). O mês que entra, ou que fica depois do último mês da folha, não aparece."""
    if not meses:
        return []
    return [[int(k), t] for k, t in sorted(_ler_recusados().get(uf, {}).items())
            if int(k) not in meses and min(meses) < int(k) < max(meses)]


# Arquivo de um mês que não traz a folha daquele mês. Em Minas Gerais, o arquivo que o portal lista como abril de 2026, lido
# em 22/10/2026, trazia Romeu Zema como governador e Mateus Simões como vice, com os valores da lei que valeu de fev/2024 a
# jan/2025, quando a troca tinha sido em 22/03/2026; o site mostrou esses valores como o pagamento de abril de 2026 (ver
# /correcoes). O mês só é recusado com os dois sinais na mesma linha: a pessoa não ocupava o cargo em nenhum dia do mês, e
# o salário é, ao centavo, o subsídio inteiro de uma lei que não vigorava no mês. Cada sinal sozinho é normal e fica, com
# aviso: os acertos de quem saiu, pagos no mês seguinte; o valor antigo pago antes de um reajuste retroativo (Alagoas, de
# maio a julho de 2026). E não se recusa o mês em que quem ocupou o cargo no mês inteiro tem a linha dele no cargo.
TOLERANCIA_LEI = 0.05  # R$: "ao centavo", com folga para o arredondamento da folha
_avisos_mes = {}  # uf -> {texto: None}: os avisos desta execução (gravar é chamado várias vezes, com as linhas acumuladas)
_recusados_agora = {}  # uf -> {aaaamm: motivo}: os meses recusados na chamada de gravar em curso
_MESES_NOME = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro",
               "dezembro")


def _curado(uf):
    for e in json.loads(CURADO.read_text(encoding="utf-8")):
        if e["uf"] == uf:
            return e
    return None


def _mes_de(dia):
    return int(dia[:4]) * 100 + int(dia[5:7])


def _meses_no_cargo(o):
    """(primeiro, último) mês com pelo menos um dia no cargo ("ate" não conta: no dia da troca, o cargo já é de quem entra)."""
    ate = 999912
    if o.get("ate"):
        ate = _mes_de(o["ate"]) if o["ate"][8:10] != "01" else menos_meses(_mes_de(o["ate"]), 1)
    return _mes_de(o["de"]), ate


def sinais_do_mes(uf, aaaamm, linhas, estado=None):
    """Os sinais de que o arquivo de um mês não traz a folha daquele mês, linha por linha: [(linha, fora, antiga)].
    fora: a pessoa da linha (pelo nome, entre todos os que já ocuparam o cargo da linha) não ocupava esse cargo em nenhum
    dia do mês. antiga: o salário (ou, onde a folha não separa, o bruto) é o subsídio inteiro do cargo numa lei que não
    vigorava em nenhum dia do mês (dados/governadores/governadores.json, "subsidio"). Pessoa que não se acha pelo nome e
    cargo sem lei no arquivo não dão sinal."""
    from ..governadores import _vigente
    e = estado or _curado(uf)
    if not e:
        return [(l, False, False) for l in linhas]
    ini, fim = f"{aaaamm // 100}-{aaaamm % 100:02d}-01", aaaamm
    saida = []
    for l in linhas:
        cargo_lei = "vice" if l["tp"] == "vice" else "gov"
        ocs = _ocupacoes(e, l)
        fora = bool(ocs) and not any(a <= aaaamm <= b for a, b in map(_meses_no_cargo, ocs))
        valor = _valor(l)
        no_mes = [x["valor"] for x in (_vigente(e.get("subsidio", []), cargo_lei, ini), _vigente(e.get("subsidio", []), cargo_lei, fim)) if x]
        antiga = bool(valor) and bool(no_mes) and all(abs(valor - v) > TOLERANCIA_LEI for v in no_mes) and any(
            abs(valor - s["valor"]) <= TOLERANCIA_LEI for s in e.get("subsidio", []) if s["cargo"] == cargo_lei)
        saida.append((l, fora, antiga))
    return saida


def _valor(l):
    return l["salario"] if l.get("salario") is not None else l["bruto"]


def _ocupacoes(e, l):
    """Os períodos (linhas de "ocupantes") da pessoa de uma linha da folha no cargo da linha: a de nome mais parecido entre
    todos os que já ocuparam o cargo. [] quando nenhum nome casa."""
    from ..governadores import _tokens
    cargos = ("vice",) if l["tp"] == "vice" else ("gov", "exercicio")
    tok = _tokens(l["nome"])
    melhor = None
    for o in e["ocupantes"]:
        if o["cargo"] in cargos:
            nota = len(tok & (_tokens(o.get("folha_nome")) | _tokens(o.get("civil")) | _tokens(o["nome"])))
            if nota and (melhor is None or nota > melhor[0]):
                melhor = (nota, o["nome"])
    return [o for o in e["ocupantes"] if melhor and o["cargo"] in cargos and o["nome"] == melhor[1]]


def _motivo_site(e, aaaamm, linhas):
    """A frase curta do mês recusado, para o site (mf.sd), só com o que o arquivo mostra: quem estava no cargo sem o ocupar
    (com o dia da saída ou da entrada) e de quando era a lei dos valores."""
    dia = lambda d: f"{d[8:10]}/{d[5:7]}/{d[:4]}"
    quem, antiga = [], True
    for l in linhas:
        ocs = _ocupacoes(e, l)
        if ocs and all(aaaamm > _meses_no_cargo(o)[1] for o in ocs):
            q = f"quem tinha saído em {dia(max(o['ate'] for o in ocs))}"
        elif ocs:
            q = f"quem só entrou no cargo em {dia(min(o['de'] for o in ocs))}"
        else:
            continue
        if q not in quem:
            quem.append(q)
        cargo_lei = "vice" if l["tp"] == "vice" else "gov"
        leis = [s for s in e.get("subsidio", []) if s["cargo"] == cargo_lei and abs(_valor(l) - s["valor"]) <= TOLERANCIA_LEI]
        antiga = antiga and all(_mes_de(s["desde"] + "-01") < aaaamm for s in leis)
    portal = "o portal de dados abertos" if "dados" in _fonte(e["uf"]).split("/")[2:3][0] else "o portal"
    return (f"O arquivo que {portal} lista como {_MESES_NOME[aaaamm % 100 - 1]} de {aaaamm // 100}, lido em "
            f"{_lido_em().strftime('%d/%m/%Y')}, trazia no cargo {' e '.join(quem)}, com os valores "
            f"{'da lei antiga' if antiga else 'de uma lei que não vigorava no mês'}. Por isso, não o usamos.")


def _lido_em():
    from ..util import hoje_brasil
    return hoje_brasil()


def _fonte(uf):
    try:
        from . import ESTADOS
        return ESTADOS[uf].FONTE or "https:///"
    except (KeyError, AttributeError, ImportError):
        return "https:///"


def _ocupou_o_mes_inteiro(e, aaaamm, linhas_do_mes):
    """Quem ocupou o cargo em todos os dias do mês tem a linha dele, nesse cargo, no arquivo do mês?"""
    from ..governadores import _tokens
    ini = f"{aaaamm // 100}-{aaaamm % 100:02d}-01"
    prox = aaaamm + 89 if aaaamm % 100 == 12 else aaaamm + 1
    fim = f"{prox // 100}-{prox % 100:02d}-01"
    for o in e["ocupantes"]:
        if o["de"] <= ini and (not o.get("ate") or o["ate"] >= fim):
            tp = "vice" if o["cargo"] == "vice" else "gov"
            nomes = _tokens(o.get("folha_nome")) | _tokens(o.get("civil")) | _tokens(o["nome"])
            if any(l["tp"] == tp and len(_tokens(l["nome"]) & nomes) >= 2 for l in linhas_do_mes):
                return True
    return False


def sem_mes_trocado(uf, linhas, meses_feitos):
    """(linhas, meses_feitos) sem os meses cujo arquivo não traz a folha daquele mês: uma linha com os dois sinais de
    sinais_do_mes, e ninguém que ocupou o cargo no mês inteiro com a linha dele. O mês recusado não entra (fica o que já
    estava gravado dele) e não conta como lido: a próxima rodada o pede de novo e, se o arquivo da fonte tiver mudado, o
    mês entra sozinho. A recusa e o sinal sozinho vão para o log e para a situação da fonte (onde.avisar), sem parar a
    coleta nem marcar falha."""
    from .. import onde
    e = _curado(uf)
    if not e:
        return linhas, meses_feitos
    fmt = lambda am: f"{am % 100:02d}/{am // 100}"
    br = lambda v: f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    recusados, avisos = set(), _avisos_mes.setdefault(uf, {})
    for am in sorted(set(meses_feitos)):
        do_mes = [l for l in linhas if int(l["aaaamm"]) == am]
        sinais = sinais_do_mes(uf, am, do_mes, e)
        dois = [(l, f, a) for l, f, a in sinais if f and a]
        valor = _valor
        if dois and not _ocupou_o_mes_inteiro(e, am, do_mes):
            recusados.add(am)
            _recusados_agora.setdefault(uf, {})[am] = _motivo_site(e, am, [l for l, _, _ in dois])
            quem = "; ".join(f"{l['nome']} ({'vice' if l['tp'] == 'vice' else 'governador'}, {br(valor(l))})" for l, _, _ in dois)
            avisos[f"{fmt(am)} recusado: o arquivo traz no cargo quem não o ocupava no mês, com o subsídio de uma lei que não "
                   f"vigorava ({quem}); o mês fica de fora e é lido de novo na próxima rodada"] = None
            continue
        for l, f, a in sinais:
            if f or a:
                avisos[f"{fmt(am)}: {l['nome']} ({'vice' if l['tp'] == 'vice' else 'governador'}, {br(valor(l))}) "
                       + ("fora do período no cargo e com o subsídio de uma lei que não vigorava, mas quem ocupou o cargo no mês "
                          "inteiro está no arquivo" if f and a else "fora do período no cargo" if f
                          else "com o subsídio de uma lei que não vigorava no mês") + " (fica)"] = None
    if avisos:
        texto = "; ".join(avisos)
        avisar(uf, texto)
        onde.avisar(f"Folha: {texto}")
    if not recusados:
        return linhas, meses_feitos
    return ([l for l in linhas if int(l["aaaamm"]) not in recusados],
            [am for am in meses_feitos if am not in recusados])


def a_fazer(uf, ultimo, refazer=2):
    """Meses de INICIO até ultimo que ainda não estão no arquivo, mais os `refazer` últimos (a folha pode ser corrigida)."""
    tem = set(ler(uf).aaaamm.astype(int)) if arquivo(uf).exists() else set()
    todos = [a * 100 + m for a, m in meses(INICIO, ultimo)]
    recentes = set(todos[-refazer:]) if refazer else set()
    return [am for am in todos if am not in tem or am in recentes]


def ocupantes(uf, hoje=None):
    """Governadores, vices e governadores em exercício do estado desde INICIO: [{nome, civil, folha_nome, cargo, de, ate}].
    Quem só toma posse depois de hoje (os eleitos, antes de 06/01/2027) ainda não está na folha e fica de fora. Quem
    segue no mesmo cargo (reeleito: uma linha até a posse e outra depois) vem numa linha só, para a folha do mês da posse
    não ser lida duas vezes."""
    hoje = (hoje or hoje_brasil()).isoformat()  # o dia em Brasília, não o da máquina
    for e in json.loads(CURADO.read_text(encoding="utf-8")):
        if e["uf"] != uf:
            continue
        saida = []
        for o in sorted((o for o in e["ocupantes"] if o["de"] <= hoje), key=lambda o: o["de"]):
            antes = next((x for x in saida if x["nome"] == o["nome"] and x["cargo"] == o["cargo"] and x.get("ate") == o["de"]), None)
            if antes:
                antes["ate"] = o.get("ate")
                continue
            saida.append(dict(o))
        return [o for o in saida if not o.get("ate") or int(o["ate"][:4]) * 100 + int(o["ate"][5:7]) >= INICIO]
    return []


def no_cargo(o, aaaamm, folga=1):
    """A pessoa ocupava o cargo naquele mês (com `folga` meses a mais nas pontas, para pegar os acertos de saída)?"""
    de = int(o["de"][:4]) * 100 + int(o["de"][5:7])
    ate = int(o["ate"][:4]) * 100 + int(o["ate"][5:7]) if o.get("ate") else 999912
    return menos_meses(de, folga) <= aaaamm <= _mais(ate, folga)


def _mais(aaaamm, n):
    a, m = divmod(aaaamm, 100)
    for _ in range(n):
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return a * 100 + m


def nomes_folha(uf, aaaamm=None):
    """{nome como está na folha: "gov" ou "vice"} de quem procurar pelo nome (campo folha_nome no arquivo). O cargo é o
    que a pessoa ocupava naquele mês (o da folha nem sempre diz: em Roraima, o vice aparece como "SEXEC")."""
    saida = {}
    for folga in (0, 1):  # primeiro o cargo do próprio mês; depois, o dos meses vizinhos (acertos de saída)
        for o in ocupantes(uf):
            if o.get("folha_nome") and (aaaamm is None or no_cargo(o, aaaamm, folga)):
                saida.setdefault(o["folha_nome"], "vice" if o["cargo"] == "vice" else "gov")
    return saida


def tp_do_cargo(cargo):
    """"gov" ou "vice" quando o cargo é o de governador ou de vice ("GOVERNADOR DO ESTADO", "VICE-GOVERNADOR"...),
    e não um cargo que só tem a palavra (assessor do governador, diretor do Hospital Governador Celso Ramos...)."""
    c = re.sub(r"\s+", " ", normalizar_nome(cargo or "")).strip()
    m = re.fullmatch(r"(VICE[- ]?)?GOVERNADORA?( D[OE] ESTADO.*)?", c)
    if not m:
        return None
    return "vice" if m.group(1) else "gov"


def classificar(descricao):
    """Parte do pagamento pelo nome da rubrica."""
    d = normalizar_nome(descricao or "")
    if re.search(r"\b13|DECIMO|NATALINA|NATAL\b", d):
        return "decimo"
    if re.search(r"FERIAS|ABONO PECUNIARIO|1/3", d):
        return "ferias"
    if re.search(r"AUX|ALIMENTA|SAUDE|BENEFICIO|CRECHE|TRANSPORTE", d):
        return "beneficios"
    if re.search(r"SUBSIDIO|VENCIMENTO|REPRESENTACAO|REMUNERACAO BASICA|SALARIO", d):
        return "salario"
    return "outros"


def eh_redutor(descricao):
    return bool(re.search(r"TETO|REDUTOR|EXCEDENTE|ABATE", normalizar_nome(descricao or "")))


def linha(aaaamm, tp, nome, cargo, bruto, partes=None, redutor=0.0):
    """partes: {salario, decimo, ferias, beneficios, outros} (None = a folha não separa)."""
    p = partes or {}
    return {"aaaamm": int(aaaamm), "tp": tp, "nome": re.sub(r"\s+", " ", str(nome)).strip(), "cargo": re.sub(r"\s+", " ", str(cargo or "")).strip(),
            **{k: (round(float(p[k]), 2) if k in p and p[k] is not None else None) for k in PARTES},
            "redutor": round(float(redutor or 0), 2), "bruto": round(float(bruto), 2)}


def somar_rubricas(rubricas):
    """[(descricao, valor, credito?)] -> (partes, redutor, bruto)."""
    partes = {k: 0.0 for k in PARTES}
    redutor = 0.0
    for desc, valor, credito in rubricas:
        v = float(valor or 0)
        if credito:
            partes[classificar(desc)] += v
        elif eh_redutor(desc):
            redutor += v
    return partes, redutor, sum(partes.values())


def ultimo_possivel():
    return ultimo_mes_fechado()


def avisar(uf, texto):
    log(f"  Folha {uf}: {texto}")


def linhas_csv(url, chaves, encoding="utf-8-sig", sep=";", timeout=600, colunas=None, pausa=10):
    """Lê um CSV grande aos poucos, sem guardar, e devolve (cabeçalho, [linhas que têm alguma das chaves]) como dicionários.
    As chaves (sem acento) são procuradas nos bytes da linha, em maiúsculas, antes de ler as colunas: é o que deixa ler
    arquivos de 100-200 MB sem gastar memória. `colunas`: nomes das colunas, para arquivo sem linha de cabeçalho.
    `pausa`: segundos de espera depois do download (os portais CKAN pedem 10 s entre pedidos no robots.txt)."""
    import csv
    import time
    from ..util import TempoEsgotado, _sessao, restante, verificar_prazo
    chaves = [normalizar_nome(c).encode("ascii") for c in chaves]
    bom = "\N{ZERO WIDTH NO-BREAK SPACE}"
    for tentativa in range(3):
        verificar_prazo()
        try:
            achadas, cab = [], (list(colunas) if colunas else None)
            with _sessao().get(url, stream=True, timeout=timeout) as r:
                r.raise_for_status()
                for i, bruta in enumerate(r.iter_lines(chunk_size=1 << 20)):
                    if cab is None:
                        cab = [c.strip() for c in next(csv.reader([bruta.decode(encoding, "replace").lstrip(bom)], delimiter=sep))]
                        continue
                    if i % 200000 == 0:
                        verificar_prazo()
                    maiusc = bruta.upper()
                    if any(c in maiusc for c in chaves):
                        achadas.append(dict(zip(cab, next(csv.reader([bruta.decode(encoding, "replace")], delimiter=sep)))))
            falta = restante()
            time.sleep(pausa if falta is None else max(0, min(pausa, falta)))
            return cab, achadas
        except TempoEsgotado:
            raise
        except Exception:
            if tentativa == 2:
                raise
            time.sleep(30)


def num(t):
    """'1.234,56', '1234.56', '1234,56' -> float."""
    from ..prefeituras.comum import num as _num
    return _num(t)
