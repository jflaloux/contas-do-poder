"""Folhas de pagamento dos estados: o que o governador e o vice receberam em cada mês, desde janeiro de 2025.

Cada módulo cuida de um estado cuja folha, com o nome de cada servidor, abre para o robô (a maioria pelos dados
abertos do Estado): `coletar()` grava dados/governadores/folha/<uf>.csv (vai para o Git) só com os meses que faltam
(e os 2 últimos de novo, porque a folha pode ser corrigida). Um estado fora do ar não para os outros: o site usa o
que já estava gravado. O resto (o salário fixado em lei, quem ocupa o cargo) está em dados/governadores/governadores.json.
"""
from .. import onde
from ..util import TempoEsgotado, log
from . import ac, al, am, ba, ce, df, es, go, ma, mg, ms, pa, pb, pe, pi, pr, rj, rn, ro, rr, rs, sc, se, sp

ESTADOS = {m.UF: m for m in (ac, al, am, ba, ce, df, es, go, ma, mg, ms, pa, pb, pe, pi, pr, rj, rn, ro, rr, rs, sc, se, sp)}
# o que a folha de cada estado mostra (vai para a página do estado)
NOTAS = {
    "AC": "A folha do Acre separa cada rubrica (subsídio, auxílio-alimentação, 13º, férias) e cada tipo de folha (normal, adiantamento do 13º, rescisão).",
    "AL": "A folha de Alagoas separa a remuneração base, a comissão (é por ela que o governador recebe), os benefícios, as verbas eventuais e o abate-teto; a folha do 13º entra em dezembro. "
          "Em agosto de 2026, a folha pagou ao governador, além do salário do mês (R$ 34.262,58), os atrasados de maio a julho da revisão geral de 6% "
          "da Lei nº 9.852/2026 (3 × R$ 1.939,39): por isso o salário de agosto soma R$ 40.080,75.",
    "AM": "A folha do Amazonas dá o total bruto e o desconto do teto, sem separar salário, 13º e férias. Tadeu de Souza, vice de 01/01/2023 a 04/04/2026, apareceu na folha com os cargos de vice-governador e de procurador do Estado de janeiro de 2025 a março de 2026, e só com o de procurador em abril de 2026.",
    "BA": "O painel da Bahia mostra o nome mascarado (\"JERONIMO R*** S***\"); achamos o governador e o vice pelo cargo. Separa o valor bruto, o 13º, as férias e o estorno do teto.",
    "CE": "O arquivo do Ceará dá o salário bruto e o abatimento do teto, sem separar 13º e férias. Até março de 2026, a vice Jade Romero recebeu como secretária da Proteção Social e como conselheira do Detran, e não como vice: entram todos os pagamentos com o nome dela.",
    "DF": "A folha do Distrito Federal separa o subsídio, os benefícios (auxílios) e as verbas eventuais (13º e férias, que ela não separa entre si). Em dezembro, tiramos a devolução do adiantamento do 13º, para ele não contar duas vezes.",
    "ES": "A folha do Espírito Santo traz cada rubrica (subsídio, 13º, férias, auxílios), uma linha por rubrica.",
    "GO": "O arquivo de Goiás separa o provento do mês, o 13º, as férias e o corte do teto.",
    "MA": "O portal do Maranhão separa subsídio, férias e adiantamento do 13º. De janeiro de 2025 a novembro de 2026, Carlos Brandão, governador até a posse de 06/01/2027, também recebeu como conselheiro: R$ 8.850 por mês, e o dobro (R$ 17.700) em dezembro de 2025 e em janeiro, março e outubro de 2026. Felipe Camarão, vice até a mesma posse, recebeu como conselheiro de janeiro a dezembro de 2025: R$ 8.850 por mês, e o dobro (R$ 17.700) em dezembro. Esses valores entram em \"outros\".",
    "MG": "A folha de Minas Gerais separa a remuneração, o 13º, as férias, os jetons de conselhos de empresas do Estado e o abate-teto. A Secretaria de Planejamento publica com alguns meses de atraso. "
          "O arquivo que o portal lista como abril de 2026, lido em 22/10/2026, trazia Romeu Zema como governador e Mateus Simões como vice, com os valores da lei que valeu de fevereiro de 2024 a janeiro de 2025 (R$ 39.717,69 e R$ 35.745,92); a troca no governo tinha sido em 22/03/2026. "
          "Por isso, não usamos esse arquivo, e abril de 2026 fica sem dado.",
    "MS": "A folha de Mato Grosso do Sul dá a remuneração fixa e a eventual, sem separar 13º e férias.",
    "PA": "A folha do Pará dá o total de cada mês. De abril de 2026 até a nossa conferência de 02/10/2026, ninguém em mandato eletivo apareceu na consulta pública, nem Hana Ghassan, vice até 02/04/2026 e governadora dali até a posse de 06/01/2027. Em mar/2026, o último mês de Hana Ghassan como vice, a folha traz R$ 37.381,86 (nos meses anteriores, R$ 23.575,99), sem dizer o que é a diferença: o mês fica à parte, como acerto da saída do cargo, fora da média.",
    "PB": "A folha da Paraíba dá só a parte fixa (o subsídio) e a parte variável de cada mês, sem dizer o que é a variável; o 13º não aparece. Em fev e mar/2026, antes da renúncia de João Azevêdo (02/04/2026), a parte variável foi de R$ 46.710,11 em cada mês, igual a 4/3 do subsídio (o valor de férias com o terço): os dois meses ficam à parte, como acertos da saída, fora da média.",
    "PE": "A folha de Pernambuco separa a remuneração, as férias, o 13º, outras vantagens e o desconto do teto. Algumas linhas trazem só o total, sem descrição: entram em \"outros\".",
    "PI": "A folha do Piauí separa a remuneração básica, a variável (o subsídio) e a eventual (1/3 de férias, adiantamento do 13º); a folha do 13º entra em dezembro.",
    "PR": "A folha do Paraná separa o vencimento, as gratificações, os retroativos, os auxílios e, numa coluna só, as férias e o 13º (que entram em \"outros\").",
    "RJ": "A folha do Rio separa a folha mensal, o adiantamento do 13º (junho) e o 13º (dezembro). Ricardo Couto, presidente do Tribunal de Justiça e governador em exercício de 23/03/2026 até a posse de 06/01/2027, foi pago pelo Tribunal e não entrou nesta folha.",
    "RN": "A folha do Rio Grande do Norte dá a remuneração do mês, outras remunerações e o redutor do teto; o 13º e as férias não aparecem.",
    "RO": "A folha de Rondônia traz cada rubrica, e o 13º vem numa folha à parte.",
    "RR": "A folha de Roraima traz cada lançamento (subsídio, parcelas do 13º, férias).",
    "RS": "O painel do Rio Grande do Sul traz cada rubrica: subsídio, 1/3 de férias, adiantamento do 13º (novembro) e 13º (dezembro).",
    "SC": "A folha de Santa Catarina dá só o valor bruto do mês, sem as partes. O Estado só mantém publicados os meses mais recentes: a série começa em julho de 2026.",
    "SE": "A consulta de Sergipe mostra o contracheque de cada mês, com o subsídio; o 13º e as férias não aparecem nela.",
    "SP": "A folha de São Paulo separa a remuneração do mês e, numa coluna só, as férias e o 13º (que entram em \"outros\"). O Estado publica a série histórica com alguns meses de atraso.",
}


def coletar():
    for uf, m in ESTADOS.items():
        if onde.pular("folhas", uf):
            continue
        try:
            with onde.registrar("folhas", uf):
                n = m.coletar()
            log(f"  Folha {uf}: {n} linhas novas ou refeitas")
        except TempoEsgotado:
            raise
        except Exception as e:  # noqa: BLE001 — um estado fora do ar não para os outros
            log(f"  Folha {uf}: a coleta falhou ({e}); o site usa o que já estava gravado")
