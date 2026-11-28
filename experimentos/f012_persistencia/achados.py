"""Achados que não são falha de invariante, mas pesam na comparação."""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from hibrido import ArmazemHibrido  # noqa: E402
from unificado import ArmazemUnificado  # noqa: E402

TEXTO = "anota que meu jogo favorito é xadrez sintetico"
for op, Classe in (("A", ArmazemUnificado), ("B", ArmazemHibrido)):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([sys.executable, str(Path(__file__).with_name("cenario.py")), op, d, "gravar", "gravar:antes_commit"])
        a = Classe(Path(d))
        info = a.recuperar()
        print(f"{Classe.nome}: queda antes do COMMIT da gravação → fato={a.ler('jogo')!r}, "
              f"origem com o texto ainda no histórico={TEXTO in a.historico()}, recuperação={info}")
