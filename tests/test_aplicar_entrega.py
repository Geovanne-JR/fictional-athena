"""Aplicador de entregas do Codex: grava só arquivos completos, dentro da worktree, fora das áreas protegidas."""
import importlib.util

import pytest

from athena.config import RAIZ

spec = importlib.util.spec_from_file_location("aplicar", RAIZ / "scripts" / "colaboracao" / "aplicar_entrega.py")
ap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ap)


def test_extrai_arquivos_completos_e_tolera_cerca_de_codigo():
    t = "resumo\n=== ARQUIVO: docs/a.md ===\n```markdown\n# A\nlinha\n```\n=== FIM ===\nfim\n=== ARQUIVO: x/b.py ===\nb = 1\n=== FIM ===\n"
    assert ap.extrair(t) == {"docs/a.md": "# A\nlinha\n", "x/b.py": "b = 1\n"}


@pytest.mark.parametrize("caminho", ["../fora.py", "/abs.py", ".git/config", "data/memoria.db", ".env", "config/perfil.md"])
def test_recusa_caminho_fora_ou_protegido(tmp_path, caminho):
    with pytest.raises(SystemExit):
        ap.seguro(tmp_path, caminho)


def test_marcador_sem_fim_e_duplicado_sao_recusados():
    with pytest.raises(SystemExit):
        ap.extrair("=== ARQUIVO: a.py ===\nx = 1\n")
    with pytest.raises(SystemExit):
        ap.extrair("=== ARQUIVO: a.py ===\n1\n=== FIM ===\n=== ARQUIVO: a.py ===\n2\n=== FIM ===\n")


def test_aplica_so_com_a_flag(tmp_path):
    e = tmp_path / "e.md"
    e.write_text("=== ARQUIVO: n/a.txt ===\nola\n=== FIM ===\n", encoding="utf-8")
    w = tmp_path / "w"
    w.mkdir()
    assert ap.main([str(e), str(w)]) == 0 and not (w / "n" / "a.txt").exists()
    assert ap.main([str(e), str(w), "--aplicar"]) == 0 and (w / "n" / "a.txt").read_text(encoding="utf-8") == "ola\n"
