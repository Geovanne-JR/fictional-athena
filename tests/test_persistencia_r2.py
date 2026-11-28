"""F01.2 r2 — os quatro bloqueadores do parecer (I3, I5, I6/I8, I7), como invariantes."""
import sqlite3
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from athena import persistencia as pe, privacidade as pv
from athena.resultado import Desfecho

import sinteticos as s

REG = s.registro()
CENARIO = Path(__file__).with_name("cenario_persistencia.py")


def _abrir(pasta, **kw):
    return pe.Armazem(pasta, REG, **kw)


def _gravar(a, chave, valor, origem=None, **kw):
    return a.gravar(chave, valor, origem=origem or f"anota {chave}: {valor}", turno="b2", **kw)


def _no_disco(pasta) -> bytes:
    return b"".join(p.read_bytes() for p in Path(pasta).iterdir() if p.is_file() and p.name != "chave.hmac")


def _origem(a, chave):
    return a.db.execute("SELECT o.id, o.turno, o.tipo, o.canal, o.texto_hmac FROM fatos f JOIN origens o "
                        "ON o.id=f.origem_id WHERE f.chave=?", (chave,)).fetchall()


# ═════════ I3 — proveniência independente intacta; exclusão só por referência ═════════
@pytest.mark.parametrize("esquecido,independente,origem_indep", [
    ("rosa", "rosa branca", "a flor observada foi rosa branca"),          # caso do parecer
    ("azul", "azul marinho", "a cor do carro era azul marinho"),
    ("xadrez", "xadrez rapido", "xadrez é o que ele joga; xadrez rapido"),
    ("Maria Flor", "flor", "flor de Maria Flor"),
])
def test_origem_de_fato_independente_nao_e_alterada(tmp_path, esquecido, independente, origem_indep):
    a = _abrir(tmp_path)
    _gravar(a, "preferencia", esquecido, f"minha preferência é {esquecido}")
    _gravar(a, "observacao", independente, origem_indep)
    antes = _origem(a, "observacao")
    assert a.esquecer("preferencia").confirmado
    recebidos = []
    assert a.entregar("observacao", recebidos.append).confirmado
    assert recebidos == [independente]
    assert _origem(a, "observacao") == antes                               # mesma linha, mesmo HMAC
    assert a.verificar()["problemas"] == []


def test_origens_dos_esquecidos_saem_por_referencia(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a, "jogo", "xadrez sintetico", apelidos=("passatempo",))
    _gravar(a, "outro_jogo", "XADREZ sintetico")                           # equivalente: mesma referência de valor
    _gravar(a, "cor", "azul sintetico")
    ids_alvo = [r[0] for r in _origem(a, "jogo") + _origem(a, "outro_jogo")]
    a.esquecer("passatempo")
    restantes = {i for (i,) in a.db.execute("SELECT id FROM origens")}
    assert not restantes & set(ids_alvo) and len(restantes) == 1           # só a origem da "cor"


# ═════════ I5 — ordem entre entrega e confirmação do esquecimento ═════════
def test_entrega_em_curso_atrasa_a_confirmacao_do_esquecimento(tmp_path):
    """Caso do parecer: a leitura pausa depois de achar o valor; outra instância esquece."""
    dentro, soltar, marcas = threading.Event(), threading.Event(), {}

    def pausa(ponto):
        if ponto == "entregar:dentro":
            dentro.set()
            soltar.wait(5)
    leitor = _abrir(tmp_path, queda=pausa)
    outro = _abrir(tmp_path)               # abrir também usa a trava: abre ANTES da entrega começar
    _gravar(leitor, "cor", "turquesa")
    recebido = []
    def consumir(valor):
        recebido.append(valor)
        marcas["entregue"] = time.monotonic()

    t = threading.Thread(target=leitor.entregar, args=("cor", consumir))
    t.start()
    assert dentro.wait(5)
    t2 = threading.Thread(target=lambda: marcas.update(r=outro.esquecer("cor"), confirmado=time.monotonic()))
    t2.start()
    time.sleep(0.3)
    assert "confirmado" not in marcas                                      # esquecimento esperando a entrega
    soltar.set()
    t.join(5)
    t2.join(5)
    assert recebido == ["turquesa"] and marcas["r"].confirmado
    assert marcas["entregue"] <= marcas["confirmado"]                       # entrega antes da confirmação
    assert leitor.entregar("cor", pytest.fail).dados == {"encontrado": False}


def test_esquecimento_confirmado_antes_impede_a_entrega(tmp_path):
    a, b = _abrir(tmp_path), _abrir(tmp_path)
    _gravar(a, "cor", "turquesa")
    assert b.esquecer("cor").confirmado
    recebido = []
    r = a.entregar("cor", recebido.append)
    assert r.confirmado and r.dados == {"encontrado": False} and recebido == []


def test_esquecimento_apos_commit_antes_do_retorno_publico(tmp_path):
    leitor, escritor = _abrir(tmp_path), _abrir(tmp_path)
    assert _gravar(leitor, "cor", "turquesa").confirmado
    ordem = []

    def consumir(valor):
        assert leitor.db.in_transaction
        ordem.append(valor)

    def ao_retornar(frame, evento, argumento):
        # Intercala outra conexão depois do COMMIT, antes de o chamador receber o Resultado.
        if evento == "return" and frame.f_code is pe.Armazem.entregar.__code__:
            assert not leitor.db.in_transaction
            assert escritor.esquecer("cor").dados["exclusao"] == "confirmada"
            ordem.append("esquecido")

    anterior = sys.getprofile()
    sys.setprofile(ao_retornar)
    try:
        r = leitor.entregar("cor", consumir)
    finally:
        sys.setprofile(anterior)
    assert ordem == ["turquesa", "esquecido"]
    assert r.confirmado and r.dados == {"encontrado": True}
    assert leitor.entregar("cor", pytest.fail).dados == {"encontrado": False}
    assert not hasattr(leitor, "ler")


def test_ordem_entre_processos(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a, "jogo", "xadrez sintetico")
    leitor = subprocess.Popen([sys.executable, "-I", str(CENARIO), str(tmp_path), "entregar_lento", "-"],
                              stdout=subprocess.PIPE, text=True)
    for _ in range(500):
        if (tmp_path / "dentro").exists():
            break
        time.sleep(0.01)
    assert (tmp_path / "dentro").read_text() == "xadrez sintetico"
    feito = {}
    t = threading.Thread(target=lambda: feito.update(r=a.esquecer("jogo"), em=time.time()))
    t.start()
    time.sleep(0.3)
    assert "r" not in feito                                                # outro processo ainda entregando
    (tmp_path / "soltar").write_text("1")
    t.join(10)
    saida, _ = leitor.communicate(timeout=10)
    assert saida.strip() == "encontrado" and feito["r"].confirmado
    assert float((tmp_path / "entregue_em").read_text()) <= feito["em"]
    assert a.entregar("jogo", pytest.fail).dados == {"encontrado": False}


def test_consumidor_que_falha_solta_a_trava_e_preserva_a_entrega_ja_feita(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a, "cor", "turquesa")

    recebidos = []

    def quebra(valor):
        recebidos.append(valor)
        raise RuntimeError("consumidor caiu")
    assert a.entregar("cor", quebra).desfecho == Desfecho.FALHOU
    assert recebidos == ["turquesa"]
    assert _abrir(tmp_path).esquecer("cor").confirmado                     # trava foi solta


def test_espera_esgotada_nao_confirma_esquecimento(tmp_path, monkeypatch):
    dentro, soltar = threading.Event(), threading.Event()

    def pausa(ponto):
        if ponto == "entregar:dentro":
            dentro.set()
            soltar.wait(5)
    leitor = _abrir(tmp_path, queda=pausa)
    _gravar(leitor, "cor", "turquesa")
    t = threading.Thread(target=lambda: leitor.entregar("cor", lambda v: None))
    t.start()
    assert dentro.wait(5)
    monkeypatch.setattr(pe, "ESPERA_TRAVA_MS", 200)
    con = pe.Armazem.__new__(pe.Armazem)        # instância com espera curta, sem esperar a abertura normal
    con.pasta, con.registro, con._queda, con.aberto = Path(tmp_path), REG, (lambda _p: None), True
    con.db = con._conectar()
    con._chave = leitor._chave
    r = con.esquecer("cor")
    soltar.set()
    t.join(5)
    recebidos = []
    assert r.desfecho == Desfecho.FALHOU and leitor.entregar("cor", recebidos.append).confirmado
    assert recebidos == ["turquesa"]


# ═════════ I6/I8 — obrigações de limpeza com identidade ═════════
@pytest.mark.parametrize("ponto", ["limpeza:antes_checkpoint", "limpeza:apos_checkpoint"])
def test_limpeza_de_um_escritor_nao_quita_a_obrigacao_do_outro(tmp_path, ponto):
    """Caso do parecer: enquanto W1 limpa, W2 esquece com um leitor ativo (checkpoint dele fica ocupado)."""
    w2 = _abrir(tmp_path)
    externo = {}

    def interferir(p):
        if p == ponto and "feito" not in externo:
            externo["feito"] = True
            leitor = sqlite3.connect(tmp_path / "memoria.db", isolation_level=None)
            leitor.execute("BEGIN")
            leitor.execute("SELECT COUNT(*) FROM fatos").fetchall()
            externo["leitor"] = leitor
            externo["r2"] = w2.esquecer("k2")
    w1 = _abrir(tmp_path, queda=interferir)
    _gravar(w1, "k1", "valor um sintetico")
    _gravar(w1, "k2", "valor dois sintetico")
    r1 = w1.esquecer("k1")
    r2 = externo["r2"]
    assert r2.dados["exclusao"] == "confirmada" and r2.dados["limpeza_fisica"] == "pendente"
    assert w1.verificar()["pendencias"] >= 1                               # a obrigação de W2 sobreviveu
    assert r1.dados["limpeza_fisica"] in ("concluida", "pendente")
    for x in (w1, w2):
        x.fechar()
    reaberto = _abrir(tmp_path)                                           # reinício com o leitor ainda ativo
    assert reaberto.ultima_recuperacao["limpeza_fisica"] == "pendente"
    externo["leitor"].rollback()
    externo["leitor"].close()
    assert reaberto.retomar_limpeza() == "concluida" and reaberto.verificar()["pendencias"] == 0
    reaberto.fechar()
    disco = _no_disco(tmp_path)
    assert b"valor um sintetico" not in disco and b"valor dois sintetico" not in disco


def test_falha_no_checkpoint_nao_quita(tmp_path):
    def erro(p):
        if p == "limpeza:antes_checkpoint":
            raise sqlite3.OperationalError("disk I/O error")
    a = _abrir(tmp_path, queda=erro)
    _gravar(a, "cor", "turquesa")
    r = a.esquecer("cor")
    assert r.dados["exclusao"] == "confirmada" and r.dados["limpeza_fisica"] == "pendente"
    assert a.verificar()["pendencias"] == 1


def test_quitacao_atrasada_apos_esvaziar_fila_preserva_obrigacao_nova(tmp_path):
    segundo = _abrir(tmp_path)
    leitor = sqlite3.connect(tmp_path / "memoria.db", isolation_level=None)
    marcador = "segundo item experimental"

    def intercalar(ponto):
        if ponto != "limpeza:apos_checkpoint":
            return
        # Outro limpador quita a primeira obrigação enquanto o primeiro ainda guarda seu ID.
        assert segundo.retomar_limpeza() == "concluida"
        assert segundo.verificar()["pendencias"] == 0
        assert _gravar(segundo, "dois", marcador).confirmado
        leitor.execute("BEGIN")
        leitor.execute("SELECT COUNT(*) FROM fatos").fetchall()
        novo = segundo.esquecer("dois")
        assert novo.dados["exclusao"] == "confirmada" and novo.dados["limpeza_fisica"] == "pendente"

    primeiro = _abrir(tmp_path, queda=intercalar)
    try:
        assert _gravar(primeiro, "um", "primeiro item").confirmado
        assert primeiro.esquecer("um").dados["limpeza_fisica"] == "concluida"
        primeiro.fechar()
        segundo.fechar()
        reaberto = _abrir(tmp_path)
        assert reaberto.ultima_recuperacao["limpeza_fisica"] == "pendente"
        assert reaberto.verificar()["pendencias"] == 1
        assert reaberto.entregar("dois", pytest.fail).dados == {"encontrado": False}
    finally:
        leitor.close()
    assert reaberto.retomar_limpeza() == "concluida"
    assert reaberto.verificar()["pendencias"] == 0
    reaberto.fechar()
    assert marcador.encode() not in _no_disco(tmp_path)


def test_queda_de_processo_no_meio_da_limpeza_com_dado_anterior(tmp_path):
    a = _abrir(tmp_path)
    _gravar(a, "cor", "turquesa")
    a.fechar()
    r = subprocess.run([sys.executable, "-I", str(CENARIO), str(tmp_path), "esquecer", "limpeza:apos_checkpoint"])
    assert r.returncode == 77
    b = _abrir(tmp_path)                                                    # recuperação retoma as duas obrigações
    assert b.ultima_recuperacao["limpeza_fisica"] == "concluida" and b.verificar()["pendencias"] == 0
    b.fechar()
    disco = _no_disco(tmp_path)
    assert b"xadrez sintetico" not in disco                    # o esquecido saiu dos arquivos
    recebidos = []
    assert _abrir(tmp_path).entregar("cor", recebidos.append).confirmado
    assert recebidos == ["turquesa"]   # o independente continua


# ═════════ I7 — a operação inteira num só contexto de proteção ═════════
@pytest.mark.parametrize("chave,valor,origem,apelidos", [
    ("marcador", "MARCADORSINTETICO", "minha api key: MARCADORSINTETICO", ()),         # caso do parecer
    ("wifi", "Hx9kq2Zz", "a senha do wifi é Hx9kq2Zz", ()),
    ("jogo", "xadrez sintetico", f"senha: {s.SENHA}", (s.SENHA,)),
    ("jogo", "xadrez sintetico", "anota", (s.CPF,)),
    ("jogo", "xadrez sintetico", f"meu cpf é {s.CPF}, anota o jogo", ()),            # documento só na origem
    (s.SENHA, "xadrez sintetico", f"senha: {s.SENHA}", ()),                          # segredo vira chave
    ("doc", "AB123456", "meu passaporte é AB123456", ()),
])
def test_protecao_vista_em_qualquer_campo_vale_para_a_operacao(tmp_path, chave, valor, origem, apelidos):
    a = _abrir(tmp_path)
    r = a.gravar(chave, valor, origem=origem, turno="b2", apelidos=apelidos)
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "dado_protegido"
    assert a.db.execute("SELECT COUNT(*) FROM fatos").fetchall()[0][0] == 0
    a.fechar()
    assert valor.encode() not in _no_disco(tmp_path)


@pytest.mark.parametrize("alvo", ["origem", "valor", "apelido", "chave"])
def test_falha_parcial_do_classificador_impede_o_commit(tmp_path, monkeypatch, alvo):
    campos = {"chave": "jogo", "valor": "xadrez sintetico", "origem": "anota meu jogo", "apelido": "passatempo"}
    original = pv.reconhecer

    def falha_em(texto, registro=None):
        if texto == campos[alvo]:
            raise RuntimeError("classificador quebrou neste campo")
        return original(texto, registro)
    monkeypatch.setattr(pv, "reconhecer", falha_em)
    a = _abrir(tmp_path)
    r = a.gravar(campos["chave"], campos["valor"], origem=campos["origem"], turno="b2", apelidos=(campos["apelido"],))
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "classificacao_falhou"
    assert a.db.execute("SELECT COUNT(*) FROM fatos").fetchall()[0][0] == 0


def test_falha_no_aprendizado_tambem_impede(tmp_path, monkeypatch):
    monkeypatch.setattr(pv.RegistroPrivacidade, "aprender", lambda self, t: (_ for _ in ()).throw(RuntimeError("x")))
    assert _gravar(_abrir(tmp_path), "jogo", "xadrez sintetico").motivo == "classificacao_falhou"


@pytest.mark.parametrize("origem", ["anota que meu jogo é xadrez sintetico", "o Fulano Silva pediu pra anotar"])
def test_controles_legitimos_continuam_gravando(tmp_path, origem):
    a = _abrir(tmp_path)
    assert _gravar(a, "jogo", "xadrez sintetico", origem).confirmado
    a.fechar()
    assert b"Fulano" not in _no_disco(tmp_path)                             # pessoal da origem não fica em claro


# ═════════ preservação: atomicidade, tombstones e chave depois de tudo ═════════
def test_atomicidade_tombstones_e_chave_preservados(tmp_path):
    a = _abrir(tmp_path)
    impressao = a.db.execute("SELECT valor FROM meta WHERE chave='chave_impressao'").fetchall()[0][0]
    _gravar(a, "k1", "valor um sintetico")
    a.esquecer("k1")
    assert _gravar(a, "k9", "VALOR um sintetico").motivo == "valor_esquecido"
    a.fechar()
    b = _abrir(tmp_path)
    assert b.db.execute("SELECT valor FROM meta WHERE chave='chave_impressao'").fetchall()[0][0] == impressao
    assert b.db.execute("SELECT COUNT(*) FROM exclusoes").fetchall()[0][0] == 1
    assert b.verificar() == {"problemas": [], "pendencias": 0}
