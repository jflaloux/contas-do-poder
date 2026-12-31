"""A virada da posse dos governadores no GitHub (.github/workflows/posse-2027.yml): publica o site depois da 0h de
06/01/2027 (EC 111/2021), para o HTML das páginas já trazer os eleitos.

Por que existe: o site escolhe o governador pelo dia (o bloco "el" de site/dados/governadores.json). No navegador, a troca
acontece sozinha à 0h; no HTML pronto (o que os buscadores e as prévias de link leem), só num build feito nesse dia, e o
build só roda quando chega algo ao main. Quem cuida do projeto dispara a tarefa à mão na véspera, e ela espera; se
ninguém disparar, os horários agendados do workflow fazem o mesmo, com o atraso do GitHub (horas).

O que publica: só o que já está no main, mais as datas das páginas (publicacao/lastmod.json). Nenhum robô roda, nenhum dado
muda. Nunca publica duas vezes: antes, olha se o site no ar já mostra os eleitos e se já chegou ao main algum commit feito
depois da 0h (qualquer push desse dia também faz o build).

Uso (só pelo workflow; precisa do git, do Node e da internet):
  ENSAIO=nao python3 rotina/posse_2027.py esperar     confere a janela e espera até 23h50 (1º job)
  ENSAIO=nao python3 rotina/posse_2027.py publicar    espera até 0h05, publica e confere no ar (2º job)
  python3 rotina/posse_2027.py ensaiar                faz tudo com o dia simulado (GERAR_HOJE), menos o commit e o push

Sem ENSAIO=nao (variável vazia ou com qualquer outro valor), tudo é ensaio: "esperar" e "publicar" recusam, e o commit e o
push recusam por conta própria (_enviar e Mundo.git). "ensaiar" nunca publica, seja qual for a variável.

TEMPORÁRIO: sai do projeto em 08/01/2027, antes da rodada de 12/01. Quem tira: quem cuida dos dados. A lista do que sai está no README,
"A virada de 06/01/2027".
Testes, com horas simuladas: python3 rotina/testes_posse_2027.py
"""
import html
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BRASILIA = timezone(timedelta(hours=-3))  # sem horário de verão desde 2019
DIA = "2027-01-06"
POSSE_TXT = "com posse em 06/01/2027"  # a linha sobre o eleito em /governadores, que só existe até a véspera

ABRE = datetime(2027, 1, 5, 18, 15, tzinfo=BRASILIA)  # antes disso, a espera não caberia no limite de 6 h do job
TROCA_DE_JOB = datetime(2027, 1, 5, 23, 50, tzinfo=BRASILIA)  # o 2º job começa aqui, com folga para o GitHub achar um servidor
MEIA_NOITE = datetime(2027, 1, 6, 0, 0, tzinfo=BRASILIA)
PUBLICA = datetime(2027, 1, 6, 0, 5, tzinfo=BRASILIA)
FECHA = datetime(2027, 1, 7, 0, 0, tzinfo=BRASILIA)

REPO = "jflaloux/contas-do-poder"
PAGINA = "https://contasdopoder.com/governadores"
RODADA = f"https://api.github.com/repos/{REPO}/actions/workflows/atualizar-dados.yml/runs?per_page=20"
ASSUNTO = "Posse de 06/01/2027: o site com os governadores eleitos"
LASTMOD = "publicacao/lastmod.json"
TENTATIVAS = 5
ESPERA_NO_AR = 20 * 60  # o build do Cloudflare Pages leva poucos minutos
INTERVALO = 20
BUILD_MAX, LASTMOD_MAX = 600, 400  # segundos; o pior caso do 2º job tem de caber no prazo dele (90 min; há teste)
PULL = "git pull --ff-only (se recusar, git pull --no-rebase; nunca rebase)"
SAIDA = ("A saída: qualquer push para o main em 06/01 publica o site com os eleitos (o build usa o dia de Brasília), com "
         f"{PULL} antes; ou rodar esta tarefa de novo.")
DEPOIS = f"Este commit entrou só no GitHub: antes de qualquer push ou rodada no computador, {PULL}."


class Falha(Exception):
    """A razão, em palavras, de a tarefa acabar em vermelho."""


# ------------------------------------------------------------------ o relógio e a janela

def fase(agora):
    """"cedo", "esperar", "publicar" ou "tarde": o que se pode fazer a esta hora."""
    if agora < ABRE:
        return "cedo"
    if agora < PUBLICA:
        return "esperar"
    return "publicar" if agora < FECHA else "tarde"


def hora(d):
    return d.astimezone(BRASILIA).strftime("%d/%m/%Y %Hh%M")


class Mundo:
    """O que vem de fora: o relógio, a pasta do repositório, os comandos e a internet (os testes trocam)."""
    raiz = RAIZ
    ensaio = True  # só principal() muda, com ENSAIO=nao

    def agora(self):
        return datetime.now(BRASILIA)

    def dormir(self, segundos):
        time.sleep(segundos)

    def dizer(self, texto):
        print(texto, flush=True)

    def resumo(self, texto):
        self.dizer(texto)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
                f.write(texto + "\n\n")

    def git(self, *args, pode_falhar=False):
        if self.ensaio and args[0] in ("commit", "push"):
            raise Falha(f"é um ensaio: git {args[0]} recusado.")
        r = subprocess.run(["git", *args], cwd=self.raiz, capture_output=True, text=True, timeout=300)
        if r.returncode and not pode_falhar:
            raise Falha(f"git {args[0]} falhou: {(r.stderr or r.stdout).strip()[-400:]}")
        return r

    def baixar(self, url, cabecalhos=None):
        """(código HTTP, texto). Sem resposta: código 0 e o erro."""
        pedido = urllib.request.Request(url, headers={"User-Agent": "ContasDoPoder (contasdopoder.com)", **(cabecalhos or {})})
        try:
            with urllib.request.urlopen(pedido, timeout=30) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, ""
        except (OSError, ValueError) as e:  # URLError, prazo, conexão cortada
            return 0, str(e)

    def _ambiente(self):
        # no ensaio, o build é feito como se fosse o dia da posse; no dia, com o relógio de verdade
        amb = {k: v for k, v in os.environ.items() if not k.startswith("GERAR_") and k != "GH_TOKEN"}
        return {**amb, "GERAR_HOJE": DIA} if self.ensaio else amb

    def build(self):
        """O HTML de /governadores num build feito agora, numa pasta à parte (não toca em publicar/ nem no lastmod.json)."""
        with tempfile.TemporaryDirectory(prefix="posse-") as tmp:
            r = subprocess.run(["node", "publicacao/gerar.mjs"], cwd=self.raiz, capture_output=True, text=True, timeout=BUILD_MAX,
                               env={**self._ambiente(), "GERAR_SAIDA": tmp})
            if r.returncode:
                raise Falha(f"o build do site (node publicacao/gerar.mjs) falha com o que está no main; nada foi publicado: "
                            f"{(r.stderr or r.stdout).strip()[-600:]}")
            arq = Path(tmp) / "governadores.html"
            return arq.read_text(encoding="utf-8") if arq.exists() else ""

    def lastmod(self):
        """Refaz publicacao/lastmod.json (nunca falha: sem ele, fica o anterior, com um aviso)."""
        r = subprocess.run(["bash", "rotina/lastmod.sh", "180"], cwd=self.raiz, capture_output=True, text=True, timeout=LASTMOD_MAX,
                           env=self._ambiente())
        self.dizer(r.stdout.strip())


def esperar_ate(m, alvo, motivo):
    dito = None
    while (falta := (alvo - m.agora()).total_seconds()) > 0:
        if dito is None or dito - falta >= 1800:
            m.dizer(f"{hora(m.agora())}: esperando até {hora(alvo)} ({motivo}); faltam {int(falta // 60)} min.")
            dito = falta
        m.dormir(min(falta, 60))


# ------------------------------------------------------------------ quem são os eleitos e o que a página mostra

def eleitos(raiz):
    """{uf: nome} de quem governa desde a posse, pelos dados que estão no main: o bloco "el" (até a rodada seguinte à posse) ou,
    depois dela, o próprio governador. No estado com a posse segurada (rotina/segurar_posse.py), quem está no cargo."""
    estados = json.loads((Path(raiz) / "site/dados/governadores.json").read_text(encoding="utf-8"))["e"]
    curado = Path(raiz) / "dados/governadores/governadores.json"
    segurados = {e["uf"] for e in json.loads(curado.read_text(encoding="utf-8")) if e.get("posse_segurada")} if curado.exists() else set()
    saida = {}
    for e in estados:
        if (e.get("el") or {}).get("de") == DIA:
            saida[e["uf"].lower()] = e["el"]["gov"]["n"]
        elif e["gov"]["de"] >= DIA:
            saida[e["uf"].lower()] = e["gov"]["n"]
        elif e["uf"] in segurados:
            saida[e["uf"].lower()] = e["gov"]["n"]
    if len(saida) != 27:
        raise Falha(f"os dados do main trazem {len(saida)} dos 27 governadores que tomam posse em 06/01/2027 "
                    "(site/dados/governadores.json, bloco \"el\"); nada foi publicado.")
    return saida


LINHA = re.compile(r'<a href="/governador/([a-z]{2})">[^<]*</a><small class="tabela-gov__obs">([^<]*)</small>')


def ler_pagina(texto, nomes):
    """O que o HTML de /governadores mostra: ("eleitos", 27), ("antes", quantos já trocaram) ou ("nao_reconhecida", linhas)."""
    linhas = {uf: html.unescape(t) for uf, t in LINHA.findall(texto)}
    if set(linhas) != set(nomes):
        return "nao_reconhecida", len(linhas)
    certos = sum(1 for uf, t in linhas.items() if t.split(" · ")[0].strip() == nomes[uf] and POSSE_TXT not in t)
    return ("eleitos" if certos == len(nomes) else "antes"), certos


def ler_no_ar(m, nomes):
    """Como ler_pagina, com a página no ar (sem cópia guardada no caminho), ou ("sem_resposta", o que veio)."""
    codigo, texto = m.baixar(f"{PAGINA}?posse={int(m.agora().timestamp())}", {"Cache-Control": "no-cache"})
    return ler_pagina(texto, nomes) if codigo == 200 else ("sem_resposta", f"HTTP {codigo}" if codigo else texto[:200])


def esperar_no_ar(m, nomes, prazo=ESPERA_NO_AR):
    fim = m.agora() + timedelta(seconds=prazo)
    while True:
        estado = ler_no_ar(m, nomes)
        if estado[0] == "eleitos" or m.agora() >= fim:
            return estado
        m.dormir(INTERVALO)


EM_PALAVRAS = {"eleitos": "mostra os 27 eleitos", "antes": "ainda mostra a véspera da posse", "nao_reconhecida": "tem um formato que a "
               "conferência não reconhece", "sem_resposta": "não respondeu"}


def frase(estado):
    return f"{EM_PALAVRAS[estado[0]]} ({estado[1]}{' de 27 já trocados' if estado[0] == 'antes' else ''})"


# ------------------------------------------------------------------ o main e a rodada semanal

def atualizar_main(m):
    """Põe a pasta igual ao main do GitHub: o que chegou enquanto a tarefa esperava entra no que se publica."""
    for tentativa in range(TENTATIVAS):
        r = m.git("fetch", "--quiet", "--depth=50", "origin", "main", pode_falhar=True)
        if not r.returncode:
            break
        m.dormir(INTERVALO)
    else:
        raise Falha(f"o main não pôde ser lido ({r.stderr.strip()[-300:]}); nada foi publicado. {SAIDA}")
    m.git("reset", "--quiet", "--hard", "FETCH_HEAD")


def depois_da_meia_noite(m):
    """[(hash, assunto)] dos commits do main feitos depois da 0h de 06/01: o push deles já fez um build com os eleitos."""
    saida = []
    for l in m.git("log", "-50", "--format=%h%x09%ct%x09%s").stdout.splitlines():
        h, quando, assunto = l.split("\t", 2)
        if int(quando) >= MEIA_NOITE.timestamp():
            saida.append((h, assunto))
    return saida


def rodada_em_andamento(m):
    """A rodada semanal de dados está rodando (ou na fila)? Sem resposta da API, conta como sim: aí o commit vai vazio, que
    nunca dá conflito com o dela."""
    ficha = os.environ.get("GH_TOKEN")
    base = {"Accept": "application/vnd.github+json"}
    # a lista é pública: se a chave do job, que só tem contents, não servir para ela, o pedido vai sem chave; o log diz qual abriu
    for como, cab in ([("com a chave do job", {**base, "Authorization": f"Bearer {ficha}"})] if ficha else []) + [("sem chave", base)]:
        codigo, texto = m.baixar(RODADA, cab)
        if codigo == 200 and texto.lstrip().startswith("{"):
            m.dizer(f"A lista das rodadas abriu {como}.")
            return any(r.get("status") != "completed" for r in json.loads(texto).get("workflow_runs", []))
        m.dizer(f"A lista das rodadas não abriu {como} (HTTP {codigo}).")
    m.dizer("::warning::A lista das rodadas não abriu: conta como rodada em andamento.")
    return True


# ------------------------------------------------------------------ os dois jobs

def _so_de_verdade(m):
    if m.ensaio:
        raise Falha("sem ENSAIO=nao, isto é um ensaio, e este passo não roda: nada foi publicado.")


def _na_janela(m, fases):
    if fase(m.agora()) not in fases:
        raise Falha(f"São {hora(m.agora())} em Brasília, fora da janela da posse: nada foi publicado.")


def esperar(m):
    """1º job: confere a data e espera; True se o 2º deve rodar. Fora da janela, nada se publica: a execução à mão acaba em
    vermelho, para quem apertou cedo não achar que está tudo certo, e a agendada sai sem erro."""
    _so_de_verdade(m)
    agora = m.agora()
    if fase(agora) in ("cedo", "tarde"):
        if os.environ.get("GITHUB_EVENT_NAME") == "schedule":
            m.resumo(f"Horário agendado às {hora(agora)} (Brasília), fora da janela da posse: nada foi publicado.")
            return False
        raise Falha(f"São {hora(agora)} em Brasília, fora da janela da posse ({hora(ABRE)} a {hora(FECHA - timedelta(minutes=1))}): "
                    "nada foi publicado." + (" Aperte de novo dentro da janela." if fase(agora) == "cedo" else ""))
    esperar_ate(m, TROCA_DE_JOB, "o 2º job publica depois da 0h")
    m.resumo(f"{hora(m.agora())}: segue para o 2º job, que publica a partir de {hora(PUBLICA)}.")
    return True


def publicar(m):
    """2º job: publica uma vez e confere no ar."""
    _so_de_verdade(m)
    _na_janela(m, ("esperar", "publicar"))
    esperar_ate(m, PUBLICA, "a posse é à 0h")
    atualizar_main(m)
    nomes = eleitos(m.raiz)
    no_ar = ler_no_ar(m, nomes)
    m.dizer(f"No ar, agora: /governadores {frase(no_ar)}.")
    if no_ar[0] == "eleitos":
        m.resumo(f"{hora(m.agora())}: o site no ar já mostra os 27 eleitos. Nada a publicar.")
        return "ja_no_ar"

    esperou = False
    for tentativa in range(1, TENTATIVAS + 1):
        if tentativa > 1:
            m.dormir(15)
            atualizar_main(m)
            nomes = eleitos(m.raiz)
        novos = depois_da_meia_noite(m)
        if novos:  # um push depois da 0h já faz o build com os eleitos: só confere
            m.dizer("Já chegou ao main depois da 0h: " + "; ".join(f"{h} {a[:70]}" for h, a in novos[:5]) + ". Esperando o build.")
            nosso = next((h for h, a in novos if a == ASSUNTO), None)
            # a espera pelo build de outro é uma só, para o pior caso caber no prazo do job; a do nosso é a última coisa que se faz
            no_ar = esperar_no_ar(m, nomes, ESPERA_NO_AR if nosso or not esperou else 0)
            esperou = True
            if no_ar[0] == "eleitos":
                m.resumo(f"{hora(m.agora())}: publicado pelo commit {novos[0][0]}, feito depois da 0h; o site mostra os 27 eleitos.")
                return "publicado_por_outro"
            if nosso:
                raise Falha(f"esta tarefa já enviou o commit {nosso} ao main, e /governadores {frase(no_ar)} depois de "
                            f"{ESPERA_NO_AR // 60} min. Não envia outra vez: veja o build no Cloudflare Pages. {SAIDA}")
            m.dizer(f"O build desse commit não apareceu (/governadores {frase(no_ar)}): a tarefa envia o dela.")
        if tentativa == 1:
            _preparar(m, nomes)
        # nas outras, o commit vai vazio sobre o main novo: refazer o build e as datas a cada vez não caberia no prazo do job
        enviado, r = _enviar(m)
        if r.returncode:
            m.dizer(f"O push não entrou (tentativa {tentativa} de {TENTATIVAS}): {r.stderr.strip()[-300:]}")
            continue
        m.resumo(f"{hora(m.agora())}: commit {enviado} enviado ao main. Esperando o build do Cloudflare Pages. {DEPOIS}")
        no_ar = esperar_no_ar(m, nomes)
        if no_ar[0] != "eleitos":
            raise Falha(f"o commit {enviado} entrou no main, mas /governadores {frase(no_ar)} depois de {ESPERA_NO_AR // 60} min: "
                        f"veja o build no Cloudflare Pages. {SAIDA}")
        m.resumo(f"{hora(m.agora())}: no ar, /governadores mostra os 27 eleitos.")
        return "publicado"
    raise Falha(f"o push não entrou depois de {TENTATIVAS} tentativas; nada foi publicado. {SAIDA}")


def _enviar(m):
    """O único trecho que faz commit e push. Recusa por conta própria o ensaio e a hora errada, venha de onde vier."""
    _so_de_verdade(m)
    _na_janela(m, ("publicar",))
    m.git("commit", "--quiet", "--allow-empty", "-m", ASSUNTO)
    return m.git("rev-parse", "--short", "HEAD").stdout.strip(), m.git("push", "origin", "HEAD:main", pode_falhar=True)


def _preparar(m, nomes):
    """O build com o que está no main tem de passar e mostrar os eleitos; depois, as datas das páginas (menos com a rodada
    semanal em andamento: ela também grava o lastmod.json, e o commit vazio não dá conflito)."""
    local = ler_pagina(m.build(), nomes)
    m.dizer(f"Build do main: /governadores {frase(local)}.")
    if local[0] == "antes":
        raise Falha(f"o build do main ainda não mostra os eleitos ({local[1]} de 27); nada foi publicado. {SAIDA}")
    if local[0] != "eleitos":  # a página mudou de formato: publicar não faz mal; a conferência no ar é que vai acusar
        m.dizer("::warning::A conferência não reconhece o formato de /governadores; a tarefa publica mesmo assim.")
    if rodada_em_andamento(m):
        m.dizer("A rodada semanal de dados está em andamento: o commit vai vazio, sem o lastmod.json, para não dar conflito com ela.")
    else:
        m.lastmod()
        m.git("add", "--", LASTMOD)
    mudou = [l[3:] for l in m.git("status", "--porcelain").stdout.splitlines()]
    if set(mudou) - {LASTMOD}:
        raise Falha(f"mudou mais do que {LASTMOD} ({', '.join(sorted(set(mudou) - {LASTMOD})[:5])}); nada foi publicado.")


def ensaiar(m):
    """O que o dia faz, menos o commit e o push. Não passa por publicar() nem por _enviar(), e liga a trava do git. O envio ao main
    não se prova aqui: o job do ensaio só tem chave de leitura."""
    m.ensaio = True
    agora = m.agora()
    m.dizer(f"Ensaio às {hora(agora)} (Brasília): nada será publicado. Sem o ensaio, a esta hora, a tarefa "
            + {"cedo": "acabaria em vermelho, sem publicar.", "tarde": "acabaria em vermelho, sem publicar.",
               "esperar": f"esperaria até {hora(PUBLICA)}.", "publicar": "publicaria agora."}[fase(agora)])
    atualizar_main(m)
    nomes = eleitos(m.raiz)
    no_ar = ler_no_ar(m, nomes)
    m.dizer(f"No ar, agora: /governadores {frase(no_ar)}.")
    _preparar(m, nomes)
    conta = m.git("diff", "--cached", "--stat").stdout.strip().splitlines()
    m.git("reset", "--quiet", "--hard", "HEAD")
    if no_ar[0] in ("sem_resposta", "nao_reconhecida"):
        raise Falha(f"ensaio com problema: a página no ar {frase(no_ar)}.")
    m.resumo("Ensaio certo: o build com o dia 06/01/2027 mostra os 27 eleitos e a página no ar abre daqui. O commit teria: "
             f"{conta[-1].strip() if conta else 'nada (vazio, só para fazer o build)'}. Nada foi publicado. O envio ao main não se testa "
             "no ensaio, que só tem chave de leitura.")


PASSOS = {"esperar": esperar, "publicar": publicar, "ensaiar": ensaiar}


def principal(args, m=None):
    m = m or Mundo()
    m.ensaio = os.environ.get("ENSAIO") != "nao"  # vazia, ausente ou com valor estranho: ensaio
    if len(args) != 1 or args[0] not in PASSOS:
        m.dizer(__doc__)
        return 2
    try:
        resultado = PASSOS[args[0]](m)
        if args[0] == "esperar" and os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write(f"segue={'sim' if resultado is True else 'nao'}\n")
    except (Falha, subprocess.TimeoutExpired) as e:
        texto = " ".join(str(e).split())  # numa linha só, e com o % protegido: o que veio de fora não pode virar comando do log
        m.dizer("::error::" + texto.replace("%", "%25"))
        m.resumo(f"FALHOU: {texto}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
