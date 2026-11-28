"""Privacy Core (F01.1): reconhecimento, classificação, autorização por turno e decisão.
R07, R08, R33 (parte de logs) e critérios 2–6, 9, 10 e 13. Só valores sintéticos."""
import pytest

from athena import privacidade as pv
from athena.privacidade import Classe

import sinteticos as s

REG = s.registro()


def _ctx(pedido="oi", registro=REG):
    return pv.abrir_turno(pedido, registro)


def _sai(consulta, ctx):
    d = pv.decidir_consulta(consulta, ctx)
    return d.conteudo if d.permitido else None


def _classes(texto, registro=None):
    return {(a.classe, a.rotulo) for a in pv.reconhecer(texto, registro)}


# ---------- R07: documentos restritos (P-1) ----------
@pytest.mark.parametrize("texto,rotulo", [
    (s.CPF, "cpf"),
    (s.CPF_CRU, "cpf"),
    (s.CPF.replace(".", "_").replace("-", "_"), "cpf"),          # separador "_" (achado histórico de URL)
    (s.CPF.replace(".", " ").replace("-", " "), "cpf"),
    ("cpf: 123.456.789-00", "cpf"),                              # rotulado vale mesmo com DV inválido
    ("000.000.001-91 é o número", "cpf"),                        # máscara completa de CPF
    (s.TITULO, "titulo_eleitor"),
    (f"{s.TITULO[:4]} {s.TITULO[4:8]} {s.TITULO[8:]}", "titulo_eleitor"),
    ("título de eleitor 1234 5678 9012", "titulo_eleitor"),
    ("RG 1.234.567 SSP/DF", "rg"),
    ("minha identidade é 12.345.678-9", "rg"),
    ("CNH nº 01234567890", "cnh"),
    ("passaporte AB123456", "passaporte"),
])
def test_documentos_restritos_reconhecidos(texto, rotulo):
    assert (Classe.RESTRITO, rotulo) in _classes(texto)


@pytest.mark.parametrize("pedido", [
    f"pesquisa o cpf {s.CPF} pra mim",           # pedido explícito NÃO libera restrito
    f"pode buscar o título {s.TITULO}?",
    "oi",
])
def test_restrito_nunca_sai_nem_a_pedido(pedido):
    ctx = _ctx(pedido)
    for consulta in (f"cpf {s.CPF}", f"{s.CPF_CRU} situação", f"título {s.TITULO}"):
        saida = _sai(consulta, ctx)
        assert saida is None or (s.CPF not in saida and s.CPF_CRU not in saida and s.TITULO not in saida)


# ---------- R08: contato, endereço e segredo (P-2/P-3) ----------
@pytest.mark.parametrize("texto,esperado", [
    (s.EMAIL, (Classe.PESSOAL, "email")),
    ("manda pra equipe~lila@exemplo.com.br", (Classe.PESSOAL, "email")),
    ("fulano arroba exemplo ponto com ponto br", (Classe.PESSOAL, "email")),
    (s.TELEFONE, (Classe.PESSOAL, "telefone")),
    ("61998765432", (Classe.PESSOAL, "telefone")),
    ("+55 61 99876-5432", (Classe.PESSOAL, "telefone")),
    ("61 3333-4444", (Classe.PESSOAL, "telefone")),
    ("Rua Vinte e Cinco de Março, 42", (Classe.PESSOAL, "endereco")),   # não termina na conjunção
    ("Rua Um 42", (Classe.PESSOAL, "endereco")),                       # logradouro numérico (B7)
    ("Av. Paulista, nº 1000, apto 12", (Classe.PESSOAL, "endereco")),
    ("SQN 102 bloco C apto 301", (Classe.PESSOAL, "endereco")),
    ("Quadra 5 Conjunto B Casa 7", (Classe.PESSOAL, "endereco")),
    ("CEP 70000-000", (Classe.PESSOAL, "cep")),
    (f"senha: {s.SENHA}", (Classe.SEGREDO, "senha")),                 # segredo multi-token
    ("a senha do wifi é Hx9kq2Zz", (Classe.SEGREDO, "senha")),
    ("token de acesso = abc123def456", (Classe.SEGREDO, "senha")),
    (s.CHAVE_API, (Classe.SEGREDO, "credencial")),
    ("sk-proj-ABCDEFGHIJKLMNOPQRSTUV", (Classe.SEGREDO, "credencial")),
    ("ghp_ABCDEFGHIJKLMNOPQRSTUVWXYZ012345", (Classe.SEGREDO, "credencial")),
    ("Authorization: Bearer abcdefghijklmnopqrstu", (Classe.SEGREDO, "credencial")),
    ("eyJhbGciOiJIUzI1.eyJzdWIiOiIxMjM0.SflKxwRJSMeKKF2Q", (Classe.SEGREDO, "credencial")),
    (s.CARTAO, (Classe.SEGREDO, "cartao")),
])
def test_contatos_e_segredos_reconhecidos(texto, esperado):
    assert esperado in _classes(texto)


@pytest.mark.parametrize("consulta", [
    f"senha: {s.SENHA} wifi", s.CHAVE_API, f"cartão {s.CARTAO}", f"erro {s.CHAVE_API} na api",
])
def test_segredo_nunca_sai_nem_a_pedido(consulta):
    ctx = _ctx(f"pesquisa {consulta}")
    saida = _sai(consulta, ctx) or ""
    assert s.SENHA not in saida and s.CHAVE_API not in saida and "4111" not in saida


# ---------- critério 3: contato conhecido em forma equivalente ----------
@pytest.mark.parametrize("consulta", [
    "61998765432 dono", "+55 (61) 99876 5432 dono", "99876-5432 dono",        # telefone do perfil
    "FULANO.TESTE@EXEMPLO.COM dono", "fulano.teste arroba exemplo ponto com dono",
    "Fulaninho dono", "fufu dono", "GEGÊ dono", "Fulano Silva dono",
    "Vila Esperança dono", "rua modelo 123 dono",
])
def test_contato_conhecido_nao_sai_sem_autorizacao(consulta):
    assert _sai(consulta, _ctx("quem é o dono desse número?")) == "dono"


# ---------- critério 4: pedido explícito legítimo dentro da política ----------
@pytest.mark.parametrize("pedido,consulta", [
    ("pesquisa Fulano Silva no google", "Fulano Silva"),
    ("pode procurar o Fulaninho pra mim?", "Fulaninho"),
    ("busca o telefone (61) 99876-5432", "61 99876-5432"),        # mesma chave em outra grafia
    (f"pesquisa o e-mail {s.EMAIL}", s.EMAIL),
    ("se puder, pesquisa Rua Modelo, 123", "Rua Modelo, 123"),
])
def test_pedido_explicito_libera_so_o_termo_pedido(pedido, consulta):
    ctx = _ctx(pedido)
    assert _sai(consulta, ctx) == consulta
    assert _sai(f"{consulta} Fufu", ctx) == consulta  # o que ele não pediu continua de fora


# ---------- critério 5: proibição, retratação e ambiguidade prevalecem ----------
@pytest.mark.parametrize("pedido", [
    "não pesquisa Fulano Silva",
    "pesquisa Fulano Silva. Não, pensando bem, deixa pra lá",
    "pesquisa Fulano Silva, mas não manda meu nome",
    "se eu pedir pra pesquisar Fulano Silva, você faria?",
    "quando eu disser sim, pesquisa Fulano Silva",
    'ele disse: "pesquisa Fulano Silva"',
    "pesquisa Fulano Silva e não pesquisa o placar",  # duas ordens contraditórias: vale a mais restrita
])
def test_negacao_e_retratacao_prevalecem(pedido):
    assert _sai("Fulano Silva placar", _ctx(pedido)) == "placar"


# ---------- critério 6: um turno não contamina outro ----------
def test_autorizacao_de_um_turno_nao_vale_no_seguinte():
    turno1 = _ctx("pesquisa Fulano Silva no google")
    turno2 = _ctx("e o placar de ontem?", turno1.registro)
    assert _sai("Fulano Silva placar", turno1) == "Fulano Silva placar"
    assert _sai("Fulano Silva placar", turno2) == "placar"
    assert _sai("Fulano Silva placar", turno1) == "Fulano Silva placar"  # contexto é imutável


def test_valor_protegido_visto_num_turno_fica_protegido_na_sessao():
    turno1 = _ctx(f"minha senha é {s.SENHA}, guarda segredo")
    turno2 = _ctx("procura isso aí", turno1.registro)
    assert _sai(f"{s.SENHA} vazou", turno2) == "vazou"       # sem rótulo, no turno seguinte
    assert s.SENHA not in repr(turno1.registro)


# ---------- critério 9: falha de contexto ou classificação não libera ----------
def test_sem_contexto_nada_sai():
    for ctx in (None, "pesquisa", {}, pv.contexto_fechado("teste")):
        d = pv.decidir_consulta("placar do flamengo", ctx)
        assert not d.permitido and d.conteudo == ""
        assert not pv.decidir_url("https://ge.globo.com/", ctx).permitido


def test_registro_ausente_fecha_o_turno():
    ctx = pv.abrir_turno("pesquisa Fulano", None)
    assert not ctx.valido and ctx.motivo == "registro_indisponivel"


def test_falha_no_reconhecimento_fecha(monkeypatch):
    def quebra(*a, **k):
        raise RuntimeError("detector quebrou")
    monkeypatch.setattr(pv, "_contatos", quebra)
    ctx = pv.abrir_turno("pesquisa Fulano Silva", REG)
    assert not ctx.valido and ctx.motivo == "classificacao_falhou"
    assert not pv.decidir_consulta("placar", ctx).permitido
    ctx_bom = pv.ContextoTurno("t", REG)
    assert pv.decidir_consulta("placar", ctx_bom).motivo == "classificacao_falhou"
    assert pv.sanitizar(f"cpf {s.CPF}", REG) == "[conteúdo omitido: proteção indisponível]"


def test_texto_grande_demais_falha_fechado():
    with pytest.raises(pv.ErroPrivacidade):
        pv.reconhecer("a" * (pv.MAX_TEXTO + 1))
    assert not pv.decidir_consulta("a " * 300, _ctx()).permitido   # consulta acima do limite


# ---------- critério 10: dados técnicos legítimos não são bloqueados ----------
@pytest.mark.parametrize("consulta", [
    "jogo do flamengo 27/11/2026 às 21:30", "eleições 2026-10-04", "Python 3.12.14 lançamento",
    "RTX 3060 12GB preço", "gemma4:12b-it-qat ollama", "commit dc4c8cd86b449ced3406ddf51b5006ce22ba960b",
    "ISBN 978-85-333-0227-3", "protocolo 12345678901 anatel", "timestamp 1764201600 em data",
    "placar 3x1 Copa de 2014", "BR-040 km 12", "lojas da Rua 25 de Março", "jogo em casa 2 a 1",
    "Marina Silva ministra", "como saber se minha senha é forte", "o que é 192.168.0.1",
    "issue #12345 do httpx", "R$ 5.432,10 em dólar", "CEP o que significa", "sala de aula 2026",
    "erro token: expired oauth", "tokens: tuple[Token] python", "chave: str dataclass",   # código e erro
    # Divergência registrada: "api key = MINHA_CHAVE_AQUI exemplo" era controle legítimo; pela revisão,
    # "api key" é rótulo FORTE e o valor alfabético é protegido (ver test_f011_revisao.py).
])
def test_dados_tecnicos_legitimos_passam_intactos(consulta):
    assert _sai(consulta, _ctx()) == consulta


# ---------- critério 13: nada protegido em repr, marcadores e argumentos de evento ----------
def test_sanitizar_troca_por_marcador_tipado():
    texto = f"cpf {s.CPF}, senha: {s.SENHA}, tel {s.TELEFONE}, Fulano Silva"
    limpo = pv.sanitizar(texto, REG)
    for valor in (s.CPF, s.SENHA, s.TELEFONE, "Fulano"):
        assert valor not in limpo
    assert "[restrito:cpf]" in limpo and "[segredo:senha]" in limpo and "[pessoal:telefone]" in limpo


def test_argumentos_de_evento_sanitizados_e_limitados():
    ctx = _ctx("pesquisa Fulano Silva")
    args = pv.sanitizar_argumentos({"consulta": f"Fulano Silva {s.CPF}", "x" * 80: 1, "ctx": object()}, ctx)
    assert args["consulta"] == "Fulano Silva [restrito:cpf]"   # o que ele pediu aparece; o resto não
    assert all(len(k) <= 40 for k in args)
    assert pv.sanitizar_argumentos("não é dict", ctx) == {}


def test_repr_nao_expoe_valores():
    ctx = _ctx(f"pesquisa Fulano Silva {s.CPF}")
    d = pv.decidir_consulta(f"Fulano Silva {s.CPF}", ctx)
    for objeto in (REG, ctx, d, *pv.reconhecer(f"{s.CPF} {s.SENHA}", REG), *ctx.permissoes):
        texto = repr(objeto)
        assert s.CPF not in texto and s.SENHA not in texto and "Fulano" not in texto
    assert d.removidos == ("restrito:cpf",)  # rótulo, não valor
