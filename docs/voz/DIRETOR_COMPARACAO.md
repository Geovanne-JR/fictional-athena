# Diretor de Expressividade — comparação Claude × Codex e revisão cruzada (06/12/2026)

Propostas escritas de forma INDEPENDENTE: a do Claude (`DIRETOR_PROPOSTA_CLAUDE.md`) antes de o Codex receber a
tarefa; a do Codex (`AVE-B_DIRETOR_CODEX.md`) sem acesso à do Claude.

## Convergência
| Ponto | Claude | Codex |
|---|---|---|
| Base recomendada | **A determinística**; C como experimento posterior | **A determinística**; a bancada também permite testar C com sugestões sintéticas |
| B (Gemma gera a intenção) como base | não: custo por turno, superfície de alegação, consistência | não (mesma conclusão) |
| Estado operacional vence a sugestão | regra 1 | `_dirigir`: qualquer sinal de falha/recusa/pendência → cauteloso/sério |
| Texto da voz | só o já retido, sanitizado e verificado; normalização depois, reconferida | só a `texto_sanitizado` da liberação, e a fala precisa ser EXATAMENTE a realização oral pré-aprovada |
| Eureka | só com evidência confirmada no turno | sugestão aceita só como rótulo; na tela vira "curiosa" (nunca representa operação concluída) |
| Fallback | texto + aviso, nunca outra voz | idem (`AVISO_POR_ESCRITO`) |

## Divergências
| Ponto | Claude | Codex | Decisão |
|---|---|---|---|
| Marcadores entre colchetes | fala o texto sem o marcador, reconferido pelo Privacy Core | QUALQUER colchete manda a resposta inteira só por escrito | **Codex na PoC** (mais seguro); a integração deve distinguir referências `[n]` de marcadores de proteção, senão respostas com fonte nunca são faladas |
| Vocabulário de estilo | neutro/caloroso/espirituoso/sério/alerta | explicativo/acolhedor/cauteloso (mapeado a neutro/alerta do motor) | em aberto: depende dos controles que o motor escolhido oferecer (AVE-A) |
| Onde mora | ao lado do `Diretor` de reações | `experimentos/voz/` isolado, reaproveitando `Voz`, `Diretor`, `Quadro`, `preparar_fala` | **Codex** (isolado até o P3) |

## Revisão do Claude sobre a PoC do Codex
- Aplicada sem ajuste; **31 testes passam** na 1ª aplicação.
- **Mutação dirigida, 6/6 detectadas:** estado operacional não vencer (3 falham); aceitar texto/canal não aprovado (8);
  tirar a barreira de marcador (3); falar diferente do aprovado (1); aceitar quadro de outro turno (3); aceitar
  sugestão depois da publicação (1).
- Achados menores: (1) colchete bloqueia toda fala (ver divergência); (2) tabela de pronúncia fixa no código — na
  integração vira dado versionado junto com o perfil vocal; (3) ritmo/intensidade ainda são só metadados (o motor
  simulado não os usa) — a validação real depende do motor da AVE-A.
- Não integrado ao servidor nem ao núcleo (como pedido). Entra no P3 quando a voz for ligada.
