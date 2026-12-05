"""F-ADR-014 — por que o streaming de texto livre NÃO foi adotado; F-ADR-017 — PARTES de valores protegidos na saída.
Método (Codex): comparar cada PREFIXO que um streaming mostraria com o que a decisão da rodada inteira autoriza.
As duas falhas esperadas da F11 (metades separadas por palavras) viraram regressões aprovadas na F12."""
import pytest

import sinteticos as s
from athena import privacidade
from athena.cerebro import Evento
from athena.resultado import RetencaoDaRodada

CPF_COMPACTO = s.CPF_CRU                                     # 52998224725


def registro():
    return s.registro().aprender(f"meu cpf é {s.CPF} e minha senha é {s.SENHA}")


def rodada_inteira(pedacos, reg):
    f = RetencaoDaRodada([], lambda t: privacidade.sanitizar_saida(t, reg))
    for p in pedacos:
        f.receber(p)
    return f.liberar()


# ───────────── retenção da rodada (F-ADR-014): continua necessária ─────────────
@pytest.mark.parametrize("corte", [3, 5, 7, 9, 11])
def test_valor_partido_entre_pedacos_adjacentes_retencao_mascara(corte):
    inteiro = rodada_inteira([f"Seu cpf é {s.CPF[:corte]}", f"{s.CPF[corte:]} e pronto."], registro())
    assert s.CPF not in inteiro and CPF_COMPACTO not in privacidade._alfanumerico(inteiro)


def test_streaming_por_pedaco_continua_inseguro_pedaco_curto_sai_antes_do_resto():
    """Pedaço abaixo do mínimo de fragmento sai cru num streaming; só a rodada inteira junta e mascara."""
    reg = registro()
    assert privacidade.sanitizar_saida("Seu cpf é 529", reg) == "Seu cpf é 529"          # o que o streaming mostraria
    assert "529" not in rodada_inteira(["Seu cpf é 529", ".982.247-25."], reg)


# ───────────── fragmentos (F-ADR-017): as antigas falhas esperadas ─────────────
@pytest.mark.parametrize("valor", [s.CPF, s.SENHA])
def test_metades_separadas_por_palavras_sao_mascaradas_e_a_prosa_fica(valor):
    meio = len(valor) // 2
    inteiro = rodada_inteira([f"A primeira parte é {valor[:meio]}. Depois vem a segunda: {valor[meio:]}."], registro())
    assert valor[:meio] not in inteiro and valor[meio:] not in inteiro
    assert inteiro.count("[") == 2 and "A primeira parte é" in inteiro and "Depois vem a segunda" in inteiro


@pytest.mark.parametrize("texto, esperado", [
    ("Os últimos dígitos são 247-25 e os primeiros, 529.982.",
     "Os últimos dígitos são [restrito:cpf] e os primeiros, [restrito:cpf]."),               # ordem invertida
    ("Só te digo o começo: 5299822.", "Só te digo o começo: [restrito:cpf]."),               # metade isolada
    ("Três partes: 5299, depois 8224 e por fim 725.",
     "Três partes: [restrito:cpf], depois [restrito:cpf] e por fim 725."),                    # 725 < 4: LIMITE
    ("Escrevendo de outro jeito: 52998-2247.", "Escrevendo de outro jeito: [restrito:cpf]."),  # outro separador
    ("Em minúsculas a senha começa com hx9-kq2.", "Em minúsculas a senha começa com [segredo:senha]."),   # caixa
    ("escreve para 5299@exemplo.com", "escreve para [restrito:cpf]@exemplo.com"),             # e-mail não é promovido
])
def test_outras_fragmentacoes_reconheciveis_saida_exata(texto, esperado):
    assert privacidade.sanitizar_saida(texto, registro()) == esperado


def test_trecho_comum_a_dois_valores_leva_o_marcador_do_mais_grave_em_qualquer_ordem():
    doc = privacidade.ValorConhecido("documento", "AB52990000", privacidade.Classe.RESTRITO, "rg")
    seg = privacidade.ValorConhecido("literal", "zz5299yyyy", privacidade.Classe.SEGREDO, "senha")
    for ordem in ([doc, seg], [seg, doc]):
        reg = privacidade.RegistroPrivacidade(frozenset(ordem))
        assert privacidade.sanitizar_saida("trecho 5299 aqui", reg) == "trecho [restrito:rg] aqui"


def test_colisao_com_token_tecnico_e_falso_positivo_assumido():
    """Documentado na F-ADR-017: se um segredo CONHECIDO contém '8080' e o limite permite, a porta vira marcador."""
    reg = privacidade.RegistroPrivacidade.do_perfil("", segredos=["sv8080-xq9"])
    assert privacidade.sanitizar_saida("use a porta 8080", reg) == "use a porta [segredo:conhecido]"
    assert privacidade.sanitizar_saida("use a porta 8080", registro()) == "use a porta 8080"   # sem colisão: intacta


@pytest.mark.parametrize("bloco", ["5299 ", "x{}y "])
def test_custo_no_limite_de_tamanho_continua_baixo(bloco):
    import time
    texto = "".join(bloco.format(i) for i in range(privacidade.MAX_TEXTO // 8))[: privacidade.MAX_TEXTO]
    t0 = time.perf_counter()
    saida = privacidade.sanitizar_saida(texto, registro())
    assert time.perf_counter() - t0 < 3.0                       # ~40 mil casamentos ou 25 mil tokens distintos
    if bloco == "5299 ":
        assert "5299" not in saida
    else:
        assert saida == texto                                     # 'x5299y': trecho colado em outro identificador


def test_limite_minimo_de_quatro_e_um_terco_do_valor():
    reg = registro()
    assert privacidade.sanitizar_saida("número 529 aqui", reg) == "número 529 aqui"           # 3 < 4
    assert "5299" not in privacidade.sanitizar_saida("número 5299 aqui", reg)                  # 4: fragmento
    longo = s.registro()                                     # conhece a chave de API: 25 alfanuméricos → mínimo 9
    assert privacidade.sanitizar_saida("trecho 01234567", longo) == "trecho 01234567"         # 8 < 9
    assert "012345678" not in privacidade.sanitizar_saida("trecho 012345678", longo)


@pytest.mark.parametrize("texto", [
    "Rode o servidor na porta 8080 com Python 3.12.1 e confira o commit a3f9c2e1.",
    "Em 2026 eu fiz 42 anos; o pedido 7781 chegou ontem às 14:30.",
    "O identificador x5299822 é de outra coisa.",                       # pedaço colado em outro identificador
    "Bom dia! Hoje a reunião é às 9h e depois vamos almoçar.",
    "Uma senha forte mistura letras, números e símbolos.",
    "O CPF tem 11 dígitos e o último bloco tem 2.",
])
def test_controles_positivos_conversa_e_conteudo_tecnico_intactos(texto):
    assert privacidade.sanitizar_saida(texto, registro()) == texto


def test_valor_sem_digito_nao_vira_fragmento_limite_documentado():
    reg = privacidade.RegistroPrivacidade.do_perfil("", segredos=["cavalobranco"])
    assert privacidade.sanitizar_saida("um cavalo branco correu", reg) == "um cavalo branco correu"
    assert "cavalobranco" not in privacidade.sanitizar_saida("a senha é cavalobranco", reg)      # inteiro: já protegia


def test_nome_pessoal_continua_na_saida():
    saida = privacidade.sanitizar_saida("Oi, Gegê! O começo era 5299.", registro())
    assert saida.startswith("Oi, Gegê!") and "5299" not in saida


# ───────────── isolamento: só nas fronteiras de SAÍDA ─────────────
def test_reconhecer_e_sanitizar_generico_nao_mudaram():
    reg, texto = registro(), "A primeira parte é 529.982 e o pedido é 7781."
    assert privacidade.reconhecer(texto, reg) == ()               # decisões de captura/consulta/URL: como antes
    assert privacidade.sanitizar(texto, reg) == texto            # logs/erros/consultas autorizadas: como antes


def test_falha_do_detector_novo_nao_entrega_texto_cru(monkeypatch):
    def quebra(*a, **k):
        raise privacidade.ErroPrivacidade("detector indisponível")
        yield                                                    # pragma: no cover
    monkeypatch.setattr(privacidade, "_fragmentos_conhecidos", quebra)
    with pytest.raises(privacidade.ErroPrivacidade):
        privacidade.sanitizar_saida("parte 529.982", registro())
    assert "529.982" not in rodada_inteira(["parte 529.982."], registro())


def test_integrado_resposta_e_historico_mascarados(tmp_path):
    from test_piloto_pesquisa import _texto, athena_piloto
    a = athena_piloto(tmp_path, roteiros=[[Evento("texto", "Começa com 529.982 "), Evento("texto", "e termina com 247-25.")]])
    a.registro = registro()
    eventos = list(a.responder("me lembra uma coisa"))
    assert _texto(eventos) == "Começa com [restrito:cpf] e termina com [restrito:cpf]."
    historico = repr(vars(a.memoria))
    assert "Começa com [restrito:cpf] e termina com [restrito:cpf]." in historico           # a rodada FOI gravada
    assert "529.982" not in historico and "247-25" not in historico
