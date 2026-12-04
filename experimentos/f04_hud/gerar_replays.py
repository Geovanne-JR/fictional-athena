"""Gera `athena/web/hud_replays.js` (dados do modo demonstração do HUD) rodando a projeção de presença sobre os
roteiros sintéticos. O HUD só DESENHA os quadros; nenhuma regra de estado mora no JavaScript.
Uso (raiz do repositório):  python experimentos/f04_hud/gerar_replays.py
Um teste confere que o arquivo versionado está em dia com a projeção."""
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from athena.presenca import Projecao  # noqa: E402
from roteiros import ROTEIROS  # noqa: E402

DESTINO = RAIZ / "athena" / "web" / "hud_replays.js"


def gerar() -> str:
    replays = []
    for nome, (descricao, eventos) in ROTEIROS.items():
        p = Projecao()
        passos = [{"evento": {"tipo": e["tipo"], **({"turno": e["turno"]} if "turno" in e else {})},
                   "quadro": p.aplicar(e).para_json()} for e in eventos]
        replays.append({"nome": nome, "descricao": descricao, "passos": passos})
    corpo = json.dumps(replays, ensure_ascii=False, indent=1, sort_keys=True)
    return ("// GERADO por experimentos/f04_hud/gerar_replays.py — não editar à mão. Dados SINTÉTICOS.\n"
            f"window.ATHENA_REPLAYS = {corpo};\n")


if __name__ == "__main__":
    DESTINO.write_text(gerar(), encoding="utf-8", newline="\n")
    print(f"gravado {DESTINO.relative_to(RAIZ)}")
