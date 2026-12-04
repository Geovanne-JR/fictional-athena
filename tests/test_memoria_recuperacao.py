"""F03.2 — recuperação mínima de fatos anotados (R25 relevância, R26 recusa, R27 exclusão concorrente,
R19 reconhecimento tardio, D5 orçamento). Dados SINTÉTICOS, armazém real em pasta temporária, sem rede."""
import dataclasses
import json
import threading
import time

import pytest

from athena import nucleo, persistencia as pe, privacidade as pv
from athena.cerebro import Evento
from athena.config import carregar

import sinteticos as s

REG = s.registro()


class CerebroEspiao:
    """Cérebro falso que anota o [contexto] recebido e se havia transação aberta durante a 'geração'."""
    modelo = "falso"

    def __init__(self, athena=None):
        self.enviadas, self.athena, self.transacao_aberta = [], athena, []

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        self.enviadas.append(mensagens)
        arm = self.athena._arm if self.athena else None
        self.transacao_aberta.append(bool(arm and arm.db.in_transaction))
        yield Evento("texto", "Ok.")

    def gerar_consulta(self, *a, **k):
        return ""

    def descarregar(self):
        return True


def athena(tmp_path, recuperacao=True):
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, memoria_captura=True,
                              memoria_recuperacao=recuperacao, ferramentas_ativas=False)
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = CerebroEspiao(), s.registro()
    a.cerebro.athena = a
    return a


def anotar(a, *falas):
    for f in falas:
        list(a.responder(f))


def contexto(a, texto):
    list(a.responder(texto))
    return next(m["content"] for m in reversed(a.cerebro.enviadas[-1]) if m["role"] == "user")


CANDIDATOS = [(1, "gosto de xadrez"), (2, "estou estudando cerâmica"), (3, "estou estudando estruturas de dados"),
              (4, "estou lendo Duna")]


# ═════════ seleção (função pura) ═════════
@pytest.mark.parametrize("consulta, esperado", [
    ("bora jogar xadrez hoje", [1]),                       # R25: xadrez, não cerâmica
    ("me explica estruturas de dados", [3]),
    ("você lembra o que eu tô lendo?", [4]),               # recordação pela moldura
    ("quero uma receita de bolo", []),                     # nada em comum
    ("hoje eu tô cansado", []),                            # só palavras vazias/genéricas
    ("o que eu tô estudando mesmo?", [3, 2]),              # até 2
])
def test_selecao_conservadora(consulta, esperado):
    assert pv.selecionar_relevantes(consulta, CANDIDATOS) == esperado


def test_empate_no_corte_abstem():
    candidatos = [(i, f"estou estudando tema{i}") for i in range(1, 5)]
    assert pv.selecionar_relevantes("o que eu tô estudando?", candidatos) == []   # 4 empatados para 2 vagas


def test_selecao_com_erro_abstem(monkeypatch):
    monkeypatch.setattr(pv.lexico, "carregar_recursos", lambda: (_ for _ in ()).throw(RuntimeError("x")))
    assert pv.selecionar_relevantes("xadrez", CANDIDATOS) == []


@pytest.mark.parametrize("texto", ["não consulte a memória, o que eu estudo?", "sem usar a memória: me fala de xadrez",
                                   "esquece o que eu disse, vamos falar de xadrez"])
def test_recusa_explicita_de_memoria(texto):
    assert pv.recusa_memoria(texto)


def test_conversa_comum_nao_e_recusa():
    assert not pv.recusa_memoria("bora jogar xadrez")


# ═════════ núcleo ═════════
def test_fato_relevante_vai_so_para_o_contexto_deste_turno(tmp_path):
    a = athena(tmp_path)
    anotar(a, "anota que gosto de xadrez", "anota que estou estudando cerâmica")
    ctx = contexto(a, "bora jogar xadrez hoje")
    assert '"fato": "gosto de xadrez"' in ctx and "cerâmica" not in ctx and "NÃO são seus gostos" in ctx
    assert "gosto de xadrez" not in json.dumps(a.memoria.mensagens(), ensure_ascii=False)   # nunca no histórico
    # trava de entrega segurada só até o 1º sinal do modelo (despacho); depois do turno, nada aberto
    assert a.cerebro.transacao_aberta == [True] and not a._arm.db.in_transaction


def test_recuperacao_desligada_nao_le_nem_abre(tmp_path):
    a = athena(tmp_path, recuperacao=False)
    anotar(a, "anota que gosto de xadrez")
    a.dormir()
    b = athena(tmp_path, recuperacao=False)
    ctx = contexto(b, "bora jogar xadrez")
    assert "\"fato\": \"gosto de xadrez\"" not in ctx and b._arm is None


def test_config_padrao_tem_recuperacao_desligada():
    assert carregar().memoria_recuperacao is False


def test_recusa_vence_e_nada_e_lido(tmp_path, monkeypatch):
    a = athena(tmp_path)
    anotar(a, "anota que gosto de xadrez")
    lidos = []
    monkeypatch.setattr(pe.Armazem, "entregar_relevantes", lambda *x, **k: lidos.append(1))
    ctx = contexto(a, "não consulte a memória: bora jogar xadrez")
    assert lidos == [] and "não use nada do que foi anotado" in ctx and "«" not in ctx


def test_fato_esquecido_nao_e_entregue(tmp_path):
    a = athena(tmp_path)
    anotar(a, "anota que gosto de xadrez")
    a._arm.esquecer(a._arm.chave_do_fato("gosto de xadrez"))
    assert "\"fato\": \"gosto de xadrez\"" not in contexto(a, "bora jogar xadrez")


def test_reconhecimento_tardio_nao_entrega(tmp_path):
    a = athena(tmp_path)
    arm = a._armazem()
    assert arm.gravar_fato("estou lendo Zorbatron9000x", origem="anota que estou lendo Zorbatron9000x",
                           turno="a1").confirmado
    list(a.responder("minha senha: Zorbatron9000x"))          # a sessão passa a reconhecer como segredo
    ctx = contexto(a, "o que eu tô lendo?")
    assert "Zorbatron" not in ctx


def test_orcamento_de_contexto(tmp_path):
    a = athena(tmp_path)
    arm = a._armazem()
    for i in range(2):
        arm.gravar_fato(f"estou lendo {'livro' + str(i) + ' ' + 'x' * 90}"[:100], origem="anota x", turno="a1")
    ctx = contexto(a, "o que eu tô lendo?")
    trecho = ctx.split("anotar):", 1)[1] if "anotar):" in ctx else ""
    assert len(trecho) <= pv.MAX_CARACTERES_RECUPERADOS + 10


def test_contexto_fechado_nao_le(tmp_path, monkeypatch):
    a = athena(tmp_path)
    anotar(a, "anota que gosto de xadrez")
    monkeypatch.setattr(pv.lexico, "analisar", lambda *x, **k: (_ for _ in ()).throw(RuntimeError("x")))
    lidos = []
    monkeypatch.setattr(pe.Armazem, "entregar_relevantes", lambda *x, **k: lidos.append(1))
    contexto(a, "bora jogar xadrez")
    assert lidos == []


# ═════════ armazém: seleção e entrega na mesma seção crítica ═════════
def test_esquecimento_concorrente_espera_a_entrega_e_a_proxima_nao_entrega(tmp_path):
    a = pe.Armazem(tmp_path, REG)
    assert a.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno="a1").confirmado
    outro = pe.Armazem(tmp_path, REG)                       # outra conexão (como outro processo)
    dentro, soltar, ordem = threading.Event(), threading.Event(), []

    def consumidor(itens):
        dentro.set()
        soltar.wait(5)
        ordem.append(("entregue", [i["valor"] for i in itens]))

    t = threading.Thread(target=lambda: a.entregar_relevantes(lambda c: [i for i, _ in c], consumidor))
    t.start()
    assert dentro.wait(5)
    esq = threading.Thread(target=lambda: ordem.append(("esquecido", outro.esquecer(
        outro.chave_do_fato("gosto de xadrez")).confirmado)))
    esq.start()
    time.sleep(0.3)
    assert ordem == []                                      # o esquecimento espera a entrega em andamento
    soltar.set()
    t.join(5)
    esq.join(10)
    assert ordem == [("entregue", ["gosto de xadrez"]), ("esquecido", True)]
    entregues = []
    a.entregar_relevantes(lambda c: [i for i, _ in c], entregues.extend)
    assert entregues == []                                  # depois de confirmado, nada mais sai


def test_busca_incompleta_abstem(tmp_path):
    a = pe.Armazem(tmp_path, REG)
    for i in range(3):
        g = a.gravar_fato(f"estou lendo livro{i}", origem="anota x", turno="a1")
        assert g.confirmado, g
    recebidos = []
    r = a.entregar_relevantes(lambda c: [i for i, _ in c], recebidos.extend, maximo_candidatos=2)
    assert r.confirmado and r.motivo == "candidatos_demais" and recebidos == [], r


def test_resultado_e_eventos_sem_valores(tmp_path):
    a = pe.Armazem(tmp_path, REG)
    a.gravar_fato("gosto de xadrez", origem="anota x", turno="a1")
    r = a.entregar_relevantes(lambda c: [i for i, _ in c], lambda itens: None)
    assert r.dados == {"entregues": 1} and "xadrez" not in json.dumps(r.evento())


def test_consumidor_que_falha_nao_confirma(tmp_path):
    a = pe.Armazem(tmp_path, REG)
    g = a.gravar_fato("gosto de xadrez", origem="anota x", turno="a1")
    assert g.confirmado, g
    r = a.entregar_relevantes(lambda c: [i for i, _ in c], lambda itens: (_ for _ in ()).throw(RuntimeError("x")))
    assert not r.confirmado and r.motivo == "consumidor" and not a.db.in_transaction, r


# ═════════ revisão final (Codex): F03.2 fica como teste isolado ═════════
@pytest.mark.parametrize("linha, esperado", [("", False), ("recuperacao = true", True), ('recuperacao = "true"', False),
                                             ("recuperacao = 1", False), ("recuperacao = false", False)])
def test_config_so_liga_a_recuperacao_com_true_explicito(tmp_path, linha, esperado):
    """F03.2 ratificada (04/12): a config passa a ler `recuperacao`, mas só o booleano `true` liga."""
    toml = tmp_path / "cfg.toml"
    base = (pe.Path(__file__).resolve().parent.parent / "config" / "athena.toml").read_text(encoding="utf-8")
    toml.write_text(base.replace("[memoria]", f"[memoria]\n{linha}\ncaptura = true", 1), encoding="utf-8")
    cfg = carregar(toml)
    assert cfg.memoria_recuperacao is esperado and cfg.memoria_captura is True


def test_configs_versionadas_deixam_a_memoria_desligada():
    raiz = pe.Path(__file__).resolve().parent.parent
    for nome in ("athena.toml", "athena_lab_web.toml", "athena_lab_v042.toml"):
        cfg = carregar(raiz / "config" / nome)
        assert cfg.memoria_recuperacao is False and cfg.memoria_captura is False, nome


def test_sem_vocabulario_de_recusa_nao_consulta(monkeypatch):
    from athena import lexico
    rec = lexico.carregar_recursos()
    listas = dict(rec.listas, recusas_de_memoria=())
    monkeypatch.setattr(lexico, "carregar_recursos", lambda: dataclasses.replace(rec, listas=listas))
    assert pv.recusa_memoria("bora jogar xadrez")


def test_falha_no_meio_do_lote_descarta_tudo(tmp_path, monkeypatch):
    a = athena(tmp_path)
    anotar(a, "anota que gosto de xadrez", "anota que estou lendo sobre xadrez")
    assert sorted(f for _, f in a._arm.db.execute("SELECT id, valor FROM fatos").fetchall()) == [
        "estou lendo sobre xadrez", "gosto de xadrez"]
    original = pv.reconhecer

    def reconhecer(texto, registro=None):
        if texto == "estou lendo sobre xadrez":     # o SEGUNDO fato do lote (ordem por id)
            raise RuntimeError("quebrou no segundo")
        return original(texto, registro)
    monkeypatch.setattr(pv, "reconhecer", reconhecer)
    assert "\"fato\": \"gosto de xadrez\"" not in contexto(a, "bora jogar xadrez")
