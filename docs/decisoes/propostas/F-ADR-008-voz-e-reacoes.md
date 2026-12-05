# F-ADR-008 — Voz experimental (F05) e contrato de reações (F04/F05)

**Estado:** proposta do Claude (05/12/2026), escrita ANTES de ler a alternativa do Codex. Experimental: nenhuma tecnologia de síntese escolhida, nenhum modelo baixado; tudo roda com sintetizador simulado.

## Problema
1. Dar voz à Athena sem decidir ainda o motor (Kokoro × Qwen3-TTS aguardam benchmark autorizado), garantindo desde já: só fala conteúdo aprovado; interrompe na hora; nunca fala áudio de turno velho; falha não vira frase pela metade com sentido trocado.
2. Deixar o acervo artístico (imagens, GIFs, vídeos, em produção no Athena Creative Studio) entrar sem tocar na lógica cognitiva, reaproveitando a projeção de presença (F-ADR-007) e sem criar um segundo canal de estado.

## Invariantes (definidos antes do código)
- **V1 Conteúdo:** a voz só recebe texto que JÁ saiu da `RetencaoDaRodada` (evento `texto` do núcleo, depois da sanitização e da conferência das alegações). Ela pode REMOVER (markdown, links, marcas `[n]`, código) e acrescentar só frases fixas do sistema; nunca reescreve nem completa.
- **V2 Rodapé e memória:** a lista de fontes (rodapé) não é falada (marca `canal="rodape"` no `Evento`). Turno com operação de memória não fala o conteúdo (valores da memória não vão para o alto-falante, onde outras pessoas ouvem): fala só uma frase fixa ("Deixei a resposta na tela.").
- **V3 Turno:** cada trecho carrega (sessão, turno, ordem). Novo turno, interrupção, silêncio ou desconexão invalidam TUDO que for anterior: fila esvaziada, síntese em curso descartada ao terminar (época), reprodução parada.
- **V4 Ordem/integridade:** trechos de um turno tocam em ordem; se um trecho falha (síntese, áudio inválido) ou não cabe na fila, o RESTO daquele turno é descartado — nunca se pula uma frase no meio (pular "não" muda o sentido). O texto continua na tela (fallback textual).
- **V5 Limites:** fila limitada (trechos e caracteres por turno), áudio validado (taxa, duração máxima, tamanho) antes de tocar; volume em [0, 1].
- **V6 Estado honesto:** o estado da voz (`ociosa`, `sintetizando`, `falando`, `mudo`) vem do reprodutor/sintetizador real, não do texto; interrupção não alega ter "retirado" o que já tocou.
- **V7 Sem captura:** nada de microfone; STT fora desta etapa.

## Desenho proposto (Claude)
- `athena/voz.py`:
  - `Sintetizador` (protocolo: `sintetizar(texto, estilo) -> Audio` PCM16 mono) — agnóstico; `SintetizadorSimulado` (testes) e `SintetizadorDeTons` (demonstração audível, bipes por sílaba, sem modelo).
  - `Reprodutor` (protocolo: `tocar(audio, volume) -> bool` bloqueante; `parar()`) — `ReprodutorSimulado` e `ReprodutorWindows` (só biblioteca padrão: `wave` + `winsound` assíncrono, volume aplicado às amostras).
  - `Voz`: fila limitada + um trabalhador; `novo_turno`, `falar`, `interromper`, `silenciar`, `volume`; época para descartar síntese obsoleta; observador de estado.
  - `preparar_fala(texto)`: limpeza (só remove) e divisão em frases/trechos.
  - `AdaptadorDeFala`: consome as MESMAS mensagens do canal que a `Projecao` (`inicio`, `texto`, `desfecho`, `erro`, `fim`, `desconexao`) e aplica V1–V3. É mais um cliente, como o HUD.
- **Presença reaproveitada:** a voz publica `{"tipo": "voz", "dado": {"estado", "turno"}}` no canal; a `Projecao` ganha o campo `fala` (de SESSÃO, não de turno: a fala continua depois do `fim`). Quadro segue sem texto e sem nomes de pose.
- **Reações (`athena/reacoes.py`), camada de APRESENTAÇÃO** (respeita F-ADR-007: o quadro não tem pose; quem escolhe expressão é o cliente):
  - IDs estáveis: base (contínuas) `neutra`, `foco`, `reflexiva`, `falando`, `ausente`; transitórias `confirmacao`, `recusa`, `falha`, `fontes`, `saudacao`; tons de personalidade `acolhedora`, `curiosa`, `bem_humorada`, `seria` (modificadores, nunca evidência de sentimento).
  - `Diretor`: redutor determinístico com relógio injetado: `aplicar(quadro, agora) -> Cena` e `avancar(agora)`. Cena = base + transitória ativa (id, intensidade, início, fim) + tom. Prioridade: transitória de prioridade maior substitui; menor é descartada (sem fila de reações atrasadas); duração e repetição vêm do manifesto; ao expirar, volta à base (e a base volta a `neutra` quando ociosa). Modo discreto limita intensidade e só deixa passar `falha`.
  - Sincronia com a voz: `fala == "falando"` → base `falando`; reações transitórias continuam por cima.
  - **Manifesto de recursos** (`athena/recursos/reacoes_manifesto.json`): id → arquivos (imagem/gif/vídeo, caminho RELATIVO, sem `..`, sem URL, extensões permitidas) + cadeia de alternativas; `resolver(id)` percorre a cadeia até `neutra`; sem recurso nenhum → `None` (o cliente usa o SVG provisório). Adicionar arte = editar o manifesto, nunca o código.
  - Tons de personalidade: o contrato aceita a mensagem `{"tipo": "tom", ...}`, mas o núcleo ainda NÃO a emite (emissão futura a partir de regras determinísticas do `MotorEmocional`); nos testes, só sintético.

## Comparação com a proposta independente do Codex (05/12/2026)
| Tema | Claude | Codex | Escolha |
|---|---|---|---|
| O que a voz pode falar | marca `canal="rodape"` e filtro de memória no adaptador (lista de bloqueio) | evento `fala_aprovada` emitido pelo núcleo onde conhece a origem (lista de permissão) | **permissão na origem, sem evento novo:** `Evento("texto")` ganha `canal`; só `"resposta"` é falável; `"rodape"`, `"memoria"`, `"resposta_memoria"` e `""` não. Na dúvida, silêncio. (Evento novo duplicaria o texto no canal e mexeria no servidor, em auditoria.) |
| Resposta derivada de fatos | não previa | "valores de memória mesmo quando reaparecem no corpo" | **adotado:** `canal="resposta_memoria"` quando a rodada teve fatos no contexto (turno, histórico ou trânsito) → só a frase fixa |
| Limite | truncar o fim do turno | recusar a fala inteira | **Codex:** recusa inteira + frase fixa "A resposta é longa; deixei na tela." |
| Início da fala | estado "falando" ao chamar o reprodutor | só com confirmação do reprodutor | **Codex:** `ao_iniciar` do reprodutor |
| Reações: prioridade | transitória acima da base | erro/sessão > áudio > pulso > fase > intenção > neutra; pulso ≤ 900 ms, descartado se preemptado | **Codex** |
| Onde ficam os IDs | `reacoes.py` (camada de apresentação) | só no cliente | **meio-termo:** IDs e `Diretor` num módulo de apresentação testável, fora do núcleo/serviço/`Quadro` (o JS do HUD fará o mesmo mapeamento quando o design for aprovado) |
| Manifesto | caminho relativo, sem `..`/URL | + junction, UNC, ADS, vídeo mudo | **Codex** (junction/symlink via `realpath`, UNC, `:`, nomes reservados) |
| Presença da voz | campo `fala` na projeção | `audio(estado, geracao, ...)` com revisão própria | **mesma ideia:** `fala`, `fala_desfecho`, `fala_motivo`, revisão por instância |

## Revisão independente da implementação (Codex, 05/12/2026)
Parecer em `checkpoints/revisoes-codex/f05-proposta-reacoes/parecer-revisao.md` (fora do git). Cada achado aceito tem teste em `tests/test_voz_revisao.py`, escrito antes da correção.
- **Aceitos e corrigidos:** texto sem `turno` falado durante outro turno (bloqueador); avisos de estado fora de ordem e observador síncrono (risco de auto-join e de atrasar a parada) → fila de avisos ordenada sob a trava, entregue por thread própria; dois consumidores da fila; trecho truncado; limite contando só a fila; recusa sobrescrita por "concluída"; projeção aceitando voz depois da queda, sem turno ou de outra sessão; revisões presas a uma instância velha; ponte atravessando turnos; duração de pulso sem limite no uso; leitura do manifesto sem limite efetivo; comparação de caminho com `normcase`; nomes reservados (CON, NUL, COM1…); assinatura por tipo em vez de por extensão.
- **Rejeitado com prova:** "a marca de memória vale só para a rodada" — `_conversar_admitido` monta `refs` com os fatos do turno, as derivadas em trânsito e as do histórico; o teste `test_resposta_seguinte_com_derivada_no_historico_continua_marcada` mostra o turno seguinte também marcado.
- **Adiado com motivo:** troca de junction entre a validação e a abertura (TOCTOU). Hoje nada serve arquivos do acervo; quando o servidor passar a servi-los, ele deverá abrir o arquivo e conferir o caminho final PELO HANDLE aberto (requisito registrado aqui).

## Fora do escopo
Ligar a voz ao servidor/terminal real (depende da auditoria do servidor), escolher motor, baixar modelos, STT, mudar o HUD/avatar/identidade visual.
