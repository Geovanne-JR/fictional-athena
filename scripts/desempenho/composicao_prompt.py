"""
Composição do prompt e custo da fronteira de exibição (F-ADR-014). Sem modelo, sem rede, dados sintéticos.

Mede, com o cérebro FALSO que só registra o que receberia:
- tamanho (caracteres e tokens estimados ~4 car./token) do system (persona base e v04.2), do bloco [contexto] e do
  histórico depois de N turnos;
- o tempo da `RetencaoDaRodada.liberar` (sanitização do conjunto + conferência das alegações) para uma resposta típica.
A geração e a 1ª palavra vêm das medições com o Gemma (DESEMPENHO.md / AVALIACAO_FRAGMENTADA.md).

    python scripts\\desempenho\\composicao_prompt.py
"""
from __future__ import annotations

import dataclasses
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from athena import nucleo, privacidade  # noqa: E402
from athena.cerebro import Evento  # noqa: E402
from athena.config import carregar  # noqa: E402
from athena.resultado import RetencaoDaRodada  # noqa: E402

RESPOSTA = ("Claro! A derivada mede a taxa de variação instantânea de uma função. Pense na velocidade: a média olha um "
            "intervalo, a instantânea olha um ponto. Para f(x) = x², a derivada é 2x, então em x = 3 a inclinação é 6. "
            "Quer tentar um exemplo agora?") * 2


class Espiao:
    modelo = "falso"

    def __init__(self):
        self.pedidos = []

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        self.pedidos.append(mensagens)
        yield Evento("texto", "Ok, entendi.")

    def gerar_consulta(self, *a, **k):
        return ""

    def descarregar(self):
        return True


def tok(texto: str) -> int:
    return len(texto) // 4


def medir(config: Path | None, turnos: int = 10) -> dict:
    with tempfile.TemporaryDirectory() as d:
        cfg = dataclasses.replace(carregar(config), pasta_dados=Path(d), ferramentas_ativas=False,
                                  memoria_captura=False, memoria_recuperacao=False)
        a = nucleo.Athena(cfg)
        a.cerebro = Espiao()
        for i in range(turnos):
            list(a.responder(f"me conta uma curiosidade número {i} sobre o espaço"))
        ultimo = a.cerebro.pedidos[-1]
        system = ultimo[0]["content"]
        atual = ultimo[-1]["content"]
        contexto = atual.split("[/contexto]")[0] if "[/contexto]" in atual else atual
        historico = "".join(m["content"] for m in ultimo[1:-1] if isinstance(m.get("content"), str))
        return {"personalidade": cfg.personalidade, "system_tokens": tok(system), "contexto_tokens": tok(contexto),
                "historico_tokens_apos_turnos": tok(historico), "turnos": turnos}


def custo_da_fronteira(repeticoes: int = 200) -> dict:
    reg = privacidade.RegistroPrivacidade()
    tempos = []
    for _ in range(repeticoes):
        f = RetencaoDaRodada([], lambda t: privacidade.sanitizar_saida(t, reg))
        f.receber(RESPOSTA)
        t = time.perf_counter()
        f.liberar()
        tempos.append(time.perf_counter() - t)
    return {"resposta_tokens": tok(RESPOSTA), "fronteira_ms_p50": round(statistics.median(tempos) * 1000, 2),
            "fronteira_ms_p95": round(sorted(tempos)[int(0.95 * len(tempos))] * 1000, 2)}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    r = {"base": medir(None), "v042": medir(RAIZ / "config" / "athena_lab_v042.toml"), "fronteira": custo_da_fronteira()}
    print(json.dumps(r, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
