// Data de modificação de cada página do mapa do site (<lastmod>), sem inventar.
// O manifesto guarda, por endereço, o resumo (hash) do HTML pronto da página e a data em que esse HTML mudou pela última vez.
// - Página nova no manifesto: só se registra o resumo, sem data (não há como saber quando ela mudou; melhor sem lastmod).
// - Mesmo resumo: a data fica como estava (a página não mudou).
// - Resumo diferente: a data passa a ser a dos dados que a página mostra (a mais nova entre os arquivos de dados), nunca a do build.
import crypto from "node:crypto";

// Metas do <head> que são iguais em todas as páginas e mudam a cada rodada (a data de atualização, a lista de páginas corrigidas, as
// fontes congeladas...): não são conteúdo da página, e entrando no resumo fariam as 8.976 páginas "mudarem" toda semana.
const METAS_COMUNS = /<meta name="(?:dado-n-cidades|dado-brasil-leitura|dado-capitais-bolso|dado-brasil|dados-atualizados|dados-bens|dados-interior|dados-interior-cargo|correcoes-paginas|fontes-congeladas|fontes-fora-de-dia|reservas-tce|endereco-do-site)"[^>]*>\n?/g;
// o pedido do /avisos.js (as listas que saíram do <head>): não é conteúdo, e sem isto todas as páginas "mudariam" no dia em que entrou
const PEDIDO_AVISOS = /<script src="\/avisos\.js"><\/script>\n/g;
// O cabeçalho e o rodapé também são iguais em todas as páginas (um link novo no rodapé não é mudança de conteúdo de 8.976 páginas)
const CABECALHO_E_RODAPE = /<header class="cabecalho"[\s\S]*?<\/header>|<footer class="rodape">[\s\S]*?<\/footer>/g;
export const resumo = (html) => crypto.createHash("sha1").update(html.replace(METAS_COMUNS, "").replace(PEDIDO_AVISOS, "").replace(CABECALHO_E_RODAPE, "")).digest("hex").slice(0, 12);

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
