# F-ADR-002 — Persistência canônica (proposta curta para decisão em F01.2)

**Data:** 2026-11-27 · **Status:** **VIGENTE** — decisão aprovada pelo Gegê (27/11: SQLite unificado); implementação até a r4 ratificada em 28/11/2026 (decisão 009) · **Marco:** Fênix F01.2 · **Decide:** Gegê

> Só a comparação para orientar o spike da F01.2 (ROADMAP F01.2; ARQUITETURA_FENIX §5). Não escolhe esquema nem introduz banco.

## Problema
A F01.2 precisa de um lugar durável para fatos, eventos sanitizados, exclusões (tombstones) e pendências de redação. A história da 3A–3B mostra que a maioria dos bloqueadores apareceu **entre dois domínios de durabilidade**: SQLite de fatos e JSONL do diário, com reservas, quarentena, rollback e reescrita.

## Opções
| Critério | A. SQLite unificado (fatos, eventos, exclusões, pendências) | B. SQLite + JSONL v2 (desenho histórico) |
|---|---|---|
| Atomicidade | Uma transação cobre o fato, a origem, o tombstone e a pendência (`BEGIN IMMEDIATE`). | Duas mídias; precisa de protocolo de reserva/obrigação entre elas (B1–B4 históricos). |
| Recuperação após falha | WAL + rollback; pendência sobrevive no mesmo arquivo. | A obrigação JSONL precisa ser registrada antes da exclusão SQLite; a retomada depende de IDs e manifesto. |
| Privacidade | Um ponto de sanitização na gravação; `secure_delete`; não há segunda cópia em texto. | O JSONL guarda texto; a reescrita pode falhar e deixar valor antigo (risco relatado na 3B). |
| Exclusão/esquecimento | Na mesma transação, o fato (e aliases equivalentes) é removido e o tombstone HMAC pertinente é criado ou **preservado**; o tombstone nunca é apagado junto com o fato, pois é ele que impede a ressurreição. | Exclusão em dois lugares; ressurreição lógica a impedir nos dois. |
| Legibilidade e exportação | Exige ferramenta (`export` JSONL sob demanda, nunca fonte de verdade). | JSONL legível direto. |
| Complexidade | Menos código de coordenação; esquema e migração versionados. | Mais código (reservas, manifesto, retomada), já parcialmente conhecido (895fe5d, 3B.2). |
| Reuso | Reaproveita o esquema 895fe5d (fatos/exclusões/meta, N3), acrescentando eventos e pendências. | Reaproveita mais do desenho histórico, inclusive a parte que gerou bloqueadores. |
| Limites comuns | Nenhuma das duas controla atomicamente streaming, caches, filesystem e efeitos externos; revalidar na entrega continua obrigatório. Sem promessa de apagamento físico em SSD, backup ou snapshot. | idem |

## Recomendação para o spike (não é decisão)
Implementar a mesma fatia gravar → ler → esquecer nas duas opções, com dados sintéticos, cobrindo crash antes/durante/depois do commit, leitor concorrente, reconhecimento tardio, origem/alias e reconstrução. Medir tamanho do código e latência. A hipótese favorita é **A**, porque elimina a fronteira entre domínios onde nasceram os bloqueadores, mas a escolha fica para depois do spike e da revisão.

## Pré-requisitos já atendidos pela F01.1
Contexto de turno com vigência; resultado tipado com evidência; sanitização (`sanitizar`, `sanitizar_saida`); diário v1 desligado; histórico HTTP isolado.

## Esclarecimento r3 (27/11/2026)
"Esquecer" remove o fato e as cópias e aliases equivalentes, mas **preserva o tombstone** (HMAC do valor normalizado, sem texto claro). Tombstones de exclusões anteriores não são reescritos nem removidos por uma nova exclusão. Isso vale para as duas opções; na B, a obrigação de redação do JSONL também precisa sobreviver até concluir.

## Resultado experimental (27/11/2026) — `experimentos/f012_persistencia/RESULTADOS.md`
Prova de conceito isolada, com dados sintéticos e queda real de processo em cada ponto. Para que as duas opções passassem nos mesmos 16 cenários, foi necessário em ambas fazer checkpoint do WAL na recuperação. **Diferenças medidas:** A tem 1 fronteira de durabilidade por operação e nenhum estado intermediário a recuperar. B tem 2 na gravação e 3 no esquecimento, mais pendência, temporário, linha parcial e origem órfã. B foi cerca de 2× mais lenta para gravar, cerca de 3× para esquecer (reescreve o JSONL inteiro, custo que cresce com o histórico) e tem cerca de 1,7× mais código. A origem órfã de B (texto da fala sem fato) só é redigida por comparação aproximada de trechos com os HMAC.

**Recomendação (para decisão do Gegê, não ratificada):** adotar **A — SQLite unificado** como fonte canônica de fatos, origens, eventos sanitizados, exclusões e pendências, com JSONL apenas como **exportação** sob demanda, nunca como segundo registro de verdade. Motivos: elimina a fronteira entre domínios onde nasceram os bloqueadores históricos, a recuperação se reduz a transação + checkpoint, e é mais simples e mais rápida no hardware medido. Condições para a integração em F01.2: (1) repetir a medição no PC principal; (2) esquema versionado e migração explícita; (3) checkpoint do WAL na abertura e após o esquecimento; (4) nunca prometer apagamento físico (SSD, snapshots, backup); (5) a origem guardada é texto já sanitizado pelo Privacy Core, e a admissão de captura continua sendo da F03.

## Decisão (27/11/2026, aprovada pelo Gegê)
**SQLite unificado** é a fonte canônica de fatos, origens (proveniência sanitizada), exclusões (tombstones HMAC), eventos sem valores e pendências. JSONL poderá existir no futuro só como **exportação**, nunca como segundo armazenamento canônico. Justificativas: atomicidade de fato e origem numa transação (no experimento, a opção B deixou origem órfã); 1 fronteira de durabilidade por operação contra 2–3; nenhum estado intermediário a coordenar entre mídias; menos código e menor latência medida. A revisão independente concordou com a escolha e apontou condições (leitor antigo/WAL, identidade da chave, apelidos e equivalentes), que viraram os invariantes I3–I6 abaixo.

## Mapa invariante → fronteira → testes (`athena/persistencia.py`)
| Invariante | Fronteira responsável | Testes (`tests/test_persistencia.py`) |
|---|---|---|
| I1 Atomicidade | `Armazem.gravar` e `Armazem.esquecer`: uma transação `BEGIN IMMEDIATE` cada | queda real de processo (`os._exit`) em cada ponto; rollback em processo; `verificar()` limpo depois |
| I2 Fonte única | um único arquivo SQLite (`memoria.db`) + a chave; nenhum outro arquivo de dados | listagem dos arquivos da pasta; esquema com todas as tabelas no mesmo banco |
| I3 Esquecimento | `esquecer`: tombstone + remoção de **todos** os fatos de mesmo HMAC (duplicatas sob outras chaves) + apelidos + redação das origens, numa transação; correspondência incerta não apaga | duplicata e apelido inacessíveis; fato independente preservado; texto parecido (não equivalente) preservado; regravação recusada |
| I4 Chave HMAC | `_inicializar`: sob a trava `BEGIN IMMEDIATE`, **duas etapas recuperáveis** — (1) arquivo da chave (temporário binário + fsync + troca durável — POSIX: rename + fsync do diretório; Windows: `MoveFileExW` com write-through — fora do SQLite); (2) impressão ancorada em `meta` no COMMIT. Depois da âncora, chave ausente, truncada ou divergente fecha o armazém | N processos na primeira inicialização; chave ausente, truncada e divergente; queda entre criar o arquivo e o COMMIT; nunca regenerar com tombstones existentes |
| I5 Leitura | `entregar` chama o consumidor sob `BEGIN IMMEDIATE` e retorna só o desfecho | entrega entre processos, esquecimento antes da entrega e esquecimento entre o commit e o retorno público |
| I6 WAL | `esquecer` cria a obrigação na transação da exclusão. O checkpoint completo quita os IDs selecionados antes de começar. `AUTOINCREMENT` impede reutilizar um ID confirmado | dois limpadores, fila esvaziada, novo esquecimento e recuperação com leitor ativo |
| I7 Privacidade | `gravar` chama o Privacy Core (`privacidade.reconhecer`/`sanitizar`): valor ou chave com dado restrito, segredo ou pessoal é recusado; a origem é sanitizada; falha de classificação recusa | CPF, senha, telefone, e-mail recusados; origem com CPF gravada mascarada; classificador quebrado recusa; nada disso em claro no disco |
| I8 Falha explícita | toda operação devolve `Resultado` tipado (`resultado.py`); CONFIRMADO só depois do COMMIT | erro de SQLite e disco cheio simulado → `falhou`, nunca `confirmado`; armazém fechado → `indisponivel` |

Fora do escopo: captura pela conversa (F03), recuperação pelo modelo, interface, histórico produtivo, migração de dados reais, embeddings. O armazém **não está ligado** ao núcleo.

## Implementação F01.2 (27/11/2026) — `athena/persistencia.py`, 45 testes em `tests/test_persistencia.py`
Tudo verde, inclusive queda real de processo (`os._exit`) em 3 pontos da gravação, 5 do esquecimento e da limpeza, e 2 da inicialização da chave, mais 6 processos inicializando juntos. Escolhas concretas:
- **Esquema v1** em `meta` (versão, normalização `n1`, impressão da chave); versão desconhecida não abre.
- **I4:** a impressão é `HMAC(chave, "athena-impressao-chave-v1")`, que não revela a chave. *(Corrigido na r2: não é uma transação única. O arquivo é a etapa 1, fora do SQLite; a âncora é a etapa 2, no COMMIT; a trava `BEGIN IMMEDIATE` serializa os processos durante as duas.)* Banco vazio e sem âncora adota ou refaz uma chave interrompida; banco ancorado com chave ausente, truncada ou divergente não abre e não regenera nada. Banco com dados e sem âncora também não abre.
- **I3:** o esquecimento remove todos os fatos de mesmo HMAC (duplicatas sob outras chaves) e os apelidos em cascata, redige as origens deles e, nas origens de fatos independentes, só a ocorrência exata do valor. Fato apenas parecido ("xadrez sintetico rapido") não é apagado.
- **I5:** toda entrega é revalidada numa conexão separada (fato ainda existe e não tem tombstone), inclusive dentro de `leitura()` com snapshot antigo.
- **I6:** `wal_checkpoint(TRUNCATE)` com espera curta (200 ms) e resultado conferido. Achado na implementação: com a espera padrão, um leitor aberto travava o esquecimento por 10 s. `busy` → pendência durável `limpeza_wal`; `recuperar()` ao abrir e `retomar_limpeza()` concluem depois.
- **I7:** valor, chave ou apelido com qualquer achado do Privacy Core (restrito, segredo, pessoal) é recusado; a origem passa por `privacidade.sanitizar`; falha de classificação recusa; `turno` só aceita identificador hexadecimal.
- **I8:** `Resultado` tipado: `confirmado` só depois do COMMIT; `falhou` em erro de SQLite; `indisponivel` com o armazém fechado; ausência verificada (`encontrado: False`) é diferente de falha.
- **Não ligado** ao núcleo: sem captura (F03), sem recuperação pelo modelo, sem exportação JSONL ainda.

## Revisão r2 da F01.2 (27/11/2026) — quatro bloqueadores do parecer independente
| Bloqueador | Correção | Garantia e limite |
|---|---|---|
| **I3** a redação por expressão regular alterava a origem de um fato independente ("rosa" → "a flor observada foi [esquecido] branca") | **Proveniência estruturada**: a origem guarda só `turno`, `tipo` (`pedido_explicito`), `canal` e `texto_hmac` (HMAC do texto JÁ sanitizado), sem texto livre. O esquecimento remove os fatos de mesmo HMAC de valor e só as origens que **apenas eles** referenciam. Nada é decidido por coincidência de texto. | Fato independente e origem dele ficam idênticos (mesma linha, mesmo HMAC). Limite: equivalência = mesma normalização `n1` do valor; variantes não normalizadas continuam fatos distintos. |
| **I5** a leitura entregava o valor depois de um esquecimento confirmado (janela entre revalidação e retorno) | **Uma fronteira de ordenação**: leitura e entrega dentro de `BEGIN IMMEDIATE` (trava de escrita do SQLite, que é trava de arquivo e vale **entre processos**). `entregar(chave, consumidor)` chama o consumidor dentro da seção crítica; `ler` entrega no fim dela. A API de snapshot (`leitura()`) saiu. | Ordem total entre "entregue" e "esquecimento confirmado" para quem usa esta API, em qualquer número de processos. Limites: o consumidor segura a trava (deve ser rápido); entrega longa faz o esquecimento esperar até `ESPERA_TRAVA_MS` (10 s) e então **falhar** (nunca confirmar falso); programa externo lendo o arquivo não é controlado; nada já entregue é revogado. |
| **I6/I8** um limpador quitava a obrigação criada por outro escritor e a recuperação dizia "concluida" com resíduo no WAL | Obrigações em `limpezas` com **id próprio**. O checkpoint só quita os ids que já existiam quando ele começou, e só se foi completo (`busy = 0` e `log = copiados`). Obrigação criada durante a limpeza continua pendente. O estado devolvido é lido do banco: a obrigação da própria operação, ou todas na recuperação. | Ocupado, erro ou queda nunca quitam. Limites: leitor externo pode adiar a limpeza indefinidamente (a obrigação continua durável e o estado continua verdadeiro); sem apagamento físico em SSD, snapshots ou backups. |
| **I7** o segredo reconhecido na origem era gravado em claro no valor, e uma falha do classificador só na origem não impedia o commit | A operação inteira num só contexto: o registro aprende de **todos** os campos (chave, valor, apelidos, origem) e então classifica cada um com o Privacy Core existente. Qualquer achado em chave, valor ou apelido, ou segredo/documento na origem, recusa a operação. Dado pessoal na origem é sanitizado antes do HMAC. Qualquer falha de classificação ou aprendizado recusa **antes** de abrir a transação. | Sem segundo classificador. Limite: a cobertura é a do Privacy Core (variantes testadas, não detecção infalível). |

**Esquema v2** (proveniência estruturada, `limpezas`). Não há dados v1 reais; um banco v1 é recusado ("versão de esquema desconhecida").

### Proposta para aprovação do Gegê (não altera a decisão SQLite unificado)
**Proveniência sem texto livre.** A r1 guardava a frase de origem sanitizada; a r2 guarda só identificadores e metadados, mais um HMAC do texto sanitizado que permite conferir depois ("este fato veio daquela fala") sem guardar a fala. Ganho: nada a redigir, nenhuma coincidência textual a decidir, menos dado pessoal em repouso. Custo: a origem não é legível; explicar "de onde veio" exige o turno ou o diário de eventos (F03). Implementado assim na r2; voltar ao texto sanitizado é uma mudança pequena, mas reabre o problema do I3.

## F01.2 r3 — contrato vigente de entrega e limpeza

**I5.** A única API de entrega de valores é `entregar(chave, consumidor)`. O consumidor recebe o valor durante a transação e faz uma entrega local, síncrona e breve. Geração do modelo, rede e outras operações externas devem ocorrer depois. O resultado informa presença ou ausência quando a chamada é confirmada. Esquecer impede entregas posteriores. Uma cópia já recebida continua com o consumidor, inclusive se ele lançar uma exceção e a chamada devolver `falhou`.

**I6/I8.** O esquema v3 usa `INTEGER PRIMARY KEY AUTOINCREMENT` em `limpezas`. Cada obrigação confirmada recebe um ID que o SQLite preserva como já utilizado mesmo após esvaziar a fila. Assim, a quitação atrasada só pode atingir a obrigação coberta pelo checkpoint. Um leitor pode adiar a limpeza do WAL. O reinício preserva essa pendência até um checkpoint completo.

**Compatibilidade.** Os bancos v1 e v2 eram exclusivamente sintéticos. A abertura recusa essas versões. Para testes na v3, usar um novo diretório e recriar os dados a partir das entradas sintéticas. A abertura não converte o banco anterior.

## F01.2 r4 — portabilidade Windows da chave HMAC (28/11/2026)

**Problema.** No Windows 11/NTFS, a criação da chave tinha dois defeitos. (1) `os.open(pasta, O_RDONLY)` + `fsync` dá `PermissionError`, porque o Windows não tem fsync de diretório. Isso causava 75 falhas, em `test_persistencia.py` e `test_persistencia_r2.py`. (2) O defeito encoberto pelo primeiro: sem `O_BINARY`, o `os.open` abre em modo texto e o `os.write` traduz `\n` em `\r\n`. Uma chave aleatória de 32 bytes contém `0x0A` com probabilidade de 11,8%. Nesse caso, o arquivo ficaria com mais de 32 bytes, e a reabertura de um banco ancorado fecharia o armazém com "chave HMAC truncada". A sonda reproduziu: chave gravada com 35 bytes e reabertura recusada.

**Opções.** (a) Pular o fsync de diretório no Windows: ignora a durabilidade em silêncio e foi rejeitada. (b) `FlushFileBuffers` num handle de diretório: a documentação exige `GENERIC_WRITE` e não fala de diretórios; para o volume inteiro, exige administrador. (c) `MoveFileExW(MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH)`: documentado como "não retorna até o arquivo ser movido no disco".

**Escolha: (c) + `O_BINARY`.** `_substituir_duravel` publica o temporário já sincronizado. No POSIX, o código ficou idêntico ao anterior (`os.replace` + `_fsync_dir`). No Windows, usa `MoveFileExW` via ctypes; o retorno zero levanta `WinError`, antes do COMMIT, e nada é ancorado. `O_BINARY` vem de `getattr(os, "O_BINARY", 0)` e não altera o POSIX. A escrita parcial do `os.write` agora levanta exceção nas duas plataformas.

**Fronteira residual (Windows).** A Microsoft não documenta atomicidade da troca nem equivalência exata ao fsync do diretório sob perda de energia. Fica aceito como risco residual, coerente com a regra de dados só sintéticos. A I4 continua protegida pela recuperação em duas etapas: queda antes da âncora significa adotar ou refazer a chave; depois da âncora, chave divergente fecha o armazém.

**Testes** (`tests/test_persistencia_windows.py`, 5 testes, um só para Windows): chave com `\n`/`\r` idêntica no disco e reaberta; escrita parcial que levanta exceção sem publicar nem ancorar; troca bloqueada por handle aberto, que levanta winerror 5/32, não ancora e recupera depois; substituição de destino existente; Windows sem fsync de diretório. Contra o código anterior, 3 falham.

**Revisão independente.** Codex (somente leitura, material embutido, cota do plano ChatGPT): "aprovar com ressalvas", sem bloqueadores. As duas ressalvas foram atendidas: docstring alinhada ao contrato documentado e teste de falha que exercita o `MoveFileExW` de fato.

## Ratificação (28/11/2026)
Ratificada pelo Gegê em 28/11/2026, após o parecer externo do IBM Bob (decisão 009, `docs/auditoria/PARECER_BOB_F01_R4_2026-11-28.md`) sobre o código de `d000a54`.

Bob, invariantes I1–I8: **verificado no escopo**, sem bloqueador; F01.2: **CONSOLIDAR**. A fronteira residual do Windows em I4 foi aceita.

**Riscos residuais preservados (aceitos, não bloqueiam):**
- I4 (Windows): a Microsoft não documenta atomicidade do `MoveFileExW` nem equivalência exata ao fsync de diretório sob perda de energia.
- I3: variantes não normalizadas continuam sendo fatos distintos.
- I5: programa externo lendo o arquivo não é controlado; nada já entregue é revogado.
- I6/I8: um leitor externo pode adiar a limpeza do WAL indefinidamente.
- Sem apagamento físico garantido em SSD, snapshots ou backups.
- **Uso restrito a dados sintéticos**, isolado do núcleo, até decisão separada sobre a F03.

O arquivo continua em `propostas/` por rastreabilidade: o pacote auditado e outros documentos citam este caminho. A numeração definitiva como ADR fica para decisão do Gegê.

## F01.2 r5 — corrida na troca para WAL (29/11/2026, PROPOSTA, não auditada)

**Problema.** `test_primeira_inicializacao_concorrente_tem_uma_chave_so` falhava de forma intermitente (7/150 rodadas de 6 processos no Windows 11; igual na fundação e no laboratório). Causa reproduzida: `_conectar` executa `PRAGMA journal_mode=WAL` ANTES do `BEGIN IMMEDIATE` que serializa a inicialização. Na primeira criação do banco, processos que trocam o modo ao mesmo tempo disputam a escalada de trava; para evitar deadlock, o SQLite devolve `SQLITE_BUSY` ("database is locked") na hora, sem chamar o busy handler, e o `busy_timeout` não ajuda. Não é timeout curto.

**Correção (`_ativar_wal`).** (1) Banco já em WAL (o modo é persistente no arquivo) não tenta trocar: não há disputa depois da primeira criação. (2) Na troca, só esse BUSY é repetido, em pausas de 20 ms, dentro do MESMO orçamento de espera da seção crítica (`ESPERA_TRAVA_MS`, 10 s) — nenhum tempo novo; outro erro sobe na hora; orçamento esgotado sobe. (3) Se o modo resultante não for WAL, o armazém não abre (`ErroArmazem`): I5/I6 dependem dele, e antes isso passava em silêncio.

**Testes** (`tests/test_persistencia_r5.py`): BUSY injetado repetido e aberto; banco em WAL sem disputa; outro erro sobe; orçamento esgotado não abre nem cria chave; modo diferente de WAL fecha; 8 threads e 5 × 6 processos inicializando juntos com uma chave só. Contra o código anterior, 4 falham (inclusive o de threads). Estresse: 150 rodadas de 6 processos, 0 falhas (antes 7).

**Medição (código anterior, 200 rodadas de 6 processos):** 10 falhas, todas `SQLITE_BUSY` (código 5), em 1–9 ms — muito antes do `busy_timeout` de 10 s. Logo, o busy handler não espera nesse caso; a explicação mais provável é a regra do SQLite de não esperar na escalada de trava para evitar deadlock.

**Revisão independente (Codex, somente leitura, material embutido):** "aprovar com ressalvas", sem bloqueador. Ressalvas atendidas: (1) classificação pelo código primário (`sqlite_errorcode & 0xFF == SQLITE_BUSY`), não pelo texto — `SQLITE_LOCKED`, E/S e erro sem código sobem na primeira tentativa; (2) nenhuma tentativa espera além do saldo do orçamento (o `busy_timeout` de cada tentativa é o saldo e é restaurado ao sair; WAL e a seção crítica têm orçamentos separados); (3) a conexão é fechada se a configuração falhar; (4) diagnóstico apoiado em medição. Testes acrescentados: `SQLITE_LOCKED`/E/S/sem código, `busy_timeout` restaurado, conexão fechada, orçamento curto respeitado (< 1 s), `verificar` em `mode=ro` sem troca de modo e sem escrita, e `synchronous=FULL`/`secure_delete` efetivos após abertura concorrente.

**Fronteira:** muda só a abertura do armazém; I1–I8 e o formato do banco ficam iguais. Pendente: auditoria antes de valer como F01.2 consolidada.
