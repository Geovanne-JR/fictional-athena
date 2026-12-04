"""F03.2 — fronteira de ENTREGA AO MODELO (proposta). Contrato verificado aqui, com SQLite real, uma
segunda conexão fazendo o papel de outro processo e um cérebro falso com barreiras explícitas (sem
`sleep` para ordenar a corrida):
  E1 esquecimento confirmado antes da admissão → o fato não está no pedido ao modelo;
  E2 esquecimento pedido entre a admissão e o 1º sinal do modelo → espera e só confirma DEPOIS;
  E3 a trava é solta no 1º sinal: o esquecimento confirma enquanto a geração continua;
  E4 aborto antes de qualquer resposta solta a trava (entrega indeterminada, nunca "revogada");
  E5 resposta derivada (paráfrase inclusive: a marca vem da entrega) é redigida depois do esquecimento,
     na rodada seguinte do turno e nos turnos seguintes;
  E6 turno com fato em jogo: sem ferramentas e sem busca; derivadas fora da consulta de busca."""
import dataclasses
import threading

import pytest

from athena import nucleo, persistencia as pe
from athena.cerebro import ChamadaFerramenta, Evento
from athena.config import carregar
from athena.memoria import MemoriaCurta

import sinteticos as s

REG = s.registro()
FATO = "gosto de xadrez"


class CerebroControlado:
    """Cada chamada a conversar() é registrada; antes do 1º evento pode esperar uma barreira e, entre
    eventos, outra. `roteiro` = lista de listas de eventos (uma por rodada)."""
    modelo = "falso"

    def __init__(self, roteiro, antes_do_primeiro=None, entre=None, falhar_antes=False):
        self.roteiro, self.pedidos, self.ferramentas_vistas = list(roteiro), [], []
        self.antes_do_primeiro, self.entre, self.falhar_antes = antes_do_primeiro, entre, falhar_antes

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        self.pedidos.append([m.get("content") for m in mensagens])
        self.ferramentas_vistas.append(ferramentas)
        if self.antes_do_primeiro:
            self.antes_do_primeiro()
        if self.falhar_antes:
            raise ConnectionError("ollama caiu antes de responder")
        eventos = self.roteiro.pop(0) if self.roteiro else [Evento("texto", "Ok.")]
        for k, ev in enumerate(eventos):
            if k == 1 and self.entre:
                self.entre()
            yield ev

    def gerar_consulta(self, pergunta, hoje, conversa=None, ancora=None, contexto_local=""):
        self.conversa_da_busca = conversa
        return "consulta"

    def descarregar(self):
        return True


def athena(tmp_path, cerebro, ferramentas=False):
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, memoria_captura=True, memoria_recuperacao=True,
                              ferramentas_ativas=ferramentas)
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = cerebro, s.registro()
    return a


def gravar(tmp_path):
    a = pe.Armazem(tmp_path / "memoria", REG)
    assert a.gravar_fato(FATO, origem=f"anota que {FATO}", turno="a1").confirmado
    return a


def no_pedido(cerebro, k=-1):
    return any(isinstance(c, str) and FATO in c for c in cerebro.pedidos[k])


# ═════════ E1 ═════════
def test_e1_esquecido_antes_nao_vai_ao_modelo(tmp_path):
    outro = gravar(tmp_path)
    cer = CerebroControlado([], antes_do_primeiro=lambda: None)
    a = athena(tmp_path, cer)
    # esquecimento por OUTRA conexão entre a seleção (entregar_relevantes) e a admissão da rodada
    original = pe.Armazem.admitir_entrega

    def esquecer_antes(self, refs):
        if not hasattr(esquecer_antes, "feito"):
            esquecer_antes.feito = outro.esquecer(outro.chave_do_fato(FATO)).confirmado
        return original(self, refs)
    pe.Armazem.admitir_entrega = esquecer_antes
    try:
        list(a.responder("bora jogar xadrez"))
    finally:
        pe.Armazem.admitir_entrega = original
    assert esquecer_antes.feito and not no_pedido(cer)


def test_e1_sem_esquecimento_o_fato_vai(tmp_path):
    gravar(tmp_path)
    cer = CerebroControlado([])
    list(athena(tmp_path, cer).responder("bora jogar xadrez"))
    assert no_pedido(cer)


# ═════════ E2 + E3 ═════════
def test_e2_e3_esquecimento_durante_o_despacho_espera_o_primeiro_sinal_e_nao_a_geracao(tmp_path):
    outro = gravar(tmp_path)
    ordem, pedido_esquecer, esquecido = [], threading.Event(), threading.Event()

    def esquecer():
        pedido_esquecer.set()
        r = outro.esquecer(outro.chave_do_fato(FATO))
        ordem.append(("esquecido", r.confirmado))
        esquecido.set()

    def antes_do_primeiro():   # pedido já montado e despachado, modelo ainda não respondeu
        threading.Thread(target=esquecer, daemon=True).start()
        assert pedido_esquecer.wait(5)
        assert not esquecido.wait(0.3)          # trava de entrega segura o esquecimento
        ordem.append(("primeiro_sinal", None))

    def entre():                                # geração em curso, trava já solta
        assert esquecido.wait(5)                # o esquecimento confirma ANTES de a geração terminar
        ordem.append(("geracao_continua", None))

    cer = CerebroControlado([[Evento("texto", "Xadrez "), Evento("texto", "é ótimo.")]],
                            antes_do_primeiro=antes_do_primeiro, entre=entre)
    a = athena(tmp_path, cer)
    list(a.responder("bora jogar xadrez"))
    assert no_pedido(cer)                                         # estava admitido: foi entregue
    assert ordem == [("primeiro_sinal", None), ("esquecido", True), ("geracao_continua", None)]


# ═════════ E4 ═════════
def test_e4_aborto_antes_da_resposta_solta_a_trava(tmp_path):
    outro = gravar(tmp_path)
    cer = CerebroControlado([], falhar_antes=True)
    a = athena(tmp_path, cer)
    with pytest.raises(ConnectionError):
        list(a.responder("bora jogar xadrez"))
    assert not a._arm.db.in_transaction and a._trava_memoria.acquire(timeout=1)
    a._trava_memoria.release()
    assert outro.esquecer(outro.chave_do_fato(FATO)).confirmado   # nada ficou preso


# ═════════ E5 ═════════
def test_e5_derivada_e_parafrase_redigidas_nos_turnos_seguintes(tmp_path):
    outro = gravar(tmp_path)
    cer = CerebroControlado([[Evento("texto", "Você curte aquele jogo de tabuleiro com rei e dama.")],
                             [Evento("texto", "Oi.")]])
    a = athena(tmp_path, cer)
    list(a.responder("bora jogar xadrez"))
    assert a.memoria.referencias_de_fatos()                       # a resposta (paráfrase) ficou marcada
    assert outro.esquecer(outro.chave_do_fato(FATO)).confirmado
    list(a.responder("e aí, tudo bem?"))
    ultimo = " ".join(c for c in cer.pedidos[-1] if isinstance(c, str))
    assert "tabuleiro" not in ultimo and MemoriaCurta.REDIGIDA in ultimo
    assert all("tabuleiro" not in (m.get("content") or "") for m in a.memoria.mensagens())  # em definitivo


def test_e5_rodada_seguinte_do_mesmo_turno_e_revalidada(tmp_path, monkeypatch):
    outro = gravar(tmp_path)
    original, chamadas = pe.Armazem.admitir_entrega, []

    def admitir(self, refs):
        chamadas.append(1)
        if len(chamadas) == 2:   # entre a 1ª e a 2ª rodada (resposta vazia → nova tentativa)
            assert outro.esquecer(outro.chave_do_fato(FATO)).confirmado
        return original(self, refs)
    monkeypatch.setattr(pe.Armazem, "admitir_entrega", admitir)
    cer = CerebroControlado([[], [Evento("texto", "Ok.")]])
    list(athena(tmp_path, cer).responder("bora jogar xadrez"))
    assert len(chamadas) == 2 and no_pedido(cer, 0) and not no_pedido(cer, 1)


# ═════════ E6 ═════════
def test_e6_turno_com_fato_sem_ferramentas_nem_busca(tmp_path, monkeypatch):
    from athena import ferramentas as fer
    saidas = []
    monkeypatch.setattr(fer, "_buscar", lambda *a, **k: saidas.append(1) or [])
    gravar(tmp_path)
    cer = CerebroControlado([[Evento("ferramentas", [ChamadaFerramenta("buscar_web", {"consulta": FATO})])],
                             [Evento("texto", "Ok.")]])
    a = athena(tmp_path, cer, ferramentas=True)
    eventos = list(a.responder("qual o placar do último jogo de xadrez?"))   # pediria busca automática
    assert cer.ferramentas_vistas[0] is None and saidas == []
    # a chamada (cujo argumento é o fato) é DESCARTADA: não vira evento, desfecho, histórico nem reenvio
    assert not [e for e in eventos if e.tipo in ("ferramenta", "desfecho")]
    assert all(not m.get("tool_calls") and m["role"] != "tool" for m in a.memoria.mensagens())
    assert len(cer.pedidos) == 2 and not any("buscar_web" in str(c) for c in cer.pedidos[1])


def test_e6_derivadas_ficam_fora_da_consulta_de_busca():
    m = MemoriaCurta(8000)
    m.adicionar_turno([{"role": "user", "content": "oi"},
                       {"role": "assistant", "content": "você gosta de xadrez", "_fatos": [(1, "aa")]}])
    m.adicionar_turno([{"role": "user", "content": "e aí"}, {"role": "assistant", "content": "tudo certo"}])
    assert m.ultimas_respostas(2, sem_derivadas=True) == ["tudo certo"]
    assert all("_fatos" not in x for x in m.para_modelo())


def test_sem_fato_em_jogo_nada_muda(tmp_path):
    cer = CerebroControlado([])
    a = athena(tmp_path, cer)
    list(a.responder("oi"))
    assert a._arm is None or not a._arm.db.in_transaction


# ═════════ revisão Codex r2 ═════════
def test_chamada_derivada_nao_reentra_depois_de_esquecimento_entre_rodadas(tmp_path, monkeypatch):
    outro = gravar(tmp_path)
    original, n = pe.Armazem.admitir_entrega, []

    def admitir(self, refs):
        n.append(1)
        if len(n) == 2:
            assert outro.esquecer(outro.chave_do_fato(FATO)).confirmado
        return original(self, refs)
    monkeypatch.setattr(pe.Armazem, "admitir_entrega", admitir)
    cer = CerebroControlado([[Evento("ferramentas", [ChamadaFerramenta("buscar_web", {"consulta": "rei e dama"})])],
                             [Evento("texto", "Ok.")]])
    a = athena(tmp_path, cer, ferramentas=True)
    list(a.responder("bora jogar xadrez"))
    tudo = " ".join(str(c) for p in cer.pedidos for c in p) + str(a.memoria.mensagens())
    assert "rei e dama" not in tudo


def test_derivada_em_transito_e_redigida_na_rodada_seguinte(tmp_path, monkeypatch):
    outro = gravar(tmp_path)
    (fid, dig), = [(i, d.hex()) for i, d in outro.db.execute("SELECT id, digest FROM fatos")]
    original, n = pe.Armazem.admitir_entrega, []

    def admitir(self, refs):
        n.append(1)
        if len(n) == 2:
            assert outro.esquecer(outro.chave_do_fato(FATO)).confirmado
        return original(self, refs)
    monkeypatch.setattr(pe.Armazem, "admitir_entrega", admitir)
    a = athena(tmp_path, CerebroControlado([]))
    base = [{"role": "system", "content": "s"}]
    enviadas = [{"role": "user", "content": "x"},
                {"role": "assistant", "content": "você curte tabuleiro", "_fatos": [(fid, dig)]}]
    list(a._conversar_admitido(base, enviadas, lambda f: "x", [], None))
    assert any("tabuleiro" in str(c) for c in a.cerebro.pedidos[-1])     # 1ª rodada: válida, foi
    list(a._conversar_admitido(base, enviadas, lambda f: "x", [], None))
    assert len(n) == 2                                                    # a 2ª admissão aconteceu
    assert enviadas[1]["content"] == MemoriaCurta.REDIGIDA
    assert not any("tabuleiro" in str(c) for c in a.cerebro.pedidos[-1])


def test_par_obsoleto_com_mesmo_id_nao_passa(tmp_path):
    outro = gravar(tmp_path)
    (fid, dig), = [(i, d.hex()) for i, d in outro.db.execute("SELECT id, digest FROM fatos")]
    a = athena(tmp_path, CerebroControlado([]))
    enviadas = [{"role": "user", "content": "x"},
                {"role": "assistant", "content": "derivada velha", "_fatos": [(fid, "00" * 32)]}]
    fatos_turno = [{"id": fid, "digest": dig, "valor": FATO, "anotado_em": 0}]
    list(a._conversar_admitido([{"role": "system", "content": "s"}], enviadas, lambda f: "x", fatos_turno, None))
    assert enviadas[1]["content"] == MemoriaCurta.REDIGIDA
    assert not any("derivada velha" in str(c) for c in a.cerebro.pedidos[-1])


def test_recusa_de_memoria_tira_derivadas_do_pedido(tmp_path):
    gravar(tmp_path)
    cer = CerebroControlado([[Evento("texto", "Você curte aquele jogo de tabuleiro.")], [Evento("texto", "Oi.")]])
    a = athena(tmp_path, cer)
    list(a.responder("bora jogar xadrez"))
    assert a.memoria.referencias_de_fatos()
    list(a.responder("não consulte a memória: me conta uma piada"))
    assert not any("tabuleiro" in str(c) or FATO in str(c) for c in cer.pedidos[-1])


def test_falha_depois_da_admissao_solta_trava_e_transacao(tmp_path):
    gravar(tmp_path)
    a = athena(tmp_path, CerebroControlado([]))
    a._armazem()

    def quebra(_):
        raise RuntimeError("montagem do contexto falhou")
    with pytest.raises(RuntimeError):
        list(a._conversar_admitido([{"role": "system", "content": "s"}], [{"role": "user", "content": "x"}], quebra,
                                   [{"id": 1, "digest": "zz", "valor": FATO}], None))
    assert not a._arm.db.in_transaction and a._trava_memoria.acquire(timeout=1)
    a._trava_memoria.release()


@pytest.mark.parametrize("rollback_falha", [False, True])
def test_falha_no_commit_da_liberacao_nunca_deixa_transacao_aberta(tmp_path, rollback_falha):
    arm = gravar(tmp_path)

    class ConexaoQueFalha:
        def __init__(self, db):
            self.db, self.rollbacks = db, 0

        @property
        def in_transaction(self):
            return self.db.in_transaction

        def execute(self, sql, *a):
            if sql == "COMMIT" or (sql == "ROLLBACK" and rollback_falha):
                raise pe.sqlite3.OperationalError("disco sumiu")
            if sql == "ROLLBACK":
                self.rollbacks += 1
            return self.db.execute(sql, *a)
    adm = arm.admitir_entrega({(1, "zz")})
    falsa = ConexaoQueFalha(arm.db)
    adm._db = falsa
    if rollback_falha:
        with pytest.raises(pe.sqlite3.OperationalError):
            adm.liberar()
        assert not arm.aberto                     # conexão descartada: fechar desfez a transação
        outro = pe.Armazem(tmp_path / "memoria", REG)
        assert outro.esquecer(outro.chave_do_fato(FATO)).confirmado   # o escritor não ficou preso
    else:
        adm.liberar()
        assert falsa.rollbacks == 1 and not arm.db.in_transaction
    adm.liberar()                                 # idempotente


def test_aviso_local_do_cerebro_nao_solta_a_admissao(tmp_path):
    """F03.2 (04/12): só eventos do stream do RECEPTOR provam recebimento. Um aviso gerado localmente pelo
    cérebro (ex.: antes de reenviar sem ferramentas) não pode soltar a trava com o pedido ainda não recebido."""
    outro = gravar(tmp_path)
    resultado, feito = [], threading.Event()

    def esquecer():
        resultado.append(outro.esquecer(outro.chave_do_fato(FATO)).confirmado)
        feito.set()

    def entre():                         # depois do aviso local, antes do 1º sinal do receptor
        threading.Thread(target=esquecer, daemon=True).start()
        assert not feito.wait(0.3)       # a admissão continua: o esquecimento espera

    cer = CerebroControlado([[Evento("aviso", "o modelo não aceita ferramentas; seguindo sem elas"),
                              Evento("texto", "Ok.")]], entre=entre)
    list(athena(tmp_path, cer).responder("bora jogar xadrez"))
    assert feito.wait(5) and resultado == [True] and no_pedido(cer)
