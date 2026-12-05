"""
F05.0 — benchmark de voz (PREPARADO; só roda com modelos que o Gegê autorizou e que JÁ estão no disco).

NUNCA baixa nada: força HF_HUB_OFFLINE/TRANSFORMERS_OFFLINE antes de importar qualquer motor; sem a pasta
local do modelo, recusa. Grava os resultados FORA do repositório (padrão: %USERPROFILE%\\.athena-voz\\resultados).

Mede, por item do corpus sintético: tempo de síntese (= latência até o 1º áudio no modo não-streaming), duração
do áudio, fator de tempo real (RTF = síntese/duração), pico de RAM do processo e VRAM antes/depois (nvidia-smi).
Grava os WAVs com nomes EMBARALHADOS + `chave.json` à parte, para a avaliação cega de naturalidade,
inteligibilidade e estilo (feita pelo Gegê, sem saber qual motor é qual).

    python experimentos\\f05_voz\\benchmark\\medir_tts.py --motor tons                 (ensaio, sem modelo)
    python experimentos\\f05_voz\\benchmark\\medir_tts.py --motor kokoro --modelo-dir <pasta> --voz pf_dora
    python experimentos\\f05_voz\\benchmark\\medir_tts.py --motor qwen-design --modelo-dir <pasta>
"""
from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"          # antes de qualquer import de motor: nada de download implícito
os.environ["TRANSFORMERS_OFFLINE"] = "1"

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))
from athena.voz import Audio, SintetizadorDeTons  # noqa: E402

CORPUS = Path(__file__).with_name("corpus_ptbr.json")
INSTRUCAO_QWEN = ("Voz feminina adulta, brasileira, natural e calorosa; fala com clareza, ritmo tranquilo, "
                  "leve sorriso na voz; nada robótica.")


def _float_para_pcm16(amostras) -> bytes:
    import array
    saida = array.array("h", (max(-32768, min(32767, int(float(x) * 32767))) for x in amostras))
    return saida.tobytes()


class Kokoro:
    """Kokoro-82M (Apache-2.0) na CPU. Requer: pip install kokoro soundfile + espeak-ng (MSI oficial) e a pasta
    local com config.json, kokoro-v1_0.pth e voices/<voz>.pt."""

    def __init__(self, pasta: Path, voz: str) -> None:
        import torch  # noqa: PLC0415
        from kokoro import KModel, KPipeline  # noqa: PLC0415
        modelo = KModel(config=str(pasta / "config.json"), model=str(pasta / "kokoro-v1_0.pth")).eval()
        self._pipe = KPipeline(lang_code="p", model=modelo, repo_id="hexgrad/Kokoro-82M")
        self._voz = torch.load(str(pasta / "voices" / f"{voz}.pt"), weights_only=True)
        self.nome = f"kokoro-{voz}"

    def sintetizar(self, texto: str, estilo: str, cancelar: threading.Event) -> Audio:
        pedacos = []
        for _, _, audio in self._pipe(texto, voice=self._voz, speed=1):
            if cancelar.is_set():
                break
            pedacos.extend(audio.tolist())
        return Audio(_float_para_pcm16(pedacos), 24000)


class QwenDesign:
    """Qwen3-TTS-12Hz-1.7B-VoiceDesign (Apache-2.0) na GPU. Requer: pip install qwen-tts (ambiente isolado) e a
    pasta local do modelo (inclui o speech_tokenizer). Sem locutora nativa PT-BR: voz DESENHADA por descrição."""

    def __init__(self, pasta: Path) -> None:
        import torch  # noqa: PLC0415
        from qwen_tts import Qwen3TTSModel  # noqa: PLC0415
        self._m = Qwen3TTSModel.from_pretrained(str(pasta), device_map="cuda:0", dtype=torch.bfloat16)
        self.nome = "qwen3-1.7b-design"

    def sintetizar(self, texto: str, estilo: str, cancelar: threading.Event) -> Audio:
        instrucao = INSTRUCAO_QWEN + (" Tom de alerta, firme e calmo." if estilo == "alerta" else "")
        wavs, taxa = self._m.generate_voice_design(text=texto, language="Portuguese", instruct=instrucao)
        return Audio(_float_para_pcm16(wavs[0]), int(taxa))


def vram_mib() -> int | None:
    try:
        saida = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, timeout=10).stdout
        return int(saida.strip().splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--motor", choices=["tons", "kokoro", "qwen-design"], required=True)
    ap.add_argument("--modelo-dir", type=Path)
    ap.add_argument("--voz", default="pf_dora")
    ap.add_argument("--saida", type=Path, default=Path.home() / ".athena-voz" / "resultados")
    ap.add_argument("--limite", type=int, default=0, help="só os N primeiros itens (0 = todos)")
    ap.add_argument("--semente", type=int, default=7)
    a = ap.parse_args()

    if a.motor != "tons" and (a.modelo_dir is None or not a.modelo_dir.is_dir()):
        print("Recusado: informe --modelo-dir com o modelo JÁ baixado (este script não baixa nada).")
        return 2
    import psutil  # noqa: PLC0415
    proc = psutil.Process()
    vram_antes, ram_antes = vram_mib(), proc.memory_info().rss
    t0 = time.perf_counter()
    motor = {"tons": lambda: SintetizadorDeTons(), "kokoro": lambda: Kokoro(a.modelo_dir, a.voz),
             "qwen-design": lambda: QwenDesign(a.modelo_dir)}[a.motor]()
    carga_s = time.perf_counter() - t0
    vram_carregado = vram_mib()

    itens = json.loads(CORPUS.read_text(encoding="utf-8"))["itens"]
    if a.limite:
        itens = itens[: a.limite]
    destino = a.saida / f"{getattr(motor, 'nome', a.motor)}-{time.strftime('%Y%m%d-%H%M%S')}"
    (destino / "audios").mkdir(parents=True, exist_ok=True)
    rng = random.Random(a.semente)
    rotulos = [f"a{n:03d}" for n in rng.sample(range(1000), len(itens))]
    linhas, chave, pico_ram = [], {}, proc.memory_info().rss
    for item, rotulo in zip(itens, rotulos):
        estilo = "alerta" if item["categoria"] == "alerta" else "neutro"
        t = time.perf_counter()
        audio = motor.sintetizar(item["texto"], estilo, threading.Event())
        sintese = time.perf_counter() - t
        pico_ram = max(pico_ram, proc.memory_info().rss)
        with wave.open(str(destino / "audios" / f"{rotulo}.wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(audio.taxa)
            w.writeframes(audio.amostras)
        linhas.append({"id": item["id"], "categoria": item["categoria"], "caracteres": len(item["texto"]),
                       "sintese_s": round(sintese, 4), "audio_s": round(audio.duracao_s, 3),
                       "rtf": round(sintese / audio.duracao_s, 4) if audio.duracao_s else None})
        chave[rotulo] = item["id"]
    sinteses = sorted(x["sintese_s"] for x in linhas)
    resumo = {
        "motor": getattr(motor, "nome", a.motor), "itens": len(linhas), "carga_s": round(carga_s, 2),
        "sintese_p50_s": round(statistics.median(sinteses), 4),
        "sintese_p95_s": sinteses[min(len(sinteses) - 1, int(0.95 * len(sinteses)))],
        "rtf_medio": round(statistics.mean(x["rtf"] for x in linhas if x["rtf"]), 4),
        "ram_pico_mib": round(pico_ram / 2**20), "ram_acrescimo_mib": round((pico_ram - ram_antes) / 2**20),
        "vram_antes_mib": vram_antes, "vram_carregado_mib": vram_carregado, "vram_depois_mib": vram_mib(),
    }
    (destino / "medidas.json").write_text(json.dumps({"resumo": resumo, "itens": linhas}, ensure_ascii=False,
                                                     indent=1), encoding="utf-8")
    (destino / "chave.json").write_text(json.dumps(chave, indent=1), encoding="utf-8")   # NÃO abrir antes de avaliar
    print(json.dumps(resumo, ensure_ascii=False, indent=1))
    print(f"Resultados em {destino} (a chave da avaliação cega está em chave.json — não abra antes de ouvir).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
