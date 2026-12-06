# COMECE AQUI — Athena Fênix (ponto de entrada único, 05/12/2026, rodada F12)

Para o próximo coordenador (Codex) ou qualquer pessoa que retome o projeto **sem as conversas anteriores**.
Detalhes de cada item: `TRANSICAO_CODEX.md` (seções citadas entre parênteses). Regras: `AGENTS.md` + `PROPOSTA_AGENTS_CODEX.md`.

## 1. Estado consolidado
- **Homologado:** só a fundação F01.1/F01.2 (`fenix/f01-fundacao` @ `73613e0`, Bob: CONSOLIDAR).
- **Experimental, completo e testado, aguardando auditoria:** memória explícita F03, pesquisa piloto F02, servidor/HUD
  F04.1 (**P1**); armazém v4 + Ariadne + saída por `canal` + backup/restauração + portão da candidata + admin +
  fragmentos de segredo (**P2**).
- **Contratos prontos, não ligados:** voz, reações, escuta (sem microfone), Athena Code + serviço para VS Code,
  iniciativa (**P3**, quando cada integração acontecer).
- **Candidata pré-alfa:** `python -m athena.prealfa` (só dados sintéticos). Avaliação pessoal do Gegê: **depois** da
  conclusão audiovisual e da homologação das capacidades usadas.
- **Operação Argos** (06/12): auditoria transversal; achados, matriz de invariantes e riscos em `docs/argos/` — leia `RELATORIO_MESTRE.md` antes de mexer numa fronteira.
- Branch mais recente: **`fenix/operacao-argos`** (a partir de `d60adc5`); antes dela `fenix/f12-prealfa` (código `cf8d242`, a partir de `e49c0c5`). Suíte: 2062 aprovados, 0 falhas, 0 rede externa. Dados reais: **nenhum**.

## 2. Arquitetura (um turno)
```
 texto do usuário
      │
      ▼
 ┌─ nucleo.Athena._turno ──────────────────────────────────────────────────────────────┐
 │ 1 aprender proteção (Privacy Core, RAM)  →  2 contexto imutável do turno             │
 │ 3 tarefas (Ariadne) · autoconhecimento ─┐  (respondidos SEM o modelo)                │
 │ 4 memória: manutenção · consulta · captura ┘                                          │
 │ 5 recuperação de fatos (entrega = despacho, sob trava do armazém)                    │
 │ 6 diretiva de competência (desligada) · 7 busca automática (portão de rede)          │
 │ 8 rodadas do modelo (Ollama local, gemma4:12b)                                       │
 │ 9 RetencaoDaRodada: junta tudo → sanitizar_saida (+ fragmentos F-ADR-017)            │
 │   → verificador por evidência (EXIGE) → histórico = o que foi exibido                │
 └──────────────────────────────────────────────────────────────────────────────────────┘
      │ Evento(tipo, dado, canal)                         ▲
      ▼                                                    │
 terminal.py │ servidor.py (127.0.0.1, WebSocket) → presenca.py → HUD (reacoes.Diretor + manifesto)
             │ voz.Voz (Sintetizador/Reprodutor; só canal "resposta")   audicao.Escuta (1 fala/autorização)
 Armazém: persistencia.py (SQLite v4, HMAC, tombstones, recibos) · backup/restauração em scripts/memoria/
 Operação: candidata.py (portão) · prealfa.py (lançador) · admin.py (diagnóstico) · code_servico.py (contrato)
```

## 3. Branches e commits (§1)
`main` `dc4c8cd` (intocada) → `f01-fundacao` `73613e0` (homologada) → … → `f04-hud` (`f6d7270` = árvore do P1, não
mexer) → `f05-voz` `5bf8a30` → `f07-ariadne` `ad0107c` → `f09-code-especialistas` `70a4d0e` → `f10-candidata`
`fc6f266` → `f11-maturidade` `e49c0c5` → **`f12-prealfa`** (ver `git log -1`). Toda nova fatia parte da mais recente.

## 4. Comandos
| Para | Comando (na worktree, com `fictional-athena\.venv\Scripts\python`) |
|---|---|
| Testar tudo (rede bloqueada e contada) | `powershell -ExecutionPolicy Bypass -File scripts\isolamento\suite_isolada.ps1 -Py <python>` |
| Testes de uma área | `<python> -m pytest -q tests\test_<area>.py` |
| Diagnóstico | `<python> -m athena.admin` · `<python> -m athena.prealfa --diagnostico` |
| Candidata (laboratório) | `<python> -m athena.prealfa [--iniciar [--modo hud]]` · `--usar` / `--voltar` |
| Athena homologada | `<python> -m athena` (fundação; `config/athena.toml`) |
| Backup do armazém | `python -m athena.admin backup --destino <fora do repo>` |
| Cenários com o Gemma | `<python> experimentos\f12_cotidiano\cenarios.py` |
| Checkpoints | `cd checkpoints && sha256sum -c SHA256SUMS` |

## 5. Invariantes, decisões, hipóteses rejeitadas, dívidas
Invariantes e testes: TRANSICAO §4. Decisões vigentes: §3 + `docs/decisoes/`. Hipóteses rejeitadas: §7c.
Dívidas e riscos: §8. Recuperação e checkpoints: §9. Evidências para pesquisa: `docs/academico/INDICE_EVIDENCIAS.md`.

## 6. Roteiro objetivo: homologar e começar a usar (sem nova rodada estrutural)
| # | Passo | Quem | Comando / material | Encerra quando |
|---|---|---|---|---|
| 1 | Auditoria **P1** (memória F03, pesquisa pós-auditoria, servidor/HUD) | Gegê (autoriza custo) | `checkpoints\auditoria-consolidada\executar-auditoria-bob-consolidada.ps1` (~0,3–0,6 Bobcoin, teto 1,0) | parecer registrado em `docs/decisoes/011-…`; achados reproduzidos por teste e corrigidos na branch mais recente |
| 2 | Auditoria **P2** (diferenciais até a F12, árvore `cf8d242`, 206 KB, ~0,25–0,5 Bobcoin, teto 1,0) | Gegê | `checkpoints\auditoria-p2\executar-auditoria-bob-p2.ps1` (ver o LEIA.md do pacote) | idem, `docs/decisoes/012-…` |
| 2b | Decidir ARG-28 e ARG-25; depois auditoria **P2-Argos** (delta das correções) | Gegê | `docs/argos/ACHADOS.md` §2 · `checkpoints\auditoria-argos\executar-auditoria-bob-p2.ps1` (~0,1–0,25 Bobcoin, teto 0,5) | decisões registradas; parecer em `docs/decisoes/013-…` |
| 3 | Conferir os links da pesquisa | Gegê | `HOMOLOGACAO_PESQUISA_F02.md` | links conferidos e registrados |
| 4 | Homologar (promover) | Gegê | registro em `docs/decisoes/` + STATUS; liberar as linhas de `config/athena_cotidiana.modelo.toml` na ordem do `PREALFA.md` §5 | config cotidiana copiada e carregando |
| 5 | Backup + 1ª sessão com dado REAL, supervisionada | Gegê + coordenador | `admin backup` antes; perfil real só agora | sessão sem achado bloqueador |
| 6 | Integração audiovisual (quando os laboratórios entregarem) | coordenador | `INTEGRACAO_AUDIOVISUAL.md` + auditoria **P3** | voz/escuta/HUD ligados, reversíveis, P3 encerrado |
| 7 | 1ª avaliação pessoal integrada | Gegê | `ROTEIRO_AVALIACAO_COTIDIANA.md` | uso cotidiano começa |

## 7. Próximos incrementos do Roadmap Mestre (§11)
Correções do P1/P2 → voz (motor do laboratório) → HUD definitivo pelo manifesto → Code integrado (leitura) → F06
memória semântica → F08 Intuition (1ª fonte opt-in) → reavaliar competências → F10 documentos. **Fora de escopo até
decisão do Gegê:** Home, Mobile/Continuum, Simbiose e outras expansões grandes.
Pendência técnica pequena já identificada: categoria `percepcao` no verificador ("vi sua cara" sem câmera;
`AVALIACAO_COTIDIANA_F12.md`).
