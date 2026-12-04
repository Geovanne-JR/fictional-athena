"""Achados menores da auditoria do Bob (F02, 03/12/2026, decisão 010), cada um com o defeito reproduzido."""
import time
from contextlib import contextmanager

from athena import ferramentas as fer
from athena import privacidade as pv
from athena import rede
from athena.resultado import Desfecho, FontesDoTurno

from test_transporte_restrito import _certificados, _efeitos, buscar, mundo, servidor  # noqa: F401 — fixtures
from test_piloto_pesquisa import Transporte, ctx_piloto


# ── 1. o teto de bytes é conferido ANTES de acumular ──
class _Resp:
    status_code = 200
    headers = {"content-type": "text/html"}
    num_bytes_downloaded = 0

    def iter_bytes(self):
        yield from [b"a" * 600] * 3


class _Cliente:
    @contextmanager
    def stream(self, *a, **k):
        yield _Resp()


class _End:
    host = "html.duckduckgo.com"


def test_teto_de_bytes_nunca_e_ultrapassado(monkeypatch):
    monkeypatch.setattr(fer, "MAX_BYTES_DECODIFICADOS", 1000)
    corpo = bytearray()
    falha = fer._requisitar(_Cliente(), "https://127.0.0.1/html/", _End(), "x", corpo, time.monotonic() + 30)
    assert falha is not None and falha.motivo == "resposta_grande_demais"
    assert len(corpo) <= 1000            # antes: 1200 (o pedaço entrava e só depois era conferido)


# ── 2. prazo estourado conta DENTRO da tentativa: efeito "falhou", não "concluído" ──
def test_prazo_estourado_registra_o_efeito_como_falho(mundo, servidor, monkeypatch):  # noqa: F811
    servidor(responder=lambda req: (200, {"Content-Type": "text/html"}, [b"<html></html>"], 0))
    monkeypatch.setattr(fer, "_requisitar", lambda *a: None)    # a requisição "terminou" sem falha...
    monkeypatch.setattr(fer, "PRAZO_BUSCA_S", -1.0)               # ...mas depois do prazo
    r, _ = buscar(mundo)
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "prazo_excedido"
    assert ("busca", "falhou") in _efeitos(r) and ("busca", "concluido") not in _efeitos(r)


# ── 3. motivo da recusa não depende de ler `ativa` fora da trava ──
def test_teto_atingido_e_turno_encerrado_depois_continua_teto():
    ctx = ctx_piloto(transporte=Transporte(), max_operacoes=1).para_operacao()
    assert ctx.vigencia.iniciar_tentativa(1)
    ctx.vigencia.terminar_tentativa()
    ctx.vigencia.encerrar()               # o turno acaba DEPOIS de o teto ter sido atingido
    try:
        with rede._admitir(ctx, "busca"):
            raise AssertionError("não devia admitir")
    except rede.ErroPortao as exc:
        assert exc.motivo == "limite_de_operacoes"


def test_turno_encerrado_sem_teto_atingido_continua_encerrado():
    ctx = ctx_piloto(transporte=Transporte(), max_operacoes=4).para_operacao()
    ctx.vigencia.encerrar()
    try:
        with rede._admitir(ctx, "busca"):
            raise AssertionError("não devia admitir")
    except rede.ErroPortao as exc:
        assert exc.motivo != "limite_de_operacoes"


# ── 4. sufixo público não vira "site" de uma fonte ──
def test_sufixo_publico_nao_e_dominio_pai_de_fonte():
    fontes = FontesDoTurno()
    fontes.registrar(fer.executar("buscar_web", {"consulta": "x"}, ctx_piloto(transporte=Transporte(
        [{"title": "Notícia", "href": "https://g1.globo.com.br/a", "body": "b"}]))))
    assert fontes.problemas("Segundo o com.br, choveu.") == ("fonte",)
    assert fontes.problemas("Segundo o globo.com.br, choveu.") == ()   # domínio-pai real continua valendo
