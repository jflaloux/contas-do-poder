"""Câmara Municipal de Fortaleza: vereador por vereador.

Fontes (dados abertos da Câmara, sem cadastro):
- Mandatos (titulares e suplentes, com datas): SAPL, https://sapl.fortaleza.ce.leg.br/api/ — o robots.txt pede
  60 s entre pedidos, então só pedimos a lista de mandatos (2 pedidos por semana).
- Folha de pagamento: https://api.cmfor.ce.gov.br/transparencia/transparencia/servidores?ano=&mes= (quem recebeu
  como vereador em cada mês) e o detalhe de um vereador por mês (o valor do subsídio naquele mês).
- SDP (Serviço de Desempenho Parlamentar), a verba de cada vereador, nota por nota, com credor e CNPJ:
  .../transparencia/sdp?ano=&mes= (lista) e .../sdp/<ano>/<mes>/<nome> (itens)
- Nome completo, partido e gênero: TSE (eleição de 2024).
Os descontos da folha (empréstimos, impostos) não são lidos nem guardados; o CPF vem mascarado e também não.
"""
import hashlib
import json
import re
import time
from calendar import monthrange
from datetime import date
from urllib.parse import quote

import pandas as pd

from ..config import CACHE, DADOS
from ..util import TempoEsgotado, _sessao, cache_valido, gravar_csv, log, normalizar_nome, verificar_prazo
from . import comum, sapl

COD = 2304400
INICIO = 202501
BASE_SAPL = "https://sapl.fortaleza.ce.leg.br"
API = "https://api.cmfor.ce.gov.br/transparencia/transparencia"
PASTA = DADOS / "municipios" / "fortaleza"
C = CACHE / "cmfor"
REBAIXAR = 3
CFG = {
    "cod": COD, "n": "Fortaleza", "uf": "CE", "casa": "Câmara Municipal de Fortaleza", "vagas": 43, "inicio": INICIO,
    "verba_nome": "Serviço de Desempenho Parlamentar (SDP)",
    "verba_regra": "Pago a fornecedores com nota fiscal, dentro do limite do mês. Inclui vale-alimentação, vale-refeição e combustível.",
    "salario_nota": "Subsídio pela folha de pagamento da Câmara (o valor de cada mês); o 13º e as férias não entram.",
    "credito_foto": "Câmara Municipal de Fortaleza", "pagina": "https://www.cmfor.ce.gov.br/vereadores/",
    "notas": ["Quem estava no cargo: os meses na folha de pagamento da Câmara, com as posses e as licenças que a Câmara "
              "registra no seu sistema legislativo (SAPL): o titular licenciado sai do cargo no dia da posse do suplente. Onde "
              "o SAPL não registra a troca ou a volta do titular, vale o Serviço de Desempenho Parlamentar (SDP): cada cadeira "
              "tem o SDP do mês (no mês da troca, ele aparece em dois nomes), e nos meses em que as 43 cadeiras têm despesa do "
              "SDP, quem não tem nenhuma despesa no mês inteiro não conta como no cargo nesse mês; o titular da cadeira desse "
              "suplente que tem despesa do SDP no mês volta ao cargo no primeiro dia do mês."],
    "fontes": {"mandatos": f"{BASE_SAPL}/api/parlamentares/mandato/", "sdp": "https://transparencia.cmfor.ce.gov.br/", "folha": "https://transparencia.cmfor.ce.gov.br/"},
}


def _get(caminho, arquivo=None, dias=None, params=None):
    if arquivo is not None and cache_valido(arquivo, dias):
        return json.loads(arquivo.read_text(encoding="utf-8"))
    verificar_prazo()
    for tentativa in range(4):
        try:
            r = _sessao().get(f"{API}/{caminho}", params=params, timeout=120)
            r.raise_for_status()
            d = r.json()
            break
        except Exception:
            if tentativa == 3:
                raise
            time.sleep(15 * (tentativa + 1))  # a API derruba a conexão se os pedidos vêm em sequência
    time.sleep(1.5)
    if arquivo is not None:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return d


def folha():
    """Quem recebeu como vereador em cada mês (lista) e o subsídio do mês (detalhe de um deles)."""
    ate = comum.ultimo_mes_fechado()
    recentes = comum.menos_meses(ate, REBAIXAR)
    arq_v, arq_s = PASTA / "folha_vereadores.csv", PASTA / "subsidio_mes.csv"
    fv = pd.read_csv(arq_v) if arq_v.exists() else pd.DataFrame(columns=["ano", "mes", "nome", "admissao", "exoneracao"])
    fs = pd.read_csv(arq_s) if arq_s.exists() else pd.DataFrame(columns=["ano", "mes", "valor"])
    feitos = set(fs.ano * 100 + fs.mes) if len(fs) else set()
    for a, m in comum.meses(INICIO, ate):
        am = a * 100 + m
        if am in feitos and am <= recentes:
            continue
        linhas, pagina = [], 1
        while True:
            d = _get("servidores", params={"ano": a, "mes": m, "pageSize": 200, "page": pagina})
            linhas += d.get("data") or []
            if pagina >= (d.get("pagination") or {}).get("pageCount", 1):
                break
            pagina += 1
        ver = [x for x in linhas if normalizar_nome(x.get("categoria")) == "VEREADORES"]
        if not ver:
            continue  # mês ainda não publicado
        # o subsídio do mês: detalhe de quem estava o mês inteiro (admitido antes do mês e sem exoneração)
        cheio = [x for x in ver if not x.get("data_exoneracao") and (x.get("data_admissao") or "")[:7] < f"{a}-{m:02d}"] or ver
        valor = 0.0
        for x in cheio[:3]:
            chave = hashlib.md5(f"{x['cpf']}{x['nome']}".encode()).hexdigest()
            det = _get(f"servidores/{a}/{m}/{chave}")
            if isinstance(det, dict):
                valor = sum(float(p.get("valor") or 0) for p in det.get("proventos", []) if "SUBSID" in normalizar_nome(p.get("evento")))
                if valor:
                    break
        fv = pd.concat([fv[(fv.ano * 100 + fv.mes) != am], pd.DataFrame([{"ano": a, "mes": m, "nome": x["nome"].strip(), "admissao": (x.get("data_admissao") or "")[:10],
                                                                         "exoneracao": (x.get("data_exoneracao") or "")[:10]} for x in ver])], ignore_index=True)
        fs = pd.concat([fs[(fs.ano * 100 + fs.mes) != am], pd.DataFrame([{"ano": a, "mes": m, "valor": round(valor, 2)}])], ignore_index=True)
        PASTA.mkdir(parents=True, exist_ok=True)
        if not (gravar_csv(fv, arq_v) and gravar_csv(fs.sort_values(["ano", "mes"]), arq_s)):
            break  # recusado por perda de cobertura (util.gravar_com): fica o que estava
        log(f"  Fortaleza: folha de {m:02d}/{a} ({len(ver)} vereadores, subsídio R$ {valor:,.2f})")


def sdp():
    """Itens do SDP de cada vereador em cada mês (os meses antigos ficam no cache)."""
    ate = comum.ultimo_mes_fechado()
    recentes = comum.menos_meses(ate, REBAIXAR)
    arq = PASTA / "sdp_itens.csv"
    velhos = pd.read_csv(arq, dtype={"cnpj_cpf": str}) if arq.exists() else pd.DataFrame(columns=["ano", "mes"])
    feitos = set(velhos.ano * 100 + velhos.mes) if len(velhos) else set()
    itens = []
    for a, m in comum.meses(INICIO, ate):
        am = a * 100 + m
        do_mes = velhos[(velhos.ano * 100 + velhos.mes) == am] if len(velhos) else velhos
        # mês antigo já gravado em dados/municipios/ e sem o cache (no GitHub, por exemplo): não baixa de novo.
        # (30 vereadores ou mais: a lista completa, e não só a primeira página)
        if am in feitos and am <= recentes and not (C / f"sdp_{am}_p1.json").exists() and do_mes.nome.nunique() >= 30:
            itens += do_mes.to_dict("records")
            continue
        dias = 5 if am > recentes else None
        lista, pagina = [], 1
        while True:  # a lista vem em páginas
            d = _get("sdp", C / f"sdp_{am}_p{pagina}.json", dias, params={"ano": a, "mes": m, "page": pagina})  # pageSize dá erro na API: 20 por página
            lista += d.get("data") or []
            if pagina >= int((d.get("pagination") or {}).get("pageCount") or 1):
                break
            pagina += 1
        for v in lista:
            nome = v["nome"].strip()
            det = _get(f"sdp/{a}/{m}/{quote(nome)}", C / f"sdp_{am}_{normalizar_nome(nome).replace(' ', '_')}.json", dias)
            for i in (det.get("data") or []) if isinstance(det, dict) else []:
                itens.append({"ano": a, "mes": m, "nome": nome, "item": (i.get("especificacao") or "").strip(), "fornecedor": (i.get("credor") or "").strip(),
                              "cnpj_cpf": comum.mascarar(i.get("cnpj")), "valor": float(i.get("valor_total") or 0), "saldo": i.get("saldo")})
    PASTA.mkdir(parents=True, exist_ok=True)
    gravar_csv(pd.DataFrame(itens), arq)
    log(f"  Fortaleza: {len(itens)} itens do SDP")


def fotos_sapl(mand, maximo=None):
    """Fotos do SAPL, só as que faltam: 2 pedidos por pessoa, com 60 s entre eles (robots.txt). Quem está no cargo primeiro."""
    ordem = mand.sort_values("fim", ascending=False).parlamentar.drop_duplicates().tolist()
    faltam = [int(i) for i in ordem if not (comum.FOTOS / f"ver-{COD}-{int(i)}.webp").exists()]
    for i in faltam[:maximo]:
        try:
            p = sapl._get(BASE_SAPL, f"parlamentares/parlamentar/{i}/", None, 60)
            if p.get("fotografia"):
                comum.fotos(COD, [(i, p["fotografia"])])
                time.sleep(60)
        except TempoEsgotado:
            raise
        except Exception as e:  # noqa: BLE001 — sem foto, o site mostra as iniciais
            log(f"  Fortaleza: foto de {i} ({e})")


def em_exercicio(legislatura_id):
    """Quem está em exercício hoje: a lista da legislatura no SAPL, campo "ativo" (a que a página de vereadores da
    Câmara usa; em 19/11/2026, 43 ativos para 43 cadeiras). Um pedido por semana (todas as páginas). A lista que não abre,
    vem vazia ou com uma contagem longe das cadeiras não é gravada: fica a anterior, e a falha vai para o log e para a
    situação (_lista_ficou). `desde`: o primeiro dia em que a lista, leitura após leitura, mostra a pessoa como hoje (em
    exercício ou fora); é o que diz se uma data de fim de mandato contradiz a lista (exercicio_pelo_sapl), e por isso não
    pode se perder quando a lista é relida depois dessa data."""
    from .. import util
    from ..assembleias.comum import motivo_da_falha
    arq, hoje = PASTA / "em_exercicio.csv", comum.hoje_iso()
    try:
        ps = sapl._todas(BASE_SAPL, f"parlamentares/legislatura/{legislatura_id}/parlamentares", {}, pausa=60)
        df = pd.DataFrame([{"parlamentar": int(x["id"]), "nome": (x.get("nome_parlamentar") or "").strip(), "titular": x.get("titular") or "",
                            "ativo": bool(x.get("ativo")), "lido_em": hoje} for x in ps],
                          columns=["parlamentar", "nome", "titular", "ativo", "lido_em"])
    except TempoEsgotado:
        raise
    except Exception as e:  # noqa: BLE001 — sem a lista, fica a gravada (e a situação mostra)
        return _lista_ficou(motivo_da_falha(e))
    if not _contagem_ok(int(df.ativo.sum())):
        return _lista_ficou(f"veio com {int(df.ativo.sum())} em exercício para {CFG['vagas']} cadeiras")
    try:
        antes = _ler_lista()  # de qualquer data: o dia em que a lista mostrou cada um não se perde
    except Exception:  # noqa: BLE001 — sem lista gravada que se leia
        antes = {"ativos": {}, "fora": {}}
    df["desde"] = [antes["ativos" if a else "fora"].get(c, hoje) for c, a in zip(df.parlamentar, df.ativo)]
    if gravar_csv(df, arq):
        util.anotar_leitura(arq, fonte=util._fonte_atual)


def _lista_ficou(motivo):
    """A lista de quem está em exercício não entrou: fica a gravada, e a falha vai para a situação da fonte, com o dia da
    lista que ficou (como nas Assembleias, assembleias.comum.lista_nao_abriu)."""
    from .. import util
    try:
        dia = _ler_lista()["dia"]
    except Exception:  # noqa: BLE001 — sem lista gravada que se leia
        dia = None
    ficou = f"fica a lista de {date.fromisoformat(dia):%d/%m/%Y}" if dia else "sem lista gravada"
    log(f"  Fortaleza: a lista de quem está em exercício não entrou ({motivo}); {ficou}")
    util.anotar_leitura(PASTA / "em_exercicio.csv", erro=f"{ficou} ({motivo})", fonte=util._fonte_atual, lista_de=dia)


def _contagem_ok(n):
    return 0.8 * CFG["vagas"] <= n <= 1.2 * CFG["vagas"]


def _ler_lista():
    """A lista gravada de quem está em exercício, de qualquer data: {"dia": o da leitura, "ativos": {código: desde}, "fora":
    {código: desde}}, com os dias em texto AAAA-MM-DD. Arquivo de antes de 01/2027, sem `desde`: vale o dia da leitura."""
    df = pd.read_csv(PASTA / "em_exercicio.csv", dtype=str).fillna("")
    dia = date.fromisoformat(max(df.lido_em)).isoformat()
    desde = df.desde.where(df.desde != "", dia) if "desde" in df else df.lido_em
    ativo = df.ativo == "True"
    de = lambda quem: {int(c): d for c, d in zip(df.parlamentar[quem], desde[quem])}
    return {"dia": dia, "ativos": de(ativo), "fora": de(~ativo)}


def _lista():
    """(a lista gravada, None) ou (None, motivo), se ela não pode dizer quem está no cargo hoje: não há lista que se leia, é
    velha (comum.lista_recente) ou a contagem está longe das cadeiras."""
    try:
        lista = _ler_lista()
    except Exception as e:  # noqa: BLE001
        return None, f"não há lista gravada que se leia ({type(e).__name__})"
    if not comum.lista_recente(lista["dia"]):
        return None, f"a última lida é de {date.fromisoformat(lista['dia']):%d/%m/%Y}, há mais de {comum.LISTA_VALE_DIAS} dias"
    if not _contagem_ok(len(lista["ativos"])):
        return None, f"a gravada tem {len(lista['ativos'])} em exercício para {CFG['vagas']} cadeiras"
    return lista, None


# Licenças e posses pela observação de cada mandato no SAPL. O suplente: "Vereador tomou posse no dia 03 de Janeiro de
# 2025, em virtude da licença para assumir o cargo de ..., do Vereador Marcio Martins, por meio do Requerimento nº
# 450/2025."; o titular: "Vereador se licenciou para assumir cargo de ..., por meio do Requerimento nº 450/2025.". A folha
# paga o titular licenciado (para ser secretário, por interesse particular, para tratamento de saúde) e o suplente no
# mesmo mês: em fev/2025, 48 na folha para 43 cadeiras.
_MESES_PT = {"janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6, "julho": 7, "agosto": 8,
             "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12}
_POSSE = re.compile(r"POSSE NO DIA (\d{1,2})\s*[º°O]?\s*(?:DE\s*)?([A-Z]+)\s+(?:DE\s+)?(\d{4})")
_DOC = re.compile(r"(REQUERIMENTO|OFICIO|PROTOCOLO)\D{0,12}?([\d.]+)\s*/\s*(\d{4})")


def _docs(linha):
    return {f"{t[:3]} {n.replace('.', '')}/{a}" for t, n, a in _DOC.findall(linha)}


def licencas(mand):
    """[{"s": suplente, "de": data da posse (date), "t": titular que sai (ou None), "tipo": "licenca", "renuncia" ou
    "outro"}], pela observação dos mandatos no SAPL. O titular sai pelo número do requerimento (que está nas duas
    observações) ou, sem ele, pelo nome escrito na linha da posse."""
    from datetime import date
    if "observacao" not in mand:
        return []
    linhas = [(int(r.parlamentar), normalizar_nome(l)) for r in mand.itertuples()
              for l in re.split(r"[\r\n]+| \| ", str(r.observacao or "")) if l.strip()]
    por_doc = {}
    for cod, l in linhas:
        if "TOMOU POSSE" not in l:
            for d in _docs(l):
                por_doc.setdefault(d, set()).add(cod)
    nomes = {int(p): normalizar_nome(n) for p, n in zip(mand.parlamentar, mand.nome)}
    eventos = []
    for cod, l in linhas:
        m = _POSSE.search(l)
        if "TOMOU POSSE" not in l or not m or m.group(2).lower() not in _MESES_PT:
            continue
        de = date(int(m.group(3)), _MESES_PT[m.group(2).lower()], int(m.group(1)))
        tipo = "renuncia" if "RENUNCIA" in l else ("licenca" if "LICENCA" in l else "outro")
        t = None
        if tipo != "outro":
            cands = {c for d in _docs(l) for c in por_doc.get(d, ()) if c != cod}
            if len(cands) != 1:
                cands = {c for c, n in nomes.items() if c != cod and len(n) >= 5 and re.search(rf"\b{re.escape(n)}\b", l)}
            t = cands.pop() if len(cands) == 1 else None
            if t is None:
                log(f"  Fortaleza: posse de {nomes.get(cod)} em {de:%d/%m/%Y} sem o titular identificado na observação do SAPL")
        eventos.append({"s": cod, "de": de, "t": t, "tipo": tipo})
    return sorted(eventos, key=lambda e: (e["de"], e["s"]))


def _menos(periodos, de, ate):
    """Tira [de, ate] (ate None = sem fim) dos períodos [(inicio, fim ou None)] (datas)."""
    from datetime import timedelta
    saida = []
    for i, f in periodos:
        if (ate is not None and i > ate) or (f is not None and f < de):
            saida.append((i, f))
            continue
        if i < de:
            saida.append((i, de - timedelta(days=1)))
        if ate is not None and (f is None or f > ate):
            saida.append((ate + timedelta(days=1), f))
    return saida


def _juntar(periodos):
    from datetime import timedelta
    saida = []
    for i, f in sorted(periodos, key=lambda p: p[0]):
        if saida and (saida[-1][1] is None or i <= saida[-1][1] + timedelta(days=1)):
            if saida[-1][1] is not None and (f is None or f > saida[-1][1]):
                saida[-1] = (saida[-1][0], f)
        else:
            saida.append((i, f))
    return saida


def exercicio_pelo_sapl(periodos, eventos, fim_sapl, hoje, ultimo_dia, lista=None):
    """No cargo pelas posses e licenças do SAPL. `periodos`: {código: [(inicio, fim ou None)]} pela folha;
    `ultimo_dia`: o último dia do último mês da folha. Cada posse de suplente vale do dia da posse até o que vier antes:
    a véspera da posse seguinte dele, o fim do período dele na folha que começa no mês da posse (ou no seguinte; o fim dos
    dados não conta quando o SAPL tem a data de saída) e a data de fim do mandato dele no SAPL, se já passou. Nesse tempo,
    o titular licenciado não está no cargo, mesmo que a folha continue a pagá-lo; o titular que renunciou sai de vez. O
    suplente fica com os meses da folha, a partir do dia da posse (não do 1º do mês) e até a data de saída do SAPL:
    nenhum mês sem folha entra no cargo. Posse sem nada que diga até quando (sem folha depois dela, sem posse seguinte e
    sem fim no SAPL) não muda nada.
    `lista` (_lista): a de quem está em exercício vale mais que a data de fim do mandato, que é a prevista e não a da saída
    (em 15/12/2026, 7 suplentes com fim em 30 ou 31/12 já estavam fora da lista; em 02/01/2027, 2 com a data vencida
    seguiam nela). O suplente em exercício na lista continua, e o titular dele continua fora. E o titular que a lista já
    mostrou em exercício num dia até a data de fim do suplente estava de volta nesse dia: a data não conta, e a saída do
    suplente é a da folha, como antes de a data vencer, no máximo a véspera desse dia. A data de fim anterior ao dia em que
    a lista mostrou o titular não a contradiz, e continua valendo. Devolve ({código: períodos}, posses usadas)."""
    from datetime import date, timedelta
    um_dia = timedelta(days=1)
    lista = lista or {"dia": "", "ativos": {}, "fora": {}}

    def visto(desde, de):
        """O primeiro dia, depois da posse em `de`, em que a lista mostrou a pessoa como está hoje (None: a lista é de antes)."""
        return next((date.fromisoformat(d) for d in (desde, lista["dia"]) if d > de.isoformat()), None)
    novos = {c: list(p) for c, p in periodos.items()}
    usadas = 0
    por_s = {}
    for e in eventos:
        por_s.setdefault(e["s"], []).append(e)
    for s, es in por_s.items():
        folha_s = sorted(periodos.get(s, []), key=lambda p: p[0])
        ate_antes = None
        for k, e in enumerate(es):
            de = e["de"]
            inicio_mes = de.replace(day=1)
            depois = (inicio_mes + timedelta(days=62)).replace(day=1)  # 1º dia do mês depois do seguinte
            corrida = [f or date.max for i, f in folha_s if i <= de <= (f or date.max) or de <= i < depois]
            seguinte = es[k + 1]["de"] - um_dia if k + 1 < len(es) else None
            fim = fim_sapl.get(s) if k + 1 == len(es) and fim_sapl.get(s) and de <= fim_sapl[s] < hoje else None
            volta = None  # a véspera do dia em que a lista mostrou o titular em exercício, se a data de fim a contradiz
            if fim and e["t"] in lista["ativos"]:
                v = visto(lista["ativos"][e["t"]], de)
                if v and v <= fim:
                    fim, volta = None, v - um_dia
            elif fim and s in lista["ativos"]:
                fim = None
            da_folha = corrida[0] if corrida and not (fim and corrida[0] in (ultimo_dia, date.max)) else None
            if da_folha is None and seguinte is None and fim is None and volta is None:
                if not corrida:
                    log(f"  Fortaleza: posse de {s} em {de:%d/%m/%Y} sem folha depois, sem posse seguinte e sem fim no SAPL: "
                        "não muda o no cargo")
                    continue
            limites = [x for x in (seguinte, da_folha, fim, volta) if x and x != date.max]
            ate = min(limites) if limites else None
            if ate is not None and ate < de:
                continue
            usadas += 1
            if e["t"] is not None:
                novos[e["t"]] = _menos(novos.get(e["t"], []), de, None if e["tipo"] == "renuncia" else ate)
            # o suplente: a partir do dia da posse, se a folha dele começa no mês da posse (sem tirar o que ele já fazia em
            # outra cadeira nesse mês) e, na última posse, até a data de saída do SAPL
            corte = max(inicio_mes, ate_antes + um_dia) if ate_antes else inicio_mes
            comeca_no_mes = any(inicio_mes <= i <= de <= (f or date.max) for i, f in folha_s)
            if comeca_no_mes and corte < de:
                novos[s] = _menos(novos.get(s, []), corte, de - um_dia)
            if fim is not None and ate == fim and s not in lista["ativos"]:
                novos[s] = _menos(novos.get(s, []), fim + um_dia, None)
            fora_em = visto(lista["fora"][s], de) if volta is not None and s in lista["fora"] else None
            if fora_em:  # a folha do mês em que o suplente saiu vai até o fim do mês: a lista já o mostrava fora
                novos[s] = _menos(novos.get(s, []), fora_em, None)
            ate_antes = ate
    return {c: _juntar(p) for c, p in novos.items()}, usadas


def sem_sdp(periodos, meses_sdp, publicados, eventos=(), pela_folha=None):
    """Tira do cargo o mês inteiro sem nenhuma despesa do SDP, nos meses em que o SDP está publicado para todas as
    cadeiras (`publicados`: {AAAAMM}, os meses com pelo menos 43 nomes com despesa). Cada cadeira tem o SDP do mês (43
    nomes; no mês da troca, o SDP da cadeira aparece em dois nomes: 45 nomes), e até jan/2026 todo vereador no cargo pela folha e
    pelo SAPL tinha despesa em todos os meses: num mês em que as 43 cadeiras têm despesa no nome de outras pessoas, quem
    não tem nenhuma não ocupava cadeira. Em fev e mar/2026, Estrela Barros, sem nenhuma despesa, continuava na folha, e
    Cônsul do Povo, que tomou posse em 05/02/2026 sem observação no SAPL, tinha o SDP: os dois contavam no cargo, 44 para 43
    cadeiras. Só sai o mês que a pessoa teria no cargo do primeiro ao último dia (o mês da posse ou da saída fica como
    está) e nada entra no cargo pelo SDP: o salário continua o da folha.
    O titular que volta: quando o suplente perde o mês e o titular da cadeira dele (a posse do suplente no SAPL, `eventos`,
    licença) tem SDP nesse mês, o titular voltou sem a volta registrada no SAPL (em abr/2026, Kátia Rodrigues, Erich
    Douglas, Soldado Noelio e Michel Lins): o afastamento dele termina no fim do mês anterior, e ele volta ao cargo pelos
    dias da folha (`pela_folha`) desde o 1º dia do mês até a véspera da posse seguinte de um suplente no lugar dele ou da
    volta do suplente ao cargo (Lael Sena, sem SDP em jul/2026 e no cargo de 1º a 6/08/2026: Julierme Sena volta em julho).
    `periodos`: {código: [(inicio, fim ou None)]} (datas); `meses_sdp`: {código: {AAAAMM}}.
    Devolve ({código: períodos}, {código: [AAAAMM tirados]}, {código: [AAAAMM em que voltou]})."""
    from datetime import date, timedelta
    novos, tirados = {}, {}
    for c, ps in periodos.items():
        ps = list(ps)
        for am in sorted(publicados):
            a, m = divmod(am, 100)
            p1, pn = date(a, m, 1), date(a, m, monthrange(a, m)[1])
            if am not in meses_sdp.get(c, ()) and any(i <= p1 and (f is None or f >= pn) for i, f in ps):
                ps = _menos(ps, p1, pn)
                tirados.setdefault(c, []).append(am)
        novos[c] = ps
    voltou = {}
    for s, ams in tirados.items():
        for am in ams:
            a, m = divmod(am, 100)
            p1, pn = date(a, m, 1), date(a, m, monthrange(a, m)[1])
            # as cadeiras em que o suplente estaria no mês: a da última posse dele antes do mês e as das posses no mês
            posses = [e for e in eventos if e["s"] == s and e["de"] <= pn]
            posses = [e for k, e in enumerate(posses) if e["de"] >= p1 or k + 1 == len(posses) or posses[k + 1]["de"] > p1]
            for e in posses:
                t = e["t"] if e["tipo"] == "licenca" else None
                if t is None or am not in meses_sdp.get(t, ()) or any(i <= p1 and (f is None or f >= pn) for i, f in novos.get(t, [])):
                    continue
                # até a véspera da posse seguinte de um suplente no lugar dele ou da volta do suplente ao cargo
                seguinte = min([x["de"] for x in eventos if x["t"] == t and x["de"] > p1]
                               + [i for i, f in novos.get(s, []) if i > pn], default=None)
                ate = seguinte - timedelta(days=1) if seguinte else None
                folha_t = [(max(i, p1), f if ate is None or (f is not None and f <= ate) else ate)
                           for i, f in (pela_folha or {}).get(t, []) if (f is None or f >= p1) and (ate is None or i <= ate)]
                if folha_t:
                    novos[t] = list(novos.get(t, [])) + folha_t
                    voltou.setdefault(t, []).append(am)
    return {c: _juntar(ps) for c, ps in novos.items()}, tirados, voltou


def coletar():
    leg = sapl.legislatura_atual(BASE_SAPL, pausa=60)
    mand = sapl.mandatos(BASE_SAPL, leg["id"], pausa=60, observacao=True)  # as posses e licenças (exercicio_pelo_sapl)
    PASTA.mkdir(parents=True, exist_ok=True)
    gravar_csv(mand, PASTA / "mandatos.csv")
    em_exercicio(leg["id"])
    folha()
    sdp()
    fotos_sapl(mand, maximo=6)  # no máximo 6 por semana: o SAPL pede 60 s entre pedidos


def montar(tipos):
    if not (PASTA / "mandatos.csv").exists():
        return None
    ate = comum.ultimo_mes_fechado()
    mand = pd.read_csv(PASTA / "mandatos.csv").fillna("")
    fv = pd.read_csv(PASTA / "folha_vereadores.csv").fillna("") if (PASTA / "folha_vereadores.csv").exists() else pd.DataFrame(columns=["ano", "mes", "nome"])
    fs = pd.read_csv(PASTA / "subsidio_mes.csv") if (PASTA / "subsidio_mes.csv").exists() else pd.DataFrame(columns=["ano", "mes", "valor"])
    itens = pd.read_csv(PASTA / "sdp_itens.csv", dtype={"cnpj_cpf": str}).fillna({"cnpj_cpf": "", "fornecedor": "", "item": ""}) if (PASTA / "sdp_itens.csv").exists() else None
    tse = comum.candidatos_tse("CE", "Fortaleza")
    # cada parlamentar do SAPL, com o TSE (nome completo, partido, gênero)
    linhas_v = []
    urnas = [(u, i) for i, u in enumerate(tse.nome_urna)] if len(tse) else []
    for pid, g in mand.groupby("parlamentar"):
        nome = g.nome.iloc[0]
        t = comum.achar_no_tse(nome, tse)
        if t is None and urnas:  # "PP Cell" x "PPCELL"
            i = comum.achar_parecido(nome, urnas, 0.9)
            t = tse.iloc[i] if i is not None else None
        linhas_v.append({"codigo": int(pid), "nome": comum.titulo(nome), "nome_civil": comum.titulo(t["nome"]) if t is not None else "",
                         "partido": t["partido"] if t is not None else "", "genero": t["genero"] if t is not None else "",
                         "eleito": "eleito" if g.titular.astype(str).eq("True").any() else "suplente", "pagina": f"{BASE_SAPL}/parlamentar/{int(pid)}",
                         "_urna": comum.chave_nome(nome), "_civil": normalizar_nome(t["nome"]) if t is not None else ""})
    ver = pd.DataFrame(linhas_v)
    sem = ver[ver.nome_civil == ""].nome.tolist()
    if sem:
        log(f"  Fortaleza: sem correspondência no TSE: {', '.join(sem)}")
    por_civil = {c: cod for c, cod in zip(ver._civil, ver.codigo) if c}
    por_urna = {u: cod for u, cod in zip(ver._urna, ver.codigo)}
    # no cargo: os meses em que recebeu como vereador (folha); sem folha, as datas do SAPL
    # nome da folha -> parlamentar: nome completo do TSE; senão, o nome mais parecido (civil ou parlamentar);
    # senão, a mesma data de posse no SAPL e na folha
    opcoes = [(c, cod) for c, cod in zip(ver._civil, ver.codigo) if c] + [(n, cod) for n, cod in zip(ver.nome, ver.codigo)]

    def da_folha(n):
        return por_civil.get(normalizar_nome(n)) or comum.achar_parecido(n, opcoes, 0.9)
    nomes_folha = {n: da_folha(n) for n in set(fv.nome)}
    usados = {c for c in nomes_folha.values() if c}
    posse_folha = fv.groupby("nome").admissao.min().to_dict() if "admissao" in fv else {}
    posse_sapl = mand.groupby("parlamentar").inicio.min().astype(str).str[:10].to_dict()
    livres = {cod: d for cod, d in posse_sapl.items() if cod not in usados}
    for n, c in list(nomes_folha.items()):
        if c is None and posse_folha.get(n):
            mesmos = [cod for cod, d in livres.items() if d == str(posse_folha[n])[:10]]
            sem_par = [x for x, cc in nomes_folha.items() if cc is None and str(posse_folha.get(x, ""))[:10] == str(posse_folha[n])[:10]]
            if len(mesmos) == 1 and len(sem_par) == 1:
                nomes_folha[n] = mesmos[0]
                livres.pop(mesmos[0])
    # ainda sem par: uma palavra do nome em comum ("Juninho Aquino" x "JULIO ROCHA AQUINO JUNIOR"), só se for o único par possível
    livres_nome = {cod: set(comum.chave_nome(n).split()) for n, cod in zip(ver.nome, ver.codigo) if cod not in set(nomes_folha.values())}
    sem_par = [n for n, c in nomes_folha.items() if c is None]
    for n in sem_par:
        palavras = {w for w in comum.chave_nome(n).split() if len(w) >= 4}
        cands = [cod for cod, ws in livres_nome.items() if palavras & {w for w in ws if len(w) >= 4}]
        outros = [x for x in sem_par if x != n and cands and {w for w in comum.chave_nome(x).split() if len(w) >= 4} & livres_nome[cands[0]]]
        if len(cands) == 1 and not outros:
            nomes_folha[n] = cands[0]
            livres_nome.pop(cands[0])
    fv["codigo"] = fv.nome.map(nomes_folha)
    civil_folha = {c: comum.titulo(n) for n, c in nomes_folha.items() if c}
    ver["nome_civil"] = [nc or civil_folha.get(cod, "") for nc, cod in zip(ver.nome_civil, ver.codigo)]
    ultimo_folha = int((fs.ano * 100 + fs.mes).max()) if len(fs) else None
    linhas_m = []
    # hoje no cargo: só quem a Câmara marca em exercício (SAPL); quem foi pago no último mês e não está marcado saiu
    # nesse mês (em out/2026, suplentes que saíram quando os titulares voltaram ficavam no cargo: 47 para 43 cadeiras). A
    # data de fim do mandato no SAPL é a prevista: quem a lista mostra em exercício continua, mesmo com ela vencida. Sem uma
    # lista que valha, a montagem sai pela folha e por essas datas, mas não entra: fica a parte anterior da cidade, com o
    # motivo na situação (meta "_recusar", comum.trava_cadeiras)
    lista, sem_lista = _lista()
    ativos = set(lista["ativos"]) if lista else None
    for cod in ver.codigo:
        meses_pagos = set(fv[fv.codigo == cod].ano * 100 + fv[fv.codigo == cod].mes)
        if meses_pagos:
            fim_sapl = mand[mand.parlamentar == cod].fim.astype(str).max()
            aberto = int(cod) in ativos if ativos is not None else (not fim_sapl or fim_sapl >= comum.hoje_iso())
            periodos = comum.periodos_de_meses(meses_pagos, ultimo_folha, aberto=aberto)
            # saiu no último mês da folha: a data de exoneração fecha o período (aberto, ou fechado no fim do mês por não
            # estar na lista de quem está em exercício)
            ult = fv[fv.codigo == cod].sort_values(["ano", "mes"]).iloc[-1]
            ex = str(ult.exoneracao or "")[:10]
            if periodos and re.match(r"\d{4}-\d{2}-\d{2}$", ex) and ex >= "2025" and (
                    not periodos[-1][1] or (max(meses_pagos) == ultimo_folha and int(ex[:4]) * 100 + int(ex[5:7]) == ultimo_folha)):
                periodos[-1] = (periodos[-1][0], ex)
            for de, fim in periodos:
                linhas_m.append({"codigo": cod, "inicio": de, "fim": fim})
        elif not ultimo_folha:
            for m in mand[mand.parlamentar == cod].itertuples():
                linhas_m.append({"codigo": cod, "inicio": m.inicio, "fim": m.fim})
    if ativos is not None and ultimo_folha:
        voltaram = comum.voltou_sem_folha(linhas_m, ativos & set(int(c) for c in ver.codigo), ultimo_folha)
        if voltaram:
            nomes_v = dict(zip(ver.codigo, ver.nome))
            log(f"  Fortaleza: em exercício pelo SAPL e sem a folha do último mês (no cargo desde o mês seguinte): "
                f"{', '.join(str(nomes_v.get(c)) for c in voltaram)}")
    nao_achados = sorted(set(fv[fv.codigo.isna()].nome))
    if nao_achados:
        log(f"  Fortaleza: na folha e não no SAPL/TSE: {', '.join(nao_achados)}")
    # subsídio de cada mês (tabela de valores que mudam)
    subsidio, anterior = [], None
    for r in fs.sort_values(["ano", "mes"]).itertuples():
        if r.valor and r.valor != anterior:
            subsidio.append([int(r.ano) * 100 + int(r.mes), float(r.valor)])
            anterior = r.valor
    # o SDP de cada vereador (nome do SDP -> parlamentar pelo nome de urna)
    despesas, meses_sdp, publicados = None, {}, set()
    if itens is not None and len(itens):
        pelo_sdp = {n: por_urna.get(comum.chave_nome(n)) or comum.achar_parecido(n, list(zip(ver.nome, ver.codigo))) for n in set(itens.nome)}
        itens = itens.assign(codigo=itens.nome.map(pelo_sdp), tipo=itens.item.map(comum.tipo_curto))
        sem_d = sorted(set(itens[itens.codigo.isna()].nome))
        if sem_d:
            log(f"  Fortaleza: SDP sem vereador identificado: {', '.join(sem_d)}")
        despesas = itens[itens.codigo.notna()].astype({"codigo": int})[["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"]]
        com_valor = despesas[despesas.valor.abs() >= 0.5]
        meses_sdp = {int(c): set(g.ano * 100 + g.mes) for c, g in com_valor.groupby("codigo")}
        com_despesa = com_valor.assign(am=com_valor.ano * 100 + com_valor.mes).groupby("am").codigo.nunique()
        publicados = {int(am) for am, n in com_despesa.items() if n >= CFG["vagas"]}  # despesa para todas as cadeiras
    # no cargo pelas posses e licenças do SAPL: a folha paga o titular licenciado e o suplente no mesmo mês. O salário de
    # cada mês continua o da folha (o subsídio pelos dias na folha): só o no cargo muda
    ganha, historico = None, False
    eventos = licencas(mand)
    if eventos and ultimo_folha:
        dia = lambda t: date.fromisoformat(str(t)[:10]) if str(t or "").strip() else None
        pela_folha = {}
        for l in linhas_m:
            pela_folha.setdefault(int(l["codigo"]), []).append((dia(l["inicio"]), dia(l["fim"])))
        fim_sapl = {int(p): dia(f) for p, f in zip(mand.parlamentar, mand.fim) if dia(f)}
        a_, m_ = divmod(ultimo_folha, 100)
        novos, usadas = exercicio_pelo_sapl(pela_folha, eventos, fim_sapl, date.fromisoformat(comum.hoje_iso()),
                                            date(a_, m_, monthrange(a_, m_)[1]), lista)
        ganha = _salario_pela_folha(pela_folha, subsidio, min(ate, ultimo_folha))
        # o mês inteiro sem SDP não conta no cargo, e o titular com SDP volta (sem_sdp): a posse sem observação e a volta
        # do titular que o SAPL não registra
        novos, tirados, voltou = sem_sdp(novos, meses_sdp, publicados, eventos, pela_folha)
        nomes_v = dict(zip(ver.codigo, ver.nome))
        for txt, dic in (("meses inteiros sem SDP fora do cargo", tirados), ("titular de volta pelo SDP, desde o mês", voltou)):
            if dic:
                log(f"  Fortaleza: {txt}: " + "; ".join(
                    f"{nomes_v.get(c)} ({', '.join(f'{m % 100:02d}/{m // 100}' for m in ms)})" for c, ms in sorted(dic.items())))
        linhas_m = [{"codigo": c, "inicio": i.isoformat(), "fim": f.isoformat() if f else ""} for c, ps in novos.items() for i, f in ps]
        historico = usadas > 0
        log(f"  Fortaleza: no cargo pelas posses do SAPL ({usadas} de {len(eventos)} posses usadas)")
    mandatos_df = pd.DataFrame(linhas_m, columns=["codigo", "inicio", "fim"])
    verba_mes = {}
    cfg = dict(CFG, ultimo_mes=min(ate, ultimo_folha or ate), subsidio=subsidio, verba_mes=verba_mes,
               lista_oficial=ativos is not None,  # os "ativos" do SAPL
               historico_oficial=historico, oc_por_dia=historico, manter_pagos=ganha is not None, pago_em_licenca=ganha is not None,
               notas=list(CFG["notas"]) if historico else [],
               subsidio_folha=False)  # o salário continua o subsídio pelos dias na folha  # os meses passados pelas posses do SAPL
    r = comum.montar(cfg, tipos, ver.drop(columns=["_urna", "_civil"]), mandatos_df, ganha=ganha, despesas=despesas)
    if sem_lista and r:
        r[0]["_recusar"] = f"no cargo sem a lista de quem está em exercício: {sem_lista}"
    return r


def _salario_pela_folha(periodos, subsidio, ate):
    """O subsídio de cada mês pelos dias na folha (o que o site mostrava antes de o no cargo sair das posses do SAPL):
    DataFrame ano, mes, codigo, categoria, valor."""
    linhas = []
    for c, ps in periodos.items():
        for a, m in comum.meses(INICIO, ate):
            dias = comum.dias_no_mes(ps, a, m)
            v = next((x for de, x in reversed(subsidio) if a * 100 + m >= de), 0)
            if dias and v:
                linhas.append({"ano": a, "mes": m, "codigo": c, "categoria": "salario", "valor": v * dias / monthrange(a, m)[1]})
    return pd.DataFrame(linhas, columns=["ano", "mes", "codigo", "categoria", "valor"])
