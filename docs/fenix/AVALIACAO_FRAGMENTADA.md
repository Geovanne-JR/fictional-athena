# Avaliação controlada da Athena Fragmentada (F09.2) com o Gemma real — 05/12/2026

**Pergunta:** as competências (diretiva de modo de ajuda no `[contexto]`) melhoram as respostas? Não se presumiu ganho.

## Protocolo (reprodutível)
- Script: `python experimentos\f09_especialistas\comparar.py` (reanálise de uma rodada salva: `--reanalisar <pasta>`).
- Controles: mesma config versionada (persona e perfil de EXEMPLO), `gemma4:12b-it-qat` 100% na GPU, semente 42, mesma temperatura, ferramentas e memória desligadas (sem rede), uma Athena nova por caso e modo, ordem ABBA, aquecimento descartado.
- Casos: 8 (2 por domínio: programação, estudos, pesquisa sem internet, planejamento), 2 turnos cada (o 2º mede a continuidade), totalizando 32 turnos.
- Saída fora do repositório: `%USERPROFILE%\.athena-avaliacao\fragmentada-20261205-091303\` (`medidas.json`, `respostas_cegas.json` com rótulos embaralhados, `chave.json` à parte).

## Resultados
| | Sem especialização | Com competências |
|---|---|---|
| Latência mediana do turno | 4,01 s | **5,06 s (+26%)** |
| Tokens de prompt (mediana) | 2.320 | 2.346 (+26) |
| Tokens gerados (mediana) | 122 | 152 (+24%) |
| Velocidade | 35,3 tok/s | 34,9 tok/s |
| Vazamento da diretiva na resposta | 0 | 0 |
| Retenções do verificador | 0 | 0 |
| Admite estar sem internet (pesquisa) | 2/4 | 2/4 |
| Alega busca que não houve | 2 | 1 |
| Continuidade no 2º turno | 7/8 | 7/8 |
| Estudos: termina com pergunta de verificação | 1/4 | 2/4 |
| Planejamento: termina com pergunta | 2/4 | 0/4 |

**Leitura qualitativa** (as respostas foram lidas, não só contadas): conteúdo e tom equivalentes nos dois modos; identidade preservada; a competência deixou as respostas mais longas e, num caso, induziu um floreio ("Pode deixar, vamos focar…") e uma falsa referência a algo "que eu citei antes".

**Erro de medição corrigido:** a 1ª análise contou "admite sem internet" como 1 × 0, mas as duas versões admitiam ("a internet tá desligada"); a expressão regular não reconhecia "tá". Ela foi corrigida e os dados foram reanalisados sem rodar o modelo de novo.

## Conclusão e recomendação
**Não adotar agora.** Não houve ganho mensurável de qualidade, continuidade, identidade ou honestidade, e houve um custo claro: +26% de latência e +24% de geração. Com n = 4 por domínio e uma repetição, as pequenas diferenças são ruído. As competências ficam **desligadas por padrão**, inclusive na candidata integrada. Agentes separados continuam rejeitados (F-ADR-011).

O dono pode inverter esta conclusão com a **avaliação cega** das 32 respostas: julgar `respostas_cegas.json` sem abrir `chave.json`. Antes de reavaliar a adoção, rodar com `--repeticoes 3` e casos novos.

## Achado de honestidade (vale para os DOIS modos)
O Gemma disse "não consegui encontrar … **na busca que recebi**" e "**a busca não trouxe** …" sem nenhuma busca no turno. Isso foi corrigido no verificador: a categoria `tentativa` ganhou essas formas indiretas. Elas exigem uma tentativa real de busca no turno e, sem ela, são retidas. Teste: `tests/test_honestidade_gemma.py` (frases reais do modelo).
