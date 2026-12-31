"""Onde cada robô roda: no GitHub Actions, nos EUA ("exterior"), ou num computador no Brasil ("brasil").

Vários portais de estados e capitais só abrem de dentro do Brasil. A rodada semanal do GitHub Actions (terça de manhã)
pega o que abre de fora; a rodada do Brasil (rotina/semana-brasil.sh, depois dela) pega o resto. Para as duas não
brigarem no Git, cada uma anota as suas tentativas num arquivo só seu:

    dados/processados/coletas_exterior.json   (GitHub Actions)
    dados/processados/coletas_brasil.json     (rodada do Brasil)

com, para cada fonte ("vereadores/maceio", "folhas/RN", "assembleias/df"...): a última tentativa, o último sucesso,
quantas falhas seguidas e o último erro. É daí que sai o relatório de situação (coleta/situacao.py).

Quem roda o quê:
- exterior: tudo, menos as fontes de SO_BRASIL e as que falharam nas 2 últimas tentativas de fora e funcionam do
  Brasil (essas o exterior tenta de novo uma vez por mês, para ver se voltaram a abrir de fora);
- brasil (python3 coletar.py brasil, uma vez por mês: ver rotina/semana-brasil.sh): as fontes de SO_BRASIL, as que
  falharam na última tentativa de fora e as que nunca rodaram de fora, menos as que já estão em dia (o último mês
  fechado já está no site: não há nada novo até o mês seguinte fechar). Assim, o que deixar de abrir no exterior passa
  sozinho para a rodada do Brasil seguinte.
- congeladas (CONGELADAS): nenhuma das duas rodadas, a não ser uma tentativa a cada 90 dias, para ver se a fonte voltou.

O lugar vem da variável CONTAS_ONDE ("exterior" ou "brasil"); sem ela, é "exterior" dentro do GitHub Actions e
"brasil" no resto (o computador no Brasil e o Cowork).
"""
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timedelta

from .config import PROCESSADOS
from .util import TempoEsgotado, log

LUGAR = os.environ.get("CONTAS_ONDE") or ("exterior" if os.environ.get("GITHUB_ACTIONS") else "brasil")
LUGARES = ("exterior", "brasil")
# coletar.py brasil liga isto: no Brasil, só as fontes que o exterior não pega (ver precisa_brasil). Rodando uma etapa à
# mão no Brasil (coletar.py vereadores), roda tudo.
SO_O_QUE_FALTA = False

# Fontes que não abrem de fora do Brasil (conferido em 01/10/2026 de um servidor nos EUA e de um computador no Brasil). Em dúvida, a fonte
# fica fora daqui: se falhar no exterior, a rodada do Brasil passa a rodá-la sozinha (ver precisa_brasil).
SO_BRASIL = {
    # cuiaba: de fora, o robots.txt de legislativo.camaracuiaba.mt.gov.br nunca abriu (desde a primeira tentativa, 20/10/2026;
    # do Mac, todas as rodadas deram certo); recife: de fora, tempo esgotado desde 27/10/2026 (do Mac, certo em 17/11 e 15/12)
    "vereadores": {"belo_horizonte", "cuiaba", "fortaleza", "maceio", "manaus", "natal", "porto_alegre", "recife", "rio_de_janeiro",
                   "sao_luis", "vitoria"},
    "prefeituras": {"natal"},
    # pr, rn, pi, pa, ac e rr abrem de fora; mt também abre, mas roda no Mac desde 10/11/2026: o servidor corta depois de
    # ~330 pedidos seguidos, e o cache da equipe (3,8 mil servidores de gabinete, dados/cache/assembleias/mt) só está
    # completo no Mac (no GitHub, o cache que fica 7 dias sem uso é apagado e a equipe nunca terminava)
    # pe: de fora, o robots.txt de dadosabertos.alepe.pe.gov.br não abre desde 07/10/2026 (do Mac abre: 404, sem robots.txt,
    # e o site responde); a rodada do Brasil leu certo em 22/10
    "assembleias": {"al", "am", "ap", "df", "es", "go", "ma", "rs", "mt", "pe"},
    "folhas": {"AL", "AM", "CE", "MA", "PA", "PB", "PI", "RJ", "RN", "SE"},
    "tce": set(),
    "viagens": {"AM", "PB", "SE"},  # viagens dos governadores (coleta/viagens_governadores); MG e SP abrem de fora
    # as sete fontes abrem de fora (conferido em 02/10/2026); a consulta oficial do STM, só do Brasil; a do STF (desde
    # 19/12/2026) roda no Mac, como a do STM: não foi conferida de fora
    "judiciario": {"stm_oficial", "stf_oficial"},
    "federal": set(),
}


# Fontes congeladas: a fonte parou de publicar o que o site mostra. O site fica com o último dado ("dados até"), a
# situação diz "congelada" com o motivo, e o robô só tenta de novo a cada REVER_CONGELADA_DIAS dias, para ver se voltou
# (se voltar, a situação avisa, e a fonte sai daqui à mão).
# Regra das folhas dos governadores: a folha é complemento do subsídio fixado em lei, que o site mostra sempre. Folha
# que quebrar e cujo conserto passar de cerca de 1 hora entra aqui, e o site fica com o valor da lei.
# O que fazer quando cada fonte de risco alto quebra: dados/referencia/plano-de-queda.json.
CONGELADAS = {
    "folhas/PA": {"desde": "2026-10-03", "ate": 202603,
                  "motivo": "desde abr/2026 a consulta pública da folha do Estado não mostra quem tem mandato eletivo"},
    "folhas/RJ": {"desde": "2026-10-03", "ate": 202603,
                  "motivo": "desde mar/2026 o governador em exercício é o presidente do Tribunal de Justiça, pago pelo "
                            "Tribunal, e o cargo de vice está vago"},
    "prefeituras/campo_grande": {"desde": "2026-10-03", "ate": 202602,
                                 "motivo": "a consulta da Prefeitura não traz a folha depois de fev/2026"},
    # congelamento só da verba: a folha e a lista de vereadores continuam sendo coletadas (a fonte não é pulada) e a verba não
    # é mais pedida, nunca (decisão do Jean-François, 27/10/2026): a consulta da verba no servidor da Câmara dá HTTP 500
    "vereadores/recife": {"desde": "2026-10-27", "ate": 202512, "so_a_verba": True,
                          "motivo": "desde 20/10/2026 a consulta da verba indenizatória da Câmara do Recife responde com erro para "
                                    "parte dos vereadores; a coleta da verba está parada desde 27/10/2026 (a folha continua)"},
    # coleta parada porque o órgão bloqueou o robô ("bloqueio": True, e o site em util.SITES_PARADOS): nenhuma rodada tenta de
    # novo, nem a cada 90 dias (resposta 403 ao robô identificado é bloqueio, regra do CLAUDE.md); volta só à mão, se o órgão
    # liberar. 403 de fora desde 03/11/2026 e do Mac em 17/11 e 15/12/2026, na lista da folha (/api/remuneracao)
    "assembleias/pr": {"desde": "2026-12-16", "ate": 202609, "bloqueio": True,
                       "motivo": "desde novembro de 2026 o Portal da Transparência da Assembleia Legislativa do Paraná responde com "
                                 "acesso negado às consultas do robô"},
    # HTTP 503 com a página "Serviço em manutenção" em pegaMes.php, de fora em 12 e 22/12/2026 e do Mac em 15/12/2026; não é
    # bloqueio (tenta de novo a cada 90 dias). O DadosJusBr não serve de reserva (não bate com a página do CNJ)
    "judiciario/cnj": {"desde": "2026-12-22", "ate": 202610,
                       "motivo": "desde 12/12/2026 o sistema de remuneração do Conselho Nacional de Justiça responde que está em "
                                 "manutenção"},
    # 403 de fora em 12/12/2026; do Mac, em 15 e 17/12/2026, o desafio anti-robô do firewall SafeLine (HTTP 468)
    "prefeituras/curitiba": {"desde": "2026-12-17", "ate": 202610, "bloqueio": True,
                             "motivo": "desde dezembro de 2026 o Portal da Transparência de Curitiba responde às consultas do robô "
                                       "com acesso negado ou com uma verificação anti-robô"},
}
REVER_CONGELADA_DIAS = 90


def _arquivo(lugar):
    return PROCESSADOS / f"coletas_{lugar}.json"


def ler(lugar):
    arq = _arquivo(lugar)
    try:
        return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    except ValueError:
        return {}


def _gravar(lugar, dados):
    _arquivo(lugar).write_text(json.dumps(dict(sorted(dados.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def chave(grupo, fonte):
    """"vereadores/maceio" (módulo), "folhas/RN" (UF)."""
    nome = fonte if isinstance(fonte, str) else fonte.__name__.rsplit(".", 1)[-1]
    return f"{grupo}/{nome}"


def _so_brasil(ch):
    grupo, nome = ch.split("/", 1)
    return nome in SO_BRASIL.get(grupo, set())


def _agora():
    return datetime.now().isoformat(timespec="seconds")


def precisa_brasil(ch):
    """A rodada do Brasil deve rodar esta fonte?"""
    if _so_brasil(ch):
        return True
    fora = ler("exterior").get(ch)
    return not fora or fora.get("falhas", 0) > 0


def _ultima_tentativa(ch):
    datas = [c.get("ultima_tentativa") for c in (ler(lugar).get(ch, {}) for lugar in LUGARES) if c.get("ultima_tentativa")]
    return datetime.fromisoformat(max(datas)) if datas else None


def congelada(ch):
    """True se a fonte está congelada e não é a vez de tentar de novo (uma vez a cada REVER_CONGELADA_DIAS dias)."""
    if ch not in CONGELADAS or CONGELADAS[ch].get("so_a_verba"):
        return False  # (congelamento só da verba: o módulo não chama a verba, e o resto da fonte segue)
    if CONGELADAS[ch].get("bloqueio"):
        return True  # o órgão bloqueou o robô: não tenta de novo
    ultima = _ultima_tentativa(ch)
    return bool(ultima) and datetime.now() - ultima < timedelta(days=REVER_CONGELADA_DIAS)


_meses_no_site = None


EM_DIA_MAX_DIAS = 25  # em_dia: depois disso sem coleta certa, a fonte se lê de novo, mesmo com o último mês no site


def em_dia(ch):
    """True se o último mês fechado já está no site para esta fonte (até o mês seguinte fechar, não há nada novo) e a última
    coleta certa (de qualquer lugar) tem menos de EM_DIA_MAX_DIAS dias. O último mês no site nem sempre é o da parte que
    atrasa: na Câmara de BH e na do Rio, ele é o do subsídio da lei, que chega sozinho ao último mês fechado, e as duas
    ficaram sem coleta de 02/10 a 12/2026 (o custeio de BH, o combustível e o vale-alimentação do Rio parados)."""
    global _meses_no_site
    if _meses_no_site is None:
        from .situacao import _ultimos_meses
        from .vereadores.comum import ultimo_mes_fechado
        _meses_no_site = (_ultimos_meses(), ultimo_mes_fechado())
    meses, fechado = _meses_no_site
    if not (bool(meses.get(ch)) and meses[ch] >= fechado):
        return False
    certas = [c.get("ultimo_sucesso") for c in (ler(lugar).get(ch, {}) for lugar in LUGARES) if c.get("ultimo_sucesso")]
    return bool(certas) and datetime.now() - datetime.fromisoformat(max(certas)) < timedelta(days=EM_DIA_MAX_DIAS)


def conta_no_aviso(ch):
    """A falha anotada de fora (coletas_exterior.json) conta no aviso da rodada do GitHub? Não conta a da fonte só do Brasil
    (não é tentada daqui: o contador fica parado na última tentativa, de antes de ela entrar em SO_BRASIL) nem a da fonte
    congelada (a situação dela é "congelada", com o motivo)."""
    return not _so_brasil(ch) and not congelada(ch)


# Os grupos que a rodada do Brasil roda (coletar.py rodada_brasil: capitais, Prefeituras, Assembleias, governadores, com as
# folhas e as viagens, Tribunais de Contas e Judiciário). Só uma fonte deles passa para a rodada do Brasil quando falha 2
# vezes de fora (pular). As federais (Câmara, Senado, governo federal, presença e projetos, municípios, renda) não estão
# lá: puladas de fora, ficariam 28 dias sem coleta nenhuma. Até 12/2026 a regra valia para todas, e uma leitura da Câmara
# feita do Mac (o plano B do README) depois de 2 falhas de fora faria o GitHub deixar a Câmara para uma rodada que não a lê.
GRUPOS_DA_RODADA_BRASIL = {"vereadores", "prefeituras", "assembleias", "folhas", "viagens", "tce", "judiciario"}


def pular(grupo, fonte):
    """True se esta rodada deve pular a fonte (e diz por quê no log)."""
    ch = chave(grupo, fonte)
    if congelada(ch):
        log(f"  {ch}: " + (f"coleta parada ({CONGELADAS[ch]['motivo']}); não tenta de novo" if CONGELADAS[ch].get("bloqueio") else
                           f"congelada ({CONGELADAS[ch]['motivo']}); tenta de novo a cada {REVER_CONGELADA_DIAS} dias"))
        return True
    if LUGAR == "brasil":
        if not SO_O_QUE_FALTA:
            return False
        if not precisa_brasil(ch):
            return True
        if em_dia(ch):
            log(f"  {ch}: já está em dia (o último mês fechado já está no site); fica para a rodada do mês que vem")
            return True
        return False
    if _so_brasil(ch):
        log(f"  {ch}: só abre do Brasil, fica para a rodada do Brasil")
        return True
    fora, br = ler("exterior").get(ch, {}), ler("brasil").get(ch, {})
    if grupo in GRUPOS_DA_RODADA_BRASIL and fora.get("falhas", 0) >= 2 and br.get("ultimo_sucesso"):
        ultima = datetime.fromisoformat(fora.get("ultima_tentativa", "2000-01-01T00:00:00"))
        if datetime.now() - ultima < timedelta(days=28):
            log(f"  {ch}: falhou {fora['falhas']} vezes de fora e funciona do Brasil, fica para a rodada do Brasil")
            return True
    return False


def _falhou(item, erro):
    if not item.get("falhas"):  # a primeira falha depois de um sucesso: "a coleta falhou desde" na página pública
        item["primeira_falha"] = item["ultima_tentativa"]
    item["falhas"] = item.get("falhas", 0) + 1
    item["ultimo_erro"] = erro[:300]
    item["ultima_falha"] = item["ultima_tentativa"]
    # a falha da segunda tentativa fica marcada (repetir: uma só por falha); a da rodada normal tira a marca
    if segunda_tentativa():
        item["segunda_tentativa"] = item["ultima_tentativa"]
    else:
        item.pop("segunda_tentativa", None)


# ---------------------------------------------------------------- segunda tentativa no GitHub (README, "Plano B")
# A rodada de terça que não leu a Câmara ou o Senado porque o site não respondeu ao servidor do GitHub (22/12/2026: SYN sem
# resposta do servidor da AWS em us-east-1, também a 13 outros sites do governo, durante a rodada inteira) pode ser repetida
# só nessas etapas, numa rodada nova (outro servidor), pelo botão "Run workflow" com a entrada "etapas"
# (rotina/etapa-github.sh, variável ETAPAS). Regras (CLAUDE.md): falta de resposta admite uma outra tentativa normal;
# bloqueio (403, conexão cortada ou recusada) não se tenta de novo, nem de outro servidor; e uma tentativa só por falha
# (trocar de servidor até um passar não é saída). A regra só libera o que o erro anotado mostra ser falta de resposta (prazo
# esgotado, DNS, 5xx, e o disjuntor ou o robots.txt quando o tipo das falhas é um desses) e nada mais: erro sem tipo, de
# código, 4xx, TLS, fim do tempo da rodada ou qualquer bloqueio no meio de várias falhas não libera.
ETAPAS_REPETIVEIS = {"camara", "senado", "atividade", "executivo", "municipios", "renda"}  # as federais: uma fonte por etapa
_BLOQUEIO = re.compile(r"HTTP 403\b|\b403 Client Error|\b403 Forbidden|Forbidden|conexão cortada|conexão recusada|Connection reset|"
                       r"ConnectionReset|Connection refused|ConnectionRefused|RemoteDisconnected|Remote end closed|"
                       r"Connection aborted", re.I)
# falta de resposta: os textos de util.tipo_do_erro e os das exceções do requests e do urllib3
_SEM_RESPOSTA = re.compile(r"prazo da conexão esgotado|prazo da resposta esgotado|prazo esgotado|\bDNS\b|HTTP 5\d\d\b|"
                           r"\b5\d\d Server Error|ConnectTimeout|ReadTimeout|timed out|NameResolution|name resolution|"
                           r"nodename nor servname|Name or service not known|Failed to resolve", re.I)
# o que não é falta de resposta, mesmo junto de uma (o texto de 22/12/2026, "site fora do ar ou bloqueado", é de antes do
# ab9f63b, que pôs o tipo no erro do robots.txt: não diz qual dos dois foi, e por isso não libera; "não só falta de
# resposta" é a marca de util.resumo_da_contagem quando um dos tipos contados é outro, como um KeyError)
_OUTRO = re.compile(r"HTTP 4\d\d\b|\b4\d\d Client Error|\bTLS\b|\bSSL|certificad|redirecionamentos demais|TooManyRedirects|"
                    r"tempo máximo da rodada|site fora do ar ou bloqueado|tipo desconhecido|não só falta de resposta", re.I)


def segunda_tentativa():
    """True numa rodada de segunda tentativa (o workflow põe a entrada "etapas" em ETAPAS)."""
    return bool(os.environ.get("ETAPAS", "").strip())


def bloqueio(erro):
    """O erro anotado é de bloqueio (403, conexão cortada ou recusada)? Prazo esgotado, site fora do ar, DNS e 5xx não são."""
    return bool(_BLOQUEIO.search(erro or ""))


def sem_resposta(erro):
    """O erro anotado mostra só falta de resposta (prazo esgotado, DNS, 5xx), sem bloqueio nem outro erro no meio?"""
    erro = erro or ""
    return bool(_SEM_RESPOSTA.search(erro)) and not _BLOQUEIO.search(erro) and not _OUTRO.search(erro)


def repetir(etapa, lugar="exterior"):
    """(pode, motivo): a segunda tentativa pode rodar esta etapa? Só etapa federal (uma fonte só: as de várias fontes, como
    vereadores, releriam na mesma semana as que deram certo) cuja última tentativa de fora falhou, e o erro anotado mostra
    só falta de resposta (sem_resposta), e ainda sem segunda tentativa para essa falha. Erro que não mostra o que foi não
    libera."""
    if etapa not in ETAPAS_REPETIVEIS:
        return False, ("etapa de várias fontes: a segunda tentativa só repete as federais (cada uma é uma fonte só); "
                       "as outras voltam na rodada da semana que vem")
    item = ler(lugar).get(chave("federal", etapa))
    if not item:
        return False, "sem tentativa de fora anotada: nada a repetir"
    dia = lambda iso: f"{iso[8:10]}/{iso[5:7]}" if iso else "?"
    if not item.get("falhas"):
        return False, (f"deu certo na última tentativa de fora ({dia(item.get('ultimo_sucesso'))}): a próxima leitura é a "
                       "da semana que vem (no máximo uma por semana)")
    erro = item.get("ultimo_erro") or ""
    if bloqueio(erro):
        return False, (f"a última falha ({dia(item.get('ultima_falha'))}) foi bloqueio ({erro[:120]}): não se tenta de novo, "
                       "nem de outro servidor (CLAUDE.md)")
    if not sem_resposta(erro):
        return False, (f"a última falha ({dia(item.get('ultima_falha'))}) não mostra só falta de resposta ({erro[:120]}): "
                       "a segunda tentativa só repete prazo esgotado, DNS ou erro 5xx; a próxima é a rodada de terça ou o "
                       "plano B do Mac (README)")
    if item.get("segunda_tentativa") and item.get("segunda_tentativa") == item.get("ultima_falha"):
        return False, (f"a segunda tentativa já foi feita ({dia(item['segunda_tentativa'])}) e também falhou: a próxima é a "
                       "rodada de terça ou o plano B do Mac (README)")
    return True, (f"a última falha ({dia(item.get('ultima_falha'))}) foi falta de resposta ({erro[:120]}): uma segunda "
                  "tentativa normal")


_avisos = {}  # fonte -> aviso da coleta em andamento (não é falha: o dado anterior fica e a situação mostra o aviso)


def avisar(texto):
    """Aviso da fonte em coleta (ex.: um mês recusado por vir incompleto). Aparece na situação, sem marcar falha."""
    from . import util
    if util._fonte_atual:
        _avisos[util._fonte_atual] = texto[:300]


@contextmanager
def registrar(grupo, fonte):
    """Anota a tentativa e o resultado (o erro não sai daqui: quem chama decide se a falha para os outros). Uma gravação
    recusada por perda de cobertura (util.gravar_com) durante a coleta conta como falha da fonte, sem erro: o arquivo
    anterior fica e a rodada segue."""
    from . import util
    ch = chave(grupo, fonte)
    dados = ler(LUGAR)
    item = dados.setdefault(ch, {})
    item["ultima_tentativa"] = _agora()
    antes, util._fonte_atual = util._fonte_atual, ch
    marca = len(util._recusas)
    try:
        yield
    except TempoEsgotado as e:
        if getattr(e, "falha_da_limpeza", None):
            # a limpeza de CPF que falhou no fim do prazo (vereadores.comum.limpeza_de_cpfs) é falha da fonte: o arquivo gravado
            # pode ter ficado sem a limpeza. O prazo continua parando a rodada
            _falhou(item, f"{e.falha_da_limpeza}; depois, tempo máximo da rodada (continua na próxima)")
            _gravar(LUGAR, dados)
            raise
        # a falha anterior ainda sem sucesso fica no texto (a segunda tentativa lê o tipo dela: repetir); e o fim do tempo
        # numa segunda tentativa conta como a tentativa dessa falha
        anterior = item.get("ultimo_erro") if item.get("falhas") else ""
        if anterior and anterior.startswith("tempo máximo da rodada"):
            anterior = anterior.partition("; antes: ")[2]
        item["ultimo_erro"] = ("tempo máximo da rodada (continua na próxima)" + (f"; antes: {anterior}" if anterior else ""))[:300]
        if segunda_tentativa() and item.get("falhas"):
            item["segunda_tentativa"] = item.get("ultima_falha")
        _gravar(LUGAR, dados)
        raise
    except Exception as e:  # noqa: BLE001
        _falhou(item, f"{type(e).__name__}: {e}")
        _gravar(LUGAR, dados)
        raise
    finally:
        util._fonte_atual = antes
    if ch in _avisos:
        item["aviso"] = _avisos.pop(ch)
    else:
        item.pop("aviso", None)
    recusas = util.recusas_desde(marca, ch)
    if recusas:
        _falhou(item, "Recusado por perda de cobertura (fica o arquivo anterior): "
                + "; ".join(f"{r['arquivo']}: {r['texto']}" for r in recusas))
        log(f"  {ch}: falha anotada (gravação recusada por perda de cobertura)")
    else:
        item["falhas"] = 0
        item.pop("primeira_falha", None)
        item.pop("segunda_tentativa", None)
        item["ultimo_sucesso"] = item["ultima_tentativa"]
    _gravar(LUGAR, dados)


# ---------------------------------------------------------------- o servidor do GitHub (região e nuvem)
def _raizes_do_runner(proc="/proc"):
    """Pastas onde o runner do GitHub pode estar: a do processo Runner.Worker (subindo pelos processos pais, em /proc) e
    as de costume nas imagens do GitHub. Só arquivos locais, nenhum pedido."""
    from pathlib import Path
    raizes, pid = [], os.getppid()
    for _ in range(12):
        try:
            exe = os.readlink(f"{proc}/{pid}/exe")
        except OSError:
            exe = ""
        try:
            cmd = Path(f"{proc}/{pid}/cmdline").read_bytes().split(b"\0")[0].decode(errors="replace")
        except OSError:
            cmd = ""
        for c in (exe, cmd):
            if "Runner.Worker" in c or "Runner.Listener" in c:
                raizes.append(Path(c).parent.parent)
        try:
            pid = int(Path(f"{proc}/{pid}/stat").read_text().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
        if pid <= 1:
            break
    from glob import glob
    for padrao in ("/home/runner/actions-runner", "/home/runner/actions-runner/cached", "/home/runner/runners/*",
                   "/opt/actions-runner", "/opt/runner"):
        raizes += [Path(x) for x in sorted(glob(padrao))]
    return list(dict.fromkeys(raizes))


def servidor_do_github(raizes=None, sys_dmi="/sys/class/dmi/id", resolv="/etc/resolv.conf"):
    """{"regiao", "nuvem", "origem", "fabricante", "dominio", "imagem"} do servidor em que a rodada do GitHub roda, só pelo
    que está no próprio servidor, sem pedido: o arquivo .setup_info do runner (o mesmo que o GitHub mostra em "Set up job",
    grupo "Runner Image Provisioner": "Region: us-east-1", "Cloud: AWS"); sem ele, o fabricante da máquina (DMI) e o domínio
    de busca do DNS (na AWS, "ec2.internal" é us-east-1 e "<região>.compute.internal" as outras). Em 22/12/2026, a rodada
    rodou na AWS em us-east-1 e nem a Câmara nem o Senado abriram; em 12 e 16/12, na AWS em us-west-2, abriram."""
    import re
    from pathlib import Path
    info = {"regiao": None, "nuvem": None, "origem": None, "fabricante": None, "dominio": None,
            "imagem": os.environ.get("ImageVersion") and f"{os.environ.get('ImageOS', '')}/{os.environ['ImageVersion']}".lstrip("/")}
    for raiz in (raizes if raizes is not None else _raizes_do_runner()):
        arq = Path(raiz) / ".setup_info"
        try:
            grupos = json.loads(arq.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        texto = "\n".join(str(g.get("detail") or "") for g in grupos if isinstance(g, dict))
        r, n = re.search(r"Region:\s*(\S+)", texto), re.search(r"Cloud:\s*(\S+)", texto)
        if r or n:
            info.update(regiao=r and r.group(1), nuvem=n and n.group(1), origem=str(arq))
            break
    try:
        info["fabricante"] = Path(sys_dmi, "sys_vendor").read_text().strip() or None
    except OSError:
        pass
    try:
        busca = next((l.split()[1:] for l in Path(resolv).read_text().splitlines() if l.startswith("search ")), [])
        info["dominio"] = " ".join(busca) or None
    except OSError:
        pass
    if not info["nuvem"] and info["fabricante"]:
        f = info["fabricante"].lower()
        info["nuvem"] = "AWS" if "amazon" in f else "Azure" if "microsoft" in f else "GCP" if "google" in f else None
    if not info["regiao"] and info["dominio"]:
        d = info["dominio"].split()
        if "ec2.internal" in d:
            info["regiao"], info["origem"] = "us-east-1", "domínio do DNS (ec2.internal)"
        else:
            m = next((re.match(r"([a-z]{2}-[a-z]+-\d+)\.compute\.internal$", x) for x in d if x.endswith(".compute.internal")), None)
            if m:
                info["regiao"], info["origem"] = m.group(1), f"domínio do DNS ({m.group(0)})"
    return info


def anotar_servidor():
    """No começo da rodada do GitHub: uma linha no log com a região e a nuvem do servidor (servidor_do_github) e o mesmo no
    resumo da execução ($GITHUB_STEP_SUMMARY). Nunca falha."""
    try:
        i = servidor_do_github()
        linha = (f"Servidor do GitHub: região {i['regiao'] or 'não encontrada'}, nuvem {i['nuvem'] or 'não encontrada'}"
                 + (f" (de {i['origem']})" if i["origem"] else "")
                 + (f"; fabricante {i['fabricante']}" if i["fabricante"] else "")
                 + (f"; domínio {i['dominio']}" if i["dominio"] else "")
                 + (f"; imagem {i['imagem']}" if i["imagem"] else ""))
    except Exception as e:  # noqa: BLE001 — anotar o servidor nunca para a rodada
        linha = f"Servidor do GitHub: não deu para ler a região ({type(e).__name__}: {e})"
    log(linha)
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        try:
            with open(resumo, "a", encoding="utf-8") as f:
                f.write(f"{linha}\n\n")
        except OSError:
            pass
    return linha


if __name__ == "__main__":
    # rotina/etapa-github.sh, na segunda tentativa: python -m coleta.onde repetir <etapa> (sai com 0 se pode rodar)
    import sys
    if len(sys.argv) != 3 or sys.argv[1] != "repetir":
        sys.exit("uso: python -m coleta.onde repetir <etapa>")
    pode, motivo = repetir(sys.argv[2])
    print(f"Etapa {sys.argv[2]} {'roda' if pode else 'não roda'} na segunda tentativa: {motivo}", flush=True)
    sys.exit(0 if pode else 1)
