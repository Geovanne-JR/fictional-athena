# 011 — Auditoria consolidada do Bob (pacote P1, árvore `f6d7270`)

Pacote: `checkpoints/auditoria-consolidada/` (entrada 307.261 bytes, SHA-256 `4AD391F9…11445999`). Teto por chamada: 1,0 Bobcoin.

## Tentativas
| # | Quando | Resultado | Custo |
|---|---|---|---|
| 1 | 06/12/2026, 06:39:42 → 06:41:14 (executada pelo Gegê) | **falha do serviço do Bob**: `Error: Server Error. Bob's backend service is experiencing issues. Please try again.` Parecer vazio (`parecer-consolidado-20261206-0639.json`, 0 bytes) | **0** — registro local do Bob (`~/.bob/db/bob.db`, tarefa `206e7fd8`): status `error`, `{"cost":0,"contextTokens":0}`, nenhuma mensagem de resposta. Comparação: F01 custou 0,192 e F02 0,303 no mesmo registro |
| 2 | 06/12/2026, 06:47:41 → 06:49:11 (Gegê) | mesma falha do serviço; parecer vazio | **0** (tarefa `71678d94`: `error`, 0 tokens) |

## Diagnóstico e divisão
As duas falhas foram idênticas e anteriores a qualquer resposta. O pacote inteiro soma 333 mil caracteres com o prompt
de sistema do Bob; pela proporção das auditorias concluídas (F01: 269 mil caracteres → 96 mil tokens; F02: 199 mil →
82 mil), daria ~119–137 mil tokens. **Hipótese (não confirmada pela IBM): limite de contexto do serviço.**
Divisão sem alterar o original (`scripts/auditoria/dividir_p1.py`, trechos copiados byte a byte):

| Parte | Conteúdo | Bytes | SHA-256 | Teto |
|---|---|---|---|---|
| A | PROMPT + seção 1 (memória F03) | 229.235 | `63BFE121…C1B362B5` | 0,6 |
| B | PROMPT + seção 2 (pesquisa) + seção 3 (servidor/HUD) | 85.594 | `876A2100…4E929F0F` | 0,4 |

Pasta: `checkpoints/auditoria-consolidada-partes/`. Teto somado = 1,0 (o mesmo do pacote inteiro).

| # | Quando | Resultado | Custo |
|---|---|---|---|
| 3 (parte A) | 06/12/2026, 06:52:31 → 06:53:49 (Gegê) | **mesma falha do serviço**; parecer vazio | **0** (tarefa `e0468bf8`: `error`, 0 tokens) |
| 4 (parte B) | 06/12/2026, 06:57:11 → 06:58:37 (Gegê) | **mesma falha do serviço**; parecer vazio | **0** (tarefa `062a1dd8`: `error`, 0 tokens) |

A parte A (243 mil caracteres com o prompt de sistema) é MENOR que a F01 concluída (269 mil): a hipótese de limite de
contexto ficou **enfraquecida**; a causa mais provável passa a ser indisponibilidade do serviço do Bob nesta data.

**Conclusão (06/12, 4 tentativas):** a parte B tem só 86 mil caracteres (menos da metade da F02 concluída) e falhou
igual: **não é tamanho**. O código da CLI (`bob.js` 2.1.0) mapeia 4xx — inclusive 401/403 de chave inválida — para
"Request Failed" e **≥ 500** para "Server Error. Bob's backend service is experiencing issues": as quatro foram erro
5xx do servidor da IBM. Custo total do dia: **0**. Próximo passo: tentar mais tarde (parte A e depois B, ou o pacote
inteiro); a divisão continua válida e não altera o conteúdo auditado.

## Parecer
Pendente (nenhuma tentativa concluída).
