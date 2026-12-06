"""Operação Argos II — regressões das correções (docs/argos/ARGOS_II.md). Cada teste FALHA na árvore 7dd1129 e passa
aqui (prova inversa registrada). Sintético; sem rede; sem modelo; sem microfone."""
import sqlite3
import threading
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import sinteticos as s
from athena import servidor
from athena import persistencia
from athena.persistencia import Armazem, ErroArmazem

# tolerante só para a PROVA INVERSA na árvore antiga (onde o marcador não existia): cada teste falha pelo motivo dele
marcador_de_troca = getattr(persistencia, "marcador_de_troca",
                            lambda p: __import__("pathlib").Path(p).parent / f".{__import__('pathlib').Path(p).name}.troca.json")
from test_ariadne import criar, tarefas
from test_restauracao import TURNO, bk, rs
from test_servidor import BEARER, HOSTS, TOKEN, CerebroFalso

ORIGEM = {"Origin": "https://pc.tail1234.ts.net"}


# ══════════════ A · ARG-28 sessões web individuais, revogáveis, em RAM ══════════════
@pytest.fixture
def app_srv(tmp_path):
    import dataclasses

    from athena import nucleo
    from athena.config import carregar
    a = nucleo.Athena(dataclasses.replace(carregar(), pasta_dados=tmp_path, ferramentas_ativas=False))
    a.cerebro = CerebroFalso()
    return servidor.criar_app(a, TOKEN, HOSTS, aquecer=False), a


def _entrar(c):
    r = c.post("/api/entrar", json={"token": TOKEN}, headers=ORIGEM)
    assert r.status_code == 204
    return r.headers["set-cookie"].split(";")[0].split("=", 1)[1]


def _com(c, sid):
    c.cookies.set(servidor.COOKIE, sid)
    return c


def test_a_sair_revoga_no_servidor_e_o_cookie_antigo_nao_volta(app_srv):
    app, _ = app_srv
    with TestClient(app) as c:
        sid = _entrar(c)
        assert _com(c, sid).get("/api/historico").status_code == 200
        assert c.post("/api/sair", headers=ORIGEM).status_code == 204
        assert _com(c, sid).get("/api/historico").status_code == 401             # replay do cookie: recusado


def test_a_sessoes_sao_individuais_e_a_revogacao_global_alcanca_todas(app_srv):
    app, _ = app_srv
    with TestClient(app) as c:
        s1, s2 = _entrar(c), _entrar(c)
        assert s1 != s2 and len(s1) >= 43 and len(s2) >= 43                    # 256 bits, opacos
        _com(c, s1).post("/api/sair", headers=ORIGEM)
        assert _com(c, s2).get("/api/historico").status_code == 200             # sair é INDIVIDUAL
        s3 = _entrar(c)
        assert _com(c, s3).post("/api/sair_de_todos", headers=ORIGEM).json()["revogadas"] == 2
        for sid in (s2, s3):
            assert _com(c, sid).get("/api/historico").status_code == 401


def test_a_reinicio_invalida_e_expiracao_recusa(app_srv):
    app, a = app_srv
    with TestClient(app) as c:
        sid = _entrar(c)
        app.state.sessoes.relogio = lambda: time.monotonic() + servidor.COOKIE_DIAS * 86400 + 1
        assert _com(c, sid).get("/api/historico").status_code == 401             # expirou
        sid2 = _entrar(c)
    novo = servidor.criar_app(a, TOKEN, HOSTS, aquecer=False)                  # "reinício" do servidor
    with TestClient(novo) as c2:
        assert _com(c2, sid2).get("/api/historico").status_code == 401


def test_a_websocket_aberto_e_fechado_ao_revogar_e_nao_admite_mais_nada(app_srv):
    app, _ = app_srv
    with TestClient(app) as c:
        sid = _entrar(c)
        with _com(c, sid).websocket_connect("/ws", headers=ORIGEM) as ws:
            assert ws.receive_json()["tipo"] == "pronta"
            with TestClient(app) as outro:
                assert _com(outro, sid).post("/api/sair", headers=ORIGEM).status_code == 204
            with pytest.raises(WebSocketDisconnect):                            # fechada: nem "pong" volta
                ws.send_json({"tipo": "ping"})
                ws.receive_json()


def test_a_bearer_continua_valendo_e_a_revogacao_global_fecha_sua_conexao(app_srv):
    app, _ = app_srv
    with TestClient(app) as c:
        assert c.get("/api/historico", headers=BEARER).status_code == 200
        with c.websocket_connect("/ws", headers={**BEARER, **ORIGEM}) as ws:
            assert ws.receive_json()["tipo"] == "pronta"
            sid = _entrar(c)
            _com(c, sid).post("/api/sair_de_todos", headers=ORIGEM)
            with pytest.raises(WebSocketDisconnect):
                ws.send_json({"tipo": "ping"})
                ws.receive_json()


# ══════════════ B · ARG-25 exclusão persistente de tarefas ══════════════
def _backup(t, tmp_path, nome="bk"):
    t.arm.fechar()
    pasta = __import__("pathlib").Path(bk.fazer_backup(t.arm.pasta, tmp_path / nome)["pasta"])
    return pasta


def test_b_restaurar_backup_anterior_nao_devolve_tarefa_apagada(tmp_path):
    t = tarefas(tmp_path)
    criar(t, "revisar rascunho")
    backup = _backup(t, tmp_path)
    t = tarefas(tmp_path)                                         # "reinício"
    assert t.apagar("#1").confirmado
    t.arm.fechar()
    rel = rs.restaurar(backup, tmp_path / "m", [])
    assert rel["tarefas_removidas"] == 1 and rel["situacao"] == "publicada"
    t = tarefas(tmp_path)
    assert t.arm.db.execute("SELECT COUNT(*) FROM tarefas").fetchone()[0] == 0


def test_b_tarefa_nova_de_mesmo_titulo_nao_e_bloqueada_nem_some_na_restauracao(tmp_path):
    t = tarefas(tmp_path)
    criar(t, "revisar rascunho")
    backup = _backup(t, tmp_path)
    t = tarefas(tmp_path)
    t.apagar("#1")
    assert criar(t, "revisar rascunho").confirmado                  # mesmo título: OUTRA identidade
    t.arm.fechar()
    bk2 = __import__("pathlib").Path(bk.fazer_backup(tmp_path / "m", tmp_path / "bk2")["pasta"])
    rs.restaurar(bk2, tmp_path / "m", [])                           # a nova sobrevive
    t = tarefas(tmp_path)
    assert [r[0] for r in t.arm.db.execute("SELECT titulo FROM tarefas")] == ["revisar rascunho"]
    t.arm.fechar()
    rs.restaurar(backup, tmp_path / "m", [], aceitar_atual_ilegivel=False)   # o backup VELHO: a velha não volta
    t = tarefas(tmp_path)
    assert t.arm.db.execute("SELECT COUNT(*) FROM tarefas").fetchone()[0] == 0 or \
        t.arm.db.execute("SELECT id FROM tarefas").fetchall() != [(1,)]


def test_b_tombstone_sem_titulo_e_nao_bloqueia_fato_de_mesmo_texto(tmp_path):
    t = tarefas(tmp_path)
    criar(t, "gosto de xadrez")
    t.apagar("#1")
    linhas = t.arm.db.execute("SELECT digest, normalizacao FROM exclusoes").fetchall()
    assert [n for _, n in linhas] == ["tarefa-v1"] and b"xadrez" not in b"".join(bytes(d) for d, _ in linhas)
    assert t.arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno=TURNO).confirmado


# ══════════════ C · ARG-24/27 troca da restauração recuperável ══════════════
PONTOS = ["troca:marcador_gravado", "troca:anterior_guardado", "troca:banco_publicado", "troca:chave_publicada"]


def _cenario(tmp_path):
    m = tmp_path / "m"
    arm = Armazem(m, s.registro())
    arm.gravar_fato("prefiro chá verde", origem="anota que prefiro chá verde", turno=TURNO)
    arm.fechar()
    backup = __import__("pathlib").Path(bk.fazer_backup(m, tmp_path / "bk")["pasta"])
    arm = Armazem(m, s.registro())
    r = arm.esquecer_fato("prefiro chá verde")
    assert r.confirmado and r.dados.get("encontrado", True) is not False
    arm.fechar()
    return m, backup


@pytest.mark.parametrize("ponto", PONTOS)
def test_c_queda_na_troca_nao_abre_banco_vazio_e_retomar_preserva_o_esquecimento(tmp_path, ponto):
    m, backup = _cenario(tmp_path)

    def cair(p):
        if p == ponto:
            raise KeyboardInterrupt("queda simulada")
    with pytest.raises(KeyboardInterrupt):
        rs.restaurar(backup, m, [], _queda=cair)
    assert marcador_de_troca(m).exists()
    with pytest.raises(ErroArmazem, match="restauração incompleta"):
        Armazem(m, s.registro())                                   # nada de banco vazio no lugar canônico
    assert rs.restaurar(None, m, [], retomar=True)["situacao"] == "publicada"
    assert rs.restaurar(None, m, [], retomar=True) == {"situacao": "nada_a_retomar"}   # idempotente
    arm = Armazem(m, s.registro())
    assert arm.db.execute("SELECT COUNT(*) FROM fatos").fetchone()[0] == 0          # o esquecido não voltou
    arm.fechar()


def test_c_estado_inconsistente_e_recusado_e_o_marcador_fica(tmp_path):
    m, backup = _cenario(tmp_path)

    def cair(p):
        if p == "troca:banco_publicado":
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        rs.restaurar(backup, m, [], _queda=cair)
    (m / "memoria.db").unlink()                                    # alguém mexeu à mão: arranjo não previsto
    with pytest.raises(SystemExit, match="inconsistente"):
        rs.restaurar(None, m, [], retomar=True)
    assert marcador_de_troca(m).exists()


def test_c_copia_adulterada_entre_conferir_e_publicar_e_recusada(tmp_path):
    m, backup = _cenario(tmp_path)
    antes = (m / "memoria.db").read_bytes()

    def adulterar(p):
        if p == "preparo:copiado":
            prep = next(tmp_path.glob(".restaurando-m-*"))
            (prep / "chave.hmac").write_bytes(b"x" * 32)
    with pytest.raises(SystemExit):
        rs.restaurar(backup, m, [], _queda=adulterar)
    assert not marcador_de_troca(m).exists() and (m / "memoria.db").read_bytes() == antes


# ══════════════ D · ARG-22 endereço recebido × domínio ══════════════
@pytest.mark.parametrize("frase, problema", [
    ("Fonte: https://jornal-ficticio.com.br/noticia-a", False),
    ("Fonte: https://JORNAL-FICTICIO.com.br/noticia-a#topo", False),
    ("Está em https://jornal-ficticio.com.br/noticia-a.", False),
    ("Fonte: https://jornal-ficticio.com.br/noticia-b", True),
    ("Veja [link](https://jornal-ficticio.com.br/noticia-b).", True),
    ("veja jornal-ficticio.com.br/noticia-b para mais", True),
    ("Fonte: https://www.jornal-ficticio.com.br/noticia-a", True),             # www é outro endereço
    ("Fonte: https://jornal-ficticio.com.br/noticia-a?pagina=2", True),        # query inventada
    ("segundo o jornal-ficticio.com.br, choveu", False),                       # domínio em prosa/atribuição
    ("exemplo: https://example.com/api/v1/x", False),                          # exemplo técnico reservado
])
def test_d_link_com_caminho_so_passa_se_o_endereco_foi_recebido(frase, problema):
    from athena.resultado import Desfecho, FontesDoTurno, Resultado
    f = FontesDoTurno()
    f.registrar(Resultado("buscar_web", Desfecho.CONFIRMADO,
                          {"resultados": [{"url": "https://jornal-ficticio.com.br/noticia-a", "titulo": "A"}]},
                          evidencias=frozenset({"busca"})))
    assert bool(f.problemas(frase)) is problema


# ══════════════ E · voz, iniciativa e Code (isolados, não integrados) ══════════════
def test_e_barge_in_atrasado_nao_interrompe_a_fala_de_outro_turno():
    from athena.voz import ReprodutorSimulado, SintetizadorSimulado, Voz
    v = Voz(SintetizadorSimulado(), ReprodutorSimulado())
    v.novo_turno("s", "tB")
    v.falar("s", "tB", ["oi", "tudo bem"])
    assert v.interromper("usuario_falou", sessao="s", turno="tA") is False      # viu a fala do turno A
    assert v.estado.turno == "tB" and v.estado.na_fila == 2
    assert v.interromper("usuario_falou", sessao="s", turno="tB") is True


def test_e_encerrar_repetido_nao_diz_sucesso_com_o_trabalhador_preso():
    from athena.voz import Audio, ReprodutorSimulado, Voz
    solta, entrou = threading.Event(), threading.Event()

    class Teimoso:
        nome = "teimoso"

        def sintetizar(self, texto, estilo, cancelar):
            entrou.set()
            solta.wait(5)                                          # ignora o cancelamento
            return Audio(b"\x00\x00" * 160, 16000)
    v = Voz(Teimoso(), ReprodutorSimulado())
    v.iniciar()
    v.novo_turno("s", "t1")
    v.falar("s", "t1", ["oi"])
    assert entrou.wait(5)
    assert v.encerrar(0) is False and v.encerrar(0) is False      # antes: a 2ª dizia True
    solta.set()
    assert v.encerrar(5) is True


def test_e_iniciativa_parametros_congelados_e_pare_nao_revoga_consentimento_novo():
    from athena import iniciativa as ini
    p = ini.PortaoDeIniciativa()
    p.consentir(ini.FONTE_TAREFAS, "tarefas_abertas")
    params = {"n": 2}
    sinal = ini.Sinal(ini.FONTE_TAREFAS, "tarefas_abertas", "k", 0.0, 3600, parametros=params)
    assert p.admitir(sinal, 1.0) == "aceito"
    params.clear()                                                  # o chamador mexe depois
    ctx = ini.Contexto(conexao="c1", revisao=1, hora_local=12)
    cand = p.proxima(ctx, 2.0)
    assert isinstance(cand, ini.Candidata), cand
    cartao = p.apresentar(cand, ctx, 2.0)
    assert isinstance(cartao, ini.Cartao) and "2" in cartao.texto
    real, armado = p._trava, {"vez": False}

    class TravaEspia:                     # outra thread age no INSTANTE em que o `pare` solta a trava
        def __enter__(self):
            return real.__enter__()

        def __exit__(self, *a):
            r = real.__exit__(*a)
            if armado["vez"]:
                armado["vez"] = False
                p.revogar(ini.FONTE_TAREFAS)                         # alguém revogou…
                p.consentir(ini.FONTE_TAREFAS, "tarefas_abertas")    # …e consentiu de novo
            return r
    p._trava = TravaEspia()
    armado["vez"] = True
    p.pare(cartao)
    p._trava = real
    assert p.resumo()["consentimentos"] == 1                        # o consentimento NOVO sobreviveu


def test_e_code_turno_encerrado_nao_concede_nem_entrega(tmp_path):
    from athena.code_servico import ServicoDeCodigo
    r = tmp_path / "proj"
    r.mkdir()
    (r / "a.py").write_text("x = 1\n", encoding="utf-8")
    sv = ServicoDeCodigo(s.registro(), relogio=lambda: 0.0)
    base = {"versao": 1, "turno": "t1", "finalidade": "entender"}
    c = sv.atender({**base, "operacao": "conceder", "raiz": str(r), "operacoes": ["ler"],
                    "escopos": [{"caminho": "", "tipo": "subarvore"}]})["concessao"]
    assert sv.atender({**base, "operacao": "encerrar_turno"})["ok"]
    assert sv.atender({**base, "operacao": "ler", "concessao": c, "arquivo": "a.py"})["ok"] is False
    assert sv.atender({**base, "operacao": "conceder", "raiz": str(r), "operacoes": ["ler"],
                       "escopos": [{"caminho": "", "tipo": "subarvore"}]}) == {"ok": False, "erro": "turno_encerrado"}


# ══════════════ F · ARG-37 a camada de turno do portão tem teste PRÓPRIO (mutante M1 deixa de sobreviver) ══════════════
@pytest.mark.parametrize("ctx", [None, "lixo", 0])
def test_f_portao_recusa_efeito_sem_contexto_de_turno_com_erro_tipado(ctx):
    from athena import rede
    with pytest.raises(rede.ErroPortao):
        with rede._admitir(ctx, "busca"):
            pytest.fail("efeito admitido sem turno")


# ══════════════ Revisão do Codex (refutação) — cada cenário dele vira regressão ══════════════
def test_r1_retomar_nao_libera_banco_antigo_da_mesma_chave_colocado_no_lugar(tmp_path):
    t = tarefas(tmp_path)
    criar(t, "revisar rascunho")
    backup = _backup(t, tmp_path)
    t = tarefas(tmp_path)
    t.apagar("#1")
    t.arm.fechar()

    def cair(p):
        if p == "troca:chave_publicada":
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        rs.restaurar(backup, tmp_path / "m", [], _queda=cair)
    (tmp_path / "m" / "memoria.db").write_bytes((backup / "memoria.db").read_bytes())   # "recuperação manual" errada
    with pytest.raises(SystemExit, match="não é a preparada"):
        rs.restaurar(None, tmp_path / "m", [], retomar=True)
    assert marcador_de_troca(tmp_path / "m").exists()                                     # nada liberado


def test_r2_conflito_e_detectado_antes_de_mover_qualquer_arquivo(tmp_path):
    m, backup = _cenario(tmp_path)

    def cair(p):
        if p == "troca:marcador_gravado":
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        rs.restaurar(backup, m, [], _queda=cair)
    import json as _json
    lado = tmp_path / _json.loads(marcador_de_troca(m).read_text(encoding="utf-8"))["lado"]
    lado.mkdir()
    (lado / "chave.hmac").write_bytes(b"duplicata")                     # só UM dos dois tem duplicata
    antes = sorted(p.name for p in m.iterdir())
    with pytest.raises(SystemExit, match="inconsistente"):
        rs.restaurar(None, m, [], retomar=True)
    assert sorted(p.name for p in m.iterdir()) == antes                 # nenhum arquivo foi movido


def _receber_com_prazo(ws, prazo_s):
    """Lê UMA mensagem numa thread: ("fechou", None) | ("msg", m) | ("prazo", None). Teste nunca trava."""
    saida = {}

    def ler():
        try:
            saida["r"] = ("msg", ws.receive_json())
        except WebSocketDisconnect:
            saida["r"] = ("fechou", None)
        except Exception as exc:  # noqa: BLE001
            saida["r"] = ("erro", type(exc).__name__)
    t = threading.Thread(target=ler, daemon=True)
    t.start()
    t.join(prazo_s)
    return saida.get("r", ("prazo", None))


def test_r4_revogacao_alcanca_websocket_esperando_o_turno(app_srv):
    app, a = app_srv
    libera, comecou = threading.Event(), threading.Event()

    class Lento(CerebroFalso):
        def conversar(self, mensagens, ferramentas=None, pensar=False):
            comecou.set()
            libera.wait(5)
            yield from super().conversar(mensagens, ferramentas, pensar)
    a.cerebro = Lento()
    with TestClient(app) as c:
        sid = _entrar(c)
        with _com(c, sid).websocket_connect("/ws", headers=ORIGEM) as ws:
            assert ws.receive_json()["tipo"] == "pronta"
            ws.send_json({"tipo": "mensagem", "texto": "oi"})
            assert ws.receive_json()["tipo"] == "inicio"
            assert comecou.wait(5)
            with TestClient(app) as outro:
                _com(outro, sid).post("/api/sair", headers=ORIGEM)        # revoga DURANTE o turno
            resultado = _receber_com_prazo(ws, 2.0)                       # o turno ainda segura 5 s
            libera.set()
            assert resultado[0] == "fechou", resultado                    # fechou JÁ, sem esperar o turno


def test_r4_websocket_ocioso_fecha_na_expiracao(app_srv):
    app, _ = app_srv
    with TestClient(app) as c:
        sid = _entrar(c)
        app.state.sessoes.validade_s = 0.3
        sid = _entrar(c)                                                  # sessão de 0,3 s
        with _com(c, sid).websocket_connect("/ws", headers=ORIGEM) as ws:
            assert ws.receive_json()["tipo"] == "pronta"
            assert _receber_com_prazo(ws, 3.0)[0] == "fechou"              # ninguém mexe: a expiração fecha


@pytest.mark.parametrize("frase, problema", [
    ("Veja [link](https://jornal-ficticio.com.br/noticia-a!)", True),     # "!" faz parte do destino delimitado
    ("veja jornal-ficticio.com.br?q=2 para mais", True),                  # query sem esquema
    ("Veja [link](https://jornal-ficticio.com.br/noticia-a)", False),
])
def test_r5_destino_delimitado_e_query_sem_esquema(frase, problema):
    test_d_link_com_caminho_so_passa_se_o_endereco_foi_recebido(frase, problema)


def test_r6_turno_encerrado_durante_leitura_nao_entrega(tmp_path):
    from athena.codigo import ProjetoAutorizado
    from athena.codigo_politica import Escopo, PoliticaDeCodigo
    (tmp_path / "a.txt").write_text("conteúdo", encoding="utf-8")
    pol = PoliticaDeCodigo(relogio=lambda: 0.0)
    c = pol.conceder(ProjetoAutorizado(str(tmp_path), s.registro()), turno="t1", finalidade="ler", operacoes=["ler"],
                     escopos=[Escopo("", "subarvore")], validade_s=60, agora=0)
    assert pol.autorizar(c, turno="t1", finalidade="ler", operacao="ler", rel="a.txt", agora=0) == ""
    pol.encerrar_turno("t1")                                              # o turno acaba com a leitura em curso
    assert pol._barreira(c, "t1", (c.projeto, "a.txt"), "conteúdo", agora=0)   # a entrega é recusada
