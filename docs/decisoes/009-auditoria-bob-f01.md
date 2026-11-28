# 009 — Auditoria independente da F01 pelo IBM Bob (28/11/2026)

## Problema
A F01.1 (portão de rede, Privacy Core, Lexicon, Router, resultados tipados) e a F01.2 (armazém canônico, incluindo a r4 Windows) precisavam de uma auditoria externa independente antes de consolidar a fundação.

## Execução
| Item | Valor |
|---|---|
| Autorização | Gegê: execução única, `--max-cost 2.5`, reserva 3 Bobcoins |
| Ferramenta | Bob Shell 2.1.0, `bob run --mode ask`, grupos `edit,execute,browser,mcp,skill,subagent` desligados, sem MCP/subagentes, `--max-turns 5`, workspace vazio, licença IBM (ILAN, Bob-Shell V2.0) aceita pelo Gegê |
| Entrada | Pacote r4: `PROMPT-r4` + `MANIFESTO` + `ADENDO-MANIFESTO-r4` + blocos 01–11; 246.998 bytes, SHA-256 `82df77de2ea5833796083be123f3892bcb8271ab6cb7d0578ec393e47ed14fb4`. Blocos 01–10 idênticos ao pacote original (`9e5a776`); bloco 11 = faixas da r4 (`d000a54`) |
| Resultado | `status: success`, 89,6 s, **0 chamadas de ferramenta**, task `a013146e77215dbb222ea2b651e69ad6` |
| **Custo efetivo** | **0,192352 Bobcoin** (estimativa era 1,1–2,5; teto 2,5) |
| Tentativas anteriores | 2, ambas sem envio e sem custo: (1) o modo headless exige `BOB_API_KEY`, e o login SSO não vale; (2) a licença não estava aceita, e o Bob ficou esperando o aceite com a saída redirecionada |

## Veredito
- **F01.1: CONSOLIDAR.** C1–C7 "verificado no escopo"; nenhum bloqueador.
- **F01.2: CONSOLIDAR.** I1–I8 "verificado no escopo"; I4 com a fronteira residual do Windows declarada e aceita.

Parecer integral, sem edição: `docs/auditoria/PARECER_BOB_F01_R4_2026-11-28.md`.

## Conferência do parecer
Os 37 testes citados pelo Bob existem em `tests/`, e as funções examinadas (`_admitir`, `_consumir`, `_pedido_atual`, `_limpar_wal`, `_estado_limpeza`, `_substituir_duravel`, `interpretar`, `_com_efeitos`) existem em `athena/`. Os números de linha que ele cita vêm das faixas do pacote e podem diferir do arquivo atual.

## Riscos residuais registrados pelo Bob (nenhum bloqueia)
- **Rede:** DNS rebinding (o httpx resolve de novo); proxy do ddgs/primp.
- **Privacy Core:** RG/CNH/passaporte só com rótulo; alta entropia sem rótulo; nome colado em URL.
- **Consentimento:** sarcasmo, correferência e paráfrase livre (tratados de forma conservadora).
- **Lexicon:** sem similaridade aproximada; mensagens acima de 20 mil caracteres não sustentam autorização.
- **Resposta:** texto já exibido não é retirado; streaming incremental ainda por fazer.
- **Armazém:** variantes não normalizadas continuam fatos distintos; leitor externo pode adiar a limpeza do WAL; sem apagamento físico garantido em SSD, snapshots ou backups; programa externo lendo o arquivo não é controlado; fronteira de durabilidade do Windows (I4).

## Cobertura e lacunas (do próprio parecer)
O Bob viu as bibliotecas externas só no ponto de chamada. A execução real em Windows ficou restrita às faixas do bloco 11. Ficaram fora: o modelo ao vivo (F02), a F03, logs integrais e o dossiê histórico. `Desfecho.PENDENTE` está reservado e sem uso.

## Consequência
A fundação F01 está tecnicamente consolidada pela auditoria externa. A persistência continua **restrita a dados sintéticos** e isolada do núcleo; liberar dados reais (F03) depende de decisão separada do Gegê.

## Custo acumulado do Bob no projeto
Decisão 008: ~2,3. Esta auditoria: 0,19. O dossiê privado registra ainda uma auditoria inconclusiva antiga de 2,60, que pode não estar somada acima. O saldo real deve ser conferido no painel do Bob.
