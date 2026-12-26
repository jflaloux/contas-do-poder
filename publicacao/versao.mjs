// Versão no endereço dos arquivos que mudam com o site. No domínio, o cache desses arquivos no navegador e no Cloudflare é de
// 4 horas (configuração da zona, que passa por cima do _headers): sem a versão, quem abriu o site antes de um push ficava com o
// código antigo lendo os dados novos (o HTML e os JSON vêm sem cache). A versão é o começo do SHA-256 do próprio arquivo que
// vai para publicar/, calculado a cada build; o endereço sem ?v continua respondendo.
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

export const COM_VERSAO = ["app.js", "avisos.js", "estilo.css", "favicon.svg", "og.png"];
export const versao = (arq) => crypto.createHash("sha256").update(fs.readFileSync(arq)).digest("hex").slice(0, 10);
// devolve a função que põe ?v= nos endereços de uma página (href, src e content, com ou sem o domínio), com os arquivos de `pasta`
export function versionar(pasta) {
  const trocas = COM_VERSAO.map((a) => [new RegExp(`((?:href|src|content)="(?:https://contasdopoder\\.com)?/${a.replace(".", "\\.")})"`, "g"), `$1?v=${versao(path.join(pasta, a))}"`]);
  return (html) => trocas.reduce((h, [de, para]) => h.replace(de, para), html);
}
