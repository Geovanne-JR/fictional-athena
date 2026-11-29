# Athena Fênix — STATUS público (28/11/2026)

O STATUS completo, com informações de operação e segurança, fica no dossiê privado. Este é o resumo técnico.

| Item | Estado |
|---|---|
| Base | `dc4c8cd` (main, inalterada) |
| Branch de desenvolvimento | `fenix/f01-fundacao` |
| **F01.1** (Privacy Core, Lexicon, Router, portão de rede, resultado tipado, retenção da resposta) | **Consolidada.** Revisão independente (r5) + auditoria externa do Bob (28/11): **CONSOLIDAR**, sem bloqueadores (decisão 009). |
| **F01.2** (persistência SQLite unificada, F-ADR-002 aprovada pelo Gegê) | **Consolidada até a r4.** Auditoria externa do Bob (28/11): **CONSOLIDAR**, I1–I8 verificados; fronteira residual do Windows em I4 aceita (decisão 009). **r4 = commit `d000a54`:** portabilidade Windows da chave HMAC (`O_BINARY` + `MoveFileExW` write-through; F-ADR-002 §r4); Codex: "aprovar com ressalvas", ressalvas atendidas. |
| Persistência | **Restrita a dados sintéticos**, isolada do núcleo; sem captura, sem recuperação pelo modelo. |
| F02 (experiência conversacional) | **Laboratório experimental** na branch `fenix/f02-lab` (worktree separado), isolado da fundação; não homologada. Decisão PX20 aprovada (autodescrição natural do estado simulado). **v04-lab (28/11, não commitada):** variantes B (`v04b`) e C (`v04`, candidata) sobre a v03b; corrige as 4 lacunas reproduzidas pela Central; suíte do lab 914/0; A×B×C com Gemma em `docs/fenix/PERSONALIDADE_V04.md`. Inclui o **diferencial H** (vocabulário do Lexicon/Outcome Verifier, fronteira F01.1), isolado e pendente de auditoria antes de qualquer promoção à fundação. **v04.2-lab (29/11, não commitada):** precedência tarefa > regras de estilo, continuidade pragmática, cuidado contextual, opinião, números e identidade (`personalidade = "v042"`, candidata `config/athena_lab_v042.toml`); suíte 992/0; C×D com Gemma em `docs/fenix/PERSONALIDADE_V042.md`; parciais: PX46, PX56, restrição literal de letra. |
| Auditoria do Bob | **Executada uma vez** (28/11 07:19, pacote r4): CONSOLIDAR F01.1 e F01.2, sem bloqueadores; **custo efetivo 0,192352 Bobcoin** (teto 2,5); 0 chamadas de ferramenta. Parecer integral: `docs/auditoria/PARECER_BOB_F01_R4_2026-11-28.md`; registro: `docs/decisoes/009-auditoria-bob-f01.md`. Duas tentativas anteriores sem envio e sem custo (chave de API; aceite da licença). |
| AGENTS.md | Grupo do Bob corrigido de `command` para `execute` (commit `dd313b5`). |
| Árvore validada (Linux) | `9e5a776260c28596a268c4471f86a38f123049be`: 828 aprovados, 0 falhas, 4 avisos |
| Validação Windows 11 (r4) | `d000a54` (código idêntico à árvore r4 verificada): **833 aprovados, 0 falhas, 4 avisos**, rede externa bloqueada (0 tentativas), TEMP dedicado, sem perfil/.env/data; rodada repetida antes do commit |

## Próximos passos
1. ~~PC principal: atualizar, recriar o `.venv` e rodar a suíte~~ — feito em 28/11 (Windows, 833/0).
2. ~~Auditoria do Bob~~: feita em 28/11, CONSOLIDAR, 0,19 Bobcoin (decisão 009).
3. Avaliar ao vivo com Ollama/Gemma (pendente desde a F01.1: obediência aos avisos de desfecho e latência da retenção).
4. Depois disso, iniciar a F02. A F03 (captura de memória) continua bloqueada até a persistência ser liberada para dados reais.
