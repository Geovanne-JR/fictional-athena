"""
F09.2 (EXPERIMENTAL, desligada por padrão; F-ADR-011, propostas Claude × Codex) — competências de UMA Athena.

Uma competência é só um PERFIL DE APRESENTAÇÃO: uma diretiva curta no bloco `[contexto]` do turno, escolhida pelo
Cognitive Router existente (`roteador.competencia_candidata`). Ela:
- E1 não muda a identidade (o system prompt estático é o mesmo; a diretiva diz COMO ajudar, nunca QUEM ela é);
- E2 não muda permissões (as ferramentas e a `PoliticaTurno` do turno ficam EXATAMENTE como estavam — Codex: recortar
  também é modificar);
- E3 vem depois do Privacy Core (memória, tarefas, captura e consulta são decididas antes e não mudam);
- E4 é determinística e explicável; na dúvida, "conversa" (nenhuma diretiva).
Nada aqui chama o modelo, abre rede ou guarda estado.
"""
from __future__ import annotations

import re

from . import lexico, roteador

# Material COLADO (bloco de código, rastro de erro, log) não é o pedido: não escolhe o modo de ajudar (Codex).
_BLOCO = re.compile(r"```.*?(?:```|\Z)", re.S)
_LINHA_COLADA = re.compile(r"(?m)^(?:\s+File \".*|Traceback .*|\s{4,}\S.*|\w+(?:Error|Exception)\b.*|"
                           r"[^\w\s]{0,3}\s*\d{2}:\d{2}(?::\d{2})?.*|.*[{};]\s*)$")
MAX_PEDIDO = 400       # só o começo da mensagem conta (pedido curto + material longo colado depois)


def _so_o_pedido(texto: str) -> str:
    return _LINHA_COLADA.sub(" ", _BLOCO.sub(" ", texto))[:MAX_PEDIDO]

# Texto curto (~40–60 tokens cada): vai no [contexto], não no system (o cache KV do prefixo fica intacto).
DIRETIVAS: dict[str, str] = {
    "pesquisa": ("modo de ajuda: pesquisa. Responda com o que os resultados sustentam, cite as referências "
                 "numeradas que existirem e diga claramente o que não foi encontrado ou não pôde ser conferido."),
    "programacao": ("modo de ajuda: programação. Explique passo a passo, aponte o trecho relevante, separe fato "
                    "observado de hipótese e não diga que executou, instalou ou alterou código — você não fez isso."),
    "estudos": ("modo de ajuda: estudos. Comece pelo essencial, dê um exemplo curto e termine com uma pergunta "
                "simples para conferir o entendimento; não despeje o conteúdo todo de uma vez."),
    "planejamento": ("modo de ajuda: planejamento. Organize em etapas curtas com próximos passos concretos; são "
                     "SUGESTÕES: não diga que criou tarefa, lembrete ou compromisso (isso só acontece quando ele "
                     "pede explicitamente)."),
}
assert set(DIRETIVAS) == set(roteador.COMPETENCIAS) - {"conversa"}


def escolher(texto: str) -> str:
    """Id da competência para o texto (ou "conversa"). Léxico indisponível/erro → "conversa"."""
    try:
        return roteador.competencia_candidata(lexico.analisar(_so_o_pedido(texto)))
    except Exception:  # noqa: BLE001 — sem análise, sem diretiva (o turno segue igual)
        return "conversa"


def diretiva(competencia: str) -> str:
    return DIRETIVAS.get(competencia, "")
