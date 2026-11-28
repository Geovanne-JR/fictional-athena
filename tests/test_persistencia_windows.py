"""F01.2 — portabilidade Windows da criação da chave HMAC (I4). Pastas temporárias, sem rede.
Regressões: (1) `os.open` sem O_BINARY traduzia \\n em \\r\\n no Windows e corrompia ~11,8% das
chaves; (2) fsync de diretório não existe no Windows; a troca usa MoveFileExW com write-through."""
import os
import sqlite3

import pytest

from athena import persistencia as pe

import sinteticos as s

REG = s.registro()
CHAVE_COM_QUEBRAS = b"\n\r\n\x00" + bytes(range(28))   # 32 bytes, com 0x0A e 0x0D


def test_chave_com_quebras_de_linha_fica_identica_no_disco(tmp_path, monkeypatch):
    monkeypatch.setattr(pe.os, "urandom", lambda n: CHAVE_COM_QUEBRAS[:n])
    a = pe.Armazem(tmp_path, REG)
    a.fechar()
    assert (tmp_path / "chave.hmac").read_bytes() == CHAVE_COM_QUEBRAS
    assert not (tmp_path / "chave.hmac.tmp").exists()
    b = pe.Armazem(tmp_path, REG)                      # reabre: a impressão ancorada confere
    assert b.verificar()["problemas"] == []
    b.fechar()


def _sem_ancora(pasta) -> bool:
    db = sqlite3.connect(pasta / "memoria.db")
    try:
        tem_meta = db.execute("SELECT name FROM sqlite_master WHERE name='meta'").fetchall()
        return not tem_meta or db.execute("SELECT COUNT(*) FROM meta").fetchall()[0][0] == 0
    finally:
        db.close()


def test_escrita_parcial_da_chave_levanta_e_nao_publica_nem_ancora(tmp_path, monkeypatch):
    escrever = pe.os.write
    monkeypatch.setattr(pe.os, "write", lambda fd, dados: escrever(fd, dados[:7]))
    with pytest.raises(OSError, match="escrita parcial"):
        pe.Armazem(tmp_path, REG)
    assert not (tmp_path / "chave.hmac").exists() and _sem_ancora(tmp_path)
    monkeypatch.undo()
    pe.Armazem(tmp_path, REG).fechar()                 # a próxima abertura cria a chave normalmente
    assert len((tmp_path / "chave.hmac").read_bytes()) == 32


@pytest.mark.skipif(os.name != "nt", reason="compartilhamento de handles é semântica do Windows")
def test_windows_troca_bloqueada_por_handle_aberto_levanta_e_recupera(tmp_path):
    (tmp_path / "chave.hmac").write_bytes(b"truncada")  # banco vazio + chave truncada => recriar
    with open(tmp_path / "chave.hmac", "rb"):          # handle sem FILE_SHARE_DELETE impede a troca
        with pytest.raises(OSError) as erro:
            pe.Armazem(tmp_path, REG)
    assert erro.value.winerror in (5, 32)               # acesso negado / violação de compartilhamento
    assert _sem_ancora(tmp_path) and (tmp_path / "chave.hmac").read_bytes() == b"truncada"
    pe.Armazem(tmp_path, REG).fechar()                 # handle fechado: a abertura refaz e ancora
    b = pe.Armazem(tmp_path, REG)
    assert len((tmp_path / "chave.hmac").read_bytes()) == 32 and b.verificar()["problemas"] == []
    b.fechar()


def test_troca_duravel_substitui_destino_existente(tmp_path):
    destino, tmp = tmp_path / "alvo", tmp_path / "alvo.tmp"
    destino.write_bytes(b"velho")
    tmp.write_bytes(b"novo")
    pe._substituir_duravel(tmp, destino)
    assert destino.read_bytes() == b"novo" and not tmp.exists()


@pytest.mark.skipif(os.name != "nt", reason="caminho específico do Windows")
def test_windows_nao_usa_fsync_de_diretorio(tmp_path, monkeypatch):
    def proibido(_pasta):
        raise AssertionError("fsync de diretório não existe no Windows")
    monkeypatch.setattr(pe, "_fsync_dir", proibido)
    pe.Armazem(tmp_path, REG).fechar()
    assert len((tmp_path / "chave.hmac").read_bytes()) == 32
