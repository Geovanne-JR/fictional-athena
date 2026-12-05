"""F05 (experimental) — controle de voz agnóstico ao sintetizador (F-ADR-008, invariantes V1–V6).
Tudo com sintetizador/reprodutor simulados: nenhum modelo, nenhum dispositivo, nenhuma rede."""
import array
import threading
import time

import pytest

from athena import voz as v
from athena.voz import (Audio, ReprodutorSimulado, SintetizadorSimulado, Voz, aplicar_volume,
                        preparar_fala)


def montar(sint=None, repr_=None, **kw):
    estados = []
    s, r = sint or SintetizadorSimulado(), repr_ or ReprodutorSimulado()
    return Voz(s, r, observador=estados.append, **kw), s, r, estados


def drenar(voz):
    while voz.processar_proximo():
        pass
    assert voz.sincronizar_avisos()      # avisos saem por thread própria, em ordem


def esperar(cond, limite=3.0):
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if cond():
            return True
        time.sleep(0.005)
    return False


# ── fluxo básico e estados honestos ──
def test_fala_em_ordem_e_termina_concluida():
    voz, s, r, estados = montar()
    voz.novo_turno("s1", "t1")
    assert voz.falar("s1", "t1", ["Um.", "Dois.", "Três."]) == ""
    drenar(voz)
    assert r.concluidos == ["Um.", "Dois.", "Três."]
    assert voz.estado.estado == "ociosa" and voz.estado.desfecho == "concluida"
    revs = [e.revisao for e in estados]
    assert revs == sorted(revs) and len(set(revs)) == len(revs)


def test_falando_so_depois_que_o_reprodutor_confirma_o_inicio():
    class Quebrado(ReprodutorSimulado):
        def tocar(self, audio, volume, cancelar, ao_iniciar):
            raise OSError("sem dispositivo")
    voz, s, r, estados = montar(repr_=Quebrado())
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Oi."])
    drenar(voz)
    assert "falando" not in [e.estado for e in estados]
    assert voz.estado.desfecho == "falhou" and voz.estado.motivo == "falha_reproducao"


def test_estado_publicado_nao_carrega_texto():
    voz, s, r, estados = montar()
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Frase secreta de teste."])
    drenar(voz)
    assert all("secreta" not in str(e.para_json()) for e in estados)


# ── V3: turno, geração e obsolescência ──
def test_novo_turno_descarta_fila_e_recusa_fala_velha():
    voz, s, r, _ = montar()
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["A.", "B."])
    voz.novo_turno("s1", "t2")
    assert voz.falar("s1", "t1", ["C."]) == "obsoleta"
    drenar(voz)
    assert r.iniciados == [] and s.chamadas == []
    assert (voz.estado.turno, voz.estado.na_fila, voz.estado.estado) == ("t2", 0, "ociosa")


def test_sintese_que_termina_depois_da_interrupcao_e_descartada():
    bloqueio = threading.Event()
    sint = SintetizadorSimulado(bloqueio=bloqueio)
    voz, s, r, _ = montar(sint=sint)
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Longa.", "Outra."])
    t = threading.Thread(target=voz.processar_proximo)
    t.start()
    assert sint.em_sintese.wait(2)
    voz.interromper()
    bloqueio.set()
    t.join(2)
    drenar(voz)
    assert r.iniciados == [] and voz.estado.desfecho == "cancelada" and voz.estado.motivo == "interrompida"


def test_cancelamento_entre_sintese_e_reproducao_impede_o_inicio():
    voz_ref = {}

    class InterrompeNaSintese(SintetizadorSimulado):
        def sintetizar(self, texto, estilo, cancelar):
            audio = super().sintetizar(texto, estilo, cancelar)
            voz_ref["voz"].interromper()            # chega o "parar" logo depois da síntese
            return audio
    voz, s, r, estados = montar(sint=InterrompeNaSintese())
    voz_ref["voz"] = voz
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Oi."])
    drenar(voz)
    assert r.iniciados == [] and "falando" not in [e.estado for e in estados]


def test_interromper_durante_a_reproducao_para_na_hora_e_o_resto_do_turno_nao_toca():
    repr_ = ReprodutorSimulado(segurar=True)
    voz, s, r, _ = montar(repr_=repr_)
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Primeira.", "Segunda."])
    t = threading.Thread(target=voz.processar_proximo)
    t.start()
    assert repr_.tocando.wait(2)
    assert voz.estado.estado == "falando"
    voz.interromper()
    t.join(2)
    assert not t.is_alive() and r.concluidos == []
    assert voz.falar("s1", "t1", ["Terceira."]) == "turno_encerrado"
    drenar(voz)
    assert r.iniciados == ["Primeira."]
    voz.novo_turno("s1", "t2")                       # o próximo turno fala normalmente
    voz.falar("s1", "t2", ["Nova."])
    repr_.segurar = False
    drenar(voz)
    assert r.concluidos == ["Nova."]


# ── V4: integridade (falha no meio descarta o resto) ──
def test_falha_no_trecho_2_de_4_preserva_o_1_e_descarta_3_e_4():
    sint = SintetizadorSimulado(falhar_com=["Dois"])
    voz, s, r, _ = montar(sint=sint)
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Um.", "Dois.", "Três.", "Quatro."])
    drenar(voz)
    assert r.concluidos == ["Um."] and [c[0] for c in sint.chamadas] == ["Um.", "Dois."]
    assert voz.estado.desfecho == "falhou" and voz.estado.motivo == "falha_sintese"
    assert voz.falar("s1", "t1", ["Cinco."]) == "turno_encerrado"


@pytest.mark.parametrize("ruim", [Audio(b"\x00", 16000), Audio(b"", 16000), Audio(b"\x00\x00", 100),
                                  Audio(b"\x00\x00", True), Audio(b"\x00\x00" * (16000 * 31), 16000), "não é áudio"])
def test_audio_invalido_nao_toca(ruim):
    class Ruim(SintetizadorSimulado):
        def sintetizar(self, texto, estilo, cancelar):
            return ruim
    voz, s, r, _ = montar(sint=Ruim())
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Oi."])
    drenar(voz)
    assert r.iniciados == [] and voz.estado.motivo == "audio_invalido"


def test_reprodutor_que_para_sozinho_conta_como_falha_e_fecha_o_turno():
    voz, s, r, _ = montar(repr_=ReprodutorSimulado(parar_sozinho=["Um"]))
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Um.", "Dois."])
    drenar(voz)
    assert r.concluidos == [] and voz.estado.motivo == "falha_reproducao" and s.chamadas == [("Um.", "neutro")]


# ── V5: limites, duplicata, volume ──
def test_fala_acima_do_limite_e_recusada_inteira_e_fecha_o_turno():
    voz, s, r, _ = montar(max_trechos=3)
    voz.novo_turno("s1", "t1")
    assert voz.falar("s1", "t1", ["A.", "B.", "C.", "D."]) == "limite_excedido"
    assert voz.estado.na_fila == 0 and voz.estado.desfecho == "recusada"
    assert voz.falar("s1", "t1", ["E."]) == "turno_encerrado"
    drenar(voz)
    assert s.chamadas == []


def test_trecho_gigante_e_caracteres_do_turno_sao_limitados():
    voz, *_ = montar(max_caracteres=20)
    voz.novo_turno("s1", "t1")
    assert voz.falar("s1", "t1", ["x" * (v.MAX_CARACTERES_TRECHO + 1)]) == "limite_excedido"
    voz.novo_turno("s1", "t2")
    assert voz.falar("s1", "t2", ["a" * 15]) == "" and voz.falar("s1", "t2", ["b" * 10]) == "limite_excedido"


def test_fala_duplicada_nao_toca_duas_vezes():
    voz, s, r, _ = montar()
    voz.novo_turno("s1", "t1")
    assert voz.falar("s1", "t1", ["Oi."], ident=7) == ""
    assert voz.falar("s1", "t1", ["Oi."], ident=7) == "duplicada"
    drenar(voz)
    assert r.concluidos == ["Oi."]


@pytest.mark.parametrize("pedido, esperado", [(0.5, 0.5), (2, 1.0), (-1, 0.0), (float("nan"), 0.8),
                                              (float("inf"), 0.8), (True, 0.8), ("alto", 0.8)])
def test_volume_e_limitado_e_valor_invalido_e_ignorado(pedido, esperado):
    voz, s, r, _ = montar()
    assert voz.definir_volume(pedido) == esperado


def test_volume_vigente_vai_para_o_reprodutor():
    voz, s, r, _ = montar()
    voz.definir_volume(0.3)
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Oi."])
    drenar(voz)
    assert r.volumes == [0.3]


def test_aplicar_volume_escala_as_amostras():
    a = array.array("h", [1000, -1000, 32767, -32768])
    saida = array.array("h")
    saida.frombytes(aplicar_volume(Audio(a.tobytes(), 16000), 0.5))
    assert list(saida) == [500, -500, 16383, -16384]


# ── silêncio ──
def test_mudo_para_tudo_recusa_fala_e_sobrevive_ao_novo_turno():
    voz, s, r, _ = montar()
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["A."])
    voz.silenciar(True)
    assert voz.estado.estado == "mudo" and voz.estado.na_fila == 0
    voz.novo_turno("s1", "t2")
    assert voz.estado.estado == "mudo" and voz.falar("s1", "t2", ["B."]) == "mudo"
    voz.silenciar(False)
    voz.novo_turno("s1", "t3")
    voz.falar("s1", "t3", ["C."])
    drenar(voz)
    assert r.concluidos == ["C."]


def test_observador_quebrado_nao_derruba_a_fala():
    def explode(_):
        raise RuntimeError("x")
    voz = Voz(SintetizadorSimulado(), ReprodutorSimulado(), observador=explode)
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Oi."])
    drenar(voz)
    assert voz.estado.desfecho == "concluida"


# ── trabalhador em segundo plano ──
def test_trabalhador_fala_e_encerra_limpo():
    fechado = []

    class ComFechar(ReprodutorSimulado):
        def fechar(self):
            fechado.append(True)
    voz, s, r, _ = montar(repr_=ComFechar())
    voz.iniciar()
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Um.", "Dois."])
    assert esperar(lambda: r.concluidos == ["Um.", "Dois."])
    voz.encerrar()
    assert fechado == [True] and voz.falar("s1", "t1", ["X."]) == "encerrada"


def test_encerrar_durante_a_reproducao_para_o_som():
    repr_ = ReprodutorSimulado(segurar=True)
    voz, s, r, _ = montar(repr_=repr_)
    voz.iniciar()
    voz.novo_turno("s1", "t1")
    voz.falar("s1", "t1", ["Longa."])
    assert repr_.tocando.wait(2)
    voz.encerrar()
    assert r.concluidos == [] and voz.estado.estado == "ociosa" and voz.estado.motivo == "encerrada"


# ── preparar_fala: só remove ──
def test_preparar_fala_remove_links_citacoes_codigo_e_formatacao():
    texto = ("**Resumo:** o jogo foi 2 a 1 [1], segundo https://exemplo.com.br/x.\n"
             "- Primeiro item com `pytest`\n"
             "```python\nprint('oi')\n```\n"
             "## Fim")
    trechos = preparar_fala(texto)
    junto = " ".join(trechos)
    assert "http" not in junto and "[1]" not in junto and "*" not in junto and "print" not in junto
    assert "#" not in junto and "`" not in junto
    assert v.FRASE_CODIGO in trechos and "Primeiro item com pytest" in trechos


def test_preparar_fala_nao_acrescenta_palavras():
    texto = "Olá! Isto é um teste, com vírgulas; e pausas: várias. Depois `x` e [2, 3] e www.site.com fim."
    palavras_origem = set(texto.replace("`", " ").split())
    for trecho in preparar_fala(texto):
        for p in trecho.split():
            assert p in palavras_origem or p.strip(".,;:!?") in texto


def test_frase_longa_e_partida_em_pausas_sem_passar_do_limite():
    frase = ", ".join(["palavra"] * 120) + "."
    trechos = preparar_fala(frase)
    assert len(trechos) > 1 and all(len(t) <= v.MAX_CARACTERES_TRECHO for t in trechos)


@pytest.mark.parametrize("vazio", ["", "   ", None, 3, "[1] https://x.com ```\ncodigo\n"])
def test_preparar_fala_com_nada_falavel(vazio):
    trechos = preparar_fala(vazio)
    assert trechos in ([], [v.FRASE_CODIGO])
