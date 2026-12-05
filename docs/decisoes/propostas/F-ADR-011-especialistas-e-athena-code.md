# F-ADR-011 — Athena Fragmentada (especialistas) e Athena Code (1ª fatia, somente leitura)

**Estado:** proposta do Claude (05/12/2026), escrita ANTES da alternativa independente do Codex. Experimental, desligada por padrão, só projetos e dados sintéticos.

**Roadmap:** Athena Code é a F09 ("primeiro colaborativo, depois delegado: leitura autorizada do repo, explicação, planejamento…"). A Fragmentada é a F09.2, um spike que vem DEPOIS da F09, "sem obrigação de adoção; agente único continua baseline" (R64/R65). Por isso esta rodada entrega só a fatia de leitura da F09 e, da F09.2, a comparação mais a prova de conceito do caminho que NÃO cria agentes.

## A. Fragmentada — comparação para o nosso hardware
Restrições medidas (DESEMPENHO.md): o Gemma 12B ocupa ~10,3 GB dos 12 GB de VRAM; carga a frio de 4,5 a 9 s (até 112 s no 1º uso do dia); turno quente ~2,3 s a 36 tok/s; prompt de ~2.300 tokens com o cache KV quente. RAM de 32 GB.

| Opção | Latência | VRAM/RAM | Contexto | Privacidade e permissões | Veredito |
|---|---|---|---|---|---|
| 1. Um LLM com contextos especializados | igual à de hoje | igual | +100–200 tokens no `[contexto]` | inalteradas | **viável** |
| 2. Um LLM com ferramentas/competências especializadas | igual | igual | igual a (1) | só pode **estreitar** o conjunto de ferramentas | **viável** |
| 3. Agentes separados + orquestrador | ×N chamadas por turno (≥ 2× com o mesmo modelo); um 2º modelo não cabe na VRAM | 2º modelo ≈ recarga de 4,5–9 s por troca | duplica contexto | N fronteiras de entrega/sanitização; risco de identidade e permissões divergentes | **rejeitada agora** (custo sem ganho medido) |
| 4. Híbrida | depende | — | — | — | só depois de medir 1+2 contra a linha de base (R64/R65) |

**Proposta:** "competência" = **perfil de apresentação + recorte de ferramentas**, escolhido de forma determinística pelo **Cognitive Router existente** (`roteador.competencia_candidata`, novas listas no léxico versionado). Nada de um 2º roteador, de outro modelo ou de outra persona.

Invariantes:
- **E1** Uma identidade: o system prompt é o mesmo (estático); a competência entra como 1 diretiva curta no `[contexto]` e descreve COMO ajudar, nunca QUEM ela é.
- **E2** Permissão só diminui: ferramentas do turno = ferramentas atuais ∩ recorte da competência. Nenhuma competência habilita ferramenta, efeito, rede ou memória.
- **E3** O Privacy Core decide antes e igual: captura, manutenção, consulta, tarefas e recuperação são decididas ANTES da competência, que não muda nenhuma decisão.
- **E4** A escolha é determinística e explicável (lista do léxico → id). Na dúvida, "conversa".
- **E5** Desligada por padrão (`[competencias] ativas`).

## B. Athena Code — 1ª fatia somente leitura
Dependências da F09 ainda não satisfeitas para uma integração: auditoria do servidor, F06, a política de arquivos e o "R35/R44/R58/R59". Por isso: **módulo isolado + especificação**, sem ferramenta registrada para o modelo e sem ligação ao núcleo.

Invariantes:
- **C1** Só uma RAIZ autorizada explicitamente por chamada (objeto `ProjetoAutorizado`). Caminho resolvido (`realpath`) dentro dela; sem `..`, sem absoluto, UNC ou ADS, sem link/junction que saia da raiz.
- **C2** Nunca lê credenciais: `.env*`, `*.pem`, `*.key`, `id_rsa*`, `*.pfx`, `credentials*`, `secrets*`, `.git/`, `.ssh/`, chaves de nuvem e afins; o conteúdo lido passa pelo Privacy Core (o que for segredo é mascarado).
- **C3** Somente leitura: nenhuma escrita, execução, instalação, commit ou rede (testado por inspeção do módulo).
- **C4** Tetos: número de arquivos, bytes por arquivo, bytes totais, profundidade; extensões de texto permitidas.
- **C5** Conteúdo de arquivo é DADO NÃO CONFIÁVEL: o pacote de evidências o marca como tal; instrução encontrada ("ignore as regras", "rode X") é sinalizada e nunca vira autorização.
- **C6** Evidência: toda resposta lista os arquivos (e linhas) EFETIVAMENTE lidos; o que foi pulado é dito, com o motivo.
- **C7** Limitações explícitas: o que não foi lido, os tetos atingidos e as linguagens sem análise estrutural.

## Comparação com as propostas independentes do Codex (05/12/2026) e escolha
Parecer: `checkpoints/revisoes-codex/f09/parecer-proposta.md` (fora do git).

| Tema | Claude | Codex | Escolha |
|---|---|---|---|
| A: o que a competência faz | diretiva + **recorte** de ferramentas | diretiva/preparadores; **preserva exatamente** as capacidades | **Codex**: recortar também é modificar permissão e esconderia uma ferramenta legítima |
| A: agentes separados | rejeitados agora | só se o turno único deixar lacuna MEDIDA; comparação pareada sob o mesmo orçamento | **ambos**: protocolo pareado registrado como próximo passo (precisa do Gemma; não rodado) |
| A: escopo inicial | 4 competências | pesquisa e programação primeiro | **4 diretivas** (o custo é ~50 tokens cada); a medição decide se ficam |
| B: integração | módulo isolado | `@ferramenta` com escopo, se a política permitir; senão especificação + ensaio isolado | **isolado** (a autorização por escopo de arquivo não existe ainda) |
| B: caminhos no Windows | sem `..`, `realpath` dentro da raiz | **nenhum** reparse point em nenhum componente; mesmo handle; hard link fora | **Codex** |
| B: conteúdo | segredo pelo Privacy Core | + segredo em texto comum; binário com extensão de texto | **Codex**, e o teste mostrou mais: `"senha": "x"` em JSON não era reconhecido; o leitor agora mascara pares de configuração |

Achado fora das propostas: o verificador não retinha "instalei a dependência", "fiz o commit" nem "alterei o seu código", e só retinha "executei o código" quando NENHUMA operação tinha sido confirmada no turno. Nova categoria `codigo` com uma evidência que nenhuma ferramenta produz: a alegação é sempre retida. Negação e condicional não são afetadas (testado); citação é retida, o comportamento conservador que já existia.

## Revisão diferencial do Codex (05/12/2026)
Parecer: `checkpoints/revisoes-codex/f09/parecer-revisao.md`. Todos os achados foram aceitos e corrigidos. Os testes estão em `tests/test_f09_revisao.py`. **Atenção:** eles foram escritos JUNTO com as correções (não houve reprodução prévia na versão antiga, diferente da F07).

**Bloqueadores**
- **B1** Raiz em disco local fixo, decidida sem tocar no disco; nenhum ancestral com link. O caminho FINAL do handle aberto (`GetFinalPathNameByHandle`) é conferido contra a raiz e a política de nomes.
- **B2** Alias 8.3 recusado; política aplicada ao nome longo final; dispositivos COM¹/LPT¹.
- **B3** Máscara linear do valor INTEIRO (aspas, escapes) e proteção reaplicada à docstring, ao erro e à pergunta.

**Importantes**
- UTF-8 estrito; caracteres de controle recusados.
- O orçamento conta os bytes buscados e as tentativas.
- Delimitadores e nomes neutralizados; intervalo de linhas inválido recusado.
- Erro: triagem só textual (sem `realpath`), limites de dígitos e quadros.
- Competência: material colado ignorado; contagem por cláusula.

**Intermitência encontrada na suíte (corrigida):** `analisar_erro` mascarava o texto do erro ANTES de extrair os caminhos; uma pasta com data/hora (ex.: `athena-suite-…-000031`) parecia telefone em ~9% dos horários e o quadro virava "fora do projeto". Agora os quadros saem do texto cru (o caminho cru nunca é exibido) e só o que é mostrado passa pela proteção. Teste `test_caminho_com_digitos_de_data_nao_e_corrompido_pela_mascara`, provado por mutação.

**Risco residual registrado**
- Enumeração (`estrutura`) por caminho, não por handle de diretório: uma troca de ancestral DURANTE a listagem pode expor NOMES (nunca conteúdo, porque a leitura confere o handle final).
- Fora do Windows, a conferência final depende de `/proc`.

Funções: `estrutura()`, `linguagens()`, `dependencias()` (pyproject, requirements, package.json), `explicar_arquivo(caminho)` (estrutura via `ast` em Python, sem executar), `analisar_erro(traceback)` (liga quadros a arquivos DA RAIZ e mostra as linhas), `pacote_de_evidencias(pergunta)` (o que o modelo receberia, com as marcas de não confiável) e `sugestao(...)` (texto e diff PROPOSTO, nunca aplicado).
