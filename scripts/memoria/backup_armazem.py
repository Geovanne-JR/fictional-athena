"""
Backup e conferência do armazém canônico (`memoria.db` + `chave.hmac`), SEM dado nenhum no repositório.

Por que os DOIS arquivos: os tombstones (o que foi esquecido) são HMAC com a chave; sem ela o armazém RECUSA abrir
(nunca regenera — regenerar desfaria os esquecimentos). Por que a API de backup do SQLite: o banco usa WAL; copiar
só o `.db` pode perder transações que ainda estão no `-wal`. A cópia é um instantâneo CONSISTENTE.

    python scripts\\memoria\\backup_armazem.py <pasta_do_armazem> <pasta_destino_fora_do_repo>
    python scripts\\memoria\\backup_armazem.py --conferir <pasta_do_backup>

ATENÇÃO (privacidade): restaurar um backup ANTERIOR a um "esquece que..." ressuscita o que foi esquecido. Por isso
o manifesto registra a contagem de tombstones e a data; ver docs/fenix/CONSOLIDACAO_HOMOLOGACAO.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import sys
import time
from pathlib import Path


def _sha256(caminho: Path) -> str:
    h = hashlib.sha256()
    with open(caminho, "rb") as f:
        while bloco := f.read(1 << 20):
            h.update(bloco)
    return h.hexdigest()


def fazer_backup(origem: Path, destino: Path) -> dict:
    origem, destino = Path(origem), Path(destino)
    if not (origem / "memoria.db").is_file() or not (origem / "chave.hmac").is_file():
        raise SystemExit("origem sem memoria.db e chave.hmac")
    pasta = destino / time.strftime("armazem-%Y%m%d-%H%M%S")
    pasta.mkdir(parents=True, exist_ok=False)
    fonte = sqlite3.connect((origem / "memoria.db").resolve().as_uri() + "?mode=ro", uri=True)
    alvo = sqlite3.connect(pasta / "memoria.db")
    try:
        fonte.backup(alvo)                      # instantâneo consistente (inclui o que está no WAL)
    finally:
        alvo.close()
        fonte.close()
    shutil.copy2(origem / "chave.hmac", pasta / "chave.hmac")
    manifesto = {"criado": time.strftime("%Y-%m-%d %H:%M:%S"), **conferir(pasta, gravar=False)}
    (pasta / "MANIFESTO.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"pasta": str(pasta), **manifesto}


def conferir(pasta: Path, gravar: bool = False) -> dict:
    """Só leitura: integridade, versão do esquema, contagens (sem valores) e hashes dos dois arquivos."""
    pasta = Path(pasta)
    con = sqlite3.connect((pasta / "memoria.db").resolve().as_uri() + "?mode=ro", uri=True)
    try:
        meta = dict(con.execute("SELECT chave, valor FROM meta").fetchall())
        tabelas = {t for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        def n(t):
            return con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] if t in tabelas else None
        info = {"integridade": con.execute("PRAGMA quick_check").fetchone()[0],
                "esquema_versao": meta.get("esquema_versao"), "fatos": n("fatos"), "tombstones": n("exclusoes"),
                "tarefas": n("tarefas"), "limpezas_pendentes": n("limpezas"),
                "chave_bytes": (pasta / "chave.hmac").stat().st_size,
                "sha256": {"memoria.db": _sha256(pasta / "memoria.db"), "chave.hmac": _sha256(pasta / "chave.hmac")}}
    finally:
        con.close()
    return info


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("origem", type=Path)
    ap.add_argument("destino", type=Path, nargs="?")
    ap.add_argument("--conferir", action="store_true")
    a = ap.parse_args()
    if a.conferir:
        print(json.dumps(conferir(a.origem), ensure_ascii=False, indent=1))
        return 0
    if a.destino is None:
        raise SystemExit("informe a pasta de destino (fora do repositório)")
    print(json.dumps(fazer_backup(a.origem, a.destino), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
