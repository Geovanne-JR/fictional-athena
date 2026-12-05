"""Integração F07: Ariadne + memória + autoconhecimento + presença/reações + voz (simulada) + iniciativa.
O canal é montado como o serviço faria (turno/seq/canal em cada mensagem). Dados SINTÉTICOS; sem rede/modelo."""
import dataclasses
import itertools

import sinteticos as s
from athena import autoconhecimento as ak
from athena import nucleo
from athena import voz as v
from athena.ariadne import Tarefas
from athena.cerebro import Evento
from athena.config import carregar
from athena.iniciativa import FONTE_TAREFAS, Candidata, Contexto, PortaoDeIniciativa, Politica, sinais_de_tarefas
from athena.presenca import Projecao
from athena.reacoes import Diretor
from athena.voz import AdaptadorDeFala, ReprodutorSimulado, SintetizadorSimulado, Voz

TITULO = "entregar relatório confidencial"


class CerebroEspiao:
    modelo = "falso"

    def __init__(self):
        self.chamadas = 0

    def conversar(self, *a, **k):
        self.chamadas += 1
        yield Evento("texto", "Ok.")

    def gerar_consulta(self, *a, **k):
        return ""

    def descarregar(self):
        return True


class Canal:
    """O que o serviço fará: cada evento do núcleo vira mensagem com turno/seq/canal e alimenta presença E voz."""

    def __init__(self, athena):
        self.athena, self.n = athena, itertools.count(1)
        self.proj, self.diretor = Projecao(), Diretor()
        self.sint, self.repr = SintetizadorSimulado(), ReprodutorSimulado()
        self.voz = Voz(self.sint, self.repr, observador=lambda e: self.proj.aplicar(e.mensagem()))
        self.fala = AdaptadorDeFala(self.voz)
        self.cenas, self.msgs = [], []
        self.enviar({"tipo": "pronta", "dado": {"ocupada": False}})

    def enviar(self, msg):
        self.msgs.append(msg)
        self.cenas.append(self.diretor.aplicar(self.proj.aplicar(msg), len(self.cenas) * 100))
        self.fala.aplicar(msg)

    def turno(self, texto):
        t = f"t{next(self.n)}"
        self.enviar({"tipo": "inicio", "dado": {"turno": t, "sessao": "s1"}})
        inicio = len(self.msgs)
        for seq, e in enumerate(self.athena.responder(texto)):
            self.enviar({"tipo": e.tipo, "dado": e.dado, "turno": t, "seq": seq, "canal": e.canal})
        self.enviar({"tipo": "fim", "dado": {"resultado": "concluido"}, "turno": t})
        while self.voz.processar_proximo():
            pass
        self.voz.sincronizar_avisos()
        return self.msgs[inicio:-1]


def montar(tmp_path):
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, ariadne=True, autoconhecimento=True,
                              memoria_captura=True, ferramentas_ativas=False)
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = CerebroEspiao(), s.registro()
    return a, Canal(a)


def test_tarefa_criada_confirma_na_presenca_reage_e_a_voz_nao_fala_o_titulo(tmp_path):
    a, canal = montar(tmp_path)
    msgs = canal.turno(f"cria tarefa {TITULO} no projeto Escola até segunda prioridade alta")
    assert ak.fases_de_operacao(msgs) == {("tarefas", "criar"): "confirmado"}
    assert any(f.nome == "tarefas" and f.desfecho == "confirmado" for f in canal.proj.quadro.ferramentas)
    assert "confirmacao" in [c.expressao for c in canal.cenas]
    falado = " ".join(t for t, _ in canal.sint.chamadas)
    assert canal.repr.concluidos == [v.FRASE_NA_TELA] and "relatório" not in falado and "Escola" not in falado
    assert a.cerebro.chamadas == 0


def test_listar_e_explicar_ficam_so_por_escrito(tmp_path):
    a, canal = montar(tmp_path)
    canal.turno(f"cria tarefa {TITULO}")
    for pedido in ("minhas tarefas", "de onde veio a tarefa #1?", "onde eu parei?"):
        msgs = canal.turno(pedido)
        escrito = " ".join(m["dado"] for m in msgs if m["tipo"] == "texto")
        assert "relatório" in escrito or "#1" in escrito
    assert not any("relatório" in t for t, _ in canal.sint.chamadas)


def test_memoria_e_tarefas_convivem_no_mesmo_armazem_sem_misturar(tmp_path):
    a, canal = montar(tmp_path)
    canal.turno("anota que gosto de xadrez")
    canal.turno(f"cria tarefa {TITULO}")
    lista_memoria = " ".join(m["dado"] for m in canal.turno("lista minhas anotações") if m["tipo"] == "texto")
    lista_tarefas = " ".join(m["dado"] for m in canal.turno("minhas tarefas") if m["tipo"] == "texto")
    assert "xadrez" in lista_memoria and "relatório" not in lista_memoria
    assert "relatório" in lista_tarefas and "xadrez" not in lista_tarefas
    canal.turno("apaga a tarefa #1")
    assert "xadrez" in " ".join(m["dado"] for m in canal.turno("lista minhas anotações") if m["tipo"] == "texto")
    assert a._arm.verificar()["problemas"] == []


def test_autoconhecimento_reflete_o_que_esta_ligado_e_pode_ser_falado(tmp_path):
    a, canal = montar(tmp_path)
    canal.turno(f"cria tarefa {TITULO}")                          # abre o armazém
    msgs = canal.turno("o que você consegue fazer agora?")
    texto = next(m["dado"] for m in msgs if m["tipo"] == "texto")
    assert "organizar tarefas que você declarar" in texto and "posso tentar quando você pedir" in texto
    assert "pesquisar na internet: existe, mas está desligada" in texto
    assert any("Agora, do que existe em mim" in t for t, _ in canal.sint.chamadas)   # não é dado pessoal


def test_iniciativa_a_partir_das_tarefas_respeita_a_voz_falando_e_nao_age(tmp_path):
    a, canal = montar(tmp_path)
    canal.turno(f"cria tarefa {TITULO} até amanhã")
    resumo = Tarefas(a._arm).resumo()
    p = PortaoDeIniciativa(Politica(intervalo_global_s=0, intervalo_fonte_s=0))
    for x in sinais_de_tarefas(resumo, 0):
        p.consentir(FONTE_TAREFAS, x.finalidade)
        assert p.admitir(x, 0) == "aceito"
    falando = dataclasses.replace(canal.proj.quadro, fala="falando", fase="ociosa")
    assert p.proxima(Contexto.do_quadro(falando, conexao="c", revisao=1, hora_local=15), 5) == "ocupada"
    livre = Contexto.do_quadro(dataclasses.replace(canal.proj.quadro, fala="ociosa", fase="ociosa"), conexao="c",
                               revisao=2, hora_local=15)
    cand = p.proxima(livre, 6)
    assert isinstance(cand, Candidata)
    cartao = p.apresentar(cand, livre, 6)
    assert "relatório" not in cartao.texto
    assert "relatório" in " ".join(m["dado"] for m in canal.turno("minhas tarefas") if m["tipo"] == "texto")


def test_nenhuma_frase_fixa_da_voz_alega_exibicao_na_tela():
    for frase in (v.FRASE_NA_TELA, v.FRASE_LONGA, v.FRASE_CODIGO, v.FRASE_ERRO):
        assert "tela" not in frase.lower() and "mostrei" not in frase.lower() and "deixei" not in frase.lower()
