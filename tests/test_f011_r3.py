"""Regressões da revisão diferencial da r2 (F01.1 r3): cinco contratos incompletos.
Transportes falsos, cérebro falso, valores sintéticos, sem rede."""
import json
import threading

import httpx
import pytest

from athena import ferramentas as fer
from athena import lexico, privacidade as pv, rede
from athena.cerebro import ChamadaFerramenta, Evento
from athena.resultado import MENSAGEM_SEGURA, Desfecho, RetencaoDaRodada

import sinteticos as s
from test_portao_rede import net  # noqa: F401 — rede falsa
from test_resultado import _falar, athena  # noqa: F401 — núcleo com cérebro falso

REG = s.registro()
URL_PESSOAL = "https://ge.globo.com/perfil/fulano-silva"


def _ctx(pedido="oi", registro=REG):
    return pv.abrir_turno(pedido, registro).para_operacao()  # r5: operação com diário


def _sai(consulta, ctx):
    d = pv.decidir_consulta(consulta, ctx)
    return d.conteudo if d.permitido else None


def _texto(eventos):
    return "".join(e.dado for e in eventos if e.tipo == "texto")


# ═════════ 1. Consentimento unificado (busca e URL) e precedência da exclusão ═════════
@pytest.mark.parametrize("pedido,consulta,esperado", [
    ("pesquisa Fulano e Fufu, exceto Fufu", "Fulano Fufu", "Fulano"),          # caso do revisor
    ("pesquisa Fufu e Fulano. Sem Fufu", "Fufu Fulano", "Fulano"),
    ("pesquisa FUFU e Fulano, menos o fufu", "Fufu Fulano", "Fulano"),         # forma equivalente (caixa)
    ("busca (61) 99876-5432 e Fufu, exceto 61998765432", "61 99876-5432 Fufu", "Fufu"),  # telefone equivalente
    (f"pesquisa {s.EMAIL} e Fufu, tirando {s.EMAIL.upper()}", f"{s.EMAIL} Fufu", "Fufu"),
])
def test_exclusao_explicita_prevalece_sobre_lista_positiva(pedido, consulta, esperado):
    assert _sai(consulta, _ctx(pedido)) == esperado


def test_exclusao_indeterminada_nao_autoriza_nada_pessoal():
    ctx = _ctx("pesquisa Fulano e Fufu, exceto meu apelido")
    assert _sai("Fulano Fufu placar", ctx) == "placar" and "exclusao_indeterminada" in ctx.impedimentos


@pytest.mark.parametrize("pedido", [
    f"Eu costumo ler {URL_PESSOAL}",                      # caso do revisor
    f"quero ler {URL_PESSOAL} amanhã",
    f"se eu pedir pra abrir {URL_PESSOAL}, você abre?",
    f'ele disse "lê {URL_PESSOAL}"',
    f"lê {URL_PESSOAL} se der tempo",
    f"lê {URL_PESSOAL}, exceto Fulano Silva",             # exclusão vence até a URL pedida
])
def test_url_pessoal_exige_pedido_atual_inequivoco(net, pedido):
    r = rede.liberar_url(URL_PESSOAL, _ctx(pedido))
    assert isinstance(r, rede.Recusa) and r.motivo.startswith("url_com_dado") and net.dns == []


@pytest.mark.parametrize("pedido", [f"lê {URL_PESSOAL} pra mim", f"pode abrir {URL_PESSOAL}?", f"athena, abre {URL_PESSOAL}"])
def test_pedido_direto_de_leitura_continua_valendo(net, pedido):
    assert isinstance(rede.liberar_url(URL_PESSOAL, _ctx(pedido)), rede.UrlLiberada)


# ═════════ 2. Aprendizado de proteção independente do Lexicon ═════════
@pytest.fixture
def lexico_quebra(monkeypatch):
    estado = {"fora": True}
    original = lexico.carregar_recursos
    monkeypatch.setattr(lexico, "carregar_recursos",
                        lambda *a: lexico.RECURSOS_INDISPONIVEIS if estado["fora"] else original(*a))
    return estado


def test_segredo_visto_com_lexico_fora_fica_protegido_e_nao_autoriza(athena, net, lexico_quebra):
    athena.cerebro.roteiros = [[Evento("texto", f"Anotei a senha {s.SENHA} aqui.")]]
    eventos = _falar(athena, f"minha senha: {s.SENHA}")
    assert s.SENHA not in _texto(eventos) and "[segredo:" in _texto(eventos)   # protegido antes da entrega
    assert any(v.chave == s.SENHA for v in athena.registro.valores)             # conhecido na sessão
    lexico_quebra["fora"] = False                                                # turno seguinte, recurso de volta
    ctx = pv.abrir_turno(f"pesquisa {s.SENHA}", athena.registro)
    assert _sai(f"{s.SENHA} vazou", ctx) == "vazou"
    assert isinstance(rede.liberar_url(f"https://exemplo.com/?q={s.SENHA}", ctx), rede.Recusa)
    assert net.tudo() == ""


def test_turno_com_lexico_fora_continua_fechado_mesmo_aprendendo(lexico_quebra):
    reg = REG.aprender(f"senha: {s.SENHA}")
    ctx = pv.abrir_turno(f"pesquisa Fulano Silva senha: {s.SENHA}", reg)
    assert not ctx.valido and ctx.permissoes == () and not pv.decidir_consulta("placar", ctx).permitido


# ═════════ 3. Vigência antes de CADA tentativa externa ═════════
def _encerrar_no(net, ctx, tipo_alvo, depois=1):
    vistos = {"n": 0}

    def gancho(tipo, _valor):
        if tipo == tipo_alvo:
            vistos["n"] += 1
            if vistos["n"] == depois:
                ctx.encerrar()   # encerramento concorrente do turno no meio da operação
    net.gancho = gancho


def test_nova_tentativa_do_ddg_nao_comeca_apos_encerrar(net):
    ctx = _ctx()
    net.ddg_falha_em = {"placar"}                    # 1ª tentativa falha → haveria uma 2ª
    _encerrar_no(net, ctx, "ddg")
    r = fer.executar("buscar_web", {"consulta": "placar"}, ctx)
    assert net.ddg == ["placar"] and r.desfecho == Desfecho.RECUSADO and r.motivo == "turno_encerrado"


def test_ampliacao_de_periodo_da_tavily_nao_comeca_apos_encerrar(net, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    net.tavily_resultados = []                       # semana vazia → ampliaria para o mês
    ctx = _ctx()
    _encerrar_no(net, ctx, "tavily")
    r = fer.executar("buscar_web", {"consulta": "placar", "tipo": "noticias"}, ctx)
    assert net.tavily == ["placar"] and net.ddg == [] and r.desfecho == Desfecho.RECUSADO


def test_fallback_para_o_ddg_nao_comeca_apos_encerrar(net, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    net.tavily_status = 432
    ctx = _ctx()
    _encerrar_no(net, ctx, "tavily")
    fer.executar("buscar_web", {"consulta": "placar"}, ctx)
    assert net.tavily == ["placar"] and net.ddg == []


def test_redirecionamento_nao_segue_apos_encerrar_e_registra_o_ja_feito(net):
    net.paginas["https://ge.globo.com/x"] = (302, {"location": "https://ge.globo.com/y"}, b"")
    ctx = _ctx()
    _encerrar_no(net, ctx, "http")
    r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, ctx)
    assert net.http == ["https://ge.globo.com/x"]
    assert r.desfecho == Desfecho.RECUSADO and [x["estado"] for x in r.dados["saltos"]] == ["respondido", "recusado"]
    assert r.dados["saltos"][1]["motivo"] == "turno_encerrado"


def test_enriquecimento_nao_comeca_apos_encerrar(net, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    ctx = _ctx()
    _encerrar_no(net, ctx, "tavily")                 # a busca respondeu; o turno acabou antes de ler
    fer.executar("buscar_web", {"consulta": "placar"}, ctx)
    assert net.http == []


def test_tentativa_em_andamento_no_encerramento_e_registrada(net):
    ctx = _ctx()
    lib = rede.liberar_consulta("placar", ctx, "duckduckgo")
    with rede.tentativa(lib, ctx):
        ctx.encerrar()                               # não cancela a que já começou
    assert ctx.vigencia.em_andamento_no_encerramento == 1 and ctx.vigencia.em_andamento == 0
    with pytest.raises(rede.ErroPortao):
        with rede.tentativa(lib, ctx):
            pass


def test_nenhuma_tentativa_comeca_depois_que_encerrar_retorna():
    for _ in range(50):
        v, comecou_depois, pronto, encerrou = pv.Vigencia(), [], threading.Event(), [False]

        def tentar():
            while not pronto.is_set():
                ja_tinha_encerrado = encerrou[0]       # lido ANTES de tentar
                if v.iniciar_tentativa():
                    if ja_tinha_encerrado:
                        comecou_depois.append(1)       # começou depois de encerrar() retornar: proibido
                    v.terminar_tentativa()

        t = threading.Thread(target=tentar)
        t.start()
        v.encerrar()
        encerrou[0] = True
        pronto.set()
        t.join()
        assert not comecou_depois and not v.iniciar_tentativa()


# ═════════ 4. Efeitos preservados em todos os caminhos ═════════
@pytest.mark.parametrize("segundo,falha,estados", [
    ((503, {"content-type": "text/html"}, b"fora"), "http_erro", ["respondido", "respondido"]),
    ((200, {"content-type": "image/png"}, b"\x89PNG"), "tipo_nao_suportado", ["respondido", "respondido"]),
    ((200, {"content-type": "text/html"}, b"   \n  "), "sem_texto", ["respondido", "respondido"]),
])
def test_redirecionamento_e_depois_falha_conserva_os_efeitos(net, segundo, falha, estados):
    net.paginas["https://ge.globo.com/x"] = (302, {"location": "https://ge.globo.com/y"}, b"")
    net.paginas["https://ge.globo.com/y"] = segundo
    r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, _ctx())
    assert r.desfecho == Desfecho.FALHOU and r.motivo == falha and r.evidencias == frozenset()
    assert [x["estado"] for x in r.dados["saltos"]] == estados and r.evento()["requisicoes_feitas"] == 2
    assert "ge.globo.com" not in r.para_modelo()


def test_excecao_depois_de_uma_requisicao_conserva_os_efeitos(net):
    net.paginas["https://ge.globo.com/x"] = (302, {"location": "https://ge.globo.com/y"}, b"")

    def quebra(tipo, url):
        if url.endswith("/y"):
            raise httpx.ConnectError(f"caiu ao abrir {url}")
    net.gancho = quebra
    r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, _ctx())
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "excecao"
    assert [x["estado"] for x in r.dados["saltos"]] == ["respondido", "falhou"]
    assert "ge.globo.com" not in r.para_modelo()


def test_pagina_com_texto_e_leitura_confirmada_com_efeitos(net):
    r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/z"}, _ctx())
    assert r.confirmado and r.evidencias == {"leitura"} and r.dados["caracteres"] > 0
    assert r.dados["saltos"] == [{"salto": 1, "estado": "respondido", "http": 200}]


@pytest.mark.parametrize("conteudo", ["   ", "\n\t "])
def test_conteudo_em_branco_da_tavily_nao_comprova_leitura(net, monkeypatch, conteudo):
    monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 1)
    net.tavily_resultados = [{"title": "t", "url": "https://ge.globo.com/w", "content": "c", "raw_content": conteudo}]
    net.paginas["https://ge.globo.com/w"] = (200, {"content-type": "text/html"}, b"  ")
    r = fer.executar("buscar_web", {"consulta": "placar"}, _ctx())
    assert r.confirmado and r.evidencias == {"busca"}


def test_cerca_vazia_nao_conta_como_leitura():
    r = fer.interpretar("buscar_web", {"resultados": [{"titulo": "t", "conteudo": fer.delimitar("  ")}]})
    assert r.evidencias == {"busca"}


# ═════════ 5. Retenção conservadora da rodada inteira ═════════
def _rodada(pedacos, resultados=(), registro=REG, sanitizar=None):
    f = RetencaoDaRodada(list(resultados), sanitizar or (lambda t: pv.sanitizar_saida(t, registro)))
    for p in pedacos:
        f.receber(p)
    return f.liberar(), f


@pytest.mark.parametrize("pedacos,proibidos", [
    (["Sua senha:", f"\n{s.SENHA}. Guarde bem."], [s.SENHA]),                         # segredo entre frases/linhas
    (["x" * 595 + " cpf " + s.CPF[:4], s.CPF[4:] + " ok."], [s.CPF]),                   # CPF partido perto de 600
    (["anota: senha: azul ", "violeta coral", " e pronto"], ["azul", "violeta", "coral"]),  # senha composta em pedaços
    ([f"a chave é {s.CHAVE_API[:9]}", f"{s.CHAVE_API[9:]} ok."], [s.CHAVE_API]),
])
def test_valor_protegido_partido_entre_fragmentos_nao_sai(pedacos, proibidos):
    saida, _ = _rodada(pedacos)
    assert not any(p in saida for p in proibidos)


def test_segredo_aprendido_partido_entre_frases_nao_sai():
    reg = REG.aprender("senha: azul violeta coral")
    saida, _ = _rodada(["Era azul violeta", " coral, lembra?"], registro=reg)
    assert "azul violeta coral" not in saida


def test_conteudo_legitimo_sai_intacto():
    texto = ("O Flamengo venceu por 3x1 em 27/11/2026, às 21:30. Python 3.12.14 saiu; a RTX 3060 tem 12GB.\n"
             "Oi, Fulano Silva! Commit dc4c8cd86b44, ISBN 978-85-333-0227-3, protocolo 12345678901.")
    assert _rodada([texto[:40], texto[40:]])[0] == texto


@pytest.mark.parametrize("quebrar", ["sanitizar", "verificar"])
def test_falha_de_sanitizacao_ou_verificacao_entrega_so_mensagem_segura(monkeypatch, quebrar):
    if quebrar == "verificar":
        monkeypatch.setattr(lexico, "analisar", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
        sanitizar = None
    else:
        def sanitizar(t):
            raise pv.ErroPrivacidade("x")
    saida, f = _rodada([f"cpf {s.CPF} e o resto"], sanitizar=sanitizar)
    assert saida == MENSAGEM_SEGURA and f.falhou and s.CPF not in saida


def test_texto_grande_demais_nao_sai_cru():
    saida, f = _rodada(["a" * (pv.MAX_TEXTO + 10), f" {s.CPF}"])
    assert saida == MENSAGEM_SEGURA and f.falhou


def test_nada_sai_se_a_rodada_for_interrompida(athena):
    def conversar(mensagens, ferramentas=None, pensar=False):
        yield Evento("texto", f"Seu cpf é {s.CPF[:7]}")
        yield Evento("texto", f"{s.CPF[7:]} e a senha: {s.SENHA}")
        raise ConnectionError("modelo caiu no meio")    # rodada interrompida
    athena.cerebro.conversar = conversar
    eventos = []
    with pytest.raises(ConnectionError):
        for ev in athena.responder("oi"):
            eventos.append(ev)
    assert [e for e in eventos if e.tipo == "texto"] == []   # o que estava retido não sai


def test_resposta_intermediaria_retida_ate_a_rodada_e_reaproveitada_sanitizada(athena):
    athena.cerebro.roteiros = [
        [Evento("texto", f"Vou ver o cpf {s.CPF}. Pesquisei e achei. "),
         Evento("ferramentas", [ChamadaFerramenta("buscar_web", {"consulta": "placar"})])],
        [Evento("texto", "Pronto.")],
    ]
    eventos = _falar(athena, "e o jogo?")
    tipos = [e.tipo for e in eventos]
    primeiro_texto = tipos.index("texto")
    assert primeiro_texto < tipos.index("ferramenta")                 # rodada 1 sai inteira antes da ferramenta
    texto = _texto(eventos)
    assert s.CPF not in texto and "Pesquisei" not in texto and "Pronto." in texto
    segunda_chamada = athena.cerebro.enviadas[1]                       # o que o modelo recebe na rodada 2
    anterior = [m["content"] for m in segunda_chamada if m["role"] == "assistant"]
    assert anterior and all(s.CPF not in c and "Pesquisei" not in c for c in anterior)


def test_alegacao_de_leitura_sem_evidencia_retida_no_nucleo(athena):
    athena.cerebro.roteiros = [[Evento("texto", "Li a matéria inteira. O resto é opinião.")]]
    eventos = _falar(athena, "o que acha?")
    assert _texto(eventos) == "O resto é opinião."
    assert any("leitura" in e.dado for e in eventos if e.tipo == "aviso")


def test_falha_na_entrega_no_nucleo_mostra_mensagem_segura(athena, monkeypatch):
    monkeypatch.setattr(pv, "sanitizar_saida", lambda *a: (_ for _ in ()).throw(pv.ErroPrivacidade("x")))
    athena.cerebro.roteiros = [[Evento("texto", f"Seu cpf é {s.CPF}.")]]
    eventos = _falar(athena, "oi")
    assert _texto(eventos) == MENSAGEM_SEGURA
    assert json.dumps([e.dado for e in eventos], ensure_ascii=False, default=str).count(s.CPF) == 0
