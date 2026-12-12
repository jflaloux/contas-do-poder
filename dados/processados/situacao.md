# Situação das fontes (12/12/2026 22:27, rodada: exterior)

Último mês fechado: 11/2026. 108 fontes: 92 ok, 4 com o atraso da própria fonte, 4 atrasadas, 4 falhando, 4 congeladas.

Desde a rodada anterior (semana de 01/12/2026):

- Quebrou: judiciario/cnj (falhando desde 12/12/2026), judiciario/stj (falhando desde 12/12/2026).
- Voltou: federal/camara (agora: ok), folhas/SC (agora: ok).
- Continua com problema: assembleias/am (falhando desde 17/11/2026), assembleias/pa (atrasada), assembleias/pi (atrasada), assembleias/pr (falhando desde 03/11/2026), folhas/AL (atrasada), folhas/GO (atrasada).

Reserva pelo Tribunal de Contas em uso: vereadores/vitoria (TCE-ES, o tribunal tem meses mais recentes que a fonte própria).

Gravações recusadas por perda de cobertura sem fonte conhecida (fica o arquivo anterior): site/dados/bens-interior/ce.json: m/2304269: 15 para 10 itens (em 2026-12-12)

| Fonte | Situação | Último mês no site | Última coleta certa | Onde | Último erro ou motivo |
|---|---|---|---|---|---|
| assembleias/am (só do Brasil) | falhando | 08/2026 | 2026-10-22 | brasil | HTTPError: 400 Client Error: Bad Request for url: https://www.aleam.gov.br/transparencia/wp-content/themes/transparencia |
| assembleias/pr | falhando | 09/2026 | 2026-10-27 | exterior | HTTPError: 403 Client Error: Forbidden for url: https://transparencia.assembleia.pr.leg.br/api/remuneracao?t=deputado+es |
| judiciario/cnj | falhando | 10/2026 | 2026-12-02 | exterior | HTTPError: 503 Server Error: Service Temporarily Unavailable for url: https://www.cnj.jus.br/remuneracao/pegaMes.php Plano de queda: sem reserva (o DadosJusBr não bate com a página do CNJ); conferir se só mudou o formato dos números; passou de 1 hora, congelar com os meses já lidos |
| judiciario/stj | falhando | 10/2026 | 2026-12-02 | exterior | HTTPError: 403 Client Error: Forbidden for url: https://transparencia.web.stj.jus.br/api/transparencia/consultarmesrefer |
| assembleias/pa | atrasada | 08/2026 | 2026-12-12 | exterior |  Plano de queda: congelar só a parte que quebrou (painel da verba, equipe ou folha); se for a folha, usar o subsídio da lei |
| assembleias/pi | atrasada | 08/2026 | 2026-12-12 | exterior |  |
| folhas/AL (só do Brasil) | atrasada | 08/2026 | 2026-11-17 | brasil |  |
| folhas/GO | atrasada | 08/2026 | 2026-11-17 | exterior | KeyError: 'ANOMES' |
| assembleias/ma (só do Brasil) | atrasada (fonte) | 05/2026 | 2026-11-17 | brasil | a Alema publica a prestação de contas de cada deputado com meses de atraso; o site vai até o último mês com 80% dos depu |
| assembleias/rj | atrasada (fonte) | 07/2026 | 2026-11-24 | exterior | ConnectionError: o robots.txt de docigp.alerj.rj.gov.br não abriu (site fora do ar ou bloqueado) |
| folhas/SP | atrasada (fonte) | 04/2026 | 2026-12-12 | exterior | o Estado publica a série histórica com alguns meses de atraso |
| judiciario/stf | atrasada (fonte) | 08/2026 | 2026-12-12 | exterior | o DadosJusBr coleta cada mês por volta do dia 16 do mês seguinte |
| folhas/PA (só do Brasil) | congelada | 03/2026 | 2026-10-02 | brasil | desde abr/2026 a consulta pública da folha do Estado não mostra quem tem mandato eletivo |
| folhas/RJ (só do Brasil) | congelada | 03/2026 | 2026-10-02 | brasil | desde mar/2026 o governador em exercício é o presidente do Tribunal de Justiça, pago pelo Tribunal, e o cargo de vice es |
| prefeituras/campo_grande | congelada | 02/2026 | 2026-10-02 | brasil | a consulta da Prefeitura não traz a folha depois de fev/2026 |
| vereadores/recife | congelada | 10/2026 | 2026-11-18 | brasil | a consulta da verba indenizatória no servidor da Câmara do Recife retorna erro HTTP 500 desde 20/10/2026; a coleta da ve |
| assembleias/ac | ok | 11/2026 | 2026-12-12 | exterior |  |
| assembleias/al (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| assembleias/ap (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| assembleias/ba | ok | 11/2026 | 2026-12-12 | exterior |  |
| assembleias/ce | ok | 11/2026 | 2026-12-12 | exterior |  |
| assembleias/df (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| assembleias/es (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| assembleias/go (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| assembleias/mg | ok | 09/2026 | 2026-11-17 | exterior | ConnectionError: o robots.txt de dadosabertos.almg.gov.br não abriu (site fora do ar ou bloqueado) |
| assembleias/ms | ok | 11/2026 | 2026-12-12 | exterior |  |
| assembleias/mt (só do Brasil) | ok | 10/2026 | 2026-11-10 | brasil |  |
| assembleias/pb | ok | 10/2026 | 2026-12-12 | exterior |  |
| assembleias/pe (só do Brasil) | ok | 10/2026 | 2026-10-22 | brasil |  |
| assembleias/rn | ok | 11/2026 | 2026-12-12 | exterior |  |
| assembleias/ro | ok | 11/2026 | 2026-12-12 | exterior |  |
| assembleias/rr | ok | 10/2026 | 2026-12-12 | exterior |  |
| assembleias/rs (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| assembleias/sc | ok | 11/2026 | 2026-12-12 | exterior |  |
| assembleias/se | ok | 10/2026 | 2026-12-12 | exterior |  |
| assembleias/sp | ok | 10/2026 | 2026-11-10 | exterior | HTTPError: 503 Server Error: Service Unavailable for url: https://www.al.sp.gov.br/repositorioDados/deputados/deputados. |
| assembleias/to | ok | 11/2026 | 2026-12-12 | exterior |  |
| federal/atividade | ok | 12/2026 | 2026-12-12 | exterior |  |
| federal/camara | ok | 12/2026 | 2026-12-12 | exterior |  |
| federal/executivo | ok | 11/2026 | 2026-12-12 | exterior |  |
| federal/municipios | ok | — | 2026-12-12 | exterior |  |
| federal/renda | ok | — | 2026-12-12 | exterior |  |
| federal/senado | ok | 12/2026 | 2026-12-12 | exterior |  |
| folhas/AC | ok | 11/2026 | 2026-12-12 | exterior |  |
| folhas/AM (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| folhas/BA | ok | 10/2026 | 2026-12-02 | exterior | ConnectionError: o robots.txt de www.transparencia.ba.gov.br não abriu (site fora do ar ou bloqueado) |
| folhas/CE (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| folhas/DF | ok | 10/2026 | 2026-12-12 | exterior |  |
| folhas/ES | ok | 10/2026 | 2026-12-12 | exterior |  |
| folhas/MA (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| folhas/MG | ok | 10/2026 | 2026-12-12 | exterior |  |
| folhas/MS | ok | 11/2026 | 2026-12-12 | exterior |  |
| folhas/PB (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| folhas/PE | ok | 10/2026 | 2026-12-12 | exterior |  |
| folhas/PI (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| folhas/PR | ok | 11/2026 | 2026-12-12 | exterior |  |
| folhas/RN (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| folhas/RO | ok | 11/2026 | 2026-12-12 | exterior |  |
| folhas/RR | ok | 11/2026 | 2026-12-12 | exterior |  |
| folhas/RS | ok | 10/2026 | 2026-12-02 | exterior | HTTPError: 421 Client Error:  for url: https://wabi-brazil-south-redirect.analysis.windows.net/explore/reports/a6f4998b- |
| folhas/SC | ok | 11/2026 | 2026-12-12 | exterior | HTTPError: 404 Client Error: Not Found for url: https://dados.sc.gov.br/dataset/remuneracaoservidores |
| folhas/SE (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| judiciario/pgr | ok | 10/2026 | 2026-12-12 | exterior |  |
| judiciario/stm | ok | 09/2026 | 2026-12-12 | exterior |  |
| judiciario/stm_oficial (só do Brasil) | ok | 10/2026 | 2026-10-08 | brasil |  |
| judiciario/tse | ok | 09/2026 | 2026-12-12 | exterior |  |
| judiciario/tst | ok | 10/2026 | 2026-12-12 | exterior |  |
| prefeituras/curitiba | ok | 10/2026 | 2026-12-02 | exterior | HTTPError: 403 Client Error: Forbidden for url: https://www.transparencia.curitiba.pr.gov.br/meta4/servidores.aspx?quadr |
| prefeituras/fortaleza | ok | 11/2026 | 2026-12-12 | exterior |  |
| prefeituras/natal (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| prefeituras/porto_alegre | ok | 11/2026 | 2026-12-12 | exterior |  |
| prefeituras/recife | ok | 10/2026 | 2026-11-24 | exterior | HTTPError: 503 Server Error: Service Unavailable for url: https://dados.recife.pe.gov.br/dataset/servidores |
| prefeituras/rio | ok | 10/2026 | 2026-12-12 | exterior |  |
| prefeituras/salvador | ok | 11/2026 | 2026-12-12 | exterior |  |
| prefeituras/sp | ok | 10/2026 | 2026-12-12 | exterior |  |
| prefeituras/vitoria | ok | 11/2026 | 2026-12-12 | exterior |  |
| tce/ce | ok | 10/2026 | 2026-12-12 | exterior |  |
| tce/es | ok | 11/2026 | 2026-12-12 | exterior |  |
| tce/pb | ok | 10/2026 | 2026-12-12 | exterior |  |
| tce/pe | ok | 11/2026 | 2026-12-12 | exterior |  |
| tce/rj | ok | 10/2026 | 2026-12-12 | exterior |  |
| vereadores/aracaju | ok | 10/2026 | 2026-12-12 | exterior |  |
| vereadores/belo_horizonte (só do Brasil) | ok | 11/2026 | 2026-10-02 | brasil |  |
| vereadores/boa_vista | ok | 11/2026 | 2026-12-12 | exterior |  |
| vereadores/cuiaba | ok | 10/2026 | 2026-11-17 | brasil | ConnectionError: o robots.txt de legislativo.camaracuiaba.mt.gov.br não abriu (site fora do ar ou bloqueado) |
| vereadores/fortaleza (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| vereadores/goiania | ok | 11/2026 | 2026-12-12 | exterior |  |
| vereadores/joao_pessoa | ok | 11/2026 | 2026-12-12 | exterior |  |
| vereadores/maceio (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| vereadores/manaus (só do Brasil) | ok | 10/2026 | 2026-11-19 | brasil |  |
| vereadores/natal (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| vereadores/porto_alegre (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| vereadores/porto_velho | ok | 10/2026 | 2026-12-12 | exterior |  |
| vereadores/rio_branco | ok | 10/2026 | 2026-12-12 | exterior |  |
| vereadores/rio_de_janeiro (só do Brasil) | ok | 11/2026 | 2026-10-02 | brasil |  |
| vereadores/sao_luis (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| vereadores/sp | ok | 11/2026 | 2026-12-12 | exterior |  |
| vereadores/teresina | ok | 10/2026 | 2026-12-12 | exterior |  |
| vereadores/vitoria (só do Brasil) | ok | 09/2026 | 2026-11-17 | brasil |  |
| viagens/AM (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| viagens/BA | ok | 11/2026 | 2026-12-02 | exterior | ConnectionError: o robots.txt de www.transparencia.ba.gov.br não abriu (site fora do ar ou bloqueado) |
| viagens/DF | ok | 11/2026 | 2026-12-12 | exterior |  |
| viagens/ES | ok | 11/2026 | 2026-12-12 | exterior |  |
| viagens/MG | ok | 11/2026 | 2026-12-12 | exterior |  |
| viagens/PB (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| viagens/RS | ok | 11/2026 | 2026-12-02 | exterior | HTTPError: 421 Client Error:  for url: https://wabi-brazil-south-redirect.analysis.windows.net/explore/reports/256079ca- |
| viagens/SE (só do Brasil) | ok | 10/2026 | 2026-11-17 | brasil |  |
| viagens/SP | ok | 11/2026 | 2026-12-12 | exterior |  |
