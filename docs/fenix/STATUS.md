# Athena Fênix — STATUS público (04/12/2026, branch `fenix/f04-hud`; tudo commitado e enviado nas branches `fenix/*`)

O STATUS completo, com informações de operação e segurança, fica no dossiê privado. Este é o resumo técnico.

| Item | Estado |
|---|---|
| Base | `dc4c8cd` (main, inalterada) · fundação homologada `73613e0` (`fenix/f01-fundacao`) |
| **Branches (enviadas em 04/12)** | `fenix/f02-lab` `4af16d5` · `fenix/f03-memoria` `942fe8d` · `fenix/integracao` `64ac0a2` (merge `3556056`) · **`fenix/f04-hud`** `f6d7270` (+ documentação final). Passagem: `docs/fenix/TRANSICAO_CODEX.md` |
| **F01.1 / F01.2** | **Homologadas** (Bob 28/11: CONSOLIDAR). F01.2 r5 revisada pelo Codex, entra na auditoria da F03. |
| **F02 v04.2** (personalidade) | Experimental (laboratório). |
| **F02 pesquisa** | Bob 03/12: CORRIGIR (0,302548 Bobcoin) → condições resolvidas, menores corrigidos; teste real 04/12 dentro do roteiro; encerramento: domínio de exemplo não é fonte, data futura de evento vai ao roteador. **Experimental; homologação pendente da conferência dos links pelo Gegê** (`HOMOLOGACAO_PESQUISA_F02.md`). Versionada desligada. |
| **F03.1–F03.4** memória explícita | Código completo; Codex APROVAR em cada incremento. **F03.2 "entrega = despacho" ratificada pelo Gegê (04/12)**: a config lê `[memoria] recuperacao` (só `true`). **Experimental até a auditoria do Bob** (`checkpoints/auditoria-consolidada/`, árvore `f6d7270`, não executada) — só dados sintéticos; configs versionadas com a memória desligada. |
| **F04.0/F04.1** HUD | Projeção de presença (`athena/presenca.py`) + HUD (`athena/web/hud.*`): modo demonstração (12 roteiros sintéticos) e **ao vivo** pelo WebSocket autenticado (`/hud`; sessão/turno inequívocos; presença por assinatura). F-ADR-007; Codex: F04.0 r3 APROVAR, F04.1 r3 APROVAR COM RESSALVAS (corrigida). **Experimental: toca o servidor, auditoria do Bob pendente.** Visual provisório (roxo/lilás/dourado). |
| **F05** voz | Investigação de mesa (`docs/fenix/INVESTIGACAO_VOZ_F05.md`): lista curta Kokoro-82M (CPU, Apache-2.0) × Qwen3-TTS 1,7 B (GPU, Apache-2.0, conflito de VRAM com o Gemma). Nada baixado. |
| **Suíte** (`scripts/isolamento/suite_isolada.ps1`) | **1484 aprovados, 0 falhas, 0 tentativas de rede externa** (04/12, `fenix/f04-hud` `f6d7270`). |
| Dados reais | **Nenhum.** |

## Próximos passos
1. **Gegê:** rodar a auditoria CONSOLIDADA do Bob (`checkpoints/auditoria-consolidada/executar-auditoria-bob-consolidada.ps1`, ~0,3–0,6 Bobcoin); conferir os links da pesquisa; avaliar o HUD (`/hud` com o servidor, ou `athena/web/hud.html` direto); autorizar ou não o benchmark de voz.
2. **Codex (coordenação integral):** `docs/fenix/TRANSICAO_CODEX.md` §11 e §12.
