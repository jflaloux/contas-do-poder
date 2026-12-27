// Conferência de fim de lote (não é da suíte): num build de 06/01/2027 sobre o publicacao/lastmod.json que vai no commit, só podem levar a data da posse as
// páginas que mudam com a troca de governadores. Se o manifesto não foi refeito depois de uma mudança em muitas páginas, o build da posse dá a elas
// 06/01/2027, que não é o dia em que mudaram. Uso: node publicacao/testes/lastmod-lote.mjs [outro-manifesto.json]
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const POSSE = "2027-01-06";
const MANIFESTO = path.resolve(process.argv[2] || path.join(RAIZ, "publicacao", "lastmod.json"));
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "lastmod-lote-"));
const build = (nome, hoje) => {
  const arq = path.join(tmp, `${nome}.json`);
  fs.copyFileSync(MANIFESTO, arq);
  const r = spawnSync(process.execPath, [path.join(RAIZ, "publicacao", "gerar.mjs")], { env: { ...process.env, GERAR_SAIDA: path.join(tmp, nome), GERAR_HOJE: hoje, GERAR_LASTMOD: arq }, encoding: "utf8", maxBuffer: 1e8 });
  if (r.status !== 0) throw new Error(`build ${nome}: ${(r.stderr || r.stdout).slice(-400)}`);
  return JSON.parse(fs.readFileSync(arq, "utf8"));
};
const vespera = build("vespera", "2027-01-05"), posse = build("posse", POSSE);
fs.rmSync(tmp, { recursive: true, force: true });

const comData = Object.keys(posse).filter((c) => posse[c][1] === POSSE);
// "ministros" muda em 05/01 (a posse do governo federal), sem commit: no build de 06/01 leva a data da posse, um dia depois da mudança
const daTroca = (c) => !vespera[c] || vespera[c][0] !== posse[c][0] || /^(ministros|governadores|governador\/[a-z]{2})$/.test(c);
const sobra = comData.filter((c) => !daTroca(c));
console.log(`${comData.length} páginas com a data da posse; ${comData.length - sobra.length} mudam com a posse`);
if (sobra.length) {
  console.log(`FALHOU ${sobra.length} páginas levariam ${POSSE} sem mudar na posse (ex.: ${sobra.slice(0, 3).join(" ")}).`);
  console.log("Refaça o publicacao/lastmod.json (node publicacao/gerar.mjs) e ponha-o no commit do lote.");
  process.exit(1);
}
console.log("ok  lastmod do lote: a data da posse só nas páginas que mudam com ela");
