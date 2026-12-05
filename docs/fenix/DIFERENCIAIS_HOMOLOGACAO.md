# Diferenciais posteriores à árvore auditada `f6d7270` (registro para homologação)

A auditoria consolidada do Bob cobre a árvore `f6d7270` (pacote em `checkpoints/auditoria-consolidada/`). **Tudo o que está abaixo é POSTERIOR, experimental e fica fora desse pacote.** Cada item exigirá a sua própria revisão antes de ser homologado. Nada aqui foi ligado por padrão nem usado com dados reais.

| Commit (branch) | O que mudou em código de produção | Toca rede, segredos, servidor ou ferramentas do sistema? | Auditoria necessária | Estado |
|---|---|---|---|---|
| `ac84faa` (`fenix/f04-hud`) | `athena/web/hud.html`, `hud.js`: o acervo local aceita qualquer imagem e mostra o que carregou | não (só a página, sem rede) | revisão comum | experimental (HUD) |
| `c8a633b` (`fenix/f05-voz`) | `cerebro.Evento.canal`; `nucleo` marca o canal do texto (resposta/rodapé/memória/derivada); `presenca` (campos `fala*`); **novos** `voz.py`, `reacoes.py`, manifesto; replays do HUD | `voz.ReprodutorWindows` usa `winsound` e arquivo temporário (dispositivo de áudio local); nenhuma rede | Bob, quando a voz for ligada ao serviço (F05.1), junto com o servidor | experimental, **não ligada** |
| `5452a7b` (`fenix/f05-voz`) | só scripts de medição (`scripts/desempenho/`) | o modo `--gemma` fala com o Ollama local (127.0.0.1) | revisão comum | ferramenta de laboratório |
| `5bf8a30` (`fenix/f05-voz`) | **novo** `iniciativa.py` (prova de conceito) | não | revisão comum; Bob quando a 1ª fonte real existir | prova de conceito, **não ligada** |
| `ae4aff4` + correções da revisão (`fenix/f07-ariadne`) | **`persistencia.py`: esquema v4 + migração v3→v4** (tabelas `tarefas`, `tarefa_campos` e `recibos`; `verificar()` conta origens de tarefas); `nucleo` (turno de tarefas e de autoconhecimento antes da memória); `config` (`[ariadne] ativa`, `[autoconhecimento] ativo`); `resultado` + léxico (categoria `tarefa` no verificador); `voz` (frases fixas sem alegar exibição); `iniciativa` (finalidades de tarefas e `Revogacao`); **novos** `ariadne.py`, `autoconhecimento.py` | **toca o armazém canônico** (segredos: chave HMAC, classificação de proteção, limpeza física) | **Bob obrigatório** antes de homologar a Ariadne (mesmo nível da F03) | experimental, **desligada por padrão** |

| F09 (`fenix/f09-code-especialistas`) | **novos** `codigo.py` (Athena Code somente leitura, ISOLADO: sem `@ferramenta`, sem núcleo), `competencias.py`; `roteador.competencia_candidata` + listas do léxico; `nucleo` (diretiva de competência no `[contexto]` + evento `competencia`); `config` (`[competencias] ativas`); verificador (categoria `codigo`); `scripts/memoria/backup_armazem.py` | `codigo.py` lê o sistema de arquivos (segredos/ferramentas do sistema) | **Bob antes de integrar o Code**; competências: revisão comum | experimental, **desligado/isolado** |

| F10 (`fenix/f10-candidata`) | **`servidor.mensagem_do_evento`** (repassa o rótulo `canal`); **novos** `candidata.py` + `config/athena_candidata.toml` (portão de laboratório), `codigo_politica.py` (isolado), `scripts/memoria/restaurar_armazem.py`; autoconhecimento (entrada de competências); léxico (formas indiretas de `tentativa`) | **servidor** e **segredos** (restauração lê chave/tombstones) | **P2 delta** (servidor, restauração, portão); o Code fica no P3 | experimental; candidata só com dados sintéticos |

Estratégia de homologação, custos e riscos da migração v4: `docs/fenix/CONSOLIDACAO_HOMOLOGACAO.md`.

## Pontos de atenção para quem auditar
- **Esquema v4:** a migração é aditiva e acontece na mesma transação da abertura. Um banco v4 **não abre** no código homologado `73613e0` (`f01-fundacao`), que recusa a versão desconhecida e falha fechado. Isso é intencional; voltar para o código antigo exige restaurar um backup v3.
- **Apagar tarefa não cria tombstone:** a tabela `exclusoes` é compartilhada com a memória F03 (decisão registrada na F-ADR-010, com teste).
- O servidor (`athena/servidor.py`) **não mudou** desde `f6d7270`. A ligação da voz e da iniciativa ao serviço ainda não existe.
- Os testes de cada item estão em `tests/test_voz*.py`, `test_reacoes.py`, `test_iniciativa*.py`, `test_ariadne.py`, `test_autoconhecimento.py` e `test_integracao_f07.py`.
