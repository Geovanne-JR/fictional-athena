"""
Divide o pacote P1 (auditoria consolidada, árvore f6d7270) em DUAS chamadas menores, sem alterar o original.

    python scripts/auditoria/dividir_p1.py <checkpoints>/auditoria-consolidada <checkpoints>/auditoria-consolidada-partes

Motivo (06/12/2026): o pacote inteiro (333 mil caracteres com o prompt de sistema do Bob, ~119–137 mil tokens pela
proporção das auditorias anteriores) falhou DUAS vezes no servidor do Bob antes de qualquer resposta, com custo 0
(registro local do Bob). As auditorias que deram certo tinham 82–96 mil tokens. Hipótese: limite de contexto.
Parte A = PROMPT + memória F03 (seção 1). Parte B = PROMPT + pesquisa pós-auditoria (seção 2) + servidor/HUD (seção 3).
Os trechos são copiados BYTE A BYTE da entrada original (mesmos marcadores); só a nota da divisão é nova.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

NOTA = {
    "A": ("[NOTA DA DIVISÃO] Esta é a PARTE A de 2 do pacote consolidado (o inteiro excedeu o limite do serviço). Aqui "
          "está SÓ a seção 1 (memória F03: itens 1–7 e 9 do resumo). A seção 2 (pesquisa pós-auditoria) e a seção 3 "
          "(servidor/HUD, item 8) vão na PARTE B, noutra chamada: não as presuma nem as avalie aqui. Responda às "
          "perguntas no que couber a esta parte e dê o veredito desta parte."),
    "B": ("[NOTA DA DIVISÃO] Esta é a PARTE B de 2 do pacote consolidado (o inteiro excedeu o limite do serviço). Aqui "
          "estão SÓ a seção 2 (pesquisa pós-auditoria) e a seção 3 (servidor/HUD, item 8 do resumo). A seção 1 "
          "(memória F03) foi na PARTE A, noutra chamada: não a presuma nem a avalie aqui. Responda às perguntas no que "
          "couber a esta parte e dê o veredito desta parte."),
}
SECOES = {"A": ["01-memoria-73613e0-para-f6d7270.patch"],
          "B": ["02-pesquisa-pos-auditoria-a0a7e6c-para-f6d7270.patch", "03-servidor-hud-73613e0-para-f6d7270.patch"]}
TETO = {"A": ("0.6", "0,6", "0,2 a 0,35"), "B": ("0.4", "0,4", "0,05 a 0,15")}


def blocos(texto: str) -> dict[str, str]:
    """Separa a entrada original em blocos '[INÍCIO x]...[FIM x]' (inclusive), sem tocar nos bytes."""
    saida, pos = {}, 0
    while (ini := texto.find("[INÍCIO ", pos)) != -1:
        nome = texto[ini + 8:texto.index("]", ini)]
        fim_marca = f"[FIM {nome}]"
        fim = texto.index(fim_marca, ini) + len(fim_marca)
        saida[nome] = texto[ini:fim]
        pos = fim
    return saida


def dividir(origem: Path, destino: Path) -> dict:
    original = (origem / "entrada-bob-consolidada.txt").read_bytes().decode("utf-8")
    b = blocos(original)
    modelo_ps1 = (origem / "executar-auditoria-bob-consolidada.ps1").read_bytes().decode("utf-8-sig")
    resultado = {}
    for parte in ("A", "B"):
        pasta = destino / f"parte-{parte}"
        pasta.mkdir(parents=True, exist_ok=True)
        corpo = "\n\n".join([b["PROMPT.md"], NOTA[parte], *(b[s] for s in SECOES[parte])]) + "\n"
        dados = corpo.encode("utf-8")
        (pasta / "entrada-bob.txt").write_bytes(dados)
        sha = hashlib.sha256(dados).hexdigest().upper()
        marcador = f"[FIM {SECOES[parte][-1]}]"
        maxc, teto, est = TETO[parte]
        ps1 = (modelo_ps1
               .replace("'entrada-bob-consolidada.txt'", "'entrada-bob.txt'")
               .replace("$esperado = '4AD391F9C69CABCABAE612AF56EA7FF9A510694E2BDCD63C6FDB757211445999'",
                        f"$esperado = '{sha}'")
               .replace("$tamanho  = 307261", f"$tamanho  = {len(dados)}")
               .replace("$marcador = '[FIM 03-servidor-hud-73613e0-para-f6d7270.patch]'", f"$marcador = '{marcador}'")
               .replace("parecer-consolidado-", f"parecer-parte{parte}-")
               .replace("--max-cost 1.0", f"--max-cost {maxc}").replace("teto 1,0", f"teto {teto}")
               .replace("Teto: 1,0", f"Teto: {teto}").replace("0,3 a 0,6", est))
        assert f"$esperado = '{sha}'" in ps1 and f"--max-cost {maxc}" in ps1, "o modelo do script mudou"
        (pasta / f"executar-parte-{parte}.ps1").write_bytes(b"\xef\xbb\xbf" + ps1.encode("utf-8"))
        resultado[parte] = {"bytes": len(dados), "sha256": sha, "teto": maxc}
    return resultado


if __name__ == "__main__":
    print(dividir(Path(sys.argv[1]), Path(sys.argv[2])))
