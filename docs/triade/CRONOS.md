# Operação Cronos — desempenho (medições de 06/12/2026)

Ambiente: Windows 11, RTX 3060 12 GB, Ollama local, `gemma4:12b-it-qat` (arquivo de 6,5 GB), Python 3.12. PC ligado
havia ~5,6 dias (cache do sistema quente). Dados brutos fora do repositório: `%USERPROFILE%\.athena-desempenho\
desempenho-20261206-095910.json` e `carga-fria-20261206-095939.json`.

## 1. O que custa o código da Athena (sem o modelo; `scripts/desempenho/perfil_turno.py`, 400 turnos, semente 42)
| Cenário | Mediana | p95 | Máximo (1º turno) |
|---|---|---|---|
| conversa comum | 4,5 ms | 6,3 ms | 34 ms |
| resposta com segredo conhecido (fragmentos F-ADR-017) | 9,4 ms | 15,8 ms | 77 ms |
| memória (captura + recuperação) | 4,8 ms | 8,1 ms | 20 ms |
| tarefas | 2,3 ms | 6,3 ms | 22 ms |

`medir_desempenho.py` (outro roteiro, memória ligada): turno sem modelo 12,9 ms p50; anotar 3,4 ms; turno com fato
recuperado 10,4 ms; preparar fala 0,07 ms; **evento do HUD 8,8 µs**.
**Sessão longa:** RSS 55,7 → 56,4 MiB (100 turnos) e 56 → 57 MiB (1.600 turnos); latência dos últimos 10% = dos
primeiros (11,9 × 12,9 ms) → **sem crescimento** de memória nem de latência.

## 2. O modelo
| Medida | Valor |
|---|---|
| primeira palavra (quente) | 0,44 s (mediana) |
| geração | 35,5 tok/s (38–40 nas rodadas curtas) |
| turno completo (quente) | 2,48 s (mediana) |
| tokens de entrada por turno | 2.447–2.624 (sistema ~1,6–2 mil, no cache KV) |
| recarga com o arquivo no cache do SO | **4,1 s** (3 rodadas; antes medido 9 s) |
| 1ª carga do dia (medida anterior, cache frio) | 112 s — **não reproduzível agora** (precisa de cache frio) |
| VRAM | 2,4 GB sem modelo → 10,7 GB carregado → 2,5 GB ao liberar |

## 3. Conclusão (medido × proposto)
- **Medido:** o código da Athena é 0,1–0,5% do turno; proteções (privacidade, verificador, fragmentos) não são o
  gargalo; nenhuma regressão de recursos em sessões longas.
- **Otimização implementada: nenhuma.** Não houve ganho mensurável disponível sem reduzir proteções, mudar a
  personalidade ou trocar o modelo — **resultado negativo registrado**, como pede a operação.
- **Proposto (Claude e Codex convergem):** a única espera grande é a 1ª carga do dia (cache frio). Medir
  `python scripts\desempenho\investigar_carga_fria.py --ler-antes --rodadas 2` logo depois de um reinício; se o
  disco for a causa, pré-aquecer o modelo na janela de uso (a candidata já aquece ao abrir o terminal; o servidor,
  na 1ª conexão). Medir também a decomposição do turno quente (fila, entrada, 1º token, geração, exibição) antes de
  mexer em qualquer coisa.
