"""Candidata integrada — portão (falha fechada) e painel único. A configuração homologada não muda."""
import dataclasses
from pathlib import Path

import pytest

from athena import candidata
from athena.config import RAIZ, carregar


@pytest.fixture
def cand():
    return candidata.carregar_candidata()


def test_config_homologada_continua_igual_e_nao_aciona_o_portao():
    cfg = carregar()
    assert not candidata._experimentais_ligadas(cfg)
    assert candidata.portao(cfg, {}) == []
    assert cfg.pasta_dados.resolve() == candidata.PASTA_REAL


def test_candidata_liga_o_experimental_so_com_dados_sinteticos(cand):
    cfg, bruto = cand
    assert cfg.memoria_captura and cfg.memoria_recuperacao and cfg.ariadne and cfg.autoconhecimento
    assert cfg.competencias is False and cfg.rede_real is False and cfg.personalidade == "v042"
    assert cfg.pasta_dados.resolve() != candidata.PASTA_REAL
    assert Path(cfg.arquivo_perfil).name == "perfil.exemplo.md"
    assert candidata.portao(cfg, bruto) == []


@pytest.mark.parametrize("mudanca, problema", [
    (lambda c, b: (c, {}), "dados_sinteticos = true"),
    (lambda c, b: (dataclasses.replace(c, pasta_dados=RAIZ / "data"), b), "data/candidata"),
    (lambda c, b: (dataclasses.replace(c, arquivo_perfil=RAIZ / "config" / "perfil.md"), b), "de exemplo"),
    (lambda c, b: (dataclasses.replace(c, rede_real=True), b), "rede real ligada"),
])
def test_portao_fecha(cand, mudanca, problema):
    cfg, bruto = mudanca(*cand)
    assert any(problema in p for p in candidata.portao(cfg, bruto))


def test_painel_classifica_sem_inventar(cand):
    cfg, _ = cand
    linhas = {l.id: l for l in candidata.painel(cfg)}
    assert linhas["voz"].situacao == linhas["iniciativa"].situacao == linhas["code"].situacao == "bloqueada"
    assert linhas["competencias"].situacao == "desligada" and "sem ganho" in linhas["competencias"].detalhe
    assert linhas["buscar_web"].situacao == "nao_verificada"          # nunca "disponível" sem verificar
    assert linhas["tarefas"].situacao == "nao_verificada" and "v4" in linhas["tarefas"].detalhe
    assert linhas["microfone"].situacao == "nao_existe"
    assert not any(l.situacao == "disponivel" and "homologad" in l.detalhe and l.id != "status_do_pc"
                   for l in linhas.values())


def test_painel_com_armazem_aberto_mostra_disponivel_experimental(cand):
    cfg, _ = cand

    class Arm:
        aberto = True
    linhas = {l.id: l for l in candidata.painel(cfg, armazem=Arm())}
    assert linhas["memoria"].situacao == "disponivel" and "experimental" in linhas["memoria"].detalhe


def test_copia_do_perfil_real_com_outro_nome_nao_passa(cand, tmp_path):
    cfg, bruto = cand
    copia = RAIZ / "config" / "perfil.exemplo.md"
    outro = tmp_path / "meu_perfil_copiado.md"
    outro.write_text(copia.read_text(encoding="utf-8"), encoding="utf-8")
    assert any("de exemplo" in p for p in candidata.portao(dataclasses.replace(cfg, arquivo_perfil=outro), bruto))


@pytest.mark.parametrize("pasta", ["data/dados_reais_renomeados", "outra_pasta/candidata_x"])
def test_pasta_fora_da_lista_de_permissao_nao_passa(cand, pasta):
    cfg, bruto = cand
    assert any("data/candidata" in p for p in candidata.portao(dataclasses.replace(cfg, pasta_dados=RAIZ / pasta), bruto))


def test_pasta_existente_sem_marca_sintetica_nao_passa(cand, tmp_path, monkeypatch):
    cfg, bruto = cand
    monkeypatch.setattr(candidata, "PASTA_REAL", tmp_path.resolve())
    pasta = tmp_path / "candidata_antiga"
    pasta.mkdir()
    (pasta / "memoria").mkdir()
    c2 = dataclasses.replace(cfg, pasta_dados=pasta)
    assert any("não foi criada como sintética" in p for p in candidata.portao(c2, bruto))
    candidata.marcar_sintetica(c2)
    assert candidata.portao(c2, bruto) == []


def test_rede_real_e_recusada_mesmo_sem_experimental_ligado(cand):
    cfg, bruto = cand
    nada = dataclasses.replace(cfg, memoria_captura=False, memoria_recuperacao=False, ariadne=False,
                               autoconhecimento=False, competencias=False, personalidade="base", capacidades=None,
                               rede_real=True)
    assert any("rede real" in p for p in candidata.portao(nada, bruto))


def test_painel_com_portao_fechado_nao_mostra_experimental_disponivel(cand):
    cfg, _ = cand

    class Arm:
        aberto = True
    linhas = {l.id: l for l in candidata.painel(cfg, armazem=Arm(), portao_ok=False)}
    assert linhas["memoria"].situacao == "bloqueada" and "portão" in linhas["memoria"].detalhe


def test_portao_fechado_impede_iniciar(tmp_path, monkeypatch, capsys):
    toml = tmp_path / "ruim.toml"
    texto = candidata.CONFIG_CANDIDATA.read_text(encoding="utf-8").replace("dados_sinteticos = true",
                                                                           "dados_sinteticos = false")
    toml.write_text(texto, encoding="utf-8")
    monkeypatch.setattr("athena.nucleo.Athena", lambda *a, **k: pytest.fail("iniciou com o portão fechado"))
    assert candidata.main(["--config", str(toml), "--iniciar"]) == 2
    assert "PORTÃO FECHADO" in capsys.readouterr().out
