"""Encerramento da F03 (04/12/2026): interações da memória com o verificador de alegações, a pesquisa, o
histórico e o Privacy Core que não estavam cobertas por um teste dedicado."""
import pytest

from athena import resultado as rs
from athena.cerebro import Evento

from test_memoria_manutencao import GRAFOS, athena, falar, fatos


@pytest.mark.parametrize("frase", ["Pronto, apaguei essa anotação.", "Já removi da memória.", "Corrigi a anotação.",
                                   "Troquei a anotação por outra.", "Limpei sua memória."])
def test_alegacao_de_manutencao_pelo_modelo_e_retida(frase):
    assert rs.verificar_afirmacoes(frase, []) == ("manutencao",)


@pytest.mark.parametrize("frase", ["Esqueci de te falar uma coisa.", "Você corrigiu o código?",
                                   "A memória RAM ficou cheia.", "Apaguei o rascunho do e-mail que eu ia sugerir."])
def test_conversa_comum_nao_vira_alegacao_de_manutencao(frase):
    assert "manutencao" not in rs.verificar_afirmacoes(frase, [])


def test_modelo_dizendo_que_apagou_sem_pedido_nao_aparece_e_nada_muda(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    a.cerebro.conversar = lambda *x, **k: iter([Evento("texto", "Pronto, apaguei essa anotação.")])
    eventos = list(a.responder("me esquece um pouco, tô cansado"))
    texto = "".join(e.dado for e in eventos if e.tipo == "texto")
    assert "apaguei" not in texto.lower() and fatos(tmp_path) == [GRAFOS]
    assert any("alteração da memória" in e.dado for e in eventos if e.tipo == "aviso")
