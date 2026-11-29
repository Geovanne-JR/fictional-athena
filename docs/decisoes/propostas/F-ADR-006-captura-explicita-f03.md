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
