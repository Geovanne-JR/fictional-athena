"""Sondas dos 4 bloqueadores da F01.2 (I3, I5, I6/I8, I7). Roda na Etapa B e na r2. Sem rede."""
import sqlite3, sys, tempfile, threading, time
from pathlib import Path
raiz = sys.argv[1]; sys.path[:0] = [raiz, raiz + "/tests"]
from athena import persistencia as pe
import sinteticos as s
REG = s.registro(); res = []
def caso(n, d): res.append((n, "DEFEITO" if d else "corrigido"))
def nova(**kw): return pe.Armazem(Path(tempfile.mkdtemp()), REG, **kw)
def disco(p): return b"".join(x.read_bytes() for x in Path(p).iterdir() if x.is_file() and x.name != "chave.hmac")
# I3
a = nova(); a.gravar("pref", "rosa", origem="minha preferência é rosa", turno="a1")
a.gravar("obs", "rosa branca", origem="a flor observada foi rosa branca", turno="a1")
q = "SELECT o.* FROM fatos f JOIN origens o ON o.id=f.origem_id WHERE f.chave='obs'"
antes = a.db.execute(q).fetchall(); a.esquecer("pref")
caso("I3 origem do fato independente alterada", a.db.execute(q).fetchall() != antes)
# I5
p = Path(tempfile.mkdtemp()); a = pe.Armazem(p, REG); a.gravar("cor", "turquesa", origem="cor turquesa", turno="a1")
if hasattr(a, "_revalidar"):  # versão B: pausa logo após a revalidação real
    outro = pe.Armazem(p, REG); orig = a._revalidar
    def pausa(*x):
        ok = orig(*x); outro.esquecer("cor"); return ok
    a._revalidar = pausa
    caso("I5 valor entregue após esquecimento confirmado", a.ler("cor").dados.get("valor") == "turquesa")
else:
    dentro, soltar, m = threading.Event(), threading.Event(), {}
    outro = pe.Armazem(p, REG)
    a._queda = lambda pt: (dentro.set(), soltar.wait(5)) if pt == "entregar:dentro" else None
    t = threading.Thread(target=lambda: (a.ler("cor"), m.update(entregue=time.monotonic()))); t.start(); dentro.wait(5)
    t2 = threading.Thread(target=lambda: (outro.esquecer("cor"), m.update(conf=time.monotonic()))); t2.start()
    time.sleep(0.3); soltar.set(); t.join(); t2.join()
    caso("I5 valor entregue após esquecimento confirmado", m["conf"] < m["entregue"])
# I6/I8
p = Path(tempfile.mkdtemp()); w2 = pe.Armazem(p, REG); ext = {}
def interf(pt):
    if pt == "limpeza:apos_checkpoint" and not ext:
        l = sqlite3.connect(p / "memoria.db", isolation_level=None); l.execute("BEGIN"); l.execute("SELECT 1 FROM fatos").fetchall()
        ext["l"] = l; w2.esquecer("k2")
w1 = pe.Armazem(p, REG, queda=interf)
w1.gravar("k1", "valor um sintetico", origem="x", turno="a1"); w1.gravar("k2", "valor dois sintetico", origem="y", turno="a1")
w1.esquecer("k1"); w1.fechar(); w2.fechar()
r = pe.Armazem(p, REG); rec = r.ultima_recuperacao["limpeza_fisica"]; r.fechar()
caso("I6/I8 recuperação diz 'concluida' com valor no WAL", rec == "concluida" and b"valor dois sintetico" in disco(p))
ext["l"].close()
# I7
a = nova(); g = a.gravar("marcador", "MARCADORSINTETICO", origem="minha api key: MARCADORSINTETICO", turno="a1")
caso("I7 segredo da origem gravado no valor", g.confirmado)
for n, x in res: print(f"{x:10} {n}")
