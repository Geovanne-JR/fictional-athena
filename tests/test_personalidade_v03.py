"""F02 v0.3 (laboratório): Context Appraiser, Social Calibration, Expressive Spectrum e avisos de
capacidade. Sem modelo, sem rede. O modo "base" continua coberto pelos testes de estado existentes."""
import json
from datetime import datetime, timedelta

from athena.estado import MotorEmocional, avaliar_contexto
from athena.prompt import AVISO_SEM_ARQUIVOS, AVISO_SEM_MEMORIA, avisos_de_capacidade

NOITE = datetime(2026, 11, 25, 21, 0)  # energia alta


def _motor_animado():
    m = MotorEmocional(None)
    m.estado.humor, m.estado.atualizado_em = 0.8, NOITE.timestamp()
    return m


def test_appraiser_le_a_situacao():
    assert avaliar_contexto("meu avô foi internado hoje")["gravidade"]
    assert avaliar_contexto("o erro é na linha 12")["foco"]
    assert avaliar_contexto("para com as piadas, hoje não tô bem pra isso")["sem_humor"] == "forte"
    assert avaliar_contexto("falando sério agora")["sem_humor"] == "leve"
    assert avaliar_contexto("me explica por que Saturno tem anéis")["explicacao"]
    assert avaliar_contexto("e aí, tudo certo?") == {"gravidade": False, "foco": False, "explicacao": False,
                                                     "sem_humor": None}


def test_extensao_acompanha_a_situacao():
    m = _motor_animado()
    m.calibrar(avaliar_contexto("acabei de jantar"), NOITE)
    assert "Extensão: uma ou duas frases, com algo que acrescente." in m.diretiva(NOITE)
    m.calibrar(avaliar_contexto("qual a diferença entre processo e thread?"), NOITE)
    assert "Extensão: explique o necessário" in m.diretiva(NOITE)       # curto não é raso
    m.calibrar(avaliar_contexto("meu avô foi internado"), NOITE)
    assert "Extensão: curta." in m.diretiva(NOITE)


def test_estado_traz_o_motivo_para_poder_ser_explicado():
    madrugada = datetime(2026, 11, 25, 3, 0)
    m = MotorEmocional(None)
    m.estado.atualizado_em = madrugada.timestamp()
    m.calibrar(avaliar_contexto("oi"), madrugada)
    assert "energia baixa (madrugada)" in m.diretiva(madrugada)          # PX20 aprovado


def test_assunto_grave_fecha_o_humor_na_hora_e_ele_volta_depois():
    m = _motor_animado()
    assert m._humor_v03(NOITE) == "liberado"
    m.calibrar(avaliar_contexto("meu avô foi internado"), NOITE)
    assert m._humor_v03(NOITE) == "nenhum"                       # P22: sem inércia
    assert "sério" in m.diretiva(NOITE) and "Extensão: curta." in m.diretiva(NOITE)
    depois = NOITE + timedelta(hours=1)
    m.estado.atualizado_em = depois.timestamp()
    assert m._humor_v03(depois) != "nenhum"                      # não é proibição permanente


def test_piada_rejeitada_pede_reparo_uma_vez_so():
    m = _motor_animado()
    m.calibrar(avaliar_contexto("para com as piadas, hoje não tô bem pra isso"), NOITE)
    primeira, segunda = m.diretiva(NOITE), m.diretiva(NOITE)
    assert "Reparo:" in primeira and "Reparo:" not in segunda   # P33: reparo breve, sem repetir
    assert "sem convidar a desabafar" in primeira and "volte ao assunto dele" in primeira
    assert "Humor: nenhum" in segunda


def test_incomodo_leve_tira_o_humor_sem_pedir_desculpas():
    m = _motor_animado()
    m.calibrar(avaliar_contexto("hoje não quero piadas"), NOITE)
    d = m.diretiva(NOITE)
    assert "Humor: nenhum" in d and "Reparo:" not in d


def test_diretiva_e_compacta_e_sem_frases_prontas():
    m = _motor_animado()
    m.calibrar(avaliar_contexto("me explica por que Saturno tem anéis"), NOITE)
    d = m.diretiva(NOITE)
    assert len(d) < 400 and '"' not in d and "‘" not in d


def test_calibracao_fica_em_ram_e_nao_muda_o_formato_salvo(tmp_path):
    arq = tmp_path / "estado.json"
    m = MotorEmocional(arq)
    m.calibrar(avaliar_contexto("para com as piadas, hoje não tô bem pra isso"), NOITE)
    m.salvar()
    salvo = json.loads(arq.read_text(encoding="utf-8"))
    assert not {"sem_humor_ate", "gravidade_ate", "reparo_pendente", "_foco"} & set(salvo)
    novo = MotorEmocional(arq)                                   # outra sessão: janelas zeradas
    assert novo._sem_humor_ate == 0.0 and not novo._reparo_pendente


def test_avisos_de_capacidade():
    assert avisos_de_capacidade("anota aí que minha prova é sexta") == [AVISO_SEM_MEMORIA]
    assert avisos_de_capacidade("corrige o bug do meu projeto lá na pasta do TCC") == [AVISO_SEM_ARQUIVOS]
    assert avisos_de_capacidade("o que é uma nota fiscal?") == []
    assert avisos_de_capacidade("como corrigir esse erro de sintaxe?") == []
