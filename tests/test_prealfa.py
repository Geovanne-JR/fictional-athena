"""Candidata pré-alfa: verificação antes de iniciar, modalidades, perfis (usar/voltar), instantâneo e encerramento.
Sintético; sem rede (Ollama simulado), sem modelo; nunca toca na pasta data/ real."""
import dataclasses
from pathlib import Path

import pytest

from athena import candidata, prealfa
from athena.config import RAIZ

CANDIDATA = RAIZ / "config" / "athena_candidata.toml"
OFICIAL = RAIZ / "config" / "athena.toml"


def ollama_ok(u):
    return {"version": "0.9"} if u.endswith("version") else {"models": [{"name": "gemma4:12b-it-qat"}]}


def ollama_fora(u):
    raise ConnectionError("recusado")


@pytest.fixture
def pasta_lab(tmp_path, monkeypatch):
    """A candidata com a pasta de dados numa pasta temporária (o portão continua o mesmo, só a raiz 'data' muda)."""
    monkeypatch.setattr(candidata, "PASTA_REAL", tmp_path.resolve())
    cfg0, bruto = candidata.carregar_candidata(CANDIDATA)
    cfg = dataclasses.replace(cfg0, pasta_dados=tmp_path / "candidata_teste")
    monkeypatch.setattr(candidata, "carregar_candidata", lambda c=CANDIDATA: (cfg, bruto))
    return cfg


def test_perfis_usar_e_voltar(tmp_path):
    estado = tmp_path / "estado.json"
    assert prealfa.perfil_atual(estado) == candidata.CONFIG_CANDIDATA
    # Argos ARG-09: a config OFICIAL (dados reais) nunca é perfil do lançador de laboratório
    assert prealfa.usar(OFICIAL, estado) != [] and not estado.exists()
    assert prealfa.usar(CANDIDATA, estado) == [] and not estado.exists()          # já é o atual: nada muda
    estado.write_text('{"atual": "config/athena.toml", "anterior": "config/athena_candidata.toml"}', encoding="utf-8")
    assert prealfa.perfil_atual(estado) == candidata.CONFIG_CANDIDATA            # atual inválido: cai no padrão
    assert prealfa.voltar(estado) == ("config/athena_candidata.toml", [])
    assert prealfa.ler_estado(estado)["atual"] == "config/athena_candidata.toml"


def test_perfil_fora_de_config_ou_quebrado_e_recusado(tmp_path):
    fora = tmp_path / "x.toml"
    fora.write_text("[modelo\n", encoding="utf-8")
    assert prealfa.usar(fora, tmp_path / "e.json") == ["o perfil tem que ser um arquivo .toml existente dentro de config/"]
    assert not (tmp_path / "e.json").exists()


def test_estado_estragado_volta_ao_padrao_e_voltar_sem_anterior_recusa(tmp_path):
    estado = tmp_path / "estado.json"
    estado.write_text("{isto não é json", encoding="utf-8")
    assert prealfa.perfil_atual(estado) == candidata.CONFIG_CANDIDATA
    assert prealfa.voltar(estado) == (None, ["não há perfil anterior registrado"])
    estado.write_text('{"atual": "../fora.toml"}', encoding="utf-8")
    assert prealfa.perfil_atual(estado) == candidata.CONFIG_CANDIDATA


def test_painel_mostra_modalidades_e_motivos_sem_iniciar(pasta_lab, tmp_path, capsys):
    assert prealfa.main([], http_get=pytest.fail, estado=tmp_path / "e.json") == 0
    out = capsys.readouterr().out
    assert "[  BLOQUEADA   ] voz — motor de voz não escolhido" in out
    assert "[  BLOQUEADA   ] escuta — motor de reconhecimento não escolhido" in out and "microfone real desligado" in out
    assert "[  DISPONÍVEL  ] terminal" in out and "Portão: ok" in out


def test_sem_ollama_nao_inicia_e_diz_o_que_fazer(pasta_lab, tmp_path, capsys, monkeypatch):
    from athena import nucleo
    monkeypatch.setattr(nucleo, "Athena", lambda *a: pytest.fail("abriu a Athena sem o Ollama"))
    assert prealfa.main(["--iniciar"], http_get=ollama_fora, estado=tmp_path / "e.json") == 4
    assert "Ollama indisponível no 127.0.0.1" in capsys.readouterr().out


def test_modelo_ausente_nao_inicia_e_nao_baixa(pasta_lab, tmp_path, capsys):
    sem = lambda u: {"version": "0.9"} if u.endswith("version") else {"models": []}   # noqa: E731
    assert prealfa.main(["--iniciar"], http_get=sem, estado=tmp_path / "e.json") == 4
    assert "nenhum download é feito" in capsys.readouterr().out


def test_inicia_no_terminal_com_instantaneo_e_encerra(pasta_lab, tmp_path, monkeypatch, capsys):
    from athena import terminal
    abertas = []
    monkeypatch.setattr(terminal, "rodar", lambda athena: abertas.append(athena.cfg.pasta_dados))
    assert prealfa.main(["--iniciar"], http_get=ollama_ok, estado=tmp_path / "e.json") == 0
    assert abertas == [pasta_lab.pasta_dados]
    assert (Path(pasta_lab.pasta_dados) / candidata.MARCA_SINTETICA).exists()


def test_erro_durante_a_execucao_diz_o_caminho_de_volta_sem_conteudo(pasta_lab, tmp_path, monkeypatch, capsys):
    from athena import terminal
    def quebra(athena):
        raise RuntimeError("conteúdo privado 123")
    monkeypatch.setattr(terminal, "rodar", quebra)
    assert prealfa.main(["--iniciar"], http_get=ollama_ok, estado=tmp_path / "e.json") == 5
    out = capsys.readouterr().out
    assert "RuntimeError" in out and "--voltar" in out and "conteúdo privado" not in out


def test_teclado_encerra_limpo(pasta_lab, tmp_path, monkeypatch):
    from athena import terminal
    def ctrl_c(athena):
        raise KeyboardInterrupt
    monkeypatch.setattr(terminal, "rodar", ctrl_c)
    assert prealfa.main(["--iniciar"], http_get=ollama_ok, estado=tmp_path / "e.json") == 0


def test_instantaneo_mantem_os_tres_ultimos(tmp_path):
    import sinteticos as s
    from athena.persistencia import Armazem
    cfg = dataclasses.replace(candidata.carregar_candidata(CANDIDATA)[0], pasta_dados=tmp_path / "lab")
    arm = Armazem(tmp_path / "lab" / "memoria", s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno="i1")
    arm.fechar()
    destino = tmp_path / "inst"
    for velho in ("armazem-20000101-000000", "armazem-20000102-000000", "armazem-20000103-000000"):
        (destino / velho).mkdir(parents=True)
    feito = prealfa.instantaneo(cfg, destino)
    restantes = sorted(p.name for p in destino.iterdir())
    assert len(restantes) == 3 and feito in restantes and "armazem-20000101-000000" not in restantes
    assert (destino / feito / "memoria.db").exists() and (destino / feito / "chave.hmac").exists()


def test_diagnostico_sanitizado_sem_rede(pasta_lab, tmp_path, capsys):
    assert prealfa.main(["--diagnostico"], http_get=ollama_ok, estado=tmp_path / "e.json") == 0
    out = capsys.readouterr().out
    assert '"situacao": "disponivel"' in out and str(Path.home()) not in out


def test_modo_hud_usa_o_servidor(pasta_lab, tmp_path, monkeypatch):
    from athena import servidor
    usados = []
    monkeypatch.setattr(servidor, "rodar_servidor", lambda athena: usados.append("hud"))
    assert prealfa.main(["--iniciar", "--modo", "hud"], http_get=ollama_ok, estado=tmp_path / "e.json") == 0
    assert usados == ["hud"]


def test_modelo_futuro_cotidiano_nao_liga_nada_pendente():
    """config/athena_cotidiana.modelo.toml: só o desenho do uso cotidiano; nada pendente de auditoria ligado."""
    from athena.config import carregar
    cfg = carregar(RAIZ / "config" / "athena_cotidiana.modelo.toml")
    assert not (cfg.memoria_captura or cfg.memoria_recuperacao or cfg.ariadne or cfg.rede_real or cfg.competencias)
    assert Path(cfg.arquivo_perfil).name == "perfil.exemplo.md"
    assert candidata._experimentais_ligadas(cfg) in ([], ["personalidade_lab"], ["autoconhecimento"],
                                                      ["autoconhecimento", "personalidade_lab"])
