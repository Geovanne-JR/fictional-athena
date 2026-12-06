# Operação Argos — relatório mestre (05–06/12/2026)

Auditoria transversal da Athena Fênix F01–F12 (base `fenix/f12-prealfa` @ `d60adc5`), na branch
`fenix/operacao-argos`. Objetivo: conhecer as garantias REAIS, corrigir defeitos comprovados e não expandir escopo.
Documentos: `ACHADOS.md` (inventário), `MATRIZ_INVARIANTES.md` (matriz + fronteiras), `SIMPLIFICACAO.md`.

## 1. Método
1. Estado conferido: 13 branches locais = remoto; `main` `dc4c8cd` e fundação `73613e0` intocadas; 154 somas dos
   checkpoints conferidas. Nenhum código alterado na etapa de investigação.
2. **Codex**, 4 investigações INDEPENDENTES por fronteira (turno/autorização; memória/armazém; servidor/presença/
   voz/audição/iniciativa; Code/operação/config), com o código embutido e sem as conclusões do Claude, exigindo
   cenário concreto. 31 achados.
3. **Claude**, análise sistêmica (donos de responsabilidade, dispersão, fronteiras) + sondas diretas (captura × destino
   externo) + mutação dirigida nas proteções existentes.
4. Triagem: só vira "confirmado" o que tem reprodução sintética que **falha em `d60adc5`**; o que o serviço impede
   (turnos serializados) vira "latente".
5. Correção na fronteira dona, menor mudança; **prova inversa** (os testes novos rodados contra o código original);
   revisão delimitada do Codex sobre as correções; mutação das regressões parciais que ele apontou.
6. **Bob:** pacote P2-Argos preparado e **não executado** (sem autorização financeira nesta operação).

## 2. Resultados
- **16 achados corrigidos** (ARG-01…19, ver `ACHADOS.md` §1): 1 bloqueador de laboratório (pré-alfa aceitava a pasta
  real), 9 importantes, 6 melhorias; 3 deles em módulos ainda não integrados (audição, reações, Code).
- **2 dependem de decisão do Gegê** (ARG-28 sessão web sem revogação; ARG-25 restauração devolve tarefas apagadas).
- **6 pendentes técnicos** para P2/P3 (ARG-22 links por domínio, ARG-24 queda na troca da restauração, ARG-27, e os
  da voz/iniciativa/Code não integrados).
- **8 latentes/hipóteses/limitações** registrados com motivo.
- **Prova inversa:** os 20 testes de regressão da 1ª rodada falharam em `d60adc5`; os 4 controles positivos passaram
  nos dois (esperado). Depois da revisão do Codex, 5 regressões PARCIAIS foram reintroduzidas uma a uma e todas
  detectadas.
- **Regressão própria pega pela suíte:** a 1ª versão do ARG-05 mudou a precedência do motivo de recusa (2 testes do
  piloto) e a 1ª versão de um teste do ARG-16 poluía o estado global (16 testes de pesquisa falhavam por ordem).
  Ambas corrigidas; a suíte só foi aceita verde.
- Suíte final (`7ff33d2`): **2090 aprovados, 0 falhas, 0 tentativas de rede externa**.
- Pacote P2-Argos: árvore `7ff33d2`, 40.919 bytes, SHA-256 `994E7679…70F9BEF1`, reprodutível (`scripts/auditoria/montar_pacote_argos.py --commit 7ff33d2`).

## 3. Qualidade dos testes
| Aspecto | Avaliação | Evidência |
|---|---|---|
| Detecção de violação nas proteções centrais | **boa** | mutação dirigida em `d60adc5`: 6 de 7 detectadas (saída sem sanitizar, verificador sem evidência, cookie qualquer, executor sem capacidade, gravação ignorando tombstone, esquecer sem tombstone) |
| Camadas redundantes | lacuna | M1 (portão sem conferir turno) sobreviveu: a vigência recusa depois; a camada não tem teste próprio (ARG-37) |
| Fronteiras de decisão→efeito | lacuna corrigida | ninguém testava expiração ENTRE decisão e escrita (ARG-16) nem leitura local com turno fechado (ARG-05) |
| Estado entre turnos/instâncias | lacuna corrigida | eventos atrasados de OUTRO turno com instância nova (ARG-12) e troca de turno no diretor (ARG-18) |
| Representatividade dos mocks | média | diagnóstico testado só com dicionários: o status HTTP nunca era exercitado (ARG-10); agora com `httpx.MockTransport` |
| Controles positivos | presentes nas áreas novas | ARG-14 tem 5 frases que NÃO podem ser retidas (incl. "QR code pela câmera", achado da revisão) |
| Intermitência | conhecida | `test_primeira_inicializacao_concorrente` (F01.2, mitigada); nenhuma nova |
| Contagem como métrica | não usada | 2089 testes ≠ garantia: a matriz diz o escopo de cada uma |
Testes de propriedade com `hypothesis` não foram usados (não instalado; não se instalou nada). Intercalamentos
determinísticos foram feitos com eventos/travas injetados (ARG-16, ARG-19).

## 4. Divergências entre as IAs
| Ponto | Codex | Claude | Decisão |
|---|---|---|---|
| A1 tarefa após expirar | bloqueador | importante (latente: exige consumidor parado > vigência) | corrigido; classificado I |
| A2 marca de memória entre turnos | bloqueador | latente (serviço serializa turnos) | registrado ARG-20 |
| D1 pré-alfa com pasta real | bloqueador | bloqueador **de laboratório** (não afeta a fundação) | corrigido |
| B1/B2 restauração | bloqueadores | B1 limitação (só usuários diretos da API); B2 importante | B2 pendente ARG-24 |
| C1 logout | "WS após logout" | mais amplo: o cookie nunca é revogado | decisão do Gegê ARG-28 |
| ARG-05 ordem | — | 1ª versão inverteu a precedência; a suíte pegou | precedência original mantida |
| ARG-14 léxico | "pela câmera" amplo demais | aceito | removido; controle novo |
| ARG-07 | só efeito "busca" | um efeito "http" também é envio (teste F10) | qualquer efeito ≠ DNS |
Rejeitado: nenhuma recomendação do Codex foi rejeitada no mérito; três foram reclassificadas (latência/escopo).
Bob: sem parecer nesta operação.

## 5. Estratégia de homologação atualizada
1. **P1** (árvore `f6d7270`) — inalterado, preservado.
2. **P2** (árvore `cf8d242`) — inalterado, preservado.
3. **P2-Argos** (delta `cf8d242` → árvore da Argos, `checkpoints/auditoria-argos/`): as correções nas fronteiras
   auditadas + as 4 perguntas abertas (ARG-22/24/25/28). Estimativa 0,1–0,25 Bobcoin, teto 0,5 (a CLI só confere o
   teto DEPOIS de cada requisição: a última pode ultrapassá-lo).
4. **P3** — voz, audição, Code, iniciativa, já com ARG-17/18/19/29–33 listados.
Ordem sugerida: P1 → P2 → P2-Argos (cada um só depois do anterior encerrado), decisões ARG-25/28 antes do P2-Argos.

## 6. Riscos residuais e limitações (resumo; detalhes em `ACHADOS.md` §2–4 e TRANSICAO §8)
Sessão web sem revogação (ARG-28) · queda no meio da troca da restauração (ARG-24) · link inventado no mesmo domínio
(ARG-22) · tarefas apagadas voltam numa restauração (ARG-25) · verificador lexical (frase fora do léxico passa) ·
fragmentos de segredo abaixo do limiar (F-ADR-017) · cache KV do Ollama · módulos não integrados com defeitos
conhecidos (corrigir ANTES de integrar).
