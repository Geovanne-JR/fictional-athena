"""
F05 (EXPERIMENTAL) — Athena Expressive Voice: controle de fala agnóstico ao sintetizador (F-ADR-008).

Nenhum motor de síntese foi escolhido (Kokoro × Qwen3-TTS aguardam o benchmark autorizado): aqui só existem
o contrato, o controle e implementações sem modelo (`SintetizadorSimulado` para testes, `SintetizadorDeTons`
para ouvir o fluxo com bipes). Não lê microfone, não abre rede, não chama o modelo.

Invariantes (testados em tests/test_voz*.py):
- V1 conteúdo: a voz só fala `texto` com canal "resposta" (já sanitizado e conferido pela `RetencaoDaRodada`)
  e do turno ATUAL (mensagem sem `turno` não é falada); `preparar_fala` só REMOVE (markdown, links, [n],
  código) e acrescenta apenas frases fixas do sistema. O `AdaptadorDeFala` é alimentado SÓ pelo serviço com os
  eventos do núcleo — nunca por mensagens vindas do cliente.
- V2 rodapé/memória: rodapé de fontes nunca é falado; turno de memória ou resposta derivada de fatos fala só
  uma frase fixa (os valores ficam na tela, não no alto-falante). Canal desconhecido: silêncio.
- V3 turno: tudo pertence a (sessão, turno, geração). Novo turno, interrupção, silêncio, desconexão e
  encerramento invalidam a geração: fila vazia, síntese em curso descartada ao terminar, reprodução parada.
- V4 integridade: um consumidor por vez; trechos tocam em ordem; se um falha (síntese, áudio inválido,
  reprodução) o RESTO do turno é descartado (pular uma frase do meio pode inverter o sentido). Fala acima do
  limite (do TURNO inteiro) é recusada inteira, e a recusa não é apagada por um "concluída" posterior.
- V5 limites: fila e caracteres limitados; áudio validado (taxa, tamanho, duração) antes de tocar; volume em [0, 1].
- V6 estado honesto: "falando" só depois que o reprodutor confirma o início; os avisos de estado saem em
  ORDEM, por uma thread própria (observador lento não atrasa a parada nem recebe estado velho depois do novo);
  a interrupção não alega ter retirado o que já tocou.
"""
from __future__ import annotations

import array
import math
import os
import re
import secrets
import shutil
import sys
import tempfile
import threading
import wave
from collections import deque
from dataclasses import asdict, dataclass, replace
from typing import Callable, Protocol, Sequence

from .presenca import DESFECHOS_FALA, FALAS, _escopo  # noqa: F401 — DESFECHOS_FALA: vocabulário comum

ESTADOS_VOZ = FALAS             # um só vocabulário com a projeção
ESTILOS = ("neutro", "alerta")
VOLUME_PADRAO = 0.8
TAXA_MIN, TAXA_MAX = 8000, 48000
MAX_DURACAO_TRECHO_S = 30.0
MAX_TRECHOS_TURNO = 24
MAX_CARACTERES_TURNO = 2400
MAX_TRECHOS_FALA = 12          # uma resposta (evento) acima disso não é falada: vai a frase fixa
MAX_CARACTERES_FALA = 1200
MAX_CARACTERES_TRECHO = 260

# F07: nenhuma frase fixa ALEGA que algo apareceu na tela — a voz não tem confirmação de exibição (só o cliente
# que desenha saberia). Elas dizem a regra ("vai só por escrito"), não um fato de entrega.
FRASE_NA_TELA = "Essa resposta vai só por escrito."
FRASE_LONGA = "A resposta é longa; vai só por escrito."
FRASE_ERRO = "Deu um problema aqui do meu lado."
FRASE_CODIGO = "O código vai só por escrito."
CANAIS_FALAVEIS = frozenset({"resposta"})
CANAIS_SO_NA_TELA = frozenset({"memoria", "resposta_memoria"})


# ── contrato ─────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Audio:
    amostras: bytes          # PCM 16 bits, mono, little-endian
    taxa: int
    rotulo: str = ""         # diagnóstico dos simulados; nunca é falado nem publicado

    @property
    def duracao_s(self) -> float:
        return len(self.amostras) / 2 / self.taxa if isinstance(self.taxa, int) and self.taxa > 0 else 0.0


class Sintetizador(Protocol):
    nome: str

    def sintetizar(self, texto: str, estilo: str, cancelar: threading.Event) -> Audio:
        """Bloqueante. Pode (deve, se o motor permitir) desistir cedo quando `cancelar` estiver marcado."""


class Reprodutor(Protocol):
    def tocar(self, audio: Audio, volume: float, cancelar: threading.Event,
              ao_iniciar: Callable[[], None]) -> bool:
        """Bloqueante. Não começa se `cancelar` já estiver marcado; chama `ao_iniciar` (rápido, não bloqueia)
        quando o som começou; para assim que `cancelar` for marcado. True = tocou até o fim; False = parou antes."""


@dataclass(frozen=True)
class EstadoVoz:
    estado: str = "ociosa"     # ociosa | sintetizando | falando | mudo
    sessao: str = ""
    turno: str = ""
    trecho: int = -1           # ordem do trecho em síntese/reprodução (-1: nenhum)
    na_fila: int = 0
    volume: float = VOLUME_PADRAO
    desfecho: str = ""         # da fala do turno: "" | concluida | cancelada | falhou | recusada
    motivo: str = ""           # código fixo (nunca texto da conversa)
    revisao: int = 0           # monotônica POR instância: consumidor descarta revisão menor/igual à já vista
    instancia: str = ""        # identifica a instância da voz (revisões não se comparam entre instâncias)

    def para_json(self) -> dict:
        return asdict(self)

    def mensagem(self) -> dict:
        """Mensagem do canal para a projeção de presença (`Projecao.aplicar`)."""
        return {"tipo": "voz", "dado": self.para_json()}


@dataclass(frozen=True)
class _Trecho:
    sessao: str
    turno: str
    ordem: int
    texto: str
    estilo: str


def _problema_do_audio(audio: object) -> str:
    if not isinstance(audio, Audio) or not isinstance(audio.amostras, (bytes, bytearray)):
        return "audio_invalido"
    if not isinstance(audio.taxa, int) or isinstance(audio.taxa, bool) or not TAXA_MIN <= audio.taxa <= TAXA_MAX:
        return "audio_invalido"
    if not audio.amostras or len(audio.amostras) % 2 or audio.duracao_s > MAX_DURACAO_TRECHO_S:
        return "audio_invalido"
    return ""


# ── controle ─────────────────────────────────────────────────────────────────
class Voz:
    """Fila limitada + um trabalhador (um consumidor por vez). Cada mudança de estado entra, ainda sob a trava,
    numa fila de avisos entregue em ordem por uma thread própria (o observador nunca roda nas threads de fala)."""

    def __init__(self, sintetizador: Sintetizador, reprodutor: Reprodutor, *,
                 observador: Callable[[EstadoVoz], None] | None = None, volume: float = VOLUME_PADRAO,
                 max_trechos: int = MAX_TRECHOS_TURNO, max_caracteres: int = MAX_CARACTERES_TURNO) -> None:
        self._sint, self._repr, self._observador = sintetizador, reprodutor, observador
        self._max_trechos, self._max_caracteres = max_trechos, max_caracteres
        self._cond = threading.Condition()
        self._consumidor = threading.Lock()
        self._fila: deque[_Trecho] = deque()
        self._geracao = 0
        self._cancelar = threading.Event()
        self._fechado = False            # V4: o resto deste turno não toca
        self._recusada = False           # V4: houve recusa neste turno (não vira "concluida")
        self._ordem = 0                  # trechos ADMITIDOS no turno (o limite conta o turno inteiro)
        self._caracteres = 0
        self._idents: set = set()
        self._mudo = False
        self._ativo = False              # algo deste turno está em síntese/reprodução
        self._encerrada = False
        self._thread: threading.Thread | None = None
        self._fechou_reprodutor = False
        self._reprodutor_ok = False                 # Argos II ARG-30: o fechamento do reprodutor deu certo?
        # avisos
        self._avisos_cond = threading.Condition()
        self._avisos: deque[EstadoVoz] = deque()
        self._entregando = False
        self._fim_avisos = False
        self._entregador: threading.Thread | None = None
        self._estado = EstadoVoz(volume=_volume_valido(volume, VOLUME_PADRAO), instancia=secrets.token_hex(4))

    # leitura
    @property
    def estado(self) -> EstadoVoz:
        with self._cond:
            return self._estado

    # estado: SEMPRE sob self._cond; o aviso entra na fila na mesma ordem das revisões
    def _mudar(self, **campos) -> EstadoVoz:
        self._estado = replace(self._estado, revisao=self._estado.revisao + 1, **campos)
        if self._observador is not None:
            with self._avisos_cond:
                self._avisos.append(self._estado)
                if self._entregador is None and not self._fim_avisos:
                    self._entregador = threading.Thread(target=self._entregar, name="athena-voz-avisos", daemon=True)
                    self._entregador.start()
                self._avisos_cond.notify_all()
        return self._estado

    def _entregar(self) -> None:
        while True:
            with self._avisos_cond:
                while not self._avisos and not self._fim_avisos:
                    self._avisos_cond.wait()
                if not self._avisos:
                    self._avisos_cond.notify_all()
                    return
                est = self._avisos.popleft()
                self._entregando = True
            try:
                self._observador(est)
            except Exception:  # noqa: BLE001 — observador quebrado não derruba a fala
                pass
            finally:
                with self._avisos_cond:
                    self._entregando = False
                    self._avisos_cond.notify_all()

    def sincronizar_avisos(self, espera_s: float = 2.0) -> bool:
        """Espera os avisos pendentes serem entregues (testes e demonstração). Dentro do observador: True."""
        if threading.current_thread() is self._entregador:
            return True
        with self._avisos_cond:
            return self._avisos_cond.wait_for(lambda: not self._avisos and not self._entregando, espera_s)

    def _invalidar(self, motivo: str, fechar: bool) -> EstadoVoz:
        havia = self._ativo or bool(self._fila)
        self._geracao += 1
        self._cancelar.set()                       # para a reprodução/síntese da geração velha
        self._cancelar = threading.Event()
        self._fila.clear()
        self._ativo = False
        if fechar:
            self._fechado = True
        return self._mudar(estado="mudo" if self._mudo else "ociosa", trecho=-1, na_fila=0,
                           desfecho="cancelada" if havia else self._estado.desfecho,
                           motivo=motivo if havia else self._estado.motivo)

    # comandos
    def novo_turno(self, sessao: str, turno: str) -> None:
        with self._cond:
            if (sessao, turno) == (self._estado.sessao, self._estado.turno) or self._encerrada:
                return
            self._invalidar("novo_turno", fechar=False)
            self._fechado, self._recusada, self._ordem, self._caracteres, self._idents = False, False, 0, 0, set()
            self._mudar(sessao=sessao, turno=turno, desfecho="", motivo="")

    def falar(self, sessao: str, turno: str, trechos: Sequence[str], estilo: str = "neutro",
              ident: object = None) -> str:
        """API INTERNA (o adaptador): enfileira UMA fala aprovada por inteiro ou nada. "" = aceita; senão o código."""
        textos = [t for t in trechos if isinstance(t, str) and t.strip()]
        with self._cond:
            if self._encerrada:
                return "encerrada"
            if self._mudo:
                return "mudo"
            if (sessao, turno) != (self._estado.sessao, self._estado.turno):
                return "obsoleta"
            if ident is not None and ident in self._idents:
                return "duplicada"
            if self._fechado:
                return "turno_encerrado"
            if not textos:
                return "vazia"
            caracteres = sum(len(t) for t in textos)
            if (self._ordem + len(textos) > self._max_trechos or self._caracteres + caracteres > self._max_caracteres
                    or any(len(t) > MAX_CARACTERES_TRECHO for t in textos)):
                self._fechado = self._recusada = True   # V4: nada depois desta fala, para não pular um pedaço
                self._mudar(desfecho="recusada", motivo="limite_excedido")
                return "limite_excedido"
            if ident is not None:
                self._idents.add(ident)
            estilo = estilo if estilo in ESTILOS else "neutro"
            for t in textos:
                self._fila.append(_Trecho(sessao, turno, self._ordem, t, estilo))
                self._ordem += 1
            self._caracteres += caracteres
            self._mudar(na_fila=len(self._fila))
            self._cond.notify_all()
        return ""

    def interromper(self, motivo: str = "interrompida", *, sessao: str | None = None, turno: str | None = None) -> bool:
        """Parar agora: o resto deste turno não será falado (o próximo turno fala normalmente).
        Argos II ARG-29: com `sessao`/`turno`, só interrompe se a fala ATUAL ainda é a observada (comparação e
        invalidação sob a mesma trava): um barge-in atrasado não apaga a fala do turno seguinte."""
        with self._cond:
            if (sessao is not None and sessao != self._estado.sessao) or (turno is not None and turno != self._estado.turno):
                return False
            self._invalidar(motivo, fechar=True)
            return True

    def silenciar(self, mudo: bool) -> None:
        with self._cond:
            if bool(mudo) == self._mudo:
                return
            self._mudo = bool(mudo)
            if self._mudo:
                self._invalidar("silencio", fechar=True)
            else:
                self._mudar(estado="ociosa")

    def definir_volume(self, volume: float) -> float:
        with self._cond:
            return self._mudar(volume=_volume_valido(volume, self._estado.volume)).volume

    # trabalhador
    def processar_proximo(self) -> bool:
        """Sintetiza e toca UM trecho. False se a fila estava vazia. Um consumidor por vez (V4)."""
        with self._consumidor:
            return self._processar()

    def _processar(self) -> bool:
        with self._cond:
            if not self._fila:
                return False
            t = self._fila.popleft()
            geracao, cancelar = self._geracao, self._cancelar
            self._ativo = True
            self._mudar(estado="sintetizando", trecho=t.ordem, na_fila=len(self._fila), desfecho="", motivo="")
        try:
            audio = self._sint.sintetizar(t.texto, t.estilo, cancelar)
            problema = _problema_do_audio(audio)
        except Exception:  # noqa: BLE001 — a mensagem pode carregar texto; só o código sai
            audio, problema = None, "falha_sintese"
        if problema:
            self._falhou(geracao, problema)
            return True
        with self._cond:
            if geracao != self._geracao:
                return True                         # obsoleto: descartado sem tocar
            volume = self._estado.volume

        def ao_iniciar() -> None:                   # só enfileira o aviso: não bloqueia a reprodução
            with self._cond:
                if geracao == self._geracao:
                    self._mudar(estado="falando")

        try:
            completo = self._repr.tocar(audio, volume, cancelar, ao_iniciar)
        except Exception:  # noqa: BLE001
            self._falhou(geracao, "falha_reproducao")
            return True
        if not completo:
            self._falhou(geracao, "falha_reproducao")   # parou sem ninguém pedir (se pediram, a geração mudou)
            return True
        with self._cond:
            if geracao == self._geracao and not self._fila:
                self._ativo = False
                if self._recusada:
                    self._mudar(estado="mudo" if self._mudo else "ociosa", trecho=-1, na_fila=0,
                                desfecho="recusada", motivo="limite_excedido")
                else:
                    self._mudar(estado="ociosa", trecho=-1, na_fila=0, desfecho="concluida", motivo="")
        return True

    def _falhou(self, geracao: int, motivo: str) -> None:
        with self._cond:
            if geracao != self._geracao:
                return
            self._geracao += 1                      # V4: o resto do turno é descartado
            self._cancelar.set()
            self._cancelar = threading.Event()
            self._fila.clear()
            self._fechado, self._ativo = True, False
            self._mudar(estado="mudo" if self._mudo else "ociosa", trecho=-1, na_fila=0,
                        desfecho="falhou", motivo=motivo)

    def iniciar(self) -> None:
        with self._cond:
            if self._thread is not None or self._encerrada:
                return
            self._thread = threading.Thread(target=self._laco, name="athena-voz", daemon=True)
            self._thread.start()

    def _laco(self) -> None:
        try:
            while True:
                with self._cond:
                    while not self._fila and not self._encerrada:
                        self._cond.wait()
                    if self._encerrada:
                        return
                self.processar_proximo()
        finally:
            self._fechar_reprodutor()               # a limpeza é do trabalhador (nunca com ele ainda tocando)

    def _fechar_reprodutor(self) -> None:
        with self._cond:
            if self._fechou_reprodutor:
                return
            self._fechou_reprodutor = True
        fechar = getattr(self._repr, "fechar", None)
        ok = True
        if callable(fechar):
            try:
                fechar()
            except Exception:  # noqa: BLE001
                ok = False
        with self._cond:
            self._reprodutor_ok = ok

    def encerrar(self, espera_s: float = 2.0) -> bool:
        """Para tudo. True = trabalhador terminou e o reprodutor foi fechado; False = o trabalhador ainda está
        preso (ex.: síntese que não respeita o cancelamento) e fechará o reprodutor quando sair."""
        # Argos II ARG-30: chamadas repetidas consultam o MESMO estado de conclusão (antes, a 2ª dizia True com o
        # trabalhador ainda vivo); "limpo" exige também que o reprodutor tenha fechado sem erro.
        with self._cond:
            if not self._encerrada:
                self._invalidar("encerrada", fechar=True)
                self._encerrada = True
                self._cond.notify_all()
            thread = self._thread
        if thread is None:
            self._fechar_reprodutor()
            limpo = True
        elif thread is not threading.current_thread():
            thread.join(espera_s)
            limpo = not thread.is_alive()
        else:
            limpo = False                           # chamado de dentro do trabalhador: ele fecha ao sair
        with self._cond:
            limpo = limpo and self._fechou_reprodutor and self._reprodutor_ok
        with self._avisos_cond:
            self._fim_avisos = True                 # o entregador esvazia o que falta e sai
            self._avisos_cond.notify_all()
        return limpo


def _volume_valido(volume: object, atual: float) -> float:
    if isinstance(volume, bool) or not isinstance(volume, (int, float)) or not math.isfinite(volume):
        return atual
    return min(1.0, max(0.0, float(volume)))


# ── texto → trechos falados (só remove; nunca reescreve) ─────────────────────
_BLOCO_CODIGO = re.compile(r"```.*?(?:```|\Z)", re.S)
_CODIGO_CURTO = re.compile(r"`([^`\n]{1,40})`")
_CODIGO_LONGO = re.compile(r"`[^`\n]*`")
_URL_FALA = re.compile(r"(?:https?://|www\.)\S+", re.I)
_REF = re.compile(r"\s*\[\d{1,3}(?:\s*,\s*\d{1,3})*\]")
_MARCADOR_LINHA = re.compile(r"^\s*(?:[-•*+>]|#{1,6}|\d{1,3}[.)])\s+", re.M)
_ENFASE = re.compile(r"[*_~]{1,3}(?=\S)|(?<=\S)[*_~]{1,3}")
_FIM_FALA = re.compile(r"(?<=[.!?…])[\"')\]]*\s+|\n+")
_TEM_PALAVRA = re.compile(r"[0-9A-Za-zÀ-ÿ]")


def preparar_fala(texto: object) -> list[str]:
    """Texto aprovado → trechos para a voz. Remove código, links, marcas de citação e de formatação; divide em
    frases (e frases longas em pedaços nas pausas). Só acrescenta a frase fixa do código. Nunca trunca: um
    pedaço sem pausa maior que o limite sai inteiro e quem fala recusa (frase fixa)."""
    if not isinstance(texto, str) or not texto.strip():
        return []
    t = _BLOCO_CODIGO.sub(f"\n{FRASE_CODIGO}\n", texto)
    t = _CODIGO_CURTO.sub(lambda m: m.group(1), t)
    t = _CODIGO_LONGO.sub("", t)
    t = _URL_FALA.sub("", t)
    t = _REF.sub("", t)
    t = _MARCADOR_LINHA.sub("", t)
    t = _ENFASE.sub("", t)
    trechos: list[str] = []
    for frase in _FIM_FALA.split(t):
        frase = " ".join(frase.split())
        if not _TEM_PALAVRA.search(frase):
            continue
        trechos.extend(_partir(frase))
    return trechos


def _partir(frase: str) -> list[str]:
    if len(frase) <= MAX_CARACTERES_TRECHO:
        return [frase]
    partes, atual = [], ""
    for pedaco in re.split(r"(?<=[,;:])\s+|\s+", frase):
        candidato = f"{atual} {pedaco}".strip()
        if len(candidato) > MAX_CARACTERES_TRECHO and atual:
            partes.append(atual)
            atual = pedaco
        else:
            atual = candidato
    if atual:
        partes.append(atual)
    return partes


# ── adaptador: mensagens do canal → voz (mais um cliente, como o HUD) ────────
class AdaptadorDeFala:
    """Consome as MESMAS mensagens que a `Projecao` (inicio, texto+canal, erro, fim, desconexao), vindas do
    serviço (nunca do cliente), e decide o que vai para a voz. Lista de permissão: só canal "resposta" DO TURNO
    ATUAL é falado; memória → frase fixa; o resto, silêncio."""

    def __init__(self, voz: Voz) -> None:
        self.voz = voz
        self._sessao = self._turno = ""
        self._ativo = False
        self._vistos: set[str] = set()
        self._seqs: set[int] = set()
        self._fixas: set[str] = set()

    def aplicar(self, msg: dict) -> None:
        if not isinstance(msg, dict):
            return
        tipo, dado = msg.get("tipo"), msg.get("dado")
        if tipo == "inicio":
            turno = str(dado.get("turno") or "") if isinstance(dado, dict) else ""
            if not turno or turno in self._vistos:
                return                                   # início repetido/atrasado não reabre nada
            self._vistos.add(turno)
            self._sessao, self._turno = str(dado.get("sessao") or ""), turno
            self._ativo, self._seqs, self._fixas = True, set(), set()
            self.voz.novo_turno(self._sessao, self._turno)
            return
        if tipo == "desconexao" or (tipo == "erro" and _escopo(msg) == "sessao"):
            self._ativo = False
            self.voz.interromper("desconexao")
            return
        if not self._ativo or msg.get("turno") != self._turno:
            return                                       # fora de turno, atrasada ou SEM turno: não fala
        seq = msg.get("seq")
        if isinstance(seq, int):
            if seq in self._seqs:
                return
            self._seqs.add(seq)
        if tipo == "texto" and isinstance(dado, str):
            canal = msg.get("canal") or ""
            if canal in CANAIS_FALAVEIS:
                self._falar_resposta(dado, seq)
            elif canal in CANAIS_SO_NA_TELA:
                self._frase_fixa(FRASE_NA_TELA)
            # rodapé, canal vazio ou desconhecido: só na tela (na dúvida, não fala)
        elif tipo == "erro":
            self._frase_fixa(FRASE_ERRO, "alerta")
        elif tipo == "fim":
            self._ativo = False                          # a fila já aceita segue tocando

    def _falar_resposta(self, texto: str, seq: object) -> None:
        trechos = preparar_fala(texto)
        if not trechos:
            return
        if (len(trechos) > MAX_TRECHOS_FALA or sum(len(t) for t in trechos) > MAX_CARACTERES_FALA
                or any(len(t) > MAX_CARACTERES_TRECHO for t in trechos)):
            self._frase_fixa(FRASE_LONGA)
            return
        self.voz.falar(self._sessao, self._turno, trechos, "neutro", ident=("resposta", seq))

    def _frase_fixa(self, frase: str, estilo: str = "neutro") -> None:
        if frase in self._fixas:
            return
        self._fixas.add(frase)
        self.voz.falar(self._sessao, self._turno, [frase], estilo, ident=("fixa", frase))


# ── implementações sem modelo ────────────────────────────────────────────────
class SintetizadorSimulado:
    """Testes: áudio silencioso proporcional ao texto. `falhar_com` (substrings) levanta erro; `bloqueio`
    segura a síntese até ser liberado (para testar cancelamento no meio); `invalido` devolve áudio ruim."""
    nome = "simulado"

    def __init__(self, taxa: int = 16000, falhar_com: Sequence[str] = (), bloqueio: threading.Event | None = None,
                 invalido: Sequence[str] = ()) -> None:
        self.taxa, self.falhar_com, self.bloqueio, self.invalido = taxa, tuple(falhar_com), bloqueio, tuple(invalido)
        self.chamadas: list[tuple[str, str]] = []
        self.em_sintese = threading.Event()

    def sintetizar(self, texto: str, estilo: str, cancelar: threading.Event) -> Audio:
        self.chamadas.append((texto, estilo))
        self.em_sintese.set()
        if self.bloqueio is not None:
            self.bloqueio.wait(5)
        if any(s in texto for s in self.falhar_com):
            raise RuntimeError("falha simulada")
        if any(s in texto for s in self.invalido):
            return Audio(b"\x00", 1, rotulo=texto)
        amostras = max(1, int(self.taxa * 0.01 * len(texto)))
        return Audio(b"\x00\x00" * amostras, self.taxa, rotulo=texto)


class ReprodutorSimulado:
    """Testes: registra o que tocou. Com `segurar=True`, cada `tocar` espera `liberar` (ou o cancelamento)."""

    def __init__(self, segurar: bool = False, falhar_com: Sequence[str] = (), parar_sozinho: Sequence[str] = ()) -> None:
        self.segurar, self.falhar_com, self.parar_sozinho = segurar, tuple(falhar_com), tuple(parar_sozinho)
        self.liberar = threading.Event()
        self.tocando = threading.Event()
        self.iniciados: list[str] = []
        self.concluidos: list[str] = []
        self.volumes: list[float] = []

    def tocar(self, audio: Audio, volume: float, cancelar: threading.Event, ao_iniciar: Callable[[], None]) -> bool:
        if cancelar.is_set():
            return False
        if any(s in audio.rotulo for s in self.falhar_com):
            raise OSError("dispositivo simulado falhou")
        self.iniciados.append(audio.rotulo)
        self.volumes.append(volume)
        ao_iniciar()
        self.tocando.set()
        if any(s in audio.rotulo for s in self.parar_sozinho):
            return False
        if self.segurar:
            while not cancelar.is_set() and not self.liberar.is_set():
                cancelar.wait(0.01)
            self.liberar.clear()
            if cancelar.is_set():
                return False
        self.concluidos.append(audio.rotulo)
        return True


class SintetizadorDeTons:
    """Demonstração audível SEM modelo: um bipe por palavra (altura pela quantidade de vogais), pausa entre
    palavras; estilo "alerta" mais agudo. Não é voz: serve para ouvir fila, interrupção e volume."""
    nome = "tons"

    def __init__(self, taxa: int = 22050) -> None:
        self.taxa = taxa

    def sintetizar(self, texto: str, estilo: str, cancelar: threading.Event) -> Audio:
        base = 520.0 if estilo == "alerta" else 330.0
        amostras = array.array("h")
        for palavra in texto.split()[:80]:
            if cancelar.is_set():
                break
            vogais = sum(c in "aeiouáéíóúâêôãõà" for c in palavra.lower())
            amostras.extend(_tom(base * (1 + 0.06 * (vogais % 5)), 0.07 + 0.025 * min(vogais, 4), self.taxa))
            amostras.extend(array.array("h", [0]) * int(self.taxa * 0.045))
        amostras.extend(array.array("h", [0]) * int(self.taxa * 0.12))
        if sys.byteorder != "little":
            amostras.byteswap()
        return Audio(amostras.tobytes(), self.taxa)


def _tom(freq: float, dur: float, taxa: int) -> array.array:
    n = int(taxa * dur)
    rampa = max(1, int(taxa * 0.008))
    saida = array.array("h")
    for i in range(n):
        env = min(1.0, i / rampa, (n - i) / rampa)
        saida.append(int(9000 * env * math.sin(2 * math.pi * freq * i / taxa)))
    return saida


def aplicar_volume(audio: Audio, volume: float) -> bytes:
    amostras = array.array("h")
    amostras.frombytes(bytes(audio.amostras))
    if sys.byteorder != "little":
        amostras.byteswap()
    v = _volume_valido(volume, 0.0)
    saida = array.array("h", (max(-32768, min(32767, int(s * v))) for s in amostras))
    if sys.byteorder != "little":
        saida.byteswap()
    return saida.tobytes()


class ReprodutorWindows:
    """Reprodução real só com a biblioteca padrão: grava um WAV temporário (pasta privada, apagada no fim) e
    toca com `winsound` assíncrono; `cancelar` interrompe na hora. Volume aplicado às amostras. Limite honesto:
    o `winsound` confirma o COMANDO de tocar, não o início físico no dispositivo."""

    def __init__(self) -> None:
        import winsound  # noqa: PLC0415 — só existe no Windows
        self._ws = winsound
        self._pasta = tempfile.mkdtemp(prefix="athena-voz-")
        self._n = 0
        self._trava = threading.Lock()

    def tocar(self, audio: Audio, volume: float, cancelar: threading.Event, ao_iniciar: Callable[[], None]) -> bool:
        if cancelar.is_set():
            return False
        self._n += 1
        caminho = os.path.join(self._pasta, f"trecho-{self._n}.wav")
        with wave.open(caminho, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(audio.taxa)
            w.writeframes(aplicar_volume(audio, volume))
        try:
            with self._trava:
                if cancelar.is_set():
                    return False
                self._ws.PlaySound(caminho, self._ws.SND_FILENAME | self._ws.SND_ASYNC | self._ws.SND_NODEFAULT)
                if cancelar.is_set():                # cancelado no instante do início: corta já
                    self._ws.PlaySound(None, 0)
                    return False
            ao_iniciar()
            if cancelar.wait(audio.duracao_s + 0.05):
                with self._trava:
                    self._ws.PlaySound(None, 0)
                return False
            return True
        finally:
            try:
                os.remove(caminho)
            except OSError:
                pass

    def fechar(self) -> None:
        try:
            with self._trava:
                self._ws.PlaySound(None, 0)
        finally:
            shutil.rmtree(self._pasta, ignore_errors=True)
