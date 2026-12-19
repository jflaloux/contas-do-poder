"""STF pela consulta oficial (Transparência, "Rendimentos da Folha"), só nos meses que o DadosJusBr não tem.

Fonte: https://egesp-portal.stf.jus.br/transparencia/rendimento_folha (o robots.txt pede que robôs não entrem, o que é uma
convenção e não lei: lemos com pausa, ver o README, "Robôs e robots.txt"). Para cada mês, os mesmos pedidos que a página faz:
- os tipos de folha do mês (/transparencia/tipos_folhas_referencia, o que a página pede ao escolher o mês e o ano);
- a lista de cada folha com o cargo efetivo de ministro (código 55; 20 por página), que traz ativos e aposentados: ficam só
  os de situação funcional MINISTRO, como na cópia do DadosJusBr (situação que não seja MINISTRO nem APOSENTADO MINISTRO
  para o mês);
- o "Mais Informações" de cada ministro (/transparencia/show_detalhes?id=), que a página abre por AJAX (por isso o pedido vai
  com o cabeçalho X-Requested-With, como o da página; sem ele, a consulta responde 422).
O detalhe tem as colunas do arquivo que o DadosJusBr guarda, de (A) a (S), com os mesmos nomes. Os descontos (H a M:
previdência, imposto, abate-teto, descontos diversos) não são guardados; do abate-teto, só se houve ou não, para a nota.
Os valores passam pela mesma conta da cópia do DadosJusBr (dadosjusbr.linhas_stf). Mês com mais de uma folha (a do 13º,
por exemplo): soma por ministro.

Por que complemento: o STF vem da cópia do DadosJusBr, que em 19/12/2026 ia até ago/2026, enquanto a consulta do STF já
mostrava nov/2026. Conferido em 19/12/2026: em ago/2026, os 10 ministros pela consulta têm os mesmos valores da cópia do
DadosJusBr. Os meses lidos aqui ficam em fontes.csv com o endereço da consulta; se o DadosJusBr publicar o mês depois, ele
fica com o que foi lido aqui (a não ser os 2 últimos meses do DadosJusBr, que ele relê).

Plano de queda: se a consulta falhar (fora do ar, 403, CAPTCHA, leiaute novo, folha que não vem inteira), o mês não entra,
ficam os meses do DadosJusBr, e o erro vai para a situação da fonte (judiciario/stf_oficial). Não insistir em 403 nem em
CAPTCHA.

Uso: python3 -m coleta.judiciario stf_oficial 60
"""
import html as html_lib
import json
import re
from datetime import datetime, timedelta

from ..config import CACHE
from ..util import _sessao, dormir, log, salvar_json, verificar_prazo
from ..vereadores.comum import ultimo_mes_fechado
from . import comum, dadosjusbr

SIGLA = "STF"
BASE = "https://egesp-portal.stf.jus.br/transparencia"
CONSULTA = f"{BASE}/rendimento_folha"
CARGO_MINISTRO = "55"  # cargo efetivo MINISTRO na lista da consulta
PAUSA = 2
MAX_PAGINAS = 5  # 20 por página; em ago/2026, 26 linhas com aposentados
# a folha normal do mês tem de trazer pelo menos estes ministros em exercício (são 11 cadeiras; 10 ou 11 na folha de out/2025
# a nov/2026): a folha normal vazia por erro deixaria o mês só com a complementar
MIN_MINISTROS = 8
# as folhas de cada mês lido aqui ({AAAAMM: [id_aux]}): a cada coleta, os tipos de folha desses meses são pedidos de novo, e o
# mês que ganhou uma folha (a complementar publicada depois) é lido de novo. Fica no cache (a fonte só roda no Mac); sem ele,
# os meses são lidos de novo.
FOLHAS_LIDAS = CACHE / "judiciario" / "stf_folhas_consulta.json"
NOTA = "consulta do STF (Rendimentos da Folha, detalhe de cada ministro), no mês que o DadosJusBr não tem"
MESES = {"JANEIRO": 1, "FEVEREIRO": 2, "MARCO": 3, "ABRIL": 4, "MAIO": 5, "JUNHO": 6, "JULHO": 7, "AGOSTO": 8,
         "SETEMBRO": 9, "OUTUBRO": 10, "NOVEMBRO": 11, "DEZEMBRO": 12}
# letra do detalhe -> nome da coluna no arquivo do STF (o mesmo da cópia do DadosJusBr). H, I, J, L e M são descontos
# (previdência, imposto, totais de descontos, descontos diversos): não são lidos. K (abate-teto) só serve para a nota.
COLUNAS = {"A": "Vencimentos / Subsídios", "B": "Vantagens Pessoais",
           "C": "Vantagens de natureza periódica/eventual ou relativas às lotações dos servidores",
           "D": "Exercício de cargo em comissão/função comissionada", "E": "Rendimento Bruto antes do teto constitucional",
           "F": "Total bruto após teto constitucional", "G": "Abono de Permanência", "K": "Abate teto", "N": "Férias",
           "O": "Gratificação natalina e antecipação", "P": "Auxílios e benefícios", "Q": "Indenizações",
           "R": "Exercícios Anteriores e licença prêmio convertida em pecúnia", "S": "Auxílio Moradia"}
SOMADA = "Remuneração Bruta após o teto constitucional somada com outras verbas"  # vem da lista, não do detalhe
# situação funcional na lista do cargo de ministro: True = entra (ministro em exercício), False = fica de fora. Em out/2025,
# dez/2025, jan/2026 e jul a nov/2026, só estas duas. Outra qualquer (inclusive vazia) para o mês: sem isso, uma folha com
# a situação nova ou vazia sumiria do mês como se fosse de aposentado (revisão de 12/2026).
SITUACOES = {"MINISTRO": True, "APOSENTADO MINISTRO": False}
# as colunas da lista até a que o robô lê (depois vêm o líquido, que não é lido, e as ações)
CABECALHO_LISTA = ["Matrícula", "Nome", "Cargo Efetivo", "Cargo Comissionado", "Nome da Função", "Nome da Unidade",
                   "Situação Funcional", SOMADA]


def _texto(x):
    return re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", " ", x))).strip()


def _mes_do_texto(t):
    """'Agosto/2026' -> 202608 (None se não achar)."""
    m = re.search(r"([A-Za-zçÇ]+)\s*/\s*(\d{4})", t or "")
    if not m or comum.normalizar_nome(m.group(1)) not in MESES:
        return None
    return int(m.group(2)) * 100 + MESES[comum.normalizar_nome(m.group(1))]


def _get(caminho, params=None, ajax=False):
    dormir(PAUSA)
    verificar_prazo()
    # os cabeçalhos do pedido AJAX da própria página: o detalhe é JavaScript (com "application/json" no Accept, dá 500) e
    # os tipos de folha, JSON
    cab = {"X-Requested-With": "XMLHttpRequest", "Accept": "application/json" if ajax == "json" else
           "text/javascript, application/javascript, */*; q=0.01"} if ajax else None
    r = _sessao().get(f"{BASE}/{caminho}", params=params, headers=cab, timeout=120)
    r.raise_for_status()  # 403 (bloqueio) para aqui: a fonte fica com falha e o site, com os meses do DadosJusBr
    t = r.content.decode("utf-8", "replace")
    if re.search(r"captcha", t, re.I):
        raise RuntimeError("a consulta do STF pediu CAPTCHA: a coleta para (não se contorna)")
    return t


def tipos(am):
    """[(id_aux, nome)] das folhas do mês ([] se o mês ainda não tem folha). Item que não é um tipo de folha para a coleta
    (leiaute novo): sem isso, o mês passaria por "sem folha"."""
    d = json.loads(_get("tipos_folhas_referencia", {"ano": am // 100, "mes": am % 100}, ajax="json") or "[]")
    saida = []
    for grupo in (d if isinstance(d, list) else [d]):
        for x in (grupo if isinstance(grupo, list) else [grupo]):
            if not isinstance(x, dict) or "id_aux" not in x:
                raise RuntimeError(f"STF: os tipos de folha de {am} vieram num formato novo ({str(x)[:80]})")
            saida.append((x["id_aux"], str(x.get("nme_folha") or "")))
    return saida


def ler_lista(html):
    """Uma página da lista: {ref (AAAAMM), total (de registros da folha), primeiro (número do primeiro registro da página),
    linhas: [{id, nome, situacao, somada}]}. O líquido não é lido.
    Para a coleta (RuntimeError) quando a página não é a lista que o robô conhece: sem a tabela, com outras colunas, com
    uma linha que o robô não reconhece, com "Mais Informações" fora das linhas, ou com a contagem ("Exibindo 1 - 20 de 26
    registros") que não bate com as linhas da página. Uma linha que o robô deixasse de ler sumiria do mês sem aviso (os
    ministros continuam os mesmos, só o valor diminui). Sem nenhuma linha, a consulta não mostra a contagem: total 0."""
    i = html.find("<tbody")
    if i < 0:
        raise RuntimeError("a lista do STF veio sem a tabela (o leiaute mudou?)")
    j = html.rfind("<thead", 0, i)
    cab = [c for c in (_texto(x) for x in re.findall(r"<th[^>]*>(.*?)</th>", html[j:i] if j >= 0 else "", re.S))
           if not c.startswith("Referência")]
    if [comum.normalizar_nome(c) for c in cab[:len(CABECALHO_LISTA)]] != [comum.normalizar_nome(c) for c in CABECALHO_LISTA]:
        raise RuntimeError(f"a lista do STF mudou de colunas: {cab[:len(CABECALHO_LISTA)]}")
    corpo = html[i: html.find("</tbody>", i)]
    trs = re.findall(r"<tr.*?</tr>", corpo, re.S)
    if not trs and re.sub(r"<tbody[^>]*>|\s", "", corpo):
        raise RuntimeError("a lista do STF tem conteúdo fora das linhas da tabela (o leiaute mudou?)")
    linhas = []
    for tr in trs:
        ident = re.search(r"show_detalhes\?id=(\d+)", tr)
        tds = [_texto(x) for x in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if not ident or len(tds) < len(CABECALHO_LISTA):
            raise RuntimeError(f"a lista do STF tem uma linha que o robô não reconhece (o leiaute mudou?): {' | '.join(tds)[:120]}")
        # colunas: matrícula, nome, cargo efetivo, cargo comissionado, função, unidade, situação, bruto somado, líquido, ações
        linhas.append({"id": ident.group(1), "nome": tds[1], "situacao": tds[6], "somada": comum.numero(tds[7])})
    if len(set(re.findall(r"show_detalhes\?id=(\d+)", html))) != len(linhas) or html.count("Mais Informações") != len(linhas):
        raise RuntimeError("a lista do STF tem \"Mais Informações\" fora das linhas da tabela (o leiaute mudou?)")
    ref = re.search(r"Referência:\s*([^<]+)", html)
    conta = re.search(r"Exibindo\s+(\d+)\s*-\s*(\d+)\s+de\s+(\d+)\s+registros?\b", html)
    if conta:
        primeiro, ultimo, total = (int(x) for x in conta.groups())
        if ultimo - primeiro + 1 != len(linhas):
            raise RuntimeError(f"a lista do STF diz registros {primeiro} a {ultimo} e tem {len(linhas)} linhas")
    elif linhas or "Exibindo" in html or "pagination" in html:
        raise RuntimeError("a lista do STF veio sem a contagem de registros (o leiaute mudou?)")
    else:  # a página sem nenhum registro: tabela vazia, sem contagem e sem paginação (conferido em ago/2026)
        primeiro, total = 0, 0
    return {"ref": _mes_do_texto(ref.group(1)) if ref else None, "total": total, "primeiro": primeiro, "linhas": linhas}


def ler_detalhe(js):
    """{coluna do arquivo: valor} e os dados do cabeçalho (Mês/Ano, Nome, Lotação, Situação Funcional, Cargo Efetivo) do
    "Mais Informações" (a resposta é um JavaScript que põe o HTML no modal). Os descontos não entram no resultado."""
    m = re.search(r'\.html\("(.*)"\)', js, re.S)
    if not m:
        raise RuntimeError("o detalhe do STF veio sem o conteúdo do modal (o leiaute mudou?)")
    s = re.sub(r"\\(.)", lambda g: {"n": "\n", "r": "", "t": " "}.get(g.group(1), g.group(1)), m.group(1))
    s = re.sub(r"<style.*?</style>|<script.*?</script>", "", s, flags=re.S)
    s = s[: s.find("Legenda")] if "Legenda" in s else s
    celulas = [c for c in (_texto(x) for x in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", s, re.S)) if c]
    d, pendentes, rotulo = {}, [], None
    cabecalho = {"Mês/Ano", "Situação Funcional", "Nome", "Lotação", "Cargo Efetivo"}
    for c in celulas:
        letra = re.match(r"^\(([A-Z])\)\s*(.+)$", c)
        if letra:
            pendentes.append((letra.group(1), letra.group(2).strip()))
            continue
        if pendentes and re.match(r"^-?R\$", c):
            l, nome = pendentes.pop(0)
            if l in COLUNAS:
                if comum.normalizar_nome(nome) != comum.normalizar_nome(COLUNAS[l]):
                    raise RuntimeError(f"o detalhe do STF mudou: ({l}) é '{nome}', e não '{COLUNAS[l]}'")
                d[COLUNAS[l]] = comum.numero(c)
            continue
        if rotulo:
            d[rotulo] = c
            rotulo = None
        elif c.rstrip(":") in cabecalho:
            rotulo = c.rstrip(":")
    faltam = [n for n in COLUNAS.values() if n not in d]
    if faltam:
        raise RuntimeError(f"o detalhe do STF veio sem as colunas {faltam}")
    return d


def mes(am, folhas=None):
    """As linhas do mês (um ministro por linha, somando as folhas do mês), pela consulta do STF. [] se o mês não tem folha.
    folhas: os tipos de folha do mês (sem ele, pedidos à consulta).
    Cada folha do mês tem de vir inteira: todos os registros que a própria consulta conta, página por página, cada uma
    começando logo depois da anterior. Página repetida, fora de ordem, com total diferente ou que para antes do fim, mês sem
    a folha normal ou com menos de MIN_MINISTROS ministros nela: a coleta para (RuntimeError), o mês não entra e ficam os
    meses do DadosJusBr (em 12/2026, numa simulação da revisão, a folha complementar com leiaute novo sumia sem erro e o mês
    entrava só com a folha normal)."""
    folhas = tipos(am) if folhas is None else folhas
    if not folhas:
        return []
    normais = [i for i, nome in folhas if "NORMAL" in comum.normalizar_nome(nome)]
    if len(normais) != 1:
        raise RuntimeError(f"STF {am}: {len(normais)} folhas normais entre os tipos de folha ({[n for _, n in folhas]})")
    por, na_normal = {}, 0
    for id_aux, nome_folha in folhas:
        vistos, total = set(), None
        for pagina in range(1, MAX_PAGINAS + 1):
            params = {"utf8": "✓", "q[ano_eq]": am // 100, "q[mes_eq]": am % 100, "q[id_aux_eq]": id_aux,
                      "q[cdg_cargo_efetivo_in][]": ["", CARGO_MINISTRO], "page": pagina}
            pg = ler_lista(_get("rendimento_folha", params))
            if pg["ref"] != am:
                raise RuntimeError(f"STF: a lista pedida para {am} veio com a referência {pg['ref']}")
            if total is None:
                total = pg["total"]
            elif pg["total"] != total:
                raise RuntimeError(f"STF {am}, {nome_folha}: o total de registros mudou de {total} para {pg['total']} na página {pagina}")
            if total == 0:
                break  # folha sem ministro
            if pg["primeiro"] != len(vistos) + 1 or any(x["id"] in vistos for x in pg["linhas"]):
                raise RuntimeError(f"STF {am}, {nome_folha}: a página {pagina} começa no registro {pg['primeiro']} e não "
                                   f"continua a anterior ({len(vistos)} lidos de {total})")
            for x in pg["linhas"]:
                vistos.add(x["id"])
                situacao = comum.normalizar_nome(x["situacao"])
                if situacao not in SITUACOES:
                    raise RuntimeError(f"STF {am}, {nome_folha}: {x['nome']} com a situação funcional '{x['situacao']}', que o "
                                       f"robô não conhece (só {', '.join(SITUACOES)})")
                if not SITUACOES[situacao]:
                    continue  # aposentados
                na_normal += id_aux == normais[0]
                d = ler_detalhe(_get("show_detalhes", {"id": x["id"]}, ajax=True))
                if _mes_do_texto(d.get("Mês/Ano")) != am:
                    raise RuntimeError(f"STF: o detalhe de {x['nome']} para {am} veio com o mês {d.get('Mês/Ano')}")
                p = por.setdefault(comum.normalizar_nome(x["nome"]), {
                    "Nome": d.get("Nome") or x["nome"], "Lotação": d.get("Lotação", ""), "Situação Funcional": x["situacao"],
                    "Cargo Efetivo": d.get("Cargo Efetivo", ""), SOMADA: 0.0, **{c: 0.0 for c in COLUNAS.values()}})
                p[SOMADA] = round(p[SOMADA] + x["somada"], 2)
                for c in COLUNAS.values():
                    p[c] = round(p[c] + d[c], 2)
                if len(folhas) > 1:
                    log(f"  STF {am}: {x['nome']} na folha {nome_folha}")
            if len(vistos) >= total:
                break
        if len(vistos) != total:
            raise RuntimeError(f"STF {am}, {nome_folha}: {len(vistos)} registros lidos de {total} (mais de {MAX_PAGINAS} páginas?)")
    if na_normal < MIN_MINISTROS:
        raise RuntimeError(f"STF {am}: a folha normal veio com {na_normal} ministros em exercício (mínimo {MIN_MINISTROS})")
    return dadosjusbr.linhas_stf(am, list(por.values()), CONSULTA, NOTA, grupo="Consulta do STF")


def _folhas_lidas():
    try:
        return json.loads(FOLHAS_LIDAS.read_text(encoding="utf-8")) if FOLHAS_LIDAS.exists() else {}
    except (OSError, ValueError):
        return {}


def coletar():
    """Os meses de INICIO até o último mês fechado que o DadosJusBr não tem e que a consulta ainda não deu; dos lidos aqui,
    os 2 últimos de novo, se a leitura tem mais de 3 dias, e qualquer um que ganhou um tipo de folha desde a leitura (a
    complementar publicada depois: um pedido por mês, só os tipos de folha)."""
    fontes = comum.ler_fontes(SIGLA)
    lidos = {int(x["ano_mes"]): x for x in fontes if int(x.get("pessoas") or 0) > 0}
    try:
        disp = set(dadosjusbr.disponiveis(SIGLA))
    except Exception as e:  # noqa: BLE001 — sem a lista do DadosJusBr, vale o que já foi lido
        log(f"  STF (oficial): a lista do DadosJusBr não abriu ({type(e).__name__}); só os meses que faltam no arquivo")
        disp = set()
    ate = ultimo_mes_fechado()
    nossos = sorted(m for m, x in lidos.items() if "stf.jus.br" in (x.get("url") or ""))
    limite = (datetime.now() - timedelta(days=comum.DIAS_RELER)).strftime("%Y-%m-%dT%H:%M")
    refazer = {m for m in nossos[-2:] if (lidos[m].get("lido_em") or "") < limite}
    fazer = [m for m in comum.meses(comum.INICIO, ate) if m not in disp and (m not in lidos or m in refazer)]
    registro = _folhas_lidas()
    tipos_do_mes = {}
    for m in nossos:
        if m in disp or m in fazer:
            continue
        tipos_do_mes[m] = tipos(m)
        if sorted(str(i) for i, _ in tipos_do_mes[m]) != registro.get(str(m)):
            log(f"  STF {m}: os tipos de folha mudaram desde a leitura ({registro.get(str(m))} -> "
                f"{[n for _, n in tipos_do_mes[m]]}); o mês é lido de novo")
            fazer.append(m)
    fazer = sorted(set(fazer))
    linhas, lidos_agora = [], []
    try:
        for am in fazer:
            folhas = tipos_do_mes.get(am) or tipos(am)
            ls = mes(am, folhas)
            if not ls:
                continue
            linhas += ls
            lidos_agora.append({"ano_mes": am, "pessoas": len(ls), "url": CONSULTA})
            registro[str(am)] = sorted(str(i) for i, _ in folhas)
    finally:
        n = comum.gravar(SIGLA, linhas, lidos_agora)
        if n:
            salvar_json(FOLHAS_LIDAS, dict(sorted(registro.items())))
        if lidos_agora:
            log(f"  STF pela consulta oficial: {len(lidos_agora)} meses ({', '.join(str(x['ano_mes']) for x in lidos_agora)}), {n} linhas")
    return n
