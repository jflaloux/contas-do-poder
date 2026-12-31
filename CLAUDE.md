# Guia para quem trabalha neste código (inclusive assistentes de IA)

Leia antes o `README.md` (como tudo funciona) e o `PLANO.md` (o que falta). Este arquivo reúne as regras e as
armadilhas que não estão escritas em outro lugar.

## Regras que não mudam

- Só dados públicos oficiais, e cada número com o link da fonte.
- Não contornar CAPTCHA, bloqueio de robôs (WAF), login ou consulta que pede CPF: isso é barreira técnica, e não se
  passa por cima. Se o portal bloqueia, o estado fica como "captcha" ou "navegador" e segue sem o dado. Não usar
  credenciais que apareçam no código dos portais (no Mato Grosso do Sul, só a chave anônima de `/Auth/Token`, que o
  portal entrega a qualquer visitante).
- CPF: o inteiro, nunca. Mascarado (como o Portal da Transparência publica), só de agente público, quando a fonte
  oficial já publica assim e serve para separar homônimos (ex.: ministros nas viagens). De fornecedor pessoa física,
  não, nem mascarado (`vereadores/comum.mascarar` devolve só a marca "PF", sem algarismo, para o site mostrar
  "Pessoa física"; sem documento, o nome só aparece se for de empresa ou órgão). Decisão do Jean-François, 01/10/2026;
  marca "PF" desde 08/10/2026, depois do erro em que o nome de pessoa física apareceu no site (ver /correcoes).
- Não guardar os descontos pessoais da folha (pensão, empréstimo, imposto de cada um).
- `robots.txt`: é uma convenção, não lei. **Pode ser sempre ignorado** (decisão do Jean-François, 08/10/2026): não é
  barreira, não precisa de exceção caso a caso, nem de autorização do órgão, nem de pedido pela LAI. O README diz isso em
  público. Continuam valendo para todo robô:
  - a sessão de `coleta/util.py` (`_sessao()`, `SessaoEducada`), nunca `requests.get` direto;
  - o `Crawl-delay` (se houver) e pausas entre os pedidos;
  - a leitura mínima: só as páginas necessárias, no máximo uma vez por semana;
  - a identificação (User-Agent "ContasDoPoder");
  - parar se o órgão pedir ou bloquear (e aí vale a regra do WAF acima: `BLOQUEADO_ROBOTS = True` no módulo ou o site
    em `SITES_PARADOS`, em `coleta/util.py`).
  CAPTCHA, WAF, login e consulta que pede CPF continuam sendo barreiras que não se contornam. Resposta 403 ou conexão
  cortada ao robô identificado é bloqueio: registrar e seguir sem a fonte, nunca repetir o pedido com User-Agent ou
  cabeçalhos de navegador, nem "só para testar" (em 11/11/2026 um agente mandou um curl com "Mozilla/5.0" ao Power BI
  do DF depois do 403). (Antes, de 30/09 a
  08/10/2026: respeitar por padrão, com exceções só para dados que a LAI manda abrir, listadas no código e no README.)
- Nunca desligar a verificação de TLS. Se a cadeia do certificado estiver incompleta, completar com o certificado
  intermediário certo (AIA) junto com o `certifi`.
- Fotos só com licença livre ou autorização, com crédito em `site/fotos/creditos.json`.
- Linguagem neutra: fatos, sem adjetivos nem acusações. Quando o dado da fonte parece estranho, o site descreve o que a
  fonte mostra; quem investiga é a imprensa.
- Erro nosso: corrigir e registrar em `site/dados/correcoes.json` (aparece em contasdopoder.com/correcoes).
- Endereço publicado não muda (`site/dados/enderecos.json`, ver README).

## Onde e como rodar

- Vários portais de estados e capitais só abrem de dentro do Brasil. Esses robôs rodam num computador no Brasil; o
  GitHub Actions roda nos EUA e pega só o que abre de fora. Quem roda o quê está em `coleta/onde.py` (`SO_BRASIL` e o
  histórico de cada fonte em `dados/processados/coletas_*.json`); a rodada do Mac é `rotina/semana-brasil.sh`
  (README, "Duas rodadas"). Robô novo que só abre do Brasil: o nome dele em `SO_BRASIL`. Grupo novo de fontes: o laço
  de `coletar()` com `onde.pular(...)` e `with onde.registrar(...)`, como em `coleta/vereadores/__init__.py`, e o
  grupo em `coletar.py rodada_brasil()` e em `coleta/situacao.py`, com o nome e o link em `situacao._nomes_e_links` (sem
  isso, /atualizacao mostra a chave interna, como "federal/municipios" até 12/2026; o teste de fontes confere).
- O GitHub Actions roda Python 3.11 e o Mac, 3.12 (que soma decimais com compensação): teste com número decimal compara
  com tolerância, nunca com `==` (em 10/11/2026, 31 × 100/31 deu 100 no Mac e 100,00000000000001 no GitHub, e a rodada
  parou nos testes rápidos). Teste novo de coleta: conferir também num clone limpo com o Python do workflow.
- No Mac, os robôs rodam com `.venv/bin/python` (criado por `rotina/instalar-mac.sh`), não com o `python3` do sistema.
  Dependência nova no `requirements.txt`: rodar também `.venv/bin/pip install -r requirements.txt`, ou a rodada do
  Brasil falha (em 02/10/2026, a Assembleia da PB parou por falta do odfpy no `.venv`).
- Fonte nova só entra se: cobre 100 pessoas ou mais com um robô só; ou é API documentada ou arquivo aberto que abre de
  fora do Brasil; ou completa algo que o site já mostra, com o plano de queda escrito antes. Fonte que só abre do
  Brasil conta como portal frágil; nada de robô de portal frágil para 1 ou 2 pessoas quando a lei já dá o número
  (decisão do Jean-François, 03/10/2026; ver `dados/processados/raio-x-fontes.md`).
- Bens declarados ao TSE (decisões do Jean-François, 03/10 e 18/12/2026): só de quem está no cargo, da candidatura do
  mandato que exerce (2018, 2022, 2024 e, desde a posse de cada cargo, 2026); o reeleito mostra só a do mandato em curso,
  nunca as duas lado a lado ou em sequência; só o tipo e o valor de cada bem, nunca a descrição; sem ranking, sem
  comparação e sem "evolução"; com o aviso de que é autodeclarado e costuma ser o valor de aquisição.
- `dados/processados/situacao.md` (`python3 coletar.py situacao`) mostra cada fonte: último mês, última coleta certa,
  erro. Atraso que é da própria fonte vai em `ATRASOS_CONHECIDOS` (`coleta/situacao.py`), com o motivo.
- No Cowork, `git status` cria `.git/index.lock` e, sem permissão para apagar arquivos na pasta, não consegue tirar
  a trava, que fica lá e bloqueia os commits (os seus e os do chat do site). Peça a permissão de apagar no começo da
  sessão ou, sem ela, tire a trava com `mv` para fora de `.git/`.
- Em sessões com tempo limitado por comando (Cowork: uns 3 minutos, sem processo em segundo plano), rode em partes:
  `python3 coletar.py <etapa> --tempo-max 150`, ou, para a folha de um estado,
  `python3 -m coleta.folhas_estaduais rn 150`. Os robôs gravam o que já pegaram e continuam de onde pararam.
  Ponha também `timeout 170` na frente: alguns robôs só conferem o tempo entre uma consulta e outra, e uma consulta
  lenta passa do limite.
- Para ver o site: `python3 coletar.py site && node publicacao/gerar.mjs && node publicacao/servir.mjs`
  (http://localhost:8000).
- Testes do site: `node publicacao/gerar.mjs` e depois `node publicacao/testes/rodar.mjs` (README, "Testes do site").
  Nunca rode o build enquanto os testes rodam (o build limpa `publicar/`), nem com outro agente fazendo build ao
  mesmo tempo. O Google Analytics só carrega em contasdopoder.com: testes e prévias não contam visitas. Para esperar os
  testes, use `wait` no PID ou o log: o laço `until ! ps aux | grep -q "...rodar.mjs"` se acha no próprio comando e não
  termina (em 10/11/2026 ficaram 11 presos). Para parar o servidor de prévia, mate só o PID que você abriu, nunca
  `pkill -f servir.mjs` (derruba o de outra rodada de testes).

## Git e publicação

- Commits com a identidade `Jean-François Laloux <jeanfrancois@laloux.me>`. Quem faz o `git push` é o Jean-François.
- Cada push publica o site no Cloudflare Pages (build `node publicacao/gerar.mjs`, pasta `publicar`).
- Mudança de DNS ou de configuração no Cloudflare: só com o OK dele.
- Contato público: contato@contasdopoder.com.

## Como acrescentar

- **Estado com folha**: um módulo em `coleta/folhas_estaduais/` com `coletar()` (ver `comum.py`: `a_fazer`, `linha`,
  `gravar`), incluído em `ESTADOS` no `__init__.py`; em `dados/governadores/governadores.json`, `folha_nome` e
  `folha` do estado.
- **Capital (vereadores)**: `coleta/vereadores/<cidade>.py` com `comum.montar(...)`, incluído em `CIDADES`; a fonte
  vai na lista de fontes do `site/index.html` e no rodapé.
- **Correção**: um item em `site/dados/correcoes.json` (data, título, texto, `paginas` com os ids ou `governador/uf`).

## Armadilhas conhecidas

- Fotos do TSE (`coleta/fotos_tse.py`): o zip de fotos de SP de 2024 tem 2,3 GB. Nunca baixar inteiro: o leitor
  por pedaços (HTTP Range) lê o índice do zip e só as fotos que faltam. Casar só por nome exato com um único SQ
  (homônimos ficam sem foto). O conjunto de dados do TSE é Creative Commons Atribuição: sempre com o crédito.
- Zip do TSE (`cdn.tse.jus.br`): só por `util.arquivo_eleitoral`, nunca `baixar` + `write_bytes` direto. A cópia que passou
  do prazo serve se o TSE não responder; depois de um 403, com a cópia, o pedido espera 30 dias em qualquer rodada (a
  anotação vai no cache de downloads) e, sem ela, não se repete na mesma rodada (em 22/12/2026, o TSE respondeu 403 ao
  GitHub, a cópia de 60 dias tinha vencido, e 18 capitais ficaram sem montar com ela no cache). Cópia que não abre
  (`util.zip_abre`) não conta como cópia. A retomada da rodada do GitHub sempre roda `coletar.py montar` (as partes que a
  rodada que falhou segurou vêm no pacote com as recusas e só voltam montando de novo).
- Regenerar `camaras.json` ou `governadores.json` fora da rodada semanal muda mais do que se quer (o último mês
  fechado avança, a nota do Paraná sobre o robots.txt some). Para mudar só as fotos, trocar só `f`/`fc` no arquivo.
- Câmara: a página de remuneração de cada deputado lista pagamentos de meses fora do mandato (a página não diz a que
  se referem; antes da posse de suplentes ou depois da saída). `coleta/site.py` (`_sem_pagamento_fora_do_mandato`) tira
  esses meses pelo histórico oficial: sai todo mês sem dia em exercício nem de licença e sem cota nem equipe, qualquer
  que seja o valor (até 09/11/2026 só saía abaixo de 40% do subsídio; ver /correcoes); estorno (valor negativo) não é
  sinal de gabinete ativo; no mês seguinte à saída ficam os pagamentos do contracheque detalhado, e o salário sai quando
  é igual (±R$ 1) ao de um mês que já sai. Histórico da Câmara
  (`/deputados/{id}/historico`): ordenar os eventos só pela data (no mesmo dia vale a ordem da API); o exercício começa
  na posse ("Exercício"); "CONVOCADO" só conta quando não vem posse depois, e sem posse só se passar de 2 dias ou houver
  pagamento ou cota no período; ministros aparecem como "Licença".
- Senado: a API de outros gastos dá 404 para quem não está em exercício; a página de transparência do senador tem o
  mesmo quadro (`dados/senado/outros_gastos.csv` guarda o que foi lido). Ausência de dado não é zero: marcar incompleto.
- Senado: a lista de comissionados da API administrativa só dá a lotação de hoje e, desde 12/2026, nenhuma para quem saiu
  (10.590 dos 10.592 desligados vêm sem lotação; em 29/09/2026 vinham com a última). Nunca reler os meses antigos da folha
  com a lista do dia: enquanto a regra da equipe for a mesma, todo mês fechado que está na base do último commit fica como
  nela, subindo ou caindo (`padronizar.segurar_equipe_senado`; o mês fechado que falta nela entra pela releitura, com aviso),
  e o cache `folha_v4` não deve ser apagado. Quem mudar a regra da equipe do Senado troca `REGRA_EQUIPE_SENADO` no mesmo
  commit; na rodada da troca nada protege, então a correção não pode reler os meses antigos com a lista do dia.
- Câmara: a verba de gabinete de dez/2024 não existe na fonte (a página de 2024 vai de jan a nov): fica fora das médias
  (`meta.lacunas` do balanço).
- Câmara: nos arquivos anuais da cota (`cotas/Ano-AAAA.csv.zip`), o sinal de `vlrLiquido` mudou em 29/12/2026, em todos os
  anos de uma vez: os reembolsos passaram a vir negativos, e as compras da Câmara (SIGEPA, RPA, missão oficial, contrato dos
  Correios) e a complementação do auxílio-moradia, positivas. O valor sai de `camara.valor_cota` (o módulo do líquido, com o
  sinal de documento − glosa: negativo só no estorno e no crédito), igual nos dois formatos; `camara.formato_cota` reconhece o
  de cada arquivo (o do cache pode estar no outro) e para a coleta se não for nenhum dos dois. Nunca virar o sinal por tipo de
  despesa: no formato novo, a glosa paga depois e as linhas do contrato dos Correios continuam positivas. Na montagem, a trava
  da cota (`padronizar.conferir_soma_da_cota`) segura a parte da Câmara na base anterior quando a soma de um ano nos arquivos
  foge do oficial (o total mensal do site nos mesmos meses; sem ele, a soma da base anterior): só o erro grosseiro, como o
  sinal trocado; a diferença pequena continua para a conferência. Não afrouxe os limites para fazer uma rodada passar.
- Governadores: o 13º adiantado vem marcado e fica fora da média (`_serie` em `coleta/governadores.py`).
- Folha dos governadores: o arquivo de um mês pode não trazer a folha daquele mês (Minas, abril de 2026, lido em 22/10/2026:
  quem tinha saído em 22/03, com os valores da lei de fev/2024 a jan/2025; ver /correcoes). `comum.gravar` deixa de fora o mês
  com uma linha fora do período no cargo e com o subsídio inteiro de uma lei que não vigorava, os dois juntos
  (`comum.sem_mes_trocado`); cada sinal sozinho é normal (acertos depois da saída, reajuste retroativo) e só vira aviso.
  O motivo vai para `meses_recusados.json` e para o site (`mf.sd`); não escreva à mão nem na nota da folha (`NOTAS`).
- Rio Grande do Norte limita as consultas (erro 429): pausa de 10 s. A exportação em CSV por órgão passou a dar 429
  sempre; o robô usa a busca pelo nome (JSON), que sai antes da lista por órgão. Cada mês leva ~1 min.
- Bahia e Rio Grande do Sul: painéis Power BI, lidos com a chave anônima que a própria página entrega
  (`coleta/folhas_estaduais/powerbi.py`). O endereço do serviço muda (em 12/2026 o antigo passou a responder 421): sempre
  lido do `config` do endereço do painel (`powerbi.cluster_da_url`), nunca fixo no código.
- Node 22: `fs.cpSync` falha em pastas montadas de máquina virtual; `gerar.mjs` copia arquivo por arquivo.
- Ao passar arquivos entre máquinas, use nomes únicos e confira o md5 (uma cópia antiga já foi publicada por engano).
- Câmara: o robots.txt (desde 18/09/2026) pede que robôs não abram `/deputados/*/*`; lemos com 0,25 s entre os pedidos
  (`util.PAUSAS`). O que já foi lido fica em `dados/camara/` (no Git) e não é baixado de novo. Os contracheques
  detalhados (~530 por mês) são lidos aos poucos, do mais recente para o mais antigo (`CAMARA_MAX_DETALHE`, 6.000 por
  vez); o padronizar só usa os meses completos (`DETALHE_DESDE`). Nunca guardar IR, previdência ou líquido.
- Portais CKAN: os arquivos se acham pela página do conjunto (`util.recursos_ckan`), com os 10 s do Crawl-delay; a `/api/`
  não é necessária.
- Prefeitura de SP (`Disallow: /`) e Paraná (`Disallow: /pte`): lemos com a pausa de `util.PAUSAS`; para parar, se o órgão
  pedir ou bloquear, `BLOQUEADO_ROBOTS = True` no módulo ou o site em `util.SITES_PARADOS`.
- Laço de paginação: limite fixo de páginas e conferir que a página avançou (em 08/10/2026, um parâmetro de página errado
  repetiu o mesmo pedido à Câmara de Vitória por ~10 min).
- Portais portaltp.com.br (Câmaras de Rio Branco e Porto Velho, `vereadores/portaltp.py`): o endereço da API que a página
  de Dados Abertos mostra devolve a própria página; o JSON sai do formulário de exportação (POST com ano, mês e formato).
  O SAPL dessas Câmaras pede 60 s entre os pedidos: ler os parlamentares numa lista só.
- Vitória: a API de servidores ignora `competencia_ano` e devolve o ano corrente; o filtro que vale é `ano`. Cuiabá
  (gp.srv.br, GeneXus): a folha sai do PDF `arrelacao_folhapag`; arquivo de verba com o mês errado no título vale pelo mês
  escrito no texto.
- No Cowork, a pasta montada não deixa apagar arquivos: `node publicacao/gerar.mjs` falha ao limpar `publicar/`. Para
  conferir o build, copie `site/` e `publicacao/` para uma pasta fora de `mnt/` e rode lá.

- Assembleias: o TSE de 2022 traz o partido da eleição; muitos deputados mudaram na janela de 2026. Use o partido da
  própria Assembleia (SP, PE) ou o da candidatura de 2026 (`assembleias.comum.partido_2026`); sem nenhum dos dois,
  sem partido. O arquivo de 2026 traz CPF: só nome e partido são lidos, nada é guardado.
- Alepe (PE): as notas da verba vêm uma prestação por pedido; o robô baixa no máximo 400 por vez (as que faltam
  entram com o total, sem detalhe).
- Prefeitura do Rio: o CSV mensal não tem o cargo; só prefeito e vice entram, pelo nome dos eleitos de 2024.
- CPF solto em texto livre: o MEI tem como razão social "NOME 12345678901", e algumas fontes põem o CPF no histórico do
  pagamento (Alep) ou no nome do beneficiário (Aleam). `vereadores/comum.limpar_cpfs(pasta)` roda no fim de cada coleta
  das capitais e das Assembleias (com erro ou não) e no começo da montagem delas (`limpar_pastas`), e `comum.empresa()` tira o
  número do nome no site. Fonte nova com texto livre: varrer
  os CSVs por 11 dígitos antes do commit. O CPF também aparece depois de hífen, barra ou parêntese ("NOME -12345678901")
  e no número do documento de pagamento a pessoa física (Assembleia do RJ): a varredura confere o dígito verificador.
- Assembleias: o deputado licenciado (secretário de Estado, por exemplo) costuma continuar na folha com o subsídio (PR,
  PI, PA): estar na folha não é estar no cargo. Use um sinal de exercício (gabinete com comissionados no PR, notas da
  verba no PI, verba ou gabinete no PA).
- ALRS (RS): a folha de um número funcional num mês pode ter mais de uma linha (o suplente exonerado e nomeado de novo no
  mesmo mês): somar todas (`rs.linha_da_folha`), nunca ler só a primeira (até 12/2026, Dimas Costa aparecia com R$ 0 em
  fev/2026). Vale para qualquer consulta que devolve uma lista por pessoa e mês.
- ALRN (RN): a API do Portal da Transparência exige autenticação e não é usada (verba e folha ficam de fora). A lista
  de parlamentares (api-transparencialegislativa) é aberta, mas traz CPF e data de nascimento: ler só nome, vigência e
  partido.
- Problema de segurança de um órgão (dados pessoais expostos, credencial no código, site invadido): não descrever em
  arquivo que vai para o Git (código, README, PLANO, este arquivo, `dados/referencia/`) nem no site enquanto o órgão não
  for avisado. O registro fica em `NOTAS-PRIVADAS.md`; no público, só "exige autenticação" ou "não usamos".
- Alema (MA): JSF/PrimeFaces; o número de cada parlamentar só sai do clique (AJAX) no nome da lista, e o robô guarda o
  número (`dados/assembleias/ma/parlamentares.csv`). O robots.txt responde 403, que a sessão trata como "sem robots.txt"
  (RFC 9309).
- CLDF (DF): o arquivo de fev/2026 no CKAN é cópia do de jun/2025 (o robô deixa o mês de fora); o 13º vem em folhas à
  parte (002 e 003, adiantamento; 016, dezembro).
- ALE-AL: a lista da folha leva ~18 s por letra, e a letra sem nomes (X) devolve a lista do A. A VIAP é imagem, com o
  total corrigido à mão: não publicar por OCR.
- ALMT: o portal Elotech carrega o script do reCAPTCHA, mas ele só aparece em entidades integradas ao Oxy
  (`isIntegradoOxy` em `configuracoes-gerais`): conferir antes de rodar. A api.al.mt.gov.br pede login e não é usada.
- TCE-CE: a API limita quem lê muito (em 02/10/2026, depois de ~3 h com 3 pedidos por vez, parou de responder ao Mac por
  ~12 min): 2 pedidos por vez, com pausa. O CPF cifrado só liga folha e cadastro na memória; nunca é gravado.
- Cowork: a ligação com o Mac cai (em 02/10/2026, por ~13 h) e, antes de cair, o limite de cada comando encurta (de ~150
  s para ~20 s); chamadas em paralelo se derrubam. Rode os robôs em partes curtas (`definir_prazo(70)` com `timeout 85`),
  um por vez. Depois que a ligação volta, a permissão de apagar arquivos na pasta precisa ser pedida de novo.
- Judiciário: STF, STM e TSE vêm do DadosJusBr (CC BY 4.0, sempre com o crédito). A consulta do STF
  (egesp-portal, robots.txt Disallow: /) e a do STM (www2.stm.jus.br/rem_web) são lidas pela regra do robots.txt
  de 08/10/2026, só nos meses que faltam no DadosJusBr (`judiciario/stf.py` e `stm.py`, no Mac); o 403 do TSE não se contorna. Do STF, os valores saem da cópia do arquivo oficial (backups/), não do pacote: dez/2025 tem colunas e linhas
  repetidas, e o sinal das férias de jul/2026 se acerta pelos totais do próprio arquivo.
- Judiciário: a "remuneração do órgão de origem" (TSE, CNJ) nunca entra, para não somar duas vezes. Quem aparece na folha
  e não está em dados/judiciario/composicao.json vira aviso no log (os nomes "fora" já conferidos ficam no arquivo).
- STJ: o CSV detalhado vem com o BOM duas vezes; a retenção pelo teto vem com tipo "Remuneratória": os grupos de desconto
  saem pelo nome. TST: o leiaute muda de um mês para outro, jun/2025 veio em MacRoman, e aposentado aparece como INATIVO
  ou APOSENTADO. CNJ: mês com dois dígitos; a página mistura números em formato americano e brasileiro e às vezes perde o
  primeiro algarismo do subsídio (",10.37"). MPF: usar o endereço sem www; o ODS é lido sem odfpy.
- Interior: dado que não é por pessoa (o valor por cargo dos Tribunais de Contas de ES, PE e RJ) vai em
  `site/dados/interior-cargo/`, nunca em `site/dados/interior/`: o site lê essa pasta como valor por pessoa (PB e CE).
- Cloudflare Pages (plano gratuito): no máximo 20.000 arquivos e 2.000 redirecionamentos. Em 02/10/2026: ~13.900
  arquivos e 811 redirecionamentos. Nada de página por pessoa abaixo dos tribunais superiores nem para o interior
  (vereadores do interior ficam na página da cidade). O `gerar.mjs` avisa a partir de 18.000 arquivos ou 1.800
  redirecionamentos e falha acima do limite. Se faltar espaço: juntar os arquivos por pessoa (`dados/pessoa/<id>.json`,
  ~2.650) em pedaços por estado e grupo, o que libera ~2.500 arquivos.
- Cache no domínio: contasdopoder.com troca o cache de `.js`, `.css`, ícones e imagens para 4 horas (o `_headers` não
  manda nisso; HTML e JSON vêm sem cache). Por isso o endereço leva a versão (`publicacao/versao.mjs`); arquivo novo desse
  tipo pedido pelas páginas entra em `COM_VERSAO`. Ao conferir um push no ar, force a leitura nova. Mudança de formato
  nos JSON só acrescenta: a página aberta antes do push segue com o código antigo lendo os dados novos.
- Site que para de responder: a sessão (`coleta/util.py`) tem um disjuntor por site (6 falhas de conexão seguidas =
  15 minutos sem novos pedidos, `HostIndisponivel`) e prazo de 20 s para abrir a conexão; o GitHub Actions roda uma
  etapa por passo (`rotina/etapa-github.sh <etapa> <minutos>`), cada uma com tempo máximo, e o job tem prazo geral
  (README, "Atualização automática"). Etapa nova do `tudo`: acrescentar também ao workflow, com o tempo máximo. Não rodar
  duas etapas ao mesmo tempo na mesma pasta (a gravação do cache e `coletas_*.json` não é segura para isso).
- Arquivo de dados (em `dados/` ou `site/dados/`) só se grava com `gravar_csv`, `gravar_json` ou `gravar_linhas`
  (`coleta/util.py`), que ficam com o anterior e marcam a falha quando o novo vem vazio ou perde muita cobertura (README,
  "Gravação segura"; redução legítima só com `motivo=` no código de quem grava). JSON com NaN ou Infinity (valor que falta
  numa conta do pandas) não abre no navegador e é recusado, nem com `motivo`: troque o NaN por null antes. Teste de
  gravação: rodadas em sequência na mesma pasta, cada data sobre o arquivo da anterior, nunca uma pasta vazia por data (em
  12/2026, a saída do bloco `el` dos bens só era recusada na rodada seguinte à troca).
- "Ler de novo?" pela data de um arquivo do Git (`dados/`): no GitHub Actions, todo arquivo tem a data do checkout e parece
  recém-gravado. Use `util.dado_velho(arq, dias)`, nunca `st_mtime` direto (até 12/2026, a verba da Alepa ficou parada em
  01/10/2026 e a da Alepi não foi relida desde 18/11/2026; o site foi até ago/2026 nos dois). Lá vale a anotação de
  `gravar_*` em `dados/cache/gravados_em.json`, com o md5: com `dias` de até 7, só o que a mesma execução do workflow
  (`GITHUB_RUN_ID` e a tentativa) já gravou (uma coleta manual na véspera não pode fazer a rodada semanal pular a fonte); com
  mais de 7 (fonte mensal), também a gravação de outra execução dentro da janela. `cache_valido` é só para `dados/cache`: num
  arquivo do Git, ele deixou as viagens dos ministros paradas no GitHub desde 29/09/2026 (até 12/2026).
  Para o cache (`dados/cache`, fora do Git, recuperado com a data original), `cache_valido` continua valendo.
- "No cargo" nas Assembleias: estar na folha ou nas notas da verba no último mês não basta (licenciados continuam
  recebendo; suplentes saem quando o titular volta; quem ainda não lançou a verba some). Use a lista de quem está em
  exercício que a própria Assembleia publica (e a de afastamentos, com as datas, em GO). Nome da lista ainda sem dado nenhum
  (o suplente que acabou de assumir) não vira pessoa: conta em `lista_sem_dados` (`casar_em_exercicio(..., sem_dados=)`), que a
  conferência soma aos no cargo; sem isso, a checagem de sanidade falha, vale 10 alertas e a rodada do GitHub não salva (AP, 12/2026).
  Lista que não abre (403, prazo, página quebrada): fica a gravada, e a falha vai para a situação com o dia da lista que
  ficou (`comum.atualizar_em_exercicio` ou `lista_nao_abriu`, recusa do tipo "leitura"), nunca só para o log (até 12/2026, o
  Piauí e mais seis Assembleias engoliam a falha num `except`, e a lista velha decidia sem ninguém saber).
- "No cargo" nas Câmaras das capitais: o mesmo vale para a folha do último mês, que paga o suplente que saiu quando o
  titular voltou, o titular licenciado e até quem já tem data de saída (em 19/11/2026, Fortaleza 47/43, Recife 41/39, São
  Luís 36/31). Conferir sempre "no cargo" ≤ cadeiras e usar o que a Câmara publica: Fortaleza, o "ativo" da legislatura no
  SAPL; Recife, a presença nas reuniões do e-processo (o "em_exercicio" de lá estava trocado); São Luís, a lista do site.
  A lista tira e também põe no cargo (`comum.voltou_sem_folha`), só vale com data recente e contagem perto das cadeiras,
  e todo nome dela precisa casar; sem lista que abra (Aracaju, 504), o site diz isso numa nota, sem forçar um número.
  Desde 18/12/2026 a conferência confere "no cargo" ≤ cadeiras em cada Assembleia e Câmara de capital. Onde o "no cargo"
  sai da lista oficial de exercício (`lista_oficial=True` no `cfg` da montagem), passar é erro nosso: 10 alertas, trava
  a rodada. Sem a lista, é troca de titular e suplente na folha: 3 alertas (que a trava da montagem, abaixo, já segura). A cidade com a nota do site (`nota_cadeiras=True`, Aracaju) fica de fora. Robô novo que aplica uma
  lista oficial: passar `lista_oficial` só quando a lista foi de fato usada. A lista de hoje não diz quem estava no cargo
  nos meses passados: antes de pôr alguém no cargo num mês sem dado, ver se outra pessoa ocupava a cadeira (em 12/2026, a
  Alerj ficou com 71 no cargo em jul/2026: Julio Rocha, em exercício hoje, no mês em que a suplente dele tinha a verba).
  Esses meses (`va`) passam pela checagem mês a mês (`conferir.checagem_cadeiras_mes`), com o mesmo peso. Desde 19/12/2026,
  todos os meses de cada lugar vão para a seção 7b da conferência (sem alerta enquanto vêm da folha ou da verba). Lugar
  cujos meses passados passam a sair da fonte oficial de exercício (posses e licenças, listas de presença): pôr
  `historico_oficial=True` no `cfg` (Alerj, Fortaleza, Piauí e Goiás), e passar das cadeiras em qualquer mês vale 10 alertas. Mês que sai
  do "no cargo" não pode virar R$ 0 nem sumir do que a pessoa recebeu (em Fortaleza, `ganha` pelos dias na folha e
  `manter_pagos`, para o licenciado desde o começo não sumir da lista). Não acrescentar mês só porque a fonte oficial dá
  1 ou 2 dias nele: o mês conta inteiro na média da verba (`mc`). `oc_por_dia=True` (conta dia a dia) só onde todos os
  períodos têm o dia exato da fonte (Piauí, Recife, Fortaleza, Goiás): com períodos de mês inteiro ou que acabam no fim da folha
  (RJ), a conta dia a dia soma as trocas e passa das cadeiras. Antes de pôr `oc_por_dia`, contar dia a dia: em Fortaleza, a
  posse sem observação no SAPL (Cônsul do Povo, 02/2026) dava 44 para 43 até o SDP (cada cadeira tem o SDP do mês; no mês da
  troca, em dois nomes) entrar como sinal (`fortaleza.sem_sdp`); e tirar o suplente sem devolver o titular deixa cadeira vazia (39 em
  abr/2026): contar também os dias abaixo das cadeiras. A montagem já trava o lugar que não passaria numa checagem da
  conferência que é só dele, de qualquer peso (cadeiras, mínimo no cargo, gastos do gabinete das capitais, prefeito e
  secretários das prefeituras; `vereadores.comum.trava_cadeiras`, com as mesmas contas, `conferir.checagens_do_lugar`: fica
  a parte anterior e a recusa vai para a situação), para um lugar não segurar a semana inteira. Checagem nova de um lugar
  só: pôr em `checagens_do_lugar`, nunca só na lista da conferência (a trava e a conferência deixam de ver o mesmo).
- Servidor sem o certificado intermediário (o erro aparece como "o robots.txt não abriu"): o host em
  `util.CADEIA_INCOMPLETA`, que completa a cadeia pelo AIA sem desligar a verificação (Recife e Manaus, 11/2026).
- Câmara: depois de ~6.000 pedidos em ~40 min, www.camara.leg.br e dadosabertos param de responder por um tempo (do Mac em
  07/10/2026 e do GitHub em 20/10/2026). Com o cache de downloads vazio, a coleta da Câmara chega a ~7.400 páginas; com o
  cache, ~3.500. Por isso o workflow recupera o cache logo depois do checkout (o GitHub apaga o que fica 7 dias sem uso) e
  a etapa de presença e projetos roda longe da Câmara. Não é bloqueio do exterior: não passar a Câmara para `SO_BRASIL`.
- Uma etapa que falha não pode derrubar a rodada: o `padronizar` monta cada parte (Câmara, Senado, governo federal) à parte
  e a que falha fica como na base anterior (`base_anterior` em `metadados.json`). Etapa nova que alimenta a base ou o site:
  o mesmo cuidado (arquivo que falta = usar o anterior e marcar, nunca cair). A base anterior tem de ser a publicada: a
  conferência não compara a cota da parte segurada com os sites e, por isso, confere que ela é igual à base do último commit,
  linha por linha (`conferir.partes_seguradas`, 10 alertas se não for); na retomada, a base federal fica sempre a da `main`
  (`retomada.BASE_FEDERAL`). Em 29/12/2026, sem isso, a retomada teria publicado a base que tinha reprovado.
- Verba da Câmara do Recife (`vereadores/recife`): congelada em 27/10/2026, por decisão do Jean-François, porque o servidor da
  Câmara responde HTTP 500 à consulta da verba de ~14 vereadores em 2025 e ~22 em 2026 desde 20/10/2026 (também do Mac). É um
  congelamento só da verba (`"so_a_verba"` em `onde.CONGELADAS`): a folha e a lista de vereadores seguem; `recife.coletar()` não
  chama `verba()`, e a montagem usa só a verba até dez/2025 (lida inteira antes), ignorando `verba_erros.csv`. Sem isto, o
  `montar` recusava o `camaras.json` em cada rodada (o ano com erro sai para todos). Não reativar sem o OK dele.
- "Já está em dia" (`onde.em_dia`, a rodada do Brasil pula a fonte): o último mês no site não prova que a fonte foi lida.
  Onde ele sai de um valor calculado (o subsídio da lei chega sozinho ao último mês fechado: Câmaras de BH e do Rio,
  Assembleias do AC e do RN), a parte que depende da coleta para. Por isso `em_dia` também exige uma coleta certa há menos de
  25 dias, e a situação marca "atrasada" a fonte sem coleta certa há mais de 40 (`situacao.sem_coleta_recente`). Em
  12/2026, BH e Rio estavam "ok" sem coleta desde 02/10/2026. Regra nova que pula uma leitura: pela data da última coleta
  certa, nunca só por um mês do site.
- Rodada do Brasil (launchd): a pasta do projeto fica num disco externo, e o `/bin/bash` aberto direto pelo launchd não tem a
  permissão de "volumes removíveis" (sai com 126, "Operation not permitted" no `launchd.log`); o agendamento chama o `zsh`,
  que chama o `bash` (`rotina/instalar-mac.sh`). Um limpador do Mac apagou `~/Library/Logs/ContasDoPoder` em 21/10/2026:
  o launchd recria a pasta sozinho, mas os registros antigos se perdem.
- Posse: desde 2027 (EC 111/2021), o Presidente toma posse em 05/01 e os governadores e vices em 06/01 (não mais em 01/01).
  Em `dados/governadores/governadores.json`, quem sai tem `ate` e quem entra tem `de` nesse dia, e "no cargo" é pela data
  (`governadores.no_cargo`: `de` conta, `ate` não); a troca já marcada vai para o site no bloco `el` (README, "Governadores").
  O valor da lei também vale pelo dia (`desde` com `AAAA-MM-DD`, como em MS). O período do governo federal não é o da
  legislatura (`config.meses_do_executivo`), e o ministro que sai por ato no Diário Oficial vai, à mão, em
  `dados/referencia/executivo_saidas.json`, porque o Portal só mostra a troca ~2 meses depois.
- Viagens do Portal da Transparência (`coleta/executivo.py`): o CPF do viajante pode vir vazio e o nome, com um sobrenome a mais
  ou a menos que o do SIAPE ("SIMONE NASSAR TEBET" e "... TEBET ROCHA"). Até 12/2026, o casamento só por CPF e nome iguais
  deixava três ministros com R$ 0 de viagens de 2023 a 2026 (ver /correcoes). Viagem sem CPF só casa pela lista conferida
  (`VIAGENS_SEM_CPF`); o nome parecido sozinho pega homônimo do mesmo órgão (13 pessoas na Presidência) e só vira aviso. Os
  códigos de órgão do SIAPE e das viagens são de tabelas diferentes, e o SIAPE abrevia nomes ("MIN DESENVOLV IND COMERCIO E
  SERVICOS"): comparar pelas palavras do nome (`_mesmo_orgao`). Ano sem nenhuma linha não é R$ 0: o site diz que o Portal não traz.
- Coleta que lê várias fontes para muita gente (`coleta/bens.py`: Senado e TSE): a fonte que não responde não pode derrubar as
  outras pessoas nem passar em silêncio. Cada pessoa fica com o que já tinha, e a conferência avisa (até 12/2026, um senador
  sem resposta ou um 403 do TSE deixaria os 54 eleitos sem a declaração na posse, só com uma linha no log).
- Link para um Diário Oficial, termo, parecer ou outro documento oficial em PDF: antes de pôr o link (no site ou num arquivo
  de dados), procurar CPF no texto do PDF (`pdftotext` e 11 algarismos, com ou sem pontos e hífen). Se houver, o link vai
  para a notícia oficial que diz o mesmo, ou não se põe link; nem o número do documento entra no texto, para não levar a ele.
- Testes do site à noite: rodar com `caffeinate -d -i` na frente (`caffeinate -d -i node publicacao/testes/rodar.mjs`). O
  Chrome sem janela para de desenhar quando a tela do Mac desliga, e os testes ficam parados sem erro (26/12/2026).

## Regras internas (só no computador do projeto)

@CLAUDE.local.md
