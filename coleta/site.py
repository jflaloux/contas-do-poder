"""Gera os dados compactos que o site usa: site/dados/dados.json.

Formato (chaves curtas para o arquivo ficar pequeno):
  meta: informações gerais, categorias, tipos de despesa da cota, salário mínimo, pendências
  p: lista de políticos, cada um com
     id, k ("d" deputado / "s" senador / "e" governo federal), n (nome), nc (nome civil), g (cargo), pt (partido), uf,
     tp (só governo: "pr" presidente, "vp" vice, "mi" ministro), rel (id do mesmo político no outro cargo, se houver),
     q (só governo: [meses, total] recebido depois de deixar o cargo, fora das médias),
     j (quem tem dois cargos: id do registro "tudo junto"),
  Registros "tudo junto" (k "j", id "jun-..."): somam os dois cargos sem contar nada duas vezes, com
     cg: [{id, g, x, de, ate, ex}] os cargos (ex = meses exercendo) e tr: [[aaaamm_inicio, aaaamm_fim, "e"|"d"|"s"], ...]
     o cargo de cada mês.
     f (foto: "fotos/{id}.webp" no próprio site, ou o endereço oficial se não baixou), x (em exercício), o (página oficial),
     per: {"2023": {m, mg, mc, me, g, c, e, pm, mp, pu, cats}, ..., "leg": {...}}
          m = meses com algum valor; mg/mc/me = meses com ganha/custa/equipe;
          g/c/e = totais de ganha, custa (despesas dele) e equipe;
          pm = soma de pessoas-mês da equipe; mp = meses com equipe contada; pu = pessoas no último mês
          mgf/mcf/mef, gfv/cfv/efv, catsfv e pmf/mpf/epf (deputados, senadores e "tudo junto", só quando há): a parte em
          curso (depois de meta.media_ate) de mg/mc/me, g/c/e, cats e pm/mp/ep, que fica no total e sai da média por mês
     t: série mensal [[aaaamm, ganha, custa, equipe, pessoas, rateado], ...]
        rateado = parte do mês que veio de um valor anual dividido pelos meses (aproximação)
     dt: {"2025": {"cota_parlamentar": [[índice_do_tipo, valor], ...], "viagens_oficiais": [...], ...}, ..., "leg": {...}}
         detalhe de algumas categorias (até 8 tipos cada, total do período; o site divide pelos meses)
     nv: {"2025": viagens, ...} (só governo: número de viagens oficiais no período)
     vsr: ["2023", ...] (só governo: anos no cargo em que o arquivo de viagens do Portal não tem nenhuma linha em nome da
          pessoa; o site diz "O Portal da Transparência não traz viagens em nome de {nome} em {ano}.", e não R$ 0)
     im: imóvel funcional
"""
import json
import re
from datetime import datetime

import pandas as pd

from . import balanco, enderecos, executivo, padronizar
from .config import BRUTOS, PROCESSADOS, RAIZ
from .util import gravar_json, hoje_brasil, ler_json, log, normalizar_nome

SAIDA = RAIZ / "site" / "dados" / "dados.json"
FOTOS = RAIZ / "site" / "fotos"


# Nomes curtos e em linguagem simples para os tipos de despesa da cota (Câmara e Senado usam nomes diferentes)
TIPOS_SIMPLES = [
    ("SEM DETALHE", "Passagens aéreas e itens sem detalhe*"),
    ("PASSAGE", "Passagens"),
    ("ALUGUEL DE IMOVEIS", "Escritório no estado"),
    ("MANUTENCAO DE ESCRITORIO", "Escritório no estado"),
    ("MATERIAL DE CONSUMO", "Material de escritório"),
    ("DIVULGACAO", "Divulgação do mandato"),
    ("CONSULTORIA", "Consultorias e serviços de apoio"),
    ("LOCOMOCAO", "Locomoção, hospedagem, alimentação e combustível"),
    ("COMBUSTIVE", "Combustível"),
    ("AERONAVE", "Fretamento de aviões"),
    ("EMBARCAC", "Fretamento de barcos"),
    ("VEICULOS", "Aluguel de carros"),
    ("HOSPEDAGEM", "Hospedagem"),
    ("ALIMENTACAO", "Alimentação"),
    ("TELEFONIA", "Telefone"),
    ("POSTAIS", "Correios"),
    ("SEGURANCA", "Segurança privada"),
    ("AUXILIO-MORADIA", "Complemento do auxílio-moradia"),
    ("TAXI", "Táxi, pedágio e estacionamento"),
    ("CURSO", "Cursos e eventos"),
    ("ASSINATURA", "Assinaturas de publicações"),
    ("TOKENS", "Certificados digitais"),
]


def tipo_simples(descricao):
    d = normalizar_nome(descricao)
    for chave, nome in TIPOS_SIMPLES:
        if chave in d:
            return nome
    return descricao.strip().capitalize()


def _empresa(texto):
    """'Jetons: SERVICO SOCIAL DO COMERCIO - SESC' -> 'Servico Social do Comercio (SESC)'."""
    t = texto.replace("Jetons: ", "").strip()
    sigla = ""
    if " - " in t and len(t.rsplit(" - ", 1)[1]) <= 8:
        t, sigla = t.rsplit(" - ", 1)
    pequenas = {"de", "da", "do", "das", "dos", "e", "em", "a", "o"}
    palavras = []
    for k, w in enumerate(t.split()):
        if "." in w or (w.isupper() and len(w) <= 2 and w.lower() not in pequenas):
            palavras.append(w)  # S.A., BB...
        elif k and w.lower() in pequenas:
            palavras.append(w.lower())
        else:
            palavras.append(w.capitalize())
    nome = " ".join(palavras)
    return f"{nome} ({sigla})" if sigla else nome


# categorias com detalhe por tipo -> como transformar a descrição do lançamento no nome do tipo
DETALHE = {
    "cota_parlamentar": tipo_simples,
    "outros_gastos_mandato": lambda d: re.sub(r"\s*\(ATC[^)]*\)", "", d.split(" (R$")[0]).strip(),
    "viagens_oficiais": lambda d: d.split(" (")[0].strip(),
    "jetons": _empresa,
}


def _mes_seguinte(aaaamm):
    a, m = divmod(aaaamm, 100)
    return a * 100 + m + 1 if m < 12 else (a + 1) * 100 + 1


def _item_junto(j, per, serie, dt, nv, mm):
    """Registro 'tudo junto' de quem tem dois cargos: cargos, cargo de cada mês e os totais somados."""
    e, par = j["exe"], j["par"]
    k_par = "d" if par["casa"] == "camara" else "s"
    meses_min = set(e.get("meses_no_cargo") or [])
    ultimo_portal = e.get("ultimo_mes_publicado") or 0
    # o Portal atrasa ~2 meses: quem era ministro no último mês publicado segue ministro nos meses seguintes, até voltar
    # ao Congresso (em exercício na lista da Câmara ou do Senado e com cota ou equipe no mês)
    ministro_no_fim = ultimo_portal in meses_min
    gabinete = {int(r.ano) * 100 + int(r.mes) for r in mm.itertuples() if r.custa > 0 or r.equipe > 0}

    def ainda_ministro(m):
        return ministro_no_fim and m > ultimo_portal and not (par.get("em_exercicio") and m in gabinete)

    ativos = {int(r.ano) * 100 + int(r.mes) for r in mm.itertuples() if r.ganha > 0 or r.custa > 0 or r.equipe > 0}
    exercendo = sorted(m for m in gabinete if m not in meses_min and not ainda_ministro(m))
    faixas = []
    for m in sorted(ativos | meses_min):
        c = "e" if m in meses_min or ainda_ministro(m) else k_par
        if faixas and faixas[-1][2] == c and _mes_seguinte(faixas[-1][1]) == m:
            faixas[-1][1] = m
        else:
            faixas.append([m, m, c])
    cargo_par = par["cargo"][0].lower() + par["cargo"][1:]
    foto_exe = FOTOS / f"{e['id']}.webp"
    return {
        "id": j["id"], "k": "j", "n": e["nome"], "nc": e.get("nome_civil"),
        "g": f"{e['cargo']} e {cargo_par}", "pt": par.get("partido"), "uf": par.get("uf"),
        "f": f"fotos/{e['id']}.webp" if foto_exe.exists() else par.get("foto"),
        "x": 1 if (e.get("em_exercicio") or par.get("em_exercicio")) else 0, "o": e.get("pagina_oficial"),
        "per": per, "t": serie, "dt": dt, **({"nv": nv} if nv else {}),
        "tr": faixas,
        "cg": [
            {"id": e["id"], "g": e["cargo"], "x": 1 if e.get("em_exercicio") else 0,
             "de": min(meses_min) if meses_min else None, "ate": max(meses_min) if meses_min else None, "ex": len(meses_min)},
            {"id": par["id"], "g": par["cargo"], "x": 1 if par.get("em_exercicio") else 0,
             "de": exercendo[0] if exercendo else None, "ate": exercendo[-1] if exercendo else None, "ex": len(exercendo)},
        ],
    }


def _r(v):
    return int(round(float(v)))


HISTORICO = RAIZ / "dados" / "referencia" / "camara_historico.json"
API_CAMARA = "https://dadosabertos.camara.leg.br/api/v2"


def _em_exercicio(id_num, legislatura):
    """Meses (AAAAMM) em que o deputado estava em exercício na legislatura, pelo histórico da Câmara (posse, licença,
    afastamento, reassunção...). O histórico fica guardado em dados/referencia/camara_historico.json."""
    from .util import baixar
    guardado = ler_json(HISTORICO) if HISTORICO.exists() else {}
    if str(id_num) not in guardado:
        try:
            d = baixar(f"{API_CAMARA}/deputados/{id_num}/historico", headers={"Accept": "application/json"}).json()["dados"]
        except Exception as e:  # noqa: BLE001 — sem o histórico, fica tudo como está
            log(f"Site: histórico do deputado {id_num} indisponível ({e})")
            return None
        guardado[str(id_num)] = [[x["dataHora"][:10], x.get("idLegislatura"), x.get("situacao")] for x in d]
        HISTORICO.parent.mkdir(parents=True, exist_ok=True)
        gravar_json(HISTORICO, guardado, compacto=False, indent=1)
    # mesma leitura do balanço (coleta/balanco.py): "CONVOCADO" também é exercício, e no mesmo dia vale a ordem da API
    return balanco.meses_em_exercicio(guardado[str(id_num)])


def _salario_repetido(no_mes, repetidos):
    """{AAAAMM} do mês seguinte à saída cujo salário é igual (R$ 1 a mais ou a menos) ao de um mês que já sai."""
    return {m for m, v in no_mes.items() if any(abs(v - x) <= 1 for x in repetidos)}


def _sem_pagamento_fora_do_mandato(lanc):
    """Tira o "salário" de meses em que o deputado não estava no mandato.

    A página de remuneração de cada deputado no site da Câmara mostra, como "salário do deputado", também o que é pago
    a ex-deputados que ainda não tinham assumido ou que já tinham saído (suplentes); a página não diz a que se refere
    o pagamento: de 1/7 do subsídio (Marcelo Nilo, R$ 6.623,74 por mês até tomar posse como
    suplente, em abril de 2026) ao subsídio inteiro (Ivan Valente, depois de deixar a suplência em abril de 2026). Pelo
    histórico oficial da Câmara, tiramos o salário (e o resto do contracheque) dos meses sem nenhum dia em exercício nem
    de licença e sem cota nem equipe (um estorno não conta como gasto do mês): o licenciado continua no mandato e pode
    ficar com o salário dele (secretário de Estado, ministro). No mês seguinte à saída ficam os acertos do contracheque
    detalhado (os dias do mês anterior, férias e 13º proporcionais), e o salário da página sai quando é igual ao de um
    mês que já sai (o mesmo pagamento que se repete). Até 09/11/2026 só saía o pagamento menor que 40% do
    subsídio, em qualquer mês fora do exercício (ver site/dados/correcoes.json)."""
    dep = lanc[lanc.id_politico.str.startswith("dep-")]
    sal = dep[dep.categoria == "salario"].groupby(["id_politico", "ano", "mes"]).valor.sum()
    gabinete = dep[dep.grupo != "ganha"].groupby(["id_politico", "ano", "mes"]).valor.sum()  # cota, diárias, equipe
    suspeitos = sorted({i for (i, a, m), v in sal.items() if v > 0 and not gabinete.get((i, a, m), 0) > 0})
    historicos = ler_json(HISTORICO) if HISTORICO.exists() else {}
    tirar = pd.Series(False, index=lanc.index)
    am = lanc.ano * 100 + lanc.mes.fillna(0).astype(int)
    com_gabinete = {(i, int(a) * 100 + int(m)) for (i, a, m), v in gabinete.items() if v > 0}  # estorno não é sinal de exercício
    sem_gabinete = pd.Series([(i, x) not in com_gabinete for i, x in zip(lanc.id_politico, am)], index=lanc.index) & lanc.mes.notna()
    extra = []
    for pid in suspeitos:
        meses = _em_exercicio(pid.split("-")[1], None)
        if meses is None:
            continue
        # só os meses fora do exercício e fora de licença, sem cota nem equipe: licenciado que optou pelo salário do
        # mandato (um secretário de Estado, por exemplo) continua na conta
        ev = historicos.get(pid.split("-")[1], [])
        licenca = balanco.meses_em_licenca(ev)
        # o mês seguinte à saída traz os acertos dela (os dias do mês anterior, férias e 13º proporcionais): fica
        depois = balanco.meses_depois_da_saida(ev)
        # o salário e o resto do contracheque da Câmara (13º, acertos) daquele mês
        fora = ((lanc.id_politico == pid) & (lanc.categoria == "salario") | (lanc.id_politico == pid) & (lanc.fonte == "camara_detalhe")
                & (lanc.grupo == "ganha")) & ~am.isin(meses) & ~am.isin(licenca) & ~am.isin(depois) & sem_gabinete
        # no mês seguinte à saída ficam os acertos do contracheque detalhado, mas o salário da página de remuneração sai
        # quando é igual (R$ 1 a mais ou a menos) ao de um mês que já sai: é o mesmo pagamento que se repete (Leônidas
        # Cristino, mai/2026, R$ 29.144,46, igual a jun a out/2026)
        da_pagina = (lanc.id_politico == pid) & (lanc.categoria == "salario") & (lanc.fonte == "camara_remuneracao")
        repetidos = [v for v in lanc[fora & da_pagina].groupby(am[fora & da_pagina]).valor.sum() if v > 0]
        if repetidos:
            no_mes = lanc[da_pagina & am.isin(depois)].groupby(am[da_pagina & am.isin(depois)]).valor.sum()
            iguais = _salario_repetido(no_mes.to_dict(), repetidos)
            fora |= da_pagina & am.isin(iguais) & ~am.isin(meses) & ~am.isin(licenca) & sem_gabinete
        if fora.any():
            log(f"Site: {pid}: {int(fora.sum())} meses de pagamento fora do exercício do mandato saem da conta "
                f"(R$ {lanc[fora].valor.sum():,.2f})")
        tirar |= fora
        # o que é informado por ano e foi dividido pelos meses com salário (auxílio-moradia, marcado "rateado") também
        # sai desses meses e é redividido pelos meses que ficam, no mesmo ano
        meses_fora = set(am[fora])
        rat = (lanc.id_politico == pid) & lanc.rateado.fillna(False).astype(bool) & am.isin(meses_fora)
        for ano, g in lanc[rat].groupby("ano"):
            ficam = sorted(set(am[(lanc.id_politico == pid) & (lanc.categoria == "salario") & (lanc.ano == ano) & ~am.isin(meses_fora)]))
            if ficam:
                por_cat = g.groupby(["grupo", "categoria", "descricao", "fonte"], dropna=False).valor.sum()
                for (grupo_, cat, desc, fonte), total in por_cat.items():
                    extra.append(pd.DataFrame([{"id_politico": pid, "ano": ano, "mes": m % 100, "grupo": grupo_, "categoria": cat,
                                                "descricao": desc, "valor": total / len(ficam), "fonte": fonte, "rateado": True} for m in ficam]))
        tirar |= rat
    return pd.concat([lanc[~tirar], *extra], ignore_index=True) if extra else lanc[~tirar]


def ajudas_de_custo(lanc):
    """{id: {"AAAA": [[aaaamm, valor], ...], "leg": [...]}}: o mês de cada pagamento da ajuda de custo (e das outras
    verbas indenizatórias de pagamento único, categoria ajuda_de_custo), como a folha registra. É o mês real do
    pagamento, para o site não precisar estimar (campo "aj" em dados.json)."""
    a = lanc[(lanc.categoria == "ajuda_de_custo") & lanc.mes.notna()]
    if not len(a):
        return {}
    g = a.groupby(["id_politico", "ano", "mes"]).valor.sum()
    saida = {}
    for (pid, ano, mes), v in g.items():
        if abs(v) < 1:
            continue
        am = int(ano) * 100 + int(mes)
        d = saida.setdefault(pid, {})
        d.setdefault(str(int(ano)), []).append([am, _r(v)])
        d.setdefault("leg", []).append([am, _r(v)])
    for d in saida.values():
        for k in d:
            d[k].sort()
    return saida


# a cota fecha (meses_fechados): "total", no último mês completo pela contagem e pelo total; "prazo", também só até o último
# mês com os 90 dias do prazo das notas
COTA_FECHA = "prazo"
PRAZO_COTA_DIAS = 90  # Ato da Mesa 43/2009, art. 4º: a nota da cota se apresenta "no prazo máximo de noventa dias"


def _fechado_90(meses, hoje, prazo=PRAZO_COTA_DIAS):
    """O último mês cujo fim (o dia 1º do mês seguinte) foi há `prazo` dias ou mais: até ele, as notas da cota já tiveram o
    prazo inteiro para chegar (Câmara: Ato da Mesa 43/2009, https://www2.camara.leg.br/legin/int/atomes/2009/atodamesa-43-
    21-maio-2009-588364-publicacaooriginal-112820-cd-mesa.html, art. 4º)."""
    from datetime import date
    ok = [m for m in meses if (hoje - date(m // 100 + (m % 100 == 12), m % 100 % 12 + 1, 1)).days >= prazo]
    return max(ok) if ok else None


def _completo(cont, tot=None):
    """O último mês completo pela contagem de pessoas com valor no mês e, se dado, também pelo total (o menor dos dois):
    vereadores.comum.ultimo_mes_completo (80% da mediana dos 6 meses anteriores ou do mesmo mês do ano anterior)."""
    from .vereadores.comum import ultimo_mes_completo
    meses = sorted(set(cont) | set(tot or {}))
    if not meses:
        return None
    c = ultimo_mes_completo(cont, meses)
    if tot is not None:
        t_ = ultimo_mes_completo(tot, meses)
        c = min(c, t_) if c and t_ else None
    return c


def em_curso_do_periodo(mm, fechado, cats_do_mes, forcar=None):
    """Os meses em curso de um período de uma pessoa (mm: ano, mes, ganha, custa, equipe), pelos meses fechados da Casa
    (fechado: {"g", "c", "e"}: AAAAMM, meses_fechados; None = nenhum corte). Os meses de `forcar` (os meses como ministro no
    "tudo junto") nunca ficam em curso: a página de ministro os conta. Devolve ({"g", "c", "e"}: máscara dos meses em curso de
    cada parte, extra) com extra = gfv, cfv, efv (o valor desses meses, dentro de g, c, e, que o site desconta antes de
    dividir) e catsfv (as categorias deles, dentro de cats). cats_do_mes(ano, mes, grupo) dá {categoria: valor}. A ajuda de
    custo (pagamento único) fica de fora de gfv e catsfv: o site já a tira do "por mês" em qualquer mês (app.js, unicosDe).
    Os nomes não são gf, cf e catsf: nas Câmaras e Assembleias, esses meses já ficam fora de mg e mc; aqui eles continuam
    dentro de mg, mc e me (para a página aberta com o código anterior mostrar os mesmos números), e mgf, mcf, mef (no bloco)
    dizem quantos são."""
    am = mm.ano.astype(int) * 100 + mm.mes.astype(int)
    corte = {k: (fechado or {}).get(k) or 999999 for k in ("g", "c", "e")}
    ministro = am.isin(forcar or set())
    em_curso = {k: (am > corte[k]) & ~ministro for k in corte}
    extra, catsf = {}, {}
    for k, col in (("g", "ganha"), ("c", "custa"), ("e", "equipe")):
        fora = mm[em_curso[k]]
        if not len(fora):
            continue
        valor, de_cats = float(fora[col].sum()), {}
        for a_, m_ in zip(fora.ano.astype(int), fora.mes.astype(int)):
            for cat_, v in cats_do_mes(a_, m_, col).items():
                if cat_ == "ajuda_de_custo":
                    valor -= v
                else:
                    de_cats[cat_] = de_cats.get(cat_, 0.0) + v
        if abs(valor) >= 0.005:
            extra[k + "fv"] = _r(valor)
            for cat_, v in de_cats.items():
                catsf[cat_] = catsf.get(cat_, 0.0) + v
    if catsf:
        extra["catsfv"] = {k: _r(v) for k, v in catsf.items() if abs(v) >= 1}
    return em_curso, extra


def dia_da_leitura(meta, casa, hoje):
    """O dia em que os dados da Casa ("camara" ou "senado") foram lidos: o da base anterior, se a parte ficou dela
    (meta.base_anterior), ou o da base (meta.gerado_em); nunca depois de hoje. O prazo de 90 dias da cota (_fechado_90) conta
    desse dia, não do dia da montagem: uma parte que deixou de ser lida (uma rodada que falhou; a 57ª legislatura, se a coleta
    dela parar em fevereiro de 2027) não fecha um mês só porque o tempo passou, sem as notas que chegaram depois."""
    from datetime import date
    d = ((meta.get("base_anterior") or {}).get(casa) or {}).get("dados_de") or meta.get("gerado_em")
    try:
        return min(hoje, date.fromisoformat(str(d)[:10]))
    except ValueError:
        return hoje


def meses_fechados(mensal, cota, outros, hoje, cota_fecha=None):
    """O último mês fechado de cada parte, numa Casa do Congresso (25/12/2026): {"g": salário, "c": gastos do mandato, "e":
    equipe}. Os meses depois dele estão em curso (a Câmara e o Senado ainda lançam valores do mês: cota, folha da equipe,
    13º) e ficam fora da média por mês, com o valor no total (mgf e gfv, em cada período). Até 12/2026, o mês em curso
    contava na média como um mês inteiro (em 23/12, a cota de nov/2026 tinha 478 dos ~510 deputados, e a equipe de
    dezembro do Senado, um terço do mês).
    - salário e equipe: o último mês completo pela contagem e pelo total (_completo);
    - cota: o menor entre o último completo pela contagem e o último com os 90 dias do prazo de apresentação das notas
      (_fechado_90): pelo total, os meses da eleição puxam a referência para baixo e um mês ainda incompleto passava;
    - outros gastos do mandato (Senado): pela contagem e pelo total; os gastos do mandato fecham no menor dos dois.
    mensal: [ano, mes, ganha, equipe] por pessoa e mês da Casa; cota e outros: [ano, mes, valor] por pessoa e mês; hoje: o dia
    em que a cota foi lida (dia_da_leitura)."""
    def por_mes(df, col):
        am = df.ano.astype(int) * 100 + df.mes.astype(int)
        v = df.assign(am=am)[df[col].abs() >= 0.5]
        return v.groupby("am").size().to_dict(), v.groupby("am")[col].sum().to_dict()
    saida = {}
    for k, col in (("g", "ganha"), ("e", "equipe")):
        cont, tot = por_mes(mensal, col)
        saida[k] = _completo(cont, tot)
    cont, tot_c = por_mes(cota, "valor") if len(cota) else ({}, {})
    c = _completo(cont, tot_c)
    if (cota_fecha or COTA_FECHA) == "prazo":
        f90 = _fechado_90(sorted(cont), hoje)
        c = min(c, f90) if c and f90 else None
    if len(outros):
        cont_o, tot_o = por_mes(outros, "valor")
        o = _completo(cont_o, tot_o)
        c = min(c, o) if c and o else c or o
    saida["c"] = c
    return saida


def anos_do_site(anos):
    """Os anos de meta.anos: os da Câmara, do Senado e do governo federal e, além deles, até o ano de hoje em Brasília. Os
    outros grupos (governadores, Câmaras, Assembleias) podem chegar a um ano novo antes do primeiro mês dele no Congresso,
    e o site só lista, no ranking de um grupo, os anos que estão aqui (app.js, anosGrupo)."""
    return [str(a) for a in sorted(set(anos) | set(range(min(anos, default=2023), hoje_brasil().year + 1)))]


def sem_ano_sem_salario(lanc):
    """Os lançamentos sem o ano que começou, em cada Casa do Congresso, enquanto ela não tem nenhum salário dele: as primeiras notas
    da cota de janeiro saem antes do primeiro salário do ano, e a página do deputado ou senador teria o ano novo com R$ 0 no
    salário (e o de quem não tem 2025 abriria nele). Os valores continuam na base e entram, no ano e no "Mandato todo", com o
    primeiro salário. Os anos anteriores não mudam."""
    fica = pd.Series(True, index=lanc.index)
    for prefixo, casa in (("dep-", "Câmara"), ("sen-", "Senado")):
        da_casa = lanc.id_politico.str.startswith(prefixo)
        com_salario = lanc.ano[da_casa & (lanc.categoria == "salario") & (lanc.valor > 0)]
        if not len(com_salario):
            continue
        novos = da_casa & (lanc.ano > com_salario.max())
        if novos.any():
            log(f"Site: {casa}, {int(novos.sum())} lançamentos de {', '.join(map(str, sorted(set(lanc.ano[novos].astype(int)))))} "
                "(R$ {:,.2f}) esperam o primeiro salário do ano para entrar no site".format(float(lanc.valor[novos].sum())))
            fica &= ~novos
    return lanc[fica]


def executar():
    politicos = padronizar.ministro_fora_se_no_congresso(ler_json(PROCESSADOS / "politicos.json"))
    meta = ler_json(PROCESSADOS / "metadados.json")
    lanc = pd.read_csv(PROCESSADOS / "lancamentos.csv.gz")
    equipe = pd.read_csv(PROCESSADOS / "equipe.csv")
    lanc = sem_ano_sem_salario(_sem_pagamento_fora_do_mandato(lanc))

    # Quem tem dois cargos (ministro que é deputado ou senador): um registro "tudo junto" que soma os dois sem
    # contar nada duas vezes. Entra tudo do Congresso e, do governo, só o que vem do Portal da Transparência
    # (o salário que o Congresso pagou nos meses como ministro já está do lado do Congresso).
    por_id = {p["id"]: p for p in politicos}
    juntos, extra_l, extra_e = [], [], []
    for e in politicos:
        par = por_id.get(e.get("relacionado")) if e["casa"] == "executivo" else None
        if not par:
            continue
        jid = "jun-" + e["id"].split("-")[1]
        extra_l.append(lanc[lanc.id_politico == par["id"]].assign(id_politico=jid))
        extra_l.append(lanc[(lanc.id_politico == e["id"]) & lanc.fonte.str.startswith("portal_")].assign(id_politico=jid))
        extra_e.append(equipe[equipe.id_politico == par["id"]].assign(id_politico=jid))
        juntos.append({"id": jid, "casa": "junto", "nome": e["nome"], "exe": e, "par": par})
    if juntos:
        lanc = pd.concat([lanc, *extra_l], ignore_index=True)
        equipe = pd.concat([equipe, *extra_e], ignore_index=True)
        # Na página só de deputado/senador, sai o salário dos meses como ministro: ele já está na página de ministro
        # (pago pelo Congresso, porque o licenciado pode escolher o salário do mandato) e não pode aparecer duas
        # vezes. Assim ministro + parlamentar = tudo junto. O "tudo junto" já foi montado acima, com tudo.
        am = lanc.ano * 100 + lanc.mes.fillna(0)
        tirar = pd.Series(False, index=lanc.index)
        for j in juntos:
            copiado = (lanc.id_politico == j["exe"]["id"]) & (lanc.grupo == "ganha") & ~lanc.fonte.str.startswith("portal_")
            meses = set(am[copiado])
            if meses:
                tirar |= (lanc.id_politico == j["par"]["id"]) & (lanc.grupo == "ganha") & ~lanc.rateado.astype(bool) & am.isin(meses)
        if tirar.any():
            log(f"Site: {int(tirar.sum())} lançamentos de salário dos meses como ministro saem da página de deputado/senador")
            lanc = lanc[~tirar]
    junto_de = {}
    for j in juntos:
        junto_de[j["exe"]["id"]] = junto_de[j["par"]["id"]] = j["id"]

    # detalhe por tipo de algumas categorias (o que aparece ao abrir cada linha do contracheque)
    det = lanc[lanc.categoria.isin(DETALHE)].copy()
    det["tipo"] = [DETALHE[c](d) for c, d in zip(det.categoria, det.descricao)]
    tipos = sorted(det["tipo"].unique())
    idx_tipo = {t: i for i, t in enumerate(tipos)}
    det_ano = det.groupby(["id_politico", "ano", "categoria", "tipo"])["valor"].sum()
    det_leg = det.groupby(["id_politico", "categoria", "tipo"])["valor"].sum()
    det_ids = set(det_ano.index.get_level_values(0))
    # número de viagens do governo federal, só nos meses no cargo
    viagens = pd.read_csv(BRUTOS / "executivo_viagens.csv") if (BRUTOS / "executivo_viagens.csv").exists() else None
    creditos = ler_json(FOTOS / "creditos.json").get("fotos", {}) if (FOTOS / "creditos.json").exists() else {}
    no_cargo = {p["id"]: set(p.get("meses_no_cargo") or []) for p in politicos if p["casa"] == "executivo"}
    for j in juntos:
        no_cargo[j["id"]] = no_cargo.get(j["exe"]["id"], set())

    # Valores por mês e grupo; cada média usa os seus próprios meses
    # (ex.: deputado licenciado não recebe salário, mas o gabinete continua gastando).
    mensal = (lanc[lanc.mes.notna()].groupby(["id_politico", "ano", "mes", "grupo"])["valor"].sum()
              .unstack("grupo").fillna(0.0).reset_index())
    for g in ("ganha", "custa", "equipe"):
        if g not in mensal:
            mensal[g] = 0.0
    mensal = mensal.merge(equipe[["id_politico", "ano", "mes", "pessoas"]], on=["id_politico", "ano", "mes"], how="left")
    mensal["pessoas"] = mensal["pessoas"].fillna(0).astype(int)
    rateado = (lanc[lanc.rateado].groupby(["id_politico", "ano", "mes"])["valor"].sum()
               .rename("rateado").reset_index())
    mensal = mensal.merge(rateado, on=["id_politico", "ano", "mes"], how="left")
    mensal["rateado"] = mensal["rateado"].fillna(0.0)
    totais = lanc.groupby(["id_politico", "ano", "grupo"])["valor"].sum()
    cats = lanc.groupby(["id_politico", "ano", "categoria"])["valor"].sum()

    def bloco(pid, mm, anos, exe=False, forcar=None, fechado=None):
        """Resumo de um período: meses, totais por grupo, pessoas da equipe e categorias.
        Governo federal: as viagens não acontecem todo mês, então a média dos gastos usa todos os meses no cargo.
        fechado ({"g", "c", "e"}: AAAAMM, meses_fechados): os meses depois do último fechado de cada parte ficam fora da
        média dela. m, mg, mc, me, g, c, e, pm, mp, pu, ep e cats continuam como antes de 12/2026 (com esses meses dentro);
        o que está em curso vai à parte, só quando há: mgf, mcf, mef (quantos meses de mg, mc, me), gfv, cfv, efv e catsfv
        (o valor deles) e pmf, mpf, epf (a parte deles em pm, mp, ep). O site desconta: (g - gfv) / (mg - mgf)."""
        g = sum(totais.get((pid, a, "ganha"), 0.0) for a in anos)
        c = sum(totais.get((pid, a, "custa"), 0.0) for a in anos)
        e = sum(totais.get((pid, a, "equipe"), 0.0) for a in anos)
        em_curso, extra = em_curso_do_periodo(mm, fechado, lambda a_, m_, g_: cats_em_curso.get((pid, a_, m_, g_), {}),
                                              forcar)
        # média por pessoa: só meses que têm o custo da equipe E a contagem de pessoas
        com_equipe = mm[(mm.pessoas > 0) & (mm.equipe > 0)].sort_values(["ano", "mes"])
        com_pessoas = mm[mm.pessoas > 0].sort_values(["ano", "mes"])
        cat = {}
        for a in anos:
            if (pid, a) in cats_idx:
                for k, v in cats.loc[pid, a].items():
                    cat[k] = cat.get(k, 0.0) + v
        m = int(((mm.ganha > 0) | (mm.custa > 0) | (mm.equipe > 0)).sum())
        conta_c = (mm.custa > 0) | (mm.ano * 100 + mm.mes).isin(forcar or set())
        equipe_em_curso = com_equipe[em_curso["e"].reindex(com_equipe.index, fill_value=False)]
        em_curso_n = {"mgf": 0 if exe else int(((mm.ganha > 0) & em_curso["g"]).sum()),
                      "mcf": 0 if exe else int((conta_c & em_curso["c"]).sum()),
                      "mef": 0 if exe else int(((mm.equipe > 0) & em_curso["e"]).sum()),
                      "pmf": int(equipe_em_curso.pessoas.sum()), "mpf": int(len(equipe_em_curso)),
                      "epf": _r(equipe_em_curso.equipe.sum())}
        return {
            "m": m,
            "mg": int((mm.ganha > 0).sum()), "me": int((mm.equipe > 0).sum()),
            "mc": m if exe else int(conta_c.sum()),
            "g": _r(g), "c": _r(c), "e": _r(e),
            "pm": int(com_equipe.pessoas.sum()), "mp": int(len(com_equipe)),
            "pu": int(com_pessoas.pessoas.iloc[-1]) if len(com_pessoas) else 0,
            "ep": _r(com_equipe.equipe.sum()),
            "cats": {k: _r(v) for k, v in cat.items() if abs(v) >= 1},
            **{k: v for k, v in em_curso_n.items() if v},
            **extra,
        }

    # o último mês fechado de cada parte, na Câmara e no Senado (meses_fechados); os meses depois dele ficam fora da média
    casa_de = {p["id"]: {"camara": "d", "senado": "s"}.get(p["casa"]) for p in politicos}
    hoje = hoje_brasil()
    fechados = {}
    for k in ("d", "s"):
        ids = {i for i, c in casa_de.items() if c == k}
        mm_k = mensal[mensal.id_politico.isin(ids)]
        lk = lanc[lanc.id_politico.isin(ids) & lanc.mes.notna()]
        pm = lambda cat: lk[lk.categoria == cat].groupby(["id_politico", "ano", "mes"], as_index=False).valor.sum()
        fechados[k] = meses_fechados(mm_k, pm("cota_parlamentar"), pm("outros_gastos_mandato") if k == "s" else pm("_nenhuma_"),
                                     dia_da_leitura(meta, "camara" if k == "d" else "senado", hoje))
        log(f"Site: último mês fechado ({'Câmara' if k == 'd' else 'Senado'}): " +
            ", ".join(f"{n} {v % 100:02d}/{v // 100}" if v else f"{n} —" for n, v in
                      (("salário", fechados[k]["g"]), ("gastos", fechados[k]["c"]), ("equipe", fechados[k]["e"]))))
    primeiro_em_curso = min([v for f in fechados.values() for v in f.values() if v] or [999999])
    lc = lanc[lanc.mes.notna() & (lanc.ano * 100 + lanc.mes > primeiro_em_curso)]
    cats_em_curso = {}
    for (pid_, a_, m_, g_, cat_), v in lc.groupby(["id_politico", "ano", "mes", "grupo", "categoria"]).valor.sum().items():
        cats_em_curso.setdefault((pid_, int(a_), int(m_), g_), {})[cat_] = float(v)
    aj = ajudas_de_custo(lanc)
    cats_idx = set(cats.index.droplevel(2))
    anos = sorted(int(a) for a in lanc["ano"].unique())
    por_pol = {pid: mm for pid, mm in mensal.groupby("id_politico")}
    saida = []
    for p in politicos + juntos:
        pid = p["id"]
        mm = por_pol.get(pid, mensal.iloc[0:0])
        exe = p["casa"] == "executivo"
        forcar = no_cargo.get(pid) if p["casa"] == "junto" else None  # meses como ministro contam para a média dos gastos
        # os meses fechados da Casa (o "tudo junto", os da Casa do deputado ou senador); governo federal, sem corte
        fechado = fechados.get(casa_de.get(p["par"]["id"]) if p["casa"] == "junto" else casa_de.get(pid))
        per = {}
        for ano in anos:
            b = bloco(pid, mm[mm.ano == ano], [ano], exe, forcar, fechado)
            if b["m"] or b["g"] or b["c"] or b["e"]:
                per[str(ano)] = b
        per["leg"] = bloco(pid, mm, anos, exe, forcar, fechado)
        serie = [[int(r.ano) * 100 + int(r.mes), _r(r.ganha), _r(r.custa), _r(r.equipe), int(r.pessoas), _r(r.rateado)]
                 for r in mm.sort_values(["ano", "mes"]).itertuples()]

        dt = {}
        if pid in det_ids:
            def por_categoria(serie):
                saida = {}
                for cat, g in serie.groupby(level=0):
                    g = g.droplevel(0).sort_values(ascending=False)
                    itens = [[idx_tipo[t], _r(v)] for t, v in g.head(8).items() if abs(v) >= 1]
                    if itens:
                        saida[cat] = itens
                return saida
            por_ano = det_ano.loc[pid]
            for ano in anos:
                if ano in por_ano.index.get_level_values(0):
                    dt[str(ano)] = por_categoria(por_ano.loc[ano])
            dt["leg"] = por_categoria(det_leg.loc[pid])
        nv = {}
        if (exe or p["casa"] == "junto") and viagens is not None:
            v = viagens[(viagens.id_portal == int(pid.split("-")[1]))]
            v = v[(v.ano * 100 + v.mes).isin(no_cargo.get(pid, set()))]
            nv = {str(a): int(n) for a, n in v.groupby("ano")["viagens"].sum().items()}
            if nv:
                nv["leg"] = sum(nv.values())
        vsr = executivo.viagens_sem_registro(pid.split("-")[1], no_cargo.get(pid, set())) if (exe or p["casa"] == "junto") else []

        if p["casa"] == "junto":
            saida.append(_item_junto(p, per, serie, dt, nv, mm))
            if vsr:
                saida[-1]["vsr"] = vsr
            if aj.get(pid):
                saida[-1]["aj"] = aj[pid]
            continue
        item = {"id": pid, "k": {"camara": "d", "senado": "s", "executivo": "e"}[p["casa"]], "n": p["nome"], "nc": p.get("nome_civil"),
                "g": p["cargo"], "pt": p.get("partido"), "uf": p.get("uf"),
                "f": f"fotos/{pid}.webp" if (FOTOS / f"{pid}.webp").exists() else p.get("foto"),
                "x": 1 if p.get("em_exercicio") else 0, "o": p.get("pagina_oficial"),
                "per": per, "t": serie, "dt": dt}
        if nv:
            item["nv"] = nv
        if vsr:
            item["vsr"] = vsr
        if exe:
            item["tp"] = {"presidente": "pr", "vice": "vp"}.get(p.get("tipo"), "mi")
            credito = creditos.get(pid)
            if credito and item["f"] and item["f"].startswith("fotos/"):
                item["fc"] = {"a": credito.get("autor"), "l": credito.get("licenca"), "u": credito.get("pagina"), **({"r": 1} if credito.get("cortada") else {})}
            if p.get("quarentena"):
                item["q"] = [p["quarentena"]["meses"], _r(p["quarentena"]["total"])]
        if p.get("relacionado"):
            item["rel"] = p["relacionado"]
        if pid in junto_de:
            item["j"] = junto_de[pid]
        if aj.get(pid):
            item["aj"] = aj[pid]
        if p["casa"] == "camara" and p.get("imovel_funcional_dias"):
            item["im"] = p["imovel_funcional_dias"]
        if p["casa"] == "senado" and p.get("imovel_funcional"):
            item["im"] = p["imovel_funcional"]
        saida.append(item)

    limites = pd.read_csv(RAIZ / "dados" / "referencia" / "limites_cota_camara.csv").set_index("uf")["limite_mensal"].to_dict()
    dados = {
        "meta": {
            "gerado_em": meta["gerado_em"],
            "atualizado": datetime.fromisoformat(meta["gerado_em"]).strftime("%d/%m/%Y"),
            "anos": anos_do_site(anos),
            # a legislatura dos dados de cada casa (d: Câmara, s: Senado): a da base anterior quando a parte veio de lá
            "legislatura": {k: ((meta.get("base_anterior") or {}).get(casa) or {}).get("legislatura") or meta["legislatura"]
                            for k, casa in (("d", "camara"), ("s", "senado"))},
            "ultimo_mes": int(lanc[lanc.mes.notna()].eval("ano*100+mes").max()),
            "ultimo_mes_executivo": max((p.get("ultimo_mes_publicado") or 0) for p in politicos),
            # o último mês fechado de cada parte (g: salário, c: gastos do mandato, e: equipe) na Câmara (d) e no Senado (s):
            # os meses seguintes ainda recebem lançamentos e ficam fora da média por mês (mgf, mcf, mef e gfv, cfv, efv em
            # cada período)
            "media_ate": {k: {n: v for n, v in f.items() if v} for k, f in fechados.items()},
            # o último mês da conta da % do limite da cota da Câmara (só anos fechados), a mesma conta do balanço
            "limite_ate": limite_da_cota(lanc, fechados),
            "salario_minimo": {str(k): v for k, v in meta["salario_minimo"].items()},
            "renda": _renda(),
            "categorias": meta["categorias"],
            "rateio": meta["rateio"],
            "tipos": tipos,
            "limites_cota_camara": limites,
            "pendencias": meta["pendencias"],
            "fontes": meta["fontes"],
        },
        "p": saida,
    }
    if gravar_json(SAIDA, dados, grupo="k"):  # um tipo de político que sumiu ou perdeu muita gente: fica o anterior
        log(f"Site: {SAIDA.relative_to(RAIZ)} ({SAIDA.stat().st_size / 1e6:.1f} MB, {len(saida)} políticos)")
    _municipios()
    enderecos.executar()  # o endereço de cada página (contasdopoder.com/nome), depois de todos os arquivos prontos
    # balanço do mandato de deputados e senadores (site/dados/balanco.json e .csv), com os mesmos lançamentos dos perfis;
    # se falhar, fica o arquivo anterior e a etapa segue
    try:
        balanco.executar(lanc, politicos, meta, fechados=fechados)
    except Exception as e:  # noqa: BLE001
        log(f"Balanço: falhou ({type(e).__name__}: {e}); fica o arquivo anterior")


def limite_da_cota(lanc, fechados):
    """meta.limite_ate do dados.json: a mesma função e a mesma entrada do meta.limite_ate do balanco.json (os meses da média da
    cota da Câmara, `balanco.meses_da_media`, com os lançamentos e os meses fechados que vão para `balanco.executar`). Sem
    corte dos fechados, os dois dizem o último dezembro dos meses publicados, nunca um None e o outro um mês."""
    return balanco.limite_da_cota(balanco.meses_da_media(lanc, fechados, avisar=False)[4])


def _renda():
    """Distribuição da renda do trabalho no Brasil (PNAD Contínua), para o "ganha mais que X% dos brasileiros que
    trabalham" (coleta/renda.py). None se ainda não foi calculada."""
    a = RAIZ / "dados" / "referencia" / "renda_trabalho.json"
    if not a.exists():
        return None
    d = json.loads(a.read_text(encoding="utf-8"))
    return {k: d[k] for k in ("fonte", "url", "trimestres", "pessoas", "mediana_sm", "p99_sm", "grade")}


# ---------------------------------------------------------------- câmaras municipais
SUBSIDIO_DEPUTADO_FEDERAL = 46366.19  # o deputado estadual ganha no máximo 75% disso (Constituição, art. 27)
# teto do salário do vereador (Constituição, art. 29, VI): % do salário do deputado estadual, pela população
FAIXAS_TETO = [(10_000, 0.20), (50_000, 0.30), (100_000, 0.40), (300_000, 0.50), (500_000, 0.60), (float("inf"), 0.75)]


def _municipios():
    """site/dados/municipios.json (todas as cidades) e site/dados/vereadores/UF.json (nomes, lidos sob demanda).
    municipios.json -> m: [[cod_ibge, nome, uf, populacao, capital, vereadores, custo_anual, ano_do_custo, salario_medio], ...]
    (salario_medio: salário médio mensal dos trabalhadores formais da cidade, em reais, do ano meta.salario_medio_ano)"""
    pasta = RAIZ / "dados" / "municipios"
    if not (pasta / "municipios.csv").exists():
        return
    mu = pd.read_csv(pasta / "municipios.csv")
    mu = mu[mu.uf != "DF"]  # Brasília não tem câmara municipal
    custo = pd.read_csv(pasta / "camaras_custo.csv") if (pasta / "camaras_custo.csv").exists() else pd.DataFrame(columns=["cod_ibge", "ano", "legislativa", "controle_externo"])
    custo = custo[custo.legislativa.notna()].copy()
    custo["custo"] = custo.legislativa - custo.controle_externo.fillna(0)
    custo = custo[custo.custo > 0].sort_values("ano").groupby("cod_ibge").tail(1).set_index("cod_ibge")
    ver = pd.read_csv(pasta / "vereadores.csv") if (pasta / "vereadores.csv").exists() else None
    n_ver = ver.groupby("cod_ibge").size() if ver is not None else pd.Series(dtype=int)
    sm = pd.read_csv(pasta / "salario_medio.csv") if (pasta / "salario_medio.csv").exists() else pd.DataFrame(columns=["cod_ibge", "ano", "salario_medio_reais"])
    sal = dict(zip(sm.cod_ibge, sm.salario_medio_reais))
    sm_ano = int(sm.ano.max()) if len(sm) else None
    linhas = []
    for r in mu.itertuples():
        c = custo.loc[r.cod_ibge] if r.cod_ibge in custo.index else None
        # vereadores: null quando o arquivo do TSE não traz os eleitos da cidade (em 12/2026, 23 cidades com a situação
        # "#NULO" para todos os candidatos a vereador, como Ananindeua e Jataí): ausência não é zero
        linhas.append([int(r.cod_ibge), r.nome, r.uf, int(r.populacao or 0), int(r.capital),
                       int(n_ver[r.cod_ibge]) if r.cod_ibge in n_ver.index else None,
                       _r(c.custo) if c is not None else None, int(c.ano) if c is not None else None,
                       round(float(sal[r.cod_ibge]), 2) if r.cod_ibge in sal and pd.notna(sal[r.cod_ibge]) else None])
    saida = RAIZ / "site" / "dados" / "municipios.json"
    gravar_json(saida, {
        "meta": {"teto_deputado_estadual": round(SUBSIDIO_DEPUTADO_FEDERAL * 0.75, 2), "faixas_teto": [[f if f != float("inf") else None, pct] for f, pct in FAIXAS_TETO],
                 "fonte_custo": "Tesouro Nacional (Siconfi), Declaração de Contas Anuais, função Legislativa, despesas liquidadas",
                 "fonte_vereadores": "TSE, eleitos em 2024",
                 "salario_medio_ano": sm_ano,
                 "fonte_salario_medio": "IBGE, Cadastro Central de Empresas (CEMPRE): salário médio mensal do pessoal assalariado "
                                        "das empresas e outras organizações formais da cidade (inclui órgãos públicos), em reais do ano",
                 "link_salario_medio": "https://sidra.ibge.gov.br/tabela/9509"},
        "m": linhas})
    if ver is not None:
        pasta_v = RAIZ / "site" / "dados" / "vereadores"
        pasta_v.mkdir(parents=True, exist_ok=True)
        uf_de = dict(zip(mu.cod_ibge, mu.uf))
        ver["uf"] = ver.cod_ibge.map(uf_de)
        for uf, g in ver[ver.uf.notna()].groupby("uf"):
            por = {str(c): [[n.title(), pt, gn] for n, pt, gn in zip(gg.nome_urna, gg.partido, gg.genero)] for c, gg in g.groupby("cod_ibge")}
            gravar_json(pasta_v / f"{uf}.json", por)
    log(f"Site: câmaras municipais — {len(linhas)} cidades, {saida.stat().st_size / 1e3:.0f} KB")
