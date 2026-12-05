"""
Cognitive Router (F01.1, mínimo): transforma evidências do Lexicon em
INTENÇÕES CANDIDATAS. Candidata não é permissão: só o Privacy Core
(privacidade.py) decide o que pode sair, e decide pelo pior caso.

Regra de ouro: evidência que tira autorização pode ser larga (um "não"
a mais só deixa a Athena mais cautelosa); evidência que concede tem que ser
estreita e inequívoca. Na dúvida, a intenção sai com impedimento.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from .lexico import JANELA_NEGACAO, AnaliseLexical, TipoEvidencia

MAX_PALAVRAS_ESCOPO = 12  # o pedido "pesquisa X" vale para X, não para a mensagem inteira


class TipoIntencao(StrEnum):
    BUSCAR = "buscar"
    LER_URL = "ler_url"
    ANOTAR = "anotar"   # F03.1: candidato a captura explícita; quem decide é privacidade.decidir_captura


@dataclass(frozen=True)
class IntencaoCandidata:
    tipo: TipoIntencao
    escopo: str = field(repr=False)       # trecho ORIGINAL a que o pedido se refere
    impedimentos: tuple[str, ...] = ()    # rótulos: negacao, hipotese, condicao_futura, ...

    @property
    def inequivoca(self) -> bool:
        return not self.impedimentos


def _impedimentos(analise: AnaliseLexical, ini: int, fim: int) -> list[str]:
    """Tudo o que torna o pedido nas posições [ini, fim) não-atual ou não-afirmativo."""
    clausula = analise.tokens[ini].clausula
    motivos = []
    for e in analise.evidencias:
        mesma = e.clausula == clausula
        antes = e.fim <= ini
        if e.tipo == TipoEvidencia.NEGACAO and mesma and 0 <= ini - e.fim < JANELA_NEGACAO:
            motivos.append("negacao")
        elif e.tipo == TipoEvidencia.PROIBICAO and not (e.inicio < ini and e.fim == fim):
            motivos.append("proibicao")  # outra proibição na mensagem: ambiguidade, vale a mais restrita
        elif e.tipo == TipoEvidencia.HIPOTESE and mesma:
            # antes ("se eu pedir, pesquisa") ou posposta ("pesquisa X se der tempo"): não é pedido atual
            motivos.append("hipotese" if antes else "condicao_posposta")
        elif e.tipo == TipoEvidencia.CONDICAO_FUTURA:
            motivos.append("condicao_futura")
        elif e.tipo == TipoEvidencia.TEMPO_FUTURO and mesma and antes:
            motivos.append("condicao_futura")
        elif e.tipo == TipoEvidencia.RETRATACAO and e.inicio >= ini:
            motivos.append("retratacao")  # retratou DEPOIS do pedido: vale a retratação
        elif e.tipo == TipoEvidencia.CITACAO and ((e.inicio <= ini and fim <= e.fim) or (mesma and antes)):
            motivos.append("citacao")
    return sorted(set(motivos))


def _lista(rec, nome: str) -> tuple[tuple[str, ...], ...]:
    return rec.listas.get(nome, ()) if rec is not None else ()


def _pedido_atual(analise: AnaliseLexical, ini: int, gatilho: str) -> bool:
    """Evidência POSITIVA de pedido feito agora (F01.1 r2). Antes do verbo, no mesmo trecho
    (desde o início da cláusula ou da última vírgula), só pode haver vocativo/cortesia e,
    para infinitivo, uma moldura de pedido ("pode pesquisar"). "Eu costumo pesquisar X"
    e "o pesquisador" não concedem nada."""
    rec = analise.recursos
    if rec is None:
        return False
    tokens = analise.tokens
    clausula = tokens[ini].clausula
    j = ini
    while j > 0 and tokens[j - 1].clausula == clausula and tokens[j - 1].original != ",":
        j -= 1
    palavras = [p for t in tokens[j:ini] for p in t.forma.split() if any(c.isalnum() for c in p)]
    for cordial in _lista(rec, "condicionais_cordiais"):  # "se puder pesquisa X"
        if tuple(palavras[:len(cordial)]) == cordial:
            palavras = palavras[len(cordial):]
            break
    permitidos = {p[0] for p in _lista(rec, "prefixos_de_pedido")}
    infinitivo = gatilho.split()[0].endswith("r")
    resto = list(palavras)
    while resto and resto[0] in permitidos and not (infinitivo and (resto[0],) in _lista(rec, "molduras_infinitivo")):
        resto.pop(0)
    while resto and resto[-1] in permitidos and resto[-1] in ("me", "voce", "por", "favor"):
        resto.pop()
    if infinitivo:
        return tuple(resto) in set(_lista(rec, "molduras_infinitivo"))
    return not resto or tuple(resto) in set(_lista(rec, "molduras_subjuntivo"))


def _fim_do_escopo(analise: AnaliseLexical, inicio: int, limite: int) -> int:
    """O escopo para antes de uma exclusão: "pesquisa notícias sem Fulano" vale só para "notícias"."""
    exclusoes = {p[0] for p in _lista(analise.recursos, "exclusoes_de_escopo")}
    for k in range(inicio, limite):
        if analise.tokens[k].forma in exclusoes:
            return k
    return limite


@dataclass(frozen=True)
class Exclusoes:
    """O que a mensagem EXCLUI explicitamente. Vale para o turno inteiro e prevalece sobre
    qualquer autorização do mesmo termo ("pesquisa Fulano e Fufu, exceto Fufu")."""
    trechos: tuple[str, ...] = field(default=(), repr=False)  # texto original de cada exclusão
    indeterminada: bool = False   # "exceto meu apelido": não dá pra saber qual termo saiu


_PRONOMES_REFERENCIAIS = frozenset({"meu", "minha", "meus", "minhas", "ele", "ela", "eles", "elas", "dele", "dela",
                                    "isso", "esse", "essa", "aquele", "aquilo"})


def _trecho_ate_virgula(analise: AnaliseLexical, k: int) -> tuple[int, int]:
    """[início, fim) do trecho de k: limitado por vírgula e pela cláusula (pontuação, "mas")."""
    tokens = analise.tokens
    ini = k
    while ini > 0 and tokens[ini - 1].clausula == tokens[k].clausula and tokens[ini - 1].original != ",":
        ini -= 1
    fim = k + 1
    while fim < len(tokens) and tokens[fim].clausula == tokens[k].clausula and tokens[fim].original != ",":
        fim += 1
    return ini, fim


def exclusoes(analise: AnaliseLexical) -> Exclusoes:
    """Exclusões da MENSAGEM INTEIRA (F01.1 r4), em qualquer frase ou cláusula, antes ou depois
    do pedido. Uma regra só, por posição do marcador de negação/exclusão no seu trecho:
    - marcador seguido de conteúdo exclui o que vem depois ("exceto Fufu", "mas não o Fufu",
      ". Não o Fufu.", "nem o Fufu");
    - marcador no FIM do trecho nega o trecho inteiro ("o Fufu, não", "Fufu também não").
    O efeito é só tirar autorização; "não lembro o nome, pesquisa X" não exclui X porque o
    trecho negado ("lembro o nome") não contém X. Referência sem termo ("exceto meu apelido",
    "mas não o dele") torna a exclusão indeterminada: nada pessoal é autorizado no turno."""
    if not analise.disponivel or not analise.tokens:
        return Exclusoes()
    rec = analise.recursos
    marcadores = {p[0] for p in _lista(rec, "exclusoes_de_escopo")}
    referencias = {p[0] for p in _lista(rec, "referencias_indeterminadas")}
    tokens, trechos, indeterminada = analise.tokens, [], False
    for k, t in enumerate(tokens):
        if t.forma not in marcadores:
            continue
        ini, fim = _trecho_ate_virgula(analise, k)
        palavras_depois = [p for x in tokens[k + 1:fim] for p in x.forma.split() if any(c.isalnum() for c in p)]
        if palavras_depois:
            a, b = k + 1, fim
        else:  # marcador no fim: "o Fufu, não" / "Fufu também não"
            a, b = ini, k
            if a == b and k > 0 and tokens[k - 1].original == ",":  # ", não" fecha o trecho anterior
                a, b = _trecho_ate_virgula(analise, k - 2)[0] if k >= 2 else 0, k - 1
        trecho = analise.trecho(a, b)
        if not trecho.strip():
            continue
        trechos.append(trecho)
        palavras = {p for x in tokens[a:b] for p in x.forma.split()}
        # "sem/exceto <nome genérico>" e qualquer pronome/possessivo deixam o alvo indeterminado.
        genericos = referencias if t.forma not in ("nao", "nem") else _PRONOMES_REFERENCIAIS
        if palavras & genericos:
            indeterminada = True
    return Exclusoes(tuple(trechos), indeterminada)


COMPETENCIAS = ("conversa", "pesquisa", "programacao", "estudos", "planejamento")


def competencia_candidata(analise: AnaliseLexical) -> str:
    """F09.2 (experimental, F-ADR-011): qual competência DESCREVE melhor o pedido — só o tom/estrutura da ajuda.
    NÃO é permissão nem intenção de ação: não muda ferramentas, efeitos, memória nem a política (Codex/Claude).
    Determinística: pesquisa = pedido de busca INEQUÍVOCO; senão, a lista do léxico com mais ocorrências (empate
    ou citação/hipótese na mensagem → "conversa")."""
    if not analise.disponivel or not analise.completa or not analise.tokens:
        return "conversa"
    if any(e.tipo in (TipoEvidencia.CITACAO, TipoEvidencia.HIPOTESE) for e in analise.evidencias):
        return "conversa"                      # pedido citado/hipotético não define o modo de ajudar
    if any(i.tipo == TipoIntencao.BUSCAR and i.inequivoca for i in intencoes_candidatas(analise)):
        return "pesquisa"
    # Conta POR CLÁUSULA: uma expressão não casa atravessando pontuação/"mas" (revisão Codex)
    clausulas: dict[int, list[str]] = {}
    for t in analise.tokens:
        clausulas.setdefault(t.clausula, []).extend(p for p in t.forma.split() if any(c.isalnum() for c in p))
    contagem = {}
    for nome in ("programacao", "estudos", "planejamento"):
        exprs = _lista(analise.recursos, f"sinais_{nome}")
        contagem[nome] = sum(1 for palavras in clausulas.values() for e in exprs for k in range(len(palavras))
                             if tuple(palavras[k:k + len(e)]) == e)
    melhor = max(contagem.values())
    vencedoras = [n for n, c in contagem.items() if c == melhor]
    return vencedoras[0] if melhor > 0 and len(vencedoras) == 1 else "conversa"


def intencoes_candidatas(analise: AnaliseLexical) -> tuple[IntencaoCandidata, ...]:
    if not analise.disponivel or not analise.completa or not analise.tokens:
        return ()
    tokens = analise.tokens
    saida: list[IntencaoCandidata] = []
    for e in analise.de(TipoEvidencia.PEDIDO_BUSCA):
        fim_clausula = analise.fim_da_clausula(e.inicio)
        fim_escopo = _fim_do_escopo(analise, e.fim, min(fim_clausula, e.fim + MAX_PALAVRAS_ESCOPO))
        escopo = analise.trecho(e.fim, fim_escopo)
        motivos = _impedimentos(analise, e.inicio, e.fim)
        if not _pedido_atual(analise, e.inicio, e.gatilho):
            motivos = sorted(set(motivos) | {"sem_pedido_atual"})
        saida.append(IntencaoCandidata(TipoIntencao.BUSCAR, escopo, tuple(motivos)))
    for e in analise.de(TipoEvidencia.PEDIDO_ANOTACAO):
        # O escopo é a cláusula inteira depois do verbo (sem cortar em "sem/exceto": quem decide é a política).
        escopo = analise.trecho(e.fim, analise.fim_da_clausula(e.inicio))
        motivos = _impedimentos(analise, e.inicio, e.fim)
        if not _pedido_atual(analise, e.inicio, e.gatilho):
            motivos = sorted(set(motivos) | {"sem_pedido_atual"})
        saida.append(IntencaoCandidata(TipoIntencao.ANOTAR, escopo, tuple(motivos)))
    leituras = analise.de(TipoEvidencia.PEDIDO_LEITURA)
    for i, t in enumerate(tokens):
        if not t.url:
            continue
        # Só vale "lê/abre <url>": o verbo vem antes, na mesma cláusula da URL.
        verbo = next((v for v in reversed(leituras) if v.fim <= i and v.clausula == t.clausula), None)
        if verbo is None:
            continue
        motivos = _impedimentos(analise, verbo.inicio, verbo.fim)
        if not _pedido_atual(analise, verbo.inicio, verbo.gatilho):  # mesma gramática da busca
            motivos = sorted(set(motivos) | {"sem_pedido_atual"})
        saida.append(IntencaoCandidata(TipoIntencao.LER_URL, t.original, tuple(motivos)))
    return tuple(saida)
