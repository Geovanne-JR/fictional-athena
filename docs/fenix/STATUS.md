# Athena Fênix — STATUS público (28/11/2026)

O STATUS completo, com informações de operação e segurança, fica no dossiê privado. Este é o resumo técnico.

| Item | Estado |
|---|---|
| Base | `dc4c8cd` (main, inalterada) |
| Branch de desenvolvimento | `fenix/f01-fundacao` |
| **F01.1** (Privacy Core, Lexicon, Router, portão de rede, resultado tipado, retenção da resposta) | **Tecnicamente liberada** pela revisão independente (r5). Auditoria externa do Bob **pendente**. |
| **F01.2** (persistência SQLite unificada, F-ADR-002 aprovada pelo Gegê) | **Implementada até a r3**, aguardando **auditoria independente final** (I5 e I6/I8 foram os últimos pontos). **r4 (28/11, commit separado):** portabilidade Windows da chave HMAC (`O_BINARY` + `MoveFileExW` write-through; F-ADR-002 §r4); Codex: "aprovar com ressalvas", ressalvas atendidas. |
| Persistência | **Restrita a dados sintéticos**, isolada do núcleo; sem captura, sem recuperação pelo modelo. |
| F02 (experiência conversacional) | **Laboratório experimental** na branch `fenix/f02-lab` (worktree separado), isolado da fundação; não homologada. |
| Auditoria do Bob | **Pendente de execução e de autorização financeira.** Pacote original: `docs/auditoria/`; diferencial r4 preparado fora do repositório. |
| Árvore validada (Linux) | `9e5a776260c28596a268c4471f86a38f123049be`: 828 aprovados, 0 falhas, 4 avisos |
| Validação Windows 11 (r4) | `d0da6a7` + r4: **833 aprovados, 0 falhas, 4 avisos**, rede externa bloqueada (0 tentativas), TEMP dedicado, sem perfil/.env/data |

## Próximos passos
1. ~~PC principal: atualizar, recriar o `.venv` e rodar a suíte~~ — feito em 28/11 (Windows, 833/0).
2. Executar a auditoria do Bob (roteiro em `docs/auditoria/LEIA_PRIMEIRO.md`, mais o diferencial r4), registrar o parecer e o custo, e corrigir só o que for comprovado.
3. Avaliar ao vivo com Ollama/Gemma (pendente desde a F01.1: obediência aos avisos de desfecho e latência da retenção).
4. Depois disso, iniciar a F02. A F03 (captura de memória) continua bloqueada até a persistência ser liberada para dados reais.
