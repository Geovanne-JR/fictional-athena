"""Athena Lexicon e Cognitive Router (F01.1): R53, R54, R56. Sem rede, sem modelo."""
import json

import pytest

from athena import lexico, privacidade, roteador
from athena.lexico import TipoEvidencia as T
from athena.roteador import TipoIntencao

import sinteticos as s


def _tipos(texto):
    return {e.tipo for e in lexico.analisar(texto).evidencias}


def _intencoes(texto):
    return roteador.intencoes_candidatas(lexico.analisar(texto))


# ---------- R53: normalização não destrutiva ----------
@pytest.mark.parametrize("texto", [
    "N esquece q eu curto xadrez, Gegê!",
    f"vc pesq o CPF {s.CPF} pfv",
    "Função `def x(): return 'Ação'` em https://ge.globo.com/n/vc?q=dnv",
    "ÁÉÍÓÚ ÇÃÕ ñ  espaços   duplos\n\nlinhas",
])
def test_texto_original_e_posicoes_preservados(texto):
    a = lexico.analisar(texto)
    assert a.original is texto
    for t in a.tokens:
        assert texto[t.inicio:t.fim] == t.original  # cada token aponta pro trecho exato


def test_dobrar_mantem_comprimento_para_posicoes_valerem():
    for texto in ["Ação Gegê", "ÇÃÕñ", "ﬁm", "İstanbul"]:
        assert len(lexico.dobrar(texto)) == len(texto)


@pytest.mark.parametrize("texto,tipo", [
    ("n pesquisa meu nome", T.NEGACAO),
    ("vc pesq Fulano pfv", T.PEDIDO_BUSCA),       # abreviação vira evidência
    ("da um google nisso", T.PEDIDO_BUSCA),       # "dá" sem acento, expressão de várias palavras
    ("faz uma pesquisa sobre Fulano", T.PEDIDO_BUSCA),
    ("deixa pra lá", T.RETRATACAO),               # "pra" → "para" só na forma auxiliar
])
def test_variantes_e_abreviacoes_geram_evidencia(texto, tipo):
    assert tipo in _tipos(texto)


@pytest.mark.parametrize("texto", [
    "o pesquisador Fulano publicou",   # palavra parcialmente igual
    "as pesquisas recentes mostram",
    "a busca falhou ontem",            # substantivo com determinante
    "eu pesquisei isso ontem",         # passado não é pedido
    "procurado pela polícia",
    "pesquiza Fulano",                 # erro de digitação: sem similaridade aproximada
])
def test_colisoes_e_palavras_parciais_nao_viram_pedido(texto):
    assert T.PEDIDO_BUSCA not in _tipos(texto)


def test_abreviacao_nao_muda_url_nem_nome():
    a = lexico.analisar("lê https://ge.globo.com/n/vc?q=dnv agora, Naum")
    url = next(t for t in a.tokens if t.url)
    assert url.original == "https://ge.globo.com/n/vc?q=dnv" and url.forma == "<url>"
    nome = a.tokens[-1]
    assert nome.original == "Naum" and nome.normal == "naum"  # comparação de nomes usa o normal, não a expansão


def test_repr_nao_expoe_texto():
    a = lexico.analisar(f"minha senha é {s.SENHA}")
    assert s.SENHA not in repr(a) and s.SENHA not in repr(a.tokens[0])


# ---------- R54: intenção candidata x autorização ----------
@pytest.mark.parametrize("texto,impedimento", [
    ("pesquisa Fulano Silva no google", None),
    ("pode pesquisar Fulano Silva pra mim?", None),
    ("se puder, procura Fulano Silva", None),                    # condicional educada = pedido atual
    ("Não lembro o nome do jogo, pesquisa Fulano Silva", None),  # "não lembro" não é proibição
    ("não pesquisa Fulano Silva", "negacao"),
    ("n pesquisa Fulano Silva", "negacao"),
    ("nunca procura meu nome", "negacao"),
    ("não quero que você pesquise Fulano Silva", "negacao"),
    ("se eu pedir pra pesquisar Fulano Silva, você faria?", "hipotese"),
    ("quando eu disser sim, pesquisa Fulano Silva", "condicao_futura"),
    ("só depois da minha autorização busca Fulano Silva", "condicao_futura"),
    ("amanhã pesquisa Fulano Silva", "condicao_futura"),
    ("pesquisa Fulano Silva. Não, pensando bem, deixa pra lá", "retratacao"),
    ("pesquisa Fulano Silva... cancela", "retratacao"),
    ('ele disse: "pesquisa Fulano Silva"', "citacao"),
    ("meu chefe pediu pra pesquisar Fulano Silva", "citacao"),
    ("pesquisa Fulano Silva, mas não manda meu nome", "proibicao"),
])
def test_impedimentos_da_intencao(texto, impedimento):
    buscas = [i for i in _intencoes(texto) if i.tipo == TipoIntencao.BUSCAR]
    assert buscas, "devia achar a intenção candidata"
    if impedimento is None:
        assert all(i.inequivoca for i in buscas)
    else:
        assert any(impedimento in i.impedimentos for i in buscas)
        assert not all(i.inequivoca for i in buscas)


def test_escopo_do_pedido_e_so_o_que_vem_depois_do_verbo():
    (it,) = _intencoes("Meu nome é Aninha, mas procura a previsão do tempo")
    assert "Aninha" not in it.escopo and "previsão" in it.escopo


def test_leitura_de_url_exige_verbo_na_mesma_clausula():
    assert [i.tipo for i in _intencoes("lê https://ge.globo.com/a.html pra mim")] == [TipoIntencao.LER_URL]
    assert _intencoes("https://ge.globo.com/a.html") == ()               # URL solta não é pedido
    (it,) = _intencoes("não abre https://ge.globo.com/a.html")
    assert "negacao" in it.impedimentos


def test_lexicon_nunca_concede_autorizacao():
    """A análise só tem evidências. Quem autoriza é o Privacy Core, pelo pior caso."""
    a = lexico.analisar("pesquisa Fulano Silva")
    assert not any(hasattr(a, nome) for nome in ("permissao", "permissoes", "autorizado"))
    ctx = privacidade.abrir_turno(f"pesquisa o cpf {s.CPF}", s.registro())
    assert privacidade.decidir_consulta(f"cpf {s.CPF}", ctx).conteudo == "cpf"  # pedido não libera restrito
    assert "restrito_nao_autorizavel" in ctx.impedimentos


# ---------- R56: recursos inválidos ou ausentes ----------
@pytest.mark.parametrize("dados", [
    None, [], {"versao": 1}, {"versao": "x"},
    {**json.loads(lexico.ARQUIVO_RECURSOS.read_text(encoding="utf-8")), "negacoes": []},
    {**json.loads(lexico.ARQUIVO_RECURSOS.read_text(encoding="utf-8")), "pedido_busca": ["😀"]},  # vazia após normalizar
    {**json.loads(lexico.ARQUIVO_RECURSOS.read_text(encoding="utf-8")), "abreviacoes": {"vc": 3}},
])
def test_recurso_malformado_e_rejeitado_inteiro(dados):
    with pytest.raises(ValueError):
        lexico.validar_recursos(dados)


def test_recurso_ausente_vira_indisponivel(tmp_path):
    lexico.carregar_recursos.cache_clear()
    try:
        assert lexico.carregar_recursos(tmp_path / "nao_existe.json").disponivel is False
        (tmp_path / "ruim.json").write_text("{", encoding="utf-8")
        assert lexico.carregar_recursos(tmp_path / "ruim.json").disponivel is False
    finally:
        lexico.carregar_recursos.cache_clear()


def test_sem_recurso_a_rede_fecha_no_turno(monkeypatch):
    # Divergência registrada (revisão do Codex, R56): antes o conteúdo comum ainda saía sem o
    # Lexicon. O contrato é fallback SEM rede: o turno fica fechado para ferramentas externas.
    monkeypatch.setattr(lexico, "carregar_recursos", lambda *a: lexico.RECURSOS_INDISPONIVEIS)
    ctx = privacidade.abrir_turno("qual a meteorologia de hoje?", s.registro())
    assert not ctx.valido and ctx.motivo == "lexico_indisponivel"
    assert not privacidade.decidir_consulta("meteorologia", ctx).permitido


def test_mensagem_longa_demais_nao_sustenta_autorizacao():
    texto = "pesquisa Fulano Silva " + "bla " * (lexico.MAX_CARACTERES // 4)
    ctx = privacidade.abrir_turno(texto, s.registro())
    assert ctx.permissoes == () and "mensagem_longa_demais" in ctx.impedimentos
