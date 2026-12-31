"""Situação das fontes: de cada uma, o último mês que está no site, a última coleta que deu certo (e onde: exterior
ou Brasil) e a última falha. Sai em dados/processados/situacao.md (e .json), no fim de cada rodada.

- "falhando": a última tentativa falhou em todos os lugares que tentaram (o site continua com o que já tinha);
- "atrasada": o último mês no site está 3 meses ou mais atrás do último mês fechado (pode ser só o atraso da própria
  fonte: Minas e São Paulo, por exemplo, publicam a folha com alguns meses de atraso), ou a última coleta certa tem mais de
  40 dias (sem_coleta_recente);
- "lista antiga": a coleta deu certo, e só a lista oficial de quem está em exercício (Assembleias e Câmaras; no Piauí, com os
  mandatos do mesmo SAPL) não abriu: fica a lista gravada (listas_antigas). Não é problema da rodada (fica fora de "quebrou" e "continua", em "listas_antigas" do
  resumo), e o site mostra a frase própria dela, fora das fontes que quebraram;
- "ok".
Na rodada do GitHub, o relatório aparece no resumo da execução; na do Brasil, as fontes com problema viram um aviso.

Resumo da rodada (dados/processados/rodada-resumo.json): o que quebrou desde a rodada anterior, o que voltou e o que
continua com problema ("falhando" ou "atrasada"; o atraso da própria fonte não conta). A rodada é a semana que começa
na terça (a do GitHub, de manhã, e a do Brasil, à tarde ou nos dias seguintes, são a mesma rodada): rodar de novo na
mesma semana atualiza a rodada da semana, e a comparação é sempre com o fim da semana anterior. O arquivo guarda o
histórico das últimas 26 rodadas, para ver quais fontes dão trabalho (dados/processados/raio-x-fontes.md).
"""
import json
from collections import Counter
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from . import onde
from .config import PROCESSADOS, RAIZ
from .util import desde_da_recusa, instante, ler_recusas, log, parte_no_arquivo, tipo_da_recusa

SITE = RAIZ / "site" / "dados"
# atrasos que a própria fonte explica (não são falha do robô): aparecem como "atrasada (fonte)"
ATRASOS_CONHECIDOS = {
    "folhas/MG": "a Secretaria de Planejamento publica a folha com alguns meses de atraso",
    "folhas/SP": "o Estado publica a série histórica da remuneração com meses de atraso",
    "assembleias/rj": "a Alerj publica o mês de cada gabinete depois de analisar a prestação de contas",
    "assembleias/ma": "a Alema publica a prestação de contas de cada deputado com meses de atraso; o site vai até o último mês com 80% dos deputados",
    "folhas/AC": "o Portal da Transparência do Acre não tem a folha de ago/2026 em diante (a busca de qualquer nome volta vazia; "
                 "conferido em 10/11/2026)",
    "prefeituras/fortaleza": "o portal de dados abertos de Fortaleza publicou a relação de servidores só até jul/2026 (conferido em "
                             "10/11/2026); a reserva do TCE-CE cobre os meses seguintes",
    "judiciario/stm_oficial": "a consulta oficial do STM só completa os meses que o DadosJusBr não tem (jan, mar e abr/2026 e, até o "
                              "DadosJusBr publicar, o mês mais recente): o último mês dela não é o do STM (ver judiciario/stm)",
    # set a nov/2026 em 19/12/2026 (o último mês do STF no site fica em judiciario/stf)
    "judiciario/stf_oficial": "a consulta oficial do STF só completa os meses que o DadosJusBr não tem: o último mês dela não é "
                              "o último mês do STF no site",
    # STM e TSE: o site lê a cópia que o DadosJusBr faz da folha de cada tribunal. O DadosJusBr coleta uma vez por mês (por
    # volta do dia 16), mas não todo órgão todo mês. O STF saiu daqui em 19/12/2026: os meses que o DadosJusBr não tem vêm
    # da consulta do próprio STF (judiciario/stf_oficial), e o STF atrasado passa a ser falha nossa ou atraso do STF, sem
    # texto fixo. O texto vai para o site.
    "judiciario/stm": "os dados do STM vêm da cópia que o DadosJusBr faz da folha publicada pelo STM, e o DadosJusBr publica os "
                      "meses com atraso",
    "judiciario/tse": "os dados do TSE vêm da cópia que o DadosJusBr faz da folha publicada pelo TSE, e o DadosJusBr publica os "
                      "meses com atraso",
}
SAIDA_MD = PROCESSADOS / "situacao.md"
SAIDA_JSON = PROCESSADOS / "situacao.json"
SAIDA_SITE = SITE / "situacao.json"  # a versão pública (página "frescor dos dados"): sem erro técnico nem onde rodou
SAIDA_RODADA = PROCESSADOS / "rodada-resumo.json"
RODADAS_NO_HISTORICO = 26
PROBLEMAS = ("falhando", "atrasada")  # "atrasada (fonte)" não é problema do robô
FUSO = ZoneInfo("America/Sao_Paulo")
GRUPOS = [("federal", "Governo federal e Congresso"), ("judiciario", "Judiciário"), ("folhas", "Governadores"),
          ("viagens", "Viagens dos governadores"),
          ("assembleias", "Assembleias Legislativas"), ("vereadores", "Câmaras Municipais das capitais"),
          ("prefeituras", "Prefeituras das capitais"), ("tce", "Interior (Tribunais de Contas)")]
# grupos cuja fonte tem de aparecer no arquivo do site: sem o último mês lá, a montagem falhou (a cidade ou o estado saiu do site)
NO_SITE = ("vereadores", "prefeituras", "assembleias")


def _ler(nome):
    arq = SITE / nome
    try:
        return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    except ValueError:
        return {}


def _meses_entre(a, b):
    return (b // 100 - a // 100) * 12 + (b % 100 - a % 100)


def _ultimos_meses():
    """{fonte: último mês (AAAAMM) no site}."""
    from . import assembleias, prefeituras, vereadores
    um = {}
    cam, pre, ass = _ler("camaras.json").get("meta", {}), _ler("prefeituras.json").get("meta", {}), _ler("assembleias.json").get("meta", {})
    for m in vereadores.CIDADES:
        um[onde.chave("vereadores", m)] = cam.get("cidades", {}).get(str(m.CFG["cod"]), {}).get("ultimo_mes")
    for m in prefeituras.CIDADES:
        um[onde.chave("prefeituras", m)] = pre.get("cidades", {}).get(str(m.CFG["cod"]), {}).get("ultimo_mes")
    for m in assembleias.ESTADOS:
        um[onde.chave("assembleias", m)] = ass.get("estados", {}).get(m.CFG["uf"], {}).get("ultimo_mes")
    for e in _ler("governadores.json").get("e", []):
        if e.get("m"):
            um[f"folhas/{e['uf']}"] = max(l[0] for l in e["m"])
        if e.get("vgf", {}).get("ate"):  # viagens: o último mês lido (pode não ter viagem nenhuma)
            um[f"viagens/{e['uf']}"] = e["vgf"]["ate"]
    dados = _ler("dados.json").get("meta", {})
    for f in ("camara", "senado"):
        um[f"federal/{f}"] = dados.get("ultimo_mes")
    um["federal/executivo"] = dados.get("ultimo_mes_executivo")
    atv = _ler("atividade.json").get("meta", {})
    datas = [d for d in (atv.get("camara_presenca_ate"), atv.get("senado_votacoes_ate")) if d]
    if datas:  # presença e projetos: o último dia com sessão (Câmara) ou votação nominal (Senado), o mais antigo dos dois
        um["federal/atividade"] = int(min(datas)[:7].replace("-", ""))
    for sigla, m in _ler("judiciario.json").get("meta", {}).get("orgaos", {}).items():
        um[f"judiciario/{sigla.lower()}"] = m.get("ultimo_mes")
    # STM: o DadosJusBr e a consulta oficial (os meses que o DadosJusBr não tem, coleta/judiciario/stm.py) são duas fontes;
    # cada uma fica com o último mês que ela mesma deu (o do site é o maior dos dois)
    if um.get("judiciario/stm"):
        from .judiciario import comum as jcomum
        lidos = [x for x in jcomum.ler_fontes("STM") if int(x.get("pessoas") or 0)]
        dj = [int(x["ano_mes"]) for x in lidos if "dadosjusbr" in (x.get("url") or "")]
        of = [int(x["ano_mes"]) for x in lidos if "stm.jus.br" in (x.get("url") or "")]
        if dj:
            um["judiciario/stm"] = max(dj)
        if of:
            um["judiciario/stm_oficial"] = max(of)
    # STF: o último mês do site (o maior das duas fontes) fica em judiciario/stf; a consulta oficial, só o dela
    from .judiciario import comum as jcomum
    of = [int(x["ano_mes"]) for x in jcomum.ler_fontes("STF") if int(x.get("pessoas") or 0) and "stf.jus.br" in (x.get("url") or "")]
    if of:
        um["judiciario/stf_oficial"] = max(of)
    for pasta in ("interior", "interior-cargo"):  # valor de cada pessoa (PB, CE) e valor por cargo (ES, PE, RJ)
        for arq in sorted((SITE / pasta).glob("*.json")) if (SITE / pasta).exists() else []:
            meta = _ler(f"{pasta}/{arq.name}").get("meta", {})
            if meta.get("ultimo_mes"):
                um[f"tce/{arq.stem}"] = meta["ultimo_mes"]
    return um


_FEDERAL = {"d": "federal/camara", "s": "federal/senado", "e": "federal/executivo", "j": "federal/executivo"}
_PASTAS = [("dados/governadores/folha/", "folhas", str.upper), ("dados/governadores/viagens/", "viagens", str.upper),
           ("dados/assembleias/", "assembleias", str.lower), ("dados/judiciario/", "judiciario", str.lower),
           ("dados/municipios_tce/", "tce", str.lower), ("site/dados/interior/", "tce", str.lower),
           ("site/dados/interior-cargo/", "tce", str.lower),
           # os bens do interior (bens.exportar_site, por cidade): a cidade segurada aparece na fonte do interior daquela UF,
           # para não ficar escondida (23/12/2026); não conta como lugar segurado na conferência (conferir.ARQUIVOS_DOS_LUGARES)
           ("site/dados/bens-interior/", "tce", str.lower)]


def _fontes_da_recusa(arquivo, ev):
    """As fontes (ids da situação) a que uma gravação recusada pertence: a fonte em coleta, quando a recusa foi durante
    a coleta; senão, pelo caminho do arquivo e, nos arquivos do site, pelos grupos que perderam cobertura."""
    if ev.get("fonte"):
        return [ev["fonte"]]
    from . import prefeituras, vereadores
    arquivo = arquivo.split("#", 1)[0]  # recusa de uma parte (util.gravar_json_por_parte): "<arquivo>#cid=<código>"
    grupos = [str(p[0]) for p in ev.get("perdas") or []]
    valor = lambda g: g.split("=", 1)[1] if "=" in g else None
    if arquivo in ("site/dados/camaras.json", "site/dados/prefeituras.json"):
        mods = vereadores.CIDADES if "camaras" in arquivo else prefeituras.CIDADES
        por_cod = {str(m.CFG["cod"]): onde.chave("vereadores" if "camaras" in arquivo else "prefeituras", m) for m in mods}
        return sorted({por_cod[valor(g)] for g in grupos if valor(g) in por_cod})
    if arquivo == "site/dados/assembleias.json":
        return sorted({f"assembleias/{valor(g).lower()}" for g in grupos if valor(g)})
    if arquivo == "site/dados/judiciario.json":
        return sorted({f"judiciario/{valor(g).lower()}" for g in grupos if valor(g)})
    if arquivo == "site/dados/governadores.json":
        return sorted({f"folhas/{valor(g).upper()}" for g in grupos if valor(g)})
    if arquivo == "site/dados/dados.json":
        return sorted({_FEDERAL[valor(g)] for g in grupos if valor(g) in _FEDERAL})
    if arquivo == "site/dados/atividade.json" or arquivo.startswith("dados/atividade/"):
        return ["federal/atividade"]
    if arquivo.startswith("dados/camara/"):
        return ["federal/camara"]
    if arquivo.startswith("dados/portal_transparencia/"):
        return ["federal/executivo"]
    if arquivo.startswith("dados/municipios/"):
        partes = arquivo.split("/")
        if len(partes) > 3:
            return [f"{'prefeituras' if 'prefeitura' in partes[3] else 'vereadores'}/{partes[2]}"]
    for pasta, grupo, caixa in _PASTAS:
        if arquivo.startswith(pasta):
            nome = arquivo[len(pasta):].split("/")[0].split(".")[0]
            return [f"{grupo}/{caixa(nome)}"]
    return []


ROTULO_RECUSA = {"cobertura": "Recusado por perda de cobertura (fica o dado anterior)",
                 "trava": "Segurado pela trava da montagem (não passaria na conferência; fica a parte anterior)",
                 "leitura": "Leitura que falhou (fica a cópia anterior)"}


def recusas_ativas():
    """{fonte: [(texto, desde, tipo)]} e [textos sem fonte] das gravações recusadas (por perda de cobertura ou pela trava
    da montagem, util.tipo_da_recusa) que ainda não foram resolvidas (o último evento do arquivo, nos dois lugares, é a
    recusa). "desde" é o dia em que a recusa começou (util.desde_da_recusa), e não o da última rodada que recusou."""
    por_fonte, sem_fonte, lidos = {}, [], {}
    for arquivo, ev in sorted(ler_recusas().items()):
        if ev.get("estado") != "recusado" or not parte_no_arquivo(arquivo, lidos):  # o lugar que saiu da base não fica recusado
            continue
        desde = desde_da_recusa(ev)
        texto = f"{arquivo}: {ev.get('texto', '')} (desde {desde[:10]})"
        fontes = _fontes_da_recusa(arquivo, ev)
        for f in fontes:
            por_fonte.setdefault(f, []).append((texto, desde, tipo_da_recusa(ev)))
        if not fontes:
            sem_fonte.append(f"{ROTULO_RECUSA[tipo_da_recusa(ev)]}: {texto}")
    return por_fonte, sem_fonte


def _iso_de_br(texto):
    """"fica a lista de 18/12/2026 (...)" -> "2026-12-18" (o texto das recusas de antes do campo lista_de)."""
    import re
    m = re.search(r"fica a lista de (\d\d)/(\d\d)/(\d{4})", texto or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else None


# Arquivos da fonte oficial de quem está em exercício: a lista de hoje (em_exercicio.csv, assembleias.comum.lista_nao_abriu)
# e, no Piauí, os mandatos com os afastamentos e retornos (mandatos_sapl.csv), que vêm do mesmo SAPL e falham junto com a
# lista (até 12/2026, as duas recusas da mesma falha deixavam a fonte como "falhando").
ARQUIVOS_DA_LISTA = ("em_exercicio.csv", "mandatos_sapl.csv")


def listas_antigas():
    """{fonte: {"desde", "lista_de", "n"}} das listas oficiais de quem está em exercício que não abriram e continuam sem abrir
    (recusa do tipo "leitura" de um em_exercicio.csv, assembleias.comum.lista_nao_abriu): o dia em que a falha da lista
    começou, o dia da lista que ficou (None sem lista gravada) e quantas recusas da fonte são da fonte oficial de exercício
    (ARQUIVOS_DA_LISTA: a lista e os mandatos do mesmo SAPL). A fonte só fica como "lista antiga" quando a lista está entre
    as recusas, todas as recusas dela são desses arquivos (recusas_ativas) e a coleta deu certo. Os mandatos só contam com a
    lista quando a falha deles começou junto com a dela ou depois: os que já falhavam antes são outra falha."""
    saida, outros, lidos = {}, {}, {}
    for arquivo, ev in sorted(ler_recusas().items()):
        nome = arquivo.split("#", 1)[0].rsplit("/", 1)[-1]
        if (ev.get("estado") != "recusado" or tipo_da_recusa(ev) != "leitura" or nome not in ARQUIVOS_DA_LISTA
                or not parte_no_arquivo(arquivo, lidos)):
            continue
        for f in _fontes_da_recusa(arquivo, ev):
            if nome != "em_exercicio.csv":  # os mandatos: contam junto, mas o dia e a lista da frase são os da lista
                outros.setdefault(f, []).append(desde_da_recusa(ev))
                continue
            desde, de = desde_da_recusa(ev), ev.get("lista_de") or _iso_de_br(ev.get("texto"))
            x = saida.setdefault(f, {"desde": desde, "lista_de": de, "n": 0})
            x["desde"], x["n"] = min(x["desde"], desde), x["n"] + 1
            x["lista_de"] = min(filter(None, (x["lista_de"], de)), default=None)
    for f, desdes in outros.items():
        if f in saida:
            saida[f]["n"] += sum(instante(d) >= instante(saida[f]["desde"]) for d in desdes)
    return saida


def parte_anterior_em_dia(ba, ultimo_sucesso, falhando):
    """A parte da base federal que veio da base anterior (metadados.json, "base_anterior") já tem a última leitura que deu
    certo? Sim quando a coleta da fonte não está falhando e a base de onde a parte veio (dados_de) foi montada depois do
    último sucesso: é a segunda tentativa no GitHub (rotina/etapa-github.sh, ETAPAS) que releu o Senado e não a Câmara, lida
    na rodada de terça; aí não é falha. A coleta que deu certo com a parte que não entrou na base (erro ao montar) continua
    falha: a base anterior é de antes do sucesso."""
    return bool(ultimo_sucesso) and not falhando and (ba.get("dados_de") or "") >= ultimo_sucesso


SEM_COLETA_DIAS = 40  # sem_coleta_recente: a rodada do Brasil é mensal (de 4 a 5 semanas entre uma e outra)


def sem_coleta_recente(ultimo_sucesso, agora):
    """O texto do motivo, se a última coleta certa da fonte (de qualquer lugar) tem mais de SEM_COLETA_DIAS dias: a fonte não
    está "ok" só porque o último mês do site é o último fechado (nas Câmaras de BH e do Rio, esse mês é o do subsídio da lei, e
    elas ficaram "ok" sem coleta de 02/10 a 12/2026). None se está em dia (ou se nunca houve coleta certa)."""
    if not ultimo_sucesso:
        return None
    dias = (agora - datetime.fromisoformat(ultimo_sucesso)).days
    if dias <= SEM_COLETA_DIAS:
        return None
    return (f"sem coleta certa desde {_dia(ultimo_sucesso)} ({dias} dias): o último mês no site pode ser só o do valor da lei "
            "ou de uma parte que não depende da coleta")


def aviso_equipe_senado(seg):
    """Os avisos da equipe do Senado nos meses fechados (metadados "senado_equipe_segurada", de padronizar._gab_senado): a
    proteção que não rodou, a releitura que difere da base do último commit (ficou a base) e os meses que entraram pela
    releitura. Aviso, sem marcar falha: o publicado é o que já estava."""
    avisos = []
    if seg.get("sem_head"):
        avisos.append(f"Aviso: a equipe dos meses fechados ficou sem a proteção da base do último commit ({seg['sem_head']}); "
                      "se o cache da folha do Senado se perdeu, os meses antigos vieram da lista de comissionados de hoje")
    if seg.get("meses"):
        avisos.append(f"Aviso: a releitura da equipe de {seg['meses']} meses fechados ({seg['senadores']} senadores) difere da "
                      f"base do último commit (R$ {seg['valor_releitura_menos_base']:,.0f}) e ficou como estava; o cache da "
                      "folha do Senado pode ter se perdido (coleta/padronizar.py, segurar_equipe_senado)")
    if seg.get("novos"):
        avisos.append("Aviso: meses fechados que não estavam na base do último commit entraram pela releitura da equipe: "
                      + ", ".join(f"{m % 100:02d}/{m // 100}" for m in seg["novos"][:12]))
    return avisos


def executar():
    from .vereadores.comum import ultimo_mes_fechado
    fechado = ultimo_mes_fechado()
    coletas = {lugar: onde.ler(lugar) for lugar in onde.LUGARES}
    meses = _ultimos_meses()
    recusas, recusas_sem_fonte = recusas_ativas()
    listas = listas_antigas()
    # partes da base federal que vieram da base anterior nesta rodada (coleta/padronizar.py): o site continua com os dados antigos
    try:
        meta = json.loads((PROCESSADOS / "metadados.json").read_text(encoding="utf-8"))
        base_anterior = meta.get("base_anterior") or {}
        segurada = meta.get("senado_equipe_segurada") or {}
    except (OSError, ValueError):
        base_anterior, segurada = {}, {}
    linhas = []
    for ch in sorted(set(meses) | set(coletas["exterior"]) | set(coletas["brasil"]) | set(recusas)):
        tent = {lugar: coletas[lugar].get(ch) for lugar in onde.LUGARES if coletas[lugar].get(ch)}
        if onde._so_brasil(ch):  # só do Brasil: a tentativa antiga de fora (de antes de entrar em SO_BRASIL) não conta
            tent.pop("exterior", None)
        sucessos = [(c["ultimo_sucesso"], lugar) for lugar, c in tent.items() if c.get("ultimo_sucesso")]
        ultimo_ok = max(sucessos) if sucessos else None
        falhando = bool(tent) and all(c.get("falhas", 0) > 0 for c in tent.values())
        um = meses.get(ch)
        fora_do_site = um is None and ch.split("/")[0] in NO_SITE
        recusada = ch in recusas  # gravação recusada por perda de cobertura (util.gravar_com): fica o dado anterior
        # só a lista oficial de quem está em exercício não abriu (todas as recusas da fonte são dela), e a coleta deu certo
        lista = listas.get(ch) if recusada and not falhando and not fora_do_site else None
        lista = lista if lista and lista["n"] == len(recusas[ch]) else None
        falhando = falhando or fora_do_site or (recusada and not lista)
        atraso = _meses_entre(um, fechado) if um else None
        situacao = ("congelada" if ch in onde.CONGELADAS and not (onde.CONGELADAS[ch].get("so_a_verba") and falhando) else
                    "falhando" if falhando else "atrasada (fonte)" if atraso is not None and atraso >= 3 and ch in ATRASOS_CONHECIDOS
                    else "atrasada" if atraso is not None and atraso >= 3 else "lista antiga" if lista else "ok")
        erro = next((c.get("ultimo_erro") for lugar, c in tent.items() if c.get("falhas", 0) > 0), None)
        if not erro:  # aviso da última coleta (não é falha)
            erro = next((f"Aviso: {c['aviso']}" for lugar, c in tent.items() if c.get("aviso")), None)
        parada = sem_coleta_recente(ultimo_ok and ultimo_ok[0], datetime.now())
        if situacao in ("ok", "lista antiga") and parada:
            situacao = "atrasada"
            erro = parada + (f". {erro}" if erro else "")
        if situacao == "congelada":
            cg = onde.CONGELADAS[ch]
            erro = cg["motivo"] + (f" (ATENÇÃO: a última coleta trouxe mês depois de {cg['ate']}: a fonte pode ter voltado; "
                                   "tirar de onde.CONGELADAS)" if um and um > cg["ate"] and not cg.get("so_a_verba") else "")
        so_verba = onde.CONGELADAS.get(ch, {}).get("so_a_verba")
        if situacao == "falhando" and so_verba:  # a folha ou a lista falhou de verdade: a falha aparece, e a verba segue congelada
            erro = (f"{erro}. " if erro else "") + f"Verba congelada desde {_dia(onde.CONGELADAS[ch]['desde'])}: {onde.CONGELADAS[ch]['motivo']}"
        if fora_do_site and not erro:
            erro = "não entrou no arquivo do site (a montagem falhou: ver o log da rodada)"
        ba = base_anterior.get(ch.split("/", 1)[1]) if ch.startswith("federal/") else None
        if ba and parte_anterior_em_dia(ba, ultimo_ok and ultimo_ok[0], falhando):
            ba = None
        seg = segurada if ch == "federal/senado" else {}
        avisos = aviso_equipe_senado(seg) if not ba else []  # a equipe dos meses fechados: aviso, sem marcar falha
        if avisos:
            erro = ". ".join(avisos) + (f". {erro}" if erro else "")
        if ba:  # a parte nova não entrou na base: fica a anterior (falha, mesmo que a coleta tenha dado certo)
            falhando, lista = True, None
            situacao = "falhando" if situacao != "congelada" else situacao
            dt = ba.get("dados_de") or ""
            erro = (f"a base desta rodada ficou com os dados de {_dia(dt)} ({ba.get('motivo', '')[:150]})"
                    + (f". {erro}" if erro else ""))
        if recusada and not (erro or "").startswith(("Recusado", "Segurado")):  # o da coleta (onde) já diz a recusa
            # um rótulo para cada tipo de recusa: a perda de cobertura e a parte segurada pela trava da montagem
            erro = ". ".join(f"{ROTULO_RECUSA[tp]}: " + "; ".join(x for x, _, t_ in recusas[ch] if t_ == tp)
                             for tp in ROTULO_RECUSA if any(t_ == tp for _, _, t_ in recusas[ch])) + (f". {erro}" if erro else "")
        falhas = [c.get("primeira_falha") or c.get("ultima_falha") for c in tent.values() if c.get("falhas", 0) > 0]
        falhas += [q for _, q, _ in recusas.get(ch, [])]
        linhas.append({"fonte": ch, "situacao": situacao, "ultimo_mes": um, "meses_atras": atraso,
                       "ultimo_sucesso": ultimo_ok[0] if ultimo_ok else None, "onde": ultimo_ok[1] if ultimo_ok else None,
                       "so_brasil": onde._so_brasil(ch), "falha_desde": min([f for f in falhas if f], default=None) if falhando else None,
                       "erro": erro or (ATRASOS_CONHECIDOS.get(ch) if situacao == "atrasada (fonte)" else None),
                       **({"lista_desde": lista["desde"], "lista_de": lista["lista_de"]} if situacao == "lista antiga" else {})})
    ordem = {"falhando": 0, "atrasada": 1, "atrasada (fonte)": 2, "lista antiga": 3, "congelada": 4, "ok": 5}
    linhas.sort(key=lambda l: (ordem[l["situacao"]], l["fonte"]))
    problemas = [l for l in linhas if l["situacao"] in ("falhando", "atrasada")]
    SAIDA_JSON.write_text(json.dumps({"gerado_em": datetime.now().isoformat(timespec="seconds"), "ultimo_mes_fechado": fechado,
                                      "fontes": linhas}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    resumo = resumir_rodada(linhas)
    fmt = lambda am: f"{am % 100:02d}/{am // 100}" if am else "—"
    md = [f"# Situação das fontes ({datetime.now():%d/%m/%Y %H:%M}, rodada: {onde.LUGAR})", "",
          f"Último mês fechado: {fmt(fechado)}. {len(linhas)} fontes: {sum(l['situacao'] == 'ok' for l in linhas)} ok, "
          f"{sum(l['situacao'] == 'atrasada (fonte)' for l in linhas)} com o atraso da própria fonte, "
          f"{sum(l['situacao'] == 'atrasada' for l in linhas)} atrasadas, {sum(l['situacao'] == 'falhando' for l in linhas)} falhando, "
          f"{sum(l['situacao'] == 'lista antiga' for l in linhas)} com a lista oficial de exercício antiga, "
          f"{sum(l['situacao'] == 'congelada' for l in linhas)} congeladas.", "",
          *_md_rodada(resumo), *_md_reservas(linhas),
          *([f"Gravações recusadas sem fonte conhecida: {'; '.join(recusas_sem_fonte)}", ""]
            if recusas_sem_fonte else []),
          "| Fonte | Situação | Último mês no site | Última coleta certa | Onde | Último erro ou motivo |", "|---|---|---|---|---|---|"]
    planos = _planos()
    for l in linhas:
        plano = f" Plano de queda: {planos[l['fonte']]}" if l["situacao"] in ("falhando", "atrasada") and l["fonte"] in planos else ""
        md.append(f"| {l['fonte']}{' (só do Brasil)' if l['so_brasil'] else ''} | {l['situacao']} | {fmt(l['ultimo_mes'])} | "
                  f"{(l['ultimo_sucesso'] or '—')[:10]} | {l['onde'] or '—'} | {(l['erro'] or '').replace('|', '/')[:120]}{plano.replace('|', '/')} |")
    SAIDA_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    publicar(linhas, fechado, resumo)
    log(f"Situação das fontes: {len(linhas)} fontes, {len(problemas)} com problema (dados/processados/situacao.md)")
    for l in problemas:
        log(f"  {l['fonte']}: {l['situacao']}" + (f" ({l['erro'][:100]})" if l["erro"] else f" (último mês {fmt(l['ultimo_mes'])})"))
    log(f"Rodada da semana de {_dia(resumo['semana'])}" + (f", comparada com a de {_dia(resumo['anterior'])}" if resumo["anterior"] else "")
        + f": {len(resumo['quebrou'])} quebraram, {len(resumo['voltou'])} voltaram, {len(resumo['continua'])} continuam "
        "(dados/processados/rodada-resumo.json)")
    return len(problemas)


def _dia(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso else "—"


def _semana(agora):
    """A rodada a que um momento pertence: a terça-feira em que a semana dela começa (de quarta a segunda, a terça
    anterior)."""
    d = agora.date()
    return (d - timedelta(days=(d.weekday() - 1) % 7)).isoformat()


def resumir_rodada(linhas, agora=None):
    """Grava dados/processados/rodada-resumo.json e devolve o resumo: quebrou (com problema agora e sem problema no fim
    da rodada anterior), voltou (o contrário), continua (com problema nas duas) e quebrou_e_voltou (teve problema em
    alguma execução desta semana, mas não agora nem no fim da anterior). Uma fonte nova que já entra com problema conta
    como "quebrou". Sem rodada anterior no histórico, as quatro listas ficam vazias."""
    agora = agora or datetime.now(FUSO)
    try:
        antes = json.loads(SAIDA_RODADA.read_text(encoding="utf-8")) if SAIDA_RODADA.exists() else {}
    except ValueError:
        antes = {}
    historico = [h for h in antes.get("historico", []) if isinstance(h, dict) and h.get("semana")]
    semana = _semana(agora)
    desta = next((h for h in historico if h["semana"] == semana), {})
    anteriores = sorted((h for h in historico if h["semana"] < semana), key=lambda h: h["semana"])
    base = anteriores[-1] if anteriores else None
    problemas = {l["fonte"]: l["situacao"] for l in linhas if l["situacao"] in PROBLEMAS}
    teve = sorted(set(problemas) | set(desta.get("teve_problema", [])))
    entrada = {"semana": semana, "atualizado_em": agora.isoformat(timespec="seconds"),
               "lugares": sorted(set(desta.get("lugares", [])) | {onde.LUGAR}), "fontes": len(linhas),
               "problemas": dict(sorted(problemas.items())), "teve_problema": teve}
    historico = (anteriores + [entrada])[-RODADAS_NO_HISTORICO:]
    antes_prob = (base or {}).get("problemas", {})
    por_fonte = {l["fonte"]: l for l in linhas}

    def item(f):
        l = por_fonte[f]
        return {"fonte": f, "situacao": l["situacao"], "desde": l.get("falha_desde"), "ultimo_mes": l.get("ultimo_mes"),
                "erro": (l.get("erro") or "")[:200] or None}
    comparar = base is not None  # na primeira rodada com resumo não há com o que comparar: as listas ficam vazias
    resumo = {
        "gerado_em": entrada["atualizado_em"],
        "semana": semana,
        "anterior": base["semana"] if base else None,
        "lugares": entrada["lugares"],
        "quebrou": [item(f) for f in sorted(problemas) if comparar and f not in antes_prob],
        "voltou": [{"fonte": f, "antes": antes_prob[f], "situacao": por_fonte[f]["situacao"] if f in por_fonte else "fora da lista"}
                   for f in sorted(antes_prob) if f not in problemas],
        "continua": [item(f) for f in sorted(problemas) if comparar and f in antes_prob],
        "quebrou_e_voltou": [f for f in teve if comparar and f not in problemas and f not in antes_prob],
        # só a lista oficial de quem está em exercício não abriu: não é problema da rodada, mas aparece aqui e no situacao.md
        "listas_antigas": [{"fonte": l["fonte"], "desde": l.get("lista_desde"), "lista_de": l.get("lista_de")}
                           for l in linhas if l["situacao"] == "lista antiga"],
        "totais": dict(Counter(l["situacao"] for l in linhas)),
        "historico": historico,
    }
    SAIDA_RODADA.write_text(json.dumps(resumo, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return resumo


def _md_rodada(resumo):
    """As linhas do situacao.md sobre a rodada (o que mudou desde a anterior)."""
    if not resumo["anterior"]:
        return [f"Rodada da semana de {_dia(resumo['semana'])}: a primeira com resumo (sem rodada anterior para comparar).", ""]
    md = [f"Desde a rodada anterior (semana de {_dia(resumo['anterior'])}):", ""]
    for chave, nome in (("quebrou", "Quebrou"), ("voltou", "Voltou"), ("continua", "Continua com problema")):
        itens = resumo[chave]
        if chave == "voltou":
            texto = ", ".join(f"{i['fonte']} (agora: {i['situacao']})" for i in itens)
        else:
            texto = ", ".join(f"{i['fonte']} ({i['situacao']}" + (f" desde {_dia(i['desde'])}" if i.get("desde") else "") + ")" for i in itens)
        md.append(f"- {nome}: {texto or 'nada'}.")
    if resumo["quebrou_e_voltou"]:
        md.append(f"- Quebrou e voltou nesta semana: {', '.join(resumo['quebrou_e_voltou'])}.")
    if resumo.get("listas_antigas"):
        md.append("- Lista oficial de quem está em exercício que não abriu (fica a gravada; não conta como problema): "
                  + ", ".join(f"{i['fonte']} (desde {_dia(i['desde'])}, fica a de {_dia(i['lista_de'])})" for i in resumo["listas_antigas"]) + ".")
    return md + [""]


def _nomes_e_links():
    """{fonte: (nome, uf ou None, link oficial)} de cada fonte, pelo que os próprios robôs e arquivos do site dizem.
    Também {"via:" + fonte: nome} de quem não vem direto do órgão (STF, STM e TSE pelo DadosJusBr)."""
    from . import assembleias, prefeituras, vereadores

    def link(cfg, *chaves):
        f = cfg.get("fontes") or {}
        return next((f[k] for k in chaves if f.get(k)), None) or cfg.get("pagina")
    saida = {}
    for m in vereadores.CIDADES:
        saida[onde.chave("vereadores", m)] = (m.CFG.get("casa") or f"Câmara Municipal de {m.CFG['n']}", m.CFG["uf"],
                                              link(m.CFG, "folha", "verba", "gastos"))
    for m in prefeituras.CIDADES:
        saida[onde.chave("prefeituras", m)] = (m.CFG.get("casa") or f"Prefeitura de {m.CFG['n']}", m.CFG["uf"], link(m.CFG, "folha"))
    estados = {}
    for m in assembleias.ESTADOS:
        estados[m.CFG["uf"]] = m.CFG["n"]
        saida[onde.chave("assembleias", m)] = (m.CFG["casa"], m.CFG["uf"], link(m.CFG, "folha", "verba"))
    for e in _ler("governadores.json").get("e", []):
        saida[f"folhas/{e['uf']}"] = (f"Folha de pagamento do governo do estado ({estados.get(e['uf'], e['uf'])})", e["uf"],
                                      (e.get("folha") or {}).get("u"))
        if e.get("vgf"):
            saida[f"viagens/{e['uf']}"] = (f"Viagens do governador e do vice ({estados.get(e['uf'], e['uf'])})", e["uf"], e["vgf"].get("u"))
    fontes = _ler("dados.json").get("meta", {}).get("fontes", {})
    saida["federal/camara"] = ("Câmara dos Deputados", None, fontes.get("camara_api"))
    saida["federal/senado"] = ("Senado Federal", None, fontes.get("senado_legis"))
    saida["federal/executivo"] = ("Governo federal (presidente, vice e ministros): Portal da Transparência", None, fontes.get("portal_transparencia"))
    saida["federal/atividade"] = ("Presença e projetos de deputados federais e senadores (dados abertos da Câmara e do Senado)", None,
                                  "https://dadosabertos.camara.leg.br/swagger/api.html")
    # as Câmaras de todas as cidades (coleta/municipios.py) e a renda de quem trabalha (coleta/renda.py): até 12/2026, o site
    # mostrava a chave interna ("federal/municipios") no lugar do nome
    from .municipios import PAGINA_SICONFI
    from .renda import FONTE as FONTE_RENDA
    from .util import FONTE_TSE
    saida["federal/municipios"] = ("Câmaras Municipais de todas as cidades: custo da Câmara (Tesouro Nacional, Siconfi), "
                                   "vereadores eleitos (TSE) e salário médio da cidade (IBGE)", None, PAGINA_SICONFI)
    # só entra na lista quando o arquivo novo não se leu (util.arquivo_eleitoral), até um download dar certo
    saida[FONTE_TSE] = ("Candidaturas e bens declarados (Tribunal Superior Eleitoral)", None, "https://dadosabertos.tse.jus.br/")
    saida["federal/renda"] = ("Renda de quem trabalha no Brasil (IBGE, PNAD Contínua)", None, FONTE_RENDA)
    for sigla, m in _ler("judiciario.json").get("meta", {}).get("orgaos", {}).items():
        saida[f"judiciario/{sigla.lower()}"] = (m.get("n") or sigla, None, m.get("fonte"))
        if m.get("via") and m["via"] != "oficial":
            saida[f"via:judiciario/{sigla.lower()}"] = m["via"]
        if sigla == "STM":  # os meses que o DadosJusBr não tem, pela consulta oficial (coleta/judiciario/stm.py)
            saida["judiciario/stm_oficial"] = ("Superior Tribunal Militar (consulta oficial, meses que faltam no DadosJusBr)", None,
                                               "https://www2.stm.jus.br/rem_web/index.php/ctrl_remuneracao")
        if sigla == "STF":  # o mesmo pela consulta do STF (coleta/judiciario/stf.py)
            saida["judiciario/stf_oficial"] = ("Supremo Tribunal Federal (consulta oficial, meses que faltam no DadosJusBr)", None,
                                               "https://egesp-portal.stf.jus.br/transparencia/rendimento_folha")
    for pasta in ("interior", "interior-cargo"):
        for arq in sorted((SITE / pasta).glob("*.json")) if (SITE / pasta).exists() else []:
            meta = _ler(f"{pasta}/{arq.name}").get("meta", {})
            quem = "vereadores, prefeitos e vices do interior"
            if meta.get("tipo") == "cargo":
                quem = ("total pago aos cargos de vereador, prefeito e vice no interior" if "prefeito" in meta.get("papeis", [])
                        else "total pago aos vereadores no interior")
            saida[f"tce/{arq.stem}"] = (f"{meta.get('tribunal') or 'Tribunal de Contas'}: {quem} ({estados.get(meta.get('uf'), meta.get('uf'))})",
                                        meta.get("uf"), meta.get("url"))
    return saida


PLANOS = RAIZ / "dados" / "referencia" / "plano-de-queda.json"


def _planos():
    """{fonte: o que fazer quando quebra}, de dados/referencia/plano-de-queda.json (as fontes de risco alto)."""
    try:
        return {p["fonte"]: p["se_quebrar"] for p in json.loads(PLANOS.read_text(encoding="utf-8"))["fontes"]}
    except (OSError, ValueError, KeyError):
        return {}


# Tribunal de Contas como reserva das capitais que ele cobre: quando a fonte própria falha, ou quando o tribunal tem 2
# meses ou mais à frente dela, a página da cidade usa o arquivo do tribunal ("reservas" em site/dados/situacao.json).
# "pessoa": o valor de cada pessoa (TCE-CE); "cargo": o total pago ao cargo (TCE-PE, TCE-ES), que não é o salário de cada um.
RESERVAS_TCE = {
    "vereadores/fortaleza": {"tribunal": "TCE-CE", "arquivo": "interior/ce.json", "cid": "2304400", "tipo": "pessoa", "parte": "camara"},
    "prefeituras/fortaleza": {"tribunal": "TCE-CE", "arquivo": "interior/ce.json", "cid": "2304400", "tipo": "pessoa", "parte": "prefeitura"},
    "vereadores/recife": {"tribunal": "TCE-PE", "arquivo": "interior-cargo/pe.json", "cid": "2611606", "tipo": "cargo", "parte": "camara"},
    "vereadores/joao_pessoa": {"tribunal": "TCE-PB", "arquivo": "interior/pb.json", "cid": "2507507", "tipo": "pessoa", "parte": "camara"},
    "vereadores/vitoria": {"tribunal": "TCE-ES", "arquivo": "interior-cargo/es.json", "cid": "3205309", "tipo": "cargo", "parte": "camara"},
    "prefeituras/vitoria": {"tribunal": "TCE-ES", "arquivo": "interior-cargo/es.json", "cid": "3205309", "tipo": "cargo", "parte": "prefeitura"},
}
AVISO_RESERVA = {
    "pessoa": "A fonte própria não está em dia: estes valores são os que a {casa} informou ao {tribunal}, pessoa por pessoa.",
    "cargo": "A fonte própria não está em dia: estes valores são o total pago ao cargo, como a {casa} informou ao {tribunal}; "
             "não é o salário de cada pessoa.",
}


def reservas_tce(linhas):
    """{fonte: {tribunal, arquivo, cid, tipo, parte, ativa, motivo, ate, aviso}} das capitais com reserva no tribunal."""
    por_fonte = {l["fonte"]: l for l in linhas}
    saida = {}
    for ch, r in RESERVAS_TCE.items():
        l = por_fonte.get(ch, {})
        cidade = _ler(r["arquivo"]).get("m", {}).get(r["cid"], {})
        ate = cidade.get("uc" if r["parte"] == "camara" else "up")
        # o tribunal só serve de reserva se a cidade tem dados do órgão no arquivo: o TCE-PE tem "último mês" da Câmara do
        # Recife (uc), mas a folha dela vem sem nenhum vereador em todos os meses (zc), e não há bloco de vereadores
        if not any(cidade.get(k) for k in (("v", "c") if r["parte"] == "camara" else ("pf", "vp", "sec", "ps"))):
            ate = None
        proprio = l.get("ultimo_mes")
        if l.get("situacao") == "falhando":
            motivo = "a coleta da fonte própria falhou"
        elif ate and (not proprio or _meses_entre(proprio, ate) >= 2):
            motivo = "o tribunal tem meses mais recentes que a fonte própria"
        else:
            motivo = None
        casa = "Câmara Municipal" if r["parte"] == "camara" else "Prefeitura"
        saida[ch] = {**r, "ativa": bool(motivo and ate), "motivo": motivo, "ate": ate,
                     "aviso": AVISO_RESERVA[r["tipo"]].format(casa=casa, tribunal=r["tribunal"])}
    return saida


def _md_reservas(linhas):
    ativas = {k: v for k, v in reservas_tce(linhas).items() if v["ativa"]}
    if not ativas:
        return []
    return ["Reserva pelo Tribunal de Contas em uso: " + ", ".join(f"{k} ({v['tribunal']}, {v['motivo']})" for k, v in ativas.items()) + ".", ""]


def publicar(linhas, fechado, resumo=None):
    """site/dados/situacao.json, para a página pública "frescor dos dados": de cada fonte, o nome, o grupo, o link oficial,
    o último mês com dados no site, a data da última coleta certa e a situação em palavras neutras. Nada interno: sem a
    mensagem de erro, o caminho de arquivo nem onde a coleta rodou. Com o resumo da rodada, a chave "rodada": a semana,
    a anterior e os ids das fontes que quebraram, voltaram e continuam com problema (os nomes estão em "fontes")."""
    fmt_mes = lambda am: f"{am % 100:02d}/{am // 100}"
    fmt_dia = lambda iso: f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"
    info = _nomes_e_links()
    fontes = []
    for l in linhas:
        grupo = l["fonte"].split("/")[0]
        nome, uf, url = info.get(l["fonte"], (l["fonte"], None, None))
        s = l["situacao"]
        if s == "falhando":
            sit, texto = "falhou", (f"A coleta falhou desde {fmt_dia(l['falha_desde'])}" if l.get("falha_desde") else "A última coleta falhou") + \
                ": o site mostra os últimos dados obtidos."
            cg = onde.CONGELADAS.get(l["fonte"], {})
            if cg.get("so_a_verba"):  # a falha é da folha ou da lista; a verba continua congelada, e o aviso não some
                texto += f" A verba está congelada: dados até {fmt_mes(cg['ate'])}; a coleta da verba não tenta de novo."
        elif s == "lista antiga":  # frase pedida em 26/12/2026: o dia em que a lista deixou de abrir e o da lista que o site usa
            sit = "lista_antiga"
            texto = (f"A lista oficial de quem está em exercício não abriu desde {fmt_dia(l['lista_desde'])}"
                     + (f": o site usa a de {fmt_dia(l['lista_de'])}." if l.get("lista_de") else "."))
        elif s == "atrasada (fonte)":
            motivo = ATRASOS_CONHECIDOS[l["fonte"]]
            sit, texto = "atraso_fonte", f"Atraso da própria fonte: {motivo[0].lower() + motivo[1:]}."
        elif s == "congelada":
            cg = onde.CONGELADAS[l["fonte"]]
            if cg.get("so_a_verba"):
                sit, texto = "congelada", (f"Verba congelada: dados até {fmt_mes(cg['ate'])}. {cg['motivo'][0].upper() + cg['motivo'][1:]}. "
                                           "O site mostra o último dado publicado; a coleta da verba não tenta de novo.")
            elif cg.get("bloqueio"):
                sit, texto = "congelada", (f"Coleta parada: dados até {fmt_mes(cg['ate'])}. {cg['motivo'][0].upper() + cg['motivo'][1:]}. "
                                           "O site mostra os últimos dados obtidos; a coleta não tenta de novo.")
            else:
                sit, texto = "congelada", (f"Congelada: dados até {fmt_mes(cg['ate'])}. {cg['motivo'][0].upper() + cg['motivo'][1:]}. "
                                           "O site mostra o último dado publicado; a coleta tenta de novo a cada três meses.")
        elif s == "atrasada" and (l.get("meses_atras") or 0) < 3:  # sem coleta recente (sem_coleta_recente), com o último mês no site
            sit, texto = "atrasada", f"A última coleta que deu certo foi em {fmt_dia(l['ultimo_sucesso'])}."
        elif s == "atrasada":
            sit, texto = "atrasada", f"Os dados vão até {fmt_mes(l['ultimo_mes'])}, {l['meses_atras']} meses antes do último mês fechado."
        else:
            sit, texto = "em_dia", "Em dia."
        fontes.append({"id": l["fonte"], "nome": nome, "grupo": grupo, "uf": uf, "url": url, "via": info.get("via:" + l["fonte"]),
                       "ultimo_mes": l["ultimo_mes"],
                       "ultima_coleta": (l["ultimo_sucesso"] or "")[:10] or None, "situacao": sit, "texto": texto})
    ordem = {g: i for i, (g, _) in enumerate(GRUPOS)}
    fontes.sort(key=lambda f: (ordem.get(f["grupo"], 99), f["uf"] or "", f["nome"]))
    dados = {"gerado_em": datetime.now(FUSO).isoformat(timespec="seconds"), "ultimo_mes_fechado": fechado,
             "grupos": [{"id": g, "nome": n} for g, n in GRUPOS if any(f["grupo"] == g for f in fontes)],
             "situacoes": {"em_dia": "Em dia", "atraso_fonte": "Atraso da própria fonte", "lista_antiga": "Lista oficial antiga",
                           "atrasada": "Atrasada", "falhou": "A coleta falhou", "congelada": "Congelada"},
             "fontes": fontes, "reservas": reservas_tce(linhas)}
    if resumo:
        ids = {f["id"] for f in fontes}
        dados["rodada"] = {"semana": resumo["semana"], "anterior": resumo["anterior"],
                           # a fonte que saiu de "falhando" para "congelada" (parada) não voltou: fica fora de "voltou" no site
                           **{k: [i["fonte"] for i in resumo[k] if i["fonte"] in ids and not (k == "voltou" and i.get("situacao") == "congelada")]
                              for k in ("quebrou", "voltou", "continua")}}
    SAIDA_SITE.write_text(json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
