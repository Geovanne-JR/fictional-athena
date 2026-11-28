# Roadmap Mestre — Athena Fênix
**Plano 1.2 · Base confirmada dc4c8cd · 26/11/2026**

## Regra de planejamento
Fxx = marco do projeto. Rxx = critério de regressão do CATALOGO_TESTES.md. F-ADR-xxx = proposta de decisão. Os antigos R00–R05 do dossiê são etapas históricas, não os IDs deste roadmap.
Não reconstruir a sequência de dezenas de microcommits anteriores. Cada marco entrega uma fatia utilizável, integra o que existe e inclui seus riscos conhecidos desde o começo. F00 está parcialmente concluído no inventário estático; todos os outros marcos estão por iniciar na nova base. Status efetivo é registrado em STATUS.md, não nesta tabela.

## Caminho principal
| Marco | Entrega e aproveitamento | Saída verificável |
|---|---|---|
| **F00 — Recuperação e preparação** | Chat dedicado à instalação limpa, segurança, base Git, dependências, modelo local, agentes, ferramentas e recuperação; conforme PREPARACAO_AMBIENTE.md. | SHA e ambiente registrados; dados sintéticos; backup/restauração verificáveis e baseline real; passagem de bastão com opcionais separados de bloqueadores. R47. |
| **F01 — Fundação segura** | Refatorar o mínimo de núcleo/ferramentas; Privacy Core, contratos de turno/resultado, Lexicon mínimo, orçamento e persistência; Self-Awareness operacional mínima (capacidades/permissões/resultados). Reusar funções da 008 e referências da 3A. | Uma fatia vertical com decisão, persistência/recusa, leitura, exclusão e falhas; gates de rede/DB/modelo/saída; ADRs ratificadas, R05–R24/R30–R31/R33/R35/R36/R53/R54/R56/R58/R59 pertinentes. |
| **F02 — Athena conversacional** | Reativar terminal e web local com persona existente, Gemma, continuidade, PC status e busca segura. Teste de conversa cedo; presença dupla como requisito de comportamento, sem observador novo nesta fase. | Pesquisa e resposta honestas, sem vazamento; referência e datas corretas, falhas degradadas, D5, interação de qualidade, R01–R11/R31/R35/R36/R39–R42/R49–R52/R58/R59/R63. |
| **F03 — Memória explícita** | Reconstruir 3B.1–4 numa entrega coerente: captura, recuperação, correção, esquecimento e Recall/Explain mínimo. | Fatos comuns consentidos; pertinência, tombstones, rollback, revogação em leitores/clientes, restrições e regressões finais F1–F6. R09/R12–R33/R35/R37/R38/R43/R45/R55/R59. |
| **F04 — Presença visual** | HUD desacoplado, aproveitar assets recuperados e eventos já existentes; 3–5 expressões inicialmente. | Overlay sem quebrar jogo/foco; modos discretos e controles; R44/R46/R63 para capacidades presentes. |
| **F05 — Athena Expressive Voice** | STT/TTS local sob benchmark; uma voz feminina natural e expressiva PT-BR, sem voz robótica/de tradutor; interrupção, ativação voluntária e silêncio. | Naturalidade, inteligibilidade e estilo avaliados; latência e recursos medidos; cancelamento efetivo, nenhuma captura indevida, conteúdo sanitizado em áudio. R60/R61/R63. |
| **F06 — Memória semântica (3C)** | Primeiro dataset 3C.0 e benchmark, expansão lexical e embeddings opcionais; fatos e contexto com proveniência. | R34/R37/R38/R43/R45/R55/R57; relevância e abstenção melhores medidas sem sacrificar privacidade/performance (D4/D5). |
| **F07 — Ariadne e organização de atividades** | Tarefas/objetivos expressos, continuidade e correção; funções Mentora, Studio e Contraponto quando úteis. | Sem compromissos inventados, R48; autorização, origem, cancelamento, próximos passos. |
| **F08 — Sentinela inicial / Athena Intuition v0** | Fontes/eventos opt-in de recursos do PC, projeto ativo e pendências expressas; sugestão, não controle. Começar determinístico. | R46/R62/R63, motivo/proveniência, frequência e prioridade, silêncio, revogação inclusive da fila; carga medida. |
| **F09 — Athena Code** | Primeiro colaborativo, depois delegado: leitura autorizada do repo, explicação, planejamento, edição multi-arquivo em sandbox e testes. | Diffs/resultados verificáveis; arquivos e comandos autorizados, Claude/Codex poderão deixar de ser necessários para tarefas que o Gemma der conta; R35/R44/R58/R59. F09.2: spike Athena Fragmentada após baseline, R64/R65; sem obrigação de adoção. |
| **F10 — Documentos e multimodal** | Ler arquivos/fotos com autorização, parsers locais, citações a páginas; vídeo por áudio/quadros conforme custo. | Limites de formato, tamanho e conteúdo; dados não confiáveis; sem scripts/macros; privacidade, relevância e referência ao documento. |
| **F11 — Home, Mobile e Continuum** | Evoluir navegador/Tailscale preexistente para cliente móvel, acesso seguro e continuidade; Home/Wake somente em escopo explícito. | Um serviço canônico, autenticação, revogação e isolamento R43; R44 para ação física; nenhuma abertura pública por padrão; R63, políticas partilhadas entre clientes. |
| **F12 — Intuition adaptativa e presença completa** | Sentinela, refinamento de iniciativa/expressividade, contextos de jogo/vídeo/código, preferências opt-in, voz/HUD ajustável e integração PC autorizada. | Sem interrupção indevida ou pressão por atenção; priorização, minimização, revogação e métricas de utilidade; R60–R63. |
| **F13 — Confiabilidade e TCC** | Avaliação reproduzível, performance, ameaça, licenças, acessibilidade e documentação científica. | Baselines controladas, métricas, limitações e relatório replicável; matriz de regressão dos recursos entregues; H-P1–H-P4 e R65 conforme PESQUISA_E_AVALIACAO.md. Não precisa esperar distribuição. |
| **F14 — Distribuição opcional** | Empacotamento, atualização/rollback, permissões, revisão de licenças, proteção de dados, experiência de novos usuários. | Instalação e restauração verificadas sem segredos; decisão do proprietário sobre publicação e modelo de distribuição. |

F04 protótipo visual pode ser criado com eventos sintéticos em paralelo ao planejamento de F03, sem integração a dados pessoais, se não competir com o caminho principal. F05–F12 podem ser reordenados conforme uso real. Não adicionar framework/LLM/GPU ou serviço externo sem ganho demonstrado. O TCC é uma trilha científica com escopo próprio, não obrigação de concluir todo o produto.

## Requisitos aprovados de 26/11/2026: encaixe sem renumeração
Os identificadores M09/M11/M13/M16–M19 do brainstorming são referências históricas. O roadmap operacional permanece F00–F14. Mapeamento de planejamento, não equivalência forense de cronogramas.

| Requisito | Desenvolvimento proposto | Guarda anterior e aceite |
|---|---|---|
| Self-Awareness | F01.1: reutilizar registro de ferramentas, política e resultado tipado; F01.2/F03: estados duráveis e proveniência; F02/F09/F11: comunicar capacidades reais. | R35/R44/R58/R59. Não desenvolver consciência ou reflexões LLM; ponto inicial sujeito a ratificação dos contratos F-ADR-003. |
| Presença dupla | F02 tom e comportamento reativo; F04 HUD; F08 início espontâneo opt-in; F12 evolução. | PERSONALIDADE_E_PRESENCA.md; R46/R63. Não liberar novas fontes em F02. |
| Expressive Voice | F05 MVP natural, interrompível; F12 refinamento de prosódia e canais; estudo de tecnologias no marco aprovado. | VOZ_E_INTERFACES.md; R60/R61. A referência F.R.I.D.A.Y. é experiência, não clonagem. |
| Intuition | F07 tarefas explícitas; F08 Sentinela por sinais autorizados; F12 refinamento; F09/F11 adicionam fontes previamente autorizadas. | R46/R48/R62/R63. Não vigiar, insistir ou executar sem autorização. |
| Fragmentada | F09.2 após Code/baseline estáveis: prova de conceito isolada com duas competências, mesma identidade e permissões; F13 comparação. | R64/R65. Adoção somente após análise e aprovação; agente único continua baseline. |

**Reservas não priorizadas:** Athena Vision (visão pontual da tela, eventualmente autorizada) e Athena Time Capsule (linha do tempo de conquistas, retenção/proveniência a discutir). Não atribuir marco, criar coleta ou antecipar tecnologia. F10 continua válido para arquivos/fotos explicitamente fornecidos, não autoriza Vision.

**Ordem de prioridade:** F00 integral → F01 segura → F02 funcionamento e personalidade → F03 memória. Nenhuma ideia aprovada aumenta o escopo da preparação. A voz natural é requisito importante do F05, não deve ser adiada por um spike de multiagentes ou refinamento cosmético. Auto-conhecimento mínimo integra contratos já previstos na F01, sem novo subsistema. Datas, motor, parâmetros de UX e adoção técnica permanecem decisões abertas.

## Próximas entregas, na prática (iniciar por F00)
### F00.1 — preparar o ambiente e retomar o Git
- Executar lotes F00-A a F00-G no chat de preparação (PROMPT_CHAT_PREPARACAO.md e PREPARACAO_AMBIENTE.md). PC recém-formatado: começar por segurança, inventário, instalações oficiais e versões compatíveis. Depois Git/venv, Ollama/GPU, agentes e ferramentas; configurar CI/checkpoints só mediante autorização. Cotas opcionais e benefícios indisponíveis não bloqueiam trabalho local.
- Uma vez concluído F00, entregar STATUS atualizado, evidência de baseline/restauração e comandos de trabalho ao implementador. Não desenvolver código durante a preparação.
- Base verificada nesta elaboração: dc4c8cd, 47 arquivos, 10 commits. Confirmar HEAD e integridade no novo PC; manter histórico remoto intacto.
- Após revisar segurança do novo ambiente e acessos, criar cópia de trabalho / branch de reconstrução local com autorização. Não restaurar segredos ou dados antigos.
- Inspecionar .gitignore e histórico localmente; preparar ambiente e testes sintéticos sem externa. Rodar baseline existente uma vez: quantidades de casos e falhas podem divergir dos 272 históricos; classificar dependências/Windows vs bug.
- Preservar acervo e backup de base em destino privado autorizado. Não fazer push automático a partir de repositório público ou sem revisão de segredos.
- Documento de saída único: STATUS.md atualizado com SHA, versões, contagens, resultados e impedimentos.

### F01.1 — política e intenção + portão de rede
**Primeiro trabalho de código depois do F00.**
- Não começar pela memória avançada nem pelo avatar completo. Base contém funcionamento útil, porém diário cru, estado global de privacidade e rede não uniformemente filtrada.
- Definir interfaces de classificação, evidência lexical, autorização por turno e destino; permitir apenas operações inequívocas. Implementar Lexicon mínimo em funções puras e poucos recursos versionados. Preservar identidade do texto.
- Testar no fluxo de consulta/URL com transporte simulado: consulta principal e reserva, redirecionamento, enriquecimento, URL canônica, DNS, chamada direta e concorrente; negar por falta de contexto e não confundir datas/IDs com telefone. Bloqueio de rede interna e limites conhecidos. Nenhuma ida à rede real nem log com argumentos protegidos.
- Introduzir resultado tipado e sanitização mínima onde a fatia entrega dados. Como recorte mínimo de Self-Awareness, derivar disponibilidade/escopo das ferramentas existentes, consultar autorização no executor, comunicar somente o estado verificável (incluindo não tentado/sem confirmação). Sem subsistema novo nem mudança de arquitetura sem ratificação; R58/R59. Manter histórico e diário v1 isolados/desligados no modo protegido até persistência segura.
- Documentar F-ADR-001/003/004 para aprovação; R05–R09/R24/R30/R33/R35/R53/R54/R56 pertinentes.

### F01.2 — durabilidade e banco
- Comparar alternativas numa prova de conceito breve: SQLite canônico para eventos/fatos/exclusões/pendências versus diário v2+SQLite histórico. Um único caso gravar→ler→esquecer, crash/rollback/reserva: confirmar critérios antes de escolha.
- Ratificar F-ADR-002. Não manter os dois armazenamentos de verdade por hábito. Reusar código 895fe5d seletivamente após resolver contratos; implementar N3/N4 e segurança de aliases/documentos, retenção, exportação e legado. Usar testes originais e R10–R23. N3 existe na fonte recuperada, N4 não.
- Não importar diário real. Tornar durabilidade explícita, origem atômica e pendências sobreviventes ao reinício. Provar fronteira de leitura e revalidação. Preservar semântica de tombstone; não reaplicar versões vulneráveis.
- Estado atômico; sanitização de mensagens, histórico, saída e logs, D5 por chamada de modelo; integrar falha segura. R24/R27/R30/R31/R33. A fatia pode usar apenas valores comuns sintéticos e executor simulado; não habilitar captura produtiva até F03.
- Fechar F01 com suíte e revisão do risco transversal, sem tentar reproduzir a contagem de 1.803 testes.

### F02.1 — primeira Athena nova funcionando com a base antiga
- Reutilizar cerebro/estado/prompt, MemoriaCurta e terminal/servidor; trocar interfaces pelas seguras, adicionar adaptação de eventos.
- Rodar Gemma real apenas em ambiente local aprovado, sem conteúdo privado e sem rede externa. Benchmark diálogo sem ferramenta, consulta simulada, seguimento, falha e saída; avaliar personagem sem mexer na personalidade por cada erro.
- Opcional: habilitar busca real só após critérios R05–R09 e auditoria obrigatória conforme AGENTS aprovado e autorização de custo se necessária. Servidor somente loopback até revisão/autorização de acesso remoto.
- Resultado: voltar a conversar, testar e usar uma Athena básica de qualidade durante o restante do projeto.

### F03.1 — reconstruir a memória útil
- Captura explícita de fato comum, consentimento atual e origem confirmada.
- Recuperação lexical por assunto com proveniência, abstenção e recusa; limite D7 e D5. Não copiar patch 3B.2 sem tratar seus defeitos.
- Correção e esquecimento pelo mesmo executor/política; identidade e versões; não aproximar alvo destrutivo; impedir reingestão de valor esquecido e propagação para caches/histórico.
- Recall e Explain simples cedo; revisão de reservas e falhas sob trava. Regressões F1–F6 e invariantes concorrentes, não só rota feliz.
- Só depois avançar sugestões de memória semântica e aprendizado supervisionado.

### F05 — voz expressiva funcional
Seguir VOZ_E_INTERFACES.md. Selecionar motor e voz licenciada após benchmark local, não pela marca. Oferecer ativação voluntária, controles de fala, pausa/silêncio, fallback textual e áudio sanitizado. Avaliar naturalidade e clareza em PT-BR, humor, estudo e alerta, além de desempenho; não declarar requisito concluído se só a inteligibilidade passou.

### F08/F12 — Intuition e presença dupla
F08 começa com poucas fontes/eventos opt-in, razão e estado observáveis, controle de frequência e revogação, sem LLM em monitoramento contínuo. F12 só amplia após evidência de oportunidade/benefício e controles consistentes entre canais. Não executar ações sensíveis por sugestão ou coletar tela/microfone permanentemente. R62/R63.

### F09.2 — Athena Fragmentada (pesquisa, adoção condicionada)
Após F09 funcional, propor spike isolado de duas competências e interface única. Comparar com agente único sob mesmo orçamento; rastrear fontes, falhas e divergências, revalidar permissões por subtarefa e antes de cada efeito; medir qualidade/tokens/latência/RAM/VRAM, R64/R65. Começar com mesma instância ou ferramentas determinísticas/sequenciais. Se não houver ganho, não ampliar arquitetura. Este subitem não bloqueia F09 nem marcos posteriores enquanto não demonstrada a necessidade.

## Definição de pronto por marco
1. Escopo e decisões ratificadas; só contratos aplicáveis, sem criar bloqueios especulativos.
2. Testes positivos, negativos e falha injetada; suíte integral final da árvore; risco residual honesto.
3. Revisor independente para segurança/integração quando necessário; política obrigatória de auditoria não é dispensada por falta de cota (escopo ou adiamento explícito).
4. Usuário aprova commit/push (pode autorizar antecipadamente um escopo e branch privada); checkpoints pequenos, sem segredos, sem acumular trabalho só local; verificar hash remoto, restauração e atualizar STATUS. Main por merge aprovado, após critérios e checks válidos.
5. Nova tarefa recebe STATUS + seção de arquitetura + IDs dos testes, não o dossiê inteiro. Estudo pessoal não é gate.
