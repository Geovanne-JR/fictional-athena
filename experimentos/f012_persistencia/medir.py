"""Medição da prova de conceito: desempenho, fronteiras de durabilidade e tamanho do código."""
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from hibrido import ArmazemHibrido  # noqa: E402
from unificado import ArmazemUnificado  # noqa: E402

N = int(sys.argv[1]) if len(sys.argv) > 1 else 300
BASE = sys.argv[2] if len(sys.argv) > 2 else None  # pasta em disco real (tmpfs esconde o custo do fsync)


def loc(arquivo):
    linhas = Path(__file__).with_name(arquivo).read_text(encoding="utf-8").splitlines()
    return sum(1 for x in linhas if x.strip() and not x.strip().startswith("#"))


for Classe, arquivo in ((ArmazemUnificado, "unificado.py"), (ArmazemHibrido, "hibrido.py")):
    with tempfile.TemporaryDirectory(dir=BASE) as d:
        a = Classe(Path(d))
        a.recuperar()
        tempos = {"gravar": [], "ler": [], "esquecer": []}
        fr = {}
        for op in ("gravar", "ler", "esquecer"):
            antes = a.fronteiras
            for i in range(N):
                t = time.perf_counter()
                if op == "gravar":
                    a.gravar(f"k{i}", f"valor sintetico {i}", "t", f"anota valor sintetico {i}")
                elif op == "ler":
                    a.ler(f"k{i}")
                else:
                    a.esquecer(f"k{i}")
                tempos[op].append((time.perf_counter() - t) * 1000)
            fr[op] = (a.fronteiras - antes) / N
        print(f"{Classe.nome}: LOC={loc(arquivo)}", end="")
        for op, ts in tempos.items():
            ts.sort()
            print(f" | {op}: mediana {statistics.median(ts):.2f} ms p95 {ts[int(len(ts) * .95)]:.2f} ms"
                  f" fronteiras/op {fr[op]:.0f}", end="")
        print()
