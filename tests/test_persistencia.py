"""F01.2 — persistência canônica (SQLite unificado), invariantes I1–I8. Pastas temporárias,
valores sintéticos, quedas reais de processo onde importa. Sem rede, sem modelo."""
import hashlib
import sqlite3
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from athena import persistencia as pe, privacidade as pv
from athena.resultado import Desfecho

import sinteticos as s

REG = s.registro()
VALOR, ORIGEM = "xadrez sintetico", "anota que meu jogo é xadrez sintetico"
CENARIO = Path(__file__).with_name("cenario_persistencia.py")


def _abrir(pasta, **kw):
    return pe.Armazem(pasta, REG, **kw)


def _gravar(a, chave="jogo", valor=VALOR, origem=ORIGEM, **kw):
    return a.gravar(chave, valor, origem=origem, turno="a1", **kw)


def _no_disco(pasta) -> bytes:
    return b"".join(p.read_bytes() for p in Path(pasta).iterdir() if p.is_file() and p.name != "chave.hmac")


def _cair(pasta, op, ponto):
    r = subprocess.run([sys.executable, "-I", str(CENARIO), str(pasta), op, ponto], capture_output=True, text=True)
    return r.returncode, r.stdout.strip()


def _valor(armazem, chave):
    recebidos = []
    r = armazem.entregar(chave, recebidos.append)
    assert r.confirmado and r.dados == {"encontrado": bool(recebidos)}
    return recebidos[0] if recebidos else None


# ═════════ I1 — atomicidade de fato e proveniência ═════════
def test_gravar_ler_com_proveniencia_estruturada(tmp_path):
    # Divergência registrada (r2): a origem não guarda mais texto livre, só turno/tipo/canal + HMAC.
    a = _abrir(tmp_path)
    r = _gravar(a, origem=f"o Fulano Silva pediu: anota que meu jogo é {VALOR}")
    assert r.desfecho == Desfecho.CONFIRMADO and r.evidencias == {"gravacao"}
    assert _valor(a, "jogo") == VALOR
    colunas = [c[1] for c in a.db.execute("PRAGMA table_info(origens)").fetchall()]
    assert "texto" not in colunas and {"turno", "tipo", "canal", "texto_hmac"} <= set(colunas)
    assert a.verificar() == {"problemas": [], "pendencias": 0}
    a.fechar()
    assert b"Fulano" not in _no_disco(tmp_path) and b"pediu" not in _no_disco(tmp_path)


@pytest.mark.parametrize("ponto,fica", [("gravar:apos_origem", False), ("gravar:antes_commit", False),
                                        ("gravar:apos_commit", True)])
def test_queda_real_na_gravacao_nao_deixa_registro_parcial(tmp_path, ponto, fica):
    assert _cair(tmp_path, "gravar", ponto)[0] == 77
    a = _abrir(tmp_path)
    assert (_valor(a, "jogo") == VALOR) is fica
    n_fatos, n_origens = a.db.execute("SELECT (SELECT COUNT(*) FROM fatos), (SELECT COUNT(*) FROM origens)").fetchall()[0]
    assert n_fatos == n_origens == (1 if fica else 0)          # nada de origem sem fato nem fato sem origem
    assert a.verificar()["problemas"] == []


@pytest.mark.parametrize("erro", [RuntimeError("queda"), sqlite3.OperationalError("database or disk is full")])
@pytest.mark.parametrize("ponto", ["gravar:apos_origem", "gravar:antes_commit"])
def test_falha_no_meio_da_gravacao_desfaz_e_nao_confirma(tmp_path, ponto, erro):
    def cair(nome):
        if nome == ponto:
            raise erro
    a = _abrir(tmp_path, queda=cair)
    if isinstance(erro, sqlite3.Error):
        r = _gravar(a)
        assert r.desfecho == Desfecho.FALHOU and r.motivo == "armazenamento"      # I8: falha explícita
    else:
        with pytest.raises(RuntimeError):
            _gravar(a)
    assert a.db.execute("SELECT COUNT(*) FROM origens").fetchall()[0][0] == 0
    assert _valor(a, "jogo") is None


# ═════════ I2 — fonte única de verdade ═════════
def test_um_unico_armazenamento(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a, apelidos=("jogo preferido",))
    a.esquecer("jogo")
    tabelas = {n for (n,) in a.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"meta", "origens", "fatos", "apelidos", "exclusoes", "eventos", "limpezas"} <= tabelas  # r2: obrigações com id
    a.fechar()
    assert {p.name for p in tmp_path.iterdir()} <= {"memoria.db", "memoria.db-wal", "memoria.db-shm", "chave.hmac"}


# ═════════ I3 — esquecimento: tombstone, equivalentes, duplicatas e apelidos ═════════
def test_esquecer_alcanca_equivalentes_e_preserva_independentes(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a, "jogo", "Xadrez Sintetico", "meu jogo é Xadrez Sintetico", apelidos=("jogo preferido",))
    _gravar(a, "passatempo", "xadrez   sintetico", "passatempo: xadrez sintetico")    # duplicata equivalente
    _gravar(a, "cor", "azul sintetico", "minha cor é azul sintetico")                  # independente
    _gravar(a, "esporte", "xadrez sintetico rapido", "esporte: xadrez sintetico rapido")  # só parecido
    r = a.esquecer("jogo preferido")                                                     # pelo apelido
    assert r.confirmado and r.dados["esquecidos"] == 2 and r.dados["exclusao"] == "confirmada"
    for chave in ("jogo", "jogo preferido", "passatempo"):
        assert a.entregar(chave, pytest.fail).dados == {"encontrado": False}
    assert _valor(a, "cor") == "azul sintetico"
    assert _valor(a, "esporte") == "xadrez sintetico rapido"      # correspondência incerta não apaga
    # Divergência registrada (r2): as origens dos esquecidos saem por REFERÊNCIA; as demais ficam intactas.
    assert a.db.execute("SELECT COUNT(*) FROM origens").fetchall()[0][0] == 2
    assert a.verificar()["problemas"] == []


def test_valor_esquecido_nao_e_regravado_nem_apos_reinicio(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a)
    a.esquecer("jogo")
    assert _gravar(a, "outra", "XADREZ  sintetico").motivo == "valor_esquecido"
    a.fechar()
    b = _abrir(tmp_path)
    assert _gravar(b, "mais_uma", VALOR).motivo == "valor_esquecido"


def test_tombstone_preservado_e_sem_valor_em_claro(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a, "jogo", VALOR)
    _gravar(a, "cor", "azul sintetico", "cor azul sintetico")
    a.esquecer("jogo")
    a.esquecer("cor")
    assert a.db.execute("SELECT COUNT(*) FROM exclusoes").fetchall()[0][0] == 2
    a.fechar()
    disco = _no_disco(tmp_path)
    assert VALOR.encode() not in disco and b"azul sintetico" not in disco


@pytest.mark.parametrize("ponto,esquecido", [("esquecer:apos_tombstone", False), ("esquecer:antes_commit", False),
                                             ("esquecer:apos_commit", True), ("limpeza:antes_checkpoint", True),
                                             ("limpeza:apos_checkpoint", True)])
def test_queda_real_no_esquecimento(tmp_path, ponto, esquecido):
    assert _cair(tmp_path, "esquecer", ponto)[0] == 77
    a = _abrir(tmp_path)                                  # recuperação ao abrir
    assert (_valor(a, "jogo") is None) is esquecido
    if esquecido:
        assert a.ultima_recuperacao["limpeza_fisica"] == "concluida" and a.verificar()["pendencias"] == 0
        a.fechar()
        assert VALOR.encode() not in _no_disco(tmp_path)  # a limpeza retomada tirou o valor dos arquivos
    else:
        assert a.db.execute("SELECT COUNT(*) FROM exclusoes").fetchall()[0][0] == 0


# ═════════ I4 — identidade da chave HMAC ═════════
def test_primeira_inicializacao_concorrente_tem_uma_chave_so(tmp_path):
    procs = [subprocess.Popen([sys.executable, "-I", str(CENARIO), str(tmp_path), "init", "-"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(6)]
    saidas = [p.communicate(timeout=60) for p in procs]
    assert all(p.returncode == 0 for p in procs), [e for _, e in saidas]
    assert len({o.strip() for o, _ in saidas}) == 1                    # todos viram a mesma chave
    assert not (tmp_path / "chave.hmac.tmp").exists()
    assert _abrir(tmp_path).verificar()["problemas"] == []


@pytest.mark.parametrize("estrago", ["ausente", "truncada", "divergente"])
def test_chave_ausente_truncada_ou_divergente_fecha_e_nao_regenera(tmp_path, estrago):
    a = _abrir(tmp_path)
    _gravar(a)
    a.esquecer("jogo")
    a.fechar()
    chave = tmp_path / "chave.hmac"
    if estrago == "ausente":
        chave.unlink()
    elif estrago == "truncada":
        chave.write_bytes(chave.read_bytes()[:10])
    else:
        chave.write_bytes(bytes(32))
    antes = chave.read_bytes() if chave.exists() else None
    with pytest.raises(pe.ErroArmazem):
        _abrir(tmp_path)
    assert (chave.read_bytes() if chave.exists() else None) == antes   # nada regenerado


@pytest.mark.parametrize("ponto", ["init:apos_chave", "init:antes_commit"])
def test_queda_entre_criar_a_chave_e_ancorar_no_banco(tmp_path, ponto):
    codigo, _ = _cair(tmp_path, "init", ponto)
    assert codigo == 77 and (tmp_path / "chave.hmac").exists()
    a = _abrir(tmp_path)                       # banco vazio, nada ancorado: adota o arquivo existente
    impressao = a.db.execute("SELECT valor FROM meta WHERE chave='chave_impressao'").fetchall()[0][0]
    assert impressao == pe._impressao((tmp_path / "chave.hmac").read_bytes())
    assert _gravar(a).confirmado


def test_banco_com_dados_sem_impressao_nao_abre(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a)
    a.db.execute("DELETE FROM meta WHERE chave='chave_impressao'")
    a.fechar()
    with pytest.raises(pe.ErroArmazem):
        _abrir(tmp_path)


def test_impressao_nao_revela_a_chave(tmp_path):
    a = _abrir(tmp_path)
    chave = (tmp_path / "chave.hmac").read_bytes()
    impressao = a.db.execute("SELECT valor FROM meta WHERE chave='chave_impressao'").fetchall()[0][0]
    assert chave.hex() not in impressao and hashlib.sha256(chave).hexdigest() != impressao


# ═════════ I5 — leitura e concorrência ═════════
def test_concorrencia_leitor_nunca_ve_valor_ja_esquecido(tmp_path):
    escritor, leitor = _abrir(tmp_path), _abrir(tmp_path)
    esquecidos, violacoes, erros, fim = [], [], [], threading.Event()

    def ler():
        try:
            while not fim.is_set():
                for k in list(esquecidos):
                    assert leitor.entregar(k, violacoes.append).confirmado
        except Exception as exc:  # noqa: BLE001
            erros.append(repr(exc))

    t = threading.Thread(target=ler)
    t.start()
    for i in range(40):
        assert _gravar(escritor, f"k{i}", f"valor sintetico {i}", f"anota valor sintetico {i}").confirmado
        assert escritor.esquecer(f"k{i}").confirmado
        esquecidos.append(f"k{i}")
    fim.set()
    t.join()
    assert erros == [] and violacoes == [] and escritor.verificar()["problemas"] == []


# ═════════ I6 — exclusão lógica × limpeza física ═════════
def test_leitor_externo_barra_checkpoint_e_pendencia_e_retomada(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a)
    externo = sqlite3.connect(tmp_path / "memoria.db", isolation_level=None)
    externo.execute("BEGIN")
    externo.execute("SELECT COUNT(*) FROM fatos").fetchall()           # segura um snapshot
    r = a.esquecer("jogo")
    assert r.dados["exclusao"] == "confirmada" and r.dados["limpeza_fisica"] == "pendente"
    assert a.entregar("jogo", pytest.fail).dados == {"encontrado": False}                 # lógico já vale
    assert a.verificar()["pendencias"] == 1
    a.fechar()
    b = _abrir(tmp_path)                                                # reinício com o leitor ainda preso
    assert b.ultima_recuperacao["limpeza_fisica"] == "pendente"
    externo.rollback()
    externo.close()
    assert b.retomar_limpeza() == "concluida" and b.verificar()["pendencias"] == 0
    b.fechar()
    assert VALOR.encode() not in _no_disco(tmp_path)


# ═════════ I7 — privacidade na fronteira de escrita ═════════
@pytest.mark.parametrize("chave,valor,apelidos", [
    ("documento", s.CPF, ()), ("wifi", f"senha: {s.SENHA}", ()), ("contato", s.TELEFONE, ()),
    ("email", s.EMAIL, ()), ("apelido", "Fufu", ()), ("jogo", VALOR, ("Fulaninho",)), ("Fulano Silva", "azul", ()),
])
def test_dado_protegido_nao_e_gravado_como_fato(tmp_path, chave, valor, apelidos):
    a = _abrir(tmp_path)
    r = a.gravar(chave, valor, origem="x", turno="a1", apelidos=apelidos)
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "dado_protegido"
    a.fechar()
    disco = _no_disco(tmp_path)
    assert valor.encode() not in disco or valor == VALOR


def test_falha_de_classificacao_recusa_a_gravacao(tmp_path, monkeypatch):
    a = _abrir(tmp_path)
    monkeypatch.setattr(pv, "reconhecer", lambda *x, **k: (_ for _ in ()).throw(RuntimeError("x")))
    assert _gravar(a).motivo == "classificacao_falhou"
    assert a.db.execute("SELECT COUNT(*) FROM fatos").fetchall()[0][0] == 0


@pytest.mark.parametrize("turno", ["Fulano Silva", "", "x" * 40, "ZZ"])
def test_turno_so_aceita_identificador(tmp_path, turno):
    assert _abrir(tmp_path).gravar("jogo", VALOR, origem=ORIGEM, turno=turno).motivo == "campos_invalidos"


# ═════════ I8 — falha explícita ═════════
def test_armazem_fechado_e_indisponivel(tmp_path):
    a = _abrir(tmp_path)
    a.fechar()
    for r in (_gravar(a), a.entregar("jogo", pytest.fail), a.esquecer("jogo")):
        assert r.desfecho == Desfecho.INDISPONIVEL and not r.confirmado


def test_ausencia_verificada_e_diferente_de_falha(tmp_path):
    a = _abrir(tmp_path)
    r = a.entregar("nao_existe", pytest.fail)
    assert r.confirmado and r.dados == {"encontrado": False}


def test_erro_de_armazenamento_no_esquecimento_nao_confirma(tmp_path):
    def cair(nome):
        if nome == "esquecer:antes_commit":
            raise sqlite3.OperationalError("disk I/O error")
    a = _abrir(tmp_path)
    _gravar(a)
    a._queda = cair
    r = a.esquecer("jogo")
    assert r.desfecho == Desfecho.FALHOU and _valor(a, "jogo") == VALOR


# ═════════ conferência somente leitura ═════════
def test_verificar_nao_escreve(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a)
    a.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    antes = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    assert a.verificar()["problemas"] == []
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()} == antes


def test_verificar_detecta_inconsistencia_sem_corrigir(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a)
    a.db.execute("UPDATE fatos SET valor='adulterado'")         # alteração por fora da API
    assert "digest_inconsistente" in a.verificar()["problemas"]
    assert a.db.execute("SELECT valor FROM fatos").fetchall()[0][0] == "adulterado"
