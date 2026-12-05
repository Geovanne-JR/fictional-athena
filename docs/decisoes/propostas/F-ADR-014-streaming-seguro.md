# F-ADR-014 — Streaming progressivo seguro? (desempenho percebido)

**Estado:** proposta do Claude (05/12/2026), escrita ANTES da contraproposta independente do Codex. Regra do dono: não reduzir as proteções para ganhar velocidade; se não houver solução segura, manter a retenção atual e documentar.

## Fatos medidos (DESEMPENHO.md, AVALIACAO_FRAGMENTADA.md)
- Turno quente: 1ª palavra do MODELO ~0,5 s; turno inteiro 2,3–5 s (mediana de 4,0 s em respostas de ~120 tokens a ~35 tok/s).
- A `RetencaoDaRodada` (F01.1 r3) segura a rodada inteira, sanitiza o CONJUNTO (pega segredo partido entre frases, CPF em pedaços, senha composta) e confere as alegações frase a frase. Por isso a 1ª palavra NA TELA chega junto com o fim da geração.
- Prompt de ~2.300 tokens com o cache KV quente: a avaliação custa ~0,2–0,5 s; o grosso é a GERAÇÃO.

## Opções
| Opção | Ganho estimado | O que acontece com as garantias |
|---|---|---|
| S0 retenção atual | — | todas mantidas |
| S1 liberar frase a frase com janela de antecipação W (a frase k só sai quando o texto já passou de fim(k)+W, sanitizado em bloco) | 1ª frase em ~1 s em vez de ~4 s | segredo partido em pedaços MAIS distantes que W escapa: quebra a garantia do conjunto |
| S2 = S1 só em turno "limpo" (sem ferramenta, sem fato em jogo, sem valor protegido conhecido na sessão, sem pesquisa) + parar de liberar na 1ª frase retida | idem nos turnos de conversa | mesma brecha de S1, só que mais rara; o "já liberado" não volta |
| S3 texto provisório substituído depois | o maior | exibe texto NÃO conferido: viola a regra; rejeitada |
| S4 sem streaming, mas latência percebida menor (presença "pensando" imediata, voz começando na 1ª frase JÁ liberada da rodada inteira, respostas curtas por padrão na conversa) | parcial | todas mantidas |

## Proposta
**Manter S0.** As opções S1 e S2 trocam uma garantia demonstrada (sanitização do conjunto) por velocidade, e o dono vetou essa troca. Adotar **S4**, que não toca na fronteira:
1. A presença já mostra "pensando/respondendo" imediatamente (feito).
2. A voz já começa a falar quando a rodada é liberada, frase a frase (a síntese do 1º trecho começa antes de o texto inteiro ser falado).
3. Medir o custo do prompt por componente (persona, `[contexto]`, histórico) para cortar o que não paga o próprio custo, sem mexer na fronteira.

## Contraproposta do Codex (05/12) e escolha
Parecer: `checkpoints/revisoes-codex/f11/parecer-streaming.md`. O Codex **convergiu**: manter a retenção para texto livre. Adotado dele:
- **Progresso da aplicação**, com mensagens de catálogo fixas, sem texto do modelo, de argumentos ou de memória (a presença do HUD já faz isso).
- **Protocolo fechado** (catálogo de mensagens escolhidas pela aplicação a partir de resultados confirmados) como o único caminho futuro para antecipar CONTEÚDO.
- **Método de aceitação de qualquer streaming:** comparar CADA prefixo observado com o que a decisão da rodada inteira autoriza.
- Medir geração, fronteira e entrega em separado.

## Medições (`scripts/desempenho/composicao_prompt.py`)
- **Fronteira de exibição** (sanitização do conjunto + alegações) numa resposta de 120 tokens: **21 ms (p50), 30 ms (p95)**. A proteção não é o gargalo.
- **System prompt:** 1.976 tokens (base) e 1.645 (v04.2), ambos no cache KV.
- **`[contexto]`:** 61 tokens (base) e 182 (v04.2).
- **Histórico:** ~135 tokens depois de 10 turnos curtos.
- O atraso visível é ESPERAR A GERAÇÃO INTEIRA (~3 s para 120 tokens a ~35 tok/s). Respostas mais curtas na conversa é o ganho seguro, e é decisão de persona, sem mudar código.

## Achado adversarial (`tests/test_streaming_fronteira.py`)
1. Valor protegido partido em PEDAÇOS ADJACENTES: a retenção mascara, mas um streaming por pedaço já teria mostrado a 1ª metade. Confirma a decisão.
2. **Limite REAL da retenção atual:** metades de um CPF ou senha separadas por PALAVRAS, em frases diferentes, **vazam mesmo com a retenção**. A garantia "segredo entre frases" vale para os pedaços adjacentes, não para os separados.
   - Está registrado como falha esperada estrita (`xfail(strict=True)`): quem corrigir vê o teste passar e precisa tirar a marca.
   - Correção proposta para a auditoria: o Privacy Core reconhecer FRAGMENTOS de valores protegidos JÁ CONHECIDOS na sessão (registro), com tamanho mínimo para não gerar falso positivo.

Reabrir S2 só com: (a) um teste adversarial de segredo partido em distâncias > W que prove a detecção por outro meio (por exemplo, o registro da sessão reconhecendo fragmentos de valores CONHECIDOS); (b) a avaliação do Bob.
