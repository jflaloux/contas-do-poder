// Quando a frase "Ganha mais que X% dos brasileiros que trabalham" não pode sair na página de uma pessoa: o valor mostrado não é o salário inteiro
// dela naquele cargo. O gerar.mjs grava em cada período (per[k]) só a marca sc = 1 ("sem comparação", sem o motivo); no app.js, podeComparar() é a
// única porta da frase. O teste publicacao/testes/comparacao.mjs percorre os dados prontos.
//   - tribunais: no período, o subsídio pago ali é, por mês, menos da metade do menor subsídio de ministro (é a diferença, uma gratificação ou um jeton);
//   - prefeituras: entra na média do período algum mês que a coleta marcou como pago por outro órgão (p.ced; mês zerado não entra na média).

// metade do menor subsídio de ministro de tribunal superior do período que o site cobre (95% de R$ 39.293,32, desde fev/2023)
export const METADE = 39293.32 * 0.95 / 2;
const doPeriodo = (k, mes) => k === "leg" || String(Math.floor(mes / 100)) === k;
const meio = (xs) => { const o = [...xs].sort((a, b) => a - b), i = o.length >> 1; return o.length % 2 ? o[i] : (o[i - 1] + o[i]) / 2; };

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

export function marcarSemComparacao({ judiciario = [], prefeituras = [] }) {
  for (const p of judiciario) {
    for (const [k, r] of Object.entries(p.per || {})) {
      if (r && r.mg && (((r.cats || {}).subsidio || 0) / r.mg) < METADE) r.sc = 1;
    }
  }
  for (const p of prefeituras) {
    const fora = mesesDeFora(p, prefeituras);
    for (const [k, r] of Object.entries(p.per || {})) if (r && [...fora].some((m) => doPeriodo(k, m))) r.sc = 1;
  }
}
