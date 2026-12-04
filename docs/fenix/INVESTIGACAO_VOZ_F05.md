# F05 — Athena Expressive Voice: investigação técnica (04/12/2026)

**Estado:** investigação de mesa. Nenhum modelo foi baixado, instalado ou executado; nenhuma tecnologia foi escolhida. A seleção definitiva exige o benchmark do §5 e a autorização do Gegê (VOZ_E_INTERFACES.md: "selecionar candidatas somente no marco aprovado").

**Ordem do Roadmap:** F04 (presença visual) → **F05 (voz)**. A F04.0/F04.1 estão implementadas (experimentais, aguardando a auditoria do servidor). A investigação da F05 não depende dessa auditoria; a INTEGRAÇÃO depende (a voz consome os mesmos eventos do serviço).

## 1. Requisitos (do dono e dos documentos de identidade)
Voz feminina própria, natural em PT-BR, expressiva (casual, didática, humor, alerta) e **interrompível**; local e offline; convive com o Gemma 12B na RTX 3060 12 GB; licença compatível com pesquisa acadêmica (TCC) e, idealmente, com exploração comercial futura; sem clonar voz de pessoa real; integração progressiva. A referência F.R.I.D.A.Y. é de experiência, não de timbre.

## 2. Restrição dominante: VRAM
O Gemma 12B QAT já ocupa a maior parte dos 12 GB (pico histórico medido: 10.094 MiB, dossiê §14). Consequências:
- **TTS na CPU** (zero VRAM) é o único caminho que não disputa a GPU com o modelo durante a conversa.
- **TTS na GPU** (ex.: modelos de 0,6–1,7 B parâmetros) provavelmente não cabe junto com o Gemma; exigiria descarregar/recarregar um dos dois por turno (latência de segundos) ou reduzir o contexto do Gemma — a medir, não presumir.

## 3. Candidatos (fatos conferidos com as fontes citadas; "a conferir" = só fonte secundária)
| Candidato | PT-BR | Expressividade | Hardware | Licença (pesos) | Situação |
|---|---|---|---|---|---|
| **Kokoro-82M** | sim: `pf_dora` (feminina), `pm_alex`, `pm_santa` | baixa (sem controle de emoção; prosódia fixa por voz) | 82 M parâmetros; roda em CPU | **Apache-2.0** (código e pesos) | ativo; qualidade PT-BR avaliada só por terceiros (nota "C" para `pf_dora` — a conferir no benchmark) |
| **Piper** (VITS/ONNX) | sim: `pt_BR-faber` (masculina) e vozes da comunidade | baixa | CPU, tempo real até em Raspberry Pi (fonte secundária) | motor MIT; **cada voz herda a licença das gravações** — o repositório marca `faber` como MIT, mas há vozes PT marcadas "uso pessoal/não comercial" (a conferir voz a voz) | ativo; falta voz feminina PT-BR com licença clara |
| **Qwen3-TTS** (0,6 B / 1,7 B) | sim (lista oficial: 10 idiomas, inclui português) | **alta**: instruções em linguagem natural ("fala devagar", "tom de alerta") no 1,7 B CustomVoice/VoiceDesign; o 0,6 B não tem controle por instrução | GPU; VRAM não oficial (estimativas de terceiros 4–8 GB) — **conflito com o Gemma** | **Apache-2.0** (relatório técnico e cartões) | ativo (2026); clonagem disponível — usar só voz desenhada/preset, nunca de pessoa real |
| Chatterbox (multilíngue) | 23 idiomas (PT-BR a conferir) | média (controle de "exaggeration") | GPU | MIT | **aposentado** (README: sem manutenção desde ago/2026) — descartar para trabalho novo |
| F5-TTS PT-BR (comunidade) | sim | média | GPU | **CC-BY-NC-4.0** (herdada do F5-TTS base) | **não comercial** — só pesquisa |
| XTTS-v2 (Coqui) | sim | média | GPU | Coqui Public Model License, **não comercial** (fonte secundária; conferir o texto da CPML) | Coqui encerrou; sem manutenção oficial |
| OpenF5 | a conferir | média | GPU | Apache-2.0 (dados permissivos) | em andamento; PT-BR não confirmado |

## 4. Recomendação para o benchmark (lista curta)
1. **Kokoro-82M `pf_dora` (CPU)** — linha de base: licença limpa, voz feminina, zero VRAM, integração simples. Risco: naturalidade/expressividade abaixo do requisito.
2. **Qwen3-TTS 1,7 B (GPU)** — teto de expressividade com licença limpa. Risco: VRAM com o Gemma; medir as três estratégias (simultâneo, alternado por turno, contexto reduzido).
3. **Piper** — só como reserva/fallback de CPU se aparecer voz feminina PT-BR com licença comercial explícita.
Descartados para o produto: Chatterbox (aposentado), F5-TTS PT-BR e XTTS-v2 (não comerciais; podem servir de referência acadêmica, com registro).

## 5. Protocolo de benchmark (quando autorizado; VOZ_E_INTERFACES §Benchmark)
- **Corpus sintético PT-BR** (nada pessoal): frases curtas/longas, termos técnicos e de programação, números/datas, siglas, humor, aula, alerta; 60–100 itens.
- **Medidas:** latência até o 1º áudio (p50/p95) e fator de tempo real; CPU/RAM/VRAM com e sem o Gemma carregado; tempo para interromper (cancelar a fala); avaliação cega (ordem aleatória) de naturalidade, inteligibilidade e adequação de estilo, separadas — pelo Gegê.
- **Critério:** se nenhuma candidata atingir a naturalidade exigida, registrar o gap de produto (não alegar entrega só porque a voz é inteligível).
- **Downloads:** só dos 2–3 candidatos aprovados, em pasta fora do repositório (`%USERPROFILE%\.athena-voz\`), com hash e licença registrados.

## 6. Arquitetura de integração progressiva (sem código ainda)
- A voz é **mais um cliente** do serviço local (como o HUD): consome só o texto JÁ conferido e sanitizado (saída da `RetencaoDaRodada`, depois do rodapé) — nunca o stream cru do modelo; nunca lê valores de memória por outro caminho.
- **Modo silencioso** vence tudo: nada é falado; a presença mostra o estado.
- **Interrupção:** cancelar a síntese e a fila ao novo envio, à despedida ou a um comando; não afirmar que retirou áudio já tocado.
- **Estilo:** metadados de estilo (casual/didática/alerta) vêm de regras determinísticas do turno (ex.: aviso de segurança = alerta), nunca de "emoção" inferida; emoção vocal não é evidência de sentimento.
- **Microfone (STT):** fora desta etapa; quando vier, ativação explícita, nada contínuo, áudio bruto descartado.
- Etapas: F05.0 benchmark → F05.1 TTS de leitura das respostas no terminal/HUD com botão de parar → F05.2 estilos → F05.3 STT com ativação explícita.

## Fontes consultadas (04/12/2026)
- Qwen3-TTS: [README oficial](https://raw.githubusercontent.com/QwenLM/Qwen3-TTS/HEAD/README.md), [cartão 1.7B-CustomVoice (apache-2.0)](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice/blob/main/README.md), [relatório técnico arXiv 2601.15621](https://arxiv.org/abs/2601.15621), [estimativa de VRAM (terceiros)](https://dev.to/gary_yan_86eb77d35e0070f5/qwen3-tts-the-open-source-text-to-speech-revolution-in-2026-3466)
- Kokoro: [voz pf_dora no repositório hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/voices/pf_dora.pt), [vozes PT-BR (fal.ai)](https://fal.ai/models/fal-ai/kokoro/brazilian-portuguese), [nota de qualidade de terceiros](https://offlinetts.com/voice/pf-dora/), [licenças comparadas](https://www.yaps.ai/blog/best-local-tts-models)
- Piper: [rhasspy/piper-voices pt_BR/faber](https://huggingface.co/rhasspy/piper-voices/tree/856d185c267ad13c45e707792c8c6fbf5fac01d9/pt/pt_BR/faber), [vozes e licenças por voz (tts.ai)](https://tts.ai/voices/piper/?lang=pt)
- Chatterbox / comparativos: [comparativo Qwen3 × Chatterbox × Kokoro](https://demodokos.com/blog/free-local-tts-qwen3-chatterbox-kokoro), [panorama 2026](https://www.assemblyai.com/blog/free-open-source-text-to-speech)
- F5-TTS / XTTS: [F5-TTS-pt-br (cc-by-nc-4.0)](https://huggingface.co/firstpixel/F5-TTS-pt-br), [OpenF5 (Apache-2.0)](https://huggingface.co/mrfakename/OpenF5-Intermediate), [comparativo Piper/XTTS/F5 (PT)](https://www.promptquorum.com/pt/power-local-llm/local-tts-voice-cloning-piper-coqui-xtts)
