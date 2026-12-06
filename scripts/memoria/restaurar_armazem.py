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
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))
from athena.instancia import TravaDeInstancia  # noqa: E402
from athena.persistencia import (_fsync_dir, _impressao, _substituir_duravel,  # noqa: E402
                                 identidade_de_tarefa, marcador_de_troca)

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


def _instantaneo(db: Path) -> tuple[dict, dict[bytes, str]]:
    """Metadados e tombstones (digest → domínio) lidos na MESMA transação de leitura (mesma geração)."""
    con = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, isolation_level=None)
    try:
        con.execute("BEGIN")
        meta = dict(con.execute("SELECT chave, valor FROM meta").fetchall())
        exclusoes = {bytes(d): n for (d, n) in con.execute("SELECT digest, normalizacao FROM exclusoes")}
        con.execute("COMMIT")
        return meta, exclusoes
    finally:
        con.close()


def _conferir_geracao(pasta: Path, manifesto: dict | None = None) -> str:
    """Hashes (se houver manifesto), integridade, versão e impressão da chave DESTA pasta. Devolve a impressão."""
    for nome in ("memoria.db", "chave.hmac"):
        if manifesto is not None and _sha256(pasta / nome) != manifesto["sha256"][nome]:
            raise SystemExit(f"backup adulterado ou incompleto: {nome} não bate com o manifesto")
    con = sqlite3.connect((pasta / "memoria.db").resolve().as_uri() + "?mode=ro", uri=True)
    try:
        if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise SystemExit("integridade quebrada")
        meta = dict(con.execute("SELECT chave, valor FROM meta").fetchall())
    finally:
        con.close()
    if meta.get("esquema_versao") not in VERSOES_CONHECIDAS:
        raise SystemExit(f"versão de esquema desconhecida ({meta.get('esquema_versao')}): não restauro")
    chave = (pasta / "chave.hmac").read_bytes()
    if len(chave) != 32 or not meta.get("chave_impressao") or _impressao(chave) != meta["chave_impressao"]:
        raise SystemExit("banco e chave são de gerações diferentes (impressão não bate): não restauro")
    return meta["chave_impressao"]


def conferir_backup(backup: Path) -> str:
    """Devolve a impressão da chave. Levanta (SystemExit) se o backup não é confiável."""
    manifesto = json.loads((backup / "MANIFESTO.json").read_text(encoding="utf-8"))
    return _conferir_geracao(backup, manifesto)


def _aplicar(con: sqlite3.Connection, exclusoes: dict[bytes, str], chave: bytes) -> tuple[int, int, int]:
    """Mesma semântica de `Armazem.esquecer` (fatos, por digest de valor) e de `Tarefas.apagar` (Argos II: tarefas,
    pela identidade HMAC(número, criação) com a chave da geração restaurada): tombstone com o DOMÍNIO original,
    remoção, origens órfãs, evento sem valor e obrigação de limpeza física. (novos, fatos, tarefas)."""
    antes = {bytes(d) for (d,) in con.execute("SELECT digest FROM exclusoes")}
    novos, agora = set(exclusoes) - antes, time.time()
    con.executemany("INSERT OR IGNORE INTO exclusoes(digest, normalizacao, criado) VALUES (?, ?, ?)",
                    [(d, exclusoes[d] or "n1", agora) for d in novos])
    alvos = [(i, o) for d in exclusoes for (i, o) in con.execute("SELECT id, origem_id FROM fatos WHERE digest=?", (d,))]
    con.executemany("DELETE FROM fatos WHERE id=?", [(i,) for i, _ in alvos])
    tem_tarefas = bool(con.execute("SELECT 1 FROM sqlite_master WHERE name='tarefa_campos'").fetchone())
    origens = {o for _, o in alvos}
    tarefas = []
    if tem_tarefas:
        tarefas = [tid for (tid, criado) in con.execute("SELECT id, criado FROM tarefas")
                   if identidade_de_tarefa(chave, tid, criado) in exclusoes]
        for tid in tarefas:
            origens |= {o for (o,) in con.execute("SELECT origem_id FROM tarefa_campos WHERE tarefa_id=?", (tid,))}
            con.execute("DELETE FROM tarefas WHERE id=?", (tid,))             # tarefa_campos em cascata
    filtro = " AND NOT EXISTS (SELECT 1 FROM tarefa_campos WHERE origem_id=?)" if tem_tarefas else ""
    con.executemany(f"DELETE FROM origens WHERE id=? AND NOT EXISTS (SELECT 1 FROM fatos WHERE origem_id=?){filtro}",
                    [((o, o, o) if tem_tarefas else (o, o)) for o in origens])
    if alvos or tarefas:
        con.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES ('esquecido_na_restauracao', ?, ?)",
                    (len(alvos) + len(tarefas), agora))
        con.execute("INSERT INTO limpezas(criado) VALUES (?)", (agora,))
    return len(novos), len(alvos), len(tarefas)


def _gravar_marcador(marcador: Path, dados: dict) -> None:
    """Escrita atômica e durável: fsync do arquivo e publicação pela MESMA primitiva da F01.2 (`_substituir_duravel`:
    rename + fsync do diretório no POSIX; MOVEFILE_WRITE_THROUGH no Windows). Revisão Codex (Argos II): a obrigação de
    retomar tem de estar durável ANTES de a geração atual sair do lugar."""
    tmp = marcador.with_name(marcador.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(json.dumps(dados, ensure_ascii=False, indent=1))
        f.flush()
        os.fsync(f.fileno())
    _substituir_duravel(tmp, marcador)


def _mover(origem: Path, destino: Path) -> None:
    _substituir_duravel(origem, destino)                   # cada movimento da troca também é durável


def _sincronizar_pasta(pasta: Path) -> None:
    try:
        _fsync_dir(pasta)                                  # POSIX; no Windows não há fsync de pasta (declarado)
    except OSError:
        pass


def restaurar(backup: Path | None, destino: Path, fontes: list[Path], *, retomar: bool = False,
              aceitar_atual_ilegivel: bool = False, _queda=lambda ponto: None) -> dict:
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    with TravaDeInstancia(destino.parent):                 # nenhuma Athena escrevendo durante a restauração
        marcador = marcador_de_troca(destino)
        if marcador.exists():                              # Argos II ARG-24: troca pendente vem PRIMEIRO
            return _retomar(destino, marcador, _queda)
        if retomar:
            return {"situacao": "nada_a_retomar"}
        backup = Path(backup)
        conferir_backup(backup)                            # recusa cedo, antes de copiar
        return _restaurar_travado(backup, destino, fontes, aceitar_atual_ilegivel, _queda)


def _restaurar_travado(backup, destino, fontes, aceitar_atual_ilegivel, _queda) -> dict:
    relatorio = {"fontes_usadas": 0, "fontes_recusadas": [], "tombstones_reaplicados": 0, "fatos_removidos": 0,
                 "tarefas_removidas": 0}
    preparo = destino.parent / f".restaurando-{destino.name}-{time.strftime('%Y%m%d%H%M%S')}-{os.urandom(3).hex()}"
    preparo.mkdir(parents=True)
    publicado = False
    try:
        for nome in ("memoria.db", "chave.hmac"):
            shutil.copy2(backup / nome, preparo / nome)
        _queda("preparo:copiado")
        # Argos ARG-27: confere a CÓPIA que será publicada (não só a origem, que poderia mudar entre conferir e copiar)
        manifesto = json.loads((backup / "MANIFESTO.json").read_text(encoding="utf-8"))
        impressao = _conferir_geracao(preparo, manifesto)
        chave = (preparo / "chave.hmac").read_bytes()
        exclusoes: dict[bytes, str] = {}
        atual = destino / "memoria.db"
        candidatas = ([destino] if atual.exists() else []) + [Path(f) for f in fontes]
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
                meta, d = None, {}
            motivo = ("ilegivel" if meta is None else "chave_hmac_diferente"
                      if meta.get("chave_impressao") != impressao else "")
            if motivo:
                if f == destino and not aceitar_atual_ilegivel:
                    # Argos II (Codex): as exclusões da geração ATUAL não podem ser preservadas → não troco sem
                    # o "aceito perder" explícito (o banco atual corrompido é justamente quando se restaura).
                    raise SystemExit(f"o banco atual está {motivo.replace('_', ' ')}: as exclusões dele não podem ser "
                                     "preservadas. Para restaurar assim mesmo: --aceitar-atual-ilegivel")
                relatorio["fontes_recusadas"].append({"fonte": nome, "motivo": motivo})
                continue
            exclusoes.update(d)
            relatorio["fontes_usadas"] += 1
        con = sqlite3.connect(preparo / "memoria.db", isolation_level=None)
        try:
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("BEGIN IMMEDIATE")
            novos, fatos, tarefas = _aplicar(con, exclusoes, chave)
            _queda("preparo:antes_commit")
            con.execute("COMMIT")
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise SystemExit("integridade quebrada depois da reaplicação")
        finally:
            con.close()
        relatorio.update(tombstones_reaplicados=novos, fatos_removidos=fatos, tarefas_removidas=tarefas)
        relatorio["garantia"] = ("esquecimentos reaplicados a partir das fontes usadas" if relatorio["fontes_usadas"]
                                 else "NENHUMA fonte mais nova usada: o que foi esquecido depois do backup VOLTOU; "
                                      "repita os esquecimentos manualmente")
        _queda("preparo:pronto")
        # nome ÚNICO (duas restaurações no mesmo segundo colidiam — achado dos testes da Argos II)
        lado = destino.parent / f"{destino.name}.substituido-{time.strftime('%Y%m%d%H%M%S')}-{os.urandom(3).hex()}"
        # Revisão Codex (Argos II, bloqueador): a impressão identifica a CHAVE, que é a mesma entre backups da mesma
        # geração; a retomada confere o HASH exato do banco e da chave PREPARADOS (a geração que vai ser publicada).
        _gravar_marcador(marcador_de_troca(destino), {"versao": 2, "preparo": preparo.name, "lado": lado.name,
                                                      "impressao": impressao, "relatorio": relatorio,
                                                      "sha256": {n: _sha256(preparo / n)
                                                                 for n in ("memoria.db", "chave.hmac")}})
        publicado = True                                   # daqui em diante o marcador manda: o preparo fica
        _queda("troca:marcador_gravado")
        return _retomar(destino, marcador_de_troca(destino), _queda)
    finally:
        if not publicado:
            shutil.rmtree(preparo, ignore_errors=True)


def _retomar(destino: Path, marcador: Path, _queda=lambda ponto: None) -> dict:
    """Completa (de forma IDEMPOTENTE) a troca registrada no marcador. Só os arranjos previstos; qualquer outro →
    recusa explícita, preservando tudo. O marcador sai só depois de a geração publicada ser conferida."""
    try:
        m = json.loads(marcador.read_text(encoding="utf-8"))
        preparo, lado, impressao = destino.parent / m["preparo"], destino.parent / m["lado"], m["impressao"]
        esperado = m["sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        raise SystemExit("marcador de troca ilegível: nada foi mexido; confira as pastas à mão") from None
    no_preparo = {n for n in ("memoria.db", "chave.hmac") if (preparo / n).exists()}
    no_destino = {n for n in ARQUIVOS_DA_GERACAO if (destino / n).exists()}
    if no_preparo == {"memoria.db", "chave.hmac"}:          # nada publicado: afasta a geração atual INTEIRA
        if no_destino:
            # Revisão Codex (Argos II): conferir TODOS os conflitos ANTES de mover qualquer arquivo
            if conflitos := sorted(n for n in no_destino if (lado / n).exists()):
                raise SystemExit(f"estado inconsistente: {conflitos} já existem na geração guardada; nada foi mexido")
            lado.mkdir(exist_ok=True)
            for n in sorted(no_destino):
                _mover(destino / n, lado / n)
        _queda("troca:anterior_guardado")
        no_destino = set()
    if "memoria.db" in no_preparo and not no_destino:       # BANCO primeiro (sem chave, o armazém recusa abrir)
        _mover(preparo / "memoria.db", destino / "memoria.db")
        _queda("troca:banco_publicado")
        no_preparo.discard("memoria.db")
        no_destino = {"memoria.db"}
    if no_preparo == {"chave.hmac"} and no_destino == {"memoria.db"}:
        _mover(preparo / "chave.hmac", destino / "chave.hmac")
        no_preparo, no_destino = set(), {"memoria.db", "chave.hmac"}
        _queda("troca:chave_publicada")
    if no_preparo or not {"memoria.db", "chave.hmac"} <= no_destino:
        raise SystemExit(f"estado inconsistente da troca (preparo={sorted(no_preparo)}, destino={sorted(no_destino)}): "
                         "nada foi mexido; o marcador continua (o armazém segue recusando abrir)")
    if _conferir_geracao(destino) != impressao or any(_sha256(destino / n) != h for n, h in esperado.items()):
        raise SystemExit("a geração publicada não é a preparada (hash): nada foi liberado; o marcador continua")
    _sincronizar_pasta(destino)                             # a publicação fica durável ANTES de a obrigação sumir
    marcador.unlink()
    _sincronizar_pasta(destino.parent)
    shutil.rmtree(preparo, ignore_errors=True)
    relatorio = dict(m.get("relatorio") or {})
    if lado.exists():
        relatorio["anterior_guardado_em"] = lado.name
    relatorio["situacao"] = "publicada"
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
    ap.add_argument("--retomar", action="store_true", help="só completar uma troca interrompida (Argos II)")
    ap.add_argument("--aceitar-atual-ilegivel", action="store_true",
                    help="restaurar mesmo sem poder preservar as exclusões do banco atual (ilegível/outra chave)")
    a = ap.parse_args()
    if a.auditar_backups:
        print(json.dumps(auditar_backups(a.auditar_backups, a.fonte[0]), ensure_ascii=False, indent=1))
        return 0
    print(json.dumps(restaurar(a.backup, a.destino, a.fonte, retomar=a.retomar,
                               aceitar_atual_ilegivel=a.aceitar_atual_ilegivel), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
