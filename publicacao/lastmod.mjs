// Data de modificação de cada página do mapa do site (<lastmod>), sem inventar.
// O manifesto guarda, por endereço, o resumo (hash) do HTML pronto da página e a data em que esse HTML mudou pela última vez.
// - Página nova no manifesto: só se registra o resumo, sem data (não há como saber quando ela mudou; melhor sem lastmod).
// - Mesmo resumo: a data fica como estava (a página não mudou).
// - Resumo diferente: a data passa a ser a dos dados que a página mostra (a mais nova entre os arquivos de dados), nunca a do build.
import crypto from "node:crypto";

export const resumo = (html) => crypto.createHash("sha1").update(html).digest("hex").slice(0, 12);

// anterior: { caminho: [hash, data|null] }; paginas: [[caminho, html], ...]; dataDados: "AAAA-MM-DD"
// devolve { manifesto, datas } (datas: { caminho: "AAAA-MM-DD" } só dos que têm data)
export function atualizar(anterior, paginas, dataDados) {
  const manifesto = {}, datas = {};
  for (const [caminho, html] of paginas) {
    const h = resumo(html), ant = anterior[caminho];
    let d = null;
    if (ant) d = ant[0] === h ? ant[1] : dataDados;
    manifesto[caminho] = [h, d];
    if (d) datas[caminho] = d;
  }
  return { manifesto, datas };
}
