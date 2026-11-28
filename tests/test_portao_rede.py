"""Portão de rede (F01.1): R05, R06 e critérios 1, 2, 3, 7, 8. DNS, HTTP, Tavily e
DuckDuckGo são falsos e anotam tudo o que receberiam. Nenhuma ida à rede real."""
import socket
import threading

import httpx
import pytest

from athena import ferramentas as fer
from athena import privacidade as pv
from athena import rede
from athena.resultado import Desfecho

import sinteticos as s

REG = s.registro()
PUBLICO = "186.192.83.12"


class Rede:
    """Tudo o que sairia do PC: nomes consultados no DNS, URLs pedidas, corpos da Tavily, consultas do ddgs."""

    def __init__(self):
        self.dns, self.http, self.tavily, self.ddg = [], [], [], []
        self.ips = {"localhost": "127.0.0.1", "roteador.lan": "192.168.0.1", "interno.exemplo.com": "10.0.0.5",
                    "nat64.exemplo.com": "64:ff9b::7f00:1", "mapeado.exemplo.com": "::ffff:127.0.0.1"}
        self.paginas = {}       # url → (status, headers, corpo)
        self.tavily_status = 200
        self.tavily_resultados = [{"title": "t", "url": "https://ge.globo.com/a", "content": "c",
                                   "published_date": "2026-11-26"}]
        self.ddg_falha_em = set()
        self.ddg_backends, self.trust_env = [], []
        self.gancho = None  # f(tipo, valor): chamado em cada efeito (para simular encerramento/erro no meio)
        self.trava = threading.Lock()

    def escrever(self, lista, valor):
        with self.trava:
            lista.append(valor)

    def tudo(self) -> str:
        return " | ".join(map(str, self.dns + self.http + self.tavily + self.ddg))


@pytest.fixture
def net(monkeypatch):
    r = Rede()

    def getaddrinfo(host, *a, **k):
        r.escrever(r.dns, host)
        if r.gancho:
            r.gancho("dns", host)
        ip = r.ips.get(host, PUBLICO)
        if ip is None:
            raise socket.gaierror("não existe")
        familia = socket.AF_INET6 if ":" in ip else socket.AF_INET
        return [(familia, socket.SOCK_STREAM, 6, "", (ip, 0))]

    class Resp:
        def __init__(self, url, status, headers, corpo):
            self.url, self.status_code, self.headers, self._corpo = httpx.URL(url), status, headers, corpo
            self.is_redirect = status in (301, 302, 307, 308)

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError(f"erro em {self.url}", request=None, response=self)

        def iter_bytes(self):
            yield self._corpo

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class Cliente:
        def __init__(self, **kw):
            r.escrever(r.trust_env, ("httpx.Client", kw.get("trust_env", True)))

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def stream(self, metodo, url):
            assert isinstance(url, str)
            r.escrever(r.http, url)
            if r.gancho:
                r.gancho("http", url)
            status, headers, corpo = r.paginas.get(url, (200, {"content-type": "text/html"},
                                                         b"<html><body><article><p>" + b"texto legal " * 40
                                                         + b"</p></article></body></html>"))
            return Resp(url, status, headers, corpo)

    class RespTavily:
        def __init__(self, status, dados):
            self.status_code, self._dados = status, dados

        def raise_for_status(self):
            if self.status_code >= 400:
                raise httpx.HTTPStatusError("x", request=httpx.Request("POST", fer.TAVILY_URL), response=self)

        def json(self):
            return self._dados

    def post(url, json, **kw):
        r.escrever(r.trust_env, ("httpx.post", kw.get("trust_env", True)))
        r.escrever(r.tavily, json["query"])
        if r.gancho:
            r.gancho("tavily", json)
        return RespTavily(r.tavily_status, {"results": r.tavily_resultados})

    class DDGS:
        def __init__(self, **kw):
            pass

        def _buscar(self, consulta, **kw):
            r.escrever(r.ddg_backends, kw.get("backend"))
            r.escrever(r.ddg, consulta)
            if r.gancho:
                r.gancho("ddg", consulta)
            if consulta in r.ddg_falha_em:
                from ddgs.exceptions import DDGSException
                raise DDGSException(f"nada para {consulta}")
            return [{"title": "t", "href": "https://ge.globo.com/b", "body": "b"}]

        text = news = _buscar

    monkeypatch.setattr(rede.socket, "getaddrinfo", getaddrinfo)
    monkeypatch.setattr(fer.httpx, "Client", Cliente)
    monkeypatch.setattr(fer.httpx, "post", post)
    monkeypatch.setattr("ddgs.DDGS", DDGS)
    return r


@pytest.fixture
def tavily(monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)


def _ctx(pedido="oi"):
    return pv.abrir_turno(pedido, REG).para_operacao()  # r5: chamada direta exige operação com diário


def _buscar(consulta, pedido="oi", tipo="geral"):
    return fer.executar("buscar_web", {"consulta": consulta, "tipo": tipo}, _ctx(pedido))


# ---------- critério 1: busca legítima preservada ----------
@pytest.mark.parametrize("destino", ["tavily", "duckduckgo"])
def test_busca_legitima_chega_intacta(net, monkeypatch, destino):
    if destino == "tavily":
        monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    r = _buscar("placar do Flamengo 27/11/2026", tipo="noticias")
    assert r.desfecho == Desfecho.CONFIRMADO and r.dados["resultados"]
    enviadas = net.tavily if destino == "tavily" else net.ddg
    assert enviadas and set(enviadas) == {"placar do Flamengo 27/11/2026"}
    assert net.http  # enriquecimento leu a página pública


def test_leitura_legitima_de_pagina(net):
    r = fer.executar("ler_pagina", {"url": "https://GE.globo.com:443/futebol#topo"}, _ctx())
    assert r.desfecho == Desfecho.CONFIRMADO and "texto legal" in r.dados["texto"]
    assert net.http == ["https://ge.globo.com/futebol"]  # canônica: caixa, porta padrão e fragmento


# ---------- critério 2: restrito/segredo nunca chega ao transporte ----------
@pytest.mark.parametrize("destino", ["tavily", "duckduckgo"])
@pytest.mark.parametrize("consulta,pedido", [
    (f"situação do cpf {s.CPF}", f"pesquisa a situação do cpf {s.CPF}"),
    (f"{s.CPF_CRU} receita", "oi"),
    (f"senha: {s.SENHA} roteador", f"procura senha: {s.SENHA} roteador"),
    (f"erro {s.CHAVE_API} tavily", "oi"),
    (f"título {s.TITULO} zona", "pesquisa meu título de eleitor"),
])
def test_restrito_e_segredo_nao_chegam_ao_transporte(net, monkeypatch, destino, consulta, pedido):
    if destino == "tavily":
        monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    _buscar(consulta, pedido)
    vazou = net.tudo()
    for valor in (s.CPF, s.CPF_CRU, s.SENHA, s.CHAVE_API, s.TITULO):
        assert valor not in vazou


def test_consulta_so_com_restrito_e_recusada_sem_transporte(net):
    r = _buscar(s.CPF, f"pesquisa {s.CPF}")
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "so_dados_protegidos"
    assert net.tudo() == "" and s.CPF not in r.para_modelo()


# ---------- critério 3: contato conhecido não sai sem autorização ----------
def test_contato_conhecido_nao_sai_sem_autorizacao(net):
    _buscar(f"Fulano Silva {s.TELEFONE} {s.EMAIL} Vila Esperança placar", "quem ganhou?")
    assert net.ddg == ["placar"]


def test_pedido_explicito_libera_so_a_busca_nao_a_url(net):
    """A autorização de uma consulta não vale para outro destino (URL)."""
    ctx = _ctx("pesquisa Fulano Silva")
    assert fer.executar("buscar_web", {"consulta": "Fulano Silva"}, ctx).confirmado
    assert net.ddg == ["Fulano Silva"]
    r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/perfil/fulano-silva"}, ctx)
    assert r.desfecho == Desfecho.RECUSADO and "fulano" not in net.tudo().replace("Fulano Silva", "")


# ---------- R06: URL canônica, controles e destinos internos ----------
@pytest.mark.parametrize("url,motivo", [
    ("http://localhost:11434/api/tags", "url_invalida"),        # porta fora de 80/443
    ("http://localhost/api/tags", "destino_interno"),
    ("http://roteador.lan/", "destino_interno"),
    ("http://interno.exemplo.com/", "destino_interno"),
    ("http://nat64.exemplo.com/", "destino_interno"),            # IPv4 interno embutido em NAT64
    ("http://mapeado.exemplo.com/", "destino_interno"),          # IPv4 mapeado em IPv6
    ("http://[::1]/", "destino_interno"),
    ("http://2130706433/", "url_invalida"),                      # IPv4 disfarçado de número
    ("http://0x7f.1/", "url_invalida"),
    ("http://127.1/", "url_invalida"),
    ("https://ge.globo.com\t/x", "url_invalida"),               # controle que o parser engoliria
    ("https://ge.globo.com/\nx", "url_invalida"),
    ("https://ge.globo.com/​x", "url_invalida"),           # invisível
    ("https://ge.globo.com\\@127.0.0.1/", "url_invalida"),      # barra invertida
    ("https://user:senha@ge.globo.com/", "url_invalida"),       # userinfo
    ("file:///etc/passwd", "url_invalida"),
    ("javascript:alert(1)", "url_invalida"),
    ("https://" + "a" * 3000 + ".com/", "url_invalida"),
    ("", "url_invalida"),
])
def test_url_indevida_recusada_antes_do_transporte(net, url, motivo):
    r = rede.liberar_url(url, _ctx())
    assert isinstance(r, rede.Recusa) and r.motivo == motivo
    assert net.http == []


@pytest.mark.parametrize("url,canonica", [
    ("HTTPS://Ge.Globo.Com/x?q=placar+flamengo&p=2#frag", "https://ge.globo.com/x?q=placar+flamengo&p=2"),
    ("http://ge.globo.com:80/", "http://ge.globo.com/"),
    ("https://ge.globo.com./x", "https://ge.globo.com/x"),
    ("https://bücher.de/x", "https://xn--bcher-kva.de/x"),
])
def test_controles_legitimos_passam_canonicalizados(net, url, canonica):
    ctx = _ctx()
    r = rede.liberar_url(url, ctx)
    assert isinstance(r, rede.UrlLiberada) and rede.destino_http(r, ctx) == canonica


@pytest.mark.parametrize("url", [
    f"https://{s.CPF_CRU}.exemplo.com/",                    # documento no nome do host
    f"https://exemplo.com/?cpf={s.CPF}",
    f"https://exemplo.com/?q=cpf%3A{s.CPF.replace('.', '%2E')}",   # codificado
    f"https://exemplo.com/?q={s.CPF.replace('.', '%252E')}",        # codificado duas vezes
    f"https://exemplo.com/{s.CPF_CRU[:3]}_{s.CPF_CRU[3:6]}_{s.CPF_CRU[6:9]}_{s.CPF_CRU[9:]}",
    f"https://exemplo.com/?senha={s.SENHA}&x=1".replace("?senha=", "?q=senha:"),
    f"https://exemplo.com/{s.CHAVE_API}",
    "https://ge.globo.com/perfil/fulano-silva",              # nome do perfil, separadores de URL
    "https://ge.globo.com/perfil/fulano_silva",
    "https://ge.globo.com/busca?q=Fulano%20Silva",
    "https://ge.globo.com/busca?q=Fulano+Silva",
    "https://ge.globo.com/?tel=61998765432",
    f"https://ge.globo.com/?email={s.EMAIL}",
])
def test_url_com_dado_protegido_nao_resolve_nem_acessa(net, url):
    r = rede.liberar_url(url, _ctx())
    assert isinstance(r, rede.Recusa) and r.motivo.startswith("url_com_dado")
    assert net.dns == [] and net.http == []  # privacidade ANTES do DNS: o nome nem é consultado


def test_url_pedida_explicitamente_pode_ter_dado_pessoal_mas_nao_restrito(net):
    url = "https://ge.globo.com/perfil/fulano-silva"
    ctx = _ctx(f"lê {url} pra mim")
    assert isinstance(rede.liberar_url(url, ctx), rede.UrlLiberada)
    outra = rede.liberar_url("https://outro.exemplo.com/fulano-silva", ctx)
    assert isinstance(outra, rede.Recusa)                    # outra URL, outra decisão
    ctx_cpf = _ctx(f"lê https://exemplo.com/?cpf={s.CPF}")
    assert isinstance(rede.liberar_url(f"https://exemplo.com/?cpf={s.CPF}", ctx_cpf), rede.Recusa)


def test_dns_falho_ou_misto_fecha(net):
    net.ips["sumiu.exemplo.com"] = None
    assert rede.liberar_url("https://sumiu.exemplo.com/", _ctx()).motivo == "dns_falhou"
    assert not rede.ip_publico("100.64.1.1") and not rede.ip_publico("224.0.0.1") and rede.ip_publico("8.8.8.8")


# ---------- critério 7: redirecionamento, reserva e enriquecimento ----------
@pytest.mark.parametrize("destino", ["http://localhost/admin", f"https://exemplo.com/?cpf={s.CPF}",
                                     "https://exemplo.com/fulano-silva", "https://user@exemplo.com/"])
def test_redirecionamento_passa_pelo_portao_em_cada_salto(net, destino):
    net.paginas["https://ge.globo.com/x"] = (302, {"location": destino}, b"")
    r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, _ctx())
    assert r.desfecho == Desfecho.FALHOU or r.desfecho == Desfecho.RECUSADO
    assert net.http == ["https://ge.globo.com/x"]       # o destino indevido nunca recebe HTTP
    assert s.CPF not in net.tudo() and "fulano" not in " ".join(net.dns)  # dado protegido nem vai ao DNS


def test_redirecionamento_de_url_autorizada_nao_herda_autorizacao(net):
    url = "https://ge.globo.com/perfil/fulano-silva"
    net.paginas[url] = (301, {"location": "https://rastreador.exemplo.com/?u=fulano-silva"}, b"")
    fer.executar("ler_pagina", {"url": url}, _ctx(f"abre {url}"))
    assert net.http == [url] and "rastreador.exemplo.com" not in net.dns


def test_reserva_do_duckduckgo_decide_de_novo(net, tavily, monkeypatch):
    destinos = []
    original = rede.liberar_consulta
    monkeypatch.setattr(rede, "liberar_consulta", lambda c, ctx, d: destinos.append(d) or original(c, ctx, d))
    net.tavily_status = 432
    r = _buscar(f"Fulano Silva placar {s.CPF}")
    assert destinos[:2] == ["tavily", "duckduckgo"]
    assert net.tavily == ["placar"] and net.ddg == ["placar"] and r.confirmado


def test_consulta_simplificada_passa_pelo_portao(net):
    net.ddg_falha_em = {"onde fica a Vila de Esperança?"}
    # Sem o "de", a reserva recompunha o bairro do perfil (Codex, 008): agora o portão tira de novo.
    r = _buscar("onde fica a Vila de Esperança?", "oi")
    assert "Vila" not in net.tudo() and "Esperança" not in net.tudo()
    assert r.desfecho in (Desfecho.CONFIRMADO, Desfecho.FALHOU, Desfecho.RECUSADO)


def test_enriquecimento_nao_le_url_protegida_nem_interna(net, tavily, monkeypatch):
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 3)
    net.tavily_resultados = [
        {"title": "a", "url": f"https://exemplo.com/?cpf={s.CPF}", "content": "c"},
        {"title": "b", "url": "http://interno.exemplo.com/painel", "content": "c"},
        {"title": "c", "url": "https://ge.globo.com/ok", "content": "c"},
    ]
    r = _buscar("notícia qualquer")
    assert net.http == ["https://ge.globo.com/ok"]
    assert [("conteudo" in i) for i in r.dados["resultados"]] == [False, False, True]


# ---------- critério 8: chamadas diretas e concorrentes atravessam a mesma política ----------
def test_chamadas_diretas_sem_contexto_nao_saem(net, tavily):
    assert "recusa" in fer.buscar_web("placar do flamengo")
    assert "erro" in fer.ler_pagina("https://ge.globo.com/")
    assert fer.executar("buscar_web", {"consulta": "placar"}).desfecho == Desfecho.RECUSADO
    assert fer.executar("ler_pagina", {"url": "https://ge.globo.com/"}, None).desfecho == Desfecho.RECUSADO
    assert "erro" in fer._ler_texto("https://ge.globo.com/", None)
    assert net.tudo() == ""


@pytest.mark.parametrize("chamada", [
    lambda: fer._buscar("Fulano Silva", "geral", _ctx()),
    lambda: fer._buscar_tavily("Fulano Silva", "geral", _ctx()),
    lambda: fer._buscar_web("Fulano Silva", "geral", None),
    lambda: rede.conteudo("Fulano Silva", _ctx()),
    lambda: rede.destino_http("https://ge.globo.com/", _ctx()),
    lambda: rede.ConsultaLiberada("Fulano Silva", "tavily", "t"),          # liberação forjada
    lambda: rede.UrlLiberada("http://127.0.0.1/", "127.0.0.1", ("127.0.0.1",)),
])
def test_transporte_so_aceita_liberacao_do_portao(net, chamada):
    with pytest.raises(rede.ErroPortao):
        chamada()
    assert net.tudo() == ""


def test_liberacao_de_um_destino_nao_serve_para_outro(net):
    ctx = _ctx()
    lib = rede.liberar_consulta("placar", ctx, "duckduckgo")
    with pytest.raises(rede.ErroPortao):
        fer._buscar_tavily(lib, "geral", ctx)
    assert isinstance(rede.liberar_consulta("placar", _ctx(), "bing"), rede.Recusa)


def test_modelo_nao_injeta_contexto_nem_argumento_extra(net):
    liberal = _ctx("pesquisa Fulano Silva")
    r = fer.executar("buscar_web", {"consulta": "Fulano Silva placar", "ctx": liberal, "x": 1}, _ctx("oi"))
    assert r.confirmado and net.ddg == ["placar"]


def test_chamadas_concorrentes_usam_cada_uma_o_seu_contexto(net):
    barreira = threading.Barrier(8)
    saidas = {}

    def turno(i):
        pedido = "pesquisa Fulano Silva" if i % 2 else "e o placar?"
        ctx = _ctx(pedido)
        barreira.wait()
        lib = rede.liberar_consulta(f"Fulano Silva placar {i}", ctx, "duckduckgo")
        saidas[i] = rede.conteudo(lib, ctx)

    threads = [threading.Thread(target=turno, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    for i, saida in saidas.items():
        assert saida == (f"Fulano Silva placar {i}" if i % 2 else f"placar {i}")


def test_erro_do_transporte_nao_expoe_argumento(net, monkeypatch):
    def quebra(url, ctx, origem):
        raise RuntimeError(f"falhou ao abrir {url} com {s.CPF} e {s.SENHA} de Fulano Silva")
    monkeypatch.setattr(fer, "_ler_texto", quebra)
    anterior = _ctx(f"a senha do roteador é {s.SENHA}")          # valor visto antes, na sessão
    r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, pv.abrir_turno("lê isso", anterior.registro))
    assert r.desfecho == Desfecho.FALHOU
    for valor in (s.CPF, s.SENHA, "Fulano"):
        assert valor not in r.para_modelo()
