"""Regressões da revisão independente do Codex sobre a F01.1 (27/11/2026), achados 1–10 + histórico.
Transportes falsos (DNS, HTTP, Tavily, ddgs) e cérebro falso; só valores sintéticos; sem rede."""
import copy
import dataclasses
import json
import threading

import pytest

from athena import ferramentas as fer
from athena import lexico, nucleo, privacidade as pv, rede, servidor
from athena.cerebro import ChamadaFerramenta, Evento
from athena.resultado import Desfecho, Resultado, RetencaoDaRodada, verificar_afirmacoes

import sinteticos as s
from test_portao_rede import net  # noqa: F401 — fixture de rede falsa
from test_resultado import _chamar, _falar, _ultimo_contexto, athena  # noqa: F401 — fixture do núcleo

REG = s.registro()


def _ctx(pedido="oi", registro=REG):
    return pv.abrir_turno(pedido, registro).para_operacao()  # r5: operação com diário


def _sai(consulta, ctx):
    d = pv.decidir_consulta(consulta, ctx)
    return d.conteudo if d.permitido else None


# ═════════ Achado 1 — consentimento exige pedido atual; exclusão parcial e condição posposta ═════════
@pytest.mark.parametrize("pedido", [
    "Eu costumo pesquisar Fulano Silva",              # hábito, não pedido
    "quero pesquisar Fulano Silva amanhã cedo",
    "o pesquisador Fulano Silva",
    "você pesquisaria Fulano Silva?",                 # condicional: não é pedido atual
    "pesquisa Fulano Silva se der tempo",             # condição posposta
    "se der tempo, pesquisa Fulano Silva",
    "pesquisa Fulano Silva, cancela",                 # retratação (controle do Codex)
    'ele disse "pesquisa Fulano Silva"',
])
def test_mencao_habito_condicao_e_citacao_nao_sao_consentimento(pedido):
    assert _sai("Fulano Silva placar", _ctx(pedido)) == "placar"


@pytest.mark.parametrize("pedido,consulta,esperado", [
    ("pesquisa notícias sem Fulano Silva", "notícias Fulano Silva", "notícias"),
    ("pesquisa Fulano e não o Fufu", "Fulano Fufu", "Fulano"),
    ("busca o placar exceto Fulaninho", "placar Fulaninho", "placar"),
])
def test_negacao_parcial_tira_o_termo_do_escopo(pedido, consulta, esperado):
    assert _sai(consulta, _ctx(pedido)) == esperado


@pytest.mark.parametrize("pedido", [
    "pesquisa Fulano Silva no google",
    "athena, por favor pesquisa Fulano Silva",
    "pode pesquisar Fulano Silva pra mim?",
    "você pode me buscar Fulano Silva?",
    "quero que você pesquise Fulano Silva",
    "se puder, procura Fulano Silva",
    "pesquisa Fulano Silva se puder",
    "Não lembro o nome do jogo, pesquisa Fulano Silva",
    "vc pesq Fulano Silva pfv",
])
def test_pedido_direto_legitimo_continua_valendo(pedido):
    assert _sai("Fulano Silva", _ctx(pedido)) == "Fulano Silva"


def test_turnos_concorrentes_nao_trocam_consentimento():
    barreira, saidas = threading.Barrier(6), {}

    def turno(i):
        pedido = "pesquisa Fulano Silva" if i % 2 else "Eu costumo pesquisar Fulano Silva"
        ctx = _ctx(pedido)
        barreira.wait()
        saidas[i] = _sai(f"Fulano Silva {i}", ctx)

    ts = [threading.Thread(target=turno, args=(i,)) for i in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert all(saidas[i] == (f"Fulano Silva {i}" if i % 2 else str(i)) for i in saidas)


# ═════════ Achado 2 — documento alfanumérico reconhecido não sai depois sem rótulo ═════════
@pytest.mark.parametrize("vista", ["AB123456 validade", "ab-123456 validade", "AB 123456 validade", "ab.123456 validade"])
def test_passaporte_visto_antes_nao_sai_sem_rotulo_na_consulta(vista):
    anterior = _ctx("meu passaporte é AB123456, guarda")
    depois = _ctx("e a validade?", anterior.registro)
    assert _sai(vista, depois) == "validade"


@pytest.mark.parametrize("url", ["https://consulta.exemplo.com/?p=AB123456", "https://consulta.exemplo.com/ab-123456",
                                 "https://consulta.exemplo.com/?p=ab%20123456"])
def test_passaporte_visto_antes_nao_sai_em_url(net, url):
    anterior = _ctx("passaporte AB123456")
    r = rede.liberar_url(url, _ctx("abre isso", anterior.registro))
    assert isinstance(r, rede.Recusa) and r.motivo == "url_com_dado_restrito" and net.dns == []


@pytest.mark.parametrize("rotulado,sem_rotulo", [
    ("RG 12.345.678-X SSP", "12345678x"), ("CNH nº 01234567890", "0123 4567 890"), (f"cpf {s.CPF}", s.CPF_CRU),
])
def test_documento_rotulado_aprendido_em_forma_alfanumerica(rotulado, sem_rotulo):
    depois = _ctx("oi", _ctx(rotulado).registro)
    assert _sai(f"{sem_rotulo} situação", depois) == "situação"


@pytest.mark.parametrize("controle", ["xab123456 código", "AB1234567 lote", "AB123 parcial"])
def test_documento_conhecido_nao_apaga_identificador_diferente(controle):
    depois = _ctx("oi", _ctx("passaporte AB123456").registro)
    assert _sai(controle, depois) == controle


# ═════════ Achado 3 — segredos: rótulo forte, senha composta, exceção técnica estreita ═════════
@pytest.mark.parametrize("consulta,proibidos", [
    ("api key: MARCADORALFABETICO", ["MARCADORALFABETICO"]),   # rótulo forte com valor alfabético
    ("apikey=SOMENTELETRAS", ["SOMENTELETRAS"]),
    ("client secret: abobrinha", ["abobrinha"]),
    ("token de acesso: banana", ["banana"]),
    ("token: abc123def456", ["abc123def456"]),                  # rótulo fraco com valor de chave
    ('senha: "azul violeta coral" wifi', ["azul", "violeta", "coral"]),  # extensão certa (aspas)
])
def test_credencial_rotulada_nao_sai(consulta, proibidos):
    saida = _sai(consulta, _ctx(f"pesquisa {consulta}")) or ""
    assert not any(p in saida for p in proibidos)


@pytest.mark.parametrize("consulta", [
    "senha: azul violeta coral",              # caso do Codex: as duas últimas palavras ficavam
    "senha: azul violeta coral wifi da casa",
    "api key = MINHA_CHAVE_AQUI exemplo",
    "token: abc123def456 erro 401",
])
def test_senha_de_extensao_ambigua_recusa_a_consulta_inteira(consulta, net):
    d = pv.decidir_consulta(consulta, _ctx())
    assert not d.permitido and d.motivo == "segredo_de_extensao_ambigua" and d.conteudo == ""
    assert fer.executar("buscar_web", {"consulta": consulta}, _ctx()).desfecho == Desfecho.RECUSADO
    assert net.tudo() == ""
    assert isinstance(rede.liberar_url(f"https://exemplo.com/?q={consulta.replace(' ', '+')}", _ctx()), rede.Recusa)


@pytest.mark.parametrize("consulta", [
    "erro token: expired oauth", "chave: str dataclass", "tokens: tuple[Token] python", "token: none no header",
    "o token é inválido o que fazer", "o segredo é a persistência", "como saber se minha senha é forte",
    "segredo: revogado na api", "chave estrangeira sql",
])
def test_mensagens_tecnicas_legitimas_passam_intactas(consulta):
    assert _sai(consulta, _ctx()) == consulta


def test_senha_composta_vista_antes_fica_protegida_depois():
    depois = _ctx("oi", _ctx("a senha: azul violeta coral").registro)
    assert "violeta" not in (_sai("azul violeta coral roteador", depois) or "")


def test_colisao_com_apelidos_tecnicos_registrada():
    """Comportamento REGISTRADO, sem heurística nova (revisão do Codex): apelido do perfil vence o
    termo técnico igual ("Rust 1.80" perde "Rust"); apelido de 2 letras ("Go") é ignorado pelo
    limite mínimo da ADR 008 e não protege nada."""
    reg = pv.RegistroPrivacidade.do_perfil("- Apelidos: Rust, Go")
    assert _sai("Rust 1.80 lançamento", _ctx("oi", reg)) == "1.80 lançamento"
    assert _sai("Go 1.23 generics", _ctx("oi", reg)) == "Go 1.23 generics"


# ═════════ Achado 4 — recurso lexical indisponível fecha a rede do turno, a conversa segue ═════════
def test_lexico_indisponivel_conversa_local_sem_ferramenta_externa(athena, monkeypatch):
    monkeypatch.setattr(lexico, "carregar_recursos", lambda *a: lexico.RECURSOS_INDISPONIVEIS)
    athena.cerebro.roteiros = [_chamar("buscar_web", consulta="placar"), [Evento("texto", "Agora não consigo.")]]
    eventos = _falar(athena, "qual o placar de hoje?")      # dispara a busca automática
    assert athena.saidas == []
    assert [e.dado["motivo"] for e in eventos if e.tipo == "desfecho"] == ["lexico_indisponivel"]
    assert "Agora não consigo." in "".join(e.dado for e in eventos if e.tipo == "texto")
    assert nucleo.AVISO_BUSCA_RECUSADA in _ultimo_contexto(athena)


# ═════════ Achado 5 — DuckDuckGo é DuckDuckGo: backend fixo, sem "auto" ═════════
@pytest.mark.parametrize("tipo", ["geral", "noticias"])
def test_ddgs_recebe_backend_fixo(net, tipo):
    assert fer.executar("buscar_web", {"consulta": "placar", "tipo": tipo}, _ctx()).confirmado
    assert net.ddg_backends and set(net.ddg_backends) == {"duckduckgo"}


@pytest.mark.parametrize("categoria", ["text", "news"])
def test_ddgs_instalado_com_backend_fixo_usa_so_o_duckduckgo(categoria):
    """Código instalado do ddgs, sem rede: com backend fixo só o motor DuckDuckGo é montado;
    com 'auto', vários provedores (o que a liberação não autoriza)."""
    from ddgs import DDGS
    motores = DDGS()._get_engines(categoria, "duckduckgo")
    assert [m.name for m in motores] == ["duckduckgo"]
    assert all("duckduckgo.com" in m.search_url for m in motores)
    if categoria == "text":
        assert len({m.name for m in DDGS()._get_engines(categoria, "auto")}) > 1


def test_sem_motor_duckduckgo_a_rota_fecha_em_vez_de_cair_no_auto(net, monkeypatch):
    import ddgs.engines
    monkeypatch.setattr(ddgs.engines, "ENGINES", {k: {n: c for n, c in v.items() if n != "duckduckgo"}
                                                  for k, v in ddgs.engines.ENGINES.items()})
    r = fer.executar("buscar_web", {"consulta": "placar"}, _ctx())
    assert r.desfecho == Desfecho.FALHOU and net.ddg == []


# ═════════ Achado 6 — liberação copiada, alterada, de outro turno ou de turno encerrado ═════════
def _liberacao():
    ctx = _ctx()
    return rede.liberar_consulta("placar", ctx, "duckduckgo"), ctx


@pytest.mark.parametrize("adulterar", [
    lambda lib, ctx: (copy.copy(lib), ctx),
    lambda lib, ctx: (copy.deepcopy(lib), ctx),
    lambda lib, ctx: (dataclasses.replace(lib, texto=f"Fulano Silva {s.CPF}"), ctx),
    lambda lib, ctx: (object.__setattr__(lib, "texto", f"Fulano {s.CPF}") or lib, ctx),
    lambda lib, ctx: (object.__setattr__(lib, "destino", "tavily") or lib, ctx),
    lambda lib, ctx: (lib, _ctx()),                                    # outro turno vigente
    lambda lib, ctx: (lib, dataclasses.replace(ctx)),                  # contexto forjado com o mesmo id
    lambda lib, ctx: (lib, ctx.encerrar() or ctx),                     # turno encerrado
])
def test_liberacao_adulterada_ou_reaproveitada_nao_serve(net, adulterar):
    lib, ctx = _liberacao()
    lib2, ctx2 = adulterar(lib, ctx)
    with pytest.raises(rede.ErroPortao):
        fer._buscar(lib2, "geral", ctx2)
    assert net.ddg == []


def test_liberacao_valida_continua_servindo(net):
    lib, ctx = _liberacao()
    fer._buscar(lib, "geral", ctx)
    assert net.ddg == ["placar"]


def test_turno_expirado_nao_libera(net):
    ctx = pv.ContextoTurno("t", REG, vigencia=pv.Vigencia(segundos=0))
    assert pv.decidir_consulta("placar", ctx).motivo == "turno_encerrado"
    assert fer.executar("buscar_web", {"consulta": "placar"}, ctx).desfecho == Desfecho.RECUSADO


def test_nucleo_encerra_o_contexto_ao_fim_do_turno(athena, net, monkeypatch):
    vistos = []
    original = pv.abrir_turno
    monkeypatch.setattr(nucleo.privacidade, "abrir_turno", lambda t, r: vistos.append(original(t, r)) or vistos[-1])
    _falar(athena, "oi")
    (ctx,) = vistos
    assert not ctx.vigente
    r = fer.executar("buscar_web", {"consulta": "placar"}, ctx)   # reaproveitar o contexto depois
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "turno_encerrado" and net.ddg == []


# ═════════ Achado 7 — proxy herdado do ambiente desligado nos clientes httpx ═════════
def test_clientes_httpx_ignoram_proxy_do_ambiente(net, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", s.CHAVE_API)
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.exemplo.invalid:3128")
    fer.executar("buscar_web", {"consulta": "placar"}, _ctx())
    fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, _ctx())
    assert {nome for nome, _ in net.trust_env} == {"httpx.Client", "httpx.post"}
    assert all(valor is False for _, valor in net.trust_env)


def test_destino_interno_sem_regressao(net):
    for url in ("http://localhost/", "http://interno.exemplo.com/", "http://[::1]/", "http://nat64.exemplo.com/"):
        r = rede.liberar_url(url, _ctx())
        assert isinstance(r, rede.Recusa) and r.motivo == "destino_interno" and r.tipo == "destino"
    assert net.http == []


# ═════════ Achado 8 — eventos só com nomes e chaves do registro ═════════
def test_nome_e_chave_inventados_pelo_modelo_nao_aparecem(athena):
    athena.cerebro.roteiros = [
        [Evento("ferramentas", [ChamadaFerramenta("Fufu", {"Fulaninho": "x"}),
                                ChamadaFerramenta("buscar_web", {"consulta": "placar", "Fulaninho": "Fufu"})])],
        [Evento("texto", "Ok.")],
    ]
    eventos = _falar(athena, "oi")
    ferramentas = [e.dado for e in eventos if e.tipo in ("ferramenta", "desfecho")]
    assert ferramentas[0] == {"nome": "desconhecida", "argumentos": {}}
    assert ferramentas[1]["nome"] == "desconhecida"
    assert ferramentas[2] == {"nome": "buscar_web", "argumentos": {"consulta": "placar"}}
    vistos = json.dumps(ferramentas, ensure_ascii=False)
    assert "Fufu" not in vistos and "Fulaninho" not in vistos
    tools = [m for t in athena.memoria.turnos for m in t if m["role"] == "tool"]
    assert {m["tool_name"] for m in tools} == {"desconhecida", "buscar_web"}


# ═════════ Achado 9 — falha operacional não é recusa; efeito parcial conservado ═════════
def test_dns_indisponivel_e_falha_nao_recusa_de_privacidade(net):
    net.ips["sumiu.exemplo.com"] = None
    r = fer.executar("ler_pagina", {"url": "https://sumiu.exemplo.com/a"}, _ctx())
    assert r.desfecho == Desfecho.FALHOU and r.motivo == "dns_falhou"
    corpo = r.para_modelo()
    assert "proteção de dados" not in corpo and "privacidade" not in r.dados.get("obs", "").replace("não de privacidade", "")


# Divergência registrada (r3): estados refinados — o 1º salto "respondido" (com HTTP) em vez de
# "requisitado"; DNS que falha antes do efeito é "nao_tentado" (nenhuma requisição saiu).
@pytest.mark.parametrize("destino,desfecho,estado", [
    ("https://sumiu.exemplo.com/b", Desfecho.FALHOU, "nao_tentado"),
    ("http://interno.exemplo.com/painel", Desfecho.RECUSADO, "recusado"),
    (f"https://exemplo.com/?cpf={s.CPF}", Desfecho.RECUSADO, "recusado"),
])
def test_redirecionamento_conserva_o_efeito_ja_realizado(net, destino, desfecho, estado):
    net.ips["sumiu.exemplo.com"] = None
    net.paginas["https://ge.globo.com/x"] = (302, {"location": destino}, b"")
    r = fer.executar("ler_pagina", {"url": "https://ge.globo.com/x"}, _ctx())
    assert r.desfecho == desfecho
    assert [x["estado"] for x in r.dados["saltos"]] == ["respondido", estado]
    assert r.dados["saltos"][0]["http"] == 302
    assert r.evento()["requisicoes_feitas"] == 1
    corpo = r.para_modelo()
    assert "ge.globo.com" not in corpo and s.CPF not in corpo and "interno.exemplo" not in corpo  # sem argumentos


def test_destino_nao_permitido_nao_fala_em_protecao_de_dados(net):
    r = fer.executar("ler_pagina", {"url": "http://localhost/"}, _ctx())
    assert r.desfecho == Desfecho.RECUSADO and r.dados["tipo_recusa"] == "destino"
    assert "não foi acessado" in r.para_modelo()


# ═════════ Achado 10 — busca não comprova leitura; alegação retida antes de aparecer ═════════
def test_evidencia_de_busca_e_de_leitura_sao_separadas():
    so_titulo = fer.interpretar("buscar_web", {"resultados": [{"titulo": "t", "url": "u"}]})
    com_texto = fer.interpretar("buscar_web", {"resultados": [{"titulo": "t", "conteudo": "texto"}]})
    pagina = fer.interpretar("ler_pagina", {"url": "u", "texto": "x", "caracteres": 1})  # r3: exige texto real
    assert so_titulo.evidencias == {"busca"} and com_texto.evidencias == {"busca", "leitura"}
    assert pagina.evidencias == {"leitura"}
    assert verificar_afirmacoes("Li a página: deu 3 a 1.", [so_titulo]) == ("leitura",)
    assert verificar_afirmacoes("Li a página: deu 3 a 1.", [com_texto]) == ()
    assert verificar_afirmacoes("Pesquisei: deu 3 a 1.", [pagina]) == ("busca",)


def test_busca_confirmada_sem_leitura_nao_deixa_passar_li_a_pagina(athena):
    athena.cerebro.roteiros = [[Evento("texto", "Li a página do jogo. "), Evento("texto", "Foi 3 a 1, segundo os títulos.")]]
    eventos = _falar(athena, "qual o placar de hoje?")      # busca automática confirmada, LER_AUTOMATICO=0
    texto = "".join(e.dado for e in eventos if e.tipo == "texto")
    assert "Li a página" not in texto and "segundo os títulos" in texto
    assert any("leitura de página" in e.dado for e in eventos if e.tipo == "aviso")


def test_alegacao_em_rodada_intermediaria_nao_aparece(athena):
    athena.cerebro.roteiros = [
        [Evento("texto", "Pesquisei e achei o placar. "), Evento("ferramentas", [ChamadaFerramenta("buscar_web", {"consulta": "placar"})])],
        [Evento("texto", "Pesquisei: foi 3 a 1.")],         # agora há busca confirmada: passa
    ]
    eventos = _falar(athena, "e o jogo?")
    textos = [e.dado for e in eventos if e.tipo == "texto"]
    assert "".join(textos) == "Pesquisei: foi 3 a 1."
    ordem = [e.tipo for e in eventos]
    assert ordem.index("ferramenta") < ordem.index("texto")  # nada exibido antes da busca rodar


def test_retencao_entrega_so_no_fim_e_mascara_restrito():
    # Divergência registrada (r3): a r2 entregava frase a frase; agora a rodada inteira fica retida.
    f = RetencaoDaRodada([], lambda t: pv.sanitizar_saida(t, REG))
    for pedaco in ["Oi, Fula", "no Silva! Seu cpf ", f"é {s.CPF}", ". Até"]:
        assert f.receber(pedaco) is None             # nada sai durante a rodada
    junto = f.liberar()
    assert "Oi, Fulano Silva!" in junto              # nome dele não é mascarado na resposta
    assert s.CPF not in junto and "[restrito:cpf]" in junto and junto.endswith("Até")


def test_pensamento_vai_sem_conteudo(athena):
    athena.cerebro.roteiros = [[Evento("pensamento", f"o cpf dele é {s.CPF}"), Evento("texto", "Ok.")]]
    eventos = _falar(athena, "oi")
    assert [e.dado for e in eventos if e.tipo == "pensamento"] == [None]


def test_resposta_com_documento_sai_mascarada_no_streaming(athena):
    athena.cerebro.roteiros = [[Evento("texto", f"Anotado: {s.CPF[:6]}"), Evento("texto", f"{s.CPF[6:]}. Mais algo?")]]
    eventos = _falar(athena, "oi")
    texto = "".join(e.dado for e in eventos if e.tipo == "texto")
    assert s.CPF not in texto and "[restrito:cpf]" in texto


# ═════════ Item 11 — histórico HTTP cru isolado no modo padrão ═════════
def test_historico_http_nao_devolve_texto_cru_no_modo_padrao(athena):
    assert servidor.HISTORICO_PROTEGIDO is True
    athena.cerebro.roteiros = [[Evento("texto", "Ok.")]]
    _falar(athena, f"meu cpf é {s.CPF} e o telefone {s.TELEFONE}")
    assert athena.memoria.turnos                       # a conversa segue na memória local
    assert servidor.Servico(athena, 30).historico() == []
    assert athena.diario is None


# ═════════ sem regressão: resultado tipado continua instruindo o modelo ═════════
def test_resultado_nao_confirmado_continua_com_instrucao_honesta():
    for d in Desfecho:
        corpo = json.loads(Resultado("ler_pagina", d).para_modelo())
        assert ("obs" in corpo) is (d != Desfecho.CONFIRMADO)
