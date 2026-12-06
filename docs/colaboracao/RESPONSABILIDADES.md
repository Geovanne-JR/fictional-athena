# Responsabilidades — Tríade + Athena Expressive Voice (06/12/2026)

## Configuração do Codex (confirmada na CLI instalada, sem inventar nomes)
- `codex-cli 0.172.0`; modelo **`gpt-6.2-astra`** presente no cache de modelos da conta, com esforço `high`
  (`-m gpt-6.2-astra -c model_reasoning_effort="high"`; o log da sessão confirma os dois). Nenhuma API paga usada.
- **Limitação real:** no Windows, `--sandbox workspace-write` abre como `read-only` (o sandbox do Windows aparece
  como `removed`/`under development` em `codex features list`) e até a leitura de arquivo é bloqueada por política.
  A única saída seria `danger-full-access`, que DESLIGA o sandbox — **não usada** (pedido do dono).
- Busca na web funciona: `codex --search exec ...` (o `--search` é opção do comando principal, não do `exec`).
- **Procedimento de colaboração:** o Codex recebe o material embutido, entrega arquivos COMPLETOS entre marcadores
  `=== ARQUIVO: … === / === FIM ===`; o Claude aplica com `scripts/colaboracao/aplicar_entrega.py` (recusa caminho fora
  da worktree ou protegido), roda testes e medições e devolve os números. Autoria registrada no commit.

## Quem fez o quê
| Entrega | Pesquisou / projetou | Implementou | Revisou | Verificou (testes, medição) |
|---|---|---|---|---|
| Atlas (análise estática, sem ciclos, propostas) | Claude | Claude | Codex (contraproposta independente + revisão cruzada) | Claude (teste + mutação) |
| Cronos parte 1 (turno sem modelo, Gemma) | Claude | Claude | Codex | Claude |
| Cronos convivência (orçamento + `convivencia.py`) | **Codex** | **Codex** | Claude | Claude rodou com o Gemma real |
| Hefesto parte 1 (trava, verificador, licenças, instalação offline) | Claude | Claude | **Codex** (achou falso negativo no verificador) | Claude (corrigido; teste falha sem a correção) |
| Hefesto motores substituíveis (`motores.py` + 24 testes) | **Codex** | **Codex** | Claude | Claude (23 passam, 1 pulado: link simbólico indisponível no Windows) |
| Aplicador de entregas | Claude | Claude | — | Claude (9 testes) |
| AVE-A pesquisa dos sintetizadores (web) | **Codex** | — (documento) | Claude (fontes conferidas por amostragem) | — |
| AVE-D protocolo + medidor reescrito | **Codex** | **Codex** | Claude | Claude (93 testes de voz/medidor) |
| AVE-B Diretor de Expressividade (A determinística) | Claude e Codex, **independentes** | **Codex** (PoC isolada) | Claude (mutação 6/6) | Claude (31 testes) |
| AVE-C engenharia vocal (plano) | **Codex** | — | Claude | — |
| Bob | — | — | — | **não executado** (4 tentativas do P1 falharam por erro 5xx da IBM, custo 0) |

## Divergências registradas
Ver `docs/triade/TRIADE.md` (Atlas) e, na branch `fenix/ave`, `docs/voz/DIRETOR_COMPARACAO.md` (colchetes na fala,
vocabulário de estilo, onde mora o diretor).
