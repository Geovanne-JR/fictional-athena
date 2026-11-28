"""Executa uma operação e MORRE (os._exit) no ponto pedido: queda real de processo.
uso: cenario.py <A|B> <pasta> <gravar|esquecer> <ponto>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from comum import PontosDeQueda  # noqa: E402
from hibrido import ArmazemHibrido  # noqa: E402
from unificado import ArmazemUnificado  # noqa: E402

opcao, pasta, operacao, ponto = sys.argv[1:5]
Classe = ArmazemUnificado if opcao == "A" else ArmazemHibrido
if operacao == "esquecer":
    previo = Classe(Path(pasta))
    previo.gravar("jogo", "xadrez sintetico", "t1", "anota que meu jogo favorito é xadrez sintetico")
    previo.fechar()
a = Classe(Path(pasta), PontosDeQueda(ponto, "processo"))
if operacao == "gravar":
    a.gravar("jogo", "xadrez sintetico", "t1", "anota que meu jogo favorito é xadrez sintetico")
else:
    a.esquecer("jogo")
sys.exit(0)  # chegou ao fim sem cair (ponto não atingido)
