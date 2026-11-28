# F-ADR-004 — Athena Lexicon mínimo e Cognitive Router

**Data:** 2026-11-27 · **Status:** **VIGENTE** — ratificada em 28/11/2026 (decisão 009) · **Marco:** Fênix F01.1 · **Decide:** Gegê

> Numeração provisória. Ideia do Gegê ("Portuguêsnário", dossiê §17). Esta é só a fatia mínima de F01.1.

## Problema
A autorização da 008 era uma regex (`pesquis\w*|procur\w*|busc\w*` + 60 caracteres). Ela confundia "pesquisador" com pedido, ignorava negação, hipótese, condição futura, retratação e citação, e cada módulo tinha a própria normalização (`_sem_acento`, `_norm`).

## Opções
1. Mais regex no `ferramentas.py`. Repete regra e não serve para memória nem verificador.
2. **Lexicon em funções puras + recurso JSON versionado + router pequeno** (escolhida).
3. spaCy, OpenWordNet-PT, MorphoBr, RapidFuzz ou embeddings. Rejeitado nesta fase: dependência nova, licença e dados a verificar, custo de CPU/RAM e nenhum ganho medido (dossiê §17.5).

## Escolha
- `athena/lexico.py`: tokeniza preservando a posição de cada token no texto original (`original` nunca muda). Gera uma forma **auxiliar** minúscula e sem acento, e uma forma expandida de abreviações (`n`→`nao`, `vc`→`voce`, `pesq`→`pesquisa`) usada só para evidência. Nomes e valores comparam pela forma normal, sem expansão. A URL é um token atômico.
- Evidências tipadas: pedido de busca e de leitura, negação, proibição (negação + verbo de saída), retratação, hipótese (exceto condicional cordial como "se puder"), condição futura, advérbio futuro antes do verbo, citação (aspas e verbo de relato) e afirmação de execução (usada pelo verificador).
- `athena/recursos/lexico_pt_br.json` (versão `f01.1-2026-11-27`) guarda só vocabulário público, sem política. Um recurso malformado é rejeitado inteiro; ausente ou inválido vira `indisponivel`, e aí nada é autorizado, mas a proteção continua.
- `athena/roteador.py`: evidências → `IntencaoCandidata(tipo, escopo, impedimentos)`. O escopo do pedido é o que vem depois do verbo, na mesma cláusula, até 12 palavras.
- **Quem autoriza é o Privacy Core**, e só intenção inequívoca vira permissão: com escopo, só para PESSOAL, só naquele turno. Similaridade aproximada não existe no MVP ("pesquiza" não é pedido).
- Regra de assimetria: evidência que **tira** autorização pode ser larga (um "não" a mais só deixa a Athena mais cautelosa); evidência que **concede** é estreita.

## Limites
- Pedido posposto ("Fulano Silva, pesquisa aí") não autoriza o termo que vem antes do verbo. É conservador e está documentado.
- "amanhã" depois do verbo é tratado como conteúdo da busca, não como adiamento.
- Mensagem acima de 20 mil caracteres não sustenta autorização.
- Sarcasmo, correferência e paráfrase livre continuam com o modelo e não autorizam nada.

## Testes
`tests/test_lexico.py` (48): R53 (texto e posições preservados, abreviações, colisões e palavras parciais), R54 (17 casos de intenção contextual), R56 (recurso ausente, malformado ou longo demais) e a garantia de que o Lexicon nunca concede autorização.

## Revisão r2 (27/11/2026, após o parecer independente do Codex)
- **Evidência positiva de pedido atual:** antes do verbo, no mesmo trecho (desde o início da cláusula ou a última vírgula), só pode haver vocativo e cortesia (`prefixos_de_pedido`). Infinitivo exige moldura de pedido (`pode/consegue/dá pra/vamos… pesquisar`); subjuntivo aceita `quero que/preciso que`. "Eu costumo pesquisar X", "quero pesquisar X" e "você pesquisaria X?" não concedem. As formas condicionais saíram do recurso.
- **Exclusão parcial:** o escopo para no primeiro marcador de exclusão (`sem`, `não`, `nem`, `exceto`, `menos`, `tirando`…): "pesquisa notícias sem Fulano" vale só para "notícias".
- **Condição posposta:** hipótese na mesma cláusula, antes **ou depois** do verbo, suspende ("pesquisa X se der tempo"). Condicional cordial só vale isolada ("se puder," / "…se puder" no fim), e "se der" saiu da lista.
- Recurso `f01.1-2026-11-27-r2`.
- **Segredos (no Privacy Core):** os rótulos fortes (senha, PIN, CVV, api key, client secret, access token, chave de API…) protegem qualquer valor depois de `:`/`=`, inclusive alfabético. Os fracos (token, chave, secret, segredo) só deixam de proteger com valor técnico reconhecido (`expired`, `invalid`, `none`, `str`, `tuple[...]`…). Valor seguido de mais palavras no mesmo trecho tem extensão ambígua: a consulta é recusada inteira. Valor entre aspas tem extensão certa.
- **Colisões registradas, sem heurística nova:** um apelido do perfil igual a termo técnico vence ("Rust 1.80" perde "Rust"). Um apelido de 2 letras ("Go") continua ignorado pelo limite da ADR 008.
- **Limites novos:** "pesquisa se o Fulano ganhou" ("se" como *se/whether*) é tratado como condição e não autoriza (conservador). Pedido posposto continua sem autorizar.

## Revisão r3 (27/11/2026, após a revisão diferencial da r2)
- **Interpretação compartilhada:** a leitura de URL usa a mesma gramática de pedido atual da busca (`_pedido_atual`) e os mesmos impedimentos. "Eu costumo ler <URL>", "quero ler <URL> amanhã" e "se eu pedir pra abrir…" não autorizam.
- **Precedência das exclusões:** `roteador.exclusoes()` junta os trechos excluídos da mensagem inteira. Os marcadores `sem/exceto/menos/tirando/excluindo/salvo/fora` valem em qualquer lugar; `não/nem` só depois de um pedido, para que "não lembro o nome, pesquisa X" continue não excluindo X. O trecho vai do marcador até a vírgula ou o fim da cláusula. O Privacy Core reconhece o trecho com as mesmas chaves de equivalência (telefone em dígitos, e-mail minúsculo, documento alfanumérico, termo do perfil). A exclusão **prevalece** sobre qualquer autorização do mesmo termo, inclusive numa lista positiva e numa URL pedida.
- **Escopo inseguro:** exclusão referencial ("exceto meu apelido", "sem os dados dele") não deixa saber o termo, então nada pessoal é autorizado no turno (`exclusao_indeterminada`).
- **Aprendizado ≠ autorização:** o registro de proteção aprende antes e independente do Lexicon e da rede. Um turno com o Lexicon fora protege o valor visto, continua fechado e não ganha permissão.
- Recurso `f01.1-2026-11-27-r3`.

## Revisão r4 (27/11/2026) — exclusões na mensagem inteira
`roteador.exclusoes()` passou a ter **uma regra só**, posicional e independente de frase ou cláusula. Cada marcador de negação ou exclusão do recurso exclui o que vem depois dele no seu trecho ("mas não o Fufu", ". Não o Fufu.", "nem o Fufu"); se não houver nada depois, nega o trecho anterior ("o Fufu, não", "Fufu também não"). Não depende mais de haver pedido na mesma cláusula, e nenhum vocabulário novo foi acrescentado. A exclusão só tira autorização. "Não lembro o nome, pesquisa X" continua valendo, porque o trecho negado não contém X. Pronome ou possessivo num trecho negado ("mas não o dele", "não sei nada dele") torna a exclusão indeterminada: nada pessoal é autorizado (conservador, registrado em teste). A retratação posterior em outra frase já prevalecia e continua.

## Revisão r5 (27/11/2026) — identificadores sobrepostos (no Privacy Core, sem vocabulário novo)
A fusão de achados guarda as **partes** (chave e forma de cada achado fundido). A exclusão de qualquer parte (pela chave de equivalência ou por uma palavra significativa do trecho excluído) recusa o identificador composto inteiro: "pesquisa Fulano Silva, sem a palavra Fulano" não deixa "Fulano Silva" sair. A exclusão do composto também alcança as partes.

## Ratificação (28/11/2026)
Ratificada pelo Gegê em 28/11/2026, após o parecer externo do IBM Bob (decisão 009, `docs/auditoria/PARECER_BOB_F01_R4_2026-11-28.md`) sobre o código de `d000a54`.

Bob, critérios C5 (Lexicon) e C6 (Router): **verificado no escopo**, sem bloqueador; F01.1: **CONSOLIDAR**.

**Riscos residuais preservados (aceitos, não bloqueiam):**
- Sem similaridade aproximada ("pesquiza" não autoriza).
- Pedido posposto tratado de forma conservadora; "amanhã" depois do verbo é conteúdo, não adiamento.
- Mensagem acima de 20 mil caracteres não sustenta autorização.
- O ddgs com `backend="auto"` abriria vários provedores; a garantia é o backend fixo, conferido antes de executar.

O arquivo continua em `propostas/` por rastreabilidade: o pacote auditado e outros documentos citam este caminho. A numeração definitiva como ADR fica para decisão do Gegê.
