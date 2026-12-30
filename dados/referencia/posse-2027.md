# Troca de mandatos de 2027: levantamento de 18/12/2026, com os subsídios reconferidos em 24/12/2026

Levantamento para preparar a troca de governadores (janeiro de 2027) e de legislatura (fevereiro de 2027). Nada daqui
muda ainda o que o site lê (`dados/governadores/governadores.json`, `site/dados/`, `coleta/config.py`).

## Datas

| Data | O que acontece | Fonte |
|---|---|---|
| 05/01/2027 | Posse do Presidente e do Vice-Presidente (art. 82 da Constituição, com a EC 111/2021) | [EC 111/2021](https://www.planalto.gov.br/ccivil_03/constituicao/emendas/emc/emc111.htm) |
| 06/01/2027 | Posse dos 27 governadores e vices (art. 28; a EC 111/2021 vale "a partir das eleições de 2026") | idem |
| 01/02/2027 | Nova legislatura do Congresso (513 deputados; 54 das 81 cadeiras do Senado) e das Assembleias | Constituição, arts. 44 e 57 |

A posse dos governadores **não é em 01/01**: o mandato de quem está no cargo vai até 06/01/2027. Na Alesp (SP), a posse
dos deputados era em 15 de março; a mudança para 1º de fevereiro, aprovada em 2019, vale a partir de 2027
([notícia da Alesp](https://www.al.sp.gov.br/noticia/?id=397451); conferir em janeiro).

## Governadores e vices eleitos (`dados/governadores/eleitos_2026.csv`)

Fonte: arquivo de candidaturas de 2026 do Portal de Dados Abertos do TSE
([consulta_cand_2026.zip](https://cdn.tse.jus.br/estatistica/sead/odsele/consulta_cand/consulta_cand_2026.zip), gerado em
17/12/2026; licença Creative Commons Atribuição, sempre com o crédito ao TSE), conferido um a um com a totalização de cada
estado no site de resultados do TSE (`fonte_resultado`, totalização final em todos os 27). O arquivo do TSE traz CPF e
outros dados pessoais: foi lido em memória, sem ser gravado, e só estes campos foram usados: UF, cargo, turno, nome de
urna, nome, partido, número e situação. O CSV não tem número com 11 dígitos.

Colunas: `uf`, `cargo` (`gov` ou `vice`), `nome_urna` e `nome` (como o TSE escreve), `partido`, `turno`, `resultado`
(como o TSE escreve), `em_relacao_ao_atual` (comparação com `governadores.json` de 18/12/2026), `fonte_resultado`,
`fonte_dados_abertos`.

- Governadores: 8 reeleições (BA, CE, MS, PE, PI, SC, SE, SP); 5 que assumiram em 2026 como vice e foram eleitos (AC, DF,
  GO, MT, PB); 14 trocas (AL, AM, AP, ES, MA, MG, PA, PR, RJ, RN, RO, RR, RS, TO). 2º turno em AC, AM, DF, ES, RN e TO.
- Vices: 4 reeleições (BA, MS, PE, SP) e 23 trocas; em 10 estados o cargo está vago hoje (AC, DF, ES, GO, MG, MT, PA, PB,
  RJ, RR).
- Roraima: Arthur Henrique (PL) também venceu a eleição suplementar de 21/06/2026, cujo resultado está parado na Justiça
  (nota em `governadores.json`); o Rio tem governador em exercício (o presidente do Tribunal de Justiça) até a posse.
- Pernambuco: no arquivo de 17/12/2026, nenhum deputado federal ou estadual de PE aparece como eleito, e a totalização
  desses cargos no site de resultados não está marcada como final.
- Presidente: Lula (PT), reeleito no 2º turno, com Geraldo Alckmin (PSB) de vice.

## Subsídio do governador e do vice no mandato 2027–2030

Procurado em 18/12/2026 nos portais de legislação, nos sistemas de tramitação e nos diários oficiais de cada Assembleia, e de
novo em 24/12/2026 nos nove estados sem definição (AC, AL, MS, MT, PR, RJ, RN, SC e SP).
"Vale a atual" = a norma de hoje (a de `governadores.json`) não tem prazo e não achamos nada novo. Valor sem norma
oficial publicada não entra em `governadores.json`.

| UF | Situação | Norma | Governador | Vice | Fonte |
|---|---|---|---|---|---|
| AC | em tramitação | PL nº 266/2026, da Mesa (16/12/2026): 100% do subsídio de desembargador do TJAC, só para 2027; vice, 95%. Em 24/12/2026, a última tramitação ainda era a distribuição às comissões, de 16/12/2026 | (percentual) | (percentual) | [SAPL](https://sapl.al.ac.leg.br/materia/20285) |
| AL | não achado | norma atual não localizada; em 24/12/2026, nenhum projeto nem lei de 2026 sobre o governador ou o vice no SAPL | — | — | [SAPL](https://sapl.al.al.leg.br/materia/pesquisar-materia?ementa=subs%C3%ADdio&ano=2026) |
| AM | vale a atual | Lei nº 4.740/2018 | R$ 34.070,00 | R$ 32.200,00 | [texto](https://sapl.al.am.leg.br/media/sapl/public/normajuridica/2018/10312/lei_4740.pdf) |
| AP | vale a atual | Lei nº 2.799/2022 (consolidada) | R$ 33.000,00 | R$ 29.700,00 | [e-Legis](https://elegis.al.ap.leg.br/portal/legislacao/1882) |
| BA | vale a atual | Lei nº 14.728/2024 | R$ 36.894,89 | 95% do governador | [LegislaBahia](https://www.legislabahia.ba.gov.br/documentos/lei-no-14728-de-28-de-maio-de-2024) |
| CE | vale a atual | Lei nº 19.667/2026 | R$ 22.878,41 | R$ 17.158,80 | [BELT](https://belt.al.ce.gov.br/index.php/component/k2/item/11498-lei-n-19-667-de-09-03-26-d-o-10-03-26) |
| DF | vale a atual | Lei nº 7.255/2023 (tramitação na CLDF não conferida: o site respondeu 429) | R$ 29.311,94 | R$ 25.929,79 | [SINJ](https://www.sinj.df.gov.br/sinj/Norma/d5e0a6d527d84e06b24678cf04c4881c/Lei_7255_02_05_2023.html) |
| ES | vale a atual | Lei nº 12.011/2023 e Lei nº 12.795/2026 (4% desde 01/07/2026) | R$ 36.165,63 | R$ 32.860,16 | [Lei 12.795](https://www3.al.es.gov.br/legislacao/norma.aspx?id=109786) |
| GO | vale a atual | Lei nº 17.254/2011 e as revisões gerais (valor da folha) | R$ 33.428,12 | R$ 38.473,28 | [Casa Civil](https://legisla.casacivil.go.gov.br/api/v2/pesquisa/legislacoes/89260/pdf) |
| MA | vale a atual (ressalva) | Lei nº 12.282/2024: os artigos não têm data final, mas a ementa diz "no exercício de 2024" | R$ 33.006,39 | R$ 31.289,17 | [Alema](https://arquivos.al.ma.leg.br:8443/ged/legislacao/LEI_12282) |
| MG | vale a atual | Lei nº 24.314/2023 | R$ 41.845,49 | R$ 37.660,94 | [ALMG](https://www.almg.gov.br/legislacao-mineira/texto/LEI/24314/2023/) |
| MS | **lei nova** | Lei nº 6.684, de 17/12/2026 (promulgada pelo presidente da ALEMS; DOE nº 12.366, de 18/12/2026, p. 16), a partir de 06/01/2027; revoga, na mesma data, as Leis nº 5.299/2018 e nº 6.010/2022. Secretários: R$ 40.590,11 | R$ 41.845,48 | R$ 41.845,48 | [Legislação de MS](https://aacpdappls.net.ms.gov.br/appls/legislacao/secoge/govato.nsf/448b683bce4ca84704256c0b00651e9d/b37a3a468852a34204258ed100515fec?OpenDocument) |
| MT | não achado | Lei nº 10.247/2014 e as revisões gerais; o texto não abriu (verificação anti-robô do site da ALMT). Em 24/12/2026, a busca do Diário Oficial do Estado não achou, em dezembro, texto com "subsídio do Governador" | R$ 34.100,55 (folha de 2026) | R$ 34.100,54 (folha de 2026) | [ALMT](https://www.al.mt.gov.br/norma-juridica/urn:lex:br;mato.grosso:estadual:lei.ordinaria:2014-12-31;10247/gerar-pdf-redacao) |
| PA | vale a atual | Decreto Legislativo nº 01/2023 | R$ 35.363,55 | R$ 29.469,99 | [Alepa](https://bancodeleis.alepa.pa.gov.br/arquivos/lei01_2023_18125.pdf) |
| PB | vale a atual | Lei nº 12.550/2022 | R$ 35.032,58 | R$ 28.026,06 | [SAPL](https://sapl.al.pb.leg.br/media/sapl/public/normajuridica/2022/15969/15969_texto_integral.pdf) |
| PE | **lei nova** | Lei nº 19.381, de 11/12/2026 (DOE de 12/12/2026), desde 01/01/2027 | R$ 35.000,00 | R$ 29.000,00 | [Alepe](https://legis.alepe.pe.gov.br/texto.aspx?id=91063) |
| PI | vale a atual | Lei nº 7.955/2023 | R$ 34.774,64 | R$ 34.774,64 | [SAPL](https://sapl.al.pi.leg.br/media/sapl/public/normajuridica/2023/5512/7955.pdf) |
| PR | aprovado segundo a imprensa, sem lei publicada (a lei atual acaba em 2026) | Lei nº 21.348/2022: valores "para os exercícios de 2023 a 2026". A imprensa (15/12/2026) cita o PL nº 965/2026, com tramitação concluída e valores desde janeiro de 2027 (R$ 34.774,64 e R$ 34.079,00); a consulta da Assembleia pede CAPTCHA. Na lista oficial de leis de 2026, que em 24/12/2026 ia até a Lei nº 23.625, de 15/12/2026, nenhuma trata do assunto | — | — | [legislação do PR](https://www.legislacao.pr.gov.br/legislacao/pesquisarAto.do?action=exibir&codAto=278907) |
| RJ | aprovado, sem lei achada | PL nº 8.552/2026, aprovado em 16/12/2026; o governo tem 15 dias úteis para sancionar ou vetar; data de efeito não está na notícia. Secretários: R$ 30.000,00. Em 24/12/2026, a lista de leis da Alerj não abriu: não deu para confirmar | R$ 36.000,00 | R$ 34.000,00 | [Alerj](https://www.alerj.rj.gov.br/Visualizar/Noticia/89503) |
| RN | aprovado, sem lei publicada | projeto da Comissão de Finanças, aprovado em 10/12/2026; a notícia da Assembleia não traz os valores (só a imprensa: R$ 41.544,69 e R$ 33.235,73). Em 24/12/2026, a lista de leis da Assembleia ia até a Lei nº 12.976, de 16/12/2026, sem lei sobre o assunto | — | — | [ALRN](https://www.al.rn.leg.br/noticia/33995/alrn-aprova-recomposicao-de-vencimentos-de-cargos-comissionados-e-subsidios-do-executivo) |
| RO | vale a atual | Lei nº 3.500/2015, com a redação da Lei nº 5.529/2023 | R$ 35.462,22 | R$ 35.462,22 | [SAPL](http://sapl.al.ro.leg.br/media/sapl/public/normajuridica/2023/11249/lei_5529-23.pdf) |
| RR | vale a atual | Lei nº 1.789/2023 | R$ 34.299,00 | R$ 30.748,00 | [SAPL](https://sapl.al.rr.leg.br/media/sapl/public/normajuridica/2023/4165/lei_no_1789_de_17_de_janeiro_de_2023.pdf) |
| RS | vale a atual | lei do PL nº 254/2022, sancionada em 02/01/2023 (número não achado) | R$ 35.462,22 | R$ 29.594,45 | [ALRS](https://ww4.al.rs.gov.br/proposicao/PL/254/2022) |
| SC | aprovado, sem lei publicada | PL nº 764/2026 (autógrafo à sanção em 16/12/2026, a última tramitação em 24/12/2026), a partir de 06/01/2027; autoriza indenização de representação de até 30% | R$ 34.774,64 | R$ 34.774,64 | [Alesc](https://portalelegis.alesc.sc.gov.br/proposicoes/zo3pZ) |
| SE | vale a atual | Lei nº 9.136/2022 | R$ 46.366,19 | R$ 39.411,26 | [Alese](https://al.se.leg.br/Legislacao/Ordinaria/2022/O91362022.pdf) |
| SP | aprovado, sem lei publicada | PL nº 964/2026 (autógrafo nº 34.526, 18/12/2026): mantém em 2027 os valores da Lei nº 18.152/2025. Em 24/12/2026, a busca do Diário Oficial do Estado não achou a lei (de 19 a 24/12) | R$ 36.301,53 | R$ 34.486,63 | [Alesp](https://www.al.sp.gov.br/propositura/1100006801) |
| TO | vale a atual | Lei nº 4.367/2024, com a Lei nº 4.667/2025; o art. 5º manda aplicar a revisão geral dos servidores (3,90% em mai/2026, Lei nº 5.032/2026), não vista na folha | R$ 32.518,44 | R$ 20.811,80 | [Aleto](https://al.to.leg.br/arquivo/74832) |

Em resumo, em 24/12/2026: 2 leis novas publicadas (PE e MS, já em `governadores.json`); 5 projetos aprovados e ainda sem lei
achada (PR, RJ, RN, SC, SP); 1 em tramitação (AC); 17 em que vale a norma atual; 2 sem norma achada para 2027 (AL, MT). Em 2023,
PA, PE, PI, RO, RR e SC só publicaram a lei em janeiro, depois da posse: conferir de novo na 2ª semana de janeiro de 2027.

Achados sobre a norma de hoje, para conferir em `governadores.json`: no RJ, a Alerj diz que os valores de hoje vêm da
Lei nº 6.939/2014 (o arquivo cita a 6.651/2013); no RN, o projeto aprovado revoga a Lei nº 9.932/2015, que deve ser a lei
de hoje (o arquivo diz "lei não localizada"); no ES, o valor-base é da Lei nº 12.011/2023; em GO, o valor do vice remete
à Lei nº 21.761/2022 (não lida).

## Salário mínimo de 2027

R$ 1.743,00 desde 01/01/2027: [Decreto nº 13.219, de 23/12/2026](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/decreto/d13219.htm)
(DOU de 23/12/2026, edição extra). Já em `padronizar.SALARIO_MINIMO`.

## Rodadas da posse: o que conferir

- **29/12/2026**: no log da etapa `bens`, os zips do TSE de 2026 (`consulta_cand_2026`, `bem_candidato_2026`) baixados para o
  cache. Nenhuma rodada do GitHub os tinha lido até aqui, e em 22/12/2026 o TSE respondeu 403 ao GitHub.
- **De 30/12/2026 a 04/01/2027**, em qualquer rodada: nada das declarações de 2026 nos arquivos (`bens.EL_DIAS`; só em 05/01).
- **05/01/2027** (terça, dia da posse do Presidente; a rodada roda antes da dos governadores): `governadores.json` e
  `bens.json` com o bloco `el`, e a conferência sem o aviso dos bens declarados. Com o aviso (o TSE não respondeu), rodar
  `python3 coletar.py bens` e a etapa `site` num computador em que o TSE responde, antes de 06/01.
- **05 e 06/01**: ministros que saem, por ato no Diário Oficial da União, em `dados/referencia/executivo_saidas.json`; depois,
  as etapas `padronizar` e `site`.
- **2ª semana de janeiro**: as leis de subsídio dos estados sem definição (acima) e as que saírem depois da posse.

## O que muda em fevereiro de 2027 (Congresso e Assembleias), por ordem de prazo

1. **05/01, Executivo federal: feito em 24/12/2026.** O período do governo não é mais o da legislatura
   (`config.meses_do_executivo`): a coleta segue depois de janeiro. Os ministros novos aparecem no Portal da Transparência com
   ~2 meses de atraso; quem sair por ato publicado no Diário Oficial da União vai em `dados/referencia/executivo_saidas.json`
   (README, "Governo federal") e deixa de aparecer no cargo no mesmo dia.
2. **Subsídio federal de 2027** (presidente, vice, ministros, deputados e senadores): decreto legislativo novo não achado
   em 18/12/2026; o Decreto Legislativo nº 172/2022 é a base de `camara._pela_lei` e do texto do balanço.
3. **02/02 (terça), rodada do GitHub**: desde 18/12/2026 a rodada não para mais no fim da legislatura; `camara`, `senado` e
   `atividade` ficam parados, com aviso, e o resto segue, até `coleta/config.py` ter a 58ª.
4. **`coleta/config.py`**: uma legislatura só (57, fev/2023 a jan/2027), `ULTIMO_MES` limitado a jan/2027. A 57ª ainda
   recebe dados depois de 01/02: os contracheques de jan/2027 e as notas da cota. Pelo prazo de 90 dias (Câmara: Ato da Mesa
   43/2009, art. 4º; Senado: Ato da Comissão Diretora 3/2003, art. 3º), a cota de nov/2026 só fecha em 01/03/2027, a de
   dez/2026 em 01/04 e a de jan/2027 em 02/05/2027 (`site._fechado_90`); a da Câmara ainda cresce depois de 2 meses (a de
   ago/2026 subiu 12% entre 84 e 102 dias depois do fim do mês). O código precisa das duas legislaturas ao mesmo tempo.
   Decidido em 25/12/2026 (fazer depois da posse dos governadores, com testes, no ar antes de 01/02/2027, junto com o
   "todos em curso" da 58ª, abaixo): `config.FECHAMENTO_57 = (2027, 5)`; até o fim de maio de 2027, `coletar.
   parada_pela_legislatura` deixa `camara` e `senado` rodarem para a 57ª num modo de fechamento, só no que ainda muda:
   Câmara, os arquivos `Ano-2026` e `Ano-2027` da cota (`codLegislatura == 57`) e os contracheques de jan/2027; Senado, a
   CEAPS de 2026 e 2027 de quem teve mandato na 57ª e a folha de jan/2027; sem lista nova, sem histórico e sem as páginas
   de cada deputado já lidas. Grava na base da 57ª; a 58ª roda à parte. Depois de maio, a 57ª fica congelada. Se a coleta
   da 57ª parar antes, os meses de nov/2026 a jan/2027 ficam no total e fora da média por mês (desde 25/12/2026, o prazo
   conta do dia em que a cota foi lida, `site.dia_da_leitura`: a parte que não é mais lida não fecha mês só porque o tempo
   passou). Na 58ª, nos 3 primeiros meses nenhum mês da cota tem os 90 dias: hoje, `meses_fechados` devolve None e a média
   conta todos os meses (None = sem corte); na 58ª, "nenhum mês fechado" passa a valer "todos em curso", nunca "sem corte".
5. **Câmara** (`coleta/camara.py`): lista por `idLegislatura`, cota por `dados-legislatura/{LEGISLATURA}` e pela consulta
   com `legislatura`, `meses_em_exercicio(..., legislatura)`, limites da cota e teto da verba de gabinete de 2027
   (`dados/referencia/limites_cota_camara.csv`, `teto_verba_gabinete_camara.csv`); mais deputados para ler (os da 57ª e
   os novos), com a Câmara parando de responder depois de ~6.000 pedidos.
6. **Senado** (`coleta/senado.py`): `senador/lista/legislatura/{LEGISLATURA}`; na 58ª, os 27 eleitos em 2022 continuam e
   entram os 54 eleitos em 2026; quem sai em 31/01 passa a dar 404 na API de outros gastos (já lido pela página).
7. **Base e site** (`coleta/padronizar.py`, seis usos de `INICIO_LEGISLATURA`; `coleta/site.py`): pessoas com mandato nas
   duas legislaturas (o id da Câmara e do Senado é da pessoa: a página e o endereço continuam); períodos "mandato".
8. **Presença e projetos** (`coleta/atividade.py`, início fixo em 01/02/2023): contar por mandato.
9. **Balanço** (`coleta/balanco.py`, 01/02/2023 a 31/01/2027): fecha sozinho com jan/2027.
10. **Bens declarados** (`coleta/bens.py`): pronto desde 18/12/2026; na 58ª, os deputados e os 54 senadores eleitos em 2026
    ligam-se à declaração de 2026 quando os dados de cada casa já forem dessa legislatura (`meta.legislatura`).
11. **Fotos** (`coleta/fotos_faltam.py`, `TSE_CARGOS_2022`; `coleta/fotos_tse.py`, 2022 e 2024): os eleitos em 2026 não
    estão nessas bases.
12. **Assembleias** (os robôs de `coleta/assembleias/`, `comum.tse_2022`): a partir de 01/02 as listas de quem está no
    cargo trazem os deputados novos, que não estão entre os eleitos e suplentes de 2022; trocar pela base de 2026. As
    cadeiras não mudam (o TSE de 2026 tem o mesmo número de eleitos em 26 estados; PE sem totalização final). A folha e a
    verba de fev/2027 saem em março ou abril.
13. **Endereços e Cloudflare**: ~900 pessoas novas (deputados federais e estaduais, senadores, governadores e vices),
    2 arquivos cada: de ~14.850 para ~16.650 arquivos (aviso em 18.000, limite em 20.000).
14. **Índice de Transparência** (`dados/indice/*.json`, à mão): "quem está no cargo" a conferir quando sair a folha de
    jan/2027 (governos) e de fev/2027 (Assembleias); o critério da lei do governador usa a linha de `subsidio` em vigor no dia.
15. **Subsídio dos deputados estaduais** na legislatura de 01/02/2027: em MS, Lei nº 6.683/2026 (R$ 34.774,64; mesma edição do
    Diário Oficial da Lei nº 6.684); os outros estados não foram procurados.
16. **Trava da rodada em 02/02** (ensaio de 24/12/2026, com os dados de dezembro): em 01/02, as listas de exercício de janeiro
    deixam de valer (são da legislatura anterior), e AP, MA e SC voltam à folha, com mais gente do que cadeiras; no RN, a
    vigência de 7 dos 24 deputados acaba em 31/01. São 4 lugares segurados, e 3 já reprovam a rodada inteira
    (`conferir.SEGURADOS_NA_SEMANA`). Com as listas relidas no mesmo dia, o ensaio passa. Decidir antes de 02/02 o que fazer se
    alguma Assembleia demorar a trocar a lista.
17. **Bens dos deputados estaduais na troca**: de 01/02 até os dados de fevereiro de cada Assembleia, os 210 que são suplentes
    em 2026 e os 49 de PE (sem resultado no arquivo do TSE) ficam sem a declaração na página (regra de 18/12/2026).
