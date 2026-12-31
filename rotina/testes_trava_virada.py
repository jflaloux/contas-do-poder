"""Testes da trava das rodadas em 05 e 06/01/2027 (rotina/trava_virada.py e os trechos de data no workflow e na rodada do Brasil), com
horas simuladas: python3 rotina/testes_trava_virada.py (só a biblioteca padrão e o bash). Temporário, como a trava."""
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import posse_2027 as P  # noqa: E402
import testes_posse_2027 as TP  # noqa: E402
import trava_virada as T  # noqa: E402

as_ = TP.as_
A_MAO = "workflow_dispatch"
# datas em que a trava já perdeu o efeito, mesmo que ninguém a tire do projeto
PASSOU = [as_(7, 0, 1), as_(12, 8, 17), as_(4, 8, 17, ano=2028)]
# quanto a rodada agendada das 8h17 demorou para começar, nas 13 terças de 06/10 a 29/12/2026 (registro do GitHub Actions)
ATRASOS = ["5:55", "7:03", "4:22", "5:25", "7:10", "7:24", "8:35", "9:57", "21:45", "11:08", "17:45", "6:41", "7:35"]


class Falso(P.Mundo):
    """O relógio e o site no ar são de mentira. quebra: a internet dá erro."""
    def __init__(self, agora, raiz, no_ar=None, site=200, quebra=False):
        self.hora, self.raiz, self.no_ar, self.site, self.quebra = agora, raiz, no_ar, site, quebra
        self.log, self.resumos, self.pedidos = [], [], []

    def agora(self):
        return self.hora

    def dizer(self, texto):
        self.log.append(texto)

    def resumo(self, texto):
        self.resumos.append(texto)

    def baixar(self, url, cabecalhos=None):
        self.pedidos.append(url)
        if self.quebra:
            raise RuntimeError("quebrou")
        assert url.startswith(P.PAGINA), url
        return self.site, self.no_ar or ""


def comecar(m, **amb):
    """As saídas da trava, com as variáveis do workflow."""
    with tempfile.TemporaryDirectory() as tmp:
        saida = Path(tmp) / "saida"
        saida.write_text("")
        nomes = ("GITHUB_EVENT_NAME", "RETOMAR", "DEPOIS_DA_POSSE", "ENSAIAR_TRAVA", "GITHUB_OUTPUT")
        velhas = {k: os.environ.pop(k, None) for k in nomes}
        os.environ.update({"GITHUB_OUTPUT": str(saida), **amb})
        try:
            assert T.comecar(m) == 0
        finally:
            for k, v in velhas.items():
                os.environ.pop(k, None)
                if v is not None:
                    os.environ[k] = v
        return dict(l.split("=", 1) for l in saida.read_text().splitlines())


def passo(wf, nome):
    """O texto do run: do passo do workflow com esse nome, como o bash do GitHub o recebe."""
    corpo = re.search(r"- name: " + re.escape(nome) + r"\n(?:        .*\n)*?        run: \|\n((?:          .*\n|\n)+)", wf).group(1)
    return re.sub(r"(?m)^          ", "", corpo)


def vale(expr, valores):
    """Uma expressão ${{ }} do workflow, com os valores dados (o que falta é vazio)."""
    e = re.sub(r"^\$\{\{|\}\}$", "", expr.strip()).replace("cancelled()", "False").replace("&&", " and ").replace("||", " or ")
    e = re.sub(r"!(?!=)", " not ", e)
    e = re.sub(r"\b(?:steps|needs|inputs)\.[\w.]+", lambda m: repr(valores.get(m.group(0), "")), e)
    return eval(e.strip(), {"__builtins__": {}})  # noqa: S307 (o texto é o do próprio workflow)


def executar():
    falhas, total = [], 0

    def caso(nome, certo):
        nonlocal total
        total += 1
        if not certo:
            falhas.append(nome)
            print(f"  FALHOU: {nome}")

    with tempfile.TemporaryDirectory(prefix="testes-trava-") as tmp:
        raiz = Path(tmp)
        (raiz / "site/dados").mkdir(parents=True)
        (raiz / "site/dados/governadores.json").write_text(TP.dados(), encoding="utf-8")
        antes, depois = TP.pagina(TP.dados(), "2027-01-05"), TP.pagina(TP.dados(), "2027-01-06")
        mundo = lambda agora, **k: Falso(agora, raiz, **k)

        def segue(agora, evento=A_MAO, retomar=False, liberar=False, **k):
            m = mundo(agora, **k)
            s = comecar(m, GITHUB_EVENT_NAME=evento, RETOMAR=str(retomar).lower(), DEPOIS_DA_POSSE=str(liberar).lower())
            # quem não roda tem de dizer por quê
            assert s["segue"] == "sim" or (m.resumos and "NÃO roda" in m.resumos[0]), (agora, s, m.resumos)
            return s["segue"] == "sim"

        # --- fora das duas datas
        muda = []
        for d in (as_(4, 23, 59), as_(7, 0), as_(12, 8, 17), as_(5, 19, ano=2028), as_(6, 3, ano=2028), as_(5, 19, ano=2026)):
            for evento, extras in (("schedule", {}), (A_MAO, {}), (A_MAO, {"RETOMAR": "true"}), (A_MAO, {"DEPOIS_DA_POSSE": "true"})):
                m = mundo(d, quebra=True)
                if comecar(m, GITHUB_EVENT_NAME=evento, **extras) != {"segue": "sim", "limite": "355", "liberada": "nao"} or m.resumos or m.pedidos:
                    muda.append((d, evento, extras))
        caso(f"fora de 05 e 06/01/2027: segue, 355 min, sem internet {muda[:2]}", not muda and (T.COMECO, T.FIM) == (as_(5, 0), as_(7, 0)))

        # --- a agendada: em 05 e 06/01, em hora nenhuma
        chegadas = [as_(5, 8, 17) + timedelta(hours=int(a.split(":")[0]), minutes=int(a.split(":")[1])) for a in ATRASOS]
        agendada = [*(as_(5, h, mi) for h, mi in ((8, 17), (12, 39), (13, 29), (17, 59))), as_(6, 0, 2), as_(6, 23, 50), *chegadas]
        caso("os atrasos já vistos vão das 12h39 de 05/01 às 6h02 de 06/01", (min(chegadas), max(chegadas)) == (as_(5, 12, 39), as_(6, 6, 2)))
        caso("agendada: em 05 e 06/01 não roda em hora nenhuma, nem com a opção de liberar e o site já trocado",
             not any(segue(h, "schedule", liberar=lib, no_ar=depois) for lib in (False, True)
                     for h in [*agendada, *(as_(5, 0) + timedelta(minutes=30 * i) for i in range(96))]))
        m = mundo(as_(5, 8, 17), quebra=True)
        caso("agendada: diz que em 05/01 a rodada só começa à mão, e decide sem internet", comecar(m, GITHUB_EVENT_NAME="schedule")["segue"] == "nao"
             and "em 05/01 a rodada só começa à mão" in m.resumos[0] and not m.pedidos)

        # --- à mão
        caso("à mão: roda de manhã, sem precisar da internet", segue(as_(5, 8), quebra=True) and segue(as_(5, 11), quebra=True))
        caso("à mão: a última hora é 13h29", segue(as_(5, 13, 29)) and not segue(as_(5, 13, 30)))
        caso("à mão, retomada: até as 16h59", segue(as_(5, 16, 59), retomar=True) and not segue(as_(5, 17), retomar=True))
        caso("à mão: na virada, não roda", not any(segue(h, retomar=r) for h in (as_(5, 18), as_(5, 23, 59), as_(6, 0, 6), as_(6, 12), as_(6, 23, 59)) for r in (False, True)))
        caso("liberar: antes da 0h05 de 06/01, nunca", not any(segue(h, liberar=True, no_ar=depois) for h in (as_(5, 15), as_(5, 18), as_(5, 23, 59), as_(6, 0, 4))))
        caso("liberar: com o site ainda na véspera, fora do ar ou outra página, não", not segue(as_(6, 8), liberar=True, no_ar=antes)
             and not segue(as_(6, 8), liberar=True, no_ar=depois, site=503) and not segue(as_(6, 8), liberar=True, no_ar="<p>x</p>"))
        caso("liberar: depois da conferência, com os 27 no ar, sim; sem a opção, não", segue(as_(6, 0, 30), liberar=True, no_ar=depois)
             and segue(as_(6, 8), liberar=True, no_ar=depois) and not segue(as_(6, 8), no_ar=depois))
        caso("liberada: o job com o tempo de sempre", comecar(mundo(as_(6, 8), no_ar=depois), GITHUB_EVENT_NAME=A_MAO, DEPOIS_DA_POSSE="true")
             == {"segue": "sim", "limite": "355", "liberada": "sim"})
        # um estado com a posse segurada (rotina/segurar_posse.py, quando estiver no projeto): vale quem está no cargo nele
        if "posse_segurada" in (P.RAIZ / "rotina/posse_2027.py").read_text(encoding="utf-8"):
            estados = json.loads(TP.dados())["e"]
            for e in estados[1:3]:
                del e["el"]
            segurado, com = json.dumps({"e": estados}), raiz / "segurado"
            for arq, texto in (("site/dados/governadores.json", segurado),
                               ("dados/governadores/governadores.json", json.dumps([{"uf": e["uf"], "posse_segurada": {"dia": None}} for e in estados[1:3]]))):
                (com / arq).parent.mkdir(parents=True)
                (com / arq).write_text(texto, encoding="utf-8")
            def libera(no_ar):
                m = Falso(as_(6, 8), com, no_ar=no_ar)
                return comecar(m, GITHUB_EVENT_NAME=A_MAO, DEPOIS_DA_POSSE="true")["segue"] == "sim"
            caso("liberar: com dois estados segurados, vale quem está no cargo neles", libera(TP.pagina(segurado, "2027-01-06"))
                 and not libera(TP.pagina(segurado, "2027-01-05")) and not libera(depois))
        else:
            print("(sem rotina/segurar_posse.py: o caso do estado segurado fica de fora)")

        # --- o ensaio no GitHub
        m = mundo(as_(4, 15), no_ar=antes)
        s = comecar(m, GITHUB_EVENT_NAME=A_MAO, ENSAIAR_TRAVA="true")
        caso("ensaio: mostra as decisões e nunca deixa a rodada seguir", s["segue"] == "nao" and m.resumos[-1].count("\n| ") == 12
             and "| 05/01 08h00 | não roda | roda | roda | roda |" in m.resumos[-1]
             and "| 04/01 20h00 | roda | roda | roda | roda |" in m.resumos[-1] and "| 06/01 06h02 | não roda | não roda | não roda | não roda |" in m.resumos[-1])

        # --- os trechos no shell, como estão nos dois arquivos, com a data de mentira
        wf = (P.RAIZ / ".github/workflows/atualizar-dados.yml").read_text(encoding="utf-8")
        mac = (P.RAIZ / "rotina/semana-brasil.sh").read_text(encoding="utf-8")
        falsos = raiz / "bin"
        falsos.mkdir()
        (falsos / "date").write_text('#!/bin/bash\n[ "$1" = +%s ] && { echo "$STUB_S"; exit 0; }\n[ "$TZ" = "<-03>3" ] || exit 9\n'
                                     'case "$1" in +%Y%m%d) echo "${STUB_H:0:8}";; +%Y%m%d%H) echo "${STUB_H:0:10}";; +%Y%m%d%H%M) echo "$STUB_H";; *) exit 9;; esac\n')
        (falsos / "date").chmod(0o755)

        def bash(texto, agora, github=True, **amb):
            """(código, o que disse, o que gravou): no GitHub, com o -e e o pipefail dele; no Mac, com as opções do script."""
            grava = raiz / "grava"
            grava.write_text("")
            (raiz / "motivo.txt").unlink(missing_ok=True)
            r = subprocess.run(["bash", *(("-e", "-o", "pipefail") if github else ("-uo", "pipefail")), "-c", texto], cwd=raiz, capture_output=True, text=True,
                               env={"PATH": f"{falsos}:{os.environ['PATH']}", "STUB_H": agora.strftime("%Y%m%d%H%M"), "STUB_S": str(int(agora.timestamp())), "RUNNER_TEMP": str(raiz),
                                    **{k: str(grava) for k in ("GITHUB_ENV", "GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY")}, **amb})
            return r.returncode, r.stdout, grava.read_text()

        real = subprocess.run(["bash", "-c", "TZ='<-03>3' date -r 1799204700 +%Y%m%d%H%M 2>/dev/null || TZ='<-03>3' date -d @1799204700 +%Y%m%d%H%M"], capture_output=True, text=True).stdout
        caso("a hora de Brasília do shell é a certa neste sistema", real.strip() == as_(6, 0, 5).strftime("%Y%m%d%H%M") and int(as_(6, 0, 5).timestamp()) == 1799204700)
        horas = [as_(4, 0) + timedelta(minutes=47 * i) for i in range(154)] + [as_(5, 0), as_(5, 17, 54), as_(5, 17, 55), as_(5, 17, 59), as_(5, 18), as_(6, 23, 59), as_(7, 0),
                                                                              as_(5, 19, ano=2026), as_(30, 9, ano=2026, mes=12), as_(5, 19, ano=2028), as_(6, 3, ano=2028), *PASSOU]
        errado = lambda f: [h.isoformat() for h in horas if not f(h)][:3]

        ver = passo(wf, "Ver se é 05 ou 06/01/2027")
        caso(f"workflow: a trava só trabalha em 05 e 06/01/2027 {(e := errado(lambda h: bash(ver, h, GITHUB_EVENT_NAME=A_MAO) == (0, '', 'virada=sim' + chr(10) if T.hoje_protegido(h) else '')))}", not e)
        primeiro = passo(wf, "A virada da posse (só em 05 e 06/01/2027)")
        for saida, liberada in (("sim", "nao"), ("sim", "sim"), ("", ""), ("nao", "nao")):
            def certo(h):
                roda = not T.hoje_protegido(h) or (saida == "sim" and (h < T.PROTEGIDO or liberada == "sim"))
                rc, dito, gravou = bash(primeiro, h, SEGUE=saida, LIBERADA=liberada)
                return (rc, dito, gravou) == (0, "", "") if roda else rc == 1 and "::error::" in dito and "Nada foi coletado" in gravou
            caso(f"1º passo da rodada, trava={saida or 'falhou, ausente ou demorou'}, liberada={liberada or 'vazia'}: nas duas datas, só com o sim {(e := errado(certo))}", not e)
        caso("1º passo da rodada: sem conseguir ler a hora, não roda", bash("date() { :; }\n" + primeiro, as_(5, 9), SEGUE="", LIBERADA="")[0] == 1)

        prazo = passo(wf, "Marcar o prazo da coleta").split("chmod ")[0]
        def prazo_certo(h):
            normal = int(h.timestamp()) + 325 * 60
            na_vespera = h.strftime("%Y%m%d") == "20270105" and normal > int(as_(5, 17, 25).timestamp())
            return bash(prazo, h) == (0, "", f"PRAZO_FIM={int(as_(5, 17, 25).timestamp()) if na_vespera else normal}\n")
        caso(f"prazo da coleta: 325 min; em 05/01/2027, até as 17h25 {(e := errado(prazo_certo))}", not e)

        envio = re.search(r'            h="\$\(TZ=.*?\n            fi\n(?=            git push)', wf, re.S).group(0) + "echo ENVIOU\n"
        for liberada in ("nao", "sim", ""):
            def envio_certo(h):
                livre = h < as_(5, 17, 55) or h >= as_(7, 0) or liberada == "sim"
                rc, dito, _ = bash(envio, h, LIBERADA=liberada)
                return (rc, dito) == (0, "ENVIOU\n") if livre else rc == 1 and "ENVIOU" not in dito and (raiz / "motivo.txt").exists()
            caso(f"envio, liberada={liberada or 'vazia'}: proibido das 17h55 de 05/01 ao fim de 06/01/2027 {(e := errado(envio_certo))}", not e)
        laco = wf[wf.index("for tentativa in 1 2 3; do"):wf.index("O push não saiu depois de 3 tentativas")]
        caso("envio: a conta está no laço das três tentativas, logo antes do único push do workflow", wf.count("git push") == 1 and 'h="$(TZ=' in laco)

        # --- o resto do workflow
        caso("workflow: a rodada só não começa com um «nao» da trava ou no ensaio dela",
             "    needs: trava\n    if: ${{ !cancelled() && !inputs.ensaiar_trava && needs.trava.outputs.segue != 'nao' }}\n" in wf
             and "timeout-minutes: ${{ fromJSON(needs.trava.outputs.limite || '355') }}" in wf and "LIBERADA: ${{ needs.trava.outputs.liberada }}" in wf)
        trava, rodada = wf[wf.index("\n  trava:"):wf.index("\n  atualizar:")], wf[wf.index("\n  atualizar:"):]
        caso("workflow: o 1º passo da rodada é o da virada, antes do código e do cache", re.search(r"- name: (.*)", rodada).group(1) == "A virada da posse (só em 05 e 06/01/2027)")
        caso("workflow: o job da trava só lê, não grava cache e não roda robô", "contents: read" in trava and "write" not in trava and "coletar.py" not in trava
             and re.findall(r"actions/cache\S*", trava) == ["actions/cache/restore@v6"])
        caso("workflow: nos outros dias, o job da trava só olha a data", trava.count("- name:") == 5 and trava.count("        if: ") == 4
             and trava.count("if: ${{ steps.dia.outputs.virada == 'sim' || inputs.ensaiar_trava }}") == 2 and trava.count("if: ${{ inputs.ensaiar_trava }}") == 2)
        le_cache = lambda job: re.search(r"        uses: actions/cache/restore@v6\n        with:\n(?:          .*\n)+", job).group(0)
        caso("workflow: o ensaio da trava lê o mesmo cache que a rodada (mesma pasta e mesmo prefixo), sem poder derrubar o job nem passar do tempo dele",
             le_cache(trava) == le_cache(rodada) and "restore-keys: downloads-\n" in le_cache(trava)
             and "        if: ${{ inputs.ensaiar_trava }}\n        continue-on-error: true\n        timeout-minutes: 2\n        uses: actions/cache/restore@v6\n" in trava
             and "    timeout-minutes: 5\n" in trava and trava.index("rotina/trava_virada.py\n\n") < trava.index("actions/cache/restore"))
        caso("workflow: só a trava e a rodada, e nenhum outro workflow começa por causa deste", re.findall(r"(?m)^  (\w+):$", wf[wf.index("\njobs:"):]) == ["trava", "atualizar"]
             and not [a.name for a in (P.RAIZ / ".github/workflows").iterdir() if "workflow_run" in a.read_text(encoding="utf-8")])
        caso("workflow: a agenda da rodada não muda", re.findall(r'cron: "([^"]+)"', wf) == ["17 11 * * 2"])

        funcao = re.search(r"(?m)^virada\(\) .*\n", mac).group(0)
        comeco = funcao + re.search(r"(?m)^virada && .*\n", mac).group(0) + "echo RODOU\n"
        no_mac = lambda h: bash(comeco, h, github=False)[:2]
        envio_mac = funcao + "avisar() { echo \"AVISO $1\"; }\n" + re.search(r"(?m)^      virada && .*\n", mac).group(0) + "echo ENVIOU\n"

        # --- a execução inteira, job por job e passo por passo, com as condições e os comandos que estão no workflow
        CACHE = "Renovar o prazo dos downloads guardados (só no ensaio da trava)"

        def execucao(agora, evento, script="certo", **entradas):
            """(como acaba a trava, a rodada e a execução; o que ficou no registro e no resumo). Como no GitHub: o job cujo if: é falso fica
            pulado, sem nenhum passo (nem os de always()), e a execução com um job certo e outro pulado acaba certa."""
            v, dito, certo, nomes = {f"inputs.{k}": x for k, x in entradas.items()}, "", True, []
            for nome, corpo in re.findall(r"      - name: (.*)\n((?:        .*\n|\n)*)", trava):
                se = re.search(r"(?m)^        if: (.*)$", corpo)
                if not certo or (se and not vale(se.group(1), v)):
                    continue
                nomes.append(nome)
                ident = re.search(r"(?m)^        id: (.*)$", corpo)
                if nome == "Ver se é 05 ou 06/01/2027":
                    rc, disse, gravou = bash(passo(wf, nome), agora, GITHUB_EVENT_NAME=evento)
                    certo, dito = rc == 0, disse + gravou
                    saidas = dict(l.split("=", 1) for l in gravou.splitlines() if re.match(r"\w+=", l))
                elif nome == "Decidir se a rodada pode rodar agora":
                    m = mundo(agora, no_ar=antes)
                    amb = {"GITHUB_EVENT_NAME": evento, "ENSAIAR_TRAVA": str(entradas.get("ensaiar_trava", False)).lower()}
                    certo, saidas = script == "certo", comecar(m, **amb) if script == "certo" else {}
                    dito += "".join(m.resumos)
                else:
                    assert nome in ("Baixar o código", "Testes da trava (só no ensaio dela)", CACHE), nome
                    continue
                v |= {f"steps.{ident.group(1)}.outputs.{k}": x for k, x in saidas.items()}
            for k, expr in re.findall(r"(?m)^      (\w+): (\$\{\{ .* \}\})$", trava[trava.index("    outputs:"):trava.index("    steps:")]):
                v[f"needs.trava.outputs.{k}"] = vale(expr, v)
            if not vale(re.search(r"(?m)^    if: (.*)$", rodada).group(1), v):
                como = "pulada"
            else:
                rc, disse, gravou = bash(primeiro, agora, SEGUE=v["needs.trava.outputs.segue"], LIBERADA=v["needs.trava.outputs.liberada"])
                como, dito = "parou no 1º passo" if rc else "rodou", dito + disse + gravou
                minutos = re.search(r"(?m)^    timeout-minutes: (.*)$", rodada).group(1).replace("fromJSON", "")
                v["minutos"] = int(vale(minutos, v))
            return ("certa" if certo else "falhou", como, "certa" if certo and como != "parou no 1º passo" else "falhou"), dito, v.get("minutos"), nomes

        ruins = []
        for h in agendada:
            for script in ("certo", "com erro ou ausente"):
                fim, dito, _, nomes = execucao(h, "schedule", script)
                if fim != ("certa", "pulada", "certa") or dito.count("em 05/01 a rodada só começa à mão. Nada foi coletado nem gravado.") != 2 or nomes != ["Ver se é 05 ou 06/01/2027"]:
                    ruins.append((h.isoformat(), script, fim))
        caso(f"execução agendada em 05/01 ou começada só em 06/01 (0h02, 6h02, 23h50): a rodada fica pulada, a execução acaba sem erro e diz o motivo no registro e no resumo {ruins[:2]}", not ruins)
        caso("execução à mão em 05/01 às 8h: a trava diz sim, e a rodada roda, com o job até as 18h", execucao(as_(5, 8), A_MAO)[0] == ("certa", "rodou", "certa")
             and execucao(as_(5, 13, 0), A_MAO)[2] == 299)
        caso("execução à mão em 05/01 às 13h30 e em 06/01: pulada, sem erro", all(execucao(h, A_MAO)[0] == ("certa", "pulada", "certa") for h in (as_(5, 13, 30), as_(5, 23), as_(6, 9))))
        caso("execução à mão em 05/01 com o script quebrado: a rodada para no 1º passo", execucao(as_(5, 8), A_MAO, "quebrado")[0] == ("falhou", "parou no 1º passo", "falhou"))
        ensaios = [execucao(h, A_MAO, ensaiar_trava=True) for h in (as_(4, 15), as_(5, 8), as_(12, 8))]
        caso("execução do ensaio da trava, em qualquer dia: a rodada fica pulada e o cache é lido", all(e[0][1] == "pulada" and e[3][-1] == CACHE for e in ensaios))
        caso("execução de verdade: a trava nunca lê o cache", not any(CACHE in execucao(h, ev)[3] for h in (as_(4, 15), as_(5, 8), as_(5, 13, 30), as_(6, 9), as_(12, 8)) for ev in ("schedule", A_MAO)))

        # --- a trava perde o efeito sozinha à 0h de 07/01/2027 (e antes de 05/01 não tem nenhum): todas as partes, uma por uma
        for h in (as_(4, 8, 17), as_(4, 23, 59), *PASSOU):
            normal = int(h.timestamp()) + 325 * 60
            certo = all((
                *(comecar(mundo(h, quebra=True), GITHUB_EVENT_NAME=ev) == {"segue": "sim", "limite": "355", "liberada": "nao"} for ev in ("schedule", A_MAO)),
                *(execucao(h, ev, script) == (("certa", "rodou", "certa"), "", 355, ["Ver se é 05 ou 06/01/2027"]) for ev in ("schedule", A_MAO) for script in ("certo", "com erro ou ausente")),
                bash(prazo, h) == (0, "", f"PRAZO_FIM={normal}\n"), bash(envio, h, LIBERADA="")[:2] == (0, "ENVIOU\n"), no_mac(h) == (0, "RODOU\n"),
                bash(envio_mac, h, github=False)[:2] == (0, "ENVIOU\n")))
            caso(f"{h:%d/%m/%Y %Hh%M}: agendada e à mão rodam como sempre, também sem o script; prazo, envio e rodada do Brasil iguais", certo)

        # o job da trava com o script de verdade quebrado, ausente ou parado: não há "sim" nenhum
        script = (P.RAIZ / "rotina/trava_virada.py").read_text(encoding="utf-8")
        for nome, texto in (("quebrado", "isto não é Python\n" + script), ("sem o módulo da posse", script), ("ausente", None), ("parado", "import time\ntime.sleep(60)\n")):
            pasta = raiz / nome.split()[0]
            (pasta / "rotina").mkdir(parents=True)
            if texto is not None:
                (pasta / "rotina/trava_virada.py").write_text(texto, encoding="utf-8")
            saida = pasta / "saida"
            saida.write_text("")
            try:
                rc = subprocess.run([sys.executable, "rotina/trava_virada.py"], cwd=pasta, capture_output=True, timeout=2, env={**os.environ, "GITHUB_OUTPUT": str(saida), "GITHUB_EVENT_NAME": A_MAO}).returncode
            except subprocess.TimeoutExpired:
                rc = "tempo"
            caso(f"script {nome}: nenhuma saída, e o 1º passo da rodada recusa", rc not in (0,) and saida.read_text() == "" and bash(primeiro, as_(5, 9), SEGUE="", LIBERADA="")[0] == 1)

        # --- a rodada do Brasil
        caso(f"Mac: não roda em 05 nem em 06/01/2027 {(e := errado(lambda h: (no_mac(h) == (0, 'RODOU' + chr(10))) is not T.hoje_protegido(h) and no_mac(h)[0] == 0))}", not e)
        caso(f"Mac: não envia nos dois dias, com aviso {(e := errado(lambda h: bash(envio_mac, h, github=False)[:2] == ((1, 'AVISO Rodada sem envio' + chr(10)) if T.hoje_protegido(h) else (0, 'ENVIOU' + chr(10)))))}", not e)
        caso("Mac: vem antes de mexer no Git e vale também com --agora", mac.index("\nvirada && ") < mac.index('if [ "$AGORA" = 0 ]') < mac.index("git fetch"))
        caso("Mac: está antes do único push", mac.count("git push --quiet") == 1 and mac.index("for tentativa in 1 2 3") < mac.index("      virada && ") < mac.index("git push --quiet"))

    print(f"Testes da trava da virada: {total - len(falhas)} de {total} certos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(executar())
