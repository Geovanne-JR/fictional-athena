# Athena Fênix — STATUS público (27/11/2026)

O STATUS completo, com informações de operação e segurança, fica no dossiê privado. Este é o resumo técnico.

| Item | Estado |
|---|---|
| Base | `dc4c8cd` (main, inalterada) |
| Branch de desenvolvimento | `fenix/f01-fundacao` |
| **F01.1** (Privacy Core, Lexicon, Router, portão de rede, resultado tipado, retenção da resposta) | **Tecnicamente liberada** pela revisão independente (r5). Auditoria externa do Bob **pendente**. |
| **F01.2** (persistência SQLite unificada, F-ADR-002 aprovada pelo Gegê) | **Implementada até a r3**, aguardando **auditoria independente final** (I5 e I6/I8 foram os últimos pontos). |
| Persistência | **Restrita a dados sintéticos**, isolada do núcleo; sem captura, sem recuperação pelo modelo. |
| F02 (experiência conversacional) | **Não iniciada.** |
| Auditoria do Bob | **Pendente de execução e de autorização financeira.** Pacote: `docs/auditoria/`. |
| Árvore validada | `9e5a776260c28596a268c4471f86a38f123049be`: 828 aprovados, 0 falhas, 4 avisos |

## Próximos passos
1. No PC principal: clonar ou atualizar, recriar o `.venv`, rodar a suíte (com Bubblewrap/WSL ou equivalente, sem rede) e conferir 828 aprovados.
2. Executar a auditoria do Bob (roteiro em `docs/auditoria/LEIA_PRIMEIRO.md`), registrar o parecer e o custo, e corrigir só o que for comprovado.
3. Avaliar ao vivo com Ollama/Gemma (pendente desde a F01.1: obediência aos avisos de desfecho e latência da retenção).
4. Depois disso, iniciar a F02. A F03 (captura de memória) continua bloqueada até a persistência ser liberada para dados reais.
