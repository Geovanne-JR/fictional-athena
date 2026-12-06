"""
F07 (EXPERIMENTAL, desligada por padrão; só dados sintéticos) — Fio de Ariadne: tarefas e objetivos DECLARADOS
pelo usuário (F-ADR-010, propostas Claude × Codex).

- `decidir_tarefa(texto, ctx)`: decisão DETERMINÍSTICA da mensagem inteira (sem o modelo). Pedido ambíguo,
  condicional, misto, citado, com tema sensível ou dado protegido NÃO altera nada.
- `Tarefas(armazem)`: as tarefas moram no MESMO armazém canônico (`memoria.db`, esquema v4), com a MESMA trava
  (`BEGIN IMMEDIATE`), a MESMA classificação de proteção (`Armazem._classificar`) e a mesma proveniência
  estruturada (`origens`: turno, tipo, canal, HMAC do texto sanitizado). Proveniência por CAMPO vigente.
- Toda operação devolve `Resultado` (CONFIRMADO só depois do COMMIT, com evidência `tarefa`); confirmação perdida
  vira PENDENTE "indeterminado" depois de conferir no banco.
Nada aqui notifica, agenda, sincroniza ou executa ação externa.
"""
from __future__ import annotations

import re
import secrets
import sqlite3
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from . import lexico, privacidade
from .persistencia import Armazem, LeituraDeMemoria, _falha, _um
from .resultado import Desfecho, Resultado

NOME = "tarefas"
OPERACOES = ("criar", "listar", "pendencias", "atualizar", "concluir", "cancelar", "iniciar", "retomar",
             "explicar", "apagar")
MUTANTES = frozenset({"criar", "atualizar", "concluir", "cancelar", "iniciar", "apagar"})
ABERTAS = ("aberta", "em_andamento")
PRIORIDADES = ("baixa", "media", "alta")
MAX_TITULO, MAX_PROJETO = 120, 60
DIAS_PROXIMOS = 3                 # "prazo próximo" = vence em até 3 dias
LIMITE_LISTA = 20

def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).split())


# ── decisão (gramática da mensagem inteira) ──────────────────────────────────
_PREFIXO = r"^(?:(?:athena|ei|oi)[,!]?\s+)?(?:(?:por favor|pode|poderia|você pode|vc pode)[,]?\s+)?"
_ART = r"(?:a\s+|uma\s+|nova\s+|uma nova\s+)?"
_REF = r"(?P<ref>#?\d{1,6}|\"[^\"]{1,120}\"|“[^”]{1,120}”|.{1,120}?)"
_PADROES: list[tuple[str, re.Pattern]] = [
    ("criar", re.compile(_PREFIXO + r"(?:cria|crie|criar|adiciona|adicione|registra|registre|anota|anote)\s+"
                         + _ART + r"tarefa\b[:\s]+(?P<resto>.+)$", re.I | re.S)),
    ("atualizar", re.compile(_PREFIXO + r"(?:muda|mude|mudar|altera|altere|alterar|atualiza|atualize|troca|troque|"
                             r"define|defina|coloca|coloque)\s+(?:o\s+|a\s+)?(?P<campo>prazo|prioridade|projeto)\s+"
                             r"da\s+tarefa\s+" + _REF + r"\s+(?:para|pra|como)\s+(?P<valor>.+)$", re.I | re.S)),
    ("atualizar_mover", re.compile(_PREFIXO + r"(?:move|mova|mover|passa|passe)\s+(?:a\s+)?tarefa\s+" + _REF
                                   + r"\s+(?:para|pra)\s+o\s+projeto\s+(?P<valor>.+)$", re.I | re.S)),
    ("concluir", re.compile(_PREFIXO + r"(?:conclui|concluir|conclua|finaliza|finalize|"
                            r"marca como (?:feita|conclu[ií]da))\s+(?:a\s+)?tarefa\s+" + _REF + r"$", re.I | re.S)),
    ("cancelar", re.compile(_PREFIXO + r"(?:cancela|cancele|cancelar)\s+(?:a\s+)?tarefa\s+" + _REF + r"$", re.I | re.S)),
    ("iniciar", re.compile(_PREFIXO + r"(?:come[cç]a|comece|come[cç]ar|inicia|inicie)\s+(?:a\s+)?tarefa\s+"
                           + _REF + r"$", re.I | re.S)),
    ("apagar", re.compile(_PREFIXO + r"(?:apaga|apague|apagar|esquece|esque[cç]a|esquecer|remove|remova|exclui|exclua|"
                          r"deleta|delete)\s+(?:a\s+)?tarefa\s+" + _REF + r"$", re.I | re.S)),
    ("explicar", re.compile(_PREFIXO + r"(?:de onde veio|explica|explique|origem d)(?:a)?\s+(?:a\s+)?tarefa\s+"
                            + _REF + r"\??$", re.I | re.S)),
    ("retomar_tarefa", re.compile(_PREFIXO + r"(?:retoma|retome|retomar)\s+(?:a\s+)?tarefa\s+" + _REF + r"$",
                                  re.I | re.S)),
    ("retomar", re.compile(_PREFIXO + r"(?:onde (?:[ée] que )?(?:eu )?parei|retoma|retome|retomar|o que eu estava fazendo)"
                           r"(?:\s+(?:n?o\s+)?projeto\s+(?P<projeto>.{1,60}?))?\s*\??$", re.I | re.S)),
    ("pendencias", re.compile(_PREFIXO + r"(?:quais (?:s[aã]o )?(?:as )?(?:minhas )?pend[eê]ncias|(?:minhas )?pend[eê]ncias|"
                              r"o que (?:est[aá]|t[aá]) pendente|o que (?:est[aá]|t[aá]) atrasado|tarefas atrasadas|"
                              r"o que vence (?:hoje|amanh[aã]|essa semana|esta semana))\s*\??$", re.I | re.S)),
    ("listar", re.compile(_PREFIXO + r"(?:(?:quais|qual) (?:s[aã]o )?|lista |liste |listar |mostra |mostre |me mostra |"
                          r"ver )?(?:as |minhas |as minhas )?tarefas(?P<filtro>\s+(?:abertas|conclu[ií]das|"
                          r"canceladas|todas))?(?:\s+(?:do|no)\s+projeto\s+(?P<projeto>.{1,60}?))?\s*\??$",
                          re.I | re.S)),
]
_MODIFICADOR = re.compile(r"\s+(?:(?:no|do|para o|pro)\s+)?(?P<chave>projeto|at[eé]|prazo|com prazo|prioridade|"
                          r"com prioridade)\b[:\s]*", re.I)
_IMPEDE = frozenset({lexico.TipoEvidencia.HIPOTESE, lexico.TipoEvidencia.CONDICAO_FUTURA,
                     lexico.TipoEvidencia.RETRATACAO, lexico.TipoEvidencia.CITACAO})
_PREPOSICAO = re.compile(r"^(?:de|da|do|das|dos)\b", re.I)
_ASPAS = re.compile(r"\"[^\"]*\"|“[^”]*”")
# Comando de tarefa ENTERRADO na mensagem ("se der, cria tarefa X"): reconhecido para ser RECUSADO com motivo (o
# usuário fica sabendo que nada foi criado) — nunca executado nem entregue ao modelo para "fingir" que fez.
_COMANDO_EMBUTIDO = re.compile(r"\b(?:cria|crie|criar|adiciona|adicione|registra|registre|conclui|concluir|cancela|"
                               r"cancelar|apaga|apagar|exclui|excluir|muda|mudar|move|mover)\s+(?:a\s+|uma\s+|nova\s+)?"
                               r"tarefa\b", re.I)
_OUTRO_PEDIDO = re.compile(r"\b(?:e|depois)\s+(?:pesquisa|pesquise|busca|busque|procura|procure|abre|abra|lê|leia|"
                           r"anota que|esquece que|manda|mande|envia|envie|cria|crie|conclui|conclua|cancela|cancele|"
                           r"apaga|apague|exclui|exclua|muda|mude|move|mova)\b", re.I)
# Relato no passado ("terminei a tarefa #3") não é ORDEM (Codex): reconhecido, nada muda, e a resposta orienta.
_RELATO = re.compile(r"^(?:(?:athena|ei|oi)[,!]?\s+)?(?:eu\s+)?(?:j[aá]\s+)?(?P<verbo>terminei|finalizei|conclu[íÍ]|"
                     r"comecei|iniciei|cancelei|apaguei)\s+(?:a\s+)?tarefa\b", re.I)
# Pedido educado em forma de pergunta ("você poderia criar a tarefa X?"): reconhecido e RETIDO (não vai ao modelo).
_EDUCADO = re.compile(r"\b(?:pode|poderia|consegue|conseguiria|d[aá] pra|daria pra)\b", re.I)
_VERBO_RELATO = {"terminei": "concluir", "finalizei": "concluir", "conclui": "concluir", "comecei": "iniciar",
                 "iniciei": "iniciar", "cancelei": "cancelar", "apaguei": "apagar"}


@dataclass(frozen=True)
class DecisaoTarefa:
    pedido: bool                       # a mensagem é um comando de tarefa (reconhecido = respondido aqui)
    permitido: bool = False
    operacao: str = ""
    motivo: str = ""                   # rótulo estável, nunca o valor
    ref: str = field(default="", repr=False)
    titulo: str = field(default="", repr=False)
    projeto: str = field(default="", repr=False)
    prazo: str = ""                    # ISO; o valor dito foi resolvido e é mostrado de volta
    prazo_dito: str = field(default="", repr=False)
    prioridade: str = ""
    campo: str = ""
    filtro: str = ""


def _sem_aspas(s: str) -> str:
    s = s.strip().rstrip(".!").strip()
    if len(s) >= 2 and s[0] in "\"“" and s[-1] in "\"”":
        return s[1:-1].strip()
    return s


_DIAS = {"segunda": 0, "segunda-feira": 0, "terca": 1, "terca-feira": 1, "quarta": 2, "quarta-feira": 2,
         "quinta": 3, "quinta-feira": 3, "sexta": 4, "sexta-feira": 4, "sabado": 5, "domingo": 6}


def resolver_prazo(dito: str, hoje: date) -> str | None:
    """Prazo DITO pelo usuário → data ISO. Ilegível → None (nunca inventa). Dia da semana = a próxima ocorrência
    (nunca hoje)."""
    t = _norm(dito).strip(" .!").removeprefix("o dia ").removeprefix("dia ").removeprefix("a ").removeprefix("o ")
    if t == "hoje":
        return hoje.isoformat()
    if t == "amanha":
        return (hoje + timedelta(days=1)).isoformat()
    if t == "depois de amanha":
        return (hoje + timedelta(days=2)).isoformat()
    t2 = t.removeprefix("proxima ").removeprefix("proximo ")
    if t2 in _DIAS:
        dias = (_DIAS[t2] - hoje.weekday()) % 7 or 7
        return (hoje + timedelta(days=dias)).isoformat()
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t) or None
    try:
        if m:
            return date(int(m[1]), int(m[2]), int(m[3])).isoformat()
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2}|\d{4}))?", t)
        if m:
            ano = int(m[3]) + (2000 if m[3] and len(m[3]) == 2 else 0) if m[3] else hoje.year
            d = date(ano, int(m[2]), int(m[1]))
            if not m[3] and d < hoje:
                d = date(ano + 1, d.month, d.day)        # "10/01" dito em dezembro = o próximo 10/01
            return d.isoformat()
    except ValueError:
        return None
    return None


def _modificadores(resto: str, hoje: date) -> tuple[dict, str]:
    """Título (antes do 1º modificador) e modificadores. Devolve ({...}, motivo_de_recusa)."""
    resto = resto.strip()
    if resto[:1] in "\"“":
        fecha = "\"" if resto[0] == "\"" else "”"
        fim = resto.find(fecha, 1)
        if fim == -1:
            return {}, "titulo_invalido"
        titulo, depois = resto[1:fim].strip(), resto[fim + 1:]
        if depois.strip() and not _MODIFICADOR.match(" " + depois.lstrip()):
            return {}, "titulo_invalido"
        partes = list(_MODIFICADOR.finditer(" " + depois.lstrip()))
        texto = " " + depois.lstrip()
    else:
        texto = " " + resto
        partes = list(_MODIFICADOR.finditer(texto))
        titulo = texto[:partes[0].start()].strip() if partes else texto.strip()
    saida: dict = {"titulo": titulo.strip().rstrip(".!").strip()}
    for i, m in enumerate(partes):
        valor = texto[m.end():partes[i + 1].start() if i + 1 < len(partes) else len(texto)].strip().rstrip(".!").strip()
        chave = _norm(m.group("chave")).replace("com ", "")
        chave = "prazo" if chave in ("ate", "prazo") else chave
        if chave in saida or not valor:
            return {}, "modificador_invalido"
        if chave == "projeto":
            valor = _sem_aspas(valor)
            if _PREPOSICAO.match(valor):
                return {}, "projeto_ambiguo"                # "terminar projeto de química": use aspas
            saida["projeto"] = valor
        elif chave == "prioridade":
            p = _norm(valor)
            if p not in PRIORIDADES:
                return {}, "prioridade_invalida"
            saida["prioridade"] = p
        else:
            iso = resolver_prazo(valor, hoje)
            if iso is None:
                return {}, "prazo_ilegivel"
            saida["prazo"], saida["prazo_dito"] = iso, valor
    return saida, ""


def _campo_ok(valor: str, limite: int, analise_listas: dict, registro) -> str:
    if not valor or len(valor) > limite or "\n" in valor:
        return "titulo_invalido"
    palavras = tuple(_norm(valor).replace("-", " ").split())
    if any(tuple(palavras[k:k + len(t)]) == t for t in analise_listas.get("temas_sensiveis", ())
           for k in range(len(palavras))):
        return "tema_sensivel"
    if privacidade.reconhecer(valor, registro):
        return "dado_protegido"
    return ""


def decidir_tarefa(texto: object, ctx: object, hoje: date | None = None) -> DecisaoTarefa:
    """Política da Ariadne. Qualquer falha fecha (nada é alterado). Não grava nada (quem grava é `Tarefas`)."""
    if not isinstance(texto, str) or "tarefa" not in _norm(texto) and "pendenc" not in _norm(texto) \
            and "parei" not in _norm(texto) and "pendente" not in _norm(texto) and "atrasad" not in _norm(texto) \
            and "retom" not in _norm(texto) and "estava fazendo" not in _norm(texto) and "vence" not in _norm(texto):
        return DecisaoTarefa(False)
    limpo = texto.strip()
    relato = _RELATO.match(limpo)
    if relato:
        return DecisaoTarefa(True, operacao=_VERBO_RELATO[_norm(relato.group("verbo"))], motivo="relato")
    op, m = next(((o, p.match(limpo)) for o, p in _PADROES if p.match(limpo)), ("", None))
    if m is None:
        embutido = _COMANDO_EMBUTIDO.search(limpo)
        if embutido and "?" in limpo and _EDUCADO.search(limpo[:embutido.start()]):
            verbo = _norm(embutido.group(0).split()[0])
            return DecisaoTarefa(True, operacao="criar" if verbo.startswith(("cri", "adicion", "registr")) else
                                 "atualizar", motivo="pergunta")
        if not embutido or "?" in limpo:
            return DecisaoTarefa(False)        # pergunta sobre tarefas ("como crio uma tarefa no Jira?") é conversa
        try:
            analise = lexico.analisar(_ASPAS.sub("x", limpo))
            condicional = analise.disponivel and any(e.tipo in _IMPEDE for e in analise.evidencias)
        except Exception:  # noqa: BLE001
            condicional = False
        verbo = _norm(embutido.group(0).split()[0])
        operacao = next((o for o, prefixos in (("criar", ("cri", "adicion", "registr")), ("concluir", ("conclu",)),
                                                ("cancelar", ("cancel",)), ("apagar", ("apag", "exclu")),
                                                ("atualizar", ("mud", "mov"))) if verbo.startswith(prefixos)), "criar")
        return DecisaoTarefa(True, operacao=operacao, motivo="mensagem_condicional" if condicional else "preambulo")
    hoje = hoje or date.today()
    operacao = {"atualizar_mover": "atualizar", "retomar_tarefa": "retomar"}.get(op, op)
    try:
        if not isinstance(ctx, privacidade.ContextoTurno) or not ctx.vigente:
            return DecisaoTarefa(True, operacao=operacao, motivo="sem_contexto")
        if operacao in MUTANTES:
            # O texto entre aspas é o TÍTULO (sintaxe nossa), não citação: fica mascarado na análise.
            analise = lexico.analisar(_ASPAS.sub("x", limpo))
            if not analise.disponivel:
                return DecisaoTarefa(True, operacao=operacao, motivo="lexico_indisponivel")
            if "?" in limpo:
                return DecisaoTarefa(True, operacao=operacao, motivo="pergunta")
            if _OUTRO_PEDIDO.search(_ASPAS.sub("x", limpo)):          # antes da condição: motivo mais preciso
                return DecisaoTarefa(True, operacao=operacao, motivo="pedido_misto")
            # Hipótese/condição/retratação/citação só importam onde há TEXTO LIVRE (criar, atualizar). Nas operações
            # por referência a gramática é a mensagem inteira e o verbo ("cancela", "apaga") não é retratação.
            if operacao in ("criar", "atualizar") and any(e.tipo in _IMPEDE for e in analise.evidencias):
                return DecisaoTarefa(True, operacao=operacao, motivo="mensagem_condicional")
            if _OUTRO_PEDIDO.search(_ASPAS.sub("x", limpo)):
                return DecisaoTarefa(True, operacao=operacao, motivo="pedido_misto")
            listas = analise.recursos.listas
            registro = ctx.registro.aprender(texto)
        else:
            listas, registro = {}, ctx.registro
        g = m.groupdict()
        if operacao == "criar":
            mods, motivo = _modificadores(g["resto"], hoje)
            if motivo:
                return DecisaoTarefa(True, operacao=operacao, motivo=motivo)
            # B1 (Codex): texto livre FORA das aspas não pode trazer outro comando de tarefa
            livres = [mods.get("projeto", "")] + ([] if g["resto"].lstrip()[:1] in "\"“" else [mods["titulo"]])
            if any(_COMANDO_EMBUTIDO.search(x) or re.search(r"\btarefas?\b", x, re.I) for x in livres if x):
                return DecisaoTarefa(True, operacao=operacao, motivo="pedido_misto")
            for campo, limite in (("titulo", MAX_TITULO), ("projeto", MAX_PROJETO)):
                if campo in mods and (problema := _campo_ok(mods[campo], limite, listas, registro)):
                    return DecisaoTarefa(True, operacao=operacao, motivo=problema)
            return DecisaoTarefa(True, True, operacao, "ok", titulo=mods["titulo"], projeto=mods.get("projeto", ""),
                                 prazo=mods.get("prazo", ""), prazo_dito=mods.get("prazo_dito", ""),
                                 prioridade=mods.get("prioridade", ""))
        ref = _sem_aspas(g.get("ref") or "")
        if operacao == "atualizar":
            campo = "projeto" if op == "atualizar_mover" else _norm(g["campo"])
            valor = _sem_aspas(g["valor"])
            if campo == "prazo":
                iso = resolver_prazo(valor, hoje)
                if iso is None:
                    return DecisaoTarefa(True, operacao=operacao, motivo="prazo_ilegivel")
                return DecisaoTarefa(True, True, operacao, "ok", ref=ref, campo=campo, prazo=iso, prazo_dito=valor)
            if campo == "prioridade":
                if _norm(valor) not in PRIORIDADES:
                    return DecisaoTarefa(True, operacao=operacao, motivo="prioridade_invalida")
                return DecisaoTarefa(True, True, operacao, "ok", ref=ref, campo=campo, prioridade=_norm(valor))
            if problema := _campo_ok(valor, MAX_PROJETO, listas, registro):
                return DecisaoTarefa(True, operacao=operacao, motivo=problema)
            return DecisaoTarefa(True, True, operacao, "ok", ref=ref, campo=campo, projeto=valor)
        if operacao in ("listar", "retomar") and g.get("projeto"):
            return DecisaoTarefa(True, True, operacao, "ok", ref=ref, projeto=_sem_aspas(g["projeto"]),
                                 filtro=_norm(g.get("filtro") or "").strip())
        if operacao in ("concluir", "cancelar", "iniciar", "apagar", "explicar") or (operacao == "retomar" and ref):
            if not ref:
                return DecisaoTarefa(True, operacao=operacao, motivo="sem_alvo")
            return DecisaoTarefa(True, True, operacao, "ok", ref=ref)
        return DecisaoTarefa(True, True, operacao, "ok", filtro=_norm(g.get("filtro") or "").strip())
    except Exception:  # noqa: BLE001 — classificação quebrada nunca altera nada
        return DecisaoTarefa(True, operacao=operacao, motivo="classificacao_falhou")


# ── armazém (extensão do armazém canônico: mesmo banco, mesma trava, mesma chave) ──
class Tarefas:
    def __init__(self, armazem: Armazem) -> None:
        self.arm = armazem

    # utilitários sob a trava
    def _transacao(self):
        return _Transacao(self.arm.db, self.arm._queda, self.arm.fechar)

    def _recibo(self, operacao: str, tarefa: int, agora: float) -> None:
        """Recibo da operação na MESMA transação (só id aleatório, id da tarefa e hora; nenhum valor pessoal)."""
        self.arm.db.execute("DELETE FROM recibos WHERE criado < ?", (agora - 86400,))
        self.arm.db.execute("INSERT INTO recibos(operacao, tarefa_id, criado) VALUES (?,?,?)", (operacao, tarefa, agora))

    def _conferir(self, operacao: str, dados: dict) -> Resultado:
        """Confirmação perdida no COMMIT: consulta o RECIBO desta operação antes de qualquer nova escrita (Codex)."""
        try:
            with self._transacao():
                linha = _um(self.arm.db.execute("SELECT tarefa_id FROM recibos WHERE operacao=?", (operacao,)))
        except Exception:  # noqa: BLE001
            return Resultado(NOME, Desfecho.PENDENTE, {}, "indeterminado")
        if linha:
            return Resultado(NOME, Desfecho.CONFIRMADO, {**dados, "tarefa": linha[0]}, "verificado_apos_erro",
                             evidencias=frozenset({"tarefa"}))
        return Resultado(NOME, Desfecho.FALHOU, {}, "nao_gravada")

    def _origem(self, turno: str, canal: str, origem_limpa: str) -> int:
        return self.arm.db.execute("INSERT INTO origens(turno, tipo, canal, texto_hmac, criado) VALUES (?,?,?,?,?)",
                                   (turno, "pedido_explicito", canal, self.arm._hmac("origem-v1", origem_limpa),
                                    time.time())).lastrowid

    def _resolver(self, ref: str, estados: tuple[str, ...] | None = None) -> tuple[int | None, str]:
        """#id/número → essa tarefa; título → só se for ÚNICO (entre as do estado pedido). (id, motivo)."""
        db = self.arm.db
        r = ref.strip().lstrip("#")
        if r.isdigit():
            linhas = db.execute("SELECT id, estado FROM tarefas WHERE id=?", (int(r),)).fetchall()
        else:   # identidade no conjunto INTEIRO (Codex): o estado não desempata nome repetido
            linhas = db.execute("SELECT id, estado FROM tarefas WHERE titulo_norm=?", (_norm(r),)).fetchall()
        if not linhas:
            return None, "nao_encontrada"
        if len(linhas) > 1:
            return None, "ambigua"
        tid, estado = linhas[0]
        if estados and estado not in estados:
            return None, "estado_invalido"
        return tid, ""

    def _validar(self, campos: tuple[str, ...], origem: str, turno: str, canal: str) -> Resultado | str:
        if not self.arm.aberto:
            return self.arm._indisponivel()
        if not re.fullmatch(r"[0-9a-f]{1,32}", turno or "") or canal not in ("terminal", "web", "teste"):
            return Resultado(NOME, Desfecho.RECUSADO, {}, "campos_invalidos")
        try:
            veredito, origem_limpa = self.arm._classificar(tuple(c for c in campos if c), origem)
        except Exception:  # noqa: BLE001
            return Resultado(NOME, Desfecho.RECUSADO, {}, "classificacao_falhou")
        if veredito != "ok":
            return Resultado(NOME, Desfecho.RECUSADO, {}, veredito)
        return origem_limpa

    # ── escrita ──
    def criar(self, titulo: str, *, projeto: str = "", prazo: str = "", prioridade: str = "", origem: str,
              turno: str, canal: str = "teste") -> Resultado:
        if not (isinstance(titulo, str) and 0 < len(titulo.strip()) <= MAX_TITULO) or len(projeto) > MAX_PROJETO \
                or prioridade not in ("", *PRIORIDADES) or (prazo and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", prazo)):
            return Resultado(NOME, Desfecho.RECUSADO, {}, "campos_invalidos")
        v = self._validar((titulo, projeto), origem, turno, canal)
        if isinstance(v, Resultado):
            return v
        agora, op = time.time(), secrets.token_hex(16)
        try:
            with self._transacao():
                oid = self._origem(turno, canal, v)
                # Argos ARG-01: número MONOTÔNICO. Com INTEGER PRIMARY KEY o SQLite reutilizava o número da última
                # tarefa apagada, e um "apaga a tarefa #1" repetido apagava a tarefa NOVA. O contador fica no `meta`
                # (mesma transação; acompanha backup/restauração junto com o banco).
                db = self.arm.db
                ultimo = db.execute("SELECT valor FROM meta WHERE chave='tarefa_ultimo_id'").fetchone()
                tid = max(int(ultimo[0]) if ultimo else 0,
                          _um(db.execute("SELECT COALESCE(MAX(id), 0) FROM tarefas"))[0]) + 1
                db.execute("INSERT INTO meta(chave, valor) VALUES ('tarefa_ultimo_id', ?) "
                           "ON CONFLICT(chave) DO UPDATE SET valor=excluded.valor", (str(tid),))
                db.execute(
                    "INSERT INTO tarefas(id, titulo, titulo_norm, projeto, projeto_norm, prazo, prioridade, estado, criado,"
                    " atualizado) VALUES (?,?,?,?,?,?,?,?,?,?)", (tid, titulo.strip(), _norm(titulo), projeto.strip(),
                                                                  _norm(projeto), prazo, prioridade, "aberta", agora,
                                                                  agora))
                campos = ["titulo", "estado"] + [c for c, x in (("projeto", projeto), ("prazo", prazo),
                                                                 ("prioridade", prioridade)) if x]
                self.arm.db.executemany("INSERT INTO tarefa_campos(tarefa_id, campo, origem_id, criado) VALUES (?,?,?,?)",
                                        [(tid, c, oid, agora) for c in campos])
                self.arm.db.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES ('tarefa_criada', 1, ?)",
                                    (agora,))
                self._recibo(op, tid, agora)
                self.arm._queda("tarefa:antes_commit")
        except _CommitIncerto:
            return self._conferir(op, {})
        except sqlite3.Error as exc:
            return _falha(exc)
        self.arm._queda("tarefa:apos_commit")
        return Resultado(NOME, Desfecho.CONFIRMADO, {"tarefa": tid}, evidencias=frozenset({"tarefa"}))

    def atualizar(self, ref: str, campo: str, valor: str, *, origem: str, turno: str, canal: str = "teste") -> Resultado:
        if campo not in ("projeto", "prazo", "prioridade") or not isinstance(valor, str) \
                or (campo == "prioridade" and valor not in PRIORIDADES) \
                or (campo == "prazo" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", valor)) \
                or (campo == "projeto" and not 0 < len(valor.strip()) <= MAX_PROJETO):
            return Resultado(NOME, Desfecho.RECUSADO, {}, "campos_invalidos")
        v = self._validar((valor,) if campo == "projeto" else (), origem, turno, canal)
        if isinstance(v, Resultado):
            return v
        agora, op = time.time(), secrets.token_hex(16)
        try:
            with self._transacao():
                tid, motivo = self._resolver(ref, ABERTAS)
                if tid is None:
                    return Resultado(NOME, Desfecho.RECUSADO, {}, motivo)
                extra = {"projeto": ", projeto_norm=?", "prazo": "", "prioridade": ""}[campo]
                args = [valor.strip(), _norm(valor)] if campo == "projeto" else [valor]
                self.arm.db.execute(f"UPDATE tarefas SET {campo}=?{extra}, atualizado=? WHERE id=?", [*args, agora, tid])
                self._trocar_origem(tid, (campo,), self._origem(turno, canal, v), agora)
                self.arm.db.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES ('tarefa_alterada', 1, ?)",
                                    (agora,))
                self._recibo(op, tid, agora)
        except _CommitIncerto:
            return self._conferir(op, {"campo": campo})
        except sqlite3.Error as exc:
            return _falha(exc)
        return Resultado(NOME, Desfecho.CONFIRMADO, {"tarefa": tid, "campo": campo}, evidencias=frozenset({"tarefa"}))

    def _trocar_origem(self, tid: int, campos: tuple[str, ...], oid: int, agora: float) -> None:
        db = self.arm.db
        antigas = {o for (o,) in db.execute(f"SELECT origem_id FROM tarefa_campos WHERE tarefa_id=? AND campo IN "
                                            f"({','.join('?' * len(campos))})", [tid, *campos])}
        db.executemany("INSERT OR REPLACE INTO tarefa_campos(tarefa_id, campo, origem_id, criado) VALUES (?,?,?,?)",
                       [(tid, c, oid, agora) for c in campos])
        self._apagar_origens_orfas(antigas)

    def _apagar_origens_orfas(self, ids) -> None:
        self.arm.db.executemany(
            "DELETE FROM origens WHERE id=? AND NOT EXISTS (SELECT 1 FROM fatos WHERE origem_id=?)"
            " AND NOT EXISTS (SELECT 1 FROM tarefa_campos WHERE origem_id=?)", [(o, o, o) for o in ids])

    def mudar_estado(self, ref: str, novo: str, *, origem: str, turno: str, canal: str = "teste") -> Resultado:
        """concluida | cancelada | em_andamento. Só a partir de tarefa ABERTA (ou em andamento); duas transições
        concorrentes: só uma acontece (UPDATE condicionado ao estado, sob a trava)."""
        if novo not in ("concluida", "cancelada", "em_andamento"):
            return Resultado(NOME, Desfecho.RECUSADO, {}, "campos_invalidos")
        v = self._validar((), origem, turno, canal)
        if isinstance(v, Resultado):
            return v
        agora, op = time.time(), secrets.token_hex(16)
        origens_ok = ("aberta",) if novo == "em_andamento" else ABERTAS      # iniciar só a partir de "aberta"
        try:
            with self._transacao():
                tid, motivo = self._resolver(ref, origens_ok)
                if tid is None:
                    return Resultado(NOME, Desfecho.RECUSADO, {}, motivo)
                n = self.arm.db.execute(f"UPDATE tarefas SET estado=?, atualizado=? WHERE id=? AND estado IN "
                                        f"({','.join('?' * len(origens_ok))})", (novo, agora, tid, *origens_ok)).rowcount
                if n != 1:
                    return Resultado(NOME, Desfecho.RECUSADO, {}, "estado_invalido")
                self._trocar_origem(tid, ("estado",), self._origem(turno, canal, v), agora)
                self.arm.db.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES (?, 1, ?)",
                                    (f"tarefa_{novo}", agora))
                self._recibo(op, tid, agora)
        except _CommitIncerto:
            return self._conferir(op, {"estado": novo})
        except sqlite3.Error as exc:
            return _falha(exc)
        return Resultado(NOME, Desfecho.CONFIRMADO, {"tarefa": tid, "estado": novo}, evidencias=frozenset({"tarefa"}))

    def apagar(self, ref: str) -> Resultado:
        """"Esquece a tarefa": remove a ficha, a proveniência e as origens órfãs numa transação, grava a exclusão
        persistente (Argos II / F-ADR-018: domínio `tarefa-v1`, identidade = HMAC(número, criação), sem título) e
        cria a obrigação de limpeza física (mesmo protocolo da F03)."""
        if not self.arm.aberto:
            return self.arm._indisponivel()
        op = secrets.token_hex(16)
        try:
            with self._transacao():
                tid, motivo = self._resolver(ref)
                if tid is None:
                    return Resultado(NOME, Desfecho.RECUSADO, {}, motivo)
                origens = {o for (o,) in self.arm.db.execute("SELECT origem_id FROM tarefa_campos WHERE tarefa_id=?",
                                                             (tid,))}
                criado = _um(self.arm.db.execute("SELECT criado FROM tarefas WHERE id=?", (tid,)))[0]
                # Argos II ARG-25: exclusão PERSISTENTE (sem título), na mesma transação: uma restauração de backup
                # anterior não traz a tarefa de volta. Domínio próprio: não bloqueia FATO nem tarefa nova de mesmo
                # título (outra identidade).
                from .persistencia import NORMALIZACAO_TAREFA
                self.arm.db.execute("INSERT OR IGNORE INTO exclusoes(digest, normalizacao, criado) VALUES (?,?,?)",
                                    (self.arm.identidade_de_tarefa(tid, criado), NORMALIZACAO_TAREFA, time.time()))
                self.arm.db.execute("DELETE FROM tarefas WHERE id=?", (tid,))   # tarefa_campos em cascata
                self._apagar_origens_orfas(origens)
                self.arm.db.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES ('tarefa_apagada', 1, ?)",
                                    (time.time(),))
                obrigacao = self.arm.db.execute("INSERT INTO limpezas(criado) VALUES (?)", (time.time(),)).lastrowid
                self._recibo(op, tid, time.time())
                self.arm._queda("tarefa_apagar:antes_commit")
        except _CommitIncerto:
            return self._conferir(op, {})
        except sqlite3.Error as exc:
            return _falha(exc)
        self.arm._limpar_wal()
        return Resultado(NOME, Desfecho.CONFIRMADO, {"tarefa": tid, "limpeza_fisica": self.arm._estado_limpeza(obrigacao)},
                         evidencias=frozenset({"tarefa"}))

    # ── leitura (publicada sob a trava, como a F03.4) ──
    def ler(self, operacao: str, *, ref: str = "", projeto: str = "", filtro: str = "", hoje: date | None = None,
            limite: int = LIMITE_LISTA) -> LeituraDeMemoria:
        """listar | pendencias | retomar | explicar. Abre `BEGIN IMMEDIATE` e devolve a leitura para o núcleo
        PUBLICAR antes de `liberar()`. Levanta em erro (nada publicado)."""
        if not self.arm.aberto:
            raise RuntimeError("armazém fechado")
        hoje = hoje or date.today()
        db = self.arm.db
        db.execute("BEGIN IMMEDIATE")
        try:
            itens, total = self._consultar(operacao, ref, projeto, filtro, hoje, limite)
            self.arm._queda("tarefa_leitura:admitida")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        return LeituraDeMemoria(db, itens, total, self.arm.fechar)

    def _consultar(self, operacao: str, ref: str, projeto: str, filtro: str, hoje: date, limite: int):
        db = self.arm.db
        cols = "id, titulo, projeto, prazo, prioridade, estado, atualizado"
        def fichas(sql: str, args=()) -> list[dict]:
            return [dict(zip(("id", "titulo", "projeto", "prazo", "prioridade", "estado", "atualizado"), linha))
                    for linha in db.execute(sql, args)]
        if operacao == "listar":
            estados = {"concluidas": ("concluida",), "concluídas": ("concluida",), "canceladas": ("cancelada",),
                       "todas": ("aberta", "em_andamento", "concluida", "cancelada")}.get(filtro, ABERTAS)
            onde = f"estado IN ({','.join('?' * len(estados))})" + (" AND projeto_norm=?" if projeto else "")
            args = [*estados, *([_norm(projeto)] if projeto else [])]
            total = _um(db.execute(f"SELECT COUNT(*) FROM tarefas WHERE {onde}", args))[0]
            return fichas(f"SELECT {cols} FROM tarefas WHERE {onde} ORDER BY projeto_norm, prazo = '', prazo, id LIMIT ?",
                          [*args, max(0, limite)]), total
        if operacao == "pendencias":
            limite_prazo = (hoje + timedelta(days=DIAS_PROXIMOS)).isoformat()
            itens = fichas(f"SELECT {cols} FROM tarefas WHERE estado IN ('aberta','em_andamento') AND prazo != ''"
                           " AND prazo <= ? ORDER BY prazo, id", (limite_prazo,))
            for f in itens:
                f["vencida"] = f["prazo"] < hoje.isoformat()
            abertas = _um(db.execute("SELECT COUNT(*) FROM tarefas WHERE estado IN ('aberta','em_andamento')"))[0]
            return itens[:limite], abertas
        if operacao == "retomar":
            if ref:   # Argos ARG-02: retomar por número só vale para tarefa ABERTA (concluída não é "retomada")
                tid, _ = self._resolver(ref, ABERTAS)
                return (fichas(f"SELECT {cols} FROM tarefas WHERE id=?", (tid,)) if tid else []), 1 if tid else 0
            onde = "estado IN ('aberta','em_andamento')" + (" AND projeto_norm=?" if projeto else "")
            args = [_norm(projeto)] if projeto else []
            itens = fichas(f"SELECT {cols} FROM tarefas WHERE {onde} ORDER BY estado = 'em_andamento' DESC,"
                           f" atualizado DESC, id DESC LIMIT 3", args)
            return itens, len(itens)
        if operacao == "explicar":
            tid, _ = self._resolver(ref)
            if tid is None:
                return [], 0
            ficha = fichas(f"SELECT {cols} FROM tarefas WHERE id=?", (tid,))[0]
            ficha["origens"] = [dict(zip(("campo", "tipo", "canal", "criado"), l)) for l in db.execute(
                "SELECT c.campo, o.tipo, o.canal, o.criado FROM tarefa_campos c JOIN origens o ON o.id = c.origem_id"
                " WHERE c.tarefa_id=? ORDER BY c.campo", (tid,))]
            return [ficha], 1
        raise ValueError("consulta inválida")

    def resumo(self, hoje: date | None = None) -> dict:
        """CONTAGENS para a iniciativa e o autoconhecimento (nunca títulos)."""
        hoje = hoje or date.today()
        db = self.arm.db
        db.execute("BEGIN IMMEDIATE")
        try:
            abertas = _um(db.execute("SELECT COUNT(*) FROM tarefas WHERE estado IN ('aberta','em_andamento')"))[0]
            vencidas = _um(db.execute("SELECT COUNT(*) FROM tarefas WHERE estado IN ('aberta','em_andamento')"
                                      " AND prazo != '' AND prazo < ?", (hoje.isoformat(),)))[0]
            proximas = _um(db.execute("SELECT COUNT(*) FROM tarefas WHERE estado IN ('aberta','em_andamento')"
                                      " AND prazo >= ? AND prazo <= ?", (hoje.isoformat(),
                                                                        (hoje + timedelta(days=DIAS_PROXIMOS)).isoformat())))[0]
            andamento = _um(db.execute("SELECT COUNT(*) FROM tarefas WHERE estado='em_andamento'"))[0]
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        return {"abertas": abertas, "vencidas": vencidas, "prazo_proximo": proximas, "em_andamento": andamento}


class _CommitIncerto(Exception):
    """O COMMIT levantou erro: não dá para presumir que nada foi gravado."""


class _Transacao:
    def __init__(self, db: sqlite3.Connection, queda=lambda _ponto: None, fechar=lambda: None) -> None:
        self.db, self.queda, self.fechar = db, queda, fechar

    def _desfazer(self) -> None:
        """ROLLBACK; se nem isso der, a conexão NÃO segue em uso com transação suja: o armazém fecha (Codex)."""
        try:
            if self.db.in_transaction:
                self.db.execute("ROLLBACK")
        except sqlite3.Error:
            self.fechar()

    def __enter__(self):
        self.db.execute("BEGIN IMMEDIATE")
        return self

    def __exit__(self, tipo, exc, tb):
        if tipo is None:
            try:
                self.queda("tarefa:commit")              # falha ANTES de efetivar (nada gravado)
                self.db.execute("COMMIT")
                self.queda("tarefa:confirmacao")         # efetivado, mas a confirmação se perde
            except sqlite3.Error as e:
                self._desfazer()
                raise _CommitIncerto() from e
            return False
        self._desfazer()
        return False


# ── textos fixos (canal "memoria": só na tela) ───────────────────────────────
_ESTADO_LEGIVEL = {"aberta": "aberta", "em_andamento": "em andamento", "concluida": "concluída", "cancelada": "cancelada"}
_CANAL_LEGIVEL = {"terminal": "pelo terminal", "web": "pela web", "teste": "num teste"}
_CAMPO_LEGIVEL = {"titulo": "o título", "projeto": "o projeto", "prazo": "o prazo", "prioridade": "a prioridade",
                  "estado": "o estado"}
MOTIVOS = {
    "sem_contexto": "o pedido chegou sem um turno válido", "lexico_indisponivel": "não consegui analisar o pedido",
    "pergunta": "pareceu uma pergunta (para eu fazer, mande o comando direto, por exemplo: cria tarefa X)",
    "relato": "entendi como um relato, não um pedido (para eu marcar, diga: conclui a tarefa #N)",
    "preambulo": "o pedido veio no meio de outra frase (mande só o comando, por exemplo: cria tarefa X)", "mensagem_condicional": "o pedido era condicional ou citado",
    "pedido_misto": "a mensagem trazia outro pedido junto (mande um de cada vez)",
    "titulo_invalido": "não entendi o título (use aspas se ele tiver vírgulas ou palavras como 'projeto')",
    "modificador_invalido": "um detalhe (projeto, prazo ou prioridade) veio repetido ou vazio",
    "projeto_ambiguo": "não deu para separar o título do projeto (ponha o título entre aspas)",
    "prioridade_invalida": "a prioridade precisa ser baixa, média ou alta",
    "prazo_ilegivel": "não entendi o prazo (use, por exemplo, 12/12, amanhã ou sexta)",
    "tema_sensivel": "o assunto é sensível e eu não guardo esse tipo de informação",
    "dado_protegido": "havia um dado protegido no texto", "classificacao_falhou": "não consegui conferir a proteção",
    "sem_alvo": "faltou dizer qual tarefa (use o número, por exemplo #3)",
    "nao_encontrada": "não encontrei essa tarefa", "ambigua": "mais de uma tarefa tem esse nome (use o número, ex.: #3)",
    "estado_invalido": "essa tarefa já foi concluída ou cancelada", "campos_invalidos": "os dados vieram inválidos",
    "fechado": "o armazém está fechado", "indeterminado": "não consegui confirmar se a alteração foi gravada",
    "nao_gravada": "a alteração não foi gravada",
}


def _data(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    return d.strftime("%d/%m/%Y")


def ficha(f: dict) -> str:
    partes = [f"[#{f['id']}] {f['titulo']}"]
    if f.get("projeto"):
        partes.append(f"projeto {f['projeto']}")
    if f.get("prazo"):
        partes.append(("VENCIDA, " if f.get("vencida") else "") + f"prazo {_data(f['prazo'])}")
    if f.get("prioridade"):
        partes.append(f"prioridade {f['prioridade']}")
    if f.get("estado") and f["estado"] != "aberta":
        partes.append(_ESTADO_LEGIVEL[f["estado"]])
    return " · ".join(partes)


def texto_da_escrita(d: DecisaoTarefa, r: Resultado) -> str:
    if r.desfecho == Desfecho.PENDENTE:
        return "Não consegui confirmar se a alteração foi gravada. Peça para eu listar as tarefas antes de repetir."
    if not r.confirmado:
        return f"Não alterei nenhuma tarefa: {MOTIVOS.get(r.motivo, 'houve um problema')}."
    n = r.dados.get("tarefa")
    if d.operacao == "criar":
        extras = [x for x in (f"no projeto {d.projeto}" if d.projeto else "",
                              f"prazo {_data(d.prazo)}" + (f" ({d.prazo_dito})" if d.prazo_dito else "") if d.prazo else "",
                              f"prioridade {d.prioridade}" if d.prioridade else "") if x]
        return f"Criei a tarefa [#{n}] {d.titulo}" + (f" — {', '.join(extras)}" if extras else "") + "."
    if d.operacao == "atualizar":
        valor = {"prazo": f"{_data(d.prazo)} ({d.prazo_dito})", "prioridade": d.prioridade, "projeto": d.projeto}[d.campo]
        return f"Atualizei {_CAMPO_LEGIVEL[d.campo]} da tarefa [#{n}] para {valor}."
    if d.operacao == "apagar":
        limpeza = r.dados.get("limpeza_fisica")
        return (f"Apaguei a tarefa [#{n}] e a origem dela." +
                (" A limpeza física do arquivo ficou pendente e será retomada." if limpeza == "pendente" else ""))
    verbo = {"concluir": "Marquei como concluída", "cancelar": "Cancelei", "iniciar": "Marquei como em andamento"}
    return f"{verbo[d.operacao]} a tarefa [#{n}]."


def texto_da_leitura(d: DecisaoTarefa, itens: list[dict], total: int, hoje: date) -> str:
    if d.operacao == "listar":
        if not itens:
            return "Não há tarefas" + (f" no projeto {d.projeto}" if d.projeto else "") + " nesse filtro."
        linhas = "\n".join(f"• {ficha(f)}" for f in itens)
        mais = f"\n… e mais {total - len(itens)}." if total > len(itens) else ""
        return f"Tarefas ({total}):\n{linhas}{mais}"
    if d.operacao == "pendencias":
        if not itens:
            return f"Nada vencido nem vencendo nos próximos {DIAS_PROXIMOS} dias ({total} tarefa(s) aberta(s))."
        return (f"Pendências com prazo até {_data((hoje + timedelta(days=DIAS_PROXIMOS)).isoformat())}:\n"
                + "\n".join(f"• {ficha(f)}" for f in itens) + f"\n({total} tarefa(s) aberta(s) no total.)")
    if d.operacao == "retomar":
        if not itens:
            return "Não encontrei tarefa aberta para retomar" + (f" no projeto {d.projeto}" if d.projeto else "") + "."
        primeira = itens[0]
        frase = ("Retomando a tarefa" if getattr(d, "ref", "")       # pedida pelo número: sem alegar recência
                 else "A última tarefa marcada em andamento é" if primeira["estado"] == "em_andamento"
                 else "A tarefa aberta atualizada por último é")
        resto = "".join(f"\n• {ficha(f)}" for f in itens[1:])
        return f"{frase}:\n• {ficha(primeira)}" + (f"\nDepois dela:{resto}" if resto else "")
    if d.operacao == "explicar":
        if not itens:
            return "Não encontrei essa tarefa (ou o nome é de mais de uma: use o número, ex.: #3)."
        f = itens[0]
        linhas = [f"• {_CAMPO_LEGIVEL[o['campo']]}: você pediu {_CANAL_LEGIVEL.get(o['canal'], '')} em "
                  f"{datetime.fromtimestamp(o['criado']).strftime('%d/%m/%Y %H:%M')}" for o in f["origens"]]
        return (f"Tarefa {ficha(f)}. Tudo nela veio de pedidos seus, explícitos:\n" + "\n".join(linhas)
                + "\n(Eu não guardo o texto original do pedido, só quando e por onde ele chegou.)")
    raise ValueError("operação de leitura desconhecida")
