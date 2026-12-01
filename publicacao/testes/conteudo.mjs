// O conteúdo no HTML pronto (gerar.mjs) é o mesmo que o app.js desenha depois: numa amostra de páginas de pessoa (um de cada tipo) e de cidade, cada linha do
// "Item por item, por mês" e cada número do topo da cidade que está no HTML tem de aparecer igual na página viva (nome e valor).
//
//   node publicacao/gerar.mjs && node publicacao/testes/conteudo.mjs
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { abrirNavegador, espera } from "./cdp.mjs";

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const PUBLICAR = path.join(RAIZ, "publicar");
const END = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "enderecos.json"), "utf8")).p;
let falhas = 0, total = 0;
const confere = (nome, ok, detalhe = "") => { total++; if (!ok) falhas++; console.log(`${ok ? "ok    " : "FALHOU"} ${nome}${ok ? "" : `  ← ${detalhe}`}`); };
const limpa = (t) => t.replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").replace(/&#39;/g, "'").replace(/&quot;/g, '"').replace(/ /g, " ").replace(/\s+/g, " ").trim();
const html = (c) => { const a = path.join(PUBLICAR, `${c}.html`); return fs.existsSync(a) ? fs.readFileSync(a, "utf8") : ""; };
// as linhas da tabela "Item por item" do HTML: [nome, valor]
const linhasEstaticas = (h) => { const m = h.match(/<section class="bloco" id="itens-previa">[\s\S]*?<\/section>/); if (!m) return []; return [...m[0].matchAll(/<tr><td>([\s\S]*?)<\/td><td class="num">([\s\S]*?)<\/td><\/tr>/g)].map(([, n, v]) => [limpa(n.replace(/<small[\s\S]*?<\/small>/g, "").replace(/<[^>]+>/g, "")), limpa(v.replace(/<[^>]+>/g, ""))]); };
const estatisticasEstaticas = (h) => [...h.matchAll(/<div class="estatistica"><span class="rotulo">([^<]*)<\/span><span class="estatistica__valor">([^<]*)<\/span>/g)].map(([, r, v]) => [limpa(r), limpa(v)]);

const prefixos = ["dep-", "dep-", "sen-", "exe-", "gov-", "est-", "est-", "ver-", "ver-", "pre-", "jud-"];
const usados = new Set(), amostra = [];
for (const pre of prefixos) { const id = Object.keys(END).find((i) => i.startsWith(pre) && !usados.has(i) && linhasEstaticas(html(END[i])).length); if (id) { usados.add(id); amostra.push(END[id]); } }
const cidades = ["alto-alegre-rr", "boa-vista-rr", "sao-paulo-sp", "campina-grande-pb", "vitoria-es"].filter((c) => html(`cidade/${c}`));

const PORTA = 9100 + Math.floor(Math.random() * 300);
const srv = spawn(process.execPath, [path.join(RAIZ, "publicacao", "servir.mjs")], { env: { ...process.env, PORT: String(PORTA) }, stdio: "ignore" });
const nav = await abrirNavegador();
try {
  await espera(1000);
  const abrir = async (caminho, sel) => {
    const pg = await nav.novaPagina();
    await pg.cmd("Page.enable"); await pg.cmd("Runtime.enable"); await pg.cmd("Network.enable");
    await pg.cmd("Network.setBlockedURLs", { urls: ["*googletagmanager.com*", "*google-analytics.com*"] });
    await pg.cmd("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
    await pg.cmd("Page.navigate", { url: `http://localhost:${PORTA}/${caminho}` });
    for (let i = 0; i < 120; i++) { await espera(250); if (await pg.avaliar(`!!document.querySelector(${JSON.stringify(sel)}) && !document.querySelector("#app .carregando")`).catch(() => false)) break; }
    await espera(600);
    return pg;
  };
  console.log(`-- Pessoas (${amostra.length}): cada linha do HTML pronto está na página viva, com o mesmo valor`);
  for (const c of amostra) {
    const est = linhasEstaticas(html(c));
    const pg = await abrir(c, "#contracheque .total__valor");
    const vivo = await pg.avaliar(`[...document.querySelectorAll("#contracheque .item")].map((i) => [(i.querySelector(".item__nome") || {}).textContent || "", (i.querySelector(".item__valor") || {}).textContent || ""])`);
    const v = vivo.map(([n, x]) => [limpa(n).replace(/ ?detalhe$/, ""), limpa(x)]);
    const falta = est.filter(([n, x]) => !v.some(([n2, x2]) => n2 === n && x2 === x));
    confere(`/${c}: as ${est.length} linhas do "Item por item" são as da página viva`, est.length > 0 && v.length > 0 && !falta.length, JSON.stringify(falta.slice(0, 3)) + " vivo: " + JSON.stringify(v.slice(0, 4)));
    const semNota = (t) => t.replace(/\*.*$/, "").trim();
    const topo = limpa(html(c).match(/<p class="resumo-valor">([^<]*)<\/p>/)?.[1] || "");
    const topoVivo = limpa(await pg.avaliar(`(document.querySelector("#contracheque .resumo-valor") || {}).textContent || ""`));
    confere(`/${c}: o número principal do HTML (${topo}) é o da página viva`, topo === semNota(topoVivo), `${topo} x ${topoVivo}`);
    await pg.fechar();
  }
  console.log(`\n-- Cidades (${cidades.length}): os números do topo do HTML pronto são os da página viva`);
  for (const c of cidades) {
    const est = estatisticasEstaticas(html(`cidade/${c}`));
    const pg = await abrir(`cidade/${c}`, "#cidade .estatistica");
    const vivo = (await pg.avaliar(`[...document.querySelectorAll("#cidade .estatistica")].map((e) => [(e.querySelector(".rotulo") || {}).textContent || "", (e.querySelector(".estatistica__valor") || {}).textContent || ""])`)).map(([r, v]) => [limpa(r), limpa(v)]);
    const falta = est.filter(([r, x]) => !vivo.some(([r2, x2]) => r2 === r && x2 === x));
    confere(`/cidade/${c}: ${est.length} números do HTML pronto, todos na página viva`, est.length > 0 && !falta.length, JSON.stringify(falta) + " vivo: " + JSON.stringify(vivo));
    await pg.fechar();
  }
} finally {
  await nav.fechar();
  srv.kill();
}
console.log(`\n${total - falhas} de ${total} conferências sem falha.`);
process.exit(falhas ? 1 : 0);
