"""F03.4 — Recall/Explain mínimo: o dono VÊ a memória pela conversa. Respondido pelo núcleo (sem o modelo),
leitura sob `BEGIN IMMEDIATE` e publicação da mensagem inteira ainda sob a transação (unidade de entrega =
publicação ao dono). Valores nunca vão ao histórico/diário. Dados SINTÉTICOS, armazém real, sem rede."""
import threading

import pytest

from athena import nucleo, persistencia as pe, privacidade as pv

import sinteticos as s
from test_memoria_manutencao import ARVORES, GRAFOS, athena, falar, fatos

REG = s.registro()


def ctx(texto):
    return pv.abrir_turno(texto, REG)


# ═════════ política ═════════
@pytest.mark.parametrize("texto", ["o que você anotou sobre mim?", "Athena, quais são minhas anotações?",
                                   "me mostra minhas anotações", "lista minhas anotações", "O que você sabe sobre mim?",
                                   "que você tem anotado sobre mim?", "o que tem na sua memória sobre mim?"])
def test_pedido_de_listar(texto):
    d = pv.decidir_consulta_memoria(texto, ctx(texto))
    assert d.pedido and d.permitido and d.tipo == "listar"


@pytest.mark.parametrize("texto", [f"por que você anotou que {GRAFOS}?", f"qual a origem da anotação de que {GRAFOS}?",
                                   f"explica a origem da anotação: {GRAFOS}", f"de onde veio a anotação de que {GRAFOS}?"])
def test_pedido_de_explicar_com_alvo(texto):
    d = pv.decidir_consulta_memoria(texto, ctx(texto))
    assert d.pedido and d.permitido and d.tipo == "explicar" and d.alvo == GRAFOS


@pytest.mark.parametrize("texto", ["o que você acha de mim?", f"anota que {GRAFOS}", "lista os planetas",
                                   "minhas anotações de cálculo estão boas?", "lista minhas anotações e me conta uma piada",
                                   "se der, lista minhas anotações", "esquece que estou estudando grafos",
                                   # pergunta natural sobre o que o MODELO disse: segue para a conversa
                                   "de onde você tirou que o Python 3.15 saiu?", f"por que você sabe que {GRAFOS}?"])
def test_nao_e_pedido_de_consulta(texto):
    assert not pv.decidir_consulta_memoria(texto, ctx(texto)).pedido


def test_contexto_fechado_recusa():
    d = pv.decidir_consulta_memoria("lista minhas anotações", pv.contexto_fechado("teste"))
    assert d.pedido and not d.permitido and d.motivo == "sem_contexto"


def test_alvo_longo_demais_recusa():
    t = "explica a origem da anotação: " + "x" * 150
    d = pv.decidir_consulta_memoria(t, ctx(t))
    assert d.pedido and not d.permitido and d.motivo == "alvo_invalido"


# ═════════ núcleo: Recall ═════════
def test_listar_pelo_nucleo_sem_modelo_e_sem_valores_no_historico(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    texto, desfechos, chamou_modelo = falar(a, "o que você anotou sobre mim?")
    assert GRAFOS in texto and "anotado a seu pedido" in texto and texto.startswith("Tenho 1 anotação sua")
    assert not chamou_modelo and desfechos[0]["desfecho"] == "confirmado"
    historico = str(a.memoria.mensagens())
    assert GRAFOS not in historico and nucleo.MARCADOR_CONSULTA_MEMORIA in historico


def test_lista_vazia_e_indisponivel_sao_diferentes(tmp_path, monkeypatch):
    a = athena(tmp_path)
    assert falar(a, "lista minhas anotações")[0] == nucleo.RESPOSTA_LISTA_VAZIA

    def explode(self, *x, **k):
        raise pe.sqlite3.OperationalError("disco sumiu")
    monkeypatch.setattr(pe.Armazem, "ler_memoria", explode)
    texto, desfechos, _ = falar(a, "lista minhas anotações")
    assert texto == nucleo.RESPOSTA_CONSULTA_FALHOU and desfechos[0]["desfecho"] == "falhou"


def test_esquecido_nao_aparece_e_corrigido_mostra_a_correcao(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    falar(a, "anota que gosto de xadrez")
    falar(a, "esquece que gosto de xadrez")
    falar(a, f"troca que {GRAFOS} por {ARVORES}")
    texto = falar(a, "lista minhas anotações")[0]
    assert "xadrez" not in texto and GRAFOS not in texto
    assert ARVORES in texto and "corrigido a seu pedido" in texto


def test_limite_da_lista_avisa_o_que_ficou_de_fora(tmp_path):
    a = athena(tmp_path)
    arm = a._armazem()
    for i in range(nucleo.LIMITE_LISTA_MEMORIA + 2):
        assert arm.gravar_fato(f"estou estudando assunto{i} sintetico", origem="anota x", turno="a1").confirmado
    texto, desfechos, _ = falar(a, "lista minhas anotações")
    assert texto.count("•") == nucleo.LIMITE_LISTA_MEMORIA and "e mais 2" in texto
    assert texto.startswith(f"Tenho {nucleo.LIMITE_LISTA_MEMORIA + 2} anotações suas")
    assert desfechos[0]["desfecho"] == "confirmado"


def test_memoria_desligada_nao_abre_o_banco(tmp_path):
    a = athena(tmp_path, captura=False)
    texto, _, chamou_modelo = falar(a, "lista minhas anotações")
    assert texto == nucleo.RESPOSTA_CONSULTA_DESLIGADA and fatos(tmp_path) is None and not chamou_modelo


# ═════════ núcleo: Explain ═════════
def test_explicar_exato_aproximado_e_correcao(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    assert falar(a, f"por que você anotou que {GRAFOS}?")[0].startswith("Você me pediu para anotar isso em")
    assert falar(a, "explica a origem da anotação: estou estudando grafo")[0] == nucleo.RESPOSTA_EXPLICAR_AUSENTE
    falar(a, f"troca que {GRAFOS} por {ARVORES}")
    assert "correção" in falar(a, f"qual a origem da anotação de que {ARVORES}?")[0]
    assert falar(a, f"por que você anotou que {GRAFOS}?")[0] == nucleo.RESPOSTA_EXPLICAR_AUSENTE
    assert GRAFOS not in str(a.memoria.mensagens()) and ARVORES not in str(a.memoria.mensagens())


# ═════════ ordem com esquecimento concorrente ═════════
def test_esquecido_por_outra_conexao_antes_nao_aparece(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    outro = pe.Armazem(tmp_path / "memoria", REG)
    assert outro.esquecer_fato(GRAFOS).confirmado
    assert falar(a, "lista minhas anotações")[0] == nucleo.RESPOSTA_LISTA_VAZIA


def test_esquecimento_durante_a_publicacao_espera_a_mensagem_inteira(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    outro = pe.Armazem(tmp_path / "memoria", REG)
    gen = a.responder("lista minhas anotações")
    publicados = [next(gen)]                       # 1ª parte publicada; a transação segue aberta
    resultado, feito = [], threading.Event()

    def esquecer():
        resultado.append(outro.esquecer_fato(GRAFOS).confirmado)
        feito.set()
    threading.Thread(target=esquecer, daemon=True).start()
    assert not feito.wait(0.3)                     # o esquecimento espera a publicação terminar
    publicados += list(gen)
    assert feito.wait(5) and resultado == [True]
    assert any(GRAFOS in str(e.dado) for e in publicados if e.tipo == "texto")
    assert falar(a, "lista minhas anotações")[0] == nucleo.RESPOSTA_LISTA_VAZIA


def test_publicacao_abandonada_solta_trava_e_transacao(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    gen = a.responder("lista minhas anotações")
    next(gen)
    gen.close()                                    # cliente sumiu no meio da publicação
    assert not a._arm.db.in_transaction and a._trava_memoria.acquire(timeout=1)
    a._trava_memoria.release()
    outro = pe.Armazem(tmp_path / "memoria", REG)
    assert outro.esquecer_fato(GRAFOS).confirmado


def test_valores_listados_nao_chegam_ao_modelo_depois(tmp_path):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    falar(a, "lista minhas anotações")
    falar(a, "me conta uma piada")
    assert not any(GRAFOS in (c or "") for c in a.cerebro.pedidos[-1])


# ═════════ revisão do Codex (F03.4) ═════════
@pytest.mark.parametrize("texto", [f"explica a origem da anotação: {GRAFOS}\nEsse trecho é privado.",
                                   "explica a origem da anotação", f"por que você anotou\n{GRAFOS}"])
def test_explain_malformado_fica_local_e_o_alvo_nao_vai_ao_modelo(tmp_path, texto):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    resposta, desfechos, chamou_modelo = falar(a, texto)
    assert not chamou_modelo and desfechos and GRAFOS not in str(a.memoria.mensagens())
    assert "privado" not in str(a.memoria.mensagens())


def test_interrupcao_no_meio_da_consulta_nao_deixa_transacao_aberta(tmp_path, monkeypatch):
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")

    def interrompe(*x, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(pv, "sanitizar_saida", interrompe)
    with pytest.raises(KeyboardInterrupt):
        list(a.responder("lista minhas anotações"))
    assert not a._arm.db.in_transaction and a._trava_memoria.acquire(timeout=1)
    a._trava_memoria.release()
    monkeypatch.undo()
    outro = pe.Armazem(tmp_path / "memoria", REG)
    assert outro.esquecer_fato(GRAFOS).confirmado


@pytest.mark.parametrize("metodo", ["ler_memoria", "admitir_entrega"])
def test_interrupcao_entre_begin_e_a_atribuicao_nao_deixa_transacao(tmp_path, monkeypatch, metodo):
    """Revisão Codex r2: o objeto que libera nunca chega ao chamador (interrupção logo depois do BEGIN)."""
    a = athena(tmp_path)
    falar(a, f"anota que {GRAFOS}")
    original = getattr(pe.Armazem, metodo)

    def abre_e_interrompe(self, *x, **k):
        original(self, *x, **k)          # BEGIN IMMEDIATE aberto e o objeto descartado
        raise KeyboardInterrupt
    monkeypatch.setattr(pe.Armazem, metodo, abre_e_interrompe)
    texto = "lista minhas anotações" if metodo == "ler_memoria" else "bora falar de grafos"
    with pytest.raises(KeyboardInterrupt):
        list(a.responder(texto))
    assert not a._arm.db.in_transaction and a._trava_memoria.acquire(timeout=1)
    a._trava_memoria.release()
