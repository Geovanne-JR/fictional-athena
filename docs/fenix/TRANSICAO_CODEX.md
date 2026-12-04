# Transição para o Codex — Athena Fênix (estado de 04/12/2026)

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
| `fenix/integracao` | `64ac0a2` | — | merge `3556056` (f02-lab + f03) + F03.4 + encerramento F02/F03 + ratificação F03.2 | experimental; **árvore da auditoria da F03** |
| `fenix/f04-hud` | (último commit desta branch) | `athena-integracao` | integração + F04.0 HUD | experimental |

Dependência: `f01-fundacao` → (`f02-lab`, `f03-memoria`) → `integracao` → `f04-hud`.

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
| F03.2 "entrega = despacho" (F-ADR-006) | **ratificada pelo Gegê em 04/12**, com condições conferidas uma a uma; a config lê `[memoria] recuperacao` (só `true`) |
| F-ADR-007 HUD/presença (F04.0) | proposta; projeção em Python, apresentação só desenha; contrato aditivo (`fontes`, `operacao`) |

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
| Configuração nunca contorna gate | `config.carregar` (recuperação fixa em False; capacidades fora do 1º recorte descartadas) | `test_integracao_f02_f03`, `test_memoria_recuperacao` |

## 5. Funcionalidades
- **Homologadas:** fundação F01.1/F01.2 (até r4) — `73613e0`.
- **Experimentais, desligadas por padrão:** personalidade v04.2 (laboratório); piloto de pesquisa web (teste real feito em 04/12, dentro do roteiro; `ativas = false`, `rede_real = false` no arquivo versionado); F03.1 captura (`[memoria] captura`); F03.2 recuperação (só por código/teste); F03.3 esquecer/corrigir e F03.4 Recall/Explain (com a captura).
- **Não integrada:** identidade P47 (`fenix/f02-lab-p47`).

## 6. Bloqueadores e decisões do Gegê (nenhum bloqueador técnico reproduzível aberto)
1. Conferir os links do teste real (`docs/fenix/HOMOLOGACAO_PESQUISA_F02.md`) e decidir a homologação da pesquisa.
2. Rodar a auditoria do Bob da F03 (`checkpoints/auditoria-f03-final/`, pacote único da árvore `3556056`; exige AUTORIZO + chave; estimativa 0,2–0,5 Bobcoin). Antes dela, nenhum dado real na memória.
3. Avaliar a direção visual do HUD (abrir `athena/web/hud.html`; `?roteiro=busca_com_fontes&passo=11`) e, se quiser, carregar o acervo local pelo botão "acervo local" (nada é copiado).
4. Aplicar (ou não) a proposta do §10 ao AGENTS.md.

## 7. Testes e comandos de validação
- Suíte isolada (Windows, rede externa bloqueada e contada): `powershell -ExecutionPolicy Bypass -File scripts\isolamento\suite_isolada.ps1` na raiz (aceita `-Py <python>` e `-Alvos @("tests/x.py")`). Aceite: N passed, 0 failed, `tentativas de rede externa: 0`.
- O venv que roda todas as árvores hoje: `%USERPROFILE%\Projeto_Olimpo\fictional-athena\.venv\Scripts\python.exe`.
- Contagens de 04/12: fundação 838 · `fenix/f02-lab` 1158 · `fenix/f03-memoria` 1014 · `fenix/integracao` (`3556056`) 1423 · `fenix/f04-hud` **1468** (0 falhas, 0 rede externa).
- Replays do HUD: `python experimentos/f04_hud/gerar_replays.py` (um teste falha se o arquivo versionado estiver defasado).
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
**F04.1 — HUD ligado ao serviço real** (dependências satisfeitas: projeção e HUD da F04.0, servidor web existente).
1. Serviço (`athena/servidor.py`): `inicio` com `turno` (id do serviço) e `seq` monotônico em todos os eventos do turno; `fim` com `resultado` (concluido/falhou/cancelado); `erro` com `escopo` (sessao/turno); `capacidades` = `presenca.capacidades_de(cfg)` ao conectar. Tudo ADITIVO (o `app.js` atual ignora o que não conhece).
2. Servir `hud.html|css|js` pela lista fechada `ARQUIVOS_WEB`, atrás do mesmo login/origem; modo ao vivo no `hud.js` = WebSocket autenticado na mesma origem, rodando a MESMA projeção (portar `presenca.py` para o cliente só se medir necessidade; alternativa: servidor manda `{"tipo":"presenca","dado":quadro}`). CSP do HUD passa a `connect-src 'self'`.
3. Testes: os 12 roteiros como testes de contrato do servidor (eventos reais produzem os mesmos quadros); fonte sem link quando a URL for sanitizada; nenhum dado de conversa no quadro.
4. **Toca servidor: auditoria do Bob antes de habilitar fora do laboratório** (AGENTS.md).
Critério: suíte isolada 0 falhas; captura do HUD ao vivo com o Ollama local num turno de pesquisa (laboratório, sem rede real) e num turno de memória sintética.

Depois: F05 (voz) só com benchmark aprovado; F04.2 (janela sobreposta a jogos) exige testes de foco por SO.
