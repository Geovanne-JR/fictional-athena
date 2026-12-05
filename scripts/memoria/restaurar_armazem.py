"""
Restauração verificável do armazém, com REAPLICAÇÃO de esquecimentos (F-ADR-013). Sem segundo banco canônico.

O problema: um backup feito ANTES de um "esquece que..." contém o valor esquecido; restaurá-lo o ressuscita.
O que este script faz (e só isto — sem prometer mais):
1. trava a INSTÂNCIA da Athena na pasta de dados (nenhum escritor durante a restauração);
2. confere o backup: hashes do manifesto, integridade, versão conhecida e que banco e chave são da MESMA geração
   (a impressão da chave copiada bate com a ancorada no banco);
3. coleta os TOMBSTONES (só digests HMAC) do banco ATUAL do destino (sempre, automaticamente) e de outras fontes mais
   novas — metadados e tombstones de cada fonte lidos no MESMO instantâneo; só usa fonte com a mesma impressão de chave
   (impressão ausente ou diferente = recusada, sem fingir);
4. monta numa pasta de PREPARO e só no fim troca: o atual (banco, chave, -wal, -shm, mesmo sem o banco) vai para o
   lado; a chave e o banco novos entram. Interrupção ANTES da troca = destino intocado. DURANTE a troca: banco e chave
   de gerações diferentes não abrem (o armazém recusa — falha fechada), o anterior está guardado ao lado e o preparo é
   mantido para refazer.
O que NÃO dá para garantir: sem nenhuma fonte mais nova legível, o que foi esquecido depois do backup VOLTA (o
relatório diz isso); cópias fora do controle da Athena não são alcançadas.

    python scripts\\memoria\\restaurar_armazem.py <backup> <pasta_do_armazem> [--fonte <banco_ou_backup_mais_novo> ...]
    python scripts\\memoria\\restaurar_armazem.py --auditar-backups <pasta_de_backups> --fonte <pasta_do_armazem>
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

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
from athena.instancia import TravaDeInstancia  # noqa: E402
from athena.persistencia import _impressao  # noqa: E402

VERSOES_CONHECIDAS = ("3", "4")
ARQUIVOS_DA_GERACAO = ("memoria.db", "memoria.db-wal", "memoria.db-shm", "chave.hmac")


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def _db(fonte: Path) -> Path:
    return fonte / "memoria.db" if fonte.is_dir() else fonte


def _instantaneo(db: Path) -> tuple[dict, set[bytes]]:
    """Metadados e tombstones lidos na MESMA transação de leitura (mesma geração)."""
    con = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, isolation_level=None)
    try:
        con.execute("BEGIN")
        meta = dict(con.execute("SELECT chave, valor FROM meta").fetchall())
        digests = {bytes(d) for (d,) in con.execute("SELECT digest FROM exclusoes")}
        con.execute("COMMIT")
        return meta, digests
    finally:
        con.close()


def conferir_backup(backup: Path) -> str:
    """Devolve a impressão da chave. Levanta (SystemExit) se o backup não é confiável."""
    manifesto = json.loads((backup / "MANIFESTO.json").read_text(encoding="utf-8"))
    for nome in ("memoria.db", "chave.hmac"):
        if _sha256(backup / nome) != manifesto["sha256"][nome]:
            raise SystemExit(f"backup adulterado ou incompleto: {nome} não bate com o manifesto")
    con = sqlite3.connect((backup / "memoria.db").resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise SystemExit("backup com integridade quebrada")
        meta = dict(con.execute("SELECT chave, valor FROM meta").fetchall())
    finally:
        con.close()
    if meta.get("esquema_versao") not in VERSOES_CONHECIDAS:
        raise SystemExit(f"versão de esquema desconhecida no backup ({meta.get('esquema_versao')}): não restauro")
    chave = (backup / "chave.hmac").read_bytes()
    if len(chave) != 32 or not meta.get("chave_impressao") or _impressao(chave) != meta["chave_impressao"]:
        raise SystemExit("banco e chave do backup são de gerações diferentes (impressão não bate): não restauro")
    return meta["chave_impressao"]


def _aplicar(con: sqlite3.Connection, digests: set[bytes]) -> tuple[int, int]:
    """Mesma semântica de `Armazem.esquecer` (por digest de valor): tombstone, fatos (apelidos em cascata), origens
    que ficaram órfãs (sem fato nem campo de tarefa), evento sem valor e obrigação de limpeza física."""
    antes = {bytes(d) for (d,) in con.execute("SELECT digest FROM exclusoes")}
    novos, agora = digests - antes, time.time()
    con.executemany("INSERT OR IGNORE INTO exclusoes(digest, normalizacao, criado) VALUES (?, 'n1', ?)",
                    [(d, agora) for d in novos])
    alvos = [(i, o) for d in digests for (i, o) in con.execute("SELECT id, origem_id FROM fatos WHERE digest=?", (d,))]
    con.executemany("DELETE FROM fatos WHERE id=?", [(i,) for i, _ in alvos])
    tem_tarefas = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='tarefa_campos'").fetchone())
    filtro = " AND NOT EXISTS (SELECT 1 FROM tarefa_campos WHERE origem_id=?)" if tem_tarefas else ""
    con.executemany(f"DELETE FROM origens WHERE id=? AND NOT EXISTS (SELECT 1 FROM fatos WHERE origem_id=?){filtro}",
                    [((o, o, o) if tem_tarefas else (o, o)) for o in {o for _, o in alvos}])
    if alvos:
        con.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES ('esquecido_na_restauracao', ?, ?)",
                    (len(alvos), agora))
        con.execute("INSERT INTO limpezas(criado) VALUES (?)", (agora,))
    return len(novos), len(alvos)


def restaurar(backup: Path, destino: Path, fontes: list[Path], *, _queda=lambda ponto: None) -> dict:
    backup, destino = Path(backup), Path(destino)
    impressao = conferir_backup(backup)
    destino.mkdir(parents=True, exist_ok=True)
    with TravaDeInstancia(destino.parent):                 # nenhuma Athena escrevendo durante a restauração
        return _restaurar_travado(backup, destino, fontes, impressao, _queda)


def _restaurar_travado(backup, destino, fontes, impressao, _queda) -> dict:
    relatorio = {"fontes_usadas": 0, "fontes_recusadas": [], "tombstones_reaplicados": 0, "fatos_removidos": 0}
    candidatas = ([destino] if (destino / "memoria.db").exists() else []) + [Path(f) for f in fontes]
    digests: set[bytes] = set()
    vistas = set()
    for f in candidatas:
        db = _db(f)
        if db.resolve() in vistas:
            continue
        vistas.add(db.resolve())
        nome = "banco_atual" if f == destino else f.name
        try:
            meta, d = _instantaneo(db)
        except sqlite3.Error:
            relatorio["fontes_recusadas"].append({"fonte": nome, "motivo": "ilegivel"})
            continue
        if not meta.get("chave_impressao") or meta.get("chave_impressao") != impressao:
            relatorio["fontes_recusadas"].append({"fonte": nome, "motivo": "chave_hmac_diferente"})
            continue
        digests |= d
        relatorio["fontes_usadas"] += 1
    preparo = destino.parent / f".restaurando-{destino.name}-{time.strftime('%Y%m%d%H%M%S')}"
    preparo.mkdir(parents=True)
    troca_iniciada = troca_concluida = False
    try:
        shutil.copy2(backup / "memoria.db", preparo / "memoria.db")
        shutil.copy2(backup / "chave.hmac", preparo / "chave.hmac")
        _queda("preparo:copiado")
        con = sqlite3.connect(preparo / "memoria.db", isolation_level=None)
        try:
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("BEGIN IMMEDIATE")
            novos, removidos = _aplicar(con, digests)
            _queda("preparo:antes_commit")
            con.execute("COMMIT")
            relatorio["tombstones_reaplicados"], relatorio["fatos_removidos"] = novos, removidos
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise SystemExit("integridade quebrada depois da reaplicação")
        finally:
            con.close()
        _queda("preparo:pronto")
        troca_iniciada = True
        presentes = [n for n in ARQUIVOS_DA_GERACAO if (destino / n).exists()]
        if presentes:                                       # a geração atual INTEIRA vai para o lado (até sem o .db)
            lado = destino.parent / f"{destino.name}.substituido-{time.strftime('%Y%m%d%H%M%S')}"
            lado.mkdir()
            for n in presentes:
                shutil.move(str(destino / n), str(lado / n))
            relatorio["anterior_guardado_em"] = lado.name
        _queda("troca:anterior_guardado")
        # BANCO primeiro, CHAVE depois: queda entre os dois deixa banco ancorado SEM chave → o armazém RECUSA abrir
        # (falha fechada). Na ordem inversa, uma pasta com chave e sem banco abriria um armazém VAZIO.
        shutil.move(str(preparo / "memoria.db"), str(destino / "memoria.db"))
        _queda("troca:banco_publicado")
        shutil.move(str(preparo / "chave.hmac"), str(destino / "chave.hmac"))
        troca_concluida = True
    finally:
        if not troca_iniciada or troca_concluida:
            shutil.rmtree(preparo, ignore_errors=True)
        else:
            relatorio["preparo_mantido"] = preparo.name      # troca interrompida: refazer a partir daqui
    relatorio["garantia"] = ("esquecimentos reaplicados a partir das fontes usadas" if relatorio["fontes_usadas"]
                             else "NENHUMA fonte mais nova usada: o que foi esquecido depois do backup VOLTOU; "
                                  "repita os esquecimentos manualmente")
    return relatorio


def auditar_backups(pasta: Path, fonte: Path) -> list[dict]:
    """Quais backups contêm valores JÁ esquecidos na fonte (só contagens): apagar ou restaurar só com reaplicação."""
    meta_fonte, digests = _instantaneo(_db(Path(fonte)))
    saida = []
    for b in sorted(p for p in Path(pasta).iterdir() if (p / "memoria.db").exists()):
        con = sqlite3.connect((b / "memoria.db").resolve().as_uri() + "?mode=ro", uri=True)
        try:
            imp = dict(con.execute("SELECT chave, valor FROM meta").fetchall()).get("chave_impressao")
            mesma = bool(imp) and imp == meta_fonte.get("chave_impressao")
            n = sum(1 for (d,) in con.execute("SELECT digest FROM fatos") if bytes(d) in digests) if mesma else None
        finally:
            con.close()
        saida.append({"backup": b.name, "mesma_chave": mesma, "contem_esquecidos": n})
    return saida


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("backup", type=Path, nargs="?")
    ap.add_argument("destino", type=Path, nargs="?")
    ap.add_argument("--fonte", type=Path, action="append", default=[])
    ap.add_argument("--auditar-backups", type=Path)
    a = ap.parse_args()
    if a.auditar_backups:
        print(json.dumps(auditar_backups(a.auditar_backups, a.fonte[0]), ensure_ascii=False, indent=1))
        return 0
    print(json.dumps(restaurar(a.backup, a.destino, a.fonte), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
