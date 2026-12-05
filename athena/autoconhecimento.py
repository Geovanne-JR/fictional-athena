"""
Autoconhecimento operacional (F-ADR-010, experimental; resposta determinística só com `[autoconhecimento] ativo`).

O que a Athena consegue fazer AGORA, em quatro eixos INDEPENDENTES, recalculados a cada pergunta (nenhum estado
novo é guardado) a partir das fontes que já existem:
- existe ........ catálogo interno + `ferramentas.REGISTRO`
- habilitada .... `Config` (ferramentas ativas, capacidades da config, memória, Ariadne, voz, iniciativa)
- autorizada .... `PoliticaTurno` do turno (ferramentas) ou "por pedido explícito" (memória/tarefas: o turno decide)
- saúde ......... sonda `Saude` da ferramenta / armazém aberto; "desconhecida" NUNCA vira "disponível"
Operações: "solicitada" e "iniciada" são EVENTOS do turno (`Evento("operacao", ...)`); o desfecho autoritativo é
o `Resultado` (CONFIRMADO; PENDENTE com motivo "indeterminado" = não sei se aconteceu). Sem segunda máquina de
estados (Codex). Nada aqui executa, promete ou chama o modelo.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from . import ferramentas as fer
from .presenca import capacidades_de

SAUDES = ("disponivel", "indisponivel", "desconhecida", "nao_verificada")
POR_PEDIDO = "por_pedido"        # autorização decidida pelo próprio pedido explícito, turno a turno


@dataclass(frozen=True)
class EstadoCapacidade:
    id: str
    nome: str                     # rótulo legível e fixo
    existe: bool
    habilitada: bool
    autorizada: str               # "sim" | "nao" | "por_pedido" | "nao_se_aplica"
    saude: str                    # disponivel | indisponivel | desconhecida | nao_verificada
    observacao: str = ""          # código fixo (ex.: "so_laboratorio", "nao_ligada_nesta_versao")

    @property
    def pode_tentar_agora(self) -> bool:
        """Tentar ≠ conseguir: mesmo aqui o resultado só vale com `Resultado` confirmado."""
        return (self.existe and self.habilitada and self.autorizada in ("sim", POR_PEDIDO)
                and self.saude in ("disponivel", "desconhecida"))


_FERRAMENTAS = {"buscar_web": "pesquisar na internet", "ler_pagina": "ler uma página da internet",
                "status_do_pc": "ler o estado do PC (CPU, RAM, GPU)"}
# Coisas que NÃO existem nesta Athena (resposta honesta quando perguntam).
INEXISTENTES = {"microfone": "ouvir pelo microfone", "tela": "ver a sua tela",
                "arquivos_pessoais": "abrir seus arquivos pessoais", "automacao": "controlar o computador",
                "contas_externas": "acessar contas externas (e-mail, agenda, redes)",
                "notificacoes": "mandar notificações fora desta conversa"}


def inventario(cfg, politica=None, *, armazem=None, ferramentas_ativas: bool | None = None,
               sondar: bool = True) -> tuple[EstadoCapacidade, ...]:
    """Retrato do AGORA. `politica`: a `PoliticaTurno` vigente (None = fundação, sem recorte). `armazem`: o armazém
    aberto na sessão (ou None se ainda não abriu). `sondar=False` não chama nenhuma sonda (saúde = não verificada)."""
    saida: list[EstadoCapacidade] = []
    ativas = cfg.ferramentas_ativas if ferramentas_ativas is None else ferramentas_ativas
    busca = capacidades_de(cfg)["busca"]
    for nome, rotulo in _FERRAMENTAS.items():
        f = fer.REGISTRO.get(nome)
        existe = f is not None
        habilitada = bool(existe and ativas and f.ativa and (cfg.capacidades is None or nome in cfg.capacidades))
        if not existe:
            autorizada = "nao_se_aplica"
        elif politica is None:
            autorizada = "sim"        # fundação: sem recorte de política (habilitação é OUTRO eixo — Codex)
        else:
            autorizada = "sim" if nome in politica.capacidades else "nao"
        saude, obs = "nao_verificada", ""
        if habilitada and autorizada == "sim" and sondar:
            try:
                saude = str(f.saude())
            except Exception:  # noqa: BLE001 — sonda quebrada não vira "disponível"
                saude = "desconhecida"
        if nome == "buscar_web" and habilitada and busca == "laboratorio":
            obs = "so_laboratorio"                          # rede real desligada: só o transporte de laboratório
        saida.append(EstadoCapacidade(nome, rotulo, existe, habilitada, autorizada, saude, obs))
    saude_arm = "nao_verificada" if armazem is None else ("disponivel" if getattr(armazem, "aberto", False)
                                                          else "indisponivel")
    saida += [
        EstadoCapacidade("memoria", "anotar, listar, corrigir e esquecer o que você pedir", True,
                         bool(cfg.memoria_captura), POR_PEDIDO, saude_arm, "experimental"),
        EstadoCapacidade("memoria_recuperacao", "lembrar sozinha de algo anotado quando for relevante", True,
                         bool(cfg.memoria_captura and cfg.memoria_recuperacao), POR_PEDIDO, saude_arm, "experimental"),
        EstadoCapacidade("tarefas", "organizar tarefas que você declarar (criar, listar, concluir...)", True,
                         bool(getattr(cfg, "ariadne", False)), POR_PEDIDO, saude_arm, "experimental"),
        EstadoCapacidade("competencias", "ajustar o modo de ajuda (programação, estudos, pesquisa, planejamento)", True,
                         bool(getattr(cfg, "competencias", False)), "nao_se_aplica", "disponivel", "experimental"),
        EstadoCapacidade("voz", "falar as respostas em voz alta", True, False, "nao_se_aplica", "nao_verificada",
                         "nao_ligada_nesta_versao"),
        EstadoCapacidade("iniciativa", "sugerir algo sem você perguntar", True, False, "nao_se_aplica",
                         "nao_verificada", "nao_ligada_nesta_versao"),
    ]
    saida += [EstadoCapacidade(k, v, False, False, "nao_se_aplica", "nao_verificada", "nao_existe")
              for k, v in INEXISTENTES.items()]
    return tuple(saida)


# ── operações: só os eventos do turno + o Resultado ──
def evento_operacao(nome: str, operacao: str, fase: str) -> dict:
    if fase not in ("solicitada", "iniciada"):
        raise ValueError("fase inválida: o desfecho é o Resultado, não um evento de fase")
    return {"nome": nome, "operacao": operacao, "fase": fase}


def fases_de_operacao(mensagens) -> dict[tuple[str, str], str]:
    """Reduz as mensagens de UM turno a (nome, operação) → fase: solicitada → iniciada → desfecho do Resultado
    ('confirmado', 'recusado', 'indisponivel', 'falhou', 'nao_tentado', 'indeterminado'). Sem desfecho depois de
    "iniciada" (queda) = "indeterminado": começou e não se sabe o fim."""
    fases: dict[tuple[str, str], str] = {}
    for m in mensagens:
        if not isinstance(m, dict) or not isinstance(m.get("dado"), dict):
            continue
        d = m["dado"]
        chave = (str(d.get("nome") or ""), str(d.get("operacao") or ""))
        if m.get("tipo") == "operacao" and d.get("fase") in ("solicitada", "iniciada"):
            if not (d["fase"] == "solicitada" and fases.get(chave) not in (None, "solicitada")):
                fases[chave] = d["fase"]
        elif m.get("tipo") == "desfecho" and chave in fases:
            desfecho = str(d.get("desfecho") or "")
            fases[chave] = "indeterminado" if (desfecho == "pendente" and d.get("motivo") == "indeterminado") \
                else desfecho
    return fases


def encerrar_turno(fases: dict[tuple[str, str], str]) -> dict[tuple[str, str], str]:
    """Fim do turno sem desfecho: o que estava "iniciada" vira "indeterminado"; "solicitada" vira "nao_tentado"."""
    return {k: ("indeterminado" if v == "iniciada" else "nao_tentado" if v == "solicitada" else v)
            for k, v in fases.items()}


# ── pergunta "o que você consegue fazer?" (determinística) ──
def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower())
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).split())


_PERGUNTA_GERAL = re.compile(r"^(?:athena[, ]+)?(?:o que (?:voce|vc) (?:consegue|pode|sabe) fazer(?: agora| hoje)?|"
                             r"quais (?:sao )?(?:as )?suas capacidades(?: agora)?|"
                             r"o que (?:esta|ta) (?:ligado|habilitado|funcionando)(?: agora)?)\s*\??$")
_PERGUNTA_ESPECIFICA = [
    ("buscar_web", re.compile(r"(?:pesquisar|buscar|procurar|acessar|entrar) na internet|tem (?:acesso a )?internet")),
    ("ler_pagina", re.compile(r"ler (?:uma )?(?:pagina|site|link)")),
    ("status_do_pc", re.compile(r"(?:ver|ler|olhar) (?:o )?(?:estado|status|uso) do (?:meu )?(?:pc|computador)")),
    ("memoria", re.compile(r"(?:anotar|lembrar|guardar) (?:coisas|o que eu (?:digo|falo|pedir))")),
    ("tarefas", re.compile(r"(?:organizar|gerenciar|controlar) (?:minhas )?tarefas")),
    ("voz", re.compile(r"falar (?:em voz alta|comigo por voz)|ter voz")),
    ("microfone", re.compile(r"(?:me )?ouvir|usar o microfone")),
    ("tela", re.compile(r"ver (?:a )?(?:minha )?tela")),
    ("arquivos_pessoais", re.compile(r"(?:abrir|ler|ver) (?:os )?meus arquivos")),
    ("contas_externas", re.compile(r"(?:ler|ver|acessar) (?:o )?(?:meu )?(?:e-?mail|agenda|calendario)")),
    ("automacao", re.compile(r"controlar (?:o )?(?:meu )?(?:pc|computador)|clicar|digitar por mim")),
]
_PREFIXO_ESPECIFICA = re.compile(r"^(?:athena[, ]+)?(?:voce|vc) (?:consegue|pode|sabe|tem como)\s+")


def pergunta_de_capacidade(texto: object) -> str | None:
    """"geral" | id de uma capacidade | None. Só a pergunta INTEIRA conta (não um pedido para fazer)."""
    if not isinstance(texto, str):
        return None
    t = _norm(texto).strip()
    if _PERGUNTA_GERAL.match(t):
        return "geral"
    m = _PREFIXO_ESPECIFICA.match(t)
    if not m or not t.endswith("?"):
        return None                                      # "pesquisa na internet X" é pedido, não pergunta
    resto = t[m.end():].rstrip("? ")
    return next((cid for cid, p in _PERGUNTA_ESPECIFICA if p.fullmatch(resto) or p.match(resto)), None)


def _situacao(e: EstadoCapacidade) -> str:
    if not e.existe:
        return "não existe nesta versão"
    if e.observacao == "nao_ligada_nesta_versao":
        return "existe, mas ainda não está ligada nesta versão"
    if not e.habilitada:
        return "existe, mas está desligada nesta configuração"
    if e.autorizada == "nao":
        return "está ligada, mas não está liberada neste momento"
    if e.saude == "indisponivel":
        return "está ligada, mas indisponível agora"
    base = "posso tentar quando você pedir" if e.autorizada == POR_PEDIDO else "posso tentar agora"
    if e.saude in ("desconhecida", "nao_verificada"):
        base += " (não verifiquei se está funcionando)"
    if e.observacao == "so_laboratorio":
        base += "; só em modo de laboratório, sem a internet real"
    if e.observacao == "experimental":
        base += "; ainda é experimental"
    return base


def responder(alvo: str, estados: tuple[EstadoCapacidade, ...]) -> str:
    """Texto determinístico. Nunca diz que FEZ nada; "posso tentar" ≠ "vai dar certo"."""
    if alvo != "geral":
        e = next((x for x in estados if x.id == alvo), None)
        if e is None:
            return "Não sei responder sobre isso com segurança."
        return f"{e.nome[0].upper()}{e.nome[1:]}: {_situacao(e)}."
    linhas = [f"• {e.nome}: {_situacao(e)}" for e in estados if e.existe]
    nao = ", ".join(e.nome for e in estados if not e.existe)
    return ("Agora, do que existe em mim:\n" + "\n".join(linhas) + f"\nNão existe nesta versão: {nao}.\n"
            "Mesmo quando posso tentar, só digo que fiz depois que a operação confirmar.")
