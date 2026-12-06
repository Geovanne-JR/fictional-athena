# Operação Argos — inventário consolidado de achados (05/12/2026, árvore base `d60adc5`)

> **Atualizado pela Argos II (06/12):** destino final dos 31 achados em `ARGOS_II.md` §2 (27 corrigidos).

Fontes: **Codex** (4 investigações independentes por fronteira, sem as conclusões do Claude: A turno/autorização,
B memória/armazém, C servidor/presença/voz/audição/iniciativa, D Code/operação/config) e **Claude** (análise
sistêmica + reproduções). **Bob:** pacote preparado, **não executado** (sem autorização financeira nesta operação).
Pareceres brutos: `checkpoints/revisoes-codex/argos/`.

Critério: um achado só é "confirmado" com reprodução sintética que **falha na árvore original** e passa depois da
correção (`tests/test_argos.py`; prova inversa registrada no relatório mestre). Concorrência que o serviço impede
(turnos serializados por uma trava por Athena; terminal sequencial) vira "latente", não defeito alcançável.

Classes: **B** bloqueador de homologação · **I** defeito importante · **M** melhoria não bloqueante · **L** limitação
conhecida · **H** hipótese não demonstrada · **P** preferência subjetiva.

## 1. Corrigidos nesta operação (reproduzidos antes; regressão em `tests/test_argos.py`)
| ID | Origem | Classe | Invariante | Causa fundamental | Correção (fronteira dona) | Nova auditoria |
|---|---|---|---|---|---|---|
| ARG-01 | Codex B5 | **I** | 1, 5 | `INTEGER PRIMARY KEY` reutiliza o maior id apagado; "apaga #1" repetido apagava a tarefa NOVA | contador monotônico em `meta` na mesma transação (`ariadne.criar`) | P2 |
| ARG-02 | Codex B7 | M | 6 | `retomar #N` resolvia sem filtrar estado; texto alegava "aberta atualizada por último" | resolver só ABERTAS; texto neutro por número | P2 |
| ARG-05 | Codex A3 | **I** | 1, 2 | executor só conferia vigência para saída externa; leitura local (`status_do_pc`) rodava com turno encerrado | executor recusa QUALQUER ferramenta com turno encerrado | P2 |
| ARG-06 | Codex A5 | **I** | 6, 7 | busca "confirmada" pelo nº bruto de itens; o filtro descartava todos e o desfecho seguia confirmado | `FontesDoTurno.registrar`: zero fonte verificável → FALHOU (sem evidência, efeitos mantidos) | P2 |
| ARG-07 | Codex A7 | M | 6 | "tentei pesquisar" aceitava diário só com DNS | exige efeito que ENVIOU algo (≠ DNS) | P2 |
| ARG-09 | Codex D1 | **B** (laboratório) | 4, 9 | portão da candidata só exige isolamento com algo experimental ligado; a pré-alfa tratava config "de sempre" com `data` real como sintética e a copiava | `portao(..., exigir_isolamento=True)` na pré-alfa | P2 |
| ARG-10 | Codex D5 | **I** | 6, 7 | diagnóstico lia `.json()` sem conferir status; versão inválida virava "desconhecida" mas "disponível" | HTTP de erro e versão inválida → indisponível | P2 |
| ARG-11 | Codex D6 | M | 7, 12 | `import httpx` fora do tratamento derrubava o diagnóstico inteiro | ausência tipada (`httpx_ausente`) | P2 |
| ARG-12 | Codex C5 | **I** | 11 | presença trocava a instância da voz ANTES de conferir turno/sessão | conferir turno/sessão primeiro | P1/P2 (servidor/HUD) |
| ARG-13 | Codex C4 | M | 10, 12 | `/api/limpar` e `historico()` seguravam a trava sem avisar observadores → HUD preso em "ocupada" | `_notificar()` após liberar | P1/P2 |
| ARG-14 | Claude (F12 Gemma) | **I** | 6 | verificador sem categoria para percepção ("vi sua cara de estresse" sem câmera) | categoria `percepcao` no léxico versionado + `EXIGE` (nenhuma ferramenta prova → sempre retida); idiomas comuns fora | P2 |
| ARG-15 | Claude (F12) | M | 6 | motivo fixo de recusa da memória afirmava limite de CATEGORIA falso ("salva no meu Drive", "anota que eu gosto de…") | motivo verdadeiro: formato e destino (sem acesso a Drive/e-mail/serviços) | P2 |
| ARG-16 | Codex A1 | **I** (latente) | 1, 2 | decisão e escrita separadas por `yield` (tarefa) ou espera de trava (memória); a escrita não reconferia a vigência | reconferir a vigência imediatamente antes de escrever | P2 |
| ARG-17 | Codex C2 | I (não integrado) | 3 | audição só conferia cancelamento ANTES do STT | reconferir antes e depois da transcrição | P3 |
| ARG-18 | Codex C10 | M (não integrado) | 11 | ponte visual de fala sobrevivia à troca de turno | zerar na troca de turno | P3 |
| ARG-19 | Codex D3 | I (não integrado) | 3 | barreira do Code lia o relógio fora da trava | relógio da entrega lido dentro da trava | P3 |

## 2. Pendentes que dependem de DECISÃO do Gegê
| ID | Origem | Classe | Achado | Opções |
|---|---|---|---|---|
| ARG-28 | Codex C1 + Claude | **I** | "Sair" no navegador não revoga nada: o cookie é derivado do token (determinístico), continua válido para sempre em HTTP e WebSocket; o WS aberto segue autorizado | (a) sessões no servidor em RAM (login some a cada reinício); (b) "geração" persistida: sair revoga TODOS os aparelhos; (c) manter e documentar (só o dono usa; trocar o token revoga tudo) |
| ARG-25 | Codex B3 | **I** | Restaurar um backup traz de volta TAREFAS apagadas (só fatos têm tombstone; F-ADR-010 decidiu não criar tombstone de tarefa) | (a) tombstone de tarefa por identidade estável (muda a F-ADR-010); (b) aceitar como semântica de restauração e avisar no relatório da restauração |

## 3. Pendentes técnicos (sem decisão nova; próxima fatia)
| ID | Origem | Classe | Achado | Menor correção | Onde |
|---|---|---|---|---|---|
| ARG-24 | Codex B2 | **I** | queda no meio da troca da restauração + abertura do `Armazem` cria banco VAZIO no caminho canônico; a nova tentativa ignora os tombstones da geração guardada | marcador durável de troca; abertura recusa enquanto existir; restauração retoma a troca registrada | P2 |
| ARG-22 | Codex A6 | **I** | link explícito é aprovado se o DOMÍNIO apareceu nos resultados, mesmo com caminho inventado | comparar URL canônica completa para links; domínio só para atribuição textual (medir com citações reais do Gemma antes) | P2 |
| ARG-27 | Codex B6 | M | restauração confere o backup e depois copia (janela de troca do arquivo) | conferir hash/impressão na cópia preparada | P2 |
| ARG-29/30 | Codex C3/C6 | I (P3) | barge-in atrasado cancela a fala do turno seguinte; `encerrar()` repetido da voz diz sucesso com trabalhador vivo | interrupção condicional à geração observada; estado de conclusão único | P3 voz |
| ARG-31 | Codex C7–C9 | I (P3) | iniciativa: revisão de contexto não é por conexão; parâmetros mutáveis consomem cota sem cartão; "pare" pode revogar consentimento novo | contexto por conexão; congelar parâmetros; validar cartão e revogar na mesma seção crítica | F08 |
| ARG-32/33 | Codex D2/D4 | I (P3) | Code: troca e restauração da raiz entre checagens entrega conteúdo de outra pasta; contrato não sabe que o turno acabou | abertura relativa a handle da raiz; estado de turno encerrado informado pela camada dona | P3 Code |

## 4. Latentes, hipóteses e melhorias (registrados, sem correção agora)
| ID | Origem | Classe | Achado | Por que não agora |
|---|---|---|---|---|
| ARG-20 | Codex A2 | H/M | `_entregues_na_rodada` é estado da INSTÂNCIA; dois turnos intercalados na mesma Athena perderiam a marca | o serviço serializa turnos (trava única); vira defeito se algum dia houver turnos concorrentes |
| ARG-21 | Codex A4 | M | capacidade conferida só no executor; chamar a função registrada direto contorna | nenhum caminho de produção chama direto; defesa em profundidade para a próxima fatia (mover para `liberar_consulta`) |
| ARG-23 | Codex B1 | L | restauração exclui instâncias da Athena (trava de instância), não usuários diretos da API `Armazem` | documentado: restaurar com tudo fechado |
| ARG-26 | Codex B4 | H | limpeza do WAL na mesma conexão de uma leitura concorrente | o núcleo serializa o armazém por `_trava_memoria`; não reproduzido em caminho suportado |
| ARG-34 | Codex D7 | M | painel da candidata ignora a política de turno do inventário | apresentação; rotular "segundo a configuração" |
| ARG-35 | Claude | L | gramática de captura estreita ("anota que eu gosto…", "tenho prova amanhã" → condicional) | conservadorismo deliberado (F-ADR-006); o motivo agora é verdadeiro (ARG-15) |
| ARG-36 | Claude | M | **seis fontes de verdade sobre capacidades** (autoconhecimento, `candidata.HOMOLOGACAO`, `prealfa.MODALIDADES`, `prompt.avisos_de_capacidade`, `resultado.EXIGE`, núcleo) — origem comum de ARG-14 e ARG-34 | ver `SIMPLIFICACAO.md`; não criar módulo novo sem decisão |
| ARG-37 | Claude (mutação M1) | M | conferência de turno no portão de rede é redundante (a vigência recusa depois) e não tem teste próprio | teste de contrato para contexto inválido |
