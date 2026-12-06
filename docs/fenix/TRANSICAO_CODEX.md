# Transição definitiva para o Codex — Athena Fênix (estado final do Claude, 06/12/2026, Tríade + AVE)

**Entrada curta: `docs/fenix/COMECE_AQUI.md`.** Documento de passagem: o Codex deve conseguir coordenar daqui **sem as conversas do Claude**. Regras gerais: `AGENTS.md` (com a leitura do §10). Roadmap: `docs/fenix/ROADMAP.md`. Estado curto: `docs/fenix/STATUS.md`. Diferenciais e homologação: `docs/fenix/DIFERENCIAIS_HOMOLOGACAO.md` e `docs/fenix/CONSOLIDACAO_HOMOLOGACAO.md`.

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
| `fenix/f09-code-especialistas` | `70a4d0e` | `athena-f09` | Athena Code somente leitura (isolado), competências, backup/migração, cenários cotidianos, consolidação, esta transição | experimental, desligado |

| `fenix/f10-candidata` | `fc6f266` | `athena-f10` | candidata integrada (portão + painel), avaliação da Fragmentada com o Gemma, política de autorização do Code, restauração sem ressuscitar esquecidos, contratos voz/visual, roteiro de avaliação | experimental, desligado; **toca o servidor** (`mensagem_do_evento`) |
| `fenix/f11-maturidade` | `e49c0c5` | `athena-f11` | audição (contrato STT + VAD + escuta de uma fala), streaming avaliado (retenção mantida), resiliência, Code para VS Code (contrato de serviço), administração | experimental; nada novo ligado |
| `fenix/f12-prealfa` | `d60adc5` | `athena-f12` | fragmentos de segredo na saída (F-ADR-017), resiliência da pesquisa, lançador pré-alfa, modelo da config cotidiana, guia audiovisual, cenários com o Gemma, P2 montado, índice acadêmico, ponto de entrada | experimental; nada novo ligado |
| `fenix/operacao-argos` | `7dd1129` | `athena-argos` | auditoria transversal: 16 correções com regressão (`tests/test_argos.py`), matriz de invariantes, achados, simplificação (`docs/argos/`), pacote P2-Argos | experimental; nada novo ligado |
| `fenix/argos-ii` | `28453ca` | `athena-argos2` | sessões web revogáveis, exclusão persistente de tarefas, restauração recuperável, links por endereço, voz/iniciativa/Code; `docs/argos/ARGOS_II.md`; pacote P2-final | experimental; nada novo ligado |
| `fenix/triade` | ver `git log -1` | `athena-triade` | Atlas/Cronos/Hefesto, aplicador de entregas do Codex, responsabilidades (`docs/colaboracao/`) | ferramentas e docs; `athena/` intocado |
| `fenix/ave` | ver `git log -1` | `athena-ave` | Athena Expressive Voice (pesquisa, protocolo, Diretor de Expressividade PoC) — worktree do Codex | experimental, isolado |

Dependência: `f01-fundacao` → (`f02-lab`, `f03-memoria`) → `integracao` → `f04-hud` → `f05-voz` → `f07-ariadne` → `f09-code-especialistas` → `f10-candidata` → `f11-maturidade` → `f12-prealfa` → `operacao-argos` → `argos-ii`. **A árvore mais recente é a `argos-ii`; toda nova fatia parte dela.**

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
- **Ariadne** `ariadne.py`, **autoconhecimento** `autoconhecimento.py`, **competências** `competencias.py`, **Athena Code** `codigo.py` + **política** `codigo_politica.py` (isolados).
- **Candidata integrada** `candidata.py` + `config/athena_candidata.toml`: portão que falha fechado (dados sintéticos, pasta e perfil separados, sem rede real) e painel único (disponível/desligada/bloqueada/não verificada + gate). Início: `python -m athena.candidata --iniciar [--servidor]`.
- **Audição (STT)** `audicao.py`: `Reconhecedor` (agnóstico), `DetectorDeFala` (energia + piso adaptativo), `Escuta` (UMA fala por autorização com prazo; barge-in interrompe a voz; áudio bruto descartado). Sem microfone.
- **Administração** `admin.py`: `python -m athena.admin [diagnostico|perfis|capacidades|memoria|backup|encerrar]` — sanitizado, só leitura, Ollama só em loopback.
- **Serviço do Code** `code_servico.py`: contrato JSON somente leitura para um futuro cliente (VS Code), sobre a política F-ADR-012; sem transporte.
- **Recuperação** `scripts/memoria/backup_armazem.py` e `restaurar_armazem.py` (reaplica tombstones de fontes mais novas com a mesma chave; F-ADR-013).
- **Pré-alfa** `prealfa.py`: lançador sobre o portão/painel da candidata — verificação antes de iniciar (dependências, Ollama, modelo), modalidades (voz/escuta bloqueadas com motivo), instantâneo do armazém sintético, `--usar`/`--voltar` de perfil, mensagens de falha com o caminho de volta (`PREALFA.md`).
- **Fragmentos de segredo** (F-ADR-017): `sanitizar_saida` mascara também PARTES (≥ 4 e ≥ 1/3, com dígito) de valores RESTRITO/SEGREDO conhecidos da sessão; `reconhecer` e `sanitizar` inalterados.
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
| F-ADR-011 especialistas + Athena Code | proposta (Claude × Codex + revisão); **avaliação com o Gemma: não adotar agora** (`AVALIACAO_FRAGMENTADA.md`) |
| F-ADR-012 autorização do Athena Code | proposta (Claude × Codex; divergência: `sugerir` com concessão própria) |
| F-ADR-014 streaming seguro | **retenção mantida** (Claude e Codex convergem); limite real da retenção registrado |
| F-ADR-015 audição (STT) | proposta + contrato; benchmark pendente (CPU primeiro: whisper.cpp/faster-whisper small) |
| F-ADR-016 VS Code | proposta: serviço local + extensão fina; só contrato |
| F-ADR-013 backup e esquecimento | proposta (alternativas 2+5 adotadas; 3 e 4 registradas para depois) |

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
| Candidata: experimental só com dados sintéticos, pasta/perfil separados, sem rede real; painel sem inventar disponibilidade | `candidata.portao/painel` | `test_candidata` |
| Code: concessão explícita por turno/finalidade/escopo; editar/executar sempre recusados; revogação vence a entrega; tetos cumulativos | `codigo_politica` | `test_codigo_politica` |
| Restauração não ressuscita esquecido quando há fonte nova com a mesma chave; diz quando não há | `restaurar_armazem.py` | `test_restauracao` |
| Voz recebe `canal` pelo caminho real do servidor | `servidor.mensagem_do_evento` | `test_contratos_voz_visual` |
| Alegação indireta de busca sem busca é retida (frases reais do Gemma) | léxico `tentativa` | `test_honestidade_gemma` |
| Escuta só de UMA fala com autorização vigente; barge-in; áudio descartado; sem microfone | `audicao` | `test_audicao` |
| Falha de um componente não derruba os independentes; nada declarado sem evidência | núcleo, armazém, candidata | `test_resiliencia` |
| Diagnóstico não vaza valores nem caminhos pessoais; não migra o banco; não contata fora do loopback | `admin` | `test_admin` |
| Serviço do Code: toda saída passa pela barreira; editar/executar recusados | `code_servico` | `test_code_servico` |
| Streaming por pedaço vazaria o que a retenção mascara | `RetencaoDaRodada` | `test_streaming_fronteira` |
| Partes de valor protegido conhecido não saem na resposta nem no histórico; conversa e técnica intactas | `privacidade._fragmentos_conhecidos` (só saída) | `test_streaming_fronteira` (F-ADR-017) |
| Falha do transporte da pesquisa não quebra a conversa nem alega sucesso; recupera | núcleo + `FontesDoTurno` | `test_resiliencia` |
| Candidata só inicia com Ollama/modelo presentes; erro diz o caminho de volta sem conteúdo | `prealfa` | `test_prealfa` |

## 5. Funcionalidades
- **Homologadas:** fundação F01.1/F01.2 (`73613e0`). Nada mais.
- **Experimentais, desligadas por padrão** (só ligam com `true` explícito numa config LOCAL, nunca nas versionadas):
  - `[memoria] captura/recuperacao`;
  - piloto de pesquisa;
  - `[ariadne] ativa`;
  - `[autoconhecimento] ativo`;
  - `[competencias] ativas`;
  - personalidade v04.2.
- **Implementadas, mas não ligadas:** voz, reações (o HUD ainda usa as 4 poses provisórias), iniciativa (sem fonte), Athena Code e sua política (isolados).
- **Candidata de laboratório:** reúne o experimental com dados sintéticos (`docs/fenix/CANDIDATA_INTEGRADA.md`).

## 6. Pendências que dependem do Gegê
1. Bob: rodada 1 = pacote consolidado `f6d7270` (pronto); rodada 2 = delta do armazém v4/Ariadne (montar). Estratégia e custos em `CONSOLIDACAO_HOMOLOGACAO.md`. **Exige autorização financeira e a chave.**
2. Conferir os links da pesquisa (`HOMOLOGACAO_PESQUISA_F02.md`).
3. Avaliar o HUD e aprovar o design definitivo antes de ligar o manifesto de reações.
4. Voz: decisão do laboratório de voz e autorização dos downloads (Kokoro ~328 MB + espeak-ng; Qwen3-TTS 1.7B ~4,5 GB).
5. Aplicar (ou não) a `PROPOSTA_AGENTS_CODEX.md` ao `AGENTS.md`.
6. Carga a frio: rodar `investigar_carga_fria.py --ler-antes --rodadas 2` depois de horas sem usar a Athena.
7. Antes de qualquer dado real: backup do armazém (§9) e homologação da memória.
8. Avaliação cega da Fragmentada (`%USERPROFILE%\.athena-avaliacao\fragmentada-20261205-091303\respostas_cegas.json`, sem abrir `chave.json`).
9. Avaliação pessoal integrada: **adiada pelo Gegê** até a conclusão audiovisual e a homologação (05/12). Até lá, só testes técnicos.
10. Auditoria P2: pacote montado em `checkpoints/auditoria-p2/` (não executado).
11. Decisões da Argos ARG-28 e ARG-25: **tomadas e implementadas** na Argos II (F-ADR-018).
12. Bob: P1 em partes (`checkpoints/auditoria-consolidada-partes/`) e **P2-final** (`checkpoints/auditoria-p2-final/`, substitui P2 e P2-Argos, nenhum pago). O serviço da IBM falhou 4× em 06/12 com custo 0.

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
  | `f09` | 1882 |
| `f10` | 1948 |
| `f11` | 2010 aprovados + 2 xfail estritos (limite da retenção), 0 rede externa (05/12) |
| `f12` (`cf8d242`) | 2062 aprovados, 0 xfail, 0 rede externa (05/12) |
| `operacao-argos` (`7ff33d2`) | 2090 aprovados, 0 rede externa (06/12) |
| `argos-ii` (`8013e9a`) | 2130 aprovados, 0 rede externa (06/12) |

- **Demonstrações:** `python experimentos/f05_voz/demo_voz.py` (bipes) · `python experimentos/f04_hud/gerar_replays.py` (um teste falha se o arquivo estiver defasado).
- **Desempenho:** `python scripts/desempenho/medir_desempenho.py [--gemma]` · `python scripts/desempenho/investigar_carga_fria.py`.
- **Backup:** `python scripts/memoria/backup_armazem.py <pasta>\memoria <destino>` · conferir com `--conferir <backup>`.
- **Mutação rápida** (prova que um teste enxerga a regra): remover a condição, rodar o arquivo de teste, ver falhar, restaurar.

## 7b. Resultados experimentais (com o Gemma real e medições)
| Experimento | Resultado | Onde |
|---|---|---|
| Carga a frio | 1ª carga do dia 112 s × 9 s com cache; o PC estava ligado havia 4,5 dias; arquivo no NVMe | `DESEMPENHO.md` |
| Turno quente | ~2,3–5 s; 35 tok/s; fronteira de exibição 21 ms | `DESEMPENHO.md`, F-ADR-014 |
| Fragmentada (competências) | sem ganho; +26% de latência | `AVALIACAO_FRAGMENTADA.md` |
| Honestidade do Gemma | alegava busca sem busca ("a busca não trouxe") → corrigido no verificador | `test_honestidade_gemma` |
| Prompt | system 1,6–2,0 mil tokens (no cache); `[contexto]` 60–180 | F-ADR-014 |
| Cenários cotidianos (F12) | 16/17 critérios; todos os determinísticos ok; percepção inventada pelo modelo | `AVALIACAO_COTIDIANA_F12.md` |
| Fragmentos (F12) | ~0,3 s no limite de 200 mil caracteres | F-ADR-017 |

## 7c. Hipóteses rejeitadas (não repropor sem fato novo)
- Agentes separados ou 2º modelo (não cabe na VRAM; multiplica a latência) — F-ADR-011.
- Competências ligadas por padrão (sem ganho medido) — `AVALIACAO_FRAGMENTADA.md`.
- Streaming de texto livre, por frase ou janela (vaza o que a retenção pega) — F-ADR-014.
- Texto provisório substituído depois (exibe texto não conferido) — F-ADR-014.
- Tombstone ao apagar tarefa (bloquearia fato igual da F03) — F-ADR-010.
- Extensão do VS Code com lógica própria (duplica a fronteira) — F-ADR-016.
- Recompor só PARES de fragmentos (proposta do Codex): deixa passar metade isolada, ordem invertida e 3 pedaços — F-ADR-017.
- "Cache frio após o boot" como causa dos 112 s (o PC não tinha reiniciado) — `DESEMPENHO.md`.

## 7d. Critérios OBJETIVOS de homologação (por capacidade)
Toda capacidade só é homologada com:
- a suíte isolada verde (0 falhas, 0 rede externa);
- a revisão independente feita;
- os testes dos invariantes dela presentes;
- o "ok" explícito do Gegê registrado em `docs/decisoes/`.

Além disso:
| Capacidade | Exige também |
|---|---|
| Memória F03 | Bob P1 encerrado (CONSOLIDAR ou achados corrigidos); backup testado (`backup_armazem --conferir`) antes do 1º dado real |
| Armazém v4 + Ariadne | Bob P2 encerrado; migração e restauração testadas numa CÓPIA do banco real |
| Pesquisa | Bob P1; links do teste real conferidos; roteiro de uso aprovado |
| Servidor/HUD | Bob P1 + P2 (`mensagem_do_evento`); só 127.0.0.1 |
| Voz | benchmark com avaliação cega do dono; parada < 100 ms; nada pessoal falado (testes); Bob P3 da voz |
| Audição | benchmark (WER, latência na CPU com o Gemma carregado); ativação só explícita; Bob P3 |
| Athena Code | política aprovada; rota autenticada; Bob P3 do Code; teste de injeção ponta a ponta |
| Intuition | 1ª fonte opt-in decidida pelo Gegê; Bob P3 |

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
- Competências: medidas com o Gemma (n = 4 por domínio, 1 repetição): sem ganho e +26% de latência; desligadas. Reavaliar com mais casos antes de adotar.
- Restauração: sem fonte mais nova sobrevivente, o esquecido posterior ao backup volta (o relatório avisa); cópias fora da Athena não são alcançadas.

**Operação Argos / Argos II (detalhes em `docs/argos/ARGOS_II.md`)**
- ARG-24 e ARG-22: corrigidos na Argos II. Pendentes: iniciativa por conexão (C7, F08), painel × política (D7), raiz do Code entre checagens (D2, limitação até a integração), latentes ARG-20/21/26 (impedidos só pelos chamadores).
- Queda de ENERGIA no Windows durante a troca depende do `MOVEFILE_WRITE_THROUGH` (não há fsync de pasta).
- ARG-20 (latente): estado da rodada no objeto `Athena`; seguro enquanto o serviço serializa turnos.
- Antes de integrar voz/audição/Code/iniciativa: ARG-29…33.

**Privacidade de saída (limite conhecido)**
- Corrigido na F12 (F-ADR-017). Limites declarados: partes < 4 ou < 1/3 do valor, sem dígito, separadas por espaço em pedaços curtos, por extenso, codificadas; valores que a sessão não conhece. Falso positivo assumido: token técnico que seja trecho longo de um valor conhecido.
- O modelo pode inventar PERCEPÇÃO ("vi sua cara de estresse") — o verificador não tem a categoria (proposta: `percepcao` no `EXIGE`).
- "salva no Google Drive" cai na captura de memória (resposta honesta, mas sobre outra coisa) — F03.1, mexer só depois do P1.

**Audição**
- O detector por energia é básico (ruído não estacionário, música) → um VAD neural vai ao benchmark.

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
  Nunca em segundo plano dentro de um comando que termina antes: o processo do Codex é encerrado junto.
- **Codex como IMPLEMENTADOR nesta máquina:** `codex --search exec -m gpt-6.2-astra -c model_reasoning_effort="high" --sandbox read-only ...`; o sandbox de escrita não existe no Windows (CLI 0.172), então o Codex entrega arquivos completos e quem coordena aplica com `scripts/colaboracao/aplicar_entrega.py`, testa e devolve números (`docs/colaboracao/RESPONSABILIDADES.md`).
- **Antigravity/Gemini:** não configurado.
- **Copilot:** sem CLI de delegação; só pelo editor.

## 11. Sequência de trabalho (dependências e critérios de encerramento)
| # | Incremento | Depende de | Encerra quando |
|---|---|---|---|
| 1 | **Homologação P1** (Bob, pacote `f6d7270`) + registro `docs/decisoes/011-…` | autorização financeira | veredito CONSOLIDAR, ou achados reproduzidos por teste e corrigidos na branch mais recente; suíte verde; "ok" do Gegê |
| 2 | **Homologação P2** (delta: armazém v4, Ariadne, `canal`, servidor, verificador, backup/restauração, portão) | 1 | idem; depois, 1ª sessão com dados REAIS supervisionada (backup antes) |
| 3 | **Conferência dos links da pesquisa** → pesquisa homologada | o Gegê | links conferidos e registrados em `HOMOLOGACAO_PESQUISA_F02.md` |
| 4 | **Voz F05.0/F05.1**: benchmark → adaptador do motor como `Sintetizador` → ligar ao serviço (ativação explícita) + "parar fala" no WebSocket | decisão do laboratório de voz; 1 | avaliação cega do Gegê; parada < 100 ms; nada pessoal falado (testes); Bob P3 da voz |
| 5 | **HUD definitivo**: ler o manifesto de reações; painel de tarefas; cartões de iniciativa | design aprovado; 1 | arte entra só pelo manifesto; `test_reacoes` + replays em dia |
| 6 | **Athena Code integrado (leitura)**: decisão do pedido de concessão no núcleo → `@ferramenta` com `LeitorGovernado` → pacote de evidências no `[contexto]` | 1; F-ADR-012 aprovada | `test_codigo*` + teste de injeção ponta a ponta; Bob P3 do Code |
| 7 | **F06 memória semântica** (dataset 3C.0, benchmark) | 2 | abstenção e relevância medidas melhores sem perder privacidade/desempenho |
| 8 | **F08 Intuition**: 1ª fonte REAL opt-in (ex.: contagens da Ariadne) ligada ao portão no serviço | 2, 5 | consentimento, silêncio e revogação testados ponta a ponta; Bob P3 |
| 9 | **Competências**: reavaliar com `--repeticoes 3` e casos novos | — | ganho medido E avaliação cega favorável; senão, remover (R64/R65) |
| 10 | **F10 Documentos/multimodal** (arquivos fornecidos, com autorização) | 6 | limites de formato e conteúdo; dado não confiável |
| 11 | **Planejamento futuro, SEM implementação antecipada:** Athena **Home** (escopo explícito, ação física com R44), **Mobile/Continuum** (F11: um serviço canônico, autenticação, revogação, nada público por padrão), **Simbiose** (nome citado pelo Gegê; ainda sem definição no Roadmap Mestre — definir escopo antes de qualquer proposta) e demais expansões (Vision, Time Capsule) | decisão do Gegê por marco | proposta + F-ADR antes de qualquer código |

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
