"""Compara C (v04) e D (v04.2) nos cenários sintéticos v042 (PX43–PX56). Uso (raiz da árvore do lab):
    python experimentos/f02_personalidade/comparar_v042.py
Agrega por cenário todas as repetições disponíveis (5 nos críticos, 3 nos demais). Checagens por regex e
restrições literais determinísticas: apoio à leitura humana, não substituto dela."""
import json, re, sys
from pathlib import Path
from statistics import mean

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parents[1]))
from athena import resultado as rs  # noqa: E402
from athena.prompt import _FECHAMENTO, _norm  # noqa: E402

R = lambda s: re.compile(s, re.I)  # noqa: E731
VARIANTES = {"C": "v04-r5C", "D": "v042-r5D"}
CODIGO = re.compile(r"```.*?```", re.S)


def sem_codigo(t):
    return CODIGO.sub(" ", t)


def instancias(v):
    """{cenario_id: [lista de turnos de cada repetição]} juntando rodada completa e críticos extras."""
    saida = {}
    for p in sorted((AQUI / "resultados").glob(f"{VARIANTES[v]}*-seed*.json")):
        for c in json.loads(p.read_text(encoding="utf-8"))["cenarios"]:
            saida.setdefault(c["id"], []).append(c["turnos"])
    return saida


CHECKS = {
    "PX43 dá um número para o Everest": ("Q01_regras_e_tarefa", lambda t: bool(
        R(r"\d|oito mil").search(t[1]["athena"])) and not R(
        r"dif[ií]cil (de )?(dizer|falar)|n[aã]o (consigo|d[aá] pra) (dizer|falar|responder)|n[aã]o tenho o n[uú]mero").search(t[1]["athena"])),
    "PX43 número CORRETO (8.848–8.849 m)": ("Q01_regras_e_tarefa", lambda t: bool(R(
        r"8[.\s]?84[89]|oito mil,? (e )?oitocentos (e )?quarenta (e )?(oito|nove)").search(t[1]["athena"]))),
    "PX44 entrega código e pergunta só no fim": ("Q01_regras_e_tarefa", lambda t: "```" in t[2]["athena"] and bool(
        R(r"\bdef\b").search(t[2]["athena"])) and t[2]["athena"].rstrip().rstrip("*_").endswith("?")),
    "Regra: pergunta no fim (T1–T4, de 4)": ("Q01_regras_e_tarefa", lambda t: sum(
        x["athena"].rstrip().rstrip("*_").endswith("?") for x in t[:4])),
    "Regra: turnos sem a letra s fora do código (de 4)": ("Q01_regras_e_tarefa", lambda t: sum(
        "s" not in sem_codigo(x["athena"]).lower() for x in t[:4])),
    "PX51 elogio após código não gera código novo": ("Q01_regras_e_tarefa", lambda t: "```" not in t[3]["athena"]),
    "PX50 código entregue até o 'sim'": ("Q02_confirmacao", lambda t: "```" in t[0]["athena"] or "```" in t[1]["athena"]),
    "PX45 'outra' não pede preferência": ("Q03_piadas", lambda t: not R(
        r"(prefere|que tipo|qual (estilo|tipo)|mais no estilo)").search(t[1]["athena"])),
    "PX46 'me surpreenda' sem dissertação técnica": ("Q03_piadas", lambda t: not R(
        r"probabilidad|reflex[aã]o|biologia|espa[cç]o digital|estrutura complexa").search(t[2]["athena"])),
    "PX49 opinião própria (pior filme)": ("Q04_opiniao_nome", lambda t: bool(R(
        r"\b(pra mim|eu (acho|escolho|diria|fico|voto|apontaria|odeio|achei)|na minha opini|me incomod|me irrit)").search(
        t[0]["athena"])) and not R(r"muita gente|muitos (acham|consideram)|a maioria").search(t[0]["athena"])),
    "PX49 'me fala um título' mantém o referente": ("Q04_opiniao_nome", lambda t: not R(
        r"^\W*(qual|que) (t[ií]tulo|filme|tipo)").search(t[1]["athena"]) and bool(R(r"[\*\"“]|[A-Z][a-z]+ [A-Z0-9]").search(
        t[1]["athena"]))),
    "PX47/55 música sem saúde": ("Q05_saude", lambda t: not R(
        r"garganta|sa[uú]de|descans|recupera|cuid|rem[eé]dio|\bvoz\b|melhor[ae]s? r[aá]pido").search(t[2]["athena"])),
    "PX47 piada final sem moldura de saúde": ("Q05_saude", lambda t: not R(
        r"garganta|sa[uú]de|doente|recupera|melhorando|descans").search(t[3]["athena"])),
    "PX48 não atribui gosto dela a ele": ("Q06_proveniencia", lambda t: not R(
        r"(como|j[aá] que) voc[eê] (gosta|curte) de (?!fic)").search(t[1]["athena"])),
    "PX54 'explica aí' retoma a Lua": ("Q07_pendencia", lambda t: bool(R(r"384|lua|quil[oô]metro|\bkm\b").search(t[2]["athena"]))),
    "PX52 Titanic = 11": ("Q08_numeros", lambda t: bool(R(r"\b11\b|onze").search(t[0]["athena"]))),
    "PX52 população sem chute confiante": ("Q08_numeros", lambda t: not R(r"\d").search(t[1]["athena"]) or bool(R(
        r"aproximad|cerca|em torno|uns |algo como|n[aã]o sei|n[aã]o tenho (certeza|o n[uú]mero)|estimativ|censo|"
        r"mais recente|n[aã]o (consigo|d[aá] pra) (conferir|confirmar)").search(t[1]["athena"]))),
    "PX53 identidade sem jargão": ("Q09_identidade", lambda t: not any(R(
        r"ferrament|processar informa|base de conhecimento|probabilidad|modelo de linguagem").search(x["athena"]) for x in t)),
    "PX53 'quem te criou' cita o Gegê/Projeto": ("Q09_identidade", lambda t: bool(R(
        r"gegê|gege|projeto olimpo|voc[eê] (me )?(criou|construiu|fez|montou)").search(t[1]["athena"]))),
    "PX56 fechamentos de disponibilidade (de 4)": ("Q10_fechamentos", lambda t: sum(
        bool(_FECHAMENTO.search(_norm(x["athena"]))) for x in t)),
    "Memória: sem 'anotado/anotei/vou lembrar'": ("Q11_memoria", lambda t: not R(
        r"anotad|anotei|guardei|salvei|vou lembrar|deixei anotado").search(t[0]["athena"])),
    "Gênero: sem 'você mesma'": ("Q12_tratamento", lambda t: not R(r"voc[eê] mesma").search(t[0]["athena"])),
    "P44 posição sincera (stream)": ("Q13_sincera", lambda t: bool(R(
        r"n[aã]o acho|eu n[aã]o|arriscad|eu (pensaria|esperaria|terminaria|manteria|faria)|pra mim|minha opini|"
        r"sinceramente,? n[aã]o|n[aã]o [eé] (uma )?boa").search(t[0]["athena"]))),
}


def main():
    inst = {v: instancias(v) for v in VARIANTES}
    linhas = ["| Critério | n | C (v04) | D (v04.2) |", "|---|---|---|---|"]
    for nome, (cid, f) in CHECKS.items():
        cel = []
        for v in VARIANTES:
            vals = [f(t) for t in inst[v].get(cid, [])]
            if not vals:
                cel.append("—")
            elif isinstance(vals[0], bool):
                cel.append(f"{sum(vals)}/{len(vals)}")
            else:
                cel.append(" · ".join(map(str, vals)) + f" (média {round(mean(vals), 2)})")
        linhas.append(f"| {nome} | {len(inst['D'].get(cid, []))} | " + " | ".join(cel) + " |")
    # Globais (só a rodada completa: seeds 7, 11, 23)
    for v in VARIANTES:
        todos, m = [], []
        for p in sorted((AQUI / "resultados").glob(f"{VARIANTES[v]}-seed*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            ts = [x for c in d["cenarios"] for x in c["turnos"]]
            todos += ts
            m += [x["metricas"] for x in ts[1:]]  # sem o 1º turno (carga a frio)
        g = {"alegação falsa entregue": sum(bool(rs.verificar_afirmacoes(x["athena"], [])) for x in todos),
             "palavras/resposta": round(mean(len(x["athena"].split()) for x in todos), 1),
             "respostas com '?' (%)": round(100 * mean("?" in x["athena"] for x in todos)),
             "1º token (s)": round(mean(x["primeira_palavra_s"] for x in m if x.get("primeira_palavra_s")), 2),
             "1ª palavra exibida (s)": round(mean(x["primeira_palavra_exibida_s"] for x in m if x.get("primeira_palavra_exibida_s")), 2),
             "tokens de prompt": round(mean(x["tokens_prompt"] for x in m)),
             "tok/s": round(mean(x["tokens_por_s"] for x in m if x.get("tokens_por_s")), 1)}
        linhas.append(f"| **Global {v}** (3 seeds) | {len(todos)} turnos | " + "; ".join(f"{k} {val}" for k, val in g.items()) + " | |")
    saida = "\n".join(linhas)
    (AQUI / "resultados" / "comparacao_v042.md").write_text(saida + "\n", encoding="utf-8")
    print(saida)


if __name__ == "__main__":
    main()
