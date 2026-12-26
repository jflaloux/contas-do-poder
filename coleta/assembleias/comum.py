"""Parte comum dos robôs das Assembleias Legislativas.

- tse_2022(uf): eleitos e suplentes a deputado estadual (ou distrital) em 2022, do arquivo de candidatos do TSE
  (nome de urna, nome civil, partido, gênero, situação), para completar o que a Assembleia não publica.
- achar(nome, tse): o candidato pelo nome parlamentar (igual, ou compatível quando um dos dois vem abreviado).
- escrever(): junta os estados em site/dados/assembleias.json, no mesmo formato de site/dados/camaras.json (com
  "estados" no lugar de "cidades") e busca as fotos com licença livre no Wikimedia Commons, como nas prefeituras.
"""
import csv
import io
import json
import re
import zipfile
from datetime import datetime

from ..config import CACHE, RAIZ
from ..util import TempoEsgotado, arquivo_eleitoral, gravar_json, gravar_linhas, log, normalizar_nome

SAIDA = RAIZ / "site" / "dados" / "assembleias.json"
TSE = "https://cdn.tse.jus.br/estatistica/sead/odsele/consulta_cand/consulta_cand_2022.zip"
TSE_ZIP = CACHE / "assembleias" / "consulta_cand_2022.zip"
CODIGOS_UF = {"RO": 11, "AC": 12, "AM": 13, "RR": 14, "PA": 15, "AP": 16, "TO": 17, "MA": 21, "PI": 22, "CE": 23, "RN": 24, "PB": 25,
              "PE": 26, "AL": 27, "SE": 28, "BA": 29, "MG": 31, "ES": 32, "RJ": 33, "SP": 35, "PR": 41, "SC": 42, "RS": 43, "MS": 50,
              "MT": 51, "GO": 52, "DF": 53}


def tse_2022(uf):
    """{nome de urna normalizado: {...}} dos candidatos a deputado estadual/distrital eleitos ou suplentes em 2022."""
    arquivo_eleitoral(TSE, TSE_ZIP, None, "Assembleias: arquivo de candidatos de 2022 do TSE (~4 MB)", timeout=300)
    saida = {}
    with zipfile.ZipFile(TSE_ZIP) as z, z.open(f"consulta_cand_2022_{uf}.csv") as f:
        for l in csv.DictReader(io.TextIOWrapper(f, encoding="latin1"), delimiter=";"):
            if l["CD_CARGO"] not in ("7", "8") or l["NR_TURNO"] != "1":
                continue
            sit = l["DS_SIT_TOT_TURNO"]
            if not (sit.startswith("ELEITO") or sit == "SUPLENTE"):
                continue
            saida[normalizar_nome(l["NM_URNA_CANDIDATO"])] = {
                "sq": l["SQ_CANDIDATO"], "urna": l["NM_URNA_CANDIDATO"].strip(), "nome": l["NM_CANDIDATO"].strip(), "partido": l["SG_PARTIDO"].strip(),
                "genero": "F" if l["DS_GENERO"].upper().startswith("FEM") else "M", "eleito": "eleito" if sit.startswith("ELEITO") else "suplente"}
    return saida


_TITULOS = {"DR", "DRA", "DOUTOR", "DOUTORA", "PROF", "PROFA", "PROFESSOR", "PROFESSORA", "DELEGADO", "DELEGADA", "CAPITAO", "CORONEL",
            "TENENTE", "PASTOR", "PASTORA", "AGENTE", "FEDERAL", "SARGENTO", "SOLDADO", "MAJOR", "CABO", "BISPO", "IRMAO", "IRMA", "DO", "DA",
            "DE", "DOS", "DAS", "E", "CEL", "CAP", "SGT", "TEN", "DEP", "DEPUTADO", "DEPUTADA", "JUNIOR", "FILHO", "NETO"}


def _palavras(nome):
    return [w for w in re.sub(r"[^A-Z ]", " ", normalizar_nome(nome)).split() if w not in _TITULOS and len(w) > 1]


def achar(nome, tse):
    """O candidato pelo nome parlamentar: igual; ou compatível (um dos dois abreviado); ou, por último, o único eleito ou
    suplente cujo nome de urna ou nome civil tem pelo menos duas das palavras do nome parlamentar (sem títulos)."""
    from ..vereadores.comum import compativel
    n = normalizar_nome(nome)
    if n in tse:
        return tse[n]
    achados = list({(v.get("sq") or v.get("mat") or v["nome"]): v for k, v in tse.items() if compativel(n, k) or compativel(n, normalizar_nome(v["nome"]))}.values())
    if len(achados) == 1:
        return achados[0]
    p = set(_palavras(nome))
    if len(p) == 1:  # um nome só ("Hashioka", "Cel. David"): vale se só um eleito tem essa palavra no nome
        unico = list({(v.get("sq") or v.get("mat") or v["nome"]): v for v in tse.values()
                      if v["eleito"] == "eleito" and p & (set(_palavras(v["urna"])) | set(_palavras(v["nome"])))}.values())
        return unico[0] if len(unico) == 1 else None
    if len(p) < 2:
        return None
    melhor = {}
    for v in tse.values():
        comuns = max(len(p & set(_palavras(v["urna"]))), len(p & set(_palavras(v["nome"]))))
        if comuns >= 2:
            melhor.setdefault(comuns, []).append(v)
    if not melhor:
        return None
    topo = list({(v.get("sq") or v.get("mat") or v["nome"]): v for v in melhor[max(melhor)]}.values())  # a mesma pessoa por dois nomes conta uma vez
    eleitos = [v for v in topo if v["eleito"] == "eleito"]
    return topo[0] if len(topo) == 1 else (eleitos[0] if len(eleitos) == 1 else None)


TSE_2026 = CACHE / "assembleias" / "consulta_cand_2026.zip"


def partido_2026(uf):
    """{nome civil normalizado: partido} de quem se candidatou em 2026 no estado (o partido de hoje, depois da janela
    partidária). Só o nome e o partido são lidos do arquivo do TSE."""
    arquivo_eleitoral(TSE.replace("2022", "2026"), TSE_2026, None, "Assembleias: arquivo de candidatos de 2026 do TSE", timeout=300)
    saida = {}
    with zipfile.ZipFile(TSE_2026) as z, z.open(f"consulta_cand_2026_{uf}.csv") as f:
        for l in csv.DictReader(io.TextIOWrapper(f, encoding="latin1"), delimiter=";"):
            saida[normalizar_nome(l["NM_CANDIDATO"])] = l["SG_PARTIDO"].strip()
    return saida


def periodos(meses_com_dados, ultimo_dado, ultimo_mes, folga=2):
    """Meses (AAAAMM) em que o deputado aparece nos dados -> períodos no cargo [(inicio, fim)] (texto AAAA-MM-DD).
    Buracos de até `folga` meses entre dois meses com dados contam como meses no cargo (só não houve reembolso), e quem
    aparece num dos `folga` últimos meses com dados continua no cargo (período sem fim)."""
    from ..vereadores.comum import mes_seguinte, periodos_de_meses
    ms = sorted(set(int(x) for x in meses_com_dados))
    cheios = set(ms)
    for a, b in zip(ms, ms[1:]):
        x, passos = mes_seguinte(a), 0
        while x < b and passos < folga:
            x, passos = mes_seguinte(x), passos + 1
        if x == b:
            x = mes_seguinte(a)
            while x < b:
                cheios.add(x)
                x = mes_seguinte(x)
    recente = ms and ms[-1] >= _menos(ultimo_dado, folga - 1)
    if recente:  # no cargo até hoje
        x = ms[-1]
        while x < ultimo_mes:
            x = mes_seguinte(x)
            cheios.add(x)
    return periodos_de_meses(sorted(cheios), ultimo_mes, aberto=bool(recente))


def _menos(am, n):
    from ..vereadores.comum import menos_meses
    return menos_meses(am, n)


# Quem está em exercício hoje. A folha e a verba dizem quem recebeu em cada mês, mas não quem está no cargo: o titular
# licenciado (secretário de Estado, licença de saúde) pode continuar na folha, o suplente pode ficar na folha do mês em
# que o titular voltou, e quem não prestou contas nos últimos meses continua no cargo. Onde a Assembleia publica a lista
# de quem está em exercício, ela decide o "no cargo" de hoje (aplicar_hoje); a folha e a verba dizem desde quando.
EM_EXERCICIO = "em_exercicio.csv"


def gravar_em_exercicio(pasta, nomes, vagas, fonte, rotulo=""):
    """Grava a lista oficial de quem está em exercício hoje (nomes como a Assembleia escreve). Só grava se a lista parece
    inteira (entre 80% e 120% das vagas): uma página quebrada não tira ninguém do cargo nem põe ninguém, e a lista que não
    veio inteira vai para a situação (lista_nao_abriu). Lista gravada: a falha anterior, se houver, sai da situação."""
    import time
    from .. import util
    nomes = sorted({" ".join(str(n).split()) for n in nomes if str(n).strip()})
    if not (0.8 * vagas <= len(nomes) <= 1.2 * vagas):
        lista_nao_abriu(pasta, f"veio com {len(nomes)} nomes para {vagas} vagas", rotulo)
        return False
    ok = gravar_linhas(pasta / EM_EXERCICIO, ["nome", "visto_em", "fonte"],
                       [[n, time.strftime("%Y-%m-%d"), fonte] for n in nomes], dicionarios=False)
    if ok:  # recusada por perda de cobertura, a própria gravação já marcou a falha
        util.anotar_leitura(pasta / EM_EXERCICIO, fonte=util._fonte_atual)
    return ok


def _dia_br(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if len(iso) >= 10 else iso


def motivo_da_falha(erro):
    """O que aconteceu, em poucas palavras (util.tipo_do_erro); erro que não é de rede vai com o texto dele."""
    from .. import util
    if isinstance(erro, str):
        return erro
    motivo = util.tipo_do_erro(erro)
    return f"{motivo}: {str(erro)[:150]}" if motivo == type(erro).__name__ and str(erro) else motivo


def lista_nao_abriu(pasta, erro, rotulo=""):
    """A lista oficial de quem está em exercício não abriu (ou não veio inteira): fica a gravada, e a falha vai para o log e
    para a situação da fonte, com o dia da última lista lida (util.anotar_leitura: recusa do tipo "leitura", que não para a
    rodada nem conta alerta na conferência; sai quando a lista volta, em gravar_em_exercicio). `erro`: a exceção ou o texto.
    Até 12/2026, a falha só ia para o log, e a lista velha continuava decidindo o "no cargo" sem ninguém saber (Piauí)."""
    from .. import util
    motivo = motivo_da_falha(erro)
    arq = pasta / EM_EXERCICIO
    visto = ""
    if arq.exists():
        with open(arq, encoding="utf-8") as f:
            visto = max((str(l.get("visto_em") or "") for l in csv.DictReader(f)), default="")[:10]
    log(f"  {rotulo or pasta.name}: a lista oficial de quem está em exercício não abriu ({motivo}); "
        + (f"fica a lida em {_dia_br(visto)}" if visto else "não há lista gravada"))
    # na situação, o dia da lista que ficou vem antes do motivo (a tabela de situacao.md corta o texto em 120 caracteres)
    util.anotar_leitura(arq, erro=(f"fica a lista de {_dia_br(visto)}" if visto else "sem lista gravada") + f" ({motivo})",
                        fonte=util._fonte_atual, lista_de=visto or None)


def atualizar_em_exercicio(pasta, ler, vagas, fonte, rotulo=""):
    """Lê a lista oficial de quem está em exercício (`ler()`: os nomes) e grava (gravar_em_exercicio). Se a leitura falhar
    (403, prazo, página fora do ar, mudança de formato), fica a lista gravada, e a falha vai para o log e para a situação
    (lista_nao_abriu), sem parar a coleta. O fim do tempo da rodada (TempoEsgotado) segue para cima. True se gravou."""
    try:
        nomes = ler()
    except TempoEsgotado:
        raise
    except Exception as e:  # noqa: BLE001 — sem a lista, fica a gravada (e a situação mostra)
        lista_nao_abriu(pasta, e, rotulo)
        return False
    return gravar_em_exercicio(pasta, nomes, vagas, fonte, rotulo)


def inicio_legislatura(hoje, municipal=False):
    """Primeiro dia da legislatura em curso em `hoje` (date): Assembleias, 1º de fevereiro de 2023, 2027, 2031...;
    Câmaras municipais, 1º de janeiro de 2025, 2029..."""
    from datetime import date
    base, mes = (2021, 1) if municipal else (2023, 2)
    a = hoje.year - (hoje.year - base) % 4
    if date(a, mes, 1) > hoje:
        a -= 4
    return date(a, mes, 1)


def ler_em_exercicio(pasta, municipal=False):
    """[nomes] da lista oficial gravada, ou None (sem lista: o "no cargo" sai só da folha e da verba, e a conferência
    trata o lugar como sem lista oficial). Lista velha não decide: mais de vc.LISTA_VALE_DIAS dias (60) desde a leitura
    (o robô sai sem gravar quando o portal não abre) ou lida antes do começo da legislatura em curso (a de antes de
    01/02/2027 não vale para os deputados que tomam posse nesse dia)."""
    from ..vereadores import comum as vc
    arq = pasta / EM_EXERCICIO
    if not arq.exists():
        return None
    with open(arq, encoding="utf-8") as f:
        linhas = list(csv.DictReader(f))
    if not linhas:
        return None
    visto = max(str(l.get("visto_em") or "") for l in linhas)[:10]
    if not vc.lista_recente(visto):
        log(f"  {pasta.name}: a lista oficial de quem está em exercício é de {visto or 'data desconhecida'} (mais de "
            f"{vc.LISTA_VALE_DIAS} dias): não decide quem está no cargo; vale a folha e a verba")
        return None
    if visto < inicio_legislatura(vc.HOJE, municipal).isoformat():
        log(f"  {pasta.name}: a lista oficial de quem está em exercício ({visto}) é da legislatura anterior: não decide "
            "quem está no cargo; vale a folha e a verba")
        return None
    return [l["nome"] for l in linhas]


def codigos_por_nome(nomes, ver, uf, apelidos=None):
    """{nome da lista oficial: código da pessoa em `ver` (dicts com codigo, nome, nome_civil) ou None}, pelo nome parlamentar
    comparado com o nome, o nome civil e o nome de urna do TSE (`apelidos`: {nome da lista: nome civil})."""
    apelidos = {normalizar_nome(k): v for k, v in (apelidos or {}).items()}
    tse = tse_2022(uf)
    alvos = {}
    for v in ver:
        t = achar(v["nome"], tse) or {}
        for n in {v["nome"], v.get("nome_civil") or "", t.get("urna", ""), t.get("nome", "")} - {""}:
            alvos.setdefault(normalizar_nome(re.sub(r"[´'`’]", "", n)), {"nome": v.get("nome_civil") or v["nome"], "urna": v["nome"], "eleito": "eleito", "mat": v["codigo"]})
    saida = {}
    for n in nomes:
        a = achar(re.sub(r"[´'`’]", "", apelidos.get(normalizar_nome(n), n)), alvos)  # "Kaká D´Ávila" = "Kaká dÁvila"
        saida[n] = a["mat"] if a else None
    return saida


def casar_em_exercicio(nomes, ver, uf, apelidos=None, sem_dados=None):
    """{codigo: True/False} de cada pessoa de `ver` (dicts com codigo, nome, nome_civil) pela lista oficial `nomes`
    (o nome parlamentar, comparado com o nome, o nome civil e o nome de urna do TSE; `apelidos`: {nome da lista: nome
    civil} para quem mudou de nome parlamentar). `sem_dados`: lista que recebe os nomes da lista oficial sem dados nossos
    (o suplente que assumiu e ainda não aparece na verba nem na folha publicadas)."""
    atual, sem = {}, []
    for n, codigo in codigos_por_nome(nomes, ver, uf, apelidos).items():
        if codigo is not None:
            atual[codigo] = True
        else:
            sem.append(n)
    if sem:
        log(f"  {uf}: em exercício pela lista da Assembleia, sem dados nossos: {', '.join(sem)}")
    if sem_dados is not None:
        sem_dados.extend(sem)
    return {v["codigo"]: atual.get(v["codigo"], False) for v in ver}


def aplicar_hoje(mandatos, atual, ultimo_dado, fins=None, folga=2, pagos=()):
    """Acerta os períodos (lista de dicts codigo/inicio/fim, fim "" = no cargo) pela lista oficial de hoje. Quem está fora
    da lista e em `pagos` (o licenciado que continua recebendo da Casa) fica com o período aberto: quem tira essa pessoa
    do "no cargo" é cfg["fora_hoje"] (fora_hoje(atual)), no vereadores.comum.montar.
    - na lista e sem período aberto: está no cargo, só não aparece nos últimos meses. Se o último período acabou há até
      `folga` meses do último mês com dados, ele fica aberto; se acabou antes, um período novo começa no último mês com
      dados (o tempo no meio, sem dado nenhum, fica de fora, como antes);
    - fora da lista e com período aberto: o período fecha na data que a Assembleia publica (`fins`, {codigo: "AAAA-MM-DD"})
      ou, sem ela, no fim do último mês com dados.
    Sem lista (atual None), nada muda."""
    from calendar import monthrange
    if not atual:
        return mandatos
    fins = fins or {}
    a, m = divmod(int(ultimo_dado), 100)
    fim_dados = f"{a}-{m:02d}-{monthrange(a, m)[1]:02d}"
    limite = _menos(int(ultimo_dado), folga + 1)
    por_cod = {}
    for p in mandatos:
        por_cod.setdefault(p["codigo"], []).append(p)
    for cod, ps in por_cod.items():
        if cod not in atual:
            continue
        ps.sort(key=lambda p: p["inicio"])
        aberto = [p for p in ps if not (isinstance(p["fim"], str) and p["fim"].strip())]
        if (atual[cod] or cod in pagos) and not aberto:  # no cargo, ou licenciado e recebendo: o período continua
            if int(str(ps[-1]["fim"])[:7].replace("-", "")) >= limite:
                ps[-1]["fim"] = ""
            else:
                mandatos.append({**ps[-1], "inicio": f"{a}-{m:02d}-01", "fim": ""})
        elif not atual[cod] and aberto and cod not in pagos:
            for p in aberto:
                fim = fins.get(cod) or fim_dados
                p["fim"] = max(fim, p["inicio"])
    return mandatos


def fora_hoje(atual):
    """Para cfg["fora_hoje"]: os códigos que a lista oficial não mostra em exercício hoje."""
    return {c for c, a in (atual or {}).items() if not a}


def codigo_de(nome, tse_info):
    """Número estável para quem não tem matrícula nos dados abertos: o SQ do candidato no TSE (ou um CRC do nome)."""
    import zlib
    if tse_info and tse_info.get("sq", "").isdigit():
        return int(tse_info["sq"])
    return zlib.crc32(normalizar_nome(nome).encode())


def _fotos_tse(pessoas):
    """Foto da candidatura de 2022 no TSE (coleta/fotos_tse.py) para quem ainda não tem foto: só quando o nome civil do
    deputado é exatamente o de um único candidato a deputado estadual (ou distrital) da UF."""
    from .. import fotos_tse
    por_uf = {}
    for p in pessoas:
        por_uf.setdefault(p["uf"], []).append(p)
    return sum(fotos_tse.por_nome(2022, uf, ps, ("7", "8")) for uf, ps in por_uf.items())


def _fotos(pessoas):
    """Fotos com licença livre no Wikimedia Commons (as mesmas regras do governo federal e das prefeituras)."""
    from .. import fotos as F
    antigo = F.CARGO_OK
    F.CARGO_OK = re.compile(r"deputad|politic|polític|legislat", re.I)
    try:
        return F._governo_commons([{"id": p["id"], "nome": p["n"], "nome_civil": p["nc"], "casa": "executivo"} for p in pessoas if p["x"]], limite=40)
    finally:
        F.CARGO_OK = antigo


def escrever(resultados, tipos, baixar_fotos=True):
    """resultados: [(meta, pessoas), ...] -> site/dados/assembleias.json."""
    todas = [p for _, ps in resultados for p in ps]
    if baixar_fotos and todas:
        try:
            novas = _fotos_tse([p for p in todas if p["x"]])
            if novas:
                log(f"  {novas} fotos novas de deputados estaduais (candidatura de 2022 no TSE)")
            novas = _fotos(todas)
            if novas:
                log(f"  {novas} fotos novas de deputados estaduais (Wikimedia Commons)")
        except TempoEsgotado:
            raise
        except Exception as e:  # noqa: BLE001 — foto é opcional
            log(f"  Fotos das Assembleias: {e}")
    from ..fotos import CREDITOS
    creditos = json.loads(CREDITOS.read_text(encoding="utf-8")).get("fotos", {}) if CREDITOS.exists() else {}
    for p in todas:
        arq = RAIZ / "site" / "fotos" / f"{p['id']}.webp"
        c = creditos.get(p["id"])
        if arq.exists() and c and c.get("arquivo"):
            p["f"] = f"fotos/{p['id']}.webp"
            p["fc"] = {"a": c.get("autor"), "l": c.get("licenca"), "u": c.get("pagina")}
    dados = {"meta": {"gerado_em": datetime.now().isoformat(timespec="seconds"), "tipos": tipos.lista,
                      "categorias": {"verba_gabinete": {"grupo": "custa", "nome": "Verba do gabinete"}},
                      "estados": {meta["uf"]: meta for meta, ps in resultados if ps}},
             "p": todas}
    # estado que não passaria na conferência das cadeiras (mais no cargo que cadeiras, menos que o mínimo): fica a parte
    # anterior dele (vereadores.comum.trava_cadeiras)
    from ..vereadores.comum import trava_cadeiras
    dados = trava_cadeiras(dados, SAIDA, "uf", ("meta", "estados"))
    if gravar_json(SAIDA, dados, grupo="uf"):  # estado que sumiu ou perdeu muita gente: fica o arquivo anterior
        log(f"Site: {SAIDA.relative_to(RAIZ)} ({SAIDA.stat().st_size / 1e3:.0f} KB, {len(resultados)} estados, {len(todas)} deputados)")
    return dados


def por_dia_oficial(mandatos, exercicio, ultimo_dado, com_verba, avisos, fonte="na fonte oficial"):
    """Os períodos de cada pessoa (dicts codigo/inicio/fim, pelos meses da verba e da folha) com os dias exatos da fonte
    oficial de exercício (`exercicio`: {codigo: [(de, até)]}: o SAPL no Piauí, os afastamentos em Goiás) em cada mês desses
    períodos até `ultimo_dado`. Mês sem nenhum dia em exercício na fonte sai, menos o mês com verba (`com_verba`: {codigo:
    {AAAAMM}}), que fica inteiro (e um aviso). Nenhum mês é acrescentado: o dia em exercício na fonte fora dos meses da verba
    (o titular que voltou por 1 ou 2 dias sem usar a verba, por exemplo) não entra, para não contar como mês no cargo, na média
    da verba, um mês de 1 dia. A folha e a verba de cada mês seguem com a pessoa; o subsídio da lei (onde não há folha, como em
    Goiás) é proporcional aos dias. Quem não está na fonte fica como estava."""
    from calendar import monthrange
    from datetime import date, timedelta
    fim_de = lambda am: date(am // 100, am % 100, monthrange(am // 100, am % 100)[1])
    limite = fim_de(ultimo_dado)
    saida, por = [], {}
    for m in mandatos:
        por.setdefault(m["codigo"], []).append(m)
    for codigo, ms in por.items():
        ivs = exercicio.get(codigo)
        if not ivs:
            saida += ms
            continue
        aberto = any(not m["fim"] for m in ms)
        antes = set()  # os dias dos períodos pela verba e pela folha
        for m in ms:
            d, f = date.fromisoformat(m["inicio"]), min(date.fromisoformat(m["fim"]) if m["fim"] else limite, limite)
            while d <= f:
                antes.add(d)
                d += timedelta(days=1)
        meses = {d.year * 100 + d.month for d in antes}
        dias = set()
        for am in sorted(meses):
            todos = [date(am // 100, am % 100, x) for x in range(1, fim_de(am).day + 1)]
            no_sapl = {d for d in todos if any(a <= d <= b for a, b in ivs)}
            if no_sapl:
                dias |= no_sapl
            elif am in com_verba.get(codigo, ()) and any(d in antes for d in todos):
                dias |= {d for d in todos if d in antes}
                avisos.append(f"{codigo}: {am % 100:02d}/{am // 100} com verba e sem dia em exercício {fonte}; fica o mês")
        juntos = []
        for d in sorted(dias):
            if juntos and juntos[-1][1] + timedelta(days=1) == d:
                juntos[-1][1] = d
            else:
                juntos.append([d, d])
        for i, (a, b) in enumerate(juntos):
            ultimo = i == len(juntos) - 1
            saida.append({"codigo": codigo, "inicio": a.isoformat(), "fim": "" if ultimo and aberto and b >= limite else b.isoformat()})
    return saida
