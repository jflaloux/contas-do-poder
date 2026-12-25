"""Robô do Poder Executivo federal: presidente, vice-presidente e ministros de Estado.

Fonte: Portal da Transparência do Governo Federal (CGU), arquivos de download.
- Servidores, mensal (~80 MB): BASE/servidores/AAAAMM_Servidores_SIAPE
    Cadastro.csv: quem ocupa cada cargo no mês; Remuneracao.csv: quanto recebeu.
- Honorários (jetons), mensal: BASE/servidores/AAAAMM_Honorarios_Jetons
    o que cada um recebeu por participar de conselhos (estatais, Sistema S...).
- Viagens a serviço, anual (~150 MB): BASE/viagens/AAAA
    Viagem.csv: diárias, passagens e outros gastos de cada viagem.

Os arquivos são grandes, mas só interessam ~40 pessoas. Guardamos só as linhas delas em
dados/portal_transparencia/ (poucos KB por mês). Essa pasta vai para o Git: assim o robô semanal só
baixa os meses novos, sem pedir ao Portal os 40 meses de novo. O arquivo baixado é descartado.
O Portal publica os salários com uns 2 meses de atraso; mês ainda não publicado é pulado.
O período não é o da legislatura: o mandato do Presidente troca em 05/01/2027, e a coleta segue depois de janeiro, com a
Câmara e o Senado parados ou não (config.meses_do_executivo).

Educação com o Portal: no máximo um download a cada 30 s. Se o Portal pedir verificação
humana (bloqueio temporário, resposta 405/429), o robô NÃO tenta contornar: para de baixar e usa o
que já está no cache. Na semana seguinte continua de onde parou.
"""
import csv
import io
import re
import time
import zipfile

import pandas as pd
import requests

from .config import BRUTOS, DADOS, meses_do_executivo
from .util import _sessao, dado_velho, gravar_json, ler_json, log, normalizar_nome, numero_br, salvar_json, verificar_prazo

BASE = "https://portaldatransparencia.gov.br/download-de-dados"
C = DADOS / "portal_transparencia"
INTERVALO = 30  # segundos entre downloads do Portal (com menos que isso ele pede verificação humana)
_ultimo_download = [0.0]
# meses recentes já gravados que uma coleta lê de novo (cada mês do SIAPE tem ~90 MB; os 4 de uma vez pesariam na etapa do
# GitHub, de 15 min, e no Portal, que pede verificação humana quando recebe pedidos demais): o resto fica para a próxima
MAX_RELEITURAS = 2
_releituras = [0]
_falhas_releitura = []  # releituras que não abriram nesta coleta (ficou o gravado): vão para a situação, como aviso


def _releitura_falhou(o_que, e):
    """Numa releitura de mês ou ano já gravado, o erro de rede (depois das tentativas) não derruba a etapa: fica o que estava
    gravado e o aviso vai para a situação da fonte (onde.avisar, sem marcar falha)."""
    from . import onde
    _falhas_releitura.append(f"{o_que} ({type(e).__name__})")
    log(f"  Portal: releitura sem resposta ({o_que}, {type(e).__name__}); fica o que estava gravado")
    onde.avisar("Releitura sem resposta no Portal da Transparência (fica o que estava gravado): " + ", ".join(_falhas_releitura))
CARGOS = {"PRESIDENTE DA REPUBLICA": "presidente", "VICE-PRESIDENTE DA REPUBLICA": "vice",
          "MINISTRO DE ESTADO": "ministro"}
# colunas da remuneração que usamos (nome do Portal, sem acentos, em maiúsculas -> nome curto)
REMUNERACAO = {
    "REMUNERACAO BASICA BRUTA (R$)": "bruta",
    "ABATE-TETO (R$)": "abate_teto",
    "GRATIFICACAO NATALINA (R$)": "natalina",
    "ABATE-TETO DA GRATIFICACAO NATALINA (R$)": "abate_natalina",
    "FERIAS (R$)": "ferias",
    "OUTRAS REMUNERACOES EVENTUAIS (R$)": "eventuais",
    "TOTAL DE VERBAS INDENIZATORIAS (R$)(*)": "indenizatorias",
}


class NaoPublicado(Exception):
    """O Portal ainda não publicou este arquivo."""


class PortalBloqueou(Exception):
    """O Portal pediu verificação humana (bloqueio temporário por excesso de pedidos)."""


def _baixar_zip(caminho, tentativas=3):
    """Baixa um zip do Portal. O endereço redireciona para o arquivo; 403/404 = ainda não publicado."""
    verificar_prazo()
    for i in range(tentativas):
        espera = _ultimo_download[0] + INTERVALO - time.time()
        if espera > 0:
            time.sleep(espera)
        _ultimo_download[0] = time.time()
        try:
            r = _sessao().get(f"{BASE}/{caminho}", timeout=300)
            if r.status_code in (403, 404):
                raise NaoPublicado(caminho)
            if r.status_code in (405, 429) or b"Human Verification" in r.content[:3000]:
                raise PortalBloqueou(caminho)
            r.raise_for_status()
            return zipfile.ZipFile(io.BytesIO(r.content))
        except requests.RequestException:
            if i == tentativas - 1:
                raise
            time.sleep(5 * (i + 1))


def _texto(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin1")


def _linhas(z, final, filtro):
    """Cabeçalho e linhas (já separadas em colunas) do CSV que termina em `final`, só as que passam no filtro (bytes)."""
    nome = next(n for n in z.namelist() if n.endswith(final))
    with z.open(nome) as f:
        cab = next(csv.reader([_texto(next(f))], delimiter=";"))
        saida = [next(csv.reader([_texto(l)], delimiter=";")) for l in f if filtro(l)]
    return cab, saida


_bloqueado = [False]


def _avisar_bloqueio():
    if not _bloqueado[0]:
        log("  ATENÇÃO: o Portal da Transparência pediu verificação humana (excesso de pedidos). "
            "Paramos de baixar e usamos o que já está no cache; o resto fica para a próxima vez.")
    _bloqueado[0] = True


# ---------------------------------------------------------------- mês a mês
def _mes(ano, mes):
    """Quem ocupava os cargos no mês, quanto recebeu e os jetons. Guarda em cache."""
    aaaamm = f"{ano}{mes:02d}"
    arq = C / f"{aaaamm}.json"
    recente = (ano * 12 + mes) >= (time.localtime().tm_year * 12 + time.localtime().tm_mon - 4)
    # arquivo do Git: no GitHub, a data é a do checkout (util.dado_velho); os meses antigos não são lidos de novo
    if arq.exists() and (not recente or _bloqueado[0] or not dado_velho(arq, 30) or _releituras[0] >= MAX_RELEITURAS):
        return ler_json(arq)
    if arq.exists():
        _releituras[0] += 1
    if _bloqueado[0]:
        return None
    try:
        z = _baixar_zip(f"servidores/{aaaamm}_Servidores_SIAPE")
    except NaoPublicado:  # 403/404: na releitura de um mês já gravado, fica o que estava
        return ler_json(arq) if arq.exists() else None
    except PortalBloqueou:
        _avisar_bloqueio()
        return ler_json(arq) if arq.exists() else None
    except (requests.RequestException, zipfile.BadZipFile) as e:
        if not arq.exists():
            raise
        _releitura_falhou(f"mês {mes:02d}/{ano}", e)
        return ler_json(arq)
    cab, linhas = _linhas(z, "_Cadastro.csv", lambda l: b"MINISTRO DE ESTADO" in l or b"PRESIDENTE DA REPUBLICA" in l)
    i = {c: k for k, c in enumerate(cab)}
    pessoas = {}
    for r in linhas:
        cargo = CARGOS.get(r[i["DESCRICAO_CARGO"]].strip().upper())
        if not cargo:
            continue
        p = pessoas.setdefault(r[i["Id_SERVIDOR_PORTAL"]], {"nome": r[i["NOME"]].strip(), "cpf": r[i["CPF"]], "cargos": [], "remuneracao": None})
        uorg = r[i["UORG_EXERCICIO"]] if r[i["UORG_EXERCICIO"]] not in ("Inválido", "Sem informação") else r[i["UORG_LOTACAO"]]
        p["cargos"].append({"cargo": cargo, "cod_orgao": r[i["COD_ORG_EXERCICIO"]], "orgao": r[i["ORG_EXERCICIO"]], "uorg": uorg,
                            "nomeacao": r[i.get("DATA_NOMEACAO_CARGOFUNCAO", i["DATA_INGRESSO_CARGOFUNCAO"])] or r[i["DATA_INGRESSO_CARGOFUNCAO"]]})
    ids = {f'"{id_}"'.encode() for id_ in pessoas}
    cab, linhas = _linhas(z, "_Remuneracao.csv", lambda l: (lambda p: len(p) > 2 and p[2] in ids)(l.split(b";", 3)))
    col = {REMUNERACAO[normalizar_nome(c)]: k for k, c in enumerate(cab) if normalizar_nome(c) in REMUNERACAO}
    for r in linhas:
        p = pessoas[r[2]]
        valores = {nome: numero_br(r[k]) or 0.0 for nome, k in col.items()}
        if p["remuneracao"]:  # mais de uma linha: soma
            valores = {k: round(v + p["remuneracao"].get(k, 0.0), 2) for k, v in valores.items()}
        p["remuneracao"] = valores
    del z
    # jetons (arquivo pequeno)
    try:
        zj = _baixar_zip(f"servidores/{aaaamm}_Honorarios_Jetons")
        cab, linhas = _linhas(zj, ".csv", lambda l: (lambda p: len(p) > 2 and p[2] in ids)(l.split(b";", 3)))
        i = {c: k for k, c in enumerate(cab)}
        for r in linhas:
            pessoas[r[i["Id_SERVIDOR_PORTAL"]]].setdefault("jetons", []).append(
                {"empresa": r[i["EMPRESA"]].strip(), "valor": numero_br(r[i["VALOR"]]) or 0.0})
    except NaoPublicado:
        pass
    except PortalBloqueou:
        _avisar_bloqueio()
        return ler_json(arq) if arq.exists() else None  # sem os jetons o mês fica incompleto: tenta de novo na próxima vez
    except (requests.RequestException, zipfile.BadZipFile) as e:
        if not arq.exists():
            raise
        _releitura_falhou(f"jetons de {mes:02d}/{ano}", e)
        return ler_json(arq)
    dados = {"ano": ano, "mes": mes, "pessoas": pessoas}
    if not gravar_json(arq, dados, compacto=False, indent=1, pessoas=("pessoas",)):  # vai para o Git: recusado, fica o anterior
        return ler_json(arq)
    return dados


# ---------------------------------------------------------------- viagens
# Viagens que vêm sem CPF no arquivo do Portal e com o nome diferente do cadastro (SIAPE), conferidas à mão em 25/12/2026, nos
# zips de 2023 a 2026: id do Portal -> [(nome exato na viagem, órgão da viagem)]. Só casa a viagem sem CPF com esse nome, nesse
# órgão (solicitante ou superior) e num mês no cargo. A regra geral do nome parecido (_casar_sem_cpf) só avisa na situação, para
# alguém conferir e pôr o caso aqui: sozinha, ela ligaria a um ministro o homônimo do mesmo órgão (13 pessoas na Presidência).
VIAGENS_SEM_CPF = {
    "634301": [("SIMONE NASSAR TEBET", "Ministério do Planejamento e Orçamento")],               # SIAPE: ... TEBET ROCHA
    "3659914": [("MARGARETH MENEZES DA PURIFICACAO COSTA", "Ministério da Cultura")],             # SIAPE: sem COSTA
    "4253827": [("JOSE NOBRE GUIMARAES", "Presidência da República")],                            # o nome igual, sem CPF
}
_LIGACAO = {"DA", "DE", "DO", "DOS", "DAS", "E"}
_GENERICAS = {"MINISTERIO", "MIN", "UNIDADES", "UNIDADE", "COM", "VINCULO", "DIRETO", "GABINETE"}


def _nome_parecido(nome_viagem, nome_siape):
    """O mesmo nome com um sobrenome a mais ou a menos ("SIMONE NASSAR TEBET" e "SIMONE NASSAR TEBET ROCHA"): o mesmo primeiro
    nome, as palavras de um contidas nas do outro e pelo menos 3 palavras em comum, sem contar "da", "de", "dos"..."""
    a = [x for x in normalizar_nome(nome_viagem).split() if x not in _LIGACAO]
    b = [x for x in normalizar_nome(nome_siape).split() if x not in _LIGACAO]
    if not a or not b or a[0] != b[0]:
        return False
    return (set(a) <= set(b) or set(b) <= set(a)) and len(set(a) & set(b)) >= 3


def _palavras_orgao(nome):
    """As palavras que distinguem o órgão, sem as genéricas e sem o plural ("INOVACOES" e "INOVACAO" -> "INOVAC")."""
    return [re.sub(r"(OES|AES|AO|S)$", "", x) for x in re.split(r"[^A-Z]+", normalizar_nome(nome))
            if len(x) >= 3 and x not in _LIGACAO | _GENERICAS]


def _mesmo_orgao(orgaos_viagem, orgaos_pessoa):
    """O órgão da viagem (solicitante ou superior, "Ministério do Desenvolvimento, Indústria, Comércio e Serviços - Unidades com
    vínculo direto") é um dos órgãos da pessoa no cadastro ("MIN DESENVOLV IND COMERCIO E SERVICOS"): palavra por palavra, com a
    abreviação do cadastro valendo pelo começo da palavra, as mesmas palavras nos dois ou as de um no começo do outro
    ("MINISTERIO DO MEIO AMBIENTE" e "Ministério do Meio Ambiente e Mudança do Clima"). "Vice-Presidência da República" não é
    "Presidência da República". Os códigos não servem: o cadastro e as viagens usam tabelas diferentes (17300 e 47000 para o
    Planejamento)."""
    igual = lambda x, y: x.startswith(y) or y.startswith(x)

    def cobre(a, b):
        return all(any(igual(x, y) for y in b) for x in a)

    def comeca(a, b):
        return len(a) <= len(b) and all(igual(x, y) for x, y in zip(a, b))
    for v in orgaos_viagem:
        pv = _palavras_orgao(v)
        for o in orgaos_pessoa:
            po = _palavras_orgao(o)
            if pv and po and ((cobre(po, pv) and cobre(pv, po)) or comeca(po, pv) or comeca(pv, po)):
                return True
    return False


def _da_lista_sem_cpf(nome, aaaamm, orgaos_viagem, quem, pessoas):
    """A viagem sem CPF de VIAGENS_SEM_CPF: o nome exato, o órgão e um mês no cargo (id ou None)."""
    ids = set(quem.values())
    for id_, casos in VIAGENS_SEM_CPF.items():
        if id_ in ids and id_ in pessoas and aaaamm in pessoas[id_]["meses"]:
            if any(nome == normalizar_nome(n) and _mesmo_orgao(orgaos_viagem, [o]) for n, o in casos):
                return id_
    return None


def _casar_sem_cpf(nome, aaaamm, orgaos_viagem, quem, pessoas):
    """O candidato a dono de uma viagem sem CPF que não está em VIAGENS_SEM_CPF: nome parecido (_nome_parecido), num mês em que
    ele estava no cargo e no órgão do cargo, só com um candidato. Não casa: vira aviso na situação, para conferir."""
    cands = {id_ for (_, n), id_ in quem.items() if _nome_parecido(nome, n)}
    cands = {id_ for id_ in cands if id_ in pessoas and aaaamm in pessoas[id_]["meses"]
             and _mesmo_orgao(orgaos_viagem, pessoas[id_]["orgaos"])}
    return next(iter(cands)) if len(cands) == 1 else None


def _chaves_do_filtro(quem):
    """O que a linha do arquivo de viagens precisa conter para ser lida: o nome inteiro de alguém ou as duas primeiras palavras
    (para o nome com um sobrenome a menos), nas duas codificações."""
    nomes = {n for _, n in quem} | {" ".join(n.split()[:2]) for _, n in quem if len(n.split()) >= 3}
    return {n.encode("latin1", "ignore") for n in nomes} | {n.encode() for n in nomes}


def _avisar_parecidos(ano, parecidos, nomes):
    """Viagens sem CPF com o nome parecido com o de alguém da lista, no mês no cargo e no órgão dele, fora de VIAGENS_SEM_CPF:
    não entram. A situação (aviso, sem travar) diz só quem é do governo, o órgão e quantas viagens; o nome da viagem fica só no
    log, porque pode ser o de um servidor que não tem nada com isso. Quem confere lê o log e, se for a mesma pessoa, põe o caso
    em VIAGENS_SEM_CPF."""
    from . import onde
    log("  viagens sem CPF com nome parecido (não entram; conferir e, se for a mesma pessoa, pôr em VIAGENS_SEM_CPF): " + "; ".join(
        f"{nomes.get(id_, id_).title()}: {k} viagem(ns) de \"{n}\" ({o})" for (id_, n, o), k in sorted(parecidos.items())))
    por_orgao = {}
    for (id_, _, o), k in parecidos.items():
        por_orgao[(nomes.get(id_, id_).title(), o)] = por_orgao.get((nomes.get(id_, id_).title(), o), 0) + k
    onde.avisar(f"Viagens de {ano} sem CPF, com o nome parecido com o de alguém do governo, no mês no cargo e no órgão dele (não "
                "entram; o nome da viagem está no log da coleta, para conferir e, se for a mesma pessoa, pôr em "
                "executivo.VIAGENS_SEM_CPF): " + "; ".join(f"{q}, {o}: {k} viagem(ns)" for (q, o), k in sorted(por_orgao.items())))


def com_linha(ano):
    """Os ids com alguma linha (realizada ou não) no arquivo de viagens do ano, ou None se o ano foi lido antes de 12/2026, quando
    isso não era anotado."""
    arq = C / f"viagens_{ano}.json"
    if not arq.exists():
        return None
    d = ler_json(arq)
    return set(d["com_linha"]) if "com_linha" in d else None


def viagens_sem_registro(id_portal, meses_no_cargo):
    """Os anos com mês no cargo em que o arquivo de viagens do Portal não tem nenhuma linha em nome da pessoa: o site diz que o
    Portal não traz viagens em nome dela no ano, em vez de R$ 0 (Lula em 2023, 2024 e 2026, por exemplo)."""
    saida = []
    for ano in sorted({int(m) // 100 for m in meses_no_cargo}):
        com = com_linha(ano)
        if com is not None and str(id_portal) not in com:
            saida.append(str(ano))
    return saida


def _viagens(ano, quem, do_ano=None, pessoas=None):
    """Viagens do ano feitas pelas pessoas em `quem` ({(cpf, nome_normalizado): id}). Soma por pessoa e mês de início.
    A viagem sem CPF casa só pela lista conferida (VIAGENS_SEM_CPF), num mês no cargo (`pessoas`: {id: {"meses", "orgaos"}});
    a de nome parecido fora dela vira aviso (_casar_sem_cpf). Anota também quem tem alguma linha no ano ("com_linha"), para o site não dizer R$ 0 a quem o Portal não
    traz nenhuma viagem.
    Arquivo anual de ~150 MB. Lido de novo (util.dado_velho; até 12/2026, parado no GitHub desde 29/09/2026):
    - o ano corrente (e o anterior até março), a cada 6 dias, e quando muda quem é buscado;
    - o ano anterior, depois de março, a cada 30 dias: de 29/09 a 19/12/2026, as viagens de 2025 ganharam 4 viagens e
      R$ 18.260,32 (7 das 565 linhas de pessoa e mês);
    - o ano antes do anterior, até junho, também a cada 30 dias (a correção de 2025 veio de 9 a 12 meses depois do fim do
      ano; assim, um ano fechado é relido por 18 meses depois do fim);
    - ano fechado antes disso: não, a não ser que falte o arquivo ou alguém com mês no cargo naquele ano (do_ano: as chaves
      "cpf|nome") não esteja entre os buscados quando ele foi lido. As de 2024 não mudaram de 29/09 a 19/12/2026.
    Erro de rede numa releitura: fica o que estava gravado, com aviso na situação."""
    arq = C / f"viagens_{ano}.json"
    hoje = time.localtime()
    atual = ano >= hoje.tm_year - (1 if hoje.tm_mon <= 3 else 0)
    mensal = ano == hoje.tm_year - 1 or (ano == hoje.tm_year - 2 and hoje.tm_mon <= 6)
    chave_quem = sorted(f"{c}|{n}" for c, n in quem)
    if arq.exists():
        dados = ler_json(arq)
        if _bloqueado[0]:
            return dados["linhas"]
        if atual or mensal:
            if not dado_velho(arq, 6 if atual else 30) and dados.get("quem") == chave_quem:
                return dados["linhas"]
        elif set(do_ano or ()) <= set(dados.get("quem") or ()):
            return dados["linhas"]
    try:
        if _bloqueado[0]:
            raise PortalBloqueou(ano)
        z = _baixar_zip(f"viagens/{ano}")
    except NaoPublicado:  # na releitura de um ano já gravado, fica o que estava
        return ler_json(arq)["linhas"] if arq.exists() else []
    except PortalBloqueou:
        _avisar_bloqueio()
        return ler_json(arq)["linhas"] if arq.exists() else []
    except (requests.RequestException, zipfile.BadZipFile) as e:
        if not arq.exists():
            raise
        _releitura_falhou(f"viagens de {ano}", e)
        return ler_json(arq)["linhas"]
    nomes = _chaves_do_filtro(quem)
    cab, linhas = _linhas(z, "_Viagem.csv", lambda l: any(n in l.upper() for n in nomes))
    del z
    i = {normalizar_nome(c): k for k, c in enumerate(cab)}
    soma, achados, pelo_nome, parecidos = {}, set(), {}, {}
    for r in linhas:
        nome = normalizar_nome(r[i["NOME"]])
        id_ = quem.get((r[i["CPF VIAJANTE"]], nome))
        inicio = re.fullmatch(r"\d{2}/(\d{2})/(\d{4})", r[i["PERIODO - DATA DE INICIO"]].strip())
        if not id_ and pessoas and inicio and not re.sub(r"\D", "", r[i["CPF VIAJANTE"]]):
            orgaos_v = [r[k] for c, k in i.items() if c in ("NOME ORGAO SOLICITANTE", "NOME DO ORGAO SOLICITANTE", "NOME DO ORGAO SUPERIOR")]
            am = int(inicio.group(2)) * 100 + int(inicio.group(1))
            id_ = _da_lista_sem_cpf(nome, am, orgaos_v, quem, pessoas)
            if id_:
                pelo_nome[nome] = pelo_nome.get(nome, 0) + 1
            else:
                cand = _casar_sem_cpf(nome, am, orgaos_v, quem, pessoas)
                if cand:
                    k = (cand, nome, orgaos_v[0] if orgaos_v else "")
                    parecidos[k] = parecidos.get(k, 0) + 1
        if id_:
            achados.add(id_)
        if not id_ or normalizar_nome(r[i["SITUACAO"]]) != "REALIZADA":
            continue
        d, m, a = r[i["PERIODO - DATA DE INICIO"]].split("/")
        s = soma.setdefault((id_, int(a), int(m)), {"viagens": 0, "diarias": 0.0, "passagens": 0.0, "outros": 0.0, "devolucao": 0.0})
        s["viagens"] += 1
        s["diarias"] += numero_br(r[i["VALOR DIARIAS"]]) or 0.0
        s["passagens"] += numero_br(r[i["VALOR PASSAGENS"]]) or 0.0
        s["outros"] += numero_br(r[i["VALOR OUTROS GASTOS"]]) or 0.0
        s["devolucao"] += numero_br(r[i["VALOR DEVOLUCAO"]]) or 0.0
    saida = [{"id": k[0], "ano": k[1], "mes": k[2], **{c: round(v, 2) if isinstance(v, float) else v for c, v in s.items()}}
             for k, s in sorted(soma.items())]
    if pelo_nome:
        log(f"  viagens de {ano} sem CPF, casadas pela lista conferida (VIAGENS_SEM_CPF): "
            + ", ".join(f"{n} ({k})" for n, k in sorted(pelo_nome.items())))
    if parecidos:
        _avisar_parecidos(ano, parecidos, {id_: n for (_, n), id_ in quem.items()})
    if not gravar_json(arq, {"quem": chave_quem, "linhas": saida, "com_linha": sorted(achados)}, compacto=False, indent=1):  # vai para o Git
        return ler_json(arq)["linhas"]
    return saida


# ---------------------------------------------------------------- principal
def _info_viagens(pessoas, cargos, ultimo):
    """Para casar a viagem sem CPF: os meses no cargo de cada um (e, para quem segue no cargo no último mês publicado, os meses
    depois dele, que o Portal ainda não publicou) e os nomes dos órgãos do cargo no SIAPE."""
    hoje = time.localtime()
    depois = [a * 100 + m for a in range(ultimo // 100, hoje.tm_year + 1) for m in range(1, 13)
              if ultimo < a * 100 + m <= hoje.tm_year * 100 + hoje.tm_mon]
    orgaos = {}
    for c in cargos:
        orgaos.setdefault(c["id_portal"], set()).add(normalizar_nome(c.get("orgao")))
    return {id_: {"meses": set(p["meses"]) | (set(depois) if ultimo in p["meses"] else set()), "orgaos": orgaos.get(id_, set())}
            for id_, p in pessoas.items()}


def _avisar_sem_viagem(pessoas, anos):
    """Quem tem 6 meses ou mais no cargo num ano e nenhuma linha no arquivo de viagens desse ano: aviso na situação, sem travar
    (o site diz que o Portal não traz viagens em nome dele no ano)."""
    from . import onde
    sem = []
    for ano in anos:
        com = com_linha(ano)
        if com is None:
            continue
        for id_, p in sorted(pessoas.items(), key=lambda x: x[1]["nome"]):
            n = sum(1 for m in p["meses"] if m // 100 == ano)
            if n >= 6 and str(id_) not in com:
                sem.append(f"{p['nome'].title()} em {ano} ({n} meses no cargo)")
    if sem:
        log("  viagens: nenhuma linha no Portal para " + "; ".join(sem))
        onde.avisar("Viagens: o arquivo do Portal da Transparência não traz nenhuma viagem em nome de " + "; ".join(sem)
                    + ". O site diz isso no ano, em vez de R$ 0.")


def coletar():
    C.mkdir(parents=True, exist_ok=True)
    log("Executivo: presidente, vice e ministros (Portal da Transparência)")
    meses, pessoas = [], {}
    for ano, mes in meses_do_executivo():
        d = _mes(ano, mes)
        if not d:
            log(f"  {mes:02d}/{ano}: ainda não publicado")
            continue
        meses.append(d)
        for id_, p in d["pessoas"].items():
            pessoas.setdefault(id_, {"id": id_, "nome": p["nome"], "cpf": p["cpf"], "meses": []})["meses"].append(ano * 100 + mes)
    if not meses:
        raise RuntimeError("Nenhum mês do Portal da Transparência disponível")
    ultimo = max(d["ano"] * 100 + d["mes"] for d in meses)
    log(f"  {len(meses)} meses, até {ultimo % 100:02d}/{ultimo // 100}; {len(pessoas)} pessoas")

    cargos, rem, jet = [], [], []
    for d in meses:
        for id_, p in d["pessoas"].items():
            for c in p["cargos"]:
                cargos.append({"id_portal": id_, "ano": d["ano"], "mes": d["mes"], **c})
            if p.get("remuneracao"):
                rem.append({"id_portal": id_, "ano": d["ano"], "mes": d["mes"], **p["remuneracao"]})
            for j in p.get("jetons", []):
                jet.append({"id_portal": id_, "ano": d["ano"], "mes": d["mes"], **j})

    quem = {(p["cpf"], normalizar_nome(p["nome"])): id_ for id_, p in pessoas.items()}
    info = _info_viagens(pessoas, cargos, ultimo)
    via = []
    anos = sorted({a for a, _ in meses_do_executivo()})
    for ano in anos:
        do_ano = {f"{p['cpf']}|{normalizar_nome(p['nome'])}" for p in pessoas.values() if any(m // 100 == ano for m in p["meses"])}
        via += _viagens(ano, quem, do_ano, info)
    _avisar_sem_viagem(pessoas, anos)
    for p in pessoas.values():
        p["em_exercicio"] = ultimo in p["meses"]
        p["ultimo_mes_publicado"] = ultimo

    salvar_json(BRUTOS / "executivo_pessoas.json", sorted(pessoas.values(), key=lambda p: p["nome"]))
    pd.DataFrame(cargos).to_csv(BRUTOS / "executivo_cargos.csv", index=False)
    pd.DataFrame(rem).to_csv(BRUTOS / "executivo_remuneracao.csv", index=False)
    pd.DataFrame(jet, columns=["id_portal", "ano", "mes", "empresa", "valor"]).to_csv(BRUTOS / "executivo_jetons.csv", index=False)
    pd.DataFrame(via, columns=["id", "ano", "mes", "viagens", "diarias", "passagens", "outros", "devolucao"]) \
        .rename(columns={"id": "id_portal"}).to_csv(BRUTOS / "executivo_viagens.csv", index=False)
    log(f"Executivo: {len(rem)} meses de salário, {len(jet)} jetons, {len(via)} meses com viagens")
