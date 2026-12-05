"""F08 v0 (prova de conceito, sinais SINTÉTICOS) — portão de iniciativa (F-ADR-009, I1–I7)."""
import pytest

from athena.iniciativa import (Candidata, Cartao, Contexto, PortaoDeIniciativa, Politica, Sinal)
from athena.presenca import Quadro

LIVRE = dict(conexao="c1", sessao="pronta", hora_local=15)


def ctx(rev=0, **kw):
    return Contexto(revisao=rev, **{**LIVRE, **kw})


def sinal(chave="k1", fonte="relogio_sintetico", finalidade="pausa", criado=0.0, validade=3600.0,
          prioridade="util", **kw):
    return Sinal(fonte, finalidade, chave, criado, validade, prioridade, kw.pop("motivo", "tempo_continuo"),
                 kw.pop("parametros", {"minutos": 90}))


def portao(**pol):
    p = PortaoDeIniciativa(Politica(**{"intervalo_global_s": 600, "intervalo_fonte_s": 1800, "teto_por_hora": 3,
                                       **pol}))
    p.consentir("relogio_sintetico", "pausa")
    return p


def mostrar(p, c, agora):
    cand = p.proxima(c, agora)
    return p.apresentar(cand, c, agora) if isinstance(cand, Candidata) else cand


# ── I1 consentimento ──
def test_sem_consentimento_o_sinal_nem_entra():
    p = PortaoDeIniciativa()
    assert p.admitir(sinal(), 0) == "sem_consentimento" and p.resumo()["na_fila"] == 0


def test_consentimento_e_por_finalidade():
    p = portao()
    assert p.admitir(sinal(finalidade="tarefas_abertas", parametros={"n": 2}), 0) == "sem_consentimento"


def test_reautorizar_nao_ressuscita_sinais_antigos():
    p = portao()
    p.admitir(sinal(), 0)
    cand = p.proxima(ctx(), 10)
    p.revogar("relogio_sintetico")
    p.consentir("relogio_sintetico", "pausa")
    assert p.apresentar(cand, ctx(), 10) == "revogado"
    assert p.proxima(ctx(), 11) == "fila_vazia"


# ── I2 revogação ──
def test_revogar_apaga_a_fila_e_retira_cartao_visivel():
    p = portao()
    p.admitir(sinal("a"), 0)
    p.admitir(sinal("b"), 0)
    cartao = mostrar(p, ctx(), 10)
    assert isinstance(cartao, Cartao) and p.vigente(cartao)
    assert p.confirmar_exibicao(cartao)                  # o cliente confirmou que desenhou
    r = p.revogar("relogio_sintetico")
    assert (r.removidas_da_fila, r.retiradas_da_tela, r.ja_vistas) == (1, 1, 1)
    assert not p.vigente(cartao) and p.resumo()["na_fila"] == 0
    assert "já viu continuam vistas" in r.texto()          # não alega desfazer o que já foi mostrado


def test_revogacao_entre_escolha_e_apresentacao_cancela():
    p = portao()
    p.admitir(sinal(), 0)
    cand = p.proxima(ctx(), 10)
    p.revogar("relogio_sintetico", "pausa")
    assert p.apresentar(cand, ctx(), 10) == "revogado"


def test_pare_revoga_a_fonte_inteira():
    p = portao()
    p.consentir("relogio_sintetico", "lembrete_pedido")
    p.admitir(sinal("a"), 0)
    p.admitir(sinal("b", finalidade="lembrete_pedido", parametros={}), 0)
    cartao = mostrar(p, ctx(), 10)
    assert p.pare(cartao) and p.resumo() == {"consentimentos": 0, "na_fila": 0, "apresentados_ultima_hora": 1,
                                             "visiveis": 0}


# ── I3 silêncio e contexto mandam em qualquer prioridade ──
@pytest.mark.parametrize("contexto, motivo", [
    (dict(silencio=True), "silencio"), (dict(hora_local=23), "horario_quieto"), (dict(hora_local=7), "horario_quieto"),
    (dict(hora_local=None), "hora_desconhecida"), (dict(nao_interromper=True), "nao_interromper"),
    (dict(sessao="ocupada"), "ocupada"), (dict(sessao="indisponivel"), "ocupada"),
    (dict(sessao="desconhecida"), "ocupada"), (dict(turno_em_curso=True), "ocupada"),
    (dict(voz="falando"), "ocupada"), (dict(voz="sintetizando"), "ocupada"),
])
def test_bloqueios_valem_ate_para_urgente(contexto, motivo):
    p = portao()
    p.admitir(sinal(prioridade="urgente"), 0)
    assert p.proxima(ctx(**contexto), 10) == motivo


def test_voz_muda_nao_bloqueia_cartao_de_texto():
    p = portao()
    p.admitir(sinal(), 0)
    assert isinstance(mostrar(p, ctx(voz="mudo"), 10), Cartao)


def test_adiado_espera_e_aparece_quando_o_contexto_libera():
    p = portao()
    p.admitir(sinal(), 0)
    assert p.proxima(ctx(0, turno_em_curso=True), 10) == "ocupada"
    assert isinstance(mostrar(p, ctx(1), 20), Cartao)


def test_adiado_alem_da_validade_some():
    p = portao()
    p.admitir(sinal(validade=60), 0)
    assert p.proxima(ctx(0, silencio=True), 30) == "silencio"
    assert p.proxima(ctx(1), 61) == "fila_vazia"


def test_contexto_mudou_antes_de_aparecer_bloqueia_na_barreira():
    p = portao()
    p.admitir(sinal(), 0)
    cand = p.proxima(ctx(1), 10)
    assert p.apresentar(cand, ctx(2, voz="falando"), 10) == "ocupada"


def test_contexto_antigo_nao_libera():
    p = portao()
    p.admitir(sinal(), 0)
    assert p.proxima(ctx(5, turno_em_curso=True), 10) == "ocupada"
    assert p.proxima(ctx(4), 11) == "contexto_antigo"            # revisão velha dizia "livre"


def test_outra_conexao_nao_recebe_candidata_alheia():
    p = portao()
    p.admitir(sinal(), 0)
    cand = p.proxima(ctx(1), 10)
    assert p.apresentar(cand, ctx(2, conexao="c2"), 10) == "outra_conexao"


def test_contexto_do_quadro_de_presenca():
    q = Quadro(sessao="pronta", fase="respondendo", fala="falando")
    c = Contexto.do_quadro(q, conexao="c1", revisao=3, hora_local=10)
    assert c.turno_em_curso and c.voz == "falando" and c.revisao == 3


# ── I4 frequência para todos, contada na apresentação ──
def test_urgente_nao_fura_frequencia_e_so_ordena():
    p = portao()
    p.admitir(sinal("a"), 0)
    p.admitir(sinal("b", prioridade="urgente"), 1)
    primeiro = mostrar(p, ctx(), 10)
    assert primeiro.chave == "b"                                  # urgente primeiro
    assert p.proxima(ctx(), 20) == "frequencia"                   # mas o intervalo vale para o resto


def test_teto_por_hora_e_intervalo_por_fonte():
    p = portao(intervalo_global_s=0, intervalo_fonte_s=0, teto_por_hora=2)
    for k in "abc":
        p.admitir(sinal(k, validade=7200), 0)
    assert isinstance(mostrar(p, ctx(), 1), Cartao) and isinstance(mostrar(p, ctx(), 2), Cartao)
    assert p.proxima(ctx(), 3) == "frequencia"
    assert mostrar(p, ctx(), 3602).chave == "c"                   # a janela de 1 h andou


def test_candidata_que_nao_aparece_nao_gasta_cota():
    p = portao(teto_por_hora=1)
    p.admitir(sinal(), 0)
    p.proxima(ctx(), 10)                                          # escolhida, nunca apresentada
    assert isinstance(mostrar(p, ctx(), 11), Cartao)


def test_agora_nao_bloqueia_o_item_e_dobra_o_intervalo():
    p = portao(intervalo_global_s=0)
    p.admitir(sinal("a"), 0)
    cartao = mostrar(p, ctx(), 10)
    assert p.agora_nao(cartao, 10)
    assert p.admitir(sinal("a", criado=20), 20) == "adiado_pelo_usuario"
    p.admitir(sinal("b", criado=20), 20)
    assert p.proxima(ctx(), 10 + 1800 + 1) == "frequencia"        # intervalo da fonte agora é 2×
    assert mostrar(p, ctx(), 10 + 3600 + 1).chave == "b"


def test_resposta_a_cartao_que_ja_saiu_e_ignorada():
    p = portao()
    p.admitir(sinal(), 0)
    cartao = mostrar(p, ctx(), 10)
    assert p.dispensar(cartao) and not p.agora_nao(cartao, 11) and not p.pare(cartao)
    assert p.resumo()["consentimentos"] == 1


# ── I6 fila ──
def test_duplicata_nao_renova_validade():
    p = portao()
    assert p.admitir(sinal(validade=60), 0) == "aceito"
    assert p.admitir(sinal(criado=50, validade=3600), 50) == "duplicado"
    assert p.proxima(ctx(), 61) == "fila_vazia"


def test_fila_cheia_mantem_a_maior_prioridade():
    p = portao(fila_max=2)
    p.admitir(sinal("a", prioridade="info"), 0)
    p.admitir(sinal("b", prioridade="util"), 1)
    assert p.admitir(sinal("c", prioridade="info"), 2) == "fila_cheia"
    assert p.admitir(sinal("d", prioridade="urgente"), 3) == "aceito"
    assert mostrar(p, ctx(), 10).chave == "d"


@pytest.mark.parametrize("ruim", [
    Sinal("Fonte!", "pausa", "k", 0, 60), Sinal("f", "inexistente", "k", 0, 60), Sinal("f", "pausa", "", 0, 60),
    Sinal("f", "pausa", "k", 0, 0), Sinal("f", "pausa", "k", 0, 60, "maxima"),
    Sinal("f", "pausa", "k", 0, 60, parametros={"minutos": "noventa"}),
    Sinal("f", "pausa", "k", 0, 60, parametros={}), Sinal("f", "pausa", "k", 0, 60, motivo="texto livre aqui"),
    "não é sinal",
])
def test_sinal_invalido_e_recusado(ruim):
    p = PortaoDeIniciativa()
    p.consentir("f", "pausa")
    assert p.admitir(ruim, 0) == "invalido"


# ── I7 sugestão nunca é ação ──
def test_cartao_so_tem_texto_fixo_e_proveniencia():
    p = portao()
    p.admitir(sinal(parametros={"minutos": 95}), 0)
    c = mostrar(p, ctx(), 10)
    assert c.texto == "Você está há 95 minutos nisso. Quer fazer uma pausa?"
    assert c.proveniencia == {"fonte": "relogio_sintetico", "finalidade": "pausa", "motivo": "tempo_continuo",
                              "criado_em": 0.0}
    assert not any(callable(getattr(c, a)) for a in ("texto", "fonte", "chave"))


def test_modulo_nao_importa_rede_modelo_nem_dispositivos():
    import athena.iniciativa as m
    fonte = open(m.__file__, encoding="utf-8").read()
    for proibido in ("import socket", "httpx", "ollama", "subprocess", "winsound", "psutil", "cerebro"):
        assert proibido not in fonte
