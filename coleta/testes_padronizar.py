"""Testes da base unificada quando uma parte falha (coleta/padronizar.py): a parte que não pode ser montada (arquivo bruto
que falta, ou qualquer erro) fica como estava na base anterior, e a rodada segue; a situação marca a parte, e a conferência
(coleta/conferir.py) também não cai sem os brutos ou com a Câmara fora do ar. Em 20/10/2026 a Câmara parou de responder,
camara_cota_site.csv não foi gravado, o padronizar caiu e nada foi salvo.

Roda numa pasta temporária, com um pedaço da base que está no Git (dados/processados/), sem nenhum arquivo bruto (como no
começo da rodada do GitHub). Não abre a internet nem mexe nos arquivos de dados.

    python3 -m coleta.testes_padronizar
"""
import json
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

import pandas as pd

from . import padronizar, util
from .config import PROCESSADOS


def _pedaco(origem, destino, n_dep=15, n_sen=8):
    """Copia um pedaço da base (alguns deputados e senadores e todo o governo federal) para a pasta de teste."""
    destino.mkdir(parents=True)
    pol = json.loads((origem / "politicos.json").read_text(encoding="utf-8"))
    deps = [p for p in pol if p["casa"] == "camara"][:n_dep]
    sens = [p for p in pol if p["casa"] == "senado"][:n_sen]
    pol = deps + sens + [p for p in pol if p["casa"] == "executivo"]
    ids = {p["id"] for p in pol}
    (destino / "politicos.json").write_text(json.dumps(pol, ensure_ascii=False), encoding="utf-8")
    lanc = pd.read_csv(origem / "lancamentos.csv.gz")
    lanc[lanc.id_politico.isin(ids)].to_csv(destino / "lancamentos.csv.gz", index=False)
    eq = pd.read_csv(origem / "equipe.csv")
    eq[eq.id_politico.isin(ids)].to_csv(destino / "equipe.csv", index=False)
    shutil.copy(origem / "metadados.json", destino / "metadados.json")
    return pol


def _soma(pasta, prefixo):
    lanc = pd.read_csv(pasta / "lancamentos.csv.gz")
    return round(float(lanc[lanc.id_politico.str.startswith(prefixo)].valor.sum()), 2)


def _dia(iso):
    return f"{iso[8:10]}/{iso[5:7]}/{iso[:4]}"


def _situacao(proc, tmp):
    """{fonte: linha} da situação das fontes, lendo os metadados da pasta de teste e gravando só nela."""
    from . import situacao
    nomes = ("PROCESSADOS", "SAIDA_MD", "SAIDA_JSON", "SAIDA_SITE", "SAIDA_RODADA")
    salvos = {k: getattr(situacao, k) for k in nomes}
    situacao.PROCESSADOS, situacao.SAIDA_MD, situacao.SAIDA_JSON = proc, tmp / "situacao.md", tmp / "situacao.json"
    situacao.SAIDA_SITE, situacao.SAIDA_RODADA = tmp / "situacao-site.json", tmp / "rodada-resumo.json"
    try:
        situacao.executar()
        return {l["fonte"]: l for l in json.loads((tmp / "situacao.json").read_text(encoding="utf-8"))["fontes"]}
    finally:
        for k, v in salvos.items():
            setattr(situacao, k, v)


def _conferencia(brutos, proc):
    """(alertas, relatório) da conferência com a pasta de teste e sem internet (a Câmara "fora do ar")."""
    from . import conferir
    salvos = {k: getattr(conferir, k) for k in ("BRUTOS", "PROCESSADOS", "baixar")}

    def fora_do_ar(*a, **k):
        raise ConnectionError("www.camara.leg.br não responde (teste)")

    conferir.BRUTOS, conferir.PROCESSADOS, conferir.baixar = brutos, proc, fora_do_ar
    try:
        alertas = conferir.executar()
    except Exception as e:  # noqa: BLE001
        print(f"ERRO a conferência caiu: {e!r}")
        alertas = None
    finally:
        for k, v in salvos.items():
            setattr(conferir, k, v)
    arq = proc / "conferencia.md"
    return alertas, (arq.read_text(encoding="utf-8") if arq.exists() else "")


def executar():
    falhas, total = [], 0

    def caso(nome, obtido, esperado):
        nonlocal total
        total += 1
        ok = obtido == esperado
        print(f"{'ok ' if ok else 'ERRO'} {nome}: {obtido}" + ("" if ok else f" (esperado {esperado})"))
        if not ok:
            falhas.append(nome)

    salvos = {k: getattr(padronizar, k) for k in ("BRUTOS", "PROCESSADOS", "CACHE", "_camara", "_senado")}
    eventos = util._arquivo_eventos, util._eventos
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        proc, brutos = tmp / "dados" / "processados", tmp / "dados" / "brutos"
        brutos.mkdir(parents=True)
        pol = _pedaco(PROCESSADOS, proc)
        meta0 = json.loads((proc / "metadados.json").read_text(encoding="utf-8"))
        # a data dos dados de uma parte: a da última base montada de verdade (se a base de partida já veio de uma rodada com
        # a parte na base anterior, como em 22/10/2026, é a dela, não a data em que o arquivo foi gravado)
        dados0 = lambda parte: ((meta0.get("base_anterior") or {}).get(parte) or {}).get("dados_de") or meta0["gerado_em"]
        antes = {c: _soma(proc, p) for c, p in padronizar.PARTES.items()}
        por_casa = lambda lista: {c: sum(p["casa"] == c for p in lista) for c in padronizar.PARTES}
        padronizar.BRUTOS, padronizar.PROCESSADOS, padronizar.CACHE = brutos, proc, tmp / "dados" / "cache"
        util._arquivo_eventos = lambda lugar: tmp / f"recusas_{lugar}.json"
        util._eventos = None
        try:
            # 1) nenhum arquivo bruto (a coleta das três partes falhou): não cai, e a base fica igual à anterior
            try:
                padronizar.executar()
                caiu = None
            except Exception as e:  # noqa: BLE001
                caiu = repr(e)
            caso("sem nenhum arquivo bruto, o padronizar não cai", caiu, None)
            meta = json.loads((proc / "metadados.json").read_text(encoding="utf-8"))
            caso("as três partes vêm da base anterior", sorted(meta.get("base_anterior", {})), ["camara", "executivo", "senado"])
            caso("o motivo diz o arquivo que falta", "camara_cota_site.csv" in meta["base_anterior"]["camara"]["motivo"], True)
            caso("a data dos dados é a da base anterior", meta["base_anterior"]["camara"]["dados_de"], dados0("camara"))
            caso("mesmas pessoas em cada parte",
                 por_casa(json.loads((proc / "politicos.json").read_text(encoding="utf-8"))), por_casa(pol))
            caso("mesmos valores em cada parte", {c: _soma(proc, p) for c, p in padronizar.PARTES.items()}, antes)
            caso("a pendência dos contracheques da Câmara não muda",
                 [p for p in meta["pendencias"] if "contracheque" in p], [p for p in meta0["pendencias"] if "contracheque" in p])

            # 2) de novo, ainda sem os brutos: a data dos dados continua a da última base montada de verdade
            padronizar.executar()
            meta2 = json.loads((proc / "metadados.json").read_text(encoding="utf-8"))
            caso("duas rodadas seguidas com a base anterior: a data não avança", meta2["base_anterior"]["camara"]["dados_de"],
                 dados0("camara"))

            # 3) a Câmara montada de novo (com um valor a mais) e o resto da base anterior; um erro qualquer (não só arquivo
            # que falta) no Senado também não derruba a base
            def camara_nova():
                p, L, eq = padronizar._base_anterior("camara")
                L[0] = dict(L[0], valor=L[0]["valor"] + 1000)
                eq.assign(id_deputado=eq.id_politico.str[4:].astype(int)).rename(columns={"pessoas": "secretarios"})[
                    ["id_deputado", "ano", "mes", "secretarios", "cne"]].to_csv(brutos / "camara_pessoal.csv", index=False)
                return p, L

            def senado_quebrado():
                raise ValueError("coluna nova no arquivo do Senado")

            padronizar._camara, padronizar._senado = camara_nova, senado_quebrado
            padronizar.executar()
            meta3 = json.loads((proc / "metadados.json").read_text(encoding="utf-8"))
            caso("Câmara nova, Senado e governo da base anterior", sorted(meta3["base_anterior"]), ["executivo", "senado"])
            caso("o erro do Senado vira o motivo", meta3["base_anterior"]["senado"]["motivo"], "ValueError: coluna nova no arquivo do Senado")
            caso("a Câmara entra com o valor novo", round(_soma(proc, "dep-") - antes["camara"], 2), 1000.0)
            caso("o Senado e o governo continuam iguais", (_soma(proc, "sen-"), _soma(proc, "exe-")), (antes["senado"], antes["executivo"]))
            eq = pd.read_csv(proc / "equipe.csv")
            caso("a equipe tem as duas casas", sorted(eq.id_politico.str[:4].unique()), ["dep-", "sen-"])

            # 4) a situação das fontes marca a parte que ficou com a base anterior (com a data dos dados)
            linhas = _situacao(proc, tmp)
            caso("situação: o Senado da base anterior fica 'falhando'", linhas["federal/senado"]["situacao"], "falhando")
            caso("situação: o erro diz a data dos dados", "dados de " + _dia(dados0("senado")) in (linhas["federal/senado"]["erro"] or ""), True)
            caso("situação: a Câmara (montada de novo) não leva o aviso", "base desta rodada" in (linhas["federal/camara"]["erro"] or ""), False)

            # 5) a conferência também não cai sem os arquivos brutos e com a Câmara fora do ar (em 20/10/2026 ela teria caído)
            alertas, relatorio = _conferencia(brutos, proc)
            caso("conferência: roda sem os brutos e com a Câmara fora do ar", alertas is not None, True)
            caso("conferência: diz o que não foi conferido", "não conferido" in relatorio and "não abriram" in relatorio, True)
            # (o número de alertas não diz nada aqui: a base de teste é um pedaço, e a sanidade cobra 480 deputados)
            caso("conferência: vai até o fim (sanidade e total)", "## 7. Sanidade" in relatorio and "**Total de alertas:" in relatorio, True)

            # 6) brutos de leituras diferentes (24/12/2026: no Mac, a Câmara de 30/09 e de 11/12 e o governo federal de 29/09):
            # a parte fica como na base anterior, com o motivo, em vez de misturar uma leitura nova com arquivos velhos
            import os
            import time as time_mod
            agora = time_mod.time()

            def brutos_da_camara(horas_atras, excecoes=None):
                for n in (*padronizar.BRUTOS_CAMARA, "camara_remuneracao_detalhe.csv"):
                    a = brutos / n
                    a.write_text("x\n", encoding="utf-8")
                    t = agora - (excecoes or {}).get(n, horas_atras) * 3600
                    os.utime(a, (t, t))

            chamada = []

            def camara_que_nao_devia_rodar():
                chamada.append(1)
                return camara_nova()

            padronizar._camara = camara_que_nao_devia_rodar
            meta_antes = json.loads((proc / "metadados.json").read_text(encoding="utf-8"))
            brutos_da_camara(1, {"camara_verba_gabinete.csv": 24 * 85, "camara_pessoal.csv": 24 * 85})
            padronizar.executar()
            meta6 = json.loads((proc / "metadados.json").read_text(encoding="utf-8"))
            caso("brutos de leituras diferentes: a Câmara não é montada com eles", chamada, [])
            caso("brutos de leituras diferentes: a Câmara fica como na base anterior, com o motivo",
                 (meta6["base_anterior"].get("camara") or {}).get("motivo", "").startswith(
                     "BrutosDeOutraLeitura: os arquivos brutos não são da mesma leitura"), True)
            caso("brutos de leituras diferentes: a data dos dados é a da base anterior",
                 meta6["base_anterior"]["camara"]["dados_de"], meta_antes["gerado_em"])

            def confere(horas_atras, base_de, excecoes=None):
                brutos_da_camara(horas_atras, excecoes)
                try:
                    padronizar.conferir_leitura("camara", padronizar.BRUTOS_CAMARA, base_de)
                    return "aceita"
                except Exception as e:  # noqa: BLE001
                    return f"{type(e).__name__}: {str(e)[:40]}"

            iso = lambda horas_atras: datetime.fromtimestamp(agora - horas_atras * 3600).isoformat(timespec="seconds")
            caso("leitura: todos de agora, base de ontem: aceita", confere(1, iso(24)), "aceita")
            caso("leitura: a lista de deputados de 30 h antes (1 dia no cache): aceita",
                 confere(1, iso(48), {"camara_deputados.json": 30}), "aceita")
            caso("leitura: um arquivo de 40 h antes: recusa", confere(1, iso(48), {"camara_cota.csv": 40}).startswith(
                 "BrutosDeOutraLeitura: os arquivos brutos não são"), True)
            caso("leitura: o detalhe (opcional) velho também conta", confere(1, iso(48), {"camara_remuneracao_detalhe.csv": 24 * 90}).startswith(
                 "BrutosDeOutraLeitura: os arquivos brutos não são"), True)
            caso("leitura: todos de 3 dias antes da base: recusa (a coleta não rodou)", confere(24 * 4, iso(24)).startswith(
                 "BrutosDeOutraLeitura: os arquivos brutos são de"), True)
            caso("leitura: 20 h antes da base (a hora da base do GitHub vem em UTC): aceita", confere(22, iso(2)), "aceita")
            caso("leitura: sem a data da base, só a mesma leitura", confere(24 * 30, None), "aceita")
            for n in (*padronizar.BRUTOS_CAMARA, "camara_remuneracao_detalhe.csv"):
                (brutos / n).unlink()

            # 7) trava da cota: os reembolsos somados com o sinal trocado (como a leitura antiga somou os arquivos de 29/12/2026).
            # A Câmara de verdade (_camara) não monta: fica a base anterior, com o motivo, e a página de atualização diz a data
            padronizar._camara = salvos["_camara"]
            for n in padronizar.BRUTOS_CAMARA:
                (brutos / n).write_text("x\n", encoding="utf-8")
            pd.DataFrame([(d, 2025, m, "COMBUSTÍVEIS", -40000.0) for d in range(1, 31) for m in range(1, 13)],
                         columns=["id_deputado", "ano", "mes", "tipo", "valor"]).to_csv(brutos / "camara_cota.csv", index=False)
            pd.DataFrame([(d, 2025, m, 40000.0) for d in range(1, 31) for m in range(1, 13)],
                         columns=["id_deputado", "ano", "mes", "total_site"]).to_csv(brutos / "camara_cota_site.csv", index=False)
            dep_antes = _soma(proc, "dep-")
            lanc_antes = pd.read_csv(proc / "lancamentos.csv.gz")
            padronizar.executar()
            meta7 = json.loads((proc / "metadados.json").read_text(encoding="utf-8"))
            ba7 = meta7["base_anterior"].get("camara") or {}
            caso("trava da cota: a Câmara fica como na base anterior, com o motivo",
                 ba7.get("motivo", "").startswith("CotaForaDoOficial: a soma da cota não bate com o oficial (2025: "), True)
            caso("trava da cota: a Câmara continua com os valores da base anterior", _soma(proc, "dep-"), dep_antes)
            from . import conferir
            comparadas = {c: igual for c, igual, _ in conferir.partes_seguradas(
                meta7["base_anterior"], pd.read_csv(proc / "lancamentos.csv.gz"), lanc_antes)} \
                if hasattr(conferir, "partes_seguradas") else {}
            caso("trava da cota: as partes seguradas ficam iguais à base de antes, linha por linha (a conferência não dá alarme falso)",
                 comparadas, {c: True for c in meta7["base_anterior"]})
            erro7 = _situacao(proc, tmp)["federal/camara"]["erro"] or ""
            caso("trava da cota: a página de atualização diz que a Câmara ficou com os dados anteriores",
                 f"ficou com os dados de {_dia(ba7.get('dados_de') or '????-??-??')}" in erro7 and "cota não bate" in erro7, True)
            for n in padronizar.BRUTOS_CAMARA:
                (brutos / n).unlink()
        finally:
            for k, v in salvos.items():
                setattr(padronizar, k, v)
            util._arquivo_eventos, util._eventos = eventos
            util._eventos = None
    print(f"{total - len(falhas)} de {total} casos certos")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(executar())
