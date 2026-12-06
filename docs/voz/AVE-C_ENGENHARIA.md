# AVE-C — Engenharia vocal e sincronização

Proposta independente de Codex para J2. O objetivo acústico é uma voz original, feminina, jovem adulta e conversacional em PT-BR, com calor, autoridade e variação de ritmo. A experiência de interação da F.R.I.D.A.Y. orienta a escuta crítica. A escolha da identidade e dos limites de interpretação pertence ao dono e ao laboratório vocal.

## Inventário conferido no material fornecido

| Componente | Comportamento que já existe | Lacuna relevante para AVE |
|---|---|---|
| `voz.AdaptadorDeFala` | Consome eventos internos, exige turno atual e canal permitido para prosa. Memória e certos erros podem emitir frases fixas. Ignora rodapé e canal desconhecido. O `fim` deixa a fila aceita terminar. | A procedência depende da ligação interna. O envelope apresentado não traz comprovante independente de aprovação nem identidade imutável de resposta. `seq` serve à deduplicação. |
| `voz.preparar_fala` | Remove links e marcas, trata código, divide frases e usa frases fixas em situações previstas. | Não é um normalizador de pronúncia PT-BR. A remoção de referências numéricas não cobre marcadores de privacidade. Uma expansão lexical muda o conteúdo entregue ao TTS e precisa de aprovação correspondente. |
| `voz.Voz`, `Sintetizador`, `Reprodutor` | Um consumidor, fila ordenada, admissão por fala inteira, limites cumulativos por turno, geração e cancelamento. Valida PCM antes de tocar. Falha descarta o restante do turno. | Estilos acústicos atuais `neutro` e `alerta`. Não há contrato de interpretação contínua, perfil versionado, alinhamento fonético nem síntese incremental dentro do trecho. |
| `voz.EstadoVoz`, `presenca.Projecao` | Estado e desfecho da voz, revisão monotônica por instância, rejeição de eventos de outra sessão ou turno. O estado de voz pode sobreviver ao `fim` da resposta. | A projeção conhece a condição da reprodução. Não fornece relógio de amostras entregue ao dispositivo. |
| `reacoes.Diretor` | Prioridade por evidência, pulsos limitados, intenção social por turno, modo discreto, movimento reduzido e ponte visual de 300 ms. | A intenção atual é definida por ID social e turno. A integração proposta precisa também vinculá-la à resposta admitida. `eureka` não é ID do manifesto. |
| `audicao.Escuta` | Uma autorização por fala, prazo, fonte explícita, VAD e interrupção com sessão e turno observados. O bruto é descartado no fluxo descrito. | Barge-in depende da detecção do início. A bancada exercita a interrupção no controlador. O ensaio do VAD com sinais sintéticos pertence à suíte de audição. |
| `ReprodutorWindows` | WAV temporário, volume aplicado às amostras e comando assíncrono cancelável via `winsound`. | O callback confirma emissão do comando. O fim é estimado pela duração com margem. Falta medição do início e fim físicos. |

O trecho de `servidor.mensagem_do_evento` preserva o canal permitido. Ele não basta para auditar toda a cadeia de retenção e conferência. O guia de integração fornecido registra voz e audição como experimentais e a ligação ao serviço como etapa posterior.

## Implementação isolada

`experimentos/voz/direcao_contextual.py` concentra o contrato tipado e uma bancada de uma resposta. A localização permite importar o código de produção em uma direção, dos experimentos para `athena`. O teste importa o módulo a partir da raiz do repositório pelo mecanismo de pacotes de namespace do Python. Não há registro de plugin, alteração de configuração, inicialização de serviço ou dependência nova.

A bancada reutiliza `preparar_fala`, `Voz`, os simulados e `reacoes.Diretor`. Os testes usam a `Projecao` existente. O adaptador experimental chama `Voz.falar` após conferir a realização oral completa. Inserir a normalização diretamente em `AdaptadorDeFala` mudaria a garantia documentada de preparação subtrativa e o comportamento das frases fixas para todos os consumidores. A bancada mantém essa alteração fora do caminho existente.

A `LiberacaoSintetica` representa a saída confiável **já liberada**, com chave, texto sanitizado e tupla oral exata. O teste fornece a tupla esperada independentemente do normalizador. O construtor da bancada é a fronteira confiável do ensaio. Aceitar esse objeto de um cliente, ou preencher a expectativa copiando a própria saída a testar, destruiria o valor da conferência. Em integração futura, a retenção deve produzir ou conferir a realização oral a partir do texto já sanitizado, preservar a separação entre canais e vincular a realização à publicação imutável. O diretor nunca emite essa liberação.

As entradas de controle da bancada são serializadas. O trabalhador de áudio pode rodar em paralelo. Uma instância representa uma resposta e um perfil. Uma integração de várias respostas deve manter **uma `Voz` por sessão**, preservar os limites cumulativos do turno e descartar intenções da resposta anterior. Criar uma `Voz` para cada publicação no serviço reiniciaria esses limites.

## Identidade, interpretação e adaptador acústico

A referência experimental informada pelo dono é **ZONOS3-Mini, Leonor pt F 1, ATH-VOICE-N v011**.

| Grupo de calibração | Valores registrados |
|---|---|
| Identidade e ponto de retorno do laboratório | Base Leonor pt F 1, idade 35, Pitch 0.0 |
| Interpretação e cor no ponto de referência | Intonation 0.0, Soft +1.5, Authority +1.5, Bright +1.0, Chatty +1.5, Liveliness +5.0, Pace +1.0 |

Essa separação é de engenharia. Um controle como `Bright` ou `Pace` pode alterar a identidade percebida. Até medir uma faixa segura, congelar **todos** os valores de v011 nas comparações de referência. O dono percebeu melhora com Chatty, Liveliness e Pace, e artefatos com mudanças grandes de identidade, sobretudo idade. O relato não isola Liveliness +5 como causa de artefatos.

Para cada perfil candidato, registrar identificador e versão imutáveis, motor e versão, variante de pesos, base vocal autorizada, parâmetros de referência, idioma, léxico de pronúncia versionado e controles de interpretação homologados com seus limites. Uma mudança de base, pesos ou parâmetros de identidade gera nova versão para avaliação. Fixar o perfil durante a fala e a sessão de comparação. O diretor não recebe controle de idade, timbre, referência de locutor ou seleção de motor.

Um adaptador por motor aprovado pode implementar `Sintetizador.sintetizar(texto, estilo, cancelar) -> Audio`. Ele recebe apenas a realização oral liberada, converte categorias em controles suportados e devolve PCM16 mono. O perfil é fixado na construção. Para testar controles por trecho além dos dois estilos existentes, a próxima bancada deve transportar metadados imutáveis junto ao próprio trecho na fila. Um atributo mutável de “estilo atual” no motor poderia aplicar a direção da segunda resposta ao áudio ainda pendente da primeira.

Se faltar um controle de interpretação, usar a interpretação de referência do mesmo perfil. Se faltar o perfil, houver erro, falta de memória ou saída acústica inválida, encerrar a fala afetada e informar no HUD que a resposta segue por escrito. Uma segunda voz, mesmo de melhor qualidade isolada, comprometeria o teste de identidade. Conversão de timbre em dois estágios fica fora da primeira comparação por acrescentar uma segunda fonte de latência e artefatos.

## Normalização PT-BR após o Privacy Core

A unidade de admissão é a publicação inteira. A sequência é sanitização e verificação, identificação da resposta, preparação de trechos, realização oral limitada, conferência integral dos trechos e admissão na fila. O normalizador recebe apenas a versão sanitizada. Não consulta memória, prompt, histórico, ferramentas nem uma tabela de valores ocultos.

A bancada exercita três casos de forma fechada: quantidade contextual `2 ciclos`, sigla `CPU` e termo técnico `bytes`. As grafias fonéticas são candidatas de laboratório. A melhor grafia depende do motor. Datas, moedas, versões, números com zeros iniciais e siglas ambíguas exigem casos próprios antes de expansão. Um léxico futuro deve usar contexto delimitado, preservar negação e unidades e recusar a fala inteira se não puder manter o significado. Nem a voz nem a projeção devem receber valores brutos para tentar resolver uma ambiguidade.

Na presença de `[restrito:cpf]`, colchetes incompletos ou `restrito:`, a bancada reserva a publicação inteira para escrita, inclusive quando o trecho anterior é inocente. Essa escolha também retém referências legítimas entre colchetes. O experimento privilegia uma fronteira verificável. No futuro, a retenção pode fornecer segmentos tipados de ocultação e autorizar uma realização específica. A conferência ocorre antes da fila e inclui limites **depois** da expansão. Uma divergência no último trecho impede a síntese do primeiro.

## Reprodução progressiva, cancelamento e sincronia

A progressão possível hoje é por **trecho completo**. Depois da aprovação textual integral, o consumidor sintetiza o primeiro trecho, valida o PCM e o reproduz, antes de sintetizar o segundo. A faixa aceita é de 8 a 48 kHz, PCM16 mono com quantidade par e não vazia de bytes e até 30 s por trecho. O limite nominal é 260 caracteres por trecho, 12 trechos e 1.200 caracteres por publicação, 24 trechos e 2.400 caracteres por turno. A PoC aplica também um teto conservador de entrada antes da normalização. Os limites e a execução sequencial dispensam pré-síntese para o primeiro ensaio.

Novo turno, interrupção, silêncio, desconexão ou encerramento invalidam a geração pertinente. Um cancelamento escopado compara sessão e turno antes de cortar a fala. A reprodução deve parar ao sinal e a fila deve esvaziar. Um motor bloqueante pode consumir recursos até voltar, mas o áudio obsoleto é descartado. “Interrupção imediata” descreve a emissão do cancelamento e a invalidação lógica. A cauda audível, o tempo de liberação do motor e a capacidade de começar a resposta seguinte são medidas distintas. Uma interrupção não desfaz áudio já tocado.

Projetar `EstadoVoz.mensagem()` na ordem das revisões. `sintetizando` mantém a boca em repouso no início. `falando` habilita a apresentação de fala. A ponte visual existente de até 300 ms vale entre trechos do mesmo turno. Ela não acrescenta evidência de áudio e não serve como relógio labial. Na falha, interrupção ou indisponibilidade, o HUD usa os códigos de estado e mantém a resposta escrita. Em discreto, preservar voz habilitada, intensidade visual baixa e somente pulsos de falha ou recusa. Em silencioso, silenciar a fila e aplicar apresentação discreta.

Para sincronia labial futura, exigir do reprodutor posição de reprodução por amostras e do adaptador uma trilha temporal vinculada a perfil, trecho e geração, quando o motor a fornecer. Descartar a trilha junto com o áudio. Medir o desvio entre o evento de reprodução e o desenho do quadro. Com o `winsound` atual, relatar apenas desvio relativo ao comando e duração estimada. O sintetizador simulado produz silêncio e não demonstra sincronia física.

## Ensaio no equipamento-alvo

**Observação relatada no projeto.** O Gemma ocupa aproximadamente 10,3–10,7 GB de VRAM na RTX 3060 de 12 GB. A diferença nominal é 1,3–1,7 GB, antes de outras alocações e reservas. No ensaio WebGPU do Voice Studio, os 3,5 GB de VRAM e 13,4 GB de RAM observados eram do sistema inteiro. Subtrair ou somar esses números como se fossem o consumo exclusivo de dois motores daria uma estimativa enganosa.

**Hipótese a medir.** Começar com Gemma residente. Registrar sistema ocioso, Gemma aquecido, sintetizador isolado e ambos residentes sob a mesma carga. Medir pico e patamar de VRAM dedicada, memória compartilhada, RAM por processo e total, tamanho do contexto e sinais de paginação. Usar tentativas frias e aquecidas com o mesmo corpus. Se não couberem juntos, avaliar execução em CPU do mesmo perfil apenas se o adaptador a suportar e o laboratório puder conferir identidade e tempo. O retorno operacional continua por escrito. Descarregar e recarregar o Gemma a cada resposta introduziria uma pausa em todos os turnos.

Registrar, por chave sintética e sem prosa nos diagnósticos, os instantes de liberação, admissão, início e fim de síntese, PCM validado, início informado pelo reprodutor, cancelamento e parada observada. Reportar número de repetições, mediana e p95, tempo até o primeiro trecho, intervalo entre trechos, fator de tempo real e cauda após interrupção. Medir separadamente duração da geração do Gemma e atraso da direção. O áudio proporcional do simulado serve para exercitar ordem e cortes. Seus tempos não predizem a velocidade de um TTS.

**Verificação prevista na worktree**, a partir da raiz e com o ambiente existente:

```powershell
.\.venv\Scripts\python -m pytest -q tests/test_ave_direcao_contextual.py
.\.venv\Scripts\python -m pytest -q tests/test_voz.py tests/test_reacoes.py tests/test_audicao.py tests/test_audiovisual_integracao.py
```

Os testes novos incluem admissão positiva, canais indevidos, outra sessão/turno/resposta, reenvio, alteração do texto, pista com campo extra, marcador protegido, expansão excessiva, prioridade operacional, áudio inválido, falha de reprodução, modos e cancelamento durante síntese ou reprodução. O último ensaio usa uma segunda fala sintética de controle diretamente na API interna de `Voz` para demonstrar que a geração seguinte progride e o áudio anterior foi descartado.

Não há resultado de pytest, benchmark acústico, medição de coexistência, download, seleção de identidade final ou habilitação de capacidade nesta entrega. A comparação de naturalidade requer o laboratório vocal. A integração de serviço continua dependente da cadeia real de aprovação e da etapa de homologação descrita no guia audiovisual do projeto.
