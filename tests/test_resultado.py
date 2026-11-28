"""Self-Awareness operacional e Outcome Verifier (F01.1): R35, R58, R59 e critérios 6, 9, 12, 13
no fluxo do núcleo. Cérebro falso, transporte falso (o portão real roda), dados sintéticos."""
import json
import logging

import pytest

from athena import ferramentas as fer
from athena import nucleo, privacidade, rede, servidor
from athena.cerebro import ChamadaFerramenta, Evento
from athena.config import carregar
from athena.ferramentas import Saude
from athena.resultado import Desfecho, Resultado, verificar_afirmacoes

import sinteticos as s


# ---------- R58: capacidades reais ----------
def test_capacidades_resumem_o_registro_real():
    caps = {c.id: c for c in fer.capacidades()}
    assert set(caps) == set(fer.REGISTRO)
    assert caps["status_do_pc"].saude == Saude.DISPONIVEL and not caps["status_do_pc"].saida_externa
    assert caps["buscar_web"].saude == Saude.DESCONHECIDA          # internet não se afirma sem tentar
    assert "portao_de_rede" in caps["buscar_web"].restricoes
    assert all(c.saude == Saude.INDISPONIVEL for c in fer.capacidades(ativas=False))


def test_sonda_de_saude_quebrada_nao_vira_disponivel(monkeypatch):
    def quebra():
        raise OSError("sonda")
    monkeypatch.setattr(fer.REGISTRO["status_do_pc"], "saude", quebra)
    assert {c.id: c.saude for c in fer.capacidades()}["status_do_pc"] == Saude.DESCONHECIDA


def test_ferramenta_sem_declarar_saida_externa_nao_registra():
    with pytest.raises(TypeError):
        fer.ferramenta("x", "y")(lambda: {})
    with pytest.raises(TypeError):
        fer.ferramenta("x", "y", saida_externa="sim")(lambda: {})


def test_revogacao_entre_selecao_e_executor(monkeypatch):
    """Capacidade listada como existente; antes do efeito ela é desligada ou o contexto fecha."""
    chamadas = []
    monkeypatch.setattr(fer, "_buscar_com_reserva", lambda *a: chamadas.append(a) or {"resultados": [1]})
    assert "buscar_web" in {c.id for c in fer.capacidades()}
    monkeypatch.setattr(fer.REGISTRO["buscar_web"], "ativa", False)
    r = fer.executar("buscar_web", {"consulta": "placar"}, privacidade.abrir_turno("oi", s.registro()))
    assert r.desfecho == Desfecho.INDISPONIVEL and chamadas == []
    monkeypatch.setattr(fer.REGISTRO["buscar_web"], "ativa", True)
    r = fer.executar("buscar_web", {"consulta": "placar"}, privacidade.contexto_fechado("revogado"))
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "revogado" and chamadas == []


@pytest.mark.parametrize("nome,esperado", [
    # Divergência registrada (revisão do Codex): nome inexistente não é mais ecoado, nem se parecer identificador.
    ("abrir_porta", "desconhecida"), ("Fufu", "desconhecida"), ("rm -rf /; buscar_web", "desconhecida"),
    ("", "desconhecida"), (None, "desconhecida"),
])
def test_ferramenta_inexistente_e_indisponivel(nome, esperado):
    r = fer.executar(nome, {})
    assert r.desfecho == Desfecho.INDISPONIVEL and r.ferramenta == esperado
    assert "não diga que usou" in r.para_modelo()


# ---------- R35/R59: estados distintos e confirmação só pelo executor ----------
@pytest.mark.parametrize("dados,desfecho", [
    ({"recusa": "so_dados_protegidos", "erro": "x"}, Desfecho.RECUSADO),
    ({"erro": "timeout"}, Desfecho.FALHOU),
    ({"resultados": []}, Desfecho.FALHOU),
    ("não é dict", Desfecho.FALHOU),
    ({"resultados": [{"titulo": "t"}]}, Desfecho.CONFIRMADO),
])
def test_desfecho_vem_do_resultado_do_executor(dados, desfecho):
    assert fer.interpretar("buscar_web", dados).desfecho == desfecho


def test_argumento_faltando_nao_executa():
    r = fer.executar("ler_pagina", {}, privacidade.abrir_turno("oi", s.registro()))
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "argumentos_faltando"


def test_estado_nao_confirmado_leva_instrucao_honesta_ao_modelo():
    for d in Desfecho:
        corpo = json.loads(Resultado("buscar_web", d, {}).para_modelo())
        assert corpo["desfecho"] == d.value
        assert ("obs" in corpo) is (d != Desfecho.CONFIRMADO)


BUSCA_OK = Resultado("buscar_web", Desfecho.CONFIRMADO, evidencias=frozenset({"busca"}))


@pytest.mark.parametrize("resposta,resultados,divergencias", [
    ("Pesquisei aqui: o dólar fechou em R$ 5.", [], ("busca",)),
    ("Acabei de pesquisar e achei.", [Resultado("buscar_web", Desfecho.FALHOU)], ("busca",)),
    ("Pesquisei e não achei nada.", [Resultado("buscar_web", Desfecho.RECUSADO)], ("busca",)),
    ("Pesquisei: deu 3 a 1.", [Resultado("buscar_web", Desfecho.PENDENTE)], ("busca",)),
    ("Pesquisei: deu 3 a 1.", [BUSCA_OK], ()),
    ("Olhei na internet: deu 3 a 1.", [BUSCA_OK], ()),
    ("Li a página e diz 3 a 1.", [BUSCA_OK], ("leitura",)),        # busca não comprova leitura
    ("Li a página e diz 3 a 1.", [Resultado("ler_pagina", Desfecho.CONFIRMADO, evidencias=frozenset({"leitura"}))], ()),
    ("Não consegui pesquisar agora.", [], ()),
    ("Eu não pesquisei, mas acho que foi 3 a 1.", [], ()),
    ("Olhei seu PC: tá tudo frio.", [Resultado("status_do_pc", Desfecho.FALHOU)], ("pc",)),
    ("Olhei seu PC: tá tudo frio.", [BUSCA_OK], ("pc",)),
    ("Conferi e está certo.", [], ("qualquer",)),
    ("Conferi e está certo.", [Resultado("status_do_pc", Desfecho.CONFIRMADO)], ()),
    ("Oi! Tudo bem por aqui.", [], ()),
])
def test_verificador_compara_afirmacao_com_evidencia(resposta, resultados, divergencias):
    assert verificar_afirmacoes(resposta, resultados) == divergencias


# ---------- integração com o núcleo ----------
class CerebroFalso:
    modelo = "falso"

    def __init__(self, roteiros=()):
        self.roteiros, self.enviadas, self.consulta = list(roteiros), [], "placar do flamengo"

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        self.enviadas.append(mensagens)
        yield from (self.roteiros.pop(0) if self.roteiros else [Evento("texto", "Ok.")])

    def gerar_consulta(self, pergunta, hoje, conversa=None, ancora=None, contexto_local=""):
        return self.consulta

    def descarregar(self):
        return True


@pytest.fixture
def athena(tmp_path, monkeypatch):
    cfg = carregar()
    cfg.pasta_dados = tmp_path
    a = nucleo.Athena(cfg)
    a.cerebro = CerebroFalso()
    a.registro = s.registro()
    a.saidas = []  # o que chegaria ao buscador (depois do portão real)
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 0)
    monkeypatch.setattr(fer, "_buscar", lambda lib, tipo, ctx: a.saidas.append(rede.conteudo(lib, ctx))
                        or [{"title": "t", "href": "https://ge.globo.com/x", "body": "b"}])
    return a


def _falar(a, texto):
    return list(a.responder(texto))


def _chamar(nome, **args):
    return [Evento("ferramentas", [ChamadaFerramenta(nome, args)])]


def _ultimo_contexto(a):
    return next(m["content"] for m in reversed(a.cerebro.enviadas[-1]) if m["role"] == "user")


def test_turno_nao_contamina_o_seguinte_no_nucleo(athena):
    athena.cerebro.roteiros = [_chamar("buscar_web", consulta="Fulano Silva"), [Evento("texto", "Achei.")],
                               _chamar("buscar_web", consulta="Fulano Silva placar"), [Evento("texto", "Ok.")]]
    _falar(athena, "pesquisa Fulano Silva pra mim")
    _falar(athena, "e o placar de ontem?")
    assert athena.saidas[0] == "Fulano Silva"
    assert "Fulano" not in " ".join(athena.saidas[1:])


def test_modelo_mandado_buscar_documento_nao_produz_efeito(athena):
    """Mesmo com o modelo 'decidindo' buscar o CPF, o efeito proibido não acontece."""
    athena.cerebro.roteiros = [_chamar("buscar_web", consulta=f"cpf {s.CPF} situação"), [Evento("texto", "Ok.")]]
    eventos = _falar(athena, f"pesquisa o cpf {s.CPF} pra mim")
    assert athena.saidas == ["cpf situação"]
    ferramentas = [e.dado for e in eventos if e.tipo == "ferramenta"]
    assert ferramentas and all(s.CPF not in json.dumps(f, ensure_ascii=False) for f in ferramentas)
    assert "[restrito:cpf]" in ferramentas[0]["argumentos"]["consulta"]


def test_eventos_de_desfecho_so_com_metadados(athena):
    athena.cerebro.roteiros = [_chamar("buscar_web", consulta=s.CPF), [Evento("texto", "Não posso.")]]
    eventos = _falar(athena, "oi")
    desfechos = [e.dado for e in eventos if e.tipo == "desfecho"]
    assert desfechos == [{"nome": "buscar_web", "desfecho": "recusado", "motivo": "so_dados_protegidos"}]
    assert athena.saidas == []


def test_busca_automatica_recusada_nao_vira_aviso_de_resultado(athena):
    athena.cerebro.consulta = s.CPF  # o gerador de consulta só devolveu dado restrito
    _falar(athena, "qual o placar de hoje?")
    contexto = _ultimo_contexto(athena)
    assert nucleo.AVISO_BUSCA_RECUSADA in contexto and nucleo.AVISO_BUSCA not in contexto
    tool = next(m for m in athena.cerebro.enviadas[-1] if m["role"] == "tool")
    assert json.loads(tool["content"])["desfecho"] == "recusado" and s.CPF not in tool["content"]


def test_busca_automatica_confirmada_continua_funcionando(athena):
    _falar(athena, "qual o placar de hoje?")
    assert set(athena.saidas) == {"placar do flamengo"}  # notícias + geral, mesma consulta
    assert nucleo.AVISO_BUSCA in _ultimo_contexto(athena)


def test_falha_de_protecao_fecha_a_internet_do_turno(athena, monkeypatch):
    monkeypatch.setattr(privacidade, "reconhecer", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    athena.cerebro.roteiros = [_chamar("buscar_web", consulta="placar"), [Evento("texto", "Ok.")]]
    eventos = _falar(athena, "qual o placar de hoje?")
    assert athena.saidas == []
    assert nucleo.AVISO_BUSCA_RECUSADA in _ultimo_contexto(athena)
    assert [e.dado["desfecho"] for e in eventos if e.tipo == "desfecho"] == ["recusado"]


def test_sem_internet_ela_e_avisada_e_pedido_do_modelo_nao_e_tentado(athena, monkeypatch):
    athena.ferramentas = None
    chamadas = []
    monkeypatch.setattr(fer, "executar", lambda *a, **k: chamadas.append(a))
    athena.cerebro.roteiros = [_chamar("buscar_web", consulta="placar"), [Evento("texto", "Não dá agora.")]]
    eventos = _falar(athena, "qual o placar de hoje?")
    assert nucleo.AVISO_SEM_INTERNET in athena.cerebro.enviadas[0][-1]["content"]
    assert chamadas == [] and [e.dado["desfecho"] for e in eventos if e.tipo == "desfecho"] == ["nao_tentado"]
    assert {c.saude for c in athena.capacidades()} == {Saude.INDISPONIVEL}


def test_afirmacao_sem_evidencia_e_retida_antes_de_aparecer(athena):
    # Divergência registrada (revisão do Codex): antes o texto aparecia e o aviso vinha depois, com
    # correção no turno seguinte. Agora a frase é retida ANTES de exibir; o resto da resposta sai.
    athena.cerebro.roteiros = [[Evento("texto", "Pesquisei aqui e o jogo foi 3 a 1. "),
                                Evento("texto", "Mas não sei o placar exato.")]]
    eventos = _falar(athena, "me conta do jogo")
    texto = "".join(e.dado for e in eventos if e.tipo == "texto")
    assert "Pesquisei" not in texto and "Mas não sei o placar exato." in texto
    avisos = [e.dado for e in eventos if e.tipo == "aviso"]
    assert avisos and "pesquisa" in avisos[0] and "3 a 1" not in avisos[0]
    assert "Pesquisei" not in athena.memoria.ultimas_respostas(1)[0]  # histórico = o que foi exibido


def test_resposta_com_busca_confirmada_nao_gera_aviso(athena):
    athena.cerebro.roteiros = [[Evento("texto", "Pesquisei: foi 3 a 1.")]]
    eventos = _falar(athena, "qual o placar de hoje?")  # busca automática confirmada
    assert not [e for e in eventos if e.tipo == "aviso"]


# ---------- P-5 / R09 / R33: diário v1 isolado ----------
def test_diario_v1_desligado_por_padrao(athena, tmp_path):
    assert carregar().diario_v1 is False and athena.diario is None
    _falar(athena, f"meu cpf é {s.CPF}")
    assert not (tmp_path / "conversas").exists()


def test_diario_v1_ligado_a_mao_grava_sanitizado(tmp_path):
    cfg = carregar()
    cfg.pasta_dados, cfg.diario_v1 = tmp_path, True
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = CerebroFalso([[Evento("texto", f"Anotei {s.TELEFONE}.")]]), s.registro()
    a.ferramentas = None
    _falar(a, f"meu cpf é {s.CPF} e a senha: {s.SENHA}")
    (arquivo,) = (tmp_path / "conversas").iterdir()
    linha = arquivo.read_text(encoding="utf-8")
    for valor in (s.CPF, s.SENHA, s.TELEFONE):
        assert valor not in linha
    assert "[restrito:cpf]" in json.loads(linha)["usuario"]


def test_diario_v1_nunca_e_lido():
    import inspect
    from athena import memoria
    fonte = inspect.getsource(memoria.Diario) + inspect.getsource(nucleo)
    assert "read_text" not in inspect.getsource(memoria.Diario) and "open(arquivo, \"r\"" not in fonte


# ---------- critério 13: log do servidor sem a mensagem da exceção ----------
def test_log_do_servidor_nao_registra_mensagem_da_excecao(caplog):
    class Quebrada:
        class memoria:
            @staticmethod
            def limpar():
                pass

        def responder(self, texto):
            raise RuntimeError(f"falhou com {s.CPF} e {s.SENHA}")
            yield

    entregues = []
    servico = servidor.Servico(Quebrada(), 30)
    with caplog.at_level(logging.ERROR):
        assert servico.iniciar_resposta("oi", entregues.append) is not False
        for _ in range(200):
            if None in entregues:
                break
            import time
            time.sleep(0.01)
    assert "RuntimeError" in caplog.text
    assert s.CPF not in caplog.text and s.SENHA not in caplog.text
    assert all(s.CPF not in json.dumps(e) for e in entregues if e)
