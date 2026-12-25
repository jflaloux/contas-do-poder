// O Comparar entre todos os tipos de cargo, nos dois sentidos: falta de dado nunca aparece como R$ 0 nem vira porcentagem.
//   node publicacao/gerar.mjs && node publicacao/testes/comparar.mjs [--salvar=tabelas.json]
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { abrirNavegador, espera } from "./cdp.mjs";

const RAIZ = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const PUB = process.env.PUBLICAR_DIR || path.join(RAIZ, "publicar");
const ler = (f) => JSON.parse(fs.readFileSync(path.join(f.startsWith("indice/") ? PUB : path.join(RAIZ, "site"), "dados", f), "utf8"));
const E = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "enderecos.json"), "utf8")).p;
const camaras = ler("camaras.json"), assembleias = ler("assembleias.json");
const gov = ler("indice/governadores-pessoas.json").p;
const todos = [...ler("dados.json").p, ...assembleias.p.map((p) => ({ ...p, k: "a" })), ...camaras.p, ...ler("prefeituras.json").p, ...ler("judiciario.json").p, ...gov].filter((p) => E[p.id]);
const porId = new Map(todos.map((p) => [p.id, p]));
const casa = (p) => (p.k === "v" ? camaras.meta.cidades[p.cid] : p.k === "a" ? assembleias.meta.estados[p.uf] : null) || {};
const um = (f, k = "2025") => todos.filter((p) => p.per && p.per[k] && p.per[k].m > 0 && f(p, p.per[k])).sort((a, b) => (a.id < b.id ? -1 : 1))[0];
const nome = (n, f) => todos.find((p) => p.n === n && f(p));
const TIPOS = {
  dep: porId.get("dep-204534"), dep2: porId.get("dep-204549"), sen: um((p, r) => p.k === "s" && r.m === 12), sen2: um((p, r) => p.k === "s" && r.m === 12 && p.uf === "SP"),
  ministro: nome("Alexandre Silveira", (p) => p.k === "e"), presidente: porId.get("exe-3116237"), vice: porId.get("exe-559168"), doisCargos: porId.get("jun-2104535"),
  estadual: porId.get("est-35-300607"), estadualMA: porId.get("est-21-100001607073"), estadualSemVerba: porId.get("est-27-20001653517"),
  vereador: porId.get("ver-3550308-1296"), vereadorFora: porId.get("ver-2704302-20002036603"),
  vereadorVitoria: um((p) => p.k === "v" && p.cid === 3205309), vereadorSemLeitura: um((p) => p.k === "v" && p.cid === 2111300),
  vereadorEquipe: um((p, r) => p.k === "v" && p.cid === 5208707 && r.me > 0 && r.c > 0), vereadorEquipe2: um((p, r) => p.k === "v" && p.cid === 2611606 && r.me > 0 && r.c > 0),
  prefeito: nome("Ricardo Nunes", (p) => p.k === "p"), secretario: um((p) => p.k === "p" && /^Secret/.test(p.g)), subprefeito: um((p) => p.k === "p" && /^Subpref/.test(p.g)),
  governador: porId.get("gov-sp-tarcisio-de-freitas"), ministroDiarias: um((p, r) => p.k === "t" && r.c > 0), ministroSemDiarias: um((p, r) => p.k === "t" && !r.c),
};
for (const [t, p] of Object.entries(TIPOS)) if (!p) { console.error("sem ninguém para o tipo " + t); process.exit(1); }

// o que o dado tem (independente do app): pode aparecer "R$ 0" ou "0" nesta linha?
const daCasaLida = (x, k) => todos.some((q) => q.k === x.k && q.cid === x.cid && q.uf === x.uf && q.per[k] && q.per[k].c > 0);
const semGasto = (x, k) => {
  if (["p", "g", "t"].includes(x.k)) return true;
  if (x.k !== "a" && x.k !== "v") return false;
  const c = casa(x);
  if (c.sem_verba) return false;
  if (x.k === "v" && (!c.verba_nome || (c.verba_fora || []).some((a) => k === "leg" || a === k))) return true;
  return !(x.k === "v" ? daCasaLida(x, k) : todos.some((q) => q.k === "a" && q.uf === x.uf && Object.values(q.per).some((r) => r.c > 0)));
};
function podeZero(x, k, linha) {
  const r = x.per[k] || {}, legis = x.k === "a" || x.k === "v", bolso = ["p", "g", "t"].includes(x.k);
  if (linha === "Vai para o bolso" || linha === "Custo por mês") return true;
  if (linha === "Jetons") return !bolso;
  if (linha.startsWith("Gastos")) return !semGasto(x, k);
  if (linha.startsWith("Cota")) return x.k === "d" || x.k === "s" || (x.k === "j" && r.me > 0);
  if (linha.startsWith("Verba")) return legis && !semGasto(x, k);
  const tem = x.k === "d" || x.k === "s" || ((legis || x.k === "j") && r.me > 0);
  return linha === "Equipe do gabinete" ? tem : tem && !(r.e > 0);
}

const srv = spawn(process.execPath, [path.join(RAIZ, "publicacao", "servir.mjs")], { env: { ...process.env, PORT: "8947", PUBLICAR_DIR: PUB }, stdio: "ignore" });
await espera(800);
const nav = await abrirNavegador();
const pg = await nav.novaPagina();
await pg.cmd("Page.enable"); await pg.cmd("Network.enable");
await pg.cmd("Network.setBlockedURLs", { urls: ["*googletagmanager*", "*google-analytics*"] });

const falhas = [], tabelas = {};
let pares = 0, linhasVistas = 0;
async function abrir(p, k) {
  await pg.cmd("Page.navigate", { url: `http://localhost:8947/${E[p.id]}?periodo=${k}` });
  await espera(1800);
  await pg.avaliar(`(async () => { const c = document.querySelector("#busca-comparar"); if (c) { c.focus(); await new Promise((r) => setTimeout(r, 2500)); } return !!c; })()`);
}
async function comparar(p, o, k) {
  const r = await pg.avaliar(`(async () => {
    const esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
    const tirar = () => [...document.querySelectorAll("#comparar button")].find((b) => /^Tirar/.test(b.textContent));
    if (tirar()) { tirar().click(); await esp(150); }
    const c = document.querySelector("#busca-comparar"); if (!c) return { erro: "sem o campo Comparar" };
    for (let i = 0; i < 12; i++) {
      const campo = document.querySelector("#busca-comparar"); campo.focus(); campo.value = ${JSON.stringify(o.n)}; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(250);
      const bs = [...document.querySelectorAll("#comparar .sugestoes button")].filter((b) => b.textContent.includes(${JSON.stringify(o.n)}));
      if (i >= bs.length) return { erro: "a busca não achou" };
      bs[i].click(); await esp(250);
      const card = document.querySelector("#comparar"), a = card.querySelector(".acoes a");
      if (a && a.getAttribute("href").split("?")[0] === "/" + ${JSON.stringify(E[o.id])})
        return { linhas: [...card.querySelectorAll(".comp-tabela tbody tr")].map((tr) => [...tr.cells].map((x) => limpo(x.textContent))), notas: limpo([...card.querySelectorAll("p.nota")].map((x) => x.textContent).join(" ")) };
      if (!a) return { erro: "sem a tabela: " + limpo(card.textContent).slice(-120) };
      tirar().click(); await esp(150);
    }
    return { erro: "homônimos demais" };
  })()`);
  const id = `${k} ${p.id} x ${o.id}`;
  if (r.erro) { falhas.push(`${id}: ${r.erro}`); return null; }
  pares++; tabelas[id] = r;
  for (const [linha, a, b, dif] of r.linhas) {
    linhasVistas++;
    for (const [x, v] of [[p, a], [o, b]]) if ((v === "R$ 0" || v === "0") && !podeZero(x, k, linha)) falhas.push(`${id}: "${v}" sem dado publicado em ${linha} (${x.n})`);
    const texto = (v) => /^não /.test(v);
    if (linha === "Custo por mês") { if ((dif === "não se compara") !== (semGasto(p, k) !== semGasto(o, k))) falhas.push(`${id}: custo ${a} | ${b} | ${dif}`); }
    else if ((texto(a) || texto(b) || /diárias/.test(a) !== /diárias/.test(b)) && dif !== "não se compara") falhas.push(`${id}: diferença sem os dois valores em ${linha}: ${a} | ${b} | ${dif}`);
  }
  return r;
}

// --so=dep,sen: só esses tipos entre si (para uma conferência rápida)
const so = (process.argv.find((a) => a.startsWith("--so=")) || "").slice(5).split(",").filter(Boolean);
const lista = Object.entries(TIPOS).filter(([t]) => !so.length || so.includes(t)).map(([, p]) => p);
for (const p of lista) {
  // governador não tem a seção Comparar na própria página: entra só como "o outro"
  if (p.k === "g" || p.k === "t" || !p.per["2025"]) continue;
  await abrir(p, "2025");
  for (const o of lista) if (o.id !== p.id && o.per["2025"] && o.per["2025"].m > 0) await comparar(p, o, "2025");
}

// os casos do pedido, célula a célula
async function caso(pid, oid, k, quer, nota) {
  if (so.length) return;
  const p = porId.get(pid), o = porId.get(oid);
  await abrir(p, k);
  const r = await comparar(p, o, k);
  if (!r) return;
  for (const [linha, celulas] of Object.entries(quer)) {
    const l = r.linhas.find((x) => x[0].startsWith(linha));
    if (!l || celulas.some((c, i) => c !== null && (c instanceof RegExp ? !c.test(l[i + 1]) : l[i + 1] !== c))) falhas.push(`${k} ${pid} x ${oid}: ${linha} devia ser ${celulas.join(" | ")}: ${JSON.stringify(l)}`);
  }
  if (nota && !nota.test(r.notas)) falhas.push(`${k} ${pid} x ${oid}: nota: ${r.notas}`);
}
const NP = "não publicados", NA = "não se aplica", NC = "não se compara";
const verbaFederal = { Verba: [NA, /^R\$ [\d.]+$/, NC] };
await caso(TIPOS.presidente.id, TIPOS.estadual.id, "2025", verbaFederal);
await caso(TIPOS.vice.id, TIPOS.vereador.id, "2025", verbaFederal);
await caso(TIPOS.ministro.id, TIPOS.estadualMA.id, "2025", verbaFederal);
await caso("dep-204549", TIPOS.estadualSemVerba.id, "2025", { Gastos: [null, NP, NC], Custo: [null, null, NC] }, /não são publicados na fonte que lemos/);
await caso("dep-204549", TIPOS.vereadorFora.id, "2025", { Gastos: [null, NP, NC], Custo: [null, null, NC] });
await caso("jun-2104535", TIPOS.dep.id, "2025", { Cota: [NA, null, NC], "Equipe do": [NP, null, NC], "Pessoas na": [NP, null, NC], "Por pessoa": [NP, null, NC] });
await caso("jun-2104535", TIPOS.dep.id, "2026", { "Equipe do": [/^R\$ [\d.]+$/, null, null], "Pessoas na": [NP, null, NC], "Por pessoa": [NP, null, NC] });
await caso("jun-593253", TIPOS.dep.id, "2024", { Gastos: [/^R\$ [1-9]/, null, null], Cota: [NA, null, NC], "Equipe do": [NP, null, NC] });
await caso(TIPOS.dep.id, TIPOS.vereador.id, "2025", { Cota: [null, NA, NC], Verba: [NA, null, NC], "Equipe do": [null, NP, NC], "Pessoas na": [null, NP, NC] });
await caso(TIPOS.vereadorVitoria.id, TIPOS.dep.id, "2025", { Gastos: ["não há", null, NC], Custo: [null, null, /%/] });

await nav.fechar(); srv.kill();
const salvar = process.argv.find((a) => a.startsWith("--salvar="));
if (salvar) fs.writeFileSync(salvar.slice(9), JSON.stringify({ tipos: Object.fromEntries(Object.entries(TIPOS).map(([t, p]) => [p.id, t])), tabelas }, null, 1));
for (const f of falhas.slice(0, 40)) console.log("FALHOU " + f);
console.log(`${Object.keys(TIPOS).length} tipos, ${pares} pares, ${linhasVistas} linhas: ${falhas.length ? falhas.length + " falhas" : "sem falha"}.`);
process.exit(falhas.length ? 1 : 0);
