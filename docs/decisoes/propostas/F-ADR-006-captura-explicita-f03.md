# F-ADR-006 (PROPOSTA) — F03.1: captura explícita no armazém canônico

**Estado:** proposta, não ratificada, não auditada. Branch `fenix/f03-memoria` sobre a fundação homologada `73613e0` (+ F01.2 r5). Memória **desligada por padrão** (`[memoria] captura`, só `true` explícito liga); só dados sintéticos. Depende de F-ADR-002 (armazém, I1–I8), F-ADR-003 (contexto de turno, resultado tipado) e F-ADR-004 (Lexicon).

## Problema
O armazém da F01.2 existe e foi auditado, mas não está ligado ao núcleo. O primeiro incremento da F03 é gravar, a pedido explícito, um fato comum ("Anota que estou estudando estruturas de dados."), com consentimento atual, proveniência, desfecho verdadeiro e nenhuma captura inferida (R16, R17, R09).

## Opções (análise independente do Codex, material embutido, somente leitura)
1. **Intenção `ANOTAR` no roteador + execução síncrona no núcleo** — reaproveita `_pedido_atual`/`_impedimentos` (negação, hipótese, condição, retratação, citação), decide antes de qualquer geração e testa cada parte separadamente.
2. **`@ferramenta` chamada pelo modelo** — reaproveita o executor, mas a mesma autorização determinística continua necessária, com uma rodada a mais e riscos de argumentos inventados ou chamadas induzidas por memória.
3. **Módulo próprio de política** — útil quando captura, correção e recuperação compartilharem mais regras; cedo demais para uma fatia.

## Escolha
Opção 1 (recomendação do Codex, aceita):
- `lexico`: listas `pedido_anotacao`, `fatos_comuns` (**lista positiva** de molduras: estudo, leitura, projeto, preferência) e `temas_sensiveis` (saúde, religião, sexualidade, política, dinheiro, senha, biometria…), e categoria `escrita` nas alegações de execução (só no recurso, não no piso, como no H1 do laboratório).
- `roteador`: intenção `ANOTAR`, com a mesma gramática de pedido atual dos outros pedidos.
- `privacidade.decidir_captura`: política central. Pedido único, atual e inequívoco. Mensagem sem pergunta, hipótese, condição, retratação, citação ou proibição (na mensagem inteira). Um só fato, curto (≤ 100), sem negação, começando por moldura admitida, sem tema sensível e sem achado do Privacy Core. Qualquer erro fecha.
- `persistencia.Armazem.gravar_fato`: chave opaca `f1-` + HMAC (domínio `chave-fato-v1`) do valor normalizado `n1`, pelo MESMO `gravar` (I1, I7, I8, tombstone). Chave ocupada ⇒ mesmo valor ⇒ `CONFIRMADO` com `ja_existia`.
- `nucleo._capturar`: antes da geração; armazém aberto sob demanda e reutilizado na sessão, com trava (servidor web); `Resultado` real vai para o Outcome Verifier ("anotei" exige `gravacao`); aviso verdadeiro no `[contexto]`; evento só com metadados; `dormir()` fecha o armazém.

**Divergência registrada:** o Codex sugeriu que a confirmação da captura saísse por texto fixo do núcleo, sem passar pelo modelo. Foi mantida a resposta do modelo, com aviso verdadeiro e retenção de "anotei" sem gravação, para não apagar a personalidade nesse turno. Reavaliar se a avaliação ao vivo mostrar paráfrases enganosas que o verificador não pega (limite conhecido: a evidência lexical comprova que houve gravação, não QUAL fato a paráfrase diz ter gravado).

## Limites
- A lista positiva é conservadora: fatos comuns fora dela são recusados ("por enquanto só guardo fatos simples...").
- `temas_sensiveis` é uma lista de categorias, não um classificador; a lista positiva é a primeira barreira.
- Variantes não normalizadas continuam fatos distintos (I3).
- O valor do fato fica em claro no banco, como em todo fato da F01.2; a origem fica só como HMAC.
- Sem recuperação pelo modelo nesta fatia (F03.2).

## Para ratificar
Revisão independente (Codex) e auditoria (AGENTS.md: toca dados persistentes) antes de qualquer uso com dados reais; decisão do Gegê.
