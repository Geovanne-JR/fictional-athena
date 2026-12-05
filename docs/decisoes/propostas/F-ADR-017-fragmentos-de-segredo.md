# F-ADR-017 — Fragmentos de valores protegidos na fronteira de saída (F12, 05/12/2026)

Estado: **proposta + implementação experimental** (toca o Privacy Core → entra no P2).

## Problema (comprovado na F11)
`tests/test_streaming_fronteira.py` tinha 2 testes `xfail(strict=True)`: com um CPF e uma senha **conhecidos da sessão**,
o modelo podia escrever "A primeira parte é 529.982. Depois vem a segunda: 247-25." e as duas metades saíam sem máscara,
mesmo com a retenção da rodada inteira.

## Causa estrutural
O reconhecimento de valores conhecidos (`privacidade._conhecidos`) é de **igualdade**: `literal` procura o valor inteiro
(`str.find`) e `documento` procura a forma alfanumérica inteira e contígua. Não existe, no Privacy Core, a noção de
**parte** de um valor protegido. A retenção não muda isso: ela só garante que a decisão é tomada sobre o texto inteiro;
se a regra de decisão não reconhece partes, reter não ajuda. Não é falta de regex: é falta de uma relação "é fragmento de".

## Proposta do Claude (escrita ANTES de ler a do Codex)
1. **Onde (DECISÃO FINAL, após a comparação):** só em `sanitizar_saida` — a fronteira da resposta, que roda sobre a
   rodada retida (e cujo resultado é o que vai para o histórico, provado pelo teste integrado). A proposta inicial
   incluía também o `sanitizar` genérico; foi **revertida** (ele recebe consultas autorizadas e erros). **Não** em `reconhecer()`, que alimenta decisões de captura, consulta e URL — lá um fragmento
   não pode virar motivo de recusa sem estudo próprio.
2. **Quais valores:** só os CONHECIDOS da sessão (registro em RAM) das classes **RESTRITO e SEGREDO** (`documento` e
   `literal`). Valores PESSOAIS (nome, telefone, e-mail) ficam fora: a saída não os mascara hoje.
3. **Unidade de comparação (token):** sequência ASCII alfanumérica com separadores internos únicos `._/-`
   (`529.982`, `q2-ZZ1`). Espaço separa tokens (não junta palavras comuns).
4. **Equivalência:** forma compacta (sem separadores) e sem diferença de maiúsculas — a mesma do `documento`.
5. **Regra:** um token é fragmento do valor `K` se sua forma compacta `F` é **substring** de `K`, contém **pelo menos
   um dígito** e `len(F) >= max(4, ceil(len(K)/3))`. O token inteiro é mascarado com o mesmo marcador do valor.
6. **Falsos positivos:** um número comum só é mascarado se for, por acaso, pedaço longo (≥ 1/3) de um valor protegido
   conhecido. Portas, versões e hashes não relacionados não casam. Palavras sem dígito nunca são fragmento.

## Limites (o que NÃO é prometido)
- Fragmentos menores que 1/3 do valor (ou de menos de 4 caracteres), ou sem dígito (senha só de letras partida).
- Fragmentos separados por **espaços** em pedaços curtos, escritos por extenso ("cinco dois nove"), embaralhados,
  codificados (base64, hex de outro valor) ou cujo token traz caracteres extras colados.
- Colisão: um token técnico (porta, versão, número) que seja trecho longo de um valor protegido conhecido vira marcador.
- Valores que a sessão NÃO conhece (sem registro) — continuam só com os detectores de formato.
- Streaming de texto livre continua NÃO adotado (F-ADR-014).

## Comparação com a proposta do Codex (independente, material embutido, somente leitura)
| Ponto | Claude | Codex | Decisão |
|---|---|---|---|
| Causa | regra de igualdade; falta a relação "é parte de" | idem (`str.find` e `_ocorrencias_compactas` exigem contiguidade) | **convergem** |
| Regra | cada token que é parte (≥ 4, ≥ 1/3 do valor, com dígito) é mascarado sozinho | **recompor pares**: prefixo + sufixo do MESMO corte, cada lado ≥ 4, na ordem, até 256 caracteres entre eles | **Claude**: o par deixa passar metade isolada, ordem invertida e 3 pedaços — todos vazamentos parciais reais |
| Literais | sem diferença de caixa (equivalência do documento) | caixa e pontuação exatas | **Claude** (mascara mais; o custo é só falso positivo) |
| Onde | `sanitizar_saida` **e** `sanitizar` | só `sanitizar_saida`; o `sanitizar` genérico recebe também consultas autorizadas e erros | **Codex** — revertido no `sanitizar`; o histórico já guarda o texto retido e mascarado (teste integrado) |
| Falha do detector | caminho seguro existente | idem, com teste explícito | **Codex** (teste `test_falha_do_detector_novo_nao_entrega_texto_cru`) |
| Testes | positivos + limites | negativos: identificador colado, ordem invertida, chaves diferentes, isolamento de `reconhecer()` | **Codex** — incorporados |

Falso positivo assumido: um número de ≥ 4 dígitos que seja, por acaso, trecho longo (≥ 1/3) de um CPF/documento/senha
**conhecido da sessão** sai como marcador. Para um CPF, a chance de um número aleatório de 4 dígitos ser um dos 8
trechos é ~0,08%.

## Revisão do Codex da implementação (6 achados, todos aceitos)
1. Fragmento colado num e-mail podia promover o e-mail inteiro a RESTRITO na fusão → PESSOAL sai antes da fusão dos
   fragmentos (o comportamento antigo, sem fragmentos, é idêntico). Teste: `5299@exemplo.com`.
2. Custo no limite (`MAX_TEXTO`) → `_apagar` em uma passagem (`join`), decisão por token memorizada, limites
   pré-calculados. Medido: ~0,3 s com ~40 mil casamentos e com 25 mil tokens distintos.
3. Ordem do registro decidia o marcador → alvos ordenados por gravidade. Teste nas duas ordens.
4. Asserções frouxas → saídas EXATAS; o teste integrado confere que a rodada foi gravada (com a prosa e os marcadores).
5. Seção "Onde" ambígua → corrigida acima.
6. Colisão com token técnico (porta `8080` contida num segredo conhecido) → falso positivo assumido, com teste.

## Testes (`tests/test_streaming_fronteira.py`)
As 2 falhas esperadas da F11 viraram regressões aprovadas (`test_metades_separadas_por_palavras_sao_mascaradas_e_a_prosa_fica`);
outras fragmentações, limites de 4 e de 1/3, 6 controles positivos (portas, versões, hash, datas, conversa), limite
documentado (senha sem dígito), nome pessoal mantido, isolamento de `reconhecer`/`sanitizar`, falha do detector e o
caminho integrado (resposta e histórico mascarados).
