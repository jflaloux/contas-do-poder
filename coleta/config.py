"""Configurações gerais da coleta."""
from datetime import date
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DADOS = RAIZ / "dados"
CACHE = DADOS / "cache"            # arquivos baixados (não vai para o Git)
BRUTOS = DADOS / "brutos"          # dados de cada fonte, já limpos
PROCESSADOS = DADOS / "processados"  # base unificada usada pelo site
REFERENCIA = DADOS / "referencia"  # tabelas fixas (limites da cota etc.)
for _pasta in (CACHE, BRUTOS, PROCESSADOS):
    _pasta.mkdir(parents=True, exist_ok=True)

# Legislatura atual: 01/02/2023 a 31/01/2027
LEGISLATURA = 57
INICIO_LEGISLATURA = (2023, 2)  # (ano, mês)
FIM_LEGISLATURA = (2027, 1)     # último mês desta legislatura
HOJE = date.today()
ULTIMO_MES = min((HOJE.year, HOJE.month), FIM_LEGISLATURA)  # não coleta além do fim da legislatura
ANOS = list(range(INICIO_LEGISLATURA[0], ULTIMO_MES[0] + 1))
LEGISLATURA_ENCERRADA = (HOJE.year, HOJE.month) > FIM_LEGISLATURA
# O ano que ainda recebe dado nas páginas e arquivos por ano. Em janeiro é o que acabou de terminar: dezembro, a verba de gabinete
# (que a Câmara publica com meses de atraso) e as notas do fim do ano ainda entram, e as páginas do ano novo de cada deputado estão
# vazias. Até 30/12/2026, os robôs usavam o ano de hoje: em 01/01, as páginas de 2026 deixariam de ser relidas.
ANO_ABERTO = HOJE.year - 1 if HOJE.month == 1 else HOJE.year

# Governo federal (Presidente, vice e ministros): o mandato não é o da legislatura. O de 2023 acaba em 05/01/2027 e o seguinte
# começa no mesmo dia (EC 111/2021), sem parar em janeiro com a Câmara e o Senado. O primeiro mês lido é o mesmo do Congresso
# (fev/2023), para o site comparar períodos iguais; o fim é o mês de hoje.
INICIO_EXECUTIVO = INICIO_LEGISLATURA  # (ano, mês)

# Quantos pedidos simultâneos fazer aos sites oficiais (seja educado com eles)
PARALELO = 4

USER_AGENT = "Mozilla/5.0 (compatible; ContasDoPoder/0.1; +https://contasdopoder.com; projeto civico de transparencia)"


def _meses(inicio, fim):
    """Lista de (ano, mês) de `inicio` a `fim`, com os dois."""
    ano, mes = inicio
    saida = []
    while (ano, mes) <= fim:
        saida.append((ano, mes))
        mes += 1
        if mes > 12:
            ano, mes = ano + 1, 1
    return saida


def meses_da_legislatura():
    """Lista de (ano, mês) do início da legislatura até o mês atual (ou o fim da legislatura)."""
    return _meses(INICIO_LEGISLATURA, ULTIMO_MES)


def meses_do_executivo():
    """Lista de (ano, mês) do governo federal, do primeiro mês lido até o mês atual (não para no fim da legislatura)."""
    return _meses(INICIO_EXECUTIVO, (HOJE.year, HOJE.month))
