"""
Investigação reproduzível da CARGA A FRIO do Gemma (DESEMPENHO.md, gargalo nº 1: 112 s × 9 s).

Só MEDE e LÊ estado. Não desliga nem altera nenhuma proteção (antivírus, firewall, energia), não mexe em
exclusões e não limpa cache do sistema (exigiria administrador). Resultado em JSON fora do repositório.

Protocolo (cada rodada): descarrega o modelo → registra estado da GPU e do sistema → CARREGA (mede a carga
pelo próprio Ollama) → gera uma resposta curta fixa (tok/s do 1º uso) → descarrega. Com `--ler-arquivo`, depois
das rodadas, lê o arquivo do modelo inteiro e mede a vazão (o que o disco + cache + antivírus entregam).

Como isolar as hipóteses (ver DESEMPENHO.md):
  1. Depois de HORAS sem usar a Athena (ou após reiniciar), ANTES de abri-la:
        investigar_carga_fria.py --ler-antes --rodadas 2
     `leitura_antes_da_carga.mb_s` baixo (~100 MB/s num NVMe) → o gargalo é a leitura (cache descartado,
     inspeção do arquivo, SSD saindo de economia). Leitura rápida e 1ª carga ainda lenta → Ollama/GPU.
  2. `gpu_antes.pstate` P8/P5 com carga lenta e P0/P2 com carga rápida → custo de acordar a GPU.
  3. Repetir 2–3 vezes em dias diferentes antes de concluir (1 amostra não é diagnóstico).
  A decisão sobre exclusões do antivírus é do dono do PC; este script só informa se a proteção está ativa.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

import psutil  # noqa: E402
from ollama import Client  # noqa: E402

from athena.config import carregar  # noqa: E402

PROMPT = "Responda em uma frase curta: o que é uma árvore binária?"


def gpu() -> dict:
    campos = "pstate,clocks.gr,clocks.mem,memory.used,power.draw,temperature.gpu"
    try:
        s = subprocess.run(["nvidia-smi", f"--query-gpu={campos}", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10).stdout.strip().splitlines()[0]
        return dict(zip(campos.split(","), (v.strip() for v in s.split(","))))
    except (OSError, IndexError, subprocess.SubprocessError):
        return {}


def protecao() -> dict:
    """Só LEITURA do estado do Defender (pode não estar disponível sem permissão: vira 'desconhecido')."""
    cmd = ("$s = Get-MpComputerStatus; "
           "[pscustomobject]@{tempo_real=$s.RealTimeProtectionEnabled; acesso=$s.OnAccessProtectionEnabled} "
           "| ConvertTo-Json -Compress")
    try:
        saida = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True,
                               timeout=30).stdout.strip()
        return json.loads(saida) if saida else {"estado": "desconhecido"}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {"estado": "desconhecido"}


def arquivo_do_modelo(modelo: str) -> Path | None:
    try:
        saida = subprocess.run(["ollama", "show", modelo, "--modelfile"], capture_output=True, text=True,
                               timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"^FROM\s+(.+blobs[\\/]sha256-[0-9a-f]+)\s*$", saida, re.M)
    return Path(m.group(1).strip()) if m else None


def ler(caminho: Path) -> dict:
    t, total = time.perf_counter(), 0
    with open(caminho, "rb", buffering=0) as f:
        while bloco := f.read(64 * 2**20):
            total += len(bloco)
    s = time.perf_counter() - t
    return {"gb": round(total / 2**30, 2), "segundos": round(s, 1), "mb_s": round(total / 2**20 / s, 0) if s else None}


def rodada(cliente: Client, modelo: str) -> dict:
    cliente.generate(model=modelo, prompt="", keep_alive=0)
    time.sleep(3)
    r = {"gpu_antes": gpu(), "ram_livre_gib": round(psutil.virtual_memory().available / 2**30, 1)}
    t = time.perf_counter()
    carga = cliente.generate(model=modelo, prompt="", keep_alive="2m")
    r["carga_parede_s"] = round(time.perf_counter() - t, 2)          # a medida que vale (o Ollama às vezes
    r["carga_ollama_s"] = round((carga.load_duration or 0) / 1e9, 2)  # informa 0 numa chamada só de carga)
    r["gpu_carregado"] = gpu()
    g = cliente.generate(model=modelo, prompt=PROMPT, keep_alive="2m", options={"num_predict": 60, "temperature": 0})
    n, d = g.eval_count or 0, (g.eval_duration or 0) / 1e9
    r["prompt_s"] = round((g.prompt_eval_duration or 0) / 1e9, 2)
    r["tokens_por_s"] = round(n / d, 1) if d else None
    cliente.generate(model=modelo, prompt="", keep_alive=0)
    return r


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--rodadas", type=int, default=2)
    ap.add_argument("--ler-arquivo", action="store_true", help="lê o arquivo do modelo DEPOIS das rodadas")
    ap.add_argument("--ler-antes", action="store_true", help="lê o arquivo do modelo ANTES da 1ª carga")
    ap.add_argument("--saida", type=Path, default=Path.home() / ".athena-desempenho")
    a = ap.parse_args()
    cfg = carregar()
    cliente = Client(host=cfg.host)
    resultado = {"quando": time.strftime("%Y-%m-%d %H:%M:%S"), "modelo": cfg.modelo,
                 "minutos_desde_o_boot": round((time.time() - psutil.boot_time()) / 60, 1),
                 "protecao_defender": protecao(), "rodadas": []}
    caminho = arquivo_do_modelo(cfg.modelo)
    existe = bool(caminho and caminho.exists())
    resultado["arquivo_gb"] = round(caminho.stat().st_size / 2**30, 2) if existe else None
    if a.ler_antes and existe:
        # Experimento decisivo: leitura a frio ANTES de carregar. Lenta aqui = armazenamento/cache/inspeção;
        # rápida aqui e carga lenta depois = Ollama/GPU.
        resultado["leitura_antes_da_carga"] = ler(caminho)
    for _ in range(max(1, a.rodadas)):
        resultado["rodadas"].append(rodada(cliente, cfg.modelo))
    if a.ler_arquivo and existe:
        resultado["leitura_arquivo"] = ler(caminho)
    a.saida.mkdir(parents=True, exist_ok=True)
    arq = a.saida / f"carga-fria-{time.strftime('%Y%m%d-%H%M%S')}.json"
    arq.write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(resultado, ensure_ascii=False, indent=1))
    print(f"\nGravado em {arq}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
