# Evidências de teste e revisão (F01.1 e F01.2) — resumo

| Marco | Árvore | Suíte integral (Bubblewrap, sem rede, dados sintéticos) |
|---|---|---|
| Base | `dc4c8cd` | 272 aprovados (Central de Preparação) |
| F01.1 r1 → r4 | … `eb3eb97` | 532 → 623 → 668 → 728 aprovados, 0 falhas |
| F01.1 r5 (Etapa A) | `3a966b3f` | liberada tecnicamente pela revisão independente; 753 (execução de desenvolvimento) |
| F01.2 (Etapa B) | `1fc13f39` | 798 aprovados |
| F01.2 r2 | `d866e519` | 826 aprovados; reteste independente encerrou I3 e I7, deixou I5 e I6/I8 abertos |
| **F01.2 r3** | **`9e5a7762`** | **828 aprovados, 0 falhas, 4 avisos de dependências** (relatado pelo implementador da r3; as duas regressões novas falharam na r2) |

Em todas as rodadas, os 4 avisos são deprecações de bibliotecas (starlette, urllib3/SOCKS, websockets, uvicorn).

## Sondas antes/depois (`sondas/`)
| Sonda | Antes | Depois |
|---|---|---|
| `r4.py`: exclusão entre cláusulas, DNS após encerrar, efeito perdido na extração | 5 defeitos (r3) | 0 (r4) |
| `r5.py`: resolver direto, identificador composto, contagem do cache | 3 defeitos (r4) | 0 (r5) |
| `p2.py`: I3 origem independente, I5 entrega × esquecimento, I6/I8 obrigação de limpeza, I7 segredo entre campos | 4 defeitos (Etapa B) | 0 (r2) |

Uso: `python -I sondas/<sonda>.py <raiz-da-árvore>`, com o `.venv` do projeto. Não usam rede nem dado real.

## Pareceres
Os pareceres do revisor independente (Codex) foram registrados nas propostas F-ADR (`docs/decisoes/propostas/`, seções r2 a r5 e a revisão da F01.2). A auditoria do Bob ainda **não** foi feita.
