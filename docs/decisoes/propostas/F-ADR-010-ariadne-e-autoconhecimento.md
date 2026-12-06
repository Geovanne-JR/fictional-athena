# F-ADR-010 — Fio de Ariadne (tarefas explícitas) e autoconhecimento operacional

**Estado:** proposta do Claude (05/12/2026), escrita ANTES da alternativa independente do Codex. Experimental, desligada por padrão, só dados sintéticos. Roadmap: Ariadne é a F07 (depois da F06); o Roadmap permite reordenar F05–F12 conforme o uso, e o Gegê pediu esta ordem. Depende da persistência da F03 (experimental até a auditoria consolidada).

## Problema
1. Gerenciar tarefas e objetivos que o usuário DECLARA (criar, consultar, atualizar, concluir, cancelar, por projeto, com prazo e prioridade dados por ele; pendências; retomar o que parou; explicar de onde veio cada informação) sem inventar compromissos (R48), sem segundo armazenamento e com a mesma proteção da memória.
2. A Athena precisa dizer o que consegue fazer AGORA sem prometer o que não fez, distinguindo: existe · habilitada · autorizada · temporariamente indisponível · solicitada · iniciada · confirmada/indeterminada.

## Invariantes (antes do código)
**Ariadne**
- A1 Só pedido explícito cria ou altera tarefa (decisão determinística da mensagem inteira, como na captura F03); nada é inferido da conversa nem do modelo. Pedido ambíguo (duas tarefas casam, prazo ilegível) não altera nada e pergunta.
- A2 Mesmo armazém canônico (`memoria.db`), mesma trava (`BEGIN IMMEDIATE`), mesma classificação de proteção (`Armazem._classificar`) e a mesma lista de temas sensíveis da captura: dado protegido ou tema sensível no título/projeto → recusado, nada gravado.
- A3 Prazo e prioridade só os DITOS pelo usuário; o prazo relativo ("sexta", "amanhã") é resolvido para uma data e mostrado de volta; ilegível → recusa. Nenhuma prioridade/prazo padrão inventado.
- A4 Confirmação ("Criei", "Concluí") só com `Resultado` CONFIRMADO do armazém (evidência `tarefa`); o modelo dizendo "criei a tarefa" sem evidência é retido pelo verificador.
- A5 Proveniência: cada criação/alteração grava uma linha de histórico com a operação, o campo e a origem estruturada (tabela `origens` existente: turno, tipo, canal, HMAC do texto sanitizado). "De onde veio?" responde só disso.
- A6 Apagar ("esquece a tarefa X") remove a tarefa e o histórico numa transação e cria a obrigação de limpeza física (mesmo mecanismo da F03). Cancelar não apaga: é estado.
- A7 Valores de tarefas são dados pessoais: saem só por texto (canal `memoria`), nunca pela voz; não entram no histórico do modelo nem no diário (marcador fixo, como a consulta F03.4).
- A8 Retomar = mostrar o que ESTÁ registrado (em andamento primeiro, depois a última atualizada do projeto); não supõe o que ele fazia.

**Autoconhecimento**
- C1 Um inventário determinístico por capacidade com quatro eixos INDEPENDENTES, derivados das fontes que já existem: existe (catálogo + `REGISTRO` de ferramentas), habilitada (`Config`/`capacidades_de`), autorizada (política do turno/`PoliticaTurno` e consentimentos), saúde (`Saude`: disponível/indisponível/desconhecida). Nenhum estado novo é guardado: tudo é recalculado.
- C2 Operação: solicitada → iniciada → desfecho do `Resultado` (CONFIRMADO, RECUSADO, INDISPONIVEL, FALHOU, NAO_TENTADO; PENDENTE com motivo `indeterminado` = "não sei se aconteceu"). Os dois primeiros estados só existem antes de haver `Resultado`; depois, vale o `Resultado` (sem duplicar).
- C3 "Saúde desconhecida" nunca vira "disponível": a resposta diz "não verifiquei". Nada de reflexão do modelo sobre si.

## Desenho proposto (Claude)
- `athena/ariadne.py`: `decidir_tarefa(texto, ctx) -> DecisaoTarefa` (operação, alvo por número `[3]` ou título único, projeto, prazo resolvido, prioridade; motivos de recusa estáveis) e `Tarefas(armazem)` com `criar/listar/pendencias/atualizar/concluir/cancelar/iniciar/retomar/explicar/apagar`, todos devolvendo `Resultado`. Tabelas novas NO MESMO banco, criadas por `CREATE TABLE IF NOT EXISTS` (aditivo, sem mudar a versão do esquema): `tarefas(id, titulo, projeto, prazo, prioridade, estado, criado, atualizado)` e `tarefas_historico(id, tarefa_id ON DELETE CASCADE, operacao, campo, origem_id, criado)`. Estados: `aberta | em_andamento | concluida | cancelada`.
- Núcleo: com `[ariadne] ativa = true` (padrão false), o pedido de tarefa é decidido e respondido ANTES da captura/consulta F03 e sem o modelo; eventos `desfecho {nome: "tarefas", operacao}` + `texto` canal `memoria`; histórico/diário com marcador fixo.
- `athena/autoconhecimento.py`: `inventario(athena, ctx) -> tuple[EstadoCapacidade]` e `RegistroDeOperacoes` (solicitada/iniciada → `Resultado`); pergunta "o que você consegue fazer?" respondida deterministicamente com `[autoconhecimento] ativo = true` (padrão false).
- Iniciativa: `sinais_de_tarefas(resumo)` transforma CONTAGENS de pendências/prazos em `Sinal` (só inteiros: o cartão nunca mostra título); a fonte `ariadne` exige consentimento como qualquer outra.

## Comparação com a proposta independente do Codex (05/12/2026) e escolha
Parecer: `checkpoints/revisoes-codex/f07-ariadne/parecer-proposta.md` (fora do git).
| Tema | Claude | Codex | Escolha |
|---|---|---|---|
| Esquema | tabelas novas sem mudar a versão | **v4 com migração transacional**; versão desconhecida falha na abertura | Codex (`VERSOES_MIGRAVEIS = ("3",)`, migração na mesma transação da abertura) |
| Proveniência | histórico de todas as mudanças | **origem por campo vigente** (`tarefa_campos`) | Codex — minimização: nenhum histórico de valores pessoais |
| Referência | número ou título único | `#id` ou título exato único; listagens mostram ids | Codex |
| Transições | — | só tarefa aberta muda; concorrentes → uma transição | Codex (`UPDATE ... WHERE estado IN (aberta, em_andamento)` sob a trava) |
| Fases da operação | registro próprio | **eventos do turno**, `Resultado` autoritativo, sem segunda máquina de estados | Codex (`Evento("operacao")` + `fases_de_operacao`) |
| Confirmação perdida | — | indeterminado; consultar o banco antes de repetir | Codex (`_conferir_criacao` pelo turno da origem) |
| Apagar | sem tombstone | com tombstone | ~~**Claude**~~ **REVISTO em 06/12/2026 (decisão do Gegê, Argos II / F-ADR-018 B): COM tombstone**, em domínio próprio (`tarefa-v1`, identidade HMAC(número, criação), sem título) — não bloqueia fato nem tarefa nova de mesmo título, e uma restauração não devolve a tarefa apagada. Motivo original: `exclusoes` é da memória F03 e bloquearia um FATO de mesmo texto; tarefas não voltam ao modelo (marcador fixo). Teste: o fato igual continua e a recriação explícita é permitida |
| Gramática | frases naturais | comando estruturado com aspas | **ambos**: frases naturais + aspas para títulos com palavras-chave; comando enterrado ou condicional é RECONHECIDO e recusado com motivo |

Achados desta etapa, fora das propostas: (1) o verificador não retinha "criei/cancelei a tarefa" dito pelo modelo — nova categoria `tarefa` no léxico (`EXIGE["tarefa"] = {"tarefa"}`); (2) as frases fixas da voz diziam "deixei na tela" sem confirmação de exibição — trocadas por "vai só por escrito" (regra, não fato de entrega).

## Revisão diferencial independente (Codex, 05/12/2026)
Parecer: `checkpoints/revisoes-codex/f07-ariadne/parecer-revisao.md` (fora do git). Cada achado aceito tem teste escrito ANTES da correção, em `tests/test_f07_revisao.py` (18 de 19 falhavam antes).
- **Aceitos e corrigidos:**
  - **Bloqueador B1:** "cria tarefa X **e cancele** a tarefa #3" virava um título só. Agora o texto livre fora das aspas não pode trazer outro comando (`pedido_misto`). Verbo no passado ("terminei a tarefa #3") é **relato**: é reconhecido, nada muda e a resposta orienta.
  - **Bloqueador B2:** "Você poderia criar a tarefa X no projeto Y até sexta?" escapava para o modelo, levando os dados ao histórico. Agora é reconhecido e RETIDO (`pergunta`, com reformulação); só o marcador fica no histórico.
  - Identidade resolvida no conjunto INTEIRO; o estado é conferido depois (nome repetido exige `#id`).
  - "Iniciar" só a partir de `aberta`.
  - **Recibo por operação** (`recibos`: id aleatório, id da tarefa e hora, sem valor pessoal, 24 h) para conferir uma confirmação perdida sem confundir com outra operação do mesmo turno.
  - COMMIT e ROLLBACK falhando → o armazém fecha.
  - Banco sem impressão com versão desconhecida → recusa com motivo.
  - Autoconhecimento sem política: a autorização não depende mais da habilitação.
  - Iniciativa: "já vista" só com `confirmar_exibicao` do cliente.
  - Lacuna que a mutação revelou: a alegação de tarefa exige evidência DE TAREFA (gravação da memória não serve).
- **Rejeitados com motivo:**
  - (a) Apagar tarefa concluída é permitido: esquecer é direito de privacidade, inclusive do que já foi feito.
  - (b) "Recusa depois de abrir o armazém migra o banco": abrir (e migrar) é infraestrutura aditiva e atômica, igual à captura F03; não altera nenhum dado do usuário. A recusa é sobre a tarefa.
- **Fica para a integração ao serviço:** a ligação do produtor de sinais de tarefas ao fluxo real de iniciativa (hoje só testada de ponta a ponta com dados sintéticos).

## Fora do escopo
Notificações reais, lembretes por relógio do sistema, sincronização com agenda/contas, tarefas inferidas, LLM decidindo operação, voz falando tarefas.
