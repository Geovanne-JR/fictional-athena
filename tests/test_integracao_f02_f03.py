"""Integração experimental (fenix/integracao): v04.2 + piloto de pesquisa (F02) + memória explícita (F03.1–3).
Testa a INTERAÇÃO entre as capacidades; cada módulo já tem a sua suíte. Dados sintéticos, transporte simulado,
nenhuma rede (o `bloqueio_rede` da suíte isolada barra qualquer tentativa)."""
import dataclasses
import json

from athena import config as cfgmod
from athena.cerebro import Evento
from athena.memoria import MemoriaCurta

from test_piloto_pesquisa import RAIZ, Transporte, _chamar, _contexto_enviado, _texto, athena_piloto

FATO = "gosto de xadrez"


def athena(tmp_path, transporte, roteiros=(), recuperacao=True):
    a = athena_piloto(tmp_path, transporte, roteiros=roteiros)
    a.cfg = dataclasses.replace(a.cfg, memoria_captura=True, memoria_recuperacao=recuperacao)
    return a


def desfechos(eventos):
    return [e.dado for e in eventos if e.tipo == "desfecho"]


# ── gates: configuração nunca contorna o portão ──
def test_config_da_integracao_nao_liga_rede_nem_memoria():
    cfg = cfgmod.carregar(RAIZ / "config" / "athena_lab_web.toml")
    assert cfg.personalidade == "v042" and cfg.ferramentas_ativas is False and cfg.rede_real is False
    assert cfg.memoria_captura is False and cfg.memoria_recuperacao is False


def test_toml_pedindo_recuperacao_liga_so_com_true(tmp_path):
    base = (RAIZ / "config" / "athena_lab_web.toml").read_text(encoding="utf-8")
    toml = tmp_path / "c.toml"
    toml.write_text(base.replace("[memoria]", "[memoria]\ncaptura = true\nrecuperacao = true", 1), encoding="utf-8")
    cfg = cfgmod.carregar(toml)
    assert cfg.memoria_captura is True and cfg.memoria_recuperacao is True    # F03.2 ratificada (04/12)
    assert cfg.rede_real is False and cfg.ferramentas_ativas is False         # ...sem tocar nos gates da rede


# ── captura com o piloto ligado ──
def test_anotar_com_pesquisa_ligada_nao_busca_nem_chama_o_modelo(tmp_path):
    t = Transporte()
    a = athena(tmp_path, t)
    ev = list(a.responder(f"anota que {FATO}"))
    assert _texto(ev) == "Anotado." and t.consultas == [] and a.cerebro.enviadas == []
    assert not [e for e in ev if e.tipo == "ferramenta"]


# ── recuperação × pesquisa ──
def test_turno_com_fato_nao_busca_mesmo_pedindo_atualidade(tmp_path):
    t = Transporte()
    a = athena(tmp_path, t)
    list(a.responder(f"anota que {FATO}"))
    ev = list(a.responder("qual o placar do último jogo de xadrez?"))
    assert FATO in _contexto_enviado(a)                       # o fato foi entregue...
    assert a.cerebro.ferramentas_vistas[-1] is None           # ...num turno sem ferramenta
    assert t.consultas == [] and not [d for d in desfechos(ev) if d["nome"] == "buscar_web"]


def test_chamada_do_modelo_com_o_fato_e_descartada_no_piloto(tmp_path):
    t = Transporte()
    a = athena(tmp_path, t, roteiros=[_chamar("buscar_web", consulta=FATO), [Evento("texto", "Ok.")]])
    list(a.responder(f"anota que {FATO}"))
    ev = list(a.responder("bora jogar xadrez"))
    assert t.consultas == [] and not [e for e in ev if e.tipo == "ferramenta"]
    assert all(not m.get("tool_calls") for m in a.memoria.mensagens())


def test_sem_fato_relevante_a_pesquisa_segue_com_fontes(tmp_path):
    t = Transporte()
    a = athena(tmp_path, t, roteiros=[[Evento("texto", "Foi 2 a 1 [1].")]])
    list(a.responder("anota que estou estudando grafos"))
    ev = list(a.responder("qual o placar do jogo de ontem?"))
    assert t.consultas and "estudando grafos" not in t.consultas[0][0]       # o fato não vira consulta
    assert "Fontes" in _texto(ev) and "esporte.exemplo.com.br" in _texto(ev)
    assert "grafos" not in _contexto_enviado(a)                             # irrelevante: abstém


def test_fatos_entram_como_dado_junto_da_diretiva_v042(tmp_path):
    a = athena(tmp_path, Transporte())
    list(a.responder(f"anota que {FATO}"))
    list(a.responder("bora jogar xadrez"))
    contexto = _contexto_enviado(a)
    inicio = contexto.index("[{")
    bloco = json.loads(contexto[inicio:contexto.index("}]", inicio) + 2])
    assert bloco[0]["autor"] == "usuario" and bloco[0]["fato"] == FATO
    assert contexto.rstrip().endswith("bora jogar xadrez")                # a fala dele continua por último


# ── manutenção no meio de uma sessão de pesquisa ──
def test_esquecer_redige_derivada_e_devolve_a_pesquisa(tmp_path):
    t = Transporte()
    a = athena(tmp_path, t, roteiros=[[Evento("texto", "Você curte tabuleiro com rei e dama.")],
                                      [Evento("texto", "Oi.")], [Evento("texto", "Foi 2 a 1 [1].")]])
    list(a.responder(f"anota que {FATO}"))
    list(a.responder("bora jogar xadrez"))
    assert _texto(list(a.responder(f"esquece que {FATO}"))) == "Esqueci essa anotação."
    list(a.responder("e aí, tudo bem?"))                     # este turno ainda revalida e redige a derivada
    enviado = " ".join(str(m.get("content")) for m in a.cerebro.enviadas[-1])
    assert "tabuleiro" not in enviado and MemoriaCurta.REDIGIDA in enviado and FATO not in enviado
    ev = list(a.responder("qual o placar do jogo de ontem?"))
    assert t.consultas and "Fontes" in _texto(ev)            # sem fato em jogo: a pesquisa volta


def test_corrigir_troca_o_fato_entregue(tmp_path):
    a = athena(tmp_path, Transporte())
    list(a.responder(f"anota que {FATO}"))
    assert _texto(list(a.responder(f"troca que {FATO} por gosto de damas"))) == "Corrigido."
    list(a.responder("bora jogar damas ou xadrez"))
    contexto = _contexto_enviado(a)
    assert "gosto de damas" in contexto and FATO not in contexto


# ── revisão do Codex da integração ──
def test_derivada_de_fato_nao_vira_origem_conhecida_de_fonte(tmp_path):
    a = athena(tmp_path, Transporte(), roteiros=[[Evento("texto", "O domínio é clube-xadrez.com.br.")],
                                                 [Evento("texto", "Segundo clube-xadrez.com.br, o evento foi cancelado.")]])
    list(a.responder(f"anota que {FATO}"))
    list(a.responder("bora jogar xadrez"))                    # resposta derivada cita um domínio (sem atribuição)
    ev = list(a.responder("e o evento de sábado?"))
    assert "Segundo clube-xadrez.com.br" not in _texto(ev)   # a atribuição não ganha origem pela derivada
    assert any("fonte" in e.dado for e in ev if e.tipo == "aviso")


def test_captura_nao_aceita_dominio_nem_link():
    """Premissa da rejeição do 2º achado do Codex: nenhum fato anotado traz domínio/link, então nenhum link
    da resposta pode ter vindo SÓ do bloco de fatos. Se a gramática um dia aceitar links, rever FontesDoTurno."""
    from athena import privacidade as pv
    import sinteticos as s
    reg = s.registro()
    for t in ("anota que meu projeto é o site clube-xadrez.com.br", "anota que gosto de https://exemplo.com.br",
              "anota que meu projeto fica em exemplo.org"):
        d = pv.decidir_captura(t, pv.abrir_turno(t, reg))
        assert d.pedido and not d.permitido, (t, d)
