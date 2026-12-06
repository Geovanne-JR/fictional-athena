"""
Persistência canônica da Athena (F01.2) — SQLite unificado (F-ADR-002, decisão aprovada).

Um banco só (`memoria.db`) guarda fatos, proveniência ESTRUTURADA (turno, tipo, canal e um
HMAC do texto de origem já sanitizado — nenhum texto livre), apelidos, exclusões (tombstones
HMAC), eventos sem valores e obrigações de limpeza. A chave HMAC fica ao lado (`chave.hmac`)
e sua impressão é ancorada no banco. Mapa de invariantes I1–I8 e fronteiras: F-ADR-002.

Fronteiras de concorrência:
- Escrita, esquecimento e ENTREGA de leitura usam `BEGIN IMMEDIATE`: a trava de escrita do
  SQLite (trava de arquivo, vale entre processos) ordena "valor entregue" e "esquecimento
  confirmado". Quem lê fora desta API (outro programa abrindo o arquivo) não é controlado.
- Só `entregar(chave, consumidor)` entrega o valor, durante a seção crítica. O retorno
  informa o desfecho. O esquecimento posterior não revoga dados já recebidos.

NÃO está ligado ao núcleo: sem captura pela conversa (F03), sem recuperação pelo modelo.
Sem apagamento físico garantido em SSD, snapshots ou backups.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import sqlite3
import time
from pathlib import Path
from typing import Callable

from . import privacidade
from .privacidade import Classe, RegistroPrivacidade
from .resultado import Desfecho, Resultado

VERSAO_ESQUEMA = 4   # v3: IDs de obrigações nunca se repetem · v4 (F07, experimental): tarefas da Ariadne
VERSOES_MIGRAVEIS = ("3",)   # v3 → v4 é aditiva (só tabelas novas), na MESMA transação da abertura
NORMALIZACAO = "n1"
NOME = "memoria"
MAX_VALOR, MAX_CHAVE, MAX_ORIGEM = 500, 100, 2000
ESPERA_LIMPEZA_MS = 200   # espera máxima por leitores no checkpoint do WAL
ESPERA_TRAVA_MS = 10_000  # espera máxima pela seção crítica (escrita, esquecimento, entrega)
TIPOS_DE_ORIGEM = ("pedido_explicito", "correcao")   # F03.3: correção explícita
CANAIS = ("terminal", "web", "teste")
_TURNO = re.compile(r"^[0-9a-f]{1,32}$")
_IMPRESSAO = b"athena-impressao-chave-v1"
PREFIXO_CHAVE_FATO = "f1-"   # F03.1: chaves derivadas por `chave_do_fato`, reservadas à captura

_ESQUEMA = (
    "CREATE TABLE IF NOT EXISTS meta(chave TEXT PRIMARY KEY, valor TEXT NOT NULL)",
    "CREATE TABLE IF NOT EXISTS origens(id INTEGER PRIMARY KEY, turno TEXT NOT NULL,"
    " tipo TEXT NOT NULL, canal TEXT NOT NULL, texto_hmac BLOB NOT NULL, criado REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS fatos(id INTEGER PRIMARY KEY, chave TEXT NOT NULL UNIQUE, valor TEXT NOT NULL,"
    " digest BLOB NOT NULL, origem_id INTEGER NOT NULL REFERENCES origens(id), criado REAL NOT NULL)",
    "CREATE INDEX IF NOT EXISTS fatos_digest ON fatos(digest)",
    "CREATE TABLE IF NOT EXISTS apelidos(apelido TEXT PRIMARY KEY,"
    " fato_id INTEGER NOT NULL REFERENCES fatos(id) ON DELETE CASCADE)",
    "CREATE TABLE IF NOT EXISTS exclusoes(digest BLOB PRIMARY KEY, normalizacao TEXT NOT NULL, criado REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS eventos(id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, quantidade INTEGER NOT NULL,"
    " criado REAL NOT NULL)",
    # Cada obrigação tem identidade própria: um checkpoint só quita as que já existiam quando começou.
    "CREATE TABLE IF NOT EXISTS limpezas(id INTEGER PRIMARY KEY AUTOINCREMENT, criado REAL NOT NULL,"
    " tentativas INTEGER NOT NULL DEFAULT 0)",
    # v4 — F07 Ariadne (F-ADR-010): tarefas DECLARADAS pelo usuário. Proveniência por CAMPO vigente (a última
    # declaração explícita de cada campo aponta para uma linha de `origens`); nada de histórico de valores.
    "CREATE TABLE IF NOT EXISTS tarefas(id INTEGER PRIMARY KEY, titulo TEXT NOT NULL, titulo_norm TEXT NOT NULL,"
    " projeto TEXT NOT NULL DEFAULT '', projeto_norm TEXT NOT NULL DEFAULT '', prazo TEXT NOT NULL DEFAULT '',"
    " prioridade TEXT NOT NULL DEFAULT '' CHECK (prioridade IN ('', 'baixa', 'media', 'alta')),"
    " estado TEXT NOT NULL CHECK (estado IN ('aberta', 'em_andamento', 'concluida', 'cancelada')),"
    " criado REAL NOT NULL, atualizado REAL NOT NULL)",
    "CREATE TABLE IF NOT EXISTS tarefa_campos(tarefa_id INTEGER NOT NULL REFERENCES tarefas(id) ON DELETE CASCADE,"
    " campo TEXT NOT NULL CHECK (campo IN ('titulo', 'projeto', 'prazo', 'prioridade', 'estado')),"
    " origem_id INTEGER NOT NULL REFERENCES origens(id), criado REAL NOT NULL, PRIMARY KEY (tarefa_id, campo))",
    # Recibo de operação (Codex): prova que UMA operação efetivou, para conferir uma confirmação perdida sem
    # confundir com outra do mesmo turno. Sem valor pessoal; sem FK (sobrevive ao apagamento da tarefa); 24 h.
    "CREATE TABLE IF NOT EXISTS recibos(operacao TEXT PRIMARY KEY, tarefa_id INTEGER NOT NULL, criado REAL NOT NULL)",
)


class ErroArmazem(RuntimeError):
    """O armazém não pode abrir com segurança (chave ausente/truncada/divergente, esquema)."""


def normalizar(valor: str) -> str:
    return " ".join(valor.casefold().split())


def _um(cursor: sqlite3.Cursor):
    """Primeira linha, esgotando o cursor: um fetchone() pendurado segura um snapshot de leitura
    e faz o próprio checkpoint do WAL falhar com busy."""
    linhas = cursor.fetchall()
    return linhas[0] if linhas else None


_O_BINARIO = getattr(os, "O_BINARY", 0)  # Windows: sem ele, os.write traduz \n em \r\n e corrompe a chave


def _fsync_dir(pasta: Path) -> None:
    fd = os.open(pasta, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _substituir_duravel(tmp: Path, destino: Path) -> None:
    """Publica o temporário (já sincronizado) no destino. POSIX: `os.replace` (rename atômico) +
    fsync do diretório. Windows: não há fsync de diretório (`os.open` numa pasta dá PermissionError);
    usa `MoveFileExW` com MOVEFILE_WRITE_THROUGH, que pela documentação "não retorna até o arquivo
    ser movido no disco". A Microsoft não documenta atomicidade nem equivalência exata com o fsync
    do diretório sob perda de energia: essa é a fronteira residual no Windows (F-ADR-002).
    Qualquer falha levanta OSError; nunca é ignorada."""
    if os.name != "nt":
        os.replace(tmp, destino)
        _fsync_dir(destino.parent)
        return
    import ctypes
    from ctypes import wintypes
    mover = ctypes.WinDLL("kernel32", use_last_error=True).MoveFileExW
    mover.argtypes = (wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD)
    mover.restype = wintypes.BOOL
    if not mover(str(tmp), str(destino), 0x1 | 0x8):  # MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH
        raise ctypes.WinError(ctypes.get_last_error())


PAUSA_WAL_S = 0.02


def _ativar_wal(db: sqlite3.Connection) -> None:
    """Liga o WAL (persistente no arquivo). F01.2 r5: na PRIMEIRA criação do banco, processos que
    abrem juntos disputam a troca do modo de diário e uma das conexões recebe SQLITE_BUSY ("database
    is locked") em milissegundos, muito antes do `busy_timeout` de 10 s (medido; explicação mais
    provável: o SQLite não espera no busy handler para evitar deadlock na escalada de trava). Falha
    intermitente de `test_primeira_inicializacao_concorrente`, ~5% no Windows. Só SQLITE_BUSY (código
    primário) é repetido, e nenhuma tentativa espera além do orçamento `ESPERA_TRAVA_MS`, contado à
    parte da seção crítica que vem depois; outro erro sobe na hora. Banco já em WAL não disputa nada.
    Se o modo resultante não for WAL, o armazém não abre (as garantias I5/I6 dependem dele)."""
    if str(_um(db.execute("PRAGMA journal_mode"))[0]).lower() == "wal":
        return
    prazo = time.monotonic() + ESPERA_TRAVA_MS / 1000
    try:
        while True:
            saldo_ms = int((prazo - time.monotonic()) * 1000)
            db.execute(f"PRAGMA busy_timeout={max(saldo_ms, 0)}")  # nenhuma tentativa espera além do orçamento
            try:
                modo = str(_um(db.execute("PRAGMA journal_mode=WAL"))[0]).lower()
                break
            except sqlite3.OperationalError as exc:
                # Só SQLITE_BUSY (código primário) é repetido; SQLITE_LOCKED, E/S etc. sobem na hora.
                if (getattr(exc, "sqlite_errorcode", 0) & 0xFF) != sqlite3.SQLITE_BUSY:
                    raise
                if time.monotonic() + PAUSA_WAL_S >= prazo:
                    raise
                time.sleep(PAUSA_WAL_S)
    finally:
        db.execute(f"PRAGMA busy_timeout={ESPERA_TRAVA_MS}")
    if modo != "wal":
        raise ErroArmazem(f"modo de diário WAL indisponível ({modo})")


def _impressao(chave: bytes) -> str:
    return hmac.new(chave, _IMPRESSAO, hashlib.sha256).hexdigest()  # não revela a chave


def _falha(exc: BaseException) -> Resultado:
    return Resultado(NOME, Desfecho.FALHOU, {"erro": f"armazenamento ({type(exc).__name__})"}, "armazenamento")


class AdmissaoDeEntrega:
    """Trava de entrega aberta por `Armazem.admitir_entrega`. `validos`/`invalidos`: PARES (id, digest hex)
    — o id sozinho não basta (o mesmo id pode voltar com outro valor)."""

    def __init__(self, db: sqlite3.Connection, validos: frozenset[tuple[int, str]],
                 invalidos: frozenset[tuple[int, str]], descartar: Callable[[], None]):
        self._db, self.validos, self.invalidos, self._descartar = db, validos, invalidos, descartar

    @property
    def aberta(self) -> bool:
        return self._db is not None and self._db.in_transaction

    def liberar(self) -> None:
        """Fim da fronteira (idempotente). Só leitura: COMMIT e ROLLBACK equivalem; se o COMMIT falhar,
        tenta ROLLBACK (a transação nunca fica aberta por descuido)."""
        db = self._db
        if db is None:
            return
        try:
            if db.in_transaction:
                try:
                    db.execute("COMMIT")
                except sqlite3.Error:
                    if db.in_transaction:
                        db.execute("ROLLBACK")
        except BaseException:
            # Nem COMMIT nem ROLLBACK: a conexão é DESCARTADA (fechar desfaz a transação) e o armazém fica
            # fechado nesta sessão — memória indisponível, nunca transação aberta segurando o escritor.
            try:
                self._descartar()
            finally:
                self._db = None
            raise
        self._db = None


class LeituraDeMemoria(AdmissaoDeEntrega):
    """F03.4 — leitura para PUBLICAR ao próprio dono, sob `BEGIN IMMEDIATE`. Quem chama publica a mensagem
    inteira ainda com a transação aberta e só então `liberar()` (herdado: nunca deixa transação aberta).
    `itens`: dicts {valor, criado, origem}; `total`: quantos fatos ativos existem (listar)."""

    def __init__(self, db: sqlite3.Connection, itens: list[dict], total: int, descartar: Callable[[], None]):
        super().__init__(db, frozenset(), frozenset(), descartar)
        self.itens, self.total = itens, total


# Argos II ARG-25 (F-ADR-018 B): tombstone de TAREFA apagada, na mesma tabela `exclusoes`, domínio próprio. A identidade
# é o par (número, instante de criação): o número pode reaparecer num backup antigo, o par não; NENHUM título é guardado.
NORMALIZACAO_TAREFA = "tarefa-v1"


def marcador_de_troca(pasta: Path) -> Path:
    """Argos II ARG-24: marcador durável de uma troca de restauração em andamento (ao lado da pasta do armazém)."""
    pasta = Path(pasta)
    return pasta.parent / f".{pasta.name}.troca.json"


def identidade_de_tarefa(chave: bytes, tid: int, criado: float) -> bytes:
    return hmac.new(chave, f"{NORMALIZACAO_TAREFA}:{int(tid)}:{float(criado)!r}".encode(), hashlib.sha256).digest()


class Armazem:
    def __init__(self, pasta: Path, registro: RegistroPrivacidade, *, queda: Callable[[str], None] | None = None):
        self.pasta = Path(pasta)
        if marcador_de_troca(self.pasta).exists():
            # Argos II ARG-24: uma restauração parou NO MEIO da troca. Abrir agora criaria um banco vazio no lugar
            # canônico (e a próxima restauração perderia as exclusões da geração guardada). Falha fechada.
            raise ErroArmazem("restauração incompleta: rode scripts/memoria/restaurar_armazem.py --retomar")
        self.pasta.mkdir(parents=True, exist_ok=True)
        self.registro = registro
        self._queda = queda or (lambda _ponto: None)  # injeção de falhas nos testes; no-op em produção
        self.db = self._conectar()
        self._chave = self._inicializar()
        self.aberto = True
        self.ultima_recuperacao = self.recuperar()

    # ── abertura ──
    def _conectar(self, somente_leitura: bool = False) -> sqlite3.Connection:
        modo = "ro" if somente_leitura else "rwc"
        # URI ESCAPADA (F11): com f"file:{caminho}" um "#" ou "?" no caminho cortava a URI — o banco ia para outro
        # lugar e o `mode=ro` da conferência se perdia.
        db = sqlite3.connect((self.pasta / "memoria.db").resolve().as_uri() + f"?mode={modo}", uri=True,
                             isolation_level=None,
                             timeout=ESPERA_TRAVA_MS / 1000, check_same_thread=False)
        try:
            db.execute(f"PRAGMA busy_timeout={ESPERA_TRAVA_MS}")
            db.execute("PRAGMA foreign_keys=ON")
            if not somente_leitura:
                _ativar_wal(db)
                db.execute("PRAGMA synchronous=FULL")
                db.execute("PRAGMA secure_delete=ON")
        except BaseException:
            db.close()  # r5: configuração falhou → a conexão não fica aberta sem dono
            raise
        return db

    def _caminho_chave(self) -> Path:
        return self.pasta / "chave.hmac"

    def _criar_chave(self) -> bytes:
        """Etapa recuperável 1: arquivo temporário + fsync + rename atômico e durável."""
        caminho, tmp = self._caminho_chave(), self.pasta / "chave.hmac.tmp"
        chave = os.urandom(32)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | _O_BINARIO, 0o600)
        try:
            if os.write(fd, chave) != len(chave):
                raise OSError("escrita parcial da chave HMAC")
            os.fsync(fd)
        finally:
            os.close(fd)
        _substituir_duravel(tmp, caminho)
        return chave

    def _inicializar(self) -> bytes:
        """I4, em duas etapas recuperáveis sob a mesma trava `BEGIN IMMEDIATE` (que serializa os
        processos): (1) o arquivo da chave é criado fora do SQLite; (2) a impressão é ancorada no
        COMMIT. Queda entre as duas: banco ainda vazio e sem âncora, então a próxima abertura adota
        (ou refaz, se truncado) o arquivo. Banco ancorado: chave ausente, truncada ou divergente
        fecha o armazém — nunca regenera (perderia o efeito dos tombstones)."""
        db = self.db
        db.execute("BEGIN IMMEDIATE")
        try:
            for comando in _ESQUEMA:
                db.execute(comando)
            meta = dict(db.execute("SELECT chave, valor FROM meta").fetchall())
            caminho = self._caminho_chave()
            if "chave_impressao" not in meta:
                if meta.get("esquema_versao", str(VERSAO_ESQUEMA)) not in (str(VERSAO_ESQUEMA), *VERSOES_MIGRAVEIS):
                    raise ErroArmazem("versão de esquema desconhecida (banco sem impressão)")   # revisão Codex
                if _um(db.execute("SELECT (SELECT COUNT(*) FROM fatos) + (SELECT COUNT(*) FROM exclusoes)"
                                  " + (SELECT COUNT(*) FROM tarefas)"))[0]:
                    raise ErroArmazem("banco com dados e sem impressão de chave: recusando abrir")
                chave = caminho.read_bytes() if caminho.exists() else b""
                if len(chave) != 32:
                    chave = self._criar_chave()  # banco vazio e nada ancorado: seguro
                self._queda("init:apos_chave")
                db.executemany("INSERT INTO meta(chave, valor) VALUES (?, ?)", [
                    ("esquema_versao", str(VERSAO_ESQUEMA)), ("normalizacao", NORMALIZACAO),
                    ("chave_impressao", _impressao(chave)), ("criado", repr(time.time()))])
                self._queda("init:antes_commit")
            else:
                if meta.get("esquema_versao") in VERSOES_MIGRAVEIS:
                    # migração aditiva: as tabelas novas já foram criadas acima, nesta mesma transação
                    db.execute("UPDATE meta SET valor=? WHERE chave='esquema_versao'", (str(VERSAO_ESQUEMA),))
                    self._queda("init:migracao")
                elif meta.get("esquema_versao") != str(VERSAO_ESQUEMA):
                    raise ErroArmazem("versão de esquema desconhecida")
                if not caminho.exists():
                    raise ErroArmazem("chave HMAC ausente: tombstones não podem ser conferidos")
                chave = caminho.read_bytes()
                if len(chave) != 32:
                    raise ErroArmazem("chave HMAC truncada")
                if not hmac.compare_digest(_impressao(chave), meta["chave_impressao"]):
                    raise ErroArmazem("chave HMAC divergente da impressão ancorada no banco")
            db.execute("COMMIT")
        except BaseException:
            db.execute("ROLLBACK")
            raise
        return chave

    def _hmac(self, prefixo: str, texto: str) -> bytes:
        return hmac.new(self._chave, f"{prefixo}:{texto}".encode(), hashlib.sha256).digest()

    def identidade_de_tarefa(self, tid: int, criado: float) -> bytes:
        return identidade_de_tarefa(self._chave, tid, criado)

    def _digest(self, valor: str) -> bytes:
        return self._hmac(NORMALIZACAO, normalizar(valor))

    def fechar(self) -> None:
        if self.aberto:
            self.aberto = False
            self.db.close()

    def _indisponivel(self) -> Resultado:
        return Resultado(NOME, Desfecho.INDISPONIVEL, {"erro": "armazém fechado"}, "fechado")

    # ── I7: a operação inteira num só contexto de proteção ──
    def _classificar(self, campos_do_fato: tuple[str, ...], origem: str) -> tuple[str, str]:
        """Devolve (veredito, origem_sanitizada). Todos os campos aprendem juntos no mesmo registro
        (o segredo visto na origem é reconhecido no valor). Qualquer falha LEVANTA: nada é gravado."""
        registro = self.registro
        for campo in (*campos_do_fato, origem):
            registro = registro.aprender(campo)
        if any(privacidade.reconhecer(c, registro) for c in campos_do_fato):
            return "dado_protegido", ""
        if any(a.classe != Classe.PESSOAL for a in privacidade.reconhecer(origem, registro)):
            return "dado_protegido", ""   # segredo/documento na origem: a operação inteira fica de fora
        origem_limpa = privacidade.sanitizar(origem, registro)
        if origem_limpa.startswith("[conteúdo omitido"):
            raise privacidade.ErroPrivacidade("sanitização indisponível")
        return "ok", origem_limpa

    # ── escrita ──
    def gravar(self, chave: str, valor: str, *, origem: str, turno: str, canal: str = "teste",
               tipo: str = "pedido_explicito", apelidos: tuple[str, ...] = (), _captura: bool = False) -> Resultado:
        """I1 + I7 + I8: classificação da operação inteira ANTES de abrir a transação; fato,
        proveniência estruturada, apelidos e evento num COMMIT; CONFIRMADO só depois dele.
        O texto de origem não é guardado: só o HMAC do texto sanitizado (referência verificável)."""
        if not self.aberto:
            return self._indisponivel()
        campos = (chave, valor, origem, turno, *apelidos)
        if not all(isinstance(c, str) and c.strip() for c in campos) or not _TURNO.match(turno) \
                or canal not in CANAIS or tipo not in TIPOS_DE_ORIGEM \
                or len(valor) > MAX_VALOR or len(chave) > MAX_CHAVE or len(origem) > MAX_ORIGEM:
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "campos inválidos"}, "campos_invalidos")
        try:
            # A chave da captura é DERIVADA (HMAC hex, não vem do usuário): fica fora da classificação. Hex
            # aleatório casa com padrão de telefone/CPF/cartão em ~0,4% das chaves e recusaria um fato comum
            # ao acaso (achado do flake da suíte, F03 r2). Chave escrita por quem chama continua classificada.
            derivada = _captura and chave == self.chave_do_fato(valor)
            veredito, origem_limpa = self._classificar((valor, *apelidos) if derivada else (chave, valor, *apelidos),
                                                       origem)
        except Exception:  # noqa: BLE001 — sem classificação de TODOS os campos, nada é gravado
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "proteção indisponível"}, "classificacao_falhou")
        if veredito != "ok":
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "dado protegido não é gravado"}, veredito)
        nomes = [normalizar(chave), *(normalizar(a) for a in apelidos)]
        if any(n.startswith(PREFIXO_CHAVE_FATO) for n in nomes[1:]) or \
                (nomes[0].startswith(PREFIXO_CHAVE_FATO) and not _captura):
            # F03.1: o espaço de chaves da captura é reservado a `gravar_fato` (chave derivada do valor)
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "chave reservada"}, "campos_invalidos")
        if len(set(nomes)) != len(nomes):
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "apelido repetido"}, "campos_invalidos")
        d = self._digest(valor)
        db = self.db
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                if _um(db.execute("SELECT 1 FROM exclusoes WHERE digest=?", (d,))):
                    db.execute("ROLLBACK")
                    return Resultado(NOME, Desfecho.RECUSADO, {"erro": "valor esquecido não é regravado"},
                                     "valor_esquecido")
                ocupados = _um(db.execute(
                    f"SELECT COUNT(*) FROM (SELECT chave AS n FROM fatos UNION ALL SELECT apelido FROM apelidos)"
                    f" WHERE n IN ({','.join('?' * len(nomes))})", nomes))[0]
                if ocupados:
                    db.execute("ROLLBACK")
                    return Resultado(NOME, Desfecho.RECUSADO, {"erro": "chave já existe"}, "chave_existente")
                oid = db.execute("INSERT INTO origens(turno, tipo, canal, texto_hmac, criado) VALUES (?,?,?,?,?)",
                                 (turno, tipo, canal, self._hmac("origem-v1", origem_limpa), time.time())).lastrowid
                self._queda("gravar:apos_origem")
                fid = db.execute("INSERT INTO fatos(chave, valor, digest, origem_id, criado) VALUES (?,?,?,?,?)",
                                 (nomes[0], valor, d, oid, time.time())).lastrowid
                db.executemany("INSERT INTO apelidos(apelido, fato_id) VALUES (?,?)", [(a, fid) for a in nomes[1:]])
                db.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES ('gravado', 1, ?)", (time.time(),))
                self._queda("gravar:antes_commit")
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            return _falha(exc)
        self._queda("gravar:apos_commit")
        return Resultado(NOME, Desfecho.CONFIRMADO, {"fato": fid, "origem": oid}, evidencias=frozenset({"gravacao"}))

    def chave_do_fato(self, valor: str) -> str:
        """F03.1: chave opaca derivada do valor normalizado (HMAC com domínio próprio). Mesmo valor
        normalizado → mesma chave; o chamador não inventa chaves nem guarda uma segunda referência."""
        return PREFIXO_CHAVE_FATO + self._hmac("chave-fato-v1", normalizar(valor)).hex()[:40]

    def gravar_fato(self, valor: str, *, origem: str, turno: str, canal: str = "teste") -> Resultado:
        """Captura explícita (F03.1) pelo MESMO caminho de `gravar` (I1, I7, I8, tombstone). Chave já
        ocupada = o mesmo valor normalizado já está gravado (a chave deriva dele), decidido dentro da
        transação de `gravar`: desfecho CONFIRMADO com `ja_existia`, nada novo escrito."""
        if not self.aberto:
            return self._indisponivel()
        if not isinstance(valor, str):
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "campos inválidos"}, "campos_invalidos")
        chave = self.chave_do_fato(valor)
        r = self.gravar(chave, valor, origem=origem, turno=turno, canal=canal, _captura=True)
        if not (r.desfecho == Desfecho.RECUSADO and r.motivo == "chave_existente"):
            return r
        # Chave ocupada: confere a equivalência (mesmo HMAC de valor) sob a trava, sem confiar só na chave.
        try:
            igual = self._mesmo_valor(chave, valor)
        except sqlite3.Error as exc:
            return _falha(exc)
        if igual:  # nada novo foi escrito: evidência própria, NÃO é "gravacao" (não libera "anotei")
            return Resultado(NOME, Desfecho.CONFIRMADO, {"ja_existia": True}, "ja_existia",
                             evidencias=frozenset({"memoria_existente"}))
        return Resultado(NOME, Desfecho.RECUSADO, {"erro": "chave ocupada por outro valor"}, "chave_conflitante")

    def _mesmo_valor(self, chave: str, valor: str) -> bool:
        db = self.db
        db.execute("BEGIN IMMEDIATE")
        try:
            linha = _um(db.execute("SELECT digest FROM fatos WHERE chave=?", (normalizar(chave),)))
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        return bool(linha) and hmac.compare_digest(linha[0], self._digest(valor))

    def turno_de_origem(self, valor: str) -> str | None:
        """Conferência depois de um erro de captura: o turno da origem do fato gravado com este valor,
        "" se não há fato, None se não deu para saber. Só o turno de origem prova QUEM gravou."""
        if not self.aberto or not isinstance(valor, str):
            return None
        db = self.db
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                linha = _um(db.execute("SELECT f.digest, o.turno FROM fatos f JOIN origens o ON o.id = f.origem_id "
                                       "WHERE f.chave=?", (normalizar(self.chave_do_fato(valor)),)))
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        except sqlite3.Error:
            return None
        if not linha:
            return ""
        return linha[1] if hmac.compare_digest(linha[0], self._digest(valor)) else None

    def _buscar(self, chave: str):
        n = normalizar(chave)
        return _um(self.db.execute(
            "SELECT f.id, f.valor, f.digest, f.origem_id FROM fatos f WHERE f.chave=? UNION ALL "
            "SELECT f.id, f.valor, f.digest, f.origem_id FROM apelidos a JOIN fatos f ON f.id=a.fato_id "
            "WHERE a.apelido=? LIMIT 1", (n, n)))

    # ── I5: leitura e entrega ordenadas com o esquecimento ──
    def entregar(self, chave: str, consumidor: Callable[[str], None]) -> Resultado:
        """Lê e entrega DENTRO da seção crítica (`BEGIN IMMEDIATE`, trava entre processos). Ordem
        garantida: ou o esquecimento confirmou antes e nada é entregue, ou o consumidor recebe o
        valor e o esquecimento só confirma depois que ele retornar. O consumidor faz apenas uma
        entrega local e breve. Geração do modelo e operações externas ficam fora da transação.
        Se o consumidor lançar uma exceção, o resultado é FALHOU. Uma cópia já recebida por ele
        não pode ser revogada, mesmo após falha ou esquecimento."""
        if not self.aberto:
            return self._indisponivel()
        if not isinstance(chave, str):
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "chave inválida"}, "campos_invalidos")
        db = self.db
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                linha = self._buscar(chave)
                self._queda("entregar:dentro")
                if linha:
                    consumidor(linha[1])
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            return _falha(exc)
        except Exception:  # noqa: BLE001 — o consumidor falhou: não há entrega confirmada
            return Resultado(NOME, Desfecho.FALHOU, {"erro": "consumidor falhou"}, "consumidor")
        # Ausência verificada (≠ indisponível ≠ falhou): R59.
        return Resultado(NOME, Desfecho.CONFIRMADO, {"encontrado": bool(linha)},
                         evidencias=frozenset({"leitura_memoria"}))

    def entregar_relevantes(self, selecionar: Callable[[list[tuple[int, str]]], list[int]],
                            consumidor: Callable[[list[dict]], None], *, maximo_candidatos: int = 500) -> Resultado:
        """F03.2: seleção E entrega na MESMA seção crítica (`BEGIN IMMEDIATE`, I5). `selecionar` recebe
        (id, valor) dos fatos ativos e devolve os ids escolhidos (função pura e rápida: pontuação
        lexical); `consumidor` recebe só os escolhidos, com a data da anotação, e monta o que vai ao
        modelo — entrega local e breve. Esquecimento confirmado antes: o fato nem é candidato. Depois:
        espera esta entrega terminar (a cópia já entregue não é revogada). Mais candidatos que o limite
        = busca incompleta: abstém (nada entregue). Nenhum valor no retorno nem nos eventos."""
        if not self.aberto:
            return self._indisponivel()
        db = self.db
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                linhas = db.execute("SELECT f.id, f.valor, f.criado, f.digest FROM fatos f ORDER BY f.id LIMIT ?",
                                    (maximo_candidatos + 1,)).fetchall()
                self._queda("relevantes:dentro")
                entregues, motivo = [], ""
                if len(linhas) > maximo_candidatos:
                    motivo = "candidatos_demais"
                else:
                    escolhidos = set(selecionar([(i, v) for i, v, _, _ in linhas]))
                    entregues = [{"id": i, "digest": d.hex(), "valor": v, "anotado_em": c}
                                 for i, v, c, d in linhas if i in escolhidos]
                    if entregues:
                        consumidor(entregues)
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            return _falha(exc)
        except Exception:  # noqa: BLE001 — seleção ou consumidor falhou: não há entrega confirmada
            return Resultado(NOME, Desfecho.FALHOU, {"erro": "seleção ou consumidor falhou"}, "consumidor")
        return Resultado(NOME, Desfecho.CONFIRMADO, {"entregues": len(entregues)}, motivo,
                         evidencias=frozenset({"leitura_memoria"}))

    # ── F03.3: manutenção explícita (alvo EXATO pelo valor normalizado; nada por aproximação) ──
    def esquecer_fato(self, valor: str) -> Resultado:
        """Esquece o fato cujo valor normalizado é EXATAMENTE `valor` (a chave deriva dele). Não achou =
        CONFIRMADO com `encontrado: False` (nada apagado). Mesmo caminho de `esquecer` (I3, tombstone,
        limpeza)."""
        if not self.aberto:
            return self._indisponivel()
        if not isinstance(valor, str) or not valor.strip():
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "campos inválidos"}, "campos_invalidos")
        return self.esquecer(self.chave_do_fato(valor))

    def corrigir_fato(self, antigo: str, novo: str, *, origem: str, turno: str, canal: str = "teste") -> Resultado:
        """Troca o fato `antigo` (alvo exato) por `novo` numa ÚNICA transação: tombstone do antigo +
        remoção (I3) + origem `correcao` + gravação do novo. Ou tudo vale, ou nada. Novo valor esquecido
        antes é recusado (tombstone); novo igual a um fato existente também (não duplica). A classificação
        (I7) do novo e da origem é feita ANTES de abrir a transação, como em `gravar`."""
        if not self.aberto:
            return self._indisponivel()
        campos = (antigo, novo, origem, turno)
        if not all(isinstance(c, str) and c.strip() for c in campos) or not _TURNO.match(turno) \
                or canal not in CANAIS or len(novo) > MAX_VALOR or len(origem) > MAX_ORIGEM:
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "campos inválidos"}, "campos_invalidos")
        try:
            veredito, origem_limpa = self._classificar((novo,), origem)
        except Exception:  # noqa: BLE001
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "proteção indisponível"}, "classificacao_falhou")
        if veredito != "ok":
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "dado protegido não é gravado"}, veredito)
        k_antigo, k_novo = normalizar(self.chave_do_fato(antigo)), normalizar(self.chave_do_fato(novo))
        d_antigo, d_novo = self._digest(antigo), self._digest(novo)
        if d_antigo == d_novo:
            return Resultado(NOME, Desfecho.RECUSADO, {"erro": "nada a corrigir"}, "sem_mudanca")
        db = self.db
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                linha = _um(db.execute("SELECT id, digest FROM fatos WHERE chave=?", (k_antigo,)))
                if not linha or not hmac.compare_digest(linha[1], d_antigo):
                    db.execute("ROLLBACK")
                    return Resultado(NOME, Desfecho.CONFIRMADO, {"encontrado": False, "corrigido": False},
                                     "alvo_inexistente")
                if _um(db.execute("SELECT 1 FROM exclusoes WHERE digest=?", (d_novo,))):
                    db.execute("ROLLBACK")
                    return Resultado(NOME, Desfecho.RECUSADO, {"erro": "valor esquecido não é regravado"},
                                     "valor_esquecido")
                if _um(db.execute("SELECT 1 FROM fatos WHERE chave=? OR digest=?", (k_novo, d_novo))):
                    db.execute("ROLLBACK")
                    return Resultado(NOME, Desfecho.RECUSADO, {"erro": "o novo valor já está anotado"}, "ja_existia")
                db.execute("INSERT OR IGNORE INTO exclusoes(digest, normalizacao, criado) VALUES (?,?,?)",
                           (d_antigo, NORMALIZACAO, time.time()))
                alvos = db.execute("SELECT id, origem_id FROM fatos WHERE digest=?", (d_antigo,)).fetchall()
                db.executemany("DELETE FROM fatos WHERE id=?", [(i,) for i, _ in alvos])
                db.executemany("DELETE FROM origens WHERE id=? AND NOT EXISTS (SELECT 1 FROM fatos WHERE origem_id=?)",
                               [(o, o) for o in {o for _, o in alvos}])
                self._queda("corrigir:apos_tombstone")
                oid = db.execute("INSERT INTO origens(turno, tipo, canal, texto_hmac, criado) VALUES (?,?,?,?,?)",
                                 (turno, "correcao", canal, self._hmac("origem-v1", origem_limpa), time.time())).lastrowid
                fid = db.execute("INSERT INTO fatos(chave, valor, digest, origem_id, criado) VALUES (?,?,?,?,?)",
                                 (k_novo, novo, d_novo, oid, time.time())).lastrowid
                db.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES ('corrigido', 1, ?)", (time.time(),))
                obrigacao = db.execute("INSERT INTO limpezas(criado) VALUES (?)", (time.time(),)).lastrowid
                self._queda("corrigir:antes_commit")
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            return _falha(exc)
        self._queda("corrigir:apos_commit")
        self._limpar_wal()
        return Resultado(NOME, Desfecho.CONFIRMADO, {"encontrado": True, "corrigido": True, "fato": fid,
                                                     "limpeza_fisica": self._estado_limpeza(obrigacao)},
                         evidencias=frozenset({"gravacao", "esquecimento"}))

    def admitir_entrega(self, referencias: set[tuple[int, str]]) -> "AdmissaoDeEntrega":
        """F03.2 — fronteira de ENTREGA AO MODELO (proposta). Abre `BEGIN IMMEDIATE` (a mesma trava do
        esquecimento, entre processos) e confere quais fatos (id + digest) ainda existem. Quem chama monta
        a requisição só com os válidos, DESPACHA ao modelo ainda sob a trava e chama `liberar()` no
        primeiro sinal de resposta (ou ao abortar). Esquecimento confirmado antes → fato fora da
        requisição; pedido durante → espera o despacho (até `ESPERA_TRAVA_MS`) ou falha, nunca confirma
        falso. Só leitura: nada é escrito. Não segura nada durante o resto da geração."""
        if not self.aberto:
            raise ErroArmazem("armazém fechado")
        db = self.db
        db.execute("BEGIN IMMEDIATE")
        try:
            pares = {(int(i), str(d)) for i, d in referencias}
            ids = sorted({i for i, _ in pares})
            existentes = set()
            for k in range(0, len(ids), 500):
                lote = ids[k:k + 500]
                existentes |= {(i, d.hex()) for i, d in db.execute(
                    f"SELECT id, digest FROM fatos WHERE id IN ({','.join('?' * len(lote))})", lote)}
            self._queda("entrega:admitida")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        return AdmissaoDeEntrega(db, frozenset(pares & existentes), frozenset(pares - existentes), self.fechar)

    def ler_memoria(self, tipo: str, valor: str = "", *, limite: int = 20) -> LeituraDeMemoria:
        """F03.4 — Recall ("listar": fatos ativos em ordem estável, até `limite`, e o total) ou Explain
        ("explicar": o fato de valor normalizado EXATAMENTE `valor`, conferido pelo digest, com o tipo e a
        data da origem da versão ativa). Abre `BEGIN IMMEDIATE`: esquecimento confirmado antes → o fato não
        aparece; pedido durante → espera a publicação. Só leitura. Levanta em erro (nada publicado)."""
        if not self.aberto:
            raise ErroArmazem("armazém fechado")
        if tipo not in ("listar", "explicar") or (tipo == "explicar" and not (isinstance(valor, str) and valor.strip())):
            raise ValueError("consulta inválida")
        db = self.db
        db.execute("BEGIN IMMEDIATE")
        try:
            if tipo == "listar":
                total = _um(db.execute("SELECT COUNT(*) FROM fatos"))[0]
                linhas = db.execute("SELECT f.valor, f.criado, o.tipo FROM fatos f JOIN origens o ON o.id = f.origem_id"
                                    " ORDER BY f.criado, f.id LIMIT ?", (max(0, int(limite)),)).fetchall()
            else:
                linha = _um(db.execute("SELECT f.valor, f.criado, o.tipo, f.digest FROM fatos f JOIN origens o"
                                       " ON o.id = f.origem_id WHERE f.chave=?",
                                       (normalizar(self.chave_do_fato(valor)),)))
                linhas = [linha[:3]] if linha is not None and bytes(linha[3]) == self._digest(valor) else []
                total = len(linhas)
            self._queda("leitura:admitida")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
        return LeituraDeMemoria(db, [{"valor": v, "criado": c, "origem": o} for v, c, o in linhas], total, self.fechar)

    # ── I3: esquecimento por referência ──
    def esquecer(self, chave: str) -> Resultado:
        """Tombstone + remoção de TODOS os fatos de mesmo HMAC de valor (equivalentes e duplicatas
        sob outras chaves), apelidos em cascata e as origens que só eles referenciam, numa
        transação. Nada é decidido por coincidência de texto: fato independente e sua origem ficam
        intactos. A obrigação de limpeza física nasce na mesma transação, com identidade própria."""
        if not self.aberto:
            return self._indisponivel()
        db = self.db
        try:
            db.execute("BEGIN IMMEDIATE")
            try:
                linha = self._buscar(chave) if isinstance(chave, str) else None
                if not linha:
                    db.execute("ROLLBACK")
                    return Resultado(NOME, Desfecho.CONFIRMADO, {"encontrado": False, "esquecidos": 0})
                d = linha[2]
                db.execute("INSERT OR IGNORE INTO exclusoes(digest, normalizacao, criado) VALUES (?,?,?)",
                           (d, NORMALIZACAO, time.time()))  # criado ou preservado; nunca apagado
                self._queda("esquecer:apos_tombstone")
                alvos = db.execute("SELECT id, origem_id FROM fatos WHERE digest=?", (d,)).fetchall()
                db.executemany("DELETE FROM fatos WHERE id=?", [(i,) for i, _ in alvos])  # apelidos em cascata
                db.executemany("DELETE FROM origens WHERE id=? AND NOT EXISTS (SELECT 1 FROM fatos WHERE origem_id=?)",
                               [(o, o) for o in {o for _, o in alvos}])
                db.execute("INSERT INTO eventos(tipo, quantidade, criado) VALUES ('esquecido', ?, ?)",
                           (len(alvos), time.time()))
                obrigacao = db.execute("INSERT INTO limpezas(criado) VALUES (?)", (time.time(),)).lastrowid
                self._queda("esquecer:antes_commit")
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        except sqlite3.Error as exc:
            return _falha(exc)
        self._queda("esquecer:apos_commit")
        self._limpar_wal()
        return Resultado(NOME, Desfecho.CONFIRMADO, {"encontrado": True, "esquecidos": len(alvos),
                                                     "exclusao": "confirmada",
                                                     "limpeza_fisica": self._estado_limpeza(obrigacao)},
                         evidencias=frozenset({"esquecimento"}))

    # ── I6/I8: limpeza física com obrigações identificadas ──
    def _estado_limpeza(self, obrigacao: int | None = None) -> str:
        """Estado VERDADEIRO lido do banco: a obrigação (ou todas) ainda existe → pendente."""
        try:
            if obrigacao is None:
                resta = _um(self.db.execute("SELECT COUNT(*) FROM limpezas"))[0]
            else:
                resta = _um(self.db.execute("SELECT COUNT(*) FROM limpezas WHERE id=?", (obrigacao,)))[0]
        except sqlite3.Error:
            return "desconhecida"
        return "pendente" if resta else "concluida"

    def _limpar_wal(self) -> None:
        """Só quita as obrigações que já existiam (comitadas) quando o checkpoint começou, e só se
        ele foi completo (busy=0 e todo o log copiado). Obrigação criada durante a limpeza fica.
        Ocupado, erro ou queda: nada é quitado."""
        try:
            cobertas = [i for (i,) in self.db.execute("SELECT id FROM limpezas").fetchall()]
            if not cobertas:
                return
            self._queda("limpeza:antes_checkpoint")
            self.db.execute(f"PRAGMA busy_timeout={ESPERA_LIMPEZA_MS}")
            try:
                ocupado, log, copiados = _um(self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)"))
            finally:
                self.db.execute(f"PRAGMA busy_timeout={ESPERA_TRAVA_MS}")
            if ocupado != 0 or log != copiados:
                self.db.executemany("UPDATE limpezas SET tentativas = tentativas + 1 WHERE id=?",
                                    [(i,) for i in cobertas])
                return
            self._queda("limpeza:apos_checkpoint")
            self.db.executemany("DELETE FROM limpezas WHERE id=?", [(i,) for i in cobertas])
            self.db.execute(f"PRAGMA busy_timeout={ESPERA_LIMPEZA_MS}")
            try:
                self.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()  # tira do WAL a própria quitação
            finally:
                self.db.execute(f"PRAGMA busy_timeout={ESPERA_TRAVA_MS}")
        except sqlite3.Error:
            return  # obrigações continuam no banco: estado reportado = pendente

    def recuperar(self) -> dict:
        """Ao abrir: integridade e retomada das obrigações de limpeza. A parte lógica não precisa
        de retomada: cada operação é uma transação (ou valeu inteira, ou nada valeu)."""
        integridade = _um(self.db.execute("PRAGMA quick_check"))[0]
        self._limpar_wal()
        return {"integridade": integridade, "limpeza_fisica": self._estado_limpeza()}

    def retomar_limpeza(self) -> str:
        if not self.aberto:
            return "indisponivel"
        self._limpar_wal()
        return self._estado_limpeza()

    # ── conferência somente leitura ──
    def verificar(self) -> dict:
        """Conferência sem escrita (conexão `mode=ro`). Obrigação de limpeza é estado, não erro."""
        con = self._conectar(somente_leitura=True)
        problemas: list[str] = []
        try:
            meta = dict(con.execute("SELECT chave, valor FROM meta").fetchall())
            if meta.get("esquema_versao") != str(VERSAO_ESQUEMA):
                problemas.append("versao_de_esquema")
            if meta.get("chave_impressao") != _impressao(self._chave):
                problemas.append("chave_divergente")
            if _um(con.execute("PRAGMA quick_check"))[0] != "ok":
                problemas.append("integridade")
            if con.execute("PRAGMA foreign_key_check").fetchall():
                problemas.append("referencia_quebrada")
            if _um(con.execute("SELECT COUNT(*) FROM origens o WHERE NOT EXISTS "
                               "(SELECT 1 FROM fatos f WHERE f.origem_id=o.id) AND NOT EXISTS "
                               "(SELECT 1 FROM tarefa_campos c WHERE c.origem_id=o.id)"))[0]:
                problemas.append("origem_sem_fato")
            exclusoes = {d for (d,) in con.execute("SELECT digest FROM exclusoes")}
            for valor, d in con.execute("SELECT valor, digest FROM fatos").fetchall():
                if d != self._digest(valor):
                    problemas.append("digest_inconsistente")
                if d in exclusoes:
                    problemas.append("fato_ativo_com_tombstone")
            pend = _um(con.execute("SELECT COUNT(*) FROM limpezas"))[0]
        finally:
            con.close()
        return {"problemas": sorted(set(problemas)), "pendencias": pend}
