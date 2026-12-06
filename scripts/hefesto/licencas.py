r"""
Operação Hefesto — licenças das dependências INSTALADAS (metadados locais; nada é baixado).

    <venv>\Scripts\python scripts/hefesto/licencas.py [--json saida.json]

Classifica cada pacote: permissiva (MIT, BSD, Apache-2.0, ISC, PSF, MPL-2.0 com cópia de arquivos), atenção
(LGPL/MPL: obrigações de redistribuição) ou REVISAR (GPL/AGPL, desconhecida ou sem metadado). É triagem, não parecer
jurídico: distribuição comercial exige conferir o texto da licença de cada pacote e as obrigações de aviso.
"""
from __future__ import annotations

import argparse
import importlib.metadata as md
import json
import re

PERMISSIVAS = re.compile(r"\b(MIT|BSD|Apache|ISC|PSF|Python Software Foundation|Unlicense|0BSD|Zlib)\b", re.I)
ATENCAO = re.compile(r"\b(LGPL|MPL|Mozilla|EPL)\b", re.I)
REVISAR = re.compile(r"\b(GPL|AGPL|SSPL|proprietary|commercial)\b", re.I)


def licenca(dist: md.Distribution) -> str:
    meta = dist.metadata
    expr = meta.get("License-Expression") or ""
    texto = (meta.get("License") or "").strip().splitlines()[0][:80] if meta.get("License") else ""
    classif = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or [] if c.startswith("License ::")]
    return expr or (" / ".join(classif)) or texto or "desconhecida"


def classe(lic: str) -> str:
    if REVISAR.search(lic) and not ATENCAO.search(lic):
        return "REVISAR"
    if ATENCAO.search(lic):
        return "atencao"
    if PERMISSIVAS.search(lic):
        return "permissiva"
    return "REVISAR"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()
    linhas = sorted(({"pacote": d.metadata["Name"], "versao": d.version, "licenca": (l := licenca(d)),
                      "classe": classe(l)} for d in md.distributions() if d.metadata["Name"]),
                    key=lambda x: (x["classe"] != "REVISAR", x["classe"] != "atencao", x["pacote"].lower()))
    if a.json:
        open(a.json, "w", encoding="utf-8").write(json.dumps(linhas, ensure_ascii=False, indent=1))
    for x in linhas:
        print(f"{x['classe']:<10} {x['pacote']:<22} {x['versao']:<12} {x['licenca']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
