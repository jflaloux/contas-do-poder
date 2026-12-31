/* Contas do Poder. Um projeto Contas do Brasil.
   Site estático: lê os arquivos de site/dados/ (feitos por `python3 coletar.py`) e monta a página no navegador.
   Endereços: /nome-do-politico (site/dados/enderecos.json, ou o id), /governador/sp, /cidade/sao-paulo-sp, /indice,
   /correcoes, /judiciario, /dados-abertos, /atualizacao, /balanco, /sobre e /imprensa; o período vai em ?periodo=2025 (ou ?periodo=mandato) e a seção, em #. Os endereços antigos com #
   (/#dep-220639~2025) levam para os novos. publicacao/gerar.mjs faz uma página pronta para cada endereço. */
"use strict";
(() => {
  // ================================================================== utilidades
  const $ = (sel, raiz = document) => raiz.querySelector(sel);
  const SVG = "http://www.w3.org/2000/svg";
  function h(tag, attrs, ...filhos) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") e.className = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (v === true) e.setAttribute(k, "");
      else e.setAttribute(k, v);
    }
    for (const f of filhos.flat(Infinity)) {
      if (f === null || f === undefined || f === false) continue;
      e.append(f instanceof Node ? f : document.createTextNode(String(f)));
    }
    return e;
  }
  // acrescenta filhos ignorando vazios e achatando listas
  function add(el, ...filhos) {
    for (const f of filhos.flat(Infinity)) if (f !== null && f !== undefined && f !== false) el.append(f);
    return el;
  }
  function s(tag, attrs) {
    const e = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    return e;
  }
  const fmtBRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL", maximumFractionDigits: 0 });
  const reais = (v) => fmtBRL.format(Math.round(v)).replace(/ /g, " ");
  const num = (v, casas = 0) => v.toLocaleString("pt-BR", { maximumFractionDigits: casas, minimumFractionDigits: casas });
  function compacto(v) {
    const a = Math.abs(v);
    if (a >= 1e9) return `R$ ${num(v / 1e9, 1)} bi`;
    if (a >= 1e6) return `R$ ${num(v / 1e6, 1)} mi`;
    if (a >= 1e3) return `R$ ${num(v / 1e3, a >= 1e5 ? 0 : 1)} mil`;
    return reais(v);
  }
  const sm = (v) => (v >= 10 ? num(v, 0) : num(v, 1));
  const semAcento = (t) => (t || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
  // arquivo do site (foto, dados) a partir da raiz: a página pode estar em /nome ou em /nome/cargo
  const daRaiz = (u) => (u && !/^(https?:|data:|\/)/.test(u) ? `/${u}` : u);
  const slugTxt = (t) => semAcento(t).replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  const MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
  const MESES_LONGOS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"];
  const ESTADOS = { AC: "Acre", AL: "Alagoas", AM: "Amazonas", AP: "Amapá", BA: "Bahia", CE: "Ceará", DF: "Distrito Federal", ES: "Espírito Santo", GO: "Goiás", MA: "Maranhão", MG: "Minas Gerais", MS: "Mato Grosso do Sul", MT: "Mato Grosso", PA: "Pará", PB: "Paraíba", PE: "Pernambuco", PI: "Piauí", PR: "Paraná", RJ: "Rio de Janeiro", RN: "Rio Grande do Norte", RO: "Rondônia", RR: "Roraima", RS: "Rio Grande do Sul", SC: "Santa Catarina", SE: "Sergipe", SP: "São Paulo", TO: "Tocantins" };
  const UFS = Object.keys(ESTADOS);
  const ORDEM_GANHA = ["salario", "subsidio", "folha_total", "vantagens_pessoais", "abono_permanencia", "indenizacoes", "vantagens_eventuais", "decimo_terceiro", "ferias", "jetons",
    "auxilio_moradia", "auxilios", "auxilios_folha", "ajuda_de_custo", "pagamento_unico", "outros_rendimentos", "outras"];
  const ORDEM_CUSTA = ["cota_parlamentar", "diarias", "outros_gastos_mandato", "viagens_oficiais", "verba_gabinete"];
  const ORDEM_EQUIPE = ["assessores_gabinete"];
  function iniciais(nome) {
    const p = nome.replace(/^(Dr|Dra|Delegad[oa]|Coronel|Capitão|Pastor[a]?|Sargento|Professor[a]?|Missionário|General|Cabo|Major|Tenente)\.?\s+/i, "").split(/\s+/);
    return ((p[0] || "")[0] + (p.length > 1 ? p[p.length - 1][0] : "")).toUpperCase();
  }

  // ================================================================== estado
  const S = {
    D: null, porId: new Map(), sel: null, cidade: null, gov: null, extra: null, periodo: null, outro: null, ufLista: "", origem: null, carregado: false,
    rank: { casa: null, metrica: "custo", periodo: null, uf: "", noCargo: true, completo: false },
    recolhido: {}, // blocos longos da página da pessoa: aberto (true) ou fechado, para não fechar de novo quando a seção é refeita
  };
  let observadores = [];

  // ================================================================== Google Analytics (só se o gtag estiver carregado)
  // O index.html só carrega o gtag em contasdopoder.com (com ou sem www): em localhost, nas prévias *.pages.dev e nos
  // testes ele não existe, e nenhum evento sai (nem o "velocidade", que nem começa a medir).
  const evento = (nome, params = {}) => { try { if (typeof gtag === "function") gtag("event", nome, params); } catch (e) { /* segue sem medir */ } };

  // ------------------------------------------------------------------ velocidade medida no aparelho de quem visita
  // Um evento "velocidade" por visita, enviado quando a pessoa sai da página ou troca de aba pela primeira vez, com os
  // três números que o Google usa para dizer se um site é rápido (Core Web Vitals), medidos pelo próprio navegador:
  //   lcp_ms  quando o maior bloco de texto ou imagem da primeira página apareceu (bom até 2.500 ms; ruim acima de 4.000)
  //   cls     quanto a primeira página pulou enquanto carregava (bom até 0,1; ruim acima de 0,25)
  //   inp_ms  quanto o site demorou para responder a um toque, clique ou tecla, no pior caso da visita (bom até 200 ms;
  //           ruim acima de 500)
  // e a faixa de cada um (lcp_faixa, cls_faixa, inp_faixa: "bom", "melhorar" ou "ruim"), que é o que dá para contar no
  // Google Analytics (ele mostra soma e média dos números, não o valor que 75% das visitas alcançam). pagina: o tipo da
  // primeira página (inicio, politico, governador, cidade, indice, correcoes). LCP e CLS param de contar quando a pessoa
  // vai para outra página do site; o INP vale para a visita inteira. O navegador que não mede um dos números (o Safari
  // não mede todos) só não manda aquele; página aberta em segundo plano não manda nada (os números não valeriam).
  const VEL = (() => {
    const tipos = (typeof PerformanceObserver !== "undefined" && PerformanceObserver.supportedEntryTypes) || [];
    if (!tipos.length || document.visibilityState === "hidden" || typeof gtag !== "function") return null;
    const caminho = location.pathname.replace(/^\/+|\/+$/g, "").replace(/\.html$/, "").toLowerCase();
    const v = {
      pagina: !caminho ? "inicio" : /^(cidade\/|cid-\d+$)/.test(caminho) ? "cidade" : /^governador\//.test(caminho) ? "governador"
        : caminho === "indice" || caminho === "correcoes" || caminho === "judiciario" || caminho === "atualizacao" || caminho === "balanco" || caminho === "entenda" || caminho === "fontes" || caminho === "sobre" || caminho === "imprensa" ? caminho : caminho === "como-calculamos" ? "como_calculamos" : caminho === "dados-abertos" ? "dados_abertos" : "politico",
      lcp: null, cls: 0, janela: 0, ini: 0, fim: 0, congelado: false, interacoes: new Map(), enviado: false,
    };
    const ver = (tipo, f, extra) => {
      if (!tipos.includes(tipo)) return;
      try { new PerformanceObserver((l) => l.getEntries().forEach(f)).observe({ type: tipo, buffered: true, ...extra }); } catch (e) { /* sem essa medida */ }
    };
    ver("largest-contentful-paint", (e) => { if (!v.congelado) v.lcp = e.startTime; });
    // CLS: a maior "janela" de pulos (pulos com menos de 1 s entre um e outro, até 5 s por janela), sem os que vêm logo
    // depois de um toque (esses a pessoa espera)
    ver("layout-shift", (e) => {
      if (v.congelado || e.hadRecentInput) return;
      if (v.janela && e.startTime - v.fim < 1000 && e.startTime - v.ini < 5000) v.janela += e.value;
      else { v.janela = e.value; v.ini = e.startTime; }
      v.fim = e.startTime; v.cls = Math.max(v.cls, v.janela);
    });
    // INP: a demora de cada interação (do toque até a tela mudar); vale a pior, ou quase a pior quando são 50 ou mais
    const interacao = (e) => { if (e.interactionId) v.interacoes.set(e.interactionId, Math.max(v.interacoes.get(e.interactionId) || 0, e.duration)); };
    ver("event", interacao, { durationThreshold: 40 });
    ver("first-input", interacao);
    const faixa = (x, bom, ruim) => (x <= bom ? "bom" : x <= ruim ? "melhorar" : "ruim");
    const enviar = () => {
      if (v.enviado) return;
      v.enviado = true;
      const p = { pagina: v.pagina };
      if (v.lcp !== null) Object.assign(p, { lcp_ms: Math.round(v.lcp), lcp_faixa: faixa(v.lcp, 2500, 4000) });
      if (tipos.includes("layout-shift")) Object.assign(p, { cls: Number(v.cls.toFixed(3)), cls_faixa: faixa(v.cls, 0.1, 0.25) });
      const ds = [...v.interacoes.values()].sort((a, b) => b - a);
      if (ds.length) {
        const inp = ds[Math.min(ds.length - 1, Math.floor((performance.interactionCount || ds.length) / 50))];
        Object.assign(p, { inp_ms: Math.round(inp), inp_faixa: faixa(inp, 200, 500) });
      }
      if (Object.keys(p).length > 1) evento("velocidade", p);
    };
    document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") enviar(); });
    window.addEventListener("pagehide", enviar);
    return { trocouDePagina: () => { v.congelado = true; } };
  })();
  const casaTxt = (p) => ({ d: "deputado", s: "senador", e: "governo", j: "dois cargos", v: "vereador", p: "prefeitura", a: "deputado estadual", g: "governador", t: "judiciario" })[p.k];

  // ================================================================== cidades e estados com cada político
  // dados/camaras.json: vereador por vereador (capitais); dados/prefeituras.json: prefeito, vice, secretários e
  // subprefeitos; dados/assembleias.json: deputado estadual por deputado estadual, Assembleia por Assembleia (o mesmo
  // formato das câmaras, com meta.estados no lugar de meta.cidades)
  const CAM = { cidades: {}, prefeituras: {}, estados: {}, estadosCod: {} };
  const SP = 3550308;
  const camaraDe = (cod) => CAM.cidades[String(cod)] || null;
  const prefeituraDe = (cod) => CAM.prefeituras[String(cod)] || null;
  // cidades com vereador por vereador, por ordem alfabética (São Paulo primeiro)
  const cidadesCamara = () => Object.entries(CAM.cidades).map(([cod, c]) => ({ ...c, cod: +cod }))
    .sort((a, b) => (b.cod === SP) - (a.cod === SP) || a.n.localeCompare(b.n, "pt"));
  const cidadesPrefeitura = () => Object.entries(CAM.prefeituras).map(([cod, c]) => ({ ...c, cod: +cod }))
    .sort((a, b) => (b.cod === SP) - (a.cod === SP) || a.n.localeCompare(b.n, "pt"));
  // Assembleia Legislativa pelo código IBGE do estado (35 = São Paulo) ou pela sigla; em ordem alfabética, com o código
  const assembleiaDe = (cod) => CAM.estadosCod[String(cod)] || null;
  const assembleiaUF = (uf) => CAM.estados[uf] || null;
  const estadosAssembleia = () => Object.values(CAM.estados).filter((e) => e.cod).sort((a, b) => a.n.localeCompare(b.n, "pt"));
  // Grupo de comparação: "d", "s", "e", "j" ou, para vereadores, prefeituras e deputados estaduais, o tipo mais o código
  // da cidade ou do estado ("v3550308", "a35"): vereador só se compara com vereador da mesma cidade, e deputado estadual
  // com deputado estadual da mesma Assembleia. Governadores (e quem está em exercício): "g"; vices: "gv", de todos os
  // estados.
  const grupo = (p) => (p.k === "v" || p.k === "p" || p.k === "a" ? `${p.k}${p.cid}` : p.k === "g" ? (p.tp === "vice" ? "gv" : "g") : p.k === "t" ? `t${p.org}` : p.k);
  // o grupo num período: quem foi vice e virou governador entra, em cada período, no grupo do cargo que teve nele (p.gp,
  // do publicacao/gerar.mjs); no período em que teve os dois cargos, em nenhum (fica fora das comparações)
  const grupoEm = (p, k) => (p.k === "g" ? (p.gp || {})[k] || null : grupo(p));
  const tipoG = (g) => (g ? g[0] : g);
  const cidG = (g) => (g && /^\d+$/.test(g.slice(1)) ? +g.slice(1) : null);
  const infoG = (g) => (tipoG(g) === "v" ? camaraDe(cidG(g) || SP) : tipoG(g) === "p" ? prefeituraDe(cidG(g) || SP) : tipoG(g) === "a" ? assembleiaDe(cidG(g)) : tipoG(g) === "g" ? GOVP.meta : tipoG(g) === "t" ? ((JUD.meta || {}).orgaos || {})[g.slice(1)] : null);
  const cidadeDe = (p) => (p.k === "v" ? camaraDe(p.cid) : p.k === "p" ? prefeituraDe(p.cid) : p.k === "a" ? assembleiaDe(p.cid) : null);
  // vereador e deputado estadual: os dados vêm da própria Casa (Câmara Municipal ou Assembleia), com os mesmos campos
  // (salário pela lei ou pela folha, verba do gabinete, equipe, quem esteve no cargo em cada mês)
  const legisl = (p) => p.k === "v" || p.k === "a";
  // Prefeitura e governo do estado: publicam o que cada um recebe, mas não os gastos por pessoa (só o que vai para o bolso).
  // Judiciário: o total é o que vai para o bolso; as diárias de viagem ficam à parte, fora do total (como na fonte)
  const soBolso = (p) => p.k === "p" || p.k === "g" || p.k === "t";
  // governador ou vice de estado sem a folha aberta (Amapá, Mato Grosso, Tocantins): o salário da lei pelos dias no
  // cargo, e não o que foi pago. Fica fora das comparações com quem tem a folha.
  const leiG = (p) => p.k === "g" && p.fonte === "lei";
  // o salário da lei mudou dentro do período: o "por mês" é a média dos subsídios (per[k].vs, do gerar.mjs)
  const mediaLei = (p, k) => !!((p.per || {})[k] || {}).vs;
  const rotuloValor = (p) => (leiG(p) ? "Salário do cargo por mês" : soBolso(p) ? "Recebe por mês" : "Custo por mês");
  // governador que, no período, era vice (ou teve os dois cargos): " (como vice-governadora)"
  const comoG = (p, k) => {
    if (p.k !== "g" || !p.per[k]) return "";
    const g = (p.gp || {})[k];
    if (!g) return ` (como vice e como ${nomeCargoG("gov", p.fem)})`;
    return (g === "gv") !== (p.tp === "vice") ? ` (como ${nomeCargoG(g === "gv" ? "vice" : "gov", p.fem)})` : "";
  };
  const casaDe = (p) => (p.k === "v" ? camaraDe(p.cid) : p.k === "a" ? assembleiaDe(p.cid) : null);
  const nomeCasa = (p) => (p.k === "a" ? casaUF(p.uf) : "Câmara");
  // Distrito Federal: Câmara Legislativa e deputados distritais (nos estados, Assembleia e deputados estaduais)
  function casaUF(uf) { return uf === "DF" ? "Câmara Legislativa" : "Assembleia"; }
  function depUF(uf) { return uf === "DF" ? "deputados distritais" : "deputados estaduais"; }
  const cargoCurto = (p) => (p.k === "a" ? "deputado" : "vereador");
  // "de São Paulo", mas "do Recife" e "do Rio de Janeiro"
  const COM_ARTIGO = new Set([2611606, 3304557]);
  const deCidade = (c) => (c && COM_ARTIGO.has(+c.cod) ? `do ${c.n}` : `de ${c ? c.n : ""}`);
  const deCid = (cod) => deCidade({ n: (camaraDe(cod) || prefeituraDe(cod) || {}).n || "", cod });
  // o mesmo pelo nome, para as capitais que ainda não estão nos dados das câmaras e prefeituras (Índice de Transparência)
  const COM_ARTIGO_NOME = new Set(["Recife", "Rio de Janeiro"]);
  const deNome = (n) => `${COM_ARTIGO_NOME.has(n) ? "do" : "de"} ${n}`;
  const listaE = (xs) => (xs.length <= 1 ? xs.join("") : `${xs.slice(0, -1).join(", ")} e ${xs[xs.length - 1]}`);
  // junta à lista de políticos; os tipos de gasto vêm numa lista própria, então os índices mudam. chave: onde estão as
  // Casas no meta ("cidades" ou "estados"); tipo: troca o k das pessoas (os deputados estaduais vêm com k = "e", que
  // aqui é o governo federal, e viram "a")
  function juntarMunicipal(D, CD, onde, chave = "cidades", tipo = null) {
    if (!CD || !CD.p) return;
    const desloc = D.meta.tipos.length;
    D.meta.tipos.push(...(CD.meta.tipos || []));
    Object.assign(D.meta.categorias, CD.meta.categorias || {});
    CAM[onde] = CD.meta[chave] || {};
    for (const p of CD.p) {
      if (tipo) p.k = tipo;
      for (const k of Object.keys(p.dt || {})) for (const c of Object.keys(p.dt[k])) p.dt[k][c] = p.dt[k][c].map(([i, v]) => [i + desloc, v]);
      D.p.push(p);
    }
  }

  // ================================================================== contas
  const meta = () => S.D.meta;
  const anoAtual = () => String(Math.floor(meta().ultimo_mes / 100));
  const mesAtual = () => meta().ultimo_mes % 100;
  // primeiro e último mês com dados de cada grupo (vereadores de SP: mandato desde jan/2025, dados até o último mês fechado)
  function limitesGrupo(g) {
    const c = infoG(g);
    return c ? [c.inicio, c.ultimo_mes] : [202302, g === "e" || g === "j" ? fimExecutivo() : meta().ultimo_mes];
  }
  // o governo federal (e) vai até o último mês do Portal da Transparência, que chega uns 2 meses depois dos da Câmara e do Senado. Quem teve os
  // dois cargos (j) vai até esse mês ou até o último mês com dados da própria pessoa (no Congresso), o que for mais recente
  const fimExecutivo = () => meta().ultimo_mes_executivo || meta().ultimo_mes;
  const anosGrupo = (g) => { const [ini, fim] = limitesGrupo(g); return meta().anos.filter((a) => a >= String(Math.floor(ini / 100)) && a <= String(Math.floor(fim / 100))); };
  // g = grupo ("d", "s", "e", "j", "v"); sem g, vale o de quem está escolhido na página
  function nomePeriodo(k, curto, g) {
    let q = null;
    if (g === undefined) { q = S.sel && S.porId.get(S.sel); g = q ? grupo(q) : null; }
    // governador: os meses da folha do estado dele (cada estado publica até um mês)
    let [ini, fim] = q && q.k === "g" ? [q.ini, q.um] : limitesGrupo(g);
    if (q && q.k === "j") fim = Math.max(fim, ...(q.t || []).map((x) => x[0]));
    if (k === "leg" && (tipoG(g) === "g" || tipoG(g) === "t")) return curto ? `Desde ${MESES[(ini % 100) - 1]}/${Math.floor(ini / 100)}` : `de ${MESES[(ini % 100) - 1]}/${Math.floor(ini / 100)} a ${MESES[(fim % 100) - 1]}/${Math.floor(fim / 100)}`;
    const aIni = String(Math.floor(ini / 100)), mIni = ini % 100, aFim = String(Math.floor(fim / 100)), mFim = fim % 100;
    // o governo federal (e) e quem teve os dois cargos (j) passam por dois mandatos a partir de jan/2027: o rótulo diz desde quando
    if (k === "leg") return curto ? (g === "e" || g === "j" ? `Desde ${MESES[mIni - 1]}/${aIni}` : "Mandato todo") : `de ${MESES[mIni - 1]}/${aIni} a ${MESES[mFim - 1]}/${aFim}`;
    if (k === aFim) return curto ? `${k} (até ${MESES[mFim - 1]})` : `em ${k} (até ${MESES[mFim - 1]})`;
    if (k === aIni && mIni > 1) return curto ? k : `em ${k} (desde ${MESES_LONGOS[mIni - 1]})`;
    return curto ? k : `em ${k}`;
  }
  // governador e vice: sem a pílula "desde jan/2025" quando ela repetiria o único ano (ou quando não há nenhum mês)
  const periodos = (p) => { const anos = [...new Set([...meta().anos, ...Object.keys(p.per)])].filter((a) => /^\d{4}$/.test(a) && p.per[a] && p.per[a].m > 0).sort(); return p.k === "g" && anos.length <= 1 ? anos : [...anos, "leg"]; };
  // Resumo de um período. "Custo total" = o que vai para o bolso (ganha) + os gastos do mandato (custa).
  // A equipe do gabinete (dinheiro que vai para outras pessoas) fica separada.
  // Pagamento único: a ajuda de custo de deputados e senadores é paga de uma vez (na posse, por exemplo), e não todo mês: nos dados, 1 a 3
  // salários por ano. Dividida pelos meses do período, pesaria muito mais em quem teve poucos meses (R$ 46.366 ÷ 5 meses = R$ 9.273 por
  // mês; para quem teve o ano inteiro, ÷ 12 = R$ 3.864) e faria parecer mais caro quem entrou no meio do ano. Por isso fica fora do "por mês"
  // e de toda comparação (mediana, posição, ranking, selo ▲/▼) e aparece à parte, com o valor e o mês. O mês a mês continua como a fonte
  // mostra. Quem foi ministro e parlamentar ("dois cargos"): só a parte do mandato (a ajuda de custo de ministro é outra coisa: valores
  // pequenos e mensais ou uma posse, e a fonte não separa).
  // Vereador (08/10/2026): "pagamento_unico" (camaras.json), como os retroativos de um vereador afastado (Vitória) ou a conversão de férias (Cuiabá); cada pagamento
  // traz a nota e o link em p.un: [[aaaamm, valor, texto, url, origem]], com origem "imprensa" (o link é uma notícia) ou "fonte" (a lei ou a folha).
  const UNICOS = { d: ["ajuda_de_custo"], s: ["ajuda_de_custo"], v: ["pagamento_unico"] };
  // como o pagamento único se chama na página: "ajuda de custo" (deputado e senador) ou "pagamento único" (vereador)
  const unicoNome = (p) => (p.k === "v" ? "pagamento único" : "ajuda de custo");
  function unicosDe(p, k, cats) {
    const q = p.k === "j" ? S.porId.get(((p.cg || [])[1] || {}).id) : p;
    const lista = q && UNICOS[q.k];
    if (!lista) return null;
    const fonte = q === p ? cats : (q.per[k] || {}).cats || {};
    const out = {};
    for (const c of lista) if (fonte[c]) out[c] = fonte[c];
    return Object.keys(out).length ? out : null;
  }
  const somaUnicos = (p, k, cats) => { const u = unicosDe(p, k, cats); return u ? Object.values(u).reduce((a, b) => a + b, 0) : 0; };
  // Em que mês(es) o pagamento único caiu: SÓ o que a fonte diz. dados.json traz, em cada pessoa, `aj`: {"2023": [[202302, 39293]], "leg": [...]},
  // o mês de cada pagamento da ajuda de custo como a folha registra (uma chave por ano e "leg" para o período todo). Antes o site estimava o mês
  // pelo mês a mês e errava (Lafayette de Andrada recebeu em fev/2023 e a página dizia dezembro; Luiz Carlos Hauly, em jul/2023, e aparecia
  // dezembro). Sem `aj` na pessoa, ou sem o período: não se diz o mês ("no período"), nunca se estima. Quem foi ministro e parlamentar:
  // a ajuda do mandato (a do parlamentar).
  function mesesDoUnico(p, k) {
    const q = p.k === "j" ? S.porId.get(((p.cg || [])[1] || {}).id) : p;
    const lista = q && q.aj && q.aj[k];
    if (!Array.isArray(lista)) return [];
    return [...new Set(lista.filter((x) => Array.isArray(x) && Number.isInteger(x[0])).map((x) => x[0]))].sort((a, b) => a - b);
  }
  // as notas dos pagamentos únicos de um vereador no período (p.un): o mês, o valor, o que a fonte permite dizer e o link; origem "imprensa" = o link é uma
  // notícia (diz "notícia" e o nome do veículo, como nas outras notas de imprensa); origem "fonte" = o link é a lei ou a folha
  const VEICULOS_UN = { "folhavitoria.com.br": "Folha Vitória" };
  function notasUnico(p, k) {
    const ano = k === "leg" ? null : Number(k);
    return (p.un || []).filter((x) => Array.isArray(x) && (ano === null || Math.floor(x[0] / 100) === ano)).map(([mes, valor, texto, url, origem]) => {
      let host = ""; try { host = new URL(url).hostname.replace(/^www\./, ""); } catch (e) { /* sem link válido */ }
      return { mes, valor, texto, url: /^https?:/.test(url || "") ? url : "", imprensa: origem === "imprensa", veiculo: VEICULOS_UN[host] || "" };
    });
  }
  // "paga de uma vez em fev/2023"; vários pagamentos: "paga em fev/2023 e jan/2027" (ou "em N pagamentos", se forem mais de 3); sem o mês: "no período"
  const comoUnico = (v, meses, fem = true) => {
    const ms = meses || [], pg = fem ? "paga" : "pago";
    return ms.length === 1 ? `${pg} de uma vez em ${fmtMes(ms[0])}` : ms.length > 3 ? `${pg} em ${ms.length} pagamentos` : ms.length ? `${pg} em ${listaE(ms.map(fmtMes))}` : `${pg} de uma vez no período`;
  };
  // Congresso (deputados, senadores e "tudo junto"): os meses depois de meta.media_ate ainda recebem lançamentos. Entram no total e ficam fora da média
  // (o dados diz quantos e quanto: mgf, mcf, mef e gfv, cfv, efv). Por parte (g: bolso, c: gastos, e: equipe): 1 = o período tem meses parciais;
  // 2 = todos os meses da pessoa no período são parciais, e não há média ("em fechamento", nunca R$ 0). Sem media_ate, nada muda
  const INC = "em fechamento";
  // Meses que entram na média de cada parte (g: o que vai para o bolso; c: gastos; e: equipe): os do período (mg, mc, me) menos os que a
  // Câmara e o Senado ainda lançam (mgf, mcf, mef). O valor deles (gf, cf, ef) fica no total e sai da conta.
  const naMedia = (r, x) => r[`m${x}`] - (r[`m${x}f`] || 0);
  // valor que fica no total e fora da média: o dos meses sem o dado fechado nas Câmaras e Assembleias (gf, cf, catsf) e o dos meses que o
  // Congresso ainda lança (gfv, cfv, efv, catsfv)
  const fora = (r) => ({ g: (r.gf || 0) + (r.gfv || 0), c: (r.cf || 0) + (r.cfv || 0), e: r.efv || 0 });
  const catsFora = (r) => Object.entries(r.catsfv || {}).reduce((o, [c, v]) => ({ ...o, [c]: (o[c] || 0) + v }), { ...(r.catsf || {}) });
  const casaMedia = (p) => (p.k === "d" || p.k === "s" ? p.k : p.k === "j" && p.cg ? (S.porId.get(p.cg[1].id) || {}).k : null);
  const mediaAte = (p) => (((S.D.meta || {}).media_ate || {})[casaMedia(p)]) || null;
  function parciais(p, k) {
    const r = p.per[k], out = {};
    if (!mediaAte(p) || !r) return out;
    for (const x of ["g", "c", "e"]) if (r[`m${x}f`]) out[x] = naMedia(r, x) > 0 ? 1 : 2; // 2: nenhum mês fechado nesta parte
    return out;
  }
  // senador sem mês fechado no bolso porque o único pagamento do período é o de dezembro (a parcela do 13º): o mês, ou 0
  const soDezembro = (p, k) => {
    if (casaBase(p) !== "s") return 0;
    const ms = (p.t || []).filter((t) => (k === "leg" || String(Math.floor(t[0] / 100)) === k) && t[1]).map((t) => t[0]);
    return ms.length && ms.every((m) => m % 100 === 12) ? ms[ms.length - 1] : 0;
  };
  const fraseSoDezembro = (p, k) => `Sem média do que vai para o bolso ${k === "leg" ? "no mandato" : `em ${k}`}: o único pagamento é o de dezembro de ${Math.floor(soDezembro(p, k) / 100)}, a parcela do 13º, que ainda está em fechamento.`;
  const mediaAteTxt = (p, r, x) => (r.inc[x] === 1 ? `média até ${fmtMes(mediaAte(p)[x])}` : "");
  const bolsoTxt = (r) => (r.inc.g === 2 ? INC : reais(r.gm));
  const custoTxt = (r) => (r.inc.g === 2 ? INC : reais(r.tm));
  const equipeTxt = (r) => (r.inc.e === 2 ? INC : reais(r.em));
  const porMesTxt = (v) => (v === INC ? v : `${v} por mês`);
  const entreParenteses = (t) => (t ? ` (${t})` : "");
  function resumo(p, k) {
    const r = p && p.per[k];
    const aParte = p && p.k === "t"; // Judiciário: as diárias ficam fora do total
    if (!r || !r.m) return null;
    const unicos = unicosDe(p, k, r.cats), unico = unicos ? Object.values(unicos).reduce((a, b) => a + b, 0) : 0;
    const { g: gf, c: cf, e: ef } = fora(r); // meses fora da média: ficam no total do período e saem da conta
    const dg = naMedia(r, "g"), dc = naMedia(r, "c"), de = naMedia(r, "e");
    const gm = dg ? (r.g - gf - unico) / dg : 0, cm = dc ? (r.c - cf) / dc : 0, em = de ? (r.e - ef) / de : 0;
    const pm = r.pm - (r.pmf || 0), mp = r.mp - (r.mpf || 0), ep = (r.ep ?? r.e) - (r.epf || 0); // a equipe nos meses da média
    let catsMes = r.cats; // as categorias que entram no "por mês" (sem o pagamento único)
    if (unicos) { catsMes = { ...r.cats }; for (const [c, v] of Object.entries(unicos)) { catsMes[c] -= v; if (Math.abs(catsMes[c]) < 0.5) delete catsMes[c]; } }
    return {
      m: r.m, mg: r.mg, mc: r.mc, me: r.me, mgf: r.mgf, mcf: r.mcf, mef: r.mef, g: r.g, c: r.c, e: r.e, cats: r.cats, catsMes, unico, unicos, gf, cf, catsf: catsFora(r),
      gm, cm, em, tm: aParte ? gm : gm + cm, inc: parciais(p, k),
      // null: há o custo da equipe e falta a contagem (não são zero pessoas). 0: zero de verdade, sem custo
      pessoas: pm ? pm / mp : r.e > 0 ? null : 0, pessoasHoje: r.pu, porPessoa: pm ? ep / pm : r.e > 0 ? null : 0,
    };
  }
  // Câmara do Rio: período sem salário achado na folha (a pessoa ficou só alguns dias no cargo). Não sabemos se foi zero: nunca R$ 0
  const folhaRio = (p) => p.k === "v" && String(p.cid) === "3304557";
  const semContracheque = (p, k) => { const r = folhaRio(p) && (p.per || {})[k]; return !!r && !!r.m && !r.mg && !r.g; };
  // meses do período sem salário na série (não é r.m - r.mg: o mês que só espera um pagamento sai da média e tem contracheque)
  const mesesDaSerie = (p, k, com) => (p.t || []).filter((t) => (k === "leg" || String(Math.floor(t[0] / 100)) === k) && !!t[1] === com).map((t) => t[0]);
  const fraseSemContracheque = (p, k) => { const n = mesesDaSerie(p, k, false).length, um = n === 1;
    return n ? `Em ${n} ${um ? "mês" : "meses"}, ${/^Vereadora/.test(p.g) ? "ela" : "ele"} ficou só parte do mês no cargo, e não achamos o contracheque: ${um ? "esse mês fica" : "esses meses ficam"} fora do total e da média.` : null; };
  // nenhum mês na média, mas houve pagamento: todos esperam uma parte que a folha ainda não traz (também não é R$ 0)
  const bolsoAEspera = (p, k) => { const r = (p.per || {})[k], c = (r && r.cats) || {}; return !!r && !!r.m && !r.mg && r.g - (c.ajuda_de_custo || 0) - (c.pagamento_unico || 0) > 0.5; };
  const semBolso = (p, k) => semContracheque(p, k) || bolsoAEspera(p, k);
  const fraseSemBolso = (p, k) => { if (semContracheque(p, k)) return "Não achamos o contracheque deste período.";
    const ate = (casaDe(p) || {}).ganha_ate || 0; // só os meses depois do último pagamento completo
    const ms = mesesDaSerie(p, k, true).filter((m) => m > ate).map((m) => `${MESES[(m % 100) - 1]}/${Math.floor(m / 100)}`);
    return `A folha ${ms.length ? `de ${listaE(ms)}` : "deste período"} ainda está sem ${(casaDe(p) || {}).ganha_falta || "parte dos pagamentos"}: por isso não há a média por mês.`; };
  function porMes(r, cat) {
    const div = divisorCat(r, cat);
    return div ? ((r.cats[cat] || 0) - (catsFora(r)[cat] || 0)) / div : 0;
  }
  // parte (%) de quem trabalha no Brasil que ganha menos que x salários mínimos por mês (PNAD Contínua do IBGE, em
  // meta().renda.grade: pares [x, %]). Interpola em linha reta entre os pontos, o que dá um valor um pouco menor que o real
  // (a curva é côncava); arredonda para baixo e para em 99,9%, porque a pesquisa capta mal as rendas mais altas.
  function acimaDeQuemTrabalha(x) {
    const R = meta().renda, g = R && R.grade;
    if (!g || !(x > 0)) return null;
    let v = g[g.length - 1][1];
    if (x <= g[0][0]) v = (g[0][1] * x) / g[0][0];
    else for (let i = 1; i < g.length; i++) if (x <= g[i][0]) { const [x0, y0] = g[i - 1], [x1, y1] = g[i]; v = y0 + ((y1 - y0) * (x - x0)) / (x1 - x0); break; }
    return Math.min(99.9, Math.floor(v * 10) / 10);
  }
  const pctPop = (v) => `${num(v, v >= 99 || v % 1 ? 1 : 0)}%`;
  const TXT_POP = "dos brasileiros que trabalham";
  const frasePop = (xsm, antes) => { const v = acimaDeQuemTrabalha(xsm); return v === null ? "" : `${antes}${pctPop(v)} ${TXT_POP}`; };
  function estatisticaPop(xsm, depois) {
    const v = acimaDeQuemTrabalha(xsm);
    if (v === null) return null;
    // "(como?)" abre a explicação no lugar (a lista completa do que cada termo quer dizer está em /entenda)
    const como = h("span", { class: "como-renda", hidden: true }, "Compara o valor mensal bruto com o rendimento habitual de todos os trabalhos de quem trabalha e tem renda, pela PNAD Contínua do IBGE (os quatro trimestres mais recentes), em salários mínimos do ano. Como a pesquisa capta mal as rendas altas, o percentual real deve ser um pouco menor; arredondamos sempre para baixo. ", h("a", { href: "/entenda#entenda-renda" }, "Mais sobre a conta"), ".");
    const botao = h("button", { type: "button", class: "link-botao pequeno", "aria-expanded": "false", onclick: () => { como.hidden = !como.hidden; botao.setAttribute("aria-expanded", String(!como.hidden)); if (!como.hidden) evento("como_renda"); } }, "(como?)");
    return estatistica("Ganha mais que", pctPop(v), h("span", null, `${TXT_POP}${depois ? `, ${depois}` : ""} `, botao, " ", como));
  }
  // A única porta da frase "Ganha mais que X%": cartão, imagem, texto de compartilhar e o que mais a mostrar passam por aqui (28/12/2026).
  // {p, k}: a pessoa num período, menos onde o valor mostrado não é o salário inteiro dela naquele cargo (marca sc do publicacao/comparacao.mjs);
  // {e}: o cargo de governador de um estado, menos onde quem o ocupa recebe outra coisa; {cargo: true}: o valor de um cargo (a cidade, a Assembleia)
  const podeComparar = ({ p, k, e, cargo }) => (cargo ? true : e ? !(e.recebe || otVigente(e)) : !(((p.per || {})[k] || {}).sc));
  // em salários mínimos de cada ano (o salário mínimo muda todo ano)
  function emSalariosMinimos(p, k, campo) {
    const anos = k === "leg" ? [...new Set([...meta().anos, ...Object.keys(p.per)])].filter((a) => /^\d{4}$/.test(a)).sort() : [k];
    if (semBolso(p, k) && campo !== "c") return null;
    const inc = parciais(p, k); // tudo ainda em lançamento: não há média, e nunca "0 salários"
    if (inc[campo === "t" ? "g" : campo] === 2) return null;
    // ano sem salário mínimo conhecido (o de 2027 antes de sair): devolve null, e a página mostra só o valor em reais (nunca "0 salários mínimos")
    if (anos.some((a) => p.per[a] && p.per[a].m > 0 && !meta().salario_minimo[a])) return null;
    const um = (chave, meses) => {
      let soma = 0, n = 0;
      for (const a of anos) { const r = p.per[a]; if (!r || !r[meses]) continue; soma += (r[chave] - fora(r)[chave] - (chave === "g" ? somaUnicos(p, a, r.cats) : 0)) / meta().salario_minimo[a]; n += naMedia(r, chave); }
      return n ? soma / n : 0;
    };
    if (campo === "g") return um("g", "mg");
    if (campo === "c") return um("c", "mc");
    if (campo === "e") return um("e", "me");
    return um("g", "mg") + um("c", "mc"); // custo dele
  }
  function periodoPadrao(p) {
    if (p.per["2025"] && p.per["2025"].m >= 1) return "2025";
    const anos = periodos(p).filter((k) => k !== "leg");
    return anos.length ? anos[anos.length - 1] : "leg";
  }
  const nomeCat = (k) => (meta().categorias[k] || { nome: k }).nome;
  // "Auxílios (inclui auxílio-moradia)" é do Congresso; na Câmara de vereadores são outros auxílios (auxílio-saúde em Cuiabá, auxílio-alimentação em outras)
  const nomeCatP = (c, p) => (legisl(p) && c === "auxilios" ? "Auxílios" : nomeCat(c));
  // O 13º e as férias são pagos de uma vez ou em parcelas, num ou noutro mês. Na lista "item por item, por mês" todo valor é a
  // média por mês do período: o total do período ÷ os meses do período com pagamento (r.mg; num ano inteiro, ÷ 12). Por isso
  // essas duas linhas dizem "média por mês" e, embaixo, a conta e quando o órgão paga.
  const MEDIA_PAGA = new Set(["decimo_terceiro", "ferias"]);
  const nomeMedia = (c) => (c === "decimo_terceiro" ? `${nomeCat(c)} (média por mês)` : nomeCat(c).replace(/ \((.*)\)$/, " (média por mês; $1)"));
  function explicaMedia(p, r, c, k) {
    const nome = c === "ferias" ? "férias" : "13º";
    const quando = c === "ferias" ? "As férias (o terço constitucional e a indenização) entram no mês em que são pagas."
      : p.k === "d" ? "A Câmara paga o 13º em duas parcelas, em junho e dezembro."
      : p.k === "s" ? "Nos dados do Senado, o 13º aparece em junho e no fim do ano."
      : p.k === "e" || p.k === "j" ? "Nos dados do governo federal, o 13º aparece em junho e no fim do ano."
      : "O 13º é pago de uma vez ou em parcelas, nos meses que o órgão define (são os meses mais altos do mês a mês).";
    return `${reais((r.cats[c] || 0) - (catsFora(r)[c] || 0))} de ${nome} pagos ${nomePeriodo(k, false)}, divididos pelos ${naMedia(r, "g")} meses com pagamento do período${parciais(p, k).g ? ", sem os que estão em fechamento" : ""}${/^\d{4}$/.test(k) ? (naMedia(r, "g") === 12 ? ` (o ${nome} do ano ÷ 12)` : " (o período não tem 12 meses)") : ""}. ${quando} Aqui ele aparece dividido pelos meses do período, para somar com o resto do mês.`;
  }
  const plural = (g) => {
    const t = tipoG(g), c = infoG(g);
    if (t === "v") return `vereadores ${deCid(cidG(g) || SP)}`;
    if (t === "p") return `integrantes da Prefeitura ${deCid(cidG(g) || SP)}`;
    if (t === "a") return c ? `${depUF(c.uf)} ${deUF(c.uf)}` : "deputados estaduais";
    if (t === "g") return g === "gv" ? "vice-governadores" : "governadores";
    if (t === "t") return g === "tCNJ" ? "conselheiros do CNJ" : g === "tPGR" ? "procuradores-gerais" : `ministros do ${g.slice(1)}`;
    return { d: "deputados", s: "senadores", e: "ministros" }[g];
  };
  // governo federal: "cargo" em vez de "mandato", viagens em vez de cota
  const gastosNome = (p) => ({ e: "Gastos do cargo", j: "Gastos dos cargos", p: "Gastos do cargo", g: "Gastos do cargo", t: "Diárias" })[p.k] || "Gastos do mandato";
  const gastosDetalhe = (p) => ({ e: "viagens oficiais", j: "cota, viagens e outros", v: "verba do gabinete", a: "verba do gabinete", p: "não publicados por pessoa", g: "não publicados por pessoa", t: "diárias de viagens oficiais" })[p.k] || "cota parlamentar e outros";
  const fonteDados = (p) => (legisl(p) ? `da ${(cidadeDe(p) || {}).casa || (p.k === "a" ? "Assembleia Legislativa" : "Câmara Municipal")}` : p.k === "p" ? `da Prefeitura ${deCid(p.cid)}`
    : p.k === "g" ? (p.fonte === "lei" ? `do Governo ${deUF(p.uf)}` : `da folha de pagamento ${deUF(p.uf)}`)
    : p.k === "t" ? fonteJ(p)
    : { e: "do Portal da Transparência", j: "do Congresso e do Portal da Transparência" }[p.k] || "da Câmara e do Senado");
  // Prefeitura: nome curto do cargo ("Educação", "Subprefeitura Lapa", "Prefeito")
  const pastaCurtaP = (q) => ({ pr: q.g.startsWith("Prefeita") ? "Prefeita" : "Prefeito", vp: q.g.startsWith("Vice-prefeita") ? "Vice-prefeita" : "Vice-prefeito" })[q.tp]
    || (q.tp === "sb" ? `Subprefeitura ${q.pa}` : /^Secretaria \(/.test(q.pa || "") ? (q.pa || "").replace(/^Secretaria \((.*)\)$/, "$1")
      : `${q.lot ? "lotação: " : ""}${(q.pa || "").replace(/^Secretaria (Municipal |Especial |Mun )?(d[aoe]s? |de )?/, "")}`);
  // "tudo junto" (dois cargos): a casa do cargo no Congresso, para os avisos de deputado/senador
  const casaBase = (p) => (p.k === "j" ? (S.porId.get(p.cg[1].id) || {}).k : p.k);
  // A equipe estimada dos senadores está em revisão: o aviso vai junto do valor, e a equipe sai da imagem e do texto de compartilhar. Com a correção,
  // apagar esta constante e a do gerar.mjs, e o que as usa
  const AVISO_EQUIPE_SENADO = "Estamos revendo a estimativa da equipe dos senadores: em muitos casos, o valor está errado. A correção sai em janeiro.";
  const equipeEmRevisao = (p) => !!AVISO_EQUIPE_SENADO && casaBase(p) === "s";
  const avisoEquipe = (p) => (equipeEmRevisao(p) ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null);
  const fmtMes = (m) => (m ? `${MESES[(m % 100) - 1]}/${Math.floor(m / 100)}` : "");
  // Limite mensal da verba do gabinete (camaras.json, meta.cidades[cod]): `verba_mes` = {ano: valor em vigor no último mês do ano}; `verba_vigencia` =
  // [[desde AAAAMM, valor], ...], só quando há mais de uma vigência. Só quando o limite muda no meio de um ano (uma vigência que não começa em janeiro) o
  // texto diz cada valor com o período; sem o campo, ou com mudança só na virada do ano, vale o texto por ano de sempre (verba_mes).
  const vigenciasVerba = (c, ano) => {
    const v = (Array.isArray(c && c.verba_vigencia) ? c.verba_vigencia : []).filter((x) => Array.isArray(x) && x[0] > 190000 && x[0] % 100 >= 1 && x[0] % 100 <= 12 && Number.isFinite(x[1])).sort((a, b) => a[0] - b[0]);
    return v.length > 1 && v.slice(1).some(([de]) => de % 100 !== 1 && (!ano || Math.floor(de / 100) === ano)) ? v : null; // com `ano`, só se a mudança no meio do ano foi nesse ano
  };
  // "R$ 100,00 por mês de jan a ago/2025 e R$ 120,00 desde set/2025"; com `ano`, só as vigências que tocam esse ano
  const textoVigenciasVerba = (v, { ano, porMes } = {}) => {
    const mesAntes = (m) => (m % 100 === 1 ? m - 89 : m - 1);
    const seg = v.map(([de, val], i) => ({ de, val, fim: v[i + 1] ? mesAntes(v[i + 1][0]) : null }))
      .filter((x) => !ano || (x.de <= ano * 100 + 12 && (x.fim === null || x.fim >= ano * 100 + 1)));
    const partes = seg.map((x, i) => `${reais(x.val)}${porMes && i === 0 ? " por mês" : ""} ${x.fim === null ? `desde ${fmtMes(x.de)}`
      : x.fim === x.de ? `em ${fmtMes(x.de)}` : Math.floor(x.de / 100) === Math.floor(x.fim / 100) ? `de ${MESES[(x.de % 100) - 1]} a ${fmtMes(x.fim)}` : `de ${fmtMes(x.de)} a ${fmtMes(x.fim)}`}`);
    return partes.length > 1 ? `${partes.slice(0, -1).join(", ")} e ${partes[partes.length - 1]}` : partes[0] || "";
  };
  const cargoNoMes = (p, aaaamm) => { const f = (p.tr || []).find(([a, b]) => aaaamm >= a && aaaamm <= b); return f ? f[2] : null; };
  const nomeRel = (id) => { const q = S.porId.get(id); return !q ? "" : q.k === "g" ? `${nomeCargoG(q.tp, q.fem)} ${deUF(q.uf)}` : q.g.toLowerCase(); };
  function mediana(xs) {
    const a = xs.filter((x) => x !== null && !isNaN(x)).sort((x, y) => x - y);
    if (!a.length) return null;
    const m = Math.floor(a.length / 2);
    return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
  }
  const cacheMed = new Map();
  function colegas(casa, k) {
    if (casa === "j") return { lista: [], n: 0, gm: null, cm: null, tm: null, em: null, pessoas: null, porPessoa: null, cat: {} };
    const chave = casa + k;
    if (cacheMed.has(chave)) return cacheMed.get(chave);
    const lista = S.D.p.filter((p) => grupoEm(p, k) === casa && (casa !== "e" || p.tp === "mi") && !p.ced && !leiG(p) && !semExercicio(p, k)).map((p) => ({ p, r: resumo(p, k) })).filter((x) => x.r && x.r.m >= 3);
    const rs = lista.map((x) => x.r);
    // quem está à espera da verba (aEspera) fica fora das medianas de gastos e de custo
    const comGastos = lista.filter((x) => !semCustoNoRanking(x.p, k) && x.r.inc.c !== 2 && x.r.inc.g !== 2).map((x) => x.r);
    const comEquipe = rs.filter((r) => r.me > 0);
    const out = {
      g: casa, lista, n: rs.length, gm: mediana(rs.filter((r) => r.inc.g !== 2).map((r) => r.gm)), cm: mediana(comGastos.map((r) => r.cm)), tm: mediana(comGastos.map((r) => r.tm)),
      em: mediana(comEquipe.map((r) => r.em)), pessoas: mediana(comEquipe.filter((r) => r.pessoas).map((r) => r.pessoas)),
      porPessoa: mediana(comEquipe.filter((r) => r.porPessoa).map((r) => r.porPessoa)), cat: {},
    };
    for (const c of [...ORDEM_GANHA, ...ORDEM_CUSTA, ...ORDEM_EQUIPE]) out.cat[c] = mediana((ORDEM_CUSTA.includes(c) ? comGastos : ORDEM_GANHA.includes(c) ? rs.filter((r) => r.inc.g !== 2) : rs.filter((r) => r.inc.e !== 2)).map((r) => porMes(r, c)));
    cacheMed.set(chave, out);
    return out;
  }
  // "Custa menos que 57% dos deputados" ou "Custa mais que 57%"; no topo e no fim, "o maior" / "o menor". Sem cor de
  // bom/ruim: a frase e a régua mostram onde a pessoa fica, e quem lê tira as conclusões
  const acimaDaMediana = (pos) => pos.pctMais < 50;
  // metade ou mais dos colegas com exatamente o mesmo valor (por exemplo, quando só entra o subsídio, igual para todos):
  // "mais que X%" enganaria, porque o lugar no ranking vira sorteio entre os empatados
  const empatado = (pos) => pos.n > 2 && pos.iguais >= (pos.n - 1) / 2;
  // quem só tem o que vai para o bolso (Prefeitura, governador, Judiciário) ou cuja Câmara não tem a verba na fonte que lemos: "recebe", não "custa"
  const recebeSo = (p, k) => { const r = k && resumo(p, k); return soBolso(p) || verbaNaoLida(p) || (!!r && soRecebe(p, k, r)); };
  // no mandato, a verba de parte dos anos fora (Câmara que parou de responder, por exemplo): até quando vai a média que aparece
  const verbaAteAno = (p, k) => {
    const c = k === "leg" && p.k === "v" ? casaDe(p) : null, r = (p.per || {}).leg, fora = ((c || {}).verba_fora || []).map(Number);
    if (!fora.length || !r || !r.c || r.mc >= r.mg) return "";
    const anos = Object.keys(p.per).filter((a) => /^\d{4}$/.test(a) && (p.per[a] || {}).c && +a < Math.min(...fora)).map(Number);
    return anos.length ? `A média da verba vai até dezembro de ${Math.max(...anos)}.` : "";
  };
  const fraseposicao = (p, k, pos) => {
    const g = plural(pos.g || grupo(p)), verbo = recebeSo(p, k) ? "Recebe" : "Custa";
    if (empatado(pos)) return `${verbo} o mesmo que ${pos.iguais} dos outros ${pos.n - 1} ${g}`;
    if (pos.pos === 1) return recebeSo(p, k) ? `É quem mais recebe entre os ${g}` : `É o maior custo entre os ${g}`;
    if (pos.pos === pos.n) return recebeSo(p, k) ? `É quem menos recebe entre os ${g}` : `É o menor custo entre os ${g}`;
    return acimaDaMediana(pos) ? `${verbo} mais que ${pos.pct}% dos ${g}` : `${verbo} menos que ${pos.pctMais}% dos ${g}`;
  };
  // a posição em uma faixa, sem caixa: "212º de 554 · custa mais que 61% dos deputados em 2025" e, embaixo, a régua dos quatro quartos com o
  // lugar da pessoa, do que menos custa ao que mais custa. A faixa ("entre os 25% que mais custam") fica só na régua (e no nome dela, para o
  // leitor de tela): na frase, repetiria o que o desenho já mostra
  function faixaPosicao(p, k, pos) {
    const igual = empatado(pos);
    // no empate, a marca fica no meio do grupo dos empatados
    const lugar = pos.n > 1 ? (1 - (pos.pos - 1 + (igual ? pos.iguais / 2 : 0)) / (pos.n - 1)) * 100 : 50;
    const quarto = Math.min(3, Math.floor(lugar / 25));
    const verbo = recebeSo(p, k) ? ["menos recebem", "mais recebem"] : ["menos custam", "mais custam"];
    const faixa = [`entre os 25% que ${verbo[0]}`, "abaixo da mediana", "acima da mediana", `entre os 25% que ${verbo[1]}`][quarto];
    const frase = fraseposicao(p, k, pos), minus = frase.charAt(0).toLowerCase() + frase.slice(1);
    // a posição de cima conta todos que tiveram mandato no período; o ranking, mais abaixo, pode ter só quem está no cargo hoje:
    // quando o grupo tem gente que já saiu, a frase diz a base (senão, "421º de 572" e "376º de 480" na mesma página parecem erro)
    const comSaidos = !igual && S.D.p.some((q) => !q.x && !q.ced && grupo(q) === (pos.g || grupo(p)));
    return h("div", { class: "posicao-faixa" },
      h("p", { class: "posicao-faixa__frase" }, igual ? `${frase} ${nomePeriodo(k, false)}.` : [h("strong", null, `${pos.pos}º de ${pos.n}`), ` · ${minus} ${nomePeriodo(k, false)}`, comSaidos ? h("small", { class: "posicao-faixa__base" }, " (conta também quem já saiu do cargo)") : null]),
      h("div", { class: "regua", role: "img", "aria-label": `Posição entre os ${plural(pos.g || grupo(p))}: ${faixa}` },
        h("div", { class: "regua__trilho" }, [0, 1, 2, 3].map((i) => h("span", { class: `regua__quarto${i === quarto ? " regua__quarto--eu" : ""}` })),
          h("span", { class: "regua__marca", style: `left:${lugar.toFixed(1)}%` })),
        h("div", { class: "regua__legenda" }, h("span", null, `← ${verbo[0]}`), h("span", null, "mediana"), h("span", null, `${verbo[1]} →`))));
  }
  // grupo pequeno (menos de 5 com dados, como a Prefeitura do Rio, com só o prefeito e o vice): sem mediana nem
  // posição, porque "1º de 2: entre os 25% que mais recebem" não diz nada
  const POUCOS = 5;
  // CNJ e TSE: quem vem de um tribunal recebe lá o salário e, aqui, só a diferença ou a gratificação; os outros recebem
  // o subsídio inteiro. Comparar uns com os outros enganaria: ficam sem mediana e sem posição
  const SEM_COMPARACAO = new Set(["tCNJ", "tTSE"]);
  function colegasDe(p, k) {
    const g = grupoEm(p, k);
    const C = p.ced || !g || leiG(p) || SEM_COMPARACAO.has(g) ? null : colegas(g, k);
    return C && C.n >= POUCOS ? C : { cat: {}, tm: null, n: C ? C.n : 0 };
  }
  function posicao(p, k) {
    const g = grupoEm(p, k);
    if (!g || SEM_COMPARACAO.has(g)) return null;
    const C = colegas(g, k);
    const L = C.lista.filter((x) => !semCustoNoRanking(x.p, k) && !semMedia(x.p, k)), n = L.length;
    const eu = L.find((x) => x.p.id === p.id);
    if (!eu || n < POUCOS) return null;
    const acima = L.filter((x) => x.r.tm > eu.r.tm).length;
    const abaixo = L.filter((x) => x.r.tm < eu.r.tm).length;
    // arredonda para baixo: o 3º de 555 "custa mais que 99%", nunca "mais que 100%"
    const iguais = Math.max(0, n - 1 - acima - abaixo);
    return { g, pos: acima + 1, n, pct: Math.floor((abaixo / Math.max(1, n - 1)) * 100), pctMais: Math.floor((acima / Math.max(1, n - 1)) * 100), iguais };
  }

  // ================================================================== peças
  function avatar(p, tam) {
    const d = h("span", { class: "avatar" + (tam ? ` avatar--${tam}` : ""), "aria-hidden": "true" }, iniciais(p.n));
    if (p.f) {
      const img = h("img", { src: daRaiz(p.f), alt: "", loading: "lazy", referrerpolicy: "no-referrer" });
      img.addEventListener("error", () => img.remove());
      d.append(img);
    }
    return d;
  }
  const partidoUF = (p) => (p.k === "e" ? (p.pt ? `${p.pt} · governo federal` : "Governo federal")
    : p.k === "v" ? `${p.pt || "sem partido"} · ${(cidadeDe(p) || {}).n || "vereador"}` : p.k === "p" ? p.pt || `Prefeitura ${deCid(p.cid)}`
      : p.k === "a" || p.k === "g" ? (p.pt ? `${p.pt}-${p.uf}` : p.uf) : p.k === "t" ? (orgaoJ(p).n || p.org) : `${p.pt || "sem partido"}-${p.uf}`);
  const etiquetaCargo = (p) => (p.x ? h("span", { class: "etiqueta" }, "No cargo") : h("span", { class: "etiqueta etiqueta--fora" }, "Fora do cargo hoje"));
  // lista de pessoas em linhas (nome em cima, cargo embaixo), em colunas no computador: não quebra como as pílulas
  const pessoaLinha = (q, sub, href, aoClicar) => h("a", { class: "pessoa-linha", href, onclick: aoClicar },
    avatar(q, "p"), h("span", { class: "pessoa-linha__texto" }, h("span", { class: "pessoa-linha__nome" }, q.n), sub ? h("small", null, sub) : null));
  const listaPessoas = (itens) => h("div", { class: "pessoas-lista" }, itens);
  // lista longa que começa fechada ("Ver os 38 ministros"); abrir é medido como abrir_lista
  const listaFechada = (titulo, nome, conteudo) => h("details", { class: "pessoas-mais", ontoggle: (e) => { if (e.target.open) evento("abrir_lista", { lista: nome }); } },
    h("summary", null, titulo), conteudo);
  function pilulas(opcoes, atual, aoEscolher, rotulo, classe) {
    return h("div", { class: classe || "pilulas", role: "group", "aria-label": rotulo },
      opcoes.map(([v, t]) => h("button", { type: "button", class: "pilula", "aria-pressed": String(v === atual), onclick: () => aoEscolher(v) }, t)));
  }
  // diferença para a mediana dos colegas: seta e tom neutro (a cor não diz se é bom ou ruim)
  function seloComp(v, med, texto) {
    if (!med || !v) return null;
    const dif = (v - med) / med;
    const pct = Math.round(dif * 100);
    const cls = pct > 2 ? "acima" : pct < -2 ? "abaixo" : "igual";
    const txt = cls === "acima" ? `▲ ${pct}%` : cls === "abaixo" ? `▼ ${-pct}%` : `${pct > 0 ? "+" : pct < 0 ? "−" : ""}${Math.abs(pct)}%`;
    const fala = cls === "acima" ? `${pct}% acima da` : cls === "abaixo" ? `${-pct}% abaixo da` : "praticamente igual à";
    return h("span", { class: "item__detalhe" }, h("span", { class: `selo-comp selo-comp--${cls}`, "aria-hidden": "true" }, txt),
      h("span", { "aria-hidden": "true" }, `${texto} ${reais(med)}`),
      h("span", { class: "visualmente-oculto" }, `${fala} ${texto.replace(/^vs\.\s*/, "")}, ${reais(med)}`));
  }
  // Rosa ("aviso") só para dado que falta ou que a fonte não publica; explicação e fato vão na caixa neutra ("caixa-nota").
  // Os textos das câmaras vêm dos dados: é aviso quando dizem que algo não aparece ou não entra.
  const avisoOuNota = (texto) => (/não (aparece|aparecem|entra|entram|abre|é publicad|são publicad)/i.test(texto || "") ? "aviso" : "caixa-nota");
  // tabela larga que rola para o lado: alcançável pelo teclado, com nome para o leitor de tela
  const rolagem = (rotulo, ...filhos) => h("div", { class: "rolagem", tabindex: "0", role: "region", "aria-label": rotulo }, ...filhos);
  function barra(rotulo, valorTexto, fracao, classe) {
    return h("div", { class: "barra" },
      h("div", { class: "barra__topo" }, h("span", null, rotulo), h("span", { class: "num" }, valorTexto)),
      h("div", { class: "barra__trilho" }, h("span", { class: `barra__fill ${classe || ""}`, style: `width:${Math.max(0.5, Math.min(100, fracao * 100))}%` })));
  }
  function estatistica(rotulo, valor, comp) {
    return h("div", { class: "estatistica" }, h("span", { class: "rotulo" }, rotulo), h("span", { class: "estatistica__valor" }, valor), comp ? h("span", { class: "estatistica__comp" }, comp) : null);
  }
  function seletorUF(id, atual, aoMudar, primeiro) {
    return h("select", { id, onchange: (e) => aoMudar(e.target.value) },
      h("option", { value: "", selected: !atual }, primeiro || "Todos os estados"),
      UFS.map((u) => h("option", { value: u, selected: u === atual }, `${ESTADOS[u]} (${u})`)));
  }
  // rola até a seção. Dentro da mesma página, com animação; ao abrir outra página (político, cidade, estado), de uma
  // vez: a animação longa (de lá de baixo da página inicial até o topo) era interrompida por um resto de rolagem do
  // trackpad ou pelo conteúdo que ainda carregava, e a pessoa ficava no pé da página nova
  // Bloco longo recolhido no celular (aberto no computador): o título e o rótulo ficam à vista, o resto vai para um <details>.
  // A escolha da pessoa vale enquanto ela fica no site (S.recolhido). Os gráficos se redesenham sozinhos quando a caixa ganha largura.
  // sempre: o botão também aparece no computador e o bloco começa fechado nos dois (páginas de estado, cidade e pessoa)
  function recolherNoCelular(sec, id, texto, sempre) {
    const cabecas = [...sec.children].filter((n) => n.matches && n.matches("p.rotulo, h2")).slice(0, 2);
    const resto = [...sec.children].filter((n) => !cabecas.includes(n));
    if (!resto.length) return sec;
    const aberto = id in S.recolhido ? S.recolhido[id] : !sempre && !!(window.matchMedia && matchMedia("(min-width: 761px)").matches);
    const resumo = h("summary", null, aberto ? "Recolher" : texto);
    const d = h("details", { class: sempre ? "recolher recolher--sempre" : "recolher", open: aberto }, resumo, resto);
    d.addEventListener("toggle", () => { S.recolhido[id] = d.open; resumo.textContent = d.open ? "Recolher" : texto; });
    sec.append(d);
    return sec;
  }
  const rankingInicio = () => recolherNoCelular(secRanking(null, null), "ranking", "Ver o ranking: quem custa mais e quem custa menos");
  const irPara = (id, deUmaVez) => {
    const e = document.getElementById(id);
    if (!e) return;
    const dobra = e.querySelector(":scope > details.recolher");
    if (dobra && !dobra.open) dobra.open = true; // o link de uma seção recolhida abre a seção
    if (!deUmaVez) { e.scrollIntoView({ block: "start" }); return; }
    const raiz = document.documentElement, antes = raiz.style.scrollBehavior;
    raiz.style.scrollBehavior = "auto";
    e.scrollIntoView({ block: "start" });
    raiz.style.scrollBehavior = antes;
  };
  const buscaTexto = (p) => p._b || (p._b = semAcento(`${p.n} ${p.nc || ""} ${p.pt || ""} ${p.uf} ${ESTADOS[p.uf] || ""} ${p.g}`));
  // ---- busca tolerante: funções puras (o teste de publicacao/testes/regras.mjs as lê daqui, entre estas duas marcas)
  // BUSCA-INICIO
  const CONECTIVOS = new Set(["de", "da", "do", "das", "dos", "e"]);
  const RAIZ_CARGO = { prefeita: "prefeit", prefeito: "prefeit", deputada: "deputad", deputado: "deputad", ministra: "minist", ministro: "minist", senadora: "senador", vereadora: "vereador", governadora: "governador" };
  const SO_CARGO = new Set(["prefeito", "prefeita", "prefeitura", "camara", "vereador", "vereadora", "vereadores", "municipal", "cidade", "municipio"]);
  // as palavras da busca: sem acento, a mesma raiz para o cargo no masculino e no feminino, sem "de/da/do" (sobrando alguma outra)
  function termosBusca(q) {
    const t = semAcento(q).trim().split(/\s+/).filter(Boolean).map((x) => RAIZ_CARGO[x] || x);
    const sem = t.filter((x) => !CONECTIVOS.has(x));
    return sem.length ? sem : t;
  }
  // "prefeitura de caj" -> "caj": o nome da cidade sem a palavra do cargo (e sem "de" solto nas pontas)
  function nomeBuscadoDaCidade(q) {
    const t = semAcento(q).trim().split(/\s+/).filter((x) => x && !SO_CARGO.has(x));
    while (t.length && CONECTIVOS.has(t[0])) t.shift();
    while (t.length && CONECTIVOS.has(t[t.length - 1])) t.pop();
    return t.join(" ");
  }
  // a grafia pelo som: Nikolas/Nicolas, Thiago/Tiago, Wellington/Vellington, Talyta/Talita, Jesus/Jezus
  const chaveFonetica = (t) => semAcento(t).replace(/ph/g, "f").replace(/w/g, "v").replace(/y/g, "i").replace(/k/g, "c").replace(/z/g, "s").replace(/h/g, "").replace(/(.)\1+/g, "$1");
  function distancia(a, b) {
    let ant = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const at = [i];
      for (let j = 1; j <= b.length; j++) at[j] = Math.min(ant[j] + 1, at[j - 1] + 1, ant[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
      ant = at;
    }
    return ant[b.length];
  }
  // quão longe a palavra digitada (t) está de uma palavra do nome (n), as duas pela chave do som; Infinity = não parece.
  // Começo igual vale 0. Senão a primeira letra tem de ser a mesma, e os erros aceitos são: nenhum até 3 letras (1 se há outras palavras
  // certas), 1 de 4 a 6, 2 com 7 ou mais; até 4 letras compara só com o começo da palavra, com 5 ou mais também com a palavra inteira.
  function distanciaPalavra(t, n, comOutras) {
    if (n.startsWith(t)) return 0;
    const lim = t.length >= 7 ? 2 : t.length >= 4 || comOutras ? 1 : 0;
    if (!lim || t[0] !== n[0]) return Infinity;
    const d = t.length >= 5 ? Math.min(distancia(t, n.slice(0, t.length)), distancia(t, n)) : distancia(t, n.slice(0, t.length));
    return d <= lim ? d : Infinity;
  }
  // a soma das distâncias de cada palavra digitada à palavra mais próxima do nome; Infinity se alguma não parece com nenhuma ou a soma passa de 2
  function distanciaNome(termos, palavrasDoNome) {
    let soma = 0;
    for (const t of termos) {
      let melhor = Infinity;
      for (const n of palavrasDoNome) melhor = Math.min(melhor, distanciaPalavra(t, n, termos.length > 1));
      if (melhor === Infinity) return Infinity;
      soma += melhor;
    }
    return soma <= 2 ? soma : Infinity;
  }
  // BUSCA-FIM
  const palavrasFoneticas = (p) => p._f || (p._f = chaveFonetica(`${p.n} ${p.nc || ""}`).split(/\s+/).filter(Boolean));
  // aprox: nenhum nome igual ao digitado; devolve os de grafia parecida (mais perto primeiro), no mesmo formato
  function encontrar(q, filtro, aprox) {
    const termos = termosBusca(q), foneticos = aprox ? termos.map(chaveFonetica) : [], dist = new Map();
    if (!termos.length || (aprox && foneticos.join("").length < 3)) return [];
    const achados = S.D.p.filter((p) => {
      if (p.k === "j" || (filtro && !filtro(p))) return false;
      if (!aprox) return termos.every((t) => buscaTexto(p).includes(t));
      const d = distanciaNome(foneticos, palavrasFoneticas(p));
      if (d === Infinity) return false;
      dist.set(p.id, d);
      return true;
    });
    const ids = new Set(achados.map((p) => p.id));
    // mesma pessoa em dois cargos (ex.: deputado licenciado que é ministro): mostra só uma vez, o cargo atual
    return achados.filter((p) => {
      const o = p.rel && ids.has(p.rel) ? S.porId.get(p.rel) : null;
      return !o || (p.x && !o.x) || (!!p.x === !!o.x && (p.k === "e" || p.k === "p" || p.k === "g"));
    }).sort((a, b) => (dist.get(a.id) || 0) - (dist.get(b.id) || 0) || b.x - a.x || a.n.localeCompare(b.n, "pt-BR")).map((p) => (p.j && S.porId.get(p.j)) || p);
  }
  // a página do estado pelo nome do estado ou pela sigla (a sigla sozinha, ou ao lado de outra palavra: "governador sp"); o governador e o vice,
  // pelo nome, aparecem como pessoas: ver encontrar. Sem a lista dos governadores como pessoas (site/ sem o publicacao/gerar.mjs),
  // também pelo nome do governador
  function encontrarGov(q) {
    const termos = termosBusca(q);
    const sozinha = termos.length === 1 && termos[0].length === 2; // só "SP" (maiúsculas): "al" ou "ma" são o começo de um nome
    if (!termos.length || (sozinha ? q.trim() !== q.trim().toUpperCase() : termos.join("").length < 3)) return [];
    const comNome = !GOVP.meta;
    return GOV.e.filter((e) => {
      const t = semAcento(`${comNome ? `${e.gov.n} ${e.gov.nc || ""} ` : ""}${ESTADOS[e.uf]} governador governadora governo`);
      return termos.every((x) => (x.length === 2 && ESTADOS[x.toUpperCase()] ? e.uf.toLowerCase() === x : x.length > 2 && t.includes(x)));
    }).slice(0, 2);
  }
  // o que as pessoas procuram e não acham: manda o termo 4 s depois de parar de digitar (ou ao sair do campo), uma vez por termo.
  // Só vai o que tem cara de nome (político, cidade, cargo): letras, espaço, ponto, apóstrofo e hífen, de 3 a 50 caracteres,
  // até 6 palavras e nenhuma com 26 letras ou mais. O resto (número, e-mail, endereço de site, texto colado) não é enviado,
  // nem cortado: some. Lista branca de propósito: o Analytics não pode receber CPF, telefone nem texto livre.
  function termoMedivel(valor) {
    const t = semAcento(valor).trim().replace(/\s+/g, " ");
    return /^[a-z][a-z .'’-]{2,49}$/.test(t) && t.split(" ").length <= 6 && !/[a-z]{26,}/.test(t) ? t : null;
  }
  let buscaTimer = null, buscaPendente = null;
  const buscasMedidas = new Set();
  function medirBuscaVazia(valor) {
    clearTimeout(buscaTimer);
    buscaPendente = valor;
    buscaTimer = setTimeout(enviarBuscaVazia, 4000);
  }
  function enviarBuscaVazia() {
    clearTimeout(buscaTimer);
    const termo = buscaPendente === null ? null : termoMedivel(buscaPendente);
    buscaPendente = null;
    if (!termo || buscasMedidas.has(termo)) return;
    buscasMedidas.add(termo);
    evento("busca_sem_resultado", { termo });
  }
  // campo de busca com lista de sugestões (teclado: setas, Enter, Esc)
  function ligarBusca(input, caixa, aoEscolher, filtro, comCidades, origemBusca = "busca") {
    let itens = [], ativo = -1, soParecidos = false;
    // os grupos que a página de um deputado ou senador não baixou (Assembleias, Câmaras, Judiciário) vêm quando a pessoa começa a buscar;
    // se chegarem depois que ela já digitou, a lista de sugestões se refaz
    const pedirTudo = () => { if (!S.completo) garantirTudo().then(() => { if (input.value.trim() && document.activeElement === input) input.dispatchEvent(new Event("input")); }); };
    input.addEventListener("focus", pedirTudo, { once: true });
    input.addEventListener("input", pedirTudo, { once: true });
    // a lista das 5.569 cidades (dados/municipios.json) só é baixada quando a pessoa começa a buscar: quem só abre a
    // página de um político não precisa dela. Se chegar depois que a pessoa já digitou, a lista de sugestões se refaz.
    if (comCidades) {
      const pedir = () => carregarCidades().then(() => { if (input.value.trim() && document.activeElement === input) input.dispatchEvent(new Event("input")); }, () => {});
      input.addEventListener("focus", pedir, { once: true });
      input.addEventListener("input", pedir, { once: true });
    }
    // a lista de sugestões é uma listbox (cada sugestão é uma option), para o leitor de tela
    caixa.setAttribute("role", "listbox");
    if (!caixa.hasAttribute("aria-label")) caixa.setAttribute("aria-label", "Sugestões");
    // sem nenhum resultado: o recado e um campo de cidade (vereadores e prefeitos de fora das capitais estão na página da cidade). Fica ao lado
    // da lista de sugestões (que é uma listbox só de opções), com a mesma posição.
    const vazio = comCidades ? h("div", { class: "sugestoes busca-vazia", hidden: true }) : null;
    if (vazio) caixa.after(vazio);
    function mostrarVazio() {
      vazio.textContent = "";
      const campo = h("input", { type: "search", class: "busca-vazia__campo", placeholder: "Sua cidade. Ex.: Campinas", autocomplete: "off", "aria-label": "Procurar cidade" });
      const lista = h("div", { class: "busca-vazia__lista" });
      campo.addEventListener("input", () => {
        lista.textContent = "";
        encontrarCidades(campo.value, 5).forEach((c) => lista.append(h("button", { type: "button", class: "sugestao", onclick: () => { fechar(); input.value = ""; irParaCidade(c, "busca_sem_resultado"); } },
          avatarCidade("p"), h("span", null, `${c.n} (${c.uf})`, h("small", null, `${num(c.pop, 0)} habitantes${c.nv ? ` · ${c.nv} vereadores` : ""}`)))));
      });
      vazio.append(h("p", { class: "pequeno", style: "margin:4px 6px 8px" }, "Não temos esse nome. Vereadores e prefeitos fora das capitais aparecem na página da cidade:"), campo, lista);
      vazio.hidden = false;
    }
    const fechar = () => { caixa.hidden = true; ativo = -1; if (vazio) vazio.hidden = true; };
    const marcar = () => [...caixa.querySelectorAll("button")].forEach((b, i) => b.setAttribute("aria-selected", String(i === ativo)));
    input.addEventListener("input", () => {
      const pol = encontrar(input.value, filtro).slice(0, comCidades ? 6 : 8);
      const cid = comCidades ? encontrarCidades(input.value) : [];
      const govs = comCidades ? encontrarGov(input.value) : [];
      itens = [...govs, ...pol, ...cid];
      caixa.textContent = "";
      govs.forEach((e) => caixa.append(h("button", { type: "button", class: "sugestao", role: "option", onclick: () => { fechar(); input.value = ""; S.origem = origemBusca; navegar(urlGov(e.uf)); } },
        avatar({ n: e.gov.n, f: e.gov.f }, "p"), GOVP.meta
          ? h("span", null, `Governo ${deUF(e.uf)}`, h("small", null, `${tituloGov(e)}: ${e.gov.n} · o salário do cargo${assembleiaUF(e.uf) ? " e a Assembleia" : ""}`))
          : h("span", null, e.gov.n, h("small", null, `${tituloGov(e)} ${deUF(e.uf)}${partidoTxt(e.gov).replace(/[()]/g, "").replace(/^ /, " · ")}`)))));
      cid.forEach((c) => caixa.append(h("button", { type: "button", class: "sugestao sugestao--cidade", role: "option", onclick: () => { fechar(); input.value = ""; irParaCidade(c, origemBusca); } },
        avatarCidade("p"), h("span", null, `Câmara Municipal ${deCidade(c)} (${c.uf})`, h("small", null, `${c.nv ? `${c.nv} vereadores · ` : ""}${num(c.pop, 0)} habitantes`)))));
      const botaoPessoa = (p) => h("button", { type: "button", class: "sugestao", role: "option", onclick: () => { fechar(); input.value = ""; aoEscolher(p); } },
        avatar(p, "p"), h("span", null, p.n, h("small", null, `${p.g} · ${partidoUF(p)}${p.x ? "" : " · fora do cargo"}${p.rel && S.porId.get(p.rel) ? ` · também ${nomeRel(p.rel)}` : ""}`)));
      const aviso = (t) => h("p", { class: "pequeno discreto", style: "padding:8px", role: "option", "aria-disabled": "true", "aria-selected": "false" }, t);
      pol.forEach((p) => caixa.append(botaoPessoa(p)));
      soParecidos = false;
      if (vazio) vazio.hidden = true;
      if (input.value.trim().length >= 2 && !itens.length) {
        // nenhum nome igual: os de grafia parecida (Nicolas/Nikolas), só para escolher (o Enter não escolhe sozinho)
        const par = input.value.trim().length >= 3 ? encontrar(input.value, filtro, true).slice(0, 5) : [];
        if (par.length) { caixa.append(aviso("Nenhum nome igual. Nomes parecidos:")); par.forEach((p) => caixa.append(botaoPessoa(p))); itens = par; soParecidos = true; }
        else if (vazio && CID.m) mostrarVazio();
        else caixa.append(aviso("Ninguém encontrado. Confira a grafia."));
        medirBuscaVazia(input.value);
      }
      caixa.hidden = !caixa.children.length;
      ativo = -1;
    });
    input.addEventListener("keydown", (e) => {
      if (caixa.hidden) return;
      if (e.key === "ArrowDown") { ativo = Math.min(itens.length - 1, ativo + 1); marcar(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { ativo = Math.max(0, ativo - 1); marcar(); e.preventDefault(); }
      else if (e.key === "Enter" && itens.length && !(soParecidos && ativo < 0)) {
        const botoes = [...caixa.querySelectorAll("button")];
        (botoes[Math.max(0, ativo)] || botoes[0]).click(); e.preventDefault();
      }
      else if (e.key === "Escape") fechar();
    });
    input.addEventListener("blur", () => { if (buscaPendente !== null) setTimeout(enviarBuscaVazia, 300); }); // quem sai do campo antes dos 4 s não perde a medida
    document.addEventListener("click", (e) => { if (!caixa.contains(e.target) && e.target !== input && !(vazio && vazio.contains(e.target))) fechar(); });
  }

  // ================================================================== gráficos
  function escala(max, n = 4) {
    const bruto = max / n;
    const pot = Math.pow(10, Math.floor(Math.log10(bruto)));
    const passo = [1, 2, 2.5, 5, 10].map((f) => f * pot).find((x) => x >= bruto) || bruto;
    const topo = Math.ceil(max / passo) * passo;
    const ticks = [];
    for (let v = 0; v <= topo + 1e-6; v += passo) ticks.push(v);
    return { ticks, topo };
  }
  // Eixo de min a max com números redondos, sem começar do zero (para pontos: a posição é que conta, não o tamanho).
  // Se todos têm o mesmo valor, volta ao eixo do zero.
  function escalaFaixa(min, max, n = 4) {
    if (!(max > min)) return { ...escala(max, n), base: 0, casas: 0 };
    const bruto = (max - min) / n;
    const pot = Math.pow(10, Math.floor(Math.log10(bruto)));
    const passo = [1, 2, 2.5, 5, 10].map((f) => f * pot).find((x) => x >= bruto) || bruto;
    // as pontas vão até a metade do passo mais próxima (41 e 103 mil: de 40 a 110 mil, com marcas em 40, 60, 80 e 100)
    const meio = passo / 2;
    const base = Math.max(min >= 0 ? 0 : -Infinity, Math.floor(min / meio) * meio), topo = Math.ceil(max / meio) * meio;
    const casas = Math.max(0, -Math.floor(Math.log10(passo) + 1e-9)) + (Math.round(passo / pot * 10) === 25 ? 1 : 0);
    const ticks = [];
    for (let v = Math.ceil(base / passo - 1e-9) * passo; v <= topo + passo * 1e-6; v += passo) ticks.push(Math.round(v * 1e6) / 1e6);
    return { ticks, topo, base, casas };
  }
  function colunaArredondada(x, y, w, alt, r) {
    if (alt <= 0) return "";
    r = Math.min(r, w / 2, alt);
    return `M${x},${y + alt}V${y + r}Q${x},${y} ${x + r},${y}H${x + w - r}Q${x + w},${y} ${x + w},${y + r}V${y + alt}Z`;
  }
  function dica(caixa) {
    let d = caixa.querySelector(".dica");
    if (!d) { d = h("div", { class: "dica", hidden: true, role: "status" }); caixa.append(d); }
    return d;
  }
  function posicionarDica(caixa, d, x, y) {
    const larg = caixa.clientWidth, dw = d.offsetWidth || 160;
    d.style.left = `${Math.max(4, Math.min(larg - dw - 4, x - dw / 2))}px`;
    d.style.top = `${Math.max(4, y - d.offsetHeight - 10)}px`;
  }
  // desenha o gráfico e redesenha quando a largura muda. A caixa costuma ser criada antes de entrar na página; o desenho
  // fica para o fim da tarefa (microtarefa), quando ela já entrou e antes de o navegador calcular o layout e pintar: assim
  // o gráfico aparece junto com a página, sem empurrar o que vem abaixo. O ResizeObserver cobre o resto (largura nova,
  // caixa que entra depois).
  function aoRedimensionar(caixa, desenhar) {
    let largura = 0;
    const ver = () => { const w = caixa.isConnected ? caixa.clientWidth : 0; if (w && Math.abs(w - largura) > 8) { largura = w; desenhar(); } };
    ver(); queueMicrotask(ver);
    const ro = new ResizeObserver(ver);
    ro.observe(caixa); observadores.push(ro);
  }
  // Colunas mês a mês, empilhando as séries dadas (de baixo para cima)
  function graficoColunas(caixa, pontos, series, linhasDica, faixa) {
    const desenhar = () => {
      caixa.querySelectorAll("svg").forEach((x) => x.remove());
      const W = Math.max(260, caixa.clientWidth), H = faixa ? 250 : 240;
      const m = { t: 10, r: 4, b: faixa ? 38 : 28, l: 62 };
      const iw = W - m.l - m.r, ih = H - m.t - m.b;
      const soma = (p) => series.reduce((acc, se) => acc + (p[se.k] || 0), 0);
      const { ticks, topo } = escala(Math.max(1, ...pontos.map(soma)), 4);
      const y = (v) => m.t + ih - (v / topo) * ih;
      const svg = s("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Valores mês a mês" });
      for (const t of ticks) {
        svg.append(s("line", { class: t === 0 ? "base" : "grade", x1: m.l, x2: W - m.r, y1: y(t), y2: y(t) }));
        const tx = s("text", { x: m.l - 8, y: y(t) + 4, "text-anchor": "end" }); tx.textContent = t === 0 ? "0" : compacto(t); svg.append(tx);
      }
      const banda = iw / pontos.length, bw = Math.min(24, Math.max(2, banda * 0.64));
      const variosAnos = new Set(pontos.map((p) => Math.floor(p.aaaamm / 100))).size > 1;
      const cada = Math.max(1, Math.ceil(34 / banda));
      const d = dica(caixa);
      pontos.forEach((p, i) => {
        const cx = m.l + banda * i + banda / 2, x = cx - bw / 2;
        const g = s("g", { class: "coluna" });
        const ativos = series.filter((se) => (p[se.k] || 0) > 0);
        let base = 0;
        ativos.forEach((se, j) => {
          const v = p[se.k];
          const yTopo = y(base + v), yBase = y(base) - (j > 0 ? 2 : 0);
          const alt = yBase - yTopo;
          if (alt > 0.3) {
            if (j === ativos.length - 1) g.append(s("path", { class: se.cls, d: colunaArredondada(x, yTopo, bw, alt, 4) }));
            else g.append(s("rect", { class: se.cls, x, y: yTopo, width: bw, height: alt }));
          }
          base += v;
        });
        const fx = faixa ? faixa(p) : null;
        if (fx) svg.append(s("rect", { class: `faixa-cargo faixa-cargo--${fx}`, x: m.l + banda * i + 0.5, y: m.t + ih + 4, width: Math.max(1, banda - 1), height: 9, rx: 2 }));
        g.append(s("rect", { class: "alvo", x: m.l + banda * i, y: m.t, width: banda, height: ih }));
        const mostrar = () => {
          svg.querySelectorAll(".coluna.ativa").forEach((c) => c.classList.remove("ativa"));
          g.classList.add("ativa");
          d.hidden = false; d.textContent = "";
          const mes = p.aaaamm % 100, ano = Math.floor(p.aaaamm / 100);
          add(d, h("div", null, `${MESES[mes - 1]}/${ano}`), linhasDica(p));
          posicionarDica(caixa, d, cx + 12, y(soma(p)) + 14);
        };
        g.addEventListener("pointerenter", mostrar); g.addEventListener("pointerdown", mostrar);
        svg.append(g);
        const mes = p.aaaamm % 100, ano = Math.floor(p.aaaamm / 100);
        let rot = null;
        if (variosAnos) { if (mes === 1 || i === 0) rot = String(ano); } else if (i % cada === 0) rot = MESES[mes - 1];
        if (rot) {
          const tx = s("text", { x: variosAnos ? m.l + banda * i : cx, y: H - 8, "text-anchor": variosAnos ? "start" : "middle" });
          tx.textContent = rot; svg.append(tx);
          if (variosAnos && mes === 1) svg.append(s("line", { class: "grade", x1: m.l + banda * i, x2: m.l + banda * i, y1: m.t, y2: H - m.b + 4 }));
        }
      });
      svg.addEventListener("pointerleave", () => { d.hidden = true; svg.querySelectorAll(".coluna.ativa").forEach((c) => c.classList.remove("ativa")); });
      caixa.prepend(svg);
    };
    aoRedimensionar(caixa, desenhar);
  }
  const linhaDica = (cor, valor, texto) => h("div", null, h("span", { class: "traco", style: `background:var(--${cor})` }), h("strong", null, valor), ` ${texto}`);
  // dica ao lado do ponteiro (não em cima do ponto)
  function dicaPerto(caixa, d, ev) {
    const rc = caixa.getBoundingClientRect();
    const x = ev.clientX - rc.left, y = ev.clientY - rc.top;
    const dw = d.offsetWidth || 160, dh = d.offsetHeight || 40;
    let left = x + 16;
    if (left + dw > caixa.clientWidth - 4) left = x - dw - 16;
    d.style.left = `${Math.max(4, left)}px`;
    d.style.top = `${Math.max(-dh / 2, y - dh / 2)}px`;
  }
  // Pontos: cada colega é um ponto na horizontal (valor); a pessoa escolhida aparece destacada.
  // pares: [{id, n, sub, v, url?}]; clicar num ponto abre a página daquela pessoa (ou o url, quando vem: os governadores).
  function graficoPontos(caixa, euId, pares, fmt) {
    const desenhar = () => {
      caixa.querySelectorAll("svg, .grafico__nota").forEach((x) => x.remove());
      if (!pares.length) return;
      const W = Math.max(260, caixa.clientWidth);
      const m = { t: 44, r: 14, b: 28, l: 14 };
      const iw = W - m.l - m.r;
      const vs = pares.map((p) => p.v);
      const { ticks, topo, base, casas } = escalaFaixa(Math.min(...vs), Math.max(...vs), 4);
      const x = (v) => m.l + ((v - base) / (topo - base)) * iw;
      // enxame: quem tem valores parecidos fica na mesma coluna, empilhado para cima e para baixo do meio (do menor para
      // o maior, sempre na mesma ordem); a altura do gráfico acompanha a pilha mais alta
      const raio = W < 520 ? 2.6 : 3.4, passo = raio * 2 + 1;
      const cont = new Map(), pilha = new Map();
      for (const q of [...pares].sort((a, b) => a.v - b.v || (a.id < b.id ? -1 : 1))) {
        const b = Math.round(x(q.v) / passo), n = cont.get(b) || 0;
        cont.set(b, n + 1);
        pilha.set(q.id, { cx: b * passo, k: n % 2 ? Math.ceil(n / 2) : -n / 2 });
      }
      const maxK = Math.max(1, ...[...pilha.values()].map((d) => Math.abs(d.k)));
      // com muita gente no mesmo valor (as 2.360 cidades de 10 a 50 mil habitantes, os deputados que recebem o mesmo
      // salário), a pilha mais alta passaria da altura da tela: a altura para em ALTURA_MAX e os pontos de cada pilha
      // se sobrepõem, formando uma mancha (mais alta onde há mais gente)
      const ALTURA_MAX = W < 520 ? 200 : 220, precisa = (2 * maxK + 1) * passo + 16;
      const apertado = precisa > ALTURA_MAX, passoY = apertado ? (ALTURA_MAX - 16) / (2 * maxK + 1) : passo;
      const ih = Math.max(W < 520 ? 120 : 100, Math.min(precisa, ALTURA_MAX)), H = m.t + ih + m.b, meio = m.t + ih / 2;
      const rotulo = (t) => (t === 0 ? "0" : fmt === reais ? compacto(t).replace(/,0 (mil|mi|bi)$/, " $1") : fmt === reaisC ? `R$ ${num(t, casas)}` : num(t, casas));
      const svg = s("svg", { width: W, height: H, viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Onde cada um fica" });
      // rótulos do eixo: se encostam (celular estreito), tenta sem o "R$ " e, se ainda encostam, um sim, um não
      const ancora = (t) => (x(t) < m.l + 30 ? "start" : x(t) > W - m.r - 30 ? "end" : "middle");
      const cabem = (textos) => {
        let fimAnt = -Infinity;
        return ticks.every((t, i) => {
          if (textos[i] === null) return true;
          const larg = textos[i].length * 6.6, a = ancora(t); // fonte mono de 11 px
          const ini = a === "start" ? x(t) : a === "end" ? x(t) - larg : x(t) - larg / 2;
          const ok = ini >= fimAnt + 8; fimAnt = ini + larg; return ok;
        });
      };
      const cheios = ticks.map(rotulo), curtos = cheios.map((t) => t.replace(/^R\$ /, ""));
      const textos = [cheios, curtos, curtos.map((t, i) => ((ticks.length - 1 - i) % 2 ? null : t))].find(cabem) || curtos.map((t, i) => (i % 3 ? null : t));
      ticks.forEach((t, i) => {
        svg.append(s("line", { class: "grade", x1: x(t), x2: x(t), y1: m.t - 6, y2: H - m.b }));
        if (textos[i] === null) return;
        const tx = s("text", { x: x(t), y: H - 8, "text-anchor": ancora(t) });
        tx.textContent = textos[i]; svg.append(tx);
      });
      const pos = pares.map((p) => { const d = pilha.get(p.id); return { ...p, cx: d.cx, cy: meio + d.k * passoY }; });
      // todos os pontos num único <path> (um círculo por subcaminho, no mesmo sentido: onde se sobrepõem, a mancha fica de uma
      // cor só, como o grupo com opacidade fazia): 1 elemento no lugar de milhares (as 2.376 cidades de 10 a 50 mil habitantes)
      const grupo = s("g", { class: "pontos" });
      const diam = raio * 2;
      let tracado = "";
      for (const p of pos) if (p.id !== euId) tracado += `M${(p.cx + raio).toFixed(1)} ${p.cy.toFixed(1)}a${raio} ${raio} 0 1 0 ${-diam} 0a${raio} ${raio} 0 1 0 ${diam} 0`;
      grupo.append(s("path", { class: "ponto", d: tracado }));
      svg.append(grupo);
      // a mediana: linha tracejada, com o nome embaixo do nome da pessoa
      const med = mediana(vs);
      const meu = pos.find((p) => p.id === euId);
      if (med !== null && pares.length > 2) {
        const mx = x(med);
        svg.append(s("line", { class: "mediana-linha", x1: mx, x2: mx, y1: 26, y2: H - m.b }));
        // o rótulo fica à direita da linha, a não ser que encoste na borda ou na linha da pessoa destacada
        const esquerda = mx > W * 0.8 || (meu && meu.cx > mx && meu.cx - mx < 62 && mx > 52);
        const tm = s("text", { x: mx + (esquerda ? -5 : 5), y: 36, "text-anchor": esquerda ? "end" : "start" }); tm.textContent = "mediana"; svg.append(tm);
      }
      if (meu) {
        // linha do nome até o ponto e até o eixo, e um anel em volta: dá para achar a pessoa no meio dos outros
        svg.append(s("line", { class: "guia-linha", x1: meu.cx, x2: meu.cx, y1: 20, y2: meu.cy - 13 }));
        svg.append(s("circle", { class: "ponto--anel", cx: meu.cx, cy: meu.cy, r: 13 }));
        svg.append(s("circle", { class: "ponto--eu", cx: meu.cx, cy: meu.cy, r: 7.5 }));
        const tx = s("text", { class: "forte", x: meu.cx, y: 14, "text-anchor": meu.cx < W * 0.2 ? "start" : meu.cx > W * 0.8 ? "end" : "middle" });
        tx.textContent = `${meu.n}: ${fmt === reais ? compacto(meu.v) : fmt(meu.v)}`; svg.append(tx);
      }
      const destaque = s("circle", { class: "ponto--ativo", r: 5, cx: 0, cy: 0, visibility: "hidden" });
      svg.append(destaque);
      const d = dica(caixa);
      let atual = null;
      const achar = (ev) => {
        const r = svg.getBoundingClientRect();
        const px = (ev.clientX - r.left) * (W / r.width), py = (ev.clientY - r.top) * (H / r.height);
        let melhor = null, dist = Infinity;
        for (const p of pos) { const dd = (p.cx - px) ** 2 + (p.cy - py) ** 2; if (dd < dist) { dist = dd; melhor = p; } }
        return dist <= 900 ? melhor : null;
      };
      const mostrar = (ev) => {
        atual = achar(ev);
        if (!atual) { d.hidden = true; destaque.setAttribute("visibility", "hidden"); svg.style.cursor = ""; return; }
        destaque.setAttribute("cx", atual.cx); destaque.setAttribute("cy", atual.cy); destaque.setAttribute("visibility", "visible");
        svg.style.cursor = "pointer";
        d.hidden = false; d.textContent = "";
        d.append(h("div", null, h("strong", null, fmt(atual.v)), fmt === reais ? " por mês" : ""), h("div", null, `${atual.n} (${atual.sub})`));
        dicaPerto(caixa, d, ev);
      };
      svg.addEventListener("pointermove", mostrar);
      svg.addEventListener("pointerdown", mostrar);
      svg.addEventListener("click", (ev) => { const p = achar(ev); if (p && p.id !== euId) { S.origem = "grafico"; navegar(p.url || urlPessoa(p)); } });
      svg.addEventListener("pointerleave", () => { d.hidden = true; destaque.setAttribute("visibility", "hidden"); });
      caixa.prepend(svg);
      if (apertado) caixa.append(h("p", { class: "grafico__nota pequeno discreto" }, "Pontos com valores parecidos ficam sobrepostos: onde a mancha é mais alta, há mais deles."));
    };
    aoRedimensionar(caixa, desenhar);
  }
  // ================================================================== compartilhar
  const endereco = () => (($('meta[name="endereco-do-site"]') || {}).content || "").replace(/#.*$/, "");
  const dominio = () => endereco().replace(/^https?:\/\//, "").replace(/\/$/, "") || "contasdopoder.com";
  // as estatísticas da equipe sem a contagem (resumo().pessoas null): "—", nunca 0
  const pessoasNum = (r) => (r.inc.e === 2 ? INC : r.pessoas === null ? "—" : num(r.pessoas, r.pessoas < 10 ? 1 : 0));
  const SEM_CONTAGEM = "sem a contagem neste período";
  const pessoasTxt = (n) => `${num(n, n < 10 && n % 1 ? 1 : 0)} ${Math.round(n) === 1 ? "pessoa" : "pessoas"}`;
  // endereços das páginas: /guilherme-boulos (site/dados/enderecos.json), /cidade/sao-paulo-sp, /governador/sp. O período
  // vai em ?periodo=2025 (ou ?periodo=mandato) quando não é o padrão da pessoa.
  const origem = () => endereco().replace(/\/+$/, "");
  const END = { porId: new Map(), porCaminho: new Map(), antigos: {} };
  const caminhoDe = (p) => END.porId.get(p.id) || p.id;
  const urlPessoa = (p, k) => `/${caminhoDe(p)}${k && k !== periodoPadrao(p) ? `?periodo=${k === "leg" ? "mandato" : k}` : ""}`;
  const urlCidade = (c) => `/cidade/${slugTxt(c.n)}-${c.uf.toLowerCase()}`;
  const urlGov = (uf) => `/governador/${uf.toLowerCase()}`;
  function urlDe(id, k) {
    if (/^gov-[a-z]{2}$/.test(id)) return urlGov(id.slice(4)); // a página do estado ("gov-sp"); "gov-sp-nome" é a pessoa
    if (id.startsWith("cid-")) { const c = CID.porId.get(id); return c ? urlCidade(c) : `/${id}`; }
    const p = S.porId.get(id);
    return p ? urlPessoa(p, k) : `/${id}`;
  }
  const linkDe = (p, k) => (endereco() ? `${origem()}${urlPessoa(p, k)}` : "");
  // o aviso curto da imagem, conforme o que a Câmara de cada cidade (ou a Assembleia de cada estado) publica
  function avisoVereador(p) {
    const c = cidadeDe(p) || {};
    return [c.subsidio_folha ? `Salário pela folha de pagamento da ${nomeCasa(p)}.` : p.k === "a" ? "Salário da lei, igual para todos." : "Salário igual para todos.",
      c.equipe_custo ? null : c.equipe_aviso || (p.eq ? "O custo da equipe do gabinete não é publicado." : "A equipe de cada gabinete não é publicada.")].filter(Boolean).join(" ");
  }
  function textoCompartilhar(p, k) {
    const r = resumo(p, k), pos = posicao(p, k);
    const link = linkDe(p, k);
    return [
      `*${p.n}* (${p.g}, ${partidoUF(p)}) ${nomePeriodo(k, false)}:`,
      semBolso(p, k) ? fraseSemBolso(p, k) : `${leiG(p) ? "Salário do cargo" : soRecebe(p, k, r) ? "Recebe" : "Custo total"}: *${porMesTxt(custoTxt(r))}*`,
      semBolso(p, k) ? "• Vai para o bolso: —" : emSalariosMinimos(p, k, "g") === null || r.inc.g === 2 ? `• Vai para o bolso: ${porMesTxt(bolsoTxt(r))}${entreParenteses(mediaAteTxt(p, r, "g"))}` : `• Vai para o bolso: ${reais(r.gm)} por mês (${sm(emSalariosMinimos(p, k, "g"))} salários mínimos${podeComparar({ p, k }) ? frasePop(emSalariosMinimos(p, k, "g"), ", mais que ") : ""})${entreParenteses(mediaAteTxt(p, r, "g"))}`,
      r.cats.jetons ? `  (inclui ${reais(porMes(r, "jetons"))} por mês de jetons de conselhos)` : null,
      p.k === "t" ? (r.cm ? `• Diárias de viagem, à parte: ${reais(r.cm)} por mês` : null) : soBolso(p) ? `• ${gastosNome(p)}: não publicados por pessoa` : semVerbaCasa(p) ? "• Verba de gabinete: a Câmara não tem" : semViagem(p, k) ? `• ${notaViagens(p, k)}` : semBolso(p, k) && !r.cm ? null : gastosNaoLidos(p, k) ? `• ${gastosNome(p)}: ${gastosTxt(p, k)}${verbaAteAno(p, k) ? `. ${verbaAteAno(p, k).replace(/\.$/, "")}` : ""}${gastosTxt(p, k) === "não publicados" ? " na fonte que lemos" : ""}` : semMesDeGasto(p, k) ? null : `• ${gastosNome(p)}: ${reais(r.cm)} por mês (${mediaAteTxt(p, r, "c") || gastosDetalhe(p)})`,
      leiG(p) ? `(${mediaLei(p, k) ? "a média dos subsídios oficiais do cargo" : "o subsídio oficial do cargo"}: ${p.af ? `a folha ${p.fem ? "dela" : "dele"} ainda não foi publicada` : "o Estado não publica a folha em dados abertos"}; o mês a mês conta só os dias no cargo)` : null,
      !semViagem(p, k) && notaViagens(p, k) ? `• ${notaViagens(p, k)}` : null,
      (r.em || r.inc.e === 2) && !equipeEmRevisao(p) ? `À parte, a equipe do gabinete: ${r.pessoas ? `${pessoasTxt(r.pessoas)}, ` : ""}${porMesTxt(equipeTxt(r))}${entreParenteses(mediaAteTxt(p, r, "e"))}` : null,
      !r.em && legisl(p) && p.eq ? `À parte, a equipe do gabinete: ${pessoasTxt(p.eq.n)} (a ${nomeCasa(p)} não publica o custo)` : null,
      pos ? fraseposicao(p, k, pos) : null,
      "",
      `Tudo com dados abertos oficiais ${fonteDados(p)}.`,
      `${p.k === "v" ? "Veja também os outros vereadores, os deputados e os senadores" : p.k === "a" ? "Veja também os outros deputados estaduais, os deputados federais e os senadores" : p.k === "p" ? "Veja também os vereadores, os deputados e os senadores" : p.k === "g" ? "Veja também os outros governadores, os deputados e os senadores" : p.k === "t" ? "Veja também os outros ministros, os deputados e os senadores" : "Veja também o seu deputado, os senadores e os ministros"}: ${link || "Contas do Poder"}`,
    ].filter((x) => x !== null).join("\n");
  }

  // ------------------------------------------------------------------ imagem para compartilhar
  // 1080×1350 (4:5): aparece inteira numa conversa do WhatsApp ou do Telegram e também serve para status e stories.
  // A foto precisa vir do próprio site (site/fotos/): foto de outro endereço "suja" o canvas e o navegador não deixa copiar.
  // Há uma imagem para cada político, cada governador e cada Câmara Municipal. As peças são as mesmas: o topo com a
  // marca, a cabeça (foto, nome e cargo), o valor grande, a régua da posição, os cartões e o rodapé com o endereço da
  // própria página (quem recebe a imagem não consegue clicar, mas consegue digitar).
  function carregarImagem(src) {
    return new Promise((ok) => { const img = new Image(); img.onload = () => ok(img); img.onerror = () => ok(null); img.src = src; });
  }
  async function esperarFontes() {
    // as letras são do próprio site (estilo.css: @font-face, font-display: swap): pede cada uma e espera, por no máximo 3 s
    try { await Promise.all(['700 64px "Barlow Condensed"', '600 60px "Barlow Condensed"', '600 30px "Barlow"', '400 24px "Barlow"', '700 24px "Barlow"'].map((f) => document.fonts.load(f))); } catch (e) { /* usa a fonte do sistema */ }
  }
  // a tela com o fundo, a faixa e a marca; devolve o contexto e as peças de desenho
  async function novaTela() {
    await esperarFontes();
    const W = 1080, H = 1350, M = 72, cv = document.createElement("canvas");
    cv.width = W; cv.height = H;
    const g = cv.getContext("2d");
    const t = {
      cv, g, W, H, M, folga: 0, blocos: 0, fixo: {},
      // as letras e as cores do site (estilo.css): Barlow Condensed nos títulos e números, Barlow no texto; a faixa escura
      // de fundo, verde-água para o bolso, âmbar para os gastos e azul-acinzentado para a equipe
      DISP: '"Barlow Condensed", "Barlow", sans-serif', BODY: '"Barlow", system-ui, sans-serif', MONO: '"Barlow Condensed", "Barlow", sans-serif',
      C: { fundo: "#0f2b3c", cartao: "#163a4f", ink: "#f1f6f8", ink2: "#c9d7e0", linha: "rgba(201,215,224,.4)", marca: "#3ee0b4", hi: "#3ee0b4", ganha: "#3ee0b4", custa: "#ffc266", equipe: "#8fb0c9", regua: "#3ee0b4" },
    };
    const C = t.C;
    t.caixa = (x, y, w, alt, raio) => { g.beginPath(); if (g.roundRect) g.roundRect(x, y, w, alt, raio); else g.rect(x, y, w, alt); };
    t.quebra = (texto, x, y, max, lh, maxLinhas) => {
      let linha = "", n = 0;
      for (const w of texto.split(" ")) {
        const tx = linha ? `${linha} ${w}` : w;
        if (g.measureText(tx).width > max && linha && n < maxLinhas - 1) { g.fillText(linha, x, y); y += lh; n++; linha = w; } else linha = tx;
      }
      g.fillText(linha, x, y); return y + lh;
    };
    t.direita = (tx, x, y) => g.fillText(tx, x - g.measureText(tx).width, y);
    // escreve um valor seguido de "/mês" menor, na mesma linha de base
    t.comMes = (valor, x, y, fonte, tamanho, cor) => {
      g.fillStyle = cor; g.font = fonte; g.fillText(valor, x, y);
      const w = g.measureText(valor).width;
      g.fillStyle = C.ink2; g.font = `500 ${tamanho}px ${t.BODY}`; g.fillText("/mês", x + w + 6, y);
      return w + 6 + g.measureText("/mês").width;
    };
    t.bolinha = (cor, x, y) => { g.fillStyle = cor; g.beginPath(); g.arc(x, y, 11, 0, 7); g.fill(); };
    t.png = () => new Promise((ok) => cv.toBlob(ok, "image/png"));
    g.fillStyle = C.fundo; g.fillRect(0, 0, W, H);
    // a marca: a rosca (bolso e gastos) e o nome numa linha, como no cabeçalho do site no computador (a imagem é larga)
    const lx = M + 32, ly = 84, lr = 26, volta = Math.PI * 2, ini = -Math.PI / 2, vao = 0.07;
    g.lineWidth = 13;
    g.strokeStyle = C.ganha; g.beginPath(); g.arc(lx, ly, lr, ini, ini + volta * 0.558 - vao); g.stroke();
    g.strokeStyle = C.custa; g.beginPath(); g.arc(lx, ly, lr, ini + volta * 0.558, ini + volta - vao); g.stroke();
    g.textBaseline = "middle"; g.font = `700 54px ${t.DISP}`;
    g.fillStyle = C.ink; g.fillText("contas", M + 80, 87);
    const wNome = g.measureText("contas ").width;
    g.fillStyle = C.ganha; g.fillText("do poder", M + 80 + wNome, 87);
    g.textBaseline = "alphabetic";
    return t;
  }
  // foto (ou iniciais, ou o desenho do prédio da Câmara), rótulo, nome e cargo; devolve onde a próxima parte começa
  async function cabecaImagem(t, { foto, nome, rotulo, sub, linhasSub = 2, predio }) {
    const { g, W, M, C } = t;
    const fy = 148, fw = 150, fh = 200;
    const img = foto && foto.startsWith("fotos/") ? await carregarImagem(daRaiz(foto)) : null;
    g.save(); t.caixa(M, fy, fw, fh, 20); g.clip();
    g.fillStyle = C.cartao; g.fillRect(M, fy, fw, fh);
    if (img) g.drawImage(img, M, fy, fw, fh);
    else if (predio) {
      g.translate(M + fw / 2 - 48, fy + fh / 2 - 48); g.scale(4, 4); g.fillStyle = C.ganha;
      g.fill(new Path2D("M12 2 2 7v2h20V7L12 2Zm-7 9v7h3v-7H5Zm5.5 0v7h3v-7h-3ZM16 11v7h3v-7h-3ZM2 20v2h20v-2H2Z"));
    } else { g.fillStyle = C.ganha; g.font = `700 72px ${t.DISP}`; g.textAlign = "center"; g.fillText(iniciais(nome), M + fw / 2, fy + fh / 2 + 24); g.textAlign = "left"; }
    g.restore();
    const tx = M + fw + 32, tmax = W - M - tx, grande = nome.length <= 22;
    g.fillStyle = C.ink2; g.font = `600 24px ${t.BODY}`; g.fillText(rotulo, tx, fy + 28);
    g.fillStyle = "#ffffff"; g.font = `700 ${grande ? 68 : 58}px ${t.DISP}`;
    let y = t.quebra(nome, tx, fy + 90, tmax, grande ? 66 : 58, 3);
    g.fillStyle = C.ink2; g.font = `500 30px ${t.BODY}`; y = t.quebra(sub, tx, y + 2, tmax, 38, linhasSub);
    return { y: Math.max(y + 30, fy + fh + 62), temFoto: !!img };
  }
  // o valor grande, com o rótulo em cima
  function valorImagem(t, y, rotulo, valor, porMes = true) {
    const { g, M, C } = t;
    g.fillStyle = C.ink2; g.font = `600 28px ${t.BODY}`; g.fillText(rotulo, M, y);
    let tam = 150; g.font = `700 ${tam}px ${t.MONO}`;
    while (g.measureText(valor).width > t.W - 2 * M - (porMes ? 90 : 0) && tam > 80) { tam -= 4; g.font = `700 ${tam}px ${t.MONO}`; }
    if (porMes) t.comMes(valor, M - 4, y + 124, `700 ${tam}px ${t.MONO}`, 36, "#ffffff");
    else { g.fillStyle = "#ffffff"; g.fillText(valor, M - 4, y + 124); }
    return y + 144;
  }
  // a frase da posição e a régua dos quatro quartos, como na página: sempre no mesmo tom (verde-água), sem cor de bom
  // ou ruim. lugar: de 0 (o que menos custa) a 100 (o que mais custa)
  function reguaImagem(t, y, frase, lugar, verbo) {
    const { g, W, M, C } = t;
    const quarto = Math.min(3, Math.floor(lugar / 25)), larg = W - 2 * M;
    let tam = 34; g.font = `700 ${tam}px ${t.BODY}`;
    while (g.measureText(frase).width > larg && tam > 24) { tam -= 2; g.font = `700 ${tam}px ${t.BODY}`; }
    g.fillStyle = "#ffffff"; g.fillText(frase, M, y + 32);
    const ry = y + 50, alt = 16, vao = 8, seg = (larg - 3 * vao) / 4;
    for (let i = 0; i < 4; i++) {
      g.fillStyle = i === quarto ? C.regua : "rgba(201,215,224,.2)";
      t.caixa(M + i * (seg + vao), ry, seg, alt, alt / 2); g.fill();
    }
    const mx = M + (larg * lugar) / 100;
    g.fillStyle = C.fundo; g.beginPath(); g.arc(mx, ry + alt / 2, 15, 0, 7); g.fill();
    g.fillStyle = "#ffffff"; g.beginPath(); g.arc(mx, ry + alt / 2, 11, 0, 7); g.fill();
    g.fillStyle = C.regua; g.beginPath(); g.arc(mx, ry + alt / 2, 6, 0, 7); g.fill();
    g.fillStyle = C.ink2; g.font = `500 21px ${t.BODY}`;
    g.fillText(`← ${verbo[0]}`, M, ry + alt + 28);
    g.textAlign = "center"; g.fillText("mediana", M + larg / 2, ry + alt + 28); g.textAlign = "left";
    t.direita(`${verbo[1]} →`, W - M, ry + alt + 28);
    return y + 112;
  }
  // dois cartões lado a lado: [cor, rótulo, valor (null = "não publicados"; { texto } = essa frase no lugar do número), detalhe, com "/mês"?]
  function cartoesImagem(t, y, cartoes) {
    const { g, W, M, C } = t;
    const tw = (W - 2 * M - 24) / 2, th = 160;
    cartoes.forEach(([cor, rotulo, valor, detalhe, porMes = true], i) => {
      const x = M + i * (tw + 24);
      g.fillStyle = C.cartao; t.caixa(x, y, tw, th, 20); g.fill();
      t.bolinha(cor, x + 34, y + 38);
      g.fillStyle = C.ink2; g.font = `700 24px ${t.BODY}`; g.fillText(rotulo, x + 56, y + 47);
      if (valor === null || (valor && valor.texto)) { g.fillStyle = "#ffffff"; g.font = `600 36px ${t.BODY}`; g.fillText(valor === null ? "não publicados" : valor.texto, x + 24, y + 104); }
      else if (porMes) t.comMes(valor, x + 24, y + 106, `600 54px ${t.MONO}`, 25, "#ffffff");
      else { g.fillStyle = "#ffffff"; g.font = `600 54px ${t.MONO}`; g.fillText(valor, x + 24, y + 106); }
      g.fillStyle = C.ink2; g.font = `400 24px ${t.BODY}`;
      let d = detalhe;
      while (g.measureText(d).width > tw - 40 && d.length > 10) d = d.slice(0, -2);
      g.fillText(d === detalhe ? d : `${d.trim()}…`, x + 24, y + 142);
    });
    return y + th + 18;
  }
  // linhas com bolinha, nome e valor à direita (onde mais gasta, quanto recebeu no mês)
  function linhasImagem(t, y, titulo, linhas, alt = 40, cor) {
    const { g, W, M, C } = t;
    g.fillStyle = C.ink2; g.font = `700 22px ${t.BODY}`; g.fillText(titulo, M, y + 26);
    y += 26;
    for (const [nomeL, valor, porMes = true] of linhas) {
      y += alt;
      t.bolinha(cor || C.custa, M + 8, y - 8);
      g.fillStyle = "#e3ecf1"; g.font = `500 26px ${t.BODY}`;
      let nome = nomeL.replace(/\*$/, "");
      while (g.measureText(nome).width > W - 2 * M - 300 && nome.length > 10) nome = nome.slice(0, -2);
      g.fillText(nome === nomeL.replace(/\*$/, "") ? nome : `${nome.trim()}…`, M + 28, y);
      g.font = `500 26px ${t.BODY}`; const wMes = porMes ? g.measureText("/mês").width + 6 : 0;
      g.font = `600 30px ${t.MONO}`; const wV = g.measureText(valor).width;
      if (porMes) t.comMes(valor, W - M - wMes - wV, y, `600 30px ${t.MONO}`, 22, "#ffffff");
      else { g.fillStyle = "#ffffff"; g.fillText(valor, W - M - wV, y); }
    }
    return y + 26;
  }
  // rodapé: o endereço da própria página e de onde vêm os dados
  function rodapeImagem(t, chamada, caminho, fonte, credito) {
    const { g, W, H, M, C } = t;
    if (credito) { g.fillStyle = "rgba(201,215,224,.75)"; g.font = `400 16px ${t.BODY}`; t.direita(credito, W - M, H - 190); }
    const ry = H - 176;
    g.fillStyle = C.marca; g.fillRect(0, ry, W, H - ry);
    g.fillStyle = "rgba(8,22,31,.85)"; g.font = `700 24px ${t.BODY}`; g.fillText(chamada, M, ry + 46);
    // o domínio e o caminho da página, no mesmo tamanho (diminui até caber; sem caber, só o domínio)
    const dom = dominio(), larg = W - 2 * M;
    let tam = 58;
    const medir = () => { g.font = `700 ${tam}px ${t.DISP}`; return g.measureText(dom + (caminho || "")).width; };
    while (caminho && medir() > larg && tam > 34) tam -= 2;
    const cabe = !caminho || medir() <= larg;
    if (!cabe) tam = 58;
    g.font = `700 ${tam}px ${t.DISP}`; g.fillStyle = "#0b5a46"; g.fillText(dom, M, ry + 106);
    if (caminho && cabe) { const wd = g.measureText(dom).width; g.fillStyle = "#08161f"; g.fillText(caminho, M + wd, ry + 106); }
    g.fillStyle = "rgba(8,22,31,.85)"; g.font = `500 26px ${t.BODY}`; g.fillText(fonte, M, ry + 150);
  }
  // crédito da foto: o autor (sem o " from ..." do Commons), a licença e, se veio de lá, o Wikimedia Commons. As fotos do
  // TSE (candidatura) vêm do Portal de Dados Abertos do TSE
  const doCommons = (fc) => /wikimedia\.org/i.test(fc.u || "");
  const autorFoto = (fc) => (fc.a || (doCommons(fc) ? "autor no Wikimedia Commons" : "")).replace(/ from .*$/, "").trim();
  // na página: "Foto: autor (licença), recortada, via Wikimedia Commons." com o link da página da foto
  const notaCredito = (fc) => h("p", { class: "nota credito" }, "Foto: ", h("a", { href: fc.u, target: "_blank", rel: "noopener" }, fc.l ? `${autorFoto(fc)} (${fc.l})` : fc.a),
    fc.l ? `${fc.r ? ", recortada" : ""}${doCommons(fc) ? ", via Wikimedia Commons" : ""}.` : ".");
  const creditoFoto = (fc) => (fc ? (fc.l ? `Foto: ${autorFoto(fc).slice(0, 60)} (${fc.l})${doCommons(fc) ? ", Wikimedia Commons" : ""}` : `Foto: ${fc.a}`) : null);

  // ---------------------------------------------------------------- imagem de um político (no período escolhido)
  // Duas passadas: a primeira desenha com o espaço normal e mede onde o conteúdo termina. Se sobra espaço antes do
  // rodapé (imagem com poucas informações, como a de uma Câmara pequena), a segunda distribui a sobra entre os blocos
  // (até 80 px entre um e outro). desenhar(t) devolve onde o conteúdo termina; respiro(t) marca cada vão entre blocos.
  const respiro = (t) => { t.blocos++; return t.folga; };
  async function comFolga(desenhar) {
    const t1 = await novaTela();
    const fim = await desenhar(t1);
    const sobra = t1.H - 214 - fim;
    if (!t1.blocos || sobra < 30) return t1.png();
    const t2 = await novaTela();
    Object.assign(t2, { folga: Math.min(80, Math.floor(sobra / t1.blocos)), fixo: t1.fixo });
    await desenhar(t2);
    return t2.png();
  }
  async function imagemPessoa(p, k) {
    const r = resumo(p, k), pos = posicao(p, k);
    if (!r) return null;
    return comFolga(async (t) => {
    const { g, W, H, M, C } = t;
    const cab = await cabecaImagem(t, {
      foto: p.f, nome: p.n, sub: `${p.g} · ${partidoUF(p)}`, linhasSub: p.k === "e" || p.k === "j" || soBolso(p) ? 3 : 2,
      rotulo: { e: "CONTRACHEQUE DO CARGO", j: "DOIS CARGOS, SOMADOS", p: "CONTRACHEQUE DO CARGO", g: "CONTRACHEQUE DO CARGO" }[p.k] || "CONTRACHEQUE DO MANDATO",
    });
    let y = valorImagem(t, cab.y + respiro(t), `${semBolso(p, k) ? (r.cm ? `${gastosNome(p).toUpperCase()} POR MÊS` : "VAI PARA O BOLSO POR MÊS") : leiG(p) ? "SALÁRIO DO CARGO POR MÊS" : soRecebe(p, k, r) ? "QUANTO RECEBE POR MÊS" : "CUSTO POR MÊS"} · ${nomePeriodo(k, true).toUpperCase()}`, semBolso(p, k) ? (r.cm ? reais(r.tm) : "—") : custoTxt(r), !!semBolso(p, k) || r.inc.g !== 2);
    // a barra dividida: o que vai para o bolso e os gastos, como no topo da página
    if (!soBolso(p) && r.tm > 0 && r.inc.g !== 2 && r.inc.c !== 2) {
      const larg = W - 2 * M, wg = r.cm > 0 ? Math.max(12, Math.min(larg - 12, (larg * r.gm) / r.tm)) : larg;
      g.fillStyle = C.ganha; t.caixa(M, y + 2, wg - (r.cm > 0 ? 4 : 0), 14, 5); g.fill();
      if (r.cm > 0) { g.fillStyle = C.custa; t.caixa(M + wg + 4, y + 2, larg - wg - 4, 14, 5); g.fill(); }
      y += 30;
    }
    if (pos) {
      const igual = empatado(pos);
      const gp = plural(pos.g || grupo(p));
      const frase = igual ? `${recebeSo(p, k) ? "Recebe" : "Custa"} o mesmo que ${pos.iguais} dos outros ${pos.n - 1} ${gp}`
        : p.k === "p" ? (pos.pos === 1 ? "Quem mais recebe na Prefeitura" : acimaDaMediana(pos) ? `Recebe mais que ${pos.pct}% da Prefeitura` : `Recebe menos que ${pos.pctMais}% da Prefeitura`)
        : p.k === "g" || recebeSo(p, k) ? (pos.pos === 1 ? `Quem mais recebe entre os ${gp}` : pos.pos === pos.n ? `Quem menos recebe entre os ${gp}` : acimaDaMediana(pos) ? `Recebe mais que ${pos.pct}% dos ${gp}` : `Recebe menos que ${pos.pctMais}% dos ${gp}`)
        : pos.pos === 1 ? `O maior custo entre os ${gp}` : pos.pos === pos.n ? `O menor custo entre os ${gp}`
        : acimaDaMediana(pos) ? `Custa mais que ${pos.pct}% dos ${gp}` : `Custa menos que ${pos.pctMais}% dos ${gp}`;
      const lugar = pos.n > 1 ? (1 - (pos.pos - 1 + (igual ? pos.iguais / 2 : 0)) / (pos.n - 1)) * 100 : 50;
      y = reguaImagem(t, y + respiro(t), frase, lugar, recebeSo(p, k) ? ["menos recebem", "mais recebem"] : ["menos custam", "mais custam"]);
    } else y += 4;
    // as duas partes do custo dele; vereador de Câmara que não publica a verba (ou publicou incompleta, e ela ficou de
    // fora): "não publicados", não R$ 0
    const cid = legisl(p) ? cidadeDe(p) || {} : {};
    const semVerba = legisl(p) && (gastosNaoLidos(p, k) || !!cid.sem_verba), semMes = semMesDeGasto(p, k);
    y = cartoesImagem(t, y + respiro(t), [
      [C.ganha, "VAI PARA O BOLSO", semBolso(p, k) ? { texto: "—" } : r.inc.g === 2 ? { texto: INC } : reais(r.gm), semContracheque(p, k) ? "sem o contracheque" : semBolso(p, k) ? "folha incompleta" : mediaAteTxt(p, r, "g") || (r.inc.g === 2 || emSalariosMinimos(p, k, "g") === null ? "" : `${sm(emSalariosMinimos(p, k, "g"))} salários mínimos`)],
      [C.custa, gastosNome(p).toUpperCase(), (soBolso(p) && p.k !== "t") ? null : r.inc.c === 2 ? { texto: INC } : semViagem(p, k) ? { texto: "—" } : semVerba ? (cid.sem_verba ? { texto: "sem verba" } : aEspera(p, k) || r.c ? { texto: gastosTxt(p, k) } : null) : semMes || semBolso(p, k) && !r.cm ? { texto: "—" } : reais(r.cm),
        r.inc.c === 2 ? "os meses do período" : notaViagens(p, k) ? `sem viagens no Portal em ${listaE((p.vsr || []).filter((a) => k === "leg" || a === k))}` : mediaAteTxt(p, r, "c") ? mediaAteTxt(p, r, "c") : p.k === "p" ? "carro oficial, viagens, equipe" : p.k === "g" ? (temViagensG(p) ? "residência, carro" : "residência, carro, viagens") : p.k === "t" ? "à parte, fora do total" : semVerba ? (cid.sem_verba ? "a Câmara não tem verba de gabinete" : aEspera(p, k) ? "a fonte ainda não publicou" : (cid.verba_fora || []).length ? "publicação incompleta" : "não estão na fonte que lemos") : verbaAteAno(p, k) ? verbaAteAno(p, k).replace(/^A média da verba vai/, "média").replace(/\.$/, "") : semMes ? "sem mês de gasto no período" : gastosDetalhe(p)]]);
    // onde mais gasta: os 3 maiores tipos de gasto, por mês (menos, se não couber: a equipe e o aviso vêm embaixo, e o
    // rodapé começa em H - 176)
    const altEquipe = (r.em || r.inc.e === 2) && !equipeEmRevisao(p) ? 110 : legisl(p) && p.eq ? 92 : 0;
    // (na segunda passada, com mais espaço entre os blocos, vale o número de linhas da primeira: ver comFolga)
    const livre = H - 232 - y - altEquipe - 52;
    const linhaG = t.fixo.linhaG ?? (Math.floor(livre / 3) >= 40 ? 40 : Math.max(34, Math.floor(livre / 3)));
    const cabem = t.fixo.cabem ?? Math.max(0, Math.min(3, Math.floor(livre / linhaG)));
    Object.assign(t.fixo, { linhaG, cabem });
    const maiores = cabem ? maioresGastos(p, k, cabem) : [];
    if (maiores.length) y = linhasImagem(t, y + respiro(t), `${gastosNome(p).toUpperCase()}: ONDE MAIS GASTA`, maiores.map(([n, v]) => [n, reais(v)]), linhaG);
    // equipe: à parte (borda tracejada, fora da soma)
    if ((r.em || r.inc.e === 2) && !equipeEmRevisao(p)) {
      y += respiro(t);
      const eh = 110;
      g.strokeStyle = C.linha; g.lineWidth = 2; g.setLineDash([10, 8]); t.caixa(M + 1, y + 1, W - 2 * M - 2, eh - 2, 20); g.stroke(); g.setLineDash([]);
      t.bolinha(C.equipe, M + 34, y + 40);
      g.fillStyle = C.ink2; g.font = `700 24px ${t.BODY}`; g.fillText("À PARTE: EQUIPE DO GABINETE", M + 56, y + 49);
      g.fillStyle = C.ink2; g.font = `400 24px ${t.BODY}`;
      g.fillText(mediaAteTxt(p, r, "e") ? `Assessores · ${mediaAteTxt(p, r, "e")}${casaBase(p) === "s" ? " (estimativa)" : ""}` : `${r.pessoas ? pessoasTxt(r.pessoas) : "Assessores"}${r.porPessoa ? ` · ${reais(r.porPessoa)} por pessoa` : ""}${casaBase(p) === "s" ? " (estimativa)" : ""}`, M + 24, y + 88);
      g.font = `500 24px ${t.BODY}`; const wMes = g.measureText("/mês").width + 6;
      if (r.inc.e === 2) { g.fillStyle = "#ffffff"; g.font = `600 30px ${t.BODY}`; t.direita(INC, W - M - 24, y + 57); }
      else {
        g.font = `600 48px ${t.MONO}`; const wValor = g.measureText(reais(r.em)).width;
        t.comMes(reais(r.em), W - M - 24 - wMes - wValor, y + 66, `600 48px ${t.MONO}`, 24, "#ffffff");
      }
      y += eh;
    } else if (legisl(p) && p.eq) {
      y += respiro(t);
      const eh = 92;
      g.strokeStyle = C.linha; g.lineWidth = 2; g.setLineDash([10, 8]); t.caixa(M + 1, y + 1, W - 2 * M - 2, eh - 2, 20); g.stroke(); g.setLineDash([]);
      t.bolinha(C.equipe, M + 34, y + 46);
      g.fillStyle = C.ink2; g.font = `700 24px ${t.BODY}`; g.fillText("À PARTE: EQUIPE DO GABINETE", M + 56, y + 55);
      g.fillStyle = "#ffffff"; g.font = `600 30px ${t.MONO}`; t.direita(pessoasTxt(p.eq.n), W - M - 24, y + 57);
      y += eh;
    }
    const aviso = legisl(p) ? avisoVereador(p)
      : p.k === "p" ? "A Prefeitura publica só o que cada um recebe, não os gastos por pessoa."
      : p.k === "t" ? "Valores brutos, antes do abate-teto e dos descontos; diárias à parte."
      : leiG(p) ? `O valor por mês é ${mediaLei(p, k) ? "a média dos subsídios" : "o subsídio"}; no mês a mês, só os dias no cargo. ${p.af ? "A folha ainda não saiu." : "A folha não é aberta."}`
      : p.k === "g" ? "O Estado publica só o que cada um recebe, não os gastos por pessoa."
      : p.k === "j" ? "Soma dos dois cargos, sem contar o salário duas vezes."
      : p.tp === "pr" ? "O avião presidencial e a estrutura da Presidência não entram na conta."
      : p.k === "e" ? `${r.cats.jetons ? `O bolso inclui ${reais(porMes(r, "jetons"))} por mês de jetons. ` : ""}Voos da FAB não têm custo publicado.` : null;
    if (aviso) { g.fillStyle = C.ink2; g.font = `400 22px ${t.BODY}`; g.fillText(aviso, M, Math.min(y + 34, H - 196)); }
    rodapeImagem(t, "VEJA O MÊS A MÊS E A FONTE DE CADA NÚMERO EM", `/${caminhoDe(p)}`, `Tudo com dados abertos oficiais ${fonteDados(p)}`, cab.temFoto ? creditoFoto(p.fc) : null);
    return aviso ? Math.min(y + 34, H - 196) : y;
    });
  }

  // o salário mínimo para o valor em vigor hoje (o do governador): o do ano de hoje em Brasília; sem ele, o último que houver (não o anoAtual(), que
  // vem do último mês dos dados e só vira quando a Câmara e o Senado publicam janeiro)
  const smDeHoje = () => { const s = meta().salario_minimo; return s[hojeBR().slice(0, 4)] || s[Object.keys(s).sort().pop()]; };
  // ---------------------------------------------------------------- imagem de um governador
  async function imagemGov(e) {
    return comFolga(async (t) => {
    const { g, M, H, C } = t;
    const fem = govFem(e), p = posGov(e), R = rankingGov("v"), med = mediana(GOV.e.map((x) => x.v[0]));
    const smAtual = smDeHoje();
    const cab = await cabecaImagem(t, { foto: e.gov.f, nome: e.gov.n, rotulo: `GOVERNO ${deUF(e.uf).toUpperCase()}`, sub: `${tituloGov(e)} ${deUF(e.uf)}${e.gov.pt ? ` · ${e.gov.pt}` : ""}` });
    let y = valorImagem(t, cab.y + respiro(t), `${e.recebe ? "SUBSÍDIO DO CARGO" : `SALÁRIO ${fem ? "DA GOVERNADORA" : "DO GOVERNADOR"}`} · BRUTO${e.v[2] === "imprensa" ? `, VALOR DE ${fmtMes(e.v[1])}` : desdeValor(e, "gov", e.v) ? `, DESDE ${fmtMes(desdeValor(e, "gov", e.v))}` : ""}`.toUpperCase(), reaisC(e.v[0]));
    const frase = p.pos === 1 ? "O maior salário de governador do país" : p.pos === p.n ? "O menor salário de governador do país" : `O ${p.pos}º maior salário de governador entre os 27 estados`;
    y = reguaImagem(t, y + respiro(t), frase, p.n > 1 ? (1 - (p.pos - 1) / (p.n - 1)) * 100 : 50, ["menores salários", "maiores salários"]);
    const pop = podeComparar({ e }) ? acimaDeQuemTrabalha(e.v[0] / smAtual) : null; // quem recebe outra coisa (e.recebe): nada de "mais que X%" sobre o valor do cargo
    y = cartoesImagem(t, y + respiro(t), [
      [C.ganha, "EM SALÁRIOS MÍNIMOS", num(e.v[0] / smAtual, 1), pop !== null ? `mais que ${pctPop(pop)} de quem trabalha` : `salários mínimos de ${reais(smAtual)}`, false],
      e.vv ? [C.regua, e.vice && e.vice.fem ? "VICE-GOVERNADORA" : "VICE-GOVERNADOR", reais(e.vv[0]), e.vice ? `${e.vice.n}${e.vice.pt ? ` (${e.vice.pt})` : ""}` : "cargo vago hoje"]
        : [C.regua, "MEDIANA DOS 27 ESTADOS", reais(med), `o maior: ${ESTADOS[R[0].uf]}`]]);
    // o que recebeu de fato no último mês da folha (onde a folha do Estado abre para o robô)
    const ls = (e.m || []).filter((x) => x[1] === "gov");
    if (ls.length) {
      const ult = Math.max(...ls.map((x) => x[0])), doMes = ls.filter((x) => x[0] === ult);
      y = linhasImagem(t, y + respiro(t), `PELA FOLHA DE PAGAMENTO ${deUF(e.uf).toUpperCase()}`, doMes.map((x) => [`${e.oc[x[2]] ? e.oc[x[2]].n : e.gov.n} recebeu em ${fmtMes(ult)}`, reaisC(x[3]), false]), 40, C.ganha);
    }
    if (e.recebe) {
      g.fillStyle = C.ink2; g.font = `400 24px ${t.BODY}`;
      y = t.quebra(`${e.recebe.texto}.`, M, Math.min(y + 40, H - 240), t.W - 2 * M, 32, 2);
    }
    const fonte = { lei: "Fonte: lei estadual que fixa o subsídio", folha: "Fonte: folha de pagamento do Estado", tabela: "Fonte: tabela oficial de remuneração do Estado",
      calculado: "Fonte: cálculo nosso a partir da lei estadual", imprensa: "Fonte: valor informado pela imprensa" }[e.v[2]] || "Fonte: lei e folha de pagamento do Estado";
    rodapeImagem(t, ls.length ? "VEJA A LEI, O MÊS A MÊS E OS OUTROS 26 ESTADOS EM" : "VEJA A LEI, A HISTÓRIA DO VALOR E OS OUTROS 26 ESTADOS EM", urlGov(e.uf), fonte, cab.temFoto ? creditoFoto(e.gov.fc) : null);
    return y;
    });
  }

  // ---------------------------------------------------------------- imagem de uma Câmara Municipal
  async function imagemCidade(c) {
    if (!temCusto(c)) return null;
    return comFolga(async (t) => {
    const { C } = t;
    const cp = comparacaoCidade(c);
    const cab = await cabecaImagem(t, { predio: true, nome: `${c.n} (${c.uf})`, rotulo: "CÂMARA MUNICIPAL", sub: `${num(c.pop, 0)} habitantes${c.nv ? ` · ${c.nv} vereadores` : ""}${c.cap ? " · capital" : ""}` });
    let y = valorImagem(t, cab.y + respiro(t), `CUSTO DA CÂMARA POR MÊS · ${c.ano}`, compacto(c.custo / 12));
    if (cp.pct !== null) {
      const frase = `Por habitante, custa ${cp.pctMais < 50 ? `mais que ${cp.pct}%` : `menos que ${cp.pctMais}%`} das cidades do mesmo tamanho`;
      y = reguaImagem(t, y + respiro(t), frase, cp.lugar, ["custam menos", "custam mais"]);
    } else y += 4;
    y = cartoesImagem(t, y + respiro(t), [
      [C.custa, "POR HABITANTE", reaisC(porHabMes(c)), cp.med ? `mediana: ${reaisC(cp.med)}` : "por mês"],
      ...(c.nv ? [[C.regua, "CÂMARA POR VEREADOR", compacto(c.custo / 12 / c.nv), `o gasto todo ÷ ${c.nv}; não é o salário`]] : [])]);
    // o salário do vereador e, embaixo, o salário médio da cidade (IBGE), cada um com o seu ano. Sem o salário de verdade
    // (fora das capitais com vereador por vereador), só o teto, sem o salário médio ao lado
    const anoSm = (CID.meta || {}).salario_medio_ano, real = salarioReal(c);
    y = linhasImagem(t, y + respiro(t), real ? (c.sm > 0 ? "SALÁRIO DO VEREADOR E SALÁRIO MÉDIO DA CIDADE" : "SALÁRIO DE CADA VEREADOR") : "TETO DO SALÁRIO DE UM VEREADOR DAQUI", [
      real ? (real.tribunal ? [`vereador, valor típico (folha enviada ao ${real.tribunal})`, reais(real.v)] : real.folha ? ["vereador, mediana de 2025 (folha da Câmara)", reais(real.v)] : [`subsídio de cada vereador, desde ${fmtMes(real.desde)}`, reaisC(real.v)])
        : ["no máximo, pela Constituição (o salário pode ser menor)", reais(tetoVereador(c.pop))],
      real && c.sm > 0 ? [`salário médio na cidade em ${anoSm} (IBGE)`, reais(c.sm)] : null].filter(Boolean), 40, C.ganha);
    rodapeImagem(t, "VEJA OS DETALHES E COMPARE COM OUTRAS CIDADES EM", urlCidade(c), `Dados abertos: ${listaE(["Tesouro Nacional (Siconfi)", "TSE", real ? real.tribunal || "Câmara Municipal" : null, real && c.sm > 0 ? "IBGE" : null].filter(Boolean))}`);
    return y;
    });
  }
  const arquivoNome = (nome) => `contas-do-poder-${semAcento(nome).replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}.png`;

  // ------------------------------------------------------------------ compartilhar a imagem
  // "Compartilhar" (o botão fixo no canto da tela, no celular; o cartão ao lado dos números, no computador) abre uma
  // janela com a imagem: a pessoa vê o que vai mandar e escolhe enviar (o menu do aparelho: WhatsApp, Telegram...),
  // copiar (para colar no WhatsApp Web) ou baixar. A imagem é feita logo depois que a página aparece, quando o navegador
  // está livre: o toque em "Enviar imagem" não espera (o celular só abre o menu de compartilhar dentro do próprio toque).
  // spec: { chave, gerar, arquivo, alt, legenda, textoZap, medir: {conteudo, ...} }
  const imagens = new Map(), prontas = new Map();
  const ocioso = (fn) => ("requestIdleCallback" in window ? requestIdleCallback(fn, { timeout: 1500 }) : setTimeout(fn, 400));
  function obterImagem(spec) {
    if (!imagens.has(spec.chave)) {
      const pr = new Promise((ok) => ocioso(ok)).then(spec.gerar).then((blob) => {
        const a = { blob, url: blob ? URL.createObjectURL(blob) : null };
        prontas.set(spec.chave, a);
        return a;
      });
      pr.catch(() => imagens.delete(spec.chave));
      imagens.set(spec.chave, pr);
      // guarda só as últimas 8 imagens
      while (imagens.size > 8) {
        const velha = imagens.keys().next().value;
        const a = prontas.get(velha);
        if (a && a.url) URL.revokeObjectURL(a.url);
        imagens.delete(velha); prontas.delete(velha);
      }
    }
    return imagens.get(spec.chave);
  }
  const podeCopiarImagem = () => !!(navigator.clipboard && navigator.clipboard.write && window.ClipboardItem);
  const podeEnviarArquivo = () => { try { return !!(navigator.canShare && navigator.canShare({ files: [new File([""], "x.png", { type: "image/png" })] })); } catch (e) { return false; } };
  const noCelular = () => matchMedia("(pointer: coarse)").matches;
  // no iPhone vai só a imagem: com texto junto, o WhatsApp do iPhone nem sempre manda os dois (o endereço da página já
  // está na imagem)
  const ehIOS = () => /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const medirComp = (spec, metodo, onde) => evento("compartilhar", { metodo, onde, ...spec.medir });
  // abre o menu do aparelho com a imagem (precisa estar pronta: chamado dentro do toque)
  function enviarArquivo(spec, a, onde, falhou) {
    const arquivo = new File([a.blob], spec.arquivo, { type: "image/png" });
    const dados = { files: [arquivo] };
    if (spec.legenda && !ehIOS()) dados.text = spec.legenda;
    navigator.share(dados).then(() => medirComp(spec, "enviar_imagem", onde), (e) => { if (e.name !== "AbortError" && falhou) falhou(e); });
  }
  // "Compartilhar" sempre abre a imagem primeiro (a pessoa vê o que vai mandar); lá ficam enviar, copiar e baixar
  function compartilharImagem(spec, onde) {
    evento("abrir_compartilhar", { onde, ...spec.medir });
    janelaImagem(spec, onde);
  }
  // os botões da imagem pronta: no celular, enviar primeiro; no computador, copiar primeiro
  function acoesImagem(spec, a, retorno, onde) {
    const enviar = podeEnviarArquivo() ? () => enviarArquivo(spec, a, onde, () => { retorno.textContent = "Não deu para abrir o menu de compartilhar. Copie ou baixe a imagem."; }) : null;
    const copiar = podeCopiarImagem() ? () => {
      // sem await antes do write: o Safari só deixa copiar dentro do clique
      navigator.clipboard.write([new ClipboardItem({ "image/png": a.blob })]).then(() => {
        medirComp(spec, "copiar_imagem", onde);
        retorno.textContent = noCelular() ? "Imagem copiada. Abra a conversa e cole." : "Imagem copiada. Abra a conversa (no WhatsApp Web, por exemplo) e cole com Ctrl+V ou ⌘+V.";
      }, () => {
        retorno.textContent = noCelular() ? "Não deu para copiar. Toque e segure a imagem para copiar ou salvar." : "O navegador não deixou copiar a imagem. Use “Baixar imagem”.";
      });
    } : null;
    const baixar = () => {
      const l = h("a", { href: a.url, download: spec.arquivo });
      document.body.append(l); l.click(); l.remove();
      medirComp(spec, "baixar_imagem", onde);
      retorno.textContent = "Imagem salva. Agora é só anexar na conversa.";
    };
    const ordem = noCelular() ? [["Enviar imagem…", enviar], ["Baixar imagem", baixar], ["Copiar imagem", copiar]]
      : [["Copiar imagem", copiar], ["Baixar imagem", baixar], ["Enviar…", enviar]];
    return ordem.filter(([, f]) => f).map(([rotulo, f], i) => h("button", { type: "button", class: `botao${i ? " botao--leve" : ""}`, onclick: f }, rotulo));
  }
  const dicaImagem = () => (noCelular()
    ? (podeEnviarArquivo() ? "Toque em “Enviar imagem” e escolha o WhatsApp (ou outro aplicativo). Ou toque e segure a imagem para salvar." : "Toque e segure a imagem para salvar ou compartilhar.")
    : "Copie e cole na conversa do WhatsApp Web, do Telegram ou num e-mail. Ou baixe para anexar.");
  // o resumo em texto, para quem prefere: WhatsApp, copiar o texto e copiar o link
  // aberto (computador, onde há espaço): com o título "Texto"; fechado (celular): dobrado em "Prefere mandar em texto?"
  function opcoesTexto(spec, onde, link, aberto) {
    const retorno = h("p", { class: "compartilhar-img__retorno", role: "status" });
    return h(aberto ? "div" : "details", { class: `texto-zap${aberto ? " janela-img__grupo" : ""}` },
      aberto ? h("h3", null, "Texto") : h("summary", null, "Prefere mandar em texto?"),
      h("p", { class: "pequeno discreto" }, "O mesmo resumo em texto, com o link para ver mais detalhes."),
      h("div", { class: "acoes" },
        h("a", { class: "botao botao--zap", href: `https://wa.me/?text=${encodeURIComponent(spec.textoZap)}`, target: "_blank", rel: "noopener", onclick: () => medirComp(spec, "whatsapp", onde) }, "Mandar no WhatsApp"),
        h("button", { type: "button", class: "botao botao--leve", onclick: () => { medirComp(spec, "copiar_texto", onde); copiarTexto(spec.textoZap, retorno, "Texto copiado. É só colar."); } }, "Copiar texto"),
        link ? h("button", { type: "button", class: "botao botao--leve", onclick: () => { medirComp(spec, "copiar_link", onde); copiarTexto(link, retorno, "Link copiado."); } }, "Copiar link") : null),
      retorno);
  }
  // a imagem grande, sozinha, do tamanho da tela (toque na imagem da seção "Mande a imagem..." ou da janela de
  // compartilhar); fecha com o ×, com Esc ou tocando em qualquer lugar
  let zoom = null;
  function ampliarImagem(url, alt) {
    if (!zoom) {
      zoom = h("dialog", { class: "zoom-img", "aria-label": "Imagem ampliada" });
      zoom.addEventListener("click", () => zoom.close());
      document.body.append(zoom);
    }
    zoom.textContent = "";
    add(zoom, h("button", { type: "button", class: "fechar zoom-img__fechar", "aria-label": "Fechar" }, "×"),
      h("img", { src: url, alt, width: 1080, height: 1350 }));
    if (zoom.showModal) zoom.showModal(); else zoom.setAttribute("open", "");
  }
  // o quadro da imagem, que amplia quando a imagem está pronta
  function quadroImagem(spec) {
    const img = h("img", { class: "compartilhar-img__previa", alt: spec.alt, width: 1080, height: 1350 });
    const quadro = h("button", { type: "button", class: "compartilhar-img__quadro carregando", disabled: true, "aria-label": `Ver a imagem maior: ${spec.alt}` },
      img, h("span", { class: "compartilhar-img__lupa", "aria-hidden": "true" }, "Ampliar"));
    const pronta = (a) => { img.src = a.url; quadro.classList.remove("carregando"); quadro.disabled = false; quadro.onclick = () => ampliarImagem(a.url, spec.alt); };
    return { quadro, pronta };
  }
  // janela com a imagem (computador, ou celular sem "enviar arquivo")
  let janela = null;
  function janelaImagem(spec, onde) {
    if (!janela) {
      janela = h("dialog", { class: "janela-img", "aria-labelledby": "janela-img-titulo" });
      janela.addEventListener("click", (e) => { if (e.target === janela) janela.close(); });
      document.body.append(janela);
    }
    janela.textContent = "";
    const retorno = h("p", { class: "compartilhar-img__retorno", role: "status" });
    const { quadro, pronta } = quadroImagem(spec);
    const botoes = h("div", { class: "acoes" });
    add(janela, h("div", { class: "janela-img__corpo" },
      h("div", { class: "guia__topo" }, h("h2", { id: "janela-img-titulo", class: "h3" }, "Compartilhar"),
        h("button", { type: "button", class: "fechar", "aria-label": "Fechar", onclick: () => janela.close() }, "×")),
      // no computador, a imagem grande à esquerda e, à direita, a imagem e o texto; no celular, um embaixo do outro
      h("div", { class: "janela-img__grade" }, quadro,
        h("div", { class: "janela-img__lado" },
          h("div", { class: "janela-img__grupo" }, noCelular() ? null : h("h3", null, "Imagem"), h("p", { class: "pequeno discreto" }, dicaImagem()), botoes, retorno),
          spec.textoZap ? opcoesTexto(spec, onde, spec.link, !noCelular()) : null))));
    if (janela.showModal) janela.showModal(); else janela.setAttribute("open", "");
    obterImagem(spec).then((a) => {
      if (!a.blob) { retorno.textContent = "Não deu para gerar a imagem neste navegador."; return; }
      pronta(a);
      add(botoes, acoesImagem(spec, a, retorno, onde));
    }, () => { retorno.textContent = "Não deu para gerar a imagem neste navegador."; });
  }
  // O convite para compartilhar vem depois dos números principais (a pessoa lê primeiro) e antes dos detalhes (o mês a
  // mês): a prévia da imagem, uma frase e o botão, num bloco discreto.
  function blocoCompartilhar(spec, onde, convite, comTexto) {
    if (!spec) return null;
    const temImg = !!spec.gerar;
    const abrir = () => compartilharImagem(spec, onde);
    let previa = null;
    if (temImg) {
      previa = h("span", { class: "compartilhar-bloco__previa carregando", "aria-hidden": "true", onclick: abrir });
      obterImagem(spec).then((a) => { if (a.url) { previa.classList.remove("carregando"); previa.append(h("img", { src: a.url, alt: "" })); } }, () => {});
    }
    // o texto, na mesma caixa e em letra menor: WhatsApp, copiar o texto, copiar o link
    let texto = null;
    if (comTexto && spec.textoZap) {
      const retorno = h("span", { class: "compartilhar-bloco__retorno", role: "status" });
      texto = h("p", { class: "compartilhar-bloco__links" }, temImg ? "Ou em texto: " : "Em texto: ",
        h("a", { href: `https://wa.me/?text=${encodeURIComponent(spec.textoZap)}`, target: "_blank", rel: "noopener", onclick: () => medirComp(spec, "whatsapp", onde) }, "mandar no WhatsApp"),
        " · ", h("button", { type: "button", class: "link-botao", onclick: () => { medirComp(spec, "copiar_texto", onde); copiarTexto(spec.textoZap, retorno, "Texto copiado. É só colar."); } }, "copiar texto"),
        spec.link ? [" · ", h("button", { type: "button", class: "link-botao", onclick: () => { medirComp(spec, "copiar_link", onde); copiarTexto(spec.link, retorno, "Link copiado."); } }, "copiar link")] : null,
        " ", retorno);
    }
    return h("div", { class: `compartilhar-bloco${temImg ? "" : " compartilhar-bloco--so-texto"}` },
      previa,
      h("div", { class: "compartilhar-bloco__texto" }, h("strong", null, convite),
        temImg ? h("span", null, "Uma imagem pronta para o WhatsApp, com o endereço desta página e a fonte dos dados.") : null),
      temImg ? h("button", { type: "button", class: "botao", onclick: abrir }, "Compartilhar imagem") : null,
      texto);
  }
  // O botão "Compartilhar" do alto da página (dentro do cartão do número): no celular abre o menu do aparelho com o mesmo texto de
  // "Copiar texto"; no computador copia o link. A imagem (janela com enviar, copiar e baixar) fica a um toque, pelo "Enviar a imagem".
  function botaoCompartilhar(spec, onde) {
    if (!spec) return null;
    const retorno = h("span", { class: "compartilhar-rapido__retorno", role: "status" });
    const copiarLink = () => {
      medirComp(spec, spec.link ? "copiar_link" : "copiar_texto", onde);
      copiarTexto(spec.link || spec.textoZap, retorno, spec.link ? "Link copiado." : "Texto copiado. É só colar.");
    };
    const aoClicar = () => {
      evento("abrir_compartilhar", { onde, ...spec.medir });
      if (noCelular() && navigator.share && spec.textoZap) {
        navigator.share({ text: spec.textoZap }).then(() => medirComp(spec, "enviar_texto", onde), (e) => { if (e.name !== "AbortError") copiarLink(); });
        return;
      }
      copiarLink();
    };
    return h("div", { class: "compartilhar-rapido" },
      h("button", { type: "button", class: "botao botao--leve compartilhar-rapido__botao", onclick: aoClicar }, "Compartilhar"),
      spec.gerar ? h("button", { type: "button", class: "link-botao pequeno", onclick: () => compartilharImagem(spec, onde + "_imagem") }, "Enviar a imagem") : null,
      retorno);
  }
  // Cidade sem o gasto informado (sem imagem): o texto para compartilhar, no fim do cartão. As outras cidades e os
  // governadores têm a seção "Mande a imagem para quem você quiser" depois do cartão (secCompartilhar)
  const fimCompartilhar = (spec) => (spec && !spec.gerar ? blocoCompartilhar(spec, "fim", "Compartilhe estes números", true) : null);
  // No celular, o botão "Compartilhar" fixo no canto de baixo da tela aparece depois que a pessoa passa pelos números
  // principais (marco) e some enquanto o convite ou a seção da imagem estão na tela. No computador ele não aparece
  // (estilo.css).
  let flutuante = null;
  function botaoFlutuante(spec, marco) {
    if (!flutuante) {
      const icone = s("svg", { viewBox: "0 0 24 24", width: "22", height: "22", "aria-hidden": "true" });
      icone.append(s("path", { d: "M12 15V3m-4.5 4.5L12 3l4.5 4.5M6 11H5v9a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1v-9h-1", fill: "none", stroke: "currentColor", "stroke-width": "2", "stroke-linecap": "round", "stroke-linejoin": "round" }));
      flutuante = h("button", { type: "button", class: "compartilhar-flutuante", hidden: true, "aria-label": "Compartilhar a imagem desta página" }, icone, h("span", null, "Compartilhar"));
      document.body.append(flutuante);
    }
    flutuante.hidden = true;
    document.body.classList.toggle("com-flutuante", !!spec);
    if (!spec) return;
    flutuante.onclick = () => compartilharImagem(spec, "flutuante");
    const m = marco && document.querySelector(marco);
    if (!m || !("IntersectionObserver" in window)) { flutuante.hidden = false; return; }
    const alvos = [...document.querySelectorAll("#app .compartilhar-bloco, #app #resumo")];
    const vistos = new Set();
    let passou = false;
    const obs = new IntersectionObserver((es) => {
      for (const e of es) {
        if (e.target === m) passou = !e.isIntersecting && e.boundingClientRect.top < 0;
        else if (e.isIntersecting) vistos.add(e.target); else vistos.delete(e.target);
      }
      flutuante.hidden = !passou || vistos.size > 0;
    });
    [m, ...alvos].forEach((a) => obs.observe(a));
    observadores.push(obs);
  }
  // o que cada página compartilha
  function specPessoa(p, k) {
    const r = resumo(p, k);
    if (!r) return null;
    const link = linkDe(p, k);
    return { chave: `p:${p.id}~${k}`, gerar: () => imagemPessoa(p, k), arquivo: arquivoNome(p.n), link,
      alt: semBolso(p, k) ? `Resumo de ${p.n} ${nomePeriodo(k, false)}: sem a média do que vai para o bolso` : `Resumo de ${p.n}: ${leiG(p) ? "salário do cargo de" : soRecebe(p, k, r) ? "recebe" : "custo de"} ${porMesTxt(custoTxt(r))} ${nomePeriodo(k, false)}`,
      legenda: link ? `Mais detalhes e a fonte de cada número: ${link}` : undefined, textoZap: textoCompartilhar(p, k),
      medir: { conteudo: "parlamentar", parlamentar: p.n, casa: casaTxt(p) } };
  }
  function specGov(e) {
    const link = endereco() ? `${origem()}${urlGov(e.uf)}` : "";
    return { chave: `g:${e.uf}`, gerar: () => imagemGov(e), arquivo: arquivoNome(`${tituloGov(e)} ${e.uf} ${e.gov.n}`), link,
      alt: `${tituloGov(e)} ${deUF(e.uf)}: salário de ${reaisC(e.v[0])} por mês`,
      legenda: link ? `Mais detalhes e a fonte de cada número: ${link}` : undefined, textoZap: textoGov(e), medir: { conteudo: "governador", uf: e.uf } };
  }
  function specCidade(c) {
    if (!temCusto(c)) return null;
    const link = endereco() ? `${origem()}${urlCidade(c)}` : "";
    return { chave: `c:${c.cod}`, gerar: () => imagemCidade(c), arquivo: arquivoNome(`camara ${c.n} ${c.uf}`), link,
      alt: `Câmara Municipal ${deCidade(c)}: custo de ${compacto(c.custo / 12)} por mês`,
      legenda: link ? `Mais detalhes e a fonte de cada número: ${link}` : undefined, textoZap: textoCidade(c), medir: { conteudo: "cidade", cidade: c.n, uf: c.uf } };
  }
  async function copiarTexto(conteudo, retorno, msg) {
    try { await navigator.clipboard.writeText(conteudo); retorno.textContent = msg; }
    catch (e) {
      retorno.textContent = "";
      const campo = h("textarea", { readonly: true, rows: 4, "aria-label": "Texto para copiar" }, conteudo);
      retorno.append("Selecione e copie:", campo); campo.select();
    }
  }

  // ================================================================== seções com parlamentar escolhido
  // Quem tem dois cargos: mostra os cargos e deixa escolher "tudo junto" ou cada um separado
  function barraCargos(p, k) {
    const j = p.k === "j" ? p : p.j ? S.porId.get(p.j) : null;
    if (!j) return null;
    const exe = j.cg[0], par = j.cg[1];
    const sub = (c) => {
      if (c === exe) return c.x ? `no cargo desde ${fmtMes(c.de)}` : `de ${fmtMes(c.de)} a ${fmtMes(c.ate)}`;
      const estado = c.x ? "no cargo hoje" : exe.x ? "licenciado: está no ministério" : "fora do cargo hoje";
      return c.ex ? `${estado} · exerceu o mandato ${c.ex} ${c.ex === 1 ? "mês" : "meses"} desde 2023` : estado;
    };
    // custo dele por mês de cada visão, no período escolhido
    const custo = (id) => { const q = S.porId.get(id); const r = q && resumo(q, k); return r ? (r.inc.g === 2 ? INC : `${reais(r.tm)}/mês`) : `sem dados ${nomePeriodo(k, false)}`; };
    // quantos meses entram em cada média: os cargos costumam ser um depois do outro, então "tudo junto" é a média de
    // todos os meses (fica entre os dois valores), e não a soma; a soma, em totais do período, está em "Como a conta fecha"
    const nMeses = (id) => { const q = S.porId.get(id); const r = q && resumo(q, k); return r ? r.m : 0; };
    const mesesTxt = (n) => `${n} ${n === 1 ? "mês" : "meses"}`;
    const comMeses = (id, onde, texto) => (nMeses(id) ? `${mesesTxt(nMeses(id))} ${onde} · ${texto}` : texto);
    const opcoes = [
      [j.id, "Tudo junto", nMeses(j.id) ? `média dos ${mesesTxt(nMeses(j.id))} nos dois cargos, sem contar nada duas vezes` : "os dois cargos, sem contar nada duas vezes"],
      [exe.id, exe.g, comMeses(exe.id, "no ministério", sub(exe))],
      [par.id, par.g, comMeses(par.id, "no mandato", sub(par))]];
    const alvo = (id) => { const q = S.porId.get(id); return q ? urlPessoa(q, periodos(q).includes(k) ? k : null) : urlDe(id); };
    return h("nav", { class: "cargos", "aria-label": "Cargos desta pessoa" },
      h("p", { class: "rotulo" }, `${j.n} tem dois cargos. Veja juntos ou separados (custo por mês ${nomePeriodo(k, false)}):`),
      h("div", { class: "cargos__lista" }, opcoes.map(([id, titulo, texto]) => h("a", {
        class: "cargo-opcao", href: alvo(id), "aria-current": id === p.id ? "page" : null,
        onclick: () => { S.origem = "cargos"; evento("trocar_cargo", { para: id.split("-")[0], parlamentar: j.n }); },
      }, h("strong", null, titulo), h("span", { class: "cargo-opcao__valor" }, custo(id)), h("small", null, texto)))),
      contaDosCargos(j, k, p.k === "j"));
  }
  const maiuscula = (s) => s.charAt(0).toUpperCase() + s.slice(1);
  // Quantos meses de um período a pessoa passou em cada cargo (j.tr: [[de, até, "e" | "d" | "s"]])
  const proxMes = (m) => (m % 100 === 12 ? (Math.floor(m / 100) + 1) * 100 + 1 : m + 1);
  function mesesPorCargo(j, k) {
    const n = { e: 0, par: 0 };
    for (const [a, b, c] of j.tr || []) for (let m = a; m <= b; m = proxMes(m)) if (k === "leg" || Math.floor(m / 100) === Number(k)) n[c === "e" ? "e" : "par"]++;
    return n;
  }
  // "Por que tudo junto não é a soma?": as três visões lado a lado, linha por linha, e a explicação
  // "Como a conta fecha": as três visões lado a lado, em totais do período (assim ministro + parlamentar = tudo junto).
  // Cada cargo separado só tem o que a pessoa recebeu naquele cargo: o salário pago pelo Congresso nos meses como
  // ministro fica no ministro, e não aparece de novo no deputado/senador.
  function contaDosCargos(j, k, aberto) {
    const [exe, par] = j.cg.map((c) => S.porId.get(c.id));
    // cabeçalho curto (o nome completo de cada cargo já está nos cartões de cima), para caber no celular
    const cols = [[exe, "No ministério", j.cg[0].g], [par, "No mandato", j.cg[1].g], [j, "Tudo junto", "os dois cargos"]].map(([q, nome, longo]) => ({ nome, longo, r: q ? resumo(q, k) : null }));
    if (!cols[2].r) return null;
    const cats = [...ORDEM_GANHA, ...ORDEM_CUSTA].filter((c) => cols.some((x) => x.r && x.r.cats[c]));
    // com a equipe do Senado em revisão, o quadro não mostra o valor dela (a linha e a frase): o aviso fica no lugar
    const rev = equipeEmRevisao(j), temEquipe = cols.some((x) => x.r && x.r.e);
    const total = (x, f) => (x.r && Math.abs(f(x.r)) >= 0.5 ? reais(f(x.r)) : "R$ 0");
    const linhas = [
      ...cats.map((c) => [nomeCat(c).replace(/ \(.*\)$/, ""), (r) => r.cats[c] || 0]),
      ["Custo total no período", (r) => r.g + r.c, "total"],
      ["Meses no cargo", null, "meses"],
      ["Custo por mês (média)", (r) => r.tm, "media"],
      ...(temEquipe && !rev ? [["À parte: equipe do gabinete", (r) => r.e]] : []),
    ];
    const n = mesesPorCargo(j, k);
    const cargoPar = j.cg[1].g.toLowerCase(), casaPar = S.porId.get(j.cg[1].id) && S.porId.get(j.cg[1].id).k === "s" ? "o Senado" : "a Câmara";
    const quando = maiuscula(nomePeriodo(k, false));
    const expl = [];
    if (n.par === 0) expl.push(`${quando}, ${j.n} passou os ${n.e} meses no ministério, licenciado do mandato de ${cargoPar}. O salário desses meses foi pago ${casaPar === "a Câmara" ? "pela Câmara" : "pelo Senado"}, mas é o salário de ministro: aparece só na coluna do ministério. Como ${cargoPar}, sem exercer o mandato, não recebeu nada a mais.`);
    else if (n.e === 0) expl.push(`${quando}, ${j.n} passou os ${n.par} meses exercendo o mandato de ${cargoPar}, fora do ministério.`);
    else expl.push(`${quando}, foram ${n.e} ${n.e === 1 ? "mês" : "meses"} no ministério e ${n.par} ${n.par === 1 ? "mês" : "meses"} exercendo o mandato de ${cargoPar}. Cada coluna tem só os meses daquele cargo: o salário entra uma vez por mês, no cargo em que ele estava; ${rev ? "cota" : "cota e equipe do gabinete"}, nos meses do mandato; jetons e viagens, nos meses do ministério.`);
    if (!rev && n.par === 0 && cols[1].r && cols[1].r.e) expl.push(`${casaPar === "a Câmara" ? "A Câmara" : "O Senado"} ainda registrou ${reais(cols[1].r.e)} com a equipe do gabinete no período, mesmo sem exercer o mandato; como toda equipe, fica à parte.`);
    expl.push("Somando as duas primeiras colunas, dá o “tudo junto”. A média por mês de cada coluna usa só os meses daquele cargo.");
    const celula = (x, f, tipo) => {
      const meses = x === cols[0] ? n.e : x === cols[1] ? n.par : n.e + n.par;
      if (tipo === "meses") return String(meses);
      if (tipo === "media") return x.r && meses ? (x.r.inc.g === 2 ? INC : reais(f(x.r))) : "—";
      return total(x, f);
    };
    return h("details", { class: "conta-cargos", open: aberto || null, ontoggle: (e) => { if (e.target.open) evento("abrir_detalhe", { categoria: "dois_cargos", casa: "dois cargos" }); } },
      h("summary", null, "Como a conta fecha: cada cargo e a soma"),
      rolagem("Cada cargo e a soma", h("table", { class: "comp-tabela conta-cargos__tabela" },
        h("thead", null, h("tr", null, h("th", null, `Total ${nomePeriodo(k, false).replace(/^em /, "em ")}`), cols.map((x) => h("th", { title: x.longo }, x.nome)))),
        h("tbody", null, linhas.map(([nome, f, tipo]) => h("tr", { class: tipo === "total" ? "conta-cargos__total" : tipo ? "conta-cargos__extra" : null },
          h("td", null, nome), cols.map((x) => h("td", { class: "num" }, celula(x, f, tipo)))))))),
      rev && temEquipe ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null,
      h("p", { class: "pequeno" }, expl.join(" ")));
  }
  // Governador e vice: os cargos (com as datas de e.oc), de onde vem cada valor (a folha do Estado ou, sem ela, a lei),
  // o mês da saída (fora das médias) e as notas do estado. p.cg: [[cargo, desde, até]], com as datas "aaaa-mm-dd".
  const nomeCargoG = (c, fem) => ({ gov: fem ? "governadora" : "governador", vice: fem ? "vice-governadora" : "vice-governador", exercicio: fem ? "governadora em exercício" : "governador em exercício" })[c];
  function notasGov(p, k, r) {
    const e = GOV.porUF[p.uf] || { notas: [], h: [], folha: {} }, mf = e.mf || {};
    const cargos = p.cg.map(([c, de, ate, soMes]) => `${nomeCargoG(c, p.fem)} ${ate ? `de ${fmtData(de)} a ${soMes ? mesLongo(ate) : fmtData(ate)}` : `desde ${fmtData(de)}`}`);
    // no cargo hoje, mas a folha publicada ainda não tem nenhum mês dele nesse cargo
    const atual = p.x ? p.cg[p.cg.length - 1][0] : null, gAtual = atual === "vice" ? "gv" : "g";
    const temAtual = p.tr ? p.tr.some(([, , c]) => (c === "vice" ? "gv" : "g") === gAtual) : (p.gp || {}).leg === gAtual;
    // as leis usadas no cálculo (sem a folha): a de cada cargo que vale em algum mês desde o começo dos dados
    const leis = leiG(p) ? e.h.filter((x) => p.cg.some(([c]) => c === x[0]) && x[1] <= p.um
      && !e.h.some((y) => y[0] === x[0] && y[1] > x[1] && y[1] <= p.ini)) : [];
    const pos = r && posicao(p, k);
    const ot = otDe(p);
    if (ot) return [ // governador em exercício pago pelo tribunal: nada da folha do Estado (ele não está nela)
      h("p", { class: "nota" }, `${maiuscula(cargos.join("; "))}.`),
      (e.notas || []).map((n) => h("p", { class: "nota" }, n)),
      h("p", { class: "nota" }, `Dados do tribunal até ${fmtMes(ot.m[ot.m.length - 1][0])}.`),
      h("p", { class: "nota" }, h("a", { href: urlGov(p.uf), onclick: () => { S.origem = "pessoa_governador"; } }, `O salário do cargo ${deUF(p.uf)}, a comparação com os outros estados e a Assembleia\u00a0→`)),
    ];
    return [
      h("p", { class: "nota" }, `${maiuscula(cargos.join("; "))}.`),
      linhaCongelada(`folhas/${p.uf}`),
      atual && !temAtual && !leiG(p) ? h("p", { class: "nota" }, `A folha ${deUF(p.uf)} não mostra pagamentos a ${p.n} como ${nomeCargoG(atual, p.fem)}: os dados vão até ${fmtMes(p.um)} (veja abaixo por quê).`) : null,
      leiG(p) ? h("p", { class: "aviso aviso--forte" }, h("strong", null, "Não é o que foi pago. "),
        (p.af ? `A folha de pagamento do Estado ainda não traz o mês de posse (a fonte publica com atraso). Aqui está o salário oficial do cargo (a fonte de cada valor está abaixo): o valor por mês é ${mediaLei(p, k) ? "a média dos subsídios do período" : "o subsídio"}, e o mês a mês conta só os dias no cargo. Sem 13º, férias ou auxílios. Quando a folha sair, o valor pago substitui este. Por isso fica fora das comparações com quem tem a folha.` : `O Estado não publica a folha de pagamento em dados abertos. Aqui está o salário oficial do cargo (a fonte de cada valor está abaixo): o valor por mês é ${mediaLei(p, k) ? "a média dos subsídios do período" : "o subsídio"}, e o mês a mês conta só os dias no cargo. Sem 13º, férias ou auxílios. Por isso fica fora das comparações com quem tem a folha.`))
        : h("p", { class: "aviso" }, `O Estado publica na folha de pagamento quanto cada servidor recebe, mês a mês, com o nome. Não publica os gastos por pessoa (residência oficial, carro, segurança${temViagensG(p) ? "" : ", viagens"}): aqui entra só o que vai para o bolso.${temViagensG(p) ? " As viagens estão na seção Viagens, mais abaixo." : ""}`),
      leiG(p) ? (p.af ? null : h("p", { class: "nota" }, FOLHA_GOV[e.folha.s] || "")) : exercicioSemFolha(p) ? null : h("p", { class: "nota" }, `Recebeu = o bruto do mês, já sem o abate-teto, antes do imposto de renda e da previdência. ${mf.nota || ""}`),
      leis.length ? h("ul", { class: "lista nota" }, leis.map((x) => h("li", null, `${maiuscula(nomeCargoG(x[0], p.fem))}: ${reaisC(x[2])} por mês${comecoValor(e.h, x[0], x[2], x[1]) ? ` desde ${fmtMes(comecoValor(e.h, x[0], x[2], x[1]))}` : ""}. ${x[4]}. `,
        h("a", { href: x[5], target: "_blank", rel: "noopener" }, "Ver\u00a0a\u00a0fonte\u00a0↗")))) : null,
      pos && !leiG(p) ? h("p", { class: "nota" }, "Cada estado publica a folha de um jeito: em alguns, o 13º e as férias não aparecem (veja a nota de cada um, na página do estado). Parte da diferença entre os estados pode vir daí.") : null,
      // os meses com os acertos da saída (o mês da saída ou os 2 antes dele), juntos por cargo
      (p.qe || []).length ? h("p", { class: "nota" }, `O único mês publicado até agora é o da posse (${listaE(p.qe.map(([m]) => fmtMes(m)))}): a folha traz só os dias no cargo, por isso o valor é menor que o salário do mês inteiro.`) : null,
      (p.qs || []).filter((x) => x[3] === "e").length ? h("p", { class: "nota" }, `No mês da posse, a folha traz só os dias no cargo: ${listaE(p.qs.filter((x) => x[3] === "e").map(([m, c, v]) => `${reais(v)} em ${fmtMes(m)} (${nomeCargoG(c, p.fem).toLowerCase()})`))}. Esse mês fica fora das médias e do mês a mês.`) : null,
      [...new Set((p.qs || []).filter((x) => x[3] !== "e").map(([, c]) => c))].map((c) => {
        const ms = p.qs.filter((x) => x[1] === c && x[3] !== "e"), um = ms.length === 1;
        return h("p", { class: "nota" }, `Na saída do cargo de ${nomeCargoG(c, p.fem)}, a folha traz os acertos (férias não tiradas, 13º proporcional e outros): ${listaE(ms.map(([m, , v]) => `${reais(v)} em ${fmtMes(m)}`))}, contando o salário ${um ? "do mês" : "desses meses"}. ${um ? "Esse mês fica" : "Esses meses ficam"} fora das médias e do mês a mês.`);
      }),
      (e.notas || []).map((n) => h("p", { class: "nota" }, n)),
      h("p", { class: "nota" }, `${leiG(p) ? "Valores calculados" : "Dados da folha"} até ${fmtMes(p.um)}.`),
      h("p", { class: "nota" }, h("a", { href: urlGov(p.uf), onclick: () => { S.origem = "pessoa_governador"; } }, `O salário do cargo ${deUF(p.uf)}, a comparação com os outros estados e a Assembleia\u00a0→`)),
      p.rel && S.porId.get(p.rel) ? h("p", { class: "nota" }, `Também tem página como ${nomeRel(p.rel)}${S.porId.get(p.rel).k === "a" ? ", com o que recebeu da Assembleia" : ""}. `, h("a", { href: urlDe(p.rel) }, `Ver o contracheque como ${nomeRel(p.rel)}`)) : null,
    ];
  }
  // Prefeitura: cargos ocupados desde 2025 (p.cg: [[cargo, de, até]])
  function cargosTxt(p) {
    const ult = (prefeituraDe(p.cid) || {}).ultimo_mes;
    const um = ([g, de, ate]) => `${g} ${p.x && ate === ult ? `desde ${fmtMes(de)}` : de === ate ? `em ${fmtMes(de)}` : `de ${fmtMes(de)} a ${fmtMes(ate)}`}`;
    return p.cg.length > 1 ? `Cargos desde 2025: ${p.cg.map(um).join("; ")}.` : `${um(p.cg[0])}.`;
  }
  // Quem foi vereador e está (ou esteve) na Prefeitura, em momentos diferentes: os dois cargos, com o custo de cada um
  function barraRel(p, k) {
    if ((p.k !== "p" && p.k !== "v") || !p.rel || !S.porId.get(p.rel)) return null;
    const q = S.porId.get(p.rel);
    const [ver, pre] = p.k === "v" ? [p, q] : [q, p];
    const quando = (x) => {
      if (x.k === "v") return ocupacaoTxt(x) ? `no cargo ${ocupacaoTxt(x)}` : "no cargo desde jan/2025";
      const de = x.cg[0][1], ate = x.cg[x.cg.length - 1][2];
      return x.x ? `desde ${fmtMes(de)}` : de === ate ? `em ${fmtMes(de)}` : `de ${fmtMes(de)} a ${fmtMes(ate)}`;
    };
    const custo = (x) => { const r = resumo(x, k); return r && semBolso(x, k) ? "—" : r ? (r.inc.g === 2 ? INC : `${reais(r.tm)}/mês`) : `sem dados ${nomePeriodo(k, false, grupo(x))}`; };
    return h("nav", { class: "cargos", "aria-label": "Cargos desta pessoa" },
      h("p", { class: "rotulo" }, `${p.n} teve dois cargos desde 2025, em momentos diferentes (custo por mês ${nomePeriodo(k, false)}):`),
      h("div", { class: "cargos__lista" }, [ver, pre].map((x) => h("a", {
        class: "cargo-opcao", href: urlDe(x.id), "aria-current": x.id === p.id ? "page" : null,
        onclick: () => { S.origem = "cargos"; evento("trocar_cargo", { para: x.id.split("-")[0], parlamentar: p.n }); },
      }, h("strong", null, x.k === "v" ? `${x.g} ${deCid(x.cid)}` : x.g), h("span", { class: "cargo-opcao__valor" }, custo(x)), h("small", null, quando(x))))),
      h("p", { class: "pequeno discreto", style: "margin:0" }, "Não se somam: para ficar na Prefeitura, o vereador se licencia da Câmara, e um suplente assume a cadeira. Cada página mostra só os meses daquele cargo. O custo como vereador inclui os gastos do mandato, quando publicados; o da Prefeitura só tem o que a pessoa recebe."));
  }
  // vereador e deputado estadual: períodos no cargo (suplente, licença), a data da equipe e o limite da verba
  const dataTxt = (s) => `${s.slice(6, 8)}/${s.slice(4, 6)}/${s.slice(0, 4)}`;
  function ocupacaoTxt(p) {
    const oc = p.oc || [], c = casaDe(p);
    if (!oc.length || !c || (oc.length === 1 && oc[0][0] <= `${c.inicio}01` && !oc[0][1])) return null;
    return oc.map(([a, b]) => (b ? (a === b ? `em ${dataTxt(a)}` : `de ${dataTxt(a)} a ${dataTxt(b)}`) : `desde ${dataTxt(a)}`)).join("; ");
  }
  // as fontes da Câmara ou da Assembleia (meta.cidades[...].fontes, meta.estados[...].fontes): [[nome, link], ...]
  const NOMES_FONTE = { deputados: "deputados", vereadores: "vereadores", verba: "verba do gabinete", subsidio: "salário", folha: "folha de pagamento", gastos: "gastos do mandato", gabinetes: "gabinetes", funcionarios: "funcionários", equipe: "equipe",
    lei_subsidio: "lei do salário", verba_regra: "regras da verba", lista: "quem está no cargo", mandatos: "mandatos", legislatura: "legislatura", servidores: "servidores", presenca: "presença",
    alimentacao: "auxílio-alimentação", combustivel: "combustível", custeio: "custeio do gabinete", ceap: "cota do gabinete (CEAP)", cota: "cota do gabinete", viap: "verba indenizatória (VIAP)",
    qbm: "quota básica mensal (QBM)", qbm_normas: "regras da QBM", sdp: "portal da transparência",
    gratificacao: "lei da gratificação", auxilio_saude: "lei do auxílio-saúde", ferias: "lei das férias", verba_lei: "lei da verba", api: "API da transparência", cotas: "cotas parlamentares" };
  // fonte nova sem nome na lista acima: a chave, sem o "_"
  const fontesCasa = (c) => Object.entries((c && c.fontes) || {}).filter(([, u]) => /^https?:/.test(u || "")).map(([k, u]) => [NOMES_FONTE[k] || k.replace(/_/g, " "), u]);
  const mesEquipe = (c) => { const [m, a] = ((c && c.equipe_em) || "").split("/"); return Number(a) * 100 + Number(m) || null; };
  // " em ago/2026", ou nada quando a Casa não diz de que mês é a lista da equipe
  const emMesEquipe = (c) => (mesEquipe(c) ? ` em ${fmtMes(mesEquipe(c))}` : "");
  function limiteVerba(p, k) {
    const anos = k === "leg" ? Object.keys(p.vb || {}) : [k];
    return anos.reduce((a, x) => a + ((p.vb || {})[x] ? p.vb[x][0] : 0), 0);
  }
  function sobraVerba(p, k) {
    const anos = k === "leg" ? Object.keys(p.vb || {}) : [k];
    return anos.map((a) => [a, (p.vb || {})[a] ? p.vb[a][1] : 0]).filter(([, v]) => v > 0);
  }
  // o que importa na primeira tela do celular: o período, o custo por mês, de onde ele vem e a posição entre os colegas
  function resumoTopo(p, k, r, C, pos, trocar) {
    const pil = periodos(p).length ? pilulas(periodos(p).map((x) => [x, nomePeriodo(x, true)]), k, trocar, "Período") : null;
    const ot = !r && otDe(p);
    if (ot) { // governador em exercício pago pelo tribunal: o que ele recebe lá, em fatos, e onde ver mês a mês
      const u = ot.m[ot.m.length - 1];
      return h("div", { class: "conta__resumo" }, h("div", { class: "conta__resumo-principal" }, pil,
        h("p", { class: "discreto" }, `Não recebe o subsídio de governador: recebe pelo ${ot.orgao}, onde é ${ot.como}.`),
        u ? h("p", { class: "discreto" }, `Em ${fmtMes(u[0])}, ${reaisC(u[1])} brutos, antes dos descontos (folha do tribunal, copiada pelo DadosJusBr). Mês a mês, abaixo.`) : null));
    }
    if (!r) { const eg = p.k === "g" ? GOV.porUF[p.uf] : null, semSaber = p.x && incerto(eg) && eg.gov.id === p.id; // em exercício, sem saber o que recebe
      return h("div", { class: "conta__resumo" }, h("div", { class: "conta__resumo-principal" }, pil, semSaber ? h("p", { class: "discreto" }, `${eg.recebe.texto}.`) : null, h("p", { class: "discreto" }, p.k === "g" && !periodos(p).length
        ? `Nenhum pagamento na folha ${deUF(p.uf)} publicada até ${fmtMes(p.um)}.` : "Sem pagamentos registrados neste período."))); }
    if (semBolso(p, k)) return h("div", { class: "conta__resumo" },
      h("div", { class: "conta__resumo-principal" }, pil,
        // com gasto, ele aparece (e não é chamado de custo total); o salário fica "—"
        h("p", { class: "rotulo" }, `${r.cm ? `${gastosNome(p)} por mês` : "Vai para o bolso por mês"} ${nomePeriodo(k, false)}`),
        h("p", { class: "resumo-valor" }, r.cm ? reais(r.cm) : "—"),
        h("ul", { class: "resumo-partes resumo-partes--um" }, h("li", { class: "resumo-parte--ganha resumo-parte--texto" }, h("strong", null, "—"), h("span", null, "para o bolso"))),
        h("p", { class: "discreto pequeno" }, fraseSemBolso(p, k)),
        botaoCompartilhar(specPessoa(p, k), "cartao")));
    const parteAte = (q, x, parte) => { const t = parte === "g" && x.inc.g === 2 && soDezembro(q, k) ? fraseSoDezembro(q, k) : mediaAteTxt(q, x, parte); return t ? h("small", null, t) : null; };
    const recebe = soBolso(p), xsmT = r.inc.g === 2 ? null : emSalariosMinimos(p, k, "t"), smT = xsmT === null ? null : sm(xsmT);
    // a barra dividida (bolso e gastos) e, embaixo de cada pedaço, o valor dele (estilo.css: --parte)
    const parte = `${(r.tm > 0 ? (r.gm / r.tm) * 100 : 100).toFixed(1)}%`;
    // Cada coisa junto do que descreve (proposta B, escolhida em 03/10/2026). Em cima, o período. Depois, à esquerda no computador (a partir
    // de 980 px), o NÚMERO e a DIVISÃO que o explica (a barra e as duas partes, bolso e gastos); à direita, separado por um fio, o CONTEXTO
    // (os salários mínimos do total, o selo contra a mediana e a posição entre os colegas); no pé, na largura toda, a nota da ajuda de custo,
    // ligada ao número por um asterisco. No celular, uma coluna só, nessa ordem.
    const origem = h("div", { class: "conta__resumo-origem" },
      h("div", { class: "resumo-divisao", style: `--parte:${recebe ? "100%" : parte}`, "aria-hidden": "true" },
        h("span", { class: "resumo-divisao__ganha" }), recebe ? null : h("span", { class: "resumo-divisao__custa" })),
      recebe ? h("ul", { class: "resumo-partes resumo-partes--um" }, h("li", { class: "resumo-parte--ganha" }, h("strong", null, reais(r.gm)), h("span", null, leiG(p) ? "o salário oficial do cargo" : "tudo para o bolso")),
        p.k === "t" && r.cm ? h("li", { class: "resumo-parte--custa" }, h("strong", null, reais(r.cm)), h("span", null, "em diárias de viagem, à parte (fora do total)")) : null)
        : h("ul", { class: "resumo-partes", style: `--parte:${parte}`, "aria-label": "De onde vem o custo" },
          h("li", { class: "resumo-parte--ganha" }, h("strong", null, bolsoTxt(r)), h("span", null, "para o bolso"), parteAte(p, r, "g")),
          gastosTxt(p, k) ? h("li", { class: "resumo-parte--custa resumo-parte--texto" }, h("strong", null, gastosTxt(p, k)), h("span", null, gastosNome(p).toLowerCase()))
            : h("li", { class: "resumo-parte--custa" }, h("strong", null, reais(r.cm)), h("span", null, `em ${gastosNome(p).toLowerCase()}`), parteAte(p, r, "c"))),
      // o custo soma duas médias que podem parar em meses diferentes (o salário até nov., a cota até ago.)
      !recebe && !gastosTxt(p, k) && r.inc.g !== 2 && mediaAteTxt(p, r, "c") && mediaAteTxt(p, r, "g") !== mediaAteTxt(p, r, "c") ? h("p", { class: "pequeno discreto" }, "O custo soma duas médias, que param em meses diferentes.") : null);
    // ajuda de custo (paga de uma vez): fora desta média e da posição, com o valor e o que a média seria com ela
    const sinal = r.unico ? [h("sup", { class: "resumo-sinal", "aria-hidden": "true" }, "*"), h("span", { class: "visualmente-oculto" }, " (veja a nota ao final)")] : null;
    const nota = r.unico ? h("p", { class: "conta__resumo-nota" }, h("span", { "aria-hidden": "true" }, "* "), r.unico < 0 ? `Fora desta média: devolução ou acerto de ${unicoNome(p)}, ` : `Fora desta média: ${unicoNome(p)} de `,
      h("strong", null, reais(r.unico)), r.unico < 0 ? " na fonte" : `, ${comoUnico(r.unico, mesesDoUnico(p, k), p.k !== "v")}`,
      `.${naMedia(r, "g") ? ` Contando com ${r.unico < 0 || p.k === "v" ? "ele" : "ela"}, seriam ${reais(r.tm + r.unico / naMedia(r, "g"))} por mês.` : ""}`) : null;
    // a frase antes do número (proposta B, escolhida em 07/10/2026): o que recebe e o que usa em gastos, ou só o que existe; quem só recebe
    // (Prefeitura, governador, Judiciário) fica como era. Sempre bruto, e os valores são os mesmos da divisão logo abaixo. A mesma regra no gerar.mjs.
    const g = gastosNome(p).toLowerCase();
    const frase = recebe || r.inc.g === 2 || r.inc.c === 2 ? "" : gastosNaoLidos(p, k) && r.gm > 0 ? `Recebe ${reais(r.gm)} por mês, bruto. ${aEspera(p, k) ? `A fonte ainda não publicou os ${g} deste período.` : semViagem(p, k) ? notaViagens(p, k) : r.c ? `A fonte traz os ${g} só de parte do período.${verbaAteAno(p, k) ? ` ${verbaAteAno(p, k)}` : ""}` : `Os ${g} não aparecem na fonte que lemos.`}` : r.gm > 0 && r.cm > 0 ? `Recebe ${reais(r.gm)} por mês, bruto, e usa mais ${reais(r.cm)} em ${g}.` : r.gm > 0 ? `Recebe ${reais(r.gm)} por mês, bruto.`
      : r.cm > 0 ? `Usa ${reais(r.cm)} por mês em ${g}. A fonte não traz salário neste período.` : "";
    return h("div", { class: "conta__resumo conta__resumo--duas" }, pil,
      h("div", { class: "conta__resumo-numero" },
        frase ? h("p", { class: "resumo-frase" }, frase) : null,
        h("p", { class: "rotulo" }, `${recebe ? rotuloValor(p) : soRecebe(p, k, r) ? "Vai para o bolso por mês" : r.inc.c === 2 && r.inc.g !== 2 ? "Recebe por mês" : "Custo total por mês"} ${nomePeriodo(k, false)}${comoG(p, k)}`),
        h("p", { class: `resumo-valor${r.inc.g === 2 ? " resumo-valor--texto" : ""}` }, custoTxt(r), sinal),
        origem,
        botaoCompartilhar(specPessoa(p, k), "cartao")),
      h("div", { class: "conta__resumo-contexto" },
        // com a posição, o grupo já está na frase dela ("... dos integrantes da Prefeitura de Fortaleza"): o rótulo e o selo ficam curtos
        pos ? h("p", { class: "rotulo conta__resumo-rotulo" }, "Comparado com os colegas") : null,
        h("div", { class: "resumo-linha" }, smT === null ? null : h("p", { class: "resumo-sm" }, `Equivale a ${smT} salários mínimos por mês`),
          r.inc.g === 2 || r.inc.c === 2 ? null : seloComp(r.tm, C.tm, pos ? "vs. mediana" : `vs. mediana dos ${plural(C.g || grupo(p))}`)),
        pos ? faixaPosicao(p, k, pos) : null),
      nota);
  }
  // a linha do pagamento único, na lista: o que é, quando caiu e por que fica fora do "por mês" e da comparação
  function textoUnico(p, k, r, v) {
    if (v < 0) return `Valor negativo na fonte (devolução ou acerto de ${p.k === "v" ? "um pagamento único anterior" : "uma ajuda de custo anterior"}). É o total do período, e não um valor por mês. Fica fora do custo por mês, da mediana e da posição entre os colegas.`;
    const c = comoUnico(v, mesesDoUnico(p, k), p.k !== "v").replace(/^./, (x) => x.toUpperCase());
    const dg = naMedia(r, "g");
    if (!dg) return `${c}: é o total do período, e não um valor por mês. Fica fora do custo por mês e da comparação com os colegas.`;
    const pesa = dg <= 8 && /^\d{4}$/.test(k) ? `, bem mais do que pesaria em quem teve os 12 meses do ano (${reais(v / 12)})` : "";
    return `${c}: é o total do período, e não um valor por mês. Fica fora do custo por mês, da mediana e da posição entre os colegas porque não se repete todo mês: dividido pelos ${dg} ${dg === 1 ? "mês" : "meses"} do período, somaria ${reais(v / dg)} por mês${pesa}.`;
  }
  function secContracheque(p, k) {
    const r = resumo(p, k), C = colegasDe(p, k), pos = posicao(p, k);
    const jj = (p.k === "d" || p.k === "s") && p.j ? S.porId.get(p.j) : null; // deputado/senador que também foi ministro
    const trocar = (novo) => { evento("trocar_periodo", { periodo: novo === "leg" ? "mandato" : novo, casa: casaTxt(p) }); S.periodo = novo; S.rank.periodo = novo; trocarEndereco(urlPessoa(p, novo)); render(); };
    const card = h("article", { class: "cartao conta", id: "contracheque" });
    // o link da fonte oficial fica na linha do cargo (e não solto no canto): "Página oficial", "Folha de pagamento", "Fonte do salário"
    const oficial = otDe(p) ? h("a", { href: otDe(p).u, target: "_blank", rel: "noopener", class: "pequeno conta__oficial" }, "Folha\u00a0do\u00a0tribunal\u00a0↗")
      : p.o ? h("a", { href: p.o, target: "_blank", rel: "noopener", class: "pequeno conta__oficial" }, p.k === "g" ? (leiG(p) ? "Fonte\u00a0do\u00a0salário\u00a0↗" : "Folha\u00a0de\u00a0pagamento\u00a0↗") : "Página\u00a0oficial\u00a0↗") : null;
    add(card, h("div", { class: "conta__topo conta__topo--pessoa" },
      avatar(p, "g"),
      h("div", null,
        h("p", { class: "rotulo" }, exercicioSemFolha(p) ? `Governo ${deUF(p.uf)}` : { e: "Contracheque do cargo", j: "Contracheque dos dois cargos, somados", p: "Contracheque do cargo", g: "Contracheque do cargo", t: "Contracheque do cargo" }[p.k] || "Contracheque do mandato"),
        h("h1", { class: "conta__nome" }, p.n),
        h("div", { class: "conta__sub" }, h("span", null, `${p.g} · ${partidoUF(p)}`), etiquetaCargo(p), oficial))),
      resumoTopo(p, k, r, C, pos, trocar));
    const lado = h("div", { class: "conta__lado" });
    if (r) {
      // deputado/senador que também foi ministro: conta só os meses exercendo o mandato
      add(lado, h("div", { class: "estatisticas" },
        jj ? estatistica("Meses exercendo o mandato", String(mesesPorCargo(jj, k).par), nomePeriodo(k, false))
          : estatistica({ e: "Meses no cargo", j: "Meses nos dois cargos", p: "Meses no cargo", g: "Meses no cargo", t: "Meses com dados" }[p.k] || "Meses de mandato", String(r.m),
            [nomePeriodo(k, false), r.inc.g === 1 ? `${naMedia(r, "g")} na média do bolso` : "", r.inc.c === 1 ? `${naMedia(r, "c")} na média dos gastos` : ""].filter(Boolean).join("; ")),
        emSalariosMinimos(p, k, "g") === null ? null : estatistica("Vai para o bolso", sm(emSalariosMinimos(p, k, "g")), "salários mínimos por mês"),
        podeComparar({ p, k }) ? estatisticaPop(emSalariosMinimos(p, k, "g")) : null));
      if (p.im) {
        const anos = k === "leg" ? Object.keys(p.im) : [k];
        const frases = anos.filter((a) => p.im[a]).map((a) => p.k === "d" ? `${a}: apartamento funcional por ${p.im[a]} dias` : `${a}: ${p.im[a] === "Utilizou" ? "usou" : "não usou"} imóvel funcional`);
        if (frases.length) add(lado, h("div", { class: "estatistica" }, h("span", { class: "rotulo" }, "Moradia em Brasília"), frases.map((f) => h("span", { class: "pequeno" }, f))));
      }
      if (r.mg < r.m && p.k !== "e" && p.k !== "j" && p.k !== "t" && !soBolso(p) && !p.j && !bolsoAEspera(p, k) && !(folhaRio(p) && !fraseSemContracheque(p, k))) add(lado, h("p", { class: "nota" }, folhaRio(p) ? fraseSemContracheque(p, k) : `Em ${r.m - r.mg} ${r.m - r.mg === 1 ? "mês" : "meses"} não houve salário (licença, por exemplo), mas o gabinete continuou funcionando. Cada média usa os seus próprios meses.`));
      if (p.k === "j") add(lado, h("p", { class: "caixa-nota" }, "Somamos os dois cargos sem contar nada duas vezes: o salário entra uma vez (nos meses como ministro, quem paga é o Congresso); a cota e a equipe do gabinete só nos meses exercendo o mandato; viagens e jetons só nos meses como ministro."));
      if ((p.k === "d" || p.k === "s") && p.j) add(lado, h("p", { class: "nota" }, `Nos meses no ministério, o salário que ${p.k === "d" ? "a Câmara" : "o Senado"} pagou aparece na página de ministro, e não aqui: aqui ficam só os meses exercendo o mandato.`));
      if (p.k === "e") {
        const ate = meta().ultimo_mes_executivo;
        add(lado, h("p", { class: "aviso" }, p.tp === "pr"
          ? "O presidente viaja no avião presidencial, e a estrutura da Presidência é paga à parte. Esses custos não aparecem no nome dele: aqui entra o que ele recebe."
          : "Ministros não têm cota parlamentar nem verba de gabinete. Entram o salário, os jetons de conselhos e as viagens oficiais (diárias e passagens). Voos da FAB não têm custo publicado."),
          h("p", { class: "nota" }, `O Portal da Transparência publica os salários com uns 2 meses de atraso: dados até ${MESES[(ate % 100) - 1]}/${Math.floor(ate / 100)}.`));
      }
      if (p.k === "p") {
        const c = prefeituraDe(p.cid);
        add(lado,
          h("p", { class: "nota" }, cargosTxt(p)),
          linhaCongelada(`prefeituras/${slugFonte(c || { n: "" })}`),
          p.ced ? h("p", { class: "aviso aviso--forte" }, h("strong", null, "Parte do salário (ou todo ele) vem de outro órgão. "),
            `Em ${p.ced} ${p.ced === 1 ? "mês" : "meses"}, a Prefeitura pagou a ${p.n} só uma parte do que o cargo paga, ou nada: ${p.rel ? "como vereador licenciado, pode continuar recebendo pela Câmara" : "quem é servidor de outro órgão costuma continuar recebendo o salário de lá"}. Por isso fica fora das comparações.`) : null,
          h("p", { class: "aviso" }, "A Prefeitura publica quanto cada servidor recebe, mês a mês, com o nome. Não publica os gastos por pessoa (carro oficial, viagens, equipe): aqui entra só o que vai para o bolso."),
          c.salario_nota ? h("p", { class: "nota" }, c.salario_nota) : null,
          (c.notas || []).map((n) => h("p", { class: "nota" }, n)),
          h("p", { class: "nota" }, `Dados da Prefeitura ${deCid(p.cid)} até ${fmtMes(c.ultimo_mes)}.`));
      }
      if (p.k === "g") add(lado, notasGov(p, k, r));
      if (p.k === "t") add(lado, notasJud(p));
      if (legisl(p)) {
        const c = casaDe(p), sub = c.subsidio || [], oc = ocupacaoTxt(p);
        const [ultimo, primeiro] = [sub[sub.length - 1], sub[0]];
        const igual = !c.subsidio_folha && ultimo
          ? `O salário é o mesmo para todos os ${plural(grupo(p))}: ${reaisC(ultimo[1])} por mês desde ${fmtMes(ultimo[0])}${sub.length > 1 ? ` (${reaisC(primeiro[1])} em ${fmtMes(primeiro[0])})` : ""}. ` : "";
        add(lado,
          oc ? h("p", { class: "nota" }, `${p.sup ? "Suplente. " : ""}No cargo ${oc}${p.gab ? ` (gabinete ${p.gab})` : ""}. ${c.subsidio_folha ? "O salário é o que a folha pagou em cada mês." : c.pago_em_licenca ? "O salário é o subsídio de cada mês em que a folha da Câmara pagou, também nos meses de licença." : "O salário conta só os dias no cargo."}`) : null,
          p.obs ? h("p", { class: "nota" }, p.obs) : null,
          // rosa (aviso) só quando falta parte do que a pessoa recebe; o resto é explicação (caixa neutra)
          igual || c.salario_nota ? h("p", { class: avisoOuNota(c.salario_nota) }, `${igual}${c.salario_nota || ""}`) : null,
          (c.notas || []).map((n) => h("p", { class: "nota" }, n)),
          h("p", { class: "nota" }, `Dados da ${c.casa} até ${fmtMes(c.ultimo_mes)}.`),
          linhaForaDeDia(p.k === "a" ? `assembleias/${String(p.uf).toLowerCase()}` : `vereadores/${slugFonte(c)}`),
          fontesCasa(c).length ? h("p", { class: "nota" }, "Fontes: ", fontesCasa(c).map(([t, u], i) => [i ? ", " : "", h("a", { href: u, target: "_blank", rel: "noopener" }, `${t}\u00a0↗`)]), ".") : null);
      }
      if (p.fc) add(lado, notaCredito(p.fc));
      if (p.q) add(lado, h("p", { class: "nota" }, p.k === "p"
        ? `No mês da saída, recebeu mais ${reais(p.q[1])} de acertos (férias, 13º proporcional e outros). Esse valor não entra nas médias.`
        : `Depois de deixar o cargo, recebeu mais ${reais(p.q[1])} em ${p.q[0]} ${p.q[0] === 1 ? "mês" : "meses"} (acertos da saída e quarentena). Esse valor não entra nas médias.`));
      if (p.k === "p" && p.rel && !S.porId.get(p.rel)) add(lado, h("p", { class: "nota" }, `${p.n} é vereador ${deCid(p.cid)} e está licenciado da Câmara para ficar na Prefeitura: um suplente ocupa a cadeira.`));
      if (p.rel && !p.j && S.porId.get(p.rel) && p.k !== "p" && p.k !== "v" && p.k !== "g") add(lado, h("p", { class: "nota" },
        p.k === "e" ? `Também é ${nomeRel(p.rel)}. Nos meses como ministro, o salário pode ter sido pago pelo Congresso: aparece aqui. `
          : S.porId.get(p.rel).k === "g" ? `${S.porId.get(p.rel).x ? "Também é" : "Também foi"} ${nomeRel(p.rel)}. ` : "Também foi do governo federal. ",
        h("a", { href: urlDe(p.rel) }, p.k === "e" ? "Ver o contracheque no Congresso" : `Ver o contracheque como ${nomeRel(p.rel)}`)));
    }
    if (!r && p.k === "g") add(lado, notasGov(p, k, null));
    if (!r && p.k === "t") add(lado, notasJud(p));
    const cargos = barraCargos(p, k) || barraRel(p, k);
    if (cargos) card.append(cargos);
    if (!lado.children.length) lado.hidden = true;
    const otp = !r && otDe(p);
    const valores = h("div", { class: "conta__valores" }, otp ? null : h("p", { class: "passo", style: "padding:20px 22px 0" }, "Item por item, por mês"));
    if (otp) add(valores, blocoTJ(GOV.porUF[p.uf], true));
    else if (!r) add(valores, h("p", { class: "discreto", style: "padding:16px 22px" }, "Sem pagamentos registrados neste período."));
    else {
      const txtMed = `mediana dos ${plural(C.g || grupo(p))}`;
      const rm = { ...r, cats: r.catsMes }; // sem o pagamento único: ele vem à parte, depois do custo por mês
      const rateados = Object.keys(rm.cats).filter((c) => meta().rateio[c]);
      const linhas = (ordem) => ordem.filter((c) => rm.cats[c]).map((c) => {
        const fech = emFechamento(rm, c); // só há valor em meses ainda em lançamento: nunca R$ 0
        const valor = h("span", { class: "item__valor" }, fech ? INC : `${meta().rateio[c] ? "≈ " : ""}${reais(porMes(rm, c))}`);
        const selo = fech ? null : seloComp(porMes(rm, c), C.cat[c], `vs. ${txtMed}`);
        const det = fech ? null : detalheCat(p, k, c);
        const explica = MEDIA_PAGA.has(c) && !fech ? h("span", { class: "item__detalhe" }, explicaMedia(p, r, c, k)) : null;
        if (!det) return h("div", { class: "item" }, h("span", { class: "item__nome" }, MEDIA_PAGA.has(c) ? nomeMedia(c) : nomeCatP(c, p)), valor, explica, selo);
        const vpm = c === "viagens_oficiais" ? viagensPorMes(p, k) : null;
        return h("details", { class: "item-abre", ontoggle: (e) => { if (e.target.open) evento("abrir_detalhe", { categoria: c, casa: casaTxt(p) }); } },
          h("summary", { class: "item" }, h("span", { class: "item__nome" }, nomeCatP(c, p), h("span", { class: "item__abre" }, "detalhe")), valor, selo),
          h("div", { class: "subitens" },
            det.linhas.map(([t, v]) => h("div", { class: "subitem" }, h("span", null, t), h("span", { class: "num" }, reais(v / det.div)), h("span", { class: "subitem__pct" }, pctTxt(v, det.total)))),
            vpm ? h("p", { class: "subitens__nota" }, `${num(vpm, vpm < 10 ? 1 : 0)} viagens por mês, em média.`) : null,
            c === "cota_parlamentar" && det.linhas.some(([t]) => t.endsWith("*")) ? h("p", { class: "subitens__nota" }, "* Sem detalhe nos dados abertos desde ago/2025.") : null));
      });
      const titulo = (texto, tipo) => h("div", { class: "grupo-titulo" }, h("span", { class: `chave chave--${tipo}` }), h("span", { class: "rotulo" }, texto));
      add(valores,
        titulo("Vai para o bolso", "ganha"), semBolso(p, k) ? h("div", { class: "item" }, h("span", { class: "item__nome" }, "Salário"), h("span", { class: "item__valor" }, "—"), h("span", { class: "item__detalhe" }, fraseSemBolso(p, k))) : linhas(ORDEM_GANHA),
        jj && !r.cats.salario ? h("div", { class: "item" }, h("span", { class: "item__nome" }, "Salário"), h("span", { class: "item__valor" }, reais(0)),
          h("span", { class: "item__detalhe" }, "Nos meses no ministério, o salário está na página de ministro. ", h("a", { href: urlDe(jj.cg[0].id) }, "Ver"))) : null,
        titulo(p.k === "t" ? "Diárias de viagem (à parte, fora do total)" : `${gastosNome(p)}, pagos com dinheiro público`, "custa"),
        p.k === "p" ? h("div", { class: "item" }, h("span", { class: "item__nome" }, "Carro oficial, viagens e equipe"), h("span", { class: "item__valor" }, "não publicados"),
          h("span", { class: "item__detalhe" }, "A Prefeitura não informa esses gastos por pessoa."))
          : p.k === "t" ? h("div", { class: "item" }, h("span", { class: "item__nome" }, nomeCat("diarias")), h("span", { class: "item__valor" }, r.cats.diarias ? reais(porMes(r, "diarias")) : "nenhuma"),
            h("span", { class: "item__detalhe" }, r.cats.diarias ? `por mês, nos ${r.mc} ${r.mc === 1 ? "mês" : "meses"} com diárias; à parte, fora do total` : "nenhuma diária no período"))
          : p.k === "g" ? h("div", { class: "item" }, h("span", { class: "item__nome" }, temViagensG(p) ? "Residência oficial, carro e segurança" : "Residência oficial, carro, segurança e viagens"), h("span", { class: "item__valor" }, "não publicados"),
            h("span", { class: "item__detalhe" }, temViagensG(p) ? "O Estado não informa esses gastos por pessoa. As viagens (diárias e passagens) estão na seção Viagens, abaixo, à parte." : "O Estado não informa esses gastos por pessoa. As diárias e passagens ainda não entram: estão sendo coletadas, estado por estado."))
          : semVerbaCasa(p) ? h("div", { class: "item" }, h("span", { class: "item__nome" }, "Verba de gabinete"), h("span", { class: "item__valor" }, "não há"), h("span", { class: "item__detalhe" }, semVerbaCasa(p)))
          : gastosTxt(p, k) ? h("div", { class: "item" }, h("span", { class: "item__nome" }, gastosNome(p)), h("span", { class: "item__valor" }, gastosTxt(p, k)), h("span", { class: "item__detalhe" }, aEspera(p, k) ? "A fonte ainda não publicou." : semViagem(p, k) ? notaViagens(p, k) : gastosNaoLidos(p, k) ? (r.c ? `A fonte não traz a verba de todo o período.${r.mc < r.mg ? ` O custo total usa a média dos meses lidos, ${reais(r.cm)} por mês.` : ""}` : "Não aparecem na fonte que lemos.") : "Sem mês de gasto neste período na fonte."))
          : linhas(ORDEM_CUSTA),
        !semViagem(p, k) && notaViagens(p, k) ? h("p", { class: "nota", style: "padding:10px 22px 0" }, notaViagens(p, k)) : null,
        rateados.length ? h("p", { class: "nota", style: "padding:10px 22px 0" },
          `≈ ${rateados.map((c) => meta().rateio[c]).join(" ")} Dividimos o total do ano pelos meses com salário: é uma aproximação.`) : null,
        // a soma no fim da lista, como num contracheque (o resumo e a posição estão no topo do cartão)
        semBolso(p, k) ? null : h("div", { class: "total" },
          h("strong", null, soRecebe(p, k, r) ? "Total por mês" : "Custo por mês"),
          h("span", { class: "total__valor" }, custoTxt(r)),
          h("span", { class: "item__detalhe" }, leiG(p) ? "o salário oficial do cargo" : p.k === "t" ? "bruto, antes do abate-teto; as diárias ficam à parte" : soBolso(p) ? "tudo para o bolso" : gastosTxt(p, k) ? `${bolsoTxt(r)} para o bolso; ${gastosNome(p).toLowerCase()}: ${gastosTxt(p, k)}` : `${reais(r.gm)} para o bolso + ${reais(r.cm)} em ${gastosNome(p).toLowerCase()}`)),
        r.unico ? h("div", { class: "unico" },
          titulo("Pago de uma vez, fora da média por mês", "unico"),
          Object.entries(r.unicos).map(([c, v]) => h("div", { class: "item" }, h("span", { class: "item__nome" }, c === "pagamento_unico" ? "Pagamento único" : nomeCat(c)), h("span", { class: "item__valor" }, reais(v)),
            h("span", { class: "item__detalhe" }, textoUnico(p, k, r, v)),
            ...notasUnico(p, k).map((n) => h("span", { class: "item__detalhe unico__nota" }, `${fmtMes(n.mes)}, ${reais(n.valor)}: ${n.texto} `,
              n.url ? h("a", { href: n.url, target: "_blank", rel: "noopener" }, `${n.imprensa ? `Ver a notícia${n.veiculo ? ` (${n.veiculo})` : ""}` : "Ver a lei"}\u00a0↗`) : null))))) : null,
        r.em || r.inc.e === 2 ? h("div", { class: "equipe-resumo" },
          titulo("À parte: equipe do gabinete (vai para outras pessoas)", "equipe"),
          avisoEquipe(p),
          h("div", { class: "estatisticas", style: "padding:6px 22px 0" },
            estatistica("Custo da equipe", equipeTxt(r), r.inc.e === 2 ? "os meses do período ainda estão sendo lançados" : mediaAteTxt(p, r, "e") ? `por mês, ${mediaAteTxt(p, r, "e")}` : "por mês"),
            estatistica("Pessoas", pessoasNum(r), r.inc.e === 2 ? "" : r.pessoas === null ? SEM_CONTAGEM : r.pessoasHoje ? `em média; ${r.pessoasHoje} no último mês` : "em média"),
            estatistica("Por pessoa", r.porPessoa ? reais(r.porPessoa) : "—", "por mês, em média")),
          h("p", { class: "nota", style: "padding:8px 22px 0" }, legisl(p) ? ((casaDe(p) || {}).equipe_nota || `Assessores do gabinete, pela folha de pagamento da ${nomeCasa(p)}.`)
            : casaBase(p) === "d"
            ? "Secretários parlamentares pagos pela verba de gabinete. Não inclui cargos de natureza especial, pagos pela Câmara quando o deputado tem cargo de liderança."
            : "Assessores comissionados do gabinete e dos escritórios nos estados. Estimativa feita a partir da folha de pagamento do Senado."),
          h("button", { type: "button", class: "link-botao pequeno", style: "margin:6px 22px 0", onclick: () => irPara("equipe") }, "Ver a equipe mês a mês")) : null,
        !r.em && !r.inc.e && legisl(p) && p.eq ? h("div", { class: "equipe-resumo" },
          titulo("À parte: equipe do gabinete (vai para outras pessoas)", "equipe"),
          h("div", { class: "estatisticas", style: "padding:6px 22px 0" },
            estatistica("Pessoas", String(p.eq.n), emMesEquipe(casaDe(p)).trim() || "na lista mais recente"),
            estatistica("Custo da equipe", "não publicado", p.k === "v" && p.cid === SP ? "a Câmara só mostra os salários com CPF" : `a ${nomeCasa(p)} não publica`)),
          h("button", { type: "button", class: "link-botao pequeno", style: "margin:6px 22px 0", onclick: () => irPara("equipe") }, "Ver os cargos da equipe")) : null);
    }
    add(card, h("div", { class: "conta__corpo" }, lado, valores));
    return card;
  }
  // Mês de vereador em que a verba não está publicada: a página diz isso em vez de mostrar R$ 0 (a média por mês já não os conta).
  // "atraso": depois de verba_ate (camaras.json; a Câmara publica a verba com mais atraso que a folha, como João Pessoa e Cuiabá);
  // "falta": mês de verba_sem (no meio da série, a fonte que lemos não tem a verba daquele mês, como fev e abr/2026 em Cuiabá).
  // "nao": a Câmara não tem a verba na fonte que lemos (verba_nome nulo e sem sem_verba: São Luís e Aracaju); todos os meses.
  const verbaPendente = (p, aaaamm) => {
    const c = legisl(p) ? casaDe(p) : null;
    if (!c) return null;
    if ((p.va || []).includes(aaaamm)) return "analise"; // Alerj: o gabinete ainda não teve o mês publicado (a prestação de contas está em análise): em exercício, com o salário, e sem verba lida
    if ((p.ve || []).includes(aaaamm)) return "espera"; // a fonte ainda não tem a verba desta pessoa neste mês (campo ve): já fora da média (mc)
    if ((p.vn || []).includes(aaaamm) || !c.verba_nome && !c.sem_verba) return "nao";
    if ((c.verba_sem || []).includes(aaaamm)) return "falta";
    return c.verba_ate && aaaamm > c.verba_ate ? "atraso" : null;
  };
  // Câmara sem a verba na fonte que lemos: os gastos do mandato aparecem como "não publicados", e não como R$ 0 (não dizemos que a verba não existe)
  // Os gastos do mandato daquele período não foram lidos (e a página diz "não publicados", nunca R$ 0): a Câmara sem a verba na fonte que lemos; a Assembleia
  // em que nenhum deputado tem gasto na fonte; o ano que a verba deixou de fora (camaras.json, verba_fora: Maceió em 2025 e 2026, Recife em 2026; no mandato todo,
  // qualquer ano de fora). A mesma regra do gerar.mjs (gastosNaoLidos).
  // todos os meses com verba do período ainda não saíram na fonte (ve): "ainda não publicados", e não R$ 0
  // a fonte não mostra a verba da pessoa (campo vn: RS, gabinete que não aparece na lista) e não há nenhum mês de gasto no período: "não publicados"
  const naoListada = (p, k) => { const r = (p.per || {})[k]; return !!r && !r.mc && !r.c && (p.vn || []).some((m) => k === "leg" || String(Math.floor(m / 100)) === k); };
  // fica fora das medianas e rankings de gastos e de custo no período: à espera da fonte ou sem a verba na lista dela
  const foraDosGastos = (p, k) => aEspera(p, k) || naoListada(p, k);
  // e, no Congresso, quem só tem meses parciais no período (não há média da parte)
  const semMedia = (p, k) => { const i = parciais(p, k); return i.g === 2 || i.c === 2; };
  // nenhum gasto da pessoa no período e todos os meses dela no cargo ainda não saíram na fonte. A lista leve vem sem o mês a mês (p.t): o gerar.mjs
  // deixa em p.ap os períodos em que isto vale, pela mesma regra
  const tudoPorSair = (p, k) => {
    if (!p.t) return (p.ap || []).includes(k);
    const oc = p.oc || [], noCargo = (m) => !oc.length || oc.some(([a, b]) => +String(a).slice(0, 6) <= m && (!b || +String(b).slice(0, 6) >= m));
    const meses = p.t.filter((t) => (k === "leg" || String(Math.floor(t[0] / 100)) === k) && noCargo(t[0]));
    return meses.length > 0 && meses.every((t) => ["atraso", "analise", "espera"].includes(verbaPendente(p, t[0])));
  };
  // a verba do período ainda não saiu na fonte (campo ve, va, ou meses depois do último publicado): "ainda não publicados"
  const aEspera = (p, k) => {
    const r = (p.per || {})[k];
    if (!legisl(p) || !r || r.mc) return false;
    if ((p.ve || []).some((m) => k === "leg" || String(Math.floor(m / 100)) === k)) return true;
    const c = casaDe(p) || {};
    return !r.c && !!c.verba_nome && !c.sem_verba && !(c.verba_fora || []).some((x) => k === "leg" || x === k) && !(p.k === "a" && assembleiaSemVerba(p.uf)) && tudoPorSair(p, k);
  };
  // deputado federal ou senador em exercício no período (salário e equipe na maior parte dos meses): sem nota na cota, o R$ 0 é o dado publicado
  const emExercicioFederal = (p, r) => (p.k === "d" || p.k === "s") && !!r.mg && r.me >= r.m / 2;
  // nenhum mês de gasto no período em nome de quem não estava em exercício: não é R$ 0. Estorno (valor sem mês de gasto) é valor publicado
  const semMesDeGasto = (p, k) => { const r = (p.per || {})[k]; return !soBolso(p) && !!r && !r.mc && !r.c && !semVerbaCasa(p) && !emExercicioFederal(p, r); };
  // o que escrever no lugar do número dos gastos do mandato quando não há o dado ("" = há o número). Quem só tem o que recebe (soBolso) é tratado à parte
  const gastosTxt = (p, k) => (soBolso(p) ? "" : parciais(p, k).c === 2 ? INC : semVerbaCasa(p) ? "não há" : aEspera(p, k) ? "ainda não publicados" : semViagem(p, k) ? "sem viagens no Portal" : gastosNaoLidos(p, k) ? (((p.per || {})[k] || {}).c ? "só parte do período" : "não publicados") : semMesDeGasto(p, k) ? "—" : "");
  // o número do topo é só o que a pessoa recebe: não há os gastos dela (onde a Câmara não tem verba, o custo está completo)
  const soRecebe = (p, k, r) => soBolso(p) || (!semVerbaCasa(p) && !!gastosTxt(p, k) && r.inc.c !== 2 && !r.cm);
  // governo federal sem nenhuma viagem no arquivo do Portal no ano (campo vsr): não é R$ 0. Só o fato, sem motivo; no período inteiro, a frase diz os anos
  const semViagem = (p, k) => p.k === "e" && k !== "leg" && (p.vsr || []).includes(k) && !(((p.per || {})[k] || {}).c);
  const notaViagens = (p, k) => { const anos = (p.vsr || []).filter((a) => k === "leg" || a === k); return anos.length ? `O Portal da Transparência não traz viagens em nome de ${p.n} em ${listaE(anos)}.` : ""; };
  // mês sem as viagens: o do ano em vsr, sem valor, e passado no ministério
  const semViagemMes = (p, t) => (p.k === "e" || (p.k === "j" && cargoNoMes(p, t[0]) === "e")) && (p.vsr || []).includes(String(Math.floor(t[0] / 100))) && !t[2];
  const gastosNaoLidos = (p, k) => {
    if (verbaNaoLida(p) || foraDosGastos(p, k) || semViagem(p, k)) return true;
    if (p.k === "a") return assembleiaSemVerba(p.uf);
    const c = p.k === "v" ? casaDe(p) : null;
    return !!c && !c.sem_verba && (c.verba_fora || []).some((x) => k === "leg" || x === k);
  };
  const verbaNaoLida = (p) => { const c = legisl(p) ? casaDe(p) : null; return !!c && !c.verba_nome && !c.sem_verba; };
  // Câmara que não tem verba de gabinete (campo sem_verba de camaras.json, hoje Vitória): o texto que a própria Câmara dá
  const semVerbaCasa = (p) => (legisl(p) && (casaDe(p) || {}).sem_verba) || "";
  function pontosDoPeriodo(p, k) {
    const ano = k === "leg" ? null : Number(k);
    // pagamento único do mês (vereador): o valor continua no mês, como a fonte mostra, e a página marca quanto dele fica fora da média
    const un = (mes) => ((UNICOS[p.k] && p.un) || []).filter((x) => x[0] === mes).reduce((s, x) => s + x[1], 0);
    // mês sem valor de gasto: não lido (Assembleia sem os gastos lidos, ano fora da verba) ou sem gasto em nome da pessoa; nunca R$ 0
    const semValor = (ano) => (gastosNaoLidos(p, ano) && !aEspera(p, ano) ? "nao" : semMesDeGasto(p, ano) ? "sem" : null);
    return p.t.filter((t) => ano === null || Math.floor(t[0] / 100) === ano).map((t) => ({ aaaamm: t[0], g: t[1], c: t[2], e: t[3], pes: t[4], ra: t[5] || 0, sv: verbaPendente(p, t[0]) || (semViagemMes(p, t) ? "vsr" : t[2] ? null : semValor(String(Math.floor(t[0] / 100)))), un: un(t[0]) }));
  }
  const nomeMes = (q) => `${MESES[(q.aaaamm % 100) - 1]}/${Math.floor(q.aaaamm / 100)}`;
  function tabela(cabecalho, linhas, rotulo) {
    return h("details", { class: "tabela" }, h("summary", null, "Ver os valores em tabela"),
      rolagem(rotulo || "Valores mês a mês", h("table", null,
        h("thead", null, h("tr", null, cabecalho.map((c) => h("th", null, c)))),
        h("tbody", null, linhas.map((l) => h("tr", null, l.map((v, i) => h("td", { class: i ? "num" : null }, v))))))));
  }
  const svTxt = (sv) => (sv === "vsr" ? "sem viagens no Portal" : sv === "sem" ? "—" : ["atraso", "analise", "espera"].includes(sv) ? "ainda não publicados" : "não publicados");
  function notaEspera(p, meses) {
    const um = meses.length === 1, quem = p.k === "a" ? "deputados" : "vereadores", completo = (casaDe(p) || {}).verba_completo;
    const fim = `${um ? "o mês fica" : "os meses ficam"} fora da média até sair.`;
    // depois do último mês com a verba de quase todos (verba_completo), falta a de boa parte da Casa; até ele, só a desta pessoa
    return completo && meses[0].aaaamm > completo ? `Em ${listaE(meses.map(nomeMes))}, a fonte ainda não tem a verba de boa parte dos ${quem}; ${fim}`
      : `Em ${listaE(meses.map(nomeMes))}, a fonte já tem a verba de outros ${quem}, mas ainda não a de ${p.n}; ${fim}`;
  }
  // os meses à espera, separados pelos dois motivos (uma pessoa pode ter os dois)
  function notasEspera(p, meses) {
    const completo = (casaDe(p) || {}).verba_completo, depois = (q) => !!completo && q.aaaamm > completo;
    return [meses.filter((q) => !depois(q)), meses.filter(depois)].filter((l) => l.length).map((l) => h("li", null, notaEspera(p, l)));
  }
  function notaMensalVereador(p) {
    if (p.k === "v" && p.cid === SP) return "A verba do gabinete entra no mês da nota. O que não é usado num mês pode ser usado nos meses seguintes do mesmo ano, então há meses acima da média. Os últimos meses ainda podem receber notas.";
    const c = casaDe(p) || {};
    // até 2 notas da verba (a segunda costuma explicar o mês: "o mês é o da liquidação, há meses sem liquidação e meses com duas", em Porto Velho); com mais, só a primeira
    const vn = c.verba_notas || [];
    return [...vn.slice(0, vn.length <= 2 ? 2 : 1), c.verba_regra, "Os últimos meses ainda podem mudar."].filter(Boolean).join(" ");
  }
  // governador e vice: a cor da faixa embaixo das colunas, pelo cargo no mês (a mesma do ministro e do deputado)
  const FAIXA_G = { gov: "e", exercicio: "e", vice: "d" };
  // Prefeitura e governo do estado: só o que foi para o bolso (os gastos não são publicados por pessoa)
  function secMensalBolso(p, k, pontos) {
    const caixa = h("div", { class: "grafico" });
    const quando = nomePeriodo(k, false).replace(/^em /, "");
    const lei = leiG(p), nomeValor = lei ? "Salário do cargo" : "Recebeu";
    // os cargos dos meses deste período (a faixa embaixo das colunas só aparece se forem dois)
    const papeis = p.k === "g" && p.tr ? [...new Set(pontos.map((q) => cargoNoMes(p, q.aaaamm)).filter(Boolean))] : [];
    // sem a folha, o mês da troca de cargo tem só parte do salário de cada cargo
    const mesDeData = (d) => Number(d.slice(0, 4)) * 100 + Number(d.slice(5, 7));
    const trocas = p.k === "g" ? p.cg.flatMap(([, de, ate]) => [de, ate]).filter(Boolean).map(mesDeData) : [];
    const e = p.k === "g" ? GOV.porUF[p.uf] || {} : {};
    const fonte = p.k === "g" && !lei && p.o ? h("li", null, "Fonte: ", h("a", { href: p.o, target: "_blank", rel: "noopener" }, `folha de pagamento ${deUF(p.uf)}\u00a0↗`), `, mês a mês desde ${fmtMes(p.ini)}.`) : null;
    // o mês sem dado vizinho dos meses da pessoa: a frase do motivo nas notas. O lugar vazio, só se ela estava no cargo nele (quem já
    // tinha saído não ganha uma coluna "sem dado", que daria a entender um pagamento que faltou)
    const tem = (am) => (p.t || []).some((t) => t[0] === am), vizinho = (am, d) => (d < 0 ? (am % 100 === 1 ? am - 89 : am - 1) : am % 100 === 12 ? am + 89 : am + 1);
    const notasSD = p.k === "g" && !lei ? semDados(e).filter(([am]) => !tem(am) && (k === "leg" || String(Math.floor(am / 100)) === k)
      && (tem(vizinho(am, -1)) || tem(vizinho(am, 1)))) : [];
    const noCargoEm = (am) => p.cg.some(([, de, ate]) => cobreMes(de, ate, am));
    const buracos = notasSD.filter(([am]) => noCargoEm(am));
    const meses = [...pontos, ...buracos.map(([am]) => ({ aaaamm: am, g: 0, vazio: true }))].sort((a, b) => a.aaaamm - b.aaaamm);
    const card = h("article", { class: "cartao", id: "mes-a-mes" },
      h("div", { class: "cartao__cabeca" }, h("div", null, h("h2", { class: "h3" }, lei ? "O salário do cargo mês a mês" : "O que recebeu mês a mês"),
        h("p", { class: "pequeno discreto" }, lei ? `O salário oficial do cargo, pelos dias no cargo, em cada mês, ${quando}.` : `O que ${p.n} recebeu em cada mês, bruto, ${quando}.`))),
      h("div", { class: "legenda" }, h("span", null, h("span", { class: "chave chave--ganha" }), lei ? "Salário do cargo" : "Vai para o bolso"),
        papeis.length > 1 ? papeis.map((c) => h("span", null, h("span", { class: `chave chave--faixa faixa-cargo--${FAIXA_G[c]}` }), `Mês como ${nomeCargoG(c, p.fem)}`)) : null),
      caixa,
      tabela(["Mês", nomeValor], meses.map((q) => [nomeMes(q), q.vazio ? "sem dado" : reais(q.g)])),
      h("ul", { class: "lista nota" },
        p.k === "p" ? h("li", null, "Meses mais altos: férias, 13º ou pagamentos atrasados, que a Prefeitura soma no mês em que paga.") : null,
        p.k === "t" ? h("li", null, "Meses mais altos: 13º, férias ou outras parcelas, que o órgão soma no mês em que paga. As diárias de viagem ficam à parte.") : null,
        p.k === "t" ? h("li", null, "O que entra em cada mês, parcela por parcela, e o link da fonte de cada mês estão em \"Contracheque de cada mês\", abaixo.") : null,
        p.k === "g" && !lei ? h("li", null, "Meses mais altos: 13º, férias ou outros pagamentos, que o Estado soma no mês em que paga.") : null,
        lei && pontos.some((q) => trocas.includes(q.aaaamm)) ? h("li", null, "No mês da troca de cargo, cada cargo conta só os dias nele.") : null,
        papeis.length > 1 ? h("li", null, "A faixa embaixo das colunas mostra o cargo em cada mês.") : null,
        notasSD.map((b) => h("li", null, noCargoEm(b[0]) ? fraseSemDado(b) : b[1])),
        p.k === "p" ? h("li", null, "A Prefeitura publica a folha de cada mês no fim do próprio mês.") : fonte,
        (p.qs || []).length ? h("li", null, "O mês da saída de um cargo, com os acertos, fica de fora (veja a nota no contracheque).") : null,
        lei && e.h ? h("li", null, "Fonte de cada valor: no contracheque, acima.") : null));
    graficoColunas(caixa, meses, [{ k: "g", cls: "seg-ganha" }],
      (q) => (q.vazio ? h("div", null, "Sem dado") : [linhaDica("ganha", reais(q.g), lei ? "salário do cargo" : "recebido"),
        papeis.length > 1 && cargoNoMes(p, q.aaaamm) ? h("div", { class: "pequeno" }, `Neste mês: ${nomeCargoG(cargoNoMes(p, q.aaaamm), p.fem)}`) : null]),
      papeis.length > 1 ? (q) => (q.vazio ? null : FAIXA_G[cargoNoMes(p, q.aaaamm)]) : null);
    return card;
  }
  // Viagens a serviço do governador e do vice (e.vg e e.vgf, de governadores.json), nos estados que publicam por pessoa:
  // diárias e passagens, no mês do início da viagem. São gasto do cargo, à parte do que vai para o bolso. Cada Estado publica
  // de um jeito (a nota da fonte diz o que entra): por isso não há comparação entre estados nem ranking por viagens.
  // e.vg: [[aaaamm, índice em e.oc, diárias, passagens, outros, devoluções, nº de viagens]]; e.vgf: {u, nota, desde, ate}.
  const temViagensG = (p) => p.k === "g" && !!(GOV.porUF[p.uf] || {}).vgf;
  function secViagensG(p) {
    if (!temViagensG(p)) return null;
    const e = GOV.porUF[p.uf], f = e.vgf, todas = e.vg || [];
    const meus = e.oc.map((o, i) => (o.id === p.id ? i : -1)).filter((i) => i >= 0);
    const linhas = todas.filter((x) => meus.includes(x[1])).sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    // as colunas só existem onde a fonte as tem (PB e SE só publicam diárias; o seguro-viagem só aparece em SP)
    const comPassagens = todas.some((x) => x[3] > 0), comOutros = todas.some((x) => x[4] > 0);
    const soma = (ls, i) => ls.reduce((s, x) => s + x[i], 0);
    const valor = (v) => (v > 0 ? reaisC(v) : "—"); // o traço é valor que a fonte não publica (ou que não houve)
    const periodo = `${fmtMes(f.desde)} a ${fmtMes(f.ate)}`;
    const dois = meus.length > 1;
    const cabeca = (primeira) => h("thead", null, h("tr", null, primeira.map((t) => h("th", null, t)),
      h("th", { class: "num" }, "Viagens"), h("th", { class: "num" }, "Diárias"),
      comPassagens ? h("th", { class: "num" }, "Passagens") : null, comOutros ? h("th", { class: "num" }, "Outros") : null));
    const celulas = (v, d, ps, o) => [h("td", { class: "num" }, String(v)), h("td", { class: "num" }, valor(d)),
      comPassagens ? h("td", { class: "num" }, valor(ps)) : null, comOutros ? h("td", { class: "num" }, valor(o)) : null];
    const cargo = (i) => maiuscula(nomeCargoG(e.oc[i].c, p.fem));
    const topo = [h("p", { class: "rotulo" }, "Gastos do cargo, à parte"),
      h("h2", { id: "t-viagens" }, `Viagens a serviço de ${p.n}`),
      h("p", { class: "discreto" }, `Diárias${comPassagens ? " e passagens" : ""} pagas pelo Estado, de ${periodo}, pela fonte oficial. São gasto do cargo, à parte do que vai para o bolso: não entram no total acima.`)];
    const notas = [
      h("p", { class: "nota" }, "Cada Estado publica as viagens de um jeito (o que entra está na nota da fonte, abaixo): por isso elas não são comparadas entre estados."),
      h("p", { class: "nota" }, /avião oficial/i.test(f.nota || "") ? "Viagens em avião oficial aparecem sem o custo do voo, que o Estado não publica. O traço (—) é valor não publicado." : "O traço (—) é valor não publicado."),
      h("p", { class: "nota" }, `${f.nota || ""} `, h("a", { href: f.u, target: "_blank", rel: "noopener" }, "Fonte\u00a0oficial\u00a0↗")),
      linhaForaDeDia(`viagens/${p.uf}`)].filter(Boolean);
    if (!linhas.length) {
      return h("section", { class: "bloco", id: "viagens", "aria-labelledby": "t-viagens" }, ...topo,
        h("p", null, `A fonte não mostra viagem de ${p.n} no período de ${periodo}.`), ...notas);
    }
    const total = { v: soma(linhas, 6), d: soma(linhas, 2), p: soma(linhas, 3), o: soma(linhas, 4) };
    const porCargo = meus.map((i) => [i, linhas.filter((x) => x[1] === i)]).filter(([, ls]) => ls.length);
    return h("section", { class: "bloco", id: "viagens", "aria-labelledby": "t-viagens" }, ...topo,
      h("div", { class: "estatisticas" },
        estatistica("Viagens", num(total.v, 0), `de ${periodo}`),
        estatistica("Diárias", total.d > 0 ? reais(total.d) : "—", total.d > 0 ? "valor pago" : "não publicado"),
        comPassagens ? estatistica("Passagens", total.p > 0 ? reais(total.p) : "—", total.p > 0 ? "valor pago" : "não publicado") : null),
      dois ? rolagem("Viagens por cargo", h("table", { class: "tabela-gov" }, cabeca(["Cargo"]),
        h("tbody", null, porCargo.map(([i, ls]) => h("tr", null, h("td", null, cargo(i)), celulas(soma(ls, 6), soma(ls, 2), soma(ls, 3), soma(ls, 4))))))) : null,
      h("details", { class: "tabela", ontoggle: (ev) => { if (ev.target.open) evento("abrir_detalhe", { categoria: "viagens_governador", casa: "governador" }); } },
        h("summary", null, `Ver os meses com viagem (${new Set(linhas.map((x) => x[0])).size})`),
        rolagem("Viagens mês a mês", h("table", { class: "tabela-gov" }, cabeca(dois ? ["Mês do início", "Cargo"] : ["Mês do início"]),
          h("tbody", null, linhas.map((x) => h("tr", null, h("td", null, fmtMes(x[0])), dois ? h("td", null, cargo(x[1])) : null, celulas(x[6], x[2], x[3], x[4]))))))),
      ...notas);
  }
  // o mês depois de media_ate da parte: o valor lançado até agora, com a marca
  // no cargo somado, os meses no ministério não são cortados
  const marcaParcial = (p, q, x) => { const ate = (mediaAte(p) || {})[x]; return ate && q.aaaamm > ate && !(p.k === "j" && cargoNoMes(p, q.aaaamm) === "e") ? " (parcial)" : ""; };
  // uma frase por parte com meses parciais no período, com o motivo de cada uma
  function notasParciais(p, k) {
    const r = resumo(p, k), ate = mediaAte(p);
    if (!r || !ate) return null;
    const longo = (m) => `${MESES_LONGOS[(m % 100) - 1]} de ${Math.floor(m / 100)}`;
    const gastos = p.k === "j" ? "dos gastos" : "da cota";
    const partes = [
      ["c", `A média ${gastos}`, casaMedia(p) === "d" ? "a Câmara aceita notas por 90 dias, e os meses seguintes ainda estão incompletos" : "os meses seguintes ainda recebem notas e estão incompletos"],
      ["g", "A média do que vai para o bolso", "o 13º sai depois, e os meses seguintes ainda estão incompletos"],
      ["e", "A média da equipe", "a folha da equipe sai depois, e os meses seguintes ainda estão incompletos"],
    ];
    return partes.filter(([x]) => r.inc[x]).map(([x, sujeito, motivo]) => h("li", null, r.inc[x] === 2
      ? `${sujeito} ainda não sai neste período: ${motivo.replace("os meses seguintes", "os meses")}. Eles entram no total, mas não na média.`
      : `${sujeito} vai até ${longo(ate[x])}: ${motivo}. Eles entram no total, mas não na média.`));
  }
  function secMensal(p, k) {
    const pontos = pontosDoPeriodo(p, k).filter((q) => q.g || q.c);
    if (!pontos.length) return null;
    if (soBolso(p)) return secMensalBolso(p, k, pontos);
    const caixa = h("div", { class: "grafico" });
    const card = h("article", { class: "cartao", id: "mes-a-mes" },
      h("div", { class: "cartao__cabeca" }, h("div", null, h("h2", { class: "h3" }, "Custo mês a mês"),
        h("p", { class: "pequeno discreto" }, `O que foi para o bolso e os ${gastosNome(p).toLowerCase()} em cada mês, ${nomePeriodo(k, false).replace(/^em /, "")}. A equipe do gabinete aparece à parte.`))),
      h("div", { class: "legenda" }, h("span", null, h("span", { class: "chave chave--ganha" }), "Vai para o bolso"), h("span", null, h("span", { class: "chave chave--custa" }), gastosNome(p)),
        p.k === "j" ? p.cg.map((c) => h("span", null, h("span", { class: `chave chave--faixa faixa-cargo--${S.porId.get(c.id) ? S.porId.get(c.id).k : "e"}` }), `Mês como ${c.g.split(/[ -]/)[0].toLowerCase()}`)) : null),
      caixa,
      tabela(["Mês", "Bolso", gastosNome(p), "Custo total"], pontos.map((q) => (q.sv ? [nomeMes(q), `${reais(q.g)}${marcaParcial(p, q, "g")}`, svTxt(q.sv), `${reais(q.g)}, sem os gastos`]
        : folhaRio(p) && !q.g ? [nomeMes(q), "—", `${reais(q.c)}${marcaParcial(p, q, "c")}`, `${reais(q.c)}, sem o salário`] : [nomeMes(q), `${reais(q.g)}${q.un ? " *" : ""}${marcaParcial(p, q, "g")}`, `${reais(q.c)}${marcaParcial(p, q, "c")}`, `${q.ra ? "≈ " : ""}${reais(q.g + q.c)}${marcaParcial(p, q, "g") || marcaParcial(p, q, "c")}`]))),
      h("ul", { class: "lista nota" },
        notasParciais(p, k),
        pontos.some((q) => q.ra) ? h("li", null, casaBase(p) === "d"
          ? "≈ O auxílio-moradia é informado por ano. Dividimos o total pelos meses com salário, então o valor de cada mês é aproximado."
          : "≈ Passagens, correios e outros gastos do Senado são informados por ano. Dividimos o total pelos meses com salário, então o valor de cada mês é aproximado.") : null,
        (casaBase(p) !== "d" && !legisl(p)) || p.k === "j" ? h("li", null, "Os meses mais altos costumam ter o 13º salário (ou uma parcela dele) ou as férias.") : null,
        p.k === "d" ? h("li", null, "Junho e dezembro costumam ser mais altos: a Câmara paga o 13º em duas parcelas, nesses meses.") : null,
        p.k === "a" && (casaDe(p) || {}).subsidio_folha ? h("li", null, "Meses mais altos: férias, 13º ou pagamentos atrasados, que a Assembleia soma no mês em que paga.") : null,
        legisl(p) && ocupacaoTxt(p) ? h("li", null, `Mês com salário menor: o ${cargoCurto(p)} ficou só parte do mês no cargo.`) : null,
        pontos.some((q) => q.un) ? h("li", null, `* ${listaE(pontos.filter((q) => q.un).map((q) => `${nomeMes(q)} inclui ${reais(q.un)}`))} de pagamento único, que fica fora da média por mês (veja “Pago de uma vez”, acima).`) : null,
        pontos.some((q) => q.sv === "nao") ? h("li", null, `Os gastos do mandato não aparecem na fonte que lemos da ${(casaDe(p) || {}).casa || "Câmara"}: a coluna mostra “não publicados”, e não R$ 0.`) : null,
        pontos.some((q) => q.sv === "atraso") ? h("li", null, `A ${(casaDe(p) || {}).casa || "Câmara"} publica a verba com atraso em relação à folha: os meses mais recentes mostram “ainda não publicados”, e não R$ 0. A média por mês não conta esses meses.`) : null,
        pontos.some((q) => q.sv === "analise") ? h("li", null, `A ${(casaDe(p) || {}).casa || "Assembleia"} ainda não publicou a prestação de contas da verba de gabinete de ${listaE(pontos.filter((q) => q.sv === "analise").map(nomeMes))}: ${pontos.filter((q) => q.sv === "analise").length === 1 ? "esse mês mostra" : "esses meses mostram"} “ainda não publicados”, e não R$ 0. O salário aparece e a média por mês da verba não conta ${pontos.filter((q) => q.sv === "analise").length === 1 ? "esse mês" : "esses meses"}.`) : null,
        notasEspera(p, pontos.filter((q) => q.sv === "espera")),
        // ganha_ate: a parte do que vai para o bolso publicada depois da folha (no Rio, o vale-alimentação). Os meses depois dele já saem da média
        p.k === "v" && (casaDe(p) || {}).ganha_ate && pontos.some((q) => q.aaaamm > casaDe(p).ganha_ate) ? h("li", null, `A média por mês do que vai para o bolso vai até ${fmtMes(casaDe(p).ganha_ate)}. Os meses seguintes estão sem ${casaDe(p).ganha_falta || "uma das partes"} e ficam fora dessa média.`) : null,
        pontos.some((q) => q.sv === "vsr") ? h("li", null, notaViagens(p, k)) : null,
        pontos.some((q) => q.sv === "sem") ? h("li", null, `“—”: nesses meses a fonte não traz gasto em nome de ${p.n}.`) : null,
        pontos.some((q) => q.sv === "falta") ? h("li", null, `A fonte que lemos da ${(casaDe(p) || {}).casa || "Câmara"} não tem a verba de ${listaE(pontos.filter((q) => q.sv === "falta").map(nomeMes))}: ${pontos.filter((q) => q.sv === "falta").length === 1 ? "esse mês mostra" : "esses meses mostram"} “não publicados”, e não R$ 0. A média por mês não conta ${pontos.filter((q) => q.sv === "falta").length === 1 ? "esse mês" : "esses meses"}.`) : null,
        p.k === "j" ? h("li", null, "A faixa embaixo das colunas mostra em qual cargo a pessoa estava em cada mês.") : null,
        p.k === "e" ? h("li", null, "As viagens entram no mês em que começaram. Os salários saem no Portal com uns 2 meses de atraso.")
          : legisl(p) ? h("li", null, notaMensalVereador(p))
          : p.k === "t" ? h("li", null, "O que entra em cada mês, parcela por parcela, e o link da fonte de cada mês estão em \"Contracheque de cada mês\", abaixo.")
          // no Congresso com meta.media_ate, quem diz até onde vai a cota é a nota dos meses parciais (notasParciais), só no período que os contém
          : mediaAte(p) ? null : h("li", null, "Os 3 últimos meses ainda podem receber notas da cota.")));
    graficoColunas(caixa, pontos,
      [{ k: "g", cls: "seg-ganha" }, { k: "c", cls: "seg-custa" }],
      (q) => [linhaDica("ganha", `${reais(q.g)}${marcaParcial(p, q, "g")}`, "para o bolso"), q.sv ? h("div", { class: "pequeno" }, `${gastosNome(p)}: ${svTxt(q.sv)}`) : linhaDica("custa", `${reais(q.c)}${marcaParcial(p, q, "c")}`, `em ${gastosNome(p).toLowerCase()}`),
        h("div", null, q.sv ? "Custo total, sem os gastos " : "Custo total ", h("strong", null, reais(q.g + q.c))),
        q.ra ? h("div", { class: "pequeno" }, `≈ inclui ${reais(q.ra)} de valores informados por ano, divididos por mês`) : null,
        q.un ? h("div", { class: "pequeno" }, `inclui ${reais(q.un)} de pagamento único (fora da média por mês)`) : null,
        p.k === "j" && cargoNoMes(p, q.aaaamm) ? h("div", { class: "pequeno" }, cargoNoMes(p, q.aaaamm) === "e" ? "Neste mês: ministro" : "Neste mês: no Congresso") : null],
      p.k === "j" ? (q) => cargoNoMes(p, q.aaaamm) : null);
    return card;
  }
  function secEquipe(p, k) {
    const r = resumo(p, k);
    const pontos = pontosDoPeriodo(p, k).filter((q) => q.e);
    if (!r || !(r.em || r.inc.e === 2) || !pontos.length) return null;
    const ateE = (mediaAte(p) || {}).e, parcial = (q) => (ateE && q.aaaamm > ateE ? " (parcial)" : "");
    const C = colegas(grupo(p), k);
    const cv = legisl(p) ? casaDe(p) : null;
    const maxCargo = p.eq ? Math.max(...p.eq.c.map(([, n]) => n)) : 0;
    const caixa = h("div", { class: "grafico" });
    const card = h("article", { class: "cartao", id: "equipe" },
      h("div", { class: "cartao__cabeca" }, h("div", null, h("h2", { class: "h3" }, "Equipe do gabinete"),
        h("p", { class: "pequeno discreto" }, `Dinheiro público que paga as pessoas que trabalham para ${p.n}. Não vai para o bolso de ${p.n}.`))),
      avisoEquipe(p),
      h("div", { class: "estatisticas" },
        estatistica("Custo da equipe por mês", equipeTxt(r), mediaAteTxt(p, r, "e") || (C.em && r.inc.e !== 2 ? `Mediana: ${reais(C.em)}` : null)),
        estatistica("Pessoas", pessoasNum(r), r.inc.e === 2 ? "" : r.pessoas === null ? SEM_CONTAGEM : C.pessoas ? `Mediana: ${num(C.pessoas, 0)}` : null),
        estatistica("Média por pessoa", r.porPessoa ? reais(r.porPessoa) : "—", C.porPessoa ? `Mediana: ${reais(C.porPessoa)}` : null)),
      caixa,
      tabela(["Mês", "Custo da equipe", "Pessoas", "Por pessoa"], pontos.map((q) => [nomeMes(q), `${reais(q.e)}${parcial(q)}`, q.pes ? String(q.pes) : "—", q.pes ? reais(q.e / q.pes) : "—"]), "Equipe do gabinete, mês a mês"),
      p.eq && p.eq.c.length ? h("div", { class: "barras" }, h("div", { class: "barras__cabeca" }, h("span", null, `Cargos${emMesEquipe(cv)}`), h("span", null, "Pessoas")),
        p.eq.c.map(([cargo, n]) => barra(cargo, String(n), n / maxCargo, "barra__fill--equipe"))) : null,
      h("p", { class: "nota" }, cv ? `${cv.equipe_nota || `Assessores do gabinete, pela folha de pagamento da ${nomeCasa(p)}.`} Contamos quem recebeu no mês, mesmo que só parte dele.` : casaBase(p) === "d"
        ? "Na Câmara, a verba de gabinete paga até 25 secretários parlamentares: até R$ 165,8 mil por mês em 2026 (R$ 133,2 mil em 2025, R$ 125,5 mil em 2024 e R$ 118,4 mil em 2023). Contamos quem trabalhou no gabinete em cada mês, mesmo que só parte dele."
        : "No Senado, os assessores são pagos direto pela folha. Ligamos a folha à lotação de cada comissionado: é uma estimativa, mais precisa nos meses recentes."));
    graficoColunas(caixa, pontos, [{ k: "e", cls: "seg-equipe" }],
      (q) => [linhaDica("equipe", `${reais(q.e)}${parcial(q)}`, "com a equipe"), q.pes ? h("div", null, `${q.pes} pessoas · `, h("strong", null, reais(q.e / q.pes)), " por pessoa") : null]);
    return card;
  }
  // Vereador (ou deputado estadual): a Casa publica quem trabalha em cada gabinete (retrato do mês), mas não os salários
  function secEquipeVereador(p) {
    if (!p.eq) return null;
    const c = casaDe(p), sp = p.k === "v" && p.cid === SP;
    const med = mediana(S.D.p.filter((q) => grupo(q) === grupo(p) && q.eq).map((q) => q.eq.n));
    const max = Math.max(...p.eq.c.map(([, n]) => n));
    return h("article", { class: "cartao", id: "equipe" },
      h("div", { class: "cartao__cabeca" }, h("div", null, h("h2", { class: "h3" }, "Equipe do gabinete"),
        h("p", { class: "pequeno discreto" }, `Quem trabalha para ${p.n}${emMesEquipe(c) ? `,${emMesEquipe(c)}` : ""}. É pago com dinheiro público, mas não vai para o bolso de ${p.n}.`))),
      h("div", { class: "estatisticas" },
        estatistica("Pessoas", String(p.eq.n), med ? `Mediana dos ${p.k === "a" ? "deputados" : "vereadores"}: ${num(med, 0)}` : null),
        estatistica("Custo da equipe", "não publicado", sp ? "a Câmara só mostra os salários para quem informa um CPF" : `a ${nomeCasa(p)} não publica`)),
      h("div", { class: "barras" }, h("div", { class: "barras__cabeca" }, h("span", null, "Cargo"), h("span", null, "Pessoas")),
        p.eq.c.map(([cargo, n]) => barra(cargo, String(n), n / max, "barra__fill--equipe"))),
      h("p", { class: "nota" }, sp ? "Cargos de confiança, escolhidos pelo vereador. “Servidor cedido” é funcionário de outro órgão público emprestado à Câmara. A lista é da Câmara, atualizada todo mês; mostramos o mês mais recente."
        : `${c.equipe_nota || `Assessores do gabinete, pela folha de pagamento da ${nomeCasa(p)}.`} Mostramos o mês mais recente.`));
  }
  // ---------------------------------------------------------------- detalhe dos gastos por tipo
  function divisorCat(r, cat) { return naMedia(r, ORDEM_GANHA.includes(cat) ? "g" : ORDEM_EQUIPE.includes(cat) ? "e" : "c"); }
  const emFechamento = (r, cat) => !divisorCat(r, cat) && !!catsFora(r)[cat];
  // [[nome do tipo, total no período], ...] de uma categoria, com "Outros tipos" para o que sobra
  function detalheCat(p, k, cat) {
    const r = resumo(p, k);
    const d = (p.dt && p.dt[k] && p.dt[k][cat]) || [];
    if (!r || !d.length) return null;
    const base = cat === "fornecedores" ? "verba_gabinete" : cat; // fornecedores: a mesma verba, dividida por quem recebeu
    const total = r.cats[base] || 0;
    const linhas = d.map(([i, v]) => [typeof i === "number" ? meta().tipos[i] : i, v]);
    const resto = total - linhas.reduce((a, [, v]) => a + v, 0);
    if (total && resto > 0 && resto / total >= 0.005) linhas.push([cat === "fornecedores" ? "Outros fornecedores" : "Outros tipos", resto]);
    // o total do período leva os meses em lançamento e a média não: os tipos entram na proporção do que está nos meses fechados
    const forada = catsFora(r)[base] || 0, fechado = total - forada, dv = divisorCat(r, base);
    if (forada && (!dv || fechado <= 0)) return null;
    return { total, linhas, div: (dv || 1) * (forada ? total / fechado : 1) };
  }
  const pctTxt = (v, total) => { const x = total ? (v / total) * 100 : 0; return x < 1 ? "<1%" : `${num(x, 0)}%`; };
  const viagensPorMes = (p, k) => { const r = resumo(p, k); return p.nv && p.nv[k] && r ? p.nv[k] / r.m : null; };
  // os maiores tipos de gasto por mês (para a imagem): [[nome, valor por mês], ...]
  function maioresGastos(p, k, n) {
    const itens = [];
    for (const c of ORDEM_CUSTA) {
      const det = detalheCat(p, k, c);
      if (det) det.linhas.forEach(([t, v]) => { if (t !== "Outros tipos") itens.push([t, v / det.div]); });
    }
    return itens.sort((a, b) => b[1] - a[1]).slice(0, n);
  }
  // ================================================================== presença e projetos (deputados federais e senadores)
  // site/dados/atividade.json (um arquivo; só é lido na página de deputado federal, de senador e de quem foi ministro e parlamentar):
  // desde 01/02/2023, pelos dados abertos oficiais. Presença: na Câmara, por DIA com sessão deliberativa no Plenário; no Senado, por
  // VOTAÇÃO NOMINAL (os dados abertos do Senado não trazem a presença por sessão). As duas contas são diferentes: nunca lado a
  // lado nem comparadas. Projetos: PL, PLP, PEC, PDL e projeto de resolução, como primeiro autor (separando "homenagem ou data" dos
  // demais, com os que viraram norma de cada grupo) e como coautor. "X de Y", sem porcentagem, sem cor, sem ranking, sem média
  // do grupo e sem somar os tipos num total de projetos.
  // "carregando" e "falhou" são coisas diferentes: com o arquivo ausente (404), com resposta que não é o que se espera ou sem rede, `falhou` fica
  // true e a seção para de pedir (antes, a promessa resolvia com null, a seção se recriava e agendava a mesma promessa, sem fim)
  const ATIV = { pedido: null, dados: null, falhou: false };
  function carregarAtividade() {
    if (!ATIV.pedido) ATIV.pedido = lerJSON("/dados/atividade.json").then((d) => { ATIV.dados = d && d.p ? d : null; ATIV.falhou = !ATIV.dados; return ATIV.dados; }, () => { ATIV.falhou = true; return null; });
    return ATIV.pedido;
  }
  // o registro é o do parlamentar (dep-<id> ou sen-<código>); na página de "tudo junto" (ministro e parlamentar), o do mandato
  const idAtividade = (p) => (p.k === "d" || p.k === "s" ? p.id : p.k === "j" && p.cg && p.cg[1] ? p.cg[1].id : null);
  const pedidoAtividade = (p) => (idAtividade(p) ? carregarAtividade() : null);
  // "Licença para Tratamento de Saúde" → "licença para tratamento de saúde" (Mesa, Casa e País continuam com maiúscula)
  const minuscula1 = (t) => String(t || "").toLowerCase().replace(/\b(mesa|casa|país)\b/g, (x) => x.charAt(0).toUpperCase() + x.slice(1));
  function secAtividade(p) {
    const id = idAtividade(p);
    if (!id) return null;
    if (!ATIV.dados && ATIV.falhou) { // não deu para carregar: uma linha discreta, com um botão para tentar de novo (só quando a pessoa clica)
      const falha = h("section", { class: "bloco", id: "atividade" }, h("p", { class: "discreto" }, "Não foi possível carregar a presença e os projetos agora. ",
        h("button", { type: "button", class: "link-botao", onclick: () => { ATIV.pedido = null; ATIV.falhou = false; falha.replaceWith(secAtividade(p)); } }, "Tentar de novo")));
      return falha;
    }
    if (!ATIV.dados) { // ainda não chegou: um espaço no lugar, trocado quando chegar
      const vaga = h("section", { class: "bloco", id: "atividade" }, h("p", { class: "discreto" }, "Carregando a presença e os projetos…"));
      carregarAtividade().then(() => { if (vaga.isConnected) { const nova = secAtividade(p); if (nova) vaga.replaceWith(nova); else vaga.remove(); } });
      return vaga;
    }
    const A = ATIV.dados, r = A.p[id], M = A.meta;
    if (!r || (!r.pr && !r.pj)) return null;
    const senado = String(id).startsWith("sen-");
    const desde = `${MESES[Number(M.desde.slice(5, 7)) - 1]}/${M.desde.slice(0, 4)}`;
    const motivos = (pm) => Object.entries(pm || {}).sort((a, b) => b[1] - a[1]).map(([m, n]) => `${minuscula1(m)}: ${n}`).join("; ");
    const fonteA = (txt, url) => h("a", { href: url, target: "_blank", rel: "noopener" }, `${txt}\u00a0↗`);
    // ---- presença
    let presenca = null;
    if (r.pr) {
      const pr = r.pr, mot = motivos(r.pm);
      const porAno = Object.entries(r.pa || {}).sort(([a], [b]) => a.localeCompare(b)).filter(([, v]) => v && v[0]);
      presenca = [
        h("h3", { class: "h3" }, senado ? "Presença nas votações nominais do Plenário" : "Presença nos dias de sessão do Plenário"),
        senado
          ? h("p", null, `Das ${num(pr[0], 0)} votações nominais no Plenário em que estava no mandato: presente em ${num(pr[1], 0)} (votou, presidiu ou registrou presença sem votar), ausente com motivo registrado em ${num(pr[2], 0)}${mot ? ` (${mot})` : ""}, não compareceu em ${num(pr[3], 0)}${pr[4] ? `; outra situação em ${num(pr[4], 0)}` : ""}.`)
          : h("p", null, `Teve presença em ${num(pr[1], 0)} dos ${num(pr[0], 0)} dias com sessão deliberativa no Plenário em que estava no mandato. Ausências justificadas: ${num(pr[2], 0)}${mot ? ` (${mot})` : ""}. Ausências sem justificativa: ${num(pr[3], 0)}.`),
        porAno.length > 1 ? h("p", { class: "discreto pequeno" }, `Por ano, presença em ${senado ? "votações" : "dias com sessão"}: `, porAno.map(([ano, v], i) => [i ? " · " : "", `${ano}: ${num(v[1], 0)} de ${num(v[0], 0)}`])) : null,
        h("p", { class: "nota" }, senado ? "O Senado não publica a presença por sessão nos dados abertos: esta conta é por votação nominal, e não por dia de sessão." : "Esta conta é por dia com sessão deliberativa no Plenário, pela presença que a própria Câmara registra.",
          ` Dados até ${dataBR(senado ? M.senado_votacoes_ate : M.camara_presenca_ate)}. Fonte: `, fonteA(senado ? "dados abertos do Senado (votações)" : "Câmara dos Deputados (presença por dia)", senado ? M.fontes.senado_votacoes : M.fontes.camara_presenca), "."),
      ];
    }
    // ---- projetos
    const tipos = Object.keys(M.tipos || {}).filter((t) => r.pj && r.pj[t] && r.pj[t].some((v) => v));
    const cel = (rot, n, v) => h("td", { class: "num", "data-rotulo": rot }, h("strong", null, num(n, 0)), h("small", { class: "tabela-gov__obs" }, v ? `${num(v, 0)} ${v === 1 ? "virou norma" : "viraram norma"}` : "nenhum virou norma"));
    const nj = (r.nj || []).slice().sort((a, b) => String(b[3]).localeCompare(String(a[3])));
    const linkNorma = (cod) => (senado ? M.fontes.senado_materia : M.fontes.camara_proposicao).replace("{codigo}", encodeURIComponent(cod));
    const projetos = tipos.length || nj.length ? [
      h("h3", { class: "h3" }, "Projetos apresentados desde " + desde),
      h("p", { class: "discreto" }, "Projetos que podem virar norma, como primeiro autor e como coautor, separados por tipo (um projeto de homenagem e uma emenda à Constituição não são a mesma coisa, por isso não há um total). \"Os demais\" são os que não são homenagem ou data."),
      // no celular cada tipo vira um bloco com os rótulos (sem rolagem para o lado): ver .tabela-projetos, no estilo.css
      tipos.length ? h("table", { class: "tabela-gov tabela-projetos" }, h("caption", { class: "visualmente-oculto" }, "Projetos por tipo"),
        h("thead", null, h("tr", null, h("th", null, "Tipo"), h("th", { class: "num" }, "Como primeiro autor"), h("th", { class: "num" }, "Homenagens e datas"), h("th", { class: "num" }, "Os demais"), h("th", { class: "num" }, "Como coautor"))),
        h("tbody", null, tipos.map((t) => { const [pa, hom, norma, normaHom, co] = r.pj[t];
          return h("tr", null, h("td", null, h("strong", null, t), h("small", { class: "tabela-gov__obs" }, M.tipos[t])),
            h("td", { class: "num", "data-rotulo": "Como primeiro autor" }, num(pa, 0)), cel("Homenagens e datas", hom, normaHom), cel("Os demais", pa - hom, norma - normaHom), h("td", { class: "num", "data-rotulo": "Como coautor" }, num(co, 0))); }))) : null,
      nj.length ? h("details", { class: "tabela", ontoggle: (ev) => { if (ev.target.open) evento("abrir_detalhe", { categoria: "atividade_normas", casa: casaTxt(p) }); } },
        h("summary", null, `Ver os ${nj.length} que viraram norma (como primeiro autor)`),
        h("ul", { class: "lista" }, nj.map(([ident, cod, hom, data]) => h("li", null, fonteA(ident, linkNorma(cod)), " ",
          h("small", { class: "discreto" }, [data ? dataBR(data) : null, hom ? "homenagem ou data" : null].filter(Boolean).join(" · ")))))) : null,
      h("ul", { class: "lista nota" },
        h("li", null, M.regra_homenagem),
        h("li", null, "Conta o projeto que virou norma ele mesmo; quando vários tramitam juntos, a norma fica com o principal."),
        senado ? h("li", null, "Na PEC, o Senado lista como autores todos os que assinaram: por isso o número de coautor de PEC é alto.") : null,
        h("li", null, `Tipos: PL (projeto de lei), PLP (lei complementar), PEC (emenda à Constituição), PDL (decreto legislativo) e projeto de resolução (${senado ? "PRS" : "PRC"}). Situação dos projetos em ${dataBR(String(M.gerado_em).slice(0, 10))}. Fontes: `,
          senado ? fonteA("dados abertos do Senado (projetos)", M.fontes.senado_projetos.replace("?codigoParlamentarAutor={codigo}", "")) : [fonteA("projetos", M.fontes.camara_projetos), ", ", fonteA("autores", M.fontes.camara_autores)], ".")),
    ] : null;
    if (!presenca && !projetos) return null;
    return recolherNoCelular(h("section", { class: "bloco", id: "atividade", "aria-labelledby": "t-atividade" },
      h("p", { class: "rotulo" }, `No mandato desde ${desde}`),
      h("h2", { id: "t-atividade" }, "Presença e projetos"),
      h("p", { class: "discreto" }, `Os números como os dados abertos oficiais trazem, sem nota nem comparação. ${senado ? "Senador" : p.k === "j" ? "Parlamentar" : "Deputado federal"}: só o tempo em que estava no mandato conta.`),
      h("article", { class: "cartao" }, presenca, projetos)), "atividade", "Ver presença e projetos");
  }
  // ================================================================== bens declarados à Justiça Eleitoral (TSE)
  // site/dados/bens.json (quem tem página: dep-, sen-, gov-, est-, ver-, pre-) e site/dados/bens-interior/<uf>.json (CE, PB, ES e PE: vereadores,
  // prefeito e vice de cada cidade, pelo nome). Só existem a partir de 26/10/2026 (regra eleitoral; o dados não os grava antes): o gerar.mjs põe
  // <meta name="dados-bens"> com o que existe ("br" e as UFs do interior), e sem ela o app nem pede o arquivo: nada aparece (nem título, nem aviso).
  // É o que a pessoa DECLAROU ao TSE ao se candidatar: só o tipo e o valor, em geral o valor de compra (e não o de mercado de hoje), e a Justiça
  // Eleitoral não confere. Sem ranking, sem "mais rico", sem média, sem comparação e sem evolução entre eleições; fora da imagem de compartilhar e
  // dos números de destaque; nunca somado aos salários nem aos gastos do cargo (é patrimônio declarado, não dinheiro público).
  // Registro: [ano, total, itens, imóveis, veículos, aplicações e depósitos, participações em empresas, outros, ue, sq]
  const BENS = { pedidos: {}, dados: {}, falhou: {} }; // falhou[chave]: o arquivo não veio (404, rede ou formato errado): para de pedir, e nada aparece
  const temBens = (chave) => ((document.querySelector('meta[name="dados-bens"]') || {}).content || "").split(/\s+/).includes(chave);
  function carregarBens(chave) {
    if (!chave || !temBens(chave)) return Promise.resolve(null);
    if (!BENS.pedidos[chave]) BENS.pedidos[chave] = lerJSON(chave === "br" ? "/dados/bens.json" : `/dados/bens-interior/${chave}.json`)
      .then((d) => { if (d && d.meta && (d.p || d.m)) return (BENS.dados[chave] = d); BENS.falhou[chave] = true; return null; }, () => { BENS.falhou[chave] = true; return null; });
    return BENS.pedidos[chave];
  }
  const COM_BENS = ["d", "s", "g", "a", "v", "p"]; // os tipos de pessoa que podem ter o bloco (o id tem de estar em bens.json)
  const pedidoBens = (p) => (COM_BENS.includes(p.k) ? carregarBens("br") : null);
  const nomeTipoBem = (meta, i) => (Array.isArray(meta.grupos) ? meta.grupos : Object.values(meta.grupos || {}))[i] || "";
  // o link da declaração no DivulgaCandContas: o modelo e os códigos vêm do arquivo (meta.link, meta.regiao, meta.eleicao)
  function linkBens(meta, reg, uf) {
    const [ano, , , , , , , , ue, sq] = reg, regiao = (meta.regiao || {})[uf], eleicao = (meta.eleicao || {})[ano];
    if (!meta.link || !regiao || !eleicao || !sq) return null;
    return [["regiao", regiao], ["uf", uf], ["eleicao", eleicao], ["sq", sq], ["ano", ano], ["ue", ue]].reduce((u, [k, v]) => u.split(`{${k}}`).join(String(v)), meta.link);
  }
  function leituraBens(meta, reg) {
    const [ano, total, itens] = reg, tipos = [];
    for (let i = 0; i < 5; i++) if (reg[3 + i] > 0) tipos.push(`${nomeTipoBem(meta, i).toLowerCase()} ${reaisC(reg[3 + i])}`);
    return { ano, total, itens, tipos, sem: !itens && !total };
  }
  const fraseBens = (r) => (r.sem ? `Na candidatura de ${r.ano}, não declarou bens à Justiça Eleitoral.`
    : `Na candidatura de ${r.ano}, declarou ao TSE bens que somam ${reaisC(r.total)}, em ${r.itens} ${r.itens === 1 ? "item" : "itens"}${r.tipos.length ? `: ${r.tipos.join("; ")}` : ""}.`);
  const AVISO_BENS = "Declaração feita pela própria pessoa ao se candidatar. Os valores são os informados por ela, em geral o valor de compra, e não o valor de mercado de hoje; a Justiça Eleitoral não confere esses valores.";
  const linkTSE = (url, conjunto) => (url ? h("a", { href: url, target: "_blank", rel: "noopener" }, conjunto ? "Ver os dados no TSE ↗" : "Ver a declaração no TSE ↗") : null);
  // a página da pessoa: um bloco à parte, perto do fim
  // o registro do dia (contrato com o dados): a partir de el.de (dia de Brasília) vale o de el.p (null = sem bloco, nunca a declaração velha), senão o de p
  const bensDoDia = (B, id) => (B.el && hojeBR() >= B.el.de && B.el.p && id in B.el.p ? B.el.p[id] : (B.p && B.p[id]) || null);
  function secBens(p) {
    if (!COM_BENS.includes(p.k) || !temBens("br")) return null;
    if (!BENS.dados.br && BENS.falhou.br) return null; // o arquivo não veio: nada na tela (o bloco é opcional) e sem pedir de novo
    if (!BENS.dados.br) { // ainda não chegou: nada na tela, e o bloco entra quando chegar (se a pessoa tiver)
      const vaga = h("section", { class: "bloco", id: "bens", hidden: true });
      carregarBens("br").then(() => { if (vaga.isConnected) { const nova = secBens(p); if (nova) vaga.replaceWith(nova); else vaga.remove(); } });
      return vaga;
    }
    const B = BENS.dados.br, reg = bensDoDia(B, p.id);
    if (!reg) return null;
    const r = leituraBens(B.meta, reg);
    return h("section", { class: "bloco", id: "bens", "aria-labelledby": "t-bens" },
      h("p", { class: "rotulo" }, `Declarado ao se candidatar em ${r.ano}`),
      h("h2", { id: "t-bens" }, "Bens declarados à Justiça Eleitoral"),
      h("article", { class: "cartao bens" },
        h("p", { class: "bens__frase" }, fraseBens(r)),
        h("p", { class: "nota" }, AVISO_BENS, " ", linkBens(B.meta, reg, p.uf) ? linkTSE(linkBens(B.meta, reg, p.uf)) : linkTSE((B.meta.fontes || {})[reg[0]], true)),
        B.meta.credito ? h("p", { class: "pequeno discreto" }, B.meta.credito) : null));
  }
  // a página da cidade do interior (CE, PB, ES, PE): quem está no cargo e tem declaração, pelo nome como está nos arquivos da cidade; em ordem
  // alfabética dentro de cada cargo (nunca por valor)
  function secBensInterior(c) {
    const uf = (c.uf || "").toLowerCase(), B = BENS.dados[uf], dela = B && B.m && B.m[String(c.cod)];
    if (!dela) return null;
    const ic = interiorDe(c), cg = cargoDe(c);
    const doCargo = (x) => (!x ? [] : Array.isArray(x) ? x.filter((q) => q.x === 1 || q.x === "1") : x.ps || []);
    const grupos = [["Prefeito", "Prefeita", doCargo(ic ? ic.pf : cg && cg.pf)], ["Vice-prefeito", "Vice-prefeita", doCargo(ic ? ic.vp : cg && cg.vp)],
      ["Vereador", "Vereadora", doCargo(ic ? ic.v : cg && cg.c)]];
    const linhas = grupos.flatMap(([m, f, lista]) => [...lista].sort((a, b) => (a.n || "").localeCompare(b.n || "", "pt-BR")).map((q) => [q, q.gn === "F" ? f : m, dela[q.nc || q.n]]))
      .filter(([, , reg]) => reg);
    if (!linhas.length) return null;
    return h("section", { class: "bloco", id: "bens", "aria-labelledby": "t-bens" },
      h("p", { class: "rotulo" }, `Declarado ao se candidatar em ${linhas[0][2][0]}`),
      h("h2", { id: "t-bens" }, "Bens declarados à Justiça Eleitoral"),
      h("article", { class: "cartao bens" },
        h("p", { class: "nota", style: "margin:0" }, `${AVISO_BENS} São ${linhas.length} ${linhas.length === 1 ? "pessoa" : "pessoas"} no cargo ${deCidade(c)}, em ordem alfabética dentro de cada cargo.`),
        // uma linha por pessoa (nome, total declarado e ano); os bens abrem ao toque. O aviso de autodeclarado fica acima, à vista.
        h("ul", { class: "bens-lista" }, linhas.map(([q, cargo, reg]) => {
          const r = leituraBens(B.meta, reg);
          return h("li", null, h("details", { class: "bens-pessoa" },
            h("summary", null, h("strong", null, q.n), h("span", { class: "bens-pessoa__total" }, r.sem ? "não declarou bens" : reaisC(r.total), h("small", null, ` · ${r.ano}`))),
            h("p", { class: "bens__nome" }, h("small", null, [cargo, q.pt].filter(Boolean).join(" · "))),
            h("p", { class: "bens__valor" }, fraseBens(r), " ", linkTSE(linkBens(B.meta, reg, c.uf)))));
        })),
        B.meta.credito ? h("p", { class: "pequeno discreto" }, B.meta.credito) : null));
  }
  function secCota(p, k) {
    const r = resumo(p, k);
    if (!r) return null;
    const G_E = [["viagens_oficiais", "Viagens oficiais (como ministro)", ""], ["jetons", "Jetons, por conselho", "barra__fill--ganha"]];
    const G_P = [["cota_parlamentar", "Cota parlamentar", ""], ["outros_gastos_mandato", "Outros gastos do mandato", ""]];
    const G_V = [["verba_gabinete", "Por tipo de despesa", ""], ["fornecedores", "Para quem foi o dinheiro (maiores fornecedores)", ""]];
    const grupos = (p.k === "e" ? G_E : p.k === "j" ? [...G_P, ...G_E] : legisl(p) ? G_V : G_P)
      .map(([cat, titulo, cls]) => ({ cat, titulo, cls, det: detalheCat(p, k, cat) })).filter((g) => g.det && g.det.total >= 1);
    if (!grupos.length) return null;
    const notas = [`Média por mês: o total de cada tipo ${nomePeriodo(k, false)} dividido pelos meses.${parciais(p, k).c ? " Os meses ainda em fechamento ficam fora dos dois." : ""} É uma aproximação: os gastos mudam muito de um mês para outro (uma passagem cara num mês, nada no outro).`];
    const estat = [];
    for (const g of grupos) {
      if (g.cat === "cota_parlamentar") {
        estat.push(estatistica("Cota por mês", reais(g.det.total / g.det.div), "em média"));
        if (g.det.linhas.some(([t]) => t.endsWith("*"))) notas.push("* Desde agosto de 2025, a Câmara deixou de publicar nos dados abertos as passagens compradas pelo próprio sistema. Usamos o total do site oficial, que não tem o detalhe por tipo.");
        // a frase usa o limite de hoje: só no ano em curso, e só se a conta da % (meta.limite_ate) chega a ele
        if (p.k === "d" && k === anoAtual() && meta().limites_cota_camara[p.uf] && !(meta().limite_ate && meta().limite_ate < Number(k) * 100 + 1)) {
          const lim = meta().limites_cota_camara[p.uf];
          notas.push(`A cota por mês é ${num((g.det.total / g.det.div / lim) * 100, 0)}% do limite de ${reais(lim)} por mês para ${ESTADOS[p.uf]}.`);
        }
      }
      if (g.cat === "outros_gastos_mandato") notas.push("Outros gastos do mandato: o Senado informa por ano; dividimos pelos meses com salário.");
      if (g.cat === "viagens_oficiais") {
        estat.push(estatistica("Viagens por mês", reais(g.det.total / g.det.div), "diárias e passagens, em média"));
        const vpm = viagensPorMes(p, k);
        if (vpm) estat.push(estatistica("Número de viagens", num(vpm, vpm < 10 ? 1 : 0), `por mês (${p.nv[k]} ${nomePeriodo(k, false)})`));
        notas.push("Voos em aviões da FAB não têm custo publicado: entram só as passagens compradas e as diárias.");
      }
      if (g.cat === "jetons") estat.push(estatistica("Jetons por mês", reais(g.det.total / g.det.div), "vão para o bolso"));
      if (g.cat === "verba_gabinete") {
        const c = casaDe(p) || {}, lim = limiteVerba(p, k);
        estat.push(estatistica("Verba usada por mês", reais(g.det.total / g.det.div), "em média"));
        if (lim) estat.push(estatistica("Do limite", `${num((g.det.total / lim) * 100, 0)}%`, `usou ${reais(g.det.total)} de ${reais(lim)} ${nomePeriodo(k, false)}`));
        const vms = Object.entries(c.verba_mes || {});
        const vm = vms.length && vms.every(([, v]) => Math.abs(v - vms[0][1]) < 1) ? reais(vms[0][1]) : vms.map(([a, v]) => `${reais(v)} em ${a}`).join(" e ");
        const vig = vigenciasVerba(c); // limite que mudou no meio do ano: cada valor com o período
        notas.push(`${c.verba_nome ? `${c.verba_nome}. ` : ""}${vig ? `Cada ${cargoCurto(p)} pode gastar até ${textoVigenciasVerba(vig, { porMes: true })}. ` : vm ? `Cada ${cargoCurto(p)} pode gastar até ${vm} por mês. ` : ""}${c.verba_regra || ""}`.trim());
        const sobra = sobraVerba(p, k);
        if (sobra.length) notas.push(sobra.map(([a, v]) => `Em ${a}, sobraram ${reais(v)} da verba de ${p.n}, que voltaram para a ${nomeCasa(p)}.`).join(" "));
        notas.push(...(c.verba_notas || []));
      }
      if (g.cat === "fornecedores" && g.det.linhas.some(([t]) => t.startsWith("Pessoa física"))) notas.push(`Pessoa física: pagamento a uma pessoa (como o aluguel de um imóvel). O nome está nos dados da ${nomeCasa(p)}; aqui não mostramos.`);
    }
    const cv = legisl(p) ? casaDe(p) || {} : null;
    const titulo = p.k === "e" ? "Viagens e jetons, por mês" : p.k === "j" ? "Para onde vão os gastos dos cargos, por mês" : legisl(p) ? "Para onde vai a verba do gabinete, por mês"
      : grupos.length > 1 ? "Para onde vão os gastos do mandato, por mês" : "Para onde vai a cota parlamentar, por mês";
    const sub = p.k === "e" ? `Quanto vai para cada tipo por mês, em média, ${nomePeriodo(k, false)}.`
      : legisl(p) ? `${cv.verba_por_nota ? "Despesas do gabinete pagas com nota fiscal" : `Despesas do gabinete, por tipo (a ${nomeCasa(p)} não publica os fornecedores)`}. Média por mês ${nomePeriodo(k, false)}.`
      : `Passagens, combustível, alimentação, escritório e outras despesas reembolsadas. Média por mês ${nomePeriodo(k, false)}.`;
    return h("article", { class: "cartao", id: "cota" },
      h("div", { class: "cartao__cabeca" }, h("div", null, h("h2", { class: "h3" }, titulo), h("p", { class: "pequeno discreto" }, sub))),
      h("div", { class: "estatisticas" }, estat),
      grupos.map((g) => {
        const max = Math.max(...g.det.linhas.map(([, v]) => v));
        return h("div", { class: "barras" },
          h("div", { class: "barras__cabeca" }, h("span", null, g.titulo), h("span", null, "Por mês · %")),
          g.det.linhas.map(([t, v]) => barra(t, `${reais(v / g.det.div)}/mês · ${pctTxt(v, g.det.total)}`, v / max, g.cls)));
      }),
      notas.map((n) => h("p", { class: "nota" }, n)));
  }
  // O que há de cada linha do Comparar para uma pessoa no período (r = resumo, v = o número da linha). A célula, a diferença, a nota e o custo saem daqui:
  // "ok" (valor publicado, inclusive zero de verdade e estorno), "diarias" (tribunais: publicadas, fora do custo), "np" (não publicados), "na" (não se
  // aplica ao cargo), "nh" (a Câmara não tem a verba), "sd" (nenhum mês do dado em nome da pessoa no período: "—") e "parcial" (só parte do período)
  const DADO_TXT = { np: "não publicados", na: "não se aplica", nh: "não há", sd: "—", parcial: "só parte do período", ae: "ainda não publicados", pa: "em fechamento", sv: "sem viagens no Portal" };
  // Deputado federal e senador sem nenhum mês de equipe (quase sempre suplente): não se sabe se é zero ou se a equipe está em nome do titular. Os campos
  // e0 e en da TAREFA-SITE-equipe-zero (depois de 29/12/2026) separam os dois casos: a troca é aqui
  const equipeSemDado = (x, r) => (x.k === "d" || x.k === "s") && !r.me && r.inc.e !== 2;
  const NOTA_EQUIPE = "“—” na equipe: a fonte não traz gasto com equipe em nome desta pessoa neste período. Quando o suplente ocupa a cadeira, a equipe pode continuar em nome do titular.";
  function dadoComparar(x, k, r, linha, v) {
    const zero = !Math.round(v);
    if (semBolso(x, k) && (linha === "bolso" || linha === "custo" || linha === "gastos" && zero)) return "sd";
    // gastos, cota e verba: sem nenhum mês de gasto no período, não há o que mostrar
    const comMes = semMesDeGasto(x, k) ? "sd" : "ok";
    // gastos do mandato não lidos: com algum valor lido (um ano de fora no mandato todo), é parcial; sem nenhum, não publicados
    const naoLido = () => (Math.round(r.cm) ? "parcial" : "np");
    // a parte sem nenhum mês fechado no período
    const parteDaLinha = { bolso: "g", custo: "g", gastos: "c", cota: "c", verba: "c", equipe: "e", pessoas: "e", porPessoa: "e" }[linha];
    if (r.inc[parteDaLinha] === 2 || linha === "custo" && r.inc.c === 2) return "pa";
    if (linha === "gastos") {
      if (x.k === "t") return zero ? "np" : "diarias";
      if (soBolso(x)) return "np";
      if (aEspera(x, k)) return "ae";
      if (semViagem(x, k)) return "sv";
      if (gastosNaoLidos(x, k)) return naoLido();
      return semVerbaCasa(x) ? "nh" : comMes;
    }
    // jetons: deputado federal e senador não podem ocupar o cargo que os paga (Constituição, art. 54, I, b)
    if (linha === "jetons") return zero && soBolso(x) ? "np" : zero && (x.k === "d" || x.k === "s") ? "na" : "ok";
    // cota: só deputado federal e senador. Quem teve os dois cargos, num período só como ministro (sem equipe nem cota), também não
    if (linha === "cota") return zero && (soBolso(x) || x.k === "e" || legisl(x) || x.k === "j" && !r.me) ? "na" : comMes;
    if (linha === "verba") {
      if (aEspera(x, k)) return "ae";
      if (legisl(x)) return gastosNaoLidos(x, k) ? naoLido() : semVerbaCasa(x) ? "nh" : comMes;
      return zero ? "na" : "ok";
    }
    if (linha === "equipe" || linha === "pessoas" || linha === "porPessoa") {
      if (equipeSemDado(x, r)) return "sd";
      // estadual, vereador, governo federal e quem teve os dois cargos: só nos meses em que há o dado
      if (zero && (soBolso(x) || x.k === "e" || (legisl(x) || x.k === "j") && !r.me)) return "np";
      // equipe com custo e sem a contagem de pessoas: falta a contagem, não são zero pessoas
      return linha !== "equipe" && zero && Math.round(r.em) ? "np" : "ok";
    }
    return "ok";
  }
  // o que entra no custo por mês: "completo" (não falta gasto), "salario" (só o que vai para o bolso), "parcial" ou "sem" (nenhum mês de gasto). A
  // diferença do custo só se calcula entre dois completos ou entre dois que só têm o salário
  function classeCusto(x, k, r) {
    const g = dadoComparar(x, k, r, "gastos", r.cm);
    if (r.inc.g === 2 || g === "pa") return "sem";
    if (g === "ok" || g === "nh") return "completo";
    if (g === "sd" || g === "ae") return "sem";
    return g === "parcial" ? "parcial" : "salario";
  }
  const custoCompara = (c1, c2) => c1 === c2 && (c1 === "completo" || c1 === "salario");
  // governo federal ao lado de quem tem outros gastos publicados (as viagens de um, a cota do outro): a diferença fica, e a nota diz o que entra em cada um
  const GASTOS_NOTA = { cota_parlamentar: "a cota parlamentar", diarias: "as diárias", outros_gastos_mandato: "outros gastos do mandato", viagens_oficiais: "as viagens oficiais", verba_gabinete: "a verba do gabinete" };
  function notaGastosDiferentes(p, o, k, r1, r2) {
    if (classeCusto(p, k, r1) !== "completo" || classeCusto(o, k, r2) !== "completo" || ![p, o].some((x) => x.k === "e" || x.k === "j")) return null;
    const entra = (r) => ORDEM_CUSTA.filter((c) => Math.round(porMes({ ...r, cats: r.catsMes }, c))).map((c) => GASTOS_NOTA[c]);
    const a = entra(r1), b = entra(r2);
    if (a.join() === b.join()) return null;
    const de = (x, l) => (l.length ? `de ${x.n}, ${listaE(l)}` : `de ${x.n}, nenhum gasto publicado no período`);
    return h("p", { class: "nota" }, `O que entra nos gastos e no custo por mês não é o mesmo: ${de(p, a)}; ${de(o, b)}.`);
  }
  // a nota embaixo da comparação, com o nome de quem não tem os gastos completos
  function notaSemGastos(p, o, k, r1, r2) {
    const c1 = classeCusto(p, k, r1), c2 = classeCusto(o, k, r2);
    const pares = [[p, r1, c1], [o, r2, c2]].filter(([, , c]) => c !== "completo");
    if (!pares.length) return null;
    const nomes = (l) => listaE(l.map(([x]) => x.n)), de = (l) => listaE(l.map(([x]) => `de ${x.n}`)), frases = [];
    const diarias = (x, r) => x.k === "t" && Math.round(r.cm);
    const naoLidos = pares.filter(([x, , c]) => legisl(x) && c === "salario"), emParte = pares.filter(([, , c]) => c === "parcial"), incompletos = pares.filter(([, r]) => r.inc.g === 2 || r.inc.c === 2), semMes = pares.filter(([x, r, c]) => c === "sem" && !aEspera(x, k) && r.inc.g !== 2 && r.inc.c !== 2), espera = pares.filter(([x]) => aEspera(x, k));
    const cargo = pares.filter(([x, r]) => soBolso(x) && !diarias(x, r)), comDiarias = pares.filter(([x, r]) => diarias(x, r));
    if (naoLidos.length) frases.push(`Os gastos do mandato ${de(naoLidos)} não foram lidos.`);
    if (emParte.length) frases.push(`Os gastos do mandato ${de(emParte)} aparecem como “só parte do período”: a fonte não traz a verba de todo o período.${[...new Set(emParte.map(([x]) => verbaAteAno(x, k)).filter(Boolean))].map((t) => ` ${t}`).join("")}`);
    if (semMes.length) frases.push(`“—” nos gastos: a fonte não traz nenhum mês de gasto em nome ${de(semMes)} neste período.`);
    if (incompletos.length) frases.push(`“Ainda incompleto”: os meses ${de(incompletos)} neste período ainda estão sendo lançados.`);
    if (espera.length) frases.push(`A fonte ainda não publicou a verba ${de(espera)} neste período.`);
    if (cargo.length) frases.push(`Os gastos do cargo ${de(cargo)} não são publicados por pessoa.`);
    if (comDiarias.length) frases.push(`De ${nomes(comDiarias)}, a fonte traz só as diárias de viagem, que ficam à parte, fora do custo por mês.`);
    if (pares.some(([x]) => temViagensG(x))) frases.push("As viagens a serviço, onde o Estado publica por pessoa, estão na página de cada um.");
    frases.push(custoCompara(c1, c2) ? "O custo por mês dos dois só tem o que vai para o bolso." : "Por isso a diferença do custo por mês não é calculada.");
    return h("p", { class: "nota" }, frases.join(" "));
  }
  function secComparar(p, k) {
    const card = h("article", { class: "cartao", id: "comparar" },
      h("div", { class: "cartao__cabeca" }, h("div", null, h("h2", { class: "h3" }, "Comparar com outro parlamentar"),
        h("p", { class: "pequeno discreto" }, `${Object.keys(CAM.cidades).length || Object.keys(CAM.estados).length ? `Deputado, senador, ministro${Object.keys(CAM.estados).length ? ", deputado estadual" : ""}${Object.keys(CAM.cidades).length ? " ou vereador das capitais com dados" : ""}` : "Da Câmara, do Senado ou do governo federal"}. No mesmo período, quanto o outro custa a mais ou a menos por mês.`))));
    const input = h("input", { type: "search", id: "busca-comparar", placeholder: "Quem? Ex.: Haddad, PT ou Bahia", autocomplete: "off" });
    const sug = h("div", { class: "sugestoes", hidden: true });
    add(card, h("div", { class: "busca-caixa", style: "max-width:520px" }, h("label", { class: "visualmente-oculto", for: "busca-comparar" }, "Comparar com"), input, sug));
    ligarBusca(input, sug, (q) => { evento("comparar", { parlamentar: p.n, outro: q.n }); S.outro = q.id; render(); irPara("comparar"); }, (q) => q.id !== p.id);
    const o = S.outro && S.porId.get(S.outro);
    if (o) {
      const r1 = resumo(p, k), r2 = resumo(o, k);
      if (!r2) add(card, h("p", { class: "discreto" }, `${o.n} não tem mandato ${nomePeriodo(k, false)}. Escolha outro período acima.`));
      else if (r1) {
        const linhas = [
          ["Vai para o bolso", (r) => r.gm, reais, "bolso"], ["Gastos do mandato ou do cargo", (r) => r.cm, reais, "gastos"], ["Jetons", (r) => porMes(r, "jetons"), reais, "jetons"], ["Custo por mês", (r) => r.tm, reais, "custo"],
          ["Cota parlamentar", (r) => porMes(r, "cota_parlamentar"), reais, "cota"], ["Verba do gabinete (vereador ou deputado estadual)", (r) => porMes(r, "verba_gabinete"), reais, "verba"],
          ["Equipe do gabinete", (r) => r.em, reais, "equipe"], ["Pessoas na equipe", (r) => r.pessoas, (v) => num(v, 0), "pessoas"], ["Por pessoa da equipe", (r) => r.porPessoa, reais, "porPessoa"]];
        add(card, rolagem("Comparação", h("table", { class: "comp-tabela" },
          h("thead", null, h("tr", null, h("th", null, nomePeriodo(k, true)), h("th", null, p.n), h("th", null, o.n), h("th", null, "Diferença"))),
          h("tbody", null, linhas.filter(([, f, , linha]) => f(r1) || f(r2) || [dadoComparar(p, k, r1, linha, f(r1)), dadoComparar(o, k, r2, linha, f(r2))].includes("pa")).map(([nome, f, fmt, linha]) => {
            // a diferença e a porcentagem saem dos valores como estão escritos na linha (inteiros): a conta feita na tela tem de bater
            const a = f(r1), b = f(r2), va = Math.round(a), vb = Math.round(b), dif = vb - va, pct = va ? Math.round((dif / va) * 100) : null;
            const igual = dif === 0;
            // Falta de dado não é zero (dadoComparar). A diferença só sai entre dois valores publicados; a do custo, entre dois completos ou entre dois
            // que só têm o salário
            const s1 = dadoComparar(p, k, r1, linha, a), s2 = dadoComparar(o, k, r2, linha, b);
            const so = (x, r) => (linha === "custo" && gastosNaoLidos(x, k) && !r.cm ? " (sem os gastos)" : ""), celula = (estado, v) => (estado === "ok" ? fmt(v) : estado === "diarias" ? `${fmt(v)} em diárias` : DADO_TXT[estado]);
            const semComparar = linha === "custo" ? !custoCompara(classeCusto(p, k, r1), classeCusto(o, k, r2)) : !(s1 === s2 && (s1 === "ok" || s1 === "diarias"));
            return h("tr", null, h("td", null, nome), h("td", { class: "num" }, celula(s1, a), so(p, r1)), h("td", { class: "num" }, celula(s2, b), so(o, r2)),
              h("td", { class: semComparar ? "" : igual ? "" : dif > 0 ? "dif-mais" : "dif-menos" }, semComparar ? "não se compara" : igual ? "igual" : `${dif > 0 ? "+" : "−"}${fmt(Math.abs(dif))}${pct !== null ? ` (${pct > 0 ? "+" : pct < 0 ? "−" : ""}${Math.abs(pct)}%)` : ""}`));
          })))),
          (equipeSemDado(p, r1) || equipeSemDado(o, r2)) && (r1.em || r2.em) ? h("p", { class: "nota" }, NOTA_EQUIPE) : null,
          notaSemGastos(p, o, k, r1, r2),
          [[p, r1], [o, r2]].some(([x]) => semBolso(x, k)) ? h("p", { class: "nota" }, [p, o].filter((x) => semBolso(x, k)).map((x) => `${x.n}: ${fraseSemBolso(x, k)}`).join(" ")) : null,
          [p, o].some((x) => notaViagens(x, k)) ? h("p", { class: "nota" }, [p, o].map((x) => notaViagens(x, k)).filter(Boolean).join(" ")) : null,
          [[p, r1], [o, r2]].map(([x, r]) => {
            const l = [["g", "bolso"], ["c", "gastos"], ["e", "equipe"]].filter(([parte]) => r.inc[parte] === 1).map(([parte, nome]) => `${nome} até ${fmtMes(mediaAte(x)[parte])}`);
            return l.length ? h("p", { class: "nota" }, `Médias de ${x.n}: ${listaE(l)}. Os meses seguintes estão incompletos.`) : null;
          }),
          notaGastosDiferentes(p, o, k, r1, r2),
          h("div", { class: "acoes" },
            h("a", { href: urlDe(o.id), class: "pequeno", onclick: () => { S.origem = "comparar"; } }, `Ver o contracheque de ${o.n}`),
            h("button", { type: "button", class: "link-botao pequeno", onclick: () => { S.outro = null; render(); irPara("comparar"); } }, "Tirar da comparação")),
          p.k === "s" || o.k === "s" || equipeEmRevisao(p) && r1.em || equipeEmRevisao(o) && r2.em ? h("p", { class: "nota" }, `A equipe do Senado é uma estimativa.${equipeEmRevisao(p) && r1.em || equipeEmRevisao(o) && r2.em ? ` ${AVISO_EQUIPE_SENADO}` : ""}`) : null,
          r1.unico || r2.unico ? h("p", { class: "nota" }, "A ajuda de custo e o pagamento único de vereador, pagos de uma vez, ficam fora de “Vai para o bolso” e de “Custo por mês”: aparecem à parte, na página de cada um.") : null);
      }
    }
    return card;
  }
  // Resumo para compartilhar: a própria imagem, grande, com enviar / copiar / baixar; o texto fica à parte, para quem prefere.
  // A mesma seção no fim da página do político, da cidade (com o gasto informado) e do governador.
  function secCompartilhar(spec, nota) {
    if (!spec || !spec.gerar) return null;
    const onde = "secao";
    const retorno = h("p", { class: "compartilhar-img__retorno", role: "status" });
    const { quadro, pronta } = quadroImagem(spec);
    const botoes = h("div", { class: "acoes" }, h("button", { type: "button", class: "botao", disabled: true }, "Preparando a imagem…"));
    obterImagem(spec).then((a) => {
      botoes.textContent = "";
      if (!a.blob) { retorno.textContent = "Não deu para gerar a imagem neste navegador."; return; }
      pronta(a);
      add(botoes, acoesImagem(spec, a, retorno, onde));
    }, () => { botoes.textContent = ""; retorno.textContent = "Não deu para gerar a imagem neste navegador."; });
    return recolherNoCelular(h("section", { class: "bloco", id: "resumo" },
      h("p", { class: "rotulo" }, "Resumo para compartilhar"),
      h("h2", null, "Mande a imagem para quem você quiser"),
      h("div", { class: "compartilhar-img" },
        quadro,
        h("div", { class: "compartilhar-img__lado" },
          h("div", { class: "cartao compartilhar-img__opcao" },
            h("h3", null, "Imagem"),
            h("p", { class: "pequeno discreto" }, dicaImagem()),
            botoes, retorno),
          spec.textoZap ? h("div", { class: "cartao compartilhar-img__opcao" }, opcoesTexto(spec, onde, spec.link, true)) : null,
          nota ? h("p", { class: "nota" }, nota) : null))), "resumo-aqui", "Ver a imagem para compartilhar", true);
  }
  function secResumo(p, k) {
    return secCompartilhar(specPessoa(p, k), `A imagem e o texto mostram o período escolhido no contracheque (${nomePeriodo(k, true)}). Dados abertos oficiais ${fonteDados(p)}.`);
  }

  // ================================================================== câmaras municipais (vereadores)
  // Carregado à parte (dados/municipios.json), para não pesar a primeira visita.
  const CID = { m: null, meta: null, porId: new Map(), ver: {}, carregando: null };
  function carregarCidades() {
    if (!CID.carregando) {
      CID.carregando = fetch("/dados/municipios.json").then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); }).then((d) => {
        CID.meta = d.meta;
        // sm: salário médio mensal do pessoal assalariado formal da cidade (IBGE, Cempre), em reais do ano meta.salario_medio_ano
        CID.m = d.m.map(([cod, n, uf, pop, cap, nv, custo, ano, sm]) => ({ cod, id: `cid-${cod}`, n, uf, pop, cap, nv: nv > 0 ? nv : null, custo, ano, sm })); // nv: null (ou 0) = o arquivo do TSE não traz os vereadores eleitos: ausência não é zero, e a página não mostra a contagem nem o custo por vereador
        CID.m.forEach((c) => CID.porId.set(c.id, c));
        CID.porSlug = new Map(CID.m.map((c) => [urlCidade(c).slice("/cidade/".length), c]));
        // mediana do custo por habitante em cada faixa de população; valor muito abaixo dela é suspeito
        // (parte do gasto da Câmara deve ter sido informada em outra função nas contas da prefeitura)
        CID.med = CID.meta.faixas_teto.map((_, i) => mediana(CID.m.filter((c) => c.custo > 0 && c.pop > 0 && faixaDe(c.pop) === i).map(porHabMes)));
        CID.m.forEach((c) => { c.suspeito = c.custo > 0 && c.pop > 0 && porHabMes(c) < 0.3 * CID.med[faixaDe(c.pop)]; });
        return CID;
      });
    }
    return CID.carregando;
  }
  const carregarVereadores = (uf) => (CID.ver[uf] = CID.ver[uf] || fetch(`/dados/vereadores/${uf}.json`).then((r) => r.json()));
  const reaisC = (v) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" }).replace(/ /g, " ");
  const temCusto = (c) => c.custo > 0 && c.pop > 0 && !c.suspeito;
  const porHabMes = (c) => c.custo / c.pop / 12;
  const faixaDe = (pop) => CID.meta.faixas_teto.findIndex(([lim]) => lim === null || pop <= lim);
  const tetoVereador = (pop) => CID.meta.faixas_teto[faixaDe(pop)][1] * CID.meta.teto_deputado_estadual;
  // Salário médio da cidade (IBGE), ao lado do salário do vereador. É de outro ano (meta.salario_medio_ano) que o salário
  // ou o teto de hoje: os dois anos aparecem no texto.
  function estatSalarioMedio(c) {
    if (!(c.sm > 0)) return null;
    const M = CID.meta || {};
    return estatistica("Salário médio na cidade", reais(c.sm), h("span", null, `por mês em ${M.salario_medio_ano || ""}: trabalhadores com carteira e servidores (`,
      h("a", { href: M.link_salario_medio, target: "_blank", rel: "noopener", title: M.fonte_salario_medio || "" }, "IBGE\u00a0↗"), ")"));
  }
  // quanto o salário do vereador (ou o teto) fica acima do salário médio da cidade; oQue diz qual valor e de quando
  function comparaSalarioMedio(c, valor, oQue) {
    if (!(c.sm > 0) || !(valor > 0)) return null;
    const dif = valor / c.sm - 1, pct = Math.round(Math.abs(dif) * 100);
    return estatistica(dif >= 0 ? "Acima do salário médio" : "Abaixo do salário médio", `${dif >= 0 ? "+" : "−"}${num(pct, 0)}%`,
      `${oQue} é ${num(valor / c.sm, 1)} vezes o salário médio da cidade em ${(CID.meta || {}).salario_medio_ano || ""}`);
  }
  // salário mínimo do ano (para o "ganha mais que X% dos brasileiros que trabalham")
  // sem o salário mínimo do ano (nem o do ano do último mês): null, e quem usa não mostra número nenhum (nem 0, nem NaN), só o valor em reais
  const smDoAno = (ano) => meta().salario_minimo[ano] || meta().salario_minimo[anoAtual()] || null;
  function nomeFaixa(i) {
    const f = CID.meta.faixas_teto, ant = i ? f[i - 1][0] : 0, lim = f[i][0];
    return lim === null ? `mais de ${num(ant, 0)} habitantes` : i === 0 ? `até ${num(lim, 0)} habitantes` : `entre ${num(ant + 1, 0)} e ${num(lim, 0)} habitantes`;
  }
  function encontrarCidades(q, n = 4) {
    if (!CID.m) return [];
    const de = (t) => t.length < 3 ? [] : CID.m.filter((c) => semAcento(`${c.n} ${c.uf}`).includes(t) || semAcento(`${c.n} ${ESTADOS[c.uf]}`).includes(t))
      .sort((a, b) => (semAcento(a.n).startsWith(t) ? 0 : 1) - (semAcento(b.n).startsWith(t) ? 0 : 1) || b.pop - a.pop).slice(0, n);
    const achadas = de(semAcento(q).trim()); // "prefeitura de caj" não casa inteira: tenta de novo só com o nome da cidade
    return achadas.length ? achadas : de(nomeBuscadoDaCidade(q));
  }
  function avatarCidade(tam) {
    const lado = tam === "g" ? 34 : 18;
    const svg = s("svg", { viewBox: "0 0 24 24", width: lado, height: lado });
    svg.append(s("path", { fill: "currentColor", d: "M12 2 2 7v2h20V7L12 2Zm-7 9v7h3v-7H5Zm5.5 0v7h3v-7h-3ZM16 11v7h3v-7h-3ZM2 20v2h20v-2H2Z" }));
    return h("span", { class: `avatar avatar--${tam} avatar--cidade`, "aria-hidden": "true" }, svg);
  }
  const irParaCidade = (c, de) => { S.origem = de; navegar(urlCidade(c)); };
  // O que há de errado com os dados de uma cidade (null = nada)
  // o ano mais recente das contas: calculado uma vez (problemaCidade roda para as 5.569 cidades, e recalcular aqui a cada
  // chamada deixava a página da cidade e a inicial meio segundo travadas)
  const anoRecente = () => CID.anoRecente || (CID.anoRecente = CID.m.reduce((a, c) => Math.max(a, c.ano || 0), 0));
  function problemaCidade(c) {
    if (!(c.custo > 0)) return { tipo: "sem", curto: "sem o gasto da Câmara" };
    if (c.suspeito) return { tipo: "suspeito", curto: "valor muito baixo" };
    if (c.ano && c.ano < anoRecente()) return { tipo: "antigo", curto: `contas de ${anoRecente()} não entregues` };
    return null;
  }
  // Tribunal de contas que fiscaliza as prefeituras (BA, GO e PA têm um só para os municípios)
  const tribunal = (uf) => (["BA", "GO", "PA"].includes(uf) ? `Tribunal de Contas dos Municípios do Estado ${deUF(uf)}` : `Tribunal de Contas do Estado ${deUF(uf)}`);
  const busca = (q) => `https://www.google.com/search?q=${encodeURIComponent(q)}`;
  function cobrarCidade(c, prob, med) {
    const ano = anoRecente();
    const oQue = prob.tipo === "sem"
      ? `não aparece o gasto da Câmara Municipal (a função 01 – Legislativa está vazia ou zerada, ou a declaração de ${ano} não foi entregue)`
      : prob.tipo === "suspeito"
        ? `o gasto da Câmara Municipal em ${c.ano} aparece como ${reais(c.custo)}, ou ${reaisC(porHabMes(c))} por habitante por mês, muito abaixo das cidades do mesmo tamanho (mediana de ${reaisC(med)}). Parece que parte do gasto foi informada em outra função`
        : `ainda não aparece a declaração de ${ano} (a mais recente é a de ${c.ano})`;
    const msg = [
      `Olá. Sou morador(a) da cidade ${deCidade(c)} (${c.uf}).`,
      `Nas contas anuais que a Prefeitura envia ao Tesouro Nacional (Declaração de Contas Anuais, no Siconfi), ${oQue}.`,
      prob.tipo === "antigo" ? `Peço que a declaração de ${ano} seja entregue, como manda a Lei de Responsabilidade Fiscal.`
        : "Peço que verifiquem e, se for o caso, corrijam (retifiquem) a declaração, para que o gasto da Câmara Municipal apareça na função 01 – Legislativa.",
      `Com base na Lei de Acesso à Informação (Lei nº 12.527/2011), peço também o valor total gasto pela Câmara Municipal em ${ano}.`,
      "Obrigado(a).",
    ].join("\n\n");
    const retorno = h("p", { class: "compartilhar-img__retorno", role: "status" });
    const medir = (acao) => evento("cobrar_cidade", { acao, cidade: c.n, uf: c.uf, problema: prob.tipo });
    const link = (texto, q, acao) => h("a", { class: "botao botao--leve", href: busca(q), target: "_blank", rel: "noopener", onclick: () => medir(acao) }, texto);
    return h("div", { class: "cobrar" },
      // "na cidade de São Paulo (SP)": com o nome e a sigla, para não confundir a cidade com o estado de mesmo nome
      h("h2", { class: "h3" }, `Mora na cidade ${deCidade(c)} (${c.uf})? Ajude a corrigir`),
      h("p", null, `Quem envia essas contas ao Tesouro Nacional é a Prefeitura ${deCidade(c)} (setor de contabilidade), pelo Siconfi, até 30 de abril de cada ano. Qualquer pessoa pode pedir a correção.`),
      h("ol", { class: "lista" },
        h("li", null, "Copie a mensagem abaixo."),
        h("li", null, "Mande para a ouvidoria ou o e-SIC (pedido de acesso à informação) da Prefeitura. Vale mandar também para a Câmara Municipal."),
        h("li", null, `Se não responderem em 20 dias (o prazo da Lei de Acesso à Informação), procure o ${tribunal(c.uf)}.`)),
      h("textarea", { class: "cobrar__msg", readonly: true, rows: 12, "aria-label": "Mensagem para a prefeitura" }, msg),
      h("div", { class: "acoes" },
        h("button", { type: "button", class: "botao", onclick: () => { medir("copiar"); copiarTexto(msg, retorno, "Mensagem copiada. Agora é só colar no formulário da ouvidoria ou no e-mail."); } }, "Copiar a mensagem"),
        link("Achar a ouvidoria da Prefeitura", `ouvidoria e-SIC prefeitura de ${c.n} ${c.uf}`, "buscar_prefeitura"),
        link("Achar a Câmara Municipal", `Câmara Municipal de ${c.n} ${c.uf} ouvidoria`, "buscar_camara"),
        link("Achar o tribunal de contas", `${tribunal(c.uf)} ouvidoria`, "buscar_tribunal")),
      retorno);
  }
  function textoCidade(c) {
    const link = endereco() ? `${origem()}${urlCidade(c)}` : "", real = salarioReal(c);
    const cg = usaCamaraTrib(c) && cargoDe(c); // ES, PE, RJ: só a média do cargo, nunca "o vereador recebe"
    const cargoVm = cg && cg.c && cg.c.vm ? { vm: cg.c.vm, meta: cg.meta, gente: (cg.meta.papeis || []).includes("prefeito") ? "vereador" : "agente político" } : null;
    return [
      `*Câmara Municipal ${deCidade(c)} (${c.uf})*`,
      temCusto(c) ? `Custa *${compacto(c.custo / 12)} por mês* (${reaisC(porHabMes(c))} por habitante, por mês)${c.nv ? `, com ${c.nv} vereadores` : ""}.` : (c.nv ? `${c.nv} vereadores.` : null),
      real ? (real.tribunal ? `Um vereador recebe ${reais(real.v)} por mês (valor típico, bruto, na folha que a Câmara manda ao ${real.tribunal}).` : real.folha ? `Um vereador recebe ${reais(real.v)} por mês pela folha da Câmara (mediana de 2025).` : `O subsídio de cada vereador é de ${reaisC(real.v)} por mês (desde ${fmtMes(real.desde)}).`)
        : `Um vereador daqui pode ganhar até ${reais(tetoVereador(c.pop))} por mês: é o teto da Constituição, e o salário fixado pela Câmara pode ser menor.`,
      cargoVm ? `Em média, a Câmara paga ${reais(cargoVm.vm)} por ${cargoVm.gente} por mês (o total pago ao cargo dividido pelas pessoas no cargo, pelo que informa ao ${cargoVm.meta.tribunal}).` : null,
      real && c.sm > 0 ? `O salário médio na cidade era de ${reais(c.sm)} por mês em ${(CID.meta || {}).salario_medio_ano} (IBGE).` : null,
      "",
      `Dados abertos oficiais ${listaE(["do Tesouro Nacional", "do TSE", real ? (real.tribunal ? `do ${real.tribunal}` : "da Câmara Municipal") : cargoVm ? `do ${cargoVm.meta.tribunal}` : null, real && c.sm > 0 ? "do IBGE" : null].filter(Boolean))}.`,
      `Veja a da sua cidade: ${link || "Contas do Poder"}`,
    ].filter((x) => x !== null).join("\n");
  }
  // ================================================================== interior: a folha que cada município manda ao Tribunal de Contas
  // dados/interior/<uf>.json (hoje Paraíba e Ceará, da coleta/tce/): os vereadores, o prefeito, o vice e, na Paraíba, os
  // secretários de cada cidade, com o valor bruto de cada mês. Sem página nem arquivo por pessoa (são milhares, e o
  // Cloudflare Pages tem limite de arquivos): tudo fica na página da cidade. O arquivo do estado só é baixado ao abrir
  // uma cidade dele. Quais estados têm o arquivo: <meta name="dados-interior"> (o publicacao/gerar.mjs lista a pasta);
  // sem ela (site/ aberto sem o gerar.mjs), o app tenta baixar. A capital com dados próprios (camaras.json,
  // prefeituras.json, como Fortaleza) usa os dela.
  const INT = { pedidos: {}, dados: {} };
  function carregarInterior(uf) {
    const u = (uf || "").toLowerCase(), m = document.querySelector('meta[name="dados-interior"]');
    if (!u || (m && !m.content.split(/\s+/).includes(u))) return Promise.resolve(null);
    if (!INT.pedidos[u]) INT.pedidos[u] = lerJSON(`/dados/interior/${u}.json`).then((d) => (d && d.m ? (INT.dados[uf] = d) : null), () => null);
    return INT.pedidos[u];
  }
  // a cidade no arquivo do estado, com a meta do arquivo junto (ou null)
  const interiorDe = (c) => { const d = INT.dados[c.uf], x = d && d.m[String(c.cod)]; return x ? { ...x, meta: d.meta } : null; };
  // o cargo como está na folha, em minúsculas ("V E R E A D O R", de algumas câmaras, sem os espaços)
  const cargoFolha = (g) => (/^(\S )+\S$/.test(g || "") ? g.replace(/ /g, "") : g || "").toLowerCase();
  const mesMais = (m, i) => { const t = Math.floor(m / 100) * 12 + (m % 100) - 1 + i; return Math.floor(t / 12) * 100 + (t % 12) + 1; };
  // t: [[valor, meses seguidos], ...] desde meta.inicio → [[aaaamm, valor ou null], ...]
  const serieInt = (q, meta) => q.t.flatMap(([v, n]) => Array(n).fill(v)).map((v, i) => [mesMais(meta.inicio, i), v]);
  const comValor = (q, meta) => serieInt(q, meta).filter(([, v]) => v !== null);
  // o valor típico: a mediana dos meses com valor nos últimos 12 (um mês sozinho pode ter 13º, férias ou atrasados);
  // quem não aparece nos últimos 12, a mediana dos meses em que aparece
  function tipicoInt(q, meta) {
    const s = comValor(q, meta), ult = s.filter(([m]) => m > mesMais(meta.ultimo_mes, -12));
    return mediana((ult.length ? ult : s).map(([, v]) => v));
  }
  // quando a pessoa aparece na folha: "de jan/2025 a mar/2026", "em mai/2025" ou "em 5 meses, entre jan/2025 e mar/2026"
  function mesesInt(q, meta) {
    const s = comValor(q, meta);
    if (!s.length) return "";
    const a = s[0][0], b = s[s.length - 1][0];
    let corridos = 1;
    for (let m = a; m < b; m = mesMais(m, 1)) corridos++;
    return a === b ? `em ${fmtMes(a)}` : s.length === corridos ? `de ${fmtMes(a)} a ${fmtMes(b)}` : `em ${s.length} meses, entre ${fmtMes(a)} e ${fmtMes(b)}`;
  }
  // a série em colunas pequenas, sem eixo (o valor está ao lado, em texto); mês sem valor fica sem coluna
  function miniSerie(serie) {
    const W = 100, H = 22, max = Math.max(1, ...serie.map(([, v]) => v || 0)), bw = W / serie.length;
    const svg = s("svg", { class: "mini-serie", viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", "aria-hidden": "true" });
    serie.forEach(([, v], i) => { if (v) { const a = Math.max(1, (v / max) * H); svg.append(s("rect", { x: (i * bw + bw * 0.15).toFixed(2), y: (H - a).toFixed(2), width: (bw * 0.7).toFixed(2), height: a.toFixed(2) })); } });
    return svg;
  }
  // nome no feminino ou no masculino pelo gênero do TSE (gn); sem ele, o cargo neutro
  const cargoInt = (q, f, m, neutro) => (q.gn === "F" ? f : q.gn === "M" ? m : neutro);
  // uma pessoa da folha: nome, cargo e partido (só quando o nome casou com o TSE), o valor típico e a série
  function linhaInt(q, meta, cargo, teto) {
    const tip = tipicoInt(q, meta), serie = serieInt(q, meta);
    const sub = [cargo, q.pt, teto && tip > teto + 1 ? "passa do teto" : null, q.x ? null : mesesInt(q, meta)].filter(Boolean).join(" · ");
    return h("div", { class: "folha-linha" },
      h("span", { class: "folha-linha__texto" }, h("span", { class: "pessoa-linha__nome" }, q.n), sub ? h("small", null, sub) : null),
      h("span", { class: "folha-linha__valor" }, h("strong", null, tip ? reais(tip) : "—"), h("small", null, "por mês, típico")),
      miniSerie(serie));
  }
  // os valores de cada mês, em tabela (pessoas nas linhas, meses nas colunas)
  function tabelaInt(pessoas, meta, rotulo) {
    const meses = serieInt(pessoas[0], meta).map(([m]) => m);
    return h("details", { class: "tabela" }, h("summary", null, "Ver os valores de cada mês em tabela"),
      rolagem(rotulo, h("table", { class: "tabela-int" },
        h("thead", null, h("tr", null, h("th", null, "Nome"), h("th", null, "Cargo na folha"), meses.map((m) => h("th", { class: "num" }, fmtMes(m))))),
        h("tbody", null, pessoas.map((q) => h("tr", null,
          h("td", null, q.n, q.nc ? h("small", { class: "tabela-gov__obs" }, q.nc) : null), h("td", null, cargoFolha(q.g)),
          serieInt(q, meta).map(([, v]) => h("td", { class: "num" }, v === null ? "—" : num(v, 0)))))))));
  }
  // meses em trechos: "mai/2025", "jul/2025 a dez/2025 e fev/2026"
  function mesesTxt(ms) {
    const trechos = [];
    for (const m of [...(ms || [])].sort((a, b) => a - b)) {
      const u = trechos[trechos.length - 1];
      if (u && mesMais(u[1], 1) === m) u[1] = m; else trechos.push([m, m]);
    }
    return listaE(trechos.map(([a, b]) => (a === b ? fmtMes(a) : `${fmtMes(a)} a ${fmtMes(b)}`)));
  }
  // a Câmara: o valor típico de um vereador, o teto, a comparação com a cidade e a lista, um a um
  function vereadoresInterior(c) {
    const ic = usaCamaraTrib(c) && interiorDe(c);
    if (!ic || !ic.v || !ic.v.length) return null;
    const M = ic.meta, teto = c.pop ? tetoVereador(c.pop) : null;
    const agora = ic.v.filter((q) => q.x), sairam = ic.v.filter((q) => !q.x);
    const med = mediana(agora.map((q) => tipicoInt(q, M)).filter(Boolean));
    const acima = teto ? agora.filter((q) => tipicoInt(q, M) > teto + 1) : [];
    const cargo = (q) => (q.pr ? "Presidente da Câmara" : cargoInt(q, "Vereadora", "Vereador", ""));
    const partidos = {};
    agora.forEach((q) => { if (q.pt) partidos[q.pt] = (partidos[q.pt] || 0) + 1; });
    const semPt = agora.filter((q) => !q.pt).length, mulheres = agora.filter((q) => q.gn === "F").length;
    const mesUc = ic.uc ? fmtMes(ic.uc) : "";
    return [
      avisoReserva(c, "camara"),
      h("div", { class: "estatisticas" },
        med ? estatistica("Valor típico de um vereador", reais(med), `por mês, bruto: a mediana dos ${agora.length} vereadores na folha (cada um, nos últimos 12 meses)`) : null,
        teto ? estatistica("Teto do salário do vereador", `até ${reais(teto)}`, "por mês hoje, pela Constituição") : null,
        estatSalarioMedio(c),
        med ? comparaSalarioMedio(c, med, "O valor típico do vereador") : null,
        podeComparar({ cargo: true }) && med && smDoAno(anoAtual()) ? estatisticaPop(med / smDoAno(anoAtual())) : null),
      notaTeto(c, faixaDe(c.pop)),
      acima.length ? h("p", { class: "nota" }, `Para ${acima.length === agora.length ? `os ${agora.length} vereadores` : `${acima.length} dos ${agora.length} vereadores`}${acima.some((q) => q.pr) && acima.length < agora.length ? ` (${acima.some((q) => !q.pr) ? "entre eles, o presidente da Câmara" : acima.length === 1 ? "o presidente da Câmara" : "presidentes da Câmara"})` : ""}, o valor bruto típico informado ao Tribunal passa do teto de ${reais(teto)}.`) : null,
      h("h2", { class: "h3" }, `Os ${agora.length} vereadores na folha${mesUc ? ` de ${mesUc}` : ""}`),
      h("p", { class: "discreto pequeno" }, [Object.entries(partidos).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([pt, n]) => `${pt} ${n}`).join(" · "),
        semPt ? `partido não identificado ${semPt}` : null].filter(Boolean).join(" · ") + `${mulheres ? ` — ${mulheres} ${mulheres === 1 ? "mulher" : "mulheres"} de ${agora.length}` : ""}. Valor bruto de cada mês, como a Câmara informou ao ${M.tribunal}.`),
      h("div", { class: "folha-lista" }, agora.map((q) => linhaInt(q, M, cargo(q), teto))),
      sairam.length ? listaFechada(`Também passaram pela Câmara no período (${sairam.length})`, `interior_sairam_${c.uf}`,
        h("div", { class: "folha-lista" }, sairam.map((q) => linhaInt(q, M, cargo(q), teto)))) : null,
      tabelaInt([...agora, ...sairam], M, "Vereadores, mês a mês"),
      h("ul", { class: "lista nota" },
        h("li", null, M.nota),
        (M.notas || []).filter((n) => !/^Secretários/.test(n)).map((n) => h("li", null, n)),
        ic.sc ? h("li", null, `A Câmara ainda não tinha mandado ao Tribunal a folha de ${mesesTxt(ic.sc)}.`) : null,
        ic.zc ? h("li", null, `A folha da Câmara de ${mesesTxt(ic.zc)} chegou sem vereadores.`) : null,
        h("li", null, "O número de vereadores na folha pode ser diferente do número de cadeiras: suplente que assumiu no meio do mês (os dois aparecem, cada um com uma parte), vereador licenciado que continua na folha."),
        h("li", null, "Fonte: ", h("a", { href: M.url, target: "_blank", rel: "noopener" }, `${M.tribunal}, dados abertos ↗`), `, folha até ${fmtMes(M.ultimo_mes)}. `,
          ic.f ? [h("a", { href: ic.f, target: "_blank", rel: "noopener" }, `Ver a folha ${deCidade(c)} na fonte ↗`), "."] : null)),
    ];
  }
  // a Prefeitura: o prefeito, o vice e, na Paraíba, os secretários
  function secPrefeituraInterior(c) {
    const ic = usaPrefTrib(c) && interiorDe(c);
    if (!ic || ![...(ic.pf || []), ...(ic.vp || []), ...(ic.sec || [])].length) return null;
    const M = ic.meta, mesUp = ic.up ? fmtMes(ic.up) : fmtMes(M.ultimo_mes);
    const pf = (ic.pf || []).filter((q) => q.x), vp = (ic.vp || []).filter((q) => q.x), sec = (ic.sec || []).filter((q) => q.x);
    const sairam = [...(ic.pf || []), ...(ic.vp || []), ...(ic.sec || [])].filter((q) => !q.x);
    const cargoPf = (q) => cargoInt(q, "Prefeita", "Prefeito", "Prefeito(a)"), cargoVp = (q) => cargoInt(q, "Vice-prefeita", "Vice-prefeito", "Vice-prefeito(a)");
    const cargoDe = (q) => ((ic.pf || []).includes(q) ? cargoPf(q) : (ic.vp || []).includes(q) ? cargoVp(q) : maiuscula(cargoFolha(q.g)));
    const medSec = mediana(sec.map((q) => tipicoInt(q, M)).filter(Boolean));
    return h("section", { class: "bloco", id: "prefeitura" },
      h("p", { class: "rotulo" }, "Prefeitura"),
      h("h2", null, `Quanto recebem o prefeito${sec.length ? ", o vice e os secretários" : " e o vice"} ${deCidade(c)}`),
      h("p", { class: "discreto" }, `Pela folha de pagamento que a Prefeitura manda ao ${M.tribunal}, com o nome de cada um. Valor bruto de cada mês, desde ${fmtMes(M.inicio)}.`),
      h("article", { class: "cartao" },
        avisoReserva(c, "prefeitura"),
        !pf.length ? h("p", { class: "nota" }, `O prefeito não aparece na folha que a Prefeitura mandou ao Tribunal de Contas em ${mesUp}.`) : null,
        !vp.length ? h("p", { class: "nota" }, `O vice-prefeito não aparece na folha que a Prefeitura mandou ao Tribunal de Contas em ${mesUp}.`) : null,
        pf.length || vp.length ? h("div", { class: "folha-lista" }, [...pf.map((q) => linhaInt(q, M, cargoPf(q))), ...vp.map((q) => linhaInt(q, M, cargoVp(q)))]) : null,
        medSec ? h("div", { class: "estatisticas", style: "margin-top:12px" }, estatistica("Secretário municipal", reais(medSec), `por mês, típico (a mediana dos ${sec.length} na folha)`)) : null,
        sec.length ? listaFechada(`Secretários municipais (${sec.length})`, `interior_secretarios_${c.uf}`, h("div", { class: "folha-lista" }, sec.map((q) => linhaInt(q, M, cargoDe(q))))) : null,
        sairam.length ? listaFechada(`Também passaram pela Prefeitura no período (${sairam.length})`, `interior_sairam_prefeitura_${c.uf}`,
          h("div", { class: "folha-lista" }, sairam.map((q) => linhaInt(q, M, cargoDe(q))))) : null,
        tabelaInt([...pf, ...vp, ...sec, ...sairam], M, "Prefeitura, mês a mês"),
        h("ul", { class: "lista nota" },
          h("li", null, M.nota),
          sec.length ? h("li", null, (M.notas || []).find((n) => /^Secretários/.test(n)) || "A lista de secretários pode estar incompleta.") : null,
          ic.sp ? h("li", null, `A Prefeitura ainda não tinha mandado ao Tribunal a folha de ${mesesTxt(ic.sp)}.`) : null,
          ic.zp ? h("li", null, `A folha da Prefeitura de ${mesesTxt(ic.zp)} chegou sem prefeito, vice nem secretário.`) : null,
          h("li", null, "Só o que cada um recebe: os gastos por pessoa (carro oficial, viagens, equipe) não estão na folha."),
          h("li", null, "Fonte: ", h("a", { href: M.url, target: "_blank", rel: "noopener" }, `${M.tribunal}, dados abertos ↗`), `, folha até ${fmtMes(M.ultimo_mes)}. Partido: TSE, eleição de 2024.`))));
  }
  // ================================================================== fontes congeladas e reserva pelo Tribunal de Contas
  // site/dados/situacao.json (feito pelo robô). (1) Fonte congelada: parou de publicar o que o site mostra; o site fica com o último
  // dado. A lista vai em <meta name="fontes-congeladas"> ("id:aaaamm ..."), posta pelo gerar.mjs, e as páginas afetadas dizem "Folha até
  // mar/2026: a fonte parou de publicar". (2) Reserva: quando a coleta da fonte própria de uma capital falha ou fica 2 meses ou mais
  // atrás do Tribunal de Contas, a página da cidade usa o arquivo do tribunal (valor por pessoa em interior/<uf>.json ou total pago ao
  // cargo em interior-cargo/<uf>.json), com um aviso. O arquivo de situação só é lido nas cidades de <meta name="reservas-tce">
  // (códigos IBGE que têm uma reserva); hoje nenhuma está ligada. Sem misturar, na mesma conta, valor por pessoa e valor por cargo.
  const congeladas = () => Object.fromEntries(((document.querySelector('meta[name="fontes-congeladas"]') || {}).content || "").split(/\s+/).filter(Boolean).map((x) => x.split(":")));
  // As duas listas que mudam a cada rodada (páginas com correção e fontes fora de dia) vêm de /avisos.js (gerar.mjs), que carrega antes deste arquivo.
  // Se ele não abriu, é pedido mais uma vez; página publicada antes dele (sem a tag) lê as <meta> que ela própria traz.
  const tagAvisos = document.querySelector('script[src^="/avisos.js"]');
  const avisosDasMetas = () => {
    const meta = (n) => (document.querySelector(`meta[name="${n}"]`) || {}).content || "";
    let fora = {};
    try { fora = JSON.parse(meta("fontes-fora-de-dia") || "{}"); } catch { /* sem a lista */ }
    return { correcoes: meta("correcoes-paginas"), fora };
  };
  let AVISOS = window.CDP_AVISOS || (tagAvisos ? null : avisosDasMetas());
  const avisosDepois = AVISOS ? null : new Promise((ok) => {
    const s = document.createElement("script");
    s.src = tagAvisos.getAttribute("src");
    s.onload = () => { AVISOS = window.CDP_AVISOS || null; ok(AVISOS); };
    s.onerror = () => ok(null);
    document.body.append(s);
  });
  // as fontes fora de dia (do situacao.json): {id: {m: último mês, s: situação, t: motivo}}. A linha "Dados até X: <motivo> Ver Atualização
  // dos dados" é o texto da própria fonte, sem texto novo; onde a nota dos dados já diz o motivo (deputados do PR, verba do Recife, folha de SP), só o link (menos na lista oficial antiga: a data da lista só está no texto da fonte). Em dia: nada.
  const SO_LINK_FORA = new Set(["assembleias/pr", "vereadores/recife", "folhas/SP"]);
  const idFonteDe = (id) => `fonte-${String(id).replace(/[^A-Za-z0-9]+/g, "-")}`;
  const textoForaDeDia = (id, f) => [`Dados até ${fmtMes(f.m)}${SO_LINK_FORA.has(id) && f.s !== "lista_antiga" ? "." : f.t} `, h("a", { href: `/atualizacao#${idFonteDe(id)}`, onclick: () => { S.origem = "fonte_fora_de_dia"; } }, "Ver Atualização dos dados"), "."];
  const linhaForaDeDia = (id, classe = "nota") => {
    if (AVISOS) { const f = (AVISOS.fora || {})[id]; return f ? h("p", { class: classe }, ...textoForaDeDia(id, f)) : null; }
    // o avisos.js ainda não chegou (2ª tentativa): a linha entra quando ele chegar
    const p = h("p", { class: classe, hidden: true });
    avisosDepois.then((x) => { const f = x && (x.fora || {})[id]; if (f) { add(p, ...textoForaDeDia(id, f)); p.hidden = false; } });
    return p;
  };
  const linhaCongelada = (id, rotulo = "Folha") => {
    const m = congeladas()[id];
    if (!m) return linhaForaDeDia(id);
    return m ? h("p", { class: "nota" }, `${rotulo} até ${fmtMes(Number(m))}: a fonte parou de publicar. O site mostra o último dado publicado (`, h("a", { href: "/atualizacao" }, "ver Atualização dos dados"), ").") : null;
  };
  const slugFonte = (c) => slugTxt(c.n).replace(/-/g, "_"); // "Campo Grande" → "campo_grande" (o id da fonte em situacao.json)
  const RESERVA = { pedido: null, r: {} };
  const reservaCids = () => { const m = document.querySelector('meta[name="reservas-tce"]'); return m ? m.content.split(/\s+/).filter(Boolean) : []; };
  const reservasDe = (c) => Object.values(RESERVA.r).filter((r) => r.ativa && String(r.cid) === String(c.cod));
  // lê a situação (só nas cidades com reserva) e, se alguma reserva está ligada, o arquivo do tribunal
  function carregarReserva(c) {
    if (!c || !reservaCids().includes(String(c.cod))) return Promise.resolve(null);
    if (!RESERVA.pedido) RESERVA.pedido = lerJSON("/dados/situacao.json").then((d) => { RESERVA.r = (d && d.reservas) || {}; }, () => { RESERVA.r = {}; });
    return RESERVA.pedido.then(() => Promise.all(reservasDe(c).map((r) => (r.tipo === "pessoa" ? carregarInterior(c.uf) : carregarCargo(c.uf)))));
  }
  // a reserva da parte ("camara" ou "prefeitura") da capital, se está ligada e o tribunal tem o dado dessa parte
  function usaTribunal(parte, c) {
    const r = reservasDe(c).find((x) => x.parte === parte);
    if (!r) return null;
    if (r.tipo === "pessoa") {
      const ic = interiorDe(c);
      return ic && (parte === "camara" ? (ic.v || []).length : [...(ic.pf || []), ...(ic.vp || [])].length) ? r : null;
    }
    const cg = cargoDe(c);
    return cg && (parte === "camara" ? cg.c && (cg.c.t || []).length : cg.pf || cg.vp) ? r : null;
  }
  const usaCamaraTrib = (c) => !camaraDe(c.cod) || !!usaTribunal("camara", c);
  const usaPrefTrib = (c) => !prefeituraDe(c.cod) || !!usaTribunal("prefeitura", c);
  // o aviso no topo do bloco do tribunal: o texto pronto do robô, o motivo, até quando vão os dados do tribunal e o link dele
  function avisoReserva(c, parte) {
    const r = usaTribunal(parte, c);
    if (!r) return null;
    const M = (r.tipo === "pessoa" ? interiorDe(c) : cargoDe(c)).meta;
    return h("p", { class: "aviso", role: "note" }, h("strong", null, `Dados do ${r.tribunal || M.tribunal}. `), r.aviso, r.motivo ? ` Motivo: ${r.motivo}.` : "",
      ` Os dados do tribunal vão até ${fmtMes(r.ate)}. `, h("a", { href: M.url, target: "_blank", rel: "noopener" }, `${M.tribunal} ↗`));
  }
  // ================================================================== interior por cargo (ES, PE, RJ): o total pago ao cargo
  // dados/interior-cargo/<uf>.json (coleta/tce/, formato "cargo"): nesses três estados o Tribunal de Contas publica, para cada
  // Câmara (e, no ES e em PE, cada Prefeitura) e cada mês, o TOTAL pago a um cargo e QUANTAS pessoas estavam nele, e não o valor
  // de cada pessoa. Por isso o site diz o que isso é: "em média, o total pago ao cargo dividido por N pessoas". Não é o salário
  // de ninguém: sem selo de "passa do teto", sem "ganha mais que X%", sem comparação com cidades de outro tipo (PB e CE têm
  // valor por pessoa) e sem página por pessoa. Pasta à parte de interior/ (outro formato): não misturar. O arquivo do estado
  // só é baixado ao abrir uma cidade dele (<meta name="dados-interior-cargo">, posta pelo publicacao/gerar.mjs).
  const CARGO = { pedidos: {}, dados: {} };
  function carregarCargo(uf) {
    const u = (uf || "").toLowerCase(), m = document.querySelector('meta[name="dados-interior-cargo"]');
    if (!u || (m && !m.content.split(/\s+/).includes(u))) return Promise.resolve(null);
    if (!CARGO.pedidos[u]) CARGO.pedidos[u] = lerJSON(`/dados/interior-cargo/${u}.json`).then((d) => (d && d.m ? (CARGO.dados[uf] = d) : null), () => null);
    return CARGO.pedidos[u];
  }
  const cargoDe = (c) => { const d = CARGO.dados[c.uf], x = d && d.m[String(c.cod)]; return x ? { ...x, meta: d.meta } : null; };
  // [[valor, meses seguidos], ...] desde meta.inicio → [[aaaamm, valor ou null], ...]
  const serieC = (arr, meta) => (arr || []).flatMap(([v, n]) => Array(n).fill(v)).map((v, i) => [mesMais(meta.inicio, i), v]);
  const valorC = (arr, meta, mes) => { const x = serieC(arr, meta).find(([m]) => m === mes); return x ? x[1] : null; };
  // o que o valor típico (vm) deixa de fora: o 13º e as férias (ES, pela verba) ou dezembro (PE e RJ, onde o total não separa)
  const semDecimoC = (M) => (M.uf === "ES" ? "sem o 13º nem as férias" : "sem dezembro, que costuma ter 13º");
  const pessoasC = (n) => `${num(n, 0)} ${n === 1 ? "pessoa" : "pessoas"}`;
  // os valores de cada mês, em tabela (meses nas linhas, o mais recente primeiro): quantas pessoas, o total pago ao cargo, a média
  // por pessoa (total ÷ pessoas) e, no ES, o 13º, as férias e a parte indenizatória que estão dentro do total
  function tabelaCargo(q, M, rotulo, umaPessoa) {
    const qs = serieC(q.q, M), ts = serieC(q.t, M);
    const extras = [["13º", serieC(q.d, M)], ["Férias", serieC(q.fe, M)], ["Indenizatório", serieC(q.i, M)]].filter(([, x]) => x.some(([, v]) => v));
    const linhas = qs.map(([m, n], i) => [m, n, ts[i] ? ts[i][1] : null, ...extras.map(([, x]) => (x[i] ? x[i][1] : null))]).reverse();
    return h("details", { class: "tabela" }, h("summary", null, "Ver os valores de cada mês em tabela"),
      rolagem(rotulo, h("table", { class: "tabela-gov" },
        h("thead", null, h("tr", null, h("th", null, "Mês"), h("th", { class: "num" }, "Pessoas"), h("th", { class: "num" }, "Total pago ao cargo (R$)"),
          h("th", { class: "num" }, umaPessoa ? "Por pessoa (R$)" : "Em média por pessoa (R$)"), extras.map(([t]) => h("th", { class: "num", title: "dentro do total" }, `${t} (R$)`)))),
        h("tbody", null, linhas.map(([m, n, t, ...ex]) => h("tr", null, h("td", null, fmtMes(m)), h("td", { class: "num" }, n === null ? "—" : String(n)),
          h("td", { class: "num" }, t === null ? "—" : num(t, 0)), h("td", { class: "num" }, t !== null && n ? num(t / n, 0) : "—"),
          ex.map((v) => h("td", { class: "num" }, v ? num(v, 0) : "—"))))))));
  }
  const fonteCargo = (M, cg, c) => h("li", null, "Fonte: ", h("a", { href: M.url, target: "_blank", rel: "noopener" }, `${M.tribunal}, dados abertos ↗`), `, folha até ${fmtMes(M.ultimo_mes)}. `,
    cg.f ? [h("a", { href: cg.f, target: "_blank", rel: "noopener" }, `Ver a folha ${deCidade(c)} na fonte ↗`), "."] : null);
  // a Câmara: quanto a Câmara pagou ao cargo de vereador (total e média por pessoa) e, no ES e em PE, quem está no cargo.
  // Devolve { nos, comNomes } (comNomes: a lista dos nomes já vem na folha; senão, quem usa mostra a dos eleitos do TSE)
  function vereadoresCargo(c) {
    const cg = usaCamaraTrib(c) && cargoDe(c);
    if (!cg || !cg.c || !(cg.c.t || []).length) return null;
    const M = cg.meta, q = cg.c, rj = !(M.papeis || []).includes("prefeito"); // o RJ só tem a Câmara, e a fonte diz "agente político"
    const gente = rj ? "agente político" : "vereador", cad = cg.cad || c.nv, teto = c.pop ? tetoVereador(c.pop) : null;
    const mes = q.u || M.ultimo_mes, n = valorC(q.q, M, mes), total = valorC(q.t, M, mes);
    const auxilio = q.vm && q.vmr != null && q.vm - q.vmr > 1 ? q.vm - q.vmr : null;
    const ps = q.ps || [], comNomes = ps.length > 0;
    const partidos = {};
    ps.forEach((p) => { if (p.pt) partidos[p.pt] = (partidos[p.pt] || 0) + 1; });
    const semPt = ps.filter((p) => !p.pt).length;
    const cargoP = (p) => (p.pr ? "presidente da Câmara" : cargoFolha(p.g) === "vereador" ? null : cargoFolha(p.g));
    const nos = [
      avisoReserva(c, "camara"),
      h("div", { class: "estatisticas" },
        q.vm ? estatistica(`Em média, por ${gente}`, reais(q.vm), `por mês: o total pago ao cargo dividido pelas pessoas no cargo (mediana de ${q.vmn} meses, ${semDecimoC(M)})`) : null,
        total != null && n ? estatistica("Total pago ao cargo", reais(total), `em ${fmtMes(mes)}, para ${pessoasC(n)} no cargo`) : null,
        cad ? estatistica("Vereadores eleitos", num(cad, 0), "em 2024, pelo TSE") : null,
        estatSalarioMedio(c)),
      auxilio ? h("p", { class: "nota" }, `Desse valor, ${reais(auxilio)} em média são auxílios (parte indenizatória, como auxílio-alimentação).`) : null,
      h("p", { class: "discreto" }, `É uma média: o total que a Câmara pagou ao cargo ${rj ? "de agente político" : "de vereador"}, dividido pelo número de pessoas no cargo. O ${tribunal(c.uf)} não publica quanto recebe cada ${gente}: o presidente da Câmara, quem entrou ou saiu no meio do mês e quem teve 13º ou férias ficam somados aos outros.`),
      n ? h("p", { class: "discreto" }, `Em ${fmtMes(mes)}: ${pessoasC(n)} ${rj ? "como agente político na Câmara" : "no cargo de vereador"}${total != null ? `, ${reais(total)} no total pago ao cargo` : ""}. ${cad ? `A cidade tem ${cad} vereadores eleitos${n !== cad ? `; com outra quantidade na folha (suplente, quem saiu no meio do mês), a média não representa um vereador` : ""}.` : ""}`) : null,
      !q.vm && n ? h("p", { class: "nota" }, "Não há meses suficientes com a quantidade esperada de pessoas para calcular uma média por vereador: aqui só estão o total e a quantidade.") : null,
      comNomes ? [
        h("h2", { class: "h3" }, `Quem está no cargo de vereador, na folha de ${fmtMes(q.pm)}`),
        h("p", { class: "discreto pequeno" }, [`${pessoasC(ps.length)} na lista, sem o valor de cada uma (a fonte só publica o total do cargo)`, Object.entries(partidos).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([pt, k]) => `${pt} ${k}`).join(" · "),
          semPt ? `partido não identificado ${semPt}` : null].filter(Boolean).join(" · ") + "."),
        h("div", { class: "lista-estado__grupo" }, ps.map((p) => h("span", { class: "pessoa-chip pessoa-chip--fixo" }, p.n, h("small", null, [p.pt, cargoP(p)].filter(Boolean).join(" · "))))),
      ] : [h("p", { class: "nota" }, "A fonte não tem os nomes: a lista abaixo é a dos eleitos em 2024 (TSE).")],
      notaTeto(c, faixaDe(c.pop)),
      tabelaCargo(q, M, "Vereadores, mês a mês", false),
      h("ul", { class: "lista nota" },
        h("li", null, M.nota),
        (M.notas || []).map((x) => h("li", null, x)),
        cg.sc ? h("li", null, `A Câmara ainda não tinha mandado ao Tribunal a folha de ${mesesTxt(cg.sc)}.`) : null,
        cg.zc ? h("li", null, `A folha da Câmara de ${mesesTxt(cg.zc)} chegou sem ${rj ? "agentes políticos" : "o cargo de vereador"}.`) : null,
        fonteCargo(M, cg, c)),
    ];
    return { nos, comNomes };
  }
  // a Prefeitura (ES e PE): o prefeito e o vice, com o nome e o valor. Com uma pessoa só no cargo, o total é o valor dela
  function secPrefeituraCargo(c) {
    const cg = usaPrefTrib(c) && cargoDe(c);
    if (!cg || !(cg.meta.papeis || []).includes("prefeito") || !(cg.pf || cg.vp)) return null;
    const M = cg.meta, mes = Math.min(cg.up || M.ultimo_mes, M.ultimo_mes);
    const papel = (q, rotulo, f, m, neutro) => {
      if (!q || !(q.t || []).length) return h("p", { class: "nota" }, `O ${rotulo} não aparece na folha da Prefeitura de ${fmtMes(mes)}.`);
      const ps = q.ps || [], n = valorC(q.q, M, mes), t = valorC(q.t, M, mes);
      const nome = ps.length ? ps.map((p) => p.n).join(", ") : rotulo;
      const cargo = ps.length === 1 ? cargoInt(ps[0], f, m, neutro) : maiuscula(rotulo);
      const sub = [cargo, ps.length === 1 ? ps[0].pt : null, ps.length && q.pm !== M.ultimo_mes ? `na folha de ${fmtMes(q.pm)}` : null].filter(Boolean).join(" · ");
      let valor;
      if (!n) valor = h("small", null, ps.length ? `não está no cargo na folha de ${fmtMes(mes)}; última folha em que aparece: ${fmtMes(q.pm)}` : `sem pessoa no cargo em ${fmtMes(mes)}`);
      else if (n === 1 && q.vm) valor = [h("strong", null, reais(q.vm)), h("small", null, "por mês, típico")];
      else if (n === 1 && t != null) valor = [h("strong", null, reais(t)), h("small", null, `por mês, em ${fmtMes(mes)}`)];
      else if (n === 1) valor = h("small", null, `está na folha como ${rotulo}, e a fonte não mostra valor pago ao cargo`);
      else valor = [h("strong", null, t != null ? reais(t) : "—"), h("small", null, `no total pago ao cargo, para ${pessoasC(n)} em ${fmtMes(mes)}`)];
      return h("div", { class: "folha-linha" },
        h("span", { class: "folha-linha__texto" }, h("span", { class: "pessoa-linha__nome" }, nome), sub ? h("small", null, sub) : null),
        h("span", { class: "folha-linha__valor" }, valor));
    };
    return h("section", { class: "bloco", id: "prefeitura" },
      h("p", { class: "rotulo" }, "Prefeitura"),
      h("h2", null, `Quanto a Prefeitura paga ao prefeito e ao vice ${deCidade(c)}`),
      h("p", { class: "discreto" }, `Pela folha que a Prefeitura manda ao ${tribunal(c.uf)}: o total pago a cada cargo e quantas pessoas estavam nele, mês a mês, desde ${fmtMes(M.inicio)}. Com uma pessoa só no cargo, o total é o valor dela.`),
      h("article", { class: "cartao" },
        avisoReserva(c, "prefeitura"),
        h("div", { class: "folha-lista" }, papel(cg.pf, "prefeito", "Prefeita", "Prefeito", "Prefeito(a)"), papel(cg.vp, "vice-prefeito", "Vice-prefeita", "Vice-prefeito", "Vice-prefeito(a)")),
        (cg.pf && cg.pf.vm) || (cg.vp && cg.vp.vm) ? h("p", { class: "nota" }, `Valor típico: a mediana dos meses recentes em que havia uma pessoa no cargo, ${semDecimoC(M)}.`) : null,
        cg.pf && (cg.pf.t || []).length ? [h("p", { class: "rotulo", style: "margin:10px 0 0" }, "Prefeito"), tabelaCargo(cg.pf, M, "Prefeito, mês a mês", true)] : null,
        cg.vp && (cg.vp.t || []).length ? [h("p", { class: "rotulo", style: "margin:10px 0 0" }, "Vice-prefeito"), tabelaCargo(cg.vp, M, "Vice-prefeito, mês a mês", true)] : null,
        h("ul", { class: "lista nota" },
          h("li", null, M.nota),
          cg.sp ? h("li", null, `A Prefeitura ainda não tinha mandado ao Tribunal a folha de ${mesesTxt(cg.sp)}.`) : null,
          h("li", null, "Só o que a Prefeitura paga ao cargo: os gastos por pessoa (carro oficial, viagens, equipe) não estão na folha."),
          fonteCargo(M, cg, c))));
  }
  // O salário de verdade de um vereador da cidade, onde a Câmara publica (capitais com vereador por vereador): o
  // subsídio de hoje, igual para todos, ou, onde vem da folha, a mediana do que foi para o bolso em 2025. Nas outras
  // cidades só existe o teto da Constituição, e o site não compara o teto com nada: o salário pode ser bem menor.
  function salarioReal(c) {
    const cam = camaraDe(c.cod);
    const ic = usaCamaraTrib(c) && interiorDe(c);
    if (ic && ic.v && ic.v.length) {
      const med = mediana(ic.v.filter((q) => q.x).map((q) => tipicoInt(q, ic.meta)).filter(Boolean));
      return med ? { v: med, ano: anoAtual(), oQue: "o valor típico do vereador", folha: true, tribunal: ic.meta.tribunal } : null;
    }
    if (!cam || usaTribunal("camara", c)) return null; // com a reserva por cargo ligada, não há valor de cada vereador
    const sub = (cam.subsidio || [])[(cam.subsidio || []).length - 1];
    if (sub && !cam.subsidio_folha) return { v: sub[1], ano: anoAtual(), oQue: "o salário de hoje", desde: sub[0], folha: false };
    const C = colegas(`v${c.cod}`, "2025");
    return C.n && C.gm ? { v: C.gm, ano: "2025", oQue: "a mediana de 2025", folha: true } : null;
  }
  // Cidade com os dados de cada vereador (capitais): salário de verdade e a lista com link para cada um
  function vereadoresDaCidade(c) {
    const cam = camaraDe(c.cod);
    if (!cam) return null;
    const todos = S.D.p.filter((q) => q.k === "v" && q.cid === c.cod);
    const agora = todos.filter((q) => q.x).sort((a, b) => a.n.localeCompare(b.n, "pt-BR"));
    const sairam = todos.filter((q) => !q.x).sort((a, b) => a.n.localeCompare(b.n, "pt-BR"));
    const C = colegas(`v${c.cod}`, "2025");
    const sub = (cam.subsidio || [])[(cam.subsidio || []).length - 1];
    const teto = c.pop ? tetoVereador(c.pop) : null;
    const noTeto = sub && teto && Math.abs(sub[1] - teto) < 1;
    const temEquipe = todos.some((q) => q.eq) || cam.equipe_custo;
    // o salário de um vereador: o subsídio de hoje (igual para todos) ou, onde vem da folha, a mediana de 2025
    const sal = salarioReal(c);
    const chip = (q) => h("a", { class: "pessoa-chip", href: urlDe(q.id), onclick: () => { S.origem = "cidade"; } },
      avatar(q, "p"), q.n, h("small", null, `${q.pt || "sem partido"}${q.sup ? " · suplente" : ""}`));
    const partidos = {};
    agora.forEach((q) => { partidos[q.pt] = (partidos[q.pt] || 0) + 1; });
    const mulheres = agora.filter((q) => q.g === "Vereadora").length;
    return [
      h("div", { class: "estatisticas" },
        sub && !cam.subsidio_folha ? (bolsoCapital(c) && bolsoCapital(c)[3] ? null /* o cartão do topo já traz o subsídio, a data e o teto */ : estatistica("Salário de cada vereador", reaisC(sub[1]), `por mês desde ${fmtMes(sub[0])}${noTeto ? ", o máximo que a Constituição permite" : ""}`))
          : C.n && !(bolsoCapital(c) && Math.round(C.gm) === bolsoCapital(c)[0]) ? estatistica("Vai para o bolso de um vereador", reais(C.gm), "por mês em 2025, pela folha de pagamento da Câmara (mediana)") : null,
        // ao lado do salário: o salário médio da cidade, quanto acima ele fica e o "ganha mais que X%"
        estatSalarioMedio(c),
        sal ? comparaSalarioMedio(c, sal.v, sal.oQue) : null,
        podeComparar({ cargo: true }) && sal && smDoAno(sal.ano) ? estatisticaPop(sal.v / smDoAno(sal.ano)) : null),
      // numa linha à parte: o custo do mandato (salário + verba) e a equipe
      h("div", { class: "estatisticas" },
        C.n ? estatistica("Custo típico de um vereador", reais(C.tm), cam.sem_verba ? "por mês em 2025: só o salário, a Câmara não tem verba de gabinete (mediana)" : !cam.verba_nome ? "por mês em 2025: só o salário; os gastos do mandato não são publicados na fonte que lemos (mediana)" : "por mês em 2025: salário + verba do gabinete (mediana)") : null,
        C.n && C.cm ? estatistica("Verba do gabinete usada", reais(C.cm), `por mês em 2025 (mediana)${vigenciasVerba(cam, 2025) ? `, de até ${textoVigenciasVerba(vigenciasVerba(cam, 2025), { ano: 2025 })}` : (cam.verba_mes || {})["2025"] ? `, de até ${reais(cam.verba_mes["2025"])}` : ""}`) : null,
        C.n && C.em ? estatistica("Equipe de um gabinete", reais(C.em), `por mês em 2025 (mediana), à parte: vai para os assessores`) : null),
      (cam.notas || []).map((n) => h("p", { class: "nota" }, n)),
      (bolsoCapital(c) || [])[2] && cam.salario_nota ? h("p", { class: "nota", id: "conta-bolso" }, cam.salario_nota) : null,
      h("h2", { class: "h3", id: "vereadores-lista" }, `Os ${agora.length} vereadores no cargo, um a um`),
      h("p", { class: "discreto pequeno" }, `${Object.entries(partidos).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([pt, n]) => `${pt} ${n}`).join(" · ")} — ${mulheres} ${mulheres === 1 ? "mulher" : "mulheres"} de ${agora.length}. Toque num nome para ver o salário${cam.sem_verba || !cam.verba_nome ? "" : ", a verba do gabinete"} mês a mês${temEquipe ? " e a equipe" : ""}.`),
      h("div", { class: "lista-estado__grupo" }, agora.map(chip)),
      sairam.length ? h("details", { class: "problemas" }, h("summary", null, `Quem ocupou um gabinete e saiu (${sairam.length})`), h("div", { class: "lista-estado__grupo" }, sairam.map(chip))) : null,
    ];
  }
  // a Câmara comparada com as das cidades do mesmo tamanho (faixa de população), por habitante: como na posição dos
  // políticos, "custa menos que X%" abaixo da mediana e "mais que X%" acima (sem cor de bom/ruim), arredondando para
  // baixo; lugar (de 0 a 100) é a posição na régua da imagem
  function comparacaoCidade(c) {
    const faixa = faixaDe(c.pop);
    const mesmos = CID.m.filter((x) => temCusto(x) && faixaDe(x.pop) === faixa);
    const med = mediana(mesmos.map(porHabMes));
    const outras = Math.max(1, mesmos.length - 1);
    const abaixo = mesmos.filter((x) => porHabMes(x) < porHabMes(c)).length, acima = mesmos.filter((x) => porHabMes(x) > porHabMes(c)).length;
    const pct = temCusto(c) && mesmos.length > 1 ? Math.floor((abaixo / outras) * 100) : null;
    const pctMais = pct === null ? null : Math.floor((acima / outras) * 100);
    const lugar = ((abaixo + Math.max(0, outras - abaixo - acima) / 2) / outras) * 100;
    return { faixa, mesmos, med, outras, pct, pctMais, lugar };
  }
  // o teto da Constituição para o salário do vereador da cidade (com a folha do interior, sem a frase do "não comparamos")
  function notaTeto(c, faixa, semFolha) {
    return h("p", { class: "nota" }, `A Constituição (art. 29) deixa uma cidade com ${nomeFaixa(faixa)} pagar ao vereador até ${num(CID.meta.faixas_teto[faixa][1] * 100, 0)}% do salário do deputado estadual, que é no máximo ${reais(CID.meta.teto_deputado_estadual)}. Esse é o teto: o salário de cada vereador é fixado pela própria Câmara e pode ser menor.${semFolha ? " Como ainda não há uma fonte nacional com esse salário, aqui não comparamos o teto com o salário médio da cidade." : ""}`);
  }
  // Cidade com o salário de cada vereador (capitais e quem tem a folha do Tribunal de Contas): "quanto ganha cada um"; as outras não prometem o salário
  const tituloCidade = (c) => (camaraDe(c.cod) || vereadoresInterior(c)
    ? `Vereadores ${deCidade(c)} (${c.uf}): quanto ganha cada um e quanto custa a Câmara | Contas do Poder`
    : `Câmara ${deCidade(c)} (${c.uf}): quanto custa e o teto do salário do vereador | Contas do Poder`);
  // quanto recebe um vereador, nas capitais com a folha da Câmara: [mediana, quantos, 1 se passa do teto e a nota da cidade explica]; vem do build (<meta name="dado-capitais-bolso">), o mesmo número do HTML
  const bolsoCapital = (c) => { try { return (JSON.parse((document.querySelector('meta[name="dado-capitais-bolso"]') || {}).content || "{}"))[String(c.cod)] || null; } catch { return null; } };
  function secCidade(c) {
    const tem = temCusto(c) || c.suspeito;
    const detalhe = (usaTribunal("camara", c) ? null : vereadoresDaCidade(c)) || vereadoresInterior(c);
    const cg = detalhe ? null : vereadoresCargo(c); // ES, PE, RJ: o total pago ao cargo (não é o valor de cada vereador)
    const ic = usaCamaraTrib(c) && interiorDe(c);
    const prob = problemaCidade(c);
    if (prob) evento("ver_problema_cidade", { cidade: c.n, uf: c.uf, problema: prob.tipo });
    const { faixa, mesmos, med, outras, pct, pctMais } = comparacaoCidade(c);
    const doEstado = CID.m.filter((x) => x.uf === c.uf && temCusto(x)).sort((a, b) => porHabMes(b) - porHabMes(a));
    const posUF = doEstado.findIndex((x) => x.cod === c.cod);
    const teto = tetoVereador(c.pop);
    const lista = h("div", { class: "vereadores" }, h("p", { class: "discreto pequeno" }, "Carregando os vereadores…"));
    if (!detalhe && !(cg && cg.comNomes)) carregarVereadores(c.uf).then((d) => {
      const vs = d[String(c.cod)] || [];
      lista.textContent = "";
      if (!vs.length) { lista.append(h("p", { class: "discreto pequeno" }, "Sem a lista de eleitos do TSE para esta cidade.")); return; }
      const partidos = {};
      vs.forEach(([, pt]) => { partidos[pt] = (partidos[pt] || 0) + 1; });
      const mulheres = vs.filter(([, , g]) => g === "F").length;
      add(lista,
        h("p", { class: "discreto pequeno" }, `${Object.entries(partidos).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([pt, n]) => `${pt} ${n}`).join(" · ")} — ${mulheres} ${mulheres === 1 ? "mulher" : "mulheres"} de ${vs.length}.`),
        h("div", { class: "lista-estado__grupo" }, vs.map(([nome, pt]) => h("span", { class: "pessoa-chip pessoa-chip--fixo" }, nome, h("small", null, pt)))));
    }, () => { lista.textContent = "Não foi possível carregar os vereadores."; });
    const caixa = h("div", { class: "grafico" });
    if (tem && mesmos.length > 5) graficoPontos(caixa, c.id, mesmos.map((x) => ({ id: x.id, n: x.n, sub: x.uf, v: porHabMes(x) })), reaisC);
    // imagem só para Câmara com o gasto informado; o texto, para todas
    const spec = specCidade(c) || { textoZap: textoCidade(c), link: endereco() ? `${origem()}${urlCidade(c)}` : "", medir: { conteudo: "cidade", cidade: c.n, uf: c.uf } };
    return h("article", { class: "cartao conta", id: "cidade" },
      h("div", { class: "conta__topo" }, avatarCidade("g"),
        h("div", null,
          h("p", { class: "rotulo" }, "Câmara Municipal"),
          h("h1", { class: "conta__nome" }, `${c.n} (${c.uf})`),
          h("div", { class: "conta__sub" }, h("span", null, `${num(c.pop, 0)} habitantes${c.nv ? ` · ${c.nv} vereadores` : ""}${c.cap ? " · capital" : ""}`))),
        null),
      // a mesma frase do primeiro parágrafo do HTML entregue (gerar.mjs, fraseBolso): o app apaga o HTML inicial e a escreve de novo, com o mesmo número
      bolsoCapital(c) ? h("p", { class: "conta__texto" }, bolsoCapital(c)[3] ? `O subsídio de cada vereador ${deCid(c.cod)} é de ${reaisC(bolsoCapital(c)[0])} por mês (desde ${fmtMes(bolsoCapital(c)[3])}).` : `Um vereador ${deCid(c.cod)} recebe ${reais(bolsoCapital(c)[0])} por mês (mediana de 2025, bruto${bolsoCapital(c)[2] ? "; a folha soma o subsídio, outros pagamentos previstos em lei e o 13º, a conta está na nota sobre a folha, antes da lista" : ""}).`) : null,
      h("div", { class: "cidade__corpo" },
        tem ? h("div", { class: "estatisticas" },
          bolsoCapital(c) && bolsoCapital(c)[3] ? estatistica("Subsídio do vereador", reaisC(bolsoCapital(c)[0]), h("span", null, `por mês, desde ${fmtMes(bolsoCapital(c)[3])}, fixado para o cargo${c.pop && Math.abs(bolsoCapital(c)[0] - tetoVereador(c.pop)) < 1 ? ", o máximo que a Constituição permite" : ""} (não inclui outros pagamentos)`)) : bolsoCapital(c) ? estatistica("Um vereador recebe", reais(bolsoCapital(c)[0]), h("span", null, `por mês em 2025, bruto (mediana dos ${bolsoCapital(c)[1]} com 3 meses ou mais no cargo; pela folha de pagamento da Câmara). `,
            bolsoCapital(c)[2] ? "A folha soma o subsídio, outros pagamentos previstos em lei e o 13º: " : "", h("a", { href: bolsoCapital(c)[2] ? "#conta-bolso" : "#vereadores-lista", onclick: (e) => { e.preventDefault(); const a = document.getElementById(bolsoCapital(c)[2] ? "conta-bolso" : "vereadores-lista") || document.querySelector("#cidade .lista-estado__grupo"); if (a) a.scrollIntoView({ block: "center" }); } }, bolsoCapital(c)[2] ? "ver a conta" : "ver a lista"))) : null,
          estatistica("Custo da Câmara por mês", compacto(c.custo / 12), `${compacto(c.custo)} em ${c.ano}`),
          estatistica("Por habitante", reaisC(porHabMes(c)), `por mês (${reais(c.custo / c.pop)} por ano)`),
          c.nv ? estatistica("Custo da Câmara por vereador", compacto(c.custo / 12 / c.nv), `por mês: todo o gasto da Câmara dividido pelos ${c.nv} vereadores (não é o salário)`) : null) :
          h("p", { class: "aviso aviso--forte" }, h("strong", null, "A Prefeitura não informou corretamente o gasto da Câmara. "), `Nas contas que ${c.n} enviou ao Tesouro Nacional, o gasto da Câmara Municipal não aparece (está vazio ou zerado, ou a declaração não foi entregue). Por isso não dá para mostrar quanto a Câmara custa.`),
        tem ? botaoCompartilhar(spec, "cartao") : null,
        c.suspeito ? h("p", { class: "aviso aviso--forte" }, h("strong", null, "Este valor parece errado. "), `É muito menor que o das cidades do mesmo tamanho (mediana de ${reaisC(med)} por habitante, por mês). Provavelmente a Prefeitura informou parte do gasto da Câmara em outra função nas contas enviadas ao Tesouro Nacional. Por isso esta cidade fica fora das comparações.`) : null,
        prob && prob.tipo === "antigo" ? h("p", { class: "aviso" }, h("strong", null, `A Prefeitura ainda não entregou as contas de ${anoRecente()}. `), `Mostramos o gasto de ${c.ano}, o último informado ao Tesouro Nacional.`) : null,
        prob ? cobrarCidade(c, prob, med) : null,
        tem && pct !== null ? h("p", { class: "destaque" }, `Por habitante, a Câmara ${deCidade(c)} custa ${pctMais < 50 ? `mais que ${pct}%` : `menos que ${pctMais}%`} das outras ${num(outras)} cidades do mesmo tamanho (${nomeFaixa(faixa)}). A mediana delas é ${reaisC(med)} por habitante, por mês.`) : null,
        tem && posUF >= 0 ? h("p", { class: "discreto" }, `${posUF + 1}ª mais cara por habitante entre as ${doEstado.length} cidades ${deUF(c.uf)} com dados.`) : null,
        tem && mesmos.length > 5 ? h("div", null, h("p", { class: "discreto pequeno", style: "margin:0 0 4px" }, `Cada ponto é uma cidade com ${nomeFaixa(faixa)}: custo da Câmara por habitante, por mês. Toque num ponto para ver qual é.`), caixa) : null,
        detalhe || [cg ? cg.nos : null, cg && cg.comNomes ? null : [h("div", { class: "estatisticas" },
          estatistica("Salário máximo do vereador", `até ${reais(teto)}`, "por mês hoje, pela Constituição"),
          cg ? null : estatSalarioMedio(c)),
        cg ? null : notaTeto(c, faixa, true),
        h("h2", { class: "h3" }, c.nv ? `Os ${c.nv} vereadores eleitos em 2024` : "Vereadores eleitos em 2024"), c.nv ? null : h("p", { class: "nota" }, "O arquivo do TSE que o site lê não traz os vereadores eleitos desta cidade: por isso a página não mostra quantos são nem divide o gasto da Câmara entre eles."), lista]],
        fimCompartilhar(spec),
        h("ul", { class: "lista nota" },
          h("li", null, `Custo da Câmara: tudo o que ela gastou em ${c.ano || "no ano"} (salários de vereadores e servidores, prédio, contratos), segundo as contas que a prefeitura entregou ao Tesouro Nacional (Siconfi, função Legislativa). Não é o salário de cada vereador.`),
          ic ? h("li", null, `Vereadores: quem aparece na folha que a Câmara manda ao ${ic.meta.tribunal || tribunal(c.uf)}, mês a mês desde ${fmtMes(ic.meta.inicio)}.`)
          : cg ? h("li", null, `Vereadores: o total que a Câmara pagou ao cargo e quantas pessoas estavam nele, mês a mês, segundo o ${tribunal(c.uf)}. Não é o salário de cada vereador.`)
          : detalhe ? h("li", null, "Vereadores: quem ocupa cada gabinete hoje, com os suplentes que assumiram, segundo a própria Câmara. Salário, verba do gabinete e equipe de cada um vêm dos dados abertos da Câmara Municipal.")
            : h("li", null, "Vereadores: eleitos em 2024, segundo o TSE. Quem assumiu depois (suplentes) ainda não aparece."))));
  }
  // Prefeitura: prefeito, vice, secretários (e subprefeitos, em São Paulo), com link para cada um
  function secPrefeitura(c) {
    const pref = prefeituraDe(c.cod);
    if (!pref) return null;
    const todos = S.D.p.filter((q) => q.k === "p" && q.cid === c.cod);
    const agora = todos.filter((q) => q.x), sairam = todos.filter((q) => !q.x);
    const linha = (q) => pessoaLinha(q, pastaCurtaP(q), urlDe(q.id), () => { S.origem = "cidade"; });
    const ultimoValor = (tp) => { const q = agora.find((x) => x.tp === tp && !x.ced); return q ? (q.t.find((t) => t[0] === pref.ultimo_mes) || [])[1] : null; };
    const tipico = (tp) => mediana(agora.filter((x) => x.tp === tp && !x.ced).map((x) => (x.t.find((t) => t[0] === pref.ultimo_mes) || [])[1]).filter(Boolean));
    // grupo com mais de 8 pessoas começa fechado
    const grupo = (titulo, tps, nome) => {
      const g = agora.filter((q) => tps.includes(q.tp));
      if (!g.length) return null;
      return g.length > 8 ? listaFechada(`${titulo} (${g.length})`, nome, listaPessoas(g.map(linha)))
        : [h("p", { class: "rotulo", style: "margin:6px 0 0" }, `${titulo} (${g.length})`), listaPessoas(g.map(linha))];
    };
    return h("section", { class: "bloco", id: "prefeitura" },
      h("p", { class: "rotulo" }, "Prefeitura"),
      h("h2", null, `Quanto recebem o prefeito, os secretários${agora.some((q) => q.tp === "sb") ? " e os subprefeitos" : ""} ${deCid(c.cod)}`),
      h("p", { class: "discreto" }, `Pela folha de pagamento que a Prefeitura publica todo mês, com o nome de cada um. Valores brutos de ${fmtMes(pref.ultimo_mes)}.`),
      h("article", { class: "cartao" },
        h("div", { class: "estatisticas" },
          ultimoValor("pr") ? estatistica(agora.find((x) => x.tp === "pr").g.startsWith("Prefeita") ? "Prefeita" : "Prefeito", reais(ultimoValor("pr")), `em ${fmtMes(pref.ultimo_mes)}`) : null,
          tipico("se") ? estatistica("Secretário municipal", reais(tipico("se")), "típico (mediana)") : null,
          tipico("sb") ? estatistica("Subprefeito", reais(tipico("sb")), "típico (mediana)") : null),
        grupo("Prefeito e vice", ["pr", "vp"], "prefeito"), grupo("Secretários", ["se"], "secretarios"), grupo("Subprefeitos", ["sb"], "subprefeitos"),
        sairam.length ? listaFechada(`Quem passou pela Prefeitura desde 2025 e saiu (${sairam.length})`, "sairam_prefeitura", listaPessoas(sairam.map(linha))) : null,
        h("p", { class: "nota" }, "Só o que cada um recebe: a Prefeitura não publica os gastos por pessoa (carro oficial, viagens, equipe). Quem tem decisão judicial para não aparecer na folha não aparece aqui."),
        pref.salario_nota ? h("p", { class: "nota" }, pref.salario_nota) : null,
        (pref.notas || []).map((n) => h("p", { class: "nota" }, n)),
        linhaCongelada(`prefeituras/${slugFonte(pref)}`),
        h("p", { class: "nota" }, "Fonte: ", h("a", { href: pref.fonte, target: "_blank", rel: "noopener" }, "folha de pagamento publicada pela Prefeitura"), ".")));
  }
  // chamada para as capitais com vereador por vereador ou com a Prefeitura
  function destaqueCapitais(atual) {
    const cods = [...new Set([...cidadesCamara(), ...cidadesPrefeitura()].map((c) => c.cod))];
    const cs = cods.map((cod) => ({ ...(camaraDe(cod) || prefeituraDe(cod)), cod })).filter((c) => !atual || c.cod !== atual.cod)
      .sort((a, b) => (b.cod === SP) - (a.cod === SP) || a.n.localeCompare(b.n, "pt"));
    if (!cs.length) return null;
    const n = S.D.p.filter((q) => q.k === "v" && q.x).length;
    return h("div", { class: "cartao destaque-cidade" },
      h("span", { class: "etiqueta" }, "Novo"),
      h("strong", null, "Capitais, pessoa por pessoa"),
      h("span", { class: "pequeno discreto" }, [
        cidadesCamara().length ? `${n} vereadores em ${cidadesCamara().length} capitais: salário, verba do gabinete mês a mês e, onde a Câmara publica, a equipe de cada gabinete.` : null,
        cidadesPrefeitura().length ? `O prefeito, o vice e os secretários ${cidadesPrefeitura().length === 1 ? deCid(cidadesPrefeitura()[0].cod) : `de ${listaE(cidadesPrefeitura().map((c) => c.n))}`}: quanto cada um recebe, mês a mês.` : null,
      ].filter(Boolean).join(" ")),
      h("div", { class: "lista-estado__grupo" }, cs.map((c) => h("a", { class: "pessoa-chip", href: urlCidade(c), onclick: () => { S.origem = "destaque_capitais"; } },
        c.n, h("small", null, [c.uf, camaraDe(c.cod) ? `${S.D.p.filter((q) => q.k === "v" && q.x && q.cid === c.cod).length} vereadores` : null, prefeituraDe(c.cod) ? "Prefeitura" : null].filter(Boolean).join(" · "))))));
  }
  // Seção da página inicial (e embaixo da página de uma cidade): procurar a cidade e as mais caras do estado
  function secCamaras(atual) {
    const sec = h("section", { class: "bloco", id: "cidades" });
    const corpo = h("div", { style: "display:grid;gap:12px" }, h("p", { class: "discreto" }, "Carregando as câmaras…"));
    let uf = atual ? atual.uf : S.ufLista || "SP", completo = false;
    const input = h("input", { type: "search", id: "busca-cidade", placeholder: "Sua cidade. Ex.: Campinas", autocomplete: "off" });
    const sug = h("div", { class: "sugestoes", hidden: true });
    input.addEventListener("input", () => {
      sug.textContent = "";
      encontrarCidades(input.value, 8).forEach((c) => sug.append(h("button", { type: "button", class: "sugestao", onclick: () => irParaCidade(c, "busca_cidade") },
        avatarCidade("p"), h("span", null, `${c.n} (${c.uf})`, h("small", null, `${num(c.pop, 0)} habitantes${c.nv ? ` · ${c.nv} vereadores` : ""}`)))));
      sug.hidden = !sug.children.length;
    });
    // a lista completa do estado: ordenada por habitante (como antes), pelo custo da Câmara, pela população ou pelo nome, com filtro
    // pelo nome da cidade e o CSV da lista que está na tela (só esta lista é refeita: o campo não perde o foco)
    let ordemLista = "hab", filtroLista = "";
    const ORDENS = { hab: ["Custo por habitante (maior primeiro)", (a, b) => porHabMes(b) - porHabMes(a), (c) => reaisC(porHabMes(c))],
      custo: ["Custo da Câmara por mês (maior primeiro)", (a, b) => b.custo - a.custo, (c) => compacto(c.custo / 12)],
      pop: ["Habitantes (mais primeiro)", (a, b) => b.pop - a.pop, (c) => `${num(c.pop, 0)} hab.`],
      nome: ["Nome (A a Z)", (a, b) => a.n.localeCompare(b.n, "pt-BR"), (c) => reaisC(porHabMes(c))] };
    function listaCompleta(doEstado, linhaBase) {
      const caixa = h("div", { class: "rank-lista" });
      const max = Math.max(...doEstado.map(porHabMes), 0.01);
      const atualLista = () => { const t = semAcento(filtroLista).trim(); return doEstado.filter((c) => !t || semAcento(c.n).includes(t)).sort(ORDENS[ordemLista][1]); };
      const titulo = h("h3", null);
      const pintar = () => {
        const itens = atualLista();
        titulo.textContent = `${filtroLista.trim() ? `${itens.length} de ${doEstado.length}` : `As ${doEstado.length}`} cidades de ${ESTADOS[uf]} com dados · ${ORDENS[ordemLista][0].toLowerCase()}`;
        caixa.textContent = "";
        itens.forEach((c, i) => {
          const l = linhaBase(c, i + 1);
          // o valor mostrado é o da ordem escolhida; a barra segue o custo por habitante
          const v = l.querySelector(".rank__valor"); if (v) v.textContent = ORDENS[ordemLista][2](c);
          caixa.append(l);
        });
        if (!itens.length) caixa.append(h("p", { class: "discreto pequeno" }, "Nenhuma cidade com esse nome."));
      };
      const baixar = () => {
        const itens = atualLista();
        const cab = ["posicao", "cidade", "uf", "habitantes", "custo_da_camara_por_mes_reais", "custo_por_habitante_por_mes_reais", "ano_dos_dados", "fonte"];
        baixarArquivo(`camaras-${uf.toLowerCase()}.csv`, csvTexto(cab, itens.map((c, i) => [i + 1, c.n, c.uf, c.pop, reais2(c.custo / 12), reais2(porHabMes(c)), c.ano,
          "Tesouro Nacional, Siconfi (função Legislativa)"])), "text/csv", "cidades");
      };
      pintar();
      return h("article", { class: "cartao" }, titulo,
        h("div", { class: "filtros" },
          h("div", { class: "campo" }, h("label", { for: "ordem-cidades" }, "Ordenar por"),
            h("select", { id: "ordem-cidades", onchange: (e) => { ordemLista = e.target.value; evento("ordenar_cidades", { ordem: ordemLista }); pintar(); } }, Object.entries(ORDENS).map(([v, [t]]) => h("option", { value: v, selected: v === ordemLista }, t)))),
          h("div", { class: "campo" }, h("label", { for: "filtro-cidades" }, "Filtrar pelo nome"),
            h("input", { type: "search", id: "filtro-cidades", value: filtroLista, placeholder: "Parte do nome", autocomplete: "off", oninput: (e) => { filtroLista = e.target.value; pintar(); } }))),
        caixa,
        h("p", { style: "margin:0" }, h("button", { type: "button", class: "botao botao--leve", onclick: baixar }, "Baixar esta lista (CSV)")));
    }
    const desenhar = () => {
      corpo.textContent = "";
      const todas = CID.m.filter(temCusto);
      const total = todas.reduce((a, c) => a + c.custo, 0), pop = todas.reduce((a, c) => a + c.pop, 0);
      const doEstado = todas.filter((c) => c.uf === uf).sort((a, b) => porHabMes(b) - porHabMes(a));
      const max = Math.max(...doEstado.map(porHabMes), 0.01);
      const linha = (c, pos) => h("a", { class: `rank${atual && c.cod === atual.cod ? " rank--eu" : ""}`, href: urlCidade(c), onclick: () => { S.origem = "ranking_cidades"; } },
        h("span", { class: "rank__pos" }, `${pos}º`),
        h("span", { class: "rank__nome" }, c.n, " ", h("small", null, `${num(c.pop, 0)} hab.`)),
        h("span", { class: "rank__valor" }, reaisC(porHabMes(c))),
        h("span", { class: "barra__trilho" }, h("span", { class: "barra__fill", style: `width:${Math.max(0.5, (porHabMes(c) / max) * 100)}%` })));
      // as 5 mais caras e as 5 mais baratas; o botão mostra todas as cidades do estado numa lista só
      const n = Math.min(5, Math.ceil(doEstado.length / 2));
      add(corpo,
        h("div", { class: "estatisticas" },
          estatistica("Todas as câmaras do Brasil", compacto(total / 12), `por mês, ${num(todas.length, 0)} cidades com dados`),
          estatistica("Por habitante", reaisC(total / pop / 12), "por mês, em média no Brasil"),
          estatistica("Vereadores", num(CID.m.reduce((a, c) => a + (c.nv || 0), 0), 0), "eleitos em 2024")),
        h("div", { class: "filtros" }, h("div", { class: "campo" }, h("label", { for: "uf-cidades" }, "Estado"), seletorUF("uf-cidades", uf, (v) => { uf = v || "SP"; completo = false; evento("ver_estado_cidades", { uf }); desenhar(); }, "Escolha o estado"))),
        doEstado.length && completo ? listaCompleta(doEstado, linha) : null,
        doEstado.length && !completo ? h("div", { class: "duas-colunas" },
          h("article", { class: "cartao" }, h("h3", null, `Mais caras por habitante em ${ESTADOS[uf]}`), h("div", { class: "rank-lista" }, doEstado.slice(0, n).map((c, i) => linha(c, i + 1)))),
          h("article", { class: "cartao" }, h("h3", null, "Mais baratas por habitante"), h("div", { class: "rank-lista" }, doEstado.slice(-n).reverse().map((c, i) => linha(c, doEstado.length - i))))) : null,
        doEstado.length > 2 * n && !completo ? h("div", null, h("button", { type: "button", class: "botao botao--leve", onclick: () => { completo = true; evento("abrir_lista", { lista: "cidades", uf }); desenhar(); } },
          `Ver as ${doEstado.length} cidades de ${ESTADOS[uf]}`)) : null,
        h("p", { class: "nota" }, "Custo da Câmara por habitante, por mês. Cidades pequenas costumam custar mais por habitante, porque toda câmara tem pelo menos 9 vereadores e uma estrutura mínima."),
        (() => {
          const comProblema = CID.m.filter((c) => c.uf === uf && problemaCidade(c)).sort((a, b) => a.n.localeCompare(b.n, "pt-BR"));
          const noBrasil = CID.m.filter((c) => problemaCidade(c)).length;
          if (!comProblema.length) return h("p", { class: "nota" }, `Todas as cidades de ${ESTADOS[uf]} informaram o gasto da Câmara. No Brasil, ${num(noBrasil, 0)} cidades têm dados faltando ou estranhos.`);
          return h("details", { class: "cartao problemas" },
            h("summary", null, h("strong", null, `${comProblema.length} ${comProblema.length === 1 ? "cidade" : "cidades"} de ${ESTADOS[uf]} com dados faltando ou estranhos`),
              h("span", { class: "pequeno discreto" }, ` · ${num(noBrasil, 0)} no Brasil. A sua está aqui? Veja como pedir a correção.`)),
            h("div", { class: "lista-estado__grupo" }, comProblema.map((c) => h("a", { class: "pessoa-chip", href: urlCidade(c), onclick: () => { S.origem = "lista_problemas"; } }, c.n, h("small", null, problemaCidade(c).curto)))));
        })());
    };
    // o número de câmaras vem do arquivo das cidades (o gerar.mjs põe o mesmo número no HTML pronto); até ele chegar, fica o do HTML
    const nCamaras = h("span", null, (((document.querySelector('meta[name="dado-n-cidades"]') || {}).content || "").trim() || "5.569"));
    carregarCidades().then(() => { if (CID.m && CID.m.length) nCamaras.textContent = num(CID.m.length, 0); desenhar(); }, () => { corpo.textContent = "Não foi possível carregar as câmaras."; });
    add(sec, h("p", { class: "rotulo" }, "Vereadores"),
      h("h2", null, atual ? "Outras câmaras" : "Quanto custa a Câmara da sua cidade"),
      h("p", { class: "discreto" }, "As ", nCamaras, ` câmaras municipais, com dados do Tesouro Nacional e do TSE. O salário de cada vereador ainda não tem fonte nacional: mostramos o custo da Câmara e o teto do salário${cidadesCamara().length ? `. Em ${listaE(cidadesCamara().map((c) => c.n))}, já dá para ver cada vereador` : ""}.`),
      h("div", { class: "busca-caixa", style: "max-width:520px" }, h("label", { class: "visualmente-oculto", for: "busca-cidade" }, "Procurar cidade"), input, sug),
      atual ? [destaqueCapitais(atual), corpo]
        : h("details", { class: "recolher", open: !!(window.matchMedia && matchMedia("(min-width: 761px)").matches) }, h("summary", null, "Ver as cidades do estado e as capitais"), destaqueCapitais(atual), corpo));
    return sec;
  }

  // ================================================================== seções gerais
  const pastaCurta = (g) => (/^Presidente/.test(g) ? "Presidente" : /^Vice/.test(g) ? "Vice-presidente"
    : /^Advogad/.test(g) ? "Advocacia-Geral da União" : g.replace(/^Ministr[oa](-chefe)?\s+(d[aoe]s?|de)\s+/, ""));
  // Uma grade só: os principais e, logo depois, os outros. Fechada, ela mostra a primeira linha dos outros apagada,
  // cortada por um degradê, para mostrar que há mais; tocar nela ou no botão abre a lista. Os de trás ficam inertes
  // (fora do Tab e dos leitores de tela) até a lista abrir. grade.abrir() abre (o guia e os números da abertura usam).
  function gradePrevia({ id, topo, resto, rotulo, lista, secao }) {
    const grade = h("div", { class: "pessoas-lista pessoas-lista--governo", id }, topo, resto);
    const botao = resto.length ? h("button", { type: "button", class: "pessoas-abrir", "aria-controls": id }) : null;
    // fechada, a altura vai até o fim da última linha dos principais, mais um pedaço dos outros (a parte apagada):
    // medida depois do desenho e de novo quando a largura muda (de 1 a 3 colunas). Antes da medida, vale a do estilo.
    let largura = 0;
    const ajustar = () => {
      if (!grade.classList.contains("pessoas-lista--fechada") || !grade.isConnected || !topo.length) return;
      const g = grade.getBoundingClientRect();
      if (!g.width) return;
      grade.style.maxHeight = `${Math.ceil(Math.max(...topo.map((a) => a.getBoundingClientRect().bottom)) - g.top + 46)}px`;
    };
    if (typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(() => { const w = grade.clientWidth; if (w && w !== largura) { largura = w; ajustar(); } });
      ro.observe(grade); observadores.push(ro);
    }
    const fechar = (sim) => {
      grade.classList.toggle("pessoas-lista--fechada", sim);
      if (sim) ajustar(); else grade.style.maxHeight = "";
      resto.forEach((a) => {
        a.inert = sim; a.classList.toggle("pessoa-linha--previa", sim);
        if (sim) { a.setAttribute("tabindex", "-1"); a.setAttribute("aria-hidden", "true"); } else { a.removeAttribute("tabindex"); a.removeAttribute("aria-hidden"); }
      });
      if (botao) { botao.setAttribute("aria-expanded", String(!sim)); botao.textContent = sim ? rotulo : "Mostrar menos"; }
    };
    grade.abrir = () => { if (grade.classList.contains("pessoas-lista--fechada")) { fechar(false); evento("abrir_lista", { lista }); } };
    // fechada, um toque no meio dos apagados também abre (os links inertes não recebem o toque)
    grade.addEventListener("click", (ev) => { if (grade.classList.contains("pessoas-lista--fechada") && !ev.target.closest("a:not([inert])")) grade.abrir(); });
    if (botao) botao.addEventListener("click", () => { if (grade.classList.contains("pessoas-lista--fechada")) grade.abrir(); else { fechar(true); irPara(secao); } });
    fechar(resto.length > 0);
    return [grade, botao];
  }
  // Entre a posse do Presidente (05/01/2027) e o mês de janeiro no Portal (uns 2 meses depois), os ministros novos ainda não aparecem. A mesma frase
  // está no gerar.mjs (/ministros)
  const avisoMinistros = () => (hojeBR() >= "2027-01-05" && (meta().ultimo_mes_executivo || 0) < 202701
    ? h("p", { class: "nota aviso-ministros" }, "Quem tomou posse em janeiro de 2027 aparece quando o Portal da Transparência publicar o mês (cerca de 2 meses depois).") : null);
  function secGoverno() {
    const ordem = { pr: 0, vp: 1, mi: 2 };
    const atuais = S.D.p.filter((p) => p.k === "e" && p.x).sort((a, b) => ordem[a.tp] - ordem[b.tp] || a.n.localeCompare(b.n, "pt-BR"));
    if (!atuais.length) return null;
    const ate = meta().ultimo_mes_executivo;
    const linha = (p) => pessoaLinha(p, pastaCurta(p.g), urlPessoa(p), () => { S.origem = "governo"; });
    const topo = atuais.filter((p) => p.tp !== "mi"), mins = atuais.filter((p) => p.tp === "mi");
    // o presidente e o vice e, apagados, os ministros
    const [grade, botao] = gradePrevia({ id: "lista-governo", topo: topo.map(linha), resto: mins.map(linha), rotulo: `Ver os ${mins.length} ministros`, lista: "ministros", secao: "governo" });
    return h("section", { class: "bloco", id: "governo" },
      h("p", { class: "rotulo" }, "Governo federal"),
      h("h2", null, "Presidente, vice e ministros"),
      h("p", { class: "discreto" }, `Toque num nome para ver quanto ganha e quanto custa por mês. Dados do Portal da Transparência até ${MESES[(ate % 100) - 1]}/${Math.floor(ate / 100)}.`),
      avisoMinistros(),
      h("div", { class: "cartao" }, grade, botao));
  }
  // ================================================================== governadores (dados/governadores.json)
  // O salário de governador e de vice é fixado por lei em cada estado; o arquivo traz, para cada um, o valor em vigor,
  // a história, quem ocupa o cargo e se a folha do Estado deu para conferir.
  const GOV = { e: [], porUF: {}, meta: null };
  // Posse dos governadores e vices eleitos em 2026 (06/01/2027, EC 111/2021): a mesma regra do aplicarPosse do gerar.mjs, com a data do navegador
  // (dia em Brasília). Até a posse, o estado mostra os de hoje e uma linha sobre o eleito (e.el); desde a posse, os do bloco "el". Sem "el", nada muda.
  // o aviso de quem recebe pelo tribunal só vale para o governador do dia enquanto o exercício dura (e.ot.ate vazio)
  const otVigente = (e) => (e.ot && !e.ot.ate ? e.ot : null);
  const hojeBR = () => new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()); // o dia em Brasília, qualquer que seja o fuso do visitante
  function aplicarPosse(es, hoje) {
    for (const e of es) {
      const el = e.el;
      if (!el || hoje < el.de) continue;
      Object.assign(e, { gov: el.gov, vice: el.vice, v: el.v, vv: el.vv, vs: el.vs, oc: el.oc });
      if (el.notas) e.notas = el.notas;
      if (el.recebe) e.recebe = el.recebe; else delete e.recebe;
      if (e.ot && !e.ot.ate && e.ot.id !== (el.gov || {}).id) e.ot = { ...e.ot, ate: el.de };
      e.posse = el.de;
      delete e.el;
    }
  }
  // a linha do alto da página do governador, de 06 a 31/01/2027 (a mesma do gerar.mjs, linhaPosseHTML, aqui pelo dia do navegador)
  const linhaPosse = (e) => { const de = String((e.gov || {}).de || ""); // o dia da posse do estado: 06/01, ou o dia novo de quem atrasou
    return de >= "2027-01-06" && !e.gov.ex && /^(Ree|E)leit[oa] em 2026/.test(String(e.gov.obs || "")) && hojeBR() >= de && hojeBR() <= "2027-01-31"
      ? h("p", { class: "nota", id: "atualizado-posse" }, `Atualizado em ${de.split("-").reverse().join("/")}: posse do mandato 2027–2030.`) : null; };
  // O "desde" de um valor é o da primeira linha seguida do cargo (e.h) com o mesmo valor: a lei ou tabela que só repete o valor não é o começo dele.
  // Devolve null quando essa primeira linha tem a marca de começo não confirmado (h[6] = 1). A mesma regra no gerar.mjs.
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
  // quem tem duas linhas seguidas no mesmo cargo (o reeleito) aparece com uma só
  const juntarOc = (oc) => oc.reduce((r, q) => { const j = q.id ? r.findIndex((u) => u.id === q.id && u.c === q.c && u.ate === q.de) : -1; if (j >= 0) r[j] = { ...q, de: r[j].de, obs: [...new Set([r[j].obs, q.obs].filter(Boolean))].join("; ") || undefined }; else r.push(q); return r; }, []);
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
  // a linha sobre o eleito, até a posse (a mesma de textoEleito, no gerar.mjs)
  function textoEleito(e, curto) {
    const el = e.el;
    if (!el || !el.gov) return "";
    const quem = (q) => `${q.n}${q.pt ? ` (${q.pt})` : ""}`, palavra = String(el.gov.obs || "").split(" ")[0] || (el.gov.fem ? "Eleita" : "Eleito");
    return `${palavra} para 2027–2030: ${quem(el.gov)}, com posse em ${fmtData(el.de)}.${curto ? "" : el.vice ? ` Vice: ${quem(el.vice)}.` : ""}`;
  }
  // governadores e vices como pessoas (dados/indice/governadores-pessoas.json, feito pelo publicacao/gerar.mjs): meta
  // com o primeiro e o último mês e os nomes das partes da folha
  const GOVP = { meta: null };
  const ART_UF = { AC: "o", AP: "o", AM: "o", BA: "a", CE: "o", DF: "o", ES: "o", MA: "o", PA: "o", PB: "a", PR: "o", PI: "o", RJ: "o", RN: "o", RS: "o", TO: "o" }; // "de Mato Grosso", como no nome oficial
  const aUF = (uf) => (ART_UF[uf] ? `${ART_UF[uf]} ${ESTADOS[uf]}` : ESTADOS[uf]);
  const deUF = (uf) => (ART_UF[uf] ? `d${ART_UF[uf]} ${ESTADOS[uf]}` : `de ${ESTADOS[uf]}`);
  const CONF = {
    lei: ["Lei", "O valor está no texto da lei (ou do decreto legislativo) que fixa o subsídio."],
    folha: ["Conferido na folha", "O valor foi conferido na folha de pagamento do Estado, com o nome de quem recebe."],
    tabela: ["Tabela oficial", "O valor está na tabela oficial de remuneração dos cargos do Estado; não achamos o texto da lei."],
    calculado: ["Cálculo nosso", "Calculamos a partir da lei (um reajuste em porcentagem, ou uma porcentagem do subsídio do governador); ainda não conferimos na folha."],
    imprensa: ["Só pela imprensa", "Não achamos a lei nem conseguimos abrir a folha: é o valor informado pela imprensa. Pode estar desatualizado."],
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
  const dataBR = (d) => String(d || "").split("-").reverse().join("/"); // "2026-10-01" → "01/10/2026"
  const fmtData = (s) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : "");
  const mesTxt = (s) => (s ? fmtMes(Number(s.slice(0, 4)) * 100 + Number(s.slice(5, 7))) : "");
  const govFem = (e) => !!e.gov.fem;
  // o mesmo título que o gerar.mjs põe no HTML de cada pessoa (o app não troca o título quando a página já veio pronta)
  // Título de cada pessoa: o nome, o cargo e o lugar. A mesma regra do gerar.mjs (tituloPessoa); o teste confere que os dois dão o mesmo título.
  // A trilha "Início › Deputados federais › SP" (a mesma regra do gerar.mjs, trilhaItens). Só os cargos que têm página própria de lista.
  function trilhaItens(p) {
    const c = p.cid ? (camaraDe(p.cid) || prefeituraDe(p.cid)) : null, caminhoCid = c ? urlCidade({ n: c.n, uf: c.uf || p.uf }) : null;
    let t = [];
    if (p.k === "d") t = [["Deputados federais", "/deputados-federais"], [p.uf, null]];
    if (p.k === "s") t = [["Senadores", "/senadores"], [p.uf, null]];
    if (p.k === "e") t = [["Ministros", "/ministros"]];
    if (p.k === "g") t = [["Governadores", "/governadores"], [ESTADOS[p.uf] || p.uf, urlGov(p.uf)]];
    if (p.k === "a" && assembleiaUF(p.uf) && assembleiaUF(p.uf).cod) t = [[`${maiuscula(depUF(p.uf))} ${deUF(p.uf)}`, `/deputados-estaduais/${p.uf.toLowerCase()}`]];
    if (p.k === "v" && c && caminhoCid) t = [[`Vereadores ${deCid(p.cid)}`, caminhoCid]];
    if (p.k === "p" && c && caminhoCid) t = [[`Prefeitura ${deCid(p.cid)}`, caminhoCid]];
    if (p.k === "t") t = [["Judiciário", "/judiciario"], [orgaoJ(p).sigla || p.org, null]];
    return t.length ? [...t, [p.n, null]] : []; // o último item é a própria pessoa (a página atual); o meio sem link é só texto
  }
  const trilhaHTML = (itens) => (itens.length ? h("nav", { class: "trilha", "aria-label": "Você está em" }, h("ol", null,
    h("li", null, h("a", { href: "/" }, "Início")),
    itens.map(([n, u], i) => h("li", u ? null : { "aria-current": i === itens.length - 1 ? "page" : null }, u ? h("a", { href: u }, n) : n)))) : null);
  const TITULO_INICIAL = "Quanto ganha cada deputado, senador e governador | Contas do Poder";
  const minuscula = (g) => (g || "").charAt(0).toLowerCase() + (g || "").slice(1).replace(/(?<!Distrito )\b(Municipal|Geral|Chefe|Especial|Estadual|Federal|Distrital)\b/g, (m) => m.toLowerCase());
  // o cargo já traz o lugar ("Governador de Mato Grosso", "Prefeito do Recife"): não repete (a mesma regra do gerar.mjs)
  const comLugar = (g, lugarTxt, nome) => (nome && g.includes(nome) ? g : `${g} ${lugarTxt}`.trim());
  // Assembleia cuja verba não foi lida (nenhum deputado com gasto na fonte): a mesma regra do gerar.mjs (ASSEMBLEIA_SEM_VERBA)
  const assembleiaSemVerba = (uf) => { const ps = S.D.p.filter((q) => q.k === "a" && q.uf === uf); return ps.length > 0 && !ps.some((q) => Object.values(q.per || {}).some((r) => r && r.c > 0)); };
  // o período de quem já deixou o cargo ("de 2023 a 2027"), para o título e a descrição não dizerem no presente que a pessoa governa
  const periodoG = (p) => { const a = String(p.cg[0][1]).slice(0, 4), b = String((p.cg[p.cg.length - 1][2] || "")).slice(0, 4); return !b ? `desde ${a}` : a === b ? `em ${a}` : `de ${a} a ${b}`; };
  // quem só esteve "em exercício" e não tem nenhum mês na folha: sem contracheque e sem "quanto recebe(u)" (a mesma regra no gerar.mjs)
  function exercicioSemFolha(p) {
    if (p.k !== "g" || !p.cg.every((c) => c[0] === "exercicio") || Object.keys(p.per || {}).length) return false;
    const e = GOV.porUF[p.uf] || {};
    return !(e.ot && e.oc[e.ot.i] && e.oc[e.ot.i].id === p.id);
  }
  function tituloPessoa(p) {
    const g = minuscula(p.g), de = p.cid ? deCid(p.cid) : "", nomeCid = p.cid ? (camaraDe(p.cid) || prefeituraDe(p.cid) || {}).n : "";
    let quem, fim = "quanto ganha e quanto custa";
    if (p.k === "d" || p.k === "s") { quem = `${g}, ${p.uf}`; fim = "salário e gastos do mandato"; }
    else if (p.k === "a") { quem = `${g}, ${p.uf}`; fim = assembleiaSemVerba(p.uf) ? "quanto recebe" : "salário e gastos do mandato"; }
    else if (p.k === "v") { quem = comLugar(g, de, nomeCid); fim = verbaNaoLida(p) ? "quanto recebe" : "salário e verba do gabinete"; }
    else if (p.k === "p") { quem = /^(vice-)?prefeit/i.test(p.g) ? comLugar(g, de, nomeCid) : `${minuscula(p.g.split(",")[0])}, Prefeitura ${de}`.replace(/, Prefeitura $/, ""); fim = "quanto recebe"; }
    else if (p.k === "g") { quem = comLugar(g, deUF(p.uf), ESTADOS[p.uf]); fim = "quanto recebe"; if (!p.x) { quem += `, ${periodoG(p)}`; fim = "quanto recebeu"; } } // quem saiu: o período, não o presente
    else if (p.k === "t") { quem = g; fim = "quanto recebe"; }
    else quem = g;
    if (exercicioSemFolha(p)) return `${p.n}, ${g}${p.x ? "" : `, ${periodoG(p)}`} | Contas do Poder`; // o título não promete valor
    return `${p.n} (${quem}): ${fim} | Contas do Poder`;
  }
  const tituloGov = (e) => (e.gov.ex ? (govFem(e) ? "Governadora em exercício" : "Governador em exercício") : govFem(e) ? "Governadora" : "Governador");
  const seloConf = (c, explica = CONF[c][1]) => h("span", { class: `etiqueta conf conf--${c}`, title: explica }, CONF[c][0]);
  // Valor com a origem "imprensa" (confianca nos dados): quem informa é uma notícia, e a norma que ela cita não foi localizada. A fonte
  // diz isso com o nome do veículo (pelo endereço do link; o que não está em VEICULOS aparece pelo endereço) e a norma como a notícia a cita
  // ("Lei nº 2.799, de 30/12/2022" vira "Lei nº 2.799/2022"). Se o link é de um órgão público (.gov.br, .leg.br, .jus.br...), não é notícia:
  // devolve null e a página mostra o texto da fonte como está.
  const VEICULOS = { "diariodoamapa.com.br": "Diário do Amapá" };
  const fonteImprensa = (tipo, texto, url) => {
    if (tipo !== "imprensa") return null;
    let host = "";
    try { host = new URL(url).hostname.replace(/^www\./, ""); } catch (e) { /* sem link válido */ }
    if (!host || /\.(gov|leg|jus|mp|def|mil)\.br$/.test(host)) return null;
    const t = String(texto || "").trim().replace(/[.;]+$/, "");
    const m = /^(.*?\bn[ºo°]\s*[\d.]+)\s*(?:\/\s*(\d{4})|,\s*de\s+\d{1,2}\/\d{1,2}\/(\d{4}))/i.exec(t);
    const norma = /\b(lei|decreto|resolução|emenda)\b/i.test(t) ? (m ? `${m[1]}/${m[2] || m[3]}` : t) : "";
    return { texto: `notícia (${VEICULOS[host] || host}); ${norma ? `a norma, ${norma}, não foi localizada` : "a norma não foi localizada"}`, url };
  };
  const partidoTxt = (o) => (o.pt ? ` (${o.pt})` : "");
  const rankingGov = (campo) => GOV.e.filter((e) => e[campo]).slice().sort((a, b) => b[campo][0] - a[campo][0] || a.uf.localeCompare(b.uf));
  const posGov = (e, campo = "v") => { const r = rankingGov(campo); return { pos: r.filter((x) => x[campo][0] > e[campo][0]).length + 1, n: r.length }; };
  const tituloCase = (t) => (t || "").toLowerCase().replace(/(^|\s)(\S)/g, (m, a, b) => a + b.toUpperCase()).replace(/\s(De|Da|Do|Das|Dos|E)\s/g, (m) => m.toLowerCase());
  function textoGov(e) {
    const p = posGov(e), link = endereco() ? `${origem()}${urlGov(e.uf)}` : "";
    return [
      `*${tituloGov(e)} ${deUF(e.uf)}: ${e.gov.n}*`,
      `Salário (subsídio) do cargo: *${reaisC(e.v[0])} por mês*, bruto${podeComparar({ e }) ? frasePop(e.v[0] / smDeHoje(), ", mais que ") : ""}. É o ${p.pos}º maior entre os 27 estados.`,
      e.recebe ? e.recebe.texto + (e.recebe.bruto ? ` (${reaisC(e.recebe.bruto)} brutos em ${mesTxt(e.recebe.mes)}).` : ".") : null,
      "",
      `Fonte: ${e.v[3].split(";")[0]}.`,
      `Veja o do seu estado: ${link || "Contas do Poder"}`,
    ].filter((x) => x !== null).join("\n");
  }
  // lista dos 27, do maior salário para o menor (na página inicial e embaixo da página de um estado)
  function secGovernadores(atual) {
    if (!GOV.e.length) return null;
    let campo = "v", todos = !!atual; // na página inicial, os 5 maiores e o botão para ver os 27
    const corpo = h("div", { style: "display:grid;gap:12px" });
    const desenhar = () => {
      corpo.textContent = "";
      const r = rankingGov(campo), max = r[0][campo][0];
      const vistos = todos ? r : r.slice(0, 5);
      const valores = r.map((e) => e[campo][0]), med = mediana(valores);
      const linha = (e, i) => h("a", { class: `rank${atual && e.uf === atual.uf ? " rank--eu" : ""}`, href: urlGov(e.uf), onclick: () => { S.origem = "ranking_governadores"; } },
        h("span", { class: "rank__pos" }, `${i + 1}º`),
        h("span", { class: "rank__nome" }, ESTADOS[e.uf], " ", h("small", null, campo === "v" ? `${e.gov.n}${partidoTxt(e.gov)}${e.gov.ex ? ", em exercício" : ""}${e.el ? ` · ${textoEleito(e, true)}` : ""}` : e.vice ? `${e.vice.n}${partidoTxt(e.vice)}` : "cargo vago hoje"), " ", seloConf(e[campo][2]),
          e.recebe && campo === "v" ? h("small", { class: "rank__obs" }, ` · ${e.recebe.curto}${e.recebe.bruto ? ` (${reais(e.recebe.bruto)})` : ""}`) : null,
          e.m ? h("small", { class: "rank__mes" }, " · mês a mês") : null),
        h("span", { class: "rank__valor" }, reaisC(e[campo][0])),
        h("span", { class: "barra__trilho" }, h("span", { class: "barra__fill barra__fill--ganha", style: `width:${Math.max(0.5, (e[campo][0] / max) * 100)}%` })));
      add(corpo,
        h("div", { class: "estatisticas" },
          estatistica("Maior", reais(r[0][campo][0]), `${ESTADOS[r[0].uf]}`),
          estatistica("Mediana dos estados", reais(med), `metade ganha mais, metade menos`),
          estatistica("Menor", reais(r[r.length - 1][campo][0]), `${ESTADOS[r[r.length - 1].uf]}`),
          estatistica("Presidente da República", "R$ 46.366", "por mês, o teto do funcionalismo")),
        pilulas([["v", "Governador"], ["vv", "Vice-governador"]], campo, (v) => { campo = v; evento("ver_governadores", { cargo: v }); desenhar(); }, "Cargo"),
        h("article", { class: "cartao" }, h("div", { class: "rank-lista" }, vistos.map(linha)),
          todos ? null : h("div", null, h("button", { type: "button", class: "botao botao--leve", onclick: () => { todos = true; evento("abrir_lista", { lista: campo === "v" ? "governadores" : "vice_governadores" }); desenhar(); } },
            `Ver os ${r.length} ${campo === "v" ? "governadores" : "vice-governadores"}`))),
        h("details", { class: "nota-dobra" }, h("summary", null, "De onde vem cada valor e o que ele mostra"),
          h("p", { class: "nota" }, "Salário bruto do cargo por mês (o subsídio em vigor hoje), antes do imposto e da previdência. É o valor fixado para o cargo, não necessariamente o que a pessoa recebe: quem é servidor de carreira pode optar pelo salário do cargo de origem (como a governadora de Pernambuco, procuradora do Estado), e o governador em exercício do Rio, desembargador, provavelmente continua recebendo pelo Tribunal de Justiça."),
          h("ul", { class: "lista nota" }, Object.keys(CONF).map((c) => h("li", null, seloConf(c), " ", CONF[c][1])))),
        campo === "vv" ? h("p", { class: "nota" }, `Estados sem vice hoje (o vice virou governador ou o cargo ficou vago) aparecem com o valor do cargo, se a lei o fixa. Em ${listaE(GOV.e.filter((e) => !e.vv).map((e) => ESTADOS[e.uf]))}, não achamos o valor do vice.`) : null);
    };
    desenhar();
    return h("section", { class: "bloco", id: "governadores" },
      h("p", { class: "rotulo" }, "Governadores"),
      h("h2", null, atual ? "Os 27 governadores" : "Quanto ganha cada governador"),
      h("p", { class: "discreto" }, "O salário (subsídio) do governador e do vice é fixado por lei em cada estado, e não há uma fonte nacional com todos. Juntamos, estado por estado, a lei, a tabela oficial ou a folha de pagamento e mostramos de onde veio cada valor. Toque num estado para ver quem governa, a lei e a história do valor."),
      GOV.e.some((e) => e.m) ? h("p", { class: "discreto" }, `Em ${GOV.e.filter((e) => e.m).length} estados, a folha de pagamento abre para o nosso robô, e a página do estado mostra também o que o governador e o vice receberam em cada mês (marcados com "mês a mês").`) : null,
      estadosAssembleia().length ? h("p", { class: "discreto" }, `Em ${estadosAssembleia().length === 1 ? ESTADOS[estadosAssembleia()[0].uf] : `${estadosAssembleia().length} estados`}, a página do estado mostra também cada deputado estadual da Assembleia Legislativa: o salário e a verba do gabinete mês a mês.`) : null,
      h("a", { class: "chamada-indice", href: "/indice", onclick: () => { S.origem = atual ? "governador" : "inicio"; } },
        h("span", { class: "rotulo" }, "Índice de Transparência"),
        h("strong", null, "Dá para saber, pela fonte oficial de cada estado, quanto ganham e quanto custam os seus políticos?"),
        h("span", null, "Não existe uma base nacional: cada órgão publica no próprio portal, do seu jeito. A nota de cada fonte, critério por critério, com a prova →")),
      corpo);
  }
  // mês a mês pela folha do Estado: e.m = [[aaaamm, tp, índice em e.oc, recebido, salário, 13º, férias, auxílios, outros, abate-teto, marca]]
  const PARTES_GOV = [[4, "Salário"], [5, "13º"], [6, "Férias"], [7, "Auxílios"], [8, "Outros"]];
  // Governador em exercício que não recebe o subsídio do cargo, e sim de outro órgão (Rio de Janeiro: o presidente do Tribunal de
  // Justiça, desembargador, desde 23/03/2026). Vem em governadores.json, no estado, como `ot` (a folha do tribunal, copiada pelo DadosJusBr,
  // CC BY 4.0). Nunca é "salário de governador": é o que ele recebe pelo tribunal, só nos meses em que governa, bruto, com a fonte de cada
  // mês e as diárias à parte. O valor da lei (e.v) continua sendo o do cargo, que ele não recebe: fica na comparação entre os estados.
  const otDe = (p) => { const e = p && p.k === "g" ? GOV.porUF[p.uf] : null; return e && e.ot && e.oc[e.ot.i] && e.oc[e.ot.i].id === p.id ? e.ot : null; };
  function blocoTJ(e, dentro) {
    const ot = e.ot, o = e.oc[ot.i], ult = ot.m[ot.m.length - 1];
    if (!ult) return null;
    // um cartão por mês (e não uma tabela de 8 colunas, que não cabe na coluna do contracheque nem no celular): o recebido em
    // destaque, as partes que tiveram valor no mês e, à parte, as diárias; a fonte de cada mês embaixo
    const partes = [["Subsídio", 2], ["Vantagens", 3], ["13º", 4], ["Férias", 5], ["Indenizações", 6]];
    const tabela = h("ul", { class: "tj-meses", "aria-label": `O que ${o.n} recebeu pelo ${ot.orgao}, mês a mês` }, ot.m.map((x) => h("li", { class: "tj-mes" },
      h("p", { class: "tj-mes__mes" }, h("strong", null, fmtMes(x[0])), x[8] ? h("small", null, " só parte do mês no governo") : null),
      h("p", { class: "tj-mes__recebido" }, h("span", { class: "rotulo" }, "Recebido (bruto)"), h("strong", null, reaisC(x[1]))),
      h("dl", { class: "tj-mes__partes" }, partes.filter(([, i]) => x[i]).map(([t, i]) => h("div", null, h("dt", null, t), h("dd", null, reaisC(x[i]))))),
      x[7] ? h("p", { class: "tj-mes__diarias" }, h("span", null, "Diárias, à parte"), h("span", { class: "num" }, reaisC(x[7]))) : null,
      x[9] ? h("p", { class: "tj-mes__fonte" }, h("a", { href: x[9], target: "_blank", rel: "noopener" }, "Dados do mês (zip)\u00a0↗")) : null)));
    return h("div", { class: `bloco-tj${dentro ? " bloco-tj--dentro" : ""}`, id: "recebe-tribunal" },
      h("h2", { class: "h3" }, `${ot.ate ? "Recebia" : "Recebe"} pelo ${ot.orgao.replace(/ do Estado d[eo] .*$/, "")}, onde ${ot.ate ? "era" : "é"} ${ot.como}`),
      h("p", { style: "margin:0" }, `${o.n} ${ot.ate ? "governou" : "governa"} ${aUF(e.uf)} em exercício ${ot.ate ? `de ${fmtData(o.de)} a ${fmtData(ot.ate)}` : `desde ${fmtData(o.de)}`}. ${ot.ate ? "Não recebia o subsídio de governador: recebia" : "Não recebe o subsídio de governador: continua recebendo"} pelo ${ot.orgao}, onde ${ot.ate ? "era" : "é"} ${ot.como}. `,
        `Em ${fmtMes(ult[0])}, ${reaisC(ult[1])} brutos (antes dos descontos), dos quais ${reaisC(ult[2])} de subsídio de ${ot.como}.`),
      tabela,
      h("p", { class: "nota", style: "margin:0" }, "Valores brutos da folha do tribunal, antes dos descontos. Recebido = subsídio + vantagens (pessoais, eventuais e abono de permanência) + 13º + férias + indenizações; as diárias ficam à parte e não entram no recebido. As parcelas sem valor no mês não aparecem. São só os meses em que governou ou governa.",
        ot.falta && ot.falta.length ? ` Sem a folha do tribunal na cópia do DadosJusBr: ${mesesTxt(ot.falta)}.` : ""),
      h("p", { class: "nota", style: "margin:0" }, `Fonte: ${ot.credito}. `, h("a", { href: ot.u, target: "_blank", rel: "noopener" }, "DadosJusBr\u00a0↗")));
  }
  // meses sem dado da folha do estado (mf.sd = [[aaaamm, motivo]]): o lugar do mês fica vazio, sem valor e sem entrar em média ou total
  const semDados = (e) => ((e && e.mf && e.mf.sd) || []).slice().sort((a, b) => a[0] - b[0]);
  // esteve no cargo em algum dia do mês? A mesma regra do robô: o dia do "ate" não conta (quem sai no dia 1º não teve dia no mês)
  const cobreMes = (de, ate, am) => { const mes = `${Math.floor(am / 100)}-${String(am % 100).padStart(2, "0")}`; return de.slice(0, 7) <= mes && (!ate || ate > `${mes}-01`); };
  // os que ficam dentro da série (do primeiro ao último mês dela) e em que alguém ocupava o cargo da aba (vago não é "sem dado")
  const semDadosEntre = (e, meses, tp) => semDados(e).filter(([am]) => am > Math.min(...meses) && am < Math.max(...meses)
    && (e.oc || []).some((o) => (o.c === "vice") === (tp === "vice") && cobreMes(o.de, o.ate, am)));
  const fraseSemDado = ([am, motivo]) => `${fmtMes(am)}: sem dado. ${motivo}`;
  function blocoMensalGov(e) {
    if (!e.m || !e.m.length) return null;
    const temVice = e.m.some((x) => x[1] === "vice");
    let tp = "gov";
    const corpo = h("div", { style: "display:grid;gap:12px;grid-template-columns:minmax(0,1fr)" });
    const nomeOc = (i) => (i == null || !e.oc[i] ? "—" : e.oc[i].n);
    const desenhar = () => {
      corpo.textContent = "";
      const ls = e.m.filter((x) => x[1] === tp);
      if (!ls.length) return;
      const meses = [...new Set(ls.map((x) => x[0]))].sort((a, b) => a - b);
      // uma coluna por mês (no mês da troca, duas pessoas: somadas na coluna, separadas na dica e na tabela)
      const pontos = meses.map((am) => {
        const xs = ls.filter((x) => x[0] === am);
        const sal = xs.reduce((a, x) => a + (x[4] != null ? Math.min(x[4], x[3]) : x[3]), 0);
        const tot = xs.reduce((a, x) => a + x[3], 0);
        return { aaaamm: am, s: sal, x: Math.max(0, tot - sal), xs, i: xs[xs.length - 1][2] };
      });
      const buracos = semDadosEntre(e, meses, tp);
      // no gráfico, o mês sem dado ocupa o lugar dele, vazio; as contas (médias, totais) só veem os meses com dado
      const colunasG = [...pontos, ...buracos.map(([am, motivo]) => ({ aaaamm: am, s: 0, x: 0, xs: [], vazio: motivo }))].sort((a, b) => a.aaaamm - b.aaaamm);
      const pessoas = [...new Set(pontos.map((p) => p.i))];
      const cor = (i) => (pessoas.indexOf(i) % 2 ? "d" : "e");
      const normais = pontos.filter((p) => !p.xs.some((x) => x[10].includes("s") || x[10].includes("e")));
      const ult12 = normais.slice(-12);
      const ano = String(Math.floor(meses[meses.length - 1] / 100) - 1);
      const doAno = pontos.filter((p) => String(Math.floor(p.aaaamm / 100)) === ano);
      const totAno = doAno.reduce((a, p) => a + p.s + p.x, 0), extraAno = doAno.reduce((a, p) => a + p.x, 0);
      const ultimo = pontos[pontos.length - 1];
      // um cartão com o que foi pago a outra pessoa leva o nome dela (a página traz no alto quem está no cargo hoje); com mais de uma, "do cargo"
      const atual = ((tp === "vice" ? e.vice : e.gov) || {}).id; // pelo id, não pelo nome: a grafia da folha e a do alto podem diferir, e há homônimos
      const deQuem = (pts) => {
        const q = new Map(pts.flatMap((p) => p.xs.map((x) => { const o = e.oc[x[2]] || {}; return [o.id || nomeOc(x[2]), nomeOc(x[2])]; })));
        return q.size > 1 ? { cargo: true } : { nome: q.has(atual) ? null : [...q.values()][0] };
      };
      const qMedia = deQuem(ult12), qAno = deQuem(doAno);
      const caixa = h("div", { class: "grafico" });
      const colunas = [4, 5, 6, 7, 8, 9].filter((k) => ls.some((x) => x[k]));
      const dinheiro = (v) => (v == null ? "—" : v === 0 ? h("span", { class: "zero" }, reaisC(0)) : reaisC(v));
      add(corpo,
        temVice ? pilulas([["gov", "Governador"], ["vice", "Vice-governador"]], tp, (v) => { tp = v; evento("ver_governador_mes", { uf: e.uf, cargo: v }); desenhar(); }, "Cargo") : null,
        h("div", { class: "estatisticas" },
          estatistica(`Recebeu em ${fmtMes(ultimo.aaaamm)}`, reaisC(ultimo.s + ultimo.x), ultimo.xs.map((x) => nomeOc(x[2])).join(" e ")),
          ult12.length >= 3 ? estatistica(qMedia.cargo ? "Média por mês do cargo" : "Média por mês", reais(ult12.reduce((a, p) => a + p.s + p.x, 0) / ult12.length), `${qMedia.nome ? `pagamentos a ${qMedia.nome}, ` : ""}nos últimos ${ult12.length} meses na folha${normais.length < pontos.length ? ", sem os acertos de saída" : ""}`) : null,
          doAno.length === 12 ? estatistica(qAno.cargo ? `Do cargo em ${ano}` : `Recebeu em ${ano}`, compacto(totAno), (qAno.nome ? `${qAno.nome} · ` : "") + (extraAno > 1 ? `${reais(extraAno)} além do salário (13º, férias e outros)` : "só o salário")) : null),
        h("div", { class: "legenda" },
          h("span", null, h("span", { class: "chave chave--ganha" }), "Salário (subsídio)"), h("span", null, h("span", { class: "chave chave--extra" }), "13º, férias, auxílios e outros"),
          pessoas.length > 1 ? pessoas.map((i) => h("span", null, h("span", { class: `chave chave--faixa faixa-cargo--${cor(i)}` }), nomeOc(i))) : null),
        caixa,
        h("details", { class: "tabela" }, h("summary", null, "Ver os valores em tabela"),
          rolagem("Quanto recebeu, mês a mês", h("table", { class: "tabela-gov" },
            h("thead", null, h("tr", null, ["Mês", "Quem", "Recebeu", ...colunas.map((k) => (k === 9 ? "Abate-teto" : PARTES_GOV.find(([c]) => c === k)[1]))].map((c, i) => h("th", { class: i > 1 ? "num" : null }, c)))),
            h("tbody", null, [...ls, ...buracos.map(([am]) => [am])].sort((a, b) => a[0] - b[0]).reverse().map((x) => (x.length === 1 ? h("tr", null, h("td", null, fmtMes(x[0])), h("td", { colspan: 2 + colunas.length }, "sem dado")) : h("tr", null, h("td", null, fmtMes(x[0])),
              h("td", null, nomeOc(x[2]), x[10].includes("s") ? h("small", { class: "tabela-gov__obs" }, "acertos da saída") : null,
                x[10].includes("e") ? h("small", { class: "tabela-gov__obs" }, "mês da posse, só com os dias no cargo") : null,
                x[10].includes("a") ? h("small", { class: "tabela-gov__obs" }, "13º já sem o adiantamento pago antes") : null),
              h("td", { class: "num" }, h("strong", null, reaisC(x[3]))), ...colunas.map((k) => h("td", { class: "num" }, k === 9 ? (x[9] ? `− ${reaisC(x[9])}` : "—") : dinheiro(x[k])))))))))),
        h("ul", { class: "lista nota" },
          h("li", null, "Recebeu = o bruto do mês na folha do Estado, já sem o abate-teto, antes do imposto de renda e da previdência. Descontos pessoais não entram."),
          h("li", null, e.mf.nota),
          buracos.map((b) => h("li", null, fraseSemDado(b))),
          ls.some((x) => x[10].includes("s")) ? h("li", null, "Quem deixa o cargo recebe os acertos (férias não tiradas, às vezes de vários anos, e o 13º proporcional) no mês da saída ou nos meses logo antes dela. Esses meses ficam fora da média.") : null,
          ls.some((x) => x[10].includes("e")) ? h("li", null, "No mês da posse, a folha traz só os dias em que a pessoa já estava no cargo. Esse mês fica fora da média.") : null,
          ls.some((x) => x[10].includes("a")) ? h("li", null, "Parte do 13º é paga adiantada no meio do ano, e a folha de dezembro traz o 13º inteiro e desconta o adiantamento. Aqui, dezembro já aparece sem o adiantamento, para o 13º não contar duas vezes.") : null,
          h("li", null, "Fonte: ", h("a", { href: e.mf.u, target: "_blank", rel: "noopener" }, `folha de pagamento ${deUF(e.uf)}`), `, mês a mês desde ${fmtMes(e.m[0][0])}. O robô confere a cada rodada de atualização.`)));
      graficoColunas(caixa, colunasG, [{ k: "s", cls: "seg-ganha" }, { k: "x", cls: "seg-extra" }],
        (p) => (p.vazio ? h("div", null, "Sem dado") : [...p.xs.map((x) => h("div", null, h("strong", null, nomeOc(x[2])), `: ${reaisC(x[3])}`, x[10].includes("s") ? " (saída, com os acertos)" : x[10].includes("e") ? " (mês da posse, só os dias no cargo)" : "")),
          ...PARTES_GOV.filter(([k]) => p.xs.some((x) => x[k])).map(([k, n]) => h("div", { class: "pequeno" }, `${n}: ${reaisC(p.xs.reduce((a, x) => a + (x[k] || 0), 0))}`)),
          p.xs.some((x) => x[9]) ? h("div", { class: "pequeno" }, `Abate-teto: − ${reaisC(p.xs.reduce((a, x) => a + (x[9] || 0), 0))}`) : null]),
        pessoas.length > 1 ? (p) => (p.vazio ? null : cor(p.i)) : null);
    };
    desenhar();
    return [h("h2", { class: "h3" }, "Quanto recebeu, mês a mês"),
      h("p", { class: "discreto pequeno", style: "margin:0" }, `Pela folha de pagamento ${deUF(e.uf)}, com o nome de cada servidor: o que ${govFem(e) ? "a governadora" : "o governador"} e o vice receberam de fato em cada mês, com 13º, férias e acertos.`),
      corpo];
  }
  // página de um estado: /governador/sp
  // Os salários dos cargos do estado, do maior para o menor: o salário (subsídio) bruto do cargo, por mês, como a lei ou a folha
  // fixam; cada linha com a sua fonte. Não inclui o que cada um gasta com o mandato nem a equipe, e não diz se um valor é muito ou pouco.
  // quem está no cargo sem que se saiba se recebe o subsídio dele (e.recebe.incerto; as mesmas frases no gerar.mjs): nada diz nem sugere que recebe
  function incerto(e) { return !!(e && e.recebe && e.recebe.incerto); }
  function fraseIncerto(e) { return `Não sabemos se ${e.recebe.ocupante} recebe esse valor ou o de deputado estadual: ele assumiu sem a titularidade do cargo.`; }
  function mesLongo(d) { return `${MESES_LONGOS[Number(d.slice(5, 7)) - 1]} de ${d.slice(0, 4)}`; }
  function blocoCargosEstado(e) {
    const uf = e.uf, a = assembleiaUF(uf);
    const link = (url, texto) => (url ? h("a", { href: url, target: "_blank", rel: "noopener" }, `${texto}\u00a0↗`) : "a fonte está na tabela abaixo");
    const linhas = [];
    if (e.v) linhas.push({ cargo: tituloGov(e), obs: incerto(e) ? `não sabemos se ${govFem(e) ? "ela" : "ele"} recebe esse valor` : null, v: e.v[0], de: desdeValor(e, "gov", e.v), imprensa: e.v[2] === "imprensa", fonte: link(e.v[4], e.v[2] === "imprensa" ? "Ver a notícia" : "Lei ou fonte") });
    if (e.vv) linhas.push({ cargo: e.vice && e.vice.fem ? "Vice-governadora" : "Vice-governador", obs: e.vice ? null : "cargo vago hoje", v: e.vv[0], de: desdeValor(e, "vice", e.vv), imprensa: e.vv[2] === "imprensa", fonte: link(e.vv[4], e.vv[2] === "imprensa" ? "Ver a notícia" : "Lei ou fonte") });
    if (e.vs) linhas.push({ cargo: "Secretário de Estado", v: e.vs[0], de: desdeValor(e, "sec", e.vs), imprensa: e.vs[2] === "imprensa", fonte: link(e.vs[4], e.vs[2] === "imprensa" ? "Ver a notícia" : "Lei ou fonte") });
    if (a && a.subsidio && a.subsidio.length) { const u = a.subsidio[a.subsidio.length - 1]; linhas.push({ cargo: uf === "DF" ? "Deputado distrital" : "Deputado estadual", v: u[1], de: u[0], fonte: link((a.fontes || {}).subsidio, "Lei") }); }
    const federal = S.D.p.find((q) => (q.k === "d" || q.k === "s") && q.uf === uf && q.x);
    if (federal) { const fo = (fontesPessoa(federal) || []).find((f) => f && f[1]); linhas.push({ cargo: "Deputado federal e senador", v: SUBSIDIO_FEDERAL, de: null, fonte: link(fo && fo[1], "Página oficial"), igual: true }); }
    if (linhas.length < 3) return null;
    linhas.sort((x, y) => y.v - x.v);
    return h("div", { class: "cargos-estado", id: "cargos-estado" },
      h("h2", { class: "h3" }, `Os salários dos cargos ${deUF(uf)}`),
      h("p", { class: "discreto pequeno", style: "margin:0" }, "Do maior para o menor: o salário (subsídio) bruto de cada cargo, por mês, como a lei ou a folha o fixam. Não inclui o que cada um gasta com o mandato, a equipe do gabinete nem o 13º e os auxílios."),
      rolagem(`Salários dos cargos ${deUF(uf)}`, h("table", { class: "tabela-gov" },
        h("thead", null, h("tr", null, h("th", null, "Cargo"), h("th", { class: "num" }, "Por mês"), h("th", null, "Fonte"))),
        h("tbody", null, linhas.map((l) => h("tr", null, h("td", null, l.cargo, l.obs ? h("small", { class: "tabela-gov__obs" }, l.obs) : null, l.igual ? h("small", { class: "tabela-gov__obs" }, "o mesmo em todo o país") : null),
          h("td", { class: "num" }, reaisC(l.v), l.de ? h("small", { class: "tabela-gov__obs" }, `${l.imprensa ? "valor de" : "desde"} ${fmtMes(l.de)}`) : null), h("td", null, l.fonte)))))));
  }
  function secGovernador(e) {
    const p = posGov(e), med = mediana(GOV.e.map((x) => x.v[0]));
    const sm = smDeHoje();
    const fem = govFem(e), R = rankingGov("v"), maior = R[0], menor = R[R.length - 1];
    const spec = specGov(e);
    const cargoTxt = (c, f) => ({ gov: f ? "Governadora" : "Governador", vice: f ? "Vice-governadora" : "Vice-governador", exercicio: f ? "Governadora em exercício" : "Governador em exercício", sec: "Secretário de Estado" })[c];
    const lado = (o) => o ? h("span", null, `${o.n}${partidoTxt(o)}`) : null;
    const hist = e.h.filter((x) => x[0] !== "sec");
    const sec = e.h.filter((x) => x[0] === "sec");
    const linhaHist = (x) => {
      const fi = fonteImprensa(x[3], x[4], x[5]);
      return h("tr", null,
        h("td", null, x[6] === 1 ? "não confirmado" : [diaDoDesde(x[4], x[1]) || fmtMes(x[1]), repeteValor(e.h, x) ? h("small", { class: "tabela-gov__obs" }, "mantém o valor") : null]), h("td", null, cargoTxt(x[0])), h("td", { class: "num" }, reaisC(x[2])), h("td", null, seloConf(x[3])),
        h("td", { style: "white-space:normal;min-width:16rem" }, fi ? fi.texto : x[4], " ", h("a", { href: x[5], target: "_blank", rel: "noopener" }, fi ? "ver\u00a0a\u00a0notícia\u00a0↗" : "fonte\u00a0↗")));
    };
    const fonteGovV = fonteImprensa(e.v[2], e.v[3], e.v[4]);
    const foto = e.gov.fc ? notaCredito(e.gov.fc) : null;
    const caixaGovs = h("div", { class: "grafico" });
    graficoPontos(caixaGovs, e.uf, GOV.e.map((x) => ({ id: x.uf, n: incerto(x) ? "Cargo de governador" : x.gov.n, sub: x.uf, v: x.v[0], url: urlGov(x.uf) })), reais);
    // a página de cada pessoa (governador ou vice), quando existe (governadores-pessoas.json)
    const linkPessoa = (o, texto) => (o && o.id && S.porId.get(o.id) ? h("a", { href: urlDe(o.id), onclick: () => { S.origem = "governador"; } }, texto) : texto);
    return h("article", { class: "cartao conta", id: "governador" },
      h("div", { class: "conta__topo" }, avatar({ n: e.gov.n, f: e.gov.f }, "g"),
        h("div", null,
          h("p", { class: "rotulo" }, `Governo ${deUF(e.uf)}`),
          h("h1", { class: "conta__nome" }, e.gov.n),
          h("div", { class: "conta__sub" }, h("span", null, `${tituloGov(e)} ${deUF(e.uf)}${partidoTxt(e.gov).replace(/[()]/g, "").replace(/^ /, " · ")} · desde ${fmtData(e.gov.de)}`))),
        S.porId.get(e.gov.id) ? h("a", { href: urlDe(e.gov.id), class: "pequeno conta__oficial", onclick: () => { S.origem = "governador"; } }, incerto(e) ? `Página de ${e.gov.n}\u00a0→` : "Contracheque\u00a0mês\u00a0a\u00a0mês\u00a0→") : null), // sem saber o que recebe, o link não promete contracheque
      h("div", { class: "cidade__corpo" },
        // primeiro o governador: o salário, de onde vem o valor e onde ele fica entre os 27 estados (em pontos, como os
        // colegas de um parlamentar). O vice e os secretários vêm depois, num bloco próprio: o salário deles sai da mesma
        // lei, e a folha do Estado traz os dois, mas a página é do governador.
        h("div", { class: "estatisticas" },
          estatistica(e.recebe || otVigente(e) ? `Subsídio do cargo ${fem ? "da governadora" : "do governador"}` : `Salário ${fem ? "da governadora" : "do governador"}`, reaisC(e.v[0]), `por mês, bruto${e.v[2] === "imprensa" ? `, valor de ${fmtMes(e.v[1])}` : desdeValor(e, "gov", e.v) ? `, desde ${fmtMes(desdeValor(e, "gov", e.v))}` : ""}${otVigente(e) ? "; o governador em exercício não recebe esse valor (veja abaixo)" : ""}${incerto(e) ? `. ${fraseIncerto(e)}` : ""}`),
          estatistica("Em salários mínimos", `${num(e.v[0] / sm, 1)}`, `salários mínimos de ${reais(sm)}`),
          podeComparar({ e }) ? estatisticaPop(e.v[0] / sm) : null), // quem recebe outra coisa (pelo tribunal, ou como servidora do cargo de origem): "ganha mais que X%" seria sobre um valor que não recebe
        botaoCompartilhar(spec, "cartao"),
        e.el && e.el.gov ? (() => { const el = e.el, mudou = el.v && e.v && el.v[0] !== e.v[0] && el.v[1] >= Number(el.de.slice(0, 4)) * 100 + Number(el.de.slice(5, 7));
          return h("p", { class: "caixa-nota", id: "gov-eleito" }, h("strong", null, textoEleito(e, false)), mudou ? [` A lei do mandato novo fixa o subsídio do cargo em ${reais(el.v[0])} por mês${diaNaNorma(el.v) ? "" : `, a partir de ${fmtMes(el.v[1])}`}${el.v[3] ? ` (${String(el.v[3]).replace(/\.$/, "")})` : ""}. `, el.v[4] ? h("a", { href: el.v[4], target: "_blank", rel: "noopener" }, "Lei\u00a0ou\u00a0fonte\u00a0↗") : null] : null); })() : null,
        otVigente(e) ? blocoTJ(e) : null,
        e.recebe && !otVigente(e) ? h("p", { class: "caixa-nota" }, h("strong", null, `${e.recebe.texto}${e.recebe.bruto ? `: ${reaisC(e.recebe.bruto)} brutos em ${mesTxt(e.recebe.mes)}` : ""}. `),
          e.recebe.bruto ? "Quem é servidor de carreira pode escolher entre o salário do cargo de origem e o subsídio do cargo político. O valor da folha já tem o desconto do teto." : "") : null,
        h("div", { class: "fonte-gov" },
          h("p", { style: "margin:0" }, h("strong", null, "De onde vem o valor: "), ...(() => { const x = incerto(e) ? CONF[e.v[2]][1].replace(", com o nome de quem recebe", "") : CONF[e.v[2]][1]; return [seloConf(e.v[2], x), " ", x]; })()),
          h("p", { class: "nota", style: "margin:0" }, fonteGovV ? fonteGovV.texto : e.v[3], ". ", h("a", { href: e.v[4], target: "_blank", rel: "noopener" }, fonteGovV ? "Ver\u00a0a\u00a0notícia\u00a0↗" : "Ver\u00a0a\u00a0fonte\u00a0↗"))),
        h("h2", { class: "h3" }, `Comparado com os outros governadores`),
        h("p", { class: "destaque", style: "margin:0" }, p.pos === 1 ? `É o maior salário de governador do país${e.v[0] >= 46366 ? ", igual ao teto do funcionalismo (o salário de ministro do STF)" : ""}. A mediana dos 27 estados é ${reais(med)}.`
          : p.pos === p.n ? `É o menor salário de governador do país. A mediana dos 27 estados é ${reais(med)}.`
            : `É o ${p.pos}º maior salário de governador entre os 27 estados. A mediana é ${reais(med)}; o maior é o ${deUF(maior.uf)} (${reais(maior.v[0])}) e o menor, o ${deUF(menor.uf)} (${reais(menor.v[0])}).`),
        h("div", null,
          h("p", { class: "discreto pequeno", style: "margin:0 0 4px" }, "Cada ponto é um estado: o salário do governador, por mês. Toque num ponto para ver qual é."),
          caixaGovs),
        h("p", { class: "nota", style: "margin:0" }, h("a", { href: "#governadores", onclick: (ev) => { ev.preventDefault(); irPara("governadores"); } }, "Ver a lista dos 27 governadores, com o vice de cada um\u00a0↓")),
        h("h2", { class: "h3" }, e.vs ? "O vice e os secretários" : "O vice"),
        e.vv || e.vs ? h("div", { class: "estatisticas" },
          e.vv ? estatistica(e.vice && e.vice.fem ? "Vice-governadora" : "Vice-governador", reaisC(e.vv[0]), e.vice ? linkPessoa(e.vice, `${e.vice.n}${partidoTxt(e.vice)}`) : "cargo vago hoje (valor do cargo)") : null,
          e.vs ? estatistica("Secretário de Estado", reaisC(e.vs[0]), desdeValor(e, "sec", e.vs) ? `por mês, desde ${fmtMes(desdeValor(e, "sec", e.vs))}` : "por mês") : null) : null,
        !e.vv ? h("p", { style: "margin:0" }, e.vice ? ["Vice: ", linkPessoa(e.vice, `${e.vice.n}${partidoTxt(e.vice)}`), ". Não achamos o valor do salário do cargo."] : "O cargo de vice está vago hoje.") : null,
        e.vv || e.vs ? h("p", { class: "nota", style: "margin:0" }, "A fonte de cada valor está em \"O salário ao longo do tempo\", abaixo.") : null,
        // valor que só uma notícia informa: a fonte aparece aqui, sem precisar abrir a tabela dos secretários
        ...[[e.vv, e.vice && e.vice.fem ? "Vice-governadora" : "Vice-governador"], [e.vs, "Secretário de Estado"]].map(([v, cargo]) => {
          const f = v && fonteImprensa(v[2], v[3], v[4]);
          return f ? h("p", { class: "nota", style: "margin:0" }, h("strong", null, `${cargo}: `), `${f.texto}. `, h("a", { href: f.url, target: "_blank", rel: "noopener" }, "Ver\u00a0a\u00a0notícia\u00a0↗")) : null;
        }),
        blocoMensalGov(e),
        blocoCargosEstado(e),
        h("h2", { class: "h3" }, "Quem governou desde 2023"),
        rolagem("Quem governou desde 2023", h("table", { class: "tabela-gov" },
          h("thead", null, h("tr", null, ["Quem", "Cargo", "De", "Até"].map((c) => h("th", null, c)))),
          h("tbody", null, juntarOc(e.oc).map((o) => h("tr", null,
            h("td", { style: "min-width:11rem" }, h("strong", null, linkPessoa(o, o.n)), o.pt ? ` (${o.pt})` : "", o.obs || o.u ? h("small", { class: "tabela-gov__obs" }, o.obs || null, o.obs && o.u ? " " : null, o.u ? h("a", { href: o.u, target: "_blank", rel: "noopener" }, "Fonte\u00a0oficial\u00a0↗") : null) : null),
            h("td", null, cargoTxt(o.c, o.fem)), h("td", null, fmtData(o.de)), h("td", null, o.ate ? (o.am ? mesTxt(o.ate) : fmtData(o.ate)) : "hoje")))))),
        h("h2", { class: "h3" }, "O salário ao longo do tempo"),
        rolagem("O salário ao longo do tempo", h("table", { class: "tabela-gov" },
          h("thead", null, h("tr", null, ["Desde", "Cargo", "Valor por mês", "Origem", "Lei ou fonte"].map((c, i) => h("th", { class: i === 2 ? "num" : null }, c)))),
          h("tbody", null, hist.map(linhaHist)))),
        sec.length ? h("details", { class: "tabela" }, h("summary", null, "Secretários de Estado"), rolagem("Secretários de Estado", h("table", { class: "tabela-gov" }, h("tbody", null, sec.map(linhaHist))))) : null,
        h("p", { class: "nota" }, notaDesde(e.h)),
        h("h2", { class: "h3" }, "Dá para conferir na folha de pagamento?"),
        h("p", { style: "margin:0" }, e.m ? (congeladas()[`folhas/${e.uf}`] ? "Sim, até onde o Estado publicou: a folha traz o nome de cada servidor (veja o mês a mês acima)." : "Sim. O Estado publica a folha com o nome de cada servidor, e o robô lê a cada rodada de atualização: veja o mês a mês acima.") : FOLHA_GOV[e.folha.s]),
        linhaCongelada(`folhas/${e.uf}`),
        e.folha.c && !e.m ? h("p", { class: "nota", style: "margin:0" }, `Na folha de ${mesTxt(e.folha.c.mes)}, ${tituloCase(e.folha.c.nome)} aparece com ${reaisC(e.folha.c.bruto)} brutos${Math.abs(e.folha.c.bruto - e.v[0]) > 1 ? " (o valor do mês pode incluir 13º, férias, acertos ou descontos; veja as notas)" : ", o mesmo valor do subsídio"}.`) : null,
        e.folha.u ? h("p", { class: "nota", style: "margin:0" }, h("a", { href: e.folha.u, target: "_blank", rel: "noopener" }, `Folha de pagamento ${deUF(e.uf)}\u00a0↗`)) : null,
        h("p", { class: "nota", style: "margin:0" }, h("a", { href: `/indice#indice-${e.uf.toLowerCase()}`, onclick: () => { S.origem = "governador"; } }, `Ver as notas ${deUF(e.uf)} no Índice de Transparência`)),
        e.notas.length ? h("h2", { class: "h3" }, "O que mais saber") : null,
        e.notas.map((n) => h("p", { class: "nota", style: "margin:0" }, n)),
        h("ul", { class: "lista nota" },
          h("li", null, "Subsídio é o salário do cargo, em parcela única, bruto (antes do imposto de renda e da previdência). Muitos estados pagam também 13º e terço de férias ao governador (o STF considera isso compatível com o subsídio). A residência oficial, o carro, a segurança e as viagens do governador são pagos pelo Estado e não entram aqui: os três primeiros não são publicados por pessoa" + (e.vgf ? ". As diárias e as passagens estão na página do governador e na do vice, na seção Viagens." : ", e as diárias e passagens ainda não foram levantadas, estado por estado.")),
          h("li", null, `O subsídio do governador é também o teto salarial dos servidores do Poder Executivo ${deUF(e.uf)} (Constituição, art. 37, XI), a não ser que o Estado adote um teto único, o dos desembargadores. Por isso, um aumento do governador costuma abrir espaço para aumentar outros salários.`),
          h("li", null, "Nenhum governador pode ganhar mais que um ministro do STF (R$ 46.366,19 em 2025 e 2026).")),
        // o Distrito Federal não tem Câmaras municipais (só a Câmara Legislativa): sem a página de cidades
        h("p", { class: "nota", style: "margin:0" }, "Veja também: ", h("a", { href: "/governadores" }, "os 27 governadores"),
          assembleiaUF(e.uf) && assembleiaUF(e.uf).cod ? [" · ", h("a", { href: `/deputados-estaduais/${e.uf.toLowerCase()}` }, `${maiuscula(depUF(e.uf))} ${deUF(e.uf)}`)] : null,
          e.uf !== "DF" ? [" · ", h("a", { href: `/cidades/${e.uf.toLowerCase()}` }, `as Câmaras municipais ${deUF(e.uf)}, cidade por cidade`)] : null, "."),
        foto));
  }

  // ================================================================== Judiciário (tribunais superiores, CNJ e PGR)
  // dados/judiciario.json (feito pela coleta/judiciario): uma pessoa por órgão (k = "t"; quem está no STF e no TSE tem
  // duas páginas, que não se somam). No site publicado, a lista leve (dados/indice/judiciario.json, sem o mês a mês e
  // com o último mês de cada um em u) vem com os outros dados; o arquivo inteiro só ao abrir uma página do Judiciário.
  const JUD = { meta: null, completo: null, tipos: null, fonteMes: {} };
  // meses de um órgão que vêm da consulta oficial do tribunal, e não da cópia do DadosJusBr (o link do mês não é do DadosJusBr): hoje, o STM em jan, mar, abr e set/2026
  // (o gerar.mjs põe os meses em meta.orgaos[sigla].meses_oficiais; sem o build, vêm do link de cada mês)
  const mesesOficiaisJ = (sigla) => {
    const o = (((JUD.meta || {}).orgaos || {})[sigla]) || {};
    if (Array.isArray(o.meses_oficiais)) return o.meses_oficiais;
    return Object.entries(o.fonte_mes || JUD.fonteMes[sigla] || {}).filter(([, u]) => !/dadosjusbr/i.test(u)).map(([m]) => Number(m)).sort((a, b) => a - b);
  };
  // "DadosJusBr" ou "DadosJusBr e consulta oficial" (STM, desde a rodada de 27/10/2026): nos dois, o crédito e a licença CC BY 4.0 do DadosJusBr
  const viaDJB = (v) => /^DadosJusBr/.test(v || "");
  const orgaoJ = (p) => ((JUD.meta || {}).orgaos || {})[p.org] || {};
  const fonteJ = (p) => { const o = orgaoJ(p); return `da folha ${p.org === "PGR" ? "do MPF" : `do ${p.org}`}${viaDJB(o.via) ? (mesesOficiaisJ(p.org).length ? " (via DadosJusBr e consulta oficial)" : " (via DadosJusBr)") : ""}`; };
  function guardarJudiciario(d) {
    JUD.tipos = (d.meta && d.meta.tipos) || JUD.tipos;
    for (const [sigla, o] of Object.entries((d.meta && d.meta.orgaos) || {})) if (o.fonte_mes) JUD.fonteMes[sigla] = o.fonte_mes;
    for (const q of d.p || []) { const r = S.porId.get(q.id); if (r && q.t) Object.assign(r, { t: q.t, tc: q.tc, ti: q.ti || {}, nm: q.nm || {}, dt: {} }); }
    return d;
  }
  function carregarJudiciario() {
    if (!JUD.completo) {
      JUD.completo = lerJSON("/dados/judiciario.json").then(guardarJudiciario);
      JUD.completo.catch(() => { JUD.completo = null; }); // se falhar, tenta de novo na próxima vez
    }
    return JUD.completo;
  }
  // "Presidente do STF desde out/2025", "Vice-presidente do TST de set/2025 a dez/2025"
  const funcaoTxt = ([f, de, ate]) => `${f}${de && ate ? ` de ${fmtMes(de)} a ${fmtMes(ate)}` : de ? ` desde ${fmtMes(de)}` : ate ? ` até ${fmtMes(ate)}` : ""}`;
  const funcoesAtuais = (p) => (p.fn || []).filter(([, , ate]) => !ate).map(([f]) => f).join(" · ");
  // quando a pessoa esteve no cargo (p.oc: [[aaaammdd, aaaammdd ou null]])
  function noCargoJ(p) {
    const oc = p.oc || [];
    if (!p.x && oc.length) { const fim = oc[oc.length - 1][1]; return fim ? `Saiu em ${fmtMes(Number(fim.slice(0, 6)))}` : "Fora do cargo hoje"; }
    if (p.desde_antes && oc.length <= 1) return "No cargo desde antes de 2025";
    return `No cargo ${oc.map(([a, b]) => (b ? `de ${dataTxt(a)} a ${dataTxt(b)}` : a === "20250101" && p.desde_antes ? "desde antes de 2025" : `desde ${dataTxt(a)}`)).join("; ")}`;
  }
  // o aviso da pessoa, com link quando cita outra página do site ("(jun-593253)")
  function obsJ(texto, rel) {
    const m = /\(([a-z]{3}-[\w-]+)\)/.exec(texto || "");
    if (!m || !S.porId.get(m[1])) return texto;
    if ((rel || []).includes(m[1])) return `${texto.slice(0, m.index).replace(/[\s:,]*(a página desses cargos é outra)?\s*$/, "")}${texto.slice(m.index + m[0].length)}.`.replace(/\.\.$/, "."); // o link já está no "Também"
    return [texto.slice(0, m.index), "(", h("a", { href: urlDe(m[1]) }, "ver a página"), ")", texto.slice(m.index + m[0].length)];
  }
  // as notas da página de pessoa: cargo e funções, a outra página da mesma pessoa, os avisos e a fonte
  function notasJud(p) {
    const o = orgaoJ(p), M = JUD.meta || {};
    const rels = (p.rel || []).map((id) => S.porId.get(id)).filter(Boolean);
    return [
      h("p", { class: "nota" }, `${noCargoJ(p)}.`, (p.fn || []).length ? ` ${(p.fn || []).map(funcaoTxt).join("; ")}.` : ""),
      rels.length ? h("p", { class: "nota" }, "Também: ", rels.map((q, i) => [i ? ", " : "", h("a", { href: urlDe(q.id) }, q.g)]), ". Cada página mostra só o que aquele órgão paga: os valores não se somam.") : null,
      p.obs ? h("p", { class: "nota" }, maiuscula(p.obs) === p.obs ? obsJ(p.obs, p.rel) : obsJ(maiuscula(p.obs), p.rel)) : null,
      SEM_COMPARACAO.has(grupo(p)) ? h("p", { class: "nota" }, `Sem comparação com os colegas: ${p.org === "CNJ" ? "no CNJ, quem vem de um tribunal recebe o salário no tribunal de origem e, aqui, só a diferença de subsídio; os outros recebem o subsídio inteiro" : "no TSE, os ministros recebem o salário no tribunal ou no órgão de origem e, aqui, a gratificação eleitoral ou o jeton; os substitutos só aparecem nos meses em que recebem"}. Por isso os valores não são comparáveis entre si.`) : null,
      h("ul", { class: "lista nota caixa-nota" }, (M.notas || []).map((n) => h("li", null, n))),
      (o.notas || []).map((n) => h("p", { class: "nota" }, n)),
      viaDJB(o.via) ? h("p", { class: "nota" }, "Fonte: ", h("a", { href: "https://dadosjusbr.org", target: "_blank", rel: "noopener" }, "DadosJusBr (dadosjusbr.org) ↗"), ", que copia a folha oficial; licença CC BY 4.0.") : null,
      h("p", { class: "nota" }, `Dados ${p.org === "PGR" ? "do MPF" : `do ${p.org}`} até ${fmtMes(o.ultimo_mes)}. `, h("a", { href: `/judiciario#jud-${p.org.toLowerCase()}`, onclick: () => { S.origem = "pessoa_judiciario"; } }, `Ver todos ${p.org === "PGR" ? "da PGR" : p.org === "CNJ" ? "do CNJ" : `do ${p.org}`} →`)),
      linhaForaDeDia(`judiciario/${String(p.org || "").toLowerCase()}`),
    ];
  }
  // o contracheque de cada mês do período: as partes como a fonte separa (null = a fonte não separa), o nome de cada
  // parcela quando a fonte dá (ti), a nota do mês (nm, com *) e o link do arquivo daquele mês
  function secMesesJud(p, k) {
    if (!p.tc || !p.tc.length) return null;
    const o = orgaoJ(p), partes = (JUD.meta || {}).partes || [], ano = k === "leg" ? null : Number(k), fm = JUD.fonteMes[p.org] || {};
    const meses = p.tc.filter(([m]) => ano === null || Math.floor(m / 100) === ano).slice().reverse();
    if (!meses.length) return null;
    const sem = (o.meses_sem_dados || []).filter((m) => ano === null || Math.floor(m / 100) === ano);
    const sub = (nome, v) => h("div", { class: "subitem" }, h("span", null, nome), h("span", { class: "num" }, reais(v)), h("span", null));
    const mes = ([m, vs]) => {
      const t = (p.t || []).find((x) => x[0] === m) || [m, 0, 0], nota = (p.nm || {})[String(m)];
      const linhas = partes.map((c, i) => [c, vs[i]]).filter(([c, v]) => c !== "diarias" && v);
      const naoSep = partes.filter((c, i) => c !== "diarias" && vs[i] === null).map((c) => nomeCat(c).replace(/ \(.*\)$/, "").toLowerCase());
      const parcelas = ((p.ti || {})[String(m)] || []).map(([i, v]) => [(JUD.tipos || [])[i] || "Parcela", v]);
      return h("details", { class: "item-abre", ontoggle: (e) => { if (e.target.open) evento("abrir_detalhe", { categoria: "mes_judiciario", casa: "judiciario" }); } },
        h("summary", { class: "item" }, h("span", { class: "item__nome" }, fmtMes(m), nota ? "*" : "", h("span", { class: "item__abre" }, "detalhe")),
          h("span", { class: "item__valor" }, reais(t[1])), t[2] ? h("span", { class: "item__detalhe" }, `mais ${reais(t[2])} em diárias, à parte`) : null),
        h("div", { class: "subitens" },
          linhas.map(([c, v]) => sub(nomeCat(c), v)),
          t[2] ? sub("Diárias (à parte, fora do total)", t[2]) : null,
          parcelas.length ? [h("p", { class: "subitens__nota" }, "Parcela por parcela, como a fonte dá:"), parcelas.map(([n, v]) => sub(n, v))] : null,
          naoSep.length ? h("p", { class: "subitens__nota" }, `A fonte não separa: ${listaE(naoSep)}.`) : null,
          nota ? h("p", { class: "subitens__nota" }, `* ${nota}`) : null,
          fm[m] ? h("p", { class: "subitens__nota" }, h("a", { href: fm[m], target: "_blank", rel: "noopener" }, /dadosjusbr/i.test(fm[m]) ? `Ver na fonte (o arquivo de ${fmtMes(m)}) ↗` : `Ver na fonte (a consulta oficial do tribunal; escolha ${fmtMes(m)}) ↗`)) : null));
    };
    return h("article", { class: "cartao", id: "meses-jud" },
      h("div", { class: "cartao__cabeca" }, h("div", null, h("h2", { class: "h3" }, "Contracheque de cada mês"),
        h("p", { class: "pequeno discreto" }, `O bruto de cada mês ${nomePeriodo(k, false).replace(/^em /, "em ")}, parte por parte, como a fonte separa, e o link do arquivo de cada mês. Toque num mês para abrir.`))),
      h("div", null, meses.map(mes)),
      sem.length ? h("p", { class: "nota", style: "padding:10px 22px 0" }, `Sem dados na fonte: ${mesesTxt(sem)}.`) : null);
  }
  // /judiciario: os 7 órgãos, com quem está no cargo (o último mês e a média desde jan/2025) e quem saiu
  const LIDE_JUD = "Quanto recebe quem está no topo da Justiça: os ministros do STF, do STJ, do TST, do STM e do TSE, os conselheiros do CNJ e o procurador-geral da República. Mês a mês desde jan/2025, pela folha de pagamento de cada órgão, com o link da fonte de cada mês.";
  function secJudiciario() {
    const M = JUD.meta || { orgaos: {}, notas: [] };
    const porNome = (a, b) => a.n.localeCompare(b.n, "pt-BR");
    const ultimo = (q) => q.u || (() => { const x = (q.t || []).filter((y) => y[1]).pop(); return x ? [x[0], x[1]] : null; })();
    const linha = (q) => {
      const u = ultimo(q), r = q.per.leg, med = r && naMedia(r, "g") ? (r.g - fora(r).g) / naMedia(r, "g") : 0;
      return pessoaLinha(q, [funcoesAtuais(q) || q.g, u ? `${reais(u[1])} em ${fmtMes(u[0])}` : null, med ? `média de ${reais(med)} por mês` : null].filter(Boolean).join(" · "),
        urlDe(q.id), () => { S.origem = "judiciario"; });
    };
    const bloco = ([sigla, o]) => {
      const todos = S.D.p.filter((q) => q.k === "t" && q.org === sigla);
      const agora = todos.filter((q) => q.x).sort(porNome), sairam = todos.filter((q) => !q.x).sort(porNome);
      const C = colegas(`t${sigla}`, "leg");
      const pagosFora = sigla === "CNJ" ? (o.sem_folha || []).filter((x) => S.porId.get(x.id)) : [];
      return h("article", { class: "cartao", id: `jud-${sigla.toLowerCase()}` },
        h("h2", { class: "h3" }, `${o.n} (${sigla})`),
        h("p", { class: "discreto pequeno", style: "margin:0" }, [`${agora.length} no cargo`, `dados até ${fmtMes(o.ultimo_mes)}`, viaDJB(o.via) ? `fonte: cópia da folha oficial no DadosJusBr${mesesOficiaisJ(sigla).length ? ` e, em ${mesesOficiaisJ(sigla).length === 1 ? "um mês" : `${mesesOficiaisJ(sigla).length} meses`}, a consulta oficial` : ""}` : "fonte: a folha oficial"].join(" · ")),
        C.n >= POUCOS && C.gm && !SEM_COMPARACAO.has(`t${sigla}`) ? h("div", { class: "estatisticas" }, estatistica("Bruto típico por mês", reais(C.gm), `mediana da média mensal de cada uma das ${C.n} pessoas que receberam do órgão desde jan/2025${C.n !== agora.length ? ` (${agora.length} estão no cargo hoje)` : ""}`)) : null,
        listaPessoas(agora.map(linha)),
        pagosFora.length ? [h("p", { class: "rotulo", style: "margin:10px 0 0" }, "Também integram o CNJ, pagos pelo próprio tribunal"),
          listaPessoas(pagosFora.map((x) => { const q = S.porId.get(x.id); return pessoaLinha(q, `${funcaoTxt([x.funcao, x.de, x.ate])} · pago pelo ${q.org}`, urlDe(q.id), () => { S.origem = "judiciario"; }); }))] : null,
        sairam.length ? listaFechada(`Quem saiu desde jan/2025 (${sairam.length})`, `judiciario_sairam_${sigla}`, listaPessoas(sairam.map(linha))) : null,
        h("details", { class: "nota-dobra" }, h("summary", null, "Sobre a fonte"),
          (o.notas || []).map((n) => h("p", { class: "nota" }, n)),
          viaDJB(o.via) ? h("p", { class: "nota" }, "Fonte: DadosJusBr (dadosjusbr.org), que copia a folha oficial; licença CC BY 4.0.") : null,
          h("p", { class: "nota" }, o.fonte ? h("a", { href: o.fonte, target: "_blank", rel: "noopener" }, "Folha de pagamento ↗") : null, o.fonte && o.composicao ? " · " : null,
            o.composicao ? h("a", { href: o.composicao, target: "_blank", rel: "noopener" }, "Composição ↗") : null)));
    };
    return h("section", { class: "bloco", id: "judiciario", "aria-labelledby": "t-judiciario" },
      h("p", { class: "rotulo" }, "Justiça"),
      h("h1", { id: "t-judiciario", class: "titulo-pagina" }, "Judiciário"),
      h("p", { class: "lide" }, LIDE_JUD),
      h("ul", { class: "lista nota" }, (M.notas || []).map((n) => h("li", null, n))),
      h("details", { class: "nota-dobra", id: "jud-termos" }, h("summary", null, "O que significam estes termos"),
        h("ul", { class: "lista nota" },
          h("li", null, h("strong", null, "Bruto"), ": o valor antes do imposto de renda, da previdência e de outros descontos."),
          h("li", null, h("strong", null, "Subsídio"), ": o salário do cargo, em parcela única, fixado em lei."),
          h("li", null, h("strong", null, "Teto e abate-teto"), ": o teto do funcionalismo é o subsídio de ministro do STF. Quando a soma das parcelas de um mês passa do teto, a folha desconta o que passou, e esse desconto se chama abate-teto. Aqui o valor aparece antes desse desconto."),
          h("li", null, h("strong", null, "Parcela indenizatória"), ": a que o órgão classifica como ressarcimento de despesa, e não como remuneração. Por essa classificação, ela não entra na conta do teto, e por isso o total do mês pode passar do teto."),
          h("li", null, h("strong", null, "PVTAC"), ": Parcela de Valorização por Tempo de Antiguidade na Carreira. Pelo art. 3º da Resolução Conjunta CNJ/CNMP nº 14/2026, é indenizatória: 5% do subsídio a cada 5 anos de exercício em atividade jurídica, até 35%, mediante requerimento."),
          h("li", null, h("strong", null, "GECJAO"), ": Gratificação por Exercício Cumulativo de Jurisdição, Atribuição ou Ofício. Pelos arts. 5º (alínea b) e 9º da mesma resolução, é indenizatória: paga a quem é designado para acumular outro órgão, cargo ou ofício, em até 35% do subsídio a cada 30 dias. As duas siglas aparecem na folha do STJ; o texto da resolução traz só o nome por extenso."),
          h("li", null, h("strong", null, "Diárias"), ": o que se paga em viagem a serviço (hospedagem e alimentação). Ficam à parte, fora do total do mês."))),
      h("div", { style: "display:grid;gap:16px" }, Object.entries(M.orgaos || {}).map(bloco)));
  }
  // na página inicial, como o governo federal: os presidentes dos tribunais e o procurador-geral e, apagados, os outros
  // ministros do STF; embaixo, os 7 órgãos
  function secJudiciarioInicio() {
    const M = JUD.meta;
    if (!M || !M.orgaos) return null;
    const ordem = Object.keys(M.orgaos), no = S.D.p.filter((q) => q.k === "t" && q.x);
    const preside = (q) => (q.fn || []).some(([f, , ate]) => !ate && f === `Presidente do ${q.org}`);
    const topo = no.filter((q) => preside(q) || q.org === "PGR").sort((a, b) => ordem.indexOf(a.org) - ordem.indexOf(b.org));
    const stf = no.filter((q) => q.org === "STF" && !topo.includes(q)).sort((a, b) => a.n.localeCompare(b.n, "pt-BR"));
    const ultimo = (q) => q.u || (() => { const x = (q.t || []).filter((y) => y[1]).pop(); return x ? [x[0], x[1]] : null; })();
    // no TSE, só a gratificação (o salário vem do tribunal de origem): o valor diz isso
    const linha = (q) => { const u = ultimo(q); return pessoaLinha(q, [funcoesAtuais(q) || q.g, u ? `${reais(u[1])} em ${fmtMes(u[0])}${q.org === "TSE" ? " (só o que o TSE paga)" : ""}` : null].filter(Boolean).join(" · "), urlDe(q.id), () => { S.origem = "inicio_judiciario"; }); };
    const [grade, botao] = gradePrevia({ id: "lista-judiciario", topo: topo.map(linha), resto: stf.map(linha), rotulo: `Ver os outros ${stf.length} ministros do STF`, lista: "judiciario_stf", secao: "judiciario-inicio" });
    return h("section", { class: "bloco", id: "judiciario-inicio" },
      h("p", { class: "rotulo" }, "Justiça"),
      h("h2", null, "Os presidentes dos tribunais superiores e o procurador-geral"),
      h("p", { class: "discreto" }, `Toque num nome para ver o bruto de cada mês desde jan/2025, parte por parte, pela folha de cada órgão. São ${no.length} pessoas no cargo nos tribunais superiores, no CNJ e na PGR.`),
      h("div", { class: "cartao" }, grade, botao),
      h("div", { class: "lista-estado__grupo", style: "margin-top:12px" }, Object.entries(M.orgaos).map(([sigla]) => h("a", { class: "pessoa-chip", href: `/judiciario#jud-${sigla.toLowerCase()}`, onclick: () => { S.origem = "inicio"; } },
        sigla, h("small", null, `${no.filter((q) => q.org === sigla).length} no cargo`)))),
      h("p", null, h("a", { href: "/judiciario", onclick: () => { S.origem = "inicio"; } }, `Ver os ${no.length}, órgão por órgão\u00a0→`)));
  }

  // ================================================================== Assembleia Legislativa (na página do estado)
  // Os deputados estaduais do estado (dados/assembleias.json): o salário, o custo típico, a lista de quem está no cargo
  // e de quem saiu, e o que a Assembleia publica. Estado que ainda não está no arquivo: só o aviso e o link para o Índice.
  // O salário do deputado estadual pode ir até 75% do do deputado federal (Constituição, art. 27, § 2º).
  const SUBSIDIO_FEDERAL = 46366.19;
  // Quando o número de deputados no cargo é diferente do de cadeiras: só o que a fonte mostra, sem juízo. Os casos
  // conhecidos (GO e AL, 02/10/2026) têm texto próprio, que só aparece enquanto os números forem esses; os outros
  // usam a frase geral.
  function notaCadeiras(a, agora, todos) {
    const n = agora.length, v = a.vagas;
    if (!v || n === v) return null;
    if (a.uf === "GO" && n === v - 1) {
      const f = todos.find((q) => !q.x && q.n === "Amilton Filho" && ((q.oc || []).slice(-1)[0] || [])[1] === "20260926");
      if (f) return `A Assembleia tem ${v} cadeiras e ${n} deputados no cargo: há uma vaga aberta desde 26/09/2026. A lista de deputados fora do exercício da Alego registra o falecimento de ${f.n} nessa data, e o suplente ainda não tomou posse.`;
    }
    if (a.uf === "AL" && n > v) return `A folha da ALE-AL de ${fmtMes(a.ultimo_mes)} paga o subsídio a ${n} deputados para ${v} cadeiras; a Assembleia não publica quem está licenciado.`;
    // nomes da lista oficial de quem está em exercício que ainda não têm folha nem verba publicadas (AP, 12/2026): não viram pessoa; só a conta, para o 20 não parecer o total
    const s = Number(a.lista_sem_dados) || 0;
    if (s > 0) return `A lista de parlamentares em exercício da Assembleia tem ${n + s} nomes para ${v} cadeiras. ${s} ${s === 1 ? "deles assumiu há pouco e ainda não aparece" : "deles assumiram há pouco e ainda não aparecem"} nos dados publicados (verba e folha); por isso a lista abaixo tem ${n}.`;
    return `A Assembleia tem ${v} cadeiras e, pelos dados da fonte, ${n} ${n === 1 ? "deputado está" : "deputados estão"} no cargo.`;
  }
  // pagina: a página /deputados-estaduais/<uf> (a seção inteira); sem ele, o bloco curto da página do governador, com o link para ela
  function secAssembleia(uf, pagina) {
    const a = assembleiaUF(uf);
    const linkIndice = h("a", { href: `/indice#indice-${uf.toLowerCase()}`, onclick: () => { S.origem = "assembleia"; } }, `Ver o que a ${casaUF(uf)} ${deUF(uf)} publica, no Índice de Transparência\u00a0→`);
    if (!a || !a.cod) {
      return h("section", { class: "bloco", id: "assembleia", "aria-labelledby": "t-assembleia" },
        h("p", { class: "rotulo" }, `${casaUF(uf).replace(/^Assembleia$/, "Assembleia Legislativa")}`),
        h("h2", { id: "t-assembleia" }, `${maiuscula(depUF(uf))} ${deUF(uf)}`),
        h("p", { class: "discreto" }, `Os deputados estaduais ${deUF(uf)} ainda não estão no site, um a um: os estados entram conforme dá para ler os dados de cada Assembleia.`),
        h("p", { class: "nota" }, linkIndice));
    }
    if (!pagina) {
      const agoraN = S.D.p.filter((q) => q.k === "a" && q.cid === a.cod && q.x).length;
      return h("section", { class: "bloco", id: "assembleia", "aria-labelledby": "t-assembleia" },
        h("p", { class: "rotulo" }, `${casaUF(uf).replace(/^Assembleia$/, "Assembleia Legislativa")}`),
        h("h2", { id: "t-assembleia" }, `${maiuscula(depUF(uf))} ${deUF(uf)}`),
        h("p", { class: "discreto" }, `Quanto ganham e quanto custam os ${agoraN} ${depUF(uf)} ${deUF(uf)}, um a um: o salário, a verba do gabinete mês a mês e a equipe, pelos dados que a própria ${casaUF(uf)} publica.`),
        h("p", null, h("a", { class: "botao", href: `/deputados-estaduais/${uf.toLowerCase()}`, onclick: () => { S.origem = "governador"; } }, `Ver os ${agoraN} ${depUF(uf)}\u00a0→`)));
    }
    const g = `a${a.cod}`, ano = (a.anos || []).includes("2025") ? "2025" : (a.anos || [anoAtual()])[0];
    const C = colegas(g, ano);
    const pornome = (x, y) => x.n.localeCompare(y.n, "pt-BR");
    const todos = S.D.p.filter((q) => q.k === "a" && q.cid === a.cod);
    const agora = todos.filter((q) => q.x).sort(pornome), sairam = todos.filter((q) => !q.x).sort(pornome);
    const sub = (a.subsidio || [])[(a.subsidio || []).length - 1];
    const teto = Math.round(SUBSIDIO_FEDERAL * 0.75 * 100) / 100;
    // o salário de um deputado: o da lei (igual para todos) ou, onde vem da folha, a mediana do que foi para o bolso
    const sal = sub && !a.subsidio_folha ? sub[1] : C.n ? C.gm : null;
    const smAno = smDoAno(sub && !a.subsidio_folha ? anoAtual() : ano);
    const partidos = {};
    agora.forEach((q) => { if (q.pt) partidos[q.pt] = (partidos[q.pt] || 0) + 1; });
    const semPt = agora.filter((q) => !q.pt).length, mulheres = agora.filter((q) => /^Deputada/.test(q.g)).length;
    const linha = (q) => pessoaLinha(q, [q.pt, q.sup ? "suplente" : null].filter(Boolean).join(" · ") || "partido não informado", urlDe(q.id), () => { S.origem = "assembleia"; });
    const ateTxt = `Dados da ${a.casa} até ${fmtMes(a.ultimo_mes)}`;
    return h("section", { class: "bloco", id: "assembleia", "aria-labelledby": "t-assembleia" },
      h("p", { class: "rotulo" }, `${casaUF(uf).replace(/^Assembleia$/, "Assembleia Legislativa")}`),
      h("h1", { id: "t-assembleia", class: "titulo-assembleia" }, `Quanto ganham e quanto custam os ${agora.length} ${depUF(uf)} ${deUF(uf)}`),
      h("p", { class: "discreto" }, `Pelos dados que a própria ${casaUF(uf)} publica: o salário, a verba do gabinete mês a mês${todos.some((q) => q.eq) || a.equipe_custo ? " e a equipe" : ""} de cada deputado. ${ateTxt}.`),
      linhaForaDeDia(`assembleias/${uf.toLowerCase()}`),
      notaCadeiras(a, agora, todos) ? h("p", { class: "nota" }, notaCadeiras(a, agora, todos)) : null,
      h("article", { class: "cartao assembleia" },
        h("div", { class: "estatisticas" },
          sub && !a.subsidio_folha ? estatistica("Salário de cada deputado", reaisC(sub[1]), `por mês desde ${fmtMes(sub[0])}, fixado em lei${Math.abs(sub[1] - teto) < 1 ? ", o máximo que a Constituição permite" : ""}`)
            : C.n ? estatistica("Vai para o bolso de um deputado", reais(C.gm), `por mês em ${ano}, pela folha de pagamento da ${casaUF(uf)} (mediana)`) : null,
          sal && smAno ? estatistica("Em salários mínimos", num(sal / smAno, 1), `salários mínimos de ${reais(smAno)}`) : null,
          podeComparar({ cargo: true }) && sal && smAno ? estatisticaPop(sal / smAno) : null),
        C.n ? h("div", { class: "estatisticas" },
          estatistica("Custo típico de um deputado", reais(C.tm), assembleiaSemVerba(uf) ? `por mês em ${ano}: só o salário; os gastos não foram lidos (mediana)` : `por mês em ${ano}: salário + verba do gabinete (mediana)`),
          C.cm ? estatistica("Verba do gabinete usada", reais(C.cm), `por mês em ${ano} (mediana)`) : null,
          C.em ? estatistica("Equipe de um gabinete", reais(C.em), `por mês em ${ano} (mediana), à parte: vai para os assessores`) : null) : null,
        a.salario_nota ? h("p", { class: avisoOuNota(a.salario_nota) }, a.salario_nota) : null,
        h("p", { class: "discreto pequeno" }, `${Object.entries(partidos).sort((x, y) => y[1] - x[1] || x[0].localeCompare(y[0])).map(([pt, n]) => `${pt} ${n}`).join(" · ")}${semPt ? ` · partido não informado ${semPt}` : ""} — ${mulheres} ${mulheres === 1 ? "mulher" : "mulheres"} de ${agora.length}. Toque num nome para ver o salário, a verba do gabinete mês a mês e para onde foi o dinheiro.`),
        listaFechada(`Ver os ${agora.length} ${depUF(uf)} no cargo`, `assembleia_${uf}`, listaPessoas(agora.map(linha))),
        sairam.length ? listaFechada(`Quem esteve no cargo desde ${fmtMes(a.inicio)} e saiu (${sairam.length})`, `assembleia_sairam_${uf}`, listaPessoas(sairam.map(linha))) : null,
        h("details", { class: "nota-dobra" }, h("summary", null, `Como a ${casaUF(uf)} publica os dados`),
          a.verba_nome ? h("p", { class: "nota" }, `Verba do gabinete: ${a.verba_nome}. ${a.verba_regra || ""}`.trim()) : null,
          (a.verba_notas || []).map((n) => h("p", { class: "nota" }, n)),
          a.equipe_nota ? h("p", { class: "nota" }, a.equipe_nota) : null,
          (a.notas || []).map((n) => h("p", { class: "nota" }, n)),
          fontesCasa(a).length ? h("p", { class: "nota" }, "Fontes: ", fontesCasa(a).map(([t, u], i) => [i ? ", " : "", h("a", { href: u, target: "_blank", rel: "noopener" }, `${t}\u00a0↗`)]), ".") : null),
        h("p", { class: "nota" }, linkIndice)));
  }
  function secTipicos() {
    const bloco = (casa, titulo) => {
      const C = colegas(casa, "2025"), sm25 = meta().salario_minimo["2025"];
      const comJetons = C.lista.filter((x) => x.r.cats.jetons).length;
      return h("article", { class: "cartao" },
        h("div", { class: "cartao__cabeca" }, h("h3", null, titulo), h("span", { class: "rotulo" }, "Mediana de 2025")),
        h("div", { class: "estatisticas estatisticas--2" },
          estatistica("Custo por mês", compacto(C.tm), `${sm(C.tm / sm25)} salários mínimos`),
          estatistica("Vai para o bolso", compacto(C.gm), `${sm(C.gm / sm25)} salários mínimos`)),
        casa === "e" ? h("div", { class: "estatisticas estatisticas--2" },
          estatistica("Gastos do cargo", compacto(C.cm), "viagens oficiais, por mês"),
          estatistica("Recebem jetons", String(comJetons), `de ${C.n} ministros em 2025, segundo o Portal`)) : h("div", { class: "estatisticas estatisticas--2" },
          estatistica("Equipe do gabinete", compacto(C.em), "por mês"),
          estatistica("Pessoas na equipe", num(C.pessoas || 0, 0), `${reais(C.porPessoa || 0)} por pessoa`)),
        casa === "s" ? h("p", { class: "nota" }, h("span", { class: "etiqueta etiqueta--estimativa" }, "estimativa"), " A equipe do Senado é estimada a partir da folha de pagamento.") : null,
        // a mediana da equipe também entra na revisão
        casa === "s" && AVISO_EQUIPE_SENADO ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null);
    };
    return h("section", { class: "bloco", id: "tipico" },
      h("p", { class: "rotulo" }, "Para começar"),
      h("h2", null, "Um parlamentar e um ministro típicos"),
      h("div", { class: "grade-cartoes grade-cartoes--3" }, bloco("d", "Deputado federal"), bloco("s", "Senador"), bloco("e", "Ministro de Estado")),
      h("p", { class: "nota" }, "Custo total: o que vai para o bolso (salário, 13º e auxílios, em valor bruto) mais os gastos do mandato pagos com dinheiro público (cota parlamentar, diárias e outros gastos). A equipe do gabinete fica à parte, porque é dinheiro que paga outras pessoas. Para os ministros, o bolso inclui os jetons de conselhos e os gastos do cargo são as viagens oficiais."),
      h("div", { class: "acoes" }, h("button", { type: "button", class: "botao", onclick: abrirGuia }, "Descobrir os meus representantes")));
  }
  // "No Brasil" na inicial: os três quadros vêm prontos do build (<meta name="dado-brasil">, feita a partir dos arquivos de dados), sem baixar municipios.json nem balanco.json
  function secBrasil() {
    let q = null;
    try { q = JSON.parse((document.querySelector('meta[name="dado-brasil"]') || {}).content || "null"); } catch { q = null; }
    if (!Array.isArray(q) || !q.length) return null;
    return h("section", { class: "bloco", id: "brasil", "aria-labelledby": "t-brasil" },
      h("p", { class: "rotulo" }, "O Brasil em números"),
      h("h2", { id: "t-brasil" }, "No Brasil"),
      h("div", { class: "grade-cartoes grade-cartoes--3" }, q.map((c) => h("article", { class: "cartao" },
        h("div", { class: "cartao__cabeca" }, h("h3", null, c.t)),
        estatistica(c.r, c.v, c.s)))),
      h("p", { class: "nota" }, "Cada número tem um período e um conceito próprios: não se somam. A equipe do gabinete da Câmara é dado publicado e entra no total dos deputados; a do Senado é estimativa e fica à parte." + (((document.querySelector('meta[name="dado-brasil-leitura"]') || {}).content) ? ` ${document.querySelector('meta[name="dado-brasil-leitura"]').content}` : "")),
      h("p", null, h("a", { class: "botao botao--leve", href: "/brasil", onclick: () => { S.origem = "inicio"; evento("abrir_brasil", { origem: "inicio" }); } }, "Ver todos os números do Brasil\u00a0→")));
  }
  // C-030: as listas por cargo e a página do governador de cada estado, abaixo do "No Brasil" (o mesmo que o gerar.mjs põe no HTML, em atalhosHTML)
  function secAtalhos() {
    const linha = (rotulo, links) => h("p", null, h("span", { class: "atalhos__rotulo" }, rotulo), " ", links.map(([t, u], i) => [i ? "\u00a0· " : null, h("a", { href: u }, t)]));
    const ufs = (GOV.e || []).map((e) => e.uf).filter((uf) => ESTADOS[uf]).sort((a, b) => ESTADOS[a].localeCompare(ESTADOS[b], "pt-BR"));
    return h("nav", { class: "atalhos", "aria-label": "Listas por cargo e por estado" },
      linha("Listas por cargo:", [["Deputados federais", "/deputados-federais"], ["Senadores", "/senadores"], ["Ministros", "/ministros"], ["Governadores", "/governadores"], ["Deputados estaduais", "/indice#assembleias"], ["Cidades por estado", "/cidades"]]),
      ufs.length ? linha("Salário do governador em cada estado:", ufs.map((uf) => [ESTADOS[uf], `/governador/${uf.toLowerCase()}`])) : null);
  }
  const METRICAS = {
    custo: { nome: "Custo por mês", nomeP: "Quanto recebe por mês", v: (r) => r.tm, cls: "barra__fill--neutra", fmt: reais },
    ganha: { nome: "Vai para o bolso por mês", v: (r) => r.gm, cls: "barra__fill--ganha", fmt: reais },
    despesas: { nome: "Gastos do mandato por mês", nomeE: "Gastos do cargo (viagens) por mês", nomeV: "Verba do gabinete usada por mês", v: (r) => r.cm, cls: "", fmt: reais, casas: ["d", "s", "e", "j", "v", "a"] },
    jetons: { nome: "Jetons por mês", v: (r) => porMes(r, "jetons"), cls: "barra__fill--ganha", fmt: reais, casas: ["e"] },
    cota: { nome: "Cota parlamentar por mês", v: (r) => porMes(r, "cota_parlamentar"), cls: "", fmt: reais, casas: ["d", "s"] },
    equipe: { nome: "Equipe do gabinete por mês", v: (r) => r.em, cls: "barra__fill--equipe", fmt: reais, casas: ["d", "s", "v+"] },
    pessoas: { nome: "Pessoas na equipe", v: (r) => r.pessoas, cls: "barra__fill--equipe", fmt: (v) => num(v, 0), casas: ["d", "s", "v+"] },
    porPessoa: { nome: "Custo por pessoa da equipe", v: (r) => r.porPessoa, cls: "barra__fill--equipe", fmt: reais, casas: ["d", "s", "v+"] },
  };
  // g: grupo ("d", "v3550308", "a35"...). "v+": só nas câmaras (e Assembleias) que publicam o custo da equipe de cada gabinete
  // grupo em que ninguém tem os gastos do mandato no período escolhido: o "custo" seria só o salário
  const semGastosNoGrupo = (g) => { const l = S.D.p.filter((q) => grupo(q) === g && resumo(q, S.rank.periodo)); return l.length > 0 && l.every((q) => gastosNaoLidos(q, S.rank.periodo)); };
  const metricaVale = (m, g) => {
    // Câmara sem verba de gabinete (Vitória) ou sem a verba na fonte que lemos (São Luís, Aracaju): a lista da verba seria só zeros e não entra; onde a
    // verba não foi lida, o "custo" seria só o salário (igual a "vai para o bolso") e também não entra, para ninguém parecer mais barato por falta de dado
    if (tipoG(g) === "v") {
      const c = infoG(g) || {};
      if (m === "despesas" && !c.verba_nome) return false;
      if (m === "custo" && !c.verba_nome && !c.sem_verba) return false;
    }
    if (m === "custo" && (tipoG(g) === "v" || tipoG(g) === "a") && semGastosNoGrupo(g)) return false;
    const cs = METRICAS[m].casas;
    if (!cs) return true;
    if (cs.includes(tipoG(g))) return true;
    return cs.includes("v+") && (tipoG(g) === "v" || tipoG(g) === "a") && !!(infoG(g) || {}).equipe_custo;
  };
  const nomeMetrica = (m, g) => { const casa = tipoG(g); return (casa === "e" && METRICAS[m].nomeE) || ((casa === "v" || casa === "a") && METRICAS[m].nomeV) || (casa === "p" && METRICAS[m].nomeP) || METRICAS[m].nome; };
  const nomeGrupo = (g) => ({ d: "deputados", s: "senadores", e: "governo" })[g] || (tipoG(g) === "v" ? `vereadores_${cidG(g)}` : tipoG(g) === "a" ? `assembleia_${(infoG(g) || {}).uf || cidG(g)}` : `prefeitura_${cidG(g)}`);
  // grupos que se escolhem por cidade (vereadores e prefeituras) ou por estado (deputados estaduais)
  const porLugar = (casa) => casa === "v" || casa === "p" || casa === "a";
  // Colegas e ranking numa seção só: filtros, posição, gráfico de pontos e os maiores/menores.
  // fora das listas de custo e de gastos: a verba que ainda não saiu e quem não tem nenhum mês de gasto ("—"): o salário sozinho não é o custo
  const semCustoNoRanking = (q, k) => foraDosGastos(q, k) || semViagem(q, k) || gastosTxt(q, k) === "—";
  // deputado federal ou senador sem salário em nenhum mês do período não exerceu o mandato (licenciado, no ministério): fora das listas e das medianas
  const semExercicio = (q, k) => semBolso(q, k) || (q.k === "d" || q.k === "s") && !(((q.per || {})[k] || resumo(q, k) || {}).mg);
  function secRanking(p, k, comoCargo, dobra) {
    const R = S.rank;
    if (!R.casa) { R.casa = p ? p.k : "d"; if (p && porLugar(p.k)) R.cid = p.cid; }
    if (!R.periodo) R.periodo = (p && k) || "2025";
    // vereadores e prefeituras: uma cidade de cada vez; deputados estaduais: um estado de cada vez
    const cidadesDo = (casa) => (casa === "v" ? cidadesCamara() : casa === "p" ? cidadesPrefeitura() : casa === "a" ? estadosAssembleia() : []);
    if (porLugar(R.casa) && !cidadesDo(R.casa).length) R.casa = "d";
    if (porLugar(R.casa) && !cidadesDo(R.casa).some((c) => c.cod === R.cid)) R.cid = cidadesDo(R.casa)[0].cod;
    const G = () => (porLugar(R.casa) ? `${R.casa}${R.cid}` : R.casa);
    const periodosOk = () => { if (![...anosGrupo(G()), "leg"].includes(R.periodo)) R.periodo = anosGrupo(G()).includes("2025") ? "2025" : anosGrupo(G())[0]; };
    periodosOk();
    if (!METRICAS[R.metrica] || !metricaVale(R.metrica, G())) R.metrica = metricaVale("custo", G()) ? "custo" : "ganha";
    const custoVale = metricaVale("custo", G()); // o período pode tirar ou devolver o "custo" da lista de métricas
    const semUF = () => R.casa === "e" || porLugar(R.casa);
    const sec = h("section", { class: "bloco", id: "ranking" });
    const corpo = h("div", { style: "display:grid;gap:12px" });
    const desenhar = () => {
      corpo.textContent = "";
      const M = METRICAS[R.metrica];
      const minimo = R.periodo === "leg" ? 6 : 3;
      const PARTES_R = { custo: ["g", "c"], ganha: ["g"], despesas: ["c"], cota: ["c"], equipe: ["e"], pessoas: ["e"] }[R.metrica] || [];
      const semMediaDaLista = (q) => { const i = parciais(q, R.periodo); return PARTES_R.some((x) => i[x] === 2); };
      const lista = S.D.p.filter((q) => grupo(q) === G() && !q.ced && (!R.uf || semUF() || q.uf === R.uf) && (!R.noCargo || q.x || (p && q.id === p.id)))
        .map((q) => { const r = resumo(q, R.periodo); return r && r.m >= minimo && !(["custo", "despesas"].includes(R.metrica) && semCustoNoRanking(q, R.periodo)) && !semExercicio(q, R.periodo) && !semMediaDaLista(q) ? { p: q, v: M.v(r) } : null; })
        .filter((x) => x && x.v > 0).sort((a, b) => b.v - a.v);
      const max = Math.max(1, ...lista.map((x) => x.v));
      const sub = (q) => (q.k === "e" ? pastaCurta(q.g) : q.k === "v" ? q.pt || "sem partido" : q.k === "a" ? q.pt || q.uf : q.k === "p" ? pastaCurtaP(q) : partidoUF(q));
      const linha = (x, pos) => h("a", { class: `rank${p && x.p.id === p.id ? " rank--eu" : ""}`, href: urlPessoa(x.p, R.periodo), onclick: () => { S.origem = "ranking"; } },
        h("span", { class: "rank__pos" }, `${pos}º`),
        h("span", { class: "rank__nome" }, x.p.n, " ", h("small", null, sub(x.p))),
        h("span", { class: "rank__valor" }, M.fmt(x.v)),
        h("span", { class: "barra__trilho" }, h("span", { class: `barra__fill ${M.cls}`, style: `width:${Math.max(0.5, (x.v / max) * 100)}%` })));
      // na página de um político, os 10 maiores e os 10 menores; na página inicial e na da cidade, 5 e 5
      const n = Math.min(p ? 10 : 5, Math.ceil(lista.length / 2));
      const topo = lista.slice(0, n), fim = lista.slice(-n).reverse();
      const eu = p ? lista.findIndex((x) => x.p.id === p.id) : -1;
      const rp = p && eu < 0 ? resumo(p, R.periodo) : null, incompleto = !!rp && semMediaDaLista(p), semContagem = !!rp && M.v(rp) === null;
      const med = mediana(lista.map((x) => x.v));
      // Câmara e Senado: até que mês vai a média da lista, quando o período passa dele
      const ateR = ((S.D.meta || {}).media_ate || {})[R.casa];
      const passa = (m) => !!m && (R.periodo === "leg" || Number(R.periodo) > Math.floor(m / 100) || Number(R.periodo) === Math.floor(m / 100) && m % 100 < 12);
      const partesR = { custo: [["g", "do que vai para o bolso"], ["c", "dos gastos"]], ganha: [["g", "do que vai para o bolso"]], despesas: [["c", "dos gastos"]], cota: [["c", "da cota"]], equipe: [["e", "da equipe"]], pessoas: [["e", "da equipe"]] }[R.metrica] || [];
      const atesR = ateR ? partesR.filter(([x]) => passa(ateR[x])).map(([x, n]) => `${n} até ${fmtMes(ateR[x])}`) : [];
      const grupoTxt = R.casa === "e" ? "no governo federal" : plural(G());
      const ptxt = R.casa === "e" ? "integrantes do governo" : grupoTxt;
      const caixa = h("div", { class: "grafico" });
      add(corpo,
        // a equipe dos senadores está em revisão: o aviso vem antes da lista, que traz nomes com esses valores
        R.casa === "s" && AVISO_EQUIPE_SENADO && ["equipe", "pessoas", "porPessoa"].includes(R.metrica) ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null,
        eu >= 0 ? h("div", { class: "estatisticas" },
          estatistica(nomeMetrica(R.metrica, G()), M.fmt(lista[eu].v), med !== null ? `Mediana: ${M.fmt(med)}` : null),
          estatistica("Posição", `${eu + 1}º`, `de ${num(lista.length)} ${grupoTxt}${R.uf && !semUF() ? ` de ${R.uf}` : ""}${R.noCargo ? ", só quem está no cargo hoje" : ""}`)) : null,
        p && eu < 0 ? h("p", { class: "discreto pequeno" }, incompleto ? `${p.n} não entra nesta lista: os meses deste período ainda estão incompletos.` : semContagem ? `${p.n} não entra nesta lista: não há a contagem de pessoas da equipe neste período.` : ["custo", "despesas"].includes(R.metrica) && naoListada(p, R.periodo) ? `${p.n} não entra nesta lista: a fonte que lemos não tem a verba deste período.` : ["custo", "despesas"].includes(R.metrica) && aEspera(p, R.periodo) ? `${p.n} não entra nesta lista: a fonte ainda não publicou a verba deste período.` : ["custo", "despesas"].includes(R.metrica) && semViagem(p, R.periodo) ? `${p.n} não entra nesta lista. ${notaViagens(p, R.periodo)}` : semBolso(p, R.periodo) ? `${p.n} não entra nesta lista. ${fraseSemBolso(p, R.periodo)}` : semExercicio(p, R.periodo) ? (((p.per || {})[R.periodo] || {}).c || ((p.per || {})[R.periodo] || {}).e
          // com verba ou equipe num mês sem salário, não dá para dizer que não exerceu
          ? `${p.n} não entra nesta lista (menos de ${minimo} meses ${R.casa === "e" || R.casa === "p" ? "no cargo" : "de mandato"} no período, valor zero ou outro grupo).` : `${p.n} não entra nesta lista: não exerceu o mandato neste período.`) : ["custo", "despesas"].includes(R.metrica) && semCustoNoRanking(p, R.periodo) ? `${p.n} não entra nesta lista: a fonte não traz gasto em nome desta pessoa neste período.` : `${p.n} não entra nesta lista (menos de ${minimo} meses ${R.casa === "e" || R.casa === "p" ? "no cargo" : "de mandato"} no período, valor zero ou outro grupo).`) : null,
        atesR.length ? h("p", { class: "discreto pequeno" }, `Média ${listaE(atesR)}. Os meses seguintes estão incompletos.`) : null,
        lista.length ? h("div", null,
          h("p", { class: "discreto pequeno", style: "margin:0 0 4px" }, `Cada ponto é um dos ${lista.length} ${ptxt} · ${nomeMetrica(R.metrica, G()).toLowerCase()} · ${nomePeriodo(R.periodo, false, G())}${R.uf && !semUF() ? ` · ${ESTADOS[R.uf]}` : ""}. Passe o mouse ou toque num ponto para ver quem é.`),
          caixa) : h("p", { class: "discreto" }, "Ninguém com dados neste filtro."),
        lista.length ? h("div", { class: "duas-colunas" },
          h("article", { class: "cartao" }, h("h3", null, "Os maiores"), h("div", { class: "rank-lista" }, topo.map((x, i) => linha(x, i + 1)))),
          h("article", { class: "cartao" }, h("h3", null, "Os menores"), h("div", { class: "rank-lista" }, fim.map((x, i) => linha(x, lista.length - i))))) : null,
        R.completo
          ? h("article", { class: "cartao" }, h("h3", null, "Lista completa"), h("div", { class: "rank-lista" }, lista.map((x, i) => linha(x, i + 1))))
          : lista.length > 2 * n ? h("div", null, h("button", { type: "button", class: "botao botao--leve", onclick: () => { R.completo = true; evento("ranking_completo", { casa: nomeGrupo(G()), metrica: R.metrica }); desenhar(); } }, `Ver a lista completa (${lista.length})`)) : null,
        // o mesmo aviso ao lado do arquivo para baixar que leva a equipe dos senadores (só na página)
        lista.length && R.casa === "s" && AVISO_EQUIPE_SENADO && ["equipe", "pessoas", "porPessoa"].includes(R.metrica) ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null,
        lista.length ? h("p", { style: "margin:0" }, h("button", { type: "button", class: "botao botao--leve", onclick: () => {
          const cab = ["posicao", "nome", "cargo", "partido_ou_grupo", "uf", "no_cargo_hoje", `${slugArq(nomeMetrica(R.metrica, G())).replace(/-/g, "_")}${M.fmt === reais ? "_reais" : ""}`, "periodo", "endereco_da_pagina"];
          const linhasCsv = lista.map((x, i) => [i + 1, x.p.n, x.p.g || "", x.p.pt || sub(x.p), x.p.uf || "", x.p.x ? "sim" : "nao", M.fmt === reais ? reais2(x.v) : x.v, nomePeriodo(R.periodo, false, G()), `${origem() || location.origin}${urlPessoa(x.p, R.periodo)}`]);
          baixarArquivo(`ranking-${slugArq(nomeGrupo(G()))}-${slugArq(R.metrica)}-${R.periodo === "leg" ? "mandato" : R.periodo}.csv`, csvTexto(cab, linhasCsv), "text/csv", "ranking");
        } }, "Baixar esta lista (CSV)")) : null,
        h("ul", { class: "lista nota" },
          R.metrica === "cota" && R.casa === "d" ? h("li", null, "O limite da cota muda por estado, de R$ 41,6 mil (DF) a R$ 58,5 mil (RR) por mês, por causa do preço das passagens.") : null,
          R.casa === "s" && ["equipe", "pessoas", "porPessoa"].includes(R.metrica) ? h("li", null, `A equipe do Senado é uma estimativa feita a partir da folha de pagamento.`) : null,
          (R.casa === "d" || R.casa === "s") && ["custo", "ganha"].includes(R.metrica) ? h("li", null, "A ajuda de custo, paga de uma vez (na posse, por exemplo), não entra no valor por mês: dividida por poucos meses, faria parecer mais caro quem teve menos meses no período. Ela aparece à parte, na página de cada pessoa.") : null,
          R.casa === "v" && S.D.p.some((q) => q.k === "v" && q.cid === R.cid && q.un) ? h("li", null, "O pagamento único (retroativos, conversão de férias), pago de uma vez, não entra no valor por mês: aparece à parte, na página de cada vereador.") : null,
          R.casa === "v" && !(infoG(G()) || {}).verba_nome ? h("li", null, (infoG(G()) || {}).sem_verba ? `${infoG(G()).sem_verba} Por isso não há ranking de verba.`
            : `${(infoG(G()) || {}).n}: gastos do mandato não publicados na fonte que lemos. O ranking mostra só o que vai para o bolso: o custo total não é calculado.`) : null,
          (R.casa === "a" || (R.casa === "v" && (infoG(G()) || {}).verba_nome)) && semGastosNoGrupo(G()) ? h("li", null, "Neste período, a fonte que lemos não traz os gastos do mandato de ninguém deste grupo: a lista mostra só o que vai para o bolso.") : null,
          R.casa === "e" ? h("li", null, "Governo federal: presidente, vice e ministros. Viagens em aviões da FAB e no avião presidencial não têm custo publicado.") : null,
          R.casa === "p" ? h("li", null, `Prefeitura ${deCid(R.cid)}: prefeito, vice, secretários municipais${R.cid === SP ? " e subprefeitos" : ""}. Só o que recebem: a Prefeitura não publica os gastos por pessoa. Servidores cedidos por outro órgão ficam de fora.`) : null,
          R.casa === "v" ? h("li", null, `Vereadores ${deCid(R.cid)}: ${(infoG(G()) || {}).subsidio_folha ? "o salário vem da folha de pagamento da Câmara" : "o salário é o mesmo para todos; o que muda é quanto cada um usa da verba do gabinete"}. Suplentes entram pelos meses em que ocuparam o gabinete. Vereadores de cidades diferentes não se comparam aqui: cada Câmara tem as suas regras.`) : null,
          R.casa === "a" ? h("li", null, `${maiuscula(plural(G()))}: ${(infoG(G()) || {}).subsidio_folha ? "o salário vem da folha de pagamento da Assembleia" : "o salário é o da lei, o mesmo para todos; o que muda é quanto cada um usa da verba do gabinete"}. Suplentes entram pelos meses em que estiveram no cargo. Deputados de estados diferentes não se comparam aqui: cada Assembleia tem as suas regras.`) : null,
          R.periodo === anoAtual() ? h("li", null, R.casa === "e" ? "Período ainda aberto: o Portal publica os salários com uns 2 meses de atraso." : "Período ainda aberto: os últimos meses ainda podem receber notas.") : null,
          h("li", null, `Só entra quem teve pelo menos ${minimo} meses ${R.casa === "e" || R.casa === "p" ? "no cargo" : "de mandato"} no período.`)));
      if (lista.length) graficoPontos(caixa, p ? p.id : null, lista.map((x) => ({ id: x.p.id, n: x.p.n, sub: sub(x.p), v: x.v })), M.fmt);
    };
    const medir = () => evento("ranking", { casa: nomeGrupo(G()), metrica: R.metrica, periodo: R.periodo === "leg" ? "mandato" : R.periodo, uf: R.uf || "todos" });
    // trocar o grupo (ou a cidade) muda os filtros: refaz só esta seção, no lugar, com os botões "Quem" no mesmo ponto
    // da tela e o foco no que foi escolhido. Antes, a página inteira era refeita e a rolagem pulava para cima.
    const trocouGrupo = (foco) => {
      R.completo = false; periodosOk(); if (!metricaVale(R.metrica, G())) R.metrica = metricaVale("custo", G()) ? "custo" : "ganha"; medir();
      const ancora = (x) => x.querySelector(".grupo-pilulas");
      const y = sec.isConnected && ancora(sec) ? ancora(sec).getBoundingClientRect().top : null;
      const novo = secRanking(p, k, comoCargo, dobra);
      sec.replaceWith(novo);
      if (y !== null) {
        const raiz = document.documentElement, antes = raiz.style.scrollBehavior;
        raiz.style.scrollBehavior = "auto";
        window.scrollBy(0, ancora(novo).getBoundingClientRect().top - y);
        raiz.style.scrollBehavior = antes;
      }
      const alvo = foco === "periodo" ? novo.querySelector("#periodo-rank") : foco === "cidade" ? novo.querySelector("#cidade-rank") : novo.querySelector('.grupo-pilulas [aria-pressed="true"]');
      if (alvo) alvo.focus({ preventScroll: true });
    };
    const filtros = h("div", { class: "filtros" },
      h("div", { class: "campo campo--quem" }, h("span", { class: "rotulo" }, "Quem"),
        pilulas([["d", estadosAssembleia().length ? "Deputados federais" : "Deputados"], ["s", "Senadores"], ["e", "Governo"], ...(estadosAssembleia().length ? [["a", "Deputados estaduais"]] : []),
          ...(cidadesCamara().length ? [["v", "Vereadores"]] : []), ...(cidadesPrefeitura().length ? [["p", "Prefeituras"]] : [])], R.casa, (v) => {
          R.casa = v;
          if (porLugar(v) && !cidadesDo(v).some((c) => c.cod === R.cid)) R.cid = cidadesDo(v)[0].cod;
          trocouGrupo("quem");
        }, "Quem", "grupo-pilulas")),
      semUF() && R.casa !== "e" ? h("div", { class: "campo" }, h("label", { for: "cidade-rank" }, R.casa === "a" ? "Estado" : "Cidade"),
        h("select", { id: "cidade-rank", onchange: (e) => { R.cid = +e.target.value; trocouGrupo("cidade"); } },
          cidadesDo(R.casa).map((c) => h("option", { value: c.cod, selected: c.cod === R.cid }, `${c.n} (${c.uf})`)))) : null,
      h("div", { class: "campo" }, h("label", { for: "metrica" }, "Comparar por"),
        h("select", { id: "metrica", onchange: (e) => { R.metrica = e.target.value; medir(); desenhar(); } },
          Object.keys(METRICAS).filter((v) => metricaVale(v, G())).map((v) => h("option", { value: v, selected: v === R.metrica }, nomeMetrica(v, G()))))),
      h("div", { class: "campo" }, h("label", { for: "periodo-rank" }, "Período"),
        h("select", { id: "periodo-rank", onchange: (e) => { R.periodo = e.target.value; if (metricaVale("custo", G()) !== custoVale) return trocouGrupo("periodo"); medir(); desenhar(); } },
          [...anosGrupo(G()), "leg"].map((v) => h("option", { value: v, selected: v === R.periodo }, nomePeriodo(v, true, G()))))),
      semUF() ? null : h("div", { class: "campo" }, h("label", { for: "uf-rank" }, "Estado"), seletorUF("uf-rank", R.uf, (v) => { R.uf = v; medir(); desenhar(); })));
    add(sec, h("p", { class: "rotulo" }, p ? "Colegas e ranking" : "Ranking"),
      h("h2", null, p ? `${p.n} comparado com os colegas${comoCargo ? `, como ${p.g.charAt(0).toLowerCase()}${p.g.slice(1)}` : ""}` : "Quem custa mais e quem custa menos"), filtros,
      h("label", { class: "pequeno discreto", style: "display:inline-flex;gap:8px;align-items:center" },
        h("input", { type: "checkbox", id: "no-cargo-rank", checked: R.noCargo, onchange: (e) => { R.noCargo = e.target.checked; desenhar(); } }), "Só quem está no cargo hoje"),
      corpo);
    desenhar();
    // numa página que só baixou o essencial, os outros grupos (Assembleias, vereadores, Prefeituras) chegam quando a seção está perto
    // de aparecer, e ela se refaz com todas as opções do "Quem" (antes de a pessoa chegar nela, na maioria das vezes)
    if (!S.completo) {
      document.addEventListener("dados-completos", () => { if (sec.isConnected) sec.replaceWith(secRanking(p, k, comoCargo, dobra)); }, { once: true });
      if (typeof IntersectionObserver !== "undefined") {
        const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); garantirTudo(); } }, { rootMargin: "1600px 0px" });
        io.observe(sec); observadores.push(io);
      }
    }
    return p ? recolherNoCelular(sec, "ranking", "Ver os colegas e o ranking") : dobra ? recolherNoCelular(sec, "ranking-aqui", dobra, true) : sec;
  }
  function secResumoGeral() {
    const Cd = colegas("d", "2025"), Cs = colegas("s", "2025");
    const texto = `*Contas do Poder*\nUm deputado federal típico custa ${reais(Cd.tm)} por mês (salário, auxílios e despesas), sem contar a equipe de ${num(Cd.pessoas || 0, 0)} pessoas no gabinete (${reais(Cd.em)} por mês). Mediana de 2025.\nUm senador típico: ${reais(Cs.tm)} por mês.\n\nQuanto custa quem te representa? ${endereco() || "Contas do Poder"}`;
    return h("section", { class: "bloco", id: "resumo" },
      h("div", { class: "resumo" },
        h("p", { class: "rotulo" }, "Resumo para compartilhar"),
        h("h2", null, "Quanto custa um parlamentar em 2025"),
        h("div", { class: "resumo__grade" },
          h("div", { class: "resumo__item" }, h("span", { class: "rotulo" }, "Deputado federal"), h("span", { class: "estatistica__valor" }, compacto(Cd.tm)), h("span", null, `por mês, sem a equipe de ${num(Cd.pessoas || 0, 0)} pessoas`)),
          h("div", { class: "resumo__item" }, h("span", { class: "rotulo" }, "Senador"), h("span", { class: "estatistica__valor" }, compacto(Cs.tm)), h("span", null, "por mês, sem a equipe"))),
        h("p", { class: "resumo__cta" }, `Quanto custa quem te representa? ${dominio()}`),
        h("p", { class: "resumo__fonte" }, "Dados oficiais: Câmara dos Deputados e Senado Federal. Mediana de 2025.")),
      h("div", { class: "compartilhar", style: "padding-inline:0" }, h("div", { class: "acoes" },
        h("a", { class: "botao botao--zap", href: `https://wa.me/?text=${encodeURIComponent(texto)}`, target: "_blank", rel: "noopener", onclick: () => evento("compartilhar", { metodo: "whatsapp", conteudo: "geral" }) }, "Mandar no WhatsApp"))));
  }

  // ================================================================== cabeçalho da página
  // Busca no cabeçalho fixo: a lupa abre um campo logo abaixo do logo, em qualquer página e em qualquer ponto da rolagem.
  let fecharBuscaTopo = () => {};
  function ligarBuscaTopo() {
    const botao = $("#abrir-busca"), painel = $("#busca-topo-caixa"), campo = $("#busca-topo"), sug = $("#sugestoes-topo");
    if (!botao || !painel || !campo || !sug) return;
    const rotulo = $(".cabecalho__buscar-texto", botao);
    const marcar = (aberto) => { painel.hidden = !aberto; botao.setAttribute("aria-expanded", String(aberto)); if (rotulo) rotulo.textContent = aberto ? "Fechar" : "Buscar"; };
    fecharBuscaTopo = () => { if (!painel.hidden) { marcar(false); campo.value = ""; sug.hidden = true; const est = $("#estados-topo"); if (est) est.hidden = false; } };
    botao.addEventListener("click", () => {
      if (!painel.hidden) { fecharBuscaTopo(); return; }
      marcar(true); campo.focus();
      evento("abrir_busca", { pagina: S.sel ? "politico" : S.gov ? "governador" : S.cidade ? "cidade" : S.extra || "inicio" });
    });
    // Esc com a lista de sugestões fechada fecha o campo (com a lista aberta, o primeiro Esc fecha só a lista)
    campo.addEventListener("keydown", (e) => { if (e.key === "Escape" && sug.hidden) { fecharBuscaTopo(); botao.focus(); } });
    // embaixo do campo: escolher o estado abre o guia já com o governador, os senadores e os deputados dele
    const estados = $("#estados-topo"), ufs = $("#ufs-topo");
    if (estados && ufs) {
      UFS.forEach((u) => ufs.append(h("button", { type: "button", title: ESTADOS[u], "aria-label": ESTADOS[u], onclick: () => { fecharBuscaTopo(); abrirGuia(u, "busca_topo"); } }, u)));
      const gov = $("#governo-topo");
      if (gov) gov.addEventListener("click", () => { fecharBuscaTopo(); abrirGuia("governo", "busca_topo"); });
      campo.addEventListener("input", () => { estados.hidden = !!campo.value.trim(); });
    }
    ligarBusca(campo, sug, (p) => { S.origem = "busca_topo"; escolher(p.id); }, null, true, "busca_topo");
  }
  // Os números da abertura (os mesmos endereços do gerar.mjs, que o Google lê): deputados e senadores, governo federal, governadores e Judiciário levam à
  // página do grupo. Deputados estaduais, vereadores e prefeituras não têm uma lista nacional: o toque abre o ranking já no grupo (abrirNumero)
  // O 8º quadro ("x": o último mês dos dados e quando foram atualizados) leva à página /atualizacao
  const ALVO_NUMERO = { d: "/deputados-federais", e: "/ministros", g: "/governadores", t: "/judiciario", a: "/#ranking", v: "/#ranking", p: "/#ranking", x: "/atualizacao" };
  const NOME_NUMERO = { d: "deputados_senadores", e: "governo", g: "governadores", t: "judiciario", a: "deputados_estaduais", v: "vereadores", p: "prefeituras", x: "atualizacao" };
  // Quando os dados foram gerados pela última vez, "DD/MM/AAAA": o publicacao/gerar.mjs põe a data mais recente entre os
  // arquivos de dados em <meta name="dados-atualizados">; sem ele (site sem o build), a data do dados.json
  function atualizadoEm() {
    const m = document.querySelector('meta[name="dados-atualizados"]');
    return m && /^\d{4}-\d{2}-\d{2}$/.test(m.content) ? dataBR(m.content) : D_atualizado();
  }
  const D_atualizado = () => String((S.D && S.D.meta && S.D.meta.atualizado) || "");
  // o ranking, já no grupo (deputados estaduais do estado escolhido ou de SP; vereadores e prefeituras de SP): refaz só a seção
  function abrirNumero(grupo) {
    if (S.sel || S.gov || S.cidade || S.extra) { navegar(ALVO_NUMERO[grupo]); return; } // os números só aparecem na página inicial
    const R = S.rank;
    if (R.casa !== grupo) {
      Object.assign(R, { casa: grupo, metrica: "custo", uf: "", completo: false });
      if (grupo === "a") { const a = assembleiaUF(S.ufLista || "SP") || assembleiaUF("SP"); if (a && a.cod) R.cid = a.cod; }
      if (grupo === "v" && camaraDe(SP)) R.cid = SP;
      if (grupo === "p" && prefeituraDe(SP)) R.cid = SP;
    }
    const sec = $("#ranking");
    if (sec) sec.replaceWith(rankingInicio());
    irPara("ranking");
  }
  // os números da abertura, em blocos sobre a faixa escura (refeitos quando os outros grupos chegam: ver garantirTudo)
  function montarChips() {
    const D = S.D;
    const chips = $("#chips-info");
    chips.textContent = "";
    // no grupo com página, o link a abre (ligarLinksInternos) e aqui só se anota o clique; no que vai ao ranking, o toque rola até ele
    const numero = (n, texto, grupo) => h("a", { class: "numero", href: ALVO_NUMERO[grupo], onclick: (ev) => {
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.button) return;
      evento("abrir_numero", { grupo: NOME_NUMERO[grupo] });
      if (ALVO_NUMERO[grupo] === "/#ranking") { ev.preventDefault(); abrirNumero(grupo); } else S.origem = "numeros";
    } }, h("strong", null, n.toLocaleString("pt-BR")), h("span", null, texto)); // 1.064
    const nVer = D.p.filter((p) => p.x && p.k === "v").length, nPref = D.p.filter((p) => p.x && p.k === "p").length;
    const nEst = D.p.filter((p) => p.x && p.k === "a").length, ests = estadosAssembleia().length;
    add(chips,
      numero(D.p.filter((p) => p.x && (p.k === "d" || p.k === "s")).length, "deputados e senadores no cargo", "d"),
      numero(D.p.filter((p) => p.x && p.k === "e").length, "no governo federal", "e"),
      GOV.e.length ? numero(GOV.e.length, "governadores", "g") : null,
      D.p.some((q) => q.k === "t") ? numero(D.p.filter((q) => q.k === "t" && q.x).length, "nos tribunais superiores, no CNJ e na PGR", "t") : null,
      ests ? numero(nEst, ests === 1 ? `deputados estaduais ${deUF(estadosAssembleia()[0].uf)}` : `deputados estaduais em ${ests} estados`, "a") : null,
      cidadesCamara().length ? numero(nVer, cidadesCamara().length === 1 ? `vereadores ${deCid(cidadesCamara()[0].cod)}` : `vereadores em ${cidadesCamara().length} capitais`, "v") : null,
      cidadesPrefeitura().length ? numero(nPref, cidadesPrefeitura().length === 1 ? "na Prefeitura" : `nas prefeituras de ${cidadesPrefeitura().length} capitais`, "p") : null,
      numero(`${MESES[mesAtual() - 1]}/${anoAtual()}`, `último mês dos dados · atualizado em ${atualizadoEm().slice(0, 5)}`, "x")); // o mesmo texto do gerar.mjs
  }
  // "O que é cada número" (/entenda): o que ainda falta (D.meta.pendencias) e os números da renda (PNAD); também mede os temas abertos. Roda quando a
  // página de /entenda está na tela (da primeira visita ou buscada por dentro do site); sem a página, não faz nada.
  function preencherEntenda() {
    const D = S.D, ent = document.getElementById("entenda");
    if (!D || !ent || ent.dataset.pronto) return;
    ent.dataset.pronto = "1";
    const pend = $("#pendencias");
    if (pend && !pend.dataset.lido) { pend.dataset.lido = "1"; (D.meta.pendencias || []).forEach((t) => pend.append(h("li", null, t))); }
    const rn = $("#renda-numeros"), R = D.meta.renda;
    if (rn && R && !rn.textContent) {
      const tri = (t) => t.replace("/", " trimestre de ");
      add(rn, `São cerca de ${num(R.pessoas / 1e6, 0)} milhões de pessoas (do ${tri(R.trimestres[R.trimestres.length - 1])} ao ${tri(R.trimestres[0])}). `,
        `Metade ganha até ${num(R.mediana_sm, 1)} salário mínimo por mês, e só 1% ganha mais que ${num(R.p99_sm, 1)} salários mínimos. `,
        h("a", { href: R.url, target: "_blank", rel: "noopener" }, "Fonte:\u00a0IBGE\u00a0↗"));
    }
    ent.addEventListener("toggle", (ev) => {
      const s = ev.target.open && ev.target.querySelector("summary");
      if (s) evento("abrir_entenda", { tema: s.textContent.trim().slice(0, 60) });
    }, true);
    if (location.hash === "#entenda-renda") { const d = document.getElementById("entenda-renda"); if (d) d.open = true; }
  }
  // Os três números da primeira tela da página inicial (C-003): o que vai para o bolso e o custo por mês de um deputado federal e de um senador
  // (mediana de 2025, a mesma conta de "Um parlamentar e um ministro típicos") e o menor e o maior salário de governador; cada um leva à conta.
  function montarTresNumeros() {
    const alvo = $("#tres-numeros");
    if (!alvo) return;
    alvo.textContent = "";
    const cartao = (href, cargo, valores, nota, quem) => h("a", { class: "tres-numero", href, onclick: () => { S.origem = "inicio"; evento("clicar_numero_topo", { cargo: quem }); } },
      h("span", { class: "tres-numero__cargo" }, cargo),
      h("div", { class: "tres-numero__valores" }, valores.map(([v, r]) => h("div", null, h("strong", null, v), h("span", null, r)))),
      h("span", { class: "tres-numero__nota" }, nota));
    for (const [casa, titulo] of [["d", "Deputado federal"], ["s", "Senador"]]) {
      const C = colegas(casa, "2025");
      if (C && C.n) add(alvo, cartao("/#tipico", titulo, [[compacto(C.gm), "vai para o bolso, por mês"], [compacto(C.tm), "custo por mês, sem a equipe do gabinete"]], "mediana de 2025, valores brutos · ver a conta", casa === "d" ? "deputado" : "senador"));
    }
    const vs = (GOV.e || []).map((e) => e.v && e.v[0]).filter((v) => v > 0);
    if (vs.length) add(alvo, cartao("/#governadores", "Governador", [[`${compacto(Math.min(...vs))} a ${compacto(Math.max(...vs))}`, "salário do cargo, por mês, nos estados"]], `${vs.length} estados · ver a lista`, "governador"));
  }
  function montarCabecalho() {
    const D = S.D;
    montarChips();
    montarTresNumeros();
    const sel = $("#estado");
    sel.replaceWith(seletorUF("estado", S.ufLista, (v) => { S.ufLista = v; if (v) evento("ver_estado", { uf: v }); listaEstado(); }, "Ver por estado"));
    ligarBusca($("#busca"), $("#sugestoes"), (p) => { S.origem = "busca"; escolher(p.id); }, null, true);
    ligarBuscaTopo();
    $("#abrir-guia").addEventListener("click", abrirGuia);
    document.querySelectorAll("[data-ir]").forEach((b) => b.addEventListener("click", () => irPara(b.dataset.ir)));
    preencherEntenda();
    // cliques em links para fora (fontes oficiais, GitHub, e-mail de contato) e temas do "Entenda" abertos
    document.addEventListener("click", (ev) => {
      const a = ev.target.closest && ev.target.closest("a[href]");
      if (!a) return;
      const href = a.getAttribute("href"), onde = a.closest("footer") ? "rodape" : (a.closest("[id]") || {}).id || "";
      if (href.startsWith("mailto:")) { evento(a.dataset.evento || "contato", { onde }); return; }
      if (!/^https?:/.test(href) || a.href.startsWith(location.origin)) return;
      let dominio = ""; try { dominio = new URL(a.href).hostname.replace(/^www\./, ""); } catch (e) { /* link estranho */ }
      if (dominio === "wa.me") return; // já medido como "compartilhar"
      evento(dominio === "github.com" ? "abrir_github" : "abrir_fonte", { dominio, onde });
    });
    $("#gerado-em").textContent = `Gerado em ${atualizadoEm()}.`;
  }
  function listaEstado() {
    const caixa = $("#lista-estado");
    caixa.textContent = "";
    if (!S.ufLista) return;
    const doEstado = S.D.p.filter((p) => p.uf === S.ufLista && p.x).sort((a, b) => a.n.localeCompare(b.n, "pt-BR"));
    const chip = (p) => h("button", { type: "button", class: "pessoa-chip", onclick: () => { S.origem = "estado"; escolher(p.id); } }, avatar(p, "p"), p.n, h("small", null, p.pt));
    const sen = doEstado.filter((p) => p.k === "s"), dep = doEstado.filter((p) => p.k === "d");
    const g = GOV.porUF[S.ufLista];
    add(caixa, h("div", { class: "lista-estado" },
      g ? h("div", { class: "lista-estado__grupo" }, h("a", { class: "pessoa-chip", href: urlGov(g.uf), onclick: () => { S.origem = "estado"; } },
        avatar({ n: g.gov.n, f: g.gov.f }, "p"), g.gov.n, h("small", null, `${tituloGov(g)} · ${reais(g.v[0])} por mês`))) : null,
      h("p", { class: "rotulo" }, `${ESTADOS[S.ufLista]}: ${sen.length} senadores e ${dep.length} deputados federais no cargo`),
      h("div", { class: "lista-estado__grupo" }, sen.map(chip)),
      h("div", { class: "lista-estado__grupo" }, dep.map(chip)),
      assembleiaUF(S.ufLista) && g ? h("p", { class: "lista-estado__mais" }, h("a", { href: `/deputados-estaduais/${S.ufLista.toLowerCase()}`, onclick: () => { S.origem = "estado"; } },
        `Os ${doEstado.filter((p) => p.k === "a").length} ${depUF(S.ufLista)} ${deUF(S.ufLista)}, um a um →`)) : null));
  }
  function navSecoes(ids, outrosNomes = {}) {
    const nomes = { "dados-abertos": "Dados abertos", atualizacao: "Atualização", balanco: "Balanço", sobre: "Sobre", imprensa: "Para a imprensa", "como-calculamos": "Como calculamos", viagens: "Viagens", atividade: "Presença e projetos", judiciario: "Judiciário", "judiciario-inicio": "Judiciário", "meses-jud": "Cada mês", assembleia: "Assembleia", indice: "Índice", "indice-como": "Como funciona", correcoes: "Correções", prefeitura: "A Prefeitura", contracheque: "Contracheque", "mes-a-mes": "Mês a mês", equipe: "Equipe", cota: "Gastos", comparar: "Comparar", tipico: "Parlamentar típico", governo: "Governo federal", governadores: "Governadores", governador: "O governador", cidade: "A Câmara", cidades: "Câmaras municipais", ranking: "Ranking", resumo: "Compartilhar", entenda: "Entenda", fontes: "Fontes" };
    const nav = $("#secoes");
    nav.textContent = "";
    ids.filter((id) => document.getElementById(id)).forEach((id) => nav.append(h("button", { type: "button", onclick: () => irPara(id) }, outrosNomes[id] || nomes[id])));
    // uma linha só em qualquer largura: o que não couber rola para o lado, com a borda esmaecida e (com mouse) uma seta no lado onde há mais
    const caixa = nav.parentElement;
    const atualizar = () => {
      const sobra = nav.scrollWidth - nav.clientWidth, esq = nav.scrollLeft > 4, dir = nav.scrollLeft < sobra - 4;
      const lados = [esq ? "esq" : "", dir ? "dir" : ""].filter(Boolean).join(" ");
      if (lados) caixa.dataset.mais = lados; else delete caixa.dataset.mais;
    };
    nav.onscroll = atualizar;
    const rolar = (sentido) => nav.scrollBy({ left: sentido * Math.max(160, nav.clientWidth * 0.7) });
    const setas = caixa.querySelectorAll(".secoes__seta");
    if (setas[0]) setas[0].onclick = () => rolar(-1);
    if (setas[1]) setas[1].onclick = () => rolar(1);
    if (!navSecoes.ligado) {
      navSecoes.ligado = true;
      window.addEventListener("resize", () => navSecoes.atualizar && navSecoes.atualizar());
    }
    navSecoes.atualizar = atualizar;
    atualizar();
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(atualizar);
  }

  // ================================================================== guia passo a passo
  // inicio: a sigla de um estado (abre direto na lista dele) ou "governo"; origem: de onde a pessoa abriu
  function abrirGuia(inicio, origem) {
    if (typeof inicio !== "string") inicio = null; // chamado direto pelo clique de um botão
    if (!S.completo) { garantirTudo().then(() => abrirGuia(inicio, origem)); return; } // o guia lista Assembleias, Câmaras e governadores
    const dlg = $("#guia"), corpo = $("#guia-corpo");
    const topo = (passo, total = 3) => h("div", { class: "guia__topo" },
      h("p", { class: "rotulo" }, `Passo ${passo} de ${total}`, h("span", { class: "progresso" }, Array.from({ length: total }, (_, i) => h("span", { class: i < passo ? "feito" : "" })))),
      h("button", { type: "button", class: "fechar", "aria-label": "Fechar", onclick: () => fechar() }, "×"));
    const fechar = () => { if (dlg.close) dlg.close(); else dlg.removeAttribute("open"); };
    const passo1 = () => {
      corpo.textContent = "";
      add(corpo, topo(1),
        h("h2", { id: "guia-titulo" }, "Quem te representa em Brasília?"),
        h("p", { class: "discreto" }, "Cada estado elege um governador, 3 senadores e de 8 a 70 deputados federais. Escolha o seu estado para ver quem são e quanto cada um ganha e custa."),
        h("p", null, h("strong", null, "Em qual estado você vota?")),
        h("div", { class: "ufs" }, UFS.map((u) => h("button", { type: "button", title: ESTADOS[u], onclick: () => passo2(u) }, u))),
        h("div", { class: "guia__outros" },
          h("p", null, h("strong", null, "Ou veja quem não depende do estado")),
          h("button", { type: "button", class: "guia__opcao", onclick: passoGoverno },
            h("span", null, h("strong", null, "Governo federal"), h("small", null, "Presidente, vice e ministros")), h("span", { "aria-hidden": "true" }, "→")),
          h("button", { type: "button", class: "guia__opcao", onclick: () => { evento("guia", { etapa: "cidades" }); fechar(); if (location.pathname === "/") irPara("cidades"); else navegar("/#cidades"); } },
            h("span", null, h("strong", null, "Câmara da sua cidade"), h("small", null, "Vereadores e quanto custa a Câmara")), h("span", { "aria-hidden": "true" }, "→"))),
        h("div", { class: "guia__rodape" }, h("button", { type: "button", class: "link-botao", onclick: () => { evento("guia", { etapa: "pulou" }); fechar(); } }, "Pular e ver o painel")));
    };
    // As listas do popup não têm rolagem própria: a única rolagem é a do popup (uma lista que rola dentro de uma janela que já rola
    // prende o dedo no celular). Cada grupo mostra os primeiros e um botão "Ver todos os N"; com o filtro preenchido, mostra todos
    // os que casam. Ao abrir um grupo, o foco vai para o primeiro nome novo. grupos(q): [[id, título, itens]]; botao(p): o botão.
    const LIMITE_GUIA = 8;
    const listaGuia = (grupos, botao) => {
      const lista = h("div", { class: "guia__lista" }), abertos = new Set();
      let consulta = "";
      const pintar = (q, foco) => {
        consulta = q || "";
        lista.textContent = "";
        let novo = null;
        for (const [id, titulo, itens] of grupos(q)) {
          if (!itens.length) continue;
          lista.append(h("p", { class: "rotulo", style: "margin-top:8px" }, `${titulo} (${itens.length})`));
          const tudo = !!q || abertos.has(id) || itens.length <= LIMITE_GUIA + 2;
          itens.slice(0, tudo ? itens.length : LIMITE_GUIA).forEach((p, i) => { const b = botao(p); lista.append(b); if (foco === id && i === LIMITE_GUIA) novo = b; });
          if (!tudo) lista.append(h("button", { type: "button", class: "guia__mais", "aria-expanded": "false", onclick: () => { abertos.add(id); pintar(consulta, id); } },
            `Ver todos os ${itens.length} (${titulo.toLowerCase()})`));
        }
        if (!lista.children.length) lista.append(h("p", { class: "discreto pequeno" }, "Ninguém encontrado."));
        if (novo) novo.focus();
      };
      return { lista, pintar };
    };
    // quem não é eleito por estado: presidente, vice e ministros (depois, outros grupos)
    const passoGoverno = () => {
      evento("guia", { etapa: "governo" });
      corpo.textContent = "";
      const ordem = { pr: 0, vp: 1, mi: 2 };
      const pessoas = S.D.p.filter((p) => p.k === "e" && p.x).sort((a, b) => ordem[a.tp] - ordem[b.tp] || a.n.localeCompare(b.n, "pt-BR"));
      const { lista, pintar } = listaGuia((q) => {
        const itens = pessoas.filter((p) => !q || buscaTexto(p).includes(semAcento(q)));
        return [["pv", "Presidente e vice", itens.filter((p) => ["pr", "vp"].includes(p.tp))], ["mi", "Ministros", itens.filter((p) => p.tp === "mi")]];
      }, (p) => h("button", { type: "button", class: "sugestao", onclick: () => { fechar(); S.origem = "guia"; escolher(p.id); } },
        avatar(p, "p"), h("span", null, p.n, h("small", null, p.g))));
      add(corpo, topo(2, 2),
        h("h2", { id: "guia-titulo" }, "Governo federal"),
        h("p", { class: "discreto" }, "Presidente, vice e ministros no cargo hoje. Toque num nome para ver quanto ganha e quanto custa."),
        avisoMinistros(),
        h("input", { type: "search", id: "guia-filtro", placeholder: "Filtrar por nome ou ministério", "aria-label": "Filtrar por nome ou ministério", autocomplete: "off", oninput: (e) => pintar(e.target.value) }),
        lista,
        h("div", { class: "guia__rodape" },
          h("button", { type: "button", class: "link-botao", onclick: passo1 }, "← Voltar"),
          h("button", { type: "button", class: "link-botao", onclick: () => { fechar(); const g = $("#lista-governo"); if (g && g.abrir) g.abrir(); irPara("governo"); } }, "Ver todos na página")));
      pintar("");
    };
    // passo 3 (opcional): a cidade, entre as 5.569. Leva à Câmara da cidade (custo, teto do salário e, onde a fonte publica, cada vereador)
    // e, nas capitais com dados, à Prefeitura; o governador e a Assembleia do estado também ficam à mão
    const passo3 = (c) => {
      evento("guia", { etapa: "cidade", cidade: c.id });
      corpo.textContent = "";
      const uf = c.uf, cam = camaraDe(c.cod), pre = prefeituraDe(c.cod), nv = cam ? S.D.p.filter((q) => q.k === "v" && q.x && q.cid === c.cod).length : 0;
      const opcao = (titulo, texto, ir) => h("button", { type: "button", class: "guia__opcao", onclick: ir },
        h("span", null, h("strong", null, titulo), h("small", null, texto)), h("span", { "aria-hidden": "true" }, "→"));
      const va = (destino) => () => { fechar(); S.origem = "guia"; navegar(destino); };
      add(corpo, topo(3),
        h("h2", { id: "guia-titulo" }, `${c.n} (${uf})`),
        h("p", { class: "discreto" }, `${num(c.pop, 0)} habitantes. Escolha o que ver:`),
        opcao(`Câmara Municipal ${deCidade(c)}`, `Quanto custa por mês, por habitante e o teto do salário do vereador${nv ? `; os ${nv} vereadores, um a um` : ""}`, va(urlCidade(c))),
        pre ? opcao(`Prefeitura ${deCidade(c)}`, "O prefeito, o vice e os secretários: quanto recebem, mês a mês", va(`${urlCidade(c)}#prefeitura`)) : null,
        GOV.porUF[uf] ? opcao(`${tituloGov(GOV.porUF[uf])} ${deUF(uf)}`, `${GOV.porUF[uf].gov.n}: o salário e a lei`, va(urlGov(uf))) : null,
        assembleiaUF(uf) && GOV.porUF[uf] ? opcao(`${maiuscula(depUF(uf))} ${deUF(uf)}`, `Os deputados estaduais, um a um`, va(`/deputados-estaduais/${uf.toLowerCase()}`)) : null,
        h("p", { class: "discreto pequeno" }, "Onde as fontes publicam, a página da cidade mostra também o prefeito, o vice e os vereadores, com o link de cada fonte."),
        h("div", { class: "guia__rodape" }, h("button", { type: "button", class: "link-botao", onclick: () => passo2(uf) }, `← Voltar a ${ESTADOS[uf]}`)));
    };
    // o campo "sua cidade", no passo 2: só as cidades do estado; a lista (dados/municipios.json) só é baixada quando a pessoa clica no campo
    const campoCidade = (uf) => {
      const caixa = h("div", { class: "guia__cidades", role: "listbox", "aria-label": `Cidades ${deUF(uf)}` });
      const pintar = (q) => {
        caixa.textContent = "";
        const t = semAcento(q || "").trim();
        if (t.length < 2 || !CID.m) return;
        const achadas = CID.m.filter((c) => c.uf === uf && semAcento(c.n).includes(t)).sort((a, b) => (semAcento(a.n).startsWith(t) ? 0 : 1) - (semAcento(b.n).startsWith(t) ? 0 : 1) || b.pop - a.pop).slice(0, 8);
        if (!achadas.length) { caixa.append(h("p", { class: "discreto pequeno" }, "Nenhuma cidade com esse nome neste estado.")); return; }
        achadas.forEach((c) => caixa.append(h("button", { type: "button", class: "sugestao", role: "option", onclick: () => passo3(c) },
          avatarCidade("p"), h("span", null, c.n, h("small", null, `${num(c.pop, 0)} habitantes`)))));
      };
      const campo = h("input", { type: "search", id: "guia-cidade", placeholder: "Digite o nome da sua cidade", "aria-label": `Procurar a sua cidade ${deUF(uf)}`, autocomplete: "off",
        oninput: (e) => { if (CID.m) pintar(e.target.value); }, onfocus: () => { carregarCidades().then(() => pintar(campo.value), () => {}); } });
      return h("div", { class: "guia__cidade" }, h("p", null, h("strong", null, "Ou escolha a sua cidade")), campo, caixa);
    };
    const passo2 = (uf) => {
      evento("guia", { etapa: "estado", uf });
      corpo.textContent = "";
      const doEstado = S.D.p.filter((p) => p.uf === uf && p.x).sort((a, b) => a.k.localeCompare(b.k) * -1 || a.n.localeCompare(b.n, "pt-BR"));
      const { lista, pintar } = listaGuia((q) => {
        const itens = doEstado.filter((p) => !q || buscaTexto(p).includes(semAcento(q)));
        return [["s", "Senadores", itens.filter((p) => p.k === "s")], ["d", "Deputados federais", itens.filter((p) => p.k === "d")]];
      }, (p) => h("button", { type: "button", class: "sugestao", onclick: () => { fechar(); S.ufLista = uf; S.origem = "guia"; escolher(p.id); } },
        avatar(p, "p"), h("span", null, p.n, h("small", null, `${p.g} · ${partidoUF(p)}`))));
      add(corpo, topo(2),
        h("h2", { id: "guia-titulo" }, `Seus representantes: ${ESTADOS[uf]}`),
        h("p", { class: "discreto" }, "Toque num nome para ver o contracheque do mandato."),
        GOV.porUF[uf] ? (() => { const g = GOV.porUF[uf]; return h("button", { type: "button", class: "guia__opcao", onclick: () => { evento("guia", { etapa: `governador_${uf}` }); fechar(); S.origem = "guia"; navegar(urlGov(uf)); } },
          h("span", null, h("strong", null, `${tituloGov(g)}: ${g.gov.n}`), h("small", null, `Salário de ${reais(g.v[0])} por mês. Veja a lei e quem governou desde 2023`)), h("span", { "aria-hidden": "true" }, "→")); })() : null,
        assembleiaUF(uf) && GOV.porUF[uf] ? h("button", { type: "button", class: "guia__opcao", onclick: () => { evento("guia", { etapa: `assembleia_${uf}` }); fechar(); S.origem = "guia"; navegar(`/deputados-estaduais/${uf.toLowerCase()}`); } },
          h("span", null, h("strong", null, `${maiuscula(depUF(uf))} ${deUF(uf)}`), h("small", null, `Os ${S.D.p.filter((q) => q.k === "a" && q.x && q.uf === uf).length} da ${uf === "DF" ? "Câmara Legislativa" : "Assembleia Legislativa"}, um a um: salário e verba do gabinete`)), h("span", { "aria-hidden": "true" }, "→")) : null,
        [...new Set([...cidadesCamara(), ...cidadesPrefeitura()].filter((c) => c.uf === uf).map((c) => c.cod))].map((cod) => {
          const c = { ...(camaraDe(cod) || prefeituraDe(cod)), cod };
          const partes = [camaraDe(cod) ? `os ${S.D.p.filter((q) => q.k === "v" && q.x && q.cid === cod).length} vereadores` : null, prefeituraDe(cod) ? "a Prefeitura" : null].filter(Boolean);
          return h("button", { type: "button", class: "guia__opcao", onclick: () => { evento("guia", { etapa: `capital_${cod}` }); fechar(); S.origem = "guia"; navegar(urlDe(`cid-${cod}`)); } },
            h("span", null, h("strong", null, `Mora ${COM_ARTIGO.has(cod) ? "no" : "em"} ${c.n}?`), h("small", null, `Veja também ${listaE(partes)} da capital, um a um`)), h("span", { "aria-hidden": "true" }, "→"));
        }),
        campoCidade(uf),
        h("input", { type: "search", id: "guia-filtro", placeholder: "Filtrar por nome ou partido", "aria-label": "Filtrar por nome ou partido", autocomplete: "off", oninput: (e) => pintar(e.target.value) }),
        lista,
        h("div", { class: "guia__rodape" },
          h("button", { type: "button", class: "link-botao", onclick: passo1 }, "← Outro estado"),
          h("button", { type: "button", class: "link-botao", onclick: () => { fechar(); S.ufLista = uf; const e = $("#estado"); if (e) e.value = uf; listaEstado(); irPara("rotulo-escolha"); } }, "Ver todos na página")));
      pintar("");
    };
    if (inicio === "governo") passoGoverno(); else if (inicio && ESTADOS[inicio]) passo2(inicio); else passo1();
    evento("guia", { etapa: "abrir", origem: typeof origem === "string" ? origem : "botao" });
    if (dlg.showModal) dlg.showModal(); else dlg.setAttribute("open", "");
  }

  // ================================================================== página
  // ------------------------------------------------------------------ endereços e navegação
  // Cada página tem o seu endereço (/guilherme-boulos, /cidade/sao-paulo-sp, /governador/sp); o "#" fica só para as
  // seções da página (#ranking). Os links internos trocam de página sem recarregar (history.pushState), e os links
  // antigos (/#dep-220639~2025, /#cid-3550308, /#gov-SP) levam para o endereço novo.
  let ultimoLocal = null; // caminho + período da página desenhada (para saber quando só o # mudou)
  function trocarEndereco(url) { history.replaceState(null, "", url); ultimoLocal = location.pathname + location.search; }
  function navegar(url) {
    fecharBuscaTopo();
    if (url === location.pathname + location.search + location.hash) { aplicarEndereco("mesma"); return; }
    history.pushState(null, "", url);
    aplicarEndereco("nova");
  }
  function escolher(id) { navegar(urlDe(id)); }
  // endereço antigo, com # (/#dep-220639~2025): troca pelo novo, sem criar uma entrada a mais no histórico
  function converterAntigo() {
    const bruto = decodeURIComponent(location.hash.slice(1));
    if (!bruto) return false;
    // as seções "O que é cada número" e "Fontes dos dados" viraram páginas (/#entenda, /#fontes, <pessoa>#entenda): os endereços antigos levam a elas
    if (bruto === "entenda" || bruto === "fontes") { history.replaceState(null, "", `/${bruto}`); return true; }
    if (bruto === "entenda-renda") { history.replaceState(null, "", "/entenda#entenda-renda"); return true; }
    const [base, per] = bruto.split("~");
    let url = null;
    if (/^gov-[a-z]{2}$/i.test(base) && GOV.porUF[base.slice(4).toUpperCase()]) url = urlGov(base.slice(4));
    else if (/^cid-\d+$/.test(base)) url = urlDe(base);
    else if (S.porId.has(base)) url = urlPessoa(S.porId.get(base), per || null);
    if (!url) return false;
    history.replaceState(null, "", url);
    return true;
  }
  // modo: "inicio" (abriu o site), "nova" (clicou num link), "mesma" (clicou no link da página em que já está),
  // "voltar" (botão voltar/avançar do navegador: quem devolve a rolagem é o navegador)
  // As páginas por cargo (/deputados-federais, /senadores, /ministros, /governadores) são HTML pronto (gerar.mjs): o app não as desenha. Os links para
  // elas (ligarLinksInternos) abrem a página de verdade; chegando nelas pelo botão voltar, a página é recarregada.
  const caminhoAtual = () => decodeURIComponent(location.pathname).replace(/^\/+|\/+$/g, "").replace(/\.html$/, "").toLowerCase();
  const paginaDeCargo = (caminho) => /^(deputados-federais|senadores|ministros|governadores|brasil|cidades(\/[a-z]{2})?)$/.test(caminho);
  let paginaDeCargoAberta = null; // o caminho da página por cargo que este documento mostra (só o # mudando, como no "Pular para o conteúdo", não recarrega)
  function aplicarEndereco(modo) {
    if (paginaDeCargo(caminhoAtual())) {
      if (modo === "inicio") { paginaDeCargoAberta = caminhoAtual(); evento("ver_cargo", { pagina: caminhoAtual() }); return; }
      if (paginaDeCargoAberta !== caminhoAtual()) location.reload(); // chegou nela pelo histórico ou por navegar(): o HTML pronto vem do servidor
      return;
    }
    paginaDeCargoAberta = null; // saiu dela por dentro do site: o app desenha a próxima página
    if (!S.completo && !rotaLeve()) {
      const app = $("#app");
      if (S.carregado) { app.textContent = ""; app.append(h("p", { class: "carregando" }, "Carregando…")); }
      garantirTudo().then(() => aplicarEndereco(modo));
      return;
    }
    if (converterAntigo() && modo === "voltar") modo = "nova";
    const secao = decodeURIComponent(location.hash.slice(1)) || null;
    if (modo === "voltar" && location.pathname + location.search === ultimoLocal) { if (secao) irPara(secao); return; } // só o # mudou
    if (VEL && modo !== "inicio") VEL.trocouDePagina(); // a velocidade da primeira página para de contar
    lerEndereco();
    ultimoLocal = location.pathname + location.search;
    // a seção do # (/nikolas-ferreira#ranking) pode só existir depois que os dados da página chegam: render() rola
    // até ela quando ela aparecer (rolarPendente)
    S.rolarPara = secao ? { id: secao, animar: modo === "mesma" } : null;
    // página nova: começa do topo (sem a abertura da página inicial, o contracheque já está lá em cima). Na primeira
    // visita, o navegador já abre no topo (ou devolve a rolagem de antes, num recarregar).
    if (!secao && (modo === "nova" || modo === "mesma")) irParaTopo();
    render();
    atualizarCanonico();
  }
  function rolarPendente() {
    const alvo = S.rolarPara;
    if (!alvo || !document.getElementById(alvo.id)) return;
    S.rolarPara = null;
    irPara(alvo.id, !alvo.animar); // numa página nova, sem animação (ver irPara)
  }
  function irParaTopo() {
    const raiz = document.documentElement, antes = raiz.style.scrollBehavior;
    raiz.style.scrollBehavior = "auto";
    window.scrollTo(0, 0);
    raiz.style.scrollBehavior = antes;
  }
  // a cidade escolhida: o ranking embaixo começa pelos vereadores dela (ou pela Prefeitura)
  function entrarNaCidade(c) {
    if (S.cidadeVista === c.id) return;
    S.cidadeVista = c.id;
    evento("ver_cidade", { cidade: c.id, origem: S.origemCidade || (S.carregado ? "navegacao" : "link") });
    if (camaraDe(c.cod)) Object.assign(S.rank, { casa: "v", cid: c.cod, periodo: "2025", uf: "", metrica: "custo", completo: false });
    else if (prefeituraDe(c.cod)) Object.assign(S.rank, { casa: "p", cid: c.cod, periodo: "2025", uf: "", metrica: "custo", completo: false });
  }
  // lê o endereço e diz qual página mostrar (S.sel, S.cidade ou S.gov; nenhum = página inicial)
  function lerEndereco() {
    const caminho = decodeURIComponent(location.pathname).replace(/^\/+|\/+$/g, "").replace(/\.html$/, "").toLowerCase();
    const q = new URLSearchParams(location.search).get("periodo");
    const per = q === "mandato" ? "leg" : q;
    S.naoAchada = false;
    const extraAntes = S.extra;
    S.extra = null;
    S.estaduais = null;
    // cidade: /cidade/sao-paulo-sp (ou /cid-3550308, quando a lista de cidades ainda não tinha chegado)
    const mc = caminho.match(/^cidade\/(.+)$/) || caminho.match(/^(cid-\d+)$/);
    if (mc) {
      S.origemCidade = S.origem || (S.carregado ? "navegacao" : "link");
      S.origem = null; S.sel = null; S.gov = null; S.cidade = mc[1];
      return;
    }
    S.cidadeVista = null;
    // páginas do site que não são de um político: /correcoes, /indice, /dados-abertos, /atualizacao, /sobre, /imprensa e /judiciario
    if (caminho === "correcoes" || caminho === "indice" || caminho === "dados-abertos" || caminho === "atualizacao" || caminho === "balanco" || caminho === "entenda" || caminho === "fontes" || caminho === "sobre" || caminho === "imprensa" || caminho === "como-calculamos" || caminho === "judiciario") {
      if (extraAntes !== caminho) evento(`ver_${caminho.replace(/-/g, "_")}`, { origem: S.origem || (S.carregado ? "navegacao" : "link") });
      S.origem = null; S.sel = null; S.cidade = null; S.gov = null; S.extra = caminho;
      return;
    }
    // os deputados estaduais de um estado: /deputados-estaduais/es (só os estados que têm a Assembleia no site)
    const me = caminho.match(/^deputados-estaduais\/([a-z]{2})$/);
    if (me && assembleiaUF(me[1].toUpperCase()) && assembleiaUF(me[1].toUpperCase()).cod) {
      const uf = me[1].toUpperCase();
      if (S.estaduais !== uf) {
        evento("ver_deputados_estaduais", { uf, origem: S.origem || (S.carregado ? "navegacao" : "link") });
        const a = assembleiaUF(uf);
        Object.assign(S.rank, { casa: "a", cid: a.cod, periodo: "2025", uf: "", metrica: "custo", completo: false });
      }
      S.origem = null; S.sel = null; S.cidade = null; S.gov = null; S.estaduais = uf;
      return;
    }
    const mg = caminho.match(/^governador\/([a-z]{2})$/);
    if (mg && GOV.porUF[mg[1].toUpperCase()]) {
      const uf = mg[1].toUpperCase();
      if (S.gov !== uf) {
        evento("ver_governador", { uf, origem: S.origem || (S.carregado ? "navegacao" : "link") });
        const a = assembleiaUF(uf);
        if (a && a.cod) Object.assign(S.rank, { casa: "a", cid: a.cod, periodo: "2025", uf: "", metrica: "custo", completo: false });
      }
      S.origem = null; S.sel = null; S.cidade = null; S.gov = uf;
      return;
    }
    S.gov = null; S.cidade = null;
    // o endereço de quem ainda não tem página (os eleitos, antes da posse) já está em enderecos.json: sem a pessoa, é "não achamos"
    const doCaminho = caminho ? END.porCaminho.get(caminho) : null;
    let id = caminho ? (doCaminho && S.porId.has(doCaminho) ? doCaminho : S.porId.has(caminho) ? caminho : null) : null;
    if (!id && caminho && END.antigos[caminho] && S.porId.has(END.antigos[caminho])) {
      id = END.antigos[caminho]; // endereço que mudou: vai para o atual
      trocarEndereco(urlPessoa(S.porId.get(id), per) + location.hash);
    }
    if (id) {
      const p = S.porId.get(id);
      if (S.sel !== id) {
        S.outro = null; S.rank.completo = false;
        Object.assign(S.rank, { casa: null, periodo: null, uf: "", metrica: "custo" });
        evento("ver_parlamentar", { parlamentar: p.n, casa: casaTxt(p), uf: p.uf, partido: p.pt || "", origem: S.origem || (S.carregado ? "navegacao" : "link") });
      }
      S.origem = null;
      S.sel = id;
      S.periodo = per && periodos(p).includes(per) ? per : periodoPadrao(p);
      return;
    }
    // página inicial (ou endereço que não existe: mostra a inicial com um aviso)
    S.sel = null;
    S.naoAchada = !!caminho;
  }
  // o endereço "oficial" da página, para o Google (as versões com ?periodo= apontam para a principal)
  function atualizarCanonico() {
    const l = $('link[rel="canonical"]');
    if (l && endereco()) l.href = `${origem()}${S.naoAchada ? "/" : location.pathname}`;
  }
  // ------------------------------------------------------------------ "Encontrou um erro?" e a lista de correções
  // No fim de cada página: primeiro, os links para conferir na fonte oficial; só se a fonte mostrar outro valor, o
  // e-mail (já com o endereço da página). O que for corrigido entra em dados/correcoes.json (editado à mão) e aparece
  // em /correcoes.
  const CONTATO = "contato@contasdopoder.com";
  const SICONFI = "https://siconfi.tesouro.gov.br/siconfi/pages/public/declaracao/declaracao_list.jsf";
  // [texto, link] das fontes oficiais de cada página
  function fontesPessoa(p) {
    const nome = { d: "Página do deputado no site da Câmara", s: "Página do senador no site do Senado", e: "Página no Portal da Transparência",
      j: "Página no Portal da Transparência", v: "Página do vereador no site da Câmara Municipal", p: "Folha de pagamento da Prefeitura",
      a: "Página do deputado no site da Assembleia Legislativa", t: `Composição: ${orgaoJ(p).n || p.org}`, g: leiG(p) ? `Fonte do salário ${deUF(p.uf)}` : `Folha de pagamento ${deUF(p.uf)}` }[p.k] || "Página oficial";
    const f = p.o ? [[nome, p.o]] : [];
    if (p.k === "t") { const o = orgaoJ(p); if (o.fonte) f.push([`Folha de pagamento: ${o.n}`, o.fonte]); if (viaDJB(o.via)) f.push(["DadosJusBr (cópia da folha oficial, licença CC BY 4.0)", "https://dadosjusbr.org"]); }
    if (p.k === "g") { const e = GOV.porUF[p.uf]; if (e && e.v && e.v[4] && e.v[4] !== p.o) f.push([`Lei ou fonte do salário ${deUF(p.uf)}`, e.v[4]]); }
    if (temViagensG(p)) f.push([`Viagens a serviço ${deUF(p.uf)}`, GOV.porUF[p.uf].vgf.u]);
    if (legisl(p)) f.push(...fontesCasa(casaDe(p)).map(([t, u]) => [`${maiuscula(t)}: ${(casaDe(p) || {}).casa || ""}`, u]));
    const par = p.k === "j" && p.j ? S.porId.get(p.j) : null; // tudo junto: a página do Congresso também
    if (par && par.o) f.push([par.k === "s" ? "Página do senador no site do Senado" : "Página do deputado no site da Câmara", par.o]);
    return f;
  }
  function fontesGov(e) {
    const a = assembleiaUF(e.uf);
    return [e.v && e.v[4] ? [`Lei ou fonte do salário ${deUF(e.uf)}`, e.v[4]] : null, e.folha && e.folha.u ? [`Folha de pagamento ${deUF(e.uf)}`, e.folha.u] : null,
      ...(a ? fontesCasa(a).map(([t, u]) => [`${maiuscula(t)}: ${a.casa}`, u]) : [])];
  }
  function fontesCidade(c) {
    const cg = cargoDe(c), ic = interiorDe(c), M = cg ? cg.meta : ic ? ic.meta : null;
    return [["Declarações das prefeituras ao Tesouro Nacional (Siconfi)", SICONFI], ...(M && M.url ? [[`${M.tribunal}: folha dos municípios`, M.url]] : [])];
  }
  // O aviso "esta página foi corrigida", no começo do bloco do erro de cada página que tem correção registrada (correcoes.json, campo `paginas`: o id do político,
  // "governador/uf" ou "cidade/<código IBGE>"). A lista de quem tem correção vem do /avisos.js: só nessas páginas o app baixa o correcoes.json. Sem a lista
  // (o avisos.js não abriu), o app baixa o correcoes.json em qualquer página e filtra: o aviso não depende dela. Se o correcoes.json não carregar, o aviso some.
  // cada pedaço é um id inteiro ou o começo comum e os finais, "ver-3304557-:390,290" (gerar.mjs, agrupar)
  const paginasCorrigidas = () => (AVISOS.correcoes || "").split(/\s+/).filter(Boolean)
    .flatMap((t) => { const i = t.indexOf(":"); return i < 0 ? [t] : t.slice(i + 1).split(",").map((fim) => t.slice(0, i) + fim); });
  function avisoCorrecoes(ref) {
    if (!ref || (AVISOS && !paginasCorrigidas().includes(ref))) return null;
    const caixa = h("div", { class: "caixa-nota correcao-aviso", id: "correcoes-desta-pagina", hidden: true });
    carregarCorrecoes().then((C) => {
      const itens = (C.c || []).filter((c) => (c.paginas || []).includes(ref)).sort((a, b) => b.data.localeCompare(a.data));
      if (!itens.length || !caixa.isConnected) return;
      caixa.hidden = false;
      add(caixa, h("p", { style: "margin:0" }, h("strong", null, itens.length === 1 ? "Esta página já foi corrigida." : `Esta página já foi corrigida ${itens.length} vezes.`), " O que estava errado e o que mudou, na ",
        h("a", { href: "/correcoes" }, "lista de correções"), ":"),
        h("ul", { class: "lista", style: "margin:6px 0 0" }, itens.map((c) => h("li", null, h("time", { datetime: c.data }, dataBR(c.data)), `: ${c.titulo}.`))));
    }, () => {});
    return caixa;
  }
  // Baixar os dados da página: o CSV é montado aqui, no navegador, a partir do que a página já carregou (nada novo no servidor).
  // Números em reais com ponto decimal e separador ","; BOM no começo para o Excel abrir os acentos.
  const csvCelula = (v) => { const t = v === null || v === undefined ? "" : String(v); return /[",\n;]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t; };
  const csvTexto = (cab, linhas) => `\ufeff${[cab, ...linhas].map((l) => l.map(csvCelula).join(",")).join("\r\n")}\r\n`;
  const reais2 = (v) => (typeof v === "number" ? v.toFixed(2) : "");
  function baixarArquivo(nome, texto, tipo, evento_) {
    const url = URL.createObjectURL(new Blob([texto], { type: `${tipo};charset=utf-8` }));
    const a = h("a", { href: url, download: nome, style: "display:none" });
    document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 4000);
    evento("baixar_csv", { arquivo: evento_ || nome });
  }
  const slugArq = (t) => String(t).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  // a cada mês da pessoa: o que vai para o bolso, os gastos do mandato, a equipe do gabinete e a fonte
  function csvPessoa(p) {
    const fonte = ((fontesPessoa(p) || []).find((f) => f && f[1]) || [])[1] || "";
    const lei = leiG(p);
    const cab = ["pessoa", "cargo", "mes", lei ? "salario_do_cargo_reais" : "vai_para_o_bolso_reais", ...(soBolso(p) ? [] : ["gastos_do_mandato_reais", "equipe_do_gabinete_reais", "pessoas_na_equipe", "parte_rateada_do_ano_reais"]), ...(mediaAte(p) ? ["parcial"] : []), "fonte"];
    const linhas = (p.t || []).filter((t) => t[1] || t[2] || t[3]).map((t) => [p.n, p.g, `${Math.floor(t[0] / 100)}-${String(t[0] % 100).padStart(2, "0")}`, reais2(t[1]),
      ...(soBolso(p) ? [] : [verbaPendente(p, t[0]) || (!t[2] && gastosTxt(p, String(Math.floor(t[0] / 100)))) ? "" : reais2(t[2]), !t[3] && !((p.per || {})[Math.floor(t[0] / 100)] || {}).me ? "" : reais2(t[3]), t[4] || "", reais2(t[5] || 0)]), ...(mediaAte(p) ? [[["g", "bolso"], ["c", "gastos"], ["e", "equipe"]].filter(([x]) => marcaParcial(p, { aaaamm: t[0] }, x)).map(([, n]) => n).join(", ")] : []), fonte]);
    return csvTexto(cab, linhas);
  }
  function blocoBaixar(p) {
    if (!p || !(p.t || []).length) return null;
    const nome = slugArq(p.n);
    return h("section", { class: "bloco", id: "baixar", "aria-labelledby": "t-baixar" },
      h("div", { class: "cartao baixar" },
        h("h2", { class: "h3", id: "t-baixar" }, "Baixar os dados desta página"),
        h("p", { class: "pequeno discreto", style: "margin:0" }, "Cada mês, em reais, como a página mostra. Livre para reutilizar (CC BY 4.0), citando “Contas do Poder” e a fonte oficial do arquivo."),
        equipeEmRevisao(p) && p.t.some((t) => t[3]) ? avisoEquipe(p) : null,
        h("div", { class: "acoes" },
          h("button", { type: "button", class: "botao botao--leve", onclick: () => baixarArquivo(`${nome}-mes-a-mes.csv`, csvPessoa(p), "text/csv", `pessoa_${p.k}`) }, "Mês a mês (CSV)"),
          p.k === "t" ? null : h("a", { class: "botao botao--leve", href: `/dados/pessoa/${encodeURIComponent(p.id)}.json`, download: `${nome}.json`, onclick: () => evento("baixar_dados", { arquivo: `pessoa_${p.k}` }) }, "Arquivo completo (JSON)"))));
  }
  function blocoErro(nome, fontes, ref) {
    const url = `${origem() || location.origin}${location.pathname}${location.search}`;
    const corpo = `Página: ${url}\n\nQual número está diferente (e de qual mês):\n\n\nO que a fonte oficial mostra (com o link):\n\n`;
    const mailto = `mailto:${CONTATO}?subject=${encodeURIComponent(`Erro no Contas do Poder: ${nome}`)}&body=${encodeURIComponent(corpo)}`;
    const links = (fontes || []).filter((f) => f && f[1]);
    return h("section", { class: "bloco", id: "erro", "aria-labelledby": "t-erro" },
      h("div", { class: "cartao erro-aviso" },
        avisoCorrecoes(ref),
        h("h2", { id: "t-erro" }, "Encontrou um erro nesta página?"),
        h("details", { class: "recolher recolher--sempre erro-aviso__passos", ontoggle: (ev) => { if (ev.target === ev.currentTarget && ev.target.open) evento("abrir_passos_erro", { pagina: nome }); } },
          h("summary", null, "Ver o que fazer"),
        h("p", null, h("strong", null, "Primeiro, confira na fonte. "),
          "Os números desta página vêm de fontes oficiais, com o link ao lado de cada bloco", links.length ? ". As principais:" : "."),
        links.length ? h("ul", { class: "erro-aviso__fontes" }, links.map(([t, u]) => h("li", null, h("a", { href: u, target: "_blank", rel: "noopener" }, `${t}\u00a0↗`)))) : null,
        h("p", { class: "discreto" }, "Como os números são feitos: ", h("a", { href: "/entenda" }, "o que é cada número"), " · ", h("a", { href: "/fontes" }, "todas as fontes"), " · ", h("a", { href: "/como-calculamos" }, "como calculamos"), "."),
        h("p", { class: "discreto" }, h("strong", null, "A fonte mostra o mesmo valor? "),
          "Então é o que o órgão publicou, e quem pode corrigir é ele: fale com a ouvidoria do órgão ou faça um pedido pela Lei de Acesso à Informação."),
        h("details", { class: "erro-aviso__email", ontoggle: (ev) => { if (ev.target.open) evento("abrir_reportar_erro", { pagina: nome }); } },
          h("summary", null, "A fonte mostra outro valor?"),
          h("p", null, "Então o erro é nosso. Escreva para ", h("a", { href: mailto, "data-evento": "reportar_erro" }, CONTATO),
            " com o link desta página, o número que está diferente e o link da fonte. Conferimos, corrigimos e registramos o que mudou na ",
            h("a", { href: "/correcoes" }, "lista de correções"), ".")))));
  }
  let correcoes = null;
  function carregarCorrecoes() {
    if (!correcoes) {
      correcoes = fetch("/dados/correcoes.json").then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); });
      correcoes.catch(() => { correcoes = null; }); // se falhar, tenta de novo na próxima vez
    }
    return correcoes;
  }
  // cada página corrigida: o id de um político ("dep-204558"), um endereço ("governador/al", "cidade/3550308": o código IBGE da cidade) ou "balanco"
  function linkCorrigido(ref) {
    const g = /^governador\/([a-z]{2})$/.exec(ref);
    if (g) return GOV.porUF[g[1].toUpperCase()] ? h("a", { href: urlGov(g[1]) }, `Governo ${deUF(g[1].toUpperCase())}`) : null;
    const cid = /^cidade\/(\d+)$/.exec(ref); // a lista das cidades só é baixada quando a /correcoes tem uma (ver o carregamento); código que não existe: sem link
    if (cid) { const c = (CID.m || []).find((x) => String(x.cod) === cid[1]); return c ? h("a", { href: urlCidade(c) }, `Câmara Municipal ${deCidade(c)} (${c.uf})`) : null; }
    if (ref === "balanco") return h("a", { href: "/balanco" }, "Balanço 2023–2026");
    const p = S.porId.get(ref);
    return p ? h("a", { href: urlDe(ref) }, p.n) : null;
  }
  function secCorrecoes(C) {
    const itens = (C.c || []).map((c, i) => ({ ...c, i })).sort((a, b) => b.data.localeCompare(a.data) || a.i - b.i);
    return h("section", { class: "bloco", id: "correcoes", "aria-labelledby": "t-correcoes" },
      h("p", { class: "rotulo" }, "Transparência do site"),
      h("h1", { id: "t-correcoes", class: "titulo-pagina" }, "Correções"),
      h("p", { class: "discreto" }, C.intro || ""),
      itens.length ? h("ol", { class: "correcoes" }, itens.map((c) => {
        const links = (c.paginas || []).map(linkCorrigido).filter(Boolean);
        return h("li", { class: "cartao correcao" },
          h("p", { class: "rotulo" }, h("time", { datetime: c.data }, dataBR(c.data)), c.aviso ? ` · avisado por ${c.aviso}` : ""),
          h("h2", { class: "h3" }, c.titulo),
          (c.texto || []).map((t) => h("p", null, t)),
          links.length ? h("p", { class: "correcao__paginas pequeno" }, `${links.length === 1 ? "Página corrigida" : `Páginas corrigidas (${links.length})`}: `,
            links.map((a, i) => [i ? ", " : "", a])) : null);
      })) : h("p", null, "Nenhuma correção até agora."),
      h("p", { class: "discreto pequeno" }, "Viu outro erro? Use o \"Encontrou um erro?\" no fim da página do político ou escreva para ",
        h("a", { href: `mailto:${CONTATO}?subject=${encodeURIComponent("Erro no Contas do Poder")}`, "data-evento": "reportar_erro" }, CONTATO), "."));
  }

  // ------------------------------------------------------------------ dados abertos: baixe tudo
  // /dados-abertos: os dados não dependem deste site. As cópias públicas e cada arquivo de dados, com o tamanho e a
  // impressão digital (SHA-256), para qualquer cópia poder ser conferida; como refazer tudo do zero. A lista vem de
  // dados/manifesto.json (publicacao/gerar.mjs: COPIAS e a descrição de cada arquivo).
  let manifestoPedido = null;
  function carregarManifesto() {
    if (!manifestoPedido) {
      manifestoPedido = lerJSON("/dados/manifesto.json");
      manifestoPedido.catch(() => { manifestoPedido = null; }); // se falhar, tenta de novo na próxima vez
    }
    return manifestoPedido;
  }
  const tamanhoArq = (b) => (b >= 1048576 ? `${num(b / 1048576, 1)} MB` : `${num(Math.max(1, Math.round(b / 1024)), 0)} KB`);
  function secDadosAbertos(M) {
    const arqs = M.arquivos || [], porEstado = arqs.filter((a) => a.arquivo.startsWith("vereadores/")), principais = arqs.filter((a) => !porEstado.includes(a));
    const quando = M.gerado_em ? dataBR(String(M.gerado_em).slice(0, 10)) : "";
    const tabela = (lista, rotulo) => rolagem(rotulo, h("table", { class: "tabela-gov tabela-dados" },
      h("thead", null, h("tr", null, h("th", null, "Arquivo e impressão digital (SHA-256)"), h("th", { class: "num" }, "Tamanho"))),
      h("tbody", null, lista.map((a) => h("tr", null,
        h("td", null, h("a", { href: `/dados/${a.arquivo}`, download: "", onclick: () => evento("baixar_dados", { arquivo: a.arquivo }) }, a.arquivo),
          a.descricao ? h("small", { class: "tabela-gov__obs" }, a.descricao) : null, h("span", { class: "hash" }, a.sha256)),
        h("td", { class: "num" }, tamanhoArq(a.bytes)))))));
    const cmd = (texto) => h("code", null, texto);
    return h("section", { class: "bloco", id: "dados-abertos", "aria-labelledby": "t-dados" },
      h("p", { class: "rotulo" }, "Transparência do site"),
      h("h1", { id: "t-dados", class: "titulo-pagina" }, "Dados abertos: baixe tudo"),
      h("p", { class: "lide" }, "Este site é uma forma de ler dados que já são públicos. Os dados, os robôs que os coletam e o código do site têm cópias públicas e verificáveis fora daqui. Qualquer pessoa pode baixar tudo, conferir com as fontes oficiais e publicar de novo. Se este endereço sair do ar, os dados continuam disponíveis."),
      h("h2", { class: "h3" }, "Onde estão as cópias"),
      h("ul", { class: "copias" }, (M.copias || []).map((c) => h("li", null, h("a", { href: c.url, target: "_blank", rel: "noopener" }, `${c.nome} ↗`), " ", h("span", null, c.texto)))),
      h("h2", { class: "h3" }, "Os arquivos de dados"),
      h("p", { class: "discreto" }, `Os mesmos arquivos que o site usa, em JSON (o balanço também em CSV, para planilha)${quando ? `, na versão de ${quando}` : ""}. Embaixo de cada um, a impressão digital (SHA-256): uma sequência que muda se qualquer letra do arquivo mudar.`),
      AVISO_EQUIPE_SENADO ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null,
      tabela(principais, "Arquivos de dados"),
      porEstado.length ? h("details", { class: "tabela" }, h("summary", null, `Vereadores eleitos em 2024, um arquivo por estado (${porEstado.length})`), tabela(porEstado, "Vereadores eleitos, por estado")) : null,
      h("p", { class: "nota" }, "A lista, com a data e as impressões digitais: ", h("a", { href: "/dados/manifesto.json", download: "", onclick: () => evento("baixar_dados", { arquivo: "manifesto.json" }) }, "manifesto.json"), "."),
      h("p", { class: "nota" }, "Até que mês vão os dados de cada fonte e quando foram lidos pela última vez: ", h("a", { href: "/atualizacao" }, "atualização dos dados"), ". O que o site é, a privacidade e como pedir uma correção: ", h("a", { href: "/sobre" }, "sobre e privacidade"), "."),
      h("h2", { class: "h3" }, "Como conferir uma cópia"),
      h("p", null, "Baixou um destes arquivos de outro lugar? Calcule a impressão digital dele e compare com a desta página, da mesma data. Se for igual, o arquivo é idêntico."),
      h("ul", { class: "lista" },
        h("li", null, "Linux: ", cmd("sha256sum dados.json")),
        h("li", null, "Mac: ", cmd("shasum -a 256 dados.json")),
        h("li", null, "Windows (PowerShell): ", cmd("Get-FileHash dados.json"))),
      h("p", { class: "nota" }, "Os arquivos mudam a cada atualização (toda semana, e uma vez por mês para as fontes que só abrem do Brasil). As versões anteriores ficam no histórico do GitHub, com a data de cada mudança."),
      h("h2", { class: "h3" }, "Como refazer tudo do zero"),
      h("p", null, "Os robôs leem de novo as fontes oficiais, e o resultado pode ser comparado com o deste site:"),
      h("pre", { class: "codigo" }, "git clone https://github.com/jflaloux/contas-do-poder\ncd contas-do-poder\npip3 install -r requirements.txt\npython3 coletar.py tudo\nnode publicacao/gerar.mjs"),
      h("p", { class: "nota" }, "Os robôs só leem o que cada órgão publica para qualquer pessoa: não contornam CAPTCHA, login nem bloqueio e não seguem o robots.txt (uma convenção, não uma lei), mas se identificam, fazem pausas entre os pedidos, leem cada página no máximo uma vez por semana e param se o órgão pedir; e nunca guardam o CPF. Cada número do site traz o link da fonte oficial."),
      h("h2", { class: "h3" }, "Licenças"),
      h("p", null, "O código (o site e os robôs) é livre, sob a licença MIT. Os dados podem ser reutilizados sob a licença ",
        h("a", { href: "https://creativecommons.org/licenses/by/4.0/deed.pt-br", target: "_blank", rel: "noopener" }, "CC BY 4.0 ↗"), ", citando \"Contas do Poder\" e as fontes originais."));
  }

  // ------------------------------------------------------------------ sobre e privacidade, para a imprensa
  // /sobre: o que é o site, os dados das pessoas, a privacidade (Google Analytics), correção e retirada, contato. O texto
  // está em site/sobre.json (uma fonte só: o publicacao/gerar.mjs faz com ele a página pronta em HTML). Dentro do texto, só
  // existe um recurso: [texto](endereço), para links. O texto é conferido pelo Jean-François antes de ir ao ar.
  // /imprensa: o mesmo formato, em site/imprensa.json (o que é o site, o método em poucas linhas, licença e como citar, contato).
  const textosPedidos = {};
  function carregarTexto(nome) {
    if (!textosPedidos[nome]) {
      textosPedidos[nome] = lerJSON(`/${nome}.json`);
      textosPedidos[nome].catch(() => { textosPedidos[nome] = null; }); // se falhar, tenta de novo na próxima vez
    }
    return textosPedidos[nome];
  }
  const carregarSobre = () => carregarTexto("sobre");
  // **negrito** e [texto](endereço): os dois recursos que o texto das páginas aceita
  function textoComLinks(txt) {
    const partes = [], re = /\[([^\]]+)\]\(([^)\s]+)\)|\*\*([^*]+)\*\*/g;
    let i = 0, m;
    while ((m = re.exec(txt))) {
      if (m.index > i) partes.push(txt.slice(i, m.index));
      if (m[3] !== undefined) { partes.push(h("strong", null, m[3])); i = m.index + m[0].length; continue; }
      const fora = /^https?:/.test(m[2]);
      partes.push(h("a", fora ? { href: m[2], target: "_blank", rel: "noopener" } : { href: m[2] }, fora ? `${m[1]}\u00a0↗` : m[1]));
      i = m.index + m[0].length;
    }
    if (i < txt.length) partes.push(txt.slice(i));
    return partes;
  }
  function secSobre(SB, id = "sobre") {
    return h("section", { class: "bloco", id, "aria-labelledby": `t-${id}` },
      h("p", { class: "rotulo" }, "Transparência do site"),
      h("h1", { id: `t-${id}`, class: "titulo-pagina" }, SB.titulo),
      h("p", { class: "lide" }, SB.lide),
      (SB.blocos || []).map((b) => [
        h("h2", { class: "h3", id: b.id }, b.h),
        (b.c || []).map((x) => x.ul ? h("ul", { class: "lista" }, x.ul.map((li) => h("li", null, textoComLinks(li)))) : h("p", null, textoComLinks(x.p))),
      ]),
      SB.atualizado ? h("p", { class: "nota" }, `Atualizado em ${SB.atualizado}.`) : null);
  }

  // ------------------------------------------------------------------ atualização dos dados
  // /atualizacao: para cada fonte do site, até que mês vão os dados e se a última leitura deu certo. Os dados vêm de
  // dados/situacao.json (refeito pelo robô no fim de cada rodada); a frase de cada situação já vem pronta do arquivo.
  // publicacao/gerar.mjs faz a mesma página em HTML, para quem não roda JavaScript.
  let situacaoPedida = null;
  function carregarSituacao() {
    if (!situacaoPedida) {
      situacaoPedida = lerJSON("/dados/situacao.json");
      situacaoPedida.catch(() => { situacaoPedida = null; }); // se falhar, tenta de novo na próxima vez
    }
    return situacaoPedida;
  }
  // O que mudou na rodada (situacao.json, chave "rodada", feita pelo dados no fim de cada rodada semanal): fontes que passaram a ter
  // problema, que voltaram e que continuam com problema, comparadas com a rodada anterior. O atraso da própria fonte não conta como
  // problema. Sem a chave, ou na primeira rodada ("anterior" nulo, listas vazias), não há bloco. Cada nome leva à linha da fonte na
  // lista abaixo (id "fonte-<id>"). O mesmo texto está no gerar.mjs (página pronta).
  const idFonte = (id) => `fonte-${String(id).replace(/[^A-Za-z0-9]+/g, "-")}`;
  function blocoRodada(SIT) {
    const R = SIT.rodada;
    if (!R || !R.anterior || !R.semana) return null;
    const porId = new Map((SIT.fontes || []).map((f) => [f.id, f]));
    const juntar = (ids) => {
      const fs = (ids || []).map((id) => [id, porId.get(id)]);
      return fs.flatMap(([id, f], i) => [f ? h("a", { href: `#${idFonte(id)}` }, f.nome) : id, i === fs.length - 2 ? " e " : i < fs.length - 2 ? ", " : ""]);
    };
    const clausula = (ids, zero, um, varios) => { const n = (ids || []).length; return h("li", null, n === 0 ? zero : [n === 1 ? um : `${n} ${varios}`, " (", juntar(ids), ")"]); };
    const quando = `Rodada de ${dataBR(R.semana)}`, ant = dataBR(R.anterior);
    const mudou = (R.quebrou || []).length + (R.voltou || []).length + (R.continua || []).length;
    return h("div", { class: "rodada", id: "rodada" },
      h("h2", { class: "h3" }, "O que mudou nesta rodada"),
      mudou === 0 ? h("p", { style: "margin:0" }, `${quando}: nenhuma mudança desde a de ${ant}.`)
        : [h("p", { style: "margin:0" }, `${quando}, comparada com a de ${ant}:`),
          h("ul", { class: "lista" },
            clausula(R.quebrou, "nenhuma fonte passou a ter problema", "1 fonte passou a ter problema", "fontes passaram a ter problema"),
            clausula(R.voltou, "nenhuma voltou", "1 voltou", "voltaram"),
            clausula(R.continua, "nenhuma continua com problema", "1 continua com problema", "continuam com problema"))],
      h("p", { class: "discreto pequeno", style: "margin:0" }, "Problema é a coleta que falhou ou dados atrasados sem motivo conhecido. O atraso da própria fonte e as fontes congeladas não contam."));
  }
  function secAtualizacao(SIT) {
    const fontes = SIT.fontes || [], sit = SIT.situacoes || {}, ordem = Object.keys(sit);
    const conta = {};
    fontes.forEach((f) => { conta[f.situacao] = (conta[f.situacao] || 0) + 1; });
    const quando = SIT.gerado_em ? dataBR(String(SIT.gerado_em).slice(0, 10)) : "";
    const fechado = SIT.ultimo_mes_fechado ? fmtMes(SIT.ultimo_mes_fechado) : "";
    // "Congelada" é um estado conhecido, não uma falha: sem cor de alerta (cinza)
    const etiqueta = (f) => h("span", { class: f.situacao === "em_dia" ? "etiqueta" : f.situacao === "congelada" ? "etiqueta etiqueta--fora" : "etiqueta etiqueta--estimativa" }, sit[f.situacao] || f.situacao);
    // a frase pronta começa, às vezes, com o próprio rótulo ("Atraso da própria fonte: ..."): ao lado do rótulo, só o motivo
    const motivo = (f) => { const r = `${sit[f.situacao] || ""}: `, t = f.texto || ""; const m = t.startsWith(r) ? t.slice(r.length) : t; return m.charAt(0).toUpperCase() + m.slice(1); };
    const linha = (f, ancora) => h("tr", { id: ancora ? idFonte(f.id) : null },
      h("td", null, h("a", { href: f.url, target: "_blank", rel: "noopener" }, `${f.nome}\u00a0↗`),
        f.via ? h("small", { class: "tabela-gov__obs" }, `Dados pelo ${f.via}${viaDJB(f.via) ? " (CC BY 4.0)" : ""}`) : null),
      h("td", { "data-rotulo": "Dados até" }, f.ultimo_mes ? fmtMes(f.ultimo_mes) : "—"),
      h("td", { "data-rotulo": "Última coleta" }, f.ultima_coleta ? dataBR(f.ultima_coleta) : "—"),
      h("td", { "data-rotulo": "Situação" }, etiqueta(f), f.situacao !== "em_dia" && f.texto ? h("small", { class: "tabela-gov__obs" }, motivo(f)) : null));
    const tabela = (nome, lista, ancora) => h("table", { class: "tabela-atualizacao" },
      h("caption", { class: "visualmente-oculto" }, nome),
      h("thead", null, h("tr", null, h("th", null, "Fonte"), h("th", null, "Dados até"), h("th", null, "Última coleta"), h("th", null, "Situação"))),
      h("tbody", null, lista.map((f) => linha(f, ancora))));
    const fora = fontes.filter((f) => f.situacao !== "em_dia");
    return h("section", { class: "bloco", id: "atualizacao", "aria-labelledby": "t-atualizacao" },
      h("p", { class: "rotulo" }, "Transparência do site"),
      h("h1", { id: "t-atualizacao", class: "titulo-pagina" }, "Atualização dos dados"),
      h("p", { class: "lide" }, "Cada órgão publica os dados no seu ritmo. Aqui está, fonte por fonte, até que mês vão os números do site e quando foram lidos pela última vez."),
      h("div", { class: "estatisticas" }, ordem.filter((s) => conta[s]).map((s) => estatistica(sit[s], String(conta[s]), conta[s] === 1 ? "fonte" : "fontes"))),
      h("p", { class: "discreto pequeno" }, [quando ? `Lista refeita em ${quando}.` : null, fechado ? `O último mês fechado é ${fechado}.` : null].filter(Boolean).join(" ")),
      blocoRodada(SIT),
      fora.length ? [h("h2", { class: "h3" }, "Fontes que não estão em dia"), h("p", { class: "discreto" }, "Cada uma também aparece no grupo dela, mais abaixo."), tabela("Tabela das fontes que não estão em dia: dados até, última coleta e situação", fora)] : null,
      (SIT.grupos || []).map((g) => {
        const lista = fontes.filter((f) => f.grupo === g.id);
        return lista.length ? [h("h2", { class: "h3" }, `${g.nome} (${lista.length})`), tabela(g.nome, lista, true)] : null; // a linha com id só nos grupos (na lista dos que não estão em dia, a fonte se repete)
      }),
      h("h2", { class: "h3" }, "Como ler esta página"),
      h("ul", { class: "lista" },
        h("li", null, h("strong", null, "Dados até: "), "o último mês com dados no site."),
        h("li", null, h("strong", null, "Última coleta: "), "o dia da última leitura da fonte que deu certo. O traço (—) quer dizer que ainda não há registro dessa leitura."),
        h("li", null, h("strong", null, `${sit.em_dia || "Em dia"}: `), `os dados vão até menos de 3 meses antes do último mês fechado${fechado ? ` (${fechado})` : ""}. Várias fontes publicam cada mês com 1 ou 2 meses de atraso, e isso conta como em dia.`),
        h("li", null, h("strong", null, `${sit.atraso_fonte || "Atraso da própria fonte"}: `), "o órgão publica com atraso ou deixou de mostrar o dado; o motivo está ao lado."),
        h("li", null, h("strong", null, `${sit.lista_antiga || "Lista oficial antiga"}: `), "a coleta deu certo, mas a lista de quem está em exercício que o órgão publica não abriu; o site usa a última lista lida, e as datas estão ao lado."),
        h("li", null, h("strong", null, `${sit.congelada || "Congelada"}: `), "a fonte parou de publicar o que o site mostra, ou a coleta dela está parada. O site fica com o último dado publicado; o motivo e o que vale para aquela fonte estão ao lado."),
        h("li", null, h("strong", null, `${sit.atrasada || "Atrasada"}: `), "os dados vão até 3 meses ou mais antes do último mês fechado, sem motivo conhecido."),
        h("li", null, h("strong", null, `${sit.falhou || "A coleta falhou"}: `), "a última leitura da fonte não deu certo; o site mostra os últimos dados obtidos.")),
      h("p", { class: "nota" }, "Os robôs leem de novo as fontes que abrem de fora do Brasil toda semana e as que só abrem do Brasil uma vez por mês; a fonte congelada segue a frase própria dela na lista. Esta lista em JSON, para quem quiser conferir ou reaproveitar: ",
        h("a", { href: "/dados/situacao.json", download: "", onclick: () => evento("baixar_dados", { arquivo: "situacao.json" }) }, "situacao.json"),
        ". Os arquivos de dados e as cópias públicas estão em ", h("a", { href: "/dados-abertos" }, "dados abertos"), "."));
  }

  // ------------------------------------------------------------------ balanço do mandato
  // /balanco (dados/balanco.json, feito pelo robô na etapa "site"): para cada deputado federal e senador que exerceu mandato desde
  // 1º/2/2023, o que recebeu, a cota, os outros gastos, a equipe, o total e a média por mês; a mediana e a soma por estado. Cada casa
  // à parte (nunca Câmara × Senado), padrão de ordem pela MÉDIA por mês (quem ficou pouco tempo no cargo não vai para o alto nem para o fim
  // das listas), sem nada por partido. A equipe do Senado é estimativa. O mesmo texto das ressalvas está no gerar.mjs (página pronta).
  let balancoPedido = null;
  function carregarBalanco() {
    if (!balancoPedido) {
      balancoPedido = lerJSON("/dados/balanco.json");
      balancoPedido.catch(() => { balancoPedido = null; }); // se falhar, tenta de novo na próxima vez
    }
    return balancoPedido;
  }
  const BAL_CASA = { d: "Câmara dos Deputados", s: "Senado Federal" };
  const BAL_CARGO = { d: "Deputado federal", s: "Senador" };
  const BAL_PARTE = { r: "recebeu", c: "cota", o: "outros gastos", e: "equipe" };
  // meses: duas casas abaixo de 1 mês (nunca "0,0"), uma casa só se houver fração, singular abaixo de 2; o mesmo formato em todo lugar
  const balNum = (n) => { const r = Math.round(n * 10) / 10; return n < 1 ? num(Math.round(n * 100) / 100, 2) : num(r, r % 1 ? 1 : 0); };
  const balMeses = (n) => `${balNum(n)} ${n < 2 ? "mês" : "meses"}`;
  // cargo no feminino quando é o caso: o campo g do perfil (dados.json); sem ele, o masculino
  const balCargoDe = (b) => { const q = S.porId.get(b.id); return (q && q.g) || BAL_CARGO[b.k]; };
  // partes com menos de 3 meses (m3 do arquivo, ou contadas aqui): quem tem alguma fica fora das comparações
  const balPartesCurtas = (b, min) => (b.m3 && b.m3.length ? b.m3 : (b.k === "s" ? ["r", "c", "o"] : ["r", "c", "o", "e"]).filter((c) => b[c].n > 0 && b[c].n < min));
  const balAviso = (b, min) => { if (balElegivel(b, min) && b.mc >= min) return null; const cs = balPartesCurtas(b, min); return `Menos de ${min} meses em ${cs.length ? listaE(cs.map((c) => BAL_PARTE[c])) : "uma parte do total"}: fica fora das comparações`; };
  // ajuda de custo: negativa = devolução; maior que o total recebido = não dá para dizer que o total a inclui
  const balAjuda = (b) => (!b.u ? null : b.u < 0 ? `devolveu ${reais(-b.u)} de ajuda de custo` : b.u > b.r.t ? `inclui ${reais(b.u)} de ajuda de custo e acertos negativos lançados pela fonte` : `inclui ${reais(b.u)} de ajuda de custo, fora da média`);
  const balReais = (v) => (v === null || v === undefined ? "—" : reais(v));
  const balUltimoMes = (B) => Math.max(...Object.values(B.meta.faixas).flatMap((f) => Object.values(f).map((x) => x[1])));
  // "recebeu, cota e outros gastos até out/2026; equipe até jul/2026" (a faixa de cada parte, do arquivo, nunca fixa)
  function balFaixasTexto(B, k) {
    const f = B.meta.faixas[k], grupos = new Map();
    for (const c of ["r", "c", "o", "e"]) grupos.set(f[c][1], [...(grupos.get(f[c][1]) || []), BAL_PARTE[c]]);
    return [...grupos].sort((a, b) => b[0] - a[0]).map(([m, nomes]) => `${listaE(nomes)} até ${fmtMes(m)}`).join("; ");
  }
  // meses dentro da faixa que a fonte não publicou (fora das médias), do arquivo
  const balLacunas = (B) => Object.entries(B.meta.lacunas || {}).flatMap(([k, partes]) => Object.entries(partes).map(([c, ms]) => ` ${k === "d" ? "Câmara" : "Senado"}, ${BAL_PARTE[c]}: ${listaE(ms.map(fmtMes))} não ${ms.length === 1 ? "foi publicado" : "foram publicados"} pela fonte e ${ms.length === 1 ? "fica" : "ficam"} fora das médias.`)).join("");
  const balMinimo = (B) => B.meta.meses_minimos_mediana || 3;
  // % do limite da cota: o período da conta (meta.limite_ate, AAAAMM) aparece uma vez por bloco. Quantos passam de 100% e a ordem pela % só existem
  // quando o arquivo traz meta.acima_100
  const balLimite = (B) => (B.meta.limite_ate ? `fev/2023 a ${fmtMes(B.meta.limite_ate)}` : "");
  const comPeriodo = (B) => (balLimite(B) ? `, ${balLimite(B)}` : "");
  // deputado sem a % (c.p): menos de meta.meses_minimos_mediana meses no cargo no período da conta
  const semPctDep = (B) => (B.meta.limite_ate ? `sem % do limite: menos de ${balMinimo(B)} meses no cargo de ${balLimite(B)}` : "sem % do limite no período");
  const semPct = (B, b) => (b.k === "s" ? "sem % do limite no Senado" : semPctDep(B));
  const pctPessoa = (B, b) => (b.c.p !== undefined ? `${num(b.c.p, 1)}% do limite${B.meta.limite_ate ? `, até ${fmtMes(B.meta.limite_ate)}` : ""}` : semPct(B, b));
  // a explicação da % acima de 100% (a mesma no gerar.mjs), com o link do Ato quando o arquivo traz a fonte
  const EXPLICA_LIMITE = "O limite é o valor-base do estado. A regra da Câmara paga, além dele, até quatro trechos aéreos por mês entre Brasília e o estado, um adicional para cargos como líder, vice-líder e presidente ou vice-presidente de comissão, e as missões do Parlasul; o que passar do saldo do ano é descontado do salário (Ato da Mesa nº 43/2009). Por isso a % pode passar de 100%. Ela é do período todo, não de um ano, e a fonte não diz o motivo em cada caso.";
  function explicaLimite(B) {
    const ato = (B.meta.fontes || []).find((x) => /atodamesa-43-/.test(x.url)), nome = "Ato da Mesa nº 43/2009";
    const minimo = ` Quem tem menos de ${balMinimo(B)} meses no cargo nesse período fica sem a %.`;
    if (!ato) return [EXPLICA_LIMITE + minimo];
    const [antes, depois] = EXPLICA_LIMITE.split(nome);
    return [antes, h("a", { href: ato.url, target: "_blank", rel: "noopener" }, `${nome}\u00a0↗`), depois + minimo];
  }
  // o número de quem passa de 100% e a ordem pela % só valem com um número no arquivo (um texto serve só à página aberta antes da troca)
  const temAcima = (B) => typeof B.meta.acima_100 === "number";
  // as médias podem parar antes do total (meta.faixas_media): "a cota e outros gastos até ago/2026"
  function balMediasAte(B, k) {
    const fm = (B.meta.faixas_media || {})[k], f = B.meta.faixas[k], grupos = new Map();
    if (!fm) return "";
    for (const c of ["r", "c", "o", "e"]) if (fm[c] && f[c] && fm[c][1] < f[c][1]) grupos.set(fm[c][1], [...(grupos.get(fm[c][1]) || []), BAL_PARTE[c]]);
    return [...grupos].sort((a, b) => b[0] - a[0]).map(([m, nomes]) => `${listaE(nomes)} até ${fmtMes(m)}`).join("; ");
  }
  const balNotaMedias = (B) => {
    const d = balMediasAte(B, "d"), s = balMediasAte(B, "s");
    return d || s ? `As médias por mês param antes do total: ${[d ? `na Câmara, ${d}` : "", s ? `no Senado, ${s}` : ""].filter(Boolean).join("; ")}. Os meses seguintes estão em fechamento: entram no total e ficam fora da média.` : "";
  };
  // total sem a equipe (o do Senado: a equipe é estimativa e fica à parte). Os campos novos do arquivo, se existirem (t.ms, t.ts, t.ok); senão, contas locais
  const balSemEq = (b) => (b.t && b.t.ms !== undefined ? b.t.ms : (b.r.m || 0) + (b.c.m || 0) + (b.o.m || 0));
  const balSemEqTotal = (b) => (b.t && b.t.ts !== undefined ? b.t.ts : b.r.t + b.c.t + b.o.t);
  const balTotalM = (b) => { const v = b.mc < 1 || b.r.n < 1 ? null : b.k === "s" ? balSemEq(b) : b.t.m; return v === undefined ? null : v; };
  const balSemMedia = (b) => (b.mc < 1 ? "menos de 1 mês no cargo, sem média" : "falta a média de alguma parte, sem média do total"); // divisor menor que 1 mês: sem média
  const balTotalT = (b) => (b.k === "s" ? balSemEqTotal(b) : b.t.t);
  const balMedia = (parte) => (parte.m === null || parte.m === undefined || parte.n < 1 || parte.m < 0 ? null : parte.m); // média negativa (devolução lançada pela fonte): só o total
  // elegível para a ordem pelo total: nenhuma parte que forma o total com menos de 3 meses (no Senado, sem a equipe)
  const balElegivel = (b, min) => (b.t && b.t.ok !== undefined ? !!b.t.ok : (b.k === "s" ? ["r", "c", "o"] : ["r", "c", "o", "e"]).every((c) => !(b[c].n > 0) || b[c].n >= min));
  // a nota do calendário: os valores mudaram no período, e a média por mês favorece quem entrou depois
  function balNotaCalendario(B) {
    const t = B.meta.teto_verba_gabinete, ev = (x) => (typeof x === "number" ? fmtMes(x) : String(x).slice(0, 7).split("-").reverse().join("/"));
    const nums = Array.isArray(t) && t.length > 1 ? ` O valor disponível da verba de gabinete da Câmara (estimado pela página de cada deputado; não achamos o ato da Mesa com os valores) foi de ${reais(t[0].valor)} (${ev(t[0].desde)}) para ${reais(t[t.length - 1].valor)} (${ev(t[t.length - 1].desde)}).` : "";
    return `A média por mês favorece quem entrou depois dos reajustes: o subsídio, o limite da cota e o valor disponível da verba de gabinete mudaram no período.${nums} Quem esteve no cargo só nos meses mais recentes tende a ter média maior.`;
  }
  // as ressalvas que vêm antes dos números (as 15 frases completas ficam em "Como ler", mais abaixo)
  function balPontos(B) {
    const f = B.meta.faixas, acima = temAcima(B) ? B.meta.acima_100 : undefined;
    return [
      `Dados parciais: vão até o último mês que cada fonte publicou. Câmara: ${balFaixasTexto(B, "d")}. Senado: ${balFaixasTexto(B, "s")}.${f.d.e[1] < f.d.r[1] ? " A verba de gabinete da Câmara (a equipe) é publicada com atraso." : ""}${balLacunas(B)}`,
      `Base de ${B.meta.atualizado}, com as correções de 09 e 10/11/2026. O balanço é refeito a cada rodada; está prevista uma atualização em fev/2027, com o fim do mandato dos deputados, e os meses que as fontes publicam com atraso entram depois.`,
      ...(balNotaMedias(B) ? [balNotaMedias(B)] : []),
      "Valores brutos, como as fontes publicam: sem imposto de renda, previdência nem valor líquido.",
      `Compare com cuidado a média por mês: quem ficou menos tempo no cargo (um suplente, por exemplo) acumula menos no total, e a média favorece quem entrou depois dos reajustes. Cada média diz por quantos meses foi dividida; com menos de ${balMinimo(B)} meses numa parte, a pessoa fica depois das demais na ordem por média e fora das medianas.`,
      "Câmara e Senado têm regras diferentes e aparecem à parte: o site não compara os totais das duas casas. No Senado, a equipe é uma estimativa e fica fora do total e da ordem; a cota não tem % do limite (o Senado não publica a tabela por estado em formato aberto).",
      [`Câmara, % do limite da cota${balLimite(B) ? ` (${balLimite(B)})` : ""}: o que foi usado ÷ a soma dos limites do estado nos meses no cargo. `, ...explicaLimite(B), `${acima === undefined ? "" : ` ${acima} ${acima === 1 ? "deputado com" : "deputados com"} ${balMinimo(B)} meses ou mais passam de 100%.`}`],
    ];
  }
  // o período: não é "o mandato termina em...": os senadores eleitos em 2022 ficam até 2031
  const balPeriodo = (B) => `mandato 2023–2026, de fev/2023 a ${fmtMes(balUltimoMes(B))}`;
  const ORDENS_BAL = [
    ["m", "Média por mês (total)", balTotalM, (b, min) => (balElegivel(b, min) ? min : 0), null],
    ["r", "Recebeu, por mês", (b) => balMedia(b.r), (b) => b.r.n, null],
    ["c", "Cota, por mês", (b) => balMedia(b.c), (b) => b.c.n, null],
    ["p", "Cota, % do limite", (b) => (b.c.p === undefined ? null : b.c.p), (b) => b.c.n, "d"],
    ["o", "Outros gastos, por mês", (b) => balMedia(b.o), (b) => b.o.n, null],
    ["e", "Equipe, por mês", (b) => balMedia(b.e), (b) => b.e.n, "d"],
    ["ep", "Equipe, % do valor disponível da verba", (b) => (b.e.p === undefined ? null : b.e.p), (b) => b.e.n, "d"],
    ["tt", "Total no período", balTotalT, null, null],
    ["mc", "Meses no cargo", (b) => b.mc, null, null],
    ["n", "Nome (A–Z)", null, null, null],
  ];
  const rotuloOrdemBal = (v, t, casa) => (casa === "s" && (v === "m" || v === "tt") ? `${t.replace(/ \(total\)/, "")} (sem a equipe estimada)` : t);
  function secBalanco(B) {
    const P = B.p, META = B.meta, MIN = META.meses_minimos_mediana || 3, porId = new Map(P.map((b) => [b.id, b]));
    const q = new URLSearchParams(location.search), ufq = (q.get("uf") || "").toUpperCase();
    const E = { casa: q.get("casa") === "s" ? "s" : "d", uf: UFS.includes(ufq) ? ufq : "", cargo: q.get("cargo") === "1", vista: q.get("vista") === "estados" ? "e" : "p",
      ordem: ORDENS_BAL.some((o) => o[0] === q.get("ordem")) ? q.get("ordem") : "", asc: q.get("dir") === "asc", busca: q.get("q") || "", so: porId.has(q.get("pessoa")) ? q.get("pessoa") : "",
      modo: q.get("modo") === "soma" ? "soma" : "mediana", n: 20 };
    if (E.so) E.casa = porId.get(E.so).k;
    // padrão: por nome nas duas casas. A média por mês favorece quem entrou tarde (os valores subiram no período), e o total do Senado inclui a equipe, que é estimativa
    const ordemPadrao = () => "n";
    const ordens = () => ORDENS_BAL.filter(([v]) => v !== "p" || temAcima(B));
    const ordemValida = () => ordens().some(([v, , , , so]) => v === E.ordem && (!so || so === E.casa));
    if (!ordemValida()) E.ordem = ordemPadrao();
    E.asc = E.ordem === "n" ? q.get("dir") !== "desc" : q.get("dir") === "asc";
    const linkBal = (extra) => { const u = new URLSearchParams(extra); return `${origem()}/balanco${u.toString() ? `?${u}` : ""}`; };

    // total de uma casa ou de um estado: no Senado, sem a equipe estimada (a mediana vem do arquivo, se houver agregado novo, ou é contada aqui)
    const medianaDe = (v) => { v = v.sort((x, y) => x - y); const m = v.length >> 1; return v.length ? (v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2) : null; };
    const totalMd = (k, a, uf) => (k !== "s" ? a.t.md : a.t.mds !== undefined ? a.t.mds : medianaDe(P.filter((b) => b.k === k && (!uf || b.uf === uf) && b.mc >= MIN && b.r.n >= MIN && b.c.n >= MIN && b.o.n >= MIN).map(balSemEq)));
    const totalSoma = (k, a) => (k !== "s" ? a.t.s : a.t.ss !== undefined ? a.t.ss : a.r.s + a.c.s + a.o.s);
    const rotuloTotal = (k) => (k === "s" ? "Total, sem a equipe estimada" : "Total");
    // ---- compartilhar: imagem e texto de cada pessoa e de cada estado
    const medirBal = (extra) => ({ conteudo: "balanco", ...extra });
    const textoPessoaBal = (b) => {
      const quem = balCargoDe(b), s = b.k === "s";
      return [
        `*${b.n}* (${quem}, ${b.uf}${b.pt ? `, ${b.pt}` : ""}), balanço do ${balPeriodo(B)} (${balMeses(b.mc)} no cargo):`,
        balTotalM(b) === null ? `Total no período: *${reais(balTotalT(b))}* (${balSemMedia(b)})`
          : s ? `Em média, *${balReais(balTotalM(b))} por mês* (recebeu, cota e outros gastos; a equipe, estimada, fica à parte)` : `Em média, *${balReais(balTotalM(b))} por mês*, somando o que recebeu e o que o mandato usou`,
        `• Recebeu: ${balReais(balMedia(b.r))} por mês`,
        `• Cota parlamentar: ${balReais(balMedia(b.c))} por mês${b.c.p !== undefined ? ` (${num(b.c.p, 1)}% do limite${comPeriodo(B)})` : b.k === "d" && B.meta.limite_ate ? ` (${semPctDep(B)})` : ""}`,
        `• Outros gastos do mandato: ${balReais(balMedia(b.o))} por mês`,
        s && AVISO_EQUIPE_SENADO ? null : `• Equipe do gabinete: ${balReais(balMedia(b.e))} por mês${s ? " (estimativa, fora do total)" : ""}`,
        balAviso(b, MIN),
        "Valores brutos, dados públicos oficiais; parciais, pelo que cada fonte já publicou.",
        "",
        `Veja o balanço completo: ${endereco() ? linkBal({ pessoa: b.id }) : "Contas do Poder"}`,
      ].filter((l) => l !== null).join("\n");
    };
    async function imagemPessoaBal(b) {
      return comFolga(async (t) => {
        const { g, M, H, C } = t, s = b.k === "s", q0 = S.porId.get(b.id) || {};
        const cab = await cabecaImagem(t, { foto: q0.f, nome: b.n, rotulo: "BALANÇO 2023–2026", sub: `${balCargoDe(b)} · ${b.uf}${b.pt ? ` · ${b.pt}` : ""}`, linhasSub: 2 });
        let y = balTotalM(b) === null
          ? valorImagem(t, cab.y + respiro(t), `TOTAL NO PERÍODO · ${b.mc < 1 ? "MENOS DE 1 MÊS NO CARGO" : "SEM MÉDIA DO TOTAL"}`, balReais(balTotalT(b)), false)
          : valorImagem(t, cab.y + respiro(t), `${s ? "TOTAL SEM A EQUIPE ESTIMADA" : "TOTAL"} POR MÊS, EM MÉDIA · ${balNum(b.mc)} ${b.mc < 2 ? "MÊS" : "MESES"} NO CARGO`, balReais(balTotalM(b)));
        y = cartoesImagem(t, y + respiro(t), [
          [C.ganha, "RECEBEU", balReais(balMedia(b.r)), `${reais(b.r.t)} no período`],
          [C.custa, "COTA PARLAMENTAR", balReais(balMedia(b.c)), b.k === "d" && b.c.p === undefined && B.meta.limite_ate ? `sem % do limite (menos de ${balMinimo(B)} meses)` : pctPessoa(B, b)]]);
        y = linhasImagem(t, y + respiro(t), s && AVISO_EQUIPE_SENADO ? "OUTROS GASTOS DO MANDATO" : "OUTROS GASTOS E EQUIPE DO GABINETE", [
          ["Outros gastos do mandato", balReais(balMedia(b.o))],
          ...(s && AVISO_EQUIPE_SENADO ? [] : [[`Equipe do gabinete${s ? " (estimativa, fora do total)" : ""}`, balReais(balMedia(b.e))]])], 44, C.equipe);
        g.fillStyle = C.ink2; g.font = `400 22px ${t.BODY}`;
        const aviso = `De ${fmtMes(b.de)} a ${fmtMes(b.ate)}, pelo que cada fonte já publicou. Valores brutos.`, fora = balAviso(b, MIN);
        g.fillText(aviso, M, Math.min(y + 36, H - 196));
        if (fora) { g.fillStyle = "#ffffff"; g.font = `600 24px ${t.BODY}`; g.fillText(fora, M, Math.min(y + 74, H - 196)); }
        rodapeImagem(t, "VEJA O BALANÇO DO MANDATO EM", "/balanco", `Dados públicos oficiais ${s ? "do Senado Federal" : "da Câmara dos Deputados"}`, cab.temFoto ? creditoFoto(q0.fc) : null);
        return Math.min(y + (balAviso(b, MIN) ? 74 : 36), H - 196);
      });
    }
    const specPessoaBal = (b) => {
      const link = endereco() ? linkBal({ pessoa: b.id }) : "";
      return { chave: `bp:${b.id}`, gerar: () => imagemPessoaBal(b), arquivo: arquivoNome(`balanco ${b.n}`), link,
        alt: `Balanço de ${b.n}: ${balTotalM(b) === null ? `${reais(balTotalT(b))} no período` : `em média ${balReais(balTotalM(b))} por mês${b.k === "s" ? " (sem a equipe estimada)" : ""}`}, ${balPeriodo(B)}`,
        legenda: link ? `Balanço completo, com as fontes oficiais de cada parte: ${link}` : undefined, textoZap: textoPessoaBal(b), medir: medirBal({ tipo: "pessoa", parlamentar: b.n, casa: BAL_CASA[b.k] }) };
    };
    const textoUFBal = (k, uf) => {
      const a = B.uf[k][uf], s = k === "s", pl = k === "d" ? "deputados federais" : "senadores";
      return [
        `*Balanço ${ESTADOS[uf]}: ${pl}* (${balPeriodo(B)})`,
        `${a.n} ${pl} no período (${a.x} no cargo hoje). Mediana da média por mês de ${a.t.ns !== undefined ? a.t.ns : a.t.n} com ${MIN} meses ou mais:`,
        `• ${rotuloTotal(k)}: *${balReais(totalMd(k, a, uf))}*`,
        `• Recebeu: ${balReais(a.r.md)}`,
        `• Cota parlamentar: ${balReais(a.c.md)}${a.c.pmd !== undefined ? ` (${num(a.c.pmd, 1)}% do limite, mediana${comPeriodo(B)})` : ""}`,
        `• Outros gastos do mandato: ${balReais(a.o.md)}`,
        s && AVISO_EQUIPE_SENADO ? null : `• Equipe do gabinete: ${balReais(a.e.md)}${s ? " (estimativa, fora do total)" : ""}`,
        "Valores brutos, dados públicos oficiais; parciais, pelo que cada fonte já publicou.",
        "",
        `Veja o balanço completo: ${endereco() ? linkBal({ casa: k, uf }) : "Contas do Poder"}`,
      ].filter((l) => l !== null).join("\n");
    };
    async function imagemUFBal(k, uf) {
      return comFolga(async (t) => {
        const { g, M, H, C } = t, a = B.uf[k][uf], s = k === "s", pl = k === "d" ? "deputados federais" : "senadores";
        const cab = await cabecaImagem(t, { predio: true, nome: `${ESTADOS[uf]} (${uf})`, rotulo: `BALANÇO 2023–2026 · ${k === "d" ? "CÂMARA" : "SENADO"}`, sub: `${a.n} ${pl} no período · ${a.x} no cargo hoje` });
        let y = valorImagem(t, cab.y + respiro(t), `${s ? "TOTAL SEM A EQUIPE ESTIMADA" : "TOTAL"} POR MÊS · MEDIANA`, balReais(totalMd(k, a, uf)));
        y = cartoesImagem(t, y + respiro(t), [
          [C.ganha, "RECEBEU · MEDIANA", balReais(a.r.md), "o que recebeu (bruto)"],
          [C.custa, "COTA · MEDIANA", balReais(a.c.md), a.c.pmd !== undefined ? `${num(a.c.pmd, 1)}% do limite${B.meta.limite_ate ? `, até ${fmtMes(B.meta.limite_ate)}` : ""}` : "sem % do limite no Senado"]]);
        y = linhasImagem(t, y + respiro(t), s && AVISO_EQUIPE_SENADO ? "OUTROS GASTOS · MEDIANA" : "OUTROS GASTOS E EQUIPE · MEDIANA", [
          ["Outros gastos do mandato", balReais(a.o.md)],
          ...(s && AVISO_EQUIPE_SENADO ? [] : [[`Equipe do gabinete${s ? " (estimativa, fora do total)" : ""}`, balReais(a.e.md)]])], 44, C.equipe);
        g.fillStyle = C.ink2; g.font = `400 22px ${t.BODY}`;
        g.fillText(`Mediana de ${a.t.ns !== undefined ? a.t.ns : a.t.n} ${pl} com ${MIN} meses ou mais. Valores brutos.`, M, Math.min(y + 36, H - 196));
        rodapeImagem(t, "VEJA O BALANÇO DO MANDATO EM", "/balanco", `Dados públicos oficiais ${s ? "do Senado Federal" : "da Câmara dos Deputados"}`);
        return Math.min(y + 36, H - 196);
      });
    }
    const specUFBal = (k, uf) => {
      const link = endereco() ? linkBal({ casa: k, uf }) : "";
      return { chave: `bu:${k}:${uf}`, gerar: () => imagemUFBal(k, uf), arquivo: arquivoNome(`balanco ${k === "d" ? "deputados" : "senadores"} ${ESTADOS[uf]}`), link,
        alt: `Balanço ${deUF(uf)}: mediana de ${balReais(totalMd(k, B.uf[k][uf], uf))} por mês${k === "s" ? " (sem a equipe estimada)" : ""}`,
        legenda: link ? `Balanço completo, com as fontes oficiais de cada parte: ${link}` : undefined, textoZap: textoUFBal(k, uf), medir: medirBal({ tipo: "estado", uf, casa: BAL_CASA[k] }) };
    };

    // ---- controles
    const grupo = (opcoes, get, set, rotulo) => {
      const el = h("div", { class: "pilulas", role: "group", "aria-label": rotulo });
      const bts = opcoes.map(([v, t]) => h("button", { type: "button", class: "pilula", "aria-pressed": "false", onclick: () => set(v) }, t));
      add(el, bts);
      return { el, marcar: () => bts.forEach((b, i) => b.setAttribute("aria-pressed", String(opcoes[i][0] === get()))) };
    };
    const casaGrp = grupo([["d", `Câmara (${B.casa.d.n})`], ["s", `Senado (${B.casa.s.n})`]], () => E.casa, (v) => { E.casa = v; E.so = ""; E.ordem = ordemPadrao(); E.asc = E.ordem === "n"; mudou("casa"); }, "Casa");
    const vistaGrp = grupo([["p", "Por pessoa"], ["e", "Por estado"]], () => E.vista, (v) => { E.vista = v; mudou("vista"); }, "Ver");
    const modoGrp = grupo([["mediana", "Mediana por mês"], ["soma", "Soma no período"]], () => E.modo, (v) => { E.modo = v; mudou("modo"); }, "Valores por estado");
    const selUF = seletorUF("bal-uf", E.uf, (v) => { E.uf = v; E.so = ""; mudou("uf"); }, "Todos os estados");
    const selOrdem = h("select", { id: "bal-ordem", onchange: (e) => { E.ordem = e.target.value; E.asc = E.ordem === "n"; mudou("ordem"); } });
    const entradaBusca = h("input", { type: "search", id: "bal-busca", autocomplete: "off", placeholder: "Nome", value: E.busca, oninput: (e) => { E.busca = e.target.value; E.so = ""; mudou("busca", true); } });
    const caixaCargo = h("input", { type: "checkbox", id: "bal-cargo", checked: E.cargo, onchange: (e) => { E.cargo = e.target.checked; E.so = ""; mudou("cargo"); } });
    const botaoDir = h("button", { type: "button", class: "botao botao--leve", id: "bal-dir", onclick: () => { E.asc = !E.asc; mudou("ordem"); } });
    const resultado = h("div", { class: "balanco-resultado" });
    const controlesPessoa = h("div", { class: "filtros balanco-filtros" },
      h("div", { class: "campo campo--quem" }, h("label", { for: "bal-busca" }, "Buscar pelo nome"), entradaBusca),
      h("div", { class: "campo" }, h("label", { for: "bal-uf" }, "Estado"), selUF),
      h("div", { class: "campo" }, h("label", { for: "bal-ordem" }, "Ordenar por"), selOrdem),
      h("div", { class: "campo campo--quem balanco-linha" }, botaoDir,
        h("label", { class: "pequeno discreto", style: "display:inline-flex;gap:8px;align-items:center" }, caixaCargo, "Só quem está no cargo hoje")));

    function sincronizar() {
      const u = new URLSearchParams();
      if (E.casa === "s") u.set("casa", "s");
      if (E.uf) u.set("uf", E.uf);
      if (E.cargo) u.set("cargo", "1");
      if (E.vista === "e") u.set("vista", "estados");
      if (E.vista === "e" && E.modo === "soma") u.set("modo", "soma");
      if (E.ordem !== ordemPadrao()) u.set("ordem", E.ordem);
      if (E.asc !== (E.ordem === "n")) u.set("dir", E.asc ? "asc" : "desc");
      if (E.busca.trim()) u.set("q", E.busca.trim());
      if (E.so) { u.set("pessoa", E.so); u.delete("casa"); }
      trocarEndereco(`${location.pathname}${u.toString() ? `?${u}` : ""}${location.hash}`);
    }
    function mudou(o, digitando) {
      E.n = 20;
      if (!digitando) evento("filtrar_balanco", { o, casa: E.casa, uf: E.uf || "todos", vista: E.vista, no_cargo: E.cargo ? "sim" : "nao", ordem: E.ordem });
      desenhar(digitando);
      sincronizar();
    }
    function opcoesOrdem() {
      selOrdem.textContent = "";
      add(selOrdem, ordens().filter(([, , , , so]) => !so || so === E.casa).map(([v, t]) => h("option", { value: v, selected: v === E.ordem }, rotuloOrdemBal(v, t, E.casa))));
    }

    // ---- uma pessoa: a linha da lista (vira um bloco no celular)
    const parteCel = (rotulo, parte, extra) => {
      const m = balMedia(parte), a1 = parte.a ? "≈\u00a0" : "";
      return h("td", { "data-rotulo": rotulo, class: "balanco-num balanco-det" },
        m === null ? [h("strong", { class: "num" }, "—"), h("small", { class: "tabela-gov__obs" }, parte.m < 0 ? `${reais(parte.t)} em ${balMeses(parte.n)}: devolução lançada pela fonte` : parte.n < 1 && parte.n > 0 ? `${reais(parte.t)} em ${balMeses(parte.n)} (menos de 1 mês, sem média)` : "sem meses nesta parte")]
          : [h("strong", { class: "num" }, `${a1}${reais(m)}`), h("small", { class: "tabela-gov__obs" },
            // com meses em fechamento, o total vai além da média: os meses ditos são os da média
            B.meta.faixas_media ? `${reais(parte.t)} no período · média de ${balMeses(parte.n)}` : `${reais(parte.t)} em ${balMeses(parte.n)}`)],
        extra);
    };
    // no celular a linha é compacta (nome, partido, estado, meses e o total por mês) e abre os números ao toque; no computador, a tabela inteira
    const alternarLinha = (tr, rotulo) => {
      const bt = h("button", { type: "button", class: "link-botao pequeno balanco-toggle", "aria-expanded": String(tr.classList.contains("aberta")) });
      const pintar = () => { const o = tr.classList.contains("aberta"); bt.setAttribute("aria-expanded", String(o)); bt.textContent = o ? "Ocultar os números" : "Ver os números"; bt.setAttribute("aria-label", `${o ? "Ocultar os números" : "Ver os números"} de ${rotulo}`); };
      bt.onclick = () => { tr.classList.toggle("aberta"); pintar(); };
      pintar();
      return bt;
    };
    const metricaOrdem = (b) => {
      const f = { r: ["Recebeu", (x) => balMedia(x.r)], c: ["Cota", (x) => balMedia(x.c)], o: ["Outros gastos", (x) => balMedia(x.o)], e: ["Equipe", (x) => balMedia(x.e)], ep: ["Equipe, % do valor disponível", null], p: ["Cota, % do limite", null] }[E.ordem];
      if (!f) return null;
      const v = f[1] ? f[1](b) : E.ordem === "ep" ? b.e.p : b.c.p;
      return h("small", { class: "balanco-metrica" }, E.ordem === "p" && (v === null || v === undefined) && B.meta.limite_ate ? semPctDep(B) : `${f[0]}: ${v === null || v === undefined ? "—" : f[1] ? `${reais(v)} por mês` : `${num(v, 1)}%`}`);
    };
    function linhaPessoa(b) {
      const s = b.k === "s", url = `/${b.url}?periodo=mandato`;
      const tr = h("tr", { id: `bal-${b.id}`, class: E.so ? "aberta" : null },
        h("td", { class: "balanco-nome" },
          h("a", { href: url, onclick: () => { S.origem = "balanco"; evento("abrir_perfil_balanco", { casa: BAL_CASA[b.k] }); } }, h("strong", null, b.n)),
          h("small", { class: "tabela-gov__obs" }, `${balCargoDe(b)} · ${b.uf}${b.pt ? ` · ${b.pt}` : ""} · ${balMeses(b.mc)}`),
          metricaOrdem(b),
          h("span", { class: "balanco-selos" },
            h("span", { class: b.x ? "etiqueta" : "etiqueta etiqueta--fora" }, b.x ? "no cargo hoje" : "fora do cargo hoje"),
            b.su ? h("span", { class: "etiqueta etiqueta--fora" }, "suplente") : null,
            b.mc < MIN || !balElegivel(b, MIN) ? h("span", { class: "etiqueta etiqueta--fora" }, b.mc < MIN ? `menos de ${MIN} meses` : `menos de ${MIN} meses em uma parte`) : null),
          b.rel ? h("small", { class: "tabela-gov__obs balanco-so-aberta" }, "Os meses como ministro ficam na ", h("a", { href: urlDe(b.rel), onclick: () => { S.origem = "balanco"; } }, "página de ministro"), ".") : null,
          h("span", { class: "balanco-acoes" },
            h("button", { type: "button", class: "link-botao pequeno balanco-so-aberta", "aria-label": `Compartilhar o balanço de ${b.n}`, onclick: () => compartilharImagem(specPessoaBal(b), "balanco") }, "Compartilhar"))),
        h("td", { "data-rotulo": "Meses no cargo", class: "balanco-num balanco-det" }, h("strong", { class: "num" }, balNum(b.mc)), h("small", { class: "tabela-gov__obs" }, `${fmtMes(b.de)} a ${fmtMes(b.ate)}`)),
        parteCel("Recebeu por mês", b.r, [balAjuda(b) ? h("small", { class: "tabela-gov__obs" }, balAjuda(b)) : null,
          b.r.lic > 0 ? h("small", { class: "tabela-gov__obs" }, `inclui ${balMeses(b.r.lic)} de licença com o salário do mandato`) : null,
          b.r.sp ? h("small", { class: "tabela-gov__obs" }, `${balMeses(b.r.sp)} no cargo sem pagamento na fonte, fora da média`) : null]),
        parteCel("Cota por mês", b.c, b.c.p !== undefined ? h("small", { class: "tabela-gov__obs" }, `${num(b.c.p, 1)}% do limite`)
          : b.k === "d" && B.meta.limite_ate ? h("small", { class: "tabela-gov__obs" }, semPctDep(B)) : null),
        parteCel("Outros gastos por mês", b.o),
        parteCel(`Equipe por mês${s ? " (estimativa)" : ""}`, b.e, b.e.p !== undefined ? h("small", { class: "tabela-gov__obs" }, `${num(b.e.p, 1)}% do valor disponível da verba`) : null),
        h("td", { "data-rotulo": s ? "Total por mês, sem a equipe" : "Total por mês", class: "balanco-num balanco-total" }, h("strong", { class: "num" }, balReais(balTotalM(b))),
          h("small", { class: "tabela-gov__obs" }, `${reais(balTotalT(b))} no período${balTotalM(b) === null ? ` (${balSemMedia(b)})` : ""}`)));
      tr.querySelector(".balanco-acoes").prepend(alternarLinha(tr, b.n));
      return tr;
    }
    function listaPessoas() {
      const spec = ORDENS_BAL.find((o) => o[0] === E.ordem), val = spec[2], nPartes = spec[3];
      const termo = semAcento(E.busca.trim());
      let L = E.so ? [porId.get(E.so)] : P.filter((b) => b.k === E.casa && (!E.uf || b.uf === E.uf) && (!E.cargo || b.x) && (!termo || semAcento(b.n).includes(termo)));
      const total = L.length;
      const poucos = (b) => nPartes && (nPartes(b, MIN) || 0) < MIN;
      const dir = E.asc ? 1 : -1;
      L = [...L].sort((a, b) => {
        if (!val) return dir * a.n.localeCompare(b.n, "pt-BR");
        const pa = poucos(a) || val(a) == null, pb = poucos(b) || val(b) == null;
        if (pa !== pb) return pa ? 1 : -1; // quem tem poucos meses na parte vai para o fim, qualquer que seja o sentido
        return pa ? a.n.localeCompare(b.n, "pt-BR") : dir * (val(a) - val(b)) || a.n.localeCompare(b.n, "pt-BR");
      });
      const aparece = L.slice(0, E.n), s = E.casa === "s";
      // a equipe dos senadores está em revisão: junto da tabela, da ficha e da ordem por equipe
      return h("div", null,
        E.so ? h("p", { class: "discreto" }, "Mostrando uma pessoa. ", h("button", { type: "button", class: "link-botao", onclick: () => { E.so = ""; mudou("todos"); } }, E.casa === "s" ? "Ver todos os senadores" : "Ver todos os deputados")) : null,
        h("p", { class: "discreto", role: "status", id: "bal-contagem" }, total === 0 ? "Ninguém encontrado com estes filtros."
          : `${total} ${total === 1 ? "pessoa" : "pessoas"}${total > aparece.length ? `, mostrando as ${aparece.length} primeiras` : ""}. ${!E.so && spec[2] && nPartes ? `Em ordem de ${rotuloOrdemBal(spec[0], spec[1], E.casa).toLowerCase()}; quem tem menos de ${MIN} meses ${({ r: "em recebeu", c: "em cota", p: "em cota", o: "em outros gastos", e: "em equipe", ep: "em equipe" })[E.ordem] ? `na parte escolhida (${({ r: "recebeu", c: "cota", p: "cota", o: "outros gastos", e: "equipe", ep: "equipe" })[E.ordem]})` : "numa parte do total"} vem depois.` : ""}${E.casa === "s" && (E.ordem === "m" || E.ordem === "tt") ? " O total do Senado não inclui a equipe, que é uma estimativa e aparece à parte." : ""}`),
        !s && balLimite(B) ? h("p", { class: "nota", id: "bal-limite-periodo" }, `A % do limite da cota é de ${balLimite(B)}.`) : null,
        E.ordem === "p" ? h("p", { class: "nota", id: "bal-limite-explica" }, explicaLimite(B)) : null,
        !E.so && ["m", "r", "c", "o", "e"].includes(E.ordem) ? h("p", { class: "nota", id: "bal-nota-calendario" }, balNotaCalendario(B)) : null,
        s && AVISO_EQUIPE_SENADO ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null,
        total ? h("table", { class: "tabela-balanco" },
          h("caption", { class: "visualmente-oculto" }, `Balanço do ${balPeriodo(B)}: cada ${BAL_CARGO[E.casa].toLowerCase()}, com média por mês e total no período`),
          h("thead", null, h("tr", null, h("th", null, "Pessoa"), h("th", null, "Meses no cargo"), h("th", null, "Recebeu"), h("th", null, "Cota"), h("th", null, "Outros gastos"),
            h("th", null, "Equipe", s ? h("span", { class: "etiqueta etiqueta--estimativa" }, "estimativa") : null), h("th", null, s ? "Total, sem a equipe" : "Total"))),
          h("tbody", null, aparece.map(linhaPessoa))) : null,
        total > aparece.length ? h("p", null, h("button", { type: "button", class: "botao botao--leve", onclick: () => { E.n += 40; evento("filtrar_balanco", { o: "mostrar_mais", casa: E.casa }); desenhar(); } }, `Mostrar mais ${Math.min(40, total - aparece.length)}`)) : null);
    }

    // ---- a visão por estado
    function tabelaEstados() {
      const k = E.casa, s = k === "s", soma = E.modo === "soma";
      const val = (part) => (soma ? balReais(part.s) : balReais(part.md));
      const linha = (rotulo, a, uf) => { const tr = h("tr", { class: uf ? null : "balanco-casa-linha aberta", "aria-current": uf && uf === E.uf ? "true" : null },
        h("td", { class: "balanco-nome" }, uf ? h("strong", null, `${ESTADOS[uf]} (${uf})`) : h("strong", null, rotulo),
          h("small", { class: "tabela-gov__obs" }, `${a.n} ${a.n === 1 ? "pessoa" : "pessoas"} no período · ${a.x} no cargo hoje`),
          uf ? h("span", { class: "balanco-acoes" },
            h("button", { type: "button", class: "link-botao pequeno balanco-so-aberta", onclick: () => { E.uf = uf; E.vista = "p"; E.so = ""; mudou("estado_pessoas"); selUF.value = uf; irPara("balanco-lista"); }, "aria-label": `Ver as pessoas de ${ESTADOS[uf]}` }, "Ver as pessoas"),
            h("button", { type: "button", class: "link-botao pequeno balanco-so-aberta", "aria-label": `Compartilhar o balanço de ${ESTADOS[uf]}`, onclick: () => compartilharImagem(specUFBal(k, uf), "balanco") }, "Compartilhar")) : null),
        h("td", { "data-rotulo": soma ? "Recebeu, soma" : "Recebeu, mediana por mês", class: "balanco-num balanco-det" }, h("strong", { class: "num" }, val(a.r))),
        h("td", { "data-rotulo": soma ? "Cota, soma" : "Cota, mediana por mês", class: "balanco-num balanco-det" }, h("strong", { class: "num" }, val(a.c)),
          a.c.pct !== undefined ? h("small", { class: "tabela-gov__obs" }, soma ? `${num(a.c.pct, 1)}% do limite (soma ÷ soma)` : `${num(a.c.pmd, 1)}% do limite (mediana)`) : null),
        h("td", { "data-rotulo": soma ? "Outros gastos, soma" : "Outros gastos, mediana por mês", class: "balanco-num balanco-det" }, h("strong", { class: "num" }, val(a.o))),
        h("td", { "data-rotulo": `${soma ? "Equipe, soma" : "Equipe, mediana por mês"}${s ? " (estimativa)" : ""}`, class: "balanco-num balanco-det" }, h("strong", { class: "num" }, val(a.e)), !soma && a.e.pmd !== undefined ? h("small", { class: "tabela-gov__obs" }, `${num(a.e.pmd, 1)}% do valor disponível da verba (mediana)`) : null),
        h("td", { "data-rotulo": `${soma ? "Total, soma" : "Total, mediana por mês"}${s ? ", sem a equipe" : ""}`, class: "balanco-num balanco-total" }, h("strong", { class: "num" }, soma ? balReais(totalSoma(k, a)) : balReais(totalMd(k, a, uf)))));
        if (uf) tr.querySelector(".balanco-acoes").prepend(alternarLinha(tr, ESTADOS[uf]));
        return tr; };
      return h("div", null,
        h("div", { class: "balanco-modo" }, h("span", { class: "rotulo" }, "Valores:"), modoGrp.el),
        h("p", { class: "discreto" }, soma ? "Soma do que cada pessoa teve no período (os totais de cada parte, somados), com a % do limite da soma da cota ÷ soma dos limites."
          : `Mediana da média por mês de quem teve ${MIN} meses ou mais em cada parte; na equipe, só quem teve equipe. O número de pessoas é o de quem exerceu o mandato no período.`),
        !s && balLimite(B) ? h("p", { class: "discreto" }, `A % do limite da cota é de ${balLimite(B)}.`) : null,
        s && AVISO_EQUIPE_SENADO ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null,
        h("table", { class: "tabela-balanco tabela-balanco--estados" },
          h("caption", { class: "visualmente-oculto" }, `Balanço do ${balPeriodo(B)} por estado: ${BAL_CASA[k]}`),
          h("thead", null, h("tr", null, h("th", null, "Estado"), h("th", null, "Recebeu"), h("th", null, "Cota"), h("th", null, "Outros gastos"),
            h("th", null, "Equipe", s ? h("span", { class: "etiqueta etiqueta--estimativa" }, "estimativa") : null), h("th", null, s ? "Total, sem a equipe" : "Total"))),
          h("tbody", null, linha(`${BAL_CASA[k]}, todos os estados`, B.casa[k], null), UFS.filter((u) => B.uf[k][u]).map((u) => linha("", B.uf[k][u], u)))));
    }

    // ---- o quadro da casa e as notas de cada casa
    function quadroCasa() {
      const k = E.casa, a = B.casa[k], s = k === "s";
      const item = (rotulo, v, sub, selo) => h("div", { class: "balanco-item" }, h("span", { class: "rotulo" }, rotulo, selo ? h("span", { class: "etiqueta etiqueta--estimativa" }, "estimativa") : null), h("strong", { class: "num" }, balReais(v)), sub ? h("small", { class: "tabela-gov__obs" }, sub) : null);
      return h("div", { class: "balanco-casa" },
        h("h2", { class: "h3" }, `${BAL_CASA[k]}: ${a.n} ${k === "d" ? "deputados" : "senadores"} no período, ${a.x} no cargo hoje`),
        h("p", { class: "discreto" }, "Mediana da média por mês de quem exerceu o mandato. Cada mediana é calculada à parte; por isso as partes não somam o total:"),
        h("div", { class: "balanco-itens" }, item("Recebeu", a.r.md), item("Cota", a.c.md, a.c.pmd !== undefined ? `${num(a.c.pmd, 1)}% do limite (mediana)` : "sem % do limite no Senado"),
          !(a.o.md === 0 && k === "d") ? item("Outros gastos", a.o.md) : null, item("Equipe", a.e.md, a.e.pmd !== undefined ? `${num(a.e.pmd, 1)}% do valor disponível da verba (mediana)` : null, s), item(rotuloTotal(k), totalMd(k, a, ""), s ? "recebeu, cota e outros gastos" : null)),
        s && AVISO_EQUIPE_SENADO ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null,
        k === "d" ? h("p", { class: "nota" }, `${a.o.md === 0 ? "Outros gastos (diárias de viagem): mediana de R$ 0 por mês. " : ""}${balLimite(B) ? `A % do limite da cota é de ${balLimite(B)}. ` : ""}${!temAcima(B) ? "" : `Cota: ${B.meta.acima_100} deputados com ${MIN} meses ou mais passam de 100% do limite (a explicação está nas ressalvas, acima). `}A equipe é a verba de gabinete, publicada até ${fmtMes(META.faixas.d.e[1])}.`)
          : h("p", { class: "nota" }, "Equipe: estimativa pela lotação atual dos servidores de cada gabinete, ligada à folha de pagamento pelo nome. O titular que foi ministro fica com a equipe do suplente, e quem assumiu agora herda a de quem saiu; por isso, no balanço, o Senado não é ordenado pela equipe. Cota: o Senado não publica a tabela de limites por estado em formato aberto, e por isso não há % do limite. Os totais do Senado e os da Câmara não se comparam: a equipe da Câmara é o valor pago; a do Senado é uma estimativa."));
    }

    function desenhar(digitando) {
      frase.textContent = fraseCasa();
      casaGrp.marcar(); vistaGrp.marcar(); modoGrp.marcar();
      if (!digitando) { opcoesOrdem(); selOrdem.value = E.ordem; selUF.value = E.uf; }
      botaoDir.textContent = E.ordem === "n" ? (E.asc ? "A–Z" : "Z–A") : E.asc ? "Menor primeiro" : "Maior primeiro";
      botaoDir.setAttribute("aria-label", `${botaoDir.textContent}: trocar o sentido da ordem`);
      controlesPessoa.style.display = E.vista !== "p" ? "none" : "";
      resultado.textContent = "";
      add(resultado, quadroCasa(), E.vista === "p" ? h("div", { id: "balanco-lista" }, listaPessoas()) : tabelaEstados());
    }

    const fonteCasa = (prefixo) => (META.fontes || []).find((f) => f.nome.startsWith(prefixo));
    const comoLer = h("details", { class: "balanco-ressalvas balanco-como", id: "balanco-como", ontoggle: (ev) => { if (ev.target.open) evento("abrir_ressalvas_balanco", { onde: "como_ler" }); } },
      h("summary", null, "Como ler este balanço: todas as ressalvas e as fontes"),
      h("ul", { class: "lista" }, (META.ressalvas || []).map((t) => h("li", null, t))),
      h("h2", { class: "h3" }, "As fontes"),
      h("ul", { class: "lista" }, (META.fontes || []).map((f) => h("li", null, h("a", { href: f.url, target: "_blank", rel: "noopener" }, `${f.nome} ↗`)))));
    const roda = h("div", { class: "balanco-fim" },
      h("p", { class: "nota" }, "Fontes oficiais: ", fonteCasa("Câmara dos Deputados: dados abertos") ? h("a", { href: fonteCasa("Câmara dos Deputados: dados abertos").url, target: "_blank", rel: "noopener" }, "Câmara dos Deputados\u00a0↗") : "Câmara dos Deputados",
        " · ", fonteCasa("Senado Federal: dados abertos") ? h("a", { href: fonteCasa("Senado Federal: dados abertos").url, target: "_blank", rel: "noopener" }, "Senado Federal\u00a0↗") : "Senado Federal", ". A lista completa, com cada parte do balanço, está em “Como ler este balanço”."),
      comoLer,
      h("h2", { class: "h3" }, "Baixar os dados"),
      AVISO_EQUIPE_SENADO ? h("p", { class: "aviso" }, AVISO_EQUIPE_SENADO) : null,
      h("p", null, h("a", { class: "botao", href: "/dados/balanco.csv", download: "", onclick: () => evento("baixar_dados", { arquivo: "balanco.csv" }) }, "Baixar o CSV (planilha)"), " ",
        h("a", { class: "botao botao--leve", href: "/dados/balanco.json", download: "", onclick: () => evento("baixar_dados", { arquivo: "balanco.json" }) }, "Baixar o JSON")),
      h("p", { class: "nota" }, `Uma linha por pessoa, com o endereço da página dela. O CSV é conservador: as médias com menos de ${MIN} meses e o total de quem fica fora das comparações vêm em branco, com colunas de aviso; a página mostra esses valores com a etiqueta. Licença `, h("a", { href: "https://creativecommons.org/licenses/by/4.0/deed.pt-br", target: "_blank", rel: "noopener" }, "CC BY 4.0\u00a0↗"), ", citando “Contas do Poder” e as fontes originais. Todos os arquivos, com a impressão digital de cada um, estão em ", h("a", { href: "/dados-abertos" }, "dados abertos"), ". Quanto cada fonte já publicou e quando foi lida pela última vez: ", h("a", { href: "/atualizacao" }, "atualização dos dados"), "."));

    // a frase com o número vem primeiro (muda com a casa); depois a busca e os filtros; as ressalvas ficam fechadas, com o resumo à vista
    const frase = h("p", { class: "lide balanco-frase", id: "balanco-frase" });
    const fraseCasa = () => {
      const k = E.casa, a = B.casa[k], f = META.faixas[k], ult = balUltimoMes(B);
      // cada parte é uma mediana à parte: não somam a mediana do total; a equipe pode ir até um mês anterior (a Câmara publica a verba com atraso)
      const periodo = `no mandato 2023–2026 (fev/2023 a ${fmtMes(ult)}${f.e[1] < ult ? `; a equipe, até ${fmtMes(f.e[1])}` : ""})`;
      const ate = balMediasAte(B, k);
      const aviso = `${ate ? `As médias por mês param antes do total: ${ate}. ` : ""}Cada mediana é calculada à parte; por isso as partes não somam o total.`;
      return k === "d"
        ? `Na mediana, um deputado federal recebeu e usou ${balReais(a.t.md)} por mês ${periodo}. A mediana de cada parte: ${balReais(a.r.md)} recebidos, ${balReais(a.c.md)} de cota parlamentar e ${balReais(a.e.md)} de equipe do gabinete. ${aviso}`
        : `Na mediana, um senador recebeu e usou ${balReais(totalMd(k, a, ""))} por mês, sem a equipe (que é estimativa), ${periodo}. A mediana de cada parte: ${balReais(a.r.md)} recebidos, ${balReais(a.c.md)} de cota parlamentar e ${balReais(a.o.md)} de outros gastos; a equipe estimada, à parte: ${balReais(a.e.md)} por mês. ${aviso}`;
    };
    const pontos = balPontos(B);
    const sec = h("section", { class: "bloco", id: "balanco", "aria-labelledby": "t-balanco" },
      h("p", { class: "rotulo" }, "Deputados federais e senadores"),
      h("h1", { id: "t-balanco", class: "titulo-pagina" }, "Balanço 2023–2026"),
      frase,
      h("div", { class: "balanco-ressalvas-caixa" },
        h("p", { class: "discreto balanco-resumo" }, `Dados públicos oficiais, parciais até ${fmtMes(balUltimoMes(B))} · valores brutos · Câmara e Senado não se comparam · base de ${META.atualizado}.`),
        h("details", { class: "balanco-ressalvas balanco-pontos", ontoggle: (ev) => { if (ev.target.open) evento("abrir_ressalvas_balanco", {}); } },
          h("summary", null, `Ler as ${pontos.length} ressalvas`),
          h("ul", { class: "lista" }, pontos.map((t) => h("li", null, t))), h("p", { class: "nota" }, "As ressalvas completas e as fontes estão em ", h("a", { href: "#balanco-como", onclick: (ev) => { ev.preventDefault(); comoLer.open = true; comoLer.scrollIntoView({ block: "start" }); } }, "Como ler este balanço"), "."))),
      h("div", { class: "balanco-barra" }, casaGrp.el, vistaGrp.el),
      controlesPessoa, resultado, roda);
    desenhar();
    return sec;
  }

  // ------------------------------------------------------------------ Índice de Transparência dos estados
  // /indice: para cada estado, se dá para saber, pela fonte oficial, quanto ganham e quanto custam os seus políticos.
  // Um bloco para cada fonte (o governo, a Assembleia Legislativa, a prefeitura e a Câmara da capital), cada um com
  // completude (o que a fonte mostra) e facilidade (como dá para obter). Estado com algum bloco a conferir fica fora da
  // ordem, numa lista à parte, com o índice parcial (a média dos blocos que já têm nota). Os números vêm de dados/indice_transparencia.json (feito pelo robô e conferido à
  // mão, "coletar.py indice"); os nomes dos blocos e dos critérios e o "como pontua" vêm de meta.blocos, não daqui.
  // Cada nota tem a prova e, às vezes, o link. O índice e as dimensões vão de 0 a 1, com duas casas, como no método.
  let indice = null;
  function carregarIndice() {
    if (!indice) {
      indice = fetch("/dados/indice_transparencia.json").then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); });
      indice.catch(() => { indice = null; }); // se falhar, tenta de novo na próxima vez
    }
    return indice;
  }
  const semNotaIdx = (v) => v === null || v === undefined;
  const notaIdx = (v) => (semNotaIdx(v) ? "a conferir" : num(v, 2));
  const notaCrit = (v) => (semNotaIdx(v) ? "a conferir" : v.toLocaleString("pt-BR", { maximumFractionDigits: 2 }));
  // por que um índice: não há uma base nacional com esses números, e cada fonte publica do seu jeito (o mesmo texto vai
  // na página pronta do gerar.mjs)
  const textoContextoIndice = (n, nEstados) => `Não existe uma base nacional com esses números. Cada órgão publica os seus no próprio portal, do seu jeito: em planilha, em página, em PDF, às vezes só depois de um CAPTCHA. Para reunir tudo, entramos em cada uma das ${n} fontes dos ${nEstados} estados, baixamos os dados (com um robô, onde o portal deixa) e conferimos. O índice mede esse caminho: o que cada fonte mostra e como dá para obter os dados.`;
  function secIndice(I) {
    const M = I.meta || {}, BL = M.blocos || [];
    const curto = (b) => String(b.titulo || b.id).split(" ")[0]; // "Governo do Estado" → "Governo"
    const comNota = I.estados.filter((e) => !semNotaIdx(e.indice) && !(e.a_conferir || []).length);
    const semNota = I.estados.filter((e) => !comNota.includes(e));
    // a posição usa o índice com as duas casas que a página mostra: dois estados com o mesmo número dividem a posição
    // e aparecem em ordem alfabética (0,905 e 0,914 aparecem os dois como 0,91)
    const r2 = (v) => Number(v.toFixed(2));
    comNota.sort((a, b) => r2(b.indice) - r2(a.indice) || a.nome.localeCompare(b.nome, "pt-BR"));
    semNota.sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
    const posDe = (e) => 1 + comNota.filter((x) => r2(x.indice) > r2(e.indice)).length; // empate: a mesma posição
    const vals = comNota.map((e) => r2(e.indice)), med = mediana(vals);
    const maior = Math.max(...vals), menor = Math.min(...vals);
    const nomes = (v) => listaE(comNota.filter((e) => r2(e.indice) === v).map((e) => e.nome));
    const aberto = decodeURIComponent(location.hash.slice(1));
    // nos blocos da capital, o nome da cidade: "Prefeitura do Recife", "Câmara Municipal do Recife"
    const tituloBloco = (b, x) => (!x || !x.cidade ? b.titulo
      : / da capital$/.test(b.titulo) ? `${b.titulo.replace(/ da capital$/, "")} ${deNome(x.cidade)}` : `${b.titulo} (${x.cidade})`);
    // a página do site com os números da capital, quando a cidade está nos dados (a capital do estado, não outra cidade dele)
    const capitalDe = (lista, e) => lista.find((c) => c.uf === e.uf && (!e.capital || c.n === e.capital));
    const trilho = (v, tipo) => h("span", { class: `indice__trilho indice__trilho--${tipo}` }, semNotaIdx(v) ? null : h("span", { style: `width:${Math.max(1, v * 100).toFixed(1)}%` }));
    // na linha do estado, um bloco por linha: o nome curto, as duas dimensões em barras finas e o índice do bloco
    const blocoLinha = (e, b) => {
      const x = (e.blocos || {})[b.id] || {};
      if (x.nao_se_aplica) {
        return h("span", { class: "indice-bl indice-bl--na" },
          h("span", { class: "indice-bl__nome", "aria-hidden": "true" }, curto(b)),
          h("span", { class: "indice-bl__na", "aria-hidden": "true" }, "não se aplica"),
          h("span", { class: "visualmente-oculto" }, `. ${tituloBloco(b, x)}: não se aplica`));
      }
      return h("span", { class: `indice-bl${semNotaIdx(x.indice) ? " indice-bl--conferir" : ""}` },
        h("span", { class: "indice-bl__nome", "aria-hidden": "true" }, curto(b)),
        h("span", { class: "indice-bl__barras", "aria-hidden": "true" }, trilho(x.completude, "completude"), trilho(x.facilidade, "facilidade")),
        h("span", { class: "indice-bl__num", "aria-hidden": "true" }, notaIdx(x.indice)),
        h("span", { class: "visualmente-oculto" }, `. ${tituloBloco(b, x)}: ${semNotaIdx(x.indice) ? "a conferir" : `índice ${notaIdx(x.indice)}`} (completude ${notaIdx(x.completude)}; facilidade ${notaIdx(x.facilidade)})`));
    };
    const dimensao = (x, crit, d, titulo, sub) => h("div", { class: "indice-dimensao" },
      h("p", { class: "indice-dimensao__titulo" }, h("span", null, titulo), h("span", { class: "indice-dimensao__nota" }, notaIdx(x[d]))),
      h("p", { class: "pequeno discreto" }, sub),
      h("ul", { class: "criterios" }, crit.filter((c) => c.dimensao === d).map((c) => {
        const y = (x.criterios || {})[c.id] || {}, v = y.v;
        const falta = semNotaIdx(v);
        return h("li", { class: `criterio${falta ? " criterio--conferir" : ""}` },
          h("span", { class: "criterio__nome" }, c.nome),
          h("span", { class: "criterio__nota" }, falta ? null : h("span", { class: "criterio__medidor", "aria-hidden": "true" }, h("span", { style: `width:${(v * 100).toFixed(0)}%` })), notaCrit(v)),
          y.prova ? h("span", { class: "criterio__prova" }, y.prova, y.link ? [" ", h("a", { href: y.link, target: "_blank", rel: "noopener" }, "ver ↗")] : null) : null,
          h("span", { class: "criterio__como" }, c.como_pontua));
      })));
    // ao abrir o estado: cada bloco com os critérios, a fonte oficial e a página do site que mostra os números
    const blocoDetalhe = (e, b) => {
      const x = (e.blocos || {})[b.id] || {}, crit = b.criterios || [];
      if (x.nao_se_aplica) {
        return h("div", { class: `indice-bloco indice-bloco--${b.id}` },
          h("div", { class: "indice-bloco__topo" },
            h("p", { class: "indice-bloco__titulo" }, tituloBloco(b, x)),
            h("p", { class: "indice-bloco__nota indice-bloco__nota--conferir" }, "não se aplica")),
          h("p", { class: "pequeno discreto" }, x.nao_se_aplica));
      }
      const nConf = (x.a_conferir || []).length;
      return h("div", { class: `indice-bloco indice-bloco--${b.id}` },
        h("div", { class: "indice-bloco__topo" },
          h("p", { class: "indice-bloco__titulo" }, tituloBloco(b, x)),
          h("p", { class: `indice-bloco__nota${semNotaIdx(x.indice) ? " indice-bloco__nota--conferir" : ""}` }, semNotaIdx(x.indice) ? "a conferir" : notaIdx(x.indice))),
        b.pergunta ? h("p", { class: "pequeno discreto" }, b.pergunta) : null,
        semNotaIdx(x.indice) && nConf ? h("p", { class: "pequeno" }, h("strong", null, `${nConf} dos ${crit.length} critérios ainda estão a conferir`), "; o índice do bloco sai quando todos tiverem nota.") : null,
        h("div", { class: "indice-dimensoes" },
          dimensao(x, crit, "completude", "Completude", "O que a fonte mostra."),
          dimensao(x, crit, "facilidade", "Facilidade", "Como dá para obter os dados.")),
        h("p", { class: "indice-links" },
          x.fonte ? h("a", { href: x.fonte, target: "_blank", rel: "noopener" }, "Fonte\u00a0oficial", h("span", { class: "visualmente-oculto" }, ` (${tituloBloco(b, x)}, ${e.nome})`), " ↗") : null,
          b.id === "governo" && GOV.porUF[e.uf] ? h("a", { href: urlGov(e.uf), onclick: () => { S.origem = "indice"; } }, `Salário do governador ${deUF(e.uf)} →`) : null,
          b.id === "assembleia" && assembleiaUF(e.uf) && GOV.porUF[e.uf] ? h("a", { href: `/deputados-estaduais/${e.uf.toLowerCase()}`, onclick: () => { S.origem = "indice"; } }, `Deputados estaduais ${deUF(e.uf)}, um a um →`) : null,
          (() => {
            const c = b.id === "prefeitura" ? capitalDe(cidadesPrefeitura(), e) : b.id === "camara" ? capitalDe(cidadesCamara(), e) : null;
            return c ? h("a", { href: `${urlCidade(c)}#${b.id === "prefeitura" ? "prefeitura" : "cidade"}`, onclick: () => { S.origem = "indice"; } },
              b.id === "prefeitura" ? `O prefeito, o vice e os secretários ${deCid(c.cod)}, um a um →` : `Os vereadores ${deCid(c.cod)}, um a um →`) : null;
          })()));
    };
    // o detalhe de cada estado (4 blocos com todos os critérios: centenas de elementos) só é montado ao abrir
    const linha = (e) => {
      const falta = !comNota.includes(e), uf = e.uf.toLowerCase();
      const blocosConf = BL.filter((b) => (e.a_conferir || []).includes(b.id));
      const corpo = h("div", { class: "indice-corpo" });
      const montar = () => {
        if (corpo.childNodes.length) return;
        add(corpo,
          falta ? h("p", { class: "aviso" }, blocosConf.length
            ? `Sem índice geral por enquanto: ${blocosConf.length === 1 ? "o bloco" : "os blocos"} ${listaE(blocosConf.map((b) => tituloBloco(b, e.blocos[b.id])))} ainda ${blocosConf.length === 1 ? "está" : "estão"} a conferir.`
            : "Sem índice geral por enquanto.",
            semNotaIdx(e.indice_parcial) ? "" : ` Com ${e.blocos_com_nota === 1 ? "o bloco que já tem" : `os ${e.blocos_com_nota} blocos que já têm`} nota, o índice parcial é ${notaIdx(e.indice_parcial)}; o estado fica fora da ordem até todos os blocos terem nota.`,
            " As notas que já existem estão abaixo.") : null,
          BL.map((b) => blocoDetalhe(e, b)));
      };
      const abrir = aberto === `indice-${uf}`;
      if (abrir) montar();
      return h("li", null, h("details", { class: `indice-estado${falta ? " indice-estado--conferir" : ""}`, id: `indice-${uf}`, open: abrir,
        ontoggle: (ev) => { if (ev.target.open) { montar(); evento("abrir_indice", { uf: e.uf, situacao: falta ? "parcial" : "completo" }); } } },
        h("summary", null,
          h("span", { class: "indice__pos" }, falta ? "–" : `${posDe(e)}º`),
          h("span", { class: "indice__nome" }, e.nome),
          falta && !semNotaIdx(e.indice_parcial)
            ? h("span", { class: "indice__valor indice__valor--parcial" },
              h("span", { "aria-hidden": "true" }, notaIdx(e.indice_parcial)), h("small", { "aria-hidden": "true" }, "parcial"),
              h("span", { class: "visualmente-oculto" }, `índice parcial ${notaIdx(e.indice_parcial)}, com ${e.blocos_com_nota} de ${e.blocos_que_valem} blocos`))
            : h("span", { class: "indice__valor" }, falta ? "a conferir" : notaIdx(e.indice)),
          h("span", { class: "indice__blocos" }, BL.map((b) => blocoLinha(e, b)))),
        corpo));
    };
    const como = M.como || [];
    // o link da página dos deputados de cada estado, no fim da lista (o mesmo que o gerar.mjs põe no HTML)
    const ufsAss = Object.keys(ESTADOS).filter((uf) => (assembleiaUF(uf) || {}).cod).sort((a, b) => ESTADOS[a].localeCompare(ESTADOS[b], "pt-BR"));
    const assembleias = ufsAss.length ? h("nav", { class: "atalhos", id: "assembleias", "aria-labelledby": "t-assembleias" },
      h("h2", { class: "h3", id: "t-assembleias" }, "Deputados estaduais e distritais, por estado"),
      h("p", null, ufsAss.map((uf, i) => [i ? "\u00a0· " : null, h("a", { href: `/deputados-estaduais/${uf.toLowerCase()}`, onclick: () => { S.origem = "indice"; } }, ESTADOS[uf])]))) : null;
    // quantas fontes o índice olha: um bloco por fonte de cada estado, menos os que não se aplicam (no DF)
    const nFontes = I.estados.reduce((a, e) => a + BL.filter((b) => { const x = (e.blocos || {})[b.id]; return x && !x.nao_se_aplica; }).length, 0);
    return [
      h("section", { class: "bloco", id: "indice", "aria-labelledby": "t-indice" },
        h("div", { class: "indice-topo" },
          h("p", { class: "rotulo" }, "Estados"),
          h("h1", { id: "t-indice", class: "titulo-pagina" }, M.titulo || "Índice de Transparência dos estados"),
          M.pergunta ? h("p", { class: "lide" }, M.pergunta) : null,
          h("p", { class: "indice-topo__contexto" }, textoContextoIndice(nFontes, I.estados.length)),
          h("p", { class: "pequeno" }, `Conferido em ${dataBR(M.conferido_em)}. ${comNota.length} estados com índice geral${semNota.length ? `; em ${semNota.length === 1 ? semNota[0].nome : `${semNota.length} (${listaE(semNota.map((e) => e.nome))})`}, algum bloco ainda está a conferir` : ""}.`),
          como[0] ? h("p", { class: "caixa-nota" }, como[0]) : null),
        comNota.length ? h("div", { class: "estatisticas" },
          estatistica("Maior índice", notaIdx(maior), nomes(maior)),
          estatistica("Mediana dos estados", notaIdx(med), "metade tem índice maior, metade menor"),
          estatistica("Menor índice", notaIdx(menor), nomes(menor))) : null,
        h("div", { class: "legenda" },
          h("span", null, h("span", { class: "chave chave--ganha" }), "Completude: o que a fonte mostra"),
          h("span", null, h("span", { class: "chave chave--custa" }), "Facilidade: como dá para obter")),
        h("article", { class: "cartao indice-cartao" },
          h("p", { class: "pequeno discreto" }, `Do maior índice geral para o menor. Em cada estado, o índice de cada bloco (${listaE(BL.map(curto))}), com as duas dimensões em barras. Toque num estado para ver cada critério, a nota e a prova.`),
          BL.some((b) => b.id === "prefeitura" || b.id === "camara")
            ? h("p", { class: "pequeno discreto" }, "Cada bloco é uma fonte, com responsáveis diferentes: a Assembleia, a prefeitura e a Câmara da capital não dependem do governo do Estado. A nota é da fonte, não de quem está no cargo.") : null,
          h("ol", { class: "indice-lista" }, comNota.map(linha)),
          semNota.length ? [
            h("h2", { class: "h3 indice-parciais" }, "Com algum bloco a conferir"),
            h("p", { class: "pequeno discreto" }, "Fora da ordem acima. O índice parcial é a média só dos blocos que já têm nota; o índice geral sai quando todos tiverem."),
            h("ul", { class: "indice-lista" }, semNota.map(linha))] : null),
        assembleias),
      h("section", { class: "bloco", id: "indice-como", "aria-labelledby": "t-indice-como" },
        h("h2", { id: "t-indice-como" }, "Como funciona"),
        h("div", { class: "cartao" },
          como.slice(1).map((c) => h("p", null, c)),
          BL.map((b) => h("div", { class: "indice-como-bloco" },
            h("h3", null, b.titulo),
            b.pergunta ? h("p", { class: "discreto" }, b.pergunta) : null,
            h("div", { class: "indice-dimensoes" },
              [["completude", "Completude: o que a fonte mostra"], ["facilidade", "Facilidade: como dá para obter"]].map(([d, titulo]) => h("div", null,
                h("h4", null, titulo),
                h("dl", { class: "indice-criterios" }, (b.criterios || []).filter((c) => c.dimensao === d).map((c) => [h("dt", null, c.nome), h("dd", null, c.como_pontua)]))))))),
          h("p", { class: "nota" }, "Os dados do índice, com todas as notas e provas: ", h("a", { href: "/dados/indice_transparencia.json" }, "indice_transparencia.json"), ". O robô confere as fontes a cada rodada de atualização."))),
    ];
  }

  // ------------------------------------------------------------------ série mês a mês e detalhe dos gastos de cada pessoa
  // No site publicado, a lista de todos (dados/indice/) vem sem a série mês a mês (p.t) e sem o detalhe dos gastos (p.dt):
  // cada pessoa tem o seu arquivo (dados/pessoa/<id>.json, feito pelo publicacao/gerar.mjs), baixado só ao abrir a
  // página dela. Direto de site/ (sem o gerar.mjs), o app lê os arquivos inteiros e p.t já está lá.
  const detalhes = new Map();
  function carregarDetalhe(p) {
    if (p.t) return Promise.resolve(p);
    if (p.k === "t") return carregarJudiciario().then(() => { if (!p.t) throw new Error("sem dados"); return p; });
    if (!detalhes.has(p.id)) {
      const pr = fetch(`/dados/pessoa/${encodeURIComponent(p.id)}.json`).then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
        .then((d) => { p.t = d.t || []; p.dt = d.dt || {}; return p; });
      pr.catch(() => detalhes.delete(p.id)); // se falhar, tenta de novo na próxima vez
      detalhes.set(p.id, pr);
    }
    return detalhes.get(p.id);
  }
  // enquanto o detalhe não chega: o topo do contracheque (nome, período, custo por mês e posição), que só usa a lista
  function previaPessoa(p) {
    const k = S.periodo || periodoPadrao(p), r = resumo(p, k), C = colegasDe(p, k);
    return h("article", { class: "cartao conta", id: "previa" },
      h("div", { class: "conta__topo conta__topo--pessoa" }, avatar(p, "g"),
        h("div", null, h("p", { class: "rotulo" }, "Contracheque"), h("h1", { class: "conta__nome" }, p.n),
          h("div", { class: "conta__sub" }, h("span", null, `${p.g} · ${partidoUF(p)}`), etiquetaCargo(p)))),
      resumoTopo(p, k, r, C, posicao(p, k), () => {}),
      h("p", { class: "carregando", role: "status" }, "Carregando o mês a mês e o detalhe dos gastos…"));
  }
  // página inicial ou página "interna" (político, estado, cidade, correções): nas internas, a abertura da página
  // inicial some e o título (h1) é o nome da pessoa, do estado ou da cidade (estilo.css: body.interna)
  // No "Entenda", as páginas internas mostram só os temas daquele tipo de página (index.html: data-para); os temas sem
  // data-para (como calculamos, "ganha mais que X%", o que ainda falta) aparecem sempre.
  function marcarPagina(interna, tipo) {
    document.body.classList.toggle("interna", interna);
    const t = document.getElementById("titulo-abertura");
    // as páginas internas vêm sem o texto da abertura (gerar.mjs): ao ir para a página inicial, ele volta
    if (t && !interna && !t.firstChild) t.append("Quanto ganha e quanto custa ", h("span", { class: "realce" }, "quem te representa?"));
    if (!interna) {
      const lide = document.querySelector(".abertura .lide"), rot = document.getElementById("rotulo-escolha");
      if (lide && !lide.textContent) lide.textContent = "Salário, auxílios e gastos de cada político, por mês, com a fonte oficial.";
      const esc = document.querySelector("section.escolha"); if (esc && !esc.hasAttribute("aria-labelledby")) esc.setAttribute("aria-labelledby", "rotulo-escolha");
      if (rot && !rot.textContent) rot.textContent = "Escolha um deputado, senador, ministro, governador ou a sua cidade";
    }
    if (t && !interna && t.tagName !== "H1") { const n = h("h1", { id: "titulo-abertura" }); n.append(...t.childNodes); t.replaceWith(n); }
    const li = document.getElementById("link-indice");
    if (li) { if (tipo === "indice") li.setAttribute("aria-current", "page"); else li.removeAttribute("aria-current"); }
    const lb = document.getElementById("link-balanco");
    if (lb) { if (tipo === "balanco") lb.setAttribute("aria-current", "page"); else lb.removeAttribute("aria-current"); }
    document.querySelectorAll("#entenda details[data-para]").forEach((d) => { d.hidden = !!tipo && tipo !== "balanco" && !d.dataset.para.split(" ").includes(tipo); });
  }

  // A chamada para o Balanço na página inicial e o link "ver no Balanço" no perfil de cada deputado federal e senador
  function chamadaBalanco() {
    return h("section", { class: "bloco bloco--chamada", "aria-label": "Balanço 2023–2026" },
      h("a", { class: "chamada-indice chamada-balanco", href: "/balanco", onclick: () => { S.origem = "inicio"; } },
        h("span", { class: "rotulo" }, "Balanço 2023–2026"),
        h("strong", null, "O que cada deputado federal e senador recebeu e o que o mandato usou desde fev/2023"),
        h("span", null, "O que recebeu, a cota parlamentar, outros gastos e equipe do gabinete, com a média por mês, por estado e por pessoa →")));
  }
  function linkBalancoPerfil(p) {
    if (!/^(dep|sen)-/.test(p.id) || (p.k !== "d" && p.k !== "s")) return null;
    return h("p", { class: "nota nota--balanco" }, "O mandato todo, com a média por mês e a de cada estado: ",
      h("a", { href: `/balanco?pessoa=${encodeURIComponent(p.id)}`, onclick: () => { S.origem = "perfil"; evento("abrir_balanco_perfil", { casa: p.k === "s" ? "Senado Federal" : "Câmara dos Deputados" }); } }, "ver no Balanço"), ".");
  }
  function render() {
    observadores.forEach((o) => o.disconnect()); observadores = [];
    botaoFlutuante(null);
    const app = $("#app");
    const p = S.sel ? S.porId.get(S.sel) : null;
    marcarPagina(!!(p || S.gov || S.cidade || S.extra || S.estaduais), p ? p.k : S.gov ? "gov" : S.cidade ? "cidade" : S.extra === "indice" || S.extra === "judiciario" || S.extra === "balanco" ? S.extra : null);
    if (p && !p.t) {
      document.title = tituloPessoa(p);
      // primeira visita: o resumo pronto do HTML (gerar.mjs, no período padrão) fica na tela; trocando de página ou com
      // outro período no endereço, a prévia feita aqui
      const k = S.periodo || periodoPadrao(p), pv = $("#previa", app);
      if (!pv || pv.dataset.id !== p.id || pv.dataset.k !== k) {
        app.textContent = "";
        app.append(add(previaPessoa(p), null));
        Object.assign($("#previa", app).dataset, { id: p.id, k });
      }
      navSecoes(["entenda", "fontes"]);
      Promise.all([carregarDetalhe(p), pedidoAtividade(p), pedidoBens(p)]).then(() => { if (S.sel === p.id) render(); }, () => {
        if (S.sel !== p.id) return;
        const st = $("#previa .carregando", app);
        if (st) { st.textContent = "Não foi possível carregar o mês a mês. "; st.append(h("button", { type: "button", class: "link-botao", onclick: () => render() }, "Tentar de novo")); }
      });
      return;
    }
    // primeira visita a uma página que espera mais dados (correções, índice, cidade): a página pronta do HTML (gerar.mjs)
    // fica na tela até eles chegarem, em vez de dar lugar a um "Carregando…" curto (a página não pula, e o rodapé não
    // sobe e desce). Trocando de página dentro do site, o "Carregando…" aparece como antes.
    const pronta = !S.carregado && (S.extra || S.cidade) && app.children.length ? [...app.children] : null;
    if (!pronta) app.textContent = "";
    const esperar = (texto) => { const e = h("p", { class: "discreto", hidden: !!pronta }, texto); app.append(e); return e; };
    const trocar = (espera, ...novos) => { if (pronta) pronta.forEach((n) => n.remove()); espera.replaceWith(...novos); };
    const falhou = (espera, texto) => { if (pronta) pronta.forEach((n) => n.remove()); espera.hidden = false; espera.textContent = texto; };
    if (S.extra === "correcoes") {
      document.title = "Correções | Contas do Poder";
      const espera = esperar("Carregando as correções…");
      navSecoes(["entenda", "fontes"]);
      carregarCorrecoes().then((C) => ((C.c || []).some((c) => (c.paginas || []).some((r) => /^cidade\//.test(r))) ? carregarCidades().then(() => C, () => C) : C)).then((C) => {
        if (!espera.isConnected) return; // já foi para outra página
        trocar(espera, secCorrecoes(C));
        navSecoes(["correcoes", "entenda", "fontes"]);
        rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar as correções."));
      return;
    }
    if (S.extra === "judiciario") {
      document.title = "Judiciário: quanto recebem os ministros dos tribunais superiores, o CNJ e a PGR | Contas do Poder";
      if (pronta) pronta.forEach((n) => n.remove());
      app.append(secJudiciario());
      navSecoes(["judiciario", "entenda", "fontes"]);
      rolarPendente();
      return;
    }
    if (S.extra === "dados-abertos") {
      document.title = "Dados abertos: baixe tudo | Contas do Poder";
      const espera = esperar("Carregando a lista dos arquivos…");
      navSecoes(["entenda", "fontes"]);
      carregarManifesto().then((M) => {
        if (!espera.isConnected) return; // já foi para outra página
        trocar(espera, secDadosAbertos(M));
        navSecoes(["dados-abertos", "entenda", "fontes"]);
        rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar a lista dos arquivos. Os dados e o código estão em github.com/jflaloux/contas-do-poder."));
      return;
    }
    if (S.extra === "sobre") {
      document.title = "Sobre e privacidade | Contas do Poder";
      const espera = esperar("Carregando…");
      navSecoes(["entenda", "fontes"]);
      carregarSobre().then((SB) => {
        if (!espera.isConnected) return; // já foi para outra página
        trocar(espera, secSobre(SB));
        navSecoes(["sobre", "entenda", "fontes"]);
        rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar a página. Escreva para contato@contasdopoder.com."));
      return;
    }
    if (S.extra === "como-calculamos") {
      document.title = "Como calculamos | Contas do Poder";
      const espera = esperar("Carregando…");
      navSecoes(["entenda", "fontes"]);
      carregarTexto("como-calculamos").then((CC) => {
        if (!espera.isConnected) return; // já foi para outra página
        trocar(espera, secSobre(CC, "como-calculamos"));
        navSecoes(["como-calculamos", "entenda", "fontes"]);
        rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar a página. Escreva para contato@contasdopoder.com."));
      return;
    }
    if (S.extra === "imprensa") {
      document.title = "Para a imprensa | Contas do Poder";
      const espera = esperar("Carregando…");
      navSecoes(["entenda", "fontes"]);
      carregarTexto("imprensa").then((IM) => {
        if (!espera.isConnected) return; // já foi para outra página
        trocar(espera, secSobre(IM, "imprensa"));
        navSecoes(["imprensa", "entenda", "fontes"]);
        rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar a página. Escreva para contato@contasdopoder.com."));
      return;
    }
    if (S.extra === "balanco") {
      document.title = "Balanço 2023–2026: o que cada deputado federal e senador recebeu e usou | Contas do Poder";
      const espera = esperar("Carregando o balanço…");
      navSecoes(["entenda", "fontes"]);
      carregarBalanco().then((B) => {
        if (!espera.isConnected) return; // já foi para outra página
        trocar(espera, secBalanco(B), h("section", { class: "bloco", id: "erro" }, avisoCorrecoes("balanco"))); // o aviso "esta página já foi corrigida" (correcoes.json, ref "balanco")
        navSecoes(["balanco", "entenda", "fontes"]);
        rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar o balanço. Os dados e o código estão em github.com/jflaloux/contas-do-poder."));
      return;
    }
    if (S.extra === "entenda" || S.extra === "fontes") {
      // as duas páginas de texto (O que é cada número, Fontes dos dados): na primeira visita, a página pronta do HTML; por dentro do site, busca a página
      const id = S.extra;
      document.title = id === "entenda" ? "O que é cada número: o que quer dizer cada termo do contracheque | Contas do Poder" : "Fontes dos dados: de onde vem cada número | Contas do Poder";
      navSecoes([]);
      if (document.getElementById(id)) { preencherEntenda(); rolarPendente(); return; }
      const espera = esperar("Carregando…");
      fetch(`/${id}`).then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.text(); }).then((html) => {
        const sec = new DOMParser().parseFromString(html, "text/html").getElementById(id);
        if (!sec) throw new Error("sem a seção");
        if (!espera.isConnected) return; // já foi para outra página
        trocar(espera, document.importNode(sec, true));
        preencherEntenda(); rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar a página. Escreva para contato@contasdopoder.com."));
      return;
    }
    if (S.extra === "atualizacao") {
      document.title = "Atualização dos dados: até que mês vai cada fonte | Contas do Poder";
      const espera = esperar("Carregando a situação das fontes…");
      navSecoes(["entenda", "fontes"]);
      carregarSituacao().then((SIT) => {
        if (!espera.isConnected) return; // já foi para outra página
        trocar(espera, secAtualizacao(SIT));
        navSecoes(["atualizacao", "entenda", "fontes"]);
        rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar a situação das fontes. Os dados e o código estão em github.com/jflaloux/contas-do-poder."));
      return;
    }
    if (S.extra === "indice") {
      document.title = "Índice de Transparência dos estados | Contas do Poder";
      const espera = esperar("Carregando o índice…");
      navSecoes(["entenda", "fontes"]);
      carregarIndice().then((I) => {
        if (!espera.isConnected) return; // já foi para outra página
        trocar(espera, ...secIndice(I));
        navSecoes(["indice", "indice-como", "entenda", "fontes"]);
        rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar o índice."));
      return;
    }
    if (S.estaduais) {
      const uf = S.estaduais, a = assembleiaUF(uf);
      const nUF = S.D.p.filter((q) => q.k === "a" && q.uf === uf && q.x).length;
      document.title = `Salário de ${uf === "DF" ? "deputado distrital" : "deputado estadual"} ${deUF(uf)}: ${assembleiaSemVerba(uf) ? "quanto ganha" : "quanto ganha e quanto custa"} cada um dos ${nUF} | Contas do Poder`;
      app.append(...[trilhaHTML([[`${maiuscula(depUF(uf))} ${deUF(uf)}`, null]]), secAssembleia(uf, true), secRanking(null, null, false, "Ver o ranking: quem custa mais e quem custa menos"),
        blocoErro(`${maiuscula(depUF(uf))} ${deUF(uf)}`, a ? fontesCasa(a).map(([t, u]) => [`${maiuscula(t)}: ${a.casa}`, u]) : [], `deputados-estaduais/${uf.toLowerCase()}`)].filter(Boolean));
      navSecoes(["assembleia", "ranking", "entenda", "fontes"], { assembleia: casaUF(uf), ranking: `Ranking da ${casaUF(uf)}` });
      rolarPendente();
      return;
    }
    if (S.gov) {
      const e = GOV.porUF[S.gov];
      document.title = `Salário do governador ${deUF(e.uf)}${incerto(e) ? "" : ` (${e.gov.n})`} | Contas do Poder`;
      app.append(...[trilhaHTML([["Governadores", "/governadores"], [ESTADOS[e.uf] || e.uf, null]]), linhaPosse(e), secGovernador(e), secAssembleia(e.uf),
        secCompartilhar(specGov(e), `A imagem e o texto mostram o salário do cargo ${deUF(e.uf)} e de onde vem o valor.`),
        recolherNoCelular(secGovernadores(e), "governadores-aqui", "Ver os governadores", true), blocoErro(`${tituloGov(e)} ${deUF(e.uf)}`, fontesGov(e), `governador/${e.uf.toLowerCase()}`)].filter(Boolean));
      navSecoes(["governador", "assembleia", "resumo", "governadores", "entenda", "fontes"], { assembleia: casaUF(e.uf) });
      botaoFlutuante(specGov(e), "#governador .estatisticas");
      rolarPendente();
      return;
    }
    if (S.cidade) {
      document.title = "Câmara Municipal · Contas do Poder";
      const espera = esperar("Carregando a câmara…");
      // a lista das cidades e, nas cidades de um estado com o arquivo do interior (PB, CE), a folha dele
      carregarCidades().then(() => {
        const c = /^cid-\d+$/.test(S.cidade) ? CID.porId.get(S.cidade) : CID.porSlug.get(S.cidade);
        return c ? Promise.all([!(camaraDe(c.cod) && prefeituraDe(c.cod)) ? Promise.all([carregarInterior(c.uf), carregarCargo(c.uf), carregarBens((c.uf || "").toLowerCase())]) : null, carregarReserva(c)]) : null;
      }).then(() => {
        if (!espera.isConnected) return; // já foi para outra página
        const c = /^cid-\d+$/.test(S.cidade) ? CID.porId.get(S.cidade) : CID.porSlug.get(S.cidade);
        if (!c) { falhou(espera, "Cidade não encontrada."); return; }
        if (location.pathname !== urlCidade(c)) { trocarEndereco(urlCidade(c) + location.hash); atualizarCanonico(); }
        entrarNaCidade(c);
        document.title = tituloCidade(c);
        trocar(espera, ...[trilhaHTML([["Cidades", "/cidades"], [ESTADOS[c.uf] || c.uf, `/cidades/${c.uf.toLowerCase()}`], [c.n, null]]), secCidade(c), (usaTribunal("prefeitura", c) ? null : secPrefeitura(c)) || secPrefeituraInterior(c) || secPrefeituraCargo(c), secBensInterior(c), camaraDe(c.cod) || prefeituraDe(c.cod) ? secRanking(null, null, false, "Ver o ranking: quem custa mais e quem custa menos") : null,
          secCompartilhar(specCidade(c), `A imagem e o texto mostram o custo da Câmara em ${c.ano}, pelas contas que a prefeitura entregou ao Tesouro Nacional (Siconfi).`),
          recolherNoCelular(secCamaras(c), "camaras-aqui", "Ver as cidades do estado e as capitais", true), blocoErro(`${c.n} (${c.uf})`, fontesCidade(c), `cidade/${c.cod}`)].filter(Boolean));
        navSecoes(["cidade", "prefeitura", "ranking", "resumo", "cidades", "entenda", "fontes"]);
        botaoFlutuante(specCidade(c), "#cidade .estatisticas");
        rolarPendente();
      }, () => falhou(espera, "Não foi possível carregar as câmaras."));
      return;
    }
    if (p) {
      const k = S.periodo || periodoPadrao(p);
      document.title = tituloPessoa(p);
      const papel = p.k === "j" ? S.porId.get((p.cg.find((c) => c.x) || p.cg[0]).id) || p : p;
      // governador e vice: sem gastos por pessoa, equipe, ranking nem a comparação com um parlamentar (que mostraria os
      // gastos dele como R$ 0, quando eles só não são publicados); a lista dos 27 está na página do estado
      app.append(...(p.k === "t" ? [trilhaHTML(trilhaItens(p)), secContracheque(p, k), blocoCompartilhar(specPessoa(p, k), "depois_contracheque", "Compartilhe este contracheque"), secMensal(p, k), secMesesJud(p, k), secResumo(p, k), blocoBaixar(p), blocoErro(p.n, fontesPessoa(p), p.id)]
        : p.k === "g" ? [trilhaHTML(trilhaItens(p)), secContracheque(p, k), blocoCompartilhar(specPessoa(p, k), "depois_contracheque", "Compartilhe este contracheque"), secMensal(p, k), secViagensG(p), secBens(p), secResumo(p, k), blocoBaixar(p), blocoErro(p.n, fontesPessoa(p), p.id)]
        : [trilhaHTML(trilhaItens(p)), secContracheque(p, k), blocoCompartilhar(specPessoa(p, k), "depois_contracheque", "Compartilhe este contracheque"), linkBalancoPerfil(p), secMensal(p, k), p.k === "v" ? secEquipe(p, k) || secEquipeVereador(p) : secEquipe(p, k), secCota(p, k), secAtividade(p), secRanking(papel, k, p.k === "j"), secComparar(p, k), secBens(p), secResumo(p, k), blocoBaixar(p), blocoErro(p.n, fontesPessoa(p), p.id)]).filter(Boolean));
      navSecoes(["contracheque", "mes-a-mes", "viagens", "meses-jud", "equipe", "cota", "atividade", "ranking", "comparar", "resumo", "entenda", "fontes"]);
      botaoFlutuante(specPessoa(p, k), "#contracheque .conta__resumo");
    } else {
      document.title = TITULO_INICIAL;
      if (S.naoAchada) app.append(h("p", { class: "aviso" }, "Não achamos esta página. Procure pelo nome acima ou veja os destaques abaixo."));
      // no celular, as seções longas da inicial ficam com o título e um "Ver ..." (no computador, abertas); a busca de cidade e os três números ficam à vista
      app.append(...[chamadaBalanco(), secTipicos(), secBrasil(), secAtalhos(), recolherNoCelular(secGoverno(), "governo", "Ver o presidente, o vice e os ministros"), recolherNoCelular(secGovernadores(null), "governadores", "Ver os governadores"),
        recolherNoCelular(secJudiciarioInicio(), "judiciario-inicio", "Ver os tribunais superiores"), secCamaras(null), rankingInicio(), recolherNoCelular(secResumoGeral(), "resumo", "Ver o resumo para compartilhar")].filter(Boolean));
      navSecoes(["tipico", "governo", "governadores", "judiciario-inicio", "cidades", "ranking", "resumo", "entenda", "fontes"]);
    }
    rolarPendente();
  }
  // voltar/avançar do navegador e # digitado na barra de endereço (inclusive os links antigos, /#dep-220639)
  window.addEventListener("popstate", () => aplicarEndereco("voltar"));
  window.addEventListener("hashchange", () => aplicarEndereco("voltar"));
  // links internos (href="/..."): troca de página sem recarregar. Ctrl/Cmd+clique e botão do meio abrem em outra aba.
  // leitor de tela: cada <th> diz se é de coluna (no thead) ou de linha (no tbody). As tabelas são montadas em muitos lugares;
  // o observador marca as que entram na página (a legenda vem do aria-label da região de rolagem que envolve cada tabela)
  function escopoTabelas() {
    const marcar = () => document.querySelectorAll("#app th:not([scope])").forEach((t) => t.setAttribute("scope", t.closest("thead") ? "col" : t.closest("tbody") ? "row" : "col"));
    let agendado = false;
    new MutationObserver(() => { if (agendado) return; agendado = true; requestAnimationFrame(() => { agendado = false; marcar(); }); }).observe($("#app"), { childList: true, subtree: true });
    marcar();
  }
  // pular para o conteúdo, tema claro/escuro e impressão: não dependem dos dados e funcionam desde o primeiro quadro
  function ligarConforto() {
    // a linha da posse some em 01/02/2027 também no HTML pronto que o app não redesenha (/governadores), antes do build que a tira
    const posse = document.getElementById("atualizado-posse");
    if (posse && hojeBR() > "2027-01-31") posse.remove();
    // o "#app" do link de pular não pode virar um endereço (o app lê o # como seção): o foco vai direto para o conteúdo
    const pular = $("#pular");
    if (pular) pular.addEventListener("click", (ev) => { ev.preventDefault(); const a = $("#app"); if (a) { a.focus({ preventScroll: true }); a.scrollIntoView(); } });
    // tema: o escolhido fica só neste navegador (localStorage, não é cookie); sem escolha, vale o do sistema
    const raiz = document.documentElement, mq = window.matchMedia ? matchMedia("(prefers-color-scheme: dark)") : null;
    const escuro = () => (raiz.dataset.theme ? raiz.dataset.theme === "dark" : !!(mq && mq.matches));
    const botoes = [...document.querySelectorAll("[data-tema-botao]")];
    const pintar = () => botoes.forEach((b) => {
      const e = escuro(), explicito = !!raiz.dataset.theme;
      b.dataset.escuro = e ? "1" : "0";
      b.setAttribute("aria-label", e ? "Mudar para o tema claro" : "Mudar para o tema escuro");
      const t = b.querySelector(".tema-texto");
      if (t) t.textContent = `Tema: ${explicito ? (e ? "escuro" : "claro") : "automático"} (trocar para ${e ? "claro" : "escuro"})`;
    });
    botoes.forEach((b) => b.addEventListener("click", () => {
      const novo = escuro() ? "light" : "dark";
      raiz.setAttribute("data-theme", novo);
      try { localStorage.setItem("tema", novo); } catch (e) { /* sem armazenamento: vale até recarregar */ }
      evento("trocar_tema", { tema: novo === "dark" ? "escuro" : "claro" });
      pintar();
    }));
    if (mq && mq.addEventListener) mq.addEventListener("change", pintar);
    pintar();
    // impressão e PDF: os blocos recolhidos abrem para sair no papel e voltam ao que eram depois
    let abertos = [];
    window.addEventListener("beforeprint", () => { abertos = [...document.querySelectorAll("#app details:not([open])")]; abertos.forEach((d) => { d.open = true; }); });
    window.addEventListener("afterprint", () => { abertos.forEach((d) => { d.open = false; }); abertos = []; });
  }
  function ligarLinksInternos() {
    document.addEventListener("click", (ev) => {
      if (ev.defaultPrevented || ev.button !== 0 || ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
      const a = ev.target.closest && ev.target.closest("a[href]");
      if (!a || (a.target && a.target !== "_self") || a.hasAttribute("download")) return;
      const href = a.getAttribute("href");
      if (!href.startsWith("/") || href.startsWith("//")) return;
      if (paginaDeCargo(decodeURIComponent(href.split(/[?#]/)[0]).replace(/^\/+|\/+$/g, "").toLowerCase())) return; // página pronta: o navegador abre
      ev.preventDefault();
      navegar(href);
    });
  }

  // dados.json (Congresso e governo), camaras.json (vereador por vereador), prefeituras.json, governadores.json e
  // assembleias.json (deputado estadual por deputado estadual); se um dos outros falhar, o site segue sem ele. No site publicado, dados.json e camaras.json vêm da versão leve
  // (dados/indice/, sem a série mês a mês e o detalhe dos gastos de cada um: ver carregarDetalhe); direto de site/, os
  // arquivos inteiros. (O Cloudflare Pages e o servir.mjs devolvem a página inicial, e não um erro, para arquivo que
  // não existe: o r.json() falha e vale o arquivo inteiro.)
  const lerJSON = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); });
  const leve = (arq) => lerJSON(`/dados/indice/${arq}`).catch(() => lerJSON(`/dados/${arq}`));
  ligarConforto();
  // Página de deputado, senador ou ministro (o HTML traz <meta name="dados-leve">): só o essencial vem de saída (deputados, senadores e
  // governo federal, Prefeituras, governadores e endereços). Câmaras, Assembleias, Judiciário e governadores como pessoas (~200 KB) só
  // vêm quando alguém precisa deles: ao buscar, ao chegar perto do ranking, ao abrir o guia ou ao ir para outra página (garantirTudo).
  // Qualquer outra página carrega tudo, como antes.
  const LEVE = !!document.querySelector('meta[name="dados-leve"]');
  S.completo = !LEVE;
  const lerResto = () => Promise.all([
    leve("camaras.json").catch(() => null),
    leve("assembleias.json").catch(() => null),
    lerJSON("/dados/indice/governadores-pessoas.json").catch(() => null),
    leve("judiciario.json").catch(() => null),
  ]);
  // põe no S.D o que veio do resto (Câmaras, Assembleias, governadores como pessoas, Judiciário) e refaz as ligações entre as pessoas
  function integrarResto(D, [camaras, assembleias, govPessoas, judiciario]) {
    const antes = D.p.length;
    juntarMunicipal(D, camaras, "cidades");
    juntarMunicipal(D, assembleias, "estados", "estados", "a");
    if (govPessoas && GOV.e.length) {
      GOVP.meta = govPessoas.meta;
      Object.assign(D.meta.categorias, govPessoas.meta.categorias || {});
      D.p.push(...govPessoas.p);
      // build de antes da posse e navegador depois dela: quem saiu deixa de contar como "no cargo" e ganha a data de saída (a página de quem entra só existe no build seguinte)
      for (const p of govPessoas.p) {
        const e = GOV.porUF[p.uf];
        if (!e || !e.posse || !p.x) continue;
        if ((e.gov && e.gov.id === p.id) || (e.vice && e.vice.id === p.id)) continue;
        p.x = 0;
        const u = p.cg && p.cg[p.cg.length - 1];
        if (u && !u[2]) u[2] = e.posse;
      }
    }
    // Judiciário: a lista leve (ou, direto de site/, o arquivo inteiro, que já traz o mês a mês)
    if (judiciario && judiciario.p) {
      JUD.meta = judiciario.meta;
      Object.assign(D.meta.categorias, judiciario.meta.categorias || {});
      judiciario.p.forEach((p) => { p.k = "t"; D.p.push(p); });
    }
    // cada Assembleia com o código IBGE do estado (o mesmo do cid de cada deputado)
    D.p.forEach((p) => { if (p.k === "a" && CAM.estados[p.uf]) { CAM.estados[p.uf].cod = p.cid; CAM.estadosCod[String(p.cid)] = CAM.estados[p.uf]; } });
    D.p.slice(antes).forEach((p) => S.porId.set(p.id, p));
    if (judiciario && judiciario.p && judiciario.p.some((p) => p.t)) JUD.completo = Promise.resolve(guardarJudiciario(judiciario));
    // vereador que está (ou esteve) na Prefeitura: a ligação vem do lado da Prefeitura; faz a volta
    D.p.forEach((p) => { const q = (p.k === "p" || p.k === "g") && p.rel && S.porId.get(p.rel); if (q && !q.rel) q.rel = p.id; });
  }
  let restoPedido = null;
  function garantirTudo() {
    if (S.completo) return Promise.resolve();
    if (!restoPedido) {
      restoPedido = lerResto().then((r) => {
        integrarResto(S.D, r);
        S.completo = true;
        montarChips(); // os números da abertura, agora com todos os grupos
        document.dispatchEvent(new Event("dados-completos"));
      });
    }
    return restoPedido;
  }
  // a página de agora só precisa do essencial? (deputado, senador ou ministro, sem ligação com alguém de outro grupo)
  function rotaLeve() {
    const caminho = decodeURIComponent(location.pathname).replace(/^\/+|\/+$/g, "").replace(/\.html$/, "").toLowerCase();
    if (!caminho) return false;
    if (caminho === "balanco" || caminho === "entenda" || caminho === "fontes" || paginaDeCargo(caminho)) return true; // só precisa da lista de deputados e senadores (fotos) e do balanco.json
    const id = END.porCaminho.get(caminho) || (S.porId.has(caminho) ? caminho : null) || END.antigos[caminho];
    const p = id && S.porId.get(id);
    return !!p && /^(dep|sen|exe)-/.test(p.id) && (!p.rel || S.porId.has(p.rel));
  }
  Promise.all([
    leve("dados.json"),
    lerJSON("/dados/prefeituras.json").catch(() => null),
    lerJSON("/dados/governadores.json").catch(() => null),
    lerJSON("/dados/enderecos.json").catch(() => null),
    LEVE ? Promise.resolve([null, null, null, null]) : lerResto(),
  ])
    .then(([D, prefeituras, governadores, enderecos, resto]) => {
      if (enderecos) {
        for (const [id, cam] of Object.entries(enderecos.p || {})) { END.porId.set(id, cam); END.porCaminho.set(cam, id); }
        END.antigos = enderecos.antigos || {};
      }
      if (governadores) { GOV.meta = governadores.meta; GOV.e = governadores.e; aplicarPosse(GOV.e, hojeBR()); GOV.e.forEach((e) => { GOV.porUF[e.uf] = e; }); }
      juntarMunicipal(D, prefeituras, "prefeituras");
      S.D = D;
      D.p.forEach((p) => S.porId.set(p.id, p));
      integrarResto(D, resto);
      montarCabecalho();
      ligarLinksInternos();
      escopoTabelas();
      aplicarEndereco("inicio");
      S.carregado = true;
    })
    .catch((e) => {
      const app = $("#app");
      app.textContent = "";
      app.append(h("p", { class: "aviso" }, `Não foi possível carregar os dados (${e.message}). Se você abriu o arquivo direto do computador, rode "node publicacao/gerar.mjs && node publicacao/servir.mjs" e acesse http://localhost:8000.`));
      console.error(e);
    });
})();
