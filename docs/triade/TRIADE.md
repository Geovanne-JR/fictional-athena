# Operação Tríade — Atlas, Cronos e Hefesto (06/12/2026)

Branch `fenix/triade` (a partir de `28453ca`, Argos II). Objetivo: Athena mais leve, sustentável, fácil de instalar e
de manter, **sem tocar nas garantias** da Argos/Argos II. Resultado resumido: o código da Athena **não** é o gargalo
(milissegundos contra segundos do modelo); a simplificação com benefício demonstrável fica fora do alcance sem pagar
reauditoria; a instalação ficou reproduzível e verificável (trava de versões, verificador, instalação offline provada).

| Frente | Implementado | Proposto (não implementado) | Relatório |
|---|---|---|---|
| **Atlas** | analisador estático só com a biblioteca padrão; garantia permanente "sem ciclo de importação" (teste + mutação) | capacidades num registro único (ARG-36); carregador único do backup; manutenção de memória decidida uma vez; nada em `_turno`/`criar_app` sem mudança funcional | `ATLAS.md` |
| **Cronos** | medidor do turno sem modelo (`scripts/desempenho/perfil_turno.py`); medições com o Gemma | pré-aquecimento na janela de uso; medir a 1ª carga do dia com cache frio | `CRONOS.md` |
| **Hefesto** | `requirements-lock.txt` (43 versões exatas); `scripts/hefesto/verificar_instalacao.py`; `scripts/hefesto/licencas.py`; instalação OFFLINE provada numa pasta descartável (4 s; 120 testes ok); `INSTALACAO.md` corrigido (uv) | estratégia de distribuição (opções, sem escolher); licença do próprio projeto (decisão do Gegê) | `HEFESTO.md` |

## Matriz dos contratos afetados
| Mudança | Contrato | Arquivos de produção tocados | Prova | Auditoria adicional |
|---|---|---|---|---|
| Analisador estático + teste de ciclos | nenhum contrato de execução; nova garantia de estrutura | **nenhum** (só `scripts/atlas/`, `tests/`) | teste + mutação (ciclo introduzido é detectado) | não |
| Medidor de turno | nenhum | **nenhum** (`scripts/desempenho/`) | execução repetível (semente 42) | não |
| Trava + verificador + licenças | instalação reproduzível; dados pessoais fora do git | **nenhum** (`requirements-lock.txt`, `scripts/hefesto/`, docs) | instalação offline descartável + `test_triade` | não |

**Nenhum arquivo de `athena/` mudou nesta operação** → os pacotes P1 e P2-final continuam cobrindo a árvore de produção
(congelados, nada a registrar como diferença de produção).

## Divergências com o Codex
| Ponto | Codex | Claude | Decisão |
|---|---|---|---|
| Constantes sem uso | remover as que estiverem fora dos pacotes | `SAUDES` documenta vocabulário; `ESTADOS_VOZ` é o nome público para o cliente futuro da voz | mantidas (benefício nulo; clareza preservada) |
| Carregador do backup | unificar se fora do perímetro auditado | `admin` e `prealfa` estão no P2-final (parte B) | proposta para depois do P2-final |
| `_turno`/`criar_app` | preservar até mudança funcional | idem | **convergem** |
| Prioridade de desempenho | 1ª carga do modelo; decompor o turno quente | idem; o Python mede 0,1–0,5% do turno | **convergem** |
Parecer: `checkpoints/revisoes-codex/triade/`.
