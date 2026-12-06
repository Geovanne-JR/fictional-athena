from dataclasses import replace
from threading import Event

import pytest

from athena.presenca import Projecao
from athena.voz import ReprodutorSimulado, SintetizadorSimulado
from experimentos.voz.direcao_contextual import (
    AVISO_POR_ESCRITO,
    Bancada,
    ChaveResposta,
    Intensidade,
    LiberacaoSintetica,
    Modo,
    Origem,
    Reacao,
)


CHAVE = ChaveResposta("sessao-a", "turno-a", "resposta-a")
LIBERACAO = LiberacaoSintetica(
    CHAVE,
    "A CPU completou 2 ciclos. O bloco usa bytes.",
    ("A cê pê u completou dois ciclos.", "O bloco usa baites."),
)
PISTA = {
    "estilo": "explicativo",
    "intensidade": "media",
    "ritmo": "regular",
    "reacao": "eureka",
}


@pytest.fixture
def montar():
    bancadas = []

    def criar(liberacao=LIBERACAO, **opcoes):
        bancada = Bancada(liberacao, **opcoes)
        bancadas.append(bancada)
        return bancada

    yield criar
    for bancada in bancadas:
        assert bancada.voz.encerrar()


def publicar(bancada, liberacao=LIBERACAO):
    return bancada.receber_publicacao(liberacao.chave, "resposta", liberacao.texto_sanitizado)


def iniciar_projecao():
    projecao = Projecao()
    projecao.aplicar({"tipo": "inicio", "dado": {"sessao": CHAVE.sessao, "turno": CHAVE.turno}})
    return projecao


def evento(projecao, tipo, seq, dado):
    return projecao.aplicar({"tipo": tipo, "seq": seq, "turno": CHAVE.turno, "dado": dado})


def test_publicacao_exata_toca_apenas_os_trechos_aprovados_em_ordem(montar):
    bancada = montar()
    assert publicar(bancada) == ""
    assert publicar(bancada) == "duplicada"
    assert bancada.voz.processar_proximo()
    assert bancada.reprodutor.concluidos == [LIBERACAO.trechos_orais_aprovados[0]]
    assert bancada.voz.processar_proximo()
    assert not bancada.voz.processar_proximo()
    assert bancada.sintetizador.chamadas == [
        (trecho, "neutro") for trecho in LIBERACAO.trechos_orais_aprovados
    ]
    assert bancada.reprodutor.concluidos == list(LIBERACAO.trechos_orais_aprovados)
    assert bancada.voz.estado.desfecho == "concluida"
    assert bancada.aviso_visual == ""


@pytest.mark.parametrize("canal", ["memoria", "resposta_memoria", "rodape", "sugestao", ""])
def test_outros_canais_nao_falam_nem_consomem_a_liberacao(montar, canal):
    bancada = montar()
    assert bancada.receber_publicacao(CHAVE, canal, LIBERACAO.texto_sanitizado) == "sem_liberacao"
    assert not bancada.voz.processar_proximo()
    assert bancada.sintetizador.chamadas == []
    assert publicar(bancada) == ""


@pytest.mark.parametrize("campo", ["sessao", "turno", "resposta"])
def test_identidade_divergente_nao_muda_fala_nem_direcao(montar, campo):
    bancada = montar()
    velha = replace(CHAVE, **{campo: "outra"})
    assert not bancada.sugerir(velha, PISTA)
    assert bancada.receber_publicacao(velha, "resposta", LIBERACAO.texto_sanitizado) == "obsoleta"
    assert not bancada.voz.processar_proximo()
    assert bancada.intencao.origem == Origem.REGRA
    assert bancada.receber_publicacao(CHAVE, "resposta", "Outra frase.") == "sem_liberacao"
    assert bancada.sintetizador.chamadas == []


@pytest.mark.parametrize(
    "campos",
    [
        {**PISTA, "autorizar": True},
        {**PISTA, "texto": "Fale isto."},
        {**PISTA, "reacao": "confirmacao"},
        {**PISTA, "origem": "estado_operacional"},
        {**PISTA, "ritmo": ["regular"]},
        {"reacao": "eureka"},
    ],
)
def test_pista_invalida_preserva_a_regra(montar, campos):
    bancada = montar()
    assert not bancada.sugerir(CHAVE, campos)
    assert bancada.intencao.origem == Origem.REGRA
    assert not bancada.voz.processar_proximo()


def test_eureka_pode_colorir_descoberta_sem_criar_evidencia_ou_autorizacao(montar):
    liberacao = LiberacaoSintetica(CHAVE, "Os padrões coincidem.", ("Os padrões coincidem.",))
    bancada = montar(liberacao)
    projecao = iniciar_projecao()
    assert bancada.sugerir(CHAVE, PISTA)
    assert not bancada.voz.processar_proximo()
    assert bancada.sintetizador.chamadas == []
    assert publicar(bancada, liberacao) == ""
    assert not bancada.sugerir(CHAVE, {**PISTA, "reacao": "seria"})
    quadro = evento(projecao, "fim", 1, {"resultado": "concluido"})
    cena = bancada.observar(CHAVE.sessao, quadro, 10)
    assert (cena.expressao, cena.camada) == ("curiosa", "intencao")
    assert quadro.ferramentas == quadro.fontes == quadro.memoria == ()
    assert quadro.fala == ""
    assert bancada.intencao.reacao == Reacao.EUREKA


@pytest.mark.parametrize(
    ("desfecho", "expressao"),
    [("confirmado", "confirmacao"), ("recusado", "recusa"), ("falhou", "falha")],
)
def test_anuncio_e_desfecho_prevalecem_sobre_pista(montar, desfecho, expressao):
    bancada = montar()
    projecao = iniciar_projecao()
    assert bancada.sugerir(CHAVE, PISTA)
    quadro = evento(projecao, "ferramenta", 1, {"nome": "buscar_web"})
    cena = bancada.observar(CHAVE.sessao, quadro, 10)
    assert cena.expressao == "foco"
    assert bancada.intencao.origem == Origem.ESTADO_OPERACIONAL
    assert publicar(bancada) == ""
    assert bancada.voz.processar_proximo()
    assert bancada.sintetizador.chamadas[0][1] == "alerta"
    quadro = evento(projecao, "desfecho", 2, {"nome": "buscar_web", "desfecho": desfecho})
    cena = bancada.observar(CHAVE.sessao, quadro, 20)
    assert (cena.expressao, cena.camada) == (expressao, "pulso")
    assert bancada.observar("outra", quadro, 21) is None
    assert bancada.observar(CHAVE.sessao, replace(quadro, turno="outro"), 22) is None


@pytest.mark.parametrize("marca", ["[restrito:cpf]", "[restrito:cpf", "restrito:cpf]"])
def test_marcador_reserva_a_resposta_inteira_para_escrita(montar, marca):
    texto = f"A CPU completou 2 ciclos. Campo {marca}."
    # Mesmo uma expectativa oral cadastrada por engano não contorna o bloqueio.
    liberacao = LiberacaoSintetica(CHAVE, texto, ("A cê pê u completou dois ciclos.", f"Campo {marca}."))
    bancada = montar(liberacao)
    assert publicar(bancada, liberacao) == "somente_escrita"
    assert not bancada.voz.processar_proximo()
    assert bancada.sintetizador.chamadas == []
    assert bancada.aviso_visual == AVISO_POR_ESCRITO


def test_divergencia_no_ultimo_trecho_recusa_tambem_o_primeiro(montar):
    liberacao = replace(
        LIBERACAO,
        trechos_orais_aprovados=(LIBERACAO.trechos_orais_aprovados[0], "Outra terminação."),
    )
    bancada = montar(liberacao)
    assert publicar(bancada, liberacao) == "somente_escrita"
    assert not bancada.voz.processar_proximo()
    assert bancada.sintetizador.chamadas == []


def test_expansao_acima_do_limite_recusa_a_publicacao_inteira(montar):
    texto = " ".join(["CPU"] * 60)
    oral = " ".join(["cê pê u"] * 60)
    liberacao = LiberacaoSintetica(CHAVE, texto, (oral,))
    bancada = montar(liberacao)
    assert publicar(bancada, liberacao) == "somente_escrita"
    assert not bancada.voz.processar_proximo()


@pytest.mark.parametrize("modo", [Modo.DISCRETO, Modo.SILENCIOSO])
def test_modos_limitam_intensidade_e_preservam_a_politica_de_audio(montar, modo):
    bancada = montar(modo=modo)
    assert bancada.sugerir(CHAVE, PISTA)
    assert bancada.intencao.intensidade == Intensidade.BAIXA
    if modo == Modo.SILENCIOSO:
        assert publicar(bancada) == "mudo"
        assert not bancada.voz.processar_proximo()
        assert bancada.sintetizador.chamadas == []
    else:
        assert publicar(bancada) == ""
        assert bancada.voz.processar_proximo()
        projecao = iniciar_projecao()
        quadro = evento(projecao, "desfecho", 1, {"nome": "buscar_web", "desfecho": "confirmado"})
        cena = bancada.observar(CHAVE.sessao, quadro, 10)
        assert cena.camada != "pulso"
        assert cena.intensidade == "baixa"


@pytest.mark.parametrize("falha", ["sintese", "audio", "reproducao"])
def test_falha_descarta_o_restante_e_informa_por_escrito(montar, falha):
    primeiro = LIBERACAO.trechos_orais_aprovados[0]
    motor = SintetizadorSimulado(
        falhar_com=[primeiro] if falha == "sintese" else (),
        invalido=[primeiro] if falha == "audio" else (),
    )
    bancada = montar(
        sintetizador=motor,
        reprodutor=ReprodutorSimulado(falhar_com=[primeiro] if falha == "reproducao" else ()),
    )
    assert publicar(bancada) == ""
    assert bancada.voz.processar_proximo()
    assert not bancada.voz.processar_proximo()
    assert bancada.voz.estado.desfecho == "falhou"
    assert bancada.reprodutor.iniciados == []
    assert motor.chamadas == [(primeiro, "neutro")]
    assert bancada.aviso_visual == AVISO_POR_ESCRITO


def test_presenca_segue_reprodutor_e_interrupcao_tem_escopo(montar):
    liberar_sintese = Event()
    motor = SintetizadorSimulado(bloqueio=liberar_sintese)
    bancada = montar(sintetizador=motor, reprodutor=ReprodutorSimulado(segurar=True))
    projecao = iniciar_projecao()

    def cena_atual(agora):
        quadro = projecao.aplicar(bancada.voz.estado.mensagem())
        return bancada.observar(CHAVE.sessao, quadro, agora)

    assert publicar(bancada) == ""
    bancada.voz.iniciar()
    try:
        assert motor.em_sintese.wait(2)
        assert cena_atual(1).camada != "audio"
        liberar_sintese.set()
        assert bancada.reprodutor.tocando.wait(2)
        assert cena_atual(2).expressao == "falando"
        assert not bancada.voz.interromper("usuario_falou", sessao=CHAVE.sessao, turno="antigo")
        assert bancada.voz.interromper("usuario_falou", sessao=CHAVE.sessao, turno=CHAVE.turno)
        assert cena_atual(3).camada != "audio"
        assert bancada.voz.estado.desfecho == "cancelada"
        assert bancada.voz.encerrar()
        assert bancada.reprodutor.concluidos == []
        assert len(motor.chamadas) == 1
    finally:
        liberar_sintese.set()


def test_sintese_que_termina_apos_troca_de_turno_nao_toca(montar):
    liberar = Event()
    bancada = montar(sintetizador=SintetizadorSimulado(bloqueio=liberar))
    assert publicar(bancada) == ""
    bancada.voz.iniciar()
    try:
        assert bancada.sintetizador.em_sintese.wait(2)
        bancada.voz.novo_turno(CHAVE.sessao, "turno-seguinte")
        # A conclusão do trecho novo funciona como barreira para o consumidor único.
        assert bancada.voz.falar(CHAVE.sessao, "turno-seguinte", ["Controle sintético."]) == ""
        liberar.set()
        assert bancada.reprodutor.tocando.wait(2)
        assert bancada.reprodutor.iniciados == ["Controle sintético."]
    finally:
        liberar.set()
