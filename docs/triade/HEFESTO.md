# Operação Hefesto — instalação, atualização e recuperação (06/12/2026)

## 1. Estado encontrado
- `pyproject.toml` só com versões MÍNIMAS: instalação não reproduzível. Corrigido com `requirements-lock.txt`
  (43 versões exatas do ambiente que passou na suíte; gerada offline por `uv pip freeze`).
- `docs/INSTALACAO.md` mandava usar `pip`; o ambiente real foi criado com **uv** (o venv nem tem pip). Corrigido.
- Separação já existente e conferida pelo verificador: CÓDIGO no git · CONFIGURAÇÃO pessoal (`config/perfil.md`, `.env`)
  fora do git · DADOS (`data/`) fora do git · ACERVO audiovisual local fora do git · MODELO no `%USERPROFILE%\.ollama`.

## 2. Instalação reproduzível (provada numa pasta descartável, offline, 4 s, 120 testes ok)
```powershell
git clone <repositório> athena; cd athena
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements-lock.txt     # versões exatas
uv pip install --python .venv\Scripts\python.exe --no-deps -e .              # o pacote athena
.venv\Scripts\python scripts\hefesto\verificar_instalacao.py                 # 0 = ok
.venv\Scripts\python -m athena.prealfa --diagnostico                          # Ollama/GPU/memória
```
Sem rede: acrescente `--offline` (usa só o cache do uv). O modelo é instalado à parte (`ollama pull`, autorização do
dono). Linux: mesmos comandos com `.venv/bin/python`; **não testado nesta rodada** (não há distribuição no WSL);
os pontos dependentes de plataforma já têm ramos próprios: trava de instância, gravação durável (`MoveFileExW` ×
`fsync` de pasta), verificação de caminhos do Code, reprodutor de voz (`winsound`), `nvidia-smi`.

## 3. Atualização reversível
1. Feche a Athena; `python -m athena.admin backup --destino <fora do repo>` (banco + chave + manifesto).
2. `git fetch` e anote o commit atual (`git rev-parse HEAD`).
3. `git checkout <nova versão>`; `uv pip sync --python .venv\Scripts\python.exe requirements-lock.txt`.
4. `verificar_instalacao.py` e a suíte (`scripts\isolamento\suite_isolada.ps1`).
5. Abrir a Athena migra o SQLite automaticamente (v3→v4, aditiva, na transação de abertura).
**Voltar:** `git checkout <commit anotado>` + `uv pip sync` da trava daquele commit; se o esquema mudou, **restaure o
backup** (`scripts/memoria/restaurar_armazem.py`): um banco migrado não abre no código anterior (falha fechada, de
propósito). Restauração interrompida: `restaurar_armazem.py --retomar` (Argos II).
Configurações: as versionadas mudam com o código; as pessoais (`perfil.md`, `.env`) não são tocadas pelo git.

## 4. Diagnóstico de problemas
`verificar_instalacao.py` (trava, Python, dados pessoais fora do git, Ollama) · `python -m athena.admin`
(dependências, Ollama em loopback, GPU, memória em modo somente leitura, perfis) · `python -m athena.prealfa
--diagnostico`.

## 5. Licenças (`scripts/hefesto/licencas.py`; triagem, não parecer jurídico)
42 das 43 dependências permissivas (MIT, BSD, Apache-2.0, PSF); `certifi` sob **MPL-2.0** (uso comercial permitido;
preservar o aviso nos arquivos dele). Modelo e motores de voz/STT têm licenças próprias (F-ADR-015, voz F05).
**O próprio projeto não declara licença**: num repositório público isso equivale a "todos os direitos reservados".
Escolher a licença (e se haverá uso comercial) é **decisão do Gegê** antes de qualquer distribuição.

## 6. Estratégia futura de distribuição (sem escolher agora)
| Opção | A favor | Contra |
|---|---|---|
| git + uv + trava (atual) | já provado; atualização por commit; reversível | exige git/uv; usuário técnico |
| pacote zip com trava + script de instalação | sem git | atualização manual |
| executável empacotado (PyInstaller/Nuitka) | um arquivo | grande; antivírus; atualização |
| contêiner (Linux) | isolamento, reprodutível | GPU no contêiner, Windows |
| instalador Windows (MSIX/winget) | experiência comum | assinatura de código, custo |
Pré-condições para qualquer uma: licença definida, P1/P2-final homologados, acervo audiovisual fora do pacote e
nenhum dado/chave no artefato.
