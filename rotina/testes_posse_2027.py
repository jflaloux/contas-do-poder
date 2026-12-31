"""Testes de rotina/posse_2027.py e do workflow posse-2027.yml, com horas simuladas: python3 rotina/testes_posse_2027.py

O relógio, a internet e o build são de mentira; o git é de verdade, contra um repositório remoto local. O site "no ar" imita o
Cloudflare Pages: cada push faz um build, que fica pronto 2 minutos depois e mostra os eleitos só se começou em 06/01. Menos em
estados_segurados(), que faz dois builds de verdade (precisa do Node). No GitHub, este arquivo só roda no ensaio.
Temporário, como o script: sai do projeto depois da posse."""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import posse_2027 as P  # noqa: E402

UFS = "ac al am ap ba ce df es go ma mg ms mt pa pb pe pi pr rj rn ro rr rs sc se sp to".split()


def horarios():
    """Os horários agendados do workflow, em 2027 (o cron não tem ano)."""
    saida = []
    for c in re.findall(r'cron: "([^"]+)"', (P.RAIZ / ".github/workflows/posse-2027.yml").read_text(encoding="utf-8")):
        minuto, hs, dia, mes, semana = c.split()
        assert semana == "*"
        saida += [datetime(2027, int(mes), int(dia), int(h), int(minuto), tzinfo=P.timezone.utc) for h in hs.split(",")]
    return saida


HORARIOS = horarios()
IDENTIDADE = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
              "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}


def as_(dia, hora, minuto=0, ano=2027, mes=1):
    return datetime(ano, mes, dia, hora, minuto, tzinfo=P.BRASILIA)


def dados(eleitos=True):
    # metade dos estados tem reeleito (o nome não muda na posse: só a linha "com posse em" diz se a página já trocou)
    e = [{"uf": uf.upper(), "gov": {"n": f"Atual {uf}", "de": "2023-01-01"},
          **({"el": {"de": P.DIA, "gov": {"n": f"Atual {uf}" if i % 2 else f"D'Eleito {uf}"}}} if eleitos else {})}
         for i, uf in enumerate(UFS)]
    return json.dumps({"e": e})


def pagina(d, dia):
    linhas = []
    for e in json.loads(d)["e"]:
        trocou = "el" in e and dia >= P.DIA
        nome = (e["el"] if trocou else e)["gov"]["n"].replace("'", "&#39;")
        obs = f"{nome} · XX" + ("" if trocou or "el" not in e else f" · Eleito para 2027–2030: Fulano (XX), {P.POSSE_TXT}.")
        linhas.append(f'<tr><td><a href="/governador/{e["uf"].lower()}">Estado</a><small class="tabela-gov__obs">{obs}</small></td></tr>')
    return "<table>" + "".join(linhas) + "</table>"


class Falso(P.Mundo):
    def __init__(self, tmp, agora, com_eleitos=True):
        self.relogio, self.tmp, self.log, self.resumos, self.gits = agora, tmp, [], [], []
        self.raiz, self.remoto, self.outro = tmp / "job", tmp / "remoto.git", tmp / "outro"
        self.rodada = "completed"      # estado da rodada semanal na API
        self.api = 200
        self.api_sem_chave = None      # se der para diferir: o código da API no pedido sem a chave do job
        self.leva = {"build": 0, "lastmod": 0}  # segundos
        self.fetches_ruins = 0         # quantos git fetch falham antes de cada um que dá certo
        self._ruins = 0
        self.preparos = []             # builds e lastmods feitos, em ordem
        self.agenda = []               # [(hora, função)]: o que acontece no mundo enquanto a tarefa espera
        self.builds = []               # [(pronto em, html)]
        self.cloudflare = True
        self.site = 200
        self.formato_novo = False
        self.lastmods = 0
        self.no_push = None            # função chamada logo antes de cada push do job
        self._sh("git", "init", "-q", "--bare", "-b", "main", str(self.remoto), cwd=tmp)
        self._sh("git", "clone", "-q", str(self.remoto), str(self.outro), cwd=tmp)
        self._sh("git", "checkout", "-q", "-B", "main", cwd=self.outro)
        self.commit_de_fora("começo", {"site/dados/governadores.json": dados(com_eleitos), P.LASTMOD: '{"a":["1",null]}'},
                            quando=as_(20, 12, ano=2026, mes=12))
        self._sh("git", "clone", "-q", str(self.remoto), str(self.raiz), cwd=tmp)

    def _sh(self, *cmd, cwd, quando=None):
        amb = {**os.environ, **IDENTIDADE}
        if quando:
            amb |= {"GIT_COMMITTER_DATE": quando.isoformat(), "GIT_AUTHOR_DATE": quando.isoformat()}
        return subprocess.run(cmd, cwd=cwd, env=amb, capture_output=True, text=True, check=True).stdout.strip()

    # o relógio: dormir faz o mundo andar
    def agora(self):
        return self.relogio

    def dormir(self, segundos):
        fim = self.relogio + timedelta(seconds=max(segundos, 1))
        for quando, f in sorted((x for x in self.agenda if x[0] <= fim), key=lambda x: x[0]):
            self.relogio = max(self.relogio, quando)
            self.agenda.remove((quando, f))
            f()
        self.relogio = fim

    def dizer(self, texto):
        self.log.append(texto)

    def resumo(self, texto):
        self.resumos.append(texto)
        self.log.append(texto)

    def git(self, *args, pode_falhar=False):
        self.gits.append(args[0])
        if args[0] == "fetch":
            self._ruins = 0 if self._ruins >= self.fetches_ruins else self._ruins + 1
            if self._ruins:
                return subprocess.CompletedProcess(args, 128, "", "sem resposta")
        if args[0] == "push" and self.no_push:
            f, self.no_push = (self.no_push.pop(0), self.no_push) if isinstance(self.no_push, list) else (self.no_push, None)
            f()
        antes = self.cabeca()
        velho = {k: os.environ.get(k) for k in [*IDENTIDADE, "GIT_COMMITTER_DATE"]}
        os.environ.update(IDENTIDADE, GIT_COMMITTER_DATE=self.relogio.isoformat())
        try:
            r = super().git(*args, pode_falhar=pode_falhar)
        finally:
            for k, v in velho.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        if self.cabeca() != antes:
            self._build_do_cloudflare()
        return r

    def cabeca(self):
        return subprocess.run(["git", "--git-dir", str(self.remoto), "rev-parse", "-q", "--verify", "main"], capture_output=True, text=True).stdout.strip()

    def commit_de_fora(self, assunto, arquivos, quando=None):
        """Outra pessoa (ou a rodada semanal) envia um commit ao main."""
        if self.cabeca():
            self._sh("git", "pull", "-q", "--rebase", "origin", "main", cwd=self.outro)
        for nome, texto in arquivos.items():
            (self.outro / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.outro / nome).write_text(texto, encoding="utf-8")
            self._sh("git", "add", nome, cwd=self.outro)
        self._sh("git", "commit", "-q", "--allow-empty", "-m", assunto, cwd=self.outro, quando=quando or self.relogio)
        self._sh("git", "push", "-q", "origin", "HEAD:main", cwd=self.outro)
        self._build_do_cloudflare(quando)

    def _build_do_cloudflare(self, quando=None):
        if self.cloudflare:
            quando = quando or self.relogio
            d = subprocess.run(["git", "--git-dir", str(self.remoto), "show", "main:site/dados/governadores.json"], capture_output=True, text=True).stdout
            self.builds.append((quando + timedelta(minutes=2), pagina(d, quando.strftime("%Y-%m-%d"))))

    def baixar(self, url, cabecalhos=None):
        if url.startswith(P.PAGINA):
            return (200, [h for pronto, h in self.builds if pronto <= self.relogio][-1]) if self.site == 200 else (self.site, "")
        assert url == P.RODADA, url
        codigo = self.api if self.api_sem_chave is None or "Authorization" in (cabecalhos or {}) else self.api_sem_chave
        return codigo, json.dumps({"workflow_runs": [{"status": "completed"}, {"status": self.rodada}]}) if codigo == 200 else ""

    def build(self):
        self.preparos.append("build")
        self.dormir_um_pouco("build")
        if self.formato_novo:
            return "<p>outra página</p>"
        dia = P.DIA if self.ensaio else self.relogio.strftime("%Y-%m-%d")
        return pagina((self.raiz / "site/dados/governadores.json").read_text(encoding="utf-8"), dia)

    def dormir_um_pouco(self, o_que):
        if self.leva[o_que]:
            self.dormir(self.leva[o_que])

    def lastmod(self):
        self.lastmods += 1
        self.preparos.append("lastmod")
        self.dormir_um_pouco("lastmod")
        (self.raiz / P.LASTMOD).write_text('{"a":["2","2027-01-05"]}', encoding="utf-8")

    # o que ficou no main
    def nossos(self):
        return self._sh("git", "--git-dir", str(self.remoto), "log", "main", "--format=%H %s", cwd=self.tmp).count(P.ASSUNTO)

    def no_main(self, nome):
        return self._sh("git", "--git-dir", str(self.remoto), "show", f"main:{nome}", cwd=self.tmp)

    def mudou_no_ultimo(self):
        return self._sh("git", "--git-dir", str(self.remoto), "show", "--name-only", "--format=", "main", cwd=self.tmp).split()


def rodar(m, passo, ensaio="nao", chave=None, evento="workflow_dispatch"):
    """O código de saída de um passo, com as variáveis ENSAIO e GH_TOKEN do workflow (None: sem a variável) e o que disparou a
    execução."""
    saida = m.tmp / "saida.txt"
    saida.write_text("")
    novas = {"ENSAIO": ensaio, "GH_TOKEN": chave, "GITHUB_EVENT_NAME": evento, "GITHUB_OUTPUT": str(saida)}
    velhas = {k: os.environ.pop(k, None) for k in novas}
    os.environ.update({k: v for k, v in novas.items() if v is not None})
    try:
        rc = P.principal([passo], m)
    finally:
        for k, v in velhas.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
    m.segue = "segue=sim" in saida.read_text()
    return rc


def tudo(m, evento="workflow_dispatch"):
    """Os dois jobs da publicação em sequência, como no workflow: (código do que acabou por último, qual foi)."""
    rc = rodar(m, "esperar", evento=evento)
    if rc or not m.segue:
        return rc, "1º job"
    m.relogio += timedelta(minutes=1)  # o 2º servidor
    return rodar(m, "publicar", evento=evento), "2º job"


def noite(m, chegadas):
    """A fila do GitHub (concurrency, sem cancelar a que roda): uma execução por vez; a que chega durante outra espera; e a mais
    nova tira da fila a que esperava. Devolve [(o que disparou, "certa", "falhou" ou "cancelada")], na ordem em que acabaram."""
    chegadas, saida, espera = sorted(chegadas), [], None
    while chegadas or espera:
        quando, evento = espera or chegadas.pop(0)
        espera = None
        m.relogio = max(m.relogio, quando)
        rc, _ = tudo(m, evento)
        saida.append((evento, "falhou" if rc else "certa"))
        while chegadas and chegadas[0][0] <= m.relogio:
            if espera:
                saida.append((espera[1], "cancelada"))
            espera = chegadas.pop(0)
    return saida


def como_segurado(e, dia):
    """O estado `e` do arquivo do site, antes da posse, como rotina/segurar_posse.py o deixa: com a troca no dia novo ou, com dia
    None, sem o bloco dos eleitos. Repetido aqui porque o comando precisa dos pacotes do projeto, que o ensaio no GitHub não
    instala; coleta/testes_posse.py confere que dá o mesmo que o comando (fora a nota da folha, que /governadores não usa)."""
    if not dia:
        return {k: v for k, v in e.items() if k != "el"}
    el = json.dumps(e["el"], ensure_ascii=False).replace(P.DIA, dia).replace("06/01/2027", f"{dia[8:]}/{dia[5:7]}/{dia[:4]}")
    return {**e, "el": json.loads(el)}


class ComDados(P.Mundo):
    """O build de verdade da tarefa, com o dia 06/01/2027 e outro governadores.json. Não grava nada no repositório."""
    def __init__(self, pasta):
        self.pasta = pasta

    def _ambiente(self):
        return {**super()._ambiente(), "GERAR_DADOS": str(self.pasta)}


def estados_segurados(caso):
    """Com um e com três estados segurados (rotina/segurar_posse.py), numa cópia temporária dos dois arquivos de dados: a tarefa
    acha os 27 nomes, e o build de 06/01 mostra quem está no cargo nos segurados e os eleitos nos outros. Não faz commit nem push.
    Só no ensaio: a publicação de verdade não roda este arquivo e, se um dia rodar, sai aqui, para não esperar por isto."""
    if os.environ.get("ENSAIO") == "nao":
        print("Estados segurados: só no ensaio.")
        return
    origem, site = "dados/governadores/governadores.json", "site/dados/governadores.json"
    ler = lambda arq: json.loads((P.RAIZ / arq).read_text(encoding="utf-8"))
    com_el = [e["uf"] for e in ler(site)["e"] if (e.get("el") or {}).get("de") == P.DIA]
    a_vez = [uf for uf in ("AL", "RJ", "SP") if uf in com_el] + [uf for uf in com_el if uf not in ("AL", "RJ", "SP")]
    if len(a_vez) < 3:  # depois da posse, ou com quase todos segurados: não há o que segurar aqui
        print(f"Estados segurados: não testado, só {len(a_vez)} estados ainda têm a troca marcada para 06/01/2027.")
        return
    normais = P.eleitos(P.RAIZ)
    for segurados in ({a_vez[0]: None}, {a_vez[0]: "2027-01-08", a_vez[1]: None, a_vez[2]: "2027-01-08"}):
        quais, comeco = " e ".join(segurados), time.monotonic()
        with tempfile.TemporaryDirectory(prefix="posse-segura-") as tmp:
            raiz = Path(tmp)
            curado, no_site = ler(origem), ler(site)
            for e in curado:
                if e["uf"] in segurados:
                    e["posse_segurada"] = {"dia": segurados[e["uf"]], "ocupantes": e["ocupantes"], "notas": e.get("notas") or []}
            no_site["e"] = [como_segurado(e, segurados[e["uf"]]) if e["uf"] in segurados else e for e in no_site["e"]]
            for arq, conteudo in ((origem, curado), (site, no_site)):
                (raiz / arq).parent.mkdir(parents=True)
                (raiz / arq).write_text(json.dumps(conteudo, ensure_ascii=False), encoding="utf-8")
            try:
                nomes = P.eleitos(raiz)
                html = ComDados((raiz / site).parent).build()
            except (P.Falha, subprocess.TimeoutExpired) as e:
                caso(f"{quais} segurado: a tarefa para ({' '.join(str(e).split())[:300]})", False)
                continue
        no_cargo = {e["uf"].lower(): e["gov"]["n"] for e in no_site["e"] if e["uf"] in segurados}
        caso(f"{quais} segurado: a tarefa espera os 27 nomes, com quem está no cargo no segurado e o eleito nos outros",
             len(nomes) == 27 and nomes == {**normais, **no_cargo})
        caso(f"{quais} segurado: o build de 06/01 mostra esses 27 nomes", P.ler_pagina(html, nomes) == ("eleitos", 27))
        trocam = sum(normais[uf] != n for uf, n in no_cargo.items())
        caso(f"{quais} segurado: a conferência vê a diferença entre quem está no cargo e o eleito",
             not trocam or P.ler_pagina(html, normais) == ("antes", 27 - trocam))
        print(f"Estados segurados ({quais}): {time.monotonic() - comeco:.0f} s, sem commit e sem push.")


def executar():
    falhas, total = [], 0

    def caso(nome, certo):
        nonlocal total
        total += 1
        if not certo:
            falhas.append(nome)
            print(f"  FALHOU: {nome}")

    with tempfile.TemporaryDirectory(prefix="testes-posse-") as raiz_tmp:
        n = 0

        def mundo(agora, **k):
            nonlocal n
            n += 1
            tmp = Path(raiz_tmp) / str(n)
            tmp.mkdir()
            return Falso(tmp, agora, **k)

        # --- a janela
        for quando, certo in ((as_(25, 12, ano=2026, mes=12), "cedo"), (as_(5, 0), "cedo"), (as_(5, 18, 14), "cedo"), (as_(5, 18, 15), "esperar"),
                              (as_(5, 23, 59), "esperar"), (as_(6, 0), "esperar"), (as_(6, 0, 4), "esperar"), (as_(6, 0, 5), "publicar"),
                              (as_(6, 8), "publicar"), (as_(6, 23, 59), "publicar"), (as_(7, 0), "tarde"), (as_(6, 8, ano=2028), "tarde")):
            caso(f"janela: {P.hora(quando)} é {certo}", P.fase(quando) == certo)
        utc = P.timezone.utc
        caso("janela: vale a hora de Brasília, não a do servidor (UTC)",
             P.fase(datetime(2027, 1, 6, 0, 30, tzinfo=utc)) == "esperar" and P.fase(datetime(2027, 1, 6, 3, 5, tzinfo=utc)) == "publicar"
             and P.fase(datetime(2027, 1, 7, 2, 59, tzinfo=utc)) == "publicar" and P.hora(datetime(2027, 1, 6, 3, 5, tzinfo=utc)) == "06/01/2027 00h05")

        # --- fora da janela: nada se publica
        for quando in (as_(26, 12, ano=2026, mes=12), as_(5, 17, 50), as_(7, 0, 1), as_(6, 1, ano=2028)):
            m = mundo(quando)
            antes = m.cabeca()
            rc, onde = tudo(m)
            caso(f"{P.hora(quando)}: vermelho, com o motivo, e nada é publicado",
                 rc == 1 and onde == "1º job" and m.cabeca() == antes and any("fora da janela" in x for x in m.resumos) and m.relogio == quando)
            caso(f"2º job chamado direto, {P.hora(quando)}: a trava também vale", rodar(m, "publicar") == 1 and m.cabeca() == antes)

        # --- dentro da janela
        for quando in (as_(5, 18, 15), as_(5, 23, 59)):
            m = mundo(quando)
            rc = rodar(m, "esperar")
            espera = (m.relogio - quando).total_seconds() / 60
            caso(f"{P.hora(quando)}: o 1º job passa a vez até 23h50 e cabe no limite dele",
                 rc == 0 and m.relogio == max(quando, as_(5, 23, 50)) and espera <= 335)
            rc = rodar(m, "publicar")
            hora_push = next(b[0] for b in m.builds[::-1]) - timedelta(minutes=2)
            caso(f"{P.hora(quando)}: publica uma vez, à 0h05, e confere no ar",
                 rc == 0 and m.nossos() == 1 and as_(6, 0, 5) <= hora_push < as_(6, 0, 6) and "mostra os 27 eleitos" in m.resumos[-1])
            caso(f"{P.hora(quando)}: no commit, só as datas das páginas", m.mudou_no_ultimo() == [P.LASTMOD] and m.lastmods == 1)
            caso(f"{P.hora(quando)}: o resumo lembra do git pull antes do push seguinte", any("git pull --ff-only" in x for x in m.resumos))
            # o botão apertado de novo (na fila, ou às 8h) não publica outra vez
            for depois in (m.relogio, as_(6, 8)):
                m.relogio, antes = depois, m.cabeca()
                rc, _ = tudo(m)
                caso(f"botão de novo às {P.hora(depois)}, depois de publicado: sem erro e sem outro push", rc == 0 and m.cabeca() == antes)

        for quando in (as_(6, 0, 5), as_(6, 8)):
            m = mundo(quando)
            rc, _ = tudo(m)
            caso(f"botão às {P.hora(quando)}, com nada publicado: publica logo",
                 rc == 0 and m.nossos() == 1 and m.relogio - quando < timedelta(minutes=5))

        # --- a rodada semanal em andamento: commit vazio
        m = mundo(as_(5, 23, 59))
        m.rodada = "in_progress"
        rc, _ = tudo(m)
        caso("rodada semanal em andamento: publica com um commit vazio (sem o lastmod.json, que daria conflito)",
             rc == 0 and m.nossos() == 1 and m.mudou_no_ultimo() == [] and m.lastmods == 0)
        # a rodada, que partiu do main de antes, salva depois com o lastmod.json dela: sem conflito com o commit vazio (e com
        # conflito se a tarefa não soubesse da rodada)
        for estado, certo in (("in_progress", True), ("completed", False)):
            m = mundo(as_(5, 23, 59))
            m.rodada = estado
            (m.outro / P.LASTMOD).write_text('{"a":["3",null]}', encoding="utf-8")
            m._sh("git", "commit", "-q", "-a", "-m", "Atualização dos dados: 06/01/2027", cwd=m.outro)
            tudo(m)
            r = subprocess.run(["git", "pull", "-q", "--rebase", "origin", "main"], cwd=m.outro, env={**os.environ, **IDENTIDADE}, capture_output=True)
            caso(f"a rodada semanal salva depois da tarefa ({estado}): {'sem' if certo else 'com'} conflito", (r.returncode == 0) is certo and m.nossos() == 1)
        for estado in ("queued", "waiting", "pending", "requested"):
            m = mundo(as_(6, 1))
            m.rodada = estado
            caso(f"rodada semanal na fila ({estado}): também conta como em andamento", P.rodada_em_andamento(m))
        m = mundo(as_(6, 1))
        caso("rodada semanal parada: o commit leva as datas", not P.rodada_em_andamento(m))
        m.api = 403
        caso("a lista das rodadas não abre: conta como em andamento", P.rodada_em_andamento(m))
        # o log (o do ensaio também) diz se a lista abriu com a chave do job, sem ela, ou se não abriu
        com, sem = "A lista das rodadas abriu com a chave do job.", "A lista das rodadas abriu sem chave."
        nao_com, nao_sem = "A lista das rodadas não abriu com a chave do job (HTTP 403).", "A lista das rodadas não abriu sem chave (HTTP 403)."
        for chave, api, api_sem, linhas, vazio in (("k-segredo", 200, None, [com], False), ("k-segredo", 403, 200, [nao_com, sem], False),
                                                   ("k-segredo", 403, 403, [nao_com, nao_sem], True), (None, 200, None, [sem], False)):
            for passo, quando in (("ensaiar", as_(28, 15, ano=2026, mes=12)), ("publicar", as_(6, 1))):
                m = mundo(quando)
                m.api, m.api_sem_chave = api, api_sem
                rc = rodar(m, passo, "sim" if passo == "ensaiar" else "nao", chave)
                ditas = [x for x in m.log if x.startswith("A lista das rodadas")]
                caso(f"{passo}, lista das rodadas ({'com' if chave else 'sem'} chave, HTTP {api}, {api_sem}): o log diz como abriu",
                     rc == 0 and ditas == linhas and m.lastmods == (0 if vazio else 1)
                     and any(x.startswith("::warning::A lista das rodadas não abriu") for x in m.log) is vazio and "k-segredo" not in " ".join(m.log))

        # a rodada semanal salva depois da 0h, antes da tarefa: o build dela já mostra os eleitos
        m = mundo(as_(5, 22))
        m.agenda = [(as_(6, 0, 4), lambda: m.commit_de_fora("Atualização dos dados: 06/01/2027", {"x": "1"}))]
        rc, _ = tudo(m)
        caso("a rodada semanal salva às 0h04: a tarefa espera o build dela, sem outro push", rc == 0 and m.nossos() == 0 and "publicado pelo commit" in m.resumos[-1])
        m = mundo(as_(5, 22))
        m.agenda = [(as_(6, 0, 1), lambda: m.commit_de_fora("Outro push", {"x": "1"}))]
        rc, _ = tudo(m)
        caso("alguém envia às 0h01, e às 0h05 o site já mostra os eleitos: nada a publicar", rc == 0 and m.nossos() == 0 and "Nada a publicar" in m.resumos[-1])
        # o push de antes da 0h não conta: o build dele ainda tem a véspera
        m = mundo(as_(5, 22))
        m.agenda = [(as_(5, 23, 58), lambda: m.commit_de_fora("Push da véspera", {"x": "1"}))]
        rc, _ = tudo(m)
        caso("alguém envia às 23h58: o build dele ainda é da véspera, e a tarefa publica", rc == 0 and m.nossos() == 1)
        # o build do push de outra pessoa não sai: a tarefa envia o dela
        m = mundo(as_(6, 0, 30))
        m.cloudflare = False
        m.commit_de_fora("Outro push", {"x": "1"})
        m.cloudflare = True
        rc, _ = tudo(m)
        caso("o build de outro push não aparece em 20 min: a tarefa envia o dela, uma vez", rc == 0 and m.nossos() == 1)

        # --- o main anda enquanto a tarefa espera
        m = mundo(as_(5, 19))
        m.agenda = [(as_(5, 21), lambda: m.commit_de_fora("Dados das 21h", {"novo.txt": "21h"})),
                    (as_(5, 23, 55), lambda: m.commit_de_fora("Dados das 23h55", {"novo2.txt": "23h55"}))]
        rc, _ = tudo(m)
        caso("o main anda antes da 0h: a tarefa publica sobre o main novo, sem perder nada",
             rc == 0 and m.nossos() == 1 and m.no_main("novo.txt") == "21h" and m.no_main("novo2.txt") == "23h55" and m.mudou_no_ultimo() == [P.LASTMOD])
        # chega um commit entre a leitura do main e o push (feito antes da 0h: o build dele, à 0h05, já tem os eleitos)
        m = mundo(as_(5, 23, 40))
        m.no_push = lambda: m.commit_de_fora("Enviado no meio", {"meio.txt": "x"})
        rc, _ = tudo(m)
        caso("push recusado porque outro chegou depois da 0h: não força nem publica de novo, só confere",
             rc == 0 and m.nossos() == 0 and m.no_main("meio.txt") == "x" and any("O push não entrou" in x for x in m.log))
        m = mundo(as_(5, 23, 40))
        velho = as_(5, 23, 30)
        m.no_push = lambda: (setattr(m, "cloudflare", False), m.commit_de_fora("Commit velho enviado no meio", {"meio.txt": "x"}, quando=velho),
                             setattr(m, "cloudflare", True))
        rc, _ = tudo(m)
        caso("push recusado por um commit de antes da 0h: publica uma vez sobre ele, com um commit vazio, sem refazer o build",
             rc == 0 and m.nossos() == 1 and m.no_main("meio.txt") == "x" and m.mudou_no_ultimo() == [] and m.preparos == ["build", "lastmod"])
        # o build de outro push não sai (20 min), e outro commit entra na hora do push: não espera mais 20 min
        m = mundo(as_(6, 0, 30))
        m.cloudflare = False
        m.commit_de_fora("Outro push", {"x": "1"})
        m.no_push = lambda: (m.commit_de_fora("Mais um", {"x": "2"}), setattr(m, "cloudflare", True))
        rc, _ = tudo(m)
        caso("a espera pelo build de outro push é uma só", rc == 0 and m.nossos() == 1 and m.relogio < as_(6, 0, 58))
        # o push entrou, mas a resposta se perdeu, depois de já ter esperado por outro: espera o build do nosso, sem outro commit
        m = mundo(as_(6, 0, 30))
        m.cloudflare = False
        m.commit_de_fora("Outro push", {"x": "1"})
        m.cloudflare, git = True, m.git

        def resposta_perdida(*args, **k):
            r = git(*args, **k)
            return subprocess.CompletedProcess(args, 1, "", "conexão cortada") if args[0] == "push" else r
        m.git = resposta_perdida
        rc, _ = tudo(m)
        caso("o push entrou e a resposta se perdeu, depois da espera: confere o nosso, sem enviar outra vez",
             rc == 0 and m.nossos() == 1 and m.gits.count("push") == 1 and "publicado pelo commit" in m.resumos[-1])

        # --- o pior caso cabe no prazo do 2º job: tudo no limite do tempo, o main que demora a abrir, o build de outro push que não
        # sai, um commit de fora em cada push menos no último, e o nosso build que também não sai
        m = mundo(as_(5, 23, 50))
        m.leva, m.fetches_ruins, m.cloudflare = {"build": P.BUILD_MAX, "lastmod": P.LASTMOD_MAX}, P.TENTATIVAS - 1, False
        m.agenda = [(as_(6, 0, 6), lambda: m.commit_de_fora("Outro push", {"x": "0"}))]
        m.no_push = [lambda i=i: m.commit_de_fora(f"No meio {i}", {"x": str(i)}) for i in range(1, P.TENTATIVAS)]
        rc = rodar(m, "publicar")
        pior_caso = (m.relogio - as_(5, 23, 50)).total_seconds() / 60
        caso(f"pior caso do 2º job: {P.TENTATIVAS} pushes, um commit só, e vermelho no fim", rc == 1 and m.gits.count("push") == P.TENTATIVAS
             and m.nossos() == 1 and m.preparos == ["build", "lastmod"] and "ainda mostra a véspera" in m.resumos[-1])

        # --- o que dá errado acaba em vermelho, com o motivo e a saída
        m = mundo(as_(5, 23, 59))
        m.cloudflare = False
        rc, _ = tudo(m)
        caso("o build do Cloudflare não sai: vermelho depois de 20 min, com a saída",
             rc == 1 and m.nossos() == 1 and "ainda mostra a véspera" in m.resumos[-1] and "qualquer push" in m.resumos[-1]
             and m.relogio < as_(6, 0, 30))
        rc, _ = tudo(m)
        caso("o botão de novo depois disso: não envia outra vez, e diz o motivo", rc == 1 and m.nossos() == 1 and "Não envia outra vez" in m.resumos[-1])
        m = mundo(as_(6, 1))
        m.site = 403
        rc, _ = tudo(m)
        caso("a página no ar não abre daqui: publica uma vez e acaba em vermelho", rc == 1 and m.nossos() == 1 and "não respondeu (HTTP 403)" in m.resumos[-1])
        m = mundo(as_(6, 1), com_eleitos=False)
        antes = m.cabeca()
        rc, _ = tudo(m)
        caso("sem os 27 eleitos nos dados do main: não publica", rc == 1 and m.cabeca() == antes and "0 dos 27" in m.resumos[-1])
        m = mundo(as_(6, 1))
        antes = m.cabeca()

        def quebrado():
            raise P.Falha("o build do site falha com o que está no main\n::set-output::x 100%")
        m.build = quebrado
        rc, _ = tudo(m)
        erro = [x for x in m.log if x.startswith("::error::")]
        caso("o build do main falha: não publica", rc == 1 and m.cabeca() == antes)
        caso("o erro vai ao log numa linha só, com o % protegido", len(erro) == 1 and "\n" not in erro[0] and erro[0].endswith("100%25"))
        m = mundo(as_(6, 1))
        antes, m.lastmod = m.cabeca(), lambda: (m.raiz / "site/dados/governadores.json").write_text("{}")
        rc, _ = tudo(m)
        caso("mudou mais do que o lastmod.json: não publica", rc == 1 and m.cabeca() == antes)
        m = mundo(as_(6, 1))
        m.formato_novo = True
        rc, _ = tudo(m)
        caso("a página mudou de formato no build: publica mesmo assim, com aviso", m.nossos() == 1 and any("não reconhece o formato" in x for x in m.log))
        m = mundo(as_(6, 1))
        m.remoto.rename(m.tmp / "sumiu.git")
        caso("o main não abre: vermelho, com o motivo", rodar(m, "publicar") == 1 and "o main não pôde ser lido" in m.resumos[-1])

        # --- a reserva: os horários agendados
        botao, reserva = "workflow_dispatch", "schedule"
        for quando in (as_(5, 14, 23), as_(5, 18, 14), as_(7, 0, 1)):
            m = mundo(quando)
            antes = m.cabeca()
            caso(f"reserva, {P.hora(quando)}: fora da janela, sai sem erro, sem esperar e sem publicar",
                 tudo(m, reserva) == (0, "1º job") and m.cabeca() == antes and m.relogio == quando and "fora da janela" in m.resumos[-1])
        for quando in (as_(5, 22, 46), as_(6, 0, 23), as_(6, 8)):
            m = mundo(quando)
            caso(f"reserva, {P.hora(quando)}, sem ninguém apertar: publica uma vez, depois da 0h",
                 tudo(m, reserva) == (0, "2º job") and m.nossos() == 1 and max(quando, as_(6, 0, 5)) <= m.relogio < max(quando, as_(6, 0, 5)) + timedelta(minutes=5))
        # o cron não escolhe o ano: com o arquivo esquecido no repositório, em 2028 ele dispara e nada se publica
        for atraso in (0, 5, 21):
            for h in HORARIOS:
                quando = h.replace(year=2028) + timedelta(hours=atraso)
                m = mundo(quando) if (atraso, h) == (0, HORARIOS[0]) else m
                m.relogio, antes = quando, m.cabeca()
                certo = tudo(m, reserva) == (0, "1º job") and not m.segue and rodar(m, "publicar", evento=reserva) == 1 and m.cabeca() == antes
                caso(f"reserva de {P.hora(quando)}: outro ano, nada se publica", certo)
        for quando in (as_(5, 20, ano=2028), as_(6, 0, 5, ano=2028)):
            m = mundo(quando)
            antes = m.cabeca()
            caso(f"botão em {P.hora(quando)}: outro ano, vermelho, e nada se publica", tudo(m) == (1, "1º job") and m.cabeca() == antes)

        # --- o botão e a reserva na mesma noite: um commit só, sempre
        for nome, chegadas, certo in (
                ("o botão espera e a reserva chega", [(as_(5, 18, 30), botao), (as_(5, 22, 46), reserva)], [(botao, "certa"), (reserva, "certa")]),
                ("a reserva espera e o botão chega", [(as_(5, 18, 40), reserva), (as_(5, 23), botao)], [(reserva, "certa"), (botao, "certa")]),
                ("a reserva chega de manhã, depois de publicado", [(as_(5, 18, 30), botao), (as_(6, 9), reserva)], [(botao, "certa"), (reserva, "certa")]),
                ("o botão espera e chegam três: a fila cancela duas", [(as_(5, 18, 30), botao), (as_(5, 19), reserva), (as_(5, 21), reserva),
                 (as_(5, 23), reserva)], [(botao, "certa"), (reserva, "cancelada"), (reserva, "cancelada"), (reserva, "certa")]),
                ("a reserva espera, o botão está na fila e outra reserva o cancela", [(as_(5, 18, 40), reserva), (as_(5, 19), botao), (as_(5, 22), reserva)],
                 [(reserva, "certa"), (botao, "cancelada"), (reserva, "certa")]),
                ("o botão apertado cedo falha, e a reserva publica", [(as_(5, 17, 50), botao), (as_(5, 22), reserva)], [(botao, "falhou"), (reserva, "certa")])):
            m = mundo(as_(5, 12))
            veio = noite(m, chegadas)
            caso(f"mesma noite, {nome}: publica uma vez", veio == certo and m.nossos() == 1 and as_(6, 0, 5) <= m.builds[-1][0] - timedelta(minutes=2) < as_(6, 0, 6))

        class Caiu(Exception):
            pass

        def cai(*_):
            raise Caiu
        # a primeira envia o commit e o servidor dela cai; a seguinte chega antes de o build aparecer no ar
        for primeira, segunda in ((botao, reserva), (reserva, botao)):
            m = mundo(as_(6, 0, 10))
            certo_no_ar, P.esperar_no_ar = P.esperar_no_ar, cai
            try:
                tudo(m, primeira)
                caiu = False
            except Caiu:
                caiu = True
            finally:
                P.esperar_no_ar = certo_no_ar
            antes = P.ler_no_ar(m, P.eleitos(m.raiz))[0]
            rc, _ = tudo(m, segunda)
            caso(f"chega outra ({segunda}) depois do push e antes do build: espera o build, sem outro push",
                 caiu and antes == "antes" and rc == 0 and m.nossos() == 1 and "publicado pelo commit" in m.resumos[-1])
        # mesmo sem a fila (duas ao mesmo tempo): o push da segunda é recusado, e ela só confere
        m = mundo(as_(6, 0, 10))
        m.no_push = lambda: m.commit_de_fora(P.ASSUNTO, {P.LASTMOD: '{"a":["2","2027-01-05"]}'})
        rc, _ = tudo(m, reserva)
        caso("duas ao mesmo tempo: o push da segunda é recusado, e ela não insiste", rc == 0 and m.nossos() == 1)
        # a que esperava é cancelada às 22h (ou o servidor cai): a da fila publica
        m = mundo(as_(5, 18, 30))
        m.agenda = [(as_(5, 22), cai)]
        try:
            tudo(m)
            caiu = False
        except Caiu:
            caiu = True
        rc, _ = tudo(m, reserva)
        caso("a execução que esperava cai às 22h: a da fila publica, uma vez", caiu and rc == 0 and m.nossos() == 1)
        # a reserva também obedece à variável
        m = mundo(as_(6, 0, 10))
        antes = m.cabeca()
        caso("reserva com ENSAIO vazio: os passos da publicação recusam",
             [rodar(m, x, "", reserva) for x in ("esperar", "publicar")] == [1, 1] and not m.segue and m.cabeca() == antes and not m.gits)

        # --- o ensaio não publica em nenhum caso: nem no dia, nem na janela
        horas = (as_(28, 15, ano=2026, mes=12), as_(5, 19), as_(5, 23, 59), as_(6, 0, 5), as_(6, 8))
        for quando in horas:
            for valor in ("sim", "nao"):  # "ensaiar" é ensaio mesmo que a variável diga que não
                m = mundo(quando)
                antes = m.cabeca()
                rc = rodar(m, "ensaiar", valor)
                caso(f"ensaio, {P.hora(quando)}, ENSAIO={valor}: vai até o fim, sem esperar, sem commit e sem push",
                     rc == 0 and m.cabeca() == antes and not {"commit", "push"} & set(m.gits) and m.relogio == quando
                     and "Ensaio certo" in m.resumos[-1] and "1 file changed" in m.resumos[-1] and m.lastmods == 1)
        for quando in (as_(5, 22), as_(6, 0, 5)):
            for valor in ("sim", "", None, "NAO", "não", "nao ", "false", "0", "ensaio"):
                m = mundo(quando)
                antes = m.cabeca()
                rcs = [rodar(m, passo, valor) for passo in ("esperar", "publicar")]
                caso(f"ENSAIO={valor!r}, {P.hora(quando)}: os passos da publicação recusam", rcs == [1, 1] and m.cabeca() == antes
                     and not m.gits and m.relogio == quando and "isto é um ensaio" in m.resumos[-1])

        def recusa(f):
            try:
                f()
            except P.Falha:
                return True
            return False
        m = mundo(as_(6, 0, 5))
        antes, m.ensaio = m.cabeca(), True
        caso("o trecho do commit e do push recusa o ensaio por conta própria", recusa(lambda: P._enviar(m)) and not m.gits)
        caso("o git recusa commit e push num ensaio, venham de onde vierem",
             recusa(lambda: m.git("commit", "--allow-empty", "-m", "x")) and recusa(lambda: m.git("push", "origin", "HEAD:main")) and m.cabeca() == antes)
        caso("sem ninguém dizer nada, é ensaio", P.Mundo.ensaio is True and P.Mundo().ensaio is True)
        for quando in (as_(5, 23, 59), as_(7, 0), as_(6, 1, ano=2028)):
            m = mundo(quando)
            m.ensaio = False
            caso(f"o trecho do commit e do push recusa a hora errada ({P.hora(quando)})", recusa(lambda: P._enviar(m)) and not m.gits)
        m = mundo(as_(28, 15, ano=2026, mes=12))
        m.site = 403
        caso("ensaio: a página no ar que não abre daqui é problema", rodar(m, "ensaiar", "sim") == 1 and "HTTP 403" in m.resumos[-1])
        caso("passo desconhecido ou nenhum: nada roda", P.principal([], m) == 2 and P.principal(["publica"], m) == 2)

    # --- a página
    nomes = {uf: (f"Atual {uf}" if i % 2 else f"D'Eleito {uf}") for i, uf in enumerate(UFS)}
    caso("página: a véspera não passa, nem com os reeleitos", P.ler_pagina(pagina(dados(), "2027-01-05"), nomes) == ("antes", 0))
    caso("página: o dia passa, com apóstrofo no nome", P.ler_pagina(pagina(dados(), "2027-01-06"), nomes) == ("eleitos", 27))
    caso("página: outro formato ou página de erro não passa", P.ler_pagina("<h1>erro</h1>", nomes) == ("nao_reconhecida", 0))
    sem_uma = pagina(dados(), "2027-01-06").replace('href="/governador/to"', 'href="/x"')
    caso("página: com 26 estados não passa", P.ler_pagina(sem_uma, nomes)[0] == "nao_reconhecida")
    # os dados de verdade do repositório: os 27 eleitos
    try:
        caso("dados do repositório: os 27 eleitos", len(P.eleitos(P.RAIZ)) == 27)
    except P.Falha as e:
        caso(f"dados do repositório: {e}", False)

    # --- o workflow
    wf = (P.RAIZ / ".github/workflows/posse-2027.yml").read_text(encoding="utf-8")
    semanal = (P.RAIZ / ".github/workflows/atualizar-dados.yml").read_text(encoding="utf-8")
    sem_comentario = re.sub(r"(?m)(^|[ \t]+)#.*$", "", wf)
    jobs = dict(re.findall(r"(?m)^  (ensaio|esperar|publicar):\n((?:(?:    .*)?\n)+)", sem_comentario.split("\njobs:\n")[1]))
    caso("workflow: chave só de leitura, menos no job que publica (só contents: write)",
         set(jobs) == {"ensaio", "esperar", "publicar"} and re.findall(r"(?m)^permissions:\n((?:  .*\n)+)", sem_comentario) == ["  contents: read\n"]
         and sem_comentario.count("permissions:") == 2 and re.findall(r"    permissions:\n((?:      .*\n)+)", jobs["publicar"]) == ["      contents: write\n"])
    real = "(github.event_name == 'schedule' || format('{0}', inputs.ensaio) == 'false')"
    caso("workflow: no ensaio, os jobs da publicação não rodam; só a opção desmarcada e o horário agendado publicam",
         f"&& {real}\n" in jobs["esperar"] and f"if: needs.esperar.outputs.segue == 'sim' && {real}\n" in jobs["publicar"]
         and "needs: esperar\n" in jobs["publicar"] and "segue: ${{ steps.esperar.outputs.segue }}\n" in jobs["esperar"]
         and "&& github.event_name != 'schedule' && format('{0}', inputs.ensaio) != 'false'\n" in jobs["ensaio"] and f"  ENSAIO: ${{{{ {real} && 'nao' || 'sim' }}}}\n" in sem_comentario
         and "ENSAIO" not in "".join(jobs.values()))
    caso("workflow: cada job chama só o seu passo", [re.findall(r"posse_2027\.py (\w+)", jobs[j]) for j in ("ensaio", "esperar", "publicar")]
         == [["ensaiar"], ["esperar"], ["publicar"]])
    gatilhos = re.search(r"\non:\n((?:  .*\n)+)", sem_comentario).group(1)
    caso("workflow: os gatilhos são o botão e os horários", re.findall(r"(?m)^  (\w+):", gatilhos) == ["workflow_dispatch", "schedule"]
         and "default: false" in gatilhos)
    caso("workflow: horários agendados antes e depois da 0h, dentro da janela", len(HORARIOS) == 8
         and sum(P.fase(h) == "esperar" for h in HORARIOS) >= 3 and sum(P.fase(h) == "publicar" for h in HORARIOS) >= 3)
    acoes = set(re.findall(r"uses: (\S+)", wf))
    caso(f"workflow: só ações que a rodada semanal já usa ({acoes})", acoes and acoes <= set(re.findall(r"uses: (\S+)", semanal)))
    caso("workflow: estes testes só rodam no ensaio, nunca antes de publicar", "rotina/testes_posse_2027.py" in jobs["ensaio"]
         and "testes_posse" not in jobs["esperar"] + jobs["publicar"] and not re.search(r"import testes_posse|[\"']rotina/testes_posse", Path(P.__file__).read_text(encoding="utf-8")))
    caso("workflow: nenhum segredo", "secrets." not in wf)
    grupo = re.search(r"concurrency:\n  group: (.*)\n  cancel-in-progress: false", sem_comentario)
    caso("workflow: grupo próprio, com o ensaio à parte", grupo is not None and "atualizar-dados" not in grupo.group(1)
         and "posse-2027-ensaio" in grupo.group(1))
    limites = [int(re.search(r"timeout-minutes: (\d+)", jobs[j]).group(1)) for j in ("esperar", "publicar")]
    espera1 = (P.TROCA_DE_JOB - P.ABRE).total_seconds() / 60
    caso("workflow: a espera do 1º job cabe no limite dele, e os limites no do GitHub (6 h)", espera1 + 10 <= limites[0] <= 360 and limites[1] <= 360)
    caso(f"workflow: o pior caso do 2º job ({pior_caso:.0f} min) cabe no limite dele ({limites[1]} min), com folga", pior_caso + 5 <= limites[1])
    fonte = Path(P.__file__).read_text(encoding="utf-8")
    caso("os tempos do pior caso são os do script", "timeout=BUILD_MAX" in fonte and "timeout=LASTMOD_MAX" in fonte)
    caso("workflow: todos os jobs leem o main", wf.count("ref: main") == wf.count("actions/checkout@") == 3)

    estados_segurados(caso)

    print(f"Testes da virada da posse: {total - len(falhas)} de {total} certos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(executar())
