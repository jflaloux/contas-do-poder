"""Testes da troca de mandatos: o fim da legislatura (as etapas que param e as que seguem). Não coleta nada nem abre a
internet.

    python3 -m coleta.testes_posse
"""
import sys


def _legislatura(caso):
    import coletar
    for etapa in ("camara", "senado", "executivo", "atividade"):
        caso(f"legislatura encerrada: {etapa} fica parada", coletar.parada_pela_legislatura(etapa, encerrada=True))
        caso(f"legislatura em curso: {etapa} roda", not coletar.parada_pela_legislatura(etapa, encerrada=False))
    for etapa in ("municipios", "vereadores", "prefeituras", "governadores", "assembleias", "tce", "judiciario", "indice",
                  "renda", "padronizar", "fotos", "bens", "site", "situacao", "conferir"):
        caso(f"legislatura encerrada: {etapa} segue", not coletar.parada_pela_legislatura(etapa, encerrada=True))
    # coletar.py camara depois do fim: a etapa não roda, e a saída é 0 (sem SystemExit)
    chamadas = []
    antes = (coletar.LEGISLATURA_ENCERRADA, dict(coletar.ETAPAS), sys.argv)
    try:
        coletar.LEGISLATURA_ENCERRADA = True
        for k in ("camara", "judiciario"):
            coletar.ETAPAS[k] = lambda k=k: chamadas.append(k)
        for etapa in ("camara", "judiciario"):
            sys.argv = ["coletar.py", etapa]
            try:
                coletar.main()
                saiu = 0
            except SystemExit as e:
                saiu = e.code
            caso(f"coletar.py {etapa} com a legislatura encerrada sai com 0", saiu in (0, None))
        caso("a Câmara não roda e o Judiciário roda", chamadas == ["judiciario"])
    finally:
        coletar.LEGISLATURA_ENCERRADA, sys.argv = antes[0], antes[2]
        coletar.ETAPAS.clear()
        coletar.ETAPAS.update(antes[1])
    texto = open(coletar.__file__, encoding="utf-8").read()
    caso("coletar.py não sai mais com código 5 no fim da legislatura", "sys.exit(5)" not in texto)


def executar():
    falhas, total = [], 0

    def caso(nome, ok):
        nonlocal total
        total += 1
        if not ok:
            falhas.append(nome)

    _legislatura(caso)
    for f in falhas:
        print(f"FALHOU: {f}")
    print(f"Testes da troca de mandatos: {total - len(falhas)} de {total} certos")
    return not falhas


if __name__ == "__main__":
    sys.exit(0 if executar() else 1)
