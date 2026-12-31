"""Testes de rotina/etapa-github.sh (tempo de cada etapa, prazo geral, códigos de saída, rodada retomada), do passo de
conferência do workflow, da rede de segurança (coleta/retomada.py, avisar-rodada.sh, o passo de salvar) e da conta do
orçamento, com um `python`, um `timeout` e um `gh` de mentira num PATH temporário. Não coleta nada nem abre a internet.

    python3 -m coleta.testes_rodada
"""
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SCRIPT = RAIZ / "rotina" / "etapa-github.sh"
WORKFLOW = RAIZ / ".github" / "workflows" / "atualizar-dados.yml"


def executar():
    falhas, total = [], 0

    def caso(nome, ok):
        nonlocal total
        total += 1
        if not ok:
            falhas.append(nome)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "bin").mkdir()
        # python de mentira: grava os argumentos e sai com STUB_RC; timeout de mentira: tira as opções e roda o resto
        # (na segunda tentativa, `python -m coleta.onde repetir <etapa>` sai com STUB_REPETIR: 0 roda, 1 não roda)
        (tmp / "bin" / "python").write_text('#!/bin/bash\necho "$@" >> "$RUNNER_TEMP/chamadas.txt"\n'
                                            '[ "$1 $2 $3" = "-m coleta.onde repetir" ] && exit "${STUB_REPETIR:-0}"\n'
                                            'exit "${STUB_RC:-0}"\n')
        (tmp / "bin" / "timeout").write_text('#!/bin/bash\n[ "$1" = "-k" ] && shift 2\nshift\nexec "$@"\n')
        for f in (tmp / "bin").iterdir():
            f.chmod(0o755)

        def rodar(etapa, minutos, rc=0, essencial="", prazo_em=None, retomar=None, etapas=None, repetir=0, limpar=True):
            for f in ("etapas.txt", "chamadas.txt", *(("repetidas.txt", "entrada-invalida.txt") if limpar else ())):
                (tmp / f).unlink(missing_ok=True)
            env = {**os.environ, "PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "RUNNER_TEMP": str(tmp), "STUB_RC": str(rc),
                   "STUB_REPETIR": str(repetir)}
            env.pop("PRAZO_FIM", None)
            # o workflow põe RETOMAR e ETAPAS no ambiente de todos os passos (inclusive o dos testes): o teste escolhe o seu (em
            # 22/10/2026, a retomada caiu aqui porque os casos herdaram RETOMAR=true e as etapas normais não rodaram)
            env.pop("RETOMAR", None)
            env.pop("ETAPAS", None)
            if retomar is not None:
                env["RETOMAR"] = retomar
            if etapas is not None:
                env["ETAPAS"] = etapas
            if prazo_em is not None:
                env["PRAZO_FIM"] = str(int(time.time()) + prazo_em)
            r = subprocess.run(["bash", str(SCRIPT), etapa, str(minutos), essencial], cwd=RAIZ, env=env, capture_output=True, text=True)
            ler = lambda f: (tmp / f).read_text().strip() if (tmp / f).exists() else ""
            return r.returncode, ler("etapas.txt"), ler("chamadas.txt"), r.stdout

        # o script nunca termina com erro, e anota código e duração
        for rc in (0, 1, 3, 5, 124, 137):
            sai, etapas, _, _ = rodar("tce", 10, rc=rc)
            caso(f"código {rc}: o script sai com 0", sai == 0)
            caso(f"código {rc}: anotado", re.fullmatch(rf"tce {rc} \d+", etapas) is not None)
        # o tempo máximo da etapa vai para --tempo-max (em segundos)
        _, _, chamadas, _ = rodar("senado", 10)
        caso("--tempo-max em segundos", chamadas == "coletar.py senado --tempo-max 600")
        # prazo geral: com PRAZO_FIM daqui a 80 min e reserva de 70, sobram 10 min: a etapa de 40 min recebe 10
        _, _, chamadas, _ = rodar("tce", 40, prazo_em=80 * 60)
        caso("o prazo geral encurta a etapa", re.fullmatch(r"coletar.py tce --tempo-max (5[89]\d|600)", chamadas) is not None)
        # sem sobra (menos de 2 min depois da reserva): pulada, e anotada
        sai, etapas, chamadas, _ = rodar("tce", 40, prazo_em=71 * 60)
        caso("sem sobra, a etapa é pulada", sai == 0 and chamadas == "" and etapas == "tce pulada-por-tempo 0")
        # etapa essencial ignora o prazo geral
        _, etapas, chamadas, _ = rodar("padronizar", 30, essencial="essencial", prazo_em=60)
        caso("essencial roda mesmo sem prazo", chamadas == "coletar.py padronizar --tempo-max 1800" and etapas.startswith("padronizar 0"))
        # rodada retomada: a etapa de coleta não roda nem é anotada; a essencial roda
        sai, etapas, chamadas, _ = rodar("camara", 130, retomar="true")
        caso("retomada: a coleta não roda", sai == 0 and chamadas == "" and etapas == "")
        _, etapas, chamadas, _ = rodar("padronizar", 30, essencial="essencial", retomar="true")
        caso("retomada: a essencial roda", chamadas == "coletar.py padronizar --tempo-max 1800" and etapas.startswith("padronizar 0"))
        _, etapas, chamadas, _ = rodar("senado", 10, retomar="false")
        caso("RETOMAR=false: a coleta roda", chamadas == "coletar.py senado --tempo-max 600")
        # a montagem da retomada (coletar.py montar) é essencial: roda na retomada e é anotada
        _, etapas, chamadas, _ = rodar("montar", 20, essencial="essencial", retomar="true")
        caso("retomada: a montagem roda", chamadas == "coletar.py montar --tempo-max 1200" and etapas.startswith("montar 0"))

        # segunda tentativa (ETAPAS, README "Plano B"): só as etapas da lista, cada uma depois de `coleta.onde repetir`
        repetidas = lambda: (tmp / "repetidas.txt").read_text().split() if (tmp / "repetidas.txt").exists() else []
        sai, etapas, chamadas, _ = rodar("camara", 130, etapas="camara senado atividade")
        caso("segunda tentativa: a etapa da lista passa pela regra e roda",
             sai == 0 and chamadas.splitlines() == ["-m coleta.onde repetir camara", "coletar.py camara --tempo-max 7800"]
             and etapas.startswith("camara 0") and repetidas() == ["camara"])
        sai, etapas, chamadas, _ = rodar("tce", 120, etapas="camara senado atividade")
        caso("segunda tentativa: a etapa fora da lista não roda nem é anotada", sai == 0 and chamadas == "" and etapas == "")
        _, etapas, chamadas, _ = rodar("camara", 130, etapas="camara, senado")
        caso("segunda tentativa: a lista aceita vírgula", "coletar.py camara --tempo-max 7800" in chamadas)
        _, etapas, chamadas, _ = rodar("executivo", 15, etapas="camara senado", limpar=False)
        caso("segunda tentativa: o governo federal roda junto com a Câmara (sem a regra: deu certo na terça)",
             chamadas == "coletar.py executivo --tempo-max 900" and etapas.startswith("executivo 0"))
        _, etapas, chamadas, _ = rodar("executivo", 15, etapas="atividade")
        caso("segunda tentativa: sem a Câmara e o Senado, o governo federal não roda", chamadas == "" and etapas == "")
        sai, etapas, chamadas, out = rodar("camara", 130, etapas="camara senado", repetir=1)
        caso("segunda tentativa: a etapa que a regra recusa (bloqueio, já repetida, deu certo) não roda",
             sai == 0 and chamadas == "-m coleta.onde repetir camara" and etapas == "" and repetidas() == []
             and "não roda na segunda tentativa" in out)
        _, etapas, chamadas, _ = rodar("executivo", 15, etapas="camara senado", limpar=False)
        caso("segunda tentativa: com a Câmara e o Senado recusados, o governo federal não roda", chamadas == "")
        _, etapas, chamadas, _ = rodar("padronizar", 30, essencial="essencial", etapas="camara")
        caso("segunda tentativa: a essencial roda", chamadas == "coletar.py padronizar --tempo-max 1800")
        _, _, chamadas, _ = rodar("camara", 130, retomar="true", etapas="camara")
        caso("retomada com segunda tentativa: a etapa da lista roda", chamadas.endswith("coletar.py camara --tempo-max 7800"))
        _, _, chamadas, _ = rodar("executivo", 15, retomar="true", etapas="camara", limpar=False)
        caso("retomada com segunda tentativa: o governo federal vem do pacote, não roda", chamadas == "")
        _, _, chamadas, _ = rodar("senado", 15, retomar="true", etapas="camara")
        caso("retomada com segunda tentativa: a etapa fora da lista não roda", chamadas == "")
        _, etapas, chamadas, _ = rodar("camara", 130, etapas="")
        caso("ETAPAS vazia (rodada agendada): tudo roda, sem a regra", chamadas == "coletar.py camara --tempo-max 7800")
        _, etapas, chamadas, _ = rodar("camara", 130, etapas="  ")
        caso("ETAPAS só com espaços: rodada normal", chamadas == "coletar.py camara --tempo-max 7800")
        # revisão de 24/12/2026: só nomes de ETAPAS_REPETIVEIS; qualquer outra coisa é erro, e só as essenciais rodam (até
        # então, uma aspa sem par ou só uma vírgula virava rodada completa e relia tudo na mesma semana)
        for entrada in ('camara"', ",", "camara tce", "*", "camara;senado", "Camara"):
            sai, etapas, chamadas, out = rodar("camara", 130, etapas=entrada)
            caso(f"entrada etapas inválida ({entrada!r}): nada roda, erro claro e anotado para o passo final",
                 sai == 0 and chamadas == "" and etapas == "camara entrada-etapas-invalida 0" and "::error::Entrada etapas inválida" in out)
        sai, etapas, chamadas, out = rodar("camara", 130, etapas="camara\n::warning::linha injetada\r\n%0A::error::outra")
        caso("entrada etapas com quebra de linha: o erro sai numa linha só, sem comando do workflow vindo da entrada",
             chamadas == "" and [l for l in out.splitlines() if l.startswith("::")] == [l for l in out.splitlines()
                                                                                         if l.startswith("::error::Entrada")]
             and len([l for l in out.splitlines() if l.startswith("::")]) == 1 and "%250A" in out
             and "::warning::linha injetada" in out.splitlines()[[l.startswith("::error::") for l in out.splitlines()].index(True)])
        sai, etapas, chamadas, out = rodar("senado", 15, etapas=",", limpar=False)
        caso("entrada etapas inválida: a etapa seguinte também não roda, sem repetir o erro",
             chamadas == "" and etapas == "" and "::error::" not in out and "não roda" in out)
        _, etapas, chamadas, _ = rodar("executivo", 15, etapas="camara tce", limpar=False)
        caso("entrada etapas inválida: o governo federal não roda junto", chamadas == "")
        _, etapas, chamadas, _ = rodar("padronizar", 30, essencial="essencial", etapas='camara"')
        caso("entrada etapas inválida: a essencial roda", chamadas == "coletar.py padronizar --tempo-max 1800")
        _, etapas, chamadas, _ = rodar("senado", 15, etapas="camara,senado  atividade")
        caso("entrada etapas com vírgula e espaços: válida", chamadas.splitlines() == ["-m coleta.onde repetir senado",
                                                                                    "coletar.py senado --tempo-max 900"])

    # o orçamento do workflow cabe no job (conta do pior caso do cabeçalho de etapa-github.sh)
    texto = WORKFLOW.read_text(encoding="utf-8")
    # o tempo do job "atualizar" (e não o do job curto "trava"): o número ou, até 08/01/2027, o padrão da expressão que o encurta em 05/01
    job = int(re.search(r"\n  atualizar:\n(?:.*\n)*?    timeout-minutes: (?:\$\{\{ [^\n]*\|\| ')?(\d+)", texto).group(1))
    prazo = int(re.search(r"PRAZO_FIM=\$\(\( \$\(date \+%s\) \+ (\d+) \* 60", texto).group(1))
    reserva = int(re.search(r'RESERVA_MIN="\$\{RESERVA_MIN:-(\d+)\}"', SCRIPT.read_text(encoding="utf-8")).group(1))
    # a montagem da retomada só roda numa rodada retomada, que não coleta nada: fica fora da conta da rodada normal
    essenciais = sum(int(m.group(2)) for m in re.finditer(r"etapa-github.sh (\w+) (\d+) essencial", texto) if m.group(1) != "montar")
    caso("as etapas essenciais cabem na reserva (com 20 min para conferir e salvar)", essenciais + 20 <= reserva)
    # o passo do mapa do site (rotina/lastmod.sh) roda depois das essenciais, com o seu próprio tempo máximo
    lastmod = int(re.search(r"- name: \"Mapa do site[^\n]*\n        timeout-minutes: (\d+)", texto).group(1))
    pior = (prazo - reserva) + 3 + essenciais + 9 + lastmod + 20
    caso(f"o pior caso ({pior} min) cabe no job ({job} min)", pior < job)

    # o passo de conferência recusa salvar com padronizar/site com erro ou etapa com código 5
    gate = re.search(r"grep -Eq '([^']+)' \"\$RUNNER_TEMP/etapas.txt\"", texto).group(1)
    for linha, deve in (("padronizar 1 12", True), ("site 2 3", True), ("camara 5 0", True), ("senado 5 2", True),
                        ("montar 1 40", True), ("montar 0 55", False),
                        ("tce 3 9000", False), ("padronizar 0 100", False), ("camara 0 50", False), ("tce 124 9000", False),
                        ("fotos 15 90", False), ("site 0 10", False), ("bens pulada-por-tempo 0", False)):
        r = subprocess.run(["grep", "-Eq", gate], input=linha + "\n", text=True)
        caso(f"gate com {linha!r}", (r.returncode == 0) == deve)

    _contagem(caso, texto)
    _retomada(caso)
    _retomada_com_recusas(caso)
    _retomada_base_federal(caso)
    _avisar(caso, texto)
    _salvar(texto, caso)
    _limpar(caso)
    _estrutura(texto, caso)
    _lastmod(caso)
    _servidor_do_github(caso)

    print(f"{total - len(falhas)}/{total} casos certos" + (f"; falharam: {falhas}" if falhas else ""))
    return 1 if falhas else 0


def _passo(texto, nome):
    """O script `run` do passo do workflow cujo nome começa com `nome` (sem a indentação do YAML)."""
    m = re.search(r"- name: " + re.escape(nome) + r"[^\n]*\n(?:        [^\n]*\n)*?        run: \|\n((?:          [^\n]*\n|\n)+)", texto)
    return re.sub(r"^          ", "", m.group(1), flags=re.M)


def _git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def _novo_repo(caminho, arquivos):
    caminho.mkdir(parents=True)
    _git(caminho, "init", "-q", "-b", "main")
    _git(caminho, "config", "user.email", "t@t")
    _git(caminho, "config", "user.name", "t")
    for arq, conteudo in arquivos.items():
        (caminho / arq).parent.mkdir(parents=True, exist_ok=True)
        (caminho / arq).write_text(conteudo)
    _git(caminho, "add", "-A")
    _git(caminho, "commit", "-q", "-m", "base")


def _contagem(caso, texto):
    """O passo de conferência conta as etapas com erro por causa: as que caíram pelo mesmo site (causas.txt, de
    coletar.anotar_causa) contam uma vez; erro sem site conta por etapa; mais de 3 causas não salva (22/12/2026)."""
    script = _passo(texto, "Conferir com os sites oficiais")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "bin").mkdir()
        (tmp / "bin" / "python").write_text('#!/bin/bash\necho "$@" >> "$RUNNER_TEMP/chamadas.txt"\n'
                                            '[ "$2" = limpar ] && exit "${STUB_LIMPAR:-0}"\nexit 0\n')
        (tmp / "bin" / "python").chmod(0o755)

        def rodar(etapas, causas=None, limpar=0):
            for f in ("etapas.txt", "causas.txt", "chamadas.txt", "motivo.txt"):
                (tmp / f).unlink(missing_ok=True)
            (tmp / "etapas.txt").write_text("".join(l + "\n" for l in etapas))
            if causas is not None:
                (tmp / "causas.txt").write_text("".join(l + "\n" for l in causas))
            env = {**os.environ, "PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "RUNNER_TEMP": str(tmp), "STUB_LIMPAR": str(limpar)}
            r = subprocess.run(["bash", "-e", "-c", script], cwd=RAIZ, env=env, capture_output=True, text=True)
            ler = lambda f: (tmp / f).read_text().strip() if (tmp / f).exists() else ""
            return r.returncode, ler("motivo.txt"), "conferir" in ler("chamadas.txt")

        base = ["executivo 0 200", "judiciario 0 50", "tce 3 9000", "padronizar 0 30", "site 0 60", "bens pulada-por-tempo 0"]
        dia_22 = ["camara 1 79", "senado 1 39", "municipios 1 20", "atividade 1 79"]
        causas_22 = ["camara dadosabertos.camara.leg.br", "senado legis.senado.leg.br", "municipios cdn.tse.jus.br",
                     "atividade dadosabertos.camara.leg.br"]
        rc, motivo, conferiu = rodar(base + dia_22, causas_22)
        caso("contagem: 22/12 (camara e atividade pela API da Câmara) são 3 causas e a conferência roda", rc == 0 and conferiu and not motivo)
        rc, motivo, conferiu = rodar(base + dia_22)
        caso("contagem: sem causas.txt (não existe), as 4 etapas contam e nada é salvo", rc == 1 and not conferiu and motivo.startswith("4 causas"))
        rc, motivo, conferiu = rodar(base + dia_22, ["camara a.gov.br", "senado b.gov.br", "municipios c.gov.br", "atividade d.gov.br"])
        caso("contagem: 4 sites diferentes são 4 causas", rc == 1 and not conferiu and motivo.startswith("4 causas"))
        rc, motivo, conferiu = rodar(base + dia_22, ["camara a.gov.br", "atividade a.gov.br"])
        caso("contagem: 2 pelo mesmo site e 2 sem site (de código) são 3 causas", rc == 0 and conferiu)
        rc, motivo, conferiu = rodar(base + dia_22 + ["vereadores 1 700"], ["camara a.gov.br", "atividade a.gov.br"])
        caso("contagem: 2 pelo mesmo site e 3 de código são 4 causas", rc == 1 and not conferiu and motivo.startswith("4 causas"))
        rc, motivo, conferiu = rodar(base + ["camara 0 600", "atividade 0 60"], ["camara a.gov.br", "atividade a.gov.br"])
        caso("contagem: etapa que terminou bem não conta, mesmo com site anotado", rc == 0 and conferiu)
        rc, motivo, conferiu = rodar(base + ["camara 1 79", "atividade 124 2400", "senado 3 900", "fotos 137 5"], [])
        caso("contagem: tempo (3, 124) não é erro; 137 é", rc == 0 and conferiu)
        rc, motivo, conferiu = rodar(["padronizar 1 12"] + dia_22, causas_22)
        caso("contagem: padronizar com erro continua travando antes", rc == 1 and not conferiu and "padronizar" in motivo)
        # a conferência lê os CSVs: a limpeza vem antes dela, para o relatório salvo ser o dos arquivos que vão ser enviados
        rodar(base)
        caso("conferir: a limpeza dos textos vem antes da conferência",
             (tmp / "chamadas.txt").read_text().splitlines() == ["coletar.py limpar", "coletar.py conferir --max-alertas 8"])
        rc, motivo, conferiu = rodar(base, limpar=1)
        caso("conferir: a limpeza que falha não deixa conferir nem salvar, com o motivo", rc == 1 and not conferiu and "limpeza" in motivo)


def _recusa(funcao, *args, **kw):
    """A mensagem da Recusa que a função levanta (None se não levantar)."""
    from . import retomada
    try:
        funcao(*args, **kw)
    except retomada.Recusa as e:
        return str(e)
    return None


def _retomada(caso):
    import json
    import tarfile
    from . import retomada
    cwd = os.getcwd()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = tmp / "repo"
            _novo_repo(repo, {"dados/a.csv": "1\n", "dados/b.csv": "1\n", "dados/apagar.csv": "x\n", "site/dados/x.json": "{}",
                              "coleta/codigo.py": "ok\n", ".gitignore": "dados/brutos/\n"})
            inicio = _git(repo, "rev-parse", "HEAD")
            # a rodada: altera, apaga, cria, gera um bruto (ignorado), faz um commit (o Git do passo de salvar) e depois altera mais
            (repo / "dados/a.csv").write_text("2\n")
            (repo / "dados/apagar.csv").unlink()
            (repo / "dados/c.csv").write_text("novo\n")
            (repo / "dados/brutos").mkdir()
            (repo / "dados/brutos/camara.csv").write_text("bruto\n")
            (repo / "site/dados/x.json").write_text('{"a":1}')
            _git(repo, "add", "-A")
            _git(repo, "commit", "-q", "-m", "commit da rodada (como o passo de salvar faz antes do push)")
            (repo / "dados/b.csv").write_text("2\n")
            (repo / "coleta/codigo.py").write_text("mudou\n")  # fora de dados/ e site/: não entra
            pasta = tmp / "pacote"
            m = retomada.guardar(pasta, inicio=inicio, raiz=repo)
            caso("guardar: pega o que já foi comitado e o que não foi", set(m["arquivos"]) == {"dados/a.csv", "dados/b.csv", "dados/c.csv", "site/dados/x.json"})
            caso("guardar: registra o apagado e o bruto", "dados/apagar.csv" in m["apagados"] and m["brutos"] == 1)
            caso("guardar: o código fora de dados e site não entra", "coleta/codigo.py" not in m["arquivos"])
            caso("guardar: manifesto com o commit de partida", m["base"] == inicio)
            os.chdir(cwd)

            def clone(nome):
                d = tmp / nome
                subprocess.run(["git", "clone", "-q", str(repo), str(d)], check=True, capture_output=True)
                _git(d, "checkout", "-q", inicio)
                _git(d, "config", "user.email", "t@t")
                _git(d, "config", "user.name", "t")
                return d

            nova = clone("nova")
            os.chdir(cwd)
            retomada.restaurar(pasta, raiz=nova)
            os.chdir(cwd)
            caso("restaurar: traz os arquivos, o bruto e apaga o que a rodada apagou",
                 (nova / "dados/a.csv").read_text() == "2\n" and (nova / "dados/c.csv").exists()
                 and (nova / "dados/brutos/camara.csv").exists() and not (nova / "dados/apagar.csv").exists()
                 and (nova / "site/dados/x.json").read_text() == '{"a":1}')

            # conflito num arquivo de dados: recusa e não extrai nada
            outra = clone("conflito-dados")
            (outra / "dados/a.csv").write_text("mudou na main\n")
            _git(outra, "commit", "-q", "-am", "outra rodada")
            msg = _recusa(retomada.restaurar, pasta, raiz=outra)
            os.chdir(cwd)
            caso("restaurar: recusa se a main mudou dados/a.csv", msg is not None and "dados/a.csv" in msg and not (outra / "dados/c.csv").exists())
            # conflito num arquivo gerado (site/dados/): fica a versão da main, o resto é restaurado, e a lista sai em mantidos.txt
            outra = clone("conflito-gerado")
            (outra / "site/dados/x.json").write_text("mudou na main\n")
            _git(outra, "commit", "-q", "-am", "rodada do Brasil")
            msg = _recusa(retomada.restaurar, pasta, raiz=outra)
            os.chdir(cwd)
            caso("restaurar: conflito só em arquivo gerado não recusa, fica o da main e restaura o resto",
                 msg is None and (outra / "site/dados/x.json").read_text() == "mudou na main\n"
                 and (outra / "dados/a.csv").read_text() == "2\n" and (outra / "dados/c.csv").exists()
                 and (pasta / "mantidos.txt").read_text() == "site/dados/x.json\n")
            # sem conflito, mantidos.txt vazio (o workflow só roda o montar se houver algo nele)
            outra = clone("sem-conflito")
            retomada.restaurar(pasta, raiz=outra)
            os.chdir(cwd)
            caso("restaurar: sem conflito, mantidos.txt vazio", (pasta / "mantidos.txt").read_text() == "")

            # pacote adulterado ou quebrado: recusa antes de extrair qualquer coisa
            def pacote_com(nome, membros, manifesto=None):
                d = tmp / nome
                d.mkdir()
                with tarfile.open(d / "trabalho.tgz", "w:gz") as t:
                    for arcname, tipo, conteudo in membros:
                        info = tarfile.TarInfo(arcname)
                        if tipo == "link":
                            info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                            t.addfile(info)
                        else:
                            import io
                            dados = conteudo.encode()
                            info.size = len(dados)
                            t.addfile(info, io.BytesIO(dados))
                man = manifesto or {"base": inicio, "arquivos": {n: None for n, _, _ in membros if not n.startswith("dados/brutos/")},
                                    "brutos": sum(1 for n, _, _ in membros if n.startswith("dados/brutos/")), "apagados": {}}
                (d / "manifesto.json").write_text(json.dumps(man))
                return d

            casos = (
                ("caminho com ..", [("dados/../coleta/x.py", "f", "x")], "inseguro"),
                ("caminho absoluto", [("/tmp/x", "f", "x")], "inseguro"),
                ("fora de dados e site", [("coleta/x.py", "f", "x")], "fora de dados/ e site/"),
                ("link simbólico", [("dados/l.csv", "link", "")], "não é arquivo comum"),
            )
            for nome, membros, trecho in casos:
                alvo = clone("adulterado-" + nome.replace(" ", "-"))
                msg = _recusa(retomada.restaurar, pacote_com("p-" + nome.replace(" ", "-"), membros), raiz=alvo)
                os.chdir(cwd)
                caso(f"restaurar: recusa {nome}", msg is not None and trecho in msg)
            # manifesto diferente do pacote
            alvo = clone("manifesto-diferente")
            p = pacote_com("p-man", [("dados/z.csv", "f", "z")], manifesto={"base": inicio, "arquivos": {"dados/outro.csv": None}, "brutos": 0, "apagados": {}})
            msg = _recusa(retomada.restaurar, p, raiz=alvo)
            os.chdir(cwd)
            caso("restaurar: recusa pacote diferente do manifesto", msg is not None and "manifesto" in msg and not (alvo / "dados/z.csv").exists())
            # tar quebrado (cortado no meio)
            alvo = clone("tar-quebrado")
            quebrado = tmp / "quebrado"
            quebrado.mkdir()
            dados = (pasta / "trabalho.tgz").read_bytes()
            (quebrado / "trabalho.tgz").write_bytes(dados[: len(dados) // 2])
            (quebrado / "manifesto.json").write_text((pasta / "manifesto.json").read_text())
            msg = _recusa(retomada.restaurar, quebrado, raiz=alvo)
            os.chdir(cwd)
            caso("restaurar: recusa pacote cortado e não deixa extração parcial", msg is not None and not (alvo / "dados/c.csv").exists())
            caso("restaurar: recusa pasta sem pacote", _recusa(retomada.restaurar, tmp / "vazia", raiz=nova) is not None)
            os.chdir(cwd)
            # sem nada para guardar
            vazio = tmp / "repo-vazio"
            _novo_repo(vazio, {"dados/a.csv": "1\n"})
            caso("guardar: nada alterado, nada guardado", retomada.guardar(tmp / "p-vazio", inicio=_git(vazio, "rev-parse", "HEAD"), raiz=vazio) is None)
    finally:
        os.chdir(cwd)



def _retomada_base_federal(caso):
    """A base federal (dados/processados: lançamentos, políticos, equipe, resumo e metadados) fica sempre a da main na
    retomada, mesmo sem conflito: a base do pacote pode ser a que reprovou na conferência (29/12/2026, a cota da Câmara com o
    sinal trocado), e a parte que a trava segura volta à base anterior, que tem de ser a publicada. O resto de
    dados/processados (o histórico das coletas, as recusas) vem do pacote."""
    from . import retomada
    cwd = os.getcwd()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            repo = tmp / "repo"
            base = {f"dados/processados/{a}": "publicada\n" for a in
                    ("lancamentos.csv.gz", "politicos.json", "equipe.csv", "resumo.json", "metadados.json")}
            _novo_repo(repo, {**base, "dados/processados/coletas_exterior.json": "{}", "dados/a.csv": "1\n",
                              "site/dados/dados.json": "{}", ".gitignore": "dados/brutos/\n"})
            inicio = _git(repo, "rev-parse", "HEAD")
            for arq in base:
                (repo / arq).write_text("da rodada que falhou\n")
            (repo / "dados/processados/coletas_exterior.json").write_text('{"camara": "ok"}')
            (repo / "dados/a.csv").write_text("2\n")
            (repo / "site/dados/dados.json").write_text('{"rodada": 1}')
            pasta = tmp / "pacote"
            retomada.guardar(pasta, inicio=inicio, raiz=repo)
            os.chdir(cwd)
            nova = tmp / "nova"
            subprocess.run(["git", "clone", "-q", str(repo), str(nova)], check=True, capture_output=True)
            _git(nova, "checkout", "-q", inicio)
            msg = _recusa(retomada.restaurar, pasta, raiz=nova)
            os.chdir(cwd)
            caso("retomada: a base federal fica a da main (publicada), mesmo sem conflito",
                 msg is None and all((nova / a).read_text() == "publicada\n" for a in base))
            caso("retomada: o resto do pacote vem (dados, histórico das coletas e arquivos do site)",
                 (nova / "dados/a.csv").read_text() == "2\n"
                 and (nova / "dados/processados/coletas_exterior.json").read_text() == '{"camara": "ok"}'
                 and (nova / "site/dados/dados.json").read_text() == '{"rodada": 1}')
            caso("retomada: a base federal que ficou vai para mantidos.txt",
                 (pasta / "mantidos.txt").read_text().splitlines() == sorted(base))
    finally:
        os.chdir(cwd)

def _retomada_com_recusas(caso):
    """22/12/2026: a rodada que não salvou deixou no pacote o camaras.json com a parte anterior de 18 capitais e as 18 recusas
    em recusas_exterior.json. Na retomada sem nada da main no caminho (mantidos.txt vazio), a montagem roda assim mesmo
    (passo "Retomar - montar"): grava as partes de novo (util.gravar_json_por_parte), as recusas viram "aceito", e a
    conferência não conta lugar segurado. Sem a montagem, contaria os 18 (10 alertas) e nada seria salvo."""
    import json
    from unittest import mock
    from . import conferir, config, retomada, util
    cwd = os.getcwd()
    cods = [str(1100015 + i) for i in range(19)]
    camaras = lambda velhos: {"meta": {"cidades": {c: {"n": f"Cidade {c}"} for c in cods}},
                              "p": [{"cid": int(c), "n": f"Vereador {c}-{i}", **({"velho": 1} if c in velhos else {})}
                                    for c in cods for i in range(3)]}
    try:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"CONTAS_ONDE": "exterior"}), \
                mock.patch.object(util, "_eventos", None), mock.patch.object(util, "_seguradas", {}), \
                mock.patch.object(util, "_anotar_gravado", lambda c: None), mock.patch.object(util, "log", lambda *a: None):
            # (_anotar_gravado: no GitHub, a gravação do teste, com o caminho relativo à pasta temporária, seria anotada como
            # se fosse a do site/dados/camaras.json de verdade, em dados/cache/gravados_em.json)
            tmp = Path(tmp).resolve()  # util._rel compara com o caminho resolvido (no Mac, /var é /private/var)
            repo = tmp / "repo"
            _novo_repo(repo, {"site/dados/camaras.json": json.dumps(camaras(set())),
                              "dados/processados/recusas_exterior.json": "{}\n", ".gitignore": "dados/brutos/\n"})
            inicio = _git(repo, "rev-parse", "HEAD")
            # a rodada que não salvou: 18 cidades com a parte anterior ("velho") e as recusas, como em 22/12/2026
            velhas = set(cods[:18])
            (repo / "site/dados/camaras.json").write_text(json.dumps(camaras(velhas)))
            quando = (util.datetime.now(util.timezone.utc) - util.timedelta(hours=20)).isoformat(timespec="seconds")
            recusas = {f"site/dados/camaras.json#cid={c}": {"estado": "recusado", "quando": quando, "desde": quando, "fonte": None,
                                                           "texto": f"p/cid={c}: 3 para 0 itens",
                                                           "perdas": [[f"p/cid={c}", 3, 0, "itens"]]} for c in sorted(velhas)}
            (repo / "dados/processados/recusas_exterior.json").write_text(json.dumps(recusas, indent=1) + "\n")
            pacote = tmp / "pacote"
            retomada.guardar(pacote, inicio=inicio, raiz=repo)
            os.chdir(cwd)
            nova = tmp / "nova"
            subprocess.run(["git", "clone", "-q", str(repo), str(nova)], check=True, capture_output=True)
            _git(nova, "checkout", "-q", inicio)
            mantidos = retomada.restaurar(pacote, raiz=nova)
            os.chdir(cwd)
            with mock.patch.object(config, "RAIZ", nova), mock.patch.object(config, "PROCESSADOS", nova / "dados/processados"):
                antes = conferir.checagens_segurados()
                alertas_antes = conferir.contar_checagens(antes)[0]
                caso("retomada com recusas: sem nada da main no caminho, mantidos.txt vazio, e o pacote traz as 18 recusas",
                     mantidos == [] and len(conferir.partes_recusadas()) == 18)
                caso("retomada com recusas: sem montar, a conferência daria 10 alertas (nada seria salvo)", alertas_antes == 10)
                # a montagem (coletar.py montar): todas as cidades montam com os CSVs do pacote
                gravou = util.gravar_json_por_parte(nova / "site/dados/camaras.json", camaras(set()))
                depois = json.loads((nova / "site/dados/camaras.json").read_text())
                estados = {k: e["estado"] for k, e in util.ler_recusas().items() if k.startswith("site/dados/camaras.json#")}
                caso("retomada com recusas: depois de montar, as 18 cidades entram com o dado novo",
                     gravou and not any(p.get("velho") for p in depois["p"]) and len(depois["p"]) == 57)
                caso("retomada com recusas: as 18 recusas viram \"aceito\"", len(estados) == 18 and set(estados.values()) == {"aceito"})
                caso("retomada com recusas: a conferência não conta lugar segurado (0 alertas)",
                     conferir.partes_recusadas() == [] and conferir.contar_checagens(conferir.checagens_segurados())[0] == 0)
    finally:
        os.chdir(cwd)


def _avisar(caso, texto):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "bin").mkdir()
        # gh de mentira: grava os comandos; GH_API / GH_LIST / GH_CREATE dizem o que responde (ou falha, com "ERRO")
        (tmp / "bin/gh").write_text(
            '#!/bin/bash\necho "$@" >> "$RUNNER_TEMP/gh.txt"\n'
            'case "$1 $2" in\n'
            '"api repos"*) [ "${GH_API:-0}" = ERRO ] && { echo falhou; exit 1; }; echo "${GH_API:-0}";;\n'
            '"issue list") [ "${GH_LIST:-}" = ERRO ] && { echo falhou; exit 1; }; echo "${GH_LIST:-}";;\n'
            '"issue create") [ "${GH_CREATE:-}" = ERRO ] && exit 1;;\n'
            '"issue comment") [ "${GH_COMENTA:-}" = ERRO ] && exit 1;;\n'
            'esac\n')
        (tmp / "bin/gh").chmod(0o755)
        env = {**os.environ, "PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "RUNNER_TEMP": str(tmp), "GITHUB_RUN_ID": "123",
               "GITHUB_STEP_SUMMARY": str(tmp / "resumo.md"), "GITHUB_REPOSITORY": "o/r", "GH_TOKEN": "x"}

        def avisar(salvou=False, motivo="", guardado="sim", **extra):
            for f in tmp.iterdir():
                if f.is_file():
                    f.unlink()
            if salvou:
                (tmp / "salvo").write_text("")
            if motivo:
                (tmp / "motivo.txt").write_text(motivo)
            r = subprocess.run(["bash", str(RAIZ / "rotina/avisar-rodada.sh")], cwd=RAIZ, capture_output=True, text=True,
                               env={**env, "TRABALHO_GUARDADO": guardado, **extra})
            ler = lambda f: (tmp / f).read_text() if (tmp / f).exists() else ""
            return r.returncode, ler("resumo.md"), ler("gh.txt"), r.stdout

        rc, resumo, gh, _ = avisar(salvou=True)
        caso("aviso: rodada salva diz isso e não consulta o gh", rc == 0 and "Rodada salva" in resumo and gh == "")
        rc, resumo, gh, _ = avisar(motivo="a conferência passou do limite", GH_API="3")
        caso("aviso: não salvou diz o motivo, onde está o pacote e como retomar", rc == 0 and "NADA FOI SALVO" in resumo and "a conferência passou do limite" in resumo
             and "trabalho-123" in resumo and "run_id = 123" in resumo)
        caso("aviso: o robô salvou na semana, não abre issue", "issue create" not in gh and "issue comment" not in gh)
        rc, resumo, gh, _ = avisar(motivo="x", GH_API="0")
        caso("aviso: mais de uma semana sem salvar abre a issue", "issue create" in gh)
        rc, resumo, gh, _ = avisar(motivo="x", GH_API="0", GH_LIST="7")
        caso("aviso: issue aberta recebe comentário em vez de outra", "issue comment 7" in gh and "issue create" not in gh)
        rc, resumo, gh, out = avisar(motivo="x", GH_API="ERRO")
        caso("aviso: gh api falhou: avisa e não abre issue", rc == 0 and "issue create" not in gh and "::warning::" in out and "NADA FOI SALVO" in resumo)
        rc, resumo, gh, out = avisar(motivo="x", GH_API="0", GH_LIST="ERRO")
        caso("aviso: gh issue list falhou: não duplica", "issue create" not in gh and "::warning::" in out)
        rc, resumo, gh, out = avisar(motivo="x", GH_API="0", GH_CREATE="ERRO")
        caso("aviso: criar a issue falhou: avisa", rc == 0 and "::warning::" in out)
        rc, resumo, gh, out = avisar(motivo="x", guardado="nao")
        caso("aviso: sem pacote guardado não manda retomar", "run_id" not in resumo and "não foi guardado" in resumo)
        rc, resumo, gh, _ = avisar(motivo="x", GH_TOKEN="")
        caso("aviso: sem token, só o resumo", rc == 0 and gh == "" and "NADA FOI SALVO" in resumo)


def _salvar(texto, caso):
    """O passo "Salvar os números novos" do workflow contra um repositório remoto de verdade (um bare local): commit, rebase,
    conferência de novo e push, com um `python` de mentira que faz o papel de `coletar.py conferir` e `montar`."""
    passo = _passo(texto, "Salvar os números novos")
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "bin").mkdir()
        numero = _numero_inventado("123456780")
        # python de mentira: "conferir" reescreve o relatório rastreado (como o de verdade) e sai com STUB_RC; "montar" sai com
        # STUB_MONTAR; "limpar" tira dos CSVs o número inventado e falha na vez STUB_LIMPAR_FALHA (0: nunca). Cada chamada é anotada
        (tmp / "bin/python").write_text(
            '#!/bin/bash\necho "$2" >> "$RUNNER_TEMP/chamadas.txt"\ncase "$2" in\n'
            'limpar) [ "$(grep -c "^limpar$" "$RUNNER_TEMP/chamadas.txt")" = "${STUB_LIMPAR_FALHA:-0}" ] && exit 1\n'
            'for f in dados/municipios/*/*.csv dados/assembleias/*/*.csv; do sed "s/ $STUB_NUMERO//" "$f" > "$f.t" && mv "$f.t" "$f"; done; exit 0;;\n'
            'conferir) date +%N > dados/processados/conferencia.md; exit "${STUB_RC:-0}";;\n'
            'montar) echo montado >> dados/processados/montar.txt; exit "${STUB_MONTAR:-0}";;\nesac\n')
        (tmp / "bin/python").chmod(0o755)
        base = {"dados/processados/conferencia.md": "antigo\n", "dados/processados/situacao.md": "s\n", "dados/camara/a.csv": "1\n",
                "dados/portal_transparencia/.gitkeep": "", "dados/municipios/.gitkeep": "", "dados/municipios_tce/.gitkeep": "",
                "dados/judiciario/.gitkeep": "", "dados/governadores/.gitkeep": "", "dados/atividade/.gitkeep": "", "dados/bens/.gitkeep": "",
                "dados/municipios/x/verba.csv": "fornecedor\nLOJA\n", "dados/assembleias/y/verba.csv": "fornecedor\nLOJA\n",
                "dados/assembleias/.gitkeep": "", "dados/senado/.gitkeep": "", "dados/referencia/renda_trabalho.json": "{}", "dados/referencia/camara_historico.json": "{}", "dados/indice/i.json": "{}", "LEIAME.md": "l\n", "site/dados/s.json": "{}", "site/fotos/f.txt": "f",
                "publicacao/lastmod.json": "{}",
                # rotina/lastmod.sh de mentira: marca que o mapa do site foi refeito (o de verdade tem o teste próprio, _lastmod)
                "rotina/lastmod.sh": "#!/bin/bash\necho '{\"refeito\":1}' > publicacao/lastmod.json\n"}

        def cenario(nome, rejeitar_primeiro_push=False, outra_rodada=None, stub_rc=0, stub_montar=0, tambem_muda=None, limpar_falha=0):
            origem = tmp / f"{nome}.git"
            subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origem)], check=True)
            semente = tmp / f"{nome}-semente"
            _novo_repo(semente, base)
            _git(semente, "remote", "add", "origin", str(origem))
            _git(semente, "push", "-q", "origin", "main")
            if rejeitar_primeiro_push:  # a primeira tentativa de push é recusada (outra rodada enviou no meio)
                hook = origem / "hooks/pre-receive"
                hook.write_text(f'#!/bin/bash\nif [ ! -f "{tmp}/{nome}.recusou" ]; then touch "{tmp}/{nome}.recusou"; echo recusado >&2; exit 1; fi\n')
                hook.chmod(0o755)
            rodada = tmp / f"{nome}-rodada"
            subprocess.run(["git", "clone", "-q", str(origem), str(rodada)], check=True, capture_output=True)
            (rodada / "dados/camara/a.csv").write_text("2\n")  # o que a coleta mudou
            (rodada / "site/dados/s.json").write_text('{"github":1}')
            for arq, conteudo in (tambem_muda or {}).items():
                (rodada / arq).write_text(conteudo)
            if outra_rodada:  # a rodada do Brasil enviou antes
                outro = tmp / f"{nome}-brasil"
                subprocess.run(["git", "clone", "-q", str(origem), str(outro)], check=True, capture_output=True)
                _git(outro, "config", "user.email", "b@b")
                _git(outro, "config", "user.name", "b")
                for arq, conteudo in outra_rodada.items():
                    (outro / arq).write_text(conteudo)
                _git(outro, "commit", "-q", "-am", "rodada do Brasil")
                _git(outro, "push", "-q", "origin", "main")
            temp = tmp / f"{nome}-temp"
            temp.mkdir()
            env = {**os.environ, "PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "RUNNER_TEMP": str(temp), "STUB_RC": str(stub_rc),
                   "STUB_MONTAR": str(stub_montar), "GIT_CONFIG_GLOBAL": "/dev/null", "STUB_NUMERO": numero, "STUB_LIMPAR_FALHA": str(limpar_falha)}
            r = subprocess.run(["bash", "-e", "-c", passo], cwd=rodada, env=env, capture_output=True, text=True)
            remoto = subprocess.run(["git", "--git-dir", str(origem), "show", "main:dados/camara/a.csv"], capture_output=True, text=True).stdout
            motivo = (temp / "motivo.txt").read_text() if (temp / "motivo.txt").exists() else ""
            return r, remoto, (temp / "salvo").exists(), motivo, rodada

        r, remoto, salvo, motivo, _ = cenario("normal")
        caso("salvar: caso normal envia e marca como salvo", r.returncode == 0 and remoto == "2\n" and salvo)
        r, remoto, salvo, motivo, rodada = cenario("brasil", outra_rodada={"dados/camara/a.csv": "1\n", "site/dados/s.json": '{"brasil":1}'})
        montou = (rodada / "dados/processados/montar.txt").exists() and "montado" in (rodada / "dados/processados/montar.txt").read_text()
        caso("salvar: conflito nos arquivos gerados com a rodada do Brasil: fica a versão de lá, refaz com montar e envia",
             r.returncode == 0 and salvo and montou and remoto == "2\n")
        # 27/10/2026: o site.py gravou dados/referencia/camara_historico.json (fora da lista do git add) e o pull --rebase recusou
        # "unstaged changes"; o conflito foi tratado com lista vazia e a rodada de 2h30 não foi salva
        r, remoto, salvo, motivo, rodada = cenario("referencia", tambem_muda={"dados/referencia/camara_historico.json": '{"1":2}', "dados/indice/i.json": '{"i":1}'})
        historico = subprocess.run(["git", "--git-dir", str(tmp / "referencia.git"), "show", "main:dados/referencia/camara_historico.json"], capture_output=True, text=True).stdout
        caso("salvar: dados/referencia (camara_historico.json) e dados/indice entram no commit", r.returncode == 0 and salvo and remoto == "2\n" and historico == '{"1":2}')
        r, remoto, salvo, motivo, rodada = cenario("fora-da-lista", tambem_muda={"LEIAME.md": "mudou\n"})
        caso("salvar: arquivo rastreado mudado fora da lista não trava o pull --rebase: sai da árvore, com aviso, e o resto é enviado",
             r.returncode == 0 and salvo and remoto == "2\n" and "mudados fora do que é salvo" in r.stdout and "LEIAME.md" in r.stdout)
        # o mapa do site (publicacao/lastmod.json) vai no commit da rodada
        r, remoto, salvo, motivo, rodada = cenario("lastmod", tambem_muda={"publicacao/lastmod.json": '{"github":1}'})
        lm = subprocess.run(["git", "--git-dir", str(tmp / "lastmod.git"), "show", "main:publicacao/lastmod.json"], capture_output=True, text=True).stdout
        caso("salvar: publicacao/lastmod.json entra no commit da rodada", r.returncode == 0 and salvo and remoto == "2\n" and lm == '{"github":1}')
        # as duas rodadas mudaram o lastmod.json: fica o de lá, e ele é refeito depois do montar (não recusa como conflito de dados)
        r, remoto, salvo, motivo, rodada = cenario("lastmod-conflito", tambem_muda={"publicacao/lastmod.json": '{"github":1}'},
                                                   outra_rodada={"publicacao/lastmod.json": '{"brasil":1}'})
        lm = subprocess.run(["git", "--git-dir", str(tmp / "lastmod-conflito.git"), "show", "main:publicacao/lastmod.json"], capture_output=True, text=True).stdout
        caso("salvar: conflito no lastmod.json com a rodada do Brasil: fica o de lá, refeito depois do montar, e envia",
             r.returncode == 0 and salvo and remoto == "2\n" and lm == '{"refeito":1}\n')
        r, remoto, salvo, motivo, rodada = cenario("brasil-lastmod", outra_rodada={"site/dados/s.json": '{"brasil":1}'})
        lm = subprocess.run(["git", "--git-dir", str(tmp / "brasil-lastmod.git"), "show", "main:publicacao/lastmod.json"], capture_output=True, text=True).stdout
        caso("salvar: conflito nos arquivos do site: o lastmod.json é refeito depois do montar e vai junto", r.returncode == 0 and salvo and lm == '{"refeito":1}\n')
        r, remoto, salvo, motivo, _ = cenario("recusado", rejeitar_primeiro_push=True)
        caso("salvar: push recusado uma vez (conferência reescreveu o relatório): o pull --rebase seguinte funciona e a 2ª tentativa envia",
             r.returncode == 0 and remoto == "2\n" and salvo)
        r, remoto, salvo, motivo, _ = cenario("conferencia-final-falha", stub_rc=4)
        caso("salvar: a conferência da árvore final falha: nada é enviado, com o motivo", r.returncode != 0 and remoto == "1\n" and not salvo and "conferência da árvore final" in motivo)
        r, remoto, salvo, motivo, _ = cenario("montar-falha", outra_rodada={"dados/camara/a.csv": "1\n", "site/dados/s.json": '{"brasil":1}'}, stub_montar=1)
        caso("salvar: montar falha depois do rebase: nada é enviado, com o motivo", r.returncode != 0 and remoto == "1\n" and not salvo and "não foram refeitos" in motivo)

        # também os CSVs de uma etapa interrompida passam pela limpeza: ela vem antes do git add, e a falha dela não deixa enviar
        def no_remoto(nome, *args):
            return subprocess.run(["git", "--git-dir", str(tmp / f"{nome}.git"), *args], capture_output=True, text=True).stdout
        chamadas = lambda nome: (tmp / f"{nome}-temp/chamadas.txt").read_text().split()
        sujo = {f"dados/{p}/verba.csv": f"fornecedor\nLOJA {numero}\n" for p in ("municipios/x", "assembleias/y")}
        r, remoto, salvo, motivo, _ = cenario("sem-limpeza", tambem_muda=sujo)
        caso("salvar: o CSV de uma etapa interrompida é limpo antes do git add (o número inventado não entra em nenhum commit)",
             r.returncode == 0 and salvo and remoto == "2\n" and numero not in no_remoto("sem-limpeza", "log", "-p", "main")
             and chamadas("sem-limpeza")[0] == "limpar")
        caso("salvar: a limpeza vem antes de cada conferência da árvore final", chamadas("sem-limpeza") == ["limpar", "limpar", "conferir"])
        r, remoto, salvo, motivo, _ = cenario("limpeza-falha", tambem_muda=sujo, limpar_falha=1)
        caso("salvar: a limpeza que falha antes do git add: nada é enviado, com o motivo", r.returncode != 0 and remoto == "1\n" and not salvo
             and "limpeza" in motivo and chamadas("limpeza-falha") == ["limpar"])
        r, remoto, salvo, motivo, _ = cenario("limpeza-falha-depois", tambem_muda=sujo, limpar_falha=2)
        caso("salvar: a limpeza que falha depois do rebase: nada é enviado, com o motivo", r.returncode != 0 and remoto == "1\n" and not salvo and "limpeza" in motivo)
        # o que a rodada do Brasil enviou passa pela mesma limpeza antes do envio, com e sem conflito nos arquivos do site
        for nome, mais in (("brasil-sem-conflito", {}), ("brasil-com-conflito", {"site/dados/s.json": '{"brasil":1}'})):
            r, remoto, salvo, motivo, _ = cenario(nome, outra_rodada={**sujo, **mais})
            caso(f"salvar: {nome}: os CSVs que vieram da outra rodada são limpos e vão no envio", r.returncode == 0 and salvo and remoto == "2\n"
                 and all(no_remoto(nome, "show", f"main:{arq}") == "fornecedor\nLOJA\n" for arq in sujo)
                 and ("montar" in chamadas(nome)) == bool(mais) and chamadas(nome)[-2:] == ["limpar", "conferir"])
        r, remoto, salvo, motivo, _ = cenario("recusado-limpeza", tambem_muda=sujo, rejeitar_primeiro_push=True)
        caso("salvar: no push recusado, a limpeza roda de novo antes da segunda tentativa", r.returncode == 0 and salvo
             and chamadas("recusado-limpeza") == ["limpar"] + ["limpar", "conferir"] * 2)
        r, remoto, salvo, motivo, _ = cenario("nada")  # nada mudou: reescreve a.csv igual
        # (o cenário já muda a.csv; aqui só garante que o marcador existe no caso normal)
        caso("salvar: o relatório da conferência final fica fora da árvore", (tmp / "normal-temp/conferencia-final.md").exists())


def _numero_inventado(base9):
    """Um número com os dígitos verificadores certos, montado aqui a partir de 9 algarismos inventados."""
    n = base9
    for peso in (10, 11):
        n += str(sum(int(d) * (peso - i) for i, d in enumerate(n)) * 10 % 11 % 10)
    return n


def _limpar(caso):
    """`coletar.py limpar` (o passo de salvar): a limpeza de verdade nas pastas das capitais e das Assembleias, com um número
    inventado, e a falha de uma pasta ou de uma gravação recusada sobe."""
    from types import SimpleNamespace
    from unittest import mock

    import coletar
    from coleta.vereadores import comum as vc
    limpar, numero = getattr(coletar, "limpar", None), _numero_inventado("123456780")

    def rodar(gravar=vc.gravar_linhas, texto=f"mes,fornecedor,valor\n202611,LOJA {numero},10.5\n"):
        with tempfile.TemporaryDirectory() as tmp:
            pastas = [Path(tmp) / n for n in ("capital", "assembleia")]
            for p in pastas:
                p.mkdir()
                for arq in ("a.csv", "b.csv"):
                    (p / arq).write_text(texto, encoding="utf-8")
            erro = ""
            with mock.patch.object(coletar.vereadores, "CIDADES", [SimpleNamespace(PASTA=pastas[0])]), \
                    mock.patch.object(coletar.assembleias, "ESTADOS", [SimpleNamespace(PASTA=pastas[1])]), \
                    mock.patch.object(coletar.sys, "argv", ["coletar.py", "limpar"]), mock.patch.object(coletar, "acertar_cache_tse", lambda: [], create=True), \
                    mock.patch.object(coletar, "anotar_causa", lambda *a: None), mock.patch.object(vc, "log", lambda *a, **k: None), \
                    mock.patch.object(vc, "gravar_linhas", gravar):
                try:
                    coletar.main()
                except (Exception, SystemExit) as e:  # noqa: BLE001
                    erro = repr(e)
            return erro, [(p / arq).read_text(encoding="utf-8") for p in pastas for arq in ("a.csv", "b.csv")]
    limpo, sujo = "mes,fornecedor,valor\n202611,LOJA,10.5\n", f"mes,fornecedor,valor\n202611,LOJA {numero},10.5\n"
    erro, textos = rodar()
    caso("limpar: o comando limpa as pastas das capitais e das Assembleias, e só o texto muda", limpar is not None and not erro and textos == [limpo] * 4)
    de_verdade = vc.gravar_linhas
    erro, textos = rodar(lambda arq, *a, **k: False if arq.name == "a.csv" else de_verdade(arq, *a, **k))
    caso("limpar: a gravação recusada é erro (nada pode ser enviado), depois de limpar os outros arquivos",
         "recusou" in erro and "a.csv" in erro and numero not in erro and textos == [sujo, limpo] * 2)

    # nomes que só o número separava ficam iguais: sem o motivo, a gravação segura contaria menos entidades e recusaria
    from coleta import util
    cabecalho, motivos = "ano_mes,fornecedor,valor\n", []
    muitos = cabecalho + "".join(f"202611,LOJA {_numero_inventado(f'98765432{i}')},10.5\n" for i in range(10))

    def anotando(arq, *a, **k):
        motivos.append(k.get("motivo"))
        return de_verdade(arq, *a, **k)

    trocar = util._trocar

    def disco_cheio(p):
        if p["caminho"].name == "a.csv":
            raise OSError("disco cheio")
        return trocar(p)
    with tempfile.TemporaryDirectory() as tmp:
        with mock.patch.object(util, "_arquivo_eventos", lambda lugar: Path(tmp) / f"recusas_{lugar}.json"), \
                mock.patch.object(util, "_eventos", None), mock.patch.object(util, "_recusas", []), \
                mock.patch.object(util, "log", lambda *a, **k: None):
            erro, textos = rodar(anotando, muitos)
            caso("limpar: nomes que ficam iguais não são perda: o arquivo é gravado limpo, com todas as linhas, e a rodada segue",
                 not erro and textos == [cabecalho + "202611,LOJA,10.5\n" * 10] * 4 and not util.ler_recusas())
            arq = Path(tmp) / "x.json"
            arq.write_text('{"v": 1}', encoding="utf-8")
            motivo = next(iter(motivos), None)
            caso("limpar: o motivo da limpeza não deixa passar um JSON com NaN", bool(motivo) and set(motivos) == {motivo}
                 and util.gravar_json(arq, {"v": float("nan")}, motivo=motivo) is False and arq.read_text(encoding="utf-8") == '{"v": 1}')
    with mock.patch.object(util, "_trocar", disco_cheio):
        erro, textos = rodar()
    caso("limpar: o erro de verdade ao gravar sobe (nada pode ser enviado), e o arquivo fica como estava",
         "disco cheio" in erro and numero not in erro and textos == [sujo, sujo] * 2)


def _estrutura(texto, caso):
    caso("o pacote da coleta vai para o cache do GitHub Actions, não para artefato público", "actions/cache/save@v6" in texto
         and "key: trabalho-${{ github.run_id }}" in texto and "upload-artifact" in texto and texto.count("upload-artifact") == 1)
    caso("o único artefato é o relatório da conferência", "name: conferencia" in texto and "trabalho-da-rodada" not in texto)
    caso("retomar busca o cache pela chave da rodada e falha se não achar", "key: trabalho-${{ inputs.run_id }}" in texto and "fail-on-cache-miss: true" in texto)
    caso("o ponto de retomada vem antes da conferência", texto.index("Ponto de retomada - guardar") < texto.index("Conferir com os sites oficiais"))
    # em 08/12/2026 um "internal error" do GitHub derrubou a rodada nos Tribunais de Contas, e nem os passos com always() rodaram
    caso("há um ponto de retomada parcial antes dos Tribunais de Contas, no cache com a chave da rodada",
         texto.index("Ponto de retomada parcial - guardar") < texto.index('name: "Coletar: Tribunais de Contas"')
         and "key: trabalho-${{ github.run_id }}-parcial" in texto)
    caso("retomar usa o pacote parcial quando falta o do fim", "restore-keys: trabalho-${{ inputs.run_id }}-parcial" in texto)
    caso("conferir e salvar têm prazo próprio", texto.count("timeout-minutes: 20") == 2)
    caso("concurrency fila sem cancelar", "group: atualizar-dados" in texto and "cancel-in-progress: false" in texto)
    caso("a suíte de testes roda no workflow", all(t in texto for t in ("coleta.testes_pandas", "coleta.testes_gravacao", "coleta.testes_disjuntor", "coleta.testes_rodada", "coleta.testes_fontes", "coleta.testes_padronizar")))
    # em 13/10/2026 o apt-get falhou antes da lista das etapas existir, e os passos finais deram "cannot open file"
    caso("a lista das etapas é criada no primeiro passo", texto.index('touch "$RUNNER_TEMP/etapas.txt"') < texto.index("Preparar o Python"))
    caso("os downloads são recuperados antes de qualquer passo que possa falhar",
         texto.index("Recuperar os downloads") < min(texto.index("Preparar o Python"), texto.index("Instalar as dependências")))
    caso("o apt-get update vem antes do install e a falha do poppler não para a rodada",
         "apt-get update" in texto and "poppler-utils \\\n            || echo" in texto)
    add = re.search(r"\n *git add (dados/processados [^\n]*)", texto).group(1).split()
    pastas = {"/".join(f.split("/")[:2]) for f in subprocess.run(["git", "ls-files", "dados"], capture_output=True, text=True).stdout.split()}
    # (dados/brutos e dados/cache não são rastreados; dados/processados/lancamentos.csv é ignorado)
    faltam = sorted(p for p in pastas if not any(p == a or p.startswith(a.rstrip("/") + "/") for a in add))
    caso(f"o git add do passo de salvar cobre todas as pastas rastreadas de dados/ (faltam: {faltam})", not faltam)
    caso("o passo de salvar só trata como conflito se houver arquivo em conflito", "[ ! -s \"$RUNNER_TEMP/conflitos.nul\" ]" in texto)
    # a retomada monta sempre (não só com mantidos.txt), antes das etapas essenciais, e o erro da montagem não deixa salvar
    # (em 22/12/2026, sem montar, as 18 capitais seguradas no pacote dariam 10 alertas e nada seria salvo)
    restaurar = texto.index("- name: Retomar - restaurar")
    montar = texto.index("- name: Retomar - montar")
    passo_montar = texto[montar:texto.index("- name:", montar + 10)]
    caso("a retomada monta sempre, num passo só dela, depois de restaurar e antes das etapas",
         restaurar < montar < texto.index('name: "Coletar: Câmara') < texto.index("etapa-github.sh padronizar")
         and "if: ${{ inputs.retomar }}" in passo_montar and re.search(r"run: rotina/etapa-github.sh montar \d+ essencial", passo_montar)
         and "mantidos.txt\" ]; then" not in texto[restaurar:montar])
    # o mapa do site: depois das essenciais, antes do ponto de retomada e de salvar, sem derrubar a rodada, também na retomada
    i = texto.index('- name: "Mapa do site')
    passo = texto[i:texto.index("- name:", i + 10)]
    caso("o passo do mapa do site vem depois da situação e antes de salvar", texto.index('name: "Coletar: Situação das fontes"') < i
         < texto.index("Ponto de retomada - guardar") < texto.index("Salvar os números novos"))
    caso("o passo do mapa do site não derruba a rodada, tem tempo máximo e roda também na retomada",
         "continue-on-error: true" in passo and "timeout-minutes:" in passo and "rotina/lastmod.sh" in passo and "if:" not in passo)
    no = texto[texto.index("- name: Preparar o Node"):i]
    caso("o Node do mapa do site é fixo (22, o do Cloudflare) e a falha dele não derruba a rodada",
         'node-version: "22"' in no and "continue-on-error: true" in no and "actions/setup-node@" in no)
    caso("o lastmod.json vai no git add do passo de salvar e é refeito depois do montar",
         "publicacao/lastmod.json" in re.search(r"\n *git add (dados/processados [^\n]*)", texto).group(1)
         and re.search(r"coletar.py montar[^\n]*\n[^\n]*\n *bash rotina/lastmod.sh", texto) is not None)
    brasil = (RAIZ / "rotina" / "semana-brasil.sh").read_text(encoding="utf-8")
    caso("a rodada do Brasil refaz o lastmod.json antes do commit e depois do montar, e o põe no commit",
         brasil.count('bash "$REPO/rotina/lastmod.sh"') == 2 and brasil.count('git add -- "${DADOS[@]}" "$LASTMOD"') == 2
         and brasil.index('bash "$REPO/rotina/lastmod.sh"') > brasil.index('"$PY" coletar.py brasil'))
    caso("as duas rodadas aceitam conflito no lastmod.json", "publicacao/lastmod.json$)" in texto and "publicacao/lastmod.json$)" in brasil)


def _lastmod(caso):
    """rotina/lastmod.sh numa cópia pequena do projeto: só o build (node publicacao/gerar.mjs) é de mentira; a cópia do último
    commit, a de site/dados, o tempo máximo e a leitura do resultado (com o Node de verdade) são os de verdade. Sem Node, pula."""
    import shutil
    node = shutil.which("node")
    if not node:
        print("(sem Node instalado: os casos de rotina/lastmod.sh ficam de fora)")
        return
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "bin").mkdir()
        # node de mentira só para o build (STUB_BUILD diz o que ele faz; o que ele viu vai para STUB_SAIDA); --version e -e vão
        # para o de verdade, menos com STUB_VERSAO
        (tmp / "bin/node").write_text(f"""#!/bin/bash
if [ "${{1:-}}" = "--version" ] && [ -n "${{STUB_VERSAO:-}}" ]; then echo "$STUB_VERSAO"; exit 0; fi
if [ "${{1:-}}" = "publicacao/gerar.mjs" ]; then
  pwd > "$STUB_SAIDA/pasta"; cp site/dados/x.json "$STUB_SAIDA/dados"; cp site/app.js "$STUB_SAIDA/app"; cp publicacao/lastmod.json "$STUB_SAIDA/base"
  [ -e site/dados/.novo.x.json ] && touch "$STUB_SAIDA/novo"
  case "$STUB_BUILD" in
    ok) echo '{{"a":["h2","2026-12-22"],"b":["h1",null]}}' > publicacao/lastmod.json;;
    erro) echo quebrou >&2; exit 1;;
    lento) exec sleep 20;;
    lixo) echo 'nao e json' > publicacao/lastmod.json;;
  esac
  exit 0
fi
exec "{node}" "$@"
""")
        (tmp / "bin/node").chmod(0o755)
        repo, rt, saida = tmp / "repo", tmp / "rt", tmp / "saida"
        rt.mkdir()
        base = '{"a":["h1",null],"b":["h1",null]}'
        _novo_repo(repo, {"publicacao/gerar.mjs": "// build\n", "publicacao/lastmod.json": base, "site/app.js": "app do commit\n",
                          "site/dados/x.json": "dados do commit\n", "site/fotos/f.txt": "f\n",
                          "rotina/lastmod.sh": (RAIZ / "rotina/lastmod.sh").read_text(encoding="utf-8")})

        def rodar(build, limite="60", github=False, versao=None, sujo=None):
            _git(repo, "reset", "-q", "--hard")
            _git(repo, "clean", "-fdxq")
            shutil.rmtree(saida, ignore_errors=True)
            saida.mkdir()
            for arq, conteudo in (sujo or {}).items():
                (repo / arq).write_text(conteudo)
            env = {**os.environ, "PATH": f"{tmp / 'bin'}:{os.environ['PATH']}", "RUNNER_TEMP": str(rt), "STUB_BUILD": build,
                   "STUB_SAIDA": str(saida)}
            for k in ("GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY", "GERAR_SAIDA", "GERAR_DADOS", "GERAR_LASTMOD", "STUB_VERSAO"):
                env.pop(k, None)
            if github:
                env.update(GITHUB_ACTIONS="true", GITHUB_STEP_SUMMARY=str(tmp / "resumo.md"))
            if versao:
                env["STUB_VERSAO"] = versao
            r = subprocess.run(["bash", "rotina/lastmod.sh", limite], cwd=repo, env=env, capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr, (repo / "publicacao/lastmod.json").read_text()

        rc, out, lm = rodar("ok")
        caso("lastmod: build certo troca o lastmod.json e diz o que mudou", rc == 0 and lm.strip() == '{"a":["h2","2026-12-22"],"b":["h1",null]}'
             and "2 páginas: 1 mudaram (data 2026-12-22), 0 novas, 0 saíram" in out)
        caso("lastmod: o build roda numa cópia à parte (nada em publicar/ do projeto)",
             (saida / "pasta").read_text().strip() != str(repo) and not (repo / "publicar").exists())
        rc, out, lm = rodar("igual")
        caso("lastmod: HTML igual, arquivo igual", rc == 0 and lm == base and "sem mudança" in out)
        rc, out, lm = rodar("erro")
        caso("lastmod: build com erro: fica o anterior, com aviso, e sai com 0", rc == 0 and lm == base and "AVISO" in out and "erro 1" in out)
        rc, out, lm = rodar("erro", github=True)
        resumo = (tmp / "resumo.md").read_text() if (tmp / "resumo.md").exists() else ""
        caso("lastmod: no GitHub, o aviso vai para a execução e para o resumo", rc == 0 and "::warning::" in out and "Mapa do site" in resumo)
        inicio = time.time()
        rc, out, lm = rodar("lento", limite="1")
        caso("lastmod: build que passa do tempo é parado: fica o anterior", rc == 0 and lm == base and "passou de 1 s" in out and time.time() - inicio < 15)
        rc, out, lm = rodar("lixo")
        caso("lastmod: resultado que não se lê: fica o anterior", rc == 0 and lm == base and "não se lê" in out)
        rc, out, lm = rodar("ok", versao="v16.20.0")
        caso("lastmod: Node antigo: não roda o build, fica o anterior", rc == 0 and lm == base and "pede 18" in out and not (saida / "pasta").exists())
        # árvore suja (um build à mão mudou o lastmod.json, alguém mexe no app.js) e a rodada refez site/dados: o build usa o
        # site e o lastmod.json do último commit, e os dados da árvore, sem os temporários da gravação segura
        rc, out, lm = rodar("igual", sujo={"site/dados/x.json": "dados da rodada\n", "site/app.js": "app sem commit\n",
                                            "site/dados/.novo.x.json": "{}", "publicacao/lastmod.json": '{"sujo":["h9",null]}'})
        caso("lastmod: usa os dados da árvore e o site e o lastmod.json do último commit",
             rc == 0 and (saida / "dados").read_text() == "dados da rodada\n" and (saida / "app").read_text() == "app do commit\n"
             and (saida / "base").read_text() == base and not (saida / "novo").exists() and lm == base)
        caso("lastmod: a pasta temporária é apagada", not any(rt.iterdir()))


def _servidor_do_github(caso):
    """onde.servidor_do_github: a região e a nuvem do servidor da rodada, só por arquivos do próprio servidor (o .setup_info
    do runner; sem ele, o fabricante e o domínio do DNS), e o passo do workflow que anota isso no começo da rodada."""
    import json
    import os
    import tempfile
    from pathlib import Path
    from unittest import mock

    from . import config, onde
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        raiz, dmi, resolv = tmp / "actions-runner", tmp / "dmi", tmp / "resolv.conf"
        (raiz / "bin").mkdir(parents=True)
        dmi.mkdir()
        (raiz / ".setup_info").write_text(json.dumps([
            {"group": "Runner Image Provisioner", "detail": "Hosted Compute Agent\nVersion: 20261111.635\nRegion: us-east-1\nCloud: AWS"},
            {"group": "Operating System", "detail": "Ubuntu\n24.04\nLTS"}]), encoding="utf-8")
        (dmi / "sys_vendor").write_text("Amazon EC2\n")
        resolv.write_text("nameserver 127.0.0.53\nsearch ec2.internal\n")
        i = onde.servidor_do_github([raiz], dmi, resolv)
        caso("servidor: região e nuvem do .setup_info do runner (o mesmo do 'Set up job')",
             (i["regiao"], i["nuvem"], i["origem"]) == ("us-east-1", "AWS", str(raiz / ".setup_info")))
        (raiz / ".setup_info").unlink()
        resolv.write_text("search us-west-2.compute.internal\n")
        i = onde.servidor_do_github([raiz], dmi, resolv)
        caso("servidor: sem o .setup_info, na AWS, a região pelo domínio do DNS",
             (i["regiao"], i["nuvem"]) == ("us-west-2", "AWS") and "compute.internal" in i["origem"])
        resolv.write_text("search ec2.internal\n")
        caso("servidor: ec2.internal é us-east-1", onde.servidor_do_github([raiz], dmi, resolv)["regiao"] == "us-east-1")
        (dmi / "sys_vendor").write_text("Microsoft Corporation\n")
        resolv.write_text("search abc.bx.internal.cloudapp.net\n")
        i = onde.servidor_do_github([raiz], dmi, resolv)
        caso("servidor: na Azure, sem o .setup_info, a nuvem pelo fabricante e a região em branco",
             (i["regiao"], i["nuvem"]) == (None, "Azure"))
        i = onde.servidor_do_github([tmp / "nada"], tmp / "nada", tmp / "nada")
        caso("servidor: sem nenhum arquivo, nada (sem erro)", (i["regiao"], i["nuvem"], i["fabricante"]) == (None, None, None))
        # a pasta do runner pelo processo pai (Runner.Worker), num /proc inventado
        proc = tmp / "proc"
        for pid, pai, exe in ((100, 50, "/bin/bash"), (50, 1, str(raiz / "bin" / "Runner.Worker"))):
            (proc / str(pid)).mkdir(parents=True)
            os.symlink(exe, proc / str(pid) / "exe")
            (proc / str(pid) / "cmdline").write_bytes(exe.encode() + b"\0")
            (proc / str(pid) / "stat").write_text(f"{pid} (x y) S {pai} 1 1 0")
        with mock.patch.object(onde.os, "getppid", lambda: 100):
            caso("servidor: a pasta do runner sai do processo Runner.Worker", onde._raizes_do_runner(str(proc))[0] == raiz)
        resumo = tmp / "resumo.md"
        linhas = []
        with mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(resumo)}), \
                mock.patch.object(onde, "servidor_do_github", lambda: {"regiao": "us-east-1", "nuvem": "AWS", "origem": "x",
                                                                       "fabricante": None, "dominio": None, "imagem": "ubuntu24/1"}), \
                mock.patch.object(onde, "log", lambda *a: linhas.append(" ".join(map(str, a)))):
            onde.anotar_servidor()
        caso("servidor: a linha vai para o log e para o resumo da execução",
             linhas and "região us-east-1, nuvem AWS" in linhas[0] and "região us-east-1" in resumo.read_text(encoding="utf-8"))
        with mock.patch.object(onde, "servidor_do_github", lambda: 1 / 0), mock.patch.object(onde, "log", lambda *a: None), \
                mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("GITHUB_STEP_SUMMARY", None)
            caso("servidor: o erro na leitura não para a rodada", "não deu para ler" in onde.anotar_servidor())
    wf = (config.RAIZ / ".github" / "workflows" / "atualizar-dados.yml").read_text(encoding="utf-8")
    passo = wf.find("- name: Anotar o servidor do GitHub")
    validas = re.search(r'^VALIDAS="([^"]+)"$', SCRIPT.read_text(encoding="utf-8"), re.M)
    caso("segunda tentativa: os nomes que a entrada aceita são os de onde.ETAPAS_REPETIVEIS",
         validas is not None and set(validas.group(1).split()) == onde.ETAPAS_REPETIVEIS)
    passo_leg = wf.split("- name: Avisar se a legislatura terminou")[1].split("- name:")[0]
    caso("fim da legislatura: o aviso não diz que o governo federal para (tem período próprio, config.meses_do_executivo)",
         "o governo federal segue" in passo_leg and "Senado, governo federal" not in passo_leg)
    caso("segunda tentativa: o workflow tem a entrada etapas e a passa a todos os passos em ETAPAS",
         re.search(r"\n      etapas:\n        description: [^\n]+\n        type: string\n", wf) is not None
         and re.search(r"\nenv:\n(?:  [^\n]*\n)*  ETAPAS: \$\{\{ inputs\.etapas \}\}\n", wf) is not None)
    caso("servidor: o workflow anota o servidor antes dos testes rápidos, sem parar a rodada se falhar",
         0 < passo < wf.find("- name: Testes rápidos") and "continue-on-error: true" in wf[passo:wf.find("- name: Testes rápidos")]
         and "onde.anotar_servidor()" in wf[passo:wf.find("- name: Testes rápidos")])


if __name__ == "__main__":
    sys.exit(executar())
