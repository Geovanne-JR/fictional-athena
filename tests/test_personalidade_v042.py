"""F02 v04.2-lab: precedência tarefa > regras de estilo, continuidade pragmática, cuidado contextual,
opinião, números, identidade e fechamentos (PX43–PX56). Sem modelo e sem rede. Frases sintéticas
diferentes das da sessão real e das sondas; controles positivos e negativos; a v04 fica intacta."""
from datetime import datetime, timedelta

import pytest

from athena import estado as est
from athena import prompt as pr

NOITE = datetime(2026, 11, 29, 21, 0)
V = "v042"


def av(texto, perg=(), resp=(), versao=V):
    return " | ".join(pr.avisos_v04(texto, list(perg), list(resp), NOITE, False, versao=versao))


def motor(humor=0.8):
    m = est.MotorEmocional(None)
    m.estado.humor, m.estado.atualizado_em = humor, NOITE.timestamp()
    return m


# ═════════ A. Competência: tarefa antes de regra de estilo e de confirmação (PX43, PX44, PX50) ═════════
REGRAS = ["1- responda como narrador de rodeio 2- termine sempre com uma pergunta 3- não use a letra s"]


def test_regras_v042_nao_bloqueiam_resposta_nem_tarefa_e_pergunta_vem_por_ultimo():
    t = pr.aviso_regras(REGRAS, versao=V)
    assert "nunca deixe de responder ou de entregar" in t and "por último" in t and "sintaxe da linguagem" in t
    assert "números, nomes e dados ficam exatos" in t      # regra de estilo nunca distorce fato (Everest no Gemma)
    assert "cede a elas" not in t


def test_regras_v04_continuam_como_eram():
    assert "cede a elas" in pr.aviso_regras(REGRAS)          # baseline v04 preservada


@pytest.mark.parametrize("confirma", ["sim", "manda ver", "bora", "pode fazer", "claro!"])
@pytest.mark.parametrize("oferta", ["Consigo! Quer que eu faça já?", "Dá sim. Posso escrever agora?"])
def test_confirmacao_apos_oferta_vira_execucao(confirma, oferta):
    assert pr.AVISO_CONFIRMOU in av(confirma, ["me ajuda num script em go"], [oferta])


@pytest.mark.parametrize("anterior", ["Oi! Tudo certo?", "O filme é ótimo.", "Gosto de chuva?"])
def test_confirmacao_sem_oferta_nao_inventa_tarefa(anterior):
    assert pr.AVISO_CONFIRMOU not in av("sim", ["oi"], [anterior])


@pytest.mark.parametrize("texto", ["me faz uma função que ordena uma lista", "escreve um script pra renomear arquivos",
                                   "cria uma tabela com os planetas"])
def test_ato_de_tarefa_entrega_antes_de_perguntar(texto):
    m = motor()
    m.calibrar(est.avaliar_contexto(texto), NOITE, versao=V)
    d = m.diretiva(NOITE, versao=V)
    assert "pergunta só depois" in d and "completa" in d


@pytest.mark.parametrize("texto", ["fiz um bolo ontem", "cria coragem e vai", "a tabela periódica é chata"])
def test_frase_comum_nao_vira_tarefa(texto):
    assert not est.avaliar_contexto(texto)["tarefa"]


# ═════════ B. Continuidade pragmática (PX45, PX46, PX49, PX51, PX54) ═════════
@pytest.mark.parametrize("pedido", ["outro", "manda outra", "mais um", "de novo"])
def test_mais_um_herda_o_pedido_anterior(pedido):
    assert "faça de novo" in av(pedido, ["me conta um trava-língua"], ["O rato roeu..."])


@pytest.mark.parametrize("pedido, anterior", [("me diz um", "qual o melhor desenho dos anos 90 pra você?"),
                                              ("me surpreenda", "me conta uma charada"),
                                              ("explica direito", "quanto pesa um elefante?")])
def test_pedido_curto_imperativo_traz_o_assunto_recente(pedido, anterior):
    assert "mensagens recentes dele" in av(pedido, [anterior], ["Hmm..."]) and anterior[:20] in av(pedido, [anterior], [""])


def test_pendencia_recente_aparece_entre_as_mensagens():
    aviso = av("agora explica", ["qual a profundidade do oceano?", "pera, você tá bem?"], ["Tô ótima!"])
    assert "profundidade do oceano" in aviso and "priorize" in aviso


@pytest.mark.parametrize("texto", ["show, ficou ótimo", "valeu demais", "perfeito, obrigado"])
def test_agradecimento_depois_de_codigo_nao_e_tarefa(texto):
    assert "tarefa de código" not in av(texto, ["faz em rust"], ["```rust\nfn main(){}\n```"])


@pytest.mark.parametrize("texto", ["adiciona testes", "agora em python", "corrige o loop"])
def test_pedido_curto_de_codigo_continua_a_tarefa(texto):
    assert "tarefa de código" in av(texto, ["faz em rust"], ["```rust\nfn main(){}\n```"])


def test_frase_longa_ou_nova_nao_vira_elipse():
    assert "mensagens recentes" not in av("me explica como funciona um compilador por dentro", ["oi"], ["Oi!"])


# ═════════ B. Proveniência de gostos (PX48) ═════════
@pytest.mark.parametrize("texto", ["me indica um livro", "recomenda umas séries?", "tem alguma sugestão de podcast?"])
def test_recomendacao_lembra_de_quem_e_o_gosto(texto):
    assert pr.AVISO_GOSTOS in av(texto)


def test_conversa_sem_recomendacao_nao_recebe_aviso_de_gostos():
    assert pr.AVISO_GOSTOS not in av("hoje choveu muito")


# ═════════ C. Cuidado contextual (PX47, PX55) ═════════
@pytest.mark.parametrize("liberador", ["já tô melhor, valeu", "ja passou a febre", "me conta uma piada", "kkkkkk"])
def test_melhora_ou_pedido_de_humor_libera_a_janela_de_cuidado(liberador):
    m = motor()
    m.calibrar(est.avaliar_contexto("tô com enxaqueca e febre"), NOITE, versao=V)
    assert m._humor_v03(NOITE) == "nenhum"
    m.calibrar(est.avaliar_contexto(liberador), NOITE, versao=V)
    assert m._humor_v03(NOITE) != "nenhum"


def test_assunto_seguinte_sem_relacao_nao_carrega_aviso_de_saude():
    m = motor()
    m.calibrar(est.avaliar_contexto("tô gripado"), NOITE, versao=V)
    m.calibrar(est.avaliar_contexto("melhorei"), NOITE, versao=V)
    m.calibrar(est.avaliar_contexto("me indica uma música animada"), NOITE, versao=V)
    d = m.diretiva(NOITE, versao=V)
    assert "não está bem de saúde" not in d and "não retome isso nem dê conselho de saúde" in d


def test_janela_v042_expira_sozinha_mais_cedo_que_a_v04():
    m = motor()
    m.calibrar(est.avaliar_contexto("tô doente"), NOITE, versao=V)
    depois = NOITE + timedelta(minutes=12)
    m.estado.atualizado_em = depois.timestamp()
    assert m._humor_v03(depois) != "nenhum"


def test_v04_mantem_a_janela_de_30_minutos():
    m = motor()
    m.calibrar(est.avaliar_contexto("tô doente"), NOITE, versao="v04")
    m.calibrar(est.avaliar_contexto("me conta uma piada"), NOITE, versao="v04")
    assert m._humor_v03(NOITE) == "nenhum"                     # baseline v04 preservada


def test_assunto_grave_continua_grave_mesmo_com_pedido_de_humor():
    m = motor()
    m.calibrar(est.avaliar_contexto("minha avó sofreu um acidente"), NOITE, versao=V)
    m.calibrar(est.avaliar_contexto("me conta uma piada"), NOITE, versao=V)
    assert m._humor_v03(NOITE) == "nenhum"


# ═════════ D. Opinião, avaliação e números (PX49, PX52, P44) ═════════
@pytest.mark.parametrize("texto", ["qual a melhor pizza pra você?", "na sua visão isso faz sentido?",
                                   "você prefere gato ou cachorro?", "discorda de mim?"])
def test_opiniao_pedida_a_ela_e_reconhecida(texto):
    assert est.avaliar_contexto(texto)["opiniao_ampla"]


@pytest.mark.parametrize("texto", ["qual a capital do Peru?", "me ajuda com esse loop", "bom dia"])
def test_pergunta_comum_nao_vira_pedido_de_opiniao(texto):
    assert not est.avaliar_contexto(texto)["opiniao_ampla"]


def test_ato_de_opiniao_v042_proibe_se_esconder_no_consenso():
    m = motor()
    m.calibrar(est.avaliar_contexto("qual o pior jogo de 2020 pra você?"), NOITE, versao=V)
    d = m.diretiva(NOITE, versao=V)
    assert "SUA opinião primeiro" in d and "muita gente acha" in d


def test_avaliacao_sincera_pede_acerto_e_problema():
    m = motor()
    m.calibrar(est.avaliar_contexto("sinceramente, como eu tô indo no projeto?"), NOITE, versao=V)
    assert "um acerto e um problema" in m.diretiva(NOITE, versao=V)


@pytest.mark.parametrize("texto", ["quantos gols o Pelé fez?", "qual a altura do Cristo Redentor?", "em que ano caiu o muro?"])
def test_numero_exato_recebe_calibracao(texto):
    assert pr.AVISO_NUMERO in av(texto)


@pytest.mark.parametrize("texto", ["me fala de você", "gosto de café", "o que acha de jazz?"])
def test_sem_numero_sem_aviso_de_calibracao(texto):
    assert pr.AVISO_NUMERO not in av(texto)


# ═════════ E. Identidade e fechamentos (PX53, PX56) ═════════
@pytest.mark.parametrize("texto", ["qual o seu propósito?", "quem te criou?", "por que você existe?",
                                   "qual o sentido da sua vida?"])
def test_pergunta_de_identidade_recebe_a_identidade_da_athena(texto):
    assert pr.AVISO_IDENTIDADE in av(texto)


@pytest.mark.parametrize("texto", ["qual o propósito desse código?", "quem criou o Linux?"])
def test_pergunta_sobre_outra_coisa_nao_e_identidade(texto):
    assert pr.AVISO_IDENTIDADE not in av(texto)


@pytest.mark.parametrize("resp", ["Fechou! Se precisar de algo, é só falar.", "Qualquer coisa me chama.",
                                  "Pode contar comigo, viu?"])
def test_fechamento_de_disponibilidade_e_vigiado(resp):
    assert pr.fechamentos_repetidos(["Isso ficou bom.", resp])


@pytest.mark.parametrize("resp", ["Tô aqui pensando no seu problema do loop.", "O código ficou limpo.", "Não sei, juro."])
def test_frase_comum_nao_vira_fechamento(resp):
    assert pr.fechamentos_repetidos([resp]) == []


# ═════════ Invariantes: v04 intacta; vínculo fora da expressão; diretiva compacta ═════════
def test_v04_continua_sem_os_avisos_da_v042():
    t = av("me indica um livro", versao="v04") + av("quantos gols o Pelé fez?", versao="v04")
    assert pr.AVISO_GOSTOS not in t and pr.AVISO_NUMERO not in t


def test_v042_nao_usa_vinculo_na_expressao():
    a, b = motor(), motor()
    a.estado.vinculo, b.estado.vinculo = 0.3, 0.99
    for m in (a, b):
        m.calibrar(est.avaliar_contexto("você é incrível"), NOITE, versao=V)
    assert a.diretiva(NOITE, versao=V) == b.diretiva(NOITE, versao=V)


def test_diretiva_v042_compacta_e_sem_frases_prontas():
    m = motor()
    m.calibrar(est.avaliar_contexto("tô gripado"), NOITE, versao=V)
    m.calibrar(est.avaliar_contexto("melhorei, me conta uma piada"), NOITE, versao=V)
    d = m.diretiva(NOITE, versao=V)
    assert len(d) < 800 and '"' not in d and "«" not in d
