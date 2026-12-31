"""Conferência: compara nossos números com o que os sites oficiais mostram.

Gera dados/processados/conferencia.md. Rode depois de `padronizar`.
"""
import random
import re
from datetime import datetime
from pathlib import Path

import pandas as pd

import json

from . import senado
from .config import BRUTOS, CACHE, PROCESSADOS, RAIZ, ULTIMO_MES
from .util import baixar, desde_da_recusa, ler_json, log, numero_br

SITE = "https://www.camara.leg.br"
AMOSTRA = 20
SUBSIDIOS = {39293.32, 41650.92, 44008.52, 46366.19}
# A página de cada deputado só mostra a verba de gabinete de um mês bem depois do fechamento (julho/2026 era o último em
# 03/11/2026, quatro meses de atraso). A checagem vale para o último mês que a Câmara publicou, e o atraso tem limite.
ATRASO_MAXIMO_VERBA = 6
PUBLICADO_VERBA = 50  # deputados com verba no mês para ele contar como publicado (mês com poucos casos é falha, não mês novo)
# Mês em que a própria Câmara Municipal publicou despesa da verba de poucos gabinetes (não é falha do robô): a checagem dos
# "gastos do gabinete no mês retrasado" passa para o mês anterior, e o relatório diz por quê. Chave: (código IBGE, AAAAMM).
# Só com o motivo conferido na fonte (o total do mês que ela mesma informa), nunca para fazer a conferência passar.
POUCO_GASTO_NA_FONTE = {
    ("4314902", 202609): "Porto Alegre, set/2026: a QBM da Câmara tem despesa de só 17 dos 34 gabinetes; o total de gastos "
                         "do mês que a própria API informa (R$ 36.978,07) é igual à soma dos lançamentos lidos, e as cópias "
                         "coloridas caem de ~70 lançamentos por mês para 3 (baixado de novo e conferido em 17/11/2026)",
}


def falta_dos_bens(hoje=None, saida=None, curado=None):
    """Aviso (1 alerta, sem travar) quando nenhum governador ou vice que toma posse, na véspera e no mês depois da troca, está
    com a declaração de bens da candidatura do mandato novo: o arquivo do TSE não foi lido (bens.falta_na_posse). None se há
    ligados ou fora desse tempo."""
    from . import bens
    f = bens.falta_na_posse(hoje, saida, curado)
    if not f or f[0]:
        return None
    return (f"**ATENÇÃO: bens declarados.** Nenhum dos {f[1]} governadores e vices da posse de {f[3][8:]}/{f[3][5:7]}/{f[3][:4]} está com a "
            f"declaração da candidatura de {f[2]}: o arquivo do TSE não foi lido. Rodar de novo a etapa `bens` e a `site` num computador em "
            "que o TSE responde.")


def bruto_velho(arq, dias=8):
    """Data (dd/mm/aaaa) do arquivo bruto se ele é mais velho que `dias` dias; None se é desta semana. Os brutos do Senado e
    da Câmara (fora do Git) vêm da rodada do GitHub: no Mac, que não coleta essas fontes, o arquivo é o da última vez que
    elas rodaram aqui, e comparar com o total oficial de hoje daria diferenças que não são erro (em 17/12/2026, 76 do
    Senado em 2026 e o auxílio-moradia, com o bruto de 29/09/2026)."""
    import time
    idade = time.time() - arq.stat().st_mtime
    return datetime.fromtimestamp(arq.stat().st_mtime).strftime("%d/%m/%Y") if idade > dias * 86400 else None


def ultimo_mes_da_verba(lanc, ultimo_mes):
    """((ano, mês), atraso em meses) do último mês com verba de gabinete de deputados na base; ((None, None), 99) se não há."""
    f = lanc[(lanc.id_politico.str[:3] == "dep") & (lanc.categoria == "assessores_gabinete") & (lanc.valor > 0)]
    por_mes = f.groupby(["ano", "mes"]).id_politico.nunique()
    publicados = [(int(a), int(m)) for (a, m), n in por_mes.items() if n >= PUBLICADO_VERBA]
    if not publicados:
        return (None, None), 99
    ano, mes = max(publicados)
    return (ano, mes), (ultimo_mes[0] * 12 + ultimo_mes[1]) - (ano * 12 + mes)


def sem_ceaps_do_ano(recursos, ceaps):
    """A lista da cota do Senado (CEAPS) do ano corrente não foi lida nesta rodada, e o total da API de recursos foi? O arquivo
    do ano novo pode ainda não existir ou não abrir (coleta/ano_novo.py): cada senador com gasto em janeiro contaria como uma
    diferença (até 81 alertas; o limite da rodada do GitHub é 8)."""
    return not ceaps.exists() or ceaps.stat().st_mtime < recursos.stat().st_mtime - 2 * 86400


def comparar_cota_senado(sens_cmp, ceaps_bruto):
    """Seção 3: a cota de cada senador e ano (senado_ceaps.csv) contra o total da API "recursos utilizados" guardado no
    cache. (comparações, diferenças, exemplos, não comparados, relidos, sem a CEAPS do ano corrente)."""
    total, difs_s, exemplos, ignorados, relidos, sem_ceaps = 0, 0, [], 0, [], 0
    for p in sens_cmp:
        cod = p["id"].split("-")[1]
        for arq in sorted((CACHE / "senado" / "recursos").glob(f"{cod}_*.json")):
            ano = int(arq.stem.split("_")[1])
            # a API de recursos só responde para quem está em exercício: de quem saiu, o arquivo do ano em andamento fica parado
            # no dia em que o senador saiu, enquanto a lista da cota (CEAPS) continua recebendo notas. Comparar daria uma
            # diferença que não é erro (07/10/2026: Rodrigo Pacheco, que renunciou em 30/09, 2026).
            ceaps_ano = CACHE / "senado" / "ceaps" / f"{ano}.json"
            if not p["em_exercicio"] and ceaps_ano.exists() and arq.stat().st_mtime < ceaps_ano.stat().st_mtime - 2 * 86400:
                ignorados += 1
                continue
            if ano == ULTIMO_MES[0] and sem_ceaps_do_ano(arq, ceaps_ano):
                sem_ceaps += 1
                continue
            # ano completo (inclui janeiro/2023, que é da legislatura anterior)
            nossa = ceaps_bruto[(ceaps_bruto.id_senador == int(cod)) & (ceaps_bruto.ano == ano)].valor.sum()
            oficiais = [x for x in ((d.get("cotas") or {}).get("totalValor") for d in ler_json(arq)) if x is not None]
            # diferença num ano fechado, com o total guardado mais velho que a lista da cota (créditos e estornos lançados
            # depois, coleta/senado.py): o total é lido de novo, uma vez, e a comparação é refeita; se a API não responder ou a
            # diferença continuar, vale a diferença. Só de quem está em exercício (de quem saiu, a API responde 404, e o arquivo
            # guardado ficaria vazio)
            if p["em_exercicio"] and any(abs(nossa - x) >= 1 for x in oficiais) and senado.recursos_antigos(cod, ano):
                try:
                    lidos = senado.ler_recursos(cod, ano)
                    if lidos is None:  # 404 num ano fechado: o total guardado fica, e a diferença vale
                        relidos.append(f"{p['nome']} {ano}: a API não deu o total (fica o guardado)")
                    else:
                        novos = [x for x in ((d.get("cotas") or {}).get("totalValor") for d in lidos) if x is not None]
                        relidos.append(f"{p['nome']} {ano}: {', '.join(f'{x:,.2f}' for x in oficiais)} → "
                                       f"{', '.join(f'{x:,.2f}' for x in novos) or 'sem total (fica o guardado)'}")
                        oficiais = novos or oficiais
                except Exception as e:  # noqa: BLE001 - o Senado fora do ar não derruba a conferência
                    relidos.append(f"{p['nome']} {ano}: o total não pôde ser lido de novo ({type(e).__name__})")
            for oficial in oficiais:
                total += 1
                if abs(nossa - oficial) >= 1:
                    difs_s += 1
                    exemplos.append(f"{p['nome']} {ano}: nossa {nossa:,.2f} × oficial {oficial:,.2f}")
    return total, difs_s, exemplos, ignorados, relidos, sem_ceaps


def _cota_oficial_camara(id_, ano):
    """Total gasto e não utilizado da cota, como aparece na página do deputado."""
    html = baixar(f"{SITE}/deputados/{id_}", params={"ano": ano}).text
    m = re.search(r'id="percentualgastocotaparlamentar".*?</table>', html, re.S)
    if not m:
        return None, None
    bloco = m.group(0).replace("<!--", "").replace("-->", "")
    pares = dict((k.strip(), numero_br(v)) for k, v in
                 re.findall(r"<td>\s*([^<]+?)\s*</td>\s*<td>\s*([\d\.,]+)\s*</td>", bloco))
    return pares.get("Gasto"), pares.get("Não utilizado")


def _cidades_com_custo():
    arq = RAIZ / "site" / "dados" / "municipios.json"
    return sum(1 for m in json.load(open(arq, encoding="utf-8"))["m"] if m[6]) if arq.exists() else 0


def _vereadores_no_site():
    arq = RAIZ / "site" / "dados" / "municipios.json"
    return sum(m[5] or 0 for m in json.load(open(arq, encoding="utf-8"))["m"]) if arq.exists() else 0  # null: o TSE não traz


def _fornecedores_pessoa_no_site():
    """Nomes de fornecedor pessoa física (CPF no lugar do documento, ou sem documento e sem nome de empresa) que aparecem
    em camaras.json ou assembleias.json. Tem de ser zero: o site mostra "Pessoa física" (vereadores.comum.fornecedor_pf).
    Não conta o nome que, na mesma fonte, também vem com CNPJ (o MEI que às vezes é lançado com o CPF do dono)."""
    import csv
    from .config import DADOS
    from .vereadores.comum import empresa, fornecedor_pf, parece_empresa
    csv.field_size_limit(10**9)
    tipos = set()
    for a in ("camaras.json", "assembleias.json"):
        arq = RAIZ / "site" / "dados" / a
        if arq.exists():
            tipos |= set(json.loads(arq.read_text(encoding="utf-8"))["meta"]["tipos"])
    achados = set()
    for arq in sorted(list((DADOS / "municipios").glob("*/*.csv")) + list((DADOS / "assembleias").glob("*/*.csv"))):
        with open(arq, encoding="utf-8", newline="") as f:
            r = csv.reader(f)
            cab = next(r, [])
            doc = next((j for j, h in enumerate(cab) if re.search(r"cnpj", h, re.I)), None)
            nome = next((j for j, h in enumerate(cab) if re.search(r"fornec|benefic|emitente|credor|favorec", h, re.I)), None)
            if nome is None:
                continue
            pf, com_cnpj = set(), set()
            for l in r:  # fonte sem coluna de documento (Alesc): o documento é vazio
                d = l[doc] if doc is not None and doc < len(l) else ""
                if len(l) <= nome or not l[nome].strip():
                    continue
                if len(re.sub(r"\D", "", d)) >= 12:
                    com_cnpj.add(empresa(l[nome]))
                elif fornecedor_pf(d, l[nome]) and not parece_empresa(l[nome]):
                    pf.add(empresa(l[nome]))
            achados |= {f"{arq.parent.parent.name}/{arq.parent.name}: {n}" for n in (pf - com_cnpj) & tipos}
    return sorted(achados)


def _vereadores_capitais():
    """Por cidade do site/dados/camaras.json: (código, meta, vereadores)."""
    arq = RAIZ / "site" / "dados" / "camaras.json"
    if not arq.exists():
        return []
    d = json.load(open(arq, encoding="utf-8"))
    return [(cod, c, [p for p in d["p"] if str(p.get("cid")) == cod]) for cod, c in d["meta"]["cidades"].items()]


def checagem_gastos_capital(cod, c, pessoas, notas=None):
    """Câmara de capital: vereadores com gastos do gabinete no mês retrasado (o último mês da folha menos um, ou o último da
    verba onde ela sai depois), pelo menos 60% das cadeiras (falha). O motivo de cada mês pulado (POUCO_GASTO_NA_FONTE) vai
    para a lista `notas`. Sem a checagem (lista vazia) onde a verba daquele ano ficou de fora de propósito ou a cidade não
    confere os gastos (conferir_gastos)."""
    ult = c["ultimo_mes"]
    retrasado = ult - 1 if ult % 100 > 1 else ult - 89
    if c.get("verba_ate"):  # a verba sai depois da folha (João Pessoa): confere o último mês com a verba publicada
        va = int(c["verba_ate"])
        dois_antes = ult - 2 if ult % 100 > 2 else ult - 90
        # o verba_ate automático (o último mês com verba de alguém, vereadores.comum.verba_incompleta) recua no máximo 2
        # meses antes do último mês; passou disso, a verba parou, e confere o retrasado como antes (para dar o alerta)
        if not c.get("verba_ate_auto") or va >= dois_antes:
            retrasado = min(retrasado, va)
    while retrasado in set(c.get("verba_sem") or []) or (str(cod), retrasado) in POUCO_GASTO_NA_FONTE:
        # mês sem a verba publicada (Cuiabá) ou com despesa de poucos gabinetes na própria fonte: o anterior
        if (str(cod), retrasado) in POUCO_GASTO_NA_FONTE and notas is not None:
            notas.append(POUCO_GASTO_NA_FONTE[(str(cod), retrasado)])
        retrasado = retrasado - 1 if retrasado % 100 > 1 else retrasado - 89
    if str(retrasado // 100) in (c.get("verba_fora") or []) or c.get("conferir_gastos") is False:
        # a verba desse ano ficou de fora de propósito (o site da Câmara está com erro, e o site avisa), ou a cidade
        # tem gasto miúdo e irregular (Belo Horizonte) ou publicado com atraso de meses (combustível no Rio)
        return []
    com_gasto = sum(1 for p in pessoas for t in p["t"] if t[0] == retrasado and t[2] > 0)
    return [(f"Vereadores de {c['n']} com gastos do gabinete no mês retrasado ({retrasado % 100:02d}/{retrasado // 100})",
             com_gasto, int((c.get("vagas") or 0) * 0.6))]


def _prefeituras():
    """Por cidade do site/dados/prefeituras.json: (código, meta, pessoas)."""
    arq = RAIZ / "site" / "dados" / "prefeituras.json"
    if not arq.exists():
        return []
    d = json.load(open(arq, encoding="utf-8"))
    return [(cod, c, [p for p in d["p"] if str(p["cid"]) == cod]) for cod, c in d["meta"]["cidades"].items()]


def checagens_prefeitura(c, pessoas, notas=None):
    """Prefeitura de capital: o prefeito na folha do último mês, e os secretários na folha do último mês, pelo menos 60% da
    mediana de secretários por mês desde o começo do mandato (falha). A mediana, e não o maior mês: no primeiro mês do
    mandato a folha paga os secretários que saem e os que entram (Natal, jan/2025: 27, contra 17 a 19 nos outros meses), e o
    maior mês deixava a checagem a um secretário de falhar. Onde a fonte não diz o cargo e os secretários ficam de fora (meta
    sem_secretarios, com o motivo: o Rio), só a do prefeito; o motivo vai para a lista `notas`."""
    de = c.get("de") or f"de {c['n']}"
    pr = sum(1 for p in pessoas if p["x"] and p["tp"] == "pr")
    checagens = [(f"Prefeitura {de}: prefeito na folha do último mês", pr, 1)]
    if c.get("sem_secretarios"):
        if notas is not None:
            notas.append(f"Prefeitura {de}: sem a checagem dos secretários ({c['sem_secretarios']})")
        return checagens
    por_mes = {}
    for p in pessoas:
        if p["tp"] == "se":
            for t in p["t"]:
                por_mes[t[0]] = por_mes.get(t[0], 0) + 1
    mediana = sorted(por_mes.values())[len(por_mes) // 2] if por_mes else 0
    se = sum(1 for p in pessoas if p["x"] and p["tp"] == "se")
    return checagens + [(f"Prefeitura {de}: secretários na folha do último mês (60% da mediana por mês, {mediana})", se,
                         int(mediana * 0.6))]


def _assembleias():
    """Por estado do site/dados/assembleias.json: (sigla, meta, deputados)."""
    arq = RAIZ / "site" / "dados" / "assembleias.json"
    if not arq.exists():
        return []
    d = json.load(open(arq, encoding="utf-8"))
    return [(uf, m, [p for p in d["p"] if p["uf"] == uf]) for uf, m in d["meta"]["estados"].items()]


# Assembleias (campo "uf" das pessoas) e Câmaras das capitais ("cid"): arquivo do site, parte do meta, primeiro mês do
# histórico no cargo e o mínimo no cargo hoje, como fração das cadeiras. A conferência e a trava da montagem
# (vereadores.comum.trava_cadeiras) fazem as mesmas contas (checagens_cadeiras_do_lugar).
LUGARES = {"uf": ("assembleias.json", "estados", 202502, 0.9), "cid": ("camaras.json", "cidades", 202501, 0.85)}


def rotulo_lugar(campo, chave, meta):
    return f"Assembleia {chave}" if campo == "uf" else f"Vereadores de {meta.get('n', chave)}"


def no_cargo_hoje(meta, pessoas):
    """No cargo hoje: quem tem "x", mais os nomes da lista oficial de quem está em exercício que ainda não têm dado nenhum
    (meta "lista_sem_dados": o suplente que acabou de assumir): o lugar diz que estão, e só falta a fonte publicar o
    primeiro mês deles."""
    return sum(1 for p in pessoas if p.get("x")) + int(meta.get("lista_sem_dados") or 0)


def pior_mes_preenchido(pessoas):
    """(no cargo, AAAAMM) do mês com mais gente no cargo entre os meses que a lista oficial de exercício preencheu (o campo
    "va" da pessoa: em exercício, mas sem a prestação do mês publicada), contando pelos períodos "oc" de todos do lugar e
    descontando as trocas do mês (vereadores.comum.ocupacao_minima). None se a lista não preencheu mês nenhum."""
    from .vereadores.comum import ocupacao_minima
    meses = sorted({int(m) for p in pessoas for m in (p.get("va") or [])})
    if not meses:
        return None
    oc = ocupacao_minima({p["id"]: p.get("oc") or [] for p in pessoas}, meses[0], meses[-1])
    return max((oc[m], m) for m in meses)


PESO_FALHA = 10        # checagem de sanidade que falha: trava a publicação automática (--max-alertas 8)
PESO_TROCA_FOLHA = 3   # mais gente no cargo do que cadeiras onde não há lista oficial de exercício: alerta, não trava sozinho


PARTES_DA_BASE = {"camara": "dep-", "senado": "sen-", "executivo": "exe-"}  # como padronizar.PARTES


def _linhas_da_parte(lanc, prefixo):
    """As linhas de uma parte da base, para comparar duas bases valor por valor: contagem de (político, ano, mês, grupo,
    categoria, descrição, valor em centavos, rateado)."""
    from collections import Counter
    d = lanc[lanc["id_politico"].astype(str).str.startswith(prefixo)]
    return Counter(zip(d["id_politico"], d["ano"].astype(int), d["mes"].fillna(0).astype(int), d["grupo"], d["categoria"],
                       d["descricao"].fillna(""), (d["valor"].astype(float) * 100).round().astype("int64"),
                       d["rateado"].astype(str)))


def partes_seguradas(base_ant, lanc, lanc_publicado):
    """As partes da base que ficaram como na base anterior (metadados.json, base_anterior) comparadas com a base publicada
    (a do último commit, `lanc_publicado`; None se não deu para ler): [(parte, igual, texto)], igual None sem a publicada.
    A parte segurada tem de ser a publicada, linha por linha: a conferência não compara a cota dela com os sites oficiais (já
    foi conferida quando foi publicada), e uma base anterior trocada passaria sem ninguém ver (na retomada de 29/12/2026, a
    base do pacote, que tinha reprovado, teria ficado no lugar da publicada)."""
    saida = []
    for casa, b in sorted(base_ant.items()):
        prefixo = PARTES_DA_BASE.get(casa)
        dia = (b.get("dados_de") or "?")[:10]
        if prefixo is None:
            saida.append((casa, False, f"{casa}: parte desconhecida na base anterior (dados de {dia})"))
            continue
        if lanc_publicado is None:
            saida.append((casa, None, f"{casa} (dados de {dia}): a base do último commit não abriu, e a parte não foi comparada"))
            continue
        agora, publicada = _linhas_da_parte(lanc, prefixo), _linhas_da_parte(lanc_publicado, prefixo)
        if agora == publicada:
            saida.append((casa, True, f"{casa} (dados de {dia}): igual à base publicada, linha por linha "
                                      f"({sum(agora.values())} lançamentos)"))
        else:
            so_agora, so_publicada = agora - publicada, publicada - agora
            pessoas = sorted({k[0] for k in so_agora} | {k[0] for k in so_publicada})
            saida.append((casa, False, f"{casa} (dados de {dia}): DIFERENTE da base publicada ({sum(so_agora.values())} "
                                       f"lançamentos só nesta base, {sum(so_publicada.values())} só na publicada; "
                                       f"{len(pessoas)} pessoas, ex.: {', '.join(pessoas[:5])})"))
    return saida


def _base_publicada():
    """Os lançamentos da base do último commit (HEAD), ou None."""
    import io
    from .padronizar import _do_head
    b = _do_head("dados/processados/lancamentos.csv.gz")
    if not b:
        return None
    try:
        return pd.read_csv(io.BytesIO(b), compression="gzip")
    except Exception:  # noqa: BLE001 - sem a base do commit, a parte não é comparada (1 alerta)
        return None


def checagem_cadeiras(lugar, vagas, no_cargo, lista_oficial, nota):
    """Checagem "no cargo <= cadeiras" (lista de (nome, valor, mínimo, peso)). Com a lista oficial de quem está em exercício,
    passar das cadeiras é erro nosso: falha (10 alertas, trava a rodada). Sem a lista, é a troca de titular e suplente na
    folha do último mês: 3 alertas, que sozinhos não travam a rodada (uma cidade não segura a semana toda de dados). Com
    a nota do site sobre isso (Aracaju), fica de fora."""
    if nota:
        return []
    peso = PESO_FALHA if lista_oficial else PESO_TROCA_FOLHA
    rotulo = "" if lista_oficial else " (sem lista oficial de exercício)"
    return [(f"{lugar}: cadeiras menos os no cargo{rotulo} (não pode ser negativo)", vagas - no_cargo, 0, peso)]


def historico_do_lugar(campo, chave, meta, pessoas):
    """No cargo mês a mês de uma Assembleia ou Câmara de capital (vereadores.comum.ocupacao_minima sobre os períodos "oc",
    ou ocupacao_por_dia onde a meta tem oc_por_dia): {"lugar", "vagas", "pior": (no cargo, AAAAMM), "acima": meses acima
    das cadeiras, "oficial": os meses passados saem da fonte oficial de exercício (meta historico_oficial), "nota":
    nota_cadeiras}, ou None sem pessoas ou sem o último mês."""
    from .vereadores.comum import ocupacao_minima, ocupacao_por_dia
    if not pessoas or not meta.get("ultimo_mes"):
        return None
    conta = ocupacao_por_dia if meta.get("oc_por_dia") else ocupacao_minima  # dia a dia onde a fonte dá o dia de cada troca
    oc = conta({p["id"]: p.get("oc") or [] for p in pessoas}, max(int(meta.get("inicio") or LUGARES[campo][2]),
                                                                   LUGARES[campo][2]), int(meta["ultimo_mes"]))
    vagas = meta.get("vagas") or 0
    return {"lugar": rotulo_lugar(campo, chave, meta), "vagas": vagas, "pior": max((n, mes) for mes, n in oc.items()),
            "acima": sum(1 for n in oc.values() if n > vagas), "oficial": bool(meta.get("historico_oficial")),
            "nota": bool(meta.get("nota_cadeiras"))}


def historico_cadeiras():
    """historico_do_lugar de cada Assembleia e Câmara de capital nos arquivos do site."""
    saida = []
    for campo, (arq, parte, _, _) in LUGARES.items():
        caminho = RAIZ / "site" / "dados" / arq
        if not caminho.exists():
            continue
        d = json.load(open(caminho, encoding="utf-8"))
        por_lugar = {}
        for p in d["p"]:
            por_lugar.setdefault(str(p.get(campo)), []).append(p)
        for k, m in d["meta"][parte].items():
            if h := historico_do_lugar(campo, k, m, por_lugar.get(str(k), [])):
                saida.append(h)
    return saida


def checagem_historico(h):
    """A checagem "no cargo <= cadeiras" em todos os meses, só onde os meses passados saem da fonte oficial de exercício
    (h["oficial"]): passar é erro nosso, 10 alertas, como no RJ. Nos outros lugares, a folha e a verba pagam o licenciado e
    o suplente no mesmo mês, e o pior mês vai só para o relatório (seção 7b), sem alerta, até a correção de cada fonte
    (em 19/12/2026, 15 Assembleias e 9 capitais passavam em algum mês; com 3 alertas cada, a rodada não salvaria)."""
    if not h["oficial"] or h["nota"]:
        return []
    n, m = h["pior"]
    return [(f"{h['lugar']}: cadeiras menos os no cargo no pior mês ({m % 100:02d}/{m // 100}), meses passados pela fonte "
             "oficial de exercício (não pode ser negativo)", h["vagas"] - n, 0, PESO_FALHA)]


def checagem_cadeiras_mes(lugar, vagas, pior, lista_oficial, nota):
    """A mesma checagem, mês a mês, nos meses que a lista oficial preencheu (pior = (no cargo, AAAAMM) ou None): em 12/2026,
    a Alerj punha no cargo quem estava em exercício hoje também no mês em que um suplente ocupava a cadeira (71 para 70
    cadeiras em jul/2026). Mesmo peso e mesma exceção de checagem_cadeiras."""
    if not pior or nota:
        return []
    n, m = pior
    peso = PESO_FALHA if lista_oficial else PESO_TROCA_FOLHA
    return [(f"{lugar}: cadeiras menos os no cargo em {m % 100:02d}/{m // 100}, o pior mês preenchido pela lista de exercício "
             "(não pode ser negativo)", vagas - n, 0, peso)]


def checagens_cadeiras_do_lugar(campo, chave, meta, pessoas):
    """As checagens da seção 7 sobre as cadeiras de uma Assembleia (campo "uf") ou Câmara de capital ("cid"): o mínimo no
    cargo hoje (falha), no cargo <= cadeiras hoje e nos meses que a lista de exercício preencheu (falha com a lista oficial,
    alerta de troca sem ela) e, onde os meses passados saem da fonte oficial de exercício, em todos os meses (falha). A trava
    da montagem (vereadores.comum.trava_cadeiras) usa estas mesmas: o lugar que não passaria em alguma delas fica com a
    parte anterior, e a rodada segue (em 12/2026, três lugares sem lista com a troca na folha, 3 alertas cada, ou um lugar
    abaixo do mínimo, 10, passavam do limite da rodada do GitHub)."""
    vagas = meta.get("vagas") or 0
    rotulo = rotulo_lugar(campo, chave, meta)
    nota, lista = bool(meta.get("nota_cadeiras")), bool(meta.get("lista_oficial"))
    n = no_cargo_hoje(meta, pessoas)
    h = historico_do_lugar(campo, chave, meta, pessoas)
    nome_minimo = f"{rotulo}: deputados estaduais no cargo" if campo == "uf" else f"{rotulo} no cargo (camaras.json)"
    return [(nome_minimo, n, int(vagas * LUGARES[campo][3])),
            *checagem_cadeiras(rotulo, vagas, n, lista, nota),  # no cargo <= cadeiras (CLAUDE.md)
            *checagem_cadeiras_mes(rotulo, vagas, pior_mes_preenchido(pessoas), lista, nota),
            *(checagem_historico(h) if h else [])]  # no cargo <= cadeiras em todos os meses (fonte oficial)


def checagens_do_lugar(tipo, chave, meta, pessoas, notas=None):
    """Todas as checagens da seção 7 que são de um lugar só: tipo "uf" (Assembleia), "cid" (Câmara de capital: as cadeiras e
    os gastos do gabinete) ou "prefeitura". A trava da montagem (vereadores.comum.trava_cadeiras) usa estas mesmas: o lugar
    que não passaria fica com a parte anterior, e um lugar só não segura a semana inteira de dados. Checagem nova de um lugar
    só: aqui, nunca só na lista de executar (a trava e a conferência deixariam de ver o mesmo)."""
    if tipo == "prefeitura":
        return checagens_prefeitura(meta, pessoas, notas)
    return [*checagens_cadeiras_do_lugar(tipo, chave, meta, pessoas),
            *(checagem_gastos_capital(chave, meta, pessoas, notas) if tipo == "cid" else []),
            *checagem_verba_sem_dono(tipo, chave, meta)]


PESO_SEM_DONO = 3  # gasto do gabinete que não casou com ninguém (só sem parte anterior: com ela, a trava já segura o lugar)


def checagem_verba_sem_dono(tipo, chave, meta):
    """Gasto ou crédito do gabinete de R$ 1.000 ou mais no mandato que a fonte publica com um nome que não casou com nenhum
    vereador (meta "verba_sem_dono", hoje só em SP: vereadores.sp.sem_dono): esse dinheiro ficaria de fora do site sem
    ninguém ver (em 12/2026, a Câmara de SP trocou o nome de um vereador, e os gastos com o nome antigo sumiram da página
    dele). A trava da montagem fica com a parte anterior da cidade, e a recusa, com os nomes, vai para a situação, até a
    ligação ser acertada; a conferência só vê o caso (peso 3) quando não há parte anterior. Abaixo de R$ 1.000, nada
    segura: só o aviso da coleta na situação (sp.avisar_sem_dono)."""
    nomes = meta.get("verba_sem_dono") or []
    if not nomes:
        return []
    return [(f"{rotulo_lugar(tipo, chave, meta)}: nomes com gasto do gabinete de R$ 1.000 ou mais no mandato que não casam com "
             f"ninguém ({', '.join(nomes)}; acertar em vereadores.sp.NOMES_ANTIGOS; tem de ser 0)", -len(nomes), 0, PESO_SEM_DONO)]


# os arquivos (pelo nome) em que cada parte é um lugar com a trava da montagem (vereadores.comum.trava_cadeiras): as cidades
# das Câmaras e das Prefeituras das capitais e os estados das Assembleias. As outras gravações por parte (as cidades dos bens
# do interior, util.gravar_json_por_chave) ficam na situação, mas não são lugares segurados pela montagem
ARQUIVOS_DOS_LUGARES = ("camaras.json", "prefeituras.json", "assembleias.json")


def partes_recusadas():
    """As partes de um arquivo do site (cidade de camaras.json ou prefeituras.json, estado de assembleias.json) que ficaram
    com o dado anterior e ainda não voltaram (a trava da montagem, vereadores.comum.trava_cadeiras, ou a perda de cobertura):
    [(chave "<arquivo>#<chave>", evento)], com o dia em que a recusa começou em util.desde_da_recusa(evento). A parte que
    não está mais no arquivo (o lugar saiu da base) fica de fora (util.parte_no_arquivo), e as dos outros arquivos também
    (ARQUIVOS_DOS_LUGARES)."""
    from .util import ler_recusas, parte_no_arquivo
    lidos = {}
    return [(arquivo, ev) for arquivo, ev in sorted(ler_recusas().items())
            if "#" in arquivo and Path(arquivo.split("#", 1)[0]).name in ARQUIVOS_DOS_LUGARES and ev.get("estado") == "recusado"
            and parte_no_arquivo(arquivo, lidos)]


SEGURADOS_NA_SEMANA = 2     # lugares segurados nas rodadas dos últimos 7 dias: 3 ou mais é defeito geral (falha, 10 alertas)
DIAS_SEGURADO = 14          # lugar segurado há mais que isso: aviso (1 alerta, por todos), não trava sozinho
PESO_SEGURADO_ANTIGO = 1


def checagens_segurados(partes=None, agora=None):
    """A trava da montagem segura um lugar só sem alerta (o publicado é a parte que já tinha passado). Duas checagens sobre
    o conjunto: (1) 3 ou mais lugares segurados nas rodadas dos últimos 7 dias (a última recusa, "quando") é defeito que
    atinge muitos lugares de uma vez (a troca de legislatura, um erro da montagem): falha, 10 alertas, trava a rodada; (2) um
    lugar segurado há mais de 14 dias (o começo da recusa, util.desde_da_recusa) está parado e alguém precisa olhar: 1
    alerta por todos, que sozinho não trava. partes: as de partes_recusadas()."""
    from datetime import datetime, timedelta, timezone
    from .util import instante
    partes = partes_recusadas() if partes is None else partes
    # em UTC: o Mac grava a hora de Brasília e o GitHub, UTC (util.instante); "agora" sem fuso é a hora de Brasília
    agora = instante(agora.isoformat()) if agora else datetime.now(timezone.utc)
    semana, antigo = agora - timedelta(days=7), agora - timedelta(days=DIAS_SEGURADO)
    recentes = [a for a, ev in partes if instante(ev.get("quando"), ev.get("lugar")) >= semana]
    velhos = [a for a, ev in partes if instante(desde_da_recusa(ev), ev.get("lugar")) < antigo]
    return [(f"Lugares segurados pela montagem nas rodadas dos últimos 7 dias: {SEGURADOS_NA_SEMANA} menos os segurados "
             f"({len(recentes)}; 3 ou mais é defeito geral; não pode ser negativo)", SEGURADOS_NA_SEMANA - len(recentes), 0),
            (f"Lugares segurados há mais de {DIAS_SEGURADO} dias ({len(velhos)}; aviso, não trava sozinho; tem de ser 0)",
             -len(velhos), 0, PESO_SEGURADO_ANTIGO)]


def contar_checagens(checagens):
    """(alertas, linhas da tabela, lugares acima das cadeiras sem lista). Cada checagem: (nome, valor, mínimo[, peso])."""
    alertas, linhas, trocas = 0, [], []
    for nome, valor, minimo, *resto in checagens:
        peso = resto[0] if resto else PESO_FALHA
        ok = valor >= minimo
        alertas += 0 if ok else peso
        linhas.append(f"| {nome} | {valor} | {minimo} | {'OK' if ok else ('FALHOU' if peso >= PESO_FALHA else f'ALERTA ({peso})')} |")
        if not ok and peso < PESO_FALHA and "cadeiras menos" in nome:
            trocas.append(f"{nome.split(':')[0]} ({-valor} acima das cadeiras)")
    return alertas, linhas, trocas


def _governadores():
    """(estados no arquivo do site, estados com o valor da lei ou conferido na folha, estados com o mês a mês)."""
    arq = RAIZ / "site" / "dados" / "governadores.json"
    if not arq.exists():
        return 0, 0, 0
    es = json.load(open(arq, encoding="utf-8"))["e"]
    return len(es), sum(1 for e in es if e["v"][2] in ("lei", "folha", "tabela")), sum(1 for e in es if e.get("m"))


def secao_combustivel_rio():
    """Seção 6e: o combustível do Rio lançado em mês sem nenhum dia no cargo (fora do site, sem alerta). Só a contagem, sem
    nome nem código (o relatório vai para o Git); a lista por pessoa fica no cache (rio_de_janeiro.ARQ_FORA)."""
    try:
        from .vereadores import rio_de_janeiro
        fora = rio_de_janeiro.combustivel_fora_do_cargo()
        texto = rio_de_janeiro.resumo_fora(fora)
    except Exception as e:  # noqa: BLE001 — a conferência não para por isso
        log(f"Conferência: combustível do Rio fora do cargo não conferido ({type(e).__name__})")
        return []
    return ["## 6e. Vereadores do Rio: combustível em mês sem nenhum dia no cargo (fora do site)", "",
            f"- {texto}; a lista por pessoa fica no computador que roda a montagem, fora do Git", ""]


def executar():
    random.seed(42)
    rel = [f"# Conferência dos dados — {datetime.now():%d/%m/%Y %H:%M}", ""]
    problemas = 0
    politicos = ler_json(PROCESSADOS / "politicos.json")
    lanc = pd.read_csv(PROCESSADOS / "lancamentos.csv.gz")
    deps = [p for p in politicos if p["casa"] == "camara"]
    sens = [p for p in politicos if p["casa"] == "senado"]

    # 1. Cobertura
    rel += ["## 1. Cobertura", "",
            f"- Deputados na base: {len(deps)} (em exercício hoje: {sum(p['em_exercicio'] for p in deps)} de 513)",
            f"- Senadores na base: {len(sens)} (em exercício hoje: {sum(p['em_exercicio'] for p in sens)} de 81)",
            f"- Governo federal na base: {sum(p['casa'] == 'executivo' for p in politicos)} (presidente, vice e ministros desde 2023)", ""]
    if sum(p["em_exercicio"] for p in deps) != 513 or sum(p["em_exercicio"] for p in sens) != 81:
        problemas += 1
        # onde falta: Senado = 3 por estado; Câmara = vagas por estado (cadeiras), que não temos aqui; só o Senado é detalhado
        por_uf = {}
        for p in sens:
            por_uf[p["uf"]] = por_uf.get(p["uf"], 0) + int(p["em_exercicio"])
        fora = {uf: n for uf, n in sorted(por_uf.items()) if n != 3}
        rel.append("**ATENÇÃO: número de parlamentares em exercício diferente do esperado.**"
                   + (" Senado com número diferente de 3 em: " + ", ".join(f"{uf} ({n})" for uf, n in fora.items())
                      + " (vaga à espera do suplente, ou renúncia ainda não refletida na lista)." if fora else "") + "\n")

    # partes da base que ficaram como na rodada anterior (coleta/padronizar.py): os números são os já conferidos quando foram
    # publicados, e por isso a parte tem de ser igual, linha por linha, à base do último commit; diferente é erro nosso e trava
    # a publicação (PESO_FALHA); sem a base do commit para comparar, 1 alerta
    try:
        base_ant = ler_json(PROCESSADOS / "metadados.json").get("base_anterior") or {}
    except (OSError, ValueError):
        base_ant = {}
    if base_ant:
        rel += ["**Partes da base com os dados da rodada anterior** (a parte nova não entrou; o motivo está na situação):", ""]
        for casa, igual, texto in partes_seguradas(base_ant, lanc, _base_publicada()):
            problemas += 0 if igual else (1 if igual is None else PESO_FALHA)
            rel.append(f"- {texto}" + ("" if igual else (" (1 alerta)" if igual is None else f" ({PESO_FALHA} alertas)")))
        rel.append("")

    # 2. Cota da Câmara vs página oficial de cada deputado
    log("Conferência: cota da Câmara vs páginas oficiais (amostra)")
    cota = lanc[lanc.categoria == "cota_parlamentar"]
    rel += ["## 2. Cota parlamentar da Câmara: nossa soma × página oficial do deputado", "",
            f"Amostra aleatória de {AMOSTRA} deputados em exercício, anos 2024 e 2025.", "",
            "| Deputado | Ano | Nossa soma | Site oficial | Diferença |", "|---|---|---:|---:|---:|"]
    em_ex = [p for p in deps if p["em_exercicio"]]
    amostra = random.sample(em_ex, min(AMOSTRA, len(em_ex)))
    if "camara" in base_ant:
        # a Câmara ficou com a base anterior (já conferida quando foi publicada): comparar dados antigos com o site de hoje só
        # mostraria o que mudou no site desde então (em 22/10/2026, 6 diferenças na base de 07/10, que tinha dado 1)
        rel.append(f"| (não conferido: a Câmara ficou com os dados de {(base_ant['camara'].get('dados_de') or '?')[:10]}, "
                   "conferidos quando foram publicados) | | | | |")
        amostra = []
    difs, sem_resposta, erro_rede = 0, 0, None
    for p in amostra:
        id_ = int(p["id"].split("-")[1])
        for ano in (2024, 2025):
            nossa = cota[(cota.id_politico == p["id"]) & (cota.ano == ano)].valor.sum()
            try:
                oficial, _ = _cota_oficial_camara(id_, ano)
            except Exception as e:  # noqa: BLE001 - a Câmara fora do ar não derruba a conferência (nem a rodada)
                sem_resposta, erro_rede = sem_resposta + 1, e
                continue
            if oficial is None:
                continue
            dif = round(nossa - oficial, 2)
            # a página do deputado não lista o mês em que os créditos e estornos passam dos gastos (saldo negativo), e por isso
            # o total dela fica acima da soma aritmética: se é só isso, a diferença está explicada
            meses = cota[(cota.id_politico == p["id"]) & (cota.ano == ano)].groupby("mes").valor.sum()
            sem_negativos = round(float(meses.clip(lower=0).sum()), 2)
            explicada = abs(dif) >= 1 and abs(sem_negativos - oficial) < 1
            # créditos e estornos de passagens (só na consulta mensal do site, desde ago/2025): a consulta mensal desconta, e a
            # página anual de alguns deputados não (03/11/2026: Ana Paula Leão, R$ 979,32 em nov/2025, igual ao crédito do mês)
            creditos = cota[(cota.id_politico == p["id"]) & (cota.ano == ano)
                            & cota.descricao.str.startswith("Créditos e estornos", na=False)].valor.sum()
            explicada_cred = abs(dif) >= 1 and not explicada and creditos < 0 and abs(nossa - creditos - oficial) < 1
            if abs(dif) >= 1 and not (explicada or explicada_cred):
                difs += 1
            rel.append(f"| {p['nome']} | {ano} | {nossa:,.2f} | {oficial:,.2f} | {dif:,.2f}"
                       + (" (explicada: mês com saldo negativo que a página não lista)" if explicada else "")
                       + (f" (explicada: a página anual não desconta os créditos e estornos de passagens de R$ {-creditos:,.2f}, "
                          "que a consulta mensal do mesmo site desconta)" if explicada_cred else "") + " |")
    rel += ["", f"**Resultado: {difs} diferença(s) de R$ 1 ou mais.** "
            "(Em 2024 são esperadas pequenas diferenças: ver pendências nos metadados.)", ""]
    if sem_resposta:  # sem resposta não é diferença; se nenhuma página abriu, a cota ficou sem conferir: 1 alerta
        rel += [f"- Páginas oficiais que não abriram: {sem_resposta} de {2 * len(amostra)} ({erro_rede!r:.150})", ""]
        problemas += 1 if sem_resposta == 2 * len(amostra) else 0
    problemas += difs

    # 3. Cota do Senado vs total da API "recursos utilizados"
    log("Conferência: cota do Senado vs API de recursos utilizados")
    rel += ["## 3. Cota parlamentar do Senado: nossa soma × total oficial por ano", ""]
    # sem o arquivo bruto (a coleta do Senado falhou e a base ficou com a parte anterior, coleta/padronizar.py): não há o que
    # comparar, e a conferência segue
    ceaps_bruto = (pd.read_csv(BRUTOS / "senado_ceaps.csv") if (BRUTOS / "senado_ceaps.csv").exists()
                   else pd.DataFrame(columns=["id_senador", "ano", "valor"]))
    velho = bruto_velho(BRUTOS / "senado_ceaps.csv") if (BRUTOS / "senado_ceaps.csv").exists() else None
    if ceaps_bruto.empty:
        rel += ["- Sem dados/brutos/senado_ceaps.csv nesta rodada (a coleta do Senado falhou): não conferido.", ""]
        sens_cmp = []
    elif velho:
        rel += [f"- dados/brutos/senado_ceaps.csv desta máquina é de {velho} (a coleta do Senado roda na rodada do GitHub): "
                "não conferido aqui.", ""]
        sens_cmp = []
    else:
        sens_cmp = sens
    total, difs_s, exemplos, ignorados, relidos, sem_ceaps = comparar_cota_senado(sens_cmp, ceaps_bruto)
    rel += [f"- Comparações senador × ano: {total}", f"- **Diferenças de R$ 1 ou mais: {difs_s}**"]
    if ignorados:
        rel.append(f"- Não comparados: {ignorados} senador(es) × ano de quem já saiu do exercício, em que o total da API parou no dia da saída.")
    if sem_ceaps:
        rel.append(f"- Não comparados: {sem_ceaps} senador(es) em {ULTIMO_MES[0]}: a lista da cota (CEAPS) desse ano não foi lida nesta rodada.")
    if relidos:
        rel.append(f"- Total oficial lido de novo (ano fechado, total guardado mais velho que a lista da cota): {len(relidos)}")
        rel += [f"  - {r}" for r in relidos[:15]]
    rel += [f"  - {e}" for e in exemplos[:15]] + [""]
    problemas += difs_s

    # 4. Auxílio-moradia da Câmara: total do ano vs resumo da página oficial
    log("Conferência: auxílio-moradia da Câmara")
    velho = bruto_velho(BRUTOS / "camara_moradia.csv") if (BRUTOS / "camara_moradia.csv").exists() else None
    if velho:
        rel += ["## 4. Auxílio-moradia da Câmara no ano (todos os deputados)", "",
                f"- dados/brutos/camara_moradia.csv desta máquina é de {velho} (a coleta da Câmara roda na rodada do GitHub): "
                "não conferido aqui.", ""]
    elif (BRUTOS / "camara_moradia.csv").exists():
        try:
            html = baixar(f"{SITE}/transparencia/gastos-parlamentares/").text
        except Exception as e:  # noqa: BLE001 - a Câmara fora do ar: não conferido (1 alerta), sem derrubar a conferência
            log(f"Conferência: a página do auxílio-moradia não abriu ({e!r:.120})")
            html = ""
        texto = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))
        m = re.search(r"auxílio-moradia:\s*R\$\s*([\d\.,]+)", texto)
        oficial = numero_br(m.group(1)) if m else None
        mor = pd.read_csv(BRUTOS / "camara_moradia.csv")
        nossa = round(mor[mor.ano == ULTIMO_MES[0]].auxilio_moradia.sum(), 2)
        ok = oficial is not None and abs(nossa - oficial) < 1
        rel += ["## 4. Auxílio-moradia da Câmara no ano (todos os deputados)", "",
                f"- Nossa soma {ULTIMO_MES[0]}: R$ {nossa:,.2f}", f"- Página oficial: R$ {oficial:,.2f}" if oficial else "- Página oficial: não encontrado",
                f"- **{'OK' if ok else 'DIFERENTE'}**", ""]
        problemas += 0 if ok else 1
    else:  # a coleta da Câmara falhou antes da moradia: a base ficou com a parte anterior (coleta/padronizar.py)
        rel += ["## 4. Auxílio-moradia da Câmara no ano (todos os deputados)", "",
                "- Sem dados/brutos/camara_moradia.csv nesta rodada (a coleta da Câmara falhou): não conferido.", ""]

    # 5. Salários fora do padrão (para revisar à mão)
    sal = lanc[lanc.categoria == "salario"]
    fora = sal[(sal.valor.round(2) > max(SUBSIDIOS) + 0.01)]
    rel += ["## 5. Salários mensais acima do subsídio (revisar à mão)", "",
            f"Casos: {len(fora)}. Podem ser acertos de meses anteriores; confira na página oficial.", ""]
    nomes = {p["id"]: p["nome"] for p in politicos}
    for r in fora.sort_values("valor", ascending=False).head(15).itertuples():
        # quem não está mais na base (os lançamentos ficaram com o arquivo anterior, recusado pela gravação segura): o id
        rel.append(f"- {nomes.get(r.id_politico, r.id_politico)} — {r.mes:02.0f}/{r.ano}: R$ {r.valor:,.2f}")
    rel.append("")

    # 6. Assessores do Senado: pessoas na nossa conta × API
    rel += ["## 6. Senado: assessores encontrados na folha × quantidade informada pela API", ""]
    if (BRUTOS / "senado_pessoal.csv").exists() and (BRUTOS / "senado_assessores_gabinete.csv").exists():
        pessoal = pd.read_csv(BRUTOS / "senado_pessoal.csv")
        gab = pd.read_csv(BRUTOS / "senado_assessores_gabinete.csv")
        ultimo = gab[(gab.ano * 100 + gab.mes) == (gab.ano * 100 + gab.mes).max()]
        api = pessoal[pessoal.ano == ULTIMO_MES[0]].groupby("id_senador").quantidade.sum()
        cmp = ultimo.set_index("id_senador").join(api.rename("api")).dropna()
        cmp["dif"] = cmp.pessoas - cmp.api
        rel += [f"- Senadores comparados: {len(cmp)}",
                f"- Diferença mediana: {cmp.dif.median():.0f} pessoa(s); casos com diferença > 5: {(cmp.dif.abs() > 5).sum()}",
                "- Lembrete: o custo dos assessores do Senado é uma ESTIMATIVA (ver metadados).", ""]
        seg = ler_json(PROCESSADOS / "metadados.json").get("senado_equipe_segurada") or {}
        # padronizar._gab_senado: aviso, sem alerta (os meses fechados publicados são os da base anterior, já conferidos)
        if seg.get("sem_head"):
            rel += [f"- Equipe dos meses fechados sem a proteção da base do último commit: {seg['sem_head']}.", ""]
        if seg.get("meses"):
            rel += [f"- Equipe de {seg['meses']} meses fechados ficou como na base anterior: a releitura difere em R$ "
                    f"{seg['valor_releitura_menos_base']:,.0f} (o cache da folha do Senado se perdeu?). Maiores: "
                    + ", ".join(f"{i} ({m} meses, R$ {d:,.0f})" for i, m, d in seg.get("maiores", [])[:5]), ""]
        if seg.get("novos"):
            rel += [f"- Meses fechados que entraram pela releitura da equipe (não estavam na base anterior): {seg['novos']}", ""]
    else:
        rel += ["- Sem os arquivos brutos do Senado nesta rodada (a coleta falhou): não conferido.", ""]

    # 7. Sanidade: se algo grande quebrou (uma fonte fora do ar, um site que mudou de layout),
    #    estes números despencam. Cada falha soma 10 alertas e trava a publicação automática.
    # Usa o mês retrasado: no começo do mês, a folha do mês anterior pode ainda não ter saído.
    k = ULTIMO_MES[0] * 12 + (ULTIMO_MES[1] - 1) - 2
    ano_f, mes_f = k // 12, k % 12 + 1
    lanc["casa"] = lanc.id_politico.str[:3]
    def quantos(casa, cat, ano=None, mes=None):
        f = lanc[(lanc.casa == casa) & (lanc.categoria == cat) & (lanc.ano == (ano or ano_f)) & (lanc.mes == (mes or mes_f)) & (lanc.valor > 0)]
        return f.id_politico.nunique()
    # a verba de gabinete da Câmara sai com atraso (no fim de setembro e em 03/11/2026, o último mês era julho): vale o último
    # mês publicado, e o atraso tem limite
    (ano_v, mes_v), atraso_v = ultimo_mes_da_verba(lanc, ULTIMO_MES)
    chave = lanc.ano * 12 + lanc.mes.fillna(0)
    janela = (chave > ano_f * 12 + mes_f - 12) & (chave <= ano_f * 12 + mes_f)
    def cota_12m(casa):
        return lanc[janela & (lanc.casa == casa) & (lanc.categoria == "cota_parlamentar")].valor.sum()
    eq = pd.read_csv(PROCESSADOS / "equipe.csv")
    n_equipe_dep = eq[(eq.id_politico.str.startswith("dep")) & (eq.ano == ano_f) & (eq.mes == mes_f) & (eq.pessoas > 0)].id_politico.nunique()
    with open(RAIZ / "site" / "dados" / "dados.json", encoding="utf-8") as f:
        n_site = len(json.load(f)["p"])
    # governo federal: último mês publicado pelo Portal da Transparência
    exe = [p for p in politicos if p["casa"] == "executivo"]
    ult_e = max((p.get("ultimo_mes_publicado") or 0) for p in exe) if exe else 0
    no_cargo_e = [p["id"] for p in exe if ult_e in p.get("meses_no_cargo", [])]
    notas_capitais = []  # meses pulados na checagem dos gastos das capitais (POUCO_GASTO_NA_FONTE), com o motivo
    notas_prefeituras = []  # prefeituras sem a checagem dos secretários (meta sem_secretarios), com o motivo
    historico = historico_cadeiras()  # no cargo mês a mês (seções 7 e 7b)
    presas = partes_recusadas()  # lugares que ficaram com a parte anterior (trava da montagem ou perda de cobertura)
    com_salario_e = lanc[(lanc.casa == "exe") & (lanc.grupo == "ganha") & (lanc.ano * 100 + lanc.mes == ult_e)].id_politico.nunique()
    checagens = [
        (f"Governo federal: no cargo em {ult_e % 100:02d}/{ult_e // 100}", len(no_cargo_e), 30),
        ("Câmaras municipais com custo no arquivo do site", _cidades_com_custo(), 5000),
        ("Vereadores eleitos no arquivo do site", _vereadores_no_site(), 55000),
        *[c for cod, cm, ps in _vereadores_capitais() for c in checagens_do_lugar("cid", cod, cm, ps, notas_capitais)],
        *[c for cod, cm, ps in _prefeituras() for c in checagens_do_lugar("prefeitura", cod, cm, ps, notas_prefeituras)],
        *[c for uf, m, ps in _assembleias() for c in checagens_do_lugar("uf", uf, m, ps)],
        *checagens_segurados(presas),  # lugares segurados pela trava da montagem: muitos de uma vez, ou há muito tempo
        ("Governadores no arquivo do site", _governadores()[0], 27),
        ("Governadores com o valor da lei, da folha ou da tabela oficial", _governadores()[1], 18),
        ("Estados com o mês a mês do governador pela folha", _governadores()[2], 20),
        (f"Governo federal: com salário em {ult_e % 100:02d}/{ult_e // 100}", com_salario_e, 25),
        (f"Deputados com salário em {mes_f:02d}/{ano_f}", quantos("dep", "salario"), 480),
        (f"Deputados com verba de gabinete em {mes_v:02d}/{ano_v} (último mês publicado)" if ano_v else "Deputados com verba de gabinete publicada",
         quantos("dep", "assessores_gabinete", ano_v, mes_v) if ano_v else 0, 450),
        (f"Verba de gabinete da Câmara: meses até o limite de atraso ({ATRASO_MAXIMO_VERBA}); atraso de {atraso_v} mês(es)",
         ATRASO_MAXIMO_VERBA - atraso_v, 0),
        (f"Senadores com salário em {mes_f:02d}/{ano_f}", quantos("sen", "salario"), 75),
        (f"Senadores com assessores em {mes_f:02d}/{ano_f}", quantos("sen", "assessores_gabinete"), 60),
        ("Cota da Câmara nos últimos 12 meses (R$ milhões)", round(cota_12m("dep") / 1e6), 150),
        ("Cota do Senado nos últimos 12 meses (R$ milhões)", round(cota_12m("sen") / 1e6), 15),
        ("Parlamentares no arquivo do site", n_site, 700),
        (f"Deputados com a equipe contada em {mes_f:02d}/{ano_f}", n_equipe_dep, 450),
    ]
    # nome de fornecedor pessoa física no site (regra do projeto: só "Pessoa física"); cada nome é um alerta
    pessoas = _fornecedores_pessoa_no_site()
    problemas += len(pessoas)
    rel += ["## 6b. Fornecedor pessoa física pelo nome no site", "",
            f"- Nomes de fornecedor pessoa física (CPF ou sem CNPJ) em camaras.json e assembleias.json: {len(pessoas)} (tem de ser 0)",
            *[f"- {n}" for n in pessoas[:20]], ""]
    rel += secao_combustivel_rio()
    rel += ["## 7. Sanidade (trava a publicação automática)", "", "| Checagem | Valor | Mínimo | |", "|---|---:|---:|---|"]
    alertas, linhas, trocas = contar_checagens(checagens)
    problemas += alertas
    rel += linhas + [""]
    if trocas:
        rel += [f"Mais gente no cargo do que cadeiras, sem lista oficial de exercício (troca de titular e suplente na folha? "
                f"{PESO_TROCA_FOLHA} alertas cada, sem travar sozinho): {', '.join(trocas)}.", ""]
    if presas:
        rel += ["Lugares que ficaram com a parte anterior na montagem (o publicado é a parte que já tinha passado; o motivo "
                "também está na situação; as duas últimas checagens da tabela contam os lugares segurados):", "",
                *[f"- {a} (desde {desde_da_recusa(ev)[:10]}): {ev.get('texto', '')}" for a, ev in presas], ""]
    bens = falta_dos_bens()
    if bens:
        problemas += 1
        rel += [bens, ""]
    if notas_prefeituras:
        rel += ["Prefeituras com regra própria:", "", *[f"- {n}" for n in notas_prefeituras], ""]
    if notas_capitais:
        rel += ["Mês com despesa de poucos gabinetes na própria fonte (a checagem dos gastos usa o mês anterior):", "",
                *[f"- {n}" for n in notas_capitais], ""]
    acima = sorted((h for h in historico if h["pior"][0] > h["vagas"]), key=lambda h: (h["vagas"] - h["pior"][0], h["lugar"]))
    rel += ["## 7b. No cargo mês a mês, nos meses passados", "",
            "Pior mês de cada Assembleia e Câmara de capital, pela conta que desconta as trocas do mês "
            "(vereadores.comum.ocupacao_minima) ou, onde a fonte dá o dia de cada afastamento e retorno (PI, Recife, Fortaleza, GO), dia a dia "
            "(ocupacao_por_dia). Onde os meses passados ainda saem da folha ou da verba, que pagam o licenciado "
            "e o suplente no mesmo mês, fica só aqui, sem alerta; onde saem da fonte oficial de exercício, a checagem está na "
            "seção 7 e passar reprova a rodada.", "",
            f"- Lugares com algum mês acima das cadeiras: {len(acima)} (de {len(historico)})", ""]
    if acima:
        rel += ["| Lugar | Cadeiras | Pior mês | No cargo | Acima | Meses acima | |", "|---|---:|---|---:|---:|---:|---|",
                *[f"| {h['lugar']} | {h['vagas']} | {h['pior'][1] % 100:02d}/{h['pior'][1] // 100} | {h['pior'][0]} | "
                  f"{h['pior'][0] - h['vagas']} | {h['acima']} | "
                  f"{'nota do site' if h['nota'] else ('FALHOU' if h['oficial'] else 'só aviso')} |" for h in acima], ""]

    rel += ["---", f"**Total de alertas: {problemas}**"]
    (PROCESSADOS / "conferencia.md").write_text("\n".join(rel), encoding="utf-8")
    log(f"Conferência pronta: dados/processados/conferencia.md — {problemas} alerta(s)")
    return problemas
