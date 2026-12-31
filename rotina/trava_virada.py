"""TEMPORÁRIO: sai do projeto em 08/01/2027, antes da rodada de 12/01, junto com a tarefa da posse. Quem tira: quem cuida dos
dados. A lista do que sai está no README, "A virada de 06/01/2027".

A trava da virada da posse: das 18h de 05/01/2027 ao fim de 06/01/2027 (Brasília), nenhuma rodada de dados roda nem envia nada
ao main. A posse dos governadores se publica nessa noite (rotina/posse_2027.py), e a rodada semanal, marcada para a terça 05/01
às 8h17, começou nas 13 vezes de 06/10 a 29/12/2026 de 4h22 a 21h45 depois da hora.

Este arquivo só decide se a rodada do GitHub começa (job "trava" do atualizar-dados.yml, em 05 e 06/01/2027 ou no ensaio): escreve
em GITHUB_OUTPUT segue (sim ou nao), limite (minutos do job) e liberada (sim ou nao), e o motivo no resumo da execução. As outras
partes são contas de data no próprio shell, para não dependerem dele: o primeiro passo do job da rodada (sem um "sim", não roda),
o prazo da coleta, o envio ao main e a rodada do Brasil (rotina/semana-brasil.sh). Um erro aqui conta como "não roda".

Testes, com horas simuladas: python3 rotina/testes_trava_virada.py"""
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import posse_2027 as P  # noqa: E402

COMECO = datetime(2027, 1, 5, 0, 0, tzinfo=P.BRASILIA)
PROTEGIDO = datetime(2027, 1, 5, 18, 0, tzinfo=P.BRASILIA)  # a tarefa da posse abre às 18h15
FIM = P.FECHA  # 07/01, 0h: a tarefa da posse ainda pode publicar em qualquer hora de 06/01
# a rodada completa mais longa, das 13 agendadas e 13 à mão até 29/12/2026: 3h49 (20/10, com o cache vazio)
DURACAO_MAX = timedelta(hours=3, minutes=50)
FOLGA = timedelta(minutes=40)
ULTIMA = PROTEGIDO - DURACAO_MAX - FOLGA  # 13h30
ULTIMA_RETOMADA = PROTEGIDO - timedelta(hours=1)  # a retomada levou de 2 a 6 min, fora uma de 37
JOB_MIN = 355  # o do workflow nos outros dias


def hoje_protegido(agora):
    return COMECO <= agora < FIM


def outra_rodada(m):
    """Já há outra rodada criada em 05/01, acabada ou não? None se a lista do GitHub não abre."""
    base = {"Accept": "application/vnd.github+json"}
    ficha = os.environ.get("GH_TOKEN")
    for cab in ([{**base, "Authorization": f"Bearer {ficha}"}] if ficha else []) + [base]:
        codigo, texto = m.baixar(P.RODADA, cab)
        if codigo == 200 and texto.lstrip().startswith("{"):
            dias = [datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")).astimezone(P.BRASILIA).date()
                    for r in json.loads(texto).get("workflow_runs", []) if str(r.get("id")) != os.environ.get("GITHUB_RUN_ID")]
            return COMECO.date() in dias
    return None


def decidir(m, evento, retomada=False, liberar=False):
    """(segue, motivo, liberada). Fora das duas datas, sempre (True, "", False), sem olhar mais nada."""
    agora = m.agora()
    if not hoje_protegido(agora):
        return True, "", False
    agendada = evento == "schedule"
    if agora >= PROTEGIDO:
        if agendada or not liberar:
            return False, ("das 18h de 05/01 ao fim de 06/01 nenhuma rodada roda, por causa da posse"
                           + ("" if agendada else "; depois da conferência da posse, dá para liberar à mão, com a opção depois_da_posse")), False
        if agora < P.PUBLICA:
            return False, "a posse ainda não foi publicada: só depois da 0h05 de 06/01 dá para liberar", False
        estado = P.ler_no_ar(m, P.eleitos(m.raiz))
        if estado[0] != "eleitos":
            return False, f"o site no ar ainda não mostra os 27 governadores da posse (/governadores {P.frase(estado)})", False
        return True, "liberada à mão: o site no ar já mostra os 27 governadores da posse", True
    if agendada:
        outra = outra_rodada(m)
        if outra is None:
            return False, "a lista das rodadas do GitHub não abriu, e não dá para saber se outra já começou hoje", False
        if outra:
            return False, "outra rodada já começou hoje", False
    ultima = ULTIMA_RETOMADA if retomada and not agendada else ULTIMA
    if agora >= ultima:
        return False, f"passou das {ultima:%Hh%M}: não acabaria com folga antes das 18h, quando começa a virada da posse", False
    return True, "tem de acabar antes das 18h: a coleta para às 17h25, e o envio, às 17h55", False


def limite(agora, liberada):
    """Os minutos do job da rodada: em 05/01, no máximo até as 18h, quando o GitHub encerra o job."""
    if not hoje_protegido(agora) or liberada:
        return JOB_MIN
    return max(1, min(JOB_MIN, int((PROTEGIDO - agora).total_seconds() // 60) - 1))  # o job começa segundos depois desta conta


def comecar(m):
    ligado = lambda nome: os.environ.get(nome) == "true"
    agora = m.agora()
    try:
        segue, motivo, liberada = decidir(m, os.environ.get("GITHUB_EVENT_NAME", ""), ligado("RETOMAR"), ligado("DEPOIS_DA_POSSE"))
    except Exception as e:  # noqa: BLE001 (o que vier: nas duas datas, na dúvida não roda)
        segue, motivo, liberada = not hoje_protegido(agora), f"a trava deu erro ({type(e).__name__}: {e})", False
    if motivo:
        m.resumo(f"**Trava da posse ({P.hora(agora)}, Brasília):** a rodada {'segue' if segue else 'NÃO roda, e nada foi coletado nem gravado'}: {motivo}.")
    if ligado("ENSAIAR_TRAVA"):
        ensaiar(m)
        segue = False
    saida = {"segue": "sim" if segue else "nao", "limite": limite(agora, liberada), "liberada": "sim" if liberada else "nao"}
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("".join(f"{k}={v}\n" for k, v in saida.items()))
    m.dizer(", ".join(f"{k}={v}" for k, v in saida.items()))
    return 0


def ensaiar(m):
    """No resumo, o que a trava decidiria em cada hora da virada, com a lista de rodadas e o site de agora. Nunca libera a rodada."""
    class Simulado(type(m)):
        def agora(self):
            return self.hora
    s = Simulado.__new__(Simulado)
    s.__dict__.update(m.__dict__)
    linhas = ["| Hora simulada (Brasília) | Agendada | À mão | Retomada | À mão, com depois_da_posse |", "|---|---|---|---|---|"]
    diz = lambda *a, **k: "roda" if decidir(s, *a, **k)[0] else "não roda"
    for dia, h, minuto in ((4, 20, 0), (5, 8, 0), (5, 13, 29), (5, 13, 30), (5, 16, 59), (5, 17, 0), (5, 18, 0), (5, 23, 0), (6, 6, 2), (6, 23, 59), (7, 0, 0)):
        s.hora = datetime(2027, 1, dia, h, minuto, tzinfo=P.BRASILIA)
        linhas.append(f"| {s.hora:%d/%m %Hh%M} | {diz('schedule')} | {diz('workflow_dispatch')} | {diz('workflow_dispatch', retomada=True)} | "
                      f"{diz('workflow_dispatch', liberar=True)} |")
    m.resumo("### Ensaio da trava da posse: nada rodou\n\n" + "\n".join(linhas))


if __name__ == "__main__":
    sys.exit(comecar(P.Mundo()))
