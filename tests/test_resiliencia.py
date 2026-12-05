"""Frente C — resiliência: indisponibilidade, interrupção e recuperação. A falha de um componente não inutiliza os
independentes; nenhuma conclusão ou recuperação é declarada sem evidência. Sintético; sem rede, sem modelo real."""
import dataclasses
import sqlite3

import httpx
import pytest

import sinteticos as s
from athena import nucleo
from athena.cerebro import Evento
from athena.config import carregar
from athena.persistencia import Armazem


class CerebroInstavel:
    """Ollama simulado: cai e volta."""
    modelo = "falso"

    def __init__(self):
        self.no_ar, self.chamadas = True, 0

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        self.chamadas += 1
        if not self.no_ar:
            raise httpx.ConnectError("Ollama fora do ar")
        yield Evento("texto", "Oi! Estou aqui.")

    def gerar_consulta(self, *a, **k):
        return ""

    def descarregar(self):                       # mesmo contrato do Cerebro real: falha = False, nunca exceção
        return self.no_ar


def athena(tmp_path, **kw):
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, ferramentas_ativas=False, memoria_captura=True,
                              ariadne=True, autoconhecimento=True, **kw)
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = CerebroInstavel(), s.registro()
    return a


def textos(a, pedido):
    return [e for e in a.responder(pedido)]


def texto(eventos):
    return " ".join(e.dado for e in eventos if e.tipo == "texto" and isinstance(e.dado, str))


# ── Ollama indisponível ──
def test_ollama_fora_do_ar_nao_derruba_o_que_nao_depende_dele(tmp_path):
    a = athena(tmp_path)
    a.cerebro.no_ar = False
    with pytest.raises(httpx.ConnectError):
        textos(a, "oi, tudo bem?")                                   # conversa: falha visível (o serviço vira "erro")
    assert "Criei a tarefa" in texto(textos(a, "cria tarefa revisar slides"))   # tarefas: sem modelo
    anotar = textos(a, "anota que gosto de xadrez")                    # memória: sem modelo
    assert any(e.tipo == "desfecho" and e.dado.get("desfecho") == "confirmado" for e in anotar)
    assert "pesquisar na internet" in texto(textos(a, "o que você consegue fazer agora?"))


def test_ollama_volta_e_a_conversa_se_recupera_sem_inventar_o_turno_perdido(tmp_path):
    a = athena(tmp_path)
    a.cerebro.no_ar = False
    with pytest.raises(httpx.ConnectError):
        textos(a, "me conta uma curiosidade")
    a.cerebro.no_ar = True
    assert "Estou aqui" in texto(textos(a, "oi de novo"))
    historico = str(a.memoria.mensagens())
    assert "curiosidade" not in historico or "Estou aqui" in historico      # turno perdido não vira resposta falsa


def test_dormir_com_ollama_fora_nao_trava_e_diz_que_nao_confirmou(tmp_path):
    a = athena(tmp_path)
    textos(a, "cria tarefa revisar slides")                         # armazém aberto
    a.cerebro.no_ar = False
    assert a.dormir() is False                                       # não afirma que liberou a VRAM
    assert a._arm is None                                            # e o armazém foi fechado mesmo assim


# ── armazém com falha / banco incompatível ──
def _quebrar(tmp_path, como):
    arm = Armazem(tmp_path / "memoria", s.registro())
    arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno="ab1")
    if como == "versao":
        arm.db.execute("UPDATE meta SET valor='99' WHERE chave='esquema_versao'")
    arm.fechar()
    if como == "chave":
        (tmp_path / "memoria" / "chave.hmac").write_bytes(b"\x02" * 32)


@pytest.mark.parametrize("como", ["versao", "chave"])
def test_armazem_incompativel_falha_fechado_e_a_conversa_continua(tmp_path, como):
    _quebrar(tmp_path, como)
    a = athena(tmp_path)
    memoria = textos(a, "anota que estou lendo Duna")
    assert any(e.tipo == "desfecho" and e.dado.get("desfecho") == "falhou" for e in memoria)
    assert "Anotado" not in texto(memoria)
    tarefa = textos(a, "cria tarefa revisar slides")
    assert any(e.tipo == "desfecho" and e.dado.get("desfecho") == "indisponivel" for e in tarefa)
    assert "Criei" not in texto(tarefa)
    assert "Estou aqui" in texto(textos(a, "oi, tudo bem?"))         # o resto segue
    con = sqlite3.connect(tmp_path / "memoria" / "memoria.db")
    try:
        assert con.execute("SELECT COUNT(*) FROM fatos").fetchone()[0] == 1   # nada foi alterado no banco
    finally:
        con.close()


# ── configuração inválida ──
def test_candidata_com_config_invalida_nao_inicia(tmp_path, capsys, monkeypatch):
    from athena import candidata
    ruim = tmp_path / "ruim.toml"
    ruim.write_text("[candidata\ndados_sinteticos = ", encoding="utf-8")
    monkeypatch.setattr("athena.nucleo.Athena", lambda *a, **k: pytest.fail("iniciou com config inválida"))
    assert candidata.main(["--config", str(ruim), "--iniciar"]) == 3
    assert "configuração inválida" in capsys.readouterr().out


# ── tarefas: cancelamento e encerramento durante a operação ──
def test_encerrar_no_meio_de_uma_leitura_de_tarefas_nao_deixa_transacao_aberta(tmp_path):
    a = athena(tmp_path)
    textos(a, "cria tarefa revisar slides")
    gerador = a.responder("minhas tarefas")
    for e in gerador:
        if e.tipo == "desfecho":
            break                                                    # interrompido ANTES de publicar o texto
    gerador.close()
    assert not a._arm.db.in_transaction
    assert "revisar slides" in texto(textos(a, "minhas tarefas"))   # e a próxima leitura funciona


def test_cancelar_tarefa_e_confirmado_so_uma_vez(tmp_path):
    a = athena(tmp_path)
    textos(a, "cria tarefa revisar slides")
    assert "Cancelei" in texto(textos(a, "cancela a tarefa #1"))
    segunda = texto(textos(a, "cancela a tarefa #1"))
    assert "Cancelei" not in segunda and "já foi concluída ou cancelada" in segunda


# ───────────── pesquisa: injeção de falha no transporte SIMULADO (nunca rede real) ─────────────
@pytest.mark.parametrize("falha", [httpx.ConnectError("sem rota"), OSError("rede caiu"), RuntimeError("provedor quebrou"),
                                   ValueError("resposta inesperada"), httpx.ReadTimeout("lento")])
def test_falha_do_transporte_da_pesquisa_nao_quebra_a_conversa_e_se_recupera(tmp_path, falha):
    from test_piloto_pesquisa import Transporte, _texto, athena_piloto
    t = Transporte(erro=falha)
    a = athena_piloto(tmp_path, t, roteiros=[[Evento("texto", "Pesquisei e foi 3 a 0. Não consegui confirmar agora.")],
                                             [Evento("texto", "Claro, pode contar comigo.")],
                                             [Evento("texto", "O placar foi 2 a 1 [1].")]])
    eventos = list(a.responder("qual foi o placar do último jogo do time a?"))
    assert [e.dado["desfecho"] for e in eventos if e.tipo == "desfecho"] == ["falhou"]
    assert "Pesquisei" not in _texto(eventos)                       # nada de alegar pesquisa que falhou
    assert not any(e.tipo == "erro" and "Traceback" in str(e.dado) for e in eventos)
    assert len(t.consultas) >= 1                                     # a falha veio do transporte, não de um atalho
    assert _texto(a.responder("me ajuda a organizar a semana?")) == "Claro, pode contar comigo."   # conversa segue
    t.erro = None                                                    # o "provedor" voltou
    eventos = list(a.responder("tenta de novo aí"))
    assert [e.dado["desfecho"] for e in eventos if e.tipo == "desfecho"] == ["confirmado"]


def test_falha_da_pesquisa_que_carrega_segredo_na_mensagem_nao_o_mostra(tmp_path):
    from test_piloto_pesquisa import Transporte, athena_piloto
    t = Transporte(erro=OSError(f"falhou ao enviar {s.CHAVE_API}"))
    a = athena_piloto(tmp_path, t, roteiros=[[Evento("texto", "Não consegui agora.")]])
    tudo = repr(list(a.responder("qual foi o placar do último jogo do time a?")))
    assert s.CHAVE_API not in tudo
