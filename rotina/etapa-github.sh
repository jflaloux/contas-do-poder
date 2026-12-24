#!/bin/bash
# Roda uma etapa da coleta no GitHub Actions com limite de tempo, sem derrubar a rodada.
#
# Uso:  rotina/etapa-github.sh <etapa> <minutos> [essencial]
#
#   <etapa>     nome da etapa do coletar.py (camara, senado, tce...)
#   <minutos>   tempo máximo desta etapa; ela para sozinha (coletar.py --tempo-max), grava o que já pegou e a rodada
#               continua; o resto é lido na próxima rodada (os robôs retomam de onde pararam)
#   essencial   etapa que não pode ser pulada nem encurtada pelo prazo geral (padronizar, site, situacao); é a única que roda
#               numa rodada retomada (RETOMAR=true)
#
# O prazo geral da rodada vem da variável PRAZO_FIM (segundos desde 1970), posta pelo workflow no começo (325 min depois
# do início): a etapa normal recebe no máximo o que sobra até esse prazo, deixando RESERVA_MIN (70) minutos para as
# etapas essenciais (padronizar 30 + site 15 + situação 5 = 50 no máximo), a conferência e o Git (~20). Conta do pior caso,
# com o job em 355 min: coleta termina em 255 min (+3 de margem do timeout), essenciais até 50 (+9 de margem), o mapa do
# site (rotina/lastmod.sh, até 5; leva ~10 s), conferir e salvar ~20: cerca de 345. Se não sobra tempo, a etapa é pulada e
# fica para a próxima rodada.
#
# A etapa que acaba por tempo (código 3, ou 124 do timeout) não é erro. Qualquer outro código de saída é anotado
# em $RUNNER_TEMP/etapas.txt, e o último passo do workflow (depois de salvar) faz a rodada acabar com erro, para o GitHub avisar,
# sem ter impedido que o resto fosse salvo.
# Este script nunca termina com erro: quem decide é o passo final do workflow.
set -uo pipefail

ETAPA="${1:?etapa}"
MINUTOS="${2:?minutos}"
ESSENCIAL="${3:-}"
RESERVA_MIN="${RESERVA_MIN:-70}"
ANOTACOES="${RUNNER_TEMP:-/tmp}/etapas.txt"

# ETAPAS (workflow, entrada "etapas"; README, "Plano B"): segunda tentativa, numa rodada nova, só das etapas federais que
# falharam na rodada de terça porque o site não respondeu ao servidor do GitHub. Cada etapa da lista passa por
# `python -m coleta.onde repetir` (falta de resposta, sim; bloqueio, não; uma tentativa só por falha); as outras não rodam,
# menos as essenciais. Com a Câmara ou o Senado, o governo federal (executivo) roda junto quando um dos dois rodou: a base
# unificada (padronizar) precisa das três partes lidas na mesma rodada (dados/brutos não vai para o Git; sem os arquivos, a
# parte do governo federal ficaria como "base anterior" e a situação diria que falhou). Numa retomada (RETOMAR=true), o
# pacote já traz os do governo federal e ele não roda de novo.
# A entrada só aceita nomes de VALIDAS (os mesmos de coleta.onde.ETAPAS_REPETIVEIS; testes_rodada confere), separados por
# espaço ou vírgula. Qualquer outra coisa (aspa sem par, só vírgula, nome errado) é erro: nenhuma etapa de coleta roda, só as
# essenciais, e o passo final do workflow acusa o erro (até 12/2026, `camara"` ou "," virava rodada completa e relia tudo).
# RETOMAR=true (workflow, "retomar"): o trabalho da coleta veio de uma rodada que não salvou (coleta/retomada.py); só as
# etapas essenciais rodam (padronizar, site, situacao), e as outras ficam como estavam (com ETAPAS, também as da lista)
VALIDAS="camara senado atividade executivo municipios renda"
ENTRADA="${ETAPAS:-}"
read -r -a NOMES <<< "$(printf '%s' "$ENTRADA" | tr ',\t\r\n' '    ')"
LISTA=" ${NOMES[*]:-} "
if [ -z "$ESSENCIAL" ] && [ -n "${ENTRADA//[[:space:]]/}" ]; then
  INVALIDAS=""
  for nome in ${NOMES[@]+"${NOMES[@]}"}; do  # (o bash 3.2 do Mac, com set -u, não aceita a lista vazia)
    [[ " $VALIDAS " == *" $nome "* ]] || INVALIDAS="$INVALIDAS $nome"
  done
  if [ "${#NOMES[@]}" -eq 0 ] || [ -n "$INVALIDAS" ]; then
    AVISADA="${RUNNER_TEMP:-/tmp}/entrada-invalida.txt"
    if [ ! -e "$AVISADA" ]; then
      # a entrada vai para o log numa linha só: uma quebra de linha nela faria a linha seguinte valer como comando do
      # workflow (::...::); o % vira %25, como pede a sintaxe dos comandos
      MOSTRA=$(printf '%s' "$ENTRADA" | tr '\r\n\t' '   ' | cut -c1-200 | sed 's/%/%25/g')
      echo "::error::Entrada etapas inválida (${MOSTRA}): aceita só $VALIDAS, separadas por espaço ou vírgula. Nenhuma etapa de coleta roda nesta execução, só as essenciais."
      echo "$ETAPA entrada-etapas-invalida 0" >> "$ANOTACOES"
      touch "$AVISADA"
    else
      echo "Etapa $ETAPA não roda: a entrada etapas é inválida (o erro está no primeiro passo da coleta)."
    fi
    exit 0
  fi
  REPETIDAS="${RUNNER_TEMP:-/tmp}/repetidas.txt"
  if [[ "$LISTA" == *" $ETAPA "* ]]; then
    if ! python -m coleta.onde repetir "$ETAPA"; then
      echo "::warning::Etapa $ETAPA não roda na segunda tentativa (o motivo está na linha acima)."
      exit 0
    fi
    echo "$ETAPA" >> "$REPETIDAS"
  elif [ "$ETAPA" = "executivo" ] && [ "${RETOMAR:-false}" != "true" ] && grep -qxE "camara|senado" "$REPETIDAS" 2>/dev/null; then
    echo "Etapa executivo roda junto: a base unificada precisa do governo federal lido na mesma rodada que a Câmara e o Senado."
  else
    echo "Etapa $ETAPA não roda: segunda tentativa só de:$LISTA"
    exit 0
  fi
elif [ "${RETOMAR:-false}" = "true" ] && [ -z "$ESSENCIAL" ]; then
  echo "Etapa $ETAPA não roda: rodada retomada (o trabalho da coleta já está aqui)."
  exit 0
fi

agora=$(date +%s)
limite=$((MINUTOS * 60))
if [ -z "$ESSENCIAL" ] && [ -n "${PRAZO_FIM:-}" ]; then
  sobra=$((PRAZO_FIM - agora - RESERVA_MIN * 60))
  if [ "$sobra" -lt 120 ]; then
    echo "::warning::Etapa $ETAPA pulada: acabou o tempo da rodada (fica para a próxima)."
    echo "$ETAPA pulada-por-tempo 0" >> "$ANOTACOES"
    exit 0
  fi
  [ "$sobra" -lt "$limite" ] && limite=$sobra
fi

echo "::group::$ETAPA (até $((limite / 60)) min)"
inicio=$(date +%s)
# --tempo-max: para sozinho entre uma consulta e outra; timeout: rede de segurança para a consulta lenta
# (o SIGTERM vira TempoEsgotado dentro do Python, que grava o que já pegou)
timeout -k 90 "$((limite + 180))" python coletar.py "$ETAPA" --tempo-max "$limite"
rc=$?
fim=$(date +%s)
echo "::endgroup::"
echo "Etapa $ETAPA: código $rc em $(((fim - inicio) / 60)) min $(((fim - inicio) % 60)) s"
echo "$ETAPA $rc $((fim - inicio))" >> "$ANOTACOES"
if [ "$rc" -eq 3 ] || [ "$rc" -eq 124 ]; then
  echo "::warning::Etapa $ETAPA parou por tempo (continua na próxima rodada)."
fi
exit 0
