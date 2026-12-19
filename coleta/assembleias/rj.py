"""Assembleia Legislativa do Rio de Janeiro (Alerj): deputado estadual por deputado estadual.

Fontes:
- DOCIGP (Descentralização Orçamentária de Custeio Individualizado para Gabinete Parlamentar), o portal de transparência
  da verba indenizatória: https://docigp.alerj.rj.gov.br/transparencia. Desde dez/2026 a página é feita de componentes
  Livewire: cada clique (deputado, mês) é um POST em /livewire-.../update com o estado do componente ("snapshot", assinado
  pelo servidor) e devolve o HTML da tabela seguinte. O robô faz os mesmos pedidos que a página faz ao clicar (classe
  _Docigp): a lista de deputados, o orçamento mensal de cada um (valor do mês e quantos lançamentos) e os lançamentos de
  cada mês (data, centro de custo, fornecedor, CNPJ, valor). O número do documento fiscal não aparece mais na tabela. Os
  números dos deputados e dos orçamentos são os mesmos da API antiga (/api/v1, que responde 500 desde dez/2026). O
  robots.txt do DOCIGP tem "Disallow: /", que é uma convenção e não lei (verba de agente público, que a LAI manda
  publicar): lemos com 0,5 s entre os pedidos (util.PAUSAS, README). O servidor não manda o certificado intermediário
  (util.CADEIA_INCOMPLETA).
- Subsídio: Lei 11.074/2025 (R$ 34.774,64), pela tabela de remuneração da Alerj.
- Quem está no cargo hoje e o partido de hoje: a página "Quem são" do site da Alerj (www.alerj.rj.gov.br/Deputados/QuemSao,
  sem robots.txt); o partido do DOCIGP está desatualizado (ainda tem DEM, PSL, PHS): para quem saiu, vale o da eleição de 2022.
- Nome completo, gênero e eleito/suplente: TSE (eleição de 2022).
Desde quando: os meses com orçamento no DOCIGP; para quem está em exercício hoje, também os meses depois do último publicado
(prestação ainda em análise), com a verba desses meses fora da média ("va" de cada pessoa).

Congelada de 17 a 18/12/2026 (onde.CONGELADAS), até o robô ler a página nova. Na troca (18/12/2026), os 1.256 meses lidos
pelas duas formas foram comparados: 1.245 iguais, centavo a centavo; nos outros 11, a própria Alerj acrescentou ou corrigiu
lançamentos depois (conferido na página). Quem recebe como pessoa física (diárias) fica com a marca "PF", e não vazio.
"""
import json
import re
import time

import pandas as pd

from ..config import DADOS
from ..prefeituras.comum import feminino
from ..util import TempoEsgotado, _sessao, dormir, gravar_csv, log, normalizar_nome, verificar_prazo
from ..vereadores import comum as vc
from . import comum

UF = "RJ"
COD = comum.CODIGOS_UF[UF]
INICIO = 202502
DOCIGP = "https://docigp.alerj.rj.gov.br"
PAGINA = f"{DOCIGP}/transparencia"
PASTA = DADOS / "assembleias" / "rj"
QUEM_SAO = "https://www.alerj.rj.gov.br/Deputados/QuemSao"
CFG = {
    "cod": COD, "n": "Rio de Janeiro", "uf": UF, "casa": "Assembleia Legislativa do Rio de Janeiro", "vagas": 70, "inicio": INICIO,
    "id_prefixo": "est", "k": "e", "cargo": ("Deputada estadual", "Deputado estadual"),
    "subsidio": [[202502, 34774.64]],
    "salario_nota": ("Subsídio fixado em lei (Lei 11.074/2025), proporcional aos meses no cargo. O período começa em fev/2025. "
                     "O 13º e outros pagamentos não aparecem aqui."),
    "verba_nome": "Verba indenizatória (DOCIGP)",
    "verba_regra": "Valor mensal por gabinete para custeio do mandato (Ato N/MD/641/2019), com os lançamentos publicados um a um.",
    "verba_notas": ["Entram os lançamentos de débito publicados no DOCIGP (o saldo que passa de um mês para o outro, os créditos e a devolução do saldo não gasto não).",
                    "O DOCIGP publica o mês de cada gabinete depois da análise da prestação de contas: o site vai até o último mês em que pelo menos 80% dos gabinetes já foram publicados."],
    "pagina": "https://www.alerj.rj.gov.br/Deputados",
    "notas": ["Quem está no cargo hoje: a lista de deputados em exercício do site da Alerj. Desde quando: os meses com orçamento no DOCIGP "
              "(o mês com orçamento zero não conta). Para quem está em exercício, os meses depois do último publicado no DOCIGP "
              "(a prestação ainda não saiu) contam como meses no cargo, e a verba desses meses aparece como não publicada, fora da "
              "média; não contam os meses em que um suplente do mesmo partido ocupava a cadeira.",
              "Partido: o do site da Alerj; para quem saiu, o da eleição de 2022 (TSE)."],
    "fontes": {"verba": PAGINA, "subsidio": "https://transparencia.alerj.rj.gov.br/section/report/62"},
}
def _quem_sao():
    """{id do perfil no site da Alerj: {"partido", "nome"}} dos deputados em exercício hoje."""
    import html
    import re
    t = _sessao().get(QUEM_SAO, timeout=60).text
    saida = {}
    for bloco in re.split(r'class="controle_deputado[^"]*"', t)[1:]:
        m = re.search(r"/Deputados/PerfilDeputado/(\d+)", bloco)
        p = re.search(r'class="partido">\s*([^<]*?)\s*<', bloco)
        n = re.search(r'class="nome"><a[^>]*>\s*([^<]*?)\s*<', bloco)
        if m:
            saida[int(m.group(1))] = {"partido": html.unescape(p.group(1)).strip() if p else "", "nome": html.unescape(n.group(1)).strip() if n else ""}
    return saida


# Centros de custo do DOCIGP (Ato N/MD/641/2019), com o nome inteiro, como a API antiga dava: a página nova corta os
# nomes longos ("Divulgação de sua atividade parlamentar, respeitadas as veda...").
CENTROS = {
    "I": "Passagens aéreas e terrestres",
    "II": "Serviços e produtos postais previstos nos contratos celebrados pela Assembleia Legislativa, vedadas as aquisições de selos e remessas de cartões postais",
    "III": "Manutenção do Gabinete Parlamentar e de Escritórios de Apoio à Atividade Parlamentar",
    "III.a": "Locação de imóveis", "III.b": "Condomínio", "III.c": "IPTU e seguro contra incêndio",
    "III.d": "Serviços de energia elétrica, água e esgoto",
    "IV": "Custeio de despesas vinculadas ao Gabinete Parlamentar e aos Escritórios de Apoio à Atividade Parlamentar",
    "IV.a": "Locação de móveis e equipamentos", "IV.b": "Material de expediente e suprimentos de informática",
    "IV.c": "Acesso à internet", "IV.d": "Assinatura de TV a cabo ou similar",
    "IV.e": "Locação ou aquisição de licença de uso de software", "IV.g": "Assinatura de publicações",
    "IX": "Participação do Parlamentar em cursos, palestras, seminários, simpósios, congressos ou eventos congêneres, realizados por instituição especializada",
    "VI.a": "Locação ou fretamento de veículos automotores",
    "VI.b": "Serviços de táxi, STIP, transportes públicos, pedágio e estacionamento",
    "VII": "Combustíveis e lubrificantes",
    "VIII": "Divulgação de sua atividade parlamentar, respeitadas as vedações de leis eleitorais",
    "VIII.a": "Serviços gráficos", "VIII.b": "Criação de conteúdo digital", "VIII.c": "Impulsionamento de mídias",
    "VIII.d": "Assessoria de imprensa e comunicação", "VIII.e": "Monitoramento da atividade parlamentar em redes sociais",
    "X": "Diárias para Parlamentar e seus assessores", "4": "Devolução de saldo",
}


class _Expirou(Exception):
    """A sessão da página expirou (HTTP 419): abrir a página de novo."""


def _texto(h):
    """Texto de um pedaço de HTML (sem tags nem comentários, espaços juntados)."""
    import html
    return " ".join(html.unescape(re.sub(r"<!--.*?-->|<[^>]+>", " ", h, flags=re.S)).split())


def _reais(t):
    """'R$ -6.300,00' -> -6300.0"""
    t = re.sub(r"[^\d,\-]", "", t or "")
    return float(t.replace(",", ".")) if t not in ("", "-") else 0.0


def _linhas(h, chave):
    """[(número, [células da linha])] das linhas de uma tabela da página (wire:key="<chave>-<número>")."""
    saida = []
    for pedaco in re.split(rf'wire:key="{chave}-', h)[1:]:
        num = pedaco.split('"', 1)[0]
        corpo = pedaco[:pedaco.find("</tr>")]
        if num.isdigit():
            saida.append((int(num), re.findall(r"<td[^>]*>(.*?)</td>", corpo, flags=re.S)))
    return saida


class _Docigp:
    """A página de transparência do DOCIGP, componente por componente (Livewire), com os pedidos que ela mesma faz ao
    clicar num deputado e num mês. Cada componente vem com o estado assinado pelo servidor ("snapshot"), que volta em
    cada pedido; a sessão (cookie e token da página) é a da _sessao() deste fio."""

    def __init__(self):
        self.abrir()

    def abrir(self):
        import html
        verificar_prazo()
        r = _sessao().get(PAGINA, timeout=60)
        r.raise_for_status()
        t = r.text
        self.token = re.search(r'<meta name="csrf-token" content="([^"]+)"', t).group(1)
        self.uri = html.unescape(re.search(r'data-update-uri="([^"]+)"', t).group(1))
        self.inicial = {}
        for m in re.finditer(r'wire:snapshot="([^"]*)"', t):
            s = html.unescape(m.group(1))
            self.inicial[json.loads(s)["memo"]["name"]] = s
        if not {"entries.index", "entries.congressmen.table"} <= set(self.inicial):
            raise RuntimeError("a página de transparência do DOCIGP mudou: não tem mais os componentes entries.index e "
                               "entries.congressmen.table")
        legs = re.search(r'wire:model\.live="legislatureId"[^>]*>(.*?)</select>', t, flags=re.S)
        legs = [int(x) for x in re.findall(r'<option value="(\d+)"', legs.group(1))] if legs else []
        self.leg = max(legs) if legs else json.loads(self.inicial["entries.congressmen.table"])["data"]["legislatureId"]

    def chamar(self, snap, metodo=None, params=(), updates=None):
        """Um pedido a um componente: devolve (novo snapshot, efeitos), com o HTML novo em efeitos["html"]."""
        corpo = {"_token": self.token, "components": [{"snapshot": snap, "updates": updates or {},
                                                       "calls": [{"method": metodo, "params": list(params), "metadata": {}}] if metodo else []}]}
        for tentativa in range(3):
            verificar_prazo()
            try:
                r = _sessao().post(self.uri, json=corpo, timeout=120, headers={"X-Livewire": "1", "Referer": PAGINA})
                if r.status_code == 419:
                    raise _Expirou()
                r.raise_for_status()
                c = r.json()["components"][0]
                return c["snapshot"], c.get("effects") or {}
            except (TempoEsgotado, _Expirou):
                raise
            except Exception:
                if tentativa == 2:
                    raise
                dormir(15)

    def filho(self, h, nome, n=None):
        """O HTML de um componente que a página carrega depois (x-intersect: __lazyLoad), com até 250 linhas por página
        (a página mostra 10; o pedido de 250 só é feito quando `n`, o número de linhas esperado, passa de 10)."""
        import html
        m = re.search(r'wire:snapshot="([^"]*)"[^>]*?wire:name="' + re.escape(nome) + r'"[^>]*?x-intersect="\$wire\.__lazyLoad\(&#039;([^&]+)&#039;\)"', h)
        if not m:
            raise RuntimeError(f"a página do DOCIGP não trouxe a tabela {nome}")
        snap, ef = self.chamar(html.unescape(m.group(1)), "__lazyLoad", [m.group(2)])
        if n is None or n > 10:
            snap, ef = self.chamar(snap, updates={"pageSize": 250})
        return ef.get("html", "")

    def deputados(self):
        """[{id, nome, nome_completo}] de todos os deputados da legislatura atual que aderiram ao DOCIGP."""
        import html
        _, ef = self.chamar(self.inicial["entries.congressmen.table"], updates={"pageSize": 250})
        saida = []
        for num, tds in _linhas(ef.get("html", ""), "congressman-table-row"):
            bloco = tds[0] if tds else ""
            nome = re.search(r"<div>\s*([^<]*?)\s*</div>", bloco)
            completo = re.search(r"<small[^>]*>\(([^<]*)\)</small>", bloco)
            nome = " ".join(html.unescape(nome.group(1) if nome else "").split())
            saida.append({"id": num, "nome": nome, "nome_completo": " ".join(html.unescape(completo.group(1)).split()) if completo else nome})
        return saida

    def orcamentos(self, dep):
        """(snapshot do componente principal com o deputado escolhido, [{orcamento, mes "AAAA-MM", valor_mes, n}])."""
        snap, ef = self.chamar(self.inicial["entries.index"], "__dispatch",
                               ["selectCongressmanWithLegislature", {"congressmanId": dep, "legislatureId": self.leg}])
        h = self.filho(ef.get("html", ""), "entries.congressman-budgets.table")
        saida = []
        for num, tds in _linhas(h, "budget"):
            c = [_texto(x) for x in tds]
            m = re.fullmatch(r"(\d{4}) / (\d{2})", c[0]) if c else None
            if m and len(c) >= 5:
                # colunas: mês, valor de referência, %, valor do mês (o "solicitado", que é o que a API antiga dava), lançamentos
                saida.append({"orcamento": num, "mes": f"{m.group(1)}-{m.group(2)}", "valor_mes": _reais(c[3]),
                              "n": int(c[4]) if c[4].isdigit() else None})
        return snap, saida

    def lancamentos(self, snap, orc, n=None):
        """Os lançamentos de um mês (orçamento) do deputado escolhido em `snap` (ver _entradas)."""
        _, ef = self.chamar(snap, "__dispatch", ["selectCongressmanBudget", {"congressmanBudgetId": orc}])
        saida = _entradas(self.filho(ef.get("html", ""), "entries.table", n))
        if n is not None and len(saida) != n:
            raise RuntimeError(f"orçamento {orc}: a tabela mostra {len(saida)} lançamentos, e o orçamento diz {n}")
        return saida


def _entradas(h):
    """Linhas da tabela de lançamentos: [{lancamento, data, objeto, codigo_centro, centro_custo, fornecedor, cnpj_cpf, valor}]
    (valor como a página mostra: gasto é negativo). A página mostra o CPF inteiro de quem recebe como pessoa física
    (diárias do deputado e dos assessores): ele vira a marca "PF" aqui mesmo e não sai desta função."""
    saida = []
    for num, tds in _linhas(h, "entries-table-row"):
        if len(tds) < 5:
            continue
        obj, _, centro = tds[1].partition("<br")
        cod, _, nome_c = _texto(re.sub(r"^[^>]*>", "", centro, count=1)).partition(" - ")
        if nome_c.endswith("...") and cod.strip() in CENTROS:  # a página corta os nomes longos
            nome_c = CENTROS[cod.strip()]
        forn, _, doc = tds[2].partition("<span")
        saida.append({"lancamento": num, "data": _texto(tds[0]), "objeto": _texto(obj), "codigo_centro": cod.strip(),
                      "centro_custo": nome_c.strip(), "fornecedor": _texto(forn),
                      "cnpj_cpf": _so_cnpj(_texto(re.sub(r"^[^>]*>", "", doc, count=1))), "valor": _reais(_texto(tds[4]))})
    return saida


def _so_cnpj(doc):
    """Só o CNPJ (empresa) é guardado; o CPF de quem é pessoa física não, nem mascarado (regra do projeto): no lugar dele,
    a marca "PF" (vereadores.comum.mascarar), para o site mostrar "Pessoa física" e não o nome."""
    d = re.sub(r"\D", "", doc or "")
    return d if len(d) == 14 else (vc.PF if len(d) == 11 or "*" in (doc or "") else "")


def coletar(tudo=False):
    """tudo: lê de novo os lançamentos de todos os meses (na troca da API pela página, em 18/12/2026, para a base ficar toda
    com o que a página mostra hoje); sem isso, só os meses novos, os que mudaram de número de lançamentos e, uma vez por
    semana, os dos últimos 75 dias."""
    PASTA.mkdir(parents=True, exist_ok=True)
    portal = _Docigp()
    deps = portal.deputados()
    if len(deps) < 65:
        raise RuntimeError(f"a lista de deputados do DOCIGP veio com {len(deps)} nomes (eram 91 em dez/2026)")
    arq_d = PASTA / "deputados.csv"
    antigos = pd.read_csv(arq_d, dtype=str).fillna("") if arq_d.exists() else pd.DataFrame(columns=["id", "partido", "com_mandato", "id_alerj"])
    ant = {int(r.id): r for r in antigos.itertuples()}
    # quem está no cargo hoje e o partido de hoje: a página "Quem são" do site da Alerj (os 70 em exercício). O id do
    # perfil no site é o remote_id da API antiga do DOCIGP, guardado em deputados.csv (id_alerj); para quem não tem, vale
    # o nome (igual, ou todas as palavras do nome do site no nome completo).
    hoje = _quem_sao()
    remoto = {i: int(float(r.id_alerj)) for i, r in ant.items() if str(r.id_alerj).strip()}
    sem_id = {i: h for i, h in hoje.items() if i not in set(remoto.values())}

    def _no_site(d):
        if remoto.get(d["id"]) in hoje:
            return remoto[d["id"]]
        nomes = {normalizar_nome(d["nome"]), normalizar_nome(d["nome_completo"])}
        for i, h in sem_id.items():
            n = normalizar_nome(h["nome"])
            if n in nomes or set(n.split()) <= set(normalizar_nome(d["nome_completo"]).split()):
                return i
        return None
    linhas = []
    for d in deps:
        i = _no_site(d)
        a = ant.get(d["id"])
        linhas.append({"id": d["id"], "nome": d["nome"], "nome_completo": d["nome_completo"],
                       "partido": (hoje.get(i) or {}).get("partido") or (a.partido if a is not None else ""),
                       "com_mandato": (a.com_mandato if a is not None and a.com_mandato != "" else 1),
                       "id_alerj": i or remoto.get(d["id"], ""), "em_exercicio": int(i is not None)})
    gravar_csv(pd.DataFrame(linhas).sort_values("nome"), arq_d)
    if sum(x["em_exercicio"] for x in linhas) < 65:
        log(f"Alerj: só {sum(x['em_exercicio'] for x in linhas)} deputados em exercício achados no DOCIGP (o site tem {len(hoje)}); confira")
    # orçamentos (um por deputado e mês) e os lançamentos de cada um
    arq_o, arq_l, arq_q = PASTA / "orcamentos.csv", PASTA / "lancamentos.csv", PASTA / "orcamentos_lidos.csv"
    orc_antigo = pd.read_csv(arq_o) if arq_o.exists() else pd.DataFrame(columns=["orcamento", "deputado", "mes", "lido_em"])
    lan = pd.read_csv(arq_l, dtype={"cnpj_cpf": str, "documento": str}) if arq_l.exists() else pd.DataFrame(columns=["orcamento"])
    lido = {int(b): str(d) for b, d in zip(orc_antigo.orcamento, orc_antigo.lido_em) if isinstance(d, str) and d}
    n_lido = ({int(b): int(n) for b, n in zip(orc_antigo.orcamento, orc_antigo.lancamentos) if pd.notna(n) and str(n) != ""}
              if "lancamentos" in orc_antigo.columns else {})
    periodo = ({int(o.deputado): (o.inicio, o.fim) for o in orc_antigo.fillna("").itertuples()}
               if "inicio" in orc_antigo.columns else {})
    semana = time.strftime("%Y-%m-%d", time.localtime(time.time() - 6 * 86400))
    recente = time.strftime("%Y-%m", time.localtime(time.time() - 75 * 86400))
    lidos_dep = {int(a): str(b) for a, b in pd.read_csv(arq_q).values} if arq_q.exists() else {}
    orcs = [o for o in orc_antigo.drop(columns=["lido_em"], errors="ignore").to_dict("records")
            if str(o["mes"]).replace("-", "").isdigit() and int(str(o["mes"]).replace("-", "")) >= INICIO]
    pendentes = {int(o["orcamento"]) for o in orcs if int(o["orcamento"]) not in lido}
    novos, feitos = [], set()

    def um_deputado(dep):
        """Os orçamentos do deputado desde INICIO e os lançamentos dos meses que faltam ou mudaram."""
        snap, bs = portal.orcamentos(dep)
        bs = [b for b in bs if int(b["mes"].replace("-", "")) >= INICIO]
        meses = []
        for b in bs:
            o = b["orcamento"]
            if not tudo and o in lido and n_lido.get(o, b["n"]) == b["n"] and not (lido[o] < semana and b["mes"] >= recente):
                continue
            meses.append((o, dep, portal.lancamentos(snap, o, b["n"]) if b["n"] else []))
        return bs, meses
    try:
        for d in deps:
            dep = d["id"]
            if str(lidos_dep.get(dep, "")) >= semana and not any(int(o["deputado"]) == dep and int(o["orcamento"]) in pendentes for o in orcs):
                continue  # lido nesta semana (a coleta continua de onde parou)
            try:
                bs, meses = um_deputado(dep)
            except _Expirou:  # a sessão da página expirou: abre de novo e refaz o deputado
                portal.abrir()
                bs, meses = um_deputado(dep)
            ini, fim = periodo.get(dep, ("", ""))
            orcs = [o for o in orcs if int(o["deputado"]) != dep] + [
                {"orcamento": b["orcamento"], "deputado": dep, "mes": b["mes"], "valor_mes": b["valor_mes"], "publicado": 1,
                 "inicio": ini, "fim": fim} for b in bs]
            novos += meses
            feitos |= {o for o, _, _ in meses}
            lidos_dep[dep] = time.strftime("%Y-%m-%d")
    finally:
        hoje_ = time.strftime("%Y-%m-%d")
        if novos:
            velhos = lan[lan.orcamento.isin(feitos)] if len(lan) else lan
            if len(lan):
                lan = lan[~lan.orcamento.isin(feitos)]
            # o número do documento fiscal não aparece mais na página: fica o que a API antiga deu, se o lançamento é o mesmo
            doc_antigo = {}
            for v in (velhos.fillna("").itertuples() if len(velhos) else []):
                doc_antigo.setdefault((int(v.orcamento), v.data, round(float(v.valor), 2), str(v.cnpj_cpf) or vc.PF), []).append(str(v.documento))
            linhas_l = []
            for o, dep, es in novos:
                for e in es:
                    if e["valor"] >= 0:
                        continue  # crédito do mês: não é gasto
                    cnpj = e["cnpj_cpf"]
                    docs = doc_antigo.get((o, e["data"], round(-e["valor"], 2), cnpj)) or [""]
                    linhas_l.append({"orcamento": o, "deputado": dep, "data": e["data"], "centro_custo": e["centro_custo"],
                                     "codigo_centro": e["codigo_centro"], "objeto": e["objeto"], "fornecedor": e["fornecedor"],
                                     "cnpj_cpf": cnpj, "documento": docs.pop(0), "valor": round(-e["valor"], 2)})
            novos_df = pd.DataFrame(linhas_l)
            lan = pd.concat([lan, novos_df]) if len(novos_df) else lan
            ordem = [c for c in ("deputado", "orcamento", "data") if c in lan.columns]
            if gravar_csv(lan.sort_values(ordem) if ordem else lan, arq_l):  # o vazio também passa pela comparação
                for o, _, es in novos:  # os orçamentos só contam como lidos se os lançamentos foram gravados
                    lido[o] = hoje_
                    n_lido[o] = len(es)
        if orcs:
            orc = pd.DataFrame(orcs)
            orc["lancamentos"] = [n_lido.get(int(b), "") if int(b) in lido else "" for b in orc.orcamento]
            if gravar_csv(orc.assign(lido_em=orc.orcamento.map(lambda b: lido.get(int(b), ""))).sort_values(["deputado", "mes"]), arq_o):
                gravar_csv(pd.DataFrame(sorted(lidos_dep.items()), columns=["deputado", "lido_em"]), arq_q)
        log(f"  Alerj: {len(deps)} deputados, {len(orcs)} orçamentos mensais; lançamentos de {len(novos)} meses lidos agora")


_TIPOS = [(r"COMBUST", "Combustível"), (r"VE[IÍ]CULO|FRETAMENTO", "Aluguel de carros"), (r"IMPULSION|M[IÍ]DIA", "Conteúdo para internet e redes sociais"),
          (r"DIVULGA|PUBLICIDADE", "Divulgação do mandato"), (r"CONSULTORIA|ASSESSORIA|PESQUISA|T[EÉ]CNIC", "Consultorias e assessorias"),
          (r"M[OÓ]VEIS|EQUIPAMENTO", "Aluguel de móveis e equipamentos"), (r"IM[OÓ]VE|ESCRIT[OÓ]RIO|CONDOM", "Escritório (aluguel e contas)"),
          (r"TELEF|INTERNET", "Telefone e internet"), (r"MATERIA", "Material de escritório"), (r"HOSPEDA|DI[AÁ]RIA", "Hospedagem e diárias"),
          (r"PASSAGE|A[EÉ]RE", "Passagens"), (r"ALIMENTA|REFEI", "Alimentação"), (r"GR[AÁ]FIC|IMPRESS", "Material gráfico (arte e impressão)")]


def _tipo(t):
    import re
    u = normalizar_nome(t)
    for rx, nome in _TIPOS:
        if re.search(rx, u):
            return nome
    return vc.tipo_curto(t)


def _meses_dos_periodos(per, ultimo):
    """[(inicio, fim)] (AAAA-MM-DD, fim "" = no cargo) -> (meses AAAAMM cobertos até `ultimo`, se o último fica aberto)."""
    ms, aberto = set(), False
    for i, f in per:
        m, fim = int(i[:7].replace("-", "")), (int(f[:7].replace("-", "")) if f else ultimo)
        aberto = aberto or not f
        while m <= fim:
            ms.add(m)
            m = vc.mes_seguinte(m)
    return ms, aberto


def _corridas(meses):
    """Meses AAAAMM -> listas de meses seguidos."""
    saida = []
    for m in sorted(meses):
        if saida and vc.mes_seguinte(saida[-1][-1]) == m:
            saida[-1].append(m)
        else:
            saida.append([m])
    return saida


def _ocupados(linhas, inicio):
    """{codigo: meses em que um suplente ocupava a cadeira dele}. O suplente (eleição de 2022) que passa a ter verba no
    DOCIGP depois do começo do período entra na cadeira de alguém do mesmo partido de 2022 que teve verba nos dois meses
    antes da chegada (ou no próprio mês) e não tem no mês seguinte a ela. Com mais de um assim, vale primeiro quem não está
    em exercício hoje (saiu de vez) e depois quem teve verba até mais tarde. Fabiani Vasconcellos (Agir, verba de jul a
    set/2026) ocupou a cadeira de Julio Rocha (Agir, verba até jun/2026, em exercício de novo em dez/2026); Wellington José
    (Podemos, desde jun/2026), a de Thiago Rangel (Podemos, verba até abr/2026), e não a de Arthur Monteiro (Podemos, sem
    mês publicado desde fev/2026). Os meses com verba da própria pessoa nunca saem."""
    bloq = {}
    for s, x in linhas.items():
        if x["eleito"] != "suplente" or not x["partido"]:
            continue
        for corrida in _corridas(x["todos"]):
            chegada = corrida[0]
            if chegada <= inicio:
                continue
            cands = []
            for p, y in linhas.items():
                if p == s or y["partido"] != x["partido"]:
                    continue
                antes = [m for m in y["todos"] if vc.menos_meses(chegada, 2) <= m <= chegada]
                if antes and vc.mes_seguinte(chegada) not in y["todos"]:
                    cands.append((y["ex"], -max(antes), p))
            if cands:
                bloq.setdefault(min(cands)[2], set()).update(corrida)
    return bloq


def _dentro_das_cadeiras(linhas, vagas, inicio, ultimo_dado, ultimo):
    """Garante que em nenhum mês até `ultimo_dado` fiquem mais pessoas no cargo do que cadeiras (vc.ocupacao_minima). Num
    mês que passa, saem os meses sem verba no DOCIGP (os do intervalo de um mês e os de quem está em exercício sem a
    prestação publicada): sem saber quem ocupava a cadeira, ninguém é posto no cargo nesse mês. Avisa no log."""
    def periodos():
        return {c: vc.periodos_de_meses(sorted(x["meses"]), ultimo, aberto=x["ex"]) for c, x in linhas.items() if x["meses"]}
    so_dados = set()
    for _ in range(48):
        acima = sorted(m for m, n in vc.ocupacao_minima(periodos(), inicio, ultimo_dado).items() if n > vagas and m not in so_dados)
        if not acima:
            return
        m = acima[0]
        tirados = [c for c, x in linhas.items() if m in x["meses"] and m not in x["dados"]]
        if not tirados:
            log(f"  Alerj: {m % 100:02d}/{m // 100} passa das {vagas} cadeiras só com os meses que têm verba no DOCIGP")
            so_dados.add(m)
            continue
        log(f"  Alerj: {m % 100:02d}/{m // 100} passaria das {vagas} cadeiras; sem esse mês no cargo: {len(tirados)} deputados")
        for c in tirados:
            linhas[c]["meses"].discard(m)


def montar(tipos):
    arq_d, arq_o = PASTA / "deputados.csv", PASTA / "orcamentos.csv"
    if not arq_d.exists() or not arq_o.exists():
        return None
    deps = pd.read_csv(arq_d).fillna("")
    orc = pd.read_csv(arq_o).fillna("")
    lan = pd.read_csv(PASTA / "lancamentos.csv", dtype={"cnpj_cpf": str}).fillna({"fornecedor": "", "cnpj_cpf": "", "centro_custo": ""}) \
        if (PASTA / "lancamentos.csv").exists() else pd.DataFrame(columns=["orcamento", "deputado", "data", "centro_custo", "fornecedor", "cnpj_cpf", "valor"])
    orc["am"] = orc.mes.str.replace("-", "").astype(int)
    tse = comum.tse_2022(UF)
    por_civil = {normalizar_nome(x["nome"]): x for x in tse.values()}
    ultimo = vc.ultimo_mes_fechado()
    # O DOCIGP publica o mês de cada gabinete depois da análise da prestação: o último mês do site é o último em que pelo
    # menos 80% das vagas já têm o mês publicado (os seguintes ficam para a próxima coleta).
    pub = orc[orc.publicado == 1] if (orc.publicado == 1).any() else orc
    por_mes = pub.groupby("am").deputado.nunique()
    cheios = [int(m) for m, n in por_mes.items() if n >= 0.8 * CFG["vagas"]]
    ultimo_dado = max(cheios) if cheios else int(por_mes.index.max())
    # O mês com orçamento zero no DOCIGP (o gabinete não teve verba: Elton Cristo em fev e mar/2025, sem nenhum lançamento,
    # e Thiago Rangel em mai/2026, só com a devolução do saldo) não conta como mês no cargo.
    orc_c = orc[pd.to_numeric(orc.valor_mes, errors="coerce").fillna(0) > 0]
    ver, pendentes, linhas, sem_dados = [], {}, {}, 0
    for d in deps.itertuples():
        g = orc_c[orc_c.deputado == d.id]
        meses_g = sorted(set(g.am[g.am <= ultimo_dado]))
        if not meses_g:
            # em exercício sem nenhum mês no DOCIGP até o último mês do site (o suplente que acabou de assumir, o eleito de
            # uma legislatura nova): não vira pessoa nem ganha mês no cargo antes de assumir; a conferência conta pela lista
            sem_dados += bool(d.em_exercicio)
            continue
        t = por_civil.get(normalizar_nome(d.nome_completo)) or comum.achar(d.nome, tse) or comum.achar(d.nome_completo, por_civil) or {}
        # a Alerj escreve alguns nomes em maiúsculas ("ATILA NUNES"): aí vale o nome de urna do TSE, que tem os acentos
        nome = (vc.titulo(t["urna"]) if t.get("urna") else vc.titulo(d.nome)) if d.nome.isupper() else d.nome
        ver.append({"codigo": int(d.id), "nome": nome, "nome_civil": vc.titulo(t.get("nome") or d.nome_completo),
                    "partido": d.partido if d.em_exercicio else (t.get("partido") or d.partido),
                    "genero": t.get("genero") or ("F" if feminino(d.nome_completo) else "M"), "eleito": t.get("eleito", ""), "pagina": CFG["pagina"]})
        falta = []
        if d.em_exercicio:
            # em exercício hoje (lista da Alerj): os meses depois do último publicado no DOCIGP são, em geral, de prestação
            # ainda não publicada (o DOCIGP publica cada gabinete depois da análise), não de afastamento. Em dez/2026, as
            # listas de presença das sessões da Alerj (desde mar/2026, sem a de julho, mês de recesso) mostram os 14
            # deputados nessa situação em todos esses meses que têm lista. Julio Rocha não: a suplente Fabiani Vasconcellos
            # (Agir, verba no DOCIGP de jul a set/2026, desde 03/07) ocupou a cadeira dele, e as listas de set e out/2026
            # trazem ela, não ele (a de ago ainda traz ele, como a de jun ainda trazia Thiago Rangel: a lista demora a mudar
            # nas trocas). Contam como meses no cargo, com a verba de fora da média até sair (verba_pendente), salvo quando
            # outra pessoa ocupava a cadeira (_ocupados) ou o mês passaria das cadeiras (_dentro_das_cadeiras). Antes de
            # 19/12/2026, só o último mês com dados entrava.
            m = max(meses_g)
            while m < ultimo_dado:
                m = vc.mes_seguinte(m)
                falta.append(m)
        alvo = sorted(set(meses_g) | set(falta) | ({ultimo_dado} if d.em_exercicio else set()))
        per = comum.periodos(alvo, ultimo_dado, ultimo, folga=1)
        ms, aberto = _meses_dos_periodos(per, ultimo)
        if not d.em_exercicio:
            ms = {x for x in ms if x <= max(alvo)}
        linhas[int(d.id)] = {"dados": set(meses_g), "meses": ms, "aberto": aberto, "ex": bool(d.em_exercicio), "ate": max(alvo), "todos": set(g.am),
                             "falta": set(falta), "partido": t.get("partido") or "", "eleito": t.get("eleito") or ""}
    for cod, bloqueados in _ocupados(linhas, INICIO).items():
        x = linhas[cod]
        tirar = bloqueados - x["dados"]
        x["meses"] -= tirar
        if x["ex"] and tirar and max(tirar) > max(x["dados"]):
            # voltou depois do suplente, sem data da volta (Julio Rocha: a lista de presença de out/2026 ainda traz Fabiani
            # Vasconcellos): no cargo pela lista de hoje, desde o mês seguinte ao último fechado (como voltou_sem_folha)
            x["meses"] = {m for m in x["meses"] if m <= max(x["dados"])}
    _dentro_das_cadeiras(linhas, CFG["vagas"], INICIO, ultimo_dado, ultimo)
    mandatos = []
    for cod, x in linhas.items():
        ms = sorted(x["meses"])
        if not ms:
            continue
        if x["ex"]:
            per = vc.periodos_de_meses(ms, ultimo, aberto=True)
            if per[-1][1]:  # em exercício hoje, mas outra pessoa ocupava a cadeira nos últimos meses: no cargo desde o seguinte
                a, m = divmod(vc.mes_seguinte(ultimo), 100)
                per.append((f"{a}-{m:02d}-01", ""))
        else:
            per = vc.periodos_de_meses(ms, ultimo, aberto=False)
            if x["aberto"] and ms[-1] == x["ate"]:  # saiu depois do último mês com dados: fim no dia 28 desse mês
                i, _ = per[-1]
                per[-1] = (i, f"{ms[-1] // 100}-{ms[-1] % 100:02d}-28")
        mandatos += [{"codigo": cod, "inicio": i, "fim": f} for i, f in per]
        falta = sorted(m for m in x["falta"] if m in x["meses"])
        if falta:
            pendentes[cod] = falta
    com_periodo = {m["codigo"] for m in mandatos}
    ver = [v for v in ver if v["codigo"] in com_periodo]
    mes_do = dict(zip(orc.orcamento, orc.am))
    lan = lan[lan.orcamento.map(mes_do).notna()]
    # A devolução de saldo é o dinheiro que não foi gasto voltando para a Alerj: não é despesa do gabinete.
    lan = lan[~lan.centro_custo.map(normalizar_nome).str.startswith("DEVOLUCAO")]
    lan = lan[lan.orcamento.map(mes_do) <= ultimo_dado]
    am = lan.orcamento.map(mes_do).astype(int)
    desp = pd.DataFrame({"ano": am // 100, "mes": am % 100, "codigo": lan.deputado.astype(int), "tipo": lan.centro_custo.map(_tipo),
                         "fornecedor": lan.fornecedor, "cnpj_cpf": lan.cnpj_cpf, "valor": lan.valor})
    cfg = dict(CFG, ultimo_mes=min(ultimo, ultimo_dado), lista_oficial=True,  # em exercício: os deputados da página da Alerj
               verba_pendente=pendentes, lista_sem_dados=sem_dados,
               historico_oficial=True)  # meses passados pela verba do DOCIGP, pelas listas de presença e pelas cadeiras
    return vc.montar(cfg, tipos, pd.DataFrame(ver), pd.DataFrame(mandatos), despesas=desp)
