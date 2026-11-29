# Athena Fênix — STATUS público (29/11/2026, branch `fenix/f03-memoria`)

O STATUS completo, com informações de operação e segurança, fica no dossiê privado. Este é o resumo técnico.

| Item | Estado |
|---|---|
| Base | `dc4c8cd` (main, inalterada) |
| Branch de desenvolvimento | `fenix/f01-fundacao` |
| **F01.1** (Privacy Core, Lexicon, Router, portão de rede, resultado tipado, retenção da resposta) | **Consolidada.** Revisão independente (r5) + auditoria externa do Bob (28/11): **CONSOLIDAR**, sem bloqueadores (decisão 009). |
| **F01.2** (persistência SQLite unificada, F-ADR-002 aprovada pelo Gegê) | **Consolidada até a r4.** Auditoria externa do Bob (28/11): **CONSOLIDAR**, I1–I8 verificados; fronteira residual do Windows em I4 aceita (decisão 009). **r4 = commit `d000a54`:** portabilidade Windows da chave HMAC (`O_BINARY` + `MoveFileExW` write-through; F-ADR-002 §r4); Codex: "aprovar com ressalvas", ressalvas atendidas. |
| **F01.2 r5** (29/11, proposta, não auditada) | Corrida na troca para WAL na primeira inicialização: causa medida (10/200 falhas, todas `SQLITE_BUSY` em 1–9 ms, antes do `busy_timeout`); `_ativar_wal` repete só `SQLITE_BUSY` dentro do orçamento, fecha a conexão em falha e exige WAL. Estresse 0/150 (antes 7/150). Codex: "aprovar com ressalvas", ressalvas atendidas. Commits `8eeb157`, `01087f6`. |
| Persistência | **Restrita a dados sintéticos.** Ligada ao núcleo só na branch `fenix/f03-memoria`, atrás de `[memoria] captura` e `[memoria] recuperacao`, ambas **desligadas por padrão**. |
| **F03.1** captura explícita (29/11, experimental) | "Anota que estou estudando estruturas de dados." grava um fato comum pelo armazém (F-ADR-006, proposta). Gramática da mensagem inteira, lista positiva de molduras, sem tema sensível, sem dado protegido; turno respondido pelo núcleo a partir do `Resultado`; histórico/diário sem o fato. Codex: quatro revisões (três REJEITAR, corrigidos pela causa; a quarta **APROVAR**) e uma divergência rejeitada com registro, com a qual o revisor concordou. **Implementado, testado e revisado; não auditado; não habilitado** (desligado por padrão). |
| **F03.2** recuperação mínima (29/11, teste isolado) | Seleção e entrega na mesma seção crítica do armazém, recusa explícita, abstenção. **Revisão final do Codex: REJEITAR** (R27/I5: janela entre a entrega e o envio ao modelo). Mantida como teste isolado: a config não liga a recuperação. Pendências em F-ADR-006. |
| Suíte (branch `fenix/f03-memoria`, Windows, isolada) | ver o commit mais recente da branch (contagem registrada na mensagem) |
| F02 (experiência conversacional) | **Laboratório experimental** na branch `fenix/f02-lab` (worktree separado), isolado da fundação; não homologada. Piloto de pesquisa com transporte restrito versionado com rede desligada; auditoria do Bob pendente (chave indisponível na sessão autônoma). P47 em `fenix/f02-lab-p47`. |
| Auditoria do Bob | **Executada uma vez** (28/11 07:19, pacote r4): CONSOLIDAR F01.1 e F01.2, sem bloqueadores; **custo efetivo 0,192352 Bobcoin** (teto 2,5); 0 chamadas de ferramenta. Parecer integral: `docs/auditoria/PARECER_BOB_F01_R4_2026-11-28.md`; registro: `docs/decisoes/009-auditoria-bob-f01.md`. Duas tentativas anteriores sem envio e sem custo (chave de API; aceite da licença). |
| AGENTS.md | Grupo do Bob corrigido de `command` para `execute` (commit `dd313b5`). |
| Árvore validada (Linux) | `9e5a776260c28596a268c4471f86a38f123049be`: 828 aprovados, 0 falhas, 4 avisos |
| Validação Windows 11 (r4) | `d000a54` (código idêntico à árvore r4 verificada): **833 aprovados, 0 falhas, 4 avisos**, rede externa bloqueada (0 tentativas), TEMP dedicado, sem perfil/.env/data; rodada repetida antes do commit |

## Próximos passos
1. ~~PC principal: atualizar, recriar o `.venv` e rodar a suíte~~ — feito em 28/11 (Windows, 833/0).
2. ~~Auditoria do Bob~~: feita em 28/11, CONSOLIDAR, 0,19 Bobcoin (decisão 009).
3. Avaliar ao vivo com Ollama/Gemma (pendente desde a F01.1: obediência aos avisos de desfecho e latência da retenção).
4. Depois disso, iniciar a F02. A F03 (captura de memória) continua bloqueada até a persistência ser liberada para dados reais.
5. F03: auditoria (AGENTS.md) do diferencial F01.2 r5 + F03.1 + F03.2 antes de qualquer dado real; esquecimento e correção pela conversa (F03.3) com R27/R30 completos.
