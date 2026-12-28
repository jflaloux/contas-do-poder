#!/usr/bin/env node
// Confere, sobre todas as pessoas dos dados prontos (publicar/dados), que a frase "Ganha mais que X% dos brasileiros que trabalham" não sai onde o
// próprio site sabe que o valor é só parte do salário do cargo ou vem de outro órgão. Um caso novo nos dados sem a marca faz o teste falhar.
//   node publicacao/gerar.mjs && node publicacao/testes/comparacao.mjs
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { marcarSemComparacao, lerFolhas, inteiro, chaveNome } from "../comparacao.mjs";

const RAIZ = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const ler = (arq) => JSON.parse(fs.readFileSync(path.join(RAIZ, "publicar", "dados", arq), "utf8"));
const periodos = (p) => Object.entries(p.per || {}).filter(([, r]) => r && r.mg);
const noPeriodo = (p, k) => (p.t || []).filter((t) => t[1] > 0 && (k === "leg" || String(Math.floor(t[0] / 100)) === k));

// as folhas mês a mês, lidas aqui por conta própria (sem o lerFolhas): a falta do arquivo ou da coluna é falha
function folha(falhas, partes, colunas) {
  const arq = path.join(RAIZ, "dados", ...partes);
  if (!fs.existsSync(arq)) { falhas.push(`falta a folha ${partes.join("/")}`); return []; }
  const separar = (l) => (l + ",").split(/,(?=(?:[^"]*"[^"]*")*[^"]*$)/).slice(0, -1).map((x) => x.replace(/^"|"$/g, ""));
  const [cab, ...linhas] = fs.readFileSync(arq, "utf8").replace(/^\uFEFF/, "").trim().split(/\r?\n/).map(separar);
  const sem = colunas.filter((c) => !cab.includes(c));
  if (sem.length) { falhas.push(`a folha ${partes.join("/")} não tem a coluna ${sem.join(", ")}`); return []; }
  return linhas.map((l) => Object.fromEntries(cab.map((c, i) => [c, l[i]])));
}
function folhasDoTeste(falhas, { judiciario, prefeituras }) {
  const porId = new Map(), semSalario = new Map();
  for (const orgao of ["TSE", "CNJ"]) {
    const linhas = folha(falhas, ["judiciario", orgao.toLowerCase(), "folha.csv"], ["ano_mes", "nome", "subsidio"]);
    for (const p of judiciario.filter((x) => x.org === orgao)) {
      const m = new Map();
      for (const r of linhas) if ([chaveNome(p.nc), chaveNome(p.n)].includes(chaveNome(r.nome))) { const mm = +r.ano_mes.replace("-", ""); m.set(mm, (m.get(mm) || 0) + (+r.subsidio || 0)); }
      porId.set(p.id, m);
    }
  }
  for (const [cid, pasta] of [[2408102, "natal"], [2927408, "salvador"]]) {
    const linhas = folha(falhas, ["municipios", pasta, "prefeitura_remuneracao.csv"], ["aaaamm", "nome", "basica"]);
    for (const p of prefeituras.filter((x) => x.cid === cid && x.ced)) {
      const dele = linhas.filter((r) => p.id === `pre-${cid}-${chaveNome(r.nome)}`);
      if (!dele.length) falhas.push(`${p.id}: não está na folha de ${pasta}`);
      semSalario.set(p.id, new Set((p.t || []).filter((t) => { const m = dele.filter((r) => +r.aaaamm === t[0]); return t[1] > 0 && m.length && m.every((r) => !(+r.basica)); }).map((t) => t[0])));
    }
  }
  return { porId, semSalario };
}

// o que o site sabe, sem usar a regra: devolve as falhas. folhas: o subsídio e o salário mês a mês (de dados/)
export function conferir({ judiciario = [], prefeituras = [], outros = [], folhas }) {
  const f = [];
  for (const p of judiciario) {
    if (p.org !== "TSE" && p.org !== "CNJ") { for (const [k, r] of periodos(p)) if (r.sc) f.push(`${p.id} ${k}: perdeu a comparação fora do TSE e do CNJ`); continue; }
    const sub = folhas.porId.get(p.id);
    if (!sub || !sub.size) f.push(`${p.id}: sem a folha mês a mês do tribunal para conferir`);
    for (const [k, r] of periodos(p)) {
      const pagos = noPeriodo(p, k), inteiros = pagos.filter((t) => ((sub && sub.get(t[0])) || 0) >= inteiro(t[0])).length;
      if (!r.sc && !(r.cats || {}).subsidio) f.push(`${p.id} ${k}: o tribunal não paga o subsídio e a comparação sai`);
      else if (!r.sc && inteiros * 2 <= pagos.length) f.push(`${p.id} ${k}: o subsídio inteiro não sai na maioria dos meses e a comparação sai`);
      else if (r.sc && pagos.length && inteiros === pagos.length) f.push(`${p.id} ${k}: recebe ali o subsídio inteiro todo mês e perdeu a comparação`);
    }
  }
  // o secretário do meio, entre os não marcados da cidade, num mês
  const doMeio = (p, mes) => { const xs = prefeituras.filter((q) => q.cid === p.cid && q.tp === p.tp && !q.ced).flatMap((q) => (q.t || []).filter((t) => t[0] === mes && t[1] > 0).map((t) => t[1])).sort((a, b) => a - b); return xs.length ? (xs[(xs.length - 1) >> 1] + xs[xs.length >> 1]) / 2 : null; };
  for (const p of prefeituras) {
    if (!p.ced) { for (const [k, r] of periodos(p)) if (r.sc) f.push(`${p.id} ${k}: não é marcado e perdeu a comparação`); continue; }
    const semSal = folhas.semSalario.get(p.id) || new Set(), todos = (p.t || []).filter((t) => t[1] > 0), zerados = (p.t || []).length - todos.length;
    // quais meses a coleta marcou, refeito aqui: todos, quando marcou todos; nenhum com valor, quando os zerados explicam a contagem; senão, os de
    // menos de 30% do secretário do meio (a regra de Fortaleza); se a conta não fechar, todos
    const baixos = todos.filter((t) => { const xs = prefeituras.filter((q) => q.cid === p.cid && q.tp === p.tp).flatMap((q) => (q.t || []).filter((x) => x[0] === t[0] && x[1] > 0).map((x) => x[1])).sort((a, b) => a - b); return xs.length && t[1] < 0.3 * ((xs[(xs.length - 1) >> 1] + xs[xs.length >> 1]) / 2); });
    const marcadosMes = new Set((p.ced >= (p.t || []).length ? todos : p.ced <= zerados ? [] : baixos.length >= p.ced - zerados ? baixos : todos).map((t) => t[0]));
    const menor = (t) => { const m = doMeio(p, t[0]); return m === null || t[1] < m - 2; };
    // cada ano e o período todo
    for (const [k, r] of periodos(p)) {
      const pagos = noPeriodo(p, k);
      if (!pagos.length) continue;
      const parciais = pagos.filter((t) => semSal.has(t[0]) || (marcadosMes.has(t[0]) && menor(t))).length;
      if (!!r.sc !== parciais * 2 >= pagos.length) f.push(`${p.id} ${k}: ${parciais} de ${pagos.length} meses parciais, e a comparação ${r.sc ? "saiu da página" : "sai"}`);
    }
  }
  for (const p of outros) for (const [k, r] of periodos(p)) if (r.sc) f.push(`${p.id} ${k}: marca fora dos tribunais e das prefeituras`);
  return f;
}

const falhas = [];
// 1. uma porta só: toda chamada da frase no app.js passa por podeComparar
const app = fs.readFileSync(path.join(RAIZ, "site", "app.js"), "utf8").split("\n");
app.forEach((l, i) => {
  if (/(frasePop|estatisticaPop|acimaDeQuemTrabalha)\(/.test(l) && !/podeComparar\(|function (estatisticaPop|acimaDeQuemTrabalha)\(|const (frasePop =|v = acimaDeQuemTrabalha)/.test(l)) falhas.push(`app.js:${i + 1}: a frase sai sem passar por podeComparar`);
});
// 2. os casos inventados: sem a marca, a conferência falha; com a regra, passa, e quem recebe o subsídio inteiro fica com a frase
const mes = (m, v) => [202500 + m, v, 0];
const tres = (v) => [mes(3, v), mes(4, v), mes(5, v)];
const todoInteiro = 44047.88;
const sec = (id, ced, t) => ({ id, cid: 1, tp: "se", ...(ced ? { ced } : {}), t, per: { 2025: { mg: t.filter((x) => x[1] > 0).length }, leg: { mg: t.filter((x) => x[1] > 0).length } } });
// secretário de outra cidade, com os períodos tirados dos meses
const comAnos = (id, cid, ced, t) => ({ id, cid, tp: "se", ...(ced ? { ced } : {}), t,
  per: Object.fromEntries([...new Set(t.map((x) => String(Math.floor(x[0] / 100)))), "leg"].map((k) => [k, { mg: t.filter((x) => x[1] > 0 && (k === "leg" || String(Math.floor(x[0] / 100)) === k)).length }])) });
const DOIS_ANOS = [202501, 202502, 202503, 202601, 202602, 202603], QUATRO = [202503, 202504, 202505, 202506];
const meses = (ms, vs) => ms.map((m, i) => [m, vs[i], 0]);
const inventados = () => ({
  judiciario: [{ id: "x-jeton", org: "TSE", t: tres(8000), per: { 2025: { mg: 3, cats: { vantagens_eventuais: 24000 } } } },
    { id: "x-sessenta", org: "CNJ", t: tres(todoInteiro * 0.6), per: { 2025: { mg: 3, cats: { subsidio: todoInteiro * 1.8 } } } },
    { id: "x-inteiro", org: "CNJ", t: tres(todoInteiro), per: { 2025: { mg: 3, cats: { subsidio: todoInteiro * 2.7 } } } },
    // metade exata dos meses com o subsídio inteiro: perde
    { id: "x-metade-cnj", org: "CNJ", t: meses(QUATRO, [todoInteiro, todoInteiro, todoInteiro, todoInteiro]), per: { 2025: { mg: 4, cats: { subsidio: todoInteiro * 3.2 } } } }],
  prefeituras: [sec("x-cedido", 3, tres(3000)),
    sec("x-so-jeton", 1, [mes(2, 0), mes(3, 9000), mes(4, 9000), mes(5, 25000)]),
    sec("x-igual", 3, tres(20000)), // marcado pelo vínculo, e recebe o mesmo que os colegas
    sec("x-um-mes", 1, [mes(3, 2000), mes(4, 20000), mes(5, 20000)]),
    sec("x-zerado", 1, [mes(3, 0), mes(4, 20000), mes(5, 20000)]),
    sec("x-colega", 0, tres(20000)),
    // parte dos meses marcada: perde a frase em 2025 (2 de 3) e a mantém em 2026 e no período todo (2 de 6)
    comAnos("x-um-ano", 2, 2, meses(DOIS_ANOS, [3000, 3000, 20000, 20000, 20000, 20000])),
    comAnos("x-colega-a", 2, 0, meses(DOIS_ANOS, [20000, 20000, 20000, 20000, 20000, 20000])),
    comAnos("x-colega-b", 2, 0, meses(DOIS_ANOS, [20000, 20000, 20000, 20000, 20000, 20000])),
    // metade exata dos meses parcial (2 de 4): perde
    comAnos("x-metade", 3, 4, meses(QUATRO, [15000, 15000, 20000, 20000])),
    comAnos("x-colega-c", 3, 0, meses(QUATRO, [20000, 20000, 20000, 20000]))],
  folhas: { semFolha: new Set(), semSalario: new Map([["x-so-jeton", new Set([202503, 202504])]]),
    porId: new Map([["x-jeton", new Map(tres(0))], ["x-sessenta", new Map(tres(todoInteiro * 0.6))],
      // o mês de entrada vem pela metade: a maioria inteira basta
      ["x-inteiro", new Map([[202503, todoInteiro / 2], [202504, todoInteiro], [202505, todoInteiro]])],
      ["x-metade-cnj", new Map(QUATRO.map((m, i) => [m, i < 2 ? todoInteiro : todoInteiro * 0.6]))]]) },
});
// em que períodos cada caso inventado perde a frase (os que não estão aqui a mantêm em todos)
const PERDEM = { "x-jeton": ["2025"], "x-sessenta": ["2025"], "x-metade-cnj": ["2025"], "x-cedido": ["2025", "leg"], "x-so-jeton": ["2025", "leg"],
  "x-um-ano": ["2025"], "x-metade": ["2025", "leg"] };
const cru = conferir(inventados());
for (const id of Object.keys(PERDEM)) if (!cru.some((x) => x.startsWith(`${id} `) || x.startsWith(`${id}:`))) falhas.push(`caso inventado ${id}: sem a marca, a conferência devia falhar`);
const marcado = inventados(); marcarSemComparacao(marcado);
falhas.push(...conferir(marcado).map((x) => "caso inventado, depois da regra: " + x));
for (const p of [...marcado.judiciario, ...marcado.prefeituras]) for (const [k, r] of periodos(p)) {
  const sem = (PERDEM[p.id] || []).includes(k);
  if (!!r.sc !== sem) falhas.push(`caso inventado ${p.id} ${k}: ${sem ? "devia perder" : "devia manter"} a comparação`);
}

// 3. todas as pessoas dos dados
const jud = ler("judiciario.json").p, lista = ler("indice/judiciario.json").p, pre = ler("prefeituras.json").p;
const outros = ["indice/dados.json", "indice/camaras.json", "indice/assembleias.json", "indice/governadores-pessoas.json"].flatMap((a) => ler(a).p);
falhas.push(...conferir({ judiciario: jud, prefeituras: pre, outros, folhas: folhasDoTeste(falhas, { judiciario: jud, prefeituras: pre }) }));
// Natal, o caso que já escapou: só o jeton em parte de 2025
const natal = pre.find((p) => p.id === "pre-2408102-yraguacy-araujo-almeida-de-souza");
for (const k of ["2025", "leg"]) if (!natal || !((natal.per || {})[k] || {}).sc) falhas.push(`${natal ? natal.id : "o secretário de Natal"} ${k}: devia estar sem a comparação`);
// sem as folhas, o build fica do lado seguro e avisa: ninguém que depende delas fica com a frase
const avisos = [], copia = JSON.parse(JSON.stringify({ judiciario: jud, prefeituras: pre }));
for (const p of [...copia.judiciario, ...copia.prefeituras]) for (const r of Object.values(p.per || {})) if (r) delete r.sc;
marcarSemComparacao({ ...copia, folhas: lerFolhas(path.join(RAIZ, "nao-existe"), copia, (m) => avisos.push(m)) });
if (avisos.length < 3) falhas.push("sem as folhas, o build devia avisar de cada uma");
for (const p of copia.judiciario) if ((p.org === "TSE" || p.org === "CNJ") && periodos(p).some(([, r]) => !r.sc)) falhas.push(`${p.id}: sem a folha do tribunal, a comparação devia sair da página`);
for (const p of copia.prefeituras) if (p.ced && (p.cid === 2408102 || p.cid === 2927408) && periodos(p).some(([, r]) => !r.sc)) falhas.push(`${p.id}: sem a folha da cidade, a comparação devia sair da página`);

// a lista leve do Judiciário diz o mesmo que o arquivo inteiro
const leve = new Map(lista.map((p) => [p.id, p]));
for (const p of jud) for (const [k, r] of periodos(p)) if (!!r.sc !== !!((((leve.get(p.id) || {}).per || {})[k] || {}).sc)) falhas.push(`${p.id} ${k}: a lista e o arquivo inteiro divergem`);

if (falhas.length) { console.log(`FALHOU comparação (${falhas.length})`); for (const x of falhas.slice(0, 40)) console.log("  " + x); process.exit(1); }
const n = (l) => l.filter((p) => periodos(p).some(([, r]) => r.sc)).length;
console.log(`ok comparação: ${n(jud)} páginas de tribunais e ${n(pre)} de prefeituras sem a frase em algum período; ${jud.length + pre.length + outros.length} pessoas conferidas`);
