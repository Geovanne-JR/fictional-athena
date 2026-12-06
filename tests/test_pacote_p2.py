"""O montador do P2 cobre arquivos que existem e não inclui o que é P3 (voz, escuta, Code, iniciativa)."""
import importlib.util

from athena.config import RAIZ

spec = importlib.util.spec_from_file_location("montar_p2", RAIZ / "scripts" / "auditoria" / "montar_pacote_p2.py")
p2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p2)


def test_todos_os_arquivos_do_p2_existem():
    assert [f for f in p2.PRODUCAO + p2.TESTES if not (RAIZ / f).is_file()] == []


def test_p3_fica_fora_e_as_fronteiras_da_f11_f12_entram():
    for p3 in ("athena/voz.py", "athena/audicao.py", "athena/codigo.py", "athena/codigo_politica.py",
               "athena/code_servico.py", "athena/iniciativa.py"):
        assert p3 not in p2.PRODUCAO
    for f in ("athena/privacidade.py", "athena/admin.py", "athena/prealfa.py", "scripts/memoria/restaurar_armazem.py"):
        assert f in p2.PRODUCAO


def test_prompt_formata_sem_chave_faltando():
    assert "f6d7270 → abc1234" in p2.PROMPT.format(base="f6d7270", commit="abc1234")


def test_pacote_argos_cobre_arquivos_existentes_e_as_fronteiras_mudadas():
    spec_a = importlib.util.spec_from_file_location("montar_argos", RAIZ / "scripts" / "auditoria" / "montar_pacote_argos.py")
    argos = importlib.util.module_from_spec(spec_a)
    spec_a.loader.exec_module(argos)
    assert [f for f in argos.PRODUCAO + argos.TESTES if not (RAIZ / f).is_file()] == []
    assert {"athena/ferramentas.py", "athena/presenca.py", "athena/nucleo.py"} <= set(argos.PRODUCAO)
    assert "ARG-28" in argos.PROMPT and argos.BASE == "cf8d242"
