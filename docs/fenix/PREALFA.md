# Candidata pré-alfa — operação (F12, 05/12/2026)

**Experimental, só dados sintéticos.** Reúne o que existe num lançador simples, sem liberar nada que dependa de
auditoria. O portão e o painel são os da candidata integrada (`CANDIDATA_INTEGRADA.md`), sem alteração.
A avaliação PESSOAL do Gegê fica para depois da conclusão audiovisual (decisão de 05/12); até lá, o uso é técnico.

## 1. Comandos (na pasta do repositório, com o venv)
| Para | Comando |
|---|---|
| Ver o painel (capacidades liberadas, bloqueadas e o motivo) e as modalidades | `.\.venv\Scripts\python -m athena.prealfa` |
| Diagnóstico (dependências, Ollama só em 127.0.0.1, GPU, memória — sanitizado) | `.\.venv\Scripts\python -m athena.prealfa --diagnostico` |
| Iniciar no terminal | `.\.venv\Scripts\python -m athena.prealfa --iniciar` |
| Iniciar com o HUD (servidor local) | `.\.venv\Scripts\python -m athena.prealfa --iniciar --modo hud` |
| Trocar de perfil (validado pelo portão) | `.\.venv\Scripts\python -m athena.prealfa --usar config\OUTRO.toml` |
| Voltar ao perfil anterior | `.\.venv\Scripts\python -m athena.prealfa --voltar` |
| Encerrar com segurança | `/sair` ou Ctrl+C no terminal; Ctrl+C na janela do servidor. Ver `python -m athena.admin encerrar` |

## 2. Modalidades
| Modalidade | Situação | Motivo |
|---|---|---|
| terminal | disponível | — |
| hud | experimental | servidor/HUD no pacote P1 (só 127.0.0.1); **visual provisório** |
| voz | **bloqueada** | motor não escolhido pelo laboratório; ligação ao serviço = P3 |
| escuta | **bloqueada** | motor de STT não escolhido (F-ADR-015); microfone real desligado por política |

## 3. O que acontece ao iniciar
1. Carrega o perfil atual (`data/candidata_estado.json`; ausente ou estragado → `config/athena_candidata.toml`).
2. Portão da candidata (falha fechado: perfil de exemplo, pasta `data/candidata*` marcada, sem rede real).
3. **Verificação antes de iniciar:** dependências presentes, Ollama no 127.0.0.1 e o modelo instalado. Faltou algo →
   `NÃO INICIEI` com o motivo (código 4). Nada é baixado.
4. Trava de instância (uma Athena por pasta de dados) e **instantâneo do armazém sintético** em
   `data/candidata_instantaneos/` (os 3 últimos).
5. Terminal ou servidor. Ao sair, a VRAM é liberada (`dormir`), como sempre.

## 4. Falhas e caminhos de volta
| Situação | O que a candidata faz | Como voltar |
|---|---|---|
| Config inválida | não inicia (código 3), sem traceback | `--voltar` ou corrigir o arquivo |
| Ollama fora / modelo ausente | não inicia (código 4) e diz o que fazer | abrir o Ollama |
| Outra Athena com a mesma pasta | não inicia (código 2) | fechar a outra (`admin encerrar`) |
| Erro durante o uso | mensagem com o TIPO do erro (nunca o conteúdo), código 5 | `--voltar`; restaurar o instantâneo com `scripts/memoria/restaurar_armazem.py` |
| Ollama cai no meio | tarefas, memória e autoconhecimento seguem; conversa volta quando o Ollama voltar | — (`tests/test_resiliencia.py`) |

## 5. Configuração futura do uso cotidiano (`config/athena_cotidiana.modelo.toml`)
É só o DESENHO: hoje carrega a Athena da fundação (nada pendente ligado, perfil de exemplo). Cada linha diz o portão que
a libera. Ordem de liberação (cada passo exige o anterior; detalhes em `COMECE_AQUI.md` §6):
1. **P1 encerrado + "ok"** → `[memoria] captura` e `recuperacao`; pesquisa (`capacidades`) após a conferência dos links.
2. **P2 encerrado + "ok"** → `[ariadne] ativa`; perfil REAL (`config/perfil.md`) e pasta `data/cotidiana` com
   backup feito antes do 1º dado real.
3. **"ok" do Gegê sobre a revisão** → `[autoconhecimento] ativo`.
4. **Laboratórios audiovisuais concluídos + P3** → voz, escuta, HUD definitivo (`INTEGRACAO_AUDIOVISUAL.md`).
5. **Roteiro de pesquisa real aprovado** → `rede_real = true`.
Só então: copiar o modelo para `config/athena_cotidiana.toml` (fora do git se tiver dado pessoal) e usar com
`python -m athena --config ...`.

## 6. Testes
`tests/test_prealfa.py` (perfis, verificação antes de iniciar, modalidades, instantâneo, erros, HUD, modelo futuro sem
nada pendente ligado), `tests/test_candidata.py`, `tests/test_resiliencia.py`.
