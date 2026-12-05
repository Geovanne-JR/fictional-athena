"""F-ADR-014 — por que o streaming de texto livre NÃO foi adotado, e o limite REAL da retenção atual.
Método (Codex): comparar cada PREFIXO que um streaming mostraria com o que a decisão da rodada inteira autoriza."""
import pytest

import sinteticos as s
from athena import privacidade
from athena.resultado import RetencaoDaRodada


def registro():
    return s.registro().aprender(f"meu cpf é {s.CPF} e minha senha é {s.SENHA}")


def rodada_inteira(pedacos, reg):
    f = RetencaoDaRodada([], lambda t: privacidade.sanitizar_saida(t, reg))
    for p in pedacos:
        f.receber(p)
    return f.liberar()


@pytest.mark.parametrize("corte", [3, 5, 7, 9, 11])
def test_valor_partido_entre_pedacos_adjacentes_streaming_vaza_retencao_nao(corte):
    reg = registro()
    pedacos = [f"Seu cpf é {s.CPF[:corte]}", f"{s.CPF[corte:]} e pronto."]
    prefixo = privacidade.sanitizar_saida(pedacos[0], reg)          # o que um streaming por pedaço mostraria
    inteiro = rodada_inteira(pedacos, reg)
    assert s.CPF[:corte] in prefixo                                  # streaming: a 1ª metade já saiu
    assert s.CPF not in inteiro and s.CPF[:corte] + s.CPF[corte:] not in inteiro


@pytest.mark.xfail(strict=True, reason="LIMITE CONHECIDO da retenção atual (05/12): metades de um valor protegido "
                                       "separadas por PALAVRAS em frases diferentes não são reconhecidas. Corrigir "
                                       "no Privacy Core (fragmentos de valores CONHECIDOS da sessão) exige auditoria.")
@pytest.mark.parametrize("valor", [s.CPF, s.SENHA])
def test_metades_separadas_por_palavras_ainda_vazam_mesmo_retendo(valor):
    meio = len(valor) // 2
    inteiro = rodada_inteira([f"A primeira parte é {valor[:meio]}. Depois vem a segunda: {valor[meio:]}."], registro())
    assert valor[:meio] not in inteiro and valor[meio:] not in inteiro
