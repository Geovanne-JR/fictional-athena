"""
F09 (EXPERIMENTAL, ISOLADO; F-ADR-012, Claude × Codex) — política de autorização do Athena Code.

Governa o leitor `codigo.ProjetoAutorizado` (que continua fazendo TODAS as checagens de caminho, link, credencial,
binário, máscara e "dado não confiável"; a política nunca amplia o que o leitor recusa). Nada aqui escreve, executa,
lista o computador ou fala com a rede; não está ligado ao núcleo.

Invariantes (tests/test_codigo_politica.py):
- P1 negação por padrão: toda operação exige uma CONCESSÃO explícita, vigente, do MESMO turno e finalidade.
- P2 escopo por componentes: `arquivo` (exato) · `filhos_imediatos` · `subarvore`; `src` não cobre `src-old`; uma
  concessão cobre a operação inteira (sem somar concessões).
- P3 operações separadas: `listar`, `ler`, `sugerir` (exige também `ler`); `editar` e `executar` são SEMPRE recusadas
  nesta etapa, mesmo se concedidas.
- P4 identidade da raiz: a concessão guarda (volume, id) da pasta raiz; raiz trocada exige nova concessão.
- P5 revogação/expiração por GERAÇÃO, com a mesma trava da publicação: se a revogação vence, nenhum trecho sai (o
  consumo fica contado); se a publicação vence, o trecho entregue fica visto e as próximas são bloqueadas.
- P6 tetos CUMULATIVOS por turno (tentativas, arquivos, bytes, tokens estimados de contexto), entre chamadas.
- P7 proveniência: cada trecho entregue leva concessão, geração, projeto, arquivo, linhas e se foi parcial; o registro
  de auditoria guarda decisões sem corpo de arquivo.
"""
from __future__ import annotations

import os
import secrets
import threading
from dataclasses import dataclass, field

from .codigo import Leitura, ProjetoAutorizado

OPERACOES = ("listar", "ler", "sugerir", "editar", "executar")
BLOQUEADAS_NESTA_ETAPA = frozenset({"editar", "executar"})
TIPOS_DE_ESCOPO = ("arquivo", "filhos_imediatos", "subarvore")
VALIDADE_MAX_S = 8 * 3600


@dataclass(frozen=True)
class Escopo:
    caminho: str          # relativo à raiz, com "/" ("" = a própria raiz)
    tipo: str

    def cobre(self, rel: str) -> bool:
        partes = [p for p in rel.split("/") if p]
        base = [p for p in self.caminho.split("/") if p]
        if self.tipo == "arquivo":
            return partes == base
        if self.tipo == "filhos_imediatos":
            return len(partes) == len(base) + 1 and partes[:len(base)] == base
        return len(partes) > len(base) and partes[:len(base)] == base          # subárvore (componentes inteiros)


@dataclass(frozen=True)
class Concessao:
    id: str
    projeto: str
    turno: str
    finalidade: str
    operacoes: frozenset[str]
    escopos: tuple[Escopo, ...]
    inicio: float
    expira: float
    geracao: int
    identidade_raiz: tuple[int, int]


@dataclass
class Orcamento:
    tentativas: int = 30
    arquivos: int = 20
    bytes: int = 400_000
    tokens: int = 6_000                   # estimativa de contexto (~4 caracteres por token)


@dataclass(frozen=True)
class Trecho:
    texto: str                            # já filtrado e marcado pelo leitor
    proveniencia: dict                    # concessão, geração, projeto, arquivo, linhas, parcial


@dataclass
class _Consumo:
    tentativas: int = 0
    arquivos: set = field(default_factory=set)
    bytes: int = 0
    tokens: int = 0


def _identidade(raiz) -> tuple[int, int]:
    info = os.stat(raiz)
    return (info.st_dev, info.st_ino)


class PoliticaDeCodigo:
    def __init__(self, orcamento: Orcamento | None = None, *, relogio=None) -> None:
        self.orcamento = orcamento or Orcamento()
        self.relogio = relogio          # relógio da ENTREGA (revisão Codex: leitura longa não entrega depois de expirar)
        self._trava = threading.Lock()
        self._concessoes: dict[str, Concessao] = {}
        self._geracao = 0
        self._consumo: dict[str, _Consumo] = {}            # por turno
        self._turnos_encerrados: set[str] = set()          # Argos II ARG-33: o dono do turno avisa o fim
        self.auditoria: list[dict] = []                    # decisões, sem corpo de arquivo

    def _registrar(self, **d) -> None:
        self.auditoria.append(d)

    # ── concessão e revogação ──
    def conceder(self, leitor: ProjetoAutorizado, *, turno: str, finalidade: str, operacoes, escopos,
                 validade_s: float, agora: float) -> Concessao:
        ops = frozenset(operacoes)
        if not ops or not ops <= set(OPERACOES) or not finalidade.strip():
            raise ValueError("operações ou finalidade inválidas")
        if "sugerir" in ops and "ler" not in ops:
            raise ValueError("sugerir exige ler")
        esc = tuple(escopos)
        if not esc or any(e.tipo not in TIPOS_DE_ESCOPO or ".." in e.caminho.split("/") or ":" in e.caminho
                          or e.caminho.startswith("/") or "\\" in e.caminho for e in esc):
            raise ValueError("escopo inválido")
        if not 0 < validade_s <= VALIDADE_MAX_S:
            raise ValueError("validade obrigatória e limitada")
        with self._trava:
            if turno in self._turnos_encerrados:
                raise ValueError("turno encerrado")
            self._geracao += 1
            c = Concessao(secrets.token_hex(8), str(leitor.raiz), turno, finalidade, ops, esc, agora,
                          agora + validade_s, self._geracao, _identidade(leitor.raiz))
            self._concessoes[c.id] = c
        self._registrar(decisao="concedida", concessao=c.id, operacoes=sorted(ops), turno=turno)
        return c

    def revogar(self, concessao_id: str | None = None) -> int:
        with self._trava:
            alvo = list(self._concessoes) if concessao_id is None else [concessao_id]
            n = sum(1 for k in alvo if self._concessoes.pop(k, None) is not None)
            self._geracao += 1
        self._registrar(decisao="revogada", concessao=concessao_id or "todas", quantidade=n)
        return n

    def encerrar_turno(self, turno: str) -> int:
        """Argos II ARG-33: a camada dona do ciclo de vida do turno informa o FIM. Revoga as concessões dele e impede
        novas (concessão, autorização e entrega conferem isto sob a mesma trava)."""
        with self._trava:
            self._turnos_encerrados.add(turno)
            alvo = [k for k, c in self._concessoes.items() if c.turno == turno]
            for k in alvo:
                del self._concessoes[k]
            self._geracao += 1
        self._registrar(decisao="turno_encerrado", turno=turno, quantidade=len(alvo))
        return len(alvo)

    def turno_encerrado(self, turno: str) -> bool:
        with self._trava:
            return turno in self._turnos_encerrados

    # ── decisão ──
    def _vigente(self, c: Concessao, agora: float) -> bool:
        return self._concessoes.get(c.id) == c and agora < c.expira and c.turno not in self._turnos_encerrados

    def autorizar(self, c: Concessao, *, turno: str, finalidade: str, operacao: str, rel: str | None,
                  agora: float) -> str:
        """"" = autorizado; senão o motivo. Não consome orçamento de bytes (só tentativa)."""
        with self._trava:
            consumo = self._consumo.setdefault(turno, _Consumo())
            consumo.tentativas += 1
            if operacao in BLOQUEADAS_NESTA_ETAPA:
                motivo = "operacao_bloqueada_nesta_etapa"
            elif consumo.tentativas > self.orcamento.tentativas:
                motivo = "teto_de_tentativas"
            elif not self._vigente(c, agora):
                motivo = "concessao_revogada_ou_expirada"
            elif c.turno != turno or c.finalidade != finalidade:
                motivo = "turno_ou_finalidade_divergente"
            elif operacao not in c.operacoes or (operacao == "sugerir" and "ler" not in c.operacoes):
                motivo = "operacao_nao_concedida"
            elif rel is not None and not any(e.cobre(rel) for e in c.escopos):
                motivo = "fora_do_escopo"
            else:
                motivo = ""
        if not motivo:
            try:
                if _identidade(c.projeto) != c.identidade_raiz:
                    motivo = "raiz_trocada"
            except OSError:
                motivo = "raiz_trocada"
        self._registrar(decisao="autorizada" if not motivo else "negada", concessao=c.id, operacao=operacao,
                        arquivo=rel, motivo=motivo)
        return motivo

    def _barreira(self, c: Concessao, turno: str, chave_arquivo, conteudo: str, agora: float) -> str:
        """Barreira de ENTREGA para TODA operação que publica (ler, listar, sugerir): mesma trava da revogação,
        relógio da entrega, raiz conferida de novo e tetos cumulativos do turno (arquivos contados por raiz+caminho)."""
        try:
            raiz_ok = _identidade(c.projeto) == c.identidade_raiz
        except OSError:
            raiz_ok = False
        tokens = len(conteudo) // 4 + 1
        with self._trava:
            # Argos ARG-19: o relógio da ENTREGA é lido DENTRO da trava (antes: lido fora; a espera pela trava
            # podia passar do vencimento e a entrega era julgada com o horário antigo).
            quando = self.relogio() if self.relogio is not None else agora
            consumo = self._consumo.setdefault(turno, _Consumo())
            consumo.bytes += len(conteudo.encode("utf-8"))           # o consumo fica contado mesmo se não sair
            if not self._vigente(c, quando):
                motivo = "revogada_durante_leitura"
            elif not raiz_ok:
                motivo = "raiz_trocada"
            elif chave_arquivo is not None and chave_arquivo not in consumo.arquivos \
                    and len(consumo.arquivos) >= self.orcamento.arquivos:
                motivo = "teto_de_arquivos"
            elif consumo.bytes > self.orcamento.bytes:
                motivo = "teto_de_bytes"
            elif consumo.tokens + tokens > self.orcamento.tokens:
                motivo = "teto_de_contexto"
            else:
                if chave_arquivo is not None:
                    consumo.arquivos.add(chave_arquivo)
                consumo.tokens += tokens
                motivo = ""
        if motivo:
            self._registrar(decisao="nao_entregue", concessao=c.id, motivo=motivo)
        return motivo

    def _publicar(self, c: Concessao, turno: str, rel: str, l: Leitura, agora: float) -> Trecho | str:
        if motivo := self._barreira(c, turno, (c.projeto, rel), l.texto, agora):
            return motivo
        self._registrar(decisao="entregue", concessao=c.id, geracao=c.geracao, arquivo=rel,
                        linhas=l.evidencia.linhas, parcial=l.evidencia.parcial)
        return Trecho(l.texto, {"concessao": c.id, "geracao": c.geracao, "projeto": "(raiz concedida)",
                                "arquivo": l.evidencia.arquivo, "linhas": l.evidencia.linhas,
                                "parcial": l.evidencia.parcial, "dado_nao_confiavel": True})


class LeitorGovernado:
    """O leitor só age com concessão: decide ANTES, lê (o leitor faz as checagens dele) e confere de novo na ENTREGA."""

    def __init__(self, politica: PoliticaDeCodigo, leitor: ProjetoAutorizado, concessao: Concessao) -> None:
        if concessao.projeto != str(leitor.raiz):          # concessão de A não serve para o leitor de B (Codex)
            raise ValueError("a concessão é de outro projeto")
        self.politica, self.leitor, self.concessao = politica, leitor, concessao

    def ler(self, rel: str, *, turno: str, finalidade: str, agora: float, linhas=None) -> Trecho | str:
        motivo = self.politica.autorizar(self.concessao, turno=turno, finalidade=finalidade, operacao="ler",
                                         rel=rel, agora=agora)
        if motivo:
            return motivo
        l = self.leitor.ler(rel, linhas)
        if not isinstance(l, Leitura):
            return l                                                # recusa do próprio leitor (link, credencial...)
        return self.politica._publicar(self.concessao, turno, rel, l, agora)

    def listar(self, *, turno: str, finalidade: str, agora: float) -> list[str] | str:
        motivo = self.politica.autorizar(self.concessao, turno=turno, finalidade=finalidade, operacao="listar",
                                         rel=None, agora=agora)
        if motivo:
            return motivo
        nomes = [r for r in self.leitor.estrutura() if any(e.cobre(r) for e in self.concessao.escopos)]
        motivo = self.politica._barreira(self.concessao, turno, None, "\n".join(nomes), agora)
        return motivo or nomes

    def sugerir(self, rel: str, antigo: str, novo: str, justificativa: str, *, turno: str, finalidade: str,
                agora: float) -> dict | str:
        for op in ("ler", "sugerir"):
            motivo = self.politica.autorizar(self.concessao, turno=turno, finalidade=finalidade, operacao=op,
                                             rel=rel, agora=agora)
            if motivo:
                return motivo
        r = self.leitor.sugestao(rel, antigo, novo, justificativa)           # só texto: nada é aplicado
        if "diff_proposto" in r:
            motivo = self.politica._barreira(self.concessao, turno, (self.concessao.projeto, rel),
                                             r["diff_proposto"], agora)
            if motivo:
                return motivo
        return r

    def editar(self, *a, turno: str, finalidade: str, agora: float, **k) -> str:
        return self.politica.autorizar(self.concessao, turno=turno, finalidade=finalidade, operacao="editar",
                                       rel=None, agora=agora)

    def executar(self, *a, turno: str, finalidade: str, agora: float, **k) -> str:
        return self.politica.autorizar(self.concessao, turno=turno, finalidade=finalidade, operacao="executar",
                                       rel=None, agora=agora)
