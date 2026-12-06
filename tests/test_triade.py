"""Operação Tríade — garantias permanentes derivadas das medições: sem ciclo de importação; ambiente = trava; licenças
triadas; verificador de instalação sem dado pessoal rastreado. Sem rede; nada instalado."""
import importlib.util

from athena.config import RAIZ


def _mod(caminho, nome):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / caminho)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_athena_nao_tem_ciclo_de_importacao():
    est = _mod("scripts/atlas/analise_estatica.py", "analise_estatica")
    assert est.ciclos(est.importacoes(RAIZ / "athena")) == []


def test_ambiente_igual_a_trava_e_dados_pessoais_fora_do_git():
    ver = _mod("scripts/hefesto/verificar_instalacao.py", "verificar_instalacao")
    assert ver.conferir_trava() == []
    assert ver.rastreados_pessoais() == []


def test_licencas_triadas_sem_copyleft_forte_nas_dependencias():
    lic = _mod("scripts/hefesto/licencas.py", "licencas")
    import importlib.metadata as md
    revisar = [d.metadata["Name"] for d in md.distributions()
               if d.metadata["Name"] and d.metadata["Name"] != "athena" and lic.classe(lic.licenca(d)) == "REVISAR"]
    assert revisar == []                                   # o próprio projeto ainda não declara licença (decisão do dono)


def test_verificador_falha_fechado_fora_de_um_repositorio(tmp_path, monkeypatch):
    """Achado da revisão cruzada do Codex: git que falha não pode virar 'nenhum dado pessoal rastreado'."""
    ver = _mod("scripts/hefesto/verificar_instalacao.py", "verificar_instalacao2")
    monkeypatch.setattr(ver, "RAIZ", tmp_path)                     # pasta sem .git
    problemas = ver.rastreados_pessoais()
    assert problemas and "não deu para conferir" in problemas[0]
