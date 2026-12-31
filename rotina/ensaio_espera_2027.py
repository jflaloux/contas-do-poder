"""TEMPORÁRIO: sai do projeto em 08/01/2027, com a tarefa da posse (README, "A virada de 06/01/2027").

O ensaio da espera longa da tarefa da posse (.github/workflows/posse-2027-espera.yml): os dois jobs, com a espera mais longa que o dia
pode ter, a partir de agora. Em 05/01, quem chega na abertura da janela, às 18h15, espera 5h35 no primeiro job, até 23h50 (às 21h, a
hora recomendada para o botão, são 2h50); o segundo começa, espera até 0h05 e publica. Aqui, no lugar de publicar, ele faz o ensaio de
sempre (posse_2027.py ensaiar). Nenhum trecho daqui faz commit nem push, e o workflow só tem chave de leitura.

Uso (só pelo workflow):
  primeiro   espera MINUTOS (335) e escreve em GITHUB_OUTPUT acabou, a hora do fim em segundos
  segundo    espera até 15 min depois de ACABOU, faz o ensaio e põe no resumo quanto cada job esperou para começar

Testes: python3 rotina/testes_virada_2027.py"""
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import posse_2027 as P  # noqa: E402

ENTRE_JOBS = P.PUBLICA - P.TROCA_DE_JOB  # 15 min, de 23h50 a 0h05
A_MAIS_LONGA = int((P.TROCA_DE_JOB - P.ABRE).total_seconds() // 60)  # 335 min, das 18h15 às 23h50
JOBS = f"https://api.github.com/repos/{P.REPO}/actions/runs/%s/jobs"


def primeiro(m):
    minutos = int(os.environ.get("MINUTOS") or A_MAIS_LONGA)
    if not 0 <= minutos <= A_MAIS_LONGA:  # o job tem 350 min, como o da tarefa
        raise P.Falha(f"{minutos} minutos: a espera do dia vai de 0 a {A_MAIS_LONGA}.")
    comeco = m.agora()
    P.esperar_ate(m, comeco + timedelta(minutes=minutos), "ensaio da espera longa")
    fim = m.agora()
    m.resumo(f"Primeiro job: esperou de {P.hora(comeco)} a {P.hora(fim)} (Brasília), {(fim - comeco).total_seconds() / 60:.0f} min, sem cair.")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"acabou={int(fim.timestamp())}\n")


def segundo(m):
    chegou = m.agora()
    acabou = datetime.fromtimestamp(int(os.environ["ACABOU"]), P.BRASILIA)
    m.resumo(f"Segundo job: chegou a este passo {(chegou - acabou).total_seconds():.0f} s depois do fim da espera do primeiro. No dia, a folga é de "
             f"{ENTRE_JOBS.total_seconds() / 60:.0f} min.")
    P.esperar_ate(m, acabou + ENTRE_JOBS, "no dia, a hora de publicar")
    m.ensaio = True
    P.ensaiar(m)
    m.resumo(tempos(m))


def tempos(m):
    """Quanto cada job esperou por um servidor, pela lista de jobs desta execução (pública)."""
    ler = lambda q: datetime.fromisoformat(q.replace("Z", "+00:00"))
    codigo, texto = m.baixar(JOBS % os.environ.get("GITHUB_RUN_ID"), {"Accept": "application/vnd.github+json"})
    linhas = [f"| {j['name']} | {ler(j['created_at']).astimezone(P.BRASILIA):%Hh%M:%S} | {ler(j['started_at']).astimezone(P.BRASILIA):%Hh%M:%S} | "
              f"{(ler(j['started_at']) - ler(j['created_at'])).total_seconds():.0f} s |"
              for j in (json.loads(texto).get("jobs", []) if codigo == 200 else []) if j.get("created_at") and j.get("started_at")]
    if not linhas:
        return f"A lista dos jobs não abriu daqui (HTTP {codigo}): os tempos estão na página da execução."
    return "| Job | Criado | Começou | Esperou |\n|---|---|---|---|\n" + "\n".join(linhas)


def principal(args, m=None):
    m = m or P.Mundo()
    passo = {"primeiro": primeiro, "segundo": segundo}.get(args[0] if len(args) == 1 else None)
    if not passo:
        print(__doc__)
        return 2
    try:
        passo(m)
    except (P.Falha, ValueError, KeyError) as e:
        m.resumo(f"FALHOU: {type(e).__name__}: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
