# F-ADR-003 — Contexto de turno, resultado tipado e Self-Awareness mínima

**Data:** 2026-11-27 · **Status:** **VIGENTE** — ratificada em 28/11/2026 (decisão 009) · **Marco:** Fênix F01.1 · **Decide:** Gegê

> Numeração provisória. Self-Awareness entra aqui como extensão mínima, conforme o adendo de produto de 26/11 e a `ARQUITETURA_FENIX.md` §9.1. Não é consciência nem um segundo modelo.

## Problema
- A autorização vinha de global (`definir_pedido_atual`), sem identidade de turno.
- `executar()` devolvia uma string JSON. "Não existe", "recusado", "falhou" e "deu certo" chegavam ao núcleo misturados, e `_falhou()` adivinhava o estado pelo texto.
- Nada impedia a resposta de afirmar "pesquisei" sem nenhuma busca confirmada.

## Opções
1. Manter a string e adicionar campos. Barato, mas o estado continua implícito.
2. **`Resultado` tipado devolvido pelo executor + contexto imutável por turno** (escolhida).
3. Event bus ou registro durável de operações. Fica para a F01.2/F03, quando houver persistência segura.

## Escolha
- `privacidade.abrir_turno(texto, registro)` cria um `ContextoTurno(id, registro, permissoes, impedimentos, valido)` imutável, passado explicitamente ao executor, ao portão e às threads de enriquecimento. Nada fica em `self` nem em global.
- `resultado.Resultado(ferramenta, desfecho, dados, motivo)` com `Desfecho` ∈ {nao_tentado, recusado, indisponivel, falhou, pendente, confirmado}. O desfecho vem de `ferramentas.interpretar()`, a partir do que a ferramenta devolveu, nunca do texto do modelo. `para_modelo()` inclui `desfecho` e, quando não confirmado, uma instrução honesta ("não diga que fez").
- O núcleo emite `Evento("desfecho", {nome, desfecho, motivo})` só com metadados. Os eventos `ferramenta` levam argumentos sanitizados.
- **Capacidades:** `ferramentas.capacidades()` resume o registro real (id, versão, saúde, saída externa, restrições). Internet aparece como `desconhecida`, porque não se afirma sem tentar. Sonda quebrada também vira `desconhecida`. A capacidade não concede permissão: o executor confere política, existência e `ativa` no momento do efeito.
- **Outcome Verifier:** `verificar_afirmacoes(resposta, resultados)` compara afirmações ("pesquisei", "olhei seu PC", "conferi") com os resultados confirmados do turno. Como o streaming não volta atrás, a divergência vira `Evento("aviso")` para a interface e um aviso no `[contexto]` do turno seguinte, uma vez só. Sem regeneração e sem segundo LLM.
- Avisos novos no `[contexto]`, sem tocar no system: busca automática **recusada** (diferente de "não achou"), internet desligada e afirmação sem evidência. A busca automática não é gerada quando o contexto está fechado.
- Ferramentas desligadas: um pedido de ferramenta do modelo vira `nao_tentado` e não executa.

## Limites
- `pendente` está no contrato, mas nenhuma ferramenta atual é assíncrona. Também não há persistência do desfecho entre reinícios (F01.2).
- O verificador cobre o vocabulário do recurso, não toda paráfrase. Sem recurso, não aponta divergência (não inventa).
- O texto já exibido não é retirado. A correção vem no aviso e no turno seguinte.
- O efeito no comportamento do Gemma (obedecer às instruções de desfecho) precisa de avaliação ao vivo no PC principal (F02).

## Testes
`tests/test_resultado.py` (40): capacidades, revogação entre seleção e executor, ferramenta inexistente ou desligada, estados distintos, verificador e integração com o núcleo (turno não contamina turno, modelo mandado buscar CPF, falha de proteção, internet desligada, diário). R35, R58 e R59 na parte pertinente à F01.1.

## Revisão r2 (27/11/2026, após o parecer independente do Codex)
- **Vigência do turno:** `ContextoTurno.vigencia` é a única parte mutável do contexto. `encerrar()` é chamado pelo núcleo ao fim da resposta (`finally`), e há expiração de 900 s. Contexto encerrado não decide nem libera (`turno_encerrado`).
- **Metadados só do registro:** eventos, desfechos e `tool_name` usam `nome_registrado()`; nome desconhecido vira `desconhecida`. Os argumentos do evento são só as chaves declaradas em `parametros`. Nada inventado pelo modelo é ecoado.
- **Falha parcial:** `ler_pagina` registra o efeito real de cada salto (`saltos`: requisitado / recusado / falhou, sem URL), e o evento traz `requisicoes_feitas`.
- **Evidência por operação:** `Resultado.evidencias` ⊆ {busca, leitura, pc}. Busca só conta como leitura quando trouxe o texto da página. "Li a página" exige leitura; "pesquisei" exige busca; "olhei na internet" aceita qualquer das duas.
- **Antes da exposição:** `FiltroDeSaida` segura o texto do modelo até o fim da frase (ou 600 caracteres) e só então decide. Frase que afirma uma operação sem resultado confirmado **até aquele ponto** não é exibida, inclusive em rodada intermediária, antes de a ferramenta rodar. O histórico guarda só o que foi exibido, e a interface recebe um aviso de retenção sem o conteúdo. Restrito e segredo reconhecidos saem mascarados (dado pessoal não). O canal de pensamento vai sem conteúdo. Isso substitui o "aviso depois + correção no turno seguinte" da r1.
- **Limite:** a granularidade é a frase (latência de uma frase no streaming). Não é a proteção completa de streaming do R24 (F01.2).

## Revisão r3 (27/11/2026, após a revisão diferencial da r2)
- **Evidência operacional:** `ler_pagina` só é `confirmado` com texto extraído (`caracteres > 0`); senão é `falhou`/`sem_texto`. Na busca, um item só comprova leitura se tiver texto além da cerca: `raw_content` em branco da Tavily não é anexado.
- **Efeitos parciais em todos os caminhos:** `saltos` sai em todo retorno de `_ler_texto` (HTTP ≥ 400, tipo não suportado, exceção, texto vazio, excesso de redirecionamentos, turno encerrado). Os estados por salto, sem URL, são: `tentado` → `respondido` (com o código HTTP), `recusado` (política, antes do efeito), `nao_tentado` (falha antes do efeito, ex. DNS) e `falhou` (durante a requisição). `requisicoes_feitas` conta só tentativas que começaram. Turno encerrado no meio vira `recusado/turno_encerrado`, com o que já tinha saído registrado.
- **Retenção conservadora (substitui o filtro por frase da r2):** `RetencaoDaRodada` não entrega nada durante a rodada. No fim: junta o texto inteiro → sanitiza o conjunto (`sanitizar_saida`, que agora **levanta** erro em vez de devolver texto) → confere as alegações frase a frase contra os resultados reais até aquele ponto → entrega só o aprovado. Falha em qualquer etapa (inclusive texto grande demais) entrega `MENSAGEM_SEGURA`. Rodada interrompida não entrega nada do que foi retido. As mensagens reaproveitadas entre rodadas e o histórico usam só o texto aprovado.
- **Verificação sem o recurso:** se o recurso lexical falhar, a verificação usa um piso mínimo embutido (só afirmações e negações, nada que conceda); se nem isso funcionar, vale a mensagem segura.
- **Custo aceito:** a primeira palavra aparece no fim de cada rodada. Streaming incremental fica para uma entrega própria (R24, F01.2+).

## Revisão r4 (27/11/2026) — diário de efeitos independente do retorno
Cada chamada do executor ganha `ctx.para_operacao()`: mesmo turno e mesma vigência, com um `DiarioDeEfeitos` próprio. Quem escreve no diário é a **admissão** (tipo dns/busca/http; estado iniciado/concluido/falhou, sem destino). O executor anexa `Resultado.efeitos` em qualquer caminho: retorno normal, exceção, revogação ou falha de extração. O evento conta os efeitos e `requisicoes_feitas` a partir do diário, não mais dos `saltos` montados pela ferramenta. Os testes conferem que o diário bate com o que a rede falsa viu em 8 cenários de retorno (extração quebrada, corpo quebrado, 503, PNG, vazio, redirecionamentos demais, DNS do 2º salto, sucesso). A extração de texto passou para dentro do tratamento que preserva `saltos`.

## Revisão r5 (27/11/2026) — contabilidade única de efeitos
O diário é obrigatório na admissão. Cada efeito iniciado é contado uma vez, no diário da operação que o fez. Um resultado reaproveitado do cache do turno sai com `reaproveitado=True` e zero efeitos novos. Teste-invariante: a soma dos efeitos de todos os eventos de desfecho de um turno é igual ao que a rede falsa recebeu.

## Ratificação (28/11/2026)
Ratificada pelo Gegê em 28/11/2026, após o parecer externo do IBM Bob (decisão 009, `docs/auditoria/PARECER_BOB_F01_R4_2026-11-28.md`) sobre o código de `d000a54`.

Bob, critérios C4 (Proteção da resposta) e C7 (Resultados tipados): **verificado no escopo**, sem bloqueador; F01.1: **CONSOLIDAR**.

**Riscos residuais preservados (aceitos, não bloqueiam):**
- Texto já exibido não é retirado; a correção só aparece no turno seguinte.
- Streaming incremental aguarda entrega futura (hoje a rodada inteira é retida).
- `Desfecho.PENDENTE` está reservado: nenhuma ferramenta atual é assíncrona.
- O comportamento interno das bibliotecas externas foi avaliado só no ponto de chamada.

O arquivo continua em `propostas/` por rastreabilidade: o pacote auditado e outros documentos citam este caminho. A numeração definitiva como ADR fica para decisão do Gegê.
