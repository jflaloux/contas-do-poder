// Monta a pasta publicar/, que é o que o Cloudflare Pages publica: uma cópia de site/ mais uma página HTML pronta para
// cada endereço do site (/guilherme-boulos, /governador/sp, /cidade/sao-paulo-sp), o sitemap.xml e os redirecionamentos.
//
// Por que páginas prontas: o Google e as prévias de link (WhatsApp, X, Facebook) leem o HTML que o servidor entrega, e
// muitos não rodam JavaScript. Cada página sai com o seu título, a sua descrição e um resumo em texto; depois que carrega,
// o site funciona como antes (app.js desenha tudo). Na página de um político, o resumo pronto é o topo do contracheque
// (nome, custo por mês e de onde ele vem), para a primeira tela já mostrar o principal enquanto o resto carrega.
//
// Dados mais leves: em publicar/dados/indice/ ficam dados.json, camaras.json e assembleias.json sem a série mês a mês
// (t) e sem o detalhe dos gastos (dt) de cada pessoa, que vão para publicar/dados/pessoa/<id>.json e só são baixados ao
// abrir a página daquela pessoa (com o nome de cada tipo de gasto e de cada fornecedor: por isso a lista meta.tipos das
// câmaras e das Assembleias, com milhares de fornecedores, não vai na versão leve). Os arquivos inteiros continuam em
// publicar/dados/ (para quem reutiliza os dados).
//
// Governadores e vices: cada pessoa de governadores.json (e.oc) vira uma pessoa como as da Prefeitura (só o que vai para o
// bolso), em publicar/dados/indice/governadores-pessoas.json, com o mês a mês em publicar/dados/pessoa/<id>.json (ver
// pessoasGovernadores).
//
// Uso: node publicacao/gerar.mjs      (sem dependências; Node 18 ou mais novo)
// No fim, confere os limites do Cloudflare Pages (arquivos, redirecionamentos, tamanho): perto deles, avisa; acima, o
// build falha (ver o fim do arquivo).
// No Cloudflare Pages: comando de build "node publicacao/gerar.mjs", pasta de saída "publicar".
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createHash } from "node:crypto";
import { atualizar as atualizarLastmod } from "./lastmod.mjs";
import { versionar } from "./versao.mjs";
import { marcarSemComparacao, lerFolhas } from "./comparacao.mjs";

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const SITE = path.join(RAIZ, "site");
// Só para os testes (publicacao/testes/regras.mjs): GERAR_SAIDA faz o build numa pasta à parte (em vez de publicar/) e GERAR_DADOS aponta uma pasta
// com arquivos JSON que trocam os de site/dados/ (dados inventados, para conferir as regras). Sem elas, o build é o de sempre.
const SAIDA = process.env.GERAR_SAIDA ? path.resolve(process.env.GERAR_SAIDA) : path.join(RAIZ, "publicar");
const DADOS_TESTE = process.env.GERAR_DADOS ? path.resolve(process.env.GERAR_DADOS) : null;

const ler = (arq, padrao) => {
  for (const pasta of [DADOS_TESTE, path.join(SITE, "dados")]) { if (!pasta) continue; try { return JSON.parse(fs.readFileSync(path.join(pasta, arq), "utf8")); } catch { /* tenta o próximo */ } }
  return padrao;
};
const D = ler("dados.json");
const CAM = ler("camaras.json", { meta: { cidades: {} }, p: [] });
const PRE = ler("prefeituras.json", { meta: { cidades: {} }, p: [] });
// deputados estaduais: no arquivo vêm com k = "e" (que no site é o governo federal); aqui, como no app.js, viram "a"
const ASS = ler("assembleias.json", { meta: { estados: {} }, p: [] });
const deputadosEstaduais = (ASS.p || []).map((p) => ({ ...p, k: "a" }));
const GOV = ler("governadores.json", { e: [] });
// Posse dos governadores e vices eleitos em 2026 (06/01/2027, EC 111/2021). O arquivo traz, em cada estado, o bloco "el": o estado como fica no dia
// da posse (governador, vice, valores e quem ocupou o cargo). Até esse dia o site mostra os de hoje, com uma linha sobre o eleito; a partir dele,
// os do bloco "el", no mesmo endereço. A data é a do build (dia em Brasília; GERAR_HOJE só para teste). Sem "el" (rodada depois da posse, que
// já grava o estado com os eleitos), nada muda. A mesma regra está em aplicarPosse, no app.js, com a data do navegador.
const HOJE = process.env.GERAR_HOJE || new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
// o dia da troca que este build fez (nulo antes da posse e depois que os dados já vêm com os eleitos): é a data do <lastmod> do que mudou por causa dela
let diaDaTroca = null;
function aplicarPosse(es, hoje) {
  for (const e of es) {
    const el = e.el;
    if (!el || hoje < el.de) continue;
    if (!diaDaTroca || el.de > diaDaTroca) diaDaTroca = el.de;
    Object.assign(e, { gov: el.gov, vice: el.vice, v: el.v, vv: el.vv, vs: el.vs, oc: el.oc });
    // as notas e o "recebe" como ficam no dia da posse (o eleito não herda o "recebe" de quem sai); o e.ot (governador em exercício pago pelo tribunal,
    // RJ) é de uma pessoa e fica: ganha o fim do exercício, e só a página dela e o histórico o mostram (otVigente)
    if (el.notas) e.notas = el.notas;
    if (el.recebe) e.recebe = el.recebe; else delete e.recebe;
    if (e.ot && !e.ot.ate && e.ot.id !== (el.gov || {}).id) e.ot = { ...e.ot, ate: el.de };
    delete e.el;
  }
}
aplicarPosse(GOV.e, HOJE);
// C-029c: de 06 a 31/01/2027, as páginas em que o governador da posse já aparece dizem no alto que foram atualizadas. Sai do próprio build (não depende
// do lastmod.json nem da tarefa da posse). O app.js (linhaPosse) faz o mesmo pelo dia do navegador, e tira a linha em 01/02 sem esperar outro build
const POSSE = "2027-01-06";
const entrouNaPosse = (e) => HOJE >= POSSE && String((e.gov || {}).de || "") >= POSSE;
// C-029a/b: nas mesmas páginas, a data da posse vai no dateModified e no <lastmod> do mapa (ver LASTMOD, no fim), mesmo que o lastmod.json não a tenha
const PAGINAS_POSSE = new Map(); // página → o dia da posse dela: 06/01, ou o do estado que atrasou (e.gov.de)
// a linha na página do estado, só quando quem está no cargo é o eleito (os dados marcam "Eleito em 2026" ou "Reeleito em 2026"): se assumir outra pessoa, sem a linha
const assumiuEleito = (e) => entrouNaPosse(e) && !e.gov.ex && /^(Ree|E)leit[oa] em 2026/.test(String(e.gov.obs || ""));
const linhaPosseHTML = (dia) => (dia && HOJE <= "2027-01-31" ? `<p class="nota" id="atualizado-posse">Atualizado em ${dia.split("-").reverse().join("/")}: posse do mandato 2027–2030.</p>` : "");
// o aviso de quem recebe pelo tribunal só vale para o governador do dia enquanto o exercício dura (e.ot.ate vazio)
const otVigente = (e) => (e.ot && !e.ot.ate ? e.ot : null);
// Judiciário (tribunais superiores, CNJ e PGR): uma página por pessoa e órgão, com k = "t"; o mês a mês (t, tc, ti, nm)
// fica só em dados/judiciario.json, que o app baixa ao abrir uma página do Judiciário (sem arquivo por pessoa: o
// Cloudflare Pages tem limite de arquivos). A lista leve, sem ele, vai em dados/indice/judiciario.json
const JUD = ler("judiciario.json", { meta: { orgaos: {} }, p: [] });
const ORGAOS_J = (JUD.meta && JUD.meta.orgaos) || {};
const judiciario = (JUD.p || []).map((p) => ({ ...p, k: "t" }));
const MUN = ler("municipios.json", { m: [] });
const END = ler("enderecos.json", { p: {}, antigos: {} });
// interior: a folha que cada município manda ao Tribunal de Contas do estado (site/dados/interior/<uf>.json; hoje PB e
// CE). Vai inteiro para publicar/ (o app baixa o do estado ao abrir uma cidade dele); aqui, a lista dos estados vai
// numa <meta> de cada página (o app não baixa o que não existe) e o valor típico do vereador, no texto da cidade
const PASTA_INT = path.join(SITE, "dados", "interior");
const UFS_INT = fs.existsSync(PASTA_INT) ? fs.readdirSync(PASTA_INT).filter((a) => /^[a-z]{2}\.json$/.test(a)).map((a) => a.slice(0, 2)).sort() : [];
const INTERIOR = Object.fromEntries(UFS_INT.map((u) => [u.toUpperCase(), ler(`interior/${u}.json`, null)]).filter(([, d]) => d && d.m));
// interior por cargo (ES, PE, RJ): o Tribunal de Contas só publica o total pago a cada cargo e quantas pessoas estavam nele
// (site/dados/interior-cargo/<uf>.json, outro formato que o de interior/). Mesma ideia: a lista dos estados numa <meta>, e a
// média por vereador (sempre "em média") no texto da cidade
const PASTA_CARGO = path.join(SITE, "dados", "interior-cargo");
const UFS_CARGO = fs.existsSync(PASTA_CARGO) ? fs.readdirSync(PASTA_CARGO).filter((a) => /^[a-z]{2}\.json$/.test(a)).map((a) => a.slice(0, 2)).sort() : [];
const CARGO = Object.fromEntries(UFS_CARGO.map((u) => [u.toUpperCase(), ler(`interior-cargo/${u}.json`, null)]).filter(([, d]) => d && d.m));
// bens declarados à Justiça Eleitoral (site/dados/bens.json e bens-interior/<uf>.json): só existem a partir de 26/10/2026 (regra eleitoral; o robô não
// os grava antes). Sem eles, nada aparece. Quando existem, a lista do que há ("br" e as UFs do interior) vai numa <meta> de cada página (o app não
// baixa o que não existe) e a página de quem tem registro põe o arquivo no preload
const PASTA_BENS = path.join(SITE, "dados", "bens-interior");
const BENS_GERAL = fs.existsSync(path.join(SITE, "dados", "bens.json")) ? ler("bens.json", null) : null;
const UFS_BENS = fs.existsSync(PASTA_BENS) ? fs.readdirSync(PASTA_BENS).filter((a) => /^[a-z]{2}\.json$/.test(a)).map((a) => a.slice(0, 2)).sort() : [];
// o registro de bens do dia (contrato com o dados, bens.json): a partir de el.de (dia de Brasília) vale o de el.p (null = nada), senão o de p
const bensDoDia = (B, id, hoje) => (!B ? null : B.el && hoje >= B.el.de && B.el.p && id in B.el.p ? B.el.p[id] : (B.p && B.p[id]) || null);
const DADOS_BENS = [BENS_GERAL && BENS_GERAL.p ? "br" : null, ...UFS_BENS].filter(Boolean).join(" ");
let MODELO = fs.readFileSync(path.join(SITE, "index.html"), "utf8"); // com os números da abertura: ver numerosHTML
// /como-calculamos (site/como-calculamos.json): o mesmo formato, mais **negrito**. Só sai quando o texto foi revisado ("publicar": true no
// arquivo) e o endereço está em RESERVADOS (coleta/enderecos.py); antes disso, nem a página, nem o arquivo, nem o link do rodapé vão para publicar/.
let COMO_PUBLICADO = false;
try { COMO_PUBLICADO = JSON.parse(fs.readFileSync(path.join(SITE, "como-calculamos.json"), "utf8")).publicar === true; } catch { /* sem a página */ }
if (COMO_PUBLICADO && Object.values(END.p || {}).includes("como-calculamos")) throw new Error("uma pessoa já tem o endereço /como-calculamos: ponha o nome em RESERVADOS (coleta/enderecos.py) e refaça os endereços");
MODELO = MODELO.replace("<!--COMO-ENTENDA-->", COMO_PUBLICADO ? '<li>A explicação completa, com um glossário dos termos: <a href="/como-calculamos">Como calculamos</a>.</li>' : "");
MODELO = MODELO.replace("<!--COMO-LINK-->", COMO_PUBLICADO ? '<a href="/como-calculamos">Como calculamos</a> · ' : "");
MODELO = MODELO.replace("<!--COMO-->", COMO_PUBLICADO ? '<a href="/como-calculamos">Como calculamos</a>. ' : "");
const DOMINIO = ((MODELO.match(/<meta name="endereco-do-site" content="([^"]*)"/) || [])[1] || "https://contasdopoder.com/").replace(/\/+$/, "");

// ------------------------------------------------------------------ textos (os mesmos do site)
const ESTADOS = { AC: "Acre", AL: "Alagoas", AM: "Amazonas", AP: "Amapá", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal", ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MG: "Minas Gerais", MS: "Mato Grosso do Sul", MT: "Mato Grosso", PA: "Pará", PB: "Paraíba", PE: "Pernambuco", PI: "Piauí", PR: "Paraná", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RO: "Rondônia", RR: "Roraima", RS: "Rio Grande do Sul", SC: "Santa Catarina", SE: "Sergipe", SP: "São Paulo", TO: "Tocantins" };
const ART_UF = { AC: "o", AP: "o", AM: "o", BA: "a", CE: "o", DF: "o", ES: "o", MA: "o", PA: "o", PB: "a", PR: "o", PI: "o", RJ: "o", RN: "o", RS: "o", TO: "o" }; // "de Mato Grosso", como no nome oficial
const COM_ARTIGO = new Set([2611606, 3304557]); // do Recife, do Rio de Janeiro
const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
const aUF = (uf) => (ART_UF[uf] ? `${ART_UF[uf]} ${ESTADOS[uf]}` : ESTADOS[uf]); // objeto direto: "governa o Rio de Janeiro", "governou São Paulo"
const deUF = (uf) => (ART_UF[uf] ? `d${ART_UF[uf]} ${ESTADOS[uf]}` : `de ${ESTADOS[uf]}`);
const deCidade = (cod, n) => (COM_ARTIGO.has(+cod) ? `do ${n}` : `de ${n}`);
// ------------------------------------------------------------------ textos do index.html que dependem do que há nos dados
// Contagens e coberturas escritas à mão envelhecem (o Judiciário ficou "fora das páginas do site" e a Paraíba e o Ceará eram os "únicos" do interior
// muito depois de isso deixar de ser verdade). Em site/index.html, o que vem dos dados é um <span data-dado="chave">valor de reserva</span>: aqui o
// valor de reserva (que vale quando o site/ é aberto sem o build) é trocado pelo que os arquivos de site/dados/ dizem. O teste publicacao/testes/regras.mjs
// confere os mesmos números de outro jeito.
const listaE = (xs) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs[xs.length - 1]}`);
const EXTENSO = ["zero", "uma", "duas", "três", "quatro", "cinco", "seis", "sete", "oito", "nove", "dez", "onze", "doze", "treze", "catorze", "quinze", "dezesseis", "dezessete", "dezoito", "dezenove", "vinte"];
const extenso = (n) => (n < EXTENSO.length ? EXTENSO[n] : String(n));
const emUF = (uf) => deUF(uf).replace(/^de /, "em ").replace(/^do /, "no ").replace(/^da /, "na ");
const maiuscula1 = (t) => t.charAt(0).toUpperCase() + t.slice(1);
const VALORES_DADO = (() => {
  // São Paulo primeiro (quando tem), as outras em ordem alfabética
  const nomesDe = (meta) => Object.values((meta && meta.cidades) || {}).map((c) => c.n).filter(Boolean).sort((x, y) => (y === "São Paulo") - (x === "São Paulo") || x.localeCompare(y, "pt-BR"));
  const camaras = nomesDe(CAM.meta), prefeituras = nomesDe(PRE.meta), semSP = camaras.filter((n) => n !== "São Paulo");
  const comFolha = (GOV.e || []).filter((e) => e.m && e.m.length), semFolha = (GOV.e || []).filter((e) => !(e.m && e.m.length)).map((e) => ESTADOS[e.uf]);
  const comViagens = (GOV.e || []).filter((e) => e.vgf).map((e) => ESTADOS[e.uf]).sort((x, y) => x.localeCompare(y, "pt-BR"));
  const totalVereadores = (MUN.m || []).reduce((s, r) => s + (r[5] || 0), 0);
  const ufsCargo = fs.existsSync(path.join(SITE, "dados", "interior-cargo")) ? fs.readdirSync(path.join(SITE, "dados", "interior-cargo")).filter((a) => /^[a-z]{2}\.json$/.test(a)).map((a) => a.slice(0, 2).toUpperCase()).sort() : [];
  return {
    "n-cidades": (MUN.m || []).length.toLocaleString("pt-BR"),
    "n-vereadores": `${Math.round(totalVereadores / 1000)} mil`,
    "n-capitais-camaras": extenso(semSP.length), "capitais-camaras": listaE(semSP),
    "n-capitais-prefeituras": extenso(prefeituras.length), "capitais-prefeituras": listaE(prefeituras),
    "n-viagens-gov": extenso(comViagens.length), "viagens-gov": listaE(comViagens),
    "n-folha": String(comFolha.length), "sem-folha": listaE(semFolha),
    "interior-cargo-estados": maiuscula1(listaE(ufsCargo.map(emUF))), "interior-cargo-estados-baixo": listaE(ufsCargo.map(emUF)),
    // a verba que uma Câmara não deixa ler (camaras.json, meta de cada cidade, `verba_fora`: os anos em que a verba fica de fora de todos os vereadores
    // da cidade, porque a Câmara não publica completa ou a consulta dá erro). Sem nenhuma cidade assim, a pendência some (ver abaixo)
    "verba-fora": (() => {
      const fora = Object.values((CAM.meta && CAM.meta.cidades) || {}).filter((c) => (c.verba_fora || []).length).sort((x, y) => x.n.localeCompare(y.n, "pt-BR"));
      return fora.length ? `Verba das Câmaras (${fora.map((c) => `${c.n}: ${listaE(c.verba_fora)}`).join("; ")}): a Câmara não publica a verba completa ou a consulta dela no site dá erro nesses anos. Para não comparar vereadores com e sem a verba, ela fica de fora de todos eles nos anos indicados (cada página de cidade diz o motivo). O robô tenta de novo a cada rodada de atualização.` : "";
    })(),
  };
})();
if (VALORES_DADO["verba-fora"] === "") MODELO = MODELO.replace(/\s*<li id="pendencia-verba">[\s\S]*?<\/li>/, ""); // nenhuma Câmara com verba de fora: sem a pendência
MODELO = MODELO.replace(/<span data-dado="([a-z0-9-]+)">([^<]*)<\/span>/g, (todo, chave, reserva) => `<span data-dado="${chave}">${VALORES_DADO[chave] !== undefined ? String(VALORES_DADO[chave]).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") : reserva}</span>`);
// C-006 (16/11/2026): "O que é cada número" e "Fontes dos dados" saem de todas as páginas (eram ~35.000 caracteres iguais em cada uma das 8.900) e
// ficam em /entenda e /fontes, feitas aqui com o mesmo HTML do index.html (os valores de data-dado já estão postos). O número de cidades, que o
// app lia de lá, vai numa <meta>.
const tiraSecao = (id) => { const m = MODELO.match(new RegExp(`\\s*<section class="bloco" id="${id}"[\\s\\S]*?</section>`)); if (!m) throw new Error(`index.html mudou: não achei a seção #${id}`); MODELO = MODELO.replace(m[0], ""); return m[0].trim(); };
const SEC_ENTENDA = tiraSecao("entenda"), SEC_FONTES = tiraSecao("fontes");
// ------------------------------------------------------------------ O Brasil em números (/brasil e o bloco "No Brasil" da inicial): tudo sai dos arquivos a cada build
// Cada cargo com o período e a fonte, e nenhum total geral: as linhas têm períodos e conceitos diferentes (um ano de Câmaras municipais, quatro anos de mandato
// federal). A inicial recebe só as frases prontas, numa <meta> (o app não baixa municipios.json nem balanco.json para desenhar o bloco).
const BAL = ler("balanco.json", null);
const BRASIL = (() => {
  const nbsp = "\u00a0", pt = (v, c = 0) => v.toLocaleString("pt-BR", { minimumFractionDigits: c, maximumFractionDigits: c });
  const longo = (v) => (v >= 1e9 ? `R$${nbsp}${pt(v / 1e9, v >= 1e10 ? 1 : 2)} ${v / 1e9 < 2 ? "bilhão" : "bilhões"}` : v >= 1e6 ? `R$${nbsp}${pt(v / 1e6, 1)} ${v / 1e6 < 2 ? "milhão" : "milhões"}` : `R$${nbsp}${pt(v)}`);
  const curto = (v) => (v >= 1e9 ? `R$${nbsp}${pt(v / 1e9, v >= 1e10 ? 1 : 2)} bi` : v >= 1e6 ? `R$${nbsp}${pt(v / 1e6, v >= 1e8 ? 0 : 1)} mi` : `R$${nbsp}${pt(v)}`);
  const mesAno = (m) => `${MESES[(m % 100) - 1]}/${Math.floor(m / 100)}`;
  const B = { longo, curto, pt };
  const m = MUN.m || [], comValor = m.filter((r) => r[6] > 0), anos = {};
  for (const r of comValor) anos[r[7]] = (anos[r[7]] || 0) + 1;
  const anoMain = Object.keys(anos).sort((a, b) => anos[b] - anos[a])[0];
  B.cidades = { n: m.length, comValor: comValor.length, semValor: m.length - comValor.length, anos, anoMain, total: comValor.reduce((a, r) => a + r[6], 0),
    pop: comValor.reduce((a, r) => a + (r[3] || 0), 0), vereadores: m.reduce((a, r) => a + (r[5] || 0), 0), comVereadores: m.filter((r) => r[5] > 0).length }; // 0 e null = o arquivo não traz o número (não é zero vereadores)
  if (BAL && BAL.casa && BAL.casa.d && BAL.casa.s) {
    B.d = BAL.casa.d; B.s = BAL.casa.s;
    const [i] = (BAL.meta && BAL.meta.periodo) || [];
    // o período de cada parte vem de meta.faixas (a fonte de cada uma vai até um mês): "fev/2023 até nov/2026 (recebido, cota e outros gastos); a equipe até jul/2026"
    const NOMES = { r: "o que receberam", c: "a cota parlamentar", o: "outros gastos", e: "a equipe do gabinete" };
    const faixas = (casa) => { const f = (BAL.meta.faixas || {})[casa] || {}, g = {}; for (const [k, [, fim]] of Object.entries(f)) (g[fim] = g[fim] || []).push(k); return Object.entries(g).sort((a, b) => b[0] - a[0]); };
    const lista = (ks) => ks.map((k) => NOMES[k]).join(", ").replace(/, ([^,]*)$/, " e $1");
    // O total do período vai até meta.periodo[1]: a cota do mês em curso entra no total (só fica fora da média, balanço aecb127), então a frase diz o que entra na soma:
    // cada parte até o seu último mês, e a cota, as notas já lançadas até o fim do período
    const fimTotal = ((BAL.meta && BAL.meta.periodo) || [])[1] || 0;
    const periodoDe = (casa) => { const g = faixas(casa), lac = ((BAL.meta.lacunas || {})[casa] || {}); const ini = i ? mesAno(i) : "";
      if (!g.length) return { longo: ini ? `desde ${ini}` : "", curto: ini ? `desde ${ini}` : "" };
      const fimDe = (k) => Number((((BAL.meta.faixas || {})[casa] || {})[k] || [])[1]) || null;
      const notasCota = fimTotal && fimDe("c") && fimDe("c") < fimTotal ? `, mais as notas da cota de ${mesAno(fimTotal)} já lançadas` : "";
      const parte = ([fim, ks]) => `${lista(ks)} até ${mesAno(Number(fim))}${ks.includes("c") ? notasCota : ""}`;
      const longo = (g.length === 1 && !notasCota ? `de ${ini} a ${mesAno(Number(g[0][0]))}` : `de ${ini}: ${g.map(parte).join("; ")}`);
      const faltas = Object.entries(lac).flatMap(([k, ms]) => ms.map((m) => `${NOMES[k]} de ${mesAno(m)}`));
      // a mesma coisa em lista curta (uma linha por parte), para a página /brasil: o que entra em cada soma, sem nada a menos
      const maius = (t) => t[0].toUpperCase() + t.slice(1);
      const itens = [...g.map(([fim, ks]) => `${maius(lista(ks))}: até ${mesAno(Number(fim))}${ks.includes("c") ? notasCota : ""}`), ...(faltas.length ? [`Sem ${faltas.join(" e sem ")}`] : [])];
      const fim = fimTotal || Math.max(...g.map(([f]) => Number(f)));
      const antes = g.map(([f, ks]) => [Number(f), ks.filter((k) => k !== "c")]).filter(([f, ks]) => f < fim && ks.length);
      return { itens, longo: longo + (faltas.length ? `; sem ${faltas.join(" e sem ")}` : ""), curto: `${ini} a ${mesAno(fim)}${antes.length ? ` (${antes.map(([f, ks]) => `${ks.map((k) => ({ r: "recebido", o: "outros gastos", e: "equipe" }[k])).join(" e ")} até ${mesAno(f)}`).join("; ")})` : ""}` };
    };
    B.periodoD = periodoDe("d"); B.periodoS = periodoDe("s");
    B.periodo = i ? mesAno(i) : "";
  }
  const v = (GOV.e || []).map((e) => e.v && e.v[0]).filter((x) => x > 0).sort((a, b) => a - b);
  B.gov = { n: v.length, soma: v.reduce((a, x) => a + x, 0), min: v[0], max: v[v.length - 1], mediana: v.length ? (v.length % 2 ? v[(v.length - 1) / 2] : (v[v.length / 2 - 1] + v[v.length / 2]) / 2) : 0 };
  const ufsAss = Object.keys((ASS.meta && ASS.meta.estados) || {}); B.assembleias = ufsAss.filter((u) => u !== "DF").length; B.cldf = ufsAss.includes("DF");
  B.tetoDepEstadual = (MUN.meta || {}).teto_deputado_estadual;
  // as frases curtas dos três quadros da inicial
  B.ok = B.cidades.comValor > 0 && !!B.d && !!B.s && B.gov.n > 0;
  B.quadros = B.ok ? [
    { t: "Câmaras municipais", r: "Gasto por ano", v: curto(B.cidades.total), s: `${pt(B.cidades.comValor)} das ${pt(B.cidades.n)} cidades, contas de ${Object.keys(anos).sort().join(" e ")}` },
    { t: "Deputados federais", r: "No mandato, com a equipe", v: curto(B.d.t.s), s: `${B.periodo ? `de ${B.periodo} até o último mês publicado de cada parte` : "até o último mês publicado de cada parte"}, ${pt(B.d.n)} deputados que passaram pelo cargo` },
    { t: "Senadores", r: "Desde fev/2023, sem a equipe", v: curto(B.s.t.ss), s: `${B.periodo ? `de ${B.periodo} até o último mês publicado de cada parte` : "até o último mês publicado de cada parte"}, ${pt(B.s.n)} senadores; a equipe, estimada à parte` },
  ] : [];
  // título e descrição de /brasil: os números saem daqui (mesma fonte das frases da página), com espaço comum em vez de espaço sem quebra
  const sp = (t) => t.replace(/\u00a0/g, " ");
  B.descricao = B.ok ? `Câmaras de vereadores: ${sp(longo(B.cidades.total))} em um ano; ${pt(B.cidades.vereadores)} vereadores eleitos em 2024. Deputados federais: ${sp(longo(B.d.t.s))} em 2023–2026. Com período e fonte.` : "";
  if (B.descricao.length > 155) console.warn(`AVISO: descrição de /brasil com ${B.descricao.length} caracteres`);
  // a data da leitura: a de cada arquivo de onde saem os números (balanco.json: deputados e senadores; governadores.json), nunca a do situacao.json nem a do build.
  // municipios.json (Siconfi, contas anuais) não tem data de leitura: a frase diz o ano das contas. dateModified = a mais nova das duas.
  const dia = (m) => { const t = String((m && m.gerado_em) || "").slice(0, 10); return /^\d{4}-\d{2}-\d{2}$/.test(t) ? t : ""; }, br = (t) => `${t.slice(8, 10)}/${t.slice(5, 7)}/${t.slice(0, 4)}`;
  const dBal = dia(BAL && BAL.meta), dGov = dia(GOV.meta);
  B.leitura = dBal && dGov ? { texto: `Deputados e senadores lidos das fontes em ${br(dBal)}; governadores, em ${br(dGov)}.`, modificado: dBal > dGov ? dBal : dGov } : { texto: "", modificado: null };
  return B;
})();
if (!BRASIL.ok) MODELO = MODELO.replace(' · <a href="/brasil">O Brasil em números</a>', ""); // sem a página, nenhum link para ela (arquivo que falta não derruba nada, e o link não vira 404)
MODELO = MODELO.replace(/<\/head>/, `<meta name="dado-n-cidades" content="${String(VALORES_DADO["n-cidades"] || "")}">\n${BRASIL.leitura.texto ? `<meta name="dado-brasil-leitura" content="${BRASIL.leitura.texto.replace(/&/g, "&amp;").replace(/"/g, "&quot;")}">\n` : ""}${BRASIL.quadros.length === 3 ? `<meta name="dado-brasil" content="${JSON.stringify(BRASIL.quadros).replace(/&/g, "&amp;").replace(/"/g, "&quot;")}">\n` : ""}</head>`);
// O bloco "No Brasil" da inicial já no HTML (o app.js desenha o mesmo bloco em secBrasil e troca este quando a página abre: mudando o texto lá, mude aqui):
// sem ele, quem lê a inicial sem JavaScript (busca, assistentes) só vê "Carregando" e a página /brasil só tem o link do rodapé. DATA_ATUALIZADA é definida mais adiante.
function brasilInicialHTML() {
  if (BRASIL.quadros.length !== 3) return "";
  return `<section class="bloco" id="brasil" aria-labelledby="t-brasil"><p class="rotulo">O Brasil em números</p><h2 id="t-brasil">No Brasil</h2>`
    + `<div class="grade-cartoes grade-cartoes--3">${BRASIL.quadros.map((c) => `<article class="cartao"><div class="cartao__cabeca"><h3>${esc(c.t)}</h3></div>`
      + `<div class="estatistica"><span class="rotulo">${esc(c.r)}</span><span class="estatistica__valor">${esc(c.v)}</span><span class="estatistica__comp">${esc(c.s)}</span></div></article>`).join("")}</div>`
    + `<p class="nota">Cada número tem um período e um conceito próprios: não se somam. A equipe do gabinete da Câmara é dado publicado e entra no total dos deputados; a do Senado é estimativa e fica à parte. ${BRASIL.leitura.texto ? ` ${BRASIL.leitura.texto}` : ""}</p>`
    + `<p><a class="botao botao--leve" href="/brasil">Ver todos os números do Brasil\u00a0→</a></p></section>`;
}
// C-030: abaixo do "No Brasil", os links para as listas por cargo e para a página do governador de cada estado, no HTML que o Google lê (o app.js desenha o
// mesmo em secAtalhos: mudando aqui, mude lá). "Deputados estaduais" vai para o bloco das 27 Assembleias no /indice (não há lista nacional).
function atalhosHTML() {
  const linha = (rotulo, links) => `<p><span class="atalhos__rotulo">${rotulo}</span> ${links.map(([t, u]) => `<a href="${u}">${esc(t)}</a>`).join("\u00a0· ")}</p>`;
  const ufs = GOV.e.map((e) => e.uf).filter((uf) => ESTADOS[uf]).sort((a, b) => ESTADOS[a].localeCompare(ESTADOS[b], "pt-BR"));
  return `<nav class="atalhos" aria-label="Listas por cargo e por estado">`
    + linha("Listas por cargo:", [["Deputados federais", "/deputados-federais"], ["Senadores", "/senadores"], ["Ministros", "/ministros"], ["Governadores", "/governadores"], ["Deputados estaduais", "/indice#assembleias"], ["Cidades por estado", "/cidades"]])
    + (ufs.length ? linha("Salário do governador em cada estado:", ufs.map((uf) => [ESTADOS[uf], `/governador/${uf.toLowerCase()}`])) : "")
    + `</nav>`;
}
const semAcento = (t) => String(t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const slugTxt = (t) => semAcento(t).replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
const fmt = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
const reais = (v) => fmt.format(Math.round(v)).replace(/\s/g, " ");
const esc = (t) => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const ultimoMes = D.meta.ultimo_mes;
// o último mês com dados: o da Câmara, da Prefeitura ou da Assembleia da pessoa (cada uma publica num ritmo) ou o geral
const ultimoDe = (p) => ((!p ? null : p.k === "v" ? (CAM.meta.cidades || {})[p.cid] : p.k === "p" ? (PRE.meta.cidades || {})[p.cid]
  : p.k === "a" ? ((ASS.meta || {}).estados || {})[p.uf] : p.k === "g" ? { ultimo_mes: p.um }
  // o governo federal vai até o mês do Portal; quem teve os dois cargos, até o mais recente entre esse e o da própria pessoa (como o app.js)
  : p.k === "e" ? { ultimo_mes: D.meta.ultimo_mes_executivo } : p.k === "j" ? { ultimo_mes: Math.max(D.meta.ultimo_mes_executivo || 0, ...(p.t || []).map((t) => t[0])) } : p.k === "t" ? ORGAOS_J[p.org] : null) || {}).ultimo_mes || ultimoMes;
const quando = (k, p) => { const u = ultimoDe(p); return String(Math.floor(u / 100)) === k ? `Em ${k} (até ${MESES[(u % 100) - 1]})` : `Em ${k}`; };
const dataBR = (d) => String(d || "").split("-").reverse().join("/"); // "2026-10-01" → "01/10/2026"
const num = (v, casas = 0) => v.toLocaleString("pt-BR", { maximumFractionDigits: casas, minimumFractionDigits: casas });
const brl = (v) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const mesNum = (m) => (m ? `${MESES[(m % 100) - 1]}/${Math.floor(m / 100)}` : "");
const mesIso = (s) => mesNum(Number(s.slice(0, 4)) * 100 + Number(s.slice(5, 7)));
const linkExt = (u, t) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}&nbsp;↗</a>`;
const smTxt = (v) => (v >= 10 ? num(v, 0) : num(v, 1));
const daRaiz = (u) => (u && !/^(https?:|data:|\/)/.test(u) ? `/${u}` : u);
function iniciais(nome) {
  const p = nome.replace(/^(Dr|Dra|Delegad[oa]|Coronel|Capitão|Pastor[a]?|Sargento|Professor[a]?|Missionário|General|Cabo|Major|Tenente)\.?\s+/i, "").split(/\s+/);
  return ((p[0] || "")[0] + (p.length > 1 ? p[p.length - 1][0] : "")).toUpperCase();
}
// ------------------------------------------------------------------ governadores e vices como pessoas
// Cada governador e vice desde 2023 (e.oc; o id é a pessoa, não o cargo: o vice que virou governador tem uma página só)
// vira uma pessoa no formato das da Prefeitura: só o que vai para o bolso, mês a mês, desde jan/2025.
// - Onde a folha do Estado abre (e.m: [aaaamm, cargo, índice em e.oc, recebido, salário, 13º, férias, auxílios,
//   outros, abate-teto, marca]): o que ela pagou, bruto, já sem o abate-teto. O salário é o recebido menos as outras
//   partes (o abate-teto sai dele); onde a folha não separa as partes (salário vazio), o mês inteiro fica num item só.
//   A linha do mês da saída (marca "s", com os acertos: férias não tiradas, 13º proporcional) fica fora das médias e
//   do mês a mês, como na página do estado: vai em qs, com o valor.
// - No Amapá, em Mato Grosso e no Tocantins (sem folha): o salário da lei (e.h) proporcional aos dias no cargo (de
//   e.oc; a data de saída é o dia em que o próximo assume). Quem esteve só "em exercício" fica sem valores: sem a folha,
//   não dá para saber quem pagou. Nesses estados, hoje, não há ninguém assim.
// gp: em cada período, o grupo de comparação ("g": governador ou em exercício; "gv": vice), ou null se a pessoa teve os
// dois cargos no período (aí fica fora das comparações). tr: o cargo em cada trecho de meses (a faixa do mês a mês).
const CARGO_G = { gov: ["Governador", "Governadora"], vice: ["Vice-governador", "Vice-governadora"], exercicio: ["Governador em exercício", "Governadora em exercício"] };
const INICIO_G = 202501;
const mesDe = (d) => Number(d.slice(0, 4)) * 100 + Number(d.slice(5, 7));
const proxMes = (m) => (m % 100 === 12 ? m + 89 : m + 1);
const mesAnt = (m) => (m % 100 === 1 ? m - 89 : m - 1);
const diaUTC = (d) => Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10));
// dias de [de, ate) dentro do mês m, e quantos dias o mês tem
function diasNoCargo(de, ate, m) {
  const ini = Date.UTC(Math.floor(m / 100), (m % 100) - 1, 1), fim = Date.UTC(Math.floor(m / 100), m % 100, 1);
  const a = Math.max(ini, diaUTC(de)), b = Math.min(fim, ate ? diaUTC(ate) : fim);
  return [Math.max(0, Math.round((b - a) / 864e5)), Math.round((fim - ini) / 864e5)];
}
const CATS_G = {
  ferias: { grupo: "ganha", nome: "Férias" },
  auxilios_folha: { grupo: "ganha", nome: "Auxílios e benefícios" },
  folha_total: { grupo: "ganha", nome: "Pagamento do mês (a folha não separa salário, 13º e férias)" },
};
// quem tem duas linhas seguidas no mesmo cargo (o reeleito: até 06/01/2027 e desde 06/01/2027) aparece com uma só
const juntarOc = (oc) => oc.reduce((r, q) => { const j = q.id ? r.findIndex((u) => u.id === q.id && u.c === q.c && u.ate === q.de) : -1; if (j >= 0) r[j] = { ...q, de: r[j].de, obs: [...new Set([r[j].obs, q.obs].filter(Boolean))].join("; ") || undefined }; else r.push(q); return r; }, []);
const juntarCg = (cs) => cs.reduce((r, c) => { const j = r.findIndex((u) => u[0] === c[0] && u[2] === c[1]); if (j >= 0) r[j] = [r[j][0], r[j][1], ...c.slice(2)]; else r.push([...c]); return r; }, []);
// meses sem dado da folha do estado (mf.sd = [[aaaamm, motivo]]): o lugar do mês fica vazio, sem valor e sem entrar em média ou total
const semDados = (e) => ((e && e.mf && e.mf.sd) || []).slice().sort((a, b) => a[0] - b[0]);
// esteve no cargo em algum dia do mês? A mesma regra do robô: o dia do "ate" não conta (quem sai no dia 1º não teve dia no mês)
const cobreMes = (de, ate, am) => { const mes = `${Math.floor(am / 100)}-${String(am % 100).padStart(2, "0")}`; return de.slice(0, 7) <= mes && (!ate || ate > `${mes}-01`); };
// os que ficam dentro da série (do primeiro ao último mês dela) e em que alguém ocupava o cargo da aba (vago não é "sem dado")
const semDadosEntre = (e, meses, tp) => semDados(e).filter(([am]) => am > Math.min(...meses) && am < Math.max(...meses)
  && (e.oc || []).some((o) => (o.c === "vice") === (tp === "vice") && cobreMes(o.de, o.ate, am)));
function pessoasGovernadores() {
  const fimGeral = mesAnt(Math.floor(((GOV.meta || {}).mes) || proxMes(ultimoMes))); // o último mês fechado
  const lista = [];
  for (const e of GOV.e) {
    const folha = !!(e.m && e.m.length);
    const ini = folha ? Math.min(...e.m.map((x) => x[0])) : INICIO_G;
    const um = folha ? Math.max(...e.m.map((x) => x[0])) : fimGeral;
    for (const id of [...new Set(e.oc.map((o) => o.id).filter(Boolean))]) {
      const ocs = e.oc.map((o, i) => [o, i]).filter(([o]) => o.id === id);
      const idx = new Set(ocs.map(([, i]) => i));
      const ult = ocs[ocs.length - 1][0], fem = ocs.some(([o]) => o.fem) ? 1 : 0;
      const meses = new Map(), qs = [], linhasE = [], qe = [];
      const somar = (m, c, cats) => {
        const x = meses.get(m) || { v: 0, cats: {}, cargos: {} };
        for (const [k, v] of Object.entries(cats)) if (v) { x.cats[k] = (x.cats[k] || 0) + v; x.v += v; x.cargos[c] = (x.cargos[c] || 0) + v; }
        meses.set(m, x);
      };
      if (folha) {
        for (const x of e.m) {
          if (!idx.has(x[2])) continue;
          const c = e.oc[x[2]].c;
          if (String(x[10] || "").includes("s")) { qs.push([x[0], c, Math.round(x[3])]); continue; }
          if (String(x[10] || "").includes("e")) { linhasE.push([x, c]); continue; } // mês da posse: só os dias no cargo (adiante: fora das médias, ou o único mês)
          const parte = (i) => x[i] || 0;
          const partes = { decimo_terceiro: parte(5), ferias: parte(6), auxilios_folha: parte(7), outros_rendimentos: parte(8) };
          let resto = x[3] - Object.values(partes).reduce((a, v) => a + v, 0);
          if (resto < 0) { // o abate-teto maior que o salário: as partes encolhem na mesma proporção
            const f = x[3] / (x[3] - resto);
            for (const k of Object.keys(partes)) partes[k] *= f;
            resto = 0;
          }
          somar(x[0], c, { [x[4] == null ? "folha_total" : "salario"]: resto, ...partes });
        }
      }
      // o mês da posse (marca "e", só os dias no cargo) fica fora das médias e do mês a mês; se é o único mês publicado da pessoa, aparece, com a nota
      for (const [x, c] of linhasE) {
        if (!meses.size && !qs.length) { // só existe o mês da posse
          const parte = (i) => x[i] || 0;
          const partes = { decimo_terceiro: parte(5), ferias: parte(6), auxilios_folha: parte(7), outros_rendimentos: parte(8) };
          let resto = x[3] - Object.values(partes).reduce((a, v) => a + v, 0);
          if (resto < 0) { const f = x[3] / (x[3] - resto); for (const k of Object.keys(partes)) partes[k] *= f; resto = 0; }
          somar(x[0], c, { [x[4] == null ? "folha_total" : "salario"]: resto, ...partes });
          qe.push([x[0], c]);
        } else qs.push([x[0], c, Math.round(x[3]), "e"]);
      }
      // quem tomou posse depois de 06/01/2027 num estado com folha, até a folha dele sair: o salário da lei, pelos dias no cargo (fica marcado como
      // "não é o que foi pago", como no Amapá, Mato Grosso e Tocantins)
      const posseNova = ocs.every(([o]) => o.de >= "2027-01-01"); // entrou na posse de 2027: os meses vão até o de hoje (a folha dele ainda não saiu)
      const novoSemFolha = folha && posseNova && ocs.every(([, i]) => !e.m.some((x) => x[2] === i));
      const umP = posseNova && (!folha || novoSemFolha) ? Math.max(um, mesDe(HOJE)) : um;
      if (!folha || novoSemFolha) {
        for (const [o] of ocs) {
          if (o.c === "exercicio") continue;
          const ate = o.ate ? Math.min(umP, mesDe(o.ate)) : umP;
          for (let m = Math.max(ini, mesDe(o.de)); m <= ate; m = proxMes(m)) {
            const lei = e.h.filter((x) => x[0] === o.c && x[1] <= m).sort((a, b) => a[1] - b[1]).pop();
            const [d, n] = diasNoCargo(o.de, o.ate, m);
            if (lei && d > 0) {
              somar(m, o.c, { salario: (lei[2] * d) / n });
              // o mês partido (a saída em março de 2026, a posse em 06/01/2027) entra no divisor só com a parte no cargo: o "por mês" é o subsídio, não o proporcional
              meses.get(m).parte = (meses.get(m).parte || 0) + d / n;
              (meses.get(m).leis || (meses.get(m).leis = [])).push(lei[2]);
            }
          }
        }
      }
      const per = {}, t = [], papel = {}, trechos = [];
      const vazio = () => ({ m: 0, mg: 0, mc: 0, me: 0, g: 0, c: 0, e: 0, pm: 0, mp: 0, pu: 0, ep: 0, cats: {} });
      for (const m of [...meses.keys()].sort((a, b) => a - b)) {
        const x = meses.get(m);
        if (x.v < 1) continue;
        const cargo = Object.entries(x.cargos).sort((a, b) => b[1] - a[1])[0][0]; // no mês da troca, o de maior valor
        for (const k of [String(Math.floor(m / 100)), "leg"]) {
          const r = per[k] || (per[k] = vazio());
          r.m++; r.mg += x.parte && x.parte < 0.999 ? x.parte : 1; r.g += x.v;
          for (const [c, v] of Object.entries(x.cats)) r.cats[c] = (r.cats[c] || 0) + v;
          (papel[k] || (papel[k] = new Set())).add(cargo === "vice" ? "gv" : "g");
        }
        t.push([m, Math.round(x.v), 0, 0, 0, 0]);
        const tr = trechos[trechos.length - 1];
        if (tr && tr[2] === cargo && proxMes(tr[1]) === m) tr[1] = m; else trechos.push([m, m, cargo]);
      }
      // vs: o salário da lei mudou dentro do período (mais de R$ 1 de diferença): aí o "por mês" é a média dos subsídios, e não "o subsídio"
      for (const [k, r] of Object.entries(per)) {
        const leis = [...meses].filter(([m]) => k === "leg" || String(Math.floor(m / 100)) === k).flatMap(([, x]) => (x.v < 1 ? [] : x.leis || []));
        if (leis.length && Math.max(...leis) - Math.min(...leis) > 1) r.vs = 1;
      }
      for (const r of Object.values(per)) {
        r.g = Number.isInteger(r.mg) ? Math.round(r.g) : Math.round(r.g * 100) / 100; // com mês partido, os centavos ficam (g ÷ mg é o subsídio)
        r.cats = Object.fromEntries(Object.entries(r.cats).map(([c, v]) => [c, Math.round(v)]).filter(([, v]) => v));
      }
      const atual = (e.gov && e.gov.id === id) || (e.vice && e.vice.id === id);
      const tp = ult.c;
      lista.push({
        id, k: "g", uf: e.uf, tp, n: ult.n, nc: ocs.map(([o]) => o.nc).find(Boolean) || null, pt: ult.pt || null, fem,
        f: ocs.map(([o]) => o.f).reverse().find(Boolean) || null, fc: ocs.map(([o]) => o.fc).reverse().find(Boolean) || null,
        g: `${CARGO_G[tp][fem]} ${deUF(e.uf)}`, x: atual ? 1 : 0,
        o: (folha && !novoSemFolha ? (e.mf && e.mf.u) || (e.folha && e.folha.u) : e.v && e.v[4]) || (e.folha && e.folha.u) || null,
        fonte: folha && !novoSemFolha ? "folha" : "lei", ini: posseNova && (!folha || novoSemFolha) ? mesDe(ocs[0][0].de) : ini, um: umP, ...(novoSemFolha ? { af: 1 } : {}),
        cg: juntarCg(ocs.map(([o]) => (o.am ? [o.c, o.de, o.ate || null, 1] : [o.c, o.de, o.ate || null]))), // o 4º item: da saída só se sabe o mês
        gp: Object.fromEntries(Object.entries(papel).map(([k, s]) => [k, s.size === 1 ? [...s][0] : null])),
        ...(new Set(trechos.map((x) => x[2])).size > 1 ? { tr: trechos } : {}),
        ...(qs.length ? { qs } : {}),
        ...(qe.length ? { qe } : {}),
        ...(ocs.some(([o]) => o.rel && o.rel.length) ? { rel: ocs.flatMap(([o]) => o.rel || [])[0] } : {}),
        per, t,
      });
    }
  }
  return lista;
}
const governadores = GOV.e.length ? pessoasGovernadores() : [];

// arquivos que o app.js baixa ao abrir qualquer página: o navegador começa a baixar junto com o app.js
const PRELOAD = ["/dados/indice/dados.json", "/dados/indice/camaras.json", "/dados/prefeituras.json", "/dados/governadores.json", "/dados/enderecos.json",
  ...((ASS.p || []).length ? ["/dados/indice/assembleias.json"] : []), ...(governadores.length ? ["/dados/indice/governadores-pessoas.json"] : []),
  ...(judiciario.length ? ["/dados/indice/judiciario.json"] : [])];
// Página de deputado, senador ou ministro (leve): só o essencial é baixado de saída; Câmaras, Assembleias, Judiciário e governadores
// como pessoas vêm sob demanda (app.js: garantirTudo). O app lê <meta name="dados-leve">.
const PRELOAD_LEVE = ["/dados/indice/dados.json", "/dados/prefeituras.json", "/dados/governadores.json", "/dados/enderecos.json"];
const preloads = (extras = [], leve = false) => [...(leve ? PRELOAD_LEVE : PRELOAD), ...extras].map((u) => `<link rel="preload" href="${esc(u)}" as="fetch" crossorigin>`).join("\n")
  + (leve ? '\n<meta name="dados-leve" content="1">' : "");

// ------------------------------------------------------------------ quando os dados foram gerados
// A data mais recente ("AAAA-MM-DD") entre os arquivos de dados e a situacao.json (refeita no fim de cada rodada): é o
// "atualizado em" dos números da abertura e do rodapé. O app.js a lê de <meta name="dados-atualizados">.
const DATA_ATUALIZADA = (() => {
  const brutas = [D.meta, CAM.meta, PRE.meta, ASS.meta, JUD.meta, GOV.meta, ler("situacao.json", {})].map((m) => String((m && m.gerado_em) || "").slice(0, 10));
  const datas = brutas.filter((d) => /^\d{4}-\d{2}-\d{2}$/.test(d)).sort();
  if (datas.length) return datas[datas.length - 1];
  return String(D.meta.atualizado || "").split("/").reverse().join("-"); // "01/10/2026" -> "2026-10-01"
})();

// ------------------------------------------------------------------ os números da abertura
// Os mesmos blocos que o app.js põe em #chips-info (montarCabecalho), já no HTML: assim a abertura tem a altura certa
// desde o começo e não cresce quando o app.js chega (a página não pula). Mudando o texto lá, mude aqui.
function numerosHTML() {
  // cada número leva à página ou ao ranking do grupo dele (como no app.js: ALVO_NUMERO)
  const numero = (n, texto, href) => `<a class="numero" href="${href}"><strong>${n.toLocaleString("pt-BR")}</strong><span>${esc(texto)}</span></a>`; // 1.064
  const noCargo = (xs, f) => xs.filter((p) => p.x && f(p)).length;
  const camaras = Object.entries(CAM.meta.cidades || {}), prefs = Object.entries(PRE.meta.cidades || {});
  const ests = [...new Set(deputadosEstaduais.map((p) => p.uf))].filter((uf) => ((ASS.meta || {}).estados || {})[uf]);
  const nomeCid = ([cod, c]) => deCidade(cod, c.n);
  return [
    numero(noCargo(D.p, (p) => p.k === "d" || p.k === "s"), "deputados e senadores no cargo", "/deputados-federais"),
    numero(noCargo(D.p, (p) => p.k === "e"), "no governo federal", "/ministros"),
    GOV.e.length ? numero(GOV.e.length, "governadores", "/governadores") : "",
    judiciario.length ? numero(noCargo(judiciario, () => true), "nos tribunais superiores, no CNJ e na PGR", "/judiciario") : "",
    ests.length ? numero(noCargo(deputadosEstaduais, () => true), ests.length === 1 ? `deputados estaduais ${deUF(ests[0])}` : `deputados estaduais em ${ests.length} estados`, "/#ranking") : "",
    camaras.length ? numero(noCargo(CAM.p, () => true), camaras.length === 1 ? `vereadores ${nomeCid(camaras[0])}` : `vereadores em ${camaras.length} capitais`, "/#ranking") : "",
    prefs.length ? numero(noCargo(PRE.p, () => true), prefs.length === 1 ? "na Prefeitura" : `nas prefeituras de ${prefs.length} capitais`, "/#ranking") : "",
    // o 8º quadro leva à página de atualização dos dados (no app.js: o número "x")
    numero(`${MESES[(ultimoMes % 100) - 1]}/${Math.floor(ultimoMes / 100)}`, `último mês dos dados · atualizado em ${DATA_ATUALIZADA.slice(8, 10)}/${DATA_ATUALIZADA.slice(5, 7)}`, "/atualizacao"),
  ].join("");
}
// situação das fontes (situacao.json): as congeladas (o app diz "Folha até ...: a fonte parou de publicar") e os códigos das cidades que
// têm uma reserva pelo Tribunal de Contas (o app só lê a situação nelas)
const SITUACAO0 = ler("situacao.json", { fontes: [], reservas: {} });
const FONTES_CONGELADAS = (SITUACAO0.fontes || []).filter((f) => f.situacao === "congelada" && f.ultimo_mes).map((f) => `${f.id}:${f.ultimo_mes}`).join(" ");
// as fontes fora de dia (situacao.json: atrasada, atraso da fonte, falhou, congelada): "id" -> {m: último mês, s: situação, t: o motivo, a frase da própria fonte sem o rótulo da situação}.
// O app lê o mesmo, de /avisos.js; a linha "Dados até X: <motivo> Ver Atualização dos dados" sai desse texto, sem texto novo do site. Fonte que volta ao dia some da lista.
const FORA_DE_DIA = Object.fromEntries((SITUACAO0.fontes || []).filter((f) => f.situacao && f.situacao !== "em_dia" && f.ultimo_mes).map((f) => {
  // t = o que vem depois de "Dados até <mês>" na linha, com o separador: a frase da fonte que repete "dados até MM/AAAA" perde essa parte (o mês já está na linha),
  // "Os dados vão até MM/AAAA, 3 meses antes..." continua com vírgula, e o resto entra como nova frase (um só dois-pontos por frase)
  const t = (f.texto || "").trim(), dado = /^(?:[^:.]{1,30}: )?dados até \d\d\/\d{4}\.\s*/i, vai = /^Os dados vão até \d\d\/\d{4}, /;
  return [f.id, { m: f.ultimo_mes, s: f.situacao, t: dado.test(t) ? `. ${t.replace(dado, "")}` : vai.test(t) ? `, ${t.replace(vai, "")}` : `. ${t}` }];
}));
// onde a nota dos dados já diz o motivo (deputados do PR, verba do Recife, folha de SP), a linha leva só o link (menos na lista oficial antiga: a data da lista só está no texto da fonte)
const SO_LINK_FORA = new Set(["assembleias/pr", "vereadores/recife", "folhas/SP"]);
const idFonteAtual = (id) => `fonte-${String(id).replace(/[^A-Za-z0-9]+/g, "-")}`;
function foraDeDiaHTML(id, comMotivo = true) {
  const f = FORA_DE_DIA[id];
  if (!f) return "";
  const mes = `${MESES[(f.m % 100) - 1]}/${Math.floor(f.m / 100)}`;
  return `Dados até ${esc(mes)}${comMotivo && (f.s === "lista_antiga" || !SO_LINK_FORA.has(id)) ? esc(f.t) : "."} <a href="/atualizacao#${idFonteAtual(id)}">Ver Atualização dos dados</a>.`;
}
const foraDeDiaP = (id) => (FORA_DE_DIA[id] ? `<p class="nota">${foraDeDiaHTML(id)}</p>` : "");
const CIDS_RESERVA = [...new Set(Object.values(SITUACAO0.reservas || {}).map((r) => String(r.cid)))].join(" ");
// as páginas que têm correção registrada (site/dados/correcoes.json, campo `paginas`: id de político, "governador/uf" ou "cidade/<código IBGE>"): o app só baixa o
// correcoes.json, para mostrar o aviso no fim da página, nas páginas que estão nesta lista. Ela e as fontes fora de dia vão no /avisos.js (no fim), e não em
// cada página: um arquivo só, pedido antes do app.js, com a versão no endereço
const REFS_CORRIGIDAS = [...new Set((((ler("correcoes.json", null) || {}).c) || []).flatMap((c) => c.paginas || []))].filter((r) => /^[A-Za-z0-9/_-]+$/.test(r));
// os ids com o mesmo começo (até o último "-" ou "/") saem juntos, "ver-3304557-:390,290". Nos ids com nome (gov- e jud-), o começo
// é só o primeiro pedaço, "gov-:mg-romeu-zema,mg-mateus-simoes": cortando no último "-", quase todo grupo ficava com uma pessoa só. O app.js (paginasCorrigidas) desfaz
const agrupar = (refs) => {
  const g = new Map();
  for (const r of refs) { const i = /^(gov|jud)-/.test(r) ? r.indexOf("-") + 1 : Math.max(r.lastIndexOf("-"), r.lastIndexOf("/")) + 1, ini = r.slice(0, i); if (!g.has(ini)) g.set(ini, []); g.get(ini).push(r.slice(i)); }
  return [...g].map(([ini, fins]) => (ini ? `${ini}:${fins.join(",")}` : fins.join(" "))).join(" ");
};
MODELO = MODELO.replace(/<\/head>/, `<meta name="fontes-congeladas" content="${esc(FONTES_CONGELADAS)}">\n<meta name="reservas-tce" content="${esc(CIDS_RESERVA)}">\n${DADOS_BENS ? `<meta name="dados-bens" content="${esc(DADOS_BENS)}">\n` : ""}<meta name="dados-interior" content="${UFS_INT.join(" ")}">\n<meta name="dados-interior-cargo" content="${UFS_CARGO.join(" ")}">\n<meta name="dados-atualizados" content="${DATA_ATUALIZADA}">\n</head>`);
{
  const vazio = '<div class="numeros" id="chips-info"></div>';
  if (!MODELO.includes(vazio)) throw new Error("index.html mudou: não achei o #chips-info vazio");
  MODELO = MODELO.replace(vazio, `<div class="numeros" id="chips-info">${numerosHTML()}</div>`);
}
{
  const espera = '<main id="app" tabindex="-1">\n    <p class="carregando">Carregando os números oficiais…</p>\n  </main>';
  if (!MODELO.includes(espera)) throw new Error("index.html mudou: não achei o <main> da inicial com o Carregando");
  MODELO = MODELO.replace(espera, `<main id="app" tabindex="-1">\n    ${brasilInicialHTML()}\n    ${atalhosHTML()}\n    <p class="carregando">Carregando os números oficiais…</p>\n  </main>`);
}

// ------------------------------------------------------------------ a página pronta
// troca, no index.html, o título, a descrição, o endereço oficial e as prévias, e põe um resumo em texto no lugar do
// "Carregando..." (o app.js apaga o resumo quando desenha a página). Toda página daqui é "interna" (body.interna: sem
// a abertura da página inicial; o título h1 é o do resumo).
// Dados estruturados (JSON-LD) neutros: só o que já está escrito na página (nome da página, descrição, de quem ou de que órgão
// ela trata). Nenhum valor em reais, nenhuma nota nem classificação: o número está na página, com a fonte.
const jsonLd = (o) => `<script type="application/ld+json">${JSON.stringify(o).replace(/</g, "\\u003c")}</script>`;
const SITE_LD = { "@type": "WebSite", name: "Contas do Poder", url: `${DOMINIO}/`, inLanguage: "pt-BR" };
function pagina(caminho, titulo, descricao, corpo, { extras = [], carregando = true, about = null, ld = [], leve = false, modificado = null } = {}) {
  const url = `${DOMINIO}/${caminho}`;
  const dadosEstruturados = [{ "@context": "https://schema.org", "@type": "WebPage", name: titulo.replace(/ \| Contas do Poder$/, ""), description: descricao, url, inLanguage: "pt-BR", isPartOf: SITE_LD, ...(about ? { about } : {}), ...(modificado ? { dateModified: modificado } : {}) },
    ...ld].map(jsonLd).join("\n");
  const trocas = [
    [/<body>/, '<body class="interna">'],
    // a pergunta da página inicial fica escondida nas páginas internas: sai como parágrafo, para o único h1 ser o nome
    // (o app.js volta a fazer dela um h1 se a pessoa for para a página inicial sem recarregar)
    // (e o texto da abertura da página inicial, escondido por CSS nas internas, nem vai no HTML: o app.js o devolve ao ir para a página inicial, ver marcarPagina)
    [/<h1 id="titulo-abertura">[\s\S]*?<\/h1>/, '<p id="titulo-abertura"></p>'],
    [/(<section class="abertura"[\s\S]*?)<p class="lide">[^<]*<\/p>/, '$1<p class="lide"></p>'],
    [/(<div class="numeros" id="chips-info">)[\s\S]*?(<\/div>)/, "$1$2"],
    [/(<p class="visualmente-oculto" id="rotulo-escolha">)[^<]*(<\/p>)/, "$1$2"],
    [/(<section class="escolha") aria-labelledby="rotulo-escolha"/, "$1"], // sem o rótulo, a seção escondida não leva nome vazio (o app.js devolve os dois na página inicial)
    [/<\/head>/, `${preloads(extras, leve)}\n${dadosEstruturados}\n</head>`],
    [/<title>[^<]*<\/title>/, `<title>${esc(titulo)}</title>`],
    [/<meta name="description" content="[^"]*">/, `<meta name="description" content="${esc(descricao)}">`],
    [/<link rel="canonical" href="[^"]*">/, `<link rel="canonical" href="${esc(url)}">`],
    [/<meta property="og:title" content="[^"]*">/, `<meta property="og:title" content="${esc(titulo)}">`],
    [/<meta property="og:description" content="[^"]*">/, `<meta property="og:description" content="${esc(descricao)}">`],
    [/<meta property="og:url" content="[^"]*">/, `<meta property="og:url" content="${esc(url)}">`],
    [/(<main id="app"[^>]*>)[\s\S]*?(<\/main>)/, `$1\n    ${corpo}${carregando ? '\n    <p class="carregando">Carregando os números oficiais…</p>' : ""}\n  $2`],
  ];
  let html = MODELO;
  for (const [de, para] of trocas) {
    if (!de.test(html)) throw new Error(`index.html mudou: não achei ${de}`);
    html = html.replace(de, para);
  }
  return html;
}
const resumoHTML = (rotulo, nome, texto, extra = "") =>
  `<article class="cartao conta"><div class="conta__topo"><div><p class="rotulo">${esc(rotulo)}</p><h1 class="conta__nome">${esc(nome)}</h1></div></div>`
  + `<p class="conta__texto">${esc(texto)}</p>${extra}</article>`;

const paginas = []; // [caminho, html]

// ------------------------------------------------------------------ políticos
const cidades = { ...(CAM.meta.cidades || {}), ...(PRE.meta.cidades || {}) };
// Congresso: os meses depois de meta.media_ate são parciais (a mesma regra do app.js, parciais): 1 = o período tem meses parciais; 2 = todos os meses da
// pessoa no período são parciais, e não há média ("em fechamento", nunca R$ 0)
const INC = "em fechamento";
// a mesma regra do app.js (naMedia): os meses do período menos os que o Congresso ainda lança
const naMedia = (r, x) => r[`m${x}`] - (r[`m${x}f`] || 0);
// a mesma regra do app.js (fora, catsFora)
const fora = (r) => ({ g: (r.gf || 0) + (r.gfv || 0), c: (r.cf || 0) + (r.cfv || 0), e: r.efv || 0 });
const catsFora = (r) => Object.entries(r.catsfv || {}).reduce((o, [c, v]) => ({ ...o, [c]: (o[c] || 0) + v }), { ...(r.catsf || {}) });
const casaMedia = (p) => (p.k === "d" || p.k === "s" ? p.k : p.k === "j" && p.cg ? (D.p.find((q) => q.id === p.cg[1].id) || {}).k : null);
const mediaAte = (p) => ((D.meta.media_ate || {})[casaMedia(p)]) || null;
function parciais(p, k) {
  const r = (p.per || {})[k], out = {};
  if (!mediaAte(p) || !r) return out;
  for (const x of ["g", "c", "e"]) if (r[`m${x}f`]) out[x] = naMedia(r, x) > 0 ? 1 : 2;
  return out;
}
// a mesma regra do app.js (soDezembro, fraseSoDezembro)
const soDezembro = (p, k) => {
  if ((p.k === "j" ? casaMedia(p) : p.k) !== "s") return 0;
  const ms = (p.t || []).filter((t) => (k === "leg" || String(Math.floor(t[0] / 100)) === k) && t[1]).map((t) => t[0]);
  return ms.length && ms.every((m) => m % 100 === 12) ? ms[ms.length - 1] : 0;
};
const fraseSoDezembro = (p, k) => `Sem média do que vai para o bolso ${k === "leg" ? "no mandato" : `em ${k}`}: o único pagamento é o de dezembro de ${Math.floor(soDezembro(p, k) / 100)}, a parcela do 13º, que ainda está em fechamento.`;
const mediaAteHTML = (p, i, x) => (i[x] === 1 ? `<small>média até ${mesAno(mediaAte(p)[x])}</small>` : "");
// vereador de Câmara sem a verba na fonte que lemos (verba_nome nulo e sem sem_verba): "não publicados", e não R$ 0 (a mesma regra do app.js, verbaNaoLida). Só o meta das Câmaras: o das Prefeituras, de mesmo código, não tem verba_nome
const semVerbaLida = (p) => { const c = p.k === "v" ? (CAM.meta.cidades || {})[p.cid] : null; return !!c && !c.verba_nome && !c.sem_verba; };
const estados = (ASS.meta && ASS.meta.estados) || {};
// Os gastos do mandato deste período não foram lidos: "não publicados", nunca R$ 0 (a mesma regra do app.js, gastosNaoLidos). Câmara sem a verba na fonte que lemos,
// Assembleia em que nenhum deputado tem gasto na fonte, e o ano que a verba deixou de fora (verba_fora: Maceió em 2025 e 2026, Recife em 2026; no mandato todo, qualquer ano)
// a verba do período ainda não saiu na fonte (a mesma regra do app.js, aEspera e tudoPorSair): campo ve, ou todos os meses no cargo por publicar
const tudoPorSair = (p, k) => {
  const c = (p.k === "v" ? (CAM.meta.cidades || {})[p.cid] : estados[p.uf]) || {};
  if (!c.verba_nome || c.sem_verba || (c.verba_fora || []).some((x) => k === "leg" || x === k) || (p.k === "a" && ASSEMBLEIA_SEM_VERBA.has(p.uf))) return false;
  const oc = p.oc || [], noCargo = (m) => !oc.length || oc.some(([a, b]) => +String(a).slice(0, 6) <= m && (!b || +String(b).slice(0, 6) >= m));
  const meses = (p.t || []).filter((t) => (k === "leg" || String(Math.floor(t[0] / 100)) === k) && noCargo(t[0]));
  return meses.length > 0 && meses.every((t) => (p.va || []).includes(t[0]) || (p.ve || []).includes(t[0]) || (!!c.verba_ate && t[0] > c.verba_ate && !(c.verba_sem || []).includes(t[0])));
};
const aEspera = (p, k) => { const r = (p.per || {})[k]; return (p.k === "v" || p.k === "a") && !!r && !r.mc && ((p.ve || []).some((m) => k === "leg" || String(Math.floor(m / 100)) === k) || (!r.c && tudoPorSair(p, k))); };
// nenhum mês de gasto de quem não estava em exercício (a mesma regra do app.js, semMesDeGasto)
const semMesDeGasto = (p, k) => { const r = (p.per || {})[k]; return !!r && !r.mc && !r.c && !((p.k === "d" || p.k === "s") && !!r.mg && r.me >= r.m / 2); };
// governo federal sem nenhuma viagem no arquivo do Portal no ano (campo vsr): a mesma regra e a mesma frase do app.js
const semViagem = (p, k) => p.k === "e" && (p.vsr || []).includes(k) && !(((p.per || {})[k] || {}).c);
const notaViagens = (p, k) => { const a = (p.vsr || []).filter((x) => k === "leg" || x === k); return a.length ? `O Portal da Transparência não traz viagens em nome de ${p.n} em ${a.length > 1 ? `${a.slice(0, -1).join(", ")} e ${a[a.length - 1]}` : a[0]}.` : ""; };
// deputado federal ou senador sem salário em nenhum mês do período não exerceu o mandato: fora das listas
// Câmara do Rio: período sem salário achado na folha (a mesma regra e a mesma frase do app.js)
const folhaRio = (p) => p.k === "v" && String(p.cid) === "3304557";
const semContracheque = (p, k) => { const r = folhaRio(p) && (p.per || {})[k]; return !!r && !!r.m && !r.mg && !r.g; };
const mesesDaSerie = (p, k, com) => (p.t || []).filter((t) => (k === "leg" || String(Math.floor(t[0] / 100)) === k) && !!t[1] === com).map((t) => t[0]);
const fraseSemContracheque = (p, k) => { const n = mesesDaSerie(p, k, false).length, um = n === 1;
  return n ? `Em ${n} ${um ? "mês" : "meses"}, ${/^Vereadora/.test(p.g) ? "ela" : "ele"} ficou só parte do mês no cargo, e não achamos o contracheque: ${um ? "esse mês fica" : "esses meses ficam"} fora do total e da média.` : null; };
const bolsoAEspera = (p, k) => { const r = (p.per || {})[k], c = (r && r.cats) || {}; return !!r && !!r.m && !r.mg && r.g - (c.ajuda_de_custo || 0) - (c.pagamento_unico || 0) > 0.5; };
const semBolso = (p, k) => semContracheque(p, k) || bolsoAEspera(p, k);
const fraseSemBolso = (p, k) => { if (semContracheque(p, k)) return "Não achamos o contracheque deste período.";
  const casa = p.k === "v" ? (CAM.meta.cidades || {})[p.cid] : null, ms = mesesDaSerie(p, k, true).filter((m) => m > ((casa || {}).ganha_ate || 0)).map(mesNum);
  return `A folha ${ms.length ? `de ${ms.length > 1 ? `${ms.slice(0, -1).join(", ")} e ${ms[ms.length - 1]}` : ms[0]}` : "deste período"} ainda está sem ${(casa || {}).ganha_falta || "parte dos pagamentos"}: por isso não há a média por mês.`; };
// o número do período só tem o salário (a mesma regra do app.js, soRecebe): "recebe", nunca "custo total"
const soRecebeHTML = (p, k, r) => soBolso(p) || (!semVerbaDaCasa(p) && (gastosNaoLidos(p, k) || semMesDeGasto(p, k)) && !(r.mc ? r.c : 0));
// no mandato, a verba de parte dos anos fora: até quando vai a média (a mesma frase do app.js, verbaAteAno)
const verbaAteAno = (p, k) => {
  const c = k === "leg" && p.k === "v" ? (CAM.meta.cidades || {})[p.cid] : null, r = (p.per || {}).leg, fora = ((c || {}).verba_fora || []).map(Number);
  if (!fora.length || !r || !r.c || r.mc >= r.mg) return "";
  const anos = Object.keys(p.per).filter((a) => /^\d{4}$/.test(a) && (p.per[a] || {}).c && +a < Math.min(...fora)).map(Number);
  return anos.length ? `A média da verba vai até dezembro de ${Math.max(...anos)}.` : "";
};
const semExercicio = (p, k) => semBolso(p, k) || (p.k === "d" || p.k === "s") && !(((p.per || {})[k] || {}).mg);
const gastosTxt = (p, k) => (semViagem(p, k) ? "sem viagens no Portal" : aEspera(p, k) ? "ainda não publicados" : ((p.per || {})[k] || {}).c ? "só parte do período" : "não publicados");
// a fonte não mostra a verba da pessoa (campo vn) e não há mês de gasto no período (a mesma regra do app.js, naoListada)
const naoListada = (p, k) => { const r = (p.per || {})[k]; return !!r && !r.mc && !r.c && (p.vn || []).some((m) => k === "leg" || String(Math.floor(m / 100)) === k); };
const gastosNaoLidos = (p, k) => {
  if (semVerbaLida(p) || aEspera(p, k) || naoListada(p, k) || semViagem(p, k)) return true;
  if (p.k === "a") return ASSEMBLEIA_SEM_VERBA.has(p.uf);
  const c = p.k === "v" ? (CAM.meta.cidades || {})[p.cid] : null;
  return !!c && !c.sem_verba && (c.verba_fora || []).some((x) => k === "leg" || x === k);
};

const pessoas = [...D.p, ...CAM.p, ...PRE.p, ...deputadosEstaduais, ...governadores, ...judiciario];
// quem só tem o que vai para o bolso (a Prefeitura e o governo do estado não publicam os gastos por pessoa)
const soBolso = (p) => p.k === "p" || p.k === "g" || p.k === "t"; // Judiciário: as diárias ficam à parte, fora do total
const porId = new Map(pessoas.map((p) => [p.id, p]));
function periodoPadrao(p) {
  if (p.per["2025"] && p.per["2025"].m >= 1) return "2025";
  const anos = Object.keys(p.per).filter((a) => a !== "leg" && p.per[a] && p.per[a].m > 0).sort(); // "leg" é o mandato todo
  return anos[anos.length - 1];
}
function rotuloPessoa(p) {
  const cid = p.cid ? cidades[p.cid] : null;
  if (p.k === "v") return `${p.g} ${cid ? deCidade(p.cid, cid.n) : ""}${p.pt ? ` · ${p.pt}` : ""}`.replace(/\s+/g, " ").trim();
  if (p.k === "p") return /Prefeit/.test(p.g) || !cid ? p.g : `${p.g} · Prefeitura ${deCidade(p.cid, cid.n)}`;
  if (p.k === "a") return `${p.g} ${deUF(p.uf)}${p.pt ? ` · ${p.pt}` : ""}`;
  if (p.k === "g") return `${p.g}${p.pt ? ` · ${p.pt}` : ""}`;
  if (p.k === "t") return p.g;
  if (p.k === "e") return `${p.g}${p.pt ? ` · ${p.pt}` : ""}`;
  return `${p.g}${p.pt || p.uf ? ` · ${[p.pt, p.uf].filter(Boolean).join("-")}` : ""}`;
}
const GASTOS = { d: "em gastos do mandato (cota parlamentar e outros)", s: "em gastos do mandato (cota parlamentar e outros)", e: "em viagens oficiais", j: "em gastos dos cargos", v: "com a verba do gabinete", a: "com a verba do gabinete" };
// Judiciário: a folha do órgão (ou a cópia dela no DadosJusBr)
const viaDJB = (v) => /^DadosJusBr/.test(v || ""); // "DadosJusBr" ou "DadosJusBr e consulta oficial" (STM): nos dois, crédito e licença do DadosJusBr
const fonteJ = (p) => { const o = ORGAOS_J[p.org] || {}; return `da folha ${o.sigla === "PGR" ? "do MPF" : `do ${o.sigla || p.org}`}${viaDJB(o.via) ? (Object.values(o.fonte_mes || {}).some((u) => !/dadosjusbr/i.test(u)) ? " (via DadosJusBr e consulta oficial)" : " (via DadosJusBr)") : ""}`; };
const FONTE = { d: "da Câmara dos Deputados", s: "do Senado Federal", e: "do Portal da Transparência", j: "do Congresso e do Portal da Transparência", g: "do Estado" };
// o mesmo topo de contracheque que o app.js desenha (secContracheque/resumoTopo), com os números do período padrão
const partidoUF = (p) => {
  const cid = p.cid ? cidades[p.cid] : null;
  if (p.k === "e") return p.pt ? `${p.pt} · governo federal` : "Governo federal";
  if (p.k === "v") return `${p.pt || "sem partido"} · ${(cid || {}).n || "vereador"}`;
  if (p.k === "p") return p.pt || `Prefeitura ${cid ? deCidade(p.cid, cid.n) : ""}`;
  if (p.k === "a" || p.k === "g") return p.pt ? `${p.pt}-${p.uf}` : p.uf;
  if (p.k === "t") return (ORGAOS_J[p.org] || {}).n || p.org;
  return `${p.pt || "sem partido"}-${p.uf}`;
};
const gastosNome = (p) => ({ e: "gastos do cargo", j: "gastos dos cargos", p: "gastos do cargo", g: "gastos do cargo", t: "diárias" })[p.k] || "gastos do mandato";
// governador sem a folha (Amapá, Mato Grosso e Tocantins): o salário da lei, e não o que foi pago
const rotuloValor = (p) => (p.k === "g" && p.fonte === "lei" ? "Salário do cargo por mês" : soBolso(p) ? "Recebe por mês" : "Custo por mês");
const nomeK = (k, p) => quando(k, p).replace(/^Em/, "em");
// pagamento único (ver UNICOS no app.js): a ajuda de custo de deputado e senador, paga de uma vez, fica fora do "por mês"
const UNICOS = { d: ["ajuda_de_custo"], s: ["ajuda_de_custo"], v: ["pagamento_unico"] };
const somaUnicos = (p, k, r) => {
  const q = p.k === "j" ? porId.get(((p.cg || [])[1] || {}).id) : p;
  const lista = q && UNICOS[q.k];
  if (!lista) return 0;
  const cats = q === p ? r.cats : ((q.per || {})[k] || {}).cats || {};
  return lista.reduce((s, c) => s + (cats[c] || 0), 0);
};
// O corpo do contracheque no HTML (o que o app.js desenha em secContracheque): item por item, por mês, no período padrão; o ano a ano; e as notas que valem
// para a pessoa. Os mesmos números e as mesmas regras do app.js (porMes, catsMes sem o pagamento único, "não publicados" e não R$ 0). Só o que é da pessoa.
const ORDEM_GANHA_P = ["salario", "subsidio", "folha_total", "vantagens_pessoais", "abono_permanencia", "indenizacoes", "vantagens_eventuais", "decimo_terceiro", "ferias", "jetons",
  "auxilio_moradia", "auxilios", "auxilios_folha", "ajuda_de_custo", "pagamento_unico", "outros_rendimentos", "outras"];
const ORDEM_CUSTA_P = ["cota_parlamentar", "diarias", "outros_gastos_mandato", "viagens_oficiais", "verba_gabinete"];
const MEDIA_PAGA_P = new Set(["decimo_terceiro", "ferias"]);
const nomesCats = (p) => ({ ...(ASS.meta.categorias || {}), ...(CAM.meta.categorias || {}), ...(p.k === "t" ? { ...D.meta.categorias, ...((JUD.meta || {}).categorias || {}) } : { ...((JUD.meta || {}).categorias || {}), ...D.meta.categorias }), ...(p.k === "g" ? CATS_G : {}) });
const semVerbaDaCasa = (p) => (p.k === "v" ? ((CAM.meta.cidades || {})[p.cid] || {}).sem_verba : p.k === "a" ? (estados[p.uf] || {}).sem_verba : "") || "";
const NOMES_FONTE_P = { deputados: "deputados", vereadores: "vereadores", verba: "verba do gabinete", subsidio: "salário", folha: "folha de pagamento", gastos: "gastos do mandato", gabinetes: "gabinetes", funcionarios: "funcionários", equipe: "equipe",
  lei_subsidio: "lei do salário", verba_regra: "regras da verba", lista: "quem está no cargo", mandatos: "mandatos", legislatura: "legislatura", servidores: "servidores", presenca: "presença",
  alimentacao: "auxílio-alimentação", combustivel: "combustível", custeio: "custeio do gabinete", ceap: "cota do gabinete (CEAP)", cota: "cota do gabinete", viap: "verba indenizatória (VIAP)",
  qbm: "quota básica mensal (QBM)", qbm_normas: "regras da QBM", sdp: "portal da transparência",
  gratificacao: "lei da gratificação", auxilio_saude: "lei do auxílio-saúde", ferias: "lei das férias", verba_lei: "lei da verba", api: "API da transparência", cotas: "cotas parlamentares" };
// a equipe estimada dos senadores está em revisão (a mesma constante do app.js)
const AVISO_EQUIPE_SENADO = "Estamos revendo a estimativa da equipe dos senadores: em muitos casos, o valor está errado. A correção sai em janeiro.";
function detalhePessoaHTML(p, k, r) {
  // Só onde as notas da página viva podem ser reproduzidas inteiras: "o HTML não diz menos nem diferente do que o app". Ficam só com o topo (como antes) os dois cargos
  // somados, o Judiciário (notas por órgão: TSE e CNJ só recebem a diferença), o governador (a lei, as viagens e a folha de cada estado) e quem tem outro cargo ligado (p.rel, p.j)
  if (!r || p.k === "j" || p.k === "t" || p.k === "g" || p.rel || p.j) return "";
  const nomes = nomesCats(p), rateio = D.meta.rateio || {};
  const unicos = {};
  for (const c of UNICOS[p.k] || []) if (r.cats[c]) unicos[c] = r.cats[c];
  const catsMes = { ...r.cats };
  for (const [c, v] of Object.entries(unicos)) { catsMes[c] -= v; if (Math.abs(catsMes[c]) < 0.5) delete catsMes[c]; }
  for (const [c, v] of Object.entries(catsFora(r))) if (catsMes[c] !== undefined) { catsMes[c] -= v; if (Math.abs(catsMes[c]) < 0.5) delete catsMes[c]; } // meses fora da média: no total, fora do por mês
  const nomeC = (c) => { const n = (nomes[c] || { nome: c }).nome; return (p.k === "v" || p.k === "a") && c === "auxilios" ? "Auxílios" : c === "decimo_terceiro" && MEDIA_PAGA_P.has(c) ? `${n} (média por mês)` : c === "ferias" ? n.replace(/ \((.*)\)$/, " (média por mês; $1)").replace(/^(Férias)$/, "$1 (média por mês)") : n; };
  const linha = (c, div) => (catsMes[c] && div ? `<tr><td>${esc(nomeC(c))}</td><td class="num">${rateio[c] ? "≈ " : ""}${esc(reais(catsMes[c] / div))}</td></tr>` : "");
  const sem = (nome, valor, det) => `<tr><td>${esc(nome)}<small class="tabela-gov__obs">${esc(det)}</small></td><td class="num">${esc(valor)}</td></tr>`;
  const inc = parciais(p, k);
  const gm = naMedia(r, "g") ? (r.g - fora(r).g - somaUnicos(p, k, r)) / naMedia(r, "g") : 0, cm = naMedia(r, "c") ? (r.c - fora(r).c) / naMedia(r, "c") : 0;
  const ganha = semBolso(p, k) ? sem("Salário", "—", fraseSemBolso(p, k)) : inc.g === 2 ? sem("Salário e auxílios", INC, "Os meses deste período ainda estão sendo lançados.") : ORDEM_GANHA_P.map((c) => linha(c, naMedia(r, "g"))).join("");
  let custa;
  if (inc.c === 2) custa = sem(maiuscula(gastosNome(p)), INC, "Os meses deste período ainda estão sendo lançados.");
  else if (p.k === "p") custa = sem("Carro oficial, viagens e equipe", "não publicados", "A Prefeitura não informa esses gastos por pessoa.");
  else if (p.k === "t") custa = r.cats.diarias ? linha("diarias", naMedia(r, "c")) : sem(nomes.diarias ? nomes.diarias.nome : "Diárias", "nenhuma", "nenhuma diária no período");
  else if (p.k === "g") custa = sem("Residência oficial, carro, segurança e viagens", "não publicados", "O Estado não informa esses gastos por pessoa.");
  else if (semVerbaDaCasa(p)) custa = sem("Verba de gabinete", "não há", semVerbaDaCasa(p));
  else if (gastosNaoLidos(p, k)) custa = sem(maiuscula(gastosNome(p)), gastosTxt(p, k), aEspera(p, k) ? "A fonte ainda não publicou." : semViagem(p, k) ? notaViagens(p, k) : r.c ? `A fonte não traz a verba de todo o período.${r.mc < r.mg ? ` O custo total usa a média dos meses lidos, ${reais(cm)} por mês.` : ""}` : "Não aparecem na fonte que lemos.");
  else if (!soBolso(p) && semMesDeGasto(p, k)) custa = sem(maiuscula(gastosNome(p)), "—", "Sem mês de gasto neste período na fonte.");
  else custa = ORDEM_CUSTA_P.map((c) => linha(c, naMedia(r, "c"))).join("");
  const tituloCusta = p.k === "t" ? "Diárias de viagem (à parte, fora do total)" : `${maiuscula(gastosNome(p))}, pagos com dinheiro público`;
  const total = soBolso(p) ? gm : gm + cm;
  const tab = (rot, linhas) => `<div class="rolagem" tabindex="0" role="region" aria-label="${esc(rot)}"><table class="tabela-gov"><tbody>${linhas}</tbody></table></div>`;
  const partes = [`<section class="bloco" id="itens-previa"><h2 class="h3">Item por item, por mês, ${esc(nomeK(k, p))}</h2>`
    + `<p class="discreto pequeno">Cada valor é a média por mês do período (o total ÷ os meses com pagamento${parciais(p, k).g || parciais(p, k).c ? ", sem os meses em fechamento" : ""}), em valor bruto.</p>`
    + tab("Vai para o bolso, por mês", `<tr><th colspan="2">Vai para o bolso</th></tr>${ganha}`)
    + tab(tituloCusta, `<tr><th colspan="2">${esc(tituloCusta)}</th></tr>${custa}`)
    + `<p class="nota">${semBolso(p, k) ? "" : inc.g === 2 ? `<strong>Custo por mês: ${INC}.</strong>` : total > 0 ? `<strong>${soRecebeHTML(p, k, r) ? "Total por mês" : "Custo por mês"}: ${esc(reais(total))}.</strong>` : ""}${parciais(p, k).e === 2 ? ` À parte, a equipe do gabinete (paga a outras pessoas, fora do total): ${INC}.` : r.me ? ` À parte, a equipe do gabinete (paga a outras pessoas, fora do total): ${esc(reais((r.e - fora(r).e) / naMedia(r, "e")))} por mês${r.pm - (r.pmf || 0) > 0 ? `, em média ${esc(num((r.pm - (r.pmf || 0)) / (r.mp - (r.mpf || 0)), (r.pm - (r.pmf || 0)) / (r.mp - (r.mpf || 0)) < 10 ? 1 : 0))} pessoas` : ""}.` : ""}</p>`
    + (!semViagem(p, k) && notaViagens(p, k) ? `<p class="nota">${esc(notaViagens(p, k))}</p>` : "")
    + (r.me && p.k === "s" && AVISO_EQUIPE_SENADO ? `<p class="aviso">${AVISO_EQUIPE_SENADO}</p>` : "")
    + (Object.keys(unicos).length ? `<p class="nota">Pago de uma vez, fora da média por mês: ${Object.entries(unicos).map(([c, v]) => `${esc((nomes[c] || { nome: c }).nome.toLowerCase())}, ${esc(reais(v))}`).join("; ")}.</p>` : "")
    + "</section>"];
    + ((p.un || []).filter((x) => Array.isArray(x) && (k === "leg" || Math.floor(x[0] / 100) === Number(k))).map(([mes, valor, txt, url, origem]) => {
      let host = ""; try { host = new URL(url).hostname.replace(/^www\./, ""); } catch (e) { /* sem link válido */ }
      const ve = { "folhavitoria.com.br": "Folha Vitória" }[host] || "";
      return `<p class="nota">${esc(`${mesNum(mes)}, ${reais(valor)}: ${txt} `)}${/^https?:/.test(url || "") ? linkExt(url, origem === "imprensa" ? `Ver a notícia${ve ? ` (${ve})` : ""}` : "Ver a lei") : ""}</p>`; }).join(""))
  // notas que valem para a pessoa (as mesmas do app.js, secContracheque)
  const notas = [], avisos = [];
  const casa = p.k === "v" ? (CAM.meta.cidades || {})[p.cid] : p.k === "a" ? estados[p.uf] : p.k === "p" ? (PRE.meta.cidades || {})[p.cid] : null;
  if (r.mg < r.m && p.k !== "e" && !soBolso(p) && !bolsoAEspera(p, k) && !(folhaRio(p) && !fraseSemContracheque(p, k))) notas.push(folhaRio(p) ? fraseSemContracheque(p, k) : `Em ${r.m - r.mg} ${r.m - r.mg === 1 ? "mês" : "meses"} não houve salário (licença, por exemplo), mas o gabinete continuou funcionando. Cada média usa os seus próprios meses.`);
  if (p.k === "e") {
    notas.push(p.tp === "pr" ? "O presidente viaja no avião presidencial, e a estrutura da Presidência é paga à parte. Esses custos não aparecem no nome dele: aqui entra o que ele recebe."
      : "Ministros não têm cota parlamentar nem verba de gabinete. Entram o salário, os jetons de conselhos e as viagens oficiais (diárias e passagens). Voos da FAB não têm custo publicado.");
    const ate = D.meta.ultimo_mes_executivo; if (ate) notas.push(`O Portal da Transparência publica os salários com uns 2 meses de atraso: dados até ${mesNum(ate)}.`);
  }
  if ((p.k === "d" || p.k === "s") && p.im) {
    const anos = k === "leg" ? Object.keys(p.im) : [k];
    const fr = anos.filter((a) => p.im[a]).map((a) => (p.k === "d" ? `${a}: apartamento funcional por ${p.im[a]} dias` : `${a}: ${p.im[a] === "Utilizou" ? "usou" : "não usou"} imóvel funcional`));
    if (fr.length) notas.push("Moradia em Brasília", ...fr);
  }
  if (p.k === "p" && casa) {
    const ult = casa.ultimo_mes;
    const um = ([g, de, ate]) => `${g} ${p.x && ate === ult ? `desde ${mesNum(de)}` : de === ate ? `em ${mesNum(de)}` : `de ${mesNum(de)} a ${mesNum(ate)}`}`;
    notas.push(p.cg.length > 1 ? `Cargos desde 2025: ${p.cg.map(um).join("; ")}.` : `${um(p.cg[0])}.`);
    const cong = (FONTES_CONGELADAS.split(" ").find((x) => x.startsWith(`prefeituras/${slugTxt(casa.n || "").replace(/-/g, "_")}:`)) || "").split(":")[1];
    if (cong) notas.push(`Folha até ${mesNum(Number(cong))}: a fonte parou de publicar. O site mostra o último dado publicado (ver Atualização dos dados).`);
    if (p.ced) avisos.push(["Parte do salário (ou todo ele) vem de outro órgão. ", `Em ${p.ced} ${p.ced === 1 ? "mês" : "meses"}, a Prefeitura pagou a ${p.n} só uma parte do que o cargo paga, ou nada: ${p.rel ? "como vereador licenciado, pode continuar recebendo pela Câmara" : "quem é servidor de outro órgão costuma continuar recebendo o salário de lá"}. Por isso fica fora das comparações.`]);
    avisos.push(["", "A Prefeitura publica quanto cada servidor recebe, mês a mês, com o nome. Não publica os gastos por pessoa (carro oficial, viagens, equipe): aqui entra só o que vai para o bolso."]);
    if (casa.salario_nota) notas.push(casa.salario_nota);
    for (const n of casa.notas || []) notas.push(n);
    notas.push(`Dados da Prefeitura ${deCidade(p.cid, (cidades[p.cid] || {}).n || "")} até ${mesNum(casa.ultimo_mes)}.`);
  }
  if ((p.k === "v" || p.k === "a") && casa) {
    const sub = casa.subsidio || [], ult = sub[sub.length - 1], prim = sub[0];
    const oc = (p.oc || []).length && !((p.oc || []).length === 1 && p.oc[0][0] <= `${casa.inicio}01` && !p.oc[0][1])
      ? p.oc.map(([a, b]) => { const d = (x) => `${x.slice(6, 8)}/${x.slice(4, 6)}/${x.slice(0, 4)}`; return b ? (a === b ? `em ${d(a)}` : `de ${d(a)} a ${d(b)}`) : `desde ${d(a)}`; }).join("; ") : null;
    if (oc) notas.push(`${p.sup ? "Suplente. " : ""}No cargo ${oc}${p.gab ? ` (gabinete ${p.gab})` : ""}. ${casa.subsidio_folha ? "O salário é o que a folha pagou em cada mês." : casa.pago_em_licenca ? "O salário é o subsídio de cada mês em que a folha da Câmara pagou, também nos meses de licença." : "O salário conta só os dias no cargo."}`);
    const grupoTxt = p.k === "v" ? `vereadores ${deCidade(p.cid, (cidades[p.cid] || {}).n || "")}` : `${depUF(p.uf)} ${deUF(p.uf)}`;
    const igual = !casa.subsidio_folha && ult ? `O salário é o mesmo para todos os ${grupoTxt}: ${brl(ult[1])} por mês desde ${mesNum(ult[0])}${sub.length > 1 ? ` (${brl(prim[1])} em ${mesNum(prim[0])})` : ""}. ` : "";
    if (igual || casa.salario_nota) { const t = `${igual}${casa.salario_nota || ""}`; (/não (aparece|aparecem|entra|entram|abre|é publicad|são publicad)/i.test(t) ? avisos : notas).push(["", t]); }
    if (p.obs) notas.push(String(p.obs)); // a observação da pessoa que vem nos dados (ex.: licenciado, a folha continua pagando), como vem
    for (const n of casa.notas || []) notas.push(n);
    notas.push(`Dados da ${casa.casa} até ${mesNum(casa.ultimo_mes)}.`);
    const idFora = p.k === "a" ? `assembleias/${String(p.uf).toLowerCase()}` : `vereadores/${slugTxt(casa.n || "").replace(/-/g, "_")}`;
    if (FORA_DE_DIA[idFora]) notas.push({ html: foraDeDiaHTML(idFora) });
  }
  if (p.q) notas.push(p.k === "p" ? `No mês da saída, recebeu mais ${reais(p.q[1])} de acertos (férias, 13º proporcional e outros). Esse valor não entra nas médias.` : `Depois de deixar o cargo, recebeu mais ${reais(p.q[1])} em ${p.q[0]} ${p.q[0] === 1 ? "mês" : "meses"} (acertos da saída e quarentena). Esse valor não entra nas médias.`);
  if (rateados(r, rateio)) notas.push(`≈ ${rateados(r, rateio)} Dividimos o total do ano pelos meses com salário: é uma aproximação.`);
  const nota = (n) => (n && n.html ? `<p class="nota">${n.html}</p>` : `<p class="nota">${esc(typeof n === "string" ? n : n[1])}</p>`);
  const aviso = ([forte, t]) => `<p class="aviso${forte ? " aviso--forte" : ""}">${forte ? `<strong>${esc(forte)}</strong>` : ""}${esc(t)}</p>`;
  const fontes = Object.entries((casa && casa.fontes) || {}).filter(([, u]) => /^https?:/.test(u || "")).map(([c, u]) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(NOMES_FONTE_P[c] || c.replace(/_/g, " "))}&nbsp;↗</a>`);
  if (notas.length || avisos.length || fontes.length) partes.push(`<section class="bloco" id="notas-previa">${avisos.map((a) => aviso(a)).join("")}${notas.map(nota).join("")}${fontes.length && p.k !== "p" ? `<p class="nota">Fontes: ${fontes.join(", ")}.</p>` : ""}</section>`);
  return partes.join("");
}
const rateados = (r, rateio) => Object.keys(r.cats).filter((c) => rateio[c]).map((c) => rateio[c]).join(" ");
function previaPessoa(p, k, r, texto) {
  const foto = p.f ? `<img src="${esc(daRaiz(p.f))}" alt="" referrerpolicy="no-referrer">` : "";
  const rotulo = exercicioSemFolha(p) ? `Governo ${deUF(p.uf)}` : { e: "Contracheque do cargo", j: "Contracheque dos dois cargos, somados", p: "Contracheque do cargo", g: "Contracheque do cargo", t: "Contracheque do cargo" }[p.k] || "Contracheque do mandato";
  let resumo = "";
  if (r) {
    const gm = naMedia(r, "g") ? (r.g - fora(r).g - somaUnicos(p, k, r)) / naMedia(r, "g") : 0, cm = naMedia(r, "c") ? (r.c - fora(r).c) / naMedia(r, "c") : 0, salMin = (D.meta.salario_minimo || {})[k];
    // Câmara sem a verba na fonte que lemos (verba_nome nulo e sem sem_verba): "não publicados", e não R$ 0 (a mesma regra do app.js, verbaNaoLida)
    const naoLida = gastosNaoLidos(p, k), inc = parciais(p, k);
    // "não há" (a Câmara não tem a verba) ou "—" (nenhum mês de gasto): nunca R$ 0 (a mesma regra do app.js, gastosTxt)
    const semNumero = soBolso(p) ? "" : semVerbaDaCasa(p) ? "não há" : semMesDeGasto(p, k) ? "—" : "";
    // a barra dividida (bolso e gastos) e o valor embaixo de cada pedaço, como no app.js (resumoTopo)
    const parte = `${(gm + cm > 0 ? (gm / (gm + cm)) * 100 : 100).toFixed(1)}%`;
    const partes = soBolso(p)
      ? '<div class="resumo-divisao" style="--parte:100%" aria-hidden="true"><span class="resumo-divisao__ganha"></span></div>'
        + `<ul class="resumo-partes resumo-partes--um"><li class="resumo-parte--ganha"><strong>${esc(reais(gm))}</strong><span>tudo para o bolso</span></li></ul>`
      : `<div class="resumo-divisao" style="--parte:${parte}" aria-hidden="true"><span class="resumo-divisao__ganha"></span><span class="resumo-divisao__custa"></span></div>`
        + `<ul class="resumo-partes" style="--parte:${parte}" aria-label="De onde vem o custo"><li class="resumo-parte--ganha"><strong>${inc.g === 2 ? INC : esc(reais(gm))}</strong><span>para o bolso</span>${inc.g === 2 && soDezembro(p, k) ? `<small>${esc(fraseSoDezembro(p, k))}</small>` : mediaAteHTML(p, inc, "g")}</li>`
        + (inc.c === 2 ? `<li class="resumo-parte--custa resumo-parte--texto"><strong>${INC}</strong><span>${gastosNome(p)}</span></li></ul>`
          : naoLida ? `<li class="resumo-parte--custa resumo-parte--texto"><strong>${gastosTxt(p, k)}</strong><span>${gastosNome(p)}</span></li></ul>`
          : semNumero ? `<li class="resumo-parte--custa resumo-parte--texto"><strong>${semNumero}</strong><span>${gastosNome(p)}</span></li></ul>`
          : `<li class="resumo-parte--custa"><strong>${esc(reais(cm))}</strong><span>em ${gastosNome(p)}</span>${mediaAteHTML(p, inc, "c")}</li></ul>`);
    const gk = p.k === "g" ? (p.gp || {})[k] : undefined;
    const como = gk === undefined ? "" : gk === null ? ` (como vice e como ${CARGO_G.gov[p.fem].toLowerCase()})` : (gk === "gv") !== (p.tp === "vice") ? ` (como ${CARGO_G[gk === "gv" ? "vice" : "gov"][p.fem].toLowerCase()})` : "";
    // a mesma estrutura do app.js (resumoTopo, proposta B): à esquerda o número e a divisão que o explica; à direita (a partir de 980 px) o
    // contexto, que aqui só tem os salários mínimos (a mediana e a posição vêm com os dados do app)
    // a frase antes do número (mesma regra do app.js, fraseRecebe): o que recebe e o que usa em gastos, ou só o que existe
    const frase = soBolso(p) || inc.g === 2 || inc.c === 2 ? "" : naoLida && gm > 0 ? `Recebe ${reais(gm)} por mês, bruto. ${aEspera(p, k) ? `A fonte ainda não publicou os ${gastosNome(p)} deste período.` : (p.per[k] || {}).c ? `A fonte traz os ${gastosNome(p)} só de parte do período.${verbaAteAno(p, k) ? ` ${verbaAteAno(p, k)}` : ""}` : `Os ${gastosNome(p)} não aparecem na fonte que lemos.`}` : gm > 0 && cm > 0 ? `Recebe ${reais(gm)} por mês, bruto, e usa mais ${reais(cm)} em ${gastosNome(p)}.` : gm > 0 ? `Recebe ${reais(gm)} por mês, bruto.`
      : cm > 0 ? `Usa ${reais(cm)} por mês em ${gastosNome(p)}. A fonte não traz salário neste período.` : "";
    resumo = semBolso(p, k) ? `<div class="conta__resumo"><div class="conta__resumo-principal"><p class="rotulo">${cm ? `${maiuscula(gastosNome(p))} por mês` : "Vai para o bolso por mês"} ${esc(nomeK(k, p))}</p><p class="resumo-valor">${cm ? esc(reais(cm)) : "—"}</p>`
        + '<ul class="resumo-partes resumo-partes--um"><li class="resumo-parte--ganha resumo-parte--texto"><strong>—</strong><span>para o bolso</span></li></ul>' + `<p class="discreto pequeno">${esc(fraseSemBolso(p, k))}</p></div></div>`
      : `<div class="conta__resumo conta__resumo--duas"><div class="conta__resumo-numero">${frase ? `<p class="resumo-frase">${esc(frase)}</p>` : ""}<p class="rotulo">${soBolso(p) ? rotuloValor(p) : soRecebeHTML(p, k, r) ? "Vai para o bolso por mês" : inc.c === 2 && inc.g !== 2 ? "Recebe por mês" : "Custo total por mês"} ${esc(nomeK(k, p))}${esc(como)}</p>`
      + `<p class="resumo-valor${inc.g === 2 ? " resumo-valor--texto" : ""}">${inc.g === 2 ? INC : esc(reais(p.k === "t" ? gm : gm + cm))}</p><div class="conta__resumo-origem">${partes}</div></div>`
      + `<div class="conta__resumo-contexto">${salMin && inc.g !== 2 ? `<div class="resumo-linha"><p class="resumo-sm">Equivale a ${smTxt((p.k === "t" ? gm : gm + cm) / salMin)} salários mínimos por mês</p></div>` : ""}</div></div>`;
  }
  // o link da fonte oficial, na linha do cargo (como no app.js)
  const otE = !r && p.k === "g" ? (GOV.e.find((x) => x.uf === p.uf) || {}) : {};
  const otP = otE.ot && otE.oc && otE.oc[otE.ot.i] && otE.oc[otE.ot.i].id === p.id ? otE.ot : null;
  const oficial = otP ? ["Folha do tribunal", otP.u] : p.o ? [p.k === "g" ? (p.fonte === "lei" ? "Fonte do salário" : "Folha de pagamento") : "Página oficial", p.o] : null;
  return `<article class="cartao conta" id="previa" data-id="${esc(p.id)}" data-k="${esc(k || "")}">`
    + `<div class="conta__topo conta__topo--pessoa"><span class="avatar avatar--g" aria-hidden="true">${esc(iniciais(p.n))}${foto}</span>`
    + `<div><p class="rotulo">${rotulo}</p><h1 class="conta__nome">${esc(p.n)}</h1><div class="conta__sub"><span>${esc(`${p.g} · ${partidoUF(p)}`)}</span>`
    + `${p.x ? '<span class="etiqueta">No cargo</span>' : '<span class="etiqueta etiqueta--fora">Fora do cargo hoje</span>'}`
    + `${oficial ? `<a href="${esc(oficial[1])}" target="_blank" rel="noopener" class="pequeno conta__oficial">${esc(oficial[0]).replace(/ /g, "&nbsp;")}&nbsp;↗</a>` : ""}</div></div></div>`
    + resumo
    + `<p class="conta__texto">${esc(texto)}</p>`
    + (r ? `<p class="conta__texto">Dados até ${esc(MESES[(ultimoDe(p) % 100) - 1])}/${Math.floor(ultimoDe(p) / 100)}.${oficial ? ` Fonte oficial: <a href="${esc(oficial[1])}" target="_blank" rel="noopener">${esc(oficial[0])}</a>.` : ""}</p>` : "")
    + (r && p.k === "t" ? foraDeDiaP(`judiciario/${String(p.org || "").toLowerCase()}`) : "")
    + '<p class="carregando" role="status">Carregando os números oficiais…</p></article>'
    + detalhePessoaHTML(p, k, r);
}
// Título da página de cada pessoa: o nome, o cargo e o lugar (as palavras que se digitam na busca). A mesma regra do app.js (tituloPessoa).
const minuscula = (g) => (g || "").charAt(0).toLowerCase() + (g || "").slice(1).replace(/(?<!Distrito )\b(Municipal|Geral|Chefe|Especial|Estadual|Federal|Distrital)\b/g, (m) => m.toLowerCase());
// o cargo já traz o lugar ("Governador de Mato Grosso", "Prefeito do Recife"): não repete
const comLugar = (g, lugarTxt, nome) => (nome && g.includes(nome) ? g : `${g} ${lugarTxt}`.trim());
// o período de quem já deixou o cargo ("de 2023 a 2027"), para o título e a descrição não dizerem no presente que a pessoa governa
const periodoG = (p) => { const a = String(p.cg[0][1]).slice(0, 4), b = String((p.cg[p.cg.length - 1][2] || "")).slice(0, 4); return !b ? `desde ${a}` : a === b ? `em ${a}` : `de ${a} a ${b}`; };
// o período com as datas completas, para as descrições ("de 06/12/2026 a 06/01/2027"); da saída de que só se sabe o mês (o 4º item de cg), o mês
const datasG = (p) => { const de = dataBR(p.cg[0][1]), u = p.cg[p.cg.length - 1], ate = u[2] ? String(u[2]) : "";
  return !ate ? `desde ${de}` : `de ${de} a ${u[3] ? `${MESES[Number(ate.slice(5, 7)) - 1]} de ${ate.slice(0, 4)}` : dataBR(ate)}`; };
// quem só esteve "em exercício" e não tem nenhum mês na folha (o presidente da Assembleia de Alagoas, 12/2026): sem contracheque e sem "quanto recebe(u)".
// Quem recebe pelo tribunal (e.ot, o Rio) tem o valor de lá e fica como os outros. A mesma regra no app.js.
function exercicioSemFolha(p) {
  if (p.k !== "g" || !p.cg.every((c) => c[0] === "exercicio") || Object.keys(p.per || {}).length) return false;
  const e = GOV.e.find((x) => x.uf === p.uf) || {};
  return !(e.ot && e.oc[e.ot.i] && e.oc[e.ot.i].id === p.id);
}
function tituloPessoa(p) {
  const g = minuscula(p.g), cid = p.cid ? cidades[p.cid] : null, de = cid ? deCidade(p.cid, cid.n) : "";
  let quem, fim = "quanto ganha e quanto custa";
  if (p.k === "d" || p.k === "s") { quem = `${g}, ${p.uf}`; fim = "salário e gastos do mandato"; }
  else if (p.k === "a") { quem = `${g}, ${p.uf}`; fim = ASSEMBLEIA_SEM_VERBA.has(p.uf) ? "quanto recebe" : "salário e gastos do mandato"; }
  else if (p.k === "v") { quem = comLugar(g, de, cid && cid.n); fim = semVerbaLida(p) ? "quanto recebe" : "salário e verba do gabinete"; }
  else if (p.k === "p") { quem = /^(vice-)?prefeit/i.test(p.g) ? comLugar(g, de, cid && cid.n) : `${minuscula(p.g.split(",")[0])}, Prefeitura ${de}`.replace(/, Prefeitura $/, ""); fim = "quanto recebe"; }
  else if (p.k === "g") { quem = comLugar(g, deUF(p.uf), ESTADOS[p.uf]); fim = "quanto recebe"; if (!p.x) { quem += `, ${periodoG(p)}`; fim = "quanto recebeu"; } } // quem saiu: o período, não o presente
  else if (p.k === "t") { quem = g; fim = "quanto recebe"; }
  else quem = g; // governo federal (e) e dois cargos (j)
  if (exercicioSemFolha(p)) return `${p.n}, ${g}${p.x ? "" : `, ${periodoG(p)}`} | Contas do Poder`; // o título não promete valor
  return `${p.n} (${quem}): ${fim} | Contas do Poder`;
}
function descricaoPessoa(p, k, r, texto, rotulo) {
  const MAX = 155;
  if (!r && p.k === "g") {
    const e = GOV.e.find((x) => x.uf === p.uf) || {};
    const gova = p.fem ? "governadora" : "governador";
    if (p.x && e.recebe && e.recebe.incerto && e.gov.id === p.id) return `${p.n} exerce o cargo de ${gova} ${deUF(p.uf)} desde ${dataBR(e.recebe.desde)}. Não sabemos se recebe o subsídio de ${gova} ou o de deputado estadual.`;
    // quem só esteve em exercício, sem pagamento na folha do governo: não há "quanto recebeu"
    if (!p.x && !e.ot && p.cg.every((c) => c[0] === "exercicio")) return `${maiuscula(gova)} em exercício ${deUF(p.uf)} ${datasG(p)}. Não há pagamentos a ${p.n} na folha do governo do Estado publicada até ${MESES[(p.um % 100) - 1]} de ${Math.floor(p.um / 100)}.`;
  }
  if (!r && p.k === "g" && !p.x && texto.length > MAX) return `${p.n} governou ${aUF(p.uf)} em exercício ${datasG(p)}. Quanto recebeu, com números oficiais e a fonte de cada valor.`; // quem saiu: no passado
  if (!r) return texto.length <= MAX ? texto : `Veja quanto ${p.n} recebe e quanto custa por mês, com números oficiais e a fonte de cada valor.`;
  const gm = naMedia(r, "g") ? (r.g - fora(r).g - somaUnicos(p, k, r)) / naMedia(r, "g") : 0, cm = naMedia(r, "c") ? (r.c - fora(r).c) / naMedia(r, "c") : 0, quando_ = nomeK(k, p);
  const fonte = p.k === "v" ? `da ${casaDoVereador(p)}` : p.k === "a" ? `da ${(estados[p.uf] || {}).casa || "Assembleia Legislativa"}`
    : p.k === "p" ? `da Prefeitura ${deCidade(p.cid, (cidades[p.cid] || {}).n || "")}` : p.k === "t" ? fonteJ(p) : p.k === "g" ? (p.fonte === "lei" ? "da lei do Estado" : "da folha do Estado") : FONTE[p.k];
  const cauda = [`Dados oficiais ${fonte}, com a fonte.`, "Dados oficiais, com a fonte.", ""];
  const inc = parciais(p, k);
  const cabeca = semBolso(p, k) ? `${semContracheque(p, k) ? `Não achamos o contracheque ${quando_}.` : fraseSemBolso(p, k)}${cm ? ` Gastos do mandato: ${reais(cm)} por mês.` : ""}` : inc.g === 2 ? `Os números ${quando_} ainda estão em fechamento.`
    : (soBolso(p) || !cm || inc.c === 2 || gastosNaoLidos(p, k))
    ? `${p.k === "g" && p.fonte === "lei" ? "O salário oficial do cargo foi de" : "Recebeu"} ${reais(gm)} por mês ${quando_}, bruto.`
    : `Custou ${reais(gm + cm)} por mês ${quando_}: ${reais(gm)} para o bolso e ${reais(cm)} ${GASTOS[p.k].replace(/ \(.*\)$/, "")}.`;
  const cheia = cauda.map((c) => `${cabeca} ${c}`.trim());
  return cheia.find((d) => d.length <= MAX) || cabeca;
}
// JSON-LD de pessoa: o cargo, o órgão (affiliation) e, só para quem tem foto com crédito em site/fotos/creditos.json, a imagem com o crédito
const CREDITOS_FOTOS = (() => { try { return JSON.parse(fs.readFileSync(path.join(SITE, "fotos", "creditos.json"), "utf8")).fotos || {}; } catch { return {}; } })();
function orgaoDe(p) {
  const cid = p.cid ? cidades[p.cid] : null;
  const nome = p.k === "d" ? "Câmara dos Deputados" : p.k === "s" ? "Senado Federal" : p.k === "e" || p.k === "j" ? "Governo Federal"
    : p.k === "v" ? casaDoVereador(p) : p.k === "a" ? (estados[p.uf] || {}).casa || "Assembleia Legislativa"
    : p.k === "p" ? `Prefeitura ${cid ? deCidade(p.cid, cid.n) : ""}`.trim() : p.k === "g" ? `Governo ${deUF(p.uf)}` : p.k === "t" ? (ORGAOS_J[p.org] || {}).n || p.org : null;
  return nome ? { "@type": "GovernmentOrganization", name: nome } : null;
}
function pessoaLD(p) {
  const org = orgaoDe(p), c = p.f && !/^(https?:|data:)/.test(p.f) ? CREDITOS_FOTOS[p.id] : null;
  return { "@type": "Person", name: p.n, jobTitle: p.g, ...(org ? { affiliation: org } : {}),
    ...(c ? { image: { "@type": "ImageObject", url: `${DOMINIO}/${p.f}`, creditText: [c.autor, c.licenca].filter(Boolean).join(", "), ...(c.url_licenca ? { license: c.url_licenca } : {}), ...(c.pagina ? { acquireLicensePage: c.pagina } : {}) } } : {}) };
}
// ------------------------------------------------------------------ páginas por cargo (/deputados-federais, /senadores, /ministros, /governadores, /deputados-estaduais/<uf>)
// A lista de cada cargo em HTML (nome, partido-UF, valor por mês, link para a pessoa), na ordem do ranking do site ("Quem custa mais e quem custa menos":
// custo por mês, do maior para o menor, só quem está no cargo hoje e teve pelo menos 3 meses no ano). Sem posição numerada: é uma lista, não uma
// classificação. O app.js deixa estas páginas como vêm (exceto /deputados-estaduais/<uf>, que ele desenha de novo com os dados da Assembleia).
const maiuscula = (t) => t.charAt(0).toUpperCase() + t.slice(1);
// a Câmara do vereador: o meta das Prefeituras sobrescreve o das Câmaras em `cidades` (mesmo código), por isso o nome da casa vem do meta das Câmaras
const casaDoVereador = (p) => ((CAM.meta.cidades || {})[p.cid] || {}).casa || "Câmara Municipal";
const ESTADOS_COM_PAGINA = new Set(deputadosEstaduais.filter((p) => p.x && ESTADOS[p.uf] && (estados[p.uf] || {}).casa).map((p) => p.uf));
// Assembleia cuja verba do gabinete não foi lida (nenhum deputado com gasto na fonte): ausência de dado não é zero, e a página não mostra a verba nem promete
const ASSEMBLEIA_SEM_VERBA = new Set([...ESTADOS_COM_PAGINA].filter((uf) => !deputadosEstaduais.some((p) => p.uf === uf && Object.values(p.per || {}).some((r) => r && r.c > 0))));
const ANO_LISTA = "2025"; // o mesmo ano que o ranking do site abre
const mesAno = (m) => `${MESES[(m % 100) - 1]}/${Math.floor(m / 100)}`;
const urlPessoaCargo = (p) => `/${END.p[p.id] || p.id}`;
const depUF = (uf) => (uf === "DF" ? "deputados distritais" : "deputados estaduais");
function custoMes(p, k) {
  const r = p.per && p.per[k];
  if (!r || !r.m) return null;
  const gm = naMedia(r, "g") ? (r.g - fora(r).g - somaUnicos(p, k, r)) / naMedia(r, "g") : 0, cm = naMedia(r, "c") ? (r.c - fora(r).c) / naMedia(r, "c") : 0;
  return { m: r.m, mc: r.mc, inc: parciais(p, k), gm, cm, tm: p.k === "t" ? gm : gm + cm };
}
// quem entra na lista de um cargo: no cargo hoje, com pelo menos 3 meses no ano e valor positivo; do maior custo ao menor (empate: nome).
// Câmara sem a verba na fonte que lemos: só o que vai para o bolso (como no ranking do site)
const naoVerba = (p) => (p.k === "v" ? semVerbaLida(p) : p.k === "a" ? ASSEMBLEIA_SEM_VERBA.has(p.uf) : false);
const valorLista = (x) => (naoVerba(x.p) ? x.c.gm : x.c.tm);
// a linha sem os gastos (não lidos, ou nenhum mês deles): sem o número dos gastos e sem o "custo", nunca R$ 0; na lista, ela vem depois de quem tem o custo
const semCustoTxt = (p) => (gastosNaoLidos(p, ANO_LISTA) ? gastosTxt(p, ANO_LISTA) : !semVerbaDaCasa(p) && semMesDeGasto(p, ANO_LISTA) ? "—" : "");
// na mediana e na contagem, quem tem o custo publicado (a mesma regra do app.js, semCustoNoRanking); sem ninguém com ele, todos (o que vai para o bolso)
const foraDoCusto = (p) => aEspera(p, ANO_LISTA) || naoListada(p, ANO_LISTA) || semViagem(p, ANO_LISTA) || (!soBolso(p) && !semVerbaDaCasa(p) && semMesDeGasto(p, ANO_LISTA));
const comCusto = (xs) => { const c = xs.filter((x) => !foraDoCusto(x.p)); return c.length ? c : xs; };
function listaCargo(doCargo) {
  const todos = doCargo.filter((p) => p.x && !p.ced);
  const main = todos.map((p) => ({ p, c: custoMes(p, ANO_LISTA) })).filter((x) => x.c && x.c.m >= 3 && valorLista(x) > 0 && !semExercicio(x.p, ANO_LISTA))
    .sort((a, b) => !!semCustoTxt(a.p) - !!semCustoTxt(b.p) || valorLista(b) - valorLista(a) || a.p.n.localeCompare(b.p.n, "pt-BR"));
  const ids = new Set(main.map((x) => x.p.id));
  // quem está no cargo e não teve 3 meses em ANO_LISTA (entrou depois): vem à parte, com o período mais recente que o site tem
  const extra = todos.filter((p) => !ids.has(p.id)).map((p) => {
    const ks = Object.keys(p.per || {}).filter((k) => /^\d{4}$/.test(k) && p.per[k] && p.per[k].m >= 1 && !semBolso(p, k)).sort(), k = ks[ks.length - 1];
    return { p, k: k || null, c: k ? custoMes(p, k) : null };
  }).sort((a, b) => a.p.n.localeCompare(b.p.n, "pt-BR"));
  return { main, extra, total: todos.length };
}
// C-022: nas capitais com a folha da Câmara, quanto recebe um vereador = a mediana da coluna "Vai para o bolso" da lista da página (quem está no cargo, com 3 meses ou mais em ANO_LISTA).
// O mesmo número vai no cartão do topo, no primeiro parágrafo e na descrição (o app lê <meta name="dado-capitais-bolso">, feita aqui, para não recalcular com outro critério).
// Acima do teto da Constituição para a faixa da cidade, só com a explicação da própria nota da cidade (BOLSO_EXPLICADO): sem ela, a cidade fica sem o número no topo.
// Cuiabá: a nota da cidade mostra a conta (o subsídio e duas parcelas com lei, na folha); Goiânia: a Câmara não nomeia a parcela que passa do subsídio, então fica sem o número.
const BOLSO_EXPLICADO = new Set(["5103403"]);
const BOLSO_CAPITAL = (() => {
  const med = (xs) => { const a = xs.filter((x) => x != null).sort((x, y) => x - y), m = Math.floor(a.length / 2); return !a.length ? null : a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2; };
  const out = {}, FX = (MUN.meta || {}).faixas_teto || [], tetoDep = (MUN.meta || {}).teto_deputado_estadual;
  for (const cod of Object.keys(CAM.meta.cidades || {})) {
    // onde o salário é o subsídio da lei (subsidio_folha falso), o mesmo valor e a mesma frase de salarioReal() no app: "Cada vereador recebe R$ X por mês (desde mês/ano)"
    const cc = CAM.meta.cidades[cod], sub = (cc.subsidio || [])[(cc.subsidio || []).length - 1];
    if (sub && !cc.subsidio_folha) { out[cod] = { m: sub[1], n: 0, expl: false, lei: sub[0] }; continue; }
    const main = listaCargo(CAM.p.filter((q) => String(q.cid) === cod)).main, m = med(main.map((x) => x.c.gm));
    if (!main.length || !(m > 0)) continue;
    const row = (MUN.m || []).find((r) => String(r[0]) === cod), f = row ? FX.findIndex(([lim]) => lim === null || row[3] <= lim) : -1, teto = f >= 0 ? FX[f][1] * tetoDep : null;
    const acima = teto !== null && m > teto + 1; // R$ 1 de folga: quem recebe exatamente o teto (Boa Vista, R$ 0,04 de arredondamento) não passa dele
    if (acima && !BOLSO_EXPLICADO.has(cod)) continue;
    out[cod] = { m: Math.round(m), n: main.length, expl: acima };
  }
  return out;
})();
MODELO = MODELO.replace(/<\/head>/, `<meta name="dado-capitais-bolso" content="${JSON.stringify(Object.fromEntries(Object.entries(BOLSO_CAPITAL).map(([k, v]) => [k, [v.m, v.n, v.expl ? 1 : 0, v.lei || 0]]))).replace(/&/g, "&amp;").replace(/"/g, "&quot;")}">\n</head>`);
const ponto = (t) => (/[.!?]$/.test(String(t).trim()) ? String(t).trim() : `${String(t).trim()}.`);
function tabelaCargo(rotulo, linhas, { sub = (p) => partidoUF(p), gastos = "Gastos do mandato" } = {}) {
  const semV = linhas.length > 0 && linhas.every((x) => naoVerba(x.p)); // verba não lida: sem coluna de verba e sem "custo" (ausência de dado não é zero)
  const corpo = linhas.map(({ p, c }) => `<tr><td><a href="${esc(urlPessoaCargo(p))}">${esc(p.n)}</a><small class="tabela-gov__obs">${esc(sub(p))}</small></td>`
    + (semV ? `<td class="num">${esc(reais(c.gm))}</td></tr>` : `<td class="num">${semCustoTxt(p) ? "—" : esc(reais(c.tm))}</td><td class="num">${esc(reais(c.gm))}</td><td class="num">${semCustoTxt(p) || (semVerbaDaCasa(p) ? "não há" : esc(reais(c.cm)))}</td></tr>`)).join("");
  const cab = semV ? '<th class="num">Vai para o bolso (por mês)</th>' : `<th class="num">Custo por mês</th><th class="num">Vai para o bolso</th><th class="num">${esc(gastos)}</th>`;
  return `<div class="rolagem" tabindex="0" role="region" aria-label="${esc(rotulo)}"><table class="tabela-gov"><thead><tr><th>Nome</th>${cab}</tr></thead><tbody>${corpo}</tbody></table></div>`
    + (!semV && linhas.some((x) => semCustoTxt(x.p)) && !linhas.every((x) => semCustoTxt(x.p)) ? `<p class="nota">Quem não tem o custo publicado vem no fim da lista, em ordem do que vai para o bolso.</p>` : "");
}
// quem está no cargo e não teve 3 meses no ano: nome, período e valor por mês desse período (ou "sem pagamentos registrados")
function tabelaExtra(rotulo, extra, { sub = (p) => partidoUF(p) } = {}) {
  if (!extra.length) return "";
  const corpo = extra.map(({ p, k, c }) => `<tr><td><a href="${esc(urlPessoaCargo(p))}">${esc(p.n)}</a><small class="tabela-gov__obs">${esc(sub(p))}</small></td>`
    + (c ? `<td>${esc(quando(k, p).replace(/^Em/, "em"))}</td><td class="num">${c.inc.g === 2 ? INC : esc(reais(naoVerba(p) ? c.gm : c.tm))}</td>` : '<td colspan="2">sem pagamentos registrados</td>') + "</tr>").join("");
  return `<h2 class="h3">Também no cargo, sem ${ANO_LISTA} completo (${extra.length})</h2><p class="discreto">Menos de 3 meses em ${ANO_LISTA} (entraram depois ou voltaram ao cargo): o valor por mês é o do período mais recente que o site tem, na coluna ao lado.</p>`
    + `<div class="rolagem" tabindex="0" role="region" aria-label="${esc(rotulo)}"><table class="tabela-gov"><thead><tr><th>Nome</th><th>Período</th><th class="num">Valor por mês</th></tr></thead><tbody>${corpo}</tbody></table></div>`;
}
// a trilha "Início › Deputados federais › SP", em HTML e em BreadcrumbList (a mesma regra do app.js, trilhaPessoa)
function trilhaItens(p) {
  const cid = p.cid ? cidades[p.cid] : null, caminhoCid = cid ? `/cidade/${slugTxt(cid.n)}-${String(cid.uf || p.uf || "").toLowerCase()}` : null;
  let t = [];
  if (p.k === "d") t = [["Deputados federais", "/deputados-federais"], [p.uf, null]];
  else if (p.k === "s") t = [["Senadores", "/senadores"], [p.uf, null]];
  else if (p.k === "e") t = [["Ministros", "/ministros"]];
  else if (p.k === "g") t = [["Governadores", "/governadores"], [ESTADOS[p.uf] || p.uf, `/governador/${String(p.uf).toLowerCase()}`]];
  else if (p.k === "a" && ESTADOS_COM_PAGINA.has(p.uf)) t = [[`${maiuscula(depUF(p.uf))} ${deUF(p.uf)}`, `/deputados-estaduais/${p.uf.toLowerCase()}`]];
  else if (p.k === "v" && cid && caminhoCid) t = [[`Vereadores ${deCidade(p.cid, cid.n)}`, caminhoCid]];
  else if (p.k === "p" && cid && caminhoCid) t = [[`Prefeitura ${deCidade(p.cid, cid.n)}`, caminhoCid]];
  else if (p.k === "t") t = [["Judiciário", "/judiciario"], [(ORGAOS_J[p.org] || {}).sigla || p.org, null]];
  return t.length ? [...t, [p.n, null]] : []; // o último item é a própria pessoa (a página atual); o meio sem link é só texto
}
const trilhaHTML = (itens) => `<nav class="trilha" aria-label="Você está em"><ol><li><a href="/">Início</a></li>${itens.map(([n, u], i) => (u ? `<li><a href="${esc(u)}">${esc(n)}</a></li>` : `<li${i === itens.length - 1 ? ' aria-current="page"' : ""}>${esc(n)}</li>`)).join("")}</ol></nav>`;
const trilhaLD = (itens) => ({ "@context": "https://schema.org", "@type": "BreadcrumbList", itemListElement: [["Início", "/"], ...itens].filter(([, u], i, t) => u || i === t.length - 1).map(([n, u], i) => ({ "@type": "ListItem", position: i + 1, name: n, ...(u ? { item: `${DOMINIO}${u}` } : {}) })) });

// quem tem a série mês a mês (t) num arquivo à parte (dados/pessoa/<id>.json): dados.json, camaras.json e
// assembleias.json; as prefeituras continuam inteiras (o app usa o mês a mês de todos na página da cidade)
const separados = new Set([...D.p, ...CAM.p, ...deputadosEstaduais, ...governadores.filter((p) => p.t.length)].filter((p) => p.t).map((p) => p.id));
for (const p of pessoas) {
  // deputado estadual ainda sem nome no enderecos.json: a página fica no próprio id (/est-35-300607), que o app também
  // abre; quando ganhar um nome, o id vai para "antigos" (e vira redirecionamento)
  const caminho = END.p[p.id] || (p.k === "a" ? p.id : null);
  if (!caminho) continue;
  const k = periodoPadrao(p);
  const r = k && p.per[k];
  const rotulo = rotuloPessoa(p);
  let texto;
  const otG = !r && p.k === "g" ? (GOV.e.find((x) => x.uf === p.uf) || {}) : {};
  const otU = otG.ot && otG.oc[otG.ot.i] && otG.oc[otG.ot.i].id === p.id ? otG.ot.m[otG.ot.m.length - 1] : null;
  if (otU) texto = `${rotulo}. ${p.n} ${otG.ot.ate ? "governou" : "governa"} ${aUF(p.uf)} em exercício ${otG.ot.ate ? "de" : "desde"} ${otG.oc[otG.ot.i].de.split("-").reverse().join("/")}${otG.ot.ate ? ` a ${otG.ot.ate.split("-").reverse().join("/")}` : ""}. Não ${otG.ot.ate ? "recebia" : "recebe"} o subsídio de governador: ${otG.ot.ate ? "recebia" : "recebe"} pelo ${otG.ot.orgao}, onde é ${otG.ot.como}. Em ${MESES[(otU[0] % 100) - 1]}/${Math.floor(otU[0] / 100)}, ${reais(otU[1])} brutos, antes dos descontos (folha do tribunal, copiada pelo DadosJusBr, licença CC BY 4.0).`;
  else if (!r && p.k === "g" && p.x && incerto(otG) && otG.gov.id === p.id) texto = `${rotulo}. ${otG.recebe.texto}. Veja o salário do cargo e as notas sobre o estado.`;
  else if (!r && p.k === "g") texto = `${rotulo}. Não há pagamentos a ${p.n} na folha de pagamento ${deUF(p.uf)} publicada até ${MESES[(p.um % 100) - 1]}/${Math.floor(p.um / 100)}. Veja o salário do cargo e as notas sobre o estado.`;
  else if (!r) texto = `${rotulo}. Veja quanto recebe e quanto custa por mês, com números oficiais.`;
  else {
    const gm = naMedia(r, "g") ? (r.g - fora(r).g - somaUnicos(p, k, r)) / naMedia(r, "g") : 0, cm = naMedia(r, "c") ? (r.c - fora(r).c) / naMedia(r, "c") : 0;
    const fonte = p.k === "v" ? `da ${casaDoVereador(p)}` : p.k === "a" ? `da ${(estados[p.uf] || {}).casa || "Assembleia Legislativa"}`
      : p.k === "p" ? `da Prefeitura ${deCidade(p.cid, (cidades[p.cid] || {}).n || "")}` : p.k === "t" ? fonteJ(p) : FONTE[p.k];
    // no Congresso e no governo federal, o bolso tem também o 13º (vereador e deputado estadual com o salário da lei, não)
    const bolso = ["d", "s", "e", "j"].includes(p.k) ? "salário, 13º e auxílios" : p.k === "t" ? "bruto, antes do abate-teto" : "salário e auxílios";
    // governador que era vice no período (ou teve os dois cargos nele): diz em qual cargo
    const gk = p.k === "g" ? (p.gp || {})[k] : null, grupoG = gk === "gv" ? "vice-governadores" : "governadores";
    const como = p.k !== "g" ? "" : gk === null ? " (como vice e como governador)" : (gk === "gv") !== (p.tp === "vice") ? ` (como ${CARGO_G[gk === "gv" ? "vice" : "gov"][p.fem].toLowerCase()})` : "";
    if (p.k === "g" && p.fonte === "lei") texto = `${rotulo}. ${quando(k, p)}${como}, o salário oficial do cargo (${(p.per[k] || {}).vs ? "a média dos subsídios" : "o subsídio"}) foi de ${reais(gm)} por mês, em média (bruto); o mês a mês conta só os dias no cargo. ${p.af ? "A folha de pagamento do Estado ainda não traz o mês de posse." : "O Estado não publica a folha de pagamento em dados abertos."} Com a fonte de cada valor.`;
    else if (p.k === "g") texto = `${rotulo}. ${quando(k, p)}${como}, recebeu ${reais(gm)} por mês, em média (bruto), pela folha de pagamento ${deUF(p.uf)}. Veja mês a mês${gk ? ` e compare com os outros ${grupoG}` : ""}.`;
    else if (p.k === "p") texto = `${rotulo}. ${quando(k, p)}, recebeu ${reais(gm)} por mês, em média (bruto), pela folha de pagamento ${fonte}. Veja mês a mês e compare com os colegas.`;
    else if (p.k === "t") texto = `${rotulo}. ${quando(k, p)}, recebeu ${reais(gm)} por mês, em média (bruto, antes do abate-teto), pela folha ${fonteJ(p).replace(/^da folha /, "")}${cm ? `, mais ${reais(cm)} por mês em diárias de viagem` : ""}. Veja o contracheque de cada mês, com o link da fonte.`;
    else if (semBolso(p, k)) texto = `${rotulo}. ${semContracheque(p, k) ? `${quando(k, p)}, não achamos o contracheque: o salário fica fora do total e da média.` : fraseSemBolso(p, k)}${cm ? ` Os gastos do mandato foram de ${reais(cm)} por mês.` : ""} Números oficiais ${fonte}, com o link de cada valor.`;
    else if (parciais(p, k).g === 2) texto = `${rotulo}. ${quando(k, p)}, os meses ainda estão sendo lançados: não há média por mês. Veja mês a mês.`;
    else if (!cm || parciais(p, k).c === 2 || gastosNaoLidos(p, k)) texto = `${rotulo}. ${quando(k, p)}, recebeu ${reais(gm)} por mês, em média (${bolso}, bruto).${aEspera(p, k) ? " A fonte ainda não publicou os gastos do mandato deste período." : gastosNaoLidos(p, k) ? " Os gastos do mandato não aparecem na fonte que lemos." : ""} Números oficiais ${fonte}, com o link de cada valor.`;
    else texto = `${rotulo}. ${quando(k, p)}, custou ${reais(gm + cm)} por mês: ${reais(gm)} para o bolso (${bolso}) e ${reais(cm)} ${GASTOS[p.k]}. Números oficiais ${fonte}, com o link de cada valor.`;
  }
  const titulo = tituloPessoa(p);
  // a descrição para o Google: o número primeiro, até ~155 caracteres (o texto inteiro fica na página, em conta__texto)
  const descricao = descricaoPessoa(p, k, r, texto, rotulo);
  const extras = [...(separados.has(p.id) ? [`/dados/pessoa/${encodeURIComponent(p.id)}.json`] : p.k === "t" ? ["/dados/judiciario.json"] : []),
    ...(p.k === "d" || p.k === "s" ? ["/dados/atividade.json"] : []), // presença e projetos (um arquivo, só nessas páginas)
    ...(bensDoDia(BENS_GERAL, p.id, HOJE) ? ["/dados/bens.json"] : [])]; // bens declarados (só a página de quem tem registro)
  paginas.push([caminho, pagina(caminho, titulo, descricao, (trilhaItens(p).length ? trilhaHTML(trilhaItens(p)) : "") + previaPessoa(p, k, r, texto), { ld: trilhaItens(p).length ? [trilhaLD(trilhaItens(p))] : [], extras, carregando: false, about: pessoaLD(p), leve: ["d", "s", "e"].includes(p.k) && (!p.rel || /^(dep|sen|exe)-/.test(p.rel)) })]);
}

// ------------------------------------------------------------------ governadores
// O conteúdo da página do estado já no HTML (sem depender do app.js): o salário dos cargos com a lei de cada valor, quem governou
// desde 2023, a folha dos últimos meses e as notas. Tudo sai de governadores.json, o mesmo arquivo que o app.js lê (secGovernador),
// com os mesmos números e as mesmas ressalvas: nada fica fixo aqui, e o governador atual é o de governadores.json.
const CONF_G = {
  lei: "Lei", folha: "Conferido na folha", tabela: "Tabela oficial", calculado: "Cálculo nosso", imprensa: "Só pela imprensa",
};
const FOLHA_GOV = {
  aberta: "O Estado publica a folha de pagamento com o nome de cada servidor, e nós a conferimos.",
  painel: "O Estado publica a folha com o nome de cada servidor, mas dentro de um painel (Power BI), sem arquivo para baixar. Ainda não conferimos por lá; você pode consultar pelo nome.",
  token: "O Estado publica a folha com o nome de cada servidor, mas os dados só saem pela página do portal (a consulta automática pede uma chave). Ainda não conferimos; você pode consultar pelo nome.",
  bloqueada: "O Estado publica a folha com o nome de cada servidor, mas o portal não abriu para o nosso robô (bloqueia acessos automáticos ou vindos de fora do Brasil, ou pede um cadastro). Você pode consultar pelo nome no portal.",
  suspensa: "O portal da transparência do Estado está fora do ar durante o período eleitoral (Decreto estadual nº 24.400/2026). Voltamos a tentar depois da eleição.",
  nao_testada: "O Estado publica a folha com o nome de cada servidor no portal; ainda não a conferimos.",
  captcha: "O Estado publica a folha com o nome de cada servidor, mas a consulta pede um CAPTCHA (o teste para provar que não é um robô), e nós não contornamos esse tipo de bloqueio. Você pode consultar pelo nome no portal.",
  navegador: "O Estado publica a folha com o nome de cada servidor, mas o portal só funciona clicando na página, sem arquivo para baixar nem acesso para programas. Ainda não automatizamos; você pode consultar pelo nome no portal.",
};
const VEICULOS_G = { "diariodoamapa.com.br": "Diário do Amapá" };
// valor cuja origem é só a imprensa: a fonte diz "notícia (veículo)"; link de órgão público não é notícia (a mesma regra do app.js, fonteImprensa)
function fonteImprensaG(tipo, texto, url) {
  if (tipo !== "imprensa") return null;
  let host = "";
  try { host = new URL(url).hostname.replace(/^www\./, ""); } catch (e) { /* sem link válido */ }
  if (!host || /\.(gov|leg|jus|mp|def|mil)\.br$/.test(host)) return null;
  const t = String(texto || "").trim().replace(/[.;]+$/, "");
  const m = /^(.*?\bn[ºo°]\s*[\d.]+)\s*(?:\/\s*(\d{4})|,\s*de\s+\d{1,2}\/\d{1,2}\/(\d{4}))/i.exec(t);
  const norma = /\b(lei|decreto|resolução|emenda)\b/i.test(t) ? (m ? `${m[1]}/${m[2] || m[3]}` : t) : "";
  return `notícia (${VEICULOS_G[host] || host}); ${norma ? `a norma, ${norma}, não foi localizada` : "a norma não foi localizada"}`;
}
const tabelaG = (rotulo, cabecalho, linhas) => `<div class="rolagem" tabindex="0" role="region" aria-label="${esc(rotulo)}"><table class="tabela-gov"><thead><tr>${cabecalho.map(([c, num]) => `<th${num ? ' class="num"' : ""}>${esc(c)}</th>`).join("")}</tr></thead><tbody>${linhas.join("")}</tbody></table></div>`;
const PARTES_G = [[4, "Salário"], [5, "13º"], [6, "Férias"], [7, "Auxílios"], [8, "Outros"]];
// capital de cada estado com página de cidade (as capitais que têm Câmara ou Prefeitura lida): para o link da página do estado
const CAPITAL_DO_ESTADO = (() => {
  const m = {};
  for (const [cod, c] of Object.entries(cidades)) { const uf = String(c.uf || "").toUpperCase(); if (uf && !m[uf]) m[uf] = { n: c.n, cod, caminho: `/cidade/${slugTxt(c.n)}-${uf.toLowerCase()}` }; }
  return m;
})();
// o texto da lei (el.v[3]) já diz o dia em que o valor começa a valer ("a partir de 06/01/2027"): a data aparece uma vez só
function diaNaNorma(v) {
  const m = String(v[3] || "").match(/a partir de \d{1,2}º?\/(\d{2})\/(\d{4})/);
  return !!m && Number(m[2]) * 100 + Number(m[1]) === v[1];
}
// A coluna "Desde" da tabela do salário: quando a norma da linha diz "a partir de DD/MM/AAAA" no mês da linha e o dia não é o 1º, a data inteira (até a
// posse, "jan/2027" seria lido como valor em vigor desde o dia 1º); nos outros casos, o mês
function diaDoDesde(norma, mes) {
  const m = String(norma || "").match(/a partir de (\d{1,2})º?\/(\d{2})\/(\d{4})/);
  return m && Number(m[1]) !== 1 && Number(m[3]) * 100 + Number(m[2]) === mes ? `${m[1].padStart(2, "0")}/${m[2]}/${m[3]}` : null;
}
// A linha sobre o eleito, até a posse: "Eleito para 2027–2030: Fulano (PT), com posse em 06/01/2027. Vice: ..." (e o valor de jan/2027, quando a lei do mandato novo muda)
function textoEleito(e, curto) {
  const el = e.el;
  if (!el || !el.gov) return "";
  const quem = (q) => `${q.n}${q.pt ? ` (${q.pt})` : ""}`, palavra = String(el.gov.obs || "").split(" ")[0] || (el.gov.fem ? "Eleita" : "Eleito");
  return `${palavra} para 2027–2030: ${quem(el.gov)}, com posse em ${dataBR(el.de)}.${curto ? "" : el.vice ? ` Vice: ${quem(el.vice)}.` : ""}`;
}
// Quem está no cargo sem que se saiba se recebe o subsídio dele (e.recebe.incerto: o presidente da Assembleia em exercício em Alagoas, 12/2026). Nenhum
// lugar diz nem sugere que a pessoa recebe o valor do cargo. As mesmas frases no app.js.
function incerto(e) { return !!(e.recebe && e.recebe.incerto); }
function fraseIncerto(e) { return `Não sabemos se ${e.recebe.ocupante} recebe esse valor ou o de deputado estadual: ele assumiu sem a titularidade do cargo.`; }
// O "desde" de um valor é o da primeira linha seguida do cargo (e.h) com o mesmo valor: a lei ou tabela que só repete o valor não é o começo dele.
// Devolve null quando essa primeira linha tem a marca de começo não confirmado (h[6] = 1). A mesma regra no app.js.
function comecoValor(h, c, valor, mes) {
  let primeira = null;
  for (const x of (h || []).filter((x) => x[0] === c && x[1] <= mes).sort((x, y) => y[1] - x[1])) { if (Math.abs(x[2] - valor) >= 0.005) break; primeira = x; }
  return !primeira ? mes : primeira[6] === 1 ? null : primeira[1];
}
// o mês escrito ao lado do valor em vigor v (na imprensa é o "valor de", o da própria notícia); null: a página não diz desde quando
const desdeValor = (e, c, v) => (v[2] === "imprensa" ? v[1] : v[5] === 1 ? null : comecoValor(e.h, c, v[0], v[1]));
// a linha que repete o valor anterior do mesmo cargo ("O salário ao longo do tempo"): o mês fica, com "mantém o valor"
const repeteValor = (h, x) => { const ant = h.filter((y) => y[0] === x[0] && y[1] < x[1]).sort((a, b) => a[1] - b[1]).pop(); return !!ant && Math.abs(ant[2] - x[2]) < 0.005; };
const notaDesde = (h) => `"Desde" é quando o valor passou a valer${h.some((x) => x[6] !== 1 && repeteValor(h, x)) ? '; na linha com "mantém o valor", é o mês de uma norma ou publicação que repete o valor que já valia' : ""}. Quando a fonte é só a imprensa, é o mês a que o valor se refere.${h.some((x) => x[6] === 1) ? ' "Não confirmado": as normas que lemos não mostram desde quando o valor vale.' : ""}`;
function governadorHTML(e) {
  const uf = e.uf, fem = !!e.gov.fem, cargo = e.gov.ex ? (fem ? "Governadora em exercício" : "Governador em exercício") : fem ? "Governadora" : "Governador";
  const partes = [];
  if (e.el && e.el.gov) { // até a posse: o eleito, só numa linha (não ganha página nem entra nas comparações antes de tomar posse)
    const el = e.el, mudou = el.v && e.v && el.v[0] !== e.v[0] && el.v[1] >= mesDe(el.de);
    partes.push(`<p class="caixa-nota" id="gov-eleito"><strong>${esc(textoEleito(e, false))}</strong>${mudou ? ` ${esc(`A lei do mandato novo fixa o subsídio do cargo em ${reais(el.v[0])} por mês${diaNaNorma(el.v) ? "" : `, a partir de ${mesNum(el.v[1])}`}`)}${el.v[3] ? ` (${esc(String(el.v[3]).replace(/\.$/, ""))})` : ""}. ${el.v[4] ? linkExt(el.v[4], "Lei ou fonte") : ""}` : ""}</p>`);
  }
  const fonteTxt = (v) => { const f = fonteImprensaG(v[2], v[3], v[4]); return f ? `${linkExt(v[4], "Ver a notícia")}<small class="tabela-gov__obs">${esc(f)}</small>` : linkExt(v[4], v[2] === "imprensa" ? "Ver a notícia" : "Lei ou fonte"); };
  const linhaCargo = (nome, c, v, quem) => `<tr><td>${esc(nome)}${quem ? `<small class="tabela-gov__obs">${esc(quem)}</small>` : ""}</td><td class="num">${esc(brl(v[0]))}${desdeValor(e, c, v) ? `<small class="tabela-gov__obs">${v[2] === "imprensa" ? "valor de" : "desde"} ${esc(mesNum(desdeValor(e, c, v)))}</small>` : ""}</td><td>${esc(CONF_G[v[2]] || v[2])}</td><td>${fonteTxt(v)}</td></tr>`;
  const vice = e.vice ? `${e.vice.n}${e.vice.pt ? ` (${e.vice.pt})` : ""}` : "cargo vago hoje";
  const linhas = [linhaCargo("Subsídio do cargo de " + (fem ? "governadora" : "governador"), "gov", e.v, otVigente(e) ? "o governador em exercício não recebe esse valor (veja abaixo)" : incerto(e) ? `não sabemos se ${fem ? "ela" : "ele"} recebe esse valor` : `${e.gov.n}${e.gov.pt ? ` (${e.gov.pt})` : ""}`)];
  if (e.vv) linhas.push(linhaCargo(e.vice && e.vice.fem ? "Vice-governadora" : "Vice-governador", "vice", e.vv, vice));
  if (e.vs) linhas.push(linhaCargo("Secretário de Estado", "sec", e.vs, ""));
  partes.push(`<section class="bloco" id="gov-salarios"><h2 class="h3">Os salários dos cargos ${esc(deUF(uf))}</h2>`
    + `<p class="discreto pequeno">Por mês, bruto (antes do imposto de renda e da previdência), como a lei ou a folha fixam. Não inclui o que cada um gasta com o mandato, a equipe do gabinete nem o 13º e os auxílios. Cada valor tem a lei ou a fonte ao lado.</p>`
    + tabelaG(`Salários dos cargos ${deUF(uf)}`, [["Cargo"], ["Por mês", true], ["Origem"], ["Lei ou fonte"]], linhas) + "</section>");
  // quem não recebe o subsídio do cargo: o mesmo aviso do app.js (governador em exercício pago pelo tribunal; servidora que recebe pelo cargo de origem)
  const ot = otVigente(e), o = ot && e.oc[ot.i], ult = ot && ot.m[ot.m.length - 1];
  if (ot && ult) {
    partes.push(`<section class="bloco" id="recebe-tribunal"><h2 class="h3">Recebe pelo ${esc(ot.orgao.replace(/ do Estado d[eo] .*$/, ""))}, onde é ${esc(ot.como)}</h2>`
      + `<p>${esc(`${o.n} governa ${aUF(uf)} em exercício desde ${dataBR(o.de)}. Não recebe o subsídio de governador: continua recebendo pelo ${ot.orgao}, onde é ${ot.como}. Em ${mesNum(ult[0])}, ${brl(ult[1])} brutos (antes dos descontos), dos quais ${brl(ult[2])} de subsídio de ${ot.como}.`)}</p>`
      + tabelaG(`O que ${o.n} recebeu pelo tribunal, mês a mês`, [["Mês"], ["Recebido (bruto)", true], ["Subsídio", true], ["Diárias, à parte", true]],
        ot.m.map((x) => `<tr><td>${esc(mesNum(x[0]))}${x[8] ? '<small class="tabela-gov__obs">só parte do mês no governo</small>' : ""}</td><td class="num"><strong>${esc(brl(x[1]))}</strong></td><td class="num">${esc(brl(x[2]))}</td><td class="num">${x[7] ? esc(brl(x[7])) : "—"}</td></tr>`))
      + `<p class="nota">Valores brutos da folha do tribunal, antes dos descontos. Recebido = subsídio + vantagens (pessoais, eventuais e abono de permanência) + 13º + férias + indenizações; as diárias ficam à parte e não entram no recebido. São só os meses em que governa.${ot.falta && ot.falta.length ? ` Sem a folha do tribunal na cópia do DadosJusBr: ${ot.falta.map(mesNum).join(", ")}.` : ""}</p>`
      + `<p class="nota">Fonte: ${esc(ot.credito)}. ${linkExt(ot.u, "DadosJusBr")}</p></section>`);
  } else if (e.recebe) {
    partes.push(`<p class="caixa-nota"><strong>${esc(`${e.recebe.texto}${e.recebe.bruto ? `: ${brl(e.recebe.bruto)} brutos em ${mesIso(e.recebe.mes)}` : ""}. `)}</strong>${e.recebe.bruto ? "Quem é servidor de carreira pode escolher entre o salário do cargo de origem e o subsídio do cargo político. O valor da folha já tem o desconto do teto." : ""}</p>`);
  }
  // quem governou desde 2023
  partes.push(`<section class="bloco" id="gov-quem"><h2 class="h3">Quem governou ${esc(aUF(uf))} desde 2023</h2>`
    + tabelaG(`Quem governou ${aUF(uf)} desde 2023`, [["Quem"], ["Cargo"], ["De"], ["Até"]], juntarOc(e.oc).map((q) => `<tr><td><strong>${esc(q.n)}</strong>${q.pt ? ` (${esc(q.pt)})` : ""}${q.obs || q.u ? `<small class="tabela-gov__obs">${[q.obs ? esc(q.obs) : "", q.u ? linkExt(q.u, "Fonte oficial") : ""].filter(Boolean).join(" ")}</small>` : ""}</td><td>${esc(({ gov: q.fem ? "Governadora" : "Governador", vice: q.fem ? "Vice-governadora" : "Vice-governador", exercicio: q.fem ? "Governadora em exercício" : "Governador em exercício" })[q.c] || q.c)}</td><td>${esc(dataBR(q.de))}</td><td>${q.ate ? esc(q.am ? mesIso(q.ate) : dataBR(q.ate)) : "hoje"}</td></tr>`)) + "</section>");
  // o salário ao longo do tempo (cada valor com a lei ou a fonte), do mais antigo para o mais recente, como no app.js
  const cargoH = { gov: fem ? "Governadora" : "Governador", vice: e.vice && e.vice.fem ? "Vice-governadora" : "Vice-governador", exercicio: "Governador em exercício", sec: "Secretário de Estado" };
  const linhaH = (x) => { const f = fonteImprensaG(x[3], x[4], x[5]); return `<tr><td>${x[6] === 1 ? "não confirmado" : `${esc(diaDoDesde(x[4], x[1]) || mesNum(x[1]))}${repeteValor(e.h, x) ? '<small class="tabela-gov__obs">mantém o valor</small>' : ""}`}</td><td>${esc(cargoH[x[0]] || x[0])}</td><td class="num">${esc(brl(x[2]))}</td><td>${esc(CONF_G[x[3]] || x[3])}</td><td>${f ? `${esc(f)} ` : `${esc(x[4])} `}${linkExt(x[5], f ? "ver a notícia" : "fonte")}</td></tr>`; };
  partes.push(`<section class="bloco" id="gov-historico"><h2 class="h3">O salário ao longo do tempo</h2>`
    + tabelaG(`O salário ao longo do tempo ${deUF(uf)}`, [["Desde"], ["Cargo"], ["Valor por mês", true], ["Origem"], ["Lei ou fonte"]], e.h.map(linhaH))
    + `<p class="nota">${notaDesde(e.h)}</p></section>`);
  // a folha de pagamento do Estado: os últimos 12 meses pagos ao governador (onde o Estado publica a folha com o nome de cada servidor)
  const gm = (e.m || []).filter((x) => x[1] === "gov");
  const cong = (FONTES_CONGELADAS.split(" ").find((x) => x.startsWith(`folhas/${uf}:`)) || "").split(":")[1];
  const nomeOc = (i) => (i == null || !e.oc[i] ? "—" : e.oc[i].n);
  if (gm.length) {
    const ult12 = gm.slice(-12).reverse();
    // o mês sem dado (mf.sd) entra na tabela no lugar dele, como na página viva
    const buracos = semDadosEntre(e, gm.map((x) => x[0]), "gov"), naTabela = buracos.filter(([am]) => am > ult12[ult12.length - 1][0]);
    const linhasT = [...ult12, ...naTabela.map(([am]) => [am])].sort((a, b) => b[0] - a[0]);
    const cols = PARTES_G.filter(([k]) => ult12.some((x) => x[k]));
    partes.push(`<section class="bloco" id="gov-folha"><h2 class="h3">Quanto recebeu, mês a mês</h2>`
      + `<p class="discreto pequeno">Pela folha de pagamento ${esc(deUF(uf))}, com o nome de cada servidor: o que ${fem ? "a governadora" : "o governador"} recebeu de fato nos últimos ${ult12.length} meses publicados, com 13º, férias e acertos.</p>`
      + tabelaG("Quanto recebeu o governador, mês a mês", [["Mês"], ["Quem"], ["Recebeu", true], ...cols.map(([, n]) => [n, true])],
        linhasT.map((x) => (x.length === 1 ? `<tr><td>${esc(mesNum(x[0]))}</td><td colspan="${2 + cols.length}">sem dado</td></tr>` : `<tr><td>${esc(mesNum(x[0]))}</td><td>${esc(nomeOc(x[2]))}${x[10].includes("s") ? '<small class="tabela-gov__obs">acertos da saída</small>' : ""}${x[10].includes("e") ? '<small class="tabela-gov__obs">mês da posse, só com os dias no cargo</small>' : ""}${x[10].includes("a") ? '<small class="tabela-gov__obs">13º já sem o adiantamento pago antes</small>' : ""}</td><td class="num"><strong>${esc(brl(x[3]))}</strong></td>${cols.map(([k]) => `<td class="num">${x[k] ? esc(brl(x[k])) : "—"}</td>`).join("")}</tr>`)))
      + `<p class="nota">Recebeu = o bruto do mês na folha do Estado, já sem o abate-teto, antes do imposto de renda e da previdência. Descontos pessoais não entram. ${esc(e.mf.nota)}</p>`
      + buracos.map(([am, motivo]) => `<p class="nota">${esc(`${mesNum(am)}: sem dado. ${motivo}`)}</p>`).join("")
      + (cong ? `<p class="nota">Folha até ${esc(mesNum(Number(cong)))}: a fonte parou de publicar. O site mostra o último dado publicado (<a href="/atualizacao">ver Atualização dos dados</a>).</p>` : "")
      + `<p class="nota">Fonte: ${linkExt(e.mf.u, `folha de pagamento ${deUF(uf)}`)}, mês a mês desde ${esc(mesNum(e.m[0][0]))}.</p></section>`);
  } else {
    partes.push(`<section class="bloco" id="gov-folha"><h2 class="h3">Dá para conferir na folha de pagamento?</h2><p>${esc(FOLHA_GOV[e.folha.s] || "")}</p>`
      + (e.folha.c ? `<p class="nota">${esc(`Na folha de ${mesIso(e.folha.c.mes)}, o nome ${e.folha.c.nome} aparece com ${brl(e.folha.c.bruto)} brutos${Math.abs(e.folha.c.bruto - e.v[0]) > 1 ? " (o valor do mês pode incluir 13º, férias, acertos ou descontos; veja as notas)" : ", o mesmo valor do subsídio"}.`)}</p>` : "")
      + (cong ? `<p class="nota">Folha até ${esc(mesNum(Number(cong)))}: a fonte parou de publicar. O site mostra o último dado publicado (<a href="/atualizacao">ver Atualização dos dados</a>).</p>` : "")
      + (e.folha.u ? `<p class="nota">${linkExt(e.folha.u, `Folha de pagamento ${deUF(uf)}`)}</p>` : "") + "</section>");
  }
  if (e.notas && e.notas.length) partes.push(`<section class="bloco" id="gov-notas"><h2 class="h3">O que mais saber</h2>${e.notas.map((n) => `<p class="nota">${esc(n)}</p>`).join("")}</section>`);
  // para onde ir a partir daqui
  const capital = CAPITAL_DO_ESTADO[uf];
  const links = [`<a href="/governadores">Os 27 governadores</a>`,
    ESTADOS_COM_PAGINA.has(uf) ? `<a href="/deputados-estaduais/${uf.toLowerCase()}">${esc(maiuscula(depUF(uf)))} ${esc(deUF(uf))}</a>` : "",
    MUN.m.some((r) => r[2] === uf) ? `<a href="/cidades/${uf.toLowerCase()}">As Câmaras municipais ${esc(deUF(uf))}, cidade por cidade</a>` : "",
    capital ? `<a href="${capital.caminho}">A Câmara ${esc(deCidade(capital.cod, capital.n))}, a capital</a>` : "",
    `<a href="/indice#indice-${uf.toLowerCase()}">As notas ${esc(deUF(uf))} no Índice de Transparência</a>`].filter(Boolean);
  partes.push(`<section class="bloco" id="gov-links"><h2 class="h3">Veja também</h2><ul class="lista">${links.map((l) => `<li>${l}</li>`).join("")}</ul></section>`);
  return partes.join("");
}
const ordemGov = [...GOV.e].sort((a, b) => b.v[0] - a.v[0]);
for (const e of GOV.e) {
  const caminho = `governador/${e.uf.toLowerCase()}`;
  const fem = !!e.gov.fem;
  const cargo = e.gov.ex ? (fem ? "Governadora em exercício" : "Governador em exercício") : fem ? "Governadora" : "Governador";
  const pos = ordemGov.findIndex((x) => x.uf === e.uf) + 1;
  const texto = `${cargo} ${deUF(e.uf)}: ${e.gov.n}${e.gov.pt ? ` (${e.gov.pt})` : ""}. O salário do cargo é de ${reais(e.v[0])} por mês, bruto, o ${pos}º maior entre os 27 estados.${incerto(e) ? ` ${fraseIncerto(e)}` : ""}`
    + `${e.vv ? ` O do vice é de ${reais(e.vv[0])}.` : ""}${e.m && e.m.length ? " Veja também o que foi pago mês a mês, pela folha de pagamento do Estado." : ""}`
    + `${estados[e.uf] ? ` E quanto ganha e quanto custa cada um dos ${deputadosEstaduais.filter((p) => p.uf === e.uf && p.x).length} ${e.uf === "DF" ? "deputados distritais" : "deputados estaduais"}.` : ""} Com a fonte de cada valor.`;
  const titulo = `Salário do governador ${deUF(e.uf)}${incerto(e) ? "" : ` (${e.gov.n})`} | Contas do Poder`; // sem saber o que recebe, o nome não vai junto de "salário"
  // C-031: o valor do dia e desde quando, e o que só a página tem (o mês a mês, onde o Estado publica a folha; o vice e os secretários, quando há o valor).
  // Valor que só a imprensa dá não leva "desde" (o mês é aquele a que a notícia se refere, não o começo do valor)
  const vejaOutros = [e.vv ? "o vice" : null, e.vs ? "os secretários" : null].filter(Boolean);
  const veja = (e.m || []).some((x) => x[1] === "gov") ? `Veja o que foi pago mês a mês na folha${vejaOutros.length === 2 ? ", o vice e os secretários" : vejaOutros.length ? ` e ${vejaOutros[0]}` : ""}.`
    : `Veja ${vejaOutros.length === 2 ? "o vice, os secretários e " : vejaOutros.length ? `${vejaOutros[0]} e ` : ""}a lei de cada valor.`;
  const de = e.v[1] && e.v[2] !== "imprensa" ? desdeValor(e, "gov", e.v) : null, desde = de ? `, desde ${mesNum(de)}` : "";
  // quem não recebe o subsídio do cargo (em exercício pago pelo tribunal, ou servidora que recebe pelo cargo de origem): a descrição diz, como a página do estado
  const descricao = incerto(e) ? `${reais(e.v[0])} por mês, bruto, é o subsídio do cargo ${deUF(e.uf)}. Não sabemos se ${e.gov.n}, no exercício, recebe esse valor ou o de deputado estadual.`
    : e.recebe ? `${reais(e.v[0])} por mês, bruto, é o subsídio do cargo ${deUF(e.uf)}, mas ${e.gov.n} ${e.recebe.curto}. Com a fonte e a lei de cada valor.`
    : `${reais(e.v[0])} por mês, bruto${desde}: o salário ${e.gov.ex ? "do governador em exercício" : fem ? "da governadora" : "do governador"} ${deUF(e.uf)}. ${veja}`;
  const trilha = [["Governadores", "/governadores"], [ESTADOS[e.uf] || e.uf, null]];
  paginas.push([caminho, pagina(caminho, titulo, descricao, trilhaHTML(trilha) + linhaPosseHTML(assumiuEleito(e) ? e.gov.de : null) + resumoHTML(`Governo ${deUF(e.uf)}`, e.gov.n, texto) + governadorHTML(e), { about: { "@type": "Person", name: e.gov.n, jobTitle: `${cargo} ${deUF(e.uf)}` }, ld: [trilhaLD(trilha)], modificado: entrouNaPosse(e) ? (PAGINAS_POSSE.set(caminho, e.gov.de), e.gov.de) : null })]);
}

// ------------------------------------------------------------------ cidades (as 5.569 câmaras municipais)
// o valor típico de um vereador pela folha do interior: a mediana, entre os vereadores na folha do último mês, da
// mediana dos meses com valor nos últimos 12 de cada um (o mesmo cálculo do app.js, tipicoInt)
const medianaN = (xs) => { const a = xs.filter((x) => x != null).sort((x, y) => x - y); const m = Math.floor(a.length / 2); return !a.length ? null : a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2; };
function vereadorInterior(cod, uf) {
  const d = INTERIOR[uf], c = d && d.m[String(cod)];
  if (!c || !c.v || !c.v.length || (CAM.meta.cidades || {})[cod]) return null;
  const M = d.meta, limite = (() => { const t = Math.floor(M.ultimo_mes / 100) * 12 + (M.ultimo_mes % 100) - 13; return Math.floor(t / 12) * 100 + (t % 12) + 1; })();
  const tipico = (q) => {
    const s = q.t.flatMap(([v, n]) => Array(n).fill(v)).map((v, i) => { const t = Math.floor(M.inicio / 100) * 12 + (M.inicio % 100) - 1 + i; return [Math.floor(t / 12) * 100 + (t % 12) + 1, v]; }).filter(([, v]) => v != null);
    const ult = s.filter(([m]) => m > limite);
    return medianaN((ult.length ? ult : s).map(([, v]) => v));
  };
  const agora = c.v.filter((q) => q.x);
  return { med: medianaN(agora.map(tipico)), n: agora.length, tribunal: M.tribunal, prefeitura: !(PRE.meta.cidades || {})[cod] && (c.pf || []).some((q) => q.x) };
}
// O parágrafo em destaque da página da cidade (o mesmo texto do app.js, secCidade): vai pronto no HTML, porque é o maior
// bloco de texto da página. Se ele só chegasse com o app.js (a página espera uns 600 KB de dados), o LCP (o momento em que
// a parte principal aparece) passaria da primeira pintura, ~0,8 s, para ~4,7 s no celular com rede lenta. O teste do site
// confere que o texto pronto e o do app.js são iguais.
const FAIXAS = (MUN.meta || {}).faixas_teto || [];
const faixaDe = (pop) => FAIXAS.findIndex(([lim]) => lim === null || pop <= lim);
const porHabMes = (custo, pop) => custo / pop / 12;
const reaisC = (v) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" }).replace(/ /g, " ");
const nomeFaixa = (i) => {
  const ant = i ? FAIXAS[i - 1][0] : 0, lim = FAIXAS[i][0];
  const num = (v) => v.toLocaleString("pt-BR", { maximumFractionDigits: 0 });
  return lim === null ? `mais de ${num(ant)} habitantes` : i === 0 ? `até ${num(lim)} habitantes` : `entre ${num(ant + 1)} e ${num(lim)} habitantes`;
};
const medianaCid = (xs) => medianaN(xs);
const medFaixa = FAIXAS.map((_, i) => medianaCid(MUN.m.filter((r) => r[6] > 0 && r[3] > 0 && faixaDe(r[3]) === i).map((r) => porHabMes(r[6], r[3]))));
const temCustoCid = (r) => r[6] > 0 && r[3] > 0 && !(porHabMes(r[6], r[3]) < 0.3 * medFaixa[faixaDe(r[3])]); // sem o "suspeito" do app.js
const valoresFaixa = FAIXAS.map((_, i) => MUN.m.filter((r) => temCustoCid(r) && faixaDe(r[3]) === i).map((r) => porHabMes(r[6], r[3])));
function destaqueCidade(cod, n, pop, custo) {
  if (!FAIXAS.length || !(custo > 0 && pop > 0) || !temCustoCid([cod, n, "", pop, 0, 0, custo])) return "";
  const faixa = faixaDe(pop), vs = valoresFaixa[faixa], meu = porHabMes(custo, pop);
  if (vs.length <= 1) return "";
  const outras = Math.max(1, vs.length - 1);
  let abaixo = 0, acima = 0;
  for (const v of vs) { if (v < meu) abaixo++; else if (v > meu) acima++; }
  const pct = Math.floor((abaixo / outras) * 100), pctMais = Math.floor((acima / outras) * 100);
  const texto = `Por habitante, a Câmara ${deCidade(cod, n)} custa ${pctMais < 50 ? `mais que ${pct}%` : `menos que ${pctMais}%`} das outras ${num(outras)} cidades do mesmo tamanho (${nomeFaixa(faixa)}). A mediana delas é ${reaisC(medianaCid(vs))} por habitante, por mês.`;
  return `<div class="cidade__corpo"><p class="destaque">${esc(texto)}</p></div>`;
}
// O resto do que a página da cidade mostra no topo (secCidade no app.js), já no HTML: os números da Câmara, o teto do salário do vereador, o salário médio da
// cidade (IBGE) e as notas das fontes. Só o que vale para a cidade; mesmos números e mesmas regras (sem custo ou valor suspeito: o aviso, e nunca R$ 0).
function compacto(v) { // o mesmo do app.js
  const a = Math.abs(v);
  if (a >= 1e9) return `R$ ${num(v / 1e9, 1)} bi`;
  if (a >= 1e6) return `R$ ${num(v / 1e6, 1)} mi`;
  if (a >= 1e3) return `R$ ${num(v / 1e3, a >= 1e5 ? 0 : 1)} mil`;
  return reais(v);
}
function detalheCidadeHTML(cod, n, uf, pop, custo, nv, sm, ano, porPessoa, comCargo) {
  const est = (rotulo, valor, nota) => `<div class="estatistica"><span class="rotulo">${esc(rotulo)}</span><span class="estatistica__valor">${esc(valor)}</span><span class="estatistica__comp">${esc(nota)}</span></div>`;
  const tem = temCustoCid([cod, n, uf, pop, 0, nv, custo]), suspeito = custo > 0 && pop > 0 && !tem, de = deCidade(cod, n);
  const partes = [];
  if (tem) partes.push(`<div class="estatisticas">${est("Custo da Câmara por mês", compacto(custo / 12), `${compacto(custo)} em ${ano}`)}${est("Por habitante", reaisC(porHabMes(custo, pop)), `por mês (${reais(custo / pop)} por ano)`)}${nv > 0 ? est("Custo da Câmara por vereador", compacto(custo / 12 / nv), `por mês: todo o gasto da Câmara dividido pelos ${nv} vereadores (não é o salário)`) : ""}</div>`);
  else if (!(custo > 0 && pop > 0) && !suspeito) partes.push(`<p class="aviso aviso--forte"><strong>A Prefeitura não informou corretamente o gasto da Câmara. </strong>${esc(`Nas contas que ${n} enviou ao Tesouro Nacional, o gasto da Câmara Municipal não aparece (está vazio ou zerado, ou a declaração não foi entregue). Por isso não dá para mostrar quanto a Câmara custa.`)}</p>`);
  if (suspeito) partes.push(`<p class="aviso aviso--forte"><strong>Este valor parece errado. </strong>${esc(`É muito menor que o das cidades do mesmo tamanho (mediana de ${reaisC(medFaixa[faixaDe(pop)])} por habitante, por mês). Provavelmente a Prefeitura informou parte do gasto da Câmara em outra função nas contas enviadas ao Tesouro Nacional. Por isso esta cidade fica fora das comparações.`)}</p>`);
  return { topo: partes.join(""), resto: () => {
    const out = [];
    if (FAIXAS.length && pop > 0 && !porPessoa) {
      const f = faixaDe(pop), teto = FAIXAS[f][1] * MUN.meta.teto_deputado_estadual;
      out.push(`<div class="estatisticas">${est("Salário máximo do vereador", `até ${reais(teto)}`, "por mês hoje, pela Constituição")}${!comCargo && sm > 0 ? est("Salário médio na cidade", reais(sm), `por mês em ${MUN.meta.salario_medio_ano || ""}: trabalhadores com carteira e servidores (IBGE)`) : ""}</div>`);
      if (!comCargo) out.push(`<p class="nota">${esc(`A Constituição (art. 29) deixa uma cidade com ${nomeFaixa(f)} pagar ao vereador até ${num(FAIXAS[f][1] * 100)}% do salário do deputado estadual, que é no máximo ${reais(MUN.meta.teto_deputado_estadual)}. Esse é o teto: o salário de cada vereador é fixado pela própria Câmara e pode ser menor. Como ainda não há uma fonte nacional com esse salário, aqui não comparamos o teto com o salário médio da cidade.`)}</p>`);
    }
    out.push(`<ul class="lista nota"><li>${esc(`Custo da Câmara: tudo o que ela gastou em ${ano || "no ano"} (salários de vereadores e servidores, prédio, contratos), segundo as contas que a prefeitura entregou ao Tesouro Nacional (Siconfi, função Legislativa). Não é o salário de cada vereador.`)} <a href="https://siconfi.tesouro.gov.br/siconfi/pages/public/declaracao/declaracao_list.jsf" target="_blank" rel="noopener">Siconfi&nbsp;↗</a></li>`
      + (!porPessoa && !comCargo ? "<li>Vereadores: eleitos em 2024, segundo o TSE. Quem assumiu depois (suplentes) ainda não aparece.</li>" : "") + "</ul>");
    return out.join("");
  } };
}
const vistos = new Set();
const CIDADE_POR_COD = new Map(); // código IBGE -> { caminho, n, uf }: para /correcoes levar até a página da cidade
for (const [cod, n, uf, pop, , nv, custo, ano, sm] of MUN.m) {
  const caminho = `cidade/${slugTxt(n)}-${uf.toLowerCase()}`;
  if (vistos.has(caminho)) continue; // não acontece (o nome não se repete no mesmo estado), mas não pode sobrescrever
  vistos.add(caminho);
  CIDADE_POR_COD.set(String(cod), { caminho, n, uf, cod });
  const de = deCidade(cod, n);
  const vi = vereadorInterior(cod, uf);
  // ES, PE, RJ: o total pago ao cargo de vereador e a média por pessoa (nunca "o vereador recebe"); prefeito e vice só no ES e em PE
  const dc = CARGO[uf], cg = dc && !(CAM.meta.cidades || {})[cod] ? dc.m[String(cod)] : null;
  const cgPref = dc && !(PRE.meta.cidades || {})[cod] && dc.m[String(cod)] && (dc.meta.papeis || []).includes("prefeito") && (dc.m[String(cod)].pf || dc.m[String(cod)].vp);
  const extras = [CAM.meta.cidades && CAM.meta.cidades[cod] ? "quanto recebe e quanto gasta cada vereador" : vi ? "quanto recebe cada vereador em cada mês" : cg && cg.c ? "quanto a Câmara paga ao cargo de vereador" : null,
    PRE.meta.cidades && PRE.meta.cidades[cod] ? "quanto recebem o prefeito, o vice e os secretários" : vi && vi.prefeitura ? "quanto recebem o prefeito e o vice" : cgPref ? "quanto a Prefeitura paga ao prefeito e ao vice" : null].filter(Boolean);
  const bolso = BOLSO_CAPITAL[String(cod)];
  const fraseBolso = bolso && bolso.lei ? `O subsídio de cada vereador ${de} é de ${reaisC(bolso.m)} por mês (desde ${MESES[(bolso.lei % 100) - 1]}/${Math.floor(bolso.lei / 100)}). ` : bolso ? `Um vereador ${de} recebe ${reais(bolso.m)} por mês (mediana de ${ANO_LISTA}, bruto${bolso.expl ? "; a folha soma o subsídio, outros pagamentos previstos em lei e o 13º, a conta está na nota sobre a folha, antes da lista" : ""}). ` : "";
  const texto = fraseBolso + (custo > 0
    ? `Em ${ano}, a Câmara Municipal ${de} (${uf}) custou ${reais(custo)}: ${reais(custo / 12)} por mês${pop ? `, ${reais(custo / pop)} por habitante no ano` : ""}${nv ? `, com ${nv} vereadores` : ""}.`
    : `O gasto da Câmara Municipal ${de} (${uf}) não aparece nas contas entregues ao Tesouro Nacional.`)
    + (vi && vi.med ? ` Um vereador recebe ${reais(vi.med)} por mês (valor típico, bruto, na folha que a Câmara manda ao ${vi.tribunal}).` : "")
    + (!vi && cg && cg.c && cg.c.vm ? ` Em média, a Câmara paga ${reais(cg.c.vm)} por ${(dc.meta.papeis || []).includes("prefeito") ? "vereador" : "agente político"} por mês (o total pago ao cargo dividido pelas pessoas no cargo, pelo que informa ao ${dc.meta.tribunal}).` : "")
    + ` Veja o teto do salário do vereador${extras.length ? `, ${extras.join(" e ")}` : ""} e compare com as outras cidades.`;
  // com o salário de cada vereador (capitais e a folha do Tribunal de Contas): "quanto ganha cada um"; as outras cidades não prometem o salário (mesma regra do app.js, tituloCidade)
  const porPessoa = !!((CAM.meta.cidades || {})[cod] || vi);
  const titulo = porPessoa ? `Vereadores ${de} (${uf}): quanto ganha cada um e quanto custa a Câmara | Contas do Poder`
    : `Câmara ${de} (${uf}): quanto custa e o teto do salário do vereador | Contas do Poder`;
  const dBolso = !bolso ? null : bolso.lei ? `O subsídio de cada vereador ${de} é de ${reaisC(bolso.m)} por mês (desde ${MESES[(bolso.lei % 100) - 1]}/${Math.floor(bolso.lei / 100)})` : `Um vereador ${de} recebe ${reais(bolso.m)} por mês (mediana de ${ANO_LISTA}, bruto)`;
  // o custo que a página chama de "parece errado" não vai para a descrição, em nenhum caminho
  const custoSuspeito = custo > 0 && pop > 0 && !temCustoCid([cod, n, uf, pop, 0, nv, custo]);
  const descBolso = bolso && custo > 0 ? custoSuspeito ? `${dBolso}.` : [`${dBolso}. A Câmara custou ${reais(custo / 12)} por mês em ${ano}${nv ? `, com ${nv} vereadores` : ""}.`,
    `${dBolso}. A Câmara custou ${reais(custo / 12)} por mês em ${ano}.`, `${dBolso}.`].find((t) => t.length <= 155) : null;
  // C-032: cidade sem a folha da Câmara (nem a das capitais, nem a que o Tribunal de Contas publica por pessoa): o teto do vereador e o custo da Câmara.
  // Sem o custo nas contas, ou com um valor que parece errado (o mesmo critério da página), a frase muda e o número não vai
  const teto = !(CAM.meta.cidades || {})[cod] && !vi && FAIXAS.length && pop > 0 ? FAIXAS[faixaDe(pop)][1] * MUN.meta.teto_deputado_estadual : 0;
  // a frase completa; só quando passa de 155 caracteres, a curta (sem o número de vereadores, ou "nas contas do Tesouro.")
  const fimTeto = !teto ? [] : temCustoCid([cod, n, uf, pop, 0, nv, custo])
    ? [nv ? ` A Câmara custou ${reais(custo / 12)} por mês em ${ano}, com ${nv} vereadores.` : null, ` A Câmara custou ${reais(custo / 12)} por mês em ${ano}.`]
    : custo > 0 ? [nv ? ` A Câmara tem ${nv} vereadores.` : ""] : [" O gasto da Câmara não aparece nas contas do Tesouro Nacional.", " O gasto da Câmara não aparece nas contas do Tesouro."];
  const descTetos = fimTeto.filter((f) => f !== null).map((f) => `Um vereador ${de} pode receber até ${reais(teto)} por mês (teto da Constituição).${f}`);
  const descTeto = !teto ? null : descTetos.find((t) => t.length <= 155) || descTetos[descTetos.length - 1];
  const descricao = descTeto ? descTeto : descBolso ? descBolso : custoSuspeito
    ? [vi && vi.med ? `Um vereador recebe ${reais(vi.med)} por mês (valor típico, bruto).` : null, nv ? `A Câmara tem ${nv} vereadores.` : null, "Com a fonte."].filter(Boolean).join(" ")
    : custo > 0
    ? `Custou ${reais(custo / 12)} por mês em ${ano}${nv ? `, com ${nv} vereadores` : ""}.${vi && vi.med ? ` Um vereador recebe ${reais(vi.med)} por mês (valor típico, bruto).` : ""} Contas entregues ao Tesouro Nacional, com a fonte.`
    : `${vi && vi.med ? `Um vereador recebe ${reais(vi.med)} por mês (valor típico, bruto). ` : ""}O gasto da Câmara ${de} (${uf}) não aparece nas contas do Tesouro Nacional.${vi && vi.med ? "" : " Veja o teto do salário do vereador, com a fonte."}`;
  // nas capitais, a lista dos vereadores em HTML (nome, partido, valor por mês, link), do maior para o menor custo por mês
  const camC = (CAM.meta.cidades || {})[cod], LV = camC ? listaCargo(CAM.p.filter((q) => q.cid === cod)) : null, vers = LV ? LV.main : [];
  const semVV = vers.length > 0 && vers.every((x) => naoVerba(x.p)); // verba não lida (Aracaju, São Luís, Rio Branco...): "quanto recebe", sem custo
  const cadeiras = camC && camC.vagas && LV.total !== camC.vagas ? ` A Câmara tem ${camC.vagas} cadeiras e, pelos dados da fonte, ${LV.total} ${LV.total === 1 ? "vereador está" : "vereadores estão"} no cargo.` : "";
  const listaVer = vers.length ? `<section class="bloco" id="vereadores-lista"><h2 class="h3">Os ${LV.total} vereadores no cargo: ${semVV ? "quanto recebe cada um" : "quanto custa cada um"} por mês, em ${ANO_LISTA}</h2>`
    + `<p class="discreto">Mediana: ${esc(reais(medianaN(comCusto(vers).map(valorLista))))} por mês, entre ${comCusto(vers).length} ${comCusto(vers).length === 1 ? "vereador" : "vereadores"} com pelo menos 3 meses no cargo em ${ANO_LISTA}.${esc(cadeiras)} Em ordem do maior para o menor valor, em média em ${ANO_LISTA}; só quem está no cargo hoje. Dados da ${esc(camC.casa || "Câmara Municipal")} até ${esc(mesAno(ultimoDe(vers[0].p)))}.${bolso && !bolso.lei && !semVV ? ` Na coluna "Vai para o bolso", a mediana é de ${esc(reais(bolso.m))} por mês.` : ""}</p>`
    + (bolso && bolso.expl && camC.salario_nota ? `<p class="nota" id="conta-bolso">${esc(camC.salario_nota)}</p>` : "")
    + tabelaCargo(`Vereadores ${de}: valor por mês`, vers, { sub: (q) => q.pt || "sem partido", gastos: "Verba do gabinete" }) + tabelaExtra(`Vereadores ${de} sem ${ANO_LISTA} completo`, LV.extra, { sub: (q) => q.pt || "sem partido" }) + "</section>" : "";
  const dc2 = detalheCidadeHTML(cod, n, uf, pop, custo, nv, sm, ano, porPessoa, !!cg);
  const trilhaCid = ESTADOS[uf] ? [["Cidades", "/cidades"], [ESTADOS[uf], `/cidades/${uf.toLowerCase()}`], [n, null]] : [];
  paginas.push([caminho, pagina(caminho, titulo, descTeto || descricao.length <= 155 ? descricao : descricao.replace(/ Contas entregues ao Tesouro Nacional, com a fonte\./, " Com a fonte."),  trilhaHTML(trilhaCid) + resumoHTML(`Câmara Municipal · ${ESTADOS[uf] || uf}`, `${n} (${uf})`, texto, dc2.topo + destaqueCidade(cod, n, pop, custo) + dc2.resto() + listaVer), { about: { "@type": "GovernmentOrganization", name: `Câmara Municipal ${de} (${uf})` }, ld: [trilhaLD(trilhaCid)] })]);
}


// ------------------------------------------------------------------ as páginas por cargo
const fonteLink = (t, u) => `<a href="${esc(u)}" target="_blank" rel="noopener">${esc(t)}&nbsp;↗</a>`;
const SUBSIDIO_TXT = "R$ 46.366,19"; // o mesmo valor de /entenda
const FONTE_CAMARA_GASTOS = "https://www.camara.leg.br/transparencia/gastos-parlamentares/";
const mil = (v) => `R$ ${(v / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} mil`;
const NOTA_BOLSO = "Valores por mês: o que vai para o bolso (salário e auxílios, em valor bruto). A verba do gabinete não foi lida na fonte e fica de fora: não é zero, é dado que falta. Em ordem do maior para o menor valor, em média em " + ANO_LISTA + "; só quem está no cargo hoje e teve pelo menos 3 meses no ano. Cada nome leva à página da pessoa, com o mês a mês e o link da fonte de cada valor.";
const NOTA_CUSTO = "Custo por mês: o que vai para o bolso (salário, 13º e auxílios, em valor bruto) mais os gastos do mandato pagos com dinheiro público. A ajuda de custo, paga de uma vez, fica fora do valor por mês. Em ordem do maior para o menor custo por mês, em média em " + ANO_LISTA + "; só quem está no cargo hoje e teve pelo menos 3 meses no ano. Cada nome leva à página da pessoa, com o mês a mês e o link da fonte de cada valor.";
function paginaCargo({ caminho, titulo, descricao, rotulo, h1, intro, resumo, tabela, nota, trilha, extras = [], alto = "", modificado = null }) {
  if (descricao.length > 155) console.warn(`AVISO: descrição de ${caminho} com ${descricao.length} caracteres`);
  const corpo = trilhaHTML(trilha) + alto + `<section class="bloco" id="cargo"><p class="rotulo">${esc(rotulo)}</p><h1 class="titulo-pagina">${esc(h1)}</h1>`
    + `<ul class="lista nota">${[...intro, ...(BRASIL.ok && ["deputados-federais", "senadores", "governadores"].includes(caminho) ? [`<strong>No país:</strong> os números de cada cargo em <a href="/brasil">O Brasil em números</a>.`] : [])].map((l) => `<li>${l}</li>`).join("")}</ul><p class="destaque">${esc(resumo)}</p>${tabela}<p class="nota">${nota}</p></section>`;
  paginas.push([caminho, pagina(caminho, titulo, descricao, corpo, { carregando: false, leve: true, ld: [trilhaLD(trilha)], extras, modificado })]);
}
const NOME_RESERVADO = ["deputados-federais", "senadores", "ministros", "governadores", "deputados-estaduais", "cidades", "brasil"];
for (const r of NOME_RESERVADO) if (Object.values(END.p).some((c) => c === r || c.startsWith(`${r}/`))) throw new Error(`uma pessoa já tem o endereço /${r}: ponha o nome em RESERVADOS (coleta/enderecos.py) e refaça os endereços`);

// ------------------------------------------------------------------ /cidades e /cidades/<uf>: o caminho de links até as câmaras de todas as cidades
// A lista de cidades de cada estado em ordem alfabética (não é ranking), cada uma com o link da página dela e os mesmos números que a página da cidade
// mostra (custo da Câmara no ano, por habitante, vereadores), do Tesouro Nacional (Siconfi). Sem custo na fonte: "não consta", nunca R$ 0.
const SICONFI_URL = "https://siconfi.tesouro.gov.br/siconfi/pages/public/declaracao/declaracao_list.jsf";
const CIDADES_UF = {};
for (const r of MUN.m) (CIDADES_UF[r[2]] = CIDADES_UF[r[2]] || []).push(r);
for (const uf of Object.keys(CIDADES_UF)) CIDADES_UF[uf].sort((a, b) => a[1].localeCompare(b[1], "pt-BR"));
const UFS_CIDADES = Object.keys(CIDADES_UF).filter((uf) => ESTADOS[uf]).sort((a, b) => ESTADOS[a].localeCompare(ESTADOS[b], "pt-BR"));
const caminhoCidade = (n, uf) => `cidade/${slugTxt(n)}-${uf.toLowerCase()}`;
const nCidadesTxt = (n) => `${n.toLocaleString("pt-BR")} ${n === 1 ? "cidade" : "cidades"}`;
for (const uf of UFS_CIDADES) {
  const rs = CIDADES_UF[uf], trilha = [["Cidades", "/cidades"], [ESTADOS[uf], null]], de = deUF(uf);
  const linhas = rs.map(([cod, n, , pop, , nv, custo, ano]) => { const suspeito = custo > 0 && pop > 0 && !temCustoCid([cod, n, uf, pop, 0, nv, custo]); return `<tr><td><a href="/${caminhoCidade(n, uf)}">${esc(n)}</a></td><td class="num">${pop ? esc(num(pop)) : "—"}</td><td class="num">${nv ? esc(num(nv)) : "—"}</td>`
    + (custo > 0 ? `<td class="num">${esc(reais(custo))}<small class="tabela-gov__obs">em ${esc(String(ano))}${suspeito ? "; parece errado: muito menor que o das cidades do mesmo tamanho, fica fora das comparações" : ""}</small></td><td class="num">${pop ? esc(reais(custo / pop)) : "—"}</td></tr>` : `<td class="num" colspan="2"><small class="tabela-gov__obs">não consta nas contas entregues ao Tesouro Nacional</small></td></tr>`); });
  const comCusto = rs.filter((r) => r[6] > 0).length, somaPop = rs.reduce((a, r) => a + (r[3] || 0), 0);
  const tabela = `<div class="rolagem" tabindex="0" role="region" aria-label="Câmaras municipais ${esc(de)}"><table class="tabela-gov"><thead><tr><th>Cidade</th><th class="num">Habitantes</th><th class="num">Vereadores</th><th class="num">Custo da Câmara no ano</th><th class="num">Por habitante, no ano</th></tr></thead><tbody>${linhas.join("")}</tbody></table></div>`;
  const links = [`<a href="/governador/${uf.toLowerCase()}">O salário do governador e do vice ${esc(de)}</a>`, ESTADOS_COM_PAGINA.has(uf) ? `<a href="/deputados-estaduais/${uf.toLowerCase()}">${esc(maiuscula(depUF(uf)))} ${esc(de)}</a>` : "", `<a href="/cidades">As Câmaras municipais dos outros estados</a>`].filter(Boolean);
  paginaCargo({ caminho: `cidades/${uf.toLowerCase()}`, rotulo: "Câmaras municipais", h1: `Quanto custa a Câmara de cada uma das ${nCidadesTxt(rs.length)} ${de}`,
    titulo: `Câmaras municipais ${de}: quanto custa a de cada cidade | Contas do Poder`,
    descricao: `As ${nCidadesTxt(rs.length)} ${de} em ordem alfabética: o custo da Câmara no ano, por habitante e o número de vereadores. Com a fonte.`,
    intro: [`<strong>O que mostra:</strong> o que a Câmara Municipal de cada cidade ${esc(de)} gastou no ano, segundo as contas que a prefeitura entrega ao Tesouro Nacional (função Legislativa, despesas liquidadas). É o gasto da Câmara inteira (vereadores, servidores, prédio, contratos), e não o salário de um vereador.`,
      `<strong>Como ler:</strong> a ordem é alfabética, não é ranking. O valor por habitante é o custo do ano dividido pela população; os vereadores são os eleitos em 2024 (TSE). Cada nome leva à página da cidade, com o teto do salário do vereador e a comparação com cidades do mesmo tamanho.`,
      `<strong>Veja também:</strong> ${links.join(" · ")}.`],
    resumo: `${nCidadesTxt(rs.length)} ${de}, com ${num(somaPop)} habitantes no total; ${comCusto === rs.length ? "todas têm" : `${comCusto} têm`} o custo da Câmara nas contas entregues ao Tesouro Nacional.`,
    tabela, nota: `Fonte: ${fonteLink("Tesouro Nacional (Siconfi), declaração de contas anuais", SICONFI_URL)}; vereadores: TSE, eleitos em 2024; população: IBGE. Cidade sem valor nas contas entregues ao Tesouro Nacional aparece como "não consta": é dado que falta, não é R$ 0.`, trilha });
}
if (UFS_CIDADES.length) {
  const trilha = [["Cidades", null]];
  const linhas = UFS_CIDADES.map((uf) => `<tr><td><a href="/cidades/${uf.toLowerCase()}">${esc(ESTADOS[uf])}</a></td><td class="num">${esc(num(CIDADES_UF[uf].length))}</td></tr>`);
  const total = UFS_CIDADES.reduce((a, uf) => a + CIDADES_UF[uf].length, 0);
  paginaCargo({ caminho: "cidades", rotulo: "Câmaras municipais", h1: `Quanto custa a Câmara de cada uma das ${num(total)} cidades do Brasil`,
    titulo: `Câmaras municipais do Brasil: quanto custa a de cada cidade, por estado | Contas do Poder`,
    descricao: `As ${num(total)} cidades do país por estado, com o custo da Câmara Municipal de cada uma, por habitante, e o número de vereadores. Com a fonte.`,
    intro: [`<strong>Escolha o estado</strong> para ver as cidades dele em ordem alfabética, cada uma com o link da página própria.`,
      `<strong>De onde vem o número:</strong> as contas que a prefeitura entrega ao Tesouro Nacional (Siconfi, função Legislativa, despesas liquidadas), o mesmo valor da página de cada cidade.`,
      ...(BRASIL.ok ? [`<strong>Veja também:</strong> <a href="/brasil">O Brasil em números</a>, com o número de cada cargo e o período.`] : []),
      ...(ESTADOS.DF && !CIDADES_UF.DF ? [`<strong>Distrito Federal:</strong> não tem Câmaras municipais; o Legislativo local é a Câmara Legislativa. Veja ${ESTADOS_COM_PAGINA.has("DF") ? '<a href="/deputados-estaduais/df">os deputados distritais</a>' : '<a href="/governador/df">o governo do Distrito Federal</a>'}.`] : [])],
    resumo: `${num(total)} cidades em ${UFS_CIDADES.length} estados.`,
    tabela: `<div class="rolagem" tabindex="0" role="region" aria-label="Estados e número de cidades"><table class="tabela-gov"><thead><tr><th>Estado</th><th class="num">Cidades</th></tr></thead><tbody>${linhas.join("")}</tbody></table></div>`,
    nota: `Fonte: ${fonteLink("Tesouro Nacional (Siconfi), declaração de contas anuais", SICONFI_URL)}.`, trilha });
}
// ------------------------------------------------------------------ /brasil: o Brasil em números (uma frase por cargo, com o período, a fonte e o link da lista)
if (BRASIL.ok) {
  const { longo, curto, pt } = BRASIL, rc = (v) => (Number.isInteger(v) ? reais(v) : reaisC(v)), C = BRASIL.cidades, d = BRASIL.d, sn = BRASIL.s, g = BRASIL.gov;
  // "contas de 2025 em 5.413 cidades e de 2024 em 41": de que ano é o "um ano" da frase
  const anosTxt = `contas de ${Object.keys(C.anos).sort().reverse().map((a, i) => `${a} em ${pt(C.anos[a])}${i ? "" : C.anos[a] === 1 ? " cidade" : " cidades"}`).join(" e de ")}`;
  const anosLista = Object.keys(C.anos).sort().join(" e ");
  const linhas = [
    ["Câmaras municipais",
      `As Câmaras Municipais de ${pt(C.comValor)} das ${pt(C.n)} cidades gastaram ${longo(C.total)} em um ano (${anosTxt}), ou ${longo(C.total / 12)} por mês. O valor exato é ${rc(C.total)}, ou ${reaisC(C.total / C.pop)} por habitante no ano. É o gasto da Câmara inteira (vereadores, servidores, prédio, contratos), e não o salário dos vereadores. ${pt(C.semValor)} cidades não têm valor nas contas entregues ao Tesouro Nacional: aparecem como "não consta", e isso não é R$ 0.`,
      `Contas de ${anosLista}: o ano mais recente que o Tesouro tem para cada cidade`, fonteLink("Tesouro Nacional (Siconfi), função Legislativa, despesas liquidadas", SICONFI_URL), `<a href="/cidades">Cidades por estado</a>`],
    ["Vereadores",
      `São ${pt(C.vereadores)} vereadores eleitos em 2024, em ${pt(C.comVereadores)} das ${pt(C.n)} cidades. Nas outras ${pt(C.n - C.comVereadores)}, o arquivo do TSE que o site lê não traz o número de vereadores: aparecem como "não consta", e isso não é zero vereadores.`,
      "Eleitos em 2024", fonteLink("TSE, resultado das eleições de 2024", "https://dadosabertos.tse.jus.br/dataset/candidatos-2024"), `<a href="/cidades">Cidades por estado</a>`],
    ["Deputados federais",
      `Os ${pt(d.n)} deputados que passaram pelo cargo no mandato 2023–2026 custaram ${longo(d.t.s)} (${rc(d.t.s)}): ${longo(d.r.s)} que receberam, ${longo(d.c.s)} de cota parlamentar, ${longo(d.o.s)} de outros gastos e ${longo(d.e.s)} de equipe do gabinete, dado publicado pela Câmara; as quatro partes somam o total. A mediana por deputado é de ${rc(d.t.md)} por mês.`,
      [`Mandato 2023–2026, de ${BRASIL.periodo}`, ...(BRASIL.periodoD.itens || [])], fonteLink("Câmara dos Deputados, dados abertos", ((BAL.meta.fontes || [])[0] || {}).url || "https://dadosabertos.camara.leg.br/swagger/api.html"), `<a href="/balanco">Balanço do mandato</a> · <a href="/deputados-federais">Deputados federais</a>`],
    ["Senadores",
      `Os ${pt(sn.n)} senadores que passaram pelo cargo desde fev/2023 custaram ${longo(sn.t.ss)} sem a equipe (${rc(sn.t.ss)}): ${longo(sn.r.s)} que receberam, ${longo(sn.c.s)} de cota parlamentar e ${longo(sn.o.s)} de outros gastos. A equipe do gabinete, ${longo(sn.e.s)}, é uma estimativa feita a partir da folha de pagamento e fica à parte: não entra no total.`,
      [`Desde ${BRASIL.periodo} (os senadores eleitos em 2022 têm mandato até 2031)`, ...(BRASIL.periodoS.itens || [])], fonteLink("Senado Federal, transparência e dados abertos", ((BAL.meta.fontes || []).find((f) => /Portal da Transparência/.test(f.nome)) || {}).url || "https://www6g.senado.leg.br/transparencia/sen/"), `<a href="/balanco?casa=s">Balanço do mandato</a> · <a href="/senadores">Senadores</a>`],
    ["Governadores",
      `São ${pt(g.n)} governadores. O salário do cargo vai de ${rc(g.min)} a ${rc(g.max)} por mês, com mediana de ${rc(g.mediana)}; a soma dos ${pt(g.n)} é de ${rc(g.soma)} por mês.`,
      "Valor mensal em vigor em cada estado, bruto", `<a href="/governadores">Lei ou folha de pagamento de cada estado</a>`, `<a href="/governadores">Governadores</a>`],
    ["Deputados estaduais e distritais",
      `São ${pt(BRASIL.assembleias)} Assembleias Legislativas${BRASIL.cldf ? " e a Câmara Legislativa do Distrito Federal" : ""}. A Constituição limita o salário do deputado estadual a ${rc(BRASIL.tetoDepEstadual)} por mês. O site não soma o gasto das Assembleias: cada uma publica uma parte dos dados.`,
      "Limite em vigor; dados de cada Assembleia, no período que ela publica", `A Assembleia de cada estado, no site dela`, `<a href="/governadores">Escolha o estado</a>: a página do governador leva à Assembleia · <a href="/indice">O que cada Assembleia publica</a>`],
  ];
  // um cartão por cargo (a tabela de cinco colunas não cabe no celular): o cargo, a frase e, embaixo, o período, a fonte e a lista
  const tabela = `<div class="grade-cartoes">${linhas.map(([cargo, frase, periodo, fonte, lista]) => `<article class="cartao brasil-linha"><h2 class="h3">${esc(cargo)}</h2><p>${esc(frase)}</p>`
    + (cargo === "Senadores" && AVISO_EQUIPE_SENADO ? `<p class="aviso">${AVISO_EQUIPE_SENADO}</p>` : "")
    + `<div class="nota">${Array.isArray(periodo) ? `<strong>Período:</strong><ul class="lista">${periodo.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<strong>Período:</strong> ${esc(periodo)}<br>`}<strong>Fonte:</strong> ${fonte}<br><strong>Ver a lista:</strong> ${lista}</div></article>`).join("")}</div>`;
  const fora = `<h2 class="h3" id="fora">O que não está aqui</h2><ul class="lista nota"><li>O orçamento inteiro da Câmara dos Deputados e do Senado (servidores, prédio, aposentados): o site só tem o custo dos mandatos.</li><li>O custo das Assembleias Legislativas.</li><li>O Executivo e o Judiciário como um todo.</li><li>Qualquer total do Legislativo que some linhas de períodos e conceitos diferentes, como um ano de Câmaras municipais com quatro anos de mandato federal.</li></ul>`;
  const trilha = [["O Brasil em números", null]];
  const corpoPag = trilhaHTML(trilha) + `<section class="bloco" id="cargo"><p class="rotulo">Todos os cargos</p><h1 class="titulo-pagina">O Brasil em números</h1>`
    + `<ul class="lista nota"><li><strong>O que mostra:</strong> uma frase por cargo, com o número que os arquivos do site trazem, o período e a fonte. Cada cargo tem o link da lista, para ver a pessoa ou a cidade.</li>`
    + `<li><strong>Como ler:</strong> os cargos não se somam: cada um tem um período e um conceito (o gasto de um ano das Câmaras municipais não é o custo de quatro anos de mandato federal).</li></ul>`
    + `${tabela}${fora}<p class="nota">${esc(BRASIL.leitura.texto)} As fontes de cada dado estão em <a href="/fontes">Fontes dos dados</a>.</p></section>`;
  paginas.push(["brasil", pagina("brasil", "Quanto custam Câmaras de vereadores, deputados e senadores no Brasil | Contas do Poder",
    BRASIL.descricao, corpoPag,
    { carregando: false, leve: true, ld: [trilhaLD(trilha)], modificado: BRASIL.leitura.modificado })]);
}
{
  const lim = Object.entries((D.meta.limites_cota_camara) || {}).sort((a, b) => a[1] - b[1]);
  const LIM_TXT = lim.length ? ` O limite vai de ${mil(lim[0][1])} (${lim[0][0]}) a ${mil(lim[lim.length - 1][1])} (${lim[lim.length - 1][0]}) por mês, conforme o estado. Fonte: ${fonteLink("limite da cota por estado, Câmara dos Deputados", "https://www2.camara.leg.br/comunicacao/assessoria-de-imprensa/guia-para-jornalistas/cota-parlamentar")}.` : "";
  const LCd = listaCargo(D.p.filter((p) => p.k === "d")), LCs = listaCargo(D.p.filter((p) => p.k === "s")), LCm = listaCargo(D.p.filter((p) => p.k === "e"));
  const dFed = LCd.main, sen = LCs.main, mins = LCm.main;
  // a lista abaixo da tabela: quem está no cargo e não teve ANO_LISTA completo
  const fimRes = (L) => (L.extra.length ? ` Os outros ${L.extra.length} estão logo abaixo, com o período mais recente que o site tem.` : "");
  // nos títulos, quantos estão no cargo hoje (o número que o site mostra em toda parte); a lista traz os que tiveram pelo menos 3 meses em ANO_LISTA
  const nFed = LCd.total, nSen = LCs.total, nMin = LCm.total;
  const med = (xs) => medianaN(comCusto(xs).map(valorLista));
  if (dFed.length) paginaCargo({ caminho: "deputados-federais", rotulo: "Câmara dos Deputados", h1: `Quanto ganha e quanto custa cada um dos ${nFed} deputados federais`,
    titulo: `Salário de deputado federal: quanto ganha e quanto custa cada um dos ${nFed} | Contas do Poder`,
    descricao: `Mediana de ${reais(med(dFed))} por mês em ${ANO_LISTA}. Salário, cota e custo de cada um dos ${nFed} deputados federais no cargo, com a fonte.`,
    intro: [`<strong>Salário (subsídio):</strong> ${SUBSIDIO_TXT} por mês, bruto, desde fevereiro de 2025, o mesmo valor do teto do funcionalismo. Fonte: ${fonteLink("Câmara dos Deputados: gastos parlamentares", FONTE_CAMARA_GASTOS)}.`,
      `<strong>Cota parlamentar:</strong> reembolsa, com nota fiscal, despesas do mandato (passagens, escritório no estado, combustível, divulgação).${LIM_TXT}`,
      `<strong>Verba de gabinete:</strong> paga até 25 secretários parlamentares, até R$ 133,2 mil por mês em 2025. Não vai para o bolso do deputado e fica fora dos valores abaixo. Fonte: ${fonteLink("Câmara dos Deputados: gastos parlamentares", FONTE_CAMARA_GASTOS)}.`],
    resumo: `Mediana de ${ANO_LISTA}: ${reais(med(dFed))} por mês de custo, entre ${comCusto(dFed).length} dos ${nFed} deputados federais no cargo (os que tiveram pelo menos 3 meses em ${ANO_LISTA}${comCusto(dFed).length < LCd.main.length ? " e têm o custo publicado" : ""}).${fimRes(LCd)} Dados da Câmara até ${mesAno(ultimoMes)}.`,
    tabela: tabelaCargo("Deputados federais: custo por mês", dFed) + tabelaExtra("Deputados federais sem 2025 completo", LCd.extra), nota: esc(NOTA_CUSTO), trilha: [["Deputados federais", null]] });
  if (sen.length) paginaCargo({ caminho: "senadores", rotulo: "Senado Federal", h1: `Quanto ganha e quanto custa cada um dos ${nSen} senadores`,
    titulo: `Salário de senador: quanto ganha e quanto custa cada um dos ${nSen} | Contas do Poder`,
    descricao: `Mediana de ${reais(med(sen))} por mês em ${ANO_LISTA}. Salário e gastos do mandato de cada um dos ${nSen} senadores no cargo, com a fonte oficial.`,
    intro: [`<strong>Salário (subsídio):</strong> ${SUBSIDIO_TXT} por mês, bruto, o mesmo dos deputados federais. Fonte: ${fonteLink("Senado Federal: folha de pagamento", "https://adm.senado.gov.br/adm-dadosabertos/swagger-ui/index.html")}.`,
      `<strong>Cota e outros gastos do mandato:</strong> a cota parlamentar (CEAPS), passagens, correios e moradia de cada senador. O Senado informa alguns por ano; dividimos pelos meses com salário. Fonte: ${fonteLink("Senado Federal: cota e recursos utilizados", "https://www6g.senado.leg.br/transparencia/sen/")}.`,
      `<strong>Assessores:</strong> são pagos direto pela folha do Senado. O custo e o número de pessoas por senador são uma estimativa nossa, feita a partir da folha, e ficam fora dos valores abaixo.`],
    resumo: `Mediana de ${ANO_LISTA}: ${reais(med(sen))} por mês de custo, entre ${comCusto(sen).length} dos ${nSen} senadores no cargo (os que tiveram pelo menos 3 meses em ${ANO_LISTA}${comCusto(sen).length < LCs.main.length ? " e têm o custo publicado" : ""}).${fimRes(LCs)} Dados do Senado até ${mesAno(ultimoMes)}.`,
    tabela: tabelaCargo("Senadores: custo por mês", sen) + tabelaExtra("Senadores sem 2025 completo", LCs.extra), nota: esc(NOTA_CUSTO), trilha: [["Senadores", null]] });
  // entre a posse de 05/01/2027 e o mês de janeiro no Portal, o número de ministros no cargo cai sem o ministério ter diminuído: título sem número e a
  // mesma frase do app.js (avisoMinistros)
  const faltamMinistros = HOJE >= "2027-01-05" && (D.meta.ultimo_mes_executivo || 0) < 202701;
  if (mins.length) paginaCargo({ caminho: "ministros", rotulo: "Governo federal", h1: "Quanto ganham o presidente, o vice e os ministros",
    titulo: faltamMinistros ? "Salário de ministro: quanto ganha cada um do governo federal | Contas do Poder" : `Salário de ministro: quanto ganha cada um dos ${nMin} do governo federal | Contas do Poder`,
    descricao: `Mediana de ${reais(med(mins))} por mês em ${ANO_LISTA}. Salário, jetons e viagens do presidente, do vice e dos ministros, com a fonte oficial.`,
    intro: [`<strong>Salário:</strong> ${SUBSIDIO_TXT} por mês em 2025, bruto, o mesmo dos parlamentares. Fonte: ${fonteLink("Portal da Transparência", "https://portaldatransparencia.gov.br/download-de-dados")}.`,
      "<strong>Jetons:</strong> pagos a quem participa de conselhos de estatais e de outras entidades; entram no que vai para o bolso. Os de Itaipu, que é binacional, não aparecem no Portal.",
      "<strong>Gastos do cargo:</strong> as viagens oficiais (diárias e passagens compradas). Ministros não têm cota parlamentar nem verba de gabinete. Voos da FAB e do avião presidencial não têm custo publicado.",
      ...(faltamMinistros ? ["Quem tomou posse em janeiro de 2027 aparece quando o Portal da Transparência publicar o mês (cerca de 2 meses depois)."] : [])],
    resumo: `Mediana de ${ANO_LISTA}: ${reais(med(mins))} por mês de custo, entre ${comCusto(mins).length} dos ${nMin} integrantes do governo (os que tiveram pelo menos 3 meses em ${ANO_LISTA}${comCusto(mins).length < LCm.main.length ? " e têm o custo publicado" : ""}).${fimRes(LCm)} Dados do Portal da Transparência até ${mesAno(D.meta.ultimo_mes_executivo || ultimoMes)}.`,
    tabela: tabelaCargo("Presidente, vice e ministros: custo por mês", mins, { sub: (p) => p.g, gastos: "Gastos do cargo" }) + tabelaExtra("Presidente, vice e ministros sem 2025 completo", LCm.extra, { sub: (p) => p.g }), nota: esc(NOTA_CUSTO), trilha: [["Ministros", null]] });
  // governadores: a lista dos 27 estados (o salário do cargo, fixado em lei; o vice ao lado)
  if (GOV.e.length) {
    const mg = medianaN(GOV.e.map((e) => e.v[0]));
    // a linha da posse na lista só quando os 27 já trocaram, com o dia do último eleito que tomou posse (06/01, ou o do estado que atrasou)
    const diaDaLista = GOV.e.every(entrouNaPosse) ? GOV.e.filter(assumiuEleito).map((e) => e.gov.de).sort().pop() || POSSE : null;
    // quem não recebe o subsídio do cargo (governador em exercício pago pelo tribunal, governadora que recebe como procuradora) não aparece como se recebesse: a mesma frase da página do estado
    const obsGov = (e) => (otVigente(e) ? `Em exercício: não recebe o subsídio de governador, recebe pelo ${e.ot.orgao}, onde é ${e.ot.como}.` : e.recebe ? `${e.recebe.texto}.` : e.gov.ex ? "Em exercício." : "");
    const linhas = ordemGov.map((e) => `<tr><td><a href="/governador/${e.uf.toLowerCase()}">${esc(ESTADOS[e.uf])}</a><small class="tabela-gov__obs">${esc(e.gov.n)}${e.gov.pt ? ` · ${esc(e.gov.pt)}` : ""}${obsGov(e) ? ` · ${esc(obsGov(e))}` : ""}${e.el ? ` · ${esc(textoEleito(e, true))}` : ""}</small></td>`
      + `<td class="num">${esc(reais(e.v[0]))}</td><td class="num">${e.vv ? esc(reais(e.vv[0])) : "—"}</td></tr>`).join("");
    paginaCargo({ caminho: "governadores", rotulo: "Governos estaduais", h1: `Quanto ganha cada um dos ${GOV.e.length} governadores`,
      titulo: `Salário de governador: quanto ganha o governador de cada estado | Contas do Poder`,
      descricao: `Mediana de ${reais(mg)} por mês entre os ${GOV.e.length} estados. O salário do governador e do vice de cada estado, com a lei ou a folha de cada valor.`,
      intro: ["<strong>Salário (subsídio):</strong> é fixado por lei em cada estado, e não há uma fonte nacional. Juntamos a lei, a tabela oficial ou a folha de pagamento de cada estado; a página do estado mostra de onde veio cada valor, com o link.",
        "<strong>Bruto, por mês:</strong> antes do imposto e da previdência. É o valor do cargo, e nem sempre é o que a pessoa recebe: quem é servidor de carreira pode escolher o salário do cargo de origem, e o governador em exercício pode continuar recebendo pelo próprio órgão. Onde isso acontece, a linha diz.",
        `<strong>Limite:</strong> nenhum governador pode ganhar mais que um ministro do STF (${SUBSIDIO_TXT}).`],
      resumo: `Mediana dos ${GOV.e.length} estados: ${reais(mg)} por mês, o salário do cargo de governador.`,
      alto: linhaPosseHTML(diaDaLista), modificado: diaDaLista ? (PAGINAS_POSSE.set("governadores", diaDaLista), diaDaLista) : null,
      tabela: `<div class="rolagem" tabindex="0" role="region" aria-label="Governadores: salário do cargo por estado"><table class="tabela-gov"><thead><tr><th>Estado</th><th class="num">Subsídio do cargo de governador</th><th class="num">Subsídio do cargo de vice</th></tr></thead><tbody>${linhas}</tbody></table></div>`,
      nota: "Em ordem do maior para o menor salário do cargo. É o valor fixado para o cargo no estado; a página de cada um mostra quem governa hoje, a lei e, onde a folha de pagamento abre, o que foi pago mês a mês.", trilha: [["Governadores", null]] });
  }
  // deputados estaduais, um estado por página
  for (const uf of [...ESTADOS_COM_PAGINA].sort()) {
    const a = estados[uf], LC = listaCargo(deputadosEstaduais.filter((p) => p.uf === uf)), ls = LC.main, semV = ASSEMBLEIA_SEM_VERBA.has(uf);
    if (!ls.length) continue;
    const sub = (a.subsidio || [])[(a.subsidio || []).length - 1];
    // na mediana, fora quem não tem a verba do ano (à espera da fonte ou fora da lista dela), como no app.js
    const lm = comCusto(ls);
    const m = medianaN(lm.map(valorLista)), nomeDep = depUF(uf), de = deUF(uf), nUF = LC.total;
    const intro = [
      `<strong>Salário:</strong> ${a.subsidio_folha ? `vem da folha de pagamento da ${esc(a.casa)}` : sub ? `${esc(reais(sub[1]))} por mês, bruto, fixado em lei, desde ${esc(mesAno(sub[0]))}` : "a fonte não informa o valor"}.${a.fontes && a.fontes.subsidio ? ` Fonte: ${fonteLink(a.casa, a.fontes.subsidio)}.` : ""}`,
      semV ? `<strong>Verba do gabinete (${esc(a.verba_nome || "verba")}):</strong> ${esc(ponto((a.verba_notas || [])[0] || `a ${a.casa} não publica a verba de cada deputado na fonte que lemos`))} Por isso a página mostra só o que vai para o bolso, e não o custo.`
        : `<strong>Verba do gabinete (${esc(a.verba_nome)}):</strong> ${esc(ponto(a.verba_regra || "valor mensal por gabinete para despesas do mandato"))}${a.fontes && a.fontes.verba ? ` Fonte: ${fonteLink(a.casa, a.fontes.verba)}.` : ""}`];
    paginaCargo({ caminho: `deputados-estaduais/${uf.toLowerCase()}`, rotulo: a.casa, h1: `${semV ? "Quanto ganha" : "Quanto ganha e quanto custa"} cada um dos ${nUF} ${nomeDep} ${de}`,
      titulo: `Salário de ${uf === "DF" ? "deputado distrital" : "deputado estadual"} ${de}: ${semV ? "quanto ganha" : "quanto ganha e quanto custa"} cada um dos ${nUF} | Contas do Poder`,
      descricao: semV ? `Mediana de ${reais(m)} por mês em ${ANO_LISTA}: o que vai para o bolso de cada um dos ${nUF} ${nomeDep} ${de}, com a fonte oficial.` : `Mediana de ${reais(m)} por mês em ${ANO_LISTA}. Salário e verba do gabinete de cada um dos ${nUF} ${nomeDep} ${de}, com a fonte oficial.`,
      intro: [...intro, ...(FORA_DE_DIA[`assembleias/${uf.toLowerCase()}`] ? [foraDeDiaHTML(`assembleias/${uf.toLowerCase()}`)] : [])], resumo: `Mediana de ${ANO_LISTA}: ${reais(m)} por mês${semV ? ", o que vai para o bolso" : " de custo"}, entre ${lm.length} dos ${nUF} ${nomeDep} no cargo (os que tiveram pelo menos 3 meses em ${ANO_LISTA}${lm.length < ls.length ? " e têm a verba na fonte que lemos" : ""}).${fimRes(LC)} Dados da ${a.casa} até ${mesAno(a.ultimo_mes)}.`,
      tabela: tabelaCargo(`${maiuscula(nomeDep)} ${de}: custo por mês`, ls, { sub: (p) => p.pt || "partido não informado", gastos: a.verba_nome || "Verba do gabinete" }) + tabelaExtra(`${maiuscula(nomeDep)} ${de} sem ${ANO_LISTA} completo`, LC.extra, { sub: (p) => p.pt || "partido não informado" }), nota: esc(semV ? NOTA_BOLSO : NOTA_CUSTO), trilha: [[`${maiuscula(nomeDep)} ${de}`, null]] });
  }
}

// ------------------------------------------------------------------ correções (/correcoes, de site/dados/correcoes.json)
const COR = ler("correcoes.json", null);
if (COR) {
  const link = (ref) => {
    const g = /^governador\/([a-z]{2})$/.exec(ref);
    if (g) return `<a href="/${ref}">${esc(`Governo ${deUF(g[1].toUpperCase())}`)}</a>`;
    const cid = /^cidade\/(\d+)$/.exec(ref); // a página da cidade, pelo código IBGE; código que não existe: sem link (e sem derrubar o build)
    if (cid) { const c = CIDADE_POR_COD.get(cid[1]); return c ? `<a href="/${esc(c.caminho)}">${esc(`Câmara Municipal ${deCidade(c.cod, c.n)} (${c.uf})`)}</a>` : null; }
    if (ref === "balanco") return ler("balanco.json", null) ? '<a href="/balanco">Balanço 2023–2026</a>' : null;
    const p = porId.get(ref);
    return p && END.p[ref] ? `<a href="/${esc(END.p[ref])}">${esc(p.n)}</a>` : null;
  };
  const lista = (COR.c || []).map((c, i) => ({ ...c, i })).sort((a, b) => b.data.localeCompare(a.data) || a.i - b.i);
  const itens = lista.map((c) => {
    const links = (c.paginas || []).map(link).filter(Boolean);
    return `<li class="cartao correcao"><p class="rotulo">${esc(dataBR(c.data))}${c.aviso ? ` · avisado por ${esc(c.aviso)}` : ""}</p>`
      + `<h2 class="h3">${esc(c.titulo)}</h2>${(c.texto || []).map((t) => `<p>${esc(t)}</p>`).join("")}`
      + (links.length ? `<p class="correcao__paginas pequeno">${links.length === 1 ? "Página corrigida" : `Páginas corrigidas (${links.length})`}: ${links.join(", ")}</p>` : "")
      + "</li>";
  });
  const corpo = `<section class="bloco" id="correcoes"><p class="rotulo">Transparência do site</p><h1 class="titulo-pagina">Correções</h1><p class="discreto">${esc(COR.intro || "")}</p>`
    + `<ol class="correcoes">${itens.join("")}</ol></section>`;
  const texto = `Os erros do site que já corrigimos: o que estava errado, o que mudou e quais páginas foram afetadas. ${lista.length} ${lista.length === 1 ? "correção" : "correções"} até agora.`;
  paginas.push(["correcoes", pagina("correcoes", "Correções | Contas do Poder", texto, corpo)]);
}

// ------------------------------------------------------------------ Índice de Transparência dos estados (/indice)
// de site/dados/indice_transparencia.json: a lista dos estados com o índice geral e o de cada bloco (cada fonte do
// estado: governo, Assembleia, prefeitura e Câmara da capital) em texto; os estados com algum bloco a conferir vêm à
// parte, com o índice parcial. O app.js desenha as barras e os critérios. O texto do contexto e os nomes dos blocos da
// capital ("Prefeitura do Recife") são os mesmos do app.js (textoContextoIndice, tituloBloco): mudando um, mude o outro
const IDX = ler("indice_transparencia.json", null);
if (IDX && Array.isArray(IDX.estados) && IDX.estados.length) {
  const M = IDX.meta || {}, BL = M.blocos || [];
  const nulo = (v) => v === null || v === undefined;
  const n2 = (v) => (nulo(v) ? "a conferir" : num(v, 2));
  const com = IDX.estados.filter((e) => !nulo(e.indice) && !(e.a_conferir || []).length)
    .sort((a, b) => Number(b.indice.toFixed(2)) - Number(a.indice.toFixed(2)) || a.nome.localeCompare(b.nome, "pt-BR")); // como no app.js
  const sem = IDX.estados.filter((e) => !com.includes(e)).sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
  // o link de cada bloco para a página do site com os números daquela fonte, quando ela existe (a da capital do estado)
  const capital = (meta, e) => Object.values((meta && meta.cidades) || {}).find((c) => c.uf === e.uf && (!e.capital || c.n === e.capital));
  const listaE = (xs) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs[xs.length - 1]}`);
  const deNome = (n) => `${["Recife", "Rio de Janeiro"].includes(n) ? "do" : "de"} ${n}`;
  const tituloBloco = (b, x) => (!x || !x.cidade ? b.titulo
    : / da capital$/.test(b.titulo) ? `${b.titulo.replace(/ da capital$/, "")} ${deNome(x.cidade)}` : `${b.titulo} (${x.cidade})`);
  const linkBloco = (e, b) => {
    const uf = e.uf.toLowerCase();
    if (b.id === "governo" && GOV.e.some((g) => g.uf === e.uf)) return `/governador/${uf}`;
    if (b.id === "assembleia" && estados[e.uf] && GOV.e.some((g) => g.uf === e.uf)) return `/deputados-estaduais/${uf}`;
    const c = b.id === "prefeitura" ? capital(PRE.meta, e) : b.id === "camara" ? capital(CAM.meta, e) : null;
    return c ? `/cidade/${slugTxt(c.n)}-${uf}` : null;
  };
  const blocoTxt = (e, b) => {
    const x = (e.blocos || {})[b.id] || {}, u = linkBloco(e, b);
    const t = tituloBloco(b, x), nome = u && !x.nao_se_aplica ? `<a href="${esc(u)}">${esc(t)}</a>` : esc(t);
    return `${nome} ${x.nao_se_aplica ? "não se aplica" : nulo(x.indice) ? "a conferir" : `${n2(x.indice)} (completude ${n2(x.completude)}, facilidade ${n2(x.facilidade)})`}`;
  };
  const nFontes = IDX.estados.reduce((a, e) => a + BL.filter((b) => { const x = (e.blocos || {})[b.id]; return x && !x.nao_se_aplica; }).length, 0);
  const contexto = `Não existe uma base nacional com esses números. Cada órgão publica os seus no próprio portal, do seu jeito: em planilha, em página, em PDF, às vezes só depois de um CAPTCHA. Para reunir tudo, entramos em cada uma das ${nFontes} fontes dos ${IDX.estados.length} estados, baixamos os dados (com um robô, onde o portal deixa) e conferimos. O índice mede esse caminho: o que cada fonte mostra e como dá para obter os dados.`;
  const item = (e) => `<li><strong>${esc(e.nome)}</strong>: `
    + (com.includes(e) ? `índice ${n2(e.indice)}` : nulo(e.indice_parcial) ? "índice geral a conferir"
      : `índice parcial ${n2(e.indice_parcial)}, com ${e.blocos_com_nota} de ${e.blocos_que_valem} blocos`)
    + (BL.length ? `; ${BL.map((b) => blocoTxt(e, b)).join("; ")}` : "") + "</li>";
  const listaSem = sem.length ? `<h2 class="h3">Com algum bloco a conferir</h2><p class="discreto">Fora da ordem acima. O índice parcial é a média só dos blocos que já têm nota; o índice geral sai quando todos tiverem.</p><ul class="indice-previa">${sem.map(item).join("")}</ul>` : "";
  // no fim da lista, o link da página dos deputados de cada estado (o destino de "Deputados estaduais" na inicial); o app.js desenha o mesmo em secIndice
  const ufsAss = [...ESTADOS_COM_PAGINA].sort((a, b) => ESTADOS[a].localeCompare(ESTADOS[b], "pt-BR"));
  const assembleias = ufsAss.length ? `<nav class="atalhos" id="assembleias" aria-labelledby="t-assembleias"><h2 class="h3" id="t-assembleias">Deputados estaduais e distritais, por estado</h2>`
    + `<p>${ufsAss.map((uf) => `<a href="/deputados-estaduais/${uf.toLowerCase()}">${esc(ESTADOS[uf])}</a>`).join("\u00a0· ")}</p></nav>` : "";
  const titulo = M.titulo || "Índice de Transparência dos estados";
  const corpo = `<section class="bloco" id="indice"><div class="indice-topo"><p class="rotulo">Estados</p><h1 class="titulo-pagina">${esc(titulo)}</h1>`
    + (M.pergunta ? `<p class="lide">${esc(M.pergunta)}</p>` : "")
    + `<p class="indice-topo__contexto">${esc(contexto)}</p>`
    + `<p class="pequeno">Conferido em ${esc(dataBR(M.conferido_em))}. ${com.length} estados com índice geral${sem.length ? `; em ${sem.length === 1 ? esc(sem[0].nome) : `${sem.length} (${esc(listaE(sem.map((e) => e.nome)))})`}, algum bloco ainda está a conferir` : ""}.</p></div>`
    + `<ol class="indice-previa">${com.map(item).join("")}</ol>${listaSem}${assembleias}`
    + (M.como || []).map((c) => `<p class="discreto">${esc(c)}</p>`).join("") + "</section>";
  const texto = `${M.pergunta || titulo} Não existe uma base nacional: são ${nFontes} fontes oficiais, cada uma publicada do seu jeito. A nota de cada uma, critério por critério, com a prova. Conferido em ${dataBR(M.conferido_em)}.`;
  paginas.push(["indice", pagina("indice", `${titulo} | Contas do Poder`, texto, corpo, { extras: ["/dados/indice_transparencia.json"] })]);
}


// ------------------------------------------------------------------ Judiciário (/judiciario)
// Os 7 órgãos (STF, STJ, TST, STM, TSE, CNJ e PGR), com quem está no cargo e a média por mês desde jan/2025; o app.js
// desenha a mesma página com o último mês de cada um e quem saiu
if (judiciario.length) {
  const mesTxt = (m) => `${MESES[(m % 100) - 1]}/${Math.floor(m / 100)}`;
  const lide = "Quanto recebe quem está no topo da Justiça: os ministros do STF, do STJ, do TST, do STM e do TSE, os conselheiros do CNJ e o procurador-geral da República. Mês a mês desde jan/2025, pela folha de pagamento de cada órgão, com o link da fonte de cada mês.";
  const bloco = ([sigla, o]) => {
    const ps = judiciario.filter((p) => p.org === sigla && p.x).sort((a, b) => a.n.localeCompare(b.n, "pt-BR"));
    const linha = (p) => {
      const r = p.per.leg, med = r && naMedia(r, "g") ? (r.g - fora(r).g) / naMedia(r, "g") : 0;
      return `<li><a href="/${esc(END.p[p.id] || p.id)}">${esc(p.n)}</a> <small>${esc(p.g)}${med ? ` · ${esc(reais(med))} por mês, em média, desde jan/2025` : ""}</small></li>`;
    };
    return `<h2 class="h3">${esc(o.n)} (${esc(sigla)})</h2><p class="discreto">${ps.length} no cargo · dados até ${mesTxt(o.ultimo_mes)}${viaDJB(o.via) ? (Object.values(o.fonte_mes || {}).some((u) => !/dadosjusbr/i.test(u)) ? " · via DadosJusBr e consulta oficial" : " · via DadosJusBr") : ""}</p><ul class="lista">${ps.map(linha).join("")}</ul>`;
  };
  const corpo = '<section class="bloco" id="judiciario" aria-labelledby="t-judiciario"><p class="rotulo">Justiça</p><h1 id="t-judiciario" class="titulo-pagina">Judiciário</h1>'
    + `<p class="lide">${esc(lide)}</p>${Object.entries(ORGAOS_J).map(bloco).join("")}</section>`;
  paginas.push(["judiciario", pagina("judiciario", "Judiciário: quanto recebem os ministros dos tribunais superiores, o CNJ e a PGR | Contas do Poder", lide, corpo, { extras: ["/dados/judiciario.json"] })]);
}

// ------------------------------------------------------------------ O que é cada número (/entenda) e Fontes dos dados (/fontes)
for (const [id, titulo, descricao, secao] of [
  ["entenda", "O que é cada número: o que quer dizer cada termo do contracheque | Contas do Poder", "O que quer dizer cada termo do Contas do Poder: salário bruto, cota parlamentar, equipe do gabinete, verba, o custo total e a comparação com a renda de quem trabalha.", SEC_ENTENDA],
  ["fontes", "Fontes dos dados: de onde vem cada número | Contas do Poder", "As fontes oficiais de todos os números do Contas do Poder, com os links: Câmara, Senado, governo federal, estados, municípios e tribunais.", SEC_FONTES],
]) {
  const corpo = secao.replace('<details class="fontes-lista">', '<details class="fontes-lista" open>') // a lista das fontes com os links abre aberta
    .replace(/<h2 id="t-(entenda|fontes)">/, '<h1 id="t-$1" class="titulo-pagina">').replace("</h2>", "</h1>")
    .replace(/<h3>/g, '<h2 class="h3">').replace(/<\/h3>/g, "</h2>"); // sem pular de nível: h1, depois h2
  paginas.push([id, pagina(id, titulo, descricao, corpo, { carregando: false, leve: true })]);
}

// ------------------------------------------------------------------ dados abertos (/dados-abertos)
// Os dados não dependem deste site: as cópias públicas (COPIAS) e cada arquivo de site/dados/, com o tamanho e a
// impressão digital (SHA-256), para qualquer cópia poder ser conferida. O manifesto (publicar/dados/manifesto.json) é
// o que o app.js lê para desenhar a página; aqui, a mesma página pronta, para quem não roda JavaScript.
// Uma cópia nova (Zenodo, Software Heritage, um espelho do repositório): uma linha em COPIAS.
const COPIAS = [
  { nome: "GitHub", url: "https://github.com/jflaloux/contas-do-poder", texto: "O código do site, os robôs que coletam os dados e os próprios dados, com o histórico de cada mudança." },
  { nome: "Pacote completo (ZIP)", url: "https://github.com/jflaloux/contas-do-poder/archive/refs/heads/main.zip", texto: "Tudo o que está no GitHub num arquivo só, na versão mais recente." },
  { nome: "Zenodo (CERN), com DOI", url: "https://doi.org/10.5281/zenodo.23109646", texto: "Cópia permanente de cada versão publicada no GitHub (a primeira, de 02/10/2026), guardada pelo CERN. O DOI não muda e leva sempre à versão mais nova." },
  { nome: "Software Heritage", url: "https://archive.softwareheritage.org/browse/origin/?origin_url=https://github.com/jflaloux/contas-do-poder", texto: "Arquivo universal de código-fonte, mantido pela Inria e apoiado pela Unesco. Guarda o repositório com o histórico de cada mudança (primeira cópia em 02/10/2026); o endereço mostra a cópia mais nova." },
  { nome: "Codeberg", url: "https://codeberg.org/jflaloux/contas-do-poder", texto: "Cópia do repositório numa plataforma europeia sem fins lucrativos, fora do GitHub (a primeira, de 02/10/2026). Cada versão vai para o GitHub e para o Codeberg ao mesmo tempo." },
  { nome: "Internet Archive", url: "https://web.archive.org/web/*/contasdopoder.com/*", texto: "As páginas do site guardadas pelo Wayback Machine, com a data de cada cópia." },
];
const DESCRICAO_ARQ = {
  "dados.json": "Deputados federais, senadores, presidente, vice e ministros: o que vai para o bolso e os gastos de cada um, mês a mês.",
  "camaras.json": "Vereadores das capitais com dados abertos de cada um: salário, verba do gabinete e equipe, mês a mês.",
  "prefeituras.json": "Prefeito, vice e secretários das capitais com a folha aberta: o que cada um recebe, mês a mês.",
  "assembleias.json": "Deputados estaduais e distritais: salário, verba do gabinete e equipe, mês a mês.",
  "governadores.json": "Governadores e vices: o salário do cargo (com a lei de cada valor), quem governou desde 2023 e a folha mês a mês.",
  "municipios.json": `As ${(MUN.m || []).length.toLocaleString("pt-BR")} cidades: o gasto da Câmara Municipal (Siconfi), a população, o número de vereadores e o salário médio (IBGE).`,
  "indice_transparencia.json": "O Índice de Transparência: a nota de cada fonte de cada estado, critério por critério, com a prova.",
  "judiciario.json": "Judiciário (STF, STJ, TST, STM, TSE, CNJ e PGR): quanto recebe quem está no cargo e quem saiu, mês a mês desde jan/2025, pela folha de cada órgão, com as diárias à parte.",
  "enderecos.json": "O endereço de cada página do site (e os endereços antigos, que redirecionam).",
  "correcoes.json": "Os erros do site já corrigidos: o que estava errado e o que mudou.",
  "atividade.json": "Presença no Plenário e projetos de cada deputado federal e senador desde fev/2023: X de Y, sem nota nem ranking, com a fonte (a Câmara conta por dia de sessão e o Senado por votação nominal: contas diferentes).",
  "bens.json": "Bens declarados à Justiça Eleitoral (TSE) na candidatura por quem está no cargo e tem página no site: só o tipo e o valor, informados pela própria pessoa (em geral o valor de compra), sem descrição dos bens nem CPF. Sem ranking nem comparação.",
  "balanco.json": "Balanço de deputados federais e senadores desde fev/2023: o que cada um recebeu e o que o mandato usou (cota, outros gastos, equipe), total e média por mês, e a soma e a mediana por estado.",
  "balanco.csv": "O mesmo balanço, uma linha por pessoa, para abrir em planilha. É conservador: médias com menos de 3 meses e o total de quem fica fora das comparações vêm em branco, com colunas de aviso (a página mostra esses valores com a etiqueta).",
  "situacao.json": "A situação de cada fonte: até que mês vão os dados, quando foram lidos pela última vez e o motivo de qualquer atraso (página Atualização dos dados).",
};
const descricaoArq = (a) => DESCRICAO_ARQ[a]
  || (/^interior\/([a-z]{2})\.json$/.test(a) ? `${ESTADOS[a.slice(9, 11).toUpperCase()] || a}: vereadores, prefeito e vice de cada cidade, pela folha que o município manda ao Tribunal de Contas, mês a mês.` : "")
  || (/^interior-cargo\/([a-z]{2})\.json$/.test(a) ? `${ESTADOS[a.slice(15, 17).toUpperCase()] || a}: ${a.startsWith("interior-cargo/rj") ? "total pago aos agentes políticos de cada Câmara" : "total pago ao cargo de vereador, prefeito e vice de cada cidade"} e quantas pessoas estavam no cargo, mês a mês, pela folha que o município manda ao Tribunal de Contas (o tribunal não publica o valor de cada pessoa).` : "")
  || (/^bens-interior\/([a-z]{2})\.json$/.test(a) ? `${ESTADOS[a.slice(13, 15).toUpperCase()] || a}: bens declarados à Justiça Eleitoral (TSE) na candidatura de 2024 por vereadores, prefeito e vice de cada cidade, pelo nome: só o tipo e o valor, informados pela própria pessoa.` : "")
  || (/^vereadores\/([A-Z]{2})\.json$/.test(a) ? `Vereadores eleitos em 2024 em cada cidade ${deUF(a.slice(11, 13))} (TSE).` : "");
function manifesto() {
  const arquivos = [];
  const andar = (pasta, rel) => {
    for (const e of fs.readdirSync(pasta, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name))) {
      const a = path.join(pasta, e.name), r = rel ? `${rel}/${e.name}` : e.name;
      if (e.isDirectory()) andar(a, r);
      else if (e.isFile() && /\.(json|csv)$/.test(e.name)) {
        const conteudo = fs.readFileSync(a);
        arquivos.push({ arquivo: r, bytes: conteudo.length, sha256: createHash("sha256").update(conteudo).digest("hex"), descricao: descricaoArq(r) });
      }
    }
  };
  andar(path.join(SITE, "dados"), "");
  return { gerado_em: new Date().toISOString().slice(0, 19), site: DOMINIO, copias: COPIAS, arquivos }; // a data desta publicação
}
const MANIFESTO = manifesto();
const tamanhoTxt = (b) => (b >= 1048576 ? `${(b / 1048576).toFixed(1).replace(".", ",")} MB` : `${Math.max(1, Math.round(b / 1024))} KB`);
{
  const lide = "Este site é uma forma de ler dados que já são públicos. Os dados, os robôs que os coletam e o código do site têm cópias públicas e verificáveis fora daqui. Qualquer pessoa pode baixar tudo, conferir com as fontes oficiais e publicar de novo. Se este endereço sair do ar, os dados continuam disponíveis.";
  const linha = (a) => `<tr><td><a href="/dados/${esc(a.arquivo)}" download>${esc(a.arquivo)}</a>${a.descricao ? `<small class="tabela-gov__obs">${esc(a.descricao)}</small>` : ""}<span class="hash">${a.sha256}</span></td><td class="num">${tamanhoTxt(a.bytes)}</td></tr>`;
  const corpo = '<section class="bloco" id="dados-abertos" aria-labelledby="t-dados"><p class="rotulo">Transparência do site</p>'
    + '<h1 id="t-dados" class="titulo-pagina">Dados abertos: baixe tudo</h1>'
    + `<p class="lide">${esc(lide)}</p><h2 class="h3">Onde estão as cópias</h2><ul class="copias">`
    + COPIAS.map((c) => `<li><a href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.nome)}&nbsp;↗</a> <span>${esc(c.texto)}</span></li>`).join("")
    + `</ul><h2 class="h3">Os arquivos de dados</h2>${AVISO_EQUIPE_SENADO ? `<p class="aviso">${AVISO_EQUIPE_SENADO}</p>` : ""}<table class="tabela-gov tabela-dados"><thead><tr><th>Arquivo e impressão digital (SHA-256)</th><th class="num">Tamanho</th></tr></thead><tbody>`
    + MANIFESTO.arquivos.map(linha).join("") + '</tbody></table><p class="nota">Até que mês vão os dados de cada fonte e quando foram lidos pela última vez: <a href="/atualizacao">atualização dos dados</a>. O que o site é, a privacidade e como pedir uma correção: <a href="/sobre">sobre e privacidade</a>.</p></section>';
  const titulo = "Dados abertos: baixe tudo | Contas do Poder";
  const LD_DATASET = { "@context": "https://schema.org", "@type": "Dataset", name: "Contas do Poder: dados", url: `${DOMINIO}/dados-abertos`, inLanguage: "pt-BR",
    description: "Quanto ganham e quanto custam agentes públicos do Brasil (Congresso, governo federal, governadores, Assembleias, câmaras municipais e tribunais superiores), por mês, a partir de dados públicos oficiais. Cada arquivo traz o link da fonte.",
    license: "https://creativecommons.org/licenses/by/4.0/", isAccessibleForFree: true, creator: { "@type": "Organization", name: "Contas do Poder", url: `${DOMINIO}/` },
    dateModified: DATA_ATUALIZADA, temporalCoverage: "2023-02/..", spatialCoverage: { "@type": "Country", name: "Brasil" },
    sameAs: COPIAS.map((c) => c.url).filter((u) => /doi\.org/.test(u)),
    distribution: MANIFESTO.arquivos.filter((a) => !a.arquivo.includes("/")).map((a) => ({ "@type": "DataDownload", encodingFormat: a.arquivo.endsWith(".csv") ? "text/csv" : "application/json", contentUrl: `${DOMINIO}/dados/${a.arquivo}`, name: a.arquivo, contentSize: `${a.bytes} B`, sha256: a.sha256 })) };
  paginas.push(["dados-abertos", pagina("dados-abertos", titulo, lide, corpo, { extras: ["/dados/manifesto.json"], ld: [LD_DATASET] })]);
}

// ------------------------------------------------------------------ atualização dos dados (/atualizacao, de site/dados/situacao.json)
// Cada fonte do site: até que mês vão os dados e a situação da última leitura. A frase de cada situação vem pronta do
// arquivo (feito pelo robô no fim de cada rodada). Mesma página do app.js (secAtualizacao), para quem não roda JavaScript.
const SIT = ler("situacao.json", null);
if (SIT && (SIT.fontes || []).length) {
  const sit = SIT.situacoes || {}, fontes = SIT.fontes;
  const mes = (m) => `${MESES[(m % 100) - 1]}/${Math.floor(m / 100)}`;
  const conta = {};
  fontes.forEach((f) => { conta[f.situacao] = (conta[f.situacao] || 0) + 1; });
  const quando = SIT.gerado_em ? dataBR(String(SIT.gerado_em).slice(0, 10)) : "";
  const fechado = SIT.ultimo_mes_fechado ? mes(SIT.ultimo_mes_fechado) : "";
  // a frase pronta começa, às vezes, com o próprio rótulo ("Atraso da própria fonte: ..."): ao lado do rótulo, só o motivo
  const motivo = (f) => { const r = `${sit[f.situacao] || ""}: `, t = f.texto || ""; const m = t.startsWith(r) ? t.slice(r.length) : t; return m.charAt(0).toUpperCase() + m.slice(1); };
  const idFonte = (id) => `fonte-${String(id).replace(/[^A-Za-z0-9]+/g, "-")}`;
  // o que mudou na rodada (chave "rodada"): o mesmo texto do app.js (blocoRodada); sem a chave, ou sem rodada anterior, não há bloco
  const blocoRodada = (() => {
    const R = SIT.rodada;
    if (!R || !R.anterior || !R.semana) return "";
    const porId = new Map(fontes.map((f) => [f.id, f]));
    const juntar = (ids) => (ids || []).map((id, i, a) => `${porId.get(id) ? `<a href="#${idFonte(id)}">${esc(porId.get(id).nome)}</a>` : esc(id)}${i === a.length - 2 ? " e " : i < a.length - 2 ? ", " : ""}`).join("");
    const clausula = (ids, zero, um, varios) => `<li>${(ids || []).length === 0 ? zero : `${(ids || []).length === 1 ? um : `${ids.length} ${varios}`} (${juntar(ids)})`}</li>`;
    const quando = `Rodada de ${dataBR(R.semana)}`, ant = dataBR(R.anterior);
    const mudou = (R.quebrou || []).length + (R.voltou || []).length + (R.continua || []).length;
    return '<div class="rodada" id="rodada"><h2 class="h3">O que mudou nesta rodada</h2>'
      + (mudou === 0 ? `<p style="margin:0">${quando}: nenhuma mudança desde a de ${ant}.</p>`
        : `<p style="margin:0">${quando}, comparada com a de ${ant}:</p><ul class="lista">`
          + clausula(R.quebrou, "nenhuma fonte passou a ter problema", "1 fonte passou a ter problema", "fontes passaram a ter problema")
          + clausula(R.voltou, "nenhuma voltou", "1 voltou", "voltaram")
          + clausula(R.continua, "nenhuma continua com problema", "1 continua com problema", "continuam com problema") + "</ul>")
      + '<p class="discreto pequeno" style="margin:0">Problema é a coleta que falhou ou dados atrasados sem motivo conhecido. O atraso da própria fonte e as fontes congeladas não contam.</p></div>';
  })();
  const linha = (f, ancora) => `<tr${ancora ? ` id="${idFonte(f.id)}"` : ""}><td><a href="${esc(f.url)}" target="_blank" rel="noopener">${esc(f.nome)}&nbsp;↗</a>`
    + (f.via ? `<small class="tabela-gov__obs">Dados pelo ${esc(f.via)}${viaDJB(f.via) ? " (CC BY 4.0)" : ""}</small>` : "") + "</td>"
    + `<td data-rotulo="Dados até">${f.ultimo_mes ? mes(f.ultimo_mes) : "—"}</td>`
    + `<td data-rotulo="Última coleta">${f.ultima_coleta ? dataBR(f.ultima_coleta) : "—"}</td>`
    + `<td data-rotulo="Situação"><span class="${f.situacao === "em_dia" ? "etiqueta" : f.situacao === "congelada" ? "etiqueta etiqueta--fora" : "etiqueta etiqueta--estimativa"}">${esc(sit[f.situacao] || f.situacao)}</span>`
    + (f.situacao !== "em_dia" && f.texto ? `<small class="tabela-gov__obs">${esc(motivo(f))}</small>` : "") + "</td></tr>";
  const tabela = (nome, lista, ancora) => `<table class="tabela-atualizacao"><caption class="visualmente-oculto">${esc(nome)}</caption>`
    + "<thead><tr><th>Fonte</th><th>Dados até</th><th>Última coleta</th><th>Situação</th></tr></thead>"
    + `<tbody>${lista.map((f) => linha(f, ancora)).join("")}</tbody></table>`;
  const fora = fontes.filter((f) => f.situacao !== "em_dia");
  const lide = "Cada órgão publica os dados no seu ritmo. Aqui está, fonte por fonte, até que mês vão os números do site e quando foram lidos pela última vez.";
  const corpo = '<section class="bloco" id="atualizacao" aria-labelledby="t-atualizacao"><p class="rotulo">Transparência do site</p>'
    + '<h1 id="t-atualizacao" class="titulo-pagina">Atualização dos dados</h1>'
    + `<p class="lide">${esc(lide)}</p>`
    + '<div class="estatisticas">' + Object.keys(sit).filter((s) => conta[s]).map((s) =>
      `<div class="estatistica"><span class="rotulo">${esc(sit[s])}</span><span class="estatistica__valor">${conta[s]}</span><span class="estatistica__comp">${conta[s] === 1 ? "fonte" : "fontes"}</span></div>`).join("") + "</div>"
    + `<p class="discreto pequeno">${[quando ? `Lista refeita em ${quando}.` : "", fechado ? `O último mês fechado é ${fechado}.` : ""].filter(Boolean).join(" ")}</p>`
    + blocoRodada
    + (fora.length ? `<h2 class="h3">Fontes que não estão em dia</h2><p class="discreto">Cada uma também aparece no grupo dela, mais abaixo.</p>${tabela("Tabela das fontes que não estão em dia: dados até, última coleta e situação", fora)}` : "")
    + (SIT.grupos || []).map((g) => {
      const lista = fontes.filter((f) => f.grupo === g.id);
      return lista.length ? `<h2 class="h3">${esc(g.nome)} (${lista.length})</h2>${tabela(g.nome, lista, true)}` : "";
    }).join("")
    + '<h2 class="h3">Como ler esta página</h2><ul class="lista">'
    + "<li><strong>Dados até: </strong>o último mês com dados no site.</li>"
    + "<li><strong>Última coleta: </strong>o dia da última leitura da fonte que deu certo. O traço (—) quer dizer que ainda não há registro dessa leitura.</li>"
    + `<li><strong>${esc(sit.em_dia || "Em dia")}: </strong>os dados vão até menos de 3 meses antes do último mês fechado${fechado ? ` (${fechado})` : ""}. Várias fontes publicam cada mês com 1 ou 2 meses de atraso, e isso conta como em dia.</li>`
    + `<li><strong>${esc(sit.atraso_fonte || "Atraso da própria fonte")}: </strong>o órgão publica com atraso ou deixou de mostrar o dado; o motivo está ao lado.</li>`
    + `<li><strong>${esc(sit.lista_antiga || "Lista oficial antiga")}: </strong>a coleta deu certo, mas a lista de quem está em exercício que o órgão publica não abriu; o site usa a última lista lida, e as datas estão ao lado.</li>`
    + `<li><strong>${esc(sit.congelada || "Congelada")}: </strong>a fonte parou de publicar o que o site mostra, ou a coleta dela está parada. O site fica com o último dado publicado; o motivo e o que vale para aquela fonte estão ao lado.</li>`
    + `<li><strong>${esc(sit.atrasada || "Atrasada")}: </strong>os dados vão até 3 meses ou mais antes do último mês fechado, sem motivo conhecido.</li>`
    + `<li><strong>${esc(sit.falhou || "A coleta falhou")}: </strong>a última leitura da fonte não deu certo; o site mostra os últimos dados obtidos.</li></ul>`
    + '<p class="nota">Os robôs leem de novo as fontes que abrem de fora do Brasil toda semana e as que só abrem do Brasil uma vez por mês; a fonte congelada segue a frase própria dela na lista. Esta lista em JSON, para quem quiser conferir ou reaproveitar: <a href="/dados/situacao.json" download>situacao.json</a>. Os arquivos de dados e as cópias públicas estão em <a href="/dados-abertos">dados abertos</a>.</p></section>';
  const titulo = "Atualização dos dados: até que mês vai cada fonte | Contas do Poder";
  paginas.push(["atualizacao", pagina("atualizacao", titulo, lide, corpo, { extras: ["/dados/situacao.json"] })]);
}

// ------------------------------------------------------------------ balanço do mandato (/balanco, de site/dados/balanco.json)
// A página de verdade (filtros, lista, estados, imagem para compartilhar) é feita pelo app.js (secBalanco); aqui, o que vale sem
// JavaScript: o título, o período, o que ler antes dos números, o quadro de cada casa e as fontes. O texto de balPontos é o mesmo do app.js.
if (BAL && (BAL.p || []).length) {
  const mes = (m) => `${MESES[(m % 100) - 1]}/${Math.floor(m / 100)}`;
  const listaE = (xs) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs[xs.length - 1]}`);
  const PARTE = { r: "recebeu", c: "cota", o: "outros gastos", e: "equipe" };
  const ultimo = Math.max(...Object.values(BAL.meta.faixas).flatMap((f) => Object.values(f).map((x) => x[1])));
  const faixas = (k) => {
    const f = BAL.meta.faixas[k], grupos = new Map();
    for (const c of ["r", "c", "o", "e"]) grupos.set(f[c][1], [...(grupos.get(f[c][1]) || []), PARTE[c]]);
    return [...grupos].sort((a, b) => b[0] - a[0]).map(([m, nomes]) => `${listaE(nomes)} até ${mes(m)}`).join("; ");
  };
  const reaisB = (v) => (v === null || v === undefined ? "—" : `R$\u00a0${Math.round(v).toLocaleString("pt-BR")}`);
  const periodo = `mandato 2023–2026, de fev/2023 a ${mes(ultimo)}`;
  const f = BAL.meta.faixas, minimo = BAL.meta.meses_minimos_mediana || 3;
  const acima = typeof BAL.meta.acima_100 === "number" ? BAL.meta.acima_100 : undefined;
  const EXPLICA_LIMITE = "O limite é o valor-base do estado. A regra da Câmara paga, além dele, até quatro trechos aéreos por mês entre Brasília e o estado, um adicional para cargos como líder, vice-líder e presidente ou vice-presidente de comissão, e as missões do Parlasul; o que passar do saldo do ano é descontado do salário (Ato da Mesa nº 43/2009). Por isso a % pode passar de 100%. Ela é do período todo, não de um ano, e a fonte não diz o motivo em cada caso."; // a mesma do app.js
  const atoLimite = (BAL.meta.fontes || []).find((x) => /atodamesa-43-/.test(x.url));
  const comAto = (html) => (atoLimite ? html.replace("Ato da Mesa nº 43/2009", `<a href="${esc(atoLimite.url)}" target="_blank" rel="noopener">Ato da Mesa nº 43/2009&nbsp;↗</a>`) : html);
  const lim = BAL.meta.limite_ate ? `fev/2023 a ${mes(BAL.meta.limite_ate)}` : "";
  const mediasAte = (k) => {
    const fm = (BAL.meta.faixas_media || {})[k], g = new Map();
    if (!fm) return "";
    for (const c of ["r", "c", "o", "e"]) if (fm[c] && BAL.meta.faixas[k][c] && fm[c][1] < BAL.meta.faixas[k][c][1]) g.set(fm[c][1], [...(g.get(fm[c][1]) || []), PARTE[c]]);
    return [...g].sort((a, b) => b[0] - a[0]).map(([m, nomes]) => `${listaE(nomes)} até ${mes(m)}`).join("; ");
  };
  const notaMedias = mediasAte("d") || mediasAte("s") ? `As médias por mês param antes do total: ${[mediasAte("d") ? `na Câmara, ${mediasAte("d")}` : "", mediasAte("s") ? `no Senado, ${mediasAte("s")}` : ""].filter(Boolean).join("; ")}. Os meses seguintes estão em fechamento: entram no total e ficam fora da média.` : "";
  const lacunas = Object.entries(BAL.meta.lacunas || {}).flatMap(([k, partes]) => Object.entries(partes).map(([c, ms]) => ` ${k === "d" ? "Câmara" : "Senado"}, ${PARTE[c]}: ${listaE(ms.map(mes))} não ${ms.length === 1 ? "foi publicado" : "foram publicados"} pela fonte e ${ms.length === 1 ? "fica" : "ficam"} fora das médias.`)).join("");
  const pontos = [
    `Dados parciais: vão até o último mês que cada fonte publicou. Câmara: ${faixas("d")}. Senado: ${faixas("s")}.${f.d.e[1] < f.d.r[1] ? " A verba de gabinete da Câmara (a equipe) é publicada com atraso." : ""}${lacunas}`,
    `Base de ${BAL.meta.atualizado}, com as correções de 09 e 10/11/2026. O balanço é refeito a cada rodada; está prevista uma atualização em fev/2027, com o fim do mandato dos deputados, e os meses que as fontes publicam com atraso entram depois.`,
    ...(notaMedias ? [notaMedias] : []),
    "Valores brutos, como as fontes publicam: sem imposto de renda, previdência nem valor líquido.",
    `Compare com cuidado a média por mês: quem ficou menos tempo no cargo (um suplente, por exemplo) acumula menos no total, e a média favorece quem entrou depois dos reajustes. Cada média diz por quantos meses foi dividida; com menos de ${minimo} meses numa parte, a pessoa fica depois das demais na ordem por média e fora das medianas.`,
    "Câmara e Senado têm regras diferentes e aparecem à parte: o site não compara os totais das duas casas. No Senado, a equipe é uma estimativa e fica fora do total e da ordem; a cota não tem % do limite (o Senado não publica a tabela por estado em formato aberto).",
    `Câmara, % do limite da cota${lim ? ` (${lim})` : ""}: o que foi usado ÷ a soma dos limites do estado nos meses no cargo. ${EXPLICA_LIMITE} Quem tem menos de ${minimo} meses no cargo nesse período fica sem a %.${acima === undefined ? "" : ` ${acima} ${acima === 1 ? "deputado com" : "deputados com"} ${minimo} meses ou mais passam de 100%.`}`,
  ];
  const casa = (k, nome, plural) => { const a = BAL.casa[k], s = k === "s"; return `<li><strong>${nome}:</strong> ${a.n} ${plural} no período, ${a.x} no cargo hoje. Mediana da média por mês: recebeu ${reaisB(a.r.md)}, cota ${reaisB(a.c.md)}${a.c.pmd !== undefined ? ` (${String(a.c.pmd.toFixed(1)).replace(".", ",")}% do limite${lim ? `, ${lim}` : ""})` : ""}, outros gastos ${reaisB(a.o.md)}, equipe ${reaisB(a.e.md)}${s ? " (estimativa, fora do total)" : `, total ${reaisB(a.t.md)}`}.${s && AVISO_EQUIPE_SENADO ? ` ${AVISO_EQUIPE_SENADO}` : ""}</li>`; };
  const lide = `O ${periodo}: o que cada deputado federal e senador recebeu e o que o mandato usou (a cota parlamentar, outros gastos e a equipe do gabinete), com a média por mês e as fontes oficiais de cada parte. Tudo com dados públicos oficiais.`;
  // a frase com o número vem primeiro (a mesma do app.js, para a Câmara); as ressalvas, recolhidas, com o resumo à vista
  const dC = BAL.casa.d;
  const fe = BAL.meta.faixas.d.e[1];
  const frase = `Na mediana, um deputado federal recebeu e usou ${reaisB(dC.t.md)} por mês no mandato 2023–2026 (fev/2023 a ${mes(ultimo)}${fe < ultimo ? `; a equipe, até ${mes(fe)}` : ""}). A mediana de cada parte: ${reaisB(dC.r.md)} recebidos, ${reaisB(dC.c.md)} de cota parlamentar e ${reaisB(dC.e.md)} de equipe do gabinete. ${mediasAte("d") ? `As médias por mês param antes do total: ${mediasAte("d")}. ` : ""}Cada mediana é calculada à parte; por isso as partes não somam o total.`;
  const corpo = '<section class="bloco" id="balanco" aria-labelledby="t-balanco"><p class="rotulo">Deputados federais e senadores</p>'
    + '<h1 id="t-balanco" class="titulo-pagina">Balanço 2023–2026</h1>'
    + `<p class="lide balanco-frase">${esc(frase)}</p>`
    + `<div class="balanco-ressalvas-caixa"><p class="discreto balanco-resumo">${esc(`Dados públicos oficiais, parciais até ${mes(ultimo)} · valores brutos · Câmara e Senado não se comparam · base de ${BAL.meta.atualizado}.`)}</p>`
    + `<details class="balanco-ressalvas balanco-pontos"><summary>Ler as ${pontos.length} ressalvas</summary><ul class="lista">${pontos.map((t) => `<li>${comAto(esc(t))}</li>`).join("")}</ul></details></div>`
    + `<div class="balanco-casa"><h2 class="h3">Resumo de cada casa</h2><ul class="lista">${casa("d", "Câmara dos Deputados", "deputados")}${casa("s", "Senado Federal", "senadores")}</ul></div>`
    + `<p class="nota">${esc(lide)}</p>`
    + (BRASIL.ok ? '<p class="nota">No país: os números de cada cargo em <a href="/brasil">O Brasil em números</a>.</p>' : "")
    + '<details class="balanco-ressalvas balanco-como"><summary>As fontes</summary><ul class="lista">' + (BAL.meta.fontes || []).map((x) => `<li><a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.nome)}&nbsp;↗</a></li>`).join("") + "</ul></details>"
    + (AVISO_EQUIPE_SENADO ? `<p class="aviso">${AVISO_EQUIPE_SENADO}</p>` : "")
    + '<p class="nota">Os dados, uma linha por pessoa: <a href="/dados/balanco.csv" download>balanco.csv</a> e <a href="/dados/balanco.json" download>balanco.json</a>. Os arquivos de dados e as cópias públicas estão em <a href="/dados-abertos">dados abertos</a>.</p></section>';
  const titulo = "Balanço 2023–2026: o que cada deputado federal e senador recebeu e usou | Contas do Poder";
  const texto = `${periodo[0].toUpperCase()}${periodo.slice(1)}: o que cada deputado federal e senador recebeu, a cota parlamentar, outros gastos e a equipe do gabinete, com a média por mês e a fonte de cada número.`;
  paginas.push(["balanco", pagina("balanco", titulo, texto, corpo, { extras: ["/dados/balanco.json"], leve: true })]);
}

// ------------------------------------------------------------------ sobre e privacidade (/sobre, de site/sobre.json)
// O texto fica em site/sobre.json (o app.js lê o mesmo arquivo): aqui, a página pronta em HTML. Dentro do texto só há
// [texto](endereço), para links.
// /imprensa (site/imprensa.json): o mesmo formato, a página "Para a imprensa".
for (const [nomePagina, tituloPagina] of [["sobre", "Sobre e privacidade"], ["imprensa", "Para a imprensa"], ...(COMO_PUBLICADO ? [["como-calculamos", "Como calculamos"]] : [])]) {
  let SB = null;
  try { SB = JSON.parse(fs.readFileSync(path.join(SITE, `${nomePagina}.json`), "utf8")); } catch { /* sem a página */ }
  if (SB && (SB.blocos || []).length) {
    const comLinks = (txt) => esc(txt).replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, t, u) => (/^https?:/.test(u)
      ? `<a href="${u}" target="_blank" rel="noopener">${t}&nbsp;↗</a>` : `<a href="${u}">${t}</a>`)).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    const corpo = `<section class="bloco" id="${nomePagina}" aria-labelledby="t-${nomePagina}"><p class="rotulo">Transparência do site</p>`
      + `<h1 id="t-${nomePagina}" class="titulo-pagina">${esc(SB.titulo)}</h1><p class="lide">${esc(SB.lide)}</p>`
      + SB.blocos.map((b) => `<h2 class="h3" id="${esc(b.id)}">${esc(b.h)}</h2>` + (b.c || []).map((x) => (x.ul
        ? `<ul class="lista">${x.ul.map((li) => `<li>${comLinks(li)}</li>`).join("")}</ul>` : `<p>${comLinks(x.p)}</p>`)).join("")).join("")
      + (SB.atualizado ? `<p class="nota">Atualizado em ${esc(SB.atualizado)}.</p>` : "") + "</section>";
    paginas.push([nomePagina, pagina(nomePagina, `${tituloPagina} | Contas do Poder`, SB.lide, corpo, { carregando: false })]);
  }
}

// ------------------------------------------------------------------ grava
// cópia simples, arquivo por arquivo (o fs.cpSync do Node 22 falha em algumas pastas montadas, como as de máquinas virtuais)
function copiar(de, para) {
  fs.mkdirSync(para, { recursive: true });
  for (const e of fs.readdirSync(de, { withFileTypes: true })) {
    const a = path.join(de, e.name), b = path.join(para, e.name);
    if (e.isDirectory()) copiar(a, b);
    else if (e.isFile()) fs.writeFileSync(b, fs.readFileSync(a));
  }
}
fs.rmSync(SAIDA, { recursive: true, force: true });
copiar(SITE, SAIDA);
if (!COMO_PUBLICADO) fs.rmSync(path.join(SAIDA, "como-calculamos.json"), { force: true }); // texto ainda em revisão: não vai para o site
if (DADOS_TESTE) for (const a of fs.readdirSync(DADOS_TESTE)) if (a.endsWith(".json")) fs.copyFileSync(path.join(DADOS_TESTE, a), path.join(SAIDA, "dados", a)); // dados inventados dos testes
// dados mais leves (ver o começo do arquivo): o detalhe dos gastos vai com o nome de cada tipo, e não com o índice na
// lista de tipos do arquivo (as câmaras têm uma lista própria)
const comNomes = (dt, tipos) => Object.fromEntries(Object.entries(dt || {}).map(([k, cats]) =>
  [k, Object.fromEntries(Object.entries(cats).map(([c, xs]) => [c, xs.map(([i, v]) => [tipos[i] ?? String(i), v])]))]));
// onde o valor mostrado não é o salário inteiro da pessoa naquele cargo, o período leva a marca sc (ver comparacao.mjs)
marcarSemComparacao({ judiciario, prefeituras: PRE.p || [], folhas: lerFolhas(path.join(SITE, ".."), { judiciario, prefeituras: PRE.p || [] }) });
for (const [arq, dados] of [["judiciario.json", JUD], ["prefeituras.json", PRE]]) { // as marcas estão nos mesmos objetos per
  if ((dados.p || []).length) fs.writeFileSync(path.join(SAIDA, "dados", arq), JSON.stringify(dados));
}
let nPessoa = 0;
fs.mkdirSync(path.join(SAIDA, "dados", "indice"), { recursive: true });
fs.mkdirSync(path.join(SAIDA, "dados", "pessoa"), { recursive: true });
for (const [arq, dados] of [["dados.json", D], ["camaras.json", CAM], ["assembleias.json", ASS]]) {
  if (!dados || !dados.p || !dados.p.length) continue;
  const tipos = (dados.meta && dados.meta.tipos) || [];
  // dados.json fica com a lista de tipos (o app junta as outras a ela); nas câmaras e nas Assembleias, ela só serve ao
  // detalhe, que vai com os nomes no arquivo de cada pessoa
  const metaLeve = arq === "dados.json" ? dados.meta : Object.fromEntries(Object.entries(dados.meta || {}).filter(([k]) => k !== "tipos"));
  fs.writeFileSync(path.join(SAIDA, "dados", "indice", arq), JSON.stringify({ ...dados, meta: metaLeve, p: dados.p.map(({ t, dt, ...resto }) => {
    const ap = resto.k === "v" || resto.k === "a" || resto.k === "e" ? Object.keys(resto.per || {}).filter((k) => resto.per[k] && !resto.per[k].mc && !resto.per[k].c && tudoPorSair({ ...resto, t, k: dados === ASS ? "a" : resto.k }, k)) : [];
    return ap.length ? { ...resto, ap } : resto;
  }) }));
  for (const p of dados.p) {
    if (!p.t) continue;
    fs.writeFileSync(path.join(SAIDA, "dados", "pessoa", `${p.id}.json`), JSON.stringify({ t: p.t, dt: comNomes(p.dt, tipos), ...(p.va && p.va.length ? { va: p.va } : {}) }));
    nPessoa++;
  }
}
// governadores e vices (ver pessoasGovernadores): a lista sem o mês a mês, e o arquivo de cada um
// Judiciário: a lista sem o mês a mês (que fica em dados/judiciario.json), com o último mês de cada um (u)
if (judiciario.length) {
  fs.writeFileSync(path.join(SAIDA, "dados", "indice", "judiciario.json"), JSON.stringify({
    // sem a lista dos nomes das parcelas e sem o link de cada mês (só servem ao detalhe, no arquivo inteiro)
    meta: { ...Object.fromEntries(Object.entries(JUD.meta).filter(([k]) => k !== "tipos")),
      orgaos: Object.fromEntries(Object.entries(ORGAOS_J).map(([s, o]) => [s, { ...Object.fromEntries(Object.entries(o).filter(([k]) => k !== "fonte_mes")),
        // os meses que vêm da consulta oficial do tribunal, e não da cópia do DadosJusBr (o link do mês não é do DadosJusBr): o app.js diz isso na lista dos órgãos sem baixar o link de cada mês
        ...(Object.entries(o.fonte_mes || {}).filter(([, u]) => !/dadosjusbr/i.test(u)).length ? { meses_oficiais: Object.entries(o.fonte_mes).filter(([, u]) => !/dadosjusbr/i.test(u)).map(([m]) => Number(m)).sort((x, y) => x - y) } : {}) }])) },
    p: JUD.p.map(({ t, tc, ti, nm, dt, ...resto }) => { const u = (t || []).filter((x) => x[1]).pop(); return { ...resto, ...(u ? { u: [u[0], u[1]] } : {}) }; }),
  }));
}
if (governadores.length) {
  fs.writeFileSync(path.join(SAIDA, "dados", "indice", "governadores-pessoas.json"), JSON.stringify({
    meta: { inicio: Math.min(...governadores.map((p) => p.ini)), ultimo_mes: Math.max(...governadores.map((p) => p.um)), categorias: CATS_G },
    // quem não tem nenhum mês (como quem não aparece na folha) leva o t vazio: o app não procura o arquivo dele
    p: governadores.map(({ t, ...resto }) => (t.length ? resto : { ...resto, t })),
  }));
  for (const p of governadores) {
    if (!p.t.length) continue;
    fs.writeFileSync(path.join(SAIDA, "dados", "pessoa", `${p.id}.json`), JSON.stringify({ t: p.t, dt: {} }));
    nPessoa++;
  }
}
fs.writeFileSync(path.join(SAIDA, "dados", "manifesto.json"), JSON.stringify(MANIFESTO, null, 1));
const LD_HOME = [{ "@context": "https://schema.org", ...SITE_LD, description: "Quanto ganha e quanto custa quem te representa, por mês, com números oficiais e o link de cada fonte.", publisher: { "@type": "Organization", name: "Contas do Poder", url: `${DOMINIO}/`, email: "contato@contasdopoder.com", sameAs: ["https://github.com/jflaloux/contas-do-poder"] } }].map(jsonLd).join("\n");
// os endereços do código, do ícone e da imagem de compartilhamento saem com a versão do arquivo já copiado (versao.mjs). Só ao gravar:
// o lastmod compara o HTML sem a versão, para uma mudança no código não valer como mudança de conteúdo de todas as páginas
// as duas listas que mudam a cada rodada, num arquivo só (antes do versionar, que lê o conteúdo dele)
fs.writeFileSync(path.join(SAIDA, "avisos.js"), `window.CDP_AVISOS=${JSON.stringify({ correcoes: agrupar(REFS_CORRIGIDAS), fora: FORA_DE_DIA })};\n`);
const comVersao = versionar(SAIDA);
fs.writeFileSync(path.join(SAIDA, "index.html"), comVersao(MODELO.replace(/<\/head>/, () => `${preloads()}\n${LD_HOME}\n</head>`)));
// 404.html: o Cloudflare Pages serve este arquivo, com o código 404, para todo endereço que não existe (sem ele, qualquer
// endereço respondia 200 com a página inicial, e o Google tratava como página de verdade). É a mesma página do app (ele
// vê o endereço, mostra "Não achamos esta página" e os destaques), com noindex. Toda página do site é um arquivo gerado
// ou um redirecionamento do _redirects: nenhuma rota depende da página inicial como resposta de reserva.
fs.writeFileSync(path.join(SAIDA, "404.html"), comVersao(MODELO.replace(/<\/head>/, `<meta name="robots" content="noindex">\n${preloads()}\n</head>`)));
for (const [caminho, html] of paginas) {
  const arq = path.join(SAIDA, `${caminho}.html`);
  fs.mkdirSync(path.dirname(arq), { recursive: true });
  fs.writeFileSync(arq, comVersao(html));
}
// Mapa do site: um índice (/sitemap.xml) e três arquivos (pessoas, cidades e as outras páginas), para o Search Console mostrar a indexação de
// cada grupo. O campo lastmod vem de publicacao/lastmod.mjs: a data em que o HTML da página mudou de fato (ver o arquivo); a lista de
// correções e a atualização dos dados usam a data que a própria página mostra. Sem data conhecida, sem lastmod.
const pessoaCaminhos = new Set(pessoas.map((p) => END.p[p.id] || (p.k === "a" ? p.id : null)).filter(Boolean));
// Build de teste (GERAR_SAIDA ou GERAR_DADOS, com dados inventados) não toca no manifesto de verdade: só com GERAR_LASTMOD explícito.
const ARQ_LASTMOD = process.env.GERAR_LASTMOD ? path.resolve(process.env.GERAR_LASTMOD) : process.env.GERAR_SAIDA || process.env.GERAR_DADOS ? null : path.join(RAIZ, "publicacao", "lastmod.json");
let lmAnterior = {};
try { if (ARQ_LASTMOD) lmAnterior = JSON.parse(fs.readFileSync(ARQ_LASTMOD, "utf8")); } catch {}
const dataDados = [D.meta, CAM.meta, PRE.meta, GOV.meta, ASS.meta, JUD.meta].map((m) => m && String(m.gerado_em || "").slice(0, 10)).filter((x) => /^\d{4}-\d{2}-\d{2}$/.test(x)).sort().pop();
// no build que troca os governadores, o que mudou leva pelo menos o dia da posse (a data dos dados, se for mais nova, vale); nunca a data do build
const lm = atualizarLastmod(lmAnterior, paginas, [dataDados, diaDaTroca].filter(Boolean).sort().pop());
if (ARQ_LASTMOD) fs.writeFileSync(ARQ_LASTMOD, JSON.stringify(lm.manifesto));
const LASTMOD = {
  ...lm.datas,
  ...(COR && (COR.c || []).length ? { correcoes: (COR.c || []).map((c) => c.data).filter((d) => /^\d{4}-\d{2}-\d{2}$/.test(d)).sort().pop() } : {}),
  ...(SIT && SIT.gerado_em ? { atualizacao: String(SIT.gerado_em).slice(0, 10) } : {}),
};
// A posse (C-029a/b): a página mudou pelo menos no dia da posse dela, também quando a publicação é um commit sem dados novos. Depois, com dados mais novos, o mapa
// leva a data deles, e o dateModified da página acompanha (o resumo do lastmod.json é feito com a data da posse, que não muda)
for (const [c, dia] of PAGINAS_POSSE) {
  if (!(LASTMOD[c] > dia)) { LASTMOD[c] = dia; continue; }
  const arq = path.join(SAIDA, `${c}.html`);
  fs.writeFileSync(arq, fs.readFileSync(arq, "utf8").replace(`"dateModified":"${dia}"`, `"dateModified":"${LASTMOD[c]}"`));
}
const grupoMapa = (c) => (c.startsWith("cidade/") ? "cidades" : pessoaCaminhos.has(c) ? "pessoas" : "paginas");
const GRUPOS_MAPA = { pessoas: [], cidades: [], paginas: [""] };
for (const [c] of paginas) GRUPOS_MAPA[grupoMapa(c)].push(c);
const urlMapa = (c) => `<url><loc>${esc(`${DOMINIO}/${c}`)}</loc>${LASTMOD[c] ? `<lastmod>${LASTMOD[c]}</lastmod>` : ""}</url>`;
for (const [g, cs] of Object.entries(GRUPOS_MAPA))
  fs.writeFileSync(path.join(SAIDA, `sitemap-${g}.xml`), `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${cs.map(urlMapa).join("\n")}\n</urlset>\n`);
fs.writeFileSync(path.join(SAIDA, "sitemap.xml"), `<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${Object.keys(GRUPOS_MAPA).map((g) => `<sitemap><loc>${DOMINIO}/sitemap-${g}.xml</loc></sitemap>`).join("\n")}\n</sitemapindex>\n`);
const urls = Object.values(GRUPOS_MAPA).flat();
// endereços que mudaram (site/dados/enderecos.json, "antigos"): redirecionamento permanente para o atual
const redir = Object.entries(END.antigos || {}).filter(([, id]) => END.p[id]).map(([velho, id]) => `/${velho} /${END.p[id]} 301`);
if (redir.length) fs.writeFileSync(path.join(SAIDA, "_redirects"), `${redir.join("\n")}\n`);
console.log(`publicar/: ${paginas.length} páginas prontas (${pessoas.filter((p) => END.p[p.id] || p.k === "a").length} políticos, ${GOV.e.length} estados, ${vistos.size} cidades), sitemap com ${urls.length} endereços, ${redir.length} redirecionamentos, ${nPessoa} arquivos por pessoa`);

// ------------------------------------------------------------------ limites do Cloudflare Pages
// O Pages recusa a publicação com mais de 20.000 arquivos (plano Free; 100.000 nos pagos), mais de 2.000
// redirecionamentos no _redirects ou um arquivo de mais de 25 MiB (developers.cloudflare.com/pages/platform/limits/).
// Melhor o build falhar aqui, dizendo onde está o volume, do que o Cloudflare recusar a publicação sem explicar (o site
// no ar continua o anterior). Aviso a partir de 90% de cada limite. Em outro plano: LIMITE_ARQUIVOS=100000 nas
// variáveis do projeto no Cloudflare.
{
  const LIMITE = { arquivos: Number(process.env.LIMITE_ARQUIVOS) || 20000, redir: 2000, tamanho: 25 * 1024 * 1024 };
  const porPasta = new Map();
  let total = 0, maior = ["", 0];
  const andar = (pasta, rel) => {
    for (const e of fs.readdirSync(pasta, { withFileTypes: true })) {
      const a = path.join(pasta, e.name), r = rel ? `${rel}/${e.name}` : e.name;
      if (e.isDirectory()) { andar(a, r); continue; }
      total++;
      // a pasta de cima (cidade/, fotos/...); dentro de dados/, a de baixo (dados/pessoa/, dados/indice/...)
      const partes = r.split("/");
      const chave = partes.length === 1 ? "raiz" : partes[0] === "dados" && partes.length > 2 ? `dados/${partes[1]}/` : `${partes[0]}/`;
      porPasta.set(chave, (porPasta.get(chave) || 0) + 1);
      const tam = fs.statSync(a).size;
      if (tam > maior[1]) maior = [r, tam];
    }
  };
  andar(SAIDA, "");
  const mil = (n) => n.toLocaleString("pt-BR");
  // as pastas grandes, uma a uma; as pequenas (como /nome/ministro, de quem tem dois cargos), somadas
  const ordem = [...porPasta].sort((a, b) => b[1] - a[1]), grandes = ordem.filter(([, n]) => n >= 20), pequenas = ordem.filter(([, n]) => n < 20);
  const pastas = [...grandes.map(([p, n]) => `${p} ${mil(n)}`),
    ...(pequenas.length ? [`outras ${pequenas.length} pastas ${mil(pequenas.reduce((a, [, n]) => a + n, 0))}`] : [])].join(", ");
  console.log(`Cloudflare Pages: ${mil(total)} de ${mil(LIMITE.arquivos)} arquivos (${pastas}); ${mil(redir.length)} de ${mil(LIMITE.redir)} redirecionamentos; maior arquivo ${maior[0]} (${(maior[1] / 1048576).toFixed(1)} MB)`);
  const erros = [], avisos = [];
  const conferir = (n, lim, oQue) => {
    if (n > lim) erros.push(`${oQue}: ${mil(n)}, acima do limite de ${mil(lim)}`);
    else if (n >= lim * 0.9) avisos.push(`${oQue}: ${mil(n)}, perto do limite de ${mil(lim)}`);
  };
  conferir(total, LIMITE.arquivos, "arquivos em publicar/");
  conferir(redir.length, LIMITE.redir, "linhas no _redirects");
  conferir(maior[1], LIMITE.tamanho, `tamanho de ${maior[0]} (bytes)`);
  for (const a of avisos) console.warn(`AVISO: ${a}`);
  if (erros.length) {
    for (const e of erros) console.error(`ERRO: ${e}`);
    console.error("O Cloudflare Pages recusaria esta publicação. Veja a contagem por pasta acima.");
    process.exit(1);
  }
}
