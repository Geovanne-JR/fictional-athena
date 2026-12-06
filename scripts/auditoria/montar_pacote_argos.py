"""
Monta o pacote "P2-Argos" do Bob: o DELTA da Operação Argos sobre a árvore do P2 (cf8d242), reprodutível byte a byte.

    python scripts/auditoria/montar_pacote_argos.py --commit <hash> --destino <checkpoints>/auditoria-argos

Complementa (não repete) P1 (`f6d7270`) e P2 (`cf8d242`): só os arquivos que a Argos mudou nas fronteiras auditadas e a
pergunta de terceira perspectiva sobre os 4 achados ainda ABERTOS. Nada é enviado; a execução é do Gegê.
"""
from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("montar_p2", Path(__file__).with_name("montar_pacote_p2.py"))
p2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p2)

BASE = "cf8d242"
PRODUCAO = ["athena/ariadne.py", "athena/nucleo.py", "athena/ferramentas.py", "athena/resultado.py",
            "athena/recursos/lexico_pt_br.json", "athena/servidor.py", "athena/presenca.py", "athena/admin.py",
            "athena/candidata.py", "athena/prealfa.py"]
TESTES = ["tests/test_argos.py", "tests/test_prealfa.py"]

PROMPT = """# Auditoria P2-Argos — terceira perspectiva sobre a Operação Argos (árvore {base} → {commit})

Você é o auditor de segurança do Projeto Olimpo (AGENTS.md: somente leitura, achados como lista). **Não reescreva.**
P1 (`f6d7270`) e P2 (`{base}`) são auditados à parte: NÃO os refaça. A Operação Argos (Claude + Codex) investigou o
sistema inteiro e corrigiu 16 achados reproduzidos (cada teste em `tests/test_argos.py` falha na árvore original e
passa na corrigida). Aqui está SÓ o delta nas fronteiras auditadas e 4 achados abertos.

## Correções no delta (confira no diff)
ARG-01 número de tarefa monotônico · ARG-02 retomar por número só abertas · ARG-05 executor recusa tudo com turno
encerrado · ARG-06 busca sem fonte verificável = FALHOU · ARG-07 "tentei" exige envio além de DNS · ARG-09 pré-alfa
exige isolamento sempre · ARG-10/11 diagnóstico do Ollama (status HTTP, httpx ausente) · ARG-12 presença confere
turno/sessão antes de trocar a instância da voz · ARG-13 servidor avisa ao liberar a trava · ARG-14 categoria
`percepcao` no verificador · ARG-15 motivo verdadeiro da recusa da memória · ARG-16 vigência reconferida antes de
escrever tarefa/fato.

## Perguntas
1. Alguma correção NÃO fecha o cenário que diz fechar, ou abre outro (regressão em núcleo/servidor/armazém)?
2. **ARG-28 (aberto):** o cookie web é HMAC(token, constante): "sair" só apaga no navegador; o valor vale até o token
   mudar e o WebSocket aberto segue autorizado. Qual a menor correção adequada para um servidor pessoal em 127.0.0.1
   publicado por Tailscale: sessões em RAM, "geração" persistida, ou aceitar com documentação? Riscos de cada uma.
3. **ARG-24 (aberto):** queda entre mover a geração atual e publicar a nova, seguida de abertura do armazém, cria banco
   vazio e a nova restauração ignora os tombstones da geração guardada. O marcador durável de troca proposto basta?
4. **ARG-22 (aberto):** links explícitos são aprovados quando o DOMÍNIO apareceu nos resultados (caminho inventado
   passa). Comparar URL canônica completa é seguro sem retenção excessiva?
5. **ARG-25 (aberto, decisão do dono):** restaurar backup devolve TAREFAS apagadas (só fatos têm tombstone). Isso é
   risco de privacidade que exige tombstone de tarefa, ou semântica aceitável de restauração com aviso?

## Formato
Lista: arquivo:linha · problema · por que importa · sugestão · gravidade. Para 2–5, uma recomendação com motivo.
Feche com veredito: CONSOLIDAR, CORRIGIR (lista mínima) ou REFAZER.
"""


def montar(commit: str, destino: Path) -> dict:
    p2.BASE, p2.PRODUCAO, p2.TESTES = BASE, PRODUCAO, TESTES
    p2.PROMPT = PROMPT
    r = p2.montar(commit, destino)
    # o LEIA/PS1 do montador do P2 servem; renomeia os textos que citam "P2" para não confundir os pacotes
    for nome in ("LEIA.md", "executar-auditoria-bob-p2.ps1"):
        arq = destino / nome
        txt = arq.read_bytes().decode("utf-8-sig")
        txt = (txt.replace("Pacote P2 da auditoria", "Pacote P2-ARGOS da auditoria")
                  .replace("012-auditoria-bob-p2.md", "013-auditoria-bob-argos.md")
                  .replace("estimativa 0,25 a 0,5", "estimativa 0,1 a 0,25").replace("Estimativa: 0,25 a 0,5",
                                                                                  "Estimativa: 0,1 a 0,25")
                  .replace("--max-cost 1.0", "--max-cost 0.5").replace("teto 1,0", "teto 0,5")
                  .replace("Teto: 1,0", "Teto: 0,5").replace("parecer-p2-", "parecer-argos-"))
        arq.write_bytes((b"\xef\xbb\xbf" if nome.endswith(".ps1") else b"") + txt.encode("utf-8"))
    return r


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", required=True)
    ap.add_argument("--destino", type=Path, required=True)
    a = ap.parse_args()
    print(montar(a.commit, a.destino))
