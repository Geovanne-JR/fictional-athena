# F-ADR-015 — Audição da Athena (STT): investigação, contrato e prova de conceito

**Estado:** proposta do Claude (05/12/2026). Nada baixado; nenhum microfone aberto; nenhuma tecnologia escolhida. Roadmap: F05 ("STT/TTS local sob benchmark; ativação voluntária e silêncio").

## Candidatos (conferido nas fontes primárias em 05/12: API do Hugging Face e do GitHub; tamanhos dos pesos, licenças dos cartões e repositórios)
| Candidato | PT-BR | Tamanho (pesos) | Execução | Licença | Situação |
|---|---|---|---|---|---|
| **faster-whisper** (CTranslate2) com Whisper small / medium / large-v3 | sim (Whisper multilíngue) | 484 MB / 1.528 MB / 3.087 MB (`Systran/faster-whisper-*`) | CPU (int8) ou GPU | código MIT; pesos MIT (cartões) | ativo (push em 25/11/2026) |
| **whisper.cpp** (ggml), modelos quantizados | sim | small q5_1: 190 MB · medium q5_0: 539 MB · large-v3-turbo q5_0: 574 MB | CPU (bom em AVX2) ou GPU | MIT | ativo (01/12/2026) |
| Whisper original (`openai/whisper-*`) | sim | small 967 MB, medium 3.056 MB, large-v3-turbo 1.618 MB (safetensors) | PyTorch | cartões: small/medium **Apache-2.0**, turbo **MIT** | referência; pesado para o nosso caso |
| Vosk (Kaldi) | modelos PT existem | pequenos (dezenas de MB) | CPU, streaming nativo | biblioteca Apache-2.0; **licença conferida por modelo** | qualidade em PT abaixo do Whisper (avaliar) |
| **Silero VAD** (detecção de fala) | independe do idioma | ~2 MB | CPU | MIT | ativo (26/11/2026) |

Licenças: as consultadas (MIT e Apache-2.0) permitem uso comercial, com atribuição. A licença de cada modelo do Vosk precisa ser conferida antes.

## Restrições do nosso hardware
O Gemma ocupa ~10,3 GB da VRAM (1,85 GB já vão para o desktop). **O STT na GPU disputa memória com o Gemma.** O caminho que não disputa é STT na **CPU** com modelo pequeno ou quantizado (whisper.cpp small q5_1 ou faster-whisper small int8), coerente com o TTS Kokoro também na CPU. O custo é a latência de transcrição na CPU, que vai ao benchmark. CPU e STT e TTS juntos competem entre si, não com a GPU.

## Arquitetura proposta (implementada como contrato e prova de conceito: `athena/audicao.py`)
- **Ativação explícita de UMA fala** (botão, tipo "aperte para falar"): `Escuta.autorizar()` gera uma autorização de uso único, com prazo. **Sem palavra de ativação, sem escuta contínua, sem gravação.**
- **Detecção de início e fim:** `DetectorDeFala` por energia, com piso de ruído adaptativo, duração mínima (ignora cliques), rabicho de 500 ms e teto de duração. O Silero VAD entra pelo mesmo contrato, se o benchmark mostrar ganho com ruído.
- **Interrupção ("barge-in"):** o início da fala do usuário interrompe a VOZ da Athena (`Voz.interromper("usuario_falou")`).
- **Transcrição:** `Reconhecedor.transcrever(audio, idioma, cancelar)`, agnóstico ao motor. O áudio bruto é DESCARTADO depois; só o texto segue, pelo MESMO caminho do texto digitado (Privacy Core, captura explícita etc.). O microfone nunca vira uma fonte de pedidos implícitos.
- **Fluxo futuro STT → LLM → TTS:** transcrever ao fim da fala, LLM com a retenção atual (F-ADR-014) e TTS por trechos depois da aprovação.

## Benchmark (quando autorizado; só fixtures autorizadas ou falas do próprio dono gravadas para isso)
Medir:
- WER em PT-BR (frases do corpus da voz lidas pelo dono);
- latência fim-da-fala → texto (p50/p95) na CPU, com e sem o Gemma carregado;
- RAM/CPU;
- robustez a ruído (ventilador, música baixa);
- tempo de barge-in.

Candidatos na ordem: whisper.cpp small q5_1 (CPU), faster-whisper small int8 (CPU), large-v3-turbo q5_0 (CPU, se a latência couber).

## Testes (sem microfone, sinais sintéticos)
`tests/test_audicao.py` cobre:
- início/fim com rabicho; clique ignorado; pausa curta que não encerra a fala;
- ruído de fundo mais alto sem falso início; teto de duração;
- autorização de uso único com prazo; para depois de UMA fala;
- sem fala ou fala incompleta não transcreve; falha do motor sem inventar texto; cancelamento;
- barge-in; o módulo não abre microfone, rede nem arquivo.
