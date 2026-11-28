# Auditoria F01 — pacote do IBM Bob e roteiro no PC principal

**Nada aqui foi executado no Bob.** A execução depende de autorização financeira do Gegê e tem de ser feita no PC principal.

## O que auditar
| Item | Valor |
|---|---|
| Árvore auditável (código, testes e documentos) | `9e5a776260c28596a268c4471f86a38f123049be` |
| Commit auditável na branch `fenix/f01-fundacao` | **`912614c8541dfff98c7f49dd8c7653ac22506ccd`** ("F01.2: persistência SQLite unificada"; `athena/`, `tests/`, `config/` e `pyproject.toml` idênticos à árvore acima) |
| Base | `dc4c8cd86b449ced3406ddf51b5006ce22ba960b` (main, inalterada) |
| Estado | F01.1 tecnicamente liberada · F01.2 implementada, aguardando auditoria independente final · persistência restrita a dados sintéticos · F02 não iniciada |

## Ordem de leitura (é a ordem da entrada do Bob)
1. `bob-f01-9e5a776/PROMPT.md` — mandato do auditor (o prompt definitivo)
2. `bob-f01-9e5a776/MANIFESTO.md` — árvore, cobertura e limites
3. `bob-f01-9e5a776/01-contratos.txt` … `10-regressoes-f012.txt`, em ordem numérica

Integridade: `bob-f01-9e5a776/SHA256SUMS` (12 arquivos). Os 45 trechos dos blocos foram conferidos linha a linha contra a árvore `9e5a776…`, contando quebras `\n` (o `splitlines()` do Python conta errado por causa de caracteres Unicode literais na regex de `rede.py`). A entrada concatenada na ordem acima tem **236.677 bytes** e SHA-256 **`2d83be2740cb87f23b9cae5349e7d1aee6394f73c4a2b62eef0fc3858afa8185`**.

## Roteiro no PC principal (Windows 11)
1. `git fetch origin` e depois `git switch fenix/f01-fundacao`. Confira que `git rev-parse HEAD` é o da branch remota e rode `git status`, que deve estar limpo.
2. Confira os hashes: `cd docs/auditoria/bob-f01-9e5a776`, depois `Get-FileHash *` (ou `sha256sum -c SHA256SUMS` no Git Bash).
3. Monte a entrada na ordem exata e confira o hash (PowerShell):
   ```powershell
   $ordem = "PROMPT.md","MANIFESTO.md","01-contratos.txt","02-classificacao.txt","03-consentimento.txt","04-intencao.txt","05-admissao.txt","06-transportes.txt","07-entrega.txt","08-regressoes-f011.txt","09-armazem.txt","10-regressoes-f012.txt"
   $bytes = $ordem | ForEach-Object { [IO.File]::ReadAllBytes((Resolve-Path $_)) }
   [IO.File]::WriteAllBytes("$env:TEMP\entrada-bob.txt", [byte[]]($bytes | ForEach-Object { $_ }))
   (Get-FileHash "$env:TEMP\entrada-bob.txt").Hash   # deve ser 2D83BE27…8185
   ```
   No Git Bash: `cat PROMPT.md MANIFESTO.md 0*.txt 10-*.txt > entrada-bob.txt` e depois `sha256sum entrada-bob.txt`.
4. **Verificação obrigatória da CLI instalada** (não feita no notebook): `bob run --help`. A entrada tem cerca de 237 KB e **não cabe como argumento de linha de comando**: o limite é de uns 32 mil caracteres no Windows e 128 KiB por argumento no Linux. Use a forma que a versão instalada aceitar, **stdin ou opção de arquivo**, e confira que o texto inteiro chega, até o último marcador `[FIM 10-regressoes-f012.txt]`. Não fatie em várias chamadas sem decidir antes quanto custa.
5. Comando-modelo (regras do AGENTS.md: somente leitura e teto de custo), **ajustar a forma de entrada após o passo 4**:
   ```
   bob run --mode ask --disable-tool-groups "edit,command,browser,mcp" --disable-mcp --disable-subagents --max-cost 3 --max-turns 30  < entrada-bob.txt
   ```
   A `BOB_API_KEY` vai só para esse processo e é apagada da sessão em seguida. Registre o custo efetivo e o parecer em `docs/decisoes/`.

## Estimativa de custo e limitações
- Cerca de 237 KB de entrada, aproximadamente 65–75 mil tokens (estimativa de ~3,3 caracteres por token em PT-BR com código), mais uma resposta de até 1.500 palavras. Numa passada só.
- Teto por chamada pelo AGENTS.md: `--max-cost 3` (Bobcoins). Rodadas anteriores custaram 0,26–0,58 Bobcoin, mas com entradas bem menores. **O preço real por token não foi conferido aqui**; confirme antes e lembre que `--max-cost` pode não evitar ultrapassagem na última requisição.
- O material traz trechos selecionados, não o repositório inteiro. Ficam de fora: bibliotecas de terceiros, execução em Windows/SSD real, o modelo ao vivo e a F03.

## Evidências
Ver `EVIDENCIAS.md` e `sondas/` (os scripts recebem a raiz de uma árvore e rodam em qualquer checkpoint).
