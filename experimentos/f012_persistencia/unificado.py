"""Opção A — SQLite unificado: origem, fato, evento, exclusão e redação na MESMA transação.
Uma fronteira de durabilidade por operação (o COMMIT)."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from comum import PontosDeQueda, ValorEsquecido, carregar_chave, digest

ESQUEMA = """
CREATE TABLE IF NOT EXISTS origens(id INTEGER PRIMARY KEY, turno TEXT NOT NULL, texto TEXT NOT NULL, criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS fatos(id INTEGER PRIMARY KEY, chave TEXT NOT NULL UNIQUE, valor TEXT NOT NULL,
    origem_id INTEGER NOT NULL REFERENCES origens(id), criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS exclusoes(digest BLOB PRIMARY KEY, criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS eventos(id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, fato_id INTEGER, criado REAL NOT NULL);
"""


class ArmazemUnificado:
    nome = "A_sqlite_unificado"

    def __init__(self, pasta: Path, queda: PontosDeQueda | None = None):
        self.pasta, self.queda = Path(pasta), queda or PontosDeQueda()
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.chave = carregar_chave(self.pasta)
        self.db = sqlite3.connect(self.pasta / "athena.db", isolation_level=None, timeout=5, check_same_thread=False)
        for p in ("journal_mode=WAL", "synchronous=FULL", "foreign_keys=ON", "secure_delete=ON", "busy_timeout=5000"):
            self.db.execute(f"PRAGMA {p}")
        self.db.executescript(ESQUEMA)
        self.fronteiras = 0  # pontos de durabilidade atravessados (COMMITs)

    def recuperar(self) -> dict:
        # Nada a retomar logicamente: ou a transação inteira valeu, ou nada valeu. Mas uma queda
        # entre o COMMIT e o checkpoint deixa páginas antigas (com o valor) no WAL: limpar ao abrir.
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return {"pendencias": 0}

    def gravar(self, chave: str, valor: str, turno: str, texto_origem: str) -> int:
        db = self.db
        db.execute("BEGIN IMMEDIATE")
        try:
            if db.execute("SELECT 1 FROM exclusoes WHERE digest=?", (digest(self.chave, valor),)).fetchone():
                raise ValorEsquecido(chave)
            oid = db.execute("INSERT INTO origens(turno, texto, criado) VALUES (?,?,?)",
                             (turno, texto_origem, time.time())).lastrowid
            self.queda("gravar:apos_origem")
            fid = db.execute("INSERT INTO fatos(chave, valor, origem_id, criado) VALUES (?,?,?,?)",
                             (chave, valor, oid, time.time())).lastrowid
            db.execute("INSERT INTO eventos(tipo, fato_id, criado) VALUES ('gravado', ?, ?)", (fid, time.time()))
            self.queda("gravar:antes_commit")
            db.execute("COMMIT")
            self.fronteiras += 1
        except BaseException:
            db.execute("ROLLBACK")
            raise
        self.queda("gravar:apos_commit")
        return fid

    def ler(self, chave: str) -> str | None:
        linha = self.db.execute("SELECT valor FROM fatos WHERE chave=?", (chave,)).fetchone()
        return linha[0] if linha else None

    def historico(self) -> list[str]:
        return [t for (t,) in self.db.execute("SELECT texto FROM origens ORDER BY id")]

    def esquecer(self, chave: str) -> bool:
        db = self.db
        db.execute("BEGIN IMMEDIATE")
        try:
            linha = db.execute("SELECT id, valor, origem_id FROM fatos WHERE chave=?", (chave,)).fetchone()
            if not linha:
                db.execute("ROLLBACK")
                return False
            fid, valor, oid = linha
            # Tombstone criado (ou preservado, se já existia) e nunca apagado junto com o fato.
            db.execute("INSERT OR IGNORE INTO exclusoes(digest, criado) VALUES (?,?)", (digest(self.chave, valor), time.time()))
            self.queda("esquecer:apos_tombstone")
            db.execute("DELETE FROM fatos WHERE id=?", (fid,))
            db.execute("UPDATE origens SET texto='[esquecido]' WHERE id=?", (oid,))  # redação da origem, mesma transação
            db.execute("INSERT INTO eventos(tipo, fato_id, criado) VALUES ('esquecido', ?, ?)", (fid, time.time()))
            self.queda("esquecer:antes_commit")
            db.execute("COMMIT")
            self.fronteiras += 1
        except BaseException:
            db.execute("ROLLBACK")
            raise
        self.queda("esquecer:apos_commit")
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # tira as páginas antigas do WAL (melhor esforço)
        return True

    def tombstones(self) -> set[bytes]:
        return {d for (d,) in self.db.execute("SELECT digest FROM exclusoes")}

    def verificar(self) -> list[str]:
        erros = []
        if self.db.execute("SELECT COUNT(*) FROM fatos f LEFT JOIN origens o ON o.id=f.origem_id WHERE o.id IS NULL").fetchone()[0]:
            erros.append("fato sem origem")
        ts = self.tombstones()
        for (valor,) in self.db.execute("SELECT valor FROM fatos"):
            if digest(self.chave, valor) in ts:
                erros.append("fato ativo com tombstone")
        return erros

    def fechar(self) -> None:
        self.db.close()
