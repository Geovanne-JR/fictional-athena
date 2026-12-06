"""
F04/F05 (EXPERIMENTAL) — contrato de REAÇÕES: camada de APRESENTAÇÃO sobre o `Quadro` de presença (F-ADR-008).

O núcleo, o serviço e o `Quadro` não conhecem IDs de expressão nem caminhos de mídia (F-ADR-007). Aqui:
- IDs ESTÁVEIS de expressão (o acervo artístico usa estes nomes; a lógica nunca usa nomes de arquivo);
- `Diretor`: redutor determinístico (relógio injetado) que escolhe a expressão pela EVIDÊNCIA do quadro, com
  prioridade (Codex): erro/sessão > áudio falando > pulso de desfecho > fase > intenção social > neutra;
- pulsos curtos (≤ 900 ms), um por evidência aceita, descartados se algo mais prioritário estiver ativo;
- manifesto de recursos (imagem/GIF/vídeo) com caminhos validados; recurso ausente → cadeia de alternativas →
  `neutra` → None (o cliente usa a ilustração embutida). Trocar a arte = editar o manifesto, nunca o código.
Expressão é apresentação, não evidência de sentimento. Não lê arquivos fora da raiz escolhida, não abre rede.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

from .presenca import Quadro

IDS_BASE = ("neutra", "foco", "reflexiva", "falando", "ausente", "alerta")
IDS_PULSO = ("confirmacao", "recusa", "falha", "fontes")
IDS_INTENCAO = ("acolhedora", "curiosa", "humor_leve", "seria")
IDS = IDS_BASE + IDS_PULSO + IDS_INTENCAO
INTENSIDADES = ("baixa", "media", "alta")
CAMADAS = ("erro", "audio", "pulso", "fase", "intencao", "neutra")     # prioridade decrescente
PRIORIDADE_PULSO = {"falha": 3, "recusa": 2, "confirmacao": 1, "fontes": 0}
PULSO_MS_PADRAO, PULSO_MS_MIN, PULSO_MS_MAX = 700, 200, 900
TRANSICAO_MS_PADRAO = 180
PONTE_FALA_MS = 300     # entre dois trechos (o próximo ainda sintetizando) a expressão não pisca para neutra
ALTERNATIVAS_PADRAO: dict[str, tuple[str, ...]] = {
    "foco": ("neutra",), "reflexiva": ("foco",), "falando": ("neutra",), "ausente": ("neutra",),
    "alerta": ("seria",), "confirmacao": ("acolhedora",), "recusa": ("seria",), "falha": ("alerta",),
    "fontes": ("curiosa", "foco"), "acolhedora": ("neutra",), "curiosa": ("neutra",),
    "humor_leve": ("acolhedora",), "seria": ("foco",), "neutra": (),
}
EXTENSOES = {".png": "imagem", ".jpg": "imagem", ".jpeg": "imagem", ".webp": "imagem", ".gif": "gif",
             ".mp4": "video", ".webm": "video"}
REPETIR = ("uma_vez", "enquanto_ativo")
MAX_MANIFESTO_BYTES = 256 * 1024
MAX_RECURSO_BYTES = 50 * 1024 * 1024
_SEGMENTO_OK = re.compile(r"^[^<>:\"|?*\x00-\x1f]+$")
_ID_LEGIVEL = re.compile(r"^[a-z_]{1,30}$")


# ── manifesto ────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Recurso:
    id: str
    arquivo: str            # relativo à raiz, com "/" (o que o cliente pede)
    caminho: str            # resolvido e conferido dentro da raiz
    tipo: str               # imagem | gif | video (vídeo sempre mudo)
    repetir: str            # uma_vez | enquanto_ativo
    intensidade: str = ""   # "" = serve para qualquer intensidade


@dataclass
class Manifesto:
    recursos: dict[str, tuple[Recurso, ...]] = field(default_factory=dict)
    alternativas: dict[str, tuple[str, ...]] = field(default_factory=lambda: dict(ALTERNATIVAS_PADRAO))
    duracoes_ms: dict[str, int] = field(default_factory=dict)
    transicao_ms: int = TRANSICAO_MS_PADRAO
    diagnosticos: list[str] = field(default_factory=list)   # códigos, nunca conteúdo de arquivo

    def resolver(self, id_: str, intensidade: str = "media", movimento_reduzido: bool = False) -> Recurso | None:
        """Percorre id → alternativas → neutra (sem ciclos). None = nenhum recurso: usar a ilustração embutida."""
        fila, vistos = [id_], set()
        while fila:
            atual = fila.pop(0)
            if atual in vistos or atual not in IDS:
                continue
            vistos.add(atual)
            if escolhido := _escolher(self.recursos.get(atual, ()), intensidade, movimento_reduzido):
                return escolhido
            fila.extend(self.alternativas.get(atual, ()))
            if not fila and "neutra" not in vistos:
                fila.append("neutra")
        return None


def _escolher(opcoes: tuple[Recurso, ...], intensidade: str, movimento_reduzido: bool) -> Recurso | None:
    if not opcoes:
        return None
    if movimento_reduzido and (estaticos := tuple(r for r in opcoes if r.tipo == "imagem")):
        opcoes = estaticos
    for criterio in (lambda r: r.intensidade == intensidade, lambda r: r.intensidade == "", lambda r: True):
        for r in opcoes:
            if criterio(r):
                return r
    return None


_ASSINATURAS = {   # por EXTENSÃO (revisão Codex: .mp4 com cabeçalho de webm não passa)
    ".png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
    ".jpg": lambda b: b.startswith(b"\xff\xd8\xff"),
    ".jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
    ".webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",
    ".gif": lambda b: b[:6] in (b"GIF87a", b"GIF89a"),
    ".mp4": lambda b: b[4:8] == b"ftyp",
    ".webm": lambda b: b.startswith(b"\x1a\x45\xdf\xa3"),
}
_RESERVADOS_WINDOWS = ({"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
                       | {f"{p}{n}" for p in ("COM", "LPT") for n in [*"123456789", "¹", "²", "³"]})


def _validar_recurso(id_: str, item: object, raiz_real: str) -> Recurso | str:
    if not isinstance(item, dict):
        return "recurso_invalido"
    arquivo = item.get("arquivo")
    if not isinstance(arquivo, str) or not 0 < len(arquivo) <= 200:
        return "caminho_invalido"
    if arquivo.startswith(("/", "\\")) or ":" in arquivo or "\x00" in arquivo:
        return "caminho_invalido"                       # absoluto, UNC, unidade, URL, fluxo alternativo (ADS)
    segmentos = re.split(r"[\\/]", arquivo)
    if any(s in ("", ".", "..") or s != s.rstrip(" .") or not _SEGMENTO_OK.match(s)
           or s.split(".")[0].upper() in _RESERVADOS_WINDOWS for s in segmentos):
        return "caminho_invalido"                       # travessia, nomes que o Windows normaliza e dispositivos
    ext = os.path.splitext(segmentos[-1])[1].lower()
    if ext not in EXTENSOES:
        return "extensao_nao_permitida"
    tipo = item.get("tipo", EXTENSOES[ext])
    if tipo != EXTENSOES[ext]:
        return "tipo_incompativel"
    repetir = item.get("repetir", "uma_vez" if id_ in IDS_PULSO else "enquanto_ativo")
    intensidade = item.get("intensidade", "")
    if repetir not in REPETIR or intensidade not in ("", *INTENSIDADES):
        return "recurso_invalido"
    caminho = os.path.realpath(os.path.join(raiz_real, *segmentos))     # segue symlinks e junctions
    # comparação EXATA (sem normcase): realpath devolve a grafia canônica do disco; pasta irmã com outra caixa
    # num diretório sensível a caixa não passa por "igual" (revisão Codex)
    if not caminho.startswith(raiz_real.rstrip("\\/") + os.sep):
        return "fora_da_raiz"
    try:
        if not os.path.isfile(caminho):
            return "recurso_ausente"
        if os.path.getsize(caminho) > MAX_RECURSO_BYTES:
            return "recurso_grande"
        with open(caminho, "rb") as f:
            cabeca = f.read(16)
    except OSError:
        return "recurso_ausente"
    if not _ASSINATURAS[ext](cabeca):
        return "recurso_corrompido"
    return Recurso(id_, "/".join(segmentos), caminho, tipo, repetir, intensidade)


def carregar_manifesto(caminho: str | os.PathLike, raiz: str | os.PathLike) -> Manifesto:
    """Nunca levanta exceção por conteúdo ruim: entrada inválida é descartada com um código em `diagnosticos`
    (o resto continua valendo). Manifesto ilegível → manifesto vazio (tudo cai na ilustração embutida)."""
    m = Manifesto()
    try:
        if os.path.getsize(caminho) > MAX_MANIFESTO_BYTES:
            m.diagnosticos.append("manifesto_grande")
            return m
        with open(caminho, "rb") as f:
            bruto = f.read(MAX_MANIFESTO_BYTES + 1)          # o limite vale na LEITURA (o arquivo pode crescer)
        if len(bruto) > MAX_MANIFESTO_BYTES:
            m.diagnosticos.append("manifesto_grande")
            return m
        dados = json.loads(bruto.decode("utf-8"))
    except (OSError, ValueError):
        m.diagnosticos.append("manifesto_ilegivel")
        return m
    if not isinstance(dados, dict) or dados.get("versao") != 1:
        m.diagnosticos.append("versao_desconhecida")
        return m
    raiz_real = os.path.realpath(raiz)
    transicao = dados.get("transicao_ms", TRANSICAO_MS_PADRAO)
    if isinstance(transicao, int) and not isinstance(transicao, bool) and 0 <= transicao <= 1000:
        m.transicao_ms = transicao
    expressoes = dados.get("expressoes", {})
    if not isinstance(expressoes, dict):
        m.diagnosticos.append("expressoes_invalidas")
        return m
    for id_, entrada in expressoes.items():
        rotulo = id_ if isinstance(id_, str) and _ID_LEGIVEL.match(id_) else "?"
        if id_ not in IDS:
            m.diagnosticos.append(f"id_desconhecido:{rotulo}")
            continue
        if not isinstance(entrada, dict):
            m.diagnosticos.append(f"entrada_invalida:{id_}")
            continue
        if "alternativas" in entrada:
            alts = entrada["alternativas"]
            if isinstance(alts, list) and all(a in IDS for a in alts):
                m.alternativas[id_] = tuple(alts)
            else:
                m.diagnosticos.append(f"alternativas_invalidas:{id_}")
        if "duracao_ms" in entrada:
            d = entrada["duracao_ms"]
            if id_ in IDS_PULSO and isinstance(d, int) and not isinstance(d, bool):
                m.duracoes_ms[id_] = min(PULSO_MS_MAX, max(PULSO_MS_MIN, d))
            else:
                m.diagnosticos.append(f"duracao_invalida:{id_}")
        validos = []
        for item in entrada.get("recursos", []) if isinstance(entrada.get("recursos", []), list) else [None]:
            r = _validar_recurso(id_, item, raiz_real)
            if isinstance(r, Recurso):
                validos.append(r)
            else:
                m.diagnosticos.append(f"{r}:{id_}")
        if validos:
            m.recursos[id_] = tuple(validos)
    return m


# ── diretor ──────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Cena:
    expressao: str              # ID estável
    camada: str                 # qual regra decidiu (CAMADAS)
    intensidade: str
    transicao_ms: int
    repetir: str                # uma_vez (pulso) | enquanto_ativo
    pulso_ate_ms: int = 0       # 0 = sem pulso
    recurso: Recurso | None = None   # None: o cliente usa a ilustração embutida


class Diretor:
    """`aplicar(quadro, agora_ms)` a cada quadro novo; `avancar(agora_ms)` no relógio do cliente (expira pulsos).
    Determinístico: mesma sequência de quadros e instantes → mesmas cenas."""

    def __init__(self, manifesto: Manifesto | None = None, *, discreto: bool = False,
                 movimento_reduzido: bool = False) -> None:
        self.manifesto = manifesto
        self.discreto, self.movimento_reduzido = discreto, movimento_reduzido
        self._quadro = Quadro()
        self._pulso: tuple[str, str, int] | None = None      # (id, intensidade, até)
        self._intencao: tuple[str, str, str] | None = None   # (id, intensidade, turno)
        self._fim_fala_ms: int | None = None                 # quando "falando" deu lugar a "sintetizando"

    def definir_intencao(self, id_: str, intensidade: str = "baixa") -> None:
        """Intenção social (tom) para o turno atual; some no próximo turno. O núcleo ainda NÃO a emite."""
        if id_ in IDS_INTENCAO and intensidade in INTENSIDADES:
            self._intencao = (id_, intensidade, self._quadro.turno)

    def aplicar(self, quadro: Quadro, agora_ms: int) -> Cena:
        anterior = self._quadro if quadro.turno == self._quadro.turno else Quadro()
        if quadro.turno != self._quadro.turno:
            self._pulso, self._intencao = None, None
            self._fim_fala_ms = None             # Argos ARG-18: a "ponte" da fala não atravessa a troca de turno
        if self._quadro.fala == "falando" and quadro.fala == "sintetizando" and quadro.turno == self._quadro.turno:
            self._fim_fala_ms = agora_ms
        elif quadro.fala != "sintetizando":
            self._fim_fala_ms = None
        self._quadro = quadro
        novo = self._pulso_da_evidencia(anterior, quadro)
        if novo is not None:
            id_, intensidade = novo
            ativo = self._pulso if self._pulso and agora_ms < self._pulso[2] else None
            if self._camada_alta(quadro, agora_ms) is None and (
                    ativo is None or PRIORIDADE_PULSO[id_] >= PRIORIDADE_PULSO[ativo[0]]):
                self._pulso = (id_, intensidade, agora_ms + self._duracao(id_))
        return self._compor(agora_ms)

    def avancar(self, agora_ms: int) -> Cena:
        return self._compor(agora_ms)

    def _duracao(self, id_: str) -> int:
        d = (self.manifesto.duracoes_ms.get(id_) if self.manifesto else None) or PULSO_MS_PADRAO
        return min(PULSO_MS_MAX, max(PULSO_MS_MIN, int(d)))      # limitado onde é usado (manifesto montado à mão)

    def _pulso_da_evidencia(self, antes: Quadro, q: Quadro) -> tuple[str, str] | None:
        """Só desfecho real dispara pulso (anúncio de ferramenta nunca); um por evidência nova."""
        candidatos: list[tuple[str, str]] = []
        for op in q.memoria[len(antes.memoria):]:
            if op.efetivada:
                candidatos.append(("confirmacao", "media"))
            elif op.desfecho == "recusado":
                candidatos.append(("recusa", "baixa"))
            elif op.desfecho in ("falhou", "indisponivel"):
                candidatos.append(("falha", "media"))
        for f in q.ferramentas[len(antes.ferramentas):]:
            if f.desfecho == "confirmado":
                candidatos.append(("confirmacao", "baixa"))
            elif f.desfecho == "recusado":
                candidatos.append(("recusa", "baixa"))
            elif f.desfecho in ("falhou", "indisponivel"):
                candidatos.append(("falha", "baixa"))
        if len(q.fontes) > len(antes.fontes):
            candidatos.append(("fontes", "baixa"))
        if q.recusa and not antes.recusa:
            candidatos.append(("recusa", "baixa"))
        if self.discreto:
            candidatos = [c for c in candidatos if c[0] in ("falha", "recusa")]
        return max(candidatos, key=lambda c: PRIORIDADE_PULSO[c[0]]) if candidatos else None

    def _camada_alta(self, q: Quadro, agora_ms: int) -> tuple[str, str, str] | None:
        if q.sessao == "indisponivel":
            return ("ausente", "erro", "media")
        if q.erro == "turno":
            return ("alerta", "erro", "media")
        if q.fala == "falando":
            return ("falando", "audio", "media")
        if (q.fala == "sintetizando" and self._fim_fala_ms is not None
                and agora_ms - self._fim_fala_ms < PONTE_FALA_MS):
            return ("falando", "audio", "baixa")      # ponte visual entre trechos (apresentação, não estado)
        return None

    def _compor(self, agora_ms: int) -> Cena:
        q = self._quadro
        if self._pulso and agora_ms >= self._pulso[2]:
            self._pulso = None                              # expirou: volta à base
        alta = self._camada_alta(q, agora_ms)
        if alta is not None:
            self._pulso = None                              # preemptado: descartado, não volta depois
            expressao, camada, intensidade = alta
        elif self._pulso is not None:
            expressao, camada, intensidade = self._pulso[0], "pulso", self._pulso[1]
        elif q.fase in ("enviando", "processando", "respondendo"):
            expressao, camada, intensidade = "foco", "fase", "baixa"
        elif q.fase == "refletindo":
            expressao, camada, intensidade = "reflexiva", "fase", "baixa"
        elif self._intencao is not None and self._intencao[2] == q.turno:
            expressao, camada, intensidade = self._intencao[0], "intencao", self._intencao[1]
        else:
            expressao, camada, intensidade = "neutra", "neutra", "baixa"
        if self.discreto:
            intensidade = "baixa"
        recurso = (self.manifesto.resolver(expressao, intensidade, self.movimento_reduzido)
                   if self.manifesto is not None else None)
        pulso = camada == "pulso"
        transicao = 0 if self.movimento_reduzido else (self.manifesto.transicao_ms if self.manifesto
                                                        else TRANSICAO_MS_PADRAO)
        return Cena(expressao, camada, intensidade, transicao,
                    recurso.repetir if recurso else ("uma_vez" if pulso else "enquanto_ativo"),
                    self._pulso[2] if pulso else 0, recurso)
