"""
Portão de rede (F01.1). Toda saída da Athena para a internet passa por aqui,
ANTES do efeito externo correspondente:

    consulta → Privacy Core → ConsultaLiberada (selada) → transporte (Tavily / DuckDuckGo)
    URL → canonicalização → Privacy Core → DNS → IP público → UrlLiberada (selada) → HTTP

Cada destino decide de novo: reserva do DuckDuckGo, consulta simplificada,
cada salto de redirecionamento e cada URL de enriquecimento. A liberação de
um não vale para o outro. Os transportes só aceitam o objeto selado
(`conteudo()` / `destino_http()`); string crua não passa.

Limites conhecidos (não prometer mais do que isto; ver docs/decisoes/propostas):
- DNS rebinding: o IP é validado aqui, mas o httpx resolve o nome de novo ao
  conectar. Um domínio com TTL 0 pode trocar de IP entre as duas resoluções.
  Fixar o IP validado na conexão fica para depois de validar ao vivo.
- O ddgs abre as próprias conexões (hosts internos da biblioteca): o portão
  controla o CONTEÚDO que vai para ele, não os hosts que ele escolhe.
- Proxy: os clientes httpx da Athena usam trust_env=False (ignoram HTTP(S)_PROXY).
  O ddgs lê DDGS_PROXY e o primp (Rust) pode ler variáveis de proxy do ambiente;
  para o DuckDuckGo o host é fixo, então isso não abre rede interna, mas a consulta
  passaria pelo proxy configurado no sistema.
- Liberação: vale só para o conteúdo, o destino e o turno vigente em que foi emitida
  (registro por identidade + impressão dos campos). Não protege contra código Python
  arbitrário com acesso ao processo; protege as interfaces normais e chamadas diretas.
- Nada aqui protege contra quem já controla o sistema (DNS, hosts, root).
- Piloto F02 (PoliticaTurno): a política limita o que o PORTÃO admite (tipo de efeito, destino,
  teto de operações). O primp (transporte do ddgs, em Rust) abre os próprios sockets, fora do
  Python: resolve o DNS sozinho, segue até 20 redirecionamentos e lê proxy do ambiente e do
  registro do Windows. Por isso o piloto NÃO usa o ddgs: usa o transporte restrito
  (`liberar_endereco_de_busca` + `tentativa_https` aqui; cliente httpx em ferramentas.py), que
  conecta ao IP validado por este portão, com o nome aprovado no Host/SNI/certificado.
"""
from __future__ import annotations

import ipaddress
import re
import socket
import threading
import weakref
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Iterator

import httpx

from . import privacidade
from .privacidade import ContextoTurno

MAX_URL = 2048
DESTINOS_BUSCA = frozenset({"tavily", "duckduckgo"})
PORTAS = {"http": 80, "https": 443}
# Controles, espaços (inclusive Unicode), barra invertida e caracteres invisíveis:
# o parser HTTP normaliza alguns deles e a URL checada deixaria de ser a URL enviada.
_PROIBIDOS = re.compile(r"[\x00-\x20\x7f\\\u0080-  ᠎ -‏ -  -⁯　﻿]")
_NOME_DNS = re.compile(r"^(?=.{1,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9-]*[a-z][a-z0-9-]*$")
_CGNAT = ipaddress.ip_network("100.64.0.0/10")  # faixa da Tailscale (Etapa 2.5)
_NAT64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
_SELO = object()


class ErroPortao(Exception):
    """Transporte chamado sem liberação válida. Não é RuntimeError de propósito: os laços de
    reserva do buscador tratam RuntimeError como "tente de novo", e isto nunca pode ser isso."""

    def __init__(self, mensagem: str = "", motivo: str = ""):
        super().__init__(mensagem)
        self.motivo = motivo  # rótulo estável (piloto F02: efeito/destino não autorizado, limite)


@dataclass(frozen=True)
class Recusa:
    motivo: str                    # rótulo estável (nunca o valor)
    removidos: tuple[str, ...] = ()
    tipo: str = "privacidade"      # privacidade | destino | operacional (operacional = falha, não recusa)


# eq=False: identidade por objeto. Uma cópia (copy, dataclasses.replace) é outro objeto
# e não está no registro de emitidas; um campo alterado não bate com a impressão.
@dataclass(frozen=True, eq=False)
class ConsultaLiberada:
    texto: str = field(repr=False)
    destino: str
    turno: str
    removidos: tuple[str, ...] = ()
    ctx: ContextoTurno | None = field(default=None, repr=False)
    selo: object = field(default=None, repr=False)

    def __post_init__(self):
        if self.selo is not _SELO:
            raise ErroPortao("consulta sem liberação do portão")


@dataclass(frozen=True, eq=False)
class UrlLiberada:
    url: str = field(repr=False)   # canônica: exatamente o que o transporte recebe
    host: str = field(repr=False)
    enderecos: tuple[str, ...] = field(repr=False)
    turno: str = ""
    origem: str = "pedido"
    ctx: ContextoTurno | None = field(default=None, repr=False)
    selo: object = field(default=None, repr=False)

    def __post_init__(self):
        if self.selo is not _SELO:
            raise ErroPortao("URL sem liberação do portão")


# Piloto F02: destino HTTPS da busca, fixado no código (método, host, porta e caminho). Nada vem do
# modelo, da config ou do resultado.
DESTINOS_HTTPS = {"duckduckgo": ("html.duckduckgo.com", 443, "/html/")}


@dataclass(frozen=True, eq=False)
class EnderecoBusca:
    """Destino da busca já resolvido e validado pelo portão (piloto F02). O transporte conecta ao
    `ip` escolhido aqui, sem nova resolução, e apresenta `host` no Host, no SNI e na validação do
    certificado. Vale só para a consulta, o turno e o contexto em que foi emitido."""
    host: str
    porta: int
    caminho: str
    ip: str = field(repr=False)
    enderecos: tuple[str, ...] = field(repr=False)
    consulta: ConsultaLiberada | None = field(default=None, repr=False)
    turno: str = ""
    ctx: ContextoTurno | None = field(default=None, repr=False)
    selo: object = field(default=None, repr=False)

    def __post_init__(self):
        if self.selo is not _SELO:
            raise ErroPortao("endereço sem liberação do portão")


_EMITIDAS: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()
_TRAVA_EMITIDAS = threading.Lock()


def _impressao(lib: ConsultaLiberada | UrlLiberada | EnderecoBusca) -> tuple:
    if isinstance(lib, ConsultaLiberada):
        return ("consulta", lib.texto, lib.destino, lib.turno, id(lib.ctx))
    if isinstance(lib, EnderecoBusca):
        return ("endereco", lib.host, lib.porta, lib.caminho, lib.ip, lib.enderecos, id(lib.consulta), lib.turno,
                id(lib.ctx))
    return ("url", lib.url, lib.host, lib.enderecos, lib.turno, id(lib.ctx))


def _emitir(lib):
    with _TRAVA_EMITIDAS:
        _EMITIDAS[lib] = _impressao(lib)
    return lib


def _consumir(lib: object, tipo: type, ctx: object):
    """Liberação só serve se foi emitida aqui, não mudou, é do turno que está usando e o
    turno ainda está vigente."""
    if not isinstance(lib, tipo) or lib.selo is not _SELO:
        raise ErroPortao(f"transporte chamado sem {tipo.__name__}")
    with _TRAVA_EMITIDAS:
        registrada = _EMITIDAS.get(lib)
    if registrada is None or registrada != _impressao(lib):
        raise ErroPortao("liberação copiada ou alterada")
    if not isinstance(ctx, ContextoTurno) or ctx is not lib.ctx or ctx.id != lib.turno:
        raise ErroPortao("liberação de outro turno")
    if not ctx.vigente:
        raise ErroPortao("liberação de turno encerrado")
    return lib


def conteudo(lib: object, ctx: object) -> str:
    """A consulta liberada (para montar o resultado). Para ENVIAR, use `tentativa()`."""
    return _consumir(lib, ConsultaLiberada, ctx).texto


def destino_http(lib: object, ctx: object) -> str:
    """A URL liberada (para inspeção). Para ENVIAR, use `tentativa()`."""
    return _consumir(lib, UrlLiberada, ctx).url


@contextmanager
def _admitir(ctx: object, tipo: str) -> Iterator[None]:
    """ÚNICA porta de efeito externo (F01.1 r4): consulta DNS, chamada de busca, requisição HTTP.
    O efeito só começa se a vigência admitir sob a trava de `encerrar()`; depois que o turno
    acaba, nada novo começa. Cada efeito admitido entra no diário da operação, que o executor
    anexa ao resultado em qualquer caminho de retorno. O que já começou não é cancelado."""
    if not isinstance(ctx, ContextoTurno) or not ctx.valido:
        raise ErroPortao("efeito externo sem turno vigente")
    if ctx.efeitos is None:  # r5: sem diário de operação não há efeito (nada sai sem ser contado)
        raise ErroPortao("efeito externo fora de uma operação com diário")
    politica = ctx.politica
    if politica is not None and not politica.permite_efeito(tipo):  # piloto: só o tipo liberado na config
        raise ErroPortao("tipo de efeito não liberado", motivo="efeito_nao_autorizado")
    limite = politica.max_operacoes if politica is not None else None
    # sem teto, a chamada fica igual à da fundação
    if not (ctx.vigencia.iniciar_tentativa(limite) if limite is not None else ctx.vigencia.iniciar_tentativa()):
        # Bob F02 (menor): o motivo vem do contador, que só cresce (quem bateu no teto continua nele);
        # ler `ativa` aqui fora da trava podia trocar "teto" por "turno encerrado" se o turno acabasse no meio.
        if limite is not None and ctx.vigencia.tentativas >= limite:
            raise ErroPortao("limite de operações do turno", motivo="limite_de_operacoes")
        raise ErroPortao("efeito externo sem turno vigente")
    item = ctx.efeitos.iniciar(tipo)
    ok = False
    try:
        yield
        ok = True
    finally:
        ctx.efeitos.terminar(item, ok)
        ctx.vigencia.terminar_tentativa()


@contextmanager
def tentativa(lib: object, ctx: object) -> Iterator[str]:
    """Antes de CADA envio (cada nova tentativa do DuckDuckGo, cada período da Tavily, cada salto
    HTTP, cada leitura de enriquecimento): revalida a liberação e passa pela admissão única."""
    tipo = ConsultaLiberada if isinstance(lib, ConsultaLiberada) else UrlLiberada
    _consumir(lib, tipo, ctx)
    politica = ctx.politica
    if politica is not None and tipo is ConsultaLiberada and lib.destino not in politica.destinos:
        raise ErroPortao("destino de busca não liberado", motivo="destino_nao_autorizado")
    with _admitir(ctx, "busca" if tipo is ConsultaLiberada else "http"):
        yield lib.texto if tipo is ConsultaLiberada else lib.url


@contextmanager
def tentativa_https(endereco: object, ctx: object) -> Iterator[tuple[EnderecoBusca, str]]:
    """Antes da requisição HTTPS do piloto: revalida o endereço E a consulta a que ele pertence e
    admite UM efeito "busca" (a requisição). Devolve o endereço e o texto liberado da consulta."""
    end = _consumir(endereco, EnderecoBusca, ctx)
    consulta = _consumir(end.consulta, ConsultaLiberada, ctx)
    politica = ctx.politica
    if politica is None or consulta.destino not in politica.destinos or DESTINOS_HTTPS.get(consulta.destino) != (
            end.host, end.porta, end.caminho):
        raise ErroPortao("destino de busca não liberado", motivo="destino_nao_autorizado")
    with _admitir(ctx, "busca"):
        yield end, consulta.texto


_PROXY_EXTRA = ("DDGS_PROXY", "PRIMP_PROXY")


def proxies_do_ambiente() -> tuple[str, ...]:
    """Esquemas com proxy configurado (variáveis de ambiente e, no Windows, o registro), sem o valor.
    O primp os usaria por conta própria; o piloto fecha se houver algum (não sabe para onde iria)."""
    import os
    import urllib.request
    try:
        achados = set(urllib.request.getproxies())
    except Exception:  # noqa: BLE001 — não deu para saber: trata como se houvesse
        return ("indeterminado",)
    achados |= {nome.lower() for nome in _PROXY_EXTRA if os.environ.get(nome)}
    return tuple(sorted(achados - {"no"}))


# ─────────────────────────────────────────────────────────────
#  Consulta
# ─────────────────────────────────────────────────────────────
def liberar_consulta(consulta: object, ctx: object, destino: str) -> ConsultaLiberada | Recusa:
    if destino not in DESTINOS_BUSCA:
        return Recusa("destino_desconhecido", tipo="destino")
    politica = ctx.politica if isinstance(ctx, ContextoTurno) else None
    if politica is not None:  # piloto: destino e tamanho decididos pela config, antes do Privacy Core
        if destino not in politica.destinos or not politica.permite_efeito("busca"):
            return Recusa("destino_nao_autorizado", tipo="destino")
        if isinstance(consulta, str) and len(consulta) > politica.max_consulta:
            return Recusa("consulta_grande_demais", tipo="destino")  # tamanho da config, não privacidade
    decisao = privacidade.decidir_consulta(consulta, ctx)
    if not decisao.permitido:
        return Recusa(decisao.motivo, decisao.removidos)
    return _emitir(ConsultaLiberada(decisao.conteudo, destino, ctx.id, decisao.removidos, ctx=ctx, selo=_SELO))


# ─────────────────────────────────────────────────────────────
#  URL
# ─────────────────────────────────────────────────────────────
def _host_aceitavel(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
        return str(ip) == host  # só a forma canônica ("127.1" e afins não)
    except ValueError:
        pass
    # Nome DNS com letra no último rótulo: "2130706433" e "0x7f.1" (IPv4 disfarçado) não.
    return bool(_NOME_DNS.match(host)) and not host.split(".")[-1].isdigit() \
        and not re.fullmatch(r"0x[0-9a-f]+", host.split(".")[-1])


def canonicalizar_url(url: object) -> str | None:
    """A forma que o transporte vai usar, ou None. Parser = o do próprio httpx."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL or _PROIBIDOS.search(url):
        return None
    try:
        u = httpx.URL(url)
        host = u.raw_host.decode("ascii").lower().rstrip(".")
    except (httpx.InvalidURL, ValueError, TypeError, UnicodeError):
        return None
    if u.scheme not in PORTAS or u.userinfo or u.port not in (None, PORTAS[u.scheme]) or not host:
        return None
    if not _host_aceitavel(host):
        return None
    try:
        return str(u.copy_with(host=host, fragment=None))
    except (httpx.InvalidURL, ValueError, TypeError):
        return None


def ip_publico(endereco: str) -> bool:
    try:
        ip = ipaddress.ip_address(endereco.split("%")[0])
    except ValueError:
        return False
    if ip.version == 6:
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif ip.sixtofour:
            ip = ip.sixtofour
        elif any(ip in rede for rede in _NAT64):
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)  # IPv4 embutido no prefixo NAT64
    return ip.is_global and not ip.is_multicast and ip not in _CGNAT


def resolver(host: str, porta: int, ctx: ContextoTurno) -> tuple[str, ...]:
    """Consulta DNS. A admissão está AQUI, na fronteira que resolve (F01.1 r5): chamada direta
    sem contexto de operação vigente não chega ao socket. Com política (piloto F02), só os hosts
    que ela lista são resolvidos: nada de DNS para nome arbitrário."""
    politica = ctx.politica if isinstance(ctx, ContextoTurno) else None
    if politica is not None and host not in politica.hosts_dns:
        raise ErroPortao("host não liberado para DNS", motivo="host_nao_autorizado")
    with _admitir(ctx, "dns"):
        infos = socket.getaddrinfo(host, porta, proto=socket.IPPROTO_TCP)
    return tuple(sorted({info[4][0] for info in infos}))


def liberar_url(url: object, ctx: object, origem: str = "pedido") -> UrlLiberada | Recusa:
    """Ordem importa: privacidade ANTES do DNS (o nome já vaza na consulta DNS)."""
    politica = ctx.politica if isinstance(ctx, ContextoTurno) else None
    if politica is not None and not politica.permite_efeito("http"):  # piloto: leitura de página desligada
        return Recusa("leitura_nao_autorizada", tipo="destino")  # antes do Privacy Core e do DNS
    canonica = canonicalizar_url(url)
    if canonica is None:
        return Recusa("url_invalida", tipo="destino")
    pedida = (origem == "pedido" and isinstance(ctx, ContextoTurno)
              and any(canonicalizar_url(u) == canonica for u in ctx.urls_pedidas()))
    decisao = privacidade.decidir_url(canonica, ctx, pedida=pedida)
    if not decisao.permitido:
        return Recusa(decisao.motivo, decisao.removidos)
    u = httpx.URL(canonica)
    host = u.raw_host.decode("ascii")
    try:
        ipaddress.ip_address(host)
        enderecos: tuple[str, ...] = (host,)  # IP literal: vale ele mesmo, sem DNS
    except ValueError:
        try:
            enderecos = resolver(host, u.port or PORTAS[u.scheme], ctx)  # admissão dentro do resolver
        except ErroPortao:
            # o turno acabou entre a decisão e a resolução, ou não há operação com diário
            return Recusa("turno_encerrado" if not ctx.vigente else "sem_operacao")
        except (OSError, UnicodeError, ValueError):
            return Recusa("dns_falhou", tipo="operacional")  # falha, não recusa de privacidade
    if not enderecos:
        return Recusa("dns_falhou", tipo="operacional")
    if not all(ip_publico(e) for e in enderecos):
        return Recusa("destino_interno", tipo="destino")
    return _emitir(UrlLiberada(canonica, host, enderecos, ctx.id, origem, ctx=ctx, selo=_SELO))


def liberar_endereco_de_busca(lib: object, ctx: object) -> EnderecoBusca | Recusa:
    """Piloto F02: resolve o host FIXO do destino da consulta liberada e escolhe o IP a que o transporte
    vai conectar. Resposta DNS vazia, inválida, interna ou MISTA (algum endereço não público) fecha a
    operação: não se escolhe "o IP bom" de uma resposta suspeita. A resolução é um efeito admitido
    (conta no teto) e nada é resolvido de novo depois daqui."""
    consulta = _consumir(lib, ConsultaLiberada, ctx)  # ErroPortao sobe: sem liberação não há DNS
    politica = ctx.politica
    if politica is None or consulta.destino not in politica.destinos or consulta.destino not in DESTINOS_HTTPS:
        return Recusa("destino_nao_autorizado", tipo="destino")
    host, porta, caminho = DESTINOS_HTTPS[consulta.destino]
    try:
        enderecos = resolver(host, porta, ctx)  # admissão "dns" e lista de hosts da política lá dentro
    except (OSError, UnicodeError, ValueError):
        return Recusa("dns_falhou", tipo="operacional")
    if not enderecos:
        return Recusa("dns_falhou", tipo="operacional")
    for endereco in enderecos:
        if "%" in endereco:  # endereço com escopo de interface é sempre local
            return Recusa("destino_interno", tipo="destino")
        try:
            ipaddress.ip_address(endereco)
        except ValueError:
            return Recusa("dns_invalido", tipo="destino")
        if not ip_publico(endereco):
            return Recusa("destino_interno", tipo="destino")
    ip = sorted(enderecos, key=lambda e: (":" in e, e))[0]  # IPv4 primeiro; determinístico
    return _emitir(EnderecoBusca(host, porta, caminho, ip, enderecos, consulta, ctx.id, ctx=ctx, selo=_SELO))
