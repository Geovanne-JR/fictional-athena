# Athena Fênix — STATUS público (05/12/2026, branch `fenix/f05-voz`; tudo commitado e enviado nas branches `fenix/*`)

O STATUS completo, com informações de operação e segurança, fica no dossiê privado. Este é o resumo técnico.

| Item | Estado |
|---|---|
| Base | `dc4c8cd` (main, inalterada) · fundação homologada `73613e0` (`fenix/f01-fundacao`) |
| **Branches (enviadas em 04/12)** | `fenix/f02-lab` `4af16d5` · `fenix/f03-memoria` `942fe8d` · `fenix/integracao` `64ac0a2` (merge `3556056`) · **`fenix/f04-hud`** `f6d7270` (árvore da auditoria) + `6b5d055` (documentação) + `ac84faa` (acervo do HUD) · **`fenix/f05-voz`** (a partir de `ac84faa`). Passagem: `docs/fenix/TRANSICAO_CODEX.md` |
| **F01.1 / F01.2** | **Homologadas** (Bob 28/11: CONSOLIDAR). F01.2 r5 revisada pelo Codex, entra na auditoria da F03. |
| **F02 v04.2** (personalidade) | Experimental (laboratório). |
| **F02 pesquisa** | Bob 03/12: CORRIGIR (0,302548 Bobcoin) → condições resolvidas, menores corrigidos; teste real 04/12 dentro do roteiro; encerramento: domínio de exemplo não é fonte, data futura de evento vai ao roteador. **Experimental; homologação pendente da conferência dos links pelo Gegê** (`HOMOLOGACAO_PESQUISA_F02.md`). Versionada desligada. |
| **F03.1–F03.4** memória explícita | Código completo; Codex APROVAR em cada incremento. **F03.2 "entrega = despacho" ratificada pelo Gegê (04/12)**: a config lê `[memoria] recuperacao` (só `true`). **Experimental até a auditoria do Bob** (`checkpoints/auditoria-consolidada/`, árvore `f6d7270`, não executada) — só dados sintéticos; configs versionadas com a memória desligada. |
| **F04.0/F04.1** HUD | Projeção de presença (`athena/presenca.py`) + HUD (`athena/web/hud.*`): modo demonstração (12 roteiros sintéticos) e **ao vivo** pelo WebSocket autenticado (`/hud`; sessão/turno inequívocos; presença por assinatura). F-ADR-007; Codex: F04.0 r3 APROVAR, F04.1 r3 APROVAR COM RESSALVAS (corrigida). **Experimental: toca o servidor, auditoria do Bob pendente.** Visual provisório (roxo/lilás/dourado). |
| **F05** voz | **Arquitetura experimental implementada** (`athena/voz.py`, F-ADR-008): interface agnóstica ao motor, fila limitada, cancelamento/interrupção, volume, estados honestos, sessão/turno, descarte de obsoleto, lista de permissão por canal (rodapé e memória nunca falados). Sintetizador simulado + bipes; reprodução Windows sem dependência nova. **Não ligada ao servidor** (auditoria pendente). Benchmark preparado (corpus 66 itens + `medir_tts.py`); dados oficiais conferidos: Kokoro ~328 MB (+ espeak-ng), Qwen3-TTS 1.7B ~4,5 GB, ambos Apache-2.0. **Nenhum modelo baixado.** |
| **Reações** (F04/F05) | Contrato experimental (`athena/reacoes.py`, `docs/fenix/CONTRATO_REACOES.md`): 14 IDs estáveis, prioridade por evidência, pulsos ≤ 900 ms, sincronia com a voz, manifesto de arte com caminhos validados. HUD/avatar/identidade visual **inalterados**. |
| **Suíte** (`scripts/isolamento/suite_isolada.ps1`) | `fenix/f04-hud` `f6d7270`: 1484 · **`fenix/f05-voz`: 1664 aprovados, 0 falhas, 0 tentativas de rede externa** (05/12, com o portão de iniciativa). |
| **Próximas capacidades** (F07/F08, só preparação) | F-ADR-009 (Claude × Codex): **portão de iniciativa** em prova de conceito (`athena/iniciativa.py`, sinais SINTÉTICOS; consentimento por fonte e finalidade, revogação inclusive da fila e da tela, silêncio/horário quieto/contexto em qualquer prioridade, frequência contada na apresentação, sugestão nunca é ação). Contratos de Ariadne (tarefas explícitas sobre a F03) e de autoconhecimento operacional. Nenhuma fonte real, nada ligado ao servidor. |
| **Desempenho** (05/12) | Linha de base em `docs/fenix/DESEMPENHO.md` (medidor `scripts/desempenho/medir_desempenho.py`): núcleo ~11 ms/turno sem o modelo; Gemma quente 36 tok/s, turno ~2,3 s; **1ª carga do dia 112 s** contra 9 s com cache (a investigar); VRAM 10,3 GB com o Gemma (o Qwen3-TTS 1.7B não cabe junto). Nada otimizado. |
| Dados reais | **Nenhum.** |

## Próximos passos
1. **Gegê:** rodar a auditoria CONSOLIDADA do Bob (`checkpoints/auditoria-consolidada/executar-auditoria-bob-consolidada.ps1`, ~0,3–0,6 Bobcoin); conferir os links da pesquisa; avaliar o HUD (`/hud` com o servidor, ou `athena/web/hud.html` direto); autorizar ou não os downloads do benchmark de voz (Kokoro ~328 MB; Qwen3-TTS ~4,5 GB); aprovar o design do HUD antes de ligar o manifesto de reações.
2. **Codex (coordenação integral):** `docs/fenix/TRANSICAO_CODEX.md` §11 e §12.
