"""F03.3 — manutenção explícita pela conversa: esquecer e corrigir UMA anotação, alvo EXATO, pelo
armazém homologado (tombstone, atomicidade, limpeza). Dados SINTÉTICOS, armazém real, sem rede."""
import dataclasses
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from athena import nucleo, persistencia as pe, privacidade as pv
from athena.cerebro import Evento
from athena.config import carregar
from athena.resultado import Desfecho

import sinteticos as s

REG = s.registro()
GRAFOS, ARVORES = "estou estudando grafos", "estou estudando árvores"


class CerebroFalso:
    modelo = "falso"

    def __init__(self):
        self.pedidos = []

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        self.pedidos.append([m.get("content") for m in mensagens])
        yield Evento("texto", "Ok.")

    def gerar_consulta(self, *a, **k):
        return ""

    def descarregar(self):
        return True


def athena(tmp_path, captura=True):
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, memoria_captura=captura, memoria_recuperacao=True,
                              ferramentas_ativas=False)
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = CerebroFalso(), s.registro()
    return a


def falar(a, texto):
    antes = len(a.cerebro.pedidos)
    eventos = list(a.responder(texto))
    texto_saida = "".join(e.dado for e in eventos if e.tipo == "texto")
    desfechos = [e.dado for e in eventos if e.tipo == "desfecho"]
    return texto_saida, desfechos, len(a.cerebro.pedidos) > antes


def fatos(pasta):
    banco = pasta / "memoria" / "memoria.db"
    if not banco.exists():
        return None
    con = sqlite3.connect(banco)
    try:
        return sorted(v for (v,) in con.execute("SELECT valor FROM fatos"))
    finally:
        con.close()


# ═════════ política ═════════
@pytest.mark.parametrize("texto, tipo, alvo, novo", [
    ("esquece que estou estudando grafos", "esquecer", GRAFOS, ""),
    ("Athena, apaga a anotação de que gosto de xadrez.", "esquecer", "gosto de xadrez", ""),
    ("apaga a anotação: gosto de xadrez", "esquecer", "gosto de xadrez", ""),
    ("troca que estou estudando grafos por estou estudando árvores", "corrigir", GRAFOS, ARVORES),
    ("corrige a anotação: gosto de xadrez para gosto de damas", "corrigir", "gosto de xadrez", "gosto de damas"),
])
def test_pedido_explicito_de_manutencao(texto, tipo, alvo, novo):
    d = pv.decidir_manutencao(texto, pv.abrir_turno(texto, REG))
    assert d.pedido and d.permitido and (d.tipo, d.alvo, d.novo) == (tipo, alvo, novo)


@pytest.mark.parametrize("texto, motivo", [
    ("esquece que estudo grafos?", "pergunta"),
    ("esquece que estudo grafos e pesquisa o placar", "pedido_misto"),
    ("esquece que estudo grafos quando eu disser", "mensagem_condicional"),
    ("troca que estudo para a prova por estudo para o exame", "correcao_ambigua"),
    ("troca que estudo grafos por estou fazendo terapia", "fato_nao_admitido"),
    ("troca que estudo grafos por estou lendo sobre depressão", "tema_sensivel"),
    (f"troca que estudo grafos por estudo {s.CPF}", "fatos_multiplos"),   # pontos do CPF = outra frase
])
def test_manutencao_impedida(texto, motivo):
    d = pv.decidir_manutencao(texto, pv.abrir_turno(texto, REG))
    assert d.pedido and not d.permitido and d.motivo == motivo


@pytest.mark.parametrize("texto", ["não esquece que estudo grafos", "se eu pedir, esquece que estudo grafos",
                                   "esquece o que eu disse", "eu esqueci que estudo grafos", "estou estudando grafos"])
def test_nao_e_pedido_de_manutencao(texto):
    assert not pv.decidir_manutencao(texto, pv.abrir_turno(texto, REG)).pedido


# ═════════ núcleo: esquecer ═════════
def test_esquecer_exato_e_tombstone_impede_ressurreicao(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    texto, desfechos, chamou_modelo = falar(a, f"esquece que {GRAFOS}")
    assert fatos(tmp_path) == [] and texto.startswith("Esqueci essa anotação") and not chamou_modelo
    assert desfechos[0]["desfecho"] == "confirmado"
    texto, desfechos, _ = falar(a, f"anota que {GRAFOS}")
    assert fatos(tmp_path) == [] and desfechos[0]["motivo"] == "valor_esquecido"


def test_esquecer_por_aproximacao_nao_apaga(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    texto, _, _ = falar(a, "esquece que estou estudando grafo")      # quase igual: não é o alvo
    assert fatos(tmp_path) == [GRAFOS] and texto == nucleo.RESPOSTA_NAO_ACHEI


def test_esquecer_com_normalizacao_exata(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    falar(a, "esquece que  ESTOU estudando   grafos")
    assert fatos(tmp_path) == []


def test_memoria_desligada_nao_mexe(tmp_path):
    arm = pe.Armazem(tmp_path / "memoria", REG)
    arm.gravar_fato(GRAFOS, origem="anota x", turno="a1")
    arm.fechar()
    a = athena(tmp_path, captura=False)
    texto, desfechos, _ = falar(a, f"esquece que {GRAFOS}")
    assert fatos(tmp_path) == [GRAFOS] and texto == nucleo.RESPOSTA_MANUTENCAO_DESLIGADA and a._arm is None


def test_historico_guarda_marcador(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    falar(a, f"esquece que {GRAFOS}")
    assert all("grafos" not in (m.get("content") or "") for m in a.memoria.mensagens())


# ═════════ núcleo: corrigir ═════════
def test_corrigir_e_atomico_com_proveniencia(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    texto, desfechos, _ = falar(a, f"troca que {GRAFOS} por {ARVORES}")
    assert fatos(tmp_path) == [ARVORES] and texto == nucleo.RESPOSTA_CORRIGIDO
    con = sqlite3.connect(tmp_path / "memoria" / "memoria.db")
    try:
        tipos = [t for (t,) in con.execute("SELECT o.tipo FROM fatos f JOIN origens o ON o.id=f.origem_id")]
        exclusoes = con.execute("SELECT COUNT(*) FROM exclusoes").fetchone()[0]
    finally:
        con.close()
    assert tipos == ["correcao"] and exclusoes == 1
    assert falar(a, f"anota que {GRAFOS}")[1][0]["motivo"] == "valor_esquecido"   # o antigo não volta
    assert a._arm.verificar()["problemas"] == []


@pytest.mark.parametrize("novo, motivo", [("estou lendo sobre depressão", "tema_sensivel"),
                                          ("estou estudando grafos, árvores", "fato_composto")])
def test_corrigir_para_valor_recusado_mantem_o_antigo(tmp_path, novo, motivo):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    texto, desfechos, _ = falar(a, f"troca que {GRAFOS} por {novo}")
    assert fatos(tmp_path) == [GRAFOS] and desfechos[0]["motivo"] == motivo


def test_corrigir_para_valor_esquecido_ou_existente(tmp_path):
    arm = pe.Armazem(tmp_path, REG)
    arm.gravar_fato(GRAFOS, origem="anota x", turno="a1")
    arm.gravar_fato(ARVORES, origem="anota x", turno="a1")
    r = arm.corrigir_fato(GRAFOS, ARVORES, origem="troca x", turno="a2")
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "ja_existia"
    arm.esquecer_fato(ARVORES)
    r = arm.corrigir_fato(GRAFOS, ARVORES, origem="troca x", turno="a2")
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "valor_esquecido"
    assert sorted(v for (v,) in arm.db.execute("SELECT valor FROM fatos")) == [GRAFOS]


def test_corrigir_alvo_inexistente(tmp_path):
    arm = pe.Armazem(tmp_path, REG)
    r = arm.corrigir_fato(GRAFOS, ARVORES, origem="troca x", turno="a2")
    assert r.confirmado and r.dados == {"encontrado": False, "corrigido": False}


# ═════════ falhas injetadas e reinício ═════════
@pytest.mark.parametrize("ponto", ["corrigir:apos_tombstone", "corrigir:antes_commit"])
def test_queda_antes_do_commit_nao_muda_nada(tmp_path, ponto):
    arm = pe.Armazem(tmp_path, REG)
    arm.gravar_fato(GRAFOS, origem="anota x", turno="a1")

    def quebra(p):
        if p == ponto:
            raise sqlite3.OperationalError("disco cheio")
    arm._queda = quebra
    r = arm.corrigir_fato(GRAFOS, ARVORES, origem="troca x", turno="a2")
    assert r.desfecho == Desfecho.FALHOU
    assert [v for (v,) in arm.db.execute("SELECT valor FROM fatos")] == [GRAFOS]
    assert arm.db.execute("SELECT COUNT(*) FROM exclusoes").fetchone()[0] == 0


def test_queda_real_de_processo_antes_do_commit(tmp_path):
    arm = pe.Armazem(tmp_path, REG)
    arm.gravar_fato(GRAFOS, origem="anota x", turno="a1")
    arm.fechar()
    raiz = Path(__file__).resolve().parent.parent
    codigo = ("import os,sys;sys.path[:0]=[r'%s',r'%s'];from athena.persistencia import Armazem;import sinteticos as s;"
              "a=Armazem(sys.argv[1],s.registro(),queda=lambda p: os._exit(77) if p=='corrigir:antes_commit' else None);"
              "a.corrigir_fato(%r,%r,origem='troca x',turno='a2')") % (raiz, raiz / "tests", GRAFOS, ARVORES)
    r = subprocess.run([sys.executable, "-I", "-c", codigo, str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 77
    depois = pe.Armazem(tmp_path, REG)
    assert [v for (v,) in depois.db.execute("SELECT valor FROM fatos")] == [GRAFOS]
    assert depois.verificar()["problemas"] == []


def test_erro_depois_do_commit_e_conferido(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")

    def quebra(p):
        if p == "corrigir:apos_commit":
            raise RuntimeError("queda depois do commit")
    a._arm._queda = quebra
    texto, desfechos, _ = falar(a, f"troca que {GRAFOS} por {ARVORES}")
    assert fatos(tmp_path) == [ARVORES] and desfechos[0]["motivo"] == "verificado_apos_erro"


def test_reinicio_preserva_correcao_e_tombstone(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    falar(a, f"troca que {GRAFOS} por {ARVORES}")
    a.dormir()
    b = athena(tmp_path)
    assert falar(b, f"anota que {GRAFOS}")[1][0]["motivo"] == "valor_esquecido"
    assert fatos(tmp_path) == [ARVORES]


# ═════════ compatível com a recuperação ═════════
def test_fato_corrigido_some_das_entregas_seguintes(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    falar(a, "me fala de grafos")
    assert any(GRAFOS in (c or "") for c in a.cerebro.pedidos[-1])
    falar(a, f"troca que {GRAFOS} por {ARVORES}")
    falar(a, "me fala de grafos")
    assert not any(GRAFOS in (c or "") for c in a.cerebro.pedidos[-1])


# ═════════ confirmação após erro só com evidência DESTA operação (revisão Codex r2) ═════════
def test_esquecer_alvo_ausente_com_erro_nao_fabrica_confirmacao(tmp_path, monkeypatch):
    a = athena(tmp_path)
    falar(a, f"anota que {ARVORES}")

    def explode(self, valor):
        raise RuntimeError("antes de qualquer alteração")
    monkeypatch.setattr(pe.Armazem, "esquecer_fato", explode)
    texto, desfechos, _ = falar(a, f"esquece que {GRAFOS}")
    assert texto == nucleo.RESPOSTA_MANUTENCAO_INDETERMINADA and desfechos[0]["motivo"] == "indeterminado"
    assert "Esqueci" not in texto


def test_esquecer_erro_depois_do_commit_e_indeterminado(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")

    def quebra(p):
        if p == "esquecer:apos_commit":
            raise RuntimeError("queda depois do commit")
    a._arm._queda = quebra
    texto, desfechos, _ = falar(a, f"esquece que {GRAFOS}")
    assert fatos(tmp_path) == [] and texto == nucleo.RESPOSTA_MANUTENCAO_INDETERMINADA


def test_corrigir_erro_sem_alteracao_e_falha(tmp_path, monkeypatch):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")

    def explode(self, *x, **k):
        raise RuntimeError("antes de qualquer alteração")
    monkeypatch.setattr(pe.Armazem, "corrigir_fato", explode)
    texto, desfechos, _ = falar(a, f"troca que {GRAFOS} por {ARVORES}")
    assert texto == nucleo.RESPOSTA_MANUTENCAO_FALHOU and desfechos[0]["motivo"] == "erro_sem_alteracao"
    assert fatos(tmp_path) == [GRAFOS]


def test_corrigir_erro_com_alvo_apagado_por_outro_e_indeterminado(tmp_path, monkeypatch):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    outro = pe.Armazem(tmp_path / "memoria", REG)

    def apaga_e_explode(self, *x, **k):
        outro.esquecer_fato(GRAFOS)
        raise RuntimeError("falhou")
    monkeypatch.setattr(pe.Armazem, "corrigir_fato", apaga_e_explode)
    texto, desfechos, _ = falar(a, f"troca que {GRAFOS} por {ARVORES}")
    assert texto == nucleo.RESPOSTA_MANUTENCAO_INDETERMINADA and fatos(tmp_path) == []


@pytest.mark.parametrize("ponto", ["corrigir:apos_tombstone", "corrigir:antes_commit"])
def test_queda_na_correcao_depois_reinicio_e_regravar_antigo(tmp_path, ponto):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")

    def quebra(p):
        if p == ponto:
            raise sqlite3.OperationalError("disco cheio")
    a._arm._queda = quebra
    falar(a, f"troca que {GRAFOS} por {ARVORES}")
    a.dormir()
    b = athena(tmp_path)
    assert fatos(tmp_path) == [GRAFOS]
    assert falar(b, f"anota que {GRAFOS}")[1][0]["motivo"] != "valor_esquecido"   # sem tombstone órfão


def test_chave_derivada_com_cara_de_documento_nao_recusa_o_fato(tmp_path, monkeypatch):
    """Flake real da suíte: o HMAC hex da chave às vezes parece telefone/CPF/cartão e o fato comum era
    recusado como protegido. A chave derivada não é conteúdo do usuário: não entra na classificação."""
    arm = pe.Armazem(tmp_path, REG)
    monkeypatch.setattr(pe.Armazem, "chave_do_fato", lambda self, v: "f1-0772f7c0006eb3b069a2235241328590f85233c0")
    assert pv.reconhecer("f1-0772f7c0006eb3b069a2235241328590f85233c0", REG)   # a chave casaria um padrão
    assert arm.gravar_fato(GRAFOS, origem="anota x", turno="a1").confirmado
    assert not arm.gravar("f1-0772f7c0006eb3b069a2235241328590f85233c0", "x", origem="o", turno="a2").confirmado


def test_conferencia_que_falha_depois_do_erro_e_indeterminada(tmp_path, monkeypatch):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")

    def quebra(p):
        if p == "corrigir:apos_commit":
            raise RuntimeError("queda depois do commit")
    a._arm._queda = quebra

    def conferencia(self, valor):
        raise pe.sqlite3.OperationalError("disco sumiu")
    monkeypatch.setattr(pe.Armazem, "turno_de_origem", conferencia)
    texto, desfechos, _ = falar(a, f"troca que {GRAFOS} por {ARVORES}")
    assert texto == nucleo.RESPOSTA_MANUTENCAO_INDETERMINADA and desfechos[0]["motivo"] == "indeterminado"
