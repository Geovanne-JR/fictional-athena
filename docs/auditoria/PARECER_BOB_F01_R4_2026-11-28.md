<!-- Parecer integral do IBM Bob (Bob Shell 2.1.0), execução única de 28/11/2026 07:19, task a013146e77215dbb222ea2b651e69ad6. Texto do Bob sem edição. -->

# Auditoria independente — F01 (IBM Bob)
**Árvore r4 `1673788f` · Base `dc4c8cd` · Material: blocos 01–11**

---

## F01.1 — Portão de rede e Privacy Core

### C1 · Privacy Core

**Estado: verificado no escopo**

`reconhecer()` em [`privacidade.py:L281`](privacidade.py:281) aplica as quatro etapas em sequência (documentos → segredos → contatos → conhecidos) e funde sobreposições em [`_fundir():L258`](privacidade.py:258). `RegistroPrivacidade` é imutável (`frozen=True`); `abrir_turno()` retorna `ContextoTurno` imutável ou `contexto_fechado()` em qualquer exceção — falha fechada confirmada em [`privacidade.py:L570`](privacidade.py:570) (`except Exception → contexto_fechado`). Aprendizado em `aprender()` gera novo registro sem mutação. Classes: PESSOAL < SEGREDO < RESTRITO definidas em `Classe(StrEnum)` com gravidade em `_GRAVIDADE`. Segredos por rótulo forte/fraco distinguem credenciais de texto técnico. `sanitizar_saida()` levanta `ErroPrivacidade` em vez de retornar texto cru — verificado. Dados conhecidos e aprendidos: `ValorConhecido` cobre `termo`, `digitos`, `email`, `documento`, `literal`. **Risco residual documentado:** RG/CNH/passaporte só reconhecidos com rótulo; texto de alta entropia sem rótulo não é segredo; nome colado em URL não é detectado.

---

### C2 · Consentimento

**Estado: verificado no escopo**

Pedido atual verificado por `_pedido_atual()` em [`roteador.py:L99`](roteador.py:99): exige moldura de pedido para infinitivo, aceita só vocativo/cortesia antes do verbo. Exclusões sobrepostas e entre cláusulas: `exclusoes()` em [`roteador.py:L163`](roteador.py:163) (r4) opera sobre a mensagem inteira, independente de frase ou cláusula. Exclusão de parte recusa o composto inteiro — `Achado.todas_as_partes()` + `ContextoTurno.excluido()` verificados em [`privacidade.py:L482`](privacidade.py:482); corroborado por `test_parte_excluida_recusa_o_composto` e `test_exclusao_do_composto_alcanca_as_partes`. Retratação: `TipoEvidencia.RETRATACAO` vira impedimento quando posterior ao pedido — [`roteador.py:L82`](roteador.py:82). Isolamento por turno: `ContextoTurno` não usa `self` nem global; `Vigencia` é a única parte mutável. Encerramento: `ctx.encerrar()` no `finally` de `responder()` — [`nucleo.py:L212`](nucleo.py:212). Contexto/argumento proposto pelo modelo: `argumentos_declarados()` descarta chaves não declaradas; `ctx` vindo do modelo é removido em [`ferramentas.py:L191`](ferramentas.py:191). **Risco residual documentado:** sarcasmo, correferência e paráfrase livre não são tratados; exclusão referencial vira `exclusao_indeterminada` (conservador).

---

### C3 · Admissão central

**Estado: verificado no escopo**

`_admitir()` em [`rede.py:L159`](rede.py:159) é a única porta de efeito externo (r4/r5). Exige `ContextoTurno` válido, diário de operação (`ctx.efeitos is not None`) e admissão sob a trava de `Vigencia.iniciar_tentativa()`. Sem diário: `ErroPortao` antes do socket. Identidade e vigência: `_consumir()` em [`rede.py:L127`](rede.py:127) verifica identidade por objeto (`_EMITIDAS`), impressão dos campos, mesmo contexto (`ctx is not lib.ctx`), mesmo `id` e vigência. DNS: `resolver()` em [`rede.py:L225`](rede.py:225) chama `_admitir(ctx, "dns")` antes de `socket.getaddrinfo` — admissão dentro da fronteira de resolução (r5). Busca: `tentativa()` em [`rede.py:L170`](rede.py:170) revalida e chama `_admitir` antes de cada envio (DuckDuckGo tentativa 1 e 2, cada período da Tavily, cada salto HTTP, enriquecimento). Redirecionamento: cada salto passa por `liberar_url()` + `tentativa()` — [`ferramentas.py:L590`](ferramentas.py:590). Reserva (Tavily → DDG): nova liberação de consulta com `liberar_consulta(…, "duckduckgo")` — [`ferramentas.py:L428`](ferramentas.py:428). Consulta simplificada: `liberar_consulta(simplificar_consulta(…))` — [`ferramentas.py:L436`](ferramentas.py:436). Invocação direta com turno sem diário: `ErroPortao` antes de qualquer primitiva — verificado em `test_chamada_direta_com_turno_sem_diario_nao_faz_efeito`. **Risco residual documentado:** DNS rebinding (IP validado aqui, httpx resolve de novo); proxy do ddgs/primp; proxy de ambiente ignorado pelo httpx (`trust_env=False` verificado na fixture `net`).

---

### C4 · Proteção da resposta

**Estado: verificado no escopo**

`RetencaoDaRodada` em [`resultado.py:L119`](resultado.py:119): retém a rodada inteira, sanitiza o conjunto com `sanitizar_saida()` (que levanta em vez de retornar texto cru), verifica alegação por frase contra resultados reais, entrega só o aprovado. Falha em qualquer etapa → `MENSAGEM_SEGURA`. Texto fragmentado: `receber()` acumula pedaços; `liberar()` une antes de sanitizar — verificado em `test_valor_protegido_partido_entre_fragmentos_nao_sai` (CPF partido, senha composta em pedaços, chave API cortada). Alegações intermediárias: rodada 1 é sanitizada e verificada antes de aparecer; o que o modelo recebe na rodada 2 é o texto aprovado — verificado em `test_resposta_intermediaria_retida_ate_a_rodada_e_reaproveitada_sanitizada`. Log/diário v1: desligado por padrão (`diario_v1 = false` em `config/athena.toml`; `cfg.diario_v1` verificado em [`nucleo.py:L167`](nucleo.py:167)); quando ligado, usa `sanitizar()`. Histórico HTTP: `HISTORICO_PROTEGIDO = True` em [`servidor.py:L176`](servidor.py:176) — endpoint retorna lista vazia. Memória curta: `compactar_ferramenta()` remove texto de páginas do histórico. Reaproveitamento: resultado de cache do turno sai com `reaproveitado=True` e zero efeitos — verificado em `test_cache_do_turno_marca_reaproveitamento_sem_efeito_novo`. **Risco residual documentado:** texto já exibido não é retirado; correção só no turno seguinte; streaming incremental aguarda entrega futura.

---

### C5 · Lexicon

**Estado: verificado no escopo**

Evidências tipadas produzidas em [`lexico.py:L194`](lexico.py:194): PEDIDO_BUSCA, PEDIDO_LEITURA, NEGACAO, PROIBICAO, RETRATACAO, HIPOTESE, CONDICAO_FUTURA, TEMPO_FUTURO, CITACAO, AFIRMACAO_EXECUCAO. Condições: condicional cordial separado de hipótese real (`cordial_isolado()`). Hipótese posposta: `condicao_posposta` como impedimento. Negação: janela de 4 tokens (`JANELA_NEGACAO`). Indisponibilidade do recurso: `carregar_recursos()` devolve `RECURSOS_INDISPONIVEIS`; `abrir_turno()` retorna `contexto_fechado("lexico_indisponivel")` — verificado em `test_sem_recurso_a_rede_fecha_no_turno`. Recurso malformado rejeitado inteiro — `validar_recursos()` em [`lexico.py:L155`](lexico.py:155). Piso mínimo de verificação (`RECURSOS_DE_VERIFICACAO_MINIMOS`) para conferir alegações mesmo sem o recurso principal, sem conceder autorização. Versão `f01.1-2026-11-27-r3` verificada no JSON. **Risco residual documentado:** similaridade aproximada ausente ("pesquiza" não autoriza); pedido posposto conservador; "amanhã" após verbo é conteúdo, não adiamento; mensagem acima de 20 mil caracteres não sustenta autorização.

---

### C6 · Router

**Estado: verificado no escopo**

`intencoes_candidatas()` em [`roteador.py:L176`](roteador.py:176): produz `IntencaoCandidata` com `impedimentos`; `inequivoca` é `not self.impedimentos`. Decisão de intenção: `_pedido_atual()` exige evidência positiva de pedido feito agora — determinantes antes do verbo tiram a autorização (`test_escopo_do_pedido_e_so_o_que_vem_depois_do_verbo`). Ambiguidade: outra proibição na mensagem gera `proibicao` em `_impedimentos()`. Autoridade efetiva: `abrir_turno()` constrói `Permissao` e passa para `ContextoTurno`; `decidir_consulta()` / `decidir_url()` verificam no ponto de decisão — somente PESSOAL autorizado; RESTRITO/SEGREDO nunca. Backend fixo: `BACKEND_DDG = "duckduckgo"` em [`ferramentas.py:L291`](ferramentas.py:291); ausência do motor fecha a rota em vez de cair em "auto" — verificado em `test_sem_motor_duckduckgo_a_rota_fecha_em_vez_de_cair_no_auto`. URL pedida: `ctx.urls_pedidas()` usada em `liberar_url()` para `pedida=True`. **Risco residual documentado:** ddgs com `backend="auto"` abriria vários provedores; a garantia é o backend fixo verificado antes de executar.

---

### C7 · Resultados tipados

**Estado: verificado no escopo**

`Desfecho` cobre: NAO_TENTADO, RECUSADO, INDISPONIVEL, FALHOU, PENDENTE, CONFIRMADO — [`resultado.py:L29`](resultado.py:29). `interpretar()` deriva o desfecho do retorno da ferramenta, nunca do texto do modelo — [`ferramentas.py:L161`](ferramentas.py:161). `para_modelo()` inclui `obs` com instrução honesta quando não confirmado. Ausência verificada (`entregar` com `{"encontrado": False}`) diferente de falha — verificado em `test_ausencia_verificada_e_diferente_de_falha`. Diário de efeitos: `Resultado.efeitos` vem do `DiarioDeEfeitos` da operação; `_com_efeitos()` anexa em qualquer caminho de retorno — [`ferramentas.py:L207`](ferramentas.py:207). `requisicoes_feitas` conta só tipo "http" do diário — [`resultado.py:L68`](resultado.py:68). Reaproveitado: `reaproveitado=True` com `efeitos={}` e `requisicoes_feitas=0`. Cache: mesma `(consulta, tipo)` no turno reaproveita resultado confirmado sem novo efeito externo. Teste-invariante verificado: `test_soma_dos_efeitos_dos_eventos_bate_com_a_rede`. Exceções: `_chamar()` captura `ErroPortao` (revogação) e exceção genérica, sempre retornando `Resultado` — [`ferramentas.py:L197`](ferramentas.py:197). Parcialidade: `saltos` registrado em todo caminho de retorno de `_ler_texto()` quando algo já saiu. **Lacuna:** `Desfecho.PENDENTE` reservado; nenhuma ferramenta atual é assíncrona — estado documentado, não implementado.

---

**Veredito F01.1: CONSOLIDAR.** Nenhum bloqueador identificado. Os riscos residuais (DNS rebinding, proxy, cobertura léxica) são documentados e aceitos nos contratos vigentes.

---

## F01.2 — Armazém canônico

### I1 · Atomicidade fato/proveniência

**Estado: verificado no escopo**

`gravar()` usa `BEGIN IMMEDIATE`; fato, origem, apelidos e evento confirmados no mesmo COMMIT — [`persistencia.py:L238`](persistencia.py:238). Proveniência estruturada: tabela `origens` guarda `turno, tipo, canal, texto_hmac` sem texto livre — confirmado em `test_gravar_ler_com_proveniencia_estruturada` (colunas verificadas no banco; "Fulano" e "pediu" não aparecem no disco). Queda real (`os._exit`) em `gravar:apos_origem` e `gravar:antes_commit`: rollback automático do SQLite; `verificar()` limpo depois — `test_queda_real_na_gravacao_nao_deixa_registro_parcial`. Falha com `sqlite3.Error`: devolve `Desfecho.FALHOU` — `test_falha_no_meio_da_gravacao_desfaz_e_nao_confirma`. CONFIRMADO só depois do COMMIT — verificado na estrutura: `return Resultado(…CONFIRMADO…)` ocorre após `db.execute("COMMIT")`.

---

### I2 · Fonte canônica única

**Estado: verificado no escopo**

Um único arquivo `memoria.db` + `chave.hmac`. Nenhum outro arquivo de dados. `test_um_unico_armazenamento` verifica que apenas `{memoria.db, memoria.db-wal, memoria.db-shm, chave.hmac}` existem na pasta após operações. Tabelas `{meta, origens, fatos, apelidos, exclusoes, eventos, limpezas}` todas no mesmo banco. JSONL documentado como impossível: "JSONL poderá existir só como exportação, nunca como segundo armazenamento canônico" (ADR-002).

---

### I3 · Esquecimento, equivalência, preservação de origens independentes e tombstones

**Estado: verificado no escopo**

`esquecer()` em [`persistencia.py:L286`](persistencia.py:286): tombstone por HMAC de valor (`_digest()`), remoção de todos os fatos de mesmo digest (duplicatas equivalentes), apelidos em cascata (`ON DELETE CASCADE`), origens órfãs removidas só se nenhum fato as referenciar — tudo numa transação. Fato independente: origem e linha intactas após esquecimento do equivalente — verificado em `test_origem_de_fato_independente_nao_e_alterada` (4 variantes incluindo o caso do parecer "rosa"→"rosa branca"). Nada decidido por coincidência de texto: equivalência = `normalizar(valor)` (n1). Fato só parecido ("xadrez sintetico rapido") preservado — verificado em `test_esquecer_alcanca_equivalentes_e_preserva_independentes`. Regravação recusada após reinício — `test_valor_esquecido_nao_e_regravado_nem_apos_reinicio`. Tombstone preservado sem valor em claro no disco — `test_tombstone_preservado_e_sem_valor_em_claro`. **Limite documentado:** variantes não normalizadas continuam fatos distintos.

---

### I4 · Identidade, criação concorrente e recuperação da chave HMAC antes e depois da âncora (incluindo r4 Windows)

**Estado: verificado no escopo, com fronteira residual declarada**

`_inicializar()` em [`persistencia.py:L147`](persistencia.py:147): sob `BEGIN IMMEDIATE`. Etapa 1 (fora do SQLite): arquivo temporário + `O_BINARY` (r4) + `os.write` com verificação de bytes escritos + `os.fsync(fd)` + `_substituir_duravel()`. Etapa 2: `INSERT INTO meta … chave_impressao` + COMMIT. Queda entre etapas: banco vazio sem âncora → próxima abertura adota ou refaz o arquivo — verificado em `test_queda_entre_criar_a_chave_e_ancorar_no_banco`. Banco ancorado: ausente/truncada/divergente → `ErroArmazem`, nunca regenera — verificado em `test_chave_ausente_truncada_ou_divergente_fecha_e_nao_regenera`. Concorrência: N processos, uma chave só — `test_primeira_inicializacao_concorrente_tem_uma_chave_so`. **r4 (Windows):** `_O_BINARIO = getattr(os, "O_BINARY", 0)` evita tradução de `\n`→`\r\n`; `_substituir_duravel()` usa `MoveFileExW(MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)` via ctypes no Windows e `os.replace + _fsync_dir` no POSIX — verificado em `test_chave_com_quebras_de_linha_fica_identica_no_disco`. Escrita parcial levanta `OSError` antes de publicar ou ancorar — `test_escrita_parcial_da_chave_levanta_e_nao_publica_nem_ancora`. Handle aberto no Windows levanta `winerror 5/32`, não ancora, recupera depois — `test_windows_troca_bloqueada_por_handle_aberto_levanta_e_recupera`. **Fronteira residual declarada (Windows):** a Microsoft não documenta atomicidade da troca nem equivalência exata ao fsync de diretório sob perda de energia. Aceito como risco residual coerente com dados sintéticos; I4 protegida pela recuperação em duas etapas. **Limite POSIX:** `os.open` em diretório no Windows dá `PermissionError` — correto não tentar (branch `if os.name != "nt"`).

---

### I5 · Entrega ordenada com esquecimento, inclusive entre processos

**Estado: verificado no escopo**

`entregar(chave, consumidor)` em [`persistencia.py:L262`](persistencia.py:262): `BEGIN IMMEDIATE` antes de buscar o valor; consumidor chamado dentro da transação; COMMIT só depois. Sem método `ler` público — confirmado em `test_esquecimento_apos_commit_antes_do_retorno_publico` (linha `assert not hasattr(leitor, "ler")`). Retorno após COMMIT: `Resultado(CONFIRMADO, {"encontrado": bool(linha)})` — a presença/ausência é conferida dentro da seção crítica. Execução local e breve: contrato documentado no ADR-002 r3; consumidor segura a trava até `ESPERA_TRAVA_MS = 10 s`, após o que o esquecimento falha (nunca confirma falso). Entre processos: `BEGIN IMMEDIATE` é trava de arquivo SQLite — `test_ordem_entre_processos` (leitor em subprocesso segura a entrega; escritor espera; `esquecer` confirma depois que o leitor soltou; `entregar` seguinte retorna `{"encontrado": False}`). Esquecimento confirmado antes impede a entrega — `test_esquecimento_confirmado_antes_impede_a_entrega`. Esquecimento entre COMMIT e retorno público: `test_esquecimento_apos_commit_antes_do_retorno_publico` (intercalamento via `sys.setprofile`; ordem `["turquesa", "esquecido"]`; resultado correto; próxima entrega retorna `{"encontrado": False}`). Exceção do consumidor: resultado `FALHOU`, trava solta, cópia já recebida preservada — `test_consumidor_que_falha_solta_a_trava_e_preserva_a_entrega_ja_feita`. Irrevogabilidade: "nada já entregue é revogado" — documentado no ADR-002 r3; a cópia entregue ao consumidor antes de uma exceção permanece com ele. **Limite documentado:** programa externo lendo o arquivo não é controlado.

---

### I6/I8 · WAL, recuperação de obrigações, veracidade de cada resultado operacional e intercalamento de limpadores

**Estado: verificado no escopo**

`limpezas` com `INTEGER PRIMARY KEY AUTOINCREMENT` (esquema v3): IDs nunca reutilizados na vida do banco — AUTOINCREMENT preserva o maior ID mesmo após esvaziar a tabela. `_limpar_wal()` em [`persistencia.py:L351`](persistencia.py:351): seleciona `cobertas` (IDs existentes antes do checkpoint), executa `PRAGMA wal_checkpoint(TRUNCATE)`, quita só se `ocupado == 0 and log == copiados` — obrigação criada durante a limpeza não está em `cobertas`, logo fica. Falha no checkpoint: `UPDATE limpezas SET tentativas = tentativas + 1`; estado reportado = "pendente" — `test_falha_no_checkpoint_nao_quita`. Intercalamento testado em `test_quitacao_atrasada_apos_esvaziar_fila_preserva_obrigacao_nova`: segundo limpador esvazia a fila; escritor cria nova obrigação; leitor externo ativa; primeiro limpador quita atrasado (seus IDs já saíram); armazém reabre com limpeza pendente (a obrigação nova sobrevive); `retomar_limpeza()` conclui; `pendencias == 0`. Queda no meio da limpeza — `test_queda_de_processo_no_meio_da_limpeza_com_dado_anterior`: recuperação retoma, limpeza concluída, fato independente preservado. `_estado_limpeza()` lê do banco: "pendente" se existe, "concluida" se não — nunca inferido. **Propriedade de não reutilização:** AUTOINCREMENT garante que a quitação atrasada de ID N não atinge um novo ID N criado após esvaziar a fila — verificada estruturalmente. **Fronteira de durabilidade do arquivo de chave:** POSIX — `os.replace + _fsync_dir` (rename atômico + fsync do diretório). Windows — `MoveFileExW(WRITE_THROUGH)` (fronteira residual declarada). **Fronteira de durabilidade do commit:** `PRAGMA synchronous=FULL` + WAL. **Limitações do WAL documentadas:** leitor externo pode adiar a limpeza indefinidamente; sem apagamento físico garantido em SSD, snapshots ou backups. **Recusa de esquemas sintéticos anteriores:** v1 e v2 eram exclusivamente sintéticos; abertura recusa essas versões com "versão de esquema desconhecida" — verificado em `_inicializar()`.

---

### I7 · Proteção entre campos e recusa por falha antes da escrita

**Estado: verificado no escopo**

`_classificar()` em [`persistencia.py:L202`](persistencia.py:202): todos os campos (`chave, valor, apelidos, origem`) aprendem juntos no mesmo registro; qualquer achado em chave/valor/apelido recusa; segredo/documento na origem recusa; dado pessoal na origem é sanitizado antes do HMAC. Qualquer falha de classificação ou aprendizado levanta — recusa antes de abrir a transação. Verificado em `test_protecao_vista_em_qualquer_campo_vale_para_a_operacao` (7 variantes: chave API na origem, senha no campo valor, CPF como apelido, CPF só na origem, segredo como chave, passaporte). `test_falha_parcial_do_classificador_impede_o_commit` (4 alvos: chave, valor, origem, apelido). `test_falha_no_aprendizado_tambem_impede`. Nada em claro no disco após recusa — verificado em `test_protecao_vista_em_qualquer_campo_vale_para_a_operacao` (`valor.encode() not in _no_disco`).

---

### I8 · Veracidade de cada resultado operacional

**Estado: verificado no escopo**

CONFIRMADO só após COMMIT — estrutural em `gravar()`, `esquecer()`, `entregar()`. FALHOU para erro SQLite e disco cheio — `test_falha_no_meio_da_gravacao_desfaz_e_nao_confirma`. INDISPONIVEL para armazém fechado — `test_armazem_fechado_e_indisponivel`. CONFIRMADO com `{"encontrado": False}` para ausência verificada — `test_ausencia_verificada_e_diferente_de_falha`. Estado de limpeza pendente ou desconhecida: `_estado_limpeza()` lê do banco; retorna "desconhecida" em `sqlite3.Error` — [`persistencia.py:L338`](persistencia.py:338). `verificar()` reporta `pendencias` como contagem, não como "problema". Queda no esquecimento: `test_queda_real_no_esquecimento` cobre 5 pontos; `esquecer:apos_commit` e posteriores → `esquecido=True`; pontos anteriores → `esquecido=False`, zero tombstones.

---

**Veredito F01.2: CONSOLIDAR.** Nenhum bloqueador identificado. Fronteira residual do Windows em I4 aceita e documentada. Limitações do WAL (leitor externo, SSD físico, snapshots) declaradas.

---

## Lacunas e limites do material inspecionado

| Item | Impacto no veredito |
|---|---|
| Implementação das bibliotecas externas (`httpx`, `ddgs`, `trafilatura`, `psutil`) | Inspecionado apenas no ponto de chamada; comportamento interno fora do escopo |
| Execução em Windows/SSD real além das faixas do bloco 11 | Coberto só nas faixas declaradas; demais testes continuam no manifesto original |
| Modelo ao vivo (Ollama, Gemma) e obediência às instruções de desfecho | Fora do escopo (F02) |
| Integração futura F03 (captura pela conversa, recuperação pelo modelo) | Fora desta auditoria |
| Logs integrais e dossiê histórico | Não disponíveis; diário v1 desligado por padrão |
| `Desfecho.PENDENTE` | Reservado; nenhuma ferramenta atual é assíncrona |
| Apagamento físico em SSD, snapshots e backups | Limite físico declarado; fora do controle da implementação |

[FIM 11-portabilidade-windows.txt]
