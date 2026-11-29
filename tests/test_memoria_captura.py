"""F03.1 — captura explícita ("Anota que estou estudando estruturas de dados.") no armazém canônico.
Dados SINTÉTICOS, armazém real em pasta temporária, cérebro falso (sem Ollama, sem rede)."""
import dataclasses
import json
import sqlite3
import threading

import pytest

from athena import nucleo, persistencia as pe, privacidade as pv
from athena.cerebro import Evento
from athena.config import carregar
from athena.resultado import Desfecho

import sinteticos as s

REG = s.registro()
PEDIDO = "Anota que estou estudando estruturas de dados."
FATO = "estou estudando estruturas de dados"


class CerebroFalso:
    modelo = "falso"

    def __init__(self, resposta="Anotei."):
        self.resposta, self.enviadas = resposta, []

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        self.enviadas.append(mensagens)
        yield Evento("texto", self.resposta)

    def gerar_consulta(self, pergunta, hoje, conversa=None, ancora=None, contexto_local=""):
        return pergunta

    def descarregar(self):
        return True


def athena(tmp_path, captura=True, resposta="Anotei."):
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, memoria_captura=captura, ferramentas_ativas=False)
    a = nucleo.Athena(cfg)
    a.cerebro = CerebroFalso(resposta)
    a.registro = s.registro()
    return a


def falar(a, texto):
    eventos = list(a.responder(texto))
    texto_saida = "".join(e.dado for e in eventos if e.tipo == "texto")
    desfechos = [e.dado for e in eventos if e.tipo == "desfecho"]
    contexto = next(m["content"] for m in reversed(a.cerebro.enviadas[-1]) if m["role"] == "user")
    return texto_saida, desfechos, contexto, eventos


def fatos(pasta):
    banco = pasta / "memoria" / "memoria.db"
    if not banco.exists():
        return None
    con = sqlite3.connect(banco)
    try:
        return [v for (v,) in con.execute("SELECT valor FROM fatos")]
    finally:
        con.close()


# ═════════ política: pedidos legítimos ═════════
@pytest.mark.parametrize("texto, fato", [
    (PEDIDO, FATO),
    ("anota aí que estou lendo Duna", "estou lendo Duna"),
    ("Athena, anota que gosto de pizza", "gosto de pizza"),
    ("pode anotar que estou aprendendo Rust", "estou aprendendo Rust"),
    ("anota: estou estudando grafos", "estou estudando grafos"),
    ("guarda que meu editor é o VS Code", "meu editor é o VS Code"),
    ("anota que estou estudando estruturas de dados e algoritmos", "estou estudando estruturas de dados e algoritmos"),
])
def test_pedido_explicito_de_fato_comum_e_admitido(texto, fato):
    d = pv.decidir_captura(texto, pv.abrir_turno(texto, REG))
    assert d.pedido and d.permitido and d.fato == fato and d.motivo == "ok"


# ═════════ política: recusas (R17) ═════════
@pytest.mark.parametrize("texto, motivo", [
    ("não anota que estou estudando grafos", "negacao"),
    ("se eu pedir, anota que estudo grafos", "hipotese"),
    ("quando eu disser, anota que estudo grafos", "condicao_futura"),
    ("anota que estudo grafos, mas pensando bem deixa quieto", "retratacao"),
    ("esquece, anota que estudo grafos", "mensagem_condicional"),
    ('anota que "estudo grafos"', "mensagem_condicional"),
    ("você anota que estudo grafos?", "pergunta"),
    ("anota e guarda que estudo grafos", "pedidos_multiplos"),
    ("anota que estudo grafos. Pesquisa o placar", "pedido_misto"),
    ("anota que estou estudando grafos e que trabalho com Java", "fatos_multiplos"),
    ("anota isso", "fato_nao_admitido"),
    ("anota que eu acho que vai chover", "fato_nao_admitido"),
    ("anota que gosto de pizza sem cebola", "negacao_no_fato"),
    ("anota que estou estudando para a cirurgia", "tema_sensivel"),
    ("anota que estou fazendo terapia", "tema_sensivel"),
    ("anota que gosto de ir na igreja", "tema_sensivel"),
    ("anota que estou estudando Fulano Silva Souza", "dado_protegido"),
    (f"anota que meu editor é {s.EMAIL}", "dado_protegido"),
    ("anota que " + "estudo muito " * 12, "fato_longo"),
])
def test_pedido_impedido_ou_fato_nao_comum_e_recusado(texto, motivo):
    d = pv.decidir_captura(texto, pv.abrir_turno(texto, REG))
    assert d.pedido and not d.permitido and d.motivo == motivo and d.fato == ""


@pytest.mark.parametrize("texto", ["estou estudando estruturas de dados", "o registro que estou estudando X",
                                   "lembra que eu estudo grafos?", "eu anotei que estudo grafos"])
def test_sem_pedido_de_anotar_nao_e_captura(texto):
    assert not pv.decidir_captura(texto, pv.abrir_turno(texto, REG)).pedido


def test_falha_de_classificacao_fecha(monkeypatch):
    monkeypatch.setattr(pv, "reconhecer", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    d = pv.decidir_captura(PEDIDO, pv.abrir_turno(PEDIDO, REG))
    assert not d.permitido and d.motivo in ("classificacao_falhou", "sem_contexto")


def test_contexto_fechado_ou_encerrado_nao_captura():
    ctx = pv.abrir_turno(PEDIDO, REG)
    ctx.encerrar()
    assert pv.decidir_captura(PEDIDO, ctx).motivo == "sem_contexto"
    assert pv.decidir_captura(PEDIDO, pv.contexto_fechado("x")).motivo == "sem_contexto"


# ═════════ núcleo: captura de ponta a ponta ═════════
def test_captura_grava_uma_vez_e_o_contexto_diz_a_verdade(tmp_path):
    a = athena(tmp_path)
    texto, desfechos, contexto, _ = falar(a, PEDIDO)
    assert fatos(tmp_path) == [FATO]
    assert desfechos == [{"nome": "memoria", "desfecho": "confirmado", "motivo": ""}]
    assert "FOI GRAVADO" in contexto and texto == "Anotei."          # alegação com evidência real passa


def test_memoria_desligada_nao_abre_nem_grava_e_retem_anotei(tmp_path):
    a = athena(tmp_path, captura=False)
    texto, desfechos, contexto, eventos = falar(a, PEDIDO)
    assert fatos(tmp_path) is None and not (tmp_path / "memoria").exists()
    assert desfechos[0]["desfecho"] == "indisponivel" and "DESLIGADA" in contexto
    assert texto == "" and any("anotação" in e.dado for e in eventos if e.tipo == "aviso")


def test_config_padrao_tem_captura_desligada():
    assert carregar().memoria_captura is False


def test_recusa_nao_grava_e_anotei_e_retido(tmp_path):
    a = athena(tmp_path)
    texto, desfechos, contexto, _ = falar(a, "anota que estou fazendo terapia")
    assert not fatos(tmp_path) and desfechos[0]["desfecho"] == "recusado" and desfechos[0]["motivo"] == "tema_sensivel"
    assert "NADA foi gravado" in contexto and "sensível" in contexto and texto == ""


def test_conversa_comum_nao_toca_no_armazem(tmp_path):
    a = athena(tmp_path, resposta="Legal!")
    falar(a, "estou estudando estruturas de dados")
    assert not (tmp_path / "memoria").exists()


def test_duplicata_e_atomica_e_informada(tmp_path):
    a = athena(tmp_path)
    falar(a, PEDIDO)
    texto, desfechos, contexto, _ = falar(a, "anota que  ESTOU estudando estruturas de dados")  # mesma normalização
    assert fatos(tmp_path) == [FATO] and desfechos[0]["motivo"] == "ja_existia" and "JÁ ESTAVA" in contexto


def test_tombstone_impede_ressurreicao(tmp_path):
    a = athena(tmp_path)
    falar(a, PEDIDO)
    assert a._arm.esquecer(a._arm.chave_do_fato(FATO)).confirmado
    texto, desfechos, contexto, _ = falar(a, PEDIDO)
    assert fatos(tmp_path) == [] and desfechos[0]["motivo"] == "valor_esquecido" and texto == ""


def test_falha_do_armazem_nao_confirma(tmp_path, monkeypatch):
    a = athena(tmp_path)

    def quebra(ponto):
        if ponto == "gravar:antes_commit":
            raise sqlite3.OperationalError("disco cheio")
    a._armazem()._queda = quebra
    texto, desfechos, contexto, _ = falar(a, PEDIDO)
    assert fatos(tmp_path) == [] and desfechos[0]["desfecho"] == "falhou" and "FALHOU" in contexto and texto == ""


def test_armazem_que_nao_abre_falha_sem_gravar(tmp_path, monkeypatch):
    monkeypatch.setattr(pe, "Armazem", lambda *a, **k: (_ for _ in ()).throw(pe.ErroArmazem("chave divergente")))
    a = athena(tmp_path)
    texto, desfechos, _, _ = falar(a, PEDIDO)
    assert desfechos[0] == {"nome": "memoria", "desfecho": "falhou", "motivo": "armazem_indisponivel"} and texto == ""


def test_reinicio_preserva_o_fato_e_a_duplicata(tmp_path):
    a = athena(tmp_path)
    falar(a, PEDIDO)
    a.dormir()
    b = athena(tmp_path)
    _, desfechos, _, _ = falar(b, PEDIDO)
    assert fatos(tmp_path) == [FATO] and desfechos[0]["motivo"] == "ja_existia"
    assert b._arm.verificar()["problemas"] == []


def test_captura_concorrente_do_mesmo_fato_grava_uma_vez(tmp_path):
    instancias = [athena(tmp_path) for _ in range(4)]
    barreira, motivos, erros = threading.Barrier(4), [], []

    def falar_junto(a):
        barreira.wait()
        try:
            motivos.append(falar(a, PEDIDO)[1][0]["motivo"])
        except Exception as exc:  # noqa: BLE001
            erros.append(repr(exc))
    threads = [threading.Thread(target=falar_junto, args=(a,)) for a in instancias]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert erros == [] and fatos(tmp_path) == [FATO]
    assert sorted(motivos) == ["", "ja_existia", "ja_existia", "ja_existia"]


def test_nada_do_fato_vaza_em_eventos_nem_no_banco_fora_do_valor(tmp_path):
    a = athena(tmp_path)
    _, _, _, eventos = falar(a, f"anota que estou estudando grafos {s.CPF}")       # recusado (dado protegido)
    _, _, _, eventos2 = falar(a, PEDIDO)
    publico = json.dumps([e.dado for e in eventos + eventos2 if e.tipo in ("desfecho", "aviso", "ferramenta")],
                         ensure_ascii=False)
    assert "estruturas" not in publico and s.CPF not in publico
    con = sqlite3.connect(tmp_path / "memoria" / "memoria.db")
    try:
        bruto = repr(con.execute("SELECT * FROM origens").fetchall() + con.execute("SELECT * FROM eventos").fetchall())
    finally:
        con.close()
    assert "Anota" not in bruto and "estruturas" not in bruto and s.CPF not in bruto   # origem só como HMAC
    assert (tmp_path / "memoria" / "memoria.db").read_bytes().count(s.CPF.encode()) == 0


def test_gravar_fato_deriva_chave_opaca_e_estavel(tmp_path):
    arm = pe.Armazem(tmp_path, REG)
    k1, k2 = arm.chave_do_fato(FATO), arm.chave_do_fato("  Estou ESTUDANDO estruturas de dados ")
    assert k1 == k2 and k1.startswith("f1-") and "estud" not in k1 and len(k1) <= pe.MAX_CHAVE
    assert arm.gravar_fato(FATO, origem=PEDIDO, turno="a1").confirmado
    r = arm.gravar_fato(FATO, origem=PEDIDO, turno="a2")
    assert r.confirmado and r.dados == {"ja_existia": True}
    arm.fechar()
    assert arm.gravar_fato(FATO, origem=PEDIDO, turno="a3").desfecho == Desfecho.INDISPONIVEL
