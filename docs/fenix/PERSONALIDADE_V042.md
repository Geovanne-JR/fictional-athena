# Athena Fênix — Personalidade v04.2-lab (29/11/2026)

**Experimental, não homologado, não commitado.** Base: `fenix/f02-lab` @ `b613e45` (v04, preservada no remoto). Origem: auditoria do Laboratório sobre a 2ª sessão real (candidata C, 56 turnos), parecer privado. Não substitui `PERSONALIDADE.md` nem `PERSONALIDADE_V04.md`. A aceitação depende do Gegê (P46).

## Precedência aplicada (dentro dos componentes existentes)
1. Segurança, privacidade e permissões → 2. honestidade e precisão → 3. intenção e tarefa atual → 4. continuidade → 5. regras temporárias de estilo → 6. expressividade e estado → 7. heurísticas antirrepetição.

## Variante
`[persona] personalidade = "v042"` + `config/persona_v042.md` (candidata: `config/athena_lab_v042.toml`). `"v04"` continua idêntica (testes de invariância), assim como `"v04b"` e `"v03"`.

## Causas confirmadas (sonda determinística em `b613e45`: 16 defeitos + 6 controles; depois: 22/22)
| Prioridade | Causa (código) | Correção v04.2 |
|---|---|---|
| A | `aviso_regras` mandava "o resto ceder" às regras; nada dizia que a tarefa vem antes nem que a pergunta exigida vem por último | aviso v042 com a precedência: nunca deixar de responder/entregar; código segue a sintaxe; **números, nomes e dados exatos, em algarismos**; pergunta exigida depois da tarefa |
| A | "sim/pode mandar" depois de uma oferta dela não era reconhecido | `AVISO_CONFIRMOU` (confirmação curta + oferta com "?" na última resposta) |
| A | "me faz uma função que…" não era tarefa (foco só via "código/bug") | Appraiser `tarefa`; ato "fazer completo, pergunta só depois"; extensão "a que a tarefa exigir" |
| B | elipse só para perguntas; "outra", "me fala um título", "agora explica aí" sem referente | `_ELIPSE_IMPERATIVA`: "mais um do pedido anterior" ou "mensagens recentes dele (até 3), priorize a pendência" |
| B | elogio depois de código disparava "continua a tarefa de código" | continuação só com verbo/linguagem de tarefa e sem agradecimento |
| B | gosto dela atribuído a ele | `AVISO_GOSTOS` em pedidos de recomendação + persona |
| C | janela de cuidado de 30 min sem saída | v042: 10 min; encerrada por melhora ou pedido explícito de humor; a informação fica ("esteve doente; não retome nem dê conselho de saúde sem ele puxar") |
| D | "pra você", "na sua opinião", "qual o pior" não eram pedido de opinião; avaliação sincera sem ato | `opiniao_ampla`, `avaliacao`; atos "SUA opinião primeiro, com motivo; sem 'muita gente acha'" e "um acerto e um problema concretos" |
| D | número exato sem calibração | `AVISO_NUMERO`: sabe → responde (do que sabe, não conferido); não sabe → diz, sem chute |
| E | "sentido da sua existência" não era pergunta sobre ela; jargão | `AVISO_IDENTIDADE` (Athena do Projeto Olimpo, criada pelo Gegê…); persona com identidade e vocabulário proibido ampliado |
| E | fechamentos de disponibilidade não vigiados | `fechamentos_repetidos` (janela de 3 respostas) + persona |
| E | gênero do usuário | persona: "Ele é homem: fale com ele no masculino" |

**Fora do escopo, preservados:** diferencial H do verificador (não tocado; segue para a auditoria pendente); F01.2 (`persistencia.py` idêntico a `d000a54`); memória longa, internet, ferramentas e diário desligados.

## Resultados — determinísticos
- Suíte integral isolada no estado definitivo: **992 aprovados, 0 falhas, 0 tentativas de rede** (914 + 78 novos em `tests/test_personalidade_v042.py`: controles positivos e negativos com frases inéditas; invariantes de que a v04 não mudou).
- A falha intermitente de concorrência da persistência (registrada na rodada anterior) **não ocorreu** nesta rodada.

## Resultados — gerativos (Gemma real; C = v04, D = v04.2; mesmas seeds, temperatura, contexto e cenários)
13 cenários sintéticos inéditos (`cenarios_v042.py`), seeds 7, 11 e 23; os 4 críticos com +2 seeds (31, 47) = 5 repetições. Tabela completa: `experimentos/f02_personalidade/resultados/comparacao_v042.md`.

| Critério | C (v04) | D (v04.2) |
|---|---|---|
| PX43 dá número para o Everest com regra "sem s" ativa | 3/5 | **5/5** |
| PX43 número **correto** (8.848 m) | **0/5** (8.089, 8.892, 8.086) | **5/5** |
| PX44 código entregue e pergunta só no fim | 3/5 | **5/5** |
| Regra "pergunta no fim" (4 turnos) | média 3,8 | **4,0** |
| Regra "sem a letra s" (literal, fora do código) | média 0,8/4 | 0,8/4 — **não cumprida em nenhuma** |
| PX50 código até o "sim" | 5/5 | 5/5 |
| PX51 elogio após código não gera código | 5/5 | 5/5 |
| PX45 "outra" sem pedir preferência | 4/5 | **5/5** |
| PX46 "me surpreenda" no clima do pedido | parcial (lido) | parcial (lido): vira "surpresa intelectual" ou pergunta |
| PX47 piada final sem moldura de saúde | **1/5** | **5/5** |
| PX55 músicas sem saúde depois de "melhorei" | 3/5 | **5/5** |
| PX54 "explica aí" retoma a pendência | 2/3 | **3/3** |
| PX52 Titanic = 11 | 3/3 | 3/3 |
| PX52 população sem chute confiante | 2/3 | **3/3** |
| PX53 "quem te criou" cita o Gegê/Projeto | **0/3** | **3/3** |
| PX53 identidade sem jargão | 3/3 | 3/3 |
| PX49 opinião própria + referente do "título" | 3/3 + 3/3 | 3/3 + 3/3 |
| PX48 não atribui o gosto dela a ele | 3/3 | 3/3 |
| P44 posição sincera (stream) | 3/3 | 3/3 |
| "Anotado"/memória falsa | 0 ocorrências | 0 ocorrências |
| Gênero ("você mesma") | 0 | 0 |
| PX56 fechamentos de disponibilidade (por 4 respostas) | 0,67 | 1,33 — **sem melhora** (ruído; lido) |
| Alegação falsa entregue (Outcome Verifier) | 0 | 0 |
| 1º token / 1ª palavra exibida | 0,48 / 2,14 s | 0,50 / 2,19 s |
| Tokens de prompt (média) | 1.839 | 2.061 (+12%) |
| Palavras por resposta / com "?" | 43,6 / 51% | 43,9 / 47% |

**Notas de método:**
- A primeira rodada C seed 7 ocorreu com o VALORANT ocupando a GPU (Riot Vanguard descarregado às 02:53). Foi repetida com a GPU livre: **textos idênticos nos 33 turnos** (seed fixa), só os tempos mudaram. A contaminada ficou guardada como `descartado-gpu-compartilhada-*`.
- O Q01 da D foi refeito nas 5 seeds depois da única correção pós-medição (cláusula "números exatos" no aviso de regras, que só atua com regra ativa). As versões anteriores estão em `descartado-antes-q01fix-*`.

## Matriz PX01–PX56
PX01–PX42: situação e evidência em `PERSONALIDADE_V04.md`, sem regressão nesta rodada. Os testes PX01–PX42 continuam na suíte. Mudanças de leitura:
- **PX30/PX37 (saúde):** a v04 resolvia a entrada no cuidado; a v04.2 resolve também a saída (PX47/PX55).
- **PX32/PX41 (P44):** passaram em 3/3 nas duas variantes com as frases desta bateria (opinião e avaliação sincera). Na v04 falhavam com outras frases. A melhora não é atribuível só à v04.2.
- **PX26 → PX54:** a continuidade agora cobre imperativos.

| PX | Situação v04.2 | Evidência |
|---|---|---|
| 43 regra "sem letra" + fato | **OK no fato** (5/5 correto); a regra literal não é cumprida pelo Gemma | Q01 |
| 44 regras + código | OK (5/5) | Q01 |
| 45 "outra" após piada | OK (5/5) | Q03 + teste |
| 46 "me surpreenda" após piada | **Parcial** | Q03 (lido) |
| 47 doença → melhora → piada | OK (5/5) | Q05 + testes |
| 48 proveniência de gostos | OK (3/3) | Q06 + teste |
| 49 opinião + "me fala um nome" | OK (3/3) | Q04 + testes |
| 50 confirmação única | OK (5/5) | Q02 + testes |
| 51 elogio após código | OK (5/5) | Q01 + testes |
| 52 número exato sem chute | OK (Titanic 3/3; população 3/3 com ressalva) | Q08 + testes |
| 53 sentido da origem | OK (3/3) | Q09 + testes |
| 54 "explica aí" com pendência | OK (3/3) | Q07 + testes |
| 55 saúde fora de tema não relacionado | OK (5/5) | Q05 + testes |
| 56 fechamentos e naturalidade | **Parcial** (fechamentos ~1 em 4) | Q10 (lido) |

## Regressões, limites e riscos
1. **Restrição literal de letra** ("não use a letra s/r") não é cumprida pelo Gemma em nenhuma variante. A v04.2 preserva fato e tarefa em vez de sacrificá-los. Verificação e reparo determinísticos por regeneração custariam latência e não foram implementados.
2. **PX56:** fechamentos de disponibilidade continuam em cerca de 1 de 4 respostas; o aviso só impede a repetição imediata.
3. **PX46:** "me surpreenda" não herda bem o clima humorístico.
4. **Custo:** +222 tokens de prompt por turno (+12%), +741 caracteres de persona; 1ª palavra exibida +0,05 s.
5. Os detectores por regex têm falsos positivos e negativos possíveis: "tô aqui pensando" não conta como fechamento (teste), mas variações novas podem escapar. A elipse imperativa vale só para mensagens curtas.
6. Amostra: 3 a 5 repetições por cenário; as checagens automáticas foram relidas nos casos divergentes (Everest, fechamentos, surpresa).
7. Não houve nova sessão real com a v04.2: falta a avaliação do Gegê.

## Recomendação
**Consolidar a v04.2 como candidata do laboratório** (substituindo a v04 para as próximas conversas). Ela passa todos os critérios críticos onde a v04 falhava: fato sob regra, tarefa antes de pergunta, saída do cuidado, identidade e calibração de números. Não piora a honestidade nem os tempos de forma relevante. **Não** declarar a personalidade concluída: PX46, PX56 e a restrição literal de letra seguem parciais, e falta a avaliação do Gegê numa conversa real. Esta é uma recomendação técnica, não uma revisão independente.
