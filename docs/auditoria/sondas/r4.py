import socket, sys
raiz = sys.argv[1]; sys.path.insert(0, raiz); sys.path.insert(0, raiz + "/tests")
import httpx, trafilatura
from athena import ferramentas as fer, privacidade as pv, rede
import sinteticos as s
REG = s.registro(); res = []
def caso(n, d): res.append((n, "DEFEITO" if d else "corrigido"))
sai = lambda q, c: (lambda d: d.conteudo if d.permitido else "")(pv.decidir_consulta(q, c))
for p in ["pesquisa Fulano e Fufu mas não o Fufu", "pesquisa Fulano e Fufu. Não o Fufu.", "pesquisa Fulano e Fufu. O Fufu, não."]:
    caso(f"A1 '{p}' deixa Fufu sair", "Fufu" in sai("Fulano Fufu placar", pv.abrir_turno(p, REG)))
dns = []
socket.getaddrinfo = lambda h, *a, **k: dns.append(h) or [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("186.192.83.12", 0))]
ctx = pv.abrir_turno("oi", REG); orig = pv.decidir_url
pv.decidir_url = lambda *a, **k: (lambda d: (ctx.encerrar(), d)[1])(orig(*a, **k))
rede.liberar_url("https://ge.globo.com/x", ctx); pv.decidir_url = orig
caso("A2 DNS consultado depois de encerrar o turno", bool(dns))
class R:
    def __init__(s_, u): s_.url, s_.status_code, s_.headers, s_.is_redirect = httpx.URL(u), 200, {"content-type": "text/html"}, False
    def raise_for_status(s_): pass
    def iter_bytes(s_): yield b"<p>x</p>"
    def __enter__(s_): return s_
    def __exit__(s_, *x): return False
class Cl:
    def __init__(s_, **k): pass
    def __enter__(s_): return s_
    def __exit__(s_, *x): return False
    def stream(s_, m, u): return R(u)
fer.httpx.Client = Cl
trafilatura.extract = lambda *a, **k: (_ for _ in ()).throw(ValueError("x"))
r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, pv.abrir_turno("oi", REG))
caso("A3 GET concluído some do evento quando a extração falha", r.evento().get("requisicoes_feitas", 0) != 1)
for n, x in res: print(f"{x:10} {n}")
