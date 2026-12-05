"""Administração — diagnóstico sanitizado, só leitura, sem contatar nada fora do loopback."""
import dataclasses
import json
import sqlite3
from pathlib import Path

import pytest

import sinteticos as s
from athena import admin
from athena.config import carregar
from athena.persistencia import Armazem


def test_ollama_so_em_loopback_e_sem_evidencia_e_indisponivel():
    cfg = carregar()
    chamados = []

    def ok(url):
        chamados.append(url)
        return {"version": "0.x"} if url.endswith("version") else {"models": [{"name": cfg.modelo}]}
    assert admin.ollama(cfg, ok) == {"situacao": "disponivel", "versao": "0.x", "modelo": cfg.modelo,
                                     "modelo_instalado": True}

    def fora(url):
        raise ConnectionError("recusado")
    assert admin.ollama(cfg, fora)["situacao"] == "indisponivel"
    remoto = dataclasses.replace(cfg, host="http://192.168.0.10:11434")
    assert admin.ollama(remoto, lambda u: pytest.fail("contatou host remoto"))["situacao"] == "nao_verificado"


def test_memoria_so_conta_nao_mostra_valores_e_nao_migra(tmp_path):
    arm = Armazem(tmp_path / "memoria", s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno="ab1")
    arm.db.execute("UPDATE meta SET valor='3' WHERE chave='esquema_versao'")
    arm.fechar()
    r = admin.memoria(dataclasses.replace(carregar(), pasta_dados=tmp_path))
    assert r["fatos"] == 1 and r["esquema_versao"] == "3" and "xadrez" not in json.dumps(r)
    con = sqlite3.connect(tmp_path / "memoria" / "memoria.db")
    try:
        assert con.execute("SELECT valor FROM meta WHERE chave='esquema_versao'").fetchone()[0] == "3"   # não migrou
    finally:
        con.close()


def test_perfis_marca_homologada_candidata_e_invalida(tmp_path):
    raiz = Path(admin.RAIZ) / "config"
    for nome in ("athena.toml", "athena_candidata.toml"):
        (tmp_path / nome).write_text((raiz / nome).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "quebrada.toml").write_text("[modelo\nnome = ", encoding="utf-8")
    r = {p["arquivo"]: p for p in admin.perfis(tmp_path)}
    assert r["athena.toml"]["homologada"] and r["athena.toml"]["portao"] in ("ok", "nao_se_aplica (só personalidade de laboratório)")
    assert r["athena_candidata.toml"]["laboratorio"] and r["athena_candidata.toml"]["portao"] == "ok"
    assert r["quebrada.toml"] == {"arquivo": "quebrada.toml", "homologada": False, "valida": False,
                                  "motivo": "TOMLDecodeError"}


def test_config_invalida_nao_inicia_nem_mostra_traceback(tmp_path, capsys):
    ruim = tmp_path / "ruim.toml"
    ruim.write_text("isto não é toml [", encoding="utf-8")
    assert admin.main(["--config", str(ruim)]) == 3
    assert "configuração inválida" in capsys.readouterr().out


def test_saida_sanitizada_sem_pasta_do_usuario():
    assert str(Path.home()) not in admin._sanitizar(f"{Path.home()}\\x\\memoria.db")


def test_backup_recusa_com_a_athena_rodando_e_segura_a_trava(tmp_path, monkeypatch, capsys):
    from athena.instancia import TravaDeInstancia
    monkeypatch.setattr(admin, "_config", lambda c: dataclasses.replace(carregar(), pasta_dados=tmp_path))
    with TravaDeInstancia(tmp_path):                                  # uma Athena "rodando"
        assert admin.main(["backup", "--destino", str(tmp_path.parent / "bk_fora")]) == 2
    assert "feche a Athena" in capsys.readouterr().out


def test_backup_dentro_do_repositorio_e_recusado(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(admin, "_config", lambda c: dataclasses.replace(carregar(), pasta_dados=tmp_path))
    assert admin.main(["backup", "--destino", str(admin.RAIZ / "backup_aqui")]) == 2
    assert "FORA do repositório" in capsys.readouterr().out


def test_ollama_usa_ip_literal_e_ignora_proxy(monkeypatch):
    cfg = dataclasses.replace(carregar(), host="http://localhost:11434")
    urls = []
    admin.ollama(cfg, lambda u: (urls.append(u), {"version": "0.1", "models": []})[1])
    assert all(u.startswith("http://127.0.0.1:11434/") for u in urls)
    assert admin.ollama(dataclasses.replace(cfg, host="https://localhost:11434"),
                        lambda u: pytest.fail("contatou"))["situacao"] == "nao_verificado"


@pytest.mark.parametrize("nome", ["a#b", "x&mode=rwc", "e%23f", "com espaço"])   # "?" é proibido no Windows
def test_armazem_com_caractere_especial_no_caminho_fica_no_lugar_certo(tmp_path, nome):
    """Bug ANTERIOR encontrado na F11: a URI sem escape mandava o banco para outro lugar com '#' ou '%xx'."""
    pasta = tmp_path / nome / "memoria"
    arm = Armazem(pasta, s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno="ab1")
    assert arm.verificar()["problemas"] == []
    arm.fechar()
    assert (pasta / "memoria.db").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == [nome]          # nada criado fora do lugar


def test_memoria_com_cerquilha_no_caminho_continua_somente_leitura(tmp_path):
    pasta = tmp_path / "a#b"
    arm = Armazem(pasta / "memoria", s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno="ab1")
    arm.fechar()
    r = admin.memoria(dataclasses.replace(carregar(), pasta_dados=pasta))
    assert r["situacao"] == "ok" and r["fatos"] == 1 and r["esquema_versao"] == "4"
    assert admin.memoria(dataclasses.replace(carregar(), pasta_dados=tmp_path / "nada")) == {"situacao": "sem_armazem"}


def test_voz_e_visual_reporta_sem_inventar_motor():
    r = admin.voz_e_visual()
    assert "nenhum configurado" in r["voz"]["motor"] and r["voz"]["ligada_ao_servico"] is False
    assert r["manifesto_visual"]["diagnosticos"] == []
