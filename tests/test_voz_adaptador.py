"""F05 (experimental) — o que a voz pode falar (lista de permissão por canal) e a sincronia com a presença.
V1/V2 de F-ADR-008: só `texto` com canal "resposta"; rodapé nunca; memória/derivada de fatos → frase fixa."""
import threading

import pytest

from athena import voz as v
from athena.cerebro import Evento
from athena.presenca import Projecao
from athena.voz import AdaptadorDeFala, ReprodutorSimulado, SintetizadorSimulado, Voz


def montar():
    sint, repr_ = SintetizadorSimulado(), ReprodutorSimulado()
    voz = Voz(sint, repr_)
    return AdaptadorDeFala(voz), voz, sint, repr_


def drenar(voz):
    while voz.processar_proximo():
        pass


def falado(msgs):
    ad, voz, sint, repr_ = montar()
    for m in msgs:
        ad.aplicar(m)
    drenar(voz)
    return repr_.concluidos, sint, voz


def ini(turno="t1", sessao="s1"):
    return {"tipo": "inicio", "dado": {"turno": turno, "sessao": sessao}}


def txt(dado, canal="resposta", **kw):
    return {"tipo": "texto", "dado": dado, "canal": canal, "turno": "t1", **kw}


# ── lista de permissão ──
def test_resposta_aprovada_e_falada():
    tocados, *_ = falado([ini(), txt("Oi, tudo bem? Estou aqui.")])
    assert tocados == ["Oi, tudo bem?", "Estou aqui."]


@pytest.mark.parametrize("canal", ["rodape", "", None, "desconhecido", "RESPOSTA"])
def test_canal_fora_da_lista_nao_e_falado(canal):
    tocados, sint, _ = falado([ini(), txt("Fontes (1): Site X — https://x.com", canal=canal)])
    assert tocados == [] and sint.chamadas == []


@pytest.mark.parametrize("canal", ["memoria", "resposta_memoria"])
def test_memoria_fala_so_a_frase_fixa_nunca_os_valores(canal):
    tocados, sint, _ = falado([ini(), {"tipo": "desfecho", "dado": {"nome": "memoria", "operacao": "consultar"}},
                               txt("Tenho 2 anotações suas:\n• meu cachorro se chama Rex", canal=canal),
                               txt("• outra coisa", canal=canal)])
    assert tocados == [v.FRASE_NA_TELA]
    assert not any("Rex" in c[0] for c in sint.chamadas)


def test_erro_do_turno_fala_frase_fixa_em_alerta_nunca_o_dado():
    tocados, sint, _ = falado([ini(), {"tipo": "erro", "dado": "detalhe interno qualquer", "escopo": "turno", "turno": "t1"}])
    assert tocados == [v.FRASE_ERRO] and sint.chamadas == [(v.FRASE_ERRO, "alerta")]


def test_resposta_longa_demais_nao_e_falada_pela_metade():
    longa = " ".join(f"Frase número {i}." for i in range(v.MAX_TRECHOS_FALA + 3))
    tocados, sint, _ = falado([ini(), txt(longa)])
    assert tocados == [v.FRASE_LONGA]


def test_aviso_pensamento_ferramenta_e_fontes_nao_sao_falados():
    tocados, *_ = falado([ini(), {"tipo": "aviso", "dado": "trecho retido"}, {"tipo": "pensamento"},
                          {"tipo": "ferramenta", "dado": {"nome": "buscar_web", "argumentos": {"consulta": "x"}}},
                          {"tipo": "fontes", "dado": [{"titulo": "T", "url": "https://x.com"}]}])
    assert tocados == []


# ── escopo do turno ──
def test_nada_antes_do_inicio_nem_depois_do_fim():
    tocados, *_ = falado([txt("Antes."), ini(), txt("Durante."), {"tipo": "fim", "turno": "t1"}, txt("Depois.")])
    assert tocados == ["Durante."]


def test_mensagem_atrasada_de_outro_turno_e_ignorada():
    tocados, *_ = falado([ini("t1"), ini("t2") | {}, txt("Velha.", turno="t1"), txt("Nova.", turno="t2")])
    assert tocados == ["Nova."]


def test_inicio_repetido_nao_reabre_o_turno_e_seq_duplicado_nao_repete():
    tocados, *_ = falado([ini("t1"), txt("Um.", seq=1), txt("Um.", seq=1), {"tipo": "fim", "turno": "t1"}, ini("t1"),
                          txt("Dois.", seq=2)])
    assert tocados == ["Um."]


def test_novo_turno_interrompe_a_fala_do_anterior():
    ad, voz, sint, repr_ = montar()
    ad.aplicar(ini("t1"))
    ad.aplicar(txt("Primeira. Segunda. Terceira."))
    voz.processar_proximo()
    ad.aplicar(ini("t2"))
    ad.aplicar(txt("Outra.", turno="t2"))
    drenar(voz)
    assert repr_.concluidos == ["Primeira.", "Outra."]


@pytest.mark.parametrize("queda", [{"tipo": "desconexao"}, {"tipo": "erro", "dado": "x", "escopo": "sessao"}])
def test_desconexao_interrompe_e_cala(queda):
    ad, voz, sint, repr_ = montar()
    ad.aplicar(ini())
    ad.aplicar(txt("Um. Dois."))
    ad.aplicar(queda)
    ad.aplicar(txt("Três."))
    drenar(voz)
    assert repr_.concluidos == [] and voz.estado.motivo == "desconexao"


# ── sincronia com a projeção de presença (mesmo canal, sem mecanismo paralelo) ──
def test_presenca_mostra_falando_mesmo_depois_do_fim_e_volta_a_ociosa():
    proj = Projecao()
    for m in ({"tipo": "pronta", "dado": {"ocupada": False}}, ini()):
        proj.aplicar(m)
    repr_ = ReprodutorSimulado(segurar=True)
    voz = Voz(SintetizadorSimulado(), repr_, observador=lambda e: proj.aplicar(e.mensagem()))
    ad = AdaptadorDeFala(voz)
    ad.aplicar(ini())
    for m in (txt("Olá."), {"tipo": "fim", "dado": {"resultado": "concluido"}, "turno": "t1"}):
        ad.aplicar(m)
        proj.aplicar(m)
    t = threading.Thread(target=voz.processar_proximo)
    t.start()
    assert repr_.tocando.wait(2) and voz.sincronizar_avisos()
    assert proj.quadro.fase == "ociosa" and proj.quadro.fala == "falando"
    repr_.liberar.set()
    t.join(2)
    assert voz.sincronizar_avisos()
    assert proj.quadro.fala == "ociosa" and proj.quadro.fala_desfecho == "concluida"


def test_projecao_descarta_estado_de_voz_velho_ou_de_outro_turno():
    p = Projecao()
    for m in ({"tipo": "pronta", "dado": {"ocupada": False}}, ini("t2")):
        p.aplicar(m)
    p.aplicar({"tipo": "voz", "dado": {"estado": "falando", "revisao": 5, "turno": "t2"}})
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "ociosa", "revisao": 4, "turno": "t2"}}).fala == "falando"
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "ociosa", "revisao": 9, "turno": "t1"}}).fala == "falando"
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "cantando", "revisao": 10}}).fala == "falando"
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "falando", "revisao": True}}).fala == "falando"
    q = p.aplicar({"tipo": "voz", "dado": {"estado": "ociosa", "revisao": 11, "turno": "t2", "desfecho": "inventado"}})
    assert q.fala == "ociosa" and q.fala_desfecho == ""


def test_inicio_reinicia_a_fala_mas_mudo_continua_mudo_e_queda_limpa():
    p = Projecao()
    p.aplicar({"tipo": "pronta", "dado": {"ocupada": False}})
    p.aplicar({"tipo": "voz", "dado": {"estado": "mudo", "revisao": 1}})
    assert p.aplicar(ini("t1")).fala == "mudo"
    p.aplicar({"tipo": "voz", "dado": {"estado": "falando", "revisao": 2, "turno": "t1"}})
    p.aplicar({"tipo": "fim"})
    assert p.aplicar(ini("t2")).fala == "ociosa"
    assert p.aplicar({"tipo": "desconexao"}).fala == ""
    assert Projecao().aplicar(ini("t9")).fala == ""          # sem voz: campo vazio


def test_quadro_json_tem_a_fala_e_nao_tem_texto():
    p = Projecao()
    p.aplicar({"tipo": "voz", "dado": {"estado": "ociosa", "revisao": 1, "motivo": "x" * 500}})
    d = p.quadro.para_json()
    assert d["fala"] == "ociosa" and len(d["fala_motivo"]) <= 40


# ── núcleo: o canal sai marcado na origem ──
def test_nucleo_marca_resposta_e_rodape(tmp_path):
    from test_piloto_pesquisa import Transporte, athena_piloto
    a = athena_piloto(tmp_path, Transporte(), roteiros=[[Evento("texto", "Foi 2 a 1 [1].")]])
    textos = [(e.canal, e.dado) for e in a.responder("qual o placar do jogo de ontem?") if e.tipo == "texto"]
    assert [c for c, _ in textos] == ["resposta", "rodape"] and "Fontes (" in textos[1][1]


def test_nucleo_marca_turnos_de_memoria(tmp_path):
    from test_memoria_manutencao import GRAFOS, athena
    a = athena(tmp_path)
    for pedido in (f"anota que {GRAFOS}", "lista minhas anotações", f"esquece que {GRAFOS}"):
        canais = {e.canal for e in a.responder(pedido) if e.tipo == "texto"}
        assert canais == {"memoria"}, pedido


def test_nucleo_marca_resposta_derivada_de_fatos_e_a_voz_nao_a_fala(tmp_path):
    from test_memoria_recuperacao import anotar, athena
    a = athena(tmp_path)
    anotar(a, "anota que gosto de xadrez")
    eventos = list(a.responder("bora jogar xadrez hoje"))
    assert "gosto de xadrez" in str(a.cerebro.enviadas[-1])            # o fato foi entregue ao modelo
    textos = [e for e in eventos if e.tipo == "texto"]
    assert textos and {e.canal for e in textos} == {"resposta_memoria"}
    tocados, sint, _ = falado([ini()] + [txt(e.dado, canal=e.canal) for e in textos])
    assert tocados == [v.FRASE_NA_TELA]


def test_nucleo_resposta_comum_sai_no_canal_resposta(tmp_path):
    from test_piloto_pesquisa import Transporte, athena_piloto
    a = athena_piloto(tmp_path, Transporte(), roteiros=[[Evento("texto", "Oi! Tudo certo por aqui.")]])
    textos = [e for e in a.responder("oi, tudo bem?") if e.tipo == "texto"]
    assert textos and all(e.canal == "resposta" for e in textos)
