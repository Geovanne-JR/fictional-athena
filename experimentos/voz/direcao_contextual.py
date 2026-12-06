"""Bancada J2. Uma instância por publicação sintética. Sem dispositivos ou serviço."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from enum import StrEnum

from athena.presenca import Quadro
from athena.reacoes import Cena, Diretor
from athena.voz import (
    MAX_CARACTERES_FALA,
    MAX_CARACTERES_TRECHO,
    MAX_TRECHOS_FALA,
    ReprodutorSimulado,
    SintetizadorSimulado,
    Voz,
    preparar_fala,
)


class Modo(StrEnum):
    NORMAL = "normal"
    DISCRETO = "discreto"
    SILENCIOSO = "silencioso"


class Estilo(StrEnum):
    EXPLICATIVO = "explicativo"
    ACOLHEDOR = "acolhedor"
    CAUTELOSO = "cauteloso"


class Intensidade(StrEnum):
    BAIXA = "baixa"
    MEDIA = "media"


class Ritmo(StrEnum):
    REGULAR = "regular"
    PAUSADO = "pausado"


class Reacao(StrEnum):
    ACOLHEDORA = "acolhedora"
    CURIOSA = "curiosa"
    SERIA = "seria"
    EUREKA = "eureka"


class Origem(StrEnum):
    REGRA = "regra"
    GEMMA_LIMITADO = "gemma_limitado"
    ESTADO_OPERACIONAL = "estado_operacional"


@dataclass(frozen=True, slots=True)
class ChaveResposta:
    sessao: str
    turno: str
    resposta: str

    def __post_init__(self) -> None:
        for campo in (self.sessao, self.turno, self.resposta):
            if type(campo) is not str or not campo.strip() or len(campo) > 128:
                raise ValueError("chave_invalida")


@dataclass(frozen=True, slots=True)
class LiberacaoSintetica:
    """Fixture confiável, montada fora dos caminhos de sugestão e publicação."""

    chave: ChaveResposta
    texto_sanitizado: str
    trechos_orais_aprovados: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class IntencaoExpressiva:
    chave: ChaveResposta
    estilo: Estilo = Estilo.EXPLICATIVO
    intensidade: Intensidade = Intensidade.BAIXA
    ritmo: Ritmo = Ritmo.REGULAR
    reacao: Reacao = Reacao.ACOLHEDORA
    origem: Origem = Origem.REGRA
    versao: int = 1
    perfil: str = "simulado-ptbr-v1"


_CAMPOS = frozenset(("estilo", "intensidade", "ritmo", "reacao"))
_PRONUNCIAS = {"2 ciclos": "dois ciclos", "CPU": "cê pê u", "bytes": "baites"}
_TERMOS = re.compile(r"\b(?:2 ciclos|CPU|bytes)\b")
_DESFECHOS_CAUTELA = frozenset(("pendente", "recusado", "falhou", "indisponivel", "nao_tentado"))
AVISO_POR_ESCRITO = "Voz indisponível para esta resposta. A resposta segue por escrito."


def _ler_pista(chave: ChaveResposta, campos: object) -> IntencaoExpressiva | None:
    if type(campos) is not dict or campos.keys() != _CAMPOS:
        return None
    if any(type(valor) is not str or len(valor) > 16 for valor in campos.values()):
        return None
    try:
        return IntencaoExpressiva(
            chave=chave,
            estilo=Estilo(campos["estilo"]),
            intensidade=Intensidade(campos["intensidade"]),
            ritmo=Ritmo(campos["ritmo"]),
            reacao=Reacao(campos["reacao"]),
            origem=Origem.GEMMA_LIMITADO,
        )
    except ValueError:
        return None


def _dirigir(
    chave: ChaveResposta, quadro: Quadro, pista: IntencaoExpressiva | None, modo: Modo
) -> IntencaoExpressiva:
    cautela = (
        quadro.sessao == "indisponivel"
        or bool(quadro.erro or quadro.recusa or quadro.sem_desfecho)
        or quadro.conclusao in ("falhou", "cancelado", "desconhecida")
        or any(f.desfecho in _DESFECHOS_CAUTELA for f in quadro.ferramentas)
        or any(m.desfecho in _DESFECHOS_CAUTELA for m in quadro.memoria)
    )
    if cautela:
        return IntencaoExpressiva(
            chave, Estilo.CAUTELOSO, Intensidade.BAIXA, Ritmo.PAUSADO,
            Reacao.SERIA, Origem.ESTADO_OPERACIONAL,
        )
    if pista is None:
        reacao = Reacao.CURIOSA if quadro.refletindo else Reacao.ACOLHEDORA
        return IntencaoExpressiva(chave, reacao=reacao)
    if modo != Modo.NORMAL:
        return replace(pista, intensidade=Intensidade.BAIXA)
    return pista


def _realizacao_aprovada(liberacao: LiberacaoSintetica) -> tuple[str, ...]:
    texto = liberacao.texto_sanitizado
    if not texto or len(texto) > MAX_CARACTERES_FALA:
        return ()
    # Um colchete, mesmo isolado, reserva toda a publicação para a escrita.
    # Conferir antes de preparar_fala, que também remove marcas entre colchetes.
    if "[" in texto or "]" in texto or "restrito:" in texto.casefold():
        return ()
    trechos = tuple(
        _TERMOS.sub(lambda achado: _PRONUNCIAS[achado[0]], trecho)
        for trecho in preparar_fala(texto)
    )
    if (
        trechos != liberacao.trechos_orais_aprovados
        or len(trechos) > MAX_TRECHOS_FALA
        or sum(map(len, trechos)) > MAX_CARACTERES_FALA
        or any(len(trecho) > MAX_CARACTERES_TRECHO for trecho in trechos)
    ):
        return ()
    return trechos


class Bancada:
    """Entradas de controle serializadas pelo ensaio. Voz mantém seu próprio consumidor."""

    def __init__(
        self,
        liberacao: LiberacaoSintetica,
        *,
        modo: Modo = Modo.NORMAL,
        sintetizador: SintetizadorSimulado | None = None,
        reprodutor: ReprodutorSimulado | None = None,
    ) -> None:
        self._liberacao = liberacao
        self._modo = Modo(modo)
        self._pista: IntencaoExpressiva | None = None
        self._recebida = False
        self._somente_escrita = False
        self._quadro = Quadro(turno=liberacao.chave.turno, sessao="pronta", fase="processando")
        self._diretor = Diretor(discreto=self._modo != Modo.NORMAL)
        self.sintetizador = sintetizador if sintetizador is not None else SintetizadorSimulado()
        self.reprodutor = reprodutor if reprodutor is not None else ReprodutorSimulado()
        self.voz = Voz(self.sintetizador, self.reprodutor)
        self.voz.novo_turno(liberacao.chave.sessao, liberacao.chave.turno)
        self.voz.silenciar(self._modo == Modo.SILENCIOSO)

    @property
    def intencao(self) -> IntencaoExpressiva:
        return _dirigir(self._liberacao.chave, self._quadro, self._pista, self._modo)

    @property
    def aviso_visual(self) -> str:
        if self._somente_escrita or self.voz.estado.desfecho in ("falhou", "recusada"):
            return AVISO_POR_ESCRITO
        return ""

    def sugerir(self, chave: ChaveResposta, campos: object) -> bool:
        if chave != self._liberacao.chave or self._recebida:
            return False
        pista = _ler_pista(chave, campos)
        if pista is None:
            return False
        self._pista = pista
        return True

    def observar(self, sessao: str, quadro: Quadro, agora_ms: int) -> Cena | None:
        """Recebe quadros já ordenados pela projeção confiável. Não recebe pacotes do modelo."""
        chave = self._liberacao.chave
        if (sessao, quadro.turno) != (chave.sessao, chave.turno):
            return None
        self._quadro = quadro
        if quadro.sessao == "indisponivel":
            self.voz.interromper("desconexao", sessao=sessao, turno=quadro.turno)
        cena = self._diretor.aplicar(quadro, agora_ms)
        if not self._recebida:
            return cena
        intencao = self.intencao
        expressao = "curiosa" if intencao.reacao == Reacao.EUREKA else intencao.reacao.value
        self._diretor.definir_intencao(expressao, intencao.intensidade.value)
        return self._diretor.avancar(agora_ms)

    def receber_publicacao(self, chave: ChaveResposta, canal: str, texto: str) -> str:
        """Simula a entrega interna da resposta final. String vazia significa fala admitida."""
        if chave != self._liberacao.chave:
            return "obsoleta"
        if canal != "resposta" or texto != self._liberacao.texto_sanitizado:
            return "sem_liberacao"
        if self._recebida:
            return "duplicada"
        self._recebida = True
        if self._modo == Modo.SILENCIOSO or self.voz.estado.estado == "mudo":
            return "mudo"
        trechos = _realizacao_aprovada(self._liberacao)
        if not trechos or self._quadro.sessao == "indisponivel":
            self._somente_escrita = True
            return "somente_escrita"
        # O motor simulado suporta os dois estilos do contrato atual. Uma sugestão
        # isolada nunca aciona alerta. Ritmo e intensidade ficam como metadados.
        estilo = "alerta" if self.intencao.origem == Origem.ESTADO_OPERACIONAL else "neutro"
        resultado = self.voz.falar(chave.sessao, chave.turno, trechos, estilo, ident=chave)
        if resultado and resultado not in ("mudo", "duplicada"):
            self._somente_escrita = True
        return resultado
