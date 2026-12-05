# F-ADR-013 — Backups, restauração e esquecimento

**Estado:** proposta do Claude (05/12/2026). Ferramentas e testes só com dados sintéticos. Nenhum segundo banco canônico.

## Problema (demonstrado)
Um backup feito antes de um "esquece que…" contém o valor esquecido. Restaurá-lo o RESSUSCITA: o tombstone está só no banco, e o backup é anterior a ele. Teste: `test_o_risco_e_real_restaurar_sem_fonte_ressuscita_o_esquecido`.

## Alternativas
| Alternativa | Garante o quê | Custo e risco |
|---|---|---|
| 1. Restaurar e pedir ao usuário que repita os esquecimentos | nada (depende da memória dele) | já era o procedimento documentado; frágil |
| 2. **Reaplicar tombstones de fontes MAIS NOVAS** (banco atual, mesmo danificado mas legível, ou backups mais novos), só com a MESMA chave HMAC | o que foi esquecido e está registrado numa fonte sobrevivente não volta | ferramenta fora do núcleo; não ajuda se nenhuma fonte nova sobreviver |
| 3. Diário de esquecimentos fora do banco (só digests HMAC, ao lado da chave) | sobrevive à perda do banco | muda `persistencia.esquecer` (F03 auditada); sincronização entre o diário e o banco; precisa do Bob |
| 4. Fragmentação criptográfica (*crypto-shredding*: chave por valor, destruída no esquecimento) | o backup antigo fica ilegível para aquele valor | exige criptografia nova (dependência), gestão de chaves fora do backup; grande mudança de arquitetura |
| 5. **Política de retenção**: auditar e apagar os backups que contêm valores já esquecidos | reduz a superfície | só alcança os backups que a Athena conhece |

## Escolha (agora)
2 + 5, sem mexer no núcleo:
- `scripts/memoria/restaurar_armazem.py`:
  - confere o manifesto (hashes), a integridade e a versão conhecida;
  - reaplica os tombstones de fontes com a mesma impressão de chave;
  - monta numa pasta de preparo e só troca no fim (interrupção = destino intocado);
  - guarda o banco anterior ao lado;
  - o relatório diz explicitamente quando NADA foi reaplicado.
- `--auditar-backups`: lista quais backups contêm valores já esquecidos (só contagens).

A alternativa 3 fica como proposta para depois da auditoria, porque toca a F03. A 4 fica registrada como rumo de longo prazo.

## O que NÃO é garantido (dito ao usuário)
- Sem fonte mais nova sobrevivente, o esquecido posterior ao backup volta (o relatório avisa).
- Com outra chave HMAC (banco recriado), os digests não se comparam: recusado sem fingir.
- Cópias fora do controle da Athena (outras pastas, nuvem) e resíduos físicos do disco não são alcançados (F-ADR-002).

## Revisão diferencial do Codex (F10, 05/12) — todos os achados aceitos e corrigidos com teste
Parecer: `checkpoints/revisoes-codex/f10/parecer-revisao.md`.

**Restauração**
- O banco atual do destino entra AUTOMATICAMENTE como fonte, e a trava de instância impede a Athena de escrever durante a restauração.
- Banco e chave do backup têm que ser da MESMA geração (impressão), e impressão ausente é recusada.
- Metadados e tombstones de cada fonte são lidos no mesmo instantâneo.
- A geração anterior inteira (incluindo `-wal`/`-shm`, mesmo sem o banco) vai para o lado.
- **Banco publicado antes da chave:** uma queda entre os dois falha FECHADA (o armazém recusa abrir), e o preparo é mantido para refazer. Este ponto foi achado pelo Claude na correção.
- Paridade com `Armazem.esquecer`, inclusive esquecendo pelo apelido.

**Portão da candidata** (lista de permissão)
- Só o perfil de exemplo exato.
- Pasta `data/candidata*` nova ou marcada como sintética.
- Rede real recusada sempre.
- O painel incorpora o portão fechado.

**Servidor:** `canal` com lista fechada de rótulos.

**Política do Code** (F-ADR-012)
- A concessão fica vinculada ao leitor.
- O relógio da entrega e a raiz são conferidos de novo na barreira.
- Listar e sugerir passam pela barreira e pelos tetos.
- Os arquivos são contados por raiz e caminho.

**Léxico (risco residual aceito):** "na busca que recebi de você" (busca atribuída a outra pessoa) também é retida. É conservador; a frase some, sem afirmar nada falso.

## Testes
`tests/test_restauracao.py` cobre:
- risco demonstrado e reaplicação (o tombstone volta a valer);
- chave diferente recusada;
- backup adulterado ou de versão desconhecida recusado;
- interrupção em 3 pontos;
- restauração por cima guardando o anterior;
- backup v3 restaurado migrando para v4 sem perder o esquecimento;
- auditoria de backups.

Já em `tests/test_migracao_backup.py`: migração atômica, WAL, chave obrigatória, manifesto sem valores.
