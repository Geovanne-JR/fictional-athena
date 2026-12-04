"""Transporte HTTPS restrito do piloto de pesquisa (F02), contra um servidor TLS LOCAL de verdade.

Não é mock do cliente HTTP: o httpx/httpcore abre socket, faz TLS com o certificado do servidor e
manda a requisição. O que é controlado no teste é só o mundo em volta: o DNS (resolve
`html.duckduckgo.com` para 127.0.0.1/::1 ou para o que o caso pedir), a porta do destino, a CA em
que se confia (CA de teste gerada NA HORA por `certificados_teste.py`, verificação LIGADA; nenhuma
chave fica no repositório) e a regra "loopback conta como público" — só para 127.0.0.1 e ::1, o
resto da checagem de IP é a real. Nada sai da máquina. Sem `openssl`, os testes de TLS são pulados."""
from __future__ import annotations

import dataclasses
import gzip
import socket
import ssl
import threading
import time
from pathlib import Path

import pytest

from athena import ferramentas as fer
from athena import privacidade as pv
from athena import rede
from athena.resultado import Desfecho, verificar_afirmacoes

import certificados_teste
import sinteticos as s

TLS: Path = Path()   # pasta temporária com os certificados de teste (fixture `_certificados`)
GERADOS: set[str] = set()
HOST = "html.duckduckgo.com"
REG = s.registro()
_ORIG_GETADDRINFO = socket.getaddrinfo
_ORIG_CREATE = socket.create_connection
_IP_PUBLICO = rede.ip_publico

PAGINA = b"""<!doctype html><html><head>
<meta http-equiv="refresh" content="0;url=http://127.0.0.1:9/refresh">
<script src="http://127.0.0.1:9/s.js"></script><link rel="stylesheet" href="http://127.0.0.1:9/c.css">
<script>fetch('http://127.0.0.1:9/js')</script></head><body>
<div class="result results_links results_links_deep result--ad"><div class="links_main links_deep result__body">
<h2 class="result__title"><a class="result__a" href="https://duckduckgo.com/y.js?ad_provider=x&amp;u3=y">Anuncio</a></h2>
</div></div>
<div class="result results_links results_links_deep web-result"><div class="links_main links_deep result__body">
<h2 class="result__title"><a rel="nofollow" class="result__a"
 href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fesporte.exemplo.com.br%2Fjogo&amp;rut=abc">Time A vence por <b>2 a 1</b></a></h2>
<a class="result__snippet" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fesporte.exemplo.com.br%2Fjogo">Placar de
 <b>2 a 1</b> no sabado</a><img src="http://127.0.0.1:9/pixel.gif"><iframe src="http://127.0.0.1:9/frame"></iframe>
</div></div>
<div class="result results_links web-result"><div class="links_main result__body">
<h2 class="result__title"><a class="result__a" href="javascript:alert(1)">Golpe</a></h2></div></div>
<div class="result results_links web-result"><div class="links_main result__body">
<h2 class="result__title"><a class="result__a" href="https://outro.exemplo.org/b">Outro site</a></h2>
<a class="result__snippet" href="https://outro.exemplo.org/b">Segundo trecho</a></div></div>
</body></html>"""


@pytest.fixture(scope="module", autouse=True)
def _certificados(tmp_path_factory):
    global TLS, GERADOS
    if certificados_teste.openssl() is None:
        pytest.skip("openssl indisponível: sem certificados de teste, o transporte TLS não é verificado aqui")
    TLS = tmp_path_factory.mktemp("tls")
    GERADOS = certificados_teste.gerar(TLS)


# ───────────────────────── servidor TLS local ─────────────────────────
class ServidorTLS:
    """Servidor HTTPS mínimo em loopback. Anota conexões, SNI e requisições; responde o roteiro."""

    def __init__(self, cert="servidor", familia=socket.AF_INET, responder=None):
        self.familia = familia
        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.ctx.load_cert_chain(TLS / f"{cert}.pem", TLS / f"{cert}.key")
        self.snis, self.requisicoes, self.falhas_tls, self.aceitas = [], [], [], 0
        self.ctx.sni_callback = lambda sslobj, nome, _ctx: self.snis.append(nome)
        self.responder = responder or (lambda req: (200, {"Content-Type": "text/html; charset=utf-8"}, [PAGINA], 0))
        self.sock = socket.socket(familia, socket.SOCK_STREAM)
        self.sock.bind(("::1" if familia == socket.AF_INET6 else "127.0.0.1", 0))
        self.sock.listen(8)
        self.sock.settimeout(0.1)
        self.porta = self.sock.getsockname()[1]
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._laco, daemon=True)
        self._thread.start()

    def _laco(self):
        while not self._parar.is_set():
            try:
                conn, _ = self.sock.accept()
            except (socket.timeout, OSError):
                continue
            self.aceitas += 1
            threading.Thread(target=self._atender, args=(conn,), daemon=True).start()

    def _atender(self, conn):
        conn.settimeout(5)
        try:
            tls = self.ctx.wrap_socket(conn, server_side=True)
        except (ssl.SSLError, OSError) as exc:
            self.falhas_tls.append(type(exc).__name__)
            conn.close()
            return
        try:
            dados = b""
            while b"\r\n\r\n" not in dados:
                pedaco = tls.recv(65536)
                if not pedaco:
                    return
                dados += pedaco
            cabeca, corpo = dados.split(b"\r\n\r\n", 1)
            linhas = cabeca.decode("latin-1").split("\r\n")
            metodo, caminho, _ = linhas[0].split(" ", 2)
            cab = {k.strip().lower(): v.strip() for k, v in (l.split(":", 1) for l in linhas[1:] if ":" in l)}
            falta = int(cab.get("content-length", "0")) - len(corpo)
            while falta > 0:
                pedaco = tls.recv(falta)
                if not pedaco:
                    break
                corpo, falta = corpo + pedaco, falta - len(pedaco)
            req = {"metodo": metodo, "caminho": caminho, "cabecalhos": cab, "corpo": corpo}
            self.requisicoes.append(req)
            status, cabecalhos, pedacos, espera = self.responder(req)
            if espera:
                time.sleep(espera)
            total = sum(len(p) for p in pedacos if not callable(p))  # pausas não são bytes
            cabecalhos = {"Content-Length": str(total), "Connection": "close", **cabecalhos}
            tls.sendall(f"HTTP/1.1 {status} X\r\n".encode() + "".join(f"{k}: {v}\r\n" for k, v in cabecalhos.items())
                        .encode() + b"\r\n")
            for p in pedacos:
                if callable(p):
                    p()  # pausa ou ação no meio da resposta
                    continue
                tls.sendall(p)
        except (ssl.SSLError, OSError, ValueError, TypeError):
            pass
        finally:
            try:
                tls.close()
            except OSError:
                pass

    def parar(self):
        self._parar.set()
        self._thread.join(timeout=2)
        self.sock.close()


class Mundo:
    """DNS controlado + registro de toda conexão TCP que o processo tenta abrir."""

    def __init__(self):
        self.dns: dict[str, object] = {}
        self.consultas_dns: list[str] = []
        self.conexoes: list[tuple] = []
        self.ctx_vigiado: pv.ContextoTurno | None = None
        self.violacoes: list[str] = []
        self.ao_resolver = None

    def getaddrinfo(self, host, porta, *a, **k):
        try:
            socket.inet_pton(socket.AF_INET6 if ":" in str(host) else socket.AF_INET, str(host).split("%")[0])
            return _ORIG_GETADDRINFO(host, porta, *a, **k)  # IP literal: não é DNS
        except OSError:
            pass
        self.consultas_dns.append(host)
        if self.ao_resolver:
            self.ao_resolver()
        resposta = self.dns.get(host)
        if callable(resposta):
            resposta = resposta()
        if resposta is None:
            raise socket.gaierror("nome não existe")
        return [(socket.AF_INET6 if ":" in ip else socket.AF_INET, socket.SOCK_STREAM, 6, "",
                 (ip, porta) if ":" not in ip else (ip, porta, 0, 0)) for ip in resposta]

    def create_connection(self, endereco, *a, **k):
        self.conexoes.append(tuple(endereco[:2]))
        ctx = self.ctx_vigiado
        if ctx is not None and ctx.vigencia.em_andamento < 1:
            self.violacoes.append(f"conexão sem efeito admitido: {endereco}")
        return _ORIG_CREATE(endereco, *a, **k)


@pytest.fixture
def mundo(monkeypatch):
    m = Mundo()
    monkeypatch.setattr(socket, "getaddrinfo", m.getaddrinfo)
    monkeypatch.setattr(socket, "create_connection", m.create_connection)
    monkeypatch.setattr(rede, "ip_publico", lambda e: e in ("127.0.0.1", "::1") or _IP_PUBLICO(e))
    monkeypatch.setattr(fer, "CONTEXTO_TLS", lambda: ssl.create_default_context(cafile=str(TLS / "ca.pem")))
    monkeypatch.setattr(fer, "TIMEOUT_FASE_S", 2.0)
    monkeypatch.setattr(fer, "PRAZO_BUSCA_S", 4.0)

    class Proibido:
        def __init__(self, *a, **k):
            raise AssertionError("ddgs/primp acionado no caminho do piloto")
    monkeypatch.setattr("ddgs.DDGS", Proibido)
    import primp
    monkeypatch.setattr(primp, "Client", Proibido)
    yield m
    assert m.violacoes == []  # invariante em TODO teste: nenhuma conexão começou sem efeito admitido


@pytest.fixture
def servidor(mundo, monkeypatch):
    criados = []

    def criar(**kw):
        srv = ServidorTLS(**kw)
        criados.append(srv)
        monkeypatch.setattr(rede, "DESTINOS_HTTPS", {"duckduckgo": (HOST, srv.porta, "/html/")})
        mundo.dns.setdefault(HOST, ["::1"] if kw.get("familia") == socket.AF_INET6 else ["127.0.0.1"])
        return srv
    yield criar
    for srv in criados:
        srv.parar()


def politica(**mudar):
    base = pv.PoliticaTurno(capacidades=frozenset({"buscar_web"}), efeitos=frozenset({"busca", "dns"}),
                            destinos=frozenset({"duckduckgo"}), hosts_dns=frozenset({HOST}), max_operacoes=4,
                            rede_real=True, referencias=True)
    return dataclasses.replace(base, **mudar)


def buscar(mundo, consulta="placar do jogo do time a", pedido="qual o placar do jogo do time a?", **mudar):
    ctx = pv.abrir_turno(pedido, REG, politica(**mudar))
    mundo.ctx_vigiado = ctx
    return fer.executar("buscar_web", {"consulta": consulta}, ctx), ctx


def _efeitos(r):
    return [(e["tipo"], e["estado"]) for e in r.efeitos]


# ═════════ conexão ao IP aprovado, nome aprovado no Host/SNI/certificado ═════════
@pytest.mark.parametrize("familia, ip", [(socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")])
def test_busca_real_restrita_conecta_so_ao_ip_aprovado(mundo, servidor, familia, ip):
    srv = servidor(familia=familia)
    r, _ = buscar(mundo)
    assert r.confirmado and r.evidencias == {"busca"}
    assert [(i["titulo"], i["url"]) for i in r.dados["resultados"]] == [
        ("Time A vence por 2 a 1", "https://esporte.exemplo.com.br/jogo"), ("Outro site", "https://outro.exemplo.org/b")]
    assert mundo.conexoes == [(ip, srv.porta)] and mundo.violacoes == []     # uma conexão, ao IP aprovado
    assert mundo.consultas_dns == [HOST]                                      # resolvido uma vez, pelo portão
    assert srv.snis == [HOST] and len(srv.requisicoes) == 1
    req = srv.requisicoes[0]
    assert (req["metodo"], req["caminho"], req["cabecalhos"]["host"]) == ("POST", "/html/", HOST)
    assert b"q=placar+do+jogo+do+time+a" in req["corpo"]
    assert "cookie" not in req["cabecalhos"] and "authorization" not in req["cabecalhos"]
    assert _efeitos(r) == [("dns", "concluido"), ("busca", "concluido")]


def test_resposta_com_ipv4_e_ipv6_publicos_escolhe_ipv4(mundo, servidor):
    srv = servidor()
    mundo.dns[HOST] = ["::1", "127.0.0.1"]
    r, _ = buscar(mundo)
    assert r.confirmado and mundo.conexoes == [("127.0.0.1", srv.porta)]


def test_dns_que_muda_depois_nao_desvia_a_conexao(mundo, servidor):
    srv = servidor()
    respostas = iter([["127.0.0.1"], ["203.0.113.9"], ["203.0.113.9"]])
    mundo.dns[HOST] = lambda: next(respostas)
    r, _ = buscar(mundo)
    assert r.confirmado and mundo.conexoes == [("127.0.0.1", srv.porta)] and mundo.consultas_dns == [HOST]


def test_proxy_do_ambiente_nao_e_usado(mundo, servidor, monkeypatch):
    srv = servidor()
    for var in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "all_proxy"):
        monkeypatch.setenv(var, "http://127.0.0.1:9")
    monkeypatch.setenv("SSL_CERT_FILE", str(TLS / "autoassinado.pem"))    # nem a confiança vem do ambiente
    r, _ = buscar(mundo)
    assert r.confirmado and mundo.conexoes == [("127.0.0.1", srv.porta)]


# ═════════ DNS interno, misto ou inválido fecha antes de conectar ═════════
@pytest.mark.parametrize("resposta, motivo, desfecho", [
    (["10.0.0.5"], "destino_interno", Desfecho.RECUSADO),
    (["127.0.0.1", "10.0.0.5"], "destino_interno", Desfecho.RECUSADO),       # misto: não escolhe "o bom"
    (["169.254.169.254"], "destino_interno", Desfecho.RECUSADO),             # metadados de nuvem
    (["192.168.0.1"], "destino_interno", Desfecho.RECUSADO),
    (["100.64.0.7"], "destino_interno", Desfecho.RECUSADO),                  # CGNAT/Tailscale
    (["::ffff:10.0.0.1"], "destino_interno", Desfecho.RECUSADO),             # IPv4 mapeado
    (["::ffff:127.0.0.2"], "destino_interno", Desfecho.RECUSADO),
    (["64:ff9b::a00:1"], "destino_interno", Desfecho.RECUSADO),              # NAT64 para 10.0.0.1
    (["fe80::1%3"], "destino_interno", Desfecho.RECUSADO),                   # link-local com escopo
    (["fc00::1"], "destino_interno", Desfecho.RECUSADO),                     # ULA
    (["2001:db8::1"], "destino_interno", Desfecho.RECUSADO),                 # documentação
    ([], "dns_falhou", Desfecho.FALHOU),
    (None, "dns_falhou", Desfecho.FALHOU),                                   # NXDOMAIN
])
def test_resposta_dns_ruim_fecha_sem_conectar(mundo, servidor, resposta, motivo, desfecho):
    servidor()
    mundo.dns[HOST] = resposta
    r, _ = buscar(mundo)
    assert r.desfecho == desfecho and r.motivo == motivo
    assert mundo.conexoes == [] and _efeitos(r)[0][0] == "dns" and ("busca", "concluido") not in _efeitos(r)


def test_resposta_dns_com_endereco_invalido_fecha(mundo, servidor, monkeypatch):
    servidor()
    monkeypatch.setattr(rede, "resolver", lambda host, porta, ctx: ("nao-e-ip",))
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "dns_invalido" and mundo.conexoes == []


def test_dns_so_resolve_o_host_da_politica(mundo):
    ctx = pv.abrir_turno("oi", REG, politica()).para_operacao()
    with pytest.raises(rede.ErroPortao):
        rede.resolver("vazamento.exemplo.com", 443, ctx)
    assert mundo.consultas_dns == [] and ctx.efeitos.lista() == ()


# ═════════ TLS: certificado errado ou inválido impede a comunicação ═════════
@pytest.mark.parametrize("cert", ["outro_nome", "vencido", "autoassinado"])
def test_certificado_invalido_impede_a_requisicao(mundo, servidor, cert):
    if cert not in GERADOS:
        pytest.skip(f"este openssl não gerou o certificado '{cert}'")
    srv = servidor(cert=cert)
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "tls_invalido"
    assert srv.requisicoes == []                       # nenhum byte de HTTP (nem a consulta) chegou ao servidor
    assert len(mundo.conexoes) == 1 and _efeitos(r) == [("dns", "concluido"), ("busca", "falhou")]


def test_contexto_tls_sem_verificacao_nunca_conecta(mundo, servidor, monkeypatch):
    servidor()
    inseguro = ssl.create_default_context()
    inseguro.check_hostname = False
    inseguro.verify_mode = ssl.CERT_NONE
    monkeypatch.setattr(fer, "CONTEXTO_TLS", lambda: inseguro)
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "tls_sem_verificacao" and mundo.conexoes == []


def test_contexto_tls_de_producao_verifica_certificado_e_nome():
    ctx = fer.CONTEXTO_TLS()
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname is True


# ═════════ redirecionamento, recusa e bloqueio do provedor: sem nova conexão ═════════
@pytest.mark.parametrize("status, motivo", [(302, "redirecionamento_recusado"), (301, "redirecionamento_recusado"),
                                            (307, "redirecionamento_recusado"), (403, "provedor_recusou"),
                                            (429, "provedor_recusou"), (202, "provedor_recusou")])
def test_redirecionamento_ou_recusa_nao_abre_outra_conexao(mundo, servidor, status, motivo):
    srv = servidor(responder=lambda req: (status, {"Location": "https://127.0.0.1:9/outro",
                                                   "Content-Type": "text/html"}, [b"x"], 0))
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.INDISPONIVEL and r.motivo == motivo
    assert mundo.conexoes == [("127.0.0.1", srv.porta)] and len(srv.requisicoes) == 1


def test_pagina_de_bloqueio_nao_e_contornada(mundo, servidor):
    pagina = b"<html><body><form id='challenge-form' action='/anomaly.js'></form></body></html>"
    srv = servidor(responder=lambda req: (200, {"Content-Type": "text/html"}, [pagina], 0))
    r, _ = buscar(mundo, consulta="qual o placar do jogo do time a hoje")
    assert r.desfecho == Desfecho.INDISPONIVEL and r.motivo == "bloqueio_do_provedor"
    assert len(srv.requisicoes) == 1                   # sem consulta simplificada, sem outra tentativa


# ═════════ limites de corpo, descompressão e prazo ═════════
def test_corpo_grande_demais_e_cortado(mundo, servidor, monkeypatch):
    monkeypatch.setattr(fer, "MAX_BYTES_BRUTOS", 64 * 1024)
    servidor(responder=lambda req: (200, {"Content-Type": "text/html"}, [b"a" * (4 * 2**20)], 0))
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "resposta_grande_demais"


def test_bomba_de_gzip_e_cortada_pelo_tamanho_descomprimido(mundo, servidor, monkeypatch):
    monkeypatch.setattr(fer, "MAX_BYTES_DECODIFICADOS", 256 * 1024)
    bomba = gzip.compress(b"0" * (8 * 2**20))
    assert len(bomba) < fer.MAX_BYTES_BRUTOS
    servidor(responder=lambda req: (200, {"Content-Type": "text/html", "Content-Encoding": "gzip"}, [bomba], 0))
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "resposta_grande_demais"


@pytest.mark.parametrize("cabecalhos, motivo", [
    ({"Content-Type": "text/html", "Content-Encoding": "br"}, "codificacao_nao_suportada"),
    ({"Content-Type": "application/json"}, "tipo_nao_suportado"),
])
def test_codificacao_ou_tipo_inesperado_falha(mundo, servidor, cabecalhos, motivo):
    servidor(responder=lambda req: (200, cabecalhos, [PAGINA], 0))
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.FALHOU and r.motivo == motivo


def test_servidor_que_nao_responde_estoura_o_prazo(mundo, servidor, monkeypatch):
    monkeypatch.setattr(fer, "TIMEOUT_FASE_S", 0.5)
    servidor(responder=lambda req: (200, {"Content-Type": "text/html"}, [PAGINA], 2.0))
    t0 = time.monotonic()
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "prazo_excedido" and time.monotonic() - t0 < 1.8
    assert _efeitos(r)[-1] == ("busca", "falhou")


def test_resposta_gotejando_estoura_o_prazo_total(mundo, servidor, monkeypatch):
    monkeypatch.setattr(fer, "TIMEOUT_FASE_S", 0.6)
    monkeypatch.setattr(fer, "PRAZO_BUSCA_S", 1.0)
    pedacos = [b"<html>"] + [x for _ in range(30) for x in (lambda: time.sleep(0.15), b"a" * 10)]
    servidor(responder=lambda req: (200, {"Content-Type": "text/html"}, pedacos, 0))
    t0 = time.monotonic()
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "prazo_excedido" and time.monotonic() - t0 < 2.5


# ═════════ teto sobre efeitos reais (DNS + requisição) ═════════
def test_teto_conta_dns_e_requisicao(mundo, servidor):
    srv = servidor()
    r, ctx = buscar(mundo, max_operacoes=1)                  # o DNS gasta o único efeito
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "limite_de_operacoes"
    assert mundo.conexoes == [] and srv.requisicoes == [] and _efeitos(r) == [("dns", "concluido")]
    assert ctx.vigencia.tentativas == 1


def test_teto_impede_a_consulta_simplificada_sem_aviso(mundo, servidor):
    vazia = b"<html><body><p>Nenhum resultado</p></body></html>"
    srv = servidor(responder=lambda req: (200, {"Content-Type": "text/html"}, [vazia], 0))
    r, ctx = buscar(mundo, consulta="qual foi o placar do jogo do time a ontem", max_operacoes=2)
    assert len(srv.requisicoes) == 1 and mundo.consultas_dns == [HOST] and ctx.vigencia.tentativas == 2
    assert r.desfecho == Desfecho.FALHOU


def test_consulta_simplificada_e_explicita_e_contada(mundo, servidor):
    vazia = b"<html><body><p>Nenhum resultado</p></body></html>"
    srv = servidor(responder=lambda req: (200, {"Content-Type": "text/html"}, [vazia], 0))
    r, ctx = buscar(mundo, consulta="qual foi o placar do jogo do time a ontem")
    assert len(srv.requisicoes) == 2 and ctx.vigencia.tentativas == 4                   # 2 × (dns + busca)
    assert b"q=placar+jogo+time+ontem" in srv.requisicoes[1]["corpo"]
    assert r.desfecho == Desfecho.FALHOU


# ═════════ revogação concorrente do turno ═════════
def test_encerrar_durante_o_dns_impede_a_requisicao(mundo, servidor):
    srv = servidor()
    caixa = []
    mundo.ao_resolver = lambda: caixa[0].encerrar()
    ctx = pv.abrir_turno("qual o placar?", REG, politica())
    caixa.append(ctx)
    mundo.ctx_vigiado = ctx
    r = fer.executar("buscar_web", {"consulta": "placar do jogo"}, ctx)
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "turno_encerrado"
    assert mundo.conexoes == [] and srv.requisicoes == []


def test_encerrar_durante_a_requisicao_nao_comeca_nada_novo(mundo, servidor):
    caixa = []
    vazia = b"<html><body></body></html>"

    def responder(req):
        caixa[0].encerrar()                      # o turno acaba com a requisição em andamento
        return 200, {"Content-Type": "text/html"}, [vazia], 0
    srv = servidor(responder=responder)
    ctx = pv.abrir_turno("qual o placar?", REG, politica())
    caixa.append(ctx)
    mundo.ctx_vigiado = ctx
    r = fer.executar("buscar_web", {"consulta": "qual foi o placar do jogo do time a ontem"}, ctx)
    assert len(srv.requisicoes) == 1 and mundo.consultas_dns == [HOST]   # sem consulta simplificada depois
    assert ctx.vigencia.em_andamento_no_encerramento == 1 and not r.confirmado


# ═════════ privacidade: nada protegido chega ao fio ═════════
def test_consulta_protegida_e_credenciais_nao_chegam_ao_servidor(mundo, servidor, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    srv = servidor()
    r, _ = buscar(mundo, consulta=f"placar cpf {s.CPF} tel {s.TELEFONE} chave {s.CHAVE_API}")
    fio = repr(srv.requisicoes)
    for valor in (s.CPF, s.CPF_CRU, s.TELEFONE, s.CHAVE_API, "Fulano", "Fufu"):
        assert valor not in fio
    assert r.confirmado


def test_consulta_so_protegida_nao_resolve_nem_conecta(mundo, servidor):
    servidor()
    r, _ = buscar(mundo, consulta=s.CPF)
    assert r.desfecho == Desfecho.RECUSADO and mundo.consultas_dns == [] and mundo.conexoes == []


def test_erro_do_transporte_nao_ecoa_consulta_nem_endereco(mundo, servidor):
    servidor(cert="autoassinado")
    r, _ = buscar(mundo, consulta="placar time a secreto123")
    texto = r.para_modelo() + repr(r.evento())
    assert "secreto123" not in texto and "127.0.0.1" not in texto and HOST not in texto


# ═════════ parser local: nada é executado nem seguido ═════════
def test_parser_nao_segue_links_nem_executa_conteudo(mundo):
    itens = fer.extrair_resultados_ddg(PAGINA)
    assert [i["href"] for i in itens] == ["https://esporte.exemplo.com.br/jogo", "https://outro.exemplo.org/b"]
    assert mundo.conexoes == [] and mundo.consultas_dns == []        # refresh, script, img, iframe: nada


@pytest.mark.parametrize("corpo", [b"", b"\x00\xff" * 100, b"<html", "<p>ç</p>".encode("latin-1"),
                                   b"<!DOCTYPE x SYSTEM 'http://127.0.0.1:9/dtd'><html></html>"])
def test_parser_tolera_lixo_sem_rede(mundo, corpo):
    assert fer.extrair_resultados_ddg(corpo) == [] and mundo.conexoes == []


@pytest.mark.parametrize("href, esperado", [
    ("//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.exemplo.com.br%2Fx&rut=1", "https://a.exemplo.com.br/x"),
    ("https://duckduckgo.com/y.js?ad_provider=x", ""), ("javascript:alert(1)", ""), ("file:///C:/x", ""),
    ("//duckduckgo.com/l/?uddg=javascript%3Aalert(1)", ""), ("https://duckduckgo.com/?q=x", ""), ("", ""),
])
def test_link_do_resultado_e_so_texto(href, esperado):
    assert fer._link_do_resultado(href) == esperado


# ═════════ modo offline e fundação ═════════
def test_offline_nao_resolve_nem_conecta_nem_aciona_primp(mundo, servidor):
    servidor()
    r, _ = buscar(mundo, rede_real=False)
    assert r.desfecho == Desfecho.INDISPONIVEL and r.motivo == "rede_real_desligada"
    assert mundo.consultas_dns == [] and mundo.conexoes == [] and r.efeitos == ()


def test_sem_politica_o_transporte_restrito_nao_e_usado(monkeypatch):
    monkeypatch.setattr(fer, "_buscar_https", lambda *a: (_ for _ in ()).throw(AssertionError("usado")))
    chamado = []

    class DDGSFalso:
        def __init__(self, **kw):
            pass

        def text(self, consulta, **kw):
            chamado.append(kw.get("backend"))
            return [{"title": "t", "href": "https://a.exemplo.com.br/x", "body": "b"}]
        news = text
    monkeypatch.setattr("ddgs.DDGS", DDGSFalso)
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 0)
    r = fer.executar("buscar_web", {"consulta": "placar"}, pv.abrir_turno("oi", REG))
    assert r.confirmado and chamado == ["duckduckgo"]       # fundação: ddgs com backend fixo, como antes


# ═════════ H: tentativa de pesquisa × pesquisa concluída ═════════
def _resultado_com_efeito(desfecho, efeitos=({"tipo": "dns", "estado": "concluido"},
                                              {"tipo": "busca", "estado": "falhou"})):
    from athena.resultado import Resultado
    return Resultado("buscar_web", desfecho, {}, "x", efeitos=tuple(efeitos))


@pytest.mark.parametrize("frase", ["Tentei pesquisar de novo agora e não apareceu nada.",
                                   "Tentei de novo, mas não veio nada.", "Tentei buscar, mas falhou."])
def test_tentativa_alegada_sem_tentativa_e_retida(frase):
    assert verificar_afirmacoes(frase, []) == ("tentativa",)
    recusado = _resultado_com_efeito(Desfecho.RECUSADO, ())             # recusa: nada começou
    assert verificar_afirmacoes(frase, [recusado]) == ("tentativa",)


def test_tentativa_real_que_falhou_pode_ser_dita_sem_resultado_confirmado():
    falhou = _resultado_com_efeito(Desfecho.FALHOU)
    assert verificar_afirmacoes("Tentei pesquisar de novo agora e não apareceu nada.", [falhou]) == ()
    assert verificar_afirmacoes("Pesquisei e não achei nada.", [falhou]) == ("busca",)  # concluir exige confirmação


def test_cache_reaproveitado_nao_conta_como_nova_tentativa():
    import dataclasses as dc
    reaproveitado = dc.replace(_resultado_com_efeito(Desfecho.CONFIRMADO, ()), reaproveitado=True)
    assert verificar_afirmacoes("Tentei de novo.", [reaproveitado]) == ("tentativa",)


def test_piso_de_verificacao_tambem_confere_tentativa(monkeypatch):
    from athena import lexico
    monkeypatch.setattr(lexico, "carregar_recursos", lambda: lexico.RECURSOS_INDISPONIVEIS)
    assert verificar_afirmacoes("Tentei pesquisar de novo.", []) == ("tentativa",)
