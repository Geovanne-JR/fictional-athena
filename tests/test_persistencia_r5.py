"""F01.2 r5 — corrida na troca para WAL na primeira inicialização (falha intermitente de
test_primeira_inicializacao_concorrente_tem_uma_chave_so). Causa comprovada: `PRAGMA journal_mode=WAL`
devolve "database is locked" NA HORA quando processos disputam a escalada de trava (o SQLite não
chama o busy handler nesse caso, para evitar deadlock). Valores sintéticos; sem rede."""
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from athena import persistencia as pe

import sinteticos as s

CENARIO = Path(__file__).with_name("cenario_persistencia.py")


class _ConexaoComBusy:
    """Conexão real, mas as primeiras `n` trocas para WAL falham como o SQLite falha na disputa."""

    def __init__(self, real, n, erro="database is locked", codigo=sqlite3.SQLITE_BUSY):
        self._real, self._n, self._erro, self._codigo, self.tentativas_wal = real, n, erro, codigo, 0
        self.fechada = False

    def execute(self, sql, *a):
        if sql.strip().upper() == "PRAGMA JOURNAL_MODE=WAL":
            self.tentativas_wal += 1
            if self._n > 0:
                self._n -= 1
                exc = sqlite3.OperationalError(self._erro)
                exc.sqlite_errorcode = self._codigo   # como o sqlite3 do Python 3.12 preenche
                raise exc
        return self._real.execute(sql, *a)

    def close(self):
        self.fechada = True
        self._real.close()

    def __getattr__(self, nome):
        return getattr(self._real, nome)


@pytest.fixture
def conexoes(monkeypatch):
    criadas, original = [], sqlite3.connect

    def conectar(n=0, erro="database is locked", codigo=sqlite3.SQLITE_BUSY):
        def fabrica(*a, **k):
            c = _ConexaoComBusy(original(*a, **k), n, erro, codigo)
            criadas.append(c)
            return c
        monkeypatch.setattr(pe.sqlite3, "connect", fabrica)
        return criadas
    return conectar


def test_busy_imediato_na_troca_para_wal_e_repetido_e_abre(tmp_path, conexoes):
    criadas = conexoes(n=3)
    a = pe.Armazem(tmp_path, s.registro())
    assert criadas[0].tentativas_wal == 4                       # 3 BUSY + a que deu certo
    assert a.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert a.db.execute("PRAGMA busy_timeout").fetchone()[0] == pe.ESPERA_TRAVA_MS  # restaurado
    assert a.gravar("jogo", "xadrez sintetico", origem="anota que meu jogo é xadrez sintetico", turno="a1").confirmado
    a.fechar()


def test_banco_ja_em_wal_nao_disputa_a_troca(tmp_path, conexoes):
    pe.Armazem(tmp_path, s.registro()).fechar()
    criadas = conexoes(n=99)                                     # qualquer troca falharia
    a = pe.Armazem(tmp_path, s.registro())
    assert criadas[0].tentativas_wal == 0
    a.fechar()


@pytest.mark.parametrize("erro, codigo", [("disk I/O error", sqlite3.SQLITE_IOERR),
                                          ("database table is locked", sqlite3.SQLITE_LOCKED),   # LOCKED ≠ BUSY
                                          ("database is locked", None)])                         # sem código: não repete
def test_outro_erro_na_troca_sobe_na_hora_e_fecha_a_conexao(tmp_path, conexoes, erro, codigo):
    criadas = conexoes(n=1, erro=erro, codigo=codigo or 0)
    with pytest.raises(sqlite3.OperationalError):
        pe.Armazem(tmp_path, s.registro())
    assert criadas[0].tentativas_wal == 1 and criadas[0].fechada


def test_busy_alem_do_orcamento_falha_sem_abrir(tmp_path, conexoes, monkeypatch):
    import time
    monkeypatch.setattr(pe, "ESPERA_TRAVA_MS", 100)
    criadas = conexoes(n=10_000)
    t0 = time.monotonic()
    with pytest.raises(sqlite3.OperationalError, match="locked"):
        pe.Armazem(tmp_path, s.registro())
    assert time.monotonic() - t0 < 1.0                           # não espera além do orçamento
    assert not (tmp_path / "chave.hmac").exists() and criadas[0].fechada


def test_modo_que_nao_vira_wal_fecha(tmp_path, monkeypatch):
    real = sqlite3.connect

    class SemWal(_ConexaoComBusy):
        def execute(self, sql, *a):
            if sql.strip().upper().startswith("PRAGMA JOURNAL_MODE"):
                return real(":memory:").execute("SELECT 'delete'")
            return self._real.execute(sql, *a)

    monkeypatch.setattr(pe.sqlite3, "connect", lambda *a, **k: SemWal(real(*a, **k), 0))
    with pytest.raises(pe.ErroArmazem, match="WAL"):
        pe.Armazem(tmp_path, s.registro())


def test_verificar_somente_leitura_nao_troca_modo_nem_escreve(tmp_path, conexoes):
    pe.Armazem(tmp_path, s.registro()).fechar()
    a = pe.Armazem(tmp_path, s.registro())
    criadas = conexoes(n=99)
    assert a.verificar()["problemas"] == [] and criadas[0].tentativas_wal == 0
    ro = a._conectar(somente_leitura=True)
    with pytest.raises(sqlite3.OperationalError):
        ro.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES ('x', 1, 0)")
    ro.close()
    a.fechar()


def test_primeira_inicializacao_entre_threads_tem_uma_chave_so(tmp_path):
    n = 8
    barreira, chaves, erros, pragmas = threading.Barrier(n), [], [], []

    def abrir():
        barreira.wait()
        try:
            a = pe.Armazem(tmp_path, s.registro())
            chaves.append(a._chave)
            pragmas.append(tuple(a.db.execute(f"PRAGMA {p}").fetchone()[0]
                                 for p in ("journal_mode", "synchronous", "secure_delete", "busy_timeout")))
            a.fechar()
        except Exception as exc:  # noqa: BLE001
            erros.append(repr(exc))
    threads = [threading.Thread(target=abrir) for _ in range(n)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert erros == [] and len(chaves) == n and len(set(chaves)) == 1
    assert set(pragmas) == {("wal", 2, 1, pe.ESPERA_TRAVA_MS)}    # FULL, secure_delete, timeout restaurado


@pytest.mark.parametrize("rodada", range(5))
def test_primeira_inicializacao_entre_processos_repetida(tmp_path, rodada):
    pasta = tmp_path / f"r{rodada}"
    procs = [subprocess.Popen([sys.executable, "-I", str(CENARIO), str(pasta), "init", "-"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(6)]
    saidas = [p.communicate(timeout=60) for p in procs]
    assert all(p.returncode == 0 for p in procs), [e[-300:] for _, e in saidas]
    assert len({o.strip() for o, _ in saidas}) == 1
