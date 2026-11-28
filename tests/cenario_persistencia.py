"""Executa uma operação do armazém e MORRE (os._exit) no ponto pedido. Só para testes.
uso: cenario_persistencia.py <pasta> <init|gravar|esquecer> <ponto>"""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "tests")]
from athena.persistencia import Armazem  # noqa: E402
import sinteticos as s  # noqa: E402

pasta, op, ponto = Path(sys.argv[1]), sys.argv[2], sys.argv[3]


def cair(nome):
    if nome == ponto:
        os._exit(77)


REG = s.registro()
if op == "esquecer":
    pre = Armazem(pasta, REG)
    pre.gravar("jogo", "xadrez sintetico", origem="anota que meu jogo é xadrez sintetico", turno="a1")
    pre.fechar()
if op == "entregar_lento":   # leitor em OUTRO processo: segura a entrega até o arquivo 'soltar' existir
    import time
    leitor = Armazem(pasta, REG)

    def consumir(valor):
        (pasta / "dentro").write_text(valor)
        while not (pasta / "soltar").exists():
            time.sleep(0.01)
        (pasta / "entregue_em").write_text(repr(time.time()))

    r = leitor.entregar("jogo", consumir)
    print("encontrado" if r.dados.get("encontrado") else "ausente")
    sys.exit(0)
a = Armazem(pasta, REG, queda=cair)
if op == "gravar":
    a.gravar("jogo", "xadrez sintetico", origem="anota que meu jogo é xadrez sintetico", turno="a1")
elif op == "esquecer":
    a.esquecer("jogo")
print(a._caminho_chave().read_bytes().hex() if op == "init" else "ok")
sys.exit(0)
