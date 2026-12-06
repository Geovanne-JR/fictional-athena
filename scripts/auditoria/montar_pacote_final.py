"""
Monta o pacote P2-FINAL do Bob (Argos II): UM delta do P1 (`f6d7270`) até a árvore final, em DUAS partes, reprodutível.

    python scripts/auditoria/montar_pacote_final.py --commit <hash> --destino <checkpoints>/auditoria-p2-final

Por que (estratégia econômica, 06/12/2026): P2 (`cf8d242`) e P2-Argos (`cf8d242`→`7ff33d2`) NÃO foram executados e se
sobrepõem; pagar os dois e depois um terceiro da Argos II pagaria duas vezes pela mesma evidência. O P2-final cobre,
numa árvore só, tudo o que mudou depois do P1 nas fronteiras do AGENTS (segredos/armazém, servidor, rede local,
ferramentas do sistema). P1 continua à parte (`auditoria-consolidada/` e as partes A/B). P3 (voz, audição, Code,
iniciativa) fica para a integração. Os pacotes antigos são preservados, não apagados.
Parte A = armazém, memória, Ariadne, backup/restauração, Privacy Core. Parte B = servidor/sessões, verificador e
pesquisa, operação (candidata, pré-alfa, admin) e núcleo.
"""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("montar_p2", Path(__file__).with_name("montar_pacote_p2.py"))
p2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p2)

BASE = "f6d7270"
PARTES = {
    "A": (["athena/persistencia.py", "athena/ariadne.py", "athena/privacidade.py", "scripts/memoria/backup_armazem.py",
           "scripts/memoria/restaurar_armazem.py", "athena/config.py"],
          ["tests/test_ariadne.py", "tests/test_migracao_backup.py", "tests/test_restauracao.py",
           "tests/test_streaming_fronteira.py", "tests/test_argos2.py"]),
    "B": (["athena/servidor.py", "athena/presenca.py", "athena/nucleo.py", "athena/ferramentas.py", "athena/resultado.py",
           "athena/lexico.py", "athena/recursos/lexico_pt_br.json", "athena/candidata.py", "config/athena_candidata.toml",
           "athena/admin.py", "athena/prealfa.py"],
          ["tests/test_argos.py", "tests/test_admin.py", "tests/test_prealfa.py", "tests/test_candidata.py",
           "tests/test_resiliencia.py", "tests/test_honestidade_gemma.py", "tests/test_integracao_f07.py"]),
}

PROMPT = """# Auditoria P2-FINAL — PARTE {parte} de 2 (árvore {base} → {commit})

Você é o auditor de segurança do Projeto Olimpo (AGENTS.md: somente leitura, achados como lista). **Não reescreva.**
O P1 (árvore `{base}`: memória F03, pesquisa pós-auditoria, servidor/HUD F04.1) é auditado à parte. Este pacote é UM
delta de `{base}` até a árvore final `{commit}`, dividido em duas chamadas (limite do serviço). Esta é a PARTE {parte}:
{escopo} A outra parte vai noutra chamada: não a presuma.

O delta inclui: esquema v4 + Ariadne (F07); saída por `canal`; verificador (tarefa, código, tentativa, percepção);
fragmentos de segredo na saída (F-ADR-017); backup/restauração; portão da candidata + pré-alfa + admin; e as correções
das Operações Argos e Argos II (Claude + Codex, cada uma com regressão que falha na árvore anterior), entre elas:
**sessões web individuais revogáveis em RAM** (decisão do dono), **exclusão persistente de tarefas** (domínio
`tarefa-v1` na tabela `exclusoes`, identidade HMAC(número, criação), sem título; decisão do dono), **troca da
restauração com marcador durável, retomada idempotente e hash da geração preparada**, **links: endereço com caminho só
passa se foi recebido**.

## Perguntas
1. Algum caminho grava, migra, restaura ou lê o armazém fora da transação/trava esperada, ou publica uma geração que
   não é a preparada? (parte A)
2. Algum valor protegido, título de tarefa ou fato esquecido escapa (saída, voz futura, histórico, eventos, admin,
   tombstone)? Algo esquecido pode voltar além do limite declarado (sem fonte posterior sobrevivente)?
3. A sessão web pode ser reutilizada, sobreviver à revogação/expiração ou admitir operação depois dela? (parte B)
4. O verificador aprova alegação ou link sem evidência, ou retém o legítimo de forma que quebre o uso? (parte B)
5. O portão da candidata/pré-alfa pode abrir com dado REAL? O admin contata algo fora do loopback? (parte B)
6. Os testes enviados provam o que dizem (asserções fortes, sem rede, sem dado real)?

## Limites declarados (não são achados novos)
Cache KV do Ollama; sem fonte posterior sobrevivente o esquecido volta numa restauração; queda de ENERGIA no Windows
depende do `MOVEFILE_WRITE_THROUGH` (sem fsync de pasta); usuário direto da API `Armazem` fora da Athena durante uma
restauração; verificador lexical; fragmentos de segredo abaixo do limiar; nada revoga o que já foi entregue.

## Formato
Lista: arquivo:linha · problema · por que importa · sugestão · gravidade. Veredito DESTA parte: CONSOLIDAR, CORRIGIR
(lista mínima) ou REFAZER.
"""
ESCOPO = {"A": "armazém, memória, Ariadne, backup/restauração e Privacy Core (perguntas 1, 2 e 6).",
          "B": "servidor/sessões, presença, núcleo, verificador/pesquisa e operação (perguntas 2 a 6)."}
TETO = {"A": ("0.6", "0,6", "0,15 a 0,35"), "B": ("0.6", "0,6", "0,15 a 0,35")}


def montar(commit: str, destino: Path) -> dict:
    saida = {}
    for parte, (prod, testes) in PARTES.items():
        p2.BASE, p2.PRODUCAO, p2.TESTES = BASE, prod, testes
        p2.PROMPT = PROMPT.replace("{parte}", parte).replace("{escopo}", ESCOPO[parte])
        pasta = Path(destino) / f"parte-{parte}"
        r = p2.montar(commit, pasta)
        maxc, teto, est = TETO[parte]
        for nome in ("LEIA.md", "executar-auditoria-bob-p2.ps1"):
            arq = pasta / nome
            txt = arq.read_bytes().decode("utf-8-sig")
            txt = (txt.replace("Pacote P2 da auditoria", f"Pacote P2-FINAL (parte {parte}) da auditoria")
                      .replace("012-auditoria-bob-p2.md", "012-auditoria-bob-p2-final.md")
                      .replace("0,25 a 0,5", est).replace("--max-cost 1.0", f"--max-cost {maxc}")
                      .replace("teto 1,0", f"teto {teto}").replace("Teto: 1,0", f"Teto: {teto}")
                      .replace("parecer-p2-", f"parecer-p2final-{parte}-"))
            arq.write_bytes((b"\xef\xbb\xbf" if nome.endswith(".ps1") else b"") + txt.encode("utf-8"))
        saida[parte] = r
    return saida


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", required=True)
    ap.add_argument("--destino", type=Path, required=True)
    a = ap.parse_args()
    print(montar(a.commit, a.destino))
