#!/bin/bash
# Atualiza publicacao/lastmod.json (a data em que o HTML de cada página mudou, que vira o <lastmod> do mapa do site; ver
# publicacao/lastmod.mjs) depois que a rodada refez os arquivos do site, para ele ir no commit da rodada.
#
# Uso:  rotina/lastmod.sh [segundos]     (tempo máximo do build; padrão 300)
#
# Por que aqui: o Cloudflare Pages roda o gerar.mjs a cada push, mas não grava nada de volta no Git. Sem o lastmod.json
# da rodada no repositório, a página que mudou numa rodada pareceria "mudada" em todas as seguintes, e a data andaria
# sem a página ter mudado. As duas rodadas (.github/workflows/atualizar-dados.yml e rotina/semana-brasil.sh) chamam
# este script depois de refazer os arquivos do site e de novo depois de juntar o que a outra rodada enviou.
#
# O build roda numa cópia à parte: o site e o gerar.mjs como estão no último commit (o que o Cloudflare vai publicar, sem
# mudança de alguém que esteja trabalhando no site), com site/dados e site/fotos como a rodada acabou de deixar (o que
# vai no commit), e o lastmod.json do último commit como ponto de partida. Nada em publicar/ muda (os testes do site
# usam essa pasta). No fim, só publicacao/lastmod.json é trocado.
#
# Nunca termina com erro: sem Node, build que falha ou passa do tempo, ou resultado que não se lê, fica o lastmod.json
# anterior, com um aviso (no GitHub, ::warning:: e uma linha no resumo da execução). O site continua igual; só o
# <lastmod> fica sem a mudança desta rodada.
set -uo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO" || exit 0
LIMITE="${1:-300}"
ARQ=publicacao/lastmod.json

aviso() {
  if [ -n "${GITHUB_ACTIONS:-}" ]; then
    echo "::warning::$1"
    [ -n "${GITHUB_STEP_SUMMARY:-}" ] && echo "- Mapa do site: $1" >> "$GITHUB_STEP_SUMMARY"
  else
    echo "AVISO: $1"
  fi
  return 0
}

if ! command -v node >/dev/null 2>&1; then
  aviso "$ARQ não foi atualizado: o Node não está instalado (fica o anterior)."; exit 0
fi
VERSAO=$(node --version 2>/dev/null); MAIOR=${VERSAO#v}; MAIOR=${MAIOR%%.*}
if ! [ "$MAIOR" -ge 18 ] 2>/dev/null; then  # gerar.mjs: Node 18 ou mais novo
  aviso "$ARQ não foi atualizado: Node ${VERSAO:-?}, o build pede 18 ou mais novo (fica o anterior)."; exit 0
fi

TMP=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/lastmod.XXXXXX") || { aviso "$ARQ não foi atualizado: sem pasta temporária."; exit 0; }
trap 'rm -rf "$TMP"' EXIT

# o site e o build do último commit, sem site/dados e site/fotos, que vêm da árvore (o que a rodada acabou de fazer);
# os arquivos que o Git ignora (.novo.*, da gravação segura) não vão para o commit e ficam de fora
if ! git archive --format=tar HEAD -- publicacao site ':(exclude)site/dados' ':(exclude)site/fotos' | tar -x -C "$TMP" \
   || [ ! -f "$TMP/publicacao/gerar.mjs" ]; then
  aviso "$ARQ não foi atualizado: não foi possível copiar o site do último commit (fica o anterior)."; exit 0
fi
mkdir -p "$TMP/site"
for p in site/dados site/fotos; do [ -d "$p" ] && cp -R "$p" "$TMP/site/"; done
find "$TMP/site" \( -name '.novo.*' -o -name '.DS_Store' \) -type f -exec rm -f {} + 2>/dev/null
# ponto de partida: o do último commit (um build feito à mão pode ter mudado o da árvore)
git show "HEAD:$ARQ" > "$TMP/anterior.json" 2>/dev/null || echo '{}' > "$TMP/anterior.json"
cp "$TMP/anterior.json" "$TMP/$ARQ"

inicio=$(date +%s)
( cd "$TMP" && env -u GERAR_SAIDA -u GERAR_DADOS -u GERAR_LASTMOD timeout -k 30 "$LIMITE" node publicacao/gerar.mjs ) > "$TMP/build.log" 2>&1
rc=$?
dur=$(( $(date +%s) - inicio ))
if [ "$rc" -ne 0 ]; then
  tail -n 15 "$TMP/build.log"
  if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
    aviso "$ARQ não foi atualizado: o build passou de $LIMITE s (fica o anterior)."
  else
    aviso "$ARQ não foi atualizado: o build (node publicacao/gerar.mjs, Node $VERSAO) terminou com erro $rc em $dur s (fica o anterior)."
  fi
  exit 0
fi

# o resultado precisa ser um objeto { caminho: [resumo, data|null] } com páginas; o resumo do que mudou vai para o log
RESUMO=$(node -e '
const fs = require("fs");
const [novoArq, antArq] = process.argv.slice(1);
const novo = JSON.parse(fs.readFileSync(novoArq, "utf8"));
let ant = {};
try { ant = JSON.parse(fs.readFileSync(antArq, "utf8")); } catch {}
const ks = Object.keys(novo);
if (!ks.length || ks.some((k) => !Array.isArray(novo[k]) || novo[k].length !== 2)) process.exit(2);
const mudou = ks.filter((k) => ant[k] && ant[k][0] !== novo[k][0]).length, novas = ks.filter((k) => !ant[k]).length;
const sairam = Object.keys(ant).filter((k) => !(k in novo)).length;
const datas = [...new Set(ks.filter((k) => ant[k] && ant[k][0] !== novo[k][0]).map((k) => novo[k][1]))].join(", ");
console.log(`${ks.length} páginas: ${mudou} mudaram${datas ? ` (data ${datas})` : ""}, ${novas} novas, ${sairam} saíram`);
' "$TMP/$ARQ" "$TMP/anterior.json" 2>/dev/null) || { aviso "$ARQ não foi atualizado: o build gravou um arquivo que não se lê (fica o anterior)."; exit 0; }

if cmp -s "$TMP/$ARQ" "$ARQ"; then
  echo "$ARQ sem mudança ($RESUMO; build de $dur s, Node $VERSAO)."
else
  cp "$TMP/$ARQ" "$ARQ.novo" && mv "$ARQ.novo" "$ARQ" || { rm -f "$ARQ.novo"; aviso "$ARQ não foi gravado (fica o anterior)."; exit 0; }
  echo "$ARQ atualizado: $RESUMO (build de $dur s, Node $VERSAO)."
fi
exit 0
