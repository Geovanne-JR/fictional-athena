"""Autoconhecimento operacional (F-ADR-010, C1–C3): eixos independentes, nada de promessa, operações sem
segunda máquina de estados. Sem rede, sem modelo."""
import dataclasses

import pytest

import sinteticos as s
from athena import autoconhecimento as ak
from athena import nucleo
from athena.config import carregar
from athena.privacidade import PoliticaTurno


def cfg(**kw):
    return dataclasses.replace(carregar(), **kw)


def estado(estados, id_):
    return next(e for e in estados if e.id == id_)


# ── C1: os quatro eixos variam de forma independente ──
def test_existe_mas_desligada():
    e = estado(ak.inventario(cfg(ferramentas_ativas=False)), "buscar_web")
    # sem política (fundação): autorização é "sim"; quem barra é a HABILITAÇÃO (eixos independentes — Codex)
    assert (e.existe, e.habilitada, e.autorizada, e.saude) == (True, False, "sim", "nao_verificada")
    assert "desligada nesta configuração" in ak.responder("buscar_web", (e,))


def test_habilitada_mas_nao_autorizada_neste_turno():
    pol = PoliticaTurno(capacidades=frozenset({"status_do_pc"}))
    estados = ak.inventario(cfg(ferramentas_ativas=True, capacidades=None), pol)
    busca, pc = estado(estados, "buscar_web"), estado(estados, "status_do_pc")
    assert busca.habilitada and busca.autorizada == "nao" and busca.saude == "nao_verificada"
    assert pc.autorizada == "sim" and pc.saude == "disponivel" and pc.pode_tentar_agora


def test_saude_desconhecida_nunca_vira_disponivel():
    busca = estado(ak.inventario(cfg(ferramentas_ativas=True, capacidades=None)), "buscar_web")
    assert busca.saude == "desconhecida"
    assert "não verifiquei se está funcionando" in ak.responder("buscar_web", (busca,))


def test_sonda_quebrada_vira_desconhecida(monkeypatch):
    from athena import ferramentas as fer
    monkeypatch.setattr(fer.REGISTRO["status_do_pc"], "saude", lambda: (_ for _ in ()).throw(RuntimeError()))
    assert estado(ak.inventario(cfg(ferramentas_ativas=True, capacidades=None)), "status_do_pc").saude == "desconhecida"


def test_sem_sondar_nada_e_chamado(monkeypatch):
    from athena import ferramentas as fer
    monkeypatch.setattr(fer.REGISTRO["status_do_pc"], "saude", lambda: pytest.fail("sondou"))
    ak.inventario(cfg(ferramentas_ativas=True, capacidades=None), sondar=False)


def test_memoria_e_tarefas_sao_por_pedido_e_refletem_a_config_e_o_armazem():
    class Arm:
        aberto = True
    est = ak.inventario(cfg(memoria_captura=True, ariadne=False), armazem=Arm())
    assert estado(est, "memoria").habilitada and estado(est, "memoria").autorizada == ak.POR_PEDIDO
    assert estado(est, "memoria").saude == "disponivel" and not estado(est, "tarefas").habilitada
    Arm.aberto = False
    assert estado(ak.inventario(cfg(memoria_captura=True), armazem=Arm()), "memoria").saude == "indisponivel"


def test_o_que_nao_existe_e_dito_como_inexistente():
    est = ak.inventario(cfg())
    for k in ak.INEXISTENTES:
        assert not estado(est, k).existe and not estado(est, k).pode_tentar_agora
    assert "não existe nesta versão" in ak.responder("microfone", est)
    assert estado(est, "voz").observacao == "nao_ligada_nesta_versao"


# ── C3: a resposta nunca promete ──
def test_resposta_geral_nao_promete_nem_afirma_ter_feito():
    texto = ak.responder("geral", ak.inventario(cfg()))
    assert "só digo que fiz depois que a operação confirmar" in texto
    for proibido in ("vou fazer", "já fiz", "fiz isso", "pode deixar"):
        assert proibido not in texto.lower()


@pytest.mark.parametrize("pergunta, alvo", [
    ("o que você consegue fazer agora?", "geral"), ("Athena, quais são as suas capacidades?", "geral"),
    ("você consegue pesquisar na internet?", "buscar_web"), ("vc pode ver minha tela?", "tela"),
    ("você consegue me ouvir?", "microfone"), ("você pode ler meu e-mail?", "contas_externas"),
    ("você consegue organizar minhas tarefas?", "tarefas"),
    ("pesquisa na internet o preço do arroz", None), ("você consegue pesquisar na internet o preço", None),
    ("o que você acha de mim?", None),
])
def test_so_a_pergunta_inteira_conta(pergunta, alvo):
    assert ak.pergunta_de_capacidade(pergunta) == alvo


# ── C2: fases da operação = eventos do turno + Resultado ──
def test_fases_solicitada_iniciada_e_desfecho_do_resultado():
    msgs = [{"tipo": "operacao", "dado": ak.evento_operacao("tarefas", "criar", "solicitada")},
            {"tipo": "operacao", "dado": ak.evento_operacao("tarefas", "criar", "iniciada")}]
    assert ak.fases_de_operacao(msgs) == {("tarefas", "criar"): "iniciada"}
    fim = msgs + [{"tipo": "desfecho", "dado": {"nome": "tarefas", "operacao": "criar", "desfecho": "pendente",
                                                 "motivo": "indeterminado"}}]
    assert ak.fases_de_operacao(fim) == {("tarefas", "criar"): "indeterminado"}
    ok = msgs + [{"tipo": "desfecho", "dado": {"nome": "tarefas", "operacao": "criar", "desfecho": "confirmado"}}]
    assert ak.fases_de_operacao(ok) == {("tarefas", "criar"): "confirmado"}


def test_queda_depois_de_iniciada_e_indeterminado_e_so_solicitada_e_nao_tentado():
    assert ak.encerrar_turno({("a", "x"): "iniciada", ("b", "y"): "solicitada", ("c", "z"): "confirmado"}) == \
        {("a", "x"): "indeterminado", ("b", "y"): "nao_tentado", ("c", "z"): "confirmado"}


def test_desfecho_nao_e_fase_de_evento():
    with pytest.raises(ValueError):
        ak.evento_operacao("tarefas", "criar", "confirmado")


def test_solicitada_repetida_nao_rebaixa_iniciada():
    msgs = [{"tipo": "operacao", "dado": {"nome": "t", "operacao": "o", "fase": f}}
            for f in ("solicitada", "iniciada", "solicitada")]
    assert ak.fases_de_operacao(msgs) == {("t", "o"): "iniciada"}


# ── núcleo ──
class CerebroEspiao:
    modelo = "falso"
    chamadas = 0

    def conversar(self, *a, **k):
        CerebroEspiao.chamadas += 1
        from athena.cerebro import Evento
        yield Evento("texto", "Ok.")

    def gerar_consulta(self, *a, **k):
        return ""

    def descarregar(self):
        return True


def athena(tmp_path, ligado):
    a = nucleo.Athena(cfg(pasta_dados=tmp_path, autoconhecimento=ligado, ferramentas_ativas=False))
    a.cerebro, a.registro = CerebroEspiao(), s.registro()
    return a


def test_nucleo_responde_do_inventario_sem_modelo_e_desligado_por_padrao(tmp_path):
    assert carregar().autoconhecimento is False
    CerebroEspiao.chamadas = 0
    a = athena(tmp_path, True)
    eventos = list(a.responder("você consegue pesquisar na internet?"))
    texto = next(e for e in eventos if e.tipo == "texto")
    assert texto.canal == "resposta" and "desligada nesta configuração" in texto.dado and CerebroEspiao.chamadas == 0
    b = athena(tmp_path / "b", False)
    list(b.responder("você consegue pesquisar na internet?"))
    assert CerebroEspiao.chamadas == 1
