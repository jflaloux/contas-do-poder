"""Funções auxiliares: acesso à internet com cache, números em formato brasileiro, nomes."""
import json
import re
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from .config import USER_AGENT


class TempoEsgotado(Exception):
    """A coleta parou porque atingiu o tempo máximo; rode de novo para continuar."""


_prazo = None


# hora em que chegou um SIGTERM (None = não chegou): o `timeout` do shell manda um, mas o cancelamento da rodada pelo GitHub
# também (em 08/12/2026 um "internal error" do GitHub cancelou a rodada, e o log dizia só "Tempo máximo atingido")
sigterm_em = None


def _ao_receber_sigterm(*_):
    global sigterm_em
    sigterm_em = time.time()
    raise TempoEsgotado()


def definir_prazo(segundos):
    """Tempo máximo da coleta. Com prazo, um SIGTERM (o `timeout` do shell) também vira TempoEsgotado, para os robôs
    gravarem o que já pegaram antes de sair."""
    global _prazo
    _prazo = time.time() + segundos if segundos else None
    if segundos:
        import signal
        try:
            signal.signal(signal.SIGTERM, _ao_receber_sigterm)
        except ValueError:  # fora da thread principal
            pass


def verificar_prazo():
    if _prazo and time.time() > _prazo:
        raise TempoEsgotado()


def restante():
    """Segundos até o prazo (None = sem prazo)."""
    return None if not _prazo else _prazo - time.time()


def dormir(segundos):
    """time.sleep que não passa do prazo: se a pausa acabaria depois dele, para já (TempoEsgotado)."""
    r = restante()
    if r is not None and segundos >= r:
        raise TempoEsgotado()
    time.sleep(segundos)


FUSO_BRASIL = ZoneInfo("America/Sao_Paulo")


def _agora():
    """Agora, com fuso (UTC). À parte para os testes simularem outra hora."""
    return datetime.now(timezone.utc)


def hoje_brasil():
    """O dia de hoje em Brasília. Quem decide posse ou "no cargo" usa este dia, e não o date.today() da máquina: o GitHub
    Actions roda em UTC, e entre 0h e 3h de 06/01 (UTC) ainda é 05/01 no Brasil."""
    return _agora().astimezone(FUSO_BRASIL).date()


_local = threading.local()


# ---------------------------------------------------------------- robots.txt e pausas
# O robots.txt é uma convenção, não lei (decisão de 08/10/2026, ver CLAUDE.md): não impede nenhum pedido. A sessão lê o
# robots.txt de cada site só para saber o Crawl-delay e se o site prefere que robôs não entrem naquele endereço (aí, uma
# pausa entre os pedidos). O que continua valendo para todo robô: só dados públicos, leitura mínima (o cache faz cada
# página ser baixada no máximo uma vez por semana), o User-Agent "ContasDoPoder", pausas entre os pedidos, e parar se o
# órgão pedir ou bloquear (SITES_PARADOS aqui, ou BLOQUEADO_ROBOTS no módulo do robô). CAPTCHA, WAF, login e consulta
# que pede CPF continuam sendo barreiras que não se contornam.
class SiteParado(Exception):
    """O órgão pediu para o robô parar (ou bloqueou o robô): nenhum pedido sai para esse site (SITES_PARADOS)."""


# Sites que pediram para o robô parar, ou que bloquearam o robô: (começo do endereço, desde quando e por quê). Nenhum
# pedido sai para eles (SiteParado), e quem chama segue com o que já estava gravado.
SITES_PARADOS = [
    # Alep (assembleias/pr): a lista da folha (/api/remuneracao) responde 403 ao robô, de fora desde 03/11/2026 e do Mac em
    # 17/11 e 15/12/2026 (onde.CONGELADAS["assembleias/pr"], "bloqueio")
    ("https://transparencia.assembleia.pr.leg.br/", "desde 16/12/2026: o portal responde 403 ao robô"),
    # Prefeitura de Curitiba (prefeituras/curitiba): 403 de fora em 12/12/2026 e, do Mac, o desafio anti-robô do firewall
    # SafeLine (HTTP 468) em 15 e 17/12/2026 (onde.CONGELADAS["prefeituras/curitiba"], "bloqueio")
    ("https://www.transparencia.curitiba.pr.gov.br/", "desde 17/12/2026: o portal responde com um desafio anti-robô (firewall)"),
]

# APIs feitas para robôs, com regras próprias de uso (a da Wikimedia pede só um User-Agent identificado e ritmo
# moderado): o robots.txt desses sites nem é lido
APIS_LIBERADAS = ("https://commons.wikimedia.org/w/api.php", "https://www.wikidata.org/w/api.php")
# Pausa mínima entre os pedidos em alguns endereços (começo do endereço, segundos), além do Crawl-delay. São os sites
# que, de 30/09 a 08/10/2026, eram exceções ao robots.txt (dados que a LAI manda abrir, lidos mesmo com o robots.txt
# proibindo), com a pausa que já tinham.
PAUSAS = [
    ("https://www.camara.leg.br/deputados/", 0.25),   # robots.txt proíbe /deputados/*/* desde 18/09/2026
    ("https://dados.prefeitura.sp.gov.br/", 10),      # Disallow: /
    ("https://www.transparencia.pr.gov.br/pte/", 2),  # Disallow: /pte
    ("https://dadosabertos.almg.gov.br/ws/", 1),      # Disallow: / (o serviço é feito para acesso automatizado)
    ("https://docigp.alerj.rj.gov.br/", 0.5),         # Disallow: /
]
# Endereço que o robots.txt pede que robôs não abram, sem pausa própria nem Crawl-delay: esta pausa entre os pedidos
PAUSA_SE_O_ROBOTS_PROIBE = 1.0
_robots, _robots_trava, _ultimo_pedido, _trava_host = {}, threading.Lock(), {}, {}


# ---------------------------------------------------------------- disjuntor por site
# Um site que para de responder (por queda ou porque bloqueou o nosso endereço) não pode prender a rodada: sem isto, cada
# um dos milhares de pedidos esperava 90 s, 4 vezes, e a rodada do GitHub de 06/10/2026 passou das 2h30 do limite. Depois
# de DISJUNTOR_FALHAS falhas de conexão seguidas (sem nenhuma resposta, nem de erro) num site, os pedidos seguintes a ele
# falham de imediato (HostIndisponivel) durante DISJUNTOR_PAUSA segundos; passado o tempo, um pedido tenta de novo e,
# se falhar, o site volta a ficar fechado. Não é tentativa de passar por bloqueio: ao contrário, é parar de insistir.
# A falha chega a quem chamou como erro de conexão comum (a fonte fica "com falha" e continua na próxima rodada).
DISJUNTOR_FALHAS = 6
DISJUNTOR_PAUSA = 900
CONEXAO_TIMEOUT = 20  # segundos para abrir a conexão (a leitura da resposta tem o prazo de cada chamada)
_disjuntor, _disjuntor_trava = {}, threading.Lock()


class HostIndisponivel(requests.exceptions.ConnectionError):
    """O site não respondeu a vários pedidos seguidos: os próximos nem são tentados por um tempo. `tipos`: os tipos das
    falhas que abriram o disjuntor (tipo_do_erro), para a segunda tentativa saber se foi falta de resposta ou bloqueio
    (onde.repetir): o disjuntor também abre com conexões cortadas ou recusadas."""

    def __init__(self, mensagem, host=None, tipos=(), resumo=""):
        super().__init__(mensagem)
        self.host = host
        self.tipos = tuple(tipos)
        self.resumo = resumo


class RobotsInacessivel(requests.exceptions.ConnectionError):
    """O robots.txt do site não abriu (site fora do ar ou bloqueio): nada é pedido a esse site por
    ROBOTS_INACESSIVEL_SEGUNDOS, e o erro vem na hora, sem pedido. `baixar` não tenta de novo (até 12/2026, tentava 4 vezes,
    com 18 s de espera, e todas falhavam sem pedido: na rodada de 22/12/2026, com a API da Câmara fora do ar para o GitHub,
    o balanço passou 14 min nisso e a etapa site chegou ao tempo máximo)."""

    def __init__(self, mensagem, host=None, tipo=None):
        super().__init__(mensagem)
        self.host = host
        self.tipo = tipo


def _disjuntor_antes(origem):
    with _disjuntor_trava:
        d = _disjuntor.get(origem)
        if d and d["aberto_ate"] > time.time():
            from urllib.parse import urlsplit
            resumo = resumo_da_contagem(d.get("tipos") or {}) or "tipo desconhecido"
            raise HostIndisponivel(f"{origem} não responde (várias falhas seguidas: {resumo}); "
                                   f"sem novos pedidos por {int((d['aberto_ate'] - time.time()) / 60) + 1} min",
                                   host=urlsplit(origem).netloc, tipos=list(d.get("tipos") or {}), resumo=resumo)


def _disjuntor_depois(origem, respondeu, tipo=None):
    with _disjuntor_trava:
        d = _disjuntor.setdefault(origem, {"falhas": 0, "aberto_ate": 0})
        if respondeu:
            d["falhas"], d["aberto_ate"] = 0, 0
            d.pop("tipos", None)
            return
        d["falhas"] += 1
        tipos = d.setdefault("tipos", {})  # os tipos das falhas seguidas desde a última resposta (HostIndisponivel)
        tipos[tipo or "tipo desconhecido"] = tipos.get(tipo or "tipo desconhecido", 0) + 1
        if d["falhas"] >= DISJUNTOR_FALHAS and d["aberto_ate"] <= time.time():
            d["aberto_ate"] = time.time() + DISJUNTOR_PAUSA
            log(f"  {origem}: {d['falhas']} falhas de conexão seguidas; sem novos pedidos por {DISJUNTOR_PAUSA // 60} min")


def _pedir(origem, funcao, *args, **kwargs):
    """Faz o pedido (funcao) com o disjuntor do site e o prazo para abrir a conexão."""
    _disjuntor_antes(origem)
    t = kwargs.get("timeout")
    if t is None:
        kwargs["timeout"] = (CONEXAO_TIMEOUT, 120)
    elif isinstance(t, (int, float)):
        kwargs["timeout"] = (min(CONEXAO_TIMEOUT, t), t)
    try:
        r = funcao(*args, **kwargs)
    except requests.exceptions.SSLError:
        _disjuntor_depois(origem, True)  # o servidor respondeu (a falha é de certificado): não é site fora do ar
        raise
    except (requests.exceptions.ConnectTimeout, requests.exceptions.ConnectionError) as e:
        # em redirecionamento, a falha é do endereço do salto que falhou (e.request), não do endereço pedido
        falhou = origem
        pedido = getattr(e, "request", None)
        if pedido is not None and getattr(pedido, "url", None):
            from urllib.parse import urlsplit
            u = urlsplit(pedido.url)
            falhou = f"{u.scheme}://{u.netloc}"
        _disjuntor_depois(falhou, False, tipo_do_erro(e))
        raise
    except requests.RequestException:
        _disjuntor_depois(origem, True)  # o site respondeu (ou abriu a conexão), mas a resposta falhou
        raise
    _disjuntor_depois(origem, True)
    return r


def pausa_do_endereco(url):
    """Segundos de pausa própria daquele endereço (PAUSAS), ou None."""
    for comeco, pausa in PAUSAS:
        if str(url).startswith(comeco):
            return pausa
    return None


def site_parado(url):
    """(começo, motivo) se o site pediu para o robô parar (SITES_PARADOS); senão None."""
    for comeco, motivo in SITES_PARADOS:
        if str(url).startswith(comeco):
            return comeco, motivo
    return None


def _esperar_vez(origem, intervalo):
    """Reserva o próximo horário livre para um pedido naquele site (no máximo um a cada `intervalo` segundos, mesmo com
    vários pedidos em paralelo) e espera até ele."""
    with _robots_trava:
        vez = max(time.time(), _ultimo_pedido.get(origem, 0) + intervalo)
        _ultimo_pedido[origem] = vez
    espera = vez - time.time()
    if espera > 0:
        dormir(espera)


def _regras_robots(texto):
    """O grupo de regras que vale para nós (o que cita "ContasDoPoder" ou, se nenhum, o "*"):
    {"regras": [(permite?, padrão)], "atraso": segundos ou None}."""
    grupos, atual, lendo_ua = [], None, False
    for linha in texto.splitlines():
        linha = linha.split("#", 1)[0].strip()
        if ":" not in linha:
            continue
        chave, valor = (x.strip() for x in linha.split(":", 1))
        chave = chave.lower()
        if chave == "user-agent":
            if not lendo_ua:
                atual = {"ua": [], "regras": [], "atraso": None}
                grupos.append(atual)
            atual["ua"].append(valor.lower())
            lendo_ua = True
            continue
        lendo_ua = False
        if atual is None:
            continue
        if chave in ("allow", "disallow") and valor:
            atual["regras"].append((chave == "allow", valor))
        elif chave == "crawl-delay":
            try:
                atual["atraso"] = float(valor.replace(",", "."))
            except ValueError:
                pass
    nosso = USER_AGENT.lower()
    for g in grupos:
        if any(u not in ("*", "") and u in nosso for u in g["ua"]):
            return g
    for g in grupos:
        if "*" in g["ua"]:
            return g
    return {"regras": [], "atraso": None}


def _casa(padrao, caminho):
    rx = "^" + re.escape(padrao).replace(r"\*", ".*")
    if rx.endswith(r"\$"):
        rx = rx[:-2] + "$"
    return re.match(rx, caminho) is not None


def permitido(url, regras):
    """A regra mais longa que casa com o caminho decide; empate: vale a que permite (RFC 9309)."""
    from urllib.parse import urlsplit
    u = urlsplit(url)
    caminho = (u.path or "/") + (f"?{u.query}" if u.query else "")
    melhor = None
    for permite, padrao in regras["regras"]:
        if _casa(padrao, caminho):
            chave = (len(padrao), permite)
            if melhor is None or chave > melhor:
                melhor = chave
    return melhor is None or melhor[1]


ROBOTS_INACESSIVEL_SEGUNDOS = 300  # um robots.txt que não abriu vale por 5 min (nada é aberto nesse site); depois tenta de novo
_robots_falhou = {}
_robots_avisados = set()  # sites cujo robots.txt que não abriu (ou respondeu 5xx) já foi para o log neste processo


def tipo_do_erro(e):
    """O que aconteceu num pedido que não abriu, em poucas palavras, para o log e a situação: prazo da conexão, prazo da
    resposta, DNS, conexão recusada, conexão cortada, TLS, o código HTTP ou, sem nenhum desses, o nome do erro. Lê a cadeia
    do requests e do urllib3 (MaxRetryError.reason, __cause__, args), sem pedido nenhum. Até 12/2026, o log só dizia "o
    robots.txt não abriu": em 22/12/2026, a Câmara e o Senado só se explicaram pelo tempo (3 endereços x 20 s de conexão)."""
    if isinstance(e, HostIndisponivel):  # a falha veio sem pedido: o tipo é o das falhas que abriram o disjuntor
        return f"várias falhas seguidas: {e.resumo or 'tipo desconhecido'}"
    if isinstance(e, RobotsInacessivel):
        return f"robots.txt não abriu: {e.tipo or 'tipo desconhecido'}"
    if isinstance(e, requests.exceptions.SSLError):
        return "TLS (certificado ou negociação)"
    if isinstance(e, requests.exceptions.ConnectTimeout):
        return "prazo da conexão esgotado (o servidor não respondeu)"
    if isinstance(e, requests.exceptions.ReadTimeout):
        return "prazo da resposta esgotado (conectou, mas não respondeu a tempo)"
    resposta = getattr(e, "response", None)
    if resposta is not None and getattr(resposta, "status_code", None):
        return f"HTTP {resposta.status_code}"
    if isinstance(e, requests.exceptions.TooManyRedirects):
        return "redirecionamentos demais"
    import socket
    vistos, fila, textos = set(), [e], []
    while fila:
        x = fila.pop(0)
        if not isinstance(x, BaseException) or id(x) in vistos:
            continue
        vistos.add(id(x))
        nome = type(x).__name__
        textos.append(f"{nome} {x}")
        if isinstance(x, socket.gaierror) or nome == "NameResolutionError":
            return "DNS (o nome do site não resolveu)"
        if isinstance(x, ConnectionRefusedError):
            return "conexão recusada"
        if isinstance(x, (ConnectionResetError, ConnectionAbortedError)) or nome == "RemoteDisconnected":
            return "conexão cortada pelo servidor"
        if isinstance(x, socket.timeout) or nome in ("ConnectTimeoutError", "TimeoutError"):
            return "prazo da conexão esgotado (o servidor não respondeu)"
        fila += [getattr(x, "reason", None), x.__cause__, x.__context__, *getattr(x, "args", ())]
    texto = " ".join(textos)
    for trecho, tipo in (("Failed to resolve", "DNS (o nome do site não resolveu)"),
                         ("Name or service not known", "DNS (o nome do site não resolveu)"),
                         ("nodename nor servname", "DNS (o nome do site não resolveu)"),
                         ("Temporary failure in name resolution", "DNS (o nome do site não resolveu)"),
                         ("Connection refused", "conexão recusada"),
                         ("Connection reset", "conexão cortada pelo servidor"),
                         ("Connection aborted", "conexão cortada pelo servidor"),
                         ("timed out", "prazo esgotado")):
        if trecho in texto:
            return tipo
    return type(e).__name__


NAO_SO_SEM_RESPOSTA = "não só falta de resposta"


def resumo_dos_tipos(erros):
    """Os erros de várias consultas contados por tipo (tipo_do_erro), para a mensagem de uma etapa que junta muitas falhas
    (Câmara, presença): ver resumo_da_contagem."""
    from collections import Counter
    return resumo_da_contagem(Counter(tipo_do_erro(e) if isinstance(e, BaseException) else str(e) for e in erros))


def resumo_da_contagem(contagem):
    """{tipo: quantas} em texto: "3 prazo da conexão esgotado (...)". Se algum tipo não é falta de resposta (onde.sem_resposta:
    um 403, um erro de código), o texto começa com NAO_SO_SEM_RESPOSTA e esse tipo vem antes, para não se perder no corte de 300
    caracteres do erro anotado: a segunda tentativa só repete a etapa cujas falhas foram todas falta de resposta (onde.repetir)."""
    from . import onde
    ordem = sorted(contagem.items(), key=lambda kv: (onde.sem_resposta(kv[0]), -kv[1], kv[0]))
    texto = ", ".join(f"{n} {tipo}" for tipo, n in ordem)
    return f"{NAO_SO_SEM_RESPOSTA}: {texto}" if ordem and not all(onde.sem_resposta(t) for t in contagem) else texto


def _avisar_robots(origem, texto):
    """Uma linha no log por site e por processo (o robots.txt que não abriu volta a ser lido a cada 5 min)."""
    with _robots_trava:
        if origem in _robots_avisados:
            return
        _robots_avisados.add(origem)
    log(texto)


def _robots_de(origem, sessao):
    from urllib.parse import urlsplit
    with _robots_trava:
        if origem in _robots:
            return _robots[origem]
        falhou = _robots_falhou.get(origem)
        if falhou and time.time() - falhou["quando"] < ROBOTS_INACESSIVEL_SEGUNDOS:
            return falhou["regras"]
    try:
        extra = {"verify": _verify_de(urlsplit(origem).netloc)} if urlsplit(origem).netloc in CADEIA_INCOMPLETA else {}
        r = _pedir(origem, requests.Session.request, sessao, "GET", f"{origem}/robots.txt", timeout=30, allow_redirects=True, **extra)
        if r.status_code >= 500:
            # servidor com erro: vale como se o site pedisse que robôs não entrem (RFC 9309), ou seja, com pausa
            regras = {"regras": [(False, "/")], "atraso": None}
            _avisar_robots(origem, f"  robots.txt de {urlsplit(origem).netloc}: HTTP {r.status_code} (vale como pedido de "
                                   "pausa; os pedidos seguem)")
        elif r.status_code >= 400 or "<html" in r.text[:600].lower():
            regras = {"regras": [], "atraso": None}  # sem robots.txt: tudo permitido
        else:
            regras = _regras_robots(r.text)
    except HostIndisponivel:
        raise
    except requests.RequestException as e:
        # robots.txt que não abriu (site fora do ar, ou bloqueio): nada é aberto nesse site (o site não responde, e o
        # Crawl-delay não é conhecido) por ROBOTS_INACESSIVEL_SEGUNDOS, e depois se tenta ler de novo; quem pede recebe
        # erro de conexão, com o tipo do erro (tipo_do_erro), que também vai para o log uma vez por site
        tipo = tipo_do_erro(e)
        regras = {"regras": [(False, "/")], "atraso": None, "inacessivel": True, "tipo": tipo}
        _avisar_robots(origem, f"  robots.txt de {urlsplit(origem).netloc} não abriu: {tipo} ({type(e).__name__})")
        with _robots_trava:
            _robots_falhou[origem] = {"quando": time.time(), "regras": regras}
        return regras
    with _robots_trava:
        _robots[origem] = regras
    return regras


# servidores que não mandam o certificado intermediário (cadeia incompleta): a sessão completa a cadeia com
# ca_com_intermediario (sem desligar a verificação) em todo pedido a eles, inclusive o do robots.txt
CADEIA_INCOMPLETA = {
    "transparenciacamara.recife.pe.gov.br": "camara-recife",  # folha da Câmara do Recife (visto em 18/11/2026)
    "sapl.cmm.am.gov.br": "cmm-sapl",  # SAPL da Câmara de Manaus (visto em 19/11/2026)
    # verba da Alerj (assembleias/rj): certificado novo (AC Prodesp Site Seguro AR46 OV TLS CA 2026), sem o intermediário,
    # desde dez/2026 (visto em 17/12/2026); o erro aparecia como "o robots.txt não abriu"
    "docigp.alerj.rj.gov.br": "alerj-docigp",
}


def _verify_de(netloc):
    nome = CADEIA_INCOMPLETA.get(netloc)
    return ca_com_intermediario(netloc, nome) if nome else None


class SessaoEducada(requests.Session):
    """requests.Session que lê o robots.txt de cada site antes do primeiro pedido, só para as pausas: o Crawl-delay (um
    pedido por vez naquele site, com a pausa pedida), a pausa própria do endereço (PAUSAS) ou, onde o robots.txt pede
    que robôs não entrem, PAUSA_SE_O_ROBOTS_PROIBE. O robots.txt não impede nenhum pedido (regra no CLAUDE.md); o que
    impede é o site ter pedido para o robô parar (SITES_PARADOS -> SiteParado)."""

    def request(self, method, url, *args, **kwargs):
        from urllib.parse import urlsplit
        u = urlsplit(str(url))
        origem = f"{u.scheme}://{u.netloc}"
        parado = site_parado(url)
        if parado:
            raise SiteParado(f"{u.netloc}: o robô não abre este site ({parado[1]})")
        if u.netloc in CADEIA_INCOMPLETA and kwargs.get("verify") is None:
            kwargs["verify"] = _verify_de(u.netloc)
        if str(url).startswith(APIS_LIBERADAS):
            return _pedir(origem, super().request, method, url, *args, **kwargs)
        regras = _robots_de(origem, self)
        if regras.get("inacessivel"):  # o site não respondeu nem ao robots.txt: sem pedidos por um tempo
            raise RobotsInacessivel(f"o robots.txt de {u.netloc} não abriu ({regras.get('tipo') or 'tipo desconhecido'})",
                                    host=u.netloc, tipo=regras.get("tipo"))
        pausa = pausa_do_endereco(url)
        if pausa is not None:  # pausa própria do endereço (e o Crawl-delay, se for maior)
            _esperar_vez(origem, max(pausa, regras["atraso"] or 0))
            return _pedir(origem, super().request, method, url, *args, **kwargs)
        if regras["atraso"]:
            with _robots_trava:
                trava = _trava_host.setdefault(origem, threading.Lock())
            with trava:
                espera = _ultimo_pedido.get(origem, 0) + regras["atraso"] - time.time()
                if espera > 0:
                    dormir(espera)
                _ultimo_pedido[origem] = time.time()
                return _pedir(origem, super().request, method, url, *args, **kwargs)
        if not permitido(str(url), regras):  # o site prefere que robôs não entrem aqui: lemos, com pausa
            _esperar_vez(origem, PAUSA_SE_O_ROBOTS_PROIBE)
        return _pedir(origem, super().request, method, url, *args, **kwargs)


def _sessao():
    if not hasattr(_local, "s"):
        s = SessaoEducada()
        s.headers["User-Agent"] = USER_AGENT
        _local.s = s
    return _local.s


def ca_com_intermediario(host, nome):
    """Arquivo de certificados (as raízes do certifi mais um certificado intermediário) para um servidor que não manda o
    intermediário (cadeia incompleta). O intermediário vem do endereço "CA Issuers" (AIA) do próprio certificado do
    servidor e só entra se for o emissor desse certificado, for assinado por uma das raízes do certifi, estiver na
    validade e for de uma autoridade certificadora. A verificação do certificado nunca é desligada (regra do CLAUDE.md):
    o certificado do servidor é lido só para achar o endereço do intermediário, e todos os pedidos verificam a cadeia com
    este arquivo. Fica em dados/cache/certificados/<nome>.pem, refeito a cada 30 dias.
    Uso: sessao.verify = ca_com_intermediario("tomeconta.tce.pe.gov.br", "tcepe")."""
    import ssl
    import warnings
    from datetime import datetime, timezone

    import certifi
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding
    from cryptography.x509.oid import AuthorityInformationAccessOID

    from .config import CACHE
    destino = CACHE / "certificados" / f"{nome}.pem"
    raizes_pem = Path(certifi.where()).read_bytes()
    if cache_valido(destino, 30) and destino.read_bytes().startswith(raizes_pem[:4096]):
        return str(destino)
    folha = x509.load_pem_x509_certificate(ssl.get_server_certificate((host, 443), timeout=30).encode())
    aia = folha.extensions.get_extension_for_class(x509.AuthorityInformationAccess).value
    url = next(d.access_location.value for d in aia if d.access_method == AuthorityInformationAccessOID.CA_ISSUERS)
    der = _sessao().get(url, timeout=60).content  # pela sessão do projeto (pausas, User-Agent), como todo pedido
    inter = x509.load_der_x509_certificate(der) if not der.lstrip().startswith(b"-----") else x509.load_pem_x509_certificate(der)
    assinado = False
    for bloco in re.findall(rb"-----BEGIN CERTIFICATE-----.+?-----END CERTIFICATE-----", raizes_pem, re.S):
        try:
            with warnings.catch_warnings():  # uma ou outra raiz antiga do certifi tem número de série fora da norma
                warnings.simplefilter("ignore")
                raiz = x509.load_pem_x509_certificate(bloco)
            if raiz.subject != inter.issuer:
                continue
            inter.verify_directly_issued_by(raiz)
            assinado = True
            break
        except Exception:  # noqa: BLE001 — outra raiz com o mesmo nome, ou raiz que não se lê
            continue
    agora = datetime.now(timezone.utc)
    ca = inter.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    if not (assinado and ca and inter.subject == folha.issuer
            and inter.not_valid_before_utc <= agora <= inter.not_valid_after_utc):
        raise RuntimeError(f"o certificado intermediário de {host} ({url}) não confere com as raízes do certifi")
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_suffix(".tmp")
    tmp.write_bytes(raizes_pem.rstrip(b"\n") + b"\n\n# intermediario de " + host.encode() + b": " + url.encode() + b"\n"
                    + inter.public_bytes(Encoding.PEM))
    tmp.replace(destino)
    return str(destino)


def baixar(url, params=None, tentativas=4, timeout=90, **kw):
    """GET com novas tentativas em caso de erro temporário. 404 e 403 não se repetem: 403 ao robô identificado é bloqueio
    (CLAUDE.md), e a mesma pergunta teria a mesma resposta (até 12/2026, o 403 se repetia 4 vezes)."""
    verificar_prazo()
    for i in range(tentativas):
        try:
            r = _sessao().get(url, params=params, timeout=timeout, **kw)
            if r.status_code == 404:
                r.raise_for_status()
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code} em {r.url}", response=r)
            r.raise_for_status()
            return r
        except (HostIndisponivel, RobotsInacessivel):
            raise  # o site não responde: não adianta tentar de novo agora (o erro viria de novo sem pedido)
        except requests.HTTPError as e:
            if e.response is not None and e.response.status_code in (403, 404):
                raise
            if i == tentativas - 1:
                raise
        except requests.RequestException:
            if i == tentativas - 1:
                raise
        time.sleep(3 * (i + 1))


# ---------------------------------------------------------------- endereço que respondeu 403
# 403 ao robô identificado é bloqueio (CLAUDE.md): registrar e seguir. O mesmo endereço não é pedido de novo na mesma rodada.
# No GitHub Actions, cada etapa é um processo: a anotação vai para dados/cache/recusas_403.json (que o cache de downloads
# leva de uma rodada para a outra) e vale para a mesma execução do workflow (_execucao); fora dele, por RECUSA_403_HORAS.
# Arquivo de que já há cópia (os zips do TSE de eleição encerrada, arquivo_eleitoral) e as fotos do TSE: o pedido espera
# RECUSA_403_DIAS depois do 403, em qualquer execução (sem isso, o arquivo vencido seria pedido de novo toda semana). Em
# 22/12/2026, o zip de candidatos do TSE respondeu 403 ao GitHub e foi pedido 21 vezes (4 tentativas cada) na mesma rodada.
RECUSA_403_HORAS = 12
RECUSA_403_DIAS = 30
_recusados_403 = set()


def _arquivo_403():
    from .config import CACHE
    return CACHE / "recusas_403.json"


def _ler_403():
    try:
        arq = _arquivo_403()
        return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    except (OSError, ValueError):
        return {}


def anotar_403(url):
    """O endereço respondeu 403: não se pede de novo nesta rodada (recusado_403)."""
    _recusados_403.add(url)
    try:
        agora = time.time()
        d = {k: v for k, v in _ler_403().items()
             if isinstance(v, dict) and agora - float(v.get("quando") or 0) < RECUSA_403_DIAS * 86400}
        d[url] = {"execucao": _execucao(), "quando": agora}
        salvar_json(_arquivo_403(), dict(sorted(d.items())))
    except Exception:  # noqa: BLE001 — a anotação nunca atrapalha a coleta (a deste processo já está na memória)
        pass


def quando_403(url):
    """O instante (time.time) do último 403 anotado para o endereço, ou None."""
    ev = _ler_403().get(url)
    try:
        return float(ev.get("quando")) if isinstance(ev, dict) and ev.get("quando") else None
    except (TypeError, ValueError):
        return None


def recusado_403(url, dias=None):
    """True se o endereço respondeu 403 nesta rodada (neste processo, na mesma execução do workflow ou, fora do GitHub, nas
    últimas RECUSA_403_HORAS horas) ou, com `dias`, nos últimos `dias` dias, em qualquer execução (o arquivo de que já há
    cópia espera RECUSA_403_DIAS depois do 403)."""
    if url in _recusados_403:
        return True
    ev = _ler_403().get(url)
    quando = quando_403(url)
    if quando is None:
        return False
    idade = time.time() - quando
    if dias is not None and idade < dias * 86400:
        return True
    if _execucao():
        return ev.get("execucao") == _execucao()
    return idade < RECUSA_403_HORAS * 3600


def _e_403(e):
    resposta = getattr(e, "response", None)
    return resposta is not None and getattr(resposta, "status_code", None) == 403


# ---------------------------------------------------------------- arquivos de eleição do TSE
class ArquivoIndisponivel(Exception):
    """O arquivo não pôde ser baixado e não há cópia nenhuma no cache."""


_falhou_nesta_execucao = set()
_zips_conferidos = {}  # {(caminho, tamanho, data): abre?}: cada cópia é conferida uma vez por processo
_zips_avisados = set()


def zip_abre(caminho):
    """O zip em `caminho` abre (o índice do fim do arquivo se lê e lista algum arquivo)? Uma cópia cortada no meio do
    download ou estragada no cache não serve como cópia (arquivo_eleitoral)."""
    import zipfile
    try:
        st = Path(caminho).stat()
        chave = (str(caminho), st.st_size, st.st_mtime_ns)
        if chave not in _zips_conferidos:
            with zipfile.ZipFile(caminho) as z:
                _zips_conferidos[chave] = bool(z.namelist())
        return _zips_conferidos[chave]
    except (OSError, ValueError, EOFError, zipfile.BadZipFile):
        return False


_zips_inteiros = {}


def zip_inteiro(caminho):
    """O zip abre e cada arquivo dele passa na conferência do CRC (ZipFile.testzip)? Separa o zip estragado (cortado no
    download ou no cache: vale a cópia no Git) da leitura que falha com o zip inteiro (mudança no arquivo da fonte ou erro
    nosso: anotar_leitura). O resultado fica guardado por processo (pelo tamanho e pela data do arquivo)."""
    import zipfile
    try:
        st = Path(caminho).stat()
        chave = (str(caminho), st.st_size, st.st_mtime_ns)
        if chave not in _zips_inteiros:
            with zipfile.ZipFile(caminho) as z:
                _zips_inteiros[chave] = bool(z.namelist()) and z.testzip() is None
        return _zips_inteiros[chave]
    except Exception:  # noqa: BLE001 — qualquer erro na conferência do zip é zip estragado
        return False


def anotar_leitura(caminho, erro=None, fonte=None, **extra):
    """A leitura de um arquivo de fora que tem cópia no Git (o zip de candidaturas do TSE -> candidatos_tse_2024.csv das
    capitais e prefeito_vice_tse_2024.csv das Prefeituras; a lista oficial de quem está em exercício, em_exercicio.csv das
    Assembleias e Câmaras, assembleias.comum.lista_nao_abriu) ou no cache (o próprio zip do TSE, arquivo_eleitoral). Com
    `erro` (o zip que não se leu: mudança no arquivo da fonte ou erro nosso; a lista que não abriu), a cópia fica e a falha
    vai para a situação, na fonte (`fonte`), como recusa do tipo "leitura" em recusas_<lugar>.json, que a conferência não
    conta como lugar segurado (só as partes de camaras.json, prefeituras.json e assembleias.json contam); sem `erro`, a
    leitura voltou e a recusa anterior, se houver, passa a aceita. Decisão de
    12/2026: um cabeçalho mudado no TSE derrubaria a montagem das 18 capitais de uma vez (3 ou mais seguradas param a
    rodada), e a cópia tem o mesmo conteúdo do arquivo de 2024, que não muda."""
    rel = _rel(caminho)
    if erro:  # `extra`: campos a mais no evento (a lista oficial que ficou: lista_de, o dia dela, para a situação pública)
        _anotar(rel, {"estado": "recusado", "quando": _agora_iso(), "fonte": fonte, "tipo": "leitura", "texto": str(erro)[:300], **extra})
    else:
        _anotar(rel, {"estado": "aceito", "quando": _agora_iso(), "fonte": fonte})


# Dos arquivos do TSE, o cache guarda só as colunas usadas pelos robôs (todos leem pelo nome da coluna; testes_tse_cache
# confere). Coluna nova num robô: acrescentar aqui e trocar o nome do arquivo no cache, porque as cópias antigas não a têm.
COLUNAS_TSE = {
    "consulta_cand": frozenset({"CD_CARGO", "CD_ELEICAO", "DS_GENERO", "DS_SITUACAO_CANDIDATURA", "DS_SIT_TOT_TURNO", "DT_ELEICAO",
                                "NM_CANDIDATO", "NM_UE", "NM_URNA_CANDIDATO", "NR_TURNO", "SG_PARTIDO", "SG_UE", "SG_UF",
                                "SQ_CANDIDATO"}),
    "bem_candidato": frozenset({"CD_ELEICAO", "CD_TIPO_BEM_CANDIDATO", "SQ_CANDIDATO", "VR_BEM_CANDIDATO"}),
}
FONTE_TSE = "federal/tse"  # a fonte, na situação, do arquivo novo do TSE que não se leu (arquivo_eleitoral)
_colunas_conferidas = set()  # (caminho, tamanho, data) das cópias já conferidas neste processo


def _colunas_do_arquivo(caminho):
    """As colunas que ficam no cache de um zip do TSE, pelo nome exato do arquivo, <tipo>_<ano>.zip (None: não é um deles;
    outro arquivo do TSE com nome parecido, como consulta_cand_complementar_2024.zip, tem outras colunas)."""
    m = re.fullmatch(r"(\w+?)_\d{4}\.zip", Path(caminho).name)
    return COLUNAS_TSE.get(m[1]) if m else None


def so_colunas_usadas(origem, destino, colunas):
    """Grava em `destino` o zip de `origem` (caminho ou arquivo aberto) com os mesmos arquivos e, nos CSVs, só `colunas` (as
    que existirem, na ordem da fonte). ValueError se um CSV não tem nenhuma delas: o formato mudou, e um arquivo sem
    colunas passaria por um arquivo sem candidatos."""
    import csv
    import io
    import zipfile
    with zipfile.ZipFile(origem) as de, zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as para:
        for item in de.infolist():
            if item.is_dir():
                continue
            novo = zipfile.ZipInfo(item.filename, item.date_time)
            novo.compress_type = zipfile.ZIP_DEFLATED
            if not item.filename.lower().endswith(".csv"):
                para.writestr(novo, de.read(item))
                continue
            with de.open(item) as f, para.open(novo, "w", force_zip64=True) as g, \
                    io.TextIOWrapper(g, encoding="latin1", newline="") as saida:
                leitor = csv.reader(io.TextIOWrapper(f, encoding="latin1"), delimiter=";")
                cab = next(leitor, None)
                if cab is None:
                    continue
                ficam = [i for i, c in enumerate(cab) if c in colunas]
                if not ficam:
                    raise ValueError(f"{item.filename}: nenhuma das colunas conhecidas no cabeçalho")
                grava = csv.writer(saida, delimiter=";", quoting=csv.QUOTE_ALL, lineterminator="\n")
                grava.writerow([cab[i] for i in ficam])
                grava.writerows([linha[i] if i < len(linha) else "" for i in ficam] for linha in leitor if linha)


def _erros_de_zip():
    import csv
    import zipfile
    import zlib
    return (OSError, ValueError, EOFError, zipfile.BadZipFile, zlib.error, csv.Error, NotImplementedError, AttributeError)


def acertar_colunas_tse(caminho):
    """A cópia do cache guardada antes desta regra (com todas as colunas) passa a ter só as usadas, no lugar, sem baixar de
    novo e com a mesma data (a idade da cópia continua a do download, para o prazo de arquivo_eleitoral). A cópia que não se
    lê inteira fica como está, com aviso: quem a usa já sabe o que fazer com ela. True se o arquivo mudou."""
    import csv
    import io
    import os
    import zipfile
    caminho, colunas = Path(caminho), _colunas_do_arquivo(caminho)
    if colunas is None:
        return False
    tmp = caminho.with_name(f".novo.{caminho.name}")
    try:
        st = caminho.stat()
        chave = (str(caminho), st.st_size, st.st_mtime_ns)
        if chave in _colunas_conferidas:
            return False
        _colunas_conferidas.add(chave)

        def cabecalho(z, nome):
            with z.open(nome) as f:
                return next(csv.reader(io.TextIOWrapper(f, encoding="latin1"), delimiter=";"), [])
        with zipfile.ZipFile(caminho) as z:
            if all(colunas.issuperset(cabecalho(z, n)) for n in z.namelist() if n.lower().endswith(".csv")):
                return False
        so_colunas_usadas(caminho, tmp, colunas)
        os.utime(tmp, ns=(st.st_atime_ns, st.st_mtime_ns))
        tmp.replace(caminho)
        log(f"  {caminho.parent.name}/{caminho.name}: a cópia do cache ficou só com as colunas usadas")
        return True
    except _erros_de_zip() as e:
        log(f"  {caminho.parent.name}/{caminho.name}: a cópia do cache não se leu inteira ({type(e).__name__}); fica como está")
        return False
    finally:
        tmp.unlink(missing_ok=True)


def acertar_cache_tse(pasta=None):
    """acertar_colunas_tse em todos os zips do TSE de dados/cache (coletar.py, no começo de cada etapa): também os que a etapa
    não usa, porque o workflow guarda a pasta inteira."""
    from .config import CACHE
    return [a for a in sorted(Path(pasta or CACHE).glob("*/*.zip")) if _colunas_do_arquivo(a) and acertar_colunas_tse(a)]


def arquivo_eleitoral(url, destino: Path, dias=None, rotulo="Arquivo do TSE", timeout=600):
    """Um arquivo do TSE (zip de candidaturas ou de bens, cdn.tse.jus.br) em `destino`, no cache, baixado de novo quando passa
    de `dias` dias (None: só quando falta). O arquivo de eleição encerrada quase não muda (eleição suplementar, decisão da
    Justiça Eleitoral): se a atualização falhar (403, site fora do ar, resposta que não é zip) e já houver uma cópia, fica a
    cópia, com aviso no log; sem cópia nenhuma, ArquivoIndisponivel. Depois de uma falha, o endereço não é pedido de novo no
    mesmo processo; depois de um 403, nem na mesma rodada (recusado_403) e, com a cópia, só RECUSA_403_DIAS depois do 403,
    em qualquer execução. Em 22/12/2026, o zip de candidatos de 2024 (de 20/10) tinha passado dos 60 dias, o TSE respondeu
    403 ao GitHub, e 18 capitais ficaram sem montar com a cópia ali. Zip que não abre (cortado ou estragado, zip_abre) não
    conta como cópia: é pedido de novo e, se o pedido falhar, ArquivoIndisponivel (quem chama usa a cópia que tiver, como a
    dos candidatos das capitais no Git); o download novo só substitui a cópia se abrir. No cache ficam só as colunas usadas
    (COLUNAS_TSE): as outras saem antes de o arquivo ser gravado, e a cópia antiga é acertada na primeira leitura. O arquivo
    novo que veio com defeito ou sem nenhuma coluna conhecida vai também para a situação (FONTE_TSE, anotar_leitura), com a
    data da cópia que ficou, até um download dar certo."""
    import io
    from urllib.parse import urlsplit
    destino = Path(destino)
    e_zip = urlsplit(url).path.lower().endswith(".zip")
    copia = destino.exists() and (not e_zip or zip_abre(destino))
    if destino.exists() and not copia and str(destino) not in _zips_avisados:
        _zips_avisados.add(str(destino))  # o aviso sai uma vez por processo
        log(f"  {rotulo}: a cópia {destino.name} não abre (zip cortado ou estragado): não serve como cópia")
    if copia:
        acertar_colunas_tse(destino)
    if copia and (dias is None or cache_valido(destino, dias)):
        return destino
    defeito = None
    try:
        if recusado_403(url, RECUSA_403_DIAS if copia else None):
            quando = quando_403(url)
            if copia and quando:
                volta = datetime.fromtimestamp(quando + RECUSA_403_DIAS * 86400).strftime("%d/%m/%Y")
                raise requests.HTTPError(f"403 em {datetime.fromtimestamp(quando):%d/%m/%Y}; com a cópia, o pedido espera "
                                         f"{RECUSA_403_DIAS} dias (até {volta})")
            raise requests.HTTPError(f"403 nesta rodada em {url}; o pedido não se repete")
        if url in _falhou_nesta_execucao:
            raise requests.ConnectionError(f"{url} falhou antes neste processo; o pedido não se repete")
        log(f"{rotulo}: baixando {url.rsplit('/', 1)[-1]}" + (" (a cópia passou do prazo)" if destino.exists() else ""))
        conteudo = baixar(url, timeout=timeout).content
        if e_zip and not conteudo.startswith(b"PK"):
            raise ValueError(f"a resposta de {url} não é um arquivo zip")
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(f".novo.{destino.name}")
        colunas = _colunas_do_arquivo(destino) if e_zip else None
        if colunas is None:
            tmp.write_bytes(conteudo)
        else:
            try:
                so_colunas_usadas(io.BytesIO(conteudo), tmp, colunas)
            except _erros_de_zip() as e:
                tmp.unlink(missing_ok=True)
                if not isinstance(e, OSError):  # disco cheio ou sem permissão é deste computador, não do arquivo: só no log
                    defeito = f"{type(e).__name__}: {e}"
                raise ValueError(f"o zip baixado de {url} não abre ou mudou de formato ({type(e).__name__}: {e})") from e
        if e_zip and not zip_abre(tmp):
            tmp.unlink(missing_ok=True)
            raise ValueError(f"o zip baixado de {url} não abre (cortado no download?)")
        tmp.replace(destino)
        if colunas is not None:
            anotar_leitura(destino, fonte=FONTE_TSE)
        return destino
    except (requests.RequestException, SiteParado, ValueError) as e:
        _falhou_nesta_execucao.add(url)
        if _e_403(e):
            anotar_403(url)
        copia = datetime.fromtimestamp(destino.stat().st_mtime).strftime("%d/%m/%Y") if copia else None
        if defeito:
            anotar_leitura(destino, (f"fica a cópia de {copia}" if copia else "sem cópia no cache")
                           + f"; o arquivo novo do TSE não abre inteiro ou mudou de formato ({defeito})", FONTE_TSE)
        if not copia:
            raise ArquivoIndisponivel(f"{rotulo}: {e} (e não há cópia que abra no cache)") from e
        log(f"  {rotulo}: a atualização falhou ({e}); fica a cópia de {copia}")
        return destino


def host_da_falha(e):
    """O site de uma falha de quem não respondeu ou recusou (sem resposta, prazo esgotado, robots.txt que não abriu, disjuntor
    aberto, HTTP 403, 429 ou 5xx): as etapas da rodada do GitHub que caíram pelo mesmo site contam como uma causa só
    (coletar.py anota em $RUNNER_TEMP/causas.txt). None para os outros erros (de código, 404...), que contam por etapa."""
    from urllib.parse import urlsplit
    e = getattr(e, "origem", None) or e  # ano_novo.AnoCorrenteFalhou: o erro da fonte
    if isinstance(e, (RobotsInacessivel, HostIndisponivel)) and e.host:
        return e.host
    resposta = getattr(e, "response", None)
    if isinstance(e, requests.HTTPError):
        if resposta is None or not (resposta.status_code in (403, 429) or resposta.status_code >= 500):
            return None
        return urlsplit(str(resposta.url or "")).netloc or None
    if isinstance(e, (requests.ConnectionError, requests.Timeout)):
        pedido = getattr(e, "request", None)
        return urlsplit(str(getattr(pedido, "url", "") or "")).netloc or None
    return None


def cache_valido(caminho: Path, max_idade_dias=None):
    """Existe no cache e (se max_idade_dias for dado) não está velho demais."""
    if not caminho.exists():
        return False
    if max_idade_dias is None:
        return True
    return (time.time() - caminho.stat().st_mtime) < max_idade_dias * 86400


def dado_velho(caminho: Path, dias=1):
    """O arquivo de dados (em dados/, no Git) não existe ou foi gravado há mais de `dias` dias: hora de ler a fonte de novo.
    No GitHub Actions, todo arquivo do Git tem a data do checkout e parece recém-gravado em toda rodada: lá vale a anotação da
    gravação (`_anotar_gravado`, com o md5 do que foi gravado; arquivo do checkout diferente do gravado conta como velho).
    Com `dias` de até uma semana (JANELA_GITHUB_DIAS), só não conta como velho o que esta mesma execução do workflow
    (GITHUB_RUN_ID e a tentativa) já gravou: uma janela de tempo faria a rodada semanal pular a fonte que uma coleta manual
    leu na véspera, e a leitura seguinte ficaria quase 8 dias depois (revisão de 12/2026). Com mais de uma semana (fonte que
    se relê por mês, como os arquivos grandes do Portal da Transparência), vale também a gravação de outra execução, dentro
    de `dias`: sem isso, a rodada semanal baixaria tudo de novo toda semana. Na segunda tentativa (onde.segunda_tentativa,
    alguns dias depois da rodada de terça), a gravação de outra execução dentro de `dias` vale qualquer que seja a janela: o
    que a terça leu e gravou não é lido de novo na mesma semana (o governo federal, que roda junto com a Câmara e o Senado,
    remonta os brutos do que está no Git, sem baixar de novo o arquivo de viagens de ~150 MB). Pela data do arquivo, a verba da
    Alepa (PA) ficou parada em 01/10/2026 e os meses incompletos da verba da Alepi (PI) não foram relidos desde 18/11/2026
    (o site foi até ago/2026 nos dois). Para arquivo do cache (dados/cache, fora do Git, que o workflow recupera com a data
    original), `cache_valido` continua valendo."""
    import os
    if not caminho.exists():
        return True
    if not os.environ.get("GITHUB_ACTIONS"):
        return time.time() - caminho.stat().st_mtime > dias * 86400
    rel = _rel(caminho)
    if rel in _gravados:  # gravado neste processo
        return False
    g = _ler_gravados().get(rel) or {}
    try:
        if g["md5"] != _md5(caminho):
            return True
        if _execucao() and g.get("execucao") == _execucao():
            return False
        from . import onde
        janela = dias > JANELA_GITHUB_DIAS or onde.segunda_tentativa()
        return not (janela and time.time() - float(g["quando"]) <= dias * 86400)
    except (KeyError, TypeError, ValueError, OSError):
        return True


JANELA_GITHUB_DIAS = 7  # dado_velho no GitHub: janelas até aqui valem só dentro da mesma execução (a rodada é semanal)


# No GitHub Actions: os arquivos de dados gravados neste processo ({caminho relativo: hora}). No fim do processo vão, com a
# execução do workflow e a impressão do conteúdo, para dados/cache/gravados_em.json, que os passos seguintes leem e que o
# workflow guarda para as próximas rodadas (dado_velho). Anotação com mais de 90 dias sai.
_gravados = {}


def _execucao():
    """A execução do workflow ("id.tentativa"; vazio fora do GitHub Actions). Uma nova tentativa (re-run, que o GitHub deixa
    fazer até dias depois) é outra execução."""
    import os
    rid = os.environ.get("GITHUB_RUN_ID") or ""
    return f"{rid}.{os.environ.get('GITHUB_RUN_ATTEMPT') or '1'}" if rid else ""


def _arquivo_gravados():
    from .config import CACHE
    return CACHE / "gravados_em.json"


def _md5(caminho):
    import hashlib
    h = hashlib.md5()
    with open(caminho, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def _ler_gravados():
    try:
        arq = _arquivo_gravados()
        return json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
    except (OSError, ValueError):
        return {}


def _anotar_gravado(caminho):
    """Anota a gravação de um arquivo de dados (só no GitHub Actions; ver dado_velho). Nunca atrapalha a gravação."""
    import os
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    try:
        if not _gravados:
            import atexit
            atexit.register(_salvar_gravados)
        _gravados[_rel(caminho)] = time.time()
    except Exception:  # noqa: BLE001
        pass


def _salvar_gravados():
    """No fim do processo: junta as gravações deste processo às anteriores, com o md5 do conteúdo final. Se o processo for
    morto antes, nada é anotado, e o arquivo conta como velho (lê de novo)."""
    execucao = _execucao()
    if not _gravados or not execucao:
        return
    from .config import RAIZ
    try:
        novos = {rel: {"execucao": execucao, "quando": quando, "md5": _md5(RAIZ / rel)}
                 for rel, quando in _gravados.items() if (RAIZ / rel).exists()}
        if novos:
            antes = {k: v for k, v in _ler_gravados().items()
                     if isinstance(v, dict) and time.time() - float(v.get("quando") or 0) < 90 * 86400}
            salvar_json(_arquivo_gravados(), dict(sorted({**antes, **novos}.items())))
    except Exception:  # noqa: BLE001
        pass


def salvar_json(caminho: Path, dados):
    """Cache e arquivos de controle (troca de uma vez, sem comparar). Arquivo de dados: gravar_json."""
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(caminho.suffix + ".tmp")
    tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(caminho)


# ---------------------------------------------------------------- gravação segura
# Todo arquivo de dados (dados/ e site/dados/; cache e controle ficam de fora) é gravado por gravar_csv, gravar_json,
# gravar_texto ou gravar_com. O novo vai para um arquivo temporário ao lado, é comparado com o anterior e só troca o
# anterior se não perder cobertura grande. Recusa (fica o anterior, a falha vai para a situação, a rodada segue):
#   - o novo vem vazio e o anterior tinha linhas;
#   - um mês (CSV) ou um grupo (JSON: cidade, estado, órgão) que existia some;
#   - um mês ou grupo perde mais de 20% das entidades (pessoas, gabinetes, municípios), com pelo menos 3 a menos;
#   - um mês ou grupo perde mais da metade das linhas, com pelo menos 10 a menos.
# Redução legítima: quem chama passa motivo="..." (nunca por padrão); a redução vai para o log com o motivo.
# Arquivo "retrato" (só o último mês, como cargos_gabinetes.csv): com um mês só antes e depois, compara sem o mês.
PERDA_ENTIDADES, MINIMO_ENTIDADES = 0.2, 3
PERDA_LINHAS, MINIMO_LINHAS = 0.5, 10
# entidade de cada linha: a primeira destas colunas que existe no arquivo anterior e no novo (sem nenhuma: as linhas)
COLUNAS_ENTIDADE = ("cod_ibge", "id_deputado", "id_senador", "codigo_senador", "id_politico", "id_portal", "id_cota",
                    "id_funcional", "vereador_id", "setor_id", "id", "matricula", "gabinete", "deputado", "vereador",
                    "parlamentar", "nome", "token", "lotacao", "codigo", "chave", "carteira", "referencia", "orcamento",
                    "processo", "docid")
COLUNAS_MES = ("ano_mes", "aaaamm", "competencia", "mes_referencia")  # além de "ano" + "mes" e, por último, "data"
GRUPOS_JSON = ("cid", "org", "uf", "k")  # nos JSON do site, a lista "p" se divide por cidade, órgão, estado ou tipo
_fonte_atual = None  # a fonte em coleta (onde.registrar põe e tira), para a falha ir para a fonte certa
_recusas = []  # recusas desta execução: [{"arquivo", "fonte", "perdas"}]
_eventos = None  # dados/processados/recusas_<lugar>.json, lido uma vez
_seguradas = {}  # {arquivo: {valores}}: partes seguradas nesta execução pela trava da montagem (recusar_parte), que a
# gravação do arquivo por partes (gravar_json_por_parte) não pode dar como aceitas, porque a parte anterior delas voltou
# para os dados (até 19/12/2026, o aceite vinha logo depois da recusa, nas Câmaras e nas Prefeituras)


class _Ilegivel(Exception):
    pass


def _rel(caminho):
    from .config import RAIZ
    try:
        return str(Path(caminho).resolve().relative_to(RAIZ))
    except ValueError:
        return str(caminho)


def _aaaamm(serie):
    """'2026-08', '202608', '08/2026', '15/08/2026', '2026-08-15' -> 202608 (float; NaN quando não é mês)."""
    import pandas as pd
    s = serie.astype(str).str.strip()
    out = pd.Series(float("nan"), index=s.index)
    for rx, a, m in ((r"^(\d{4})-?(\d{2})(?:\D|$|\d{2}$)", 0, 1), (r"^(?:\d{1,2}/)?(\d{1,2})/(\d{4})", 1, 0)):
        x = s.str.extract(rx)
        if x.shape[1] < 2:
            continue
        ano, mes = pd.to_numeric(x[a], errors="coerce"), pd.to_numeric(x[m], errors="coerce")
        ok = out.isna() & ano.between(1990, 2100) & mes.between(1, 12)
        out[ok] = ano[ok] * 100 + mes[ok]
    return out


def _ler_tabela(caminho, sep=None, nrows=None):
    """O CSV como texto (dtype=str). Arquivo que não se lê (corrompido, gzip quebrado, codificação) -> _Ilegivel."""
    import gzip
    import zlib

    import pandas as pd
    try:
        if sep is None:
            abrir = gzip.open if str(caminho).endswith(".gz") else open
            with abrir(caminho, "rt", encoding="utf-8", errors="replace") as f:
                cab = f.readline()
            sep = ";" if cab.count(";") > cab.count(",") else ","
        return pd.read_csv(caminho, sep=sep, dtype=str, keep_default_na=False, low_memory=False, encoding="utf-8",
                           encoding_errors="replace", nrows=nrows)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()
    except (pd.errors.ParserError, UnicodeError, OSError, EOFError, zlib.error) as e:
        raise _Ilegivel(f"{type(e).__name__}: {e}") from e


def _colunas_mes(df, comuns, mes=None):
    """O mês (AAAAMM) de cada linha, pela coluna dada ou pelas de costume ("ano" + "mes", "ano_mes", "aaaamm"...). O
    formato é normalizado antes ("08", "8" e "2026-08" na coluna "mes" dão o mesmo mês)."""
    import pandas as pd
    cols = {c.lower(): c for c in df.columns if c in comuns}
    if mes:
        return _aaaamm(df[mes]) if mes in df.columns else None
    if "ano" in cols and "mes" in cols:
        ano = pd.to_numeric(df[cols["ano"]], errors="coerce")
        m = pd.to_numeric(df[cols["mes"]], errors="coerce")
        saida = ano * 100 + m.where(m.between(1, 12))
        completo = _aaaamm(df[cols["mes"]])  # "2026-08" na coluna do mês
        return saida.fillna(completo)
    for c in (*COLUNAS_MES, "data"):
        if c in cols:
            return _aaaamm(df[cols[c]])
    return None


# colunas que não são valor (códigos, datas, números de documento): fora da conferência de valores
_NAO_VALOR = re.compile(r"^(ano|mes|ano_mes|aaaamm|competencia|mes_referencia|data\w*|inicio|fim|lido_em|visto_em|"
                        r"pedido_em|cod\w*|id|id_\w+|\w+_id|matricula|cnpj\w*|cpf\w*|documento|numero|num_\w+|nota|nf|"
                        r"processo|empenho|docid|orcamento|token|carteira|sq\w*|ue|referencia|lote|folha|tp|parcial|"
                        r"x|achados|registros|linhas\w*|pessoas)$", re.I)


def _colunas_valor(df):
    """Colunas de valor: as que não são código nem data e têm número em pelo menos 80% das células preenchidas."""
    import pandas as pd
    saida = []
    for c in df.columns:
        if _NAO_VALOR.match(str(c)):
            continue
        s = df[c][df[c].astype(str).str.strip() != ""]
        if len(s) and pd.to_numeric(s, errors="coerce").notna().mean() >= 0.8:
            saida.append(c)
    return saida


def _cobertura_csv(df, comuns, mes=None, entidade=None, retrato=False, valores=None):
    """{grupo (mês ou "arquivo"): (entidades, linhas, {coluna de valor: células com valor diferente de zero})}."""
    import pandas as pd
    if not len(df):
        return {}
    ent = entidade if entidade in comuns else next((c for c in COLUNAS_ENTIDADE if c in comuns), None)
    meses = None if retrato else _colunas_mes(df, comuns, mes)
    chave = df[ent] if ent else df.astype(str).agg("|".join, axis=1)
    grupo = pd.Series(0, index=df.index) if meses is None else meses.fillna(0).astype(int)
    g = chave.groupby(grupo)
    n, t = g.nunique(), g.size()
    nz = {c: (pd.to_numeric(df[c], errors="coerce").fillna(0).abs() > 0.004).groupby(grupo).sum()
          for c in (valores or []) if c in df.columns}
    nome = (lambda k: "arquivo") if meses is None else int
    return {nome(k): (int(n[k]), int(t[k]), {c: int(s.get(k, 0)) for c, s in nz.items()}) for k in n.index}


def _cheio(v):
    return not (v is None or v == "" or v == [] or v == {} or (isinstance(v, (int, float)) and not isinstance(v, bool)
                                                                and abs(v) < 0.004))


def _cobertura_json(dados, grupo=None, chaves=None, pessoas=()):
    """{grupo: (itens, {campo: itens com o campo preenchido})}. Uma lista de objetos ("p") se divide por cidade, órgão,
    estado ou tipo (GRUPOS_JSON ou `grupo`); um dicionário de dicionários ou de listas (municípios em "m", cidades em
    vereadores/<uf>.json), por chave: cada chave é um grupo; nos dicionários de pessoas (`pessoas`: os nomes, ou True
    para o primeiro nível), que podem sair do cargo, conta o número de chaves. Os campos de cada objeto são conferidos
    (valor que vira vazio ou zero em todos). A mesma estrutura vale para qualquer tamanho. chaves: só estas chaves do
    primeiro nível contam."""
    out = {}

    def campos(objs):
        c = {}
        for x in objs:
            if isinstance(x, dict):
                for k, v in x.items():
                    c[k] = c.get(k, 0) + (1 if _cheio(v) else 0)
        return c

    def lista(nome, v):
        objs = [x for x in v[:300] if isinstance(x, dict)]
        ch = None
        if objs and len(objs) == len(v[:300]):
            ch = grupo or next((g for g in GRUPOS_JSON if sum(g in x for x in objs) >= 0.8 * len(objs)), None)
        if ch:
            por = {}
            for x in v:
                por.setdefault(f"{nome}/{ch}={x.get(ch)}" if nome else f"{ch}={x.get(ch)}", []).append(x)
            for k, xs in por.items():
                out[k] = (len(xs), campos(xs))
        else:
            out[nome or "lista"] = (len(v), campos(v))

    def dicionario(nome, v, de_pessoas):
        recipientes = [x for x in v.values() if isinstance(x, (dict, list))]
        if de_pessoas or not v or len(recipientes) < 0.8 * len(v):
            out[nome or "chaves"] = (len(v), campos(v.values()))
            return
        for k, x in v.items():
            itens = (sum(1 for y in x.values() if _cheio(y)) if isinstance(x, dict) else len(x)) if isinstance(x, (dict, list)) \
                else (1 if _cheio(x) else 0)
            out[f"{nome}/{k}" if nome else str(k)] = (itens, campos(x) if isinstance(x, list) else {})

    if isinstance(dados, list):
        lista("", dados)
    elif isinstance(dados, dict):
        if chaves:
            dados = {k: v for k, v in dados.items() if k in chaves}
        topo = {k: v for k, v in dados.items() if k not in ("meta", "_sobre") and isinstance(v, (list, dict))}
        if pessoas is True:
            dicionario("", topo, True)
        elif topo and all(isinstance(v, dict) for v in topo.values()) and len(topo) > 1 and \
                not any(k in ("p", "m", "e", "antigos", "estados", "saidos", "fotos") for k in topo):
            dicionario("", topo, False)  # o primeiro nível é feito de entidades (cidades em vereadores/<uf>.json)
        else:
            for k, v in topo.items():
                if isinstance(v, list):
                    lista(k, v)
                else:
                    dicionario(k, v, k in (pessoas or ()))
    return out


def _sem_nan(constante):
    """json.loads aceita NaN e Infinity (o json.dumps do Python os escreve quando falta um valor numa conta do pandas), mas o
    navegador não abre esse JSON (JSON.parse dá erro): o arquivo do site inteiro deixaria de abrir."""
    raise ValueError(f"{constante} no arquivo (o navegador não abre JSON com NaN ou Infinity)")


def _cobertura(caminho, tipo, comuns=None, valores=None, **opcoes):
    if tipo == "json":
        try:
            dados = json.loads(Path(caminho).read_text(encoding="utf-8"), parse_constant=_sem_nan)
        except (ValueError, UnicodeError, OSError) as e:
            raise _Ilegivel(f"{type(e).__name__}: {e}") from e
        return {k: (n, n, c) for k, (n, c) in
                _cobertura_json(dados, opcoes.get("grupo"), opcoes.get("chaves"), opcoes.get("pessoas", ())).items()}
    df = _ler_tabela(caminho, opcoes.get("sep"))
    return _cobertura_csv(df, df.columns if comuns is None else comuns, opcoes.get("mes"), opcoes.get("entidade"),
                          opcoes.get("retrato", False), valores)


def _nome_grupo(g):
    if isinstance(g, int):
        return "sem mês" if g == 0 else f"mês {g % 100:02d}/{g // 100}"
    return "o arquivo" if g == "arquivo" else g


def perdas_de_cobertura(antes, depois, tipo="csv", **opcoes):
    """Compara o arquivo anterior com o novo. Devolve [(grupo, antes, depois, unidade)] (vazia: pode trocar). O novo
    que não se lê sobe como _Ilegivel (recusa), qualquer que seja o anterior; o anterior que não se lê não impede nada.
    opcoes: mes (coluna do mês), entidade (coluna da entidade), retrato (compara sem o mês), sep (CSV); grupo, chaves e
    pessoas (JSON, ver _cobertura_json)."""
    comuns = valores = None
    if tipo == "csv":
        novo = _ler_tabela(depois, opcoes.get("sep"))  # o novo primeiro: ilegível, recusa
        try:
            velho = _ler_tabela(antes, opcoes.get("sep"))
        except _Ilegivel:
            return []  # o anterior não se lê: não há com o que comparar
        comuns = [c for c in novo.columns if c in velho.columns]
        valores = [c for c in _colunas_valor(velho) if c in comuns]
        d = _cobertura_csv(novo, comuns, opcoes.get("mes"), opcoes.get("entidade"), opcoes.get("retrato", False), valores)
        a = _cobertura_csv(velho, comuns, opcoes.get("mes"), opcoes.get("entidade"), opcoes.get("retrato", False), valores)
    else:
        d = _cobertura(depois, tipo, **opcoes)
        try:
            a = _cobertura(antes, tipo, **opcoes)
        except _Ilegivel:
            return []
    unidade = "linhas" if tipo == "csv" else "itens"
    if a and not d:
        return [("arquivo", sum(x[1] for x in a.values()), 0, unidade)]
    if tipo == "csv" and not opcoes.get("retrato") and len(a) == 1 and len(d) == 1 and set(a) != set(d) \
            and all(isinstance(k, int) and k for k in (*a, *d)) and max(d) > max(a):
        # retrato do último mês (só um mês antes e depois): compara sem o mês
        a = _cobertura_csv(velho, comuns, None, opcoes.get("entidade"), True, valores)
        d = _cobertura_csv(novo, comuns, None, opcoes.get("entidade"), True, valores)
    perdas = []
    for g, (ea, la, va) in sorted(a.items(), key=lambda x: str(x[0])):
        ed, ld, vd = d.get(g, (0, 0, {}))
        if la and not ld:
            perdas.append((g, la, 0, unidade))
        elif ea - ed >= MINIMO_ENTIDADES and ed < (1 - PERDA_ENTIDADES) * ea:
            perdas.append((g, ea, ed, "entidades" if tipo == "csv" else "itens"))
        elif la - ld >= MINIMO_LINHAS and ld < (1 - PERDA_LINHAS) * la:
            perdas.append((g, la, ld, "linhas"))
        else:
            # valores: a coluna (CSV) ou o campo (JSON) que tinha valor e ficou vazio ou zero (campo que deixou de
            # existir em todos os objetos é mudança de formato, feita no código, e não entra)
            for c, n in sorted(va.items()):
                if c not in vd:
                    continue
                m = vd[c]
                if (n >= MINIMO_ENTIDADES and m == 0) or (n - m >= MINIMO_LINHAS and m < (1 - PERDA_LINHAS) * n):
                    perdas.append((g, n, m, f"com \"{c}\" preenchido"))
                    break
    return perdas


def _texto_perdas(perdas, n=3):
    t = "; ".join(u if g == "ilegível" else f"{_nome_grupo(g)}: {a} para {d} {u}" for g, a, d, u in perdas[:n])
    return t + (f" (e mais {len(perdas) - n})" if len(perdas) > n else "")


def _arquivo_eventos(lugar):
    from .config import PROCESSADOS
    return PROCESSADOS / f"recusas_{lugar}.json"


def _lugar():
    import os
    return os.environ.get("CONTAS_ONDE") or ("exterior" if os.environ.get("GITHUB_ACTIONS") else "brasil")


def ler_recusas():
    """{arquivo: último evento} juntando os dois lugares: o evento mais recente vale ("recusado" ou "aceito")."""
    juntos = {}
    for lugar in ("exterior", "brasil"):
        arq = _arquivo_eventos(lugar)
        try:
            d = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
        except ValueError:
            d = {}
        for k, ev in d.items():
            if k not in juntos or instante(ev.get("quando"), lugar) > instante(juntos[k].get("quando"), juntos[k]["lugar"]):
                juntos[k] = {**ev, "lugar": lugar}
    return juntos


FUSO_BRASIL = timezone(timedelta(hours=-3))  # Brasília, sem horário de verão desde 2019


def _agora_iso():
    """Agora, com o fuso (o Mac grava na hora de Brasília e o GitHub em UTC; sem o fuso, eventos com menos de 3 h entre si
    podiam ficar fora de ordem)."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def instante(iso, lugar=None):
    """O instante (em UTC) de uma data ISO de evento de recusa. Sem o fuso (eventos de antes de 19/12/2026): a hora de
    Brasília no Mac ("brasil", e quando o lugar não é dado) e UTC no GitHub ("exterior"). Vazio ou ilegível: o começo dos
    tempos."""
    try:
        d = datetime.fromisoformat(str(iso or ""))
    except ValueError:
        return datetime.min.replace(tzinfo=timezone.utc)
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc if lugar == "exterior" else FUSO_BRASIL)
    return d.astimezone(timezone.utc)


def parte_no_arquivo(chave_evento, _lidos=None):
    """A parte de uma recusa ("<arquivo>#<chave>=<valor>") ainda existe no arquivo (alguém da lista "p" com aquela chave ou,
    quando <chave> é um dicionário do arquivo, como "m" em bens-interior/<uf>.json, a chave <valor> nele)? Lugar que saiu
    da base (cidade tirada da lista) não pode ficar recusado para sempre. Sem "#", ou sem o arquivo, True."""
    from .config import RAIZ
    if "#" not in chave_evento:
        return True
    arquivo, parte = chave_evento.split("#", 1)
    chave, _, valor = parte.partition("=")
    lidos = {} if _lidos is None else _lidos
    if (arquivo, chave) not in lidos:
        try:
            d = json.loads((RAIZ / arquivo).read_text(encoding="utf-8"))
            lidos[(arquivo, chave)] = ({str(k) for k in d[chave]} if isinstance(d.get(chave), dict)
                                       else {str(x.get(chave)) for x in d.get("p", [])})
        except (OSError, ValueError):
            lidos[(arquivo, chave)] = None
    return lidos[(arquivo, chave)] is None or valor in lidos[(arquivo, chave)]


def desde_da_recusa(ev):
    """O dia (ISO) em que começou a recusa em curso de um arquivo ou parte: "desde" (desde 19/12/2026); nos eventos de antes,
    "quando", que é o da última recusa."""
    return ev.get("desde") or ev.get("quando") or ""


def tipo_da_recusa(ev):
    """"trava" (a parte segurada pela trava da montagem, recusar_parte), "leitura" (a cópia no Git que ficou porque o arquivo
    de fora não se leu, anotar_leitura) ou "cobertura" (a gravação que perdia cobertura). Os
    eventos de antes de 19/12/2026 não têm o tipo: o da trava tem a perda "p/<chave>=<valor>" com 0 antes e 0 depois."""
    if ev.get("tipo"):
        return ev["tipo"]
    perdas = ev.get("perdas") or []
    return "trava" if perdas and all(str(x[0]).startswith("p/") and not x[1] and not x[2] for x in perdas) else "cobertura"


def _anotar(rel, evento):
    """Guarda a recusa (ou o aceite de um arquivo que tinha sido recusado) em dados/processados/recusas_<lugar>.json."""
    global _eventos
    lugar = _lugar()
    arq = _arquivo_eventos(lugar)
    if _eventos is None:
        try:
            _eventos = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else {}
        except ValueError:
            _eventos = {}
    ultimo = ler_recusas().get(rel)
    if evento["estado"] == "aceito":
        if not ultimo or ultimo["estado"] != "recusado":
            return
    else:
        # recusado de novo: fica o dia em que a recusa começou ("desde"); "quando" é o desta vez (o mais recente vale entre
        # os dois lugares). Até 19/12/2026, cada rodada punha a data do dia, e um lugar recusado havia semanas parecia
        # recusado desde a última rodada.
        evento = {**evento, "desde": (desde_da_recusa(ultimo) if ultimo and ultimo.get("estado") == "recusado" else None)
                  or evento["quando"]}
    _eventos[rel] = evento
    arq.parent.mkdir(parents=True, exist_ok=True)
    arq.write_text(json.dumps(dict(sorted(_eventos.items())), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _preparar(caminho, escrever, motivo, tipo, opcoes):
    """Grava o novo no temporário e compara com o anterior: {caminho, tmp, rel, perdas, motivo}."""
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tipo = tipo or ("json" if caminho.suffix == ".json" else "csv")
    p = {"caminho": caminho, "tmp": caminho.parent / f".novo.{caminho.name}", "rel": _rel(caminho), "motivo": motivo,
         "perdas": []}
    escrever(p["tmp"])
    try:
        if caminho.exists() and caminho.stat().st_size:
            p["perdas"] = perdas_de_cobertura(caminho, p["tmp"], tipo, **opcoes)
        elif tipo == "json":
            _cobertura(p["tmp"], tipo, **opcoes)  # sem anterior, o novo ainda tem de se ler
    except _Ilegivel as e:
        p["perdas"] = [("ilegível", 0, 0, f"o novo arquivo não se lê ({str(e)[:100]})")]
        # JSON que não abre (quebrado, ou com NaN ou Infinity) não entra nem com `motivo`, que só explica uma redução
        p["invalido"] = tipo == "json"
    return p


def _recusar(p, junto=""):
    texto = _texto_perdas(p["perdas"]) + junto
    log(f"  RECUSADO por perda de cobertura: {p['rel']}: {texto}. Fica o arquivo anterior.")
    _recusas.append({"arquivo": p["rel"], "fonte": _fonte_atual, "perdas": p["perdas"], "texto": texto})
    _anotar(p["rel"], {"estado": "recusado", "quando": _agora_iso(),
                       "fonte": _fonte_atual, "texto": texto,
                       "perdas": [[str(g), a, d, u] for g, a, d, u in p["perdas"][:20]]})


def _trocar(p):
    if p["perdas"]:
        log(f"  {p['rel']}: redução aceita ({p['motivo']}): {_texto_perdas(p['perdas'])}")
    p["tmp"].replace(p["caminho"])
    _anotar_gravado(p["caminho"])
    _anotar(p["rel"], {"estado": "aceito", "quando": _agora_iso(), "fonte": _fonte_atual})


def gravar_com(caminho, escrever, *, motivo=None, tipo=None, **opcoes):
    """Grava um arquivo de dados com segurança: escrever(tmp) grava o novo num arquivo temporário ao lado; se não perde
    cobertura grande (ver acima) ou se `motivo` explica a redução, o novo troca o anterior. Devolve True se trocou; se
    recusou, o anterior fica, a recusa vai para o log, para a situação (e para a fonte em coleta) e a função devolve
    False, sem erro: a rodada segue. tipo: "csv" ou "json" (sem ele, pela extensão; .gz conta como csv)."""
    p = None
    try:
        p = _preparar(caminho, escrever, motivo, tipo, opcoes)
        if p["perdas"] and (not motivo or p.get("invalido")):
            _recusar(p)
            return False
        _trocar(p)
        return True
    finally:
        tmp = Path(caminho).parent / f".novo.{Path(caminho).name}"
        if tmp.exists():
            tmp.unlink()


def gravar_varios(itens):
    """Vários arquivos que andam juntos (os dados e o arquivo de controle que diz o que já foi lido): todos ou nenhum.
    itens: [(DataFrame, caminho) ou (DataFrame, caminho, {argumentos do to_csv, motivo, mes, entidade, retrato})], com
    o controle por último. Compara todos antes de trocar; se um for recusado, nenhum é trocado (devolve False)."""
    prep = []
    try:
        for item in itens:
            df, caminho, op = item[0], item[1], dict(item[2]) if len(item) > 2 else {}
            motivo = op.pop("motivo", None)
            comp = {k: op.pop(k) for k in ("mes", "entidade", "retrato") if k in op}
            op.setdefault("index", False)
            prep.append(_preparar(caminho, lambda tmp, df=df, op=op: df.to_csv(tmp, **op), motivo, "csv",
                                  {**comp, "sep": op.get("sep")}))
        ruins = [p for p in prep if p["perdas"] and not p["motivo"]]
        if ruins:
            outros = [p["rel"] for p in prep if p not in ruins]
            for p in ruins:
                _recusar(p, f" (e não foram trocados: {', '.join(outros)})" if outros else "")
            return False
        for p in prep:
            _trocar(p)
        return True
    finally:
        for p in prep:
            if p["tmp"].exists():
                p["tmp"].unlink()


def gravar_csv(df, caminho, *, motivo=None, mes=None, entidade=None, retrato=False, **to_csv):
    """DataFrame -> CSV pela gravação segura. to_csv: os argumentos do DataFrame.to_csv (index=False por padrão)."""
    to_csv.setdefault("index", False)
    return gravar_com(caminho, lambda tmp: df.to_csv(tmp, **to_csv), motivo=motivo, tipo="csv", mes=mes,
                      entidade=entidade, retrato=retrato, sep=to_csv.get("sep"))


def gravar_linhas(caminho, campos, linhas, *, delimiter=",", motivo=None, dicionarios=True, extrasaction="raise",
                  lineterminator="\r\n", **opcoes):
    """Lista de dicionários (ou de listas, com dicionarios=False) -> CSV (módulo csv) pela gravação segura."""
    import csv

    def escrever(tmp):
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            if dicionarios:
                w = csv.DictWriter(f, fieldnames=campos, delimiter=delimiter, extrasaction=extrasaction,
                                   lineterminator=lineterminator)
                w.writeheader()
            else:
                w = csv.writer(f, delimiter=delimiter, lineterminator=lineterminator)
                if campos:
                    w.writerow(campos)
            w.writerows(linhas)
    return gravar_com(caminho, escrever, motivo=motivo, tipo="csv", sep=delimiter, **opcoes)


def gravar_texto(caminho, texto, *, motivo=None, tipo=None, **opcoes):
    """Texto já pronto (JSON ou CSV) pela gravação segura."""
    return gravar_com(caminho, lambda tmp: Path(tmp).write_text(texto, encoding="utf-8"), motivo=motivo, tipo=tipo,
                      **opcoes)


def gravar_json(caminho, dados, *, compacto=True, indent=None, final="", motivo=None, **opcoes):
    """Objeto -> JSON pela gravação segura. compacto: sem espaços (os arquivos do site); senão, com `indent`."""
    texto = (json.dumps(dados, ensure_ascii=False, separators=(",", ":")) if compacto and indent is None
             else json.dumps(dados, ensure_ascii=False, indent=indent)) + final
    return gravar_texto(caminho, texto, motivo=motivo, tipo="json", **opcoes)


def mesclar_por_parte(anterior, novo, recusadas, *, lista="p", chave="cid", partes=("meta", "cidades"), ajustar=None):
    """O novo com as partes `recusadas` (valores de `chave`, como texto) trocadas pelas do anterior: os itens de `lista`
    dessas partes e a entrada delas no dicionário `partes` (caminho dentro do JSON, como meta.cidades). ajustar(item,
    anterior, resultado) adapta um item que volta do anterior (índices de tabelas do meta, por exemplo)."""
    import copy
    saida = copy.deepcopy(novo)
    fica = [x for x in saida.get(lista, []) if str(x.get(chave)) not in recusadas]
    volta = [copy.deepcopy(x) for x in anterior.get(lista, []) if str(x.get(chave)) in recusadas]
    if ajustar:
        volta = [ajustar(x, anterior, saida) for x in volta]
    saida[lista] = fica + volta
    d_novo, d_ant = saida, anterior
    for k in partes:
        d_novo, d_ant = d_novo.setdefault(k, {}), (d_ant or {}).get(k) or {}
    for k in recusadas:
        if k in d_ant:
            d_novo[k] = copy.deepcopy(d_ant[k])
        else:
            d_novo.pop(k, None)
    return saida


def gravar_json_por_parte(caminho, dados, *, lista="p", chave="cid", partes=("meta", "cidades"), ajustar=None, motivo=None,
                          compacto=True):
    """Como gravar_json, num arquivo feito de partes (as cidades de camaras.json e prefeituras.json): a parte que perde
    cobertura fica como estava no anterior, e as outras entram com o dado novo. Em 03/11/2026, a folha de Salvador pela
    metade fez recusar o prefeituras.json inteiro e segurou os meses novos do Recife. A recusa de cada parte vai para a
    situação com a chave "<arquivo>#<chave>=<valor>" (só a fonte daquela parte fica marcada). Perda fora das partes
    (o arquivo todo, outro grupo): recusa o arquivo, como gravar_json. Devolve True se gravou (inteiro ou mesclado)."""
    caminho = Path(caminho)
    texto = json.dumps(dados, ensure_ascii=False, separators=(",", ":")) if compacto else json.dumps(dados, ensure_ascii=False)
    prefixo = f"{lista}/{chave}="
    p = None
    try:
        p = _preparar(caminho, lambda tmp: Path(tmp).write_text(texto, encoding="utf-8"), motivo, "json", {})
        # a parte segurada pela trava da montagem nesta execução (a anterior dela voltou para os dados) não é aceita aqui
        seguradas = _seguradas.get(p["rel"], set())
        if p.get("invalido"):
            _recusar(p)
            return False
        if not p["perdas"] or motivo:
            _trocar(p)
            _aceitar_partes(p["rel"], {str(x.get(chave)) for x in dados.get(lista, [])} - seguradas, chave)
            return True
        por_parte = {}
        for perda in p["perdas"]:
            g = str(perda[0])
            if not g.startswith(prefixo):
                _recusar(p)
                return False
            por_parte.setdefault(g[len(prefixo):], []).append(perda)
        anterior = json.loads(caminho.read_text(encoding="utf-8"))
    finally:
        tmp = caminho.parent / f".novo.{caminho.name}"
        if tmp.exists():
            tmp.unlink()
    mesclado = mesclar_por_parte(anterior, dados, set(por_parte), lista=lista, chave=chave, partes=partes, ajustar=ajustar)
    for valor, perdas in sorted(por_parte.items()):
        rel = f"{p['rel']}#{chave}={valor}"
        texto_p = _texto_perdas(perdas)
        log(f"  RECUSADO por perda de cobertura: {rel}: {texto_p}. Fica a parte anterior; as outras entram.")
        _recusas.append({"arquivo": rel, "fonte": _fonte_atual, "perdas": perdas, "texto": texto_p})
        _anotar(rel, {"estado": "recusado", "quando": _agora_iso(), "fonte": _fonte_atual,
                      "texto": texto_p, "perdas": [[str(g), a, d, u] for g, a, d, u in perdas[:20]]})
    ok = gravar_json(caminho, mesclado, compacto=compacto)
    if ok:
        _aceitar_partes(p["rel"], {str(x.get(chave)) for x in dados.get(lista, [])} - set(por_parte) - seguradas, chave)
    return ok


def gravar_json_por_chave(caminho, dados, *, dicionario="m", motivo_da_parte=None, compacto=True, final=""):
    """Como gravar_json_por_parte, num arquivo em que cada parte é uma chave de um dicionário (as cidades em "m" de
    site/dados/bens-interior/<uf>.json): a parte que perde cobertura fica como estava no anterior, e as outras entram com o
    dado novo. motivo_da_parte(chave, parte anterior, parte nova) devolve o motivo que aceita a redução daquela parte (com a
    prova de quem chama) ou None (fica a parte anterior). A recusa de cada parte vai para a situação com a chave
    "<arquivo>#<dicionario>=<chave>". Perda fora das partes: recusa o arquivo, como gravar_json. Até 12/2026, uma cidade
    (Deputado Irapuan Pinheiro, 15 para 10 nomes) segurava desde 12/12/2026 os bens do interior do Ceará inteiro. Devolve
    True se gravou (inteiro ou mesclado)."""
    caminho = Path(caminho)
    texto = (json.dumps(dados, ensure_ascii=False, separators=(",", ":")) if compacto
             else json.dumps(dados, ensure_ascii=False)) + final
    prefixo = f"{dicionario}/"
    todas = {str(k) for k in (dados.get(dicionario) or {})}
    p = None
    try:
        p = _preparar(caminho, lambda tmp: Path(tmp).write_text(texto, encoding="utf-8"), None, "json", {})
        if p.get("invalido"):
            _recusar(p)
            return False
        if not p["perdas"]:
            _trocar(p)
            _aceitar_partes(p["rel"], todas, dicionario)
            return True
        por_parte = {}
        for perda in p["perdas"]:
            g = str(perda[0])
            if not g.startswith(prefixo):
                _recusar(p)
                return False
            por_parte.setdefault(g[len(prefixo):], []).append(perda)
        anterior = json.loads(caminho.read_text(encoding="utf-8"))
    finally:
        tmp = caminho.parent / f".novo.{caminho.name}"
        if tmp.exists():
            tmp.unlink()
    ant, novo = anterior.get(dicionario) or {}, dados.get(dicionario) or {}
    mesclado = {**dados, dicionario: dict(novo)}
    aceitas, recusadas = [], set()
    for k, perdas in sorted(por_parte.items()):
        motivo = motivo_da_parte(k, ant.get(k), novo.get(k)) if motivo_da_parte else None
        if motivo:
            aceitas.append(f"{dicionario}={k}: {motivo}")
            continue
        recusadas.add(k)
        if k in ant:
            mesclado[dicionario][k] = ant[k]
        rel = f"{p['rel']}#{dicionario}={k}"
        texto_p = _texto_perdas(perdas)
        log(f"  RECUSADO por perda de cobertura: {rel}: {texto_p}. Fica a parte anterior; as outras entram.")
        _recusas.append({"arquivo": rel, "fonte": _fonte_atual, "perdas": perdas, "texto": texto_p})
        _anotar(rel, {"estado": "recusado", "quando": _agora_iso(), "fonte": _fonte_atual,
                      "texto": texto_p, "perdas": [[str(g), a, d, u] for g, a, d, u in perdas[:20]]})
    ok = gravar_json(caminho, mesclado, compacto=compacto, final=final, motivo="; ".join(aceitas) or None)
    if ok:
        _aceitar_partes(p["rel"], todas - recusadas, dicionario)
    return ok


def recusar_parte(caminho, chave, valor, texto):
    """Recusa de uma parte (uma cidade de camaras.json ou prefeituras.json, um estado de assembleias.json) por outro motivo
    que não a perda de cobertura (a trava da montagem, vereadores.comum.trava_cadeiras; o evento leva "tipo": "trava"): o
    log, as recusas desta execução e a situação, com a chave "<arquivo>#<chave>=<valor>" e o grupo "p/<chave>=<valor>" (a
    fonte daquela parte fica marcada, situacao._fontes_da_recusa). Quem chama decide o que fica no arquivo (a parte
    anterior)."""
    rel = f"{_rel(Path(caminho))}#{chave}={valor}"
    _seguradas.setdefault(_rel(Path(caminho)), set()).add(str(valor))
    log(f"  RECUSADO: {rel}: {texto}. Fica a parte anterior; as outras entram.")
    perdas = [(f"p/{chave}={valor}", 0, 0, texto)]
    _recusas.append({"arquivo": rel, "fonte": None, "perdas": perdas, "texto": texto})
    _anotar(rel, {"estado": "recusado", "quando": _agora_iso(), "fonte": None, "tipo": "trava",
                  "texto": texto, "perdas": [list(x) for x in perdas]})


def aceitar_partes(caminho, valores, chave):
    """As partes `valores` de `caminho` que tinham sido recusadas e agora passaram: o aceite vai para a situação (e elas
    deixam de estar seguradas nesta execução, se uma montagem anterior do mesmo processo as segurou)."""
    rel = _rel(Path(caminho))
    _seguradas[rel] = _seguradas.get(rel, set()) - {str(v) for v in valores}
    _aceitar_partes(rel, {str(v) for v in valores}, chave)


def _aceitar_partes(rel, valores, chave):
    """Partes que tinham sido recusadas e agora entraram: o aceite vai para a situação."""
    for arquivo, ev in ler_recusas().items():
        if arquivo.startswith(f"{rel}#{chave}=") and ev.get("estado") == "recusado" and arquivo.split("=", 1)[1] in valores:
            _anotar(arquivo, {"estado": "aceito", "quando": _agora_iso(), "fonte": _fonte_atual})


def recusas_desde(marca, fonte=None):
    """As recusas desta execução a partir da posição `marca` (de len(util._recusas)), só as da fonte, se dada."""
    return [r for r in _recusas[marca:] if fonte is None or r["fonte"] == fonte]


def ler_json(caminho: Path):
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def numero_br(texto):
    """'R$ 46.366,19' -> 46366.19 ; '' -> None."""
    if texto is None:
        return None
    t = str(texto).replace("R$", "").replace("\xa0", " ").strip()
    if t in ("", "-", "—"):
        return None
    t = t.replace(".", "").replace(",", ".")
    try:
        return round(float(t), 2)
    except ValueError:
        return None


def normalizar_nome(nome):
    """Maiúsculas, sem acentos e sem espaços duplos — para comparar nomes de fontes diferentes."""
    if not nome:
        return ""
    t = unicodedata.normalize("NFKD", str(nome))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", t).strip().upper()


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


def recursos_ckan(pagina, pausa=10):
    """Arquivos de um conjunto de dados de um portal CKAN, pela página do conjunto (/dataset/<nome>): [{id, name, url}].
    O robots.txt desses portais pede que robôs não usem a API (/api/) e 10 s entre os pedidos (Crawl-delay); a página do
    conjunto e os arquivos (/dataset/.../download/...) bastam, e são o caminho usado desde antes de 08/10/2026."""
    from bs4 import BeautifulSoup
    verificar_prazo()
    r = _sessao().get(pagina, timeout=120)
    r.raise_for_status()
    dormir(pausa)
    saida, sopa = [], BeautifulSoup(r.text, "lxml")
    for li in sopa.select("li.resource-item"):
        titulo, baixar_ = li.select_one("a.heading"), li.select_one("a.resource-url-analytics")
        if titulo and baixar_ and baixar_.get("href"):
            nome = titulo.get("title") or titulo.get_text(" ", strip=True)
            saida.append({"id": li.get("data-id"), "name": re.sub(r"\s+", " ", nome).strip(), "url": baixar_["href"]})
    if not saida:  # tema diferente (Fortaleza): os links de download direto, com o nome do arquivo
        vistos = set()
        for a in sopa.select('a[href*="/resource/"][href*="/download/"]'):
            if a["href"] not in vistos:
                vistos.add(a["href"])
                m = re.search(r"/resource/([^/]+)/download/([^/?#]+)", a["href"])
                saida.append({"id": m.group(1) if m else None, "name": m.group(2) if m else a["href"], "url": a["href"]})
    if not saida:
        raise ValueError(f"{pagina}: nenhum arquivo na página do conjunto de dados (o leiaute mudou?)")
    return saida
