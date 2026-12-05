"""
Monta o PACOTE P2 da auditoria do Bob (delta posterior ao P1) a partir de um commit — reprodutível byte a byte.

    python scripts/auditoria/montar_pacote_p2.py --commit <hash> --destino <checkpoints>/auditoria-p2

P1 = pacote consolidado da árvore `f6d7270` (checkpoints/auditoria-consolidada, preservado). P2 = o que mudou DEPOIS,
nos arquivos que disparam a regra do AGENTS (rede, segredos, servidor, ferramentas do sistema) e os testes que provam
os invariantes. P3 (voz, escuta, Athena Code, iniciativa) fica reservado para quando cada integração acontecer.
Nada é enviado: o script só gera arquivos. A execução é do Gegê (script .ps1 gerado, pede AUTORIZO e a chave).
"""
from __future__ import annotations

import argparse
import hashlib
import subprocess
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
BASE = "f6d7270"

PRODUCAO = [
    "athena/persistencia.py", "athena/ariadne.py", "athena/nucleo.py", "athena/config.py", "athena/servidor.py",
    "athena/resultado.py", "athena/lexico.py", "athena/recursos/lexico_pt_br.json", "athena/privacidade.py",
    "athena/candidata.py", "config/athena_candidata.toml", "athena/admin.py", "athena/prealfa.py",
    "scripts/memoria/backup_armazem.py", "scripts/memoria/restaurar_armazem.py",
]
TESTES = [
    "tests/test_ariadne.py", "tests/test_integracao_f07.py", "tests/test_migracao_backup.py",
    "tests/test_restauracao.py", "tests/test_admin.py", "tests/test_prealfa.py", "tests/test_streaming_fronteira.py",
    "tests/test_resiliencia.py", "tests/test_candidata.py", "tests/test_honestidade_gemma.py",
]

PROMPT = """# Auditoria de segurança P2 — diferenciais posteriores ao pacote P1 (árvore {base} → {commit})

Você é o auditor de segurança do Projeto Olimpo (AGENTS.md: somente leitura, achados como lista). **Não reescreva o
código.** O pacote P1 (árvore `{base}`: memória F03, pesquisa pós-auditoria, servidor/HUD F04.1) é auditado à parte;
NÃO o refaça. Aqui está só o que mudou DEPOIS dele, nos arquivos que tocam segredos, armazém, servidor ou rede local,
mais os testes que provam cada invariante. Voz, escuta, Athena Code e iniciativa NÃO estão aqui (P3, não ligados).

## O que mudou (resumo do autor; confira no diff, não confie no resumo)
1. **Esquema v4 do armazém** (`persistencia.py`): tabelas `tarefas`, `tarefa_campos`, `recibos`; migração v3→v4 aditiva
   na mesma transação da abertura; banco v4 não abre no código homologado (falha fechado). URI do SQLite ESCAPADA
   (bug anterior: `#`/`%xx` no caminho criava o banco em outro lugar e perdia o `mode=ro`).
2. **Ariadne** (`ariadne.py` + `nucleo._tarefa`): tarefas só por pedido explícito, decididas sem o modelo; proveniência
   por campo; recibo por operação; valores só por escrito. Apagar tarefa NÃO cria tombstone (tabela compartilhada com a
   F03; decisão F-ADR-010).
3. **Saída por `canal`** (`nucleo`, `servidor.mensagem_do_evento`): resposta | rodape | memoria | resposta_memoria — o
   que pode ir para uma voz futura. O servidor só repassa o rótulo.
4. **Verificador** (`resultado.py` + léxico): categorias `tarefa`, `codigo` e formas indiretas de `tentativa`
   ("a busca não trouxe" sem busca → retida).
5. **Privacy Core, saída** (`privacidade.py`, F-ADR-017): `sanitizar_saida` mascara também PARTES (≥ 4 e ≥ 1/3 do valor,
   com dígito) de valores RESTRITO/SEGREDO conhecidos da sessão; `reconhecer` e `sanitizar` inalterados; `_apagar` em
   uma passagem.
6. **Backup e restauração** (`scripts/memoria/`): instantâneo consistente (db + chave); restauração reaplica tombstones
   de fontes mais novas com a mesma chave; troca falhando fechado (F-ADR-013).
7. **Portão da candidata** (`candidata.py`, `config/athena_candidata.toml`) e **lançador** (`prealfa.py`): dados
   sintéticos, pasta e perfil separados, sem rede real; verificação antes de iniciar; instantâneo; perfis usar/voltar.
8. **Administração** (`admin.py`): diagnóstico sanitizado; banco SÓ em `mode=ro`; Ollama só em 127.0.0.1 sem proxy;
   backup fora do repositório com a trava presa.

## Perguntas
1. Algum caminho grava, migra ou lê o armazém fora da transação/trava esperada? A URI escapada cobre todos?
2. Algum valor de tarefa, fato ou segredo sai fora do canal permitido (voz futura, histórico, diário, eventos, admin)?
3. A restauração pode ressuscitar algo esquecido além do risco declarado? A troca falha fechado em todos os erros?
4. A regra de fragmentos (F-ADR-017) promete algo que não cumpre, ou mascara a ponto de quebrar o uso? Isolamento ok?
5. O portão da candidata/pré-alfa pode ser contornado para abrir com dado REAL (perfil, pasta, rede)?
6. `admin`/`prealfa` podem contatar host fora do loopback, seguir redirecionamento, ou imprimir dado pessoal/caminho?
7. O verificador pode ser enganado por alegação indireta de tarefa/código/tentativa que os testes não cobrem?
8. Os testes enviados provam o que dizem (asserções fortes, sem rede, sem dado real)?

## Limites declarados (não são achados novos)
Cache KV do Ollama não controlado; backup antigo restaurado sem fonte mais nova ressuscita o esquecido (avisado);
fragmentos < 4 ou < 1/3, sem dígito, por extenso ou codificados não são reconhecidos; o modelo pode inventar percepção
(proposta de categoria `percepcao` no verificador, ainda não implementada).

## Formato
Lista: arquivo:linha · problema · por que importa · sugestão · gravidade (bloqueador/importante/menor). Feche com
veredito: CONSOLIDAR, CORRIGIR (lista mínima) ou REFAZER.
"""

PS1 = r"""# Auditoria P2 do IBM Bob (delta posterior ao P1). Bob Shell 2.1.0. Gerado por scripts/auditoria/montar_pacote_p2.py.
# Árvore {commit}. NÃO executado. NADA é enviado sem você digitar AUTORIZO. Estimativa: 0,25 a 0,5 Bobcoin; teto 1,0.
# Uso:  powershell -ExecutionPolicy Bypass -File .\executar-auditoria-bob-p2.ps1
$ErrorActionPreference = 'Stop'
$base     = $PSScriptRoot
$entrada  = Join-Path $base 'entrada-bob-p2.txt'
$vazio    = Join-Path $base 'workspace-vazio'
$carimbo  = Get-Date -Format 'yyyyMMdd-HHmm'
$saida    = Join-Path $base "parecer-p2-$carimbo.json"
$erros    = Join-Path $base "parecer-p2-$carimbo.stderr.log"
$esperado = '{sha}'
$tamanho  = {tamanho}
$marcador = '{marcador}'
$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
$h = (Get-FileHash $entrada -Algorithm SHA256).Hash
if ($h -ne $esperado) {{ throw "Hash da entrada difere do registrado: $h" }}
if ((Get-Item $entrada).Length -ne $tamanho) {{ throw "Tamanho da entrada difere de $tamanho bytes" }}
$ultima = (Get-Content $entrada -Encoding UTF8 | Where-Object {{ $_ -ne '' }} | Select-Object -Last 1)
if ($ultima -ne $marcador) {{ throw "Último marcador inesperado: $ultima" }}
$v = (& bob --version | Select-Object -First 1).Trim()
if ($v -ne '2.1.0') {{ throw "Bob $v instalado; o comando foi conferido para 2.1.0. Reveja os grupos antes de rodar." }}
if (Test-Path $vazio) {{ Remove-Item $vazio -Recurse -Force }}
New-Item -ItemType Directory -Force $vazio | Out-Null
Remove-Item Env:BOB_API_KEY -ErrorAction SilentlyContinue
Write-Host "Entrada conferida: $tamanho bytes, SHA-256 $($h.Substring(0,8))...$($h.Substring(56)). Bob $v." -ForegroundColor Green
Write-Host 'Modo ask; edição, execução, navegador, MCP, skills e subagentes desligados; máx. 5 turnos; teto 1,0 Bobcoin.'
Write-Host 'Isto CONSOME Bobcoins (estimativa 0,25 a 0,5; teto 1,0).' -ForegroundColor Yellow
if ((Read-Host 'Digite AUTORIZO para enviar') -cne 'AUTORIZO') {{ Write-Host 'Cancelado. Nada foi enviado.'; return }}
$segura = Read-Host 'Cole a BOB_API_KEY (não aparece na tela)' -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($segura)
try {{ $chave = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }} finally {{ [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }}
$chave = ($chave -replace '[\s\x00-\x1F\x7F]', '')
if ($chave.Length -lt 20) {{ Write-Host 'Chave ausente ou curta: cancelado. Nada foi enviado.' -ForegroundColor Yellow; return }}
$flags = '--mode ask --disable-tool-groups edit,execute,command,browser,mcp,skill,subagent ' +
         '--disable-mcp --disable-subagents --max-cost 1.0 --max-turns 5 --format json --accept-license'
Push-Location $vazio
try {{
    $env:BOB_API_KEY = $chave
    cmd /c "bob run $flags --workspace `"$vazio`" < `"$entrada`" > `"$saida`" 2> `"$erros`""
    $codigo = $LASTEXITCODE
}} finally {{
    Remove-Item Env:BOB_API_KEY -ErrorAction SilentlyContinue
    $chave = $null
    Pop-Location
}}
Write-Host "Saída do Bob: $codigo`nParecer: $saida`nErros:   $erros"
$json = Get-Content $saida -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
$custo = [regex]::Matches("$json", '"(session_costs|totalCost|cost)"\s*:\s*([0-9.]+)') | Select-Object -Last 1
if ($custo) {{ Write-Host "Custo informado: $($custo.Groups[2].Value) Bobcoin" -ForegroundColor Cyan }} else {{ Write-Host 'Custo não encontrado; confira no painel do Bob.' -ForegroundColor Yellow }}
Write-Host 'Registre custo e parecer em docs/decisoes/012-auditoria-bob-p2.md. Não repita automaticamente.'
"""


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(RAIZ), *args], check=True, capture_output=True).stdout


def montar(commit: str, destino: Path) -> dict:
    commit = git("rev-parse", "--short=7", commit).decode().strip()
    destino.mkdir(parents=True, exist_ok=True)
    partes = {f"01-producao-{BASE}-para-{commit}.patch": git("diff", "--no-color", BASE, commit, "--", *PRODUCAO),
              f"02-testes-{BASE}-para-{commit}.patch": git("diff", "--no-color", BASE, commit, "--", *TESTES)}
    prompt = PROMPT.format(base=BASE, commit=commit).encode("utf-8")
    (destino / "PROMPT.md").write_bytes(prompt)
    entrada = prompt.replace(b"\r\n", b"\n")
    for nome, conteudo in partes.items():
        (destino / nome).write_bytes(conteudo)
        entrada += f"\n[INICIO {nome}]\n".encode() + conteudo.replace(b"\r\n", b"\n") + f"\n[FIM {nome}]\n".encode()
    (destino / "entrada-bob-p2.txt").write_bytes(entrada)
    sha = hashlib.sha256(entrada).hexdigest().upper()
    marcador = f"[FIM {list(partes)[-1]}]"
    ps1 = PS1.format(commit=commit, sha=sha, tamanho=len(entrada), marcador=marcador)
    (destino / "executar-auditoria-bob-p2.ps1").write_bytes(b"\xef\xbb\xbf" + ps1.replace("\n", "\r\n").encode("utf-8"))
    leia = f"""# Pacote P2 da auditoria do Bob — PREPARADO, NÃO EXECUTADO

Árvore: `{commit}` (branch `fenix/f12-prealfa`). Base: `{BASE}` (árvore do P1, `../auditoria-consolidada/`, preservado).
Gerado por `scripts/auditoria/montar_pacote_p2.py --commit {commit}` (reprodutível: rodar de novo dá os mesmos bytes).

| Arquivo | Conteúdo |
|---|---|
| `PROMPT.md` | escopo, resumo (8 itens), 8 perguntas, limites declarados, formato |
| `{list(partes)[0]}` | produção: {len(PRODUCAO)} arquivos ({len(partes[list(partes)[0]]):,} bytes) |
| `{list(partes)[1]}` | testes dos invariantes: {len(TESTES)} arquivos ({len(partes[list(partes)[1]]):,} bytes) |
| `entrada-bob-p2.txt` | PROMPT + 2 patches com marcadores, LF — **{len(entrada):,} bytes, SHA-256 `{sha[:8]}…{sha[-8:]}`** |
| `executar-auditoria-bob-p2.ps1` | confere hash/tamanho/marcador e Bob 2.1.0; workspace vazio; modo `ask`; tudo desligado; teto 1,0 Bobcoin; pede `AUTORIZO` + chave oculta |

Cobertura: {", ".join(PRODUCAO)}.
Fora (P3, não ligados): voz, reações, audição, Athena Code (+ política e serviço), iniciativa. Fora (sem gatilho do
AGENTS; revisados pelo Codex): autoconhecimento, competências, campos `fala*` da presença, HUD (acervo).

**Execução (só pelo Gegê; ordem: P1 primeiro):**
```
cd %USERPROFILE%\\Projeto_Olimpo\\checkpoints\\auditoria-p2
powershell -ExecutionPolicy Bypass -File .\\executar-auditoria-bob-p2.ps1
```
Depois: `docs/decisoes/012-auditoria-bob-p2.md` (custo, parecer, triagem de cada achado com teste).
"""
    (destino / "LEIA.md").write_text(leia, encoding="utf-8")
    return {"commit": commit, "bytes": len(entrada), "sha256": sha}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", required=True)
    ap.add_argument("--destino", type=Path, required=True)
    a = ap.parse_args()
    print(montar(a.commit, a.destino))
