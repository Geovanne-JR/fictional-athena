# AVE-B — Diretor de Expressividade Contextual

Proposta independente de Codex para J2. Base documental: código e documentos reproduzidos na solicitação e resumo do dono. O relatório AVE-REL-001 não estava disponível para conferência.

## Decisão

Começar com A, um redutor determinístico de apresentação. A Athena já tem personalidade, motor emocional e um diretor que arbitra manifestações visuais pela evidência do turno. O primeiro experimento deve responder se compartilhar uma direção entre texto aprovado, voz e rosto melhora a conversa mantendo a identidade. Um segundo agente acrescentaria uma variável antes de sabermos a resposta.

Manter C como comparação de laboratório. Uma sugestão curta do próprio Gemma pode ajudar a distinguir, por exemplo, uma descoberta de uma explicação rotineira. O ganho precisa aparecer em comparação pareada com A. B serve como referência de pesquisa sobre a capacidade de direção do modelo. Toda variante continua sujeita às fronteiras de conteúdo, autorização e evidência da Athena.

## Fluxo e propriedade dos dados

1. Personalidade, MotorEmocional e Cognitive Router participam da construção da resposta. Em uma integração futura, mapear apenas sinais categóricos já disponíveis, por exemplo ato explicativo ou acolhedor. Os trechos fornecidos mostram métodos de calibração e diretiva, mas não especificam um evento público de ato social. A bancada não chama esses métodos nem infere um contrato do Router.
2. A retenção da rodada libera o conteúdo após sanitização do Privacy Core e conferência do Outcome Verifier. A origem confiável vincula a publicação final a sessão, turno e resposta. Somente o adaptador interno recebe essa publicação. Um rótulo de canal ou um identificador enviado por um cliente é insuficiente para comprovar a origem.
3. O diretor recebe a chave da resposta, sinais categóricos e o estado projetado. Em C, recebe também uma sugestão opcional, separada da prosa. Produz metadados de interpretação. O texto aprovado segue diretamente da retenção para o adaptador de fala.
4. A voz recebe a realização oral aprovada e um estilo suportado. O avatar recebe uma intenção social de baixa prioridade. O HUD conserva sessão, fase, operações e desfechos vindos da projeção. A representação pode exibir um aviso local sobre falha de voz.
5. `EstadoVoz` volta pela `Projecao`. O avatar só entra na camada de áudio a partir da evidência de reprodução, com a ponte visual entre trechos já prevista em `reacoes.py`.

## Contrato proposto, versão 1

| Campo | Tipo e domínio | Quem define e quando expira |
|---|---|---|
| `chave` | `ChaveResposta(sessao: str, turno: str, resposta: str)` | A origem confiável associa identificadores opacos à publicação imutável. Uma revisão do conteúdo exige nova identidade. |
| `versao` | Inteiro fixo `1` | Versão do contrato local. Uma futura fronteira serializada deve rejeitar versão desconhecida. |
| `perfil` | Identificador versionado | Escolhido pelo laboratório e fixado antes da rodada. A bancada usa `simulado-ptbr-v1`. |
| `estilo` | `explicativo`, `acolhedor`, `cauteloso` | Direção comunicativa. O adaptador mapeia o subconjunto suportado pelo motor. |
| `intensidade` | `baixa`, `media` | Limite de interpretação. Discreto e silencioso impõem `baixa`. Volume é controle independente. |
| `ritmo` | `regular`, `pausado` | Pedido categórico. A calibração acústica é específica do perfil. |
| `reacao` | `acolhedora`, `curiosa`, `seria`, `eureka` | Vocabulário de sugestão. `eureka` mapeia para o ID artístico existente `curiosa`. |
| `origem` | `regra`, `gemma_limitado`, `estado_operacional` | Atribuída pelo redutor após validação. O modelo não fornece a própria procedência. |

A sugestão opcional carrega apenas os quatro campos de interpretação. O chamador confiável associa a chave ao envelope. Campos extras, texto livre, comandos, estilos desconhecidos e chaves divergentes são descartados. Omissão, erro ou atraso da sugestão deixam A disponível no prazo normal da fala. A PoC congela a sugestão na admissão e aceita uma publicação por bancada.

A intenção não contém texto, SSML, nome de ferramenta, autorização de escuta, evidência, caminho de mídia ou estado `falando`. Intensidade tampouco controla permissões, volume ou perfil vocal. A integração deve consumir respostas liberadas mesmo quando não houver sugestão.

## Comparação das três alternativas

| Critério | A — estados existentes | B — direção do Gemma | C — sugestão e limites locais |
|---|---|---|---|
| Complexidade | Um mapeamento local, testável por tabela | Esquema de saída, separação da prosa e tratamento de geração incompleta | Esquema de B mais arbitragem explícita e retorno a A |
| Consistência | Mesmos sinais produzem a mesma direção | A escolha pode variar com contexto e geração | A escolha pode variar dentro de um vocabulário e de limites reproduzíveis |
| Naturalidade esperada | Boa referência para acolhimento, explicação e cautela. Pode perder nuances entre dois turnos semelhantes | Pode captar humor e descoberta. Também pode superinterpretar uma frase | Permite testar se as nuances de B sobrevivem aos limites e à realização pelo mesmo motor |
| Latência | Sem inferência adicional. Medir o custo do redutor | Na mesma geração, há tokens adicionais e possivelmente espera pelo fechamento da estrutura. Uma segunda chamada acrescentaria outra etapa crítica | Mesma geração opcional. Uma pista atrasada perde a janela, sem segurar a voz |
| Contexto e KV | Nenhum token adicional para direção | Esquema e saída competem pelo contexto. Mudar o início do prompt entre turnos pode reduzir reaproveitamento de prefixo | Esquema fixo e curto na variante experimental. Sinais dinâmicos entram em `[contexto]`. A validação local não consome tokens |
| Falha característica | Tom repetitivo | Estrutura inválida ou tom convicto diante de uma operação pendente | Regras podem neutralizar toda a vantagem do modelo. Medir a frequência desse caso |

O system prompt permanece estático. Se B/C forem medidos, congelar template e versão do esquema por variante, manter o dinâmico em `[contexto]`, limitar a saída estruturada e impedir sua inclusão no texto falável ou no histórico como fala da Athena. Não pressupor reutilização efetiva do KV pelo Ollama nem confundir tokens processados com bytes de VRAM reservados.

**Resultado publicado.** Kwon e colaboradores descrevem a evolução do cache KV durante a geração e avaliam a gestão de memória no vLLM. O artigo fundamenta a distinção entre comprimento de sequência e gestão do cache. Os números de desempenho daquele sistema não medem a Athena. [Kwon et al., SOSP 2023](https://arxiv.org/abs/2309.06180)

## Descoberta, pesquisa e evidência

Considere a resposta aprovada “Esses dois padrões coincidem.” O Gemma pode sugerir `eureka`. Em repouso e sem conflito operacional, isso permite `curiosa`. O texto continua igual. Não há evento de busca, fonte, leitura, confirmação nem mudança de capacidade.

Se houver somente anúncio de `buscar_web`, a bancada escolhe cautela enquanto falta desfecho. Se chegar recusa, a projeção pode produzir o pulso `recusa`. Se chegar desfecho confirmado, o diretor existente pode produzir `confirmacao`. Fontes recebidas podem produzir o pulso `fontes`. Uma busca confirmada continua insuficiente para alegar leitura da página. A distinção entre essas evidências pertence ao verificador. O `fim` do turno, por si, tampouco confirma uma ferramenta.

Prioridade visual existente: indisponibilidade ou erro do turno, áudio, pulso, fase, intenção social, neutra. A bancada também limita a prosódia quando existe operação pendente, recusada, indisponível ou falha. O critério conservador considera o histórico do turno inteiro. Em turnos com várias operações, isso pode deixar uma resposta cautelosa por mais tempo que o desejado. Uma futura associação por operação e resposta exige correlação confiável.

## Experimento e critério de decisão

Usar o mesmo corpus sintético, texto aprovado, perfil, motor, volume e equipamento. Incluir descoberta sem ferramenta, anúncio pendente, recusa, explicação técnica, erro durante a fala e conversa acolhedora. Comparar A e C com ordem contrabalançada e rótulos ocultos ao avaliador quando a avaliação auditiva estiver autorizada. Registrar naturalidade PT-BR, estabilidade da identidade, adequação ao contexto e artefatos separadamente.

Contar pistas aceitas, inválidas, atrasadas e substituídas por estado operacional. Medir tokens de entrada e saída, tempo até publicação validada e até o primeiro trecho tocado, em execuções frias e aquecidas. Se o motor só realiza `neutro` e `alerta`, medir a arbitragem e adiar conclusões sobre ritmo ou naturalidade.

Manter A se C não trouxer preferência auditiva reproduzível ou se piorar latência, identidade ou coerência operacional. Qualquer fala sem publicação aprovada ou confirmação visual gerada por sugestão reprova a variante. Esta entrega contém o experimento sintético e seus testes, sem resultados de execução local.
