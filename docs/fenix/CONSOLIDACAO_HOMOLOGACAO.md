# Consolidação e homologação — mapa dos diferenciais e estratégia econômica (05/12/2026)

**Nada aqui executa o Bob.** O documento serve para o Gegê decidir quando e quanto gastar. Pacotes anteriores preservados: `checkpoints/auditoria-consolidada/` (árvore `f6d7270`; entrada de 307.261 bytes, SHA-256 `4AD391F9…5999`, script pronto) e as entradas das auditorias F01/F02.

## 1. Auditorias até aqui
| Rodada | Árvore | Veredito | Custo | Situação |
|---|---|---|---|---|
| Bob F01 (decisão 009) | fundação (`73613e0`) | CONSOLIDAR | 0,192 Bobcoin | **homologada** |
| Bob F02 pesquisa (decisão 010) | `f02-lab`, antes das correções | CORRIGIR | 0,303 Bobcoin | condições resolvidas; teste real feito; **homologação pendente da conferência dos links** |
| Pacote consolidado | `f6d7270` (memória F03 + pesquisa pós-auditoria + servidor/HUD F04.1) | — | estimativa 0,3–0,6 | **pronto, NÃO executado** |

## 2. Mapa por área (o que existe depois de cada pacote)
Regra do AGENTS.md: Bob **obrigatório** para entrega que toque rede, segredos, servidor ou ferramentas do sistema; o resto aceita revisão independente (Codex) e suíte.

| Área | Onde | Dentro do pacote `f6d7270`? | Diferenciais posteriores | Gatilho AGENTS (Bob obrigatório?) | Revisões já feitas |
|---|---|---|---|---|---|
| Pesquisa (F02) | `rede.py`, `ferramentas.py`, `resultado.py` | sim | só o verificador ganhou as categorias `tarefa` e `codigo` (resultado/léxico) | rede: **sim**, coberto pelo pacote; o delta do verificador é baixo risco | Codex em cada incremento |
| Memória (F03) | `persistencia.py`, `privacidade.py`, `nucleo.py` | sim (esquema v3) | **esquema v4 + migração**; `verificar()`; `recibos`; canal do texto no núcleo | segredos (chave HMAC, tombstones): **sim** | Codex F07 (2 rodadas) |
| Servidor e HUD (F04) | `servidor.py`, `web/hud.*`, `presenca.py` | sim | `presenca` (campos `fala*`); HUD: acervo local (`ac84faa`); o servidor **não mudou** | servidor: **sim**, coberto pelo pacote; o delta não toca o servidor | Codex F04/F05 |
| Voz (F05) | `voz.py`, `cerebro.Evento.canal` | não | tudo | ferramenta do sistema (`winsound`, arquivo temporário): **sim, quando for ligada ao serviço** (hoje não está) | Codex (proposta + revisão) |
| Reações | `reacoes.py`, manifesto | não | tudo | não (lê arquivos do acervo: entra com o servidor, quando ele servir arquivos) | Codex |
| Ariadne (F07) | `ariadne.py`, `persistencia.py` (v4), `nucleo.py` | não | tudo | segredos (armazém): **sim** | Codex (proposta + 2 revisões) |
| Autoconhecimento | `autoconhecimento.py` | não | tudo | não (só leitura de config/registro) | Codex |
| Intuition/Sentinela (F08 v0) | `iniciativa.py` | não | tudo | não hoje (sem fonte real); **sim** quando a 1ª fonte real existir | Codex |
| Athena Code (F09) | `codigo.py` | não | tudo | lê o sistema de arquivos (segredos, ferramentas do sistema): **sim, antes de qualquer integração** | Codex (proposta + revisão) |
| Competências (F09.2) | `competencias.py`, `roteador.py`, léxico | não | tudo | não (só texto no `[contexto]`, sem permissão) | Codex |

## 3. Estratégia econômica (recomendação)
**A (recomendada): 2 rodadas, nesta ordem.**
1. Rodar o **pacote consolidado `f6d7270` como está**: já foi montado e conferido por hash. Estimativa 0,3–0,6 Bobcoin. Ele cobre os três itens que bloqueiam o uso real: memória F03, pesquisa e servidor.
2. Montar **um pacote DELTA `f6d7270 → árvore final`** só com os arquivos que disparam a regra do AGENTS:
   - `persistencia.py` (v4), `ariadne.py`, o diff do `nucleo.py` e do `config.py`;
   - `codigo.py`, se o Gegê quiser homologar o Code;
   - `voz.py`, só quando a voz for ligada ao serviço.

   O recorte atual tem ~93 KB (o consolidado tinha 307 KB, ou seja, cerca de 1/3), com estimativa de 0,15–0,3 Bobcoin. As correções que a rodada 1 pedir entram ANTES da 2, que as confere junto.

As áreas sem gatilho (autoconhecimento, reações, competências, iniciativa sem fonte) ficam com a revisão do Codex já feita mais a suíte. Elas só sobem para homologado com o "ok" do Gegê, nunca automaticamente.

**B (alternativa): 1 pacote consolidado novo na árvore final.** São ~500 KB numa rodada só (estimativa 0,6–1,0 Bobcoin). Tem duas desvantagens: descarta o pacote `f6d7270` já conferido, e mistura o que é homologável agora com o experimental. Não recomendada.

**C (não recomendada): uma rodada por área (5 a 6).** Paga o custo fixo de cada rodada (contexto e instruções) várias vezes.

Critério de encerramento de cada rodada (igual ao do TRANSICAO §12): veredito CONSOLIDAR, ou cada achado bloqueador/importante reproduzido por teste e corrigido (os rejeitados com motivo), mais a suíte isolada verde e o registro em `docs/decisoes/`.

## 3b. Revisão da estratégia (F10, 05/12): o que os pacotes existentes NÃO cobrem
O pacote `f6d7270` cobre a memória F03, a pesquisa e o servidor/HUD **como estavam naquela árvore**. Desde então, 24 arquivos de produção mudaram (3.997 linhas acrescentadas). Os que disparam a regra do AGENTS somam ~165 KB, e não ~93 KB como estimado antes, porque esta rodada acrescentou o servidor, a restauração, a política do Code e o portão da candidata.

| Componente posterior | Fronteira tocada | Pacote |
|---|---|---|
| `persistencia.py` (esquema v4, migração, `recibos`, `verificar`) | segredos (chave HMAC, tombstones) | **P2 delta** |
| `ariadne.py` + `nucleo._tarefa` + `config` | dados pessoais no armazém | **P2 delta** |
| `nucleo`: marcação de `canal` (o que pode ir para a voz) | **fronteira de privacidade de SAÍDA** | **P2 delta** |
| `servidor.mensagem_do_evento` (repassa `canal`) | servidor | **P2 delta** |
| `resultado` + léxico: categorias `tarefa`, `codigo` e as formas indiretas de `tentativa` | honestidade/verificador | **P2 delta** |
| `scripts/memoria/backup_armazem.py`, `restaurar_armazem.py` | segredos (chave, tombstones, reaplicação) | **P2 delta** |
| `candidata.py` (portão de dados sintéticos) | separação dado real × laboratório | **P2 delta** |
| F11: `persistencia._conectar` + scripts de backup/restauração (URI do SQLite escapada) | segredos (onde o banco é aberto e se é somente leitura) | **P2 delta** |
| F11: `admin.py` (lê o banco em `mode=ro`, Ollama em loopback, `nvidia-smi`, backup sob trava) | segredos, rede local, ferramenta do sistema | **P2 delta** |
| F11: `candidata.main` (config inválida falha fechada) | separação dado real × laboratório | **P2 delta** |
| F12: `privacidade` (fragmentos de valores conhecidos na saída, `_apagar` em uma passagem) — F-ADR-017 | **fronteira de privacidade de SAÍDA** | **P2 delta** |
| F12: `prealfa.py` (instantâneo do armazém, Ollama em loopback, perfis) | segredos/armazém, rede local | **P2 delta** |
| `voz.py` (winsound, arquivo temporário) | ferramenta do sistema | **P3, só quando ligar a voz** |
| `codigo.py` + `codigo_politica.py` + `code_servico.py` (F11) | sistema de arquivos e segredos | **P3, só quando integrar o Code** (com o transporte local, F-ADR-016) |
| `audicao.py` (F11, sem microfone) | dispositivo de áudio, quando houver fonte real | **P3, só quando ligar a escuta** (com o motor de STT escolhido, F-ADR-015) |
| `iniciativa.py` | — (sem fonte real) | P3 quando existir a 1ª fonte |
| autoconhecimento, reações, competências, campos `fala*` da presença, HUD (acervo local) | nenhuma do AGENTS | Codex já revisou; sem Bob |

**Estratégia mais econômica que preserva a independência e a cobertura:**
1. **P1** = o pacote `f6d7270` como está (pronto, hash conferido; 0,3–0,6 Bobcoin).
2. Correções da P1 na branch mais recente.
3. **P2** = UM delta montado na árvore final, só com os arquivos da tabela (diffs + arquivos novos inteiros + os testes que provam cada invariante; ~165 KB até a F10, ~180 KB com a F11, **~220 KB montado na F12** (135 KB de produção + 83 KB de testes); estimativa 0,25–0,5 Bobcoin). **Montado em `checkpoints/auditoria-p2/`** (F12; ver o LEIA.md do pacote). Ele confere também as correções da P1.
4. **P3** só quando cada integração for de fato acontecer (voz, Code, iniciativa), sem gasto agora.

**P2-Argos** (06/12): delta `cf8d242` → árvore da Operação Argos (correções nas fronteiras auditadas + 4 perguntas abertas), `checkpoints/auditoria-argos/`, 0,1–0,25 Bobcoin, teto 0,5. Ordem: P1 → P2 → P2-Argos.

O Bob recebe material autocontido; as revisões do Codex não substituem a P2. Teto por chamada: `--max-cost 3`. Tudo depende da autorização financeira do Gegê.

## 4. Migração do SQLite para a versão 4: riscos e procedimentos
**O que a migração faz:** ao abrir um banco v3, cria `tarefas`, `tarefa_campos` e `recibos` e grava a versão 4. Tudo isso acontece na MESMA transação `BEGIN IMMEDIATE` da abertura. Testes:
- `test_migracao_backup.py`: uma queda no meio deixa o banco em v3 intacto, e a reabertura migra; o tombstone continua valendo.
- `test_ariadne.py`: dados preservados e versão desconhecida recusada.

| Risco | Efeito | Mitigação |
|---|---|---|
| **Volta para código antigo** | um banco v4 não abre no código homologado `73613e0` (falha fechada, "versão desconhecida") | backup ANTES da 1ª abertura com o código novo; para voltar, restaurar o backup v3 |
| Backup só do `.db` | perde o que ainda está no `-wal` | `scripts/memoria/backup_armazem.py` usa a API de backup do SQLite (instantâneo consistente) |
| Backup sem `chave.hmac` | o armazém RECUSA abrir; os tombstones não podem ser conferidos | o script copia os dois arquivos e confere; teste prova a recusa sem a chave |
| **Restaurar backup anterior a um esquecimento** | **ressuscita o que foi esquecido** (privacidade) | o manifesto do backup registra a data e a contagem de tombstones; depois de restaurar, repetir os "esquece que…" feitos desde aquela data; evitar backups antigos guardados sem necessidade |
| Backups fora do `secure_delete` | cópias antigas guardam valores já esquecidos | guardar fora do repositório, em pasta privada; apagar backups superados; o limite já está declarado (F-ADR-002: sem apagamento físico garantido em backups) |
| Duas versões do código abertas ao mesmo tempo | o código antigo recusa abrir (sem corrupção) | fechar a Athena antes de trocar de branch/worktree |

**Procedimento (antes de usar dados reais e antes de qualquer migração):**
1. Fechar a Athena (terminal e servidor).
2. `python scripts\memoria\backup_armazem.py <pasta_dados>\memoria <pasta_privada_fora_do_repo>`.
3. Conferir: `python scripts\memoria\backup_armazem.py --conferir <pasta_do_backup>` (integridade `ok`, versão, contagens, hashes).
4. Abrir com o código novo (migra) e rodar `Armazem.verificar()` (sem problemas).

**Restauração:** fechar a Athena, substituir `memoria.db` e `chave.hmac` **juntos**, apagar `memoria.db-wal` e `memoria.db-shm` antigos, conferir com `--conferir`, abrir e reaplicar os esquecimentos posteriores à data do backup.

## 5. O que falta para homologar cada item
| Item | Falta |
|---|---|
| Memória F03 + servidor/HUD F04.1 + pesquisa | rodada 1 (pacote `f6d7270`) e o "ok" do Gegê; a pesquisa exige também a conferência dos links |
| Esquema v4 + Ariadne | rodada 2 (delta) + "ok" |
| Voz | escolha do motor (benchmark) + ligação ao serviço + Bob (delta) |
| Athena Code | política por projeto/arquivo/finalidade (F10) + contrato de serviço (F11) prontos; falta o transporte local autenticado, a extensão fina e o Bob (P3) |
| Escuta (STT) | benchmark dos candidatos da F-ADR-015 com áudio gravado de propósito (sem microfone ao vivo), VAD validado (Silero) antes do barge-in, decisão do Gegê e Bob (P3) |
| Administração (`admin`) | P2 delta + "ok" do Gegê |
| Autoconhecimento, reações, competências, iniciativa sem fonte | "ok" do Gegê sobre a revisão do Codex e a suíte (sem gatilho de Bob) |
