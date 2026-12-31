"""TEMPORÁRIO: sai do projeto em 08/01/2027, com a tarefa da posse (README, "A virada de 06/01/2027").

O commit de emergência da virada da posse: se a tarefa do GitHub (posse-2027.yml) não publicar na madrugada de 06/01/2027, ele faz o
mesmo efeito, à mão. Qualquer commit que chega ao main depois da 0h de 06/01 (Brasília) faz o Cloudflare Pages montar o site com os
eleitos.

O commit é vazio: tem os mesmos arquivos do main em que foi criado, então não muda nenhum dado, não depende de um build feito aqui e
não dá conflito. A tarefa leva também as datas das páginas para o mapa do site (publicacao/lastmod.json); sem elas, o site é o mesmo, e a
rodada seguinte as põe. A própria tarefa envia um commit vazio quando a rodada semanal está em andamento.

Uso, no computador do projeto:
  python3 rotina/posse_emergencia.py criar          em 05/01, depois do último push do dia: cria o commit sobre o main do GitHub, testa
                                                    e mostra o hash. Não envia nada
  python3 rotina/posse_emergencia.py enviar HASH    em 06/01, a partir de 0h05: envia e confere no ar

"enviar" recusa antes de 0h05 (o build ainda seria o da véspera) e se o site já mostra os eleitos. Se a tarefa já tiver publicado, o main
andou, e o GitHub recusa o envio sozinho (nunca se força). O envio vai só ao GitHub: o "git push" comum vai também ao Codeberg, que
aceitaria o commit que o GitHub recusa, e os dois ficariam diferentes. Depois, antes de qualquer outro push: git pull --ff-only.

Testes: python3 rotina/testes_virada_2027.py"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import posse_2027 as P  # noqa: E402

GITHUB = f"https://github.com/{P.REPO}.git"
REF = "refs/copias/posse-emergencia"  # local: não vai no push
ASSUNTO = "Posse de 06/01/2027: publica o site com os governadores eleitos (envio à mão)"
TEXTO = f"""{ASSUNTO}

Commit vazio, sem mudança em nenhum arquivo: chega ao main depois da 0h de 06/01/2027 só para o site ser montado de novo nesse dia. A data dele, 0h05, é a hora a partir da qual ele vale.

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
"""


def _git(pasta, *args, env=None):
    r = subprocess.run(["git", "-C", str(pasta), *args], capture_output=True, text=True, timeout=300, env={**os.environ, **(env or {})})
    return r.returncode, (r.stdout.strip() if r.returncode == 0 else (r.stderr or r.stdout).strip())


def git(pasta, *args, env=None):
    rc, texto = _git(pasta, *args, env=env)
    if rc:
        raise P.Falha(f"git {args[0]} falhou: {texto[-300:]}")
    return texto


def nomes_do(m, commit):
    """Quem governa desde a posse, pelos dados desse commit (e não pelos da pasta, que pode estar atrás do main)."""
    with tempfile.TemporaryDirectory() as tmp:
        for arq in ("site/dados/governadores.json", "dados/governadores/governadores.json"):
            rc, texto = _git(m.raiz, "show", f"{commit}:{arq}")
            if rc == 0:
                (Path(tmp) / arq).parent.mkdir(parents=True)
                (Path(tmp) / arq).write_text(texto, encoding="utf-8")
        return P.eleitos(tmp)


def main_do_github(m):
    git(m.raiz, "fetch", "--quiet", GITHUB, "main")
    return git(m.raiz, "rev-parse", "FETCH_HEAD")


def criar(m):
    base = main_do_github(m)
    arvore = git(m.raiz, "rev-parse", f"{base}^{{tree}}")
    # a data do commit é 0h05 de 06/01, e não a de agora: a tarefa reconhece pela data o que chegou depois da 0h e, se um horário de
    # reserva dela chegar logo depois do envio, espera este build em vez de publicar outra vez (posse_2027.depois_da_meia_noite)
    novo = git(m.raiz, "commit-tree", arvore, "-p", base, "-m", TEXTO, env={"GIT_COMMITTER_DATE": P.PUBLICA.isoformat()})
    testar(m, novo, base)
    git(m.raiz, "update-ref", REF, novo)
    m.dizer(f"Commit de emergência: {novo}\nCriado às {P.hora(m.agora())} sobre o main {base[:7]}, sem mudar nenhum arquivo. Vale só enquanto o main for esse.\n"
            f"Para enviar, a partir de 0h05 de 06/01: python3 rotina/posse_emergencia.py enviar {novo}")
    return novo


def testar(m, novo, base):
    """Numa cópia à parte: os mesmos arquivos do main; o build de 06/01 mostra os 27 eleitos; o envio entra se o main for o mesmo; e é
    recusado, sem mudar nada, se a tarefa já tiver publicado."""
    if git(m.raiz, "rev-parse", f"{novo}^") != base or git(m.raiz, "diff", "--name-only", base, novo):
        raise P.Falha("o commit de emergência não é vazio sobre o main.")
    with tempfile.TemporaryDirectory(prefix="posse-emergencia-") as tmp:
        copia, remoto = Path(tmp) / "copia", Path(tmp) / "remoto.git"
        git(m.raiz, "clone", "--quiet", "--shared", "--no-checkout", str(m.raiz), str(copia))
        git(copia, "checkout", "--quiet", "--detach", novo)
        nomes = nomes_do(m, novo)
        velha, m.raiz, m.ensaio = m.raiz, copia, True  # ensaio: o build é o de 06/01/2027, e o git da tarefa recusa commit e push
        try:
            estado = P.ler_pagina(m.build(), nomes)
        finally:
            m.raiz = velha
        if estado[0] != "eleitos":
            raise P.Falha(f"o build desse commit em 06/01 não mostra os 27 eleitos (/governadores {P.frase(estado)}).")
        git(m.raiz, "clone", "--quiet", "--shared", "--bare", str(m.raiz), str(remoto))
        no_remoto = lambda: git(remoto, "rev-parse", "refs/heads/main")
        for ja_publicou in (False, True):
            topo = git(copia, "commit-tree", f"{base}^{{tree}}", "-p", base, "-m", P.ASSUNTO) if ja_publicou else base
            git(copia, "push", "--quiet", "--force", str(remoto), f"{topo}:refs/heads/main")  # o main de mentira, só nesta cópia
            rc, texto = _git(copia, "push", str(remoto), f"{novo}:refs/heads/main")
            if (rc != 0) is not ja_publicou or no_remoto() != (topo if ja_publicou else novo):
                raise P.Falha(f"no teste, o envio {'entrou por cima da tarefa' if ja_publicou else 'não entrou'}: {texto[-200:]}")
    m.dizer("Testado numa cópia: os mesmos arquivos do main, o build de 06/01 mostra os 27 eleitos, o envio entra, e é recusado se a tarefa já "
            "tiver publicado.")


def enviar(m, hash_):
    agora = m.agora()
    if not P.PUBLICA <= agora < P.FECHA:
        raise P.Falha(f"são {P.hora(agora)}: só se envia de {P.hora(P.PUBLICA)} ao fim do dia (antes, o build ainda seria o da véspera). Nada foi enviado.")
    if git(m.raiz, "log", "-1", "--format=%s", hash_) != ASSUNTO or git(m.raiz, "diff", "--name-only", f"{hash_}^", hash_):
        raise P.Falha(f"{hash_} não é o commit de emergência. Nada foi enviado.")
    novo, base = git(m.raiz, "rev-parse", hash_), git(m.raiz, "rev-parse", f"{hash_}^")
    topo = main_do_github(m)
    nomes = nomes_do(m, topo)
    estado = P.ler_no_ar(m, nomes)
    if estado[0] == "eleitos":
        m.dizer(f"{P.hora(agora)}: o site já mostra os 27 governadores da posse. Nada a enviar.")
        return
    if topo != novo:
        if topo != base:
            chegou = git(m.raiz, "log", "--format=%h %s", f"{base}..{topo}")[:400]
            raise P.Falha(f"o main andou desde que este commit foi criado, e o GitHub o recusaria. Chegou: {chegou}. Nada foi enviado. Se foi depois da 0h, "
                          "esse push já faz o build: espere uns minutos e abra /governadores. Se a página não mudar, crie outro (criar) e envie.")
        rc, texto = _git(m.raiz, "push", GITHUB, f"{novo}:refs/heads/main")
        if rc:
            raise P.Falha(f"o GitHub recusou o envio: {texto[-300:]}. Nada mudou no main.")
        m.dizer(f"{P.hora(m.agora())}: enviado. Esperando o build do Cloudflare Pages.")
    estado = P.esperar_no_ar(m, nomes)
    if estado[0] != "eleitos":
        raise P.Falha(f"o commit está no main, mas /governadores {P.frase(estado)} depois de {P.ESPERA_NO_AR // 60} min: veja o build no Cloudflare Pages.")
    m.dizer(f"{P.hora(m.agora())}: no ar, com os 27 governadores da posse. {P.DEPOIS}")


def principal(args, m=None):
    m = m or P.Mundo()
    try:
        if args == ["criar"]:
            criar(m)
        elif len(args) == 2 and args[0] == "enviar":
            enviar(m, args[1])
        else:
            print(__doc__)
            return 2
    except (P.Falha, subprocess.TimeoutExpired) as e:
        m.dizer(f"PAROU: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
