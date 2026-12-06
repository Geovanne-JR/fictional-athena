# Operação Argos II — encerramento dos achados e fortalecimento das invariantes (06/12/2026)

Branch `fenix/argos-ii` (a partir de `7dd1129`). Decisões do Gegê nesta rodada: **ARG-28** sessões web individuais,
revogáveis, em RAM; **ARG-25** exclusão persistente na Ariadne. Proposta do Claude escrita ANTES da contraproposta
independente do Codex (`docs/decisoes/propostas/F-ADR-018-argos-ii.md`).

## 1. Prova (antes × depois)
- `tests/test_argos2.py`: **23 testes falham na árvore 7dd1129** e passam aqui; os 5 que passam nas duas são controles
  positivos (link recebido, caixa, pontuação final, domínio em prosa, exemplo reservado).
- Mutante **M1** (portão sem conferir o turno), que SOBREVIVIA na Argos, agora é detectado (3 testes, ARG-37).
- Regressões pegas durante a rodada (antes de aceitar): pontuação final dentro do link (teste do piloto F02); nome da
  geração guardada colidindo no mesmo segundo; teste de WebSocket que travava no código antigo (limitado a 1 leitura);
  uso errado da API `esquecer` (chave) num teste meu — o contrato do armazém estava certo.

## 2. Veredito por achado (os 31 da investigação original do Codex + os do Claude)
| Origem | ID | Destino | Evidência |
|---|---|---|---|
| A1 tarefa após expirar | ARG-16 | **corrigido** (Argos) | `test_argos::arg16_*` |
| A2 marca de memória entre turnos | ARG-20 | **latente — impedido só pelos chamadores** (trava do `Servico`, terminal sequencial); `Athena.responder` não tem guarda própria | análise; recomendação no §4 |
| A3 executor com turno fechado | ARG-05 | **corrigido** (Argos) | `test_argos::arg05` |
| A4 capacidade só no executor | ARG-21 | **latente — impedido só pelos chamadores** (nada chama a função registrada direto) | análise |
| A5 busca sem fonte "confirmada" | ARG-06 | **corrigido** (Argos) | `test_argos::arg06` |
| A6 link inventado no mesmo domínio | ARG-22 | **corrigido** (Argos II) | `test_argos2::test_d_*` |
| A7 "tentei" só com DNS | ARG-07 | **corrigido** (Argos) | `test_argos::arg07` |
| B1 restauração × API direta | ARG-23 | **limitação** (restauração exclui instâncias da Athena; quem abre `Armazem` direto fora dela não é coberto; durante a troca, agora recusa pelo marcador) | `test_argos2::test_c_*` (abertura recusada) |
| B2 queda na troca → banco vazio | ARG-24 | **corrigido** (Argos II) | `test_argos2::test_c_*` (4 pontos de queda) |
| B3 restauração devolve tarefa apagada | ARG-25 | **corrigido** (Argos II, decisão do Gegê) | `test_argos2::test_b_*` |
| B4 limpeza do WAL concorrente | ARG-26 | **latente — impedido só pelos chamadores** (`_trava_memoria` do núcleo) | análise |
| B5 número de tarefa reutilizado | ARG-01 | **corrigido** (Argos) | `test_argos::arg01_*` |
| B6 confere antes de copiar | ARG-27 | **corrigido** (Argos II: confere a CÓPIA) | `test_argos2::test_c_copia_adulterada_*` |
| B7 retomar concluída | ARG-02 | **corrigido** (Argos) | `test_argos::arg02` |
| C1 WS após logout | ARG-28 | **corrigido** (Argos II, decisão do Gegê) | `test_argos2::test_a_*` |
| C2 audição após cancelar | ARG-17 | **corrigido** (Argos; desfecho unificado `cancelado` na II) | `test_argos::arg17` |
| C3 barge-in atrasado | ARG-29 | **corrigido** (Argos II) | `test_argos2::test_e_barge_in_*` |
| C4 HUD preso em "ocupada" | ARG-13 | **corrigido** (Argos) | `test_argos::arg13_*` |
| C5 voz atrasada aposenta instância | ARG-12 | **corrigido** (Argos) | `test_argos::arg12` |
| C6 `encerrar` repetido diz sucesso | ARG-30 | **corrigido** (Argos II) | `test_argos2::test_e_encerrar_*` |
| C7 revisão de contexto da iniciativa | ARG-31a | **pendente para a F08** (módulo sem fonte real nem cliente; corrigir ao integrar: contexto por conexão) | — |
| C8 parâmetros mutáveis consomem cota | ARG-31b | **corrigido** (Argos II) | `test_argos2::test_e_iniciativa_*` |
| C9 "pare" revoga consentimento novo | ARG-31c | **corrigido** (Argos II) | `test_argos2::test_e_iniciativa_*` (trava espiã) |
| C10 ponte de fala entre turnos | ARG-18 | **corrigido** (Argos) | `test_argos::arg18` |
| D1 pré-alfa com pasta real | ARG-09 | **corrigido** (Argos) | `test_argos::arg09` |
| D2 raiz do Code trocada entre checagens | ARG-32 | **limitação declarada** até a integração do Code (Windows/Python sem `dir_fd`/`openat`); Code continua isolado | — |
| D3 relógio da barreira fora da trava | ARG-19 | **corrigido** (Argos) | `test_argos::arg19` |
| D4 contrato do Code sem fim de turno | ARG-33 | **corrigido** (Argos II: `encerrar_turno`) | `test_argos2::test_e_code_*` |
| D5 Ollama com HTTP de erro | ARG-10 | **corrigido** (Argos) | `test_argos::arg10` |
| D6 `httpx` ausente | ARG-11 | **corrigido** (Argos) | `test_argos::arg11` |
| D7 painel ignora política de turno | ARG-34 | **melhoria pendente** (só apresentação) | — |
| Claude | ARG-14 percepção, ARG-15 motivo | **corrigidos** (Argos) | `test_argos::arg14/15` |
| Claude | ARG-35 gramática de captura | **limitação** (F-ADR-006) | — |
| Claude | ARG-36 seis fontes de capacidades | **melhoria** (`SIMPLIFICACAO.md`) | — |
| Claude | ARG-37 portão sem teste da camada | **corrigido** (Argos II: teste de contrato; M1 morto) | `test_argos2::test_f_*` |

**Saldo:** 27 corrigidos · 1 pendente para a F08 (C7) · 1 melhoria de apresentação (D7) · 3 latentes impedidos só
pelos chamadores · 2 limitações declaradas (B1, D2) · + limitação/melhoria do Claude (ARG-35, ARG-36).

## 3. Decisões (F-ADR-018; F-ADR-010 atualizada)
- **Sessões web:** ID opaco de 256 bits em RAM, prazo absoluto, `/api/sair` revoga no servidor, `/api/sair_de_todos`
  revoga todas; cada WebSocket associado a UMA sessão (Bearer ganha sessão efêmera da conexão), admissão de cada
  turno SOB a trava das sessões, conexões fechadas ao revogar; reinício invalida tudo. Sem revogação retroativa.
- **Exclusão de tarefa:** mesma tabela `exclusoes`, domínio `tarefa-v1`, identidade HMAC(número, instante de criação),
  sem título; restauração reaplica. **Divergência com o Codex:** ele propôs um UUID novo por tarefa (migração de
  esquema) e admitiu ambiguidade com backups legados; o par (número, criação) já existe em toda tarefa v4, não exige
  migração e não é ambíguo em backup antigo. Mantido o do Claude.
- **Troca da restauração:** cópia conferida (hash, integridade, versão, impressão) ANTES de usar; geração atual ilegível
  ou de outra chave BLOQUEIA a troca salvo `--aceitar-atual-ilegivel` (Codex propôs bloquear sempre; o Claude manteve
  a saída explícita, porque banco corrompido é quando se restaura); marcador durável gravado antes de mexer; `Armazem`
  recusa abrir enquanto ele existir; `--retomar` completa de forma idempotente; arranjo imprevisto = recusa, marcador
  fica; nomes de preparo/geração únicos.
- **Links:** endereço com caminho só passa se a URL estrita (caixa de esquema/host, porta padrão, fragmento, "/" vazio)
  foi RECEBIDA ou escrita na conversa; domínio em prosa/atribuição segue a regra de domínio; `[n]` como antes;
  reservados = exemplo. **Divergência:** o Codex queria preservar o fragmento; o Claude o trata como equivalente (não
  vai ao servidor). Limitação mantida: endereço de API em exemplo de código, fora dos reservados, é retido (já era).

## 4. Latentes: estrutura × chamadores
| ID | Impedido por | Classe | Recomendação |
|---|---|---|---|
| ARG-20 | trava do `Servico` e terminal sequencial (chamadores) | latente | estado da rodada como valor local, se um dia houver turnos concorrentes |
| ARG-21 | ninguém chama a função registrada direto (chamadores) | latente | mover a capacidade para `liberar_consulta` na próxima fatia da pesquisa |
| ARG-26 | `_trava_memoria` do núcleo (chamadores) | latente | conexão dedicada para a limpeza do WAL |
| ARG-37 | vigência do turno (ESTRUTURAL) | resolvido | teste de contrato (Argos II) |

## 5. Riscos residuais
Sem fonte posterior sobrevivente, o esquecido (fato ou tarefa) volta numa restauração (declarado). Usuário direto da
API `Armazem` fora da Athena durante uma restauração (B1). Code: troca de raiz entre checagens (D2) — não integrado.
Iniciativa: revisão de contexto por conexão (C7) — não integrada. Verificador lexical. Cache KV do Ollama.
Sessões web: o que já foi entregue ou começou antes da revogação não volta (por definição).

## 6. Revisão independente das correções e tentativa de refutação (Codex)
Parecer: `checkpoints/revisoes-codex/argos-ii/revisao-e-refutacao.md`. **5 achados, todos aceitos e corrigidos**, cada um
virou regressão (`test_argos2::test_r*`) e cada regressão foi conferida por MUTAÇÃO (removida a correção, o teste falha):
| # | Achado do Codex | Gravidade | Correção |
|---|---|---|---|
| 1 | retomada aceitava banco antigo DA MESMA CHAVE colocado no lugar (impressão = chave, não geração) | **bloqueador** | marcador guarda o SHA-256 do banco e da chave PREPARADOS; a retomada confere o hash |
| 2 | recusa de estado inconsistente podia mover um arquivo antes de detectar a duplicata | importante | todos os conflitos conferidos ANTES de qualquer movimento |
| 3 | marcador e movimentos sem ordem durável para queda de ENERGIA | importante | `_substituir_duravel` da F01.2 para o marcador e cada movimento; fsync de pasta no POSIX; Windows depende de `MOVEFILE_WRITE_THROUGH` (declarado) |
| 4 | WebSocket ocupado num turno (ou ocioso) não percebia revogação/expiração; o "fim" saía depois | importante | espera do turno observa a revogação; despertador na expiração; "fim" só para sessão vigente |
| 5 | pontuação de destino Markdown apagada; query sem esquema escapava | importante | destino delimitado fica inteiro; padrão sem esquema aceita `?` |
Cobertura que o Codex confirmou sem contraexemplo: admissão de turno sob a trava das sessões; tombstone de tarefa sem
título e sem colisão com fato; sequências exercitadas de voz e iniciativa. A entrega do Code com o turno encerrado
DURANTE a leitura ganhou teste próprio (`test_r6`).

## 7. Suíte, pacotes e checkpoints
- Suíte integral (`8013e9a`): **2130 aprovados, 0 falhas, 0 tentativas de rede externa**.
- **P2-final** (`checkpoints/auditoria-p2-final/`, árvore `8013e9a`, `scripts/auditoria/montar_pacote_final.py`,
  reprodutível byte a byte): parte A 145.790 bytes, SHA-256 `85713929…4158D72C`; parte B 142.479 bytes,
  `238B5519…73EAA486`; teto 0,6 cada (estimativa 0,15–0,35 cada). Substitui P2 e P2-Argos (preservados, nunca pagos).
- **P1** continua: partes A/B em `checkpoints/auditoria-consolidada-partes/` (o pacote inteiro também preservado).
- Ordem: P1-A → P1-B → P2-final-A → P2-final-B. Custo total estimado: ~0,6–1,3 Bobcoin; teto somado 2,2 (a CLI só
  confere o teto DEPOIS de cada requisição).
