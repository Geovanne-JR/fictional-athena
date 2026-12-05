"""F08 v0 + F07 — cenários de iniciativa com sinais SINTÉTICOS e tarefas da Ariadne (só contagens).
Tarefa pendente, prazo próximo, retomada, oportunidade contextual, silêncio, "não interromper", revogação.
Sugestão nunca vira ação; revogar tira da fila/tela, mas não desfaz o que já foi visto."""
from datetime import date

import pytest

import sinteticos as s
from athena.ariadne import Tarefas
from athena.iniciativa import (FONTE_TAREFAS, Candidata, Cartao, Contexto, PortaoDeIniciativa, Politica, Sinal,
                               sinais_de_tarefas)
from athena.persistencia import Armazem

HOJE = date(2026, 12, 5)
LIVRE = dict(conexao="c1", sessao="pronta", hora_local=15)


def ctx(rev=0, **kw):
    return Contexto(revisao=rev, **{**LIVRE, **kw})


def portao(**pol):
    return PortaoDeIniciativa(Politica(**{"intervalo_global_s": 600, "intervalo_fonte_s": 1800, **pol}))


def mostrar(p, c, agora):
    cand = p.proxima(c, agora)
    return p.apresentar(cand, c, agora) if isinstance(cand, Candidata) else cand


@pytest.fixture
def tarefas(tmp_path):
    t = Tarefas(Armazem(tmp_path / "m", s.registro()))
    for titulo, prazo in (("entregar relatório secreto", "2026-12-01"), ("revisar slides", "2026-12-07"),
                          ("ler artigo", ""), ("organizar estante", "")):
        t.criar(titulo, prazo=prazo, origem=f"cria tarefa {titulo}", turno="ab12")
    t.mudar_estado("#3", "em_andamento", origem="comecei a tarefa #3", turno="ab13")
    yield t
    t.arm.fechar()


def test_sinais_saem_das_contagens_e_o_cartao_nunca_mostra_titulo(tarefas):
    sinais = sinais_de_tarefas(tarefas.resumo(HOJE), 0)
    assert {x.finalidade for x in sinais} == {"tarefas_vencidas", "prazo_proximo", "retomar_projeto"}
    p = portao(intervalo_global_s=0, intervalo_fonte_s=0)
    for x in sinais:
        p.consentir(FONTE_TAREFAS, x.finalidade)
        assert p.admitir(x, 0) == "aceito"
    textos = []
    for t in range(3):
        c = mostrar(p, ctx(t), 10 + t)
        textos.append(c.texto)
    assert any("1 tarefa(s) com prazo vencido" in x for x in textos)
    assert any("vencem nos próximos 3 dia(s)" in x for x in textos)
    assert any("em andamento" in x for x in textos)
    assert not any(t in " ".join(textos) for t in ("relatório", "secreto", "slides", "artigo", "estante"))


def test_tarefa_pendente_sem_prazo_vira_lembrete_generico(tmp_path):
    sinais = sinais_de_tarefas({"abertas": 2, "vencidas": 0, "prazo_proximo": 0, "em_andamento": 0}, 0)
    assert [(x.finalidade, dict(x.parametros)) for x in sinais] == [("tarefas_abertas", {"n": 2})]


def test_sem_consentimento_da_ariadne_nada_entra(tarefas):
    p = portao()
    assert {p.admitir(x, 0) for x in sinais_de_tarefas(tarefas.resumo(HOJE), 0)} == {"sem_consentimento"}


def test_consentir_uma_finalidade_nao_libera_as_outras(tarefas):
    p = portao()
    p.consentir(FONTE_TAREFAS, "prazo_proximo")
    res = {x.finalidade: p.admitir(x, 0) for x in sinais_de_tarefas(tarefas.resumo(HOJE), 0)}
    assert res == {"tarefas_vencidas": "sem_consentimento", "prazo_proximo": "aceito",
                   "retomar_projeto": "sem_consentimento"}


def test_oportunidade_contextual_de_ajuda_e_so_sugestao():
    p = portao()
    p.consentir("rotina_sintetica", "ajuda_contextual")
    assert p.admitir(Sinal("rotina_sintetica", "ajuda_contextual", "manha", 0, 3600, "info", "inicio_do_dia",
                           {"n": 4}), 0) == "aceito"
    c = mostrar(p, ctx(), 10)
    assert c.texto == "Parece um bom momento para revisar suas 4 tarefa(s) abertas. Quer ajuda?"
    assert not hasattr(c, "executar") and not hasattr(c, "acao")


def test_silencio_segura_tudo_e_ao_sair_nao_vem_rajada():
    p = portao()
    p.consentir("rotina_sintetica", "ajuda_contextual")
    for k in ("a", "b", "c"):
        p.admitir(Sinal("rotina_sintetica", "ajuda_contextual", k, 0, 7200, "urgente", "x", {"n": 1}), 0)
    assert p.proxima(ctx(0, silencio=True), 10) == "silencio"
    assert isinstance(mostrar(p, ctx(1), 20), Cartao)
    assert p.proxima(ctx(2), 21) == "frequencia"                      # a urgência não fura o intervalo


def test_pedido_para_nao_interromper_adia_sem_descartar():
    p = portao()
    p.consentir("rotina_sintetica", "ajuda_contextual")
    p.admitir(Sinal("rotina_sintetica", "ajuda_contextual", "k", 0, 3600, "util", "x", {"n": 1}), 0)
    assert p.proxima(ctx(0, nao_interromper=True), 10) == "nao_interromper"
    assert p.resumo()["na_fila"] == 1
    assert isinstance(mostrar(p, ctx(1), 20), Cartao)


def test_revogar_tira_da_fila_e_da_tela_e_diz_que_o_visto_nao_volta(tarefas):
    p = portao(intervalo_global_s=0, intervalo_fonte_s=0)
    sinais = sinais_de_tarefas(tarefas.resumo(HOJE), 0)
    for x in sinais:
        p.consentir(FONTE_TAREFAS, x.finalidade)
        p.admitir(x, 0)
    visto = mostrar(p, ctx(0), 10)
    assert p.confirmar_exibicao(visto)
    r = p.revogar(FONTE_TAREFAS)
    assert (r.removidas_da_fila, r.retiradas_da_tela, r.ja_vistas) == (2, 1, 1)
    assert not p.vigente(visto)
    assert "não dá para desfazer o que já foi mostrado" in r.texto()
    assert "apaguei" not in r.texto().lower() and "esqueci" not in r.texto().lower()


def test_sugestao_nunca_altera_tarefa(tarefas):
    antes = tarefas.resumo(HOJE)
    p = portao()
    x = sinais_de_tarefas(antes, 0)[0]
    p.consentir(FONTE_TAREFAS, x.finalidade)
    p.admitir(x, 0)
    c = mostrar(p, ctx(), 10)
    p.agora_nao(c, 11)
    assert tarefas.resumo(HOJE) == antes                                # nada foi concluído/alterado por sugestão
