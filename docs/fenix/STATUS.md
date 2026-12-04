# Athena Fênix — STATUS público (04/12/2026, branch de INTEGRAÇÃO `fenix/integracao`, sem commit)

O STATUS completo, com informações de operação e segurança, fica no dossiê privado. Este é o resumo técnico.

| Item | Estado |
|---|---|
| Base | `dc4c8cd` (main, inalterada) · fundação homologada `73613e0` (`fenix/f01-fundacao`) |
| **Branches (enviadas em 04/12)** | `fenix/f02-lab` `4af16d5` · `fenix/f03-memoria` `942fe8d` · `fenix/integracao` `64ac0a2` (merge `3556056` = F02 + F03) · **`fenix/f04-hud`** (esta; F04.0 sobre a integração). Passagem para o Codex: `docs/fenix/TRANSICAO_CODEX.md` |
| **F01.1 / F01.2** | **Homologadas** (Bob 28/11: CONSOLIDAR). F01.2 r5 revisada pelo Codex, entra na auditoria da F03. |
| **F02 v04.2** (personalidade) | Experimental (laboratório). |
| **F02 pesquisa** | Bob 03/12: CORRIGIR (0,302548 Bobcoin) → condições resolvidas, menores corrigidos; teste real 04/12 dentro do roteiro; encerramento: domínio de exemplo não é fonte, data futura de evento vai ao roteador. **Experimental; homologação pendente da conferência dos links pelo Gegê** (`HOMOLOGACAO_PESQUISA_F02.md`). Versionada desligada. |
| **F03.1–F03.4** memória explícita | Código completo; Codex APROVAR em cada incremento. **F03.2 "entrega = despacho" ratificada pelo Gegê (04/12)**: a config lê `[memoria] recuperacao` (só `true`). **Experimental até a auditoria do Bob** (`checkpoints/auditoria-f03-final/`, árvore `3556056`, não executada) — só dados sintéticos; configs versionadas com a memória desligada. |
| **F04.0** HUD (protótipo) | Projeção de presença em Python (`athena/presenca.py`) + HUD estático (`athena/web/hud.*`) tocando 12 roteiros SINTÉTICOS; contrato aditivo do núcleo (`fontes` estruturadas, `operacao` de memória). Propostas Claude × Codex (F-ADR-007); Codex r1/r2 REJEITAR → r3 APROVAR. **Experimental, não ligado ao servidor.** |
| **Suíte** (`scripts/isolamento/suite_isolada.ps1`) | **1468 aprovados, 0 falhas, 0 tentativas de rede externa** (04/12, `fenix/f04-hud`). Integração `3556056`: 1423. |
| Dados reais | **Nenhum.** |

## Próximos passos
1. **Gegê:** conferir os links da pesquisa (`docs/fenix/HOMOLOGACAO_PESQUISA_F02.md`); autorizar e rodar a auditoria do Bob da F03 (`checkpoints/auditoria-f03-final/executar-auditoria-bob-f03.ps1`, estimativa 0,2–0,5 Bobcoin); abrir o HUD (`athena/web/hud.html`) e dizer se a direção visual serve.
2. **Codex (coordenação):** `docs/fenix/TRANSICAO_CODEX.md` §11.
