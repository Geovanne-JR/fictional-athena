"""F05 — achados da revisão independente do Codex (05/12/2026), cada um reproduzido antes da correção."""
import threading
import time
from dataclasses import replace

import pytest

from athena import reacoes as r
from athena import voz as v
from athena.presenca import Projecao, Quadro
from athena.reacoes import Diretor, Manifesto, carregar_manifesto
from athena.voz import AdaptadorDeFala, ReprodutorSimulado, SintetizadorSimulado, Voz, preparar_fala

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
EBML = b"\x1a\x45\xdf\xa3" + b"\x00" * 16


def drenar(voz):
    while voz.processar_proximo():
        pass


# 1 (bloqueador) — texto atrasado SEM turno durante outro turno não vira fala do turno novo
def test_texto_sem_turno_nao_e_falado():
    sint, repr_ = SintetizadorSimulado(), ReprodutorSimulado()
    voz = Voz(sint, repr_)
    ad = AdaptadorDeFala(voz)
    ad.aplicar({"tipo": "inicio", "dado": {"turno": "B", "sessao": "s"}})
    ad.aplicar({"tipo": "texto", "dado": "Resposta velha do turno A.", "canal": "resposta"})
    ad.aplicar({"tipo": "erro", "dado": "x", "escopo": "turno"})
    drenar(voz)
    assert sint.chamadas == []


# 1b (rejeitado com prova) — a marca de memória cobre o CONTEXTO inteiro, não só a rodada
def test_resposta_seguinte_com_derivada_no_historico_continua_marcada(tmp_path):
    from test_memoria_recuperacao import anotar, athena
    a = athena(tmp_path)
    anotar(a, "anota que gosto de xadrez")
    list(a.responder("bora jogar xadrez hoje"))                 # resposta derivada vai para o histórico
    canais = {e.canal for e in a.responder("e amanhã, que tal?") if e.tipo == "texto"}
    assert canais == {"resposta_memoria"}                       # o modelo ainda vê a derivada


# 2 — avisos serializados fora das threads de fala; observador pode encerrar a voz
def test_observador_lento_nao_atrasa_a_parada_nem_recebe_estado_velho_depois():
    vistos, liberar = [], threading.Event()

    def lento(est):
        if est.estado == "falando":
            liberar.wait(2)
        vistos.append(est)
    repr_ = ReprodutorSimulado(segurar=True)
    voz = Voz(SintetizadorSimulado(), repr_, observador=lento)
    voz.novo_turno("s", "t")
    voz.falar("s", "t", ["Um."])
    t = threading.Thread(target=voz.processar_proximo)
    t.start()
    assert repr_.tocando.wait(2)
    inicio = time.monotonic()
    voz.interromper()
    t.join(2)
    assert time.monotonic() - inicio < 0.5 and not t.is_alive()        # parou sem esperar o observador
    liberar.set()
    assert voz.sincronizar_avisos(2)
    revs = [e.revisao for e in vistos]
    assert revs == sorted(revs) and vistos[-1].desfecho == "cancelada"


def test_observador_que_encerra_a_voz_nao_trava():
    voz_ref = {}

    def encerra(est):
        if est.estado == "falando":
            voz_ref["v"].encerrar()
    voz = Voz(SintetizadorSimulado(), ReprodutorSimulado(), observador=encerra)
    voz_ref["v"] = voz
    voz.iniciar()
    voz.novo_turno("s", "t")
    voz.falar("s", "t", ["Um.", "Dois."])
    assert voz.sincronizar_avisos(3)
    fim = time.monotonic() + 3
    while voz.falar("s", "t", ["X."]) != "encerrada" and time.monotonic() < fim:
        time.sleep(0.01)
    assert voz.falar("s", "t", ["X."]) == "encerrada"
    assert voz.sincronizar_avisos(2)                   # o entregador terminou de esvaziar sem travar


def test_um_consumidor_por_vez_mantem_a_ordem():
    bloqueio = threading.Event()

    class Lento(SintetizadorSimulado):
        def sintetizar(self, texto, estilo, cancelar):
            if texto == "Um.":
                bloqueio.wait(2)
            return super().sintetizar(texto, estilo, cancelar)
    repr_ = ReprodutorSimulado()
    voz = Voz(Lento(), repr_)
    voz.novo_turno("s", "t")
    voz.falar("s", "t", ["Um.", "Dois."])
    t1 = threading.Thread(target=voz.processar_proximo)
    t1.start()
    time.sleep(0.05)
    t2 = threading.Thread(target=voz.processar_proximo)
    t2.start()
    time.sleep(0.05)
    bloqueio.set()
    t1.join(2), t2.join(2)
    assert repr_.concluidos == ["Um.", "Dois."]


# 3 — integridade e limites
def test_token_gigante_nao_e_truncado_e_a_resposta_vira_frase_fixa():
    gigante = "x" * 300
    assert gigante in preparar_fala(f"Veja {gigante} aqui.")[0] or any(gigante in t for t in preparar_fala(gigante))
    sint, repr_ = SintetizadorSimulado(), ReprodutorSimulado()
    voz = Voz(sint, repr_)
    ad = AdaptadorDeFala(voz)
    ad.aplicar({"tipo": "inicio", "dado": {"turno": "t", "sessao": "s"}})
    ad.aplicar({"tipo": "texto", "dado": gigante, "canal": "resposta", "turno": "t"})
    drenar(voz)
    assert repr_.concluidos == [v.FRASE_LONGA]


def test_limite_de_trechos_conta_o_turno_inteiro_nao_so_a_fila():
    voz = Voz(SintetizadorSimulado(), ReprodutorSimulado(), max_trechos=3)
    voz.novo_turno("s", "t")
    assert voz.falar("s", "t", ["A.", "B."]) == ""
    drenar(voz)
    assert voz.falar("s", "t", ["C.", "D."]) == "limite_excedido"


def test_recusa_durante_a_reproducao_nao_vira_concluida():
    repr_ = ReprodutorSimulado(segurar=True)
    voz = Voz(SintetizadorSimulado(), repr_, max_trechos=2)
    voz.novo_turno("s", "t")
    voz.falar("s", "t", ["A."])
    t = threading.Thread(target=voz.processar_proximo)
    t.start()
    assert repr_.tocando.wait(2)
    assert voz.falar("s", "t", ["B.", "C."]) == "limite_excedido"
    repr_.liberar.set()
    t.join(2)
    assert voz.estado.desfecho == "recusada" and voz.estado.motivo == "limite_excedido"


# 4 — projeção
def _proj(turno="t1", sessao="s1"):
    p = Projecao()
    p.aplicar({"tipo": "pronta", "dado": {"ocupada": False}})
    p.aplicar({"tipo": "inicio", "dado": {"turno": turno, "sessao": sessao}})
    return p


def test_voz_atrasada_nao_repovoa_quadro_depois_da_queda():
    p = _proj()
    p.aplicar({"tipo": "desconexao"})
    q = p.aplicar({"tipo": "voz", "dado": {"estado": "falando", "revisao": 9, "turno": "t1", "sessao": "s1"}})
    assert q.fala == ""


def test_atividade_de_voz_exige_o_turno_atual_e_a_sessao_atual():
    p = _proj()
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "falando", "revisao": 1}}).fala == ""            # sem turno
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "falando", "revisao": 2, "turno": "t1",
                                              "sessao": "outra"}}).fala == ""
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "mudo", "revisao": 3}}).fala == "mudo"          # sessão toda
    assert p.aplicar({"tipo": "voz", "dado": {"estado": "falando", "revisao": 4, "turno": "t1",
                                              "sessao": "s1"}}).fala == "falando"


def test_nova_instancia_da_voz_nao_fica_presa_na_revisao_velha():
    p = _proj()
    p.aplicar({"tipo": "voz", "dado": {"estado": "ociosa", "revisao": 50, "instancia": "a"}})
    q = p.aplicar({"tipo": "voz", "dado": {"estado": "mudo", "revisao": 1, "instancia": "b"}})
    assert q.fala == "mudo"


def test_estado_da_voz_leva_instancia_e_sessao():
    voz = Voz(SintetizadorSimulado(), ReprodutorSimulado())
    voz.novo_turno("s9", "t9")
    d = voz.estado.para_json()
    assert d["instancia"] and d["sessao"] == "s9"
    assert Voz(SintetizadorSimulado(), ReprodutorSimulado()).estado.instancia != voz.estado.instancia


# 5 — reações
def test_ponte_nao_atravessa_turnos():
    d = Diretor()
    d.aplicar(Quadro(sessao="pronta", turno="A", fala="falando"), 0)
    assert d.aplicar(Quadro(sessao="pronta", turno="B", fala="sintetizando"), 10).expressao == "neutra"


def test_duracao_do_pulso_e_limitada_onde_e_usada():
    from athena.presenca import OperacaoMemoria
    m = Manifesto(duracoes_ms={"confirmacao": 10_000})
    c = Diretor(m).aplicar(Quadro(sessao="pronta", fase="processando", turno="t",
                                  memoria=(OperacaoMemoria("capturar", "confirmado"),)), 0)
    assert c.pulso_ate_ms == r.PULSO_MS_MAX


# 6 — manifesto
def _carregar(tmp_path, arquivo, conteudo=PNG):
    acervo = tmp_path / "acervo"
    acervo.mkdir(exist_ok=True)
    (acervo / "ok.png").write_bytes(PNG)
    (acervo / "f.mp4").write_bytes(EBML)
    m = tmp_path / "m.json"
    m.write_text('{"versao": 1, "expressoes": {"foco": {"recursos": [{"arquivo": "%s"}]}}}' % arquivo, encoding="utf-8")
    return carregar_manifesto(m, acervo)


@pytest.mark.parametrize("nome", ["CON.png", "aux.gif", "pasta/NUL.webp", "COM1.jpg", "lpt9.png"])
def test_nomes_reservados_do_windows_sao_rejeitados(tmp_path, nome):
    assert "caminho_invalido:foco" in _carregar(tmp_path, nome).diagnosticos


def test_assinatura_confere_com_a_extensao(tmp_path):
    assert "recurso_corrompido:foco" in _carregar(tmp_path, "f.mp4").diagnosticos


def test_manifesto_le_no_maximo_o_limite_mesmo_se_crescer(tmp_path, monkeypatch):
    arq = tmp_path / "m.json"
    arq.write_bytes(b'{"versao": 1}' + b" " * (r.MAX_MANIFESTO_BYTES + 10))
    monkeypatch.setattr(r.os.path, "getsize", lambda _: 10)          # tamanho "mente" (cresceu depois)
    assert carregar_manifesto(arq, tmp_path).diagnosticos == ["manifesto_grande"]
