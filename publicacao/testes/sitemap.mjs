#!/usr/bin/env node
// Regra do <lastmod> do mapa do site (publicacao/lastmod.mjs): página que não mudou mantém a data; página que mudou ganha a data
// dos dados (nunca a de hoje); página nova fica sem data. Uso: node publicacao/testes/sitemap.mjs
import assert from "node:assert/strict";
import { atualizar, resumo } from "../lastmod.mjs";

const p1 = [["a", "<p>um</p>"], ["b", "<p>dois</p>"]];
// 1ª rodada: nada é conhecido, sem data
let r = atualizar({}, p1, "2026-12-15");
assert.deepEqual(r.datas, {}, "página nova sem lastmod");
// 2ª rodada, nada mudou, dados mais novos: continua sem data
r = atualizar(r.manifesto, p1, "2026-12-20");
assert.deepEqual(r.datas, {}, "sem mudança, sem data inventada");
// 3ª rodada: só a muda
r = atualizar(r.manifesto, [["a", "<p>um novo</p>"], ["b", "<p>dois</p>"]], "2026-12-22");
assert.deepEqual(r.datas, { a: "2026-12-22" }, "só a página que mudou ganha a data dos dados");
// 4ª rodada: dados mais novos, nada mudou: a data de a não anda
r = atualizar(r.manifesto, [["a", "<p>um novo</p>"], ["b", "<p>dois</p>"], ["c", "x"]], "2027-01-05");
assert.deepEqual(r.datas, { a: "2026-12-22" }, "página igual mantém a data; a nova (c) fica sem");
// 5ª rodada: b muda
r = atualizar(r.manifesto, [["a", "<p>um novo</p>"], ["b", "<p>dois!</p>"], ["c", "x"]], "2027-01-10");
assert.deepEqual(r.datas, { a: "2026-12-22", b: "2027-01-10" });
// metas comuns a todas as páginas (a data da rodada, por exemplo) não entram no resumo
const pg = (d) => `<head><meta name="dados-atualizados" content="${d}">\n<meta name="correcoes-paginas" content="x ${d}">\n<meta name="dados-leve" content="1"></head><body>texto</body>`;
assert.equal(resumo(pg("2026-12-17")), resumo(pg("2026-12-24")), "só o gerado_em do situacao.json mudou: o resumo é o mesmo");
assert.notEqual(resumo(pg("2026-12-17")), resumo(pg("2026-12-17").replace("texto", "outro")), "o corpo muda o resumo");
// as listas saíram do <head> para o /avisos.js: a página com o pedido dele e a de antes, com as <meta>, têm o mesmo resumo (o dia da troca não muda data nenhuma)
const antes = '<head><meta name="correcoes-paginas" content="x">\n<meta name="fontes-fora-de-dia" content="{}">\n</head><body>texto\n<script src="/app.js"></script></body>';
const depois = '<head></head><body>texto\n<script src="/avisos.js"></script>\n<script src="/app.js"></script></body>';
assert.equal(resumo(antes), resumo(depois), "o pedido do /avisos.js não é mudança de conteúdo");
// o cabeçalho e o rodapé (iguais em todas as páginas) não entram no resumo: um link novo no rodapé não muda a data de nenhuma página
const comMoldura = (rodape) => `<header class="cabecalho" id="cabecalho"><a href="/">início</a></header><main>texto</main><footer class="rodape"><p>${rodape}</p></footer>`;
assert.equal(resumo(comMoldura("a")), resumo(comMoldura("a · <a href=\"/brasil\">Brasil</a>")), "o rodapé não muda o resumo");
assert.notEqual(resumo(comMoldura("a")), resumo(comMoldura("a").replace("texto", "outro")), "mas o corpo muda");
r = atualizar(atualizar({}, [["z", pg("2026-12-17")]], "2026-12-17").manifesto, [["z", pg("2026-12-24")]], "2026-12-24");
assert.deepEqual(r.datas, {}, "sem mudança de conteúdo, sem data nova");
console.log("ok  sitemap: lastmod muda só com o conteúdo da página");
