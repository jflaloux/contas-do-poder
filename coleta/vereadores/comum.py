"""Parte comum dos robôs de vereador por vereador (uma cidade por arquivo nesta pasta).

Cada cidade entrega as mesmas tabelas (pandas) para `montar()`, que devolve os registros do site no mesmo
formato dos deputados: contracheque, mês a mês, detalhe da verba, equipe. `escrever()` junta todas as cidades
em site/dados/camaras.json.

Tabelas de entrada (só `ver` e `mandatos` são obrigatórias):
- ver:       codigo, nome, nome_civil, partido, genero (M/F), eleito ("eleito"/"suplente"/""), pagina
- mandatos:  codigo, inicio (AAAA-MM-DD), fim (AAAA-MM-DD ou vazio) e, se houver, gabinete — períodos no cargo
- ganha:     ano, mes, codigo, categoria (salario, decimo_terceiro, auxilios, outros_rendimentos, pagamento_unico...), valor
             — quando a Câmara publica a folha dos vereadores. Sem ela, usa o subsídio de cfg["subsidio"]
             proporcional aos dias no cargo.
- despesas:  ano, mes, codigo, tipo (nome curto), fornecedor, cnpj_cpf, valor — a verba do gabinete, nota a nota
             (ou por categoria, com fornecedor vazio)
- verba:     ano, codigo, credito, devolvido — o limite (crédito) do ano e o que sobrou e voltou para a Câmara
- equipe:    ano, mes, codigo, pessoas, custo (vazio se não publicado) — equipe do gabinete mês a mês
- cargos:    codigo, cargo, pessoas — retrato mais recente dos cargos de cada gabinete
"""
import contextlib
import json
import re
from calendar import monthrange
from datetime import date, datetime

import pandas as pd

from ..config import HOJE, RAIZ
from ..util import TempoEsgotado, baixar, gravar_csv, gravar_json_por_parte, gravar_linhas, log, normalizar_nome

FOTOS = RAIZ / "site" / "fotos"
SAIDA = RAIZ / "site" / "dados" / "camaras.json"
CATEGORIA_VERBA = {"verba_gabinete": {"grupo": "custa", "nome": "Verba do gabinete"}}


# ---------------------------------------------------------------- datas
def hoje_iso():
    return HOJE.isoformat()


def ultimo_mes_fechado():
    return HOJE.year * 100 + HOJE.month - 1 if HOJE.month > 1 else (HOJE.year - 1) * 100 + 12


def meses(inicio, ate):
    """[(ano, mes), ...] de inicio (AAAAMM) até ate (AAAAMM)."""
    a, m = divmod(inicio, 100)
    saida = []
    while a * 100 + m <= ate:
        saida.append((a, m))
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return saida


LISTA_VALE_DIAS = 60  # lista oficial de quem está em exercício: mais velha que isto, não vale (a coleta parou)


def lista_recente(data_iso):
    """A lista oficial lida em `data_iso` (AAAA-MM-DD) ainda vale para dizer quem está no cargo hoje?"""
    from datetime import date
    try:
        return (HOJE - date.fromisoformat(str(data_iso)[:10])).days <= LISTA_VALE_DIAS
    except ValueError:
        return False


def voltou_sem_folha(linhas_m, na_lista, ultimo):
    """Quem a lista oficial põe em exercício hoje e não tem período aberto pela folha (titular que voltou, suplente
    empossado ainda sem pagamento): um período aberto desde o mês seguinte ao último da folha, que não muda nenhum valor
    (os meses contados vão só até o último da folha). Acrescenta em linhas_m e devolve os códigos."""
    abertos = {int(m["codigo"]) for m in linhas_m if not m["fim"]}
    novos = sorted(set(int(c) for c in na_lista) - abertos)
    a, m = divmod(mes_seguinte(int(ultimo)), 100)
    linhas_m += [{"codigo": c, "inicio": f"{a}-{m:02d}-01", "fim": ""} for c in novos]
    return novos


def mes_seguinte(aaaamm):
    a, m = divmod(aaaamm, 100)
    return (a + 1) * 100 + 1 if m == 12 else aaaamm + 1


def periodos_de_meses(meses_ativos, ultimo, aberto=True):
    """Meses (AAAAMM) em que a pessoa estava no cargo -> períodos [(inicio, fim)] em texto AAAA-MM-DD.
    Se o último período chega ao `ultimo` mês com dados e `aberto`, fica sem fim (ainda no cargo)."""
    ms = sorted(set(int(x) for x in meses_ativos))
    corridas = []
    for am in ms:
        if corridas and mes_seguinte(corridas[-1][1]) == am:
            corridas[-1][1] = am
        else:
            corridas.append([am, am])
    saida = []
    for de, ate in corridas:
        a1, m1 = divmod(de, 100)
        a2, m2 = divmod(ate, 100)
        fim = "" if (aberto and ate == ultimo) else f"{a2}-{m2:02d}-{monthrange(a2, m2)[1]:02d}"
        saida.append((f"{a1}-{m1:02d}-01", fim))
    return saida


def menos_meses(aaaamm, n):
    a, m = divmod(aaaamm, 100)
    for _ in range(n):
        a, m = (a - 1, 12) if m == 1 else (a, m - 1)
    return a * 100 + m


def dias_no_mes(periodos, ano, mes):
    """Dias no cargo naquele mês, somando os períodos [(inicio, fim ou None), ...] (inclusive nas pontas)."""
    ini_mes, fim_mes = date(ano, mes, 1), date(ano, mes, monthrange(ano, mes)[1])
    total = 0
    for ini, fim in periodos:
        a, b = max(ini, ini_mes), min(fim or date(9999, 1, 1), fim_mes)
        if b >= a:
            total += (b - a).days + 1
    return min(total, monthrange(ano, mes)[1])


def _dia(texto):
    t = str(texto).replace("-", "")
    return date(int(t[:4]), int(t[4:6]), int(t[6:8]))


def ocupacao_minima(periodos, de, ate):
    """No mínimo quantas pessoas estavam no cargo ao mesmo tempo em cada mês de `de` a `ate` (AAAAMM): {AAAAMM: n}.
    `periodos` é {pessoa: [(inicio, fim), ...]}, com as datas em AAAA-MM-DD ou AAAAMMDD e o fim vazio (ou None) para quem
    continua no cargo. Os períodos vêm em meses inteiros, e no mês em que um sai e outro entra os dois aparecem no mês
    todo: quem chegou no mês pode ter entrado no lugar de quem saiu no mês. Por isso a conta é a dos que ficaram o mês todo
    mais o maior entre os que saíram durante o mês, os que chegaram durante o mês e 1, se alguém chegou e saiu no mesmo
    mês (esses podem ter passado um depois do outro). Passar das cadeiras por esta conta quer dizer que não há como caberem
    todos."""
    from datetime import timedelta
    longe = date(9999, 12, 31)
    ps = [[(_dia(i), _dia(f) if f else longe) for i, f in lista] for lista in periodos.values()]
    saida, m = {}, int(de)
    while m <= int(ate):
        a, mm = divmod(m, 100)
        p1, pn = date(a, mm, 1), date(a, mm, monthrange(a, mm)[1])
        antes, depois = p1 - timedelta(days=1), pn + timedelta(days=1)
        todo = saem = chegam = so_no_mes = 0
        for iv in ps:
            if not any(i <= pn and f >= p1 for i, f in iv):
                continue
            ja, fica = any(i <= antes <= f for i, f in iv), any(i <= depois <= f for i, f in iv)
            todo += ja and fica
            saem += ja and not fica
            chegam += fica and not ja
            so_no_mes += not ja and not fica
        saida[m] = todo + max(saem, chegam, min(so_no_mes, 1))
        m = mes_seguinte(m)
    return saida


def ocupacao_por_dia(periodos, de, ate):
    """Como ocupacao_minima, mas dia a dia, para quem tem os dias exatos de cada período (a data de cada afastamento e
    retorno na fonte oficial, meta "oc_por_dia"): {AAAAMM: o maior número de pessoas no cargo num mesmo dia do mês}. No
    dia da troca, quem sai e quem entra contam como um só (a fonte às vezes registra a saída do suplente no dia seguinte
    ao da volta do titular)."""
    from datetime import timedelta
    longe = date(9999, 12, 31)
    ps = [[(_dia(i), _dia(f) if f else longe) for i, f in lista] for lista in periodos.values()]
    saida, m = {}, int(de)
    while m <= int(ate):
        a, mm = divmod(m, 100)
        d, pn, maior = date(a, mm, 1), date(a, mm, monthrange(a, mm)[1]), 0
        while d <= pn:
            no_dia = entram = saem = 0
            for iv in ps:
                hoje = [(i, f) for i, f in iv if i <= d <= f]
                if hoje:
                    no_dia += 1
                    entram += any(i == d for i, _ in hoje) and not any(i <= d - timedelta(days=1) <= f for i, f in iv)
                    saem += any(f == d for _, f in hoje) and not any(i <= d + timedelta(days=1) <= f for i, f in iv)
            maior = max(maior, no_dia - min(entram, saem))
            d += timedelta(days=1)
        saida[m] = maior
        m = mes_seguinte(m)
    return saida


# ---------------------------------------------------------------- textos
_MINUSCULAS = {"da", "de", "do", "das", "dos", "e"}
_SIGLAS = {"ltda": "Ltda", "me": "ME", "epp": "EPP", "s/a": "S/A", "sa": "S/A", "s.a.": "S.A.", "eireli": "Eireli", "mei": "MEI"}


def titulo(nome):
    return " ".join(w.lower() if w.lower() in _MINUSCULAS and i else w.capitalize() for i, w in enumerate((nome or "").lower().split()))


# CPF solto num texto: o MEI tem como razão social "NOME 12345678901" (ou "NOME -12345678901", "NOME/123.456.789-01",
# "2/12345678901", "123456789/01"), e algumas fontes põem o CPF no nome do fornecedor, no histórico do pagamento ou no
# número do documento. O número sai (regra do projeto: CPF de pessoa física, nunca). Antes e depois do número pode haver
# hífen, barra (também depois: "123.456.789-01/2026"), ponto, parêntese ou letra; só não pode haver outro algarismo
# colado (nem ponto ou hífen seguido de algarismo), para não pegar um pedaço de CNPJ. Separado por espaços ou
# tabulações, um ou mais ("123 456 789 01", "123  456  789  01"), só com os dígitos verificadores certos (três ou quatro
# números soltos num texto podem ser outra coisa).
_CPF_NO_TEXTO = re.compile(r"(?<!\d)(?<!\d[.-])(?:\d{3}\.?\d{3}\.?\d{3}[-/]?\d{2}"
                           r"|(?<!\d[ \t])\d{3}[ \t]+\d{3}[ \t]+\d{3}(?:[ \t]*-[ \t]*|[ \t]+)?\d{2}(?![ \t]+\d))(?!\d)(?![.-]\d)")
_COLUNAS_TEXTO = re.compile(r"fornec|benefic|nome|emitente|credor|favorec|objeto|descri|histor|interessad|detalh", re.I)
_COLUNAS_NOME = re.compile(r"fornec|benefic|emitente|credor|favorec|prestador", re.I)
# número do documento (nota, recibo, boleto): aqui sai só o número que é um CPF válido (os dígitos verificadores batem),
# para não apagar números de nota comuns; com o rótulo ("CPF:") junto
_COLUNAS_DOC = re.compile(r"document|^numero$|^num_|^nota$|^nf$|recibo|fatura", re.I)
_ROTULO_CPF = re.compile(r"\bC\.?P\.?F\.?\s*(n[ºo°.]*)?\s*[:.-]?\s*$", re.I)


def cpf_valido(numero):
    d = re.sub(r"\D", "", numero or "")
    if len(d) != 11 or len(set(d)) == 1:
        return False
    for n in (9, 10):
        if (sum(int(d[i]) * (n + 1 - i) for i in range(n)) * 10) % 11 % 10 != int(d[n]):
            return False
    return True


def sem_cpf(texto, so_validos=False):
    """O texto sem nenhum número com cara de CPF (com ou sem pontos). so_validos: só os que têm os dígitos
    verificadores de um CPF (para números de documento, que podem ter 11 algarismos sem ser CPF)."""
    if not isinstance(texto, str) or not _CPF_NO_TEXTO.search(texto):
        return texto

    def trocar(m):
        if (so_validos or re.search(r"[ \t]", m.group(0))) and not cpf_valido(m.group(0)):
            return m.group(0)
        return " "
    partes, fim, tirou = [], 0, False
    for m in _CPF_NO_TEXTO.finditer(texto):
        novo = trocar(m)
        antes = texto[fim:m.start()]
        if novo == " ":
            antes = _ROTULO_CPF.sub("", antes)
            tirou = True
        partes += [antes, novo]
        fim = m.end()
    if not tirou:
        return texto  # nada saiu: o texto fica como veio
    partes.append(texto[fim:])
    return re.sub(r"\s+", " ", "".join(partes)).replace("( )", "").replace("()", "").strip(" -–:/")


@contextlib.contextmanager
def limpeza_de_cpfs(pasta):
    """limpar_cpfs(pasta) no fim da coleta, com erro ou não: o robô que cai ou para no prazo depois de gravar uma parte
    deixa arquivos gravados, e eles também passam pela limpeza. Se a limpeza falhar, o erro dela sobe, com o da coleta
    junto na mensagem. No prazo esgotado, sobe o prazo (ele para a rodada), e a falha da limpeza vai com ele para o registro
    da coleta (onde.registrar a anota como falha da fonte)."""
    try:
        yield
    except TempoEsgotado as erro:
        try:
            limpar_cpfs(pasta)
        except Exception as e:  # noqa: BLE001 - o prazo continua parando a rodada; a falha da limpeza vai para o registro
            erro.falha_da_limpeza = f"a limpeza de CPF em {pasta} falhou ({e!r})"
        raise
    except BaseException as erro:
        try:
            limpar_cpfs(pasta)
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"a limpeza de CPF em {pasta} falhou ({e!r}), depois da falha da coleta ({erro!r})") from e
        raise
    limpar_cpfs(pasta)


# a limpeza troca o texto de células e nunca tira linha. Nomes que só o número separava ficam iguais, e a gravação segura
# contaria menos entidades: com o motivo, ela grava, e um arquivo não para a rodada
MOTIVO_LIMPEZA = "limpeza dos textos: só células, nenhuma linha"


def limpar_cpfs(pasta):
    """Tira o CPF dos textos livres (fornecedor, nome, histórico...) e, quando os dígitos verificadores batem, do número
    do documento, em todos os CSVs de uma pasta de dados. Roda no fim de cada coleta, com erro ou não (limpeza_de_cpfs, em
    coleta/vereadores/__init__.py e coleta/assembleias/__init__.py), e no começo da montagem do site (limpar_pastas).
    Devolve quantas células mudaram. A gravação leva o motivo (MOTIVO_LIMPEZA): dois nomes que ficam iguais não são uma perda. Se
    mesmo assim um arquivo não for gravado, os outros passam pela limpeza, e o erro sobe no fim: o que ficou é o de antes."""
    import csv
    from pathlib import Path
    csv.field_size_limit(10**9)
    total, recusados = 0, []
    for arq in sorted(Path(pasta).glob("*.csv")):
        with open(arq, encoding="utf-8", newline="") as f:
            linhas = list(csv.reader(f))
        if not linhas:
            continue
        cols = [j for j, h in enumerate(linhas[0]) if _COLUNAS_TEXTO.search(h)]
        nomes = [j for j, h in enumerate(linhas[0]) if _COLUNAS_NOME.search(h)]
        docs = [j for j, h in enumerate(linhas[0]) if _COLUNAS_DOC.search(h) and j not in cols]
        cnpj = next((j for j, h in enumerate(linhas[0]) if re.search(r"cnpj", h, re.I)), None)
        mudou = 0
        for linha in linhas[1:]:
            # no número do documento, sai todo número de 11 algarismos com os dígitos verificadores de um CPF, mesmo na
            # nota de uma empresa (privacidade primeiro: o número de uma nota pode bater por acaso e sair junto; decisão
            # do Jean-François, 04/10/2026, README "CPF")
            empresa_na_linha = cnpj is not None and cnpj < len(linha) and len(re.sub(r"\D", "", linha[cnpj])) == 14
            for j in cols + docs:
                if j >= len(linha) or not _CPF_NO_TEXTO.search(linha[j]):
                    continue
                novo = sem_cpf(linha[j], so_validos=j in docs)
                if novo != linha[j]:
                    linha[j] = novo
                    mudou += 1
            # no texto e no documento, o número de 9 a 12 algarismos logo depois do rótulo "CPF" (sem_cpf_com_rotulo)
            for j in cols + docs:
                if j < len(linha) and _ROTULO_NO_TEXTO.search(linha[j]):
                    novo = sem_cpf_com_rotulo(linha[j])
                    if novo != linha[j]:
                        linha[j] = novo
                        mudou += 1
            # no nome do fornecedor, também o começo de um CPF (9 algarismos), o CPF sem o zero da frente (sem_cpf_curto) e o
            # número com um algarismo a mais ou a menos que um CPF (sem_numero_de_cpf)
            for j in nomes:
                if j < len(linha):
                    novo = sem_numero_de_cpf(sem_cpf_curto(linha[j]))
                    if novo != linha[j]:
                        linha[j] = novo
                        mudou += 1
            # documento de pessoa física com um algarismo a mais (o CPF digitado com erro): 12 algarismos em que os 11
            # primeiros ou os 11 últimos formam um CPF válido
            if not empresa_na_linha:
                for j in docs:
                    if j < len(linha):
                        d = re.sub(r"\D", "", linha[j])
                        if len(d) == 12 and re.fullmatch(r"[\d.\-/ ]+", linha[j]) and (cpf_valido(d[:11]) or cpf_valido(d[1:])):
                            linha[j] = ""
                            mudou += 1
        if mudou:
            if gravar_linhas(arq, None, linhas, dicionarios=False, lineterminator="\n", motivo=MOTIVO_LIMPEZA):
                total += mudou
            else:
                recusados.append(arq.name)
    if recusados:
        raise RuntimeError(f"a gravação segura recusou o arquivo já limpo: {', '.join(recusados)}")
    return total


def limpar_pastas(pastas):
    """limpar_cpfs em cada pasta, no começo da montagem do site das capitais e das Assembleias: todo CSV passa pela regra de
    hoje antes de virar página, também o que foi gravado antes dela ou restaurado de outra rodada. Tenta todas as pastas e, se
    alguma falhar, o erro sobe com as pastas e os erros (a montagem não segue com um arquivo que não passou pela limpeza).
    Devolve quantas células mudaram."""
    from pathlib import Path
    total, erros = 0, []
    for pasta in pastas:
        if not Path(pasta).is_dir():
            continue
        try:
            total += limpar_cpfs(pasta)
        except Exception as e:  # noqa: BLE001 - as outras pastas também passam pela limpeza; o erro sobe no fim
            erros.append(f"{Path(pasta).name}: {e!r}")
    if erros:
        raise RuntimeError(f"a limpeza de CPF falhou em {len(erros)} pasta(s): {'; '.join(erros)}")
    if total:
        log(f"Limpeza dos textos nas pastas das capitais ou das Assembleias: {total} células mudadas")
    return total


# Número com cara de CPF num nome, além do CPF escrito certo (sem_cpf) e do começo dele (sem_cpf_curto). O número é lido de
# dois jeitos: só os algarismos ligados por ponto, hífen ou barra; e esses pedaços juntos, separados por espaços. Sai do nome o
# número de 9 ou 10 algarismos (o CPF sem os dígitos verificadores, ou com um algarismo a menos, o zero da frente ou outro,
# que não se confere), o de 11 que é um CPF válido e o de 12 em que, tirando um algarismo, sobra um CPF válido (o CPF com
# um algarismo a mais), a não ser que seja um CNPJ válido sem os zeros da frente; em pedaços, só escrito como um CPF
# (numero_de_cpf). O CNPJ, com ou sem o zero da frente, escrito de qualquer jeito, fica, como todo número com outra quantidade
# de algarismos.
_NUMERO_PONTUADO = re.compile(r"(?<![\d.\-/])\d+(?:[.\-/]\d+)*(?![\d])(?![.\-/]\d)")
_NUMERO_ESPACADO = re.compile(r"(?<![\d.\-/])(?<![\d.\-/][ \t])\d+(?:[.\-/]\d+)*(?:[ \t]+\d+(?:[.\-/]\d+)*)+(?![\d])(?![.\-/]\d)")


def cnpj_valido(numero):
    """Os algarismos formam um CNPJ válido (com os zeros da frente que faltarem)?"""
    d = re.sub(r"\D", "", numero or "")
    if not 8 <= len(d) <= 14:
        return False
    d = d.zfill(14)
    if len(set(d)) == 1:
        return False
    for n in (12, 13):
        pesos = [(n - 7 - i) if i < n - 8 else (n + 1 - i) for i in range(n)]
        r = sum(int(d[i]) * pesos[i] for i in range(n)) % 11
        if int(d[n]) != (0 if r < 2 else 11 - r):
            return False
    return True


def numero_de_cpf(numero):
    """O número (com ou sem pontuação) tem a cara de um CPF num nome: 9 ou 10 algarismos, 11 que formam um CPF válido, ou 12
    em que, tirando um, sobra um CPF válido e que não são um CNPJ válido. Escrito em pedaços, só no jeito de um CPF: até 5
    pedaços de até 3 algarismos (até 4 no de 12), com a barra só antes do último; uma data ou um número com o ano
    ("12/05/20251", "12345/2025") não é."""
    numero = numero or ""
    grupos = re.findall(r"\d+", numero)
    d = "".join(grupos)
    if len(grupos) > 1:
        separadores = re.findall(r"\D+", numero.strip())
        if (len(grupos) > 5 or max(map(len, grupos)) > (4 if len(d) == 12 else 3)
                or any("/" in x for x in separadores[:-1])):
            return False
    if len(d) in (9, 10):
        return True
    if len(d) == 11:
        return cpf_valido(d)
    if len(d) == 12:
        return not cnpj_valido(d) and any(cpf_valido(d[:i] + d[i + 1:]) for i in range(12))
    return False


def _trechos(texto, tirar):
    """O texto sem os trechos (início, fim), com os espaços e a pontuação que sobram arrumados."""
    partes, fim = [], 0
    for a, b in sorted(tirar):
        if a >= fim:
            partes += [texto[fim:a], " "]
            fim = b
    novo = "".join(partes) + texto[fim:]
    return re.sub(r"\s+", " ", novo).replace("( )", "").replace("()", "").strip(" -–:/")


def _cruza(a, b, trechos):
    return any(a < y and x < b for x, y in trechos)


def _cnpjs(texto):
    """Os trechos que são um CNPJ: 13 ou 14 algarismos que formam um CNPJ válido, escritos de qualquer jeito (também com
    espaço antes dos dígitos verificadores), e a raiz com a filial no formato do CNPJ ("12.345.678/0001"), valha ou não."""
    trechos = [m.span() for p in (_NUMERO_PONTUADO, _NUMERO_ESPACADO) for m in p.finditer(texto)
               if len(re.sub(r"\D", "", m.group(0))) in (13, 14) and cnpj_valido(m.group(0))]
    return trechos + [m.span() for m in _CNPJ_FORMATADO.finditer(texto)]


_CNPJ_FORMATADO = re.compile(r"(?<![\d.])\d{1,2}\.\d{3}\.\d{3}[ \t]?/[ \t]?\d{4}")


def _numeros(texto, aceitar):
    """Os trechos de número que `aceitar(trecho, início)` aceita, fora de um CNPJ: primeiro os pedaços ligados por
    pontuação, depois os separados por espaços (que não cruzem um trecho já aceito)."""
    cnpjs = _cnpjs(texto)
    tirar = [m.span() for m in _NUMERO_PONTUADO.finditer(texto) if not _cruza(*m.span(), cnpjs) and aceitar(m.group(0), m.start())]
    tirar += [m.span() for m in _NUMERO_ESPACADO.finditer(texto)
              if not _cruza(*m.span(), cnpjs + tirar) and aceitar(m.group(0), m.start())]
    return tirar


def sem_numero_de_cpf(texto):
    """O nome sem os números com cara de CPF (numero_de_cpf)."""
    if not isinstance(texto, str) or len(re.sub(r"\D", "", texto)) < 9:
        return texto
    tirar = _numeros(texto, lambda trecho, inicio: numero_de_cpf(trecho))
    return _trechos(texto, tirar) if tirar else texto


# No texto livre e no número do documento: o número de 9 a 12 algarismos (com ou sem pontuação) logo depois do rótulo "CPF"
# sai com o rótulo, confira ou não (o rótulo diz o que ele é); sem o rótulo, fica (fora do nome, um número desses pode ser de
# processo, nota ou protocolo). O CNPJ fica.
_ROTULO_NO_TEXTO = re.compile(r"\bC\.?\s?P\.?\s?F\b", re.I)


def sem_cpf_com_rotulo(texto):
    if not isinstance(texto, str) or not _ROTULO_NO_TEXTO.search(texto):
        return texto
    tirar = _numeros(texto, lambda trecho, inicio: 9 <= len(re.sub(r"\D", "", trecho)) <= 12
                     and _ROTULO_CPF.search(texto[:inicio]) is not None)
    if not tirar:
        return texto
    com_rotulo = [(_ROTULO_CPF.search(texto[:a]).start(), b) for a, b in tirar]
    return _trechos(texto, com_rotulo)


# Número de 9 ou 10 algarismos solto num nome: o começo de um CPF (os 9 primeiros algarismos já dão os 2 últimos) ou o
# CPF sem o zero da frente (10 algarismos). Sai do nome (sem algarismo nem separador de número colado).
_CPF_CURTO = re.compile(r"(?<![\d.\-/])(\d{9,10})(?![\d])(?![.\-/]\d)")


def sem_cpf_curto(texto):
    """O nome sem um número que seja o começo de um CPF (9 algarismos) ou um CPF sem o zero da frente (10 algarismos com
    os dígitos verificadores certos)."""
    if not isinstance(texto, str) or not _CPF_CURTO.search(texto):
        return texto

    def trocar(m):
        n = m.group(1)
        return " " if len(n) == 9 or cpf_valido(n.zfill(11)) else n
    novo = _CPF_CURTO.sub(trocar, texto)
    return re.sub(r"\s+", " ", novo).strip(" -–:/") if novo != texto else texto


# Fornecedor sem CNPJ: só aparece pelo nome no site se o nome é de empresa (LTDA, S/A, posto, hotel, prefeitura...) ou
# traz um CNPJ; senão, "Pessoa física" (regra do projeto: o nome de fornecedor pessoa física não aparece no site).
_EMPRESA = re.compile(
    r"\b(LTDA|LTD|ME|EPP|EIRELI|EIRELE|EIRELLI|S\s?/\s?A|S\.\s?A\.?|S/S|INC|LLC|CORP|CORPORATION|LIMITED|GMBH|PLC|CIA|COMPANHIA|"
    r"COMERCIO|COMERCIAL|COM|SERVICOS?|SERV|POSTOS?|AUTO|AUTOPECAS|HOTEL|HOTEIS|HOTELARIA|HOTELEIROS?|POUSADA|RESTAURANTE|"
    r"CHURRASCARIA|PIZZARIA|LANCHONETE|LANCHES|PADARIA|PANIFICADORA|FARMACIA|DROGARIA|SUPERMERCADOS?|MERCADO|MERCADINHO|"
    r"ATACADO|ATACADAO|DISTRIBUIDORA|DISTRIBUICAO|INDUSTRIA|IND|EMPREENDIMENTOS?|PARTICIPACOES|CONSULTORIA|ASSESSORIA|"
    r"CONTABILIDADE|CONTABIL|ADVOGADOS|ADVOCACIA|SOCIEDADE|ASSOCIACAO|INSTITUTO|FUNDACAO|COOPERATIVA|EDITORA|GRAFICA|"
    r"GRAFICOS|IMPRESSORA|JORNAL|JORNALISTICA|RADIO|RADIODIFUSAO|TV|TELEVISAO|COMUNICACAO|COMUNICACOES|PUBLICIDADE|"
    r"PUBLICIDADES|PROPAGANDA|MARKETING|AGENCIA|TURISMO|VIAGENS|LOCADORA|LOCACOES|LOCACAO|TRANSPORTES?|COMBUSTIVEIS?|"
    r"DERIVADOS|PETROLEO|TELECOM|TELECOMUNICACOES|TELEFONICA|BANCO|CORREIOS|EMPRESA|EMPRESARIAL|GRUPO|CLINICA|LABORATORIO|"
    r"IMOBILIARIA|IMOBILIARIOS|IMOVEIS|CONDOMINIO|EDIFICIO|SHOPPING|PREFEITURA|SECRETARIA|ASSEMBLEIA|GOVERNO|MUNICIPIO|"
    r"UNIVERSIDADE|FACULDADE|ESCOLA|COLEGIO|IGREJA|SINDICATO|FEDERACAO|CONFEDERACAO|CONSELHO|ENERGIA|ENERGISA|SANEAMENTO|"
    r"SAAE|ESGOTO|SOFTWARE|SYSTEMS|TECNOLOGIA|TECHNOLOGY|TECHNOLOGIES|INFORMATICA|SOLUCOES|PRODUCOES|PRODUTORA|EVENTOS|"
    r"FILMES|DIGITAL|MIDIA|MIDIAS|INTERNET|PROVEDOR|LOJAS?|MAGAZINE|CALCADOS|CONFECCOES|MOVEIS|MATERIAIS|CONSTRUCOES|"
    r"CONSTRUTORA|ENGENHARIA|GESTAO|NEGOCIOS|IMPORTADORA|ALIMENTOS|BEBIDAS|PAPELARIA|LIVRARIA|OTICA|ESTACIONAMENTOS?|"
    r"OFICINA|MECANICA|PNEUS|VEICULOS|AUTOMOVEIS|REPRESENTACOES|MAQUINAS|EQUIPAMENTOS|MONITORAMENTO|NOTICIAS|"
    r"CAMARA MUNICIPAL|ADOBE|GOOGLE|FACEBOOK|MICROSOFT|AMAZON|APPLE|ZOOM|STREAMYARD|TRELLO|FLICKR|HOSTINGER|STARLINK|UBER|"
    r"IFOOD|LATAM|GOL|AZUL|CLARO|VIVO|TIM|[A-Z]+NET|LIMITADA|CASAN|CELESC|SAMAE|SEMASA|COND|EDIF|CENTER|BUSINESS|COMPUTADORES|"
    r"CARTUCHOS|IMPRESSORAS|COPIA|FUNDACION|PROGRAM|ADMINISTRADORA|INVESTIMENTOS?|CANVA|CAPCUT|DROPBOX|SLACK|PEDAGIO|REVISTA|"
    r"TABELIAO|CARTORIO|RECICLADOS)\b|&|\.COM\b|LTDA\b|S\s?/\s?A\b|EIRELI|CONSULTORIA|COMUNICACAO|TECNOLOGIA")


# um CNPJ no meio do nome: escrito com pontos e barra ("10.528.028/0001 50") ou 12 a 15 algarismos seguidos (Alero)
_CNPJ_NO_NOME = re.compile(r"(?<!\d)(\d{2}\.\d{3}\.\d{3}\s?/\s?\d{4}|\d{12,15})(?!\d)")


def parece_empresa(nome):
    """O nome é de empresa (ou de órgão público), pelas palavras ou por um CNPJ no meio?"""
    n = normalizar_nome(sem_numero_de_cpf(nome or ""))
    # "SA" no fim, sem "de" antes ("Habiteto SA", e não "Maria de Sá"), é sociedade anônima
    return bool(_EMPRESA.search(n) or _CNPJ_NO_NOME.search(n) or re.search(r"(?<!\bDE)(?<!\bDA)(?<!\bDO)\s+SA\.?$", n))


def fornecedor_pf(doc, nome):
    """True se o fornecedor é pessoa física (o site mostra "Pessoa física", não o nome):
    - o documento é um CPF: a marca "PF" de mascarar, o CPF mascarado de antes ("***...") ou 11 algarismos;
    - com CNPJ (12 a 15 algarismos: há fonte que perde o zero da frente ou junta um algarismo), não;
    - sem documento: pessoa física, a não ser que o nome seja de empresa (parece_empresa)."""
    c = str(doc or "").strip()
    d = re.sub(r"\D", "", c)
    if c.upper() == "PF" or c.startswith("***") or len(d) == 11 or ("*" in c and len(d) < 12):
        return True
    if len(d) >= 12 or "/" in c:
        return False
    return not parece_empresa(nome)


def empresa(nome):
    nome = re.sub(r"\s+", " ", sem_numero_de_cpf(sem_cpf_curto(sem_cpf(nome or "")))).strip(" .-")
    return " ".join(_SIGLAS.get(w.lower(), w.lower() if w.lower() in _MINUSCULAS and i else w.capitalize())
                    for i, w in enumerate(nome.split())) or "Sem nome"


PF = "PF"  # marca de fornecedor pessoa física no lugar do documento (sem nenhum algarismo do CPF)


def mascarar(doc):
    """Só o CNPJ (empresa) é guardado, como está; o CPF de quem é pessoa física não é guardado, nem mascarado (regra do
    projeto): no lugar dele fica a marca "PF" (para o site mostrar "Pessoa física" e não o nome). Um CPF que já chega
    mascarado da fonte também vira "PF", e num campo composto ("CPF: ... NF 1") só fica o CNPJ, se houver. Sem documento: ""."""
    t = (doc or "").strip()
    d = re.sub(r"\D", "", t)
    if len(d) == 11 or ("*" in t and len(d) != 14) or len(d) in (6, 7, 8, 9):
        return PF
    if _CPF_NO_TEXTO.search(t) or (re.search(r"\bC\.?P\.?F\b", t, re.I) and "CNPJ" not in t.upper()):
        resto = sem_cpf(t)
        return resto if len(re.sub(r"\D", "", resto)) == 14 else PF
    return t


# Nomes curtos dos tipos de gasto, iguais em todas as cidades (a ordem importa: o primeiro que bater vale)
_TIPOS = [
    (r"CONTE[UÚ]DO DIGITAL|REDES SOCIAIS|M[IÍ]DIAS? SOCIA|IMPULSION", "Conteúdo para internet e redes sociais"),
    (r"GR[AÁ]FIC|DIAGRAMA|IMPRESS", "Material gráfico (arte e impressão)"),
    (r"DIVULG|PUBLICIDADE|PROPAGANDA|MARKETING", "Divulgação do mandato"),
    (r"CONTRATA[CÇ][AÃ]O DE PESSOA JUR|SERVI[CÇ]OS? DE TERCEIROS|PRESTA[CÇ][AÃ]O DE SERVI", "Serviços contratados de empresas"),
    (r"CONSULT|ASSESS|PESQUISA|ADVOCACIA|ADVOGAD|SERVI[CÇ]OS? JUR[IÍ]DIC|CONT[AÁ]B", "Consultorias e assessorias"),
    (r"VE[IÍ]CULO|ONIX|LOCA[CÇ][AÃ]O DE (AUTO|CARRO)", "Aluguel de carros"),
    (r"COMBUST|GASOLINA|[OÓ]LEO DIESEL|ABASTEC", "Combustível"),
    (r"M[OÓ]VEIS|EQUIPAMENTO|INFORM[AÁ]TICA|COMPUTADOR", "Aluguel de móveis e equipamentos"),
    (r"\bSITE\b|HOSPEDAGEM DE SITE|SOFTWARE|SISTEMA", "Site e sistemas"),
    (r"MATERIA(L|IS) DE ESCRIT|MATERIAL DE CONSUMO|EXPEDIENTE|CONSUMO", "Material de escritório"),
    (r"IM[OÓ]VEL|ALUGUEL|ESCRIT[OÓ]RIO|CONDOM[IÍ]NIO|[AÁ]GUA|ENERGIA", "Escritório (aluguel e contas)"),
    (r"CORREIO|POSTA", "Correios"),
    (r"REPROGRAFIA|XEROX|C[OÓ]PIA", "Cópias e encadernação"),
    (r"EVENTO|SEMIN|CONGRESS|CURSO|APERFEI|CAPACITA", "Eventos, cursos e seminários"),
    (r"TELEFON|INTERNET|CELULAR|COMUNICA", "Telefone e internet"),
    (r"JORNA|REVISTA|LIVRO|ASSINATURA|PUBLICA[CÇ][OÕ]ES", "Assinaturas e livros"),
    (r"PASSAGE|A[EÉ]RE", "Passagens"),
    (r"HOSPEDAGEM|HOTEL|DI[AÁ]RIA", "Hospedagem e diárias"),
    (r"ALIMENTA|REFEI|LANCHE", "Alimentação"),
    (r"SEGURAN", "Segurança"),
    (r"ESTACIONAMENTO|APLICATIVO|LIMPEZA DE VE|T[AÁ]XI|PED[AÁ]GIO|LOCOMO", "Aplicativo, táxi e estacionamento"),
]


def tipo_curto(despesa):
    for padrao, nome in _TIPOS:
        if re.search(padrao, despesa or "", re.I):
            return nome
    t = re.sub(r"\s*-\s*Inciso.*$", "", despesa or "", flags=re.I).strip()
    return (t[:1].upper() + t[1:].lower()) if t else "Outros"


# ---------------------------------------------------------------- TSE (nome de urna, nome completo, partido e gênero)
TSE = "https://cdn.tse.jus.br/estatistica/sead/odsele/consulta_cand/consulta_cand_2024.zip"


def copia_candidatos_tse(municipio):
    """A cópia, no Git, do que candidatos_tse leu do arquivo do TSE para a cidade (dados/municipios/<cidade>/
    candidatos_tse_2024.csv; só número do candidato, nomes, partido, gênero e situação, sem CPF): sem o zip no cache e
    sem o TSE (403 ao GitHub desde 22/12/2026), a capital monta com ela, em vez de ficar sem montar."""
    from ..config import DADOS
    pasta = re.sub(r"[^a-z0-9]+", "_", normalizar_nome(municipio).lower()).strip("_")
    return DADOS / "municipios" / pasta / "candidatos_tse_2024.csv"


# ---------------------------------------------------------------- quem a lista da Câmara já mostrou
LISTA_VISTA = "lista_vista.csv"
COLS_VISTA = ["chave", "nome", "nome_completo", "partido"]


def juntar_lista_vista(antes, df, chave):
    """A lista vista até agora (antes) com a lista de hoje (df): quem está na de hoje fica com o que ela mostra; quem saiu
    fica com o último nome e o último partido que a lista mostrou. Só linhas com partido ("-" não é partido)."""
    novo = pd.DataFrame({"chave": df[chave].astype(str), "nome": df["nome"].astype(str),
                         "nome_completo": df["nome_completo"].astype(str) if "nome_completo" in df else "",
                         "partido": df["partido"].fillna("").astype(str).str.strip()}, columns=COLS_VISTA)
    novo = novo[~novo.partido.isin(["", "-", "—"]) & (novo.chave != "")].drop_duplicates("chave", keep="last")
    antes = (antes if antes is not None else pd.DataFrame(columns=COLS_VISTA)).reindex(columns=COLS_VISTA).fillna("").astype(str)
    out = pd.concat([antes[~antes.chave.isin(set(novo.chave))], novo], ignore_index=True)
    return out.sort_values("chave", kind="stable").reset_index(drop=True)


def guardar_lista_vista(pasta, df, chave):
    """Grava lista_vista.csv da Câmara (pasta), antes da lista de hoje (site_vereadores.csv), que só tem quem está nela hoje.
    Serve só para o partido de quem saiu da lista (o último que ela mostrou, antes do partido da eleição de 2024); nunca
    para o "no cargo", a foto ou a página."""
    arq = pasta / LISTA_VISTA
    antes = pd.read_csv(arq, dtype=str).fillna("") if arq.exists() else None
    out = juntar_lista_vista(antes, df, chave)
    if antes is not None and out.equals(antes.reindex(columns=COLS_VISTA).sort_values("chave", kind="stable").reset_index(drop=True)):
        return True
    return gravar_csv(out, arq)


def vistos_fora_da_lista(pasta, site, chave):
    """Quem a lista da Câmara já mostrou e não mostra hoje (lista_vista.csv), com o último nome e o último partido."""
    arq = pasta / LISTA_VISTA
    if not arq.exists():
        return pd.DataFrame(columns=COLS_VISTA)
    v = pd.read_csv(arq, dtype=str).fillna("")
    hoje = set(site[chave].astype(str)) if chave in site else set()
    return v[~v.chave.isin(hoje)].reset_index(drop=True)


def _fonte_da_capital(municipio):
    """A fonte da situação ("vereadores/<módulo>") da capital com esse nome, ou None."""
    from . import CIDADES
    from ..onde import chave
    alvo = normalizar_nome(municipio)
    return next((chave("vereadores", m) for m in CIDADES if normalizar_nome(m.CFG["n"]) == alvo), None)


def candidatos_tse(uf, municipio):
    """Eleitos e suplentes a vereador em 2024 numa cidade: sq (número do candidato no TSE), nome_urna, nome, partido,
    genero (M/F), situacao. Do zip do TSE no cache (a cópia que passou dos 60 dias serve, se o TSE não responder:
    util.arquivo_eleitoral); sem zip nenhum, ou com um zip que não se lê, da cópia no Git (copia_candidatos_tse). O zip
    inteiro (util.zip_inteiro) que não se lê, por mudança no arquivo do TSE ou erro nosso, também põe a falha na situação
    da cidade (util.anotar_leitura)."""
    import csv
    import io
    import zipfile
    from ..config import CACHE
    from ..util import ArquivoIndisponivel, anotar_leitura, arquivo_eleitoral, gravar_csv, zip_inteiro
    zipado = CACHE / "municipios" / "consulta_cand_2024.zip"  # o mesmo arquivo do robô das câmaras (municipios.py)
    copia = copia_candidatos_tse(municipio)
    try:
        arquivo_eleitoral(TSE, zipado, 60, "Vereadores: arquivo de candidatos do TSE (~80 MB)")
    except ArquivoIndisponivel as e:
        if not copia.exists():
            raise
        log(f"  {municipio}: {e}; ficam os candidatos da cópia em {copia.parent.name}/{copia.name}")
        return _ler_candidatos(copia)
    alvo = normalizar_nome(municipio)
    linhas = []
    try:
        with zipfile.ZipFile(zipado) as z, z.open(f"consulta_cand_2024_{uf}.csv") as f:
            for l in csv.DictReader(io.TextIOWrapper(f, encoding="latin1"), delimiter=";"):
                if l["CD_CARGO"] == "13" and normalizar_nome(l["NM_UE"]) == alvo and l["DS_SIT_TOT_TURNO"] in ("ELEITO POR QP", "ELEITO POR MÉDIA", "SUPLENTE"):
                    linhas.append({"sq": int(l["SQ_CANDIDATO"]), "nome_urna": l["NM_URNA_CANDIDATO"].strip(), "nome": l["NM_CANDIDATO"].strip(), "partido": l["SG_PARTIDO"],
                                   "genero": l["DS_GENERO"][:1], "situacao": "suplente" if l["DS_SIT_TOT_TURNO"] == "SUPLENTE" else "eleito"})
    except TempoEsgotado:
        raise
    except Exception as e:  # noqa: BLE001 — separado abaixo: zip estragado ou zip inteiro que não se leu
        if not copia.exists():
            raise
        if not zip_inteiro(zipado):
            # estragado no meio (BadZipFile, zlib.error, EOFError, e às vezes AttributeError ou ValueError antes do CRC)
            log(f"  {municipio}: o arquivo do TSE no cache está estragado ({type(e).__name__}: {e}); ficam os candidatos da "
                f"cópia em {copia.parent.name}/{copia.name}")
        else:
            # zip inteiro: mudança no arquivo do TSE (coluna, nome do arquivo da UF) ou erro nosso. A cópia tem o mesmo
            # conteúdo (o arquivo de 2024 não muda) e a falha vai para a situação da cidade (util.anotar_leitura), em vez de
            # a cidade ficar sem montar: com um cabeçalho mudado, as 18 capitais cairiam juntas e a rodada pararia
            erro = f"o arquivo de candidaturas do TSE está inteiro, mas não se leu ({type(e).__name__}: {e})"
            log(f"  ERRO {municipio}: {erro}; ficam os candidatos da cópia em {copia.parent.name}/{copia.name}, e a falha vai "
                "para a situação")
            anotar_leitura(copia, erro, _fonte_da_capital(municipio))
        return _ler_candidatos(copia)
    anotar_leitura(copia, fonte=_fonte_da_capital(municipio))
    df = pd.DataFrame(linhas)
    if len(df) and copia.parent.exists():
        texto = df.to_csv(index=False)
        if not copia.exists() or copia.read_text(encoding="utf-8") != texto:
            gravar_csv(df, copia)
    return df


def _ler_candidatos(copia):
    df = pd.read_csv(copia, dtype=str, keep_default_na=False)
    df["sq"] = df["sq"].astype(int)
    return df


def chave_nome(nome):
    """Para comparar nomes de fontes diferentes: sem acento, sem pontos e sem títulos (Dr., Prof....)."""
    t = normalizar_nome(nome).replace(".", " ").replace("-", " ")
    return " ".join(w for w in t.split() if w not in {"DR", "DRA", "PROF", "PROFA", "PROFESSOR", "PROFESSORA", "VER"})


_PARTICULAS = {"DE", "DA", "DO", "DAS", "DOS", "E"}


def compativel(curto, completo):
    """"FRANCISCO F DA SILVA FILHO" cabe em "FRANCISCO FERREIRA DA SILVA FILHO"? (iniciais, partículas e fim cortado)."""
    a = [w for w in normalizar_nome(curto).replace(".", " ").split() if w not in _PARTICULAS]
    b = [w for w in normalizar_nome(completo).replace(".", " ").split() if w not in _PARTICULAS]
    if not a or not b or a[0] != b[0]:
        return False
    j = 0
    for i, w in enumerate(a):
        ultimo = i == len(a) - 1
        while j < len(b) and not (b[j] == w or (len(w) == 1 and b[j][0] == w) or (ultimo and len(w) >= 3 and b[j].startswith(w))):
            j += 1
        if j == len(b):
            return False
        j += 1
    return True


def _limpo(nome):
    t = chave_nome(re.sub(r"\(\s*SUPLENTE\s*\)", " ", str(nome or ""), flags=re.I))
    return " ".join({"JR": "JUNIOR"}.get(w, w) for w in t.split())


def semelhanca(a, b):
    """0 a 1: o mesmo nome escrito de outro jeito ("GERMANO HEMANN" x "Germano He-Man", "PP Cell" x "PPCELL",
    "Ronaldo Martins" x "RONALDO MACHADO MARTINS", "ADRIANA PEDROSA ( SUPLENTE )" x "Adriana Pedrosa")."""
    import difflib
    ka, kb = _limpo(a), _limpo(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    if ka.replace(" ", "") == kb.replace(" ", ""):
        return 0.99
    ta, tb = set(ka.split()), set(kb.split())
    if ta <= tb or tb <= ta:
        return 0.95
    if compativel(ka, kb) or compativel(kb, ka):
        return 0.93
    return difflib.SequenceMatcher(None, ka, kb).ratio()


def achar_parecido(nome, opcoes, minimo=0.86):
    """opcoes: [(nome, código)]. O código do nome mais parecido, se for bem parecido e sem empate com outro código."""
    notas = {}
    for n, cod in opcoes:
        if n:
            notas[cod] = max(notas.get(cod, 0.0), semelhanca(nome, n))
    if not notas:
        return None
    ordem = sorted(notas.items(), key=lambda x: -x[1])
    if ordem[0][1] < minimo or (len(ordem) > 1 and ordem[1][1] >= ordem[0][1] - 0.02):
        return None
    return ordem[0][0]


def achar_no_tse(nome, tse):
    """Linha do TSE para um nome parlamentar (pelo nome de urna; senão, pelas palavras do nome)."""
    if tse is None or not len(tse):
        return None
    k = chave_nome(nome)
    exato = tse[tse.nome_urna.map(chave_nome) == k]
    if len(exato):
        return exato.sort_values("situacao").iloc[0]
    palavras = set(k.split())
    achados = tse[[palavras <= set(chave_nome(f"{u} {n}").split()) for u, n in zip(tse.nome_urna, tse.nome)]]
    eleitos = achados[achados.situacao == "eleito"]
    if len(eleitos) == 1:
        return eleitos.iloc[0]
    return achados.iloc[0] if len(achados) == 1 else None


# ---------------------------------------------------------------- fotos
def fotos(cod, lista, credito_pagina=None):
    """lista: [(codigo, url da foto)]. Salva site/fotos/ver-{cod}-{codigo}.webp (240×320), só as que faltam."""
    from ..fotos import _ajustar
    FOTOS.mkdir(parents=True, exist_ok=True)
    novas = 0
    for codigo, url in lista:
        destino = FOTOS / f"ver-{cod}-{codigo}.webp"
        if destino.exists() or not url:
            continue
        try:
            destino.write_bytes(_ajustar(baixar(url, timeout=60).content))
            novas += 1
        except TempoEsgotado:
            raise
        except Exception as e:  # noqa: BLE001 — sem foto, o site mostra as iniciais
            log(f"  foto do vereador {codigo}: {e}")
    return novas


# ---------------------------------------------------------------- montagem
class Tipos:
    """Lista única de nomes (tipos de gasto e fornecedores) para todas as cidades; o site guarda só o índice."""
    def __init__(self):
        self.lista, self.idx = [], {}

    def __call__(self, nome):
        if nome not in self.idx:
            self.idx[nome] = len(self.lista)
            self.lista.append(nome)
        return self.idx[nome]


# (nome próprio: o _SIGLAS lá de cima é das empresas, e um nome igual aqui o sobrescrevia)
_PARTIDOS = {"PC DO B": "PCdoB", "PCDOB": "PCdoB", "UNIAO BRASIL": "UNIÃO", "UNIAO": "UNIÃO", "PODEMOS": "PODE", "REP": "REPUBLICANOS", "PROGRESSISTAS": "PP",
           "PARTIDO DOS TRABALHADORES": "PT", "PARTIDO LIBERAL": "PL", "MOVIMENTO DEMOCRATICO BRASILEIRO": "MDB",
           "PARTIDO SOCIALISTA BRASILEIRO": "PSB", "PARTIDO SOCIAL DEMOCRATICO": "PSD", "PARTIDO VERDE": "PV",
           "REDE SUSTENTABILIDADE": "REDE", "PARTIDO NOVO": "NOVO", "PCDOB": "PCdoB", "PARTIDO COMUNISTA DO BRASIL": "PCdoB",
           "UB": "UNIÃO", "SD": "SOLIDARIEDADE", "SDD": "SOLIDARIEDADE"}


def sigla(partido):
    """Partido como sigla em maiúsculas, igual para todas as cidades ("União Brasil" e "UNIÃO" -> "UNIÃO")."""
    t = re.sub(r"\s+", " ", str(partido or "")).strip()
    if not t or t.lower() in ("nan", "none"):
        return None
    return _PARTIDOS.get(normalizar_nome(t), t.upper())


def _r(v):
    return int(round(float(v)))


def _vazio(colunas):
    return pd.DataFrame(columns=colunas)


def _unicos(lista):
    """lista: [[aaaamm, valor, texto, url, origem], ...] -> {"aj": {"AAAA": [[aaaamm, valor]], "leg": [...]}, "un": lista}.
    origem: "imprensa" (o que explica o pagamento é uma notícia) ou "fonte" (a lei ou a própria folha)."""
    if not lista:
        return {}
    aj = {}
    for am, v, *_ in sorted(lista):
        aj.setdefault(str(int(am) // 100), []).append([int(am), _r(v)])
        aj.setdefault("leg", []).append([int(am), _r(v)])
    return {"aj": aj, "un": [[int(am), round(float(v), 2), texto, url, origem] for am, v, texto, url, origem in sorted(lista)]}


def ultimo_mes_completo(contagem, meses, limite=0.8, janela=6, minimo=3):
    """O último mês em que a verba já está publicada para quase todos: contagem é {AAAAMM: pessoas com verba no mês}, meses
    é a lista de meses da Casa, em ordem. Um mês está completo quando tem pelo menos `limite` (80%) das pessoas que costumam
    ter verba: a mediana dos `janela` meses anteriores com verba ou, se for menor, o mesmo mês do ano anterior (o recesso de
    janeiro e julho, o fim do ano). "Costumam ter" sai dos meses anteriores, e não das cadeiras: uma Casa em que muita gente
    não usa a verba não perde um mês completo. Com menos de `minimo` meses anteriores, basta ter alguém. None sem verba."""
    import statistics
    ultimo, vistos = None, []
    for m in meses:
        n = contagem.get(m, 0)
        ant = [contagem[x] for x in vistos if contagem.get(x, 0) > 0][-janela:]
        if n <= 0:
            ok = False
        elif len(ant) < minimo:
            ok = True
        else:
            ref = statistics.median(ant)
            if contagem.get(m - 100, 0) > 0:
                ref = min(ref, contagem[m - 100])
            ok = n >= limite * ref
        if ok:
            ultimo = m
        vistos.append(m)
    return ultimo


POUCO_USO = 0.6  # verba_incompleta: abaixo disso (mediana de quem usa a verba / cadeiras), a regra dos 80% não vale


def meses_vazios_no_meio(contagem, meses, excecoes=()):
    """Os meses entre o primeiro e o último com verba de alguém em que ninguém tem verba: a fonte não publicou o mês ou o robô
    não o leu (Aleam 09/2026, Alema 07/2026, ALPB 07/2025, Porto Velho 06/2026, em 12/2026). Ficam como verba_sem (fora da
    média, "não publicados" no site), e não R$ 0 para todos. excecoes: os meses em que o zero é da fonte (o cfg
    "verba_vazio_da_fonte", com a prova no módulo da cidade)."""
    com = [m for m in meses if contagem.get(m, 0) > 0]
    if not com:
        return set()
    return {m for m in meses if com[0] < m < com[-1] and not contagem.get(m, 0) and m not in set(excecoes)}


def meses_a_espera(serie, completo, verba_ate, minimo=3):
    """Os meses de uma pessoa, depois do último mês completo da Casa (verba_incompleta) e até verba_ate, em que ela ainda não
    tem verba: a fonte ainda não tem a verba de boa parte da Casa nesses meses. serie: [(AAAAMM, ganha, verba, ...)].
    - Só os meses depois do último em que a pessoa já tem verba: a fonte publica cada gabinete em ordem, e um mês sem verba
      antes de um mês já publicado é R$ 0 da fonte.
    - Quem não usa a verba (nenhuma verba nos seus 6 últimos meses até o completo, com pelo menos `minimo` meses no cargo
      até ele) continua com R$ 0: o deputado que a Ales e a CLDF mostram com R$ 0 todo mês.
    - Quem tem menos de `minimo` meses no cargo até o completo (o suplente ou o deputado que acabou de assumir) não tem
      história para dizer se usa a verba: os meses dele depois do completo ficam à espera como os da Casa (até 12/2026,
      ficavam todos à espera mesmo depois de um mês já publicado)."""
    antes = [x for x in serie if x[0] <= completo]
    if len(antes) >= minimo and not any(abs(x[2]) >= 0.5 for x in antes[-6:]):
        return set()
    ult = max([x[0] for x in serie if abs(x[2]) >= 0.5 and x[0] <= verba_ate] or [0])
    return {x[0] for x in serie if completo < x[0] <= verba_ate and x[0] > ult and abs(x[2]) < 0.5}


def verba_incompleta(cfg, despesas, lista_meses):
    """Os meses do fim em que a Casa ainda não publicou a verba de todos (25/12/2026). Devolve (verba_ate, completo):
    - verba_ate: o último mês com verba de alguém, quando a folha vai além (os meses seguintes não contam na média e o site
      diz "ainda não publicados"). Vale em toda Casa.
    - completo: só onde a verba de cada mês sai aos poucos, gabinete por gabinete (cfg "verba_aos_poucos", com a prova no
      módulo: Alesp, Aleto, ALMS, ALE-RO, Alepe, Alesc e Goiânia, em 12/2026), o último mês com a verba de quase todos
      (ultimo_mes_completo). Entre ele e verba_ate, a pessoa sem verba no mês fica com ele à espera (fora da média, "ve" da
      pessoa, que a checagem das cadeiras não conta; meses_a_espera), e quem já tem verba no mês conta como sempre. Nas
      outras Casas, um mês com menos gente é o que a fonte publicou: em Porto Alegre, 09/2026 (17 de 35 vereadores, no
      período eleitoral) e, no Espírito Santo e no Distrito Federal, os meses de 07 a 10/2026 não cresceram nas rodadas
      seguintes, e em Belo Horizonte, onde metade dos vereadores usa a verba, 12/2025 e 01/2026 tinham 14 e 10.
    Até 12/2026, esses meses contavam como R$ 0 na média (Rio, Sergipe, Manaus, Goiânia, Alesp, Aleto). Não vale onde o cfg já
    diz o último mês (verba_ate), onde não há verba, onde a verba de cada mês vem de outro jeito (verba_pendente, da Alerj) ou
    onde os anos do fim já estão fora (verba_fora, Recife). (None, None) quando nada muda."""
    if cfg.get("verba_ate") or cfg.get("sem_verba") or cfg.get("verba_pendente") or not len(despesas):
        return None, None
    import statistics
    soma = despesas.groupby(["codigo", "aaaamm"]).valor.sum()
    contagem = soma[soma.abs() >= 0.5].groupby(level="aaaamm").size().to_dict()
    meses = [a * 100 + m for a, m in lista_meses]
    com = [m for m, n in contagem.items() if n > 0]
    if not meses or not com:
        return None, None
    ate = meses[-1]
    fora = {str(x) for x in (cfg.get("verba_fora") or [])}
    depois_fora = lambda desde: all(str(m // 100) in fora for m in meses if m > desde)
    com_verba = max(com)
    auto_ate = com_verba if com_verba < ate and not depois_fora(com_verba) else None
    if not cfg.get("verba_aos_poucos"):
        return auto_ate, None
    # Casa em que pouca gente usa a verba (a mediana de quem tem verba por mês abaixo de 60% das cadeiras): um mês com menos
    # gente não quer dizer que a verba ainda não saiu
    vagas = cfg.get("vagas") or 0
    if vagas and statistics.median([contagem[m] for m in com]) < POUCO_USO * vagas:
        return auto_ate, None
    completo = ultimo_mes_completo(contagem, meses)
    if completo is None or completo >= com_verba or depois_fora(completo):
        return auto_ate, None
    return auto_ate, completo


def montar(cfg, tipos, ver, mandatos, ganha=None, despesas=None, verba=None, equipe=None, cargos=None):
    """Devolve (meta da cidade, lista de pessoas)."""
    cod = cfg["cod"]
    ate = cfg["ultimo_mes"]
    lista_meses = meses(cfg["inicio"], ate)
    anos = sorted({a for a, _ in lista_meses})
    ganha = ganha if ganha is not None else _vazio(["ano", "mes", "codigo", "categoria", "valor"])
    despesas = despesas if despesas is not None else _vazio(["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"])
    verba = verba if verba is not None else _vazio(["ano", "codigo", "credito", "devolvido"])
    equipe = equipe if equipe is not None else _vazio(["ano", "mes", "codigo", "pessoas", "custo"])
    cargos = cargos if cargos is not None else _vazio(["codigo", "cargo", "pessoas"])
    for df in (ganha, despesas, equipe):
        if len(df):
            df["aaaamm"] = df.ano.astype(int) * 100 + df.mes.astype(int)
        else:
            df["aaaamm"] = pd.Series(dtype=int)
    despesas = despesas[despesas.aaaamm <= ate]
    ganha = ganha[ganha.aaaamm <= ate]
    equipe = equipe[equipe.aaaamm <= ate]
    subsidio = cfg.get("subsidio") or []
    # verba publicada aos poucos: o último mês com verba de alguém (verba_ate) e o último mês completo, depois do qual quem
    # não tem verba no mês fica com o mês pendente (verba_incompleta)
    auto_ate, completo = verba_incompleta(cfg, despesas, lista_meses)
    if auto_ate:
        cfg = dict(cfg, verba_ate=auto_ate)
    verba_ate = cfg.get("verba_ate") or 999999
    # meses em que a Câmara não publicou a verba (nem no arquivo do mês nem na folha): não contam na média da verba, e o
    # site diz "não publicada" em vez de R$ 0 (Cuiabá: fev e abr/2026)
    verba_sem = {int(x) for x in (cfg.get("verba_sem") or [])}
    # mês do meio sem verba de ninguém: o mesmo, sem precisar estar no cfg (meses_vazios_no_meio)
    if len(despesas) and not cfg.get("sem_verba"):
        _s = despesas.groupby(["codigo", "aaaamm"]).valor.sum()
        _cont = _s[_s.abs() >= 0.5].groupby(level="aaaamm").size().to_dict()
        fora_anos = {str(x) for x in (cfg.get("verba_fora") or [])}
        vazios = {m for m in meses_vazios_no_meio(_cont, [a * 100 + m for a, m in lista_meses],
                                                  {int(x) for x in (cfg.get("verba_vazio_da_fonte") or [])})
                  if str(m // 100) not in fora_anos and m not in verba_sem}
        if vazios:
            log(f"  {cfg['n']}: {', '.join(f'{m % 100:02d}/{m // 100}' for m in sorted(vazios))} sem verba de ninguém, entre meses "
                "com verba: fica como não publicado (fora da média)")
            verba_sem |= vazios
    # ganha_ate: último mês com todas as partes do que vai para o bolso publicadas (no Rio, o vale-alimentação sai depois da
    # folha: em 12/2026, até 08/2026, com a folha até 11/2026). Os meses seguintes não contam na média do que vai para o bolso
    # (o valor fica no total e vai em gf e catsf); até 12/2026, contavam sem o vale (R$ 497 por mês a menos na média de 2026)
    ganha_ate = int(cfg.get("ganha_ate") or 999999)
    # anos em que a verba ficou de fora (verba_fora: Recife em 2026, Maceió em 2025 e 2026): os meses deles não entram no
    # divisor da verba, nem no mandato todo (até 12/2026, a verba de 2025 do Recife era dividida por 23 meses, com os 11 de
    # 2026, não lidos, e o custo total do mandato tinha uns R$ 7.400 por mês a menos para 37 vereadores)
    anos_sem_verba = {str(x) for x in (cfg.get("verba_fora") or [])}
    # verba_pendente ({código: [AAAAMM]}): meses no cargo de uma pessoa em que a verba dela ainda não foi publicada (a Alerj
    # publica o mês de cada gabinete depois da análise da prestação): não contam na média da verba, e vão para o site no
    # campo "va" da pessoa, para ele dizer "não publicada" em vez de R$ 0
    verba_pendente = {int(k): {int(x) for x in v} for k, v in (cfg.get("verba_pendente") or {}).items()}
    # fora_da_media ({código: [AAAAMM]}): mês no cargo com a folha do equivalente a até 2 dias (o suplente que ficou uma sessão,
    # na ALRS): o valor fica no total, mas o mês não conta nas médias por mês do salário e da verba (sai de mg e mc, e o valor
    # vai em gf, cf e catsf, que o site desconta do total antes de dividir)
    fora_da_media = {str(k): {int(x) for x in v} for k, v in (cfg.get("fora_da_media") or {}).items()}
    # verba_aguarda ({código: [AAAAMM]}): mês no cargo em que a fonte ainda não tem a verba da pessoa, quando já tem a dos
    # outros (a Alese paga o ressarcimento de alguns deputados com atraso: em 12/2026, a competência 03/2026 de Marcelo Sobral
    # ainda não tinha saído, e o mês contava como R$ 0). Não conta na média da verba e vai para o site no campo "ve" da
    # pessoa ("ainda não publicados"). Diferente do "va" (Alerj), não entra na checagem das cadeiras da conferência. Mês em
    # que a pessoa já tem verba conta como sempre.
    verba_aguarda = {int(k): {int(x) for x in v} for k, v in (cfg.get("verba_aguarda") or {}).items()}
    # verba_listada ({código: [AAAAMM]}): os meses em que a fonte da verba lista o gabinete da pessoa (a ALRS não lista o de 9
    # titulares). Mês no cargo sem verba e fora da lista, até o último mês da lista (verba_listada_ate), não tem a verba na
    # fonte: fica fora da média da verba e vai para o site no campo "vn" da pessoa, para ele dizer "não publicados" em vez
    # de R$ 0 (até 12/2026, esses meses contavam como R$ 0). Quem não está no dicionário não tem gabinete na lista.
    verba_listada = ({int(k): {int(x) for x in v} for k, v in cfg["verba_listada"].items()}
                     if cfg.get("verba_listada") is not None else None)

    def valor_subsidio(am):
        v = 0
        for de, valor in subsidio:
            if am >= de:
                v = valor
        return v

    info = {int(r.codigo): r for r in ver.itertuples()}
    por_cod = {k: g for k, g in despesas.groupby("codigo")} if len(despesas) else {}
    ganha_cod = {k: g for k, g in ganha.groupby("codigo")} if len(ganha) else {}
    equipe_cod = {k: g for k, g in equipe.groupby("codigo")} if len(equipe) else {}
    verba_cod = {k: g for k, g in verba.groupby("codigo")} if len(verba) else {}
    cargos_cod = {k: [[c, int(n)] for c, n in sorted(zip(g.cargo, g.pessoas), key=lambda x: (-x[1], x[0]))]
                  for k, g in cargos.groupby("codigo")} if len(cargos) else {}
    pessoas = []
    for codigo, g in mandatos.groupby("codigo"):
        codigo = int(codigo)
        r = info.get(codigo)
        if r is None:
            continue
        periodos = sorted((date.fromisoformat(str(i)[:10]), date.fromisoformat(str(f)[:10]) if isinstance(f, str) and f.strip() else None)
                          for i, f in zip(g.inicio, g.fim.fillna("") if "fim" in g else [""] * len(g)))
        # fora_hoje: quem a lista oficial da Casa não mostra em exercício hoje, mas continua recebendo (o titular
        # licenciado): o período segue aberto (o dinheiro continua) e a pessoa não conta como no cargo
        no_cargo = any(f is None or f >= HOJE for _, f in periodos) and codigo not in cfg.get("fora_hoje", ())
        dias_total = sum(dias_no_mes(periodos, a, m) for a, m in lista_meses)
        # manter_pagos: quem a folha pagou fica na lista mesmo com poucos dias no cargo (o titular licenciado desde o começo
        # da legislatura, em Fortaleza), para o que recebeu não sumir do site
        pago = cfg.get("manter_pagos") and codigo in ganha_cod and float(ganha_cod[codigo].valor.abs().sum()) >= 0.5
        if dias_total < cfg.get("min_dias", 15) and not no_cargo and not pago:
            continue  # ficou só uns dias (para uma votação, por exemplo): fica fora da lista
        d = por_cod.get(codigo, _vazio(["aaaamm", "tipo", "fornecedor", "cnpj_cpf", "valor"]))
        gp = ganha_cod.get(codigo)
        eq = equipe_cod.get(codigo)
        serie, cats_mes = [], {}
        for a, m in lista_meses:
            am = a * 100 + m
            dias = dias_no_mes(periodos, a, m)
            if gp is not None:
                gm = gp[gp.aaaamm == am]
                ganha_m = float(gm.valor.sum())
                for c, v in gm.groupby("categoria").valor.sum().items():
                    cats_mes.setdefault(am, {})[c] = float(v)
            else:
                ganha_m = valor_subsidio(am) * dias / monthrange(a, m)[1]
                if ganha_m:
                    cats_mes.setdefault(am, {})["salario"] = ganha_m
            custa_m = float(d[d.aaaamm == am].valor.sum()) if len(d) else 0.0
            e_m, pes_m = 0.0, 0
            if eq is not None:
                em = eq[eq.aaaamm == am]
                e_m = float(pd.to_numeric(em.custo, errors="coerce").fillna(0).sum())
                pes_m = int(pd.to_numeric(em.pessoas, errors="coerce").fillna(0).sum())
            if dias or abs(ganha_m) >= 0.5 or abs(custa_m) >= 0.5 or e_m >= 0.5:
                serie.append((am, ganha_m, custa_m, e_m, pes_m, dias))
        if not serie:
            continue
        espera = set()
        if completo:
            espera = meses_a_espera(serie, completo, verba_ate)

        fora_m = fora_da_media.get(str(codigo), ())
        aguarda = {x[0] for x in serie if x[0] in verba_aguarda.get(codigo, ()) and abs(x[2]) < 0.5} | espera
        fora_g = {x[0] for x in serie if x[0] > ganha_ate} - set(fora_m)
        nao_lida = set()
        if verba_listada is not None:
            listada, fim_lista = verba_listada.get(codigo, set()), int(cfg.get("verba_listada_ate") or ate)
            nao_lida = {x[0] for x in serie if x[5] and abs(x[2]) < 0.5 and x[0] not in listada and x[0] <= fim_lista}

        def bloco(filtro):
            s = [x for x in serie if filtro(x[0])]
            if not s:
                return None
            # ganha_ate não tira meses quando a pessoa ficaria sem nenhum mês na média do período (a posse depois do último vale
            # publicado): os meses entram com o salário achado, sem a parte que falta
            com_g = [x[0] for x in s if abs(x[1]) >= 0.5 and x[0] not in fora_m]
            fora_g_p = set() if com_g and all(am in fora_g for am in com_g) else fora_g
            m = sum(1 for x in s if x[5] or abs(x[1]) >= 0.5)
            mg = sum(1 for x in s if abs(x[1]) >= 0.5 and x[0] not in fora_m and x[0] not in fora_g_p)
            # verba_ate: último mês com a verba publicada (a verba sai depois da folha); os meses seguintes não contam
            mc = sum(1 for x in s if (x[5] or abs(x[2]) >= 0.5) and x[0] <= verba_ate and x[0] not in verba_sem
                     and x[0] not in verba_pendente.get(codigo, ()) and x[0] not in fora_m and x[0] not in aguarda and x[0] not in nao_lida
                     and str(x[0] // 100) not in anos_sem_verba)
            com_eq = [x for x in s if x[3] >= 0.5]
            com_pes = [x for x in s if x[4] > 0]
            cats = {}
            for x in s:
                for c, v in cats_mes.get(x[0], {}).items():
                    cats[c] = cats.get(c, 0.0) + v
            cats["verba_gabinete"] = sum(x[2] for x in s)
            cats["assessores_gabinete"] = sum(x[3] for x in s)
            # os meses fora da média (fora_da_media): o valor fica em g, c e cats (o total), e vai também em gf, cf e catsf,
            # que o site desconta antes de dividir por mg e mc (a média por mês fica só com os meses que contam)
            fora = [x for x in s if x[0] in fora_m]
            catsf = {}
            for x in fora:
                for c_, v in cats_mes.get(x[0], {}).items():
                    catsf[c_] = catsf.get(c_, 0.0) + v
            if fora:
                catsf["verba_gabinete"] = sum(x[2] for x in fora)
            # os meses depois de ganha_ate: só o que vai para o bolso fica fora da média (gf e as categorias dele em catsf)
            so_g = [x for x in s if x[0] in fora_g_p]
            for x in so_g:
                for c_, v in cats_mes.get(x[0], {}).items():
                    catsf[c_] = catsf.get(c_, 0.0) + v
            extra = {"gf": _r(sum(x[1] for x in fora + so_g)), "cf": _r(sum(x[2] for x in fora)),
                     "catsf": {k: _r(v) for k, v in catsf.items() if abs(_r(v)) >= 1}} if fora or so_g else {}
            return {"m": m, "mg": mg, "mc": mc, "me": len(com_eq), "g": _r(sum(x[1] for x in s)), "c": _r(sum(x[2] for x in s)),
                    "e": _r(sum(x[3] for x in s)), "pm": sum(x[4] for x in com_eq if x[4]), "mp": sum(1 for x in com_eq if x[4]),
                    "pu": com_pes[-1][4] if com_pes else 0, "ep": _r(sum(x[3] for x in com_eq if x[4])),
                    "cats": {k: _r(v) for k, v in cats.items() if abs(_r(v)) >= 1}, **extra}

        def detalhe(filtro):
            dd = d[[filtro(x) for x in d.aaaamm]] if len(d) else d
            if not len(dd):
                return None
            ordem = lambda serie: sorted(serie.items(), key=lambda x: (-round(float(x[1]), 2), str(x[0])))  # empate: pelo nome (igual em qualquer computador)
            # só os 8 maiores entram na lista de nomes do arquivo (antes entravam todos, e o arquivo levava nomes que o
            # site não mostra)
            saida = {"verba_gabinete": [[tipos(t), v] for t, v in [(t, _r(v)) for t, v in ordem(dd.groupby("tipo").valor.sum()) if _r(v) > 0][:8]]}
            com_forn = dd[dd.fornecedor.fillna("").astype(str).str.strip() != ""]
            if len(com_forn):
                chave = [re.sub(r"\D", "", str(c)) or f"?{normalizar_nome(f)}" for c, f in zip(com_forn.cnpj_cpf.fillna(""), com_forn.fornecedor)]
                forn = com_forn.assign(chave=chave)
                nomes = {}
                for ch, gg in forn.groupby("chave"):
                    pf = any(fornecedor_pf(c, f) for c, f in zip(gg.cnpj_cpf.fillna(""), gg.fornecedor))
                    nomes[ch] = "Pessoa física" if pf else empresa(gg.fornecedor.mode().iloc[0])
                por_forn = forn.assign(nome=forn.chave.map(nomes)).groupby("nome").valor.sum()
                saida["fornecedores"] = [[tipos(t), v] for t, v in [(t, _r(v)) for t, v in ordem(por_forn) if _r(v) > 0][:8]]
            return saida

        filtros = {str(a): (lambda x, a=a: x // 100 == a) for a in anos}
        filtros["leg"] = lambda x: True
        per, dt = {}, {}
        for k, f in filtros.items():
            b = bloco(f)
            if b:
                per[k] = b
                det = detalhe(f)
                if det:
                    dt[k] = det
        vb = {}
        vg = verba_cod.get(codigo)
        if vg is not None:
            for a, gg in vg.groupby("ano"):
                cred, dev = _r(gg.credito.fillna(0).sum()), _r(gg.devolvido.fillna(0).sum())
                if cred or dev:
                    vb[str(int(a))] = [cred, dev]
        prefixo = cfg.get("id_prefixo", "ver")  # as assembleias usam o mesmo formato, com outro prefixo e outro cargo
        foto = FOTOS / f"{prefixo}-{cod}-{codigo}.webp"
        n_cargos = cargos_cod.get(codigo, [])
        n_eq = sum(n for _, n in n_cargos)
        gab = g.gabinete.dropna().iloc[-1] if "gabinete" in g and g.gabinete.notna().any() else None
        pessoas.append({
            "id": f"{prefixo}-{cod}-{codigo}", "k": cfg.get("k", "v"), "cid": cod, "n": r.nome, "nc": (r.nome_civil or r.nome),
            "g": cfg.get("cargo", ("Vereadora", "Vereador"))[0 if r.genero == "F" else 1], "pt": sigla(r.partido), "uf": cfg["uf"],
            "f": f"fotos/{prefixo}-{cod}-{codigo}.webp" if foto.exists() else None,
            "fc": {"a": cfg.get("credito_foto") or cfg["casa"], "u": r.pagina or cfg.get("pagina")} if foto.exists() else None,
            "x": 1 if no_cargo else 0, "o": r.pagina or cfg.get("pagina"),
            **({"gab": int(gab)} if gab is not None and str(gab).isdigit() else {}),
            "sup": 1 if r.eleito == "suplente" else 0,
            "oc": [[i.strftime("%Y%m%d"), f.strftime("%Y%m%d") if f else None] for i, f in periodos],
            "per": per,
            "t": [[am, _r(gg_), _r(cc), _r(ee), pp, 0] for am, gg_, cc, ee, pp, _ in serie],
            "dt": dt,
            "vb": vb,
            **({"va": sorted(m for m in verba_pendente[codigo] if m <= ate)} if verba_pendente.get(codigo) else {}),
            **({"ve": sorted(aguarda)} if aguarda else {}),
            **({"vn": sorted(nao_lida)} if nao_lida else {}),
            "eq": {"n": n_eq, "c": n_cargos} if n_eq and no_cargo else None,
            # pagamento único (categoria pagamento_unico: retroativo, conversão de férias...): o mês e o valor de cada um, no
            # mesmo formato do "aj" de dados.json (o site tira da média por mês), e a nota de cada um, com o link
            **_unicos(cfg.get("unicos", {}).get(codigo)),
            # observação da pessoa (cfg["obs"]: {código: texto}): o titular licenciado o tempo todo que a folha continua pagando
            **({"obs": (cfg.get("obs") or {})[codigo]} if codigo in (cfg.get("obs") or {}) else {}),
        })
    pessoas.sort(key=lambda p: normalizar_nome(p["n"]))
    meta = {
        "n": cfg["n"], "uf": cfg["uf"], "casa": cfg["casa"], "vagas": cfg.get("vagas") or sum(p["x"] for p in pessoas),
        "inicio": cfg["inicio"], "ultimo_mes": ate, "anos": [str(a) for a in anos],
        "subsidio": subsidio, "subsidio_folha": cfg.get("subsidio_folha", bool(len(ganha))), "salario_nota": cfg.get("salario_nota"),
        "verba_nome": cfg.get("verba_nome"), "verba_mes": cfg.get("verba_mes") or {},
        **({"verba_vigencia": cfg["verba_vigencia"]} if len(cfg.get("verba_vigencia") or []) > 1 else {}), "verba_regra": cfg.get("verba_regra"),
        "verba_notas": cfg.get("verba_notas") or [], "verba_por_nota": bool(len(despesas)) and bool(despesas.fornecedor.fillna("").astype(str).str.strip().ne("").any()),
        "equipe_em": cfg.get("equipe_em") or "", "equipe_custo": bool(len(equipe)) and bool(pd.to_numeric(equipe.custo, errors="coerce").fillna(0).gt(0).any()),
        "equipe_nota": cfg.get("equipe_nota"), "equipe_aviso": cfg.get("equipe_aviso"), "conferir_gastos": cfg.get("conferir_gastos", True), "notas": cfg.get("notas") or [], "fontes": cfg.get("fontes") or {},
        "verba_fora": cfg.get("verba_fora") or [],  # anos em que a verba ficou de fora (fonte com erro)
        # último mês com a verba publicada, quando a verba sai depois da folha (só nas cidades em que isso acontece)
        **({"verba_ate": int(cfg["verba_ate"])} if cfg.get("verba_ate") and int(cfg["verba_ate"]) < ate else {}),
        # o verba_ate veio da regra automática (verba_incompleta), e não do módulo: a conferência limita o recuo a 2 meses
        **({"verba_ate_auto": True} if auto_ate and int(auto_ate) < ate else {}),
        # o último mês com a verba de quase todos (regra dos 80%, verba_incompleta): depois dele, os meses "ve" das pessoas são
        # de boa parte da Casa ainda sem a verba publicada (a frase do site é outra que a do atraso de uma pessoa só)
        **({"verba_completo": int(completo)} if completo else {}),
        # último mês com todas as partes do que vai para o bolso (ganha_ate) e o nome da parte que falta depois dele
        **({"ganha_ate": ganha_ate, "ganha_falta": cfg.get("ganha_falta") or ""} if ganha_ate < ate else {}),
        # meses sem a verba publicada no meio da série (fora deles, a verba é a publicada)
        **({"verba_sem": sorted(m for m in verba_sem if int(cfg["inicio"]) <= m <= min(ate, verba_ate))} if verba_sem else {}),
        # Câmara que não tem verba de gabinete nem cota (Vitória): o texto da Câmara, para o site não dizer "sem dados abertos"
        **({"sem_verba": cfg["sem_verba"]} if cfg.get("sem_verba") else {}),
        # nomes da lista oficial de quem está em exercício hoje que ainda não têm dado nenhum (o suplente que acabou de assumir)
        **({"lista_sem_dados": int(cfg["lista_sem_dados"])} if cfg.get("lista_sem_dados") else {}),
        # mais gente no cargo do que cadeiras, sem lista oficial que abra, e uma nota do site diz isso (Aracaju): a conferência
        # não reprova a rodada por isso
        **({"nota_cadeiras": True} if cfg.get("nota_cadeiras") else {}),
        # o "no cargo" de hoje saiu da lista oficial de quem está em exercício (ou da situação de cada um na fonte): mais
        # gente no cargo do que cadeiras é erro nosso e reprova a rodada; sem a lista, é troca na folha e vira só alerta
        **({"lista_oficial": True} if cfg.get("lista_oficial") else {}),
        # os meses passados no cargo também saem da fonte oficial de exercício (afastamentos, posses, presença), e não só da
        # folha ou da verba: mais gente no cargo do que cadeiras em qualquer mês reprova a rodada (conferir.checagem_historico)
        **({"historico_oficial": True} if cfg.get("historico_oficial") else {}),
        # os períodos têm o dia exato de cada afastamento e retorno: a conferência conta dia a dia (ocupacao_por_dia), e não
        # pelo mês inteiro, que soma o titular que voltou por dois dias e o suplente que saiu nesses dias
        **({"oc_por_dia": True} if cfg.get("oc_por_dia") else {}),
        # o salário é o da folha também nos meses fora do cargo (o titular licenciado que a folha continua pagando, em
        # Fortaleza): o site não pode dizer que o salário conta só os dias no cargo
        **({"pago_em_licenca": True} if cfg.get("pago_em_licenca") else {}),
    }
    return meta, pessoas


def _fotos_tse(resultados, baixar=True):
    """Quem está no cargo e não tem foto da Câmara: a foto da candidatura de 2024 no TSE (coleta/fotos_tse.py), quando o
    nome civil (ou, sem ele, o nome de urna) é exatamente o de um único candidato a vereador da cidade."""
    from .. import fotos_tse
    from ..fotos import CREDITOS
    novas = 0
    for meta, ps in resultados:
        faltam = [p for p in ps if p["x"] and not p["f"]]
        if faltam and baixar:
            try:
                novas += fotos_tse.por_nome(2024, meta["uf"], faltam, ("13",), municipio=meta["n"])
            except TempoEsgotado:
                raise
            except Exception as e:  # noqa: BLE001 — foto é opcional
                log(f"  fotos do TSE ({meta['n']}): {e}")
    creditos = json.loads(CREDITOS.read_text(encoding="utf-8")).get("fotos", {}) if CREDITOS.exists() else {}
    for _, ps in resultados:
        for p in ps:
            c = creditos.get(p["id"])
            if c and c.get("arquivo") and (FOTOS / f"{p['id']}.webp").exists():
                p["f"] = f"fotos/{p['id']}.webp"
                p["fc"] = {"a": c.get("autor"), "l": c.get("licenca"), "u": c.get("pagina")}
    if novas:
        log(f"  {novas} fotos novas de vereadores (candidatura de 2024 no TSE)")


def remapear_tipos(item, anterior, novo):
    """Vereador que volta do camaras.json anterior (cidade recusada): os índices de meta.tipos no detalhe (dt) passam
    para a lista nova (o tipo que faltar entra no fim dela)."""
    antes = anterior.get("meta", {}).get("tipos") or []
    lista = novo.setdefault("meta", {}).setdefault("tipos", [])
    pos = {t: i for i, t in enumerate(lista)}

    def novo_idx(i):
        t = antes[i] if 0 <= i < len(antes) else None
        if t not in pos:
            pos[t] = len(lista)
            lista.append(t)
        return pos[t]
    for per in (item.get("dt") or {}).values():
        for cat, pares in per.items():
            per[cat] = [[novo_idx(i), v] for i, v in pares]
    return item


def fora_dos_limites(tipo, chave, meta, pessoas):
    """As checagens da conferência que são de um lugar só (conferir.checagens_do_lugar: tipo "uf", Assembleia; "cid",
    Câmara de capital; "prefeitura") em que a montagem nova do lugar não passaria: [motivos]. São as mesmas da conferência,
    com o mesmo peso (10 alertas; 3 na troca de titular e suplente na folha, sem lista): qualquer uma, aqui, deixa o lugar
    com a parte anterior."""
    from ..conferir import checagens_do_lugar
    return [f"{nome.replace(' (não pode ser negativo)', '')}: {valor} (mínimo {minimo})"
            for nome, valor, minimo, *_ in checagens_do_lugar(tipo, chave, meta, pessoas) if valor < minimo]


def trava_cadeiras(dados, caminho, chave, partes, tipo=None):
    """Antes de gravar camaras.json (chave "cid", partes ("meta", "cidades")), assembleias.json ("uf", ("meta", "estados"))
    ou prefeituras.json ("cid", ("meta", "cidades"), tipo "prefeitura"; sem tipo, vale a chave): o lugar cuja montagem nova
    não passaria numa checagem da conferência que é só dele (fora_dos_limites: mais no cargo que cadeiras, hoje ou num mês,
    com ou sem a lista oficial de exercício; menos no cargo hoje que o mínimo; nas capitais, poucos gabinetes com gastos no
    mês retrasado; nas prefeituras, sem o prefeito ou com poucos secretários na folha do último mês) volta do arquivo
    anterior, e a recusa vai para a situação com o motivo (util.recusar_parte); os outros lugares entram, e a rodada segue.
    Em 12/2026, Fortaleza (43), Alerj (70) e Piauí (30) ficavam no limite, e um dia a mais valia 10 alertas e segurava a
    semana inteira; e três lugares sem lista com a troca na folha (3 alertas cada), ou um só numa semana com outros
    alertas, passavam do limite da rodada do GitHub (8). Sem o lugar no anterior, fica o novo (a conferência decide).
    Devolve os dados a gravar. O mesmo vale para o lugar cuja montagem marca "_recusar" na meta (o motivo): a fonte oficial
    de exercício faltou ou tem um nome que não se acha, e os meses da folha trariam de volta o licenciado no cargo (RS, CE)."""
    from ..util import aceitar_partes, mesclar_por_parte, recusar_parte
    metas = dados.get("meta", {}).get(partes[1]) or {}
    por = {}
    for p in dados.get("p", []):
        por.setdefault(str(p.get(chave)), []).append(p)
    ruins = {}
    for k, m in metas.items():
        if m.get("_recusar"):
            ruins[str(k)] = m.pop("_recusar")
        elif mot := fora_dos_limites(tipo or chave, k, m, por.get(str(k), [])):
            ruins[str(k)] = "a montagem nova não passaria na conferência: " + "; ".join(mot)
    try:
        anterior = json.loads(caminho.read_text(encoding="utf-8")) if ruins and caminho.exists() else {}
    except (OSError, ValueError):
        anterior = {}
    no_anterior = set(map(str, (anterior.get("meta", {}).get(partes[1]) or {})))
    voltam = set()
    for k, mot in sorted(ruins.items()):
        if k in no_anterior:
            recusar_parte(caminho, chave, k, mot)
            voltam.add(k)
        else:
            log(f"  {caminho.name}, {chave}={k}: {mot}, sem parte anterior: fica a nova")
    aceitar_partes(caminho, set(map(str, metas)) - set(ruins), chave)
    if not voltam:
        return dados
    return mesclar_por_parte(anterior, dados, voltam, chave=chave, partes=partes, ajustar=remapear_tipos)


def escrever(resultados, tipos, baixar_fotos=True):
    """resultados: [(meta, pessoas), ...] -> site/dados/camaras.json."""
    _fotos_tse(resultados, baixar_fotos)
    todas = [p for _, ps in resultados for p in ps]
    dados = {
        "meta": {
            "gerado_em": datetime.now().isoformat(timespec="seconds"),
            "tipos": tipos.lista,
            "categorias": {"verba_gabinete": {"grupo": "custa", "nome": "Verba do gabinete"},
                           "pagamento_unico": {"grupo": "ganha", "nome": "Pagamento único (fora da média por mês)"}},
            "cidades": {str(m_cod): meta for m_cod, meta in ((ps[0]["cid"] if ps else None, meta) for meta, ps in resultados) if m_cod},
        },
        "p": todas,
    }
    # cidade que não passaria numa checagem da conferência que é só dela (cadeiras, mínimo no cargo, gastos do gabinete):
    # fica a parte anterior dela (trava_cadeiras)
    dados = trava_cadeiras(dados, SAIDA, "cid", ("meta", "cidades"))
    # cidade que sumiu ou perdeu muita gente: fica a parte anterior dela, e as outras cidades entram (util.gravar_json_por_parte)
    if gravar_json_por_parte(SAIDA, dados, ajustar=remapear_tipos):
        log(f"Site: {SAIDA.relative_to(RAIZ)} ({SAIDA.stat().st_size / 1e3:.0f} KB, {len(resultados)} cidades, {len(todas)} vereadores)")
    return dados
