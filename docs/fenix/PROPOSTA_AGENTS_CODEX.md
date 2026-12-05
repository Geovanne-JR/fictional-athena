# Proposta de alteração do AGENTS.md — Codex como coordenador (aplicar só com o "ok" do Gegê; revisada na F12)

Motivo: a assinatura do Claude terminou; o Gegê transferiu a coordenação ao Codex em 04/12/2026. Texto pronto para substituir as partes indicadas do `AGENTS.md`.

## Papéis (nova tabela)
| IA | Papel | Pode editar arquivos? |
|---|---|---|
| Codex (OpenAI) | **Coordenador e arquiteto**: desenho, divisão de tarefas, implementação, integração e validação; mantém `docs/ARQUITETURA.md`, `docs/fenix/STATUS.md` e `docs/fenix/TRANSICAO_CODEX.md` | Sim |
| Antigravity CLI / Gemini | Revisor independente (somente leitura, modo `plan`) | Não, salvo pedido explícito do Gegê |
| IBM Bob (Bob Shell) | Auditor obrigatório de rede, segredos, servidor e ferramentas do sistema; segundo revisor de entregas grandes | Não, salvo pedido explícito do Gegê |
| Claude Code | (inativo) — se voltar, revisor/arquiteto convidado | Só no escopo pedido |

## Regras que mudam
- "Uma tarefa só termina com testes passando e revisão do Claude" → **"…testes passando (suíte isolada, 0 falhas, 0 rede externa) e revisão de um agente que NÃO implementou a mudança."**
- "Claude desenha e divide → Codex implementa ou revisa → Claude integra e valida" → **"Codex desenha, implementa, integra e valida; uma instância independente (outra sessão do Codex em `--sandbox read-only`, o Antigravity ou o Bob) revisa; o Gegê aprova."**
- Mudança estrutural: o coordenador escreve a proposta ANTES de pedir a alternativa independente; a comparação vai para `docs/decisoes/propostas/`.

## Acréscimos da F12 (texto pronto)
- **Ponto de entrada:** "Antes de qualquer tarefa, leia `docs/fenix/COMECE_AQUI.md` (estado, comandos, ordem de
  homologação) e, para detalhes, `docs/fenix/TRANSICAO_CODEX.md`."
- **Ambiente** (corrige o cabeçalho): "Python **3.12** no venv de `fictional-athena\.venv`; Ollama local em 127.0.0.1."
- **Comandos** (substitui a seção):
  - Testes: `powershell -ExecutionPolicy Bypass -File scripts\isolamento\suite_isolada.ps1 -Py <python>`
    (aceite: 0 falhas, `tentativas de rede externa: 0`).
  - Candidata de laboratório: `python -m athena.prealfa [--diagnostico | --iniciar [--modo terminal|hud]]`.
  - Diagnóstico/administração: `python -m athena.admin [diagnostico|perfis|capacidades|memoria|backup|encerrar]`.
- **Revisão independente pelo Codex:** `codex exec --sandbox read-only --skip-git-repo-check --ephemeral --color never
  -C <pasta> -o parecer.md - < entrada.txt` com o material EMBUTIDO (o sandbox read-only não lê a worktree nesta
  máquina); nunca em segundo plano dentro de um comando que termina antes (o processo é encerrado).
- **Fronteiras de saída:** "Mudança no Privacy Core, no verificador (`resultado.py`), na persistência, no servidor ou nos
  scripts de backup/restauração entra no próximo pacote do Bob (P2/P3) — registrar em `DIFERENCIAIS_HOMOLOGACAO.md`."
- **Checkpoints:** "Cada entrega publicada ganha `checkpoints/<etapa>/` (format-patch + diff + LEIA.md) e linhas novas
  em `SHA256SUMS`, conferidas com `sha256sum -c`."
- **Audiovisual:** "Voz, escuta, HUD e avatar seguem os laboratórios e `docs/fenix/INTEGRACAO_AUDIOVISUAL.md`; nenhum
  agente escolhe voz, arte ou identidade."

## Regras que NÃO mudam
Nenhum commit/push sem aprovação do Gegê (e nunca na `main`, nunca force push); Bob sempre somente leitura, com teto por chamada e chave só no processo dele; o Bob continua OBRIGATÓRIO para rede, segredos, servidor e ferramentas do sistema; `config/perfil.md` e `data/` fora do git; system prompt estático; nenhum dado real na memória antes da homologação.
