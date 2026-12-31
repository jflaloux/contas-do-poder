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
# quanto a rodada agendada das 8h17 demorou para começar, nas 13 terças de 06/10 a 29/12/2026 (registro do GitHub Actions)
ATRASOS = ["5:55", "7:03", "4:22", "5:25", "7:10", "7:24", "8:35", "9:57", "21:45", "11:08", "17:45", "6:41", "7:35"]


class Falso(P.Mundo):
    """O relógio, a lista de rodadas e o site no ar são de mentira. rodadas=None: a lista não abre; "erro": a internet quebra."""
    def __init__(self, agora, raiz, rodadas=(), no_ar=None, site=200):
        self.hora, self.raiz, self.rodadas, self.no_ar, self.site = agora, raiz, rodadas, no_ar, site
        self.log, self.resumos, self.pedidos = [], [], []

    def agora(self):
        return self.hora

    def dizer(self, texto):
        self.log.append(texto)

    def resumo(self, texto):
        self.resumos.append(texto)

    def baixar(self, url, cabecalhos=None):
        self.pedidos.append(url)
        if self.rodadas == "erro":
            raise RuntimeError("quebrou")
        if url.startswith(P.PAGINA):
            return self.site, self.no_ar or ""
        assert url == P.RODADA, url
        if self.rodadas is None:
            return 403, ""
        return 200, json.dumps({"workflow_runs": [{"id": r[0], "created_at": r[1].astimezone(P.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                   "status": r[2] if len(r) > 2 else "completed"} for r in self.rodadas]})


def comecar(m, **amb):
    """As saídas da trava, com as variáveis do workflow."""
    with tempfile.TemporaryDirectory() as tmp:
        saida = Path(tmp) / "saida"
        saida.write_text("")
        nomes = ("GITHUB_EVENT_NAME", "GITHUB_RUN_ID", "GH_TOKEN", "RETOMAR", "DEPOIS_DA_POSSE", "ENSAIAR_TRAVA", "GITHUB_OUTPUT")
        velhas = {k: os.environ.pop(k, None) for k in nomes}
        os.environ.update({"GITHUB_OUTPUT": str(saida), "GITHUB_RUN_ID": "1", **amb})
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
                m = mundo(d, rodadas="erro")
                if comecar(m, GITHUB_EVENT_NAME=evento, **extras) != {"segue": "sim", "limite": "355", "liberada": "nao"} or m.resumos or m.pedidos:
                    muda.append((d, evento, extras))
        caso(f"fora de 05 e 06/01/2027: segue, 355 min, sem internet {muda[:2]}", not muda and (T.COMECO, T.FIM) == (as_(5, 0), as_(7, 0)))

        # --- a agendada
        caso("agendada: roda cedo, sem outra no dia", segue(as_(5, 8, 17), "schedule") and segue(as_(5, 13, 29), "schedule"))
        meia_hora = [as_(5, 13, 30) + timedelta(minutes=30 * i) for i in range(69)]
        caso("agendada: das 13h30 de 05/01 ao fim de 06/01 nunca roda, nem com a opção de liberar e o site já trocado",
             meia_hora[-1] == as_(6, 23, 30) and not any(segue(h, "schedule", liberar=lib, no_ar=depois) for h in meia_hora for lib in (False, True)))
        chegadas = [as_(5, 8, 17) + timedelta(hours=int(a.split(":")[0]), minutes=int(a.split(":")[1])) for a in ATRASOS]
        caso("agendada: com os 13 atrasos já vistos, só a das 12h39 rodaria", [c for c in chegadas if segue(c, "schedule")] == [as_(5, 12, 39)])
        de_manha = [(9, as_(5, 8, 2))]
        caso("agendada: com uma rodada à mão de manhã, nenhuma roda", not any(segue(c, "schedule", rodadas=de_manha) for c in [as_(5, 8, 17), *chegadas]))
        # a fila (concurrency atualizar-dados): a que chega durante a da manhã só decide quando a outra acaba, e a lista já a traz acabada
        na_fila = lambda agora, estado: segue(agora, "schedule", rodadas=[(1, as_(5, 9, 40), "in_progress"), (9, as_(5, 8, 2), estado), (3, as_(29, 15, ano=2026, mes=12))])
        caso("agendada que chega às 9h40, durante a da manhã, e decide quando ela acaba (10h40, 12h30 ou 17h50): não roda",
             not any(na_fila(as_(5, h, mi), e) for h, mi in ((10, 40), (12, 30), (17, 50)) for e in ("completed", "in_progress")))
        caso("agendada: a própria execução e as dos outros dias não contam (04/01 às 23h30 já é dia 5 em UTC)",
             segue(as_(5, 9), "schedule", rodadas=[(1, as_(5, 9)), (2, as_(4, 23, 30)), (3, as_(29, 15, ano=2026, mes=12))]))
        caso("agendada: a de 0h10 de 05/01 conta", not segue(as_(5, 9), "schedule", rodadas=[(2, as_(5, 0, 10))]))
        caso("agendada: sem a lista das rodadas, ou com erro nela, não roda", not segue(as_(5, 9), "schedule", rodadas=None) and not segue(as_(5, 9), "schedule", rodadas="erro"))

        # --- à mão
        caso("à mão: roda de manhã, também com outra no dia e sem a lista", segue(as_(5, 8)) and segue(as_(5, 11), rodadas=de_manha) and segue(as_(5, 9), rodadas=None))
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
             and "| 05/01 08h00 | roda | roda | roda | roda |" in m.resumos[-1] and "| 06/01 06h02 | não roda | não roda | não roda | não roda |" in m.resumos[-1])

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
                                                                              as_(5, 19, ano=2026), as_(30, 9, ano=2026, mes=12), as_(5, 19, ano=2028), as_(6, 3, ano=2028)]
        errado = lambda f: [h.isoformat() for h in horas if not f(h)][:3]

        ver = passo(wf, "Ver se é 05 ou 06/01/2027")
        caso(f"workflow: a trava só trabalha em 05 e 06/01/2027 {(e := errado(lambda h: bash(ver, h)[::2] == (0, 'virada=sim' + chr(10) if T.hoje_protegido(h) else '')))}", not e)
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
        caso("workflow: o job da trava só lê, não usa o cache e não roda robô", "contents: read" in trava and "write" not in trava and "cache" not in trava and "coletar.py" not in trava)
        caso("workflow: nos outros dias, o job da trava só olha a data", trava.count("- name:") == 4
             and trava.count("if: ${{ steps.dia.outputs.virada == 'sim' || inputs.ensaiar_trava }}") == 2 and trava.count("        if: ") == 3)
        caso("workflow: a agenda da rodada não muda", re.findall(r'cron: "([^"]+)"', wf) == ["17 11 * * 2"])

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
        funcao = re.search(r"(?m)^virada\(\) .*\n", mac).group(0)
        comeco = funcao + re.search(r"(?m)^virada && .*\n", mac).group(0) + "echo RODOU\n"
        no_mac = lambda h: bash(comeco, h, github=False)[:2]
        caso(f"Mac: não roda em 05 nem em 06/01/2027 {(e := errado(lambda h: (no_mac(h) == (0, 'RODOU' + chr(10))) is not T.hoje_protegido(h) and no_mac(h)[0] == 0))}", not e)
        envio = funcao + "avisar() { echo \"AVISO $1\"; }\n" + re.search(r"(?m)^      virada && .*\n", mac).group(0) + "echo ENVIOU\n"
        caso(f"Mac: não envia nos dois dias, com aviso {(e := errado(lambda h: bash(envio, h, github=False)[:2] == ((1, 'AVISO Rodada sem envio' + chr(10)) if T.hoje_protegido(h) else (0, 'ENVIOU' + chr(10)))))}", not e)
        caso("Mac: vem antes de mexer no Git e vale também com --agora", mac.index("\nvirada && ") < mac.index('if [ "$AGORA" = 0 ]') < mac.index("git fetch"))
        caso("Mac: está antes do único push", mac.count("git push --quiet") == 1 and mac.index("for tentativa in 1 2 3") < mac.index("      virada && ") < mac.index("git push --quiet"))

    print(f"Testes da trava da virada: {total - len(falhas)} de {total} certos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(executar())
