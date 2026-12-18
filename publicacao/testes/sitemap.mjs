#!/usr/bin/env node
// Regra do <lastmod> do mapa do site (publicacao/lastmod.mjs): página que não mudou mantém a data; página que mudou ganha a data
// dos dados (nunca a de hoje); página nova fica sem data. Uso: node publicacao/testes/sitemap.mjs
import assert from "node:assert/strict";
import { atualizar } from "../lastmod.mjs";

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
console.log("ok  sitemap: lastmod muda só com o conteúdo da página");
