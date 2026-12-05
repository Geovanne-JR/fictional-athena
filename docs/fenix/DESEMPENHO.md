# Desempenho da Athena — linha de base (05/12/2026)

**Objetivo:** medir e apontar gargalos. **Nada foi otimizado.** Medidor reproduzível: `scripts/desempenho/medir_desempenho.py` (Parte A sempre, sem GPU e sem rede, com dados sintéticos; Parte B só com `--gemma`, no Ollama local, com 5 prompts sintéticos, descarregando o modelo no fim). Os resultados ficam em JSON fora do repositório.

Ambiente: Windows 11, Python 3.12.10, CPU AMD com 12 núcleos lógicos, 32 GB de RAM, RTX 3060 12 GB, `gemma4:12b-it-qat` (11,9 B parâmetros, Q4_0, arquivo de 6,5 GB), branch `fenix/f05-voz`.

## Resultados
| Medida | Valor | Leitura |
|---|---|---|
| Turno da Athena **sem** o modelo (núcleo, privacidade, retenção, histórico) | p50 11 ms · p95 17 ms | desprezível perto do modelo |
| Sessão longa (300 turnos seguidos) | RAM do processo 52,5 → 53,4 MiB; turno p50 11 → 15 ms do início ao fim | sem vazamento visível; custo cresce pouco com o histórico |
| Memória F03 (SQLite real): anotar · listar · turno com fato recuperado · esquecer | p50 3,5 · 2,2 · 9,3 · 10,8 ms (p95 ≤ 24 ms); banco com 16 fatos: 88 KiB | desprezível |
| Voz: `preparar_fala` · turno de fala no controle (simulado) | 0,1 ms · 0,26 ms (10 trechos) | o custo real será o do MOTOR (benchmark pendente) |
| Presença + reações (`Projecao` + `Diretor`) | 9 µs por evento | desprezível; o custo de desenho/animação é do navegador (HUD definitivo ainda não existe) |
| **Gemma, 1ª carga após um tempo parado** | **112 s até a resposta** (carga 65 s; prompt de 2.251 tokens em 34 s; geração a 6 tok/s) | **gargalo nº 1** (uma amostra) |
| Gemma, carga a frio com o arquivo já no cache do sistema | 9,1 s (carga 4,5 s; prompt 2,0 s; 34 tok/s) | reprodutível na sequência |
| Gemma quente (mediana de 4 turnos) | 1ª palavra do MODELO 0,49 s; 36 tok/s; turno inteiro 2,3 s (27–81 tokens) | ver gargalo nº 2 |
| Prompt por turno | 2.251 → 2.621 tokens em 5 turnos (histórico); avaliação quente estável em 0,46 s (cache KV) | system prompt estático funcionando |
| VRAM | 1,85 GB sem o modelo → **10,26 GB com o Gemma** (100% na GPU) → 1,93 GB depois de descarregar | ~2 GB livres com o Gemma carregado |
| RAM do Ollama | ~130 MiB (o modelo fica na VRAM) | — |

## Gargalos identificados (por ordem de impacto)
1. **Primeira carga do dia: 112 s contra 9 s com o arquivo no cache.** A diferença está na leitura do arquivo de 6,5 GB (65 s ≈ 100 MB/s) e numa geração inicial anormalmente lenta (6 tok/s). Hipóteses a TESTAR, não presumir: cache de disco frio depois do boot; antivírus examinando o arquivo; GPU saindo do modo de economia. Como testar: medir logo depois de reiniciar, com e sem a pasta do Ollama nas exclusões do Defender (decisão do Gegê). O aquecimento em segundo plano do servidor (`aquecer_em_segundo_plano`) já esconde parte disso quando a página abre.
2. **Latência percebida = rodada inteira, não a 1ª palavra do modelo.** A `RetencaoDaRodada` (F01.1 r3) segura todo o texto até conferir as alegações. Por isso a 1ª palavra na tela chega junto com o fim da geração: 2,3 s para cerca de 70 tokens, e uns 9 s para 300 tokens a 36 tok/s. É uma escolha de segurança registrada ("custo aceito"). Liberar frase a frase exigiria redesenhar a verificação; fica para decisão, não para otimização silenciosa.
3. **Voz soma depois da retenção:** 1º áudio = rodada inteira + síntese do 1º trecho. Com o Kokoro na CPU, a síntese só começa quando o texto é liberado, então não disputa com a geração no mesmo turno (só em turnos com várias rodadas). Medir o tempo real de síntese é o 1º item do benchmark.
4. **VRAM:** com o Gemma carregado sobram cerca de 2 GB. O Qwen3-TTS 1.7B tem pesos de 3,8 GB (bf16) mais 0,7 GB do tokenizer: **não cabe junto**. Só caberia alternando com o Gemma (recarga de ~4,5–9 s por troca, pelos números acima) ou reduzindo o contexto. O Kokoro na CPU não disputa VRAM.
5. Histórico: o prompt cresce cerca de 100 tokens por turno; o cache KV mantém a avaliação quente estável. O histórico já é aparado por orçamento (`MemoriaCurta._aparar`, volta a 60% ao estourar: 78 turnos guardados depois de 300 no teste). Cada corte muda o início do prompt e invalida parte do cache KV: medir o custo desse turno em sessões muito longas.

## Investigação da carga a frio (05/12, continuação)
Script reproduzível: `scripts/desempenho/investigar_carga_fria.py`. Ele só lê o estado do sistema e não desliga nenhuma proteção. Fatos já conferidos:
- O PC estava ligado havia **4,5 dias** quando a carga levou 112 s. Logo, **não foi um reinício**: a hipótese "cache frio após o boot" cai. O provável é o Windows ter descartado o arquivo do cache depois de horas sem uso (sobravam ~16 GB de RAM livre).
- O arquivo do modelo (6,5 GB) está no **SSD NVMe** (disco C:), não no HD SATA. Ler a ~100 MB/s é anormal para esse disco. O arquivo tem o atributo `SparseFile`.
- Com o cache quente, a leitura do arquivo inteiro chega a 2.683 MB/s e a carga leva ~4,6 s. A GPU sai de P5/P0 e vai para P2 ao carregar.
- O Defender (proteção em tempo real) está **ativo**. O script só informa isso; mexer em exclusões é decisão do dono do PC.

**Experimento decisivo (precisa do Gegê, depois de horas sem usar a Athena):** `investigar_carga_fria.py --ler-antes --rodadas 2`.
- Se `leitura_antes_da_carga.mb_s` ficar baixo, o gargalo é a **leitura** (cache descartado, inspeção do arquivo ou SSD saindo de economia).
- Se a leitura for rápida e a 1ª carga continuar lenta, o gargalo é o Ollama ou a GPU.

Repetir em 2–3 dias diferentes antes de concluir.

## Como repetir
```
.venv\Scripts\python scripts\desempenho\medir_desempenho.py --turnos 300            (sem GPU)
.venv\Scripts\python scripts\desempenho\medir_desempenho.py --turnos 60 --gemma      (com o Ollama aberto)
```
Para isolar o gargalo nº 1: rodar `--gemma` logo depois de reiniciar o PC, depois de novo (cache quente), e comparar `carga_s`/`prompt_s`/`tokens_por_s` do turno `a_frio`. Medir o motor de voz: `experimentos/f05_voz/benchmark/medir_tts.py` (precisa dos downloads autorizados).
