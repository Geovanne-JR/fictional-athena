"""
Valida um manifesto de reações ANTES de instalá-lo (laboratório de identidade visual; F12, docs/fenix/INTEGRACAO_AUDIOVISUAL.md).

    python scripts/audiovisual/validar_manifesto.py <manifesto.json> <pasta_do_acervo>

Usa o MESMO carregador do serviço (`athena.reacoes.carregar_manifesto`): o que passar aqui é o que o HUD vai ver.
Somente leitura: não copia, não instala, não muda nada. Saída: por expressão, quantos recursos valeram e para onde
ela cai quando não tem arte (alternativas); depois os diagnósticos (códigos, nunca conteúdo). Código 0 = sem
diagnóstico; 1 = há entradas descartadas; 2 = uso errado.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from athena import reacoes  # noqa: E402


def relatorio(manifesto: Path, acervo: Path) -> tuple[str, int]:
    m = reacoes.carregar_manifesto(manifesto, acervo)
    linhas = []
    for id_ in reacoes.IDS:
        recursos = m.recursos.get(id_, ())
        tipos = ", ".join(sorted({r.tipo for r in recursos})) or "—"
        cai = " → ".join(m.alternativas.get(id_, ())) or "ilustração embutida"
        linhas.append(f"{id_:<12} recursos: {len(recursos)} ({tipos}); sem arte cai em: {cai}")
    linhas.append(f"transição: {m.transicao_ms} ms")
    linhas.append("diagnósticos: " + (", ".join(m.diagnosticos) if m.diagnosticos else "nenhum"))
    return "\n".join(linhas), 1 if m.diagnosticos else 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print(__doc__)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    texto, codigo = relatorio(Path(argv[0]), Path(argv[1]))
    print(texto)
    return codigo


if __name__ == "__main__":
    raise SystemExit(main())
