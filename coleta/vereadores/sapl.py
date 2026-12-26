"""SAPL (Interlegis): o sistema legislativo usado por muitas câmaras. API JSON aberta em /api/.

Usado aqui só para: legislatura atual, mandatos (titulares e suplentes, com datas), e os dados de cada parlamentar
(nome parlamentar, nome completo, sexo, foto, partido atual). Os dados de cada parlamentar ficam guardados em
dados/municipios/<cidade>/sapl_parlamentares.csv: só se pergunta de novo por quem é novo, e com pausa entre os
pedidos (alguns SAPL pedem 60 s no robots.txt).
"""
import re
import time

import pandas as pd

import requests

from ..util import TempoEsgotado, _e_403, anotar_403, baixar, gravar_csv, log, recusado_403, verificar_prazo


def _get(base, caminho, params=None, pausa=2):
    """Um pedido à API do SAPL. Depois de um 403 (bloqueio ao robô identificado, CLAUDE.md), nenhum pedido à API desse SAPL
    se repete na mesma rodada (util.recusado_403, pela base da API): a consulta seguinte falha sem pedido."""
    verificar_prazo()
    api = f"{base}/api/"
    if recusado_403(api):
        raise requests.HTTPError(f"HTTP 403 nesta rodada em {api}; o pedido não se repete")
    try:
        r = baixar(f"{api}{caminho}", params=params, timeout=90)
    except requests.HTTPError as e:
        if _e_403(e):
            anotar_403(api)
        raise
    time.sleep(pausa)
    return r.json()


MAX_PAGINAS = 50  # 5.000 registros de 100 em 100: bem mais do que qualquer lista que lemos (parlamentares, mandatos)


def _todas(base, caminho, params, pausa, max_paginas=MAX_PAGINAS):
    """Todas as páginas de uma consulta da API. Laço com limite fixo de páginas e conferindo que a página avançou (o
    número que a API devolve e os registros): uma resposta que repete a anterior ou não acaba para com erro, em vez de
    repetir o pedido sem fim (CLAUDE.md, "Laço de paginação")."""
    params = dict(params or {}, page_size=100)
    saida, anterior = [], None
    for pagina in range(1, max_paginas + 1):
        d = _get(base, caminho, dict(params, page=pagina), pausa)
        res = d.get("results", [])
        pag = d.get("pagination", {}) or {}
        chave = [str(x.get("id", x)) if isinstance(x, dict) else str(x) for x in res]
        if (pag.get("page") not in (None, pagina)) or (res and chave == anterior):
            raise RuntimeError(f"SAPL {base}: a página {pagina} de {caminho} não avançou (a API devolveu de novo a anterior)")
        anterior = chave
        saida += res
        prox = pag.get("next_page")
        if not prox:
            return saida
        if isinstance(prox, int) and prox <= pagina:
            raise RuntimeError(f"SAPL {base}: a página seguinte a {pagina} de {caminho} seria a {prox}")
    raise RuntimeError(f"SAPL {base}: {caminho} passou de {max_paginas} páginas; parou")


def legislatura_atual(base, pausa=2):
    ls = _get(base, "parlamentares/legislatura/", {"o": "-numero", "page_size": 3}, pausa)["results"]
    return max(ls, key=lambda x: x["numero"])


def mandatos(base, legislatura_id, pausa=2, observacao=False):
    """DataFrame: parlamentar, inicio, fim, titular, votos (e a observação, texto livre da Câmara com as posses e as
    licenças, se `observacao`)."""
    ms = _todas(base, "parlamentares/mandato/", {"legislatura": legislatura_id}, pausa)
    nome = lambda s: re.sub(r"\s+\d+ª.*$", "", s or "").strip()  # "ALDENOR LIMA 19ª (2025 - 2028) (Atual)" -> "ALDENOR LIMA"
    return pd.DataFrame([{"parlamentar": m["parlamentar"], "nome": nome(m.get("__str__")), "inicio": m.get("data_inicio_mandato") or "",
                          "fim": m.get("data_fim_mandato") or "", "titular": bool(m.get("titular")), "votos": m.get("votos_recebidos"),
                          **({"observacao": " | ".join(l.strip() for l in (m.get("observacao") or "").splitlines() if l.strip())}
                             if observacao else {})} for m in ms])


def parlamentares(base, ids, arquivo, pausa=2, maximo=None):
    """Dados de cada parlamentar (guardados em `arquivo`; só busca os que faltam, no máximo `maximo` por vez)."""
    antigos = pd.read_csv(arquivo, dtype=str).fillna("") if arquivo.exists() else pd.DataFrame(columns=["id"])
    ja = set(antigos["id"].astype(str))
    faltam = [i for i in ids if str(i) not in ja]
    if maximo is not None:
        faltam = faltam[:maximo]
    novos, partidos = [], {}
    try:
        for i in faltam:
            p = _get(base, f"parlamentares/parlamentar/{i}/", None, pausa)
            fil = _get(base, "parlamentares/filiacao/", {"parlamentar": i}, pausa).get("results", [])
            atual = [f for f in fil if not f.get("data_desfiliacao")] or fil
            sigla = ""
            if atual:
                pid = max(atual, key=lambda f: f.get("data") or "")["partido"]
                if pid not in partidos:
                    partidos[pid] = _get(base, f"parlamentares/partido/{pid}/", None, pausa).get("sigla", "")
                sigla = partidos[pid]
            novos.append({"id": str(i), "nome_parlamentar": (p.get("nome_parlamentar") or "").strip(), "nome_completo": (p.get("nome_completo") or "").strip(),
                          "sexo": p.get("sexo") or "", "fotografia": p.get("fotografia") or "", "partido": sigla})
    except TempoEsgotado:
        raise
    except Exception as e:  # noqa: BLE001 — o que já veio fica guardado
        log(f"  SAPL {base}: parou em {len(novos)} de {len(faltam)} parlamentares ({e})")
    tabela = pd.concat([antigos, pd.DataFrame(novos)], ignore_index=True) if novos else antigos
    if novos:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        gravar_csv(tabela, arquivo)
    return tabela
