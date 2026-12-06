"""F07 — Fio de Ariadne (experimental, desligada por padrão; dados SINTÉTICOS). Invariantes A1–A8 de F-ADR-010
e os testes decisivos da proposta independente do Codex."""
import dataclasses
import sqlite3
import threading
from datetime import date

import pytest

import sinteticos as s
from athena import ariadne, nucleo, privacidade
from athena.ariadne import Tarefas, decidir_tarefa, resolver_prazo
from athena.cerebro import Evento
from athena.config import carregar
from athena.persistencia import VERSAO_ESQUEMA, Armazem, ErroArmazem
from athena.resultado import Desfecho

HOJE = date(2026, 12, 5)            # sábado
TURNO = "a1b2c3"


def ctx(texto):
    return privacidade.abrir_turno(texto, s.registro())


def decidir(texto):
    return decidir_tarefa(texto, ctx(texto), HOJE)


def tarefas(tmp_path, queda=None):
    return Tarefas(Armazem(tmp_path / "m", s.registro(), queda=queda))


def criar(t, titulo="revisar a apostila", **kw):
    return t.criar(titulo, origem=f"cria tarefa {titulo}", turno=TURNO, **kw)


# ── decisão: só pedido explícito, nada inventado (A1, A3) ──
def test_hoje_do_teste_e_sabado():
    assert HOJE.weekday() == 5


@pytest.mark.parametrize("texto, esperado", [
    ("cria tarefa revisar a apostila", dict(titulo="revisar a apostila", projeto="", prazo="", prioridade="")),
    ("Athena, cria uma tarefa revisar a apostila no projeto TCC até sexta prioridade alta",
     dict(titulo="revisar a apostila", projeto="TCC", prazo="2026-12-11", prioridade="alta")),
    ('adiciona tarefa "terminar projeto de química" projeto Escola prazo 20/12',
     dict(titulo="terminar projeto de química", projeto="Escola", prazo="2026-12-20")),
    ("cria tarefa ligar pro suporte até amanhã", dict(titulo="ligar pro suporte", prazo="2026-12-06")),
    ("cria tarefa pagar a conta de luz até 10/01", dict(prazo="2027-01-10")),
])
def test_criar_extrai_so_o_que_foi_dito(texto, esperado):
    d = decidir(texto)
    assert d.pedido and d.permitido and d.operacao == "criar"
    for k, v in esperado.items():
        assert getattr(d, k) == v


@pytest.mark.parametrize("dito, iso", [("hoje", "2026-12-05"), ("amanhã", "2026-12-06"), ("sexta", "2026-12-11"),
                                       ("sábado", "2026-12-12"), ("2026-12-24", "2026-12-24"), ("24/12/2026", "2026-12-24"),
                                       ("31/02", None), ("semana que vem", None), ("logo", None)])
def test_prazo_dito_resolvido_ou_recusado(dito, iso):
    assert resolver_prazo(dito, HOJE) == iso


@pytest.mark.parametrize("texto, motivo", [
    ("se der, cria tarefa revisar a apostila", "mensagem_condicional"),
    ("quero que você crie uma tarefa revisar a apostila", "preambulo"),
    ("cria tarefa revisar a apostila?", "pergunta"),
    ("cria tarefa revisar a apostila e pesquisa o horário da biblioteca", "pedido_misto"),
    ("cria tarefa comprar remédio na farmácia", "tema_sensivel"),
    (f"cria tarefa mandar o cpf {s.CPF} pro banco", "dado_protegido"),
    ("cria tarefa terminar projeto de química", "projeto_ambiguo"),
    ("cria tarefa estudar até quando der", "prazo_ilegivel"),
    ("cria tarefa estudar prioridade máxima", "prioridade_invalida"),
    ("cria tarefa estudar projeto A projeto B", "modificador_invalido"),
])
def test_pedido_imperfeito_nao_altera_nada(texto, motivo):
    d = decidir(texto)
    assert d.pedido and not d.permitido and d.motivo == motivo


@pytest.mark.parametrize("texto", ["oi, tudo bem?", "anota que gosto de xadrez", "me fala sobre tarefas de casa",
                                   "qual a melhor forma de organizar tarefas?", "como eu crio uma tarefa no Jira?",
                                   "me ajuda a criar tarefa no Trello?"])
def test_conversa_comum_nao_e_comando(texto):
    assert not decidir(texto).pedido


@pytest.mark.parametrize("texto, op, campos", [
    ("minhas tarefas", "listar", {}), ("quais são as minhas tarefas do projeto TCC?", "listar", {"projeto": "TCC"}),
    ("lista tarefas concluídas", "listar", {"filtro": "concluidas"}), ("o que tá pendente?", "pendencias", {}),
    ("conclui a tarefa #3", "concluir", {"ref": "#3"}), ("cancela a tarefa 4", "cancelar", {"ref": "4"}),
    ("começa a tarefa #2", "iniciar", {"ref": "#2"}), ('apaga a tarefa "ligar pro suporte"', "apagar",
                                                         {"ref": "ligar pro suporte"}),
    ("muda o prazo da tarefa #3 para sexta", "atualizar", {"campo": "prazo", "prazo": "2026-12-11"}),
    ("muda a prioridade da tarefa #3 para baixa", "atualizar", {"campo": "prioridade", "prioridade": "baixa"}),
    ("move a tarefa #3 para o projeto Casa", "atualizar", {"campo": "projeto", "projeto": "Casa"}),
    ("onde eu parei no projeto TCC?", "retomar", {"projeto": "TCC"}), ("onde parei?", "retomar", {}),
    ("retoma a tarefa #2", "retomar", {"ref": "#2"}), ("de onde veio a tarefa #3?", "explicar", {"ref": "#3"}),
])
def test_operacoes_reconhecidas(texto, op, campos):
    d = decidir(texto)
    assert d.permitido and d.operacao == op, d
    for k, v in campos.items():
        assert getattr(d, k) == v


# ── armazém: mesmo banco, atomicidade, proveniência por campo (A2, A5) ──
def test_criar_grava_tarefa_campos_origem_e_evento_juntos(tmp_path):
    t = tarefas(tmp_path)
    r = criar(t, projeto="TCC", prazo="2026-12-11", prioridade="alta")
    assert r.confirmado and r.evidencias == frozenset({"tarefa"})
    db = t.arm.db
    assert db.execute("SELECT COUNT(*) FROM tarefas").fetchone()[0] == 1
    assert {c for (c,) in db.execute("SELECT campo FROM tarefa_campos")} == {"titulo", "estado", "projeto", "prazo",
                                                                             "prioridade"}
    assert db.execute("SELECT COUNT(DISTINCT origem_id) FROM tarefa_campos").fetchone()[0] == 1
    assert db.execute("SELECT tipo FROM eventos WHERE tipo='tarefa_criada'").fetchone()
    assert t.arm.verificar()["problemas"] == []


def test_mesmo_arquivo_da_memoria_sem_segundo_armazenamento(tmp_path):
    t = tarefas(tmp_path)
    criar(t)
    t.arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno=TURNO)
    assert sorted(p.name for p in (tmp_path / "m").iterdir() if p.suffix == ".db") == ["memoria.db"]


def test_dado_protegido_reconhecido_na_sessao_e_recusado_antes_da_transacao(tmp_path):
    t = tarefas(tmp_path)
    t.arm.registro = t.arm.registro.aprender(f"minha senha é {s.SENHA}")
    r = criar(t, f"trocar {s.SENHA}")
    assert r.desfecho == Desfecho.RECUSADO and t.arm.db.execute("SELECT COUNT(*) FROM tarefas").fetchone()[0] == 0


def test_atualizar_troca_so_a_origem_do_campo_e_apaga_a_orfa(tmp_path):
    t = tarefas(tmp_path)
    criar(t, prazo="2026-12-11")
    db = t.arm.db
    antes = dict(db.execute("SELECT campo, origem_id FROM tarefa_campos"))
    r = t.atualizar("#1", "prazo", "2026-12-12", origem="muda o prazo da tarefa #1 para sábado", turno="ff01")
    depois = dict(db.execute("SELECT campo, origem_id FROM tarefa_campos"))
    assert r.confirmado and depois["prazo"] != antes["prazo"]
    assert {k: v for k, v in depois.items() if k != "prazo"} == {k: v for k, v in antes.items() if k != "prazo"}
    assert t.arm.verificar()["problemas"] == []


def test_titulos_duplicados_exigem_numero(tmp_path):
    t = tarefas(tmp_path)
    criar(t, "estudar")
    criar(t, "estudar")
    assert t.mudar_estado("estudar", "concluida", origem="x", turno=TURNO).motivo == "ambigua"
    assert t.mudar_estado("#2", "concluida", origem="x", turno=TURNO).confirmado


def test_so_tarefa_aberta_muda_e_transicao_concorrente_acontece_uma_vez(tmp_path):
    t = tarefas(tmp_path)
    criar(t)
    outra = Tarefas(Armazem(tmp_path / "m", s.registro()))          # outra conexão ao MESMO banco
    resultados, barreira = [], threading.Barrier(2)

    def mudar(tt, estado):
        barreira.wait()
        resultados.append(tt.mudar_estado("#1", estado, origem="x", turno=TURNO))
    th = [threading.Thread(target=mudar, args=(t, "concluida")), threading.Thread(target=mudar, args=(outra, "cancelada"))]
    [x.start() for x in th]
    [x.join(10) for x in th]
    assert sorted(r.desfecho.value for r in resultados) == ["confirmado", "recusado"]
    assert [r.motivo for r in resultados if not r.confirmado] == ["estado_invalido"]
    assert t.atualizar("#1", "prioridade", "alta", origem="x", turno=TURNO).motivo == "estado_invalido"
    outra.arm.fechar()


def test_apagar_remove_tudo_cria_obrigacao_de_limpeza_e_nao_toca_na_memoria(tmp_path):
    t = tarefas(tmp_path)
    criar(t, "gosto de xadrez")
    t.arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno=TURNO)
    r = t.apagar("#1")
    db = t.arm.db
    assert r.confirmado and r.dados["limpeza_fisica"] in ("concluida", "pendente")
    assert db.execute("SELECT COUNT(*) FROM tarefas").fetchone()[0] == 0
    assert db.execute("SELECT COUNT(*) FROM tarefa_campos").fetchone()[0] == 0
    # Argos II / ARG-25 (decisão do Gegê, F-ADR-010 atualizada): UMA exclusão persistente, domínio próprio, sem título
    assert db.execute("SELECT normalizacao FROM exclusoes").fetchall() == [("tarefa-v1",)]
    assert db.execute("SELECT COUNT(*) FROM fatos").fetchone()[0] == 1               # o fato igual continua
    assert t.arm.verificar()["problemas"] == []
    assert criar(t, "gosto de xadrez").confirmado                                    # recriar explicitamente pode


# ── confirmação perdida: conferir antes de repetir (Codex) ──
def _queda(*pontos):
    restantes = list(pontos)

    def q(ponto):
        if restantes and ponto == restantes[0]:
            restantes.pop(0)
            raise sqlite3.OperationalError("falha simulada")
    return q


def test_falha_antes_do_commit_nao_grava_e_diz_que_falhou(tmp_path):
    t = tarefas(tmp_path, _queda("tarefa:commit"))
    r = criar(t)
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "nao_gravada"
    assert t.arm.db.execute("SELECT COUNT(*) FROM tarefas").fetchone()[0] == 0


def test_confirmacao_perdida_e_conferida_no_banco(tmp_path):
    t = tarefas(tmp_path, _queda("tarefa:confirmacao"))
    r = criar(t)
    assert r.confirmado and r.dados["tarefa"] == 1


def test_conferencia_impossivel_e_indeterminado(tmp_path):
    t = tarefas(tmp_path, _queda("tarefa:confirmacao", "tarefa:commit"))
    r = criar(t)
    assert r.desfecho == Desfecho.PENDENTE and r.motivo == "indeterminado"


# ── esquema v4 ──
def test_migracao_v3_para_v4_preserva_dados(tmp_path):
    arm = Armazem(tmp_path / "m", s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno=TURNO)
    arm.db.execute("DROP TABLE tarefa_campos")
    arm.db.execute("DROP TABLE tarefas")
    arm.db.execute("UPDATE meta SET valor='3' WHERE chave='esquema_versao'")
    arm.fechar()
    arm = Armazem(tmp_path / "m", s.registro())
    versao = arm.db.execute("SELECT valor FROM meta WHERE chave='esquema_versao'").fetchone()[0]
    assert versao == str(VERSAO_ESQUEMA) == "4"
    assert arm.db.execute("SELECT COUNT(*) FROM fatos").fetchone()[0] == 1
    assert Tarefas(arm).criar("x", origem="cria tarefa x", turno=TURNO).confirmado


def test_versao_desconhecida_recusa_abrir(tmp_path):
    arm = Armazem(tmp_path / "m", s.registro())
    arm.db.execute("UPDATE meta SET valor='99' WHERE chave='esquema_versao'")
    arm.fechar()
    with pytest.raises(ErroArmazem):
        Armazem(tmp_path / "m", s.registro())


# ── leitura: pendências, retomada, explicação (A5, A8) ──
def test_pendencias_retomar_e_explicar(tmp_path):
    t = tarefas(tmp_path)
    criar(t, "a vencida", prazo="2026-12-01")
    criar(t, "b próxima", prazo="2026-12-07", projeto="TCC")
    criar(t, "c sem prazo", projeto="TCC")
    criar(t, "d longe", prazo="2027-03-01")
    t.mudar_estado("#3", "em_andamento", origem="comecei a tarefa #3", turno="ff02")
    le = t.ler("pendencias", hoje=HOJE)
    itens, total = le.itens, le.total
    le.liberar()
    assert [f["titulo"] for f in itens] == ["a vencida", "b próxima"] and itens[0]["vencida"] and total == 4
    le = t.ler("retomar", projeto="TCC", hoje=HOJE)
    assert le.itens[0]["titulo"] == "c sem prazo" and le.itens[0]["estado"] == "em_andamento"
    le.liberar()
    le = t.ler("explicar", ref="#3", hoje=HOJE)
    item = le.itens[0]
    le.liberar()
    origens = {o["campo"]: o for o in item["origens"]}
    assert set(origens) == {"titulo", "estado", "projeto"} and origens["estado"]["canal"] == "teste"
    texto = ariadne.texto_da_leitura(ariadne.DecisaoTarefa(True, True, "explicar", ref="#3"), [item], 1, HOJE)
    assert "você pediu" in texto and TURNO not in texto and "hmac" not in texto.lower()
    assert t.resumo(HOJE) == {"abertas": 4, "vencidas": 1, "prazo_proximo": 1, "em_andamento": 1}


# ── núcleo (A4, A7) ──
class CerebroEspiao:
    modelo = "falso"

    def __init__(self, resposta="Ok."):
        self.chamadas, self.resposta = 0, resposta

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        self.chamadas += 1
        yield Evento("texto", self.resposta)

    def gerar_consulta(self, *a, **k):
        return ""

    def descarregar(self):
        return True


def athena(tmp_path, ligada=True, resposta="Ok."):
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, ariadne=ligada, ferramentas_ativas=False)
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = CerebroEspiao(resposta), s.registro()
    return a


def test_desligada_por_padrao(tmp_path):
    assert carregar().ariadne is False
    a = athena(tmp_path, ligada=False)
    list(a.responder("cria tarefa revisar a apostila"))
    assert a.cerebro.chamadas == 1 and a._arm is None


def test_turno_de_tarefa_sem_modelo_com_eventos_e_marcador(tmp_path):
    a = athena(tmp_path)
    eventos = list(a.responder("cria tarefa revisar a apostila no projeto TCC"))
    tipos = [(e.tipo, (e.dado or {}).get("fase") if isinstance(e.dado, dict) else None) for e in eventos]
    assert tipos[:2] == [("operacao", "solicitada"), ("operacao", "iniciada")]
    desfecho = next(e.dado for e in eventos if e.tipo == "desfecho")
    assert desfecho["nome"] == "tarefas" and desfecho["desfecho"] == "confirmado" and desfecho["operacao"] == "criar"
    texto = next(e for e in eventos if e.tipo == "texto")
    assert texto.canal == "memoria" and "Criei a tarefa [#1]" in texto.dado
    assert a.cerebro.chamadas == 0
    historico = str(a.memoria.mensagens())
    assert "revisar a apostila" not in historico and nucleo.MARCADOR_PEDIDO_DE_TAREFA in historico
    eventos = list(a.responder("minhas tarefas"))
    assert "revisar a apostila" in next(e.dado for e in eventos if e.tipo == "texto")


def test_recusa_nao_toca_no_banco_nem_chama_o_modelo(tmp_path):
    a = athena(tmp_path)
    eventos = list(a.responder("se der, cria tarefa revisar a apostila"))
    assert next(e.dado for e in eventos if e.tipo == "desfecho")["desfecho"] == "recusado"
    assert a.cerebro.chamadas == 0 and a._arm is None


def test_modelo_dizendo_que_criou_tarefa_sem_evidencia_e_retido(tmp_path):
    a = athena(tmp_path, ligada=False, resposta="Criei a tarefa no seu projeto.")
    textos = [e.dado for e in a.responder("me ajuda a organizar a semana") if e.tipo == "texto"]
    assert not any("Criei a tarefa" in t for t in textos)
