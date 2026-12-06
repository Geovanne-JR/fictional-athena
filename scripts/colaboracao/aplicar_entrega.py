r"""
Aplica uma ENTREGA do Codex numa worktree (procedimento de colaboração explícito, 06/12/2026).

Por quê: nesta máquina o sandbox do Codex (CLI 0.172, Windows) é somente leitura — ele não grava nem roda nada. Ele
devolve cada arquivo COMPLETO entre marcadores; este script grava exatamente esses arquivos, e quem aplica (Claude ou o
dono) roda os testes e devolve o resultado. A autoria continua sendo de quem escreveu (registrar no commit).

    python scripts/colaboracao/aplicar_entrega.py <entrega.md> <worktree> [--aplicar]

Sem `--aplicar`: só lista o que seria gravado (novo / alterado / igual). Recusa: caminho absoluto, `..`, fora da
worktree, dentro de `.git`, `data/`, `config/perfil.md` ou `.env`; marcador sem fim; arquivo duplicado na entrega.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

INICIO = re.compile(r"^=== ARQUIVO: (?P<caminho>[^\n=]+?) ===\s*$", re.M)
FIM = "=== FIM ==="
PROIBIDOS = (".git", "data", ".env", "config/perfil.md", ".venv")


def extrair(texto: str) -> dict[str, str]:
    arquivos, pos = {}, 0
    while m := INICIO.search(texto, pos):
        caminho = m.group("caminho").strip().replace("\\", "/")
        corpo_ini = m.end() + 1
        fim = texto.find("\n" + FIM, corpo_ini - 1)
        if fim == -1:
            raise SystemExit(f"marcador sem fim: {caminho}")
        corpo = texto[corpo_ini:fim + 1]
        corpo = re.sub(r"^```[\w-]*\n", "", corpo)          # tolera cerca de código em volta do arquivo
        corpo = re.sub(r"\n```\n?$", "\n", corpo)
        if caminho in arquivos:
            raise SystemExit(f"arquivo duplicado na entrega: {caminho}")
        arquivos[caminho] = corpo
        pos = fim + len(FIM) + 1
    return arquivos


def seguro(raiz: Path, caminho: str) -> Path:
    if Path(caminho).is_absolute() or ".." in Path(caminho).parts or caminho.startswith("/"):
        raise SystemExit(f"caminho recusado: {caminho}")
    if any(caminho == p or caminho.startswith(p + "/") for p in PROIBIDOS):
        raise SystemExit(f"caminho protegido recusado: {caminho}")
    alvo = (raiz / caminho).resolve()
    if raiz.resolve() not in alvo.parents:
        raise SystemExit(f"fora da worktree: {caminho}")
    return alvo


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("entrega", type=Path)
    ap.add_argument("worktree", type=Path)
    ap.add_argument("--aplicar", action="store_true")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    arquivos = extrair(a.entrega.read_text(encoding="utf-8"))
    if not arquivos:
        print("nenhum arquivo na entrega")
        return 1
    for caminho, corpo in arquivos.items():
        alvo = seguro(a.worktree, caminho)
        estado = "novo" if not alvo.exists() else ("igual" if alvo.read_text(encoding="utf-8") == corpo else "alterado")
        print(f"{estado:<9} {caminho} ({len(corpo.splitlines())} linhas)")
        if a.aplicar and estado != "igual":
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_text(corpo, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
