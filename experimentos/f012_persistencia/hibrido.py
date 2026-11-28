"""Opção B — SQLite (fatos, exclusões, pendências) + JSONL v2 (eventos de origem com o texto).
Duas mídias: a gravação atravessa 2 fronteiras (fsync do JSONL, COMMIT); o esquecimento, 3
(COMMIT com pendência, troca atômica do JSONL, COMMIT que quita a pendência) + recuperação."""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from pathlib import Path

from comum import PontosDeQueda, ValorEsquecido, carregar_chave, digest, fsync_dir

ESQUEMA = """
CREATE TABLE IF NOT EXISTS fatos(id INTEGER PRIMARY KEY, chave TEXT NOT NULL UNIQUE, valor TEXT NOT NULL,
    origem_ref TEXT NOT NULL, criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS exclusoes(digest BLOB PRIMARY KEY, criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS pendencias(id INTEGER PRIMARY KEY, origem_ref TEXT NOT NULL, digest BLOB NOT NULL, criado REAL NOT NULL);
"""


class ArmazemHibrido:
    nome = "B_sqlite_mais_jsonl_v2"

    def __init__(self, pasta: Path, queda: PontosDeQueda | None = None):
        self.pasta, self.queda = Path(pasta), queda or PontosDeQueda()
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.chave = carregar_chave(self.pasta)
        self.jsonl = self.pasta / "diario_v2.jsonl"
        self.jsonl.touch()
        self.db = sqlite3.connect(self.pasta / "fatos.db", isolation_level=None, timeout=5, check_same_thread=False)
        for p in ("journal_mode=WAL", "synchronous=FULL", "secure_delete=ON", "busy_timeout=5000"):
            self.db.execute(f"PRAGMA {p}")
        self.db.executescript(ESQUEMA)
        self.fronteiras = 0

    # ── JSONL ──
    def _linhas(self) -> list[dict]:
        saida = []
        for bruto in self.jsonl.read_text(encoding="utf-8").splitlines():
            try:
                saida.append(json.loads(bruto))
            except json.JSONDecodeError:
                saida.append({"id": None, "corrompida": True})  # linha parcial de uma queda no append
        return saida

    def _anexar(self, linha: dict) -> None:
        with open(self.jsonl, "a", encoding="utf-8") as f:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
            f.flush()
            os.fsync(f.fileno())
        self.fronteiras += 1

    def _reescrever_sem(self, refs: set[str], digests: set[bytes]) -> None:
        """Troca atômica: temp + fsync + rename + fsync do diretório. Redige as linhas das origens
        pendentes e também qualquer linha órfã cujo texto contenha valor com tombstone."""
        linhas = []
        for linha in self._linhas():
            if linha.get("corrompida"):
                continue  # resto de append interrompido: descartado na reescrita
            if linha.get("id") in refs or self._contem_esquecido(linha.get("texto", ""), digests):
                linha = {**linha, "texto": "[esquecido]"}
            linhas.append(linha)
        tmp = self.jsonl.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in linhas))
            f.flush()
            os.fsync(f.fileno())
        self.queda("esquecer:apos_tmp")
        os.replace(tmp, self.jsonl)
        fsync_dir(self.pasta)
        self.fronteiras += 1

    def _contem_esquecido(self, texto: str, digests: set[bytes]) -> bool:
        # Origem órfã (queda entre o append e o COMMIT) não tem fato que diga qual valor ela tem:
        # é preciso testar cada "pedaço" do texto contra os tombstones. Custo e incerteza da opção B.
        palavras = texto.split()
        return any(digest(self.chave, " ".join(palavras[i:j])) in digests
                   for i in range(len(palavras)) for j in range(i + 1, min(len(palavras), i + 6) + 1))

    # ── recuperação ──
    def recuperar(self) -> dict:
        pend = self.db.execute("SELECT id, origem_ref, digest FROM pendencias").fetchall()
        tmp = self.jsonl.with_suffix(".tmp")
        if tmp.exists():
            tmp.unlink()
        refs_fatos = {r for (r,) in self.db.execute("SELECT origem_ref FROM fatos")}
        orfas = [x for x in self._linhas() if x.get("id") and x["id"] not in refs_fatos and x.get("texto") != "[esquecido]"]
        ts = self.tombstones()
        precisa = bool(pend) or any(self._contem_esquecido(x.get("texto", ""), ts) for x in orfas) \
            or any(x.get("corrompida") for x in self._linhas())
        if precisa:
            self._reescrever_sem({r for _, r, _ in pend}, ts)
            self.db.execute("DELETE FROM pendencias")
            self.fronteiras += 1
        self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # mesmo problema do WAL que na opção A
        return {"pendencias": len(pend), "orfas": len(orfas)}

    # ── operações ──
    def gravar(self, chave: str, valor: str, turno: str, texto_origem: str) -> int:
        db = self.db
        db.execute("BEGIN IMMEDIATE")  # trava o banco durante o append para a checagem de tombstone valer
        try:
            if db.execute("SELECT 1 FROM exclusoes WHERE digest=?", (digest(self.chave, valor),)).fetchone():
                raise ValorEsquecido(chave)
            ref = uuid.uuid4().hex
            self._anexar({"id": ref, "turno": turno, "texto": texto_origem, "criado": time.time()})
            self.queda("gravar:apos_origem")
            fid = db.execute("INSERT INTO fatos(chave, valor, origem_ref, criado) VALUES (?,?,?,?)",
                             (chave, valor, ref, time.time())).lastrowid
            self.queda("gravar:antes_commit")
            db.execute("COMMIT")
            self.fronteiras += 1
        except BaseException:
            db.execute("ROLLBACK")  # o JSONL NÃO volta: a origem fica órfã (com o texto) até a recuperação
            raise
        self.queda("gravar:apos_commit")
        return fid

    def ler(self, chave: str) -> str | None:
        linha = self.db.execute("SELECT valor FROM fatos WHERE chave=?", (chave,)).fetchone()
        return linha[0] if linha else None

    def historico(self) -> list[str]:
        """Leitor esconde as origens com redação pendente (o arquivo ainda pode ter o texto)."""
        pend = {r for (r,) in self.db.execute("SELECT origem_ref FROM pendencias")}
        return [("[esquecido]" if x.get("id") in pend else x.get("texto", "")) for x in self._linhas() if not x.get("corrompida")]

    def esquecer(self, chave: str) -> bool:
        db = self.db
        db.execute("BEGIN IMMEDIATE")
        try:
            linha = db.execute("SELECT id, valor, origem_ref FROM fatos WHERE chave=?", (chave,)).fetchone()
            if not linha:
                db.execute("ROLLBACK")
                return False
            fid, valor, ref = linha
            d = digest(self.chave, valor)
            db.execute("INSERT OR IGNORE INTO exclusoes(digest, criado) VALUES (?,?)", (d, time.time()))
            db.execute("INSERT INTO pendencias(origem_ref, digest, criado) VALUES (?,?,?)", (ref, d, time.time()))
            self.queda("esquecer:apos_tombstone")
            db.execute("DELETE FROM fatos WHERE id=?", (fid,))
            self.queda("esquecer:antes_commit")
            db.execute("COMMIT")
            self.fronteiras += 1
        except BaseException:
            db.execute("ROLLBACK")
            raise
        self.queda("esquecer:apos_commit_sqlite")
        self._reescrever_sem({ref}, self.tombstones())
        self.queda("esquecer:apos_rename")
        db.execute("DELETE FROM pendencias WHERE origem_ref=?", (ref,))
        self.fronteiras += 1
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        return True

    def tombstones(self) -> set[bytes]:
        return {d for (d,) in self.db.execute("SELECT digest FROM exclusoes")}

    def verificar(self) -> list[str]:
        erros = []
        refs = {x.get("id") for x in self._linhas()}
        for (ref,) in self.db.execute("SELECT origem_ref FROM fatos"):
            if ref not in refs:
                erros.append("fato sem origem")
        ts = self.tombstones()
        for (valor,) in self.db.execute("SELECT valor FROM fatos"):
            if digest(self.chave, valor) in ts:
                erros.append("fato ativo com tombstone")
        if self.db.execute("SELECT COUNT(*) FROM pendencias").fetchone()[0]:
            erros.append("pendência de redação aberta")
        return erros

    def fechar(self) -> None:
        self.db.close()
