# Prova de conceito F01.2 — persistência canônica (27/11/2026)

**Isolada:** fora de `athena/`, sem importar a Athena, sem dependências novas (só `sqlite3`, `hmac`, `json` da biblioteca padrão), dados 100% sintéticos, Bubblewrap sem rede. **Não integra o código produtivo, nem escolhe o armazenamento.**

| Arquivo | O quê |
|---|---|
| `comum.py` | Chave HMAC de 32 bytes (criada uma vez, nunca regenerada), tombstone `HMAC-SHA256(n1:valor normalizado)`, pontos de queda |
| `unificado.py` | **A** — SQLite único: origens (com o texto), fatos, exclusões e eventos na mesma transação |
| `hibrido.py` | **B** — SQLite (fatos, exclusões, pendências) + JSONL v2 (origens com o texto), desenho histórico |
| `cenario.py` | Executa uma operação e morre com `os._exit` no ponto pedido (queda real de processo) |
| `test_poc.py` | 16 cenários iguais para A e B: `python -m pytest experimentos/f012_persistencia -q` |
| `medir.py`, `achados.py` | Desempenho, fronteiras de durabilidade, tamanho do código e origem órfã |

## O que foi testado (A e B passam em tudo)
Gravar com origem → ler → histórico → esquecer; tombstone criado e **preservado** (um segundo esquecimento não apaga o anterior); regravação de valor equivalente recusada, inclusive após reinício. Também: valor esquecido ausente dos arquivos (banco, WAL, JSONL, temporários); rollback em processo em cada ponto; **queda real de processo** em cada ponto, com recuperação ao reabrir (A: 6 pontos; B: 8); leitor concorrente em outra conexão sem ver valor já esquecido; chave HMAC corrompida recusada (não regenerada).

## Medidas (NVMe/btrfs, `synchronous=FULL`, N=300, notebook i7-1355U)
| | A — SQLite unificado | B — SQLite + JSONL v2 |
|---|---|---|
| Fronteiras de durabilidade: gravar / esquecer | **1 / 1** | 2 / 3 (+ recuperação) |
| Gravar (mediana / p95) | **3,7 / 4,3 ms** | 7,0 / 28,7 ms |
| Esquecer (mediana / p95) | **10,5 / 11,6 ms** | 33,2 / 38,1 ms (reescreve o JSONL inteiro, cresce com o histórico) |
| Ler | 0,01 ms | 0,01 ms |
| Linhas de código do armazém | **89** | 153 |
| Estados intermediários a recuperar | nenhum (transação) | pendência de redação, `.tmp`, linha parcial, origem órfã |

Em tmpfs (sem custo real de `fsync`) as diferenças somem (A 0,03/0,06 ms; B 0,04/3,3 ms). O custo da opção B está nas fronteiras extras e na reescrita do arquivo.

## Achados
1. **WAL guarda o valor depois do esquecimento (A e B).** Numa queda real entre o COMMIT do esquecimento e o `wal_checkpoint`, o valor esquecido continuava em claro no arquivo `-wal`. Corrigido nas duas com `wal_checkpoint(TRUNCATE)` na recuperação ao abrir. Isso não é apagamento físico garantido (SSD, snapshots do btrfs e backups ficam fora do alcance), mas tira o valor dos arquivos do banco.
2. **Origem órfã só existe em B.** Numa queda entre o `fsync` do JSONL e o COMMIT do fato, o texto da origem fica no JSONL sem fato correspondente: o histórico mostra a fala de um fato que nunca foi gravado. A recuperação só consegue redigi-la se o valor já tiver tombstone, e para isso testa trechos do texto contra os HMAC (`_contem_esquecido`, até 6 palavras). Isso é aproximado e caro, e é exatamente o tipo de fronteira entre domínios onde nasceram os bloqueadores B1–B4 da 3B. Em A, a mesma queda desfaz tudo.
3. **Concorrência:** com `BEGIN IMMEDIATE` e `busy_timeout`, nenhum leitor viu valor depois do esquecimento nas duas opções. Em B, o leitor do histórico precisa consultar `pendencias` para esconder linhas ainda não reescritas: é mais uma regra de leitura a manter coerente.

## Limites do experimento
Volume pequeno (300 operações); um escritor por vez; sem medir crescimento de longo prazo do JSONL nem vacuum do SQLite; sem retenção, exportação, migração de esquema ou backup; normalização só `n1` (equivalência documental fica para depois). Os resultados valem para este notebook e devem ser repetidos no PC principal.
