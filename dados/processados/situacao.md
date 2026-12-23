# Situação das fontes (23/12/2026 11:08, rodada: exterior)

Último mês fechado: 11/2026. 109 fontes: 92 ok, 3 com o atraso da própria fonte, 0 atrasadas, 7 falhando, 7 congeladas.

Desde a rodada anterior (semana de 15/12/2026):

- Quebrou: federal/atividade (falhando desde 22/12/2026), federal/camara (falhando desde 22/12/2026), federal/municipios (falhando desde 22/12/2026), federal/senado (falhando desde 22/12/2026), judiciario/pgr (falhando desde 22/12/2026), vereadores/porto_velho (falhando desde 22/12/2026).
- Voltou: assembleias/pa (agora: ok), assembleias/pi (agora: ok), judiciario/cnj (agora: congelada).
- Continua com problema: viagens/SE (falhando desde 15/12/2026).
- Quebrou e voltou nesta semana: tce/ce, vereadores/aracaju, vereadores/belo_horizonte, vereadores/boa_vista, vereadores/cuiaba, vereadores/fortaleza, vereadores/goiania, vereadores/joao_pessoa, vereadores/maceio, vereadores/manaus, vereadores/natal, vereadores/porto_alegre, vereadores/recife, vereadores/rio_branco, vereadores/rio_de_janeiro, vereadores/sao_luis, vereadores/teresina, vereadores/vitoria.

| Fonte | Situação | Último mês no site | Última coleta certa | Onde | Último erro ou motivo |
|---|---|---|---|---|---|
| federal/atividade | falhando | 12/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de dadosabertos.camara.leg.br não abriu (site fora do ar ou bloqueado) |
| federal/camara | falhando | 12/2026 | 2026-12-12 | exterior | a base desta rodada ficou com os dados de 12/12/2026 (FileNotFoundError: faltam camara_deputados.json, camara_remuneraca |
| federal/municipios | falhando | — | 2026-12-12 | exterior | HTTPError: 403 Client Error: Forbidden for url: https://cdn.tse.jus.br/estatistica/sead/odsele/consulta_cand/consulta_ca |
| federal/senado | falhando | 12/2026 | 2026-12-12 | exterior | a base desta rodada ficou com os dados de 12/12/2026 (FileNotFoundError: faltam senado_folha.csv, senado_ceaps.csv, sena |
| judiciario/pgr | falhando | 11/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de transparencia.mpf.mp.br não abriu (site fora do ar ou bloqueado) |
| vereadores/porto_velho | falhando | 11/2026 | 2026-12-12 | exterior | Recusado por perda de cobertura (fica o arquivo anterior): dados/municipios/porto_velho/equipe_cargos.csv: o arquivo: 26 Plano de queda: robô comum portaltp (vereadores/portaltp.py): portal fora do ar ou com outro formato, fica o que foi gravado e o site até o último mês lido (a verba, até o último mês liquidado); SAPL fora do ar, ficam os mandatos gravados e o "no cargo" sai da folha; sem reserva no Tribunal de Contas; passou de 1 hora, congelar |
| viagens/SE (só do Brasil) | falhando | 10/2026 | 2026-11-17 | brasil | ReadTimeout: HTTPSConnectionPool(host='api.transparencia.se.gov.br', port=443): Read timed out. (read timeout=120) |
| assembleias/ma (só do Brasil) | atrasada (fonte) | 08/2026 | 2026-12-15 | brasil | a Alema publica a prestação de contas de cada deputado com meses de atraso; o site vai até o último mês com 80% dos depu |
| assembleias/rj | atrasada (fonte) | 08/2026 | 2026-12-18 | brasil | ConnectionError: o robots.txt de docigp.alerj.rj.gov.br não abriu (site fora do ar ou bloqueado) |
| folhas/SP | atrasada (fonte) | 04/2026 | 2026-12-22 | exterior | o Estado publica a série histórica da remuneração com meses de atraso |
| assembleias/pr | congelada | 09/2026 | 2026-10-27 | exterior | desde novembro de 2026 o Portal da Transparência da Assembleia Legislativa do Paraná responde com acesso negado às consu |
| folhas/PA (só do Brasil) | congelada | 03/2026 | 2026-10-02 | brasil | desde abr/2026 a consulta pública da folha do Estado não mostra quem tem mandato eletivo |
| folhas/RJ (só do Brasil) | congelada | 03/2026 | 2026-10-02 | brasil | desde mar/2026 o governador em exercício é o presidente do Tribunal de Justiça, pago pelo Tribunal, e o cargo de vice es |
| judiciario/cnj | congelada | 10/2026 | 2026-12-02 | exterior | desde 12/12/2026 o sistema de remuneração do Conselho Nacional de Justiça responde que está em manutenção |
| prefeituras/campo_grande | congelada | 02/2026 | 2026-10-02 | brasil | a consulta da Prefeitura não traz a folha depois de fev/2026 |
| prefeituras/curitiba | congelada | 10/2026 | 2026-12-02 | exterior | desde dezembro de 2026 o Portal da Transparência de Curitiba responde às consultas do robô com acesso negado ou com uma  |
| vereadores/recife (só do Brasil) | congelada | 11/2026 | 2026-12-15 | brasil | desde 20/10/2026 a consulta da verba indenizatória da Câmara do Recife responde com erro para parte dos vereadores; a co |
| assembleias/ac | ok | 11/2026 | 2026-12-22 | exterior |  |
| assembleias/al (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| assembleias/am (só do Brasil) | ok | 10/2026 | 2026-12-15 | brasil |  |
| assembleias/ap (só do Brasil) | ok | 10/2026 | 2026-12-15 | brasil |  |
| assembleias/ba | ok | 11/2026 | 2026-12-22 | exterior |  |
| assembleias/ce | ok | 11/2026 | 2026-12-22 | exterior |  |
| assembleias/df (só do Brasil) | ok | 10/2026 | 2026-12-15 | brasil |  |
| assembleias/es (só do Brasil) | ok | 10/2026 | 2026-12-15 | brasil |  |
| assembleias/go (só do Brasil) | ok | 10/2026 | 2026-12-15 | brasil |  |
| assembleias/mg | ok | 10/2026 | 2026-12-15 | brasil | ConnectionError: o robots.txt de dadosabertos.almg.gov.br não abriu (site fora do ar ou bloqueado) |
| assembleias/ms | ok | 11/2026 | 2026-12-22 | exterior |  |
| assembleias/mt (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| assembleias/pa | ok | 11/2026 | 2026-12-22 | exterior |  |
| assembleias/pb | ok | 10/2026 | 2026-12-22 | exterior |  |
| assembleias/pe (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| assembleias/pi | ok | 10/2026 | 2026-12-22 | exterior |  |
| assembleias/rn | ok | 11/2026 | 2026-12-22 | exterior |  |
| assembleias/ro | ok | 11/2026 | 2026-12-22 | exterior |  |
| assembleias/rr | ok | 10/2026 | 2026-12-22 | exterior |  |
| assembleias/rs (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| assembleias/sc | ok | 11/2026 | 2026-12-22 | exterior |  |
| assembleias/se | ok | 10/2026 | 2026-12-22 | exterior |  |
| assembleias/sp | ok | 11/2026 | 2026-12-17 | brasil | HTTPError: 503 Server Error: Service Unavailable for url: https://www.al.sp.gov.br/repositorioDados/deputados/deputados. |
| assembleias/to | ok | 11/2026 | 2026-12-22 | exterior |  |
| federal/executivo | ok | 11/2026 | 2026-12-22 | exterior |  |
| federal/renda | ok | — | 2026-12-22 | exterior |  |
| folhas/AC | ok | 11/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de transparencia.ac.gov.br não abriu (site fora do ar ou bloqueado) |
| folhas/AL (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| folhas/AM (só do Brasil) | ok | 11/2026 | 2026-12-19 | brasil |  |
| folhas/BA | ok | 11/2026 | 2026-12-17 | brasil | ConnectionError: o robots.txt de www.transparencia.ba.gov.br não abriu (site fora do ar ou bloqueado) |
| folhas/CE (só do Brasil) | ok | 09/2026 | 2026-12-15 | brasil |  |
| folhas/DF | ok | 11/2026 | 2026-12-22 | exterior |  |
| folhas/ES | ok | 10/2026 | 2026-12-22 | exterior |  |
| folhas/GO | ok | 11/2026 | 2026-12-18 | brasil | KeyError: 'ANOMES' |
| folhas/MA (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| folhas/MG | ok | 10/2026 | 2026-12-22 | exterior |  |
| folhas/MS | ok | 11/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de www.transparencia.ms.gov.br não abriu (site fora do ar ou bloqueado) |
| folhas/PB (só do Brasil) | ok | 10/2026 | 2026-12-17 | brasil |  |
| folhas/PE | ok | 10/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de dados.pe.gov.br não abriu (site fora do ar ou bloqueado) |
| folhas/PI (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| folhas/PR | ok | 11/2026 | 2026-12-22 | exterior |  |
| folhas/RN (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| folhas/RO | ok | 11/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de transparencia.api.ro.gov.br não abriu (site fora do ar ou bloqueado) |
| folhas/RR | ok | 11/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de api.transparencia.rr.gov.br não abriu (site fora do ar ou bloqueado) |
| folhas/RS | ok | 10/2026 | 2026-12-22 | exterior |  |
| folhas/SC | ok | 11/2026 | 2026-12-22 | exterior | HTTPError: 404 Client Error: Not Found for url: https://dados.sc.gov.br/dataset/remuneracaoservidores |
| folhas/SE (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| judiciario/stf | ok | 11/2026 | 2026-12-22 | exterior |  |
| judiciario/stf_oficial (só do Brasil) | ok | 11/2026 | 2026-12-19 | brasil |  |
| judiciario/stj | ok | 11/2026 | 2026-12-15 | brasil | HTTPError: 403 Client Error: Forbidden for url: https://transparencia.web.stj.jus.br/api/transparencia/consultarmesrefer |
| judiciario/stm | ok | 09/2026 | 2026-12-22 | exterior |  |
| judiciario/stm_oficial (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| judiciario/tse | ok | 09/2026 | 2026-12-22 | exterior |  |
| judiciario/tst | ok | 10/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de transparencia-remuneracao.tst.jus.br não abriu (site fora do ar ou bloqueado) |
| prefeituras/fortaleza | ok | 11/2026 | 2026-12-22 | exterior |  |
| prefeituras/natal (só do Brasil) | ok | 11/2026 | 2026-12-18 | brasil |  |
| prefeituras/porto_alegre | ok | 11/2026 | 2026-12-22 | exterior |  |
| prefeituras/recife | ok | 11/2026 | 2026-12-15 | brasil | HTTPError: 503 Server Error: Service Unavailable for url: https://dados.recife.pe.gov.br/dataset/servidores |
| prefeituras/rio | ok | 10/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de contrachequedoc.rio.gov.br não abriu (site fora do ar ou bloqueado) |
| prefeituras/salvador | ok | 11/2026 | 2026-12-22 | exterior |  |
| prefeituras/sp | ok | 10/2026 | 2026-12-22 | exterior |  |
| prefeituras/vitoria | ok | 11/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de dadosabertosapi.vitoria.es.gov.br não abriu (site fora do ar ou bloqueado) |
| tce/ce | ok | 10/2026 | 2026-12-12 | exterior | RuntimeError: TCE-CE: 5 municípios seguidos com erro; o primeiro: Acarape: ConnectionError: o robots.txt de api-dados-ab |
| tce/es | ok | 11/2026 | 2026-12-22 | exterior |  |
| tce/pb | ok | 10/2026 | 2026-12-22 | exterior |  |
| tce/pe | ok | 11/2026 | 2026-12-22 | exterior |  |
| tce/rj | ok | 10/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de dados.tcerj.tc.br não abriu (site fora do ar ou bloqueado) |
| vereadores/aracaju | ok | 10/2026 | 2026-12-22 | exterior |  |
| vereadores/belo_horizonte (só do Brasil) | ok | 11/2026 | 2026-10-02 | brasil |  |
| vereadores/boa_vista | ok | 11/2026 | 2026-12-22 | exterior |  |
| vereadores/cuiaba (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| vereadores/fortaleza (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| vereadores/goiania | ok | 11/2026 | 2026-12-12 | exterior | ConnectionError: o robots.txt de www.goiania.go.leg.br não abriu (site fora do ar ou bloqueado) |
| vereadores/joao_pessoa | ok | 11/2026 | 2026-12-12 | exterior | ReadTimeout: HTTPSConnectionPool(host='joaopessoa.pb.leg.br', port=443): Read timed out. (read timeout=30) |
| vereadores/maceio (só do Brasil) | ok | 09/2026 | 2026-12-15 | brasil |  |
| vereadores/manaus (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| vereadores/natal (só do Brasil) | ok | 10/2026 | 2026-12-15 | brasil |  |
| vereadores/porto_alegre (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| vereadores/rio_branco | ok | 10/2026 | 2026-12-22 | exterior |  |
| vereadores/rio_de_janeiro (só do Brasil) | ok | 11/2026 | 2026-10-02 | brasil |  |
| vereadores/sao_luis (só do Brasil) | ok | 10/2026 | 2026-12-15 | brasil |  |
| vereadores/sp | ok | 11/2026 | 2026-12-22 | exterior |  |
| vereadores/teresina | ok | 10/2026 | 2026-12-12 | exterior | HTTPError: 404 Client Error: Not Found for url: https://transparencia.teresina.pi.leg.br/project6-war/ext/consultarDespe |
| vereadores/vitoria (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| viagens/AM (só do Brasil) | ok | 11/2026 | 2026-12-19 | brasil |  |
| viagens/BA | ok | 11/2026 | 2026-12-17 | brasil | ConnectionError: o robots.txt de www.transparencia.ba.gov.br não abriu (site fora do ar ou bloqueado) |
| viagens/DF | ok | 11/2026 | 2026-12-22 | exterior |  |
| viagens/ES | ok | 11/2026 | 2026-12-22 | exterior |  |
| viagens/MG | ok | 11/2026 | 2026-12-22 | exterior |  |
| viagens/PB (só do Brasil) | ok | 11/2026 | 2026-12-15 | brasil |  |
| viagens/RS | ok | 11/2026 | 2026-12-22 | exterior |  |
| viagens/SP | ok | 11/2026 | 2026-12-22 | exterior |  |
