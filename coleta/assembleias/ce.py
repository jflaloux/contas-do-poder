"""Assembleia Legislativa do Ceará (Alece): deputado estadual por deputado estadual.

Fontes (Portal da Transparência da Alece, https://transparencia.al.ce.gov.br/, sem cadastro):
- Folha de pagamento nominal do mês, em CSV (Gestão de Pessoas > Pessoal), com a categoria "DEPUTADOS": remuneração
  bruta, abate-teto e 13º de cada deputado (titular ou suplente em exercício):
  https://transparencia.al.ce.gov.br/gestao-de-pessoas/pessoal/csv?mes=MM&ano=AAAA. Os descontos (imposto,
  previdência) e o líquido não são guardados.
- Verba de Desempenho Parlamentar (VDP), empenho por empenho (descrição, CNPJ, credor, valor), em CSV:
  https://transparencia.al.ce.gov.br/despesas/verba-desempenho-parlamentar/csv?mes=MM&ano=AAAA
- Nome completo, gênero e eleito/suplente: TSE (eleição de 2022); partido: candidatura de 2026 no TSE.
Quem esteve no cargo em cada mês: quem está na folha do mês com a categoria "DEPUTADOS", com os dias dos atos que as atas
das sessões do plenário registram (https://www.al.ce.gov.br/atas, desde 19/12/2026): o titular licenciado (secretário de
Estado, licença de saúde) continua na folha, mas fica fora do cargo do início ao fim da licença; o suplente conta desde a
posse até a véspera da volta do titular. Das atas, só os atos de licença, posse, volta e saída (nome parlamentar e datas)
são guardados (atas_atos.csv), e cada ata é lida uma vez (atas_lidas.csv). Plano de queda: sem atas_atos.csv, ou com um
nome das atas que não se acha na folha, o CE fica com a parte anterior em assembleias.json, e o motivo vai para a
situação (meta "_recusar", vereadores.comum.trava_cadeiras); a rodada não para. Sem parte anterior, entram os meses na
folha, como antes de 19/12/2026. O suplente sem o ato de posse nas atas começa no início da licença do titular que ninguém
mais ocupou naquele mês (_inicios_sem_posse), como em Goiás. Quem está no cargo hoje sai da página de deputados da Alece (https://www.al.ce.gov.br/deputados), que
marca os licenciados e lista os suplentes em exercício.
"""
import csv
import io
import re
import time
from datetime import date

import pandas as pd

from ..config import CACHE, DADOS
from ..prefeituras.comum import feminino, num
from ..util import TempoEsgotado, _sessao, dormir, gravar_csv, log, normalizar_nome, verificar_prazo
from ..vereadores import comum as vc
from . import comum

UF = "CE"
COD = comum.CODIGOS_UF[UF]
INICIO = 202501
BASE = "https://transparencia.al.ce.gov.br"
PASTA = DADOS / "assembleias" / "ce"
C = CACHE / "assembleias" / "ce"
CFG = {
    "cod": COD, "n": "Ceará", "uf": UF, "casa": "Assembleia Legislativa do Ceará", "vagas": 46, "inicio": INICIO,
    "id_prefixo": "est", "k": "e", "cargo": ("Deputada estadual", "Deputado estadual"),
    "subsidio": [[202402, 33066.39], [202502, 34776.64]],
    "subsidio_folha": True,
    "salario_nota": ("Remuneração bruta da folha de pagamento da Alece (já descontado o abate-teto), antes do imposto e da previdência. "
                     "O subsídio fixado pelo Ato Deliberativo 917/2022 é de R$ 34.776,64 desde fev/2025; a remuneração bruta da folha "
                     "é maior, e a Alece não detalha as parcelas."),
    "verba_nome": "Verba de Desempenho Parlamentar (VDP)",
    "verba_regra": "Despesas do mandato pagas pela Alece até o limite mensal da verba.",
    "verba_notas": ["A Alece publica a VDP empenho por empenho (não nota fiscal por nota fiscal), com o credor e o CNPJ."],
    "pagina": "https://www.al.ce.gov.br/deputados",
    "notas": ["Quem estava no cargo em cada mês: quem aparece na folha do mês com a categoria \"DEPUTADOS\" (titulares e suplentes "
              "em exercício). O titular licenciado pode continuar recebendo pela Alece: quem está no cargo hoje é quem a página de "
              "deputados da Alece mostra em exercício (sem os licenciados) e os suplentes em exercício.", "Partido: o da candidatura de 2026 no TSE. Quem não é candidato em 2026 aparece sem partido."],
    "fontes": {"folha": f"{BASE}/gestao-de-pessoas/pessoal", "verba": f"{BASE}/despesas/verba-desempenho-parlamentar",
               "subsidio": f"{BASE}/uploads/estrutura_remuneratoria/YuihxetEr86nWb3jQ0XLfOcxvijZ3SjnmVsS7mWJ.txt"},
}


NOTAS_ATAS = [
    "Quem estava no cargo em cada mês: quem aparece na folha do mês com a categoria \"DEPUTADOS\", com os dias das licenças, "
    "posses, voltas e saídas que as atas das sessões do plenário registram (https://www.al.ce.gov.br/atas): o titular "
    "licenciado (secretário de Estado, licença de saúde) continua na folha, mas sai do cargo do início ao fim da licença; o "
    "suplente conta desde a posse e sai na véspera da volta do titular. Nos meses de licença, o salário mostrado é o que a "
    "folha pagou, e a VDP que a Alece lançou no nome do titular licenciado aparece com ele. Quem está no cargo hoje é quem a "
    "página de deputados da Alece mostra em exercício."]


def _csv(caminho, am, dias):
    arq = C / f"{caminho.replace('/', '_')}_{am}.csv"
    if arq.exists() and time.time() - arq.stat().st_mtime < dias * 86400:
        return arq.read_bytes()
    verificar_prazo()
    for tentativa in range(3):
        try:
            r = _sessao().get(f"{BASE}/{caminho}/csv", params={"mes": f"{am % 100:02d}", "ano": am // 100}, timeout=300)
            r.raise_for_status()
            break
        except TempoEsgotado:
            raise
        except Exception:
            if tentativa == 2:
                raise
            dormir(20)
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_bytes(r.content)
    dormir(3)
    return r.content


def _texto(b):
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("latin1")


def _meses():
    h = time.localtime()
    return [a * 100 + m for a in range(INICIO // 100, h.tm_year + 1) for m in range(1, 13) if INICIO <= a * 100 + m < h.tm_year * 100 + h.tm_mon]


def _em_exercicio():
    """Nomes de quem está em exercício hoje na página de deputados da Alece: os titulares sem a marca de licenciado e os
    suplentes em exercício."""
    import html as H
    verificar_prazo()
    t = _sessao().get(CFG["pagina"], timeout=120).text
    nomes = []
    for classe, nome in re.findall(r'<div\s+class="deputado_card([^"]*)"[^>]*>.*?deputado_card--nome[^>]*>\s*<a[^>]*>(.*?)</a>', t, flags=re.S):
        if "licenciado" not in classe:
            nomes.append(" ".join(H.unescape(re.sub(r"<[^>]+>", "", nome)).split()))
    return nomes


# Atas das sessões do plenário (https://www.al.ce.gov.br/atas): a lista por ano e tipo de sessão e o texto de cada ata. Só
# os atos de licença, de posse, de volta e de saída do exercício são lidos (nome parlamentar e datas); nada mais do texto
# é guardado. Cada ata é lida uma vez (atas_lidas.csv); a lista de cada ano é relida toda semana, só do ano corrente e do
# anterior.
ATAS = "https://www.al.ce.gov.br/atas"
ATAS_ANOS = {2023: (16, 1), 2024: (16, 2), 2025: (16, 3), 2026: (16, 4)}  # (legislatura no site, ano no filtro da lista)
ATAS_TIPOS = {1: "ordinária", 2: "extraordinária", 8: "convocação extraordinária - ordinária", 9: "convocação extraordinária - extraordinária"}
INICIO_ATAS = date(2023, 2, 1)  # posse da 31ª legislatura: quem já estava licenciado ou em exercício antes das atas lidas


def _atas_da_lista(ano, tipo):
    leg, n = ATAS_ANOS[ano]
    verificar_prazo()
    t = _sessao().get(f"{ATAS}/legislaturas/{leg}", params={"ano": n, "categoria": tipo}, timeout=90).text
    dormir(2)
    return list(dict.fromkeys(int(x) for x in re.findall(r"/atas/(\d+)", t)))


def _ata(numero):
    """A página da ata (cache: a ata não muda depois de publicada)."""
    arq = C / "atas" / f"{numero}.html"
    if arq.exists():
        return arq.read_text(encoding="utf-8")
    verificar_prazo()
    r = _sessao().get(f"{ATAS}/{numero}", timeout=90)
    r.raise_for_status()
    dormir(2)
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(r.text, encoding="utf-8")
    return r.text


_EXTENSO = {"um": 1, "uma": 1, "primeiro": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
            "oito": 8, "nove": 9, "dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14, "quinze": 15,
            "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19, "vinte": 20, "trinta": 30, "mil": 1000}
_MESES_NOME = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro",
               "dezembro"]
_MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def _sem_acento(s):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def _numero(txt):
    """Número escrito com algarismos ou por extenso ("dois mil e vinte e seis")."""
    if txt.strip().isdigit():
        return int(txt)
    total, atual = 0, 0
    for w in re.split(r"[\s-]+", _sem_acento(txt)):
        if w in ("e", ""):
            continue
        if w not in _EXTENSO:
            return None
        if w == "mil":
            total, atual = total + (atual or 1) * 1000, 0
        else:
            atual += _EXTENSO[w]
    return total + atual


def texto_da_ata(pagina):
    import html as H
    t = re.sub(r"<(script|style)\b.*?</\1>", " ", pagina, flags=re.S | re.I)
    t = " ".join(H.unescape(re.sub(r"<[^>]+>", " ", t)).split())
    i = t.find("ATA DA")
    return t[i:] if i >= 0 else t


def data_da_sessao(texto):
    """A data do começo da ata ("do dia quinze de abril do ano de dois mil e vinte e seis", "do dia 3 (três) de dezembro")."""
    m = re.search(r"do dia (\d{1,2}|[a-z\s-]+?)\s*(?:\([^)]{1,20}\)\s*)?de (" + "|".join(_MESES) + r") do ano de (\d{4}|[a-z\s-]+?)[,.]",
                  _sem_acento(texto[:2000]))
    if not m:
        return None
    d, a = _numero(m.group(1)), _numero(m.group(3))
    try:
        return date(a, _MESES.index(m.group(2)) + 1, d) if d and a else None
    except ValueError:
        return None


_MES_RX = r"(janeiro|fevereiro|mar[cç]o|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro)"
_DATA = (r"(\d{1,2})\s*(?:\.?\s*[º°ª])?\s*(?:\([^)]{1,20}\)\s*)?(?:de\s+" + _MES_RX + r"(?:\s+(?:de\s+(\d{4})|do\s+corrente\s+ano))?"
         r"|do\s+corrente\s+m[eê]s)")
_NOME = r"([A-ZÀ-Ý][\wÀ-ÿ.'’]*(?:\s+(?:d[aeo]s?\s+)?[A-ZÀ-Ý][\wÀ-ÿ.'’]*)*)"
_DEP = r"Deputad[oa]\s*"
_ABREV = re.compile(r"(?:\b(?:Dra?|Ap|Sr|Sra|N|n|art|Art|inc|S|Prof|Profa|Sgt|Pe)|º|°|ª|\d)$")
_EXERCICIO = r"exerc[ií]cio\s+[Pp]arlamentar"


def _limpo(nome):
    """O nome até o fim da frase ("Gordim Araújo. Concedido" -> "Gordim Araújo"), sem cortar abreviações ("Dra. Silvana")."""
    for m in re.finditer(r"\.\s", nome):
        if not _ABREV.search(nome[:m.start()]):
            nome = nome[:m.start()]
            break
    return " ".join(nome.split()).strip(" .,")


def _data(m, sessao):
    dia, mes, ano = int(m.group(1)), m.group(2), m.group(3)
    try:
        return date(int(ano) if ano else sessao.year, _MESES.index(_sem_acento(mes)) + 1 if mes else sessao.month, dia)
    except ValueError:
        return None


def _frase(t, i, maximo=700):
    """O trecho de `t` de `i` até o fim da frase (ponto seguido de maiúscula ou número, fora das abreviações)."""
    for m in re.finditer(r"\.\s+(?=[A-ZÀ-Ý0-9])", t[i:i + maximo]):
        if not _ABREV.search(t[i:i + m.start()]):
            return t[i:i + m.start()]
    return t[i:i + maximo]


def atos_da_ata(texto, sessao):
    """Os atos de uma ata, na ordem do texto: [{ato, nome, inicio, dias, par}].
    - licenca: a licença concedida ao titular (início e, se houver, o número de dias; sem data no texto, início vazio);
    - prorrogacao: dias a mais na licença;
    - volta: o titular que volta (exoneração do cargo de secretário, retorno às atividades parlamentares);
    - entra: posse, nova posse ou volta do suplente; continua: o suplente que continua no exercício por outra licença
      (`par`: o titular licenciado ou o suplente que saiu, citado antes na mesma frase ou, sem isso, por último na ata);
    - sai: o suplente que deixa o exercício.
    Só o nome parlamentar e as datas."""
    achados = []

    def add(ato, nome, inicio, dias=None, pos=0):
        nome = _limpo(nome)
        if nome:
            achados.append({"ato": ato, "nome": nome, "inicio": inicio, "dias": dias, "pos": pos})

    for m in re.finditer(r"[Cc]onced(?:e|er|eu|ida|ido)\b|[Cc]oncess[aã]o da licen[cç]a|[Pp]rorroga a licen[cç]a|[Rr]equerimento d[oa] " + _DEP, texto):
        f = _frase(texto, m.start())
        if "licen" not in f or "Deputad" not in f:
            continue
        n = re.search(r"(?:(?:ao|à)\s+|[aà] pedido d[oa]\s+|licen[cç]a\s+(?:ao|à)\s+|licen[cç]a d[oa]\s+|^[Rr]equerimento d[oa]\s+|"
                      r"licen[cç]a para [^,.;]{3,80}? d[oa]\s+)" + _DEP + _NOME, f)
        if not n:
            continue
        resto = f[n.end():]
        d = re.search(r"(?:per[ií]odo|prazo|por)\s+(?:de\s+)?(\d+)\s*(?:\([^)]{1,30}\)\s*)?dias", resto)
        q = re.search(r"(?:com\s+in[ií]cio|a\s+partir)\s+(?:a\s+partir\s+)?(?:n?o\s+|d[oa]\s+)?(?:desta\s+data,?\s*)?(?:dia\s+)?" + _DATA, resto)
        inicio = _data(q, sessao) if q else (sessao if re.search(r"a partir desta data", resto) else None)
        ato = ("pedido" if m.group(0).lower().startswith("requerimento") else
               "prorrogacao" if m.group(0).lower().startswith("prorroga") else "licenca")
        add(ato, n.group(1), inicio, int(d.group(1)) if d else None, m.start())
    # a licença contada de outro jeito: "considerando requerimento de autoria do Deputado X, concedeu licença ... ao deputado,
    # por 120 dias" e "o Deputado X aceitou o convite ... para assumir a Secretaria" (licença sem fim, desde a sessão)
    for m in re.finditer(r"requerimento de autoria d[oa]\s+" + _DEP + _NOME + r",\s+concedeu\s+licen[cç]a", texto):
        d = re.search(r"(?:per[ií]odo|prazo|por)\s+(?:de\s+)?(\d+)\s*(?:\([^)]{1,30}\)\s*)?dias", _frase(texto, m.start()))
        add("licenca", m.group(1), None, int(d.group(1)) if d else None, m.start())
    for m in re.finditer(_DEP + _NOME + r"\s+aceitou\s+o\s+convite\b", texto):
        if re.search(r"para assumir (?:a|o) (?:Secretaria|cargo)", _frase(texto, m.start())):
            add("licenca", m.group(1), None, None, m.start())
    for m in re.finditer(r"exonera[cç][aã]o\s+d[oa]\s*" + _DEP + _NOME + r"\s+do cargo\b", texto):
        f = _frase(texto, m.start())
        q = re.search(r"retorno,?\s+a\s+partir\s+do\s+dia\s+" + _DATA, f)
        if "retorno" in f:
            add("volta", m.group(1), _data(q, sessao) if q else sessao, pos=m.start())
    for m in re.finditer(r"retorno (?:às|as) atividades parlamentares d[oa]\s+" + _DEP + _NOME, texto):
        add("volta", m.group(1), sessao, pos=m.start())
    # "na última sexta, dia 7 de agosto, retornaram as atividades parlamentares os Deputados Sérgio Aguiar e Sargento Reginauro"
    for m in re.finditer(r"retornaram\s+(?:[àa]s\s+)?atividades\s+parlamentares\s+(?:os|as)\s+Deputad[oa]s\s+", texto):
        antes = texto[max(0, m.start() - 160):m.start()]
        antes = antes[antes.rfind(". ") + 1:] if ". " in antes else antes
        q = list(re.finditer(r"dia\s+" + _DATA, antes))
        lista = re.match(r"((?:" + _NOME + r")(?:\s*,\s*" + _NOME + r")*(?:\s+e\s+" + _NOME + r")?)", texto[m.end():])
        for i, nome in enumerate(re.split(r"\s*,\s*|\s+e\s+", lista.group(1)) if lista else []):
            add("volta", nome, _data(q[-1], sessao) if q else sessao, pos=m.start() + i)
    for rx in (r"declarou[- ](?:o\s+)?(?:re)?empossad[oa]\s+(?:no\s+" + _EXERCICIO + r"\s+|na\s+atividade\s+[Pp]arlamentar\s+)?(?:(?:o|a)\s+)?(?:Senhor[a]?\s+)?" + _DEP + _NOME,
               r"(?:convocou|convocad[oa])\s+(?:e\s+reassumiu|para\s+reassumir)\s+o\s+" + _EXERCICIO + r"\s+(?:o|a)\s+" + _DEP + _NOME,
               r"retorna(?:ndo)?\s+ao\s+" + _EXERCICIO + r"\s+(?:o|a)\s+" + _DEP + _NOME,
               r"fica\s+reempossad[oa]\s+no\s+" + _EXERCICIO + r"\s+(?:o|a)\s+" + _DEP + _NOME,
               r"comunicou\s+o\s+retorno\s+d[oa]\s+" + _DEP + _NOME + r",?\s+para\s+o\s+exerc[ií]cio"):
        for m in re.finditer(rx, texto):
            add("entra", m.group(1), sessao, pos=m.start())
    for m in re.finditer(r"continua\s+no\s+" + _EXERCICIO + r"\s+(?:o|a)\s+" + _DEP + _NOME, texto):
        add("continua", m.group(1), sessao, pos=m.start())
    for m in re.finditer(_DEP + _NOME + r",?\s+manifestou-se,?\s+momentaneamente,?\s+impossibilitad[oa]\s+de\s+dar\s+continuidade", texto):
        add("sai", m.group(1), sessao, pos=m.start())
    for m in re.finditer(r"impossibilidade\s+de\s+(?:o|a)\s+" + _DEP + _NOME + r"\s+continuar", texto):
        add("sai", m.group(1), sessao, pos=m.start())
    for m in re.finditer(r"(?:Autoria\s+d[oa]\s+|manifesta[cç][aã]o\s+d[oa]\s+)" + _DEP + _NOME
                         + r"\s*[-–,]?\s*(?:Informa|informando)\s+que\s+se\s+encontra\s+momentaneamente\s+impossibilitad[oa]\s+de\s+continuar\b", texto):
        q = re.search(r"a\s+partir\s+do\s+dia\s+" + _DATA, _frase(texto, m.start()))
        add("sai", m.group(1), _data(q, sessao) if q else sessao, pos=m.start())
    achados.sort(key=lambda a: a["pos"])
    saida, vistos = [], set()
    for a in achados:
        par = ""
        if a["ato"] in ("entra", "continua"):
            antes = [b for b in achados if b["pos"] < a["pos"] and b["ato"] in ("licenca", "pedido", "prorrogacao", "sai") and b["nome"] != a["nome"]]
            fim_frase = a["pos"] + len(_frase(texto, a["pos"]))  # o suplente que sai, citado depois na mesma frase
            depois = [b for b in achados if a["pos"] < b["pos"] <= fim_frase and b["ato"] == "sai"]
            janela = texto[max(0, a["pos"] - 500):a["pos"]]
            perto = max(((janela.rfind(b["nome"]), b) for b in antes if b["nome"] in janela), key=lambda x: x[0], default=(-1, None))[1]
            par = (depois[0] if depois else perto or (antes[-1] if antes else {})).get("nome", "")
        if a["ato"] == "pedido":  # o requerimento de licença só serve para achar o par de quem entra
            continue
        chave = (a["ato"], a["nome"], a["inicio"], a["dias"], par)
        if chave not in vistos:
            vistos.add(chave)
            saida.append({"ato": a["ato"], "nome": a["nome"], "inicio": a["inicio"].isoformat() if a["inicio"] else "",
                          "dias": a["dias"] or "", "par": par})
    return saida


def ler_atas():
    """Lê as atas novas (as listas do ano corrente e do anterior; na primeira vez, todos os anos de ATAS_ANOS) e grava
    atas_lidas.csv (número e data de cada ata lida) e atas_atos.csv (os atos de licença, posse, volta e saída)."""
    arq_l, arq_a = PASTA / "atas_lidas.csv", PASTA / "atas_atos.csv"
    lidas = pd.read_csv(arq_l, dtype=str).fillna("") if arq_l.exists() else pd.DataFrame(columns=["ata", "sessao"])
    antigos = pd.read_csv(arq_a, dtype=str).fillna("") if arq_a.exists() else pd.DataFrame(columns=["ata", "sessao", "ato", "nome", "inicio", "dias", "par"])
    ja = set(lidas.ata.astype(int)) if len(lidas) else set()
    hoje = date.today()
    anos = [a for a in ATAS_ANOS if a >= hoje.year - 1 or not ja]
    if hoje.year not in ATAS_ANOS:
        log(f"  Alece, atas: {hoje.year} sem o código do ano na lista de atas (ATAS_ANOS); as atas desse ano não são lidas")
    novas = []
    for ano in anos:
        for tipo in ATAS_TIPOS:
            novas += [n for n in _atas_da_lista(ano, tipo) if n not in ja and n not in novas]
    l_novas, a_novos = [], []
    for n in sorted(novas):
        texto = texto_da_ata(_ata(n))
        sessao = data_da_sessao(texto)
        if not sessao:
            log(f"  Alece, atas: a ata {n} não tem a data da sessão no formato esperado; os atos dela ficam de fora")
        l_novas.append({"ata": str(n), "sessao": sessao.isoformat() if sessao else ""})
        for a in atos_da_ata(texto, sessao) if sessao else []:
            a_novos.append({"ata": str(n), "sessao": sessao.isoformat(), **{k: str(v) for k, v in a.items()}})
    if not l_novas:
        log(f"  Alece, atas: nenhuma ata nova ({len(ja)} já lidas)")
        return
    lidas = pd.concat([lidas, pd.DataFrame(l_novas)], ignore_index=True)
    atos = pd.concat([antigos, pd.DataFrame(a_novos, columns=antigos.columns)], ignore_index=True)
    gravar_csv(lidas.assign(n=lidas.ata.astype(int)).sort_values("n").drop(columns="n"), arq_l)
    gravar_csv(atos.assign(n=atos.ata.astype(int)).sort_values(["sessao", "n"], kind="stable").drop(columns="n"), arq_a)
    log(f"  Alece, atas: {len(l_novas)} atas novas, {len(a_novos)} atos de licença, posse, volta ou saída")


def exercicio_pelas_atas(atos, avisos):
    """Os atos das atas -> (titulares, suplentes).
    - titulares: {nome parlamentar: [(de, até)]}, os dias em exercício (até None = até hoje) de quem teve licença: fora do
      exercício do início ao fim dos dias concedidos, com as prorrogações, ou até a volta publicada. A licença citada de
      novo até 30 dias depois do início de outra da mesma pessoa (a aprovação, o comunicado da posse do suplente) é a
      mesma; sem data no texto, conta do dia da sessão. A volta sem a licença nas atas lidas (a licença concedida no
      recesso, por exemplo) quer dizer fora do exercício desde o fim da licença anterior, ou desde o começo das atas lidas
      (INICIO_ATAS); a licença que acabou até 15 dias antes da volta é a mesma (a volta atrasada).
    - suplentes: {nome parlamentar: [(dia, "entra" ou "sai")]}: o dia da posse, da nova posse ou da continuidade no
      exercício, e o primeiro dia fora: a saída publicada ou a volta do titular de quem ocupa a cadeira (o `par` do ato; se
      o par é um suplente que saiu, a cadeira é a dele). A licença que recomeça até 15 dias depois da volta do titular
      continua a mesma cadeira (o suplente fica)."""
    from datetime import timedelta
    um = timedelta(days=1)
    dia = lambda s: date.fromisoformat(s) if s else None
    lic, prorr, voltas = {}, [], []
    for a in sorted(atos, key=lambda a: (a["sessao"], int(a["ata"]))):
        if a["ato"] == "licenca":
            ini = dia(a["inicio"]) or dia(a["sessao"])
            ls = lic.setdefault(a["nome"], [])
            igual = [l for l in ls if l[0] <= ini <= l[0] + timedelta(days=30)]
            if igual:
                if igual[-1][1] is None and a["dias"] and igual[-1][2] is None:
                    igual[-1][1], igual[-1][2] = igual[-1][0] + timedelta(days=int(a["dias"]) - 1), int(a["dias"])
                continue
            ls.append([ini, ini + timedelta(days=int(a["dias"]) - 1) if a["dias"] else None, int(a["dias"]) if a["dias"] else None])
        elif a["ato"] == "prorrogacao":
            if not any(b["nome"] == a["nome"] and b["dias"] == a["dias"] and abs((dia(b["sessao"]) - dia(a["sessao"])).days) <= 30 for b in prorr):
                prorr.append(a)
        elif a["ato"] == "volta":
            voltas.append(a)
    for a in prorr:  # a prorrogação soma dias à licença em curso (a que acaba até 45 dias antes ou depois da sessão)
        s, ls = dia(a["sessao"]), lic.get(a["nome"], [])
        alvo = [l for l in ls if l[1] and abs((l[1] - s).days) <= 45] if a["dias"] else []
        if alvo:
            alvo[-1][1] += timedelta(days=int(a["dias"]))
        else:
            avisos.append(f"prorrogação sem licença em curso: {a['nome']} ({a['sessao']})")
    for a in voltas:
        d, ls = dia(a["inicio"]) or dia(a["sessao"]), lic.setdefault(a["nome"], [])
        antes = sorted((l for l in ls if l[0] < d), key=lambda l: l[0])
        if antes and (antes[-1][1] is None or antes[-1][1] >= d - timedelta(days=15)):
            antes[-1][1] = d - um
        else:  # a volta de uma licença que as atas lidas não registram: fora desde o fim da licença anterior (ou desde antes)
            desde = antes[-1][1] + um if antes else INICIO_ATAS
            ls.append([desde, d - um, None])
            avisos.append(f"volta sem a licença nas atas lidas: {a['nome']} ({d}), fora do exercício desde {desde}")
    titulares, cadeiras = {}, {}
    for nome, ls in lic.items():
        juntas = []  # as licenças juntas (a que começa no dia seguinte ao fim de outra continua a mesma ausência)
        for i, f, _ in sorted(ls, key=lambda l: l[0]):
            if juntas and (juntas[-1][1] is None or i <= juntas[-1][1] + um):
                juntas[-1][1] = None if juntas[-1][1] is None or f is None else max(juntas[-1][1], f)
            else:
                juntas.append([i, f])
        ivs, d = [], INICIO_ATAS
        for i, f in juntas:
            if i > d:
                ivs.append((d, i - um))
            d = f + um if f else None
            if d is None:
                break
        if d is not None:
            ivs.append((d, None))
        titulares[nome] = ivs
        vagas = []  # para a cadeira do suplente, a licença que recomeça em até 15 dias é a mesma, menos quando a ata registra
        # a nova entrada do suplente nessa licença (ata 7013: Tony Brito fora de 07 a 10/08/2026, na volta de Sargento Reginauro)
        for i, f in juntas:
            reentra = any(a["ato"] in ("entra", "continua") and a.get("par") == nome
                          and i <= (dia(a["inicio"]) or dia(a["sessao"])) <= i + timedelta(days=30) for a in atos)
            if vagas and vagas[-1][1] is not None and i <= vagas[-1][1] + timedelta(days=16) and not reentra:
                vagas[-1][1] = f
            else:
                vagas.append([i, f])
        cadeiras[nome] = vagas
    eventos = [(f + um, 0, "fim", nome, "") for nome, vs in cadeiras.items() for i, f in vs if f]
    for a in atos:
        if a["ato"] in ("entra", "continua", "sai") and a["nome"] not in lic:
            eventos.append((dia(a["inicio"]) or dia(a["sessao"]), 1 if a["ato"] == "sai" else 2, a["ato"], a["nome"], a.get("par", "")))
    cadeira, ultima, suplentes = {}, {}, {}
    for d, _, ato, nome, par in sorted(set(eventos)):
        if ato == "fim":
            for s in [s for s, t in cadeira.items() if t == nome]:
                suplentes.setdefault(s, []).append((d, "sai"))
                ultima[s] = cadeira.pop(s)
        elif ato == "sai":
            suplentes.setdefault(nome, []).append((d, "sai"))
            ultima[nome] = cadeira.pop(nome, ultima.get(nome))
        else:
            cadeira[nome] = par if par in lic else cadeira.get(par, ultima.get(par)) if par else None
            suplentes.setdefault(nome, []).append((d, "entra"))
    return titulares, suplentes


def dias_dos_suplentes(meses, eventos, sem_posse=None):
    """Os dias em exercício de um suplente pelos meses da folha (`meses`: {AAAAMM}) e pelos atos das atas (`eventos`:
    [(dia, "entra" ou "sai")]): em cada sequência de meses seguidos na folha, o primeiro mês começa no dia da posse (o
    último ato do mês, se for de entrada) e o último acaba na véspera da saída (o último ato do mês, se for de saída). Os
    meses do meio ficam inteiros (a folha diz que a pessoa continuou), menos a saída seguida de nova entrada registrada
    nas atas, que é uma interrupção. Sem a posse nas atas, o primeiro mês começa no dia
    de `sem_posse` ({AAAAMM: dia}: o início da licença do titular que ninguém mais ocupou, como em Goiás), ou no dia 1º."""
    from calendar import monthrange
    from datetime import timedelta
    blocos, ivs = [], []
    for am in sorted(meses):
        if blocos and vc.mes_seguinte(blocos[-1][-1]) == am:
            blocos[-1].append(am)
        else:
            blocos.append([am])
    no_mes = lambda am: sorted((d, e) for d, e in eventos if d.year * 100 + d.month == am)
    for b in blocos:
        p, u = b[0], b[-1]
        de, ate = date(p // 100, p % 100, 1), date(u // 100, u % 100, monthrange(u // 100, u % 100)[1])
        ev = no_mes(p)
        if ev and ev[-1][1] == "entra" and (len(b) > 1 or ev[-1][0] <= ate):
            de = ev[-1][0]
        elif not any(e == "entra" for _, e in ev) and (sem_posse or {}).get(p):
            de = sem_posse[p]
        ev = no_mes(u)
        if ev and ev[-1][1] == "sai" and ev[-1][0] > de:
            ate = ev[-1][0] - timedelta(days=1)
        # no meio, a saída seguida de nova entrada registrada nas atas é uma interrupção (sem a nova entrada, a folha diz que
        # a pessoa continuou)
        dentro = sorted((d, e) for d, e in eventos if de < d <= ate)
        for (d1, e1), (d2, e2) in zip(dentro, dentro[1:]):
            if e1 == "sai" and e2 == "entra" and d2 > d1:
                ivs.append((de, d1 - timedelta(days=1)))
                de = d2
        ivs.append((de, ate))
    return ivs


def coletar():
    PASTA.mkdir(parents=True, exist_ok=True)
    try:
        comum.gravar_em_exercicio(PASTA, _em_exercicio(), CFG["vagas"], CFG["pagina"])
    except TempoEsgotado:
        raise
    except Exception as e:  # noqa: BLE001 — sem a lista, fica a que já estava gravada
        log(f"  Alece: a página de deputados não abriu ({type(e).__name__}); fica a lista de quem está em exercício já gravada")
    try:
        ler_atas()
    except TempoEsgotado:
        raise
    except Exception as e:  # noqa: BLE001 — sem as atas novas, ficam os atos já gravados
        log(f"  Alece: as atas não abriram ({type(e).__name__}); ficam os atos já gravados")
    folha, verba = [], []
    meses = _meses()
    for am in meses:
        dias = 5 if am >= meses[-2] else 3650
        linhas = list(csv.reader(io.StringIO(_texto(_csv("gestao-de-pessoas/pessoal", am, dias))), delimiter=";"))
        cab = next((i for i, l in enumerate(linhas) if l and normalizar_nome(l[0]).startswith("MATRICULA")), None)
        if cab is not None:
            col = {normalizar_nome(c): i for i, c in enumerate(linhas[cab])}
            for l in linhas[cab + 1:]:
                if len(l) < len(col) or normalizar_nome(l[col["CATEGORIA"]]) != "DEPUTADOS":
                    continue
                teto = next((i for k, i in col.items() if "TETO" in k), None)
                dec = next((i for k, i in col.items() if k.startswith("13")), None)
                folha.append({"ano": am // 100, "mes": am % 100, "matricula": l[col["MATRICULA"]].strip(), "nome": l[col["NOME"]].strip(),
                              "situacao": l[col["SITUACAO"]].strip(), "bruta": num(l[col["REMUNERACAO BRUTA"]]),
                              "abate_teto": num(l[teto]) if teto is not None else 0.0, "decimo": num(l[dec]) if dec is not None else 0.0})
        linhas = list(csv.reader(io.StringIO(_texto(_csv("despesas/verba-desempenho-parlamentar", am, dias))), delimiter=";"))
        cab = next((i for i, l in enumerate(linhas) if l and normalizar_nome(l[0]) == "DEPUTADO"), None)
        if cab is not None:
            for l in linhas[cab + 1:]:
                if len(l) < 7 or not l[0].strip():
                    continue
                verba.append({"ano": am // 100, "mes": am % 100, "deputado": " ".join(l[0].split()), "empenho": l[2].strip(), "descricao": " ".join(l[3].split()),
                              "cnpj_cpf": vc.mascarar(l[4]), "fornecedor": " ".join(l[5].split()), "valor": num(l[6])})
    gravar_csv(pd.DataFrame(folha).sort_values(["ano", "mes", "nome"]), PASTA / "folha_deputados.csv")
    gravar_csv(pd.DataFrame(verba).sort_values(["ano", "mes", "deputado", "empenho"]), PASTA / "vdp_empenhos.csv")
    log(f"  Alece: {len(folha)} contracheques de deputados e {len(verba)} empenhos da VDP desde {INICIO % 100:02d}/{INICIO // 100}")


# nomes da VDP que não batem com o nome de urna nem com o da folha (conferidos pelos meses em que aparecem)
APELIDOS_VDP = {"MISSIAS DIAS": "MANOEL MISSIAS BEZERRA", "MISSISAS DIAS": "MANOEL MISSIAS BEZERRA", "NIZO COSTA": "ANTONIO VALDENIZO DA COSTA",
                "CARMELO BOLSONARO": "CARMELO SILVEIRA CARNEIRO LEAO NETO"}

_TIPOS = [(r"REFEI|ALIMENTA", "Vale-refeição e vale-alimentação"), (r"COMBUST", "Combustível"), (r"LOCA[CÇ][AÃ]O DE VE[IÍ]C|VEICULO", "Locação de veículos"),
          (r"JUR[IÍ]DIC", "Consultoria jurídica"), (r"CONT[AÁ]B", "Consultoria contábil"), (r"CONSULTORIA|ASSESSORIA|PESQUISA", "Consultorias e assessorias"),
          (r"DIVULGA|PUBLICIDADE|M[IÍ]DIA|COMUNICA", "Divulgação e comunicação"), (r"ALUGUEL|LOCA[CÇ][AÃ]O DE IM[OÓ]VEL|ESCRIT[OÓ]RIO", "Escritório"),
          (r"TELEF|INTERNET", "Telefone e internet"), (r"GR[AÁ]FIC|IMPRESS", "Gráfica"), (r"PASSAGE|HOSPEDA|DI[AÁ]RIA", "Passagens e hospedagem")]


def _tipo(descricao):
    u = normalizar_nome(descricao)
    for rx, nome in _TIPOS:
        if re.search(rx, u):
            return nome
    return "Outras despesas"


def _achador(nomes_folha):
    """nome parlamentar (da VDP, das atas) -> {nome, urna, mat} da folha: pelo nome de urna, pelo nome civil, pelos apelidos
    conferidos ou, com erro de digitação ("SEGIO AGUIAR", "WALTER CAVACANTE"), pelo nome mais parecido, se for bem parecido."""
    import difflib
    aliases = {}
    for n, v in nomes_folha.items():
        aliases[n] = v
        if v["urna"]:
            aliases[normalizar_nome(v["urna"])] = dict(v, nome=v["urna"])
    for apelido, civil in APELIDOS_VDP.items():
        if normalizar_nome(civil) in nomes_folha:
            aliases[normalizar_nome(apelido)] = nomes_folha[normalizar_nome(civil)]
    chaves = list(aliases)

    def achar(nome):
        v = comum.achar(nome, aliases)
        if not v:
            perto = difflib.get_close_matches(normalizar_nome(nome), chaves, n=2, cutoff=0.85)
            if len(perto) == 1 or (len(perto) == 2 and aliases[perto[0]]["mat"] == aliases[perto[1]]["mat"]):
                v = aliases[perto[0]]
        return v
    return achar


def _pelas_atas(folha, achar, tse):
    """{matrícula: [(de, até)]} pelos atos das atas (exercicio_pelas_atas), para comum.por_dia_oficial, e os avisos. Os
    titulares pelos dias das licenças; os suplentes pelos meses da folha, com o dia da posse e o da saída nas pontas
    (dias_dos_suplentes). Sem o arquivo, ou com um nome que não se acha na folha e que tem ato desde 2025: ({}, [], motivo),
    e a gravação fica com a parte anterior do CE em assembleias.json (vereadores.comum.trava_cadeiras)."""
    arq = PASTA / "atas_atos.csv"
    if not arq.exists():
        return {}, [], "sem o arquivo dos atos das atas do plenário (atas_atos.csv)"
    avisos = []
    try:
        atos = pd.read_csv(arq, dtype=str).fillna("").to_dict("records")
        tit, sup = exercicio_pelas_atas(atos, avisos)
    except Exception as e:  # noqa: BLE001
        log(f"  Alece, atas: os atos não foram lidos ({type(e).__name__}: {e})")
        return {}, [], f"os atos das atas do plenário não foram lidos ({type(e).__name__})"
    meses = {int(m): set(g.ano * 100 + g.mes) for m, g in folha.groupby("matricula")}
    inicio, longe = date(INICIO // 100, INICIO % 100, 1), date(9999, 12, 31)
    exercicio, sem, sem_folha = {}, [], []
    for nome, ivs in tit.items():
        v = achar(nome)
        if v:
            exercicio[int(v["mat"])] = [(a, b or longe) for a, b in ivs]
        elif not any(a <= inicio and b is None for a, b in ivs):  # licença desde 2025
            (sem_folha if comum.achar(nome, tse) else sem).append(nome)
    sem_posse = _inicios_sem_posse(tit, sup, atos, meses, achar)
    for nome, ev in sup.items():
        v = achar(nome)
        if v and int(v["mat"]) not in exercicio:
            exercicio[int(v["mat"])] = dias_dos_suplentes(meses.get(int(v["mat"]), ()), ev, sem_posse.get(nome))
        elif not v and any(d > inicio for d, _ in ev):  # a saída em 01/01/2025 é de quem saiu em 2024
            (sem_folha if comum.achar(nome, tse) else sem).append(nome)
    if sem_folha:  # candidatos de 2022 que não estão na folha desde 2025 (a deputada que virou vice-prefeita, por exemplo)
        log(f"  Alece, atas: na ata, sem folha desde {INICIO % 100:02d}/{INICIO // 100}: {', '.join(sem_folha)}")
    if sem:
        return {}, [], f"nomes das atas do plenário sem deputado na folha: {', '.join(sem)}"
    return exercicio, avisos, ""


def _inicios_sem_posse(tit, sup, atos, meses, achar):
    """{suplente: {AAAAMM: dia}}: o suplente que entra na folha num mês sem o ato de posse nas atas começa no início da
    licença do titular que começou naquele mês e que nenhum outro suplente ocupou (Tin Gomes, em 02/2025, na licença de
    Fernando Santana, de 03/02). Só quando é uma licença e um suplente no mês; senão, o dia 1º."""
    from datetime import timedelta
    pares = [(a["par"], date.fromisoformat(a["inicio"] or a["sessao"])) for a in atos if a["ato"] in ("entra", "continua") and a["par"]]
    licencas = {}
    for nome, ivs in tit.items():
        for _, b in ivs:
            if b is None:
                continue
            s = b + timedelta(days=1)
            if s.day > 1 and not any(p == nome and abs((d - s).days) <= 30 for p, d in pares):
                licencas.setdefault(s.year * 100 + s.month, []).append(s)
    novos = {}
    for nome, ev in sup.items():
        v = achar(nome)
        ms = sorted(meses.get(int(v["mat"]), ())) if v else []
        for am in ms:
            if am > INICIO and (am - 1 if am % 100 > 1 else am - 89) not in ms and not any(e == "entra" and d.year * 100 + d.month == am for d, e in ev):
                novos.setdefault(am, []).append(nome)
    saida = {}
    for am, nomes in novos.items():
        if len(nomes) == 1 and len(licencas.get(am, [])) == 1:
            saida.setdefault(nomes[0], {})[am] = licencas[am][0]
    return saida


def _volta_depois_dos_dados(mandatos, exercicio, atual, ultimo_dado):
    """Quem está na lista de exercício de hoje e, pelas atas, volta da licença depois do último mês com dados (o período
    não chega aos meses da folha): um período aberto desde o dia da volta, para contar como no cargo hoje."""
    from calendar import monthrange
    a, m = divmod(int(ultimo_dado), 100)
    fim = date(a, m, monthrange(a, m)[1])
    abertos = {p["codigo"] for p in mandatos if not str(p["fim"] or "").strip()}
    for cod, no in (atual or {}).items():
        if no and cod not in abertos:
            volta = [i for i, f in exercicio.get(cod, ()) if i > fim and f == date(9999, 12, 31)]
            if volta:
                mandatos.append({"codigo": cod, "inicio": volta[0].isoformat(), "fim": ""})
    return mandatos


# o motivo da licença de quem esteve licenciado em todos os meses com dados, pelo texto da ata (o robô guarda só nome e datas)
MOTIVO_LICENCA = {"Oriel Filho": "para ser secretário de Estado"}  # ata 5562, de 02/03/2023: Secretaria da Pesca e Aquicultura


def _licenciado_o_tempo_todo(antes, mandatos, exercicio, avisos, obs=None, nomes=None):
    """Quem a folha paga e, pelas atas, esteve licenciado em todos os meses com dados (Oriel Filho, secretário de Estado
    desde 02/03/2023) não pode sumir: fica com o último período no cargo antes dos dados (a página diz quando saiu), e o
    salário da folha aparece em cada mês, com a observação em `obs` ({código: texto}; `nomes`: {código: nome parlamentar}).
    Sem nenhum dia no cargo nas atas lidas, ficam os meses na folha (e um aviso)."""
    from datetime import timedelta
    com = {p["codigo"] for p in mandatos}
    inicio = date(INICIO // 100, INICIO % 100, 1)
    for cod in sorted({p["codigo"] for p in antes} - com):
        ivs = [(a, b) for a, b in exercicio.get(cod, ()) if b < inicio]
        if ivs:
            mandatos.append({"codigo": cod, "inicio": ivs[-1][0].isoformat(), "fim": ivs[-1][1].isoformat()})
            if obs is not None:
                d = ivs[-1][1] + timedelta(days=1)
                motivo = MOTIVO_LICENCA.get((nomes or {}).get(cod, ""), "")
                obs[cod] = (f"Licenciado{' ' + motivo if motivo else ''} desde {_MESES_NOME[d.month - 1]} de {d.year}; "
                            "a folha da Alece continua pagando.")
        else:
            mandatos += [p for p in antes if p["codigo"] == cod]
            avisos.append(f"{cod}: sem nenhum dia no cargo nas atas lidas; ficam os meses na folha")
    return mandatos


def montar(tipos):
    arq_f = PASTA / "folha_deputados.csv"
    if not arq_f.exists():
        return None
    folha = pd.read_csv(arq_f, dtype={"matricula": str}).fillna("")
    vdp = pd.read_csv(PASTA / "vdp_empenhos.csv", dtype={"cnpj_cpf": str}).fillna("") if (PASTA / "vdp_empenhos.csv").exists() else pd.DataFrame()
    tse = comum.tse_2022(UF)
    partidos = comum.partido_2026(UF)
    ultimo = vc.ultimo_mes_fechado()
    ultimo_dado = int((folha.ano * 100 + folha.mes).max())
    ver, mandatos, nomes_folha = [], [], {}
    for mat, g in folha.groupby("matricula"):
        t = comum.achar(g.nome.iloc[-1], {normalizar_nome(v["nome"]): v for v in tse.values()}) or comum.achar(g.nome.iloc[-1], tse) or {}
        nome_civil = vc.titulo(t.get("nome") or g.nome.iloc[-1])  # o do TSE tem os acentos; o da folha, não
        nomes_folha[normalizar_nome(g.nome.iloc[-1])] = {"nome": g.nome.iloc[-1], "urna": t.get("urna", ""), "eleito": "eleito", "mat": mat}
        ver.append({"codigo": int(mat), "nome": vc.titulo(t["urna"]) if t.get("urna") else nome_civil, "nome_civil": nome_civil,
                    "partido": partidos.get(normalizar_nome(g.nome.iloc[-1]), ""), "genero": t.get("genero") or ("F" if feminino(nome_civil) else "M"),
                    "eleito": t.get("eleito", "") or ("suplente" if "SUPLENTE" in normalizar_nome(g.situacao.iloc[-1]) else ""), "pagina": CFG["pagina"]})
        for i, f in vc.periodos_de_meses(list(g.ano * 100 + g.mes), ultimo_dado):
            mandatos.append({"codigo": int(mat), "inicio": i, "fim": f})
    ganha = []
    for r in folha.itertuples():
        ganha.append({"ano": r.ano, "mes": r.mes, "codigo": int(r.matricula), "categoria": "salario", "valor": float(r.bruta) - float(r.abate_teto)})
        if r.decimo:
            ganha.append({"ano": r.ano, "mes": r.mes, "codigo": int(r.matricula), "categoria": "decimo_terceiro", "valor": float(r.decimo)})
    achar = _achador(nomes_folha)
    cod_vdp, sem = {}, []
    for dep in sorted(set(vdp.deputado)) if len(vdp) else []:
        v = achar(re.sub(r"^DEP\.?\s+", "", dep).strip(" ."))
        if v:
            cod_vdp[dep] = int(v["mat"])
        else:
            sem.append(dep)
    if sem:
        log(f"  Alece: VDP sem deputado da folha: {', '.join(sem)}")
    desp = vdp[vdp.deputado.isin(cod_vdp)].assign(codigo=lambda d: d.deputado.map(cod_vdp), tipo=lambda d: d.descricao.map(_tipo)) if len(vdp) else None
    lista, atual = comum.ler_em_exercicio(PASTA), None
    if lista:  # o licenciado que continua na folha do último mês: período aberto (recebe), fora do "no cargo"
        atual = comum.casar_em_exercicio(lista, ver, UF, APELIDOS_VDP)
        pagos = set(folha[folha.ano * 100 + folha.mes == ultimo_dado].matricula.astype(int))
        mandatos = comum.aplicar_hoje(mandatos, atual, ultimo_dado, pagos=pagos)
    # os dias no cargo pelas atas do plenário (licenças, posses, voltas e saídas); sem atas_atos.csv, ou com um nome das atas
    # que não se acha na folha, a montagem fica com os meses na folha e a gravação, com a parte anterior do CE (o motivo vai
    # para a situação: meta "_recusar", vereadores.comum.trava_cadeiras); sem parte anterior, entra a montagem pela folha
    exercicio, avisos, motivo = _pelas_atas(folha, achar, tse)
    if exercicio:
        # a VDP não é sinal de exercício: a Alece continua lançando a verba no nome do titular licenciado (secretário de
        # Estado, licença de saúde); ela fica com a pessoa, fora dos meses no cargo
        antes = mandatos
        mandatos = comum.por_dia_oficial(mandatos, exercicio, ultimo_dado, {}, avisos, "nas atas do plenário")
        mandatos = _volta_depois_dos_dados(mandatos, exercicio, atual, ultimo_dado)
        obs = {}
        mandatos = _licenciado_o_tempo_todo(antes, mandatos, exercicio, avisos, obs, {v["codigo"]: v["nome"] for v in ver})
    for a in avisos:
        log(f"  Alece, atas: {a}")
    cfg = dict(CFG, ultimo_mes=min(ultimo, ultimo_dado), fora_hoje=comum.fora_hoje(atual),
               lista_oficial=atual is not None)
    if exercicio:  # o licenciado continua na folha (secretário de Estado, licença de saúde): o salário fica, fora do cargo
        # os dias de cada licença e posse: a conferência conta dia a dia (oc_por_dia), nenhum dia acima das 46 cadeiras
        cfg.update(manter_pagos=True, pago_em_licenca=True, notas=NOTAS_ATAS + CFG["notas"][1:], historico_oficial=True, oc_por_dia=True,
                   obs=obs)
    r = vc.montar(cfg, tipos, pd.DataFrame(ver), pd.DataFrame(mandatos), ganha=pd.DataFrame(ganha),
                  despesas=desp[["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"]] if desp is not None else None)
    if motivo and r:  # pela folha, o licenciado voltaria ao cargo (53 para 46 cadeiras): fica a parte anterior do CE
        r[0]["_recusar"] = "no cargo sem as atas do plenário: " + motivo
    return r
