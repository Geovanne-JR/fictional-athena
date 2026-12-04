"""F04.1 (experimental) — HUD ligado ao serviço local: eventos do NÚCLEO real (cérebro falso, sem Ollama, sem
rede), sessão e turno inequívocos, presença só por assinatura, protocolo antigo intacto."""
import json
import threading

import pytest

from athena import servidor
from athena.cerebro import Evento

from test_servidor import BEARER, HOSTS, TOKEN, CerebroFalso, athena, cliente  # noqa: F401 — fixtures

ORIGEM = {**BEARER, "Origin": "https://pc.tail1234.ts.net"}


def ate_fim(ws):
    msgs = []
    while True:
        m = ws.receive_json()
        msgs.append(m)
        if m["tipo"] == "fim" or m["tipo"] == "ocupada":
            return msgs


def assinar(ws):
    """Assina a presença: chegam disponibilidade atual (pronta) e capacidades, cada uma seguida do seu quadro."""
    ws.send_json({"tipo": "assinar_presenca"})
    msgs = [ws.receive_json() for _ in range(4)]
    assert [m["tipo"] for m in msgs] == ["pronta", "presenca", "capacidades", "presenca"]
    return msgs[-1]["dado"]


def presencas(msgs):
    return [m["dado"] for m in msgs if m["tipo"] == "presenca"]


# ── servido pela lista fechada, CSP com blob: só no HUD ──
def test_hud_servido_e_csp_so_libera_blob_no_hud(cliente):
    r = cliente.get("/hud")
    assert r.status_code == 200 and "hud.js" in r.text
    assert "img-src 'self' blob:" in r.headers["content-security-policy"]
    assert "blob:" not in cliente.get("/").headers["content-security-policy"]
    for arq in ("/hud.js", "/hud.css", "/hud_replays.js"):
        assert cliente.get(arq).status_code == 200
    assert cliente.get("/hud.html").status_code == 404     # só a rota da lista fechada


def test_hud_ao_vivo_exige_login_e_origem(cliente):
    from starlette.websockets import WebSocketDisconnect
    with pytest.raises(WebSocketDisconnect):
        with cliente.websocket_connect("/ws", headers={"Origin": "https://pc.tail1234.ts.net"}) as ws:
            ws.receive_json()


# ── protocolo antigo intacto; campos novos só aditivos ──
def test_cliente_antigo_nao_recebe_presenca_nem_capacidades(cliente):
    with cliente.websocket_connect("/ws", headers=ORIGEM) as ws:
        pronta = ws.receive_json()
        assert pronta["tipo"] == "pronta" and pronta["dado"]["ocupada"] is False and pronta["dado"]["sessao"]
        ws.send_json({"tipo": "mensagem", "texto": "oi"})
        msgs = ate_fim(ws)
    assert {m["tipo"] for m in msgs} <= {"inicio", "texto", "metricas", "fim", "desfecho", "aviso"}


def test_turno_e_seq_inequivocos(cliente):
    with cliente.websocket_connect("/ws", headers=ORIGEM) as ws:
        sessao = ws.receive_json()["dado"]["sessao"]
        turnos = []
        for texto in ("oi", "tudo bem?"):
            ws.send_json({"tipo": "mensagem", "texto": texto})
            msgs = ate_fim(ws)
            inicio = msgs[0]
            assert inicio["tipo"] == "inicio" and inicio["dado"]["sessao"] == sessao
            turno = inicio["dado"]["turno"]
            do_turno = msgs[1:]
            assert all(m["turno"] == turno for m in do_turno)
            seqs = [m["seq"] for m in do_turno]
            assert seqs == sorted(seqs) and len(set(seqs)) == len(seqs)
            assert msgs[-1]["dado"]["resultado"] == "concluido"
            turnos.append(turno)
    assert turnos[0] != turnos[1] and all(t.startswith(sessao) for t in turnos)


def test_erro_do_turno_tem_escopo_e_fim_falhou(cliente, athena):
    def quebra(*a, **k):
        raise RuntimeError("falha sintética")
        yield
    athena.cerebro.conversar = quebra
    with cliente.websocket_connect("/ws", headers=ORIGEM) as ws:
        ws.receive_json()
        assinar(ws)
        ws.send_json({"tipo": "mensagem", "texto": "oi"})
        msgs = ate_fim(ws)
        ultimo = ws.receive_json()                            # presença do fim
    erro = next(m for m in msgs if m["tipo"] == "erro")
    assert erro["escopo"] == "turno" and isinstance(erro["dado"], str)
    assert msgs[-1]["dado"]["resultado"] == "falhou"
    assert ultimo["tipo"] == "presenca" and ultimo["dado"]["conclusao"] == "falhou" and ultimo["dado"]["sessao"] == "pronta"


# ── presença a partir do núcleo real ──
def test_presenca_assinada_reflete_o_turno_real(cliente, athena):
    sentinela = "SENTINELA-texto-da-resposta"
    athena.cerebro = CerebroFalso(resposta=sentinela)
    with cliente.websocket_connect("/ws", headers=ORIGEM) as ws:
        ws.receive_json()
        q0 = assinar(ws)
        assert q0["capacidades"]["microfone"] is False and q0["capacidades"]["tela"] is False
        ws.send_json({"tipo": "mensagem", "texto": "oi"})
        msgs = ate_fim(ws)
        msgs.append(ws.receive_json())
    qs = presencas(msgs)
    fases = [q["fase"] for q in qs]
    assert "processando" in fases and "respondendo" in fases and qs[-1]["fase"] == "ociosa"
    assert qs[-1]["conclusao"] == "concluido" and qs[-1]["turno"]
    assert sentinela not in json.dumps(qs, ensure_ascii=False)   # o quadro nunca carrega a resposta


def test_presenca_de_memoria_so_com_operacao_confirmada(cliente, athena, tmp_path):
    import dataclasses
    athena.cfg = dataclasses.replace(athena.cfg, memoria_captura=True, pasta_dados=tmp_path)
    with cliente.websocket_connect("/ws", headers=ORIGEM) as ws:
        ws.receive_json()
        assinar(ws)
        ws.send_json({"tipo": "mensagem", "texto": "anota que estou estudando grafos"})
        msgs = ate_fim(ws)
        msgs.append(ws.receive_json())
    q = presencas(msgs)[-1]
    assert q["memoria"] == [{"operacao": "capturar", "desfecho": "confirmado", "motivo": "", "efetivada": True}]
    assert "grafos" not in json.dumps(presencas(msgs), ensure_ascii=False)


def ate(ws, condicao, limite=40):
    for _ in range(limite):
        m = ws.receive_json()
        if condicao(m):
            return m
    raise AssertionError("mensagem esperada não chegou")


def test_segundo_cliente_recusado_ve_a_recusa_e_depois_a_liberacao(cliente, athena):
    """Revisão Codex F04.1: B vê a ocupação, a recusa do PRÓPRIO envio e a liberação quando A termina, sem receber
    identidade nem eventos do turno de A."""
    athena.cerebro = CerebroFalso(espera=0.5)
    with cliente.websocket_connect("/ws", headers=ORIGEM) as a, cliente.websocket_connect("/ws", headers=ORIGEM) as b:
        a.receive_json(); b.receive_json()
        assinar(b)
        a.send_json({"tipo": "mensagem", "texto": "oi"})
        turno_a = a.receive_json()["dado"]["turno"]
        q = ate(b, lambda m: m["tipo"] == "presenca" and m["dado"]["sessao"] == "ocupada")["dado"]
        assert q["turno"] == "" and q["fase"] == "ociosa"
        b.send_json({"tipo": "mensagem", "texto": "e eu?"})
        q = ate(b, lambda m: m["tipo"] == "presenca" and m["dado"]["recusa"] == "ocupada")["dado"]
        assert q["turno"] == "" and q["fase"] == "ociosa"
        ate_fim(a)
        livre = ate(b, lambda m: m["tipo"] == "presenca" and m["dado"]["sessao"] == "pronta")["dado"]
        assert livre["recusa"] == "" and livre["turno"] == "" and turno_a not in json.dumps(livre)


def test_pong_tambem_passa_pela_projecao_do_assinante(cliente):
    with cliente.websocket_connect("/ws", headers=ORIGEM) as ws:
        ws.receive_json()
        assinar(ws)
        ws.send_json({"tipo": "ping"})
        assert ws.receive_json() == {"tipo": "pong"}
        assert ws.receive_json()["tipo"] == "presenca"


def test_identidade_do_turno_reservada_junto_com_a_sessao(athena):
    s = servidor.Servico(athena, sessao_minutos=30)
    fim = threading.Event()
    identidade = s.iniciar_turno("oi", lambda ev: ev is None and fim.set())
    assert identidade is not None and identidade[1].startswith(identidade[0] + "-")
    assert s.iniciar_turno("de novo", lambda ev: None) is None          # ocupada: nada reservado
    assert fim.wait(5)


def test_sessao_nova_quando_a_conversa_expira(athena):
    relogio = [0.0]
    s = servidor.Servico(athena, sessao_minutos=1, relogio=lambda: relogio[0])
    antes = s.sessao
    s.ultima_atividade = 0.0
    relogio[0] = 120.0
    s.expirar_se_parada()
    assert s.sessao != antes and s.proximo_turno() == f"{s.sessao}-1"


def test_hud_so_conecta_na_mesma_origem():
    from pathlib import Path
    js = (Path(servidor.WEB) / "hud.js").read_text(encoding="utf-8")
    construcoes = [l.strip() for l in js.splitlines() if "new WebSocket(" in l]
    assert construcoes == ['canal = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");']


def test_expiracao_so_e_aplicada_na_reserva(athena):
    """Revisão Codex F04.1 r2: a sessão anunciada é a da resposta; a thread não expira a conversa de novo."""
    relogio = [120.0]                                   # conversa parada há 2 min (> 1 min): expira na reserva
    s = servidor.Servico(athena, sessao_minutos=1, relogio=lambda: relogio[0])
    s.ultima_atividade = 0.0
    antiga = s.sessao
    fim, sessoes = threading.Event(), []
    original = s.expirar_se_parada

    def contar():
        sessoes.append(s.sessao)
        original()
    s.expirar_se_parada = contar
    sessao, turno = s.iniciar_turno("oi", lambda ev: ev is None and fim.set())
    assert fim.wait(5) and len(sessoes) == 1 and s.sessao == sessao != antiga and turno == f"{sessao}-1"


def test_quem_acabou_de_responder_ve_o_outro_turno_comecar(cliente, athena):
    athena.cerebro = CerebroFalso(espera=0.3)
    with cliente.websocket_connect("/ws", headers=ORIGEM) as a, cliente.websocket_connect("/ws", headers=ORIGEM) as b:
        a.receive_json(); b.receive_json()
        assinar(a)
        a.send_json({"tipo": "mensagem", "texto": "oi"})
        ate(a, lambda m: m["tipo"] == "fim")
        b.send_json({"tipo": "mensagem", "texto": "agora eu"})
        assert b.receive_json()["tipo"] == "inicio"
        q = ate(a, lambda m: m["tipo"] == "presenca" and m["dado"]["sessao"] == "ocupada")["dado"]
        assert q["turno"] != "" and q["fase"] == "ociosa"     # o turno de A já acabou; B ocupa o serviço
        ate_fim(b)


def test_historico_nao_expira_a_sessao_durante_um_turno(athena):
    """Revisão Codex F04.1 r3: o histórico só expira a conversa SOB a trava; com turno em curso, não mexe."""
    relogio = [0.0]
    s = servidor.Servico(athena, sessao_minutos=1, relogio=lambda: relogio[0])
    assert s.trava.acquire(blocking=False)          # um turno em curso
    try:
        sessao = s.sessao
        s.ultima_atividade, relogio[0] = 0.0, 120.0  # a conversa "expiraria"
        s.historico()
        assert s.sessao == sessao                    # não expirou no meio do turno
    finally:
        s.trava.release()
    s.historico()
    assert s.sessao != sessao                        # livre: expira normalmente
