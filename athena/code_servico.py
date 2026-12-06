"""
Athena Code — CONTRATO DE SERVIÇO para clientes (VS Code no futuro), SOMENTE LEITURA, sem transporte (F-ADR-016).

Prova de conceito do "serviço local compartilhado": uma função `atender(pedido) -> resposta` (dicionários JSON) que
um cliente fino (extensão do VS Code, terminal) chamaria por um canal LOCAL autenticado — o canal NÃO existe aqui
(nenhum socket, nenhuma porta). Tudo passa pela política F-ADR-012 (`codigo_politica`) e pelo leitor (`codigo`).

Operações: `conceder` (projeto + escopos + finalidade + turno; editar/executar recusados), `revogar`, `listar`, `ler`,
`explicar`, `sugerir` (diff PROPOSTO, nunca aplicado). Qualquer outra operação → `operacao_desconhecida`.
Pedido malformado → recusa tipada, sem traceback e sem eco de conteúdo.
"""
from __future__ import annotations

import time

from .codigo import ProjetoAutorizado
from .codigo_politica import Escopo, LeitorGovernado, PoliticaDeCodigo, Trecho

OPERACOES = ("conceder", "revogar", "encerrar_turno", "listar", "ler", "explicar", "sugerir")
VERSAO_CONTRATO = 1


class ServicoDeCodigo:
    def __init__(self, registro=None, relogio=time.time) -> None:
        self.politica = PoliticaDeCodigo(relogio=relogio)
        self.registro, self.relogio = registro, relogio
        self._leitores: dict[str, LeitorGovernado] = {}

    def atender(self, pedido: object) -> dict:
        if not isinstance(pedido, dict) or pedido.get("versao") != VERSAO_CONTRATO:
            return {"ok": False, "erro": "pedido_invalido"}
        op = pedido.get("operacao")
        if op not in OPERACOES:
            return {"ok": False, "erro": "operacao_desconhecida"}
        try:
            return getattr(self, f"_{op}")(pedido)
        except (KeyError, TypeError, ValueError, OverflowError):
            return {"ok": False, "erro": "pedido_invalido"}

    def _conceder(self, p: dict) -> dict:
        ops = p["operacoes"]
        if not isinstance(ops, list) or {"editar", "executar"} & set(ops):
            return {"ok": False, "erro": "operacao_bloqueada_nesta_etapa"}
        if self.politica.turno_encerrado(p["turno"]):
            return {"ok": False, "erro": "turno_encerrado"}
        validade = p.get("validade_s", 1800)
        if isinstance(validade, bool) or not isinstance(validade, (int, float)) or not 0 < validade <= 8 * 3600:
            return {"ok": False, "erro": "pedido_invalido"}        # sem OverflowError nem infinito (Codex)
        leitor = ProjetoAutorizado(p["raiz"], self.registro)
        escopos = [Escopo(e["caminho"], e["tipo"]) for e in p["escopos"]]
        c = self.politica.conceder(leitor, turno=p["turno"], finalidade=p["finalidade"], operacoes=ops,
                                   escopos=escopos, validade_s=float(validade), agora=self.relogio())
        self._leitores[c.id] = LeitorGovernado(self.politica, leitor, c)
        return {"ok": True, "concessao": c.id, "expira_em_s": round(c.expira - self.relogio())}

    def _encerrar_turno(self, p: dict) -> dict:
        """Argos II ARG-33: o cliente (dono do ciclo do turno) avisa o fim; nada mais é concedido ou entregue nele."""
        turno = p["turno"]
        if not isinstance(turno, str) or not turno:
            return {"ok": False, "erro": "pedido_invalido"}
        n = self.politica.encerrar_turno(turno)
        self._leitores = {k: g for k, g in self._leitores.items() if g.concessao.turno != turno}
        return {"ok": True, "revogadas": n}

    def _revogar(self, p: dict) -> dict:
        n = self.politica.revogar(p["concessao"])
        self._leitores.pop(p["concessao"], None)
        return {"ok": True, "revogadas": n}

    def _leitor(self, p: dict) -> LeitorGovernado:
        return self._leitores[p["concessao"]]

    def _listar(self, p: dict) -> dict:
        r = self._leitor(p).listar(turno=p["turno"], finalidade=p["finalidade"], agora=self.relogio())
        return {"ok": False, "erro": r} if isinstance(r, str) else {"ok": True, "arquivos": r}

    def _ler(self, p: dict) -> dict:
        linhas = tuple(p["linhas"]) if p.get("linhas") else None
        r = self._leitor(p).ler(p["arquivo"], turno=p["turno"], finalidade=p["finalidade"], agora=self.relogio(),
                                linhas=linhas)
        if isinstance(r, Trecho):
            return {"ok": True, "texto": r.texto, "proveniencia": r.proveniencia}
        return {"ok": False, "erro": r}

    def _explicar(self, p: dict) -> dict:
        g = self._leitor(p)
        if (m := self.politica.autorizar(g.concessao, turno=p["turno"], finalidade=p["finalidade"], operacao="ler",
                                         rel=p["arquivo"], agora=self.relogio())):
            return {"ok": False, "erro": m}
        e = g.leitor.explicar_arquivo(p["arquivo"])
        if "recusado" in e:
            return {"ok": False, "erro": e["recusado"]}
        # o que sai deriva do arquivo (nomes, resumos): mesma barreira de ENTREGA das outras operações
        if (m := self.politica._barreira(g.concessao, p["turno"], (g.concessao.projeto, p["arquivo"]), str(e),
                                         self.relogio())):
            return {"ok": False, "erro": m}
        return {"ok": True, "estrutura": e}

    def _sugerir(self, p: dict) -> dict:
        r = self._leitor(p).sugerir(p["arquivo"], p["antigo"], p["novo"], p.get("justificativa", ""),
                                    turno=p["turno"], finalidade=p["finalidade"], agora=self.relogio())
        if isinstance(r, str):
            return {"ok": False, "erro": r}
        return {"ok": "diff_proposto" in r, **r}
