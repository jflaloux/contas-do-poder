"""Câmara Municipal de Porto Velho: vereador por vereador, pelo robô comum do portal portaltp (ver portaltp.py).

Fontes: o Portal da Transparência da Câmara (https://cmportovelho-ro.portaltp.com.br/), "Dados Abertos > Servidores"
(folha mensal em JSON, com as parcelas de cada um) e "Liquidações" (a verba indenizatória: as liquidações do elemento
3.3.90.93.01 a cada vereador), e o SAPL da Câmara (https://sapl.portovelho.ro.leg.br/, mandatos, nome parlamentar e foto).
A equipe de cada vereador: a lotação "GAB. <nome>" na folha (o vereador está lotado no próprio gabinete).

Plano de queda (escrito em 08/10/2026, também em dados/referencia/plano-de-queda.json): portal fora do ar ou com outro
formato: o robô mantém o que já gravou (gravação segura) e o site fica até o último mês lido (a verba, até o último mês
liquidado: verba_ate); SAPL fora do ar: ficam os mandatos gravados e o "no cargo" sai da folha; sem reserva no Tribunal de
Contas; passou de 1 hora, congelar.
"""
from ..config import DADOS
from ..util import normalizar_nome
from . import portaltp

COD = 1100205
PORTAL = "https://cmportovelho-ro.portaltp.com.br"
SAPL = "https://sapl.portovelho.ro.leg.br"
PASTA = DADOS / "municipios" / "porto_velho"
VAGAS = 23


def _gabinete(x):
    """O gabinete de um servidor: a lotação "GAB. <nome do vereador>" (as comissões e os setores não são gabinete)."""
    local = " ".join(str(x.get("local") or "").split())
    return local if normalizar_nome(local).startswith("GAB") else None


CFG = {
    "cod": COD, "n": "Porto Velho", "uf": "RO", "vagas": VAGAS, "inicio": 202501, "pasta": PASTA, "cache": "cmpvh",
    "portal": PORTAL, "sapl": SAPL, "pagina": f"{SAPL}/parlamentar/", "gabinete": _gabinete, "verba_liquidacoes": True,
    "verba_tipo": "Verba indenizatória (liquidação do mês)",
    "site": {
        "cod": COD, "n": "Porto Velho", "uf": "RO", "casa": "Câmara Municipal de Porto Velho", "vagas": VAGAS, "inicio": 202501,
        "subsidio": [[202501, 20864.78]],
        "salario_nota": ("Valor do mês na folha da Câmara, parcela por parcela: o salário base (o subsídio, R$ 20.864,78), "
                         "vantagens pessoais, outras remunerações, indenizações, férias e 13º (o valor da folha). Sem os descontos."),
        "verba_nome": "Verba indenizatória", "verba_mes": {},
        "verba_regra": "Ressarcimento de despesas do mandato, pago ao vereador; aqui, pelo valor que a Câmara liquida a cada um no mês.",
        # Mês do meio sem verba de ninguém em que o zero é da fonte (vereadores.comum.meses_vazios_no_meio): a verba é lida pela
        # data da liquidação ("Dados Abertos > Liquidações", https://cmportovelho-ro.portaltp.com.br/api/despesas/api-liquidacoes.aspx,
        # ano 2026, mês 01, formato JSON). Na exportação de 01/2026 (lida em 08/10/2026) há 93 liquidações, de 19/01 em
        # diante, e nenhuma a vereador no elemento 3.3.90.93.01; a de 12/2025 tem 93 a vereadores nesse elemento, de 22
        # vereadores, R$ 2.510.738,52, perto do dobro de um mês (R$ 1,1 a 1,4 milhão de nov/2025 a mar/2026): a verba de
        # janeiro foi liquidada em dezembro. Janeiro conta como R$ 0, para o total do mandato dividir pelos meses certos.
        # 06/2026 não entra aqui: a exportação lida tem só 33 liquidações, de 23/06 em diante (portaltp.verba lê de novo a
        # exportação incompleta).
        # A exceção vale só para 01/2026. Se a Câmara liquidar outro janeiro em dezembro, o janeiro fica como não publicado
        # e o dezembro, dobrado: a coleta avisa na situação (janeiros_em_dezembro), e o mês se confere e entra aqui.
        "verba_vazio_da_fonte": [202601],
        "verba_notas": ["As liquidações da Câmara (elemento 3.3.90.93.01, indenizações) a cada vereador, no mês da liquidação. Os "
                        "dados abertos não trazem as notas nem os fornecedores.",
                        "O mês é o da liquidação, não o da despesa: há meses sem liquidação e meses com duas. A média por mês "
                        "divide o total pelo número de meses no cargo."],
        "equipe_nota": ("Servidores lotados no gabinete do vereador na folha da Câmara, com o custo bruto (todas as parcelas "
                        "pagas, antes dos descontos). O gabinete da Presidência e as comissões não entram."),
        "credito_foto": "Câmara Municipal de Porto Velho", "pagina": f"{SAPL}/parlamentar/",
        "notas": ["Quem estava no cargo em cada mês: quem está na folha da Câmara no mês com o salário base (ou as férias: em "
                  "jan/2026 a folha traz só as férias de todos os vereadores). Quem está em "
                  "exercício hoje: quem está na folha do último mês e tem mandato em vigor no SAPL da Câmara."],
        "fontes": {"folha": f"{PORTAL}/consultas/pessoal/servidores.aspx", "api": f"{PORTAL}/api/pessoal/api-servidores.aspx",
                   "verba": f"{PORTAL}/api/despesas/api-liquidacoes.aspx", "mandatos": f"{SAPL}/parlamentar/"},
    },
}


# Nota de um mês (decisões de 23/12/2026): a folha de nov/2026 que a Câmara publicou tem muito menos gente nos gabinetes que
# as dos meses de antes. Os números saem de equipe.csv (as lotações "GAB.": os gabinetes dos vereadores e o da Presidência):
# 417 pessoas em set/2026, 531 em out/2026 e 208 em nov/2026. A nota só entra com novembro no site e com os três meses
# iguais aos do texto (portaltp._notas).
CFG["notas_do_mes"] = [
    (202611, {202609: 417, 202610: 531, 202611: 208},
     "Na folha de novembro de 2026 publicada pela Câmara Municipal de Porto Velho, aparecem 208 pessoas nos gabinetes "
     "(inclusive o da Presidência), contra 531 em outubro e 417 em setembro."),
]


def janeiros_em_dezembro(verba, excecoes=(), fator=1.5):
    """Os anos cujo janeiro não tem liquidação a vereador e cujo dezembro anterior passa de `fator` vezes a mediana dos meses
    com verba, depois que um mês seguinte já saiu: a Câmara pode ter liquidado janeiro em dezembro, como em 12/2025
    (verba_vazio_da_fonte). Os janeiros já em `excecoes` (AAAAMM) ficam de fora."""
    if not len(verba):
        return []
    por = verba.groupby(verba.ano.astype(int) * 100 + verba.mes.astype(int)).valor.sum()
    por = por[por.abs() >= 1]
    if not len(por):
        return []
    med, ultimo = float(por.median()), int(por.index.max())
    return [a for a in sorted({m // 100 for m in por.index} | {ultimo // 100})
            if a * 100 + 1 not in por.index and a * 100 + 1 not in set(excecoes) and ultimo > a * 100 + 1
            and float(por.get((a - 1) * 100 + 12, 0)) > fator * med]


def coletar():
    portaltp.coletar(CFG)
    import pandas as pd
    from .. import onde
    arq = PASTA / "verba.csv"
    anos = janeiros_em_dezembro(pd.read_csv(arq), CFG.get("verba_vazio_da_fonte") or []) if arq.exists() else []
    if anos:
        onde.avisar(f"Porto Velho: jan/{anos[-1]} sem liquidação a vereador e dez/{anos[-1] - 1} perto do dobro de um mês. Se a "
                    f"Câmara liquidou janeiro em dezembro (como em 12/2025), pôr {anos[-1]}01 em verba_vazio_da_fonte "
                    f"(vereadores/porto_velho.py); sem isso, janeiro fica como não publicado.")


def montar(tipos):
    return portaltp.montar(CFG, tipos)
