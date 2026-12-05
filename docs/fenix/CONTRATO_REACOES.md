# Contrato de reações e animações (F04/F05, experimental)

Para quem produz a arte da Athena: **quais expressões existem, quando cada uma aparece e como entregar os arquivos** sem mexer em código. Decisão técnica completa: `docs/decisoes/propostas/F-ADR-008-voz-e-reacoes.md`. Código: `athena/reacoes.py`. Este contrato não muda o design do HUD, o avatar nem a identidade visual: só define os encaixes.

## 1. As expressões (IDs estáveis: o nome do arquivo pode mudar, o ID não)
| ID | Tipo | Quando aparece | Sugestão de arte |
|---|---|---|---|
| `neutra` | base | nada acontecendo; também o último recurso de qualquer expressão sem arte | pose de repouso, olhar disponível |
| `foco` | base | processando, enviando ou montando a resposta | atenção, olhar concentrado |
| `reflexiva` | base | o modelo está "pensando" (pulso de reflexão) | olhar para cima/lado |
| `falando` | base | a voz está REALMENTE tocando (inclui a pausa curta entre frases) | boca/gesto de fala; um loop |
| `ausente` | base | serviço indisponível (queda/desconexão) | esmaecida, distante |
| `alerta` | base | o turno terminou com erro | séria, atenta, sem pânico |
| `confirmacao` | pulso | memória gravada/esquecida/corrigida de verdade; ferramenta concluída | aceno, leve sorriso (curto) |
| `recusa` | pulso | pedido recusado (ex.: tema sensível) ou envio recusado por estar ocupada | gesto de "não" gentil |
| `falha` | pulso | operação falhou ou ficou indisponível | contrariedade leve |
| `fontes` | pulso | chegaram fontes da pesquisa | curiosidade, "achei" |
| `acolhedora` | intenção | tom do turno (ainda NÃO emitido pelo núcleo) | calor, proximidade |
| `curiosa` | intenção | idem | interesse |
| `humor_leve` | intenção | idem | sorriso de canto |
| `seria` | intenção | idem | neutra mais firme |

**Base** = dura enquanto houver evidência. **Pulso** = reação curta (até 900 ms), tocada uma vez, descartada se algo mais importante acontecer. **Intenção** = tom de personalidade (contrato pronto; o núcleo ainda não emite). A expressão é apresentação, não prova de sentimento.

## 2. Quem vence quando duas coisas acontecem juntas
`erro/sessão` (alerta, ausente) > `falando` > pulso > fase (foco, reflexiva) > intenção > `neutra`. Pulso mais forte substitui o mais fraco (`falha` > `recusa` > `confirmacao` > `fontes`); o mais fraco é descartado, nunca enfileirado. Anúncio de ferramenta nunca gera celebração: só o desfecho real gera pulso.

## 3. Como entregar a arte (sem mexer no código)
1. Coloque os arquivos numa pasta de acervo (fora do repositório se forem privados).
2. Edite um manifesto `reacoes_manifesto.json` com o mesmo formato de `athena/recursos/reacoes_manifesto.json`:
```json
{
  "versao": 1,
  "transicao_ms": 180,
  "expressoes": {
    "falando": {"recursos": [
      {"arquivo": "falando/loop.webm", "repetir": "enquanto_ativo"},
      {"arquivo": "falando/estatica.png"},
      {"arquivo": "falando/intensa.gif", "intensidade": "alta"}
    ]},
    "confirmacao": {"recursos": [{"arquivo": "pulsos/ok.gif"}], "duracao_ms": 700, "alternativas": ["acolhedora"]}
  }
}
```
- Formatos: `.png .jpg .jpeg .webp` (imagem), `.gif`, `.mp4 .webm` (vídeo, sempre mudo). O conteúdo precisa bater com a extensão.
- Caminho SEMPRE relativo à pasta do acervo, com `/`. Recusados: `..`, caminho absoluto, `C:`, `\\servidor`, URL, `:` no nome, nomes reservados do Windows (CON, NUL, COM1…), atalhos/junctions que apontem para fora da pasta, arquivos acima de 50 MB.
- `intensidade` opcional (`baixa|media|alta`): escolhe a variante; sem ela, o recurso serve para qualquer intensidade.
- `repetir`: `enquanto_ativo` (padrão das bases) ou `uma_vez` (padrão dos pulsos).
- Com "reduzir movimento" ligado, a imagem estática da expressão é preferida e a transição vira 0 ms.
3. Falta de arte nunca quebra nada: a expressão segue a cadeia de `alternativas` (padrões em `ALTERNATIVAS_PADRAO`) até `neutra`; sem nenhuma arte, o cliente usa a ilustração embutida. Entrada inválida é ignorada com um código de diagnóstico; o resto do manifesto continua valendo.

## 4. Sincronia com a voz
`falando` segue o estado REAL do reprodutor: começa quando o som começa e termina quando ele termina, foi interrompido ou falhou. Entre duas frases (próxima ainda sendo sintetizada) a expressão segura `falando` por até 300 ms, para não piscar; se a síntese demorar mais, volta à base. Não há movimento labial inferido do texto.

## 5. Pendências
- O HUD atual ainda usa as 4 poses provisórias (`neutra`, `acolhedora`, `foco`, `curiosa`); ligar o manifesto ao HUD depende da aprovação do design definitivo pelo Gegê.
- Servir arquivos do acervo pelo servidor (se um dia for preciso) exige abrir o arquivo e conferir o caminho final pelo handle aberto (F-ADR-008, achado adiado).
- Intenções sociais: emissão determinística a partir do `MotorEmocional` fica para depois do benchmark de voz (mesmo estilo serve à voz e ao rosto).
