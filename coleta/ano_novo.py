"""O ano que acabou de começar, nos robôs que leem um arquivo por ano (a cota da Câmara e a do Senado, os eventos e as
proposições da Câmara, a verba das Assembleias de MS e SC, o TCE-RJ).

Em janeiro, o arquivo do ano novo pode ainda não existir na fonte. Até 30/12/2026, o 404 dele derrubava a coleta inteira (na
Câmara, antes do salário e da verba de gabinete), e três etapas com erro já são o limite da rodada do GitHub. As regras, as
mesmas para todos:

- 404 no arquivo do ano corrente, até PRAZO_SEM_ARQUIVO e sem nenhum dado desse ano na base: é o ano sem arquivo. Aviso no log e
  na situação (onde.avisar), sem falha.
- qualquer outro erro no ano corrente (403, 5xx, prazo esgotado, arquivo que não abre), e o 404 depois do prazo ou com dado do
  ano já na base: é falha, e continua contando como falha. Mas não leva junto os anos anteriores: eles são lidos e gravados, o
  ano corrente fica como já estava na base, e a coleta termina com erro (Leitura.terminar).
- erro num ano anterior: sobe na hora, como sempre.
- resposta com código 200 que não é o arquivo pedido (uma mensagem, colunas com outro nome, um arquivo cortado, o arquivo do ano
  passado): é erro (RespostaInesperada), nunca "sem dados". Lido como se fosse o do ano novo, o arquivo do ano passado dobraria o
  ano que acabou, e a coluna com outro nome viraria R$ 0 (exigir_colunas, exigir_ano, exigir_numeros).
"""
import pandas as pd

from .config import HOJE, PROCESSADOS
from .util import SiteParado, TempoEsgotado, host_da_falha, log, resumo_dos_tipos

PRAZO_SEM_ARQUIVO = (2, 28)  # (mês, dia) de cada ano: até este dia, o arquivo do ano corrente pode não existir


class AnoCorrenteFalhou(RuntimeError):
    """O arquivo do ano corrente não pôde ser lido; os anos anteriores foram gravados. `origem`: o erro da fonte, quando as
    falhas são todas do mesmo site (util.host_da_falha conta por ele as etapas que caíram pela mesma causa)."""

    origem = None


class RespostaInesperada(RuntimeError):
    """A fonte respondeu, mas não com o arquivo pedido (ver as regras)."""


def exigir_colunas(o_que, tem, precisa):
    """Todas as colunas (ou campos) que o robô lê vieram, com o nome de sempre?"""
    faltam = [c for c in precisa if c not in set(tem if tem is not None else ())]
    if faltam:
        raise RespostaInesperada(f"{o_que}: a resposta veio sem {', '.join(faltam)} (outro formato, ou uma mensagem no lugar do arquivo)")


def exigir_ano(o_que, ano, anos):
    """As linhas são do ano pedido? anos: o ano de cada linha. Nos arquivos de 2023 a 2026, todas são; vale a maioria, para uma
    linha solta da fonte não parar a coleta."""
    anos = [int(float(a)) for a in anos]
    fora = sum(a != ano for a in anos)
    if fora * 2 > len(anos):
        raise RespostaInesperada(f"{o_que}: {fora} de {len(anos)} linhas são de outro ano")


def exigir_numeros(o_que, valores):
    """Os valores são números? O que não é viraria R$ 0 na conta (vale 1%: em 2023 a 2026, nenhum)."""
    ruins = int((pd.to_numeric(valores, errors="coerce").isna() & valores.notna()).sum())
    if ruins * 100 > len(valores):
        raise RespostaInesperada(f"{o_que}: {ruins} de {len(valores)} valores não são números")


def resposta_http(e):
    """O código HTTP de um erro do requests, ou None (a resposta de erro vale False num `if`: comparar com None)."""
    r = getattr(e, "response", None)
    return r.status_code if r is not None else None


def cota_na_base(prefixo, ano, coluna_id):
    """As linhas da cota parlamentar de um ano que já estão na base (dados/processados/lancamentos.csv.gz), no formato dos
    arquivos brutos da cota: `coluna_id`, ano, mes, tipo, valor, documentos. prefixo: "dep-" ou "sen-". Sem as linhas que
    completam a cota da Câmara pelo total do site (coleta/padronizar.py as calcula de novo)."""
    colunas = [coluna_id, "ano", "mes", "tipo", "valor", "documentos"]
    arq = PROCESSADOS / "lancamentos.csv.gz"
    if not arq.exists():
        return pd.DataFrame(columns=colunas)
    d = pd.read_csv(arq, usecols=["id_politico", "ano", "mes", "categoria", "descricao", "valor"])
    d = d[d.id_politico.str.startswith(prefixo) & (d.categoria == "cota_parlamentar") & (d.ano == ano)
          & ~d.descricao.str.contains("diferença para o site oficial", na=False, regex=False)]
    return pd.DataFrame({coluna_id: d.id_politico.str[len(prefixo):].astype(int), "ano": d.ano.astype(int), "mes": d.mes.astype(int),
                         "tipo": d.descricao, "valor": d.valor, "documentos": 0}, columns=colunas)


class Leitura:
    """A leitura dos arquivos anuais de uma fonte, com as regras do ano corrente (no começo deste arquivo)."""

    def __init__(self, fonte, hoje=None):
        self.fonte, self.hoje = fonte, hoje or HOJE
        self.falhas = []  # [(o quê, erro)] do ano corrente
        self.avisos = []

    def ler(self, ano, nome, funcao, tem_dado, anterior=None):
        """funcao(), ou o que fica no lugar quando o arquivo do ano corrente não pôde ser lido: None (o ano fica de fora) ou
        anterior() (o ano como já estava na base). nome: o que o arquivo traz ("cota parlamentar"); tem_dado(): a base já
        tem algum dado deste ano? Com dado na base e sem `anterior`, o erro sobe: seguir tiraria do site o que já está nele."""
        try:
            return funcao()
        except (TempoEsgotado, SiteParado):
            raise
        except Exception as e:  # noqa: BLE001 - qualquer erro no arquivo do ano corrente: ver as regras
            if ano != self.hoje.year:
                raise
            tem = tem_dado()
            if resposta_http(e) == 404 and not tem and (self.hoje.month, self.hoje.day) <= PRAZO_SEM_ARQUIVO:
                self.avisos.append(f"{nome} de {ano}: o arquivo ainda não existe na fonte (404)")
                log(f"{self.fonte}: {self.avisos[-1]}; ficam os dados até {ano - 1}")
                return None
            if tem and anterior is None:
                raise
            self.falhas.append((f"{nome} de {ano}", e))
            log(f"{self.fonte}: {nome} de {ano} não pôde ser lido ({e!r:.200}); os outros anos seguem"
                + (" e este fica como já estava" if tem else ""))
            return anterior() if tem else None

    def avisar(self):
        """O aviso do ano sem arquivo na situação da fonte (não é falha)."""
        if self.avisos:
            from . import onde
            onde.avisar("; ".join(self.avisos) + f". Ficam os dados até {self.hoje.year - 1}.")

    def terminar(self):
        """No fim da coleta, com tudo gravado: o aviso do ano sem arquivo ou, se houve falha no ano corrente, o erro."""
        self.avisar()
        if not self.falhas:
            return
        erro = AnoCorrenteFalhou(f"{', '.join(n for n, _ in self.falhas)}: {resumo_dos_tipos(e for _, e in self.falhas)}. Os anos "
                                 "anteriores foram lidos e gravados")
        if len({host_da_falha(e) for _, e in self.falhas}) == 1:
            erro.origem = self.falhas[0][1]
        raise erro from self.falhas[0][1]
