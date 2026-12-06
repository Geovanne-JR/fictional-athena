# Diretor de Expressividade Contextual — proposta do Claude (escrita ANTES de ler a do Codex; 06/12/2026)

## Tese
Não é um modelo nem um agente novo: é uma **função pura** `dirigir(fatos) -> IntencaoExpressiva`, sobre o que JÁ
existe, no mesmo lugar onde hoje o `Diretor` de reações escolhe a expressão (camadas por prioridade). Escolho a
**abordagem A (determinística)** como base e deixo a C (híbrida) como experimento posterior, só se a A for medida
insuficiente em naturalidade.

## Entradas (todas já produzidas hoje; nenhuma nova fonte de texto)
- `Evento` do núcleo com `canal` (só `resposta` é falável) e o texto JÁ RETIDO e sanitizado (`RetencaoDaRodada` +
  `sanitizar_saida` + verificador) — a voz nunca vê outro texto.
- `Desfecho`/`Resultado` da rodada (confirmado, falhou, recusado, pendente) — **evidência operacional**.
- Estado do `MotorEmocional` (`estado.py`) e a calibração social (gravidade, pedido de menos humor).
- Intenção do `roteador` (pergunta, pedido de ação, conversa) e a fase da presença.

## Saída (contrato tipado, imutável)
`IntencaoExpressiva(sessao, turno, revisao_da_resposta, estilo ∈ {neutro, caloroso, espirituoso, serio, alerta},
intensidade ∈ {baixa, media, alta}, ritmo ∈ {lento, normal, animado}, pausa_antes_ms, reacao ∈ IDS do contrato de
reações | None, origem: "contexto")`. Vale SÓ para (sessão, turno, revisão) — evento atrasado de outro turno é
descartado como na presença.

## Regras de precedência (determinísticas)
1. **Estado operacional vence:** desfecho `falhou`/`recusado` → `serio`/`alerta`, sem reação positiva; `confirmado` com
   evidência permite `confirmacao`; "Eureka"/descoberta só com evidência de busca/leitura confirmada NESTE turno.
2. **Calibração social vence o humor:** assunto grave ou "para com as piadas" → nada de `espirituoso`.
3. **Modo discreto/silencioso** já existentes limitam intensidade e reações (o `Diretor(discreto=True)`).
4. Só então o estado emocional modula intensidade e ritmo dentro dos limites.

## Garantias (testáveis)
- Expressividade nunca vira autorização (o diretor não chama ferramenta, não muda política, não gera texto).
- Nenhum segundo caminho de texto: o adaptador de voz recebe o MESMO texto falável já aprovado; a normalização PT-BR
  (números, siglas) roda DEPOIS da sanitização e só sobre o texto aprovado — e é conferida de novo pelo Privacy Core
  (o marcador `[restrito:cpf]` não pode virar "cpf" falado com o valor).
- Fallback: sem motor de voz, o texto segue escrito e a indisponibilidade é dita; nunca troca de voz.

## Por que não B (o Gemma produzir a intenção) como base
Custa tokens e latência em TODO turno, entra no `[contexto]`/saída do modelo (mais superfície para alegação falsa) e
a consistência depende do modelo. A medir na C: o Gemma só SUGERE estilo (1 rótulo), e as regras 1–3 limitam.
