#!/usr/bin/env node
// Testes do site: abre cada tipo de página no Chrome (celular e computador, tema claro e escuro) e confere
//   1. funcional: sem erro no console, sem exceção, sem arquivo que não carrega (404), título, um só h1, página
//      terminada (sem "Carregando…"), sem rolagem horizontal, sem cookies próprios (a /sobre diz que não há) e o que cada
//      página tem de mostrar;
//   2. CLS (quanto a página pula enquanto carrega): até 0,1 ("bom", pelo Google);
//   3. axe-core (acessibilidade, contraste incluído): nenhuma violação. O axe não vem com o repositório: veja --baixar-axe.
//   4. Google Analytics só em produção: o gtag carrega em contasdopoder.com e www.contasdopoder.com e em mais nenhum endereço.
// O LCP e o tempo de cada página saem no relatório, sem valer como falha.
//
// Uso (da raiz do repositório; antes, node publicacao/gerar.mjs):
//   node publicacao/testes/rodar.mjs                   roda tudo, com o servidor local (publicacao/servir.mjs) numa porta própria
//   node publicacao/testes/rodar.mjs --completo        os 4 perfis (celular e computador, claro e escuro) em vez de 2
//   node publicacao/testes/rodar.mjs --perfis=celular-escuro,computador-claro   só esses perfis (por exemplo, os dois que a rodada sem --completo deixa de fora)
//   node publicacao/testes/rodar.mjs --paginas=atualizacao,indice     só estas (nomes da lista abaixo)
//   node publicacao/testes/rodar.mjs --rapido          modo rápido, para o meio do trabalho: uma página de cada tipo, 2 perfis (uns 3 min)
//   node publicacao/testes/rodar.mjs --mudou           o rápido mais as páginas dos assuntos que o seu git diff toca (ver GRUPOS). A suíte
//                                                      completa (--completo, sem --rapido) continua sendo a que vale antes do commit
//   node publicacao/testes/regras.mjs                  as regras de cálculo com casos inventados e a concordância entre o HTML pronto e a página
//   node publicacao/testes/rodar.mjs --analytics       com --paginas, roda também a conferência do Google Analytics (sem --paginas ela já roda; --sem-analytics a corta)
//   node publicacao/testes/rodar.mjs --url=http://localhost:8000      usa um servidor que já está rodando (a conferência do Analytics só roda em localhost)
//   node publicacao/testes/rodar.mjs --capturas=/tmp/capturas         guarda uma imagem de cada página
//   node publicacao/testes/rodar.mjs --baixar-axe      baixa o axe-core (uma vez) para o cache e roda
// Precisa só do Node (22 ou mais novo) e do Chrome. Nenhum pacote do npm; nada disso entra no build do Cloudflare Pages.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import crypto from "node:crypto";
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { abrirNavegador, espera } from "./cdp.mjs";

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
const SITE = path.join(RAIZ, "site"), PUBLICAR = path.join(RAIZ, "publicar");
const arg = (nome) => { const a = process.argv.find((x) => x === `--${nome}` || x.startsWith(`--${nome}=`)); return a === undefined ? null : a.includes("=") ? a.split("=").slice(1).join("=") : true; };

// ------------------------------------------------------------------ axe-core
const AXE_VERSAO = "4.10.2";
const AXE_URL = `https://cdnjs.cloudflare.com/ajax/libs/axe-core/${AXE_VERSAO}/axe.min.js`;
const AXE_SHA256 = process.env.AXE_SHA256 || "b511cd9dec01c76f4b2ad1723b66b6db37d4c2eb4ed199076e1829d9ee7b75e3"; // do axe.min.js 4.10.2 do cdnjs, baixado em 02/10/2026; a baixa só grava o arquivo se bater
const AXE_ARQ = process.env.AXE_JS || path.join(os.homedir(), ".cache", "contas-do-poder", `axe-core-${AXE_VERSAO}.min.js`);
async function baixarAxe() {
  console.log(`Baixando o axe-core ${AXE_VERSAO} de ${AXE_URL} para ${AXE_ARQ}`);
  const r = await fetch(AXE_URL);
  if (!r.ok) throw new Error(`o servidor respondeu ${r.status}`);
  const corpo = Buffer.from(await r.arrayBuffer());
  const hash = crypto.createHash("sha256").update(corpo).digest("hex");
  console.log(`  ${corpo.length} bytes, SHA-256 ${hash}`);
  if (AXE_SHA256 && hash !== AXE_SHA256) throw new Error("a impressão digital não bate com AXE_SHA256: arquivo não gravado");
  fs.mkdirSync(path.dirname(AXE_ARQ), { recursive: true });
  fs.writeFileSync(AXE_ARQ, corpo);
}

// ------------------------------------------------------------------ as páginas
const lerDados = (arq) => JSON.parse(fs.readFileSync(path.join(SITE, "dados", arq), "utf8"));
const ENDERECOS = lerDados("enderecos.json").p;
// para o teste da lista das páginas corrigidas (no /avisos.js): a função do app.js que a desfaz e a lista que ela tem de devolver (o mesmo filtro do gerar.mjs)
const PAGINAS_CORRIGIDAS = fs.readFileSync(path.join(SITE, "app.js"), "utf8").match(/const paginasCorrigidas = ([\s\S]*?);\n  function avisoCorrecoes/)[1];
const REFS_DADOS = [...new Set(lerDados("correcoes.json").c.flatMap((c) => c.paginas || []))].filter((r) => /^[A-Za-z0-9/_-]+$/.test(r));
// só ids com página no build (antes da posse de 06/01/2027, o eleito já tem endereço em enderecos.json mas ainda não tem página)
const primeiro = (prefixo) => { const id = Object.keys(ENDERECOS).filter((k) => k.startsWith(prefixo) && fs.existsSync(path.join(PUBLICAR, `${ENDERECOS[k]}.html`))).sort()[0]; return id ? `/${ENDERECOS[id]}` : null; };
// o último mês do governo federal (Portal) e o geral (Câmara e Senado), alguém com os dois cargos e dados depois do mês do Portal, e um endereço
// sem página no build (um eleito antes da posse)
const EXEC_T = (() => { const D = lerDados("dados.json"), M = D.meta, nome = (m) => ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"][(m % 100) - 1];
  const exec = M.ultimo_mes_executivo || M.ultimo_mes;
  const j = D.p.find((p) => p.k === "j" && ENDERECOS[p.id] && Math.floor(M.ultimo_mes / 100) === 2026 && (p.t || []).some((t) => t[0] === M.ultimo_mes));
  return { exec: nome(exec), anoExec: Math.floor(exec / 100), geral: nome(M.ultimo_mes), atrasado: exec < M.ultimo_mes, doisCargos: j && j.id }; })();
const SEM_PAGINA = Object.entries(ENDERECOS).filter(([id, c]) => id.startsWith("gov-") && !fs.existsSync(path.join(PUBLICAR, `${c}.html`))).map(([, c]) => c).sort()[0] || null;
// o Comparar de uma pessoa (id) com outra (nome): o que a linha dos gastos e a do custo dizem, sem "R$ 0" de dado que falta
// o arquivo do dados com o campo ve, antes de ele existir: os meses (lista) ou o ano inteiro (texto, com mc 0 e sem verba)
const ESPERA = "est-28-260001646921";
function simularEspera(q) {
  return (c) => {
    if (c !== "/dados/indice/assembleias.json" && c !== `/dados/pessoa/${ESPERA}.json`) return null;
    const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8"));
    const mes = JSON.parse(fs.readFileSync(path.join(PUBLICAR, "dados", "pessoa", `${ESPERA}.json`), "utf8")).t.map((t) => t[0]);
    const ve = typeof q === "string" ? mes.filter((m) => String(Math.floor(m / 100)) === q) : q;
    if (c.startsWith("/dados/pessoa/")) { for (const t of d.t) if (ve.includes(t[0])) t[2] = 0; return JSON.stringify(d); }
    const p = d.p.find((x) => x.id === ESPERA), r = p.per["2026"];
    p.ve = ve;
    if (typeof q === "string") { r.mc = 0; r.c = 0; r.cf = 0; delete r.cats.verba_gabinete; } else r.mc = Math.max(1, r.mc - 1);
    return JSON.stringify(d);
  };
}
// campos que o dados acrescenta depois do código: o arquivo publicado com o campo, antes de ele existir. mudaPessoa(p, meses, meta) mexe na pessoa da lista
// leve e na meta; os meses de semVerba ficam com c = 0 no mês a mês
function simularCampo(id, indice, mudaPessoa, semVerba = () => false) {
  return (c) => {
    if (c !== `/dados/indice/${indice}` && c !== `/dados/pessoa/${id}.json`) return null;
    const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8"));
    if (c.startsWith("/dados/pessoa/")) { for (const t of d.t) if (semVerba(t[0])) t[2] = 0; return JSON.stringify(d); }
    mudaPessoa(d.p.find((x) => x.id === id), d.meta);
    return JSON.stringify(d);
  };
}
const RS_VN = "est-43-210001620198", CUIABA = "ver-5103403-110002017762", RIO = "ver-3304557-390", RECIFE = "ver-2611606-145";
// o mês parcial do Congresso (meta.media_ate), antes de o dados publicar o campo. mudaPer(per) mexe nos períodos da lista leve; mudaT(t), no mês a mês
const ATE = { g: 202611, c: 202608, e: 202607 };
function simularParcial(id, mudaPer = () => {}, mudaT = (t) => t) {
  return (c) => {
    if (c !== "/dados/indice/dados.json" && c !== `/dados/pessoa/${id}.json`) return null;
    const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8"));
    if (c.startsWith("/dados/pessoa/")) { d.t = mudaT(d.t); return JSON.stringify(d); }
    d.meta.media_ate = { d: ATE, s: ATE };
    const per = d.p.find((x) => x.id === id).per, serie = JSON.parse(fs.readFileSync(path.join(PUBLICAR, "dados", "pessoa", `${id}.json`), "utf8")).t;
    // os meses em curso (mgf, mcf, mef), quando os dados do build ainda não os trazem
    for (const [k, r] of Object.entries(per)) for (const x of ["g", "c", "e"]) if (!(`m${x}f` in r)) r[`m${x}f`] = Math.min(r[`m${x}`], serie.filter((t) => (k === "leg" || String(Math.floor(t[0] / 100)) === k) && t[0] > ATE[x]).length);
    mudaPer(per);
    return JSON.stringify(d);
  };
}
// só um mês em 2026 (ou 2027), todo parcial: sem média de nenhuma parte
const soUmMes = (mes) => (per) => {
  const k = String(Math.floor(mes / 100));
  per[k] = { m: 1, mg: 1, mc: 1, me: 1, mgf: 1, mcf: 1, mef: 1, g: 10000, gfv: 10000, c: 500, cfv: 500, e: 90000, efv: 90000, pm: 0, mp: 0, pu: 10, cats: { salario: 10000, cota_parlamentar: 500, assessores_gabinete: 90000 }, catsfv: { salario: 10000, cota_parlamentar: 500, assessores_gabinete: 90000 } };
};
const tUmMes = (mes) => () => [[mes, 10000, 500, 90000, 10, 0]];
const IDS_COMP = (() => {
  const D = lerDados("dados.json"), J = lerDados("judiciario.json");
  const de = (f) => ((J.p || []).filter((p) => ENDERECOS[p.id] && p.per["2025"] && p.per["2025"].m >= 3 && f(p)).sort((a, b) => a.n.localeCompare(b.n))[0] || {}).n || "";
  const sen = D.p.filter((p) => p.k === "s" && p.x && p.per["2025"] && p.per["2025"].m === 12 && ENDERECOS[p.id]).sort((a, b) => (a.id < b.id ? -1 : 1))[0] || {};
  return { senador: sen.id, nomeSenador: sen.n, prefeito: (lerDados("prefeituras.json").p.find((p) => p.n === "Ricardo Nunes") || {}).id, stf: de((p) => p.org === "STF" && !p.per["2025"].c), diarias: de((p) => p.per["2025"].c > 0) };
})();
function comparar(nome, id, outro, q) {
  return { nome, acao: true, url: ENDERECOS[id] && outro ? `/${ENDERECOS[id]}?periodo=2025` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      const campo = document.querySelector("#busca-comparar"); if (!campo) return ["sem o campo Comparar"];
      campo.focus(); await esp(2500); campo.value = ${JSON.stringify(outro)}; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(600);
      const b = [...document.querySelectorAll("#comparar .sugestoes button")].find((x) => x.textContent.includes(${JSON.stringify(outro)})); if (!b) return ["a busca do Comparar não achou " + ${JSON.stringify(outro)}];
      b.click(); await esp(900);
      const linhas = [...document.querySelectorAll("#comparar .comp-tabela tbody tr")].map((tr) => [...tr.cells].map((c) => limpo(c.textContent)));
      if (!linhas.length) return ["sem a tabela"];
      const de = (n) => linhas.find((l) => l[0] === n), g = de("Gastos do mandato ou do cargo"), c = de("Custo por mês");
      const gastos = ${JSON.stringify(q.gastos)};
      // lado: a coluna de quem é do governo federal; publicado: a de quem teve os dois cargos (nada dele pode virar "não publicados")
      const lado = ${q.lado || 0}, pub = ${q.publicado || 0};
      if (lado) {
        if (g && (g[1] === "não publicados" || g[2] === "não publicados" || g[3] === "não se compara")) f.push("os gastos publicados se comparam: " + JSON.stringify(g));
        for (const l of linhas) {
          if (/^(Cota|Verba|Equipe|Pessoas na|Por pessoa)/.test(l[0])) {
            const quer = /^(Cota|Verba)/.test(l[0]) ? "não se aplica" : "não publicados";
            if (l[lado] !== quer || l[3] !== "não se compara") f.push("devia dizer " + quer + " e não se compara: " + JSON.stringify(l));
            if (pub && /não (publicados|se aplica)/.test(l[pub])) f.push("o publicado de quem teve os dois cargos sumiu: " + JSON.stringify(l));
          }
        }
        if (!linhas.some((l) => /^Cota/.test(l[0]))) f.push("sem a linha da cota");
      } else if (!gastos) { if (g) f.push("a linha dos gastos não devia aparecer: " + JSON.stringify(g)); }
      else if (!g || !g[2].endsWith(gastos[1]) || g[3] !== gastos[2]) f.push("a linha dos gastos devia dizer " + gastos[1] + " e " + gastos[2] + ": " + JSON.stringify(g));
      if (!c || (c[3] === "não se compara") !== ${q.custo === "não se compara"}) f.push("o custo por mês: " + JSON.stringify(c));
      const semDado = linhas.filter((l) => /Gastos|Equipe|Pessoas|Por pessoa|Cota|Verba/.test(l[0]) && (l[2] === "R$ 0" || l[2] === "0"));
      if (semDado.length) f.push("R$ 0 onde o dado não é publicado: " + JSON.stringify(semDado));
      if (!${q.nota}.test(limpo(document.querySelector("#comparar").innerText))) f.push("sem a nota: " + limpo(document.querySelector("#comparar").innerText).slice(-400));
      return f; })()` };
}
// o que cada página tem de ter (seletor e quantidade mínima); sem "ter", só valem as conferências comuns
// o primeiro (por id) que recebeu 13º em 2025 (dados.json): a linha do 13º só existe para quem recebeu
const primeiroCom13 = (prefixo) => {
  try {
    const D = lerDados("dados.json");
    const id = D.p.filter((p) => p.id.startsWith(prefixo) && p.per && p.per["2025"] && (p.per["2025"].cats || {}).decimo_terceiro > 0).map((p) => p.id).sort()[0];
    return id && ENDERECOS[id] ? `/${ENDERECOS[id]}` : null;
  } catch { return null; }
};
// Reserva pelo Tribunal de Contas (situacao.json, "reservas"): hoje nenhuma está ligada, então o teste liga à mão, só na página
// que está sendo testada (o pedido do arquivo é respondido aqui, sem mexer em site/dados/). O de Recife ganha um vereador de
// mentira (o arquivo de PE não tem a Câmara do Recife).
const simularReservas = (chaves, comRecife) => (caminho) => {
  if (caminho === "/dados/situacao.json") {
    const s = lerDados("situacao.json");
    for (const k of chaves) { s.reservas[k].ativa = true; s.reservas[k].motivo = "a coleta da fonte própria falhou"; }
    return JSON.stringify(s);
  }
  if (comRecife && caminho === "/dados/interior-cargo/pe.json") {
    const d = lerDados("interior-cargo/pe.json");
    d.m["2611606"] = { ...d.m["2611606"], cad: 37, c: d.m["2600054"].c, zc: undefined };
    return JSON.stringify(d);
  }
  return null;
};
// "O que mudou nesta rodada" (situacao.json, chave "rodada"): o arquivo real tem rodada desde 07/10/2026; os testes de rodada
// põem uma de mentira na resposta do arquivo, para o texto não depender do que a rodada real trouxe, com fontes de verdade (os nomes saem do próprio arquivo)
const FONTES_SIT = (lerDados("situacao.json") || { fontes: [] }).fontes || [];
const reEsc = (t) => String(t).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const simularRodada = (rodada) => (caminho) => { if (caminho !== "/dados/situacao.json") return null; const s = lerDados("situacao.json"); s.rodada = rodada; return JSON.stringify(s); };
// Limite da verba do gabinete por vigência (camaras.json, meta.cidades[cod].verba_vigencia = [[desde AAAAMM, valor], ...]): só quando o limite muda no meio de
// um ano o texto diz cada valor com o período; sem o campo, ou com mudança só na virada do ano, fica o texto por ano de sempre. Os dados são simulados (São Paulo)
const simularVerba = (verbaMes, vigencia) => (caminho) => {
  if (caminho !== "/dados/indice/camaras.json" && caminho !== "/dados/camaras.json") return null;
  const d = lerDados("camaras.json"), c = d.meta.cidades["3550308"];
  c.verba_mes = verbaMes; if (vigencia) c.verba_vigencia = vigencia; else delete c.verba_vigencia;
  return JSON.stringify(d);
};
const VER_SP = Object.keys(ENDERECOS).filter((k) => k.startsWith("ver-3550308-")).sort()[0];
// um vereador no cargo com mandato em 2025 inteiro (a posição entre os colegas só aparece com meses suficientes), da cidade de código IBGE `cod`
const verCom2025 = (cod) => { const p = lerDados("camaras.json").p.find((q) => q.k === "v" && String(q.cid) === String(cod) && q.x && q.per && q.per["2025"] && q.per["2025"].m >= 12 && ENDERECOS[q.id]); return p ? `/${ENDERECOS[p.id]}?periodo=2025` : null; };
// o custo por mês de 2025 sem o pagamento único (o que a página tem de mostrar), pela conta feita aqui com os números de camaras.json
const custoSemUnico = (id, k) => { const q = lerDados("camaras.json").p.find((x) => x.id === id), r = q && q.per[k]; return r ? Math.round((r.g - (r.cats.pagamento_unico || 0)) / r.mg + (r.mc ? r.c / r.mc : 0)) : null; };
// STM: os meses que vêm da consulta oficial do tribunal (o link do mês não é do DadosJusBr) e um ministro no cargo; São Luís: um vereador com a página no site da Câmara
const STM_ULT = ((lerDados("judiciario.json").meta.orgaos || {}).STM || {}).ultimo_mes || 0;
const STM_ULT_TXT = `${["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"][(STM_ULT % 100) - 1]}/${Math.floor(STM_ULT / 100)}`;
const STM_OFICIAIS = Object.entries(((lerDados("judiciario.json").meta.orgaos || {}).STM || {}).fonte_mes || {}).filter(([, u]) => !/dadosjusbr/i.test(u)).map(([m]) => Number(m)).sort((x, y) => x - y);
const MIN_STM = (lerDados("judiciario.json").p.find((q) => q.org === "STM" && q.x && ENDERECOS[q.id]) || {}).id;
const VER_SLZ = lerDados("camaras.json").p.find((q) => q.k === "v" && q.cid === 2111300 && q.x && /^https:\/\/www\.cmsaoluis\.ma\.gov\.br\/vereadores\//.test(q.o || "") && ENDERECOS[q.id]);
const NOME_VER_SP = ((lerDados("camaras.json").p.find((p) => p.id === VER_SP)) || {}).n || "";
const VERBA_ANOS = { 2025: 34706.25, 2026: 36018.75 };
const VERBA_TEXTO_ANOS = [/Cada vereador pode gastar até R\$\s34\.706 em 2025 e R\$\s36\.019 em 2026 por mês\./];
// Valor de governador, vice ou secretário cuja origem é "imprensa" (governadores.json): a fonte aparece como notícia, com o nome do veículo e a norma
// que ela cita ("não foi localizada"); se o link é de órgão público (.gov.br), não é notícia e o texto da fonte fica como está. O teste simula os dados
// para não depender de o `dados` ainda ter ou não um caso assim.
const simularImprensa = (muda) => (caminho) => { if (caminho !== "/dados/governadores.json") return null; const d = lerDados("governadores.json"); muda(d.e); return JSON.stringify(d); };
const JORNAL_AP = "https://www.diariodoamapa.com.br/cadernos/politica/publicadas-leis-que-fixam-subsidios-de-deputados-estaduais-e-de-gestores-do-poder-executivo-a-partir-de-janeiro/";
const IMPRENSA_AP = (es) => { const e = es.find((x) => x.uf === "AP"); e.vs = [18000, 202301, "imprensa", "Lei nº 2.799, de 30/12/2022", JORNAL_AP];
  e.h = e.h.filter((x) => x[0] !== "sec").concat([["sec", 202301, 18000, "imprensa", "Lei nº 2.799, de 30/12/2022", JORNAL_AP]]);
  e.vv = [29700, 202301, "imprensa", "valor informado pelo jornal", "https://jornal.exemplo.com.br/noticia"]; };
// Bens declarados ao TSE (bens.json e bens-interior/<uf>.json): os arquivos só existem a partir de 26/10/2026, então o teste simula os dois (a
// <meta name="dados-bens"> entra na página e o arquivo, na resposta do pedido), com pessoas e nomes de verdade dos arquivos do site. Os valores são de
// mentira. O código da eleição e a região são do formato do DivulgaCandContas (conferido em 03/10/2026).
const REGIAO_UF = Object.fromEntries(Object.entries({ NORTE: "AC AP AM PA RO RR TO", NORDESTE: "AL BA CE MA PB PE PI RN SE", CENTROOESTE: "DF GO MT MS", SUDESTE: "ES MG RJ SP", SUL: "PR RS SC" })
  .flatMap(([r, ufs]) => ufs.split(" ").map((u) => [u, r])));
const META_BENS = { credito: "Fonte: Tribunal Superior Eleitoral (dados abertos das candidaturas), licença CC BY 4.0", licenca: "CC BY 4.0", fontes: {}, regiao: REGIAO_UF,
  grupos: ["Imóveis", "Veículos", "Aplicações e depósitos", "Participações em empresas", "Outros"], eleicao: { 2018: "2022802018", 2022: "2040602022", 2024: "2045202024" },
  link: "https://divulgacandcontas.tse.jus.br/divulga/#/candidato/{regiao}/{uf}/{eleicao}/{sq}/{ano}/{ue}" };
const idDe = (prefixo, i = 0) => Object.keys(ENDERECOS).filter((k) => k.startsWith(prefixo)).sort()[i];
const BENS_FALSOS = { dep: idDe("dep-"), depSem: idDe("dep-", 1), sen: idDe("sen-"), ver: idDe("ver-"), pre: idDe("pre-"), est: idDe("est-") };
const simularBens = (interior = {}) => (caminho) => {
  if (caminho === "/dados/bens.json") {
    return JSON.stringify({ meta: META_BENS, p: {
      [BENS_FALSOS.dep]: [2022, 366907.22, 5, 230590, 84000, 52317.22, 0, 0, "XX", "270001234567"], [BENS_FALSOS.depSem]: [2022, 0, 0, 0, 0, 0, 0, 0, "XX", "270007654321"],
      [BENS_FALSOS.sen]: [2018, 1250000, 1, 0, 0, 1250000, 0, 0, "XX", "260000000001"], [BENS_FALSOS.ver]: [2024, 98500.5, 3, 80000, 18500.5, 0, 0, 0, "3550308", "250002345678"],
      [BENS_FALSOS.pre]: [2024, 640000, 2, 640000, 0, 0, 0, 0, "2304400", "60001234567"], [BENS_FALSOS.est]: [2022, 15000, 1, 0, 15000, 0, 0, 0, "XX", "180001112223"] } });
  }
  const m = /^\/dados\/bens-interior\/([a-z]{2})\.json$/.exec(caminho);
  return m && interior[m[1]] ? JSON.stringify({ meta: META_BENS, m: interior[m[1]] }) : null;
};
// bens.json com o bloco "el" (a decisão de 18/12/2026: a declaração de 2026 vale desde a posse): hoje com a de 2022 (o reeleito Tarcísio, o vice Felício, quem sai Paulo Dantas);
// a partir de el.de, el.p troca: Tarcísio com a de 2026, Felício sem bens, Paulo Dantas null (sem bloco). A meta não tem a eleição de 2026: o link é o do conjunto de dados.
const simularBensEl = (caminho) => {
  if (caminho !== "/dados/bens.json") return null;
  const d = JSON.parse(simularBens()(caminho));
  d.meta.fontes = { 2022: "https://dadosabertos.tse.jus.br/dataset/candidatos-2022", 2026: "https://dadosabertos.tse.jus.br/dataset/candidatos-2026" };
  d.p["gov-sp-tarcisio-de-freitas"] = [2022, 111111, 1, 111111, 0, 0, 0, 0, "SP", "250001"]; d.p["gov-sp-felicio-ramuth"] = [2022, 222222, 1, 222222, 0, 0, 0, 0, "SP", "250002"];
  d.p["gov-al-paulo-dantas"] = [2022, 333333, 1, 333333, 0, 0, 0, 0, "AL", "250003"];
  d.el = { de: "2027-01-06", p: { "gov-sp-tarcisio-de-freitas": [2026, 777777, 2, 700000, 77777, 0, 0, 0, "SP", "260001"], "gov-sp-felicio-ramuth": [2026, 0, 0, 0, 0, 0, 0, 0, "SP", "260002"], "gov-al-paulo-dantas": null } };
  return JSON.stringify(d);
};
// uma pessoa de Assembleia, 2026 com 12 meses de salário e sem gf: a média tem de ser g / mg
const SEM_GF = (() => { const x = lerDados("assembleias.json").p.find((q) => q.k === "e" && !q.sup && ENDERECOS[q.id] && fs.existsSync(path.join(PUBLICAR, `${ENDERECOS[q.id]}.html`)) && q.per && q.per["2025"] && !q.per["2025"].gf && q.per["2025"].mg === 12 && q.per["2025"].g > 20000); return x ? { id: x.id, media: Math.round(x.per["2025"].g / 12).toLocaleString("pt-BR") } : null; })();
// O Brasil em números (/brasil e o bloco da inicial): os números esperados saem dos mesmos arquivos de dados, calculados aqui por conta própria
const BRASIL_T = (() => {
  const pt = (v, c = 0) => v.toLocaleString("pt-BR", { minimumFractionDigits: c, maximumFractionDigits: c }), mun = lerDados("municipios.json").m, bal = lerDados("balanco.json");
  const comValor = mun.filter((r) => r[6] > 0), tot = comValor.reduce((a, r) => a + r[6], 0), gov = lerDados("governadores.json").e.map((e) => e.v[0]);
  const bi = (v) => pt(v / 1e9, v >= 1e10 ? 1 : 2);
  const anos = {}; for (const r of comValor) anos[r[7]] = (anos[r[7]] || 0) + 1;
  const frasAnos = "contas de " + Object.keys(anos).sort().reverse().map((a, i) => `${a} em ${pt(anos[a])}${i ? "" : " cidades"}`).join(" e de ");
  const br = (t) => `${t.slice(8, 10)}/${t.slice(5, 7)}/${t.slice(0, 4)}`, dB = bal.meta.gerado_em.slice(0, 10), dG = lerDados("governadores.json").meta.gerado_em.slice(0, 10);
  return { leitura: `Deputados e senadores lidos das fontes em ${br(dB)}; governadores, em ${br(dG)}.`, modificado: dB > dG ? dB : dG, frasAnos, descVer: pt(mun.reduce((a, r) => a + (r[5] || 0), 0)), cidades: pt(mun.length), comValor: pt(comValor.length), semValor: pt(mun.length - comValor.length), total: pt(Math.round(tot)), totalBi: bi(tot),
    vereadores: pt(mun.reduce((a, r) => a + (r[5] || 0), 0)), comVereadores: pt(mun.filter((r) => r[5] > 0).length), semVereadores: pt(mun.filter((r) => !(r[5] > 0)).length),
    faixaD: bal.meta.faixas.d, faixaS: bal.meta.faixas.s, fimTotal: bal.meta.periodo[1], dep: pt(bal.casa.d.n), depTotal: pt(bal.casa.d.t.s), depBi: bi(bal.casa.d.t.s), depMd: pt(bal.casa.d.t.md),
    sen: pt(bal.casa.s.n), senTotal: pt(bal.casa.s.t.ss), senMi: pt(Math.round(bal.casa.s.t.ss / 1e6)), senEquipe: pt(bal.casa.s.e.s / 1e9, 2), govSoma: pt(gov.reduce((a, x) => a + x, 0), 2), n: gov.length };
})();
// os nomes de uma cidade do interior, como os arquivos do site trazem (a chave é o nome civil, ou o de urna se não houver)
const nomesInterior = (arq, cod, blocos) => { const d = lerDados(arq).m[String(cod)]; return blocos.flatMap((b) => { const x = d[b]; const l = Array.isArray(x) ? x.filter((q) => q.x === 1) : (x && x.ps) || []; return l.map((q) => q.nc || q.n); }); };
const BENS_CE = (() => { const [pf, vp, ...v] = [...nomesInterior("interior/ce.json", 2300101, ["pf"]), ...nomesInterior("interior/ce.json", 2300101, ["vp"]), ...nomesInterior("interior/ce.json", 2300101, ["v"])];
  return { 2300101: { [pf]: [2024, 175500, 4, 145000, 24000, 0, 6500, 0, "13013", "60002313505"], [vp]: [2024, 0, 0, 0, 0, 0, 0, 0, "13013", "60002313506"], [v[0]]: [2024, 52000, 2, 0, 52000, 0, 0, 0, "13013", "60002313507"] } }; })();
const BENS_ES = (() => { const nomes = nomesInterior("interior-cargo/es.json", 3200102, ["c"]); return { 3200102: { [nomes[2]]: [2024, 310000, 1, 310000, 0, 0, 0, 0, "56170", "80000123456"], [nomes[0]]: [2024, 0, 0, 0, 0, 0, 0, 0, "56170", "80000123457"] } }; })();
// nada de juízo, ranking, média, comparação ou evolução dentro do bloco (testado só no texto de #bens)
const SEM_JULGAMENTO_BENS = [/mais rico/i, /\brico\b/i, /patrimônio (cresceu|aumentou|dobrou)/i, /evolução/i, /maior patrimônio/i, /ranking/i, /enriquec/i, /média/i, /mediana/i, /\bcompar/i, /acima d[eoa]/i, /abaixo d[eoa]/i];
// ---- dados do balanço (09/11/2026): o primeiro da fila, a pessoa do teste e os meses vêm do arquivo, nunca fixos
const RES_FORT = (lerDados("situacao.json").reservas || {});
const RES_FORT_CAMARA = !!(RES_FORT["vereadores/fortaleza"] || {}).ativa, RES_FORT_PREF = !!(RES_FORT["prefeituras/fortaleza"] || {}).ativa;
// João Pessoa: a verba da Câmara sai depois da folha (meta.cidades["2507507"].verba_ate): o texto, os meses "ainda não publicados" e o CSV seguem o arquivo
// Cuiabá: a verba (verba_ate) pode estar um mês atrás da folha (ultimo_mes); só então "ainda não publicados" é esperado no último mês
const CUIABA_ATE_ANTES_DA_FOLHA = (() => { try { const c = lerDados("camaras.json").meta.cidades["5103403"]; return Number(c.verba_ate) > 0 && Number(c.verba_ate) < Number(c.ultimo_mes); } catch (e) { return false; } })();
const STM_MES = (() => { const mes = (id) => { const f = (FONTES_SIT.find((x) => x.id === id) || {}).ultimo_mes; return f ? `${["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"][(f % 100) - 1]}\\/${Math.floor(f / 100)}` : "sem-mes"; }; return { dj: mes("judiciario/stm"), of: mes("judiciario/stm_oficial") }; })();
// Vitória: quem a lista oficial da Câmara põe em exercício (x = 1 em camaras.json); nunca mais que as 21 cadeiras
const VITORIA_NO_CARGO = (() => { const n = lerDados("camaras.json").p.filter((q) => q.k === "v" && q.cid === 3205309 && q.x).length; if (n > 21) throw new Error("Vitória: mais vereadores no cargo que cadeiras"); return n; })();
const JP_ATE = (() => { try { return Number(lerDados("camaras.json").meta.cidades["2507507"].verba_ate) || 0; } catch (e) { return 0; } })();
const JP_MES = (m, n) => { let a = Math.floor(m / 100), mm = (m % 100) + n; while (mm > 12) { mm -= 12; a++; } return a * 100 + mm; };
const JP_ROT = (m) => `${["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"][(m % 100) - 1]}/${Math.floor(m / 100)}`;
const JP_ISO = (m) => `${Math.floor(m / 100)}-${String(m % 100).padStart(2, "0")}`;
const BAL = (() => { try { return lerDados("balanco.json"); } catch (e) { return null; } })();
const BAL_FMT = (m) => `${["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"][(m % 100) - 1]}/${Math.floor(m / 100)}`;
const BAL_ULTIMO = BAL ? Math.max(...Object.values(BAL.meta.faixas).flatMap((f) => Object.values(f).map((x) => x[1]))) : 0;
// um deputado sem a % do limite: o primeiro por nome (Marina Silva, se estiver entre eles)
const BAL_SEM_PCT = BAL ? (() => { const l = BAL.p.filter((b) => b.k === "d" && b.c.p === undefined).sort((a, b) => a.n.localeCompare(b.n, "pt-BR")); return l.find((b) => b.n === "Marina Silva") || l[0]; })() : null;
const BAL_ORDEM = (v) => (a, b) => v(b) - v(a) || a.n.localeCompare(b.n, "pt-BR");
const BAL_ELEG = (b) => (b.t.ok !== undefined ? !!b.t.ok : ["r", "c", "o", "e"].every((c) => !(b[c].n > 0) || b[c].n >= 3)) && b.mc >= 3 && b.t.m != null;
const BAL_PRIMEIRO = BAL ? BAL.p.filter((b) => b.k === "d" && BAL_ELEG(b)).sort(BAL_ORDEM((b) => b.t.m))[0] : null;
const BAL_PRIMEIRO_TOTAL = BAL ? BAL.p.filter((b) => b.k === "d" && BAL_ELEG(b)).sort(BAL_ORDEM((b) => b.t.t))[0] : null;
const BAL_PRIMEIRO_NOME = BAL ? BAL.p.filter((b) => b.k === "d").map((b) => b.n).sort((x, y) => x.localeCompare(y, "pt-BR"))[0] : "";
const DADOS_G = (() => { try { return new Map(lerDados("dados.json").p.map((p) => [p.id, p.g])); } catch (e) { return new Map(); } })();
const BAL_FEM = BAL ? (() => { const b = BAL.p.find((x) => /^(Deputada|Senadora)/.test(DADOS_G.get(x.id) || "")); return b ? { ...b, g: DADOS_G.get(b.id) } : null; })() : null;
const BAL_DEVOLVEU = BAL ? BAL.p.find((b) => b.u < 0) : null;
const BAL_ACERTO = BAL ? BAL.p.find((b) => b.u > b.r.t) : null;
const BAL_NEG = BAL ? BAL.p.find((b) => ["c", "o", "e"].some((c) => b[c].m < 0 && b[c].n >= 1)) : null;
const BAL_LIC = BAL ? BAL.p.find((b) => b.r.lic > 0) : null;
const BAL_CURTO = BAL ? BAL.p.find((b) => b.mc < 1 && b.mc > 0) : null;
// Alagoas: quem está no cargo antes da posse de 06/01/2027 (dos dados), e se não sabemos o que recebe (em exercício, sem a titularidade: 12/2026)
const AL_GOV = JSON.parse(fs.readFileSync(path.join(SITE, "dados", "governadores.json"), "utf8")).e.find((e) => e.uf === "AL");
const AL_HOJE = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date());
const AL_INCERTO = !!(AL_GOV.recebe && AL_GOV.recebe.incerto && AL_GOV.el && AL_HOJE < AL_GOV.el.de);
const BAL_PESSOA = BAL ? BAL.p.find((b) => b.k === "d" && b.u > 0 && b.u <= b.r.t && b.c.p !== undefined && b.mc >= 3 && !b.rel && ENDERECOS[b.id]) : null;
// C-021: cada fonte fora de dia em situacao.json (atrasada, atraso da fonte, falhou, congelada) tem, na página afetada, a linha "Dados até <mês>: <motivo> Ver Atualização dos dados" com o link
// para a linha dela em /atualizacao (o texto vem do arquivo: o teste lê o mesmo situacao.json); a página em dia não ganha nada. Folhas e prefeituras congeladas já tinham a linha própria (outros testes).
const FORA_T = lerDados("situacao.json").fontes.filter((f) => f.situacao !== "em_dia" && f.ultimo_mes && /^(assembleias|judiciario|viagens|vereadores)\//.test(f.id));
const MES_T = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"], mesT = (m) => `${MES_T[(m % 100) - 1]}/${Math.floor(m / 100)}`;
const pessoaDeFora = (f) => {
  const [g, k] = f.id.split("/");
  const acha = (lista, fn) => { const q = lista.find((x) => fn(x) && ENDERECOS[x.id] && fs.existsSync(path.join(PUBLICAR, `${ENDERECOS[x.id]}.html`))); return q ? `/${ENDERECOS[q.id]}` : null; };
  if (g === "assembleias") return [`/deputados-estaduais/${k}`, acha(lerDados("assembleias.json").p, (x) => String(x.uf).toLowerCase() === k && x.x)];
  if (g === "judiciario") return [acha(lerDados("judiciario.json").p, (x) => String(x.org).toLowerCase() === k)];
  if (g === "viagens") { const e = lerDados("governadores.json").e.find((x) => x.uf === k); return [e && ENDERECOS[e.gov.id] ? `/${ENDERECOS[e.gov.id]}` : null]; }
  if (g === "vereadores") return [acha(lerDados("camaras.json").p, (x) => x.k === "v" && x.x && slugTxtT((lerDados("camaras.json").meta.cidades[x.cid] || {}).n || "") === k.replace(/_/g, "-"))];
  return [];
};
const slugTxtT = (t) => t.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const idFonteT = (id) => id.replace(/[^A-Za-z0-9]+/g, "-"); // o mesmo id que o gerar.mjs e o app.js põem na linha ("porto_velho" vira "porto-velho")
const TESTES_FORA = FORA_T.flatMap((f) => pessoaDeFora(f).filter(Boolean).map((url, i) => ({ nome: `fora-de-dia-${f.id.replace("/", "-")}-${i}`, url, acao: true,
  depois: `(async () => { const esp = (ms) => new Promise((r) => setTimeout(r, ms)); await esp(2500); const f = [], a = document.querySelector('a[href="/atualizacao#fonte-${idFonteT(f.id)}"]');
    if (!a) return ["sem a linha com o link para /atualizacao#fonte-${idFonteT(f.id)}"]; const t = a.closest("p, li").textContent.replace(/\\u00a0/g, " ");
    if (!t.includes("Dados até ${mesT(f.ultimo_mes)}")) f.push("a linha não diz Dados até ${mesT(f.ultimo_mes)}: " + t);
    if (!/Ver Atualização dos dados/.test(t)) f.push("sem o texto do link: " + t);
    const motivo = ${JSON.stringify(f.texto)}.slice(-30).toLowerCase(); if (/:[^.]*:/.test(t.replace(/Dados até[^.]*\\./, ""))) f.push("dois dois-pontos na mesma frase: " + t); if (!${JSON.stringify(["assembleias/pr", "vereadores/recife", "folhas/SP"].includes(f.id))} && !t.toLowerCase().includes(motivo)) f.push("a linha não traz o motivo do situacao.json: " + t);
    if (${f.id.startsWith("viagens/") ? "false" : "true"}) { const html = await (await fetch(location.pathname)).text(); if (!html.includes('href="/atualizacao#fonte-${idFonteT(f.id)}"')) f.push("a linha não está no HTML entregue"); }
    const r = await fetch("/atualizacao"); const h = await r.text(); if (!h.includes('id="fonte-${idFonteT(f.id)}"')) f.push("/atualizacao não tem a linha fonte-${idFonteT(f.id)}"); return f; })()` })));
// e a fonte em dia não ganha nada: nem Assembleia de SP (lista nem pessoa)
// O /avisos.js que não abre: o aplicativo pede mais uma vez. Falhando só a 1ª, o aviso de correção e a linha da fonte fora de dia aparecem; falhando as duas,
// o aviso de correção ainda aparece (vem do correcoes.json) e a linha da fonte não. São 2 pedidos por página: o ímpar é a tag, o par é a nova tentativa.
const falhaAvisos = (deNovo) => { let n = 0; return (c) => (c === "/avisos.js" && (n++ % 2 === 0 || !deNovo) ? { status: 503, corpo: "" } : null); };
const URL_FORA = FORA_T.length ? pessoaDeFora(FORA_T[0]).filter(Boolean)[0] : null;
const TESTES_AVISOS = [["falha-uma", true], ["falha-duas", false]].flatMap(([nome, deNovo]) => [
  { nome: `avisos-${nome}-correcao`, url: "/cidade/sao-paulo-sp", acao: true, falhasEsperadas: ["/avisos.js"], simular: falhaAvisos(deNovo),
    depois: `(async () => { await new Promise((r) => setTimeout(r, 2000)); const c = document.querySelector("#correcoes-desta-pagina");
      return c && !c.hidden && /Esta página já foi corrigida/.test(c.textContent) && ${deNovo ? "" : "!"}window.CDP_AVISOS ? [] : ["aviso de correção ou avisos.js: " + (c && c.textContent) + " / " + !!window.CDP_AVISOS]; })()` },
  ...(URL_FORA ? [{ nome: `avisos-${nome}-fonte`, url: URL_FORA, acao: true, falhasEsperadas: ["/avisos.js"], simular: falhaAvisos(deNovo),
    depois: `(async () => { await new Promise((r) => setTimeout(r, 2500)); const a = document.querySelector('a[href="/atualizacao#fonte-${idFonteT(FORA_T[0].id)}"]');
      const visivel = !!a && !!a.getClientRects().length;
      return visivel === ${deNovo} && ![...document.querySelectorAll("#app p")].some((p) => !p.hidden && p.getClientRects().length && /^Dados até\s*$/.test(p.textContent)) ? [] : ["linha da fonte fora de dia: " + visivel]; })()` }] : []),
]);
// C-022: nas capitais com a folha da Câmara, "Um vereador recebe R$ X por mês" é a mediana da coluna "Vai para o bolso" da lista; o mesmo número no cartão do topo, no primeiro parágrafo e na descrição.
// Cidade acima do teto da faixa só leva o número com a explicação (Cuiabá, com a conta da nota da cidade); Goiânia e as cidades sem folha (Campinas) ficam sem ele.
const bolsoCapitalT = (url, { expl = false } = {}) => ({ nome: `capital-bolso-${url.split("/").pop()}`, url, acao: true, depois: `(async () => { const esp = (ms) => new Promise((r) => setTimeout(r, ms)); await esp(2500); const f = [];
  const html = await (await fetch(location.pathname)).text();
  const tab = new DOMParser().parseFromString(html, "text/html").querySelector("#vereadores-lista table"); // a tabela está no HTML entregue (o app a troca pelos chips) if (!tab) return ["sem a tabela de vereadores"];
  const ths = [...tab.querySelectorAll("thead th")].map((t) => t.textContent.trim()), i = ths.findIndex((t) => /Vai para o bolso/.test(t));
  if (i < 0) return ["sem a coluna Vai para o bolso: " + ths.join("|")];
  const vals = [...tab.querySelectorAll("tbody tr")].map((tr) => tr.cells[i] && tr.cells[i].textContent).filter((t) => /R\\$/.test(t || "")).map((t) => Number(t.replace(/[^0-9,]/g, "").replace(",", "."))).sort((a, b) => a - b);
  const med = vals.length % 2 ? vals[(vals.length - 1) / 2] : (vals[vals.length / 2 - 1] + vals[vals.length / 2]) / 2, esperado = "R$ " + Math.round(med).toLocaleString("pt-BR");
  const desc = (/<meta name="description" content="([^"]*)"/.exec(html) || [])[1] || "", par = (document.querySelector("#previa .conta__texto, .conta__texto") || {}).textContent || "", cartao = [...document.querySelectorAll("#cidade .estatistica")].find((e) => /Um vereador recebe/.test(e.textContent));
  const norm = (t) => t.replace(/\\u00a0/g, " ");
  { const nt = norm(((new DOMParser().parseFromString(html, "text/html")).querySelector("#vereadores-lista .discreto") || {}).textContent || ""), mm = /Na coluna "Vai para o bolso", a mediana é de (R\\$ [0-9.]+)/.exec(nt); if (mm && mm[1] !== esperado) f.push("a nota diz " + mm[1] + " e a mediana da coluna é " + esperado); }
  if (!norm(desc).includes("recebe " + esperado + " por mês")) f.push("descrição sem " + esperado + " (a mediana da tabela): " + desc);
  if (!norm(html.replace(/<[^>]+>/g, " ")).includes("recebe " + esperado + " por mês")) f.push("o HTML não traz " + esperado);
  const parHtml = norm((new DOMParser().parseFromString(html, "text/html").querySelector(".conta__texto") || {}).textContent || ""), parApp = norm(par);
  if (!parHtml.startsWith("Um vereador ") || !parHtml.includes("recebe " + esperado + " por mês (mediana de 2025, bruto")) f.push("o primeiro parágrafo do HTML não traz " + esperado + ": " + parHtml.slice(0, 140));
  if (!parApp.startsWith("Um vereador ") || !parApp.includes("recebe " + esperado + " por mês (mediana de 2025, bruto")) f.push("depois de carregar, o parágrafo do app não traz " + esperado + ": " + parApp.slice(0, 140));
  const frase = (t) => t.slice(0, t.indexOf("). ") >= 0 ? t.indexOf("). ") + 2 : t.length); if (frase(parHtml) !== frase(parApp)) f.push("a frase do HTML e a do app diferem: " + frase(parHtml) + " | " + frase(parApp));
  if (!cartao) f.push("sem o cartão Um vereador recebe no topo"); else if (!norm(cartao.textContent).includes(esperado)) f.push("o cartão não diz " + esperado + ": " + cartao.textContent.slice(0, 120));
  { const cs = [...document.querySelectorAll("#cidade .estatistica")].map((e) => norm(e.textContent)), rep = cs.filter((t) => t.includes(esperado) || /Vai para o bolso de um vereador/.test(t) && t.includes(esperado)); if (cs.filter((t) => /Vai para o bolso de um vereador/.test(t) && t.includes(esperado)).length) f.push("o cartão da lista repete o número do topo: " + esperado); }
  if (desc.length > 155) f.push("descrição longa: " + desc.length);
  if (${expl}) { for (const [onde, t] of [["HTML", parHtml], ["app", parApp]]) if (!t.includes("a conta está na nota sobre a folha, antes da lista") || /abaixo da lista/.test(t)) f.push("a frase de Cuiabá no " + onde + " não aponta o lugar certo da conta: " + t.slice(0, 200)); if (!document.getElementById("conta-bolso")) f.push("passa do teto e não tem a conta (#conta-bolso)"); if (!/previstos em lei/.test(par + (cartao ? cartao.textContent : ""))) f.push("sem a frase de por que passa do teto"); }
  return f; })()` });
// mês sem dado do estado (mf.sd, hoje abril de 2026 em Minas): o lugar fica vazio no gráfico e na tabela, com o motivo, sem valor
const SD_MG = (lerDados("governadores.json").e.find((e) => e.uf === "MG").mf.sd || [])[0];
const semDadoT = (nome, url, { bloco, html = false, saiu = false }) => ({ nome: `mes-sem-dado-${nome}`, url, acao: true, depois: `(async () => { await new Promise((r) => setTimeout(r, 2500)); const f = [], sd = ${JSON.stringify(SD_MG || null)};
  if (!sd) return ["os dados não trazem mf.sd em Minas"];
  const norm = (t) => t.replace(/\\s+/g, " "), frase = norm("abr/2026: sem dado. " + sd[1]);
  // o bloco do mês a mês: #mes-a-mes na pessoa; no estado, #gov-folha no HTML entregue e, na página desenhada, a seção com esse título
  // na página desenhada do estado as seções não têm caixa própria: vale o bloco com o gráfico entre esse título e o próximo
  const pega = (raiz) => { const s = raiz.querySelector(${JSON.stringify(bloco)}); if (s || ${JSON.stringify(bloco)} !== "#gov-folha") return s;
    let n = [...raiz.querySelectorAll("#governador h2")].find((h) => /Quanto recebeu.*mês a mês/.test(h.textContent));
    while (n && (n = n.nextElementSibling) && n.tagName !== "H2") if (n.querySelector("svg g.coluna")) return n;
    return null; };
  const conferir = (raiz, onde) => { const b = pega(raiz); if (!b) { f.push("sem o bloco no " + onde); return; }
    const linhas = [...b.querySelectorAll("tbody tr")].map((tr) => [...tr.children].map((c) => c.textContent.trim()));
    const i = linhas.findIndex((l) => l[0] === "abr/2026");
    if (${saiu}) { // já tinha saído do cargo: sem linha nem coluna vazia, só a frase do motivo
      if (i >= 0 || /sem dado/i.test(b.textContent)) f.push("quem já tinha saído ganhou o lugar de abril no " + onde);
      if (!norm(b.textContent).includes(norm(sd[1]))) f.push("sem o motivo no " + onde); return; }
    if (i < 0 || linhas[i].length !== 2 || linhas[i][1] !== "sem dado") f.push("sem a linha abr/2026 sem dado no " + onde + ": " + JSON.stringify(linhas[i] || null));
    if (!norm(b.textContent).includes(frase)) f.push("sem o motivo no " + onde); };
  conferir(document, "app");
  if (${html}) conferir(new DOMParser().parseFromString(await (await fetch(location.pathname)).text(), "text/html"), "HTML entregue");
  const b = pega(document); if (b) { const colunas = b.querySelectorAll("svg g.coluna").length, meses = [...b.querySelectorAll("tbody tr td:first-child")].filter((c) => /^[a-z]{3}\\/\\d{4}$/.test(c.textContent.trim())).length; if (!meses || colunas !== meses) f.push("o gráfico tem " + colunas + " colunas para " + meses + " meses da tabela"); }
  return f; })()` });
// com a folha da Câmara (CAM.meta.cidades) e sem o número, a descrição não começa por "Um vereador"; sem a folha (Campinas), começa só pela frase do teto
// clica na aba do mês a mês (quando dada) e procura nos cartões os textos esperados
const cartoesGov = (aba, esperados) => `(async () => { const esp = (ms) => new Promise((r) => setTimeout(r, ms)), f = []; await esp(1500);
  const aba = ${JSON.stringify(aba)};
  if (aba) { const b = [...document.querySelectorAll("#governador button")].find((x) => x.textContent === aba); if (!b) return ["sem a aba " + aba]; b.click(); await esp(400); }
  const cartoes = [...document.querySelectorAll("#governador .estatistica")].map((c) => c.textContent);
  for (const re of [${esperados.map(String).join(", ")}]) if (!cartoes.some((c) => re.test(c))) f.push("sem o cartão " + re + ": " + cartoes.join(" | "));
  return f; })()`;
const semBolsoT = (url, comFolha = true) => ({ nome: `capital-sem-bolso-${url.split("/").pop()}`, url, acao: true, depois: `(async () => { await new Promise((r) => setTimeout(r, 2500)); const f = [], html = await (await fetch(location.pathname)).text(), doc = new DOMParser().parseFromString(html, "text/html");
  const textos = [...doc.querySelectorAll(".conta__texto")].concat([...document.querySelectorAll("#cidade .conta__texto, .conta__texto")]);
  for (const t of textos) { const x = t.textContent.replace(/\u00a0/g, " ").trim(); if (!x) f.push("parágrafo vazio"); if (/^Um vereador /.test(x) || /recebe R\\$/.test(x) || /\\(mediana de 2025, bruto[^)]*$/.test(x)) f.push("frase do vereador onde não devia: " + x.slice(0, 120)); }
  const d = (/<meta name="description" content="([^"]*)"/.exec(html) || [])[1] || ""; if (${comFolha}) { if (d.startsWith("Um vereador")) f.push("a descrição ganhou o número: " + d); } else if (!/^Um vereador de [^.]+ pode receber até R\\$ [\\d.]+ por mês \\(teto da Constituição\\)\\./.test(d) || /recebe R\\$/.test(d)) f.push("sem a folha da Câmara, a descrição é a do teto: " + d); if ([...document.querySelectorAll("#cidade .estatistica")].some((e) => /Um vereador recebe/.test(e.textContent))) f.push("o cartão ganhou o número"); return f; })()` });
// capitais em que o salário é o subsídio da lei (subsidio_folha falso): o mesmo valor, "Cada vereador recebe R$ X por mês (desde mês/ano)", no cartão do topo, no primeiro parágrafo, na descrição e no HTML entregue (o do compartilhar e da imagem sai de salarioReal(), com o mesmo critério)
const MESES_T = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const leiT = (url, cod) => { const cc = lerDados("camaras.json").meta.cidades[cod], sub = cc.subsidio[cc.subsidio.length - 1], v = "R$ " + sub[1].toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }), desde = `${MESES_T[(sub[0] % 100) - 1]}/${Math.floor(sub[0] / 100)}`;
  return { nome: `capital-bolso-lei-${url.split("/").pop()}`, url, acao: true, depois: `(async () => { await new Promise((r) => setTimeout(r, 2500)); const f = [], norm = (t) => t.replace(/\u00a0/g, " "), esperado = ${JSON.stringify(v)}, desde = ${JSON.stringify(desde)};
  const html = await (await fetch(location.pathname)).text(), doc = new DOMParser().parseFromString(html, "text/html"), desc = norm((/<meta name="description" content="([^"]*)"/.exec(html) || [])[1] || "");
  const parHtml = norm((doc.querySelector(".conta__texto") || {}).textContent || ""), parApp = norm((document.querySelector("#cidade .conta__texto, .conta__texto") || {}).textContent || ""), cartao = [...document.querySelectorAll("#cidade .estatistica")].find((e) => /Subsídio do vereador/.test(e.textContent));
  const frase = "é de " + esperado + " por mês (desde " + desde + ")";
  if (!desc.includes(frase)) f.push("descrição sem a frase da lei: " + desc); if (!parHtml.includes(frase)) f.push("parágrafo do HTML sem a frase da lei: " + parHtml.slice(0, 140)); if (!parApp.includes(frase)) f.push("parágrafo do app sem a frase da lei: " + parApp.slice(0, 140));
  if (/mediana|folha da Câmara/.test(parHtml + parApp + desc)) f.push("a frase da folha apareceu onde o salário é o da lei");
  if (!cartao) f.push("sem o cartão Subsídio do vereador"); else { const c = norm(cartao.textContent); if (!c.includes(esperado) || !c.includes(desde) || /mediana|folha da Câmara/.test(c)) f.push("o cartão não traz só o subsídio da lei: " + c.slice(0, 160)); }
  const nota = (doc.querySelector("#vereadores-lista .discreto") || {}).textContent || ""; if (/Na coluna "Vai para o bolso"/.test(nota)) f.push("a nota da lista traz a mediana da coluna onde o número é o da lei: " + nota.slice(-120));
  if (/Cada vereador .* recebe/.test(parHtml + parApp + desc)) f.push("a frase ainda diz recebe"); const cs = [...document.querySelectorAll("#cidade .estatistica")].map((e) => norm(e.textContent)); if (cs.some((t) => /Salário de cada vereador|Vai para o bolso de um vereador/.test(t))) f.push("cartão repetido do salário: " + cs.filter((t) => /Salário de cada vereador|Vai para o bolso de um vereador/.test(t)).join(" | ").slice(0, 140)); if (cs.filter((t) => t.includes(esperado)).length !== 1) f.push("o valor " + esperado + " aparece em " + cs.filter((t) => t.includes(esperado)).length + " cartões, não em 1");
  if (desc.length > 155) f.push("descrição longa: " + desc.length); return f; })()` }; };
const TESTES_CAPITAL = [bolsoCapitalT("/cidade/sao-luis-ma"), bolsoCapitalT("/cidade/cuiaba-mt", { expl: true }), bolsoCapitalT("/cidade/recife-pe"), leiT("/cidade/sao-paulo-sp", "3550308"), leiT("/cidade/belo-horizonte-mg", "3106200"), leiT("/cidade/porto-alegre-rs", "4314902"), leiT("/cidade/boa-vista-rr", "1400100"), leiT("/cidade/fortaleza-ce", "2304400"), leiT("/cidade/rio-de-janeiro-rj", "3304557"), semBolsoT("/cidade/goiania-go"), semBolsoT("/cidade/rio-branco-ac"), semBolsoT("/cidade/campinas-sp", false)];
const TESTE_FORA_EM_DIA = { nome: "fora-de-dia-sp-nada", url: "/deputados-estaduais/sp", acao: true, depois: `(async () => { await new Promise((r) => setTimeout(r, 2000)); return document.querySelector('a[href^="/atualizacao#fonte-"]') ? ["a página da Assembleia de SP (em dia) ganhou a linha de dado fora de dia"] : []; })()` };

// C-030: os contadores da abertura e as duas linhas de links da inicial. A mesma conferência no HTML entregue (o que o Google lê) e na página já desenhada
const ESTADOS_ORDEM = ["Acre", "Alagoas", "Amapá", "Amazonas", "Bahia", "Ceará", "Distrito Federal", "Espírito Santo", "Goiás", "Maranhão", "Mato Grosso", "Mato Grosso do Sul", "Minas Gerais", "Pará", "Paraíba", "Paraná", "Pernambuco", "Piauí", "Rio de Janeiro", "Rio Grande do Norte", "Rio Grande do Sul", "Rondônia", "Roraima", "Santa Catarina", "São Paulo", "Sergipe", "Tocantins"];
const UFS_ORDEM = ["ac", "al", "ap", "am", "ba", "ce", "df", "es", "go", "ma", "mt", "ms", "mg", "pa", "pb", "pr", "pe", "pi", "rj", "rn", "rs", "ro", "rr", "sc", "sp", "se", "to"];
const ATALHOS = [["Deputados federais", "/deputados-federais"], ["Senadores", "/senadores"], ["Ministros", "/ministros"], ["Governadores", "/governadores"], ["Deputados estaduais", "/indice#assembleias"], ["Cidades por estado", "/cidades"]];
const CONTADORES = ["/deputados-federais", "/ministros", "/governadores", "/judiciario", "/#ranking", "/#ranking", "/#ranking", "/atualizacao"];
const CONFERE_ATALHOS = `(doc) => { const f = [], quer = ${JSON.stringify([ATALHOS, UFS_ORDEM.map((uf, i) => [ESTADOS_ORDEM[i], `/governador/${uf}`])])}, contadores = ${JSON.stringify(CONTADORES)};
  const hrefs = [...doc.querySelectorAll("#chips-info a.numero")].map((a) => a.getAttribute("href")); if (hrefs.join() !== contadores.join()) f.push("contadores: " + hrefs.join(" "));
  const ps = [...doc.querySelectorAll("#app > nav.atalhos > p")]; if (ps.length !== 2) return f.concat("deviam ser 2 linhas de links: " + ps.length);
  ps.forEach((p, i) => { const links = [...p.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href")]); if (JSON.stringify(links) !== JSON.stringify(quer[i])) f.push("linha " + (i + 1) + ": " + JSON.stringify(links));
    const txt = p.textContent.replace(/\\u00a0/g, " ").replace(/\\s+/g, " ").trim(), esperado = ["Listas por cargo:", "Salário do governador em cada estado:"][i] + " " + quer[i].map((x) => x[0]).join(" · "); if (txt !== esperado) f.push("texto da linha " + (i + 1) + ": " + txt); });
  const nav = doc.querySelector("#app > nav.atalhos"); if (!nav.previousElementSibling || nav.previousElementSibling.id !== "brasil") f.push("as linhas deviam vir logo abaixo do bloco No Brasil");
  if ((doc.querySelector("#app").textContent.match(/Listas por cargo:/g) || []).length !== 1) f.push("'Listas por cargo:' devia aparecer uma vez só no miolo");
  return f; }`;
const PAGINAS = [
  { nome: "inicio-links-no-html", url: "/", depois: `(async () => { const doc = new DOMParser().parseFromString(await (await fetch("/")).text(), "text/html"), f = (${CONFERE_ATALHOS})(doc);
      for (const u of new Set([...doc.querySelectorAll("#chips-info a, #app > nav.atalhos a")].map((a) => a.getAttribute("href")))) { const r = await fetch(u); if (r.status !== 200) f.push(u + ": " + r.status); }
      return f; })()` },
  { nome: "inicio-links-na-pagina", url: "/", depois: `(async () => { await new Promise((r) => setTimeout(r, 1500)); const f = (${CONFERE_ATALHOS})(document);
      if (!document.querySelector("#tipico")) f.push("o aplicativo não desenhou a inicial");
      for (const a of document.querySelectorAll("#app > nav.atalhos a")) for (const r of a.getClientRects()) if (r.height < 24 || r.width < 24) { f.push("área de toque menor que 24 px: " + a.textContent + " " + Math.round(r.width) + "x" + Math.round(r.height)); break; }
      if (document.documentElement.scrollWidth > innerWidth + 1) f.push("rolagem horizontal: " + document.documentElement.scrollWidth);
      return f; })()` },
  { nome: "indice-assembleias", url: "/indice", depois: `(async () => { await new Promise((r) => setTimeout(r, 2000)); const nomes = ${JSON.stringify(UFS_ORDEM.map((uf, i) => [ESTADOS_ORDEM[i], `/deputados-estaduais/${uf}`]))}, f = [];
      const confere = (doc, onde) => { const n = doc.querySelector("#indice > nav#assembleias"); if (!n) return f.push(onde + ": sem o bloco no fim da seção da lista");
        const h2 = n.querySelector("h2"); if (!h2 || h2.textContent !== "Deputados estaduais e distritais, por estado") f.push(onde + ": título " + (h2 && h2.textContent));
        const links = [...n.querySelectorAll("a")].map((a) => [a.textContent, a.getAttribute("href")]); if (JSON.stringify(links) !== JSON.stringify(nomes)) f.push(onde + ": links " + JSON.stringify(links));
        if (!n.previousElementSibling || !n.previousElementSibling.querySelector(".indice-lista, li") && !n.previousElementSibling.matches(".indice-previa, .indice-cartao")) f.push(onde + ": o bloco devia vir depois da lista"); };
      confere(new DOMParser().parseFromString(await (await fetch("/indice")).text(), "text/html"), "HTML"); confere(document, "página");
      if (!document.querySelector(".indice-cartao")) f.push("o aplicativo não desenhou o índice");
      if (document.querySelector("#indice-como") && !(document.querySelector("#assembleias").compareDocumentPosition(document.querySelector("#indice-como")) & 4)) f.push("o bloco devia vir antes de Como funciona");
      for (const [, u] of nomes) { const r = await fetch(u); if (r.status !== 200) f.push(u + ": " + r.status); }
      for (const a of document.querySelectorAll("#assembleias a")) for (const r of a.getClientRects()) if (r.height < 24 || r.width < 24) { f.push("área de toque menor que 24 px: " + a.textContent); break; }
      if (document.documentElement.scrollWidth > innerWidth + 1) f.push("rolagem horizontal");
      return f; })()` },
  // a âncora: o título à vista, abaixo do cabeçalho fixo, chegando pelo endereço e pelo toque na inicial; o voltar leva de novo à inicial
  { nome: "indice-assembleias-ancora", url: "/indice#assembleias", semRolar: true, depois: `(async () => { await new Promise((r) => setTimeout(r, 2500)); const h2 = document.querySelector("#t-assembleias"); if (!h2 || !document.querySelector(".indice-cartao")) return ["sem o bloco"];
      const topo = h2.getBoundingClientRect().top, cab = document.querySelector("#cabecalho").getBoundingClientRect().bottom; return topo >= cab - 1 && topo < innerHeight / 2 ? [] : ["o título devia estar à vista, abaixo do cabeçalho: topo " + Math.round(topo) + ", cabeçalho " + Math.round(cab)]; })()` },
  { nome: "inicio-assembleias-toque", acao: true, url: "/", depois: `(async () => { const esp = (ms) => new Promise((r) => setTimeout(r, ms)), f = []; await esp(1500);
      const a = document.querySelector("#app > nav.atalhos a[href='/indice#assembleias']"); if (!a) return ["sem o link"];
      // "instant": o site rola suave (scroll-behavior no CSS), e sem isto o toque saía com a página ainda rolando até o link; o resto dessa animação
      // somava-se à rolagem até o título (1 falha em 3, o título debaixo do cabeçalho). O visitante toca num link que já está na tela.
      a.scrollIntoView({ block: "center", behavior: "instant" }); await esp(300); a.click(); await esp(2500);
      if (location.pathname !== "/indice" || location.hash !== "#assembleias") f.push("devia abrir /indice#assembleias: " + location.pathname + location.hash);
      const h2 = document.querySelector("#t-assembleias"); if (!h2) return f.concat("sem o título");
      const topo = h2.getBoundingClientRect().top, cab = document.querySelector("#cabecalho").getBoundingClientRect().bottom; if (topo < cab - 1 || topo > innerHeight / 2) f.push("título fora da vista: topo " + Math.round(topo) + ", cabeçalho " + Math.round(cab));
      history.back(); await esp(2000); if (location.pathname !== "/" || !document.querySelector("#tipico")) f.push("o voltar devia levar à inicial: " + location.pathname);
      return f; })()` },
  { nome: "inicio-links-320", url: "/", largura: 320, depois: `(() => document.documentElement.scrollWidth > innerWidth + 1 ? ["rolagem horizontal: " + document.documentElement.scrollWidth] : [])()` },
  // o toque: nos estaduais (como nos vereadores e prefeituras), o ranking já no grupo, sem sair da inicial; no Judiciário, a página do grupo
  { nome: "inicio-contador-toque", acao: true, url: "/", depois: `(async () => { const esp = (ms) => new Promise((r) => setTimeout(r, ms)), f = []; await esp(1500);
      const chip = (re) => [...document.querySelectorAll("#chips-info a.numero")].find((x) => re.test(x.textContent));
      const a = chip(/deputados estaduais/); if (!a) return ["sem o contador dos deputados estaduais"]; a.click(); await esp(1500);
      const ativo = document.querySelector("#ranking .grupo-pilulas button[aria-pressed='true']"); if (location.pathname !== "/" || !ativo || ativo.textContent !== "Deputados estaduais") f.push("o contador dos estaduais devia abrir o ranking deles na inicial: " + location.pathname + " " + (ativo && ativo.textContent));
      const t = chip(/tribunais superiores/); if (!t) return f.concat("sem o contador do Judiciário"); t.click(); await esp(1500); if (location.pathname !== "/judiciario" || !document.querySelector("#judiciario")) f.push("o contador devia abrir /judiciario: " + location.pathname);
      return f; })()` },
  ...TESTES_FORA, TESTE_FORA_EM_DIA, ...TESTES_AVISOS, ...TESTES_CAPITAL,
  { nome: "inicio", url: "/", ter: [["#chips-info", 1]] },
  // o "Descobrir", passo 2 (SP) aberto: nada rola para o lado, a única rolagem é a do popup, os rótulos existem e "Ver todos" abre o grupo
  { nome: "descobrir-passo-2", url: "/", depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      document.querySelector("#abrir-guia").click(); await esp(300);
      [...document.querySelectorAll("#guia .ufs button")].find((b) => b.textContent === "SP").click(); await esp(400);
      const d = document.querySelector("#guia");
      if (!d.open) f.push("o popup não abriu");
      if (!d.getAttribute("aria-labelledby") || !document.getElementById(d.getAttribute("aria-labelledby"))) f.push("o popup não tem título ligado (aria-labelledby)");
      if (!/passo 2 de 3/i.test(d.innerText)) f.push("não está no passo 2");
      const todos = [d, ...d.querySelectorAll("*")];
      const lado = todos.filter((e) => e.clientWidth > 0 && e.scrollWidth > e.clientWidth + 1).map((e) => e.tagName + "." + e.className);
      if (lado.length) f.push("rola para o lado dentro do popup: " + lado.slice(0, 3).join(", "));
      const aninhadas = [...d.querySelectorAll("*")].filter((e) => { const o = getComputedStyle(e).overflowY; return (o === "auto" || o === "scroll") && e.scrollHeight > e.clientHeight + 1; }).map((e) => e.className);
      if (aninhadas.length) f.push("rolagem dentro da rolagem do popup: " + aninhadas.join(", "));
      const sem = [...d.querySelectorAll("input, button")].filter((e) => !(e.getAttribute("aria-label") || e.innerText.trim() || e.getAttribute("title") || e.placeholder)).length;
      if (sem) f.push(sem + " campos ou botões sem nome acessível");
      const antes = d.querySelectorAll(".sugestao").length, mais = d.querySelector(".guia__mais");
      if (!mais) f.push('não achei o "Ver todos os N" do grupo de deputados');
      else {
        mais.click(); await esp(200);
        if (d.querySelectorAll(".sugestao").length <= antes) f.push('"Ver todos" não mostrou mais nomes');
        if (!d.contains(document.activeElement) || document.activeElement.tagName !== "BUTTON") f.push("o foco saiu do popup ao abrir o grupo");
      }
      const filtro = d.querySelector("#guia-filtro");
      if (!filtro || !filtro.getAttribute("aria-label")) f.push("o campo de filtro não tem rótulo");
      return f;
    })()` },
  // pessoa que não casou com nenhuma candidatura (fora do bens.json real): nada aparece, nem título
  { nome: "deputado-federal", url: primeiro("dep-"), semPagina: [/bens declarados/i, /Justiça Eleitoral/] },
  // arquivo que FALTA (404) ou vem quebrado: a seção diz que não deu para carregar (atividade) ou some (bens, que é opcional), e para de pedir
  // (antes, a seção se recriava e pedia o arquivo de novo, em ciclo, e a página podia travar). O limite de pedidos pega o ciclo.
  { nome: "atividade-arquivo-ausente", url: ENDERECOS["dep-74856"] ? `/${ENDERECOS["dep-74856"]}` : null, falhasEsperadas: ["/dados/atividade.json"], maxPedidos: { "/dados/atividade.json": 4 },
    simular: (c) => (c === "/dados/atividade.json" ? { status: 404, corpo: "não achei" } : null),
    atividade: [/Não foi possível carregar a presença e os projetos agora\./, /Tentar de novo/], semAtividade: [/Carregando a presença e os projetos/, /dias com sessão deliberativa/],
    depois: `(async () => { const f = []; const b = document.querySelector("#atividade button"); if (!b) return ["sem o botão Tentar de novo"]; const n0 = performance.getEntriesByName(location.origin + "/dados/atividade.json").length;
      b.click(); await new Promise((r) => setTimeout(r, 1200)); if (!document.querySelector("#atividade")) f.push("a seção de atividade sumiu depois de Tentar de novo");
      if (/Carregando a presença/.test(document.querySelector("#atividade").innerText)) f.push("depois de Tentar de novo a seção ficou carregando sem fim"); return f; })()` },
  { nome: "atividade-arquivo-quebrado", url: ENDERECOS["dep-74856"] ? `/${ENDERECOS["dep-74856"]}` : null, maxPedidos: { "/dados/atividade.json": 4 },
    simular: (c) => (c === "/dados/atividade.json" ? JSON.stringify({ meta: {} }) : null), atividade: [/Não foi possível carregar a presença e os projetos agora\./], semAtividade: [/Carregando a presença e os projetos/] },
  { nome: "senador-atividade-arquivo-ausente", url: ENDERECOS["sen-5672"] ? `/${ENDERECOS["sen-5672"]}` : null, falhasEsperadas: ["/dados/atividade.json"], maxPedidos: { "/dados/atividade.json": 4 },
    simular: (c) => (c === "/dados/atividade.json" ? { status: 404, corpo: "" } : null), atividade: [/Não foi possível carregar a presença e os projetos agora\./] },
  { nome: "bens-arquivo-ausente", url: `/${ENDERECOS[BENS_FALSOS.dep]}`, metas: { "dados-bens": "br" }, falhasEsperadas: ["/dados/bens.json"], maxPedidos: { "/dados/bens.json": 4 },
    simular: (c) => (c === "/dados/bens.json" ? { status: 404, corpo: "" } : null), semPagina: [/Bens declarados/i, /Justiça Eleitoral/, /Carregando/] },
  { nome: "bens-arquivo-quebrado", url: `/${ENDERECOS[BENS_FALSOS.dep]}`, metas: { "dados-bens": "br" }, maxPedidos: { "/dados/bens.json": 4 },
    simular: (c) => (c === "/dados/bens.json" ? "isto não é JSON" : null), semPagina: [/Bens declarados/i] },
  { nome: "bens-cidade-arquivo-ausente", url: "/cidade/abaiara-ce", metas: { "dados-bens": "ce" }, falhasEsperadas: ["/dados/bens-interior/ce.json"], maxPedidos: { "/dados/bens-interior/ce.json": 4 },
    simular: (c) => (c === "/dados/bens-interior/ce.json" ? { status: 404, corpo: "" } : null), semPagina: [/Bens declarados/i] },
  // O Brasil em números: os números da página são os dos arquivos, as linhas não somam cargos, os links abrem, e a inicial tem o bloco
  { nome: "brasil-pagina", url: "/brasil", pagina: [/O Brasil em números/, new RegExp(`${BRASIL_T.comValor} das ${BRASIL_T.cidades} cidades`), new RegExp(`R\\$\\s${BRASIL_T.total}`), new RegExp(`R\\$\\s${BRASIL_T.totalBi.replace(".", "\\.")} bilh`),
      new RegExp(`${BRASIL_T.vereadores} vereadores eleitos em 2024, em ${BRASIL_T.comVereadores} das ${BRASIL_T.cidades} cidades`), new RegExp(`Nas outras ${BRASIL_T.semVereadores}, o arquivo do TSE`), new RegExp(`Os ${BRASIL_T.dep} deputados`), new RegExp(`R\\$\\s${BRASIL_T.depTotal}`), new RegExp(`mediana por deputado é de R\\$\\s${BRASIL_T.depMd}`),
      new RegExp(`Os ${BRASIL_T.sen} senadores`), new RegExp(`R\\$\\s${BRASIL_T.senTotal}\\)`), /estimativa feita a partir da folha/, new RegExp(`soma dos ${BRASIL_T.n} é de R\\$\\s${BRASIL_T.govSoma.replace(".", "\\.")}`),
      /Assembleias Legislativas/, new RegExp(`${BRASIL_T.semValor} cidades não têm valor`), /O que não está aqui/, /não é R\$ 0|isso não é R\$ 0/],
    semPagina: [/total geral/i, /todo o Legislativo custa/i, /mais caro/i, /maior gasto/i], ter: [["#cargo article.cartao", 6], ["#fora", 1]],
    depois: `(async () => { const f = [], vistos = new Set(); for (const a of document.querySelectorAll("#cargo a[href^='/']")) { const u = a.getAttribute("href"); if (vistos.has(u)) continue; vistos.add(u); const r = await fetch(u); if (!r.ok) f.push("link quebrado: " + u + " " + r.status); } if (vistos.size < 5) f.push("poucos links internos: " + vistos.size); return f; })()` },
  // cidade sem o número de vereadores no arquivo do TSE (nv null, como Ananindeua): nem a contagem nem o custo por vereador, e nada de "null" ou "0 vereadores"; a nota diz o porquê
  { nome: "cidade-sem-numero-de-vereadores", url: "/cidade/ananindeua-pa", pagina: [/Vereadores eleitos em 2024/, /não traz os vereadores eleitos desta cidade/],
    semPagina: [/\bnull\b/, /\bNaN\b/, /por vereador/i, /\b0 vereadores/, /Os 0 vereadores/] },
  { nome: "cidade-sem-numero-de-vereadores-na-busca", acao: true, url: "/", depois: `(async () => { const esp = (ms) => new Promise((r) => setTimeout(r, ms)), campo = document.querySelector("#busca"), sug = document.querySelector("#sugestoes"); if (!campo || !sug) return ["sem a busca"];
      campo.focus(); await esp(2500); campo.value = "Ananindeua"; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(800); const t = sug.innerText; const f = [];
      if (!/Ananindeua/.test(t)) f.push("a busca não achou Ananindeua: " + t.slice(0, 120)); if (/null|\\b0 vereadores|NaN/.test(t)) f.push("a busca mostra vereadores sem número: " + t.slice(0, 160)); return f; })()` },
  // o arquivo completo da pessoa (JSON) leva a marca va: os meses sem verba publicada não saem como verba 0 sem aviso
  { nome: "alerj-json-completo-tem-va", url: "/", depois: `(async () => { const r = await fetch("/dados/pessoa/est-33-97.json"); const d = await r.json(); return Array.isArray(d.va) && d.va.includes(202602) ? [] : ["o arquivo da pessoa não traz va: " + JSON.stringify(d.va)]; })()` },
  // o período de cada cargo vem de meta.faixas do balanco.json (cada parte até o seu último mês), nunca o do mandato inteiro: a folha e a cota da Câmara vão até nov/2026 e a equipe até jul/2026
  { nome: "brasil-periodo-pelas-faixas", url: "/brasil", recorte: "#cargo",
    depois: `(() => { const f = [], F = ${JSON.stringify({ d: BRASIL_T.faixaD, s: BRASIL_T.faixaS })}, FT = ${BRASIL_T.fimTotal}, M = ["jan","fev","mar","abr","mai","jun","jul","ago","set","out","nov","dez"], mes = (m) => M[(m % 100) - 1] + "/" + Math.floor(m / 100);
      const cartao = (t) => [...document.querySelectorAll("#cargo article.cartao")].find((a) => a.querySelector("h2").textContent.trim() === t);
      for (const [casa, titulo] of [["d", "Deputados federais"], ["s", "Senadores"]]) { const a = cartao(titulo); if (!a) { f.push("sem o cartão " + titulo); continue; } const txt = a.textContent.replace(/\\u00a0/g, " ");
        const fins = [...new Set(Object.values(F[casa]).map((x) => x[1]))]; for (const fim of fins) if (!txt.includes(mes(fim))) f.push(titulo + ": falta o mês final " + mes(fim));
        const max = Math.max(...fins), ate = (k) => F[casa][k][1];
        if (fins.length > 1 && !/até/.test(txt)) f.push(titulo + ": as partes têm fins diferentes e o texto não diz até quando cada uma vai"); const cotaFim = F[casa].c[1]; if (cotaFim < FT && !txt.includes("notas da cota de " + mes(FT) + " já lançadas")) f.push(titulo + ": a cota vai até " + mes(cotaFim) + " e o total entra até " + mes(FT) + ", e o texto não diz que as notas de " + mes(FT) + " entram"); if (cotaFim >= FT && /notas da cota/.test(txt)) f.push(titulo + ": fala em notas da cota que não existem"); }
      if (!/dez\\/2024/.test(cartao("Deputados federais").textContent)) f.push("Deputados federais: falta a lacuna de dez/2024 da equipe"); return f; })()` },
  { nome: "brasil-inicial", url: "/", ter: [["#brasil", 1], ["#brasil article.cartao", 3]], pagina: [/No Brasil/, /Ver todos os números do Brasil/, new RegExp(`R\\$\\s${BRASIL_T.totalBi.replace(".", "\\.")} bi`), new RegExp(`R\\$\\s${BRASIL_T.depBi.replace(".", "\\.")} bi`), new RegExp(`R\\$\\s${BRASIL_T.senMi} mi`), /sem a equipe/],
    semPagina: [/total geral/i],
    depois: `(() => { const f = [], a = [...document.querySelectorAll("#brasil a")].find((x) => x.getAttribute("href") === "/brasil"); if (!a) f.push("sem o link para /brasil no bloco"); if (document.documentElement.scrollWidth > innerWidth + 1) f.push("rolagem horizontal na inicial"); return f; })()` },
  { nome: "brasil-inicial-link-roda", url: "/", depois: `(async () => { const a = document.querySelector("#brasil a[href='/brasil']"); if (!a) return ["sem o link"]; const r = await fetch("/brasil"); return r.ok ? [] : ["/brasil: " + r.status]; })()` },
  { nome: "brasil-celular-sem-rolagem", url: "/brasil", depois: `(() => document.documentElement.scrollWidth > innerWidth + 1 ? ["rolagem horizontal na página: " + document.documentElement.scrollWidth] : [])()` },
  // Fortaleza: a folha da Câmara paga o titular licenciado (camaras.json, meta pago_em_licenca): a nota do salário não pode dizer que conta só os dias no cargo
  { nome: "fortaleza-salario-em-meses-de-licenca", url: ENDERECOS["ver-2304400-242"] ? `/${ENDERECOS["ver-2304400-242"]}` : null,
    pagina: [/O salário é o subsídio de cada mês em que a folha da Câmara pagou, também nos meses de licença\./], semPagina: [/O salário conta só os dias no cargo/] },
  // observação por pessoa (obs, dos dados): Oriel Filho (CE) está licenciado e a folha continua pagando; a página diz isso, no HTML entregue e na página pronta
  { nome: "deputado-estadual-obs-oriel-filho", url: ENDERECOS["est-23-33551"] ? `/${ENDERECOS["est-23-33551"]}` : null, pagina: [/Licenciado para ser secretário de Estado desde março de 2023; a folha da Alece continua pagando\./],
    depois: `(async () => { const html = await (await fetch(location.pathname)).text(); return /Licenciado para ser secretário de Estado desde março de 2023; a folha da Alece continua pagando\\./.test(html) ? [] : ["a observação não está no HTML entregue"]; })()` },
  // mês fora da média (gf, cf, catsf do dados): fica no total do período e sai do que se divide por mg e mc. Tiago Cadó (RS): 2026 = R$ 34.772 por mês (e não R$ 35.158); mandato = R$ 34.364
  { nome: "media-fora-tiago-cado-2026", url: ENDERECOS["est-43-210001621308"] ? `/${ENDERECOS["est-43-210001621308"]}?periodo=2026` : null, pagina: [/R\$\s34\.772/], semPagina: [/R\$\s35\.158/] },
  { nome: "media-fora-tiago-cado-mandato", url: ENDERECOS["est-43-210001621308"] ? `/${ENDERECOS["est-43-210001621308"]}?periodo=leg` : null, pagina: [/R\$\s34\.364/], semPagina: [/R\$\s34\.470/] },
  // um bloco sem gf dá o mesmo de antes: g / mg (deputado estadual de outro estado, ano com 12 meses de salário)
  { nome: "media-sem-fora-igual-a-antes", url: SEM_GF ? `/${ENDERECOS[SEM_GF.id]}?periodo=2025` : null, pagina: SEM_GF ? [new RegExp(`R\\$\\s${SEM_GF.media}`)] : [] },
  // C-020: título e descrição de /brasil com as palavras que a pessoa digita e os números do build (mesmos arquivos de dados), no HTML entregue, no og: e no JSON-LD
  { nome: "brasil-titulo-e-descricao", url: "/brasil", depois: `(async () => { const f = [], html = await (await fetch("/brasil")).text(), pega = (re) => { const m = re.exec(html); return m ? m[1].replace(/&amp;/g, "&").replace(/&quot;/g, '"') : ""; };
      const titulo = pega(/<title>([^<]*)<\\/title>/), desc = pega(/<meta name="description" content="([^"]*)"/), ogT = pega(/<meta property="og:title" content="([^"]*)"/), ogD = pega(/<meta property="og:description" content="([^"]*)"/);
      if (!/^Quanto custam Câmaras de vereadores, deputados e senadores no Brasil \\| Contas do Poder$/.test(titulo)) f.push("título: " + titulo); if (ogT !== titulo) f.push("og:title diferente: " + ogT); if (ogD !== desc) f.push("og:description diferente: " + ogD);
      for (const t of [new RegExp("Câmaras de vereadores: R\\\\$ ${BRASIL_T.totalBi.replace(".", "\\\\.")} bilhões em um ano"), new RegExp("${BRASIL_T.descVer} vereadores eleitos em 2024"), new RegExp("Deputados federais: R\\\\$ ${BRASIL_T.depBi.replace(".", "\\\\.")} bilhões em 2023–2026"), /Com período e fonte\\.$/]) if (!t.test(desc)) f.push("descrição sem " + t + ": " + desc);
      if (desc.length > 155) f.push("descrição longa: " + desc.length); if (/vereadores custam|\\bnull\\b|NaN|total geral/i.test(desc + titulo)) f.push("texto proibido no título ou na descrição");
      const ld = [...html.matchAll(/<script type="application\\/ld\\+json">([^<]*)<\\/script>/g)].map((m) => JSON.parse(m[1])).find((o) => o["@type"] === "WebPage");
      if (!ld) f.push("sem o JSON-LD WebPage"); else { if (ld.name + " | Contas do Poder" !== titulo) f.push("JSON-LD name: " + ld.name); if (ld.description !== desc) f.push("JSON-LD description diferente"); if (!/^\\d{4}-\\d{2}-\\d{2}$/.test(ld.dateModified || "")) f.push("JSON-LD sem dateModified: " + ld.dateModified); else if (ld.dateModified !== "${BRASIL_T.modificado}") f.push("dateModified (" + ld.dateModified + ") não é a data mais nova dos arquivos de onde saem os números (${BRASIL_T.modificado})"); }
      return f; })()` },
  // C-020, 4a: a frase das Câmaras diz de que ano é o "um ano"
  { nome: "brasil-camaras-diz-o-ano", url: "/brasil", pagina: [new RegExp(`gastaram R\\$\\s[\\d,]+ bilhões em um ano \\(${BRASIL_T.frasAnos}\\)`)], semPagina: [/gastaram [^.]* no ano \(/] },
  // C-020, 4b: o período dos deputados e dos senadores em lista curta, sem perder nenhuma parte da soma
  { nome: "brasil-periodo-em-lista-curta", url: "/brasil", depois: `(() => { const f = [], cartao = (t) => [...document.querySelectorAll("#cargo article.cartao")].find((a) => a.querySelector("h2").textContent.trim() === t);
      for (const t of ["Deputados federais", "Senadores"]) { const a = cartao(t), li = a ? [...a.querySelectorAll(".nota ul li")].map((x) => x.textContent.replace(/\\u00a0/g, " ")) : []; if (li.length < 3) f.push(t + ": o período não virou lista (" + li.length + " itens)"); if (!li.some((x) => /^A cota parlamentar: até nov\\/2026, mais as notas da cota de dez\\/2026 já lançadas|mais as notas da cota de dez\\/2026 já lançadas/.test(x))) f.push(t + ": falta a cota com as notas de dez/2026"); if (li.some((x) => x.length > 150)) f.push(t + ": item longo"); }
      const d = cartao("Deputados federais").textContent; if (!/equipe do gabinete: até jul\\/2026/i.test(d)) f.push("Deputados: falta a equipe até jul/2026"); if (!/Sem a equipe do gabinete de dez\\/2024/.test(d)) f.push("Deputados: falta o mês de fora (dez/2024)"); return f; })()` },
  // C-020, 4c: a data à vista é a da leitura das fontes (a do campo dos dados), nunca a do build
  { nome: "brasil-data-da-leitura-das-fontes", url: "/brasil", pagina: [new RegExp(BRASIL_T.leitura.replace(/[.]/g, "\\."))], semPagina: [/refeitos a cada atualização semanal/, /Números lidos das fontes em/] },
  // C-020, item 2: o bloco "No Brasil" já está no HTML entregue da inicial (sem JavaScript) e o app o troca sem duplicar
  { nome: "brasil-inicial-no-html-entregue", url: "/", ter: [["#brasil", 1], ["#brasil article.cartao", 3], ["#brasil a[href='/brasil']", 1]], depois: `(async () => { const f = [], html = await (await fetch("/")).text(), main = (/<main id="app"[\\s\\S]*?<\\/main>/.exec(html) || [""])[0];
      if (!/id="brasil"/.test(main)) return ["o bloco não está no HTML entregue"]; const txt = main.replace(/<[^>]+>/g, " ").replace(/&nbsp;|\\u00a0/g, " ");
      for (const t of ["Câmaras municipais", "Deputados federais", "Senadores", "Gasto por ano", "Ver todos os números do Brasil", "de fev/2023 até o último mês publicado de cada parte"]) if (!txt.includes(t)) f.push("falta no HTML: " + t);
      for (const t of [new RegExp("R\\\\$ ${BRASIL_T.totalBi.replace(".", "\\\\.")} bi"), new RegExp("R\\\\$ ${BRASIL_T.depBi.replace(".", "\\\\.")} bi"), new RegExp("R\\\\$ ${BRASIL_T.senMi} mi"), new RegExp("${BRASIL_T.leitura.replace(/[.]/g, "\\\\.")}")]) if (!t.test(txt)) f.push("falta no HTML: " + t);
      if (/fev\\/2023 a dez\\/2026/.test(txt)) f.push("a inicial ainda diz fev/2023 a dez/2026"); if (!/<a class="botao botao--leve" href="\\/brasil">/.test(main)) f.push("sem o link do botão no HTML"); return f; })()` },
  // C-020, item 3: links de texto para /brasil no HTML entregue (dentro do <main>, não só no rodapé) e na página já desenhada
  { nome: "brasil-links-de-texto", url: "/", depois: `(async () => { const f = []; for (const u of ["/balanco", "/deputados-federais", "/senadores", "/governadores", "/cidades"]) { const html = await (await fetch(u)).text(), main = (/<main id="app"[\\s\\S]*?<\\/main>/.exec(html) || [""])[0];
        if (!/<a href="\\/brasil">O Brasil em números<\\/a>/.test(main)) f.push(u + ": sem o link para /brasil no texto do HTML"); } return f; })()` },
  { nome: "brasil-links-de-texto-na-pagina-pronta", url: "/senadores", depois: `(async () => { await new Promise((r) => setTimeout(r, 1500)); return document.querySelector("#app a[href='/brasil']") ? [] : ["depois do JavaScript, a página dos senadores perdeu o link para /brasil"]; })()` },
  { nome: "brasil-estaduais-links", url: "/brasil", depois: `(() => { const f = [], a = [...document.querySelectorAll("#cargo article.cartao")].find((x) => x.querySelector("h2").textContent.startsWith("Deputados estaduais")); if (!a) return ["sem o cartão"];
      const hs = [...a.querySelectorAll("a")].map((x) => x.getAttribute("href")); if (hs.filter((x) => x === "/governadores").length !== 1) f.push("/governadores deveria aparecer uma vez só: " + hs.join(" ")); if (!hs.includes("/indice")) f.push("sem o link para /indice"); return f; })()` },
  // Alerj: mês em que o gabinete ainda não teve a verba publicada (va, do dados): "ainda não publicados" e a nota, nunca R$ 0 de verba (Arthur Monteiro: fev a ago/2026)
  { nome: "alerj-verba-ainda-nao-publicada", url: ENDERECOS["est-33-97"] ? `/${ENDERECOS["est-33-97"]}?periodo=2026` : null, pagina: [/ainda não publicou a prestação de contas da verba de gabinete de fev\/2026/],
    depois: `(() => { const f = [], linhas = [...document.querySelectorAll("details.tabela tbody tr")]; const mes = (m) => linhas.find((l) => l.cells[0].textContent.trim() === m);
      for (const m of ["fev/2026", "ago/2026"]) { const l = mes(m); if (!l) { f.push("sem a linha de " + m); continue; } if (!/ainda não publicados/.test(l.cells[2].textContent)) f.push(m + ": a verba devia dizer ainda não publicados, e diz " + l.cells[2].textContent); if (/R\\$\\s?0(?![\\d,.])/.test(l.cells[2].textContent)) f.push(m + ": verba como R$ 0"); }
      const jan = mes("jan/2026"); if (jan && /ainda não publicados/.test(jan.cells[2].textContent)) f.push("jan/2026 tem a verba publicada"); return f; })()` },
  // bens de 2026 desde a posse (el): até 05/01 a de 2022; desde 06/01 (Brasília) só a de 2026 no reeleito, vice sem bens, quem sai sem bloco; nunca as duas
  { nome: "bens-el-reeleito-0501", recorte: "#bens", url: ENDERECOS["gov-sp-tarcisio-de-freitas"] ? `/${ENDERECOS["gov-sp-tarcisio-de-freitas"]}` : null, relogio: "2027-01-05T23:30:00-03:00", metas: { "dados-bens": "br" }, simular: simularBensEl,
    pagina: [/Na candidatura de 2022, declarou ao TSE bens que somam R\$\s111\.111,00/], semPagina: [/Na candidatura de 2026/, /777\.777/] },
  { nome: "bens-el-reeleito-0601", recorte: "#bens", url: ENDERECOS["gov-sp-tarcisio-de-freitas"] ? `/${ENDERECOS["gov-sp-tarcisio-de-freitas"]}` : null, relogio: "2027-01-06T00:30:00-03:00", metas: { "dados-bens": "br" }, simular: simularBensEl,
    pagina: [/Na candidatura de 2026, declarou ao TSE bens que somam R\$\s777\.777,00/, /autodeclarad|Declaração feita pela própria pessoa/i, /Ver os dados no TSE/], semPagina: [/111\.111/, /Na candidatura de 2022/, /evolu|aumentou|diminuiu/i],
    depois: `(() => { const a = document.querySelector("#bens a[href]"); return a && a.href === "https://dadosabertos.tse.jus.br/dataset/candidatos-2026" ? [] : ["o link devia ser o do conjunto de 2026: " + (a && a.href)]; })()` },
  { nome: "bens-el-vice-sem-bens-0601", recorte: "#bens", url: ENDERECOS["gov-sp-felicio-ramuth"] ? `/${ENDERECOS["gov-sp-felicio-ramuth"]}` : null, relogio: "2027-01-06T00:30:00-03:00", metas: { "dados-bens": "br" }, simular: simularBensEl,
    pagina: [/Na candidatura de 2026, não declarou bens à Justiça Eleitoral/], semPagina: [/222\.222/, /Na candidatura de 2022/] },
  { nome: "bens-el-quem-sai-0601", url: ENDERECOS["gov-al-paulo-dantas"] ? `/${ENDERECOS["gov-al-paulo-dantas"]}` : null, relogio: "2027-01-06T00:30:00-03:00", metas: { "dados-bens": "br" }, simular: simularBensEl,
    ter: [["#bens", 0]], semPagina: [/333\.333/] },
  // bens declarados ao TSE (arquivos simulados): texto neutro, aviso de que é autodeclarado e não é valor de mercado, link para o TSE, crédito, e nada de
  // ranking, comparação, evolução ou "mais rico"; só tipo e valor; o bloco fica à parte, depois da comparação e antes do "Compartilhar"
  { nome: "bens-deputado", recorte: "#bens", url: `/${ENDERECOS[BENS_FALSOS.dep]}`, metas: { "dados-bens": "br" }, simular: simularBens(),
    pagina: [/Bens declarados à Justiça Eleitoral/, /Na candidatura de 2022, declarou ao TSE bens que somam R\$\s366\.907,22, em 5 itens: imóveis R\$\s230\.590,00; veículos R\$\s84\.000,00; aplicações e depósitos R\$\s52\.317,22\./,
      /Declaração feita pela própria pessoa ao se candidatar\. Os valores são os informados por ela, em geral o valor de compra, e não o valor de mercado de hoje; a Justiça Eleitoral não confere esses valores\./,
      /Ver a declaração no TSE/, /Fonte: Tribunal Superior Eleitoral/],
    semBens: SEM_JULGAMENTO_BENS,
    depois: `(() => { const f = [], b = document.querySelector("#bens"); if (!b) return ["não achei o bloco #bens"];
      const a = b.querySelector("a[href*='divulgacandcontas']"); if (!a) f.push("sem o link da declaração no TSE");
      else if (!/^https:\\/\\/divulgacandcontas\\.tse\\.jus\\.br\\/divulga\\/#\\/candidato\\/(NORTE|NORDESTE|CENTROOESTE|SUDESTE|SUL)\\/[A-Z]{2}\\/2040602022\\/270001234567\\/2022\\/XX$/.test(a.href)) f.push("o link do TSE não segue o modelo: " + a.href);
      if (a && a.target !== "_blank") f.push("o link do TSE devia abrir em outra aba");
      const ant = document.querySelector("#comparar"), dep = document.querySelector("#resumo");
      if (ant && !(ant.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)) f.push("o bloco de bens devia vir depois da comparação");
      if (dep && !(b.compareDocumentPosition(dep) & Node.DOCUMENT_POSITION_FOLLOWING)) f.push('o bloco de bens devia vir antes do "Compartilhar"');
      if (document.querySelector("#contracheque #bens, .conta__resumo #bens")) f.push("os bens não podem entrar no contracheque");
      if (/\\bbens\\b/i.test((document.querySelector("#contracheque") || {}).innerText || "")) f.push("o contracheque não pode falar de bens");
      return f; })()` },
  { nome: "bens-sem-bens", recorte: "#bens", url: `/${ENDERECOS[BENS_FALSOS.depSem]}`, metas: { "dados-bens": "br" }, simular: simularBens(),
    pagina: [/Na candidatura de 2022, não declarou bens à Justiça Eleitoral\./, /Ver a declaração no TSE/, /Fonte: Tribunal Superior Eleitoral/], semPagina: [/bens que somam/, /em 0 itens/] },
  { nome: "bens-senador", url: `/${ENDERECOS[BENS_FALSOS.sen]}`, metas: { "dados-bens": "br" }, simular: simularBens(),
    pagina: [/Na candidatura de 2018, declarou ao TSE bens que somam R\$\s1\.250\.000,00, em 1 item: aplicações e depósitos R\$\s1\.250\.000,00\./] },
  { nome: "bens-vereador-capital", url: `/${ENDERECOS[BENS_FALSOS.ver]}`, metas: { "dados-bens": "br" }, simular: simularBens(),
    pagina: [/Na candidatura de 2024, declarou ao TSE bens que somam R\$\s98\.500,50, em 3 itens: imóveis R\$\s80\.000,00; veículos R\$\s18\.500,50\./] },
  { nome: "bens-prefeitura", url: `/${ENDERECOS[BENS_FALSOS.pre]}`, metas: { "dados-bens": "br" }, simular: simularBens(), pagina: [/Bens declarados à Justiça Eleitoral/, /imóveis R\$\s640\.000,00/] },
  { nome: "bens-estadual", url: `/${ENDERECOS[BENS_FALSOS.est]}`, metas: { "dados-bens": "br" }, simular: simularBens(), pagina: [/Bens declarados à Justiça Eleitoral/, /veículos R\$\s15\.000,00/] },
  // quem não tem registro no arquivo (a maioria dos ministros, por exemplo): sem o bloco, mesmo com o arquivo e a <meta>
  { nome: "bens-pessoa-sem-registro", url: primeiro("exe-"), metas: { "dados-bens": "br" }, simular: simularBens(), semPagina: [/Bens declarados/i] },
  // cidade do interior (CE): quem está no cargo e tem declaração, prefeito e vice primeiro e os vereadores em ordem alfabética, sem valor nem ordem de ricos
  { nome: "bens-cidade-ce", recorte: "#bens", url: "/cidade/abaiara-ce", metas: { "dados-bens": "ce" }, simular: simularBens({ ce: BENS_CE }),
    pagina: [/Bens declarados à Justiça Eleitoral/, /São 3 pessoas no cargo de Abaiara, em ordem alfabética/, /Na candidatura de 2024, declarou ao TSE bens que somam R\$\s175\.500,00, em 4 itens: imóveis R\$\s145\.000,00; veículos R\$\s24\.000,00; participações em empresas R\$\s6\.500,00\./,
      /Na candidatura de 2024, não declarou bens à Justiça Eleitoral\./, /Ver a declaração no TSE/, /Fonte: Tribunal Superior Eleitoral/], semBens: SEM_JULGAMENTO_BENS,
    depois: `(() => { const f = [], l = [...document.querySelectorAll("#bens .bens-lista li")]; if (l.length !== 3) return ["esperava 3 pessoas na lista de bens e achei " + l.length];
      const cargos = l.map((e) => e.querySelector(".bens__nome small").textContent); if (!/^Prefeito/.test(cargos[0]) || !/^Vice-prefeito/.test(cargos[1]) || !/^Vereador/.test(cargos[2])) f.push("a ordem tem de ser prefeito, vice e vereadores: " + cargos.join(" | "));
      const a = l[0].querySelector("a[href*='divulgacandcontas']"); if (!a || !/\\/NORDESTE\\/CE\\/2045202024\\/60002313505\\/2024\\/13013$/.test(a.href)) f.push("o link da declaração do prefeito não segue o modelo: " + (a && a.href));
      return f; })()` },
  { nome: "bens-cidade-es", url: "/cidade/afonso-claudio-es", metas: { "dados-bens": "es" }, simular: simularBens({ es: BENS_ES }),
    pagina: [/Bens declarados à Justiça Eleitoral/, /São 2 pessoas no cargo de Afonso Cláudio, em ordem alfabética/, /imóveis R\$\s310\.000,00/, /não declarou bens/] },
  { nome: "bens-cidade-sem-registro", url: "/cidade/acrelandia-ac", metas: { "dados-bens": "ce" }, simular: simularBens({ ce: BENS_CE }), semPagina: [/Bens declarados/i] },
  // cidade de estado sem arquivo de bens (só CE, ES, PB e PE têm): com os arquivos reais, nada aparece
  { nome: "cidade-interior-sem-bens", url: "/cidade/acrelandia-ac", semPagina: [/Bens declarados/i, /Justiça Eleitoral/] },
  // ajuda de custo (paga de uma vez) fora do "por mês" e da comparação: quem tem poucos meses e a ajuda da posse não sobe no ranking só por ela.
  // Tiago Dimas (5 meses em 2025, ajuda de R$ 46.366 em set/2025) já foi o 9º de 554; André Abdon, o 1º. A largura de 900 px é a em que o
  // menu das seções do deputado não cabe: tem de ficar numa linha só, rolando para o lado, com o aviso de que há mais.
  { nome: "deputado-ajuda-de-custo-tiago-dimas", url: ENDERECOS["dep-143084"] ? `/${ENDERECOS["dep-143084"]}` : null, largura: 900,
    contem: [/Fora desta média: ajuda de custo de R\$ 46\.366, paga de uma vez em set\/2025\. Contando com ela, seriam R\$ [\d.]+ por mês/, /Pago de uma vez, fora da média por mês/i,
      /somaria R\$ 9\.273 por mês, bem mais do que pesaria em quem teve os 12 meses do ano/, /(?<![0-9])(?!(?:[1-9]|10)º de )[0-9]+º de [0-9]+ · /],
    semContem: [/(?<![0-9])9º de [0-9]+ · /],
    depois: `(() => {
      const f = [], proibidos = ["André Abdon", "Professora Marcivania", "Rafael Fera", "Fatima Pelaes", "Fabiano Cazeca", "Elmano Férrer", "Tiago Dimas"];
      const topo = document.querySelector("#ranking .rank-lista");
      if (!topo) return ["não achei a lista dos maiores no ranking"];
      const nomes = [...topo.querySelectorAll(".rank__nome")].map((e) => e.firstChild.textContent.trim());
      const subiu = nomes.filter((n) => proibidos.includes(n));
      if (subiu.length) f.push("entre os maiores custos por mês só por causa da ajuda de custo da posse: " + subiu.join(", "));
      return f;
    })()` },
  // topo escuro no computador de 1080 px: duas colunas (número e divisão à esquerda, contexto à direita) e a nota da ajuda de custo no pé; sem a posição (2 meses), o contexto só tem os salários mínimos
  { nome: "deputado-topo-1080", url: ENDERECOS["dep-143084"] ? `/${ENDERECOS["dep-143084"]}` : null, largura: 1080,
    contem: [/Equivale a \d+ salários mínimos por mês\s+\S*\d+%\s+vs\. mediana R\$ [0-9.]+/, /Comparado com os colegas/i, /Fora desta média: ajuda de custo de R\$ 46\.366/] },
  // larguras-limite do topo escuro (980 px é onde viram duas colunas; 1080 px é a do menu das seções): cada tipo de pessoa
  ...[["senador", "sen-", 980], ["ministro", "exe-", 980], ["governador", "gov-", 980], ["judiciario-pessoa", "jud-", 980], ["vereador-capital", "ver-", 1080], ["prefeitura", "pre-", 1080], ["deputado-estadual", "est-", 1080]]
    .map(([nome, prefixo, largura]) => ({ nome: `${nome}-topo-${largura}`, url: primeiro(prefixo), largura })),
  { nome: "deputado-topo-980", url: ENDERECOS["dep-143084"] ? `/${ENDERECOS["dep-143084"]}` : null, largura: 980, contem: [/Equivale a \d+ salários mínimos por mês/, /\d+º de \d+ · /] },
  // o MÊS da ajuda de custo vem do campo "aj" de dados.json (o mês de cada pagamento, como a folha registra); o site não estima mais (a estimativa
  // pelo mês a mês errava: Lafayette de Andrada recebeu em fev/2023 e a página dizia dezembro; Luiz Carlos Hauly, em jul/2023, e aparecia dezembro).
  // Sem "aj" na pessoa ou no período: "no período", sem mês. Vários pagamentos: os meses (ou "N pagamentos").
  { nome: "deputado-ajuda-mes-lafayette-fev-2023", url: ENDERECOS["dep-98057"] ? `/${ENDERECOS["dep-98057"]}?periodo=2023` : null,
    contem: [/Fora desta média: ajuda de custo de R\$ 39\.293, paga de uma vez em fev\/2023\./, /Paga de uma vez em fev\/2023: é o total do período/], semContem: [/dez\/2023/, /no período\./] },
  { nome: "deputado-ajuda-mes-hauly-jul-2023", url: ENDERECOS["dep-73778"] ? `/${ENDERECOS["dep-73778"]}?periodo=mandato` : null,
    contem: [/Fora desta média: ajuda de custo de R\$ 41\.651, paga de uma vez em jul\/2023\./], semContem: [/dez\/2023/, /no período\./] },
  { nome: "deputado-ajuda-mes-hauly-ano", url: ENDERECOS["dep-73778"] ? `/${ENDERECOS["dep-73778"]}?periodo=2023` : null,
    contem: [/Fora desta média: ajuda de custo de R\$ 41\.651, paga de uma vez em jul\/2023\./], semContem: [/dez\/2023/] },
  // dados simulados: sem "aj" (não diz o mês, nunca estima), dois pagamentos (lista os meses) e muitos pagamentos ("N pagamentos")
  ...[["sem-aj", (p) => { delete p.aj; }, [/paga de uma vez no período\./], [/paga de uma vez em [a-z]{3}\/20/i, /paga em [a-z]{3}\/20/i]],
    ["dois-pagamentos", (p) => { p.aj = { 2023: [[202302, 20000], [202307, 19293]], leg: [[202302, 20000], [202307, 19293]] }; }, [/paga em fev\/2023 e jul\/2023\./], [/no período\./]],
    ["cinco-pagamentos", (p) => { p.aj = { 2023: [202301, 202302, 202303, 202304, 202305].map((m) => [m, 7000]), leg: [] }; }, [/paga em 5 pagamentos\./], [/no período\./]]]
    .map(([nome, muda, contem, semContem]) => ({ nome: `deputado-ajuda-mes-simulado-${nome}`, url: ENDERECOS["dep-98057"] ? `/${ENDERECOS["dep-98057"]}?periodo=2023` : null,
      simular: (c) => { if (c !== "/dados/indice/dados.json" && c !== "/dados/dados.json") return null; const d = lerDados("dados.json"); muda(d.p.find((x) => x.id === "dep-98057")); return JSON.stringify(d); },
      contem: [/Fora desta média: ajuda de custo de R\$ 39\.293, /, ...contem], semContem })),
  { nome: "deputado-ajuda-de-custo-andre-abdon", url: ENDERECOS["dep-178831"] ? `/${ENDERECOS["dep-178831"]}` : null,
    contem: [/Fora desta média: ajuda de custo de R\$ 46\.366/, /Pago de uma vez, fora da média por mês/i], semContem: [/É o maior custo entre os deputados/, /(?<![0-9])1º de [0-9]+ · /] },
  // 2 meses de mandato: fora do ranking (mínimo de 3 meses), com a ajuda de custo à parte e sem posição
  { nome: "deputado-ajuda-de-custo-elmano-ferrer", url: ENDERECOS["dep-234406"] ? `/${ENDERECOS["dep-234406"]}` : null,
    contem: [/Fora desta média: ajuda de custo de R\$ 46\.366/, /Pago de uma vez, fora da média por mês/i], semContem: [/É o maior custo entre os deputados/, /Custa mais que \d+% dos deputados/] },
  // o 13º no contracheque é "média por mês" e diz a conta (total do período ÷ meses): conferido num deputado que recebeu 13º
  // presença e projetos (atividade.json): "X de Y", sem porcentagem; Câmara por dia de sessão e Senado por votação nominal, nunca juntos
  // fontes congeladas (situacao.json): a página diz "Folha até mar/2026: a fonte parou de publicar" (PA e RJ: governador; Campo Grande: Prefeitura)
  { nome: "governador-pa-congelada", url: primeiro("gov-pa-"), pagina: [/folha até mar\/2026: a fonte parou de publicar/i] },
  semDadoT("estado", "/governador/mg", { bloco: "#gov-folha", html: true }),
  semDadoT("zema", "/romeu-zema?periodo=2026", { bloco: "#mes-a-mes", saiu: true }),
  // cargo de vice vago em abril de 2026: com um vice (inventado) na folha de janeiro de 2027, a aba não ganha "abr/2026: sem dado"
  { nome: "mes-sem-dado-vice-vago", url: "/governador/mg", acao: true,
    simular: (c) => { if (c !== "/dados/governadores.json") return null; const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, "dados", "governadores.json"), "utf8")), e = d.e.find((x) => x.uf === "MG");
      e.oc.push({ n: "Vice Inventado", c: "vice", de: "2027-01-06", ate: null }); e.m.push([202701, "vice", e.oc.length - 1, 1000, 1000, 0, 0, null, 0, 0, ""]); return JSON.stringify(d); },
    depois: `(async () => { const esp = (ms) => new Promise((r) => setTimeout(r, ms)), f = []; await esp(1500);
      const b = [...document.querySelectorAll("#governador button")].find((x) => x.textContent === "Vice-governador"); if (!b) return ["sem a aba do vice"]; b.click(); await esp(400);
      const t = document.querySelector("#governador").textContent; if (!/Vice Inventado/.test(t)) f.push("o vice inventado não entrou"); if (/sem dado|abr\\/2026/i.test(t)) f.push("cargo vago ganhou o mês sem dado"); return f; })()` },
  // quem sai no dia 1º não teve dia no mês: só a frase do motivo; no dia 2, o lugar vazio
  ...[["01", false], ["02", true]].map(([dia, lugar]) => ({ nome: `mes-sem-dado-saida-dia-${dia}`, url: "/romeu-zema?periodo=2026", acao: true,
    simular: (c) => { if (c !== "/dados/indice/governadores-pessoas.json") return null; const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, "dados", "indice", "governadores-pessoas.json"), "utf8"));
      for (const g of d.p.find((x) => x.id === "gov-mg-romeu-zema").cg) if (g[2]) g[2] = `2026-04-${dia}`; return JSON.stringify(d); },
    depois: `(async () => { await new Promise((r) => setTimeout(r, 2500)); const b = document.querySelector("#mes-a-mes"); if (!b) return ["sem o mês a mês"];
      if (!/jan\\/2026/.test(b.textContent) || !b.textContent.includes("22/10/2026")) return ["o mês a mês não é o de 2026 ou está sem o motivo"];
      const tem = [...b.querySelectorAll("tbody tr")].some((tr) => tr.textContent.trim() === "abr/2026sem dado"); return tem === ${lugar} ? [] : ["saída no dia ${dia}: o lugar de abril " + (tem ? "apareceu" : "não apareceu")]; })()` })),
  semDadoT("simoes", "/mateus-simoes?periodo=2026", { bloco: "#mes-a-mes" }),
  { nome: "mes-sem-dado-outro-estado", url: "/governador/es", semPagina: [/sem dado/i] },
  { nome: "estado-pa-congelada", url: "/governador/pa", pagina: [/folha até mar\/2026: a fonte parou de publicar/i] },
  // posse de 06/01/2027 (EC 111/2021): até lá, a linha do eleito com o governador de hoje; a partir de lá, o eleito no lugar (a mesma regra do gerar.mjs, com a data do navegador)
  { nome: "estado-al-posse-2027", url: "/governador/al", ...(new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date()) < "2027-01-06" ? { pagina: [/Eleito para 2027–2030: JHC \(PSDB\), com posse em 06\/01\/2027/], ter: [["#gov-eleito", 1]] } : { semPagina: [/Eleito para 2027–2030/] }) },
  // o app.js troca pela data do navegador: com a posse "já passada" no arquivo, o eleito vira o governador e quem saiu vai para o histórico, uma linha só para o reeleito
  // a troca pelo relógio do próprio navegador (hoje em Brasília = relógio - 3 h): 05/01/2027 23:30 e 21:00 (já é 06/01 em UTC) ainda são a véspera; 06/01 00:30 é a posse
  // a coluna "Desde" no app: em Mato Grosso do Sul, o valor que começa na posse sai com o dia (06/01/2027); em Pernambuco, que começa no dia 1º, o mês
  ...[["ms", "06/01/2027", "jan/2027"], ["pe", "jan/2027", "01/01/2027"]].map(([uf, quer, nunca]) => {
    const n = lerDados("governadores.json").e.find((e) => e.uf === uf.toUpperCase()).h.filter((x) => x[1] === 202701).length;
    return { nome: `governador-desde-dia-${uf}`, url: `/governador/${uf}`,
      depois: `(() => { const c = [...document.querySelectorAll("#governador table.tabela-gov")].filter((t) => t.tHead && /^Desde/.test(t.tHead.textContent)).concat([...document.querySelectorAll("#governador details.tabela table.tabela-gov")])
        .flatMap((t) => [...t.tBodies[0].rows].map((r) => r.cells[0].textContent.replace("mantém o valor", "").trim()));
        const tem = c.filter((x) => x === "${quer}").length; return tem >= ${n} && !c.includes("${nunca}") ? [] : ["coluna Desde: " + c.join(" ")]; })()` };
  }),
  { nome: "posse-relogio-0501-2330", url: "/governador/al", relogio: "2027-01-05T23:30:00-03:00", pagina: [/Eleito para 2027–2030: JHC/], ter: [["#gov-eleito", 1]],
    depois: `(() => { const h1 = document.querySelector("h1"); return h1 && h1.textContent.trim() === "${AL_GOV.gov.n}" ? [] : ["o h1 devia ser ${AL_GOV.gov.n}: " + (h1 && h1.textContent)]; })()` },
  { nome: "posse-relogio-0501-2100-utc-ja-06", url: "/governador/al", relogio: "2027-01-05T21:00:00-03:00", pagina: [/Eleito para 2027–2030: JHC/], ter: [["#gov-eleito", 1]],
    depois: `(() => { const h1 = document.querySelector("h1"); return h1 && h1.textContent.trim() === "${AL_GOV.gov.n}" && new Date().toISOString().slice(0, 10) === "2027-01-06" ? [] : ["relógio ou h1 errado: " + (h1 && h1.textContent) + " " + new Date().toISOString()]; })()` },
  { nome: "posse-relogio-0601-0030", url: "/governador/al", relogio: "2027-01-06T00:30:00-03:00", semPagina: [/Eleito para 2027–2030/], pagina: [/Quem governou desde 2023/],
    depois: `(() => { const h1 = document.querySelector("h1"); return h1 && h1.textContent.trim() === "JHC" ? [] : ["o h1 devia ser JHC: " + (h1 && h1.textContent)]; })()` },
  // a linha «Atualizado em 06/01/2027»: pelo dia do navegador, de 06/01 a 31/01; em 01/02 some sem esperar outro build
  ...[["0601", "2027-01-06T00:30:00-03:00", 1], ["3101", "2027-01-31T23:30:00-03:00", 1], ["0102", "2027-02-01T00:30:00-03:00", 0], ["0501", "2027-01-05T23:30:00-03:00", 0]].map(([nome, relogio, n]) => ({ nome: `posse-linha-${nome}`, url: "/governador/al", relogio,
    depois: `(() => { const x = [...document.querySelectorAll("#atualizado-posse")]; return x.length === ${n} && x.every((e) => e.textContent === "Atualizado em 06/01/2027: posse do mandato 2027–2030." && e.getClientRects().length) ? [] : ["linhas da posse: " + x.length]; })()` })),
  // /governadores é HTML pronto, que o app não redesenha: a linha que o build pôs sai em 01/02
  ...[["3101", "2027-01-31T12:00:00-03:00", 1], ["0102", "2027-02-01T00:30:00-03:00", 0]].map(([nome, relogio, n]) => ({ nome: `posse-linha-governadores-${nome}`, url: "/governadores", relogio,
    simular: (c) => (c === "/governadores" ? { status: 200, tipo: "text/html; charset=utf-8", corpo: fs.readFileSync(path.join(PUBLICAR, "governadores.html"), "utf8").replace('<section class="bloco" id="cargo">', '<p class="nota" id="atualizado-posse">Atualizado em 06/01/2027: posse do mandato 2027–2030.</p><section class="bloco" id="cargo">') } : null),
    depois: `(async () => { await new Promise((r) => setTimeout(r, 1500)); const x = document.querySelectorAll("#atualizado-posse").length; return x === ${n} ? [] : ["linhas da posse em /governadores: " + x]; })()` })),
  // build de antes da posse e navegador depois dela: a página de quem saiu passa ao passado (fora do cargo, com a data de saída)
  { nome: "posse-relogio-pessoa-que-saiu", url: ENDERECOS[AL_GOV.gov.id] ? `/${ENDERECOS[AL_GOV.gov.id]}` : null, relogio: "2027-01-06T00:30:00-03:00", pagina: [/Fora do cargo hoje/i],
    sem: [/No cargo/] },
  // ano sem salário mínimo conhecido (2027, antes de o dados pôr o valor em meta.salario_minimo): a página mostra o valor em reais e nunca "0 salários mínimos"; o mês da posse, único publicado, leva a nota
  { nome: "governador-so-mes-da-posse-sem-salario-minimo", semSalarioMinimo: true, url: ENDERECOS["gov-al-paulo-dantas"] ? `/${ENDERECOS["gov-al-paulo-dantas"]}` : null,
    simular: (c) => {
      const id = "gov-al-paulo-dantas", reg = { m: 1, mg: 1, mc: 0, me: 0, g: 31000, c: 0, e: 0, pm: 0, mp: 0, pu: 0, ep: 0, cats: { salario: 31000 } };
      if (c === "/dados/pessoa/" + id + ".json") return JSON.stringify({ t: [[202701, 31000, 0, 0, 0, 0]], dt: {} });
      if (c !== "/dados/indice/governadores-pessoas.json" && c !== "/dados/governadores-pessoas.json") return null;
      const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8")), q = d.p.find((x) => x.id === id);
      q.per = { "2027": reg, leg: reg }; q.gp = { "2027": "g", leg: "g" }; q.ini = 202701; q.um = 202701; q.qe = [[202701, "gov"]]; delete q.tr; delete q.qs;
      return JSON.stringify(d); },
    pagina: [/R\$ 31\.000/, /O único mês publicado até agora é o da posse/], semPagina: [/\b0 salários mínimos/, /NaN|undefined/] },
  // o fuso: a data do dia é a de America/Sao_Paulo, qualquer que seja o fuso do navegador (o do teste é o do Mac; aqui o instante em UTC é o que importa)
  { nome: "posse-relogio-0601-0100-utc", url: "/governador/al", relogio: "2027-01-06T01:00:00Z", pagina: [/Eleito para 2027–2030: JHC/], ter: [["#gov-eleito", 1]] },
  { nome: "posse-relogio-0601-0330-utc", url: "/governador/al", relogio: "2027-01-06T03:30:00Z", semPagina: [/Eleito para 2027–2030/],
    depois: `(() => { const h1 = document.querySelector("h1"); return h1 && h1.textContent.trim() === "JHC" ? [] : ["o h1 devia ser JHC: " + (h1 && h1.textContent)]; })()` },
  // o 1º mês de 2027 chega (ultimo_mes = 202701) e o decreto do salário mínimo de 2027 ainda não saiu: nenhum "NaN" nem "0 salários mínimos", só o valor em reais
  ...["/cidade/sao-paulo-sp", "/deputados-estaduais/sp", "/cidade/cuiaba-mt"].map((u, i) => ({ nome: `sem-salario-minimo-de-2027-${i}`, url: u, semSalarioMinimo: true,
    simular: (c) => { if (c !== "/dados/indice/dados.json" && c !== "/dados/dados.json") return null; const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8")); d.meta.ultimo_mes = 202701; delete d.meta.salario_minimo["2027"]; return JSON.stringify(d); },
    semPagina: [/NaN|Infinity|undefined/, /\b0 salários mínimos/] })),
  // RJ com a posse já passada (o app.js troca): nada do governador em exercício pago pelo tribunal na página do governador novo
  { nome: "estado-rj-depois-da-posse", url: "/governador/rj", simular: (c) => { if (c !== "/dados/governadores.json") return null; const d = lerDados("governadores.json"); d.e.forEach((e) => { if (e.el) e.el.de = "2000-01-01"; }); return JSON.stringify(d); },
    pagina: [/Quem governou desde 2023/], semPagina: [/não recebe esse valor/, /Recebe pelo Tribunal/] },
  { nome: "estado-al-depois-da-posse", url: "/governador/al", simular: (c) => { if (c !== "/dados/governadores.json") return null; const d = lerDados("governadores.json"); d.e.forEach((e) => { if (e.el) e.el.de = "2000-01-01"; }); return JSON.stringify(d); },
    pagina: [/Quem governou desde 2023/], semPagina: [/Eleito para 2027–2030/],
    depois: `(() => { const f = [], h1 = document.querySelector("h1"); if (!h1 || h1.textContent.trim() !== "JHC") f.push("o h1 não é o eleito: " + (h1 && h1.textContent)); if (!document.body.textContent.includes("Paulo Dantas") || !document.body.textContent.includes("06/01/2027")) f.push("quem saiu não está em 'quem governou', com a data"); return f; })()` },
  // Alagoas em exercício sem saber o que recebe: nada diz nem sugere que recebe o subsídio do cargo; da saída do vice, só o mês
  { nome: "al-exercicio-incerto", url: AL_INCERTO ? "/governador/al" : null, pagina: [/Não sabemos se [^.]+ recebe esse valor ou o de deputado estadual: ele assumiu sem a titularidade do cargo/],
    semPagina: [/Ganha mais que/, /09\/10\/2026/, /9 de outubro/],
    depois: `(async () => { await new Promise((r) => setTimeout(r, 1500)); const f = [], t = (s) => (document.querySelector(s) || {}).textContent || "";
      if (!/^Subsídio do cargo/.test(t("#governador .estatistica .rotulo"))) f.push("o rótulo do alto sugere que o salário é dele: " + t("#governador .estatistica .rotulo"));
      if (!/não sabemos se ele recebe esse valor/.test(t("#cargos-estado"))) f.push("a linha do cargo na tabela");
      const atos = [...document.querySelectorAll("#governador a")].filter((a) => /Fonte\\s+oficial/.test(a.textContent)).length; if (atos !== ${AL_GOV.oc.filter((o) => o.u).length}) f.push("fontes oficiais: " + atos);
      if (!/out\\/2026/.test(t("#governador"))) f.push("a saída do vice com o mês");
      if (/Contracheque\\s+mês/.test(t("#governador"))) f.push("o link do alto promete um contracheque");
      const vice = [...document.querySelectorAll("#cargos-estado tbody tr")].find((l) => /^Vice/.test(l.textContent)); if (!vice || !/cargo vago hoje/.test(vice.textContent)) f.push("a linha do vice não diz que o cargo está vago: " + (vice && vice.textContent));
      if (document.title !== "Salário do governador de Alagoas | Contas do Poder") f.push("o título leva o nome: " + document.title);
      const de = [...document.querySelectorAll("#governador p")].find((p) => /^De onde vem o valor/.test(p.textContent)); if (!de || /com o nome de quem recebe/.test(de.textContent)) f.push("o selo da folha diz que o nome está lá: " + (de && de.textContent));
      // os cartões do mês a mês: o que foi pago não é de quem está no alto hoje
      const cartoes = [...document.querySelectorAll("#governador .estatistica")].filter((c) => /Média por mês|Recebeu em 20\\d\\d|Do cargo em 20\\d\\d/.test(c.textContent)); if (cartoes.length < 2 || cartoes.some((c) => !/Paulo Dantas|do cargo/i.test(c.textContent))) f.push("cartão sem nome: " + cartoes.map((c) => c.textContent).join(" | "));
      return f; })()` },
  { nome: "al-exercicio-incerto-pessoa", url: AL_INCERTO && ENDERECOS[AL_GOV.gov.id] ? `/${ENDERECOS[AL_GOV.gov.id]}` : null,
    pagina: [/Não sabemos se [^.]+ recebe, no exercício do cargo, o subsídio de governador ou o de deputado estadual/], semPagina: [/NaN|undefined/, /é por ela que o governador recebe/, /quanto (recebe|ganha)/i],
    // o valor do cargo não aparece como dele (no alto); nas notas do estado, mais abaixo, o que a folha pagou a quem governava antes
    depois: `(async () => { await new Promise((r) => setTimeout(r, 1500)); const t = document.title + ((document.querySelector("#app .conta__resumo") || {}).textContent || "sem resumo"); if (document.title !== "${AL_GOV.gov.n}, governador em exercício de Alagoas | Contas do Poder") return ["título: " + document.title]; const sel = (document.querySelector("#app .conta__topo .rotulo") || {}).textContent; if (sel !== "Governo de Alagoas") return ["selo: " + sel]; return /34\\.26[23]|sem resumo/.test(t) ? ["o alto da página leva o valor do cargo ou não tem resumo: " + t.slice(0, 300)] : []; })()` },
  { nome: "al-saida-do-vice-so-o-mes", url: AL_INCERTO && ENDERECOS["gov-al-ronaldo-lessa"] ? `/${ENDERECOS["gov-al-ronaldo-lessa"]}` : null,
    semPagina: [/09\/10\/2026/, /9 de outubro/],
    depois: `(async () => { await new Promise((r) => setTimeout(r, 1500)); const p = [...document.querySelectorAll("#contracheque p.nota")].map((x) => x.textContent); return p.includes("Vice-governador de 01/01/2023 a outubro de 2026.") ? [] : ["a linha do cargo dele no contracheque: " + p[0]]; })()` },
  // depois da posse (relógio do navegador em 06/01): a página de quem só esteve em exercício segue sem contracheque e sem a nota do que se recebeu
  { nome: "al-exercicio-incerto-pessoa-0601", url: AL_INCERTO && ENDERECOS[AL_GOV.gov.id] ? `/${ENDERECOS[AL_GOV.gov.id]}` : null, relogio: "2027-01-06T00:30:00-03:00",
    pagina: [/Fora do cargo hoje/i], semPagina: [/Recebeu = o bruto do mês/, /é por ela que o governador recebe/, /quanto (recebe|recebeu)/i],
    depois: `(async () => { await new Promise((r) => setTimeout(r, 1500)); const f = [], sel = (document.querySelector("#app .conta__topo .rotulo") || {}).textContent; if (sel !== "Governo de Alagoas") f.push("selo: " + sel); if (document.title !== "${AL_GOV.gov.n}, governador em exercício de Alagoas, de 2026 a 2027 | Contas do Poder") f.push("título: " + document.title); return f; })()` },
  // os cartões do mês a mês dizem de quem é o que foi pago: na aba do vice do DF (cargo vago hoje), o nome de quem recebeu; no Amazonas, com dois
  // ocupantes nos 12 meses, "do cargo"
  { nome: "cartoes-aba-do-vice-df", url: "/governador/df", depois: cartoesGov("Vice-governador", [/Média por mês.*pagamentos a Celina Leão/, /Recebeu em 20\d\d.*Celina Leão/]) },
  { nome: "cartoes-do-cargo-am", url: "/governador/am", depois: cartoesGov(null, [/Média por mês do cargo/]) },
  { nome: "cartoes-do-cargo-am-vice", url: "/governador/am", depois: cartoesGov("Vice-governador", [/Média por mês do cargo/]) },
  // quem não recebe o subsídio do cargo (Pernambuco: a governadora recebe como procuradora do Estado): o valor é o do cargo, sem "ganha mais que X%"
  { nome: "estado-pe-recebe-outra-coisa", url: "/governador/pe", pagina: [/recebe como procuradora/i], semPagina: [/Ganha mais que/],
    depois: `(() => { const r = (document.querySelector("#governador .estatistica .rotulo") || {}).textContent || ""; return /^Subsídio do cargo da governadora$/.test(r) ? [] : ["o rótulo do alto: " + r]; })()` },
  { nome: "estado-rj-congelada", url: "/governador/rj", pagina: [/folha até mar\/2026: a fonte parou de publicar/i] },
  { nome: "cidade-campo-grande-congelada", url: "/cidade/campo-grande-ms", pagina: [/folha até fev\/2026: a fonte parou de publicar/i] },
  { nome: "governador-sp-sem-congelada", url: primeiro("gov-sp-"), semPagina: [/a fonte parou de publicar/i] },
  // capital sem reserva ligada: a fonte própria, sem o aviso do tribunal
  { nome: "cidade-fortaleza-fonte-propria", url: "/cidade/fortaleza-ce", depois: `(() => {
      const f = [], tc = (document.querySelector("#cidade") || {}).textContent || "", tp = (document.querySelector("#prefeitura") || {}).textContent || "";
      if (/dados do tce-ce/i.test(tc) !== ${RES_FORT_CAMARA}) f.push("a parte da Câmara (reserva ${RES_FORT_CAMARA ? "ativa" : "inativa"}) ${RES_FORT_CAMARA ? "devia" : "não devia"} ter o aviso do TCE-CE");
      if (/dados do tce-ce/i.test(tp) !== ${RES_FORT_PREF}) f.push("a parte da Prefeitura ${RES_FORT_PREF ? "devia" : "não devia"} ter o aviso 'dados do TCE-CE' (reserva ${RES_FORT_PREF ? "ativa" : "inativa"} no situacao.json)");
      return f; })()` },
  // João Pessoa e Teresina (08/10/2026): vereador por vereador. A Câmara de João Pessoa vem de camaras.json (o valor do Tribunal de Contas não aparece na parte
  // da Câmara; a Prefeitura continua vindo do TCE-PB); a verba sai depois da folha (verba_ate): os meses sem verba dizem "ainda não publicados", não R$ 0.
  { nome: "cidade-joao-pessoa", url: "/cidade/joao-pessoa-pb", ter: [["#cidade .pessoa-chip", 29], ["#prefeitura", 1]], depois: `(() => {
      const f = [], tc = (document.querySelector("#cidade") || {}).textContent || "", tp = (document.querySelector("#prefeitura") || {}).textContent || "";
      if (!/Os 29 vereadores no cargo, um a um/.test(tc)) f.push("a Câmara não lista os 29 vereadores um a um");
      if (!/pela folha de pagamento da Câmara/.test(tc)) f.push("o salário não vem da folha da Câmara");
      if (/Tribunal de Contas|TCE-PB|em média, por vereador|pessoas no cargo de vereador|valor típico/i.test(tc)) f.push("a parte da Câmara ainda traz o valor do Tribunal de Contas");
      if (!new RegExp("publicada até ${String(JP_ATE % 100).padStart(2, "0")}\\\\/${Math.floor(JP_ATE / 100)}").test(tc)) f.push("sem a nota da verba publicada até ${JP_ROT(JP_ATE)}");
      if (!/TCE-PB/.test(tp)) f.push("a Prefeitura deixou de vir do TCE-PB");
      return f; })()` },
  { nome: "cidade-teresina", url: "/cidade/teresina-pi", ter: [["#cidade .pessoa-chip", 28]], texto: [/Os 28 vereadores no cargo, um a um/, /R\$\s24\.754,79/, /quem recebeu a cota daquele mês/], sem: [/em média, por vereador/i, /pessoas no cargo de vereador/i, /Tribunal de Contas/i], semPagina: [/Prefeitura de Teresina/i] },
  { nome: "vereador-joao-pessoa-verba-pendente", acao: true, url: ENDERECOS["ver-2507507-150002036038"] ? `/${ENDERECOS["ver-2507507-150002036038"]}?periodo=2026` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const linhas = [...document.querySelectorAll("#mes-a-mes tbody tr")].map((tr) => [...tr.cells].map((c) => c.textContent));
      const de = (m) => linhas.find((l) => l[0] === m);
      for (const m of ${JSON.stringify([JP_ROT(JP_MES(JP_ATE, 1)), JP_ROT(JP_MES(JP_ATE, 2))])}) { const l = de(m);
        if (!l) { f.push("sem a linha de " + m); continue; }
        if (l[2] !== "ainda não publicados") f.push(m + ": os gastos dizem " + JSON.stringify(l[2]) + " e deviam dizer ainda não publicados");
        if (!/sem os gastos/.test(l[3])) f.push(m + ": o custo total não diz que está sem os gastos: " + l[3]); }
      const jun = de(${JSON.stringify(JP_ROT(JP_ATE))}); if (!jun || !/^R\\$ [1-9]/.test(jun[2])) f.push(${JSON.stringify(JP_ROT(JP_ATE))} + " devia mostrar a verba em reais: " + JSON.stringify(jun));
      if (linhas.some((l) => /^R\\$ 0$/.test(l[2]) && /2026/.test(l[0]))) f.push("algum mês de 2026 mostra R$ 0 de gastos");
      if (!/A média por mês não conta esses meses/.test(document.querySelector("#mes-a-mes").textContent)) f.push("sem a nota sobre a verba publicada com atraso");
      const guardados = []; URL.createObjectURL = (bl) => { guardados.push(bl); return "blob:teste"; };
      HTMLAnchorElement.prototype.click = function () { if (this.hasAttribute("download")) this.dataset.baixou = "1"; };
      const bt = [...document.querySelectorAll("#baixar button")].find((x) => /Mês a mês/.test(x.textContent)); if (!bt) return f.concat(["sem o botão Mês a mês (CSV)"]);
      bt.click(); await esp(200);
      const csv = guardados.length ? await guardados[0].text() : "";
      if (!/,${JP_ISO(JP_MES(JP_ATE, 1))},[\\d.]+,,/.test(csv) || !/,${JP_ISO(JP_MES(JP_ATE, 2))},[\\d.]+,,/.test(csv)) f.push("no CSV, a verba dos meses depois de ${JP_ROT(JP_ATE)} devia ficar em branco");
      if (!/,${JP_ISO(JP_ATE)},[\\d.]+,[1-9][\\d.]*,/.test(csv)) f.push("no CSV, a verba de ${JP_ROT(JP_ATE)} devia ter valor");
      return f; })()` },
  // Teresina: a fonte do subsídio é o Portal da Transparência da Câmara (página inicial); as fontes só podem ser as duas desta lista
  { nome: "vereador-teresina-fontes", url: ENDERECOS["ver-2211001-180001926305"] ? `/${ENDERECOS["ver-2211001-180001926305"]}` : null, depois: `(() => {
      const f = [], ok = ["https://transparencia.teresina.pi.leg.br/project6-war/novo-home.jsf", "https://transparencia.teresina.pi.leg.br/project6-war/ext/consultarDespesaAtividade.jsf", "https://www.teresina.pi.leg.br/vereadores"];
      const links = [...document.querySelectorAll("#app a[href*='teresina.pi.leg.br']")].map((a) => a.href);
      if (!links.includes(ok[0])) f.push("sem o link do Portal da Transparência da Câmara");
      const fora = links.filter((u) => !ok.includes(u) && !u.startsWith("https://www.teresina.pi.leg.br/vereadores/")); if (fora.length) f.push("link de Teresina fora da lista: " + fora.join(", "));
      return f; })()` },
  // Vitória sem verba de gabinete (sem_verba) e Cuiabá com meses sem a verba (verba_sem: "não publicados"; depois de verba_ate: "ainda não publicados")
  { nome: "vereador-vitoria-sem-verba", url: ENDERECOS["ver-3205309-80002273761"] ? `/${ENDERECOS["ver-3205309-80002273761"]}` : null, depois: `(() => {
      const f = [], t = (document.querySelector("#contracheque") || {}).innerText || "";
      if (!/Verba de gabinete\\s+não há/.test(t)) f.push("a lista de gastos não diz que não há verba de gabinete");
      if (!/não instituiu cota parlamentar/.test(t)) f.push("sem o texto da Câmara sobre a cota parlamentar");
      return f; })()` },
  { nome: "cidade-cuiaba", url: "/cidade/cuiaba-mt", ter: [["#cidade .pessoa-chip", 27]], texto: [/Os 27 vereadores no cargo, um a um/, /pela folha de pagamento da Câmara/], sem: [/em média, por vereador/i, /total pago ao cargo/i, /não publicou a verba indenizatória/i] },
  { nome: "vereador-cuiaba-verba-sem", acao: true, url: ENDERECOS["ver-5103403-110002017762"] ? `/${ENDERECOS["ver-5103403-110002017762"]}?periodo=2026` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const linhas = [...document.querySelectorAll("#mes-a-mes tbody tr")].map((tr) => [...tr.cells].map((c) => c.textContent));
      const de = (m) => linhas.find((l) => l[0] === m);
      // a Câmara publicou a verba de fev e abr/2026 (rodada de 18/11/2026): nenhum mês fica em "não publicados" e as notas de falta somem
      for (const m of ["jan/2026", "fev/2026", "mar/2026", "abr/2026", "ago/2026", "set/2026"]) { const l = de(m); if (!l || !/^R\\$ [1-9]/.test(l[2])) f.push(m + " devia mostrar a verba em reais: " + JSON.stringify(l)); }
      const txt = document.querySelector("#mes-a-mes").textContent;
      // "ainda não publicados" só vale nos meses depois de verba_ate (a folha anda um mês à frente da verba: lido de camaras.json, não fixo aqui)
      if (/(?<!ainda )não publicados/.test(txt) || /não publicou a verba de/.test(txt)) f.push("a página ainda diz que a verba não foi publicada");
      if (/ainda não publicados/.test(txt) && !${CUIABA_ATE_ANTES_DA_FOLHA}) f.push("diz 'ainda não publicados' sem a verba estar atrás da folha");
      const guardados = []; URL.createObjectURL = (bl) => { guardados.push(bl); return "blob:teste"; };
      HTMLAnchorElement.prototype.click = function () { if (this.hasAttribute("download")) this.dataset.baixou = "1"; };
      const bt = [...document.querySelectorAll("#baixar button")].find((x) => /Mês a mês/.test(x.textContent)); if (!bt) return f.concat(["sem o botão Mês a mês (CSV)"]);
      bt.click(); await esp(200);
      const csv = guardados.length ? await guardados[0].text() : "";
      for (const m of ["2026-02", "2026-04", "2026-09"]) if (!new RegExp("," + m + ",[\\\\d.]+,[1-9][\\\\d.]*,").test(csv)) f.push("no CSV, a verba de " + m + " devia ter valor");
      if (!/,2026-03,[\\d.]+,[1-9][\\d.]*,/.test(csv)) f.push("no CSV, a verba de 2026-03 devia ter valor");
      return f; })()` },
  // Câmara sem a verba na fonte que lemos (São Luís e Aracaju: verba_nome nulo, sem sem_verba): "não publicados" no lugar de R$ 0 no topo, na lista, na tabela mês a mês e no CSV
  ...[["sao-luis", "ver-2111300-"], ["aracaju", "ver-2800308-"], ["rio-branco", "ver-1200401-"]].map(([cidade, prefixo]) => ({ nome: `vereador-${cidade}-gastos-nao-publicados`, acao: true, url: primeiro(prefixo), depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), t = (document.querySelector("#contracheque") || {}).innerText || "";
      if (!/Os gastos do mandato não aparecem na fonte que lemos/.test(t)) f.push("o topo não diz que os gastos do mandato não aparecem na fonte");
      if (!/não publicados\\s+gastos do mandato/.test(t)) f.push("a divisão do custo não mostra gastos do mandato: não publicados");
      if (/R\\$ 0\\s+em gastos do mandato/.test(t) || /\\+ R\\$ 0 em gastos/.test(t)) f.push("ainda mostra R$ 0 em gastos do mandato");
      if (!/Gastos do mandato\\s+não publicados\\s+Não aparecem na fonte que lemos/.test(t)) f.push("a lista de gastos não diz não publicados");
      const linhas = [...document.querySelectorAll("#mes-a-mes tbody tr")].map((tr) => [...tr.cells].map((c) => c.textContent));
      if (!linhas.length) f.push("sem a tabela mês a mês");
      linhas.forEach((l) => { if (l[2] !== "não publicados" || !/sem os gastos/.test(l[3])) f.push(l[0] + ": a tabela diz " + JSON.stringify(l.slice(2))); });
      const guardados = []; URL.createObjectURL = (bl) => { guardados.push(bl); return "blob:teste"; };
      HTMLAnchorElement.prototype.click = function () { if (this.hasAttribute("download")) this.dataset.baixou = "1"; };
      const bt = [...document.querySelectorAll("#baixar button")].find((x) => /Mês a mês/.test(x.textContent)); if (!bt) return f.concat(["sem o botão Mês a mês (CSV)"]);
      bt.click(); await esp(200);
      const csv = guardados.length ? await guardados[0].text() : "", ls = csv.replace(/^\\ufeff/, "").split("\\r\\n").filter(Boolean).slice(1);
      if (!ls.length) f.push("o CSV não tem linhas");
      ls.forEach((l) => { if (!/,\\d{4}-\\d{2},[\\d.]+,,/.test(l)) f.push("no CSV, a verba devia ficar em branco: " + l.slice(0, 80)); });
      return f; })()` })),
  // rankings e Comparar: São Luís e Aracaju (verba não lida) não têm a lista de verba nem o "custo" (só o salário), e a posição diz "recebe"; Vitória (sem verba) não tem a lista de verba
  ...[["sao-luis", 2111300, "São Luís"], ["aracaju", 2800308, "Aracaju"], ["rio-branco", 1200401, "Rio Branco"]].map(([cidade, cod, nomeC]) => ({ nome: `ranking-${cidade}-sem-verba-lida`, acao: true, url: verCom2025(cod), depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const sel = document.querySelector("#ranking #metrica"); if (!sel) return ["sem o seletor Comparar por no ranking"];
      const ops = [...sel.options].map((o) => o.textContent);
      if (ops.some((o) => /Verba do gabinete usada/.test(o))) f.push("o ranking ainda oferece a verba do gabinete: " + ops.join(" | "));
      if (ops.some((o) => /^Custo por mês/.test(o))) f.push("o ranking ainda oferece o custo por mês (só o salário): " + ops.join(" | "));
      if (sel.value !== "ganha") f.push("a métrica padrão devia ser o que vai para o bolso e é " + sel.value);
      const rk = document.querySelector("#ranking").innerText;
      if (!/${nomeC}: gastos do mandato não publicados na fonte que lemos/.test(rk)) f.push("o ranking não tem a nota dos gastos não publicados");
      const pos = (document.querySelector(".posicao-faixa") || {}).innerText || "";
      if (!pos) f.push("sem a posição entre os colegas (o teste não vale)");
      else if (/custa|custo|custam/i.test(pos) || !/receb/i.test(pos)) f.push("a posição entre os colegas devia dizer recebe: " + pos.replace(/\\s+/g, " ").slice(0, 120));
      return f; })()` })),
  { nome: "ranking-vitoria-sem-verba", acao: true, url: ENDERECOS["ver-3205309-80002273761"] ? `/${ENDERECOS["ver-3205309-80002273761"]}` : null, depois: `(async () => {
      const f = [], sel = document.querySelector("#ranking #metrica"); if (!sel) return ["sem o seletor Comparar por no ranking"];
      const ops = [...sel.options].map((o) => o.textContent);
      if (ops.some((o) => /Verba do gabinete usada/.test(o))) f.push("o ranking de Vitória ainda oferece a verba do gabinete");
      if (!ops.some((o) => /^Custo por mês/.test(o))) f.push("o ranking de Vitória devia ter o custo por mês (sem verba, ele é completo): " + ops.join(" | "));
      if (!/não instituiu cota parlamentar[^]*Por isso não há ranking de verba/.test(document.querySelector("#ranking").innerText)) f.push("o ranking não tem a nota de que não há verba");
      return f; })()` },
  // a diferença e a porcentagem do Comparar saem dos valores escritos na linha: 13 e 22 pessoas dão "+9 (+69%)", não os "+8 (+61%)" das médias com decimais
  { nome: "comparar-diferenca-bate", acao: true, url: ENDERECOS["dep-204536"] ? `/${ENDERECOS["dep-204536"]}` : null,
    simular: (c) => { if (c !== "/dados/indice/dados.json" && c !== "/dados/dados.json") return null; const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8"));
      for (const [id, pm, g] of [["dep-204536", 134, 120004.8], ["dep-204534", 216, 240007.2]]) Object.assign(d.p.find((x) => x.id === id).per["2025"], { mp: 10, pm, mg: 12, g, gf: 0 });
      return JSON.stringify(d); },
    depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const campo = document.querySelector("#busca-comparar"); if (!campo) return ["sem o campo Comparar"];
      campo.focus(); await esp(2500); campo.value = "Tabata Amaral"; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(500);
      const b = document.querySelector("#comparar .sugestoes button"); if (!b) return ["a busca do Comparar não achou Tabata Amaral"];
      b.click(); await esp(800);
      const n = (t) => Number(t.replace(/[^0-9,]/g, "").replace(",", "."));
      const linhas = [...document.querySelectorAll("#comparar .comp-tabela tbody tr")].map((tr) => [...tr.cells].map((c) => c.textContent));
      const pessoas = linhas.find((l) => l[0] === "Pessoas na equipe");
      if (!pessoas || pessoas[3] !== "+9 (+69%)") f.push("Pessoas na equipe devia dar +9 (+69%): " + JSON.stringify(pessoas));
      for (const l of linhas) {
        const m = /^([+−])(.*?)(?: \\(([^)]*)%\\))?$/.exec(l[3]); if (!m) { if (l[3] === "igual" && n(l[1]) !== n(l[2])) f.push("igual com valores diferentes: " + l.join(" | ")); continue; }
        const va = n(l[1]), vb = n(l[2]), dif = (m[1] === "+" ? 1 : -1) * n(m[2]);
        if (dif !== vb - va) f.push("a diferença não bate com a linha: " + l.join(" | "));
        if (m[3] !== undefined && Number(m[3].replace("−", "-")) !== Math.round(((vb - va) / va) * 100)) f.push("a porcentagem não bate com a linha: " + l.join(" | "));
      }
      return f; })()` },
  // o salário mínimo do governador é o do ano de hoje (Brasília): com o de 2027 já nos dados, dezembro segue com R$ 1.621 e janeiro usa R$ 1.743
  ...[["2026-12-31T23:30:00-03:00", "1.621"], ["2027-01-01T00:30:00-03:00", "1.743"]].map(([relogio, v]) => ({ nome: `governador-salario-minimo-${relogio.slice(0, 10)}`, url: "/governador/sp", relogio,
    simular: (c) => { if (c !== "/dados/indice/dados.json" && c !== "/dados/dados.json") return null; const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8")); d.meta.salario_minimo["2027"] = 1743; return JSON.stringify(d); },
    pagina: [new RegExp(`salários mínimos de R\\$\\s${v.replace(".", "\\.")}`)] })),
  // entre 05/01/2027 e o mês de janeiro no Portal, a inicial e o guia avisam que quem tomou posse ainda não aparece; antes e depois, não
  ...[["0401", "2027-01-04T12:00:00-03:00", 202611, false], ["0501", "2027-01-05T00:30:00-03:00", 202611, true], ["portal-jan", "2027-03-02T12:00:00-03:00", 202701, false]].map(([n, relogio, mes, tem]) => ({ nome: `ministros-aviso-${n}`, acao: true, url: "/", relogio,
    simular: (c) => { if (c !== "/dados/indice/dados.json" && c !== "/dados/dados.json") return null; const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8")); d.meta.ultimo_mes_executivo = mes; return JSON.stringify(d); },
    depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), re = /Quem tomou posse em janeiro de 2027 aparece quando o Portal/;
      await esp(1500);
      const s = document.querySelector("#governo"); if (!s) return ["sem a seção Governo federal"];
      if (re.test(s.textContent) !== ${tem}) f.push("a seção Governo federal " + (${tem} ? "devia ter" : "não devia ter") + " o aviso");
      document.querySelector("#abrir-guia").click(); await esp(600);
      const op = [...document.querySelectorAll("#guia button")].find((b) => /Governo federal/.test(b.textContent)); if (!op) return f.concat("sem a opção Governo federal no guia");
      op.click(); await esp(600);
      if (re.test(document.querySelector("#guia").textContent) !== ${tem}) f.push("o guia " + (${tem} ? "devia ter" : "não devia ter") + " o aviso");
      return f; })()` })),
  // o período inteiro do governo federal passa por dois mandatos a partir de jan/2027: o rótulo diz desde quando (Câmara e Senado continuam "Mandato todo")
  { nome: "periodo-governo-federal", url: ENDERECOS["dep-204536"] && "/lula", pagina: [/Desde fev\/2023/], semPagina: [/Mandato todo/] },
  { nome: "periodo-deputado", url: ENDERECOS["dep-204536"] ? `/${ENDERECOS["dep-204536"]}` : null, pagina: [/Mandato todo/] },
  // o governo federal vai até o mês do Portal da Transparência (ultimo_mes_executivo), atrás dos da Câmara e do Senado: o rótulo do ano e o "Dados até"
  { nome: "executivo-ultimo-mes-rotulo", url: ENDERECOS["dep-204536"] && "/lula?periodo=2026", pagina: [new RegExp(`em 2026 \\(até ${EXEC_T.exec}\\)`, "i")], semPagina: EXEC_T.atrasado ? [new RegExp(`\\(até ${EXEC_T.geral}\\)`)] : [],
    depois: `(async () => { const h = await (await fetch(location.pathname)).text(); return h.includes("Dados até ${EXEC_T.exec}/${EXEC_T.anoExec}.") ? [] : ["o HTML entregue devia dizer Dados até ${EXEC_T.exec}/${EXEC_T.anoExec}: " + (h.match(/Dados até [^.<]*/) || [])[0]]; })()` },
  // quem teve os dois cargos e hoje está no Congresso vai até o último mês com dados dele, que pode passar do mês do Portal
  { nome: "executivo-ultimo-mes-dois-cargos", url: EXEC_T.doisCargos ? `/${ENDERECOS[EXEC_T.doisCargos]}?periodo=2026` : null, pagina: [new RegExp(`em 2026 \\(até ${EXEC_T.geral}\\)`, "i")] },
  // o endereço de um eleito ainda sem página já está em enderecos.json: é "não achamos esta página", não um erro de carregamento
  { nome: "eleito-sem-pagina", url: SEM_PAGINA ? `/${SEM_PAGINA}` : null, falhasEsperadas: SEM_PAGINA ? [`/${SEM_PAGINA}`] : [], pagina: [/Não achamos esta página/], semPagina: [/Não foi possível carregar/, /Cannot read/] },
  // salário pela lei (sem folha): o valor por mês é o subsídio e o mês a mês conta só os dias no cargo, na página, no HTML entregue, no texto de compartilhar e na imagem
  { nome: "salario-da-lei-textos", acao: true, url: ENDERECOS["gov-ap-clecio-luis"] ? `/${ENDERECOS["gov-ap-clecio-luis"]}` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      await esp(1500);
      const tela = limpo(document.querySelector("#app").textContent);
      if (!tela.includes("o valor por mês é o subsídio, e o mês a mês conta só os dias no cargo")) f.push("a página não diz que o valor por mês é o subsídio");
      if (/proporcional aos dias no cargo/.test(tela)) f.push("a página ainda diz proporcional aos dias no cargo");
      const html = limpo(await (await fetch(location.pathname)).text());
      if (!html.includes("o mês a mês conta só os dias no cargo") || /\\(bruto\\), pelos dias no cargo/.test(html)) f.push("o HTML entregue não tem o texto novo");
      const textos = [], desenhar = CanvasRenderingContext2D.prototype.fillText;
      CanvasRenderingContext2D.prototype.fillText = function (t, x, y, ...r) { textos.push([String(t), x + this.measureText(t).width, this.canvas.width]); return desenhar.call(this, t, x, y, ...r); };
      // outro período: a imagem é desenhada de novo, já com o fillText espiado
      const pilula = [...document.querySelectorAll("button")].find((b) => /^Desde /.test(b.textContent.trim())); if (pilula) { pilula.click(); await esp(1500); }
      const botao = [...document.querySelectorAll("button")].find((b) => /^(Enviar a imagem|Compartilhar imagem)$/.test(b.textContent));
      if (!botao) return f.concat(["sem o botão da imagem"]);
      botao.click(); await esp(3500);
      const aviso = textos.find((t) => t[0].includes("O valor por mês é o subsídio; no mês a mês, só os dias no cargo."));
      if (!aviso) f.push("a imagem não tem o aviso novo: " + JSON.stringify(textos.map((t) => t[0])).slice(-600));
      else if (aviso[1] > aviso[2] - 40) f.push("o aviso da imagem passa da margem: " + Math.round(aviso[1]) + " de " + aviso[2]);
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join("\\n");
      if (!zap.includes("(o subsídio oficial do cargo") || !zap.includes("o mês a mês conta só os dias no cargo")) f.push("o texto de compartilhar não tem o aviso novo");
      return f; })()` },
  // o salário da lei que mudou dentro do período: o "por mês" é a média dos subsídios (tela, HTML entregue, imagem e texto). Com um subsídio só
  // (salario-da-lei-textos), "é o subsídio"
  { nome: "salario-da-lei-media", acao: true, url: ENDERECOS["gov-to-wanderlei-barbosa"] ? `/${ENDERECOS["gov-to-wanderlei-barbosa"]}?periodo=2025` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      await esp(1500);
      const tela = limpo(document.querySelector("#app").textContent);
      if (!tela.includes("o valor por mês é a média dos subsídios do período, e o mês a mês conta só os dias no cargo")) f.push("a página não diz que o valor por mês é a média dos subsídios");
      if (tela.includes("o valor por mês é o subsídio,")) f.push("a página ainda diz que o valor por mês é o subsídio");
      const html = limpo(await (await fetch(location.pathname)).text());
      if (!html.includes("(a média dos subsídios) foi de") || html.includes("(o subsídio) foi de")) f.push("o HTML entregue não diz a média dos subsídios");
      const textos = [], desenhar = CanvasRenderingContext2D.prototype.fillText;
      CanvasRenderingContext2D.prototype.fillText = function (t, x, y, ...r) { textos.push([String(t), x + this.measureText(t).width, this.canvas.width]); return desenhar.call(this, t, x, y, ...r); };
      // "Desde jan/2025" (o subsídio também muda nele): a imagem deste período ainda não foi desenhada, e sai já com o fillText espiado
      const pilula = (re) => [...document.querySelectorAll("button")].find((b) => re.test(b.textContent.trim()));
      pilula(/^Desde /).click(); await esp(1500);
      pilula(/^(Enviar a imagem|Compartilhar imagem)$/).click(); await esp(3500);
      const a1 = textos.find((t) => t[0].startsWith("O valor por mês é a média dos subsídios; no mês a mês, só os dias no cargo."));
      if (!a1) f.push("a imagem não diz a média dos subsídios");
      if (!textos.some((t) => t[0].includes("A folha não é aberta."))) f.push("a imagem perdeu a frase final");
      const fora = textos.filter((t) => /subsídios|folha não/.test(t[0]) && t[1] > t[2] - 40);
      if (fora.length) f.push("o aviso da imagem passa da margem: " + JSON.stringify(fora));
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join("\\n");
      if (!zap.includes("(a média dos subsídios oficiais do cargo:")) f.push("o texto de compartilhar não diz a média dos subsídios");
      return f; })()` },
  // a folha que ainda não saiu, no texto de compartilhar de uma mulher: "a folha dela" (hoje ninguém está assim: a pessoa é simulada)
  { nome: "salario-da-lei-mulher", acao: true, url: ENDERECOS["gov-ap-clecio-luis"] ? `/${ENDERECOS["gov-ap-clecio-luis"]}` : null,
    simular: (c) => { if (c !== "/dados/indice/governadores-pessoas.json") return null; const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8")); Object.assign(d.p.find((p) => p.id === "gov-ap-clecio-luis"), { af: 1, fem: 1 }); return JSON.stringify(d); },
    depois: `(async () => { await new Promise((r) => setTimeout(r, 1500));
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => decodeURIComponent(a.href.split("text=")[1])).join("\\n");
      return /a folha dela ainda não foi publicada/.test(zap) && !/a folha dele/.test(zap) ? [] : ["o texto de compartilhar devia dizer a folha dela: " + (zap.match(/.{0,20}a folha .{0,30}/) || [zap.slice(0, 200)])[0]]; })()` },
  // Comparar: quem só tem o que recebe (Prefeitura, governo do estado, tribunais) não tem gastos publicados. Falta de dado não é zero
  comparar("comparar-deputado-governador", "dep-204536", "Tarcísio de Freitas", { gastos: ["", "não publicados", "não se compara"], custo: "não se compara", nota: /Os gastos do cargo de Tarcísio de Freitas não são publicados por pessoa/ }),
  comparar("comparar-senador-prefeito", IDS_COMP.senador, "Ricardo Nunes", { gastos: ["", "não publicados", "não se compara"], custo: "não se compara", nota: /Os gastos do cargo de Ricardo Nunes não são publicados por pessoa/ }),
  comparar("comparar-deputado-ministro-stf", "dep-204536", IDS_COMP.stf, { gastos: ["", "não publicados", "não se compara"], custo: "não se compara", nota: /não são publicados por pessoa/ }),
  comparar("comparar-deputado-ministro-diarias", "dep-204536", IDS_COMP.diarias, { gastos: ["", "em diárias", "não se compara"], custo: "não se compara", nota: /a fonte traz só as diárias de viagem, que ficam à parte/ }),
  // o governo federal não tem cota nem equipe de gabinete na fonte; as viagens são publicadas e se comparam, com a nota do que entra em cada um
  comparar("comparar-ministro-deputado", "exe-1041155", "Tabata Amaral", { gastos: ["", "", null], custo: "compara", lado: 1, nota: /de Luiz Marinho, as viagens oficiais; de Tabata Amaral, a cota parlamentar/ }),
  comparar("comparar-presidente-senador", "exe-3116237", IDS_COMP.nomeSenador, { gastos: ["", "", null], custo: "compara", lado: 1, nota: /de Lula, as viagens oficiais; de .*a cota parlamentar/ }),
  // quem teve os dois cargos: o que é publicado dele continua na tabela
  comparar("comparar-dois-cargos-ministro", "jun-215400", "Geraldo Alckmin", { gastos: ["", "", null], custo: "compara", lado: 2, publicado: 1, nota: /de André Fufuca, .*viagens oficiais.*; de Geraldo Alckmin, as viagens oficiais/ }),
  { nome: "faixa-prefeitura-vereador", url: ENDERECOS["pre-3550308-paulo-jesus-frange"] ? `/${ENDERECOS["pre-3550308-paulo-jesus-frange"]}` : null, acao: true, depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const t = (document.querySelector("nav.cargos") || {}).textContent || "";
      return t.includes("O custo como vereador inclui os gastos do mandato, quando publicados; o da Prefeitura só tem o que a pessoa recebe.") ? [] : ["a faixa dos dois cargos não diz o que o custo inclui: " + t]; })()` },
  // equipe com custo e sem a contagem (Marina Silva, deputada, em 2026): "—" na página, só o custo no texto de compartilhar, fora do ranking de
  // pessoas com a frase certa. Nunca "0 pessoas"
  { nome: "equipe-sem-contagem", acao: true, url: ENDERECOS["dep-220637"] ? `/${ENDERECOS["dep-220637"]}?periodo=2026` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      await esp(1500);
      const blocos = [...document.querySelectorAll(".estatistica")].map((e) => limpo(e.textContent)).filter((t) => t.startsWith("Pessoas"));
      if (!blocos.length) f.push("sem o número de pessoas na página");
      for (const t of blocos) if (!t.startsWith("Pessoas—sem a contagem neste período")) f.push("o número de pessoas devia ser — : " + t);
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join("\\n");
      if (!/À parte, a equipe do gabinete: R\\$ [\\d.]+ por mês/.test(zap) || /\\b0 pessoas/.test(zap)) f.push("o texto de compartilhar: " + zap);
      const sec = document.querySelector("#ranking"); if (sec) { const d = sec.closest("details"); if (d) d.open = true; sec.scrollIntoView(); }
      await esp(2500);
      const sel = [...document.querySelectorAll("#ranking select")].find((s) => [...s.options].some((o) => o.value === "pessoas"));
      if (!sel) f.push("sem o ranking de pessoas na equipe");
      else {
        sel.value = "pessoas"; sel.dispatchEvent(new Event("change", { bubbles: true })); await esp(1200);
        const r = limpo(document.querySelector("#ranking").textContent);
        if (!r.includes("Marina Silva não entra nesta lista: não há a contagem de pessoas da equipe neste período.")) f.push("o ranking não diz por que ela fica fora: " + r.slice(0, 300));
      }
      return f; })()` },
  // deputada sem nenhum mês de equipe: "—" sem diferença, com a nota (e não "0" nem "não publicados"). O zero de verdade que continua: os gastos com
  // mês publicado e sem valor, que o comparar.mjs confere pelos dados
  { nome: "comparar-sem-mes-de-equipe", acao: true, url: ENDERECOS["dep-208297"] ? `/${ENDERECOS["dep-208297"]}?periodo=2025` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      const campo = document.querySelector("#busca-comparar"); if (!campo) return ["sem o campo Comparar"];
      campo.focus(); await esp(2500); campo.value = "Tabata Amaral"; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(600);
      const b = document.querySelector("#comparar .sugestoes button"); if (!b) return ["a busca não achou Tabata Amaral"];
      b.click(); await esp(900);
      const linhas = [...document.querySelectorAll("#comparar .comp-tabela tbody tr")].map((tr) => [...tr.cells].map((c) => limpo(c.textContent)));
      for (const nome of ["Equipe do gabinete", "Pessoas na equipe", "Por pessoa da equipe"]) {
        const l = linhas.find((x) => x[0] === nome);
        if (!l || l[1] !== "—" || l[3] !== "não se compara") f.push(nome + " devia mostrar — sem diferença: " + JSON.stringify(l));
      }
      if (!document.querySelector("#comparar").textContent.includes("a fonte não traz gasto com equipe em nome desta pessoa neste período")) f.push("sem a nota da equipe");
      return f; })()` },
  // verba à espera (campo ve, do dados), com o arquivo simulado: um mês de um deputado estadual, e o período inteiro (mc 0). Nunca R$ 0
  { nome: "verba-a-espera-mes", acao: true, url: ENDERECOS[ESPERA] ? `/${ENDERECOS[ESPERA]}?periodo=2026` : null, simular: simularEspera([202603]), depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      await esp(1500);
      const linha = [...document.querySelectorAll("details.tabela tbody tr")].map((tr) => [...tr.cells].map((c) => limpo(c.textContent))).find((l) => l[0] === "mar/2026");
      if (!linha || linha[2] !== "ainda não publicados") f.push("março devia dizer ainda não publicados: " + JSON.stringify(linha));
      const t = limpo(document.querySelector("#app").textContent);
      if (!/Em mar\\/2026, a fonte já tem a verba de outros deputados, mas ainda não a de Marcelo Sobral; o mês fica fora da média até sair\\./.test(t)) f.push("sem a nota do mês à espera");
      return f; })()` },
  { nome: "verba-a-espera-periodo", acao: true, url: ENDERECOS[ESPERA] ? `/${ENDERECOS[ESPERA]}?periodo=2026` : null, simular: simularEspera("2026"), depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      await esp(1500);
      const topo = limpo((document.querySelector("#contracheque") || {}).textContent || "");
      if (!topo.includes("ainda não publicados") || /R\$ 0 em/.test(topo)) f.push("o topo devia dizer ainda não publicados: " + topo.slice(0, 300));
      const campo = document.querySelector("#busca-comparar"); if (!campo) return f.concat("sem o campo Comparar");
      campo.focus(); await esp(2500); campo.value = "Agente Federal Danilo Balas"; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(600);
      const b = document.querySelector("#comparar .sugestoes button"); if (!b) return f.concat("a busca não achou Agente Federal Danilo Balas");
      b.click(); await esp(900);
      const linhas = [...document.querySelectorAll("#comparar .comp-tabela tbody tr")].map((tr) => [...tr.cells].map((c) => limpo(c.textContent)));
      for (const n of ["Gastos do mandato ou do cargo", "Verba do gabinete (vereador ou deputado estadual)", "Custo por mês"]) {
        const l = linhas.find((x) => x[0] === n);
        if (!l || (n !== "Custo por mês" && l[1] !== "ainda não publicados") || l[3] !== "não se compara") f.push(n + ": " + JSON.stringify(l));
      }
      if (!/A fonte ainda não publicou a verba de Marcelo Sobral neste período/.test(limpo(document.querySelector("#comparar").textContent))) f.push("sem a nota no Comparar");
      return f; })()` },
  // a equipe estimada dos senadores está em revisão: o aviso junto do valor (e no HTML pronto), sem a equipe no texto de compartilhar; nada nos deputados
  ...[["aviso-equipe-senadora", "sen-5979", true, true], ["aviso-equipe-senador", "sen-6336", true, false], ["aviso-equipe-dois-cargos", "jun-1317896", true, false],
    ["aviso-equipe-deputado", "dep-220715", false, false]].map(([nome, id, avisa, noHtml]) => ({ nome, acao: true, url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=2025` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), frase = /Estamos revendo a estimativa da equipe dos senadores: em muitos casos, o valor está errado\\. A correção sai em janeiro\\./;
      await esp(1500);
      const lista = (document.querySelector("#contracheque") || {}).textContent || "", equipe = (document.querySelector("#equipe") || {}).textContent || "";
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => decodeURIComponent(a.href.split("text=")[1])).join("\\n");
      if (frase.test(lista) !== ${avisa}) f.push("o aviso na lista devia ser ${avisa}");
      if (frase.test(equipe) !== ${avisa}) f.push("o aviso no mês a mês da equipe devia ser ${avisa}");
      if (/equipe do gabinete: /i.test(zap) === ${avisa}) f.push("a equipe no texto de compartilhar: " + zap);
      const html = await (await fetch(location.pathname)).text();
      if ((${noHtml} || (${avisa} && html.includes("a equipe do gabinete (paga a outras pessoas"))) && !frase.test(html)) f.push("o HTML pronto mostra a equipe sem o aviso");
      return f; })()` })),
  // as medianas da equipe dos senadores (inicial) e a frase de /brasil: o aviso só no cartão do Senado
  ...[["aviso-equipe-inicial", "/", "#tipico article"], ["aviso-equipe-brasil", "/brasil", "article.brasil-linha"]].map(([nome, url, cartoes]) => ({ nome, url, acao: true, depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const com = [...document.querySelectorAll("${cartoes}")].filter((c) => /Estamos revendo a estimativa da equipe dos senadores/.test(c.textContent)).map((c) => c.querySelector("h2, h3").textContent);
      return com.length === 1 && /^Senador/.test(com[0]) ? [] : ["o aviso devia estar só no cartão do Senado: " + JSON.stringify(com)]; })()` })),
  // no ranking por equipe dos senadores, o aviso vem antes das listas de nomes
  ...["equipe", "pessoas", "porPessoa"].map((m) => ({ nome: `aviso-equipe-ranking-${m.toLowerCase()}`, url: "/", acao: true, depois: `(async () => {
      const esp = (ms) => new Promise((r) => setTimeout(r, ms));
      await esp(1500);
      const abrir = [...document.querySelectorAll("button")].find((b) => /^Ver o ranking/.test(b.textContent)); if (abrir) { abrir.click(); await esp(800); }
      const sen = [...document.querySelectorAll("#ranking .grupo-pilulas button")].find((b) => b.textContent === "Senadores"); if (!sen) return ["sem o ranking"]; sen.click(); await esp(800);
      const sel = document.querySelector("#ranking #metrica"); sel.value = "${m}"; sel.dispatchEvent(new Event("change", { bubbles: true })); await esp(800);
      const aviso = [...document.querySelectorAll("#ranking p.aviso")].find((x) => /Estamos revendo a estimativa da equipe dos senadores/.test(x.textContent)), lista = document.querySelector("#ranking .rank-lista");
      return aviso && lista && aviso.compareDocumentPosition(lista) & Node.DOCUMENT_POSITION_FOLLOWING ? [] : ["o aviso devia vir antes da lista: " + !!aviso + " " + !!lista]; })()` })),
  // quem não tem nenhum mês de gasto não entra no ranking de custo só com o salário
  { nome: "ranking-custo-sem-gasto", acao: true, url: ENDERECOS["dep-154178"] ? `/${ENDERECOS["dep-154178"]}?periodo=2025` : null, depois: `(async () => {
      const esp = (ms) => new Promise((r) => setTimeout(r, ms));
      await esp(1500);
      const abrir = [...document.querySelectorAll("button")].find((b) => /^Ver o ranking|^Comparar com os colegas/.test(b.textContent)); if (abrir) { abrir.click(); await esp(800); }
      const t = ((document.querySelector("#ranking") || {}).textContent || "").replace(/\\u00a0/g, " ");
      return /não entra nesta lista: a fonte não traz gasto em nome desta pessoa neste período\./.test(t) ? [] : ["o ranking devia deixar de fora: " + t.slice(0, 500)]; })()` },
  // vereador que começou depois do último mês da verba: o mês sem gasto é "—" e o que falta sair é "ainda não publicados"; a página não diz que a Câmara não publica
  { nome: "gastos-mes-antes-do-cargo", acao: true, url: ENDERECOS["ver-5103403-110002120646"] ? `/${ENDERECOS["ver-5103403-110002120646"]}?periodo=2026` : null, depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const f = [], linhas = [...document.querySelectorAll("#mes-a-mes details.tabela tbody tr")].map((tr) => [...tr.cells].map((c) => c.textContent.replace(/\\u00a0/g, " ")));
      const de = (m) => (linhas.find((l) => l[0] === m) || [])[2];
      if (de("out/2026") !== "—" || de("nov/2026") !== "ainda não publicados") f.push("meses: " + JSON.stringify(linhas));
      if (/não aparecem na fonte que lemos/.test((document.querySelector("#app") || document.body).textContent)) f.push("a página diz que a Câmara não publica");
      return f; })()` },
  // "Como a conta fecha" de quem teve os dois cargos: com a equipe do Senado, sem a linha e sem a frase (a equipe era dos
  // suplentes), com o aviso no lugar; na Câmara a linha continua
  ...[["aviso-equipe-conta-camilo", "jun-1317896", "2024", true], ["aviso-equipe-conta-dias", "jun-3035730", "2026", true],
    ["aviso-equipe-conta-camilo-mandato", "jun-1317896", "leg", true], ["aviso-equipe-conta-camara", "jun-3482346", "leg", false]].map(([nome, id, k, senado]) => ({
    nome, acao: true, url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=${k}` : null, depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const f = [], q = document.querySelector("details.conta-cargos"), t = ((q || {}).textContent || "").replace(/\\u00a0/g, " ");
      if (!/Custo total no período/.test(t)) f.push("falta o quadro da conta: " + t.slice(0, 200));
      if (/Estamos revendo a estimativa da equipe dos senadores/.test(t) !== ${senado}) f.push("o aviso no quadro devia ser ${senado}");
      if (/À parte: equipe do gabinete/.test(t) === ${senado}) f.push("a linha da equipe no quadro está errada: " + t.slice(0, 400));
      if (${senado} && /ainda registrou|com a equipe do gabinete|e equipe do gabinete/.test(t)) f.push("frase antiga sobre a equipe do Senado: " + t.slice(-500));
      return f; })()` })),
  // o mesmo aviso no balanço quando mostra o Senado (quadro da casa, lista, ficha, ordem por equipe e estados), e não na Câmara
  ...[["aviso-equipe-balanco-ordem", "/balanco?casa=s&ordem=e", true], ["aviso-equipe-balanco-estados", "/balanco?casa=s&vista=estados", true], ["aviso-equipe-balanco-ficha", "/balanco?pessoa=sen-5979", true],
    ["aviso-equipe-balanco-camara", "/balanco?casa=d&ordem=e", false]].map(([nome, url, avisa]) => ({ nome, url, acao: true, depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const n = (((document.querySelector("#balanco") || document.querySelector("main")).innerText || "").match(/Estamos revendo a estimativa da equipe dos senadores/g) || []).length;
      // o arquivo para baixar leva os senadores em qualquer visão: o aviso fica ao lado dele
      return ${avisa} ? (n >= 3 ? [] : ["o aviso devia estar no quadro da casa, junto da tabela e do download: " + n]) : n !== 1 ? ["na Câmara, o aviso só ao lado do arquivo para baixar: " + n] : []; })()` })),
  // ao lado de cada arquivo para baixar que leva a equipe dos senadores
  ...[["aviso-equipe-baixar-pessoa", ENDERECOS["sen-5979"] ? `/${ENDERECOS["sen-5979"]}` : null, "#baixar"], ["aviso-equipe-baixar-dados", "/dados-abertos", "#dados-abertos"],
    ["aviso-equipe-baixar-ranking", "/", "#ranking"]].map(([nome, url, onde]) => ({ nome, url, acao: true, depois: `(async () => {
      const esp = (ms) => new Promise((r) => setTimeout(r, ms));
      await esp(1500);
      if ("${onde}" === "#ranking") {
        [...document.querySelectorAll("#ranking .grupo-pilulas button")].find((b) => b.textContent === "Senadores").click(); await esp(800);
        const m = document.querySelector("#ranking select#metrica"); if (!m) return ["sem o seletor da métrica"]; m.value = "equipe"; m.dispatchEvent(new Event("change")); await esp(800);
      }
      const q = document.querySelector("${onde}"), b = q && [...q.querySelectorAll("a[download], button")].find((x) => x.matches("a[download]") || /CSV/.test(x.textContent));
      if (!b) return ["sem o download"];
      const antes = [...q.querySelectorAll("p.aviso")].filter((p) => /Estamos revendo a estimativa da equipe dos senadores/.test(p.textContent) && p.compareDocumentPosition(b) & 4);
      return antes.some((p) => b.getBoundingClientRect().top - p.getBoundingClientRect().bottom < 900) ? [] : ["falta o aviso junto do download"]; })()` })),
  ...[
    ["verba-fora-da-lista", RS_VN, "2025", simularCampo(RS_VN, "assembleias.json", (p) => {
      p.vn = [202501, 202502, 202503, 202504, 202505, 202506, 202507, 202508, 202509, 202510, 202511, 202512];
      Object.assign(p.per["2025"], { mc: 0, c: 0 });
    }, (m) => m < 202601), [[".resumo-partes", /não publicados/], ["#mes-a-mes", /não publicados”, e não R\$ 0/]], [["#contracheque .resumo-partes", /R\$ 0/]], [/: não publicados na fonte que lemos/]],
    ["verba-a-espera-da-casa", ESPERA, "2026", (() => { const ve = simularEspera([202603]); return (c) => { const t = ve(c);
      if (!t || c.startsWith("/dados/pessoa/")) return t; const d = JSON.parse(t); d.meta.estados.SE.verba_completo = 202602; return JSON.stringify(d); }; })(),
      [["#mes-a-mes", /Em mar\/2026, a fonte ainda não tem a verba de boa parte dos deputados; o mês fica fora da média até sair\./]], [["#mes-a-mes", /mas ainda não a de/]], []],
    ["verba-sem-mes-do-meio", CUIABA, "2026", simularCampo(CUIABA, "camaras.json", (p, meta) => { meta.cidades["5103403"].verba_sem = [202603]; }, (m) => m === 202603),
      [["#mes-a-mes", /A fonte que lemos da Câmara Municipal de Cuiabá não tem a verba de mar\/2026/]], [["#mes-a-mes", /não publicou a verba de mar/]], []],
    ["bolso-ate", RIO, "2026", simularCampo(RIO, "camaras.json", (p, meta) => Object.assign(meta.cidades["3304557"], { ganha_ate: 202608, ganha_falta: "o vale-alimentação" })),
      [["#mes-a-mes", /A média por mês do que vai para o bolso vai até ago\/2026\. Os meses seguintes estão sem o vale-alimentação e ficam fora dessa média\./]], [], []],
    ["parte-do-mandato-media-lida", RECIFE, "leg", simularCampo(RECIFE, "camaras.json", (p) => { p.per.leg.mc = 12; }),
      [[".resumo-partes", /só parte do período/], ["", /O custo total usa a média dos meses lidos, R\$ [\d.]+ por mês\./]], [], [/só parte do período/]],
  ].map(([nome, id, k, simular, tem, semTem, zapTem]) => ({ nome, acao: true, url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=${k}` : null, simular, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      await esp(1500);
      const de = (sel) => limpo([...document.querySelectorAll(sel ? (sel.startsWith("#contracheque") ? sel : "#contracheque " + sel + ", " + sel) : "main, #contracheque")].map((e) => e.textContent).join(" "));
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join("\\n");
      for (const [sel, re] of [${tem.map(([a, b]) => `[${JSON.stringify(a)}, ${b}]`)}]) if (!re.test(de(sel))) f.push((sel || "a página") + " devia ter " + re + ": " + de(sel).slice(0, 400));
      for (const [sel, re] of [${semTem.map(([a, b]) => `[${JSON.stringify(a)}, ${b}]`)}]) if (re.test(de(sel))) f.push((sel || "a página") + " não devia ter " + re);
      for (const re of [${zapTem.map(String)}]) if (!re.test(zap)) f.push("o texto de compartilhar devia ter " + re + ": " + zap);
      return f; })()` })),
  // "Ganha mais que X% dos brasileiros que trabalham": um caso que a perde e um que a mantém em cada grupo, na página e no texto de compartilhar (o critério
  // sobre todas as pessoas está em comparacao.mjs)
  ...[
    ["comparacao-tse-sem", "jud-tse-cristiano-zanin", "2025", false], ["comparacao-stf-com", "jud-stf-cristiano-zanin", "2025", true],
    ["comparacao-cnj-sem", "jud-cnj-daniela-pereira-madeira", "2025", false], ["comparacao-cnj-com", "jud-cnj-rodrigo-badaro-almeida-de-castro", "2025", true],
    ["comparacao-secretario-sem", "pre-3205309-regis-mattos-teixeira", "2025", false], ["comparacao-secretario-vinculo-com", "pre-2927408-giovanna-guiotti-testa-victer", "2025", true], ["comparacao-secretario-com", "pre-2304400-adolfo-cesar-silveira-viana", "2026", true],
    ["comparacao-secretario-jeton-sem", "pre-2408102-yraguacy-araujo-almeida-de-souza", "2025", false],
  ].map(([nome, id, k, tem]) => ({ nome, acao: true, url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=${k}` : null, depois: `(async () => {
      const f = []; await new Promise((r) => setTimeout(r, 1500));
      const cartao = (document.querySelector("#contracheque") || document.body).textContent;
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => decodeURIComponent(a.href.split("text=")[1])).join("\\n");
      if (!/salários?\\s+mínimos?/.test(zap)) f.push("o texto de compartilhar perdeu os salários mínimos: " + zap.slice(0, 300));
      if (/brasileiros que trabalham/.test(cartao) !== ${tem}) f.push("o cartão ${tem ? "perdeu a" : "não devia ter a"} comparação");
      if (/brasileiros que trabalham/.test(zap) !== ${tem}) f.push("o texto de compartilhar ${tem ? "perdeu a" : "não devia ter a"} comparação");
      return f; })()` })),
  ...[
    ["parcial-deputado", "dep-220715", "2026", simularParcial("dep-220715"),
      [["#contracheque", /média até ago\/2026/], ["#mes-a-mes", /\(parcial\)/], ["#mes-a-mes", /A média da cota vai até agosto de 2026: a Câmara aceita notas por 90 dias, e os meses seguintes ainda estão incompletos\. Eles entram no total, mas não na média\./]], [["#contracheque", /em fechamento/], ["#mes-a-mes", /3 últimos meses/]], [/média até ago\/2026/]],
    // período fechado: nada sobre meses que ainda recebem notas
    ["parcial-deputado-ano-fechado", "dep-220715", "2025", simularParcial("dep-220715"),
      [["#mes-a-mes", /Custo mês a mês/]], [["#mes-a-mes", /últimos meses|ainda podem receber|incompletos|\(parcial\)/]], []],
    ["parcial-assumiu-em-dezembro", "dep-220715", "2026", simularParcial("dep-220715", soUmMes(202612), tUmMes(202612)),
      [["#contracheque", /em fechamento/]], [["#contracheque .resumo-partes", /R\$ 0(?![,.\d])/], ["#contracheque .resumo-valor", /R\$/]], [/em fechamento/]],
    ["parcial-saiu-em-setembro", "dep-220715", "2026", simularParcial("dep-220715", () => {}, (t) => t.filter((x) => x[0] <= 202609)),
      [["#mes-a-mes", /\(parcial\)/]], [["#contracheque", /em fechamento/]], []],
    ["parcial-senador-licenciado", "sen-6336", "2026", simularParcial("sen-6336", (per) => Object.assign(per["2026"], { mg: 0, mc: 0, mgf: 0, mcf: 0, g: 0, c: 0 }), (t) => t.map((x) => [x[0], 0, 0, ...x.slice(3)])),
      [["#contracheque .resumo-partes", /—/]], [["#contracheque .resumo-partes", /em fechamento/]], []],
    // único pagamento do período: a parcela do 13º de dezembro
    ["parcial-so-dezembro", "sen-5016", "2026", simularParcial("sen-5016", (per) => { for (const k of ["2026", "leg"]) Object.assign(per[k], { mg: 1, mgf: 1, gfv: per[k].g }); }),
      [["#contracheque", /Sem média do que vai para o bolso em 2026: o único pagamento é o de dezembro de 2026, a parcela do 13º, que ainda está em fechamento\./]],
      [["#contracheque .resumo-partes", /R\$ 0\s*para o bolso/]], []],
    // no cargo somado, os meses no ministério não são cortados
    ["parcial-ministerio-sem-corte", "jun-3035730", "2026", simularParcial("jun-3035730"),
      [["#mes-a-mes", /set\/2026/]], [["#mes-a-mes", /\(parcial\)/]], []],
    ["parcial-dois-cargos", "jun-1317896", "2026", simularParcial("jun-1317896"),
      [["#mes-a-mes", /A média dos gastos vai até agosto de 2026: os meses seguintes ainda recebem notas/]], [["#contracheque .conta__resumo", /em fechamento/]], []],
    ["parcial-virada-do-ano", "dep-220715", "2027", simularParcial("dep-220715", soUmMes(202701), (t) => [...t, ...tUmMes(202701)()]),
      [["#contracheque .resumo-valor", /em fechamento/]], [["#contracheque", /R\$ 0(?![,.\d])/]], [/Custo total: \*em fechamento\*/]],
  ].map(([nome, id, k, simular, tem, semTem, zapTem]) => ({ nome, acao: true, semSalarioMinimo: ["parcial-assumiu-em-dezembro", "parcial-so-dezembro", "parcial-virada-do-ano"].includes(nome), url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=${k}` : null, simular, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      await esp(1500);
      const de = (sel) => limpo([...document.querySelectorAll(sel)].map((e) => e.textContent).join(" "));
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join("\\n");
      for (const [sel, re] of [${tem.map(([a, b]) => `[${JSON.stringify(a)}, ${b}]`)}]) if (!re.test(de(sel))) f.push(sel + " devia ter " + re + ": " + de(sel).slice(0, 400));
      for (const [sel, re] of [${semTem.map(([a, b]) => `[${JSON.stringify(a)}, ${b}]`)}]) if (re.test(de(sel))) f.push(sel + " não devia ter " + re + ": " + de(sel).slice(Math.max(0, de(sel).search(re) - 250), de(sel).search(re) + 100));
      for (const re of [${zapTem.map(String)}]) if (!re.test(zap)) f.push("o texto de compartilhar devia ter " + re + ": " + zap);
      return f; })()` })),
  // sem o dado dos gastos, nunca R$ 0: na página, no texto de compartilhar (nenhum mês de gasto; Assembleia sem os gastos lidos)
  ...[["gastos-sem-mes", "ver-2507507-150001924061", "2026"], ["gastos-nao-lidos-texto", "est-27-20001653517", "2025"]].map(([nome, id, k]) => ({ nome, acao: true, url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=${k}` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      await esp(1500);
      const pagina = limpo(document.querySelector("#contracheque").textContent + [...document.querySelectorAll("#mes-a-mes tbody tr")].map((tr) => tr.textContent).join(" "));
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join("\\n");
      for (const [onde, t] of [["página", pagina], ["texto de compartilhar", zap]]) { const m = /R\\$ 0(?![,.\\d]).{0,30}/.exec(t); if (m) f.push(onde + " escreve R$ 0: " + m[0]); }
      if (!zap) f.push("sem o texto de compartilhar");
      return f; })()` })),
  // o R$ 0 que é dado publicado continua R$ 0 (deputado e senador em exercício sem nota na cota), e onde falta o dado há um só dizer, na página e no texto de compartilhar
  ...[["gastos-zero-senador", "sen-5895", "2025", [/R\$ 0/], [/—/], [/\*?Custo total: /]],
    ["gastos-zero-deputado", "dep-220715", "2023", [/R\$ 0/], [/—/], [/Custo total: /]],
    ["gastos-camara-sem-verba", "ver-3205309-80002273761", "2025", [/não há/], [/—/], [/Custo total: /]],
    ["gastos-todos-por-sair", "ver-2507507-150001924061", "2026", [/ainda não publicados/], [/—/], [/Recebe: /, /ainda não publicados/]],
    ["gastos-estorno", "dep-154178", "2024", [], [/—/], [/Custo total: /]],
    ["gastos-parte-do-mandato", "ver-2611606-145", "leg", [/só parte do período/], [/não publicados|em parte/], [/só parte do período/]]]
    .map(([nome, id, k, topo, semTopo, zapTem]) => ({ nome, acao: true, url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=${k}` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), limpo = (s) => s.replace(/\\u00a0/g, " ");
      await esp(1500);
      const partes = limpo((document.querySelector("#contracheque .resumo-partes") || {}).textContent || "");
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join("\\n");
      if (!partes) f.push("sem a divisão do topo");
      for (const re of [${topo.map(String)}]) if (!re.test(partes)) f.push("o topo devia ter " + re + ": " + partes);
      for (const re of [${semTopo.map(String)}]) if (re.test(partes)) f.push("o topo não devia ter " + re + ": " + partes);
      for (const re of [${zapTem.map(String)}]) if (!re.test(zap)) f.push("o texto de compartilhar devia ter " + re + ": " + zap);
      return f; })()` })),
  comparar("comparar-prefeito-governador", IDS_COMP.prefeito, "Tarcísio de Freitas", { gastos: null, custo: "compara", nota: /O custo por mês dos dois só tem o que vai para o bolso/ }),
  { nome: "comparar-sao-luis-com-sp", acao: true, url: primeiro("ver-2111300-"), depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const campo = document.querySelector("#busca-comparar"); if (!campo) return ["sem o campo Comparar"];
      campo.focus(); await esp(2500); campo.value = ${JSON.stringify(NOME_VER_SP)}; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(500);
      const b = document.querySelector("#comparar .sugestoes button"); if (!b) return ["a busca do Comparar não achou " + ${JSON.stringify(NOME_VER_SP)}];
      b.click(); await esp(800);
      const linhas = [...document.querySelectorAll("#comparar .comp-tabela tbody tr")].map((tr) => [...tr.cells].map((c) => c.textContent));
      const de = (n) => linhas.find((l) => l[0] === n);
      const g = de("Gastos do mandato ou do cargo"), c = de("Custo por mês"), bolso = de("Vai para o bolso");
      if (!g || g[1] !== "não publicados" || g[3] !== "não se compara") f.push("a linha dos gastos devia dizer não publicados e não se compara: " + JSON.stringify(g));
      if (!c || c[3] !== "não se compara") f.push("o custo por mês não devia ter diferença: " + JSON.stringify(c));
      if (!bolso || /não se compara|não publicados/.test(bolso.join(" "))) f.push("o que vai para o bolso se compara: " + JSON.stringify(bolso));
      if (!/não foram lidos/.test(document.querySelector("#comparar").innerText)) f.push("sem a nota do Comparar");
      return f; })()` },
  // pagamento único de vereador (08/10/2026): fora da média por mês, com a nota e o link; Vitória (notícia) e Cuiabá (lei)
  { nome: "vereador-vitoria-pagamento-unico", acao: true, url: ENDERECOS["ver-3205309-80002283949"] ? `/${ENDERECOS["ver-3205309-80002283949"]}` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), t = (document.querySelector("#contracheque") || {}).innerText || "";
      const valor = ((document.querySelector("#contracheque .resumo-valor") || {}).textContent || "").replace(/\\D/g, "");
      if (valor !== ${JSON.stringify(String(custoSemUnico("ver-3205309-80002283949", "2025")))}) f.push("o custo por mês devia ser " + ${JSON.stringify(String(custoSemUnico("ver-3205309-80002283949", "2025")))} + " (sem o pagamento único) e é " + valor);
      if (!/Fora desta média: pagamento único de R\\$\\s215\\.190, pago de uma vez em dez\\/2025/.test(t)) f.push("o topo não tem a nota do pagamento único");
      if (!/PAGO DE UMA VEZ, FORA DA MÉDIA POR MÊS\\s+Pagamento único\\s+R\\$\\s215\\.190/i.test(t)) f.push("sem o bloco Pago de uma vez com o pagamento único");
      const a = [...document.querySelectorAll("#contracheque .unico a")].find((x) => /folhavitoria/.test(x.href));
      if (!a || !/^Ver a notícia \\(Folha Vitória\\)/.test(a.textContent)) f.push("o link do jornal devia dizer notícia e o veículo: " + (a && a.textContent));
      const linhas = [...document.querySelectorAll("#mes-a-mes tbody tr")].map((tr) => [...tr.cells].map((c) => c.textContent));
      const dez = linhas.find((l) => l[0] === "dez/2025"); if (!dez || !/\\*$/.test(dez[1])) f.push("dez/2025 devia ter a marca do pagamento único no bolso: " + JSON.stringify(dez));
      if (!/dez\\/2025 inclui R\\$\\s215\\.190 de pagamento único/.test(document.querySelector("#mes-a-mes").textContent)) f.push("sem a nota do mês a mês");
      const guardados = []; URL.createObjectURL = (bl) => { guardados.push(bl); return "blob:teste"; };
      HTMLAnchorElement.prototype.click = function () { if (this.hasAttribute("download")) this.dataset.baixou = "1"; };
      const bt = [...document.querySelectorAll("#baixar button")].find((x) => /Mês a mês/.test(x.textContent)); if (bt) { bt.click(); await esp(200); }
      const csv = guardados.length ? await guardados[0].text() : "";
      if (!/,2025-12,253054\\.\\d\\d,/.test(csv)) f.push("o CSV devia trazer dez/2025 como a fonte (R$ 253.054): " + (csv.split("\\n").find((l) => /2025-12/.test(l)) || "sem a linha"));
      return f; })()` },
  { nome: "vereador-cuiaba-pagamento-unico", url: ENDERECOS["ver-5103403-110002008432"] ? `/${ENDERECOS["ver-5103403-110002008432"]}?periodo=2026` : null, depois: `(() => {
      const f = [], t = (document.querySelector("#contracheque") || {}).innerText || "";
      if (!/Fora desta média: pagamento único de R\\$\\s46\\.946, pago de uma vez em jan\\/2026/.test(t)) f.push("o topo não tem a nota do pagamento único");
      const a = [...document.querySelectorAll("#contracheque .unico a")][0]; if (!a || !/^Ver a lei/.test(a.textContent)) f.push("o link da lei devia dizer Ver a lei: " + (a && a.textContent));
      if (/inclui auxílio-moradia/.test(t)) f.push("o rótulo dos auxílios do vereador ainda fala de auxílio-moradia");
      const valor = ((document.querySelector("#contracheque .resumo-valor") || {}).textContent || "").replace(/\\D/g, "");
      if (valor !== ${JSON.stringify(String(custoSemUnico("ver-5103403-110002008432", "2026")))}) f.push("o custo por mês devia ser " + ${JSON.stringify(String(custoSemUnico("ver-5103403-110002008432", "2026")))} + " e é " + valor);
      return f; })()` },
  // STM (08/10/2026): jan, mar, abr e set/2026 pela consulta oficial (o link do mês é o da consulta), o resto pelo DadosJusBr; a lista do órgão e a imagem dizem as duas fontes
  { nome: "judiciario-stm-meses-oficiais", url: "/judiciario", pagina: [new RegExp(`Superior Tribunal Militar \\(STM\\)\\s+\\d+ no cargo · dados até ${STM_ULT_TXT} · fonte: cópia da folha oficial no DadosJusBr e, em ${STM_OFICIAIS.length} meses, a consulta oficial`)] },
  { nome: "ministro-stm-meses-oficiais", acao: true, url: MIN_STM ? `/${ENDERECOS[MIN_STM]}?periodo=2026` : null, depois: `(() => {
      const f = [], t = document.querySelector("#meses-jud");
      if (!t) return ["sem o contracheque de cada mês"];
      const itens = [...t.querySelectorAll("details")].map((d) => [(d.querySelector("summary") || {}).textContent || "", d.textContent]);
      const de = (m) => itens.find(([s]) => s.startsWith(m));
      for (const m of ${JSON.stringify(STM_OFICIAIS.map((x) => `${["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"][(x % 100) - 1]}/${Math.floor(x / 100)}`))}) { const i = de(m);
        if (!i) f.push("sem o mês " + m); else if (!new RegExp("consulta oficial do tribunal; escolha " + m).test(i[1])) f.push(m + ": o link devia ser da consulta oficial");
        else if (!/R\\$\\s?[1-9]/.test(i[1])) f.push(m + ": sem valor"); }
      const ago = de("ago/2026"); if (ago && !/o arquivo de ago\\/2026/.test(ago[1])) f.push("ago/2026 devia ter o arquivo do DadosJusBr");
      if (/Sem dados na fonte/.test(document.querySelector("#app").innerText)) f.push("ainda diz que faltam meses na fonte");
      if (!/via DadosJusBr e consulta oficial/.test(document.querySelector("#app").innerText)) f.push("a imagem e o texto não dizem as duas fontes");
      return f; })()` },
  // São Luís: a página de cada vereador no site da Câmara, o partido de hoje e a nota da VIEP (sem o texto antigo de que o robô não lê o site da Câmara)
  { nome: "vereador-sao-luis-pagina-da-camara", url: VER_SLZ ? `/${ENDERECOS[VER_SLZ.id]}` : null, depois: `(() => {
      const f = [], t = (document.querySelector("#contracheque") || {}).innerText || "", a = document.querySelector("#contracheque .conta__oficial");
      if (!a || a.href !== ${JSON.stringify(VER_SLZ ? VER_SLZ.o : "")}) f.push("a página oficial devia ser a do site da Câmara: " + (a && a.href));
      if (!new RegExp(${JSON.stringify(VER_SLZ ? `Vereador · ${VER_SLZ.pt}` : "")}).test(t)) f.push("o partido devia ser ${VER_SLZ ? VER_SLZ.pt : ""}");
      if (!/VIEP\\) fica de fora/.test(t)) f.push("sem a nota da VIEP");
      if (/O robô ainda não lê/.test(t)) f.push("ainda tem o texto de que o robô não lê o site da Câmara");
      return f; })()` },
  // Rio Branco e Porto Velho (08/10/2026): Rio Branco sem a verba nos dados abertos ("não publicados", como São Luís e Aracaju: ver os testes acima); Porto Velho com a verba pela liquidação do mês
  { nome: "cidade-rio-branco", url: "/cidade/rio-branco-ac", ter: [["#cidade .pessoa-chip", 21]], texto: [/Os 21 vereadores no cargo, um a um/, /só o salário; os gastos do mandato não são publicados na fonte que lemos/, /Equipe de um gabinete/i, /Lei 1\.856\/2011/], sem: [/em média, por vereador/i, /total pago ao cargo/i] },
  { nome: "cidade-porto-velho", url: "/cidade/porto-velho-ro", ter: [["#cidade .pessoa-chip", 23]], texto: [/Os 23 vereadores no cargo, um a um/, /Verba do gabinete usada/i, /Equipe de um gabinete/i, /em jan\/2026 a folha traz só as férias/i], sem: [/em média, por vereador/i, /total pago ao cargo/i] },
  { nome: "vereador-porto-velho-verba-liquidacao", acao: true, url: ENDERECOS["ver-1100205-220001983467"] ? `/${ENDERECOS["ver-1100205-220001983467"]}` : null, depois: `(() => {
      const f = [], t = (document.querySelector("#mes-a-mes") || {}).textContent || "";
      if (!/há meses sem liquidação e meses com duas/.test(t)) f.push("o mês a mês não explica que o mês é o da liquidação (meses sem e meses com duas)");
      const linhas = [...document.querySelectorAll("#mes-a-mes tbody tr")].map((tr) => [...tr.cells].map((c) => c.textContent));
      if (!linhas.length || linhas.some((l) => /não publicados/.test(l[2]))) f.push("Porto Velho tem verba: nenhum mês devia dizer não publicados");
      const cota = (document.querySelector("#cota") || {}).textContent || "";
      if (!/Verba indenizatória \\(liquidação do mês\\)/.test(cota)) f.push("a lista de gastos não traz o tipo único da verba");
      return f; })()` },
  // a legenda das fontes congeladas não promete nova tentativa (a verba da Câmara do Recife está parada por decisão, e não tenta de novo)
  { nome: "atualizacao-congelada-sem-promessa", url: "/atualizacao", pagina: [/Congelada:\s*a fonte parou de publicar[\s\S]{0,200}?o motivo e o que vale para aquela fonte estão ao lado/, /Verba congelada: dados até 12\/2025[\s\S]{0,400}?a coleta da verba não tenta de novo/],
    semPagina: [/a coleta tenta de novo a cada três meses\.\s*Atrasada/, /é tentada de novo a cada três meses/] },
  // o mês de cada linha do STM vem do situacao.json (DadosJusBr e consulta oficial), não fixo aqui
  { nome: "atualizacao-stm-set-2026", url: "/atualizacao", pagina: [new RegExp(`Superior Tribunal Militar[\\s\\S]{0,200}?${STM_MES.dj}`), new RegExp(`consulta oficial, meses que faltam no DadosJusBr\\)[\\s\\S]{0,200}?${STM_MES.of}`)] },
  // reserva ligada (simulada): o tribunal no lugar da fonte própria, com o aviso; sem misturar valor por pessoa e por cargo
  { nome: "reserva-fortaleza-pessoa", url: "/cidade/fortaleza-ce", simular: simularReservas(["vereadores/fortaleza", "prefeituras/fortaleza"]),
    pagina: [/dados do tce-ce\./i, /pessoa por pessoa/i, /valor típico de um vereador/i], semPagina: [/total pago ao cargo/i, /em média, por vereador/i] },
  { nome: "reserva-recife-cargo", url: "/cidade/recife-pe", simular: simularReservas(["vereadores/recife"], true),
    pagina: [/dados do tce-pe\./i, /não é o salário de cada pessoa/i, /em média, por vereador/i, /total pago ao cargo/i], semPagina: [/valor típico de um vereador/i], sem: [/ganha mais que/i, /passa do teto/i] },
  { nome: "reserva-vitoria-camara-cargo", url: "/cidade/vitoria-es", simular: simularReservas(["vereadores/vitoria"]),
    pagina: [/dados do tce-es\./i, /não é o salário de cada pessoa/i, /em média, por vereador/i, /total pago ao cargo/i], semPagina: [/Os 21 vereadores no cargo, um a um/] },
  { nome: "reserva-vitoria-prefeitura-cargo", url: "/cidade/vitoria-es", simular: simularReservas(["prefeituras/vitoria"]),
    pagina: [/dados do tce-es\./i, /quanto a prefeitura paga ao prefeito e ao vice/i, /não é o salário de cada pessoa/i], semPagina: [/quanto recebem o prefeito, os secretários/i] },
  { nome: "deputado-atividade", url: ENDERECOS["dep-74856"] ? `/${ENDERECOS["dep-74856"]}` : null,
    atividade: [/teve presença em \d+ dos \d+ dias com sessão deliberativa no plenário em que estava no mandato/i, /ausências justificadas: \d+/i, /homenagens e datas/i, /viraram norma/i, /como contamos|homenagem ou data: projeto cuja ementa/i],
    semAtividade: [/%/, /votações nominais/i, /mais produtiv|menos produtiv/i] },
  { nome: "senador-atividade", url: ENDERECOS["sen-5672"] ? `/${ENDERECOS["sen-5672"]}` : null,
    atividade: [/das \d+ votações nominais no plenário em que estava no mandato: presente em \d+/i, /o senado não publica a presença por sessão/i, /na pec, o senado lista como autores todos os que assinaram/i],
    semAtividade: [/%/, /dias com sessão deliberativa/i, /mais produtiv|menos produtiv/i] },
  { nome: "deputado-13o", url: primeiroCom13("dep-"), contem: [/13º salário \(média por mês\)/i, /R\$ [\d.]+ de 13º pagos .*divididos pelos \d+ meses com pagamento/i, /para somar com o resto do mês/i] },
  { nome: "senador", url: primeiro("sen-") },
  { nome: "ministro", url: primeiro("exe-") },
  { nome: "ministro-deputado", url: primeiro("jun-") },
  { nome: "vereador-capital", url: primeiro("ver-") },
  { nome: "prefeitura", url: primeiro("pre-") },
  { nome: "deputado-estadual", url: primeiro("est-") },
  { nome: "governador", url: primeiro("gov-") },
  { nome: "judiciario-pessoa", url: primeiro("jud-") },
  { nome: "cidade-capital", url: "/cidade/sao-paulo-sp" },
  { nome: "cidade-interior", url: "/cidade/abaiara-ce" },
  { nome: "cidade-pequena", url: "/cidade/acrelandia-ac" },
  // ES, PE e RJ: o Tribunal de Contas só publica o total pago ao cargo (e quantas pessoas): sempre "em média", nunca o salário
  // de alguém, sem "passa do teto" nem "ganha mais que X%"
  // Vitória (08/10/2026): a Câmara vem de camaras.json (vereador por vereador; sem cota parlamentar desde 2023, com o texto da Câmara); o valor por cargo do TCE-ES só entra se a reserva estiver ativa
  { nome: "cidade-es-vitoria", url: "/cidade/vitoria-es", ter: [["#cidade .pessoa-chip", VITORIA_NO_CARGO]], texto: [new RegExp(`Os ${VITORIA_NO_CARGO} vereadores no cargo, um a um`), /não instituiu cota parlamentar/i, /só o salário, a Câmara não tem verba de gabinete/i], sem: [/em média, por vereador/i, /total pago ao cargo/i] },
  { nome: "cidade-es-cariacica", url: "/cidade/cariacica-es", ter: [["#cidade .pessoa-chip--fixo", 15], ["#prefeitura .folha-linha", 2]], texto: [/23 pessoas na lista, sem o valor de cada uma/i, /não publica quanto recebe cada vereador/i], sem: [/em média, por vereador/i, /passa do teto/i, /ganha mais que/i] },
  { nome: "cidade-pe-abreu-e-lima", url: "/cidade/abreu-e-lima-pe", ter: [["#cidade .pessoa-chip--fixo", 10], ["#prefeitura .folha-linha", 2]], texto: [/em média, por vereador/i, /13 pessoas no cargo de vereador/i, /R\$ 26\.000/], sem: [/passa do teto/i, /ganha mais que/i] },
  { nome: "cidade-pe-aguas-belas", url: "/cidade/aguas-belas-pe", ter: [["#cidade .pessoa-chip--fixo", 10]], texto: [/presidente da Câmara/i, /13 pessoas/i], sem: [/passa do teto/i, /ganha mais que/i] },
  { nome: "cidade-rj-laje-do-muriae", url: "/cidade/laje-do-muriae-rj", ter: [["#cidade .pessoa-chip--fixo", 5]], texto: [/12 pessoas como agente político/i, /a fonte não tem os nomes/i], sem: [/em média, por/i, /passa do teto/i, /ganha mais que/i] },
  { nome: "governador-com-viagens", url: ENDERECOS["gov-mg-mateus-simoes"] ? `/${ENDERECOS["gov-mg-mateus-simoes"]}` : null, ter: [["#viagens h2", 1], ["#viagens .estatistica", 2], ["#viagens details table", 1]] },
  // governador em exercício pago pelo tribunal (RJ, e.ot em governadores.json): "recebe pelo Tribunal de Justiça, onde é desembargador", nunca "salário de
  // governador"; só os meses no governo, com a fonte de cada mês, o crédito do DadosJusBr (CC BY 4.0) e as diárias à parte (fora do recebido)
  { nome: "governador-rj-pelo-tribunal", url: ENDERECOS["gov-rj-ricardo-couto"] ? `/${ENDERECOS["gov-rj-ricardo-couto"]}` : null,
    pagina: [/Recebe pelo Tribunal de Justiça, onde é desembargador/, /Não recebe o subsídio de governador: recebe pelo Tribunal de Justiça/, /licença CC BY 4\.0/, /R\$\s[0-9.]+,[0-9]{2} brutos[^.]*antes dos descontos/, /Diárias, à parte/, /Dados do mês \(zip\)/],
    semPagina: [/Nenhum pagamento na folha/, /Sem pagamentos registrados/, /(recebe|ganha|salário d[eo] governador:?)\sR\$/i, /Folha até [a-z]{3}\/20[0-9]{2}: a fonte parou de publicar/],
    ter: [["#contracheque .tj-mes", 1]],
    depois: `(() => { const f = [], num = (t) => Number(t.replace(/[^0-9,]/g, "").replace(",", ".")); const cartoes = [...document.querySelectorAll(".tj-mes")];
      if (!cartoes.length) return ["não achei os cartões do mês"];
      for (const c of cartoes) { const rec = num(c.querySelector(".tj-mes__recebido strong").textContent), soma = [...c.querySelectorAll(".tj-mes__partes dd")].reduce((a, d) => a + num(d.textContent), 0);
        if (Math.abs(rec - soma) > 0.05) f.push(c.querySelector(".tj-mes__mes").textContent + ": o recebido (" + rec + ") não é a soma das partes (" + soma.toFixed(2) + "); as diárias ficam fora"); }
      return f; })()` },
  { nome: "estado-rj-pelo-tribunal", url: "/governador/rj", ter: [["#governador .tj-mes", 1]],
    pagina: [/Recebe pelo Tribunal de Justiça, onde é desembargador/, /o governador em exercício não recebe esse valor/, /licença CC BY 4\.0/, /Folha até mar\/2026: a fonte parou de publicar/], semPagina: [/Ganha mais que/] },
  { nome: "estado-sp-sem-tribunal", url: "/governador/sp", semPagina: [/Recebe pelo Tribunal de Justiça/, /não recebe esse valor/] },
  { nome: "governador-ap-fonte-imprensa", url: "/governador/ap", simular: simularImprensa(IMPRENSA_AP),
    pagina: [/Secretário de Estado: notícia \(Diário do Amapá\); a norma, Lei nº 2\.799\/2022, não foi localizada\./, /Vice-governador: notícia \(jornal\.exemplo\.com\.br\); a norma não foi localizada\./, /Ver\sa\snotícia/, /R\$\s18\.000,00/],
    semPagina: [/a norma, valor informado/, /a norma, Lei nº 2\.799, de 30\/12\/2022/],
    depois: `(() => { const f = [], t = [...document.querySelectorAll("details.tabela")].map((d) => d.textContent).join(" ");
      if (!/notícia \\(Diário do Amapá\\); a norma, Lei nº 2\\.799\\/2022, não foi localizada/.test(t)) f.push("a tabela dos secretários não traz a fonte como notícia");
      const a = [...document.querySelectorAll("a")].filter((x) => /diariodoamapa\\.com\\.br/.test(x.href));
      if (a.length < 2 || a.some((x) => x.target !== "_blank" || !/notícia/.test(x.textContent))) f.push("o link do jornal falta, não abre em outra aba ou não diz que é notícia");
      return f; })()` },
  // link de órgão público, mesmo marcado como imprensa: não vira "notícia"
  { nome: "governador-mt-imprensa-com-link-oficial", url: "/governador/mt",
    simular: simularImprensa((es) => { const e = es.find((x) => x.uf === "MT"); e.vv = [32353.46, 202501, "imprensa", "Lei nº 10.247/2014 fixa o MESMO subsídio para Governador e Vice (+ RGA)", "https://www.al.mt.gov.br/norma-juridica/lei-10247"]; }),
    semPagina: [/notícia \(/, /não foi localizada/],
    depois: `(() => (document.body.textContent.includes("notícia (") ? ["link do governo mostrado como notícia"] : []))()` },
  // o valor do próprio governador, só pela imprensa: o bloco "De onde vem o valor" diz o mesmo
  { nome: "governador-fonte-imprensa-do-governador", url: "/governador/sp",
    simular: simularImprensa((es) => { const e = es.find((x) => x.uf === "SP"); e.v = [e.v[0], e.v[1], "imprensa", "Lei nº 1.234, de 05/03/2020", "https://jornal.exemplo.com.br/lei"]; }),
    pagina: [/De onde vem o valor: Só pela imprensa/, /notícia \(jornal\.exemplo\.com\.br\); a norma, Lei nº 1\.234\/2020, não foi localizada\./, /Ver\sa\snotícia/] },
  // verba por vigência: sem o campo e com mudança só na virada do ano o texto não muda; com mudança em setembro, cada valor com o período
  { nome: "verba-sem-vigencia-vereador", url: VER_SP ? `/${ENDERECOS[VER_SP]}` : null, simular: simularVerba(VERBA_ANOS, null), pagina: VERBA_TEXTO_ANOS, semPagina: [/desde jan\/20/, /por mês de jan a/] },
  { nome: "verba-sem-vigencia-cidade", url: "/cidade/sao-paulo-sp", simular: simularVerba(VERBA_ANOS, null), pagina: [/por mês em 2025 \(mediana\), de até R\$\s34\.706(?! de| e)/], semPagina: [/desde jan\/20/] },
  { nome: "verba-vigencia-na-virada-do-ano", url: VER_SP ? `/${ENDERECOS[VER_SP]}` : null, simular: simularVerba(VERBA_ANOS, [[202501, 34706.25], [202601, 36018.75]]), pagina: VERBA_TEXTO_ANOS, semPagina: [/desde jan\/20/, /por mês de jan a/] },
  { nome: "verba-vigencia-na-virada-do-ano-cidade", url: "/cidade/sao-paulo-sp", simular: simularVerba(VERBA_ANOS, [[202501, 34706.25], [202601, 36018.75]]), pagina: [/por mês em 2025 \(mediana\), de até R\$\s34\.706(?! de| e)/], semPagina: [/desde jan\/20/] },
  { nome: "verba-vigencia-em-setembro", url: VER_SP ? `/${ENDERECOS[VER_SP]}` : null, simular: simularVerba({ 2025: 120, 2026: 120 }, [[202501, 100], [202509, 120]]),
    pagina: [/Cada vereador pode gastar até R\$\s100 por mês de jan a ago\/2025 e R\$\s120 desde set\/2025\./], semPagina: [/R\$\s120 em 2025/, /por mês\. por mês/] },
  { nome: "verba-vigencia-em-setembro-cidade", url: "/cidade/sao-paulo-sp", simular: simularVerba({ 2025: 120, 2026: 120 }, [[202501, 100], [202509, 120]]),
    pagina: [/por mês em 2025 \(mediana\), de até R\$\s100 de jan a ago\/2025 e R\$\s120 desde set\/2025/] },
  { nome: "verba-vigencia-tres-valores", url: VER_SP ? `/${ENDERECOS[VER_SP]}` : null, simular: simularVerba({ 2025: 120, 2026: 130 }, [[202501, 100], [202509, 120], [202601, 130]]),
    pagina: [/Cada vereador pode gastar até R\$\s100 por mês de jan a ago\/2025, R\$\s120 de set a dez\/2025 e R\$\s130 desde jan\/2026\./] },
  // mudança em 2026 (e não em 2025): o texto de 2025 na página da cidade não leva o período
  { nome: "verba-vigencia-so-em-2026-cidade", url: "/cidade/sao-paulo-sp", simular: simularVerba({ 2025: 100, 2026: 120 }, [[202501, 100], [202603, 120]]),
    pagina: [/por mês em 2025 \(mediana\), de até R\$\s100(?! de| e)/], semPagina: [/de jan a/] },
  // viagens de BA, ES e RS (10/11/2026): a fonte identifica a pessoa pelo cargo (BA, RS) e a nota diz o que entra; o governador da BA não tem viagem publicada
  { nome: "governador-ba-viagens-vice", url: ENDERECOS["gov-ba-geraldo-junior"] ? `/${ENDERECOS["gov-ba-geraldo-junior"]}` : null, ter: [["#viagens h2", 1], ["#viagens .estatistica", 2], ["#viagens details table", 1]], pagina: [/Painel de Diárias/, /identifica a pessoa pelo cargo/, /O painel não publica passagens/] },
  { nome: "governador-ba-sem-viagem", url: ENDERECOS["gov-ba-jeronimo-rodrigues"] ? `/${ENDERECOS["gov-ba-jeronimo-rodrigues"]}` : null, ter: [["#viagens h2", 1]], pagina: [/A fonte não mostra viagem de Jerônimo Rodrigues/] },
  { nome: "governador-es-viagens", url: ENDERECOS["gov-es-ricardo-ferraco"] ? `/${ENDERECOS["gov-es-ricardo-ferraco"]}` : null, ter: [["#viagens h2", 1], ["#viagens .estatistica", 2]], pagina: [/dados abertos do Espírito Santo/, /As passagens não são publicadas por pessoa/] },
  { nome: "governador-rs-viagens", url: ENDERECOS["gov-rs-eduardo-leite"] ? `/${ENDERECOS["gov-rs-eduardo-leite"]}` : null, ter: [["#viagens h2", 1], ["#viagens .estatistica", 3], ["#viagens details table", 1]], pagina: [/seção Viagens do Governador/, /identifica a pessoa pelo cargo/, /Viagens no avião do Estado não têm custo publicado/] },
  { nome: "governador-rs-viagens-vice", url: ENDERECOS["gov-rs-gabriel-souza"] ? `/${ENDERECOS["gov-rs-gabriel-souza"]}` : null, ter: [["#viagens h2", 1], ["#viagens .estatistica", 3]] },
  { nome: "governador-sem-viagens", url: ENDERECOS["gov-sp-tarcisio-de-freitas"] ? `/${ENDERECOS["gov-sp-tarcisio-de-freitas"]}` : null, ter: [["#viagens h2", 1]] },
  { nome: "estado", url: "/governador/sp", ter: [["#governador", 1]] },
  { nome: "estado-assembleia", url: "/governador/go", ter: [["#governador", 1], ["#assembleia", 1]] },
  { nome: "judiciario", url: "/judiciario", ter: [["#judiciario", 1]] },
  { nome: "indice", url: "/indice", ter: [["#indice", 1]] },
  { nome: "dados-abertos", url: "/dados-abertos", ter: [[".copias li", 5], ["#dados-abertos tbody tr", 10], ["#dados-abertos a[href='/dados/balanco.csv']", BAL ? 1 : 0]] },
  // /balanco (09/11/2026): a lista, o quadro de cada casa, as ressalvas e a ordem pela média por mês (com os de poucos meses no fim)
  { nome: "balanco", url: BAL ? "/balanco" : null, ter: [["#balanco tbody tr", 20], ["#balanco .balanco-casa", 1], ["#balanco a[href='/dados/balanco.csv']", 1], ["#balanco .balanco-pontos li", 7]],
    pagina: BAL ? [new RegExp(`mandato 2023–2026, de fev/2023 a ${reEsc(BAL_FMT(BAL_ULTIMO))}`), /Ler as 7 ressalvas/, /Na mediana, um deputado federal recebeu e usou R\$\s[0-9.]+ por mês/, /está prevista uma atualização em fev\/2027, com o fim do mandato dos deputados/, /Como ler este balanço/, /o site não compara os totais das duas casas/,
      new RegExp(`equipe até ${reEsc(BAL_FMT(BAL.meta.faixas.d.e[1]))}`), /Os senadores eleitos em 2022 têm mandato até 2031/, /Sem agregados por partido/] : [],
    semPagina: [/termina em 31\/1\/2027/, /Tudo com dados abertos oficiais/, /em fev\/2027 há uma atualização/, /não há ato da Mesa/, /versão final/, /o link da fonte de cada número/, /vai para o bolso/i, /campe[ãa]o/i, /gastou demais/i, /gasta demais/i, /mais gastou/i] },
  { nome: "balanco-ordem-pela-media", acao: true, url: BAL ? "/balanco" : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const esperado = ${JSON.stringify(BAL_PRIMEIRO ? BAL_PRIMEIRO.n : "")}, errado = ${JSON.stringify(BAL_PRIMEIRO_TOTAL ? BAL_PRIMEIRO_TOTAL.n : "")};
      if (esperado === errado) f.push("teste inválido: o primeiro pela média e pelo total são o mesmo");
      const linhas = () => [...document.querySelectorAll("#balanco .tabela-balanco tbody tr")];
      if (document.querySelector("#bal-ordem").value !== "n" || linhas()[0].querySelector(".balanco-nome strong").textContent !== ${JSON.stringify(BAL_PRIMEIRO_NOME)}) f.push("a Câmara devia abrir em ordem de nome (a média favorece quem entrou tarde): " + linhas()[0].querySelector(".balanco-nome strong").textContent);
      const sel = document.querySelector("#bal-ordem"); sel.value = "m"; sel.dispatchEvent(new Event("change", { bubbles: true })); await esp(300);
      if (!document.querySelector("#bal-nota-calendario")) f.push("a ordem por média devia trazer a nota do calendário acima da lista");
      if (!linhas()[0] || linhas()[0].querySelector(".balanco-nome strong").textContent !== esperado) f.push("o primeiro da lista devia ser " + esperado + " (maior média por mês), e não " + errado + " (maior total): " + (linhas()[0] && linhas()[0].querySelector(".balanco-nome strong").textContent));
      for (let i = 0; i < 20 && [...document.querySelectorAll("#balanco button")].some((b) => /^Mostrar mais/.test(b.textContent)); i++) { [...document.querySelectorAll("#balanco button")].find((b) => /^Mostrar mais/.test(b.textContent)).click(); await esp(60); }
      const poucos = linhas().map((tr) => /menos de 3 meses/.test(tr.querySelector(".balanco-selos").textContent));
      const ult = poucos.lastIndexOf(false), prim = poucos.indexOf(true);
      if (linhas().length !== ${BAL ? BAL.p.filter((b) => b.k === "d").length : 0}) f.push("a lista da Câmara devia ter ${BAL ? BAL.p.filter((b) => b.k === "d").length : 0} pessoas e tem " + linhas().length);
      if (prim !== -1 && prim < ult) f.push("quem tem menos de 3 meses aparece antes de quem tem 3 meses ou mais (posição " + prim + " e " + ult + ")");
      const nulos = linhas().map((tr) => tr.querySelector(".balanco-total strong").textContent === "—");
      const ultNum = linhas().map((tr, i) => (!nulos[i] && !poucos[i] ? i : -1)).reduce((x, y) => Math.max(x, y), -1);
      if (nulos.indexOf(true) !== -1 && nulos.indexOf(true) < ultNum) f.push("quem está sem média do total (—) aparece antes de quem tem média");
      if (linhas().some((tr) => /NaN|R\$ 0 por mês/.test(tr.innerText))) f.push("a lista tem NaN");
      sel.value = "ep"; sel.dispatchEvent(new Event("change", { bubbles: true })); await esp(300);
      const pcts = [...document.querySelectorAll("#balanco .tabela-balanco tbody tr")].map((tr) => (/([0-9]+,[0-9])% do valor disponível/.exec(tr.textContent.replace(/\u00a0/g, " ")) || [])[1]).filter(Boolean).map((v) => Number(v.replace(",", ".")));
      if (!pcts.length || pcts.some((v) => v > 100) || pcts.slice(0, 5).some((v, i, l) => i && v > l[i - 1])) f.push("a ordem pela % do valor disponível da verba devia vir do maior para o menor e nunca passar de 100%: " + pcts.slice(0, 6).join(","));
      return f; })()` },
  // o Senado à parte: equipe com o selo "estimativa", sem % do limite e sem ordenar pela equipe; o quadro da casa bate com o arquivo
  { nome: "balanco-senado", acao: true, url: BAL ? "/balanco" : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      [...document.querySelectorAll("#balanco .balanco-barra button")].find((b) => /^Senado/.test(b.textContent)).click(); await esp(300);
      const t = document.querySelector("#balanco").innerText.replace(/\\s+/g, " "), linhas = document.querySelectorAll("#balanco .tabela-balanco tbody tr");
      if (linhas.length < 20) f.push("a lista do Senado devia ter pelo menos 20 linhas: " + linhas.length);
      if (document.querySelector("#bal-ordem").value !== "n" || location.search !== "?casa=s") f.push("o Senado devia abrir em ordem de nome (o total inclui a equipe estimada): " + document.querySelector("#bal-ordem").value + " " + location.search);
      if (linhas[0] && linhas[0].querySelector(".balanco-nome strong").textContent !== ${JSON.stringify(BAL ? BAL.p.filter((b) => b.k === "s").map((b) => b.n).sort((a, b) => a.localeCompare(b, "pt-BR"))[0] : "")}) f.push("o primeiro senador devia ser o primeiro do alfabeto: " + linhas[0].querySelector(".balanco-nome strong").textContent);
      if (![...document.querySelectorAll("#balanco thead th")].some((th) => /Equipe/.test(th.textContent) && th.querySelector(".etiqueta--estimativa"))) f.push("a coluna da equipe do Senado não tem o selo estimativa");
      const ordens = [...document.querySelectorAll("#bal-ordem option")].map((o) => o.value);
      if (ordens.includes("e") || ordens.includes("p")) f.push("o Senado não devia ordenar pela equipe nem pela % do limite: " + ordens.join(","));
      if (/% do limite/.test([...linhas].map((tr) => tr.innerText).join(" "))) f.push("linha do Senado com % do limite");
      if (!/não publica a tabela de limites por estado/.test(t)) f.push("falta a nota de que o Senado não tem % do limite");
      if (!/estimativa pela lotação atual dos servidores/.test(t)) f.push("falta a nota da equipe estimada");
      for (const v of ${JSON.stringify(BAL ? [BAL.casa.s.r.md, BAL.casa.s.c.md, BAL.casa.s.o.md, BAL.casa.s.e.md].map((v) => Math.round(v).toLocaleString("pt-BR")) : [])}) if (!t.includes("R$ " + v)) f.push("o quadro do Senado não tem R$ " + v);
      if (/Câmara dos Deputados: [0-9]+ deputados/.test(t)) f.push("o quadro da Câmara apareceu na visão do Senado");
      return f; })()` },
  { nome: "balanco-estados", acao: true, url: BAL ? "/balanco" : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), bt = (t) => [...document.querySelectorAll("#balanco button")].find((b) => b.textContent.startsWith(t));
      bt("Por estado").click(); await esp(300);
      const linhas = () => [...document.querySelectorAll("#balanco .tabela-balanco--estados tbody tr")];
      if (linhas().length !== 28) f.push("a visão por estado devia ter 28 linhas (a casa e os 27 estados): " + linhas().length);
      const sp = linhas().find((tr) => /São Paulo \\(SP\\)/.test(tr.innerText));
      const num = (v) => "R$ " + Math.round(v).toLocaleString("pt-BR");
      if (!sp || !sp.innerText.includes(num(${BAL ? BAL.uf.d.SP.t.md : 0}))) f.push("SP: a mediana do total por mês devia ser " + num(${BAL ? BAL.uf.d.SP.t.md : 0}));
      if (!sp || !/${BAL ? String(BAL.uf.d.SP.c.pmd.toFixed(1)).replace(".", ",") : ""}% do limite \\(mediana\\)/.test(sp.textContent)) f.push("SP: falta a % do limite (mediana)");
      bt("Soma no período").click(); await esp(300);
      const sp2 = linhas().find((tr) => /São Paulo \\(SP\\)/.test(tr.innerText));
      if (!sp2 || !sp2.innerText.includes(num(${BAL ? BAL.uf.d.SP.t.s : 0}))) f.push("SP: a soma do total devia ser " + num(${BAL ? BAL.uf.d.SP.t.s : 0}));
      if (!/vista=estados/.test(location.search) || !/modo=soma/.test(location.search)) f.push("o endereço não guardou a visão e o modo: " + location.search);
      if (/artido|PT\\b|PL\\b/.test(document.querySelector("#balanco .tabela-balanco--estados").innerText)) f.push("a visão por estado não pode trazer partido");
      [...sp2.querySelectorAll(".balanco-acoes button")].find((b) => /^Ver as pessoas/.test(b.textContent)).click(); await esp(400);
      if (!/uf=SP/.test(location.search) || document.querySelector("#balanco .tabela-balanco--estados")) f.push("'Ver as pessoas' devia filtrar por SP e voltar para a lista: " + location.search);
      const quem = [...document.querySelectorAll("#balanco .tabela-balanco tbody tr .balanco-nome small")].filter((s) => /· /.test(s.textContent) && !/ · SP · /.test(s.textContent));
      if (quem.length) f.push("a lista de SP trouxe gente de outro estado: " + quem[0].textContent);
      return f; })()` },
  // uma pessoa (o endereço que o perfil e a imagem de compartilhar usam): uma linha, com a ajuda de custo à parte, e a janela de compartilhar
  { nome: "balanco-pessoa", acao: true, url: BAL_PESSOA ? `/balanco?pessoa=${BAL_PESSOA.id}` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const num = (v) => "R$ " + Math.round(v).toLocaleString("pt-BR");
      const linhas = document.querySelectorAll("#balanco .tabela-balanco tbody tr");
      if (linhas.length !== 1) return ["devia mostrar só uma pessoa: " + linhas.length];
      const tx = linhas[0].innerText.replace(/\\s+/g, " ");
      for (const v of ${JSON.stringify(BAL_PESSOA ? [`R$ ${BAL_PESSOA.r.m}`, `R$ ${BAL_PESSOA.t.m}`] : [])}) { const n = num(Number(v.slice(3))); if (!tx.includes(n)) f.push("a linha não tem " + n); }
      if (!tx.includes("inclui " + num(${BAL_PESSOA ? BAL_PESSOA.u : 0}) + " de ajuda de custo, fora da média")) f.push("falta a ajuda de custo à parte");
      if (!/${BAL_PESSOA ? String(BAL_PESSOA.c.p.toFixed(1)).replace(".", ",") : ""}% do limite/.test(tx)) f.push("falta a % do limite");
      [...linhas[0].querySelectorAll(".link-botao")].find((b) => /^Compartilhar/.test(b.textContent)).click(); await esp(3500);
      const j = document.querySelector("dialog.janela-img[open]"); if (!j) return f.concat(["a janela de compartilhar não abriu"]);
      if (!j.querySelector("img.compartilhar-img__previa[src^='blob:']")) f.push("a imagem do balanço não foi gerada");
      const zap = decodeURIComponent(j.querySelector("a.botao--zap").href.split("text=")[1] || "");
      if (!zap.includes(${JSON.stringify(BAL_PESSOA ? BAL_PESSOA.n : "")}) || !/Veja o balanço completo: .*\\/balanco\\?pessoa=/.test(zap)) f.push("o texto do WhatsApp está sem o nome ou sem o link: " + zap.slice(0, 120));
      if (!zap.includes(num(${BAL_PESSOA ? BAL_PESSOA.t.m : 0}) + " por mês")) f.push("o texto do WhatsApp não tem o total por mês");
      return f; })()` },
  // % do limite da cota: sem meta.acima_100 não há a ordem pela %, nem o número dos que passam de 100%, e o período da conta aparece; um link salvo com
  // a ordem abre na padrão. Com o campo, a ordem volta, com a explicação junto da lista
  ...[["sem", undefined], ["alguns", "alguns"], ["com", 7]].map(([caso, valor]) => ({ nome: `balanco-limite-${caso}-acima`, acao: true, url: BAL ? "/balanco?casa=d&ordem=p" : null,
    simular: (c) => { if (c !== "/dados/balanco.json") return null;
      const d = lerDados("balanco.json"); d.meta.limite_ate = 202512; if (valor === undefined) delete d.meta.acima_100; else d.meta.acima_100 = valor;
      delete d.p.filter((x) => x.k === "d").sort((x, y) => x.n.localeCompare(y.n, "pt-BR"))[0].c.p; return JSON.stringify(d); },
    depois: `(async () => {
      const f = [], tem = ${typeof valor === "number"}, b = document.querySelector("#balanco"), tx = b.textContent.replace(/\u00a0/g, " "), sel = document.querySelector("#bal-ordem");
      const opcoes = [...sel.options].map((o) => o.value);
      if (opcoes.includes("p") !== tem || sel.value !== (tem ? "p" : "n")) f.push("ordem pela % do limite: opções " + opcoes + ", escolhida " + sel.value);
      if (!!document.querySelector("#bal-limite-explica") !== tem) f.push("a explicação junto da lista devia " + (tem ? "" : "não ") + "aparecer");
      if (/alguns deputados/.test(tx)) f.push("o texto do campo não devia aparecer");
      if (/passam de 100%/.test(tx) !== tem) f.push("o número dos que passam de 100% devia " + (tem ? "" : "não ") + "aparecer");
      if (tem && !/7 deputados com/.test(tx)) f.push("o número tem de ser o do arquivo");
      if (!/A % do limite da cota é de fev\\/2023 a dez\\/2025\\./.test(tx) || !/% do limite da cota \\(fev\\/2023 a dez\\/2025\\)/.test(tx)) f.push("falta o período da % do limite");
      const ato = [...b.querySelectorAll(".balanco-pontos a")].find((a) => /atodamesa-43-/.test(a.href));
      if (!ato) f.push("a explicação devia ligar o Ato da Mesa");
      if (!/até quatro trechos aéreos por mês/.test(tx) || !/Ela é do período todo, não de um ano/.test(tx) || /trechos de avião além da cota/.test(tx)) f.push("o texto da explicação não é o atual");
      if (!/pode passar de 100%/.test(tx)) f.push("falta a explicação de por que a % passa de 100%");
      if (!tem && !/sem % do limite: menos de 3 meses no cargo de fev\\/2023 a dez\\/2025/.test(tx)) f.push("o deputado sem % devia dizer o motivo");
      if (!/Quem tem menos de 3 meses no cargo nesse período fica sem a %\\./.test(tx)) f.push("falta a frase de quem fica sem a %");
      return f; })()` })),
  // com meses em fechamento, os meses ditos ao lado do total são os da média, e a página diz isso
  { nome: "parcial-meses-da-media", url: ENDERECOS["dep-220715"] ? `/${ENDERECOS["dep-220715"]}?periodo=2026` : null, simular: simularParcial("dep-220715"),
    pagina: [/\d+ na média dos gastos/, /dividido pelos meses\. Os meses ainda em fechamento ficam fora dos dois\./] },
  ...[202512, null].map((ate) => ({ nome: `deputado-limite-ano-${ate ? "fechado" : "em-curso"}`, url: ENDERECOS["dep-220715"] ? `/${ENDERECOS["dep-220715"]}?periodo=2026` : null,
    simular: simularCampo("dep-220715", "dados.json", (p, meta) => { if (ate) meta.limite_ate = ate; else delete meta.limite_ate; }),
    [ate ? "semPagina" : "pagina"]: [/% do limite de R\$/] })),
  // um deputado sem a % (menos de 3 meses no cargo nos anos fechados) vê o motivo na linha, no texto copiado e sem rolagem para o lado; um com % vê a %
  ...[["sem", BAL_SEM_PCT, 375], ["sem-320", BAL_SEM_PCT, 320], ["com", BAL_PESSOA, 375]].map(([caso, b, largura]) => ({ nome: `balanco-pct-${caso}`, acao: true, largura, url: b ? `/balanco?pessoa=${b.id}` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), sem = ${!caso.startsWith("com")};
      const tr = document.querySelector("#balanco .tabela-balanco tbody tr"), tx = tr.textContent.replace(/\\u00a0/g, " ");
      const frase = /sem % do limite: menos de 3 meses no cargo de fev\\/2023 a dez\\/2025/;
      if (frase.test(tx) !== sem) f.push("o motivo de não haver %: " + tx.slice(0, 300));
      if (!sem && !/[0-9]% do limite/.test(tx)) f.push("falta a % do limite");
      if (document.documentElement.scrollWidth > innerWidth + 1) f.push("a página rola para o lado");
      [...tr.querySelectorAll(".link-botao")].find((x) => /^Compartilhar/.test(x.textContent)).click(); await esp(3500);
      const j = document.querySelector("dialog.janela-img[open]"), a = j && j.querySelector("a.botao--zap"); if (!a) return f.concat(["a janela de compartilhar não abriu"]);
      const zap = decodeURIComponent(a.href.split("text=")[1] || "");
      if (frase.test(zap) !== sem) f.push("o texto de compartilhar: " + zap.slice(0, 300));
      return f; })()` })),
  // as entradas: link no perfil, chamada na página inicial e o link do cabeçalho; e o CSV traz uma linha por pessoa
  { nome: "balanco-entradas", acao: true, url: BAL_PESSOA ? `/${ENDERECOS[BAL_PESSOA.id]}` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const a = document.querySelector(".nota--balanco a"); if (!a || a.getAttribute("href") !== "/balanco?pessoa=${BAL_PESSOA ? BAL_PESSOA.id : ""}") f.push("o perfil devia ter o link 'ver no Balanço' com o id: " + (a && a.getAttribute("href")));
      if (!document.querySelector("a#link-balanco[href='/balanco']")) f.push("o cabeçalho não tem o link do Balanço");
      if (a) { a.click(); await esp(2500); if (location.pathname !== "/balanco" || document.querySelectorAll("#balanco .tabela-balanco tbody tr").length !== 1) f.push("o link do perfil não levou à linha da pessoa no Balanço"); }
      const r = await fetch("/dados/balanco.csv"), c = await r.text();
      if (!r.ok) f.push("o CSV não abriu: " + r.status);
      if (c.split("\\n").filter(Boolean).length !== ${BAL ? BAL.p.length + 1 : 0}) f.push("o CSV devia ter ${BAL ? BAL.p.length + 1 : 0} linhas (cabeçalho e uma por pessoa): " + c.split("\\n").filter(Boolean).length);
      return f; })()` },
  // C-002 (16/11/2026): a frase com a mediana no topo, a busca logo abaixo, as ressalvas fechadas (o texto continua na página) e a lista em linhas compactas no celular
  { nome: "balanco-topo", acao: true, url: BAL ? "/balanco" : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), y = (e) => Math.round(e.getBoundingClientRect().top + scrollY);
      const abertasPelaSuite = [...document.querySelectorAll("details.balanco-ressalvas")].length; // o teste abre todas para ler o texto; aqui fecho para medir a página como a pessoa a vê
      document.querySelectorAll("details.balanco-ressalvas").forEach((d) => { d.open = false; }); await esp(300);
      const altura = document.documentElement.scrollHeight;
      const html = await (await fetch("/balanco")).text(); if (/<details[^>]*balanco-[a-z]+[^>]*\\sopen/.test(html)) f.push("o HTML pronto traz as ressalvas abertas"); if (abertasPelaSuite < 2) f.push("faltam os dois blocos recolhidos (ressalvas e Como ler)");
      const fr = document.querySelector("#balanco-frase"), busca = document.querySelector("#bal-busca"), pontos = document.querySelector("details.balanco-pontos");
      if (!fr || !/^Na mediana, um deputado federal recebeu e usou R\\$ [0-9.]+ por mês no mandato 2023–2026 \\(fev\\/2023 a ${BAL_FMT(BAL_ULTIMO).replace("/", "\\/")}(; a equipe, até [a-z]{3}\\/[0-9]{4})?\\)\\. A mediana de cada parte: R\\$ [0-9.]+ recebidos, R\\$ [0-9.]+ de cota parlamentar e R\\$ [0-9.]+ de equipe do gabinete\\. (As médias por mês param antes do total: [^.]+\\. )?Cada mediana é calculada à parte; por isso as partes não somam o total\\.$/.test(fr.textContent)) f.push("a frase da mediana do topo está errada: " + (fr && fr.textContent));
      if (fr && y(fr) > 500) f.push("a frase com o número devia estar nos primeiros 500 px: " + y(fr));
      if (busca && y(busca) > 1000) f.push("a busca devia estar nos primeiros 1.000 px: " + y(busca));
      if (!pontos || pontos.open) f.push("as ressalvas deviam começar fechadas");
      if (pontos && pontos.querySelectorAll("li").length < 6) f.push("as 6 ressalvas continuam na página, só fechadas: " + pontos.querySelectorAll("li").length);
      if (!/Dados públicos oficiais, parciais até ${BAL_FMT(BAL_ULTIMO).replace("/", "\\/")} · valores brutos · Câmara e Senado não se comparam/.test(document.querySelector(".balanco-resumo").textContent)) f.push("falta o resumo das ressalvas à vista");
      if (document.querySelectorAll("#balanco .tabela-balanco tbody tr").length !== 20) f.push("a lista devia abrir com 20 pessoas");
      const comoLer = document.querySelector("details#balanco-como"); if (!comoLer || comoLer.open) f.push("o 'Como ler' devia estar fechado");
      document.querySelector("a[href='#balanco-como']").click(); await esp(300); if (!comoLer.open) f.push("o link das ressalvas devia abrir o Como ler");
      const estreito = innerWidth <= 900, tr = document.querySelector("#balanco .tabela-balanco tbody tr"), cota = tr.querySelector("td[data-rotulo='Cota por mês']");
      if (estreito) {
        if (getComputedStyle(cota).display !== "none") f.push("no celular, a linha devia vir fechada (só nome e total)");
        if (tr.getBoundingClientRect().height > 170) f.push("a linha compacta passou de 170 px: " + Math.round(tr.getBoundingClientRect().height));
        const bt = tr.querySelector(".balanco-toggle"); bt.click(); await esp(200);
        if (getComputedStyle(cota).display === "none" || bt.getAttribute("aria-expanded") !== "true") f.push("o botão 'Ver os números' devia abrir a linha");
        if (!/^Ver os números de |^Ocultar os números de /.test(bt.getAttribute("aria-label"))) f.push("o botão da linha sem nome acessível: " + bt.getAttribute("aria-label"));
        if (altura > 9000) f.push("a página no celular passou de 9.000 px: " + altura);
      } else if (getComputedStyle(cota).display === "none") f.push("no computador, a tabela inteira devia estar à vista");
      return f; })()` },
  // os endereços dos e-mails: ?uf=XX&casa=s e ?casa=s abrem a frase e a lista certas
  { nome: "balanco-enderecos-do-email", acao: true, url: BAL ? "/balanco?uf=SP&casa=s" : null, depois: `(async () => {
      const f = [], linhas = [...document.querySelectorAll("#balanco .tabela-balanco tbody tr")];
      if (!/^Na mediana, um senador recebeu e usou R\\$ [0-9.]+ por mês, sem a equipe \\(que é estimativa\\), no mandato 2023–2026 \\(fev\\/2023 a [a-z]{3}\\/[0-9]{4}\\)\\. A mediana de cada parte: .*a equipe estimada, à parte: R\\$ [0-9.]+ por mês\\. (As médias por mês param antes do total: [^.]+\\. )?Cada mediana é calculada à parte; por isso as partes não somam o total\\.$/.test(document.querySelector("#balanco-frase").textContent)) f.push("a frase devia ser a do Senado: " + document.querySelector("#balanco-frase").textContent);
      if (linhas.length !== ${BAL ? BAL.p.filter((b) => b.k === "s" && b.uf === "SP").length : 0}) f.push("os senadores de SP devia ser ${BAL ? BAL.p.filter((b) => b.k === "s" && b.uf === "SP").length : 0}: " + linhas.length);
      if (linhas.some((tr) => !/ · SP · /.test(tr.querySelector(".balanco-nome small").textContent))) f.push("apareceu gente de outro estado");
      if (document.querySelector("#bal-uf").value !== "SP") f.push("o seletor de estado devia estar em SP");
      return f; })()` },
  // C-006 (16/11/2026): "O que é cada número" e "Fontes dos dados" saem das páginas e ficam em /entenda e /fontes; cada página leva só a linha que aponta para elas
  { nome: "entenda-pagina", url: "/entenda", ter: [["#entenda h1", 1], ["#entenda .cartao", 2], ["#entenda details[data-para]", 8], ["#pendencias li", 3], ["#entenda-renda", 1]], pagina: [/O que é cada número/, /Deputado\(a\) federal/], semPagina: [/Fontes dos dados/],
    depois: `(() => /milhões de pessoas/.test(document.querySelector("#renda-numeros").textContent) ? [] : ["a renda (PNAD) não foi preenchida em /entenda"])()` },
  { nome: "fontes-pagina", url: "/fontes", ter: [["#fontes h1", 1], ["#fontes .fonte", 4], ["#fontes details.fontes-lista[open]", 1], ["#fontes details.fontes-lista a[href^='http']", 30]], pagina: [/Fontes dos dados/], semPagina: [/O que é cada número/] },
  { nome: "pagina-sem-glossario", acao: true, url: BAL_PESSOA ? `/${ENDERECOS[BAL_PESSOA.id]}` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      if (document.querySelector("#entenda, #fontes")) f.push("a página de pessoa ainda traz O que é cada número ou Fontes dos dados");
      if (/O que é cada número|Fontes dos dados/.test(document.querySelector("#app").innerText)) f.push("o texto das duas seções continua na página");
      const html = await (await fetch(location.pathname)).text();
      if (/id="entenda"|id="fontes"|Salário \\(subsídio\\)/.test(html)) f.push("o HTML pronto ainda leva o glossário ou a lista de fontes: " + html.length);
      // as listas das correções e das fontes fora de dia ficam num arquivo só, pedido uma vez, com o limite dele
      if (/name="(correcoes-paginas|fontes-fora-de-dia)"/.test(html)) f.push("a página ainda leva as listas no <head>");
      if (html.length > 40000) f.push("o HTML pronto da página de pessoa passou de 40.000 caracteres: " + html.length);
      const avisos = await (await fetch("/avisos.js")).text();
      if (avisos.length > 30000) f.push("o avisos.js passou de 30.000 caracteres: " + avisos.length);
      const erro = document.querySelector("#erro"); if (!erro || !erro.querySelector("a[href='/entenda']") || !erro.querySelector("a[href='/fontes']") || !erro.querySelector("a[href='/como-calculamos']")) f.push("falta a linha 'Como os números são feitos' com os links de /entenda, /fontes e /como-calculamos");
      if (!document.querySelector(".erro-aviso__fontes a[href^='http']")) f.push("as fontes principais da página sumiram");
      const como = [...document.querySelectorAll("button")].find((b) => b.textContent === "(como?)");
      if (como) { const txt = como.parentElement.querySelector(".como-renda"); if (!txt || !txt.hidden) f.push("a explicação do (como?) devia começar fechada"); como.click(); await esp(100); if (txt.hidden || !/PNAD Contínua do IBGE/.test(txt.textContent)) f.push("o (como?) não abriu a explicação no lugar"); }
      erro.querySelector("a[href='/entenda']").click(); await esp(1500);
      if (location.pathname !== "/entenda" || !document.querySelector("#entenda h1") || !/milhões de pessoas/.test(document.querySelector("#renda-numeros").textContent) || document.querySelectorAll("#pendencias li").length < 3) f.push("o link da página de pessoa não abriu /entenda por dentro do site, com a renda e as pendências preenchidas");
      return f; })()` },
  // C-003 (16/11/2026): a busca e três números na primeira tela do celular; as seções longas recolhidas no celular; a linha de contagens em texto
  { nome: "inicio-primeira-tela", acao: true, url: "/", depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), cel = innerWidth < 761;
      const busca = document.querySelector("#busca"), cartoes = [...document.querySelectorAll("#tres-numeros .tres-numero")], guia = document.querySelector("#abrir-guia");
      if (!busca || busca.getBoundingClientRect().bottom > innerHeight) f.push("a busca devia estar na primeira tela");
      if (busca && busca.placeholder !== "Nome do político, estado ou cidade") f.push("o texto da busca: " + (busca && busca.placeholder));
      if (!guia || guia.textContent.trim() !== "Escolher pelo meu estado") f.push("o botão devia dizer 'Escolher pelo meu estado': " + (guia && guia.textContent));
      if (cartoes.length !== 3) f.push("devia ter 3 números na primeira tela: " + cartoes.length);
      else {
        const txt = cartoes.map((c) => c.innerText.replace(/\\s+/g, " "));
        if (!/^Deputado federal R\\$ [0-9,.]+ (mil|mi) vai para o bolso, por mês R\\$ [0-9,.]+ (mil|mi) custo por mês, sem a equipe do gabinete mediana de 2025, valores brutos/.test(txt[0])) f.push("o 1º número (deputado) está errado: " + txt[0]);
        if (!/^Senador R\\$/.test(txt[1]) || !/^Governador R\\$ [0-9,.]+ (mil|mi) a R\\$ [0-9,.]+ (mil|mi) salário do cargo/.test(txt[2])) f.push("o senador ou o governador está errado: " + txt[1] + " | " + txt[2]);
        if (cel && cartoes[0].getBoundingClientRect().top > innerHeight - 80) f.push("o primeiro número devia aparecer na primeira tela do celular: " + Math.round(cartoes[0].getBoundingClientRect().top));
        if (cartoes[0].getAttribute("href") !== "/#tipico" || cartoes[2].getAttribute("href") !== "/#governadores") f.push("os números levam à conta: " + cartoes.map((c) => c.getAttribute("href")).join(","));
      }
      const chips = document.querySelectorAll("#chips-info a.numero"); if (chips.length < 6) f.push("a linha de contagens devia ter pelo menos 6 links: " + chips.length);
      if (document.querySelector("#chips-info").getBoundingClientRect().height > 260) f.push("a linha de contagens ocupa demais: " + Math.round(document.querySelector("#chips-info").getBoundingClientRect().height));
      const dobras = [...document.querySelectorAll("#app > section > details.recolher")]; // o teste abre todas para ler o texto: fecho para medir como a pessoa vê no celular
      dobras.forEach((d) => { d.open = false; }); await esp(300); const altura = document.documentElement.scrollHeight;
      if (dobras.length < 5) f.push("faltam as seções recolhidas da inicial: " + dobras.length);
      if (cel && altura > 6500) f.push("a inicial no celular, com as seções fechadas, passou de 6.500 px: " + altura);
      cartoes[0] && cartoes[0].click(); await esp(1200); if (location.hash !== "#tipico") f.push("o primeiro número devia levar a #tipico: " + location.hash);
      return f; })()` },
  // os endereços antigos das duas seções que viraram páginas: /#entenda, /#fontes e <pessoa>#entenda levam a /entenda e /fontes
  { nome: "endereco-antigo-entenda", acao: true, url: "/#entenda", depois: `(async () => { const f = []; await new Promise((r) => setTimeout(r, 800));
      if (location.pathname !== "/entenda" || location.hash) f.push("/#entenda devia levar a /entenda: " + location.pathname + location.hash);
      if (!document.querySelector("#entenda h1")) f.push("a página /entenda não abriu"); return f; })()` },
  { nome: "endereco-antigo-fontes", acao: true, url: "/#fontes", depois: `(async () => { const f = []; await new Promise((r) => setTimeout(r, 800));
      if (location.pathname !== "/fontes" || location.hash) f.push("/#fontes devia levar a /fontes: " + location.pathname + location.hash);
      if (!document.querySelector("#fontes h1")) f.push("a página /fontes não abriu"); return f; })()` },
  { nome: "endereco-antigo-pessoa-entenda", acao: true, url: BAL_PESSOA ? `/${ENDERECOS[BAL_PESSOA.id]}#entenda` : null, depois: `(async () => { const f = []; await new Promise((r) => setTimeout(r, 1500));
      if (location.pathname !== "/entenda") f.push("<pessoa>#entenda devia levar a /entenda: " + location.pathname + location.hash);
      if (!document.querySelector("#entenda h1")) f.push("a página /entenda não abriu"); return f; })()` },
  // celular estreito: a página não pode passar da largura (a licença do CSV não quebrava e abria rolagem horizontal)
  { nome: "balanco-320", url: BAL ? "/balanco" : null, largura: 320, ter: [["#balanco .balanco-fim a[href*='creativecommons.org']", 1]] },
  { nome: "balanco-320-estados", url: BAL ? "/balanco?vista=estados" : null, largura: 320, ter: [["#balanco .tabela-balanco--estados tbody tr", 28]] },
  // cargo no feminino, meses sem "0,0" nem "1,0", ajuda de custo devolvida e estorno nas partes negativas
  { nome: "balanco-cargo-feminino", url: BAL_FEM ? `/balanco?pessoa=${BAL_FEM.id}` : null, pagina: BAL_FEM ? [new RegExp(`${reEsc(BAL_FEM.g)} · ${BAL_FEM.uf}`)] : [] },
  { nome: "balanco-meses-e-devolucao", url: BAL_DEVOLVEU ? `/balanco?pessoa=${BAL_DEVOLVEU.id}` : null, pagina: BAL_DEVOLVEU ? [new RegExp(`devolveu R\\$\\s${Math.round(-BAL_DEVOLVEU.u).toLocaleString("pt-BR").replace(".", "\\.")} de ajuda de custo`)] : [], semPagina: [/inclui -R\$/, /0,0 meses/, /1,0 mês/] },
  { nome: "balanco-ajuda-acertos", url: BAL_ACERTO ? `/balanco?pessoa=${BAL_ACERTO.id}` : null, pagina: [/inclui R\$\s[0-9.]+ de ajuda de custo e acertos negativos lançados pela fonte/], semPagina: [/inclui -R\$/] },
  { nome: "balanco-devolucao-lancada", url: BAL_NEG ? `/balanco?pessoa=${BAL_NEG.id}` : null, pagina: [/devolução lançada pela fonte/], semPagina: [/NaN/] },
  { nome: "balanco-licenca", url: BAL_LIC ? `/balanco?pessoa=${BAL_LIC.id}` : null, pagina: [/inclui [0-9,]+ (mês|meses) de licença com o salário do mandato/] },
  { nome: "balanco-sem-media", url: BAL_CURTO ? `/balanco?pessoa=${BAL_CURTO.id}` : null, pagina: [/\(menos de 1 mês no cargo, sem média\)/, /0,[0-9]{2} mês/], semPagina: [/: menos de 1 mês no cargo: sem média/, /0,0 /, /NaN/] },
  { nome: "balanco-chamada-inicial", url: "/", ter: [[".chamada-balanco[href='/balanco']", 1]] },
  { nome: "correcoes", url: "/correcoes", ter: [["ol.correcoes > li", 1], ["ol.correcoes a[href='/cidade/sao-paulo-sp']", 1]] },
  // correções que apontam para uma página: o aviso "esta página já foi corrigida" no fim da página (cidade pelo código IBGE, pessoa pelo id) e nenhum aviso onde não há
  { nome: "cidade-com-correcao", url: "/cidade/sao-paulo-sp", pagina: [/Esta página já foi corrigida 2 vezes\./, /Vereadores de São Paulo: a verba do gabinete por mês em 2026/, /04\/10\/2026/], ter: [["#correcoes-desta-pagina:not([hidden]) li", 1]] },
  { nome: "senador-com-correcao", url: ENDERECOS["sen-4605"] ? `/${ENDERECOS["sen-4605"]}` : null, pagina: [/Esta página já foi corrigida( [0-9]+ vezes)?\./, /Ajuda de custo: o mês do pagamento na página de senador de Flávio Dino/] },
  // a lista inteira do /avisos.js, desfeita pelo mesmo código do app.js, é a lista de correcoes.json: os mesmos ids, sem faltar nem sobrar
  { nome: "aviso-lista-inteira", url: "/correcoes", depois: `(() => { const f = [], AVISOS = window.CDP_AVISOS || {}, paginasCorrigidas = ${PAGINAS_CORRIGIDAS}, tem = paginasCorrigidas(), deve = ${JSON.stringify(REFS_DADOS)};
    if (new Set(tem).size !== tem.length) f.push("há id repetido na lista");
    const falta = deve.filter((r) => !tem.includes(r)), sobra = tem.filter((r) => !deve.includes(r)); if (!deve.length || falta.length) f.push("faltam na lista: " + falta.slice(0, 5)); if (sobra.length) f.push("sobram na lista: " + sobra.slice(0, 5));
    const ruins = tem.filter((r) => !r || /[\\s,:]/.test(r)); if (ruins.length) f.push("id com espaço, vírgula ou dois-pontos: " + ruins.slice(0, 5));
    return f; })()` },
  ...[["zema", "gov-mg-romeu-zema"], ["simoes", "gov-mg-mateus-simoes"], ["judiciario", "jud-stj-herman-benjamin"], ["deputado", "dep-220637"]].map(([nome, id]) =>
    ({ nome: `aviso-correcao-${nome}`, url: ENDERECOS[id] ? `/${ENDERECOS[id]}` : null, pagina: [/Esta página já foi corrigida( [0-9]+ vezes)?\./], ter: [["#correcoes-desta-pagina:not([hidden]) li", 1]] })),
  { nome: "cidade-sem-correcao", url: "/cidade/curitiba-pr", semPagina: [/Esta página já foi corrigida/], ter: [["#erro", 1]] },
  { nome: "sobre", url: "/sobre", ter: [["#sobre h2", 5], ["#sobre a[href^='mailto:']", 1], ["#sobre a[href='/imprensa']", 1]] },
  // "Para a imprensa": curta e neutra; o método com os links das páginas de transparência, a licença e o modelo de citação, o contato; sem nome de pessoa
  // e sem link para o usuário do GitHub (o código é apontado por /dados-abertos)
  { nome: "imprensa", url: "/imprensa", ter: [["#imprensa h2", 5], ["#imprensa a[href='/sobre']", 1], ["#imprensa a[href='/atualizacao']", 1], ["#imprensa a[href='/correcoes']", 1], ["#imprensa a[href='/dados-abertos']", 1], ["#imprensa a[href^='mailto:contato@contasdopoder.com']", 1]],
    pagina: [/Para a imprensa/, /sem adjetivos, sem juízo e sem acusações/, /CC BY 4\.0/, /Contas do Poder \(contasdopoder\.com\), a partir de <fonte oficial>, consultado em <data>\./, /Erro nosso é corrigido e registrado/, /contato@contasdopoder\.com/],
    semPagina: [/Laloux|Jean-François|jflaloux|github\.com/i] },
  { nome: "atualizacao", url: "/atualizacao", ter: [["#atualizacao tbody tr", 50], ["#atualizacao .estatistica", 2]] }, // desde 07/10/2026 o arquivo real tem "rodada": o bloco "O que mudou nesta rodada" aparece, e os testes de rodada (simularRodada) cobrem o texto
  // a lista oficial de quem está em exercício não abriu (situação "lista_antiga", inventada aqui): o rótulo, o texto com as datas e a explicação
  { nome: "atualizacao-lista-antiga", url: "/atualizacao", ter: [["#atualizacao tbody tr", 50]],
    simular: (c) => { if (c !== "/dados/situacao.json") return null; const s = lerDados("situacao.json"), f = s.fontes.find((x) => /^assembleias\//.test(x.id));
      Object.assign(f, { situacao: "lista_antiga", texto: "A lista oficial de quem está em exercício não abriu desde 22/12/2026: o site usa a de 15/12/2026." });
      s.situacoes = { ...s.situacoes, lista_antiga: "Lista oficial antiga" }; return JSON.stringify(s); },
    pagina: [/Lista oficial antiga/, /não abriu desde 22\/12\/2026: o site usa a de 15\/12\/2026\./, /Lista oficial antiga:\s*a coleta deu certo, mas a lista de quem está em exercício que o órgão publica não abriu; o site usa a última lista lida, e as datas estão ao lado\./] },
  // a mesma situação na página da fonte, desenhada pelo app (a lista das fontes fora de dia vem do /avisos.js: aqui trocado): diz de que data é a lista,
  // mesmo nas fontes que levam só o link
  { nome: "lista-antiga-na-fonte", url: "/deputados-estaduais/pr", depois: `(async () => { await new Promise((r) => setTimeout(r, 1500)); const t = (document.querySelector("#assembleia") || {}).textContent || "";
      return /Dados até set\\/2026\\. A lista oficial de quem está em exercício não abriu desde 22\\/12\\/2026: o site usa a de 15\\/12\\/2026\\. Ver Atualização dos dados\\./.test(t) ? [] : ["falta a linha com a data da lista: " + t.slice(0, 300)]; })()`,
    simular: (c) => (c !== "/avisos.js" ? null : { status: 200, tipo: "text/javascript; charset=utf-8",
      corpo: `window.CDP_AVISOS=${JSON.stringify({ correcoes: "", fora: { "assembleias/pr": { m: 202609, s: "lista_antiga", t: ". A lista oficial de quem está em exercício não abriu desde 22/12/2026: o site usa a de 15/12/2026." } } })};` }) },
  // com rodada anterior: o texto neutro, os nomes das fontes como links para a linha da lista, e nada de "problema" para quem só tem atraso da fonte
  { nome: "atualizacao-rodada", url: "/atualizacao", ter: [["#rodada li", 3], ["#rodada a[href^='#fonte-']", 3]],
    simular: FONTES_SIT.length > 4 ? simularRodada({ semana: "2026-10-06", anterior: "2026-09-29", quebrou: [FONTES_SIT[1].id, FONTES_SIT[2].id], voltou: [FONTES_SIT[3].id], continua: [] }) : null,
    pagina: FONTES_SIT.length > 4 ? [/Rodada de 06\/10\/2026, comparada com a de 29\/09\/2026:/, /2 fontes passaram a ter problema \(/, new RegExp(`${reEsc(FONTES_SIT[1].nome)} e ${reEsc(FONTES_SIT[2].nome)}`),
      /1 voltou \(/, /nenhuma continua com problema/, /O atraso da própria fonte e as fontes congeladas não contam/] : [],
    depois: `(async () => { const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const links = [...document.querySelectorAll("#rodada a[href^='#fonte-']")];
      for (const a of links) if (!document.getElementById(a.getAttribute("href").slice(1))) f.push("o link " + a.getAttribute("href") + " não leva a nenhuma linha da lista");
      const ids = [...document.querySelectorAll("[id^='fonte-']")].map((e) => e.id); if (new Set(ids).size !== ids.length) f.push("ids de fonte repetidos na página");
      if (links[0]) { links[0].click(); await esp(700); const alvo = document.getElementById(links[0].getAttribute("href").slice(1)), b = alvo && alvo.getBoundingClientRect();
        if (!alvo || b.bottom < 0 || b.top > innerHeight) f.push("o link da rodada não levou até a linha da fonte"); if (location.pathname !== "/atualizacao") f.push("o link da rodada saiu da página"); }
      return f; })()` },
  { nome: "atualizacao-rodada-sem-mudanca", url: "/atualizacao", simular: simularRodada({ semana: "2026-10-06", anterior: "2026-09-29", quebrou: [], voltou: [], continua: [] }),
    pagina: [/Rodada de 06\/10\/2026: nenhuma mudança desde a de 29\/09\/2026\./], semPagina: [/passaram a ter problema/] },
  // o servidor (como o Cloudflare Pages) responde 404 com o 404.html: a página avisa, sai do índice do Google (noindex) e mostra os destaques
  // ---- lote 2 (07/10/2026): carga sob demanda, tema, pular, baixar CSV, dados estruturados, guia (passo 3), cidades, cargos do estado, impressão
  // página de deputado: só o essencial de saída; Assembleias, Câmaras, Judiciário e governadores vêm ao buscar (ou ao chegar perto do ranking)
  { nome: "carga-sob-demanda", acao: true, url: primeiro("dep-"), semRolar: true, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const lidos = () => performance.getEntriesByType("resource").map((e) => new URL(e.name).pathname);
      const resto = ["/dados/indice/assembleias.json", "/dados/indice/camaras.json", "/dados/indice/judiciario.json", "/dados/indice/governadores-pessoas.json"];
      if (!document.querySelector('meta[name="dados-leve"]')) f.push("a página de deputado não tem <meta name=dados-leve>");
      const ja = resto.filter((a) => lidos().includes(a)); if (ja.length) f.push("baixou de saída o que devia vir sob demanda: " + ja.join(", "));
      const campo = document.querySelector("#busca-topo");
      document.querySelector("#abrir-busca").click(); await esp(200); campo.focus(); await esp(2500);
      const falta = resto.filter((a) => !lidos().includes(a)); if (falta.length) f.push("a busca não trouxe: " + falta.join(", "));
      campo.value = "Silva"; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(300);
      const sug = document.querySelector("#sugestoes-topo").innerText;
      if (!/Deputad[oa] estadual|Vereador|Governador|Ministro/.test(sug) && !/Deputad[oa] federal|Senador/.test(sug)) f.push("a busca não mostrou ninguém");
      document.querySelector("#abrir-busca").click();
      const quem = [...document.querySelectorAll("#ranking .grupo-pilulas button")].map((b) => b.textContent);
      if (!quem.some((t) => /estaduais/.test(t))) f.push("o ranking não ganhou o grupo dos deputados estaduais depois de carregar tudo: " + quem.join("|"));
      return f; })()` },
  { nome: "tema-e-pular", acao: true, url: "/", depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), raiz = document.documentElement;
      const b = [...document.querySelectorAll("[data-tema-botao]")].pop(); if (!b) return ["sem botão de tema"];
      const antes = b.getAttribute("aria-label"); b.click(); await esp(100);
      const t1 = raiz.dataset.theme; if (t1 !== "light" && t1 !== "dark") f.push("o botão não pôs o tema");
      if (localStorage.getItem("tema") !== t1) f.push("o tema escolhido não ficou guardado");
      if (b.getAttribute("aria-label") === antes) f.push("o nome do botão não mudou");
      b.click(); await esp(100); if (raiz.dataset.theme === t1) f.push("o segundo clique não trocou de novo");
      localStorage.removeItem("tema"); raiz.removeAttribute("data-theme");
      const p = document.querySelector("#pular"); if (!p) f.push("sem link de pular"); else { p.click(); await esp(100); if (document.activeElement.id !== "app") f.push("o link de pular não levou o foco ao conteúdo"); }
      return f; })()` },
  // busca sem resultado: ao Analytics vai só o que tem cara de nome (termoMedivel, no app.js). Em localhost o gtag não existe: o teste põe um gravador no lugar.
  // Os termos têm "zzqx" para a busca não achar ninguém; cada termo espera os 1,5 s da pausa antes do envio.
  // busca tolerante: grafia parecida (só para escolher: o Enter sozinho não escolhe), cargo no feminino, "prefeitura de caj", sigla do estado
  { nome: "busca-parecidos", acao: true, url: "/", depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const campo = document.querySelector("#busca"), sug = document.querySelector("#sugestoes"); if (!campo || !sug) return ["sem o campo de busca da página inicial"];
      campo.focus(); await esp(2500);
      const digitar = async (v) => { campo.value = v; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(500); return sug.innerText; };
      const tecla = (k) => campo.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, cancelable: true }));
      let t = await digitar("Deputada Tabata");
      if (!/Tabata Amaral/.test(t) || /Nenhum nome igual/.test(t)) f.push("deputada (feminino do cargo) não achou Tabata Amaral: " + JSON.stringify(t.slice(0, 120)));
      t = await digitar("prefeitura de caj");
      if (!sug.querySelector(".sugestao--cidade") || !/Caj/.test(t)) f.push("prefeitura de caj não achou uma cidade que começa com Caj: " + JSON.stringify(t.slice(0, 120)));
      t = await digitar("SP");
      if (!/São Paulo/.test(t) || !sug.querySelector(".sugestao")) f.push("a sigla SP não trouxe o governo de São Paulo: " + JSON.stringify(t.slice(0, 120)));
      t = await digitar("governador mg");
      if (!/Minas Gerais/.test(t)) f.push("governador mg não trouxe Minas Gerais: " + JSON.stringify(t.slice(0, 120)));
      t = await digitar("al");
      if (/Alagoas/.test(t.split("\\n").slice(0, 2).join(" ")) && /Governo/.test(t.split("\\n").slice(0, 2).join(" "))) f.push("al em minúsculas é começo de nome: não devia trazer o governo de Alagoas primeiro");
      t = await digitar("Nicolas Ferreira");
      if (!/Nenhum nome igual\\. Nomes parecidos:/.test(t) || !/Nikolas Ferreira/.test(t)) f.push("Nicolas Ferreira não trouxe Nikolas Ferreira como nome parecido: " + JSON.stringify(t.slice(0, 160)));
      const antes = location.pathname; tecla("Enter"); await esp(500);
      if (location.pathname !== antes) f.push("o Enter sozinho escolheu um nome parecido: " + location.pathname);
      tecla("ArrowDown"); await esp(100);
      const sel = [...sug.querySelectorAll("button")].filter((b) => b.getAttribute("aria-selected") === "true");
      if (sel.length !== 1 || !/Nikolas/.test(sel[0].innerText)) f.push("a seta para baixo não marcou o primeiro nome parecido");
      tecla("Enter"); await esp(2500);
      if (!/nikolas-ferreira/.test(location.pathname)) f.push("seta e Enter não abriram Nikolas Ferreira: " + location.pathname);
      return f; })()` },
  { nome: "busca-sem-resultado", acao: true, url: "/", depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)), enviados = [];
      window.gtag = (...a) => { if (a[0] === "event" && a[1] === "busca_sem_resultado") enviados.push(a[2].termo); };
      const campo = document.querySelector("#busca"), sug = document.querySelector("#sugestoes"); if (!campo || !sug) return ["sem o campo de busca da página inicial"];
      campo.focus(); await esp(2500);
      // sair do campo manda o que está pendente na hora (o envio sozinho espera 4 s depois de parar de digitar)
      const digitar = async (v, ficar) => {
        campo.value = v; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(400);
        const vazio = sug.parentElement.querySelector(".busca-vazia"); // sem resultado: o recado com o campo de cidade (ou, sem a lista de cidades, "Ninguém encontrado")
        if (!/Ninguém encontrado/.test(sug.innerText) && !(vazio && !vazio.hidden && /Não temos esse nome/.test(vazio.innerText))) f.push("a busca achou alguém com " + JSON.stringify(v) + ": o caso não vale");
        if (ficar) { await esp(ficar); if (!enviados.length) f.push("4 s depois de parar de digitar o termo ainda não tinha ido"); }
        campo.blur(); await esp(800); campo.focus();
        campo.value = ""; campo.dispatchEvent(new Event("input", { bubbles: true }));
      };
      await digitar("Zzqx Kwvy", 4300);                             // vai sozinho, 4 s depois: sem acento, minúsculas
      { const antes = enviados.length; campo.value = "Zzqx Bbbb"; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(400); campo.value = "Zzqx Bbbbc"; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(400);
        campo.blur(); await esp(800); campo.focus(); campo.value = ""; campo.dispatchEvent(new Event("input", { bubbles: true }));
        if (enviados.length - antes !== 1 || enviados[enviados.length - 1] !== "zzqx bbbbc") f.push("quem continua digitando manda só o último termo: foram " + JSON.stringify(enviados.slice(antes))); enviados.splice(antes); }
      await digitar("ZZQX   kwvy");                                 // o mesmo termo de novo: uma vez só
      await digitar("Zzqx d'Ávila");                                // apóstrofo e acento
      await digitar("Dr. Zzqx João");                               // ponto
      await digitar("Zzqx 12 34 56 78 90 1");                       // dígitos em grupos de 1 ou 2 (o filtro antigo deixava passar)
      await digitar("12 34 56 78 90 1");
      await digitar("123.456.789-00");
      await digitar("https://zzqx.exemplo/a");                      // endereço de site
      await digitar("zzqx@exemplo.com");
      await digitar("zzqx 13");
      await digitar("zzqx rua das flores quinhentos e vinte tres apto trinta"); // texto longo colado: some, não é cortado
      const esperado = ["zzqx kwvy", "zzqx d'avila", "dr. zzqx joao"];
      if (JSON.stringify(enviados) !== JSON.stringify(esperado)) f.push("foram ao Analytics " + JSON.stringify(enviados) + " e deviam ir " + JSON.stringify(esperado));
      return f; })()` },
  { nome: "baixar-csv", acao: true, url: ENDERECOS["dep-74856"] ? `/${ENDERECOS["dep-74856"]}` : null, depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const guardados = []; URL.createObjectURL = (bl) => { guardados.push(bl); return "blob:teste"; };
      HTMLAnchorElement.prototype.click = function () { if (this.hasAttribute("download")) this.dataset.baixou = "1"; };
      const bt = [...document.querySelectorAll("#baixar button")].find((x) => /Mês a mês/.test(x.textContent)); if (!bt) return ["sem o botão Mês a mês (CSV)"];
      bt.click(); await esp(200);
      if (!guardados.length) return ["o clique não gerou arquivo"];
      const t = await guardados[0].text(), ls = t.replace(/^\\ufeff/, "").split("\\r\\n").filter(Boolean);
      if (!/^pessoa,cargo,mes,vai_para_o_bolso_reais,gastos_do_mandato_reais,equipe_do_gabinete_reais,pessoas_na_equipe,parte_rateada_do_ano_reais,(?:parcial,)?fonte$/.test(ls[0])) f.push("cabeçalho do CSV: " + ls[0]);
      if (ls.length < 13) f.push("o CSV tem poucas linhas: " + ls.length);
      if (!/,https?:\\/\\//.test(ls[1] || "")) f.push("a linha do CSV não traz o link da fonte: " + ls[1]);
      if (!/,\\d{4}-\\d{2},\\d+\\.\\d{2},/.test(ls[1] || "")) f.push("a linha do CSV não tem mês e valor com 2 casas: " + ls[1]);
      if (/\\d{3}\\.?\\d{3}\\.?\\d{3}-?\\d{2}/.test(t.replace(/\\d+\\.\\d{2}/g, ""))) f.push("o CSV parece ter CPF");
      const lk = document.querySelector('#baixar a[download]'); if (!lk || !/^\\/dados\\/pessoa\\/[a-z0-9-]+\\.json$/.test(lk.getAttribute("href"))) f.push("sem o link do arquivo completo (JSON)");
      const rk = [...document.querySelectorAll("#ranking button")].find((x) => /Baixar esta lista/.test(x.textContent)); if (!rk) f.push("sem o botão de baixar o ranking");
      else { rk.click(); await esp(200); const r = await guardados[guardados.length - 1].text(); if (!/^\\ufeff?posicao,nome,cargo,/.test(r)) f.push("cabeçalho do CSV do ranking: " + r.slice(0, 60)); }
      return f; })()` },
  // dados estruturados: JSON válido, neutro (sem valor em reais) e do tipo certo
  { nome: "json-ld", url: primeiro("dep-"), depois: `(() => { const f = [], ls = [...document.querySelectorAll('script[type="application/ld+json"]')].map((s) => { try { return JSON.parse(s.textContent); } catch (e) { f.push("JSON-LD inválido"); return {}; } });
      const w = ls.find((x) => x["@type"] === "WebPage"); if (!w) return ["sem WebPage"]; if (!w.about || w.about["@type"] !== "Person" || !w.about.name) f.push("o WebPage não diz de quem é");
      if (/R\\$|[0-9]/.test(JSON.stringify(w.about))) f.push("o about do JSON-LD tem valor ou número: tem de ser neutro");
      if (/aggregateRating|review|rating|award|salary|baseSalary|reviewRating/i.test(JSON.stringify(ls))) f.push("o JSON-LD tem avaliação ou salário: tem de ser neutro"); return f; })()` },
  { nome: "json-ld-dataset", url: "/dados-abertos", depois: `(() => { const f = [], ls = [...document.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent));
      const d = ls.find((x) => x["@type"] === "Dataset"); if (!d) return ["sem Dataset"]; if (!/creativecommons.org\\/licenses\\/by\\/4.0/.test(d.license || "")) f.push("sem a licença CC BY 4.0");
      if (!(d.distribution || []).length || !d.distribution.every((x) => x.contentUrl && x.sha256)) f.push("a distribuição está incompleta"); return f; })()` },
  { nome: "guia-passo-3-cidade", acao: true, url: "/", depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      document.querySelector("#abrir-guia").click(); await esp(300);
      [...document.querySelectorAll("#guia .ufs button")].find((b) => b.textContent === "SP").click(); await esp(300);
      const c = document.querySelector("#guia-cidade"); if (!c) return ["sem o campo da cidade no passo 2"];
      c.focus(); await esp(1500); c.value = "campin"; c.dispatchEvent(new Event("input", { bubbles: true })); await esp(300);
      const o = [...document.querySelectorAll("#guia .guia__cidades button")]; if (!o.length || !/Campinas/.test(o[0].innerText)) return ["a lista de cidades não achou Campinas: " + o.map((x) => x.innerText).join("|")];
      o[0].click(); await esp(300); const d = document.querySelector("#guia").innerText;
      if (!/passo 3 de 3/i.test(d)) f.push("não está no passo 3"); if (!/Câmara Municipal de Campinas/.test(d)) f.push("sem a Câmara da cidade");
      if (!/Governador|Governo/.test(d)) f.push("sem o governador do estado");
      const lado = [...document.querySelectorAll("#guia *")].filter((e) => e.clientWidth > 0 && e.scrollWidth > e.clientWidth + 1).length; if (lado) f.push("rola para o lado no passo 3");
      return f; })()` },
  { nome: "cidades-ordenar-filtrar", acao: true, url: "/", depois: `(async () => {
      const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms)); await esp(800);
      const bt = [...document.querySelectorAll("#cidades button")].find((x) => /Ver as \\d+ cidades/.test(x.textContent)); if (!bt) return ["sem o botão Ver as N cidades"];
      bt.click(); await esp(300);
      const o = document.querySelector("#ordem-cidades"), fi = document.querySelector("#filtro-cidades"); if (!o || !fi) return ["sem os controles de ordem e filtro"];
      o.value = "pop"; o.dispatchEvent(new Event("change", { bubbles: true })); await esp(200);
      const nomes = () => [...document.querySelectorAll("#cidades .rank-lista .rank__nome")].map((e) => e.firstChild.textContent.trim());
      if (nomes()[0] !== "São Paulo") f.push("ordenada por habitantes, a primeira devia ser São Paulo: " + nomes()[0]);
      o.value = "nome"; o.dispatchEvent(new Event("change", { bubbles: true })); await esp(200);
      const n = nomes(); if (n.slice().sort((a, b) => a.localeCompare(b, "pt-BR")).join() !== n.join()) f.push("a ordem por nome não está em ordem alfabética");
      fi.value = "campinas"; fi.dispatchEvent(new Event("input", { bubbles: true })); await esp(200);
      if (!nomes().length || !nomes().every((x) => /campinas/i.test(x))) f.push("o filtro por nome não filtrou: " + nomes().slice(0, 3));
      if (document.activeElement !== fi && document.activeElement !== document.body) { /* o foco fica no campo ou sai sozinho */ }
      if (![...document.querySelectorAll("#cidades button")].some((x) => /Baixar esta lista/.test(x.textContent))) f.push("sem o botão de baixar a lista");
      return f; })()` },
  { nome: "estado-cargos", url: "/governador/sp", depois: `(() => { const f = [], t = document.querySelector("#cargos-estado table"); if (!t) return ["sem a tabela dos salários dos cargos"];
      const ls = [...t.querySelectorAll("tbody tr")]; if (ls.length < 3) f.push("poucas linhas: " + ls.length);
      const v = ls.map((r) => Number(r.children[1].innerText.replace(/[^0-9,]/g, "").replace(",", ".").slice(0, 12)));
      if (v.some((x, i) => i && x > v[i - 1])) f.push("não está do maior para o menor: " + v.join(" "));
      ls.forEach((r) => { if (!r.children[2].querySelector("a")) f.push("linha sem link de fonte: " + r.children[0].innerText); });
      if (/ruim|bom\\b|abusiv|absurd/i.test(t.innerText)) f.push("juízo de valor na tabela"); return f; })()` },
  { nome: "impressao-abre-os-blocos", acao: true, url: primeiro("dep-"), depois: `(async () => { const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const fechados = () => document.querySelectorAll("#app details:not([open])").length; document.querySelectorAll("#app details").forEach((d) => { d.open = false; });
      const n = fechados(); if (!n) return ["nenhum bloco recolhido para o teste"];
      window.dispatchEvent(new Event("beforeprint")); await esp(100); if (fechados()) f.push("a impressão não abriu todos os blocos");
      window.dispatchEvent(new Event("afterprint")); await esp(100); if (fechados() !== n) f.push("depois de imprimir, os blocos não voltaram ao que eram"); return f; })()` },
  // /como-calculamos: só existe quando o texto foi revisado ("publicar": true em site/como-calculamos.json); sem ela, o teste não roda
  { nome: "como-calculamos", url: fs.existsSync(path.join(PUBLICAR, "como-calculamos.html")) ? "/como-calculamos" : null,
    pagina: [/Em uma frase/, /Glossário/, /Abate-teto/, /Mediana/, /Em salários mínimos/], semPagina: [/\*\*/, /\]\(/], ter: [["#como-calculamos h2", 8], ["#como-calculamos strong", 10]],
    depois: `(() => { const f = [], t = document.title; if (!/^Como calculamos \\| Contas do Poder$/.test(t)) f.push("título: " + t);
      const ids = new Set([...document.querySelectorAll("[id]")].map((e) => e.id));
      document.querySelectorAll("#como-calculamos a[href^='/']").forEach((a) => { if (/^\\/#/.test(a.getAttribute("href"))) return; if (!["/indice", "/atualizacao", "/correcoes"].includes(a.getAttribute("href"))) f.push("link interno desconhecido: " + a.getAttribute("href")); });
      if (/R\\$ ?[0-9]+[.,][0-9]{3}[.,][0-9]{2}.*(maior|menor|melhor|pior)/i.test(document.querySelector("#como-calculamos").innerText)) f.push("juízo ao lado de valor");
      return f; })()` },
  { nome: "endereco-inexistente", url: "/pagina-que-nao-existe", falhasEsperadas: ["/pagina-que-nao-existe"], pagina: [/Não achamos esta página/],
    depois: `(async () => { const f = []; const m = document.querySelector('meta[name="robots"]');
      if (!m || !/noindex/.test(m.content)) f.push("a página de endereço inexistente não tem noindex");
      const r = await fetch("/pagina-que-nao-existe", { cache: "no-store" }); if (r.status !== 404) f.push("o servidor respondeu " + r.status + " a um endereço inexistente (esperado 404)");
      const h = await fetch("/", { cache: "no-store" }); if (h.status !== 200) f.push("a página inicial respondeu " + h.status);
      return f; })()` },
  // ---- melhorias de 30/11/2026: títulos com cargo e lugar, páginas por cargo, trilha, botão Compartilhar, rodapé curto, busca sem resultado
  // o título que o app põe depois do JavaScript é o do HTML pronto (gerar.mjs): a mesma regra nos dois códigos
  ...[["deputado", primeiro("dep-"), /^.+ \((deputad[oa] federal), [A-Z]{2}\): salário e gastos do mandato \| Contas do Poder$/],
      ["senador", primeiro("sen-"), /^.+ \(senador[a]?, [A-Z]{2}\): salário e gastos do mandato \| Contas do Poder$/],
      ["ministro", primeiro("exe-"), /^.+ \((minist|presidente|vice|advogad)[^)]*\): quanto ganha e quanto custa \| Contas do Poder$/i],
      ["capital", "/cidade/sao-paulo-sp", /^Vereadores de São Paulo \(SP\): quanto ganha cada um e quanto custa a Câmara \| Contas do Poder$/],
      ["sem-valor-por-pessoa", "/cidade/acrelandia-ac", /^Câmara de Acrelândia \(AC\): quanto custa e o teto do salário do vereador \| Contas do Poder$/],
      ["inicial", "/", /^Quanto ganha cada deputado, senador e governador \| Contas do Poder$/]]
    .map(([nome, url, re]) => ({ nome: `titulo-${nome}`, url, depois: `(async () => { const f = [], t = document.title, re = ${re.toString()};
      if (!re.test(t)) f.push("título fora do modelo: " + t);
      const html = await (await fetch(location.pathname)).text(), pronto = ((/<title>([^<]*)<\\/title>/.exec(html) || [])[1] || "").replace(/&amp;/g, "&").replace(/&quot;/g, '"');
      if (pronto !== t) f.push("o título do HTML pronto (" + pronto + ") não é o do app (" + t + ")");
      const d = (/<meta name="description" content="([^"]*)"/.exec(html) || [])[1] || ""; if (d.length > 155 || d.length < 40) f.push("descrição com " + d.length + " caracteres: " + d);
      return f; })()` })),
  // campo vsr: ano do governo federal sem viagem nenhuma no Portal. A frase no lugar de R$ 0, no topo, no mês a mês, no texto de compartilhar e no ranking
  ...[["viagens-sem-registro-ano", "2024"], ["viagens-sem-registro-mandato", "leg"]].map(([nome, k]) => ({ nome, acao: true, url: ENDERECOS["exe-3116237"] ? `/${ENDERECOS["exe-3116237"]}?periodo=${k}` : null,
    simular: simularCampo("exe-3116237", "dados.json", (p) => { p.vsr = ["2024"]; }),
    depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const f = [], limpo = (s) => (s || "").replace(/\\u00a0/g, " "), t = limpo((document.querySelector("#app") || document.body).textContent);
      if (!/O Portal da Transparência não traz viagens em nome de Lula em 2024\\./.test(t)) f.push("falta a frase das viagens");
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join("\\n");
      if (!/não traz viagens em nome de Lula em 2024/.test(zap)) f.push("o texto de compartilhar: " + zap);
      if (${k === "2024"} && /viagens oficiais: R\\$ 0/i.test(t + zap)) f.push("ainda diz R$ 0");
      return f; })()` })),
  { nome: "ranking-sem-exercicio", url: "/", acao: true, depois: `(async () => {
      const esp = (ms) => new Promise((r) => setTimeout(r, ms));
      await esp(1500);
      [...document.querySelectorAll("#ranking .grupo-pilulas button")].find((b) => b.textContent === "Senadores").click(); await esp(800);
      const s = document.querySelector("#ranking select#periodo-rank"); s.value = "2025"; s.dispatchEvent(new Event("change")); await esp(800);
      const todos = [...document.querySelectorAll("#ranking button")].find((b) => /^Ver a lista completa/.test(b.textContent)); if (todos) todos.click(); await esp(500);
      const nomes = [...document.querySelectorAll("#ranking a.rank")].map((a) => a.textContent);
      return nomes.length > 30 && !nomes.some((n) => /Carlos Fávaro|Camilo Santana/.test(n)) ? [] : ["ranking do Senado: " + nomes.length + " " + nomes.filter((n) => /Fávaro|Camilo/.test(n))]; })()` },
  { nome: "ranking-grupo-sem-gastos", url: "/", acao: true, depois: `(async () => {
      const esp = (ms) => new Promise((r) => setTimeout(r, ms));
      await esp(1500);
      [...document.querySelectorAll("#ranking .grupo-pilulas button")].find((b) => b.textContent === "Deputados estaduais").click(); await esp(1500);
      const u = document.querySelector("#ranking #cidade-rank"); u.value = [...u.options].find((o) => /Alagoas|\bAL\b/.test(o.textContent + " " + o.value)).value; u.dispatchEvent(new Event("change")); await esp(1500);
      const r = document.querySelector("#ranking"), t = r.textContent, f = [];
      if (!/não traz os gastos do mandato de ninguém deste grupo/.test(t)) f.push("falta o porquê: " + t.slice(0, 500));
      if ([...r.querySelectorAll("button, option")].some((b) => /^Custo/.test(b.textContent))) f.push("o custo continua oferecido");
      if (!r.querySelector("a.rank")) f.push("sem lista");
      return f; })()` },
  // Câmara do Rio: período sem salário achado na folha não é R$ 0. Sem gasto, com gasto, e só alguns meses do ano
  ...[["rio-sem-contracheque", { m: 2, mg: 0, mc: 2, g: 0, c: 0, cats: {} }, "—"],
    ["rio-sem-contracheque-com-gasto", { m: 5, mg: 0, mc: 5, g: 0, c: 29550, cats: { verba_gabinete: 29550 } }, "R\\$ 5\\.910"],
    ["rio-sem-contracheque-mes-zerado", { m: 0, mg: 0, mc: 0, g: 0, c: 5964, cats: {} }, null]].map(([nome, per, valor]) => ({ nome, acao: true, url: ENDERECOS[RIO] ? `/${ENDERECOS[RIO]}?periodo=2025` : null,
    simular: simularCampo(RIO, "camaras.json", (p) => { Object.assign(p.per["2025"], per); p.g = "Vereadora"; }),
    depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const f = [], limpo = (s) => (s || "").replace(/\u00a0/g, " "), c = limpo((document.querySelector("#contracheque") || {}).textContent);
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join(" ");
      if (/não houve salário/.test(c)) f.push("ainda diz que não houve salário");
      if (/R\\$ 0(?![,.\\d])|0,0 salários/.test(c + " " + zap)) f.push("R$ 0 na página: " + (c + zap).slice(0, 500));
      if (${JSON.stringify(nome)} === "rio-sem-contracheque-alguns-meses") { if (!/Em 2 meses, ela ficou só parte do mês no cargo, e não achamos o contracheque: esses meses ficam fora do total e da média\./.test(c)) f.push("falta a frase: " + c.slice(0, 600)); return f; }
      if (${per.m === 0}) return f;
      const v = (document.querySelector("#contracheque .resumo-valor") || {}).textContent || "";
      if (!new RegExp("^" + ${JSON.stringify(valor || "—")}).test(limpo(v))) f.push("o número do topo: " + v);
      if (/Custo total|salários mínimos/.test(c)) f.push("custo total ou salários mínimos no período sem contracheque");
      if (!/não achamos o contracheque/i.test(zap)) f.push("o texto de compartilhar: " + zap);
      return f; })()` })),
  // Recife com a verba de 2026 parada: o salário não passa por custo; no mandato, a frase diz até quando vai a média. Manaus: meses sem a verba fora da média
  ...[["recife-2026-sem-verba", "ver-2611606-174", "2026", [/Vai para o bolso por mês em 2026/, /não publicados/, /Recebe o mesmo que|Recebe (mais|menos) que|É quem (mais|menos) recebe/], [/Custo total por mês|R\$ 0(?![,.\d])|Custa o mesmo/], [/Recebe: \*/]],
    ["recife-mandato-verba-ate", "ver-2611606-174", "leg", [/A média da verba vai até dezembro de 2025\./], [/R\$ 0(?![,.\d])/], [/A média da verba vai até dezembro de 2025/]],
    ["manaus-verba-ate-outubro", "ver-1302603-17", "2026", [/Custo total por mês em 2026/, /ga|R\$ 34\.999/], [/R\$ 0(?![,.\d])/], [/Custo total: \*R\$/]]].map(([nome, id, k, tem, semTem, zapTem]) => ({ nome, acao: true, url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=${k}` : null, depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const f = [], limpo = (s) => (s || "").replace(/\u00a0/g, " "), c = limpo((document.querySelector("#contracheque") || {}).textContent);
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join(" ");
      for (const re of [${tem.join(", ")}]) if (!re.test(c)) f.push("falta " + re + ": " + c.slice(0, 500));
      for (const re of [${semTem.join(", ")}]) if (re.test(c)) f.push("não podia ter " + re + ": " + c.slice(0, 500));
      for (const re of [${zapTem.join(", ")}]) if (!re.test(zap)) f.push("o texto de compartilhar sem " + re + ": " + zap);
      return f; })()` })),
  // o mês que só espera o vale não é mês sem contracheque: a frase conta os meses com salário 0 na série
  ...[["rio-ano-inteiro", "ver-3304557-390", "2026", null], ["rio-taina-um-mes", (lerDados("camaras.json").p.find((p) => p.n === "Tainá de Paula" && p.cid === 3304557) || {}).id, "2026", /Em 1 mês, ela ficou só parte do mês no cargo, e não achamos o contracheque: esse mês fica fora do total e da média\./],
    ["rio-marcelo-martins", "ver-3304557-391", "2026", /Em 1 mês, ele ficou só parte do mês no cargo, e não achamos o contracheque: esse mês fica fora do total e da média\./]].map(([nome, id, k, frase]) => ({ nome, acao: true, url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=${k}` : null, depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const f = [], t = document.querySelector("#app").textContent.replace(/\\u00a0/g, " "), c = (document.querySelector("#contracheque") || {}).textContent.replace(/\\u00a0/g, " ");
      if (/Custo (total )?por mês[^R]{0,40}R\\$ 0(?![,.\\d])/.test(c)) f.push("custo R$ 0: " + c.slice(0, 500));
      if (${frase ? `!${frase}.test(t)` : "/não achamos o contracheque/.test(c)"}) f.push("a frase do contracheque: " + c.slice(0, 700));
      return f; })()` })),
  // nenhum mês na média, com pagamento na folha: travessão e o que falta publicar
  { nome: "bolso-a-espera", acao: true, url: ENDERECOS["ver-3304557-390"] ? `/${ENDERECOS["ver-3304557-390"]}?periodo=2026` : null,
    simular: simularCampo("ver-3304557-390", "camaras.json", (p) => Object.assign(p.per["2026"], { m: 1, mg: 0, mc: 1, g: 4347, c: 0, gf: 4347, cats: { salario: 4347 }, catsf: { salario: 4347 } })),
    depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const f = [], limpo = (s) => (s || "").replace(/\\u00a0/g, " "), c = limpo((document.querySelector("#contracheque") || {}).textContent);
      const zap = [...document.querySelectorAll('a[href^="https://wa.me/?text="]')].map((a) => limpo(decodeURIComponent(a.href.split("text=")[1]))).join(" ");
      if (/R\\$ 0(?![,.\\d])|0,0 salários|não achamos o contracheque|Custo total/.test(c + " " + zap)) f.push("R$ 0 ou frase errada: " + (c + zap).match(/.{0,200}(R\\$ 0(?![,.\\d])|0,0 salários|não achamos o contracheque|Custo total).{0,100}/)[0]);
      if (!/ainda está sem o vale-alimentação: por isso não há a média por mês\\./.test(c)) f.push("falta o que se espera: " + c.slice(0, 600));
      if (!/ainda está sem o vale-alimentação/.test(zap)) f.push("o texto de compartilhar: " + zap);
      return f; })()` },
  // verba ou equipe num mês sem salário (Douglas Viegas e Ribamar Silva, cota; Dra. Eudócia, equipe): a lista não diz que não exerceu
  ...[["ranking-sem-salario-com-cota", "dep-227433", "2023"], ["ranking-sem-salario-com-equipe", "sen-5906", "2024"]].map(([nome, id, k]) => ({ nome, acao: true, url: ENDERECOS[id] ? `/${ENDERECOS[id]}?periodo=${k}` : null, depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const t = (document.querySelector("#ranking") || {}).textContent || "";
      return /não entra nesta lista \\(menos de/.test(t) && !/não exerceu o mandato/.test(t) ? [] : ["mensagem do ranking: " + t.slice(-400)]; })()` })),
  { nome: "rio-sem-contracheque-alguns-meses", acao: true, url: ENDERECOS["ver-3304557-390"] ? `/${ENDERECOS["ver-3304557-390"]}?periodo=2026` : null,
    simular: (c) => { const t = simularCampo("ver-3304557-390", "camaras.json", (p) => { p.per["2026"].mg -= 2; })(c);
      if (!t || !c.startsWith("/dados/pessoa/")) return t; const d = JSON.parse(t); for (const m of d.t) if (m[0] === 202601 || m[0] === 202602) m[1] = 0; return JSON.stringify(d); },
    depois: `(async () => {
      await new Promise((r) => setTimeout(r, 1500));
      const c = (document.querySelector("#contracheque") || {}).textContent.replace(/\\u00a0/g, " ");
      return /Em 2 meses, ela ficou só parte do mês no cargo, e não achamos o contracheque: esses meses ficam fora do total e da média\\./.test(c) && !/não houve salário/.test(c) ? [] : ["a frase: " + c.slice(0, 700)]; })()` },
  { nome: "cargo-deputados-federais", url: "/deputados-federais", ter: [["#cargo tbody tr", 400]], pagina: [/Quanto ganha e quanto custa cada um dos \d+ deputados federais/, /Salário \(subsídio\): R\$ 46\.366,19/, /Cota parlamentar:/, /Verba de gabinete:/, /Mediana de 2025/],
    semPagina: [/Carregando/, /(?<![0-9])1º de /], depois: `(() => { const f = [], l = [...document.querySelectorAll("#cargo tbody tr")];
      // a ordem é a da primeira tabela (a segunda é de quem não teve o ano completo); quem não tem o custo ("—") vem no fim
      const principal = [...document.querySelector("#cargo table tbody").rows].map((r) => /R/.test(r.cells[1].textContent) ? Number(r.cells[1].textContent.replace(/[^0-9]/g, "")) : -1);
      if (principal.includes(-1) && !/Quem não tem o custo publicado vem no fim da lista/.test(document.querySelector("#cargo").textContent)) f.push("sem a nota de quem não tem o custo");
      if (!/Deputados federais/.test((document.querySelector(".trilha") || {}).textContent || "")) f.push("sem a trilha");
      for (let i = 1; i < principal.length; i++) if (principal[i] > principal[i - 1]) { f.push("fora de ordem na linha " + i); break; }
      if (l.some((r) => !/^\\/[a-z0-9/-]+$/.test((r.querySelector("a") || {}).getAttribute("href") || ""))) f.push("linha sem link para a pessoa");
      if (!/^Salário de deputado federal/.test(document.title)) f.push("o título mudou depois do JavaScript: " + document.title);
      return f; })()` },
  { nome: "cargo-senadores", url: "/senadores", ter: [["#cargo tbody tr", 60]], pagina: [/Quanto ganha e quanto custa cada um dos \d+ senadores/, /Assessores:/] },
  { nome: "cargo-ministros", url: "/ministros", ter: [["#cargo tbody tr", 15]], pagina: [/Quanto ganham o presidente, o vice e os ministros/, /Jetons:/] },
  { nome: "cargo-governadores", url: "/governadores", ter: [["#cargo tbody tr", 27]], pagina: [/Quanto ganha cada um dos 27 governadores/, /Mediana dos 27 estados/],
    depois: `(() => { const f = [], l = [...document.querySelectorAll("#cargo tbody tr")]; if (l.length !== 27) f.push("esperava 27 estados e achei " + l.length);
      if (l.some((r) => !/^\\/governador\\/[a-z]{2}$/.test(r.querySelector("a").getAttribute("href")))) f.push("linha sem link para o estado"); return f; })()` },
  // Assembleia com nomes da lista oficial ainda sem folha nem verba (meta.estados.AP.lista_sem_dados, simulado: entra na rodada de 22/12): a nota não diz só "20 estão no cargo"
  { nome: "assembleia-ap-lista-sem-dados", url: "/deputados-estaduais/ap",
    simular: (c) => { if (c !== "/dados/indice/assembleias.json" && c !== "/dados/assembleias.json") return null; const d = JSON.parse(fs.readFileSync(path.join(PUBLICAR, c.replace(/^\//, "")), "utf8")); d.meta.estados.AP.lista_sem_dados = 4; return JSON.stringify(d); },
    pagina: [/lista de parlamentares em exercício da Assembleia tem 24 nomes para 24 cadeiras\. 4 deles assumiram há pouco e ainda não aparecem nos dados publicados \(verba e folha\); por isso a lista abaixo tem 20/], semPagina: [/deputados estão no cargo/] },
  { nome: "cargo-estaduais-es", url: "/deputados-estaduais/es", pagina: [/Quanto ganham e quanto custam os \d+ deputados estaduais do Espírito Santo/],
    depois: `(() => { const f = [], t = document.title; if (!/^Salário de deputado estadual do Espírito Santo: quanto ganha e quanto custa cada um dos \\d+ \\| Contas do Poder$/.test(t)) f.push("título: " + t);
      if (!/Deputados estaduais do Espírito Santo/.test((document.querySelector(".trilha") || {}).textContent || "")) f.push("sem a trilha");
      if (!document.querySelector("#assembleia") || !document.querySelector("#ranking")) f.push("faltam a seção da Assembleia e o ranking"); return f; })()` },
  // a página do governador não tem mais a lista dos deputados estaduais (só o link), e as seções longas ficam recolhidas, no computador também
  { nome: "governador-curto", url: "/governador/es", pagina: [/Ver os \d+ deputados estaduais/], depois: `(() => { const f = [];
      const a = document.querySelector("#assembleia a.botao"); if (!a || !/^\\/deputados-estaduais\\/es$/.test(a.getAttribute("href"))) f.push("o bloco da Assembleia não leva a /deputados-estaduais/es");
      if (document.querySelector("#assembleia .pessoas-lista")) f.push("a lista dos deputados ainda está na página do governador");
      return f; })()` },
  { nome: "compartilhar-no-cartao", url: primeiro("dep-"), depois: `(() => { const f = [], b = document.querySelector(".conta__resumo .compartilhar-rapido__botao");
      if (!b) return ["sem o botão Compartilhar no cartão do número"]; if (!/Compartilhar/.test(b.textContent)) f.push("rótulo " + b.textContent);
      const n = document.querySelector(".conta__resumo-numero"); if (!n || !n.contains(b)) f.push("o botão não está junto do número");
      if (!document.querySelector(".trilha a[href='/deputados-federais']")) f.push("sem a trilha com o link da lista");
      return f; })()` },
  { nome: "compartilhar-governador-e-cidade", url: "/cidade/sao-paulo-sp", depois: `(() => { const f = [];
      if (!document.querySelector("#cidade .compartilhar-rapido__botao")) f.push("sem o botão Compartilhar na cidade");
      if (document.querySelector("#resumo") && document.querySelector("#resumo > details.recolher:not([open]) .compartilhar-img") === null && !document.querySelector("#resumo > details.recolher[open]")) f.push("a imagem para compartilhar tinha de estar numa seção recolhida");
      return f; })()` },
  { nome: "rodape-por-largura", url: "/sobre", depois: `(() => { const f = [], vis = (e) => getComputedStyle(e).display !== "none", cel = innerWidth <= 760;
      const l = document.querySelector(".rodape__links"), longos = [...document.querySelectorAll(".rodape__longo")];
      if (!l || longos.length !== 4) return ["rodapé sem as duas versões"];
      if (vis(l) !== cel) f.push("os links curtos " + (cel ? "tinham de aparecer" : "não podiam aparecer") + " com " + innerWidth + " px");
      if (longos.some((e) => vis(e) === cel)) f.push("o texto longo do rodapé " + (cel ? "tinha de sumir" : "tinha de aparecer"));
      if (cel && l.querySelectorAll("a").length < 8) f.push("menos de 8 links no rodapé do celular"); return f; })()` },
  { nome: "busca-sem-resultado-leva-a-cidade", acao: true, url: "/", depois: `(async () => { const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      document.querySelector("#abrir-busca").click(); await esp(300); const campo = document.querySelector("#busca-topo"); campo.focus(); await esp(1500);
      campo.value = "zzqxkj nome que nao existe"; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(600);
      const v = document.querySelector(".busca-vazia"); if (!v || v.hidden) return ["não apareceu o recado da busca sem resultado"];
      if (!/Não temos esse nome\\. Vereadores e prefeitos fora das capitais aparecem na página da cidade:/.test(v.textContent)) f.push("texto do recado: " + v.textContent);
      const c = v.querySelector("input"); if (!c) return f.concat(["sem o campo de cidade"]);
      c.dispatchEvent(new MouseEvent("click", { bubbles: true })); c.focus(); await esp(200); if (v.hidden) f.push("clicar no campo de cidade fechou o painel");
      c.value = "Campinas"; c.dispatchEvent(new Event("input", { bubbles: true })); await esp(300);
      const b = v.querySelector(".sugestao"); if (!b || !/Campinas/.test(b.textContent)) f.push("o campo de cidade não achou Campinas");
      campo.value = "prefeita de campinas"; campo.dispatchEvent(new Event("input", { bubbles: true })); await esp(500);
      if (![...document.querySelectorAll("#sugestoes-topo .sugestao--cidade")].some((x) => /Campinas/.test(x.textContent))) f.push("\\"prefeita de campinas\\" não achou a cidade");
      return f; })()` },
  // ---- correções da revisão (30/11/2026)
  { nome: "cargo-pular-conteudo-nao-recarrega", url: "/deputados-federais", acao: true, depois: `(async () => { const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      window.__marca = 1; const a = document.querySelector("a.pular"); if (!a) return ["sem o link Pular para o conteúdo"];
      a.click(); await esp(600); location.hash = "#cargo"; await esp(600); history.back(); await esp(800);
      if (window.__marca !== 1) f.push("o # (Pular para o conteúdo, âncora, voltar) recarregou a página por cargo"); return f; })()` },
  { nome: "estaduais-titulo-na-navegacao", url: "/deputados-estaduais/es", acao: true, depois: `(async () => { const f = [], esp = (ms) => new Promise((r) => setTimeout(r, ms));
      const a = document.createElement("a"); a.href = "/deputados-estaduais/rj"; a.textContent = "rj"; document.body.append(a); a.click(); a.remove(); await esp(2500);
      if (location.pathname !== "/deputados-estaduais/rj") return ["não foi para /deputados-estaduais/rj: " + location.pathname];
      const html = await (await fetch(location.pathname)).text(), pronto = ((/<title>([^<]*)<\\/title>/.exec(html) || [])[1] || "").replace(/&amp;/g, "&");
      if (document.title !== pronto) f.push("título do app (" + document.title + ") diferente do HTML pronto (" + pronto + ")"); if (/Espírito/.test(document.title)) f.push("ficou o título de ES"); return f; })()` },
  { nome: "trilha-termina-na-pessoa", url: primeiro("dep-"), depois: `(() => { const f = [], li = [...document.querySelectorAll(".trilha li")], u = li[li.length - 1];
      if (!u || u.getAttribute("aria-current") !== "page" || u.querySelector("a")) f.push("o último item da trilha tem de ser a pessoa, sem link e com aria-current");
      if (li.filter((x) => x.getAttribute("aria-current")).length !== 1) f.push("só um item pode ter aria-current");
      if (u && !document.querySelector("h1").textContent.includes(u.textContent.trim())) f.push("o último item (" + u.textContent + ") não é o nome da página"); return f; })()` },
  { nome: "titulo-sem-lugar-em-dobro", url: "/mauro-mendes", depois: `(() => { const t = document.title, f = [];
      if (/(d[eoa]s? [A-ZÀ-Ú][\\wÀ-ú ]+?) \\1\\b/.test(t)) f.push("lugar em dobro no título: " + t); if (/undefined|null/.test(t)) f.push("título com undefined: " + t); return f; })()` },
].filter((p) => p.url);

const TODOS_PERFIS = [
  { nome: "celular-claro", largura: 390, altura: 844, mobile: true, escala: 2, tema: "light" },
  { nome: "computador-escuro", largura: 1280, altura: 800, mobile: false, escala: 1, tema: "dark" },
  { nome: "celular-escuro", largura: 390, altura: 844, mobile: true, escala: 2, tema: "dark" },
  { nome: "computador-claro", largura: 1280, altura: 800, mobile: false, escala: 1, tema: "light" },
];
const PERFIS = arg("perfis") ? String(arg("perfis")).split(",").map((n) => TODOS_PERFIS.find((p) => p.nome === n) || (console.error(`Erro: perfil desconhecido: ${n}. Perfis: ${TODOS_PERFIS.map((p) => p.nome).join(", ")}`), process.exit(2)))
  : arg("completo") ? TODOS_PERFIS : TODOS_PERFIS.slice(0, 2);
// Modo rápido: a suíte completa passou de 60 minutos (mais de 90 tipos de página em 4 perfis). No meio do trabalho, --rapido roda uma página de cada
// tipo e --mudou acrescenta as páginas dos assuntos que o git diff toca. GRUPOS: quando o diff (as linhas mudadas, ou o nome do arquivo) casa com
// "quando", entram as páginas de teste cujo nome casa com "paginas". Assunto novo no site = uma linha aqui.
const RAPIDO = ["inicio", "balanco", "deputado-federal", "senador", "ministro", "governador", "estado", "cidade-capital", "cidade-interior", "atualizacao", "judiciario", "indice", "dados-abertos", "sobre", "correcoes", "deputado-topo-1080"];
const PESSOAS_TOPO = "topo|deputado|senador|ministro|governador|prefeitura|vereador|judiciario-pessoa";
const GRUPOS = [
  { nome: "topo do contracheque", quando: /conta__resumo|resumoTopo|faixaPosicao|posicao-faixa|resumo-valor|conta__topo/, paginas: new RegExp(PESSOAS_TOPO) },
  { nome: "ajuda de custo e comparações", quando: /unicosDe|UNICOS|mesesDoUnico|comoUnico|somaUnicos|textoUnico|function resumo\(|function colegas|function posicao|secRanking|secComparar/, paginas: /ajuda|topo|deputado-federal|senador|ministro/ },
  { nome: "menu das seções", quando: /navSecoes|secoes-caixa|\.secoes\b/, paginas: /topo|deputado-federal|senador|cidade|estado|inicio/ },
  { nome: "presença e projetos", quando: /secAtividade|carregarAtividade|\bATIV\b|atividade\.json/, paginas: /atividade/ },
  { nome: "bens declarados", quando: /secBens|BENS\b|bens\.json|bens-interior/, paginas: /bens/ },
  { nome: "atualização, rodada e congeladas", quando: /blocoRodada|secAtualizacao|situacao\.json|linhaCongelada|avisoReserva|RESERVA\b|congelad/, paginas: /atualizacao|congelada|reserva/ },
  { nome: "cidade e interior", quando: /secCidade|vereadoresInterior|secPrefeitura|vereadoresCargo|carregarInterior|carregarCargo|interior/, paginas: /^cidade|reserva|bens-cidade/ },
  { nome: "governador e estado", quando: /secGovernador|notasGov|blocoTJ|otDe|secViagensG|governadores\.json/, paginas: /governador|estado|rj-/ },
  { nome: "judiciário", quando: /secJudiciario|notasJud|judiciario\.json/, paginas: /judiciario/ },
  { nome: "busca sem resultado e busca tolerante", quando: /termoMedivel|medirBuscaVazia|enviarBuscaVazia|busca_sem_resultado|BUSCA-INICIO|encontrarGov|encontrarCidades|termosBusca/, paginas: /^busca-/ },
  { nome: "capitais sem verba, com verba atrasada, com mês faltando ou sem a verba lida (João Pessoa, Teresina, Vitória, Cuiabá, São Luís, Aracaju)", quando: /Rio Branco|Porto Velho|pagamento_unico|notasUnico|unicoNome|mesesOficiaisJ|meses_oficiais|verbaPendente|verbaNaoLida|verba_ate|verba_sem|sem_verba|semVerbaCasa|João Pessoa|Teresina|Vitória|Cuiabá|São Luís|Aracaju/, paginas: /joao-pessoa|teresina|vitoria|cuiaba|sao-luis|aracaju|rio-branco|porto-velho|pagamento-unico|stm-meses-oficiais|stm-set-2026/ },
  { nome: "balanço", quando: /secBalanco|balanco|balPontos|chamadaBalanco|linkBalancoPerfil/i, paginas: /^balanco/ },
  { nome: "índice de transparência", quando: /secIndice|indice_transparencia/, paginas: /indice/ },
  { nome: "sobre, imprensa e dados abertos", quando: /secSobre|sobre\.json|secImprensa|imprensa|secDadosAbertos|manifesto/, paginas: /sobre|imprensa|dados-abertos/ },
  { nome: "descobrir os representantes", quando: /abrirGuia|listaGuia|guia__/, paginas: /descobrir|inicio/ },
  { nome: "carregamento de arquivo que falta", quando: /\bfalhou\b|lerJSON|carregando/i, paginas: /arquivo-ausente|arquivo-quebrado/ },
];
function paginasDoRapido() {
  const nomes = new Set(RAPIDO), motivos = [];
  const git = (args) => spawnSync("git", args, { cwd: RAIZ, encoding: "utf8" }).stdout || "";
  // só o que é do site (o próprio teste não conta: ele cita todos os assuntos)
  const alvo = ["site", "publicacao", ":(exclude)publicacao/testes", ":(exclude)site/dados", ":(exclude)site/fotos", ":(exclude)Claude outputs"];
  const arquivos = [...git(["diff", "--name-only", "HEAD", "--", ...alvo]).split("\n"), ...git(["ls-files", "--others", "--exclude-standard", "--", ...alvo]).split("\n")].filter(Boolean);
  const diff = git(["diff", "HEAD", "-U0", "--", ...alvo]).split("\n").filter((l) => /^[+-][^+-]/.test(l)).join("\n") + "\n" + arquivos.join("\n");
  for (const g of GRUPOS) {
    if (!g.quando.test(diff)) continue;
    const achadas = PAGINAS.filter((p) => g.paginas.test(p.nome)).map((p) => p.nome);
    achadas.forEach((n) => nomes.add(n));
    motivos.push(`${g.nome} (${achadas.length})`);
  }
  // uma página nova ou mudada no próprio teste entra sempre
  const mudadaNoTeste = git(["diff", "HEAD", "-U0", "--", "publicacao/testes/rodar.mjs"]).split("\n").filter((l) => /^\+\s*\{ nome: "/.test(l)).map((l) => (/nome: "([^"]+)"/.exec(l) || [])[1]).filter((n) => n && PAGINAS.some((p) => p.nome === n));
  mudadaNoTeste.forEach((n) => nomes.add(n));
  if (mudadaNoTeste.length) motivos.push(`páginas novas no teste (${mudadaNoTeste.length})`);
  if (/publicacao\/gerar\.mjs|UNICOS|resumo\(/.test(diff)) motivos.push("rode também node publicacao/testes/regras.mjs (concordância entre o HTML pronto e a página)");
  return { nomes: [...nomes].filter((n) => PAGINAS.some((p) => p.nome === n)), motivos };
}
const LIMITE_CLS = 0.1;

// o que roda antes de qualquer script da página: mede o CLS e o LCP
const INICIO = `(() => {
  window.__m = { cls: 0, lcp: 0 };
  try { new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__m.cls += e.value; }).observe({ type: "layout-shift", buffered: true }); } catch (e) {}
  try { new PerformanceObserver((l) => { for (const e of l.getEntries()) window.__m.lcp = e.startTime; }).observe({ type: "largest-contentful-paint", buffered: true }); } catch (e) {}
})();`;

// ------------------------------------------------------------------ uma página, num perfil
async function testar(nav, base, pg, perfil, axe, capturas) {
  const falhas = [], avisos = [];
  const t0 = Date.now();
  const pagina = await nav.novaPagina();
  const { cmd, eventos, avaliar } = pagina;
  const local = new URL(base).host;
  let abertas = 0, ultimaAtividade = Date.now();
  const externos = new Set(), meus = new Set(), pedidosPorCaminho = new Map();
  const parar = eventos((metodo, p) => {
    if (metodo === "Runtime.exceptionThrown") {
      const d = p.exceptionDetails; falhas.push(`exceção: ${(d.exception && d.exception.description) || d.text}`.split("\n")[0].slice(0, 200));
    } else if (metodo === "Runtime.consoleAPICalled" && (p.type === "error" || p.type === "assert")) {
      const t = p.args.map((a) => a.value ?? a.description ?? "").join(" ");
      if (!/ERR_BLOCKED_BY_CLIENT/.test(t)) falhas.push(`console.error: ${t.slice(0, 200)}`);
    } else if (metodo === "Log.entryAdded" && p.entry.level === "error") {
      let host = ""; try { host = new URL(p.entry.url).host; } catch { /* sem endereço */ }
      if (host && host !== local) return; // arquivo de fora, que o teste bloqueia
      let caminhoLog = ""; try { caminhoLog = new URL(p.entry.url).pathname; } catch { /* sem endereço */ }
      if (caminhoLog && (pg.falhasEsperadas || []).includes(caminhoLog)) return; // o navegador registra o 404 do arquivo que o teste faz faltar
      if (!/ERR_BLOCKED_BY_CLIENT/.test(p.entry.text)) falhas.push(`registro: ${p.entry.text} ${p.entry.url || ""}`.slice(0, 200));
    } else if (metodo === "Network.requestWillBeSent") {
      // só os pedidos ao próprio site contam para "a rede ficou quieta" (os de fora, como os do Google Analytics, são bloqueados)
      let h = ""; try { h = new URL(p.request.url).host; } catch { /* sem endereço */ }
      if (h === local) { meus.add(p.requestId); abertas++; ultimaAtividade = Date.now(); }
    } else if (metodo === "Network.loadingFinished" || metodo === "Network.loadingFailed") {
      if (meus.delete(p.requestId)) { abertas = Math.max(0, abertas - 1); ultimaAtividade = Date.now(); }
    } else if (metodo === "Network.responseReceived") {
      const r = p.response, h = new URL(r.url).host;
      const caminho = new URL(r.url).pathname;
      if (h === local && r.status >= 400 && (pg.falhasEsperadas || []).includes(caminho)) { /* o teste simula este arquivo ausente */ }
      else if (h === local && r.status >= 400) falhas.push(`arquivo não carregou (${r.status}): ${caminho}`);
      // o servidor local (como o Cloudflare Pages) devolve a página inicial para o que não existe: um .json que veio como HTML é arquivo que falta
      else if (h === local && /\.(json|js|css|webp|png|svg)$/.test(caminho) && /text\/html/.test(r.mimeType || "")) falhas.push(`arquivo que não existe (veio uma página HTML): ${caminho}`);
    } else if (metodo === "Fetch.requestPaused") {
      const h = new URL(p.request.url).host;
      const caminhoP = h === local ? new URL(p.request.url).pathname : "";
      if (h === local) pedidosPorCaminho.set(caminhoP, (pedidosPorCaminho.get(caminhoP) || 0) + 1);
      const simulado = h === local && pg.simular ? pg.simular(caminhoP) : null;
      // simular() devolve o texto do arquivo (resposta 200) ou { status, corpo, tipo }, para simular o arquivo ausente (404) ou quebrado (tipo: quando é uma página)
      if (simulado) cmd("Fetch.fulfillRequest", { requestId: p.requestId, responseCode: typeof simulado === "object" ? simulado.status : 200, responseHeaders: [{ name: "Content-Type", value: (typeof simulado === "object" && simulado.tipo) || "application/json" }], body: Buffer.from(typeof simulado === "object" ? simulado.corpo || "" : simulado).toString("base64") }).catch(() => {});
      else if (h === local || /^(data|blob):/.test(p.request.url)) cmd("Fetch.continueRequest", { requestId: p.requestId }).catch(() => {});
      else { externos.add(h); cmd("Fetch.failRequest", { requestId: p.requestId, errorReason: "BlockedByClient" }).catch(() => {}); }
    }
  });
  try {
    await Promise.all([cmd("Page.enable"), cmd("Runtime.enable"), cmd("Log.enable"), cmd("Network.enable")]);
    // nada de fora: o teste não pode contar visita no Google Analytics nem depender de internet
    await cmd("Fetch.enable", { patterns: [{ urlPattern: "*" }] });
    await cmd("Emulation.setDeviceMetricsOverride", { width: pg.largura && !perfil.mobile ? pg.largura : perfil.largura, height: perfil.altura, deviceScaleFactor: perfil.escala, mobile: perfil.mobile });
    await cmd("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: perfil.tema }] });
    await cmd("Page.addScriptToEvaluateOnNewDocument", { source: INICIO });
    // relógio do navegador (pg.relogio, uma data ISO com fuso): só o Date muda, como se fosse aquele instante (a troca da posse lê a data do navegador)
    if (pg.relogio) await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => { const D = Date, desvio = ${new Date(pg.relogio).getTime()} - D.now(); class DataFalsa extends D { constructor(...a) { if (a.length) super(...a); else super(D.now() + desvio); } static now() { return D.now() + desvio; } } globalThis.Date = DataFalsa; })();` });
    if (pg.metas) { // a <meta> que o gerar.mjs poria se os arquivos existissem (entra assim que o <head> existe, antes do app)
      await cmd("Page.addScriptToEvaluateOnNewDocument", { source: `(() => { const metas = ${JSON.stringify(Object.entries(pg.metas))}; const poe = () => { if (!document.head) return false;
        for (const [n, c] of metas) { const m = document.createElement("meta"); m.name = n; m.content = c; document.head.append(m); } return true; };
        if (!poe()) { const o = new MutationObserver(() => { if (poe()) o.disconnect(); }); o.observe(document, { childList: true, subtree: true }); } })();` });
    }
    const carregou = new Promise((ok) => { const f = eventos((m) => { if (m === "Page.loadEventFired") { f(); ok(); } }); });
    await cmd("Page.navigate", { url: base + pg.url });
    let relogio;
    await Promise.race([carregou, new Promise((_, erro) => { relogio = setTimeout(() => erro(new Error("a página não terminou de carregar em 30 s")), 30000); })]).finally(() => clearTimeout(relogio));

    // espera a página terminar: a rede quieta por meio segundo e o "Carregando…" fora
    const limite = Date.now() + 25000;
    for (;;) {
      const pronta = abertas === 0 && Date.now() - ultimaAtividade > 500
        && await avaliar(`!document.querySelector(".carregando") && document.querySelector("#app") && document.querySelector("#app").children.length > 0`);
      if (process.env.DEPURAR) console.log(`   [${((Date.now() - t0) / 1000).toFixed(1)} s] abertas=${abertas} quieta há ${Date.now() - ultimaAtividade} ms`);
      if (pronta) break;
      if (Date.now() > limite) { falhas.push(`a página não terminou de carregar em 25 s (${abertas} pedidos abertos)`); break; }
      await espera(150);
    }
    // desce até o fim e volta: o que carrega com a rolagem também conta no CLS
    if (!pg.semRolar) { // (semRolar: a página que confere o que NÃO foi baixado antes de alguém chegar perto do ranking)
      await avaliar(`window.scrollTo(0, document.documentElement.scrollHeight)`); await espera(600);
      await avaliar(`window.scrollTo(0, 0)`); await espera(400);
    }

    // limite de pedidos por arquivo (pg.maxPedidos): arquivo que falta não pode ser pedido sem fim (já houve ciclo: a seção se recriava e pedia de novo)
    if (pg.maxPedidos) await espera(1500); // dá tempo de um ciclo se mostrar (só nas páginas que conferem o número de pedidos)
    for (const [arq, max] of Object.entries(pg.maxPedidos || {})) { const n = pedidosPorCaminho.get(arq) || 0; if (n > max) falhas.push(`${arq} foi pedido ${n} vezes (o limite é ${max}): ciclo de pedidos?`); }
    // blocos recolhidos no celular (details.recolher): abrem para o teste ler o texto; o pulo de layout de abrir não conta no CLS
    const cls0 = await avaliar(`window.__m.cls`);
    await avaliar(`document.querySelectorAll("details.recolher, details.balanco-ressalvas, details.bens-pessoa").forEach((d) => { d.open = true; })`); await espera(500);
    await avaliar(`window.__m.cls = ${Number(cls0) || 0}`);
    // pg.acao: o teste clica e digita (a pessoa teria dado um clique, o que não conta como pulo de layout); o CLS de antes fica
    const clsAntes = pg.acao ? Number(await avaliar(`window.__m.cls`)) || 0 : null;
    if (pg.depois) (await avaliar(pg.depois)).forEach((x) => falhas.push(x));
    if (pg.acao) { await espera(700); await avaliar(`window.__m.cls = ${clsAntes}`); }
    const m = await avaliar(`(() => {
      const visivel = (e) => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
      return { cls: window.__m.cls, lcp: window.__m.lcp, titulo: document.title, h1: [...document.querySelectorAll("h1")].filter(visivel).length,
        cookies: document.cookie, letras: [...document.fonts].filter((f) => f.status === "loaded").length, sobra: document.documentElement.scrollWidth - document.documentElement.clientWidth, carregando: !!document.querySelector(".carregando"),
        contagens: ${JSON.stringify((pg.ter || []).map(([s]) => s))}.map((s) => document.querySelectorAll(s).length),
        textoCidade: [...document.querySelectorAll("#cidade, #prefeitura")].map((e) => e.innerText).join("\\n"),
        textoPagina: (document.querySelector("#app") || {}).innerText || "", textoBens: (document.querySelector("#bens") || {}).innerText || "", textoContracheque: (document.querySelector("#contracheque") || {}).innerText || "", textoAtividade: (document.querySelector("#atividade") || {}).innerText || "",
        // o retângulo escuro do topo (proposta B, ver resumoTopo no app.js): o número e a divisão que o explica; o contexto (salários mínimos,
        // selo, posição); a nota no pé, ligada ao número por um asterisco; "Página oficial" na linha do cargo; sem canto vazio
        topo: (() => { const c = document.querySelector("#contracheque .conta__resumo"); if (!c || !c.querySelector(".resumo-valor") || c.querySelector(".conta__resumo-principal")) return null; // sem o contracheque: um número só, sem a coluna do contexto
          const R = (e) => e.getBoundingClientRect(), num = c.querySelector(".conta__resumo-numero"), ctx = c.querySelector(".conta__resumo-contexto"), origem = c.querySelector(".conta__resumo-origem"),
            valor = c.querySelector(".resumo-valor"), nota = c.querySelector(".conta__resumo-nota"), oficial = document.querySelector("#contracheque .conta__oficial");
          const duas = !!num && !!ctx && getComputedStyle(c).gridTemplateAreas !== "none";
          const ultimo = (e) => { const f = [...e.children].filter((x) => x.getBoundingClientRect().height); return f.length ? R(f[f.length - 1]).bottom : R(e).top; };
          return { numeroOk: !!num && num.contains(valor) && !!origem && num.contains(origem) && !!origem.querySelector(".resumo-divisao"),
            contextoOk: !!ctx && !!ctx.querySelector(".resumo-sm") && /salários mínimos por mês/.test(ctx.querySelector(".resumo-sm").textContent),
            origemSoDivisao: !!origem && !origem.querySelector(".resumo-sm, .selo-comp, .posicao-faixa, .conta__resumo-nota, .resumo-valor"),
            ordem: !!num && !!ctx && !!(num.compareDocumentPosition(ctx) & Node.DOCUMENT_POSITION_FOLLOWING) && (!nota || !!(ctx.compareDocumentPosition(nota) & Node.DOCUMENT_POSITION_FOLLOWING)),
            sinalOk: !nota || !!valor.querySelector(".resumo-sinal"), semNotaSemSinal: !!nota || !valor.querySelector(".resumo-sinal"),
            oficialNaLinha: !oficial || !!oficial.closest(".conta__sub"), duas,
            topoCtx: duas ? Math.round(R(ctx).top - R(num).top) : 0, sobraCtx: duas ? Math.round(ultimo(ctx) - ultimo(num)) : 0, sobrepoe: duas && R(valor).right > R(ctx).left + 1,
            fioEsq: duas ? R(ctx).left >= R(num).right : true, notaNoPe: !nota || !duas || R(nota).top >= Math.max(R(num).bottom, R(ctx).bottom) - 1,
            sobraH: [...c.querySelectorAll("*")].filter((e) => e.getBoundingClientRect().width && (R(e).right > R(c).right + 1 || R(e).left < R(c).left - 1)).length }; })(),
        // a lista das seções: uma linha só (os botões com o mesmo topo); se não cabe, rola e a caixa avisa onde há mais (data-mais)
        menu: (() => { const nav = document.querySelector("#secoes"), bs = nav ? [...nav.querySelectorAll("button")] : []; if (!bs.length) return null;
          const caixa = nav.parentElement; return { linhas: new Set(bs.map((b) => Math.round(b.getBoundingClientRect().top))).size, rola: nav.scrollWidth > nav.clientWidth + 1, mais: caixa.dataset.mais || "", esq: nav.scrollLeft > 4 }; })() };
    })()`);
    if (!/Contas do Poder/.test(m.titulo)) falhas.push(`título sem "Contas do Poder": "${m.titulo}"`);
    if (m.h1 !== 1) falhas.push(`${m.h1} títulos h1 visíveis (deve ser 1)`);
    if (m.carregando) falhas.push('o "Carregando…" continua na tela');
    if (m.cookies) falhas.push(`o site criou cookies (a página /sobre diz que não usa cookies próprios): ${m.cookies.slice(0, 80)}`);
    if (m.sobra > 1) falhas.push(`rolagem horizontal: a página é ${m.sobra} px mais larga que a tela`);
    (pg.ter || []).forEach(([sel, minimo], i) => { if (m.contagens[i] < minimo) falhas.push(`esperava ${minimo} de "${sel}" e achei ${m.contagens[i]}`); });
    (pg.texto || []).forEach((re) => { if (!re.test(m.textoCidade)) falhas.push(`o texto da cidade não tem ${re}`); });
    (pg.sem || []).forEach((re) => { if (re.test(m.textoCidade)) falhas.push(`o texto da cidade não podia ter ${re}`); });
    (pg.atividade || []).forEach((re) => { if (!re.test(m.textoAtividade)) falhas.push(`a seção de presença e projetos não tem ${re}`); });
    (pg.semAtividade || []).forEach((re) => { if (re.test(m.textoAtividade)) falhas.push(`a seção de presença e projetos não podia ter ${re}`); });
    (pg.pagina || []).forEach((re) => { if (!re.test(m.textoPagina)) falhas.push(`a página não tem ${re}`); });
    (pg.semPagina || []).forEach((re) => { if (re.test(m.textoPagina)) falhas.push(`a página não podia ter ${re}`); });
    (pg.semBens || []).forEach((re) => { if (re.test(m.textoBens)) falhas.push(`o bloco de bens não podia ter ${re}`); });
    (pg.contem || []).forEach((re) => { if (!re.test(m.textoContracheque)) falhas.push(`o contracheque não tem ${re}`); });
    (pg.semContem || []).forEach((re) => { if (re.test(m.textoContracheque)) falhas.push(`o contracheque não podia ter ${re}`); });
    if (m.topo) {
      if (!m.topo.numeroOk) falhas.push("no topo escuro, o número e a divisão bolso/gastos têm de estar juntos (conta__resumo-numero)");
      if (!m.topo.contextoOk && !pg.semSalarioMinimo) falhas.push('no topo escuro, o contexto tem de trazer "Equivale a N salários mínimos por mês" (conta__resumo-contexto)');
      if (!m.topo.origemSoDivisao) falhas.push("no topo escuro, a divisão bolso e gastos não pode levar o que é do contexto (salários mínimos, selo, posição, nota)");
      if (!m.topo.ordem) falhas.push("no topo escuro, a ordem tem de ser número, contexto e, por último, a nota");
      if (!m.topo.sinalOk) falhas.push("a nota do topo não está ligada ao número por um asterisco");
      if (!m.topo.semNotaSemSinal) falhas.push("há um asterisco no número do topo sem nota");
      if (!m.topo.oficialNaLinha) falhas.push('o link "Página oficial" tem de ficar na linha do cargo (conta__sub)');
      if (m.topo.duas && Math.abs(m.topo.topoCtx) > 2) falhas.push(`no computador, o contexto não começa na altura do número (${m.topo.topoCtx}px)`);
      if (m.topo.duas && !m.topo.fioEsq) falhas.push("no computador, o contexto tem de ficar à direita do número");
      if (m.topo.duas && m.topo.sobraCtx > 40) falhas.push(`no computador, o contexto passa ${m.topo.sobraCtx}px do fim do número: canto vazio embaixo do número`);
      if (m.topo.sobrepoe) falhas.push("o número grande passa por cima do contexto");
      if (!m.topo.notaNoPe) falhas.push("a nota do topo tem de ficar no pé, abaixo do número e do contexto");
      if (m.topo.sobraH) falhas.push(`${m.topo.sobraH} elementos do topo escuro passam da borda`);
    }
    if (m.menu) {
      if (m.menu.linhas > 1) falhas.push(`o menu das seções ficou em ${m.menu.linhas} linhas (tem de ser uma só, com rolagem para o lado)`);
      if (m.menu.rola && !/dir/.test(m.menu.mais) && !m.menu.esq) falhas.push("o menu das seções rola para o lado mas não avisa que há mais (data-mais)");
    }
    if (pg.url.startsWith("/cidade/")) {
      // o parágrafo em destaque vai pronto no HTML (gerar.mjs, destaqueCidade) para a primeira pintura: tem de ser igual ao do app.js
      try {
        const html = await (await fetch(base + pg.url)).text();
        const pronto = ((/<p class="destaque">([^<]*)<\/p>/.exec(html) || [])[1] || "").replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"');
        const vivo = await avaliar(`(document.querySelector("#cidade p.destaque") || {}).textContent || ""`);
        if (pronto !== vivo) falhas.push(`o destaque pronto no HTML difere do do app.js: "${pronto.slice(0, 90)}" x "${vivo.slice(0, 90)}"`);
      } catch (e) { falhas.push(`não consegui conferir o destaque da cidade: ${e.message}`); }
    }
    if (m.cls > LIMITE_CLS) falhas.push(`CLS ${m.cls.toFixed(3)} (o limite é ${LIMITE_CLS})`);
    if ([...externos].some((h) => /googletagmanager|google-analytics/.test(h))) falhas.push("o site pediu o Google Analytics fora da produção (o gtag só pode carregar em contasdopoder.com)");
    if (externos.size) falhas.push(`o site pediu algo de fora (as letras e tudo o mais são do próprio site): ${[...externos].join(", ")}`);
    if (m.letras < 2) falhas.push(`as letras do site não carregaram (${m.letras} arquivos de letra prontos; esperava 2 ou mais)`);

    let violacoes = null;
    if (axe) {
      await avaliar(axe);
      violacoes = await avaliar(`axe.run(document, { resultTypes: ["violations"] }).then((r) => r.violations.map((v) => ({ id: v.id, impacto: v.impact, n: v.nodes.length, alvo: v.nodes[0].target.join(" "), html: v.nodes[0].html.slice(0, 120) })))`);
      violacoes.forEach((v) => falhas.push(`axe ${v.id} (${v.impacto}, ${v.n}): ${v.alvo} ${v.html}`));
    }
    if (capturas) {
      // pg.recorte: só o trecho da página (um seletor), em vez da página inteira
      const alvo = pg.recorte ? await avaliar(`(() => { const e = document.querySelector(${JSON.stringify(pg.recorte)}); if (!e) return null; const b = e.getBoundingClientRect(); return { x: Math.max(0, b.left - 8), y: b.top + scrollY - 8, width: Math.min(innerWidth, b.width + 16), height: b.height + 16, scale: 1 }; })()`) : null;
      const { data } = await cmd("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, ...(alvo ? { clip: alvo } : {}) });
      fs.mkdirSync(capturas, { recursive: true });
      fs.writeFileSync(path.join(capturas, `${pg.nome}-${perfil.nome}.png`), Buffer.from(data, "base64"));
    }
    return { pg, perfil, falhas, cls: m.cls, lcp: m.lcp, axe: violacoes ? violacoes.length : null, externos: [...externos], ms: Date.now() - t0 };
  } catch (e) {
    falhas.push(e.message);
    return { pg, perfil, falhas, cls: null, lcp: null, axe: null, externos: [...externos], ms: Date.now() - t0 };
  } finally {
    parar();
    await pagina.fechar();
  }
}

// ------------------------------------------------------------------ Google Analytics só em produção
// O Chrome do teste leva estes nomes ao servidor local (HOSTS_ANALYTICS, em principal()): o gtag tem de carregar em
// contasdopoder.com e www.contasdopoder.com e em mais nenhum endereço (localhost, prévias do Cloudflare Pages, nomes parecidos).
const HOSTS_ANALYTICS = [["contasdopoder.com", true], ["www.contasdopoder.com", true], ["localhost", false], ["127.0.0.1", false], ["xcontasdopoder.com", false], ["contasdopoder.com.exemplo.com", false]];
const REGRAS_DNS = `--host-resolver-rules=${HOSTS_ANALYTICS.filter(([h]) => /\.com/.test(h)).map(([h]) => `MAP ${h} 127.0.0.1`).join(", ")}`;
async function testarAnalytics(nav, base) {
  const porta = new URL(base).port, resultados = [];
  for (const [host, ligado] of HOSTS_ANALYTICS) {
    const falhas = [], pagina = await nav.novaPagina(), externos = new Set();
    const parar = pagina.eventos((metodo, p) => {
      if (metodo !== "Fetch.requestPaused") return;
      const h = new URL(p.request.url).host;
      if (h.replace(/:\d+$/, "") === host || /^(data|blob):/.test(p.request.url)) pagina.cmd("Fetch.continueRequest", { requestId: p.requestId }).catch(() => {});
      else { externos.add(h); pagina.cmd("Fetch.failRequest", { requestId: p.requestId, errorReason: "BlockedByClient" }).catch(() => {}); }
    });
    try {
      await Promise.all([pagina.cmd("Page.enable"), pagina.cmd("Runtime.enable"), pagina.cmd("Network.enable")]);
      await pagina.cmd("Fetch.enable", { patterns: [{ urlPattern: "*" }] });
      await pagina.cmd("Network.setCacheDisabled", { cacheDisabled: true });
      const carregou = new Promise((ok) => { const f = pagina.eventos((m) => { if (m === "Page.loadEventFired") { f(); ok(); } }); });
      await pagina.cmd("Page.navigate", { url: `http://${host}:${porta}/` });
      await carregou; await espera(2500);
      const r = await pagina.avaliar(`({ gtag: typeof gtag, camadas: (window.dataLayer || []).map((x) => x[0]), titulo: document.title })`);
      const pediu = externos.has("www.googletagmanager.com");
      if (ligado) {
        if (r.gtag !== "function") falhas.push("o gtag não existe, e em produção deveria");
        if (!r.camadas.includes("js") || !r.camadas.includes("config")) falhas.push(`o dataLayer não tem "js" e "config" (tem: ${r.camadas.join(", ") || "nada"})`);
        if (!pediu) falhas.push("não pediu o gtag.js ao googletagmanager.com");
      } else {
        if (r.gtag !== "undefined") falhas.push("o gtag existe, e fora da produção não deveria");
        if (r.camadas.length) falhas.push(`o dataLayer tem eventos (${r.camadas.join(", ")})`);
        if ([...externos].some((h) => /googletagmanager|google-analytics/.test(h))) falhas.push("pediu o Google Analytics");
      }
      if (!/Contas do Poder/.test(r.titulo)) falhas.push(`a página não abriu (título "${r.titulo}")`);
    } catch (e) { falhas.push(e.message); } finally { parar(); await pagina.fechar(); }
    resultados.push({ host, ligado, falhas });
  }
  return resultados;
}

// ------------------------------------------------------------------ servidor local e relatório
async function subirServidor() {
  const porta = 8700 + Math.floor(Math.random() * 200);
  const proc = spawn(process.execPath, [path.join(RAIZ, "publicacao", "servir.mjs")], { env: { ...process.env, PORT: String(porta) }, stdio: ["ignore", "pipe", "inherit"] });
  await new Promise((ok, erro) => {
    proc.stdout.on("data", (b) => { if (String(b).includes("localhost")) ok(); });
    proc.on("exit", (c) => erro(new Error(`o servidor local saiu (código ${c}); a porta ${porta} está ocupada?`)));
    setTimeout(() => erro(new Error("o servidor local não subiu em 10 s")), 10000);
  });
  return { base: `http://localhost:${porta}`, parar: () => proc.kill(), vivo: () => proc.exitCode === null && proc.signalCode === null };
}

// Antes de cada página (e depois de qualquer falha): o servidor segue de pé e a página inicial abre? Se não, para tudo com
// um aviso claro, em vez de deixar cada página falhar por conta própria. A causa mais comum é o build (gerar.mjs) rodando
// ao mesmo tempo: ele apaga e refaz publicar/, de onde o servidor lê.
async function verificarServidor(servidor) {
  const parou = (motivo) => new Error(`${motivo} Se o build (node publicacao/gerar.mjs) rodou ao mesmo tempo, espere ele terminar e rode os testes de novo: ele apaga e refaz publicar/.`);
  if (servidor.vivo && !servidor.vivo()) throw parou("O servidor local parou no meio dos testes.");
  let r;
  try { r = await fetch(`${servidor.base}/`, { signal: AbortSignal.timeout(5000) }); }
  catch (e) { throw parou(`Não consegui falar com o servidor (${e.message}).`); }
  if (r.status !== 200) throw parou(`O servidor respondeu ${r.status} à página inicial (publicar/ vazia ou sendo refeita?).`);
}

// Teste que trava vira falha, nunca uma espera sem fim (em 27/12/2026 a tela do Mac apagou, o Chrome sem janela parou de
// desenhar e a suíte ficou 8 horas na mesma página). Por página (a mais demorada leva uns 30 s) e um geral para a rodada
// inteira (a suíte completa leva cerca de 1h30); depois de PARADAS_SEGUIDAS páginas paradas em sequência, a rodada para.
const LIMITE_PAGINA_S = Number(process.env.LIMITE_PAGINA_S) || 120;
const LIMITE_TOTAL_S = Number(process.env.LIMITE_TOTAL_S) || 3 * 60 * 60;
const PARADAS_SEGUIDAS = 3;
const DICA_PARADA = "Se a tela do computador apagou, o Chrome sem janela para de desenhar: rode com caffeinate -d -i e a tela ligada.";
function comLimite(promessa, segundos, aoEstourar) {
  let relogio;
  return Promise.race([promessa.finally(() => clearTimeout(relogio)), new Promise((ok) => { relogio = setTimeout(() => ok(aoEstourar()), segundos * 1000); })]);
}

async function principal() {
  if (arg("baixar-axe")) await baixarAxe();
  let axe = fs.existsSync(AXE_ARQ) ? fs.readFileSync(AXE_ARQ, "utf8") : null;
  if (axe && AXE_SHA256 && crypto.createHash("sha256").update(axe).digest("hex") !== AXE_SHA256 && !process.env.AXE_JS) {
    console.log(`O arquivo ${AXE_ARQ} não tem a impressão digital esperada (AXE_SHA256): não vou usá-lo. Apague-o e rode com --baixar-axe.`);
    axe = null;
  }
  if (!arg("url") && !fs.existsSync(path.join(PUBLICAR, "index.html"))) throw new Error("Falta a pasta publicar/: rode antes node publicacao/gerar.mjs");
  let filtro = arg("paginas") && String(arg("paginas")).split(",");
  if (!filtro && (arg("rapido") || arg("mudou"))) {
    if (arg("mudou")) { const r = paginasDoRapido(); filtro = r.nomes; console.log(`Modo rápido (--mudou): ${filtro.length} páginas; assuntos tocados: ${r.motivos.join("; ") || "nenhum além do básico"}.`); }
    else { filtro = RAPIDO; console.log(`Modo rápido: ${filtro.length} páginas, uma de cada tipo.`); }
    console.log("A suíte completa (node publicacao/testes/rodar.mjs --completo) é a que vale antes do commit.\n");
  }
  const paginas = filtro ? PAGINAS.filter((p) => filtro.includes(p.nome)) : PAGINAS;
  if (!paginas.length) throw new Error(`nenhuma página com esse nome. Nomes: ${PAGINAS.map((p) => p.nome).join(", ")}`);

  const servidor = arg("url") ? { base: String(arg("url")).replace(/\/$/, ""), parar() {} } : await subirServidor();
  const nav = await abrirNavegador([REGRAS_DNS]);
  const sair = async () => { await nav.fechar(); servidor.parar(); };
  process.on("SIGINT", async () => { await sair(); process.exit(130); });
  console.log(`Servidor: ${servidor.base} · Chrome: ${nav.exe}`);
  console.log(`${paginas.length} páginas × ${PERFIS.length} perfis (${PERFIS.map((p) => p.nome).join(", ")}) · axe-core: ${axe ? AXE_VERSAO : "NÃO RODA (sem o arquivo; use --baixar-axe)"}\n`);

  const resultados = [];
  let emCurso = "o começo", paradas = 0;
  const geral = setTimeout(() => {
    console.log(`FALHOU ${emCurso}: a rodada passou do limite geral de ${LIMITE_TOTAL_S} s, com ${resultados.length} conferências feitas. ${DICA_PARADA}`);
    servidor.parar();
    comLimite(nav.fechar(), 5, () => {}).finally(() => process.exit(1));
  }, LIMITE_TOTAL_S * 1000);
  geral.unref();
  // _headers (C-007): o noindex só para o endereço contas-do-poder.pages.dev; nunca para contasdopoder.com (regra com o endereço completo, e nenhum X-Robots-Tag nas regras sem host)
  {
    const linhasH = fs.readFileSync(path.join(PUBLICAR, "_headers"), "utf8").split("\n"), blocos = [];
    for (const l of linhasH) { if (/^\S/.test(l) && !l.startsWith("#")) blocos.push({ alvo: l.trim(), cab: [] }); else if (/^\s+\S/.test(l) && blocos.length) blocos[blocos.length - 1].cab.push(l.trim()); }
    const falhasH = [], comNoindex = blocos.filter((b) => b.cab.some((c) => /^X-Robots-Tag:/i.test(c)));
    if (comNoindex.length !== 1 || comNoindex[0].alvo !== "https://contas-do-poder.pages.dev/*" || !comNoindex[0].cab.includes("X-Robots-Tag: noindex")) falhasH.push("o noindex devia estar só no bloco https://contas-do-poder.pages.dev/*: " + JSON.stringify(comNoindex.map((b) => b.alvo)));
    if (blocos.filter((b) => b.alvo.includes("contasdopoder.com")).some((b) => b.cab.some((c) => /X-Robots-Tag/i.test(c)))) falhasH.push("contasdopoder.com não pode levar X-Robots-Tag");
    if (!blocos.some((b) => b.alvo === "/*" && b.cab.some((c) => /^X-Content-Type-Options:/i.test(c)))) falhasH.push("a regra geral /* sumiu do _headers");
    resultados.push({ pg: { nome: "headers-noindex-pages-dev" }, perfil: { nome: "-" }, falhas: falhasH, cls: null, lcp: null, axe: null, externos: [], ms: 0 });
    console.log(`${falhasH.length ? "FALHOU" : "ok    "} _headers: noindex só em contas-do-poder.pages.dev`); falhasH.forEach((f) => console.log(`         - ${f}`));
  }
  try {
    for (const pg of paginas) {
      for (const perfil of PERFIS) {
        await verificarServidor(servidor).catch((e) => { throw new Error(`${e.message} Parei antes de ${pg.nome} (${perfil.nome}), com ${resultados.length} conferências feitas.`); });
        emCurso = `${pg.nome} (${perfil.nome})`;
        let parou = false;
        const r = await comLimite(testar(nav, servidor.base, pg, perfil, axe, arg("capturas")), LIMITE_PAGINA_S, () => {
          parou = true;
          return { pg, perfil, falhas: [`teste parado: ${pg.nome} (${perfil.nome}) não terminou em ${LIMITE_PAGINA_S} s. ${DICA_PARADA}`], cls: null, lcp: null, axe: null, externos: [], ms: LIMITE_PAGINA_S * 1000 };
        });
        paradas = parou ? paradas + 1 : 0;
        resultados.push(r);
        const marca = r.falhas.length ? "FALHOU" : "ok    ";
        console.log(`${marca} ${pg.nome.padEnd(22)} ${perfil.nome.padEnd(18)} CLS ${r.cls === null ? "—" : r.cls.toFixed(3)}  LCP ${r.lcp ? (r.lcp / 1000).toFixed(1) + " s" : "—"}  axe ${r.axe === null ? "—" : r.axe}  ${(r.ms / 1000).toFixed(1)} s`);
        r.falhas.forEach((f) => console.log(`         - ${f}`));
        if (r.falhas.length) await verificarServidor(servidor).catch((e) => { throw new Error(`${e.message} A falha acima de ${pg.nome} (${perfil.nome}) pode ser consequência disso.`); });
        if (paradas >= PARADAS_SEGUIDAS) throw new Error(`${paradas} testes parados em sequência, o último ${emCurso}, com ${resultados.length} conferências feitas. ${DICA_PARADA}`);
      }
    }

    if (!arg("sem-analytics") && (!filtro || arg("analytics")) && /^http:\/\/localhost:\d+$/.test(servidor.base)) {
      await verificarServidor(servidor);
      console.log("\nGoogle Analytics só em produção:");
      emCurso = "Google Analytics só em produção";
      for (const a of await comLimite(testarAnalytics(nav, servidor.base), LIMITE_PAGINA_S * 2, () => [{ host: "todos os endereços", ligado: false, falhas: [`teste parado: a conferência do Google Analytics não terminou em ${LIMITE_PAGINA_S * 2} s. ${DICA_PARADA}`] }])) {
        resultados.push({ pg: { nome: `analytics ${a.host}` }, perfil: { nome: "-" }, falhas: a.falhas, cls: null, lcp: null, axe: null, externos: [], ms: 0 });
        console.log(`${a.falhas.length ? "FALHOU" : "ok    "} ${a.host.padEnd(32)} ${a.ligado ? "gtag ligado (produção)" : "gtag desligado"}`);
        a.falhas.forEach((f) => console.log(`         - ${f}`));
      }
    }
  } finally { await comLimite(sair(), 10, () => {}); clearTimeout(geral); }

  const ruins = resultados.filter((r) => r.falhas.length), externos = new Set(resultados.flatMap((r) => r.externos));
  const cls = resultados.map((r) => r.cls).filter((c) => c !== null), lcp = resultados.map((r) => r.lcp).filter(Boolean);
  console.log(`\n${resultados.length - ruins.length} de ${resultados.length} conferências sem falha.`);
  if (cls.length) console.log(`CLS: maior ${Math.max(...cls).toFixed(3)} (limite ${LIMITE_CLS}). LCP local: maior ${(Math.max(...lcp, 0) / 1000).toFixed(1)} s (sem limite; mede o servidor local, não a internet).`);
  if (externos.size) console.log(`Pedidos a sites de fora, bloqueados no teste: ${[...externos].join(", ")}.`);
  if (!axe) console.log("ATENÇÃO: o axe-core não rodou. Rode uma vez com --baixar-axe (baixa ~0,5 MB do cdnjs para ~/.cache) ou aponte AXE_JS para o axe.min.js.");
  process.exit(ruins.length ? 1 : 0);
}

principal().catch((e) => { console.error(`Erro: ${e.message}`); process.exit(2); });
