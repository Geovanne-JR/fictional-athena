param([string]$Py = '', [string[]]$Alvos = @())
# Suíte isolada (Windows): TEMP dedicado, sem perfil/.env/data no processo, rede externa BLOQUEADA
# pelo plugin bloqueio_rede.py (conta e recusa qualquer conexão fora do loopback).
# Uso, na raiz do repositório:  powershell -ExecutionPolicy Bypass -File scripts\isolamento\suite_isolada.ps1 [-Alvos @("tests/x.py")]
# Critério de aceite: "N passed", 0 failed e "[isolamento] tentativas de rede externa: 0 []".
$iso = Split-Path -Parent $MyInvocation.MyCommand.Path
$raiz = Resolve-Path (Join-Path $iso '..\..')
if (-not $Py) { $Py = Join-Path $raiz '.venv\Scripts\python.exe' }
$tmp = Join-Path $env:TEMP ("athena-suite-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Force $tmp | Out-Null
$env:TEMP = $tmp; $env:TMP = $tmp
$env:PYTHONPATH = $iso
$env:PYTHONDONTWRITEBYTECODE = '1'
Remove-Item Env:TAVILY_API_KEY, Env:BOB_API_KEY, Env:OPENAI_API_KEY, Env:OLLAMA_HOST, Env:HTTP_PROXY, Env:HTTPS_PROXY, Env:ALL_PROXY -ErrorAction SilentlyContinue
Set-Location $raiz
foreach ($p in 'config\perfil.md', '.env') { "presente no repo: $p = $(Test-Path $p)" }
& $Py -c "import athena; print('athena=' + athena.__file__)"
& $Py -m pytest -q -p bloqueio_rede -p no:cacheprovider --basetemp "$tmp\pt" @Alvos
"exit=$LASTEXITCODE"
