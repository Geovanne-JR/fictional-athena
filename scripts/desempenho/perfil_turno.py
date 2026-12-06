"""
Operação Cronos — onde vai o tempo do turno SEM o modelo (cérebro falso instantâneo) e como os recursos crescem numa
sessão longa. Repetível: semente fixa, dados sintéticos, nada de rede.

    python scripts/desempenho/perfil_turno.py [--turnos 400] [--perfil]

Mede por turno (mediana, p95, máximo) em 4 cenários: conversa comum, conversa com segredo conhecido na resposta
(fragmentos F-ADR-017), memória (captura + recuperação) e tarefas; e o crescimento de RSS, histórico e armazém ao
longo da sessão. `--perfil` imprime as 15 funções da Athena com maior tempo acumulado (cProfile).
"""
from __future__ import annotations

import argparse
import cProfile
import dataclasses
import gc
import io
import pstats
import random
import statistics
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "tests"))

import psutil  # noqa: E402

import sinteticos as s  # noqa: E402
from athena import nucleo  # noqa: E402
from athena.cerebro import Evento  # noqa: E402
from athena.config import carregar  # noqa: E402

RESPOSTAS = ["Claro! Vamos por partes: primeiro revise a teoria, depois faça exercícios.",
             "Boa pergunta. A derivada mede a taxa de variação instantânea da função.",
             "Entendi. Posso te ajudar a organizar isso em três passos curtos."]


class CerebroInstantaneo:
    modelo = "falso"

    def __init__(self, rng, com_segredo=False):
        self.rng, self.com_segredo = rng, com_segredo

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        texto = self.rng.choice(RESPOSTAS)
        if self.com_segredo:
            texto += f" Lembre: a primeira parte é {s.CPF[:7]} e a outra {s.CPF[7:]}."
        yield Evento("texto", texto)

    def gerar_consulta(self, *a, **k):
        return ""

    def descarregar(self):
        return True

    def aquecer(self, system):
        return 0.0

    def uso_de_gpu(self):
        return None


def cenario(nome: str, pasta: Path, turnos: int, rng) -> dict:
    cfg = dataclasses.replace(carregar(RAIZ / "config" / "athena_candidata.toml"), pasta_dados=pasta,
                              ferramentas_ativas=False, rede_real=False)
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = CerebroInstantaneo(rng, com_segredo=(nome == "segredo")), s.registro()
    if nome == "segredo":
        a.registro = a.registro.aprender(f"meu cpf é {s.CPF}")
    falas = {"conversa": ["oi, tudo bem?", "me explica derivada", "e integral?", "obrigado!"],
             "segredo": ["me lembra aquele número", "repete por favor"],
             "memoria": ["anota que gosto de xadrez", "do que eu gosto de jogar?", "anota que estudo cálculo",
                         "o que eu estudo?"],
             "tarefas": ["cria tarefa revisar slides no projeto TCC", "minhas tarefas", "começa a tarefa #1",
                         "onde eu parei?"]}[nome]
    proc, tempos, rss = psutil.Process(), [], []
    for i in range(turnos):
        t0 = time.perf_counter()
        for _ in a.responder(falas[i % len(falas)]):
            pass
        tempos.append((time.perf_counter() - t0) * 1000)
        if i % 50 == 0 or i == turnos - 1:
            gc.collect()
            rss.append(round(proc.memory_info().rss / 2**20, 1))
    db = pasta / "memoria" / "memoria.db"
    a.dormir()
    return {"cenario": nome, "turnos": turnos, "mediana_ms": round(statistics.median(tempos), 2),
            "p95_ms": round(sorted(tempos)[int(0.95 * len(tempos)) - 1], 2), "max_ms": round(max(tempos), 2),
            "primeiro_ms": round(tempos[0], 2), "rss_mib_inicio_fim": (rss[0], rss[-1]),
            "historico_turnos": len(a.memoria.turnos), "historico_msgs": len(a.memoria.mensagens()),
            "armazem_kib": round(db.stat().st_size / 1024, 1) if db.exists() else 0}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--turnos", type=int, default=400)
    ap.add_argument("--perfil", action="store_true")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    rng = random.Random(42)
    with tempfile.TemporaryDirectory() as tmp:
        perfil = cProfile.Profile() if a.perfil else None
        if perfil:
            perfil.enable()
        for nome in ("conversa", "segredo", "memoria", "tarefas"):
            print(cenario(nome, Path(tmp) / nome, a.turnos, rng))
        if perfil:
            perfil.disable()
            buf = io.StringIO()
            st = pstats.Stats(perfil, stream=buf).sort_stats("cumulative")
            st.print_stats(r"athena[\\/]", 25)
            print("\n".join(l for l in buf.getvalue().splitlines() if "athena" in l)[:6000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
