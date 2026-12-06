# Operação Argos — relatório de simplificação arquitetural (05–06/12/2026)

Análise do Claude (sistêmica). Nada aqui foi implementado: são recomendações para o próximo coordenador, ordenadas
por benefício/risco. Regra: não substituir componente funcional por preferência.

## O que está bem resolvido (não mexer)
- **Um dono por fronteira crítica:** Privacy Core decide privacidade; `rede._admitir` é o único portão de efeito
  externo; `Resultado`/`EXIGE` é o único juiz de alegação; `Armazem` é o único escritor do banco. Nenhum módulo
  reimplementa sanitização de dado protegido (o `admin._sanitizar` só troca a pasta do usuário por `~`, outra coisa).
- **Turnos sem o modelo** (memória, tarefas, autoconhecimento) respondidos pelo núcleo: elimina uma classe inteira de
  alegação falsa.
- **Extensão por DADO** (léxico versionado, manifesto de reações): ARG-14 coube sem código novo de detecção.

## Onde a responsabilidade se espalhou
| # | Sintoma | Donos atuais | Consequência observada | Recomendação |
|---|---|---|---|---|
| S1 | **Capacidades** descritas em 6 lugares | `autoconhecimento.inventario`, `candidata.HOMOLOGACAO`, `prealfa.MODALIDADES`, `prompt.avisos_de_capacidade`, `resultado.EXIGE`, flags no núcleo | percepção sem categoria (ARG-14) até o Gemma inventar; painel divergente da política (ARG-34) | um registro declarativo de capacidades (existe / ligada / homologada / evidência que a prova), lido pelos seis — só com decisão do Gegê, porque toca o verificador (P2) |
| S2 | **Intenção do usuário** decidida por regex em vários módulos | `privacidade.decidir_captura/manutencao/consulta`, `ariadne`, `autoconhecimento`, `nucleo.pede_nova_tentativa`, `prompt` | "salva no Drive" virou captura (ARG-15) | a gramática de pedido já mora no `lexico`/`roteador`; mover os verbos de pedido para o léxico versionado, como as alegações |
| S3 | **Vigência** conferida em pontos diferentes conforme o caminho | executor, portão, núcleo (captura/tarefa), política do Code | ARG-05, ARG-16 | uma função "admitir agora" do `ContextoTurno` chamada imediatamente antes de todo efeito (o padrão do portão), em vez de checagens soltas |
| S4 | **Estado de turno no objeto `Athena`** (`_entregues_na_rodada` etc.) | núcleo | latente ARG-20 | passar o estado da rodada como valor local; não urge enquanto o serviço serializa |
| S5 | **Sessão web derivada do token** | `servidor` | ARG-28 | decidir o modelo de sessão antes do HUD definitivo |

## Complexidade que não se paga (candidatos a remoção, com evidência)
- **Competências (Fragmentada):** sem ganho medido e +26% de latência; desligadas por padrão. Manter só enquanto a
  reavaliação planejada não acontecer; se a reavaliação repetir o resultado, remover o código e a diretiva (R64/R65).
- **`config/athena_lab*.toml` antigos:** o `admin perfis` já os marca como "não se aplica"; consolidar quando a
  personalidade for decidida.

## Sustentabilidade após a transição
- O verificador é lexical: ganhar cobertura exige frases reais do modelo (como ARG-14). Manter o hábito de rodar
  `experimentos/f12_cotidiano/cenarios.py` a cada mudança de persona ou modelo.
- Testes que inspecionam estado global (o 1º teste do ARG-16 usava `gc`) poluem a suíte: preferir espiões injetados.
