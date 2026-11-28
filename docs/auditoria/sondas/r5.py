import inspect, socket, sys, tempfile, pathlib, dataclasses
raiz = sys.argv[1]; sys.path.insert(0, raiz); sys.path.insert(0, raiz + "/tests")
from athena import ferramentas as fer, privacidade as pv, rede, nucleo
from athena.cerebro import ChamadaFerramenta, Evento
from athena.config import carregar
import sinteticos as s
REG = s.registro(); res = []
def caso(n, d): res.append((n, "DEFEITO" if d else "corrigido"))
dns = []
socket.getaddrinfo = lambda h, *a, **k: dns.append(h) or [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("186.192.83.12", 0))]
try:
    rede.resolver("ge.globo.com", 443) if len(inspect.signature(rede.resolver).parameters) == 2 else rede.resolver("ge.globo.com", 443, pv.abrir_turno("oi", REG))
except Exception:
    pass
caso("1 resolver() direto consulta o DNS sem admissão", bool(dns))
d = pv.decidir_consulta("Fulano Silva placar", pv.abrir_turno("pesquisa Fulano Silva, sem a palavra Fulano", REG))
caso("2 'Fulano Silva' sai apesar de 'sem a palavra Fulano'", "Fulano" in d.conteudo)
buscas = []
class D:
    def __init__(self, **k): pass
    def text(self, q, **k): buscas.append(q); return [{"title": "t", "href": "https://ge.globo.com/x", "body": "b"}]
    news = text
import ddgs; ddgs.DDGS = D; fer.LER_AUTOMATICO = 0
cfg = carregar(); cfg.pasta_dados = pathlib.Path(tempfile.mkdtemp()); a = nucleo.Athena(cfg); a.registro = REG
class C:
    modelo = "f"; n = 0
    def conversar(self, *x, **k):
        C.n += 1
        if C.n == 1:
            yield Evento("ferramentas", [ChamadaFerramenta("buscar_web", {"consulta": "placar"}), ChamadaFerramenta("buscar_web", {"consulta": "placar"})])
        else:
            yield Evento("texto", "Ok.")
    def gerar_consulta(self, *x, **k): return "x"
    def descarregar(self): return True
a.cerebro = C()
evs = [e.dado for e in a.responder("oi") if e.tipo == "desfecho"]
contados = sum((e.get("efeitos") or {}).get("busca", 0) for e in evs)
caso("3 cache conta a mesma busca duas vezes", contados != len(buscas))
for n, x in res: print(f"{x:10} {n}")
