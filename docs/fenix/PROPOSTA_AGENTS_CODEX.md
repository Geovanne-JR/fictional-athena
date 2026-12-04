# Proposta de alteração do AGENTS.md — Codex como coordenador (aplicar só com o "ok" do Gegê)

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

## Regras que NÃO mudam
Nenhum commit/push sem aprovação do Gegê (e nunca na `main`, nunca force push); Bob sempre somente leitura, com teto por chamada e chave só no processo dele; o Bob continua OBRIGATÓRIO para rede, segredos, servidor e ferramentas do sistema; `config/perfil.md` e `data/` fora do git; system prompt estático; nenhum dado real na memória antes da homologação.
