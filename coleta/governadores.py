"""Governadores e vice-governadores dos 27 estados: o salário (subsídio) de cada cargo, quem o ocupa e se dá para
conferir na folha de pagamento do Estado.

Não há uma fonte nacional com o salário dos governadores: cada Assembleia Legislativa fixa o do seu estado, por lei
(ou decreto legislativo), e cada Estado publica a folha de pagamento no seu portal, cada um de um jeito. Por isso a
base é um arquivo mantido à mão, dados/governadores/governadores.json, com a fonte de cada valor:

- "subsidio": uma linha por valor, com o cargo (gov, vice, sec), o mês em que passou a valer (desde: "AAAA-MM", ou
  "AAAA-MM-DD" quando a lei vale a partir de um dia no meio do mês, como a da posse), o valor bruto, a norma e o link da
  fonte, e a confiança (o "desde" é o do valor, segundo a norma, mesmo que seja anterior ao começo dos nossos dados: a
  linha de uma lei que só prorroga o valor anterior, ou da mesma lei conferida num ano novo, entra com o "desde" dela, e o
  site mostra como começo do valor o "desde" da primeira de uma sequência de linhas do mesmo cargo com o mesmo valor;
  "comeco_nao_confirmado": true na primeira linha quando as normas que lemos não mostram desde quando o valor vale: o
  "desde" fica o da norma citada, e o site não escreve "desde"):
    lei        o valor está no texto da lei ou do decreto legislativo;
    folha      o valor foi conferido na folha de pagamento do Estado;
    tabela     o valor está na tabela oficial de remuneração dos cargos (sem a lei);
    calculado  cálculo nosso a partir da lei (um reajuste em %, ou uma porcentagem do subsídio do governador);
    imprensa   não achamos a lei nem a folha: é o valor informado pela imprensa.
- "ocupantes": quem foi governador, vice ou governador em exercício desde 2023, com as datas (e o nome civil, que
  ajuda a achar a foto, e "fem" para as mulheres: "governadora").
- "folha": se a folha nominal do Estado abriu para o nosso robô, e o que ela mostrou.
- "notas": o que for preciso explicar sobre o estado. Nota sobre quem está no cargo, no presente, nunca fica solta (na
  posse, passaria para quem entra): ou tem prazo ({"texto", "ate"}, com a versão no passado em {"texto", "de"} no dia
  da troca), ou fica presa à pessoa ({"texto", "ocupante"}). Solta, só o que vale para o cargo (testes_posse confere).

Para atualizar: quando sair uma lei nova, acrescente uma linha em "subsidio"; quando mudar o governador, feche a linha
dele em "ocupantes" (ate) e abra outra. Este robô confere o arquivo, escolhe o valor em vigor e gera
site/dados/governadores.json.

Quem está no cargo é decidido pela data: de "de" (inclusive) até "ate" (exclusive; no dia da troca o cargo já é de quem
entra). Na linha de quem saiu, "ate_so_mes" (verdadeiro) faz o site mostrar a saída só com o mês ("am" em "oc"), quando
nenhuma fonte que o site possa mostrar dá o dia (o "ate" fica, porque a montagem precisa de uma data); "fonte" é o link
do ato oficial da troca (renúncia, termo de assunção), que vai para o site em "u". Uma troca já marcada (a posse dos eleitos em 06/01/2027, EC 111/2021) entra antes do dia: quem sai fica com
"ate" no futuro e quem entra, com "de" no futuro. Até a posse, o site recebe quem entra só no bloco "el" (a página do
estado mostra o eleito numa linha); "oc", "gov", "vice" e "v" continuam como no dia em que o arquivo foi gerado. O bloco
"el" traz também "oc", "gov", "vice" e "v" como ficam no dia da posse, para o site trocar pela data sem esperar a rodada. As fotos vêm da candidatura de 2022 no TSE (dados abertos, licença Creative Commons
Atribuição) ou, sem ela, do Wikimedia Commons (licença livre), como as do governo federal.
"""
import json
import re
from datetime import date, datetime

from .config import DADOS, RAIZ
from .util import TempoEsgotado, gravar_json, hoje_brasil, log, normalizar_nome

ARQUIVO = DADOS / "governadores" / "governadores.json"
SAIDA = RAIZ / "site" / "dados" / "governadores.json"
FOTOS = RAIZ / "site" / "fotos"
CONFIANCAS = {"lei", "folha", "tabela", "calculado", "imprensa"}
SITUACOES = {"aberta", "painel", "token", "bloqueada", "suspensa", "nao_testada", "captcha", "navegador"}
DESDE_PARCIAL = 202701  # marca de mês parcial (entrada ou saída no meio do mês) a partir da posse de 06/01/2027
UFS = {"AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO", "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI", "PR", "RJ", "RN",
       "RO", "RR", "RS", "SC", "SE", "SP", "TO"}


def _mes(aaaa_mm):
    a, m = aaaa_mm.split("-")[:2]
    return int(a) * 100 + int(m)


def _ordem(o):
    return o["de"], {"gov": 0, "exercicio": 0, "vice": 1}[o["cargo"]]


def no_cargo(o, dia):
    """No cargo no dia (AAAA-MM-DD): de "de" (inclusive) até "ate" (exclusive: no dia da troca, o cargo já é de quem
    entra, como na posse em 06/01/2027)."""
    return o["de"] <= dia and (not o.get("ate") or dia < o["ate"])


def _no_dia(ocupantes, dia, cargos):
    return [o for o in ocupantes if o["cargo"] in cargos and no_cargo(o, dia)]


def _notas(e, dia):
    """As notas que valem no dia (AAAA-MM-DD). Nota com prazo: {"texto", "de", "ate"} (o que está no presente e deixa
    de valer numa troca, como "governa em exercício" ou "o cargo de vice está vago"; a versão no passado entra com "de"
    no dia da troca); nota presa à pessoa: {"texto", "ocupante"} (sobre quem está no cargo, como "a governadora recebe
    auxílio-alimentação"), que vale só enquanto essa pessoa está no cargo (governador, vice ou em exercício); sem prazo
    nem pessoa: o texto, que vale para o cargo, seja quem for (o valor da lei, por exemplo)."""
    def vale(n):
        if isinstance(n, str):
            return True
        if n.get("ocupante") and not any(o["nome"] == n["ocupante"] for o in _no_dia(e["ocupantes"], dia, ("gov", "vice", "exercicio"))):
            return False
        return (not n.get("de") or n["de"] <= dia) and (not n.get("ate") or dia < n["ate"])
    return [n if isinstance(n, str) else n["texto"] for n in e.get("notas") or [] if vale(n)]


def _obs(o, dia):
    """{"obs": ...} de uma linha de ocupantes no dia (ou nada). Observação no presente ("segue no cargo", "governador em
    exercício") tem a versão no passado em "obs_depois", que vale do dia da saída ("ate") em diante."""
    saiu = bool(o.get("ate") and o["ate"] <= dia)
    texto = (o.get("obs_depois") if saiu else None) or o.get("obs")
    return {"obs": texto} if texto else {}


def _mandato(ocupantes, o):
    """Início do tempo seguido no cargo de quem ocupa a linha `o` (linhas seguidas da mesma pessoa no mesmo cargo, como
    a do reeleito, contam juntas)."""
    de = o["de"]
    while True:
        antes = next((x for x in ocupantes if x["nome"] == o["nome"] and x["cargo"] == o["cargo"] and x.get("ate") == de), None)
        if not antes:
            return de
        de = antes["de"]


def _dias_no_mes(o, am):
    """(dias do ocupante `o` no cargo no mês AAAAMM, dias do mês): "de" conta, "ate" não (a troca é no dia)."""
    import calendar
    ano, mes = am // 100, am % 100
    n = calendar.monthrange(ano, mes)[1]
    ini, fim = date(ano, mes, 1), date(ano, mes, n)
    de = max(ini, date.fromisoformat(o["de"]))
    ate = min(fim, date.fromordinal(date.fromisoformat(o["ate"]).toordinal() - 1)) if o.get("ate") else fim
    return max(0, (ate - de).days + 1), n


def _recebe(e, dia, chefe, serie=None):
    """O "recebe" do estado (quem recebe por outro órgão ou outro cargo, no lugar do subsídio) só vale para a pessoa que
    ele cita ("ocupante") e no tempo seguido no cargo em que isso foi visto ("desde" ou "mes"): quem entra depois, mesmo
    no mesmo estado, não herda. O "recebe" incerto ("incerto": não sabemos se a pessoa recebe o subsídio do cargo ou o do
    cargo de origem, como o presidente da Assembleia de Alagoas em exercício) sai quando a folha do Estado (`serie`, de
    _serie) mostra a pessoa recebendo o subsídio de governador num mês a partir do "desde" até o dia: o pago no mês (o
    salário, onde a folha o separa; senão, o recebido sem 13º e férias) chega a 90% do subsídio do cargo proporcional aos
    dias no exercício naquele mês (no mês inteiro, 90% do subsídio). Os 90% cobrem a folha que conta o mês como de 30 dias
    ou um dia a menos: em dezembro, com 26 dias no cargo (de 06 a 31), passam 26/31, 25/30 e 26/30 do subsídio; num mês de 31
    dias, um dia a menos passa a partir de 8 dias no cargo. Um pagamento abaixo disso (uma diferença, poucos dias) não basta:
    o aviso fica, e o log pede para conferir."""
    r = e.get("recebe")
    if not r or not chefe or r.get("ocupante") != chefe["nome"]:
        return None
    visto = r.get("desde") or (f"{r['mes']}-01" if r.get("mes") else None)
    if visto and not (_mandato(e["ocupantes"], chefe) <= visto <= dia):
        return None
    if r.get("incerto") and visto:
        for l in serie or []:
            if not (l[1] == "gov" and l[2] is not None and e["ocupantes"][l[2]]["nome"] == chefe["nome"]
                    and _mes(visto) <= l[0] <= _mes(dia)):
                continue
            pago = l[4] if l[4] is not None else (l[3] or 0) - (l[5] or 0) - (l[6] or 0)
            lei = _vigente(e.get("subsidio") or [], "gov", l[0])
            dias, n = _dias_no_mes(chefe, l[0])
            if lei and dias and pago >= 0.9 * lei["valor"] * dias / n:
                return None
            if pago > 0:
                log(f"Governadores: {e.get('uf', '?')}: a folha de {l[0] % 100:02d}/{l[0] // 100} traz {_br(pago)} para {chefe['nome']}, "
                    f"abaixo de 90% do subsídio pelos {dias} dias no exercício; o aviso de que não sabemos o que recebe fica (conferir)")
    return r


def como_planejado(estados):
    """Os estados com a posse de 06/01/2027 como planejada. Um estado segurado (rotina/segurar_posse.py: a posse atrasou ou
    ficou sem data) guarda em "posse_segurada" as linhas de "ocupantes" e as notas de antes; os outros vêm como estão. A
    montagem usa as linhas que estão valendo e só lê o dia novo de "posse_segurada" (nota_segurada)."""
    return [{**{k: v for k, v in e.items() if k != "posse_segurada"}, "ocupantes": s["ocupantes"], "notas": s["notas"]}
            if (s := e.get("posse_segurada")) else e for e in estados]


def nota_segurada(e, nota):
    """A nota da folha (folhas_estaduais.NOTAS, no código) que diz "até a posse de 06/01/2027": no estado segurado, com o dia
    novo ou, sem data, sem dia nenhum."""
    if "posse_segurada" not in e:
        return nota
    dia = e["posse_segurada"]["dia"]
    return nota.replace("a posse de 06/01/2027", f"a posse de {dia[8:]}/{dia[5:7]}/{dia[:4]}" if dia else "a posse do governador eleito em 2026")


def _dias_a_conferir(ocupantes, hoje):
    """Hoje e cada dia de troca já marcado no futuro (posse de quem ainda vai entrar)."""
    return [hoje, *sorted({o["de"] for o in ocupantes if o["de"] > hoje})]


def _conferir(estados, hoje=None):
    """Erros de preenchimento do arquivo à mão (a publicação para se houver algum). Um governador (ou governador em
    exercício) e no máximo um vice no cargo hoje e em cada troca já marcada no futuro."""
    hoje = (hoje or hoje_brasil()).isoformat()
    erros = []
    if {e["uf"] for e in estados} != UFS:
        erros.append(f"estados faltando ou a mais: {sorted(UFS ^ {e['uf'] for e in estados})}")
    for e in estados:
        uf = e["uf"]
        if not any(s["cargo"] == "gov" for s in e["subsidio"]):
            erros.append(f"{uf}: sem subsídio do governador")
        for s in e["subsidio"]:
            if s["cargo"] not in ("gov", "vice", "sec") or s["confianca"] not in CONFIANCAS:
                erros.append(f"{uf}: cargo ou confiança inválidos em {s}")
            if not re.match(r"^\d{4}-\d{2}(-\d{2})?$", s["desde"]) or not 8000 <= s["valor"] <= 50000:
                erros.append(f"{uf}: data ou valor estranhos em {s}")
            if not str(s.get("fonte") or "").startswith("http"):
                erros.append(f"{uf}: sem link da fonte em {s}")
            if s.get("comeco_nao_confirmado", True) is not True:
                erros.append(f"{uf}: \"comeco_nao_confirmado\" só pode ser true (ou ficar de fora) em {s}")
        for o in e["ocupantes"]:
            if o["cargo"] not in ("gov", "vice", "exercicio") or not re.match(r"^\d{4}-\d{2}-\d{2}$", o["de"]):
                erros.append(f"{uf}: ocupante com cargo ou data inválidos: {o}")
            elif o.get("ate") and (not re.match(r"^\d{4}-\d{2}-\d{2}$", o["ate"]) or o["ate"] < o["de"]):
                erros.append(f"{uf}: ocupante com data de saída inválida: {o}")
            elif o.get("obs_depois") and not (o.get("ate") and o.get("obs")):
                erros.append(f"{uf}: ocupante com \"obs_depois\" sem \"obs\" ou sem \"ate\": {o['nome']}")
            elif o.get("ate_so_mes") and not o.get("ate"):
                erros.append(f"{uf}: ocupante com \"ate_so_mes\" sem \"ate\": {o['nome']}")
            elif o.get("fonte") and not str(o["fonte"]).startswith("https://"):
                erros.append(f"{uf}: ocupante com \"fonte\" que não é um link https: {o['nome']}")
        if any(e2 for e2 in erros if e2.startswith(f"{uf}: ocupante")):
            continue
        for dia in _dias_a_conferir(e["ocupantes"], hoje):
            quando = "hoje" if dia == hoje else f"em {dia[8:]}/{dia[5:7]}/{dia[:4]}"
            chefes = _no_dia(e["ocupantes"], dia, ("gov", "exercicio"))
            if len(chefes) != 1:
                erros.append(f"{uf}: {len(chefes)} governadores no cargo {quando} (deve ser 1)")
            if len(_no_dia(e["ocupantes"], dia, ("vice",))) > 1:
                erros.append(f"{uf}: mais de um vice no cargo {quando}")
        if e["folha"]["situacao"] not in SITUACOES:
            erros.append(f"{uf}: situação da folha inválida")
        r = e.get("recebe")
        if r and r.get("ocupante") not in {o["nome"] for o in e["ocupantes"] if o["cargo"] in ("gov", "exercicio")}:
            erros.append(f"{uf}: \"recebe\" sem \"ocupante\" (o nome de quem recebe por outro órgão, em ocupantes)")
        for n in e.get("notas") or []:
            if isinstance(n, dict) and (not n.get("texto") or any(n.get(k) and not re.match(r"^\d{4}-\d{2}-\d{2}$", n[k])
                                                                  for k in ("de", "ate"))):
                erros.append(f"{uf}: nota com texto ou data inválidos: {n}")
            elif isinstance(n, dict) and n.get("ocupante") and n["ocupante"] not in {o["nome"] for o in e["ocupantes"]}:
                erros.append(f"{uf}: nota presa a quem não está em ocupantes: {n['ocupante']}")
    return erros


def _vigente(subsidio, cargo, ate):
    """A linha de "subsidio" em vigor em `ate`: um dia ("AAAA-MM-DD") ou um mês (AAAAMM, até o último dia dele, para as contas
    da folha). "desde" é o mês ("2027-01") ou, quando a lei vale a partir de um dia no meio do mês (a posse), o dia
    ("2027-01-06"): antes dele, vale o valor anterior."""
    dia = ate if isinstance(ate, str) else f"{ate // 100}-{ate % 100:02d}-31"
    xs = sorted((s for s in subsidio if s["cargo"] == cargo and (s["desde"] + "-01")[:10] <= dia), key=lambda s: s["desde"])
    return xs[-1] if xs else None


def _br(v):
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _slug(nome):
    return re.sub(r"[^a-z0-9]+", "-", normalizar_nome(nome).lower()).strip("-")


def _do_estado(e):
    """Todas as pessoas do estado no formato do site, inclusive as do bloco "el" (quem toma posse na próxima troca)."""
    el = e.get("el") or {}
    return [o for o in (e["gov"], e["vice"], *e["oc"], el.get("gov"), el.get("vice"), *el.get("oc", [])) if o]


def _tem_foto(o):
    return any((FOTOS / f"{fid}.webp").exists() for fid in [o["id"], *o.get("rel", [])])


def _fotos(estados, baixar):
    """Foto de cada pessoa que foi governador, vice ou governador em exercício desde 2023 (a candidatura de 2022 no TSE
    ou o Wikimedia Commons, com licença livre). Sem foto própria, vale a da outra página da mesma pessoa no site (rel).
    Os eleitos em 2026 que ainda não têm nenhuma dessas (nem pela outra página) ficam com a foto da candidatura de 2026
    no TSE (licença Creative Commons Atribuição; só a foto, nada mais do arquivo de 2026; decisão de 18/12/2026)."""
    from . import fotos as F
    pessoas = [o for e in estados for o in _do_estado(e)]
    unicas = {}
    for o in pessoas:
        unicas.setdefault(o["id"], o)
    if baixar:
        # primeiro a foto da candidatura de 2022 no TSE (governador, vice, senador, deputado: quem assumiu depois também
        # foi candidato a alguma coisa em 2022), pelo nome civil ou de urna exato; o resto, no Commons
        from . import fotos_tse
        novas = 0
        for e in estados:
            daqui = {o["id"]: o for o in _do_estado(e)}
            faltam = [{"id": o["id"], "n": o["n"], "nc": o.get("nc")} for o in daqui.values() if not (FOTOS / f"{o['id']}.webp").exists()]
            if faltam:
                try:
                    novas += fotos_tse.por_nome(2022, e["uf"], faltam, ("3", "4", "5", "6", "7", "8"))
                except TempoEsgotado:
                    raise
                except Exception as ex:  # noqa: BLE001 — foto é opcional
                    log(f"  fotos do TSE ({e['uf']}): {ex}")
        if novas:
            log(f"  {novas} fotos novas de governadores e vices (candidatura de 2022 no TSE)")
        antigo = F.CARGO_OK
        F.CARGO_OK = re.compile(r"govern|vice|prefeit|deputad|senad|mayor|member of", re.I)
        try:
            novas = F._governo_commons([{"id": o["id"], "nome": o["n"], "nome_civil": o.get("nc"), "casa": "executivo"} for o in unicas.values()
                                        if not (FOTOS / f"{o['id']}.webp").exists()], limite=60)
            if novas:
                log(f"  {novas} fotos novas de governadores e vices (Wikimedia Commons)")
        except TempoEsgotado:
            raise
        except Exception as ex:  # noqa: BLE001 — foto é opcional
            log(f"  Fotos dos governadores: {ex}")
        finally:
            F.CARGO_OK = antigo
        novas = 0
        for e in estados:
            el = e.get("el") or {}
            faltam = {o["id"]: {"id": o["id"], "n": o["n"], "nc": o.get("nc")} for o in (el.get("gov"), el.get("vice"))
                      if o and not _tem_foto(o)}
            if faltam:
                try:
                    novas += fotos_tse.por_nome(2026, e["uf"], list(faltam.values()), ("3", "4"))
                except TempoEsgotado:
                    raise
                except Exception as ex:  # noqa: BLE001 — foto é opcional
                    log(f"  fotos do TSE de 2026 ({e['uf']}): {ex}")
        if novas:
            log(f"  {novas} fotos novas de eleitos em 2026 (candidatura de 2026 no TSE)")
    creditos = json.loads(F.CREDITOS.read_text(encoding="utf-8")).get("fotos", {}) if F.CREDITOS.exists() else {}
    for o in pessoas:
        # a própria foto ou, sem ela, a da outra página da mesma pessoa (deputado, prefeito...)
        for fid in [o["id"], *o.get("rel", [])]:
            if (FOTOS / f"{fid}.webp").exists():
                o["f"] = f"fotos/{fid}.webp"
                c = creditos.get(fid)
                if c:
                    o["fc"] = {"a": c.get("autor"), "l": c.get("licenca"), "u": c.get("pagina")}
                break


# ---------------------------------------------------------------- a mesma pessoa em outra página do site
_OUTRAS = ("dados.json", "assembleias.json", "prefeituras.json", "camaras.json")
_indice_outras = None


def _relacionados(uf, o):
    """Ids das outras páginas da mesma pessoa no site (deputado federal, senador, ministro, deputado estadual, prefeito,
    vereador, antes ou depois): o mesmo nome (de urna, civil ou da folha) no mesmo estado. Página sem estado (governo
    federal): só pelo nome civil. Cada página mostra o que a pessoa recebeu naquele cargo; nada é somado duas vezes."""
    global _indice_outras
    if _indice_outras is None:
        _indice_outras = {}
        for nome_arq in _OUTRAS:
            arq = RAIZ / "site" / "dados" / nome_arq
            if not arq.exists():
                continue
            for p in json.loads(arq.read_text(encoding="utf-8")).get("p", []):
                if p.get("k") == "j":  # a página "tudo junto" já liga os cargos separados
                    continue
                for nm, civil in ((p.get("n"), False), (p.get("nc"), True)):
                    if nm:
                        _indice_outras.setdefault(normalizar_nome(nm), []).append((p["id"], p.get("uf"), civil))
    achou = []
    for nm, civil in ((o.get("nome"), False), (o.get("folha_nome"), True), (o.get("civil"), True)):
        for pid, puf, pcivil in _indice_outras.get(normalizar_nome(nm or ""), []) if nm else []:
            if (puf == uf or (not puf and civil and pcivil)) and pid not in achou:
                achou.append(pid)
    return achou


# ---------------------------------------------------------------- mês a mês, pela folha do Estado (coleta/folhas_estaduais)
def _tokens(nome):
    return {w for w in normalizar_nome(nome or "").split() if len(w) > 2 and w not in ("DOS", "DAS", "DE", "DA", "DO")}


def _quem(e, tp, aaaamm, nome_folha):
    """Ocupante (do arquivo curado) de uma linha da folha: o do mesmo cargo naquele mês (ou vizinho), com o nome mais
    parecido. Devolve o índice em e["ocupantes"] ou None."""
    cargos = ("gov", "exercicio") if tp == "gov" else ("vice",)
    tok = _tokens(nome_folha)
    melhor = None
    for folga in (0, 1):
        for i, o in enumerate(e["ocupantes"]):
            if o["cargo"] not in cargos:
                continue
            de = _mes(o["de"])
            ate = _mes(o["ate"]) if o.get("ate") else 999912
            if not (_menos(de, folga) <= aaaamm <= _mais(ate, folga)):
                continue
            nota = len(tok & (_tokens(o.get("folha_nome")) | _tokens(o.get("civil")) | _tokens(o["nome"])))
            if melhor is None or nota > melhor[0]:
                melhor = (nota, i)
        if melhor and melhor[0] > 0:
            return melhor[1]
    return melhor[1] if melhor else None


def _menos(am, n):
    a, m = divmod(am, 100)
    for _ in range(n):
        a, m = (a - 1, 12) if m == 1 else (a, m - 1)
    return a * 100 + m


def _mais(am, n):
    a, m = divmod(am, 100)
    for _ in range(n):
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return a * 100 + m


def _continua(e, o):
    """A mesma pessoa segue no mesmo cargo depois de "ate" (reeleita, ou eleita depois de assumir no meio do mandato):
    não é saída."""
    return bool(o.get("ate")) and any(x is not o and x["nome"] == o["nome"] and x["cargo"] == o["cargo"] and x["de"] == o["ate"]
                                      for x in e["ocupantes"])


def _serie(e, hoje=None):
    """Linhas do site para o estado: [aaaamm, tp, índice do ocupante, recebido, salário, 13º, férias, auxílios, outros,
    abate-teto, marca] (parte que a folha não separa = None; marca: "s" = mês da saída, com os acertos ou só com os dias
    no cargo; "e" = mês da entrada no meio do mês, só com os dias no cargo; "a" = o 13º de dezembro já sem o adiantamento
    pago antes). Recebido = bruto menos o abate-teto. A saída só é marcada depois de passada (`hoje`) e quando a pessoa
    não segue no cargo."""
    import pandas as pd
    hoje = (hoje or hoje_brasil()).isoformat()
    from .folhas_estaduais import comum as FC
    arq = FC.arquivo(e["uf"])
    if not arq.exists():
        return None
    df = pd.read_csv(arq)
    if not len(df):
        return None
    partes = ["salario", "decimo", "ferias", "beneficios", "outros"]
    # uma linha por pessoa, cargo e mês (algumas folhas trazem mais de uma: folha normal e a do 13º, por exemplo)
    df["redutor"] = df.redutor.fillna(0)
    agg = {k: (lambda s: None if s.isna().all() else float(s.fillna(0).sum())) for k in partes}
    g = df.groupby(["aaaamm", "tp", "nome"], as_index=False).agg({**agg, "redutor": "sum", "bruto": "sum"})
    linhas = []
    # parte vazia só em alguns meses (a folha que passa a separar o 13º, por exemplo): o pandas devolve NaN, que não é JSON
    # válido (o navegador recusaria governadores.json inteiro) nem entra em conta nenhuma
    vazio = lambda v: None if pd.isna(v) else v
    for r in g.itertuples(index=False):
        i = _quem(e, r.tp, int(r.aaaamm), r.nome)
        linhas.append({"am": int(r.aaaamm), "tp": r.tp, "i": i, "nome": r.nome, **{k: vazio(getattr(r, k)) for k in partes},
                       "redutor": float(r.redutor), "bruto": float(r.bruto), "marca": ""})
    # 13º: quando dezembro traz o 13º inteiro e parte dele já tinha sido paga antes no ano (o adiantamento), a folha
    # desconta o adiantamento em dezembro; tiramos também aqui, para o 13º não contar duas vezes
    por_pessoa = {}
    for l in linhas:
        por_pessoa.setdefault((l["i"], l["nome"]), []).append(l)
    for ls in por_pessoa.values():
        salarios = sorted(l["salario"] for l in ls if l["salario"])
        mediana = salarios[len(salarios) // 2] if salarios else 0
        for ano in {l["am"] // 100 for l in ls}:
            do_ano = sorted((l for l in ls if l["am"] // 100 == ano and l["decimo"]), key=lambda l: l["am"])
            if len(do_ano) < 2 or not mediana:
                continue
            ultimo = max(do_ano, key=lambda l: l["decimo"])
            antes = sum(l["decimo"] for l in do_ano if l["am"] < ultimo["am"])
            if antes and ultimo["decimo"] >= 0.9 * mediana and antes <= ultimo["decimo"] + 1:
                ultimo["decimo"] -= antes
                ultimo["bruto"] -= antes
                ultimo["marca"] += "a"
        # mês da saída: o último mês no cargo, com o valor bem acima do normal (férias não tiradas, 13º proporcional).
        # Alguns estados pagam os acertos nos meses antes da saída (Paraíba, 2026: duas vezes 4/3 do subsídio, em fev e
        # mar, antes da renúncia em abril); por isso valem também os 2 meses antes. O 13º separado na folha não conta
        for tp in {l["tp"] for l in ls}:
            do_cargo = sorted((l for l in ls if l["tp"] == tp), key=lambda l: l["am"])
            o = e["ocupantes"][do_cargo[-1]["i"]] if do_cargo[-1]["i"] is not None else None
            if not o or not o.get("ate") or o["ate"] > hoje or _continua(e, o):
                continue
            valores = sorted(l["bruto"] - l["redutor"] for l in do_cargo)
            normal = valores[len(valores) // 2]
            for l in do_cargo[-2:]:
                if l["am"] >= _menos(_mes(o["ate"]), 2) and l["bruto"] - l["redutor"] - (l["decimo"] or 0) > 1.5 * normal:
                    l["marca"] += "s"
    # mês da entrada e mês da saída no meio do mês, pagos pelos dias no cargo (a posse de 06/01/2027: quem sai recebe de 1º
    # a 5 de janeiro e quem entra, de 6 a 31): fora das médias, como o mês da saída com os acertos. Só quando o pago no
    # mês (sem 13º e férias) fica abaixo de 95% do subsídio da lei: quem recebe o mês inteiro não é marcado. Vale desde a
    # posse de 2027 (DESDE_PARCIAL); os 6 meses assim em 2026 (AM, ES e MG, em março e abril) ficam como estavam.
    for l in linhas:
        o = e["ocupantes"][l["i"]] if l["i"] is not None else None
        if not o or l["am"] < DESDE_PARCIAL:
            continue
        lei = _vigente(e["subsidio"], "vice" if l["tp"] == "vice" else "gov", l["am"])
        pago = l["bruto"] - l["redutor"] - (l["decimo"] or 0) - (l["ferias"] or 0)
        if not lei or pago >= 0.95 * lei["valor"]:
            continue
        entrou_agora = not any(x["nome"] == o["nome"] and x["cargo"] == o["cargo"] and x.get("ate") == o["de"] for x in e["ocupantes"])
        if o["de"][8:] != "01" and l["am"] == _mes(o["de"]) and entrou_agora and "e" not in l["marca"]:
            l["marca"] += "e"
        if (o.get("ate") and o["ate"][8:] != "01" and o["ate"] <= hoje and l["am"] == _mes(o["ate"]) and not _continua(e, o)
                and "s" not in l["marca"]):
            l["marca"] += "s"
    r2 = lambda v: None if v is None else round(v, 2)
    return [[l["am"], l["tp"], l["i"], r2(l["bruto"] - l["redutor"]), *[r2(l[k]) for k in partes], r2(l["redutor"]), l["marca"]]
            for l in sorted(linhas, key=lambda l: (l["am"], l["tp"] != "gov", l["i"] if l["i"] is not None else 99))]


def _comeco_do_valor(subsidio, x):
    """A linha em que o valor da linha x começou: a primeira de uma sequência de linhas seguidas do mesmo cargo com o
    mesmo valor (até 12/2026, o "desde" era o da linha mais nova, e o site dizia "desde jan/2026" em estados onde a lei de
    2026 só prorrogava o valor de antes, como SP, ou onde a mesma lei foi conferida de novo em 2026, como RJ e RN). Um
    valor que muda e depois volta ao de antes começa de novo na volta."""
    xs = sorted((s for s in subsidio if s["cargo"] == x["cargo"] and s["desde"] <= x["desde"]), key=lambda s: s["desde"])
    i = next(j for j in range(len(xs) - 1, -1, -1) if xs[j] is x or xs[j] == x)
    while i > 0 and abs(xs[i - 1]["valor"] - x["valor"]) < 0.005:
        i -= 1
    return xs[i]


def _linha_valor(x, subsidio):
    """[valor, desde (AAAAMM), confiança, norma, fonte] de uma linha de "subsidio" (ou None). O "desde" é o começo do
    valor (_comeco_do_valor); a confiança, a norma e a fonte são as da linha mais nova, a que está em vigor. Quando a
    linha do começo tem "comeco_nao_confirmado" (as normas que lemos não mostram desde quando o valor vale), vai um 6º
    elemento, 1: o site não escreve "desde" (o mês fica no arquivo, pela norma citada)."""
    if not x:
        return None
    comeco = _comeco_do_valor(subsidio, x)
    return [x["valor"], _mes(comeco["desde"]), x["confianca"], x["norma"], x["fonte"]] + ([1] if comeco.get("comeco_nao_confirmado") else [])


def _linha_h(x):
    """[cargo, desde, valor, confiança, norma, fonte] de uma linha de "subsidio" para a história (h), com um 7º elemento,
    1, quando a linha tem "comeco_nao_confirmado" (o site não afirma o começo nessa linha)."""
    return [x["cargo"], _mes(x["desde"]), x["valor"], x["confianca"], x["norma"], x["fonte"]] + ([1] if x.get("comeco_nao_confirmado") else [])


def montar(estados, hoje=None):
    """Os estados no formato do site (sem as fotos), com quem está no cargo no dia `hoje` e, se houver troca já marcada
    no futuro, o bloco "el" com o estado como fica no dia da posse."""
    hoje = hoje or hoje_brasil()  # o dia em Brasília (util.hoje_brasil), não o da máquina
    dia = hoje.isoformat()
    saida = []
    for e in sorted(estados, key=lambda x: x["uf"]):
        uf = e["uf"]
        # a mesma ordem no site ("oc", "el.oc") e nas linhas da folha ("m", que apontam para o ocupante pelo índice): quem
        # entra depois fica no fim, e "oc" (até hoje) é o começo de "el.oc" (até a posse)
        e = {**e, "ocupantes": sorted(e["ocupantes"], key=_ordem)}
        pid = lambda o: f"gov-{uf.lower()}-{_slug(o['nome'])}"
        pessoa = lambda o: {"id": pid(o), "n": o["nome"], "nc": o.get("civil"), "pt": o.get("partido"), "de": o["de"],
                            "ex": 1 if o["cargo"] == "exercicio" else 0, **({"fem": 1} if o.get("fem") else {}),
                            **_obs(o, o["de"]), **({"rel": r} if (r := _relacionados(uf, o)) else {})}
        # uma linha por pessoa e cargo; "id" é da pessoa (o mesmo nas duas linhas de quem foi vice e depois governador),
        # "rel" são as outras páginas dela no site; "ate" só depois de passado (antes, a pessoa ainda está no cargo)
        linha_oc = lambda o, d: {"n": o["nome"], "pt": o.get("partido"), "c": o["cargo"], "de": o["de"],
                                 "ate": o["ate"] if o.get("ate") and o["ate"] <= d else None, **({"fem": 1} if o.get("fem") else {}),
                                 **_obs(o, d), "id": pid(o), **({"nc": o["civil"]} if o.get("civil") else {}),
                                 # "am": a saída só com o mês no site (o dia não tem fonte que o site possa mostrar); "u": o ato
                                 # oficial da troca (renúncia, termo de assunção)
                                 **({"am": 1} if o.get("ate_so_mes") and o.get("ate") and o["ate"] <= d else {}),
                                 **({"u": o["fonte"]} if o.get("fonte") else {}),
                                 **({"rel": r} if (r := _relacionados(uf, o)) else {})}
        chefe = _no_dia(e["ocupantes"], dia, ("gov", "exercicio"))[0]
        vice = next(iter(_no_dia(e["ocupantes"], dia, ("vice",))), None)
        m = _serie(e, hoje)  # a folha do Estado, mês a mês (também decide se o "recebe" incerto ainda vale)
        # pelo dia, não pelo mês: a lei de Mato Grosso do Sul que vale desde 06/01/2027 não aparece de 1º a 5 de janeiro
        g, v = _vigente(e["subsidio"], "gov", dia), _vigente(e["subsidio"], "vice", dia)
        s = _vigente(e["subsidio"], "sec", dia)
        saida.append({
            "uf": uf,
            "gov": pessoa(chefe),
            "vice": pessoa(vice) if vice else None,
            # valor em vigor hoje: [valor, desde (AAAAMM), confiança, norma, fonte] e, se o começo não está confirmado, 1
            "v": _linha_valor(g, e["subsidio"]),
            "vv": _linha_valor(v, e["subsidio"]),
            "vs": _linha_valor(s, e["subsidio"]),
            # a história: [cargo, desde, valor, confiança, norma, fonte] (também o que já tem lei para depois de hoje) e, na linha
            # com o começo não confirmado, 1
            "h": [_linha_h(x) for x in sorted(e["subsidio"], key=lambda x: (x["desde"], x["cargo"]))],
            "oc": [linha_oc(o, dia) for o in e["ocupantes"] if o["de"] <= dia],
            "folha": {"s": e["folha"]["situacao"], "u": e["folha"].get("url"), **({"c": e["folha"]["conferido"]} if e["folha"].get("conferido") else {})},
            **({"recebe": r} if (r := _recebe(e, dia, chefe, m)) else {}),
            "notas": _notas(e, dia),
        })
        futuros = sorted({o["de"] for o in e["ocupantes"] if o["de"] > dia})
        if futuros:
            # a próxima troca já marcada (a posse dos eleitos): o estado como fica nesse dia
            posse = futuros[0]
            chefe2 = _no_dia(e["ocupantes"], posse, ("gov", "exercicio"))[0]
            vice2 = next(iter(_no_dia(e["ocupantes"], posse, ("vice",))), None)
            saida[-1]["el"] = {
                "de": posse,
                "gov": pessoa(chefe2),
                "vice": pessoa(vice2) if vice2 else None,
                "v": _linha_valor(_vigente(e["subsidio"], "gov", posse), e["subsidio"]),
                "vv": _linha_valor(_vigente(e["subsidio"], "vice", posse), e["subsidio"]),
                "vs": _linha_valor(_vigente(e["subsidio"], "sec", posse), e["subsidio"]),
                "oc": [linha_oc(o, posse) for o in e["ocupantes"] if o["de"] <= posse],
                # as notas e o "recebe" como ficam no dia da posse (quem entra não herda o "recebe" de quem sai)
                "notas": _notas(e, posse),
                **({"recebe": r} if (r := _recebe(e, posse, chefe2, m)) else {}),
            }
        if m:
            from .folhas_estaduais import ESTADOS, NOTAS
            from .folhas_estaduais import comum as FC
            saida[-1]["m"] = m
            # sd: os meses que faltam no meio da folha porque o arquivo da fonte foi recusado (folhas_estaduais.comum
            # .sem_mes_trocado), com a frase do motivo: [[aaaamm, texto]]; some quando o mês entra
            sd = FC.meses_sem_dado(uf, {x[0] for x in m})
            saida[-1]["mf"] = {"u": ESTADOS[uf].FONTE, "nota": nota_segurada(e, NOTAS.get(uf, "")), **({"sd": sd} if sd else {})}
        from . import viagens_governadores
        viagens_governadores.anexar(saida[-1], e)  # e.vg e e.vgf, onde o estado publica as viagens por pessoa
        from . import governadores_tribunal
        governadores_tribunal.anexar(saida[-1], e, hoje)  # e.ot: governador em exercício pago pelo órgão de origem (RJ)
    return saida


def executar(baixar_fotos=True):
    estados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    erros = _conferir(estados)
    if erros:
        raise ValueError("dados/governadores/governadores.json com problemas:\n  " + "\n  ".join(erros))
    hoje = hoje_brasil()  # o GitHub roda em UTC: entre 0h e 3h de 06/01 (UTC) ainda é 05/01 no Brasil
    agora = hoje.year * 100 + hoje.month
    saida = montar(estados, hoje)
    _fotos([x for x in saida], baixar_fotos)
    dados = {"meta": {"gerado_em": datetime.now().isoformat(timespec="seconds"), "mes": agora,
                      "fonte": "https://github.com/jflaloux/contas-do-poder/blob/main/dados/governadores/governadores.json"},
             "e": saida}
    gravar_json(SAIDA, dados)  # um estado que sumiu: fica o arquivo anterior (util.gravar_com)
    vals = sorted(x["v"][0] for x in saida)
    conf = {}
    for x in saida:
        conf[x["v"][2]] = conf.get(x["v"][2], 0) + 1
    log(f"Site: {SAIDA.relative_to(RAIZ)} ({SAIDA.stat().st_size / 1e3:.0f} KB): 27 governadores, subsídio de "
        f"{_br(vals[0])} a {_br(vals[-1])}; valores por {', '.join(f'{k} {n}' for k, n in sorted(conf.items()))}")
    return dados


def coletar():
    from . import folhas_estaduais, viagens_governadores
    folhas_estaduais.coletar()  # o mês a mês pela folha dos estados em que ela abre
    viagens_governadores.coletar()  # as viagens (diárias e passagens), onde o estado publica por pessoa
    from . import governadores_tribunal
    try:
        governadores_tribunal.coletar()  # governador em exercício pago pelo órgão de origem (RJ: TJ-RJ, pelo DadosJusBr)
    except Exception as e:  # noqa: BLE001 — sem a folha do tribunal, o site fica com os meses já lidos
        log(f"Governadores: a folha do órgão de origem falhou ({e}); o site fica com os meses já lidos")
    executar(baixar_fotos=True)


def teste_do_dia(dia, pasta):
    """Para testar o site num dia escolhido (a véspera ou o dia da posse): grava em `pasta` (fora de site/dados) o
    governadores.json como a rodada desse dia o geraria, sem baixar fotos, para o build de teste
    (GERAR_DADOS=pasta GERAR_SAIDA=outra node publicacao/gerar.mjs). Não mexe em site/dados.

        python3 -m coleta.governadores 2027-01-06 /tmp/dados-posse
    """
    from pathlib import Path
    dia = date.fromisoformat(dia) if isinstance(dia, str) else dia
    pasta = Path(pasta).resolve()
    if pasta == SAIDA.parent.resolve():
        raise ValueError("a pasta de teste não pode ser site/dados")
    estados = json.loads(ARQUIVO.read_text(encoding="utf-8"))
    erros = _conferir(estados, dia)
    if erros:
        raise ValueError("dados/governadores/governadores.json com problemas:\n  " + "\n  ".join(erros))
    saida = montar(estados, dia)
    _fotos(saida, False)
    pasta.mkdir(parents=True, exist_ok=True)
    dados = {"meta": {"gerado_em": datetime.now().isoformat(timespec="seconds"), "mes": dia.year * 100 + dia.month,
                      "fonte": "https://github.com/jflaloux/contas-do-poder/blob/main/dados/governadores/governadores.json",
                      "teste_do_dia": dia.isoformat()}, "e": saida}
    (pasta / "governadores.json").write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log(f"Teste: {pasta / 'governadores.json'} como no dia {dia:%d/%m/%Y}")


if __name__ == "__main__":
    import sys
    teste_do_dia(sys.argv[1], sys.argv[2])
