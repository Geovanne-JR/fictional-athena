"""
F08 v0 (PROVA DE CONCEITO, só sinais SINTÉTICOS) — portão de iniciativa da Athena (F-ADR-009).

Decide SE e QUANDO a Athena pode mostrar algo sem ser perguntada. Nenhuma fonte real está ligada: sinais só
entram por `admitir()`, chamado por código explícito (nos testes, sintético). Não monitora nada, não chama o
modelo, não executa nada, não fala (v0 = cartão de TEXTO): devolve uma sugestão de modelo fixo com motivo e
proveniência. Desenho escolhido após comparar as propostas do Claude e do Codex (F-ADR-009).

Invariantes (tests/test_iniciativa.py):
- I1 consentimento por (fonte, finalidade) e por GERAÇÃO: sem consentimento vigente o sinal é descartado; a
  apresentação exige a mesma geração da admissão; reautorizar não ressuscita sinais antigos.
- I2 revogação: apaga a fila da fonte, invalida candidatas e retira cartões já visíveis (`vigente`).
- I3 silêncio e contexto mandam em QUALQUER prioridade: silêncio manual, horário quieto, "não interromper",
  presença não pronta, turno em curso, voz sintetizando/falando → nada aparece. Voz MUDA não bloqueia texto.
- I4 frequência vale para todos (prioridade só ordena): intervalo global e por fonte, teto por hora, contados
  na APRESENTAÇÃO efetiva; "agora não" bloqueia o item e dobra o intervalo da fonte; "pare" revoga.
- I5 barreira na apresentação: `apresentar()` revalida geração, contexto (revisão monotônica, mesma conexão),
  validade e cotas e registra no MESMO passo serializado.
- I6 fila finita: uma por (fonte, chave), validade obrigatória, duplicata não renova; cheia → fica a maior
  prioridade (empate: a mais antiga).
- I7 sugestão nunca é ação; determinístico; sem LLM.
"""
from __future__ import annotations

import dataclasses
import re
import threading
import types
from dataclasses import dataclass, field
from typing import Mapping

PRIORIDADES = ("info", "util", "urgente")
_ORDEM = {p: i for i, p in enumerate(PRIORIDADES)}
_ID = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
RECUO_MAX = 48

# Texto SEMPRE de modelo fixo (o id do modelo é a FINALIDADE); parâmetros só inteiros.
MODELOS: dict[str, str] = {
    "pausa": "Você está há {minutos} minutos nisso. Quer fazer uma pausa?",
    "tarefas_abertas": "Você me pediu para lembrar: há {n} tarefa(s) aberta(s). Quer ver?",
    "memoria_gpu_alta": "A memória de vídeo está em {porcentagem}%. Quer que eu explique o que costuma ajudar?",
    "lembrete_pedido": "Você pediu para eu lembrar disto agora. Quer ver o lembrete?",
    # F07: a partir de CONTAGENS da Ariadne (nunca o título; ver `sinais_de_tarefas`)
    "tarefas_vencidas": "Há {n} tarefa(s) com prazo vencido. Quer ver?",
    "prazo_proximo": "{n} tarefa(s) vencem nos próximos {dias} dia(s). Quer ver?",
    "retomar_projeto": "Você tem {n} tarefa(s) em andamento. Quer retomar de onde parou?",
    "ajuda_contextual": "Parece um bom momento para revisar suas {n} tarefa(s) abertas. Quer ajuda?",
}


@dataclass(frozen=True)
class Sinal:
    fonte: str
    finalidade: str                  # id em MODELOS
    chave: str                       # deduplicação dentro da fonte
    criado_em: float                 # relógio MONOTÔNICO do chamador
    validade_s: float                # obrigatória (> 0)
    prioridade: str = "util"
    motivo: str = ""                 # código fixo (proveniência), nunca texto livre
    parametros: Mapping[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Contexto:
    """Vem da PRESENÇA da conexão destinatária e de escolhas EXPLÍCITAS do usuário — nunca de sensores."""
    conexao: str = ""
    revisao: int = 0                 # monotônica: contexto mais velho que o já visto não libera nada
    sessao: str = "pronta"
    turno_em_curso: bool = False
    voz: str = ""                    # "" | ociosa | sintetizando | falando | mudo
    silencio: bool = False
    nao_interromper: bool = False
    hora_local: int | None = None    # 0–23, do relógio de parede do chamador (fuso dele)

    @classmethod
    def do_quadro(cls, quadro, *, conexao: str, revisao: int, hora_local: int | None,
                  silencio: bool = False, nao_interromper: bool = False) -> "Contexto":
        return cls(conexao=conexao, revisao=revisao, sessao=quadro.sessao, turno_em_curso=quadro.fase != "ociosa",
                   voz=quadro.fala, silencio=silencio, nao_interromper=nao_interromper, hora_local=hora_local)


@dataclass(frozen=True)
class Politica:
    intervalo_global_s: float = 600.0
    intervalo_fonte_s: float = 1800.0
    teto_por_hora: int = 3
    horario_quieto: tuple[int, int] | None = (22, 8)   # [início, fim) em horas locais
    fila_max: int = 20


@dataclass(frozen=True)
class Revogacao:
    """O que a revogação conseguiu e o que ela NÃO consegue. Remover das interfaces controladas pela Athena (fila e
    cartões visíveis) é efetivo; o que o usuário JÁ VIU não é desvisto — nem é afirmado que foi."""
    removidas_da_fila: int
    retiradas_da_tela: int
    ja_vistas: int                   # exibições CONFIRMADAS pelo cliente (irrevogáveis)

    def texto(self) -> str:
        partes = [f"Parei de usar essa fonte. Tirei {self.removidas_da_fila} sugestão(ões) da fila e "
                  f"{self.retiradas_da_tela} da tela."]
        if self.ja_vistas:
            partes.append(f"As {self.ja_vistas} que você já viu continuam vistas: não dá para desfazer o que já "
                          "foi mostrado.")
        return " ".join(partes)


@dataclass(frozen=True)
class Candidata:
    sinal: Sinal
    geracao: int
    conexao: str


@dataclass(frozen=True)
class Cartao:
    id: int
    fonte: str
    finalidade: str
    chave: str
    texto: str
    proveniencia: dict               # fonte, finalidade, motivo, criado_em: "por que você me mostrou isso?"
    geracao: int


class PortaoDeIniciativa:
    def __init__(self, politica: Politica = Politica()) -> None:
        self.politica = politica
        self._trava = threading.Lock()
        self._consentimentos: dict[tuple[str, str], int] = {}     # (fonte, finalidade) → geração
        self._geracao = 0
        self._fila: list[tuple[Sinal, int]] = []                   # (sinal, geração na admissão)
        self._apresentados: list[float] = []
        self._ultima_global: float | None = None
        self._ultima_fonte: dict[str, float] = {}
        self._recuo: dict[str, int] = {}
        self._bloqueados: dict[tuple[str, str], float] = {}        # (fonte, chave) → até quando ("agora não")
        self._revisao_contexto = -1
        self._visiveis: dict[int, Cartao] = {}
        self._vistos_por_fonte: dict[tuple[str, str], int] = {}     # (fonte, finalidade) → exibições CONFIRMADAS
        self._exibidos: set[int] = set()
        self._proximo_id = 0

    # ── consentimento ──
    def consentir(self, fonte: str, finalidade: str) -> None:
        if not _ID.match(fonte or "") or finalidade not in MODELOS:
            raise ValueError("fonte ou finalidade inválida")
        with self._trava:
            if (fonte, finalidade) not in self._consentimentos:
                self._geracao += 1
                self._consentimentos[(fonte, finalidade)] = self._geracao

    def revogar(self, fonte: str | None = None, finalidade: str | None = None) -> Revogacao:
        """Revoga (fonte), (fonte, finalidade) ou tudo. Apaga a fila correspondente e retira cartões visíveis; informa
        separadamente o que já foi visto (não revogável)."""
        with self._trava:
            return self._revogar_travado(fonte, finalidade)

    def _revogar_travado(self, fonte: str | None, finalidade: str | None) -> Revogacao:
        def alvo(f: str, fin: str) -> bool:
            return (fonte is None or f == fonte) and (finalidade is None or fin == finalidade)
        for k in [k for k in self._consentimentos if alvo(*k)]:
            del self._consentimentos[k]
        antes, visiveis = len(self._fila), len(self._visiveis)
        self._fila = [(s, g) for s, g in self._fila if not alvo(s.fonte, s.finalidade)]
        self._visiveis = {i: c for i, c in self._visiveis.items() if not alvo(c.fonte, c.finalidade)}
        vistas = sum(n for k, n in self._vistos_por_fonte.items() if alvo(*k))
        if fonte is not None and finalidade is None:
            self._recuo.pop(fonte, None)
        self._geracao += 1
        return Revogacao(antes - len(self._fila), visiveis - len(self._visiveis), vistas)

    # ── entrada ──
    def admitir(self, sinal: Sinal, agora: float) -> str:
        """"aceito" ou o código do descarte. Sinal sem consentimento vigente nunca é guardado."""
        if problema := _problema(sinal):
            return problema
        # Argos II ARG-31: parâmetros CONGELADOS na admissão (o dicionário do chamador pode mudar depois)
        sinal = dataclasses.replace(sinal, parametros=types.MappingProxyType(dict(sinal.parametros)))
        with self._trava:
            geracao = self._consentimentos.get((sinal.fonte, sinal.finalidade))
            if geracao is None:
                return "sem_consentimento"
            self._limpar(agora)
            if sinal.criado_em + sinal.validade_s <= agora:
                return "expirado"
            if self._bloqueados.get((sinal.fonte, sinal.chave), 0) > agora:
                return "adiado_pelo_usuario"
            if any(s.fonte == sinal.fonte and s.chave == sinal.chave for s, _ in self._fila):
                return "duplicado"                            # a original mantém a validade (não renova)
            if len(self._fila) >= self.politica.fila_max:
                pior = max(self._fila, key=lambda e: (-_ORDEM[e[0].prioridade], e[0].criado_em))
                if _ORDEM[pior[0].prioridade] >= _ORDEM[sinal.prioridade]:
                    return "fila_cheia"
                self._fila.remove(pior)                       # cheia: fica a maior prioridade
            self._fila.append((sinal, geracao))
            return "aceito"

    def _limpar(self, agora: float) -> None:
        self._fila = [(s, g) for s, g in self._fila if s.criado_em + s.validade_s > agora]
        self._apresentados = [t for t in self._apresentados if agora - t < 3600]
        self._bloqueados = {k: t for k, t in self._bloqueados.items() if t > agora}

    # ── decisão (duas fases) ──
    def proxima(self, contexto: Contexto, agora: float) -> Candidata | str:
        """A candidata elegível AGORA (não consome nada) ou o código do motivo de nada aparecer."""
        with self._trava:
            return self._escolher(contexto, agora)

    def apresentar(self, candidata: Candidata, contexto: Contexto, agora: float) -> Cartao | str:
        """BARREIRA: chamar no ponto em que o cartão fica visível. Revalida tudo e registra no mesmo passo."""
        with self._trava:
            s = candidata.sinal
            if self._consentimentos.get((s.fonte, s.finalidade)) != candidata.geracao:
                return "revogado"
            if contexto.conexao != candidata.conexao:
                return "outra_conexao"
            if (s, candidata.geracao) not in self._fila:
                return "indisponivel"                         # expirou, já apareceu ou saiu da fila
            atual = self._escolher(contexto, agora)
            if not isinstance(atual, Candidata):
                return atual                                  # contexto/cotas mudaram: motivo do bloqueio
            if atual.sinal != s:
                return "outra_prioritaria"
            try:                                              # Argos II ARG-31: o cartão é montado ANTES de
                texto = MODELOS[s.finalidade].format(**s.parametros)   # consumir a fila e as cotas
            except (KeyError, IndexError, ValueError):
                return "parametros_invalidos"
            self._fila.remove((s, candidata.geracao))
            self._apresentados.append(agora)
            self._ultima_global = agora
            self._ultima_fonte[s.fonte] = agora
            self._proximo_id += 1
            cartao = Cartao(self._proximo_id, s.fonte, s.finalidade, s.chave, texto,
                            {"fonte": s.fonte, "finalidade": s.finalidade, "motivo": s.motivo,
                             "criado_em": s.criado_em}, candidata.geracao)
            self._visiveis[cartao.id] = cartao
            return cartao

    def confirmar_exibicao(self, cartao: Cartao) -> bool:
        """O CLIENTE confirma que desenhou o cartão (revisão Codex). Só isso conta como "já visto" na revogação.
        Cartão revogado ou respondido antes da confirmação: False (e não conta)."""
        with self._trava:
            if cartao.id not in self._visiveis or cartao.id in self._exibidos:
                return cartao.id in self._exibidos and cartao.id in self._visiveis
            self._exibidos.add(cartao.id)
            k = (cartao.fonte, cartao.finalidade)
            self._vistos_por_fonte[k] = self._vistos_por_fonte.get(k, 0) + 1
            return True

    def _escolher(self, c: Contexto, agora: float) -> Candidata | str:
        if c.revisao < self._revisao_contexto:
            return "contexto_antigo"
        self._revisao_contexto = c.revisao
        self._limpar(agora)
        if bloqueio := self._bloqueio(c):
            return bloqueio
        if not self._fila:
            return "fila_vazia"
        if not self._cota_global_ok(agora):
            return "frequencia"
        for s, g in sorted(self._fila, key=lambda e: (-_ORDEM[e[0].prioridade], e[0].criado_em)):
            if self._consentimentos.get((s.fonte, s.finalidade)) != g:
                continue
            ultima = self._ultima_fonte.get(s.fonte)
            if ultima is not None and agora - ultima < self.politica.intervalo_fonte_s * self._recuo.get(s.fonte, 1):
                continue
            return Candidata(s, g, c.conexao)
        return "frequencia"

    def _bloqueio(self, c: Contexto) -> str:
        if c.silencio:
            return "silencio"
        q = self.politica.horario_quieto
        if q is not None:
            if c.hora_local is None:
                return "hora_desconhecida"                    # sem saber a hora, não arrisca o horário quieto
            h = c.hora_local
            if (q[0] <= h or h < q[1]) if q[0] > q[1] else (q[0] <= h < q[1]):
                return "horario_quieto"
        if c.nao_interromper:
            return "nao_interromper"
        if c.sessao != "pronta" or c.turno_em_curso or c.voz in ("sintetizando", "falando"):
            return "ocupada"
        return ""

    def _cota_global_ok(self, agora: float) -> bool:
        p = self.politica
        if len(self._apresentados) >= p.teto_por_hora:
            return False
        return self._ultima_global is None or agora - self._ultima_global >= p.intervalo_global_s

    # ── depois de visível ──
    def vigente(self, cartao: Cartao) -> bool:
        """False = retirar da tela (fonte revogada ou cartão já respondido)."""
        with self._trava:
            return cartao.id in self._visiveis

    def dispensar(self, cartao: Cartao) -> bool:
        with self._trava:
            return self._visiveis.pop(cartao.id, None) is not None

    def agora_nao(self, cartao: Cartao, agora: float) -> bool:
        """Bloqueia este item (fonte, chave) e dobra o intervalo da fonte; remove duplicatas pendentes."""
        with self._trava:
            if self._visiveis.pop(cartao.id, None) is None:
                return False
            r = min(RECUO_MAX, self._recuo.get(cartao.fonte, 1) * 2)
            self._recuo[cartao.fonte] = r
            self._bloqueados[(cartao.fonte, cartao.chave)] = agora + self.politica.intervalo_fonte_s * r
            self._fila = [(s, g) for s, g in self._fila if not (s.fonte == cartao.fonte and s.chave == cartao.chave)]
            return True

    def pare(self, cartao: Cartao) -> bool:
        """"Pare com isso" = revogar a fonte inteira. Argos II ARG-31: conferir o cartão e revogar na MESMA seção
        crítica (antes, uma revogação + novo consentimento no intervalo fazia o cartão velho apagar o consentimento
        NOVO)."""
        with self._trava:
            if self._visiveis.get(cartao.id) is not cartao:
                return False
            self._revogar_travado(cartao.fonte, None)
        return True

    def resumo(self) -> dict:
        with self._trava:
            return {"consentimentos": len(self._consentimentos), "na_fila": len(self._fila),
                    "apresentados_ultima_hora": len(self._apresentados), "visiveis": len(self._visiveis)}


def _problema(s: object) -> str:
    if not isinstance(s, Sinal):
        return "invalido"
    if not _ID.match(s.fonte or "") or s.finalidade not in MODELOS or s.prioridade not in PRIORIDADES:
        return "invalido"
    if not isinstance(s.chave, str) or not 0 < len(s.chave) <= 80 or (s.motivo and not _ID.match(s.motivo)):
        return "invalido"
    if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (s.criado_em, s.validade_s)) \
            or s.validade_s <= 0:
        return "invalido"
    if not isinstance(s.parametros, Mapping) or len(s.parametros) > 4 or not all(
            isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) for k, v in s.parametros.items()):
        return "invalido"
    try:
        MODELOS[s.finalidade].format(**s.parametros)
    except (KeyError, IndexError, ValueError):
        return "invalido"
    return ""


# ── F07: tarefas da Ariadne → sinais (só CONTAGENS; o título nunca chega ao cartão) ──
FONTE_TAREFAS = "ariadne"


def sinais_de_tarefas(resumo: Mapping[str, int], agora: float, *, validade_s: float = 3600.0,
                      dias_proximos: int = 3) -> list[Sinal]:
    """`resumo` = `Tarefas.resumo()` ({abertas, vencidas, prazo_proximo, em_andamento}). Cada sinal precisa de
    consentimento próprio (fonte "ariadne" + finalidade). Chave por contagem: mudar o número é um sinal novo."""
    def n(k: str) -> int:
        v = resumo.get(k, 0)
        return v if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 0
    saida = []
    if n("vencidas"):
        saida.append(Sinal(FONTE_TAREFAS, "tarefas_vencidas", f"vencidas-{n('vencidas')}", agora, validade_s, "util",
                           "prazo_vencido", {"n": n("vencidas")}))
    if n("prazo_proximo"):
        saida.append(Sinal(FONTE_TAREFAS, "prazo_proximo", f"proximo-{n('prazo_proximo')}", agora, validade_s, "util",
                           "prazo_proximo", {"n": n("prazo_proximo"), "dias": dias_proximos}))
    if n("em_andamento"):
        saida.append(Sinal(FONTE_TAREFAS, "retomar_projeto", f"andamento-{n('em_andamento')}", agora, validade_s,
                           "info", "tarefa_em_andamento", {"n": n("em_andamento")}))
    if n("abertas") and not saida:
        saida.append(Sinal(FONTE_TAREFAS, "tarefas_abertas", f"abertas-{n('abertas')}", agora, validade_s, "info",
                           "tarefas_abertas", {"n": n("abertas")}))
    return saida
