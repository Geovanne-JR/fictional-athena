"""Frente E — os contratos existentes aceitam, depois, arte aprovada, manifesto, motor TTS substituível,
expressividade, interrupção e sincronia voz/presença/avatar? Só a incompatibilidade COMPROVADA foi corrigida
(o servidor descartava `canal`, e a voz ficaria calada)."""
import threading

from athena import voz as v
from athena.cerebro import Evento
from athena.presenca import Projecao
from athena.reacoes import IDS, Diretor
from athena.servidor import mensagem_do_evento
from athena.voz import AdaptadorDeFala, Audio, ReprodutorSimulado, Voz


def test_servidor_repassa_o_canal_e_a_voz_fala_pelo_caminho_real():
    msgs = [{"tipo": "inicio", "dado": {"turno": "t1", "sessao": "s"}}]
    for seq, ev in enumerate([Evento("texto", "Oi! Tudo certo.", "resposta"), Evento("texto", "Fontes: x", "rodape")]):
        msgs.append({**mensagem_do_evento(ev), "turno": "t1", "seq": seq})       # o que o serviço envia
    repr_ = ReprodutorSimulado()
    voz = Voz(v.SintetizadorSimulado(), repr_)
    ad = AdaptadorDeFala(voz)
    for m in msgs:
        ad.aplicar(m)
    while voz.processar_proximo():
        pass
    assert repr_.concluidos == ["Oi!", "Tudo certo."]                            # rodapé não falado
    assert "canal" not in mensagem_do_evento(Evento("pensamento"))              # sem rótulo, nada extra


def test_motor_tts_substituivel_e_expressividade_pelo_estilo():
    """Qualquer objeto com `sintetizar(texto, estilo, cancelar)` serve (Kokoro, Qwen3-TTS, outro)."""
    recebidos = []

    class MotorNovo:
        nome = "qualquer"

        def sintetizar(self, texto, estilo, cancelar):
            recebidos.append(estilo)
            return Audio(b"\x00\x00" * 1600, 16000)
    voz = Voz(MotorNovo(), ReprodutorSimulado())
    voz.novo_turno("s", "t")
    voz.falar("s", "t", ["Atenção."], estilo="alerta")
    voz.falar("s", "t", ["Normal."], estilo="estilo_que_nao_existe")              # desconhecido → neutro
    while voz.processar_proximo():
        pass
    assert recebidos == ["alerta", "neutro"]


def test_interrupcao_e_sincronia_voz_presenca_avatar():
    proj, dire = Projecao(), Diretor()
    for m in ({"tipo": "pronta", "dado": {"ocupada": False}}, {"tipo": "inicio", "dado": {"turno": "t1", "sessao": "s"}}):
        proj.aplicar(m)
    repr_ = ReprodutorSimulado(segurar=True)
    voz = Voz(v.SintetizadorSimulado(), repr_, observador=lambda e: proj.aplicar(e.mensagem()))
    voz.novo_turno("s", "t1")
    voz.falar("s", "t1", ["Frase longa."])
    th = threading.Thread(target=voz.processar_proximo)
    th.start()
    assert repr_.tocando.wait(2) and voz.sincronizar_avisos()
    assert dire.aplicar(proj.quadro, 0).expressao == "falando"                   # avatar segue o áudio REAL
    voz.interromper()
    th.join(2)
    assert voz.sincronizar_avisos() and dire.aplicar(proj.quadro, 100).expressao != "falando"


def test_ids_de_expressao_cobrem_as_poses_provisorias_do_hud():
    """A arte aprovada entra pelo manifesto com os MESMOS ids que o HUD provisório já usa."""
    assert {"neutra", "acolhedora", "foco", "curiosa"} <= set(IDS)
