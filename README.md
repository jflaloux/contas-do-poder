# Contas do Poder

**Site: [contasdopoder.com](https://contasdopoder.com)**

Quanto ganha e quanto custa cada deputado federal, senador, ministro e o presidente, por mês, com números oficiais
da Câmara, do Senado e do Portal da Transparência. Um projeto independente e sem fins lucrativos, que não é de nenhum
órgão do governo. E também, sempre pela fonte oficial de cada um:

- **Governadores e vices** dos 27 estados: o salário pela lei de cada estado e, onde a folha é pública, o que cada um
  recebe, mês a mês.
- **Deputados estaduais e distritais** das 27 Assembleias Legislativas (26 estados e o Distrito Federal): salário, verba
  do gabinete e equipe, onde a Assembleia publica.
- **Judiciário**: os ministros do STF, STJ, TST, STM e TSE, os conselheiros do CNJ e o procurador-geral da República,
  mês a mês desde jan/2025.
- **Capitais**: cada vereador de 19 capitais (São Paulo, Rio de Janeiro, Belo Horizonte, Fortaleza, Goiânia, Maceió,
  Manaus, Natal, Porto Alegre, Recife, São Luís, Aracaju, Boa Vista, João Pessoa, Teresina, Vitória, Cuiabá, Rio Branco e
  Porto Velho) e o prefeito, o vice e os secretários de nove (São Paulo,
  Recife, Fortaleza, Vitória, Porto Alegre, Salvador, Curitiba, Natal e Campo Grande), além do prefeito e do vice do
  Rio de Janeiro.
- **Interior do Ceará e da Paraíba**: vereadores, prefeito e vice de cada cidade, pela folha que o município manda ao
  Tribunal de Contas do estado.
- **Interior do Espírito Santo, de Pernambuco e do Rio de Janeiro**: quanto cada Câmara paga ao cargo de vereador e
  quantas pessoas estão nele (no Espírito Santo e em Pernambuco, também o prefeito e o vice), pelo que o município manda
  ao Tribunal de Contas, que nesses estados não publica o valor de cada pessoa.
- **Todas as 5.569 cidades**: o gasto da Câmara Municipal (Siconfi), a população, o número de vereadores e os
  vereadores eleitos em 2024 (TSE).
- O **Índice de Transparência**: a nota de cada fonte de cada estado, critério por critério.

Um projeto [Contas do Brasil](https://contasdobrasil.com), criado por [Jean-François Laloux](https://laloux.me)
([GitHub](https://github.com/jflaloux)). Projeto de código aberto (licença MIT): sugestões e correções são bem-vindas
nas issues.

Este repositório tem os robôs que coletam os dados oficiais, a base unificada e o site.

## Como rodar

```bash
pip3 install -r requirements.txt
python3 coletar.py tudo          # Câmara + Senado + governo federal + câmaras + prefeituras + governadores + fotos + site
python3 coletar.py conferir      # compara nossos números com os sites oficiais
```

A primeira coleta faz alguns milhares de consultas e leva uns 20–30 minutos. Tudo fica guardado em
`dados/cache/`, então as próximas execuções só baixam o que mudou. Para rodar em partes, use
`--tempo-max 150`: o robô para sozinho e continua de onde parou na próxima vez.

## Atualização automática

O robô do GitHub Actions (`.github/workflows/atualizar-dados.yml`) roda **toda terça-feira às 8h17**
(horário de Brasília). O GitHub atrasa o disparo agendado: em 06, 13 e 20/10/2026 a rodada começou 5h56, 7h03 e 4h22 depois
do horário, e nenhuma execução aparece antes disso (não é rodada perdida nem workflow desligado). Também dá para rodar na
hora: aba **Actions** → **Atualizar dados** → **Run workflow**.

0. Antes de tudo, o cache dos downloads da semana anterior (logo depois do checkout: o GitHub apaga o cache que fica 7 dias
   sem uso, e em 13/10/2026 uma rodada que parou antes dele deixou o cache vencer; a de 20/10 começou do zero, com ~7.000
   páginas da Câmara de uma vez, e a Câmara parou de responder no meio). Depois, testes rápidos (`coleta/testes_pandas.py`,
   `testes_gravacao.py`, `testes_disjuntor.py`, `testes_fontes.py`, `testes_rodada.py`, `testes_padronizar.py`,
   `testes_posse.py`, `testes_virada.py`): se o código está quebrado,
   a rodada para em segundos e não depois de horas de coleta. O `apt-get` (poppler, para os PDFs de Maceió, Cuiabá e Boa
   Vista) roda com `update` antes e, se falhar, só avisa. A imagem é fixa (`ubuntu-24.04`): a troca de sistema se faz de
   propósito, com uma rodada de teste. O `pandas` está fixado em `>=1.5,<3.1` (`requirements.txt`);
   o pandas 3 recusa `máscara & lista` e derrubou o `padronizar` em 06/10/2026. No Mac: `.venv/bin/pip install -r requirements.txt`.
1. Baixa os dados oficiais (reaproveitando os downloads da semana anterior), **uma etapa por passo**
   (`rotina/etapa-github.sh <etapa> <minutos>`): cada etapa tem um tempo máximo e, se estourar, para sozinha, grava o
   que já pegou e a rodada segue (o resto é lido na próxima; os robôs retomam de onde pararam). Há também um prazo
   geral (`PRAZO_FIM`, 5h25 depois do início) que deixa 70 minutos para padronizar (30 no máximo), montar o site (15),
   a situação (5), conferir e salvar: a coleta propriamente dita tem até 4h15, e a etapa que não cabe mais é pulada. O
   limite do job é de 5h55. Depois do fim da legislatura de `coleta/config.py`, a Câmara, o Senado e a presença e os
   projetos ficam parados, com um aviso na execução, e o resto da rodada segue (o governo federal inclusive: o mandato do
   Presidente é outro, `config.meses_do_executivo`).
2. Monta a base e o arquivo do site. Uma parte da base federal (Câmara, Senado ou governo federal) que não pode ser
   montada, porque a coleta dela falhou e falta um arquivo bruto ou por qualquer erro, fica como estava na base anterior
   (no Git), e o resto segue (`coleta/padronizar.py`; em 20/10/2026, sem isso, a Câmara derrubou a rodada inteira). Isso
   fica em `dados/processados/metadados.json` (`base_anterior`, com a data dos dados), na situação das fontes ("falhando",
   com a data) e no resumo da execução, que termina com erro depois de salvar.
3. Confere com os sites oficiais e faz checagens de sanidade (`coletar.py conferir --max-alertas 8`). Sem o arquivo bruto de
   uma parte (a coleta dela falhou), aquela comparação fica "não conferido"; com a Câmara fora do ar, as páginas que não
   abrem não contam como diferença (se nenhuma abrir, 1 alerta). A conferência não cai por isso. Se a Câmara ficou com a
   base anterior, a cota dela não é comparada com o site de hoje (os dados são os já conferidos quando foram publicados);
   por isso, a parte que ficou como na base anterior tem de ser igual, linha por linha e valor por valor, à base do último
   commit (`conferir.partes_seguradas`): diferente é erro nosso e vale 10 alertas (trava a publicação); sem a base do commit
   para comparar, 1 alerta. O relatório diz a parte e a data dos dados dela.
   Rodada à mão no Mac, onde os arquivos brutos do Senado e da Câmara só mudam quando alguém os baixa, a comparação dos
   outros gastos do Senado e a do auxílio-moradia ficam "não conferido" se o bruto tem mais de 8 dias.
   Cada Assembleia e cada Câmara das capitais tem um mínimo de pessoas no cargo e, desde 18/12/2026, também um máximo: no
   cargo ≤ cadeiras (checagem "cadeiras menos os no cargo", `conferir.checagem_cadeiras`). Onde o "no cargo" de hoje sai
   da lista oficial de exercício (`lista_oficial` no meta), passar reprova a rodada como o mínimo (10 alertas). Sem a
   lista, é a troca de titular e suplente na folha do último mês: 3 alertas, com o nome do lugar no fim da seção 7, que
   sozinhos não travam. Fica de fora a cidade em que o site diz isso numa nota (`nota_cadeiras` no meta: Aracaju, sem
   lista que abra, desde 19/11/2026). Desde 19/12/2026, nos meses passados que a lista preencheu (o campo `va` da pessoa:
   em exercício, sem a prestação do mês publicada; hoje só a Alerj), a mesma checagem vale mês a mês
   (`conferir.checagem_cadeiras_mes`, o pior desses meses). Os períodos no cargo vêm em meses inteiros, e quem sai e quem
   entra no mesmo mês aparecem no mês todo: a conta (`vereadores.comum.ocupacao_minima`) soma quem ficou o mês todo e o
   maior entre os que saíram e os que chegaram no mês. Desde 19/12/2026, a mesma conta vale para todos os meses de cada
   Assembleia e Câmara de capital (`conferir.historico_cadeiras`): o pior mês de cada lugar vai para a seção 7b do
   relatório, sem alerta, onde os meses passados ainda saem da folha ou da verba (que pagam o licenciado e o suplente no
   mesmo mês; em 19/12/2026, 23 lugares passavam das cadeiras em algum mês, e com 3 alertas cada a rodada não salvaria).
   Onde os meses passados saem da fonte oficial de exercício (`historico_oficial` no meta: a Alerj, Fortaleza, o Piauí e Goiás),
   passar em qualquer mês reprova a rodada (`conferir.checagem_historico`, 10 alertas). Onde a fonte dá o dia de cada
   afastamento e retorno (`oc_por_dia` no meta: o Piauí, o Recife, Fortaleza, Goiás e o Ceará), a conta é dia a dia (`vereadores.comum.ocupacao_por_dia`,
   o maior número de pessoas no cargo num mesmo dia; no dia da troca, quem sai e quem entra contam como um só), porque a
   conta do mês inteiro soma o titular que voltou por dois dias e o suplente que saiu nesses dias. Antes da conferência,
   a montagem já trava o lugar que não passaria numa checagem da conferência que é só dele (`vereadores.comum.trava_cadeiras`,
   em `camaras.json`, `assembleias.json` e `prefeituras.json`): as mesmas contas da conferência (`conferir.checagens_do_lugar`):
   as cadeiras, com ou sem a lista oficial, hoje e mês a mês; o mínimo no cargo (85% das cadeiras nas capitais, 90% nas
   Assembleias); nas capitais, os gabinetes com gastos no mês retrasado (60% das cadeiras; onde a verba sai depois da
   folha, o último mês com verba, e o `verba_ate` automático, que a meta marca com `verba_ate_auto`, recua no máximo 2 meses
   antes do último mês: além disso, a verba parou e confere-se o retrasado); nas prefeituras, o prefeito na
   folha do último mês e os secretários (60% da mediana de secretários por mês desde o começo do mandato; a mediana, e não o
   maior mês, porque no primeiro mês a folha paga a equipe que sai e a que entra: Natal tinha 27 em jan/2025 e 17 a 19
   depois). A Prefeitura do Rio não tem a checagem dos secretários (`sem_secretarios` em `prefeituras/rio.py`, com o
   motivo): o CSV da folha não traz o cargo, e só entram o prefeito e o vice. Esse lugar
   fica com a parte anterior, a recusa vai para a situação com o motivo (`<arquivo>#cid=<código>` ou `#uf=<sigla>`) e para
   o relatório da conferência (sem alerta, porque o publicado é a parte que já tinha passado), e os outros entram; a rodada
   segue. Antes de 19/12/2026, a trava cobria só as checagens de 10 alertas das cadeiras: três lugares sem lista com a troca
   na folha (3 alertas cada), ou um só numa semana com outros alertas, passavam do limite de 8, e um lugar só abaixo de um
   mínimo (no cargo, gastos, prefeito, secretários) reprovava a semana inteira. O mesmo vale para o lugar cuja
   montagem marca `_recusar` na meta, com o motivo: a fonte oficial de exercício faltou ou tem um nome que não se acha, e
   os meses da folha trariam o licenciado de volta ao cargo (RS e CE). A conferência continua como última barreira (o
   lugar novo, sem parte anterior, fica com o dado novo e passa por ela). Na situação, a parte segurada aparece como
   "Segurado pela trava da montagem" (e não "perda de cobertura"). Duas checagens contam os lugares segurados
   (`conferir.checagens_segurados`): 3 ou mais segurados nas rodadas dos últimos 7 dias é defeito que atinge muitos
   lugares de uma vez (a troca de legislatura, um erro da montagem) e trava a rodada (10 alertas, também enquanto
   continuarem segurados); um lugar segurado há mais de 14 dias vale 1 alerta, por todos, que sozinho não trava.
4. Se tudo estiver certo, salva os números novos neste repositório, e o Cloudflare Pages publica o site. Se o Git
   precisar trazer o que a rodada do Brasil enviou (rebase, e `coletar.py montar` quando há conflito), a conferência roda
   de novo sobre a árvore final antes do `git push`, que tenta até 3 vezes.
5. No fim, se alguma etapa terminou com erro (não por tempo), ou se a mesma fonte falhou 3 vezes seguidas
   (`dados/processados/coletas_exterior.json`; as etapas absorvem o erro de cada fonte para as outras seguirem), a
   execução termina com erro para o GitHub avisar, mas só depois de salvar o resto. O resumo da execução traz o código e a duração de cada etapa.

Se a conferência falhar, **nada é salvo**: o site anterior continua no ar e o GitHub manda um e-mail. O relatório da
conferência fica anexado em cada execução.

**Rede de segurança** (para uma falha tardia não jogar fora horas de coleta):
- **Ponto de retomada:** depois das etapas essenciais (padronizar, site, situação) e **antes** da conferência e do Git, o
  passo `python -m coleta.retomada guardar` empacota o que a rodada produziu (arquivos de `dados/` e `site/` diferentes
  do commit em que a rodada começou, comitados ou não, apagados inclusive, mais `dados/brutos`) e o workflow o envia ao
  **cache do GitHub Actions** (chave `trabalho-<número da rodada>`; pela documentação do GitHub, some se ficar 7 dias sem uso).
  Não é artefato: o artefato de um repositório público pode ser baixado por qualquer conta do GitHub, e o pacote leva
  `dados/brutos` (intermediários que não vão para o Git). O cache pode ser lido por outras
  execuções do repositório: não é lugar para dado reservado. O único artefato público é o relatório da conferência. Assim, um estouro do
  limite do job durante a conferência ou o Git não perde a coleta. Os downloads vão no cache de downloads, à parte.
- **Ponto de retomada parcial:** o mesmo pacote, guardado também antes dos Tribunais de Contas (chave
  `trabalho-<número da rodada>-parcial`). Quando o próprio GitHub derruba a rodada ("internal error"; em 08/12/2026, depois
  de 1h27 de coleta), nenhum passo seguinte roda, nem os do fim; a retomada usa então o parcial (o que veio depois dele fica
  para a próxima rodada).
- **Retomar:** Actions > Atualizar dados > Run workflow, marcar `retomar` e pôr em `run_id` o número da rodada que não
  salvou (está no resumo dela e na URL), depois de consertar o que falhou na `main`. O workflow busca o pacote no cache
  (falha se não achar) e `coleta/retomada.py restaurar` o valida **antes de extrair** (só arquivos comuns, só em `dados/` e
  `site/`, sem `..` nem caminho absoluto, os mesmos do manifesto) e **recusa se a `main` mudou, desde o commit de partida,
  algum arquivo de dados que o pacote traz** (um CSV que outra rodada enviou: aí é preciso a rodada completa). Nos arquivos
  gerados (`site/dados/`, `site/fotos/creditos.json`, `dados/processados/`), fica a versão da `main` e os arquivos do site
  são refeitos com os CSVs. A base federal (`dados/processados/`: lançamentos, políticos, equipe, resumo e metadados) fica
  sempre a da `main`, mesmo sem conflito (`retomada.BASE_FEDERAL`): o padronizar da retomada monta cada parte de novo com os
  brutos do pacote, e a parte que não monta fica como na base publicada, nunca como na base que a rodada que falhou montou
  (em 29/12/2026, a que reprovou na conferência). Depois, sempre, `coletar.py montar` (passo "Retomar - montar", `rotina/etapa-github.sh montar 20
  essencial`, sem coletar nada): a retomada vem depois de um conserto, e o conserto pode estar na montagem (em 22/12/2026,
  as 18 capitais seguradas e as recusas delas vinham no pacote; sem montar, a conferência contaria 18 lugares segurados, 10
  alertas). Com erro na montagem, nada é salvo (como padronizar e site). As etapas de coleta são puladas; roda padronizar,
  site, situação, conferência e salvar, com a mesma conferência final. Leva minutos. Pela linha de comando:
  `gh workflow run "Atualizar dados" -f retomar=true -f run_id=<número>`.
- **Segunda tentativa** (desde 24/12/2026): quando a rodada de terça não leu a Câmara, o Senado ou a presença e os
  projetos porque o site não respondeu ao servidor do GitHub, Run workflow com a entrada `etapas` (por exemplo
  `camara senado atividade`) faz uma rodada nova (outro servidor) só dessas etapas, mais as essenciais (padronizar, site,
  situação), a conferência e o salvar; o resto fica como está. Pela linha de comando:
  `gh workflow run "Atualizar dados" -f etapas="camara senado atividade"`. Cada etapa da lista passa por
  `python -m coleta.onde repetir <etapa>` (`onde.repetir`), que só a deixa rodar se for federal (uma fonte só: a de
  várias fontes, como vereadores, releria na mesma semana as que deram certo), se a última tentativa de fora falhou e se o
  erro anotado mostra só falta de resposta (`onde.sem_resposta`: prazo da conexão ou da resposta, DNS, 5xx, e o disjuntor
  ou o robots.txt quando o tipo das falhas é um desses). Todo o resto não libera: bloqueio (403, conexão cortada ou
  recusada, `onde.bloqueio`, que não se tenta de novo, nem de outro servidor), 4xx, TLS, erro de código, o fim do tempo da
  rodada, erro sem o tipo (o texto de 22/12/2026, "site fora do ar ou bloqueado", de antes de o erro do robots.txt trazer o
  tipo) e qualquer bloqueio no meio de várias falhas: a Câmara e a presença contam os erros por tipo na mensagem
  (`util.resumo_dos_tipos`, que começa com "não só falta de resposta" quando um dos tipos é outro), e o disjuntor diz o
  tipo das falhas que o abriram. O fim do tempo da rodada guarda o erro anterior no texto ("; antes: ..."). A etapa que deu
  certo na terça não é lida de novo na mesma semana. A entrada só aceita os nomes de `onde.ETAPAS_REPETIVEIS` (camara,
  senado, atividade, executivo, municipios, renda), separados por espaço ou vírgula: qualquer outra coisa (aspa sem par,
  só uma vírgula, nome errado) é erro, nenhuma etapa de coleta roda, só as essenciais, e a execução termina com erro (até
  24/12/2026, `camara"` ou "," virava rodada completa). Uma tentativa só por falha: a falha da segunda tentativa (e o fim
  do tempo nela) fica marcada em `coletas_exterior.json` (`segunda_tentativa`), e a etapa só volta a ser repetível depois de
  uma falha da rodada normal. Essa marca só existe se a segunda tentativa salvar: se ela não salvar (conferência acima do
  limite, por exemplo), `coletas_exterior.json` fica como estava e a regra deixaria repetir de novo; não repita sem ver o
  motivo no resumo da execução. Com a Câmara ou o Senado, o governo federal roda junto quando um dos dois rodou: a base
  unificada precisa das três partes lidas na mesma rodada (`dados/brutos` não vai para o Git; sem os arquivos, a parte do
  governo federal ficaria como "base anterior", e o site perderia o número de viagens dos ministros, que `coleta/site.py`
  lê dos brutos). Ele não baixa nada de novo: na segunda tentativa, o que outra execução gravou dentro da janela de
  `util.dado_velho` e continua igual vale como lido (o arquivo de viagens do ano, ~150 MB, é relido a cada 6 dias, e até
  24/12/2026 a segunda tentativa o baixava de novo); só um mês que o Portal ainda não tinha publicado é pedido, como em
  toda rodada. A parte que a segunda tentativa não releu porque deu certo na terça fica
  como na base de terça e não aparece como falha na situação (`situacao.parte_anterior_em_dia`: a base de onde ela veio foi
  montada depois do último sucesso). Se a rodada de terça não salvou, a segunda tentativa vai junto com a retomada
  (`-f retomar=true -f run_id=<número> -f etapas="camara senado atividade"`): o pacote traz o governo federal, que não roda
  de novo. Se a segunda tentativa também falhar, fica o plano B (abaixo).
- **Salvar:** só o `git push` publica, e ele só roda depois da conferência, que é repetida sobre a árvore final (depois
  do rebase e do `montar`); o relatório dessa conferência vai para `conferencia-final.md` fora da árvore (senão o
  `pull --rebase` seguinte falharia por árvore suja); o push tenta até 3 vezes; conferir e salvar têm 20 minutos cada.
  Mais de 3 causas de erro de verdade nas etapas: nada é salvo. As etapas que caíram porque o mesmo site não respondeu
  ou recusou (sem resposta, robots.txt que não abriu, disjuntor, HTTP 403, 429 ou 5xx) contam como uma causa só:
  `coletar.py` anota o site em `$RUNNER_TEMP/causas.txt` (`util.host_da_falha`); erro de código conta por etapa (desde
  22/12/2026, quando a API da Câmara fora do ar para o GitHub derrubou `camara` e `atividade`, que contavam como dois).
  O site no ar não muda se a rodada falha.
- **Aviso:** o resumo da execução diz numa linha "NADA FOI SALVO: motivo", se o pacote foi guardado (pelo resultado do
  passo, não por existir arquivo) e como retomar (`rotina/avisar-rodada.sh`). Se a rodada não salvou e o robô não envia
  nada ao repositório há mais de 9 dias (commits "Atualização dos dados"), abre uma issue ("A rodada semanal de dados não
  salva nada há mais de uma semana"; as seguintes viram comentário). Falha do `gh` vira aviso na execução, sem abrir issue
  duplicada.
- **Fila:** `concurrency` com `cancel-in-progress: false`: uma rodada nova (agendada, manual ou retomada) espera a que está
  em andamento, sem cancelá-la.
- Os testes do início (pandas, gravação, disjuntor, fontes, rodada) param a rodada em segundos se o código está quebrado.
  Um "ensaio" de padronizar + site com os dados do Git não é possível: o `padronizar` lê `dados/brutos`, que não vai
  para o Git (a coleta da Câmara o gera). `coleta/testes_rodada.py` simula os passos do workflow contra um repositório
  remoto local (commit, rebase, conferência de novo, push recusado), o pacote (tar cortado, caminhos e links
  inseguros, conflito) e o aviso (falhas do `gh`).

A primeira rodada com o cache de downloads vazio (ou depois de um mês sem rodar) é a mais longa: só a Câmara leva
perto de 1h40 para ler as páginas de cada deputado, os Tribunais de Contas levam uns 80 minutos e as Assembleias uns 45
(medido em 07/10/2026 numa cópia limpa do repositório, sem cache, com as etapas em paralelo); vereadores, prefeituras e
governadores, uns 10 a 13 minutos cada. As seguintes, com o cache da semana anterior e os CSVs que já estão no Git, são
bem mais curtas.

**Site que para de responder:** `coleta/util.py` tem um disjuntor por site (`DISJUNTOR_FALHAS`): depois de 6 falhas de
conexão seguidas (nenhuma resposta, nem de erro) num site, os pedidos seguintes a ele falham na hora por 15 minutos
(`HostIndisponivel`, que é um erro de conexão comum), e a conexão tem prazo de 20 s para abrir. Sem isso, cada um dos
milhares de pedidos esperava 90 s, 4 vezes. Foi o que se viu em 07/10/2026, quando o site da Câmara passou a não
responder ao computador da simulação (e a conexão ficou sem resposta, sem recusa) no meio de uma primeira leitura de
~7.000 páginas; a rodada de 06/10 do GitHub pode ter passado pelo mesmo. Não é uma forma de passar por bloqueio: é parar
de insistir. Um site cujo robots.txt não responde vale como "fechado" por 5 minutos (o Crawl-delay não é conhecido;
`RobotsInacessivel`, que `baixar` não repete: em 22/12/2026, as 4 tentativas com 18 s de espera, todas sem pedido, fizeram
o balanço passar 14 minutos na API da Câmara fora do ar), e erro de certificado não conta como site fora do ar. `baixar`
também não repete o 403 (bloqueio). O robots.txt que não abriu diz o que aconteceu (`util.tipo_do_erro`: prazo da conexão,
prazo da resposta, DNS, conexão recusada, conexão cortada, TLS ou o código HTTP), na mensagem do erro, que vai para a
situação, e numa linha do log por site e por processo; o robots.txt que responde 5xx também vai para o log, uma vez (os
pedidos seguem, com pausa). No começo da rodada do GitHub, o passo "Anotar o servidor do GitHub" põe no log e no resumo da
execução a região e a nuvem do servidor (`onde.servidor_do_github`: o `.setup_info` do runner, o mesmo que o GitHub mostra
em "Set up job"; sem ele, o fabricante da máquina e o domínio do DNS), sem pedido nenhum: em 22/12/2026, na AWS em
us-east-1, a Câmara, o Senado e mais 13 sites do governo não responderam à conexão (3 endereços × 20 s na Câmara);
em 12 e 16/12, na AWS em us-west-2, abriram. Testes: `python3 -m coleta.testes_disjuntor` (disjuntor, pausas do robots.txt e sites que pediram para parar) e `python3 -m coleta.testes_rodada` (tempos, prazo geral e códigos de saída de `rotina/etapa-github.sh`, e a conta do orçamento do workflow). Em 06/10/2026 a rodada
única da época (`coletar.py tudo`, limite de 2h30) foi cancelada pelo limite sem salvar nada; foi por isso que a
coleta passou a ser em etapas.

**Arquivos do TSE:** os zips do TSE (`cdn.tse.jus.br`: candidaturas de 2022, 2024 e 2026 e bens declarados) passam por
`util.arquivo_eleitoral`: ficam no cache e são baixados de novo depois do prazo de cada robô (30 dias nos municípios e
nos bens, 60 nas capitais; sem prazo nas Assembleias e nos Tribunais de Contas). O cache guarda só as colunas usadas
(`util.COLUNAS_TSE`): as outras saem antes de o arquivo ser gravado, e a cópia de antes desta regra (12/2026) é acertada no
lugar, sem baixar de novo e com a mesma data, no começo de qualquer etapa do `coletar.py`. Robô que precisar de outra coluna:
acrescentar lá e trocar o nome do arquivo no cache. Arquivo novo com defeito no meio, ou sem nenhuma coluna conhecida, não
substitui a cópia: a falha vai para a situação, na linha do TSE (`federal/tse`, que só existe enquanto a falha dura), com a
data da cópia que ficou, e não conta alerta na conferência. Teste: `python3 -m coleta.testes_tse_cache`. Se a atualização falhar (403, site fora
do ar, resposta que não é zip ou zip que não abre) e houver uma cópia, fica a cópia, com aviso no log. Cópia que não abre
(zip cortado ou estragado no cache, `util.zip_abre`) não conta como cópia; e, nas capitais, o zip que abre mas não se lê
(estragado no meio) também dá lugar à cópia do Git (abaixo). 403 ao robô é bloqueio: com a cópia,
o mesmo endereço só é pedido de novo 30 dias depois do 403, em qualquer rodada (`util.RECUSA_403_DIAS`; a anotação fica em
`dados/cache/recusas_403.json`, que o cache de downloads do workflow leva de uma rodada para a outra, e a espera conta do
403, não da rodada que esperou); as fotos do TSE seguem a mesma regra. Sem cópia, o 403 só não se repete na mesma rodada
(`util.recusado_403`: no GitHub, a mesma execução do workflow; no Mac, 12 horas). Sem cópia nenhuma no cache, as
capitais montam com a cópia do que já foi lido do TSE, no Git (`dados/municipios/<cidade>/candidatos_tse_2024.csv`: número
da candidatura, nomes, partido, gênero e situação, sem CPF; `vereadores.comum.candidatos_tse`; também com o zip estragado,
pelo CRC de `util.zip_inteiro`; com o zip inteiro que não se lê, por coluna mudada no TSE ou erro nosso, a cópia fica e a
falha vai para a situação da cidade, `util.anotar_leitura`, recusa do tipo "leitura" que não conta como lugar segurado,
porque um cabeçalho mudado derrubaria as 18 capitais de uma vez e pararia a rodada), e os vereadores eleitos de
todas as cidades ficam como estão em `dados/municipios/vereadores.csv`. Em 22/12/2026, o zip de candidaturas de 2024 do
GitHub (de 20/10) passou dos 60 dias, o TSE respondeu 403 ao GitHub, cada capital pediu o arquivo de novo (21 vezes, 4
tentativas cada) e 18 capitais ficaram sem montar (a gravação segura manteve a parte anterior de cada uma).
Os outros usos do zip do TSE (Assembleias, Tribunais de Contas, municípios, bens) não têm cópia no Git: sem zip que abra,
a parte que precisa dele fica com o que já estava gravado (os vereadores eleitos, em `municipios`) ou falha, com o erro na
situação, e o que já estava gravado continua.

**A virada de 06/01/2027 (temporário: sai do projeto em 08/01/2027).** Os governadores e vices eleitos tomam posse em
06/01/2027 (EC 111/2021). Os dados já trazem a troca (bloco `el`), e no navegador ela acontece sozinha à 0h; o HTML pronto,
que os buscadores e as prévias de link leem, só muda num build feito nesse dia, e o build só roda quando chega algo ao
`main`. O workflow `.github/workflows/posse-2027.yml` faz esse push de madrugada:

- **Como usar:** em 05/01/2027, aba **Actions** → **Posse de 06/01/2027** → **Run workflow**, sem marcar o ensaio (ou
  `gh workflow run posse-2027.yml --ref main`). **O recomendado é apertar às 21h (Brasília).** A janela abre às 18h15 e vai até as
  23h59; às 21h, a espera é de 2h50, menos do que uma rodada semanal já durou. O primeiro job espera até 23h50 e o segundo publica
  à 0h05 (são dois porque um job dura no máximo 6 horas).
- **Outra vez por volta das 23h40,** como cobertura: a segunda execução fica na fila ("Pending") e só começa quando a primeira
  acaba. Se a primeira tiver publicado, ela só confere; se tiver caído, ela publica. Um horário de reserva que chegar no meio pode
  tomar o lugar dela na fila ("Cancelled") e faz o mesmo. O que a fila não cobre: a primeira parada sem acabar, esperando um
  servidor. Nesse caso, **Cancel workflow** nela, e a da fila começa.
- **Se ninguém apertar o botão,** a tarefa publica sozinha: oito horários agendados, da tarde de 05/01 à manhã de 06/01, fazem o
  mesmo, com as mesmas travas. O GitHub atrasa o disparo agendado em horas e, com carga alta, pode descartar algum: o site
  pode mudar só de manhã ou à tarde ou, se nenhum disparar, não mudar. O botão é o caminho certo; os horários são a reserva.
- **O que publica:** o que estiver no `main` à 0h05 (o que chegou durante a espera entra), mais as datas das páginas
  (`publicacao/lastmod.json`), num commit só. Nenhum robô roda e nenhum dado muda. Depois, espera até 20 minutos e confere no
  ar se `/governadores` mostra os 27 eleitos.
- **Uma vez só:** antes de enviar, olha se o site já mostra os eleitos e se já chegou ao `main` algum commit feito depois da 0h
  (o push dele também faz o build); nos dois casos, só confere. As execuções entram numa fila própria, uma por vez: o botão e
  os horários na mesma noite dão um commit só. O botão que fica em "Pending" achou outra execução já esperando a 0h. Na fila só
  cabe uma; se chega mais uma, o GitHub cancela a que estava nela ("Cancelled", que não é falha), e a mais nova confere no lugar.
  Se outro push chegar no meio e o GitHub recusar o da tarefa, ela tenta de novo sobre o `main` novo (até 5 vezes) com um commit
  vazio, sem refazer o build nem as datas, para o pior caso (~80 min) caber no prazo do job (90 min).
- **Com a rodada semanal em andamento** (05/01 é terça), o commit vai vazio, sem o `lastmod.json`, que a rodada também grava:
  o Cloudflare Pages faz o build do mesmo jeito, e a rodada salva depois sem conflito.
- **Trava de data:** fora da janela (05/01/2027, 18h15, a 06/01/2027, 23h59), nada se publica: a execução à mão termina em
  vermelho, com o motivo, e a agendada sai sem erro. O cron não escolhe o ano: se o arquivo ficar no repositório, os horários
  disparam de novo em 05 e 06/01/2028, mas a trava tem o ano, e nada se publica.
- **Desligar:** aba **Actions** → **Posse de 06/01/2027** → menu **···** → **Disable workflow** (ou
  `gh workflow disable posse-2027.yml`) desliga o botão e os horários. Não para a execução que já está esperando ou na fila: essa
  se cancela à parte, em **Cancel workflow** (ou `gh run list --workflow posse-2027.yml` e `gh run cancel <número>`).
- **Ensaio** (a opção do Run workflow, em qualquer dia): faz tudo com o dia simulado (`GERAR_HOJE`), menos o commit e o push, e
  confere se a página no ar abre do servidor do GitHub. Nunca publica: é um job à parte, com chave só de leitura
  (`contents: read`), e o script recusa o commit e o push sem `ENSAIO=nao`. Por isso não prova a permissão de envio, que é a
  mesma que a rodada semanal usa toda semana. Convém repetir depois de cada mudança no site até 05/01.
- **Se falhar** (build que não passa, push que não entra, página que não muda), a execução termina em vermelho com a razão. A
  saída é qualquer push para o `main` em 06/01, com o `git pull --ff-only` antes: o commit da tarefa pode já ter entrado.
- **Depois, sempre:** o commit da tarefa entra só no GitHub. Antes de qualquer push ou rodada no computador,
  `git pull --ff-only`; o push seguinte leva o commit também ao Codeberg. Se o pull recusar, porque já há commit
  local: `git pull --no-rebase` (junta os dois com um merge) e o push. Sem o pull, o GitHub recusa o push e o Codeberg aceita, e os
  dois ficam diferentes; a saída é a mesma, `git pull --no-rebase` e push. Nunca rebase num commit que já foi ao Codeberg:
  o `git pull --rebase` (que a rodada do Brasil também faz, em `rotina/semana-brasil.sh`) tira esse commit do ramo local, ou
  o reescreve, e o Codeberg recusa os pushes seguintes.
- **O ensaio da espera longa** (`.github/workflows/posse-2027-espera.yml` e `rotina/ensaio_espera_2027.py`): os dois jobs com a
  espera mais longa que o dia pode ter (5h35, de 18h15 a 23h50, a passagem e mais 15 min) e, no lugar de publicar, o ensaio de
  sempre. Fica num arquivo à parte, para não mexer nos jobs que publicam; só tem chave de leitura. O resumo diz quanto cada job
  esperou por um servidor. Botão: aba **Actions** → **Posse de 06/01/2027: ensaio da espera longa** → **Run workflow** (leva quase
  6 h; uma segunda execução, com `minutos` = 1, disparada durante a primeira, mostra a fila).
- **O commit de emergência** (`rotina/posse_emergencia.py`), se a tarefa não publicar: em 05/01, depois do último push do dia,
  `python3 rotina/posse_emergencia.py criar` faz um commit vazio sobre o `main` do GitHub, testa numa cópia e mostra o hash, sem
  enviar nada; em 06/01, a partir de 0h05, `python3 rotina/posse_emergencia.py enviar <hash>` o envia, só ao GitHub, e confere no ar.
  É vazio porque basta chegar algo ao `main` depois da 0h, e assim não muda dado nem dá conflito; faltam só as datas do mapa do site,
  que a rodada seguinte põe. Se a tarefa já tiver publicado, o `main` andou, e o GitHub recusa o envio.
- **As rodadas de dados param nessa virada** (`rotina/trava_virada.py`): em 05/01/2027, a rodada só começa à mão; das 18h ao fim
  de 06/01, nenhuma roda nem envia nada ao `main`. A semanal é marcada para a terça 05/01 às 8h17, mas, nas 13 vezes de 06/10 a
  29/12/2026, começou de 4h22 a 21h45 depois da hora (as disparadas à mão, em até 8 segundos).
  - **A agendada** não roda em hora nenhuma de 05 e 06/01, comece quando começar: um job curto (`trava`) vê a data e o que
    disparou a execução, o job da rodada fica pulado, e ela termina sem erro, sem coletar nem gravar cache, com o motivo no resumo.
  - **À mão, em 05/01**: a completa, até as 13h29 (18h, menos a rodada mais longa já vista, 3h50, e 40 min de folga); a retomada,
    até as 16h59. Nesse dia, a coleta para às 17h25, o job acaba antes das 18h e o passo de salvar recusa o envio a partir das
    17h55, em cada tentativa.
  - **Para rodar em 06/01**, só à mão, com a opção `depois_da_posse`, e só se `/governadores` no ar já mostrar os 27 governadores.
  - **Sem a rodada de 05/01**, a seguinte se faz à mão de 07/01 até 10/01, sem esperar a de 12/01: o ensaio de 04/01 renova os
    downloads guardados só por 7 dias.
  - **Nada de "Re-run"** em 05 e 06/01 numa execução criada antes do push de 02/01 (a de 29/12, que falhou, por exemplo): ele usa o
    workflow do commit antigo, sem a trava, e poderia enviar ao `main` no meio da virada. De 07/01 em diante, também não numa
    execução de 05/01: ela guarda o limite de tempo mais curto daquele dia. Nos dois casos, **Run workflow**.
  - **Se a trava falhar** nesses dois dias, a rodada à mão não roda (acaba em vermelho no primeiro passo): a data é conferida
    também no próprio shell do workflow. **Nos outros dias**, o job só olha a data, e a rodada segue com os mesmos prazos; à 0h de
    07/01, tudo isto perde o efeito sozinho.
  - **A rodada do Brasil** não roda em 05 nem em 06/01, nem com `--agora`; a que começou antes deixa o commit no Mac, com aviso.
  - **Para ensaiar:** **Atualizar dados** → **Run workflow** → `ensaiar_trava` mostra no resumo o que ela decidiria em cada hora;
    nenhuma rodada roda. O ensaio também lê, sem gravar, os downloads guardados da última rodada (735 MB): o GitHub apaga o que
    fica 7 dias sem uso, e, sem eles, a rodada seguinte leria ~7.000 páginas da Câmara de uma vez, mais do que ela aguenta. O
    ensaio de 04/01 leva o prazo até 11/01.

A lógica da tarefa fica em `rotina/posse_2027.py`. Testes, com horas simuladas e um repositório local (só a biblioteca padrão):
`python3 rotina/testes_posse_2027.py`, `python3 rotina/testes_virada_2027.py` (a fila, a espera longa e o commit de emergência) e
`python3 rotina/testes_trava_virada.py`.

**O que sai em 08/01/2027,** antes da rodada de 12/01, por quem cuida dos dados:

- **Sempre:** `.github/workflows/posse-2027-espera.yml`; em `rotina/`, `posse_emergencia.py`, `ensaio_espera_2027.py`,
  `trava_virada.py`, `testes_virada_2027.py` e `testes_trava_virada.py`; em `atualizar-dados.yml`, o job `trava`, o `needs`, o `if` e o
  `env` do job `atualizar`, o primeiro passo dele, o `timeout-minutes: 355` de volta, a data no prazo da coleta e no envio e as duas
  opções; em `semana-brasil.sh`, a função `virada` e as duas linhas que a usam; e o que esta parte diz deles.
- **Só se nenhum estado estiver segurado** (nenhum `posse_segurada` em `dados/governadores/governadores.json`), tudo junto: a tarefa
  (`.github/workflows/posse-2027.yml` e `rotina/posse_2027.py`), os testes dela (`rotina/testes_posse_2027.py`) e o comando
  (`rotina/segurar_posse.py`, os testes dele em `coleta/testes_posse.py`, `_posse_segurada`, `_chama_o_comando` e
  `_so_o_comando_segura`, o que lê a marca em `coleta/governadores.py`, `como_planejado` e `nota_segurada`, com as chamadas nos testes, e o
  parágrafo dele em "Governadores"); e o resto desta parte.
- **Com algum estado segurado,** esse segundo grupo fica inteiro: os testes do comando usam a tarefa e os testes dela, e, se só uma parte
  saísse, os testes rápidos falhariam e a rodada pararia. Ficar não atrapalha: fora da janela de 05 e 06/01/2027, a tarefa não publica
  nada. O estado que tomou posse noutro dia continua com a marca (`UF 2027-01-06` poria a data errada), e os testes da posse contam com
  06/01 nos 27: nesse caso, o grupo só sai junto com a mudança desses testes.

**Plano B: a Câmara e o Senado lidos do Mac.** Se a rodada de terça e a segunda tentativa (acima) não leram a Câmara e o
Senado porque os sites não responderam ao GitHub, a leitura se faz no Mac, que está no Brasil. Antes: a falha foi falta de
resposta (a situação e o resumo da execução dizem o tipo do erro); depois de um bloqueio (403, conexão cortada ou
recusada), nada se lê sem decisão de quem cuida do projeto. A árvore precisa estar limpa (o plano roda o código da
árvore, e um arquivo mudado pela metade entraria na base), e cada site é lido uma vez na semana. Os brutos que já estão no
Mac (`dados/brutos`, fora do Git) são de outras leituras (em 12/2026, a Câmara de 30/09 e de 11/12, o governo federal de
29/09): o primeiro passo os move para `dados/brutos/antes/` (nada se apaga), para que uma parte que não for lida agora
fique como na base anterior, com a marca, em vez de entrar com arquivos velhos. Os comandos vão encadeados com `&&`: o
que falhar para a cadeia (rode de novo a partir dele; a Câmara continua de onde parou). Antes, `git status --short` tem
de sair vazio (nada mudado à mão); o `git pull` traz a última rodada do GitHub. A Câmara leva de 15 a 30 min (~4.000
páginas); o governo federal entra porque a base precisa das três partes lidas agora; a conferência que passa de 8 alertas
sai com o código 4, e a cadeia para antes do commit. O bloco não tem comentários: o zsh do Mac, sem a opção
`interactivecomments`, não os aceita na linha de comando. Na pasta do projeto:

```bash
git pull --ff-only &&
mkdir -p dados/brutos/antes &&
find dados/brutos -maxdepth 1 -type f \( -name 'camara_*' -o -name 'senado_*' -o -name 'executivo_*' \) \
  -exec mv {} dados/brutos/antes/ \; &&
.venv/bin/python coletar.py camara &&
.venv/bin/python coletar.py senado &&
.venv/bin/python coletar.py executivo &&
.venv/bin/python coletar.py padronizar &&
.venv/bin/python coletar.py site &&
.venv/bin/python coletar.py situacao &&
.venv/bin/python coletar.py conferir --max-alertas 8 &&
bash rotina/lastmod.sh 180 &&
git add dados/processados dados/portal_transparencia dados/camara dados/senado dados/referencia site/dados publicacao/lastmod.json &&
git commit -m "Atualização dos dados (Câmara e Senado lidos do Brasil): $(date +%d/%m/%Y)"
```

O `padronizar` também se protege (`padronizar.conferir_leitura`, desde 24/12/2026): a parte cujos brutos foram gravados
com mais de 36 horas entre o mais velho e o mais novo (a lista de deputados fica 1 dia no cache), ou antes da data da
mesma parte na base anterior (com 1 dia de folga, porque a base do GitHub tem a hora em UTC), fica como na base anterior,
com o motivo (`BrutosDeOutraLeitura`) em `metadados.json`, na situação e no aviso do fim da rodada.

O `git push` publica. A presença e os projetos (`coletar.py atividade`, também na Câmara e no Senado) podem esperar a
rodada da terça seguinte; se forem lidos no mesmo dia, uma hora depois da Câmara (ela para de responder depois de ~6.000
pedidos em ~40 min) e com `dados/atividade` no `git add`. A leitura do Mac fica em `coletas_brasil.json`, e a situação
mostra o sucesso de lá. As fontes federais nunca passam para a rodada do Brasil (`onde.GRUPOS_DA_RODADA_BRASIL`): até
12/2026, duas falhas de fora com um sucesso do Mac faziam o GitHub deixar a fonte para a rodada do Brasil, que não lê a
Câmara nem o Senado, e ela ficaria 28 dias sem coleta. O Mac usa o Python 3.12 e o GitHub, o 3.11: alguns valores do site
podem mudar em centavos na rodada seguinte. O cache de downloads do GitHub some depois de 7 dias sem uso: uma semana sem
rodada no GitHub faz a seguinte começar com o cache vazio (ver acima).

A legislatura atual termina em janeiro de 2027. A partir de fevereiro de 2027, as etapas que dependem dela (`camara`,
`senado` e `atividade`, `coletar.DA_LEGISLATURA`) ficam paradas, com um aviso, até `coleta/config.py` ser atualizado para a
nova legislatura; as outras seguem, inclusive o governo federal, que tem período próprio (`config.meses_do_executivo`; o
mandato do Presidente troca em 05/01/2027). Até 18/12/2026, a rodada inteira parava. A 57ª ainda muda depois de janeiro: a
cota de nov/2026 só fecha em 01/03/2027, a de dez/2026 em 01/04 e a de jan/2027 em 02/05/2027 (90 dias; ver "Mês em
curso"), e os contracheques de jan/2027 saem em fevereiro. Até lá, a coleta da 57ª precisa continuar nessas partes
(`dados/referencia/posse-2027.md`, item 4); se parar antes, esses meses ficam no total e fora da média de quem saiu.

**Janeiro.** Nas fontes com um arquivo por ano (cota da Câmara e do Senado, eventos e proposições da Câmara, votações do
Senado, verba das Assembleias de MS e SC, TCE-RJ), o do ano novo pode ainda não existir (`coleta/ano_novo.py`). O 404 dele é aviso,
no log e na situação, até 28/02 de cada ano e enquanto a base não tiver nenhum dado do ano; depois, ou com dado do ano na base, é
falha. Outro erro no ano corrente (403, 500, prazo esgotado, arquivo que não abre) é sempre falha, mas os anos anteriores são
lidos e gravados. A resposta com código 200 que não é o arquivo pedido (uma mensagem, colunas com outro nome, um arquivo cortado, o do
ano passado) também é falha, e a cópia que já havia fica. Em janeiro, o ano que acabou continua no prazo de releitura do ano corrente (`config.ANO_ABERTO`), e as páginas do
ano novo por deputado não são pedidas. No site, as primeiras notas do ano novo de cada Casa esperam o primeiro salário dela no ano
(`site.sem_ano_sem_salario`), para a página não mostrar o ano com R$ 0 de salário; na base, elas entram na hora. Teste, com o relógio simulado: `python3 -m coleta.testes_virada`.

### Duas rodadas: nos EUA e no Brasil

Vários portais de estados e capitais só abrem de dentro do Brasil, e o GitHub Actions roda nos EUA. Por isso há
duas rodadas: a do GitHub, toda semana, e a do Brasil, uma vez por mês (desde 03/10/2026; antes era semanal).

| Rodada | Onde | Quando | O que faz |
|---|---|---|---|
| Exterior | GitHub Actions | toda terça, 8h17 | Tudo o que abre de fora (`CONTAS_ONDE=exterior`), menos as fontes congeladas |
| Brasil | Um computador no Brasil (`rotina/semana-brasil.sh`, pelo launchd do macOS, que chama o script todo dia às 13h07) | uma vez por mês, a partir da terceira terça-feira (a primeira terça depois do dia 14), às 13h07; se o computador estiver desligado, no primeiro dia em que estiver ligado. Próximas: 20/10, 17/11 e 15/12/2026 | `pip install -r requirements.txt`; `python3 coletar.py brasil`: as fontes que só abrem do Brasil e as que falharam de fora, menos as congeladas e as que já estão em dia (o último mês fechado já está no site e a última coleta certa tem menos de 25 dias, `onde.em_dia`: nas Câmaras de BH e do Rio, o último mês do site é o do subsídio da lei, e a coleta ficou parada de 02/10 a 12/2026); refaz os arquivos do site a partir dos CSVs; commit só dos dados e push |

A rodada do Brasil é mensal porque quase todas as fontes que só abrem do Brasil publicam uma vez por mês: com a
terceira terça-feira, a folha do mês anterior já saiu na maioria delas, e o computador precisa estar ligado um dia por
mês. Uma fonte que falha de fora espera a rodada do Brasil seguinte (até um mês).

- **Fontes congeladas** (`CONGELADAS` em `coleta/onde.py`): a fonte parou de publicar o que o site mostra. O site fica
  com o último dado, a página de atualização diz "Congelada: dados até ..." com o motivo, e o robô só tenta de novo a
  cada 90 dias (se a fonte voltar, a situação avisa, e ela sai da lista à mão). Desde 03/10/2026: a folha do Pará (dados
  até mar/2026: a consulta pública não mostra mais quem tem mandato eletivo), a folha do Rio de Janeiro (dados até
  mar/2026: o governador em exercício é o presidente do Tribunal de Justiça, pago pelo Tribunal) e a Prefeitura de
  Campo Grande (dados até fev/2026: a consulta não traz a folha depois disso). Desde 27/10/2026, só a verba
  da Câmara do Recife (dados até dez/2025: o servidor da Câmara responde HTTP 500 à consulta desde 20/10/2026), por decisão do
  Jean-François: `"so_a_verba"` em `CONGELADAS`, a folha e a lista de vereadores seguem e a coleta da verba não tenta de novo.
  Desde 16/12/2026, a Assembleia do Paraná (dados até set/2026), com `"bloqueio"`: o portal da Alep responde 403 ao robô
  (de fora desde 03/11/2026 e do Brasil em 17/11 e 15/12/2026), o site está em `SITES_PARADOS` e nenhuma rodada tenta de
  novo, nem a cada 90 dias; a página de atualização diz "Coleta parada: dados até 09/2026" com o motivo. Fonte congelada
  ou parada não faz a execução do GitHub terminar com erro (`onde.conta_no_aviso`). Desde 17/12/2026: a Prefeitura de
  Curitiba (dados até out/2026), com `"bloqueio"`: a página responde ao robô com o desafio anti-robô de um firewall (SafeLine,
  HTTP 468, do Brasil) e com 403 de fora. A verba da Assembleia do Rio de Janeiro ficou congelada de 17 a 18/12/2026 (a Alerj
  refez o portal DOCIGP), até o robô passar a ler a página nova.
- **Folha de governador é complemento da lei**: o subsídio dos 27 governadores e vices vem da lei, e o site o mostra
  sempre; a folha só acrescenta 13º, férias e abate-teto. Folha de governador que quebrar e cujo conserto passar de
  cerca de 1 hora é congelada, e o site fica com o valor da lei.
- **Plano de queda** (`dados/referencia/plano-de-queda.json`): o que fazer quando quebra cada uma das 17 fontes de
  risco alto do raio-X (`dados/processados/raio-x-fontes.md`). A regra geral é a mesma: o robô que falha não apaga o
  último dado bom, e o conserto só vale se couber em cerca de 1 hora; passou disso, a fonte é congelada. O relatório de
  situação mostra o plano ao lado de cada fonte que falhar.
- **Gravação segura** (`gravar_csv`, `gravar_json`, `gravar_linhas` e `gravar_com` em `coleta/util.py`, desde
  04/10/2026): todo arquivo de dados (`dados/` e `site/dados/`) é gravado primeiro num arquivo temporário ao lado
  (`.novo.<nome>`, fora do Git) e comparado com o anterior. Fica o anterior quando o novo vem vazio, quando um mês (nos
  CSVs) ou uma cidade, estado ou órgão (nos JSON do site; também cada cidade dentro de `m` e cada chave de um
  dicionário de cidades) que existia some, quando um mês ou grupo perde mais de 20% das entidades (pessoas, gabinetes,
  municípios; com pelo menos 3 a menos) ou mais da metade das linhas (com pelo menos 10 a menos), e quando uma coluna de
  valor (CSV) ou um campo (JSON: a série `t`, o `per`) que tinha valor fica vazio ou zero em todos (ou perde mais da
  metade, com pelo menos 10 a menos). O novo que não se lê (JSON inválido, gzip quebrado) é recusado mesmo sem anterior
  ou com o anterior também quebrado. JSON com NaN ou Infinity (o `json.dumps` do Python os escreve quando falta um valor
  numa conta do pandas) conta como inválido, porque o navegador não abre o arquivo (desde 24/12/2026); JSON inválido não
  entra nem com `motivo`. Dados e o arquivo de controle que diz o que já foi lido ("meses lidos", "resumo")
  vão juntos por `gravar_varios`: todos ou nenhum, com o controle por último. A recusa não para a rodada: vai para o log, para `dados/processados/recusas_<lugar>.json` e para a situação
  ("falhando", com "recusado por perda de cobertura, N para M"), e a fonte em coleta é marcada como falha. A recusa
  repetida guarda o dia em que começou (`desde` no evento, `util.desde_da_recusa`; `quando` é o da última): a situação, o
  site ("a coleta falhou desde") e a conferência mostram esse dia, e não o da última rodada (antes de 19/12/2026, um
  lugar recusado havia semanas parecia recusado desde a última rodada). Os eventos levam o fuso (o Mac grava a hora de
  Brasília e o GitHub, UTC; a ordem entre os dois lugares é pelo instante em UTC, `util.instante`), e a recusa de um lugar
  que não está mais no arquivo (saiu da base) fica de fora da situação e da conferência (`util.parte_no_arquivo`). A
  gravação por partes (`gravar_json_por_parte`) não dá como aceita a parte que a trava da montagem segurou na mesma
  execução (até 19/12/2026, nas Câmaras e nas Prefeituras, o aceite vinha logo depois da recusa). Arquivo que
  guarda só o último mês (um mês antes, outro depois) é comparado sem o mês. Redução legítima passa só com
  `motivo="..."` escrito no código de quem grava (hoje, só a amostra de contracheques do Rio). Onde há um arquivo de
  controle ao lado, ele só é gravado depois que o dado foi aceito (o resultado vazio também passa pela comparação), para
  o mês ser lido de novo. Fora da
  regra: cache de downloads (`dados/cache/`), os intermediários do governo federal em `dados/brutos/` (refeitos do zero
  a cada rodada; a proteção fica em `dados/processados/` e no `dados.json`), os arquivos de controle e de situação e as
  fotos. Testes: `python3 -m coleta.testes_gravacao` (70 casos inventados, numa pasta temporária).
  **Por parte** (`gravar_json_por_parte`, desde 10/11/2026): em `camaras.json` e `prefeituras.json`, a cidade que perde
  cobertura fica com a parte anterior dela (os itens de `p` e a entrada em `meta.cidades`; no `camaras.json`, os
  índices de `meta.tipos` do detalhe são refeitos) e as outras cidades entram com o dado novo. A recusa vai para a
  situação com a chave `<arquivo>#cid=<código>`, e só a fonte daquela cidade fica marcada; quando a cidade volta ao
  normal, o aceite apaga a marca. Antes, a recusa de uma cidade segurava o arquivo inteiro (03/11/2026: Salvador com a
  folha pela metade segurou os meses novos do Recife; 20 a 27/10: a verba do Recife com erro 500 segurou o `camaras.json`).
  Perda fora das cidades recusa o arquivo, como antes. Testes dos dois casos em `coleta/testes_fontes.py`.
  **Por chave** (`gravar_json_por_chave`, desde 22/12/2026): o mesmo, num arquivo em que cada parte é uma chave de um
  dicionário (as cidades de `m` em `site/dados/bens-interior/<uf>.json`), com a recusa em `<arquivo>#m=<código>`. Quem
  grava pode aceitar a redução de uma parte com o motivo e a prova (`motivo_da_parte`); sem a prova, só aquela parte fica
  com a anterior. Essas partes ficam na situação, mas não contam como lugares segurados pela montagem na conferência (só
  `camaras.json`, `prefeituras.json` e `assembleias.json`, `conferir.ARQUIVOS_DOS_LUGARES`); a cidade segurada dos bens do
  interior aparece na situação na fonte do interior da UF (`tce/<uf>`, `situacao._PASTAS`). Os arquivos do interior
  (`site/dados/interior/` e `interior-cargo/`) continuam gravados inteiros: lá, cada cidade conta os campos dela, e não as
  pessoas, e as séries mês a mês seguem o `meta` do arquivo (uma cidade da gravação anterior não pode entrar com o `meta`
  novo sem ajuste).
- **Tribunal de Contas como reserva das capitais que ele cobre** (`RESERVAS_TCE` em `coleta/situacao.py`): Câmara e
  Prefeitura de Fortaleza (TCE-CE, valor de cada pessoa), Câmara de João Pessoa (TCE-PB, valor de cada pessoa), Câmara
  do Recife (TCE-PE) e Câmara e Prefeitura de Vitória (TCE-ES), as três últimas pelo total pago ao cargo. Quando a coleta da fonte própria falha, ou quando o tribunal tem 2 meses ou mais à
  frente dela, a chave `reservas` de `site/dados/situacao.json` marca a reserva como ativa, e a página da cidade usa o
  arquivo do tribunal, com o aviso pronto (`aviso`: no TCE-PE e no TCE-ES, que o valor é o total pago ao cargo, não o
  salário de cada pessoa).

- **Quem roda o quê** (`coleta/onde.py`): a lista `SO_BRASIL` e o histórico de cada fonte. Cada rodada anota, por
  fonte, a última tentativa, o último sucesso, as falhas seguidas e o erro, num arquivo só seu
  (`dados/processados/coletas_exterior.json` e `coletas_brasil.json`, para as duas não brigarem no Git). Uma fonte que
  falha de fora passa sozinha para a rodada do Brasil seguinte; depois de 2 falhas de fora, o GitHub deixa de tentar (e tenta
  de novo uma vez por mês). Fonte que falha sempre de fora e abre do Brasil entra em `SO_BRASIL` (desde 16/12/2026, as
  Câmaras de Cuiabá, que nunca abriu de fora, e do Recife, com tempo esgotado de fora desde 27/10/2026).
- **Situação das fontes** (`python3 coletar.py situacao`, no fim de cada rodada): `dados/processados/situacao.md`,
  com o último mês no site, a última coleta certa e onde, e o último erro de cada fonte. "falhando" = a última
  tentativa falhou; "atrasada" = 3 meses ou mais atrás do último mês fechado; "atrasada (fonte)" = o atraso é da própria
  fonte (Minas e São Paulo publicam a folha com meses de atraso, por exemplo). No GitHub, o relatório aparece no resumo
  de cada execução; na rodada do Brasil, as fontes com problema viram um aviso na Central de Notificações do macOS.
  Uma cidade ou um estado que não entrou no arquivo do site (a montagem falhou) também aparece como "falhando".
- **Resumo da rodada** (`dados/processados/rodada-resumo.json`, refeito junto com o relatório): o que quebrou desde a
  rodada anterior, o que voltou e o que continua com problema ("falhando" ou "atrasada"; o atraso da própria fonte não
  conta), mais o histórico das últimas 26 rodadas. A rodada é a semana que começa na terça: a do GitHub e a do Brasil
  são a mesma, e rodar de novo na mesma semana só atualiza a semana; a comparação é sempre com o fim da semana anterior.
  Aparece no começo do `situacao.md`, no aviso do Mac e, só com os ids e as datas, na chave `rodada` do
  `site/dados/situacao.json`. O histórico serve para o raio-X das fontes (`dados/processados/raio-x-fontes.md`: tipo
  de acesso, onde roda, problemas já vistos, tamanho, cobertura, risco e recomendação de cada fonte).
- **Frescor dos dados** (`site/dados/situacao.json`, refeito junto com o relatório): a versão pública, para o site. De
  cada fonte, o nome, o grupo, o link oficial, o último mês com dados no site, a data da última coleta certa e a
  situação em palavras neutras ("Em dia"; "Atraso da própria fonte", com o motivo de `ATRASOS_CONHECIDOS`; "A coleta
  falhou desde dd/mm/aaaa", pela primeira falha depois do último sucesso; "Lista oficial antiga", quando a coleta deu certo e
  só a lista oficial de quem está em exercício não abriu (no Piauí, com os mandatos do mesmo SAPL, quando falham junto
  com a lista ou depois dela; mandatos que vêm vazios são gravação recusada, e a coleta falha): "A lista oficial de quem
  está em exercício não abriu desde dd/mm/aaaa: o site usa a de dd/mm/aaaa.", fora das fontes que quebraram, e em
  `listas_antigas` do resumo da rodada). Sem o erro técnico nem onde a coleta rodou.
- **Conflitos**: os CSVs de cada rodada são de fontes diferentes; os arquivos do site saem dos CSVs. Se as duas rodadas
  mexerem no mesmo arquivo do site, a segunda fica com a versão da outra e refaz os arquivos (`python3 coletar.py
  montar`, que só monta, sem coletar).
- **Mapa do site** (`rotina/lastmod.sh`, desde 18/12/2026): depois de refazer os arquivos do site, as duas rodadas rodam o
  build (`node publicacao/gerar.mjs`) e põem `publicacao/lastmod.json` (a data em que o HTML de cada página mudou) no commit
  da rodada, porque o Cloudflare roda o build a cada push mas não grava nada de volta no Git. O build roda numa cópia à
  parte (o site do último commit, com o `site/dados` e o `site/fotos` da rodada, e o `lastmod.json` do último commit como
  ponto de partida; `publicar/` não muda) e leva uns 10 s. No GitHub, é um passo de até 5 minutos, com o Node 22 (o da
  imagem do runner e o do build do Cloudflare); no Mac, o Node do Homebrew. Se falhar, fica o `lastmod.json` anterior,
  com aviso, e a rodada segue. Conflito no `lastmod.json` com a outra rodada: fica o de lá, e ele é refeito depois do
  `montar`. Na rodada do Brasil, o `lastmod.json` mudado por um build feito à mão volta ao do último commit antes do
  `git pull`. Testes: `python3 -m coleta.testes_rodada`.
- **Commits feitos à mão**: se houver commits esperando o push, a rodada do Brasil faz o seu commit
  mas não envia nada (avisa). Se houver mudança sem commit nos arquivos de dados ou no código, ela não roda (avisa e
  tenta no dia seguinte).
- **Instalar a rodada do Brasil** (uma vez, num computador com macOS): `bash rotina/instalar-mac.sh` (cria o `.venv`, instala as dependências e o
  agendamento). Rodar na hora: `bash rotina/semana-brasil.sh --agora`. O registro de cada rodada fica em
  `~/Library/Logs/ContasDoPoder/`. O agendamento chama o `zsh`, que chama o `bash`: com a pasta do projeto num disco externo,
  o `/bin/bash` aberto direto pelo launchd não tem a permissão de "volumes removíveis" do macOS e sai com o código 126
  ("Operation not permitted" no `launchd.log`). Conferir com `launchctl list | grep contasdopoder` (último código 0).

## Publicação (Cloudflare Pages)

Projeto do Cloudflare Pages conectado a este repositório, com o comando de build `node publicacao/gerar.mjs`
e `publicar` como pasta de saída. Cada mudança no repositório publica o site automaticamente.

**Endereços.** Cada político, estado e cidade tem o seu endereço: `contasdopoder.com/guilherme-boulos`,
`/governador/sp`, `/cidade/sao-paulo-sp` (o período vai em `?periodo=2025` ou `?periodo=mandato`). O endereço de
cada político fica guardado em `site/dados/enderecos.json` e não muda depois de criado (quem tem dois cargos fica
com o nome, e cada cargo com `/nome/ministro`, `/nome/deputado`); se mudar, o antigo redireciona para o novo. Os links
antigos, com `#` (`/#dep-220639`), continuam funcionando: o site leva para o endereço novo.

`publicacao/gerar.mjs` (sem dependências) copia `site/` para `publicar/` e cria uma página HTML pronta para cada
endereço, com título, descrição e prévia de link próprios e um resumo em texto, para o Google e para as prévias do
WhatsApp, que não rodam JavaScript. Também gera o `sitemap.xml` e o `_redirects`. Depois de carregar, a página
funciona como antes: o `app.js` desenha tudo e troca de página sem recarregar.

**Versão no endereço do código.** No domínio contasdopoder.com, o cache do navegador e do Cloudflare para `.js`, `.css`,
ícones e imagens é de 4 horas (configuração da zona, que passa por cima do `_headers`; em `pages.dev` é zero). O HTML e os
JSON vêm sem cache. Por isso o `gerar.mjs` grava, em todas as páginas, `/app.js?v=…`, `/estilo.css?v=…`,
`/favicon.svg?v=…` e `/og.png?v=…`, com o começo do SHA-256 do arquivo publicado (`publicacao/versao.mjs`): o número muda
sozinho quando o arquivo muda, e o endereço sem `?v` continua respondendo. Ao conferir um push no ar, force a leitura nova
da página. Fontes têm nome fixo e cache de um ano; fotos, 30 dias.

**Limites do Cloudflare Pages.** No fim, o `gerar.mjs` confere os limites do Pages
([limites](https://developers.cloudflare.com/pages/platform/limits/)): até 20.000 arquivos por site no plano Free
(100.000 nos pagos, desde 23/01/2026), até 2.000 redirecionamentos no `_redirects` e até 25 MiB por arquivo. Ele mostra
a contagem (em 02/10/2026: 13.789 arquivos, sendo 5.569 em `cidade/`, 2.960 páginas de políticos, 2.650 arquivos por
pessoa e 2.506 fotos; 811 redirecionamentos; o maior arquivo, `dados/assembleias.json`, com 2,8 MB), avisa a partir de
90% de cada limite e, acima dele, faz o build falhar, com a contagem por pasta: o Cloudflare recusaria a publicação, e o
site no ar continua o anterior. Num plano pago, basta pôr `LIMITE_ARQUIVOS=100000` nas variáveis do projeto. Por isso,
o que tem milhares de pessoas (como os vereadores do interior) entra na página da cidade, sem página nem arquivo por
pessoa.

Para a primeira visita ser rápida no celular, o `gerar.mjs` também divide os dados: `publicar/dados/indice/` tem
`dados.json`, `camaras.json` e `assembleias.json` sem a série mês a mês (`t`) e sem o detalhe dos gastos (`dt`) de cada
pessoa, que vão para `publicar/dados/pessoa/<id>.json` (com o nome de cada tipo de gasto e de cada fornecedor) e só são
baixados ao abrir a página daquela pessoa; por isso a lista `meta.tipos` das câmaras e das Assembleias, com milhares de
fornecedores, também fica fora da versão leve (ao abrir o site, os dados vão de cerca de 1,3 MB para cerca de 420 KB
comprimidos, já com os deputados estaduais). Os arquivos inteiros continuam em `publicar/dados/`, para quem reutiliza os
dados. Governadores e vices vêm de `governadores.json` e viram pessoas (ver "Governadores"): a lista em
`publicar/dados/indice/governadores-pessoas.json` e o mês a mês de cada um, também, em `publicar/dados/pessoa/<id>.json`.
Cada página pronta já traz o topo do contracheque (nome, custo por mês e de onde ele vem) e pede ao navegador
para baixar os dados junto com o `app.js` (`<link rel="preload">`). Sem o `gerar.mjs`, o `app.js` lê os arquivos
inteiros de `site/dados/`.

Para a página não pular enquanto carrega: o texto pronto fica na tela até o `app.js` ter a versão completa (aí uma
troca pela outra); os números do topo da página inicial já vêm no HTML; enquanto a fonte Barlow não chega, o site usa
uma fonte do sistema ajustada às medidas dela (`Barlow Reserva` no `estilo.css`); e cada gráfico é desenhado antes da
primeira pintura (`aoRedimensionar` no `app.js`). A lista das 5.569 cidades (`municipios.json`) só é baixada nas páginas que
mostram câmaras municipais (a inicial e a de cada cidade) ou quando a pessoa toca no campo de busca.

**Página de cidade (desempenho).** O gráfico de pontos (`graficoPontos`, onde cada colega é um ponto) desenha todos os pontos
num único `<path>` (um círculo por subcaminho, no mesmo sentido: onde se sobrepõem, a mancha fica de uma cor só), e não um
`<circle>` por pessoa: nas 2.376 cidades de 10 a 50 mil habitantes eram milhares de elementos. O texto alternativo
(`aria-label`), a dica ao passar o ponteiro e o clique continuam iguais. O parágrafo em destaque ("Por habitante, a Câmara
custa mais/menos que X% das outras cidades...") já vem no HTML (`destaqueCidade`, no `gerar.mjs`, com o mesmo texto do
`secCidade`): é o maior bloco de texto da página, e, se só chegasse com o `app.js` (que espera ~600 KB de dados), o LCP
passaria da primeira pintura para o fim do carregamento. O teste do site confere que o texto pronto e o do `app.js` são
iguais. Medida no celular simulado (1,6 Mbps, 150 ms, CPU 4x): cidade pequena, LCP de 4,8 s para 0,8 s, nós do DOM de 3.158 para
800 e TBT de 29 para 19 ms; cidade média, LCP de 4,8 s para 0,84 s (a capital já era 0,84 s).

## Ver o site no seu computador

```bash
python3 coletar.py site       # gera site/dados/ a partir da base
node publicacao/gerar.mjs     # monta publicar/, como o Cloudflare Pages
node publicacao/servir.mjs    # depois abra http://localhost:8000
```

O servidor local (`servir.mjs`) imita o Cloudflare Pages: endereços sem `.html`, redirecionamentos e compressão gzip do texto
(os dados em JSON ficam ~5 vezes menores, como no site de verdade).

O site é estático (HTML, CSS e JavaScript, sem instalar nada): `site/index.html`, `site/estilo.css`,
`site/app.js`, os dados em `site/dados/dados.json` e as fotos em `site/fotos/`. Dá para hospedar de graça em qualquer serviço de
site estático. Para os links de compartilhamento apontarem para o endereço certo, preencha
`<meta name="endereco-do-site">` no `index.html` quando o site tiver domínio.

### Testes do site (`publicacao/testes/`)

```bash
node publicacao/gerar.mjs                       # os testes leem publicar/
node publicacao/testes/rodar.mjs                # sobe o servidor local numa porta própria e roda tudo
node publicacao/testes/sitemap.mjs              # a regra do <lastmod> do mapa do site (sem navegador)
node publicacao/testes/comparacao.mjs           # onde a frase "Ganha mais que X%" não pode sair (depois do gerar.mjs, sem navegador)
node publicacao/testes/posse.mjs                # a posse de 06/01/2027: a véspera e o dia (14 builds numa pasta de fora, 9 sem o `.venv`; 1 min 28 s no Mac do projeto)
```

Teste que trava vira falha com o nome da página: 120 s por página (`LIMITE_PAGINA_S`), 3 h para a rodada (`LIMITE_TOTAL_S`) e, com
3 páginas paradas em sequência, a rodada para. O Chrome sem janela para de desenhar com a tela apagada: `caffeinate -d -i`.

Posse dos governadores (06/01/2027, EC 111/2021): `governadores.json` traz em cada estado o bloco `el` (governador, vice, valores e "quem governou" como ficam no dia da posse). O `aplicarPosse` do `gerar.mjs` (data do build, dia em Brasília; `GERAR_HOJE` só para teste) e o do `app.js` (data do navegador) trocam `gov`, `vice`, `v`, `vv`, `vs` e `oc` pelos de `el` a partir de `el.de`; até lá, o estado mostra o governador de hoje e uma linha sobre o eleito, e o eleito não ganha página. Sem `el` (rodada depois da posse), nada muda. Quem saiu fica em "quem governou" e a página dele diz o período no título; o reeleito aparece numa linha só. A página de quem toma posse mostra o salário da lei, marcado "não é o que foi pago", até a folha dele sair: o mês a mês conta os dias no cargo, e o "por mês" é o subsídio inteiro (desde jan/2027, o mês partido entra no divisor só com a parte no cargo). Também na troca: o salário mínimo das contas do governador é o do ano de hoje em Brasília; o período inteiro do governo federal se chama "Desde fev/2023" (passa a somar dois mandatos); e de 05/01/2027 até o Portal publicar janeiro (`ultimo_mes_executivo` < 202701), a inicial, o guia e /ministros avisam que quem tomou posse ainda não aparece, e o título de /ministros sai sem o número. Um build com o push do dia 06/01 deixa o HTML certo para o Google; o `publicacao/lastmod.json` refeito vai no mesmo commit.

Mapa do site: o `<lastmod>` de cada endereço vem de `publicacao/lastmod.json`, que o `gerar.mjs` atualiza (resumo do HTML de cada página e a data em que mudou). Página sem mudança mantém a data; página que mudou ganha a data dos dados (a mais nova entre os `gerado_em` dos arquivos), nunca a do build (no build que troca os governadores pelos eleitos, o que mudou leva pelo menos 06/01/2027, o dia da posse, também sem coleta nova; o teste é o `sitemap.mjs`); página que entra no arquivo pela primeira vez fica sem `lastmod`. O arquivo precisa ir no commit da rodada de dados, senão a data anda a cada build. Uma exceção: a partir de 06/01/2027, as 27 páginas de governador e `/governadores` levam pelo menos a data da posse (no `<lastmod>` e no `dateModified`), posta pelo `gerar.mjs` mesmo sem o arquivo mudado.

Antes de publicar uma mudança de texto em muitas páginas (até a posse): rode o build e ponha o `publicacao/lastmod.json`
refeito no próprio commit do lote, junto com as datas. Sem isso, o build da posse daria 06/01/2027 a todas elas. A conferência
é `node publicacao/testes/lastmod-lote.mjs`, sobre o commit final: a data da posse só nas páginas que mudam com ela (algumas
dezenas, não milhares).

Linha da posse: de 06/01 a 31/01/2027, a página de cada estado em que assumiu o eleito (o governador no cargo marcado "Eleito em 2026" ou "Reeleito em 2026") e `/governadores` (com os 27 trocados) dizem no alto "Atualizado em 06/01/2027: posse do mandato 2027–2030." Se a posse de um estado atrasar, a página dele, o `dateModified` e o mapa do site levam o dia do próprio estado (`e.gov.de`), e `/governadores`, com os 27 trocados, o do último eleito a tomar posse. O build a tira a partir de 01/02 (a primeira rodada depois disso é a de 02/02), e o `app.js` a remove pelo dia do navegador já em 01/02.

Descrições para a busca (`gerar.mjs`):

- **Governador**: o valor do cargo, desde quando (sem o "desde" quando a linha nova só repete o valor anterior, também na tabela da página, e quando o valor vem de notícia), o nome do cargo e o que a página tem (o mês a mês, onde o Estado publica a folha; o vice e os secretários, onde há o valor). Quem não recebe o subsídio do cargo tem a frase própria.
- **Cidade sem a folha da Câmara**: o teto do salário do vereador pela Constituição e o custo da Câmara por mês, com o número de vereadores. Passando de 155 caracteres, sai o número de vereadores (e, sem o gasto, a palavra "Nacional"). Sem o gasto nas contas, a frase diz isso.
- Em nenhuma cidade a descrição leva o custo que a própria página chama de "parece errado".

Abre 91 tipos de página (a inicial; deputado federal, senador, ministro, ministro que também é deputado, vereador,
prefeitura, deputado estadual, governador (com e sem viagens) e pessoa do Judiciário; cidade de capital, do interior e pequena; estado; os
tribunais; `/judiciario`, `/indice`, `/dados-abertos`, `/correcoes`, `/atualizacao`, `/sobre`; e um endereço que não existe) no
Chrome, no celular (390 px, tema claro) e no computador (1280 px, tema escuro), e confere: **funcional** (sem erro no
console, sem exceção, sem arquivo que falta, título, um só `h1`, o "Carregando…" fora, sem rolagem horizontal, sem cookies
próprios (a página `/sobre` diz que o site não usa) e o que
cada página precisa mostrar), **CLS** (até 0,1), **axe-core** (nenhuma violação de acessibilidade, contraste incluído) e o
**Google Analytics só em produção** (ver "Compartilhamento e medição").
O LCP e o tempo de cada página saem no relatório, sem valer como falha. Os pedidos a sites de fora (as fontes do
Google) são bloqueados: o teste não precisa de internet e, fora da produção, o site nem pede o Google Analytics. Termina com código 1 se algo
falhar. Leva uns 5 minutos (as páginas de pessoa esperam o desenho da imagem de compartilhamento, que sem as fontes do
Google demora ~6 s).

- `--rapido`: o modo para o meio do trabalho, uma página de cada tipo em 2 perfis (uns 3 min). `--mudou`: o rápido mais as páginas dos
  assuntos que o seu `git diff` toca (a tabela `GRUPOS`, no `rodar.mjs`: o diff do código do site, sem contar o próprio teste, casa com
  um assunto e entram as páginas dele; assunto novo no site = uma linha na tabela). **A suíte completa (`--completo`, sem `--rapido`)
  continua sendo a que vale antes do commit.** A suíte completa leva ~50 min (mais de 90 tipos de página em 4 perfis).
- `node publicacao/testes/regras.mjs`: as regras de cálculo com casos inventados e a concordância entre o HTML pronto do `gerar.mjs` e a página
  do `app.js`. Parte 1 (só Node, precisa do build): em todas as páginas de deputado, senador e "tudo junto" (771), o valor do topo do HTML pronto
  é o da regra do pagamento único, feita à parte com os números de `dados.json`, e a tabela `UNICOS` é a mesma nos dois códigos. Parte 2
  (Chrome): um build à parte (`GERAR_SAIDA` e `GERAR_DADOS` do `gerar.mjs`, `PUBLICAR_DIR` do `servir.mjs`; não toca em `publicar/`) com
  deputados e um senador inventados (2 e 3 meses, pagamento único com e sem o mês na fonte, devolução com valor negativo, ano inteiro) e um
  "tudo junto" de verdade; em cada um, o HTML pronto, o topo da página, o fim da lista, o ranking (ou "não entra", com menos de 3 meses) e o
  Comparar dizem o mesmo número, que é o da conta, e a nota diz "paga de uma vez no período" quando a fonte não traz o mês. Rode depois de
  mexer na regra, no `resumo()` do `app.js` ou na prévia do `gerar.mjs`.
- `--completo`: os 4 perfis (celular e computador, claro e escuro) em vez de 2.
- `--perfis=celular-escuro,computador-claro`: só os perfis nomeados (assim o `--completo` pode ser feito em duas rodadas).
- `--paginas=atualizacao,indice`: só essas (os nomes estão em `PAGINAS`, no `rodar.mjs`).
- `--url=http://localhost:8000`: usa um servidor que já está rodando (`node publicacao/servir.mjs`).
- `--capturas=/tmp/capturas`: guarda uma imagem de cada página e perfil.
- `--analytics` / `--sem-analytics`: a conferência do Google Analytics roda no fim (só no servidor local); com `--paginas`
  ela só roda se pedida.

**Não rode o build e os testes ao mesmo tempo:** o `gerar.mjs` apaga e refaz `publicar/`, de onde o servidor local lê. Se
isso acontecer, os testes percebem (o servidor devolve 503 enquanto `publicar/` está vazia), param com um aviso e não
seguem falhando página por página; é só esperar o build e rodar de novo.

**Sem instalar nada no projeto.** Não há `package.json` na raiz nem em outra pasta: o Cloudflare Pages só roda
`node publicacao/gerar.mjs`, que não muda, e nada de `publicacao/testes/` entra em `publicar/`. Os testes usam só o Node
(22 ou mais novo) e o Chrome que já estiver no computador (ou o executável indicado na variável `CHROME`), pelo
protocolo DevTools (`cdp.mjs`). A única peça de fora é o **axe-core** (versão 4.10.2): sem ele, o teste roda o resto e
avisa que o axe não rodou. Para ter o axe, rode uma vez `node publicacao/testes/rodar.mjs --baixar-axe`: ele baixa o
arquivo `axe.min.js` (~0,5 MB, do cdnjs) para `~/.cache/contas-do-poder/` e só o grava se o SHA-256 bater com o do
`rodar.mjs` (`AXE_SHA256`, do arquivo 4.10.2 baixado em 02/10/2026); o arquivo fica fora do repositório. Quem já tem o
axe aponta `AXE_JS` para o `axe.min.js`. Para trocar de versão, mude `AXE_VERSAO` e `AXE_SHA256` (o teste mostra o
SHA-256 da baixa nova).

Lighthouse (desempenho no celular), à parte, com o servidor local rodando:
`npx lighthouse http://localhost:8000/judiciario --form-factor=mobile --only-categories=performance --view`
(o `npx` baixa o Lighthouse na hora; a nota varia de uma rodada para outra e, no servidor local, não mede a internet).

## Pastas

| Pasta | O que tem |
|---|---|
| `site/` | O site. `site/fotos/` tem as fotos oficiais reduzidas (240×320, WebP, ~8 KB cada) |
| `publicacao/` | `gerar.mjs` (monta `publicar/`), `servir.mjs` (servidor local) e `testes/` (testes do site) |
| `coleta/` | Código dos robôs (`camara.py`, `senado.py`, `executivo.py`, `fotos.py`, `fotos_tse.py`, `municipios.py`, `governadores.py`, `vereadores/`, `prefeituras/`), da base unificada (`padronizar.py`) e da conferência (`conferir.py`) |
| `dados/governadores/` | O salário de cada governador e vice, com a fonte de cada valor (mantido à mão), e em `folha/` o mês a mês pela folha de cada estado |
| `dados/municipios/` | Cidades, custo das câmaras, vereadores eleitos e, por capital, as linhas das folhas da Câmara e da Prefeitura |
| `dados/portal_transparencia/` | Linhas do presidente, do vice e dos ministros tiradas dos arquivos do Portal (vai para o Git, para o robô só baixar os meses novos) |
| `dados/cache/` | Arquivos baixados. Pode apagar a qualquer momento (não vai para o Git) |
| `dados/brutos/` | Dados de cada fonte, já limpos |
| `dados/processados/` | Base usada pelo site |
| `dados/referencia/` | Tabelas fixas (limites da cota por estado; nome conhecido e sexo dos ministros em `executivo.csv`) |

## A base (`dados/processados/`)

- `politicos.json` — um registro por político: nome, cargo, partido, estado, foto, se está em exercício, link oficial.
- `lancamentos.csv.gz` — (compactado) uma linha por **político · ano · mês · grupo · categoria · descrição · valor · fonte · rateado**.
  A coluna `fonte` é um código; o endereço completo está em `metadados.json` → `fontes_por_lancamento`.
  `rateado=True` marca os valores que a fonte só informa por ano e que dividimos pelos meses (veja abaixo).
- `equipe.csv` — quantas pessoas trabalharam no gabinete em cada mês.
- `resumo.json` — totais prontos: por ano, na legislatura e média mensal, separados em "ganha" e "custa".
- `metadados.json` — data da coleta, categorias, salário mínimo de cada ano, fontes e **pendências conhecidas**. O salário
  mínimo vem de `padronizar.SALARIO_MINIMO`, com o link do ato oficial de cada ano em `SALARIO_MINIMO_FONTES`; ano sem o
  decreto publicado fica de fora (a conta em salários mínimos desse ano sai vazia, e o site mostra só o valor em reais).
- `conferencia.md` — resultado da última conferência com os sites oficiais.

### Como o dinheiro é dividido

- **Vai para o bolso** (grupo `ganha`): salário, 13º, auxílios e ajuda de custo.
- **Gastos do mandato** (grupo `custa`): o que o parlamentar gasta com dinheiro público no próprio mandato:
  cota parlamentar (passagens, combustível, alimentação, escritório, divulgação...), diárias e outros gastos.
- **Custo dele** = vai para o bolso + gastos do mandato.
- **Equipe do gabinete** (grupo `equipe`): salários das pessoas que trabalham no gabinete. É dinheiro que vai
  para outras pessoas, por isso fica separado, com o número de pessoas (`equipe.csv`) e a média por pessoa.
  Na Câmara contamos os secretários parlamentares de cada mês; no Senado, os comissionados encontrados na
  folha de pagamento (estimativa).

### Tudo por mês

Para dar para comparar, o site mostra tudo **por mês**:

- Cada média usa os seus próprios meses (com salário, com despesas, com equipe), para uma licença não distorcer a conta.
- Alguns valores só são informados **por ano**: o auxílio-moradia da Câmara e as passagens, correios e outros
  gastos do Senado. Dividimos o total do ano igualmente pelos meses em que o parlamentar recebeu salário
  naquele ano. O total do ano continua exato; o valor de cada mês é uma aproximação (marcado com ≈ no site).
- A cota por tipo (passagens, aluguel de carros, combustível...) aparece como média por mês: o total de cada
  tipo no período dividido pelos mesmos meses da cota no contracheque, com a parte (%) de cada tipo.
  Exemplo: cota de R$ 38.920 por mês, dos quais R$ 12.798 (33%) com aluguel de carros.
- **Mês em curso (Câmara e Senado, desde 12/2026):** a Câmara e o Senado ainda lançam valores dos meses recentes (a cota
  tem 90 dias para a nota chegar, pelo Ato da Mesa 43/2009 na Câmara; no Senado, o balanço mensal da cota sai em até 90 dias
  depois do fim do mês, pelo art. 3º do Ato da Comissão Diretora 3/2003; a folha da equipe e o 13º saem depois). O último
  mês fechado de cada parte (`site.meses_fechados`, em `meta.media_ate`: `g` salário, `c` gastos do mandato, `e` equipe) é
  o último mês completo pela contagem de pessoas e pelo total (a regra de `comum.ultimo_mes_completo`); na cota, com
  `site.COTA_FECHA = "prazo"`, também só até o último mês com os 90 dias passados, contados do dia em que a cota foi lida
  (`site.dia_da_leitura`: o da base anterior, se a parte ficou dela), não do dia da montagem (com `"total"`, só pela contagem
  e pelo total); no Senado, os gastos do mandato fecham no menor entre a cota e os outros gastos. Os meses depois dele ficam no
  total, fora da média por mês, e o balanço usa o mesmo corte só na média (`balanco.calcular(..., fechados=)`; os totais, os
  dias no cargo e a equipe estimada do Senado vão até o último mês publicado, e a ajuda de custo sai da média só a paga num
  mês da média). No `dados.json`, os campos de antes não mudam de valor (`mg`, `mc`, `me`, `pm`, `mp` e `ep` continuam com
  os meses em curso, para a página aberta com o código anterior mostrar os mesmos números): a parte em curso vai à parte,
  só quando há, em `mgf`, `mcf`, `mef` (quantos meses), `gfv`, `cfv`, `efv` e `catsfv` (o valor) e `pmf`, `mpf`, `epf`, e o
  site desconta (`(g - gfv) / (mg - mgf)`). Os nomes não são `gf`, `cf` e `catsf` porque, nas Câmaras e Assembleias, esses
  meses já ficam fora de `mg` e `mc`, e o código anterior os desconta. O mês como ministro, na página dos dois cargos, nunca
  fica em curso (a página de ministro o conta). Até 12/2026, o mês em curso contava como um mês inteiro (em 23/12, a cota de
  nov/2026 tinha 478 dos ~510 deputados, e a folha de dez/2026 do Senado, só o 13º). A cota da Câmara ainda cresce depois
  de 2 meses: entre as leituras de 24/11 e 12/12/2026, a de agosto subiu 12% (de 84 para 102 dias depois do fim do mês), a de
  setembro, 16%, e a de outubro, 31%.
- O 13º salário (e, no Judiciário, as férias) é pago de uma vez ou em parcelas, mas na lista "item por item, por mês" todo
  valor é a média por mês do período: o total do período dividido pelos meses do período com pagamento (`mg`; no
  Congresso, sem os meses em curso, `catsfv` e `mg - mgf`; num ano
  inteiro, o 13º do ano ÷ 12; no ano em curso ou num mandato que começou no meio do ano, ÷ os meses que há). Por isso a
  linha se chama "13º salário (média por mês)" e traz embaixo a conta ("R$ 46.366 de 13º pagos em 2025, divididos pelos 12
  meses com pagamento do período") e quando o órgão paga (Câmara: junho e dezembro; Senado e governo federal: o que os
  dados mostram, junho e fim do ano; os outros: "nos meses que o órgão define"). O texto está em `explicaMedia`, no `app.js`;
  o teste do site confere a linha num deputado que recebeu 13º.
- **Pagamento único (ajuda de custo de deputado e senador):** a ajuda de custo é paga de uma vez (na posse, por exemplo; nos
  dados, 1 a 3 salários por ano), e não todo mês. Dividida pelos meses do período, pesaria muito mais em quem teve poucos meses
  (Tiago Dimas, 5 meses em 2025: R$ 46.366 ÷ 5 = R$ 9.273 por mês, contra ÷ 12 de quem teve o ano inteiro) e faria quem entrou no
  meio do ano parecer mais caro: antes, o 1º do ranking de 2025 era um deputado com 5 meses e a ajuda da posse. Por isso a
  categoria `ajuda_de_custo` de `d` e `s` (`UNICOS` e `unicosDe`, no `app.js`; o `gerar.mjs` repete a conta na prévia de cada
  página) **sai do "por mês"** (`resumo`: `gm`, `tm`) e, daí, da mediana, da posição, do selo ▲/▼, do ranking, do "Comparar" e
  do "salários mínimos por mês". Ela aparece à parte: uma linha no topo do contracheque ("Fora desta média: ajuda de custo de
  R$ 46.366, paga de uma vez em set/2025. Contando com ela, seriam R$ 104.990 por mês.") e um bloco "Pago de uma vez, fora
  da média por mês" depois do custo por mês, com o total do período e a conta ("dividido pelos 5 meses, somaria R$ 9.273 por
  mês"). O mês vem do campo `aj` de cada pessoa em `dados.json` (o mês de cada pagamento, como a folha registra: `{"2023": [[202302,
  39293]], "leg": [...]}`; `mesesDoUnico`, no `app.js`): "paga de uma vez em fev/2023"; vários pagamentos, "paga em fev/2023 e jul/2023" (ou
  "paga em N pagamentos", acima de 3); **sem `aj` na pessoa ou no período, o mês é omitido ("paga de uma vez no período"), nunca estimado** (o
  site estimava pelo mês a mês e errava: Lafayette de Andrada, fev/2023, aparecia como dezembro). O mês a mês e o "Custo total no período" continuam como a fonte
  mostra (somam a ajuda). Quem foi ministro e parlamentar ("tudo junto"): só a parte do mandato sai; a ajuda de custo de
  ministro (valores pequenos e mensais, ou uma posse) a fonte não separa e fica como está (em 2025, 1 ministro com 3 meses ou
  mais passa de 0,7 salário). Deputados estaduais e vereadores: sem categoria de pagamento único nos dados (em 2025, só 3 casos
  em cada grupo com `auxilios` ou `outros_rendimentos` acima de 0,7 salário e menos de 12 meses, que podem ser férias ou
  indenização): ficam como estão. Se o `dados` separar uma categoria como "paga de uma vez" em outro grupo, é só pôr a chave em
  `UNICOS` (nos dois arquivos).

## Governo federal (presidente, vice e ministros)

Robô `coleta/executivo.py`, com os arquivos de download do Portal da Transparência (CGU):

- **Quem**: cadastro mensal de servidores (cargos "Presidente da República", "Vice-Presidente da República" e
  "Ministro de Estado"). Só entra quem foi nomeado a partir de 01/01/2023.
- **Vai para o bolso**: remuneração mensal (salário já com o abate-teto, 13º, férias, outras remunerações
  eventuais e verbas indenizatórias) e **jetons** (conselhos de estatais e do Sistema S). O 13º aparece no
  Portal como adiantamento e, no fim do ano, inteiro; contamos uma vez só.
- **Gastos do cargo**: viagens a serviço (diárias + passagens + outros gastos − devoluções), no mês em que a
  viagem começou. As viagens são casadas pelo nome e pelo CPF mascarado que o próprio Portal publica (para não
  confundir homônimos); é o único CPF mascarado guardado no projeto, e só de agentes públicos. Algumas viagens vêm sem
  CPF e com o nome um pouco diferente do cadastro (Simone Tebet, Margareth Menezes e José Guimarães, de 2023 a 2026):
  essas casam por uma lista conferida à mão (`VIAGENS_SEM_CPF` em `coleta/executivo.py`: o nome exato da viagem e o
  órgão), num mês no cargo. Outra viagem sem CPF com o nome parecido com o de alguém do governo, no mês no cargo e no
  órgão dele, não entra: vira aviso na situação, para ser conferida e, se for o caso, ir para a lista. Ano no cargo sem nenhuma viagem no arquivo do Portal: o site diz que o Portal não traz viagens em nome da pessoa
  naquele ano, em vez de R$ 0 (com 6 meses ou mais no cargo, vai também um aviso na situação). Voos da FAB e do avião presidencial não têm custo publicado.
- **Ministro que é deputado ou senador licenciado** (ligação pelo nome civil): nos meses no cargo, entra o
  salário pago pela Câmara ou pelo Senado. As duas páginas têm link uma para a outra.
- **Depois de sair**: quem deixa o cargo pode receber por até 6 meses ("quarentena") e continua no cadastro.
  Esses meses não contam como meses no cargo; o valor fica registrado à parte (`quarentena` em `politicos.json`).
- **Período**: de fev/2023 até o último mês publicado. O mandato do Presidente acaba em 05/01/2027 e o seguinte começa no
  mesmo dia: a coleta não para com a legislatura, e quem é reeleito ou reconduzido continua na mesma página, sem buraco.
- **Quem saiu e o Portal ainda não mostra**: a troca de ministros só aparece no Portal ~2 meses depois. Até lá, quem saiu por
  ato publicado no Diário Oficial da União vai, à mão, em `dados/referencia/executivo_saidas.json`:
  `{"nome": como no Portal, "saida": "AAAA-MM-DD", "fonte": link do ato no DOU}`. Desde esse dia (em Brasília), a pessoa deixa
  de aparecer no cargo, e os meses seguintes no cadastro contam como quarentena, também quando a pasta acaba e ninguém entra
  no lugar. Uma nomeação do mesmo dia ou de depois vale (quem troca de pasta continua no cargo). Quem entra só aparece quando o
  Portal publicar o mês. Pasta nova sem nome em `PASTAS` (`coleta/padronizar.py`) sai como "Ministro de Estado", com aviso no log.
- **Educação com o Portal**: no máximo um download a cada 30 s. Se o Portal pedir verificação humana, o robô
  para de baixar (não tenta contornar) e usa o que já tem; continua na semana seguinte.
- **O que é lido de novo**: os 4 meses mais recentes do cadastro e da remuneração, a cada 30 dias (no máximo 2 por coleta;
  ~90 MB cada); as viagens (~150 MB por ano) do ano corrente e do anterior até março, a cada 6 dias, e do ano anterior
  depois de março, e do ano antes dele até junho, a cada 30 dias (de 29/09 a 19/12/2026, as de 2025 ganharam 4 viagens e
  R$ 18.260,32); ano fechado antes disso não é lido de novo (as de 2024 não mudaram no mesmo período). Erro 403 ou 404, ou
  sem resposta, numa releitura deixa o que estava (o caso sem resposta vai como aviso para a situação).
- O Portal publica os salários com uns 2 meses de atraso. O arquivo de dezembro de 2024 veio sem os salários.

### Quem tem dois cargos

Ministro que é deputado ou senador tem três páginas, com uma escolha no topo: **Tudo junto**, o cargo no
governo e o cargo no Congresso. O "tudo junto" (`jun-...` em `dados.json`) soma os dois sem contar nada duas
vezes: entra tudo do Congresso (salário, cota, equipe) e, do governo, só o que vem do Portal (jetons,
viagens, outros pagamentos), porque o salário dos meses como ministro já foi pago pelo Congresso. A faixa
embaixo do gráfico mês a mês mostra o cargo de cada mês. Nos rankings, cada cargo aparece no seu grupo.
Cada cargo separado só tem o que a pessoa recebeu naquele cargo: o salário que o Congresso pagou nos meses como
ministro fica só na página de ministro (sai da página de deputado/senador, em `coleta/site.py`). Assim
ministro + parlamentar = tudo junto. Cada opção mostra o custo dele por mês, e o quadro "Como a conta fecha" põe
as três visões lado a lado em totais do período, com os meses de cada cargo.

## Balanço do mandato 2023–2026 (`site/dados/balanco.json` e `balanco.csv`)

`coleta/balanco.py`, no fim da etapa `site` (refeito em toda rodada): para cada deputado federal e senador que exerceu
mandato desde 1º/2/2023, até o último mês com dado, quanto **recebeu** (grupo "ganha"), a **cota** parlamentar (com a %
do limite na Câmara), os **outros gastos do mandato** (diárias; no Senado, passagens fora da CEAPS, correios e
impulsionamento), a **equipe** e o total, cada um com a média por mês; e a soma e a mediana por estado e por casa (sem nada
por partido). Os lançamentos são os mesmos dos perfis, depois dos ajustes de `coleta/site.py`: o total de cada pessoa é o
do perfil em "Mandato todo", menos a equipe estimada do Senado, que conta pelos dias no cargo (o perfil fica em `e.eb`).
O CSV (uma linha por pessoa, CC BY 4.0) traz as mesmas colunas, com avisos e o endereço da página. Os totais (`*_total`,
`recebeu_ajuda_de_custo`, `total`) vão até o último mês publicado, com os meses ainda em lançamento; a média, os meses de
cada parte e a verba de gabinete disponível (`*_media_mensal`, `*_meses`, `equipe_gabinete_valor_disponivel_no_periodo`,
`equipe_gabinete_pct_do_disponivel`), só até o último mês fechado de cada parte (`meta.faixas_media`); o limite da cota e a
% (`cota_limite_no_periodo`, `cota_pct_do_limite`), só os anos fechados (até `meta.limite_ate`; a %, só com 3 meses no cargo
nesse período, e o limite vazio sem nenhum mês no cargo nele). Por isso `cota_total` ÷ `cota_limite_no_periodo` não dá
`cota_pct_do_limite`.

- **Meses no cargo** pelos dias em exercício: Câmara, o histórico de cada deputado na API de dados abertos
  (`/deputados/{id}/historico`, guardado em `dados/referencia/camara_historico.json`; o robô relê quem falta, quem
  mudou de situação e, até 150 por rodada, quem está no cargo e foi lido há mais de 28 dias). No mesmo dia vale a ordem
  da API; conta da posse ("Exercício"), e "CONVOCADO" só quando não vem posse depois (e, sem posse, só se passar de 2 dias
  ou houver pagamento ou cota no período). Senado: os exercícios de cada senador.
- **Média por mês**: a soma da parte até o último mês fechado (o mesmo corte das páginas, `meta.media_ate` do
  `dados.json`; ver "Mês em curso") ÷ os meses no cargo até esse mês, dentro dos meses que a fonte publicou (`meta.faixas`
  são os meses publicados, até onde vai o total; `meta.faixas_media`, os da média; mês da faixa que ninguém tem fica de
  fora, `meta.lacunas`: dez/2024 da verba de gabinete da Câmara). A % do valor da verba de gabinete usa os mesmos meses da
  média; a % do limite da cota, só os anos fechados (abaixo). Recebeu: mês sem
  nenhum pagamento não entra (`r.sp`); com pagamento, pesa a fração no cargo ou, se maior, o salário ÷ o subsídio
  (licenciado que ficou com o salário do mandato); a ajuda de custo fica fora da média. Cota: a fração no cargo (num mês
  sem exercício, a nota fica no gasto e o mês só conta se for de licença na Câmara). Equipe da Câmara: a fração no cargo
  ou, se maior, o gasto ÷ o valor disponível do mês. Outros gastos: a fração no cargo (na Câmara, o mês inteiro se houver
  diária sem dia no cargo). Equipe do Senado: a estimativa de cada mês × a fração no cargo. Com menos de 1 mês no divisor, não há média; nas comparações, só quem tem 3 meses ou mais em
  cada parte do total (`t.ok`; Senado: sem a equipe estimada, `t.ts`/`t.ms`).
- **Limite da cota da Câmara**: `dados/referencia/limites_cota_camara_historico.csv` (Ato da Mesa nº 270/2023 até
  19/2/2026; Ato da Mesa nº 244/2026 depois), dia a dia nos dias em exercício (Ato da Mesa nº 43/2009, art. 11). A % conta
  só os anos fechados, até o último dezembro fechado da cota: no gasto, tudo o que foi lançado neles, com os estornos,
  também em meses fora do cargo (antes da posse, na licença ou depois da saída), como no total; no limite, só os dias no
  cargo. Quem tem menos de 3 meses no cargo nesse período (`meta.meses_minimos_mediana`, contados como na média da cota)
  fica sem % própria, mas o gasto e o limite dele entram na % da Câmara e do estado; sem nenhum mês no cargo nele, o
  limite fica vazio no CSV. O último mês da conta sai de `balanco.limite_da_cota`, sobre os meses da média
  (`balanco.meses_da_media`), no `meta.limite_ate` do `balanco.json` e no do `dados.json` (`site.limite_da_cota`, com os
  mesmos lançamentos e meses fechados), com ou sem o corte dos fechados. O ano entra quando o dezembro dele fechar, com os
  90 dias das notas: cortar no meio do ano muda a % (dos 387 deputados no cargo o mandato todo, passavam de 100% do limite
  acumulado em agosto e terminaram o ano em 100% ou menos 24 de 95 em 2023, 50 de 118 em 2024 e 57 de 175 em 2025). A %
  é sobre o limite-base do estado; a regra paga, além dele, até quatro trechos aéreos por mês (art. 2º, § 3º), um
  adicional para alguns cargos (art. 1º, § 1º) e as missões do Parlasul (art. 1º, § 3º), e por isso a % pode passar de
  100%. Até 12/2026, a % ia até o último mês publicado, e o arquivo
  dizia quantos deputados passavam de 100% (`acima_100`; agora só o texto "alguns", nunca número, para a página aberta
  com o código anterior não contar sozinha: `balanco.ACIMA_100_COMPAT`, sai no próximo push do Congresso). Do Senado não há tabela aberta por estado: sem %. **Valor da
  verba de gabinete da Câmara** (`e.p`): `dados/referencia/teto_verba_gabinete_camara.csv`, estimado pela página de
  cada deputado.
- **Outros gastos do Senado** de quem não está em exercício: a API responde 404; `coleta/senado.py` lê o mesmo quadro da
  página de transparência do senador e guarda tudo em `dados/senado/outros_gastos.csv` (desde 10/11/2026; antes, quem
  não estava em exercício no dia da coleta ficava sem esses gastos, correção registrada).
- Conferência de 09 e 10/11/2026 (somas, cinco pessoas à mão, maiores e menores, revisões):
  `dados/processados/balanco-conferencia.md`.
- Pagamentos da Câmara a suplentes fora do mandato (a página de remuneração mostra como salário o que é pago nesses
  meses, sem dizer a que se refere): `site._sem_pagamento_fora_do_mandato` tira os meses sem dia em exercício nem de
  licença e sem cota nem equipe positiva (estorno não conta); no mês seguinte à saída ficam os pagamentos do contracheque
  detalhado, e o salário sai quando é igual (±R$ 1) ao de um mês que já sai. Até 09/11/2026 só saía o menor que 40% do
  subsídio (correção registrada).

## Bens declarados na candidatura (TSE)

Robô `coleta/bens.py` (`python3 coletar.py bens`, na rodada do GitHub): os bens que quem está no cargo declarou à
Justiça Eleitoral ao se candidatar, pelo [Portal de Dados Abertos do TSE](https://dadosabertos.tse.jus.br/dataset/candidatos-2022)
(arquivos `bem_candidato_<ano>` e `consulta_cand_<ano>`, licença CC BY, com o crédito, como nas fotos; para quando o TSE não
responde, ver "Arquivos do TSE" em "Atualização automática"). A candidatura é
a do mandato que a pessoa exerce, nas eleições ordinárias: 2022 (deputados federais e estaduais, senadores eleitos em
2022, governadores e vices), 2018 (senadores eleitos em 2018: o ano e o papel, titular ou suplente, vêm do mandato no
Senado), 2024 (prefeitos, vices e vereadores das capitais e das cidades do interior que o site mostra com os nomes: CE,
PB, ES e PE) e 2026 (liberada em 18/12/2026; de 2026 em diante, só candidaturas eleitas ou suplentes):
- **Quando a de 2026 entra**: governadores e vices desde a posse de 06/01/2027, pelo dia de Brasília (o ano vem da linha
  em `ocupantes`: a que começa na posse é da eleição de 2026); deputados federais e senadores pela legislatura dos dados
  de cada casa (`meta.legislatura` de `dados.json`, `{"d", "s"}`, gravada pela etapa `site` a partir do padronizar e,
  quando a parte veio da base anterior, a legislatura dela; sem a chave, a de `coleta/config.py`), e não pela de
  `config.py`, que muda antes de os dados novos chegarem (a etapa `bens` roda antes da `site`); `bens.ano_eleicao`: a
  57ª foi eleita em 2022, a 58ª em 2026. Deputados estaduais: a de 2026 de todos só quando o último mês do estado em
  `assembleias.json` já é fev/2027 ou depois (`_ano_assembleia`). Entre 01/02/2027 (`POSSE_ASSEMBLEIAS`) e esses dados,
  a lista de quem está no cargo pode já ser a nova (no RJ, a página da Alerj é lida a cada rodada, e o eleito novo entra
  antes de ter dados) ou ainda a antiga, e a decisão é pessoa a pessoa (`_na_troca`): eleito em 2026, a de 2026 (nunca a
  de 2022, que pode ser de uma candidatura derrotada); suplente em 2026, nada até os dados novos (pode ser quem perdeu e
  continua na lista antiga ou o suplente que já assumiu); nem eleito nem suplente em 2026, a de 2022 (está na lista
  antiga). Nunca só pela data. A de 2022 não filtra a situação: no AP, quatro deputados em exercício aparecem como "NÃO
  ELEITO" no arquivo de 2022 do TSE. O reeleito mostra só a declaração do mandato que exerce (a de 2022 até a posse, a de
  2026 depois), nunca as duas.
- **Quem vira governador ou vice deixa o outro cargo**: as outras páginas da pessoa (senador, deputado, vice-prefeita),
  achadas pelo mesmo critério do `rel` de `governadores.json` (o mesmo nome no mesmo estado, sem CPF), têm a declaração
  até a posse (`ate`, null em `el.p`) e, desde ela, ficam sem bloco; a declaração fica só na página do governo. Na posse
  de 06/01/2027 são 13 páginas (4 senadores, 2 deputados federais, 6 deputados estaduais e a vice-prefeita de Fortaleza).
- **Resultado em branco no TSE**: em 18/12/2026, o `consulta_cand_2026` traz todos os candidatos de PE a deputado
  federal e estadual com a situação "#NULO" (arquivo de 18/12/2026, 11:35 GMT). Cargo sem nenhum resultado no estado
  não liga ninguém (motivo em `resumo.json`), sem deduzir a situação; conferir de novo quando os deputados passarem a
  2026 (fev/2027).
- **A posse sem esperar a rodada**: só na véspera dela, no dia de Brasília (`EL_DIAS` = 1: em 05/01/2027), `declaracoes.csv` ganha as linhas de quem entra
  (colunas `de` e `ate`: o reeleito tem a de 2022 até a posse e a de 2026 desde ela) e `bens.json` ganha o bloco
  `el` (`{"de", "p": {id: registro ou null}}`): a partir do dia, o site usa o registro de `el.p` (null tira o bloco de
  quem sai, ou do reeleito sem a de 2026 ligada). Antes desse dia, em qualquer rodada (a de 29/12 que começar depois da
  meia-noite, uma à mão), nada de 2026 de quem ainda não está no cargo, nem no Git. A rodada que só começar em 06/01 grava
  direto a de 2026, sem o bloco. Depois da troca, o bloco sai com `motivo=` (a gravação segura recusaria o arquivo sem ele); sem o bloco antes da
  troca, a recusa continua. O teste (`_posse_bens` em `coleta/testes_posse.py`) grava as rodadas de 18/12, 05/01, 06/01,
  12/01 e 01/02 em sequência, na mesma pasta. Os zips do TSE de 2026 vão para o cache (fora do Git) desde `ADIANTAR` dias
  (21) antes da posse, uma rodada antes da que os usa. Na de 2026, o link da página do candidato no DivulgaCandContas fica vazio (o código da eleição de 2026 nesse
  sistema não é conhecido, e ele responde 403 a robôs); a fonte é a página do conjunto de dados de 2026 do TSE.

- **Fonte que não responde não derruba as outras**: sem o mandato no Senado ou sem o zip do TSE de um ano, cada pessoa fica com
  a linha que já tinha em `declaracoes.csv` para a mesma candidatura; quem não tinha fica sem, com aviso no log e o motivo em
  `resumo.json` (nunca "0 itens" sem ler o arquivo). Se, na véspera da posse ou no mês depois, nenhum governador ou vice
  que toma posse está com a declaração de 2026, a conferência avisa (`bens.falta_na_posse`, 1 alerta, sem travar): rodar
  `coletar.py bens` e a etapa `site` num computador em que o TSE responde.
- **Ligação com a pessoa**: o mesmo critério das fotos do TSE: o nome civil exatamente igual ao de um único candidato
  do mesmo cargo e lugar (UF; em 2024, também a cidade) ou, sem ele, o nome de urna exatamente igual ao de um único
  candidato. Nos governadores, o nome civil vem do arquivo curado (`civil` ou `folha_nome`). Homônimo ou dúvida fica sem.
- **O que se guarda** (`dados/bens/declaracoes.csv`): o ano, o total, o número de itens e o total por tipo (imóveis,
  veículos, aplicações e depósitos, participações em empresas, outros), pelo código do tipo de bem que o TSE usa; o
  número da candidatura (SQ) e o lugar, para o link da página do candidato no DivulgaCandContas
  (`#/candidato/{REGIÃO}/{UF}/{código da eleição}/{SQ}/{ano}/{UE}`; região sem acento, como CENTROOESTE; UE = a UF em
  2018 e 2022, o código TSE do município em 2024; conferido num navegador em 03/10/2026 com um senador de 2018, um
  deputado federal de GO de 2022 e um vereador de Porto Alegre de 2024). Nunca a descrição de
  cada bem (endereços, contas, nomes de terceiros) nem o CPF: a coluna de CPF do arquivo de candidatos não é lida. Os
  únicos números de 11 dígitos no arquivo são SQs de candidatura. Quem foi ligado a uma candidatura sem bens no arquivo do TSE entra
  com 0 itens. `dados/bens/resumo.json`: quantos no cargo, com declaração e sem, por grupo e motivo.
- **No site, só a partir de 26/10/2026** (regra eleitoral): a etapa `site` só grava `site/dados/bens.json` (quem tem
  página) e `site/dados/bens-interior/<uf>.json` (pela cidade e pelo nome) a partir dessa data. Os do interior se gravam
  por cidade (`util.gravar_json_por_chave`): a cidade que perde nomes só entra com a redução quando todos os que saíram
  não estão mais no cargo pela folha da própria fonte e a folha do último mês da cidade tem tantos vereadores no cargo
  quanto as cadeiras (`bens._prova_fora_do_cargo`: no CE e na PB, quem saiu está na folha com `x` = 0; no ES, em PE e no
  RJ, não está na lista do último mês de nenhum cargo). O prefeito e o vice se provam pela folha da própria Prefeitura,
  nunca pela da Câmara (desde 23/12/2026): no CE e na PB, quem saiu do bloco do prefeito ou do vice precisa de outra pessoa
  no cargo no mesmo bloco, no último mês da Prefeitura; no ES e em PE, como a lista não diz o cargo de quem saiu, a lista do
  prefeito e a do vice precisam ter alguém (a folha da Prefeitura que vem sem eles não prova nada), a não ser que todos os
  que saíram tenham sido candidatos a vereador em 2024 na cidade (o cargo da candidatura do registro dos bens, pelo zip de
  candidaturas que já está no cache: `bens._cargo_da_candidatura`; sem isso, só 61 de 78 cidades do ES e 144 de 184 de PE
  podiam provar uma saída). Nos dois casos, quem
  está no cargo na Prefeitura precisa ter o nome civil do TSE, diferente do de quem saiu: o nome estragado na folha (como
  "Camur A" no lugar de "Camurça") pode ser a mesma pessoa (Granjeiro, Pacatuba e Tabuleiro do Norte, CE, em 12/2026). Sem a prova, só aquela
  cidade fica com a parte anterior, e a recusa aparece na situação, na fonte do interior da UF. Até
  22/12/2026, uma cidade segurava o estado inteiro (Deputado Irapuan Pinheiro, CE, desde 12/12: 15 para 10 nomes, os 5
  que saíram fora do cargo na folha de out/2026). Neutro: sem ranking,
  sem comparação entre pessoas e sem "evolução" entre eleições; autodeclarado na candidatura, em geral pelo valor de
  aquisição, não de mercado.

## Deputados federais e senadores: presença e projetos

Robô `coleta/atividade.py` (`python3 coletar.py atividade`, na rodada do GitHub), só com os dados abertos oficiais da
Câmara e do Senado, desde o início da legislatura (01/02/2023). Sem nota e sem ranking: os números de cada pessoa, com a
fonte. Saída: `site/dados/atividade.json` (por pessoa, `dep-<id>` e `sen-<código>`) e `dados/atividade/` (cada dia de
presença da Câmara, cada voto do Senado só com a situação, e os totais por pessoa, em CSV).

- **Presença na Câmara**: o serviço "ListarPresencasDia" dos dados abertos da Câmara
  (`www.camara.leg.br/SitCamaraWS/sessoesreunioes.asmx`), um pedido por dia com sessão deliberativa no Plenário (os
  dias saem do arquivo anual de eventos; os dias de sessão preparatória, posse e eleição da Mesa, também contam). Para cada deputado em exercício no dia: presença, ausência justificada (com
  o motivo: missão autorizada, licença para tratamento de saúde, decisão da Mesa...) ou ausência. É a conta por dia que
  a Câmara usa. Leva ~10 s por dia: o que já foi lido fica em `dados/atividade/camara-presenca-AAAA.csv`, e a cada
  rodada só os dias novos e os dos últimos 45 dias (a justificativa pode entrar depois) são pedidos de novo. O serviço
  identifica o deputado pela carteira parlamentar; o id dos dados abertos vem da matrícula do serviço "ObterDeputados"
  (é o mesmo número) ou, para quem saiu, do nome e da UF (`dados/atividade/camara-carteiras.csv`, com o jeito de cada
  ligação).
- **Presença no Senado**: os dados abertos do Senado não trazem a presença por sessão. Trazem, em cada votação nominal
  do Plenário (`/dadosabertos/votacao`), a situação de cada um dos 81 senadores em exercício: votou, presente sem
  registrar voto, presidindo, ausente com motivo registrado (atividade parlamentar, missão, licença...) ou não
  compareceu. Por isso, no Senado a conta é por votação nominal, não por dia: não comparar com a Câmara. O sentido do
  voto (sim, não) não é guardado.
- **Projetos**: os que podem virar norma, apresentados desde 01/02/2023: projeto de lei (PL), de lei complementar
  (PLP), proposta de emenda à Constituição (PEC), projeto de decreto legislativo (PDL) e projeto de resolução (PRC na
  Câmara, PRS no Senado). Requerimentos, indicações, emendas e pareceres ficam de fora. Na Câmara, pelos arquivos anuais
  de proposições e de autores (`dadosabertos.camara.leg.br/arquivos/`); no Senado, por `/dadosabertos/processo?codigoParlamentarAutor=`.
  Primeiro autor e coautores contam à parte. Na Câmara, quem só apoia (as assinaturas que a PEC precisa) não conta como
  coautor; no Senado, a PEC lista como autores todos os que assinaram.
- **Virou norma**: a situação "Transformado em Norma Jurídica" da própria Casa (lei, lei complementar, emenda
  constitucional, decreto legislativo ou resolução). Conta só o projeto que virou norma ele mesmo: quando vários
  tramitam juntos, a norma fica com o projeto principal.
- **Homenagem ou data** (regra da ementa, `EMENTA_HOMENAGEM` em `coleta/atividade.py`, a mesma nas duas Casas): projeto
  que dá nome a bem público (rodovia, ponte, aeroporto...), institui data comemorativa (dia, semana, mês, campanha de
  mês com cor, feriado, inclusão em calendário oficial ou turístico), inscreve nome no Livro dos Heróis e Heroínas da
  Pátria, confere título honorífico (capital nacional, patrono, símbolo), institui prêmio, medalha ou diploma, reconhece
  utilidade pública ou declara patrimônio ou manifestação cultural. Os demais ficam em "os demais projetos". Conferida
  com o tema "Homenagens e Datas Comemorativas" que a própria Câmara dá às proposições (projetos de 2023 a out/2026):
  dos 1.776 com esse tema, a regra marca 1.489 (84%); dos 1.559 que a regra marca, 1.489 (96%) têm o tema. A diferença
  vem sobretudo de selos, campanhas e símbolos que a Câmara põe no tema e a regra deixa de fora, e de projetos que
  ainda não têm tema.
- **Conferência** (03/10/2026, 5 deputados e 5 senadores): ver a seção "O que já foi conferido".

## Câmaras municipais (vereadores), passo 1

Robô `coleta/municipios.py`, para as 5.569 câmaras:

- **Custo da Câmara**: Declaração de Contas Anuais (Siconfi, Tesouro Nacional), função "01 - Legislativa" menos
  "01.032 - Controle Externo" (tribunal de contas do município, só em SP e no Rio), despesas liquidadas. Uma
  consulta por cidade; os resultados ficam em `dados/municipios/camaras_custo.csv` (vai para o Git) e o robô só
  consulta as que faltam. Cidade que não entregou é tentada de novo depois de 30 dias; sem o ano mais recente,
  vale o anterior.
- **Vereadores eleitos em 2024**: arquivo de candidatos do TSE (código do TSE ligado ao do IBGE pelo nome da
  cidade; 13 nomes escritos diferente estão numa tabela no código). Suplentes que assumiram depois ainda não
  aparecem.
- **Teto do salário do vereador**: Constituição, art. 29, VI (20% a 75% do salário do deputado estadual, que é
  no máximo 75% do federal), pela população.
- **Salário médio da cidade**: o salário médio mensal do pessoal assalariado das empresas e outras organizações
  formais (inclui órgãos públicos), em reais, do Cadastro Central de Empresas do IBGE (tabela 9509 do SIDRA, ano mais
  recente: 2024), para pôr ao lado do teto do vereador. Uma consulta só para os 5.570 municípios do IBGE
  (`dados/municipios/salario_medio.csv`; a conta do IBGE inclui Brasília e Fernando de Noronha, que não têm Câmara
  Municipal e não estão no `municipios.json`, e ainda não tem Boa Esperança do Norte (MT), instalada em 2025), de
  novo a cada 30 dias. No `municipios.json` é o 9º campo de cada cidade.
  No site, a comparação com o salário médio (quanto acima, e o "ganha mais que X% dos brasileiros que trabalham") só
  aparece onde há o salário de verdade do vereador (as capitais com vereador por vereador). Nas outras cidades, o teto e
  o salário médio ficam lado a lado, sem comparação: o teto é só o máximo, e o salário fixado pela Câmara pode ser menor.
  Na página de uma pessoa, o "ganha mais que" só sai quando o valor mostrado é o salário do cargo ou o que ela recebeu por
  inteiro. Não sai, num período, onde o TSE ou o CNJ não pagam ali o subsídio inteiro na maioria dos meses (é uma
  diferença, uma gratificação ou um jeton) nem, para um secretário de capital que a folha mostra ligado a outro órgão,
  onde em metade ou mais dos meses há mês em que a Prefeitura paga menos que aos outros secretários (ou valor sem
  salário): o `publicacao/comparacao.mjs`, chamado pelo `gerar.mjs`, grava a marca `sc` no período, sem o motivo, e no
  `app.js` toda chamada da frase passa por `podeComparar` (teste: `publicacao/testes/comparacao.mjs`, que o `regras.mjs`
  também roda). Se faltar uma das folhas em `dados/` que a regra lê, quem depende dela fica sem a frase e o build avisa.
  No cargo de governador, ela não sai onde quem o ocupa recebe outra coisa. Os salários mínimos continuam.
- **Valor suspeito**: custo por habitante abaixo de 30% da mediana das cidades do mesmo tamanho (46 cidades).
  Provavelmente parte do gasto foi informada em outra função; a cidade aparece com aviso e fica fora das
  comparações.
- O salário de cada vereador ainda não tem fonte nacional. Próximos passos: capitais (um robô por câmara) e os
  estados cujo tribunal de contas publica a folha.

## Vereadores das capitais, passo 2

Robô `coleta/vereadores/` (`python3 coletar.py vereadores`; `vereadores_sp` é o nome antigo e faz o mesmo). Um
arquivo por cidade (`sp.py`, `fortaleza.py`, `goiania.py`, `manaus.py`, `natal.py`, `recife.py`, `joao_pessoa.py`, `teresina.py`, `vitoria.py`, `cuiaba.py`...): `coletar()` baixa
os dados abertos da Câmara e grava em `dados/municipios/<cidade>/` (vai para o Git); `montar()` entrega tudo no
formato comum (`comum.py`), e o robô junta as cidades em `site/dados/camaras.json`. Uma cidade que falhar não
derruba as outras: o site segue com o que já estava gravado. Vereador só se compara com vereador da mesma cidade
(o grupo do ranking é o tipo mais o código IBGE, como `v2611606`). O que cada Câmara publica é diferente:

| Cidade | Quem estava no cargo | Vai para o bolso | Verba do gabinete | Equipe |
|---|---|---|---|---|
| São Paulo | SPLegis (gabinetes, com datas) | subsídio, pelos dias no cargo | nota por nota (SisGV) | pessoas e cargos |
| Fortaleza | folha mensal (API da Câmara) + posses e licenças do SAPL | subsídio do mês, pela folha (também nos meses de licença) | SDP, nota por nota | não ligada ao gabinete |
| Goiânia | folha mensal (NúcleoGov) | folha bruta (subsídio + 1/3, 13º, férias) | CEAP, por tipo | pessoas, cargos e custo |
| Manaus | folha mensal + SAPL | subsídio, pela folha | CEAP, nota por nota | pessoas, cargos e custo |
| Natal | lista mensal da cota (29 por mês) + SAPL | subsídio fixado (R$ 26 mil) | cota, nota por nota | não publicada |
| Recife | folha mensal (CSV) + e-Processo | folha bruta (subsídio, 13º, 1/3 de férias) | Verba Indenizatória, por tipo | pessoas, cargos e custo |
| Aracaju | folha mensal (planilha; o PDF quando a planilha vem vazia) | valor bruto da folha | VAEP em PDF de imagem: ainda fora | lotação genérica ("gabinete de vereador"): não ligada ao gabinete |
| Boa Vista | quadro mensal da verba de cada vereador (PDF) | subsídio fixado (R$ 20.864,78, Resolução 253/2023) | verba indenizatória, por tipo (o total é o "total pago" do quadro) | não publicada |
| João Pessoa | folha mensal (página da transparência, com nome) + lista de vereadores da Câmara | valor do mês na folha (subsídio de R$ 26.000, Lei 14.702/2022; presidente R$ 32.000) | verba indenizatória, por mês e serviço (contratos e notas em PDF, não lidos) | cargos de gabinete sem o gabinete: não ligada |
| Teresina | cota do mês (quem recebeu) + lista de vereadores da Câmara | subsídio de R$ 24.754,79 (o valor da folha dos vereadores), pelos dias no cargo | Despesas com Atividade Parlamentar, nota por nota (fornecedor, CNPJ, inciso da Resolução 62/2013) | não publicada |
| Vitória | folha mensal (API da transparência, com posse e saída) + lista de vereadores da Câmara | total do mês na folha: até o subsídio (R$ 17.681,99) é salário, o resto vai para outros pagamentos; 13º à parte | não existe (a Câmara informa que não tem cota parlamentar desde 2023) | secretários de gabinete sem o gabinete: não ligada |
| Cuiabá | folha mensal (relatório em PDF) com a linha mensal ou a verba; "afastado" não conta | linha mensal (R$ 38.339,04 para a maioria), separada pelas leis: subsídio (R$ 26.080,98, Lei 7.038/2024) em salário, auxílio-saúde (12%, Lei 6.758/2022) em auxílios, gratificação de comissão permanente (35%, Lei 6.904/2023) em outros pagamentos; 13º e rescisões à parte; a conversão de férias de jan/2026 (Lei 7.442/2025) como pagamento único | verba indenizatória de valor fixo (75% da remuneração, Lei 6.910/2023), por mês: na folha até jan/2026, depois em arquivo mensal | não publicada |
| Rio Branco | folha mensal (portal portaltp, com o salário base) + mandatos no SAPL | parcelas da folha: salário base (R$ 20.864,78), "outros vencimentos" (a folha não diz o que são), auxílio-alimentação, férias, 13º | não aparece nos dados abertos: fica de fora | pessoas, cargos e custo (centro de custo "GAB VEREADOR <nome>") |
| Porto Velho | folha mensal (portal portaltp, com o salário base) + mandatos no SAPL | parcelas da folha: salário base (R$ 20.864,78), vantagens pessoais, outras remunerações, indenizações, férias, 13º | liquidações de indenização (3.3.90.93.01) a cada vereador, no mês da liquidação, sem notas | pessoas, cargos e custo (lotação "GAB. <nome>") |

- Nome civil, gênero e partido: TSE (eleição de 2024); os nomes são casados entre as fontes com tolerância a
  abreviações e erros de digitação (`comum.semelhanca`).
- Partido de quem saiu da lista da Câmara (BH, Goiânia, João Pessoa, Natal e Teresina, cuja lista só traz quem está nela
  hoje): o último que a lista mostrou, guardado em `dados/municipios/<cidade>/lista_vista.csv` (chave, nome, nome completo e
  partido; `comum.guardar_lista_vista`, antes de gravar a lista de hoje); só sem ele, o da eleição. Esse arquivo não decide
  quem está no cargo nem a foto. Começou em 25/12/2026 com as versões de `site_vereadores.csv` no Git.
- Rio de Janeiro: a tabela de combustível da Câmara é por nome do vereador. O combustível lançado em nome de um vereador
  num mês em que ele não esteve no cargo nem um dia (pelos períodos da página de mandatos) fica fora da página dele, como
  o mês fora do mandato na Câmara dos Deputados. O log e a conferência (seção 6e) mostram só o número de pessoas, de meses
  e o total; a lista por pessoa fica no computador que roda a montagem, fora do Git. A tabela lida da Câmara
  (`combustivel.csv`) fica como a fonte publica.
- O CPF dos assessores não é guardado, e os descontos da folha (como empréstimos) não são lidos.
- João Pessoa (`joao_pessoa.py`, desde 08/10/2026): a folha da página de Recursos Humanos da transparência
  (joaopessoa.pb.leg.br, POST com o mês) traz nome, cargo, regime, admissão e o valor do mês, sem CPF e sem lotação;
  guardamos só as linhas de regime eletivo. Quem estava no cargo em cada mês: quem está na folha; a data de admissão dá
  o dia da posse, e o valor de um mês pago pela metade dá o dia da saída. Quem está em exercício hoje: a lista de
  vereadores da Câmara (nome parlamentar, casado com o nome de urna do TSE). A verba indenizatória sai uns meses depois
  da folha: `verba_ate` (camaras.json) diz o último mês publicado, e os meses seguintes não contam na média da verba. Desde
  12/2026, onde o robô não diz o último mês da verba, a montagem acha sozinha os meses do fim que ainda não saíram
  (`comum.verba_incompleta`): os meses depois do último com verba de alguém ficam depois de `verba_ate`, em toda Casa. Onde a
  fonte publica a verba de cada mês aos poucos, gabinete por gabinete (`verba_aos_poucos` no `CFG`, com a prova no módulo:
  Alesp, Aleto, ALMS, ALE-RO, Alepe, Alesc e Goiânia, onde o último mês cresceu nas rodadas seguintes), vale também o último
  mês completo (`verba_completo` na meta): o último em que pelo menos 80% dos que costumam ter verba já têm (a mediana dos 6
  meses anteriores com verba ou, se for menor, o mesmo mês do ano anterior, por causa do recesso). Entre ele e `verba_ate`,
  quem ainda não tem verba no mês, depois do último mês em que já tem, fica com ele à espera (`ve` da pessoa, que a checagem
  das cadeiras não conta; `va` é só da Alerj), menos quem não teve verba em nenhum dos seus 6 últimos meses, com 3 meses ou
  mais no cargo até o mês completo (continua com R$ 0); quem acabou de assumir fica à espera como a Casa. Nas outras Casas,
  um mês com menos gente é o que a fonte publicou (em Porto Alegre, 09/2026, no período eleitoral; no Espírito Santo e no
  Distrito Federal, os meses de 07 a 10/2026 não cresceram depois), e a regra não vale onde pouca gente usa a verba (a
  mediana de quem tem verba por mês abaixo de 60% das cadeiras). O mês do meio sem verba de ninguém (entre o primeiro e o
  último com verba) fica como `verba_sem`, "não publicados" e fora da média (`comum.meses_vazios_no_meio`), menos onde o
  zero é da fonte (`verba_vazio_da_fonte`, com a prova no módulo: Porto Velho, jan/2026, verba pela data da liquidação; outro
  janeiro sem liquidação com o dezembro anterior acima de 1,5 vez a mediana vira aviso na situação,
  `porto_velho.janeiros_em_dezembro`, para conferir e pôr na lista); os
  robôs da Aleam, da Alema e de Porto Velho leem de novo, uma vez por semana, o mês que veio vazio ou incompleto. Os meses
  dos anos de `verba_fora` (Recife, Maceió) não entram no divisor da verba, nem no mandato todo. O mesmo vale para o que
  vai para o bolso: `ganha_ate` (o último mês de uma parte do salário que a fonte publica à parte da folha) tira da média do salário
  os meses seguintes (`gf` e `catsf`), e a meta diz a parte que falta (`ganha_falta`). No site
  (`verbaPendente`, no `app.js`), esses meses mostram “ainda não publicados” no lugar de R$ 0 na tabela mês a mês e na dica
  do gráfico da página do vereador, com uma nota embaixo; no CSV a célula da verba fica em branco. Os meses de `verba_sem`
  (Cuiabá) seguem o mesmo caminho, com “não publicados” (a Câmara não publicou aquele mês). Onde há `sem_verba` (Vitória), a
  página diz que a Câmara não tem verba de gabinete (a lista de gastos, a imagem de compartilhar e o texto da cidade), com o
  texto da própria Câmara. Onde a Câmara não tem a verba na fonte que lemos (`verba_nome` nulo e sem `sem_verba`: São Luís,
  Aracaju e Rio Branco), a página do vereador diz “não publicados” no lugar de R$ 0 em gastos do mandato (topo, lista, tabela mês a mês, dica
  do gráfico, imagem e texto de compartilhar; no CSV a célula fica em branco), sem dizer que a verba não existe
  (`verbaNaoLida`, no `app.js`; `semVerbaLida`, no `gerar.mjs`, para o HTML pronto). Porto Velho (verba pela liquidação do mês: há meses sem e meses com duas) mostra as duas notas da verba embaixo do mês a mês (`notaMensalVereador`: até duas notas). No ranking, nessas cidades não há a lista de
  verba nem o “custo por mês” (seria só o salário: fica “vai para o bolso”), com uma nota; em Vitória, só a lista de verba sai. A
  posição entre os colegas diz “recebe”, e o Comparar mostra “não publicados” e “não se compara” onde só um dos lados tem a verba.
  No Comparar, cada linha de cada pessoa sai de uma função só (`dadoComparar`, no `app.js`): valor publicado (inclusive zero), “não
  publicados”, “não se aplica”, “não há”, “—” (nenhum mês do dado) ou “só parte do período”. A diferença só é calculada entre dois valores
  publicados; a do custo, entre dois com os gastos completos ou entre dois que só têm o salário. `publicacao/testes/comparar.mjs` confere todos os tipos de cargo aos pares.
- Sem o número dos gastos (`gastosTxt`, no `app.js` e no `gerar.mjs`): “não há” (a Câmara não tem verba), “ainda não publicados” (todos os meses no
  cargo ainda por sair), “só parte do período”, “não publicados” ou “—” (nenhum mês de gasto de quem não estava em exercício). Deputado federal e senador em
  exercício (salário e equipe na maior parte dos meses) sem nota na cota têm R$ 0, que é o dado publicado. Na lista leve, sem o mês a mês, o `gerar.mjs` marca
  em `p.ap` os períodos todos por sair.
- Verba à espera (`p[].ve`, meses em que a fonte ainda não tem a verba da pessoa; já fora de `mc`): o mês mostra “ainda não publicados”,
  com a nota embaixo do gráfico; o período todo à espera (`aEspera`) fica fora das medianas e rankings de gastos.
- Congresso, meses ainda em lançamento (`meta.media_ate`; nos períodos, `mgf`, `mcf`, `mef`, o valor deles em `gfv`, `cfv`, `efv`, `catsfv` e a parte da equipe em `pmf`, `mpf`, `epf`): a média é o total
  menos o valor dos meses em curso, dividido pelos meses fechados (`mg - mgf`, `mc - mcf`, `me - mef`, em `naMedia`, no `app.js` e no `gerar.mjs`);
  `mg`, `mc` e `me` seguem com o sentido de sempre, para a página aberta antes de uma publicação não mudar. Na tabela, na dica e no CSV o mês vem
  como “parcial” (no cargo somado, os meses no ministério não); a página diz até que mês vai cada média; parte sem mês fechado diz “em fechamento”
  e fica fora de rankings e medianas. Sem os campos, nada muda. O balanço não usa este corte.
- % do limite da cota no balanço: o período da conta vem de `meta.limite_ate` (aparece uma vez por bloco); o número de deputados acima de 100% e a ordem
  "Cota, % do limite" só existem quando `meta.acima_100` é um número (um texto serve só à página aberta antes de uma troca). `meta.faixas` são os meses publicados (totais) e `meta.faixas_media`, os das médias.
  A frase do limite na página do deputado só aparece no ano em curso se `meta.limite_ate` (em `dados.json`) faltar ou chegar a ele.
- Outros campos que mudam a página: `p[].vn` (meses em que a fonte não mostra a verba da pessoa: “não publicados”, fora de medianas e rankings de
  gastos); `meta…verba_completo` (mês do `ve` depois dele: falta a verba de boa parte da Casa); `meta…ganha_ate` e `ganha_falta` (até que mês vai a média
  do que vai para o bolso). Sem os campos, a página fica como antes.
- Pagamento único de vereador (`pagamento_unico` em camaras.json, com `aj` e `un`: o mês, o valor, a nota e o link; hoje Vitória e 15
  vereadores de Cuiabá): `UNICOS` (`app.js` e `gerar.mjs`) ganhou `v`, e o valor sai do por mês, da mediana, da posição, do ranking e do
  Comparar, como a ajuda de custo de deputado e senador. A página mostra o bloco “Pago de uma vez” com a nota do mês e o link
  (origem `imprensa`: “Ver a notícia (veículo)”; origem `fonte`: “Ver a lei”), marca o mês no mês a mês e na dica do gráfico
  (“inclui R$ X de pagamento único”) e deixa o mês como a fonte mostra, também no CSV. Veículo novo: `VEICULOS_UN` (`app.js`).
  Código de cada vereador: o SQ da candidatura de 2024 no TSE. Reserva: TCE-PB.
- Teresina (`teresina.py`, desde 08/10/2026): a folha da Câmara não traz o nome de cada vereador, por isso o salário é o
  subsídio que ela mostra para todos (R$ 24.754,79 desde jan/2025, conferido em 08/10/2026), pelos dias no cargo; o
  robô não lê a folha. A cota (Despesas com Atividade Parlamentar, consulta PrimeFaces do portal da transparência) traz
  cada pagamento e, no detalhe, o mês das despesas e as notas: o pagamento entra nesse mês, e quem recebeu a cota de um
  mês estava no cargo naquele mês (o último mês é o último em que quase todos já receberam). O detalhe de cada pagamento
  é lido uma vez (os recentes sem notas, de novo por 4 meses). A consulta traz também pagamentos que não são cota (INSS,
  empresas, a própria Câmara): só entra quem foi candidato a vereador em 2024 na cidade ou está na página da Câmara. Sem
  o mês no detalhe, vale a data do pagamento; um mês sem cota entre dois com ela, num mês com menos vereadores pagos que
  cadeiras, conta como no cargo; notas que passam do valor pago são reduzidas na mesma proporção; fornecedor com CPF
  aparece como "Pessoa física" (o CPF não é guardado). Quem está em exercício hoje: a lista de vereadores da Câmara, que
  separa os licenciados. Código: o SQ da candidatura de 2024 no TSE. Sem reserva no Tribunal de Contas.
- As duas abrem de fora do Brasil (conferido em 08/10/2026) e rodam com as outras no GitHub Actions.
- Vitória (`vitoria.py`, desde 08/10/2026): a API documentada do Portal da Transparência da Câmara
  (`/transparencia/api/servidores`, com `cargo=VEREADOR` e `page_size=100`) dá, por mês, nome, matrícula, posse, saída, o
  total de rendimentos, o 13º e as férias; o filtro de ano que vale é `ano` (o `competencia_ano` da documentação é
  ignorado, e a API devolve o ano corrente). A API não separa o subsídio do auxílio-alimentação (a ficha de rendimentos
  de cada vereador, no HTML, separa): até o subsídio é salário, o resto vai para outros pagamentos. Quem está em
  exercício hoje: a lista do Processo Legislativo Eletrônico (`camarasempapel.cmv.es.gov.br/api/Vereador`, situação
  "Ativo"), que traz também o nome civil, o partido e a foto. Não guardamos INSS, IRRF, descontos nem a data de
  nascimento. Só abre do Brasil (rodada mensal). Código: o SQ da candidatura de 2024. Reserva: TCE-ES (valor por cargo).
- Cuiabá (`cuiaba.py`, desde 08/10/2026): a folha do portal da transparência (gp.srv.br, sistema GeneXus) sai do
  relatório em PDF do botão "Visualizar em PDF" (`arrelacao_folhapag`, com o código da competência e o cargo VEREADOR):
  nome (cortado em 38 letras), descrição da folha e total de proventos; descontos e líquido não são guardados. Até
  jan/2026, a verba indenizatória vem na própria folha, como linha informativa; depois, nos arquivos mensais da página
  "Verba indenizatória" (o mês vale pelo texto do arquivo: o arquivo de "09/2026" era o de 08/2026). Os meses sem a verba
  publicada (fev e abr/2026) vão em `verba_sem` (camaras.json) e não contam na média da verba; `sem_verba` (Vitória) é
  o texto da Câmara que não tem verba. A lista do sistema legislativo dá o nome parlamentar, o partido e a foto (ela
  marca 28 "ativos" para 27 cadeiras e não é usada para o "em exercício"). No cargo em cada mês (desde 19/12/2026): quem
  recebeu a verba indenizatória, que a Lei 6.910/2023 paga só a quem está em efetivo exercício (a folha mensal continua
  pagando o titular licenciado); mês sem a verba publicada, a folha mensal. A verba proporcional mostra trocas no meio do
  mês, e em 4 meses de 2025 a conta mês a mês ainda dá 28 para 27 cadeiras (seção 7b da conferência, sem alerta). Abre de
  fora do Brasil. Sem reserva no Tribunal de Contas.
- Rio Branco e Porto Velho (desde 08/10/2026): o robô comum das Câmaras com o portal da empresa portaltp
  (`portaltp.py`; um módulo curto por cidade, `rio_branco.py` e `porto_velho.py`, com o endereço e o jeito de achar o
  gabinete). A folha do mês sai da exportação em JSON da página "Dados Abertos > Servidores" (`/api/pessoal/api-servidores.aspx`:
  o endereço documentado devolve a própria página; o JSON vem do formulário de exportação, com o ano, o mês e o formato). Cada
  servidor traz as rubricas (`nome_remNN`, `valor_remNN`); lemos só as parcelas pagas (nunca o documento, que vem com o CPF
  mascarado, os descontos, o abate-teto e o líquido), e a soma delas é igual ao "salário bruto" da própria folha. Vereador: o
  cargo; equipe: o centro de custo (Rio Branco) ou a lotação (Porto Velho) do gabinete, por pessoas e custo, sem nomes. Verba
  de Porto Velho: as liquidações do mês (`/api/despesas/api-liquidacoes.aspx`) no elemento 3.3.90.93.01 com o vereador como
  favorecido. Mandatos, nome parlamentar e foto: o SAPL de cada Câmara (Crawl-delay de 60 s: os parlamentares vêm numa lista só).
  Abrem de fora do Brasil (rodada do GitHub). Sem reserva no Tribunal de Contas. Nota de um mês (`notas_do_mes` no `CFG`,
  `portaltp._notas`, desde 23/12/2026): o texto entra nas notas da cidade só quando o site mostra aquele mês e as pessoas nas
  lotações de gabinete de cada mês citado são as que a nota cita; com a parte anterior da cidade no ar, ou se a Câmara
  publicar a folha de um desses meses de novo com outros números, a nota sai (e o log avisa). Hoje: Porto Velho, a folha de
  nov/2026 (208 pessoas nos gabinetes, contra 531 em outubro e 417 em setembro, pelo `equipe.csv`). O retrato dos cargos
  (`equipe_cargos.csv`, só o último mês, por gabinete e cargo) entra com menos linhas sem recusa quando a queda é a mesma da
  `equipe.csv` que acabou de ser gravada (`portaltp._motivo_cargos`, desde 23/12/2026): o retrato novo é de um mês depois
  do anterior, e cada um tem os mesmos gabinetes e as mesmas pessoas que a equipe do mês dele (até 2 pessoas, ou 5%, a mais
  por gabinete: quem tem dois cargos conta nos dois). Sem isso, a recusa de 268 para 123 linhas (Porto Velho, nov/2026) se
  repetiria toda semana, e a situação mostrava a cidade como "falhando" com os dados até novembro.
- Pagamento único (`pagamento_unico`, desde 08/10/2026): o que a folha paga de uma vez e não se repete fica fora da média por
  mês, como a ajuda de custo dos deputados. Em camaras.json, a categoria entra no total e no mês a mês, como a fonte mostra, e
  a pessoa ganha `aj` (o mês e o valor, no formato do `dados.json`) e `un` (`[aaaamm, valor, nota, link, origem]`, com origem
  "imprensa" quando quem explica é uma notícia, ou "fonte"). Hoje: Vitória, dez/2025, R$ 215.190,24 a um vereador
  (`vitoria.PAGAMENTOS_UNICOS`: o pagamento retroativo de subsídios de 2023 e 2024 noticiado pela Folha Vitória, igual às
  "outras verbas salariais" que a Câmara declarou ao TCE-ES naquele mês); Cuiabá, jan/2026, a diferença da linha mensal que
  é exatamente 1/3, 2/3 ou um mês de remuneração com 1/3 (coincide com a conversão de férias em dinheiro da Lei 7.442/2025;
  `cuiaba._conversao_ferias`).
- Porto Alegre, equipe dos gabinetes (desde 08/10/2026): a folha mensal da Câmara no portal de remunerações
  (cmpoatransparencia.admrh.inf.br; a página antiga do Portal Transparência parou em set/2024), exportada em CSV por mês
  (`api/relacaoservidores/csv`, com a sessão de `api/tracking/check-config`; sem identificação nem CAPTCHA). Lotação "GAB. VER.
  <nome>" casada com o vereador; pessoas e custo bruto (básica, eventuais, indenizatórias, férias e 13º) por gabinete e mês, e
  os cargos do último mês; sem nomes, deduções nem líquido; o vereador (e o suplente lotado no gabinete) fora da equipe; os
  meses em que o vereador não estava no cargo ficam de fora.
- Palmas e Curitiba publicam em sistemas em JavaScript (NúcleoGov e prodata; Betha Cloud), ainda a fazer.
- SAPL de Fortaleza e de Natal: o robots.txt pede 60 s entre pedidos, então só pedimos a lista de mandatos e,
  em Fortaleza, no máximo 6 fotos por semana.
- Fortaleza, no cargo em cada mês (desde 19/12/2026): a folha da Câmara paga o titular licenciado e o suplente no mesmo
  mês (48 para 43 cadeiras em jan/2025). A observação de cada mandato no SAPL (`mandatos.csv`, coluna `observacao`)
  registra cada posse de suplente ("tomou posse no dia ..., em virtude da licença ... do Vereador X, por meio do
  Requerimento nº ...") e as licenças do titular, com o mesmo requerimento (`fortaleza.licencas`). O titular sai do cargo
  no dia da posse e volta quando o suplente sai (a véspera da posse seguinte do suplente, o fim dele na folha ou a data de
  fim do mandato dele no SAPL, o que vier antes); o suplente entra no dia da posse (`fortaleza.exercicio_pelo_sapl`).
  Nenhum mês sem folha entra no cargo. O salário continua o subsídio pelos dias na folha, também nos meses de licença
  (`pago_em_licenca` no meta, para o site não dizer que o salário conta só os dias no cargo). Onde o SAPL não registra a
  troca ou a volta do titular (a posse de Cônsul do Povo em 05/02/2026 não tem observação, e Estrela Barros, sem nenhuma
  despesa do SDP em fev e mar/2026, continuava na folha), vale o SDP: cada cadeira tem o SDP do mês (43 nomes; no mês da
  troca, o SDP da cadeira aparece em dois nomes, como Popó da Torcida e Marcos Paulo; não achamos norma que diga isso), e nos meses em que as 43 cadeiras têm
  despesa, quem teria o mês inteiro no cargo e não tem nenhuma despesa sai do cargo nesse mês (`fortaleza.sem_sdp`). O
  titular da cadeira desse suplente (pela posse no SAPL) que tem despesa do SDP no mês volta ao cargo no dia 1º, pelos
  dias da folha, até a véspera da volta do suplente ou da posse seguinte no lugar dele: Emanuel Acrízio (mar/2026), Kátia
  Rodrigues, Erich Douglas, Soldado Noelio e Michel Lins (abr/2026), Julierme Sena (jul/2026), Apollo Vicz, Gabriel Aguiar
  e Mari Lacerda (out/2026). Fora isso, nada entra no cargo pelo SDP. A conta é dia a dia (`oc_por_dia`): nenhum dia passa
  das 43 cadeiras, e 174 dias de jan/2025 a nov/2026 ficam abaixo (de 40 a 42 no cargo; meses inteiros com 41 ou 42 em mar,
  mai, jun e jul/2026), por trocas que nem o SAPL nem o SDP mostram e por quem tem SDP sem estar na folha (Adriana
  Pedrosa e Ana Aracapé).
- Fortaleza, no cargo hoje (desde 02/01/2027): decide a lista da legislatura no SAPL (o campo "ativo", `em_exercicio.csv`), e
  não a data de fim do mandato, que é a prevista: quem está na lista continua no cargo com a data vencida, e quem sai da lista
  sai. A data de fim do suplente também não tira do titular os dias a partir daquele em que a lista já o mostrou de volta
  (a coluna `desde`: o primeiro dia em que a lista, leitura após leitura, mostra a pessoa no estado de hoje); o que a lista
  não diz fica como antes de a data vencer. A lista vazia, com uma contagem longe das 43 cadeiras ou que não abre não é
  gravada: fica a anterior, e a falha vai para a situação ("lista antiga"). Com a lista lida há mais de 60 dias, ou sem
  lista, a montagem nova da cidade não entra: fica a parte anterior, com o motivo na situação.
- Fotos: as da Câmara Municipal; quem está no cargo sem foto da Câmara recebe a foto da candidatura de 2024 no TSE
  (`coleta/fotos_tse.py`: Portal de Dados Abertos do TSE, licença Creative Commons Atribuição), quando o nome civil (ou,
  sem ele, o nome de urna) é exatamente o de um único candidato a vereador da cidade. O crédito fica em `site/fotos/creditos.json`.
- Recife: em ago/2026 a folha traz também R$ 18.980 (o salário da legislatura passada) a vereadores e
  ex-vereadores daquela legislatura; não entram. A página da verba de alguns vereadores dá erro no site da
  Câmara: o site avisa e mostra a verba zerada nesse período. Quando a página de um ano ou de um vereador dá erro, o
  robô mantém as linhas que já tinha gravado (em 02/10/2026 a Câmara deu erro para todos, o arquivo da verba ficou vazio
  e a cidade saiu do site por algumas horas; corrigido no mesmo dia).
- Recife, quem está no cargo: os meses da folha, com os dias que a Câmara publica no e-processo (`@@vereadores/<id>`, desde
  19/12/2026; `recife.exercicio_oficial`): o suplente, pelas datas de cada mandato (`exercicio.csv`: um mandato por vez que
  assumiu; o mês pago depois do fim do mandato é o pagamento da saída e sai, e o mês pago antes do primeiro mandato fica,
  como o do Chico Kiko em jan-abr/2025, que falta no e-processo); o titular, pela lista de presença das reuniões, em que
  aparece quem está em exercício, presente ou não (`sessoes.csv`): reunião sem ele entre duas reuniões dele é licença, do
  dia seguinte à última reunião dele ao dia anterior à volta. A consulta traz só as 50 reuniões mais recentes de cada um
  (o parâmetro de página não funciona), e a coleta junta as de cada semana: em 19/12/2026, a lista dos titulares vai de
  19/05/2026 em diante, e em fev/2026 (o suplente George Bastos, 2 dias) a conta ainda dá 40 para 39 cadeiras (seção 7b,
  sem alerta; sem `historico_oficial`). O salário continua o que a folha pagou em cada mês. Consulta que volta sem nenhuma
  reunião, sem erro, de quem tinha reuniões: fica a leitura anterior dessa pessoa (lista vazia não é licença).
- Goiânia: a folha mensal paga um terço a mais que o subsídio, sem nome para essa parcela; mostramos o subsídio
  como salário e o terço como "outros pagamentos". Quem está no cargo hoje: a página de vereadores da Câmara (lida a cada
  coleta, com a data; vale por 60 dias, com todos os nomes casados com a folha e entre 90% e 100% das cadeiras); quem
  está na folha do último mês e fora dela sai do "no cargo" (`fora_hoje`), e quem tem a data da exoneração nessa folha
  sai nessa data (desde 18/12/2026: a folha de nov/2026 pagava o titular que voltou e o suplente exonerado em 01/12).

### São Paulo

Cada vereador da capital tem página própria
(`#ver-3550308-{código}`), como os deputados: contracheque, mês a mês, detalhe dos gastos, equipe, colegas e
ranking, comparar e imagem para compartilhar. A página da cidade (`#cid-3550308`) lista os 55, com link, e também a Prefeitura.

- **Quem ocupa cada gabinete** (titulares e suplentes, com datas): SPLegis, `OcupacaoGabineteJSON`. Partido do
  mandato: `VereadoresCMSPJSON`. Nome de urna, nome completo e gênero: TSE (guardado em
  `dados/municipios/sp/candidatos_tse.csv`, só eleitos e suplentes, sem CPF). Quem ficou menos de 15 dias no
  cargo e já saiu não ganha página.
- **Vai para o bolso**: o subsídio, igual para todos (R$ 24.754,79 em jan/2025; R$ 26.080,98 desde fev/2025),
  proporcional aos dias no cargo. A Câmara só mostra o contracheque com CPF: 13º e descontos ficam de fora.
- **Gastos do mandato**: a verba do gabinete (Auxílio-Encargos Gerais de Gabinete), nota por nota, do SisGV
  (`ObterDebitoVereadorJSON`, SOAP), e o crédito mensal (`ObterCreditoVereadorJSON`); o saldo que sobra em
  dezembro volta para a Câmara. Tipos de despesa com nomes curtos e os 8 maiores fornecedores; CPF de pessoa
  física (aluguel de imóvel) não é guardado, nem mascarado, e o nome não aparece no site. Os 4 últimos meses são baixados de novo
  toda semana, porque ainda recebem notas. O último mês é o último fechado. O SisGV dá o nome do vereador: casa pelo nome
  do gabinete; quando a Câmara troca o nome, pelos nomes antigos conferidos (`sp.NOMES_ANTIGOS`) ou pelo endereço da página,
  se um só vereador tem esse endereço. Nome com R$ 1.000 ou mais de gasto ou crédito no mandato que não casa com ninguém
  vai na meta (`verba_sem_dono`): a trava da montagem fica com a parte anterior de SP, e a recusa, com os nomes, aparece
  na situação até a ligação ser acertada (`sp.NOMES_ANTIGOS`); a conferência não vê o caso, porque a parte que entra é a
  anterior (só sem parte anterior ela avisa, com 3 alertas). Abaixo de R$ 1.000, nada fica segurado: o nome aparece como
  aviso de vereadores/sp na situação (`sp.avisar_sem_dono`, no fim da coleta).
- **Equipe**: pessoas e cargos de cada gabinete, pela lista de funcionários da Câmara (retrato do mês mais
  recente). O custo da equipe não é publicado sem CPF.
- **Fotos**: oficiais, do site da Câmara (que declara o banco de imagens livre para uso), com crédito.
- Saída: `dados/municipios/sp/*.csv` (vai para o Git) e `site/dados/camaras.json`, que o site junta à lista de
  políticos ao abrir (se o arquivo faltar, o site segue sem os vereadores). Conferência: 55 no cargo e verba
  usada dentro do crédito do ano. Em 2025, a verba usada de cada um confere com o crédito menos o saldo devolvido
  em dezembro (57 de 59 vereadores com diferença de até R$ 2; os outros 2, menos de R$ 500).

## Prefeituras das capitais

Robôs em `coleta/prefeituras/` (`python3 coletar.py prefeituras`; `prefeitura_sp` é o nome antigo): prefeito, vice e
secretários municipais (e os subprefeitos, em São Paulo), mês a mês desde jan/2025, pela folha de pagamento que cada
Prefeitura publica com o nome de cada servidor. Cada cidade é um módulo com `coletar()` (baixa a folha e guarda só
as linhas desses cargos em `dados/municipios/<cidade>/prefeitura_remuneracao.csv`, que vai para o Git) e `montar()`
(transforma em linhas comuns: mês, cargo, nome, pasta, salário, 13º, outros, bruto, "cedido"). O `comum.py` faz o
resto para todas: junta a mesma pessoa escrita de jeitos diferentes, acha o nome de urna e o partido do prefeito e
do vice (TSE: o zip de candidaturas de 2024 no cache; sem ele, ou com um zip que não abre ou não se lê, a cópia no Git,
`dados/municipios/<cidade>/prefeito_vice_tse_2024.csv`, só com o nome civil, o de urna e o partido dos eleitos, sem CPF;
`comum.eleitos_executivo`, com a mesma regra das capitais para o zip inteiro que não se lê), liga quem também é vereador da cidade à página de vereador, separa os acertos do mês da saída e busca
as fotos (Wikimedia Commons; para quem sobrar, a foto da candidatura de 2024 no TSE, quando o nome civil é exatamente o de
um único candidato a prefeito, vice ou vereador da cidade). Uma cidade fora do ar não para as outras: o site usa o que já estava gravado.

| Cidade | Fonte | O que a folha dá |
|---|---|---|
| São Paulo | Portal de Dados Abertos, "Histórico de Remuneração dos Servidores Ativos" (CSV de ~21 MB por mês; o robots.txt pede que robôs não entrem, ver "Robôs e robots.txt") | Remuneração do mês + "demais elementos" (13º, férias, auxílio-refeição, atrasados). Cedido: exceções 2 e 3 |
| Recife | Dados Abertos do Recife, "Servidores e salários" (um CSV de ~85 MB por ano, lido aos poucos e filtrado pela função) | Proventos, férias e 13º ("natalina"). R$ 0 no mês = recebe de outro órgão |
| Fortaleza | Dados Abertos de Fortaleza, `relacao_AAAAMM.csv` (~24 MB por mês) | Só o total dos proventos: o que passa do normal da pessoa vira "outros". Menos de 30% do normal do cargo = recebe de outro órgão |
| Vitória | Dados Abertos de Vitória, conjunto "Pessoal" (API do portal, uma tabela por mês) | Só a remuneração bruta total. Quadro "cedido por outros órgãos" = recebe de outro órgão |
| Porto Alegre | Portal Transparência (Procempa), "Remuneração dos servidores": a pesquisa do mês e o CSV da pesquisa, como o botão do site | Remuneração básica, abate-teto, 13º (folha "natalina" de dezembro), férias, eventuais e jetons |
| Salvador | Portal da Transparência, "Remunerações": a API pública da página (lista do mês filtrada pelo cargo e o detalhe de cada pessoa) | Remuneração básica, 13º, férias e abate-teto (verbas indenizatórias à parte, fora do bruto). Vínculo "regime especial outra esfera" = recebe de outro órgão |
| Curitiba | Portal da Transparência, "Remuneração dos Servidores": o CSV do mês inteiro, como o botão "Exportar para CSV" | Só o total bruto do mês: o que passa do normal da pessoa vira "outros". Só entra quem tem o cargo "secretário" na lista (o secretário de carreira que recebe pelo cargo de origem não aparece como secretário). Remuneração zero = recebe de outro órgão |
| Natal | Portal da Transparência (transparencia.natal.rn.gov.br, desde dez/2026; antes, o Natal Transparente em www2): as "ações de servidor" que a página chama, a busca por cargo e mês e o histórico de remuneração de cada pessoa, com as rubricas | Subsídio ou cargo em comissão, 13º, férias, rescisão e o "jeton indenizatório" mensal (Lei 7.274/2021). Sem contracheque no mês = recebe de outro órgão. O portal novo põe no cargo de secretário também o servidor de carreira que o ocupa (o de Finanças). O abate-teto do contracheque (desde 18/12/2026) sai dos outros pagamentos |
| Campo Grande | SIG Transparência, "Consultar Remuneração dos Servidores": a pesquisa por cargo e mês, com o botão "Download JSON" | Só a remuneração bruta do mês. De jan a mai/2025 o cargo vem vazio na consulta: os dados começam em jun/2025 |
| Rio de Janeiro | "Consultar Remuneração do Servidor": a base mensal em CSV (`contrachequedoc.rio.gov.br/repositorio/ArquivoTCAAAAMM.csv`, ~21 MB) | Bruto por tipo de folha (normal, 13º, suplementos, rescisão) e abate-teto. O arquivo não diz o cargo: só entram o prefeito e o vice, pelo nome (eleitos de 2024) |

- **Vai para o bolso** = remuneração bruta da folha. Os acertos do mês da saída (acima do normal da pessoa, a partir
  de R$ 3 mil) ficam à parte e fora das médias. As prefeituras não publicam gastos por pessoa.
- **Pasta**: a folha diz o órgão de lotação, que nem sempre é a pasta. Siglas viram nomes por tabelas no código de
  cada cidade (conferidas nos sites das prefeituras e na imprensa); o que não se sabe fica como está. Em Fortaleza,
  os secretários regionais aparecem todos lotados na Secretaria de Governo (a Secretaria da Gestão Regional foi
  extinta em 2025): o site diz "secretário municipal, lotado na Secretaria Municipal de Governo".
- Vice que também é secretário (Recife, Fortaleza) aparece com um cargo só ("Vice-prefeito e secretário de ...").
- **Servidor de outro órgão** (o "cedido" de cada cidade, na tabela acima): fica fora das comparações, porque a Prefeitura
  paga só uma parte ou nada. O vínculo, o quadro ou a exceção da folha sozinhos não bastam: a marca só vale no mês em que o
  salário da folha fica abaixo de 95% da mediana dos outros secretários da cidade no mesmo mês, ou é zero
  (`comum.cedido_pago_a_menos`; até 12/2026, uma secretária de Salvador com o vínculo de outra esfera e o mesmo valor dos
  colegas ficava fora das comparações, ver /correcoes).
- Nada de CPF: quando a fonte traz o CPF mascarado, ele não é guardado.
- **Belo Horizonte** publica a folha nominal, mas o portal bloqueia acessos automáticos (WAF): não tentamos
  contornar. **João Pessoa** também (Incapsula). **Macapá**: a folha nominal fica num portal de
  terceiro (Portal CR2, feito em Bubble), sem arquivo para baixar; fica para depois.
- Saída: `site/dados/prefeituras.json`, que o site junta à lista de políticos (tipo `p`), com as notas de cada cidade.

## Deputados estaduais

Robôs em `coleta/assembleias/` (`python3 coletar.py assembleias`), um por Assembleia, no mesmo formato dos vereadores
das capitais (`vereadores/comum.montar`, com `id_prefixo` "est", `k` "e" e o cargo "Deputado/Deputada estadual"):
salário, verba com fornecedores, mês a mês desde jan/2025. Saída: `site/dados/assembleias.json` (como o
`camaras.json`, com `meta.estados` no lugar de `meta.cidades`; id `est-<código IBGE da UF>-<número>`).

| Estado | Fonte | O que entra |
|---|---|---|
| Minas Gerais | Dados abertos da ALMG (`dadosabertos.almg.gov.br/ws/`; o robots.txt pede que robôs não entrem, ver "Robôs e robots.txt"): deputados em exercício e que saíram, e a verba indenizatória de cada deputado e mês | Subsídio da lei (Lei 24.266/2022); verba indenizatória nota a nota (emitente, CNPJ, documento, valor reembolsado). Quem está no cargo: a situação na ALMG (em exercício; para quem saiu, a data da renúncia ou do fim da suplência). O site vai até o último mês em que 80% dos deputados já prestaram contas |
| Rio de Janeiro | DOCIGP, o portal da verba da Alerj (o robots.txt pede que robôs não entrem): o orçamento mensal de cada gabinete e os lançamentos publicados. Desde dez/2026 a página é feita de componentes Livewire, e o robô faz os pedidos que ela faz a cada clique (deputado, mês) e lê o HTML que volta; antes, a API `/api/v1`. A página "Quem são" do site da Alerj | Subsídio da lei (Lei 11.074/2025), desde fev/2025; lançamentos de débito um a um (centro de custo, fornecedor, CNPJ; o número do documento fiscal só nos lidos pela API antiga), sem o saldo que passa de mês, os créditos e a devolução do saldo. Quem recebe como pessoa física (diárias) fica como "PF". Quem está no cargo e o partido de hoje: a página "Quem são" (70); desde quando: os meses com orçamento (o mês com orçamento zero não conta). Para quem está em exercício, os meses depois do último publicado contam no cargo, com a verba como ainda não publicada (`va`), menos os meses em que um suplente do mesmo partido de 2022 tem orçamento depois de o titular parar de ter (`rj._ocupados`: Fabiani Vasconcellos na cadeira de Julio Rocha, de jul a set/2026); nenhum mês passa das 70 cadeiras (`rj._dentro_das_cadeiras`). O site vai até o último mês em que 80% dos gabinetes já foram publicados |
| São Paulo | Dados abertos da Alesp (www3.al.sp.gov.br desde dez/2026): `deputados.xml` e `despesas.xml` (todos os anos, ~210 MB, lido aos poucos) | Subsídio da lei (Leis 17.617/2023 e 18.384/2025); verba de gabinete por mês, tipo e fornecedor (a Alesp soma as notas do mesmo fornecedor no mês) |
| Bahia | Transparência da ALBA: a lista de deputados e a planilha mensal da verba (botão Excel) | Subsídio da lei (Lei 14.532/2023), desde fev/2025; verba indenizatória processo por processo, por categoria (o fornecedor só está na página de cada processo, ainda fora) |
| Pernambuco | Portal da Transparência da Alepe: a lista de dados abertos e o que a página usa (prestações da verba e as notas de cada uma) | Subsídio da lei (Lei 18.138/2023); verba indenizatória nota a nota (rubrica, CNPJ, empresa, valor). As notas chegam aos poucos (no máximo 400 prestações por vez) |
| Ceará | Portal da Transparência da Alece: CSV mensal da folha de pagamento (categoria "DEPUTADOS") e CSV mensal da VDP; atas das sessões do plenário (www.al.ce.gov.br/atas, abre de fora do Brasil) | Salário e 13º da folha (remuneração bruta menos abate-teto; sem descontos pessoais); Verba de Desempenho Parlamentar empenho por empenho, com credor e CNPJ. Quem esteve no cargo (desde 19/12/2026): os meses na folha, com os dias dos atos que as atas registram (`atas_atos.csv`: licença, prorrogação, volta do secretário, posse, nova posse, continuidade e saída do suplente, só com o nome parlamentar e as datas; `atas_lidas.csv`: número e data de cada ata lida, que não é lida de novo; toda semana, as listas do ano corrente e do anterior). O titular fica fora do início ao fim de cada licença (`ce.exercicio_pelas_atas`); a volta sem a licença nas atas lidas (desde 2023) quer dizer fora desde o fim da licença anterior ou desde a posse da legislatura (Lia Gomes, Zezinho Albuquerque e Moisés Braz, secretários até 01/04/2026; Osmar Baquit). O suplente fica nos meses da folha, com o dia da posse no primeiro e a véspera da volta do titular (ou da saída) no último (`ce.dias_dos_suplentes`); sem a posse nas atas, o primeiro mês começa no início da licença do titular que nenhum outro suplente ocupou naquele mês (`ce._inicios_sem_posse`, como em Goiás). A folha paga o titular licenciado (secretário, licença de saúde): o salário fica na página nos meses fora do cargo (`manter_pagos`, `pago_em_licenca`); a VDP também continua no nome dele e não conta como sinal de exercício. Com `historico_oficial` e `oc_por_dia`: nenhum dia acima das 46 cadeiras. O titular licenciado em todos os meses com dados fica com o último período no cargo, de antes, e uma observação (`obs`: Oriel Filho). Plano de queda: sem `atas_atos.csv`, ou com um nome das atas que não se acha na folha, o CE fica com a parte anterior em `assembleias.json` e o motivo vai para a situação (meta `_recusar`); sem parte anterior, os meses na folha, como antes. Pendente: o código do ano de 2027 na lista de atas (`ATAS_ANOS`; sem ele, as atas de 2027 não são lidas e o robô avisa). Hoje, a página de deputados da Alece (o licenciado continua na folha e a página o marca) |
| Paraíba | Portal da Transparência da ALPB: a planilha ODS dos eletivos da folha de cada mês | Subsídio da folha e a VIAP paga na folha (só o total do mês, sem fornecedores; as notas saem num arquivo por deputado). Jul/2025 sem planilha: vale o subsídio da lei. Quem está no cargo: a planilha do mês; quem recebeu só parte do subsídio no último mês, depois de um mês inteiro, saiu nesse mês |
| Rondônia | Portal da Transparência da ALE-RO: a página da verba indenizatória por gabinete e mês | Subsídio da lei (Lei 5.530/2023); verba nota a nota (prestador, CNPJ, classe), mais os reembolsos de saúde (só o valor). Quem esteve no cargo: os meses com prestação; hoje, a lista de deputados do site da ALE-RO (a lista de gabinetes da página da verba guarda o gabinete do suplente depois que o titular volta) |
| Goiás | Portal da Transparência da Alego: o que a página usa (meses publicados, deputados com prestação no mês e a prestação de cada um) | Subsídio da lei (Lei 17.253/2011, redação da Lei 21.780/2023); verba indenizatória nota a nota (valor indenizado, fornecedor, CNPJ). Quem esteve no cargo: deputados com prestação no mês; dentro desses meses, os dias pela página "Deputados fora do exercício" (desde 19/12/2026, `go.linha_do_tempo`: licenças sobrepostas acabam na volta do titular; licença sem retorno acaba quando os suplentes saem por "Retorno do Titular" e o número bate; o suplente sai no dia da volta do titular e conta desde o afastamento dele, porque a posse não aparece; leitura com problema = aviso e sem `historico_oficial`; página que falta = os meses da verba), e o subsídio da lei é proporcional a esses dias (na licença o pagamento depende do tipo). Hoje: a página "Deputados em Exercício" do site da Alego (que continua com os licenciados) menos quem tem afastamento em aberto pela mesma linha do tempo. O titular sem afastamento publicado conta como no cargo nos meses sem prestação |
| Santa Catarina | Portal da Transparência da Alesc: CSV anual dos gastos dos gabinetes; a lista de deputados do site da Alesc para quem está no cargo hoje (a do Portal da Transparência é a da folha do mês e traz também o titular licenciado que continua recebendo: o subsídio dele continua) | Subsídio da lei (Lei 18.642/2023); diárias, passagens, telefone, veículos, aluguel e reembolsos do gabinete (sem CNPJ; nas diárias e passagens, sem o nome da pessoa) |
| Mato Grosso do Sul | Portal da Transparência da Alems: CSV anual da CEAP | Subsídio da lei (Lei 6.016/2022); CEAP nota a nota, com CNPJ e comprovante. Sem lista de deputados aberta: quem está no cargo sai dos meses com notas. Partido: o da candidatura de 2026 no TSE |
| Tocantins | Portal da Transparência da Aleto: a pesquisa da Verba Indenizatória (CODAP), que devolve um PDF por deputado e mês | Subsídio da lei (Lei 4.073/2022); CODAP nota a nota (emitente, CNPJ, valor), lida do PDF. O PDF não tem a categoria: ela sai do nome do emitente (posto, hotel, escritório de advocacia...). O total do mês é o valor ressarcido do PDF. A folha tem hCaptcha e não entra. Quem está no cargo: a lista de deputados da página |
| Sergipe | Portal da Transparência da Alese: o PDF mensal da folha de pagamento e o PDF mensal do ressarcimento dos deputados | Rendimentos da folha (subsídio, "outras verbas", 13º, auxílio; sem descontos nem líquido); ressarcimento por deputado e categoria (sem fornecedor), no mês da competência; equipe do gabinete (pessoas lotadas e soma dos rendimentos, sem nomes). Quem está no cargo: quem está na folha. Ressarcimento: os meses depois da última competência publicada ficam fora da média (verba_ate); o deputado que ainda não tem uma das 3 últimas competências, quando outros já têm (pagamento atrasado), fica com o mês à espera (campo `ve`, fora da média), menos quem não teve competência nenhuma nos seus 6 últimos meses na folha antes delas (continua com R$ 0); o arquivo de um mês que repete as linhas de outro fica de fora e se baixa de novo a cada rodada, até mudar |
| Espírito Santo | Portal da Transparência da Ales (só abre do Brasil: entra na rodada do Brasil): o que a página das cotas parlamentares usa, por gabinete e mês | Subsídio da lei (Lei 11.766/2022), desde fev/2025; cota por rubrica (diárias, passagens, divulgação, consultorias, aluguel), sem fornecedor. Quem está no cargo: os meses em que a página tem a tabela do gabinete (o titular licenciado fica sem tabela) |
| Rio Grande do Sul | Portal da Transparência da ALRS (só abre do Brasil: entra na rodada do Brasil): o que as páginas "Gastos | Cotas", "Remuneração de Servidores e Parlamentares" e "Presenças em Plenário" usam | Folha de cada deputado (remuneração bruta e parcelas indenizatórias; sem descontos; o 13º e o terço de férias vêm zerados para todos, também em dezembro), pela busca do nome completo do TSE (Sérgio Peres e Zé Nunes não aparecem na consulta: ficam com o subsídio da lei), nas linhas de deputado, de Presidente da ALRS (com a parcela indenizatória de metade do subsídio) e de exonerado (o mês da saída do suplente); o mês com mais de uma linha soma todas (`rs.linha_da_folha`: o suplente exonerado e nomeado de novo no mesmo mês); cota por gabinete, mês e rubrica (sem fornecedor). Quem está no cargo (desde 19/12/2026): os meses nas Presenças em Plenário (`presencas.csv`: por deputado e mês, as sessões em cada situação, sem o dia; lidas uma vez, depois só o mês novo, e o mês lido antes do dia 10 do seguinte é lido de novo uma vez), com o recesso pelo mês anterior (`rs.meses_pelas_presencas`). A folha paga também o titular licenciado (secretário de Estado): o salário fica na página nos meses fora do cargo (`manter_pagos`, `pago_em_licenca`). O mês em que a folha pagou o equivalente a até 2 dias (o suplente de uma sessão) fica no total e fora das médias por mês (`fora_da_media` na montagem: o mês sai de `mg` e `mc`, e o valor vai em `gf`, `cf` e `catsf`, que o site desconta antes de dividir). Sem `historico_oficial`: o mês em que o titular sai e volta, ou o suplente fica uma sessão, soma os dois (56 em 5 meses; aviso da 7b). Plano de queda: sem as presenças, ou com nome que não se acha, o RS fica com a parte anterior em `assembleias.json` e o motivo vai para a situação (meta `_recusar`, `vereadores.comum.trava_cadeiras`); sem parte anterior, os meses na folha, como antes. Cota: a lista de gabinetes de cada mês não mostra o gabinete de 9 titulares (em 12/2026); os meses deles no cargo ficam fora da média da verba e vão no campo `vn` da pessoa (`verba_listada` na montagem), para o site dizer "não publicados", e não R$ 0. Quem está na lista e não gastou continua com R$ 0. Hoje, a lista de deputados do site da ALRS |
| Amapá | Portal da Transparência da Alap (só abre do Brasil: entra na rodada do Brasil): o que as páginas da CEAP e da consulta remuneratória de deputados usam | Folha de cada deputado (subsídio, GFE, auxílio-alimentação; sem descontos); CEAP por gabinete e mês, nota a nota (CNPJ, empresa, nota, valor). Quem está no cargo: os gabinetes da CEAP do mês (e, para quem não tem gabinete, os meses na folha); hoje, a lista de parlamentares da página inicial da Alap |
| Distrito Federal | Dados abertos da CLDF (CKAN; só abre do Brasil: entra na rodada do Brasil): o CSV mensal do quadro demonstrativo de pessoal; o quadro mensal consolidado da verba indenizatória (PDF) | Folha de cada deputado (subsídio, 13º, auxílios, acertos; sem descontos); verba por deputado, mês e categoria (sem fornecedor); equipe do gabinete (pessoas lotadas no gabinete e a soma dos rendimentos, sem nomes). Quem está no cargo: quem está na folha do mês. Fev/2026: o arquivo publicado é cópia do de jun/2025, e vale o subsídio da lei (Decreto Legislativo 2.383/2022) |
| Amazonas | Portal da Transparência da Aleam (só abre do Brasil: entra na rodada do Brasil): o CSV do botão "Exportar para CSV" da página da cota parlamentar, por deputado e mês | Subsídio da lei (Lei 4.729/2018, ratificado pela Lei 8.161/2026); CEAP nota a nota (beneficiário, CNPJ, verba, valor reembolsado). A consulta de vencimentos nominal não devolve resultado. Quem está no cargo: os meses com resumo da CEAP |
| Maranhão | Portal da Transparência da Alema (só abre do Brasil: entra na rodada do Brasil): a consulta de verbas por competência e a página de cada deputado no mês | Subsídio da lei (Lei 11.876/2023); CEAP por deputado, mês e inciso (sem fornecedor), pelo valor ressarcido (o que passa dos limites aparece à parte). Quem está no cargo: os meses em que o deputado aparece na consulta; hoje, a página de deputados do site da Alema, sem os licenciados. O site vai até o último mês em que 80% dos deputados já prestaram contas |
| Paraná | Portal da Transparência da Alep: o que as páginas "Parlamentares" e "Comissionados" usam e a exportação da "Consulta de despesa" (pagamentos do SIAFIC) | Folha de cada deputado (subsídio, 1/3 de férias, vantagens transitórias, benefícios, menos o redutor; sem descontos); verba de ressarcimento pelos pagamentos ao próprio deputado, por natureza e mês do pagamento (sem fornecedor: as notas estão na consulta com reCAPTCHA, que não é lida); equipe: comissionados lotados em cada gabinete (sem custo). Quem está no cargo: os gabinetes com comissionados no mês (o titular licenciado continua na folha). Coleta parada desde 16/12/2026 (o portal responde 403 ao robô desde novembro): o site fica com os dados até set/2026 |
| Rio Grande do Norte | Lista de deputados do sistema legislativo da ALRN (Transparência Legislativa) e a página de deputados | Subsídio da lei (Lei 11.315/2022). Verba e folha não entram: a API do Portal da Transparência exige autenticação e não é usada. Quem está no cargo: a lista atual (24), desde jan/2025; partido: a filiação em vigor na ALRN |
| Piauí | Portal da Transparência da Alepi: as consultas da verba indenizatória e da remuneração | Folha de cada deputado pela busca do nome (subsídio, gratificação, férias, 13º; sem previdência e IR); verba indenizatória nota a nota, por subcota (o fornecedor só está no PDF de cada nota). Quem está no cargo: os meses com notas da verba (o licenciado continua na folha), com os dias de cada afastamento e retorno que a Alepi registra na observação de cada mandato no SAPL (desde 19/12/2026; `mandatos_sapl.csv`, `pi.exercicio_sapl`: o texto é escrito à mão, e duas datas trocadas estão corrigidas em `_SAPL_CORRIGIR` pela linha do outro mandato da mesma troca; nenhum mês é acrescentado, e o mês sem verba nem dia em exercício sai); hoje, os parlamentares "ativos" da legislatura no SAPL da Alepi (a API aberta, `sapl.al.pi.leg.br/api/`). O site vai até o último mês com a verba de 80% dos deputados |
| Pará | Portal da Transparência da Alepa: o JSON do painel da verba indenizatória e o que as páginas "Remuneração de Pessoal", "Relação de Pessoal" e "Verba de Gabinete" usam | Folha de cada deputado pela matrícula (remuneração, férias, 13º adiantado, pecúnia, menos o redutor; sem descontos); verba indenizatória e indenização de transporte por mês (sem fornecedor; o imposto retido volta para o valor do auxílio); equipe: assessores e total pago por gabinete, desde abr/2026. Quem está no cargo: os meses com verba ou gabinete (o licenciado continua na folha) |
| Acre | Portal da Transparência da Aleac: a lista de servidores (cargo "Deputado estadual"); a página Deputados do site da Aleac | Subsídio da lei (Lei 4.136/2023), proporcional aos dias no cargo. A consulta da folha não traz valores e a verba não é publicada por deputado. Quem está no cargo: admissão e exoneração na lista de servidores (a lista não mostra licenças: até 09/03/2026, 25 deputados para 24 vagas) |
| Alagoas | Portal da Transparência da ALE-AL (só abre do Brasil: entra na rodada do Brasil): a relação nominal da folha, letra por letra, e o detalhe de cada deputado | Folha de cada deputado (subsídio, vantagens, indenizações e vantagens eventuais, menos o abate-teto; sem descontos). A VIAP sai em formulário escaneado, com o total corrigido à mão, e fica de fora. Quem está no cargo: quem está na folha do mês com subsídio (em ago e set/2026, 28 subsídios para 27 cadeiras; a ALE-AL não publica a lista de quem está em exercício, e o sistema legislativo marca como ativos também deputados que já saíram) |
| Roraima | Portal da Transparência da ALE-RR: o que as páginas da verba indenizatória e de gestão de pessoal usam (arquivos por pasta) | Folha (total de proventos e 13º) de jan a set/2025; depois, o subsídio da lei (Lei 1.789/2023). Verba por deputado e item desde set/2025 (sem fornecedor; o que passou da cota entra negativo). Equipe: pessoas no setor "GAB DEP" de cada mês (sem custo): comissionados, cedidos por outros órgãos e o gabinete regional (em ago/2026, 1.918 pessoas nos 25 gabinetes, mediana de 80; é o que a planilha de servidores mostra). Quem está no cargo: a folha e os meses com a verba |
| Mato Grosso | Portal da Transparência da ALMT (Elotech): o que a página de servidores usa | Folha de cada deputado (subsídio, auxílio saúde, 13º; sem descontos); equipe lotada no gabinete ("GAB DEP"), com a soma dos vencimentos. Verba não publicada por deputado. Quem está no cargo: admissão e exoneração de cada matrícula, sem os meses sem subsídio (o titular licenciado) |

- Nome civil, gênero e eleito/suplente: arquivo de candidatos de 2022 do TSE (`consulta_cand_2022.zip`, ~4 MB, no
  cache). O nome parlamentar é casado com o nome de urna (igual, compatível ou, por último, o único eleito com as
  mesmas palavras, sem títulos como "Dr." ou "Cel.").
- As 27 Assembleias têm robô desde 02/10/2026. O que cada uma publica (verba, folha, equipe, subsídio, barreiras) está
  em `dados/referencia/assembleias.json`; onde falta uma parte, o motivo está na tabela acima. Sem folha aberta, vale o
  subsídio da lei (como em SP e MG); a verba não entra em 4 (RN, AC, AL e MT).
- Deputado licenciado (secretário de Estado, por exemplo) costuma continuar na folha da Assembleia (PR, PI, PA, CE, SC):
  estar na folha não é estar no cargo, e o robô usa outro sinal (gabinete com comissionados, notas da verba).
- Quem está no cargo hoje: onde a Assembleia publica no próprio site a lista de quem está em exercício (CE, SC, RO, RS,
  AP, GO, MA e PI, estas duas desde 18/12/2026, quando o site mostrava 44 no cargo para 42 cadeiras no MA e 32 para 30
  no PI), ela decide (`em_exercicio.csv` na pasta do estado, refeito a cada coleta; `assembleias/comum.aplicar_hoje`).
  A folha e a verba continuam dizendo desde quando e quanto. Fora da lista: o período fecha no último mês com dados (ou
  na data que a Assembleia publica, em GO); se a pessoa continua recebendo (o licenciado na folha do CE e de SC), o
  período segue e só o "no cargo" muda (`fora_hoje`). Na lista e sem dados nos últimos meses: continua no cargo.
  Lista velha não decide (`comum.ler_em_exercicio`, desde 18/12/2026): com mais de 60 dias desde a leitura (o robô não
  grava quando o portal não abre) ou lida antes do começo da legislatura em curso (01/02/2027 nas Assembleias; 01/01 nas
  Câmaras que usam a mesma lista), vale a folha e a verba, e a conferência trata o lugar como sem lista oficial.
- CPF solto em texto (nome de fornecedor MEI, histórico do pagamento) sai no fim de cada coleta, com erro ou não, e de
  novo no começo da montagem do site (`vereadores/comum.limpar_cpfs` e `limpar_pastas`, também para as capitais). Na rodada do
  GitHub, `coletar.py limpar` a repete em todas essas pastas antes da conferência, antes do `git add` e antes de cada envio,
  também para os arquivos de uma etapa interrompida. Se falhar, nada é enviado. Sai o CPF com ou sem pontos, depois de hífen, barra ou parêntese, com
  sufixo ("/2026"), e separado por espaços ou tabulações (este, só com os dígitos verificadores certos). No número do
  documento (nota, recibo, boleto), sai todo número de 11 algarismos com os dígitos verificadores de um CPF, mesmo na nota
  de uma empresa. É uma escolha consciente (decisão do Jean-François, 04/10/2026): privacidade primeiro. Cerca de 1 em
  11 números de 11 algarismos tem os dígitos de um CPF por acaso, e o número de uma nota pode sair junto; os valores
  não mudam. No nome do fornecedor, sai também o começo de um CPF (9 algarismos soltos), o CPF sem o zero da frente e o
  número com um algarismo a mais ou a menos que um CPF, também com pontos, hífen, barra ou espaços no meio
  (`comum.sem_numero_de_cpf`); o CNPJ fica, escrito de qualquer jeito, e a data ou o número com o ano também. No texto livre
  e no número do documento, sai o número de 9 a 12 algarismos logo depois do rótulo "CPF", junto com o rótulo.
- Fornecedor pessoa física (capitais e Assembleias): no lugar do CPF fica a marca "PF", sem nenhum algarismo
  (`vereadores/comum.mascarar`), e o site mostra "Pessoa física", nunca o nome. Sem documento nenhum, o nome só aparece se
  for de empresa ou de órgão público (`comum.parece_empresa`: Ltda, S/A, Eireli, posto, hotel, prefeitura...); com CNPJ
  (12 a 15 algarismos), aparece. Só os 8 maiores tipos e fornecedores de cada período entram na lista de nomes de
  camaras.json e assembleias.json. A conferência confere que nenhum nome de fornecedor pessoa física das fontes está
  nesses arquivos (`conferir._fornecedores_pessoa_no_site`), e `coleta/testes_fontes.py` testa a regra. De 01/10 a
  08/10/2026 a marca não existia e o nome aparecia (correção registrada).
- No site, o deputado estadual é o tipo `a` (Assembleia): o `app.js` e o `gerar.mjs` trocam o `k` "e" do arquivo, que no
  site é o governo federal. A página de cada um é a mesma do vereador (salário, verba do gabinete mês a mês, para onde
  foi o dinheiro, equipe onde a Assembleia publica, as notas e as fontes de `meta.estados[uf]`), e ele só se compara com
  os colegas da mesma Assembleia. O endereço é o do `site/dados/enderecos.json`; enquanto não houver nome lá, o próprio
  id (`/est-35-300607`), com página pronta para o Google e o WhatsApp. Quando o nome entrar, o id vai para `antigos`
  (vira redirecionamento), para os links já compartilhados continuarem valendo. A página do estado
  (`/governador/sp#assembleia`) tem a seção "Assembleia Legislativa": o salário, o custo típico, a verba usada, o
  último mês com dados, a lista de quem está no cargo e de quem saiu, como a Assembleia publica, e o ranking dos
  deputados do estado; estado ainda sem os dados mostra só o aviso e o link para o Índice. Na busca, no ranking
  ("Deputados estaduais", um estado de cada vez), no guia, em "Ver por estado" e nos números da abertura, também.
  Partido em branco na fonte (MS e outros, onde vem da candidatura de 2026) aparece só com a sigla do estado, sem
  "sem partido".
- Fotos: primeiro a foto da candidatura de 2022 no TSE (Portal de Dados Abertos do TSE, licença Creative Commons Atribuição,
  `foto_cand2022_<UF>_div.zip`, lido por pedaços: só as fotos que faltam), quando o nome civil do deputado é exatamente o de
  um eleito ou suplente da UF; depois, para quem sobrar, o Wikimedia Commons, pelas mesmas regras do governo federal (no
  máximo 40 buscas por vez).

## Governadores

Robô `coleta/governadores.py` (`python3 coletar.py governadores`). Não há fonte nacional: o salário (subsídio) do
governador e do vice é fixado por lei em cada estado, e cada Estado publica a folha do seu jeito. A base é um arquivo
mantido à mão, `dados/governadores/governadores.json`, montado estado por estado, com o link de cada valor:

- `subsidio`: uma linha por valor (cargo `gov`, `vice` ou `sec`, mês em que passou a valer, ou o dia, `"2027-01-06"`,
  quando a lei vale a partir do meio do mês: até a véspera, o site mostra o valor anterior; valor bruto, norma,
  link e **confiança**: `lei`, `folha` = conferido na folha do Estado, `tabela` = tabela oficial de remuneração,
  `calculado` = conta nossa a partir da lei, `imprensa` = só a imprensa).
  No site (`fonteImprensa` no `app.js`), valor com confiança `imprensa` mostra a fonte como "notícia (veículo); a norma,
  Lei nº X/AAAA, não foi localizada", com o link da notícia, na página do governador (bloco "De onde vem o valor", nota
  do vice e dos secretários e tabela do histórico). O veículo vem do endereço do link (`VEICULOS` no `app.js`; o que não
  está lá aparece pelo endereço) e a norma, do campo `norma` ("Lei nº 2.799, de 30/12/2022" vira "Lei nº 2.799/2022").
  Link de órgão público (`.gov.br`, `.leg.br`, `.jus.br`) não é notícia: fica o texto da fonte como está.
- `ocupantes`: quem foi governador, vice ou governador em exercício desde 2023, com datas, partido e observações
  (em 2026, 11 governadores deixaram o cargo para disputar a eleição; o Rio, Roraima e Alagoas têm governadores interinos).
  Observação (`obs`) no presente leva também `obs_depois`, a versão no passado, que vale desde o dia da saída (`ate`).
  `fonte` é o link da fonte oficial da troca (ato no Diário Oficial ou notícia do órgão). `ate_so_mes` faz o site mostrar a saída só
  com o mês, quando nenhuma fonte oficial dá o dia (o vice de Alagoas, que renunciou em outubro de 2026:
  o `ate` fica, porque a montagem precisa de uma data, e vem da folha, que paga só parte de outubro).
- `folha`: se a folha nominal do Estado abriu para o nosso robô (`aberta`, `painel` Power BI, `token`, `bloqueada`,
  `suspensa` pelo período eleitoral) e o que ela mostrou; `recebe`: quem recebe outra coisa no lugar do subsídio
  (a governadora de Pernambuco recebe como procuradora do Estado) ou de quem não sabemos o que recebe (`incerto`: o
  presidente da Assembleia de Alagoas, no exercício do cargo de governador sem a titularidade; sai do site quando a folha
  do Estado paga à pessoa, como governador, de um mês a partir do `desde`, pelo menos 90% do subsídio proporcional aos dias no
  exercício naquele mês, contando o salário onde a folha o separa; abaixo disso, o aviso fica e o log pede para conferir). Com `incerto`, o site não diz nem
  sugere que a pessoa recebe o valor do cargo (página do estado, página da pessoa, imagem e texto de compartilhar). Em
  "Quem governou", a saída de que só se sabe o mês (`am`) sai sem o dia, e a fonte oficial da troca (`u`, quando há) sai com o link "Fonte oficial".
- `notas`: o que precisa ser explicado.

O robô confere o arquivo (27 estados, um governador no cargo por estado, valores e datas plausíveis, link em cada
valor; se algo estiver errado, a etapa falha), escolhe o valor em vigor e gera `site/dados/governadores.json`.
As fotos do governador e do vice vêm da candidatura de 2022 no TSE (Portal de Dados Abertos do TSE, licença Creative
Commons Atribuição; nome civil ou de urna exato, entre os candidatos a governador, vice, senador e deputado da UF) ou,
sem ela, do Wikimedia Commons (licença livre, com crédito).

**Para atualizar**: quando sair uma lei nova, acrescente uma linha em `subsidio`; quando mudar o governador, feche a
linha dele em `ocupantes` (`ate`) e abra outra (com `folha_nome`, o nome como aparece na folha, nos estados em que a
busca é pelo nome). O "desde" de cada linha é o da norma, mesmo antes de 2025; a lei que só prorroga o valor entra como
linha nova, e o site mostra como começo o "desde" da primeira linha com o mesmo valor (na tabela "O salário ao longo do
tempo", a linha nova sai com "mantém o valor"). Quando as normas lidas não mostram desde quando o valor vale, o arquivo
marca a linha (6º elemento de `v`, `vv` e `vs`; 7º de `h`), e o site não escreve "desde" em lugar nenhum: na tabela do
tempo, sai "não confirmado".

**Troca já marcada (a posse de 06/01/2027, EC 111/2021)**: quem está no cargo é decidido pela data (`de` conta, `ate`
não: no dia da troca, o cargo já é de quem entra), e a data é a de Brasília (`util.hoje_brasil()`), não a da máquina: o
GitHub Actions roda em UTC, e entre 0h e 3h de 06/01 (UTC) ainda é 05/01 no Brasil. Os eleitos em 2026 já estão em `ocupantes`, com `de` 2027-01-06, e
quem sai, com `ate` 2027-01-06; quem segue no cargo (reeleito, ou eleito depois de assumir em 2026) tem uma linha até a
posse e outra depois, com o mesmo id (a folha estadual lê as duas como uma só). Até a posse, `site/dados/governadores.json`
traz quem está no cargo hoje em `gov`, `vice`, `v` e `oc` (com `ate` vazio para quem ainda não saiu) e os eleitos no bloco
`el`: `de`, `gov`, `vice`, `v`, `vv` e `vs` do dia da posse e `oc` como fica no dia da posse (`oc` é o começo de
`el.oc`, e os índices de `m` valem para os dois), mais `notas` e `recebe` como ficam nesse dia. Quem entra não herda o
que é de quem sai: nota no presente sobre quem está no cargo ("governa em exercício", "o cargo de vice está vago", "o
governador tem um segundo vínculo") tem prazo (`{"texto", "ate"}`, com a versão no passado em `{"texto", "de"}` no dia da
troca) ou fica presa à pessoa (`{"texto", "ocupante"}`, que vale enquanto ela está no cargo), e solta fica só a nota que
vale para o cargo, como o valor da lei (`coleta/testes_posse.py` confere por frase); `recebe` (quem recebe por outro órgão ou cargo) só vale para a pessoa de
`recebe.ocupante`, no tempo seguido no cargo em que isso foi visto (`desde` ou `mes`); e `e.ot` (RJ) é só da pessoa de
`ot.id`, com `ot.ate` e a nota no passado depois da saída. Os eleitos já têm endereço em `enderecos.json`. Foto: a da candidatura
de 2022 no TSE ou a do Commons; só quem não tem nenhuma foto livre (nem pela outra página) fica com a da candidatura de
2026 no TSE (decisão de 18/12/2026; só a foto). Na folha, o mês da posse vem marcado quando o pago fica abaixo de 95% do
subsídio (`e` para quem entra no dia 6, `s` para quem sai) e fica fora das médias. Para testar o site num dia
escolhido: `python3 -m coleta.governadores 2027-01-06 PASTA` grava em PASTA o arquivo como a rodada desse dia o geraria,
para o build de teste (`GERAR_DADOS=PASTA GERAR_SAIDA=OUTRA node publicacao/gerar.mjs`). A lista dos eleitos, com a
fonte, está em `dados/governadores/eleitos_2026.csv`, e o levantamento da troca, em `dados/referencia/posse-2027.md`.

A troca é pela data, sem esperar a notícia da posse. Se uma posse atrasar ou não acontecer, `python3 rotina/segurar_posse.py UF
sem-data` (ou `UF AAAA-MM-DD`, com o dia novo) põe só aquele estado como na véspera, nos três arquivos de dados, e guarda o
planejado em `posse_segurada`; `UF 2027-01-06` desfaz. Os testes da posse conferem o planejado (`governadores.como_planejado`), e a
tarefa de 06/01 aceita o estado segurado com o nome de quem está no cargo. Só o comando segura um estado: nenhuma
etapa da coleta grava `posse_segurada` (há teste). Dois casos de `rotina/testes_posse_2027.py` fazem o build de 06/01 com um e com três
estados segurados, com o Node; no GitHub, só o ensaio os roda.

No site, a página do estado (`/governador/sp`, `secGovernador` no `site/app.js`) começa pelo governador: o salário, de
onde vem o valor e a comparação com os outros 26 (a posição, a mediana e um gráfico em que cada ponto é um estado; tocar
num ponto abre aquele estado). Depois vêm o vice e o secretário de Estado, num bloco próprio (o salário deles sai da
mesma lei e a folha traz os dois, mas a página é do governador), o mês a mês da folha (governador ou vice), a história
dos valores, a Assembleia Legislativa e, no fim, a lista dos 27 governadores.

Cada governador e vice desde 2023 tem também a sua página (`/tarcisio-de-freitas`, pelo endereço de
`site/dados/enderecos.json`; quem foi vice e virou governador tem uma página só), no formato das da Prefeitura: o que
vai para o bolso, mês a mês, desde jan/2025. O `publicacao/gerar.mjs` monta essas pessoas (`pessoasGovernadores`, com
`k: "g"`) a partir de `e.oc` e `e.m`: onde a folha do Estado abre, o que ela pagou (o salário é o recebido menos o 13º,
as férias, os auxílios e os outros pagamentos; onde a folha não separa as partes, o mês fica num item só); o mês da
saída, com os acertos, fica fora das médias e do mês a mês, como na página do estado. No Amapá, em Mato Grosso e no
Tocantins (sem folha), é o salário oficial do cargo (`e.h`) pelos dias no cargo, marcado como "não é o que foi pago" e
fora das comparações. No mês partido (a posse, a saída), o valor conta só os dias no cargo e o mês entra no divisor com a
mesma parte: o "por mês" é o subsídio. Quando o subsídio muda dentro do período (mais de R$ 1; `per[k].vs`), o site diz que é a
média dos subsídios. A posição compara com os outros governadores (ou vices) no mesmo período; quem teve os dois
cargos num ano fica fora da comparação daquele ano. Quem governa em exercício sem aparecer na folha (Ricardo Couto, no
Rio, pago pelo Tribunal de Justiça) tem a página com as notas do estado e sem valores. Na página do estado, o nome do
governador, do vice e de quem governou desde 2023 leva à página de cada um.
Mês sem dado (`mf.sd` do estado, `[[aaaamm, motivo]]`): a tabela e o gráfico guardam o lugar dele, vazio, com "sem dado" e o motivo, na
página do estado (só se alguém ocupava o cargo da aba no mês) e na de quem estava no cargo nele; quem já tinha saído, com o mês
vizinho na folha, fica só com a frase do motivo. Médias, totais e posições não mudam no site.

### Governadores mês a mês (folhas dos estados)

Robôs em `coleta/folhas_estaduais/`, um por estado, rodados pela etapa `governadores`: o que o governador, o vice e
quem governou interinamente receberam em cada mês desde jan/2025, pela folha de pagamento com o nome de cada servidor.
Cada estado grava `dados/governadores/folha/<uf>.csv` (vai para o Git; só os meses que faltam e os últimos de novo). O mês
cujo arquivo traz no cargo quem não o ocupava no mês, com o subsídio inteiro de uma lei que não vigorava, não entra e é
pedido de novo na rodada seguinte (`comum.sem_mes_trocado`; Minas, abril de 2026); cada um desses sinais sozinho entra, com
aviso na situação da fonte. O motivo do mês recusado fica em `dados/governadores/folha/meses_recusados.json`, e o site o
mostra no mês sem dado (`mf.sd` em `site/dados/governadores.json`, só para o mês que falta no meio da folha); quando o mês
entra, sai de lá sozinho. Nos estados em que o cargo tem um valor só na nossa lista de leis (`subsidio` em
`dados/governadores/governadores.json`: AM, BA, DF, MA, PA, PR, RJ, RN, RO, RR, RS, SC e o vice do PI), a recusa não dispara:
um arquivo antigo dá só o aviso "fora do período".

| UF | Fonte | Como |
|---|---|---|
| AC | Portal de Transparência, "Servidores" | Busca pelo nome e detalhamento de cada folha (normal, adiantamento do 13º, rescisão), com as rubricas |
| DF | Portal da Transparência do DF | API por nome e mês (subsídio, benefícios, verbas eventuais, reposições) |
| ES | Dados abertos, "Portal da Transparência - Pessoal" | CSV mensal de 85-195 MB, uma linha por rubrica, lido aos poucos |
| MG | Dados abertos, "Remuneração dos servidores ativos" | CSV mensal de ~130 MB (dois leiautes), com 13º, férias, jetons e abate-teto |
| PB | Dados abertos (API api.dados.pb.gov.br; até nov/2026, api.dadosabertos.codata.pb.gov.br) | Por órgão e mês: parte fixa e parte variável |
| PE | Dados abertos, "Remuneração de servidores" | CSV mensal; a governadora é achada pelo nome (recebe como procuradora) |
| PR | Portal da Transparência, "Remuneração" | Busca pelo nome e página de detalhes (20 meses; o robots.txt pede que robôs não entrem) |
| RO | API do Portal da Transparência | Por cargo e mês, com as rubricas; o 13º numa folha à parte |
| RR | API do Portal da Transparência | Por nome e mês, com os lançamentos. Em 02 e 03/10/2026 a API respondeu 504 por mais de um dia (a coleta falhou; o site manteve o último dado); voltou no dia 03 |
| SC | Dados abertos, "Remuneração dos servidores" | CSV mensal só com o bruto; o Estado só mantém os meses recentes |
| SP | Portal da Transparência, "Remuneração" | Arquivo do mês e série histórica (.rar, lida com `libarchive-c`) |

- Guardamos só o que a pessoa recebe (salário, 13º, férias, auxílios, outros, bruto) e o abate-teto. Nada de CPF
  (nem mascarado) e nada de descontos pessoais.
- No site: recebido = bruto menos o abate-teto. Quando dezembro traz o 13º inteiro e o adiantamento já foi pago no
  meio do ano, o adiantamento sai de dezembro (senão o 13º conta duas vezes). O mês da saída, com os acertos (férias
  não tiradas, 13º proporcional), é marcado e fica fora da média.
- Nos outros 16 estados, a folha nominal não abriu para o robô (bloqueio, painel Power BI, chave de acesso, portal
  fora do ar no período eleitoral).

### Governador em exercício pago pelo órgão de origem (`coleta/governadores_tribunal.py`)

No Rio de Janeiro, desde 23/03/2026 o governador em exercício é o presidente do Tribunal de Justiça, Ricardo Couto de
Castro, que continua recebendo pelo Tribunal, onde é desembargador, e não o subsídio de governador. O que ele recebe
vem da folha do TJ-RJ copiada pelo [DadosJusBr](https://dadosjusbr.org) (licença CC BY 4.0, a planilha que o tribunal
manda ao Painel de Remuneração dos Magistrados do CNJ), com o mesmo leitor e as mesmas partes do Judiciário (descontos
nunca; diárias à parte). Só os meses no governo: `dados/governadores/outro_orgao/rj.csv` e, no site, `e.ot` do estado
em `governadores.json` (com a fonte de cada mês e os meses que faltam no DadosJusBr: mar/2026). A folha do Estado do Rio
segue congelada até mar/2026 (Cláudio Castro). Roda na etapa `governadores`, no GitHub.

No site (`otDe` e `blocoTJ`, no `app.js`; `gerar.mjs` para o texto da página pronta): a página do estado e a da pessoa (Ricardo Couto)
mostram o bloco "Recebe pelo Tribunal de Justiça, onde é desembargador", com um cartão por mês no governo (abr a ago/2026): o
recebido bruto em destaque, as parcelas que tiveram valor (subsídio, vantagens, 13º, férias, indenizações), as diárias à parte
(fora do recebido), o link do pacote do DadosJusBr de cada mês, o crédito (CC BY 4.0) e os meses sem a folha do tribunal. Regras:
nunca chamar isso de "salário de governador" e não pôr esse valor no lugar do subsídio da lei (`e.v`, R$ 21.868,14, que ele não
recebe: continua na comparação entre os 27 estados, rotulado "Subsídio do cargo de governador" e com a frase de que o governador
em exercício não o recebe; o "ganha mais que X%" some nesse caso). Na página dele não há "Nenhum pagamento na folha" nem "Folha até
mar/2026" (ele não está na folha do Estado): o topo diz que não recebe o subsídio e o que recebeu no último mês. Os meses de Cláudio
Castro continuam vindo da folha do Estado. O teste confere o texto, que o recebido é a soma das partes (sem as diárias) e que
outro estado não tem o bloco.

### Viagens dos governadores e vices (`coleta/viagens_governadores/`)

Os "gastos do cargo" dos governadores, como nos ministros: as viagens a serviço (diárias e passagens), onde o Estado
publica por pessoa. O levantamento dos 27 estados está em `dados/referencia/viagens_governadores.json`; os robôs
começam pelos que publicam com o nome, em formato aberto. Cada um grava `dados/governadores/viagens/<uf>.csv` (vai para
o Git), uma linha por viagem: datas, nome e cargo como a fonte escreve, destino, diárias, passagens, outros, devoluções e
a fonte. Nada de CPF (as respostas que o trazem mascarado não são lidas nesse campo) nem o texto livre do motivo.
Se a fonte trouxer bem menos viagens do que já estava gravado (nenhuma, ou menos de 90%), ou, em MG, o arquivo de
favorecidos vier sem os nomes, a coleta falha e o arquivo e o mês lido ficam como estavam (`comum.gravar`).

| Estado | Fonte | O que entra |
|---|---|---|
| AM | Portal da Transparência, "Diárias e Passagens" (o serviço do SCDP que a página usa, por órgão e mês; só abre do Brasil) | Diárias e passagens por solicitação; voos da Casa Militar aparecem com valor zero (o custo do avião oficial não é publicado) |
| BA | Portal da Transparência, Painel de Diárias (Power BI, com a chave anônima da página, como a folha) | Diárias por diária (destino, datas, valor da ordem bancária); a pessoa é achada pelo cargo ("Governador", "Vice Governador"), sem pedir as colunas de nome e CPF. Em 2025 não há diária com esses cargos; o painel não tem passagens |
| DF | Portal da Transparência, API do próprio portal (`/api/despesa/nota-empenho` pelo nome do credor, `/descricao` e `/nota-empenho/ordem-bancaria`) | Diárias por empenho, valor pago das ordens bancárias; destino e datas saem da descrição do empenho (só eles; sem data, vale a do empenho); as passagens são empenhadas a agências, sem o nome do passageiro. O painel "Detalhamento de Diárias" (Power BI publicado na web) responde 403 a robôs e não é usado |
| ES | Dados abertos, "Portal da Transparência - Pessoal - Diárias" (CKAN; um CSV de ~290 MB por ano) | Diárias por empenho, valor pago; as datas saem do histórico do empenho (só as datas; sem data, vale a do empenho); destino vazio (as colunas de destino vêm vazias); sem passagens |
| MG | Dados abertos, conjunto "viagens" (CKAN; trechos do SCDP, ~42 MB) | Diárias e passagens por documento de viagem, somando os trechos; trechos aéreos sem valor de passagem são, em geral, no avião oficial |
| PB | API de dados abertos, `/remuneracao/diarias` (só do Brasil) | Diárias por empenho, valor pago; as passagens são empenhadas a agências, sem o nome do passageiro |
| RS | Portal da Transparência, "Viagens do Governador" (Power BI, com a chave anônima da página) | Passagens aéreas e seguro-viagem bilhete por bilhete, pelo cargo ("Governador", "Vice-Governador"); juntados em viagens da saída até a volta a Porto Alegre (ou até 20 dias sem bilhete, ou um novo bilhete saindo de Porto Alegre); despesas de viagem do governador (alimentação, hospedagem, só desde set/2026) em "outros", na viagem de avião que cobre a data ou em viagens por terra de dias seguidos |
| SE | Portal da Transparência, relatório de diárias (Casa Civil e Gabinete do Vice; só do Brasil) | Diárias por viagem, valor pago; as passagens não são publicadas por pessoa |
| SP | Portal da Transparência, gastos individualizados com diárias e passagens aéreas | Diárias e passagens item por item; os itens da mesma pessoa no mesmo dia são uma viagem; seguro-viagem em "outros" |

- No site (`site/dados/governadores.json`), em cada estado com robô: `e.vg = [[aaaamm, índice em e.oc, diárias,
  passagens, outros, devoluções, número de viagens], ...]` e `e.vgf = {"u", "nota", "desde", "ate"}`. O mês é o do
  início da viagem; a viagem é da pessoa no cargo que ela ocupava naquele dia (quem foi vice e depois governador tem as
  duas partes). `ate` é o último mês lido na última coleta que deu certo (`dados/governadores/viagens/lidos.json`). Uma
  consulta de mês já lido que não responde fica com a leitura anterior (`comum.obter`, com aviso na situação); se ela cobre
  o último mês fechado (a consulta por mês, ou a do ano corrente em SP e no DF), o `ate` não avança (até 24/12/2026, com a
  API parada, a coleta "dava certo" com as leituras antigas e o site dizia que leu até o mês novo). 403 e conexão cortada
  ou recusada não se repetem nem usam a leitura anterior.
- Os nomes procurados são os do arquivo curado (`folha_nome`, `civil`) e, onde a fonte escreve o nome inteiro, os de
  `NOMES_FONTE` (`coleta/viagens_governadores/__init__.py`): ao mudar o governador, acrescentar o nome novo.
- `python3 -m coleta.viagens_governadores [UF ...]` coleta e anexa ao `governadores.json`; `--so-anexar` só anexa ao
  arquivo que existe, sem refazer o resto. Na rodada semanal, `coletar.py governadores` (e a rodada do Brasil) coleta e
  monta junto com a folha.
- BA e RS não trazem o nome: a pessoa é a que ocupava o cargo no dia, pelo arquivo curado (`comum.nome_no_cargo`). Na BA,
  se uma ordem bancária de uma diária do governador ou do vice também pagou diárias de outra pessoa, a coleta falha (o
  valor seria de mais de uma pessoa). No ES, o arquivo do ano é lido inteiro e dá lugar a um resumo só com as linhas do
  governador e do vice (`dados/cache/viagens/es/<ano>.json`); depois de 6 dias, o pedido recomeça, mas para antes do
  corpo se o arquivo não mudou (mesmo Last-Modified). No DF, se as ordens bancárias de um empenho somarem mais que o
  empenho, a coleta falha (a ordem pagaria também outro empenho, talvez de outra pessoa).
- **Plano de queda** (desde 10/11/2026, também em `dados/referencia/plano-de-queda.json`): viagens são complemento; o
  site sempre mostra o que já está gravado, com o "até" do último mês lido. BA e RS (Power BI): se a chave anônima ou o
  nome das tabelas mudar, conferir o modelo do painel (`explore/conceptualschema`); passou de 1 hora, congelar. O endereço
  do serviço do Power BI sai do `config` do endereço do painel (`powerbi.cluster_da_url`; em dez/2026 mudou e o antigo
  passou a responder 421), e a chave da BA, desde dez/2026, do `POST /PainelToken/Gerar` que a página faz ao abrir
  (`folhas_estaduais/ba.chave`, usada também pela folha). ES: se o
  conjunto mudar de nome ou de colunas, achar o arquivo novo na página do conjunto; se o histórico deixar de trazer as
  datas, as viagens entram com a data do empenho (marcadas em "obs"); passou de 1 hora, congelar. DF (desde 11/11/2026):
  se a API mudar os endereços ou os campos, conferir o `app.min.js` do portal (`DespesasService`); se a descrição deixar
  de trazer as datas, as viagens entram com a data do empenho (marcadas em "obs"); passou de 1 hora, congelar.

## Índice de Transparência dos estados

`python3 coletar.py indice` (também roda no `tudo`) gera `site/dados/indice_transparencia.json`: para cada Estado, uma
nota de 0 a 1 para a pergunta "dá para saber, pela fonte oficial de cada Estado, quanto ganham e quanto custam os seus
políticos?", no molde do [Índice de Transparência do DadosJusBr](https://dadosjusbr.org/indice). Há quatro blocos,
um para cada fonte, com as mesmas duas dimensões:

- **Governo do Estado** (a folha do governador e do vice): nome, cargo, quem está no cargo hoje, partes do pagamento
  (subsídio, 13º, férias, auxílios, abate-teto), histórico de 12 meses e a lei do salário.
- **Assembleia Legislativa** (cada deputado estadual): salário (folha ou só a lei), verba do gabinete por deputado, verba
  nota a nota (fornecedor e CNPJ), equipe do gabinete, histórico de 12 meses e a lei do subsídio.
- **Prefeitura da capital** (prefeito, vice e secretários): os critérios do governo, com "secretários" no lugar da lei.
- **Câmara Municipal da capital** (cada vereador): os critérios da Assembleia. No DF, que não tem prefeitura nem
  vereadores, esses dois blocos não se aplicam.
- **Completude** (o que a fonte mostra) e **facilidade** (como dá para obter: formato aberto; acesso — arquivo ou API
  documentada 1, API da página 0,75, só páginas ou botão de exportar que depende da sessão 0,5, só formulários 0,25,
  só clicando 0 —; sem barreiras como CAPTCHA, login ou CPF; aberto a robôs e a quem está fora do Brasil).
- Cada dimensão é a média dos seus critérios; o índice do bloco é a média harmônica das duas; o índice do Estado é a
  média dos blocos que se aplicam, com peso igual. Estado com algum bloco a conferir (critério `null`) fica sem índice
  geral e ganha um "índice parcial" (a média dos blocos que já têm nota).

As notas, com a prova de cada uma, ficam em `dados/indice/governadores.json`, `assembleias.json`, `prefeituras.json` e
`camaras.json` (mantidas à mão: o que a fonte mostra e o que o robô consegue; "abre de fora do Brasil" foi conferido de
um servidor nos EUA, e o resto, do Brasil, por um computador e um navegador comuns). As capitais sem robô foram levantadas em
01/10/2026. A nota da lei do governador vem de `dados/governadores/governadores.json`. A folha do Mato Grosso pede
CAPTCHA: foi conferida à mão (o CAPTCHA resolvido por uma pessoa), e o robô não lê essa consulta. Desde 03/10/2026 os
27 estados têm índice geral: os dois últimos blocos a conferir, as prefeituras de Maceió e de Cuiabá, foram fechados
buscando na folha de cada uma os nomes do prefeito e de secretários publicados no site oficial da prefeitura. Em Maceió
não há filtro por cargo, e cada busca pelo nome leva de 3 a 5 minutos (o prefeito é Rodrigo Cunha desde 05/04/2026, e o
cargo de vice ficou vago); em Cuiabá, os secretários vêm com o cargo "COMISSÃO GDA", o mesmo dos outros comissionados, e
só a folha da verba indenizatória de agentes políticos e secretários os separa. Os blocos atrás de CAPTCHA (Câmara de
Belo Horizonte, prefeitura de São Luís) foram conferidos à mão, com o CAPTCHA resolvido por uma pessoa; o robô não lê
essas consultas. O
índice mede o acesso aos dados dessas quatro fontes, não a transparência do Estado como um todo, e é uma nota da
fonte, não de quem está no cargo. A passagem da página para os 4 blocos está em `TAREFA-SITE-indice-4-blocos.txt`.

A página `/indice` lê `site/dados/indice_transparencia.json` (`secIndice` no `site/app.js`; a versão em HTML para o
Google e as prévias de link sai do `publicacao/gerar.mjs`). Ela mostra os estados do maior índice geral para o menor e,
em cada um, o índice de cada bloco com a completude e a facilidade em barras. Estado com algum bloco a conferir fica fora
da ordem, numa lista à parte ("Com algum bloco a conferir"), com o índice parcial marcado como parcial (e quantos blocos
já têm nota). A posição usa o índice com as duas casas que a página mostra: dois estados com o mesmo número dividem a
posição e aparecem em ordem alfabética. Ao abrir um estado, cada bloco com os seus critérios (nota, prova, link quando
há e como a nota é dada; os nomes e o "como pontua" vêm de `meta.blocos`, não do `app.js`), o link da fonte oficial e,
no bloco do governo, a página do governador; no bloco da Assembleia, nos estados que já estão em `assembleias.json`, o link
para a seção "Assembleia Legislativa" da página do estado (`/governador/sp#assembleia`), onde a lista dos deputados
estaduais está; nos blocos da capital, o nome da cidade ("Prefeitura do Recife", "Câmara Municipal do Recife") e, quando
ela já está em `prefeituras.json` ou `camaras.json`, o link para a página da cidade. A página diz que cada bloco tem
responsáveis diferentes e que a nota é da fonte, não de quem está no cargo. O método (`meta.como`) fica na própria página. O arquivo leva os valores com 6 casas: o site arredonda
só na hora de mostrar. Há link para o índice no cabeçalho do site, na lista dos
governadores e na página de cada estado (`/indice#indice-sp` abre o estado).

## Tribunais de Contas: vereadores, prefeitos e vices do interior

Os municípios mandam a folha e as despesas ao Tribunal de Contas do estado; alguns tribunais abrem esses dados para
todos os municípios de uma vez. Um robô por tribunal cobriria todas as câmaras e prefeituras do estado, em vez de um
robô por Câmara. O levantamento dos 26 tribunais que fiscalizam municípios (o DF não tem municípios) está em
`dados/referencia/tribunais.json` (01/10/2026):

- **Folha nominal com valor de cada pessoa, câmaras incluídas:** Paraíba (TCE-PB, CSV por município e ano, desde 2013)
  e Ceará (TCE-CE, API documentada com cada item da folha). Também, com ressalvas: Maranhão (valor por pessoa, sem
  nome), Pará (TCM-PA, Power BI, só o mês corrente) e Goiás (TCM-GO, só com token da API).
- **Valor por cargo (total da câmara ÷ número de vereadores):** Espírito Santo (CSV), Pernambuco (Tome Conta) e Rio de
  Janeiro (por situação funcional). Robôs desde 03/10/2026: ver "Valor por cargo", abaixo.
- **Só despesas (empenhos com credor e CNPJ):** São Paulo, Paraná, Rio Grande do Sul (só do Brasil), Tocantins, Rio
  Grande do Norte e, em parte, Acre e Roraima.
- **Nada aberto ou atrás de barreira:** Amazonas, Amapá, Rondônia, Alagoas, Sergipe, Mato Grosso, Mato Grosso do Sul,
  Santa Catarina (bloqueio de robôs), Minas Gerais (reCAPTCHA na API), Bahia (TCM-BA, reCAPTCHA) e Piauí (sem valores).

Robô `coleta/tce/` (`python3 coletar.py tce`; um estado só, em partes: `python3 -m coleta.tce ce 150`; só os arquivos do
site: `python3 -m coleta.tce site`), para os 223 municípios da Paraíba e os 184 do Ceará, mês a mês desde janeiro de 2025:

- **O que guarda**: só os vereadores (pagos pela Câmara), o prefeito, o vice e, na Paraíba, os secretários municipais:
  uma linha por pessoa, órgão e mês, com o valor bruto e, onde a fonte separa, as partes (salário, 13º, férias, outros),
  em `dados/municipios_tce/<uf>/<ano>.csv` (vai para o Git). `fontes.csv` diz, para cada cidade, órgão e mês, quantas
  linhas a folha tinha no Tribunal (0 = o município ainda não tinha mandado) e o endereço da fonte. Nunca o CPF (nem
  mascarado, nem cifrado), nem os descontos, nem o líquido. O robô lê só os meses que faltam, os que vieram vazios e os
  2 últimos de novo.
- **Paraíba (TCE-PB)**: o arquivo do estado no Portal de Dados Abertos ("Servidores", um ZIP por ano, ~70 MB em 2026,
  atualizado todo dia), baixado só quando muda (ETag); o ano que não mudou não é lido de novo. Valor bruto do mês, sem as
  rubricas (não separa 13º e férias), no formato brasileiro sem zeros à direita ("9.300" é R$ 9.300,00). Vereador:
  unidade gestora da Câmara e cargo de vereador, escrito de muitos jeitos (assessores de vereador ficam de fora); prefeito
  e vice pelo cargo; secretário só quando o cargo diz "secretário municipal" ou "secretário de" uma pasta (adjunto,
  executivo e escolar ficam de fora; a lista de cada cidade pode estar incompleta). Dezembro de 2025 não está nos
  arquivos do Tribunal (o de 2025 vai até novembro). O link de cada cidade é o arquivo dela no portal.
- **Ceará (TCE-CE)**: API de Dados Abertos do SIM (sem login nem chave; até 1.000 registros por pedido). Por município e
  mês, a folha da Câmara e a do gabinete do prefeito (cada item pago, com o CPF cifrado e o vínculo), ligadas ao
  cadastro (nome e cargo) pelo CPF cifrado só na memória, durante a leitura. Vereador: cargo eletivo (vínculo "L") na
  folha da Câmara ou cargo de vereador no cadastro; o tipo de cargo 58 sozinho não basta (há câmaras que o usam para
  funcionários) e conselheiro tutelar fica de fora. Bruto = soma dos itens pagos, com o 13º separado. O nome vem do
  cadastro, com até 40 letras. Secretários ficam de fora: o valor deles está na folha de cada secretaria, com milhares de
  pessoas, e a API não filtra por pessoa. Ritmo: 2 pedidos por vez, com pausa, até 250 tarefas por rodada; o robô para
  quando 5 municípios seguidos dão erro (em 02/10/2026, depois de ~3 horas da primeira leitura com 3 pedidos por vez, os
  endereços do TCE-CE pararam de responder por ~12 minutos).
- **Partido**: o da eleição de 2024 (TSE, o arquivo de candidatos do passo 1), só quando o nome da folha é o de um único
  candidato da cidade (igual, ou só com outra grafia: Souza/Sousa, sem o "de"); homônimos ficam sem partido. Sem fotos
  nesta etapa.
- **Site**: um arquivo por estado, `site/dados/interior/pb.json` e `ce.json` (~700 KB cada, ~100 KB com gzip), com a
  série mensal de cada pessoa, quem está no cargo (está na folha do último mês da cidade) e o partido; formato em
  `TAREFA-SITE-interior.txt`. `coleta/situacao.py` lê o `ultimo_mes` de cada um (`tce/pb`, `tce/ce`).
- **Na página da cidade** (`vereadoresInterior` e `secPrefeituraInterior` no `site/app.js`): sem página nem arquivo
  por pessoa (são milhares, e o Cloudflare Pages tem limite de arquivos). O arquivo do estado só é baixado ao abrir uma
  cidade dele; o `gerar.mjs` põe a lista dos estados com arquivo numa `<meta name="dados-interior">` de cada página. No
  lugar dos eleitos do TSE e do teto sozinho: o valor típico de um vereador (a mediana, entre os vereadores na folha do
  último mês, da mediana dos meses com valor nos últimos 12 de cada um, porque um mês sozinho pode ter 13º, férias ou
  atrasados), o teto da Constituição, o salário médio da cidade (IBGE) e o "ganha mais que X%"; depois, cada vereador
  numa linha (cargo, partido quando casou com o TSE, "passa do teto" quando o valor típico passa, o valor típico e a
  série mês a mês em colunas pequenas), quem passou pela Câmara no período, a tabela de todos os meses e as notas (meses
  sem folha, folha sem vereadores). Na seção "Prefeitura", o prefeito e o vice (ou a frase de que não aparecem na folha
  do último mês) e, na Paraíba, os secretários. A capital com dados próprios usa os dela, parte por parte (Fortaleza; em
  João Pessoa, a Câmara, desde 08/10/2026), e o tribunal fica de reserva; a Prefeitura de João Pessoa usa estes. O valor típico também entra no texto da página pronta, no texto para compartilhar e na imagem da cidade.
- **Ago/2026**: Paraíba, 2.200 vereadores em 222 das 223 câmaras (valor mediano R$ 6.950), 218 prefeitos, 211 vices e
  1.446 secretários em 188 cidades; Ceará, 2.238 vereadores em 182 das 184 câmaras (mediano R$ 10.400), 178 prefeitos e
  167 vices. Em algumas cidades o prefeito não aparece na folha. O número de vereadores de um mês pode passar o de
  cadeiras (suplente que assumiu no meio do mês, licenciado que continua na folha).
- **Onde roda**: as duas fontes abrem de fora do Brasil (conferido em 02/10/2026) e rodam no GitHub Actions.
- **Conferido** (02/10/2026): 3 vereadores e 1 prefeito por estado batem com o arquivo da cidade no TCE-PB (ago/2026) e
  com a API do TCE-CE lida à parte (jul/2026).
- A prova de 01/10/2026 (resumo de ago/2026 por município, sem nomes) continua em
  `dados/referencia/tce_pb_vereadores_202608.csv`.

### Valor por cargo: Espírito Santo, Pernambuco e Rio de Janeiro

Nesses três estados o Tribunal publica, para cada Câmara ou Prefeitura e cada mês, o total pago a um cargo (ou a uma
situação funcional) e quantas pessoas estavam nele, e não o valor de cada pessoa. Dá para saber quanto a Câmara pagou
ao cargo de vereador e a média por pessoa, mas não quanto cada vereador recebeu: o presidente da Câmara, quem entrou ou
saiu no meio do mês e quem recebeu 13º ou férias ficam somados aos outros. Quando o cargo tem uma pessoa só (prefeito,
vice), o total é o valor dela. Robôs `coleta/tce/es.py`, `pe.py` e `rj.py`, com a parte comum em `coleta/tce/cargo.py`
(no mesmo `python3 coletar.py tce`; um estado só: `python3 -m coleta.tce pe 150`), mês a mês desde janeiro de 2025:

- **O que guarda**, em `dados/municipios_tce/<uf>/` (vai para o Git): `cargos.csv`, uma linha por cidade, órgão, mês e
  papel (vereador, prefeito ou vice), com o cargo como a fonte escreve, a quantidade de pessoas, o total bruto (antes
  dos descontos) e, onde a fonte separa, a parte indenizatória, o 13º e as férias; `nomes.csv`, quem estava no cargo
  (só o nome e o cargo; ES: todos os meses; PE: o último mês de cada cidade e os meses em que o papel tem mais de um
  cargo; RJ: a fonte não tem nomes); `fontes.csv`, como na Paraíba e no Ceará. Nunca o CPF: ES e PE mostram o CPF
  mascarado, que não é lido.
- **Espírito Santo (TCE-ES, 78 municípios)**: dois arquivos do conjunto "Área temática: pessoal" no Portal de Dados
  Abertos do estado (CKAN, achados pela página do conjunto, com os 10 s de pausa que o robots.txt pede), atualizados
  todo dia: "Vantagens e descontos" (ZIP por semestre, ~10 a 30 MB: o valor somado por unidade, mês, cargo, vínculo e
  verba, sem nomes) e "Vínculo" (CSV por trimestre, ~200 MB: cada pessoa com vínculo em cada mês). Do primeiro sai o
  total (as vantagens do vínculo "Cargo político derivado de mandato eletivo"), do segundo a quantidade e os nomes (o
  vínculo "Eletivo"). Cada arquivo só é baixado quando muda (ETag; o armazenamento responde 304), e só um extrato pequeno
  fica no cache. O CSV de vantagens tem o cargo sem aspas, às vezes com ";" ou quebra de linha dentro (o robô monta cada
  registro pelas 4 primeiras e as 5 últimas colunas). Cada município classifica as verbas do seu jeito (a Câmara de
  Vitória lança o subsídio como "Outros adicionais"): o total é a soma de todas as vantagens; 13º, férias e a parte
  indenizatória (auxílio-alimentação e outras) ficam separados quando a verba diz. Em três cidades o prefeito está no
  vínculo eletivo e o arquivo de vantagens não tem valor para o cargo (entra sem valor).
- **Pernambuco (TCE-PE, 184 municípios)**: o Tome Conta (`tomeconta.tce.pe.gov.br/dados/`, "Servidores"), com o que
  cada município manda ao Tribunal pelo Sagres: por unidade e mês, cada cargo com a quantidade e o total das vantagens
  (o robô faz o mesmo pedido que a página, `PessoalFolhaPagamento!paginaVisualizarAjax`, com todos os cargos numa
  página), e a lista de nomes de cada cargo (página de detalhes, sem valor por pessoa). A lista das câmaras e
  prefeituras vem da API de Dados Abertos do TCE-PE (`UnidadesJurisdicionadas`; fica 30 dias no cache e, se o pedido falha,
  vale a cópia mais velha; sem nenhuma, a lista é pedida uma vez por processo, e as cidades ficam com o link geral do Tome
  Conta). O robots.txt não proíbe nada; um
  pedido por vez, com pausa, até 2.000 pedidos por rodada (a semana normal pede ~1.000; a primeira leitura, desde
  jan/2025, levou ~3 horas e ~10.000 pedidos, em 03/10/2026). O servidor do Tome
  Conta não manda o certificado intermediário: `util.ca_com_intermediario` completa a cadeia com o intermediário que o
  próprio certificado indica, conferido com as raízes do certifi (a verificação nunca é desligada). Na página de
  detalhes, com a "data de atualização" da unidade preenchida a lista volta vazia: o robô manda esse campo vazio. O
  presidente da Câmara costuma aparecer como VEREADOR e de novo como PRESIDENTE: a quantidade do papel é a de nomes
  diferentes. Muitos municípios põem códigos no nome do cargo ("PREFEITO EX1", "PREFEITO - P0216", "PPREFEITO",
  "CV VEREADOR"): `cargo._letras` tira os códigos antes de reconhecer o cargo. Não separa 13º nem férias.
- **Rio de Janeiro (TCE-RJ, 91 municípios; a capital tem o próprio Tribunal de Contas do Município)**: a "Situação
  Funcional" da API do Portal de Dados Abertos (`dados.tcerj.tc.br/api/v1/situacao_funcional`, uma consulta por ano):
  por unidade e mês, cada situação funcional com a quantidade e a remuneração somada, sem nomes. Vereadores: "Agente
  Político" na unidade da Câmara; em uns 2 de cada 3 municípios a quantidade é a das cadeiras, nos outros passa um pouco
  ou fica diferente. Prefeito e vice ficam de fora: na Prefeitura, "Agente Político" junta o prefeito, o vice e os
  secretários.
- **Valor típico por pessoa** (`vm`): a mediana do total dividido pela quantidade, entre os últimos 12 meses, só nos
  meses em que a quantidade é a esperada (as cadeiras eleitas em 2024, para vereadores; 1, para prefeito e vice) e sem
  13º nem férias (onde a fonte separa; onde não separa, sem dezembro), com pelo menos 3 meses assim. Sem isso, o site
  mostra só o total e a quantidade. No Espírito Santo também sem a parte indenizatória (`vmr`), que é o que se compara
  com o teto da Constituição. Para vereadores é uma média, e não o salário de um vereador.
- **Site**: um arquivo por estado em `site/dados/interior-cargo/<uf>.json` (outra pasta, porque o formato é outro;
  os campos estão em `CAMPOS`, em `cargo.py`), com, por cidade, as cadeiras, a série mensal de quantidade e total de
  cada papel, o valor típico e os nomes do último mês (com o partido de 2024 quando o nome casa com um único candidato
  da cidade). `coleta/situacao.py` lê o `ultimo_mes` de cada um (`tce/es`, `tce/pe`, `tce/rj`).
- **Ago/2026**: Espírito Santo, 893 pessoas no cargo de vereador nas 78 câmaras (63 com tantas pessoas quanto
  cadeiras), valor típico por vereador mediano de R$ 8.002 (67 câmaras com o valor típico), 75 prefeitos e 66 vices com
  valor; Pernambuco, 2.000 pessoas no cargo de vereador em 174 das 176 câmaras com a folha de agosto (163 com tantas
  pessoas quanto cadeiras), mediano de R$ 11.062 (168 câmaras), prefeito em 151 e vice em 145 das 159 prefeituras com
  a folha de agosto; Rio de Janeiro, 1.042 agentes políticos em 79 das 91 câmaras (as outras ainda não tinham mandado
  o mês), mediano de R$ 10.021 (73 câmaras).
- **Conferido** (03/10/2026): ES, Vitória, Colatina e Afonso Cláudio (ago/2026) contra o arquivo de vantagens e o de
  vínculo baixados de novo; PE, Abreu e Lima e Afogados da Ingazeira contra a página do Tome Conta; RJ, contra a
  consulta da API por município.
- **Onde roda**: as três fontes abriam de fora do Brasil no levantamento de 01/10/2026; rodam no GitHub Actions e, se
  falharem de fora, a rodada do Brasil seguinte (mensal) as pega.

## Judiciário

`python3 coletar.py judiciario` (também no `tudo`) grava em `dados/judiciario/<orgao>/` o pagamento, mês a mês desde
jan/2025, dos ministros do STF, do STJ, do TST, do STM e do TSE, dos conselheiros do CNJ e do Procurador-Geral da
República, e escreve `site/dados/judiciario.json` (126 páginas, 103 pessoas no cargo em 02/10/2026). Só as partes
brutas, como cada fonte separa: subsídio, vantagens pessoais, abono de permanência, indenizações (com o nome de cada
parcela, quando a fonte dá), vantagens eventuais, férias, 13º e outras; as diárias ficam à parte. Nunca descontos,
líquido ou CPF. Quem está no cargo vem de `dados/judiciario/composicao.json` (mantido à mão e conferido com a folha); o
cargo de presidente, vice e corregedor sai da lotação de cada mês na folha (um mês sem folha publicada no meio não
interrompe a função) ou, onde a folha não mostra, como no STJ (a lotação é sempre a do gabinete do ministro), de
`funcoes` no mesmo arquivo, pela página oficial do órgão; o levantamento das fontes está em
`dados/referencia/judiciario.json`, com a amostra conferida de jul/2026 em `dados/referencia/judiciario_amostra.csv`.

| Órgão | Fonte | Desde | Observação |
|---|---|---|---|
| STJ | API da página de transparência | jan/2025 | nome de cada parcela desde mai/2026 |
| TST | arquivo mensal (CSV) | jan/2025 | jan/2026 não publicado |
| CNJ | página da folha | jan/2025 | só quem o CNJ paga; nov/2025 vazio na página; congelada desde 22/12/2026 com os dados até out/2026 (o sistema responde "em manutenção" desde 12/12/2026; `onde.CONGELADAS`, nova tentativa a cada 90 dias) |
| PGR | planilhas do MPF (ODS) | jan/2025 | o total soma as verbas indenizatórias, que o arquivo deixa de fora |
| STF | DadosJusBr, cópia do arquivo oficial; os meses que ele não tem, pela consulta do STF | jan/2025 | a consulta roda no Mac (`coleta/judiciario/stf.py`, não conferida de fora) |
| STM | DadosJusBr (Painel do CNJ); os meses que ele não tem, pela consulta oficial do STM | jan/2025 | a consulta oficial só abre do Brasil (`coleta/judiciario/stm.py`, rodada mensal) |
| TSE | DadosJusBr (Painel do CNJ) | fev/2025 | o site do TSE responde 403 a robôs |

STM pela consulta oficial (`coleta/judiciario/stm.py`, fonte `judiciario/stm_oficial`, só do Brasil, desde 08/10/2026): os meses
que o DadosJusBr não tem (jan, mar, abr e set/2026, em 08/10/2026) vêm da consulta "Remuneração de Servidores" do STM, aba
Ministros Ativos (POST com o campo de controle que a página entrega; 15 linhas por página, em `/pesquisa/0`, `/pesquisa/2`...).
Cada linha é uma folha (normal, suplementar) e o detalhamento da página dá os itens por grupo: subsídio, vantagens pessoais
(abono de permanência à parte), indenizações, vantagens eventuais (férias e 13º à parte); o "teto constitucional" (abate-teto)
fica de fora. Em ago/2026, os totais dos 15 ministros pela consulta são iguais aos do DadosJusBr. A soma dos itens às vezes
não fecha com o total da própria página por centavos ou poucos reais: vale a soma (o log avisa).
STF pela consulta oficial (`coleta/judiciario/stf.py`, fonte `judiciario/stf_oficial`, no Mac, desde 19/12/2026): os meses que
o DadosJusBr não tem (set, out e nov/2026, em 19/12/2026) vêm da consulta "Rendimentos da Folha" do STF
(egesp-portal.stf.jus.br/transparencia/rendimento_folha), com os mesmos pedidos que a página faz: os tipos de folha do mês, a
lista com o cargo efetivo de ministro (só a situação funcional MINISTRO; os aposentados ficam de fora) e o "Mais Informações"
de cada ministro, que a página abre por AJAX (o pedido vai com `X-Requested-With`, como o da página; sem ele, a consulta
responde 422). O detalhe tem as colunas (A) a (S) do arquivo que o DadosJusBr guarda, e os valores passam pela mesma conta
(`dadosjusbr.linhas_stf`); os descontos (H a M) não são guardados. Em ago e jul/2026, os 10 ministros pela consulta têm os
mesmos valores da cópia do DadosJusBr (R$ 585.626,73 e R$ 574.035,18 no mês; em jul/2026 a consulta já traz as férias com o
sinal negativo que aqui se acertava pelos totais). Em nov/2026, a consulta põe em Indenizações o valor que em out/2026 vinha
em Vantagens Pessoais. Cada folha do mês só vale inteira: a lista diz quantos registros tem ("Exibindo 1 - 20 de 26
registros"), e o robô confere as colunas, cada linha, cada página (que começa logo depois da anterior) e o total; linha que
ele não reconhece, página repetida ou que para antes do fim, e situação funcional que não seja MINISTRO (entra) nem
APOSENTADO MINISTRO (fica de fora), inclusive vazia, param o mês, como o mês sem a folha normal ou com menos de 8 ministros
em exercício nela. A cada coleta, os tipos de folha dos meses lidos pela consulta são pedidos de novo (um pedido por mês), e o
mês que ganhou uma folha (a complementar publicada depois) é lido de novo; os tipos lidos ficam no cache do Mac. Se a consulta falhar, o mês não entra, ficam os
meses do DadosJusBr e o erro vai para a situação.
No site, o link de cada mês (`fonte_mes`) aponta para a consulta oficial nesses meses; o `gerar.mjs` põe em `meta.orgaos.STM.meses_oficiais`
os meses cujo link não é do DadosJusBr, e a lista do órgão, a imagem de compartilhar e o texto da página dizem “via DadosJusBr e
consulta oficial”; o link do mês diz “a consulta oficial do tribunal; escolha o mês” (a consulta não tem um arquivo por mês).

O [DadosJusBr](https://dadosjusbr.org) (Transparência Brasil) coleta a folha oficial do sistema de Justiça todo mês
(licença CC BY 4.0, com crédito). Do STF, os valores saem da cópia do arquivo oficial que ele guarda, e não do pacote
padronizado: em dez/2025 o arquivo do STF repete cada coluna e cada linha, e o pacote daquele mês ficou com as colunas
trocadas. Em jul/2026, para dois ministros, a coluna "Férias" do STF traz um valor que os totais do próprio arquivo
subtraem; aqui ele entra com sinal negativo. Onde há fonte oficial aberta (STJ, TST, CNJ e MPF), ela vale: cada número
tem o link do arquivo oficial do mês, e o DadosJusBr não dá esse link.

Reserva: se o robô oficial do STJ ou do PGR falhar, os meses que ele ainda não leu vêm do DadosJusBr
(`dadosjusbr.reserva`), marcados em `fontes.csv` pelo endereço do pacote; o `meta.orgaos` do site passa a dizer "oficial e
DadosJusBr", com uma nota que lista esses meses, e a situação da fonte mostra a falha. Quando a fonte oficial volta, ela relê
esses meses. Conferido em 03/10/2026: no STJ (jun/2026), 32 de 33 ministros com o mesmo valor (um com R$ 55 de diferença nas
indenizações); no PGR (ago/2026), igual. TST e CNJ ficam sem reserva: o pacote do DadosJusBr não bate com a fonte oficial
(no TST, metade dos ministros com valores diferentes e a folha suplementar à parte; no CNJ, gratificações que a página do
CNJ não mostra).

Quem está no TSE vindo do STF ou do STJ, e quem integra o CNJ vindo de um tribunal, recebe o salário no tribunal de
origem: cada página mostra só o que aquele órgão paga, as páginas da mesma pessoa se ligam ("rel") e nada é somado duas
vezes. Parcelas que os tribunais classificam como indenizatórias (por exemplo PVTAC e GECJAO, arts. 3º e 5º, b, da
Resolução Conjunta CNJ/CNMP nº 14/2026, conferida no texto publicado pelo CNMP em 04/10/2026) não entram no cálculo do
abate-teto na própria folha; por isso o total do mês pode passar do subsídio de ministro do STF (R$ 46.366,19 desde
fev/2025). Os rótulos das folhas citam a norma de outro jeito: no MPF, a PVTAC vem como "RES. 14/2016/STF/CNMP"; no
STM, como "RES. 391/2026". As sete fontes abrem de fora do Brasil (conferido em 02/10/2026).
Desembargadores e juízes não entram: seriam milhares de páginas (o limite do Cloudflare Pages no plano gratuito é de
20.000 arquivos).

No site: uma página por pessoa e órgão (`k: "t"`; `/alexandre-de-moraes`, `/carmen-lucia-ministra-tse`), como a de um
deputado, e `/judiciario` com os 7 órgãos (quem está no cargo, o último mês e a média desde jan/2025, quem saiu e, no
CNJ, quem integra o conselho pago pelo próprio tribunal). O total do mês é o bruto, antes do abate-teto; as diárias
ficam à parte, fora do total, como na fonte. A seção "Contracheque de cada mês" abre cada mês com as partes como a fonte
separa ("—" quando ela não separa), o nome de cada parcela quando a fonte dá, a nota do mês (\*) e o link do arquivo
daquele mês. A posição e a mediana comparam só dentro do mesmo órgão, e não no CNJ nem no TSE: lá, quem vem de um
tribunal recebe só a diferença ou a gratificação, e os valores não são comparáveis entre si. Para não passar do limite
de arquivos, não há arquivo por pessoa: o `gerar.mjs` grava a lista leve em `dados/indice/judiciario.json` (sem o mês a
mês, com o último mês de cada um) e o app baixa o `judiciario.json` inteiro ao abrir uma página do Judiciário.

## Robôs e robots.txt

O robô não segue o robots.txt, que é uma convenção e não lei: lê só dados públicos que a Lei de Acesso à Informação
manda publicar e abrir para "acesso automatizado por sistemas externos" (Lei 12.527/2011, art. 8º, § 3º, III), como a
remuneração de agentes públicos. Ele se identifica ("ContasDoPoder", com o endereço do site), faz pausas entre os
pedidos, lê cada página no máximo uma vez por semana (o que já foi lido fica no Git e não é baixado de novo) e para se o
órgão pedir ou bloquear. Login, CAPTCHA, bloqueio de robôs e consulta que pede CPF continuam sendo barreiras: o robô não
passa por elas, e a fonte fica de fora. (De 30/09 a 08/10/2026, o robots.txt era respeitado, com exceções só para os
cinco primeiros sites da tabela abaixo.)

Todo pedido passa por `coleta.util._sessao()` (`SessaoEducada`); quem cria um robô novo deve usar essa sessão, e não
`requests` direto. A sessão lê o robots.txt de cada site só para as pausas: respeita o `Crawl-delay` (um pedido por vez
naquele site, com a pausa pedida), usa a pausa própria do endereço quando há (`PAUSAS`) e, onde o robots.txt pede que
robôs não entrem, espera 1 s entre os pedidos (`PAUSA_SE_O_ROBOTS_PROIBE`). Site que pede para parar ou bloqueia o robô
entra em `SITES_PARADOS` (`coleta/util.py`; hoje, o portal da transparência da Assembleia do Paraná, que responde 403 ao
robô desde novembro de 2026) ou, no módulo do robô, em `BLOQUEADO_ROBOTS = True`, e o site
segue com o que já estava gravado. As APIs da Wikimedia ficam de fora (têm regras próprias para robôs).

| Site | O que o robots.txt pede que robôs não abram | O que lemos | Pausa |
|---|---|---|---|
| Câmara dos Deputados | `/deputados/*/*` (desde 18/09/2026) | Remuneração, contracheque detalhado e pessoal de gabinete de cada deputado | 0,25 s |
| Prefeitura de São Paulo (dados abertos) | todo o portal (`Disallow: /`) | Folha de pagamento mensal (CSV) | 10 s |
| Paraná (Portal da Transparência) | `/pte` | Remuneração do governador e do vice | 2 s |
| Assembleia de Minas Gerais (dados abertos) | todo o serviço (`Disallow: /`) | Deputados e verba indenizatória de cada deputado e mês (API `/ws/`, feita para acesso automatizado) | 1 s |
| Assembleia do Rio de Janeiro (DOCIGP) | todo o portal (`Disallow: /`) | Orçamento mensal e lançamentos publicados da verba de cada gabinete | 0,5 s |
| Câmara de Vitória (transparência) | todo o site (`Disallow: /`) | Folha dos vereadores, pela API do portal | 1 s |
| Câmara de Cuiabá (portal da transparência, gp.srv.br) | todo o sistema (`Disallow: /`) | Folha dos vereadores (relatório em PDF) e arquivos da verba indenizatória | 1 s |
| Câmaras de Rio Branco e Porto Velho (portaltp.com.br) | `/api/` (a exportação) | Folha mensal e liquidações (JSON) | 1,5 s |
| Câmara de São Luís (site principal) | todo o site (`Disallow: /`) | Lista de vereadores (página, partido e foto) | 1 s |
| STM (consulta de remuneração) | `/rem_web/` | Ministros ativos, nos meses que o DadosJusBr não tem | 2 s |

Os portais CKAN (ES, MG, PE, SC, Recife e Fortaleza) pedem que robôs não usem a API (`/api/`): os arquivos são achados
pela página do conjunto de dados (`coleta.util.recursos_ckan`), com os 10 s de pausa que pedem.

**Câmara.** O que as páginas de cada deputado mostram fica em `dados/camara/` (no Git): `remuneracao.csv` (salário da
folha normal), `remuneracao_detalhe.csv` (o contracheque de cada mês: 13º, férias, acertos, abate-teto, diárias,
auxílios, verbas indenizatórias, somando todas as folhas do mês; nunca imposto de renda, previdência ou líquido) e
`pessoal.csv` (quantas pessoas no gabinete, sem nomes). A verba de gabinete vem da página principal do deputado, que o
robots.txt permite. Os contracheques são lidos do mais recente para o mais antigo, no máximo 6.000 por semana; só
entram no site os meses em que todos os deputados já têm o seu (o site avisa desde quando). Os auxílios do contracheque
não entram de novo (são o auxílio-moradia, que vem da página de moradia). Se a Câmara bloquear, o robô usa o que está
em `dados/camara/` e, para os meses seguintes, o subsídio do Decreto Legislativo 172/2022 nos meses em exercício.

## Identidade visual

Faixas em azul-petróleo escuro (`#0f2b3c`: cabeçalho, abertura, topo do contracheque, rodapé e fundo da imagem para
compartilhar) e, nos dados, sempre as mesmas cores: verde-água para o que vai para o bolso, âmbar para os gastos do
mandato e azul-acinzentado para a equipe do gabinete (nas barras, nos gráficos, no índice e na imagem). O logo é uma
rosca com essas duas partes da conta (bolso e gastos), ao lado do nome: em duas linhas no celular, numa linha só no
computador e na imagem para compartilhar. Letras: Barlow Condensed nos
títulos e números e Barlow no texto, hospedadas no próprio site (`site/fontes/`: woff2 só de latin e latin-ext, pesos
400, 600 e 700 da Barlow e 600 e 700 da Barlow Condensed, `font-display: swap`, preload das usadas na primeira tela,
cache de 1 ano em `_headers`; licença SIL OFL 1.1 em `site/fontes/OFL.txt`, "The Barlow Project Authors"; o site não pede
nada ao Google Fonts). Mudou um arquivo de letra? Mude também o nome, por causa do cache. Tema claro e escuro em
`site/estilo.css` (variáveis no começo do arquivo); o ícone (`site/favicon.svg`) e a prévia do link (`site/og.png`)
seguem o mesmo desenho.

O retângulo escuro do topo do contracheque (`resumoTopo`, no `app.js`; `.conta__resumo--duas`, no `estilo.css`; a prévia pronta do
`gerar.mjs` segue a mesma estrutura) foi desenhado em 03/10/2026, entre duas propostas que o Jean-François viu em captura (uma coluna
e duas colunas; ficou a de duas). Ordem: a identidade (foto, nome e, na mesma linha do cargo, a etiqueta "No cargo" e o link da fonte
oficial, "Página oficial", "Folha de pagamento" ou "Fonte do salário"); o período; o **número** (custo por mês, ou "recebe por mês")
com a **divisão** que o explica logo embaixo (a barra e as duas partes, bolso e gastos, que são a legenda da barra); o **contexto**
("Comparado com os colegas", "Equivale a N salários mínimos por mês", o selo "vs. mediana" e a posição em faixa, "212º de 554 ·
custa mais que 61% dos deputados em 2025", com a régua); e, no pé, a **nota** da ajuda de custo paga de uma vez, ligada ao número por
um asterisco. A partir de 980 px, o número e a divisão ficam à esquerda e o contexto à direita, separado por um fio; abaixo disso (e no
celular), uma coluna só, nessa ordem. Sem a posição (CNJ, TSE, grupos com menos de 5, quem só tem o valor da lei), o contexto traz só os
salários mínimos (e o selo, se houver mediana). Os "salários mínimos por mês" do topo (do custo total) e "Vai para o bolso: N salários
mínimos por mês" (coluna da esquerda do cartão claro) são duas contas, cada uma com o seu rótulo. O teste confere, em toda página de
pessoa, que o número e a divisão estão juntos, que a divisão não leva nada do contexto, a ordem, o asterisco, o link na linha do cargo e,
no computador, que o contexto começa na altura do número, fica à direita, não deixa canto vazio embaixo do número, e que a nota fica no
pé; as larguras 980 e 1080 px têm página própria no teste (cada tipo de pessoa em uma delas).

A lista das seções da página (Contracheque, Mês a mês, Equipe, Gastos, Presença e projetos, Ranking...; `navSecoes`, no
`app.js`, `#secoes-caixa` no `index.html`) fica numa linha só em qualquer largura. Os rótulos são curtos para caber na coluna
do computador (1.048 px) em todo tipo de página, a partir de 1080 px (o do deputado é o mais longo: 10 botões). Se não couber
(tela menor), rola para o lado: a borda esmaece, e com mouse aparece uma
seta (‹ ›) no lado onde há mais (`data-mais="esq dir"` na caixa, atualizado no scroll, no resize e quando as letras carregam;
as setas não entram na ordem do teclado, que já rola a lista ao focar um botão). O teste confere, em toda página com a lista,
que os botões têm o mesmo topo e que, se a lista rola, a caixa avisa; a página do Tiago Dimas é aberta a 900 px, onde o menu
do deputado não cabe. Se acrescentar uma seção ou alongar um rótulo, conferir a largura de 1080 px (antes de deixar rolar).

## Compartilhamento e medição

- **Imagem para compartilhar**: cada político, governador e Câmara Municipal (com o gasto informado) tem uma imagem
  1080×1350 (4:5, aparece inteira no WhatsApp e no Telegram e serve para status e stories), com a foto, o valor
  principal, a posição entre os colegas e o endereço da própria página (quem recebe a imagem não consegue clicar, mas
  consegue digitar). O convite para compartilhar ("Compartilhe este contracheque", com a prévia da imagem) vem depois dos
  números principais, para a pessoa ler primeiro, e antes dos detalhes: no político, entre o contracheque e o mês a mês.
  No governador e na cidade, a mesma seção do fim da página do político ("Mande a imagem para quem você quiser"), com a
  imagem grande e o texto; a Câmara sem o gasto informado não tem imagem e mostra só o texto, no fim do cartão. No celular, o botão quadrado **Compartilhar**, fixo no canto
  de baixo da tela, aparece depois que a pessoa passa pelos números principais (e some enquanto o convite está na tela).
  Os dois abrem primeiro uma janela com a imagem, para a pessoa ver o que vai mandar, com **Enviar imagem…** (o menu do aparelho:
  WhatsApp, Telegram...; no iPhone vai só a imagem, porque com texto junto o WhatsApp do iPhone nem sempre manda os
  dois), **Copiar imagem** (para colar no WhatsApp Web) e **Baixar imagem**. O texto com o link fica em "Prefere mandar
  em texto?"; no fim da página do político (a seção "Resumo para compartilhar"), a imagem e o texto aparecem juntos.
  Na seção "Mande a imagem para quem você quiser" (e na janela), tocar na imagem a amplia do tamanho da tela.
  A imagem é feita logo depois que a página aparece, para o toque não esperar. Quando ela tem pouca informação
  (uma Câmara pequena, um prefeito), o espaço que sobra antes do rodapé é dividido entre os blocos. As fotos ficam no próprio site
  (`site/fotos/`) porque o site da Câmara não deixa outro endereço usar as fotos dele num canvas.
- **Prévia do link** (`site/og.png`, 1200×630) para WhatsApp e redes sociais.
- **Fotos do governo federal**: quem é deputado ou senador usa a foto oficial do Congresso. Os outros vêm do
  Wikimedia Commons (via Wikidata), só com licença livre e só retratos; o crédito fica em
  `site/fotos/creditos.json` e aparece no contracheque e na imagem. Quem o Wikidata não resolve pode ter a foto
  escolhida à mão em `dados/referencia/fotos_governo.json` (o arquivo do Commons e, se preciso, o corte do retrato;
  o crédito diz "recortada"). Nada com licença ND nem com licença duvidosa (foto do gov.br marcada como livre, "PD-USGov"
  em foto brasileira). Quem não tem foto aparece com as iniciais. No crédito (contracheque e imagem), "via Wikimedia
  Commons" só quando a foto vem de lá; a da candidatura (vereadores e deputados estaduais) vem do Portal de Dados
  Abertos do TSE.
- **Fotos de quem ainda não tem** (`coleta/fotos_faltam.py`, em 03/10/2026; `python3 -m coleta.fotos_faltam lista`
  mostra quem falta): Judiciário, governo federal, governadores, deputados estaduais, vereadores e prefeituras. Primeiro o
  Wikidata: item de um ser humano brasileiro, com foto, cujo nome é o curto ou o civil da pessoa e com o cargo ou a
  profissão do grupo (juiz, jurista, ministro, político...); dois itens assim (homônimos) = sem foto. A licença é conferida
  no Commons (CC BY, CC BY-SA, CC0, domínio público e a predefinição "Attribution", uso livre com crédito; nunca ND); foto
  mais larga que alta sai do centro, com "recortada" no crédito, e as fotos novas foram conferidas a olho (as de grupo
  em que não dá para saber quem é a pessoa ficam em `RECUSADAS`). Depois, o TSE: a candidatura de 2024 (vereador,
  prefeito, vice) ou de 2022 (de governador a deputado), quando o nome civil é exatamente o de um único candidato do
  lugar. Nos arquivos do site, só `f` e `fc` mudam (`preencher()`).
- **Google Analytics só em produção** (desde 03/10/2026): o `<head>` do `index.html` só carrega o gtag quando o endereço
  é `contasdopoder.com` (com ou sem `www`). Em `localhost`, nas prévias do Cloudflare Pages (`*.pages.dev`) e nos testes o
  gtag nem existe: nenhuma visita e nenhum evento (nem o `velocidade`, que nem começa a medir) vão para o Analytics. Em
  produção nada muda: mesma tag, mesma configuração, mesmos eventos. `publicacao/testes/rodar.mjs` confere os dois lados
  (o gtag carrega em `contasdopoder.com` e `www.contasdopoder.com` e em mais nenhum nome, e nenhuma página testada pede o
  Google Analytics). Visitas de `localhost` que chegaram antes dessa data ficam nos relatórios com o nome de host
  `localhost`: dá para filtrar.
- **Google Analytics** (`G-MK65PM0MCZ`). Eventos: `ver_parlamentar` (com a origem: busca, busca_topo, guia, estado,
  ranking, comparar, link ou navegação), `trocar_periodo`, `compartilhar` (método: enviar_imagem, copiar_imagem,
  baixar_imagem, whatsapp, copiar_texto ou copiar_link; `conteudo`: parlamentar, governador ou cidade; `onde`: topo,
  depois_contracheque, flutuante, secao ou fim; depois_numeros até 01/10/2026), `abrir_compartilhar` (abriu a janela da imagem, com
  `onde` e `conteudo`), `comparar`, `ranking`, `ranking_completo`, `ver_estado` e `guia` (ao abrir, com a origem: botao ou
  busca_topo, quando a pessoa escolhe o estado na busca do cabeçalho).
  Busca e listas: `abrir_busca` (a lupa do cabeçalho fixo, com a página em que a pessoa estava; quem escolhe um nome por
  ali chega com a origem `busca_topo`) e `abrir_lista` (listas que começam fechadas: `ministros`, `governadores`,
  `vice_governadores`, `cidades` com a UF, `secretarios`, `subprefeitos` e `sairam_prefeitura`).
  Busca sem resultado (desde 08/10/2026): `busca_sem_resultado`, quando a busca por nome (página inicial, cabeçalho ou Comparar) não
  acha nenhum nome igual (mesmo que sugira nomes de grafia parecida), com o `termo` digitado, sem acento e em minúsculas, uma vez por termo,
  4 s depois de a pessoa parar de digitar ou quando sai do campo (antes eram 1,5 s e cada pausa de quem digita devagar mandava um pedaço do
  nome: "joel be", "joel ben"...).
  Só vai o que tem cara de nome: letras, espaço, ponto, apóstrofo e hífen, de 3 a 50 caracteres, até 6 palavras e nenhuma com 26
  letras ou mais (`termoMedivel`, no `app.js`). O que tem número, `@`, endereço de site ou texto colado não é enviado, nem cortado:
  some. É uma lista branca de propósito, para o Analytics não receber CPF, telefone nem e-mail (antes, o filtro só barrava `@` e três
  dígitos seguidos, e deixava passar, por exemplo, dígitos em grupos de um ou dois e texto longo). Para ver no Analytics, `termo`
  precisa ser registrado como dimensão personalizada (escopo: evento). Testes: `busca-sem-resultado` no `rodar.mjs` e o bloco
  "Busca sem resultado" do `regras.mjs`.
  Busca tolerante (`ligarBusca`, `encontrar`, `encontrarGov` e `encontrarCidades` no `app.js`, funções puras entre as marcas `BUSCA-INICIO` e
  `BUSCA-FIM`): sem nenhum nome igual, o campo mostra até 5 "Nomes parecidos" (só para escolher; o Enter sozinho não abre nenhum), pela grafia pelo
  som (k/c, w/v, y/i, h mudo, letra dobrada: Nicolas/Nikolas) e por até 2 letras de diferença conforme o tamanho da palavra, com a primeira letra
  igual. O cargo no feminino vale ("deputada", "prefeita"), "de/da/do" não conta, "prefeitura de caj" acha a cidade pelo nome, "governador sp" e "SP"
  (em maiúsculas) levam ao governo do estado. Só pessoas já carregadas na busca (as do interior não entram). Testes: `busca-parecidos` no `rodar.mjs` e
  "Busca tolerante" no `regras.mjs`.
  Também, no "Encontrou um erro?": `abrir_fonte` com `onde: erro` (clique num link da fonte), `abrir_reportar_erro`
  (abriu "A fonte mostra outro valor?") e `reportar_erro` (clique no e-mail); e `ver_correcoes`.
  Índice de Transparência: `ver_indice` (abriu `/indice`, com a origem: link ou navegação) e `abrir_indice` (abriu um
  estado no índice, com a `uf` e, desde 01/10/2026, a `situacao`: `completo`, se o estado está no ranking, ou `parcial`,
  se está na lista dos que têm algum bloco a conferir; todos os blocos do estado abrem juntos).
  Deputados estaduais (sem evento novo): `ver_parlamentar` e `compartilhar` com `casa: deputado estadual` e, na
  origem, `assembleia` (a lista da página do estado); `ranking` com `casa: assembleia_<UF>`; `abrir_lista` com
  `assembleia_<UF>` e `assembleia_sairam_<UF>`; `guia` com `etapa: assembleia_<UF>`.
  Números da abertura (desde 02/10/2026): cada um leva ao seu grupo e manda `abrir_numero` com o `grupo`
  (`deputados_senadores`, `governo`, `governadores`, `judiciario`, `deputados_estaduais`, `vereadores`, `prefeituras` e,
  desde 03/10/2026, `atualizacao`: o 8º quadro, "último mês dos dados · atualizado em DD/MM", que leva a `/atualizacao`;
  a data é a mais recente entre os arquivos de dados e a `situacao.json`, posta pelo `gerar.mjs` em
  `<meta name="dados-atualizados">`, e é a mesma do "Gerado em" do rodapé):
  desde 25/12/2026, os de deputados e senadores, governo federal e governadores são links para a página do grupo
  (`/deputados-federais`, `/ministros`, `/governadores`), como o do Judiciário (`/judiciario`); os de deputados estaduais,
  vereadores e prefeituras, sem lista nacional, abrem o ranking já no grupo (os do estado escolhido ou de SP). Abaixo do "No Brasil" ficam as listas por cargo e a
  página do governador de cada estado (`atalhosHTML` no `gerar.mjs`, `secAtalhos` no `app.js`). "Deputados estaduais" leva a
  `/indice#assembleias`: o bloco no fim da lista do índice com o link das 27 páginas `/deputados-estaduais/<uf>`. Na página inicial, o
  Judiciário mostra os presidentes
  dos tribunais e o PGR e, apagados, os outros ministros do STF (`abrir_lista` com `judiciario_stf`).
  Judiciário (desde 02/10/2026): `ver_judiciario` (abriu `/judiciario`, com a origem); `ver_parlamentar`, `trocar_periodo`
  e `compartilhar` com `casa: judiciario`; `abrir_detalhe` com `categoria: mes_judiciario` (abriu um mês do contracheque);
  `abrir_lista` com `judiciario_sairam_<SIGLA>`. No evento `velocidade`, `pagina` pode ser `judiciario`.
  Dados abertos (desde 02/10/2026): `ver_dados_abertos` (abriu `/dados-abertos`, com a origem) e `baixar_dados` (clicou
  num arquivo da página, com o `arquivo`); os links para o GitHub e o Internet Archive saem como `abrir_github` e
  `abrir_fonte` com `onde: dados-abertos`. No evento `velocidade`, `pagina` pode ser `dados_abertos`.
  Atualização dos dados (desde 02/10/2026): `ver_atualizacao` (abriu `/atualizacao`, com a origem), `baixar_dados` com
  `situacao.json` e `abrir_fonte` com `onde: atualizacao` (clicou no link de uma fonte). No evento `velocidade`,
  `pagina` pode ser `atualizacao`.
  Sobre e privacidade (desde 03/10/2026): `ver_sobre` (abriu `/sobre`, com a origem); o link da extensão de desativação do
  Google Analytics sai como `abrir_fonte` com `onde: sobre` (ou o id da seção). No evento `velocidade`, `pagina` pode ser `sobre`.
  Interior da Paraíba e do Ceará (desde 02/10/2026, sem evento novo): `abrir_lista` com `interior_sairam_<UF>`
  (vereadores que passaram pela Câmara), `interior_secretarios_<UF>` e `interior_sairam_prefeitura_<UF>`.
  Governadores e vices como pessoas (desde 02/10/2026, sem evento novo): `ver_parlamentar`, `trocar_periodo` e
  `compartilhar` com `casa: governador`; na origem, `governador` (o link da página do estado para a da pessoa); e
  `ver_governador` com a origem `pessoa_governador` (o link da página da pessoa para a do estado).
  Viagens do governador e do vice (desde 03/10/2026): a seção "Viagens" da página da pessoa (`secViagensG`, só nos estados
  com `e.vgf`: AM, MG, PB, SE e SP) lê `e.vg`/`e.vgf` de `governadores.json` (nenhum arquivo novo); diárias e passagens
  ficam à parte do que vai para o bolso, só dentro do mesmo estado (sem comparação nem ranking entre estados), e o
  `abrir_detalhe` com `categoria: viagens_governador` conta a abertura da tabela mês a mês. Quem não tem viagem na
  fonte mostra "a fonte não mostra viagem"; as colunas de passagens e de outros só aparecem onde a fonte as tem.
- **Velocidade nos aparelhos de quem visita** (desde 01/10/2026): o evento `velocidade`, um por visita, enviado quando a
  pessoa sai da página ou troca de aba pela primeira vez. Leva os três números que o Google usa para dizer se um site é
  rápido (Core Web Vitals), medidos pelo próprio navegador: `lcp_ms` (quando o maior bloco de texto ou imagem da primeira
  página apareceu; bom até 2.500 ms, ruim acima de 4.000), `cls` (quanto a primeira página pulou enquanto carregava; bom
  até 0,1, ruim acima de 0,25) e `inp_ms` (quanto o site demorou para responder a um toque, clique ou tecla, no pior caso
  da visita; bom até 200 ms, ruim acima de 500). Cada um vem com a faixa (`lcp_faixa`, `cls_faixa`, `inp_faixa`: `bom`,
  `melhorar` ou `ruim`), e `pagina` diz o tipo da primeira página (`inicio`, `politico`, `governador`, `cidade`,
  `indice` ou `correcoes`). LCP e CLS param de contar quando a pessoa vai para outra página do site; o INP vale para a
  visita inteira. O navegador que não mede um dos números (o Safari não mede todos) só não manda aquele, e a página
  aberta em segundo plano não manda nada. O código fica no começo do `site/app.js` (`VEL`).
  Para ver no Google Analytics, é preciso registrar os parâmetros uma vez (Administrador > Definições personalizadas):
  `pagina`, `lcp_faixa`, `cls_faixa` e `inp_faixa` como dimensões personalizadas (escopo: evento); `lcp_ms` e `inp_ms`
  como métricas personalizadas em milissegundos e `cls` como métrica padrão. O Analytics mostra soma e média dos números,
  não percentis: o jeito de ler é contar os eventos por faixa (por exemplo, numa exploração com o evento `velocidade`,
  as linhas por `pagina` e as colunas por `lcp_faixa`). O Google considera o site bom quando 75% das visitas estão em
  `bom` nos três. A `situacao` do `abrir_indice` também precisa ser registrada como dimensão para aparecer nos relatórios.

## Erros e correções

- No fim de cada página (político, governador, cidade), o bloco **"Encontrou um erro?"** leva primeiro às fontes
  oficiais daquela página (página oficial do político, lei e folha do governador, Siconfi para a cidade). Se a fonte
  mostra o mesmo valor, quem corrige é o órgão (ouvidoria ou LAI). Só se a fonte mostra outro valor ("A fonte mostra
  outro valor?", que abre ao toque) aparece o e-mail para contato@contasdopoder.com, já com o endereço da página.
- O que for corrigido entra, à mão, em `site/dados/correcoes.json` e aparece em
  [contasdopoder.com/correcoes](https://contasdopoder.com/correcoes): a data, o que estava errado, o que mudou e as
  páginas afetadas (`paginas`: o id do político, como `dep-204558`, `governador/al` ou `cidade/<código IBGE>`, como
  `cidade/3550308`). `publicacao/gerar.mjs` monta a página pronta; um código de cidade que não existe fica sem link e
  não derruba o build.
- A página afetada avisa o visitante: no começo do bloco "Encontrou um erro?" aparece "Esta página já foi corrigida."
  (ou "já foi corrigida N vezes"), com a data e o título de cada correção e o link para `/correcoes`. O `gerar.mjs`
  grava em `publicar/avisos.js` as páginas citadas em `correcoes.json` (os ids com o mesmo começo saem juntos, `ver-3304557-:390,290`; nos ids com nome,
  `gov-` e `jud-`, o começo é só o primeiro pedaço, `gov-:mg-romeu-zema,mg-mateus-simoes`) e as fontes
  fora de dia; o `index.html` o pede antes do `app.js`, com a versão no endereço (`publicacao/versao.mjs`), e nada disso vai no `<head>` das páginas. Só
  nas páginas da lista o `app.js` baixa o `correcoes.json`. Se o `avisos.js` não abre, o `app.js` pede mais uma vez (a linha "Dados até X" da fonte
  fora de dia entra quando ele chega) e, para o aviso de correção, baixa o `correcoes.json` direto. O resumo do `lastmod.json` ignora o pedido do
  arquivo. Se o `correcoes.json` não carrega, o aviso some sem erro. Testes: `avisos-*`, `correcoes`, `cidade-com-correcao`, `senador-com-correcao` e `cidade-sem-correcao` no `rodar.mjs`; os
  três tipos de página e o código inexistente, num build à parte, no `regras.mjs`.
  A página `/balanco` também entra (id `"balanco"` em `paginas`): link "Balanço 2023–2026" na `/correcoes` e o mesmo aviso,
  em seção própria no fim da página.

## O que já foi conferido

- Cota do Senado: nossa soma bate **ao centavo** com o total oficial em 324 de 324 comparações (senador × ano).
- Cota da Câmara: 37 de 40 comparações da amostra batem ao centavo; as outras 3 diferem até 1,5%.
- Auxílio-moradia da Câmara em 2026: bate ao centavo com o total do site.
- Presença e projetos (03/10/2026; deputados Laura Carneiro, Zucco, André Fufuca, Marcelo Nilo e Augusto Puppio;
  senadores Alan Rick, Paulo Paim, Renan Filho, Augusta Brito e Damares Alves): a presença na Câmara bate dia a dia com
  o serviço oficial por deputado (`ListarPresencasParlamentar`); as votações do Senado batem ano a ano com a consulta por
  senador; primeiro autor e normas batem com a API da Câmara (autores e situação de cada proposição) e, no Senado, com
  o serviço de autorias do senador e a norma gerada no detalhe de cada processo.

## Pendências conhecidas

Veja `metadados.json` → `pendencias`. As principais:

1. **Câmara:** de ago/2025 a 11/2026, as passagens compradas pelo sistema da Câmara (SIGEPA) ficaram fora dos arquivos
   de dados abertos (cerca de R$ 4 milhões por mês); nos arquivos baixados em 29/12/2026, elas voltaram. Completamos cada
   mês com a diferença para o total mensal do site oficial, só com o total lido depois do arquivo anual daquele ano (da
   primeira cópia com o conteúdo de agora, `camara.hora_do_conteudo`): o total mais velho desfaria o que entrou no arquivo
   depois dele. A coleta relê o total mais velho que o arquivo, também
   nos anos que já não são relidos, e, sem a hora das duas leituras, o mês fica sem complemento, com aviso
   (`metadados.json` → `camara_cota_site_velho`). A consulta mensal mostra sem o sinal o mês só com créditos: quando o
   total dela é o valor da soma negativa dos arquivos sem o sinal (até 5% de diferença, uma nota lançada entre as duas
   leituras), vale o total com o sinal de menos (`padronizar.total_do_site`). Nesses mesmos arquivos, o sinal do valor líquido mudou (os reembolsos passaram a vir
   negativos): o robô reconhece o formato de cada arquivo e para a coleta da Câmara se não for nenhum dos dois conhecidos
   (`camara.formato_cota`).
2. **Senado:** o custo dos assessores é uma **estimativa** (liga a folha de pagamento à lotação atual de cada
   comissionado, pelo nome). Cada mês é ligado uma vez só (cache `folha_v4`); desde 12/2026, a lista de comissionados
   da API não traz a lotação de quem saiu, e uma releitura dos meses antigos com a lista do dia perderia essas pessoas.
   Na montagem, enquanto a regra da equipe for a mesma, todo mês fechado que está na base do último commit fica como nela,
   subindo ou caindo (`padronizar.segurar_equipe_senado`): no uso normal o mês fechado não é relido, e uma diferença ali só
   vem de uma releitura com a lista do dia (que também poria o assessor que mudou de gabinete na cadeira nova, contado duas
   vezes). O mês fechado que falta nessa base entra pela releitura. A situação e a conferência avisam das diferenças, dos
   meses novos e de quando a base do último commit não pôde ser lida, sem travar a rodada.
3. **Câmara:** o 13º, as férias, os acertos, as diárias e a ajuda de custo dos deputados vêm do contracheque
   detalhado de cada mês, lido aos poucos (ver "Robôs e robots.txt"); enquanto a leitura não chega ao começo da
   legislatura, os meses mais antigos ficam sem eles (o site diz desde quando entram).
4. **Governadores:** o mês a mês pela folha em 24 estados. Faltam o Amapá e o Mato Grosso (a consulta pede CAPTCHA,
   que não contornamos) e o Tocantins (o portal só funciona clicando na página). No Pará, a consulta pública deixou de
   mostrar a governadora e o vice a partir de abril de 2026.
5. **Prefeituras:** Belo Horizonte e João Pessoa (portais bloqueiam robôs), Macapá (portal de
   terceiro) e as outras capitais ainda não foram feitas. No Rio, só prefeito e vice (a folha não diz o cargo).
6. **Câmara Municipal do Recife:** a consulta da Verba Indenizatória está com erro no site da Câmara; os meses
   afetados ficam de fora até ela voltar (o robô tenta de novo toda semana).

## Fontes

- Câmara: [API de dados abertos](https://dadosabertos.camara.leg.br/swagger/api.html),
  [arquivos da cota](https://www.camara.leg.br/cotas/), página principal de cada deputado (verba de gabinete),
  [moradia](https://www.camara.leg.br/moradia/detalhamento), as páginas de remuneração, de contracheque detalhado e
  de pessoal de gabinete de cada deputado e o
  [Decreto Legislativo 172/2022](https://www2.camara.leg.br/legin/fed/decleg/2022/decretolegislativo-172-21-dezembro-2022-793529-publicacaooriginal-166604-pl.html)
  (subsídio).
- Câmara, presença e projetos: [serviço de presença por dia](https://www.camara.leg.br/SitCamaraWS/sessoesreunioes.asmx)
  e [arquivos anuais de eventos, proposições, autores e temas](https://dadosabertos.camara.leg.br/swagger/api.html#staticfile).
- Senado: [dados abertos legislativos](https://legis.senado.leg.br/dadosabertos/docs/) (inclui as votações nominais e
  os processos de cada autor) e [administrativos](https://adm.senado.gov.br/adm-dadosabertos/swagger-ui/index.html).
- Governadores: leis e decretos legislativos das assembleias, diários oficiais, folhas de pagamento e tabelas
  oficiais dos estados (o link de cada valor está em `dados/governadores/governadores.json`).
- Prefeituras: [São Paulo](https://dados.prefeitura.sp.gov.br/dataset/remuneracao-servidores-prefeitura-de-sao-paulo),
  [Recife](https://dados.recife.pe.gov.br/dataset/servidores), [Fortaleza](https://dados.fortaleza.ce.gov.br/dataset/servidores),
  [Vitória](https://dadosabertos.vitoria.es.gov.br/),
  [Porto Alegre](https://portaltransparenciapmpa.procempa.com.br/portalpmpa/fpRemuneracaoPesquisa.do?viaMenu=true),
  [Salvador](https://transparencia.salvador.ba.gov.br/#/RemuneracaoDadosFuncionais),
  [Curitiba](https://www.transparencia.curitiba.pr.gov.br/meta4/servidores.aspx?quadro=),
  [Natal](https://transparencia.natal.rn.gov.br/servidores) e
  [Rio de Janeiro](https://transparencia.prefeitura.rio/servidor-municipal/remuneracao/).
- Renda de quem trabalha no Brasil ("ganha mais que X% dos brasileiros que trabalham"): microdados dos 4 trimestres
  mais recentes da [PNAD Contínua do IBGE](https://www.ibge.gov.br/estatisticas/sociais/trabalho/9173-pesquisa-nacional-por-amostra-de-domicilios-continua-trimestral.html?t=microdados)
  (rendimento mensal habitual de todos os trabalhos, pessoas ocupadas com renda, em salários mínimos de cada ano);
  o cálculo está em `coleta/renda.py` e o resultado em `dados/referencia/renda_trabalho.json`.

## Cópias públicas e preservação

Os dados não dependem do site: a página `/dados-abertos` diz onde estão as cópias e lista cada arquivo de
`site/dados/` com o tamanho e a impressão digital (SHA-256), para qualquer cópia poder ser conferida
(`sha256sum dados.json`); mostra também como refazer tudo do zero (clonar, `python3 coletar.py tudo`,
`node publicacao/gerar.mjs`). O `gerar.mjs` grava a lista em `publicar/dados/manifesto.json` (`COPIAS` e
`DESCRICAO_ARQ`, no próprio `gerar.mjs`: uma cópia nova é uma linha em `COPIAS`). O rodapé de todas as páginas leva
para lá.

Cópias fora do repositório (a fazer uma vez, pelo dono da conta):

1. **Zenodo** (CERN): feito em 02/10/2026. Cada versão (release) publicada no GitHub vira uma cópia permanente, com
   DOI: uma por mês. `COPIAS` usa o DOI de todas as versões (10.5281/zenodo.23109646), que leva sempre à versão mais
   nova; a versão `2026-10` tem o DOI 10.5281/zenodo.23109647.
2. **Software Heritage**: feito em 02/10/2026 (primeira cópia). `COPIAS` usa o endereço sem data
   (`archive.softwareheritage.org/browse/origin/?origin_url=https://github.com/jflaloux/contas-do-poder`), que mostra
   a cópia mais nova; o Zenodo também manda cada versão para lá.
3. **Espelho no Codeberg**: feito em 02/10/2026 (https://codeberg.org/jflaloux/contas-do-poder). Cada `git push` manda
   a versão para o GitHub e para o Codeberg ao mesmo tempo; não é um espelho que se atualiza sozinho (o Codeberg
   desativou os espelhos que puxam sozinhos, pull mirror, e no GitLab isso é recurso pago). Está em `COPIAS`.
4. **Internet Archive**: "Save Page Now" (web.archive.org/save) nas páginas principais.
5. **Contas**: verificação em duas etapas no GitHub, no Cloudflare e no registro do domínio; bloqueio de transferência
   do domínio ligado.

## Sobre e privacidade (`/sobre`)

Texto curto, em linguagem neutra, para quem quer saber o que é o site, que dados das pessoas ele mostra, o que o Google
Analytics mede, como não ser medido e como pedir correção ou retirada. O texto está em `site/sobre.json` (uma fonte só):
o `app.js` o lê (`secSobre`) e o `gerar.mjs` faz com ele a página pronta em HTML (`publicar/sobre.html`); dentro do texto
só existe `[texto](endereço)`, para links. Está no rodapé de todas as páginas e em `/dados-abertos`. O que a página afirma
e onde conferir: sem cookies próprios (nenhum `document.cookie` nem armazenamento no `app.js`; o teste `rodar.mjs` confere
que o site não cria cookies; os do Google Analytics só existem em `contasdopoder.com`), medição só em produção
(`index.html`), CPF e fornecedor pessoa física como no `CLAUDE.md`, letras do próprio site (`site/fontes/`, nada pedido ao Google; o teste confere que o site não pede nada de fora) e
hospedagem no Cloudflare Pages. A base legal escrita é o legítimo interesse (LGPD, art. 7º, IX). Quem é o controlador aparece como
"Contas do Poder (contato@contasdopoder.com)": se o nome do responsável entrar, é só mudar o `sobre.json`. Mudou algo
dessa lista (um serviço novo, um cookie, outro dado coletado)? Atualize o `sobre.json` junto, com a data. O texto é simples e deve ser revisto por quem responde pelo site antes de cada mudança publicada.

## Para a imprensa (`/imprensa`)

Página curta e neutra para quem vai citar os dados (pedido do revisor externo, aprovado em 04/10/2026): o que é o site, o método em poucas
linhas com os links de `/sobre`, `/atualizacao`, `/correcoes` e `/dados-abertos`, a licença CC BY 4.0 e o modelo de citação ("Contas do Poder
(contasdopoder.com), a partir de <fonte oficial>, consultado em <data>."), o contato, que o site descreve o que as fontes mostram, sem juízo, e que
erros são corrigidos e registrados. Sem o nome de ninguém e sem link para o usuário do GitHub: o código é apontado por `/dados-abertos`. Mesmo
mecanismo da `/sobre`: o texto está em `site/imprensa.json` (mesmo formato; `secSobre(IM, "imprensa")` no `app.js`, e o `gerar.mjs` faz `publicar/imprensa.html`),
o endereço `imprensa` está em `RESERVADOS` (`coleta/enderecos.py`), a página está no rodapé de todas as páginas e na `/sobre`, e custa 2 arquivos no
Cloudflare Pages. O `regras.mjs` confere o HTML pronto (links, licença, citação, sem nome e sem GitHub) e o `rodar.mjs` abre a página.

### Textos do site que dependem dos dados (`data-dado`)

Contagens e coberturas escritas à mão envelhecem (o Judiciário continuou "fora das páginas do site" e a Paraíba e o Ceará, os "únicos" do interior, muito depois
de isso deixar de ser verdade). No `site/index.html`, o que vem dos dados é `<span data-dado="chave">valor de reserva</span>`: o `gerar.mjs`
(`VALORES_DADO`) troca o valor de reserva pelo que `site/dados/` diz (número de câmaras e de vereadores, as capitais com vereador por vereador e com
Prefeitura, quantos estados têm a folha mês a mês e quais ficam de fora, os estados do interior "por cargo"), e o valor de reserva vale quando o
`site/` é aberto sem o build. O número de câmaras da seção de vereadores do `app.js` vem do arquivo das cidades. Os textos de `DESCRICAO_ARQ`
(`/dados-abertos`) que citam contagem usam os dados também. O que não dá para gerar (a razão de cada estado ficar sem folha, o que cada capital publica) fica
escrito à mão, e o `regras.mjs` falha se os dados mudarem de um jeito que o texto fixo não prevê (por exemplo, outro estado entrar em `interior/`). Assunto novo com
número no texto: um `<span data-dado>` e uma linha em `VALORES_DADO`, e o teste. A pendência da verba que uma Câmara não deixa ler (`<li id="pendencia-verba">`, "O que ainda falta") também vem dos dados: `verba-fora`, calculado
pelo `gerar.mjs` com o `verba_fora` de cada cidade em `camaras.json` (hoje Maceió e Recife, 2025 e 2026), e o `<li>` sai do HTML quando nenhuma cidade tem. O teste confere a
cobertura que existe DE VERDADE (nenhum vereador dessas cidades tem despesa `c` nos anos de fora; e nenhuma cidade com `verba_nome` e sem despesa fica sem a pendência),
e não o limite legal da verba (`verba_mes`, que existe mesmo sem despesas: a pendência do Recife saiu por engano em 04/10/2026 por isso). O limite mensal da verba na página do vereador e da cidade vem de `meta.cidades[cod].verba_mes` (valor por ano); se o limite muda no meio de um ano, os dados trazem também `verba_vigencia` (`[[desde AAAAMM, valor], ...]`, só quando há mais de uma vigência) e o texto diz cada valor com o período ("até R$ 100 por mês de jan a ago/2025 e R$ 120 desde set/2025"); sem o campo, ou com mudança só na virada do ano (São Paulo hoje), o texto por ano não muda (`vigenciasVerba` e `textoVigenciasVerba` no `app.js`; testes `verba-*` no `rodar.mjs`). A frequência de atualização escrita nos textos
(`/imprensa`, `/sobre`, `/atualizacao`, `/dados-abertos`, notas das páginas de estado e do índice) segue a de verdade: as fontes que abrem de fora do Brasil, toda semana (GitHub, terça);
as que só abrem do Brasil, uma vez por mês; a fonte congelada tem a frase própria dela em `/atualizacao` (nova tentativa só onde o `situacao.json` diz); na dúvida, "a cada rodada de atualização"

## Presença e projetos na página do deputado federal e do senador

Um bloco "Presença e projetos" (`secAtividade`, no `app.js`), lido de `site/dados/atividade.json` (um arquivo; o `gerar.mjs` o põe
em `<link rel="preload">` só nas páginas de deputado e senador; a página de "tudo junto" de quem foi ministro usa o registro
do mandato). Regras do bloco: "X de Y", sem porcentagem, sem cor, sem ranking, sem média do grupo e sem somar os tipos num total
de projetos. A **presença da Câmara** é por dia com sessão deliberativa no Plenário e a do **Senado**, por votação nominal
(o Senado não publica a presença por sessão nos dados abertos): nunca aparecem lado a lado nem se comparam, e o texto de cada
casa diz qual é a conta ("em que estava no mandato": suplente e ex-ministro têm poucos dias). Os **projetos** (PL, PLP, PEC, PDL e
projeto de resolução, desde 01/02/2023) vão em tabela por tipo, separando "homenagens e datas" dos "demais", cada grupo com os que
viraram norma; a lista dos que viraram norma tem o link de cada um e a marca "homenagem ou data" em texto. Uma nota diz a regra de
"homenagem ou data" (vem do `meta.regra_homenagem`), que a norma fica com o projeto principal e, no Senado, que a PEC lista como
autores todos os que assinaram. No celular a tabela vira um bloco por tipo (`.tabela-projetos`), sem rolagem para o lado. Se o `atividade.json` não carregar (404, rede ou formato errado), a seção diz "Não foi possível carregar a presença e os projetos agora" com um botão "Tentar de novo" e **para de pedir** (`ATIV.falhou`; "carregando" e "falhou" são coisas diferentes: antes, a promessa resolvia com null, a seção se recriava e pedia de novo, em ciclo, e a página podia travar). Os bens declarados (`BENS.falhou`) somem em silêncio no mesmo caso. Os testes simulam o arquivo ausente (404) e quebrado, e limitam quantas vezes o arquivo é pedido. O teste
do site confere um deputado (Laura Carneiro) e um senador (Alan Rick): os textos de cada casa, que não há "%" e que a conta de uma
casa não aparece na outra.

## Interior do ES, de PE e do RJ na página da cidade (valor por cargo)

Nesses três estados o Tribunal de Contas só publica o **total pago a um cargo** e **quantas pessoas** estavam nele, não o
valor de cada pessoa (`site/dados/interior-cargo/<uf>.json`, outro formato que o de `interior/`, da Paraíba e do Ceará: não
misturar as pastas). A página da cidade diz o que isso é: "em média, o total pago ao cargo dividido por N pessoas", nunca "o
vereador recebe". Por isso, para essa média: sem o selo "passa do teto", sem "ganha mais que X%", sem comparação com cidades
de outro tipo e sem página nem arquivo por pessoa (o app só baixa o arquivo do estado da cidade aberta; a lista dos estados
vai em `<meta name="dados-interior-cargo">`, posta pelo `gerar.mjs`; o Cloudflare não ganha nenhum arquivo além dos 3 do
dados). No `app.js`: `vereadoresCargo` (a Câmara: a média por vereador, o total do último mês e quantas pessoas, quem está
no cargo no ES e em PE, o teto só como referência, a tabela mês a mês com o 13º, as férias e a parte indenizatória no ES)
e `secPrefeituraCargo` (prefeito e vice no ES e em PE: com uma pessoa só no cargo, o total é o valor dela). No RJ a fonte diz
"agente político" e não tem nomes (continua a lista dos eleitos do TSE). Cidade sem o valor típico (`vm`), como Cariacica
(23 pessoas para 19 cadeiras), mostra só o total e a quantidade. Recife (`camaras.json`) e Vitória (`prefeituras.json`, só
o prefeito) usam os dados próprios. O texto da página pronta e o de compartilhar dizem "em média" e o tribunal. O teste do site
tem uma cidade de cada estado (Vitória, Cariacica, Abreu e Lima, Águas Belas e Laje do Muriaé) e falha se aparecer "passa do
teto" ou "ganha mais que" nelas.

## Atualização dos dados (`/atualizacao`)

A página mostra, para cada uma das fontes do site, até que mês vão os dados (`Dados até`), o dia da última coleta que
deu certo e a situação: em dia, atraso da própria fonte (com o motivo), atrasada ou coleta que falhou. Lê
`site/dados/situacao.json`, a versão pública de `dados/processados/situacao.json` (feita pelo agente dos dados no fim de
cada rodada, sem erro técnico nem caminho de arquivo); a frase de cada situação vem pronta do arquivo. O `gerar.mjs`
faz a mesma página em HTML (`publicar/atualizacao.html`) e o `app.js` a redesenha (`secAtualizacao`). Ligada ao rodapé
de todas as páginas e a `/dados-abertos`. O endereço é fixo: o nome `atualizacao` tem de estar em
`RESERVADOS` de `coleta/enderecos.py` (os nomes de página que nenhuma pessoa pode ter). Custo no Cloudflare Pages: 2 arquivos
(`atualizacao.html` e `dados/situacao.json`).

Nas páginas das Assembleias (`secAssembleia`), quando os deputados no cargo são em número diferente das cadeiras, uma
nota diz só o que a fonte mostra (`notaCadeiras`): Goiás (uma vaga aberta desde 26/09/2026) e Alagoas (a folha paga mais
subsídios do que há cadeiras) têm texto próprio, que some quando os números voltam a bater.

### O que mudou nesta rodada (chave `rodada` do `situacao.json`)

No topo de `/atualizacao`, logo abaixo da data da lista (`blocoRodada`, no `app.js`; o `gerar.mjs` faz o mesmo na página pronta), um
bloco resume a rodada semanal (a que começa na terça) comparada com a anterior, pela chave `rodada` do arquivo (`semana`,
`anterior`, `quebrou`, `voltou`, `continua`, com ids de `fontes`): "Rodada de 06/10/2026, comparada com a de 29/09/2026:" e três
itens ("2 fontes passaram a ter problema (...)", "1 voltou (...)", "nenhuma continua com problema"), cada nome com link para a
linha da fonte na lista (id `fonte-<id>` nas tabelas dos grupos; na lista "não estão em dia" a fonte se repete, então sem id). Sem
nenhuma mudança: "Rodada de ...: nenhuma mudança desde a de ...". Sem a chave ou com `anterior` nulo (a primeira rodada, o caso do
arquivo de 03/10/2026), o bloco não aparece. O atraso da própria fonte e as fontes congeladas não contam como problema, e a nota
embaixo diz isso. O teste liga uma rodada de mentira na resposta do arquivo (nomes de fontes reais) e confere o texto, que os links
levam à linha e que o arquivo real, sem rodada anterior, não mostra o bloco.

### Bens declarados à Justiça Eleitoral (`bens.json` e `bens-interior/<uf>.json`)

Um bloco "Bens declarados à Justiça Eleitoral" (`secBens`, na página da pessoa, e `secBensInterior`, na página da cidade do interior;
`app.js`) mostra o que a pessoa declarou ao TSE ao se candidatar (2018, 2022 ou 2024, conforme o mandato). **Os arquivos só existem a
partir de 26/10/2026** (regra eleitoral; o `dados` não os grava antes): o `gerar.mjs` põe `<meta name="dados-bens" content="br ce pb ...">`
com o que existe (`br` = `bens.json`, e as UFs de `bens-interior/`), e **sem os arquivos nada aparece, nem título nem aviso**, e o app nem
pede o arquivo (hoje é assim). Com eles: na página de quem tem registro (dep-, sen-, gov-, est-, ver-, pre-), o bloco fica à parte, depois
de "Comparar" e antes de "Compartilhar", sem botão no menu das seções; o `gerar.mjs` põe `bens.json` no preload só nessas páginas. **Bens de 2026 (decisão de 18/12/2026):** `bens.json` pode ter `el: {de, p: {id: registro|null}}`; desde `el.de` (dia de Brasília, no build e no navegador: `bensDoDia`) vale o registro de `el.p` no lugar do de `p` (null = sem bloco, o reeleito nunca fica com a de 2022 nem com as duas); sem registro com link do DivulgaCandContas (2026 não está em `meta.eleicao`), o link é o do conjunto de dados do TSE (`meta.fontes[ano]`, "Ver os dados no TSE"). Testes: `bens-el-*` em `rodar.mjs` e o bloco de bens em `posse.mjs`. Na
cidade do interior (CE, PB, ES, PE; o arquivo do estado só é baixado ao abrir uma cidade dele), uma lista de quem está no cargo e tem
declaração, prefeito e vice primeiro e os vereadores em ordem alfabética (nunca por valor), ligada pelo nome civil (ou o de urna, se não há
civil) como está nos arquivos da cidade. Texto: "Na candidatura de 2022, declarou ao TSE bens que somam R$ 366.907,22, em 5 itens: imóveis
...; veículos ...", só os tipos com valor; sem itens e sem total, "não declarou bens à Justiça Eleitoral"; sempre o aviso ("Declaração feita
pela própria pessoa ao se candidatar. Os valores são os informados por ela, em geral o valor de compra, e não o valor de mercado de hoje; a
Justiça Eleitoral não confere esses valores."), o link "Ver a declaração no TSE" (montado do modelo `meta.link` com `meta.regiao`,
`meta.eleicao` e o `ue` e o `sq` do registro; o formato do DivulgaCandContas é o que vier no arquivo) e o crédito (`meta.credito`). Regras: sem
ranking, "mais rico", média, comparação nem evolução; fora da imagem de compartilhar e dos números de destaque; nunca somado aos salários nem aos
gastos; só tipo e valor (sem descrição dos bens nem CPF); quem não deu para ligar a uma candidatura fica sem o bloco. Custo no Cloudflare
Pages: 5 arquivos novos (`bens.json` e 4 de `bens-interior/`, ~85 a 220 KB cada), de 14.192 para 14.197 de 20.000. O teste simula os arquivos
(a `<meta>` entra na página e a resposta do pedido é feita no próprio teste, com pessoas e nomes de verdade e valores de mentira; `simularBens`,
no `rodar.mjs`): confere o texto, o link, a ordem, "não declarou", a ausência de juízo, a página sem registro e a página sem os arquivos.

### Fontes congeladas e reserva pelo Tribunal de Contas (do `situacao.json`)

Dois usos do mesmo arquivo (`site/dados/situacao.json`), sem arquivo novo:

- **Congelada** (`situacao: "congelada"`): a fonte parou de publicar o que o site mostra (hoje, a folha do Pará e a do Rio de
  Janeiro, até mar/2026, e a Prefeitura de Campo Grande, até fev/2026). Em `/atualizacao` a situação tem a etiqueta cinza
  (`etiqueta--fora`, sem a cor de alerta: é um estado conhecido, não uma falha) e entra no "Como ler". Nas páginas afetadas
  (governador e vice do PA e do RJ, a página do estado e a Prefeitura de Campo Grande, na seção e na página da pessoa) uma linha diz
  "Folha até mar/2026: a fonte parou de publicar. O site mostra o último dado publicado (ver Atualização dos dados)" (`linhaCongelada`).
  O `gerar.mjs` põe a lista em `<meta name="fontes-congeladas" content="folhas/PA:202603 ...">` (id da fonte e último mês), e
  o `app.js` a lê dali: não pede o `situacao.json` à toa. A linha some sozinha quando a fonte deixa de estar congelada.
- **Reserva pelo Tribunal de Contas** (`reservas`, no mesmo arquivo): quando a coleta da fonte própria de uma capital falha ou
  fica atrás do tribunal, `ativa: true` faz a página da cidade usar o arquivo do tribunal no lugar da fonte própria, com um
  aviso (`avisoReserva`: "Dados do TCE-CE", o motivo, "vão até <mês>" e o link do tribunal). Hoje: Fortaleza (Câmara e Prefeitura,
  `interior/ce.json`, valor por pessoa), Câmara do Recife (`interior-cargo/pe.json`) e Prefeitura de Vitória
  (`interior-cargo/es.json`), as duas últimas com valor por cargo: "em média", sem "passa do teto" nem "ganha mais que", e
  nunca valor por pessoa e por cargo na mesma conta. O `situacao.json` só é lido nas cidades de
  `<meta name="reservas-tce">` (os códigos, postos pelo `gerar.mjs`) e o arquivo do tribunal só é baixado com a reserva ativa.
  Hoje todas estão com `ativa: false`; o teste liga uma por vez com dados simulados (`simularReservas`, no `rodar.mjs`, que
  responde o pedido do arquivo sem mexer em `site/dados/`; a Câmara do Recife ganha um vereador de mentira) e confere o
  aviso, o texto de cada tipo e o que não pode aparecer. Também confere que as páginas afetadas dizem "Folha até..." e que a
  de São Paulo (fonte em dia) não diz.

## Balanço 2023–2026 (`/balanco`)

Página de lançamento (09/11/2026), de `site/dados/balanco.json` (a coleta e as regras de cálculo estão em "Balanço do mandato", acima). O
`app.js` desenha a página (`secBalanco`, `carregarBalanco`; o `gerar.mjs` faz `publicar/balanco.html` com o título, o período, "Antes dos
números", o quadro de cada casa e as fontes, para quem não roda JavaScript). É uma página só, com filtros, e não uma por estado: custa 1
arquivo HTML (e o CSV, +1) no limite do Cloudflare. Carrega só o essencial (`<meta name="dados-leve">`, `rotaLeve()`) mais o `balanco.json`.

- **Cada casa à parte** (Câmara é o padrão; Senado em `?casa=s`): nunca uma lista com as duas. As duas abrem **por nome**: a média por mês
  favorece quem entrou tarde (os valores subiram no período) e o total do Senado inclui a equipe estimada. A ordem por **média por mês**
  continua à escolha, com uma nota de calendário acima da lista (`balNotaCalendario`; os valores do teto da verba vêm de
  `meta.teto_verba_gabinete`, se houver). No Senado, o total e a ordem são **sem a equipe estimada** (campos `t.ms`/`t.ts` do arquivo, ou conta
  local), e a equipe aparece à parte com "(estimativa)". Na ordem por total, quem tem alguma parte com menos de 3 meses (`t.ok`, ou conta local) vai
  depois das demais, com a etiqueta. Média com divisor menor que 1 mês: "—" e só o total. Filtros: estado, nome, "só quem está no cargo hoje".
  Nada por partido.
- **Por estado** (`?vista=estados`): uma linha para a casa e uma por estado, em ordem alfabética (sem ranking de estados), com a mediana da média
  por mês de cada parte ou a soma no período (`?modo=soma`) e o número de pessoas; "Ver as pessoas" filtra a lista.
- **Textos**: o período vem de `meta.faixas` ("mandato 2023–2026, de fev/2023 a <último mês>"; nunca "termina em 31/1/2027": os senadores eleitos
  em 2022 ficam até 2031), as faixas de cada parte também. "Antes dos números" (`balPontos`) são 6 frases do `app.js` e do `gerar.mjs`, em
  duplicata: mudar uma, mudar a outra. "Como ler este balanço" traz as ressalvas do arquivo (menos a primeira, "Período:", que diz o que não
  vale para os senadores), as fontes e o download do CSV e do JSON. A equipe do Senado leva o selo "estimativa" e não entra na ordem.
- **Endereços** (`history.replaceState`, sem recarregar): `?casa=s`, `?uf=SP`, `?cargo=1`, `?vista=estados`, `?modo=soma`, `?ordem=r|c|p|o|e|tt|mc|n`,
  `?dir=asc|desc`, `?q=nome` e `?pessoa=<id>` (uma pessoa só; é o endereço que o perfil e a imagem usam).
- **Entradas**: link "Balanço" no cabeçalho (`#link-balanco`; no celular a lupa fica sem o texto "Buscar" para caber), chamada na página inicial
  (`chamadaBalanco`), "ver no Balanço" no perfil de cada deputado federal e senador (`linkBalancoPerfil`, `?pessoa=<id>`).
- **Compartilhar**: imagem 1080×1350 e texto de WhatsApp de cada pessoa (`specPessoaBal`) e de cada estado e casa (`specUFBal`), com as
  mesmas peças dos perfis (`cabecaImagem`, `cartoesImagem`...). Eventos: `ver_balanco` (a rota), `filtrar_balanco` (o: casa, uf, vista, modo,
  cargo, ordem, busca...), `abrir_perfil_balanco`, `abrir_balanco_perfil` (do perfil), `baixar_dados` (`balanco.csv`/`balanco.json`) e, na
  imagem, `abrir_compartilhar` e `compartilhar` com `conteudo: "balanco"` e `tipo: pessoa|estado`.
- **Dados abertos**: o manifesto (`gerar.mjs`, `manifesto()`) passou a listar também os `.csv`; `balanco.csv` aparece em `/dados-abertos`
  (CC BY 4.0, como os JSON) e no JSON-LD com `text/csv`.
- **Testes** (`publicacao/testes/rodar.mjs`): `balanco`, `balanco-ordem-pela-media` (o primeiro da fila é o de maior média, e não o de maior
  total; poucos meses no fim), `balanco-senado`, `balanco-estados`, `balanco-pessoa`, `balanco-entradas` (perfil, cabeçalho, CSV) e
  `balanco-chamada-inicial`; os números esperados saem do próprio `balanco.json`.

## Páginas mais curtas (16/11/2026)

Medidas a 375 px (altura da página; primeiro número): `/balanco` 31.540 px para ~6.800 (a frase com a mediana a 227 px), `/` 15.603 px para ~4.800
(busca, botão e os três números na primeira tela), página de deputado 9.853 px para ~8.970 e o HTML pronto de uma pessoa, de ~57.000 para ~23.000
caracteres. Para medir de novo: abrir a página com `publicacao/testes/cdp.mjs` a 375 px (celular) e ler `document.documentElement.scrollHeight`.

- **`/balanco`**: a frase com a mediana da casa vem logo abaixo do título (muda com a Câmara/Senado), depois o resumo das ressalvas em uma linha
  e o `<details class="balanco-ressalvas">` "Ler as 6 ressalvas"; "Como ler este balanço" (as 15 ressalvas do arquivo e as fontes) também fica fechado;
  a lista abre com 20 pessoas (mais 40 por clique) e, no celular, cada pessoa é uma linha (nome, partido, estado, meses, total por mês) que abre os
  números ao toque (`tr.aberta`, botão "Ver os números"); no computador, a tabela inteira. Os endereços dos e-mails seguem iguais. O teste abre todo
  `details.balanco-ressalvas` e `details.recolher` para ler o texto: testes de altura fecham antes de medir.
- **`_headers`**: `X-Robots-Tag: noindex` só no bloco `https://contas-do-poder.pages.dev/*`. O teste (`headers-noindex-pages-dev`, no começo da
  suíte) confere que o noindex está só nesse bloco e nunca em `contasdopoder.com`. Depois do push: `curl -sI https://contas-do-poder.pages.dev/ | grep -i x-robots`.
- **`/entenda` e `/fontes`**: o `gerar.mjs` tira as seções `#entenda` e `#fontes` do modelo (o `index.html` continua sendo a fonte do texto) e faz as
  duas páginas (h1, e os h3 viram h2 com a classe `h3`). As outras páginas levam só a linha "Como os números são feitos" no fim, junto das fontes
  principais da página (`blocoErro`), e o rodapé aponta para as duas. O app busca a página (`/entenda`) quando se chega por dentro do site
  (`preencherEntenda` põe as pendências e os números da renda). O "(como?)" da comparação com a renda abre a explicação no lugar. O número de
  cidades que o app lia dali vai em `<meta name="dado-n-cidades">`. "entenda" e "fontes" já estavam em RESERVADOS.
- **Página inicial**: o título, uma linha, a busca (e o botão "Escolher pelo meu estado"), os três números (`montarTresNumeros`: deputado e senador,
  mediana de 2025 do que vai para o bolso e do custo; governador, menor e maior salário do cargo; cada um leva a `#tipico` ou `#governadores`) e a linha
  de contagens em texto (os 8 quadros viraram links numa linha). No celular, o seletor de estado do topo some (o botão faz o mesmo) e as seções longas
  (governo, governadores, tribunais, câmaras, ranking, resumo) ficam com o título e um "Ver ..." (`recolherNoCelular`; abertas no computador; `irPara`
  abre a seção ao seguir um link para ela). Testes: `inicio-primeira-tela`, `entenda-pagina`, `fontes-pagina`, `pagina-sem-glossario`, `balanco-topo`,
  `balanco-enderecos-do-email`.

## Conteúdo no HTML e caminho de links até as cidades (01/12/2026)

- **Governador no HTML.** `governadorHTML(e)` no `gerar.mjs` põe em `/governador/<uf>`, sem depender do `app.js`: trilha, o salário do cargo, do vice e do
  secretário com a lei de cada valor, o aviso de quem não recebe o subsídio (governador em exercício pago pelo tribunal, governadora que recebe como
  procuradora), quem governou desde 2023, o salário ao longo do tempo, os últimos 12 meses da folha, as notas e os links (`/governadores`,
  `/deputados-estaduais/<uf>`, `/cidades/<uf>`). Tudo sai de `governadores.json` (nada fixo: o governador atual é o do arquivo). O `app.js` desenha de novo por
  cima, com os mesmos números. `/governador/mg` e `/governador/es` tinham 20 palavras próprias fora de `<script>`; agora têm 206 e 147 (só o `<main>`: 204 de 659).
- **Sem o bloco da inicial nas páginas internas.** `pagina()` deixa vazios o título, a frase, as 8 contagens e o rótulo da escolha (o `app.js` os devolve em
  `marcarPagina` ao ir para a página inicial).
- **`/cidades` e `/cidades/<uf>`** (26 estados: o DF não tem Câmaras municipais): a lista alfabética das cidades com o link, o custo da Câmara no ano (Siconfi),
  o custo por habitante e os vereadores; sem valor na fonte, "não consta". Trilha `Início › Cidades › Estado › Cidade` em cada `/cidade/<slug>`, links no
  rodapé, na inicial e no governador. O nome `cidades` precisa estar em `RESERVADOS` (`coleta/enderecos.py`). +27 arquivos (14.821 de 20.000).
- **Pessoa e cidade no HTML (regra: o HTML não diz menos nem diferente do app).** `detalhePessoaHTML` põe o "Item por item" e as notas do app (licença, moradia,
  prefeitura, Assembleia, pagamento único) só para deputado, senador, vereador, prefeito e deputado estadual; ministro, governador, Judiciário e quem aparece
  como licenciado ficam só com o topo. Gasto não lido (`gastosNaoLidos`, nos dois códigos: Assembleias sem verba, Maceió, Recife 2026 etc.) vira "não publicados",
  nunca "R$ 0". `/cidades/<uf>` marca a cidade com custo suspeito. `testes/conteudo.mjs` compara o HTML com a página viva (roda dentro do `regras.mjs`).
- **`/brasil` ("O Brasil em números") e o bloco "No Brasil" da inicial** (C-017, fase 1): um cartão por cargo (Câmaras municipais, vereadores, deputados federais, senadores, governadores,
  deputados estaduais) com uma frase, o período, a fonte e o link da lista, mais "O que não está aqui". Tudo sai de `municipios.json`, `balanco.json` e `governadores.json` a cada build
  (`BRASIL` no `gerar.mjs`; nada fixo no código) e **nunca há total geral**: as linhas têm períodos e conceitos diferentes. A equipe do Senado vai à parte, como estimativa; os deputados
  estaduais não têm total (cada Assembleia publica uma parte). A inicial recebe só as três frases prontas na `<meta name="dado-brasil">` (o app não baixa `municipios.json` nem `balanco.json`
  para o bloco); a meta fica fora do hash do lastmod. `brasil` está em `NOME_RESERVADO` (o `dados` deve pôr em `RESERVADOS`, `coleta/enderecos.py`). Testes: `brasil-*` em `rodar.mjs`, que
  recalculam os números dos arquivos por conta própria.
  C-020 (19/12/2026): o título e a descrição de `/brasil` (e o `og:` e o JSON-LD) levam as palavras que a pessoa digita e os números do build (`BRASIL.descricao`); o bloco "No Brasil" também
  sai escrito no HTML da inicial (`brasilInicialHTML()`, dentro do `<main>`; o `secBrasil` do `app.js` desenha o mesmo bloco e o troca, e a mesma mudança de texto vale nos dois); as páginas
  `/balanco`, `/deputados-federais`, `/senadores`, `/governadores` e `/cidades` têm um link de texto para `/brasil`; a frase das Câmaras diz de que ano são as contas; o período de deputados e senadores
  é uma lista curta (`periodoDe().itens`, com tudo o que entra em cada soma); e a data é a da leitura das fontes (`DATA_ATUALIZADA`, do campo `gerado_em` dos dados, nunca a do build), também em
  `dateModified` do JSON-LD. O `<lastmod>` do sitemap segue o manifesto (`lastmod.json`), não essa data (ver "Mapa do site", que tem a exceção da posse).

## Melhorias de 30/11/2026: páginas mais curtas, títulos, páginas por cargo e mapa do site

- **Mais curto (estado, cidade e pessoa).** `recolherNoCelular(sec, id, texto, sempre)`: com `sempre`, o bloco começa fechado também no computador
  (`details.recolher.recolher--sempre`, com o botão "Ver ..."). Valem para "Os 27 governadores", "Outras câmaras", o ranking (`secRanking(..., dobra)`),
  "Mande a imagem para quem você quiser" e o passo a passo do "Encontrou um erro". Os bens da cidade do interior viram uma linha por pessoa
  (`details.bens-pessoa`: nome, total, ano; o aviso de autodeclarado fica fora do `<details>`). O botão "Compartilhar" (`botaoCompartilhar`) fica logo abaixo
  do número, no cartão: no celular abre o menu do aparelho (`navigator.share`) com o texto de "Copiar texto"; no computador copia o link; "Enviar a imagem"
  abre a janela da imagem. O rodapé tem duas linhas de links no celular (`.rodape__links`); o texto longo (`.rodape__longo`) fica só no computador e está em
  `/sobre` e `/fontes`. A 375 px: `/governador/es` 15.422 para 8.082 px, `/cidade/sao-paulo-sp` 13.988 para 7.429, `/cidade/campina-grande-pb` 16.390 para
  8.692, `/kim-kataguiri` 8.970 para 7.094.
- **Título e descrição.** `<title>` com cargo e lugar (`tituloPessoa` no `gerar.mjs` e no `app.js`, a mesma regra; `tituloCidade` para a cidade: "Vereadores de X (UF):
  quanto ganha cada um e quanto custa a Câmara" quando há o valor de cada vereador, "Câmara de X (UF): quanto custa e o teto do salário do vereador" nas outras).
  A descrição tem até ~155 caracteres, com o número primeiro (`descricaoPessoa`); o texto inteiro continua na página (`conta__texto`). O `og:title` acompanha o título.
- **Busca sem resultado.** O recado "Não temos esse nome. Vereadores e prefeitos fora das capitais aparecem na página da cidade:" com um campo de cidade
  (`.busca-vazia`, fora da lista de sugestões). "Prefeitura/prefeita/prefeito de X" já casavam com a cidade (`nomeBuscadoDaCidade`).
- **`llms.txt`** (em `site/`): o que o site é, os endereços por tipo, os arquivos de `/dados-abertos` e a licença. O resumo em HTML de cada pessoa tem "Dados até
  mês/ano" e o link da fonte oficial.
- **Mapa do site.** `/sitemap.xml` é um índice de `sitemap-pessoas.xml`, `sitemap-cidades.xml` e `sitemap-paginas.xml`. O `lastmod` só vai onde a data em que a página
  mudou é conhecida (`publicacao/lastmod.json`, ver "Mapa do site" acima; `/correcoes` e `/atualizacao` usam a data que a própria página mostra), nunca a do build: uma
  data igual em milhares de páginas faz o Google ignorar o campo. JSON-LD: `Person` com `affiliation` e, só para quem tem foto com crédito em `site/fotos/creditos.json`, `image`; `BreadcrumbList` nas páginas de pessoa
  e nas de cargo.
- **Páginas por cargo** (HTML pronto, `gerar.mjs`, sem posição numerada): `/deputados-federais`, `/senadores`, `/ministros`, `/governadores` e
  `/deputados-estaduais/<uf>` (um por estado com a Assembleia no site). Abrem com 2 a 3 linhas (salário, cota, verba de gabinete, cada uma com a fonte), a mediana de 2025 e a
  lista (nome, partido-UF, custo por mês, o que vai para o bolso, gastos), do maior para o menor custo por mês, só de quem está no cargo e teve 3 meses ou mais em 2025.
  O `app.js` não as desenha (`paginaDeCargo`: o link abre a página de verdade; ao voltar para uma delas, a página recarrega), exceto `/deputados-estaduais/<uf>`, que ele
  desenha de novo com a seção da Assembleia (`secAssembleia(uf, true)`) e o ranking. A página do governador ficou só com um bloco curto e o link. A trilha "Início ›
  Deputados federais › SP" (`.trilha`) está em HTML nas páginas de pessoa (`trilhaItens`, igual nos dois códigos). Nas capitais, o HTML da cidade traz a lista dos vereadores.
  Os nomes `deputados-federais`, `senadores`, `ministros`, `governadores` e `deputados-estaduais` devem estar em `RESERVADOS` (`coleta/enderecos.py`); o `gerar.mjs` falha se uma
  pessoa já tiver um deles.
- **Testes**: `titulo-*`, `cargo-*`, `governador-curto`, `compartilhar-*`, `rodape-por-largura` e `busca-sem-resultado-leva-a-cidade` (`rodar.mjs`); a seção 1f do `regras.mjs`
  (títulos, descrições, mapa, páginas por cargo e `llms.txt`; `PUBLICAR_DIR=pasta` confere um build feito com `GERAR_SAIDA`).

## Conforto, dados estruturados, baixar dados e carga sob demanda (07/10/2026)

- **404 de verdade**: o `gerar.mjs` faz `publicar/404.html` (a página do app com `noindex`); o Cloudflare Pages a serve, com o código 404, para todo
  endereço que não existe (antes respondia 200 com a página inicial, e o Google tratava como página). Toda página do site é um arquivo gerado ou um
  redirecionamento do `_redirects`; nenhuma rota depende da página inicial como reserva. O `servir.mjs` faz o mesmo.
- **Título igual ao do HTML**: o `app.js` põe o mesmo título que o `gerar.mjs` (`tituloPessoa` e os fixos); sem isso, o título mudava assim que o JavaScript rodava.
- **Pular para o conteúdo** (`#pular`), **tema claro/escuro** (botão no cabeçalho, a partir de 561 px, e no rodapé; a escolha fica só no navegador, em
  `localStorage` "tema", e é lida por um script no `<head>` antes da folha de estilo; a `/sobre` diz isso) e **impressão** (`@media print` no
  `estilo.css`: sem menus nem botões, preto sobre branco, endereço das fontes depois de cada link; o `app.js` abre os `<details>` em `beforeprint`).
- **Dados estruturados (JSON-LD)**, neutros: toda página tem um `WebPage` (nome, descrição, endereço, de quem ou de que órgão trata: `Person` ou
  `GovernmentOrganization`), a inicial tem `WebSite` e `Organization`, e `/dados-abertos` tem um `Dataset` (CC BY 4.0, cada arquivo com `contentUrl` e
  `sha256`). Nenhum valor em reais, nota ou classificação (o `rodar.mjs` confere). Feito em `pagina()` do `gerar.mjs`.
- **Baixar os dados da página**: bloco "Baixar os dados desta página" (`blocoBaixar`) na página de cada pessoa com o mês a mês em CSV (montado no
  navegador, com a fonte em cada linha, sem CPF) e o link do arquivo completo (`/dados/pessoa/<id>.json`); botão "Baixar esta lista (CSV)" no ranking
  e na lista de cidades do estado. Nada de arquivo novo no servidor.
- **Carga sob demanda**: a página de deputado, senador ou ministro (`<meta name="dados-leve">`, posta pelo `gerar.mjs` em `pagina(..., { leve })`) só baixa o
  essencial de saída (`indice/dados.json`, prefeituras, governadores, endereços). Câmaras, Assembleias, Judiciário e governadores como pessoas
  (~200 KB comprimidos) vêm por `garantirTudo()`: ao focar a busca, ao chegar a ~1600 px do ranking (que se refaz com os grupos que faltavam), ao
  abrir o guia e ao ir para qualquer outra página (`aplicarEndereco` espera). Qualquer página que não é de deputado, senador ou ministro carrega
  tudo, como antes. `rotaLeve()` confere de novo no navegador (pessoa de outro grupo ou com ligação a ele carrega tudo).
- **Guia, passo 3**: depois do estado, o campo "Ou escolha a sua cidade" (as 5.569, de `municipios.json`, baixado só ao clicar) leva à Câmara da cidade,
  à Prefeitura (capitais com dados), ao governador e à Assembleia do estado.
- **Lista de cidades do estado**: ordenar por custo por habitante, custo da Câmara, habitantes ou nome, filtrar pelo nome e baixar em CSV.
- **Salários dos cargos do estado** (`blocoCargosEstado`, na página do governador): governador, vice, secretário de Estado, deputado estadual e
  deputado federal/senador, do maior para o menor, com a fonte de cada linha; só o salário (subsídio), sem gastos nem equipe.
- **Blocos recolhidos no celular** (`recolherNoCelular`): "Presença e projetos" e o ranking da página da pessoa ficam num `<details>` fechado até 760 px;
  a escolha fica em `S.recolhido`, e o link para a seção abre o bloco. O `rodar.mjs` abre os `details.recolher` antes de ler o texto.
- **Como calculamos** (`/como-calculamos`, texto em `site/como-calculamos.json`, mesmo formato do `sobre.json` mais `**negrito**`): publicada em
  07/10/2026 (`"publicar": true`; texto revisto pelo Jean-François e pelo orquestrador; `como-calculamos` está em `RESERVADOS`). Com `false`, nem a
  página, nem o arquivo, nem os links do rodapé e do "Entenda" vão para `publicar/`.
- **Primeira dobra do contracheque** (opção B, 07/10/2026): antes do número grande, a frase "Recebe X por mês, bruto, e usa mais Y em gastos do mandato"
  (só "Recebe X…" quando não há gastos; "Usa Y…" quando a fonte não traz salário), e o rótulo do número vira "Custo total por mês". Quem só recebe
  (Prefeitura, governador, Judiciário) fica como era. A mesma regra em `resumoTopo` (`app.js`) e na prévia do `gerar.mjs`.

## Licença

- Código: MIT (arquivo `LICENSE`).
- Dados gerados (`dados/processados/` e `site/dados/`): CC BY 4.0, citando "Contas do Poder" e as fontes originais.
