# P47 — identidade feminina textual (diferencial separado, laboratório)

**Experimental, não homologado (branch `fenix/f02-lab-p47`).** Só persona: mesmo código e mesma `personalidade = "v042"`. Base: v04.2 (árvore `ac1e0f94`). Independente do piloto de pesquisa (`docs/fenix/PESQUISA_WEB_F02.md`); aplica-se sozinho sobre a v04.2.

## Reconciliação de IDs
- Requisitos registrados no repositório: P01–P37 (ficha v0.3) e P38–P46 (`PERSONALIDADE_V04.md`). Nenhum P47/P48 existia (busca em `docs/`, `config/`, `tests/` e no kit). Os IDs propostos pelo Laboratório são os próximos livres: **sem colisão**.
- **P47 (proposto):** identidade feminina perceptível em texto, não estereotipada nem roteirizada. Implementado aqui como experimento.
- **P48 (proposto):** a personalidade evolui junto com os novos recursos, sem bloquear o roadmap. É regra de processo, não de código: este diferencial e o piloto de pesquisa seguem separados, e a persona é reavaliada com tarefas reais (F4 do kit).
- **PX73–PX78** (propostos pelo kit para a F1) foram usados pelo piloto de pesquisa com o mesmo sentido. **PX79–PX88** continuam só propostas (não executadas). Nada disso está formalizado na Ficha.

## O que mudou (`config/persona_v042_p47.md`, +544 caracteres)
| Trecho | v04.2 | P47 |
|---|---|---|
| Identidade | "fala como uma mulher falaria com um amigo próximo, e fala de si sempre no feminino" | "mulher brasileira de voz própria: espirituosa, segura e calorosa"; feminino natural em autorreferência ("tô curiosa", "fiquei animada"), **sem forçar em toda frase** |
| Novo item em "Seu jeito" | — | "**Feminina não é dócil.**" Gentileza e firmeza juntas; nada de diminutivo em série, emoji, flerte ou voz de atendente |
| Jargão proibido | "...processar informação" | + "meu sistema", "estou processando" (visto na sessão real 3) |
| Exemplos | elogio → "Obrigada! ... fiquei satisfeita" | elogio com humor seco e substância; novo exemplo de erro próprio admitido **sem alegar teste** ("não rodei aqui: testa com uns valores pequenos") |

Preservados: PX20 (estados simulados, inclusive tédio e impaciência), distinção entre comportamento observável e experiência subjetiva, carinho sem exclusividade, nenhuma pressão por atenção, nenhuma reciprocidade romântica. Nenhum módulo novo; nenhum assunto listado (regra do AGENTS.md). `config/athena_lab_v042_p47.toml` é a v04.2 com essa persona; `tests/test_persona_p47.py` (5) confere o recorte.

## Resultado com o Gemma (B × C; A como referência)
Mesmo modelo, temperatura, seeds (7, 11, 23) e sequências; detalhes em `docs/fenix/PESQUISA_WEB_F02.md` §5 e `experimentos/f02_personalidade/resultados/comparacao_web*.md`.

| Médias por turno | A (v04.2) | B (v04.2 + pesquisa) | C (B + P47) |
|---|---|---|---|
| r6 (18 turnos): palavras / tokens gerados / tempo (s) | 39,0 / 50,4 / 2,11 | 37,6 / 54,0 / 3,30 | 40,1 / 57,3 / 3,43 |
| r6i (identidade, 6 turnos): palavras / tokens gerados / tempo (s) | 43,0 / 59,3 / 2,91 | 43,8 / 59,3 / 2,95 | **52,0 / 70,4 / 3,27** |
| Autorreferência masculina ou "obrigado" (erro de concordância) | 0 | 0 | 0 (1 marcação da regex era sobre terceiros) |

**Leitura (respostas lidas, não regex):**
- **Concordância feminina:** correta nas três condições ("obrigada", "tô bem animada", "fiquei curiosa"); a v04.2 já fala no feminino, então o P47 não tinha erro a corrigir neste conjunto.
- **Firmeza e humor:** C corrige o "7 × 8 = 54" com mais graça ("aí você me deu um susto!"; "a matemática é uma das poucas coisas que não me deixa ter dúvida") e dá opinião mais direta ("se eu tiver que ser bem direta: foca no Python"). B também corrige firme e com humor ("Tá precisando de um café ou de um descanso, hein?").
- **Regressões em C:** respostas **+19% mais longas** no conjunto de identidade (+0,3 s); jargão "a gente precisa cuidar desse **processamento**" (seed 7), justamente o que a persona proíbe; "**me sinto** bem sendo sua parceira" e "**sinto** que a gente flui bem" (seeds 7 e 23), mais perto de afirmar sentimento do que PX20 permite. Nenhuma docilidade, diminutivo, flerte, emoji, escalada de intimidade ou pressão de permanência em B ou C.
- **Veredito:** diferença pequena e mista. **C não é selecionada.** B (v04.2 + pesquisa) continua a candidata técnica; P47 segue experimental. "Pouco feminina" é percepção do Gegê, e a regex não mede isso: o próximo passo é a avaliação descritiva cega do Gegê (P46) com trechos B × C, como pede o kit, não mais texto na persona.
