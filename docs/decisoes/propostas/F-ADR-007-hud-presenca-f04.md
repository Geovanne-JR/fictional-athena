# F-ADR-007 — HUD e projeção de presença (F04.0, protótipo)

**Estado:** proposta (04/12/2026). Protótipo experimental com eventos SINTÉTICOS; não ligado ao núcleo real.

## Problema
Começar a presença visual da Athena (Roadmap F04: "HUD desacoplado, eventos já existentes, 3–5 expressões") sem que a interface invente ações, efeitos ou sentimentos, sem novas rotas de dados e sem monitorar o computador, capturar tela, ouvir o microfone ou automatizar nada.

## Opções (propostas independentes; a do Claude escrita antes de ler a do Codex)
| | Claude | Codex |
|---|---|---|
| Onde vive o estado | redutor em Python, servidor envia quadros | redutor no cliente (JS); serviço só ordena e identifica turnos |
| Estados | um eixo (ociosa, escutando, processando, refletindo, respondendo, indisponível) | **dois eixos**: sessão × fase do turno; "escuta" = campo focado (local) |
| Expressões | 5, derivadas de estado + desfechos | **4 poses de interface**, nunca do resultado nem da mensagem |
| Fontes | evento `fontes` no núcleo | idem, com proveniência e `pagina_aberta` |
| Memória | última operação confirmada | **`operacao` tipada** no desfecho; sem ela, indicação genérica |
| Turnos | — | **`turno`/`seq`**, atrasado/duplicado descartado, queda = conclusão desconhecida |
| Acervo de imagens | pasta local fora do git | **seleção local de arquivos** (URLs de objeto), nada servido nem copiado |

## Escolha
- **Projeção semântica em Python** (`athena/presenca.py`): determinística, testada no pytest e reutilizável por terminal, voz e HUD (uma Athena, vários clientes). O **cliente** guarda só estado local de apresentação (campo focado, modo discreto, avatar oculto, acervo) e o mapa fase→pose. Isso também atende à crítica do Codex: o contrato não carrega nomes de pose nem instruções de animação.
- Adotado do Codex: dois eixos; reflexão como pulso; `operacao` no desfecho de memória; `fontes` estruturadas na origem (o rodapé em texto continua para clientes antigos); escopo por turno/seq; "conclusão desconhecida"; acervo por seleção local; 4 poses (neutra, acolhedora, foco, curiosa); replays ambíguos como teste decisivo.
- **Apresentação** (`athena/web/hud.html|css|js`): estática, sem dependência, CSP `connect-src 'none'`, nada de microfone/câmera/tela/armazenamento; `innerHTML` só com o modelo SVG constante; links de fonte com `rel="noopener noreferrer"`. Avatar SVG original (ruiva, louros, sardas, toga, eclipse) como substituto do acervo.
- **Modo demonstração:** `experimentos/f04_hud/roteiros.py` (12 roteiros sintéticos, inclusive concorrência, duplicado, atrasado, queda, ferramenta sem desfecho, tipo desconhecido) → `gerar_replays.py` → `athena/web/hud_replays.js`. Abrir `athena/web/hud.html` direto no navegador (`?roteiro=<nome>&passo=<n>` pula para um ponto).

## Por quê
Mostrar incerteza sem completar a história é o requisito central; isso só se testa bem com a projeção num lugar testável e com roteiros ambíguos. Contrato aditivo: clientes atuais ignoram `fontes` e o campo `operacao`.

## Fora do escopo (F04.0)
Integração ao servidor real (F04.1: mensagem `presenca` pelo WebSocket autenticado, com `turno`/`seq` do serviço), janela sobreposta a jogos (exige testes de foco por SO), animações, voz, iniciativa.

## Critério de encerramento da F04.0
`tests/test_presenca_hud.py` verde (invariantes de evidência, determinismo, contrato do núcleo, replays em dia, sem rede/dispositivos/imagens privadas); suíte completa 0 falhas; capturas do HUD conferidas (busca com fontes, queda no meio, ferramenta sem desfecho); revisão do Codex.

## F04.1 — HUD ligado ao serviço local (04/12/2026, experimental)
**Implementado:** `Servico.sessao` (renovada quando a conversa expira ou após despedida) e `Servico.iniciar_turno` (reserva o par sessão/turno SOB a trava, aplica a expiração uma única vez, antes de a thread começar); `inicio {turno, sessao}`; `turno` e `seq` em todo evento do turno; `fim {resultado}`; `erro` com `escopo` no envelope (o `dado` continua texto para o `app.js`). Presença **por assinatura** (`assinar_presenca`): só o HUD recebe disponibilidade atual, `capacidades` (config: habilitada/desligada/bloqueada) e, após cada mensagem, o quadro da `Projecao` daquela conexão; mudanças de disponibilidade de OUTRA conexão chegam como `pronta {ocupada}` sem identidade nem eventos do outro turno (`Servico.observar/_notificar`). `Quadro.recusa = "ocupada"`: o HUD mantém o rascunho até o serviço confirmar o início. Rotas `/hud*` na lista fechada; CSP com `img-src blob:` só em `/hud` (acervo local). HUD ao vivo: WebSocket só da mesma origem; a única derivação local é a queda da própria conexão. Paleta provisória roxo/lilás/dourado; janela estreita vira discreta.
**Revisões do Codex:** r1 REJEITAR (identidade do turno antes da aceitação; ocupação desatualizada; rascunho apagado em recusa; `pong` fora da projeção) → r2 REJEITAR (cache de disponibilidade sem publicar; dupla expiração) → r3 APROVAR COM RESSALVAS (corrida de `historico()` com a reserva) → ressalva corrigida (expiração do histórico sob a trava) e coberta por teste.
**Segurança:** servidor continua só em `127.0.0.1` (o Tailscale Serve publica, inalterado); login por cookie e origem conferidos no WebSocket como antes. **Toca o servidor: auditoria do Bob obrigatória antes de usar fora do laboratório** — incluída no pacote consolidado.
**Fora do escopo:** janela sobreposta a jogos, animações, voz, iniciativa.
