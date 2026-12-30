// Testes das REGRAS de cálculo com casos inventados e de CONCORDÂNCIA entre o que o site mostra em cada lugar.
// A regra do pagamento único (a ajuda de custo de deputado e senador sai do "por mês", da posição e do ranking) existe em dois códigos: o app.js
// (a página viva, o ranking e o Comparar) e o gerar.mjs (o HTML pronto de cada página). Este teste confere que dão o MESMO número, e o número certo.
//
//   node publicacao/testes/regras.mjs
//
// 1) Concordância no site de verdade (só Node): para cada deputado, senador e "tudo junto" com página, o valor do topo do HTML pronto
//    (publicar/<endereço>.html) é o que a regra manda (conta feita aqui, de outro jeito, com os números de site/dados/dados.json). Precisa do build.
// 1b) Textos com contagens e coberturas (index.html): o que está escrito é o que os dados dizem.
// 2) Casos inventados (Chrome): um build à parte (GERAR_SAIDA/GERAR_DADOS, sem tocar em publicar/) com deputados e um senador inventados: poucos meses
//    (2 e 3), pagamento único com e sem o mês na fonte, devolução (valor negativo) e mais um "tudo junto" de verdade; em cada um, o HTML pronto, a
//    página, o ranking e o Comparar dizem o mesmo número, que é o da conta feita aqui.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import http from "node:http";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { abrirNavegador, espera } from "./cdp.mjs";
import { COM_VERSAO, versao, versionar } from "../versao.mjs";
import { resumo } from "../lastmod.mjs";

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const SITE = path.join(RAIZ, "site");
const lerDados = (a) => JSON.parse(fs.readFileSync(path.join(SITE, "dados", a), "utf8"));
// quem está no cargo na data do build (a posse de 06/01/2027 troca pelo bloco "el"): o do RJ de hoje não recebe o subsídio do cargo, e o de RR está em exercício
const noCargoNaData = (uf) => { const e = lerDados("governadores.json").e.find((x) => x.uf === uf), d = process.env.GERAR_HOJE || new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date()); return e.el && d >= e.el.de ? e.el : e; };
const rjRecebe = !!noCargoNaData("RJ").recebe, rrEmExercicio = !!noCargoNaData("RR").gov.ex;
let falhas = 0, total = 0;
const confere = (nome, ok, detalhe = "") => { total++; if (!ok) falhas++; console.log(`${ok ? "ok    " : "FALHOU"} ${nome}${ok ? "" : `  ← ${detalhe}`}`); };
const digitos = (t) => String(t || "").replace(/[^0-9-]/g, "");

// ------------------------------------------------------------------ a conta, feita aqui de outro jeito (nada de importar o app.js)
const UNICO_DE = { d: ["ajuda_de_custo"], s: ["ajuda_de_custo"], v: ["pagamento_unico"] };
const anoPadrao = (p) => (p.per["2025"] && p.per["2025"].m >= 1 ? "2025" : Object.keys(p.per).filter((a) => a !== "leg" && p.per[a] && p.per[a].m > 0).sort().pop());
// o que sai do "por mês": a ajuda de custo do parlamentar (em "tudo junto", a do mandato, que é o 2º cargo)
function unicoDe(p, k, porId) {
  const q = p.k === "j" ? porId.get(((p.cg || [])[1] || {}).id) : p;
  const cats = q && q.per[k] ? q.per[k].cats || {} : {};
  return q && UNICO_DE[q.k] ? UNICO_DE[q.k].reduce((s, c) => s + (cats[c] || 0), 0) : 0;
}
// meses que o Congresso ainda lança (mgf, mcf) e o valor deles (gf, cf): ficam no total e fora da média
const custoMes = (p, k, porId) => { const r = p.per[k], mg = r.mg - (r.mgf || 0), mc = r.mc - (r.mcf || 0); return (mg ? (r.g - (r.gf || 0) - (r.gfv || 0) - unicoDe(p, k, porId)) / mg : 0) + (mc ? (r.c - (r.cf || 0) - (r.cfv || 0)) / mc : 0); };

// ------------------------------------------------------------------ 1) o HTML pronto do site de verdade
console.log("-- O HTML pronto (gerar.mjs) segue a regra em todas as páginas de deputado, senador e \"tudo junto\"");
const PUBLICAR = process.env.PUBLICAR_DIR ? path.resolve(process.env.PUBLICAR_DIR) : path.join(RAIZ, "publicar"); // PUBLICAR_DIR: um build à parte (GERAR_SAIDA), sem tocar em publicar/
if (!fs.existsSync(path.join(PUBLICAR, "index.html"))) { console.log("publicar/ não existe: rode antes node publicacao/gerar.mjs"); process.exit(1); }
// onde a frase "Ganha mais que X%" não pode sair, sobre todas as pessoas do site gerado (sem navegador)
const comp = spawnSync(process.execPath, [path.join(RAIZ, "publicacao", "testes", "comparacao.mjs")], { encoding: "utf8" });
confere("comparação com quem trabalha: só sobre o salário inteiro (comparacao.mjs)", comp.status === 0, (comp.stdout || comp.stderr || "").trim().slice(0, 1500));
{
  const D = lerDados("dados.json"), END = lerDados("enderecos.json").p, porId = new Map(D.p.map((p) => [p.id, p]));
  let n = 0, comUnico = 0; const erradas = [];
  for (const p of D.p) {
    if (!["d", "s", "j"].includes(p.k) || !END[p.id]) continue;
    const k = anoPadrao(p); if (!k) continue;
    const arq = path.join(PUBLICAR, `${END[p.id]}.html`);
    if (!fs.existsSync(arq)) { erradas.push(`${p.id}: sem ${END[p.id]}.html`); continue; }
    const html = fs.readFileSync(arq, "utf8");
    const escrito = (/<p class="resumo-valor(?: resumo-valor--texto)?">([^<]*)<\/p>/.exec(html) || [])[1];
    const fech = !!p.per[k].mgf && p.per[k].mg === p.per[k].mgf; // o bolso só tem meses em lançamento: texto, nunca um número
    const mostrado = fech ? escrito : digitos(escrito), esperado = fech ? "em fechamento" : String(Math.round(custoMes(p, k, porId)));
    n++; if (unicoDe(p, k, porId)) comUnico++;
    if (mostrado !== esperado) erradas.push(`${p.id} (${p.n}, ${k}): HTML ${mostrado} x conta ${esperado}`);
  }
  confere(`o valor do topo do HTML pronto é o da regra em ${n} páginas (${comUnico} com pagamento único no período padrão)`, erradas.length === 0 && n > 600, `${erradas.length} diferentes: ${erradas.slice(0, 4).join(" | ")}`);
  // a tabela de quem tem pagamento único tem de ser a MESMA nos dois códigos
  const tabApp = /const UNICOS = (\{[^}]*\});/.exec(fs.readFileSync(path.join(SITE, "app.js"), "utf8")), tabGerar = /const UNICOS = (\{[^}]*\});/.exec(fs.readFileSync(path.join(RAIZ, "publicacao", "gerar.mjs"), "utf8"));
  const norm = (m) => m && JSON.stringify(Function(`return ${m[1]}`)());
  confere("a tabela UNICOS é a mesma no app.js e no gerar.mjs", !!tabApp && !!tabGerar && norm(tabApp) === norm(tabGerar), `${tabApp && tabApp[1]} x ${tabGerar && tabGerar[1]}`);
}

// ------------------------------------------------------------------ 1a) versão no endereço dos arquivos que mudam com o site
console.log("\n-- Toda página pronta pede o código, o ícone e a imagem pela versão do arquivo publicado");
{
  const v = Object.fromEntries(COM_VERSAO.map((a) => [a, versao(path.join(PUBLICAR, a))]));
  const paginasProntas = (d) => fs.readdirSync(d, { withFileTypes: true }).flatMap((e) => (e.isDirectory() ? paginasProntas(path.join(d, e.name)) : e.name.endsWith(".html") ? [path.join(d, e.name)] : []));
  const erradas = [], todas = paginasProntas(PUBLICAR);
  for (const arq of todas) {
    const html = fs.readFileSync(arq, "utf8"), vistos = new Set();
    for (const [, a, q] of html.matchAll(/(?:href|src|content)="(?:https:\/\/contasdopoder\.com)?\/(app\.js|estilo\.css|favicon\.svg|og\.png)(\?[^"]*)?"/g)) { vistos.add(a); if (q !== `?v=${v[a]}`) erradas.push(`${path.relative(PUBLICAR, arq)}: ${a}${q || " sem versão"}`); }
    if (!vistos.has("app.js") || !vistos.has("estilo.css")) erradas.push(`${path.relative(PUBLICAR, arq)}: não pede o app.js ou o estilo.css`);
  }
  confere(`as ${todas.length} páginas prontas apontam para a versão de ${COM_VERSAO.join(", ")}`, todas.length > 600 && erradas.length === 0, `${erradas.length}: ${erradas.slice(0, 4).join(" | ")}`);
  const pasta = fs.mkdtempSync(path.join(os.tmpdir(), "versao-"));
  for (const a of COM_VERSAO) fs.writeFileSync(path.join(pasta, a), a);
  const molde = '<link href="/estilo.css"><script src="/app.js"></script><meta content="https://contasdopoder.com/og.png">';
  const antes = versionar(pasta)(molde);
  fs.writeFileSync(path.join(pasta, "app.js"), "outro código");
  const depois = versionar(pasta)(molde);
  fs.rmSync(pasta, { recursive: true, force: true });
  const pedido = (h, a) => (new RegExp(`${a.replace(".", "\\.")}\\?v=([0-9a-f]{10})"`).exec(h) || [])[1];
  confere("quando o arquivo muda, só o endereço dele muda", !!pedido(antes, "app.js") && pedido(antes, "app.js") !== pedido(depois, "app.js") && pedido(antes, "estilo.css") === pedido(depois, "estilo.css") && pedido(antes, "og.png") === pedido(depois, "og.png"), JSON.stringify([antes, depois]));
}

// ------------------------------------------------------------------ 1b) textos do index.html que dependem dos dados
console.log("\n-- Textos com contagens e coberturas: o que está escrito é o que os dados dizem");
{
  // os textos com contagens saíram da página inicial: ficam em /entenda e /fontes (desde a separação dessas páginas)
  const html = ["index", "entenda", "fontes"].map((n) => { try { return fs.readFileSync(path.join(PUBLICAR, `${n}.html`), "utf8"); } catch { return ""; } }).join("\n");
  const spans = [...html.matchAll(/<span data-dado="([a-z0-9-]+)">([^<]*)<\/span>/g)].map((m) => [m[1], m[2].replace(/&amp;/g, "&")]);
  const valor = (k) => (spans.find(([c]) => c === k) || [])[1];
  const nomes = (t) => String(t || "").split(/, | e /).filter(Boolean);
  const nomesMeta = (arq) => Object.values(lerDados(arq).meta.cidades).map((c) => c.n).filter(Boolean);
  const MUN = lerDados("municipios.json").m, GOV = lerDados("governadores.json").e;
  const mesmos = (a, b) => JSON.stringify([...a].sort()) === JSON.stringify([...b].sort());
  confere("o número de câmaras no texto é o de municipios.json", valor("n-cidades") === MUN.length.toLocaleString("pt-BR"), `${valor("n-cidades")} x ${MUN.length}`);
  confere("o número de vereadores no texto é o da soma de municipios.json (em milhares)", valor("n-vereadores") === `${Math.round(MUN.reduce((t, r) => t + (r[5] || 0), 0) / 1000)} mil`, valor("n-vereadores"));
  const cam = nomesMeta("camaras.json").filter((n) => n !== "São Paulo"), pre = nomesMeta("prefeituras.json");
  confere("as capitais com vereador por vereador (fora São Paulo) são as de camaras.json, e o número por extenso bate", mesmos(nomes(valor("capitais-camaras")), cam) && valor("n-capitais-camaras") === ["", "uma", "duas", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze", "treze", "catorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove", "vinte"][cam.length], `${valor("capitais-camaras")} (${valor("n-capitais-camaras")}) x ${cam.length}`);
  confere("as capitais com Prefeitura são as de prefeituras.json, e o número por extenso bate", mesmos(nomes(valor("capitais-prefeituras")), pre) && valor("n-capitais-prefeituras") === ["", "uma", "duas", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze"][pre.length], `${valor("capitais-prefeituras")} (${valor("n-capitais-prefeituras")}) x ${pre.length}`);
  const semFolha = GOV.filter((e) => !(e.m && e.m.length)).map((e) => e.uf);
  confere("os estados com a folha mês a mês são os de governadores.json (número e quem fica de fora)", valor("n-folha") === String(GOV.length - semFolha.length) && mesmos(nomes(valor("sem-folha")), semFolha.map((u) => ({ AP: "Amapá", MT: "Mato Grosso", TO: "Tocantins" })[u] || u)), `${valor("n-folha")}; fora: ${valor("sem-folha")} x ${semFolha}`);
  const comViag = GOV.filter((e) => e.vgf).map((e) => e.uf);
  confere("os estados com viagens no texto (Como calculamos) são os que têm vgf em governadores.json, e o número por extenso bate", mesmos(nomes(valor("viagens-gov")), comViag.map((u) => ({ AM: "Amazonas", BA: "Bahia", DF: "Distrito Federal", ES: "Espírito Santo", MG: "Minas Gerais", PB: "Paraíba", RS: "Rio Grande do Sul", SP: "São Paulo", SE: "Sergipe" })[u] || u)) && valor("n-viagens-gov") === ["", "uma", "duas", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez"][comViag.length], `${valor("n-viagens-gov")}; ${valor("viagens-gov")} x ${comViag}`);
  // o interior: o texto fixo fala em "Paraíba e Ceará" (valor por pessoa); o resto (ES, PE, RJ) vem da pasta interior-cargo/
  const lista = (pasta) => fs.readdirSync(path.join(SITE, "dados", pasta)).filter((a) => /^[a-z]{2}\.json$/.test(a)).map((a) => a.slice(0, 2).toUpperCase());
  confere("o texto fixo \"Na Paraíba e no Ceará\" (valor por pessoa) ainda é verdade: só PB e CE em interior/", mesmos(lista("interior"), ["PB", "CE"]), lista("interior").join(","));
  const cargo = lista("interior-cargo"), nomeUF = { ES: "Espírito Santo", PE: "Pernambuco", RJ: "Rio de Janeiro" };
  confere("os estados \"por cargo\" do texto são os de interior-cargo/", cargo.every((u) => (valor("interior-cargo-estados") || "").includes(nomeUF[u] || "?")) && nomes(valor("interior-cargo-estados")).length === cargo.length, `${valor("interior-cargo-estados")} x ${cargo}`);
  const CHAVES = ["n-cidades", "n-vereadores", "n-capitais-camaras", "capitais-camaras", "n-capitais-prefeituras", "capitais-prefeituras", "n-folha", "sem-folha", "n-viagens-gov", "viagens-gov", "interior-cargo-estados", "interior-cargo-estados-baixo", "verba-fora"];
  confere("todo <span data-dado> do index.html é uma chave que o gerar.mjs calcula (nenhum ficou só com o valor de reserva, sem conferência)", spans.every(([c]) => CHAVES.includes(c)) && CHAVES.every((c) => spans.some(([k]) => k === c) || c === "verba-fora"), spans.map(([c]) => c).join(","));
  // a página "Para a imprensa": pronta no HTML (sem JavaScript), com os links, a licença e o modelo de citação, e sem nome de pessoa nem o usuário do GitHub
  const imprensa = fs.existsSync(path.join(PUBLICAR, "imprensa.html")) ? fs.readFileSync(path.join(PUBLICAR, "imprensa.html"), "utf8") : "";
  const miolo = (/<section class="bloco" id="imprensa"[\s\S]*?<\/section>/.exec(imprensa) || [""])[0]; // só a página (o resto é o modelo comum, com o rodapé e as fontes)
  confere("/imprensa existe no HTML pronto, com os quatro links, a licença, o modelo de citação e o contato", ["/sobre", "/atualizacao", "/correcoes", "/dados-abertos"].every((l) => miolo.includes(`href="${l}"`)) && /CC BY 4\.0/.test(miolo) && /consultado em &lt;data&gt;/.test(miolo) && /mailto:contato@contasdopoder\.com/.test(miolo), imprensa ? "faltam links ou texto" : "imprensa.html não existe");
  confere("/imprensa não tem o nome de ninguém nem o usuário do GitHub", imprensa !== "" && !/Laloux|Jean-François|jflaloux|github\.com/i.test(miolo), "achei nome ou github");
  confere("a /imprensa está ligada no rodapé de toda página e na /sobre", /href="\/imprensa"/.test(html) && /href="\/imprensa"/.test(fs.readFileSync(path.join(PUBLICAR, "sobre.html"), "utf8")), "sem o link");
  // texto velho que já foi corrigido: não pode voltar
  const dadosAbertos = fs.readFileSync(path.join(PUBLICAR, "dados-abertos.html"), "utf8");
  confere("a descrição de judiciario.json não diz mais que está fora das páginas do site", !/fora das páginas do site/.test(dadosAbertos) && !/fora das páginas do site/.test(html), "ainda tem o texto velho");
  // A pendência da verba das Câmaras (Recife e Maceió: `verba_fora`): confere a cobertura que existe DE VERDADE (as despesas dos vereadores), e não o limite
  // legal da verba (`verba_mes`, que existe mesmo quando as despesas faltam: foi assim que a pendência do Recife saiu por engano em 04/10/2026).
  {
    const CAMS = lerDados("camaras.json"), ver = CAMS.p.filter((p) => p.k === "v");
    const gastoDe = (cod) => ver.filter((p) => String(p.cid) === String(cod)).filter((p) => Object.entries(p.per).some(([a, r]) => a !== "leg" && (r.c || 0) > 0)).length;
    const fora = Object.entries(CAMS.meta.cidades).filter(([, c]) => (c.verba_fora || []).length);
    const pend = (/<li id="pendencia-verba">[\s\S]*?<\/li>/.exec(html) || [""])[0];
    confere(`a pendência da verba está na página inicial quando alguma Câmara tem verba fora (${fora.map(([, c]) => c.n).join(", ") || "nenhuma"}) e some quando nenhuma tem`, (fora.length > 0) === (pend !== ""), `${fora.length} cidades, pendência ${pend ? "presente" : "ausente"}`);
    confere("a pendência diz o nome de cada Câmara e os anos que ficam de fora", fora.every(([, c]) => pend.includes(c.n) && c.verba_fora.every((a) => pend.includes(a))), pend.slice(0, 200));
    confere("e é verdade: nessas cidades NENHUM vereador tem despesa (c) nos anos de fora (a verba existe só como limite)", fora.every(([cod, c]) => ver.filter((p) => String(p.cid) === cod).every((p) => c.verba_fora.every((a) => !((p.per[a] || {}).c > 0)))), fora.map(([cod, c]) => `${c.n}: ${gastoDe(cod)} com despesa`).join("; "));
    const semAviso = Object.entries(CAMS.meta.cidades).filter(([cod, c]) => c.verba_nome && !(c.verba_fora || []).length && gastoDe(cod) === 0);
    confere("e o contrário: cidade que tem verba (verba_nome) e nenhum vereador com despesa, mas sem verba_fora, não pode existir (seria uma falta sem aviso)", semAviso.length === 0, semAviso.map(([, c]) => c.n).join(", "));
  }
}

// ------------------------------------------------------------------ 1c) o termo da busca sem resultado que vai ao Google Analytics
console.log("\n-- Busca sem resultado: só nome vai ao Analytics (lista branca termoMedivel, lida do app.js)");
{
  const fonte = fs.readFileSync(path.join(SITE, "app.js"), "utf8");
  const sem = /  const semAcento = [^\n]*\n/.exec(fonte), fn = /  function termoMedivel\(valor\) \{[\s\S]*?\n  \}\n/.exec(fonte);
  confere("o app.js tem semAcento e termoMedivel (o teste os lê de lá)", !!sem && !!fn, "não achei no app.js");
  if (sem && fn) {
    const termoMedivel = new Function(`${sem[0]}${fn[0]} return termoMedivel;`)();
    const passa = [["São José dos Campos", "sao jose dos campos"], ["d'Ávila", "d'avila"], ["Dr. João", "dr. joao"], ["  Maria   da  Penha ", "maria da penha"],
      ["Ana-Maria d’Ávila", "ana-maria d’avila"], ["Luiz Inácio Lula da Silva", "luiz inacio lula da silva"], ["Santa Rita do Passa Quatro", "santa rita do passa quatro"],
      ["abcdefghij ".repeat(4) + "abcdef", "abcdefghij ".repeat(4) + "abcdef"] /* 50 caracteres */, ["um dois tres quatro cinco seis", "um dois tres quatro cinco seis"] /* 6 palavras */];
    const barra = ["123.456.789-00", "12345678900", "12 34 56 78 90 1", "1.2.3.4.5.6.7.8.9.0.1", "11 9 8765 4321", "fulano@gmail.com", "https://exemplo.com/a", "joao 13", "lula 2026",
      "", "  ", "x", "ze", "123", ".ana", "-ana", "a".repeat(26), "um dois tres quatro cinco seis sete" /* 7 palavras */, "abcdefghij ".repeat(4) + "abcdefg" /* 51 caracteres */,
      "meu cpf é um dois três quatro cinco seis sete oito nove zero um", "rua das flores quinhentos e vinte tres apto trinta", "ana/maria", "ana_maria", "ana, maria", "ana\nmaria?"];
    const erradosPassa = passa.filter(([e, s]) => termoMedivel(e) !== s).map(([e, s]) => `${JSON.stringify(e)} devia dar ${JSON.stringify(s)} e deu ${JSON.stringify(termoMedivel(e))}`);
    confere(`os ${passa.length} termos que têm cara de nome passam, sem acento e em minúsculas`, erradosPassa.length === 0, erradosPassa.join(" | "));
    const erradosBarra = barra.filter((e) => termoMedivel(e) !== null).map((e) => `${JSON.stringify(e)} passou como ${JSON.stringify(termoMedivel(e))}`);
    confere(`os ${barra.length} termos com número, e-mail, endereço, texto longo, curto ou comprido demais não vão (e não são cortados)`, erradosBarra.length === 0, erradosBarra.join(" | "));
    confere("enviarBuscaVazia usa termoMedivel e não corta o texto (sem slice, sem a regra antiga)", /termoMedivel\(buscaPendente\)/.test(fonte) && !/@\|\\d\{3\}/.test(fonte), "o envio não passa pelo filtro");
  }
}

// ------------------------------------------------------------------ 1c2) a busca tolerante: grafia parecida, cargo no feminino, "prefeitura de caj"
console.log("\n-- Busca tolerante (funções puras entre BUSCA-INICIO e BUSCA-FIM do app.js, com os nomes reais de site/dados)");
{
  const fonte = fs.readFileSync(path.join(SITE, "app.js"), "utf8");
  const sem = /  const semAcento = [^\n]*\n/.exec(fonte), i = fonte.indexOf("// BUSCA-INICIO"), f = fonte.indexOf("// BUSCA-FIM");
  confere("o app.js tem semAcento e o bloco da busca tolerante (o teste os lê de lá)", !!sem && i > 0 && f > i, "não achei no app.js");
  if (sem && i > 0 && f > i) {
    const { termosBusca, nomeBuscadoDaCidade, chaveFonetica, distanciaNome } = new Function(`${sem[0]}${fonte.slice(i, f)} return { termosBusca, nomeBuscadoDaCidade, chaveFonetica, distanciaNome };`)();
    const igual = (a, b) => JSON.stringify(a) === JSON.stringify(b);
    const t1 = [["Prefeita Beri", ["prefeit", "beri"]], ["alexandre de moraes", ["alexandre", "moraes"]], ["Deputada  Federal", ["deputad", "federal"]], ["de da", ["de", "da"]], ["Governo do Pará", ["governo", "para"]]];
    const e1 = t1.filter(([e, s]) => !igual(termosBusca(e), s)).map(([e, s]) => `${e}: deu ${JSON.stringify(termosBusca(e))}`);
    confere(`termosBusca: sem acento, mesma raiz do cargo no feminino, sem "de/da/do" (${t1.length} casos)`, e1.length === 0, e1.join(" | "));
    const t2 = [["prefeitura de caj", "caj"], ["Prefeita Beri", "beri"], ["Câmara Municipal de São Paulo", "sao paulo"], ["cachoeiro de itapemirim", "cachoeiro de itapemirim"], ["vereadores", ""]];
    const e2 = t2.filter(([e, s]) => nomeBuscadoDaCidade(e) !== s).map(([e, s]) => `${e}: deu ${JSON.stringify(nomeBuscadoDaCidade(e))}`);
    confere(`nomeBuscadoDaCidade: só o nome da cidade, sem a palavra do cargo (${t2.length} casos)`, e2.length === 0, e2.join(" | "));
    const t3 = [["nikolas", "nicolas"], ["thiago", "tiago"], ["wellington", "vellington"], ["talyta", "talita"], ["phelipe", "felipe"], ["jesus", "jezus"], ["aleksandre", "alecsandre"]];
    const e3 = t3.filter(([a, b]) => chaveFonetica(a) !== chaveFonetica(b)).map(([a, b]) => `${a} e ${b} deviam ter a mesma chave`);
    confere(`chaveFonetica: grafias que soam igual têm a mesma chave (${t3.length} pares)`, e3.length === 0, e3.join(" | "));
    // com os nomes reais: quem a pessoa quis dizer aparece, e o que não parece com ninguém não traz ninguém
    const nomes = new Map();
    for (const a of ["dados.json", "assembleias.json", "governadores.json", "judiciario.json", "camaras.json"]) for (const p of lerDados(a).p || []) if (p.n) nomes.set(p.id, p);
    const acha = (q) => { const t = termosBusca(q).map(chaveFonetica); return [...nomes.values()].filter((p) => distanciaNome(t, chaveFonetica(`${p.n} ${p.nc || ""}`).split(/\s+/).filter(Boolean)) < Infinity).map((p) => p.n); };
    const quis = [["Nicolas Ferreira", "Nikolas Ferreira"], ["nicolai", "Nikolas Ferreira"], ["Taly", "Talíria Petrone"], ["Gisa", "Gisela Simona"], ["alexandre de moa", "Alexandre de Moraes"], ["Bolsonaru", "Flávio Bolsonaro"],
      ["Tabata Amara", "Tabata Amaral"], ["Fernando Hadad", "Fernando Haddad"], ["Wellington Fagundis", "Wellington Fagundes"]];
    const e4 = quis.filter(([q, n]) => !acha(q).includes(n)).map(([q, n]) => `${q} devia achar ${n}`);
    confere(`nomes de grafia parecida achados com os nomes reais (${quis.length} casos)`, e4.length === 0, e4.join(" | "));
    const nada = ["Zzqx Kwvy", "joel bolsonaro", "123 456", "qwxz"].filter((q) => acha(q).length);
    confere("o que não parece com nome nenhum não traz ninguém", nada.length === 0, nada.map((q) => `${q}: ${acha(q).slice(0, 3).join(", ")}`).join(" | "));
    const muitos = ["lula", "ana", "silva", "maria"].filter((q) => acha(q).length > 400);
    confere("nome comum não vira uma lista sem fim (o app mostra só 5, mais perto primeiro)", muitos.length === 0, muitos.join(", "));
  }
}

// ------------------------------------------------------------------ 1d) o HTML pronto de vereador de Câmara sem a verba lida
console.log("\n-- Câmara sem a verba na fonte que lemos: o HTML pronto diz \"não publicados\" (a mesma regra do app.js)");
{
  const END = lerDados("enderecos.json").p, CAMS = lerDados("camaras.json");
  const html = (id) => { const arq = path.join(PUBLICAR, `${END[id]}.html`); return fs.existsSync(arq) ? fs.readFileSync(arq, "utf8") : ""; };
  const primeiroDe = (cod) => CAMS.p.find((p) => p.k === "v" && String(p.cid) === String(cod) && END[p.id]);
  const nao = Object.entries(CAMS.meta.cidades).filter(([, c]) => !c.verba_nome && !c.sem_verba).map(([cod]) => cod);
  const com = Object.entries(CAMS.meta.cidades).filter(([, c]) => c.verba_nome && !(c.verba_fora || []).length).map(([cod]) => cod);
  // verba_fora: o ano que a verba deixou de fora (Maceió em 2025 e 2026, Recife em 2026): nesse período a página diz "não publicados", nunca R$ 0
  const fora = Object.entries(CAMS.meta.cidades).filter(([, c]) => (c.verba_fora || []).includes("2025")).map(([cod]) => cod);
  const erradas = [];
  for (const cod of nao) { const p = primeiroDe(cod), h = p ? html(p.id) : "";
    if (!/resumo-parte--texto"><strong>não publicados<\/strong>/.test(h) || !/Os gastos do mandato não aparecem na fonte que lemos/.test(h) || /em gastos do mandato<\/span>/.test(h)) erradas.push(`${CAMS.meta.cidades[cod].n}: o topo do HTML pronto não diz não publicados`); }
  for (const cod of com) { const p = primeiroDe(cod), h = p ? html(p.id) : "";
    if (/resumo-parte--texto/.test(h)) erradas.push(`${CAMS.meta.cidades[cod].n}: tem verba e o HTML pronto diz não publicados`); }
  for (const cod of fora) { const p = primeiroDe(cod), h = p ? html(p.id) : "";
    if (!/resumo-parte--texto"><strong>não publicados<\/strong>/.test(h) || /em gastos do mandato<\/span>/.test(h) || /R\$ 0 em/.test(h)) erradas.push(`${CAMS.meta.cidades[cod].n}: a verba de 2025 está de fora e o HTML pronto não diz não publicados`); }
  confere(`o HTML pronto de ${nao.map((c) => CAMS.meta.cidades[c].n).join(" e ") || "nenhuma cidade"} (sem a verba lida) diz "não publicados", e o das ${com.length} cidades com verba não`, nao.length >= 2 && erradas.length === 0, erradas.join(" | "));
}

// ------------------------------------------------------------------ 1e) pagamento único de vereador: o HTML pronto e a regra dizem o mesmo número
console.log("\n-- Pagamento único de vereador (Vitória e Cuiabá): fora do por mês, no HTML pronto");
{
  const END = lerDados("enderecos.json").p, CAMS = lerDados("camaras.json");
  const com = CAMS.p.filter((p) => p.k === "v" && p.un && p.un.length && END[p.id]);
  const erradas = [];
  for (const p of com) {
    const kPadrao = p.per["2025"] && p.per["2025"].m >= 1 ? "2025" : "2026";
    const r = p.per[kPadrao]; if (!r) continue;
    const esperado = String(Math.round((r.mg ? (r.g - unicoDe(p, kPadrao, new Map())) / r.mg : 0) + (r.mc ? r.c / r.mc : 0)));
    const arq = path.join(PUBLICAR, `${END[p.id]}.html`); if (!fs.existsSync(arq)) { erradas.push(`${p.id}: sem HTML pronto`); continue; }
    const mostrado = digitos((/<p class="resumo-valor(?: resumo-valor--texto)?">([^<]*)<\/p>/.exec(fs.readFileSync(arq, "utf8")) || [])[1]);
    if (mostrado !== esperado) erradas.push(`${p.n} (${kPadrao}): HTML ${mostrado} x conta ${esperado}`);
  }
  confere(`o valor do topo do HTML pronto dos ${com.length} vereadores com pagamento único é o da regra (sem o pagamento)`, com.length >= 16 && erradas.length === 0, erradas.slice(0, 4).join(" | "));
  const A = CAMS.p.find((p) => p.id === "ver-3205309-80002283949"), U = A && A.un && A.un[0];
  confere("Armandinho Fontoura: o pagamento único é o que a imprensa noticiou (R$ 215.190,24 em dez/2025), com o link de jornal e origem imprensa", !!U && U[0] === 202512 && Math.abs(U[1] - 215190.24) < 0.01 && U[4] === "imprensa" && /^https:\/\/www\.folhavitoria\.com\.br\//.test(U[3]), JSON.stringify(U));
}

// ------------------------------------------------------------------ 1f) títulos, descrições, mapa do site, páginas por cargo e llms.txt (HTML pronto de publicar/)
console.log("\n-- Títulos com cargo e lugar, descrições curtas, mapa do site, páginas por cargo e llms.txt");
{
  const htmls = [];
  const andar = (pasta, rel) => { for (const e of fs.readdirSync(pasta, { withFileTypes: true })) { const r = rel ? `${rel}/${e.name}` : e.name; if (e.isDirectory()) { if (!["dados", "fotos", "fontes"].includes(r)) andar(path.join(pasta, e.name), r); } else if (e.name.endsWith(".html") && r !== "404.html") htmls.push(r); } };
  andar(PUBLICAR, "");
  const lerH = (r) => fs.readFileSync(path.join(PUBLICAR, r), "utf8");
  const tituloDe = (h) => ((/<title>([^<]*)<\/title>/.exec(h) || [])[1] || "").replace(/&amp;/g, "&");
  const descDe = (h) => ((/<meta name="description" content="([^"]*)"/.exec(h) || [])[1] || "").replace(/&amp;/g, "&").replace(/&quot;/g, '"');
  const END = lerDados("enderecos.json").p, caminhosPessoa = new Set(Object.values(END));
  const pessoasH = htmls.filter((r) => caminhosPessoa.has(r.replace(/\.html$/, "")) || /^est-/.test(r));
  // 1. título de cada pessoa: "Nome (cargo[, UF | de cidade]): ... | Contas do Poder"; descrição até 155 caracteres
  let semCargo = [], longas = [], pessoasN = 0;
  // quem está em exercício sem saber o que recebe (incerto): "Nome, governador em exercício de X", sem prometer valor
  const semValor = new Set(lerDados("governadores.json").e.filter((e) => e.recebe && e.recebe.incerto).map((e) => `${END[e.gov.id]}.html`));
  for (const r of pessoasH) {
    const h = lerH(r), t = tituloDe(h), d = descDe(h); pessoasN++;
    if (!(semValor.has(r) ? /^.+, governadora? em exercício d[aeo]s? .+ \| Contas do Poder$/ : /^.+ \(.+\): .+ \| Contas do Poder$/).test(t)) semCargo.push(`${r}: ${t}`);
    if (d.length > 155 || d.length < 40) longas.push(`${r} (${d.length})`);
  }
  confere(`o título de ${pessoasN} páginas de pessoa tem o cargo e o lugar`, semCargo.length === 0 && pessoasN > 3000, `${semCargo.length} fora do modelo: ${semCargo.slice(0, 3).join(" | ")}`);
  confere("a descrição de cada página de pessoa tem de 40 a 155 caracteres", longas.length === 0, `${longas.length}: ${longas.slice(0, 5).join(", ")}`);
  const cids = htmls.filter((r) => r.startsWith("cidade/")); let cidRuim = [], porPessoa = 0, semPessoa = 0;
  for (const r of cids) {
    const h = lerH(r), t = tituloDe(h), d = descDe(h);
    if (/^Vereadores (de|do) .+ \([A-Z]{2}\): quanto ganha cada um e quanto custa a Câmara \| Contas do Poder$/.test(t)) porPessoa++;
    else if (/^Câmara (de|do) .+ \([A-Z]{2}\): quanto custa e o teto do salário do vereador \| Contas do Poder$/.test(t)) { semPessoa++; if (/quanto (ganha|recebe) (cada|o vereador)/i.test(t + d)) cidRuim.push(`${r}: promete salário por pessoa`); }
    else cidRuim.push(`${r}: ${t}`);
    if (d.length > 155 || d.length < 40) cidRuim.push(`${r}: descrição com ${d.length}`);
  }
  confere(`as ${cids.length} cidades têm um dos dois modelos de título (${porPessoa} com vereador um a um, ${semPessoa} sem valor por pessoa) e a descrição curta`, cidRuim.length === 0 && porPessoa >= 20 && semPessoa > 5000, `${cidRuim.length}: ${cidRuim.slice(0, 3).join(" | ")}`);
  // o custo que a página chama de "parece errado" não vai para a descrição, em nenhum caminho (cidade sem a folha, com a folha do Tribunal de Contas, capital)
  const suspeitas = cids.map((r) => [r, lerH(r)]).filter(([, h]) => h.includes("Este valor parece errado."));
  const comCustoNaDesc = suspeitas.filter(([, h]) => /[Cc]ustou R\$/.test(descDe(h))).map(([r]) => r);
  confere(`nas ${suspeitas.length} cidades com o custo que parece errado, a descrição não leva o custo`, suspeitas.length > 0 && comCustoNaDesc.length === 0, `${comCustoNaDesc.length}: ${comCustoNaDesc.slice(0, 5).join(", ")}`);
  for (const r of htmls.filter((x) => /^governador\/[a-z]{2}\.html$/.test(x))) { const d = descDe(lerH(r)); if (d.length > 155) { confere(`descrição de ${r} com até 155 caracteres`, false, String(d.length)); break; } }
  // 2. a trilha e o BreadcrumbList nas páginas de pessoa
  const kim = lerH(`${END["dep-204536"] || "kim-kataguiri"}.html`);
  confere("a página de deputado tem a trilha Início › Deputados federais › UF em HTML", /<nav class="trilha"[^>]*><ol><li><a href="\/">Início<\/a><\/li><li><a href="\/deputados-federais">Deputados federais<\/a><\/li><li>SP<\/li><li aria-current="page">Kim Kataguiri<\/li><\/ol><\/nav>/.test(kim));
  const lds = [...kim.matchAll(/<script type="application\/ld\+json">([^<]*)<\/script>/g)].map((m) => JSON.parse(m[1]));
  const bc = lds.find((o) => o["@type"] === "BreadcrumbList");
  confere("o BreadcrumbList tem 3 itens (a UF, sem página, fica só em HTML) e o último é a pessoa, sem endereço", !!bc && bc.itemListElement.length === 3 && bc.itemListElement[1].item === "https://contasdopoder.com/deputados-federais" && bc.itemListElement[2].name === "Kim Kataguiri" && !bc.itemListElement[2].item);
  const pes = lds.find((o) => o["@type"] === "WebPage").about;
  confere("o Person tem cargo e órgão (affiliation)", pes["@type"] === "Person" && pes.jobTitle === "Deputado federal" && pes.affiliation && pes.affiliation.name === "Câmara dos Deputados");
  const CRED = JSON.parse(fs.readFileSync(path.join(SITE, "fotos", "creditos.json"), "utf8")).fotos || {};
  let comImagem = 0, imagemSemCredito = [];
  for (const r of pessoasH) {
    const h = lerH(r); if (!h.includes('"image"')) continue;
    comImagem++; const id = (/data-id="([^"]+)"/.exec(h) || [])[1]; if (!CRED[id]) imagemSemCredito.push(id);
  }
  confere(`o Person só leva imagem quando a foto tem crédito em creditos.json (${comImagem} páginas)`, imagemSemCredito.length === 0 && comImagem > 100, imagemSemCredito.slice(0, 3).join(", "));
  confere("o resumo em HTML tem a data da base e o link da fonte oficial", /Dados até [a-z]{3}\/20\d\d\. Fonte oficial: <a href="https:\/\/www\.camara\.leg\.br\/deputados\/204536"/.test(kim));
  // 3. o mapa do site: índice e três arquivos, sem a mesma data em tudo
  const idx = fs.readFileSync(path.join(PUBLICAR, "sitemap.xml"), "utf8");
  confere("sitemap.xml é um índice com os três arquivos", /<sitemapindex/.test(idx) && ["pessoas", "cidades", "paginas"].every((g) => idx.includes(`https://contasdopoder.com/sitemap-${g}.xml`)));
  confere("o robots.txt aponta para o índice", /^Sitemap: https:\/\/contasdopoder\.com\/sitemap\.xml$/m.test(fs.readFileSync(path.join(SITE, "robots.txt"), "utf8")));
  const locs = ["pessoas", "cidades", "paginas"].flatMap((g) => [...fs.readFileSync(path.join(PUBLICAR, `sitemap-${g}.xml`), "utf8").matchAll(/<loc>([^<]*)<\/loc>/g)].map((m) => m[1]));
  const esperadas = new Set(["https://contasdopoder.com/", ...htmls.filter((r) => r !== "index.html").map((r) => `https://contasdopoder.com/${r.replace(/\.html$/, "")}`)]);
  confere(`o mapa tem ${esperadas.size} endereços, um por página, sem repetir`, locs.length === esperadas.size && new Set(locs).size === locs.length && locs.every((l) => esperadas.has(l)), `${locs.length} no mapa x ${esperadas.size} páginas`);
  const datas = ["pessoas", "cidades", "paginas"].flatMap((g) => [...fs.readFileSync(path.join(PUBLICAR, `sitemap-${g}.xml`), "utf8").matchAll(/<lastmod>([^<]*)<\/lastmod>/g)].map((m) => m[1]));
  // nunca a data do build: nenhuma depois da data dos dados, e não a mesma em tudo. Uma mudança de texto em muitas páginas (a descrição das cidades, em 12/2026)
  // põe data na maior parte delas, e isso é certo
  const dataDados = (/<meta name="dados-atualizados" content="([^"]*)"/.exec(fs.readFileSync(path.join(PUBLICAR, "index.html"), "utf8")) || [])[1] || "";
  // /correcoes usa a data da própria correção mais nova, que pode ser a do dia do push
  const limite = [dataDados, ...(JSON.parse(fs.readFileSync(path.join(SITE, "dados", "correcoes.json"), "utf8")).c || []).map((c) => c.data)].sort().pop();
  // num build de 06/01/2027 em diante, as 27 páginas de governador e /governadores levam a data da posse; e, enquanto os dados trazem o bloco "el" (a troca é
  // feita no build), toda página que muda com ela também leva essa data: o limite de todas passa a ser o maior entre o dos dados e o da posse, como no gerar.mjs
  const POSSE = "2027-01-06", hoje = process.env.GERAR_HOJE || new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date());
  const daPosse = (c) => hoje >= POSSE && /^(governadores|governador\/[a-z]{2})$/.test(c);
  const mapa = ["pessoas", "cidades", "paginas"].flatMap((g) => [...fs.readFileSync(path.join(PUBLICAR, `sitemap-${g}.xml`), "utf8").matchAll(/<loc>https:\/\/contasdopoder\.com\/([^<]*)<\/loc>(?:<lastmod>([^<]*)<\/lastmod>)?/g)].map((m) => [m[1], m[2] || null]));
  const trocou = JSON.parse(fs.readFileSync(path.join(SITE, "dados", "governadores.json"), "utf8")).e.some((e) => e.el && hoje >= e.el.de);
  const alem = mapa.filter(([c, d]) => d && d > ((trocou || daPosse(c)) && POSSE > limite ? POSSE : limite));
  confere("lastmod: nenhuma data depois da data dos dados (ou da correção mais nova, ou da posse), e não a mesma em tudo (publicacao/lastmod.mjs)", !!dataDados && alem.length === 0 && new Set(datas).size > 1, `${datas.length} datas em ${locs.length} páginas, ${[...new Set(datas)].sort().join(" ")}; dados de ${dataDados}; ${alem.slice(0, 3).join(" ")}`);
  // página com o mesmo resumo do lastmod.json do commit fica com a data dele: é o que impede que todas "mudem" a cada build. Sem nenhuma página igual,
  // algo que muda a cada build entrou no resumo (ou o manifesto do commit precisa ser refeito)
  let doCommit = null;
  try { doCommit = JSON.parse(execFileSync("git", ["show", "HEAD:publicacao/lastmod.json"], { cwd: path.join(SITE, ".."), encoding: "utf8", maxBuffer: 1e8 })); } catch { /* sem Git */ }
  if (doCommit) {
    const semVersao = (h) => h.replace(/(\/(?:app\.js|avisos\.js|estilo\.css|favicon\.svg|og\.png))\?v=[0-9a-f]{10}/g, "$1");
    const iguais = mapa.filter(([c]) => doCommit[c] && doCommit[c][0] === resumo(semVersao(lerH(c === "" ? "index.html" : `${c}.html`))));
    const fora = ([c]) => c === "correcoes" || c === "atualizacao" || daPosse(c); // datas que a própria página diz
    const trocadas = iguais.filter(([c, d]) => !fora([c]) && d !== doCommit[c][1]);
    confere(`lastmod: as ${iguais.length} páginas com o resumo do lastmod.json do commit ficam com a data dele`, iguais.length > 0 && trocadas.length === 0, `${trocadas.length} com outra data: ${trocadas.slice(0, 3).join(" ")}`);
  }
  // e o que o build põe no <head> para o app (a data da rodada, as listas) não entra no resumo de nenhuma página
  const doModelo = new Set([...fs.readFileSync(path.join(SITE, "index.html"), "utf8").matchAll(/<meta name="([^"]+)"/g)].map((m) => m[1]));
  for (const r of ["index.html", "cidade/sao-paulo-sp.html", "governador/sp.html"]) {
    const h = lerH(r), postas = [...new Set([...h.matchAll(/<meta name="([^"]+)" content="/g)].map((m) => m[1]))].filter((n) => !doModelo.has(n) && !["dados-leve", "robots"].includes(n));
    const contam = postas.filter((n) => resumo(h.replace(new RegExp(`(<meta name="${n}" content=")[^"]*"`), '$1outra rodada"')) !== resumo(h));
    confere(`lastmod: em ${r}, nenhuma das ${postas.length} <meta> que o build põe entra no resumo`, contam.length === 0, contam.join(", "));
  }
  confere("as páginas por cargo e as dos deputados estaduais estão no mapa", ["deputados-federais", "senadores", "ministros", "governadores", "deputados-estaduais/sp"].every((c) => locs.includes(`https://contasdopoder.com/${c}`)));
  // 4. as páginas por cargo
  for (const [c, minimo] of [["deputados-federais", 400], ["senadores", 60], ["ministros", 15], ["governadores", 27], ["deputados-estaduais/sp", 60]]) {
    const arq = path.join(PUBLICAR, `${c}.html`);
    if (!fs.existsSync(arq)) { confere(`/${c} existe`, false, "sem o arquivo"); continue; }
    const h = fs.readFileSync(arq, "utf8"), linhas = [...h.matchAll(/<tr><td><a href="([^"]+)">/g)].map((m) => m[1]);
    const falta = linhas.filter((u) => !fs.existsSync(path.join(PUBLICAR, `${u.replace(/^\//, "")}.html`)));
    confere(`/${c}: ${linhas.length} linhas, cada uma com link para uma página que existe, um só h1 e a trilha`, linhas.length >= minimo && falta.length === 0 && (h.match(/<h1/g) || []).length === 1 && /<nav class="trilha"/.test(h), `${linhas.length} linhas, ${falta.length} links quebrados: ${falta.slice(0, 2).join(", ")}`);
    const vs = [...h.matchAll(/<td class="num">R\$ ([0-9.]+)<\/td><td class="num">R\$ [0-9.]+<\/td><td class="num">/g)].map((m) => Number(m[1].replace(/\./g, "")));
    let ordem = true; for (let i = 1; i < vs.length; i++) if (vs[i] > vs[i - 1]) ordem = false;
    if (c !== "governadores") confere(`/${c}: do maior para o menor custo por mês, sem posição numerada`, ordem && vs.length > 5 && !/class="rank__pos"|(?<![0-9])\d+º de \d+/.test(h.replace(/<script[\s\S]*?<\/script>/g, "")), `${vs.length} valores`);
  }
  const dfed = fs.readFileSync(path.join(PUBLICAR, "deputados-federais.html"), "utf8");
  confere("/deputados-federais abre com o subsídio, a cota e a verba de gabinete, cada um com o link da fonte", /Salário \(subsídio\):<\/strong> R\$ 46\.366,19/.test(dfed) && /Cota parlamentar:/.test(dfed) && /Verba de gabinete:/.test(dfed) && (dfed.match(/camara\.leg\.br/g) || []).length >= 3);
  const gov = fs.readFileSync(path.join(PUBLICAR, "governador/es.html"), "utf8");
  confere("a página do governador não leva mais a lista dos deputados estaduais (o link está no app)", !/deputados estaduais, um a um/.test(gov));
  // 5. o conteúdo de cada página de governador já no HTML (sem JavaScript): o nome, o salário e o link da lei daquele estado, e nada de outro estado
  {
    // como o site mostra na data do build: desde a posse (bloco "el"), o eleito, com as notas e o "recebe" do dia (a mesma troca do gerar.mjs)
    const hojeG = process.env.GERAR_HOJE || new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date());
    const G = lerDados("governadores.json").e.map((e) => (e.el && hojeG >= e.el.de ? { ...e, gov: e.el.gov, vice: e.el.vice, v: e.el.v, vv: e.el.vv, vs: e.el.vs, oc: e.el.oc, notas: e.el.notas || e.notas, recebe: e.el.recebe } : e)), MUNI = lerDados("municipios.json").m;
    const semScript = (h) => h.replace(/<script[\s\S]*?<\/script>/g, "").replace(/<style[\s\S]*?<\/style>/g, "");
    const texto = (h) => semScript(h).replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").replace(/&quot;/g, '"').replace(/&#39;|&apos;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&").replace(/\s+/g, " ");
    const brl = (v) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
    const muda = [], ruins = [];
    for (const e of G) {
      const h = fs.readFileSync(path.join(PUBLICAR, `governador/${e.uf.toLowerCase()}.html`), "utf8"), t = texto(h), main = (h.match(/<main[\s\S]*?<\/main>/) || [""])[0];
      const falta = [];
      if (!t.includes(e.gov.n)) falta.push("nome");
      if (!t.includes(brl(e.v[0]).replace(/ /g, " "))) falta.push("salário");
      if (!main.includes(`href="${e.v[4].replace(/&/g, "&amp;")}"`)) falta.push("link da lei");
      if (e.vv && !t.includes(brl(e.vv[0]).replace(/ /g, " "))) falta.push("salário do vice");
      for (const o of e.oc) if (!t.includes(o.n)) falta.push(`quem ocupou: ${o.n}`);
      if (e.m && e.m.length && !main.includes(`href="${e.mf.u.replace(/&/g, "&amp;")}"`)) falta.push("link da folha");
      for (const n of e.notas || []) if (!t.includes(n.replace(/\s+/g, " ").slice(0, 60))) falta.push("nota");
      if (!/<nav class="trilha"[^>]*><ol><li><a href="\/">Início<\/a><\/li><li><a href="\/governadores">Governadores<\/a><\/li>/.test(h)) falta.push("trilha");
      if (!main.includes(`href="/cidades/${e.uf.toLowerCase()}"`) !== (e.uf === "DF")) falta.push("link para /cidades/uf");
      if (falta.length) ruins.push(`${e.uf}: ${falta.join(", ")}`);
      // nada de outro estado: a lei de cada valor é a do estado (um link de lei de outro estado, que não seja o mesmo endereço, não pode estar na página)
      const proprios = new Set([e.v, e.vv, e.vs, ...(e.h || [])].filter(Boolean).flatMap((x) => x.filter((y) => typeof y === "string" && /^https?:/.test(y))));
      for (const o of G) if (o.uf !== e.uf && o.v[4] && !proprios.has(o.v[4]) && main.includes(`href="${o.v[4].replace(/&/g, "&amp;")}"`)) muda.push(`${e.uf} traz a lei de ${o.uf}`);
      if (/\b(undefined|NaN)\b|\bnull\b/.test(t)) ruins.push(`${e.uf}: undefined/null/NaN no HTML`);
    }
    confere(`as ${G.length} páginas de governador têm no HTML o nome, o salário, o link da lei, o vice, quem ocupou, a folha, as notas e a trilha`, !ruins.length && G.length >= 27, ruins.slice(0, 3).join(" | "));
    confere("o HTML de cada governador não traz a lei de outro estado", !muda.length, muda.slice(0, 2).join(" | "));
    const rj = texto(fs.readFileSync(path.join(PUBLICAR, "governador/rj.html"), "utf8")), pe = texto(fs.readFileSync(path.join(PUBLICAR, "governador/pe.html"), "utf8"));
    confere("RJ no HTML: governador em exercício que recebe pelo Tribunal, sem 'salário de governador' em R$ para ele", (rjRecebe ? /Recebe pelo Tribunal de Justiça, onde é desembargador/.test(rj) && /Não recebe o subsídio de governador/.test(rj) && !/(recebe|ganha|salário d[eo] governador:?) R\$/i.test(rj) : !/Não recebe o subsídio de governador/.test(rj)), "texto do RJ");
    confere("PE no HTML: a governadora que recebe como procuradora do Estado", /recebe como procuradora do Estado, e não o subsídio de governadora/.test(pe), "texto de PE");
    for (const uf of ["mg", "es", "sp"]) {
      const h = fs.readFileSync(path.join(PUBLICAR, `governador/${uf}.html`), "utf8");
      confere(`/governador/${uf}: sem o bloco escondido da página inicial (título da abertura, contagens, escolha do estado)`, !/id="titulo-abertura">[^<]/.test(h) && !/class="numero"/.test(h) && !/id="rotulo-escolha">[^<]/.test(h) && !/class="lide">[^<]/.test(h), "sobrou texto da abertura");
    }
    // 6. /cidades/<uf> e /cidades
    const porUF = {};
    for (const r of MUNI) (porUF[r[2]] = porUF[r[2]] || []).push(r);
    const slug = (n) => n.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
    const ruinsC = [];
    for (const [uf, rs] of Object.entries(porUF)) {
      const arq = path.join(PUBLICAR, `cidades/${uf.toLowerCase()}.html`);
      if (!fs.existsSync(arq)) { ruinsC.push(`${uf}: sem a página`); continue; }
      const h = fs.readFileSync(arq, "utf8"), links = [...h.matchAll(/<tr><td><a href="(\/cidade\/[^"]+)">/g)].map((m) => m[1]);
      if (links.length !== rs.length) ruinsC.push(`${uf}: ${links.length} links, ${rs.length} cidades`);
      const faltam = links.filter((u) => !fs.existsSync(path.join(PUBLICAR, `${u.replace(/^\//, "")}.html`)));
      if (faltam.length) ruinsC.push(`${uf}: links quebrados ${faltam.slice(0, 2).join(", ")}`);
      const esperados = rs.map((r) => `/cidade/${slug(r[1])}-${uf.toLowerCase()}`);
      if (new Set(links).size !== links.length || esperados.some((u) => !links.includes(u))) ruinsC.push(`${uf}: faltam ou repetem cidades`);
      const nomes = [...h.matchAll(/<tr><td><a href="\/cidade\/[^"]+">([^<]+)<\/a>/g)].map((m) => m[1].replace(/&#39;|&apos;/g, "'").replace(/&amp;/g, "&"));
      if (nomes.some((n, i) => i && n.localeCompare(nomes[i - 1], "pt-BR") < 0)) ruinsC.push(`${uf}: fora da ordem alfabética`);
      if ((h.match(/<h1/g) || []).length !== 1 || !/<nav class="trilha"/.test(h)) ruinsC.push(`${uf}: h1 ou trilha`);
      if (/\b(undefined|NaN)\b|\bnull\b/.test(texto(h))) ruinsC.push(`${uf}: undefined/null/NaN`);
    }
    confere(`as ${Object.keys(porUF).length} páginas /cidades/<uf> listam todas as ${MUNI.length} cidades, em ordem alfabética, cada uma com um link que existe`, !ruinsC.length && Object.keys(porUF).length >= 26, ruinsC.slice(0, 3).join(" | "));
    const ci = fs.readFileSync(path.join(PUBLICAR, "cidades.html"), "utf8");
    const ufsLink = [...ci.matchAll(/<tr><td><a href="\/cidades\/([a-z]{2})">/g)].map((m) => m[1]);
    confere("/cidades lista os estados com cidades, cada um com link para a página dele", ufsLink.length === Object.keys(porUF).length && ufsLink.every((u) => fs.existsSync(path.join(PUBLICAR, `cidades/${u}.html`))) && !/\b(undefined|NaN)\b|\bnull\b/.test(texto(ci)), `${ufsLink.length} estados`);
    // nenhum "undefined", "null" ou "NaN" no texto do <main> de nenhuma página de pessoa nem de cidade
    {
      const ruins = [];
      const varre = (dir) => { for (const f of fs.readdirSync(dir)) { if (!f.endsWith(".html")) continue; const m = (fs.readFileSync(path.join(dir, f), "utf8").match(/<main[\s\S]*?<\/main>/) || [""])[0].replace(/<script[\s\S]*?<\/script>/g, "").replace(/<[^>]+>/g, " "); if (/\b(undefined|NaN)\b|\bnull\b|R\$ -?NaN/.test(m)) ruins.push(path.join(path.basename(dir), f)); } };
      varre(PUBLICAR); varre(path.join(PUBLICAR, "cidade"));
      confere("nenhum undefined/null/NaN no texto das páginas de pessoa e de cidade", !ruins.length, ruins.slice(0, 3).join(", "));
    }
    const sm = fs.readFileSync(path.join(PUBLICAR, "sitemap-paginas.xml"), "utf8");
    confere("o mapa de páginas tem /cidades e as /cidades/<uf>", sm.includes("https://contasdopoder.com/cidades</loc>") && Object.keys(porUF).every((uf) => sm.includes(`https://contasdopoder.com/cidades/${uf.toLowerCase()}</loc>`)));
    const amostra = ["sao-paulo-sp", "rio-branco-ac"].filter((c) => fs.existsSync(path.join(PUBLICAR, `cidade/${c}.html`)));
    confere("a página de cada cidade tem a trilha Início › Cidades › Estado › Cidade, com link para /cidades/<uf>", amostra.length > 0 && amostra.every((c) => { const h = fs.readFileSync(path.join(PUBLICAR, `cidade/${c}.html`), "utf8"); return h.includes(`<a href="/cidades/${c.slice(-2)}">`) && h.includes('<li><a href="/cidades">Cidades</a></li>'); }));
    const inicio = fs.readFileSync(path.join(PUBLICAR, "index.html"), "utf8");
    confere("o rodapé e a página inicial levam para /cidades", /<a href="\/cidades">Cidades por estado<\/a>/.test(inicio) && /<a href="\/cidades">Cidades por estado<\/a>/.test(gov));
  }
  // 6. correções da revisão: nada de "undefined"/"null", lugar em dobro, verba não lida, listas completas, governadores, cidades e rodapé
  {
    const ruins = [], dobro = [];
    for (const r of htmls) {
      const h = lerH(r); if (r === "index.html" && false) continue;
      const alvo = [tituloDe(h), descDe(h), ...[...h.matchAll(/<script type="application\/ld\+json">([^<]*)<\/script>/g)].map((m) => m[1])].join("\n");
      if (/undefined|\bnull\b|NaN/.test(alvo)) ruins.push(r);
      if (/(?:^|\()[^()]*\b(d[eoa]s? [A-ZÀ-Ú][^():|]{2,40}?) \1\)/.test(tituloDe(h))) dobro.push(`${r}: ${tituloDe(h)}`);
    }
    confere(`nenhuma página tem "undefined", "null" ou NaN no título, na descrição ou no JSON-LD (${htmls.length} páginas)`, ruins.length === 0, `${ruins.length}: ${ruins.slice(0, 5).join(", ")}`);
    confere("nenhum título repete o lugar (governador de Mato Grosso de Mato Grosso)", dobro.length === 0, `${dobro.length}: ${dobro.slice(0, 4).join(" | ")}`);
    const maius = pessoasH.filter((r) => /\((?:[^()]*)\b(?:secretário|procurador|advogado) (?:Municipal|Geral)|-Geral\b/.test(tituloDe(lerH(r))));
    confere("o cargo no título não leva maiúscula no meio (procurador-Geral, secretário Municipal)", maius.length === 0, maius.slice(0, 3).join(", "));
    const sdesc = pessoasH.filter((r) => /\(bruto\)|\) \(/.test(descDe(lerH(r))));
    confere("a descrição não tem parênteses em dobro", sdesc.length === 0, sdesc.slice(0, 3).join(", "));
    // verba não lida: nenhuma linha com R$ 0 e nenhuma promessa de verba (Assembleias e capitais)
    for (const uf of ["rn", "ac", "al", "mt"]) {
      const h = lerH(`deputados-estaduais/${uf}.html`), t = tituloDe(h), d = descDe(h);
      confere(`/deputados-estaduais/${uf}: sem R$ 0, sem coluna de custo e sem prometer a verba`, !/R\$ 0\b/.test(h) && !/Custo por mês|Gastos do mandato/.test(h.replace(/<p class="nota">[\s\S]*?<\/p>/g, "")) && !/custa|verba/i.test(t + d) && /Por isso a página mostra só o que vai para o bolso/.test(h) && /\.\s*Por isso/.test(h), `${t} | ${d}`);
    }
    for (const c of ["aracaju-se", "sao-luis-ma", "rio-branco-ac"]) {
      const h = lerH(`cidade/${c}.html`), m = /<h2 class="h3">Os (\d+) vereadores no cargo: ([^<]*)<\/h2>/.exec(h);
      confere(`/cidade/${c}: a lista dos vereadores não promete custo quando a verba não foi lida`, !!m && /quanto recebe/.test(m[2]) && !/não calculado/.test(h), m ? m[2] : "sem a lista");
    }
    // o número do título é o das linhas (as duas tabelas somadas); capitais: o "no cargo" da cidade
    const linhasDe = (h) => (h.match(/<tr><td><a href="\/[^"]+">/g) || []).length;
    for (const [c, re] of [["deputados-federais", /cada um dos (\d+) \|/], ["senadores", /cada um dos (\d+) \|/], ["ministros", /cada um dos (\d+) do governo federal/], ["deputados-estaduais/sp", /cada um dos (\d+) \|/]]) {
      const h = lerH(`${c}.html`), n = Number((re.exec(tituloDe(h)) || [])[1]);
      // na posse (05/01), enquanto os nomes dos novos ministros não chegam, o título sai sem número, de propósito
      if (c === "ministros" && /cada um do governo federal/.test(tituloDe(h))) { confere(`/${c}: sem o número no título (faltam ministros do mandato novo), a lista segue (${linhasDe(h)})`, linhasDe(h) > 10, tituloDe(h)); continue; }
      confere(`/${c}: o número do título (${n}) é o de linhas da lista (${linhasDe(h)}); quem não teve 2025 completo está à parte`, n === linhasDe(h) && n > 10, `${n} x ${linhasDe(h)}`);
    }
    const rio = lerH("cidade/rio-de-janeiro-rj.html"), mrio = /Os (\d+) vereadores no cargo/.exec(rio);
    confere("capital: a lista de vereadores traz todos os que estão no cargo (Rio)", !!mrio && Number(mrio[1]) === (rio.match(/<tr><td><a href="\/[^"]+">/g) || []).length && Number(mrio[1]) >= 49, mrio ? mrio[1] : "sem a lista");
    // governadores: quem não recebe o subsídio do cargo diz isso, na lista e na descrição
    const gs = lerH("governadores.html");
    confere("/governadores diz que o governador em exercício do RJ recebe pelo tribunal, que a de PE recebe como procuradora e que o de RR está em exercício", (rjRecebe ? /Rio de Janeiro<\/a><small[^>]*>[^<]*recebe pelo Tribunal de Justiça/.test(gs) : !/Rio de Janeiro<\/a><small[^>]*>[^<]*recebe pelo Tribunal/.test(gs)) && /Pernambuco<\/a><small[^>]*>[^<]*procuradora/.test(gs) && /Roraima<\/a><small[^>]*>[^<]*Em exercício/.test(gs) === rrEmExercicio, "");
    confere("a descrição de /governador/rj não afirma salário que ele não recebe", /recebe pelo Tribunal de Justiça/.test(descDe(lerH("governador/rj.html"))) === rjRecebe && /procuradora/.test(descDe(lerH("governador/pe.html"))), descDe(lerH("governador/rj.html")));
    // cidade com valor por pessoa e sem custo no Siconfi: a descrição leva o valor do vereador
    for (const c of ["curral-de-cima-pb", "emas-pb", "parambu-ce", "santana-do-cariri-ce"]) { const d = descDe(lerH(`cidade/${c}.html`)); confere(`/cidade/${c}: a descrição leva o valor típico do vereador`, /Um vereador recebe R\$ [\d.]+/.test(d) && d.length <= 155, d); }
    // a inicial e o llms.txt não prometem o salário de cada vereador do país
    const ini = lerH("index.html"), ll = fs.readFileSync(path.join(PUBLICAR, "llms.txt"), "utf8");
    confere("a inicial e o llms.txt dizem que o valor por vereador é das capitais", !/cada deputado, senador, governador e vereador/.test(tituloDe(ini)) && /vereadores das capitais/.test(descDe(ini)) && /vereadores das capitais/.test(ll), tituloDe(ini));
    // rodapé: a licença e o código ficam à vista no celular; as listas por cargo têm link
    const rod = /<p class="rodape__links">([\s\S]*?)<\/p>/.exec(ini)[1];
    confere("o rodapé curto tem a licença CC BY 4.0 e o link do código; há links para as listas por cargo", /creativecommons\.org\/licenses\/by\/4\.0/.test(rod) && /github\.com\/jflaloux\/contas-do-poder/.test(rod) && /rodape__listas[\s\S]*\/deputados-federais[\s\S]*\/senadores[\s\S]*\/ministros[\s\S]*\/governadores/.test(ini));
  }
  // 5. llms.txt
  const llms = fs.readFileSync(path.join(PUBLICAR, "llms.txt"), "utf8"), caminhos = [...new Set([...llms.matchAll(/(?<=[\s(])\/((?:deputados-federais|senadores|ministros|governadores|judiciario|balanco|atualizacao|correcoes|dados-abertos|deputados-estaduais\/sp|dados\/[a-z_]+\.(?:json|csv))\b[^\s,;):]*)/g)].map((m) => m[1].replace(/[.]+$/, "")))];
  const mortos = caminhos.filter((c) => !fs.existsSync(path.join(PUBLICAR, c)) && !fs.existsSync(path.join(PUBLICAR, `${c}.html`)));
  confere(`llms.txt: menos de 40 linhas, com os endereços por tipo e a licença; os ${caminhos.length} caminhos citados existem`, llms.split("\n").length <= 40 && /CC BY 4\.0/.test(llms) && /\/governador\/<uf>/.test(llms) && /\/cidade\//.test(llms) && mortos.length === 0 && caminhos.length >= 10, `mortos: ${mortos.join(", ")}`);
}

// ------------------------------------------------------------------ 1g) salário pela lei (sem folha): num período com um subsídio só, o "por mês" é o subsídio
{
  const pessoas = JSON.parse(fs.readFileSync(path.join(PUBLICAR, "dados", "indice", "governadores-pessoas.json"), "utf8")).p.filter((p) => p.fonte === "lei");
  const estados = lerDados("governadores.json").e, dia = (d) => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10));
  let n = 0; const erradas = [];
  for (const p of pessoas) {
    const e = estados.find((x) => x.uf === p.uf), ocs = [...e.oc, ...((e.el || {}).oc || [])].filter((o) => o.id === p.id && o.c !== "exercicio");
    const meses = JSON.parse(fs.readFileSync(path.join(PUBLICAR, "dados", "pessoa", `${p.id}.json`), "utf8")).t.map((x) => x[0]);
    for (const [k, r] of Object.entries(p.per)) {
      const subsidios = new Set();
      for (const m of meses.filter((x) => k === "leg" || String(Math.floor(x / 100)) === k)) for (const o of ocs) {
        const ini = Date.UTC(Math.floor(m / 100), (m % 100) - 1, 1), fim = Date.UTC(Math.floor(m / 100), m % 100, 1);
        if (Math.min(fim, o.ate ? dia(o.ate) : fim) <= Math.max(ini, dia(o.de))) continue;
        const lei = e.h.filter((x) => x[0] === o.c && x[1] <= m).sort((a, b) => a[1] - b[1]).pop();
        if (lei) subsidios.add(lei[2]);
      }
      if (subsidios.size !== 1) continue;
      n++;
      const [v] = subsidios;
      if (Math.abs(r.g / r.mg - v) > 0.05) erradas.push(`${p.id} ${k}: ${(r.g / r.mg).toFixed(2)} x subsídio ${v}`);
    }
  }
  confere(`salário pela lei: o "por mês" é o subsídio nos ${n} períodos com um subsídio só (${pessoas.length} pessoas)`, erradas.length === 0 && n >= 10, erradas.join("; ") || `só ${n} períodos`);
}

// ------------------------------------------------------------------ 2) casos inventados, num build à parte
console.log("\n-- Casos inventados (build à parte, sem tocar em publicar/)");
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "regras-"));
const DADOS_T = path.join(TMP, "dados"), SAIDA_T = path.join(TMP, "publicar");
fs.mkdirSync(DADOS_T, { recursive: true });
const D = lerDados("dados.json"), END = lerDados("enderecos.json");
const molde = D.p.find((p) => p.id === "dep-143084");               // um deputado de verdade, de molde
const moldeS = D.p.find((p) => p.k === "s" && p.x);                  // e um senador
const caso = (id, nome, base, ano) => {
  const p = JSON.parse(JSON.stringify(base));
  const { m, mg, mc, me, cats } = ano;
  const g = Object.entries(cats).filter(([c]) => ["salario", "ajuda_de_custo", "decimo_terceiro", "auxilio_moradia"].includes(c)).reduce((s, [, v]) => s + v, 0);
  const c = cats.cota_parlamentar || 0, e = cats.assessores_gabinete || 0;
  const r = { m, mg, mc, me, g, c, e, pm: me * 18, mp: me, pu: 18, ep: e, cats };
  delete p.aj; delete p.im; delete p.rel; delete p.j;
  Object.assign(p, { id, n: nome, nc: nome, f: null, x: 1, per: { "2025": r, leg: r } });
  const meses = Array.from({ length: m }, (_, i) => 202500 + 13 - m + i); // os m últimos meses de 2025
  p.t = meses.map((mes) => [mes, Math.round(g / mg), Math.round(c / mc), Math.round(e / Math.max(1, me)), 18, 0]); p.dt = {};
  return p;
};
const CASOS = [
  ["dep-9990001", "Zzcaso Poucos Dois", "poucos2", { m: 2, mg: 2, mc: 2, me: 2, cats: { salario: 92732, cota_parlamentar: 80000, assessores_gabinete: 240000 } }],
  ["dep-9990002", "Zzcaso Poucos Tres", "poucos3", { m: 3, mg: 3, mc: 3, me: 3, cats: { salario: 139098, cota_parlamentar: 120000, assessores_gabinete: 360000 } }],
  ["dep-9990003", "Zzcaso Unico Sem Mes", "unico-sem-mes", { m: 5, mg: 5, mc: 5, me: 5, cats: { salario: 231830, ajuda_de_custo: 46366, decimo_terceiro: 19319, cota_parlamentar: 200000, assessores_gabinete: 590000 } }],
  ["dep-9990004", "Zzcaso Unico Com Mes", "unico-com-mes", { m: 5, mg: 5, mc: 5, me: 5, cats: { salario: 231830, ajuda_de_custo: 46366, decimo_terceiro: 19319, cota_parlamentar: 200000, assessores_gabinete: 590000 } }, { "2025": [[202509, 46366]], leg: [[202509, 46366]] }],
  ["dep-9990005", "Zzcaso Devolucao", "devolucao", { m: 11, mg: 11, mc: 11, me: 11, cats: { salario: 510026, ajuda_de_custo: -39293, decimo_terceiro: 42000, cota_parlamentar: 450000, assessores_gabinete: 1300000 } }],
  ["dep-9990006", "Zzcaso Ano Inteiro", "ano-inteiro", { m: 12, mg: 12, mc: 12, me: 12, cats: { salario: 556392, ajuda_de_custo: 0, decimo_terceiro: 46366, cota_parlamentar: 520000, assessores_gabinete: 1400000 } }],
];
const novos = CASOS.map(([id, nome, , ano, aj]) => { const p = caso(id, nome, molde, ano); if (aj) p.aj = aj; return p; });
// um senador com pagamento único (a regra vale para os dois)
// "tudo junto" (ministro e deputado) INVENTADO, com a ajuda de custo DIFERENTE nos dois cargos (ministro R$ 9.000, deputado R$ 46.366): só a do mandato sai do "por mês".
// (O caso de verdade, André Fufuca, tem a mesma ajuda, R$ 39.293, no conjunto e no mandato: uma conta que tirasse a ajuda inteira do conjunto daria o mesmo número.)
const moldeMin = D.p.find((p) => p.k === "e" && p.tp === "mi" && p.x), moldeJ = D.p.find((p) => p.id === "jun-215400");
const depDC = caso("dep-9990008", "Zzcaso Dois Cargos Parlamentar", molde, { m: 6, mg: 6, mc: 6, me: 6, cats: { salario: 278196, ajuda_de_custo: 46366, decimo_terceiro: 23183, cota_parlamentar: 240000, assessores_gabinete: 700000 } });
const minDC = caso("exe-9990009", "Zzcaso Dois Cargos Ministro", moldeMin, { m: 6, mg: 6, mc: 6, me: 0, cats: { salario: 324563, ajuda_de_custo: 9000, decimo_terceiro: 27000, viagens_oficiais: 120000 } });
minDC.c = 120000; minDC.per["2025"].c = 120000; minDC.per.leg = minDC.per["2025"]; minDC.tp = "mi"; delete minDC.per["2025"].cats.cota_parlamentar;
minDC.t = minDC.t.map(([mes, g]) => [mes - 6, g, Math.round(120000 / 6), 0, 0, 0]);   // o ministério vem antes: jan a jun de 2025
const juntoDC = JSON.parse(JSON.stringify(moldeJ));
{
  const a = minDC.per["2025"], b = depDC.per["2025"], cats = {};
  for (const [k, v] of [...Object.entries(a.cats), ...Object.entries(b.cats)]) cats[k] = (cats[k] || 0) + v;
  const r = { m: 12, mg: 12, mc: 12, me: 6, g: a.g + b.g, c: a.c + b.c, e: b.e, pm: b.pm, mp: b.mp, pu: b.pu, ep: b.ep, cats };
  delete juntoDC.aj; delete juntoDC.nv; delete juntoDC.im;
  Object.assign(juntoDC, { id: "jun-9990008", n: "Zzcaso Dois Cargos", nc: "Zzcaso Dois Cargos", f: null, x: 1, per: { "2025": r, leg: r }, t: [...minDC.t, ...depDC.t], dt: {},
    tr: [[202501, 202506, "e"], [202507, 202512, "d"]], cg: [{ id: minDC.id, g: "Ministro do Esporte", x: 0, de: 202501, ate: 202506, ex: 6 }, { id: depDC.id, g: "Deputado federal", x: 1, de: 202507, ate: 202512, ex: 6 }] });
  depDC.j = juntoDC.id; minDC.j = juntoDC.id;
  minDC.n = "Zzcaso Dois Cargos"; depDC.n = "Zzcaso Dois Cargos"; // o mesmo nome nos três, como na vida real
}
const senador = caso("sen-9990007", "Zzcaso Senador Unico", moldeS, { m: 6, mg: 6, mc: 6, me: 6, cats: { salario: 278196, ajuda_de_custo: 46366, decimo_terceiro: 23183, cota_parlamentar: 230000, assessores_gabinete: 700000 } });
senador.aj = { "2025": [[202507, 46366]], leg: [[202507, 46366]] };
const todos = [...novos, senador, depDC, minDC, juntoDC];
const slugs = Object.fromEntries([...CASOS.map(([id, , slug]) => [id, `zzcaso-${slug}`]), ["sen-9990007", "zzcaso-senador-unico"], ["jun-9990008", "zzcaso-dois-cargos"], ["dep-9990008", "zzcaso-dois-cargos/deputado"], ["exe-9990009", "zzcaso-dois-cargos/ministro"]]);
fs.writeFileSync(path.join(DADOS_T, "dados.json"), JSON.stringify({ ...D, p: [...D.p, ...todos] }));
// correções inventadas, para conferir os tipos de página de `paginas`: cidade pelo código IBGE (existente, inexistente e malformado), governador/uf e id de político
fs.writeFileSync(path.join(DADOS_T, "correcoes.json"), JSON.stringify({ intro: "Correções de teste.", c: [
  { data: "2026-10-04", titulo: "Correção de cidade válida", texto: ["Texto da cidade."], paginas: ["cidade/3550308"] },
  { data: "2026-10-03", titulo: "Código de cidade que não existe", texto: ["Texto do código inexistente."], paginas: ["cidade/9999999", "cidade/abc", "governador/sp"] },
  { data: "2026-10-02", titulo: "Caso inventado do deputado", texto: ["Texto do deputado."], paginas: ["dep-9990003"] },
  { data: "2026-10-01", titulo: "Correção do balanço inventada", texto: ["Texto do balanço."], paginas: ["balanco"] }] }));
fs.writeFileSync(path.join(DADOS_T, "enderecos.json"), JSON.stringify({ ...END, p: { ...END.p, ...slugs } }));
// uma fonte com a lista oficial antiga (inventada: nos dados de verdade pode não haver nenhuma)
const SITUACAO_T = lerDados("situacao.json"), TEXTO_LA = "A lista oficial de quem está em exercício não abriu desde 22/12/2026: o site usa a de 15/12/2026.";
const fonteLA = SITUACAO_T.fontes.find((f) => f.id === "assembleias/pr"); // uma das que normalmente levam só o link
Object.assign(fonteLA, { situacao: "lista_antiga", texto: TEXTO_LA });
SITUACAO_T.situacoes = { ...SITUACAO_T.situacoes, lista_antiga: "Lista oficial antiga" };
fs.writeFileSync(path.join(DADOS_T, "situacao.json"), JSON.stringify(SITUACAO_T));
const build = spawnSync(process.execPath, [path.join(RAIZ, "publicacao", "gerar.mjs")], { env: { ...process.env, GERAR_SAIDA: SAIDA_T, GERAR_DADOS: DADOS_T }, encoding: "utf8", cwd: RAIZ });
confere("o build à parte com os dados inventados termina sem erro", build.status === 0 && fs.existsSync(path.join(SAIDA_T, "zzcaso-unico-sem-mes.html")), `${build.status} ${(build.stderr || build.stdout || "").slice(-300)}`);
if (build.status !== 0) { console.log(`\n${total - falhas} de ${total} conferências sem falha.`); process.exit(1); }

{
  const at = fs.readFileSync(path.join(SAIDA_T, "atualizacao.html"), "utf8");
  confere("/atualizacao no HTML: a lista oficial antiga sai com o rótulo, o texto com as datas e a explicação",
    at.includes(TEXTO_LA) && />Lista oficial antiga</.test(at) && /<strong>Lista oficial antiga: <\/strong>a coleta deu certo, mas a lista de quem está em exercício que o órgão publica não abriu/.test(at), "falta o rótulo, o texto ou a explicação");
  const linha = /Dados até [a-z]{3}\/\d{4}\. A lista oficial de quem está em exercício não abriu desde 22\/12\/2026: o site usa a de 15\/12\/2026\. <a href="\/atualizacao#fonte-assembleias-pr">Ver Atualização dos dados<\/a>\./;
  const lista = fs.readFileSync(path.join(SAIDA_T, "deputados-estaduais", "pr.html"), "utf8");
  confere("a página dos deputados no HTML diz de que data é a lista que o site usa", linha.test(lista), "falta a linha com as datas em deputados-estaduais/pr.html");
}
// o que a regra manda, para cada caso (conta feita aqui)
const porIdT = new Map([...D.p, ...todos].map((p) => [p.id, p]));
const esperado = (p) => Math.round(custoMes(p, "2025", porIdT));
const unicoNum = (p) => unicoDe(p, "2025", porIdT);
for (const p of todos) {
  const html = fs.readFileSync(path.join(SAIDA_T, `${slugs[p.id]}.html`), "utf8");
  const valor = digitos((/<p class="resumo-valor(?: resumo-valor--texto)?">([^<]*)<\/p>/.exec(html) || [])[1]);
  const texto = (/<meta name="description" content="([^"]*)"/.exec(html) || [])[1] || "";
  const noTexto = /custou (R\$[\s ][0-9.]+) por mês/.exec(texto);
  confere(`${p.n}: o HTML pronto mostra ${esperado(p)} (topo) e o mesmo valor na descrição`, valor === String(esperado(p)) && (!noTexto || digitos(noTexto[1]) === String(esperado(p))), `topo ${valor}, descrição "${texto.slice(0, 120)}", esperado ${esperado(p)}`);
}

// o servidor e o navegador
const PORTA = 8600 + Math.floor(Math.random() * 300);
const srv = spawn(process.execPath, [path.join(RAIZ, "publicacao", "servir.mjs")], { env: { ...process.env, PORT: String(PORTA), PUBLICAR_DIR: SAIDA_T }, stdio: "ignore" });
const nav = await abrirNavegador();
try {
  await espera(1000);
  const abrir = async (caminho, esperaSel = "#contracheque .conta__resumo .resumo-valor") => {
    const pg = await nav.novaPagina();
    await pg.cmd("Page.enable"); await pg.cmd("Runtime.enable"); await pg.cmd("Network.enable");
    await pg.cmd("Network.setBlockedURLs", { urls: ["*googletagmanager.com*", "*google-analytics.com*"] });
    await pg.cmd("Emulation.setDeviceMetricsOverride", { width: 1280, height: 900, deviceScaleFactor: 1, mobile: false });
    await pg.cmd("Page.navigate", { url: `http://localhost:${PORTA}${caminho}` });
    for (let i = 0; i < 120; i++) { await espera(250); if (await pg.avaliar(`!!document.querySelector(${JSON.stringify(esperaSel)}) && !document.querySelector(".carregando")`).catch(() => false)) break; }
    await espera(500);
    return pg;
  };
  const lerPagina = (pg) => pg.avaliar(`(() => { const est = [...document.querySelectorAll("#ranking .estatistica")].map((e) => e.innerText.replace(/\\s+/g, " "));
    return { topo: (document.querySelector("#contracheque .conta__resumo .resumo-valor") || {}).textContent || "", nota: (document.querySelector("#contracheque .conta__resumo-nota") || {}).innerText || "",
      bolso: (document.querySelector("#contracheque .resumo-parte--ganha strong") || {}).textContent || "", total: (document.querySelector("#contracheque .total__valor") || {}).textContent || "",
      posicao: (document.querySelector("#contracheque .posicao-faixa__frase") || {}).innerText || "", rankEst: est, rankTexto: (document.querySelector("#ranking") || {}).innerText || "",
      unico: (document.querySelector("#contracheque .unico") || {}).innerText || "" }; })()`);
  const comparar = async (pg, nomeOutro) => {
    await pg.avaliar(`(() => { const i = document.querySelector("#busca-comparar"); i.focus(); i.value = ${JSON.stringify(nomeOutro)}; i.dispatchEvent(new Event("input", { bubbles: true })); })()`);
    await espera(400);
    await pg.avaliar(`(() => { const b = [...document.querySelectorAll("#comparar .sugestao")].find((x) => x.textContent.includes(${JSON.stringify(nomeOutro)})); if (b) b.click(); })()`);
    await espera(1200);
    return pg.avaliar(`(() => { const t = document.querySelector("#comparar table"); if (!t) return null; const linhas = Object.fromEntries([...t.querySelectorAll("tbody tr")].map((tr) => [tr.children[0].textContent, [...tr.children].slice(1, 3).map((x) => x.textContent)])); return linhas; })()`);
  };

  console.log("\n-- A página, o ranking e o Comparar dizem o mesmo número que o HTML pronto");
  for (const p of todos.filter((x) => x.k === "d")) {
    const pg = await abrir(`/${slugs[p.id]}`);
    const L = await lerPagina(pg);
    const esp = String(esperado(p)), uni = unicoNum(p), noRank = p.per["2025"].m < 3;
    confere(`${p.n}: a página mostra o topo ${esp}`, digitos(L.topo) === esp, `${L.topo}`);
    confere(`${p.n}: o "Custo por mês" no fim da lista é o mesmo (${esp})`, digitos(L.total) === esp, `${L.total}`);
    if (noRank) confere(`${p.n}: com menos de 3 meses, fora do ranking (e a página diz isso)`, /não entra nesta lista/.test(L.rankTexto) && !L.posicao, JSON.stringify([L.rankTexto.slice(0, 160), L.posicao]));
    else confere(`${p.n}: o ranking traz o mesmo valor (${esp}) e a posição`, L.rankEst.some((t) => /Custo por mês/i.test(t) && digitos(t.replace(/Mediana.*/i, "")) === esp) && L.rankEst.some((t) => /Posição/i.test(t) && /\d+º de \d+/.test(t)), JSON.stringify(L.rankEst));
    if (uni > 0) confere(`${p.n}: a nota diz "fora desta média" com o valor da ajuda${p.aj ? " e o mês da fonte" : " e sem inventar o mês"}`,
      /Fora desta média: ajuda de custo de/.test(L.nota) && digitos(L.nota.replace(/Contando com ela.*/, "")).includes(String(uni)) && (p.aj ? /paga de uma vez em set\/2025/.test(L.nota) : /paga de uma vez no período/.test(L.nota) && !/ em [a-z]{3}\/20/i.test(L.nota.replace(/Contando.*/, ""))), L.nota);
    if (uni < 0) confere(`${p.n}: valor negativo (devolução): a nota diz que é devolução ou acerto e o por mês sobe`, /devolução ou acerto de ajuda de custo/.test(L.nota) && esperado(p) > Math.round(p.per["2025"].g / p.per["2025"].mg + p.per["2025"].c / p.per["2025"].mc), `${L.nota} | ${esperado(p)}`);
    if (uni === 0) confere(`${p.n}: sem pagamento único, sem nota e sem asterisco`, L.nota === "" && !(await pg.avaliar(`!!document.querySelector("#contracheque .resumo-sinal")`)));
    // Comparar: este deputado contra o do "ano inteiro" (e contra o da devolução), lado a lado
    if (p.id !== "dep-9990006") {
      const out = todos.find((x) => x.id === "dep-9990006");
      const t = await comparar(pg, out.n);
      const linha = t && t["Custo por mês"];
      confere(`${p.n}: o Comparar traz o mesmo valor dos dois (${esp} e ${esperado(out)})`, !!linha && digitos(linha[0]) === esp && digitos(linha[1]) === String(esperado(out)), JSON.stringify(t));
    }
    await pg.fechar();
  }
  const pgS = await abrir(`/${slugs["sen-9990007"]}`);
  const LS = await lerPagina(pgS), espS = String(esperado(senador));
  confere(`${senador.n}: a regra vale para o senador (topo ${espS}, nota da ajuda, mês da fonte)`, digitos(LS.topo) === espS && /paga de uma vez em jul\/2025/.test(LS.nota), JSON.stringify([LS.topo, LS.nota]));
  await pgS.fechar();

  console.log("\n-- Correções por tipo de página: cidade (código IBGE), governador, político; código inexistente não quebra");
  {
    const htmlCor = fs.readFileSync(path.join(SAIDA_T, "correcoes.html"), "utf8");
    const idxT = fs.readFileSync(path.join(SAIDA_T, "index.html"), "utf8");
    confere("/correcoes (HTML pronto): a correção da cidade 3550308 leva à página da cidade, com o nome", /<a href="\/cidade\/sao-paulo-sp">Câmara Municipal de São Paulo \(SP\)<\/a>/.test(htmlCor), htmlCor.slice(htmlCor.indexOf("Correção de cidade"), htmlCor.indexOf("Correção de cidade") + 400));
    const blocoInex = (/Código de cidade que não existe[\s\S]*?<\/li>/.exec(htmlCor) || [""])[0];
    confere("código de cidade que não existe (9999999) e malformado (abc): sem link, sem erro; o governador e o político da mesma lista têm link", !/cidade\/9999999|cidade\/abc/.test(blocoInex) && /href="\/governador\/sp">Governo de São Paulo</.test(blocoInex) && /href="\/zzcaso-unico-sem-mes">Zzcaso Unico Sem Mes</.test(htmlCor), blocoInex.slice(0, 400));
    const avisosT = fs.readFileSync(path.join(SAIDA_T, "avisos.js"), "utf8");
    confere("o avisos.js lista as páginas com correção (o app só baixa o correcoes.json nelas), e a página não leva a <meta>", /"correcoes":"cidade\/:3550308,9999999,abc governador\/:sp dep-:9990003 balanco"/.test(avisosT) && !/correcoes-paginas|fontes-fora-de-dia/.test(idxT) && /<script src="\/avisos\.js\?v=[0-9a-f]{10}"><\/script>\n<script src="\/app\.js\?v=/.test(idxT), avisosT.slice(0, 200));
    let pg = await abrir("/correcoes", "ol.correcoes li");
    const t = await pg.avaliar(`[...document.querySelectorAll("ol.correcoes li")].map((li) => ({ titulo: li.querySelector("h2").textContent, links: [...li.querySelectorAll(".correcao__paginas a")].map((a) => a.getAttribute("href") + "|" + a.textContent) }))`);
    confere("/correcoes (o app): o mesmo — a cidade tem link com o nome; o código inexistente e o malformado não têm; sem exceção", JSON.stringify(t.find((x) => /cidade válida/.test(x.titulo)).links) === JSON.stringify(["/cidade/sao-paulo-sp|Câmara Municipal de São Paulo (SP)"]) && t.find((x) => /não existe/.test(x.titulo)).links.length === 1 && /^\/governador\/sp\|/.test(t.find((x) => /não existe/.test(x.titulo)).links[0]), JSON.stringify(t));
    await pg.fechar();
    for (const [caminho, titulo, rotulo] of [["/cidade/sao-paulo-sp", "Correção de cidade válida", "cidade (código IBGE)"], ["/governador/sp", "Código de cidade que não existe", "governador (uf)"], [`/${slugs["dep-9990003"]}`, "Caso inventado do deputado", "político (id)"], ["/balanco", "Correção do balanço inventada", "balanço (id balanco)"]]) {
      pg = await abrir(caminho, "#erro");
      await espera(800);
      const av = await pg.avaliar(`(() => { const c = document.querySelector("#correcoes-desta-pagina"); return c ? { visivel: !c.hidden, texto: c.textContent.replace(/\\s+/g, " ") } : null; })()`);
      confere(`página de ${rotulo}: o aviso "esta página já foi corrigida" aparece, com a data e o título`, !!av && av.visivel && /Esta página já foi corrigida\./.test(av.texto) && av.texto.includes(titulo) && /\d{2}\/\d{2}\/2026/.test(av.texto), JSON.stringify(av));
      await pg.fechar();
    }
    confere("/correcoes (HTML pronto e app): a correção do balanço leva a /balanco", /<a href="\/balanco">Balanço 2023–2026<\/a>/.test(htmlCor) && JSON.stringify(t.find((x) => /balanço inventada/.test(x.titulo)).links) === JSON.stringify(["/balanco|Balanço 2023–2026"]), JSON.stringify(t));
    pg = await abrir("/cidade/fortaleza-ce", "#erro");
    await espera(500);
    confere("página sem correção (Fortaleza): sem aviso", await pg.avaliar(`!document.querySelector("#correcoes-desta-pagina")`));
    await pg.fechar();
  }

  console.log("\n-- Dois cargos inventados, com a ajuda de custo diferente em cada cargo");
  {
    const R25 = juntoDC.per["2025"], certo = esperado(juntoDC);
    const errado = Math.round((R25.g - R25.cats.ajuda_de_custo) / R25.mg + R25.c / R25.mc);          // a conta errada: tirar a ajuda INTEIRA do conjunto (ministro + deputado)
    const semTirar = Math.round(R25.g / R25.mg + R25.c / R25.mc);                                   // e a errada de não tirar nada
    confere(`o caso é forte: a conta certa (${certo}) difere da que tira a ajuda inteira do conjunto (${errado}) e da que não tira nada (${semTirar}) por mais de R$ 500`, Math.abs(certo - errado) >= 500 && Math.abs(certo - semTirar) >= 500, `${certo} ${errado} ${semTirar}`);
    confere("no registro do conjunto a ajuda é a soma dos dois cargos (55.366), e no do mandato é só a do deputado (46.366)", R25.cats.ajuda_de_custo === 55366 && depDC.per["2025"].cats.ajuda_de_custo === 46366 && minDC.per["2025"].cats.ajuda_de_custo === 9000, JSON.stringify([R25.cats.ajuda_de_custo, depDC.per["2025"].cats.ajuda_de_custo, minDC.per["2025"].cats.ajuda_de_custo]));
    const pg = await abrir(`/${slugs[juntoDC.id]}`);
    const L = await lerPagina(pg);
    confere(`${juntoDC.n}: a página mostra ${certo} (só a ajuda do mandato, R$ 46.366, sai do por mês)`, digitos(L.topo) === String(certo), `${L.topo} (a conta errada daria ${errado})`);
    confere("a nota fala da ajuda do mandato (R$ 46.366), nunca da soma dos dois cargos (R$ 55.366)", /ajuda de custo de R\$\s46\.366/.test(L.nota) && !/55\.366/.test(L.nota), L.nota);
    confere("o \"Custo por mês\" no fim da lista é o mesmo", digitos(L.total) === String(certo), L.total);
    await pg.fechar();
  }

  console.log("\n-- Dois cargos (ministro e parlamentar), de verdade: a página e a conta dizem o mesmo");
  const j = D.p.find((p) => p.k === "j" && p.per["2023"] && unicoDe(p, "2023", porIdT) > 0 && END.p[p.id]);
  if (j) {
    const pg = await abrir(`/${END.p[j.id]}?periodo=2023`);
    const L = await lerPagina(pg);
    confere(`${j.n} (dois cargos, 2023): o topo é ${Math.round(custoMes(j, "2023", porIdT))} (só a ajuda do mandato sai)`, digitos(L.topo) === String(Math.round(custoMes(j, "2023", porIdT))), `${L.topo}`);
    await pg.fechar();
  } else confere("há um \"tudo junto\" com ajuda de custo para testar", false, "nenhum encontrado nos dados");
} finally {
  await nav.fechar();
  srv.kill();
  fs.rmSync(TMP, { recursive: true, force: true });
}
// a coluna "Desde" de "O salário ao longo do tempo", nos 27 estados: o mês, ou a data inteira quando a norma da linha começa no meio do mês
{
  const MESES_D = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"], mes = (m) => `${MESES_D[(m % 100) - 1]}/${Math.floor(m / 100)}`;
  const esperado = (x) => {
    if (x[6] === 1) return "não confirmado";
    const d = /a partir de (\d{1,2})º?\/(\d\d)\/(\d{4})/.exec(String(x[4]));
    return d && Number(d[1]) !== 1 && Number(d[3] + d[2]) === x[1] ? `${d[1].padStart(2, "0")}/${d[2]}/${d[3]}` : mes(x[1]);
  };
  const ruins = [], inteiras = [];
  let ms = null;
  for (const e of lerDados("governadores.json").e) {
    const h = fs.readFileSync(path.join(PUBLICAR, `governador/${e.uf.toLowerCase()}.html`), "utf8");
    const tabela = ((h.match(/id="gov-historico"[\s\S]*?<\/section>/) || [""])[0].match(/<tbody>[\s\S]*?<\/tbody>/) || [""])[0];
    const tem = [...tabela.matchAll(/<tr><td>([\s\S]*?)<\/td>/g)].map((m) => m[1].replace(/<small[\s\S]*?<\/small>/g, "").trim());
    const deve = e.h.map(esperado);
    if (tem.join("|") !== deve.join("|")) ruins.push(`${e.uf}: ${tem.join(" ")} ≠ ${deve.join(" ")}`);
    tem.filter((t) => /^\d\d\//.test(t)).forEach((t) => inteiras.push(`${e.uf} ${t}`));
    if (e.uf === "MS" && e.h.some((x) => x[1] === 202701)) ms = { tem, n: e.h.filter((x) => x[1] === 202701).length };
  }
  confere(`"Desde" nos 27 estados: o mês, e a data inteira só onde a norma começa no meio do mês (${inteiras.join(", ") || "nenhuma"})`, ruins.length === 0, ruins.slice(0, 3).join(" · "));
  if (ms) confere(`"Desde" em Mato Grosso do Sul: o valor da posse sai com 06/01/2027, e nenhuma linha com "jan/2027"`, ms.tem.filter((t) => t === "06/01/2027").length === ms.n && !ms.tem.includes("jan/2027"), ms.tem.join(" "));
}

// o conteúdo no HTML pronto contra a página viva (amostra de pessoas e cidades): roda sempre junto
{
  console.log("\n-- conteudo.mjs: o HTML pronto de pessoas e cidades contra a página viva");
  const rc = spawnSync(process.execPath, [path.join(RAIZ, "publicacao", "testes", "conteudo.mjs")], { stdio: "inherit", env: { ...process.env } });
  confere("conteudo.mjs: o HTML pronto diz o mesmo que a página viva (amostra de pessoas e cidades)", rc.status === 0, "veja as linhas acima");
}
console.log(`\n${total - falhas} de ${total} conferências sem falha.`);
process.exit(falhas ? 1 : 0);
