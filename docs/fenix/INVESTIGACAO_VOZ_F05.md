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

## 7. Conferência nas fontes primárias (05/12/2026) e benchmark preparado
Lido da API pública do Hugging Face (metadados, nenhum peso baixado) e dos READMEs/pyproject oficiais:

| | Kokoro-82M | Qwen3-TTS 1.7B VoiceDesign | Qwen3-TTS 1.7B CustomVoice | Qwen3-TTS 0.6B CustomVoice |
|---|---|---|---|---|
| Download necessário | **~328 MB** (`kokoro-v1_0.pth` 327,2 MB + `voices/pf_dora.pt` 0,52 MB + config) | **~4,5 GB** (`model.safetensors` 3.833 MB + `speech_tokenizer` 682 MB) | ~4,5 GB (idem) | ~2,5 GB (1.812 + 682 MB) |
| Licença (cartão) | Apache-2.0 | Apache-2.0 | Apache-2.0 | Apache-2.0 |
| PT-BR | sim: `lang_code='p'`, vozes `pf_dora` (única feminina), `pm_alex`, `pm_santa`; **sem nota de qualidade publicada** para PT-BR | português entre os 10 idiomas; voz **desenhada por descrição** (é o caminho para uma voz feminina brasileira) | português suportado, mas **nenhuma das 9 locutoras é nativa de português** (chinês, inglês, japonês, coreano) | idem, sem controle por instrução |
| Requisitos | Python 3.10–3.13, `torch`, `misaki[en]`; **espeak-ng instalado no Windows (MSI oficial)** para PT-BR | Python 3.12 recomendado em ambiente isolado; `transformers==4.57.3`, `accelerate`, `torchaudio`, `librosa`, `sox`, `onnxruntime`; GPU CUDA; FlashAttention 2 recomendado (difícil no Windows; sem ela, mais VRAM) | idem | idem |
| Observação do autor | qualidade cai em falas curtas (< 10–20 tokens) e corre em falas longas (> 400 tokens): o ideal é 100–200 tokens por trecho | latência de streaming "a partir de 97 ms" (declarada pelo autor, em GPU de servidor) | — | — |

Consequências para o desenho:
- O Kokoro prefere trechos médios: o adaptador do Kokoro deve **juntar frases curtas** até ~100–200 tokens antes de sintetizar (a `Voz` já aceita trechos de até 260 caracteres; a junção é do adaptador do motor, não do controle).
- O Qwen 1.7B, sem FlashAttention no Windows, provavelmente não cabe junto com o Gemma (≈10 GB): o benchmark mede as três estratégias do §2 antes de qualquer conclusão.
- Nenhum dos dois exige serviço pago.

**Benchmark preparado (nada baixado):** corpus sintético `experimentos/f05_voz/benchmark/corpus_ptbr.json` (66 itens, 11 categorias: casual, longa, técnica, números/datas, siglas, humor, aula, alerta, pergunta, estrangeirismos, frases fixas) e `medir_tts.py` (motores `tons`, `kokoro`, `qwen-design`; força modo offline; recusa sem a pasta local; mede síntese p50/p95, RTF, RAM, VRAM; WAVs com nomes embaralhados + `chave.json` para avaliação cega; resultados fora do repositório). Ensaio com o motor `tons` executado (12 itens, ok). **Pendente do Gegê:** autorizar o download do Kokoro (~328 MB + espeak-ng) e/ou do Qwen 1.7B VoiceDesign (~4,5 GB, ambiente Python separado).

**Arquitetura experimental implementada (F05.0-arq):** `athena/voz.py` (controle agnóstico, fila limitada, cancelamento por geração, estados honestos, reprodução Windows só com biblioteca padrão, demonstração com bipes) e o contrato de reações (`athena/reacoes.py`, `docs/fenix/CONTRATO_REACOES.md`). Decisão: `docs/decisoes/propostas/F-ADR-008-voz-e-reacoes.md`. Parada medida no reprodutor real: ~12 ms após o pedido.

## Fontes primárias conferidas (05/12/2026)
- Metadados (tamanho por arquivo, licença, idiomas): `https://huggingface.co/api/models/<id>?blobs=true` para `hexgrad/Kokoro-82M` (sha f3ff3571791e), `Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign` (5ecdb67327fd), `Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice` (0c0e3051f131), `Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice` (85e237c12c02), `Qwen/Qwen3-TTS-Tokenizer-12Hz` (7dd38ad4e9ba).
- [README do kokoro (hexgrad/kokoro)](https://github.com/hexgrad/kokoro/blob/main/README.md) e seu `pyproject.toml`; [VOICES.md do Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md).
- [README do Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS/blob/main/README.md) (idiomas, locutoras e idioma nativo, instalação) e seu `pyproject.toml` (dependências, licença).

## Fontes consultadas (04/12/2026)
- Qwen3-TTS: [README oficial](https://raw.githubusercontent.com/QwenLM/Qwen3-TTS/HEAD/README.md), [cartão 1.7B-CustomVoice (apache-2.0)](https://huggingface.co/Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice/blob/main/README.md), [relatório técnico arXiv 2601.15621](https://arxiv.org/abs/2601.15621), [estimativa de VRAM (terceiros)](https://dev.to/gary_yan_86eb77d35e0070f5/qwen3-tts-the-open-source-text-to-speech-revolution-in-2026-3466)
- Kokoro: [voz pf_dora no repositório hexgrad/Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/voices/pf_dora.pt), [vozes PT-BR (fal.ai)](https://fal.ai/models/fal-ai/kokoro/brazilian-portuguese), [nota de qualidade de terceiros](https://offlinetts.com/voice/pf-dora/), [licenças comparadas](https://www.yaps.ai/blog/best-local-tts-models)
- Piper: [rhasspy/piper-voices pt_BR/faber](https://huggingface.co/rhasspy/piper-voices/tree/856d185c267ad13c45e707792c8c6fbf5fac01d9/pt/pt_BR/faber), [vozes e licenças por voz (tts.ai)](https://tts.ai/voices/piper/?lang=pt)
- Chatterbox / comparativos: [comparativo Qwen3 × Chatterbox × Kokoro](https://demodokos.com/blog/free-local-tts-qwen3-chatterbox-kokoro), [panorama 2026](https://www.assemblyai.com/blog/free-open-source-text-to-speech)
- F5-TTS / XTTS: [F5-TTS-pt-br (cc-by-nc-4.0)](https://huggingface.co/firstpixel/F5-TTS-pt-br), [OpenF5 (Apache-2.0)](https://huggingface.co/mrfakename/OpenF5-Intermediate), [comparativo Piper/XTTS/F5 (PT)](https://www.promptquorum.com/pt/power-local-llm/local-tts-voice-cloning-piper-coqui-xtts)
