#!/usr/bin/env node
// Confere, sobre todas as pessoas dos dados prontos (publicar/dados), que a frase "Ganha mais que X% dos brasileiros que trabalham" não sai onde o
// próprio site sabe que o valor é só parte do salário do cargo ou vem de outro órgão. Um caso novo nos dados sem a marca faz o teste falhar.
//   node publicacao/gerar.mjs && node publicacao/testes/comparacao.mjs
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { marcarSemComparacao, METADE } from "../comparacao.mjs";

const RAIZ = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const ler = (arq) => JSON.parse(fs.readFileSync(path.join(RAIZ, "publicar", "dados", arq), "utf8"));
const periodos = (p) => Object.entries(p.per || {}).filter(([, r]) => r && r.mg);
const noPeriodo = (p, k) => (p.t || []).filter((t) => t[1] > 0 && (k === "leg" || String(Math.floor(t[0] / 100)) === k));

// o que o site sabe, sem usar a regra: devolve as falhas
export function conferir({ judiciario = [], prefeituras = [], outros = [] }) {
  const f = [];
  for (const p of judiciario) for (const [k, r] of periodos(p)) {
    const sub = (r.cats || {}).subsidio || 0;
    if (!r.sc && (p.org === "TSE" || !sub)) f.push(`${p.id} ${k}: o tribunal não paga o subsídio e a comparação sai`);
    else if (!r.sc && sub / r.mg < METADE) f.push(`${p.id} ${k}: o tribunal paga só parte do subsídio e a comparação sai`);
    else if (r.sc && p.org !== "TSE" && sub / r.mg >= METADE) f.push(`${p.id} ${k}: recebe ali o subsídio e perdeu a comparação`);
  }
  for (const p of prefeituras) {
    const pagos = (p.t || []).filter((t) => t[1] > 0).length, zerados = (p.t || []).length - pagos, marcados = periodos(p).filter(([, r]) => r.sc);
    if (!p.ced) { if (marcados.length) f.push(`${p.id}: sem mês pago por outro órgão e perdeu a comparação`); continue; }
    // todos os meses marcados: nenhum período a mantém
    if (p.ced >= (p.t || []).length) for (const [k, r] of periodos(p)) { if (!r.sc && noPeriodo(p, k).length) f.push(`${p.id} ${k}: pago por outro órgão e a comparação sai`); }
    // há mais meses marcados do que meses zerados: algum mês marcado tem valor e entra na média do período inteiro
    else if (p.ced > zerados) { if (!((p.per || {}).leg || {}).sc) f.push(`${p.id}: mês pago por outro órgão entra na média e a comparação sai`); }
    else if (marcados.length) f.push(`${p.id}: os meses pagos por outro órgão estão zerados (fora da média) e perdeu a comparação`);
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
const inventados = () => ({
  judiciario: [{ id: "x-tse", org: "TSE", per: { 2025: { mg: 2, g: 8000, cats: { vantagens_eventuais: 8000 } } } },
    { id: "x-diferenca", org: "CNJ", per: { 2025: { mg: 2, g: 9000, cats: { subsidio: 9000 } } } },
    { id: "x-inteiro", org: "CNJ", per: { 2025: { mg: 2, g: 88000, cats: { subsidio: 88000 } } } }],
  prefeituras: [{ id: "x-cedido", cid: 1, tp: "se", ced: 2, t: [mes(1, 3000), mes(2, 3000)], per: { 2025: { mg: 2 }, leg: { mg: 2 } } },
    { id: "x-um-mes", cid: 1, tp: "se", ced: 1, t: [mes(1, 2000), mes(2, 20000), mes(3, 20000)], per: { 2025: { mg: 3 }, leg: { mg: 3 } } },
    { id: "x-zerado", cid: 1, tp: "se", ced: 1, t: [mes(1, 0), mes(2, 20000)], per: { 2025: { mg: 1 }, leg: { mg: 1 } } },
    { id: "x-colega", cid: 1, tp: "se", t: [mes(1, 20000), mes(2, 20000), mes(3, 20000)], per: { 2025: { mg: 3 }, leg: { mg: 3 } } }],
});
const cru = conferir(inventados());
for (const id of ["x-tse", "x-diferenca", "x-cedido", "x-um-mes"]) if (!cru.some((x) => x.startsWith(id))) falhas.push(`caso inventado ${id}: sem a marca, a conferência devia falhar`);
const marcado = inventados(); marcarSemComparacao(marcado);
falhas.push(...conferir(marcado).map((x) => "caso inventado, depois da regra: " + x));
for (const [p, sem] of [...marcado.judiciario, ...marcado.prefeituras].map((p) => [p, ["x-tse", "x-diferenca", "x-cedido", "x-um-mes"].includes(p.id)])) {
  if (!!p.per["2025"].sc !== sem) falhas.push(`caso inventado ${p.id}: ${sem ? "devia perder" : "devia manter"} a comparação`);
}
// 3. todas as pessoas dos dados
const jud = ler("indice/judiciario.json").p, pre = ler("prefeituras.json").p;
const outros = ["indice/dados.json", "indice/camaras.json", "indice/assembleias.json", "indice/governadores-pessoas.json"].flatMap((a) => ler(a).p);
falhas.push(...conferir({ judiciario: jud, prefeituras: pre, outros }));
// o arquivo inteiro do Judiciário diz o mesmo que a lista
const inteiro = new Map(ler("judiciario.json").p.map((p) => [p.id, p]));
for (const p of jud) for (const [k, r] of periodos(p)) if (!!r.sc !== !!((((inteiro.get(p.id) || {}).per || {})[k] || {}).sc)) falhas.push(`${p.id} ${k}: a lista e o arquivo inteiro divergem`);

if (falhas.length) { console.log(`FALHOU comparação (${falhas.length})`); for (const x of falhas.slice(0, 40)) console.log("  " + x); process.exit(1); }
const n = (l) => l.filter((p) => periodos(p).some(([, r]) => r.sc)).length;
console.log(`ok comparação: ${n(jud)} páginas de tribunais e ${n(pre)} de prefeituras sem a frase em algum período; ${jud.length + pre.length + outros.length} pessoas conferidas`);
