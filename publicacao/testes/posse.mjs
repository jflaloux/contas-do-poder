#!/usr/bin/env node
// A posse dos governadores e vices eleitos em 2026 (06/01/2027, EC 111/2021): o build da véspera mostra o eleito numa linha e não cria a página dele;
// o build do dia troca o governador no mesmo endereço, põe quem saiu no histórico e cria a página do eleito. Dois caminhos dão o mesmo resultado:
// o arquivo de hoje (com o bloco "el") com a data de 06/01 e o arquivo que o robô grava no dia da posse (sem "el").
// Uso: node publicacao/testes/posse.mjs   (faz 14 builds numa pasta de fora, 9 sem o .venv; 1 min 28 s no Mac do projeto; não toca em publicar/ nem em publicacao/lastmod.json)
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const RAIZ = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
// Os casos rodam num processo filho; este, de fora, apaga a pasta temporária no fim, também quando o teste falha ou é interrompido (Ctrl-C, SIGTERM).
// Os casos são síncronos (spawnSync): um aviso de parada não seria atendido dentro deles.
if (!process.env.POSSE_TMP) {
  const pasta = fs.mkdtempSync(path.join(os.tmpdir(), "posse-"));
  const filho = spawn(process.execPath, [fileURLToPath(import.meta.url)], { stdio: "inherit", detached: true, env: { ...process.env, POSSE_TMP: pasta, POSSE_PASTA: pasta, POSSE_PAI: String(process.pid) } });
  let parado = 0;
  for (const [sinal, n] of [["SIGHUP", 1], ["SIGINT", 2], ["SIGTERM", 15]]) process.on(sinal, () => { parado = 128 + n; try { process.kill(-filho.pid, "SIGKILL"); } catch { /* já saiu */ } });
  const codigo = await new Promise((fim) => { filho.on("error", () => fim(1)); filho.on("exit", (c) => fim(c ?? 1)); });
  fs.rmSync(pasta, { recursive: true, force: true, maxRetries: 5 });
  process.exit(parado || codigo);
}
const tmp = process.env.POSSE_TMP;
// Um kill -9 no processo de fora (ou no grupo dele) não passa pelos avisos acima e não alcança este, que está em outro grupo: antes de cada build, ele
// confere se quem o abriu ainda vive e, se não, sai apagando a pasta desta rodada (nunca as de outras)
const paiVive = () => {
  const pai = Number(process.env.POSSE_PAI);
  if (tmp === process.env.POSSE_PASTA) return process.ppid === pai; // o filho direto: sem o pai, o sistema troca o ppid na hora
  try { process.kill(pai, 0); return true; } catch { return false; } // a cópia com o estado solto, um processo abaixo
};
const conferirPai = () => { if (!paiVive()) process.exit(1); };
process.on("exit", () => { if (!paiVive()) fs.rmSync(process.env.POSSE_PASTA, { recursive: true, force: true, maxRetries: 5 }); });
// Estado segurado (rotina/segurar_posse.py): os casos usam uma cópia do projeto, onde o comando segura ou solta sem tocar em nada daqui
const PY = path.join(RAIZ, ".venv", "bin", "python");
const SEGURAR = fs.existsSync(path.join(RAIZ, "rotina", "segurar_posse.py")) && fs.existsSync(PY);
// dados/cache e dados/brutos (os arquivos baixados e os de cada fonte, fora do Git, uns 2 GB) ficam fora da cópia: o teste não os lê
const FORA = new Set(["cache", "brutos"].map((p) => path.join(RAIZ, "dados", p)));
const copiar = (nome) => {
  const c = path.join(tmp, nome);
  for (const p of ["coleta", "dados", "publicacao", "rotina", "site", "coletar.py"]) fs.cpSync(path.join(RAIZ, p), path.join(c, p), { recursive: true, filter: (x) => !FORA.has(x) && !/(__pycache__|node_modules)$/.test(x) });
  fs.symlinkSync(path.join(RAIZ, ".venv"), path.join(c, ".venv"));
  return c;
};
const segurar = (raiz, uf, quando) => {
  const r = spawnSync(path.join(raiz, ".venv", "bin", "python"), ["rotina/segurar_posse.py", uf, quando], { cwd: raiz, encoding: "utf8" });
  assert.equal(r.status, 0, `segurar_posse ${uf} ${quando}: ${(r.stderr || r.stdout).slice(-400)}`);
};
// com um estado segurado de verdade, os casos abaixo (os do planejado) rodam numa cópia em que ele foi solto
const HA_SEGURADO = JSON.parse(fs.readFileSync(path.join(RAIZ, "dados", "governadores", "governadores.json"), "utf8")).filter((e) => e.posse_segurada).map((e) => e.uf);
if (HA_SEGURADO.length) {
  assert.ok(SEGURAR, "há estado segurado e falta rotina/segurar_posse.py ou o .venv");
  const c = copiar("solta");
  for (const uf of HA_SEGURADO) segurar(c, uf, "2027-01-06");
  console.log(`estado segurado (${HA_SEGURADO.join(", ")}): o teste roda numa cópia com a posse planejada`);
  fs.mkdirSync(path.join(tmp, "dentro"));
  const r = spawnSync(process.execPath, [path.join(c, "publicacao", "testes", "posse.mjs")], { stdio: "inherit", env: { ...process.env, POSSE_TMP: path.join(tmp, "dentro") } });
  process.exit(r.status ?? 1);
}
const build = (nome, hoje, dados, raiz = RAIZ) => {
  conferirPai();
  const saida = path.join(tmp, nome);
  const r = spawnSync(process.execPath, [path.join(raiz, "publicacao", "gerar.mjs")], { env: { ...process.env, GERAR_SAIDA: saida, GERAR_HOJE: hoje, ...(dados ? { GERAR_DADOS: dados } : {}) }, encoding: "utf8", maxBuffer: 1e8 });
  assert.equal(r.status, 0, `build ${nome} falhou: ${(r.stderr || r.stdout).slice(-400)}`);
  return saida;
};
const ler = (saida, caminho) => fs.readFileSync(path.join(saida, `${caminho}.html`), "utf8");
const titulo = (h) => (/<title>([^<]*)<\/title>/.exec(h) || [])[1];
const descricao = (h) => (/<meta name="description" content="([^"]*)"/.exec(h) || [])[1];
const GOV = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "governadores.json"), "utf8")).e;
const al = GOV.find((e) => e.uf === "AL"), ac = GOV.find((e) => e.uf === "AC");
assert.ok(al.el && ac.el, "o arquivo de hoje precisa ter o bloco el (este teste vale até a rodada que o troca)");
const velho = al.gov.n, novo = al.el.gov.n;
const pagVelho = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "enderecos.json"), "utf8")).p[al.gov.id];
const semSaber = !!(al.recebe && al.recebe.incerto); // em exercício, sem saber se recebe o subsídio do cargo (Alagoas, 12/2026)

// 05/01/2027: ainda é o governador de hoje, com a linha do eleito
const antes = build("antes", "2027-01-05");
let h = ler(antes, "governador/al");
if (semSaber) assert.equal(titulo(h), "Salário do governador de Alagoas | Contas do Poder", "véspera: sem saber o que ele recebe, o título não leva o nome");
else assert.match(titulo(h), new RegExp(`\\(${velho}\\)`), "véspera: o título leva o governador de hoje");
assert.match(h, new RegExp(`id="gov-eleito"><strong>Eleito para 2027–2030: ${novo} \\([A-Z]+\\), com posse em 06/01/2027`), "véspera: a linha do eleito");
assert.ok(!fs.existsSync(path.join(antes, "jhc.html")), "véspera: o eleito não ganha página");
assert.doesNotMatch(ler(antes, "governadores"), /<tr><td><a href="\/governador\/al">Alagoas<\/a><small class="tabela-gov__obs">JHC/, "véspera: a lista não troca o governador");
assert.match(ler(antes, "governadores"), new RegExp(`Alagoas</a><small class="tabela-gov__obs">${velho}[^<]*Eleito para 2027–2030: ${novo}`), "véspera: a lista traz o eleito ao lado");
// Pernambuco: a lei nova vale desde 01/01/2027, então na véspera o valor dela já é o salário de hoje, com a lei e a data, e nada a anuncia como futura
{
  const pe = ler(antes, "governador/pe");
  assert.match(pe, /<tr><td>Subsídio do cargo de governadora(?:(?!<\/tr>)[\s\S])*?R\$\s35\.000,00<small class="tabela-gov__obs">desde jan\/2027</, "PE, véspera: R$ 35.000 é o salário de hoje");
  assert.match(pe, /<tr><td>jan\/2027<\/td><td>Governadora<\/td><td class="num">R\$\s35\.000,00<\/td><td>Lei<\/td><td>Lei nº 19\.381, de 11\/12\/2026(?:(?!<\/tr>)[\s\S])*?a partir de 01\/01\/2027/, "PE, véspera: a lei e a data");
  assert.doesNotMatch(pe, /A lei do mandato novo fixa/, "PE, véspera: sem anúncio de lei futura");
}
// Mato Grosso do Sul: a lei só vale a partir de 06/01/2027. Na véspera ela é anunciada, com a data uma vez só, e o valor em vigor é o de antes
{
  const ms = ler(antes, "governador/ms"), aviso = (/<p[^>]*id="gov-eleito">(?:(?!<\/p>)[\s\S])*<\/p>/.exec(ms) || [""])[0];
  assert.match(aviso, /A lei do mandato novo fixa o subsídio do cargo em R\$\s41\.845 por mês \(Lei nº 6\.684.{0,160}a partir de 06\/01\/2027\)/, "MS, véspera: a lei futura, com o valor e a data");
  assert.equal((aviso.match(/a partir de/g) || []).length, 1, "MS, véspera: a data uma vez só");
  assert.match(ms, /<tr><td>Subsídio do cargo de governador(?:(?!<\/tr>)[\s\S])*?R\$\s35\.462,27<small class="tabela-gov__obs">desde jan\/2019</, "MS, véspera: R$ 35.462,27 em vigor");
}
const MIN = /Quem tomou posse em janeiro de 2027 aparece quando o Portal da Transparência publicar o mês/;
assert.match(ler(antes, "ministros"), MIN, "05/01: /ministros avisa que quem tomou posse ainda não aparece");
assert.equal(titulo(ler(antes, "ministros")), "Salário de ministro: quanto ganha cada um do governo federal | Contas do Poder", "05/01: título sem o número");
assert.match(ler(antes, "governador/ac"), /Reeleita? para 2027–2030|Eleita para 2027–2030/, "véspera: a linha vale também onde o eleito é quem já governa");

// 06/01/2027, pelo arquivo de hoje (com "el")
const depois = build("depois", "2027-01-06");
h = ler(depois, "governador/al");
assert.equal(titulo(h), `Salário do governador de Alagoas (${novo}) | Contas do Poder`, "posse: o título leva o nome novo, sem ano e sem 'novo salário'");
assert.doesNotMatch(descricao(h), /novo salário|posse/, "posse: a descrição também não");
assert.ok(!/id="gov-eleito"/.test(h), "posse: a linha do eleito some");
assert.match(h, new RegExp(`<strong>${velho}</strong>[\\s\\S]{0,800}06/01/2027`), "posse: quem saiu fica em 'quem governou', com a data de saída");
assert.ok(fs.existsSync(path.join(depois, "jhc.html")), "posse: o eleito ganha a página");
const saiu = ler(depois, pagVelho);
if (semSaber) {
  assert.equal(titulo(saiu), `${velho}, governador em exercício de Alagoas, de 2026 a 2027 | Contas do Poder`, "quem saiu sem pagamento: o título diz o período e não promete valor");
  assert.doesNotMatch(saiu, /quanto (recebe|recebeu)|Contracheque do cargo/i, "quem saiu sem pagamento: nada promete valor");
  // Rio e Roraima não mudam: quem tem pagamento (do tribunal ou da folha) segue com "quanto recebe"
  for (const c of ["ricardo-couto", "soldado-sampaio"]) { const f = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "enderecos.json"), "utf8")).p[c === "ricardo-couto" ? "gov-rj-ricardo-couto" : "gov-rr-soldado-sampaio"]; assert.match(titulo(ler(antes, f)), /\(.+\): quanto recebe /, `${f}: título de sempre`); assert.match(ler(antes, f), /Contracheque do cargo/, `${f}: selo de sempre`); }
  assert.match(descricao(saiu), /^Governador em exercício de Alagoas de \d{2}\/\d{2}\/2026 a \d{2}\/\d{2}\/2027\. Não há pagamentos a .+ na folha do governo do Estado publicada até [a-z]{3} de \d{4}\.$/, "quem saiu sem pagamento na folha: a descrição diz até que mês");
  assert.ok(descricao(saiu).length <= 155, `descrição longa: ${descricao(saiu).length}`);
} else {
  assert.match(titulo(saiu), /\(governador de Alagoas, de 2023 a 2027\): quanto recebeu/, "quem saiu: o título diz o período, não o presente");
  assert.doesNotMatch(descricao(saiu), /governa |é o governador/, "quem saiu: a descrição não fala no presente");
}
// Alagoas sem saber o que o governador em exercício recebe: nada diz nem sugere que recebe o subsídio; da saída do vice, só o mês
if (semSaber) {
  const frase = `Não sabemos se ${velho} recebe esse valor ou o de deputado estadual: ele assumiu sem a titularidade do cargo.`;
  const est = ler(antes, "governador/al"), pes = ler(antes, pagVelho);
  assert.ok(est.includes(`o ${/o (\d+º) maior/.exec(est)[1]} maior entre os 27 estados. ${frase}`), "o alto da página diz que não sabemos, logo depois do valor");
  assert.match(est, /<small class="tabela-gov__obs">não sabemos se ele recebe esse valor</, "a linha do cargo, na tabela");
  assert.match(est, /<td>Vice-governador<small class="tabela-gov__obs">cargo vago hoje</, "o vice está vago");
  const quem = /id="gov-quem">[\s\S]*?<\/section>/.exec(est)[0];
  assert.match(quem, /<td>out\/2026<\/td>/, "a saída do vice só com o mês");
  assert.equal((quem.match(/>Fonte oficial&nbsp;↗</g) || []).length, al.oc.filter((o) => o.u).length, "a fonte oficial em cada linha que a tem, e só nelas");
  assert.doesNotMatch(quem, /<small class="tabela-gov__obs">\s*<\/small>/, "linha sem fonte nem observação: nada");
  assert.equal(descricao(pes), `${velho} exerce o cargo de governador de Alagoas desde 06/12/2026. Não sabemos se recebe o subsídio de governador ou o de deputado estadual.`);
  assert.equal(titulo(est), "Salário do governador de Alagoas | Contas do Poder", "o título da página do estado não leva o nome");
  assert.equal(titulo(pes), `${velho}, governador em exercício de Alagoas | Contas do Poder`, "o título não promete valor");
  assert.doesNotMatch(pes, /quanto (recebe|ganha)/i, "a página da pessoa não promete valor");
  assert.match(pes, /<p class="rotulo">Governo de Alagoas<\/p>/, "sem pagamento: não há contracheque");
  assert.doesNotMatch(pes, /Contracheque do cargo/i);
  assert.ok(pes.includes(al.recebe.texto), "a página da pessoa diz o que não sabemos");
  assert.doesNotMatch(pes, /34\.26[23]|34262/, "a página da pessoa não leva o valor do cargo");
  for (const saida of [antes, depois]) for (const c of ["governador/al", "governadores", "ronaldo-lessa", "paulo-dantas", pagVelho]) {
    assert.doesNotMatch(ler(saida, c), /09\/10\/2026|9 de outubro/, `${c}: da saída do vice só se mostra o mês`);
  }
  // quem tem só o mês da saída (am): o dia não aparece na linha de "quem governou" (em nenhuma das duas datas do arquivo)
  for (const q of al.oc.filter((o) => o.am)) {
    const linha = quem.split("<tr>").find((t) => t.includes(`<strong>${q.n}</strong>`)) || "";
    assert.ok(linha.endsWith(`<td>${["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"][Number(q.ate.slice(5, 7)) - 1]}/${q.ate.slice(0, 4)}</td></tr>`) || linha.includes(`/${q.ate.slice(0, 4)}</td></tr>`) && !linha.includes(`<td>${q.ate.split("-").reverse().join("/")}</td></tr>`), `${q.n}: só o mês da saída`);
  }
  assert.doesNotMatch(ler(depois, "governador/al"), /Não sabemos se/, "posse: a frase do que não sabemos some");
  assert.match(ler(depois, "governador/al"), /Célia Rocha/, "posse: a vice eleita");
}
// reeleito: uma linha só em 'quem governou', e a página dele segue
h = ler(depois, "governador/ac");
const nomeAc = ac.el.gov.n, linhas = (h.match(new RegExp(`<strong>${nomeAc}</strong>`, "g")) || []).length;
assert.equal(linhas, ac.oc.filter((o) => o.id === ac.el.gov.id).length, "reeleito: o mandato novo não vira outra linha (continua uma só por cargo)");
// reeleito: uma linha por pessoa e cargo em 'quem governou' em todos os estados (a junção não depende de as linhas serem vizinhas)
for (const e of GOV.filter((x) => x.el)) {
  const sec = (/id="gov-quem">[\s\S]*?<\/section>/.exec(ler(depois, `governador/${e.uf.toLowerCase()}`)) || [""])[0];
  const esperadas = new Set(e.el.oc.map((o) => `${o.id}|${o.c}`)).size, linhasTab = (sec.match(/<tr><td><strong>/g) || []).length;
  assert.equal(linhasTab, esperadas, `${e.uf}: 'quem governou' devia ter ${esperadas} linhas (uma por pessoa e cargo) e tem ${linhasTab}`);
}
// a linha juntada leva o partido mais recente e a observação da linha nova ("Reeleito em 2026", "Eleita em 2026"), em todos os estados
for (const e of GOV.filter((x) => x.el)) {
  const sec = (/id="gov-quem">[\s\S]*?<\/section>/.exec(ler(depois, `governador/${e.uf.toLowerCase()}`)) || [""])[0], ultimas = new Map();
  for (const o of e.el.oc) ultimas.set(`${o.id}|${o.c}`, o);
  for (const o of ultimas.values()) {
    if (o.pt) assert.ok(sec.includes(`<strong>${o.n}</strong> (${o.pt})`), `${e.uf}: ${o.n} devia aparecer com o partido ${o.pt} em 'quem governou'`);
    if (o.obs && !o.ate) assert.ok(sec.includes(o.obs), `${e.uf}: ${o.n} devia ter a observação "${o.obs}"`);
  }
}
// o RJ depois da posse: a frase do salário não fala do governador em exercício pago pelo tribunal
assert.doesNotMatch(ler(depois, "governador/rj"), /não recebe esse valor/, "RJ: sem a frase do governador em exercício");
// C-031: a descrição das 27 páginas de governador: o valor do dia e desde quando, e o que a página tem (folha, vice, secretários)
for (const [saida, dia] of [[antes, "05/01"], [depois, "06/01"]]) for (const e of GOV) {
  const d = descricao(ler(saida, `governador/${e.uf.toLowerCase()}`)), x = dia === "06/01" && e.el ? { ...e, ...e.el, recebe: e.el.recebe } : e;
  assert.ok(d.length <= 155, `${dia} ${e.uf}: descrição com ${d.length} caracteres`);
  if (x.recebe) { assert.match(d, /é o subsídio do cargo/, `${dia} ${e.uf}: quem não recebe o subsídio diz isso`); continue; }
  const folha = (x.m || []).some((m) => m[1] === "gov");
  // "desde" é o do começo do valor; sem ele, onde as normas lidas não mostram o começo (v[5]; os casos estão no bloco abaixo)
  const semComeco = x.v[5] === 1;
  // o mês do "desde" deste estado: o da primeira linha seguida do cargo com o mesmo valor; a descrição não traz outro ano de 2027 além dele
  let ini = x.v[1];
  for (const l of (e.h || []).filter((l) => l[0] === "gov" && l[1] <= x.v[1]).sort((a, b) => b[1] - a[1])) { if (Math.abs(l[2] - x.v[0]) >= 0.005) break; ini = l[6] === 1 ? null : l[1]; }
  const desde = semComeco || x.v[2] === "imprensa" || !ini ? "" : `, desde ${"jan fev mar abr mai jun jul ago set out nov dez".split(" ")[(ini % 100) - 1]}/${Math.floor(ini / 100)}`;
  assert.ok(d.startsWith(`R$ ${Math.round(x.v[0]).toLocaleString("pt-BR")} por mês, bruto${desde}: o salário`), `${dia} ${e.uf}: esperado "bruto${desde}": ${d}`);
  assert.doesNotMatch(desde ? d.replace(desde, "") : d, /2027/, `${dia} ${e.uf}: 2027 na descrição fora do "desde": ${d}`);
  const linha = (/<tr><td>Subsídio do cargo de governador[\s\S]*?<\/tr>/.exec(ler(saida, `governador/${e.uf.toLowerCase()}`)) || [""])[0];
  assert.equal(/>desde /.test(linha), !semComeco, `${dia} ${e.uf}: o "desde" na tabela dos salários`);
  assert.equal(/Veja o que foi pago mês a mês na folha/.test(d), folha, `${dia} ${e.uf}: folha`);
  assert.equal(/os secretários/.test(d), !!x.vs, `${dia} ${e.uf}: secretários`);
  assert.equal(/o vice/.test(d), !!x.vv, `${dia} ${e.uf}: vice`);
  // a concordância segue quem está no cargo no dia (a governadora, o governador em exercício)
  const quem = x.gov.ex ? "do governador em exercício" : x.gov.fem ? "da governadora" : "do governador";
  assert.ok(d.includes(`: o salário ${quem} `), `${dia} ${e.uf}: ${quem}: ${d}`);
}
// O começo de cada valor, na véspera e no dia da posse: AP, MT, PR (só o governador) e RJ sem "desde"; a linha nova que repete o valor não vira começo
const bloco = (h, id) => (new RegExp(`id="${id}">[\\s\\S]*?</section>`).exec(h) || [""])[0];
const linhaDe = (h, cargo) => (new RegExp(`<tr><td>(?:${cargo})[\\s\\S]*?</tr>`).exec(bloco(h, "gov-salarios")) || [""])[0];
const desdeDe = (h, cargo) => (/>desde ([a-z]{3}\/\d{4})</.exec(linhaDe(h, cargo)) || [])[1] || null;
const G_ = "Subsídio do cargo de governador", V_ = "Vice-governador";
for (const [saida, dia] of [[antes, "05/01"], [depois, "06/01"]]) {
  const pg = (uf) => ler(saida, `governador/${uf}`);
  for (const [uf, gov, vice] of [["ap", null, null], ["mt", null, null], ["pr", null, "jan/2023"], ["rj", null, null], ["sp", "jul/2025", "jul/2025"], ["ac", "fev/2025", "fev/2025"], ["rn", "jan/2015", "jan/2015"], ["rs", "jan/2023", "jan/2023"]]) {
    assert.equal(desdeDe(pg(uf), G_), gov, `${dia} ${uf}: "desde" do governador na tabela`);
    assert.equal(desdeDe(pg(uf), V_), vice, `${dia} ${uf}: "desde" do vice na tabela`);
    const d = descricao(pg(uf));
    assert.equal((/, desde ([a-z]{3}\/\d{4}):/.exec(d) || [])[1] || null, gov, `${dia} ${uf}: descrição: ${d}`);
  }
  const hist = (uf) => bloco(pg(uf), "gov-historico");
  for (const uf of ["ap", "mt", "pr", "rj"]) {
    assert.match(hist(uf), /<tr><td>não confirmado<\/td>/, `${dia} ${uf}: a linha marcada no histórico`);
    assert.match(hist(uf), /"Não confirmado": as normas que lemos não mostram desde quando o valor vale\./, `${dia} ${uf}: a nota`);
  }
  assert.doesNotMatch(hist("sp"), /não confirmado|"Não confirmado"/i, `${dia} sp: sem linha marcada, sem a nota`);
  for (const uf of ["ac", "rj", "rn", "rs", "sp"]) assert.match(hist(uf), /<td>jan\/2026<small class="tabela-gov__obs">mantém o valor<\/small><\/td>/, `${dia} ${uf}: a linha que repete o valor`);
  assert.match(hist("sp"), /na linha com "mantém o valor"/, `${dia} sp: a nota da linha que repete`);
  assert.doesNotMatch(hist("al"), /mantém o valor/, `${dia} al: sem linha repetida, sem a frase`);
}
// o arquivo de antes, sem a marca (v com 5 elementos, h com 6): o "desde" sai como saía
{
  const dd = path.join(tmp, "dados-sem-marca");
  fs.mkdirSync(dd);
  const g = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "governadores.json"), "utf8"));
  for (const e of g.e) for (const o of [e, e.el || {}]) {
    for (const k of ["v", "vv", "vs"]) if (o[k]) o[k] = o[k].slice(0, 5);
    if (o.h) o.h = o.h.map((x) => x.slice(0, 6));
  }
  fs.writeFileSync(path.join(dd, "governadores.json"), JSON.stringify(g));
  const sem = build("sem-marca", "2026-12-26", dd), pg = ler(sem, "governador/ap");
  assert.equal(desdeDe(pg, G_), "jan/2023", "sem a marca: o desde de antes");
  assert.match(descricao(pg), /, desde jan\/2023:/, "sem a marca: a descrição de antes");
  assert.doesNotMatch(bloco(pg, "gov-historico"), /não confirmado|Não confirmado/, "sem a marca: o histórico de antes");
}
// C-029c: a linha «Atualizado em 06/01/2027» no alto das 27 páginas de governador e de /governadores, de 06/01 a 31/01; antes e depois, nenhuma
const LINHA_POSSE = '<p class="nota" id="atualizado-posse">Atualizado em 06/01/2027: posse do mandato 2027–2030.</p>';
const DE_GOV = [...GOV.map((e) => `governador/${e.uf.toLowerCase()}`), "governadores"];
const comLinha = (saida) => DE_GOV.filter((c) => ler(saida, c).includes(LINHA_POSSE)).length;
assert.equal(comLinha(antes), 0, "véspera: sem a linha da posse");
assert.equal(comLinha(depois), 28, "06/01: a linha nas 27 páginas de governador e em /governadores");
assert.equal(comLinha(build("jan31", "2027-01-31")), 28, "31/01: a linha ainda está");
assert.equal(comLinha(build("fev02", "2027-02-02")), 0, "02/02 (a rodada de terça): sem a linha");
for (const c of DE_GOV) assert.ok(!/com posse em 06\/01\/2027/.test(ler(depois, c)), `${c}: a linha não pode usar a frase que rotina/posse_2027.py procura`);
// C-029a/b: a data da posse no mapa do site e no dateModified dessas 28 páginas, sem depender do lastmod.json (build de teste não tem o manifesto)
const mapa = (saida) => Object.fromEntries([...fs.readFileSync(path.join(saida, "sitemap-paginas.xml"), "utf8").matchAll(/<loc>https:\/\/contasdopoder\.com\/([^<]*)<\/loc>(?:<lastmod>([^<]*)<\/lastmod>)?/g)].map((m) => [m[1], m[2] || ""]));
const modificado = (saida, c) => (/"@type":"WebPage"[^<]*?"dateModified":"([^"]*)"/.exec(ler(saida, c)) || [])[1] || "";
for (const c of DE_GOV) {
  assert.equal(mapa(depois)[c], "2027-01-06", `${c}: lastmod da posse`);
  assert.equal(modificado(depois, c), "2027-01-06", `${c}: dateModified da posse`);
  assert.notEqual(mapa(antes)[c], "2027-01-06", `${c}: véspera sem a data`);
  assert.equal(modificado(antes, c), "", `${c}: véspera sem dateModified`);
}
// sem o dado (um estado sem o bloco "el" e ainda com o governador antigo), sem a linha na página dele e em /governadores
{
  const dd = path.join(tmp, "dados-sem-al"); fs.mkdirSync(dd);
  const arq = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "governadores.json"), "utf8"));
  delete arq.e.find((e) => e.uf === "AL").el;
  fs.writeFileSync(path.join(dd, "governadores.json"), JSON.stringify(arq));
  const s = build("sem-al", "2027-01-06", dd);
  assert.ok(!ler(s, "governador/al").includes(LINHA_POSSE) && !ler(s, "governadores").includes(LINHA_POSSE), "sem o eleito no cargo, sem a linha");
  assert.ok(ler(s, "governador/ac").includes(LINHA_POSSE), "os outros estados seguem com ela");
}
// em um estado assume quem não é o eleito (dados refeitos, sem o bloco "el"): sem a linha na página dele; nos outros, com ela
{
  const dd = path.join(tmp, "dados-outro"); fs.mkdirSync(dd);
  const arq = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "governadores.json"), "utf8"));
  const e = arq.e.find((x) => x.uf === "AL");
  e.el.gov = { ...e.el.gov, obs: "Presidente da Assembleia, no lugar do eleito" };
  fs.writeFileSync(path.join(dd, "governadores.json"), JSON.stringify(arq));
  const s = build("outro-al", "2027-01-06", dd);
  assert.ok(!ler(s, "governador/al").includes(LINHA_POSSE), "quem assumiu não é o eleito: sem a linha");
  assert.ok(ler(s, "governador/ac").includes(LINHA_POSSE), "nos outros estados a linha continua");
}
// bens declarados (decisão de 18/12/2026): com um bens.json que tem "el" (montado aqui), a página do eleito e a do reeleito pedem o arquivo desde 06/01; quem sai (null) não
{
  const real = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "bens.json"), "utf8"));
  const reg = (ano, total) => [ano, total, 1, total, 0, 0, 0, 0, "XX", "1"];
  const idsAl = { saiu: al.gov.id, entra: al.el.gov.id }, ac2 = { fica: ac.gov.id };
  const bens = { ...real, p: { ...real.p, [idsAl.saiu]: reg(2022, 100), [ac2.fica]: reg(2022, 300) },
    el: { de: "2027-01-06", p: { [idsAl.entra]: reg(2026, 200), [idsAl.saiu]: null, [ac2.fica]: reg(2026, 400) } } };
  const dd2 = path.join(tmp, "dados-bens"); fs.mkdirSync(dd2); fs.writeFileSync(path.join(dd2, "bens.json"), JSON.stringify(bens));
  const veiBens = build("bens-vespera", "2027-01-05", dd2), posBens = build("bens-posse", "2027-01-06", dd2);
  const pede = (h) => h.includes("/dados/bens.json");
  const pagina = (saida, id) => ler(saida, fs.readFileSync(path.join(RAIZ, "site", "dados", "enderecos.json"), "utf8") && JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "enderecos.json"), "utf8")).p[id] || id);
  assert.ok(pede(pagina(veiBens, idsAl.saiu)), "véspera: o governador de hoje pede a declaração de 2022");
  assert.ok(!pede(pagina(posBens, idsAl.saiu)), "posse: quem saiu (null em el.p) não pede mais o arquivo");
  assert.ok(pede(ler(posBens, "jhc")), "posse: o eleito, que só está em el.p, pede o arquivo");
  assert.ok(pede(pagina(posBens, ac2.fica)), "posse: o reeleito pede o arquivo (a de 2026)");
}
// quem entra: o "por mês" é o subsídio inteiro do cargo (a posse é no dia 6: o proporcional de janeiro não é o salário), nas 27 páginas de estado
const ENDERECOS = JSON.parse(fs.readFileSync(path.join(RAIZ, "site", "dados", "enderecos.json"), "utf8")).p;
{
  const pessoas = JSON.parse(fs.readFileSync(path.join(depois, "dados", "indice", "governadores-pessoas.json"), "utf8")).p;
  for (const e of GOV.filter((x) => x.el)) for (const [q, v] of [[e.el.gov, e.el.v], [e.el.vice, e.el.vv]]) {
    if (!q || !v || (e.oc || []).some((o) => o.id === q.id)) continue;
    const r = pessoas.find((x) => x.id === q.id).per["2027"];
    assert.ok(Math.abs(r.g / r.mg - v[0]) < 0.05, `${e.uf}: ${q.n} devia ter ${v[0]} por mês e tem ${r.g / r.mg}`);
    assert.ok(descricao(ler(depois, ENDERECOS[q.id])).includes(`R$ ${Math.round(v[0]).toLocaleString("pt-BR")} por mês`), `${e.uf}: a descrição de ${q.n} devia dizer o subsídio inteiro`);
  }
  // o nome do Distrito Federal no título (e não "Distrito federal do Distrito Federal")
  assert.equal(titulo(ler(depois, ENDERECOS["gov-df-celina-leao"])), "Celina Leão (governadora do Distrito Federal): quanto recebe | Contas do Poder");
  // o governador em exercício do Rio, depois que sai: a descrição no passado
  const couto = descricao(ler(depois, ENDERECOS["gov-rj-ricardo-couto"]));
  assert.match(couto, /Ricardo Couto governou o Rio de Janeiro em exercício de 23\/03\/2026 a \d{2}\/\d{2}\/2027\./, "RJ: a descrição de quem saiu fica no passado");
}
// quem entra com o salário da lei (sem folha, ou antes de ela sair): o texto diz que o valor por mês é o subsídio e o mês a mês conta os dias
{
  const pessoas = JSON.parse(fs.readFileSync(path.join(depois, "dados", "indice", "governadores-pessoas.json"), "utf8")).p;
  const novos = pessoas.filter((p) => p.fonte === "lei" && p.ini >= 202701 && ENDERECOS[p.id]);
  assert.ok(novos.length, "há quem entre com o salário da lei");
  for (const p of novos) {
    const txt = ler(depois, ENDERECOS[p.id]);
    assert.match(txt, /o salário oficial do cargo \(o subsídio\) foi de R\$\s[\d.]+ por mês, em média \(bruto\); o mês a mês conta só os dias no cargo\./, `${p.id}: o texto da prévia`);
    assert.doesNotMatch(txt, /pelos dias no cargo\. |proporcional aos dias no cargo/, `${p.id}: sem a frase antiga`);
  }
}
// os dois caminhos: o robô no dia da posse (sem "el") dá o mesmo título e as mesmas páginas
const py = path.join(RAIZ, ".venv", "bin", "python");
if (fs.existsSync(py)) {
  const dd = path.join(tmp, "dados-posse");
  fs.mkdirSync(dd);
  const r = spawnSync(py, ["-m", "coleta.governadores", "2027-01-06", dd], { cwd: RAIZ, encoding: "utf8" });
  assert.equal(r.status, 0, `coleta.governadores falhou: ${(r.stderr || "").slice(-300)}`);
  const sem = build("robo", "2027-01-06", dd);
  assert.equal(titulo(ler(sem, "governador/al")), titulo(ler(depois, "governador/al")), "sem el: o mesmo título");
  assert.ok(fs.existsSync(path.join(sem, "jhc.html")), "sem el: a página do eleito existe");
  assert.equal(titulo(ler(sem, pagVelho)), titulo(saiu), "sem el: o mesmo título de quem saiu");
}
// o primeiro mês publicado do governador novo é o da posse (marca "e", só os dias no cargo): aparece, com a nota, e não vira "nenhum pagamento";
// sem salário mínimo de 2027 nos dados, nunca "0 salários mínimos"
if (fs.existsSync(py)) {
  const dd = path.join(tmp, "dados-posse");
  const g = JSON.parse(fs.readFileSync(path.join(dd, "governadores.json"), "utf8")), ea = g.e.find((x) => x.uf === "AL");
  const i = ea.oc.findIndex((o) => o.id === "gov-al-jhc" && o.c === "gov");
  assert.ok(i >= 0, "JHC em e.oc no arquivo do dia da posse");
  ea.m.push([202701, "gov", i, 31000, 31000, 0, 0, 0, 0, 0, "e"]);
  fs.writeFileSync(path.join(dd, "governadores.json"), JSON.stringify(g));
  const com = build("folha", "2027-01-06", dd);
  h = ler(com, "jhc");
  assert.doesNotMatch(h, /Não há pagamentos a JHC/, "só o mês da posse: não é 'nenhum pagamento'");
  assert.match(h, /31\.0\d\d|R\$ 31\.000/, "só o mês da posse: o valor aparece");
  assert.doesNotMatch(h, /\b0 salários mínimos/, "sem salário mínimo de 2027: nunca 0");
  const pessoa = JSON.parse(fs.readFileSync(path.join(com, "dados", "pessoa", "gov-al-jhc.json"), "utf8"));
  assert.deepEqual(pessoa.t.map((x) => x[0]), [202701], "o mês da posse está no arquivo da pessoa");
  const ix = JSON.parse(fs.readFileSync(path.join(com, "dados", "indice", "governadores-pessoas.json"), "utf8")).p.find((q) => q.id === "gov-al-jhc");
  assert.deepEqual(ix.qe, [[202701, "gov"]], "a marca do mês da posse segue para o app (qe)");
}
// Alagoas e Sergipe segurados: sem data e, depois, marcados para 08/01. A linha, o dateModified e o mapa levam o dia do próprio estado
if (SEGURAR) {
  const c = copiar("segurada"), linha = (dia) => LINHA_POSSE.replace("06/01/2027", dia);
  const conferir = (saida, rotulo, dias) => { // dias: uf → o dia da posse que a página deve dizer (null: ainda não trocou)
    for (const [uf, dia] of Object.entries(dias)) {
      const cam = `governador/${uf.toLowerCase()}`, pg = ler(saida, cam);
      if (dia) {
        assert.ok(pg.includes(linha(dia.split("-").reverse().join("/"))), `${rotulo} ${uf}: a linha com o dia do estado`);
        assert.equal(modificado(saida, cam), dia, `${rotulo} ${uf}: dateModified`);
        assert.equal(mapa(saida)[cam], dia, `${rotulo} ${uf}: lastmod`);
      } else {
        assert.ok(!pg.includes('id="atualizado-posse"'), `${rotulo} ${uf}: sem a linha`);
        assert.equal(modificado(saida, cam), "", `${rotulo} ${uf}: sem dateModified`);
        assert.ok(!(mapa(saida)[cam] >= "2027-01-06"), `${rotulo} ${uf}: sem a data da posse no mapa`);
      }
    }
  };
  const semLista = (saida, rotulo) => { assert.ok(!ler(saida, "governadores").includes('id="atualizado-posse"'), `${rotulo}: /governadores sem a linha`); assert.equal(modificado(saida, "governadores"), "", `${rotulo}: /governadores sem dateModified`); };
  for (const uf of ["AL", "SE"]) segurar(c, uf, "sem-data");
  let s = build("seg-sem-data", "2027-01-06", null, c);
  conferir(s, "sem data", { AL: null, SE: null, AC: "2027-01-06" });
  semLista(s, "sem data");
  assert.equal(comLinha(s), 25, "sem data: a linha só nos 25 outros estados");
  for (const uf of ["al", "se"]) assert.ok(!/id="gov-eleito"/.test(ler(s, `governador/${uf}`)), `sem data ${uf}: sem a linha do eleito`);
  for (const uf of ["AL", "SE"]) segurar(c, uf, "2027-01-08");
  s = build("seg-vespera", "2027-01-07", null, c);
  conferir(s, "07/01", { AL: null, SE: null, AC: "2027-01-06" });
  semLista(s, "07/01");
  assert.equal(comLinha(s), 25, "07/01: a linha só nos 25 outros estados");
  for (const uf of ["al", "se"]) assert.match(ler(s, `governador/${uf}`), /id="gov-eleito"><strong>[^<]*com posse em 08\/01\/2027/, `07/01 ${uf}: a linha do eleito com o dia novo`);
  s = build("seg-posse", "2027-01-08", null, c);
  conferir(s, "08/01", { AL: "2027-01-08", SE: "2027-01-08", AC: "2027-01-06" });
  assert.ok(ler(s, "governadores").includes(linha("08/01/2027")), "08/01: a lista com o dia do último a tomar posse");
  assert.equal(modificado(s, "governadores"), "2027-01-08", "08/01: dateModified de /governadores");
  assert.equal(mapa(s).governadores, "2027-01-08", "08/01: lastmod de /governadores");
  assert.equal(titulo(ler(s, "governador/al")), titulo(ler(depois, "governador/al")), "08/01: Alagoas com o eleito");
}
conferirPai(); // o pai pode ter morrido durante o último build
console.log("ok  posse: a véspera tem a linha do eleito; a partir de 06/01 o governador troca no mesmo endereço");
