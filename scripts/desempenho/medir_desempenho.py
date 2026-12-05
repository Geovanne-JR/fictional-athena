"""
Avaliação de desempenho reproduzível (Seção 4 da missão de 05/12/2026). MEDE; não otimiza.

Parte A (sempre; sem GPU, sem rede, dados SINTÉTICOS em pasta temporária):
  A1 núcleo: custo de um turno SEM o modelo (cérebro falso instantâneo) — p50/p95 por turno.
  A2 sessão prolongada: N turnos seguidos; RAM do processo e tempo por turno no começo × no fim.
  A3 memória (F03): anotar, consultar (lista) e esquecer pelo caminho real (`Athena.responder` + SQLite).
  A4 voz (F05, experimental): `preparar_fala`, fila da `Voz` com sintetizador/reprodutor simulados,
     RTF do sintetizador de tons (o motor real só depois do benchmark autorizado).
  A5 presença + reações: custo por evento da `Projecao` + `Diretor` (o que rodaria por quadro no HUD).
Parte B (só com --gemma; usa o Ollama LOCAL, prompts sintéticos, descarrega o modelo no fim):
  carga a frio, 1ª palavra, tokens/s, VRAM antes/carregado/depois e RAM do processo do Ollama.

    python scripts\\desempenho\\medir_desempenho.py [--turnos 300] [--gemma] [--saida <pasta>]
Resultado: JSON em `--saida` (padrão: %USERPROFILE%\\.athena-desempenho), fora do repositório.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

import psutil  # noqa: E402

from athena import nucleo  # noqa: E402
from athena.cerebro import Evento  # noqa: E402
from athena.config import carregar  # noqa: E402
from athena.presenca import Projecao  # noqa: E402
from athena.reacoes import Diretor  # noqa: E402
from athena.voz import (ReprodutorSimulado, SintetizadorDeTons, SintetizadorSimulado, Voz,  # noqa: E402
                        preparar_fala)

PROC = psutil.Process()
RESPOSTA = ("Claro! Uma árvore AVL é uma árvore binária de busca que se mantém balanceada. "
            "Depois de cada inserção ou remoção, ela confere a diferença de altura e faz rotações. "
            "Assim as buscas continuam rápidas.")
PERGUNTAS_GEMMA = ["Explica em 3 frases o que é uma árvore AVL.", "Me dá uma dica rápida pra estudar cálculo.",
                   "Qual a diferença entre TCP e UDP? Seja breve.", "Resume em duas frases o que é fotossíntese.",
                   "Oi! Tudo bem?"]


class CerebroInstantaneo:
    """Cérebro falso: responde na hora (mede só o custo da Athena em volta do modelo)."""
    modelo = "falso"

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        yield Evento("texto", RESPOSTA)
        yield Evento("metricas", {"tokens_gerados": 40})

    def gerar_consulta(self, *a, **k):
        return ""

    def descarregar(self):
        return True

    def aquecer(self, system):
        return 0.0

    def uso_de_gpu(self):
        return None


def pct(valores: list[float], p: float) -> float:
    v = sorted(valores)
    return round(v[min(len(v) - 1, int(p * len(v)))] * 1000, 3) if v else 0.0     # ms


def resumo_ms(valores: list[float]) -> dict:
    return {"n": len(valores), "p50_ms": pct(valores, 0.5), "p95_ms": pct(valores, 0.95),
            "max_ms": round(max(valores) * 1000, 3) if valores else 0.0}


def mib() -> float:
    return round(PROC.memory_info().rss / 2**20, 1)


def athena(pasta: Path, memoria: bool):
    cfg = dataclasses.replace(carregar(), pasta_dados=pasta, ferramentas_ativas=False, memoria_captura=memoria,
                              memoria_recuperacao=memoria)
    a = nucleo.Athena(cfg)
    a.cerebro = CerebroInstantaneo()
    return a


def turno(a, texto: str) -> float:
    t = time.perf_counter()
    for _ in a.responder(texto):
        pass
    return time.perf_counter() - t


def parte_a(turnos: int) -> dict:
    r: dict = {}
    with tempfile.TemporaryDirectory(prefix="athena-desempenho-") as d:
        # A1 + A2: turnos comuns seguidos (sessão prolongada, memória desligada)
        a = athena(Path(d) / "a1", memoria=False)
        ram0 = mib()
        tempos = [turno(a, f"me explica de novo o conceito {i % 7}, por favor") for i in range(turnos)]
        decimo = max(1, turnos // 10)
        r["A1_turno_sem_modelo"] = resumo_ms(tempos)
        r["A2_sessao_prolongada"] = {
            "turnos": turnos, "ram_inicio_mib": ram0, "ram_fim_mib": mib(),
            "primeiros_10pct": resumo_ms(tempos[:decimo]), "ultimos_10pct": resumo_ms(tempos[-decimo:]),
            "turnos_no_historico": len(a.memoria.turnos)}
        # A3: memória real (SQLite em pasta temporária)
        m = athena(Path(d) / "a3", memoria=True)
        temas = ["xadrez", "violão", "cerâmica", "astronomia", "corrida", "pintura", "jardinagem", "fotografia",
                 "culinária", "natação", "teatro", "origami", "escalada", "poesia", "marcenaria", "dança"]
        anotar, consultar, esquecer, confirmados = [], [], [], 0
        for i, tema in enumerate(temas):
            t = time.perf_counter()
            evs = list(m.responder(f"anota que gosto de {tema}"))
            anotar.append(time.perf_counter() - t)
            confirmados += any(e.tipo == "desfecho" and isinstance(e.dado, dict)
                               and e.dado.get("desfecho") == "confirmado" for e in evs)
        for _ in range(10):
            consultar.append(turno(m, "lista minhas anotações"))
        com_fato = [turno(m, f"bora falar de {temas[i % len(temas)]} hoje") for i in range(20)]
        for tema in temas[:8]:
            esquecer.append(turno(m, f"esquece que gosto de {tema}"))
        banco = sum(f.stat().st_size for f in (Path(d) / "a3").rglob("*") if f.is_file())
        if getattr(m, "_arm", None) is not None:
            m._arm.fechar()                       # Windows: o SQLite aberto impede apagar a pasta temporária
        r["A3_memoria"] = {"anotacoes_confirmadas": confirmados, "anotar": resumo_ms(anotar),
                           "consultar_lista": resumo_ms(consultar), "turno_com_fato_recuperado": resumo_ms(com_fato),
                           "esquecer": resumo_ms(esquecer), "pasta_dados_kib": round(banco / 1024, 1)}
    # A4: voz (simulada) — custo do controle, não do motor
    t = time.perf_counter()
    for _ in range(200):
        trechos = preparar_fala(RESPOSTA * 3)
    prep = (time.perf_counter() - t) / 200
    avisos: list = []
    voz = Voz(SintetizadorSimulado(), ReprodutorSimulado(), observador=avisos.append)
    t = time.perf_counter()
    for i in range(200):
        voz.novo_turno("s", f"t{i}")
        voz.falar("s", f"t{i}", trechos)
        while voz.processar_proximo():
            pass
    voz.sincronizar_avisos(5)
    ciclo = (time.perf_counter() - t) / 200
    tons = SintetizadorDeTons()
    t = time.perf_counter()
    audio = tons.sintetizar(RESPOSTA, "neutro", threading.Event())
    rtf_tons = (time.perf_counter() - t) / audio.duracao_s
    r["A4_voz_controle"] = {"preparar_fala_ms": round(prep * 1000, 3), "trechos_por_resposta": len(trechos),
                            "turno_de_fala_simulado_ms": round(ciclo * 1000, 3), "avisos_entregues": len(avisos),
                            "rtf_sintetizador_de_tons": round(rtf_tons, 4)}
    # A5: presença + reações por evento
    proj, dire = Projecao(), Diretor()
    msgs = [{"tipo": "pronta", "dado": {"ocupada": False}}]
    for i in range(2000):
        msgs += [{"tipo": "inicio", "dado": {"turno": f"t{i}", "sessao": "s"}},
                 {"tipo": "pensamento", "turno": f"t{i}"},
                 {"tipo": "desfecho", "turno": f"t{i}", "dado": {"nome": "memoria", "desfecho": "confirmado",
                                                                 "operacao": "capturar"}},
                 {"tipo": "texto", "turno": f"t{i}", "dado": "x"},
                 {"tipo": "fim", "turno": f"t{i}", "dado": {"resultado": "concluido"}}]
    t = time.perf_counter()
    for n, msg in enumerate(msgs):
        dire.aplicar(proj.aplicar(msg), n * 16)
    r["A5_presenca_reacoes"] = {"eventos": len(msgs),
                                "por_evento_us": round((time.perf_counter() - t) / len(msgs) * 1e6, 2)}
    return r


def vram_mib() -> int | None:
    try:
        s = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10).stdout
        return int(s.strip().splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def ram_ollama_mib() -> float:
    total = 0
    for p in psutil.process_iter(["name", "memory_info"]):
        if (p.info["name"] or "").lower().startswith("ollama"):
            total += p.info["memory_info"].rss if p.info["memory_info"] else 0
    return round(total / 2**20, 1)


def parte_b() -> dict:
    from athena.cerebro import Cerebro  # noqa: PLC0415
    with tempfile.TemporaryDirectory(prefix="athena-desempenho-gemma-") as d:
        cfg = dataclasses.replace(carregar(), pasta_dados=Path(d), ferramentas_ativas=False,
                                  memoria_captura=False, memoria_recuperacao=False)
        a = nucleo.Athena(cfg)
        a.cerebro = Cerebro(cfg)
        a.cerebro.descarregar()
        time.sleep(2)
        r = {"modelo": cfg.modelo, "vram_sem_modelo_mib": vram_mib(), "ram_ollama_sem_modelo_mib": ram_ollama_mib()}
        medidas = []
        try:
            for i, pergunta in enumerate(PERGUNTAS_GEMMA):
                t = time.perf_counter()
                metricas = {}
                for ev in a.responder(pergunta):
                    if ev.tipo == "metricas":
                        metricas = ev.dado
                metricas["turno_total_s"] = round(time.perf_counter() - t, 2)
                metricas["a_frio"] = i == 0
                medidas.append(metricas)
                if i == 0:
                    r["vram_carregado_mib"] = vram_mib()
                    r["ram_ollama_carregado_mib"] = ram_ollama_mib()
                    r["fracao_na_gpu"] = a.cerebro.uso_de_gpu()
        finally:
            a.cerebro.descarregar()
        time.sleep(2)
        r["vram_depois_mib"] = vram_mib()
        quentes = [m for m in medidas if not m["a_frio"]]
        r["turnos"] = medidas
        r["quente"] = {
            "primeira_palavra_s_mediana": statistics.median(m.get("primeira_palavra_s") or 0 for m in quentes),
            "tokens_por_s_mediana": statistics.median(m.get("tokens_por_s") or 0 for m in quentes),
            "turno_total_s_mediana": statistics.median(m["turno_total_s"] for m in quentes)}
        return r


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--turnos", type=int, default=300)
    ap.add_argument("--gemma", action="store_true", help="mede também o Gemma no Ollama local")
    ap.add_argument("--saida", type=Path, default=Path.home() / ".athena-desempenho")
    a = ap.parse_args()
    cpu = platform.processor() or platform.machine()
    resultado = {"quando": time.strftime("%Y-%m-%d %H:%M:%S"), "python": platform.python_version(),
                 "sistema": f"{platform.system()} {platform.release()}", "cpu": cpu,
                 "nucleos_logicos": psutil.cpu_count(), "ram_total_gib": round(psutil.virtual_memory().total / 2**30, 1),
                 "A": parte_a(a.turnos)}
    if a.gemma:
        resultado["B_gemma"] = parte_b()
    a.saida.mkdir(parents=True, exist_ok=True)
    arq = a.saida / f"desempenho-{time.strftime('%Y%m%d-%H%M%S')}.json"
    arq.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=1))
    print(f"\nGravado em {arq}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
