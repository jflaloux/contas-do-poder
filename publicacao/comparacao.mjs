// Quando a frase "Ganha mais que X% dos brasileiros que trabalham" não pode sair na página de uma pessoa: o valor mostrado não é o salário inteiro
// dela naquele cargo. O gerar.mjs grava em cada período (per[k]) só a marca sc = 1 ("sem comparação", sem o motivo); no app.js, podeComparar() é a
// única porta da frase. O teste publicacao/testes/comparacao.mjs percorre os dados prontos. O mês a mês com o salário separado só está nas folhas
// guardadas em dados/ (só leitura aqui).
//   - TSE e CNJ: no período, o subsídio inteiro não saiu ali na maioria dos meses pagos (é diferença, gratificação ou jeton);
//   - prefeituras, só quem a coleta marcou como pago por outro órgão (p.ced): entra na média do período algum mês marcado (mês zerado não entra) ou,
//     onde a folha separa o salário, algum mês com valor e sem salário.
import fs from "node:fs";
import path from "node:path";

export const ORGAOS_POR_MES = ["TSE", "CNJ"]; // nos outros tribunais, os ministros recebem ali o subsídio
// o subsídio de ministro de tribunal superior e de conselheiro do CNJ, pela lei: 95% do teto de cada época
const TETO = [[202302, 39293.32], [202304, 41650.92], [202402, 44008.52], [202502, 46366.19]];
export const inteiro = (mes) => TETO.reduce((v, [de, x]) => (de <= mes ? x : v), TETO[0][1]) * 0.95 - 2; // R$ 2 de folga no arredondamento
const PASTAS = { 2304400: "fortaleza", 2408102: "natal", 2611606: "recife", 2927408: "salvador", 3205309: "vitoria", 3304557: "rio_de_janeiro",
  3550308: "sp", 4106902: "curitiba", 4314902: "porto_alegre", 5002704: "campo_grande" };
export const chaveNome = (s) => String(s || "").normalize("NFKD").replace(/[^\x00-\x7f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const doPeriodo = (k, mes) => k === "leg" || String(Math.floor(mes / 100)) === k;
const meio = (xs) => { const o = [...xs].sort((a, b) => a - b), i = o.length >> 1; return o.length % 2 ? o[i] : (o[i - 1] + o[i]) / 2; };

function lerCsv(arq) {
  if (!fs.existsSync(arq)) return [];
  const campos = (l) => [...l.matchAll(/("(?:[^"]|"")*"|[^,]*)(,|$)/g)].slice(0, -1).map((m) => (m[1].startsWith('"') ? m[1].slice(1, -1).replace(/""/g, '"') : m[1]));
  const [cab, ...linhas] = fs.readFileSync(arq, "utf8").replace(/^\uFEFF/, "").split(/\r?\n/).filter(Boolean);
  const nomes = campos(cab);
  return linhas.map((l) => Object.fromEntries(campos(l + ",").map((v, i) => [nomes[i], v])));
}

// {porId: Map(id do ministro ou conselheiro do TSE e do CNJ -> Map(mês -> subsídio pago ali)), semSalario: Map(id do secretário -> Set(meses com valor
// e sem salário))}. Sem a folha de alguém do TSE ou do CNJ, a regra fica do lado seguro (sem comparação) e o teste falha.
export function lerFolhas(raiz, { judiciario = [], prefeituras = [] }) {
  const porId = new Map(), semSalario = new Map();
  for (const orgao of ORGAOS_POR_MES) {
    const meses = new Map(); // nome -> Map(mês -> subsídio)
    for (const r of lerCsv(path.join(raiz, "dados", "judiciario", orgao.toLowerCase(), "folha.csv"))) {
      const n = chaveNome(r.nome), m = +String(r.ano_mes).replace("-", "");
      if (!meses.has(n)) meses.set(n, new Map());
      meses.get(n).set(m, (meses.get(n).get(m) || 0) + (+r.subsidio || 0));
    }
    for (const p of judiciario) if (p.org === orgao) porId.set(p.id, meses.get(chaveNome(p.nc)) || meses.get(chaveNome(p.n)) || new Map());
  }
  for (const [cod, pasta] of Object.entries(PASTAS)) {
    const linhas = lerCsv(path.join(raiz, "dados", "municipios", pasta, "prefeitura_remuneracao.csv"));
    if (!linhas.length || !("basica" in linhas[0])) continue; // a folha não separa o salário
    const soma = new Map(); // nome|mês -> [salário, tudo]
    for (const r of linhas) {
      const c = `${chaveNome(r.nome)}|${r.aaaamm}`, a = soma.get(c) || soma.set(c, [0, 0]).get(c);
      a[0] += +r.basica || 0;
      a[1] += ["basica", "decimo", "natalina", "ferias", "eventuais", "indenizatorias", "jetons", "outros"].reduce((t, x) => t + (+r[x] || 0), 0);
    }
    for (const p of prefeituras) {
      if (String(p.cid) !== cod || !p.ced) continue;
      const nome = p.id.replace(/^pre-\d+-/, "");
      semSalario.set(p.id, new Set((p.t || []).filter((t) => { const a = soma.get(`${nome}|${t[0]}`); return t[1] > 0 && a && a[0] <= 0 && a[1] > 0; }).map((t) => t[0])));
    }
  }
  return { porId, semSalario };
}

// os meses (aaaamm) de cada secretário com p.ced que entram na média (valor acima de zero) e vieram de outro órgão. A coleta só grava quantos meses
// marcou; quais, sai assim: todos, quando marcou todos; nenhum com valor, quando os zerados explicam a contagem; senão, os de menos de 30% do
// secretário do meio naquele mês (a regra de Fortaleza, coleta/prefeituras/fortaleza.py). Se a conta não fechar, na dúvida, todos os meses.
export function mesesDeFora(p, pessoas) {
  if (!p.ced) return new Set();
  const pagos = (p.t || []).filter((t) => t[1] > 0), zerados = (p.t || []).length - pagos.length;
  if (p.ced >= (p.t || []).length) return new Set(pagos.map((t) => t[0]));
  if (p.ced <= zerados) return new Set();
  const baixos = pagos.filter(([mes, v]) => {
    const xs = pessoas.filter((q) => q.cid === p.cid && q.tp === p.tp).flatMap((q) => (q.t || []).filter((t) => t[0] === mes && t[1] > 0).map((t) => t[1]));
    return xs.length && v < 0.3 * meio(xs);
  }).map((t) => t[0]);
  return new Set(baixos.length >= p.ced - zerados ? baixos : pagos.map((t) => t[0]));
}

export function marcarSemComparacao({ judiciario = [], prefeituras = [], folhas = { porId: new Map(), semSalario: new Map() } }) {
  for (const p of judiciario) {
    if (!ORGAOS_POR_MES.includes(p.org)) continue;
    const sub = folhas.porId.get(p.id) || new Map();
    for (const [k, r] of Object.entries(p.per || {})) {
      if (!r || !r.mg) continue;
      const pagos = (p.t || []).filter((t) => t[1] > 0 && doPeriodo(k, t[0]));
      if (!(pagos.filter((t) => (sub.get(t[0]) || 0) >= inteiro(t[0])).length * 2 > pagos.length)) r.sc = 1;
    }
  }
  for (const p of prefeituras) {
    const fora = new Set(p.ced ? [...mesesDeFora(p, prefeituras), ...(folhas.semSalario.get(p.id) || [])] : []);
    for (const [k, r] of Object.entries(p.per || {})) if (r && [...fora].some((m) => doPeriodo(k, m))) r.sc = 1;
  }
}
