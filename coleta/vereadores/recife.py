"""Câmara Municipal do Recife: vereador por vereador.

Fontes (dados abertos da Câmara, sem cadastro):
- Mandatos (titulares e suplentes da legislatura), nome parlamentar, partido e foto:
  https://e-processo.recife.pe.leg.br/@@legislaturas/<id> (JSON)
- Folha de pagamento nominal, mês a mês, em CSV (vereadores e assessores; a lotação do assessor é "VER. <nome>"):
  https://transparenciacamara.recife.pe.gov.br/codigos/web/camara/remuneracaoServidores_csv.php?ano=&mes=
  Guardamos só o bruto de cada vereador e, dos gabinetes, o número de pessoas, o custo bruto e os cargos.
  O CPF vem mascarado e não é guardado; os descontos também não.
  O servidor desse endereço não manda o certificado intermediário (cadeia incompleta; visto em 18/11/2026, a coleta
  falhava desde 27/10/2026 com "o robots.txt não abriu"): a sessão completa a cadeia (util.CADEIA_INCOMPLETA), sem
  desligar a verificação.
- Verba Indenizatória (a "CEAP" do Recife): por tipo de despesa e por mês, sem fornecedor:
  https://transparencia.recife.pe.leg.br/++api++/legislativo/verba-indenizatoria/<ano>/formdata?codVereador=
- Nome completo e gênero: TSE (eleição de 2024).
"""
import io
import json
import re
import time

import pandas as pd

from .. import onde
from ..config import CACHE, DADOS
from ..util import TempoEsgotado, _sessao, cache_valido, gravar_csv, log, normalizar_nome, verificar_prazo
from . import comum

COD = 2611606
INICIO = 202501
VERBA_ATE = onde.CONGELADAS["vereadores/recife"]["ate"]  # a verba congelada: último mês mostrado (dez/2025)
EPROC = "https://e-processo.recife.pe.leg.br"
TRANSP = "https://transparencia.recife.pe.leg.br/++api++/legislativo"
FOLHA_HOST = "https://transparenciacamara.recife.pe.gov.br"
FOLHA = f"{FOLHA_HOST}/codigos/web/camara/remuneracaoServidores_csv.php"
PASTA = DADOS / "municipios" / "recife"
C = CACHE / "cmrecife"
REBAIXAR = 3
SUBSIDIO = 23428.64
# Em ago/2026 a folha traz também R$ 18.980 (o subsídio da legislatura 2021–2024) para vereadores e ex-vereadores
# daquela legislatura. Não é do mandato atual: fica de fora (e o site avisa).
DA_LEGISLATURA_PASSADA = {18980.00, 17082.00}
CFG = {
    "cod": COD, "n": "Recife", "uf": "PE", "casa": "Câmara Municipal do Recife", "vagas": 39, "inicio": INICIO,
    "subsidio": [[202501, SUBSIDIO]],
    "verba_nome": "Verba Indenizatória", "verba_mes": {"2025": 16000.0, "2026": 16000.0},
    "verba_regra": "Reembolso de despesas do mandato, até R$ 16 mil por mês. O que passa do limite é pago pelo próprio vereador.",
    "verba_notas": ["A Câmara publica a verba por tipo de despesa e por mês, sem o nome dos fornecedores.",
                    "Quando o vereador apresenta mais que o limite, a diferença sai do bolso dele: aqui cada tipo de despesa é reduzido na mesma proporção, para a soma dar o que a Câmara pagou."],
    "salario_nota": "Subsídio de R$ 23.428,64 por mês desde janeiro de 2025 (o presidente da Câmara recebe 50% a mais). Valores brutos da folha da Câmara, com 13º e 1/3 de férias.",
    "equipe_nota": "Assessores lotados no gabinete, pela folha de pagamento da Câmara (valor bruto).",
    "credito_foto": "Câmara Municipal do Recife", "pagina": "https://www.recife.pe.leg.br/",
    "fontes": {"mandatos": f"{EPROC}/@@legislaturas", "folha": "https://transparenciacamara.recife.pe.gov.br/",
               "verba": "https://transparencia.recife.pe.leg.br/legislativo/verba-indenizatoria"},
    "notas": ["Em ago/2026 a folha da Câmara traz também pagamentos de R$ 18.980 (o salário da legislatura 2021–2024) a vereadores e ex-vereadores daquela legislatura. Não entram aqui, porque não são do mandato atual."],
}


def _pedir(url, arquivo=None, dias=None, params=None, texto=False):
    if arquivo is not None and cache_valido(arquivo, dias):
        t = arquivo.read_text(encoding="utf-8")
        return t if texto else json.loads(t)
    verificar_prazo()
    for tentativa in range(6):
        try:
            r = _sessao().get(url, params=params, timeout=120)
            if r.status_code >= 500 and tentativa >= 1:
                r.raise_for_status()  # erro do próprio sistema da Câmara: não adianta insistir
            r.raise_for_status()
            t = r.content.decode("utf-8-sig", errors="replace") if texto else r.text
            break
        except Exception as e:  # um dos servidores da Câmara às vezes mostra um certificado vencido: tentar de novo resolve
            resp = getattr(e, "response", None)
            if tentativa == 5 or (resp is not None and resp.status_code >= 500 and tentativa >= 1):
                raise
            time.sleep(3 + 5 * tentativa)
    time.sleep(1.5)
    if arquivo is not None:
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(t, encoding="utf-8")
    return t if texto else json.loads(t)


def _valor(t):
    t = re.sub(r"[^\d,]", "", str(t or ""))
    return float(t.replace(",", ".")) if t else 0.0


# ---------------------------------------------------------------- coleta
def mandatos():
    legs = _pedir(f"{EPROC}/@@legislaturas", C / "legislaturas.json", 7).get("items") or []
    atual = next((l for l in legs if l.get("atual")), None) or max(legs, key=lambda l: l.get("start") or "")
    itens = _pedir(f"{EPROC}/@@legislaturas/{atual['id']}", C / f"legislatura_{atual['id']}.json", 5).get("items") or []
    linhas = {}
    for i in itens:
        x = linhas.setdefault(i["id"], {"parlamentar": int(i["id"]), "nome": (i.get("title") or "").strip(), "titular": False,
                                         "partido": ((i.get("partido") or [{}])[0] or {}).get("token", ""), "foto": i.get("url_foto") or "",
                                         "votos": i.get("votos") or ""})
        x["titular"] = x["titular"] or i.get("mandato") == "Titular"
    df = pd.DataFrame(list(linhas.values()))
    PASTA.mkdir(parents=True, exist_ok=True)
    gravar_csv(df, PASTA / "mandatos.csv")
    comum.fotos(COD, [(r.parlamentar, r.foto) for r in df.itertuples() if r.foto])
    return df


def folha():
    """Bruto de cada vereador por mês; dos gabinetes, pessoas e custo bruto por mês; cargos do último mês."""
    ate = comum.ultimo_mes_fechado()
    recentes = comum.menos_meses(ate, REBAIXAR)
    arq_v, arq_g, arq_c = PASTA / "folha_vereadores.csv", PASTA / "folha_gabinetes.csv", PASTA / "cargos_gabinetes.csv"
    fv = pd.read_csv(arq_v) if arq_v.exists() else pd.DataFrame(columns=["ano", "mes", "nome", "funcao", "valor"])
    fg = pd.read_csv(arq_g) if arq_g.exists() else pd.DataFrame(columns=["ano", "mes", "lotacao", "pessoas", "custo"])
    feitos = set(fg.ano * 100 + fg.mes) if len(fg) else set()
    ultimo = None
    for a, m in comum.meses(INICIO, ate):
        am = a * 100 + m
        if am in feitos and am <= recentes:
            continue
        t = _pedir(FOLHA, params={"ano": a, "mes": f"{m:02d}", "nome": "", "cpf": "", "matricula": "", "categoria": "", "cargo": ""}, texto=True)
        d = pd.read_csv(io.StringIO(t), sep=";", dtype=str).fillna("")
        if not len(d):
            continue  # mês ainda não publicado
        d.columns = [normalizar_nome(c) for c in d.columns]
        lot = d["LOTACAO SECRETARIA/DIRETORIA"].str.strip()
        ver = d[d.CATEGORIA.str.contains("VEREAD") | d.CARGO.str.strip().eq("VEREADOR")]
        v_linhas = [{"ano": a, "mes": m, "nome": n.strip(), "funcao": f.strip(), "valor": _valor(v)}
                    for n, f, v in zip(ver.NOME, ver.FUNCAO, ver["TOTAL DE VANTAGENS"])]
        gab = d[lot.str.match(r"^VER\b\.?") & ~lot.eq("VEREADORES") & ~d.index.isin(ver.index)]
        g_linhas = [{"ano": a, "mes": m, "lotacao": k, "pessoas": len(g), "custo": round(g["TOTAL DE VANTAGENS"].map(_valor).sum(), 2)}
                    for k, g in gab.groupby(gab["LOTACAO SECRETARIA/DIRETORIA"].str.strip())]
        fv = pd.concat([fv[(fv.ano * 100 + fv.mes) != am], pd.DataFrame(v_linhas)], ignore_index=True)
        fg = pd.concat([fg[(fg.ano * 100 + fg.mes) != am], pd.DataFrame(g_linhas)], ignore_index=True)
        ultimo = (a, m, gab)
        PASTA.mkdir(parents=True, exist_ok=True)
        if not (gravar_csv(fv, arq_v) and gravar_csv(fg, arq_g)):
            ultimo = cargos_ultimo = None
            break  # recusado por perda de cobertura (util.gravar_com): fica o que estava
        log(f"  Recife: folha de {m:02d}/{a} ({len(d)} pessoas, {len(ver)} linhas de vereador)")
    if ultimo:
        a, m, gab = ultimo
        cargos = gab.groupby([gab["LOTACAO SECRETARIA/DIRETORIA"].str.strip(), gab.FUNCAO.str.strip().map(_cargo)]).size()
        gravar_csv(pd.DataFrame([{"ano": a, "mes": m, "lotacao": l, "cargo": c, "pessoas": int(n)} for (l, c), n in cargos.items()]), arq_c)


_CARGOS = [(r"COORD\s*GAB", "Assessor parlamentar (coordenação do gabinete)"), (r"COORD\s*LEG", "Assessor parlamentar (coordenação legislativa)"),
           (r"SEC\s*PARL", "Assessor parlamentar (secretaria)"), (r"ESPECIA", "Assessor parlamentar especial"),
           (r"APOIO", "Assessor de apoio parlamentar"), (r"GABI", "Assessor parlamentar de gabinete")]


def _cargo(funcao):
    for padrao, nome in _CARGOS:
        if re.search(padrao, funcao or ""):
            return nome
    return "Outros (servidor à disposição, sem função informada)" if normalizar_nome(funcao) in ("", "SEM INFORMACAO") else comum.titulo(funcao)


def _ler_verba():
    """verba.csv, ou None se não existe ou está vazio (a Câmara fora do ar não pode tirar a cidade do site)."""
    try:
        vb = pd.read_csv(PASTA / "verba.csv")
    except (FileNotFoundError, pd.errors.EmptyDataError):
        return None
    return vb if len(vb) else None


def verba():
    """Verba Indenizatória: tipo de despesa × mês, por vereador e ano (o ano corrente é baixado de novo). Quando a página
    de um ano ou de um vereador dá erro, ficam as linhas que já estavam gravadas (o erro vai para verba_erros.csv)."""
    ate = comum.ultimo_mes_fechado()
    antes = _ler_verba()
    antes = antes if antes is not None else pd.DataFrame(columns=["ano", "mes", "token", "nome", "tipo", "apresentado", "valor"])
    linhas, erros = [], []

    def manter(ano, token=None):
        g = antes[(antes.ano == ano) & ((antes.token.astype(str) == str(token)) if token is not None else True)]
        linhas.extend(g.to_dict("records"))
    for ano in range(INICIO // 100, ate // 100 + 1):
        dias = 5 if ano == ate // 100 else None
        try:
            lista = (_pedir(f"{TRANSP}/verba-indenizatoria/{ano}", C / f"verba_lista_{ano}.json", dias).get("_vereadores") or {}).get("data") or []
        except TempoEsgotado:
            raise
        except Exception as e:  # noqa: BLE001 — a página do ano fora do ar: segue com os outros anos
            log(f"  Recife: a lista da verba de {ano} não abriu ({e})")
            erros.append({"ano": ano, "token": "", "nome": ""})
            manter(ano)
            continue
        for v in lista:
            try:
                d = _pedir(f"{TRANSP}/verba-indenizatoria/{ano}/formdata", C / f"verba_{ano}_{v['token']}.json", dias, params={"codVereador": v["token"]})
            except TempoEsgotado:
                raise
            except Exception as e:  # noqa: BLE001 — a página de um vereador pode dar erro no site da Câmara
                log(f"  Recife: verba de {v['title']} em {ano} não abriu ({e})")
                erros.append({"ano": ano, "token": v["token"], "nome": v["title"].strip()})
                manter(ano, v["token"])
                continue
            dados = d.get("data") or {}
            totais = {normalizar_nome(t.get("descricao")): t for t in dados.get("totals") or []}
            pago = next((t for k, t in totais.items() if k.startswith("CEAP PAGA")), {})
            apresentado = next((t for k, t in totais.items() if k.startswith("TOTAL APRESENTADO")), {})
            for m in range(1, 13):
                chave = f"valor_{m:02d}"
                ap, pg = _valor(apresentado.get(chave)), _valor(pago.get(chave))
                if not ap and not pg:
                    continue
                fator = pg / ap if ap else 0.0
                for it in dados.get("items") or []:
                    x = _valor(it.get(chave))
                    if x:
                        linhas.append({"ano": ano, "mes": m, "token": v["token"], "nome": v["title"].strip(), "tipo": it["descricao"].strip(),
                                       "apresentado": x, "valor": round(x * fator, 2)})
    PASTA.mkdir(parents=True, exist_ok=True)
    gravar_csv(pd.DataFrame(linhas), PASTA / "verba.csv")
    # registro de erros da consulta (controle, não dado): encolher é bom, troca sem comparar
    pd.DataFrame(erros, columns=["ano", "token", "nome"]).to_csv(PASTA / "verba_erros.csv", index=False)
    log(f"  Recife: verba indenizatória, {len(linhas)} linhas (tipo × mês)")


def presenca(mand):
    """A lista de presença das reuniões de cada vereador da legislatura no e-processo (campo "frequencia" de
    @@vereadores/<id>, as 50 reuniões mais recentes): quem está em exercício está na lista de cada reunião (presente, com
    falta ou com a ausência justificada), quem está licenciado não. Guarda a data de cada reunião da lista (sessoes.csv, que
    junta as leituras de cada semana, porque a consulta só dá as 50 mais recentes), a última de cada um (presenca.csv) e as
    datas de cada mandato da legislatura (exercicio.csv: o suplente tem um mandato por vez que assumiu). Só datas.
    O campo "em_exercicio" do mesmo endereço não é usado: em 19/11/2026 marcava fora vereadores presentes em 17/11/2026
    e dentro um titular sem reunião desde abril.
    Consulta que volta sem nenhuma reunião, sem erro, de quem tinha reuniões na leitura anterior: fica a leitura anterior
    dessa pessoa (a última reunião e os mandatos), porque a lista traz as 50 reuniões mais recentes de cada um, e lista
    vazia não quer dizer licença (o titular sairia do cargo desde a última reunião guardada). presenca.csv guarda até que
    dia a lista de cada um foi lida (`lido_ate`: o dia da leitura, ou o da leitura anterior que ficou): as reuniões de
    depois desse dia não dizem nada sobre essa pessoa (exercicio_oficial e _em_exercicio)."""
    linhas, sessoes, exercicio = [], [], []
    hoje = time.strftime("%Y-%m-%d")
    ler = lambda nome, **k: pd.read_csv(PASTA / nome, **k).fillna("") if (PASTA / nome).exists() else pd.DataFrame()
    pres_antes, ex_antes, mantidos = ler("presenca.csv"), ler("exercicio.csv", dtype=str), []
    for pid in sorted(set(mand.parlamentar.astype(int))):
        verificar_prazo()
        try:
            d = _sessao().get(f"{EPROC}/@@vereadores/{pid}", params={"page_size": 50}, timeout=90, headers={"Accept": "application/json"}).json()
        except TempoEsgotado:
            raise
        except Exception as e:  # noqa: BLE001 — sem a lista de presença, a montagem segue pela folha
            log(f"  Recife: presença de {pid} não lida ({e}); fica a gravada")
            return
        fr = d.get("frequencia") or {}
        datas = [f.get("data_sessao") for f in fr.get("items") or [] if f.get("data_sessao")]
        antes_pid = pres_antes[pres_antes.parlamentar.astype(int) == pid] if len(pres_antes) else pres_antes
        if not datas and len(antes_pid) and str(antes_pid.ultima_reuniao.iloc[0]).strip():
            mantidos.append(pid)  # sem reunião nenhuma agora, com reuniões antes: fica a leitura anterior (sessoes.csv já fica)
            velha = antes_pid.iloc[0]  # lida até o dia da leitura anterior (no arquivo antigo, sem esse dia, a última reunião)
            linhas.append({"parlamentar": pid, "ultima_reuniao": velha.ultima_reuniao, "completa": velha.get("completa", ""),
                           "lido_ate": str(velha.get("lido_ate", "") or "").strip() or str(velha.ultima_reuniao).strip()})
            if len(ex_antes):
                exercicio += [dict(r, parlamentar=pid) for r in ex_antes[ex_antes.parlamentar.astype(int) == pid][
                    ["parlamentar", "inicio", "fim", "natureza"]].to_dict("records")]
            time.sleep(1.5)
            continue
        # completa: a consulta trouxe todas as reuniões da lista dessa pessoa (senão, só as 50 mais recentes)
        linhas.append({"parlamentar": pid, "ultima_reuniao": max(datas) if datas else "",
                       "completa": len(fr.get("items") or []) >= int(fr.get("total") or 0), "lido_ate": hoje})
        sessoes += [{"parlamentar": pid, "data": x} for x in sorted(set(datas)) if x >= f"{INICIO // 100}-{INICIO % 100:02d}-01"]
        exercicio += [{"parlamentar": pid, "inicio": m.get("start") or "", "fim": m.get("end") or "", "natureza": m.get("natureza") or ""}
                      for m in d.get("mandatos") or [] if (m.get("end") or "9999") >= f"{INICIO // 100}-{INICIO % 100:02d}-01"]
        time.sleep(1.5)
    if mantidos:
        log(f"  Recife: consulta sem reunião nenhuma de {len(mantidos)} vereador(es) que tinham reuniões ({', '.join(map(str, mantidos))}); "
            "fica a leitura anterior deles")
    gravar_csv(pd.DataFrame(linhas, columns=["parlamentar", "ultima_reuniao", "completa", "lido_ate"]), PASTA / "presenca.csv")
    arq = PASTA / "sessoes.csv"
    antes = pd.read_csv(arq, dtype={"data": str}) if arq.exists() else pd.DataFrame(columns=["parlamentar", "data"])
    novas = pd.DataFrame(sessoes, columns=["parlamentar", "data"])
    # de cada vereador, as reuniões de antes da mais antiga lida agora ficam como estavam; dali em diante vale a lista de agora
    corte = antes.parlamentar.map(novas.groupby("parlamentar").data.min()).fillna("9999")
    junto = pd.concat([antes[antes.data < corte], novas]).drop_duplicates()
    gravar_csv(junto.sort_values(["data", "parlamentar"]), arq)
    gravar_csv(pd.DataFrame(exercicio, columns=["parlamentar", "inicio", "fim", "natureza"]).sort_values(["parlamentar", "inicio"]),
               PASTA / "exercicio.csv")


def _em_exercicio():
    """(quem esteve nas reuniões das 2 semanas até a última publicada, quem está no arquivo e não esteve), ou None sem o
    arquivo, com a última reunião de mais de 60 dias (a coleta parou) ou com uma contagem fora do esperado. Quem não está
    no arquivo (suplente que entrou depois da leitura) não sai do cargo por isso, nem quem tem a lista lida só até antes
    dessas 2 semanas (`lido_ate`: a consulta de agora voltou vazia e ficou a leitura anterior)."""
    arq = PASTA / "presenca.csv"
    if not arq.exists():
        return None
    df = pd.read_csv(arq).fillna("")
    datas = [d for d in df.ultima_reuniao.astype(str) if d]
    if not datas or not comum.lista_recente(max(datas)):
        log("  Recife: a lista de presença é antiga (ou vazia); vale a folha")
        return None
    from datetime import date, timedelta
    corte = (date.fromisoformat(max(datas)) - timedelta(days=14)).isoformat()
    dentro = {int(r.parlamentar) for r in df.itertuples() if str(r.ultima_reuniao) and str(r.ultima_reuniao) >= corte}
    if not 0.8 * CFG["vagas"] <= len(dentro) <= 1.2 * CFG["vagas"]:
        log(f"  Recife: {len(dentro)} vereadores nas últimas reuniões; vale a folha")
        return None
    lido = {int(r.parlamentar): str(getattr(r, "lido_ate", "") or "") for r in df.itertuples()}
    sem_saber = {p for p, d in lido.items() if d and d < corte and p not in dentro}
    return dentro, set(int(x) for x in df.parlamentar) - dentro - sem_saber


def coletar():
    mand = mandatos()
    folha()
    presenca(mand)
    # verba() NÃO é chamada: congelada por decisão do Jean-François em 27/10/2026 (onde.CONGELADAS["vereadores/recife"]). O servidor
    # da Câmara responde HTTP 500 à consulta da verba de ~14 vereadores em 2025 e ~22 em 2026 desde 20/10/2026, do GitHub e do Mac.
    # O site mostra a verba de 2025 (completa, lida antes); a montagem (abaixo) usa só até VERBA_ATE e ignora verba_erros.csv.


# ---------------------------------------------------------------- montagem
_TIPOS_RECIFE = [(r"ALUGUEL|CONDOM|CELPE|COMPESA|IPTU|INTERNET|ESCRIT", "Escritório (aluguel, contas, internet)"),
                 (r"LOCACAO DE AUTOMOVEL|PECAS", "Aluguel de carro e peças"), (r"PASSAGE|HOSPED|LOCOMOCAO", "Passagens, hospedagem e transporte"),
                 (r"CONSULT|ASSESS|PESQUISA", "Consultorias e assessorias"), (r"MOVEIS|SOFTWARE|EQUIPAMENT", "Móveis, equipamentos e software"),
                 (r"GRAFIC|COPIA", "Serviços gráficos e cópias"), (r"EXPEDIENTE", "Material de escritório"),
                 (r"DIVULG|PUBLICID", "Divulgação do mandato"), (r"COMBUST", "Combustível"), (r"ASSINATURA|JORNA|REVISTA", "Jornais, revistas e assinaturas")]


def _tipo(desc):
    d = normalizar_nome(desc)
    for padrao, nome in _TIPOS_RECIFE:
        if re.search(padrao, d):
            return nome
    return comum.tipo_curto(desc)


def _categorias(valor, funcao, mes):
    """Bruto do mês -> salário (até o subsídio; 1,5× para o presidente) e o resto (13º em dezembro; férias e outros)."""
    base = SUBSIDIO * (1.5 if "PRESIDENTE" == normalizar_nome(funcao) else 1)
    if valor <= base * 1.01:
        return [("salario", valor)]
    if mes == 12:
        return [("salario", base), ("decimo_terceiro", valor - base)]
    return [("salario", base), ("outros_rendimentos", valor - base)]


def exercicio_oficial(linhas_m, fim_dados, exercicio, sessoes, completa, lido_ate=None):
    """Os períodos pela folha (dicts codigo/inicio/fim, fim "" = no cargo) com os dias em exercício que a Câmara publica:
    - o suplente, pelas datas de cada mandato (exercicio.csv: um mandato por vez que assumiu). O mês da folha sem nenhum
      dia de mandato antes do primeiro mandato fica inteiro (a folha só paga o suplente em exercício: o mandato que falta no
      e-processo, como o do Chico Kiko de jan a abr/2025) e vai para os avisos; depois do fim de um mandato, é o pagamento
      da saída (a folha de out/2026 do Douglas Brito, que saiu em 21/09/2026), e o mês sai do período no cargo;
    - o titular (todos os mandatos "Titular", da legislatura inteira), pela lista de presença das reuniões (sessoes.csv):
      entre duas reuniões dele, se houve reunião sem ele na lista, estava fora do exercício (licenciado) do dia seguinte à
      última reunião dele ao dia anterior à reunião em que voltou. Só onde as reuniões dele estão lidas (desde a mais antiga
      guardada; `completa`: todas) e até o dia em que a lista dele foi lida (`lido_ate`): depois da última reunião
      guardada, só contam as reuniões até esse dia (a consulta que voltou vazia não tira o titular do cargo).
    Nenhum mês sem folha é acrescentado e o dinheiro não muda: a folha de cada mês segue com a pessoa.
    Devolve (linhas, quantas pessoas mudaram, avisos)."""
    from calendar import monthrange
    from datetime import date, timedelta
    dia = date.fromisoformat
    fim_de = lambda am: date(am // 100, am % 100, monthrange(am // 100, am % 100)[1])
    limite = fim_de(fim_dados)
    todas = sorted(set(sessoes.data))
    oficial, titular, fora, avisos = {}, {}, {}, []
    for r in exercicio.itertuples():
        if r.inicio:
            oficial.setdefault(int(r.parlamentar), []).append((dia(r.inicio), dia(r.fim) if r.fim else date(9999, 12, 31)))
            titular[int(r.parlamentar)] = titular.get(int(r.parlamentar), True) and r.natureza == "Titular"
    for pid, g in sessoes.groupby("parlamentar"):
        if not titular.get(int(pid)):
            continue
        minhas = sorted(set(g.data))
        janela = todas if completa.get(int(pid)) else [x for x in todas if x >= minhas[0]]
        ate_lido = (lido_ate or {}).get(int(pid)) or "9999"
        janela = [x for x in janela if x <= ate_lido]
        for a, b in zip(minhas, minhas[1:] + [None]):
            if any(a < x and (b is None or x < b) for x in janela):
                fora.setdefault(int(pid), []).append((dia(a) + timedelta(days=1), dia(b) - timedelta(days=1) if b else date(9999, 12, 31)))
    saida, por, mudou = [], {}, 0
    for m in linhas_m:
        por.setdefault(int(m["codigo"]), []).append(m)
    for codigo, ms in por.items():
        if codigo not in oficial:
            saida += ms
            continue
        aberto, antes = any(not m["fim"] for m in ms), set()
        for m in ms:
            d, f = dia(m["inicio"]), min(dia(m["fim"]) if m["fim"] else limite, limite)
            while d <= f:
                antes.add(d)
                d += timedelta(days=1)
        dias, primeiro, sem_mandato = set(), min(a for a, _ in oficial[codigo]), False
        for am in sorted({d.year * 100 + d.month for d in antes}):
            no_mes = {d for d in antes if d.year * 100 + d.month == am}
            if titular[codigo]:
                dias |= {d for d in no_mes if not any(a <= d <= b for a, b in fora.get(codigo, []))}
                continue
            pelo_mandato = {d for d in no_mes if any(a <= d <= b for a, b in oficial[codigo])}
            if not pelo_mandato and max(no_mes) < primeiro:  # antes do primeiro mandato
                avisos.append(f"{codigo}: {am % 100:02d}/{am // 100} pago pela folha, antes do primeiro mandato de suplente no "
                              "e-processo; fica o mês")
                pelo_mandato, sem_mandato = no_mes, True
            elif sem_mandato:  # e no mês em que o primeiro mandato começa, os dias de antes também ficam (no cargo sem parar)
                pelo_mandato |= {d for d in no_mes if d < primeiro}
            # depois do fim de um mandato, o mês sem dia de mandato é o pagamento da saída (Douglas Brito, out/2026): sai
            dias |= pelo_mandato
        mudou += dias != antes
        juntos = []
        for d in sorted(dias):
            if juntos and juntos[-1][1] + timedelta(days=1) == d:
                juntos[-1][1] = d
            else:
                juntos.append([d, d])
        for i, (a, b) in enumerate(juntos):
            ultimo = i == len(juntos) - 1
            saida.append({"codigo": codigo, "inicio": a.isoformat(), "fim": "" if ultimo and aberto and b >= limite else b.isoformat()})
    return saida, mudou, avisos


def montar(tipos):
    if not (PASTA / "mandatos.csv").exists():
        return None
    ate = comum.ultimo_mes_fechado()
    mand = pd.read_csv(PASTA / "mandatos.csv", dtype={"partido": str}).fillna("")
    fv = pd.read_csv(PASTA / "folha_vereadores.csv").fillna("") if (PASTA / "folha_vereadores.csv").exists() else pd.DataFrame(columns=["ano", "mes", "nome", "funcao", "valor"])
    fg = pd.read_csv(PASTA / "folha_gabinetes.csv") if (PASTA / "folha_gabinetes.csv").exists() else pd.DataFrame(columns=["ano", "mes", "lotacao", "pessoas", "custo"])
    fc = pd.read_csv(PASTA / "cargos_gabinetes.csv") if (PASTA / "cargos_gabinetes.csv").exists() else pd.DataFrame(columns=["ano", "mes", "lotacao", "cargo", "pessoas"])
    vb = _ler_verba()
    tse = comum.candidatos_tse("PE", "Recife")
    linhas_v = []
    for r in mand.itertuples():
        t = comum.achar_no_tse(r.nome, tse)
        linhas_v.append({"codigo": int(r.parlamentar), "nome": r.nome, "nome_civil": comum.titulo(t["nome"]) if t is not None else "",
                         "partido": r.partido or (t["partido"] if t is not None else ""), "genero": t["genero"] if t is not None else "",
                         "eleito": "eleito" if str(r.titular) == "True" else "suplente",
                         "pagina": f"https://transparencia.recife.pe.leg.br/legislativo/vereadores/item/{int(r.parlamentar)}", "civil_tse": t["nome"] if t is not None else ""})
    ver = pd.DataFrame(linhas_v)
    sem_tse = [r.nome for r in ver.itertuples() if not r.civil_tse]
    if sem_tse:
        log(f"  Recife: sem nome no TSE: {', '.join(sem_tse)}")

    # folha: nome da folha (abreviado) -> vereador, pelo nome completo do TSE
    def pelocivil_tse(nome):
        achados = [r.codigo for r in ver.itertuples() if r.civil_tse and comum.compativel(nome, r.civil_tse)]
        return achados[0] if len(achados) == 1 else None
    fv = fv[~(((fv.ano * 100 + fv.mes) >= 202502) & fv.valor.round(2).isin(DA_LEGISLATURA_PASSADA))] if len(fv) else fv
    # jan/2025: valores pequenos são acertos da legislatura passada (férias e dias de dezembro), pagos a quem saiu
    fv = fv[~(((fv.ano * 100 + fv.mes) == 202501) & (fv.valor < SUBSIDIO / 2))] if len(fv) else fv
    fv = fv.assign(codigo=fv.nome.map(pelocivil_tse)) if len(fv) else fv.assign(codigo=pd.Series(dtype=float))
    ultimo_folha = int((fv.ano * 100 + fv.mes).max()) if len(fv) else None
    ganha_l, pagos = [], {}
    for r in fv[fv.codigo.notna()].itertuples():
        for c, v in _categorias(float(r.valor), r.funcao, int(r.mes)):
            ganha_l.append({"ano": int(r.ano), "mes": int(r.mes), "codigo": int(r.codigo), "categoria": c, "valor": round(v, 2)})
        if r.valor > 0:
            pagos.setdefault(int(r.codigo), set()).add(int(r.ano) * 100 + int(r.mes))
    fora = sorted(set(fv[fv.codigo.isna() & ((fv.ano * 100 + fv.mes) >= 202502)].nome)) if len(fv) else []
    if fora:
        log(f"  Recife: na folha como vereador e fora da legislatura atual: {', '.join(fora)}")
    ganha = pd.DataFrame(ganha_l, columns=["ano", "mes", "codigo", "categoria", "valor"])
    # no cargo: os meses pagos como vereador
    # hoje no cargo: só quem está nas reuniões da Câmara (presenca.csv). O titular licenciado continua na folha: o
    # período segue aberto e ele não conta como no cargo (fora_hoje); o suplente fora das reuniões saiu no último mês pago
    # (em out/2026, 41 no cargo para 39 cadeiras)
    presenca_ = _em_exercicio()
    dentro, fora_lista = presenca_ if presenca_ else (None, set())
    linhas_m, fora_hoje = [], []
    for r in ver.itertuples():
        fora = int(r.codigo) in fora_lista
        suplente = r.eleito == "suplente"
        periodos = comum.periodos_de_meses(pagos.get(r.codigo, set()), ultimo_folha or ate, aberto=not (fora and suplente))
        if fora and not suplente and periodos and not periodos[-1][1]:
            fora_hoje.append(int(r.codigo))
        for de, fim in periodos:
            linhas_m.append({"codigo": r.codigo, "inicio": de, "fim": fim})
    # os dias em exercício que a Câmara publica (os mandatos de cada suplente e a lista de presença das reuniões)
    oficial = 0
    if (PASTA / "exercicio.csv").exists() and (PASTA / "sessoes.csv").exists():
        ex = pd.read_csv(PASTA / "exercicio.csv", dtype=str).fillna("")
        se = pd.read_csv(PASTA / "sessoes.csv", dtype={"data": str})
        pr = pd.read_csv(PASTA / "presenca.csv").fillna("") if (PASTA / "presenca.csv").exists() else pd.DataFrame(columns=["parlamentar"])
        completa = {int(r.parlamentar): str(getattr(r, "completa", "")) == "True" for r in pr.itertuples()}
        lido = {int(r.parlamentar): str(getattr(r, "lido_ate", "") or "") for r in pr.itertuples()}
        linhas_m, oficial, avisos = exercicio_oficial(linhas_m, ultimo_folha or ate, ex, se, completa, lido)
        log(f"  Recife: {oficial} vereadores com os dias no cargo pelos mandatos e pela lista de presença")
        for a in avisos:
            log(f"  Recife: {a}")
    if dentro is not None and (ultimo_folha or ate):
        voltaram = comum.voltou_sem_folha(linhas_m, dentro & set(int(c) for c in ver.codigo), ultimo_folha or ate)
        if voltaram:
            log(f"  Recife: nas reuniões e sem a folha do último mês (no cargo desde o mês seguinte): {voltaram}")
    mandatos_df = pd.DataFrame(linhas_m, columns=["codigo", "inicio", "fim"])

    # gabinetes: "VER. KARI SANTOS" -> nome parlamentar; "VER. ROMERO JATOBA CAVALCANTI NETO" -> nome completo
    def achar_gabinete(lot):
        chave = comum.chave_nome(re.sub(r"^VER\.?\s*", "", lot.strip(), flags=re.I))
        palavras = set(chave.split())
        achados = [r.codigo for r in ver.itertuples()
                   if comum.chave_nome(r.nome) == chave or (r.civil_tse and comum.compativel(chave, r.civil_tse))
                   or (palavras and palavras <= set(comum.chave_nome(f"{r.nome} {r.civil_tse}").split()))]
        return achados[0] if len(set(achados)) == 1 else None
    lot_cod = {lot: achar_gabinete(lot) for lot in set(fg.lotacao) | set(fc.lotacao)}
    sem = sorted(l for l, c in lot_cod.items() if c is None)
    if sem:
        log(f"  Recife: gabinetes sem vereador identificado: {', '.join(sem)}")
    equipe = fg.assign(codigo=fg.lotacao.map(lot_cod))
    equipe = equipe[equipe.codigo.notna()].groupby(["ano", "mes", "codigo"])[["pessoas", "custo"]].sum().reset_index().astype({"codigo": int})
    cargos = fc.assign(codigo=fc.lotacao.map(lot_cod))
    cargos = cargos[cargos.codigo.notna()].groupby(["codigo", "cargo"]).pessoas.sum().reset_index().astype({"codigo": int})

    # verba: nome da lista da verba ("Alcides Teixeira") -> nome parlamentar ("Alcides Teixeira Neto")
    def pelo_nome(nome):
        k = comum.chave_nome(nome)
        exato = [r.codigo for r in ver.itertuples() if comum.chave_nome(r.nome) == k]
        if exato:
            return exato[0]
        p = set(k.split())
        achados = [r.codigo for r in ver.itertuples() if p <= set(comum.chave_nome(f"{r.nome} {r.civil_tse}").split())
                   or set(comum.chave_nome(r.nome).split()) <= p]
        return achados[0] if len(set(achados)) == 1 else None
    despesas = None
    if vb is not None and len(vb):
        vb = vb.assign(codigo=vb.nome.map(pelo_nome), tipo=vb.tipo.map(_tipo), fornecedor="", cnpj_cpf="")
        sem_v = sorted(set(vb[vb.codigo.isna()].nome))
        if sem_v:
            log(f"  Recife: na verba e não na legislatura: {', '.join(sem_v)}")
        despesas = vb[vb.codigo.notna()].astype({"codigo": int})[["ano", "mes", "codigo", "tipo", "fornecedor", "cnpj_cpf", "valor"]]
    ultimo = min(ate, ultimo_folha or ate)
    ultimo_eq = f"{int(fc.mes.iloc[0]):02d}/{int(fc.ano.iloc[0])}" if len(fc) else ""
    notas, verba_fora = list(CFG["notas"]), []
    # verba congelada (onde.CONGELADAS): só entra a de VERBA_ATE e antes, que foi lida inteira; verba_erros.csv (registro dos erros
    # de uma consulta que não roda mais) não conta. Os anos seguintes ficam de fora para todos, para não comparar vereadores com e
    # sem a verba.
    verba_fora = [str(a) for a in range(VERBA_ATE // 100 + 1, ate // 100 + 1)]
    if despesas is not None:
        despesas = despesas[despesas.ano <= VERBA_ATE // 100]
    if verba_fora:
        notas.append(f"A consulta da verba indenizatória no servidor da Câmara do Recife retorna erro desde 20/10/2026 e a coleta da verba "
                     f"está parada. A verba mostrada vai até {VERBA_ATE % 100:02d}/{VERBA_ATE // 100}; a de {', '.join(verba_fora)} não é "
                     "mostrada, para não comparar vereadores com e sem a verba.")
    # manter_pagos: o suplente que ficou só uns dias no cargo (George Bastos, 2 dias em fev/2026) continua no site com o que a
    # folha pagou; oc_por_dia: a conferência conta dia a dia (os mandatos e as reuniões dão o dia de cada troca)
    cfg = dict(CFG, ultimo_mes=ultimo, equipe_em=ultimo_eq, notas=notas, verba_fora=verba_fora, fora_hoje=fora_hoje,
               lista_oficial=dentro is not None, manter_pagos=bool(oficial), oc_por_dia=bool(oficial))  # a presença nas reuniões
    return comum.montar(cfg, tipos, ver.drop(columns=["civil_tse"]), mandatos_df, ganha=ganha, despesas=despesas, equipe=equipe, cargos=cargos)
