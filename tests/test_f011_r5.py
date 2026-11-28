"""F01.1 r5 — encerramento técnico: os três bloqueadores do último parecer, como invariantes."""
import json

import pytest

from athena import ferramentas as fer
from athena import privacidade as pv, rede
from athena.cerebro import ChamadaFerramenta, Evento
from athena.resultado import Desfecho

import sinteticos as s
from test_portao_rede import net  # noqa: F401
from test_resultado import _falar, athena  # noqa: F401

REG = s.registro()
_BUSCAR_REAL = fer._buscar  # a fixture do núcleo troca o transporte por um falso sem admissão


def _turno(pedido="oi"):
    return pv.abrir_turno(pedido, REG)


# ═════════ 1. Admissão DNS na própria fronteira ═════════
@pytest.mark.parametrize("chamada", [
    lambda: rede.resolver("ge.globo.com", 443),                           # sem contexto
    lambda: rede.resolver("ge.globo.com", 443, None),
    lambda: rede.resolver("ge.globo.com", 443, _turno()),                 # turno sem operação/diário
    lambda: rede.resolver("ge.globo.com", 443, pv.contexto_fechado("x").para_operacao()),
    lambda: rede.resolver("ge.globo.com", 443, (lambda c: (c.encerrar(), c)[1])(_turno().para_operacao())),
])
def test_resolver_direto_nao_chega_ao_dns_sem_operacao_vigente(net, chamada):
    with pytest.raises((rede.ErroPortao, TypeError)):
        chamada()
    assert net.dns == []


def test_resolver_com_operacao_vigente_resolve_e_registra(net):
    op = _turno().para_operacao()
    assert rede.resolver("ge.globo.com", 443, op)
    assert net.dns == ["ge.globo.com"] and [e["tipo"] for e in op.efeitos.lista()] == ["dns"]


def test_liberar_url_com_contexto_de_turno_nao_resolve(net):
    r = rede.liberar_url("https://ge.globo.com/x", _turno())
    assert isinstance(r, rede.Recusa) and r.motivo == "sem_operacao" and net.dns == []


# ═════════ 2. Exclusão de parte recusa o identificador composto ═════════
@pytest.mark.parametrize("pedido,consulta,proibidos", [
    ("pesquisa Fulano Silva, sem a palavra Fulano", "Fulano Silva placar", ["Fulano", "Silva"]),   # caso do parecer
    ("pesquisa Fulano Silva Souza, exceto Souza", "Fulano Silva Souza placar", ["Souza"]),
    ("pesquisa Fulano Silva. Mas não o Fulano.", "Fulano Silva placar", ["Fulano"]),
    ("pesquisa fufu e o placar, sem Fufu", "fufu@exemplo.com placar", ["fufu"]),                  # apelido dentro de e-mail
    ("pesquisa Fulaninho, sem Fulano", "Fulano Silva placar", ["Fulano"]),
])
def test_parte_excluida_recusa_o_composto(pedido, consulta, proibidos):
    d = pv.decidir_consulta(consulta, _turno(pedido))
    saida = d.conteudo if d.permitido else ""
    assert not any(p.lower() in saida.lower() for p in proibidos) and "placar" in saida


def test_exclusao_do_composto_alcanca_as_partes():
    d = pv.decidir_consulta("Fulano placar", _turno("pesquisa Fulano e o placar, sem Fulano Silva"))
    assert d.conteudo == "placar"


@pytest.mark.parametrize("pedido,consulta", [
    ("pesquisa Fulano Silva, sem Beltrano", "Fulano Silva"),
    ("pesquisa Fulano Silva", "Fulano Silva"),
    ("pesquisa Fulano Silva Souza", "Fulano Silva Souza"),
])
def test_composto_sem_exclusao_continua_autorizado(pedido, consulta):
    assert pv.decidir_consulta(consulta, _turno(pedido)).conteudo == consulta


def test_composto_excluido_nao_chega_ao_buscador(net):
    fer.executar("buscar_web", {"consulta": "Fulano Silva placar"}, _turno("pesquisa Fulano Silva, sem a palavra Fulano"))
    assert net.ddg and all("Fulano" not in q and "Silva" not in q for q in net.ddg)


# ═════════ 3. Cada efeito iniciado contado uma única vez ═════════
def test_cache_do_turno_marca_reaproveitamento_sem_efeito_novo(athena, net, monkeypatch):
    monkeypatch.setattr(fer, "_buscar", _BUSCAR_REAL)
    athena.cerebro.roteiros = [
        [Evento("ferramentas", [ChamadaFerramenta("buscar_web", {"consulta": "placar"}),
                                ChamadaFerramenta("buscar_web", {"consulta": "placar"})])],
        [Evento("texto", "Ok.")],
    ]
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 0)
    eventos = _falar(athena, "oi")
    desfechos = [e.dado for e in eventos if e.tipo == "desfecho"]
    assert len(desfechos) == 2 and len(net.ddg) == 1
    assert desfechos[0].get("efeitos") == {"busca": 1} and "reaproveitado" not in desfechos[0]
    assert desfechos[1] == {**desfechos[1], "reaproveitado": True, "efeitos": {}, "requisicoes_feitas": 0}


def test_soma_dos_efeitos_dos_eventos_bate_com_a_rede(athena, net, monkeypatch):
    monkeypatch.setattr(fer, "_buscar", _BUSCAR_REAL)
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 2)
    athena.cerebro.roteiros = [
        [Evento("ferramentas", [ChamadaFerramenta("buscar_web", {"consulta": "placar", "tipo": "noticias"}),
                                ChamadaFerramenta("buscar_web", {"consulta": "placar", "tipo": "noticias"}),
                                ChamadaFerramenta("ler_pagina", {"url": "https://ge.globo.com/z"})])],
        [Evento("texto", "Ok.")],
    ]
    eventos = _falar(athena, "qual o placar de hoje?")      # + busca automática
    total = {}
    for e in eventos:
        if e.tipo == "desfecho":
            for tipo, n in (e.dado.get("efeitos") or {}).items():
                total[tipo] = total.get(tipo, 0) + n
    assert total == {"busca": len(net.ddg), "dns": len(net.dns), "http": len(net.http)}


@pytest.mark.parametrize("chamada", [
    lambda c: fer._buscar(rede.liberar_consulta("placar", c, "duckduckgo"), "geral", c),
    lambda c: fer._buscar_tavily(rede.liberar_consulta("placar", c, "tavily"), "geral", c),
    lambda c: fer._ler_texto("https://ge.globo.com/x", c),
    lambda c: fer.buscar_web("placar", ctx=c),
    lambda c: fer.ler_pagina("https://ge.globo.com/x", ctx=c),
])
def test_chamada_direta_com_turno_sem_diario_nao_faz_efeito(net, monkeypatch, chamada):
    monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    try:
        r = chamada(_turno())
    except rede.ErroPortao:
        r = None
    assert net.tudo() == "", "efeito externo sem diário de operação"
    if isinstance(r, dict):
        assert "erro" in r


def test_executar_sempre_cria_o_diario_e_conta_uma_vez(net):
    turno = _turno()
    r1 = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, turno)
    r2 = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, turno)
    assert len(r1.efeitos) + len(r2.efeitos) == len(net.dns) + len(net.http) == 4
    assert json.dumps(r1.evento())  # serializável, só metadados
