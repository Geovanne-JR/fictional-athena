"""
Athena Lexicon — evidência linguística PT-BR (F01.1, MVP).

Funções puras sobre a mensagem: tokeniza, normaliza numa representação
AUXILIAR (minúsculas, sem acento, abreviação expandida) e devolve evidências
tipadas (pedido de busca, negação, hipótese, condição futura...).

Limites de propósito (docs/decisoes/propostas/F-ADR-004):
- O texto original nunca é alterado; cada token guarda o trecho e a posição.
- Evidência não é permissão. Quem decide é o Privacy Core (privacidade.py).
- Nada de similaridade aproximada: só formas exatas do recurso versionado.
- Recurso inválido ou ausente → análise vazia marcada como indisponível,
  e quem consome trata isso como "sem autorização" (fecha, não abre).
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

ARQUIVO_RECURSOS = Path(__file__).with_name("recursos") / "lexico_pt_br.json"
MAX_CARACTERES = 20_000  # acima disso a análise não sustenta autorização (fica incompleta)
JANELA_NEGACAO = 4       # palavras entre "não" e o verbo que ele nega

_LISTAS = ("pedido_busca", "pedido_leitura", "determinantes", "negacoes", "verbos_de_saida", "retratacoes",
           "hipoteses", "condicionais_cordiais", "condicoes_futuras", "adverbios_futuros", "citacao_verbal",
           "aspas", "separadores_de_clausula", "prefixos_de_pedido", "molduras_infinitivo", "molduras_subjuntivo",
           "exclusoes_de_escopo", "referencias_indeterminadas")
# F03 (revisão): listas da memória são OPCIONAIS no recurso. Ausentes → vazias (captura e recuperação
# ficam indisponíveis, o resto do turno segue igual); presentes e malformadas → recurso inválido.
_LISTAS_OPCIONAIS = ("pedido_anotacao", "fatos_comuns", "temas_sensiveis", "recusas_de_memoria",
                     # F09.2 (experimental): sinais de COMPETÊNCIA (só escolhem o tom da ajuda; nada autorizam)
                     "sinais_programacao", "sinais_estudos", "sinais_planejamento")
_PONTUACAO_CLAUSULA = frozenset(".;!?\n")
URL = r"https?://[^\s<>\"'«»“”]*[^\s<>\"'«»“”.,;:!?)\]}]"
_TOKEN = re.compile(rf"(?P<url>{URL})|\w+(?:[-'’]\w+)*|[^\w\s]|\n", re.I)


class TipoEvidencia(StrEnum):
    PEDIDO_BUSCA = "pedido_busca"
    PEDIDO_LEITURA = "pedido_leitura"
    PEDIDO_ANOTACAO = "pedido_anotacao"   # F03.1: "anota que ..."
    NEGACAO = "negacao"
    PROIBICAO = "proibicao"
    RETRATACAO = "retratacao"
    HIPOTESE = "hipotese"
    CONDICAO_FUTURA = "condicao_futura"
    TEMPO_FUTURO = "tempo_futuro"
    CITACAO = "citacao"
    AFIRMACAO_EXECUCAO = "afirmacao_execucao"


@dataclass(frozen=True)
class Token:
    original: str = field(repr=False)  # exatamente como veio
    inicio: int                        # posição no texto original
    fim: int
    normal: str = field(repr=False)    # minúsculo, sem acento (comparar nomes/valores)
    forma: str = field(repr=False)     # normal com abreviação expandida (só para evidência)
    clausula: int = 0
    url: bool = False                  # URL inteira é um token só (nunca é expandida)


@dataclass(frozen=True)
class Evidencia:
    tipo: TipoEvidencia
    inicio: int      # índice do primeiro token
    fim: int         # índice depois do último token
    clausula: int
    gatilho: str     # expressão do recurso que casou (vocabulário público, nunca valor do usuário)
    categoria: str = ""


@dataclass(frozen=True)
class AnaliseLexical:
    original: str = field(repr=False)
    tokens: tuple[Token, ...] = field(repr=False)
    evidencias: tuple[Evidencia, ...]
    versao_recursos: str
    disponivel: bool = True   # recurso carregado e válido
    completa: bool = True     # texto dentro do limite
    recursos: Recursos | None = field(default=None, repr=False, compare=False)  # o vocabulário usado

    def de(self, tipo: TipoEvidencia) -> tuple[Evidencia, ...]:
        return tuple(e for e in self.evidencias if e.tipo == tipo)

    def trecho(self, inicio: int, fim: int) -> str:
        """Trecho ORIGINAL entre dois índices de token (fim exclusivo)."""
        if inicio >= fim or inicio >= len(self.tokens):
            return ""
        fim = min(fim, len(self.tokens))
        return self.original[self.tokens[inicio].inicio:self.tokens[fim - 1].fim]

    def fim_da_clausula(self, indice: int) -> int:
        clausula = self.tokens[indice].clausula
        j = indice
        while j < len(self.tokens) and self.tokens[j].clausula == clausula:
            j += 1
        return j


@dataclass(frozen=True)
class Recursos:
    versao: str
    abreviacoes: dict[str, str]
    listas: dict[str, tuple[tuple[str, ...], ...]]  # expressão → palavras
    afirmacoes: dict[str, tuple[tuple[str, ...], ...]]
    disponivel: bool = True


RECURSOS_INDISPONIVEIS = Recursos("indisponivel", {}, {}, {}, disponivel=False)

# Piso de VERIFICAÇÃO (F01.1 r3): se o recurso falhar, a conversa local continua e ainda é
# preciso conferir "pesquisei"/"li a página" antes de exibir. Só afirmações e negações;
# nenhuma lista que conceda algo. A autorização nunca usa este piso (abrir_turno exige o recurso).
_AFIRMACOES_MINIMAS = {
    "busca": ("pesquisei", "busquei", "procurei", "acabei de pesquisar", "acabei de buscar"),
    "leitura": ("li a pagina", "li a materia", "li o site", "li a noticia", "abri a pagina", "acessei o site"),
    "web": ("olhei na internet", "vi na internet", "conferi na internet", "vi no site"),
    "pc": ("olhei o pc", "olhei seu pc", "verifiquei o pc", "verifiquei seu pc"),
    "qualquer": ("conferi", "chequei", "verifiquei", "confirmei", "executei", "vi aqui", "vi agora", "olhei aqui"),
    "tentativa": ("tentei pesquisar", "tentei buscar", "tentei procurar", "tentei de novo"),
}
RECURSOS_DE_VERIFICACAO_MINIMOS = Recursos(
    "piso-verificacao-f01.1",
    {"n": "nao"},
    {nome: (() if nome != "negacoes" else (("nao",), ("nunca",), ("nem",), ("sem",)))
     for nome in (*_LISTAS, *_LISTAS_OPCIONAIS)},
    {cat: tuple(tuple(x.split()) for x in exprs) for cat, exprs in _AFIRMACOES_MINIMAS.items()},
    disponivel=True,
)


def recursos_de_verificacao() -> Recursos:
    """Recurso para conferir alegações: o versionado, ou o piso mínimo se ele falhar."""
    rec = carregar_recursos()
    return rec if rec.disponivel else RECURSOS_DE_VERIFICACAO_MINIMOS


def dobrar(texto: str) -> str:
    """Minúsculas e sem acento, MESMO comprimento do original (posições continuam
    valendo). 'Ação' → 'acao'. Caractere sem forma ASCII simples fica como está."""
    saida = []
    for c in texto:
        base = unicodedata.normalize("NFKD", c)[:1] or c
        saida.append(base.lower() if len(base.lower()) == 1 else c)
    return "".join(saida)


def normalizar(texto: str) -> str:
    """Forma auxiliar para comparação (não substitui o texto)."""
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def _palavras(expr: str) -> tuple[str, ...]:
    return tuple(normalizar(expr).split())


def validar_recursos(dados: object) -> Recursos:
    """Recurso malformado não vira vocabulário parcial: ou tudo, ou indisponível."""
    if not isinstance(dados, dict) or not isinstance(dados.get("versao"), str):
        raise ValueError("recurso sem versão")
    abrev = dados.get("abreviacoes")
    if not isinstance(abrev, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in abrev.items()):
        raise ValueError("abreviações inválidas")
    listas = {}
    for nome in _LISTAS:
        valor = dados.get(nome)
        if not isinstance(valor, list) or not valor or not all(isinstance(x, str) and x.strip() for x in valor):
            raise ValueError(f"lista inválida: {nome}")
        expressoes = tuple(_palavras(x) if nome != "aspas" else (x,) for x in valor)
        if not all(expressoes):
            raise ValueError(f"expressão vazia depois de normalizar: {nome}")
        listas[nome] = expressoes
    for nome in _LISTAS_OPCIONAIS:
        valor = dados.get(nome, [])
        if not isinstance(valor, list) or not all(isinstance(x, str) and _palavras(x) for x in valor):
            raise ValueError(f"lista inválida: {nome}")
        listas[nome] = tuple(_palavras(x) for x in valor)
    afirm = dados.get("afirmacoes_execucao")
    if not isinstance(afirm, dict) or not afirm:
        raise ValueError("afirmações inválidas")
    afirmacoes = {}
    for cat, valor in afirm.items():
        if not isinstance(valor, list) or not all(isinstance(x, str) and _palavras(x) for x in valor):
            raise ValueError("afirmações inválidas")
        afirmacoes[cat] = tuple(_palavras(x) for x in valor)
    return Recursos(dados["versao"], {normalizar(k): normalizar(v) for k, v in abrev.items()}, listas, afirmacoes)


@lru_cache(maxsize=1)
def carregar_recursos(caminho: Path = ARQUIVO_RECURSOS) -> Recursos:
    try:
        return validar_recursos(json.loads(caminho.read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return RECURSOS_INDISPONIVEIS


def _tokenizar(texto: str, rec: Recursos) -> tuple[Token, ...]:
    separadores = rec.listas.get("separadores_de_clausula", ())
    um = {s[0] for s in separadores if len(s) == 1}
    tokens: list[Token] = []
    clausula = 0
    for m in _TOKEN.finditer(texto):
        bruto = m.group()
        if m.group("url"):
            tokens.append(Token(bruto, m.start(), m.end(), normalizar(bruto), "<url>", clausula, url=True))
            continue
        normal = normalizar(bruto)
        if bruto in _PONTUACAO_CLAUSULA:
            entre_alfanumericos = (bruto == "." and 0 < m.start() and m.end() < len(texto)
                                   and texto[m.start() - 1].isalnum() and texto[m.end()].isalnum())
            if not entre_alfanumericos:  # "3.12" e "ge.globo" não encerram a frase
                clausula += 1
            continue
        if normal in um or (normal == "que" and tokens and tokens[-1].normal == "so"):
            clausula += 1  # "mas", "porém", "só que" abrem outra cláusula
        forma = rec.abreviacoes.get(normal, normal) if normal else bruto
        tokens.append(Token(bruto, m.start(), m.end(), normal or bruto, forma, clausula))
    return tuple(tokens)


def _sequencia(tokens: tuple[Token, ...]) -> list[tuple[str, int]]:
    """(palavra, índice do token): abreviação expandida pode virar duas palavras."""
    seq = []
    for i, t in enumerate(tokens):
        for p in t.forma.split():
            seq.append((p, i))
    return seq


def _casar(seq: list[tuple[str, int]], tokens, expressoes) -> list[tuple[int, int, str]]:
    """Todas as ocorrências exatas das expressões, dentro de uma cláusula só."""
    achados = []
    for expr in expressoes:
        n = len(expr)
        for k in range(len(seq) - n + 1):
            if tuple(p for p, _ in seq[k:k + n]) != expr:
                continue
            ini, fim = seq[k][1], seq[k + n - 1][1] + 1
            if tokens[ini].clausula == tokens[fim - 1].clausula:
                achados.append((ini, fim, " ".join(expr)))
    return achados


def _dentro_de_aspas(texto: str, rec: Recursos) -> list[tuple[int, int]]:
    aspas = {a[0] for a in rec.listas.get("aspas", ())}
    abertas = [i for i, c in enumerate(texto) if c in aspas
               and not (c in "'’" and 0 < i < len(texto) - 1 and texto[i - 1].isalnum() and texto[i + 1].isalnum())]
    return [(abertas[i], abertas[i + 1]) for i in range(0, len(abertas) - 1, 2)]


def analisar(texto: str, recursos: Recursos | None = None) -> AnaliseLexical:
    rec = recursos if recursos is not None else carregar_recursos()
    if not rec.disponivel:
        return AnaliseLexical(texto, (), (), rec.versao, disponivel=False)
    completa = len(texto) <= MAX_CARACTERES
    base = texto if completa else texto[:MAX_CARACTERES]
    tokens = _tokenizar(base, rec)
    seq = _sequencia(tokens)
    L = rec.listas
    ev: list[Evidencia] = []

    def add(tipo, ini, fim, gatilho, categoria=""):
        ev.append(Evidencia(tipo, ini, fim, tokens[ini].clausula, gatilho, categoria))

    determinantes = {d[0] for d in L["determinantes"]}
    for ini, fim, g in _casar(seq, tokens, L["pedido_busca"]):
        anterior = tokens[ini - 1] if ini > 0 else None
        if anterior and anterior.clausula == tokens[ini].clausula and anterior.forma in determinantes:
            continue  # "a pesquisa", "essa busca": substantivo, não pedido
        add(TipoEvidencia.PEDIDO_BUSCA, ini, fim, g)
    for ini, fim, g in _casar(seq, tokens, L["pedido_leitura"]):
        add(TipoEvidencia.PEDIDO_LEITURA, ini, fim, g)
    vistos_anotacao: set[int] = set()
    for ini, fim, g in sorted(_casar(seq, tokens, L["pedido_anotacao"]), key=lambda m: (m[0], -(m[1] - m[0]))):
        if ini in vistos_anotacao:
            continue  # "anota aí" é UM pedido: fica a expressão mais longa em cada posição
        vistos_anotacao.add(ini)
        anterior = tokens[ini - 1] if ini > 0 else None
        if anterior and anterior.clausula == tokens[ini].clausula and anterior.forma in determinantes:
            continue  # "o registro", "a grava": substantivo, não pedido
        add(TipoEvidencia.PEDIDO_ANOTACAO, ini, fim, g)

    negacoes = _casar(seq, tokens, L["negacoes"])
    # "anotar" NÃO entra aqui (revisão): proibição é global no roteador e "Não grava áudio. Pesquisa X."
    # tiraria a busca. A negação do pedido de anotar vem da NEGAÇÃO na mesma cláusula.
    alvos_negaveis = L["verbos_de_saida"] + L["pedido_busca"] + L["pedido_leitura"]
    verbos = _casar(seq, tokens, alvos_negaveis)
    for ini, fim, g in negacoes:
        add(TipoEvidencia.NEGACAO, ini, fim, g)
        for vi, vf, vg in verbos:
            if tokens[vi].clausula == tokens[ini].clausula and 0 < vi - ini <= JANELA_NEGACAO:
                add(TipoEvidencia.PROIBICAO, ini, vf, f"{g} … {vg}")
                break

    for ini, fim, g in _casar(seq, tokens, L["retratacoes"]):
        add(TipoEvidencia.RETRATACAO, ini, fim, g)
    inicios_de_pedido = {e.inicio for e in ev if e.tipo == TipoEvidencia.PEDIDO_BUSCA}

    def cordial_isolado(ci: int, cf: int) -> bool:
        """'se puder, pesquisa' / 'pesquisa X se puder' sim; 'se puder ver o tempo...' não."""
        return (cf >= len(tokens) or tokens[cf].clausula != tokens[ci].clausula
                or tokens[cf].original == "," or cf in inicios_de_pedido)

    cordiais = [(ci, cf) for ci, cf, _ in _casar(seq, tokens, L["condicionais_cordiais"]) if cordial_isolado(ci, cf)]
    for ini, fim, g in _casar(seq, tokens, L["hipoteses"]):
        if any(ci == ini for ci, _ in cordiais):
            continue  # "se puder, pesquisa..." é pedido educado, não hipótese
        add(TipoEvidencia.HIPOTESE, ini, fim, g)
    for ini, fim, g in _casar(seq, tokens, L["condicoes_futuras"]):
        add(TipoEvidencia.CONDICAO_FUTURA, ini, fim, g)
    for ini, fim, g in _casar(seq, tokens, L["adverbios_futuros"]):
        add(TipoEvidencia.TEMPO_FUTURO, ini, fim, g)
    for ini, fim, g in _casar(seq, tokens, L["citacao_verbal"]):
        add(TipoEvidencia.CITACAO, ini, fim, g)
    for a, b in _dentro_de_aspas(base, rec):
        dentro = [i for i, t in enumerate(tokens) if a < t.inicio and t.fim <= b]
        if dentro:
            add(TipoEvidencia.CITACAO, dentro[0], dentro[-1] + 1, "aspas")
    for categoria, expressoes in rec.afirmacoes.items():
        for ini, fim, g in _casar(seq, tokens, expressoes):
            negada = any(tokens[ni].clausula == tokens[ini].clausula and 0 < ini - ni <= 2
                         for ni, _, _ in negacoes)
            if not negada:  # "não pesquisei" não é afirmação de ter pesquisado
                add(TipoEvidencia.AFIRMACAO_EXECUCAO, ini, fim, g, categoria)

    ev.sort(key=lambda e: (e.inicio, e.fim, e.tipo))
    return AnaliseLexical(texto, tokens, tuple(ev), rec.versao, disponivel=True, completa=completa, recursos=rec)
