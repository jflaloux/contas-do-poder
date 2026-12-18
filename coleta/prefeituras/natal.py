"""Prefeitura do Natal: prefeito, vice e secretários municipais, mês a mês.

Fonte: Portal da Transparência do Natal, "Servidores Públicos", com o nome, o cargo, a lotação e as rubricas de cada
servidor: https://transparencia.natal.rn.gov.br/servidores
Desde dez/2026 o portal é uma página Next.js: a busca de servidores (por cargo, ano e mês) e o histórico de remuneração
de cada pessoa (todos os meses, com as rubricas: subsídio, 13º, férias, jetons) saem de "ações de servidor" que a própria
página chama (POST com o cabeçalho Next-Action). O código de cada ação muda quando o portal é atualizado: o robô o acha nos
scripts da página, pelo nome da função, e guarda em dados/cache/prefeituras/natal/acoes.json. O robô faz as mesmas
consultas, só para os cargos de prefeito, vice e secretário municipal. Não guardamos o CPF (vem mascarado), os descontos
nem a matrícula. Guardamos as linhas em dados/municipios/natal/.
Até nov/2026 a folha saía do Natal Transparente (www2.natal.rn.gov.br/transparencia/servidores.php), que desde 15/12/2026
não aceita conexões. Relidos pelo portal novo (17/12/2026), os meses de jan/2025 a set/2026 deram os mesmos valores, com
duas diferenças: o portal novo põe no cargo de secretário o servidor de carreira que o ocupa (o de Finanças, auditor do
Tesouro, que o antigo listava pelo cargo de origem e que entrou em todos os meses), e não mostra na busca de um mês quem
saiu do cargo naquele mês (14 casos; ficam os meses já gravados, mas quem sair num dos 2 meses relidos some deles).
"""
import json
import re
import time

import pandas as pd

from ..config import CACHE, DADOS
from ..util import TempoEsgotado, _sessao, dormir, gravar_csv, log, normalizar_nome, verificar_prazo
from ..vereadores.comum import ultimo_mes_fechado
from . import comum

COD = 2408102
INICIO = 202501  # mandato 2025–2028
CODINSTIT = 1  # "PREFEITURA MUNICIPAL DO NATAL" na busca de servidores
INST_ID = 9  # a mesma instituição na lista de cargos (fecthInstituicoes: id 9, codinstit 1)
BASE = "https://transparencia.natal.rn.gov.br"
PAGINA = f"{BASE}/servidores"
PASTA = DADOS / "municipios" / "natal"
LINHAS = PASTA / "prefeitura_remuneracao.csv"
C = CACHE / "prefeituras" / "natal"
ARQ_ACOES = C / "acoes.json"
# nome da função no código da página -> para que serve; a de histórico só aparece nos scripts da página de detalhe
ACOES = {"busca": "fetchServidoresAmplaBusca", "cargos": "fetchCargosByInstituicao", "historico": "fetchHistoricoRemuneracao"}
PAUSA = 0.5
MAX_PAGINAS = 20  # da busca de um cargo num mês (com 100 por página; um cargo de secretário tem 1 ou 2 pessoas)
COLUNAS = ["aaaamm", "folha", "tp", "nome", "cargo", "lotacao", "basica", "decimo", "ferias", "jetons", "outros", "abate_teto"]
# origem de cada rubrica no histórico -> o nome da folha que o Natal Transparente usava
FOLHAS = {"gerfsal": "salario", "gerfs13": "13salario"}
# os cargos de secretário vêm abreviados de vários jeitos ("SEC MUN SAUDE", "SECR MUNICIPAL DE EDUCACAO", "SECRET MUNIC OBRAS PUB INFRA")
SECRETARIO = re.compile(r"^(SEC|SECR|SECRET|SECRETARIO|SECRETARIA)\.?\s*(MUN|MUNIC|MUNICIPAL)\b\.?")
# siglas da lotação -> nome da secretaria (conferido nas páginas de cada secretaria em natal.rn.gov.br, em 01/10/2026)
SECRETARIAS = {
    "SECOM": "Secretaria Municipal de Comunicação Social", "SECULT": "Secretaria Municipal de Cultura e Arte",
    "SEHARPE": "Secretaria Municipal de Habitação, Regularização Fundiária e Projetos Estruturantes",
    "SEINFRA": "Secretaria Municipal de Infraestrutura", "SEMAD": "Secretaria Municipal de Administração",
    "SEMDES": "Secretaria Municipal de Segurança Pública e Defesa Social", "SEMIDH": "Secretaria Municipal de Direitos Humanos e Diversidade",
    "SEMPLA": "Secretaria Municipal de Planejamento", "SEMSUR": "Secretaria Municipal de Serviços Urbanos",
    "SEMTAS": "Secretaria Municipal de Trabalho e Assistência Social", "SEMUL": "Secretaria Municipal de Políticas para as Mulheres",
    "SEMURB": "Secretaria Municipal de Meio Ambiente e Urbanismo",
    "SEPAE": "Secretaria Municipal de Concessões, Parcerias, Empreendedorismo e Inovações", "SETUR": "Secretaria Municipal de Turismo",
    "SME": "Secretaria Municipal de Educação", "SMG": "Secretaria Municipal de Governo", "SMS": "Secretaria Municipal de Saúde",
    "SEL": "Secretaria Municipal de Esporte e Lazer", "SEMUT": "Secretaria Municipal de Finanças", "SEFIN": "Secretaria Municipal de Finanças",
    "SEMOB": "Secretaria Municipal de Mobilidade Urbana", "STTU": "Secretaria Municipal de Mobilidade Urbana",
}
CFG = {
    "cod": COD, "n": "Natal", "uf": "RN", "de": "do Natal", "casa": "Prefeitura do Natal", "inicio": INICIO, "fonte": PAGINA, "pagina": PAGINA,
    "salario_nota": ("Remuneração bruta da folha da Prefeitura: o subsídio (ou vencimento), o 13º, as férias e os jetons, já descontado "
                     "o abate-teto, antes do imposto e da previdência."),
    "notas": ["O Portal da Transparência do Natal publica o contracheque de cada servidor, mês a mês, com o nome, o cargo, a lotação e cada rubrica. "
              "Entram o prefeito, a vice e todas as pessoas com o cargo de secretário municipal (os secretários adjuntos e executivos "
              "não entram).",
              "O prefeito, a vice e os secretários recebem, além do subsídio, um \"jeton indenizatório\" todo mês (Lei 7.274/2021, "
              "R$ 15,6 mil para o prefeito e R$ 9,4 mil para os demais em 2026): aparece em \"outros pagamentos\".",
              "Secretário que está na lista do mês sem contracheque (remuneração zero) recebe por outro órgão. Por isso fica fora "
              "das comparações.",
              "O abate-teto (o corte do que passa do teto, que no Natal é o subsídio do prefeito) vem do próprio contracheque e é "
              "descontado dos outros pagamentos. O jeton e as indenizações ficam fora do teto."],
    "credito_camara": "Câmara Municipal do Natal",
}


def _tp(cargo):
    c = normalizar_nome(cargo)
    if c.startswith("PREFEITO MUNICIPAL") or c in ("PREFEITO", "PREFEITA"):
        return "pr"
    if c in ("VICE PREFEITO", "VICE-PREFEITO", "VICE PREFEITA", "VICE-PREFEITA"):
        return "vp"
    if SECRETARIO.match(c) and not re.search(r"\b(ADJ|ADJUNT[OA]?|EXEC|EXECUTIV[OA]|PART|PARTICULAR)\b", c):
        return "se"
    return None


class SemFolha(Exception):
    """A busca do mês deu erro no portal: é o que ele responde quando a folha do mês ainda não foi publicada."""


def _pedir(metodo, url, aceitar=(404, 409), **kw):
    """Pedido com novas tentativas. Os status em `aceitar` voltam sem erro nem nova tentativa (404 e 409: a resposta do
    portal a uma ação que não existe mais)."""
    verificar_prazo()
    for tentativa in range(4):
        try:
            r = _sessao().request(metodo, url, timeout=120, **kw)
            if r.status_code not in aceitar:
                r.raise_for_status()
            dormir(PAUSA)
            return r
        except TempoEsgotado:
            raise
        except Exception:
            if tentativa == 3:
                raise
            dormir(10 * (tentativa + 1))


def _ids_nos_scripts(pagina, nomes, vistos):
    """{nome da função: código da ação} achados nos scripts da página (só os que ainda não foram lidos)."""
    achados = {}
    for js in dict.fromkeys(re.findall(r"/_next/static/chunks/[\w.-]+\.js", _pedir("GET", pagina).text)):
        if js in vistos:
            continue
        vistos.add(js)
        corpo = _pedir("GET", BASE + js).text
        for id_, nome in re.findall(r'createServerReference\)\("([0-9a-f]{16,})",[^"]*"(\w+)"\)', corpo):
            if nome in nomes:
                achados[nome] = id_
        if set(nomes) <= set(achados):
            break
    return achados


_acoes = {}


def _descobrir():
    """Lê os códigos das três ações nos scripts das páginas de busca e de detalhe e guarda em ARQ_ACOES."""
    vistos = set()
    achados = _ids_nos_scripts(PAGINA, {ACOES["busca"], ACOES["cargos"]}, vistos)
    achados.update(_ids_nos_scripts(f"{PAGINA}/0", {ACOES["historico"]}, vistos))  # a página de detalhe (qualquer matrícula)
    faltam = [n for n in ACOES.values() if n not in achados]
    if faltam:
        raise RuntimeError(f"o portal mudou: as funções {', '.join(faltam)} não estão nos scripts de {PAGINA}")
    _acoes.clear()
    _acoes.update({chave: achados[nome] for chave, nome in ACOES.items()})
    C.mkdir(parents=True, exist_ok=True)
    ARQ_ACOES.write_text(json.dumps(_acoes, indent=1) + "\n", encoding="utf-8")


def _resposta(texto):
    """Os dados da resposta da ação (formato RSC: linhas "id:json"; a linha 0 aponta para a dos dados, "$@1")."""
    linhas = {}
    for linha in texto.split("\n"):
        chave, _, valor = linha.partition(":")
        if chave and valor:
            linhas[chave] = valor
    try:
        raiz = json.loads(linhas.get("0", "{}"))
    except ValueError:
        raiz = {}
    ref = raiz.get("a") if isinstance(raiz, dict) else None
    if not (isinstance(ref, str) and ref.startswith("$@") and ref[2:] in linhas):
        raise RuntimeError("a resposta da ação não trouxe os dados")
    return json.loads(linhas[ref[2:]])


def _acao(qual, args, pagina=PAGINA, sem_folha=False):
    """Chama a ação (`qual`: chave de ACOES) com os argumentos, como a página faz. Se o portal tiver mudado o código da
    ação (409 ou 404), acha o código novo nos scripts e tenta uma vez mais. Com `sem_folha`, o erro 500 (que é o que a
    busca de um mês ainda sem folha responde) vira SemFolha, sem novas tentativas."""
    if not _acoes and ARQ_ACOES.exists():
        _acoes.update(json.loads(ARQ_ACOES.read_text(encoding="utf-8")))
    for tentativa in range(2):
        if tentativa or qual not in _acoes:
            _descobrir()
        r = _pedir("POST", pagina, data=json.dumps(args, ensure_ascii=False).encode("utf-8"),
                   headers={"Next-Action": _acoes[qual], "Content-Type": "text/plain;charset=UTF-8", "Accept": "text/x-component"},
                   aceitar=(404, 409, 500) if sem_folha else (404, 409))
        if r.status_code == 500:
            raise SemFolha(r.text[:200])
        if r.status_code not in (404, 409):
            return _resposta(r.text)
    raise RuntimeError(f"a ação {ACOES[qual]} do portal respondeu {r.status_code} mesmo com o código lido agora")


def _prefixos():
    """Começos de cargo para a busca (que acha o cargo por parte do nome): as duas primeiras palavras de cada cargo de
    prefeito, vice ou secretário da lista de cargos da Prefeitura, sem os que já estão cobertos por um começo mais curto. O
    do prefeito vem primeiro (mês sem o prefeito na folha não é lido)."""
    cargos = {x.get("descricao") or "" for x in _acao("cargos", [INST_ID])}
    alvo = sorted(c for c in cargos if _tp(c))
    if not any(_tp(c) == "pr" for c in alvo):
        raise RuntimeError("a lista de cargos da Prefeitura não tem o de prefeito")
    comecos = sorted({" ".join(c.split()[:2]) for c in alvo}, key=len)
    minimos = []
    for p in comecos:
        if not any(p.startswith(q) for q in minimos):
            minimos.append(p)
    return sorted(minimos, key=lambda p: not any(_tp(c) == "pr" and c.startswith(p) for c in alvo))


def _busca(am, cargo, sem_folha=False):
    """Quem tem um cargo que começa (ou contém) `cargo` na folha do mês."""
    linhas, pagina, total = [], 1, 1
    while pagina <= min(total, MAX_PAGINAS):
        d = _acao("busca", [{"pagina": pagina, "registros_por_pagina": 100, "ano": str(am // 100), "mes": am % 100,
                             "cargo": cargo, "codinstit": CODINSTIT}], sem_folha=sem_folha and pagina == 1)
        pag = d.get("paginacao") or {}
        if int(pag.get("pagina") or pagina) != pagina:  # a página não avançou
            raise RuntimeError(f"a busca de {cargo} em {am} devolveu a página {pag.get('pagina')} no lugar da {pagina}")
        linhas += d.get("dados") or []
        total = int(pag.get("total_paginas") or 1)
        pagina += 1
    return [x for x in linhas if int(x.get("ano") or 0) * 100 + int(x.get("mes") or 0) == am]


def _historico(matricula, memo):
    """{aaaamm: [itens do mês]} do histórico de remuneração da pessoa (uma consulta por pessoa traz todos os meses)."""
    if matricula not in memo:
        d = _acao("historico", [{"matricula": int(matricula)}], f"{PAGINA}/{int(matricula)}")
        meses = {}
        for itens in (d.values() if isinstance(d, dict) else []):
            for x in itens or []:
                meses.setdefault(int(x["ano"]) * 100 + int(x["mes"]), []).append(x)
        memo[matricula] = meses
    return memo[matricula]


def _contracheque(itens):
    """Rubricas de provento do mês, somadas por tipo. Sem item no mês: a pessoa está na busca, mas sem contracheque."""
    soma = {"basica": 0.0, "decimo": 0.0, "ferias": 0.0, "jetons": 0.0, "outros": 0.0}
    folhas = []
    for x in itens:
        for y in x.get("detalhamento") or []:
            if normalizar_nome(y.get("tipo")) != "PROVENTO":
                continue
            origem = (y.get("origem") or "").strip().lower()
            folha = FOLHAS.get(origem, origem.removeprefix("gerf"))
            if folha and folha not in folhas:
                folhas.append(folha)
            r, cat, v = normalizar_nome(y.get("descricao")), normalizar_nome(y.get("categoria")), float(y.get("valor") or 0)
            if re.search(r"13|DECIMO|NATALIN", folha.upper() + " " + cat) or re.search(r"\b13|NATALIN", r):
                soma["decimo"] += v
            elif "FERIAS" in cat or "FERIAS" in r or "FER" == folha.upper()[:3]:
                soma["ferias"] += v
            elif "JETON" in r:
                soma["jetons"] += v
            elif re.search(r"SUBSIDIO|VENCIMENTO|REPRESENTACAO|CARGO\s*(EM\s*)?COMISSAO|SALARIO", r):
                soma["basica"] += v
            else:
                soma["outros"] += v
    return ",".join(folhas), soma


def _mes(am, prefixos, memo, recente):
    """Linhas do mês, ou [] se o prefeito não está na folha do mês. `recente`: o último mês fechado, que pode ainda não ter
    folha (a busca dá erro 500)."""
    pessoas = {}
    for i, p in enumerate(prefixos):
        try:
            achados = _busca(am, p, sem_folha=recente and i == 0)
        except SemFolha:
            return []
        for x in achados:
            if _tp(x.get("cargo")):
                pessoas[x["matricula"]] = x
        if i == 0 and not any(_tp(x.get("cargo")) == "pr" for x in pessoas.values()):
            return []
    linhas = []
    for mat, x in sorted(pessoas.items(), key=lambda kv: kv[1].get("nome") or ""):
        itens = _historico(mat, memo).get(am, [])
        folha, soma = _contracheque(itens)
        # o abate-teto do mês, como o contracheque mostra (não é desconto pessoal: é o corte do teto constitucional)
        teto = round(sum(float(i.get("desconto_abate_teto") or 0) for i in itens), 2)
        linhas.append({"aaaamm": am, "folha": folha, "tp": _tp(x["cargo"]), "nome": (x.get("nome") or "").strip(),
                       "cargo": x["cargo"].strip(), "lotacao": (x.get("lotacao") or "").strip(), **soma, "abate_teto": teto})
    return linhas


def coletar():
    PASTA.mkdir(parents=True, exist_ok=True)
    C.mkdir(parents=True, exist_ok=True)
    linhas = pd.read_csv(LINHAS) if LINHAS.exists() else pd.DataFrame(columns=COLUNAS)
    feitos = set(linhas.aaaamm.astype(int)) if len(linhas) else set()
    # meses lidos antes de o robô guardar o abate-teto (18/12/2026): lidos de novo uma vez
    sem_teto = set(linhas[linhas.abate_teto.isna()].aaaamm.astype(int)) if "abate_teto" in linhas.columns else set(feitos)
    ultimo = ultimo_mes_fechado()  # o mês corrente nunca tem folha (a busca dá erro 500)
    meses = [a * 100 + m for a in range(INICIO // 100, ultimo // 100 + 1) for m in range(1, 13) if INICIO <= a * 100 + m <= ultimo]
    prefixos, memo, publicados = None, {}, 0  # publicados: meses com o prefeito na folha achados até aqui (do mais recente)
    for am in reversed(meses):  # do mais recente para o mais antigo; os 2 últimos publicados são lidos de novo (a folha muda)
        cache = C / f"{am}.json"
        fresco = cache.exists() and time.time() - cache.stat().st_mtime < 3 * 86400
        if am in feitos and am not in sem_teto and (publicados >= 2 or fresco):
            publicados += 1
            continue
        prefixos = prefixos or _prefixos()
        novas = _mes(am, prefixos, memo, recente=am == ultimo)
        if not novas:
            if am in feitos:
                publicados += 1
            log(f"  Prefeitura do Natal: {am % 100:02d}/{am // 100} sem o prefeito na folha (ou sem folha); fica de fora")
            continue
        publicados += 1
        cache.write_text(json.dumps(novas, ensure_ascii=False), encoding="utf-8")
        # quem saiu no meio do mês não aparece na busca daquele mês (e estava na leitura anterior): a linha anterior fica
        antes = linhas[linhas.aaaamm.astype(int) == am]
        ficam = antes[~antes.nome.isin({x["nome"] for x in novas})].assign(abate_teto=lambda d: d.get("abate_teto", 0.0)).fillna({"abate_teto": 0.0})
        linhas = pd.concat([linhas[linhas.aaaamm.astype(int) != am], ficam, pd.DataFrame(novas, columns=COLUNAS)], ignore_index=True)
        gravar_csv(linhas.sort_values(["aaaamm", "tp", "nome", "folha"]), LINHAS)
        log(f"  Prefeitura do Natal: {am % 100:02d}/{am // 100} ({len(novas)} contracheques)")


def _pasta(tp, lotacao):
    if tp in ("pr", "vp"):
        return f"Prefeitura {CFG['de']}"
    if "IGUALDADE RACIAL" in normalizar_nome(lotacao):
        return "Secretaria Municipal de Igualdade Racial e Direitos Humanos"
    sigla = re.split(r"[\s\-/]+", lotacao.strip().upper())[0] if lotacao else ""
    return SECRETARIAS.get(sigla, "Secretaria municipal")


def montar():
    if not LINHAS.exists():
        return None
    linhas = pd.read_csv(LINHAS).fillna("")
    if "abate_teto" not in linhas.columns:
        linhas["abate_teto"] = 0
    for c in ("basica", "decimo", "ferias", "jetons", "outros", "abate_teto"):
        linhas[c] = pd.to_numeric(linhas[c], errors="coerce").fillna(0)
    saida = []
    for (am, nome, tp), g in linhas.groupby(["aaaamm", "nome", "tp"]):
        salario, decimo = float(g.basica.sum()), float(g.decimo.sum())
        outros = float(g.ferias.sum() + g.jetons.sum() + g.outros.sum())
        # o abate-teto sai dos outros pagamentos (o que passa do subsídio ou do vencimento) e, se passar deles, do salário
        teto = float(g.abate_teto.sum())
        outros, salario = max(0.0, outros - teto), salario - max(0.0, teto - outros)
        saida.append({"aaaamm": int(am), "tp": tp, "nome": nome, "pasta": _pasta(tp, g.lotacao.iloc[0]), "salario": salario, "decimo": decimo,
                      "outros": outros, "bruta": salario + decimo + outros, "cedido": 1 if tp == "se" and salario + decimo + outros == 0 else 0})
    return comum.montar(CFG, pd.DataFrame(saida, columns=comum.COLUNAS))
