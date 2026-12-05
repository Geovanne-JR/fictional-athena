"""Consolidação — migração v3→v4 do armazém (atômica, reversível por backup) e backup/conferência. Sintético."""
import importlib.util
import sqlite3
from pathlib import Path

import pytest

import sinteticos as s
from athena.persistencia import Armazem, ErroArmazem

RAIZ = Path(__file__).resolve().parent.parent
TURNO = "ab12"


def _modulo_backup():
    spec = importlib.util.spec_from_file_location("backup_armazem", RAIZ / "scripts" / "memoria" / "backup_armazem.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _rebaixar_para_v3(pasta):
    arm = Armazem(pasta, s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno=TURNO)
    arm.gravar_fato("estou lendo Duna", origem="anota que estou lendo Duna", turno=TURNO)
    arm.esquecer(arm.chave_do_fato("estou lendo Duna"))
    for t in ("recibos", "tarefa_campos", "tarefas"):
        arm.db.execute(f"DROP TABLE {t}")
    arm.db.execute("UPDATE meta SET valor='3' WHERE chave='esquema_versao'")
    arm.fechar()


def _versao(pasta):
    con = sqlite3.connect(pasta / "memoria.db")
    try:
        return con.execute("SELECT valor FROM meta WHERE chave='esquema_versao'").fetchone()[0]
    finally:
        con.close()


def test_queda_no_meio_da_migracao_deixa_o_banco_em_v3_intacto(tmp_path):
    pasta = tmp_path / "m"
    _rebaixar_para_v3(pasta)

    def queda(ponto):
        if ponto == "init:migracao":
            raise RuntimeError("queda simulada")
    with pytest.raises(RuntimeError):
        Armazem(pasta, s.registro(), queda=queda)
    assert _versao(pasta) == "3"                      # ROLLBACK: nada da migração ficou
    arm = Armazem(pasta, s.registro())                # reabre e migra de verdade
    assert _versao(pasta) == "4" and arm.db.execute("SELECT COUNT(*) FROM fatos").fetchone()[0] == 1
    assert arm.gravar_fato("estou lendo Duna", origem="anota", turno=TURNO).motivo == "valor_esquecido"  # tombstone vale
    assert arm.verificar()["problemas"] == []


def test_backup_antes_da_migracao_permite_voltar_ao_codigo_antigo(tmp_path):
    mod = _modulo_backup()
    pasta = tmp_path / "m"
    _rebaixar_para_v3(pasta)
    copia = mod.fazer_backup(pasta, tmp_path / "bk")
    assert copia["esquema_versao"] == "3" and copia["fatos"] == 1 and copia["tombstones"] == 1
    Armazem(pasta, s.registro()).fechar()             # migra o original para v4
    assert _versao(pasta) == "4" and _versao(Path(copia["pasta"])) == "3"


def test_backup_inclui_o_wal_e_a_chave(tmp_path):
    mod = _modulo_backup()
    arm = Armazem(tmp_path / "m", s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno=TURNO)   # ainda no WAL
    copia = mod.fazer_backup(tmp_path / "m", tmp_path / "bk")
    arm.fechar()
    assert copia["fatos"] == 1 and copia["integridade"] == "ok" and copia["chave_bytes"] == 32
    restaurado = Armazem(Path(copia["pasta"]), s.registro())
    assert restaurado.verificar()["problemas"] == []


def test_backup_sem_a_chave_nao_abre(tmp_path):
    mod = _modulo_backup()
    arm = Armazem(tmp_path / "m", s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno=TURNO)
    arm.fechar()
    copia = Path(mod.fazer_backup(tmp_path / "m", tmp_path / "bk")["pasta"])
    (copia / "chave.hmac").unlink()
    with pytest.raises(ErroArmazem):
        Armazem(copia, s.registro())


def test_manifesto_nao_carrega_valores(tmp_path):
    mod = _modulo_backup()
    arm = Armazem(tmp_path / "m", s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno=TURNO)
    arm.fechar()
    copia = Path(mod.fazer_backup(tmp_path / "m", tmp_path / "bk")["pasta"])
    assert "xadrez" not in (copia / "MANIFESTO.json").read_text(encoding="utf-8")
