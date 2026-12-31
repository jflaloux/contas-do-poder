"""Junta Câmara e Senado numa base única.

Saídas em dados/processados/:
- politicos.json    — quem é quem (um registro por político)
- lancamentos.csv.gz — uma linha por político · ano · mês · grupo · categoria · descrição · valor · rateado
- equipe.csv        — quantas pessoas trabalharam no gabinete em cada mês
- resumo.json       — totais prontos para o site (por político, por ano e na legislatura)
- metadados.json    — data da coleta, fontes, regras e pendências conhecidas

Grupos:
- "ganha": o que vai para o bolso do parlamentar (salário, 13º, auxílios, ajuda de custo)
- "custa": despesas dele pagas com dinheiro público (cota: passagens, combustível, alimentação,
           escritório, divulgação...; diárias; outros gastos do mandato)
  -> "ganha" + "custa" = o custo do parlamentar
- "equipe": salários das pessoas que trabalham no gabinete (dinheiro que vai para outras pessoas)

Tudo por mês: alguns valores só são informados por ano (auxílio-moradia da Câmara; passagens, correios e
outros gastos do Senado). Dividimos o total do ano igualmente pelos meses em que o parlamentar recebeu
salário naquele ano. É uma aproximação: essas linhas ficam com rateado=True e a descrição diz o total do ano.
"""
import re
import traceback
from datetime import datetime

import numpy as np
import pandas as pd

from .config import ANO_ABERTO, BRUTOS, CACHE, INICIO_LEGISLATURA, LEGISLATURA, PROCESSADOS, RAIZ, REFERENCIA, ULTIMO_MES
from .util import gravar_csv, gravar_json, hoje_brasil, ler_json, log, normalizar_nome

# Salário mínimo de cada ano, pelo ato oficial (2023: o valor desde maio; de janeiro a abril foi R$ 1.302,00). Ano sem o
# decreto publicado fica de fora: a conta em salários mínimos desse ano sai vazia (None) e o site mostra só o valor em reais.
# O de cada ano sai no DOU no fim de dezembro do ano anterior: quando sair, o valor aqui e o link em SALARIO_MINIMO_FONTES.
SALARIO_MINIMO = {2023: 1320.00, 2024: 1412.00, 2025: 1518.00, 2026: 1621.00, 2027: 1743.00}
SALARIO_MINIMO_FONTES = {
    2023: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14663.htm",  # Lei nº 14.663/2023
    2024: "https://www2.camara.leg.br/legin/fed/decret/2023/decreto-11864-27-dezembro-2023-795185-publicacaooriginal-170676-pe.html",
    2025: "https://www2.camara.leg.br/legin/fed/decret/2024/decreto-12342-30-dezembro-2024-796842-publicacaooriginal-173987-pe.html",
    2026: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/decreto/d12797.htm",  # Decreto nº 12.797/2025
    2027: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/decreto/d13219.htm",  # Decreto nº 13.219/2026 (DOU de 23/12/2026, extra)
}

CATEGORIAS = {
    # grupo "ganha"
    "salario": ("ganha", "Salário (subsídio bruto)"),
    "decimo_terceiro": ("ganha", "13º salário"),
    "auxilio_moradia": ("ganha", "Auxílio-moradia"),
    "auxilios": ("ganha", "Auxílios (inclui auxílio-moradia)"),
    "ajuda_de_custo": ("ganha", "Ajuda de custo e outras verbas indenizatórias"),
    "outros_rendimentos": ("ganha", "Outros pagamentos"),
    "jetons": ("ganha", "Jetons (conselhos de estatais e outros)"),
    # grupo "custa" (despesas do próprio parlamentar)
    "cota_parlamentar": ("custa", "Cota parlamentar"),
    "diarias": ("custa", "Diárias de viagens oficiais"),
    "outros_gastos_mandato": ("custa", "Outros gastos do mandato"),
    "viagens_oficiais": ("custa", "Viagens oficiais (diárias e passagens)"),
    # grupo "equipe" (vai para outras pessoas)
    "assessores_gabinete": ("equipe", "Equipe do gabinete"),
}


def _na_legislatura(df):
    inicio = INICIO_LEGISLATURA[0] * 100 + INICIO_LEGISLATURA[1]
    return df[(df["ano"] * 100 + df["mes"].fillna(12)) >= inicio]


def _linha(id_, ano, mes, categoria, descricao, valor, fonte):
    grupo, _ = CATEGORIAS[categoria]
    return {"id_politico": id_, "ano": int(ano), "mes": (int(mes) if pd.notna(mes) else None),
            "grupo": grupo, "categoria": categoria, "descricao": descricao,
            "valor": round(float(valor), 2), "fonte": fonte, "rateado": False}


def _ratear_anuais(L):
    """Transforma cada valor anual (mes=None) em valores mensais.

    O total do ano é dividido igualmente pelos meses em que o parlamentar recebeu salário naquele ano;
    se não houver nenhum, pelos meses com algum valor; em último caso, pelos meses do ano dentro da
    legislatura. Os centavos que sobram vão para o último mês, para o total do ano continuar exato.
    """
    inicio = INICIO_LEGISLATURA[0] * 100 + INICIO_LEGISLATURA[1]
    fim = ULTIMO_MES[0] * 100 + ULTIMO_MES[1]
    com_salario, com_algo = {}, {}
    for l in L:
        if l["mes"] is None:
            continue
        chave = (l["id_politico"], l["ano"])
        com_algo.setdefault(chave, set()).add(l["mes"])
        if l["categoria"] == "salario" and l["valor"] > 0:
            com_salario.setdefault(chave, set()).add(l["mes"])
    saida, sem_mes = [], 0
    for l in L:
        if l["mes"] is not None:
            saida.append(l)
            continue
        chave = (l["id_politico"], l["ano"])
        meses = sorted(com_salario.get(chave) or com_algo.get(chave) or ())
        if not meses:
            sem_mes += 1
            meses = [m for m in range(1, 13) if inicio <= l["ano"] * 100 + m <= fim]
        n = len(meses)
        parte = round(l["valor"] / n, 2)
        total = f"{l['valor']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        descricao = f"{l['descricao']} (R$ {total} no ano, dividido por {n} {'mês' if n == 1 else 'meses'})"
        for i, m in enumerate(meses):
            v = parte if i < n - 1 else round(l["valor"] - parte * (n - 1), 2)
            saida.append(dict(l, mes=m, valor=v, rateado=True, descricao=descricao))
    if sem_mes:
        log(f"  {sem_mes} valores anuais sem nenhum mês de referência: divididos pelos meses do ano")
    return saida


# ---------------------------------------------------------------- Câmara
LACUNA_DESDE = 202508  # a partir daqui as passagens da cota (SIGEPA) não estão mais nos dados abertos da Câmara, só no site
DETALHE_DESDE = None  # primeiro mês (AAAAMM) com o contracheque detalhado de todos os deputados lido


TOLERANCIA_SINAL = 0.05  # o total sem sinal e a soma negativa dos arquivos: até 5% de diferença (nota lançada entre as leituras)


def total_do_site(total_site, soma_csv):
    """O total do mês no site oficial, com o sinal. A consulta mensal (a nova, desde 11/2026) mostra sem o sinal o mês em que
    os créditos passam dos gastos: conferido em 30/12/2026, Euclydes Pettersen, jun/2025, o mês aparece como 1.413,02 e o
    detalhe do mesmo mês, com a única linha, como -1.413,02 (nenhum dos 12.098 totais lidos em 11/12/2026 era negativo).
    Quando a soma dos arquivos é negativa e o total do site é o valor dela sem o sinal (até R$ 1 ou TOLERANCIA_SINAL de
    diferença: uma nota lançada entre a leitura do arquivo e a do site), vale o total do site com o sinal de menos (até
    12/2026, a diferença virava gasto: 23 meses de 2025 e 2026 apareciam com o crédito somado como gasto). Diferença maior
    (o mês da lacuna, em que o arquivo não tem as passagens que o site soma): fica o total do site."""
    if soma_csv <= -1 and total_site > 0 and abs(total_site + soma_csv) <= max(1, TOLERANCIA_SINAL * total_site):
        return -total_site
    return total_site


_COTA_SITE_VELHO = {}  # ano -> deputados cujo total do site, mais velho que o arquivo anual, ficou de fora (metadados.json)


def completar_cota_com_site(cota, site, pid, arquivos=None):
    """Lacuna dos dados abertos (desde ago/2025): [(id_deputado, ano, mes, descrição, valor)] que completam a cota com a
    diferença para o total mensal do site oficial. cota = camara_cota.csv, site = camara_cota_site.csv, pid = os deputados.
    Nos arquivos baixados em 29/12/2026, as passagens do SIGEPA voltaram: a diferença é calculada com elas, e nada se soma
    duas vezes (o complemento é só o que falta para o total do site).
    arquivos = {ano: hora em que o arquivo anual foi baixado} (camara_cota_arquivos.json): o complemento só sai do total do
    site lido depois do arquivo daquele ano (coluna lido_em). O total mais velho desfaria o que entrou no arquivo depois dele
    (em 12/2026, os totais de 2025 eram de 12/12 e o arquivo, de 29/12): sem a hora dos dois, o mês fica sem complemento, com
    aviso. A coleta relê o total mais velho que o arquivo (camara._cota_site_ano). arquivos=None: sem essa conferência
    (só nos testes antigos)."""
    saida = []
    _COTA_SITE_VELHO.clear()
    soma_csv = cota.groupby(["id_deputado", "ano", "mes"])["valor"].sum()
    # A complementação do auxílio-moradia vem negativa nos arquivos, mas é um gasto da cota: nós viramos o sinal em
    # camara_cota.csv, e a consulta do site (a nova, desde 11/2026) também a soma positiva no total do mês. Até 11/2026 a
    # consulta antiga a contava negativa, e aqui se somava de volta 2 vezes o valor dela; com a nova, a conta é direta
    # (coleta/camara.py, cota_site_v2).
    # Só se desconta o que o site tem a menos (créditos e estornos) de quem tem o total mensal do site igual ao dos arquivos
    # nos meses anteriores à lacuna (jan a jul/2025): para alguns deputados a consulta mensal do site deixa de fora um tipo de
    # despesa que está nos arquivos e na página do deputado (diferença fixa todo mês), e aí o total do site não serve de piso.
    confiavel = {}
    for r in site.itertuples():
        if r.id_deputado in pid and not pd.isna(r.total_site) and 202501 <= r.ano * 100 + r.mes < LACUNA_DESDE:
            chave = (r.id_deputado, r.ano, r.mes)
            ok = abs(total_do_site(r.total_site, soma_csv.get(chave, 0.0)) - soma_csv.get(chave, 0.0)) < 1
            confiavel[r.id_deputado] = confiavel.get(r.id_deputado, True) and ok
    if arquivos is not None:
        lido = site["lido_em"] if "lido_em" in site else pd.Series(None, index=site.index, dtype=object)
        desde = site["ano"].map(lambda a: arquivos.get(str(int(a))))
        novo = pd.Series([isinstance(x, str) and isinstance(d, str) and x >= d for x, d in zip(lido, desde)], index=site.index)
        velhos = site[~novo & site["id_deputado"].isin(list(pid))]
        for ano, g in velhos.groupby("ano"):
            _COTA_SITE_VELHO[str(int(ano))] = int(g["id_deputado"].nunique())
        if _COTA_SITE_VELHO:
            log("  Câmara: total mensal do site mais velho que o arquivo anual (ou sem a hora da leitura), sem complemento: "
                + ", ".join(f"{a}, {n} deputados" for a, n in sorted(_COTA_SITE_VELHO.items())))
        site = site[novo]
    for r in site.itertuples():
        if r.id_deputado not in pid or pd.isna(r.total_site):
            continue
        chave = (r.id_deputado, r.ano, r.mes)
        dif = round(total_do_site(r.total_site, soma_csv.get(chave, 0.0)) - soma_csv.get(chave, 0.0), 2)
        if dif >= 1:
            saida.append((r.id_deputado, r.ano, r.mes,
                          "Passagens aéreas e outros itens sem detalhe nos dados abertos (diferença para o site oficial)", dif))
        elif dif <= -1 and r.ano * 100 + r.mes >= LACUNA_DESDE and confiavel.get(r.id_deputado, False):
            # a partir de ago/2025 as passagens compradas pelo sistema da Câmara (SIGEPA) só aparecem no site, e isso inclui
            # os créditos e estornos delas: o total do site fica abaixo da soma dos arquivos
            saida.append((r.id_deputado, r.ano, r.mes,
                          "Créditos e estornos de passagens aéreas, só no site oficial (diferença para o site oficial)", dif))
    return saida


# Trava da cota (12/2026): nos arquivos anuais baixados em 29/12/2026, o sinal do valor líquido mudou em todos os anos, e a
# leitura antiga somou os reembolsos como negativos; a conferência deu 28 alertas e a rodada inteira não salvou. Agora, se a
# soma da cota de um ano nos arquivos foge do oficial de um jeito que só um erro de leitura explica, a parte da Câmara fica como
# na base anterior (parte(), com o motivo na situação) e o resto da rodada segue. Oficial: o total mensal do site nos mesmos
# deputados e meses (2025 em diante); nos anos sem ele, a soma dos arquivos na base anterior (os anos fechados quase não
# mudam). A trava só pega o erro grosseiro: a diferença pequena continua para a conferência, que a conta como alerta.
COTA_RAZAO_SITE = (0.5, 1.5)  # soma dos arquivos ÷ total do site nos mesmos meses (o total pode ser de uma leitura anterior)
COTA_VARIACAO_ANTERIOR = 0.02  # ano sem o total do site: a soma dos arquivos pode mudar até 2% da soma na base anterior
COTA_MINIMO = 1e6  # ano com menos que isto (o que começa, sem total do site): não se compara


class CotaForaDoOficial(RuntimeError):
    """A soma da cota nos arquivos anuais foge do oficial (conferir_soma_da_cota)."""


def _mi(v):
    return f"R$ {v / 1e6:,.1f} mi".replace(",", "X").replace(".", ",").replace("X", ".")


def conferir_soma_da_cota(cota, site, anterior=None, ano_aberto=ANO_ABERTO):
    """CotaForaDoOficial se a soma da cota de um ano nos arquivos (camara_cota.csv) foge do oficial: do total mensal do site
    (camara_cota_site.csv) nos mesmos deputados e meses, fora de COTA_RAZAO_SITE; nos anos sem o total do site, da soma dos
    arquivos na base anterior (`anterior`, {ano: soma}), em mais de COTA_VARIACAO_ANTERIOR. O ano que ainda recebe notas (o
    corrente e, em janeiro, também o que acabou: ano_aberto) cresce de uma semana para a outra: nele, só a queda conta."""
    problemas, com_site = [], set()
    if len(site) and len(cota):
        soma = cota.groupby(["id_deputado", "ano", "mes"])["valor"].sum().rename("arquivos").reset_index()
        juntos = site.dropna(subset=["total_site"]).merge(soma, on=["id_deputado", "ano", "mes"], how="inner")
        for ano, g in juntos.groupby("ano"):
            oficial, nossa = float(g["total_site"].sum()), float(g["arquivos"].sum())
            if oficial < COTA_MINIMO:
                continue
            com_site.add(int(ano))
            if not COTA_RAZAO_SITE[0] <= nossa / oficial <= COTA_RAZAO_SITE[1]:
                problemas.append(f"{int(ano)}: {_mi(nossa)} nos arquivos × {_mi(oficial)} no total do site, nos mesmos meses")
    for ano, ant in sorted((anterior or {}).items()):
        if int(ano) in com_site or abs(ant) < COTA_MINIMO:
            continue
        nossa = float(cota.loc[cota["ano"] == int(ano), "valor"].sum()) if len(cota) else 0.0
        cresceu = int(ano) >= ano_aberto and ant > 0 and nossa > ant
        if abs(nossa - ant) > COTA_VARIACAO_ANTERIOR * abs(ant) and not cresceu:
            problemas.append(f"{int(ano)}: {_mi(nossa)} nos arquivos × {_mi(ant)} na base anterior")
    if problemas:
        raise CotaForaDoOficial("a soma da cota não bate com o oficial (" + "; ".join(problemas) + ")")


def _cota_anterior():
    """{ano: soma da cota da Câmara nos arquivos} na base anterior (sem o complemento pelo site). {} sem base."""
    arq = PROCESSADOS / "lancamentos.csv.gz"
    if not arq.exists():
        return {}
    lanc = pd.read_csv(arq, usecols=["id_politico", "ano", "categoria", "descricao", "valor"])
    c = lanc[lanc["id_politico"].str.startswith("dep-") & (lanc["categoria"] == "cota_parlamentar")
             & ~lanc["descricao"].str.contains("diferença para o site oficial", na=False, regex=False)]
    return {int(a): float(v) for a, v in c.groupby("ano")["valor"].sum().items()}


# Os arquivos brutos de cada parte (o robô da Câmara grava camara_cota_site.csv por último: sem ele, a coleta não terminou)
BRUTOS_CAMARA = ("camara_deputados.json", "camara_remuneracao.csv", "camara_verba_gabinete.csv", "camara_cota.csv",
                 "camara_cota_site.csv", "camara_moradia.csv", "camara_pessoal.csv")
BRUTOS_SENADO = ("senado_folha.csv", "senado_ceaps.csv", "senado_outros_gastos.csv", "senado_assessores_gabinete.csv",
                 "senado_beneficios.csv")
BRUTOS_EXECUTIVO = ("executivo_pessoas.json", "executivo_cargos.csv", "executivo_remuneracao.csv", "executivo_jetons.csv",
                    "executivo_viagens.csv")
BRUTOS_DA_PARTE = {"camara": BRUTOS_CAMARA, "senado": BRUTOS_SENADO, "executivo": BRUTOS_EXECUTIVO}


# Os brutos de uma parte precisam ser da mesma leitura, e não mais velhos que a parte que a base já tem. dados/brutos fica no
# computador (não vai para o Git): no Mac, em 12/2026, havia brutos da Câmara de 30/09 e de 11/12 e os do governo federal de
# 29/09; uma coleta que cai no meio (o plano B do README, a Câmara lida do Mac) deixaria a base com a remuneração nova e a
# verba e a equipe de setembro, sem a marca de base anterior. Agora a parte fica como na base anterior, com o motivo.
MESMA_LEITURA_HORAS = 36  # a lista de deputados fica 1 dia no cache (camara.deputados): uma leitura cabe nisto
OPCIONAIS = {"camara": ("camara_remuneracao_detalhe.csv", "camara_cota_arquivos.json")}  # conferidos quando existem


class BrutosDeOutraLeitura(RuntimeError):
    """Os brutos de uma parte não são da mesma leitura, ou são mais velhos que a parte que a base anterior já tem."""


def _quando(t):
    return datetime.fromtimestamp(t).strftime("%d/%m/%Y %H:%M")


def conferir_leitura(casa, nomes, base_de=None):
    """BrutosDeOutraLeitura se os brutos da parte (`nomes`, mais os OPCIONAIS que existirem) foram gravados com mais de
    MESMA_LEITURA_HORAS de distância entre o mais velho e o mais novo, ou se o mais velho é anterior (com 1 dia de folga: a
    base do GitHub tem a hora em UTC, sem fuso) à data da parte na base anterior (`base_de`, ISO). O que falta, _exigir diz."""
    datas = {n: (BRUTOS / n).stat().st_mtime for n in (*nomes, *OPCIONAIS.get(casa, ())) if (BRUTOS / n).exists()}
    if not datas:
        return
    velho, novo = min(datas, key=datas.get), max(datas, key=datas.get)
    if datas[novo] - datas[velho] > MESMA_LEITURA_HORAS * 3600:
        raise BrutosDeOutraLeitura(f"os arquivos brutos não são da mesma leitura ({velho} de {_quando(datas[velho])}, {novo} de "
                                   f"{_quando(datas[novo])}): a coleta desta parte não terminou")
    try:
        base = datetime.fromisoformat(base_de).timestamp() if base_de else None
    except ValueError:
        base = None
    if base and datas[velho] < base - 86400:
        raise BrutosDeOutraLeitura(f"os arquivos brutos são de {_quando(datas[velho])}, mais velhos que a parte da base anterior "
                                   f"({_quando(base)}): a coleta desta parte não rodou")


def _exigir(nomes, *extras):
    """FileNotFoundError com todos os arquivos que faltam (a coleta daquela parte falhou ou não rodou)."""
    faltam = [a.name for a in [*(BRUTOS / n for n in nomes), *extras] if not a.exists()]
    if faltam:
        raise FileNotFoundError(f"faltam {', '.join(faltam)} em dados/ (a coleta desta parte falhou ou não rodou)")


def _camara():
    _exigir(BRUTOS_CAMARA)
    # a trava da cota vem antes de tudo: com a soma fora do oficial, a parte fica como na base anterior (parte())
    conferir_soma_da_cota(pd.read_csv(BRUTOS / "camara_cota.csv"), pd.read_csv(BRUTOS / "camara_cota_site.csv"), _cota_anterior())
    deps = ler_json(BRUTOS / "camara_deputados.json")
    pid = {d["id"]: f"dep-{d['id']}" for d in deps}
    L = []

    rem = _na_legislatura(pd.read_csv(BRUTOS / "camara_remuneracao.csv"))
    calc = rem["calculado"] if "calculado" in rem else pd.Series(False, index=rem.index)
    for r, c in zip(rem.itertuples(), calc):
        if r.id_deputado in pid and r.valor:
            if c is True or str(c) == "True":  # depois de set/2026: o subsídio da lei, nos meses em exercício
                L.append(_linha(pid[r.id_deputado], r.ano, r.mes, "salario", "Salário mensal bruto (subsídio fixado em lei)",
                                r.valor, "camara_subsidio_lei"))
            else:
                L.append(_linha(pid[r.id_deputado], r.ano, r.mes, "salario", "Salário mensal bruto", r.valor,
                                "camara_remuneracao"))

    # contracheque detalhado de cada mês: o que vem além do salário da folha normal (que já entrou acima)
    arq_det = BRUTOS / "camara_remuneracao_detalhe.csv"
    det = _na_legislatura(pd.read_csv(arq_det)) if arq_det.exists() else pd.DataFrame(columns=["id_deputado", "ano", "mes"])
    sal_normal = rem.groupby(["id_deputado", "ano", "mes"]).valor.sum().to_dict()  # o que a página de resumo mostra
    # Os contracheques são lidos do mais recente para o mais antigo, aos poucos: só entram os meses em que todos (ou
    # quase todos) os deputados com salário já têm o contracheque lido, para a comparação entre eles ser justa.
    global DETALHE_DESDE
    pagos = rem[~rem.get("calculado", pd.Series(False, index=rem.index)).astype(bool) & (rem.valor.fillna(0) != 0)]
    com_sal = pagos.groupby(pagos.ano * 100 + pagos.mes).id_deputado.agg(set).to_dict()
    com_det = det.groupby(det.ano * 100 + det.mes).id_deputado.agg(set).to_dict() if len(det) else {}
    DETALHE_DESDE = None
    for am in sorted(com_sal, reverse=True):
        falta = com_sal[am] - com_det.get(am, set())
        if len(falta) > max(2, 0.01 * len(com_sal[am])):
            break
        DETALHE_DESDE = am
    det = det[(det.ano * 100 + det.mes) >= (DETALHE_DESDE or 999999)]
    for r in det.itertuples():
        if r.id_deputado not in pid:
            continue
        i = pid[r.id_deputado]
        if r.natalina:
            L.append(_linha(i, r.ano, r.mes, "decimo_terceiro", "13º salário (gratificação natalina)", r.natalina, "camara_detalhe"))
        if r.indenizatorias:
            L.append(_linha(i, r.ano, r.mes, "ajuda_de_custo", "Ajuda de custo e outras verbas indenizatórias", r.indenizatorias, "camara_detalhe"))
        if r.diarias:
            L.append(_linha(i, r.ano, r.mes, "diarias", "Diárias de viagens oficiais", r.diarias, "camara_detalhe"))
        # férias, vantagens pessoais, função, abono e acertos do mês (que podem ser negativos: faltas, devoluções),
        # menos o abate-teto (o redutor vem negativo). Os auxílios da folha não entram: são o auxílio-moradia, que já
        # vem da página de moradia.
        outros = sum(getattr(r, c) or 0 for c in ("ferias", "vantagens_pessoais", "funcao", "abono", "eventuais", "redutor"))
        # subsídio pago em outra folha do mês (complementar, acertos de meses anteriores): o resumo só mostra a normal
        outros += (r.fixa or 0) - sal_normal.get((r.id_deputado, r.ano, r.mes), 0)
        if outros > 0.004:
            L.append(_linha(i, r.ano, r.mes, "outros_rendimentos", "Férias, acertos e outros pagamentos da folha", outros, "camara_detalhe"))
        elif outros < -0.004:
            L.append(_linha(i, r.ano, r.mes, "salario", "Descontos na folha (faltas, acertos e abate-teto)", outros, "camara_detalhe"))

    verba = _na_legislatura(pd.read_csv(BRUTOS / "camara_verba_gabinete.csv"))
    for r in verba.itertuples():
        if r.id_deputado in pid and r.gasto:
            L.append(_linha(pid[r.id_deputado], r.ano, r.mes, "assessores_gabinete",
                            "Verba de gabinete usada (salários de secretários parlamentares)", r.gasto,
                            "camara_verba_gabinete"))

    cota = pd.read_csv(BRUTOS / "camara_cota.csv")
    for r in cota.itertuples():
        if r.id_deputado in pid and r.valor:
            L.append(_linha(pid[r.id_deputado], r.ano, r.mes, "cota_parlamentar", r.tipo.strip().capitalize(), r.valor,
                            "camara_cota"))

    # Lacuna dos dados abertos (desde ago/2025): completa com a diferença para o total mensal do site oficial.
    arq_arquivos = BRUTOS / "camara_cota_arquivos.json"
    arquivos = ler_json(arq_arquivos) if arq_arquivos.exists() else {}  # sem a hora dos arquivos, nenhum total serve
    for id_dep, ano, mes, descricao, valor in completar_cota_com_site(cota, pd.read_csv(BRUTOS / "camara_cota_site.csv"), pid,
                                                                       arquivos):
        L.append(_linha(pid[id_dep], ano, mes, "cota_parlamentar", descricao, valor, "camara_cota"))

    mor = pd.read_csv(BRUTOS / "camara_moradia.csv")
    for r in mor.itertuples():
        if r.id_deputado in pid and r.auxilio_moradia:
            L.append(_linha(pid[r.id_deputado], r.ano, None, "auxilio_moradia", "Auxílio-moradia",
                            r.auxilio_moradia, "camara_moradia"))

    dias_imovel = {(pid[r.id_deputado], int(r.ano)): int(r.dias_imovel_funcional)
                   for r in mor.itertuples() if r.id_deputado in pid}

    politicos = []
    for d in deps:
        feminino = d.get("sexo") == "F"
        politicos.append({
            "id": pid[d["id"]], "casa": "camara",
            "cargo": "Deputada federal" if feminino else "Deputado federal",
            "nome": d["nome"], "nome_civil": d.get("nome_civil"), "sexo": d.get("sexo"),
            "partido": d.get("partido"), "uf": d.get("uf"), "foto": d.get("foto"),
            "em_exercicio": d["em_exercicio"], "pagina_oficial": d["pagina_oficial"],
            "data_nascimento": d.get("data_nascimento"),
            "naturalidade": ", ".join(x for x in (d.get("municipio_nascimento"), d.get("uf_nascimento")) if x) or None,
            "escolaridade": d.get("escolaridade"),
            "condicao_eleitoral": d.get("condicao_eleitoral"),
            "imovel_funcional_dias": {str(a): v for (p, a), v in dias_imovel.items() if p == pid[d["id"]] and v},
        })
    return politicos, L


# ---------------------------------------------------------------- Senado: a equipe dos meses fechados não muda na releitura
# O Senado só informa a lotação de hoje de cada comissionado, e a lista de 12/2026 já não traz a lotação de quem saiu. A folha
# de cada mês é ligada aos gabinetes uma vez só (coleta/senado.py, cache folha_v4, sem prazo para os meses fechados): no uso
# normal, o mês fechado nunca é relido, e qualquer diferença nele vem de uma releitura com a lista do dia (o cache que se
# perdeu; o GitHub apaga o que fica 7 dias sem uso), que perde quem saiu e põe quem mudou de gabinete na cadeira nova. Por
# isso, enquanto a regra da equipe for a mesma, todo mês fechado que está na base do último commit fica como nela (todas as
# linhas daquele mês, subindo ou caindo: sem contar duas vezes o assessor que mudou de cadeira); o mês fechado que não está nela
# entra pela releitura. As diferenças e os meses novos vão para metadados ("senado_equipe_segurada"), com aviso na situação e
# na conferência; a rodada segue.
REGRA_EQUIPE_SENADO = "folha_v4"  # quem mudar a regra da equipe muda isto no mesmo commit: aí a base anterior não segura nada
_EQUIPE_SENADO = {}               # a equipe da rodada (segurada), a mesma para _senado e _equipe


def _do_head(caminho):
    """O arquivo como está no último commit (bytes), ou None (sem git, sem commit ou sem o arquivo)."""
    import subprocess
    try:
        r = subprocess.run(["git", "show", f"HEAD:{caminho}"], cwd=RAIZ, capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 and r.stdout else None


def equipe_senado_do_head():
    """(a equipe do Senado na base do último commit: id_senador, ano, mes, valor, pessoas; a regra dela; o motivo, se não deu
    para ler)."""
    import gzip
    import io
    import json
    lanc, eq, meta = (_do_head(f"dados/processados/{a}") for a in ("lancamentos.csv.gz", "equipe.csv", "metadados.json"))
    if not lanc or not eq:
        return None, None, "git show HEAD não devolveu lancamentos.csv.gz e equipe.csv"
    try:
        l = pd.read_csv(io.BytesIO(gzip.decompress(lanc)), low_memory=False, usecols=["id_politico", "ano", "mes", "categoria", "valor"])
        e = pd.read_csv(io.BytesIO(eq))
        regra = json.loads(meta).get("senado_equipe") if meta else None
    except (OSError, ValueError, EOFError, KeyError) as x:
        return None, None, f"a base do último commit não abriu ({type(x).__name__})"
    l = l[(l.categoria == "assessores_gabinete") & l.id_politico.str.startswith("sen-") & l.mes.notna()]
    v = l.groupby(["id_politico", "ano", "mes"], as_index=False).valor.sum()
    e = e[e.id_politico.astype(str).str.startswith("sen-")][["id_politico", "ano", "mes", "pessoas"]]
    v = v.merge(e, on=["id_politico", "ano", "mes"], how="left").fillna({"pessoas": 0})
    v["id_senador"] = v.id_politico.str[4:].astype(int)
    v[["ano", "mes", "pessoas"]] = v[["ano", "mes", "pessoas"]].astype(int)
    return _na_legislatura(v[["id_senador", "ano", "mes", "valor", "pessoas"]]), regra, None


def _fechado(ano, mes, hoje):
    """O mês que a coleta não relê mais (coleta/senado.py, _folha_mes): antes do mês anterior ao de hoje."""
    return (int(ano), int(mes)) < ((hoje.year, hoje.month - 1) if hoje.month > 1 else (hoje.year - 1, 12))


def segurar_equipe_senado(gab, anterior, hoje=None):
    """(a equipe que vai para a base, o que mudou). gab e anterior: id_senador, ano, mes, valor, pessoas. Todo mês fechado que
    está na base anterior fica com as linhas dela (todas as daquele mês); os outros meses vêm de gab. O que mudou: "diferentes"
    (DataFrame id_senador, ano, mes, valor_anterior, valor_novo dos meses fechados em que gab difere da base anterior em mais de
    R$ 1) e "novos" (os meses fechados que não estão na base anterior e entram por gab, AAAAMM)."""
    hoje = hoje or hoje_brasil()
    cols = ["id_senador", "ano", "mes", "valor_anterior", "valor_novo"]
    if anterior is None or not len(anterior):
        return gab, {"diferentes": pd.DataFrame(columns=cols), "novos": []}
    am = lambda df: (df.ano.astype(int) * 100 + df.mes.astype(int))
    ant = anterior[[_fechado(a, m, hoje) for a, m in zip(anterior.ano, anterior.mes)]]
    meses_ant = set(am(ant))
    conta = gab[(gab.pessoas > 0) & (gab.valor != 0)]
    fech_novo = conta[[_fechado(a, m, hoje) for a, m in zip(conta.ano, conta.mes)]]
    novos = sorted(set(am(fech_novo)) - meses_ant)
    a_ = ant.groupby(["id_senador", "ano", "mes"]).valor.sum()
    n_ = fech_novo[am(fech_novo).isin(meses_ant)].groupby(["id_senador", "ano", "mes"]).valor.sum()
    junto = pd.concat([a_.rename("valor_anterior"), n_.rename("valor_novo")], axis=1).fillna(0.0)
    dif = junto[(junto.valor_anterior - junto.valor_novo).abs() > 1].reset_index()
    fica = gab[~am(gab).isin(meses_ant)]
    saida = pd.concat([fica, ant[["id_senador", "ano", "mes", "valor", "pessoas"]]], ignore_index=True)
    return saida.sort_values(["ano", "mes", "id_senador"]).reset_index(drop=True), {"diferentes": dif[cols], "novos": novos}


def _resumo_segurada(info):
    """O resumo para metadados.json ({} quando a releitura bate com a base anterior e não há mês novo nem falha)."""
    if not info:
        return {}
    if info.get("sem_head"):
        return {"sem_head": info["sem_head"]}
    dif, novos = info.get("diferentes"), info.get("novos") or []
    r = {}
    if dif is not None and len(dif):
        por = (dif.assign(d=dif.valor_novo - dif.valor_anterior, a=(dif.valor_novo - dif.valor_anterior).abs())
               .groupby("id_senador").agg(meses=("mes", "size"), d=("d", "sum"), a=("a", "sum")).sort_values("a", ascending=False))
        r.update({"meses": int(len(set(zip(dif.ano, dif.mes)))), "senadores": int(len(por)),
                  "valor_releitura_menos_base": round(float(por.d.sum()), 2),
                  "maiores": [[f"sen-{i}", int(x.meses), round(float(x.d), 2)] for i, x in por.head(10).iterrows()]})
    if novos:
        r["novos"] = [int(x) for x in novos]
    return r


def _gab_senado():
    """A equipe do Senado desta rodada (senado_assessores_gabinete.csv), com os meses fechados como na base do último commit
    (segurar_equipe_senado). Lida uma vez por rodada: _senado e _equipe usam a mesma."""
    if "gab" not in _EQUIPE_SENADO:
        gab = _na_legislatura(pd.read_csv(BRUTOS / "senado_assessores_gabinete.csv"))
        anterior, regra, falha = equipe_senado_do_head()
        if falha:
            log(f"  ATENÇÃO Senado: {falha}; a equipe dos meses fechados não está protegida nesta rodada")
            _EQUIPE_SENADO.update(gab=gab, info={"sem_head": falha})
            return gab
        if regra not in (None, REGRA_EQUIPE_SENADO):
            log(f"  Senado: a regra da equipe mudou ({regra} -> {REGRA_EQUIPE_SENADO}): nesta rodada, todos os meses vêm da releitura")
            anterior = None  # a regra mudou de propósito (no mesmo commit): a base anterior não segura
        gab, info = segurar_equipe_senado(gab, anterior)
        dif = info["diferentes"]
        if len(dif):
            log(f"  ATENÇÃO Senado: a releitura da equipe difere da base do último commit em {len(set(zip(dif.ano, dif.mes)))} meses "
                f"fechados ({dif.id_senador.nunique()} senadores; R$ {(dif.valor_novo - dif.valor_anterior).sum():,.0f}); ficam os "
                "valores dessa base")
        if info["novos"]:
            log(f"  Senado: meses fechados que não estavam na base do último commit entram pela releitura: {info['novos']}")
        _EQUIPE_SENADO.update(gab=gab, info=info)
    return _EQUIPE_SENADO["gab"]


# ---------------------------------------------------------------- Senado
def _senado():
    _exigir(BRUTOS_SENADO, CACHE / "senado" / "senadores_v2.json")
    sens = [s for s in ler_json(CACHE / "senado" / "senadores_v2.json") if s["exerceu_na_legislatura"]]
    pid = {s["id"]: f"sen-{s['id']}" for s in sens}
    L = []

    folha = _na_legislatura(pd.read_csv(BRUTOS / "senado_folha.csv"))
    colunas = [
        ("remuneracao_basica", "salario", "Salário mensal bruto"),
        ("vantagens_pessoais", "outros_rendimentos", "Vantagens pessoais"),
        ("funcao_comissionada", "outros_rendimentos", "Função comissionada"),
        ("gratificacao_natalina", "decimo_terceiro", "Gratificação natalina (13º)"),
        ("horas_extras", "outros_rendimentos", "Horas extras"),
        ("outras_eventuais", "outros_rendimentos", "Outras remunerações eventuais"),
        ("abono_permanencia", "outros_rendimentos", "Abono de permanência"),
        ("auxilios", "auxilios", "Auxílios (inclui auxílio-moradia)"),
        ("vantagens_indenizatorias", "ajuda_de_custo", "Vantagens indenizatórias (ex.: ajuda de custo)"),
        ("diarias", "diarias", "Diárias de viagens oficiais"),
    ]
    liquido = []
    for r in folha.itertuples():
        if r.id_senador not in pid:
            continue
        fonte = "senado_folha"
        for col, cat, desc in colunas:
            v = getattr(r, col)
            if v:
                L.append(_linha(pid[r.id_senador], r.ano, r.mes, cat, f"{desc} — folha {r.tipo_folha.lower()}", v, fonte))
        liquido.append({"id_politico": pid[r.id_senador], "ano": r.ano, "mes": r.mes, "liquido": r.remuneracao_liquida})

    ceaps = pd.read_csv(BRUTOS / "senado_ceaps.csv")
    ceaps = ceaps[ceaps["ano"] * 100 + ceaps["mes"] >= INICIO_LEGISLATURA[0] * 100 + INICIO_LEGISLATURA[1]]
    for r in ceaps.itertuples():
        if r.id_senador in pid and r.valor:
            L.append(_linha(pid[r.id_senador], r.ano, r.mes, "cota_parlamentar", r.tipo, r.valor,
                            "senado_transparencia"))

    outros = pd.read_csv(BRUTOS / "senado_outros_gastos.csv")
    # Diárias já vêm da folha de pagamento; não somar duas vezes.
    outros = outros[~outros["tipo"].str.contains("Diárias", case=False)]
    for r in outros.itertuples():
        if r.id_senador in pid and r.valor:
            L.append(_linha(pid[r.id_senador], r.ano, None, "outros_gastos_mandato", r.tipo, r.valor,
                            "senado_transparencia"))

    gab = _gab_senado()
    for r in gab.itertuples():
        # a estimativa com 0 assessores é a folha de quem já saiu do gabinete (rescisão, devolução): não é equipe
        if r.id_senador in pid and r.valor and r.pessoas:
            L.append(_linha(pid[r.id_senador], r.ano, r.mes, "assessores_gabinete",
                            f"Salários de {r.pessoas} assessores comissionados do gabinete e escritórios (estimativa)",
                            r.valor, "senado_folha"))

    ben = pd.read_csv(BRUTOS / "senado_beneficios.csv")
    imovel = {(pid[r.id_senador], str(r.ano)): r.utilizacao for r in ben.itertuples()
              if r.id_senador in pid and r.beneficio == "Imóvel Funcional"}

    politicos = []
    for s in sens:
        feminino = s.get("sexo") == "F"
        politicos.append({
            "id": pid[s["id"]], "casa": "senado",
            "cargo": "Senadora" if feminino else "Senador",
            "nome": s["nome"], "nome_civil": s.get("nome_civil"), "sexo": s.get("sexo"),
            "partido": s.get("partido"), "uf": s.get("uf"), "foto": s.get("foto"),
            "em_exercicio": s["em_exercicio"], "pagina_oficial": s["pagina_oficial"],
            "data_nascimento": s.get("data_nascimento"),
            "naturalidade": ", ".join(x for x in (s.get("municipio_nascimento"), s.get("uf_nascimento")) if x) or None,
            "participacao": s.get("participacao"),
            "exercicios": s.get("exercicios"),
            "imovel_funcional": {a: u for (p, a), u in imovel.items() if p == pid[s["id"]]},
        })
    return politicos, L, liquido


# ---------------------------------------------------------------- Executivo (presidente, vice, ministros)
# Nome da pasta a partir do órgão (ou da unidade, para os ministérios dentro da Presidência).
# Ordem importa: o primeiro trecho encontrado vence.
PASTAS = [
    ("CASA CIVIL", "-chefe da Casa Civil"), ("RELACOES INSTITUCIONAIS", "-chefe da Secretaria de Relações Institucionais"),
    ("SECRETARIA-GERAL", "-chefe da Secretaria-Geral da Presidência"), ("SECRETARIA GERAL", "-chefe da Secretaria-Geral da Presidência"),
    ("COMUNICACAO SOCIAL", "-chefe da Secretaria de Comunicação Social"), ("SEGURANCA INSTITUCIONAL", "-chefe do Gabinete de Segurança Institucional"),
    ("ADVOCACIA-GERAL", "@Advogado-Geral da União"), ("CONTROLADORIA", " da Controladoria-Geral da União"),
    ("FAZENDA", " da Fazenda"), ("PLANEJAMENTO", " do Planejamento e Orçamento"), ("GESTAO E INOV", " da Gestão e da Inovação em Serviços Públicos"),
    ("SAUDE", " da Saúde"), ("EDUCACAO", " da Educação"), ("DEFESA", " da Defesa"), ("JUSTICA", " da Justiça e Segurança Pública"),
    ("RELACOES EXTERIORES", " das Relações Exteriores"), ("MEIO AMBIENTE", " do Meio Ambiente e Mudança do Clima"),
    ("MINAS E ENERGIA", " de Minas e Energia"), ("TURISMO", " do Turismo"), ("ESPORTE", " do Esporte"),
    ("MULHER", " das Mulheres"), ("IGUALDADE RACIAL", " da Igualdade Racial"), ("POVOS INDIGENAS", " dos Povos Indígenas"),
    ("DIR HUM", " dos Direitos Humanos e da Cidadania"), ("DIREITOS HUMANOS", " dos Direitos Humanos e da Cidadania"),
    ("TRABALHO", " do Trabalho e Emprego"), ("PREVIDENCIA", " da Previdência Social"), ("CIDADES", " das Cidades"),
    ("INTEG", " da Integração e do Desenvolvimento Regional"), ("DESENVOLVIMENTO REGIONAL", " da Integração e do Desenvolvimento Regional"),
    ("TRANSPORTES", " dos Transportes"), ("PORTOS", " de Portos e Aeroportos"),
    ("CIENCIA", " da Ciência, Tecnologia e Inovação"), ("COMUNICACOES", " das Comunicações"), ("DESENV AGR", " do Desenvolvimento Agrário e Agricultura Familiar"),
    ("DESENVOLVIMENTO AGRARIO", " do Desenvolvimento Agrário e Agricultura Familiar"), ("PESCA", " da Pesca e Aquicultura"),
    ("AGRICULTURA", " da Agricultura e Pecuária"), ("IND COMERCIO", " do Desenvolvimento, Indústria, Comércio e Serviços"),
    ("INDUSTRIA", " do Desenvolvimento, Indústria, Comércio e Serviços"), ("EMPREEND", " do Empreendedorismo, da Microempresa e da Empresa de Pequeno Porte"),
    ("ASSIS SOCI", " do Desenvolvimento e Assistência Social, Família e Combate à Fome"),
    ("DESENVOLVIMENTO SOCIAL", " do Desenvolvimento e Assistência Social, Família e Combate à Fome"),
    ("CULTURA", " da Cultura"),  # por último: "AGRICULTURA" e "AQUICULTURA" também contêm "CULTURA"
]
INICIO_GOVERNO = 20230101  # só entra quem foi nomeado neste governo (ex-ministros do governo anterior ficam de fora)


def _nome_cargo(c, feminino):
    """'ministro' + órgão -> 'Ministra da Saúde'; presidente e vice pelo nome do cargo."""
    if c["cargo"] == "presidente":
        return "Presidenta da República" if feminino else "Presidente da República"
    if c["cargo"] == "vice":
        return "Vice-presidente da República"
    alvo = normalizar_nome(f"{c.get('uorg') or ''} {c.get('orgao') or ''}")
    for trecho, sufixo in PASTAS:
        if trecho in alvo:
            if sufixo.startswith("@"):
                return sufixo[1:].replace("Advogado", "Advogada") if feminino else sufixo[1:]
            return ("Ministra" if feminino else "Ministro") + sufixo
    return ("Ministra" if feminino else "Ministro") + " de Estado"


def _pasta(c):
    """A pasta de um ministro, para saber quem ocupa a mesma. Pasta que PASTAS ainda não conhece (ministério novo): o próprio
    nome do órgão, para duas pastas novas não virarem a mesma ("Ministro de Estado") e quem foi nomeado antes numa delas não
    sair do cargo por causa da outra."""
    nome = _nome_cargo(c, False)
    if nome != "Ministro de Estado":
        return nome
    return normalizar_nome(str(c.get("uorg") or c.get("orgao") or "")) or nome


SAIDAS_EXECUTIVO = REFERENCIA / "executivo_saidas.json"


def _saidas_executivo(arq=None):
    """{nome no Portal: último dia de saída (AAAA-MM-DD)} de quem deixou de ser ministro, pelo ato
    publicado no Diário Oficial da União. O Portal da Transparência leva ~2 meses para mostrar a troca e, se a pasta acaba ou
    fica sem titular, quem saiu continua no cadastro durante a quarentena: sem isto, apareceria no cargo até lá. Mantido à mão
    em dados/referencia/executivo_saidas.json; linha incompleta é ignorada, com aviso; saída marcada para depois de hoje
    (Brasília) espera o dia."""
    arq = arq or SAIDAS_EXECUTIVO
    saidas = {}
    for s in ler_json(arq) if arq.exists() else []:
        if not (s.get("nome") and re.match(r"^\d{4}-\d{2}-\d{2}$", str(s.get("saida") or "")) and str(s.get("fonte") or "").startswith("http")):
            log(f"  Executivo: linha incompleta em {arq.name}, ignorada (nome, saida e fonte): {s}")
        elif s["saida"] <= hoje_brasil().isoformat():
            n = normalizar_nome(s["nome"])
            saidas[n] = max(s["saida"], saidas.get(n, ""))
    return saidas


def _executivo(politicos_congresso, lanc_congresso):
    # sem os arquivos, a parte do governo federal fica a da base anterior (executar): nunca sai da base
    _exigir(BRUTOS_EXECUTIVO)
    pessoas = ler_json(BRUTOS / "executivo_pessoas.json")
    cargos = pd.read_csv(BRUTOS / "executivo_cargos.csv", dtype={"id_portal": str})
    rem = pd.read_csv(BRUTOS / "executivo_remuneracao.csv", dtype={"id_portal": str})
    # 13º: o Portal mostra o adiantamento (em geral em junho) e, no fim do ano, o 13º inteiro (o adiantamento
    # é descontado à parte). Para não contar duas vezes, o último pagamento do ano fica só com a diferença.
    rem = rem.sort_values(["id_portal", "ano", "mes"]).reset_index(drop=True)
    for (_, _), g in rem[rem.natalina > 0].groupby(["id_portal", "ano"]):
        if len(g) < 2:
            continue
        antes, ultimo_i = g.natalina.iloc[:-1].sum(), g.index[-1]
        if rem.at[ultimo_i, "natalina"] >= 1.5 * antes:
            rem.at[ultimo_i, "natalina"] = round(rem.at[ultimo_i, "natalina"] - antes, 2)
    jet = pd.read_csv(BRUTOS / "executivo_jetons.csv", dtype={"id_portal": str})
    via = pd.read_csv(BRUTOS / "executivo_viagens.csv", dtype={"id_portal": str})
    ref = pd.read_csv(REFERENCIA / "executivo.csv").set_index("nome_no_portal").to_dict("index")

    # só cargos deste governo: data de nomeação a partir de 01/01/2023
    nomeacao = pd.to_datetime(cargos["nomeacao"], format="%d/%m/%Y", errors="coerce")
    cargos = cargos[(nomeacao.dt.year * 10000 + nomeacao.dt.month * 100 + nomeacao.dt.day) >= INICIO_GOVERNO]
    cargos = _na_legislatura(cargos)

    # ligação com o Congresso (ministro que é deputado ou senador licenciado), pelo nome civil
    congresso = {}
    for p in politicos_congresso:
        for n in (p.get("nome_civil"), p.get("nome")):
            if n:
                congresso.setdefault(normalizar_nome(n), p)
    ganha_congresso = lanc_congresso[(lanc_congresso.grupo == "ganha") & (~lanc_congresso.rateado)] if len(lanc_congresso) else lanc_congresso

    # Depois de sair: quem deixa o cargo pode receber por até 6 meses ("quarentena") e segue no cadastro
    # como "ministro de Estado". Nesses meses, outra pessoa nomeada depois ocupa a mesma pasta. Do último mês de cada um
    # para trás, até o último em que estava no cargo (alguns recebem acertos soltos meses depois: mais de 7 linhas).
    # Quem saiu por ato já publicado no DOU (_saidas_executivo) fica fora desde o mês seguinte, com ou sem sucessor.
    cargos = cargos.assign(data=nomeacao.reindex(cargos.index), pasta=[_pasta(c) for c in cargos.to_dict("records")])
    saidas = _saidas_executivo()
    saiu_em = {p["id"]: pd.Timestamp(saidas[normalizar_nome(p["nome"])]) for p in pessoas if normalizar_nome(p["nome"]) in saidas}
    mi = cargos[cargos.cargo == "ministro"]
    ult_nomeacao = mi.groupby(["pasta", "ano", "mes"])["data"].max()
    fora = set()
    for id_, g in mi.groupby("id_portal"):
        minha, saida = g["data"].max(), saiu_em.get(id_)
        for a, m in sorted(set(zip(g.ano, g.mes)), reverse=True):
            linhas = g[(g.ano == a) & (g.mes == m)]
            pelo_ato = saida is not None and minha < saida and (a, m) > (saida.year, saida.month)
            if pelo_ato or all(ult_nomeacao.get((r.pasta, a, m), r.data) > minha for r in linhas.itertuples()):
                fora |= set(linhas.index)
            else:
                break
    no_cargo = cargos[~cargos.index.isin(fora)]
    quarentena = cargos[cargos.index.isin(fora)]

    politicos, L, sem_nome = [], [], []
    ultimo = max(p["ultimo_mes_publicado"] for p in pessoas)
    for p in pessoas:
        cc = no_cargo[no_cargo.id_portal == p["id"]]
        if cc.empty:
            continue
        pid = f"exe-{p['id']}"
        chave_meses = {(int(a), int(m)) for a, m in zip(cc.ano, cc.mes)}
        qq = quarentena[quarentena.id_portal == p["id"]]
        meses_q = {(int(a), int(m)) for a, m in zip(qq.ano, qq.mes)} - chave_meses
        rem_q = rem[(rem.id_portal == p["id"]) & np.array([(a, m) in meses_q for a, m in zip(rem.ano, rem.mes)], dtype=bool)]
        total_q = float((rem_q.bruta + rem_q.abate_teto + rem_q.natalina + rem_q.abate_natalina + rem_q.ferias + rem_q.eventuais).sum())
        nn = normalizar_nome(p["nome"])
        par = congresso.get(nn)
        r = ref.get(nn)
        if r:
            nome, sexo = r["nome"], r["sexo"]
        elif par:
            nome, sexo = par["nome"], par.get("sexo")
        else:
            partes = p["nome"].title().split()
            nome, sexo = f"{partes[0]} {partes[-1]}", ("F" if partes[0].endswith("a") else "M")
            sem_nome.append(p["nome"])
        feminino = sexo == "F"
        # salário e outros pagamentos (Portal)
        for x in rem[rem.id_portal == p["id"]].itertuples():
            if (x.ano, x.mes) not in chave_meses:
                continue
            for valor, cat, desc in (
                (x.bruta + x.abate_teto, "salario", "Salário (remuneração básica bruta, já com o abate-teto)"),
                (x.natalina + x.abate_natalina, "decimo_terceiro", "13º salário (gratificação natalina)"),
                (x.ferias, "outros_rendimentos", "Adicional de férias"),
                (x.eventuais, "outros_rendimentos", "Outras remunerações eventuais"),
                (x.indenizatorias, "ajuda_de_custo", "Verbas indenizatórias"),
            ):
                if abs(valor) >= 0.01:
                    L.append(_linha(pid, x.ano, x.mes, cat, desc, valor, "portal_remuneracao"))
        for x in jet[jet.id_portal == p["id"]].itertuples():
            if (x.ano, x.mes) in chave_meses and x.valor:
                L.append(_linha(pid, x.ano, x.mes, "jetons", f"Jetons: {x.empresa}", x.valor, "portal_jetons"))
        for x in via[via.id_portal == p["id"]].itertuples():
            if (x.ano, x.mes) not in chave_meses:
                continue
            for valor, desc in ((x.passagens, "Passagens"), (x.diarias - x.devolucao, "Diárias (já sem as devoluções)"),
                                (x.outros, "Outros gastos de viagem")):
                if abs(valor) >= 0.01:
                    L.append(_linha(pid, x.ano, x.mes, "viagens_oficiais", desc, valor, "portal_viagens"))
        # quem é deputado ou senador licenciado pode receber o salário pelo Congresso
        if par is not None and len(ganha_congresso):
            g = ganha_congresso[ganha_congresso.id_politico == par["id"]]
            casa = "Câmara" if par["casa"] == "camara" else "Senado"
            for x in g.itertuples():
                if (int(x.ano), int(x.mes)) in chave_meses:
                    L.append(_linha(pid, x.ano, x.mes, x.categoria, f"{x.descricao} — pago pelo {casa}", x.valor, x.fonte))
        ultimo_cargo = cc[(cc.ano * 100 + cc.mes) == (cc.ano * 100 + cc.mes).max()]
        # ministro que saiu por ato publicado, e o Portal ainda não mostra (nomeação do dia da saída em diante é de outro cargo)
        saiu = p["id"] in saiu_em and set(ultimo_cargo.cargo) == {"ministro"} and cc["data"].max() < saiu_em[p["id"]]
        tipos = set(ultimo_cargo.cargo)
        nomes_cargo = [_nome_cargo(c, feminino) for c in ultimo_cargo.to_dict("records")]
        if "vice" in tipos and len(nomes_cargo) > 1:
            outro = next(n for n, c in zip(nomes_cargo, ultimo_cargo.cargo) if c != "vice")
            cargo = f"Vice-presidente e {outro[0].lower()}{outro[1:]}"
        else:
            cargo = nomes_cargo[0]
        politicos.append({
            "id": pid, "casa": "executivo",
            "tipo": "presidente" if "presidente" in tipos else "vice" if "vice" in tipos else "ministro",
            "cargo": cargo, "nome": nome, "nome_civil": p["nome"].title(), "sexo": sexo,
            "partido": par.get("partido") if par else None, "uf": None, "foto": None,
            "em_exercicio": (ultimo // 100, ultimo % 100) in chave_meses and not saiu,
            "pagina_oficial": f"https://portaldatransparencia.gov.br/servidores/{p['id']}",
            "meses_no_cargo": [a * 100 + m for a, m in sorted(chave_meses)],
            "relacionado": par["id"] if par is not None else None,
            "ultimo_mes_publicado": ultimo,
            "quarentena": {"meses": len(rem_q), "total": round(total_q, 2)} if total_q >= 1 else None,
        })
    novas = sorted(set(mi[(mi.ano * 100 + mi.mes == ultimo) & (~mi.index.isin(fora))].pasta) - {_nome_cargo({"cargo": "ministro", "uorg": t}, False) for t, _ in PASTAS})
    if novas:
        log(f"  Executivo: pasta sem nome próprio, aparece como \"Ministro de Estado\" (complete PASTAS): {', '.join(novas)}")
    if sem_nome:
        log(f"  Executivo: {len(sem_nome)} nomes sem apelido conhecido (complete dados/referencia/executivo.csv): {', '.join(sem_nome)}")
    log(f"  Executivo: {len(politicos)} pessoas, {len(L)} lançamentos")
    return politicos, L


# ---------------------------------------------------------------- tamanho da equipe
def _equipe(ids, anteriores=None):
    """Pessoas no gabinete por mês. Câmara: secretários parlamentares (pagos pela verba de gabinete);
    CNE aparece à parte. Senado: comissionados do gabinete e escritórios encontrados na folha (estimativa).
    anteriores: {casa: equipe da base anterior} das partes que não puderam ser montadas de novo (executar)."""
    anteriores = anteriores or {}
    partes = [eq[["id_politico", "ano", "mes", "pessoas", "cne"]] for eq in anteriores.values()]
    arq = BRUTOS / "camara_pessoal.csv"
    if "camara" not in anteriores and arq.exists():
        c = pd.read_csv(arq)
        c["id_politico"] = "dep-" + c["id_deputado"].astype(str)
        partes.append(c.rename(columns={"secretarios": "pessoas"})[["id_politico", "ano", "mes", "pessoas", "cne"]])
    if "senado" not in anteriores:
        s_ = _gab_senado().copy()
        s_["id_politico"] = "sen-" + s_["id_senador"].astype(str)
        s_["cne"] = 0
        partes.append(s_[["id_politico", "ano", "mes", "pessoas", "cne"]])
    eq = _na_legislatura(pd.concat(partes, ignore_index=True))
    eq = eq[eq["id_politico"].isin(ids) & ((eq["pessoas"] > 0) | (eq["cne"] > 0))]
    return eq.sort_values(["id_politico", "ano", "mes"])


# ---------------------------------------------------------------- resumo
def _resumo(politicos, lanc, equipe):
    df = pd.DataFrame(lanc)
    limites = pd.read_csv(REFERENCIA / "limites_cota_camara.csv").set_index("uf")["limite_mensal"].to_dict()
    mensal = (df[df.mes.notna()].groupby(["id_politico", "ano", "mes", "grupo"])["valor"].sum().unstack("grupo").fillna(0.0))
    for g in ("ganha", "custa", "equipe"):
        if g not in mensal:
            mensal[g] = 0.0
    mensal = mensal.reset_index()
    saida = {}

    def bloco(d, mm, eq, ano=None):
        g = round(d.loc[d.grupo == "ganha", "valor"].sum(), 2)
        c = round(d.loc[d.grupo == "custa", "valor"].sum(), 2)
        e = round(d.loc[d.grupo == "equipe", "valor"].sum(), 2)
        mg, mc, me = int((mm.ganha > 0).sum()), int((mm.custa > 0).sum()), int((mm.equipe > 0).sum())
        meses_e = mm[mm.equipe > 0][["ano", "mes"]]
        eq_ok = eq.merge(meses_e, on=["ano", "mes"])          # meses com custo e com contagem de pessoas
        pessoa_meses = int(eq_ok["pessoas"].sum())
        e_ok = float(mm.merge(eq_ok[["ano", "mes"]], on=["ano", "mes"]).equipe.sum())
        out = {
            "meses_com_salario": mg, "meses_com_despesas": mc, "meses_com_equipe": me,
            "ganha": g, "despesas": c, "equipe": e,
            "ganha_por_mes": round(g / mg, 2) if mg else None,
            "despesas_por_mes": round(c / mc, 2) if mc else None,
            "custo_dele_por_mes": round((g / mg if mg else 0) + (c / mc if mc else 0), 2),
            "equipe_por_mes": round(e / me, 2) if me else None,
            "pessoas_na_equipe_media": round(pessoa_meses / len(eq_ok), 1) if len(eq_ok) else None,
            "media_por_pessoa_por_mes": round(e_ok / pessoa_meses, 2) if pessoa_meses else None,
            "categorias": {k: round(v, 2) for k, v in d.groupby("categoria")["valor"].sum().items()},
        }
        if ano:
            sm = SALARIO_MINIMO.get(ano)  # ano sem o decreto publicado (2027 até ele sair): sem a conta, e a rodada segue
            out["salarios_minimos_ganha_por_mes"] = round(g / mg / sm, 1) if mg and sm else None
        return out

    for p in politicos:
        pid = p["id"]
        d, mm, eq = df[df.id_politico == pid], mensal[mensal.id_politico == pid], equipe[equipe.id_politico == pid]
        por_ano = {str(int(a)): bloco(d[d.ano == a], mm[mm.ano == a], eq[eq.ano == a], int(a)) for a in sorted(d.ano.unique())}
        cota_por_tipo = (d[d.categoria == "cota_parlamentar"].groupby("descricao")["valor"].sum()
                         .sort_values(ascending=False).round(2))
        leg = bloco(d, mm, eq)
        leg["cota_por_tipo"] = cota_por_tipo.head(12).to_dict()
        item = {"legislatura": leg, "por_ano": por_ano}
        if p["casa"] == "camara" and p.get("uf") in limites:
            item["limite_mensal_cota_atual"] = limites[p["uf"]]
        saida[pid] = item
    return saida


# ---------------------------------------------------------------- uma parte que falha não derruba a base
# Em 20/10/2026 a Câmara parou de responder no meio da coleta, camara_cota_site.csv não foi gravado e o padronizar caiu:
# a rodada inteira não salvou nada (senado, executivo, judiciário, capitais, Assembleias...). Agora, a parte que não pode
# ser montada (arquivo bruto que falta ou qualquer erro) fica como estava na base anterior (dados/processados, no Git), e
# isso fica anotado em metadados.json ("base_anterior"), na situação das fontes e no aviso do fim da rodada.
PARTES = {"camara": "dep-", "senado": "sen-", "executivo": "exe-"}


def _data_br(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}" if iso else "?"


def _base_anterior(casa):
    """(políticos, lançamentos, equipe) da parte `casa` na base unificada anterior. Erro se não houver base anterior."""
    prefixo = PARTES[casa]
    politicos = [p for p in ler_json(PROCESSADOS / "politicos.json") if p.get("casa") == casa]
    lanc = pd.read_csv(PROCESSADOS / "lancamentos.csv.gz")
    lanc = lanc[lanc.id_politico.str.startswith(prefixo)]
    if not politicos or lanc.empty:
        raise RuntimeError(f"a base anterior não tem a parte {casa}")
    L = [{"id_politico": r.id_politico, "ano": int(r.ano), "mes": None if pd.isna(r.mes) else int(r.mes), "grupo": r.grupo,
          "categoria": r.categoria, "descricao": r.descricao, "valor": float(r.valor), "fonte": r.fonte,
          "rateado": str(r.rateado) == "True"} for r in lanc.itertuples()]
    equipe = pd.read_csv(PROCESSADOS / "equipe.csv")
    return politicos, L, equipe[equipe.id_politico.str.startswith(prefixo)]


def _detalhe_desde_anterior(meta):
    """O DETALHE_DESDE da base anterior (a pendência dos contracheques da Câmara continua a mesma)."""
    if "camara_detalhe_desde" in meta:
        return meta["camara_detalhe_desde"]
    for p in meta.get("pendencias", []):
        if p.startswith("Câmara: o contracheque detalhado"):
            m = re.search(r"desde (\d{2})/(\d{4})", p)
            return int(m.group(2)) * 100 + int(m.group(1)) if m else None
    return INICIO_LEGISLATURA[0] * 100 + INICIO_LEGISLATURA[1]  # sem pendência: todos os meses já tinham o detalhe


def ministro_fora_se_no_congresso(politicos):
    """Ministro que voltou ao Congresso deixa de estar no cargo de ministro. O Portal da Transparência atrasa ~2 meses e,
    até lá, o último mês publicado ainda o mostra como ministro; mas o deputado ou senador que está na lista de quem
    está em exercício na Câmara ou no Senado não é ministro (a Constituição pede a licença do mandato para o cargo).
    Em 30/11/2026, José Guimarães (de volta à Câmara em 23/11) e Wellington Dias (de volta ao Senado em outubro)
    apareciam no cargo dos dois lados."""
    por_id = {p["id"]: p for p in politicos}
    for e in politicos:
        par = por_id.get(e.get("relacionado")) if e.get("casa") == "executivo" else None
        if par and par.get("em_exercicio") and e.get("em_exercicio"):
            e["em_exercicio"] = False
    return politicos


def executar():
    global DETALHE_DESDE
    log("Padronizando...")
    _EQUIPE_SENADO.clear()
    _COTA_SITE_VELHO.clear()
    meta_ant = ler_json(PROCESSADOS / "metadados.json") if (PROCESSADOS / "metadados.json").exists() else {}
    anteriores, base_anterior, eq_anterior = {}, {}, {}

    def parte(casa, funcao, *args):
        """O resultado de funcao(); se ela falhar, None e a parte fica marcada para vir da base anterior."""
        try:
            ant = (meta_ant.get("base_anterior") or {}).get(casa) or {}
            conferir_leitura(casa, BRUTOS_DA_PARTE[casa], ant.get("dados_de") or meta_ant.get("gerado_em"))
            return funcao(*args)
        except Exception as e:  # noqa: BLE001 - qualquer erro: a parte fica como estava, e a rodada segue
            motivo = f"{type(e).__name__}: {e}"[:400]
            if not isinstance(e, (FileNotFoundError, BrutosDeOutraLeitura)):
                traceback.print_exc()
            log(f"  {casa}: a parte nova não pôde ser montada ({motivo}); fica a da base anterior")
            ant = (meta_ant.get("base_anterior") or {}).get(casa) or {}
            # a data dos dados: a da última base que montou esta parte (se a anterior já era cópia, a data dela continua)
            # e a legislatura deles (na troca, config.py pode já estar na nova): coleta/site.py e coleta/bens.py
            base_anterior[casa] = {"motivo": motivo, "dados_de": ant.get("dados_de") or meta_ant.get("gerado_em"),
                                   "legislatura": ant.get("legislatura") or meta_ant.get("legislatura")}
            p, L, eq = _base_anterior(casa)
            anteriores[casa] = (p, L)
            eq_anterior[casa] = eq
            return None

    r = parte("camara", _camara)
    pc, lc = r if r else ([], [])
    if r is None:
        DETALHE_DESDE = _detalhe_desde_anterior(meta_ant)
    r = parte("senado", _senado)
    ps, ls = r[:2] if r else ([], [])  # o líquido não é guardado (regra do projeto: nada de descontos nem líquido)
    for casa in ("camara", "senado"):  # os lançamentos da base anterior já estão divididos por mês (o rateio não muda nada)
        if casa in anteriores:
            for p in anteriores[casa][0]:
                p.pop("relacionado", None)  # a ligação com o governo é refeita abaixo, com o governo desta rodada
            (pc if casa == "camara" else ps).extend(anteriores[casa][0])
            (lc if casa == "camara" else ls).extend(anteriores[casa][1])
    lanc = _ratear_anuais(lc + ls)
    r = parte("executivo", _executivo, pc + ps, pd.DataFrame(lanc))
    pe, le = r if r else anteriores["executivo"]
    # ligação de volta: deputado/senador que foi ministro
    for e in pe:
        if e["relacionado"]:
            for p in pc + ps:
                if p["id"] == e["relacionado"]:
                    p["relacionado"] = e["id"]
    politicos = ministro_fora_se_no_congresso(pc + ps + pe)
    lanc = lanc + le

    # Deixa de fora quem não tem nenhum pagamento na legislatura (ex.: suplente que só aparece na lista)
    com_dados = {l["id_politico"] for l in lanc}
    politicos = [p for p in politicos if p["id"] in com_dados]
    ids = {p["id"] for p in politicos}
    lanc = [l for l in lanc if l["id_politico"] in ids]

    PROCESSADOS.mkdir(parents=True, exist_ok=True)
    # a base unificada: se um tipo de político ou um mês some (util.gravar_com), fica a anterior e o site é montado com ela
    gravar_json(PROCESSADOS / "politicos.json", politicos, compacto=False, indent=1)
    gravar_csv(pd.DataFrame(lanc).sort_values(["id_politico", "ano", "mes", "grupo", "categoria"]),
               PROCESSADOS / "lancamentos.csv.gz")
    equipe = _equipe(ids, eq_anterior)
    gravar_csv(equipe, PROCESSADOS / "equipe.csv")
    gravar_json(PROCESSADOS / "resumo.json", _resumo(politicos, lanc, equipe), compacto=False, indent=1, pessoas=True)
    # metadados: as categorias, os grupos e as fontes não podem sumir; as pendências podem acabar
    gravar_json(PROCESSADOS / "metadados.json", compacto=False, indent=1,
                chaves=("categorias", "grupos", "fontes", "fontes_por_lancamento"), dados={
        "gerado_em": datetime.now().isoformat(timespec="seconds"),
        # as partes que vieram da base anterior nesta rodada (vazio quando tudo foi montado de novo): coleta/situacao.py
        "base_anterior": base_anterior,
        # a regra da equipe do Senado e o que a releitura mudaria nos meses fechados (ficam como na base do último commit):
        # aviso na situação e na conferência, sem travar a rodada
        "senado_equipe": meta_ant.get("senado_equipe", REGRA_EQUIPE_SENADO) if "senado" in base_anterior else REGRA_EQUIPE_SENADO,
        "senado_equipe_segurada": _resumo_segurada(_EQUIPE_SENADO.get("info")) if "senado" not in base_anterior else {},
        "camara_detalhe_desde": DETALHE_DESDE,
        # ano -> deputados sem o complemento da cota porque o total do site era mais velho que o arquivo anual
        "camara_cota_site_velho": dict(_COTA_SITE_VELHO) if "camara" not in base_anterior else {},
        "legislatura": LEGISLATURA,
        "periodo": f"{INICIO_LEGISLATURA[1]:02d}/{INICIO_LEGISLATURA[0]} até hoje",
        "salario_minimo": SALARIO_MINIMO,
        "categorias": {k: {"grupo": g, "nome": n} for k, (g, n) in CATEGORIAS.items()},
        "grupos": {
            "ganha": "Vai para o bolso do parlamentar: salário, 13º, auxílios, ajuda de custo.",
            "custa": "Despesas do próprio parlamentar pagas com dinheiro público: cota, diárias, outros gastos.",
            "equipe": "Salários das pessoas que trabalham no gabinete.",
        },
        "rateio": {
            "regra": "Valores informados só por ano são divididos igualmente pelos meses em que o parlamentar "
                     "recebeu salário naquele ano (coluna rateado=True em lancamentos.csv.gz). É uma aproximação.",
            "auxilio_moradia": "A Câmara informa o auxílio-moradia de cada deputado por ano.",
            "outros_gastos_mandato": "O Senado informa passagens, correios e outros gastos do mandato por ano.",
        },
        "fontes_por_lancamento": {
            "_como_usar": "troque {id} pelo número do político (sem 'dep-'/'sen-'), {ano} e {mes}",
            "camara_remuneracao": "https://www.camara.leg.br/deputados/{id}/remuneracao?ano={ano}",
            "camara_verba_gabinete": "https://www.camara.leg.br/deputados/{id}?ano={ano}",
            "camara_detalhe": "https://www.camara.leg.br/deputados/{id}/remuneracao-deputado-detalhado?mesAno={mes}{ano} (mês com 2 dígitos)",
            "camara_subsidio_lei": "https://www2.camara.leg.br/legin/fed/decleg/2022/decretolegislativo-172-21-dezembro-2022-793529-publicacaooriginal-166604-pl.html",
            "camara_cota": "https://www.camara.leg.br/cota-parlamentar/resultado-pesquisa-2?tipoPesquisa=deputado&tipoDetalhe=M&tipoSolicitante=D&idSolicitante={nuDeputadoId}&dataInicial=01/{ano}&dataFinal=12/{ano} ({nuDeputadoId} é o número do deputado nos arquivos da cota, não o {id}; o endereço antigo, consulta-cota-parlamentar, dá 404 desde 11/2026)",
            "camara_moradia": "https://www.camara.leg.br/moradia/detalhamento",
            "senado_folha": "https://adm.senado.gov.br/adm-dadosabertos/api/v1/servidores/remuneracoes/{ano}/{mes}/csv",
            "senado_transparencia": "https://www6g.senado.leg.br/transparencia/sen/{id}/?ano={ano}",
            "portal_remuneracao": "https://portaldatransparencia.gov.br/servidores/{id}",
            "portal_jetons": "https://portaldatransparencia.gov.br/download-de-dados/servidores ({ano}{mes}_Honorarios_Jetons)",
            "portal_viagens": "https://portaldatransparencia.gov.br/viagens/consulta",
        },
        "fontes": {
            "camara_api": "https://dadosabertos.camara.leg.br/swagger/api.html",
            "camara_cota": "https://www.camara.leg.br/cotas/",
            "camara_paginas": "https://www.camara.leg.br/deputados/{id} (verba de gabinete), /remuneracao, /remuneracao-deputado-detalhado e /pessoal-gabinete",
            "camara_moradia": "https://www.camara.leg.br/moradia/detalhamento",
            "senado_legis": "https://legis.senado.leg.br/dadosabertos/docs/",
            "senado_adm": "https://adm.senado.gov.br/adm-dadosabertos/swagger-ui/index.html",
            "portal_transparencia": "https://portaldatransparencia.gov.br/download-de-dados",
        },
        "pendencias": [
            *([f"Câmara: o contracheque detalhado (13º, férias, acertos, diárias e ajuda de custo) já entra desde "
               f"{DETALHE_DESDE % 100:02d}/{DETALHE_DESDE // 100}; os meses anteriores estão sendo lidos aos poucos e entram "
               f"nas próximas semanas. Até lá, o que vai para o bolso dos deputados está um pouco subestimado nesses meses."]
              if DETALHE_DESDE and DETALHE_DESDE > INICIO_LEGISLATURA[0] * 100 + INICIO_LEGISLATURA[1] else
              [] if DETALHE_DESDE else ["Câmara: o contracheque detalhado (13º, férias, acertos, diárias e ajuda de custo) "
                                        "ainda está sendo lido e entra nas próximas semanas."]),
            "Senado: 'outros gastos do mandato' (passagens, correios, impulsionamento) só existem na API para quem está em exercício hoje.",
            "Câmara: o limite da cota por estado na página de cada deputado é o atual (Ato da Mesa nº 244/2026, desde 20/2/2026); o balanço do mandato usa o de cada mês (Ato da Mesa nº 270/2023 até 19/2/2026).",
            "Senado: custo dos assessores é ESTIMADO ligando a folha de pagamento à lotação atual (ou última) de cada "
            "servidor comissionado, pelo nome. É mais preciso para os meses recentes; homônimos são descartados.",
            "Cota parlamentar: os 3 últimos meses ainda podem receber notas (prazo de 90 dias).",
            "Auxílio-moradia (Câmara) e outros gastos do mandato (Senado) são informados por ano e divididos "
            "igualmente pelos meses com salário: o valor de cada mês é aproximado. Em 2023, o total do ano pode incluir "
            "janeiro, que ainda era da legislatura anterior.",
            "Câmara: desde ago/2025 as passagens compradas pelo sistema da Câmara (SIGEPA) não aparecem nos arquivos de "
            "dados abertos. Completamos com a diferença para o total mensal do site oficial, sem detalhe por tipo.",
            "Câmara 2023–2024: em ~2% dos meses a soma dos arquivos fica um pouco ACIMA do total do site; mantivemos os arquivos.",
            "Governo federal: o Portal da Transparência publica os salários com cerca de 2 meses de atraso.",
            "Governo federal: o arquivo de salários de dezembro de 2024 do Portal veio incompleto; esse mês fica sem salário.",
            "Governo federal: viagens em aviões da FAB e do avião presidencial não têm custo publicado; entram só "
            "diárias e passagens compradas. Por isso o presidente aparece praticamente só com o salário.",
            "Governo federal: ministro que é deputado ou senador licenciado pode receber o salário pelo Congresso; "
            "nesses meses usamos o salário pago pela Câmara ou pelo Senado.",
        ],
    })
    n_dep = sum(p["casa"] == "camara" for p in politicos)
    n_sen = sum(p["casa"] == "senado" for p in politicos)
    n_exe = sum(p["casa"] == "executivo" for p in politicos)
    log(f"Base pronta: {n_dep} deputados, {n_sen} senadores, {n_exe} do governo federal, {len(lanc)} lançamentos."
        + "".join(f" {c}: dados de {_data_br(b['dados_de'])} (base anterior)." for c, b in base_anterior.items()))
