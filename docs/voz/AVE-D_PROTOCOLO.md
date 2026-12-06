# AVE-D — Comparação vocal e operacional

Protocolo proposto em 06/12/2026 para Python 3.12, Windows 11, Ryzen 5 5600, RTX 3060 12 GB e 32 GB de RAM. A seleção da identidade definitiva fica com o dono e o laboratório vocal. O objetivo é descobrir se uma tomada conserva a mesma Athena, fala português brasileiro de maneira conversacional e pode ser interrompida enquanto o Gemma permanece disponível.

## Material e referência

Usar o arquivo existente `experimentos/f05_voz/benchmark/corpus_ptbr.json`, com 66 itens nas 11 categorias da F05. Preservar ID, texto, pontuação e categoria. O medidor grava SHA-256 dos bytes do corpus. O relatório final deve conferir os 66 IDs distintos e a cobertura por categoria. `--limite` serve apenas a ensaios de funcionamento.

A referência auditiva é **ATH-VOICE-N v011**, voz-base Leonor pt F 1. Age 35 na interface, Pitch 0, Intonation 0, Soft +1,5, Authority +1,5, Bright +1, Chatty +1,5, Liveliness +5, Pace +1. Guardar, no arquivo privado do experimento, revisão do Studio, checkpoint, decodificador, embedding ou ID e hash de voz, pacote de direção, controles desabilitados pela voz, doses efetivas, modo de referência, normalização, parâmetros de amostragem e configurações de streaming e de atenuação da direção.

Se houver tomadas originais, conservá-las em WAV sem processamento como âncoras. Se só houver os valores descritos pelo dono, registrar **reconstrução v011**. Guardar uma tomada WebGPU e uma GGML da mesma frase para comparação de backend. Idade 35 é uma coordenada perceptual do Studio. Para o adaptador GGML usar o ID da voz desenhada ou a dose efetiva exportada com a voz-base. Conferir que textura e idade não foram aplicadas duas vezes. Uma identidade de outro motor recebe seu próprio código de condição.

## Desenho pareado

1. **Congelar o plano.** Guardar fora do repositório um manifesto com condições, hipóteses, versões, hashes, ativos aprovados, número de threads, GPU monitorada, quantização, política de energia, cenário do Gemma e orçamentos de latência/memória. Não registrar nome de usuário, caminhos pessoais, texto privado ou gravações de pessoas. Identificar ouvintes por códigos.
2. **Triagem balanceada.** Selecionar por ID dois itens de cada categoria, antes da escuta. Usar os mesmos 22 em todas as condições. `--ids` aceita um JSON contendo a lista de IDs. Para triagem de pronúncia, escrever antecipadamente leituras aceitáveis de siglas, datas, moeda, unidades e estrangeirismos. Admitir variantes brasileiras válidas.
3. **Uma alteração por vez.** Começar pela v011 inteira. Testar, em sessões separadas, por exemplo Chatty +1,0 e +2,0 contra +1,5; Liveliness +4 e +6 contra +5; Pace +0,5 e +1,5 contra +1. Conservar todos os outros valores. Testar idade em outra série e com deslocamento pequeno. Só combinar alterações que tenham sobrevivido à escuta pareada. Voltar a comparar a combinação com a v011 e com cada alteração isolada.
4. **Trechos.** Escolher itens já existentes com duas orações. Marcar a fronteira em pontos de código do texto original, como intervalo `[início, fim)`. Fazer uma tomada sem marcação, uma global e uma local com o mesmo controle, direção e semente. Anotar oração atingida, vazamento para vizinhas, pausa ou emenda. Em GGML guardar `X-Control-Span-Follow`. Num motor sem esse recurso, marcar “sem suporte”. Dividir a frase em duas requisições seria outra condição.
5. **Sementes e estilo.** Usar, por exemplo, `7,19,43` como sementes de síntese pareadas. Registrar a semente enviada, o mecanismo que a aplica e o backend. Repetir uma tomada com a mesma semente como controle de repetibilidade. Para motores sem semente controlável, marcar repetições como tais. A semente de ordem do corpus é independente. Ensaiar casual, didática, humor e alerta. Para separar emoção de vocabulário, repetir os mesmos itens em pelo menos duas intenções plausíveis. O rótulo `--estilo` informa o alvo; só alegar controle quando o adaptador aplicar uma direção e ela estiver registrada.
6. **Confirmação.** Rodar os 66 itens com as três sementes para cada condição finalista. Contrabalançar a ordem das sessões entre motores e cenários. Fixar pontuação e segmentação; se uma pipeline precisar de outras divisões, registrar isso como fator. Analisar diferenças por frase primeiro, depois agregar por categoria. Guardar falhas, tomadas vazias e interrupções no denominador.

## Medidas automáticas

| Medida | Definição e uso |
|---|---|
| Carga | Tempo do construtor do adaptador. Para um servidor já residente isso mede conexão/verificação. Medir bootstrap do processo separado até `/health` e primeira tomada em ensaio frio próprio. |
| Primeiro áudio | Tempo desde iniciar a requisição até receber o primeiro bloco PCM não vazio, alinhado e utilizável pelo cliente. Inclui conversão do adaptador. Um cabeçalho HTTP ou WAV não conta. Em lote, o valor acompanha a síntese completa. PCM inicial pode conter silêncio. |
| Tempo total e RTF | Tempo até esgotar o fluxo, incluindo sua finalização, sem gravação do WAV. `RTF = total_s / duração_do_PCM_s`. Guardar p50, p95 por posto `ceil(0,95 × n)`, tamanho amostral e falhas. RTF abaixo de 1 mede vazão. Verificar também lacunas entre blocos e subalimentação na futura fila de reprodução. |
| RAM e VRAM | Amostrar antes da carga, durante carga/síntese e ao fim. RAM RSS da árvore do medidor e dos PIDs externos indicados, RAM usada pelo sistema e VRAM global da GPU selecionada. Registrar valores absolutos e diferença pico menos nível inicial. Picos amostrados são limites inferiores. RSS somada pode contar páginas compartilhadas. Variações globais incluem Gemma, desktop e driver. |
| Convivência | Três cenários separados: Gemma ausente, residente ocioso, residente gerando uma carga sintética repetível. Confirmar residência fora do medidor no início e fim e durante o ensaio ativo. Anotar modelo/digest, contexto, prompt público fixo, tokens gerados, tokens/s, tempo do primeiro token e recargas. Comparar Gemma isolado com Gemma + TTS sob a mesma carga. `--gemma` apenas registra a condição declarada. |
| Sessão longa | Repetir ciclos com um único motor carregado por pelo menos 30 minutos e 100 requisições completas. Registrar falhas, cortes, repetição de palavras, fila acumulada, deriva da memória e p50/p95 no início e no fim. Comparar as mesmas frases e sementes nos dois períodos. Dimensionar `--ciclos` por um piloto curto. |
| Interrupção | Em ensaio separado, emitir cancelamento após um atraso fixo a partir da requisição. Repetir com atraso curto e atraso que, pelo piloto, caia durante produção de PCM. Gravar se já havia áudio, instante real do pedido, tempo até retorno do adaptador e PCM entregue após o pedido. Se a síntese terminar antes, marcar “terminou antes”. Se exceder a espera, registrar timeout e encerrar a sessão. |

Para o pico adicional de um servidor externo, há **duas linhas de base**. A primeira deve ser capturada antes de iniciar o servidor. A segunda, imediatamente antes da requisição, já inclui seus pesos. Com `--pid-motor`, o medidor captura a segunda e os picos de inferência. Para estimar o acréscimo desde o servidor ausente, comparar com a primeira sob o mesmo estado do Gemma. Uma consulta `nvidia-smi` indisponível gera `null`. Uma diferença global de zero não prova ausência de alocações transitórias.

Manter a primeira requisição do processo identificada. Fazer uma rodada fria em processo recém-iniciado e outra quente com aquecimento explícito. Para GGML, registrar também o ciclo de vida do servidor. Não misturar percentis frios/quentes. O início do primeiro bloco, o início de fala audível, a saída do alto-falante e o descarte da fila têm relógios diferentes.

Para interrupção de produto, instrumentar em ensaio posterior o produtor, a fila e o reprodutor existentes. Usar saída virtual ou sumidouro sintético, registrar pedido, último bloco aceito, fila esvaziada, confirmação de parada do reprodutor e fim do trabalho no servidor. O medidor entregue observa o lado cliente. Fechar HTTP pode deixar computação no servidor. A F05 relata cerca de 12 ms no reprodutor testado; esse número não preenche nenhuma célula de cancelamento de síntese.

## Escuta cega

O operador conserva as sessões originais com medidas, manifesto e chave. Montar **um lote comum** por bloco de escuta, com tomadas de todas as condições comparáveis. A ferramenta copia as tomadas completas em ordem aleatória para WAV PCM16 LE, mono, 44,1 kHz, com identificador aleatório e sem tags. A conversão da cópia de escuta mantém ganho e pausas. Os originais na taxa nativa ficam disponíveis para investigar artefatos de conversão. Distribuir ao laboratório somente `escuta/`, que contém os WAVs e a ficha CSV; a chave fica em `privado/`. O operador guarda a correspondência das âncoras e das condições até congelar as notas.

Usar blocos curtos, por exemplo 20–30 tomadas por ouvinte. Formar blocos balanceados por categoria, motor, semente e posição antes de montar o lote. Para teste AB/BA, dar aos ouvintes pares da mesma frase e semente, com ordem invertida em metade dos pares. Inserir duplicatas cegas e uma âncora v011 por bloco de identidade. Para a pergunta “é a mesma voz?”, reproduzir também um par neutro/expressivo de frases diferentes. A ferramenta embaralha os arquivos; o balanceamento dos blocos, as âncoras, os pares e as duplicatas são tarefa do operador. Uma mesma sessão pode ser dividida por IDs na origem.

Primeira passagem sem transcrição para naturalidade e inteligibilidade. Na segunda, fornecer texto sintético e intenção-alvo para pronúncia, pausas e adequação. Manter dispositivo e volume de escuta fixos. Não normalizar cada frase isoladamente no ensaio principal, pois intensidade faz parte da interpretação.

| Coluna da ficha | 1 | 3 | 5 |
|---|---|---|---|
| Naturalidade | leitura mecânica | aceitável, com trechos lidos | conversa espontânea |
| Identidade | voz distinta da âncora pertinente | dúvida em parte da frase | reconhecivelmente a mesma |
| Expressividade | intenção ausente ou incompatível | intenção perceptível, irregular | apropriada à situação e à intensidade pedida |
| Pronúncia BR | erros mudam o sentido | tropeço localizado | palavras e convenções soam naturais em PT-BR |
| Ritmo e pausas | pausas quebram o sentido | cadência compreensível | agrupamento, pausas e ênfases favorecem a conversa |
| Inteligibilidade | difícil recuperar o texto | requer esforço local | compreensível na primeira escuta |
| Ausência de artefatos | falhas digitais intrusivas | defeito pontual | sem defeito percebido |
| Consistência entre emoções | o par parece trocar de pessoa | há dúvida | a mesma identidade sustenta as duas intenções |

Deixar vazia uma nota que precise de par ou âncora ausente. Anotar tempo aproximado e tipo do defeito, incluindo omissão, data incorreta, clique, metálico, repetição, emenda e ênfase na palavra errada. Uma nota baixa de expressividade pode coexistir com identidade excelente. Para cada par, admitir A, B ou empate. Não revelar motor, versão, configuração ou semente antes do fechamento das fichas.

Relatar distribuição e mediana por critério, preferências pareadas e divergências por categoria. Com vários ouvintes, apresentar dispersão entre ouvintes e consistência das duplicatas. Se calcular intervalos por reamostragem, reamostrar por frase preservando o conjunto de sementes e condições pareadas. Uma única pessoa ouvindo três sementes continua sendo uma pessoa. A decisão considera separadamente erros críticos de conteúdo, preservação de identidade, qualidade e orçamento operacional definidos antes da escuta. Registrar “nenhuma condição atingiu o objetivo” quando aplicável.

## Uso do medidor

Todos os exemplos são de laboratório. O único texto sintetizado vem do corpus já existente. Saídas ficam fora do repositório. O script não instala pacotes, inicia serviços, toca áudio ou aciona dispositivos de captura.

```powershell
python experimentos/f05_voz/benchmark/medir_tts.py --motor tons --limite 2
python experimentos/f05_voz/benchmark/medir_tts.py --motor kokoro --modelo-dir D:\modelos\kokoro --voz pf_dora --sementes 7,19,43 --aquecimentos 1 --gemma residente
python experimentos/f05_voz/benchmark/medir_tts.py --motor pocket --modelo-dir D:\modelos\pocket --voz estudo01 --perfil D:\estudo\pocket6.json --sementes 7,19,43
python experimentos/f05_voz/benchmark/medir_tts.py --motor zonos --modelo-dir D:\modelos\zonos --voz id_local_aprovado --perfil D:\estudo\v011-efetivo.json --pid-motor 4321 --gemma ativo --sementes 7,19,43
python experimentos/f05_voz/benchmark/medir_tts.py --motor tons --limite 2 --interromper-ms 100
python experimentos/f05_voz/benchmark/medir_tts.py --cegar D:\estudo\sessaoA D:\estudo\sessaoB --saida D:\estudo\lotes
```

`--semente` conserva a função de controlar a ordem de ensaio. `--sementes` controla a síntese. `--aquecimentos N` executa N pedidos que ficam fora das estatísticas. Por padrão há uma semente de síntese e nenhum aquecimento. Rodar cada condição em processo próprio. `--estilo` fixa uma intenção no bloco. Sem ele, vale a convenção F05 de `alerta` para a categoria de alerta e `neutro` para as demais.

Kokoro espera `config.json`, `kokoro-v1_0.pth` e `voices/<voz>.pt`. Qwen espera o snapshot local completo, incluindo `speech_tokenizer`. Pocket espera cache Hugging Face autorizado em `<modelo-dir>/hub` e um estado de voz aprovado em `<modelo-dir>/voices/<voz>.safetensors`. O perfil Pocket aceita `{"variante":"portuguese"}` ou `{"variante":"portuguese_24l"}`. A configuração vem da versão instalada do pacote. A ausência da revisão no cache deve resultar em falha offline. A implementação Python é uma condição separada do binário Rust.

ZONOS espera servidor GGML já carregado e confirmado pelo operador em loopback. `--modelo-dir` identifica o conjunto local autorizado; o operador confere que corresponde ao servidor. `--voz` é o ID retornado por `/v2/speakers`. O perfil aceita `porta`, `parametros` globais e `trechos` indexados pelo ID textual do corpus. `parametros.controls` recebe **doses efetivas**. O medidor não converte os números da interface nem inventa o embedding. O exemplo seguinte testa uma direção global e uma local. Não representa a v011 e só se aplica se o item `exemplo` e o intervalo existirem.

```json
{
  "porta": 1919,
  "parametros": {"controls": {"delivery.conversational": 1.0}},
  "trechos": {"exemplo": [{"start": 0, "end": 4, "controls": {"delivery.tempo": 0.5}}]}
}
```

Os adaptadores fornecem `gerar(item, estilo, semente, cancelar)` e entregam blocos `Audio` mono PCM16. O medidor registra a entrega real, inclusive se um adaptador entrega apenas ao final. Kokoro entrega por segmento retornado pela pipeline; Qwen VoiceDesign pelo retorno completo. Pocket aplica a mesma voz e a semente Torch em cada tomada; o estilo nominal não implementa direção adicional. ZONOS usa o perfil explícito da sessão. Para testar outra intenção no mesmo texto com esse motor, mudar o perfil em sessão separada. `--rotulo` identifica a condição nos resultados privados.

A amostragem de memória usa `psutil`, já presente como dependência do medidor F05, e `nvidia-smi` quando disponível. O arquivo `andamento.jsonl` preserva as tentativas concluídas caso o processo seja interrompido. Só sessões fechadas têm `medidas.json`. O primeiro diagnóstico após aplicação é executar os testes sem motor, depois o ensaio com tons. Os pesos e dependências não fazem parte desta entrega.

O medidor fica fora do serviço. Na arquitetura de produto, uma sugestão expressiva só pode modular a entrega de uma resposta já aprovada no canal `resposta`, depois da retenção, sanitização do Privacy Core e verificação. Estado confirmado e modos silencioso/discreto prevalecem. Falha vocal retorna ao texto e informa indisponibilidade sem trocar de identidade.
