# Operação Argos — matriz de invariantes, evidências e fronteiras de confiança (05/12/2026)

**Estados da garantia:** **D** demonstrada (teste que falha sem a proteção, no escopo dito) · **PD** parcialmente
demonstrada · **H** hipótese não verificada · **C** contradita por evidência (defeito aberto) · **L** limitação
conhecida e aceita · **NI** capacidade ainda não integrada. Nenhuma linha vale fora do escopo testado: os testes são
sintéticos, sem rede, com modelo simulado (salvo onde dito), numa máquina Windows.

## 1. Invariantes transversais
| ID | Garantia | Responsável (fronteira) | Caminhos alternativos | Testes / evidência | Limites | Estado | Homologação |
|---|---|---|---|---|---|---|---|
| INV-01 | operação privilegiada só com autorização válida | `ferramentas.executar` (capacidade + vigência) · `rede._admitir` (efeito, destino, teto) · `codigo_politica` | função registrada chamada direto (ARG-21, sem uso em produção) | `test_piloto_pesquisa`, `test_portao_rede`, `test_argos::arg05`, `test_codigo_politica`; mutação M5 detectada | camada de turno do portão sem teste próprio (ARG-37) | **D** (executor, portão); **PD** (Code) | P1/P2; Code P3 |
| INV-02 | turno encerrado não inicia operação | `Vigencia` (trava) + executor + escrita do armazém (ARG-16) | decisão→`yield`→escrita (corrigido); concorrência de turnos (serializada pelo serviço) | `test_f011_r4/r5`, `test_argos::arg05/arg16` (tarefa e memória) | ARG-20 latente se turnos ficarem concorrentes | **D** no núcleo serializado | P2 |
| INV-03 | revogação respeitada na fronteira do contrato | memória: `admitir_entrega` (entrega = despacho); iniciativa: portão; Code: `_barreira` | Code: troca de raiz (ARG-32); iniciativa: "pare" × consentimento novo (ARG-31) | `test_memoria_recuperacao*`, `test_iniciativa*`, `test_argos::arg19` | cache KV do Ollama fora do alcance | **D** memória; **C** Code/iniciativa (NI) | P1; P3/F08 |
| INV-04 | dado protegido não alcança destino não autorizado | Privacy Core (`decidir_consulta`, `decidir_url`, `sanitizar_saida` + fragmentos F-ADR-017), canais de voz | voz só canal `resposta`; admin sanitiza caminhos | `test_privacidade*`, `test_streaming_fronteira`, `test_voz*`; mutação M2 detectada | fragmentos < 4 ou < 1/3, por extenso, codificados (L) | **D** no escopo; **L** declarados | P1/P2 |
| INV-05 | o esquecido não é reutilizado (caminhos cobertos) | `Armazem` (tombstone HMAC, limpeza física), recuperação, restauração (reaplica tombstones) | restaurar backup sem fonte nova (L, avisado); queda no meio da troca (ARG-24); tarefas apagadas (ARG-25) | `test_memoria_manutencao`, `test_restauracao`, `test_persistencia*`; mutações M6/M7 detectadas | ARG-24 aberto; ARG-25 decisão | **D** fatos em operação normal; **C** queda na troca | P1/P2 |
| INV-06 | nada anunciado como confirmado sem evidência | `Resultado`/`Desfecho` + verificador `EXIGE` (léxico versionado) + `FontesDoTurno` | links pelo domínio (ARG-22); percepção (ARG-14, corrigido); zero fontes (ARG-06, corrigido) | `test_resultado*`, `test_honestidade_gemma`, `test_argos::arg06/07/14`; mutação M3 detectada | verificador é lexical (frase fora do léxico passa) | **PD** (C para ARG-22) | P2 |
| INV-07 | falha não aparece como sucesso | executor (`FalhaDeTransporte`), núcleo (`PENDENTE` indeterminado), admin/pré-alfa | diagnóstico com HTTP de erro (ARG-10, corrigido) | `test_resiliencia`, `test_argos::arg10/11` | — | **D** no escopo | P2 |
| INV-08 | conteúdo de ferramenta/página/arquivo não concede permissão | `abrir_turno` decide a política ANTES; resultados entram como DADO; Code marca `dado_nao_confiavel` | — | `test_piloto_pesquisa` (§11 injeção), `test_codigo*` | depende do modelo não "obedecer" ao dado; o efeito é bloqueado pela política, não pelo modelo | **D** (efeito); **H** (comportamento do modelo) | P1 |
| INV-09 | config experimental não contorna homologação | `candidata.portao` (+ `exigir_isolamento` na pré-alfa) | pré-alfa com config "de sempre" (ARG-09, corrigido) | `test_candidata`, `test_prealfa`, `test_argos::arg09` | o portão é por arquivo de config; quem roda `python -m athena --config X` assume o risco | **D** no lançador | P2 |
| INV-10 | capacidade desligada não produz efeito | flags da config + executor + núcleo (memória desligada não abre o banco) | painel mostra "disponível" ignorando política de turno (ARG-34, só apresentação) | `test_memoria_captura` (desligada), `test_ariadne` (desligada), `test_prealfa` | — | **D** | P1/P2 |
| INV-11 | evento atrasado não modifica o turno errado | `presenca.Projecao` (turno/sessão/instância/revisão), servidor (identidade sob trava), `reacoes.Diretor` | voz: barge-in atrasado (ARG-29, NI); iniciativa (ARG-31, NI) | `test_presenca_hud`, `test_voz_revisao`, `test_argos::arg12/18` | — | **D** presença; **C** voz/iniciativa (NI) | P1; P3 |
| INV-12 | falha de componente independente fica isolada | núcleo (turnos sem modelo), admin (sondas independentes), pré-alfa | `httpx` ausente derrubava o diagnóstico (ARG-11, corrigido) | `test_resiliencia`, `test_argos::arg11` | — | **D** no escopo | P2 |

## 2. Fronteiras de confiança (de fora para dentro)
```
 [usuário: texto]──► Privacy Core (abrir_turno: política IMUTÁVEL do turno; aprende proteção em RAM)
                         │
 [modelo (Ollama, 127.0.0.1)] ──propõe──► executor (capacidade, vigência, argumentos) ──► portão de rede
      ▲     não confiável                    │                                         (efeito, destino, teto,
      │                                      ▼                                          DNS/TLS, diário)
      │                         [internet: resultados = DADO não confiável] ──► FontesDoTurno (link público,
      │                                                                         sem fonte → FALHOU)
      └── [contexto] (fatos admitidos sob trava; JSON de dado) ◄── Armazém SQLite (HMAC, tombstones)
                         │
 resposta do modelo ──► RetencaoDaRodada ─► sanitizar_saida (+ fragmentos) ─► verificador EXIGE ─► histórico
                         │
                         ▼
 eventos (canal) ──► terminal │ servidor 127.0.0.1 (token/cookie, origem, sessão/turno sob trava) ──► HUD
                              │ voz (só canal "resposta"; NI) · audição (1 fala/autorização; NI)
 [disco do usuário] ──► Athena Code (raiz autorizada, handle conferido, segredo mascarado; NI, somente leitura)
 [operador] ──► admin / pré-alfa (loopback, mode=ro, isolamento de laboratório)
```
Fronteiras fracas encontradas: sessão web sem revogação (ARG-28), troca da restauração sem marcador (ARG-24),
link por domínio (ARG-22), raiz do Code entre checagens (ARG-32).

## 3. Atualização da Argos II (06/12/2026) — só as invariantes afetadas
| ID | Antes | Depois | Evidência nova |
|---|---|---|---|
| INV-01 (autorização) | PD no Code; sessão web sem revogação | **D** sessões web: admissão sob a trava das sessões; Code recusa turno encerrado | `test_argos2::test_a_*`, `test_e_code_*`, `test_r6` |
| INV-02 (turno encerrado) | D no núcleo | + Code (`encerrar_turno`); camada do portão com teste próprio (mutante M1 morto) | `test_argos2::test_f_*`, `test_r6` |
| INV-03 (revogação) | C em sessão web, Code, iniciativa | **D** sessão web (inclusive conexão aberta, ocupada ou ociosa); **D** iniciativa ("pare" atômico); Code: turno encerrado; **L** troca de raiz (D2) | `test_a_*`, `test_r4_*`, `test_e_iniciativa_*` |
| INV-05 (esquecido) | C (queda na troca; tarefas voltavam) | **D** fatos E tarefas em restauração, com queda em 4 pontos, retomada idempotente e hash da geração preparada; **L** sem fonte posterior sobrevivente | `test_b_*`, `test_c_*`, `test_r1`, `test_r2` |
| INV-06 (evidência) | C (link por domínio) | **D** endereço com caminho só se recebido (Markdown, sem esquema, query) | `test_d_*`, `test_r5` |
| INV-07 (falha ≠ sucesso) | — | relatório da restauração só diz "publicada" depois de conferir o hash; `encerrar` da voz não diz sucesso com trabalhador vivo | `test_r1`, `test_e_encerrar_*` |
| INV-11 (evento atrasado) | C na voz | **D** barge-in só interrompe a fala observada | `test_e_barge_in_*` |
Latentes reavaliados (impedidos só pelos chamadores, não por estrutura): ARG-20, ARG-21, ARG-26 — `ARGOS_II.md` §4.
