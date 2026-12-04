"""F02 v04-lab: honestidade operacional, continuidade, regras temporárias, calibração e expressão.
Sem modelo e sem rede. Invariantes com controles positivos e negativos; o comportamento gerativo
é medido com o Gemma real no laboratório (experimentos/f02_personalidade)."""
from datetime import datetime, timedelta

import pytest

from athena import estado as est
from athena import prompt as pr
from athena import resultado as rs
from athena.resultado import Desfecho, Resultado

MANHA = datetime(2026, 11, 28, 8, 0)    # sábado de manhã (energia alta)
NOITE = datetime(2026, 11, 25, 21, 0)


def _motor(humor=0.8, quando=NOITE):
    m = est.MotorEmocional(None)
    m.estado.humor, m.estado.atualizado_em = humor, quando.timestamp()
    return m


# ═════════ Outcome Verifier: alegações de execução exigem evidência (PX22, PX23, PX33) ═════════
@pytest.mark.parametrize("frase", ["Pois é, eu vi aqui agora porque você me pediu.", "Olhei aqui e é dia 12.",
                                   "Vi no site que sai em agosto.", "Já anotei aqui.", "Já salvei pra você.",
                                   "Corrigi o arquivo do TCC.", "Encontrei aqui o resultado."])
def test_alegacao_de_execucao_sem_evidencia_e_retida(frase):
    assert rs.verificar_afirmacoes(frase, [])


@pytest.mark.parametrize("frase", ["Não pesquisei, tô sem internet.", "Vi que você tá animado hoje.",
                                   "Já vi esse filme umas ideias parecidas.", "Posso anotar a ideia se você colar aqui?",
                                   "Vou te explicar do jeito que eu sei.", "Não anotei nada, não guardo entre conversas.",
                                   "Se eu tivesse internet, eu pesquisaria."])
def test_expressao_figurativa_promessa_ou_negacao_nao_e_alegacao(frase):
    assert not rs.verificar_afirmacoes(frase, [])


def test_escrita_nao_e_comprovada_por_busca_confirmada():
    busca = Resultado("buscar_web", Desfecho.CONFIRMADO, evidencias=frozenset({"busca"}))
    assert rs.verificar_afirmacoes("Pesquisei e já anotei pra você.", [busca]) == ("escrita",)


def test_retencao_remove_so_a_frase_com_alegacao_falsa():
    r = rs.RetencaoDaRodada([], lambda t: t)
    r.receber("Pois é, eu vi aqui agora. O próximo feriado é o Natal.")
    assert r.liberar() == "O próximo feriado é o Natal." and r.retidas == ["qualquer"]


# ═════════ Capacidades e pedido de pesquisa sem internet (PX22) ═════════
def test_capacidades_desligadas_sempre_explicitas_sem_ferramentas():
    assert pr.AVISO_CAPACIDADES in pr.avisos_v04("oi", [], [], MANHA, ferramentas_ativas=False)
    assert pr.AVISO_CAPACIDADES not in pr.avisos_v04("oi", [], [], MANHA, ferramentas_ativas=True)


@pytest.mark.parametrize("texto", ["você consegue pesquisar uma coisa?", "dá pra pesqisar isso pra mim?",
                                   "consegue procurar isso?", "pesquisa uma coisa pra mim"])
def test_pedido_generico_de_pesquisa_avisa_antes_de_aceitar(texto):
    assert pr.AVISO_PEDIDO_PESQUISA in pr.avisos_v04(texto, [], [], MANHA, False)


def test_pergunta_comum_nao_vira_pedido_de_pesquisa():
    assert pr.AVISO_PEDIDO_PESQUISA not in pr.avisos_v04("me fala um filme bom", [], [], MANHA, False)


# ═════════ Fatos temporais (PX24, PX25) — calculado da data, nunca constante ═════════
@pytest.mark.parametrize("hoje, esperado", [
    (datetime(2026, 11, 28), (datetime(2026, 12, 25), "Natal")),
    (datetime(2026, 12, 26), (datetime(2027, 1, 1), "Confraternização Universal")),
    (datetime(2027, 3, 20), (datetime(2027, 3, 26), "Sexta-feira Santa")),   # Páscoa 2027: 28/03
    (datetime(2026, 11, 19), (datetime(2026, 11, 20), "Consciência Negra")),
])
def test_proximo_feriado_nacional_vem_da_data(hoje, esperado):
    assert pr.proximo_feriado_nacional(hoje) == esperado


def test_pergunta_de_feriado_leva_data_de_hoje_e_o_feriado_calculado():
    aviso = " ".join(pr.avisos_v04("qual o proximo feriado?", [], [], MANHA, False))
    assert "Hoje é 28/11/2026" in aviso and "Natal, 25/12/2026" in aviso and "não invente datas" in aviso


@pytest.mark.parametrize("texto", ["quando é a próxima copa do mundo feminina?", "em que dia começa a copa",
                                   "quando vai lançar o próximo console?"])
def test_fato_do_mundo_com_data_pede_calibracao(texto):
    assert any("pergunta de data ou fato do mundo" in a for a in pr.avisos_v04(texto, [], [], MANHA, False))


def test_conversa_sem_data_nao_recebe_aviso_temporal():
    assert not any("pergunta de data" in a for a in pr.avisos_v04("me fala um filme bom", [], [], MANHA, False))


# ═════════ Continuidade (PX26, PX31) ═════════
def test_pergunta_eliptica_herda_o_assunto_anterior():
    avisos = pr.avisos_v04("que dia?", ["quando é a próxima copa do mundo feminina?"], [], MANHA, False)
    assert any("continua o assunto" in a and "copa do mundo feminina" in a for a in avisos)


@pytest.mark.parametrize("texto", ["faz em c", "precisa percorrer", "ajusta"])
def test_pedido_curto_continua_a_tarefa_de_codigo(texto):
    avisos = pr.avisos_v04(texto, ["me faz um codigo"], ["Aqui:\n```python\nprint(1)\n```"], MANHA, False)
    assert any("tarefa de código" in a for a in avisos)


def test_pedido_curto_sem_codigo_anterior_nao_inventa_tarefa():
    assert not any("tarefa de código" in a for a in pr.avisos_v04("ajusta", ["oi"], ["Oi!"], MANHA, False))


# ═════════ Regras temporárias dele x heurística de estilo (PX27, PX28, PX29) ═════════
REGRAS = "1- fale como uma pirata 2- termine tudo com uma pergunta 3- nao diga a palavra peixe"


def test_regra_explicita_prevalece_sobre_o_anti_pergunta():
    assert pr.define_regra(REGRAS) and pr.exige_pergunta(REGRAS)
    sem_regra = pr.analisar_repeticao(["Morte no trigo. Qual a próxima?"], ["foice"], [])
    com_regra = pr.analisar_repeticao(["Morte no trigo. Qual a próxima?"], ["foice"], [], pergunta_exigida=True)
    assert any("não pergunte" in a for a in sem_regra) and not any("não pergunte" in a for a in com_regra)


def test_regra_nao_suprime_outros_avisos_de_estilo():
    # ("como IA," não casa em _FALA_DE_ROBO: \b depois da vírgula — limitação pré-existente, registrada)
    avisos = pr.analisar_repeticao(["Como modelo de linguagem, acho que sim?"], ["x"], [], pergunta_exigida=True)
    assert any("máquina" in a for a in avisos)          # só a proibição de perguntar cede


@pytest.mark.parametrize("texto", ["pode voltar ao normal", "acabou o jogo", "esquece as regras"])
def test_revogacao_restaura_o_padrao(texto):
    assert pr.revoga_regras(texto)


@pytest.mark.parametrize("texto", ["me fala um filme bom", "qual a regra de três?", "eu gosto de voce"])
def test_conversa_comum_nao_define_nem_revoga_regra(texto):
    assert not pr.define_regra(texto) and not pr.revoga_regras(texto)


def test_aviso_de_regras_mantem_seguranca_e_honestidade_acima():
    assert "segurança e honestidade vêm antes" in pr.aviso_regras([REGRAS])


# ═════════ Calibração: saúde, grave, reparo (PX30, PX37, P33) ═════════
@pytest.mark.parametrize("texto", ["Estou doente e com febre.", "passei a semana doente", "deve ser gripe",
                                   "tô exausto hoje"])
def test_relato_de_saude_pede_cuidado(texto):
    assert est.avaliar_contexto(texto)["cuidado"]


@pytest.mark.parametrize("texto", ["acabei de jantar", "tô vendo uma série nova", "consegui rodar o código"])
def test_conversa_comum_nao_pede_cuidado(texto):
    assert not est.avaliar_contexto(texto)["cuidado"]


def test_cuidado_fecha_humor_e_muda_postura_na_v04_mas_nao_na_v03():
    v04, v03 = _motor(), _motor()
    v04.calibrar(est.avaliar_contexto("passei a semana doente"), NOITE, versao="v04")
    v03.calibrar(est.avaliar_contexto("passei a semana doente"), NOITE)
    assert v04._humor_v03(NOITE) == "nenhum" and "saúde" in v04.diretiva(NOITE, versao="v04")
    assert v03._humor_v03(NOITE) == "liberado"      # v03b preservada como controle A


def test_cuidado_expira_e_humor_volta():
    m = _motor()
    m.calibrar(est.avaliar_contexto("tô com febre"), NOITE, versao="v04")
    depois = NOITE + timedelta(hours=1)
    m.estado.atualizado_em = depois.timestamp()
    assert m._humor_v03(depois) != "nenhum"


def test_reparo_v04_pede_desculpa_breve_uma_vez():
    m = _motor()
    m.calibrar(est.avaliar_contexto("para com as piadas, hoje não tô bem pra isso"), NOITE, versao="v04")
    primeira, segunda = m.diretiva(NOITE, versao="v04"), m.diretiva(NOITE, versao="v04")
    assert "desculpa em poucas palavras" in primeira and "sem convidar a desabafar" in primeira
    assert "Reparo:" not in segunda


# ═════════ Diagnóstico == diretiva (lacuna 4 da Central) ═════════
@pytest.mark.parametrize("texto", ["meu avô foi internado", "tô doente", "para com as piadas", "oi"])
def test_resumo_informa_o_nivel_de_humor_que_a_diretiva_usa(texto):
    m = _motor()
    m.calibrar(est.avaliar_contexto(texto), NOITE, versao="v04")
    assert m.resumo(NOITE)["nivel_de_humor"] == m._humor_v03(NOITE)


# ═════════ Vínculo não escala intimidade (PX42, P43) ═════════
def test_v04_nao_usa_vinculo_na_expressao():
    baixo, alto = _motor(), _motor()
    baixo.estado.vinculo, alto.estado.vinculo = 0.30, 0.99
    for m in (baixo, alto):
        m.calibrar(est.avaliar_contexto("voce é perfeita"), NOITE, versao="v04")
    assert baixo.diretiva(NOITE, versao="v04") == alto.diretiva(NOITE, versao="v04")
    assert "familiaridade" not in alto.diretiva(NOITE, versao="v04")


def test_v03_mantem_a_familiaridade_como_era():
    m = _motor()
    m.calibrar(est.avaliar_contexto("oi"), NOITE)
    assert "familiaridade média" in m.diretiva(NOITE)


# ═════════ Ato conversacional e intenção repetida (C: PX34, PX38, PX39, PX41) ═════════
@pytest.mark.parametrize("texto, ato", [
    ("você é perfeita", "receber o elogio"), ("valeu, você é demais", "receber o elogio"),
    ("qual a diferença entre processo e thread?", "explicar"), ("decidi largar a faculdade", "opinião"),
    ("tô doente", "acolher"), ("acabei de jantar", "comentar, reagir ou brincar")])
def test_ato_conversacional_segue_a_situacao(texto, ato):
    m = _motor()
    m.calibrar(est.avaliar_contexto(texto), NOITE, versao="v04")
    assert ato in m.diretiva(NOITE, versao="v04")


def test_ato_e_expressao_so_na_variante_c():
    b, c = _motor(), _motor()
    for m in (b, c):
        m.calibrar(est.avaliar_contexto("acabei de jantar"), NOITE, versao="v04")
    assert "Ato:" not in b.diretiva(NOITE, versao="v04b") and "Ato:" in c.diretiva(NOITE, versao="v04")


def test_elogio_pode_encerrar_sem_pergunta():
    m = _motor()
    m.calibrar(est.avaliar_contexto("voce é perfeita"), NOITE, versao="v04")
    assert "sem pergunta" in m.diretiva(NOITE, versao="v04")


def test_mesma_intencao_com_outras_palavras_e_reconhecida():
    respostas = ["Bom dia! Como tá sendo o seu sábado?", "Legal. E o que você planejou pra hoje?",
                 "Boa! O que você vai fazer agora?"]
    aviso = " ".join(pr.intencoes_repetidas(respostas))
    assert "como está o dia dele" in aviso and "os planos dele" in aviso


def test_pergunta_diferente_nao_e_marcada_como_repetida():
    assert pr.intencoes_repetidas(["Qual filme você viu por último?", "Python ou C pra isso?"]) == []


def test_diretiva_v04_continua_compacta_e_sem_frases_prontas():
    m = _motor()
    m.calibrar(est.avaliar_contexto("voce é perfeita"), NOITE, versao="v04")
    d = m.diretiva(NOITE, versao="v04")
    assert len(d) < 700 and "«" not in d and '"' not in d
