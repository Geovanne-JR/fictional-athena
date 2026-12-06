# Cronos — convivência do Gemma com voz, presença e persistência

Revisão do material fornecido do commit `3da509f`, em 06/12/2026. Alvo de laboratório: Windows 11, Ryzen 5 5600 com 6 núcleos físicos e 12 processadores lógicos, RTX 3060 de 12 GB e 32 GB de RAM.

**Decisão para a primeira medição:** manter o Gemma na configuração de referência e variar a carga concorrente na CPU. Com 10,7 GB já ocupados na placa, a diferença nominal até 12 GB é apenas 1,3 GB. Ela inclui a folga necessária para os picos do próprio Gemma, do desktop e de outros clientes da GPU. Falta uma série temporal em unidades uniformes para decidir se cabe um segundo motor na placa.

## Revisão cruzada do commit

A gravidade indica a consequência de confiar na conclusão do relatório. Os cenários abaixo resultam da leitura dos arquivos embutidos. A execução offline e as medições históricas são resultados informados pelo projeto.

| Gravidade | Arquivo | Problema, cenário e consequência | Correção ou prova indicada |
|---|---|---|---|
| Alta | `scripts/hefesto/verificar_instalacao.py`, `tests/test_triade.py` | `rastreados_pessoais()` lê `stdout` e ignora `returncode`. Em uma cópia sem `.git`, Git pode retornar 128 e saída padrão vazia. O teste aceita `[]` como prova de privacidade. Sem executável Git, o mesmo procedimento acusa problema. | Distinguir conferido, rastreado e impossível conferir. Testar um repositório descartável com arquivo rastreado, um limpo e uma pasta sem Git. Usar `ls-files -z` para nomes com espaços. |
| Alta | `scripts/hefesto/verificar_instalacao.py`, `docs/triade/HEFESTO.md` | A consulta cobre `config/perfil.md`, `.env` e `data`. Um acervo em outra pasta rastreada passa. O caminho configurado para dados aparece no relatório, mas sua localização não decide a aprovação. Um nome pessoal de arquivo rastreado também pode aparecer literalmente em `problemas`. | Descrever precisamente as três verificações. Verificar em separado o destino efetivo de dados, o acervo e o conteúdo do artefato de distribuição. Relatar categoria e contagem quando o nome puder ser pessoal. |
| Alta | `scripts/hefesto/verificar_instalacao.py`, `tests/test_triade.py` | `conferir_trava()` verifica inclusão em uma direção. Um pacote extra passa. Uma trava vazia também passa. Linhas sem `==` são descartadas e uma segunda entrada do mesmo nome sobrescreve a primeira. O teste não chama `main()`. | Falhar em trava vazia ou inválida, detectar duplicatas por nome normalizado e comparar os dois conjuntos no ambiente de distribuição, com exceções explícitas para o projeto e ferramentas admitidas. Testar a política com inventários sintéticos. |
| Média | `tests/test_triade.py`, `scripts/hefesto/licencas.py` | O teste de licenças percorre todo o interpretador. Um utilitário de desenvolvimento fora da trava com licença desconhecida reprova a suíte. Uma expressão como `GPL-3.0-only AND MPL-2.0` cai em `atencao` e passa. Uma expressão com `MIT` e um termo desconhecido também pode passar. | Separar o inventário de distribuição do ambiente de desenvolvimento. Enviar expressões compostas não reconhecidas para revisão e conservar a expressão original. O resultado “42 de 43” depende do inventário usado. |
| Média | `docs/triade/HEFESTO.md`, `requirements-lock.txt` | A instalação offline em 4 s com 120 testes demonstra recuperação naquele Windows com cache disponível. As versões exatas não identificam os bytes dos wheels, o backend de build do editável nem a disponibilidade de todos os artefatos em outro cache. O cabeçalho da trava aponta para `docs/hefesto/HEFESTO.md`, diferente do caminho entregue. | Registrar plataforma, Python, uv e hashes dos artefatos para uma prova de distribuição. Repetir instalação e atualização em ambiente descartável. |
| Média | `docs/triade/HEFESTO.md`, `scripts/hefesto/verificar_instalacao.py` | A instalação inicial instala `-e .` separadamente. A atualização e a volta usam apenas `uv pip sync` da trava, que não lista o projeto. A sincronização pode remover o editável. A inserção de `RAIZ` em `sys.path` ainda permite importar `athena` diretamente do checkout. | Reinstalar o projeto após a sincronização nos dois sentidos e verificar os metadados do pacote e o ponto de entrada a partir de outra pasta. |
| Média | `scripts/atlas/analise_estatica.py`, `tests/test_triade.py`, `docs/triade/ATLAS.md` | O grafo cobre `*.py` de primeiro nível e apenas `ImportFrom` com `level == 1`. Um ciclo feito com `import athena.modulo`, com subpacotes ou com 13 módulos pode passar. Uma importação local ou usada apenas para tipagem também entra no mesmo grafo. A mutação relatada prova o caso exercitado. | Restringir o enunciado da garantia ao grafo efetivamente construído. Antes de ampliá-la, testar importações absolutas, subpacotes, ciclos longos e a política para importações locais e de tipagem. |
| Média | `scripts/atlas/analise_estatica.py`, `docs/triade/ATLAS.md` | `sem_uso()` conta palavras em texto bruto. Um comentário, um homônimo em outro módulo ou uma referência só em teste esconde uma definição sem consumidor de produção. Um nome montado em execução pode produzir um falso candidato. Definições decoradas são excluídas e `AnnAssign` não entra na coleta. | Tratar as cinco constantes como candidatas à inspeção. A afirmação de que toda função de produção tem uso excede o método. Não há fundamento aqui para remover código. |
| Baixa | `scripts/atlas/analise_estatica.py` | `ast.walk(no)` inclui funções aninhadas. Parte das 99 ramificações atribuídas à função externa pode pertencer a funções internas. | Usar o número como medida da árvore inteira. Para comparar responsabilidades, contar cada corpo sem descer em outra definição. |
| Média | `scripts/desempenho/perfil_turno.py`, `docs/triade/CRONOS.md` | Dividir 2,3–12,9 ms por 2,48 s dá aproximadamente 0,09–0,52%. São medianas de roteiros diferentes, com e sem modelo. O RSS de 56 para 57 MiB mostra pequena variação observada. A coleta com `gc.collect()` e os pontos inicial e final podem ocultar picos. | Registrar “ordem de grandeza nos roteiros medidos”. Para decompor o turno, instrumentar os marcos do mesmo turno. Para memória, amostrar pico, série temporal e memória privada. |
| Média | `scripts/desempenho/medir_desempenho.py`, trecho `parte_b` | `m.get(...) or 0` transforma métrica ausente em zero e altera a mediana. Marcar o primeiro turno como frio após descarregar o modelo também mistura recarga do runner com cache de disco frio. | Contabilizar amostras inválidas e distinguir modelo descarregado, cache do SO quente e primeira leitura após reinício. Para o controle frio, medir antes de qualquer `--ler-antes`. |
| Baixa | `scripts/desempenho/perfil_turno.py`, `docs/triade/CRONOS.md` | `max_ms` e `primeiro_ms` são valores distintos. O cabeçalho “Máximo (1º turno)” exige conferir ambos. Para poucas amostras, `int(0.95*n)-1` pode subestimar o p95 por posto. | Mostrar primeiro e máximo separadamente. Declarar o estimador de percentil e validar `--turnos > 0`. |

O evento de HUD de 8,8 µs mede o custo do evento no roteiro informado. Decodificar uma imagem, enviá-la à GPU, apresentar um quadro e manter o ritmo da animação são operações adicionais. Do mesmo modo, os 0,07 ms para preparar fala precedem a síntese e a reprodução.

## Orçamento inicial

**Medido** significa valor histórico informado pelo projeto. **Estimado** inclui contas derivadas e limites escolhidos para o ensaio. **Desconhecido** indica uma grandeza que ainda precisa ser instrumentada. Os valores de GB abaixo preservam as unidades do relatório original. Na nova coleta, registrar bytes ou MiB e a capacidade total lida do mesmo contador.

| Componente | Medido no projeto | Orçamento estimado para o ensaio | Desconhecido decisivo |
|---|---|---|---|
| Gemma e Ollama | 35,5 tok/s, primeira palavra 0,44 s e turno quente 2,48 s, medianas. Ocupação **total da placa** de 2,4 GB antes e 10,7 GB depois em uma rodada. Faixa carregada informada de 10,3–10,7 GB. | Incremento observado de cerca de 8,3 GB naquela rodada. Usar 1,3 GB como diferença nominal no pior ponto informado. Reservar a configuração atual do Gemma para a primeira comparação. | CPU do runner e do servidor, RAM privada, picos de VRAM no prefill e no decode, variação com contexto e clientes concorrentes. |
| TTS em CPU, por exemplo com backend GGML | Nenhum motor vocal medido. | Ensaiar demanda de 1, 2 e 4 trabalhadores. Pesos, buffers e saída PCM consomem RAM. Um segundo de PCM mono de 16 bits a 24 kHz ocupa 48.000 bytes antes de cópias. | Tamanho do motor, instruções utilizadas, RAM residente, segundos de síntese por segundo de áudio, latência do primeiro trecho e do cancelamento. |
| TTS em GPU | Nenhuma medição. | Para cada candidato, somar pesos residentes, buffers de trabalho e custo do runtime ao pico conjunto com HUD. Manter margem positiva durante toda a rodada. | Pico temporário na carga e na síntese, concorrência de execução, deslocamento do Gemma para RAM e queda de tok/s mesmo quando os pesos cabem. |
| STT em CPU | Nenhuma medição. | Ensaiar 1 ou 2 trabalhadores isoladamente e cargas totais de 2 e 4 para sobreposição com TTS. Usar áudio sintético de arquivo na futura medição de motor. | RAM dos pesos e das janelas, tempo entre fim da entrada e transcrição final, atraso acumulado em processamento contínuo. |
| HUD e animações | Evento do HUD 8,8 µs no roteiro informado. | Para uma meta experimental de 30 quadros/s, o orçamento de apresentação é 33,3 ms por quadro. Uma superfície RGBA de 1920 × 1080 ocupa cerca de 7,9 MiB antes de buffers adicionais. | VRAM de superfícies, atlas e decodificador, tempo de quadro p95, quadros perdidos e uso de CPU na presença de síntese. |
| Persistência e núcleo | Cenário de memória sem modelo 4,8 ms p50 e 8,1 ms p95. Outros roteiros informam 3,4 ms para anotar e 10,4 ms para turno com fato recuperado. | Manter a durabilidade existente. Medir transações concorrentes com fala e renderização em uma base sintética. | Pico de I/O, fila de escrita, pausas de sincronização, crescimento do banco e do WAL, RAM privada na sessão conjunta. |
| SO e restante da máquina | Capacidade informada de 32 GB de RAM e 6 núcleos/12 threads. | Começar com até 4 trabalhadores adicionais. Usar 6 apenas como ensaio de pressão. Como critério provisório de laboratório, buscar ao menos 4 GiB de RAM disponível no pior ponto. | RAM disponível e comprometida, paginação, temperatura, frequência efetiva e demanda de processos de fundo. |

O GGML publica suporte a diferentes backends, inclusive CPU e CUDA. A disponibilidade de um backend compatível com um motor e seus pesos precisa ser confirmada para aquele motor. Não há benchmark vocal publicado adotado como previsão para este Ryzen, nem candidato a baixar nesta etapa. [Projeto GGML](https://github.com/ggml-org/ggml)

## Ensaio repetível da disputa de CPU

Da raiz do repositório, com Ollama local já disponível e o modelo já instalado, executar em PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts\desempenho\convivencia.py --processos 1 2 4 --pares 6 --saida "$env:TEMP\athena-convivencia-01.json"
```

A saída deve ter nome novo. Usar o mesmo commit, modelo, digest, contexto, parâmetros e plano de energia nas repetições. Fechar outros clientes de inferência para a série de referência. Anotar à parte versão do driver, temperatura, uso do desktop e se havia renderização ativa. Repetir a sessão completa depois, com outro nome de arquivo. Um primeiro teste funcional pode usar `--processos 1 --pares 2`.

O script fala diretamente com `/api/chat` em `127.0.0.1`, com contexto sintético fixo, entrada repetida, aquecimento descartado e limite de saída. O histórico da Athena fica fora deste experimento. A repetição favorece reaproveitamento de prefixo. O número efetivo de tokens de entrada reportado pelo runner fica no JSON. Preservar o mesmo contexto permite isolar a disputa de CPU; variar o contexto exige outra série. A API publica contagens e durações de avaliação. `/api/ps` informa o digest e a memória atribuída ao modelo. [API de conversa do Ollama](https://docs.ollama.com/api/chat) · [Modelos residentes](https://docs.ollama.com/api/ps)

Cada processo faz trabalho contínuo e independente. O escalonador escolhe os processadores lógicos; quatro processos representam demanda de até quatro threads ocupadas e podem compartilhar núcleos físicos. `cpu_equivalente` informa os segundos de CPU efetivamente recebidos pelos trabalhadores por segundo de parede. A conta inclui a janela da requisição e as leituras dos contadores. GGML, FFT, inferência quantizada e transferências de memória têm perfis diferentes do laço sintético. [Processos independentes no Python 3.12](https://docs.python.org/3.12/library/multiprocessing.html)

Cada par tem seu controle com zero trabalhadores. A ordem controle/carga é balanceada; a ordem dos pares é embaralhada com semente fixa. O script descarta a partida dos processos antes da requisição, exige um evento terminal válido e registra as amostras individuais. Uma falha invalida a execução. Examinar os pares, a contagem de tokens, o motivo de término e a carga entregue antes de comparar medianas.

| Campo | Interpretação |
|---|---|
| `tokens_s` | `eval_count / eval_duration` do runner, com duração convertida de ns para s. |
| `primeiro_conteudo_s` | Da chamada local até receber o primeiro conteúdo visível com caractere não branco. |
| `primeira_palavra_s` | Do mesmo início até reconhecer uma sequência de letras ou dígitos seguida de delimitador, ou encerrada pelo evento final. Inclui espera do cliente local para ler o fragmento. |
| `total_s` | Tempo da requisição até o evento final. |
| `queda_tokens_pct` | `100 × (1 − taxa_carga / taxa_controle)` no par. Positivo indica perda. |
| `atraso_palavra_ms`, `atraso_total_ms` | Diferenças carga menos controle no par. Um valor negativo é preservado. |

A primeira palavra da API, a métrica histórica `primeira_palavra_s` do núcleo, a liberação de `resposta` pelo verificador e a primeira amostra tocada são marcos distintos. Comparar o controle do script com sua própria carga. Para ligar o resultado ao produto, repetir o roteiro de `medir_desempenho.py` em sessão isolada e registrar os marcos do mesmo turno, sem armazenar conteúdo.

## Matriz para a próxima rodada de laboratório

1. **Gemma com pressão na CPU.** Executar o script acima. Como critério de triagem proposto, investigar qualquer condição que se repita em duas sessões com queda mediana acima de 10% em tok/s ou atraso mediano maior que 100 ms na primeira palavra. Seis pares servem para triagem. Para avaliar caudas, ampliar para pelo menos 30 pares e publicar também dispersão e amostras brutas.
2. **TTS e STT reais em CPU, quando homologados para laboratório.** Medir cada motor sozinho, depois sobreposto à geração e por fim escalonado em fases. Incluir o caso de uma nova entrada enquanto a fala anterior está sendo cancelada. Usar texto sintético aprovado e entrada de áudio sintética de arquivo. Medir fator de tempo real como segundos de processamento divididos pela duração do áudio. Um fator menor que 1 ainda pode esconder um primeiro trecho demorado.
3. **TTS em GPU.** Antes da experiência, obter do pacote o tamanho dos pesos e uma medição isolada de pico. Na rodada conjunta, amostrar VRAM total usada/livre e RAM disponível, por exemplo a cada 200 ms, e registrar a colocação do Gemma antes e depois. A amostragem pode perder alocações breves. Incluir a carga inicial e o maior trecho permitido. Interromper o ensaio se houver falha de alocação ou paginação sustentada. Não descarregar nem reduzir o Gemma entre os lados de um par.
4. **HUD, animações e persistência.** Repetir o controle com HUD parado, animação ativa e animação durante escrita. Registrar tempos reais de apresentação, quadros perdidos, CPU por processo, RAM privada, bytes de I/O, duração de commit e VRAM total. Usar uma base temporária sintética. Um produtor de eventos sem consumidor gráfico não cobre essa experiência.
5. **Latência percebida e modos.** Medir com relógio monotônico entrada final, transcrição final, primeira palavra, aprovação de `resposta`, início da síntese, PCM pronto e `ao_iniciar` do reprodutor. Usar reprodutor de laboratório; identificar o marco simulado no relatório. Registrar turno completo, fila e cancelamento. Preservar silencioso e discreto. O HUD segue estado operacional confirmado mesmo quando a sugestão expressiva diverge.

A decisão CPU/GPU depende de quanto cada cenário acrescenta à primeira resposta aprovada e ao início de áudio sem comprometer o turno seguinte. Até a devolução dos JSONs, a convivência permanece sem medição no projeto.

## Resultado medido (06/12/2026 — script do Codex, executado pelo Claude nesta máquina, Gemma real)
`python scripts/desempenho/convivencia.py` (padrões: 1, 2 e 4 processos de carga sintética de CPU; 6 pares pareados;
semente 42). Medianas pareadas (com carga − sem carga):

| Processos de carga | Queda de tok/s | Atraso da 1ª palavra | Atraso do turno |
|---|---|---|---|
| 1 | 0,06% | +0,5 ms | −3,4 ms |
| 2 | 0,05% | −11,9 ms | −14,9 ms |
| 4 | 0,59% | −4,6 ms | +5,1 ms |

Leitura: com o modelo inteiro na GPU, até 4 núcleos ocupados por carga de CPU não degradam a geração de forma
mensurável (diferenças dentro do ruído; atrasos negativos = variação natural). **Evidência a favor** de um TTS/STT na
CPU convivendo com o Gemma. **Limite:** a carga sintética não reproduz o uso de memória/barramento de um motor real,
nem a sincronia de áudio; repetir com o motor escolhido (protocolo AVE-D).
