# Athena Fênix — STATUS público (04/12/2026, branch de INTEGRAÇÃO `fenix/integracao`, sem commit)

O STATUS completo, com informações de operação e segurança, fica no dossiê privado. Este é o resumo técnico.

| Item | Estado |
|---|---|
| Base | `dc4c8cd` (main, inalterada) · fundação homologada `73613e0` (`fenix/f01-fundacao`) |
| **Esta branch** | `fenix/integracao` (só local, criada em `f6ac85a`): F03 + F02-lab por merge de 3 vias; **nada commitado** (aguarda o Gegê). Passagem para o Codex: `docs/fenix/TRANSICAO_CODEX.md` |
| **F01.1 / F01.2** | Consolidadas (Bob 28/11: CONSOLIDAR, decisão 009). F01.2 r5 (corrida na troca para WAL) proposta, revisada pelo Codex, não auditada. |
| **F02 v04.2** (personalidade) | Laboratório, integrada aqui; não homologada. |
| **F02 piloto de pesquisa** | Bob (03/12): CORRIGIR, 0,302548 Bobcoin; condições resolvidas e achados menores corrigidos (decisão 010). **Teste real feito em 04/12**: 3 buscas, 6 efeitos, só DuckDuckGo e Ollama, sem bloqueador (§10 de `PESQUISA_WEB_F02.md`). Arquivo versionado continua `ativas = false`, `rede_real = false`. |
| **F03.1** captura explícita | Codex APROVAR (29/11). Correção 04/12: chave derivada fora da classificação (recusava ~0,4% dos fatos ao acaso). Desligada por padrão (`[memoria] captura`). |
| **F03.2** recuperação | Fronteira "entrega = despacho" (admissão `BEGIN IMMEDIATE` até o 1º evento do stream); Codex r3 APROVAR. **Não ligável pela config** até o Gegê ratificar a definição (F-ADR-006). |
| **F03.3** esquecer/corrigir | Codex r3 APROVAR. Com a captura. |
| **F03.4** Recall/Explain mínimo | "lista minhas anotações" / "explica a origem da anotação: X", pelo núcleo, sem o modelo; publicação sob a transação. Propostas independentes Claude × Codex; Codex r3 APROVAR. Com a captura. |
| Interação F02 × F03 | Turno com fato: sem busca, sem ferramenta, chamadas descartadas; derivada não vira origem de fonte; config não contorna gate. Codex: 1 achado corrigido, 1 rejeitado com teste da premissa. |
| **Suíte** (Windows, isolada, `scripts/isolamento/suite_isolada.ps1`) | **1383 aprovados, 0 falhas, 0 tentativas de rede externa** (04/12). Referências: fundação 838 · f02-lab 1158 · f03-memoria 1014. |
| Auditoria do Bob da F03 | Pacote preparado (`checkpoints/auditoria-f03-memoria/`), **não executado**; precisa do Gegê (custo estimado 0,2–0,5 Bobcoin). |
| Dados reais | **Nenhum.** Memória e pesquisa só com dados sintéticos. |

## Próximos passos
1. **Gegê:** ratificar (ou não) "entrega = despacho" (F03.2); autorizar commits/push de `fenix/f02-lab`, `fenix/f03-memoria` e `fenix/integracao`; homologar (ou não) a pesquisa fora do laboratório depois de abrir os links do teste real; autorizar a auditoria do Bob da F03 antes de qualquer dado real.
2. **Codex (coordenação):** seguir `docs/fenix/TRANSICAO_CODEX.md` §11.
