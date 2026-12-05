"""Audição (STT) — contrato e prova de conceito com áudio SINTÉTICO (F-ADR-015). Sem microfone, sem modelo."""
import threading
from pathlib import Path

import pytest

from athena import audicao
from athena.audicao import (DetectorDeFala, Escuta, FonteSintetica, Transcricao, sintetico)
from athena.voz import ReprodutorSimulado, SintetizadorSimulado, Voz


class ReconhecedorFalso:
    nome = "falso"

    def __init__(self, texto="cria tarefa revisar slides", falhar=False):
        self.texto, self.falhar, self.recebido = texto, falhar, None

    def transcrever(self, audio, idioma, cancelar):
        if self.falhar:
            raise RuntimeError("motor caiu")
        self.recebido = audio.duracao_s
        return Transcricao(self.texto)


def eventos(trechos, **kw):
    d = DetectorDeFala(**kw)
    return [(e.tipo, e.em_ms) for e in d.processar(sintetico(trechos))]


def test_detecta_inicio_e_fim_com_rabicho():
    ev = eventos([("silencio", 500), ("fala", 1000), ("silencio", 800)])
    assert [t for t, _ in ev] == ["inicio", "fim"]
    assert 480 <= ev[0][1] <= 520 and 1980 <= ev[1][1] <= 2020          # fim = fala + 500 ms de rabicho


def test_clique_curto_e_ignorado():
    assert [t for t, _ in eventos([("silencio", 300), ("clique", 40), ("silencio", 600)])] == ["descartado"]


def test_pausa_curta_dentro_da_fala_nao_encerra():
    ev = [t for t, _ in eventos([("silencio", 300), ("fala", 600), ("silencio", 300), ("fala", 600), ("silencio", 700)])]
    assert ev == ["inicio", "fim"]


def test_ruido_de_fundo_mais_alto_nao_vira_fala():
    assert eventos([("silencio", 3000)], minimo_absoluto=300) == []
    pcm = sintetico([("silencio", 2000)], ruido=400)                     # ambiente barulhento
    assert all(e.tipo != "inicio" for e in DetectorDeFala().processar(pcm))
    ev = [e.tipo for e in DetectorDeFala().processar(sintetico([("silencio", 1500), ("fala", 800), ("silencio", 700)],
                                                               ruido=400))]
    assert ev == ["inicio", "fim"]                                         # e a fala por cima do ruído continua valendo


def test_teto_de_duracao():
    assert "teto" in [t for t, _ in eventos([("fala", 3000)], maximo_ms=1000)]


def test_escuta_exige_autorizacao_de_uma_fala_com_prazo():
    rec = ReconhecedorFalso()
    esc = Escuta(rec)
    fonte = FonteSintetica(sintetico([("silencio", 300), ("fala", 800), ("silencio", 700)]))
    a = esc.autorizar(agora=0)
    r = esc.ouvir_uma_vez(a, fonte, agora=1)
    assert r["desfecho"] == "transcrito" and r["texto"] == "cria tarefa revisar slides" and "audio" not in r
    assert esc.ouvir_uma_vez(a, fonte, agora=2)["motivo"] == "sem_autorizacao_vigente"       # não reutiliza
    vencida = esc.autorizar(agora=0)
    assert esc.ouvir_uma_vez(vencida, fonte, agora=100)["motivo"] == "sem_autorizacao_vigente"


def test_para_depois_de_uma_fala_nao_continua_ouvindo():
    consumidos = []

    class Fonte(FonteSintetica):
        def pedacos(self):
            for p in super().pedacos():
                consumidos.append(len(p))
                yield p
    pcm = sintetico([("silencio", 200), ("fala", 600), ("silencio", 700), ("fala", 3000)])
    esc = Escuta(ReconhecedorFalso())
    r = esc.ouvir_uma_vez(esc.autorizar(0), Fonte(pcm), agora=1)
    assert r["desfecho"] == "transcrito" and sum(consumidos) < len(pcm)


@pytest.mark.parametrize("trechos, desfecho", [([("silencio", 1000)], "sem_fala"),
                                               ([("silencio", 200), ("fala", 900)], "incompleto")])
def test_sem_fala_ou_incompleta_nao_transcreve(trechos, desfecho):
    rec = ReconhecedorFalso()
    esc = Escuta(rec)
    assert esc.ouvir_uma_vez(esc.autorizar(0), FonteSintetica(sintetico(trechos)), agora=1)["desfecho"] == desfecho
    assert rec.recebido is None


def test_falha_do_reconhecedor_nao_inventa_texto():
    esc = Escuta(ReconhecedorFalso(falhar=True))
    r = esc.ouvir_uma_vez(esc.autorizar(0), FonteSintetica(sintetico([("fala", 600), ("silencio", 700)])), agora=1)
    assert r["desfecho"] == "falhou" and "texto" not in r


def test_cancelar_no_meio():
    cancelar = threading.Event()
    cancelar.set()
    esc = Escuta(ReconhecedorFalso())
    r = esc.ouvir_uma_vez(esc.autorizar(0), FonteSintetica(sintetico([("fala", 2000)])), agora=1, cancelar=cancelar)
    assert r["desfecho"] == "cancelado"


def test_barge_in_a_fala_do_usuario_interrompe_a_athena():
    repr_ = ReprodutorSimulado(segurar=True)
    voz = Voz(SintetizadorSimulado(), repr_)
    voz.novo_turno("s", "t")
    voz.falar("s", "t", ["Uma resposta longa."])
    th = threading.Thread(target=voz.processar_proximo)
    th.start()
    assert repr_.tocando.wait(2)
    esc = Escuta(ReconhecedorFalso(), voz=voz)
    try:
        esc.ouvir_uma_vez(esc.autorizar(0), FonteSintetica(sintetico([("fala", 600), ("silencio", 700)])), agora=1)
        th.join(2)
        assert voz.estado.motivo == "usuario_falou" and repr_.concluidos == []
    finally:
        repr_.liberar.set()                                 # nunca deixa a thread de teste presa (travaria a suíte)
        th.join(2)


# ── revisão do Codex (F11) ──
def test_prazo_vale_durante_a_escuta_mesmo_com_fonte_silenciosa_infinita(monkeypatch):
    class Infinita:
        taxa = 16000

        def pedacos(self):
            while True:
                yield b"\x00\x00" * 1600
    relogio = iter(range(0, 10_000))
    monkeypatch.setattr(audicao.time, "monotonic", lambda: next(relogio))
    esc = Escuta(ReconhecedorFalso(), validade_s=20)
    assert esc.ouvir_uma_vez(esc.autorizar(0), Infinita(), agora=0)["desfecho"] == "expirado"


def test_uma_fala_so_mesmo_com_duas_falas_no_mesmo_pedaco():
    rec = ReconhecedorFalso()
    pcm = sintetico([("silencio", 200), ("fala", 600), ("silencio", 700), ("fala", 2000)])
    esc = Escuta(rec)
    assert esc.ouvir_uma_vez(esc.autorizar(0), FonteSintetica(pcm, pedaco_ms=10_000), agora=1)["desfecho"] == "transcrito"
    assert rec.recebido < 1.5                               # só a 1ª fala (~0,6 s + rabicho), não as duas


def test_teto_conta_o_tempo_total_com_pausas_curtas():
    trechos = [("fala", 300), ("silencio", 300)] * 10       # pausas sempre abaixo do rabicho
    assert "teto" in [e.tipo for e in DetectorDeFala(maximo_ms=2000).processar(sintetico(trechos))]


def test_pedacos_menores_que_um_quadro_nao_perdem_amostras():
    pcm = sintetico([("silencio", 300), ("fala", 800), ("silencio", 700)])
    d = DetectorDeFala()
    ev = [e.tipo for k in range(0, len(pcm), 320) for e in d.processar(pcm[k:k + 320])]   # 10 ms por pedaço
    assert ev == ["inicio", "fim"]


def test_modulo_nao_abre_microfone_nem_rede():
    fonte = Path(audicao.__file__).read_text(encoding="utf-8")
    for proibido in ("sounddevice", "pyaudio", "winmm", "waveIn", "mediaDevices", "getUserMedia", "socket", "httpx",
                     "open(", "wave.open", "write"):
        assert proibido not in fonte, proibido
