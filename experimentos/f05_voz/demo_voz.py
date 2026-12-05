"""
F05 (experimental) — demonstração AUDÍVEL do controle de voz, SEM modelo de voz: cada palavra vira um bipe.
Serve para ouvir fila, ordem, interrupção, silêncio e volume, e ver a presença/reação acompanhando o áudio.
Tudo sintético: nenhum dado pessoal, nenhuma rede, nenhum microfone.

    .venv\\Scripts\\python experimentos\\f05_voz\\demo_voz.py            (com som, Windows)
    .venv\\Scripts\\python experimentos\\f05_voz\\demo_voz.py --mudo     (sem som: reprodutor simulado)
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from athena.presenca import Projecao  # noqa: E402
from athena.reacoes import Diretor  # noqa: E402
from athena.voz import (AdaptadorDeFala, ReprodutorSimulado, SintetizadorDeTons, Voz,  # noqa: E402
                        preparar_fala)

T0 = time.monotonic()


def ms() -> int:
    return int((time.monotonic() - T0) * 1000)


def main() -> None:
    mudo = "--mudo" in sys.argv
    if mudo or sys.platform != "win32":
        from athena.voz import ReprodutorSimulado as Repr
        reprodutor = Repr()
    else:
        from athena.voz import ReprodutorWindows
        reprodutor = ReprodutorWindows()
    proj, diretor = Projecao(), Diretor()
    trava = threading.Lock()
    ultimo = {"linha": ""}

    def mostrar(origem: str) -> None:
        q = proj.quadro
        c = diretor.aplicar(q, ms())
        linha = f"fase={q.fase:<11} fala={q.fala or '-':<12} expressão={c.expressao:<11} ({c.camada})"
        if linha != ultimo["linha"]:
            ultimo["linha"] = linha
            print(f"[{ms():>6} ms] {origem:<6} {linha}")

    def canal(msg: dict) -> None:            # o que o serviço faria: uma mensagem alimenta presença E voz
        with trava:
            proj.aplicar(msg)
            mostrar("canal")
        adaptador.aplicar(msg)

    def ao_mudar_voz(estado) -> None:
        with trava:
            proj.aplicar(estado.mensagem())
            mostrar("voz")

    voz = Voz(SintetizadorDeTons(), reprodutor, observador=ao_mudar_voz, volume=0.6)
    adaptador = AdaptadorDeFala(voz)
    voz.iniciar()

    resposta = ("Claro! Vou te explicar em três passos curtos. Primeiro, a fila guarda as frases em ordem. "
                "Depois, cada frase vira áudio. Por fim, o áudio toca e a presença mostra que estou falando.")
    print("\n== 1) resposta aprovada (canal 'resposta'): será falada em", len(preparar_fala(resposta)), "trechos")
    canal({"tipo": "pronta", "dado": {"ocupada": False}})
    canal({"tipo": "inicio", "dado": {"turno": "t1", "sessao": "demo"}})
    canal({"turno": "t1", "tipo": "texto", "dado": resposta, "canal": "resposta"})
    canal({"turno": "t1", "tipo": "texto", "dado": "Fontes (1): Exemplo — https://exemplo.invalid", "canal": "rodape"})
    canal({"turno": "t1", "tipo": "fim", "dado": {"resultado": "concluido"}})
    time.sleep(3.0)

    print("\n== 2) você manda outra mensagem no meio da fala: o turno novo INTERROMPE o anterior")
    canal({"tipo": "inicio", "dado": {"turno": "t2", "sessao": "demo"}})
    canal({"turno": "t2", "tipo": "desfecho", "dado": {"nome": "memoria", "desfecho": "confirmado", "operacao": "consultar"}})
    canal({"turno": "t2", "tipo": "texto", "dado": "Tenho 1 anotação sua:\n• (valor sintético)", "canal": "memoria"})
    canal({"turno": "t2", "tipo": "fim", "dado": {"resultado": "concluido"}})
    print("   (consulta de memória: só a frase fixa é falada; o valor fica na tela)")
    time.sleep(2.5)

    print("\n== 3) volume baixo e depois SILÊNCIO no meio da fala")
    voz.definir_volume(0.25)
    canal({"tipo": "inicio", "dado": {"turno": "t3", "sessao": "demo"}})
    canal({"turno": "t3", "tipo": "texto", "dado": "Agora estou falando mais baixo. Esta frase longa vai ser cortada pelo modo "
                                    "silencioso antes de terminar, e a frase seguinte nem chega a tocar.",
           "canal": "resposta"})
    canal({"turno": "t3", "tipo": "fim", "dado": {"resultado": "concluido"}})
    time.sleep(1.2)
    voz.silenciar(True)
    time.sleep(1.0)

    voz.encerrar()
    voz.sincronizar_avisos()
    with trava:
        mostrar("fim")
    if isinstance(reprodutor, ReprodutorSimulado):
        print("\n(reprodutor simulado) trechos iniciados:", len(reprodutor.iniciados))
    print("\nPronto. Nada foi gravado, enviado ou capturado.")


if __name__ == "__main__":
    main()
