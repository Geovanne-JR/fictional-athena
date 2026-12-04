# Transição para o Codex — Athena Fênix (estado de 04/12/2026)

Documento de passagem: o Codex deve conseguir continuar daqui **sem reinvestigar** o projeto nem depender da memória de sessões do Claude. Regras gerais: `AGENTS.md`. Roadmap: `docs/fenix/ROADMAP.md`. Estado curto: `docs/fenix/STATUS.md`.

## 1. Branches, commits e árvores de trabalho
Todas as worktrees ficam em `%USERPROFILE%\Projeto_Olimpo\`. **Nada desta rodada foi commitado ou enviado (push)**: os commits exigem aprovação explícita do Gegê (AGENTS.md). Patches reconstruíveis estão em `checkpoints\` (ver §9).

| Branch | Commit (remoto = local) | Worktree | Mudanças NÃO commitadas |
|---|---|---|---|
| `main` | `dc4c8cd` | — | — (nunca mesclar sem o Gegê) |
| `fenix/f01-fundacao` | `73613e0` (fundação homologada) | `fictional-athena` | — |
| `fenix/f02-lab` | `a0a7e6c` | `athena-f02-lab` | correções dos achados menores do Bob + `tests/test_bob_f02_menores.py` + decisão 010 + resultado do teste real (§10 de `PESQUISA_WEB_F02.md`). Também há arquivos P47 não rastreados que pertencem a `fenix/f02-lab-p47` (não misturar). |
| `fenix/f02-lab-p47` | `337e0ae` | — | — (identidade P47, experimental, fora da integração) |
| `fenix/f03-memoria` | `f6ac85a` | `athena-f03-memoria` | F03.2 r2 (fronteira de entrega), F03.3 (esquecer/corrigir), correção da chave derivada F03.1, F-ADR-006, STATUS |
| `fenix/integracao` (**nova, só local**) | criada em `f6ac85a` | `athena-integracao` | tudo da F03 acima + mudanças da F02-lab (merge de 3 vias com base `73613e0`) + testes de interação + `scripts/isolamento/` + este documento |

Ordem sugerida de commit, quando o Gegê autorizar: `fenix/f02-lab` (correções do Bob + teste real) → `fenix/f03-memoria` (F03 r2/F03.3) → `fenix/integracao` (merge + interação). Nunca force push; nunca merge na `main` sem o Gegê.

## 2. Arquitetura atual (o que existe e onde)
- **Núcleo** `athena/nucleo.py` (`Athena._turno`): emite `Evento`s, nunca imprime. Ordem de um turno: Privacy Core aprende proteção → contexto imutável do turno (`privacidade.abrir_turno`, com `PoliticaTurno` do piloto) → manutenção da memória (F03.3) → captura (F03.1) → recuperação (F03.2, se ligada) → busca automática (F02, só sem fato em jogo) → rodadas com o modelo via `_conversar_admitido` → retenção/verificação da saída (`RetencaoDaRodada`, `FontesDoTurno`) → histórico.
- **Privacy Core** `athena/privacidade.py`: reconhecimento/sanitização, `decidir_captura`, `decidir_manutencao`, `selecionar_relevantes`, `bloco_de_fatos`, `recusa_memoria`, `PoliticaTurno`/`Vigencia`/`DiarioDeEfeitos`.
- **Lexicon** `athena/lexico.py` + `athena/recursos/lexico_pt_br.json` (só evidência linguística; nada aqui autoriza).
- **Rede** `athena/rede.py`: única porta de efeito externo `_admitir` (teto por turno, tipo de efeito liberado, vigência); transporte restrito do piloto (`DESTINOS_HTTPS`, `liberar_endereco_de_busca`, `tentativa_https`).
- **Ferramentas** `athena/ferramentas.py`: registro `@ferramenta`, executor com recusa de capacidade não autorizada; piloto `_buscar_piloto` → `_buscar_https` → `_post_restrito` (httpx, sem proxy, sem redirecionamento, IP aprovado, TLS verificado, tetos de bytes e prazo).
- **Resultado** `athena/resultado.py`: `Resultado`/`Desfecho` tipados, Outcome Verifier (`verificar_afirmacoes`, `EXIGE`), `FontesDoTurno` (fontes numeradas só de resultados confirmados).
- **Persistência** `athena/persistencia.py` (`Armazem`, SQLite WAL, F-ADR-002 I1–I8): `gravar_fato`, `esquecer_fato`, `corrigir_fato`, `entregar_relevantes`, `admitir_entrega`/`AdmissaoDeEntrega`, tombstones HMAC, obrigação de limpeza física.
- **Memória curta** `athena/memoria.py` (`MemoriaCurta`): marca `_fatos` = pares (id, digest) nas mensagens derivadas; `redigir_derivadas`, `para_modelo(sem_derivadas)`.
- **Personalidade v04.2**: `config/persona_v042.md` + diretivas em `athena/prompt.py`/`athena/estado.py` (`personalidade = "v042"` na config de laboratório).

## 3. Decisões vigentes
| Decisão | Estado |
|---|---|
| 001–010 (`docs/decisoes/`) | vigentes; 009 = Bob F01 (CONSOLIDAR); 010 = Bob F02 (CORRIGIR → condições resolvidas, teste real feito) |
| F-ADR-002 persistência canônica | **aprovada pelo Gegê** |
| F-ADR-001/003/004/005/006 | propostas (usadas no código, ratificação pendente) |
| F03.2 "entrega = despacho" (F-ADR-006 §F03.2 r2) | **pendente do Gegê**; Codex aprovou sob essa definição; por isso `memoria_recuperacao` NÃO é lido da config |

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
| Configuração nunca contorna gate | `config.carregar` (recuperação fixa em False; capacidades fora do 1º recorte descartadas) | `test_integracao_f02_f03`, `test_memoria_recuperacao` |

## 5. Funcionalidades
- **Homologadas:** fundação F01.1/F01.2 (até r4) — `73613e0`.
- **Experimentais, desligadas por padrão:** personalidade v04.2 (laboratório); piloto de pesquisa web (teste real feito em 04/12, dentro do roteiro; `ativas = false`, `rede_real = false` no arquivo versionado); F03.1 captura (`[memoria] captura`); F03.2 recuperação (só por código/teste); F03.3 esquecer/corrigir e F03.4 Recall/Explain (com a captura).
- **Não integrada:** identidade P47 (`fenix/f02-lab-p47`).

## 6. Bloqueadores e decisões do Gegê (nenhum bloqueador técnico reproduzível aberto)
1. Ratificar "entrega = despacho" para ligar a F03.2 pela config.
2. Autorizar commits/push das três árvores (§1).
3. Homologar (ou não) a pesquisa real fora do laboratório, depois de abrir os links do §10 de `PESQUISA_WEB_F02.md`.
4. Auditoria do Bob do pacote F03 (`checkpoints/auditoria-f03-memoria/`, preparada, não executada; custo estimado 0,2–0,5 Bobcoin) antes de qualquer dado real.

## 7. Testes e comandos de validação
- Suíte isolada (Windows, rede externa bloqueada e contada): `powershell -ExecutionPolicy Bypass -File scripts\isolamento\suite_isolada.ps1` na raiz (aceita `-Py <python>` e `-Alvos @("tests/x.py")`). Aceite: N passed, 0 failed, `tentativas de rede externa: 0`.
- O venv que roda todas as árvores hoje: `%USERPROFILE%\Projeto_Olimpo\fictional-athena\.venv\Scripts\python.exe`.
- Contagens de 04/12: fundação 838 · `fenix/f02-lab` 1158 · `fenix/f03-memoria` 1014 · `fenix/integracao` **1383** (0 falhas, 0 rede externa).
- Mutação rápida para conferir que um teste enxerga a regra: remover a condição, rodar o arquivo, ver falhar, restaurar (feito para `not com_fatos` e para o filtro de `_fatos` nas fontes).

## 8. Riscos residuais aceitos (não reabrir sem fato novo)
- "Entrega = despacho": o Ollama pode incorporar um pedido já despachado depois de um esquecimento; o cache KV interno do Ollama não é controlado. Esquecimento durante despacho lento (> 10 s) FALHA (nunca confirma falso).
- Fala do próprio usuário no histórico não é redigida após esquecer.
- Piloto: DNS do sistema + CA comprometidos juntos ficam fora do alcance; marcação do DuckDuckGo pode mudar (vira `INDISPONIVEL`).
- Teste real: retenção excessiva de domínio de EXEMPLO em explicação técnica; "próximo feriado" não aciona busca automática.
- Intermitência conhecida da F01.2 (`test_primeira_inicializacao_concorrente`, mitigada na r5).

## 9. Checkpoints
`%USERPROFILE%\Projeto_Olimpo\checkpoints\` (fora do git, `SHA256SUMS` conferível com `sha256sum -c SHA256SUMS`). Cada árvore tem um patch a partir do seu commit; aplicar com `git apply` sobre um checkout limpo do commit indicado reproduz a árvore. Revisões do Codex e pareceres do Bob ficam em `revisoes-codex/`, `revisoes-bob/` e `auditoria-*`.

## 10. Coordenação de agentes (proposta para o AGENTS.md — aplicar só com o "ok" do Gegê)
- Com o Claude fora, o **Codex passa a coordenar** (arquitetura + integração), mantendo: tarefa com escopo, testes antes de concluir, decisões estruturais registradas em `docs/decisoes/`, nenhum commit/push sem o Gegê.
- Revisão independente continua obrigatória para mudanças em rede, memória ou política: usar o Bob (pago, só com o Gegê) ou o Antigravity/Gemini em modo `plan`; o revisor não pode ser quem implementou.
- Delegação do Codex a partir de outro agente no Windows: o sandbox somente leitura não lia arquivos do repositório; o material ia embutido por stdin (`codex exec --sandbox read-only ... - < entrada.txt`). Trabalhando direto na worktree, conferir se `workspace-write` lê e escreve normalmente antes de confiar.
- Copilot: sem CLI de delegação funcional nesta máquina; usar só pelo editor, para tarefas auxiliares.

## 11. Próxima tarefa executável
F03.4 (Recall/Explain) foi **concluída nesta rodada** (Codex r3 APROVAR). O código da F03 está completo; o marco F03 só fecha com as decisões do Gegê (§6: ratificar a F03.2, auditoria do Bob, commits).

Tarefas independentes, em ordem (nenhuma exige dado real nem rede):
1. ~~Atualizar o pacote de auditoria da F03~~ — **feito em 04/12**: `checkpoints/auditoria-f03-memoria/03-auditoria-memoria-73613e0-para-integracao-2026-12-04.patch` (~230 KB, só memória) + `LEIA.md`. Falta só a execução do Bob, que exige o Gegê.
2. **Achados do teste real da pesquisa** (§10 de `PESQUISA_WEB_F02.md`): (a) domínio de EXEMPLO em explicação técnica é retido como fonte — reduzir só quando não houver atribuição ("segundo", "de acordo com"…) e o domínio for reservado/exemplo (RFC 2606: `example.*`, `*.test`, `*.invalid`) ou estiver em código inline; (b) "próximo feriado" não aciona `pede_atualidade` — acrescentar ao léxico de atualidade com teste. Critério: teste que reproduz cada caso antes da correção; suíte isolada 0 falhas.
3. **F04.0 — protótipo visual com eventos sintéticos** (o Roadmap permite em paralelo): HUD desacoplado consumindo os `Evento`s do núcleo por uma fila local, sem dados pessoais, 3–5 expressões. Antes de codar: proposta de arquitetura revisada por outro agente.
