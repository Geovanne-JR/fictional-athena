"""
Audição (STT) — CONTRATO e prova de conceito EXPERIMENTAL (F-ADR-015). Sem microfone: este módulo não abre nenhum
dispositivo; o áudio entra só por `FonteDeAudio` explícita (nos testes, sinais SINTÉTICOS). Sem escuta permanente,
sem gravação ambiental, sem palavra de ativação: cada escuta exige uma autorização de UMA fala, com prazo.

- `Reconhecedor` (protocolo): `transcrever(audio, idioma, cancelar) -> Transcricao` — agnóstico ao motor (Whisper via
  faster-whisper/whisper.cpp ou outro, só depois do benchmark autorizado).
- `DetectorDeFala`: VAD por energia com piso de ruído ADAPTATIVO (fallback simples; um VAD neural, como o Silero, entra
  pelo mesmo contrato), com duração mínima (ignora cliques), "rabicho" de silêncio para o fim e teto de duração.
- `Escuta`: autorização de uma fala → detecta início/fim → interrompe a VOZ da Athena se ela estiver falando ("barge-in")
  → transcreve → DESCARTA o áudio bruto → devolve só o texto, que segue o MESMO caminho do texto digitado (Privacy Core).
"""
from __future__ import annotations

import array
import math
import secrets
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Iterator, Protocol

from .voz import Audio

QUADRO_MS = 20


@dataclass(frozen=True)
class Transcricao:
    texto: str
    idioma: str = "pt"
    confianca: float | None = None          # None = o motor não informa (nunca inventada)


class Reconhecedor(Protocol):
    nome: str

    def transcrever(self, audio: Audio, idioma: str, cancelar: threading.Event) -> Transcricao: ...


class FonteDeAudio(Protocol):
    """Pedaços PCM16 mono. Só implementações explícitas (fixture/arquivo autorizado). NÃO há fonte de microfone aqui."""
    taxa: int

    def pedacos(self) -> Iterator[bytes]: ...


@dataclass(frozen=True)
class EventoDeFala:
    tipo: str          # inicio | fim | descartado (curto demais) | teto (duração máxima)
    em_ms: int


@dataclass
class DetectorDeFala:
    taxa: int = 16000
    fator: float = 3.0              # fala = energia > piso de ruído × fator
    minimo_absoluto: float = 300.0  # e acima deste RMS (silêncio digital não vira fala)
    inicio_ms: int = 100            # fala precisa durar isto para valer (cliques são ignorados)
    rabicho_ms: int = 500           # silêncio contínuo que encerra a fala
    maximo_ms: int = 15_000         # teto de uma fala
    piso: float = 100.0
    # Janela inicial que só APRENDE o ruído (opcional; padrão desligado): se a fala começar no 1º instante, ela seria
    # aprendida como ruído. Ruído alto e ESTACIONÁRIO ainda pode virar falso início no detector por energia: antes de
    # usar barge-in com áudio real, validar um VAD neural (Silero) no benchmark — revisão Codex F11.
    calibracao_ms: int = 0
    _em_fala: bool = False
    _pronta: bool = False           # fala completa aguardando `retirar_fala` (o silêncio depois não a descarta)
    _fala_ms: int = 0
    _silencio_ms: int = 0
    _t_ms: int = 0
    _captura_ms: int = 0            # tempo TOTAL desde o início da fala (fala + pausas): o teto vale para ele
    _amostras_fala: array.array = field(default_factory=lambda: array.array("h"))
    _resto: array.array = field(default_factory=lambda: array.array("h"))   # sobra entre pedaços

    def _rms(self, quadro: array.array) -> float:
        return math.sqrt(sum(x * x for x in quadro) / len(quadro)) if quadro else 0.0

    def processar(self, pcm: bytes) -> list[EventoDeFala]:
        eventos = []
        if self._pronta:
            return eventos                                    # 1ª fala CONGELADA: nada depois dela entra (Codex)
        novas = array.array("h")
        novas.frombytes(pcm[: len(pcm) // 2 * 2])
        if sys.byteorder != "little":
            novas.byteswap()
        amostras = self._resto + novas
        n = self.taxa * QUADRO_MS // 1000
        usado = 0
        for k in range(0, len(amostras) - n + 1, n):
            usado = k + n
            quadro = amostras[k:k + n]
            rms = self._rms(quadro)
            self._t_ms += QUADRO_MS
            if self._t_ms <= self.calibracao_ms:              # calibração: aprende o ruído, não decide fala
                self.piso = rms if self._t_ms == QUADRO_MS else 0.8 * self.piso + 0.2 * rms
                continue
            fala = rms > max(self.piso * self.fator, self.minimo_absoluto)
            if not fala and not self._em_fala:
                self.piso = 0.95 * self.piso + 0.05 * rms          # o piso aprende o ruído do ambiente
            if fala:
                self._fala_ms += QUADRO_MS
                self._silencio_ms = 0
                self._amostras_fala.extend(quadro)
                if not self._em_fala and self._fala_ms >= self.inicio_ms:
                    self._em_fala = True
                    self._captura_ms = self._fala_ms
                    eventos.append(EventoDeFala("inicio", self._t_ms - self._fala_ms))
            else:
                if self._em_fala:
                    self._amostras_fala.extend(quadro)
                    self._silencio_ms += QUADRO_MS
                    if self._silencio_ms >= self.rabicho_ms:
                        eventos.append(EventoDeFala("fim", self._t_ms))
                        self._em_fala, self._fala_ms, self._pronta = False, 0, True
                        break
                elif self._fala_ms and not self._pronta:
                    eventos.append(EventoDeFala("descartado", self._t_ms))
                    self._fala_ms = 0
                    self._amostras_fala = array.array("h")
            if self._em_fala:
                self._captura_ms += QUADRO_MS if not fala else 0
                if fala:
                    self._captura_ms += QUADRO_MS
                if self._captura_ms >= self.maximo_ms:
                    eventos.append(EventoDeFala("teto", self._t_ms))
                    self._em_fala, self._fala_ms, self._pronta = False, 0, True
                    break
        self._resto = array.array("h") if self._pronta else amostras[usado:]
        return eventos

    def retirar_fala(self) -> Audio:
        """Entrega o áudio da fala e o APAGA do detector (o bruto não fica guardado)."""
        amostras, self._amostras_fala = self._amostras_fala, array.array("h")
        self._fala_ms = self._silencio_ms = self._captura_ms = 0
        self._pronta = False
        self._resto = array.array("h")
        if sys.byteorder != "little":
            amostras.byteswap()
        return Audio(amostras.tobytes(), self.taxa)


@dataclass(frozen=True)
class AutorizacaoDeEscuta:
    id: str
    expira: float


class Escuta:
    """UMA fala por autorização explícita (botão "falar", por exemplo). Nada contínuo, nada guardado."""

    def __init__(self, reconhecedor: Reconhecedor, *, voz=None, detector_fabrica=DetectorDeFala,
                 validade_s: float = 15.0) -> None:
        self.reconhecedor, self.voz = reconhecedor, voz
        self._fabrica, self._validade = detector_fabrica, validade_s
        self._ativas: dict[str, AutorizacaoDeEscuta] = {}
        self._trava = threading.Lock()

    def autorizar(self, agora: float) -> AutorizacaoDeEscuta:
        a = AutorizacaoDeEscuta(secrets.token_hex(8), agora + self._validade)
        with self._trava:
            self._ativas[a.id] = a
        return a

    def ouvir_uma_vez(self, autorizacao: AutorizacaoDeEscuta, fonte: FonteDeAudio, agora: float,
                      cancelar: threading.Event | None = None) -> dict:
        """Consome a autorização (não reutilizável). Devolve {"desfecho", "texto"?, "eventos"} sem áudio."""
        with self._trava:
            vigente = self._ativas.pop(autorizacao.id, None)
        if vigente is None or agora >= vigente.expira:
            return {"desfecho": "recusado", "motivo": "sem_autorizacao_vigente", "eventos": []}
        cancelar = cancelar or threading.Event()
        limite = time.monotonic() + max(0.0, vigente.expira - agora)   # o PRAZO vale durante a escuta (Codex)
        detector = self._fabrica(taxa=fonte.taxa)
        eventos: list[EventoDeFala] = []
        terminou = False
        try:
            for pedaco in fonte.pedacos():
                if cancelar.is_set():
                    return {"desfecho": "cancelado", "eventos": [e.tipo for e in eventos]}
                if time.monotonic() >= limite:
                    return {"desfecho": "expirado", "eventos": [e.tipo for e in eventos]}
                for e in detector.processar(pedaco):
                    eventos.append(e)
                    if e.tipo == "inicio" and self.voz is not None:
                        visto = self.voz.estado            # barge-in: a fala do usuário vence, mas SÓ a fala vista
                        if visto.estado in ("sintetizando", "falando"):   # (Argos II ARG-29: atrasado não apaga
                            self.voz.interromper("usuario_falou", sessao=visto.sessao, turno=visto.turno)  # a seguinte)
                    if e.tipo in ("fim", "teto"):
                        terminou = True
                if terminou:
                    break
            if not terminou:
                return {"desfecho": "sem_fala" if not any(e.tipo == "inicio" for e in eventos) else "incompleto",
                        "eventos": [e.tipo for e in eventos]}
            if time.monotonic() >= limite or cancelar.is_set():   # revalida antes de transcrever
                return {"desfecho": "expirado" if not cancelar.is_set() else "cancelado",
                        "eventos": [e.tipo for e in eventos]}
            audio = detector.retirar_fala()
        finally:
            fechar = getattr(fonte, "fechar", None)
            if callable(fechar):
                fechar()
            if not terminou:
                detector.retirar_fala()                              # nada do bruto fica no detector
        if cancelar.is_set():                       # Argos ARG-17: fechar a fonte pode ter demorado; confere de novo
            return {"desfecho": "cancelado", "eventos": [e.tipo for e in eventos]}
        try:
            t = self.reconhecedor.transcrever(audio, "pt", cancelar)
        except Exception:  # noqa: BLE001 — falha do motor: nada inventado
            return {"desfecho": "falhou", "motivo": "reconhecedor", "eventos": [e.tipo for e in eventos]}
        finally:
            del audio                                                 # o bruto não é guardado
        if cancelar.is_set():                       # ARG-17: cancelada DURANTE a transcrição: o texto não é entregue
            return {"desfecho": "cancelado", "eventos": [e.tipo for e in eventos]}
        texto = t.texto.strip() if isinstance(t, Transcricao) and isinstance(t.texto, str) else ""
        if not texto:
            return {"desfecho": "sem_texto", "eventos": [e.tipo for e in eventos]}
        return {"desfecho": "transcrito", "texto": texto[:2000], "confianca": t.confianca,
                "eventos": [e.tipo for e in eventos]}


# ── sinais SINTÉTICOS para testes e demonstração (nenhuma gravação de pessoa) ──
def sintetico(trechos: list[tuple[str, int]], taxa: int = 16000, ruido: int = 60, semente: int = 7) -> bytes:
    """[("silencio"|"fala"|"clique", ms), ...] → PCM16. "fala" = tons modulados acima do ruído de fundo."""
    import random
    rng = random.Random(semente)
    saida = array.array("h")
    for tipo, ms in trechos:
        n = taxa * ms // 1000
        for i in range(n):
            base = rng.randint(-ruido, ruido)
            if tipo == "fala":
                base += int(4000 * math.sin(2 * math.pi * 220 * i / taxa) * (0.6 + 0.4 * math.sin(2 * math.pi * 4 * i / taxa)))
            elif tipo == "clique" and i < taxa * 30 // 1000:
                base += 6000
            saida.append(max(-32768, min(32767, base)))
    if sys.byteorder != "little":
        saida.byteswap()
    return saida.tobytes()


@dataclass
class FonteSintetica:
    pcm: bytes
    taxa: int = 16000
    pedaco_ms: int = 100

    def pedacos(self) -> Iterator[bytes]:
        passo = self.taxa * self.pedaco_ms // 1000 * 2
        for k in range(0, len(self.pcm), passo):
            yield self.pcm[k:k + passo]
