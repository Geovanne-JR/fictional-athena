# Índice de evidências técnicas — material para um possível TCC (F12, 05/12/2026)

Regra deste índice: só entra o que foi **medido ou testado** e tem arquivo de origem. Expectativa, proposta e opinião
ficam marcadas como tal. Nada aqui é conclusão científica: n pequeno, uma máquina, um modelo.

## 1. Ambiente comum dos experimentos
- Windows 11 Pro, RTX 3060 12 GB, Python 3.12 (venv), Ollama local (`127.0.0.1:11434`), `gemma4:12b-it-qat`
  (~7,2 GB; ~10,3 GB de VRAM com o modelo carregado e `num_ctx` 16384). A F01.2 (persistência) foi medida noutro
  equipamento (notebook i7-1355U, NVMe/btrfs) — registrado no próprio resultado.
- Dados: **sempre sintéticos** (perfil de exemplo, valores fictícios em `tests/sinteticos.py`). Pesquisa por
  transporte simulado, salvo o teste real da F02 (03–04/12, roteiro aprovado).
- Suíte isolada com rede externa bloqueada e contada (`scripts/isolamento/suite_isolada.ps1`).

## 2. Hipóteses arquiteturais testadas
| Hipótese | Método | Resultado medido | Situação | Evidência |
|---|---|---|---|---|
| SQLite único é mais simples e durável que SQLite + JSONL | PoC isolada, 16 cenários de queda real de processo, N=300 | A: 1/1 fronteiras, gravar 3,7 ms, esquecer 10,5 ms; B: 2/3, 7,0 e 33,2 ms | **confirmada** (adotada, F-ADR-002) | `experimentos/f012_persistencia/RESULTADOS.md` |
| Personalidade estruturada (v0.3→v04.2) reduz prompt sem perder identidade | 2 sementes × 33 turnos, Gemma | prompt −31%; respostas MAIS longas (37,8 → 50,9 palavras: pior) | **parcial**; segue de laboratório | `experimentos/f02_personalidade/RESULTADOS.md` |
| "Athena Fragmentada" (competências) melhora as respostas | 8 casos × 2 turnos × 2 modos, ABBA, semente 42 | **sem ganho**; +26% latência, +24% geração | **rejeitada por ora** (resultado NEGATIVO) | `docs/fenix/AVALIACAO_FRAGMENTADA.md` |
| Agentes separados / 2º modelo | estimativa de VRAM e latência | não cabe junto do Gemma na 3060 | **rejeitada** (análise, não experimento) | F-ADR-011 |
| Streaming de texto livre é seguro com sanitização por pedaço | testes de prefixo × decisão da rodada inteira | streaming expõe pedaços que a retenção mascara; fronteira custa ~21 ms p50 | **rejeitada**; retenção mantida | F-ADR-014, `tests/test_streaming_fronteira.py` |
| Retenção da rodada basta contra segredo partido | testes adversariais | NÃO bastava (metades separadas por palavras vazavam) | **refutada** → F-ADR-017 (fragmentos de valores conhecidos) | F-ADR-017 |
| Verificador por evidência pega alegação falsa do modelo | frases reais do Gemma | pegava as diretas; "a busca não trouxe" (indireta) escapava → corrigido | **confirmada com correção** | `tests/test_honestidade_gemma.py` |
| "Cache frio após o boot" explica a 1ª carga de 112 s | medição + histórico do PC | o PC não tinha reiniciado (4,5 dias) | **rejeitada**; causa em aberto | `docs/fenix/DESEMPENHO.md` |
| Experiência integrada se sustenta com o modelo real | 8 cenários, 17 critérios prévios | 16/17; todos os determinísticos passam; achado de percepção inventada | **indício favorável** (n pequeno) | `docs/fenix/AVALIACAO_COTIDIANA_F12.md` |
| Auditoria transversal com IAs complementares encontra defeitos que a suíte (2062) não pegava | 4 investigações independentes do Codex + análise sistêmica + reprodução que falha no original + mutação dirigida | 31 achados do Codex → 16 confirmados e corrigidos; 6/7 mutações nas proteções antigas detectadas; 1 camada redundante sem teste | **confirmada** no escopo | `docs/argos/` |

## 3. Resultados negativos preservados (não apagar)
- Fragmentada sem ganho e mais lenta — inclusive o erro de medição corrigido ("tá desligada" não reconhecido).
- Retenção insuficiente contra fragmentação (2 testes `xfail` estritos na F11, hoje regressões aprovadas).
- Personalidade v0.3: respostas mais longas que a base.
- Erro de medição da F12 ("Marquei como em andamento") e o bug da 1ª reanálise — corrigidos e documentados.
- Argos: duas regressões introduzidas pelas próprias correções (precedência do motivo; teste que poluía o estado global) — pegas pela suíte completa.
- Bug anterior de URI do SQLite (`#` no caminho) achado por teste novo na F11.

## 4. Medido × esperado (não confundir)
| Medido | Apenas esperado / proposto |
|---|---|
| latências, tokens, VRAM, contagens de testes, critérios objetivos acima | ganho de qualidade com mais casos; desempenho de STT/TTS (nenhum motor medido); efeito do VAD neural; resultado das auditorias do Bob (não executadas) |

## 5. Metodologia reaproveitável
- Critérios objetivos escritos **antes** da rodada; separação D (código) × M (modelo) × preferência.
- Avaliação cega preparada (`respostas_cegas.json` + `chave.json` separada) — ainda não feita pelo dono.
- Revisão independente (Codex) com proposta escrita ANTES de ler a alternativa; comparação registrada em F-ADR.
- Falha esperada documentada como `xfail(strict=True)` até a correção (o limite fica visível na suíte).
- Reanálise de rodada salva sem rodar o modelo de novo, com o antes/depois guardado.

## 6. Onde estão os dados brutos
Fora do repositório (podem conter respostas do modelo): `%USERPROFILE%\.athena-avaliacao\` (`fragmentada-*`,
`cotidiano-*`), `%USERPROFILE%\.athena-desempenho\`. Checkpoints conferíveis: `checkpoints/` com `SHA256SUMS`.
