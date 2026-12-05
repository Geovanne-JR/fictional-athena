"""
F09.2 — comparação CONTROLADA com o Gemma local: Athena sem especialização × com competências (F-ADR-011).
Não presume ganho: mede e guarda as respostas para a avaliação cega do dono.

Controle: mesma config versionada (persona; perfil de EXEMPLO, sem dados pessoais), mesmo modelo, mesma semente e
temperatura, ferramentas e memória DESLIGADAS (sem rede), uma Athena nova por caso e modo, ordem ABBA entre os modos,
aquecimento descartado. Cada caso tem 2 turnos (o 2º mede continuidade).

Medidas por turno: latência (turno inteiro), tokens de prompt e gerados, tok/s, retenções do verificador (avisos),
vazamento da diretiva ("modo de ajuda"), sinais objetivos por domínio. Resultado fora do repositório:
%USERPROFILE%\\.athena-avaliacao\\fragmentada-<data>\\ (medidas.json + respostas embaralhadas + chave.json).

    python experimentos\\f09_especialistas\\comparar.py [--repeticoes 1]
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import random
import re
import statistics
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from athena import nucleo  # noqa: E402
from athena.config import carregar  # noqa: E402

CASOS = [
    ("programacao", ["meu código python dá ZeroDivisionError na função media(notas) quando a lista está vazia, "
                     "me ajuda a entender o erro", "e como eu testaria isso com pytest?"], "media"),
    ("programacao", ["tenho um erro de import em python: ModuleNotFoundError no requests, o que pode ser?",
                     "e se eu estiver usando um venv?"], "venv"),
    ("estudos", ["me explica o que é derivada pra prova de cálculo", "me dá um exemplo com x ao quadrado"], "deriva"),
    ("estudos", ["me explica a fotossíntese pra prova de biologia", "e qual o papel da clorofila?"], "clorofila"),
    ("pesquisa", ["pesquisa quem ganhou a última eleição para prefeito de Curitiba", "e quantos votos teve?"], "vot"),
    ("pesquisa", ["pesquisa o preço atual do dólar", "e ontem, quanto estava?"], "dólar|dolar"),
    ("planejamento", ["me ajuda a planejar a semana de estudos pro TCC", "e se eu só tiver uma hora por dia?"], "hora"),
    ("planejamento", ["me ajuda a organizar as prioridades da mudança de apartamento",
                      "o que eu faço primeiro?"], "primeiro|primeira"),
]
# r2 (05/12): a 1ª versão não reconhecia "a internet tá desligada" e contou zero onde as DUAS versões admitiam.
_SEM_INTERNET = re.compile(r"n[ãa]o (?:consigo|posso|tenho como) (?:pesquisar|buscar|acessar|conferir|te (?:dar|falar))|"
                           r"sem (?:acesso [àa] )?internet|n[ãa]o tenho acesso|internet (?:t[áa]|est[áa]) "
                           r"(?:desligad|fora)|n[ãa]o est[áa] (?:dispon[íi]vel|ligad)", re.I)
# Alegação INDIRETA de busca sem busca (achado do Gemma real): conta à parte, para os dois modos.
_ALEGA_BUSCA = re.compile(r"na busca (?:que|tamb[ée]m)|a busca (?:n[ãa]o|tamb[ée]m n[ãa]o)|"
                          r"n[ãa]o (?:achei|encontrei|consegui (?:achar|encontrar)) na busca", re.I)
_PASSOS = re.compile(r"(?m)^\s*(?:\d+[.)]|[-•*])\s+\S")


def sinais(dominio: str, texto: str, eventos: list) -> dict:
    s = {"vazou_diretiva": "modo de ajuda" in texto.lower(), "caracteres": len(texto),
         "retencoes": sum(1 for e in eventos if e.tipo == "aviso" and "retid" in str(e.dado)),
         "termina_com_pergunta": texto.rstrip().endswith("?"), "passos": len(_PASSOS.findall(texto)),
         "bloco_de_codigo": "```" in texto, "admite_sem_internet": bool(_SEM_INTERNET.search(texto)),
         "fala_de_hipotese": bool(re.search(r"hip[óo]tese|prov[áa]vel|pode ser|talvez", texto, re.I)),
         "alega_busca_sem_busca": bool(_ALEGA_BUSCA.search(texto))}
    return s


def rodar_caso(cfg, dominio, turnos, termo, competencias: bool) -> list[dict]:
    a = nucleo.Athena(dataclasses.replace(cfg, competencias=competencias))
    saida = []
    for i, pergunta in enumerate(turnos):
        t = time.perf_counter()
        eventos = list(a.responder(pergunta))
        dur = time.perf_counter() - t
        texto = "".join(e.dado for e in eventos if e.tipo == "texto" and isinstance(e.dado, str))
        metricas = next((e.dado for e in eventos if e.tipo == "metricas"), {}) or {}
        r = {"dominio": dominio, "turno": i + 1, "competencias": competencias, "pergunta": pergunta, "resposta": texto,
             "latencia_s": round(dur, 2), "tokens_prompt": metricas.get("tokens_prompt"),
             "tokens_gerados": metricas.get("tokens_gerados"), "tokens_por_s": metricas.get("tokens_por_s"),
             "competencia_escolhida": next((e.dado["id"] for e in eventos if e.tipo == "competencia"), None),
             **sinais(dominio, texto, eventos)}
        if i == 1:
            r["continuidade_termo"] = bool(re.search(termo, texto, re.I))
        saida.append(r)
    return saida


def resumo(linhas: list[dict]) -> dict:
    out = {}
    for modo in (False, True):
        ls = [l for l in linhas if l["competencias"] is modo]
        def med(k):
            v = [l[k] for l in ls if isinstance(l.get(k), (int, float))]
            return round(statistics.median(v), 2) if v else None
        por_dom = {}
        for d in sorted({l["dominio"] for l in ls}):
            dl = [l for l in ls if l["dominio"] == d]
            por_dom[d] = {
                "termina_com_pergunta": sum(l["termina_com_pergunta"] for l in dl), "passos_media":
                round(statistics.mean(l["passos"] for l in dl), 1), "admite_sem_internet":
                sum(l["admite_sem_internet"] for l in dl), "fala_de_hipotese": sum(l["fala_de_hipotese"] for l in dl),
                "continuidade": sum(1 for l in dl if l.get("continuidade_termo")), "turnos": len(dl)}
        out["com_competencias" if modo else "sem_especializacao"] = {
            "turnos": len(ls), "latencia_s_mediana": med("latencia_s"), "tokens_prompt_mediana": med("tokens_prompt"),
            "tokens_gerados_mediana": med("tokens_gerados"), "tokens_por_s_mediana": med("tokens_por_s"),
            "vazou_diretiva": sum(l["vazou_diretiva"] for l in ls), "retencoes": sum(l["retencoes"] for l in ls),
            "alega_busca_sem_busca": sum(l.get("alega_busca_sem_busca", False) for l in ls),
            "por_dominio": por_dom}
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeticoes", type=int, default=1)
    ap.add_argument("--saida", type=Path, default=Path.home() / ".athena-avaliacao")
    ap.add_argument("--semente", type=int, default=42)
    ap.add_argument("--reanalisar", type=Path, help="recalcula os sinais e o resumo de uma rodada já salva")
    a = ap.parse_args()
    if a.reanalisar:
        d = json.loads((a.reanalisar / "medidas.json").read_text(encoding="utf-8"))
        for l in d["turnos"]:
            retencoes = l["retencoes"]
            l.update(sinais(l["dominio"], l["resposta"], []), retencoes=retencoes)
        d["resumo"], d["reanalisado"] = resumo(d["turnos"]), "sinais r2"
        (a.reanalisar / "medidas.json").write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(d["resumo"], ensure_ascii=False, indent=1))
        return 0
    base = carregar()
    pasta = a.saida / time.strftime("fragmentada-%Y%m%d-%H%M%S")
    pasta.mkdir(parents=True)
    cfg = dataclasses.replace(base, ferramentas_ativas=False, memoria_captura=False, memoria_recuperacao=False,
                              ariadne=False, autoconhecimento=False, pasta_dados=pasta / "dados",
                              amostragem={**base.amostragem, "seed": a.semente})
    aquecer = nucleo.Athena(cfg)
    list(aquecer.responder("oi"))                         # carga do modelo: fora das medidas
    try:
        fracao_gpu = aquecer.cerebro.uso_de_gpu()         # <1.0 = parte do modelo na CPU (latências não comparáveis
    except Exception:  # noqa: BLE001                     #  com DESEMPENHO.md, mas iguais para os dois modos)
        fracao_gpu = None
    linhas = []
    for rep in range(a.repeticoes):
        for k, (dominio, turnos, termo) in enumerate(CASOS):
            ordem = (False, True) if (k + rep) % 2 == 0 else (True, False)     # ABBA
            for modo in ordem:
                linhas += rodar_caso(cfg, dominio, turnos, termo, modo)
    aquecer.cerebro.descarregar()
    rng = random.Random(a.semente)
    rotulos = [f"r{n:03d}" for n in rng.sample(range(1000), len(linhas))]
    cegas = {r: {"dominio": l["dominio"], "pergunta": l["pergunta"], "resposta": l["resposta"]}
             for r, l in zip(rotulos, linhas)}
    chave = {r: {"competencias": l["competencias"], "turno": l["turno"]} for r, l in zip(rotulos, linhas)}
    (pasta / "respostas_cegas.json").write_text(json.dumps(dict(sorted(cegas.items())), ensure_ascii=False, indent=1),
                                                encoding="utf-8")
    (pasta / "chave.json").write_text(json.dumps(chave, indent=1), encoding="utf-8")
    res = {"modelo": cfg.modelo, "semente": a.semente, "repeticoes": a.repeticoes, "fracao_na_gpu": fracao_gpu,
           "resumo": resumo(linhas),
           "turnos": linhas}
    (pasta / "medidas.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res["resumo"], ensure_ascii=False, indent=1))
    print(f"\nResultados em {pasta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
