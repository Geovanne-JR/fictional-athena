"""Servidor da Athena (Etapa 2.5a): a mesma Athena do terminal, pelo navegador.

O núcleo não muda: este módulo só repassa os Eventos de `Athena.responder()`
por WebSocket. A API (rotas /api e /ws) não depende da página: o futuro app
Kotlin usa as mesmas rotas, autenticando com `Authorization: Bearer <token>`.

Segurança (decisão 007):
- escuta só em 127.0.0.1; quem publica na rede privada é o Tailscale Serve
  (HTTPS). Nenhuma porta é aberta no roteador nem na rede local;
- só aceita os hosts exatos deste PC (bloqueia DNS rebinding);
- token do .env (ATHENA_TOKEN). O navegador troca o token por um cookie
  HttpOnly + SameSite=Strict; o token nunca vai na URL;
- WebSocket: autenticação e Origin checados ANTES de aceitar a conexão;
- a página mostra o texto dela como texto puro (texto da web pode trazer HTML).
"""
from __future__ import annotations

import asyncio
import hmac
import json
import logging
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import traceback
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from fastapi import FastAPI, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .nucleo import Athena
from .presenca import Projecao, capacidades_de

ENDERECO = "127.0.0.1"  # fixo de propósito: nunca 0.0.0.0
COOKIE = "athena_sessao"
COOKIE_DIAS = 30
MAX_TEXTO = 4000  # caracteres por mensagem
MAX_FRAME_WS = 64 * 1024  # bytes; o padrão do uvicorn é 16 MB (achado da auditoria do Bob)
TAMANHO_MIN_TOKEN = 16
WEB = Path(__file__).parent / "web"
ARQUIVOS_WEB = {  # rota → (arquivo, tipo). Lista fechada: nada de servir pasta.
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/estilo.css": ("estilo.css", "text/css; charset=utf-8"),
    "/icone.svg": ("icone.svg", "image/svg+xml"),
    # F04.1 (experimental): HUD. Página estática; os dados só chegam pelo WebSocket autenticado.
    "/hud": ("hud.html", "text/html; charset=utf-8"),
    "/hud.js": ("hud.js", "text/javascript; charset=utf-8"),
    "/hud.css": ("hud.css", "text/css; charset=utf-8"),
    "/hud_replays.js": ("hud_replays.js", "text/javascript; charset=utf-8"),
}
ROTAS_HUD = frozenset({"/hud"})  # só aqui a CSP aceita imagens blob: (acervo escolhido pelo dono, local)

log = logging.getLogger("athena.servidor")


def mensagem_do_evento(ev) -> dict:
    """Evento do núcleo → mensagem do canal. F10 (contrato da voz): o RÓTULO `canal` (resposta/rodape/memoria/
    resposta_memoria) segue junto — sem ele a voz, que só fala canal "resposta", ficaria sempre calada. Só o rótulo:
    nenhum valor novo sai por aqui."""
    msg = {"tipo": ev.tipo, "dado": ev.dado}
    if getattr(ev, "canal", "") in CANAIS_DO_TEXTO:        # lista FECHADA (revisão Codex); outro valor não sai
        msg["canal"] = ev.canal
    return msg


CANAIS_DO_TEXTO = frozenset({"resposta", "rodape", "memoria", "resposta_memoria"})


class SessoesWeb:
    """Argos II ARG-28 (decisão do Gegê, F-ADR-018 A): sessões web INDIVIDUAIS e REVOGÁVEIS, só em RAM.
    - ID opaco de 256 bits (`secrets.token_urlsafe(32)`), nunca reemitido; reinício do servidor = tudo inválido.
    - Prazo absoluto; revogação individual (`/api/sair`) e global (`/api/sair_de_todos`).
    - Cada conexão WS fica associada a UMA sessão; revogar fecha as conexões dela (o fechamento é agendado no laço
      dono da conexão, fora da trava) e nenhuma operação nova é admitida: a admissão acontece SOB a mesma trava.
    - Não há revogação retroativa: o que já foi entregue ou já começou (efeito externo) não volta."""

    def __init__(self, relogio: Callable[[], float] = time.monotonic, validade_s: float = COOKIE_DIAS * 86400):
        self._trava = threading.Lock()
        self._expira: dict[str, float] = {}
        self._fechar: dict[str, set[Callable[[], None]]] = {}
        self.relogio, self.validade_s = relogio, validade_s

    def criar(self) -> str:
        sid = secrets.token_urlsafe(32)
        with self._trava:
            self._expira[sid] = self.relogio() + self.validade_s
            self._fechar[sid] = set()
        return sid

    def _vigente(self, sid: object) -> bool:                 # chamado SOB a trava
        expira = self._expira.get(sid) if isinstance(sid, str) else None
        if expira is not None and self.relogio() < expira:
            return True
        if expira is not None:                               # venceu: sai do registro (e as conexões fecham)
            for f in self._retirar(sid):
                f()
        return False

    def _retirar(self, sid: str) -> set[Callable[[], None]]:
        self._expira.pop(sid, None)
        return self._fechar.pop(sid, set())

    def vigente(self, sid: object) -> bool:
        with self._trava:
            return self._vigente(sid)

    def restante(self, sid: object) -> float:
        """Segundos até a expiração (0 se não vigente): o laço do WS dorme no máximo até lá (revisão Codex)."""
        with self._trava:
            return max(0.0, self._expira[sid] - self.relogio()) if self._vigente(sid) else 0.0

    def associar(self, sid: str, fechar: Callable[[], None]) -> bool:
        with self._trava:
            if not self._vigente(sid):
                return False
            self._fechar[sid].add(fechar)
            return True

    def desassociar(self, sid: str, fechar: Callable[[], None]) -> None:
        with self._trava:
            self._fechar.get(sid, set()).discard(fechar)

    def admitir(self, sid: str, operacao: Callable[[], object]) -> tuple[bool, object]:
        """A operação só começa se a sessão está vigente NESTE instante (mesma trava da revogação)."""
        with self._trava:
            if not self._vigente(sid):
                return False, None
            return True, operacao()

    def revogar(self, sid: object) -> bool:
        with self._trava:
            existia = isinstance(sid, str) and sid in self._expira
            fechar = self._retirar(sid) if existia else set()
        for f in fechar:
            f()
        return existia

    def revogar_todas(self) -> int:
        with self._trava:
            todas = [self._retirar(sid) for sid in list(self._expira)]
        for fechar in todas:
            for f in fechar:
                f()
        return len(todas)


def bearer_valido(cabecalhos, token: str) -> bool:
    auth = cabecalhos.get("authorization", "")
    return auth.startswith("Bearer ") and hmac.compare_digest(auth[7:].strip().encode(), token.encode())


def autenticado(cabecalhos, cookies, token: str, sessoes: SessoesWeb | None = None) -> bool:
    """Bearer (cliente nativo, por requisição; revogar = trocar o token) OU sessão web vigente (Argos II)."""
    if bearer_valido(cabecalhos, token):
        return True
    return sessoes is not None and sessoes.vigente(cookies.get(COOKIE, ""))


def origem_permitida(origem: str | None, hosts: list[str]) -> bool:
    """Sem Origin: cliente que não é navegador (app Kotlin, curl). Com Origin:
    tem que ser uma página deste servidor. Bloqueia site malicioso aberto no
    navegador usando a sessão do Gegê (CSRF / sequestro de WebSocket)."""
    if not origem:
        return True
    return (urlparse(origem).hostname or "").lower() in hosts


def nome_tailscale() -> str | None:
    """Nome MagicDNS deste PC (ex.: 'pc-do-gege.tail1234.ts.net'), ou None."""
    exe = shutil.which("tailscale") or r"C:\Program Files\Tailscale\tailscale.exe"
    try:
        saida = subprocess.run([exe, "status", "--json"], capture_output=True, text=True, timeout=5)
        nome = json.loads(saida.stdout).get("Self", {}).get("DNSName", "")
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    nome = nome.rstrip(".").lower()
    # Vai direto pra lista de hosts aceitos: nada de curinga nem nome estranho (Bob).
    return nome if re.fullmatch(r"[a-z0-9-]+\.[a-z0-9-]+\.ts\.net", nome) else None


class Servico:
    """Uma Athena, uma GPU: uma resposta por vez. A trava é liberada pela
    thread que gera a resposta, então o celular cair no meio não a prende."""

    def __init__(self, athena: Athena, sessao_minutos: int, relogio: Callable[[], float] = time.monotonic):
        self.athena = athena
        self.sessao_s = sessao_minutos * 60
        self.relogio = relogio
        self.trava = threading.Lock()
        self.ultima_atividade: float | None = None
        self._aquecendo = threading.Lock()
        # F04.1: identidade inequívoca de sessão (conversa) e turno. Sessão nova quando a conversa recomeça.
        self.sessao = secrets.token_hex(6)
        self._turnos = 0
        self._observadores: set[Callable[[], None]] = set()
        self._observadores_trava = threading.Lock()

    def _nova_sessao(self) -> None:
        self.sessao, self._turnos = secrets.token_hex(6), 0

    def proximo_turno(self) -> str:
        self._turnos += 1
        return f"{self.sessao}-{self._turnos}"

    @property
    def ocupada(self) -> bool:
        return self.trava.locked()

    def iniciar_resposta(self, texto: str, entregar: Callable[[dict | None], None]) -> bool:
        """Começa a responder numa thread. `entregar` recebe cada evento (dict)
        e None no fim. Devolve False se ela já estiver respondendo."""
        return self.iniciar_turno(texto, entregar) is not None

    def iniciar_turno(self, texto: str, entregar: Callable[[dict | None], None]) -> tuple[str, str] | None:
        """F04.1: como `iniciar_resposta`, mas devolve a identidade (sessão, turno) reservada SOB a trava, antes de
        a thread começar (uma despedida no fim do turno não troca a sessão que o `inicio` anuncia). None = ocupada."""
        if not self.trava.acquire(blocking=False):
            return None
        try:
            self.expirar_se_parada()
            identidade = (self.sessao, self.proximo_turno())
            threading.Thread(target=self._responder, args=(texto, entregar), daemon=True).start()
        except BaseException:
            self.trava.release()
            raise
        self._notificar()
        return identidade

    def observar(self, aviso: Callable[[], None]) -> None:
        with self._observadores_trava:
            self._observadores.add(aviso)

    def deixar_de_observar(self, aviso: Callable[[], None]) -> None:
        with self._observadores_trava:
            self._observadores.discard(aviso)

    def _notificar(self) -> None:
        """Disponibilidade mudou (um turno começou ou acabou). Os observadores só são acordados; cada conexão lê
        `ocupada` na hora: nenhuma identidade nem evento do turno de outra conexão passa por aqui."""
        with self._observadores_trava:
            avisos = list(self._observadores)
        for aviso in avisos:
            try:
                aviso()
            except Exception:  # noqa: BLE001 — um observador quebrado não derruba a resposta
                pass

    def expirar_se_parada(self) -> None:
        """Muito tempo sem mensagem: conversa nova. Chamada antes de responder E
        antes de mostrar o histórico, senão a tela mostrava uma conversa que ela
        já tinha esquecido (revisão do Antigravity)."""
        if self.ultima_atividade is not None and self.relogio() - self.ultima_atividade > self.sessao_s:
            self.athena.memoria.limpar()
            self.ultima_atividade = None
            self._nova_sessao()

    def _responder(self, texto: str, entregar: Callable[[dict | None], None]) -> None:
        try:
            with self._aquecendo:  # se a página acabou de abrir, espera o aquecimento (Antigravity)
                pass
            # A expiração já foi aplicada UMA vez, sob a trava, em iniciar_turno (a sessão anunciada no inicio
            # é a desta resposta; checar de novo aqui podia trocá-la no meio — revisão Codex F04.1 r2).
            despedida = False
            for ev in self.athena.responder(texto):
                despedida = despedida or ev.tipo == "despedida"
                entregar(mensagem_do_evento(ev))
            if despedida:
                # Como no terminal: despediu, libera a VRAM e a próxima conversa é nova.
                self.athena.memoria.limpar()
                self.athena.dormir()
                self._nova_sessao()
        except Exception as exc:
            # Só tipo e pilha de chamadas: a mensagem da exceção pode carregar dado da conversa.
            log.error("erro ao responder (%s)\n%s", type(exc).__name__, "".join(traceback.format_tb(exc.__traceback__)))
            entregar({"tipo": "erro", "dado": "Deu um problema aqui do meu lado. Tenta de novo?", "escopo": "turno"})
        finally:
            self.ultima_atividade = self.relogio()
            self.trava.release()
            entregar(None)
            self._notificar()

    def aquecer_em_segundo_plano(self) -> None:
        """Abriu a página: já carrega o modelo. Se ninguém falar nada, o
        keep_alive de 5 min do Ollama devolve a VRAM sozinho."""
        if self.ocupada or not self._aquecendo.acquire(blocking=False):
            return

        def tarefa():
            try:
                self.athena.aquecer()
            except Exception:
                log.warning("não consegui aquecer o modelo (Ollama fechado?)")
            finally:
                self._aquecendo.release()

        threading.Thread(target=tarefa, daemon=True).start()

    def historico(self) -> list[dict]:
        # Revisão Codex F04.1 r3: expira só SOB a trava (sem corrida com a reserva de sessão/turno).
        if self.trava.acquire(blocking=False):
            try:
                self.expirar_se_parada()
            finally:
                self.trava.release()
                self._notificar()     # Argos ARG-13: a trava foi segurada; quem leu "ocupada" é avisado
        if HISTORICO_PROTEGIDO:
            return []  # modo protegido: texto cru da memória não sai por HTTP
        nome = {"user": "voce", "assistant": "athena"}
        turnos = list(self.athena.memoria.turnos)  # cópia: a thread da resposta pode mexer na lista
        return [{"de": nome[m["role"]], "texto": m["content"]}
                for t in turnos for m in t
                if m["role"] in nome and m.get("content")]


# F01.1: o histórico da memória curta é texto cru (pode ter dado protegido que ele digitou).
# Até existir histórico sanitizado (F01.2), o endpoint responde "indisponível" e a página
# mantém o que já mostrou. O diário v1 continua desligado.
HISTORICO_PROTEGIDO = True


def criar_app(athena: Athena, token: str, hosts: list[str], sessao_minutos: int = 30,
              aquecer: bool = True) -> FastAPI:
    if len(token) < TAMANHO_MIN_TOKEN:
        raise ValueError("ATHENA_TOKEN curto demais")
    hosts = [h.lower() for h in hosts]
    servico = Servico(athena, sessao_minutos)
    sessoes = SessoesWeb()

    @asynccontextmanager
    async def ciclo(app):
        yield
        await asyncio.to_thread(athena.dormir)  # servidor desligando: libera a VRAM

    app = FastAPI(title="Athena", docs_url=None, redoc_url=None, openapi_url=None, lifespan=ciclo)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)
    app.state.servico = servico
    app.state.sessoes = sessoes

    @app.middleware("http")
    async def cabecalhos_de_seguranca(request: Request, chamar_proximo):
        resp = await chamar_proximo(request)
        # Este middleware roda ANTES do TrustedHost: só põe o host no CSP se for
        # um dos permitidos (achado da auditoria do Bob).
        host = request.headers.get("host", "")
        ws_ok = f" wss://{host} ws://{host}" if host.split(":")[0].lower() in hosts else ""
        img = "'self' blob:" if request.url.path in ROTAS_HUD else "'self'"
        resp.headers["Content-Security-Policy"] = (
            f"default-src 'none'; script-src 'self'; style-src 'self'; img-src {img}; "
            f"manifest-src 'self'; connect-src 'self'{ws_ok}; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        )
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    def exigir_login(request: Request) -> JSONResponse | None:
        if not autenticado(request.headers, request.cookies, token, sessoes):
            return JSONResponse({"erro": "não autenticado"}, status_code=401)
        return None

    def exigir_origem(request: Request) -> JSONResponse | None:
        if not origem_permitida(request.headers.get("origin"), hosts):
            return JSONResponse({"erro": "origem não permitida"}, status_code=403)
        return None

    for rota, (arquivo, tipo) in ARQUIVOS_WEB.items():
        def servir(arquivo=arquivo, tipo=tipo):
            return FileResponse(WEB / arquivo, media_type=tipo)
        app.add_api_route(rota, servir, methods=["GET"], include_in_schema=False)

    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifesto():
        return JSONResponse({
            "name": "Athena", "short_name": "Athena", "start_url": "/", "display": "standalone",
            "background_color": "#0d0f14", "theme_color": "#0d0f14",
            "icons": [{"src": "/icone.svg", "sizes": "any", "type": "image/svg+xml"}],
        }, media_type="application/manifest+json")

    @app.post("/api/entrar")
    async def entrar(request: Request):
        if erro := exigir_origem(request):
            return erro
        try:
            enviado = str((await request.json()).get("token", ""))
        except (ValueError, AttributeError):
            enviado = ""
        if not hmac.compare_digest(enviado.encode(), token.encode()):
            await asyncio.sleep(1)  # freia tentativa em série
            return JSONResponse({"erro": "token errado"}, status_code=401)
        resp = Response(status_code=204)
        resp.set_cookie(COOKIE, sessoes.criar(), max_age=COOKIE_DIAS * 86400,
                        httponly=True, secure=True, samesite="strict", path="/")
        return resp

    @app.post("/api/sair")
    def sair(request: Request):
        if erro := exigir_origem(request):
            return erro
        sessoes.revogar(request.cookies.get(COOKIE, ""))    # Argos II: revoga NO SERVIDOR (idempotente)
        resp = Response(status_code=204)
        resp.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
        return resp

    @app.post("/api/sair_de_todos")
    def sair_de_todos(request: Request):
        """Argos II: revogação GLOBAL das sessões web (todos os aparelhos). Exige login e origem permitida."""
        if erro := exigir_origem(request) or exigir_login(request):
            return erro
        n = sessoes.revogar_todas()
        resp = JSONResponse({"revogadas": n})
        resp.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="strict")
        return resp

    @app.get("/api/estado")
    def estado(request: Request):
        if erro := exigir_login(request):
            return erro
        return {"nome": athena.cfg.nome_usuario, "modelo": athena.cerebro.modelo,
                "ocupada": servico.ocupada, "estado": athena.motor.resumo()}

    @app.get("/api/historico")
    def historico(request: Request):
        if erro := exigir_login(request):
            return erro
        return {"mensagens": servico.historico(), "disponivel": not HISTORICO_PROTEGIDO,
                "motivo": "historico_protegido" if HISTORICO_PROTEGIDO else "", "ocupada": servico.ocupada}

    @app.post("/api/limpar")
    def limpar(request: Request):
        if erro := exigir_origem(request) or exigir_login(request):
            return erro
        if not servico.trava.acquire(blocking=False):
            return JSONResponse({"erro": "ocupada"}, status_code=409)
        try:
            athena.memoria.limpar()
        finally:
            servico.trava.release()
            servico._notificar()       # Argos ARG-13: quem viu "ocupada" durante a limpeza é avisado que liberou
        return Response(status_code=204)

    @app.websocket("/ws")
    async def ws(websocket: WebSocket):
        # Checado no pedido de conexão, antes do accept: quem não passa leva
        # 403 e não ocupa nada (sugestão da auditoria do Bob).
        if not origem_permitida(websocket.headers.get("origin"), hosts):
            await websocket.close(code=1008)
            return
        # Argos II: a conexão pertence a UMA sessão web (a do cookie); o Bearer ganha uma sessão só da conexão
        # (a revogação global a alcança). A associação é feita ANTES do accept e conferida a cada admissão.
        sid, efemera = websocket.cookies.get(COOKIE, ""), False
        if bearer_valido(websocket.headers, token):
            sid, efemera = sessoes.criar(), True
        loop = asyncio.get_running_loop()
        revogada = asyncio.Event()

        def ao_revogar():                       # chamado de qualquer thread, fora da trava das sessões
            try:
                loop.call_soon_threadsafe(revogada.set)
            except RuntimeError:
                pass
        if not sessoes.associar(sid, ao_revogar):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        if aquecer:
            servico.aquecer_em_segundo_plano()
        # F04.1: presença sob assinatura (só o HUD pede); o app.js atual não recebe nada novo além de campos.
        projecao, assinada = Projecao(), False
        disponibilidade: asyncio.Queue = asyncio.Queue()
        ultima = {"ocupada": servico.ocupada}

        def avisar(fila=disponibilidade):        # chamado da thread da resposta (outro turno começou/acabou)
            try:
                loop.call_soon_threadsafe(fila.put_nowait, True)
            except RuntimeError:
                pass

        async def enviar(msg: dict) -> None:
            await websocket.send_text(json.dumps(msg, ensure_ascii=False, default=str))
            quadro = projecao.aplicar(msg)
            if assinada:
                await websocket.send_json({"tipo": "presenca", "dado": quadro.para_json()})

        async def publicar_disponibilidade(forcar: bool = False) -> None:
            """Só para assinantes: a disponibilidade ATUAL do serviço (sem identidade nem eventos do outro turno)."""
            atual = servico.ocupada
            if assinada and (forcar or atual != ultima["ocupada"]):
                ultima["ocupada"] = atual
                await enviar({"tipo": "pronta", "dado": {"ocupada": atual, "sessao": servico.sessao}})

        await enviar({"tipo": "pronta", "dado": {"ocupada": servico.ocupada, "sessao": servico.sessao}})
        servico.observar(avisar)
        receber = asyncio.ensure_future(websocket.receive_text())
        aviso = asyncio.ensure_future(disponibilidade.get())
        fim_da_sessao = asyncio.ensure_future(revogada.wait())
        try:
            while True:
                feitos, _ = await asyncio.wait({receber, aviso, fim_da_sessao}, return_when=asyncio.FIRST_COMPLETED,
                                               timeout=sessoes.restante(sid) + 0.01)   # acorda na expiração
                if fim_da_sessao in feitos or not sessoes.vigente(sid):
                    await websocket.close(code=1008)          # Argos II: sessão revogada/expirada fecha a conexão
                    return
                if aviso in feitos:
                    aviso = asyncio.ensure_future(disponibilidade.get())
                    await publicar_disponibilidade()
                if receber not in feitos:
                    continue
                bruto = receber.result()              # WebSocketDisconnect sobe daqui
                receber = asyncio.ensure_future(websocket.receive_text())
                try:
                    msg = json.loads(bruto)
                except ValueError:
                    continue
                if not isinstance(msg, dict):
                    continue
                if msg.get("tipo") == "ping":
                    await enviar({"tipo": "pong"})
                    continue
                if msg.get("tipo") == "assinar_presenca":   # só o HUD: disponibilidade atual + capacidades + quadros
                    assinada = True
                    await publicar_disponibilidade(forcar=True)
                    await enviar({"tipo": "capacidades", "dado": capacidades_de(athena.cfg)})
                    continue
                texto = str(msg.get("texto", "")).strip()[:MAX_TEXTO]
                if msg.get("tipo") != "mensagem" or not texto:
                    continue
                fila: asyncio.Queue = asyncio.Queue()

                def entregar(ev, fila=fila):
                    try:
                        loop.call_soon_threadsafe(fila.put_nowait, ev)
                    except RuntimeError:
                        pass  # servidor desligando

                # Revisão Codex: sessão e turno reservados JUNTOS, sob a trava do serviço, antes da thread começar.
                # Argos II: e a SESSÃO WEB conferida sob a trava dela no mesmo instante (revogada = nada começa).
                admitida, identidade = sessoes.admitir(sid, lambda: servico.iniciar_turno(texto, entregar))
                if not admitida:
                    await websocket.close(code=1008)
                    return
                if identidade is None:
                    await enviar({"tipo": "ocupada"})
                    continue
                sessao, turno = identidade
                await enviar({"tipo": "inicio", "dado": {"turno": turno, "sessao": sessao}})
                seq, falhou = 0, False
                while True:
                    # Revisão Codex (Argos II): a espera do turno também observa a revogação (antes só a fila) e o
                    # fim do turno não sai para sessão revogada. O turno termina no servidor; não há desfazer.
                    proximo = asyncio.ensure_future(fila.get())
                    feitos, _ = await asyncio.wait({proximo, fim_da_sessao}, return_when=asyncio.FIRST_COMPLETED,
                                                   timeout=sessoes.restante(sid) + 0.01)
                    if proximo not in feitos:
                        proximo.cancel()
                    if fim_da_sessao in feitos or not sessoes.vigente(sid):
                        await websocket.close(code=1008)
                        return
                    if proximo not in feitos:
                        continue
                    if (ev := proximo.result()) is None:
                        break
                    seq += 1
                    falhou = falhou or ev.get("tipo") == "erro"
                    await enviar({**ev, "turno": turno, "seq": seq})
                if revogada.is_set() or not sessoes.vigente(sid):     # nem o "fim" sai para sessão revogada
                    await websocket.close(code=1008)
                    return
                await enviar({"tipo": "fim", "dado": {"resultado": "falhou" if falhou else "concluido"},
                              "turno": turno, "seq": seq + 1})
                await publicar_disponibilidade()   # outro turno pode ter começado enquanto este terminava (Codex r2)
        except (WebSocketDisconnect, RuntimeError, OSError):
            pass  # celular caiu: a resposta em andamento termina sozinha e fica na memória
        finally:
            servico.deixar_de_observar(avisar)
            sessoes.desassociar(sid, ao_revogar)
            if efemera:
                sessoes.revogar(sid)
            receber.cancel()
            aviso.cancel()
            fim_da_sessao.cancel()

    return app


def gerar_token(arquivo_env: Path) -> bool:
    """Cria ATHENA_TOKEN no .env se ainda não existir. Não imprime o token."""
    import secrets
    atual = arquivo_env.read_text(encoding="utf-8-sig") if arquivo_env.exists() else ""
    if any(l.strip().startswith("ATHENA_TOKEN=") for l in atual.splitlines()):
        return False
    sep = "" if not atual or atual.endswith("\n") else "\n"
    with open(arquivo_env, "a", encoding="utf-8") as f:
        f.write(f"{sep}# Senha do servidor da Athena (python -m athena --servidor)\n"
                f"ATHENA_TOKEN={secrets.token_urlsafe(24)}\n")
    return True


def rodar_servidor(athena: Athena) -> None:
    import uvicorn

    token = os.environ.get("ATHENA_TOKEN", "")
    if len(token) < TAMANHO_MIN_TOKEN:
        print("Falta o ATHENA_TOKEN no .env. Rode: python -m athena --gerar-token")
        return
    try:
        athena.cerebro.modelo_instalado()
    except Exception:
        print(f"Não consegui falar com o Ollama em {athena.cfg.host}. Abra o app Ollama e tente de novo.")
        return

    hosts = ["127.0.0.1", "localhost"]
    nome = nome_tailscale()
    if nome:
        hosts.append(nome)
    porta = athena.cfg.porta_servidor
    print(f"Athena ouvindo em http://127.0.0.1:{porta}")
    if nome:
        print(f"No celular (Tailscale): https://{nome}")
        print(f"  publique uma vez com: tailscale serve --bg {porta}")
        print("  use sempre o nome (https://...ts.net), não o IP 100.x: o login só funciona em HTTPS")
    else:
        print("Tailscale não encontrado ou desconectado: só dá pra acessar deste PC.")
    print("Ctrl+C pra desligar (a VRAM é liberada).")
    try:
        uvicorn.run(criar_app(athena, token, hosts, athena.cfg.sessao_minutos),
                    host=ENDERECO, port=porta, log_level="warning", server_header=False,
                    ws_max_size=MAX_FRAME_WS)
    finally:
        athena.dormir()  # porta ocupada, erro no boot, Ctrl+C duplo: a VRAM sai mesmo assim
