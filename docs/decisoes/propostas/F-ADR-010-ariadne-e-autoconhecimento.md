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

## Fora do escopo
Notificações reais, lembretes por relógio do sistema, sincronização com agenda/contas, tarefas inferidas, LLM decidindo operação, voz falando tarefas.
