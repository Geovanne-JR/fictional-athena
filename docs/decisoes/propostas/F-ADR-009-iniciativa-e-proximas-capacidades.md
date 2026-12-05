# F-ADR-009 — Portão de iniciativa (Intuition/Sentinela) e contratos de Ariadne e autoconhecimento

**Estado:** proposta do Claude (05/12/2026), escrita ANTES da alternativa independente do Codex. Prova de conceito só com eventos SINTÉTICOS. Ordem do Roadmap respeitada: F07 Ariadne e F08 Sentinela/Intuition v0 vêm depois de F05/F06; aqui só se preparam contratos e o componente comum (o portão), sem nenhuma fonte real.

## Problema
Intuition e Sentinela fazem a Athena falar **sem ser perguntada**. Isso só é aceitável se cada iniciativa respeitar consentimento, frequência, contexto, silêncio e revogação (Roadmap R46/R62/R63) e nunca virar vigilância, pressão por atenção ou ação. Hoje não existe nenhum ponto único que garanta isso.

## Invariantes (definidos antes do código)
- **I1 Consentimento:** nenhuma fonte de sinais vem ligada. Cada fonte tem opt-in explícito, com escopo e data; sem opt-in, o sinal é DESCARTADO (não fica guardado "para depois").
- **I2 Revogação total:** revogar uma fonte (ou tudo) apaga na hora os sinais dela na fila e invalida avaliações em curso (geração, como na voz). Nada da fonte revogada aparece depois.
- **I3 Silêncio manda:** o modo silêncio e o horário quieto seguram TODA iniciativa, inclusive a "urgente". A urgência só fura o limite de frequência.
- **I4 Contexto:** com sessão ocupada (turno em curso), voz falando ou contexto "não interromper" (jogo/foco informado explicitamente pelo usuário), a iniciativa é adiada, não descartada; quando adiada, expira no prazo do sinal.
- **I5 Frequência:** intervalo mínimo global e por fonte, teto por hora; "agora não" do usuário dobra o intervalo daquela fonte (recuo), "pare com isso" equivale a revogar.
- **I6 Sugestão, nunca ação:** o portão devolve uma SUGESTÃO com motivo e proveniência (fonte, código do motivo, quando), sem executor. Agir continua exigindo pedido e confirmação do usuário pelo caminho normal.
- **I7 Determinístico e sem LLM:** decidir se e quando falar não chama o modelo nem lê nada além do sinal recebido (sem monitoramento contínuo). O texto da sugestão é montado de modelos fixos; o modelo só entra se o usuário aceitar conversar sobre ela.
- **I8 Fila limitada e deduplicada:** chave de deduplicação por fonte; fila com teto; sinal expirado sai sozinho.

## Desenho proposto (Claude)
- `athena/iniciativa.py` (experimental): `Sinal` (fonte, tipo, prioridade `info|util|urgente`, chave, motivo, criado_em, expira_em), `Consentimentos` (opt-in/revogação por fonte, com geração), `PoliticaDeIniciativa` (intervalos, teto/hora, horário quieto), `Contexto` (sessão ocupada, fala ativa, silêncio, não interromper — vindo da PRESENÇA e de escolhas explícitas do usuário, nunca de sensores) e `PortaoDeIniciativa` com `receber(sinal, agora)` → aceito/descartado(motivo), `proxima(agora, contexto)` → `Sugestao | None`, `resposta(sugestao, "aceitou"|"agora_nao"|"pare")`.
- Integração futura: o portão é mais um consumidor da presença (lê `Quadro.sessao/fase/fala`) e um produtor de mensagens `{"tipo": "sugestao", ...}` para o canal (HUD mostra; na v0 a voz NÃO fala sugestões — ver a escolha abaixo).
- **Ariadne (F07), só contrato:** tarefas e objetivos são fatos EXPLÍCITOS do tipo `tarefa` no armazém F03 (mesma captura com pedido explícito, mesmo esquecer/corrigir, mesma barreira de entrega). Nunca inferir compromisso (R48); estados `aberta|feita|cancelada` só por pedido do usuário; "próximo passo" sugerido entra pelo portão de iniciativa. Depende da homologação da F03.
- **Autoconhecimento operacional, só contrato:** "o que você consegue fazer agora?" responde de um relatório determinístico com três estados por capacidade: `configurada` (`capacidades_de(cfg)`), `verificada agora` (teste barato: Ollama responde, armazém abre, voz tem motor) e `indisponível` (com o código). Nunca afirmar capacidade não verificada; nada de "reflexão" do modelo sobre si mesmo.

## Comparação com a proposta independente do Codex (05/12/2026) e escolha
Parecer em `checkpoints/revisoes-codex/f05-proposta-reacoes/parecer-iniciativa.md` (fora do git).
| Tema | Claude | Codex | Escolha |
|---|---|---|---|
| Urgência | fura a frequência (não o silêncio) | a prioridade só ordena; nada fura silêncio, presença NEM frequência | **Codex** — não existe fonte urgente real, e "urgência" inferida é justamente o vetor de pressão por atenção |
| Voz muda | tratada como silêncio | voz muda não bloqueia cartão de texto; v0 não fala | **Codex** — mudo é sobre a voz, não sobre "não fale comigo"; a iniciativa v0 é só texto |
| Momento de contar a cota | na escolha | na APRESENTAÇÃO, com revalidação de geração, contexto, validade e cotas no mesmo passo (barreira no ponto de renderização) | **Codex** — `proxima()` escolhe sem consumir; `apresentar()` é a barreira |
| Consentimento | por fonte | por fonte E finalidade, com geração; reautorizar não ressuscita sinais | **Codex** |
| "Agora não" | dobra o intervalo da fonte | + bloqueia aquele item e remove duplicatas pendentes | **ambos** |
| Fila cheia | recusa o novo | fica a maior prioridade (empate: a mais antiga) | **Codex** |
| Contexto | da presença | + revisão monotônica, conexão destinatária, hora local fornecida (fuso) | **Codex** (sem hora conhecida, nada aparece se houver horário quieto) |
| Relógio | um só | monotônico para validade/cotas; parede só para o horário quieto | **Codex** |

Implementado como prova de conceito: `athena/iniciativa.py` + `tests/test_iniciativa.py` (42 testes; mutações de silêncio, geração na barreira, cota global e revisão monotônica todas detectadas). Fica FORA da v0 (consenso): fontes reais, persistência da fila, LLM, inferência de urgência, fala proativa, notificações externas, arquivos, tela, microfone.

## Fora do escopo
Qualquer fonte real (recursos do PC, arquivos, telas, microfone, contas), monitoramento contínuo, automação, execução por sugestão, ligar o portão ao servidor.
