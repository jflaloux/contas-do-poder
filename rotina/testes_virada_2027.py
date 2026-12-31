"""Testes da noite da posse, com horas simuladas: os dois apertos do botão e os horários de reserva na fila, o ensaio da espera longa
(rotina/ensaio_espera_2027.py) e o commit de emergência (rotina/posse_emergencia.py): python3 rotina/testes_virada_2027.py

O mundo de mentira é o de rotina/testes_posse_2027.py: o git é de verdade, contra um repositório local. Temporário."""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ensaio_espera_2027 as L  # noqa: E402
import posse_2027 as P  # noqa: E402
import posse_emergencia as E  # noqa: E402
import testes_posse_2027 as TP  # noqa: E402
from testes_trava_virada import ATRASOS  # noqa: E402

as_ = TP.as_
BOTAO, RESERVA = "workflow_dispatch", "schedule"


class Caiu(Exception):
    pass


def cai(*_):
    raise Caiu


class ComJobs(TP.Falso):
    """O mundo da tarefa, com a lista dos jobs da execução."""
    jobs = 200

    def baixar(self, url, cabecalhos=None):
        if "/actions/runs/" not in url:
            return super().baixar(url, cabecalhos)
        lista = [{"name": "primeiro", "created_at": "2027-01-03T13:00:05Z", "started_at": "2027-01-03T13:00:09Z"},
                 {"name": "segundo", "created_at": "2027-01-03T15:50:20Z", "started_at": "2027-01-03T15:50:51Z"}]
        return self.jobs, json.dumps({"jobs": lista}) if self.jobs == 200 else ""


def executar():
    falhas, total = [], 0

    def caso(nome, certo):
        nonlocal total
        total += 1
        if not certo:
            falhas.append(nome)
            print(f"  FALHOU: {nome}")

    with tempfile.TemporaryDirectory(prefix="testes-virada-") as tmp:
        conta = iter(range(10000))

        def mundo(agora, classe=TP.Falso, **k):
            pasta = Path(tmp) / str(next(conta))
            pasta.mkdir()
            return classe(pasta, agora, **k)

        # ------------------------------------------------------------ dois apertos: 21h e 23h40, com a reserva no meio
        aperto1, aperto2 = (as_(5, 21), BOTAO), (as_(5, 23, 40), BOTAO)
        for nome, chegadas, certo in (
                ("só os dois apertos", [aperto1, aperto2], [(BOTAO, "certa"), (BOTAO, "certa")]),
                ("uma reserva entre os dois: o 2º aperto toma o lugar dela", [aperto1, (as_(5, 22, 46), RESERVA), aperto2],
                 [(BOTAO, "certa"), (RESERVA, "cancelada"), (BOTAO, "certa")]),
                ("uma reserva depois dos dois: ela toma o lugar do 2º aperto", [aperto1, aperto2, (as_(5, 23, 50), RESERVA)],
                 [(BOTAO, "certa"), (BOTAO, "cancelada"), (RESERVA, "certa")]),
                ("uma reserva antes dos dois: é ela que espera", [(as_(5, 18, 45), RESERVA), aperto1, aperto2],
                 [(RESERVA, "certa"), (BOTAO, "cancelada"), (BOTAO, "certa")])):
            m = mundo(as_(5, 12))
            veio = TP.noite(m, chegadas)
            caso(f"dois apertos, {nome}: um commit só, à 0h05, e nada em vermelho", veio == certo and m.nossos() == 1
                 and as_(6, 0, 5) <= m.builds[-1][0] - timedelta(minutes=2) < as_(6, 0, 7))
        # a noite inteira, com os oito horários de reserva e cada um dos 13 atrasos já vistos na rodada semanal
        ruins = []
        for a in ATRASOS:
            atraso = timedelta(hours=int(a.split(":")[0]), minutes=int(a.split(":")[1]))
            m = mundo(as_(5, 12))
            veio = TP.noite(m, [aperto1, aperto2, *((h.astimezone(P.BRASILIA) + atraso, RESERVA) for h in TP.HORARIOS)])
            if m.nossos() != 1 or any(fim == "falhou" for _, fim in veio) or len(veio) != 10:
                ruins.append((a, veio, m.nossos()))
        caso(f"dois apertos e os oito horários de reserva, com os 13 atrasos vistos: sempre um commit, nada em vermelho {ruins[:1]}", not ruins)

        # a do 1º aperto cai, em cada ponto do caminho: a que está na fila publica, ou só confere se o commit já entrou
        for nome, prepara, quando in (
                ("às 21h30, antes do 2º aperto", lambda m: m.agenda.append((as_(5, 21, 30), cai)), None),
                ("às 23h45, no 1º job", lambda m: m.agenda.append((as_(5, 23, 45), cai)), None),
                ("à 0h01, no 2º job", lambda m: m.agenda.append((as_(6, 0, 1), cai)), None),
                ("no momento do push", lambda m: setattr(m, "no_push", cai), None),
                ("logo depois do push", None, "esperar_no_ar")):
            m = mundo(as_(5, 21))
            if prepara:
                prepara(m)
            guarda = P.esperar_no_ar
            if quando:
                P.esperar_no_ar = cai
            try:
                TP.tudo(m)
                caiu = False
            except Caiu:
                caiu = True
            finally:
                P.esperar_no_ar = guarda
            m.relogio = max(m.relogio, as_(5, 23, 40))
            rc, _ = TP.tudo(m)
            caso(f"o 1º aperto cai {nome}: a do 2º aperto resolve, com um commit só", caiu and rc == 0 and m.nossos() == 1
                 and P.ler_no_ar(m, P.eleitos(m.raiz))[0] == "eleitos" and m.relogio < as_(6, 0, 35))
        # vermelho nas duas só quando o site não muda mesmo
        m = mundo(as_(5, 12))
        m.agenda.append((as_(5, 23, 59), lambda: setattr(m, "cloudflare", False)))
        caso("o build do Cloudflare não sai: as duas acabam em vermelho, com um commit só", TP.noite(m, [aperto1, aperto2]) == [(BOTAO, "falhou")] * 2 and m.nossos() == 1)

        # ------------------------------------------------------------ o ensaio da espera longa
        def longa(m, passo, **amb):
            saida = m.tmp / "saida.txt"
            saida.write_text("")
            novas = {"ENSAIO": "sim", "GITHUB_OUTPUT": str(saida), "GITHUB_RUN_ID": "7", "GH_TOKEN": None, "MINUTOS": None, "ACABOU": None, **amb}
            velhas = {k: os.environ.pop(k, None) for k in novas}
            os.environ.update({k: v for k, v in novas.items() if v is not None})
            try:
                return L.principal([passo], m), dict(l.split("=", 1) for l in saida.read_text().splitlines())
            finally:
                for k, v in velhas.items():
                    os.environ.pop(k, None)
                    if v is not None:
                        os.environ[k] = v

        for minutos, fim in (("1", as_(3, 10, 1)), ("335", as_(3, 15, 35)), (None, as_(3, 15, 35))):
            m = mundo(as_(3, 10), ComJobs)
            antes = m.cabeca()
            rc, s = longa(m, "primeiro", MINUTOS=minutos)
            caso(f"espera longa: o 1º job espera {minutos or 'sem dizer quanto, 335'} min", rc == 0 and m.relogio == fim and s == {"acabou": str(int(fim.timestamp()))} and not m.gits)
        caso("espera longa: é a mais longa do dia, da abertura da janela às 23h50", fim - as_(3, 10) == P.TROCA_DE_JOB - P.ABRE)
        m.relogio += timedelta(seconds=42)
        rc, _ = longa(m, "segundo", ACABOU=s["acabou"])
        caso("espera longa: o 2º job espera até 15 min depois, ensaia e não publica", rc == 0 and as_(3, 15, 50) <= m.relogio < as_(3, 15, 51) and m.cabeca() == antes
             and not {"commit", "push"} & set(m.gits) and any("Ensaio certo" in x for x in m.resumos))
        caso("espera longa: o resumo diz quanto cada job esperou para começar", "42 s depois" in m.resumos[1] and "| primeiro | 10h00:05 | 10h00:09 | 4 s |" in m.resumos[-1]
             and "| segundo | 12h50:20 | 12h50:51 | 31 s |" in m.resumos[-1])
        m = mundo(as_(3, 15, 35), ComJobs)
        m.jobs = 403
        rc, _ = longa(m, "segundo", ACABOU=s["acabou"])
        caso("espera longa: sem a lista dos jobs, diz onde ver, sem erro", rc == 0 and "página da execução" in m.resumos[-1])
        m = mundo(as_(3, 10), ComJobs)
        caso("espera longa: minutos que não cabem no job, ou que não são número, param", longa(m, "primeiro", MINUTOS="400")[0] == longa(m, "primeiro", MINUTOS="x")[0] == 1
             and m.relogio == as_(3, 10))
        ler = lambda arq: (P.RAIZ / ".github/workflows" / arq).read_text(encoding="utf-8")
        espera = re.sub(r"(?m)(^|[ \t]+)#.*$", "", ler("posse-2027-espera.yml"))
        caso("workflow da espera longa: só leitura, só ensaio, só à mão, em fila própria e sem segredo", re.findall(r"(?m)^permissions:\n((?:  .*\n)+)", espera) == ["  contents: read\n"]
             and espera.count("permissions:") == 1 and "write" not in espera and "\n  ENSAIO: sim\n" in espera and espera.count("ENSAIO") == 1 and "schedule" not in espera
             and "group: posse-2027-espera\n" in espera and "secrets." not in espera and "git " not in espera)
        tempos = lambda wf: re.findall(r"timeout-minutes: (\d+)", wf)
        caso("workflow da espera longa: o padrão é a espera mais longa, com 10 min de folga no job", re.findall(r'default: "(\d+)"', espera) == [str(L.A_MAIS_LONGA)]
             and L.A_MAIS_LONGA + 10 <= int(tempos(espera)[0]))
        caso("workflow da espera longa: os mesmos tempos e servidores dos dois jobs que publicam", tempos(espera) == tempos(re.sub(r"(?m)(^|[ \t]+)#.*$", "", ler("posse-2027.yml")))[1:]
             and set(re.findall(r"runs-on: (\S+)", espera)) == {"ubuntu-24.04"})

        # ------------------------------------------------------------ o commit de emergência
        velhas = {k: os.environ.get(k) for k in TP.IDENTIDADE}
        os.environ.update(TP.IDENTIDADE)
        git_de_verdade, github = E._git, E.GITHUB

        def emergencia(m, *args):
            """O comando, com o repositório local no lugar do GitHub e o build do Cloudflare a cada mudança do main."""
            def git_(pasta, *a, env=None):
                topo = m.cabeca()
                r = git_de_verdade(pasta, *a, env=env)
                if m.cabeca() != topo:
                    m._build_do_cloudflare()
                return r
            E._git, E.GITHUB = git_, str(m.remoto)
            try:
                return E.principal(list(args), m)
            finally:
                E._git, E.GITHUB, m.ensaio = git_de_verdade, github, False

        no_ar = lambda m: P.ler_no_ar(m, P.eleitos(m.raiz))[0]
        ref = lambda m: git_de_verdade(m.raiz, "rev-parse", "-q", "--verify", E.REF)[1]

        def criado(**k):
            m = mundo(as_(5, 17, 30), **k)
            return m, emergencia(m, "criar"), ref(m)

        try:
            m, rc, novo = criado()
            base = m.cabeca()
            caso("emergência: criar deixa um commit vazio sobre o main, com a data de 0h05 de 06/01, e não envia nada", rc == 0 and len(novo) == 40
                 and git_de_verdade(m.raiz, "log", "-1", "--format=%P %ct %s", novo)[1] == f"{base} {int(P.PUBLICA.timestamp())} {E.ASSUNTO}"
                 and git_de_verdade(m.raiz, "diff", "--name-only", base, novo) == (0, "") and any("Testado numa cópia" in x for x in m.log) and any(novo in x for x in m.log))
            for h in (as_(5, 17, 45), as_(5, 23, 59), as_(6, 0, 4), as_(7, 0)):
                m.relogio = h
                caso(f"emergência: enviar às {P.hora(h)} é recusado", emergencia(m, "enviar", novo) == 1 and m.cabeca() == base)
            m.relogio = as_(6, 0, 15)
            caso("emergência: à 0h15, envia e o site mostra os eleitos", emergencia(m, "enviar", novo) == 0 and m.cabeca() == novo and no_ar(m) == "eleitos" and m.relogio < as_(6, 0, 20))
            caso("emergência: de novo, nada a enviar", emergencia(m, "enviar", novo) == 0 and m.cabeca() == novo and any("Nada a enviar" in x for x in m.log))
            rc, _ = TP.tudo(m, RESERVA)
            caso("emergência: a tarefa que chega depois só confere", rc == 0 and m.nossos() == 0 and m.cabeca() == novo)

            m, _, novo = criado()
            m.relogio = as_(6, 0, 15)
            m.agenda.append((as_(6, 0, 15, ), lambda: None))
            espera_no_ar, P.esperar_no_ar = P.esperar_no_ar, cai  # enviado, e o build ainda não saiu
            try:
                emergencia(m, "enviar", novo)
            except Caiu:
                pass
            finally:
                P.esperar_no_ar = espera_no_ar
            antes = no_ar(m)
            rc, _ = TP.tudo(m, RESERVA)
            caso("emergência: a reserva que chega antes de o build sair espera por ele, sem outro commit", antes == "antes" and rc == 0 and m.nossos() == 0 and m.cabeca() == novo)

            m, _, novo = criado()
            m.relogio = as_(5, 23, 30)
            rc, _ = TP.tudo(m)
            deles = m.cabeca()
            caso("emergência: com a tarefa já publicada, não há o que enviar", rc == 0 and emergencia(m, "enviar", novo) == 0 and m.cabeca() == deles and m.nossos() == 1)
            caso("emergência: e o push direto é recusado pelo próprio Git", git_de_verdade(m.raiz, "push", str(m.remoto), f"{novo}:refs/heads/main")[0] != 0 and m.cabeca() == deles)

            m, _, novo = criado()
            m.relogio, m.cloudflare = as_(5, 23, 30), False
            TP.tudo(m)
            deles, m.cloudflare = m.cabeca(), True
            caso("emergência: a tarefa publicou e o build não saiu: recusa e diz o que fazer; outro criado na hora resolve",
                 emergencia(m, "enviar", novo) == 1 and m.cabeca() == deles and any("crie outro" in x for x in m.log)
                 and emergencia(m, "criar") == 0 and emergencia(m, "enviar", ref(m)) == 0 and no_ar(m) == "eleitos")

            m, _, novo = criado()
            m.relogio = as_(6, 0, 5)
            m.no_push = lambda: git_de_verdade(m.raiz, "push", str(m.remoto), f"{novo}:refs/heads/main") and m._build_do_cloudflare()
            rc, _ = TP.tudo(m)
            caso("emergência: enviada no mesmo instante da tarefa, entra uma só", rc == 0 and m.cabeca() == novo and m.nossos() == 0 and no_ar(m) == "eleitos")

            m, _, novo = criado()
            m.commit_de_fora("outro push às 19h", {"a": "1"}, quando=as_(5, 19))
            m.relogio, topo = as_(6, 0, 15), m.cabeca()
            caso("emergência: se o main andou na véspera, recusa sem enviar", emergencia(m, "enviar", novo) == 1 and m.cabeca() == topo and any("outro push às 19h" in x for x in m.log))
            caso("emergência: um hash que não é dela é recusado", emergencia(m, "enviar", topo) == 1 and emergencia(m, "enviar", "nada") == 1 and m.cabeca() == topo)
            m = mundo(as_(5, 17, 30))
            m.formato_novo = True
            caso("emergência: se o build desse commit não mostra os 27 eleitos, não cria", emergencia(m, "criar") == 1 and ref(m) == "" and "não mostra os 27 eleitos" in m.log[-1])
            m, rc, novo = criado(com_eleitos=False)
            caso("emergência: sem os 27 eleitos no main, não cria", rc == 1 and novo == "")
            caso("emergência: só ao GitHub, sem forçar, fora da cópia do teste", E.GITHUB.startswith("https://github.com/")
                 and (P.RAIZ / "rotina/posse_emergencia.py").read_text(encoding="utf-8").count('"--force"') == 1)
        finally:
            for k, v in velhas.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    print(f"Testes da virada: {total - len(falhas)} de {total} certos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(executar())
