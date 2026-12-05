"""F07 — achados da revisão diferencial do Codex (05/12/2026), reproduzidos ANTES das correções."""
import dataclasses
import sqlite3
from datetime import date

import pytest

import sinteticos as s
from athena import autoconhecimento as ak
from athena import nucleo, privacidade
from athena.ariadne import Tarefas, decidir_tarefa
from athena.config import carregar
from athena.iniciativa import Candidata, Contexto, PortaoDeIniciativa, Politica, Sinal
from athena.persistencia import Armazem, ErroArmazem

HOJE = date(2026, 12, 5)


def decidir(texto):
    return decidir_tarefa(texto, privacidade.abrir_turno(texto, s.registro()), HOJE)


def tarefas(tmp_path, queda=None):
    return Tarefas(Armazem(tmp_path / "m", s.registro(), queda=queda))


# B1 — segundo comando dentro do "título"; relato não é ordem
@pytest.mark.parametrize("texto", ["Crie tarefa Revisar slides e cancele a tarefa #3",
                                   "cria tarefa ler o artigo e conclui a tarefa 2",
                                   "cria tarefa estudar, apaga a tarefa #1"])
def test_segundo_comando_no_titulo_e_recusado(texto):
    d = decidir(texto)
    assert d.pedido and not d.permitido and d.motivo == "pedido_misto"


@pytest.mark.parametrize("texto", ["Terminei a tarefa #3", "finalizei a tarefa 2", "comecei a tarefa #1",
                                   "concluí a tarefa #4"])
def test_relato_no_passado_nao_muda_nada_e_orienta(texto):
    d = decidir(texto)
    assert d.pedido and not d.permitido and d.motivo == "relato"


# B2 — pedido educado em forma de pergunta não escapa para o modelo
@pytest.mark.parametrize("texto", ["Você poderia criar a tarefa Revisar orçamento no projeto Atlas até sexta?",
                                   "vc pode cancelar a tarefa #3?", "Athena, consegue criar uma tarefa ler artigo?"])
def test_pedido_educado_em_pergunta_e_retido(texto):
    d = decidir(texto)
    assert d.pedido and not d.permitido and d.motivo == "pergunta"


def test_pedido_retido_nao_vai_ao_modelo_nem_ao_historico(tmp_path):
    from test_ariadne import CerebroEspiao
    a = nucleo.Athena(dataclasses.replace(carregar(), pasta_dados=tmp_path, ariadne=True, ferramentas_ativas=False))
    a.cerebro, a.registro = CerebroEspiao(), s.registro()
    list(a.responder("Você poderia criar a tarefa Revisar orçamento no projeto Atlas até sexta?"))
    assert a.cerebro.chamadas == 0 and "Atlas" not in str(a.memoria.mensagens())


# I1 — identidade no conjunto inteiro; estado conferido depois
def test_titulo_repetido_entre_aberta_e_concluida_exige_numero(tmp_path):
    t = tarefas(tmp_path)
    for _ in range(2):
        t.criar("Relatório", origem="cria tarefa Relatório", turno="ab1")
    t.mudar_estado("#1", "concluida", origem="x", turno="ab1")
    assert t.mudar_estado("Relatório", "cancelada", origem="x", turno="ab1").motivo == "ambigua"


# I3 — banco sem impressão com versão desconhecida
def test_banco_sem_impressao_com_versao_desconhecida_recusa_com_motivo(tmp_path):
    pasta = tmp_path / "m"
    pasta.mkdir()
    db = sqlite3.connect(pasta / "memoria.db")
    db.execute("CREATE TABLE meta(chave TEXT PRIMARY KEY, valor TEXT NOT NULL)")
    db.execute("INSERT INTO meta VALUES ('esquema_versao', '99')")
    db.commit()
    db.close()
    with pytest.raises(ErroArmazem, match="versão"):
        Armazem(pasta, s.registro())


# I4 — COMMIT e ROLLBACK falhando: o armazém fecha (nunca segue com transação suja)
def test_commit_e_rollback_falhando_fecham_o_armazem(tmp_path, monkeypatch):
    from athena import ariadne
    t = tarefas(tmp_path)

    class DbQuebrado:
        def __init__(self, db):
            self.db = db

        def execute(self, sql, *a):
            if sql in ("COMMIT", "ROLLBACK"):
                raise sqlite3.OperationalError("disco")
            return self.db.execute(sql, *a)

        def __getattr__(self, k):
            return getattr(self.db, k)
    tx = ariadne._Transacao(DbQuebrado(t.arm.db), fechar=t.arm.fechar)
    with pytest.raises(ariadne._CommitIncerto):
        with tx:
            pass
    assert not t.arm.aberto


# I5 — iniciar só a partir de "aberta"
def test_iniciar_duas_vezes_nao_confirma_de_novo(tmp_path):
    t = tarefas(tmp_path)
    t.criar("x", origem="cria tarefa x", turno="ab1")
    assert t.mudar_estado("#1", "em_andamento", origem="x", turno="ab1").confirmado
    assert t.mudar_estado("#1", "em_andamento", origem="x", turno="ab1").motivo == "estado_invalido"
    assert t.arm.db.execute("SELECT COUNT(*) FROM eventos WHERE tipo='tarefa_em_andamento'").fetchone()[0] == 1


# I6 — confirmação perdida conferida por RECIBO da operação, não pelo turno
def test_conferencia_por_recibo_nao_confunde_operacoes_do_mesmo_turno(tmp_path):
    estado = {"falhar": False}

    def queda(ponto):
        if ponto == "tarefa:commit" and estado["falhar"]:
            estado["falhar"] = False
            raise sqlite3.OperationalError("falha antes do commit")
    t = tarefas(tmp_path, queda)
    assert t.criar("primeira", origem="cria tarefa primeira", turno="ab1").confirmado
    estado["falhar"] = True
    r = t.criar("segunda", origem="cria tarefa segunda", turno="ab1")     # mesmo turno, não gravou
    assert not r.confirmado and r.motivo == "nao_gravada"


def test_recibo_nao_guarda_dado_pessoal(tmp_path):
    t = tarefas(tmp_path)
    t.criar("relatório secreto", origem="cria tarefa relatório secreto", turno="ab1")
    linhas = t.arm.db.execute("SELECT * FROM recibos").fetchall()
    assert linhas and "secreto" not in str(linhas)


# Verificador: alegação de tarefa exige evidência DE TAREFA (gravação de memória não serve)
def test_alegacao_de_tarefa_exige_evidencia_propria():
    from athena.resultado import Desfecho, Resultado, verificar_afirmacoes
    memoria = Resultado("memoria", Desfecho.CONFIRMADO, evidencias=frozenset({"gravacao"}))
    tarefa = Resultado("tarefas", Desfecho.CONFIRMADO, evidencias=frozenset({"tarefa"}))
    assert verificar_afirmacoes("Criei a tarefa no projeto.", [memoria]) == ("tarefa",)
    assert verificar_afirmacoes("Criei a tarefa no projeto.", [tarefa]) == ()
    assert verificar_afirmacoes("Anotei isso.", [tarefa]) == ("escrita",)


# I7 — sem política: habilitação pela config, autorização pela política
def test_sem_politica_desligar_nao_muda_autorizacao():
    cfg = dataclasses.replace(carregar(), ferramentas_ativas=False)
    e = next(x for x in ak.inventario(cfg) if x.id == "buscar_web")
    assert not e.habilitada and e.autorizada == "sim"


# I8 — "já vista" só com exibição confirmada pelo cliente
def test_ja_vista_so_com_exibicao_confirmada():
    p = PortaoDeIniciativa(Politica(intervalo_global_s=0, intervalo_fonte_s=0))
    p.consentir("f", "pausa")
    for k in ("a", "b"):
        p.admitir(Sinal("f", "pausa", k, 0, 3600, "util", "x", {"minutos": 5}), 0)
    c = Contexto(conexao="c", hora_local=12)
    primeiro = p.apresentar(p.proxima(c, 1), c, 1)
    segundo = p.apresentar(p.proxima(c, 2), c, 2)
    assert isinstance(p.proxima(c, 3), str)
    assert p.confirmar_exibicao(primeiro)
    r = p.revogar("f")
    assert r.ja_vistas == 1 and r.retiradas_da_tela == 2                 # o 2º foi entregue, mas não confirmado
    assert not p.confirmar_exibicao(segundo)                              # revogado antes de confirmar
