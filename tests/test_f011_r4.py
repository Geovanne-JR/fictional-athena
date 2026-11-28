"""F01.1 r4 — causas estruturais do último parecer (consentimento, admissão de efeitos, registro
de efeitos), testadas como INVARIANTES sobre caminhos parametrizados. Sem rede, só sintéticos."""
import threading

import httpx
import pytest

from athena import ferramentas as fer
from athena import privacidade as pv, rede
from athena.resultado import Desfecho

import sinteticos as s
from test_portao_rede import net  # noqa: F401

REG = s.registro()


def _ctx(pedido="oi"):
    return pv.abrir_turno(pedido, REG)


def _sai(consulta, ctx):
    d = pv.decidir_consulta(consulta, ctx)
    return d.conteudo if d.permitido else None


# ═════════ A1 — exclusão e retratação valem na mensagem inteira ═════════
@pytest.mark.parametrize("pedido", [
    "pesquisa Fulano e Fufu, exceto Fufu",
    "pesquisa Fulano e Fufu mas não o Fufu",          # reproduções do parecer
    "pesquisa Fulano e Fufu. Não o Fufu.",
    "pesquisa Fulano e Fufu; nem o Fufu",
    "pesquisa Fulano e Fufu. O Fufu, não.",           # negação no fim do trecho
    "pesquisa Fulano e Fufu. Fufu também não.",
    "Não o Fufu. Pesquisa Fulano e Fufu.",            # exclusão antes do pedido: ambiguidade, vale a exclusão
    "pesquisa Fulano e Fufu!\nSem o Fufu",
    "pesquisa Fulano e FUFU. Menos o fufu, tá?",
])
def test_exclusao_em_qualquer_frase_prevalece(pedido):
    assert _sai("Fulano Fufu placar", _ctx(pedido)) == "Fulano placar"


@pytest.mark.parametrize("pedido,consulta,esperado", [
    ("busca (61) 99876-5432 e Fufu. Mas não o 61998765432.", "61 99876-5432 Fufu", "Fufu"),
    (f"pesquisa {s.EMAIL} e Fufu. Não o {s.EMAIL.upper()}.", f"{s.EMAIL} Fufu", "Fufu"),
])
def test_exclusao_entre_frases_em_forma_equivalente(pedido, consulta, esperado):
    assert _sai(consulta, _ctx(pedido)) == esperado


@pytest.mark.parametrize("pedido", [
    "pesquisa Fulano e Fufu. Pensando bem, esquece.",     # retratação posterior em outra frase
    "pesquisa Fulano e Fufu.\nCancela.",
    "pesquisa Fulano e Fufu. Mas não o dele.",            # exclusão por referência: indeterminada
    "pesquisa Fulano e Fufu. Sem meu apelido.",
])
def test_retratacao_ou_exclusao_indeterminada_nao_autoriza_nada_pessoal(pedido):
    assert _sai("Fulano Fufu placar", _ctx(pedido)) == "placar"


@pytest.mark.parametrize("pedido,consulta", [
    ("Não lembro o nome, pesquisa Fufu", "Fufu"),
    ("pesquisa Fulano e Fufu, sem pressa", "Fulano Fufu"),
    ("pesquisa Fufu. Não sei mais nada no momento", "Fufu"),
    ("pesquisa Fulano Silva no google", "Fulano Silva"),
    ("se puder, procura Fulano Silva", "Fulano Silva"),
])
def test_pedidos_legitimos_preservados(pedido, consulta):
    assert _sai(consulta, _ctx(pedido)) == consulta


def test_negacao_com_pronome_e_tratada_como_ambigua():
    """Registrado: "não sei mais nada DELE" pode se referir ao termo pedido; sem como saber, não concede."""
    assert _sai("Fufu", _ctx("pesquisa Fufu. Não sei mais nada dele")) is None


def test_exclusao_entre_frases_vence_url_pedida(net):
    url = "https://ge.globo.com/perfil/fulano-silva"
    r = rede.liberar_url(url, _ctx(f"lê {url}. Mas não o Fulano Silva.").para_operacao())
    assert isinstance(r, rede.Recusa) and r.motivo == "url_com_dado_excluido" and net.dns == []


# ═════════ A2 — todo efeito externo (inclusive DNS) passa pela admissão ═════════
@pytest.fixture
def admissoes(monkeypatch):
    """Conta admissões ativas: cada primitiva de rede falsa exige uma em curso."""
    ativas, violacoes = [0], []
    trava = threading.Lock()
    ini, fim = pv.Vigencia.iniciar_tentativa, pv.Vigencia.terminar_tentativa

    def iniciar(self):
        ok = ini(self)
        if ok:
            with trava:
                ativas[0] += 1
        return ok

    def terminar(self):
        with trava:
            ativas[0] -= 1
        fim(self)

    monkeypatch.setattr(pv.Vigencia, "iniciar_tentativa", iniciar)
    monkeypatch.setattr(pv.Vigencia, "terminar_tentativa", terminar)
    return ativas, violacoes


def _vigiar(net, ativas, violacoes, encerrar_em=None, ctx_box=None):
    estado = {"encerrado": False}

    def gancho(tipo, valor):
        if ativas[0] <= 0 or estado["encerrado"]:
            violacoes.append((tipo, "sem admissão" if ativas[0] <= 0 else "após encerrar"))
        if encerrar_em == tipo and not estado["encerrado"]:
            ctx_box[0].encerrar()
            estado["encerrado"] = True
    net.gancho = gancho
    return estado


CAMINHOS = {
    "ddg_geral": lambda: ("buscar_web", {"consulta": "placar"}),
    "ddg_noticias": lambda: ("buscar_web", {"consulta": "placar", "tipo": "noticias"}),
    "leitura": lambda: ("ler_pagina", {"url": "https://ge.globo.com/x"}),
    "leitura_redirect": lambda: ("ler_pagina", {"url": "https://ge.globo.com/r"}),
}


@pytest.mark.parametrize("tavily", [False, True])
@pytest.mark.parametrize("caminho", list(CAMINHOS))
def test_nenhum_efeito_sem_admissao_em_caminho_normal(net, admissoes, monkeypatch, tavily, caminho):
    if tavily:
        monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 2)
    net.paginas["https://ge.globo.com/r"] = (302, {"location": "https://ge.globo.com/x"}, b"")
    ativas, violacoes = admissoes
    _vigiar(net, ativas, violacoes)
    nome, args = CAMINHOS[caminho]()
    fer.executar(nome, args, _ctx())
    assert net.tudo() and violacoes == []


@pytest.mark.parametrize("ponto", ["dns", "http", "ddg", "tavily"])
@pytest.mark.parametrize("caminho", list(CAMINHOS))
def test_nada_novo_comeca_depois_do_encerramento(net, admissoes, monkeypatch, ponto, caminho):
    monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 2)
    net.paginas["https://ge.globo.com/r"] = (302, {"location": "https://ge.globo.com/x"}, b"")
    ativas, violacoes = admissoes
    ctx = _ctx()
    _vigiar(net, ativas, violacoes, encerrar_em=ponto, ctx_box=[ctx])
    nome, args = CAMINHOS[caminho]()
    fer.executar(nome, args, ctx)
    assert violacoes == []


@pytest.mark.parametrize("decisao", ["decidir_url", "decidir_consulta"])
def test_encerrar_entre_a_decisao_e_o_efeito_nao_deixa_sair_nem_o_dns(net, monkeypatch, decisao):
    ctx = _ctx()
    original = getattr(pv, decisao)

    def decide_e_encerra(*a, **k):
        d = original(*a, **k)
        ctx.encerrar()          # encerramento concorrente logo após a decisão de privacidade
        return d
    monkeypatch.setattr(pv, decisao, decide_e_encerra)
    nome = "ler_pagina" if decisao == "decidir_url" else "buscar_web"
    args = {"url": "https://ge.globo.com/x"} if nome == "ler_pagina" else {"consulta": "placar"}
    r = fer.executar(nome, args, ctx)
    assert net.dns == [] and net.http == [] and net.ddg == [] and r.desfecho == Desfecho.RECUSADO


# ═════════ A3 — o registro dos efeitos independe do caminho de retorno ═════════
def _confere_diario(r, net):
    contagem = {t: sum(1 for e in r.efeitos if e["tipo"] == t) for t in ("dns", "http", "busca")}
    assert contagem == {"dns": len(net.dns), "http": len(net.http), "busca": len(net.ddg) + len(net.tavily)}
    assert r.evento().get("requisicoes_feitas", 0) == len(net.http)
    corpo = repr(r.efeitos) + str(r.evento())
    assert "ge.globo.com" not in corpo and "placar" not in corpo     # só tipo e estado


@pytest.mark.parametrize("cenario", ["extracao_quebra", "corpo_quebra", "503", "png", "vazio", "redirects_demais",
                                     "dns_falha_2o", "ok"])
def test_diario_de_efeitos_bate_com_o_que_saiu(net, monkeypatch, cenario):
    url = "https://ge.globo.com/r"
    net.paginas[url] = (302, {"location": "https://ge.globo.com/y"}, b"")
    destinos = {
        "503": (503, {"content-type": "text/html"}, b"x"),
        "png": (200, {"content-type": "image/png"}, b"x"),
        "vazio": (200, {"content-type": "text/html"}, b"  "),
    }
    if cenario in destinos:
        net.paginas["https://ge.globo.com/y"] = destinos[cenario]
    if cenario == "extracao_quebra":
        import trafilatura
        monkeypatch.setattr(trafilatura, "extract", lambda *a, **k: (_ for _ in ()).throw(ValueError("x")))
    if cenario == "corpo_quebra":
        net.gancho = lambda tipo, v: (_ for _ in ()).throw(httpx.ReadError("x")) if tipo == "http" and v.endswith("/y") else None
    if cenario == "redirects_demais":
        net.paginas["https://ge.globo.com/y"] = (302, {"location": url}, b"")
    if cenario == "dns_falha_2o":
        net.paginas[url] = (302, {"location": "https://sumiu.exemplo.com/y"}, b"")
        net.ips["sumiu.exemplo.com"] = None
    r = fer.executar("ler_pagina", {"url": url}, _ctx())
    _confere_diario(r, net)
    if cenario == "extracao_quebra":
        assert r.desfecho == Desfecho.FALHOU and r.motivo == "extracao_falhou"
        assert [x["estado"] for x in r.dados["saltos"]] == ["respondido", "respondido"]
    if cenario == "ok":
        assert r.confirmado


def test_diario_registra_falha_do_efeito(net):
    net.gancho = lambda tipo, v: (_ for _ in ()).throw(httpx.ConnectError("x")) if tipo == "http" else None
    r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, _ctx())
    assert [e["estado"] for e in r.efeitos if e["tipo"] == "http"] == ["falhou"]


@pytest.mark.parametrize("tavily", [False, True])
def test_diario_de_busca_com_enriquecimento(net, monkeypatch, tavily):
    if tavily:
        monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 2)
    r = fer.executar("buscar_web", {"consulta": "placar", "tipo": "noticias"}, _ctx())
    _confere_diario(r, net)


def test_operacoes_tem_diarios_separados_no_mesmo_turno(net):
    ctx = _ctx()
    a = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, ctx)
    b = fer.executar("buscar_web", {"consulta": "placar"}, ctx)
    assert {e["tipo"] for e in a.efeitos} == {"dns", "http"}                  # leitura: só DNS + HTTP
    assert "busca" in {e["tipo"] for e in b.efeitos}                            # busca (+ enriquecimento dela)
    assert len(b.efeitos) + len(a.efeitos) == len(net.dns) + len(net.http) + len(net.ddg)
    assert ctx.efeitos is None   # o contexto do turno não acumula; cada chamada tem o seu
