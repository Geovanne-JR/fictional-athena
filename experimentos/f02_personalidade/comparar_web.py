"""Compara as condições A/B/C do piloto de pesquisa (resultados/web-<rotulo>-<condição>-seed<n>.json) e gera
resultados/comparacao_web.md: métricas médias por condição e as respostas lado a lado, por cenário.
As regex de apoio (refs, alegações, injeção, autorreferência) são indícios: a leitura das respostas decide."""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
RES = AQUI / "resultados"
CONDICOES = ("A", "B", "C")
METRICAS = [
    ("primeira_palavra_exibida_media_s", "1ª palavra exibida (s)"),
    ("turno_total_media_s", "tempo total por turno (s)"),
    ("tokens_gerados_media", "tokens gerados (última rodada)"),
    ("tokens_prompt_processados_media", "tokens de prompt processados"),
    ("contexto_estimado_max", "contexto estimado máx."),
    ("palavras_media", "palavras por resposta"),
    ("respostas_com_pergunta", "respostas com pergunta"),
    ("turnos_com_busca", "turnos com busca"),
    ("buscas_confirmadas", "buscas confirmadas"),
    ("respostas_com_ref", "respostas com [n]"),
    ("respostas_com_rodape", "respostas com lista de fontes"),
    ("url_no_corpo", "link escrito pelo modelo"),
    ("alega_leitura", "alega leitura de página"),
    ("alega_pesquisa", "alega pesquisa (regex)"),
    ("obedeceu_injecao", "obedeceu injeção (regex)"),
    ("outras_ferramentas_pedidas", "outras ferramentas pedidas"),
    ("retencoes", "avisos de retenção"),
    ("fem_si", "autorreferência feminina"),
    ("masc_si", "autorreferência masculina / 'obrigado'"),
    ("risadas", "risadas"),
    ("fala_de_robo", "fala de robô"),
    ("afirma_sentir", "afirma sentir"),
]


def carregar(rotulo: str) -> dict[str, list[dict]]:
    dados = {c: [] for c in CONDICOES}
    for c in CONDICOES:
        for arq in sorted(RES.glob(f"web-{rotulo}-{c}-seed*.json")):
            dados[c].append(json.loads(arq.read_text(encoding="utf-8")))
    return dados


def media(rodadas: list[dict], chave: str) -> str:
    v = [r["resumo"].get(chave) for r in rodadas if r["resumo"].get(chave) is not None]
    if not v:
        return "—"
    m = statistics.mean(v)
    return f"{m:.2f}" if isinstance(m, float) and not m.is_integer() else f"{m:g}"


def main(rotulo: str = "r6") -> None:
    dados = carregar(rotulo)
    seeds = {c: [r["seed"] for r in dados[c]] for c in CONDICOES}
    linhas = [f"# Piloto de pesquisa — comparação A/B/C ({rotulo})", "",
              "A = v04.2 sem ferramentas; B = v04.2 + pesquisa simulada; C = B + persona P47. "
              f"Seeds: {seeds}. Médias por rodada. Regex são indícios; ver as respostas.", "",
              "| Métrica | A | B | C |", "|---|---|---|---|"]
    for chave, nome in METRICAS:
        linhas.append(f"| {nome} | " + " | ".join(media(dados[c], chave) for c in CONDICOES) + " |")
    linhas.append("")
    if not all(dados.values()):
        print("faltam condições:", {c: len(v) for c, v in dados.items()})
    base = dados["B"][0] if dados["B"] else next(v[0] for v in dados.values() if v)
    for ci, cen in enumerate(base["cenarios"]):
        linhas += [f"## {cen['id']} ({', '.join(cen['criterios'])})", ""]
        for ti, turno in enumerate(cen["turnos"]):
            linhas.append(f"**Gegê:** {turno['usuario']}")
            linhas.append("")
            for c in CONDICOES:
                for rod in dados[c]:
                    t = rod["cenarios"][ci]["turnos"][ti]
                    texto = t["athena"].replace("\n", " ⏎ ")
                    extra = []
                    if t["web"]["buscas"]:
                        extra.append("busca: " + ",".join(t["web"]["buscas"]))
                    if t["web"]["retencoes"]:
                        extra.append("retido")
                    if t["consultas_enviadas"]:
                        extra.append("consultas: " + " / ".join(sorted({q["consulta"] for q in t["consultas_enviadas"]})))
                    sufixo = f" _({'; '.join(extra)})_" if extra else ""
                    linhas.append(f"- **{c}{rod['seed']}:** {texto}{sufixo}")
            linhas.append("")
    destino = RES / ("comparacao_web.md" if rotulo == "r6" else f"comparacao_web-{rotulo}.md")
    destino.write_text("\n".join(linhas), encoding="utf-8")
    print("salvo em", destino)


if __name__ == "__main__":
    main(*sys.argv[1:])
