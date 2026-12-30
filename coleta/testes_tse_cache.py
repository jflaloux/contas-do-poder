"""Testes do cache dos arquivos do TSE: só as colunas usadas pelos robôs são gravadas (util.COLUNAS_TSE), a cópia antiga é
acertada no lugar, com a mesma data e sem novo download, e o resto de util.arquivo_eleitoral (prazo da cópia, espera depois
de um 403, resposta que não é zip) fica igual; e o arquivo novo que não se lê vai para a situação, com a data da cópia que
ficou, sem alerta na conferência. Arquivos inventados, numa pasta temporária; não abre a internet.

    python3 -m coleta.testes_tse_cache
"""
import csv
import io
import os
import re
import sys
import tempfile
import time
import zipfile
from datetime import datetime
from pathlib import Path
from unittest import mock

import requests

from . import conferir, situacao, util

CAB = ["DT_ELEICAO", "NR_TURNO", "CD_ELEICAO", "SG_UF", "SG_UE", "NM_UE", "CD_CARGO", "SQ_CANDIDATO", "NM_CANDIDATO",
       "NM_URNA_CANDIDATO", "NR_CPF_CANDIDATO", "DS_EMAIL", "DS_SITUACAO_CANDIDATURA", "SG_PARTIDO", "NR_TITULO_ELEITORAL_CANDIDATO",
       "DS_GENERO", "DS_SIT_TOT_TURNO"]
FORA = ["NUMERO-A-NAO-GUARDAR-1", "NUMERO-A-NAO-GUARDAR-2", "ENDERECO-A-NAO-GUARDAR"]
LINHAS = [["06/10/2024", "1", "619", "PI", "12190", "TERESINA", "13", "1001", 'ANA "NINA" DA SILVA; NETA', "ANA DA SAÚDE", FORA[0], FORA[2],
           "APTO", "PT", FORA[1], "FEMININO", "ELEITO POR QP"],
          ["06/10/2024", "1", "619", "PI", "12190", "TERESINA", "13", "1002", "JOÃO PEDRO SOUSA", "JOÃO", FORA[0], "#NULO", "APTO", "PL",
           FORA[1], "MASCULINO", "SUPLENTE"]]
CAB_BENS = ["CD_ELEICAO", "SG_UF", "SQ_CANDIDATO", "CD_TIPO_BEM_CANDIDATO", "DS_TIPO_BEM_CANDIDATO", "DS_BEM_CANDIDATO", "VR_BEM_CANDIDATO"]
BENS = [["619", "PI", "1001", "11", "Apartamento", FORA[0], "100000,00"], ["619", "PI", "1001", "21", "Automóvel", FORA[2], "5000,50"]]
URL = "https://cdn.tse.jus.br/x/consulta_cand_2024.zip"


def _csv(cab, linhas):
    return ("\n".join(";".join('"' + c.replace('"', '""') + '"' for c in l) for l in [cab] + linhas) + "\n").encode("latin1")


def _zip(caminho, dias=0, cab=CAB, linhas=LINHAS, prefixo="consulta_cand_2024"):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(caminho, "w", zipfile.ZIP_DEFLATED) as z:
        for uf in ("PI", "BRASIL"):
            z.writestr(f"{prefixo}_{uf}.csv", _csv(cab, linhas))
        z.writestr("leiame.pdf", b"%PDF-1.4 leiame")
    quando = time.time() - dias * 86400
    os.utime(caminho, (quando, quando))
    return caminho.read_bytes()


def _tudo(caminho):
    with zipfile.ZipFile(caminho) as z:
        return b"\n".join(z.read(n) for n in z.namelist())


def _lido(origem, nome, colunas):
    with zipfile.ZipFile(origem) as z, z.open(nome) as f:
        return [{c: l[c] for c in colunas if c in l} for l in csv.DictReader(io.TextIOWrapper(f, encoding="latin1"), delimiter=";")]


def executar():
    falhas, total = [], 0

    def caso(nome, certo):
        nonlocal total
        total += 1
        print(("ok   " if certo else "ERRO ") + nome)
        if not certo:
            falhas.append(nome)

    guardadas = getattr(util, "COLUNAS_TSE", {})
    cand, bens = set(guardadas.get("consulta_cand", ())), set(guardadas.get("bem_candidato", ()))

    # 1. as colunas que ficam são as que o código lê
    pasta = Path(__file__).parent
    citadas = set()
    for arq in pasta.rglob("*.py"):
        t = arq.read_text(encoding="utf-8")
        if arq.name.startswith("testes_") or arq.name == "util.py" or not re.search(r"consulta_cand|bem_candidato", t):
            continue
        citadas |= set(re.findall(r"""["']((?:CD|DS|NM|SG|SQ|DT|NR|VR|ST|TP)_[A-Z0-9_]+)["']""", t))
    caso("toda coluna lida pelos robôs fica no cache, e nenhuma a mais", bool(citadas) and citadas == cand | bens)
    caso("nenhum robô lê número de documento, contato, nascimento ou a descrição de um bem",
         not [c for c in citadas | cand | bens if re.search(r"CPF|TITULO|EMAIL|NASC|DS_BEM", c)] and bool(cand))

    pedidos, logs = [], []

    def resposta(codigo, conteudo=b""):
        def pedir(url, **kw):
            pedidos.append(url)
            r = requests.Response()
            r.status_code, r.url, r._content = codigo, url, conteudo
            if codigo >= 400:
                raise requests.HTTPError(f"{codigo} for url: {url}", response=r)
            return r
        return pedir

    def limpo(caminho):
        b = _tudo(caminho)
        return not any(x.encode() in b for x in FORA)

    def eventos():
        return util.ler_recusas()

    def novo_processo():
        util._eventos = None
        for n in ("_falhou_nesta_execucao", "_recusados_403", "_colunas_conferidas", "_zips_avisados"):
            getattr(util, n, set()).clear()
        logs.clear()
        pedidos.clear()

    with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "77", "GITHUB_RUN_ATTEMPT": "1"}), \
            mock.patch.object(util, "_arquivo_403", lambda: Path(tmp) / "recusas_403.json"), \
            mock.patch.object(util, "_arquivo_eventos", lambda lugar: Path(tmp) / f"recusas_{lugar}.json"), mock.patch.object(util, "_eventos", None), \
            mock.patch.object(util, "log", lambda *a: logs.append(" ".join(map(str, a)))):
        tmp = Path(tmp)
        bruto = _zip(tmp / "fonte" / "consulta_cand_2024.zip")
        arq = tmp / "cache" / "municipios" / "consulta_cand_2024.zip"

        # 2. download: as outras colunas não chegam ao disco
        gravados = []
        escreve = Path.write_bytes
        with mock.patch.object(util, "baixar", resposta(200, bruto)), \
                mock.patch.object(Path, "write_bytes", lambda s, b: (gravados.append(b), escreve(s, b))[1]):
            util.arquivo_eleitoral(URL, arq, 60, "Teste")
        caso("download: o arquivo gravado não tem as colunas que ninguém usa", limpo(arq) and bruto not in gravados)
        caso("download: as colunas usadas são lidas iguais, com aspas, ponto e vírgula e acento",
             all(_lido(arq, f"consulta_cand_2024_{u}.csv", cand) == _lido(io.BytesIO(bruto), f"consulta_cand_2024_{u}.csv", cand) for u in ("PI", "BRASIL"))
             and len(_lido(arq, "consulta_cand_2024_PI.csv", cand)) == 2)
        with zipfile.ZipFile(arq) as z:
            caso("download: os mesmos arquivos dentro do zip, inteiros", z.testzip() is None
                 and z.namelist() == ["consulta_cand_2024_PI.csv", "consulta_cand_2024_BRASIL.csv", "leiame.pdf"])

        # 3. cópia antiga, com todas as colunas: acertada no lugar, sem pedido e com a data do download
        for rotulo, dias_copia, prazo in (("no prazo", 10, 60), ("sem prazo", 500, None)):
            novo_processo()
            _zip(arq, dias_copia)
            data = arq.stat().st_mtime_ns
            with mock.patch.object(util, "baixar", resposta(403)):
                util.arquivo_eleitoral(URL, arq, prazo, "Teste")
            caso(f"cópia antiga ({rotulo}): só as colunas usadas, a mesma data e nenhum pedido",
                 limpo(arq) and arq.stat().st_mtime_ns == data and not pedidos and util.zip_inteiro(arq))
        depois = arq.read_bytes()
        novo_processo()
        util.arquivo_eleitoral(URL, arq, None, "Teste")
        caso("cópia já acertada: não é gravada de novo", arq.read_bytes() == depois and not logs)

        # 4. cópia antiga e fora do prazo: o pedido e a espera de 30 dias depois do 403 continuam
        novo_processo()
        _zip(arq, 70)
        data = arq.stat().st_mtime_ns
        with mock.patch.object(util, "baixar", resposta(403)):
            util.arquivo_eleitoral(URL, arq, 60, "Teste")
            um = list(pedidos)
            with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": "78"}):
                novo_processo()
                util.arquivo_eleitoral(URL, arq, 60, "Teste")
                espera = not pedidos and any("o pedido espera 30 dias" in l for l in logs)
        caso("fora do prazo + 403: um pedido, fica a cópia acertada com a data dela, e a rodada seguinte espera",
             um == [URL] and espera and limpo(arq) and arq.stat().st_mtime_ns == data)
        (tmp / "recusas_403.json").unlink()
        novo_processo()
        with mock.patch.object(util, "baixar", resposta(200, bruto)):
            util.arquivo_eleitoral(URL, arq, 60, "Teste")
        caso("fora do prazo + resposta certa: fica o novo, com a data de hoje",
             pedidos == [URL] and time.time() - arq.stat().st_mtime < 600 and limpo(arq))

        # 5. formato que mudou por inteiro: não vira um arquivo sem candidatos
        antes = arq.read_bytes()
        os.utime(arq, (time.time() - 70 * 86400,) * 2)
        _zip(tmp / "outro" / "x.zip", cab=["A", "B"], linhas=[["1", "2"]])
        novo_processo()
        with mock.patch.object(util, "baixar", resposta(200, (tmp / "outro" / "x.zip").read_bytes())):
            util.arquivo_eleitoral(URL, arq, 60, "Teste")
        caso("cabeçalho sem nenhuma coluna conhecida: fica a cópia, com aviso",
             arq.read_bytes() == antes and any("mudou de formato" in l for l in logs) and not list(arq.parent.glob(".novo.*")))
        dia = f"{datetime.fromtimestamp(arq.stat().st_mtime):%d/%m/%Y}"
        ev = eventos().get(str(arq), {})
        caso("cabeçalho sem nenhuma coluna conhecida: a falha vai para a situação, com a data da cópia que ficou",
             (ev.get("estado"), ev.get("tipo"), ev.get("fonte")) == ("recusado", "leitura", "federal/tse") and f"fica a cópia de {dia}" in ev.get("texto", "")
             and "nenhuma das colunas" in ev["texto"])
        por_fonte, sem_fonte = situacao.recusas_ativas()
        nome = situacao._nomes_e_links().get("federal/tse") or ("", None, "")
        caso("a falha aparece só na linha do TSE, com nome e link, e não na das capitais, dos municípios ou dos tribunais",
             list(por_fonte) == ["federal/tse"] and not sem_fonte and "Tribunal Superior Eleitoral" in nome[0] and nome[2].startswith("https://"))
        # a conferência lê as recusas só por partes_recusadas (as de um lugar segurado); com 40 falhas destas, o total é o mesmo
        with mock.patch.object(util, "ler_recusas", lambda: {f"{arq}{i}": ev for i in range(40)}):
            partes = conferir.partes_recusadas()
            com = conferir.checagens_segurados()
        caso("a falha não conta alerta na conferência", bool(ev) and partes == [] and com == conferir.checagens_segurados([]))
        # o 403 da rodada seguinte não apaga a falha, e não é anotado como formato mudado; o download certo apaga
        novo_processo()
        with mock.patch.object(util, "baixar", resposta(403)):
            util.arquivo_eleitoral(URL, arq, 60, "Teste")
        ainda = eventos().get(str(arq), {})
        (tmp / "recusas_403.json").unlink()
        novo_processo()
        with mock.patch.object(util, "baixar", resposta(200, bruto)):
            util.arquivo_eleitoral(URL, arq, 60, "Teste")
        caso("a falha continua depois de um 403 e sai quando um download dá certo", ainda.get("texto") == ev.get("texto") and ainda.get("estado") == "recusado"
             and eventos().get(str(arq), {}).get("estado") == "aceito" and situacao.recusas_ativas() == ({}, []))
        # com defeito no meio (o zip abre, mas um arquivo dentro dele não), com e sem cópia
        with zipfile.ZipFile(io.BytesIO(bruto)) as z:
            i = z.getinfo("consulta_cand_2024_BRASIL.csv")
            m = i.header_offset + 30 + len(i.filename) + i.compress_size // 2
        torto = bruto[:m] + bytes(b ^ 255 for b in bruto[m:m + 8]) + bruto[m + 8:]
        os.utime(arq, (time.time() - 70 * 86400,) * 2)
        antes, dia = arq.read_bytes(), f"{datetime.fromtimestamp(arq.stat().st_mtime):%d/%m/%Y}"
        novo_processo()
        with mock.patch.object(util, "baixar", resposta(200, torto)):
            util.arquivo_eleitoral(URL, arq, 60, "Teste")
        ev = eventos().get(str(arq), {})
        caso("arquivo novo com defeito no meio: fica a cópia, e a falha vai para a situação com a data dela",
             arq.read_bytes() == antes and ev.get("estado") == "recusado" and ev.get("tipo") == "leitura" and f"fica a cópia de {dia}" in ev["texto"])
        sem_copia = tmp / "cache" / "outra" / "consulta_cand_2024.zip"
        novo_processo()
        with mock.patch.object(util, "baixar", resposta(200, torto)):
            try:
                util.arquivo_eleitoral(URL, sem_copia, 60, "Teste")
                erro = False
            except util.ArquivoIndisponivel:
                erro = True
        caso("com defeito no meio e sem cópia: ArquivoIndisponivel, como antes, e a falha diz que não há cópia",
             erro and not sem_copia.exists() and "sem cópia no cache" in eventos().get(str(sem_copia), {}).get("texto", ""))
        # 403, site fora do ar e resposta que não é zip ficam só no log, como antes
        (tmp / "recusas_exterior.json").unlink(missing_ok=True)
        (tmp / "recusas_brasil.json").unlink(missing_ok=True)
        for codigo, corpo in ((403, b""), (503, b""), (200, b"<html>")):
            novo_processo()
            with mock.patch.object(util, "baixar", resposta(codigo, corpo)):
                util.arquivo_eleitoral(URL, arq, 60, "Teste")
            (tmp / "recusas_403.json").unlink(missing_ok=True)
        novo_processo()
        with mock.patch.object(util, "baixar", resposta(200, bruto)), \
                mock.patch.object(util, "so_colunas_usadas", mock.Mock(side_effect=OSError(28, "disco cheio", "/pasta/local"))):
            util.arquivo_eleitoral(URL, arq, 60, "Teste")
        caso("403, site fora do ar, resposta que não é zip e disco cheio: só no log, sem falha de leitura", eventos() == {} and arq.read_bytes() == antes)
        # uma coluna que mudou de nome: as outras ficam, e quem lê acusa a que falta (KeyError), como antes
        cab = ["DS_SITUACAO_NOVA" if c == "DS_SIT_TOT_TURNO" else c for c in CAB]
        novo_processo()
        with mock.patch.object(util, "baixar", resposta(200, _zip(tmp / "outro" / "y.zip", cab=cab))):
            util.arquivo_eleitoral(URL, arq, 60, "Teste")
        caso("uma coluna com outro nome: o arquivo entra sem ela, e a leitura acusa a falta",
             "DS_SIT_TOT_TURNO" not in _lido(arq, "consulta_cand_2024_PI.csv", CAB)[0] and "SQ_CANDIDATO" in _lido(arq, "consulta_cand_2024_PI.csv", CAB)[0])

        # 6. cópia que não se lê inteira, e parada no meio: nada se perde
        inteiro = _zip(arq, 5)
        with zipfile.ZipFile(io.BytesIO(inteiro)) as z:
            i = z.getinfo("consulta_cand_2024_BRASIL.csv")
            meio = i.header_offset + 30 + len(i.filename) + i.compress_size // 2
        arq.write_bytes(inteiro[:meio] + bytes(b ^ 255 for b in inteiro[meio:meio + 8]) + inteiro[meio + 8:])
        estragado = arq.read_bytes()
        novo_processo()
        util.arquivo_eleitoral(URL, arq, None, "Teste")
        caso("cópia estragada no meio: fica como estava, com aviso, e zip_inteiro continua a acusar",
             arq.read_bytes() == estragado and not util.zip_inteiro(arq) and any("fica como está" in l for l in logs) and not list(arq.parent.glob(".novo.*")))
        inteiro = _zip(arq, 5)
        novo_processo()

        def para(*_a, **_k):
            raise util.TempoEsgotado()
        with mock.patch.object(csv, "writer", para):
            try:
                util.arquivo_eleitoral(URL, arq, None, "Teste")
                parou = False
            except util.TempoEsgotado:
                parou = True
        caso("fim do tempo no meio: a cópia fica como estava, sem resto na pasta", parou and arq.read_bytes() == inteiro and not list(arq.parent.glob(".novo.*")))

        # 7. a pasta inteira (coletar.py, no começo de cada etapa): também os bens, e só os arquivos do TSE
        outro = tmp / "cache" / "bens" / "bem_candidato_2024.zip"
        origem = _zip(outro, 3, CAB_BENS, BENS, "bem_candidato_2024")
        alheio = tmp / "cache" / "bens" / "planilhas.zip"
        _zip(alheio, 3)
        b_alheio = alheio.read_bytes()
        novo_processo()
        mudou = getattr(util, "acertar_cache_tse", lambda p: [])(tmp / "cache")
        caso("pasta inteira: candidatos e bens ficam só com as colunas usadas; outro zip não muda",
             sorted(p.name for p in mudou) == ["bem_candidato_2024.zip", "consulta_cand_2024.zip"] and limpo(outro) and limpo(arq) and alheio.read_bytes() == b_alheio)
        caso("bens: as colunas usadas são lidas iguais", _lido(outro, "bem_candidato_2024_PI.csv", bens) == _lido(io.BytesIO(origem), "bem_candidato_2024_PI.csv", bens)
             and len(_lido(outro, "bem_candidato_2024_PI.csv", bens)) == 2)
        # 8. só pelo nome exato, <tipo>_<ano>.zip
        nomes = ["consulta_cand_complementar_2024.zip", "consulta_cand_2024_BRASIL.zip", "consulta_cand_.zip", "xconsulta_cand_2024.zip", "consulta_cand_2024.zip.zip",
                 "bem_candidato_retificadora_2024.zip", "consulta_cand_24.zip"]
        dela = tmp / "exato" / "bens"
        cheios = {n: _zip(dela / n) for n in nomes + ["consulta_cand_2018.zip", "bem_candidato_2026.zip"]}
        novo_processo()
        mudou = getattr(util, "acertar_cache_tse", lambda p: [])(tmp / "exato")
        caso("só consulta_cand_AAAA.zip e bem_candidato_AAAA.zip são acertados; nome parecido fica inteiro",
             sorted(p.name for p in mudou) == ["bem_candidato_2026.zip", "consulta_cand_2018.zip"] and all((dela / n).read_bytes() == cheios[n] for n in nomes))
        novo_processo()
        with mock.patch.object(util, "baixar", resposta(200, bruto)):
            util.arquivo_eleitoral(URL, dela / "consulta_cand_complementar_2025.zip", None, "Teste")
        caso("download com nome parecido: gravado como veio", (dela / "consulta_cand_complementar_2025.zip").read_bytes() == bruto)
    main = (pasta.parent / "coletar.py").read_text(encoding="utf-8")
    caso("coletar.py acerta a pasta antes de qualquer etapa", 0 < main.find("acertar_cache_tse()") < main.find('if args.etapa in ("brasil", "montar")'))

    print(f"{total - len(falhas)}/{total} casos certos" + (f"; falharam: {falhas}" if falhas else ""))
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(executar())
