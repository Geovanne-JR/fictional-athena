r"""
Operação Hefesto — confere uma instalação da Athena (somente leitura; nada é baixado nem alterado).

    <venv>\Scripts\python scripts/hefesto/verificar_instalacao.py [--sem-ollama]

Reaproveita `athena.admin` (dependências, Ollama só em loopback, GPU) e acrescenta o que a instalação/atualização
precisa: versões instaladas IGUAIS à trava `requirements-lock.txt`; Python suportado; separação entre CÓDIGO (git),
CONFIGURAÇÃO pessoal (`config/perfil.md`, `.env` — fora do git), DADOS (`data/` — fora do git) e ACERVO audiovisual
local (fora do git); nada pessoal rastreado pelo git. Código de saída: 0 = ok; 1 = há problema (listado).
"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from athena import admin  # noqa: E402
from athena.config import carregar  # noqa: E402

PESSOAIS = ("config/perfil.md", ".env", "data")


def trava() -> dict[str, str]:
    linhas = (RAIZ / "requirements-lock.txt").read_text(encoding="utf-8").splitlines()
    return dict(l.split("==", 1) for l in linhas if l and not l.startswith("#") and "==" in l)


def conferir_trava() -> list[str]:
    problemas = []
    for nome, versao in trava().items():
        try:
            instalada = md.version(nome)
        except md.PackageNotFoundError:
            if nome.lower() in ("colorama", "tzdata") and sys.platform != "win32":
                continue                                   # só do Windows (ver o cabeçalho da trava)
            problemas.append(f"ausente: {nome}=={versao}")
            continue
        if instalada != versao:
            problemas.append(f"versão diferente: {nome} {instalada} (trava: {versao})")
    return problemas


def rastreados_pessoais() -> list[str]:
    try:
        r = subprocess.run(["git", "-C", str(RAIZ), "ls-files", "--", *PESSOAIS], capture_output=True,
                           text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return ["git indisponível: não deu para conferir se há dado pessoal rastreado"]
    if r.returncode != 0:
        # Revisão cruzada do Codex (Tríade): fora de um repositório o git falha com saída vazia — antes isso virava
        # "nada rastreado". Agora falha FECHADO: sem conferência, não há afirmação.
        return ["não é um repositório git (ou o git falhou): não deu para conferir se há dado pessoal rastreado"]
    return [f"dado pessoal RASTREADO pelo git: {p}" for p in r.stdout.split()]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sem-ollama", action="store_true", help="não consulta o Ollama (instalação de teste)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    problemas = []
    if sys.version_info < (3, 11):
        problemas.append(f"Python {sys.version.split()[0]} < 3.11")
    problemas += conferir_trava()
    problemas += rastreados_pessoais()
    cfg = carregar()
    relatorio = {"python": sys.version.split()[0], "plataforma": sys.platform, "raiz": admin._sanitizar(str(RAIZ)),
                 "dados": admin._sanitizar(str(Path(cfg.pasta_dados).resolve())),
                 "perfil_presente": (RAIZ / "config" / "perfil.md").exists(),
                 "dependencias": admin.dependencias()}
    if not a.sem_ollama:
        relatorio["ollama"] = admin.ollama(cfg)
        if relatorio["ollama"]["situacao"] != "disponivel":
            problemas.append("Ollama indisponível no 127.0.0.1")
    relatorio["problemas"] = problemas
    print(json.dumps(relatorio, ensure_ascii=False, indent=1))
    return 1 if problemas else 0


if __name__ == "__main__":
    raise SystemExit(main())
