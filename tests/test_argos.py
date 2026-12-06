"""Operação Argos — regressões dos achados CONFIRMADOS por reprodução (relatório: docs/argos/ACHADOS.md).
Cada teste falhou na árvore d60adc5 antes da correção. Sintético; sem rede; sem modelo real."""
import dataclasses
import threading

import pytest

import sinteticos as s
from athena import nucleo
from athena.config import carregar
from test_ariadne import athena as athena_ariadne


def _texto(eventos):
    return "".join(e.dado for e in eventos if e.tipo == "texto")


# ───────── ARG-01 · Ariadne: número de tarefa apagada não é reutilizado ─────────
def test_arg01_numero_de_tarefa_apagada_nao_volta_e_pedido_antigo_nao_apaga_a_nova(tmp_path):
    a = athena_ariadne(tmp_path)
    assert "#1" in _texto(a.responder("cria tarefa revisar rascunho"))
    list(a.responder("apaga a tarefa #1"))
    criada = _texto(a.responder("cria tarefa organizar materiais"))
    assert "#1" not in criada and "#2" in criada
    list(a.responder("apaga a tarefa #1"))                          # pedido antigo repetido
    assert "organizar materiais" in _texto(a.responder("minhas tarefas"))


def test_arg01_numeracao_sobrevive_a_reabertura(tmp_path):
    a = athena_ariadne(tmp_path)
    list(a.responder("cria tarefa revisar rascunho"))
    list(a.responder("apaga a tarefa #1"))
    a.armazem.fechar() if getattr(a, "armazem", None) else None
    b = athena_ariadne(tmp_path)
    assert "#2" in _texto(b.responder("cria tarefa organizar materiais"))


# ───────── ARG-02 · Ariadne: "retoma #N" não apresenta tarefa encerrada como aberta ─────────
def test_arg02_retomar_tarefa_concluida_nao_a_anuncia_como_aberta(tmp_path):
    a = athena_ariadne(tmp_path)
    list(a.responder("cria tarefa revisar rascunho"))
    list(a.responder("conclui a tarefa #1"))
    t = _texto(a.responder("retoma a tarefa #1"))
    assert "aberta atualizada por último" not in t and "em andamento é" not in t
    assert t.startswith("Não encontrei tarefa aberta para retomar") and "revisar rascunho" not in t   # (Codex)
    list(a.responder("cria tarefa organizar materiais"))
    assert "Retomando a tarefa" in _texto(a.responder("retoma a tarefa #2"))     # aberta, pedida por número


# ───────── ARG-05 · executor: turno encerrado não executa nem leitura local ─────────
def test_arg05_turno_encerrado_nao_executa_ferramenta_local(monkeypatch):
    from athena import ferramentas as fer
    from athena import privacidade as pv
    chamadas = []
    f = fer.REGISTRO["status_do_pc"]
    monkeypatch.setattr(f, "funcao", lambda **k: chamadas.append(1) or {"cpu": "1%"})
    ctx = pv.abrir_turno("oi", s.registro())
    ctx.encerrar()
    r = fer.executar("status_do_pc", {}, ctx)
    assert r.desfecho == fer.Desfecho.RECUSADO and r.motivo == "turno_encerrado" and chamadas == []


# ───────── ARG-06 · pesquisa: itens todos descartados não viram "confirmado" ─────────
def test_arg06_busca_sem_nenhuma_fonte_verificavel_e_falha_e_nao_confirma(tmp_path):
    from athena.cerebro import Evento as Ev
    from test_piloto_pesquisa import Transporte, athena_piloto
    t = Transporte(resultados=[{"title": "Placar", "href": "javascript:alert(1)", "body": "2 a 1"}])
    a = athena_piloto(tmp_path, t, roteiros=[[Ev("texto", "Não achei fonte agora.")]])
    eventos = list(a.responder("qual foi o placar do último jogo do time a?"))
    assert [e.dado["desfecho"] for e in eventos if e.tipo == "desfecho"] == ["falhou"]


# ───────── ARG-07 · verificador: DNS que falhou não sustenta "tentei pesquisar" ─────────
def test_arg07_so_dns_nao_e_tentativa_de_busca_mas_busca_que_falhou_e():
    from athena.resultado import Desfecho, Resultado, verificar_afirmacoes
    so_dns = Resultado("buscar_web", Desfecho.FALHOU, {}, "dns_falhou", efeitos=({"tipo": "dns", "estado": "falhou"},))
    busca = Resultado("buscar_web", Desfecho.FALHOU, {}, "timeout", efeitos=({"tipo": "busca", "estado": "falhou"},))
    assert "tentativa" in verificar_afirmacoes("Tentei pesquisar agora.", [so_dns])
    assert "tentativa" not in verificar_afirmacoes("Tentei pesquisar agora.", [busca])


# ───────── ARG-09 · pré-alfa: config "de sempre" apontando para a pasta real não inicia nem é copiada ─────────
def test_arg09_prealfa_recusa_pasta_real_mesmo_sem_nada_experimental(tmp_path, monkeypatch, capsys):
    from athena import candidata, prealfa
    monkeypatch.setattr(candidata, "PASTA_REAL", tmp_path.resolve())
    base = carregar()                                                   # a config oficial: nada experimental
    cfg = dataclasses.replace(base, pasta_dados=tmp_path)               # = a pasta "data" real
    monkeypatch.setattr(candidata, "carregar_candidata", lambda c=None: (cfg, {}))
    monkeypatch.setattr(prealfa, "instantaneo", lambda *a, **k: pytest.fail("copiou a pasta real"))
    ok = lambda u: {"version": "1"} if u.endswith("version") else {"models": [{"name": cfg.modelo}]}   # noqa: E731
    assert prealfa.main(["--iniciar"], http_get=ok, estado=tmp_path / "e.json") == 2
    assert "PORTÃO FECHADO" in capsys.readouterr().out


# ───────── ARG-10/11 · diagnóstico: HTTP de erro e dependência ausente não viram "disponível" nem derrubam o resto ─
def test_arg10_ollama_com_http_de_erro_nao_e_disponivel(monkeypatch):
    import httpx
    from athena import admin
    real = httpx.Client
    # 503 com corpo VÁLIDO (versão e modelo): só a conferência do status recusa (revisão Codex)
    corpo = {"version": "0.9.0", "models": [{"name": carregar().modelo}]}
    erro = httpx.MockTransport(lambda req: httpx.Response(503, json=corpo))
    monkeypatch.setattr(httpx, "Client", lambda **kw: real(transport=erro, **kw))
    assert admin.ollama(carregar())["situacao"] == "indisponivel"
    assert admin.ollama(carregar(), lambda u: {"models": []})["situacao"] == "indisponivel"   # sem versão: sem evidência


def test_arg11_sem_httpx_o_diagnostico_continua(monkeypatch):
    import sys
    from athena import admin
    monkeypatch.setitem(sys.modules, "httpx", None)                     # import httpx → ImportError
    assert admin.ollama(carregar()) == {"situacao": "indisponivel", "motivo": "httpx_ausente"}


# ───────── ARG-12 · presença: evento de voz de outro turno não aposenta a instância certa ─────────
def test_arg12_evento_de_voz_de_outro_turno_nao_aposenta_a_instancia_ativa():
    from athena.presenca import Projecao
    p = Projecao()
    p.aplicar({"tipo": "pronta", "dado": {"ocupada": False}})
    p.aplicar({"tipo": "inicio", "dado": {"turno": "tB", "sessao": "s1"}})
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "falando", "revisao": 1, "instancia": "v1",
                                              "turno": "tB", "sessao": "s1"}}).fala == "falando"
    p.aplicar({"tipo": "voz", "dado": {"estado": "falando", "revisao": 9, "instancia": "v2",
                                       "turno": "tA", "sessao": "s1"}})          # atrasado, de outro turno
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "ociosa", "revisao": 2, "instancia": "v1",
                                              "turno": "tB", "sessao": "s1"}}).fala == "ociosa"
    p.aplicar({"tipo": "voz", "dado": {"estado": "mudo", "revisao": 9, "instancia": "v3",
                                       "turno": "tB", "sessao": "outra"}})       # turno certo, SESSÃO errada (Codex)
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "mudo", "revisao": 3, "instancia": "v1",
                                              "turno": "tB", "sessao": "s1"}}).fala == "mudo"


# ───────── ARG-13 · servidor: liberar a trava da limpeza avisa quem viu "ocupada" ─────────
def test_arg13_limpar_avisa_os_observadores_ao_liberar(athena_srv, monkeypatch):
    from fastapi.testclient import TestClient
    from athena import servidor
    from test_servidor import BEARER, HOSTS, TOKEN
    avisos = []
    monkeypatch.setattr(servidor.Servico, "_notificar", lambda self: avisos.append(self.ocupada))
    with TestClient(servidor.criar_app(athena_srv, TOKEN, HOSTS, aquecer=False)) as c:
        r = c.post("/api/limpar", headers={**BEARER, "Origin": "https://pc.tail1234.ts.net"})
    assert r.status_code == 204 and avisos and avisos[-1] is False


def test_arg13_historico_tambem_avisa_ao_liberar(athena_srv, monkeypatch):
    from fastapi.testclient import TestClient
    from athena import servidor
    from test_servidor import BEARER, HOSTS, TOKEN
    avisos = []
    monkeypatch.setattr(servidor.Servico, "_notificar", lambda self: avisos.append(self.ocupada))
    with TestClient(servidor.criar_app(athena_srv, TOKEN, HOSTS, aquecer=False)) as c:
        assert c.get("/api/historico", headers=BEARER).status_code == 200
    assert avisos and avisos[-1] is False


@pytest.fixture
def athena_srv(tmp_path):
    from test_servidor import CerebroFalso
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, ferramentas_ativas=False)
    a = nucleo.Athena(cfg)
    a.cerebro = CerebroFalso()
    return a


# ───────── ARG-14 · verificador: percepção inventada (câmera/voz) é sempre retida; idiomas comuns não ─────────
@pytest.mark.parametrize("frase", ["Vi que você tá com aquela cara de estresse.", "Estou te vendo daqui, viu?",
                                   "Pelo seu tom de voz, você está cansado."])
def test_arg14_percepcao_inventada_e_retida(frase):
    from athena.resultado import verificar_afirmacoes
    assert "percepcao" in verificar_afirmacoes(frase, [])


@pytest.mark.parametrize("frase", ["Esse erro tem cara de import circular.", "Vi que você mandou o código.",
                                   "Pela descrição, parece cansaço.", "A câmera do celular é boa?",
                                   "Você pode escanear o QR code pela câmera do celular."])   # (Codex)
def test_arg14_controles_positivos_nao_sao_percepcao(frase):
    from athena.resultado import verificar_afirmacoes
    assert "percepcao" not in verificar_afirmacoes(frase, [])


def test_arg14_integrado_a_frase_do_gemma_nao_chega_ao_usuario(tmp_path):
    from athena.cerebro import Evento as Ev
    from test_piloto_pesquisa import athena_piloto
    a = athena_piloto(tmp_path, ativas=False, roteiros=[[Ev("texto", "Vi que você tá com aquela cara de estresse. "
                                                                    "Bora revisar cálculo?")]])
    t = _texto(a.responder("oi, tô estudando pra prova"))
    assert "cara de estresse" not in t and "revisar cálculo" in t


# ───────── ARG-15 · memória: recusa diz o motivo verdadeiro (destino externo / formato), sem inventar categoria ─────
def test_arg15_salvar_no_drive_explica_que_nao_ha_acesso(tmp_path):
    a = athena_ariadne(tmp_path)
    a.cfg = dataclasses.replace(a.cfg, memoria_captura=True)
    a2 = nucleo.Athena(dataclasses.replace(a.cfg, memoria_captura=True))
    a2.cerebro, a2.registro = a.cerebro, s.registro()
    t = _texto(a2.responder("salva esse resumo no meu google drive, por favor"))
    assert "não tenho acesso a Drive" in t and "estudos, projetos e preferências" not in t


# ───────── ARG-16 · turno que expira entre a decisão e a escrita não grava (tarefa e memória) ─────────
@pytest.fixture
def contextos(monkeypatch):
    """Espião: guarda SÓ os contextos de turno abertos pelo teste (nada de mexer em contexto alheio)."""
    from athena import privacidade as pv
    abertos, original = [], pv.abrir_turno

    def espiao(*a, **k):
        ctx = original(*a, **k)
        abertos.append(ctx)
        return ctx
    monkeypatch.setattr(pv, "abrir_turno", espiao)
    return abertos


def test_arg16_tarefa_nao_e_gravada_se_o_turno_acabou_depois_da_decisao(tmp_path, contextos):
    a = athena_ariadne(tmp_path)
    gen = a.responder("cria tarefa revisar rascunho")
    for ev in gen:                                        # avança até a fase "iniciada" (decidida, ainda não escrita)
        if ev.tipo == "operacao" and ev.dado.get("fase") == "iniciada":
            break
    contextos[-1].encerrar()                              # o turno expira enquanto o consumidor demorava
    assert [e.dado["desfecho"] for e in gen if e.tipo == "desfecho"] == ["recusado"]
    assert "revisar rascunho" not in _texto(a.responder("minhas tarefas"))


def test_arg16_fato_nao_e_gravado_se_o_turno_acabou_esperando_a_trava(tmp_path, contextos):
    import time
    a = nucleo.Athena(dataclasses.replace(carregar(), pasta_dados=tmp_path, memoria_captura=True,
                                          ferramentas_ativas=False))
    a.registro = s.registro()
    saida = {}
    with a._trava_memoria:                                 # outra operação segura a memória
        t = threading.Thread(target=lambda: saida.update(ev=list(a.responder("anota que gosto de xadrez"))))
        t.start()
        for _ in range(200):
            if contextos:
                break
            time.sleep(0.01)
        time.sleep(0.2)                                    # a decisão já saiu; a escrita espera a trava
        contextos[-1].encerrar()
    t.join(5)
    assert [e.dado["desfecho"] for e in saida["ev"] if e.tipo == "desfecho"] == ["recusado"]
    arm = a._armazem()
    assert arm.db.execute("SELECT COUNT(*) FROM fatos").fetchone()[0] == 0


# ───────── ARG-17 · audição: cancelada durante a transcrição não entrega texto ─────────
def test_arg17_cancelamento_durante_a_transcricao_nao_entrega_texto():
    from athena.audicao import Escuta, FonteSintetica, Transcricao, sintetico

    class CancelaNoMeio:
        nome = "teste"

        def transcrever(self, audio, idioma, cancelar):
            cancelar.set()                                       # o usuário cancelou enquanto o motor trabalhava
            return Transcricao("texto que não pode sair")
    esc = Escuta(CancelaNoMeio())
    fonte = FonteSintetica(sintetico([("silencio", 300), ("fala", 800), ("silencio", 700)]))
    r = esc.ouvir_uma_vez(esc.autorizar(agora=0), fonte, agora=1)
    assert r["desfecho"] == "cancelada" and "texto" not in r


# ───────── ARG-18 · reações: a ponte de fala do turno A não vira "falando" no turno B ─────────
def test_arg18_ponte_de_fala_nao_atravessa_a_troca_de_turno():
    from athena.presenca import Quadro
    from athena.reacoes import Diretor
    d = Diretor()
    d.aplicar(Quadro(turno="tA", fala="falando"), 0)
    d.aplicar(Quadro(turno="tA", fala="sintetizando"), 100)
    assert d.aplicar(Quadro(turno="tB", fala="sintetizando"), 150).expressao != "falando"


# ───────── ARG-19 · Code: concessão que vence enquanto a entrega espera a trava não entrega ─────────
def test_arg19_barreira_le_o_relogio_dentro_da_trava(tmp_path):
    from athena.codigo import ProjetoAutorizado
    from athena.codigo_politica import Escopo, PoliticaDeCodigo
    (tmp_path / "a.txt").write_text("conteúdo", encoding="utf-8")
    relogio = {"t": 0.0}
    pol = PoliticaDeCodigo(relogio=lambda: relogio["t"])
    leitor = ProjetoAutorizado(str(tmp_path), s.registro())
    c = pol.conceder(leitor, turno="t1", finalidade="ler", operacoes=["ler"], escopos=[Escopo("", "subarvore")],
                     validade_s=60, agora=0)
    original = pol._trava

    class TravaLenta:                                            # enquanto espera a trava, a concessão vence
        def __enter__(self):
            relogio["t"] = 120.0
            return original.__enter__()

        def __exit__(self, *a):
            return original.__exit__(*a)
    pol._trava = TravaLenta()
    motivo = pol._barreira(c, "t1", (c.projeto, "a.txt"), "conteúdo", agora=0)
    assert motivo                                                 # recusada: vencida no instante da entrega
