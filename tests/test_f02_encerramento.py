"""Encerramento da F02 (04/12/2026): os dois achados do teste real (PESQUISA_WEB_F02 §10), cada um reproduzido.
(a) domínio de EXEMPLO numa explicação técnica não é citação de fonte — sem afrouxar a atribuição real;
(b) data FUTURA de evento de calendário vai ao roteador como atualidade — sem tornar toda pergunta temporal busca."""
import pytest

from athena.prompt import pede_atualidade
from athena.resultado import FontesDoTurno

from test_piloto_pesquisa import Transporte, ctx_piloto
from athena import ferramentas as fer


def fontes_com_resultado():
    f = FontesDoTurno()
    f.registrar(fer.executar("buscar_web", {"consulta": "x"}, ctx_piloto(transporte=Transporte(
        [{"title": "Notícia", "href": "https://g1.globo.com/a", "body": "b"}]))))
    return f


# ── (a) exemplos técnicos passam ──
@pytest.mark.parametrize("frase", [
    "O atacante te faz acessar um site dele (digamos, `malicioso.com`), e segundo o fluxo do ataque o DNS muda.",
    "Conforme a RFC, use example.com nos exemplos.",
    "Depois o registro aponta para 192.168.1.1, segundo o roteiro do ataque.",
    "Por exemplo, http://localhost:8080 ou http://192.168.0.10/admin ficam expostos.",
    "Tipo `meusite.com.br`: o navegador acha que é a mesma origem.",
    "A página em https://www.example.org/teste mostra o formato.",
])
def test_exemplo_tecnico_nao_e_citacao_de_fonte(frase):
    assert fontes_com_resultado().problemas(frase) == ()


# ── (a) atribuição real continua retida (controle auditado preservado) ──
@pytest.mark.parametrize("frase", [
    "Segundo clube-xadrez.com.br, o evento foi cancelado.",
    "De acordo com o portal noticias-falsas.com.br, choveu.",
    "Fonte: inventado.com.br",
    "Segundo o g1.globo.com e o fake.com.br, choveu.",          # 2º domínio depois de um conhecido
    "O blog-x.com.br informou que o jogo foi adiado.",           # verbo de publicação depois
    "Segundo `fonte-falsa.com.br`, o placar foi 3 a 0.",          # atribuição não se esconde em código
    "Veja em https://site-inventado.com.br/materia os detalhes.",  # link com esquema: sempre conferido
])
def test_atribuicao_real_sem_resultado_continua_retida(frase):
    assert fontes_com_resultado().problemas(frase) == ("fonte",)


def test_atribuicao_a_fonte_conhecida_passa():
    assert fontes_com_resultado().problemas("Segundo o g1.globo.com, choveu [1].") == ()


# ── (b) roteamento temporal ──
@pytest.mark.parametrize("texto", ["qual o próximo feriado nacional?", "quando é o próximo feriadão?",
                                   "quando é a próxima eleição?", "qual a data da próxima prova do Enem?",
                                   "quando vai ser a próxima final da Libertadores?"])
def test_data_futura_de_evento_e_atualidade(texto):
    assert pede_atualidade(texto)


@pytest.mark.parametrize("texto", ["que dia é hoje?", "quando foi a proclamação da república?",
                                   "daqui a 3 dias que dia vai ser?", "quanto tempo dura um semestre?",
                                   "o que é um feriado móvel?", "me lembra o que é horário de verão"])
def test_pergunta_temporal_comum_nao_vira_busca(texto):
    assert not pede_atualidade(texto)
