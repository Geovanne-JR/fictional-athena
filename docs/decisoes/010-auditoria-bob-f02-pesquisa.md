# 010 — Auditoria do Bob: piloto de pesquisa da F02 (03/12/2026)

**Status:** registro (sem commit até o Gegê aprovar).

## Execução
- Executada **uma vez**, pelo Gegê, em 03/12/2026 às 23:51 (horário local), com o script `checkpoints/auditoria-f02-pesquisa/executar-auditoria-bob-f02.ps1`.
- Configuração: Bob 2.1.0, modo `ask`; edição, execução, navegador, MCP, skills e subagentes desligados; máximo de 5 turnos; teto de 1,0 Bobcoin; workspace vazio.
- Entrada: 179.479 bytes, SHA-256 `A74E2FC8…154C44A0`. O material auditado é o diferencial da fundação `73613e0` até a candidata `fenix/f02-lab` `a0a7e6c`.
- **Custo: 0,302548 Bobcoin.** Duração: 132 s. Houve 1 chamada de ferramenta, a listagem do workspace vazio ("The workspace is empty… I'll work entirely from the diff").
- O script registrou "custo não encontrado" porque procurava `cost`/`totalCost`, e a saída do Bob 2.1.0 usa `stats.session_costs`. A expressão do script foi corrigida depois da execução, e o script não foi executado de novo.
- Parecer integral: `checkpoints/auditoria-f02-pesquisa/parecer-f02-20261203-2351.json` (versão legível: `.md`).

## Veredito do Bob: **CORRIGIR**
O Bob condicionou o primeiro teste supervisionado a dois achados. Nas palavras dele, os demais "não bloqueiam o primeiro teste supervisionado desde que os dois acima sejam verificados/corrigidos". Ele também escreveu que os controles de transporte "estão sólidos" e que "nenhuma consulta protegida chega ao fio".

## Triagem (cada achado conferido no código de `a0a7e6c`)
| Achado do Bob | Decisão | Motivo |
|---|---|---|
| "BLOQUEADOR": `RuntimeError` do piloto aciona a consulta simplificada | **Rejeitado** | O próprio parecer, na revisão do item, conclui que "esse é o caminho esperado": a segunda tentativa passa pela admissão e conta no teto. |
| Condição 1: `FontesDoTurno.registrar` lê `"url"`, mas o transporte devolve `"href"`, e as fontes ficariam inertes | **Rejeitado (falso positivo)** | `buscar_web` passa os itens por `normalizar_resultados` (`ferramentas.py:715/719`) antes de registrá-los, e essa função converte `"href"` em `"url"` (`ferramentas.py:304+`). O Bob deixou a ressalva "se a fundação não renomeia". Ela renomeia. |
| Condição 2: teto 4 no laboratório ≠ teto 4 na rede real | **Aceito como documentação** | Na rede real, o DNS e a busca contam como dois efeitos, e o documento já diz "teto 4 = uma busca + uma consulta simplificada" (PESQUISA_WEB_F02, tabela do transporte). O transporte simulado conta um efeito por busca, então o laboratório é mais frouxo que o real e nunca o contrário. Falta registrar isso no roteiro. |
| `_requisitar` acumula o pedaço antes de conferir o teto de bytes | **Aceito (menor)** | O estouro fica limitado a um pedaço. A conferência passa para antes do acúmulo. |
| `_post_restrito` confere o prazo depois do `with` | **Aceito (menor)** | A conferência é redundante e deixa estado e desfecho inconsistentes. |
| `_admitir`: o motivo (teto × turno encerrado) é escolhido fora da trava | **Aceito (menor)** | É cosmético: o desfecho é RECUSADO nos dois casos e nenhum efeito acontece. |
| `MAX_RESULTADOS` não definido no diff | **Rejeitado** | Está definido como `MAX_RESULTADOS = 5` (`ferramentas.py:291`). |
| Sufixo de domínio, categoria "escrita", `\b` após `_norm`, política vazia × `None` | **Menores**, a avaliar na correção | Nenhum deles cria efeito externo. |

## Consequência
Pela regra da rodada ("se favorável, teste real limitado; senão, pesquisa desligada"), o veredito literal é CORRIGIR, então **a pesquisa real continua desligada** e o teste real não foi feito.

As duas condições do Bob estão resolvidas: uma era falso positivo e a outra já estava documentada. Ainda assim, a decisão de considerar o parecer favorável e ligar a rede real é do Gegê.

## Depois da triagem (04/12/2026)
- Gegê autorizou corrigir os achados menores e fazer o teste real.
- **Corrigidos (com teste que reproduz o defeito, `tests/test_bob_f02_menores.py`):** teto de bytes conferido antes de acumular; prazo conferido dentro da tentativa (efeito "falhou", não "concluído"); motivo da recusa decidido pelo contador monotônico (teto × turno encerrado sem corrida); sufixo público (`com.br`, `co.uk`…) não vale como domínio-pai de fonte. Diferença de teto real × laboratório documentada no roteiro (§9).
- **Não alterados, com motivo:** categoria "escrita" sem evidência (retenção é o comportamento correto enquanto não há ferramenta de escrita nesta branch; na F03 a captura é respondida pelo núcleo); `\b` após `_norm` (sem efeito hoje); política vazia × `None` no contexto fechado (fechar com política vazia é falha segura: nada é liberado).
- Suíte F02: 1158 aprovados, 0 falhas, 0 rede externa.
- **Teste real executado** pelo roteiro: resultado em `docs/fenix/PESQUISA_WEB_F02.md` §10 (dentro do roteiro; 6 efeitos; só DuckDuckGo e Ollama; sem bloqueador).
