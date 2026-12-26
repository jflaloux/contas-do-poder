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
// os casos que já deram erro: gastos não lidos (RN, AC, AL, MT, Maceió, Recife), ex-ministro, prefeitura com salário de outro órgão, TSE e CNJ, governador (com viagens e em exercício),
// suplente de vereador
const CASOS = ["adjuto-dias", "adailton-cruz", "aldo-loureiro", "aderaldo-pinto", "marco-aurelio-filho", "eriberto-gabriel-a-medeiros", "joyce-trindade", "carmen-lucia-ministra-tse",
  "camilo-santana/senador", "tarcisio-de-freitas", "ricardo-couto", "edilson-damiao", "adilson-amadeu"];
for (const c of CASOS) if (html(c) && !amostra.includes(c)) amostra.push(c);
const cidades = ["alto-alegre-rr", "boa-vista-rr", "sao-paulo-sp", "campina-grande-pb", "vitoria-es", "guanambi-ba"].filter((c) => html(`cidade/${c}`));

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
    const h = html(c), est = linhasEstaticas(h);
    const pg = await abrir(c, "#contracheque .conta__resumo, #contracheque .total__valor");
    const vivo = await pg.avaliar(`[...document.querySelectorAll("#contracheque .item")].map((i) => [(i.querySelector(".item__nome") || {}).textContent || "", (i.querySelector(".item__valor") || {}).textContent || ""])`);
    const v = vivo.map(([n, x]) => [limpa(n).replace(/ ?detalhe$/, ""), limpa(x)]);
    if (est.length) {
      const falta = est.filter(([n, x]) => !v.some(([n2, x2]) => n2 === n && x2 === x));
      confere(`/${c}: as ${est.length} linhas do "Item por item" são as da página viva`, !falta.length, JSON.stringify(falta.slice(0, 3)) + " vivo: " + JSON.stringify(v.slice(0, 4)));
    }
    const semNota = (t) => t.replace(/\*.*$/, "").trim();
    const topo = limpa(h.match(/<p class="resumo-valor">([^<]*)<\/p>/)?.[1] || "");
    const topoVivo = limpa(await pg.avaliar(`(document.querySelector("#contracheque .resumo-valor") || {}).textContent || ""`));
    if (topo) confere(`/${c}: o número principal do HTML (${topo}) é o da página viva`, topo === semNota(topoVivo), `${topo} x ${topoVivo}`);
    // cada nota e aviso do HTML pronto está também na página viva (o HTML não diz mais nem diferente), e nenhuma linha diz R$ 0 sem dado
    const textoVivo = limpa(await pg.avaliar(`document.body.innerText`)).toLowerCase();
    const notas = [...(h.match(/<section class="bloco" id="notas-previa">[\s\S]*?<\/section>/) || [""])[0].matchAll(/<p class="(?:nota|aviso)[^"]*">([\s\S]*?)<\/p>/g)].map((m) => limpa(m[1].replace(/<[^>]+>/g, "")));
    const semNotaViva = notas.filter((n) => !textoVivo.replace(/↗/g, "").replace(/\s+/g, " ").includes(n.replace(/↗/g, "").trim().replace(/\s+/g, " ").slice(0, 120).toLowerCase()));
    confere(`/${c}: as ${notas.length} notas do HTML pronto estão na página viva`, !semNotaViva.length, JSON.stringify(semNotaViva.slice(0, 2)));
    confere(`/${c}: sem "Total por mês" ou "Custo por mês" de R$ 0 e sem linha de R$ 0 em gasto não lido`, !/(Total|Custo) por mês: R\$ 0\b/.test(limpa(h.replace(/<[^>]+>/g, " "))), "R$ 0 no HTML");
    await pg.fechar();
  }
  // os mesmos casos, só no HTML (sem o navegador)
  const txt = (c) => limpa(html(c).replace(/<script[\s\S]*?<\/script>/g, "").replace(/<[^>]+>/g, " "));
  for (const c of ["adjuto-dias", "adailton-cruz", "aldo-loureiro"]) if (html(c)) confere(`/${c}: gastos não lidos aparecem como "não publicados", não R$ 0`, /não publicados/.test(txt(c)) && !/R\$ 0 em gastos do mandato/.test(txt(c)), "R$ 0 em gastos");
  for (const c of ["camilo-santana/senador", "marco-aurelio-filho", "tarcisio-de-freitas", "carmen-lucia-ministra-tse"]) if (html(c)) confere(`/${c}: sem o bloco item por item (as notas dele não cabem no HTML)`, !/id="itens-previa"/.test(html(c)));
  // vale enquanto o governador em exercício do RJ é quem recebe pelo tribunal (até a posse de 06/01/2027)
  const rjG = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "governadores.json"), "utf8")).e.find((e) => e.uf === "RJ");
  const rjPosse = !!rjG.el && (process.env.GERAR_HOJE || new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date())) >= rjG.el.de;
  if (html("governador/rj") && !rjPosse) confere("/governador/rj e Ricardo Couto: governa o Rio de Janeiro, sem o nome ao lado do subsídio", /governa o Rio de Janeiro em exercício/.test(txt("governador/rj")) && !/governa do Rio/.test(txt("governador/rj")) && /o governador em exercício não recebe esse valor/.test(txt("governador/rj")) && !/governa do Rio/.test(txt("ricardo-couto")));
  confere("Quem governou: sem 'de São Paulo' nem 'do Rio de Janeiro' depois do verbo", !/Quem governou (de|do|da) /.test(txt("governador/sp") + txt("governador/rj")));
  const ba = html("cidades/ba"); confere("/cidades/ba marca as cidades de valor suspeito (Guanambi) como a página da cidade", /Guanambi[\s\S]{0,400}parece errado/.test(ba));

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
