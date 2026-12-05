# Transição para o Codex — Athena Fênix (estado do Claude, atualizado em 05/12/2026)

Documento de passagem: o Codex deve conseguir continuar daqui **sem reinvestigar** o projeto nem depender da memória de sessões do Claude. Regras gerais: `AGENTS.md`. Roadmap: `docs/fenix/ROADMAP.md`. Estado curto: `docs/fenix/STATUS.md`.

## 1. Branches, commits e árvores de trabalho
Worktrees em `%USERPROFILE%\Projeto_Olimpo\`. **Commits e pushes de 04/12 autorizados pelo Gegê**; hashes remotos conferidos com `git ls-remote`. Nunca merge na `main`, nunca force push.

| Branch | Commit | Worktree | Conteúdo | Status |
|---|---|---|---|---|
| `main` | `dc4c8cd` | — | base antiga | intocada |
| `fenix/f01-fundacao` | `73613e0` | `fictional-athena` | F01.1 + F01.2 r4 | **homologada** |
| `fenix/f02-lab` | `4af16d5` | `athena-f02-lab` | v04.2 + piloto de pesquisa + menores do Bob + teste real | experimental (há arquivos P47 NÃO rastreados nessa worktree: pertencem a `fenix/f02-lab-p47`) |
| `fenix/f02-lab-p47` | `337e0ae` | — | identidade P47 | experimental, fora da integração |
| `fenix/f03-memoria` | `942fe8d` | `athena-f03-memoria` | F01.2 r5 + F03.1–F03.3 | experimental |
| `fenix/integracao` | `64ac0a2` | — | merge `3556056` (f02-lab + f03) + F03.4 + encerramento F02/F03 + ratificação F03.2 | experimental; código idêntico a `3556056` (o `64ac0a2` só acrescenta documentação), validado com 1423; a auditoria passou para `f04-hud` |
| `fenix/f04-hud` | `f6d7270` (+ documentação `6b5d055` + correção do acervo do HUD `ac84faa`) | `athena-integracao` | integração + F04.0 + F04.1 (HUD ligado ao servidor) + investigação F05 | experimental; **árvore da auditoria consolidada = `f6d7270`** (não mexer) |
| `fenix/f05-voz` | `5bf8a30` | `athena-f05-voz` | a partir de `ac84faa`: arquitetura experimental da voz (F05.0-arq), contrato de reações, benchmark preparado, desempenho | experimental (código de voz NÃO ligado ao servidor/terminal) |

| `fenix/f07-ariadne` | ver `git log -1 fenix/f07-ariadne` | `athena-f07-ariadne` | a partir de `5bf8a30`: Ariadne (tarefas), autoconhecimento, iniciativa por tarefas, investigação da carga a frio | experimental, desligado por padrão; **toca o armazém (esquema v4)** |

Dependência: `f01-fundacao` → (`f02-lab`, `f03-memoria`) → `integracao` → `f04-hud` → `f05-voz` → `f07-ariadne`. Tudo depois de `f6d7270` está listado em `docs/fenix/DIFERENCIAIS_HOMOLOGACAO.md`.

## 2. Arquitetura atual (o que existe e onde)
- **Núcleo** `athena/nucleo.py` (`Athena._turno`): emite `Evento`s, nunca imprime. Ordem de um turno: Privacy Core aprende proteção → contexto imutável do turno (`privacidade.abrir_turno`, com `PoliticaTurno` do piloto) → manutenção da memória (F03.3) → captura (F03.1) → recuperação (F03.2, se ligada) → busca automática (F02, só sem fato em jogo) → rodadas com o modelo via `_conversar_admitido` → retenção/verificação da saída (`RetencaoDaRodada`, `FontesDoTurno`) → histórico.
- **Privacy Core** `athena/privacidade.py`: reconhecimento/sanitização, `decidir_captura`, `decidir_manutencao`, `selecionar_relevantes`, `bloco_de_fatos`, `recusa_memoria`, `PoliticaTurno`/`Vigencia`/`DiarioDeEfeitos`.
- **Lexicon** `athena/lexico.py` + `athena/recursos/lexico_pt_br.json` (só evidência linguística; nada aqui autoriza).
- **Rede** `athena/rede.py`: única porta de efeito externo `_admitir` (teto por turno, tipo de efeito liberado, vigência); transporte restrito do piloto (`DESTINOS_HTTPS`, `liberar_endereco_de_busca`, `tentativa_https`).
- **Ferramentas** `athena/ferramentas.py`: registro `@ferramenta`, executor com recusa de capacidade não autorizada; piloto `_buscar_piloto` → `_buscar_https` → `_post_restrito` (httpx, sem proxy, sem redirecionamento, IP aprovado, TLS verificado, tetos de bytes e prazo).
- **Resultado** `athena/resultado.py`: `Resultado`/`Desfecho` tipados, Outcome Verifier (`verificar_afirmacoes`, `EXIGE`), `FontesDoTurno` (fontes numeradas só de resultados confirmados).
- **Persistência** `athena/persistencia.py` (`Armazem`, SQLite WAL, F-ADR-002 I1–I8): `gravar_fato`, `esquecer_fato`, `corrigir_fato`, `entregar_relevantes`, `admitir_entrega`/`AdmissaoDeEntrega`, tombstones HMAC, obrigação de limpeza física.
- **Memória curta** `athena/memoria.py` (`MemoriaCurta`): marca `_fatos` = pares (id, digest) nas mensagens derivadas; `redigir_derivadas`, `para_modelo(sem_derivadas)`.
- **Voz (F05, experimental)** `athena/voz.py`: `Voz` (fila limitada, um consumidor, geração/cancelamento, avisos ordenados em thread própria), `AdaptadorDeFala` (lista de permissão por `Evento.canal`), `preparar_fala` (só remove), `SintetizadorSimulado`/`SintetizadorDeTons`, `ReprodutorSimulado`/`ReprodutorWindows` (winsound). Não ligada ao servidor/terminal.
- **Reações (F04/F05, experimental)** `athena/reacoes.py` + `athena/recursos/reacoes_manifesto.json` + `docs/fenix/CONTRATO_REACOES.md`: IDs estáveis, `Diretor` (prioridade, pulsos, ponte de fala), manifesto com caminhos validados. A projeção (`presenca.py`) ganhou `fala`/`fala_desfecho`/`fala_motivo`.
- **Ariadne (F07, experimental)** `athena/ariadne.py`: `decidir_tarefa` (gramática da mensagem inteira; relato, pergunta, misto, condicional e embutido são reconhecidos e recusados com motivo) + `Tarefas` (extensão do `Armazem`: tabelas `tarefas`, `tarefa_campos`, `recibos` no esquema v4). Núcleo: `_tarefa` antes da memória, eventos `operacao` + `desfecho` + texto canal `memoria`.
- **Autoconhecimento** `athena/autoconhecimento.py`: `inventario`, `pergunta_de_capacidade`, `responder`, `fases_de_operacao`.
- **Iniciativa (F08 v0, prova de conceito)** `athena/iniciativa.py`: `PortaoDeIniciativa` (admitir → proxima → apresentar como barreira; vigente/dispensar/agora_nao/pare), `Contexto.do_quadro`. Só sinais sintéticos; F-ADR-009.
- **Personalidade v04.2**: `config/persona_v042.md` + diretivas em `athena/prompt.py`/`athena/estado.py` (`personalidade = "v042"` na config de laboratório).

## 3. Decisões vigentes
| Decisão | Estado |
|---|---|
| 001–010 (`docs/decisoes/`) | vigentes; 009 = Bob F01 (CONSOLIDAR); 010 = Bob F02 (CORRIGIR → condições resolvidas, teste real feito) |
| F-ADR-002 persistência canônica | **aprovada pelo Gegê** |
| F-ADR-001/003/004/005 e F-ADR-006 (captura, recuperação, manutenção, Recall) | propostas usadas no código; a ratificação formal do conjunto vem com a auditoria consolidada (o ponto "entrega = despacho" da F-ADR-006 JÁ foi ratificado em 04/12) |
| F03.2 "entrega = despacho" (F-ADR-006) | **ratificada pelo Gegê em 04/12**, com condições conferidas uma a uma; a config lê `[memoria] recuperacao` (só `true`) |
| F-ADR-007 HUD/presença (F04.0/F04.1) | proposta; projeção em Python por conexão, apresentação só desenha; presença por assinatura; sessão/turno reservados sob a trava |
| F-ADR-008 voz e reações (F05.0-arq) | proposta (Claude × Codex comparados; revisão do Codex com achados corrigidos e 1 rejeitado com prova, 1 adiado) |
| F-ADR-010 Ariadne + autoconhecimento | proposta (Claude × Codex comparados; revisão diferencial com 2 bloqueadores corrigidos) |
| F-ADR-009 portão de iniciativa + contratos de Ariadne e autoconhecimento | proposta (Claude × Codex comparados; escolhas do Codex adotadas na maioria) |
| F03.2 fases da entrega | documentadas no F-ADR-006 (ordenação, montagem, envio, recebimento, 1º sinal, indeterminada); só eventos do RECEPTOR soltam a admissão |

## 4. Invariantes e quem os garante
| Invariante | Componente responsável | Teste que prova |
|---|---|---|
| Nenhum efeito externo sem turno vigente, diário e tipo liberado; teto por turno | `rede._admitir` + `Vigencia.iniciar_tentativa` | `test_piloto_pesquisa`, `test_f011_r3/r4`, `test_bob_f02_menores` |
| Piloto só fala com `html.duckduckgo.com:443` no IP resolvido pelo portão, TLS verificado, sem proxy/redirecionamento | `rede.DESTINOS_HTTPS`, `ferramentas._post_restrito` | `test_transporte_restrito` |
| Nada anotado sem pedido explícito e atual; sem tema sensível/dado protegido | `privacidade.decidir_captura` + `Armazem._classificar` | `test_memoria_captura` |
| Confirmação ("Anotado", "Esqueci", "Corrigido") só pelo `Resultado` ou por evidência DESTA operação | `Athena._capturar`/`_manter` | `test_memoria_captura`, `test_memoria_manutencao` |
| Esquecimento confirmado antes do despacho → fato não vai ao modelo; esquecimento durante o despacho espera o 1º sinal; nada é "revogado" retroativamente | `Armazem.admitir_entrega` (`BEGIN IMMEDIATE`) + `Athena._conversar_admitido` | `test_memoria_entrega` (E1–E6 + revisão) |
| Esquecido não volta (tombstone HMAC), inclusive por correção | `Armazem.gravar`/`corrigir_fato` | `test_memoria_manutencao`, `test_persistencia*` |
| Turno com fato em jogo: sem ferramentas, sem busca, chamadas do modelo descartadas; fato nunca vira consulta | `Athena._turno` (`com_fatos`, `ferramentas_turno`) | `test_memoria_entrega`, `test_integracao_f02_f03` |
| Derivada de fato não vira origem de fonte nem consulta de busca | `_turno` (`FontesDoTurno` sem `_fatos`; `ultimas_respostas(sem_derivadas=True)`) | `test_integracao_f02_f03` |
| Consulta à memória (F03.4) só com pedido explícito; publicada sob a transação; valores fora do histórico/diário; Explain exato | `privacidade.decidir_consulta_memoria`, `Armazem.ler_memoria`, `Athena._consultar_memoria` | `test_memoria_consulta` |
| Interrupção nunca deixa `BEGIN IMMEDIATE` aberto | `AdmissaoDeEntrega.liberar`, `Athena._encerrar_transacao_orfa` | `test_memoria_entrega`, `test_memoria_consulta` |
| HUD só mostra o que o núcleo confirmou; quadro sem texto da conversa, valores de memória ou argumentos; turno/seq validados; sem rede/dispositivos | `athena/presenca.py` (projeção), `athena/web/hud.js` (só desenho) | `test_presenca_hud` |
| Voz só fala texto aprovado com `canal="resposta"` do turno atual; rodapé/memória/derivada de fato nunca (frase fixa); novo turno/interrupção/silêncio/queda invalidam a geração; falha no meio descarta o resto; "falando" só com o reprodutor | `athena/voz.py` (`Voz`, `AdaptadorDeFala`), `Evento.canal` no núcleo | `test_voz`, `test_voz_adaptador`, `test_voz_revisao` |
| Reação só por evidência (anúncio de ferramenta não celebra); prioridade erro > áudio > pulso > fase > intenção > neutra; manifesto não sai da raiz | `athena/reacoes.py` | `test_reacoes`, `test_voz_revisao` |
| Iniciativa: sem consentimento vigente nada entra; revogação limpa fila e tela; silêncio/horário quieto/contexto valem para qualquer prioridade; cota contada na apresentação, que revalida tudo | `athena/iniciativa.py` | `test_iniciativa` (+ mutações) |
| Tarefa só muda por pedido explícito e inequívoco (relato, pergunta, misto, condicional → recusa com motivo); mesmo armazém e proteção da F03; valores fora do modelo, da voz, do histórico e do diário; confirmação só com `Resultado` + evidência `tarefa`; confirmação perdida conferida por recibo | `athena/ariadne.py`, `nucleo._tarefa`, `resultado.EXIGE["tarefa"]` | `test_ariadne`, `test_f07_revisao`, `test_integracao_f07` (+ mutações) |
| Autoconhecimento não promete: eixos independentes; "desconhecida" nunca vira "disponível" | `athena/autoconhecimento.py` | `test_autoconhecimento`, `test_f07_revisao` |
| Configuração nunca contorna gate | `config.carregar` (recuperação só com `[memoria] recuperacao = true` booleano; configs versionadas com a memória desligada; capacidades fora do 1º recorte descartadas) | `test_integracao_f02_f03`, `test_memoria_recuperacao` |

## 5. Funcionalidades
- **Homologadas:** fundação F01.1/F01.2 (até r4) — `73613e0`.
- **Experimentais, desligadas por padrão:** personalidade v04.2 (laboratório); piloto de pesquisa web (teste real feito em 04/12, dentro do roteiro; `ativas = false`, `rede_real = false` no arquivo versionado); F03.1 captura (`[memoria] captura`); F03.2 recuperação (só com `recuperacao = true` explícito numa config local, nunca nas versionadas); F03.3 esquecer/corrigir e F03.4 Recall/Explain (com a captura).
- **Não integrada:** identidade P47 (`fenix/f02-lab-p47`).

## 6. Bloqueadores e decisões do Gegê (nenhum bloqueador técnico reproduzível aberto)
1. **Auditoria do Bob CONSOLIDADA** (`checkpoints/auditoria-consolidada/`, árvore `f6d7270`: memória F03 + pesquisa pós-auditoria + servidor/HUD F04.1; ~0,3–0,6 Bobcoin; exige AUTORIZO + chave). Antes dela: nenhum dado real na memória e HUD só no laboratório. Substitui `auditoria-f03-final/`.
2. Conferir os links do teste real (`docs/fenix/HOMOLOGACAO_PESQUISA_F02.md`) para homologar a pesquisa.
3. Avaliar o protótipo do HUD (direção visual provisória: roxo/lilás/dourado; o SVG NÃO é a identidade definitiva — o acervo original entra pelo botão "acervo local").
4. Autorizar (ou não) os downloads do benchmark de voz (`docs/fenix/INVESTIGACAO_VOZ_F05.md` §7): Kokoro ~328 MB + espeak-ng; Qwen3-TTS 1.7B VoiceDesign ~4,5 GB em ambiente Python separado. Tudo gratuito; nada baixado ainda.
5. Aplicar (ou não) a proposta do §10 ao AGENTS.md.
6. Aprovar o design definitivo do HUD antes de ligar o manifesto de reações a ele (`docs/fenix/CONTRATO_REACOES.md` §5).
7. Rodar o experimento decisivo da carga a frio depois de horas sem usar a Athena: `python scripts/desempenho/investigar_carga_fria.py --ler-antes --rodadas 2` (`docs/fenix/DESEMPENHO.md`).
8. Autorizar (com custo) a auditoria do Bob sobre os diferenciais que tocam o armazém (`fenix/f07-ariadne`, esquema v4), quando quiser homologar a Ariadne (`docs/fenix/DIFERENCIAIS_HOMOLOGACAO.md`).

## 7. Testes e comandos de validação
- Suíte isolada (Windows, rede externa bloqueada e contada): `powershell -ExecutionPolicy Bypass -File scripts\isolamento\suite_isolada.ps1` na raiz (aceita `-Py <python>` e `-Alvos @("tests/x.py")`). Aceite: N passed, 0 failed, `tentativas de rede externa: 0`.
- O venv que roda todas as árvores hoje: `%USERPROFILE%\Projeto_Olimpo\fictional-athena\.venv\Scripts\python.exe`.
- Contagens: fundação 838 · `fenix/f02-lab` 1158 · `fenix/f03-memoria` 1014 · `fenix/integracao` (`3556056`) 1423 · `fenix/f04-hud` (`f6d7270`) **1484** · `fenix/f05-voz` `5bf8a30` 1664 · `fenix/f07-ariadne` (05/12) **1785** (0 falhas, 0 rede externa).
- Demonstração da voz (bipes, sem modelo): `python experimentos/f05_voz/demo_voz.py` (`--mudo` sem som). Ensaio do benchmark: `python experimentos/f05_voz/benchmark/medir_tts.py --motor tons --limite 12`.
- Vários alvos: `& scripts\isolamento\suite_isolada.ps1 -Py <python> -Alvos @("tests/a.py","tests/b.py")` (array do PowerShell; com vírgula numa string só, o pytest não acha os arquivos).
- Replays do HUD: `python experimentos/f04_hud/gerar_replays.py` (um teste falha se o arquivo versionado estiver defasado).
- Mutação rápida para conferir que um teste enxerga a regra: remover a condição, rodar o arquivo, ver falhar, restaurar (feito para `not com_fatos` e para o filtro de `_fatos` nas fontes).

- Desempenho: `python scripts/desempenho/medir_desempenho.py [--gemma]`; resultados e gargalos em `docs/fenix/DESEMPENHO.md` (05/12).

## 8. Riscos residuais aceitos (não reabrir sem fato novo)
- "Entrega = despacho": o Ollama pode incorporar um pedido já despachado depois de um esquecimento; o cache KV interno do Ollama não é controlado. Esquecimento durante despacho lento (> 10 s) FALHA (nunca confirma falso).
- Fala do próprio usuário no histórico não é redigida após esquecer.
- Piloto: DNS do sistema + CA comprometidos juntos ficam fora do alcance; marcação do DuckDuckGo pode mudar (vira `INDISPONIVEL`).
- Teste real: retenção excessiva de domínio de EXEMPLO em explicação técnica; "próximo feriado" não aciona busca automática.
- Intermitência conhecida da F01.2 (`test_primeira_inicializacao_concorrente`, mitigada na r5).

## 9. Checkpoints
`%USERPROFILE%\Projeto_Olimpo\checkpoints\` (fora do git, `SHA256SUMS` conferível com `sha256sum -c SHA256SUMS`). Cada árvore tem um patch a partir do seu commit; aplicar com `git apply` sobre um checkout limpo do commit indicado reproduz a árvore. Revisões do Codex e pareceres do Bob ficam em `revisoes-codex/`, `revisoes-bob/` e `auditoria-*`.

## 10. Coordenação de agentes
**Vigência:** o Gegê transferiu a coordenação ao Codex em 04/12/2026 ("Prepare o Codex para assumir integralmente suas responsabilidades"). Até o `AGENTS.md` ser atualizado (texto pronto em `docs/fenix/PROPOSTA_AGENTS_CODEX.md`, aplicar com o "ok" do Gegê), vale esta leitura: onde o `AGENTS.md` diz "revisão do Claude", leia "revisão de um agente que não implementou a mudança"; onde diz "Claude desenha e integra", leia "Codex". **A auditoria do Bob continua obrigatória** para entregas que toquem rede, segredos, servidor ou ferramentas do sistema — nenhum outro revisor a substitui; os demais revisores complementam.
- Com o Claude fora, o **Codex passa a coordenar** (arquitetura + integração), mantendo: tarefa com escopo, testes antes de concluir, decisões estruturais registradas em `docs/decisoes/`, nenhum commit/push sem o Gegê.
- Revisão independente continua obrigatória para mudanças em rede, memória ou política: usar o Bob (pago, só com o Gegê) ou o Antigravity/Gemini em modo `plan`; o revisor não pode ser quem implementou.
- Delegação do Codex a partir de outro agente no Windows: o sandbox somente leitura não lia arquivos do repositório; o material ia embutido por stdin (`codex exec --sandbox read-only ... - < entrada.txt`). Trabalhando direto na worktree, conferir se `workspace-write` lê e escreve normalmente antes de confiar.
- Copilot: sem CLI de delegação funcional nesta máquina; usar só pelo editor, para tarefas auxiliares.

## 11. Próxima tarefa executável
F04.1 foi **concluída** (Codex r3 APROVAR COM RESSALVAS; ressalva corrigida e testada). Tarefas independentes, em ordem:
1. **Quando o Gegê rodar o Bob:** registrar `docs/decisoes/011-auditoria-bob-consolidada.md` (custo, parecer integral no checkpoint) e TRIAR cada achado contra o código antes de aceitar (AGENTS.md). Achado aceito → teste que reproduz → correção → suíte isolada → commit na branch de desenvolvimento.
2. **F05.0 — benchmark de voz** (só com autorização dos downloads): instalar o motor autorizado fora do repositório (`%USERPROFILE%\.athena-voz\`), rodar `experimentos/f05_voz/benchmark/medir_tts.py` com `--modelo-dir`, medir também com o Gemma carregado, entregar os WAVs embaralhados ao Gegê para a avaliação cega. Escrever o adaptador do motor escolhido como um `Sintetizador` (o controle `athena/voz.py` não muda); para o Kokoro, juntar frases curtas em trechos de ~100–200 tokens.
2b. **F05.1 — ligar a voz ao serviço** (DEPOIS da auditoria do servidor): o serviço cria a `Voz` (desligada por padrão; ativação explícita por conexão), alimenta o `AdaptadorDeFala` com as mesmas mensagens que alimentam a `Projecao` (inclusive `canal`, que o servidor ainda não repassa ao cliente) e publica `EstadoVoz.mensagem()` na projeção; botão de parar/silenciar no HUD.
2b'. **F07 → próximos passos:** Bob sobre `ae4aff4`+correções (toca o armazém) antes de homologar; depois, ligar ao HUD (lista de tarefas como painel) e o produtor `sinais_de_tarefas` ao portão no serviço. Fora desta fatia: recorrência, lembrete por relógio, notificação externa.
2c. **F08 v0 → integração (DEPOIS de F05/F06 e da auditoria do servidor):** o serviço cria um `PortaoDeIniciativa` por usuário, alimenta o `Contexto` com a presença da conexão (revisão = contador de quadros), mostra o cartão no HUD (Dispensar / Agora não / Pare) e chama `apresentar()` no ponto de renderização. A primeira fonte real precisa de decisão do Gegê (opt-in explícito) e de auditoria.
3. **F04.2 (opcional, sem dependência nova):** ícone de bandeja/atalho para abrir `/hud` numa janela pequena do navegador ("modo app"); janela sobreposta a jogos só depois de testes de foco por SO.

## 12. Manual de coordenação para o Codex (assumindo integralmente)
**Estado reproduzível.** O commit final de documentação do Claude é o HEAD de `fenix/f04-hud` (`git log -1 fenix/f04-hud`); o código validado é o de `f6d7270` (1484). A worktree `athena-f02-lab` tem 4 arquivos NÃO rastreados que pertencem à branch `fenix/f02-lab-p47` (não commitar na f02-lab): `config/athena_lab_v042_p47.toml`, `config/persona_v042_p47.md`, `docs/fenix/PERSONALIDADE_P47.md`, `tests/test_persona_p47.py`. Primeira conferência: `git status --short --branch`, `git log -2 --oneline`, `git worktree list`, `git ls-remote origin "refs/heads/fenix/*"`, `sha256sum -c SHA256SUMS` em `checkpoints/`.
**Ambiente.** Python 3.11+; o venv que roda todas as árvores está em `fictional-athena\.venv`. Se faltar: `py -3.11 -m venv .venv` e `.venv\Scripts\pip install -e ".[dev]"` na raiz da árvore (dependências em `pyproject.toml`). A suíte precisa gravar no TEMP: rode-a com permissão de escrita (não em `--sandbox read-only`). Ollama só para testes ao vivo (`127.0.0.1:11434`, modelo `gemma4:12b-it-qat`).
**Auditoria do Bob.** O script grava o parecer em `checkpoints/auditoria-consolidada/parecer-consolidado-<data-hora>.json` (+ `.stderr.log`) e mostra o custo (`stats.session_costs`). Encerramento: veredito CONSOLIDAR, ou cada achado bloqueador/importante reproduzido por teste e corrigido (rejeitados com motivo) e a suíte isolada verde. Registro e correções na branch de desenvolvimento mais recente (`fenix/f04-hud` ou a que vier depois), em `docs/decisoes/011-auditoria-bob-consolidada.md`.
**Promoção (experimental → homologado).** Só o Gegê homologa. Condições: auditoria do Bob encerrada como acima + "ok" explícito do Gegê → registrar a decisão em `docs/decisoes/`, marcar "homologada" no STATUS e, só então, uma config versionada pode ligar a capacidade para dados reais supervisionados. A pesquisa ainda exige a conferência dos links (`HOMOLOGACAO_PESQUISA_F02.md`).
**Público × privado.** O repositório é PÚBLICO: só o resumo técnico (STATUS, decisões, este documento). Detalhes operacionais e de segurança ficam no dossiê privado, fora do git (`%USERPROFILE%\Projeto_Olimpo\transferencia-2026-11-27\` e `checkpoints\`).
**Revisores disponíveis.** Bob: `bob run --mode ask ...` pelos scripts dos pacotes (só com o Gegê). Antigravity/Gemini: modo `plan` (somente leitura) — o comando não foi configurado nesta máquina; conferir a instalação antes de depender dele. Codex em outra instância: `codex exec --sandbox read-only --skip-git-repo-check --ephemeral -C <pasta> -o <parecer.md> - < <entrada.txt>` com o material embutido.

**Arquitetura e implementação.** Antes de codar uma fatia: (1) escrever os invariantes e quem garante cada um; (2) se a mudança for estrutural, escrever a proposta ANTES de pedir uma alternativa independente (revisor diferente de quem implementa) e registrar a comparação em `docs/decisoes/propostas/F-ADR-*.md`; (3) critério objetivo de encerramento. Nunca mudar decisão registrada sem o Gegê.
**Revisores.** Revisor ≠ autor. Mudanças em rede, servidor, memória, política ou segredos → revisão independente obrigatória (Bob: só com o Gegê, pago; Antigravity/Gemini em modo `plan`; outra instância do Codex em `--sandbox read-only` com o diff embutido por stdin). Cada achado: reproduzir com teste antes de aceitar; rejeitados registrados com motivo. Evitar ciclos: depois de APROVAR COM RESSALVAS, corrigir a ressalva com teste e seguir.
**Branches.** Uma branch por marco, a partir da anterior (`f01-fundacao` → `f02-lab`/`f03-memoria` → `integracao` → `f04-hud` → próxima). Merge entre branches de desenvolvimento como merge de verdade (dois pais). Commits/pushes só nas branches `fenix/*` e só com a autorização vigente do Gegê; conferir `git ls-remote` depois. **Nunca** merge na `main`, force push ou reescrita de histórico publicado.
**Testes isolados.** `scripts/isolamento/suite_isolada.ps1` (TEMP dedicado, sem perfil/.env, rede externa bloqueada e contada). Durante a implementação: só os arquivos de teste afetados; antes de cada commit: suíte inteira. Aceite: N passed, 0 failed, `tentativas de rede externa: 0`. Mutação rápida para provar que um teste enxerga a regra (remover a condição → ver falhar → restaurar).
**Checkpoints.** `%USERPROFILE%\Projeto_Olimpo\checkpoints\` (fora do git): patch por estado não commitado ou pacote de auditoria, revisões em `revisoes-codex/`, pareceres em `revisoes-bob/`/`auditoria-*`; sempre atualizar `SHA256SUMS` e conferir com `sha256sum -c SHA256SUMS`. Antes de publicar: varrer o diff por dados privados (nome de usuário do Windows, e-mail, chaves `sk-`/`tvly-`, chaves privadas) — o repositório é PÚBLICO.
**Limites de segurança (inegociáveis).** Sem dados reais na memória até a homologação; pesquisa real só pelo roteiro e com o "ok" do Gegê; servidor só em 127.0.0.1; nada de microfone/câmera/tela/automação sem marco aprovado; nenhuma dependência pesada nem serviço pago sem autorização; `BOB_API_KEY` só no processo do Bob; configs versionadas sempre com capacidades experimentais desligadas.
**Manter este documento** a cada incremento (branches/commits, decisões, invariantes, contagens, próxima tarefa).
