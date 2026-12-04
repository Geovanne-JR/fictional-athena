"""
Motor emocional da Athena.

Diferente da v2.0 (um texto fixo por faixa de horário), aqui o estado é
contínuo e reage a eventos:

- energia      0..1   curva circadiana (calculada, não armazenada)
- humor       -1..1   sobe com elogio/agradecimento, cai com grosseria
- paciencia    0..1   cai com grosseria e mensagem repetida
- curiosidade  0..1   sobe com sinais de interesse no assunto
- vinculo      0..1   cresce devagar a cada conversa e NÃO decai (relação)

Tudo (menos vínculo) volta sozinho pra linha de base com o tempo
(decaimento exponencial), então irritação passa e animação esfria.

Ela também "percebe" o clima do Gegê (estressado, triste, animado...) e isso
muda o quanto de humor é apropriado — o vício da v2.0 era fazer piada sempre.

O estado é renderizado como frases curtas e sutis pro bloco [contexto],
nunca como um roteiro de teatro.
"""
from __future__ import annotations

import json
import math
import re
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

BASE = {"humor": 0.25, "paciencia": 0.75, "curiosidade": 0.5}
TAU_MIN = {"humor": 60.0, "paciencia": 30.0, "curiosidade": 20.0}  # meia-vida aprox.
DURACAO_CLIMA_S = 20 * 60  # percepção do clima dele vale por 20 min

_P = lambda s: re.compile(s, re.IGNORECASE)  # noqa: E731

SINAIS = {
    "hostil": _P(r"\b(burra|idiota|inutil|lixo|imbecil|retardada|cala a boca|vai se f|merda de ia|ia burra)\b"),
    "elogio": _P(r"\b(mandou bem|perfeit[oa]|genial|incrivel|brabo|braba|sensacional|te amo|melhor ia|boa athena|muito bom)\b"),
    "agradecimento": _P(r"\b(valeu|obrigad[oa]|vlw|brigad[oa]|tmj)\b"),
    "tristeza": _P(r"\b(triste|chatead[oa]|deprimid[oa]|sozinh[oa]|desanimad[oa]|t[oô] mal|me sentindo mal|vontade de chorar)\b"),
    "estresse": _P(r"\b(prova|deadline|prazo|desesper\w*|socorro|ferrou|cansad[oa]|estressad[oa]|ansios[oa]|nao aguento|urgente|reprovar)\b"),
    "animacao": _P(r"(!{2,}|\bk{3,}\b|\b(ha){2,}\b|\bbora\b|\bvamo\b|\buhu+\b|\bpartiu\b|\bvenceu\b|\bganhamos\b)"),
    "curioso": _P(r"\b(como funciona|por que|explica|ideia|o que voce acha|sera que)\b"),
}


_DESPEDIDA = re.compile(
    r"\b(tchau|xau|ate (mais|amanha|logo|depois|a proxima)|falou|flw|fui|vou dormir|vou nessa|"
    r"vou sair|vou indo|pode descansar|desliga|boa noite)\b"
)


def eh_despedida(texto: str, ja_conversou: bool) -> bool:
    """Mensagem curta de tchau. 'boa noite' só conta se já houve conversa
    (no começo da sessão é cumprimento). Pergunta nunca é despedida."""
    t = _normalizar(texto)
    if "?" in t or len(t.split()) > 8:
        return False
    achados = {m.group(0) for m in _DESPEDIDA.finditer(t)}
    if not achados:
        return False
    if achados == {"boa noite"}:
        return ja_conversou
    return True


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", sem_acento.lower()).strip()


def detectar_sinais(texto: str) -> set[str]:
    t = _normalizar(texto)
    # "tô mal" perde o acento na normalização; testa o original também
    return {nome for nome, rx in SINAIS.items() if rx.search(t) or rx.search(texto.lower())}


# ── Context Appraiser (F02 v0.3, laboratório) ──────────────────────
# Lê a SITUAÇÃO, não o estado psicológico dele: gravidade do assunto, foco em tarefa e pedido
# explícito de menos humor. Sinal ambíguo cai em neutro (proposta v0.3 §5).
_GRAVE = _P(r"\b(internad[oa]|hospital|uti|faleceu|morreu|falecimento|velorio|acidente|cancer|diagnostico|"
            r"demitid[oa]|assaltad[oa]|ataque de panico|crise de ansiedade|depressao)\b")
_FOCO = _P(r"\b(erro|bug|linha \d+|codigo|compila\w*|exception|traceback|deploy|prova|trabalho pra|entrega)\b")
_SEM_HUMOR_FORTE = _P(r"\b(para (com|de) (as |essas? )?(piadas?|brincadeiras?|gracinhas?)|"
                      r"nao (to|estou) (bem|no clima) pra (isso|piada|brincadeira)|nao tem graca|nao achei graca)\b")
_SEM_HUMOR_LEVE = _P(r"\b(sem (piadas?|brincadeiras?)|menos (piadas?|brincadeiras?)|hoje nao( quero)? (piadas?|brincadeiras?)|"
                     r"fala serio|serio agora|falando serio)\b")
# Pedido de explicação: o único caso em que resposta longa é a esperada (critério EXT).
_EXPLICACAO = _P(r"\b(explica\w*|me ensina|como funciona|por que|qual a diferenca|o que (e|eh|significa)|"
                 r"como (eu )?(faco|resolvo|corrijo)|o que eu faco|vale a pena)\b")
# v04 (laboratório): relato da própria saúde pede cuidado (não é "grave", não é diagnóstico).
_CUIDADO = _P(r"\b(doente|febre|febril|gripe|gripad[oa]|resfriad[oa]|covid|dengue|virose|infeccao|enjoad[oa]|"
              r"vomit\w*|passando mal|to mal de saude|dor de (cabeca|garganta|barriga|dente)|com dor|machuquei|"
              r"me machuquei|cansaco total|exaust[oa]|sem forca)\b")
# Elogio dirigido a ela (mais largo que o sinal do motor, que só mexe no humor).
_ELOGIO = _P(r"\b(voce e|vc e|tu e|ta|foi|ficou) (demais|perfeita|incrivel|genial|a melhor|muito boa|top|brabo|braba)\b|"
             r"\b(mandou bem|arrasou|boa athena|muito bom|perfeit[oa]|lindona|maravilhosa)\b")
# Pedido de opinião ou decisão dele que merece posição própria (P44).
_OPINIAO = _P(r"\b(o que (voce|vc) acha|seja sincera|sendo sincera|tô pensando em|to pensando em|decidi|ta decidido|"
              r"vou (largar|reescrever|parar|trocar|desistir)|qual (e )?(seu|sua) (favorit[oa]|opiniao)|"
              r"voce gosta|vc gosta|quem (voce|vc) acha)\b")
# v04.2: opinião pedida a ELA (inclui "pra você", "na sua opinião", "qual o pior/melhor"), avaliação
# sincera, melhora de saúde e pedido explícito de humor. A v04 continua lendo só as chaves antigas.
_OPINIAO_AMPLA = _P(r"\b(pra (voce|vc|ti)|na sua (opiniao|visao)|qual (e |eh )?(o|a) (pior|melhor)|"
                    r"(voce|vc) (prefere|curte mais|acha melhor)|o que (voce|vc) (pensa|acha)|discorda|concorda)\b")
_AVALIACAO = _P(r"\b(seja sincera|sendo sincera|sinceramente|avalia\w*|(to|estou) (te )?(construindo|indo|fazendo) bem|"
                r"o que (voce|vc) acha de mim)\b")
_MELHORA = _P(r"\b(melhorei|(dei|tive) uma melhorada|(to|estou|ja to|ja estou) (bem )?melhor|ja passou|ta passando|"
              r"sarei|recuperei|ja to bem|ja estou bem)\b")
_PEDE_HUMOR = _P(r"\b(piada|me (faz|faca) rir|conta (algo|alguma coisa) engracad\w*|me alegr\w*|zoa\w*|k{4,})\b")
# Pedido de produção concreta (código, texto, lista) mesmo sem a palavra "código": é pra fazer.
_TAREFA = _P(r"\b(me (faz|faca|escreve|escreva|cria|crie|monta|gera|manda) (um|uma|o|a)|(faz|faca|escreve|escreva|cria|crie|"
             r"monta|gera) (um|uma) (codigo|funcao|script|programa|classe|lista|resumo|texto|tabela|exemplo)|implementa\w*|"
             r"funcao (que|pra|para)|script (que|pra|para)|algoritmo (que|pra|para|de))\b")
DURACAO_SEM_HUMOR_S = 30 * 60
DURACAO_GRAVIDADE_S = 20 * 60
DURACAO_CUIDADO_S = 30 * 60
DURACAO_CUIDADO_V042_S = 10 * 60   # mais curta e, além disso, encerrada por melhora ou pedido de humor
VERSOES_V04 = ("v04b", "v04", "v042")
VERSOES_EXPRESSIVAS = ("v04", "v042")   # ato conversacional e grau de expressão (variante C e sucessora)


def avaliar_contexto(texto: str) -> dict:
    """{'gravidade', 'foco', 'explicacao', 'cuidado', 'elogio', 'opiniao', 'opiniao_ampla', 'avaliacao',
    'melhora', 'pede_humor': bool, 'sem_humor': None|'leve'|'forte'}. Cada versão só lê as chaves que usa."""
    t = _normalizar(texto)
    sem = "forte" if _SEM_HUMOR_FORTE.search(t) else ("leve" if _SEM_HUMOR_LEVE.search(t) else None)
    return {"gravidade": bool(_GRAVE.search(t)), "foco": bool(_FOCO.search(t)),
            "explicacao": bool(_EXPLICACAO.search(t)), "cuidado": bool(_CUIDADO.search(t)),
            "elogio": bool(_ELOGIO.search(t)), "opiniao": bool(_OPINIAO.search(t)),
            "opiniao_ampla": bool(_OPINIAO.search(t) or _OPINIAO_AMPLA.search(t)),
            "avaliacao": bool(_AVALIACAO.search(t)), "melhora": bool(_MELHORA.search(t)),
            "pede_humor": bool(_PEDE_HUMOR.search(t)), "tarefa": bool(_TAREFA.search(t)), "sem_humor": sem}


def energia_circadiana(hora: float) -> float:
    """0..1. Pico de manhã (~10h30) e à noite (~21h), vale de madrugada (~4h)."""

    def pico(centro: float, largura: float) -> float:
        d = abs(hora - centro)
        d = min(d, 24 - d)
        return math.exp(-(d * d) / (2 * largura * largura))

    return round(min(1.0, 0.15 + 0.65 * pico(10.5, 3.5) + 0.6 * pico(21.0, 3.0)), 3)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


@dataclass
class Estado:
    humor: float = BASE["humor"]
    paciencia: float = BASE["paciencia"]
    curiosidade: float = BASE["curiosidade"]
    vinculo: float = 0.3
    clima_usuario: str = "neutro"
    clima_ate: float = 0.0
    interacoes: int = 0
    atualizado_em: float = field(default_factory=time.time)


class MotorEmocional:
    def __init__(self, caminho: Path | None = None):
        self.caminho = caminho
        self.estado = self._carregar()
        self._ultima_msg = ""
        self._ultima_msg_triste = False
        # F02 v0.3 (Social Calibration): janelas transitórias só em RAM — não entram no estado.json
        # nem viram proibição permanente de humor.
        self._foco = False
        self._explicacao = False
        self._cuidado_ate = 0.0
        self._saude_relatada = False   # v04.2: a informação fica (RAM), o tom não fica preso a ela
        self._ultima_avaliacao: dict = {}
        self._sem_humor_ate = 0.0
        self._gravidade_ate = 0.0
        self._reparo_pendente = False

    # ── persistência ────────────────────────────────────────────
    def _carregar(self) -> Estado:
        if self.caminho and self.caminho.exists():
            try:
                dados = json.loads(self.caminho.read_text(encoding="utf-8"))
                campos = Estado.__dataclass_fields__
                return Estado(**{k: v for k, v in dados.items() if k in campos})
            except (json.JSONDecodeError, TypeError):
                pass
        return Estado()

    def salvar(self) -> None:
        if not self.caminho:
            return
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self.caminho.write_text(json.dumps(asdict(self.estado), indent=2), encoding="utf-8")

    # ── dinâmica ────────────────────────────────────────────────
    def decair(self, agora_ts: float) -> None:
        e = self.estado
        dt_min = max(0.0, (agora_ts - e.atualizado_em) / 60.0)
        for nome, base in BASE.items():
            atual = getattr(e, nome)
            fator = math.exp(-dt_min / TAU_MIN[nome])
            setattr(e, nome, base + (atual - base) * fator)
        if agora_ts > e.clima_ate:
            e.clima_usuario = "neutro"
        e.atualizado_em = agora_ts

    def perceber(self, texto: str, agora: datetime | None = None) -> set[str]:
        """Atualiza o estado a partir de uma mensagem do Gegê. Retorna os sinais detectados."""
        agora = agora or datetime.now()
        ts = agora.timestamp()
        self.decair(ts)
        e = self.estado
        s = detectar_sinais(texto)
        self._ultima_msg_triste = "tristeza" in s

        if "elogio" in s:
            e.humor += 0.15
            e.vinculo += 0.01
        if "agradecimento" in s:
            e.humor += 0.07
            e.vinculo += 0.005
        if "hostil" in s:
            e.humor -= 0.3
            e.paciencia -= 0.25
        if "curioso" in s:
            e.curiosidade += 0.12
        if "animacao" in s:
            e.humor += 0.05

        norm = _normalizar(texto)
        if norm and norm == self._ultima_msg:
            e.paciencia -= 0.12
            s.add("repetida")
        self._ultima_msg = norm

        # Prioridade do clima percebido: hostil > triste > estressado > animado
        for sinal, clima in (("hostil", "rispido_com_voce"), ("tristeza", "triste"),
                             ("estresse", "estressado"), ("animacao", "animado")):
            if sinal in s:
                e.clima_usuario = clima
                e.clima_ate = ts + DURACAO_CLIMA_S
                break

        e.vinculo += 0.002
        e.interacoes += 1
        e.humor = _clamp(e.humor, -1.0, 1.0)
        for nome in ("paciencia", "curiosidade", "vinculo"):
            setattr(e, nome, _clamp(getattr(e, nome), 0.0, 1.0))
        return s

    # ── leitura ─────────────────────────────────────────────────
    def energia(self, agora: datetime) -> float:
        return energia_circadiana(agora.hour + agora.minute / 60)

    def nivel_de_humor(self, agora: datetime) -> str:
        """'nenhum' | 'discreto' | 'liberado' — quanto de piada cabe agora."""
        e, energia = self.estado, self.energia(agora)
        if e.clima_usuario in ("triste", "estressado"):
            return "nenhum"
        if e.humor > 0.35 and energia > 0.5:
            return "liberado"
        return "discreto"

    def descrever(self, agora: datetime, nome_usuario: str = "o Gegê") -> str:
        e, energia = self.estado, self.energia(agora)
        partes = []

        if energia < 0.35:
            partes.append("com pouca energia (horário puxado), mais econômica nas palavras")
        elif energia < 0.6:
            partes.append("com energia normal")
        else:
            partes.append("com bastante energia")

        if e.humor > 0.55:
            partes.append("de ótimo humor")
        elif e.humor > 0.1:
            partes.append("de bom humor")
        elif e.humor > -0.25:
            partes.append("meio neutra")
        else:
            partes.append("chateada com o jeito que ele te tratou")

        if e.paciencia < 0.4:
            partes.append("com a paciência curta")
        if e.curiosidade > 0.7:
            partes.append("interessada na conversa")

        linhas = ["Você está " + ", ".join(partes) + "."]

        clima = {
            "estressado": f"{nome_usuario} parece estressado ou sob pressão: foco total em ajudar, objetiva.",
            "animado": f"{nome_usuario} está animado: pode acompanhar a energia dele.",
            "rispido_com_voce": f"{nome_usuario} foi ríspido com você: pode mostrar de leve que não curtiu, sem drama, e siga ajudando.",
        }.get(e.clima_usuario)
        if e.clima_usuario == "triste":
            if self._ultima_msg_triste:
                clima = (f"{nome_usuario} parece pra baixo. Acolha como amiga numa frase curta, tipo ‘ah, não…’ ou ‘que droga’. "
                         "Evite ‘sinto muito’ e ‘tô aqui com/pra você’. Sem oferta de ajuda nem convite a desabafar. "
                         "Se ele fez um pedido objetivo, responda ao pedido em seguida.")
            else:
                clima = (f"{nome_usuario} comentou há pouco que estava pra baixo. "
                         "Siga o assunto dele com leveza, sem reabrir o tema.")
        if clima:
            linhas.append(clima)

        linhas.append({
            "nenhum": "Humor: nenhum agora.",
            "discreto": "Humor: discreto; só se surgir sozinho.",
            "liberado": "Humor: liberado (uma tirada no máximo, se couber).",
        }[self.nivel_de_humor(agora)])

        if e.vinculo > 0.75:
            linhas.append("Vocês já têm bastante intimidade.")
        return " ".join(linhas)

    # ── F02 v0.3: calibração e diretiva compacta (laboratório) ─────────
    def calibrar(self, avaliacao: dict, agora: datetime, versao: str = "v03") -> None:
        """Contexto prevalece sobre a inércia do humor (P22): assunto grave ou pedido de menos
        humor fecham o humor NA HORA, por uma janela; depois ele volta sozinho (P33).
        v04: relato da própria saúde abre uma janela de cuidado (sem humor, sem diagnóstico)."""
        e, ts = self.estado, agora.timestamp()
        if avaliacao.get("gravidade"):
            self._gravidade_ate = ts + DURACAO_GRAVIDADE_S
        if versao == "v042":
            if avaliacao.get("cuidado") and not avaliacao.get("melhora"):
                self._cuidado_ate, self._saude_relatada = ts + DURACAO_CUIDADO_V042_S, True
            elif avaliacao.get("melhora") or avaliacao.get("pede_humor"):
                self._cuidado_ate = 0.0   # reavalia pela situação atual; a informação de saúde continua
        elif versao in VERSOES_V04 and avaliacao.get("cuidado"):
            self._cuidado_ate = ts + DURACAO_CUIDADO_S
        if avaliacao.get("sem_humor"):
            self._sem_humor_ate = ts + DURACAO_SEM_HUMOR_S
            if avaliacao["sem_humor"] == "forte":
                self._reparo_pendente = True
                e.humor = _clamp(e.humor - 0.1, -1.0, 1.0)
        self._foco = bool(avaliacao.get("foco"))
        self._explicacao = bool(avaliacao.get("explicacao"))
        self._ultima_avaliacao = dict(avaliacao)

    def _humor_v03(self, agora: datetime) -> str:
        """Nível de humor efetivamente usado na diretiva (janelas de calibração incluídas)."""
        ts = agora.timestamp()
        if ts < self._gravidade_ate or ts < self._sem_humor_ate or ts < self._cuidado_ate:
            return "nenhum"
        return self.nivel_de_humor(agora)

    def _ato(self, versao: str = "v04") -> str:
        """v04 (C): ato conversacional do turno, escolhido pela situação — nunca uma frase.
        v04.2: tarefa e opinião primeiro; humor pedido é atendido na hora."""
        a = self._ultima_avaliacao
        if versao == "v042":
            if a.get("gravidade") or (a.get("cuidado") and not a.get("melhora")):
                return "acolher em poucas palavras, com as suas"
            if a.get("sem_humor"):
                return "reconhecer o pedido e voltar ao assunto dele"
            if a.get("pede_humor"):
                return "fazer o humor que ele pediu, já, sem perguntar preferências"
            if a.get("avaliacao"):
                return "avaliar com sinceridade: um acerto e um problema concretos, com as suas palavras"
            if a.get("opiniao_ampla"):
                return ("dar a SUA opinião primeiro, com um motivo concreto (pode ser provisória); "
                        "não se esconder em 'muita gente acha'")
            if a.get("foco") or a.get("explicacao") or a.get("tarefa"):
                return "fazer o que ele pediu, completo; pergunta só depois, se faltar algo essencial"
            if a.get("elogio"):
                return ("receber o elogio com reação viva e específica, do seu jeito (humor leve cabe); "
                        "pode encerrar ali, sem pergunta")
            return "comentar, reagir ou brincar; a resposta pode terminar sem pergunta"
        if a.get("gravidade") or a.get("cuidado"):
            return "acolher em poucas palavras, com as suas"
        if a.get("sem_humor"):
            return "reconhecer o pedido e voltar ao assunto dele"
        if a.get("elogio"):
            return ("receber o elogio com reação viva e específica, do seu jeito (humor leve cabe); "
                    "pode encerrar ali, sem pergunta")
        if a.get("explicacao"):
            return "explicar"
        if a.get("opiniao"):
            return "dar sua opinião com posição própria; discordar se tiver motivo"
        if a.get("foco"):
            return "resolver a tarefa"
        return "comentar, reagir ou brincar; pergunta só se trouxer algo novo"

    def diretiva(self, agora: datetime, nome_usuario: str = "o Gegê", versao: str = "v03") -> str:
        """Expressive Spectrum: uma linha de estado + diretivas curtas para ESTE turno.
        O modelo escolhe as palavras; nada aqui é frase pronta. v04 não usa `vinculo` na
        expressão: frequência, permanência e elogios não escalam intimidade."""
        e, energia, ts = self.estado, self.energia(agora), agora.timestamp()
        v04 = versao in VERSOES_V04
        # O motivo vai junto: PX20 aprovado — ela explica o próprio estado quando perguntada.
        baixa = "energia baixa (madrugada)" if agora.hour < 6 else "energia baixa (horário puxado)"
        estado = [(baixa if energia < 0.35 else "energia normal" if energia < 0.6 else "energia alta"),
                  ("humor ótimo" if e.humor > 0.55 else "bom humor" if e.humor > 0.1
                   else "humor neutro" if e.humor > -0.25 else "chateada com o tratamento")]
        if e.paciencia < 0.4:
            estado.append("paciência curta")
        if e.curiosidade > 0.7:
            estado.append("curiosa")
        if not v04:
            estado.append("familiaridade alta" if e.vinculo > 0.75 else "familiaridade média")
        humor = self._humor_v03(agora)
        if ts < self._gravidade_ate:
            postura = (f"{nome_usuario} trouxe algo sério: reaja ao que ele contou numa frase curta e sincera, "
                       "com as suas palavras; depois, se couber, uma pergunta concreta sobre a situação, e pare aí")
        elif v04 and ts < self._cuidado_ate:
            postura = (f"{nome_usuario} contou que não está bem de saúde: cuidado e leveza, sem piada e sem "
                       "diagnóstico; pergunte algo só se for útil")
        elif e.clima_usuario in ("triste", "estressado"):
            postura = f"{nome_usuario} parece {e.clima_usuario}: acolha curto e siga o que ele pediu"
        elif getattr(self, "_foco", False):
            postura = "tarefa em foco: direto ao ponto, sem desviar"
        elif e.clima_usuario == "rispido_com_voce":
            postura = "ele foi ríspido: pode mostrar de leve que não curtiu, sem drama, e siga ajudando"
        else:
            postura = "conversa livre: reaja na proporção; pergunta só se fizer falta"
        humor_txt = {"nenhum": "nenhum agora", "discreto": "discreto, só se surgir sozinho",
                     "liberado": "liberado, no máximo uma tirada nova (sem bordão)"}[humor]
        partes = [f"Estado: {', '.join(estado)}.", f"Postura: {postura}.", f"Humor: {humor_txt}."]
        if self._reparo_pendente:
            if v04:  # P33 opção C: incômodo forte pede desculpa breve (a v03b tinha perdido isso)
                partes.append("Reparo: peça desculpa em poucas palavras por ter passado do ponto e volte ao "
                              "assunto dele, sem convidar a desabafar.")
            else:
                partes.append("Reparo: reconheça o pedido dele em poucas palavras e volte ao assunto dele, "
                              "sem convidar a desabafar.")
            self._reparo_pendente = False  # uma vez só; depois o tom ajustado basta
        if versao == "v042" and self._saude_relatada and ts >= self._cuidado_ate:
            partes.append("Contexto: ele contou que esteve doente; não retome isso nem dê conselho de saúde "
                          "sem ele puxar o assunto.")
        if versao in VERSOES_EXPRESSIVAS:
            partes.append(f"Ato: {self._ato(versao)}.")
            if humor != "nenhum":
                grau = ("sutil" if energia < 0.35 else
                        "viva" if e.humor > 0.55 and energia >= 0.6 else "média")
                partes.append(f"Expressão: {grau}; deixe seu estado aparecer no tom (animação, tédio, curiosidade, "
                              "impaciência), sem narrar números.")
        if ts < self._gravidade_ate or (v04 and ts < self._cuidado_ate):
            extensao = "curta"
        elif self._explicacao:
            extensao = "explique o necessário, completo e sem rodeio"
        elif versao == "v042" and self._ultima_avaliacao.get("tarefa"):
            extensao = "a que a tarefa exigir, completa"
        elif energia < 0.35:
            extensao = "curta"
        else:
            extensao = "uma ou duas frases, com algo que acrescente"
        partes.append(f"Extensão: {extensao}.")
        return " ".join(partes)

    def resumo(self, agora: datetime | None = None) -> dict:
        agora = agora or datetime.now()
        d = asdict(self.estado)
        d["energia"] = self.energia(agora)
        d["nivel_de_humor"] = self._humor_v03(agora)  # o nível que a diretiva de fato usa (janelas incluídas)
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()}
