# Transição definitiva para o Codex — Athena Fênix (estado final do Claude, 05/12/2026)

Documento de passagem: o Codex deve conseguir coordenar daqui **sem as conversas do Claude**. Regras gerais: `AGENTS.md` (com a leitura do §10). Roadmap: `docs/fenix/ROADMAP.md`. Estado curto: `docs/fenix/STATUS.md`. Diferenciais e homologação: `docs/fenix/DIFERENCIAIS_HOMOLOGACAO.md` e `docs/fenix/CONSOLIDACAO_HOMOLOGACAO.md`.

## 1. Branches, commits e árvores de trabalho
Worktrees em `%USERPROFILE%\Projeto_Olimpo\`. Commits e pushes só nas branches `fenix/*`, sob a autorização vigente do Gegê; hashes remotos conferidos com `git ls-remote`. **Nunca** merge na `main`, force push ou reescrita de histórico publicado.

| Branch | Commit | Worktree | Conteúdo | Status |
|---|---|---|---|---|
| `main` | `dc4c8cd` | — | base antiga | intocada |
| `fenix/f01-fundacao` | `73613e0` | `fictional-athena` (tem o venv) | F01.1 + F01.2 r4 | **homologada** (Bob CONSOLIDAR) |
| `fenix/f02-lab` | `4af16d5` | `athena-f02-lab` | personalidade v04.2 + piloto de pesquisa + correções do Bob + teste real | experimental (há 4 arquivos P47 NÃO rastreados nessa worktree: pertencem a `fenix/f02-lab-p47`) |
| `fenix/f02-lab-p47` | `337e0ae` | — | identidade P47 | experimental, fora da integração |
| `fenix/f03-memoria` | `942fe8d` | `athena-f03-memoria` | F01.2 r5 + F03.1–F03.3 | experimental |
| `fenix/integracao` | `64ac0a2` | — | merge `3556056` (f02-lab + f03) + F03.4 + encerramentos | experimental |
| `fenix/f04-hud` | `ac84faa` | `athena-integracao` | F04.0/F04.1 (HUD + servidor) + investigação F05 + acervo do HUD | **`f6d7270` = árvore do pacote consolidado do Bob (não mexer)** |
| `fenix/f05-voz` | `5bf8a30` | `athena-f05-voz` | voz experimental, reações, benchmark preparado, desempenho, portão de iniciativa | experimental, desligado |
| `fenix/f07-ariadne` | `ad0107c` | `athena-f07-ariadne` | Ariadne (tarefas), autoconhecimento, iniciativa por tarefas, **esquema v4** | experimental, desligado |
| `fenix/f09-code-especialistas` | ver `git log -1` | `athena-f09` | Athena Code somente leitura (isolado), competências, backup/migração, cenários cotidianos, consolidação, esta transição | experimental, desligado |

Dependência: `f01-fundacao` → (`f02-lab`, `f03-memoria`) → `integracao` → `f04-hud` → `f05-voz` → `f07-ariadne` → `f09-code-especialistas`. **A árvore mais recente é a `f09`; toda nova fatia parte dela.**

## 2. Arquitetura atual
- **Núcleo** `athena/nucleo.py` (`Athena._turno`), na ordem:
  1. aprender proteção;
  2. contexto imutável do turno (`privacidade.abrir_turno`);
  3. **[F07] tarefas** (`_tarefa`) e **autoconhecimento**;
  4. manutenção da memória (F03.3), consulta (F03.4) e captura (F03.1);
  5. recuperação (F03.2);
  6. **[F09.2] diretiva de competência** no `[contexto]`;
  7. busca automática (F02);
  8. rodadas do modelo (`_conversar_admitido`, F03.2 "entrega = despacho");
  9. retenção e verificação da saída (`RetencaoDaRodada`, `FontesDoTurno`) e histórico.

  Os turnos de memória, tarefas e autoconhecimento são respondidos SEM o modelo. Os eventos carregam `canal` (resposta | rodape | memoria | resposta_memoria) e `operacao` (solicitada/iniciada).
- **Privacy Core** `privacidade.py`; **Lexicon** `lexico.py` + `recursos/lexico_pt_br.json` (versão `…+f07-…-t1+f09-…-c2`); **Cognitive Router** `roteador.py` (intenções candidatas + `competencia_candidata`).
- **Rede** `rede.py` (portão único) e **ferramentas** `ferramentas.py` (piloto de busca restrito).
- **Resultado** `resultado.py`: `Resultado`/`Desfecho`; verificador `EXIGE` com as categorias busca, leitura, web, pc, escrita, manutencao, **tarefa**, **codigo**.
- **Persistência** `persistencia.py` (SQLite único, esquema **v4**): fatos, origens, tombstones, limpeza física, **tarefas, tarefa_campos, recibos**.
- **Ariadne** `ariadne.py`, **autoconhecimento** `autoconhecimento.py`, **competências** `competencias.py`, **Athena Code** `codigo.py` (isolado).
- **Presença/HUD** `presenca.py` (com `fala*`), `web/hud.*`, `servidor.py` (sem mudança desde `f6d7270`).
- **Voz** `voz.py` (não ligada), **reações** `reacoes.py` + manifesto, **iniciativa** `iniciativa.py` (sem fonte real).

## 3. Decisões vigentes e propostas
| Decisão | Estado |
|---|---|
| 001–010 (`docs/decisoes/`) | vigentes (009 = Bob F01 CONSOLIDAR; 010 = Bob F02 CORRIGIR → resolvida) |
| F-ADR-002 persistência canônica | aprovada |
| F03.2 "entrega = despacho" (F-ADR-006) | ratificada em 04/12 |
| F-ADR-001/003/004/005/006 | propostas usadas no código; a ratificação vem com a auditoria consolidada |
| F-ADR-007 HUD/presença | proposta |
| F-ADR-008 voz + reações | proposta (Claude × Codex + revisão) |
| F-ADR-009 portão de iniciativa | proposta (Claude × Codex) |
| F-ADR-010 Ariadne + autoconhecimento | proposta (Claude × Codex + 2 revisões) |
| F-ADR-011 especialistas + Athena Code | proposta (Claude × Codex + revisão) |

**Divergências Claude × Codex (registradas em cada F-ADR):**
- **Aceito do Codex, em resumo:** permissão preservada nas competências; v4 com migração; proveniência por campo; recibo por operação; prioridade de reações; urgência sem furar frequência; handle final no Code.
- **Mantido do Claude, com motivo:** apagar tarefa sem tombstone (a tabela é da F03); apagar tarefa concluída (direito de esquecer); migração ao abrir o armazém (infraestrutura); módulo Code isolado em vez de `@ferramenta` (falta autorização por escopo).

## 4. Invariantes e testes
| Invariante | Responsável | Teste |
|---|---|---|
| Efeito externo só com turno vigente, diário e tipo liberado | `rede._admitir`, `Vigencia` | `test_piloto_pesquisa`, `test_f011_r3/r4`, `test_bob_f02_menores` |
| Nada anotado sem pedido explícito; nada sensível/protegido | `privacidade.decidir_captura`, `Armazem._classificar` | `test_memoria_captura` |
| Esquecido não volta (tombstone), inclusive por correção | `Armazem` | `test_memoria_manutencao`, `test_persistencia*` |
| "Entrega = despacho"; nunca "revogado" retroativo | `admitir_entrega`, `_conversar_admitido` | `test_memoria_entrega` |
| Migração v3→v4 atômica; backup = db + chave | `persistencia._inicializar`, `scripts/memoria/backup_armazem.py` | `test_migracao_backup`, `test_ariadne` |
| Tarefa só por pedido explícito (relato, pergunta, misto, condicional → recusa); valores fora do modelo, da voz e do diário; confirmação só com evidência `tarefa` | `ariadne`, `nucleo._tarefa`, `EXIGE` | `test_ariadne`, `test_f07_revisao`, `test_integracao_f07` |
| Autoconhecimento sem promessa; eixos independentes | `autoconhecimento` | `test_autoconhecimento`, `test_f07_revisao` |
| Competência não muda identidade, prefixo, ferramentas nem política | `competencias`, `roteador.competencia_candidata` | `test_competencias`, `test_f09_revisao` |
| Code: só a raiz local; sem link/alias/credencial/binário; handle final conferido; segredo mascarado; sem escrita/execução/rede; conteúdo = dado não confiável | `codigo.ProjetoAutorizado` | `test_codigo`, `test_f09_revisao` |
| Modelo não alega executar/instalar/commitar/alterar código nem criar tarefa sem evidência | `resultado.EXIGE["codigo"/"tarefa"]` + léxico | `test_f07_revisao`, `test_cenarios_cotidianos` |
| Voz só fala `canal="resposta"` do turno atual; frase fixa sem alegar exibição | `voz.AdaptadorDeFala` | `test_voz*`, `test_integracao_f07` |
| Reação só por evidência; manifesto não sai da raiz | `reacoes` | `test_reacoes` |
| Iniciativa: consentimento, silêncio, contexto, frequência na apresentação; revogação separa o removido do já visto | `iniciativa` | `test_iniciativa*` |
| HUD só mostra o confirmado; servidor loopback com sessão/turno reservados | `presenca`, `servidor` | `test_presenca_hud`, `test_hud_ao_vivo`, `test_servidor` |
| Um dia inteiro: honestidade, continuidade, isolamento de permissões, nenhuma ação não autorizada | todos | `test_cenarios_cotidianos` |

## 5. Funcionalidades
- **Homologadas:** fundação F01.1/F01.2 (`73613e0`). Nada mais.
- **Experimentais, desligadas por padrão** (só ligam com `true` explícito numa config LOCAL, nunca nas versionadas):
  - `[memoria] captura/recuperacao`;
  - piloto de pesquisa;
  - `[ariadne] ativa`;
  - `[autoconhecimento] ativo`;
  - `[competencias] ativas`;
  - personalidade v04.2.
- **Implementadas, mas não ligadas:** voz, reações (o HUD ainda usa as 4 poses provisórias), iniciativa (sem fonte), Athena Code (módulo isolado).

## 6. Pendências que dependem do Gegê
1. Bob: rodada 1 = pacote consolidado `f6d7270` (pronto); rodada 2 = delta do armazém v4/Ariadne (montar). Estratégia e custos em `CONSOLIDACAO_HOMOLOGACAO.md`. **Exige autorização financeira e a chave.**
2. Conferir os links da pesquisa (`HOMOLOGACAO_PESQUISA_F02.md`).
3. Avaliar o HUD e aprovar o design definitivo antes de ligar o manifesto de reações.
4. Voz: decisão do laboratório de voz e autorização dos downloads (Kokoro ~328 MB + espeak-ng; Qwen3-TTS 1.7B ~4,5 GB).
5. Aplicar (ou não) a `PROPOSTA_AGENTS_CODEX.md` ao `AGENTS.md`.
6. Carga a frio: rodar `investigar_carga_fria.py --ler-antes --rodadas 2` depois de horas sem usar a Athena.
7. Antes de qualquer dado real: backup do armazém (§9) e homologação da memória.

## 7. Testes e comandos
- **Suíte isolada** (Windows, rede externa bloqueada e contada): `powershell -ExecutionPolicy Bypass -File scripts\isolamento\suite_isolada.ps1 -Py <python>`. Aceite: N passed, 0 failed, `tentativas de rede externa: 0`. Vários alvos: `-Alvos @("tests/a.py","tests/b.py")`.
- **Contagens:**

  | Árvore | Testes |
  |---|---|
  | fundação | 838 |
  | `integracao` | 1423 |
  | `f04-hud` (`f6d7270`) | 1484 |
  | `f05-voz` | 1664 |
  | `f07-ariadne` | 1785 |
  | `f09` | **1882** (05/12) |

- **Demonstrações:** `python experimentos/f05_voz/demo_voz.py` (bipes) · `python experimentos/f04_hud/gerar_replays.py` (um teste falha se o arquivo estiver defasado).
- **Desempenho:** `python scripts/desempenho/medir_desempenho.py [--gemma]` · `python scripts/desempenho/investigar_carga_fria.py`.
- **Backup:** `python scripts/memoria/backup_armazem.py <pasta>\memoria <destino>` · conferir com `--conferir <backup>`.
- **Mutação rápida** (prova que um teste enxerga a regra): remover a condição, rodar o arquivo de teste, ver falhar, restaurar.

## 8. Dívidas técnicas e riscos residuais (não reabrir sem fato novo)
**Memória e armazém**
- O Ollama pode incorporar um pedido despachado depois de um esquecimento; o cache KV do Ollama não é controlado.
- A fala do próprio usuário no histórico não é redigida depois de esquecer.
- Backups antigos ressuscitam o que foi esquecido se restaurados (procedimento no §9). Banco v4 não abre no código homologado.

**Pesquisa**
- DNS do sistema e CA comprometidos juntos ficam fora do alcance; a marcação do DuckDuckGo pode mudar.

**Desempenho**
- Latência percebida = rodada inteira (a retenção segura o texto). A 1ª carga do dia pode levar 112 s (investigação pendente).

**Athena Code**
- A enumeração é por caminho (uma troca de ancestral durante a listagem pode expor NOMES, nunca conteúdo).
- Fora do Windows, a conferência do handle depende de `/proc`.

**Verificador e competências**
- Uma alegação citada é retida (conservador).
- A comparação pareada das competências com o agente único ainda não foi medida (precisa do Gemma).

**Servidor e testes**
- O servidor não repassa `canal`/`operacao`/`competencia` ao cliente; isso fica para a integração.
- Intermitência conhecida da F01.2 (`test_primeira_inicializacao_concorrente`, mitigada na r5).

## 9. Checkpoints, reconstrução e backup
- `%USERPROFILE%\Projeto_Olimpo\checkpoints\` (fora do git), com `SHA256SUMS` conferível por `sha256sum -c SHA256SUMS`. Para cada branch nova há uma pasta com patches `git format-patch` + `git diff` desde a base e um `LEIA.md` (`f05-voz/`, `f07-ariadne/`, `f09/`). Revisões em `revisoes-codex/<etapa>/` (propostas e pareceres) e pacotes do Bob em `auditoria-*`.
- **Reconstrução sem o remoto:** checkout limpo da base indicada no `LEIA.md` + `git am 000*.patch` (ou `git apply <diff>.patch`), e a suíte isolada deve dar a contagem registrada.
- **Backup do armazém (antes de dados reais e de qualquer migração):**
  1. Fechar a Athena.
  2. Rodar `backup_armazem.py` (instantâneo consistente do `memoria.db` + `chave.hmac` + manifesto sem valores).
  3. Conferir com `--conferir`.

  Restaurar: trocar os DOIS arquivos juntos, apagar `-wal`/`-shm` antigos e reaplicar os esquecimentos posteriores ao backup. Detalhes e riscos: `CONSOLIDACAO_HOMOLOGACAO.md` §4.

## 10. Coordenação de agentes
**Vigência:** o Gegê transferiu a coordenação ao Codex em 04/12/2026. Até o `AGENTS.md` ser atualizado (`docs/fenix/PROPOSTA_AGENTS_CODEX.md`, com o "ok" do Gegê):
- onde se lê "revisão do Claude", leia "revisão de um agente que não implementou a mudança";
- onde se lê "Claude desenha e integra", leia "Codex".

**O Bob continua obrigatório** para rede, segredos, servidor e ferramentas do sistema.

Outros agentes:
- **Codex independente:** `codex exec --sandbox read-only --skip-git-repo-check --ephemeral --color never -C <pasta> -o <parecer.md> - < <entrada.txt>`. O material vai embutido por stdin, porque o sandbox read-only não lê a worktree nesta máquina.
- **Antigravity/Gemini:** não configurado.
- **Copilot:** sem CLI de delegação; só pelo editor.

## 11. Próximos incrementos, em ordem de dependência
1. **Homologação** (quando o Gegê autorizar): rodada 1 do Bob (`f6d7270`) e o registro `docs/decisoes/011-…`; triar → reproduzir → corrigir na branch mais recente → suíte; depois a rodada 2 (delta v4/Ariadne). Só então os dados reais supervisionados (com backup antes).
2. **F05.0 benchmark de voz** (downloads autorizados): `experimentos/f05_voz/benchmark/medir_tts.py`; adaptador do motor como `Sintetizador`.
3. **Comparação pareada das competências** (F09.2): mesmo modelo, mesmos casos, mesmo orçamento; com e sem `[competencias]`; medir qualidade fundamentada, tokens, latência fria e quente. Se não houver ganho, desligar ou remover (R64/R65).
4. **Política de autorização por escopo de arquivo** (pré-requisito do Code integrado): uma `PoliticaTurno` com projeto e arquivos autorizados por pedido explícito; depois, `@ferramenta` de leitura usando `ProjetoAutorizado`, com o pacote de evidências no `[contexto]` e o Bob antes.
5. **Integração ao serviço** (depois da auditoria do servidor): voz (F05.1), canal/operacao/competencia repassados ao cliente, painel de tarefas e cartões de iniciativa no HUD (design aprovado).
6. **F06 memória semântica** (dataset 3C.0 e benchmark) e **F08** com a 1ª fonte real opt-in (decisão do Gegê + Bob).

## 12. Manual de coordenação para o Codex
- **Primeira conferência:** `git status --short --branch`, `git log -2 --oneline`, `git worktree list`, `git ls-remote origin "refs/heads/fenix/*"`, `sha256sum -c SHA256SUMS` em `checkpoints/`.
- **Ambiente:** venv em `fictional-athena\.venv` (Python 3.12). A suíte precisa gravar no TEMP. Ollama só ao vivo (`127.0.0.1:11434`, `gemma4:12b-it-qat`).
- **Antes de codar uma fatia:**
  1. Invariantes e quem garante cada um.
  2. Se for estrutural, proposta ANTES da alternativa independente; comparação registrada em `docs/decisoes/propostas/F-ADR-*.md`.
  3. Critério objetivo de encerramento.

  Achado de revisão: teste que reproduz ANTES da correção; rejeitado só com motivo registrado.
- **Evitar ciclos:** depois de "aprovar com ressalvas", corrigir a ressalva com teste e seguir. Nada de microcorreções sem causa demonstrada.
- **Promoção (experimental → homologado):** só o Gegê. Precisa do Bob encerrado + "ok" + registro em `docs/decisoes/` + STATUS. Só depois uma config versionada liga a capacidade.
- **Público × privado:** o repositório é PÚBLICO. Antes de cada commit, varrer o diff por dados privados (usuário do Windows, e-mail, `sk-`/`tvly-`, chaves privadas). O dossiê privado fica fora do git.
- **Limites inegociáveis:**
  - sem dados reais antes da homologação;
  - servidor só em 127.0.0.1;
  - nada de microfone, câmera, tela, automação, contas externas ou notificação real sem marco aprovado;
  - nenhum download de modelo nem serviço pago sem autorização;
  - `BOB_API_KEY` só no processo do Bob;
  - configs versionadas com o experimental desligado.
- **Manter este documento** a cada incremento.
