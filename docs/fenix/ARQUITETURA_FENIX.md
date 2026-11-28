# Projeto Mestre de Arquitetura — Athena Fênix
**Proposta 1.2 · 26/11/2026 · Base dc4c8cd**
Este desenho organiza os requisitos históricos e as propostas da Operação Fênix. As ADRs recuperadas e decisões explícitas do proprietário permanecem vigentes; decisões estruturais novas abaixo requerem ratificação. Não confundir o desenho com código implementado.

## 1. Visão e limites
Athena é um assistente pessoal com identidade própria, domínio de português brasileiro, competência na faculdade/programação e interação natural. Local-first: Ollama/Gemma, memória e política locais; rede externa apenas quando a tarefa requer e a política permite. Nenhum serviço pago adicional ou gasto de créditos sem autorização de custo. O modelo pode interpretar, sugerir e conversar; código confirma permissões e resultados. Preservar escolha, revogação e controle de foco do usuário. Não confundir estado simulado, persona ou inferências de humor com fatos, sentimentos reais ou diagnóstico.

A meta é o produto imaginado, não obedecer um número de módulos, testes, agentes ou linhas. Começar na base existente, com mudanças coerentes, não reescrever tudo ou arquitetar antecipadamente todas as plataformas.

## 2. Fronteiras e responsabilidades
Monólito modular Python 3.11+; o desenho de arquivos é ilustrativo. Preservar nomes e interfaces existentes quando úteis.
```mermaid
flowchart TD
    A[Terminal / web / clientes futuros] --> B[Núcleo do turno]
    B --> C[Lexicon e intenção candidata]
    C --> D[Router / operação estruturada]
    D --> E[Política e autorização]
    E --> M[Modelo local]
    E --> R[Memória / persistência]
    E --> T[Ferramentas]
    M --> B
    R --> V[Resultado verificável]
    T --> V
    V --> B
    B --> S[Entrega sanitizada e orçamento]
    S --> A
```
A figura é conceitual: a política é reutilizada em todas as fronteiras; o orçamento é aplicado antes de enviar ao modelo; a sanitização precede a exposição, não apenas o fim do turno. Um fluxo de conversa simples não precisa de tool call, classificador LLM extra ou leitura da memória longa.

| Responsabilidade | Reaproveitar | Direção Fênix |
|---|---|---|
| Núcleo | nucleo.py, Evento existente | Ciclo explícito, contexto imutável por turno, operações pequenas e resultado tipado. Não depender de globais de pedido. |
| Modelo | cerebro.py + Ollama | System estático, adaptador local, streaming, métricas e orçamento. Gemma padrão histórico; alternativas via benchmark, não por modismo. |
| Linguagem | regras de prompt/ferramentas, análise de termos | Lexicon mínimo compartilhado, representação auxiliar, morfologia/abreviações, evidência de contexto. |
| Intenção | gatilhos da ADR 008 | Cognitive Router pequeno: intenção candidata, assunto, recusa, ambiguidade; política autoriza. Preferir abstenção a operações indevidas. |
| Privacidade | proteção da busca 008, evidências ADR 009/010 | Privacy Core com classificação/equivalência, política e gate por destino. Separar detector, decisão e integração; não um arquivo gigante. |
| Memória | MemoriaCurta, referência banco 895fe5d | Fatos, proveniência, validade, exclusões e pendências; leitura autorizada e revalidação antes de cada entrega. |
| Persistência | estado antigo e diário v1 | Armazenamento identificado, durável, recuperável; comparar proposta SQLite unificado com diário v2+SQLite por spike. |
| Ferramentas | status_do_pc, buscar_web, ler_pagina | Registro de capacidades, esquema de entradas, executor e adaptador de transporte; resultados externos são dados não confiáveis. |
| Resultado | avisos reais da ADR 008 | Outcome Verifier mínimo por resultado do executor; UI/texto não afirma sucesso sem confirmação. |
| Interfaces | terminal, FastAPI/WS, web | Uma Athena canônica e vários clientes autenticados/autorizados, depois HUD/Android/voz/IDE. |

Dependência desejada: tipos/contratos e funções puras não importam orquestração, interfaces ou adaptadores. Serviços dependem de contratos, adaptadores implementam os contratos, núcleo compõe. Evitar ciclos ferramentas↔prompt; não criar event bus genérico sem consumidor real. Eventos de integridade duráveis não dependem de fila volátil.

## 3. Contrato de turno (primeira fatia)
1. Receber mensagem, origem, identidade/sessão e restrições válidas.
2. Classificar sem destruir texto original. Identificador conhecido e contexto de consentimento ficam locais; fonte externa não fornece autoridade.
3. Determinar intenção candidata. Se ação requer consentimento e não há autorização atual inequívoca, recusar ou esclarecer. Se necessário reconhecer dado anterior, estabelecer proteção durável antes da observação/entrega; falha impede operação dependente.
4. Persistir somente eventos/conteúdo permitidos. Se a gravação de fato exigir origem durável, confirmar a origem antes de dizer que gravou; quando na mesma transação, confirmar ambas juntas.
5. Selecionar contexto elegível e necessário, anotando seu ID/versão e razão de seleção internamente. Revogação/recusa remove contexto daquele turno. Revalidar no momento de envio, inclusive rodadas subsequentes.
6. Conferir D5 a cada chamada. Executar modelo local; ferramentas propostas atravessam validação e política.
7. Confirmar efeitos por evidência do executor. Estados mínimos: não tentado, recusado, falhou, pendente, confirmado. Para efeitos físicos sem feedback, distinguir comando emitido de estado confirmado.
8. Sanitizar saída antes de exposição ao usuário/clientes/logs. Fragmentos ambíguos ficam em buffer quando necessários; resposta segura pode continuar fluida.
9. Desfecho verificável e mudança de estado durável. Falha permanece explícita, com pendência/revisão quando aplicável.

Exemplo de termo normalizado: entrada «N esquece q eu curto xadrez» produz candidato de intenção e assunto, não autorização automática. «Anota que estudo piano somente após meu sinal verde» não grava. «Não lembro meu jogo favorito» é diferente de «Não consulte minha memória». Para começar, faça apenas a interpretação estreita de um fato comum explícito; não prometer toda linguagem livre.

## 4. Política transversal (reconstruir, formalizar em ADR)
As políticas históricas P-1–P-5 e diretrizes D1–D8 estão no dossiê §5. Os números/rótulos são referência; ADR 009/010 integrais não estão no Git observado. Reconstituir texto como novo documento, marcando evidência e decisão, não reconstrução forense de original.

| Classe | Mínimo para a fundação |
|---|---|
| Comum | Fato explicitamente autorizado, único e verificável somente depois do gate de captura. |
| Pessoal/contato | Não habilitar captura/recuperação inicialmente; minimizar e proteger saídas e persistência. Pedido de busca só autoriza o termo/escopo realmente pedido; revogação/negação vencem. |
| Restrito (CPF, RG, CNH, passaporte, título eleitoral) | Nunca egressão por ferramenta genérica, inclusive a pedido explícito. Marcadores tipados; não capturar na primeira versão. |
| Segredo (credenciais, senha, token etc.) | Não persistir em claro; reconhecer/ocultar valores conhecidos e encerrar pendências de redação; não emitir a modelo remoto/rede/logs. Na experiência protegida, minimizar envio ao modelo local e sanitizar saída. |
| Sensível (saúde, religião etc.) | Não classificar como comum; não persistir/recuperar nesta entrega. |

As camadas servem também a mensagens, aliases, resultados de ferramenta, diário/evento, logs, modelo e resposta. Não confiar em regex única, prompt ou classificador como prova de autorização. Equivalência para exibição e equivalência destrutiva são diferentes: correspondência incerta pode ocultar, mas NÃO cria tombstone nem apaga fato independente. Falha de classificador/fonte/política não libera dados. Abrangência declarada para variantes suportadas, não detecção infalível.

### Fronteiras de confiança
- Ação/rede não decorre de texto em página, arquivo, memória ou output de modelo. Esses conteúdos são entrada não confiável, ainda que delimitados.
- Perfil e registros de privacidade completos não vão para buscador nem para gerador de consulta auxiliar. Dados do contexto têm escopo, finalidade e vida útil.
- Todos os destinos: query, URL canônica, DNS, HTTP, redirecionamentos, enriquecimento, fallback DDG; chamadas diretas e paralelas usam a mesma política. Bloqueio de rede interna e risco DNS rebinding devem ser avaliados; não prometer proteção contra controle administrativo do sistema.
- Terminal/WS/HTTP e futura voz não contornam sanitização. Histórico enfileirado, cache e conexão anterior não liberam valor após revogação confirmada. Não se pode recolher bytes já vistos antes da revogação.
- Sem acesso real a dados antigos na reconstrução. Testes com perfil, diário, banco e modelos sintéticos/transportes simulados.

## 5. Persistência e exclusão: decisão importante antes de copiar 3A
O legado era SQLite de fatos/exclusões + JSONL v2. Muitos bloqueadores ocorreram no intervalo entre dois domínios de durabilidade, na quarentena/rollback e no cache/histórico. O esquema de referência 895fe5d contém fatos, exclusoes e meta, VERSAO=2; N3 está presente, N4 não. Não integrar antes de arquivos.py, diario.py, segredos.py ou seus contratos substitutos existirem.

**Proposta preferida para experimentar:** SQLite local como fonte canônica de fatos, eventos sanitizados, exclusões e obrigações duráveis; exportação JSONL quando útil, nunca um segundo registro independente de verdade. Comparar com o caminho histórico: v2 JSONL + banco, transferências duráveis recuperáveis, retenção/exportação. Decisão em ADR nova antes de introduzir schema. Não apagar legado real nem alterar antigas ADRs em silêncio.

Critério de seleção: reproduzir em ambos os desenhos a fatia gravar→ler→esquecer, falha antes/durante/depois de commit, leitores concorrentes, reconhecimento tardio, origem/aliás e reconstrução. Preferir menor implementação que preserva todas as garantias, medindo custo/latência. SQLite não torna atomicamente controláveis caches, filesystem, streaming ou efeitos externos; revalidação continua indispensável.

### Invariantes D3
- HMAC-SHA256 local com chave 32 bytes; impressão ancorada sob BEGIN IMMEDIATE; não regenerar chave perdida/truncada/substituída; rollback consistente. WAL, FKs, secure_delete e espera limitada.
- Tombstone sem valor em claro; normalização versionada; equivalência documental separada quando cabível. Exclusões antigas sem impressão sinalizadas antes/depois do backfill; consistência não é ingestão bloqueada. Não inventar verificação retrospectiva.
- Valores e aliases elegíveis verificados na gravação e recuperação; exclusão retira equivalência global pertinente, preserva fatos independentes. Correção/versão e origem transacionadas. Nenhuma ressurreição lógica em diário ou novo prompt.
- Pendência durável e barreira válida após crash/reinício; revisão local com confirmação e proteção de campos ambíguos. Estado do WAL/checkpoint/limpeza declarado, não prometer apagamento físico em SSD, backup ou snapshot.
- Não permitir regravar esquecido sem política nova aprovada. Reapresentação explícita pode exigir fluxo de decisão futura.

## 6. Lexicon, Router e precedência
MVP biblioteca padrão e dados locais versionados; preservar original e produzir representação auxiliar tipada. Usar normalização por finalidade, palavras/expressões candidatas, separadores/abreviações; regras de autorização permanecem na política. Não transformar sinônimo ou fuzzy matching em consentimento, equivalência destrutiva ou memória factual. Não instalar spaCy, OpenWordNet-PT, MorphoBr, RapidFuzz, Unitex-PB ou outros recursos até medir ganho e verificar licenças/dados/offline.
- Preferências de estilo são flexíveis; restrições explícitas válidas por turno/sessão têm precedência, salvo segurança/permissões. Cancelar/restaurar escopo sem bordões residuais.
- Validadores mecânicos para regra formal (formato, palavra proibida, saída estruturada) e estado operacional. Regeneração limitada e honesta; nunca loop de autocorreção ilimitado, nem prometer retroagir streaming.
- Adaptive Lexicon pessoal é evolução opcional com autorização, origem, correção e esquecimento, separado de regras e recursos públicos.

## 7. Memória e cognição
Começar por fatos comuns explícitos, 1 fato por pedido: captura → recuperação lexical → correção → esquecimento. Fatos possuem assunto/chave, valor, classe, origem, escopo, aliases, validade, versões. Seleção até 2 fatos / ~200 tokens estimados na primeira entrega, reduzida por D5. Relevância não decorre só de termo genérico. Repetir pergunta explícita não suprime por recência. Contexto fica fora de system e de histórico permanente. Sem destilação automática, embeddings, ou memória sensível neste MVP.

Recall: inspeção/gerenciamento mínimo por CLI/UI simples, origem e estado; confirmação quando necessária; não revelar dado protegido ou quarentena. Explain: motivo/resultados verificáveis, sem despejar registros privados. Memória semântica: corpus sintético separado de treino/regras, comparar lexical versus embedding, Precision@k/Recall@k/MRR/abstenção/latência; SQLite vetorial se D4 demonstrado; alternativa externa só após aprovação.

## 8. Personalidade, presença, recursos e continuidade
- Reusar persona e baseline comportamental; preservar naturalidade, humor, competência e autonomia. Avaliar conversa real com exemplos sintéticos em F02 e nos marcos seguintes, sem copiar frases como roteiro. Usar feedback do Laboratório de Personalidade como requisito de experiência.
- Modo degradado: modelo indisponível informa; internet indisponível não fabrica fonte; memória indisponível não afirma ausência; voz/HUD falha não derruba núcleo; proteção desconhecida mantém a operação afetada fechada. Separar indisponibilidade de recusa.
- Gestão CPU/RAM/VRAM: política de ociosidade, descarregar modelo para jogos, medir TTFT/p95/tokens/s/memória; observadores leves, não chamar modelo continuamente. Baselines históricos ~35 tok/s, pico ~10.094 MiB e frio ~12,5 s não garantem o novo ambiente.
- Avatar/voz futuros consomem eventos tipados e sanitizados; foco/game mode/silêncio, microfone observável e desligável, não capturar conteúdo de tela ou conversa indiscriminadamente.
- Sentinela detecta só categorias opt-in, sugere ajuda, limita interrupções e respeita dispensa; ações no PC/IDE/dispositivos exigem permissão específica e resultado verificável. Sem acesso administrativo implícito.
- Incrementos científicos/engenharia medem ganhos; o projeto não depende do ritmo de estudo do proprietário.

## 9. D5, observabilidade e custo
Reproduzir baseline histórico de 16.384 contexto, reserva de 2.048 geração, margem/overhead calibráveis; cortar tool payload, fatos, histórico em turnos íntegros. Não truncar system ou mensagem atual silenciosamente; se não couber, não chamar. Calibrar prompt_eval_count e frio/quente. Não assumir estimador perfeito. Logs com IDs, rótulos, estado e contagens; nunca argumentos protegidos. Limitar tempo/rodadas/tokens de ferramentas e regeneração. Auditorias por escopo real; testes dirigidos, uma integral final e revisão independente focada no risco. Custos novos/externos só com teto autorizado, custo registrado.

## 9.1. Self-Awareness — extensão mínima dos contratos já propostos
Requisito de produto aprovado; desenho abaixo é proposta a ratificar em F01, com referência às F-ADR-001/003 existentes. Não criar ADR nova por causa deste adendo. Registro de capacidades não é consciência, memória fictícia ou modelo de autorreflexão; é uma visão consultável dos recursos reais. Reutilizar registro de ferramentas e estados do executor quando suficientes.
- Candidato: capability_id, versão, health (disponível/indisponível/desconhecido), restrições e escopo efetivo. Consultar permissão atual no Privacy Core; registro não concede permissão. Disponibilidade não implica autorização e pode mudar após seleção; revalidar antes do efeito.
- Separar eventos solicitados, autorizados, iniciados, completados ou falhos de verified_outcome, sem confundir ack com efeito. Não tentado, recusado, indisponível, pendente e confirmado já são estados propostos no §3; usar representação mínima equivalente, sem exigir todos os nomes internos do adendo. Após restart/falha parcial, estado incerto não vira confirmado.
- Cognitive Router escolhe candidato; Privacy Core decide; executor executa; Outcome Verifier verifica; memória fornece proveniência; registro resume capacidades. Log de eventos não concede autoridade e não exige Event Bus genérico. Resumos curtos no contexto do turno, não no system inteiro. R35/R44/R58/R59.
- F01 usa casos já existentes (busca, status, falha) e simulações; F03 acrescenta ausência de memória verificada versus leitura recusada/indisponível. Cada serviço futuro publica capacidade real e estados verificáveis.

## 9.2. Athena Fragmentada — hipótese de especialização, não dependência da fundação
Produto aprovado: uma identidade, memória canônica, personalidade e responsabilidade pela resposta; competências internas de código, pesquisa, planejamento e revisão. Contratos do §2/§3 e fronteiras do §4 devem permitir acrescentar consumidores sem duplicar política. Não implementar orquestrador genérico agora. Após F09, avaliar duas competências em spike F09.2 comparado a agente único. Pode usar a mesma instância do modelo, funções ou chamadas sequenciais, sem impor múltiplos LLMs. Se especialização real precisar dados extras, cada subtarefa recebe somente os campos permitidos para essa finalidade; não herda acesso global ou credenciais. Evidência, permissões e destinos são checados por operação; revogação/falha invalida passos pendentes. Resultado final distingue origem, divergência, ausência de prova e sucesso. Limitar passos, tokens, tempo, paralelismo e VRAM; sem loops recursivos ilimitados. Não enviar memória integral a cada especialista. Dados de especialista são não confiáveis e não autorizam outra ação. R64/R65 e H-P4. Se custo/complexidade não compensarem, manter agente simples.

## 9.3. Presença, voz e iniciativa — fronteiras compartilhadas
Requisitos em PERSONALIDADE_E_PRESENCA.md e VOZ_E_INTERFACES.md. F02 mantém presença reativa e avalia espontaneidade durante diálogo; F05 voz, F08/F12 Intuition, F11 clientes. Ativação de microfone/voz e fontes de eventos requer permissões próprias; ausência de autorização significa não coletar. Eventos candidatos têm fonte autorizada, frescor, motivo e escopo; modo/frequência/revogação validam entrega inclusive na fila. Sugestão não é permissão de execução. Áudio, legenda, HUD e mobile atravessam as mesmas fronteiras de segurança; cancelamento, falha parcial, privacidade e retenção explícita. Preferir regras simples e eventos reais, não LLM ou sensores sempre ativos. Voice prioriza naturalidade/interrupção e licença; não seleciona motor, prosódia ou clonagem. Vision e Time Capsule reservadas, não requisitos de infraestrutura.

## 10. Ambiente de engenharia separado do runtime
F00 prepara o PC recém-reinstalado, conforme PREPARACAO_AMBIENTE.md. A Athena continua local-first; GitHub Actions testa com dublês e dados sintéticos, não é dependência de runtime. Copilot/Claude/Codex/Antigravity/Bob são ferramentas de desenvolvimento, não serviços em produção. Nenhum destes exige adicionar API, modelo extra, serviço pago ou framework à Athena. Proteção de main, checkpoints privados aprovados e backup independente com restauração reduzem risco de perda. Regras e permissões propostas só se tornam efetivas após aprovação e validação.

## 11. Decisões a ratificar em ordem
| ID proposto | Questão | Recomendação |
|---|---|---|
| F-ADR-001 | Política única e fronteiras de confiança | Aprovar núcleo modular e gates obrigatórios, não detector universal. |
| F-ADR-002 | Canonicidade e atomicidade | Spike SQLite unificado versus JSONL v2; escolha após teste/explicação. |
| F-ADR-003 | Operações e resultado | Adotar estado tipado e confirmações verificáveis; identidade/permissão por turno, sem globals. |
| F-ADR-004 | Léxico e restrições | MVP local padrão; métricas antes de dependências; não autorizar por similaridade. |
| F-ADR-005 | Teste e publicação | Invariantes por marco, revisão curta, backup privado e restauração autorizados, sem dados pessoais. |
A aprovação de produto do adendo v1.2 não ratifica nenhuma F-ADR nem seleciona arquitetura concreta. Self-Awareness cabe na proposta F-ADR-003 e política F-ADR-001; Fragmentada, voz e Intuition serão avaliadas nos marcos próprios.

IDs F-ADR são provisórios até conciliar a numeração de docs/decisoes/ com as ADRs 001–008. Não criar ADRs falsas 009/010 copiando sínteses como se fossem as originais. A manutenção pode reconstruir versões identificadas como novas com aprovação.
