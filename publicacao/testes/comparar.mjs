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
// quem não é titular de ano cheio: suplentes, sem mês de equipe ou de gasto, gasto só em parte. [pessoa, período]
const acha = (n, f) => { const p = todos.find((q) => q.n === n && f(q)); if (!p) { console.error("não achei " + n); process.exit(1); } return p; };
const EXTRAS = {
  cazeca: [acha("Fabiano Cazeca", (p) => p.per["2025"]), "2025"], augusta: [acha("Augusta Brito", (p) => p.per["2024"]), "2024"],
  bruno: [acha("Bruno Farias", (p) => p.k === "v"), "2026"], aderaldo: [acha("Aderaldo Pinto", (p) => p.per.leg), "leg"],
  carlos: [acha("Carlos Gomes", (p) => p.k === "d" && p.per["2024"]), "2024"], simone: [acha("Simone Tebet", (p) => p.per["2025"]), "2025"],
  // em exercício sem nota na cota (R$ 0 é o dado), estorno sem mês de gasto e verba toda por sair
  kajuru: [acha("Jorge Kajuru", (p) => p.k === "s"), "2025"], amom: [acha("Amom Mandel", (p) => p.k === "d"), "2023"],
  milton: [acha("Milton Vieira", (p) => p.k === "d"), "2024"], gahyva: [acha("FRED GAHYVA", (p) => p.k === "v"), "2026"],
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
// deputado federal ou senador em exercício: sem nota na cota, o R$ 0 é o dado publicado
const emExercicio = (x, r) => (x.k === "d" || x.k === "s") && !!r.mg && r.me >= r.m / 2;
// só dos dados: equipe exige mês de equipe (me); gastos, cota e verba exigem mês de gasto (mc), valor (estorno) ou exercício
const temGasto = (x, r) => r.mc > 0 || !!r.c || emExercicio(x, r);
function podeZero(x, k, linha) {
  const r = x.per[k] || {}, legis = x.k === "a" || x.k === "v", bolso = ["p", "g", "t"].includes(x.k), federal = x.k === "d" || x.k === "s";
  if (linha === "Vai para o bolso" || linha === "Custo por mês") return true;
  if (linha === "Jetons") return !bolso && !federal;
  if (linha.startsWith("Gastos")) return !semGasto(x, k) && temGasto(x, r);
  if (linha.startsWith("Cota")) return (federal || (x.k === "j" && r.me > 0)) && temGasto(x, r);
  if (linha.startsWith("Verba")) return legis && !semGasto(x, k) && temGasto(x, r);
  return r.me > 0 && (linha === "Equipe do gabinete" || !(r.e > 0));
}
// o que entra no custo, também pelos dados
function classe(x, k) {
  const r = x.per[k] || {}, legis = x.k === "a" || x.k === "v";
  if (semGasto(x, k)) return legis && r.c > 0 ? "parcial" : "salario";
  return temGasto(x, r) || (legis && casa(x).sem_verba) ? "completo" : "sem";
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
    const texto = (v) => /^não |^ainda não |^—$|^só parte/.test(v);
    if (linha === "Custo por mês") {
      const c1 = classe(p, k), c2 = classe(o, k);
      if ((dif !== "não se compara") !== (c1 === c2 && (c1 === "completo" || c1 === "salario"))) falhas.push(`${id}: custo (${c1} x ${c2}) ${a} | ${b} | ${dif}`);
    }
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
// os casos de quem não é titular de ano cheio, nos dois sentidos; e, no Legislativo, 2026 e o mandato inteiro (um tipo de cada, sem repetir os pares de 2025)
const tem = (p, k) => p.per[k] && p.per[k].m > 0, temSecao = (p) => p.k !== "g" && p.k !== "t";
const UM_DE_CADA = ["dep", "sen", "estadual", "estadualSemVerba", "vereador", "vereadorFora", "vereadorEquipe2"].map((t) => TIPOS[t]);
if (!so.length) {
  for (const [p, k] of Object.values(EXTRAS)) {
    const outros = [...UM_DE_CADA, TIPOS.ministro].filter((o) => o.id !== p.id && tem(o, k));
    if (temSecao(p) && tem(p, k)) { await abrir(p, k); for (const o of outros) await comparar(p, o, k); }
    for (const o of outros.slice(0, 3)) if (temSecao(o)) { await abrir(o, k); await comparar(o, p, k); }
  }
  for (const k of ["2026", "leg"]) for (const p of UM_DE_CADA) if (tem(p, k)) { await abrir(p, k); for (const o of UM_DE_CADA) if (o.id !== p.id && tem(o, k)) await comparar(p, o, k); }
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
await caso("dep-204549", TIPOS.estadualSemVerba.id, "2025", { Gastos: [null, NP, NC], Custo: [null, null, NC] }, /não foram lidos/);
await caso("dep-204549", TIPOS.vereadorFora.id, "2025", { Gastos: [null, NP, NC], Custo: [null, null, NC] });
await caso("jun-2104535", TIPOS.dep.id, "2025", { Cota: [NA, null, NC], "Equipe do": [NP, null, NC], "Pessoas na": [NP, null, NC], "Por pessoa": [NP, null, NC] });
await caso("jun-2104535", TIPOS.dep.id, "2026", { "Equipe do": [/^R\$ [\d.]+$/, null, null], "Pessoas na": [NP, null, NC], "Por pessoa": [NP, null, NC] });
await caso("jun-593253", TIPOS.dep.id, "2024", { Gastos: [/^R\$ [1-9]/, null, null], Cota: [NA, null, NC], "Equipe do": [NP, null, NC] });
await caso(TIPOS.dep.id, TIPOS.vereador.id, "2025", { Cota: [null, NA, NC], Verba: [NA, null, NC], "Equipe do": [null, NP, NC], "Pessoas na": [null, NP, NC] });
await caso(TIPOS.vereadorVitoria.id, TIPOS.dep.id, "2025", { Gastos: ["não há", null, NC], Custo: [null, null, /%/] });

const NJ = [NA, null, NC];
// quem teve os dois cargos aparece na busca do Comparar pela página conjunta, não pela do ministério: o caso pega quem só foi ministro
const comJetons = um((p, r) => p.k === "e" && r.cats.jetons > 0 && !porId.has(p.id.replace("exe-", "jun-")));
await caso(TIPOS.dep.id, comJetons.id, "2025", { Jetons: NJ });
await caso(EXTRAS.bruno[0].id, TIPOS.vereador.id, "2026", { Gastos: ["ainda não publicados", null, NC], Custo: [null, null, NC] }, /ainda não publicou/);
await caso(EXTRAS.kajuru[0].id, TIPOS.dep.id, "2025", { Cota: [/^R\$\s0$/, null, null], Custo: [null, null, /%/] });
await caso(TIPOS.vereadorEquipe2.id, TIPOS.vereador.id, "leg", { Gastos: ["só parte do período", null, NC], Custo: [null, null, NC] }, /só parte do período/);
await nav.fechar(); srv.kill();
const salvar = process.argv.find((a) => a.startsWith("--salvar="));
if (salvar) fs.writeFileSync(salvar.slice(9), JSON.stringify({ tipos: Object.fromEntries(Object.entries(TIPOS).map(([t, p]) => [p.id, t])), tabelas }, null, 1));
for (const f of falhas.slice(0, 40)) console.log("FALHOU " + f);
console.log(`${Object.keys(TIPOS).length} tipos, ${pares} pares, ${linhasVistas} linhas: ${falhas.length ? falhas.length + " falhas" : "sem falha"}.`);
process.exit(falhas.length ? 1 : 0);
