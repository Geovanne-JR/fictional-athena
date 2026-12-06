"""
Operação Atlas — análise estática SÓ com a biblioteca padrão (sem radon/vulture; nada instalado).

    python scripts/atlas/analise_estatica.py [--json saida.json]

Mede, para `athena/`: (1) funções por tamanho, ramificação (if/for/while/try/except/bool/comprehension) e
profundidade de aninhamento; (2) grafo de importações internas e CICLOS; (3) definições de nível de módulo que
nenhum outro arquivo do repositório (athena, scripts, tests, experimentos) referencia — CANDIDATAS a código sem uso
(uma referência dinâmica, por getattr/registro, escapa desta análise: cada candidata precisa de conferência manual).
"""
from __future__ import annotations

import argparse
import ast
import json
import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
RAMOS = (ast.If, ast.For, ast.While, ast.Try, ast.ExceptHandler, ast.BoolOp, ast.IfExp, ast.comprehension,
         ast.With, ast.Match)


def _profundidade(no: ast.AST, nivel: int = 0) -> int:
    filhos = [c for c in ast.iter_child_nodes(no) if isinstance(c, (ast.If, ast.For, ast.While, ast.Try, ast.With))]
    return max([nivel] + [_profundidade(c, nivel + 1) for c in filhos] +
               [_profundidade(c, nivel) for c in ast.iter_child_nodes(no) if not isinstance(c, (ast.If, ast.For,
                                                                                                 ast.While, ast.Try,
                                                                                                 ast.With))])


def funcoes(arquivo: Path) -> list[dict]:
    arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    saida = []
    for no in ast.walk(arvore):
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)):
            ramos = sum(isinstance(n, RAMOS) for n in ast.walk(no))
            saida.append({"arquivo": arquivo.relative_to(RAIZ).as_posix(), "funcao": no.name, "linha": no.lineno,
                          "linhas": (no.end_lineno or no.lineno) - no.lineno + 1, "ramos": ramos,
                          "aninhamento": _profundidade(no)})
    return saida


def importacoes(pasta: Path) -> dict[str, set[str]]:
    grafo: dict[str, set[str]] = {}
    for arq in sorted(pasta.glob("*.py")):
        mod = arq.stem
        alvos = set()
        for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
            if isinstance(no, ast.ImportFrom) and no.level == 1:
                if no.module:
                    alvos.add(no.module.split(".")[0])
                else:
                    alvos |= {a.name for a in no.names}
        grafo[mod] = alvos - {mod}
    return grafo


def ciclos(grafo: dict[str, set[str]]) -> list[list[str]]:
    achados, vistos = [], set()

    def visitar(no, caminho):
        for prox in sorted(grafo.get(no, ())):
            if prox in caminho:
                ciclo = caminho[caminho.index(prox):] + [prox]
                chave = frozenset(ciclo)
                if chave not in vistos:
                    vistos.add(chave)
                    achados.append(ciclo)
            elif len(caminho) < 12:
                visitar(prox, caminho + [prox])
    for no in grafo:
        visitar(no, [no])
    return achados


def sem_uso() -> list[dict]:
    fontes = {p: p.read_text(encoding="utf-8") for base in ("athena", "scripts", "tests", "experimentos")
              for p in (RAIZ / base).rglob("*.py")}
    todo = "\n".join(fontes.values())
    candidatas = []
    for arq in sorted((RAIZ / "athena").glob("*.py")):
        arvore = ast.parse(fontes[arq])
        for no in arvore.body:
            nomes = []
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                nomes = [no.name]
            elif isinstance(no, ast.Assign):
                nomes = [t.id for t in no.targets if isinstance(t, ast.Name)]
            for nome in nomes:
                if nome.startswith("__") or nome.isupper() and len(nome) < 3:
                    continue
                usos = len(re.findall(rf"(?<![\w]){re.escape(nome)}(?![\w])", todo))
                decorada = isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)) and bool(no.decorator_list)
                if usos <= 1 and not decorada:
                    candidatas.append({"arquivo": arq.relative_to(RAIZ).as_posix(), "nome": nome, "linha": no.lineno})
    return candidatas


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    fs = [f for arq in sorted((RAIZ / "athena").glob("*.py")) for f in funcoes(arq)]
    grafo = importacoes(RAIZ / "athena")
    r = {"funcoes_total": len(fs),
         "maiores": sorted(fs, key=lambda f: -f["linhas"])[:12],
         "mais_ramificadas": sorted(fs, key=lambda f: -f["ramos"])[:12],
         "ciclos_de_importacao": ciclos(grafo),
         "sem_uso_candidatas": sem_uso()}
    texto = json.dumps(r, ensure_ascii=False, indent=1)
    if a.json:
        a.json.write_text(texto, encoding="utf-8")
    print(texto)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
