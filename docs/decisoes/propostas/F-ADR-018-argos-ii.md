# F-ADR-018 — Operação Argos II: sessões web, exclusão de tarefas, troca da restauração e integridade de links

Estado: proposta do Claude escrita ANTES da contraproposta do Codex; decisão e comparação no fim.
Decisões do Gegê (06/12/2026): ARG-28 → sessões individuais revogáveis em RAM; ARG-25 → exclusão persistente na Ariadne.

## A — Sessões web (ARG-28)
- `Sessoes` (em `servidor.py`, sem módulo novo): id = `secrets.token_urlsafe(32)` (256 bits), guardado só em RAM com
  `expira` (absoluta, mesma duração do cookie atual) → reinício invalida tudo. O cookie passa a carregar o ID opaco
  (deixa de ser HMAC do token).
- `/api/entrar` cria a sessão; `/api/sair` revoga A sessão do cookie; `/api/sair_de_todos` (logado) revoga todas.
- Cada WebSocket fica associado a UMA sessão (a do cookie; Bearer cria uma sessão efêmera só da conexão). A sessão
  conhece as conexões; revogar fecha-as (o laço do WS é acordado pelo mesmo mecanismo de aviso já existente e
  confere a sessão antes de admitir QUALQUER mensagem).
- Turno já em execução: o servidor não desfaz efeitos (não há revogação retroativa); a entrega à conexão revogada
  para porque ela é fechada.
- Reutilização: IDs aleatórios nunca reemitidos; desconhecido/expirado/revogado = não autenticado (403/1008).
- Bearer continua por requisição (revogação = trocar o token); acesso local e origem conferidos como antes.

## B — Exclusão persistente de tarefas (ARG-25)
- Reaproveita `exclusoes` (mesma tabela, domínio próprio `normalizacao='tarefa-v1'`): digest =
  HMAC(chave, "tarefa-v1:" + id + ":" + repr(criado)). O par (número, instante de criação) é inequívoco mesmo com
  números reapresentados em backups antigos; **nenhum título** é guardado; prefixo separa do digest dos fatos.
- `apagar` grava o tombstone na mesma transação da remoção. Concluída/cancelada não geram tombstone (continuam
  fichas). Tarefa NOVA de mesmo título tem outra identidade: nunca é bloqueada.
- Restauração: `_aplicar` também remove tarefas cuja identidade (calculada com a chave do backup, já conferida pela
  impressão) está entre os tombstones das fontes. Sem mudança de esquema (continua v4).
- Limite declarado: se TODAS as evidências posteriores de exclusão se perderam, a tarefa volta.

## C — Troca da restauração (ARG-24, + ARG-27)
- Conferir hash da chave e do banco **na cópia preparada** (não só na origem) e a impressão antes de qualquer troca.
- Marcador durável `.<destino>.troca.json` (escrita atômica + fsync) gravado ANTES de mover a geração atual, com os
  nomes do preparo e da geração guardada e a fase. Removido só DEPOIS de publicar banco e chave.
- `Armazem` (e o admin) **recusam abrir** enquanto o marcador existir (nada de banco vazio criado no lugar).
- `restaurar --retomar` (e qualquer nova restauração) primeiro resolve o marcador: completa a publicação se o preparo
  está íntegro, senão devolve a geração guardada; idempotente; estado incoerente → recusa explícita.
- A geração guardada entra como fonte de tombstones automaticamente (mesma chave).

## D — Integridade das fontes (ARG-22)
- Link EXPLÍCITO com caminho: só passa se a URL canônica for IGUAL a uma recebida nos resultados ou escrita pelo
  usuário na conversa. Equivalências aceitas: caixa do esquema/host, porta padrão, fragmento, barra final.
- Domínio em linguagem comum / atribuição ("segundo o g1"): regra de domínio atual (é atribuição, não prova de link).
- Referência numérica `[n]`: como hoje (precisa existir entre os resultados).
- Exemplo técnico: domínios reservados (RFC 2606/6761) continuam fora.
- Verificar que a referência EXISTE nos resultados ≠ verificar que a fonte sustenta a afirmação (fora de escopo).

## E — Pendências não integradas
Voz: interrupção condicional à geração observada (ARG-29) e encerramento com estado único (ARG-30). Iniciativa:
parâmetros congelados e cartão montado antes de consumir cota; "pare" valida e revoga na mesma seção crítica
(ARG-31). Code: contrato com turno encerrado (ARG-33). Raiz do Code entre checagens (ARG-32): sem `openat` no
Windows (Python não oferece `dir_fd` lá) → limitação declarada até a integração.

## Comparação com o Codex (contraproposta independente) e decisão
| Frente | Convergência | Divergência | Decisão |
|---|---|---|---|
| A sessões | mesmo desenho | Codex: contador + aleatório no ID; admissão sob trava antes da thread; fechamento no laço dono | ID aleatório de 256 bits (sem contador); demais pontos do Codex ADOTADOS |
| B tarefas | tombstone em `exclusoes`, domínio próprio, sem título | Codex: UUID novo por tarefa + migração (admite ambiguidade em backup legado) | **(número, criação)** do Claude: já existe em toda tarefa v4, sem migração nem ambiguidade |
| C troca | marcador, recusa ao abrir, retomada, conferir a cópia | Codex: bloquear SEMPRE se a geração atual for ilegível | bloqueia, com saída explícita `--aceitar-atual-ilegivel` (banco corrompido é quando se restaura) |
| D links | endereço completo; domínio só para menção/atribuição | Codex: fragmento conta; Markdown/sem esquema | fragmento equivalente (não vai ao servidor); Markdown e sem esquema ADOTADOS |
Revisão das correções (5 achados, 1 bloqueador, todos corrigidos): `docs/argos/ARGOS_II.md` §6.
