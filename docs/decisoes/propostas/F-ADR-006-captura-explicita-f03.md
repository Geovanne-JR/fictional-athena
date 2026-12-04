# F-ADR-006 (PROPOSTA) — F03.1 captura explícita e F03.2 recuperação mínima no armazém canônico

**Estado:** proposta, não ratificada, não auditada. Branch `fenix/f03-memoria` sobre a fundação homologada `73613e0` (+ F01.2 r5). Memória **desligada por padrão** (`[memoria] captura`, só `true` explícito liga); só dados sintéticos. Depende de F-ADR-002 (armazém, I1–I8), F-ADR-003 (contexto de turno, resultado tipado) e F-ADR-004 (Lexicon).

## Problema
O armazém da F01.2 existe e foi auditado, mas não está ligado ao núcleo. O primeiro incremento da F03 é gravar, a pedido explícito, um fato comum ("Anota que estou estudando estruturas de dados."), com consentimento atual, proveniência, desfecho verdadeiro e nenhuma captura inferida (R16, R17, R09).

## Opções (análise independente do Codex, material embutido, somente leitura)
1. **Intenção `ANOTAR` no roteador + execução síncrona no núcleo** — reaproveita `_pedido_atual`/`_impedimentos` (negação, hipótese, condição, retratação, citação), decide antes de qualquer geração e testa cada parte separadamente.
2. **`@ferramenta` chamada pelo modelo** — reaproveita o executor, mas a mesma autorização determinística continua necessária, com uma rodada a mais e riscos de argumentos inventados ou chamadas induzidas por memória.
3. **Módulo próprio de política** — útil quando captura, correção e recuperação compartilharem mais regras; cedo demais para uma fatia.

## Escolha
Opção 1 (recomendação do Codex, aceita):
- `lexico`: listas `pedido_anotacao`, `fatos_comuns` (**lista positiva** de molduras: estudo, leitura, projeto, preferência) e `temas_sensiveis` (saúde, religião, sexualidade, política, dinheiro, senha, biometria…), e categoria `escrita` nas alegações de execução (só no recurso, não no piso, como no H1 do laboratório).
- `roteador`: intenção `ANOTAR`, com a mesma gramática de pedido atual dos outros pedidos.
- `privacidade.decidir_captura`: política central. Pedido único, atual e inequívoco. Mensagem sem pergunta, hipótese, condição, retratação, citação ou proibição (na mensagem inteira). Um só fato, curto (≤ 100), sem negação, começando por moldura admitida, sem tema sensível e sem achado do Privacy Core. Qualquer erro fecha.
- `persistencia.Armazem.gravar_fato`: chave opaca `f1-` + HMAC (domínio `chave-fato-v1`) do valor normalizado `n1`, pelo MESMO `gravar` (I1, I7, I8, tombstone); espaço `f1-` reservado; chave ocupada ⇒ equivalência conferida sob a trava ⇒ `CONFIRMADO` com `ja_existia` (evidência `memoria_existente`, não `gravacao`).
- `nucleo._capturar`: antes da geração; armazém aberto sob demanda e reutilizado na sessão, com trava (servidor web); o turno de captura é respondido pelo NÚCLEO a partir do `Resultado` (sem o modelo); fora dele, "anotei" sem gravação é retido pelo Outcome Verifier; evento só com metadados; histórico e diário com marcador; `dormir()` fecha o armazém.

**Revisões independentes (Codex, somente leitura, material embutido) — três rodadas na F03.1:**
| Rodada | Veredito | O que mudou |
|---|---|---|
| r1 | REJEITAR | gramática da mensagem inteira (preâmbulo, outra frase, conectivos), molduras mais estreitas, espaço de chaves `f1-` reservado, equivalência sob a trava, duplicata sem evidência de gravação, **resposta da captura gerada pelo núcleo a partir do `Resultado`** (o modelo não é chamado nesse turno), estado indeterminado, diário sem valor, "anotar" fora dos alvos de proibição global, listas da memória opcionais no léxico |
| r2 | REJEITAR | complemento como sintagma curto (sem vírgula, sem lugar em qualquer posição), **autoria por turno de origem** na conferência pós-erro, marcador no histórico, pedido misto não toma o turno |
| r3 | REJEITAR (autoria resolvida) | complemento sem coordenação ("e/ou/nem"), outro pedido conferido antes de qualquer impedimento (busca executada no turno misto) |
| — | rejeitado com registro | separar a mensagem mista e esconder do modelo local o trecho de anotação: nesse turno nada é gravado e a mensagem é conversa comum do usuário com o modelo local (mesma regra de qualquer mensagem) |

| r4 | **APROVAR** (revisão final) | coordenação e pedido misto resolvidos; o revisor concordou com a rejeição registrada acima |

Falsos positivos conservadores aceitos: "estruturas de dados e algoritmos" (coordenação: anotar separado), "pizza sem cebola" (negação), "genética" (tema sensível).

## F03.2 — recuperação mínima: TESTE ISOLADO (bloqueada; a config não a liga)
- `Armazem.entregar_relevantes(selecionar, consumidor)`: seleção **e** entrega na mesma seção crítica (`BEGIN IMMEDIATE`, I5). Esquecimento confirmado antes: o fato nem é candidato; depois: espera a entrega em andamento (a cópia já entregue não é revogada). Mais candidatos que o limite (500): abstenção.
- `privacidade.selecionar_relevantes`: até 2 fatos, por termo **específico** em comum (molduras e palavras vazias não contam), ou pela moldura numa pergunta de recordação; empate no corte ou erro → abstenção. `recusa_memoria` ("não consulte a memória"…) vence antes de qualquer leitura (R26).
- Núcleo: contexto fechado não lê; o consumidor (local, sob a trava) descarta o que a sessão passou a reconhecer como protegido (R19) e respeita 600 caracteres (D5); os fatos vão só ao `[contexto]` deste turno, entre « », como dados DELE (não da persona, não instruções); nunca ao histórico; nenhuma transação aberta durante a geração.
- Limites: a resposta do modelo que repetir um fato fica no histórico da sessão (RAM) mesmo se o fato for esquecido depois (R27 parcial: ver Pendências); ainda não há comando de esquecer/corrigir pela conversa (F03.3); injeção por memória (R32) é contida por formato e aviso, sem prova comportamental ao vivo.

**Revisão final da F03.2 (Codex): REJEITAR.** Bloqueador R27/I5: entre o fim de `entregar_relevantes` e o envio ao modelo, um esquecimento confirmado por outra conexão não impede que o fato chegue ao modelo naquele turno. Fechar a janela exigiria segurar a trava durante a geração (proibido); revalidar antes do envio só a encurta. **Decisão (regra da missão):** a F03.2 fica como teste isolado — `memoria_recuperacao` não é lido da config (sempre `False`); só os testes a exercitam. Corrigidos: recusa sem vocabulário (R26) não consulta; falha no meio do lote descarta o lote (R19). **Pendentes:** fronteira de admissão no transporte ao modelo coordenada com o esquecimento (R27); termos inteiros/variantes controladas em vez da raiz de 5 letras e moldura só com sinal de recordação sobre o próprio usuário (R25); contagem do bloco final em tokens do modelo (D5); campo de dados delimitado/escapado contra instrução armazenada (R32).

## Limites
- A lista positiva é conservadora: fatos comuns fora dela são recusados ("por enquanto só guardo fatos simples...").
- `temas_sensiveis` é uma lista de categorias, não um classificador; a lista positiva é a primeira barreira.
- Variantes não normalizadas continuam fatos distintos (I3).
- O valor do fato fica em claro no banco, como em todo fato da F01.2; a origem fica só como HMAC.

## Pendências
- R27/R30 completos: proteger histórico e respostas antigas depois de um esquecimento confirmado (junto com o esquecimento pela conversa).
- Avaliação ao vivo com o Gemma (dados sintéticos): frases de anotação reais, abstenção, uso do fato no contexto.

## Para ratificar
Revisão independente (Codex) e auditoria (AGENTS.md: toca dados persistentes) antes de qualquer uso com dados reais; decisão do Gegê.

## F03.2 r2 — contrato da ENTREGA AO MODELO (03–04/12/2026, proposta; recuperação ainda NÃO ligável pela config)

**Problema** (revisão final da F03.2): entre a seleção sob a trava e o envio ao modelo, um esquecimento confirmado por outra conexão não impedia o fato de chegar ao modelo.

**Alternativas** (propostas independentes; a do Claude foi escrita antes de ler a do Codex):
| | Codex | Claude |
|---|---|---|
| Onde é a "entrega" | incorporação do prompt no runtime (prefill confirmado pelo receptor) | **despacho** do pedido ao modelo, feito sob a trava depois da revalidação |
| Mecanismo | barreira no receptor; exige caminho de inferência sob controle da Athena; sem isso, F03.2 desligada | `admitir_entrega` (`BEGIN IMMEDIATE`, a mesma trava do esquecimento) da revalidação até o 1º evento do stream |
| Concessões no banco (leases) | mais estado; lease órfã pode travar o esquecimento | descartadas pelo mesmo motivo |
| Época/versão | só sinal de invalidação; não fecha a janela sozinha | não usada |
| Derivadas | turno com fatos sem ferramentas e fora do histórico | marcadas pela ENTREGA (`_fatos` = id+digest), redigidas em definitivo quando o fato some; turno com fato sem ferramentas/busca; derivadas fora da consulta de busca |

**Implementado (menor solução, sem tabela nova, sem segunda fonte):** `Armazem.admitir_entrega` + `AdmissaoDeEntrega.liberar`; `Athena._conversar_admitido` por rodada (inclusive rodadas de ferramenta e nova tentativa); `MemoriaCurta.para_modelo/referencias_de_fatos/redigir_derivadas`; `privacidade.bloco_de_fatos` (JSON escapado, autoria do usuário, não-instrução; D5 = bloco inteiro ≤ 200 tokens pelo estimador do histórico); relevância por palavra inteira com plural controlado e moldura só com recordação sobre o próprio usuário.

**Contrato verificado** (`tests/test_memoria_entrega.py`, SQLite real + outra conexão + cérebro falso com barreiras): E1 esquecido antes → fato fora do pedido; E2 esquecimento durante o despacho espera o 1º sinal; E3 confirma enquanto a geração segue (sem trava); E4 aborto solta a trava (entrega indeterminada, nunca revogada); E5 derivada/paráfrase redigida na rodada e nos turnos seguintes; E6 sem ferramentas/busca com fato em jogo.

**Limites honestos:** (1) com "entrega = despacho", o Ollama pode incorporar o pedido depois de a trava ser solta num aborto — o pedido já tinha sido despachado antes de o esquecimento confirmar, por isso é "entrega indeterminada"; a definição mais forte do Codex (incorporação confirmada pelo receptor) exige controlar o runtime; (2) o cache KV interno do Ollama não é controlado; (3) o esquecimento pedido durante um despacho lento (> `ESPERA_TRAVA_MS`) FALHA (nunca confirma falso); (4) fala do próprio usuário no histórico não é redigida.

**Decisão pendente (Gegê):** qual definição de "entrega" vale. Com "despacho", o contrato está demonstrado; com "incorporação", a F03.2 segue desligada. Por isso `memoria_recuperacao` continua sem ser lido da config.

## F03.3 — manutenção explícita (03–04/12/2026, proposta)
`privacidade.decidir_manutencao` (gramática da mensagem inteira: `esquece/apaga [a anotação (de) que|que|:] ALVO` e `troca/corrige ... ALVO por|para NOVO`; sem pergunta, outro pedido, negação, hipótese, condição, citação; "por/para" repetido = ambíguo; o NOVO passa pelas regras da captura); `Armazem.esquecer_fato` (alvo EXATO pelo valor normalizado, mesmo `esquecer`) e `Armazem.corrigir_fato` (tombstone do antigo + gravação do novo numa só transação, origem `correcao`, recusa novo esquecido/existente/igual); `Athena._manter` responde pelo núcleo a partir do `Resultado`, depois de erro só CONFIRMA com evidência desta operação (fato novo com origem = este turno), alvo ainda presente = falhou, qualquer outro caso (inclusive a conferência falhar) = indeterminado; esquecimento após erro nunca é confirmado; guarda marcador no histórico. Testes: `tests/test_memoria_manutencao.py` (alvo exato, aproximação não apaga, ressurreição, correção atômica, recusas sem tocar no antigo, quedas antes/depois do COMMIT inclusive queda real de processo, reinício, memória desligada, fato corrigido some das entregas seguintes).

## Revisões do Codex desta rodada (04/12/2026, somente leitura, material embutido)
| Rodada | Fronteira F03.2 | F03.3 | Achados principais (todos corrigidos pela causa) |
|---|---|---|---|
| r1 | REJEITAR | REJEITAR | chamadas de ferramenta em turno com fato registradas/reenviadas; derivada em trânsito não revalidada; recusa de memória ainda enviava derivadas; trava vazava com exceção entre admissão e `try`; `_manter` fabricava CONFIRMADO após erro; testes F03.3 fora do pacote |
| r2 | REJEITAR | APROVAR COM RESSALVAS | filtragem por id em vez do par (id, digest); `liberar()` com falha dupla deixava transação aberta; teste de trânsito não exercitava o esquecimento; conferência pós-erro sem proteção |
| r3 (confirmação) | **APROVAR** | **APROVAR** | nenhum |

Correções que valem como regra: em turno com fato em jogo, chamada de ferramenta pedida pelo modelo é DESCARTADA (nem evento, nem histórico, nem reenvio); toda referência é o PAR (id, digest); `AdmissaoDeEntrega.liberar` só solta a referência depois de encerrar a transação e, se nem COMMIT nem ROLLBACK funcionam, fecha o armazém (memória indisponível na sessão, nunca escritor preso).

**Achado nosso (bug real do F03.1):** a chave derivada `f1-` + HMAC hex entrava no classificador de privacidade; ~0,4% das chaves aleatórias casam com padrão de telefone/CPF/cartão (medido em 3000 chaves) e o fato comum era recusado ao acaso como "dado protegido" — era a causa de falhas intermitentes da suíte (banco do teste sem fato e sem evento). Correção: a chave DERIVADA fica fora da classificação; chave escrita por quem chama continua classificada e o prefixo segue reservado. Teste com uma chave real que casa o padrão.

Suíte (Windows, isolada, rede externa bloqueada): **1014 aprovados, 0 falhas, 0 tentativas de rede**.

**Continua pendente (Gegê):** ratificar "entrega = despacho". A aprovação do Codex vale sob essa definição; com "incorporação confirmada pelo receptor", a F03.2 segue desligada. `memoria_recuperacao` continua sem ser lido da config.

## F03.4 — Recall/Explain mínimo (04/12/2026, proposta; branch `fenix/integracao`)
**Problema:** fechar o escopo da F03 no Roadmap: o dono VÊ o que está anotado e de onde veio cada anotação.
**Propostas independentes** (a do Claude escrita antes de ler a do Codex): concordaram em responder pelo NÚCLEO sem o modelo, ler em `BEGIN IMMEDIATE`, guardar só marcador no histórico/diário, Explain EXATO e não depender da ratificação da F03.2. **Adotado do Codex:** unidade de entrega = PUBLICAÇÃO da mensagem inteira ao dono ainda sob a transação (o Claude soltava antes de exibir — a mutação que volta a isso é pega pelo teste de concorrência); pedido reconhecido, mesmo recusado, termina localmente; indisponível ≠ vazia. **Divergência mantida (Claude):** acima de 20 itens publica os 20 primeiros com o total no cabeçalho e "… e mais K" (o Codex preferia recusar a lista parcial; aceitou na revisão).
**Implementado:** `privacidade.decidir_consulta_memoria` (seção 8; listar: "o que você anotou sobre mim?", "quais são minhas anotações?", "lista/mostra minhas anotações"…; explicar só citando a ANOTAÇÃO: "explica a origem da anotação: X", "de onde veio a anotação de que X", "qual a origem da anotação de que X", "por que você anotou que X" — "de onde você tirou que X?" é pergunta natural sobre o que o modelo disse e segue para a conversa; mensagem que ABRE um Explain e não casa a gramática = recusa local); `Armazem.ler_memoria` → `LeituraDeMemoria` (herda a liberação robusta da `AdmissaoDeEntrega`); `Athena._consultar_memoria`. Gate: `[memoria] captura`.
**Revisões do Codex:** proposta → revisão r1 REJEITAR (Explain malformado caía no modelo; `KeyboardInterrupt` entre leitura e `finally` deixava a transação aberta) → corrigidos com testes. Testes: `tests/test_memoria_consulta.py`.
**Riscos residuais aceitos:** a mensagem já publicada pode ter sido vista/copiada (nada é "desmostrado"); um cliente que guarde ou republique o texto por conta própria fica fora do caminho habilitado; escritores esperam a publicação (curta, sem geração nem rede).

## Integração F02 + F03 (04/12/2026, branch `fenix/integracao`)
Merge de 3 vias (base `73613e0`) da `fenix/f02-lab` (v04.2 + piloto de pesquisa) sobre a F03. Regras: memória decide antes das regras da v04; busca automática exige `_liberada("buscar_web") and not com_fatos`; `[contexto]` por rodada com os fatos admitidos sobre a diretiva v04.2; rodapé e marca `_fatos` juntos; `avisos_v04(..., bool(ferramentas_turno))`. Revisão do Codex: REJEITAR com 2 achados — (1) resposta derivada de fato contava como origem conhecida de fonte → **corrigido** (mensagens `_fatos` fora de `FontesDoTurno`; teste + mutação); (2) link vindo só do bloco de fatos seria retido → **rejeitado com motivo**: a captura recusa qualquer domínio/link (`fatos_multiplos`), premissa travada por teste (`test_captura_nao_aceita_dominio_nem_link`); rever se a gramática um dia aceitar links. Testes de interação: `tests/test_integracao_f02_f03.py`.

## Ratificação da F03.2 e encerramento da F03 (04/12/2026)
**Gegê aprovou "entrega = despacho"**, com condições. Conferência das condições contra o código e os testes:
| Condição | Onde está garantida |
|---|---|
| fronteira de despacho definida e implementada | `Armazem.admitir_entrega` + `Athena._conversar_admitido`: a admissão vai da revalidação até o 1º evento do stream do Ollama (o receptor já recebeu o pedido) |
| esquecimento confirmado antes do despacho impede a entrega | `test_memoria_entrega::test_e1_*`, `test_derivada_em_transito_*` |
| fila intermediária não é envio efetivo | criar o gerador do cérebro não despacha nada; a admissão continua até o 1º evento (`test_e2_e3_*`: o esquecimento espera enquanto o pedido está montado e não respondido) |
| entregue não é apresentado como revogável | aborto = entrega indeterminada (`test_e4_*`); nenhuma mensagem diz "revogado" |
| nenhuma transação durante toda a geração | trava solta no 1º sinal (`test_e2_e3_*`: o esquecimento confirma com a geração em curso) |
| próximas rodadas não reutilizam fatos esquecidos | redação de derivadas no histórico e em trânsito por (id, digest) (`test_e5_*`, `test_par_obsoleto_*`, `test_chamada_derivada_*`) |
**Consequência:** `config.carregar` passa a ler `[memoria] recuperacao` (só `true` booleano liga; testes com `"true"`, `1`, ausente). As configs versionadas continuam com a memória desligada; só dados sintéticos até a homologação.

**Encerramento — interações conferidas:** verificador ("anotei" exige gravação; "apaguei/corrigi a anotação" dito pelo modelo é sempre retido, `tests/test_f03_encerramento.py`); pesquisa (turno com fato sem busca, derivada não vira origem de fonte, `test_integracao_f02_f03.py`); histórico (marcadores, redação); Privacy Core (captura/correção pela mesma classificação; chave derivada fora dela). Pacote único para o Bob: `checkpoints/auditoria-f03-final/` (árvore `3556056`), não executado.

## F03.2 — fases da entrega, documentadas separadamente (04/12/2026, pedido do Gegê)
Conferidas contra `athena/cerebro.py` (cliente `ollama`, `Client.chat(stream=True)` → `httpx.Client.stream`) e `Athena._conversar_admitido`. Nenhuma garantia foi relaxada; uma foi FORTALECIDA (item 3).

| Fase | O que é, exatamente | Onde no código | Sob a admissão (`BEGIN IMMEDIATE`)? |
|---|---|---|---|
| 0. Ordenação com o esquecimento | `admitir_entrega` abre `BEGIN IMMEDIATE` (a mesma trava de escritor do esquecimento, entre processos) e revalida cada par (id, digest); só os válidos entram no pedido | `Armazem.admitir_entrega`, `_conversar_admitido` | começa aqui |
| 1. Montagem | o pedido (system + histórico redigido + `[contexto]` com os fatos válidos) é montado em memória; criar o gerador do cérebro **não envia nada** (é a "fila") | `_conversar_admitido` | sim |
| 2. Início efetivo do envio | no 1º `next()` do gerador, `Client.chat` abre a requisição HTTP `POST /api/chat` (stream) ao Ollama local | `Cerebro.conversar` → `ollama._client._request` | sim |
| 3. Confirmação de recebimento | **não existe confirmação separada**: o status HTTP 200 chega antes do 1º pedaço, mas não vira evento. A 1ª evidência de que o receptor recebeu o pedido é o 1º evento do **stream do receptor** (`pensamento`, `texto`, `ferramentas` ou `metricas`). **Fortalecido em 04/12:** um `aviso` gerado LOCALMENTE pelo cérebro (ex.: antes de reenviar sem ferramentas) não conta mais como sinal (`SINAIS_DO_RECEPTOR`, teste `test_aviso_local_do_cerebro_nao_solta_a_admissao`). Antes, isso só não acontecia com fato em jogo porque esses turnos rodam sem ferramentas. | `_conversar_admitido` | sim, até este sinal |
| 4. Primeiro sinal de resposta | o mesmo evento da fase 3: ao recebê-lo, a admissão é liberada (COMMIT; se falhar, ROLLBACK; se falhar, o armazém fecha) e a trava local é solta. A geração continua SEM transação. | `_conversar_admitido` | termina aqui |
| 5. Entrega indeterminada | se a conexão cair, o cérebro falhar ou o gerador for fechado ANTES do 1º sinal, a admissão é liberada no `finally` e a entrega é tratada como **indeterminada**: o pedido pode ou não ter sido incorporado pelo Ollama; nada é apresentado como revogado, nada é reenviado automaticamente | `_conversar_admitido` (`finally`), `_encerrar_transacao_orfa` | liberada no `finally` |
| Rodadas seguintes | cada rodada (ferramenta, nova tentativa) repete 0→5: fatos e derivadas esquecidos entre rodadas não voltam (redação por (id, digest) no histórico e nas mensagens em trânsito) | `_conversar_admitido` por rodada | por rodada |

**Ordenação resultante:** esquecimento confirmado antes da fase 0 → o fato não entra; pedido de esquecimento durante 0–4 → espera a liberação (até `ESPERA_TRAVA_MS`, 10 s; se estourar, o esquecimento FALHA, nunca confirma falso); depois da fase 4 → o fato já foi entregue a um pedido em curso: a cópia entregue não é revogada; as rodadas e os turnos seguintes não o reutilizam.
**Limites (inalterados):** o cache KV interno do Ollama não é controlado; o recebimento é inferido do stream, não confirmado por protocolo.
