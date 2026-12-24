"""Robô do Poder Executivo federal: presidente, vice-presidente e ministros de Estado.

Fonte: Portal da Transparência do Governo Federal (CGU), arquivos de download.
- Servidores, mensal (~80 MB): BASE/servidores/AAAAMM_Servidores_SIAPE
    Cadastro.csv: quem ocupa cada cargo no mês; Remuneracao.csv: quanto recebeu.
- Honorários (jetons), mensal: BASE/servidores/AAAAMM_Honorarios_Jetons
    o que cada um recebeu por participar de conselhos (estatais, Sistema S...).
- Viagens a serviço, anual (~150 MB): BASE/viagens/AAAA
    Viagem.csv: diárias, passagens e outros gastos de cada viagem.

Os arquivos são grandes, mas só interessam ~40 pessoas. Guardamos só as linhas delas em
dados/portal_transparencia/ (poucos KB por mês). Essa pasta vai para o Git: assim o robô semanal só
baixa os meses novos, sem pedir ao Portal os 40 meses de novo. O arquivo baixado é descartado.
O Portal publica os salários com uns 2 meses de atraso; mês ainda não publicado é pulado.
O período não é o da legislatura: o mandato do Presidente troca em 05/01/2027, e a coleta segue depois de janeiro, com a
Câmara e o Senado parados ou não (config.meses_do_executivo).

Educação com o Portal: no máximo um download a cada 30 s. Se o Portal pedir verificação
humana (bloqueio temporário, resposta 405/429), o robô NÃO tenta contornar: para de baixar e usa o
que já está no cache. Na semana seguinte continua de onde parou.
"""
import csv
import io
import time
import zipfile

import pandas as pd
import requests

from .config import BRUTOS, DADOS, meses_do_executivo
from .util import _sessao, dado_velho, gravar_json, ler_json, log, normalizar_nome, numero_br, salvar_json, verificar_prazo

BASE = "https://portaldatransparencia.gov.br/download-de-dados"
C = DADOS / "portal_transparencia"
INTERVALO = 30  # segundos entre downloads do Portal (com menos que isso ele pede verificação humana)
_ultimo_download = [0.0]
# meses recentes já gravados que uma coleta lê de novo (cada mês do SIAPE tem ~90 MB; os 4 de uma vez pesariam na etapa do
# GitHub, de 15 min, e no Portal, que pede verificação humana quando recebe pedidos demais): o resto fica para a próxima
MAX_RELEITURAS = 2
_releituras = [0]
_falhas_releitura = []  # releituras que não abriram nesta coleta (ficou o gravado): vão para a situação, como aviso


def _releitura_falhou(o_que, e):
    """Numa releitura de mês ou ano já gravado, o erro de rede (depois das tentativas) não derruba a etapa: fica o que estava
    gravado e o aviso vai para a situação da fonte (onde.avisar, sem marcar falha)."""
    from . import onde
    _falhas_releitura.append(f"{o_que} ({type(e).__name__})")
    log(f"  Portal: releitura sem resposta ({o_que}, {type(e).__name__}); fica o que estava gravado")
    onde.avisar("Releitura sem resposta no Portal da Transparência (fica o que estava gravado): " + ", ".join(_falhas_releitura))
CARGOS = {"PRESIDENTE DA REPUBLICA": "presidente", "VICE-PRESIDENTE DA REPUBLICA": "vice",
          "MINISTRO DE ESTADO": "ministro"}
# colunas da remuneração que usamos (nome do Portal, sem acentos, em maiúsculas -> nome curto)
REMUNERACAO = {
    "REMUNERACAO BASICA BRUTA (R$)": "bruta",
    "ABATE-TETO (R$)": "abate_teto",
    "GRATIFICACAO NATALINA (R$)": "natalina",
    "ABATE-TETO DA GRATIFICACAO NATALINA (R$)": "abate_natalina",
    "FERIAS (R$)": "ferias",
    "OUTRAS REMUNERACOES EVENTUAIS (R$)": "eventuais",
    "TOTAL DE VERBAS INDENIZATORIAS (R$)(*)": "indenizatorias",
}


class NaoPublicado(Exception):
    """O Portal ainda não publicou este arquivo."""


class PortalBloqueou(Exception):
    """O Portal pediu verificação humana (bloqueio temporário por excesso de pedidos)."""


def _baixar_zip(caminho, tentativas=3):
    """Baixa um zip do Portal. O endereço redireciona para o arquivo; 403/404 = ainda não publicado."""
    verificar_prazo()
    for i in range(tentativas):
        espera = _ultimo_download[0] + INTERVALO - time.time()
        if espera > 0:
            time.sleep(espera)
        _ultimo_download[0] = time.time()
        try:
            r = _sessao().get(f"{BASE}/{caminho}", timeout=300)
            if r.status_code in (403, 404):
                raise NaoPublicado(caminho)
            if r.status_code in (405, 429) or b"Human Verification" in r.content[:3000]:
                raise PortalBloqueou(caminho)
            r.raise_for_status()
            return zipfile.ZipFile(io.BytesIO(r.content))
        except requests.RequestException:
            if i == tentativas - 1:
                raise
            time.sleep(5 * (i + 1))


def _texto(b):
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("latin1")


def _linhas(z, final, filtro):
    """Cabeçalho e linhas (já separadas em colunas) do CSV que termina em `final`, só as que passam no filtro (bytes)."""
    nome = next(n for n in z.namelist() if n.endswith(final))
    with z.open(nome) as f:
        cab = next(csv.reader([_texto(next(f))], delimiter=";"))
        saida = [next(csv.reader([_texto(l)], delimiter=";")) for l in f if filtro(l)]
    return cab, saida


_bloqueado = [False]


def _avisar_bloqueio():
    if not _bloqueado[0]:
        log("  ATENÇÃO: o Portal da Transparência pediu verificação humana (excesso de pedidos). "
            "Paramos de baixar e usamos o que já está no cache; o resto fica para a próxima vez.")
    _bloqueado[0] = True


# ---------------------------------------------------------------- mês a mês
def _mes(ano, mes):
    """Quem ocupava os cargos no mês, quanto recebeu e os jetons. Guarda em cache."""
    aaaamm = f"{ano}{mes:02d}"
    arq = C / f"{aaaamm}.json"
    recente = (ano * 12 + mes) >= (time.localtime().tm_year * 12 + time.localtime().tm_mon - 4)
    # arquivo do Git: no GitHub, a data é a do checkout (util.dado_velho); os meses antigos não são lidos de novo
    if arq.exists() and (not recente or _bloqueado[0] or not dado_velho(arq, 30) or _releituras[0] >= MAX_RELEITURAS):
        return ler_json(arq)
    if arq.exists():
        _releituras[0] += 1
    if _bloqueado[0]:
        return None
    try:
        z = _baixar_zip(f"servidores/{aaaamm}_Servidores_SIAPE")
    except NaoPublicado:  # 403/404: na releitura de um mês já gravado, fica o que estava
        return ler_json(arq) if arq.exists() else None
    except PortalBloqueou:
        _avisar_bloqueio()
        return ler_json(arq) if arq.exists() else None
    except (requests.RequestException, zipfile.BadZipFile) as e:
        if not arq.exists():
            raise
        _releitura_falhou(f"mês {mes:02d}/{ano}", e)
        return ler_json(arq)
    cab, linhas = _linhas(z, "_Cadastro.csv", lambda l: b"MINISTRO DE ESTADO" in l or b"PRESIDENTE DA REPUBLICA" in l)
    i = {c: k for k, c in enumerate(cab)}
    pessoas = {}
    for r in linhas:
        cargo = CARGOS.get(r[i["DESCRICAO_CARGO"]].strip().upper())
        if not cargo:
            continue
        p = pessoas.setdefault(r[i["Id_SERVIDOR_PORTAL"]], {"nome": r[i["NOME"]].strip(), "cpf": r[i["CPF"]], "cargos": [], "remuneracao": None})
        uorg = r[i["UORG_EXERCICIO"]] if r[i["UORG_EXERCICIO"]] not in ("Inválido", "Sem informação") else r[i["UORG_LOTACAO"]]
        p["cargos"].append({"cargo": cargo, "cod_orgao": r[i["COD_ORG_EXERCICIO"]], "orgao": r[i["ORG_EXERCICIO"]], "uorg": uorg,
                            "nomeacao": r[i.get("DATA_NOMEACAO_CARGOFUNCAO", i["DATA_INGRESSO_CARGOFUNCAO"])] or r[i["DATA_INGRESSO_CARGOFUNCAO"]]})
    ids = {f'"{id_}"'.encode() for id_ in pessoas}
    cab, linhas = _linhas(z, "_Remuneracao.csv", lambda l: (lambda p: len(p) > 2 and p[2] in ids)(l.split(b";", 3)))
    col = {REMUNERACAO[normalizar_nome(c)]: k for k, c in enumerate(cab) if normalizar_nome(c) in REMUNERACAO}
    for r in linhas:
        p = pessoas[r[2]]
        valores = {nome: numero_br(r[k]) or 0.0 for nome, k in col.items()}
        if p["remuneracao"]:  # mais de uma linha: soma
            valores = {k: round(v + p["remuneracao"].get(k, 0.0), 2) for k, v in valores.items()}
        p["remuneracao"] = valores
    del z
    # jetons (arquivo pequeno)
    try:
        zj = _baixar_zip(f"servidores/{aaaamm}_Honorarios_Jetons")
        cab, linhas = _linhas(zj, ".csv", lambda l: (lambda p: len(p) > 2 and p[2] in ids)(l.split(b";", 3)))
        i = {c: k for k, c in enumerate(cab)}
        for r in linhas:
            pessoas[r[i["Id_SERVIDOR_PORTAL"]]].setdefault("jetons", []).append(
                {"empresa": r[i["EMPRESA"]].strip(), "valor": numero_br(r[i["VALOR"]]) or 0.0})
    except NaoPublicado:
        pass
    except PortalBloqueou:
        _avisar_bloqueio()
        return ler_json(arq) if arq.exists() else None  # sem os jetons o mês fica incompleto: tenta de novo na próxima vez
    except (requests.RequestException, zipfile.BadZipFile) as e:
        if not arq.exists():
            raise
        _releitura_falhou(f"jetons de {mes:02d}/{ano}", e)
        return ler_json(arq)
    dados = {"ano": ano, "mes": mes, "pessoas": pessoas}
    if not gravar_json(arq, dados, compacto=False, indent=1, pessoas=("pessoas",)):  # vai para o Git: recusado, fica o anterior
        return ler_json(arq)
    return dados


# ---------------------------------------------------------------- viagens
def _viagens(ano, quem, do_ano=None):
    """Viagens do ano feitas pelas pessoas em `quem` ({(cpf, nome_normalizado): id}). Soma por pessoa e mês de início.
    Arquivo anual de ~150 MB. Lido de novo (util.dado_velho; até 12/2026, parado no GitHub desde 29/09/2026):
    - o ano corrente (e o anterior até março), a cada 6 dias, e quando muda quem é buscado;
    - o ano anterior, depois de março, a cada 30 dias: de 29/09 a 19/12/2026, as viagens de 2025 ganharam 4 viagens e
      R$ 18.260,32 (7 das 565 linhas de pessoa e mês);
    - o ano antes do anterior, até junho, também a cada 30 dias (a correção de 2025 veio de 9 a 12 meses depois do fim do
      ano; assim, um ano fechado é relido por 18 meses depois do fim);
    - ano fechado antes disso: não, a não ser que falte o arquivo ou alguém com mês no cargo naquele ano (do_ano: as chaves
      "cpf|nome") não esteja entre os buscados quando ele foi lido. As de 2024 não mudaram de 29/09 a 19/12/2026.
    Erro de rede numa releitura: fica o que estava gravado, com aviso na situação."""
    arq = C / f"viagens_{ano}.json"
    hoje = time.localtime()
    atual = ano >= hoje.tm_year - (1 if hoje.tm_mon <= 3 else 0)
    mensal = ano == hoje.tm_year - 1 or (ano == hoje.tm_year - 2 and hoje.tm_mon <= 6)
    chave_quem = sorted(f"{c}|{n}" for c, n in quem)
    if arq.exists():
        dados = ler_json(arq)
        if _bloqueado[0]:
            return dados["linhas"]
        if atual or mensal:
            if not dado_velho(arq, 6 if atual else 30) and dados.get("quem") == chave_quem:
                return dados["linhas"]
        elif set(do_ano or ()) <= set(dados.get("quem") or ()):
            return dados["linhas"]
    try:
        if _bloqueado[0]:
            raise PortalBloqueou(ano)
        z = _baixar_zip(f"viagens/{ano}")
    except NaoPublicado:  # na releitura de um ano já gravado, fica o que estava
        return ler_json(arq)["linhas"] if arq.exists() else []
    except PortalBloqueou:
        _avisar_bloqueio()
        return ler_json(arq)["linhas"] if arq.exists() else []
    except (requests.RequestException, zipfile.BadZipFile) as e:
        if not arq.exists():
            raise
        _releitura_falhou(f"viagens de {ano}", e)
        return ler_json(arq)["linhas"]
    nomes = {n.encode("latin1", "ignore") for _, n in quem} | {n.encode() for _, n in quem}
    cab, linhas = _linhas(z, "_Viagem.csv", lambda l: any(n in l.upper() for n in nomes))
    del z
    i = {normalizar_nome(c): k for k, c in enumerate(cab)}
    soma = {}
    for r in linhas:
        id_ = quem.get((r[i["CPF VIAJANTE"]], normalizar_nome(r[i["NOME"]])))
        if not id_ or normalizar_nome(r[i["SITUACAO"]]) != "REALIZADA":
            continue
        d, m, a = r[i["PERIODO - DATA DE INICIO"]].split("/")
        s = soma.setdefault((id_, int(a), int(m)), {"viagens": 0, "diarias": 0.0, "passagens": 0.0, "outros": 0.0, "devolucao": 0.0})
        s["viagens"] += 1
        s["diarias"] += numero_br(r[i["VALOR DIARIAS"]]) or 0.0
        s["passagens"] += numero_br(r[i["VALOR PASSAGENS"]]) or 0.0
        s["outros"] += numero_br(r[i["VALOR OUTROS GASTOS"]]) or 0.0
        s["devolucao"] += numero_br(r[i["VALOR DEVOLUCAO"]]) or 0.0
    saida = [{"id": k[0], "ano": k[1], "mes": k[2], **{c: round(v, 2) if isinstance(v, float) else v for c, v in s.items()}}
             for k, s in sorted(soma.items())]
    if not gravar_json(arq, {"quem": chave_quem, "linhas": saida}, compacto=False, indent=1):  # vai para o Git
        return ler_json(arq)["linhas"]
    return saida


# ---------------------------------------------------------------- principal
def coletar():
    C.mkdir(parents=True, exist_ok=True)
    log("Executivo: presidente, vice e ministros (Portal da Transparência)")
    meses, pessoas = [], {}
    for ano, mes in meses_do_executivo():
        d = _mes(ano, mes)
        if not d:
            log(f"  {mes:02d}/{ano}: ainda não publicado")
            continue
        meses.append(d)
        for id_, p in d["pessoas"].items():
            pessoas.setdefault(id_, {"id": id_, "nome": p["nome"], "cpf": p["cpf"], "meses": []})["meses"].append(ano * 100 + mes)
    if not meses:
        raise RuntimeError("Nenhum mês do Portal da Transparência disponível")
    ultimo = max(d["ano"] * 100 + d["mes"] for d in meses)
    log(f"  {len(meses)} meses, até {ultimo % 100:02d}/{ultimo // 100}; {len(pessoas)} pessoas")

    cargos, rem, jet = [], [], []
    for d in meses:
        for id_, p in d["pessoas"].items():
            for c in p["cargos"]:
                cargos.append({"id_portal": id_, "ano": d["ano"], "mes": d["mes"], **c})
            if p.get("remuneracao"):
                rem.append({"id_portal": id_, "ano": d["ano"], "mes": d["mes"], **p["remuneracao"]})
            for j in p.get("jetons", []):
                jet.append({"id_portal": id_, "ano": d["ano"], "mes": d["mes"], **j})

    quem = {(p["cpf"], normalizar_nome(p["nome"])): id_ for id_, p in pessoas.items()}
    via = []
    for ano in sorted({a for a, _ in meses_do_executivo()}):
        do_ano = {f"{p['cpf']}|{normalizar_nome(p['nome'])}" for p in pessoas.values() if any(m // 100 == ano for m in p["meses"])}
        via += _viagens(ano, quem, do_ano)
    for p in pessoas.values():
        p["em_exercicio"] = ultimo in p["meses"]
        p["ultimo_mes_publicado"] = ultimo

    salvar_json(BRUTOS / "executivo_pessoas.json", sorted(pessoas.values(), key=lambda p: p["nome"]))
    pd.DataFrame(cargos).to_csv(BRUTOS / "executivo_cargos.csv", index=False)
    pd.DataFrame(rem).to_csv(BRUTOS / "executivo_remuneracao.csv", index=False)
    pd.DataFrame(jet, columns=["id_portal", "ano", "mes", "empresa", "valor"]).to_csv(BRUTOS / "executivo_jetons.csv", index=False)
    pd.DataFrame(via, columns=["id", "ano", "mes", "viagens", "diarias", "passagens", "outros", "devolucao"]) \
        .rename(columns={"id": "id_portal"}).to_csv(BRUTOS / "executivo_viagens.csv", index=False)
    log(f"Executivo: {len(rem)} meses de salário, {len(jet)} jetons, {len(via)} meses com viagens")
