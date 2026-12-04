"""F03.1 — captura explícita ("Anota que estou estudando estruturas de dados.") no armazém canônico.
Dados SINTÉTICOS, armazém real em pasta temporária, cérebro falso (sem Ollama, sem rede)."""
import dataclasses
import json
import sqlite3
import threading

import pytest

from athena import nucleo, persistencia as pe, privacidade as pv
from athena.cerebro import Evento
from athena.config import carregar
from athena.resultado import Desfecho

import sinteticos as s

REG = s.registro()
PEDIDO = "Anota que estou estudando estruturas de dados."
FATO = "estou estudando estruturas de dados"


class CerebroFalso:
    modelo = "falso"

    def __init__(self, resposta="Anotei."):
        self.resposta, self.enviadas = resposta, []

    def conversar(self, mensagens, ferramentas=None, pensar=False):
        self.enviadas.append(mensagens)
        yield Evento("texto", self.resposta)

    def gerar_consulta(self, pergunta, hoje, conversa=None, ancora=None, contexto_local=""):
        return pergunta

    def descarregar(self):
        return True


def athena(tmp_path, captura=True, resposta="Anotei."):
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, memoria_captura=captura, ferramentas_ativas=False)
    a = nucleo.Athena(cfg)
    a.cerebro = CerebroFalso(resposta)
    a.registro = s.registro()
    return a


def falar(a, texto):
    antes = len(a.cerebro.enviadas)
    eventos = list(a.responder(texto))
    texto_saida = "".join(e.dado for e in eventos if e.tipo == "texto")
    desfechos = [e.dado for e in eventos if e.tipo == "desfecho"]
    chamou = len(a.cerebro.enviadas) > antes            # o turno de captura NÃO chama o modelo
    contexto = next(m["content"] for m in reversed(a.cerebro.enviadas[-1]) if m["role"] == "user") if chamou else None
    return texto_saida, desfechos, contexto, eventos


def fatos(pasta):
    banco = pasta / "memoria" / "memoria.db"
    if not banco.exists():
        return None
    con = sqlite3.connect(banco)
    try:
        return [v for (v,) in con.execute("SELECT valor FROM fatos")]
    finally:
        con.close()


# ═════════ política: pedidos legítimos ═════════
@pytest.mark.parametrize("texto, fato", [
    (PEDIDO, FATO),
    ("anota aí que estou lendo Duna", "estou lendo Duna"),
    ("Athena, anota que gosto de pizza", "gosto de pizza"),
    ("pode anotar que estou aprendendo Rust", "estou aprendendo Rust"),
    ("anota: estou estudando grafos", "estou estudando grafos"),
    ("guarda que meu editor é o VS Code", "meu editor é o VS Code"),
    ("anota que estudo C++", "estudo C++"),
    ("Anota que estudo história do trabalho.", "estudo história do trabalho"),   # 3ª revisão: sem falso positivo
    ("anota que estou lendo O Senhor dos Anéis", "estou lendo O Senhor dos Anéis"),
])
def test_pedido_explicito_de_fato_comum_e_admitido(texto, fato):
    d = pv.decidir_captura(texto, pv.abrir_turno(texto, REG))
    assert d.pedido and d.permitido and d.fato == fato and d.motivo == "ok"


# ═════════ política: recusas (R17) ═════════
@pytest.mark.parametrize("texto, motivo", [
    ("não anota que estou estudando grafos", "negacao"),
    ("se eu pedir, anota que estudo grafos", "hipotese"),
    ("quando eu disser, anota que estudo grafos", "condicao_futura"),
    ("anota que estudo grafos, mas pensando bem deixa quieto", "retratacao"),
    ("esquece, anota que estudo grafos", "mensagem_condicional"),
    ('anota que "estudo grafos"', "mensagem_condicional"),
    ("você anota que estudo grafos?", "pergunta"),
    ("anota e guarda que estudo grafos", "pedidos_multiplos"),
    ("anota que estudo grafos. Pesquisa o placar", "pedido_misto"),
    ("anota que estou estudando grafos e que trabalho com Java", "fato_composto"),
    ("anota isso", "fato_nao_admitido"),
    ("anota que eu acho que vai chover", "fato_nao_admitido"),
    ("anota que gosto de pizza sem cebola", "negacao_no_fato"),
    ("anota que estou estudando para a cirurgia", "tema_sensivel"),
    ("anota que estou lendo sobre depressão", "tema_sensivel"),
    ("anota que estou estudando religião", "tema_sensivel"),
    ("anota que estou estudando Fulano Silva Souza", "dado_protegido"),
    ("anota que meu editor é o Fufu", "dado_protegido"),
    ("anota que " + "estudo muito " * 12, "fato_longo"),
    # revisão independente (Codex): frases que passavam na r1
    ("Exemplo de comando, anota que estudo grafos.", "preambulo"),
    ("Anota que estudo grafos contanto que isso fique entre nós.", "fato_com_local"),
    ("Anota que estudo grafos e trabalho com Java.", "fato_composto"),
    ("anota que estudo grafos. Valeu", "fatos_multiplos"),
    ("Anota que uso insulina.", "fato_nao_admitido"),
    ("Anota que estudo na Escola Municipal Horizonte.", "fato_com_local"),
    ("anota que estudo grafos ou álgebra", "fato_composto"),
    # segunda revisão (Codex)
    ("Anota que estudo grafos, desenho mapas.", "fato_composto"),
    ("Anota que estudo matemática na Escola Municipal Horizonte.", "fato_com_local"),
    ("anota que estudo grafos e eu gosto de café", "fato_composto"),
    # terceira revisão (Codex): coordenação no complemento = mais de um fato
    ("Anota que estudo grafos e ensino cálculo.", "fato_composto"),
    ("anota que estou estudando estruturas de dados e algoritmos", "fato_composto"),   # falso positivo aceito
    ("não anota que estudo grafos. Pesquisa grafos", "pedido_misto"),                 # outro pedido nunca é engolido
])
def test_pedido_impedido_ou_fato_nao_comum_e_recusado(texto, motivo):
    d = pv.decidir_captura(texto, pv.abrir_turno(texto, REG))
    assert d.pedido and not d.permitido and d.motivo == motivo and d.fato == ""


@pytest.mark.parametrize("texto", ["estou estudando estruturas de dados", "o registro que estou estudando X",
                                   "lembra que eu estudo grafos?", "eu anotei que estudo grafos"])
def test_sem_pedido_de_anotar_nao_e_captura(texto):
    assert not pv.decidir_captura(texto, pv.abrir_turno(texto, REG)).pedido


def test_falha_de_classificacao_fecha(monkeypatch):
    monkeypatch.setattr(pv, "reconhecer", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x")))
    d = pv.decidir_captura(PEDIDO, pv.abrir_turno(PEDIDO, REG))
    assert not d.permitido and d.motivo in ("classificacao_falhou", "sem_contexto")


def test_contexto_fechado_ou_encerrado_nao_captura():
    ctx = pv.abrir_turno(PEDIDO, REG)
    ctx.encerrar()
    assert pv.decidir_captura(PEDIDO, ctx).motivo == "sem_contexto"
    assert pv.decidir_captura(PEDIDO, pv.contexto_fechado("x")).motivo == "sem_contexto"


# ═════════ núcleo: captura de ponta a ponta ═════════
def test_captura_grava_uma_vez_e_o_nucleo_responde_do_resultado(tmp_path):
    a = athena(tmp_path)
    texto, desfechos, contexto, _ = falar(a, PEDIDO)
    assert fatos(tmp_path) == [FATO]
    assert desfechos == [{"nome": "memoria", "desfecho": "confirmado", "motivo": "", "operacao": "capturar"}]
    assert texto == nucleo.RESPOSTA_GRAVADA and contexto is None    # resposta do núcleo, sem o modelo
    assert a.memoria.mensagens()[-1]["content"] == nucleo.RESPOSTA_GRAVADA


def test_memoria_desligada_nao_abre_nem_grava_e_diz_isso(tmp_path):
    a = athena(tmp_path, captura=False)
    texto, desfechos, contexto, _ = falar(a, PEDIDO)
    assert fatos(tmp_path) is None and not (tmp_path / "memoria").exists()
    assert desfechos[0]["desfecho"] == "indisponivel" and texto == nucleo.RESPOSTA_DESLIGADA and contexto is None


@pytest.mark.parametrize("fala", ["Anotei.", "Já pus isso na memória.", "Tá na minha memória.", "Guardei."])
def test_alegacao_de_anotar_fora_do_turno_de_captura_e_retida(tmp_path, fala):
    a = athena(tmp_path, resposta=fala)
    texto, _, _, eventos = falar(a, "valeu pela ajuda")
    assert texto == "" and any("anotação" in e.dado for e in eventos if e.tipo == "aviso")


def test_config_padrao_tem_captura_desligada():
    assert carregar().memoria_captura is False


def test_recusa_nao_grava_e_anotei_e_retido(tmp_path):
    a = athena(tmp_path)
    texto, desfechos, contexto, _ = falar(a, "anota que estou estudando para a cirurgia")
    assert not fatos(tmp_path) and desfechos[0]["desfecho"] == "recusado" and desfechos[0]["motivo"] == "tema_sensivel"
    assert texto.startswith("Não anotei:") and "sensível" in texto and contexto is None


def test_conversa_comum_nao_toca_no_armazem(tmp_path):
    a = athena(tmp_path, resposta="Legal!")
    falar(a, "estou estudando estruturas de dados")
    assert not (tmp_path / "memoria").exists()


def test_duplicata_e_atomica_e_informada(tmp_path):
    a = athena(tmp_path)
    falar(a, PEDIDO)
    texto, desfechos, contexto, _ = falar(a, "anota que  ESTOU estudando estruturas de dados")  # mesma normalização
    assert fatos(tmp_path) == [FATO] and desfechos[0]["motivo"] == "ja_existia" and texto == nucleo.RESPOSTA_JA_EXISTIA


def test_tombstone_impede_ressurreicao(tmp_path):
    a = athena(tmp_path)
    falar(a, PEDIDO)
    assert a._arm.esquecer(a._arm.chave_do_fato(FATO)).confirmado
    texto, desfechos, contexto, _ = falar(a, PEDIDO)
    assert fatos(tmp_path) == [] and desfechos[0]["motivo"] == "valor_esquecido" and "esquecido" in texto


def test_falha_do_armazem_nao_confirma(tmp_path, monkeypatch):
    a = athena(tmp_path)

    def quebra(ponto):
        if ponto == "gravar:antes_commit":
            raise sqlite3.OperationalError("disco cheio")
    a._armazem()._queda = quebra
    texto, desfechos, contexto, _ = falar(a, PEDIDO)
    assert fatos(tmp_path) == [] and desfechos[0]["desfecho"] == "falhou" and texto == nucleo.RESPOSTA_FALHOU


def test_armazem_que_nao_abre_falha_sem_gravar(tmp_path, monkeypatch):
    monkeypatch.setattr(pe, "Armazem", lambda *a, **k: (_ for _ in ()).throw(pe.ErroArmazem("chave divergente")))
    a = athena(tmp_path)
    texto, desfechos, _, _ = falar(a, PEDIDO)
    assert desfechos[0] == {"nome": "memoria", "desfecho": "falhou", "motivo": "armazem_indisponivel",
                            "operacao": "capturar"}
    assert texto == nucleo.RESPOSTA_FALHOU and a._arm is None


def test_reinicio_preserva_o_fato_e_a_duplicata(tmp_path):
    a = athena(tmp_path)
    falar(a, PEDIDO)
    a.dormir()
    b = athena(tmp_path)
    _, desfechos, _, _ = falar(b, PEDIDO)
    assert fatos(tmp_path) == [FATO] and desfechos[0]["motivo"] == "ja_existia"
    assert b._arm.verificar()["problemas"] == []


def test_captura_concorrente_do_mesmo_fato_grava_uma_vez(tmp_path):
    instancias = [athena(tmp_path) for _ in range(4)]
    barreira, motivos, erros = threading.Barrier(4), [], []

    def falar_junto(a):
        barreira.wait()
        try:
            motivos.append(falar(a, PEDIDO)[1][0]["motivo"])
        except Exception as exc:  # noqa: BLE001
            erros.append(repr(exc))
    threads = [threading.Thread(target=falar_junto, args=(a,)) for a in instancias]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert erros == [] and fatos(tmp_path) == [FATO]
    assert sorted(motivos) == ["", "ja_existia", "ja_existia", "ja_existia"]


def test_nada_do_fato_vaza_em_eventos_nem_no_banco_fora_do_valor(tmp_path):
    a = athena(tmp_path)
    _, _, _, eventos = falar(a, f"anota que estou estudando grafos {s.CPF}")       # recusado (dado protegido)
    _, _, _, eventos2 = falar(a, PEDIDO)
    publico = json.dumps([e.dado for e in eventos + eventos2 if e.tipo in ("desfecho", "aviso", "ferramenta")],
                         ensure_ascii=False)
    assert "estruturas" not in publico and s.CPF not in publico
    con = sqlite3.connect(tmp_path / "memoria" / "memoria.db")
    try:
        bruto = repr(con.execute("SELECT * FROM origens").fetchall() + con.execute("SELECT * FROM eventos").fetchall())
    finally:
        con.close()
    assert "Anota" not in bruto and "estruturas" not in bruto and s.CPF not in bruto   # origem só como HMAC
    assert (tmp_path / "memoria" / "memoria.db").read_bytes().count(s.CPF.encode()) == 0


def test_gravar_fato_deriva_chave_opaca_e_estavel(tmp_path):
    arm = pe.Armazem(tmp_path, REG)
    k1, k2 = arm.chave_do_fato(FATO), arm.chave_do_fato("  Estou ESTUDANDO estruturas de dados ")
    assert k1 == k2 and k1.startswith("f1-") and "estud" not in k1 and len(k1) <= pe.MAX_CHAVE
    assert arm.gravar_fato(FATO, origem=PEDIDO, turno="a1").confirmado
    r = arm.gravar_fato(FATO, origem=PEDIDO, turno="a2")
    assert r.confirmado and r.dados == {"ja_existia": True}
    arm.fechar()
    assert arm.gravar_fato(FATO, origem=PEDIDO, turno="a3").desfecho == Desfecho.INDISPONIVEL


# ═════════ revisão independente (Codex): bloqueadores e riscos da r1 ═════════
def test_erro_depois_do_commit_e_conferido_e_confirmado(tmp_path):
    a = athena(tmp_path)

    def quebra(ponto):
        if ponto == "gravar:apos_commit":
            raise RuntimeError("queda depois do commit")
    a._armazem()._queda = quebra
    texto, desfechos, _, _ = falar(a, PEDIDO)
    assert fatos(tmp_path) == [FATO] and desfechos[0]["motivo"] == "verificado_apos_erro"
    assert texto == nucleo.RESPOSTA_GRAVADA


def test_erro_sem_como_conferir_e_indeterminado(tmp_path, monkeypatch):
    a = athena(tmp_path)
    arm = a._armazem()
    monkeypatch.setattr(arm, "gravar_fato", lambda *x, **k: (_ for _ in ()).throw(RuntimeError("x")))
    monkeypatch.setattr(arm, "turno_de_origem", lambda *x, **k: None)
    texto, desfechos, _, _ = falar(a, PEDIDO)
    assert desfechos[0]["desfecho"] == "pendente" and texto == nucleo.RESPOSTA_INDETERMINADA


def test_espaco_de_chaves_da_captura_e_reservado(tmp_path):
    arm = pe.Armazem(tmp_path, REG)
    k = arm.chave_do_fato(FATO)
    assert arm.gravar(k, "outro valor sintetico", origem="anota que x", turno="a1").motivo == "campos_invalidos"
    assert arm.gravar("jogo", "xadrez sintetico", origem="anota que x", turno="a1",
                      apelidos=(k,)).motivo == "campos_invalidos"
    assert arm.gravar(k.upper(), "outro valor sintetico", origem="anota que x", turno="a1").motivo == "campos_invalidos"


def test_chave_ocupada_por_outro_valor_nao_vira_ja_existia(tmp_path):
    arm = pe.Armazem(tmp_path, REG)
    assert arm.gravar(arm.chave_do_fato(FATO), "outro valor sintetico", origem="anota que x", turno="a1",
                      _captura=True).confirmado                    # só por dentro (simula corrupção do namespace)
    r = arm.gravar_fato(FATO, origem=PEDIDO, turno="a2")
    assert r.desfecho == Desfecho.RECUSADO and r.motivo == "chave_conflitante"


def test_duplicata_nao_e_evidencia_de_gravacao(tmp_path):
    arm = pe.Armazem(tmp_path, REG)
    assert arm.gravar_fato(FATO, origem=PEDIDO, turno="a1").evidencias == {"gravacao"}
    assert arm.gravar_fato(FATO, origem=PEDIDO, turno="a2").evidencias == {"memoria_existente"}


def test_diario_ligado_nao_recebe_o_fato(tmp_path):
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, memoria_captura=True, ferramentas_ativas=False,
                              diario_v1=True)
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = CerebroFalso(), s.registro()
    falar(a, PEDIDO)
    diario = "".join(f.read_text(encoding="utf-8") for f in (tmp_path / "conversas").glob("*.jsonl"))
    assert "estruturas" not in diario and "[pedido de anotação]" in diario


def test_instancia_compartilhada_entre_threads(tmp_path):
    a = athena(tmp_path)
    falas = [f"anota que estou estudando assunto{i} sintetico" for i in range(6)]
    barreira, erros = threading.Barrier(len(falas)), []

    def f(t):
        barreira.wait()
        try:
            list(a.responder(t))
        except Exception as exc:  # noqa: BLE001
            erros.append(repr(exc))
    threads = [threading.Thread(target=f, args=(t,)) for t in falas]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert erros == [] and sorted(fatos(tmp_path)) == sorted(t.removeprefix("anota que ") for t in falas)


def test_proibicao_de_gravar_nao_tira_a_busca():
    ctx = pv.abrir_turno("Não grava áudio. Pesquisa grafos.", REG)
    assert ctx.valido and any(p.escopo == "consulta" for p in ctx.permissoes)


def test_recurso_sem_as_listas_da_memoria_continua_valido(tmp_path):
    from athena import lexico
    dados = json.loads(lexico.CAMINHO_RECURSOS.read_text(encoding="utf-8")) if hasattr(lexico, "CAMINHO_RECURSOS") \
        else json.loads((pe.Path(lexico.__file__).parent / "recursos" / "lexico_pt_br.json").read_text(encoding="utf-8"))
    for nome in ("pedido_anotacao", "fatos_comuns", "temas_sensiveis", "recusas_de_memoria"):
        dados.pop(nome)
    rec = lexico.validar_recursos(dados)
    assert rec.disponivel and rec.listas["pedido_anotacao"] == ()
    assert lexico.analisar("pesquisa grafos", rec).de(lexico.TipoEvidencia.PEDIDO_BUSCA)


# ═════════ segunda revisão (Codex): autoria, histórico e pedido misto ═════════
def test_erro_com_fato_gravado_por_outro_turno_nao_vira_anotado(tmp_path, monkeypatch):
    a = athena(tmp_path)
    falar(a, PEDIDO)                                            # gravado num turno anterior
    arm = a._armazem()
    monkeypatch.setattr(arm, "gravar_fato", lambda *x, **k: (_ for _ in ()).throw(RuntimeError("antes da escrita")))
    texto, desfechos, _, _ = falar(a, PEDIDO)
    assert desfechos[0]["motivo"] == "ja_existia" and texto == nucleo.RESPOSTA_JA_EXISTIA


def test_erro_sem_fato_e_falha(tmp_path, monkeypatch):
    a = athena(tmp_path)
    arm = a._armazem()
    monkeypatch.setattr(arm, "gravar_fato", lambda *x, **k: (_ for _ in ()).throw(RuntimeError("x")))
    texto, desfechos, _, _ = falar(a, PEDIDO)
    assert desfechos[0]["motivo"] == "erro_sem_gravacao" and texto == nucleo.RESPOSTA_FALHOU


def test_turno_de_origem_identifica_quem_gravou(tmp_path):
    arm = pe.Armazem(tmp_path, REG)
    assert arm.turno_de_origem(FATO) == ""
    arm.gravar_fato(FATO, origem=PEDIDO, turno="ab12")
    assert arm.turno_de_origem(FATO) == "ab12"


@pytest.mark.parametrize("pedido", [PEDIDO, "anota que estou fazendo terapia", "não anota que estudo grafos"])
def test_historico_guarda_marcador_e_nao_o_pedido(tmp_path, pedido):
    a = athena(tmp_path)
    falar(a, pedido)
    historico = json.dumps(a.memoria.mensagens(), ensure_ascii=False)
    assert "estruturas" not in historico and "terapia" not in historico and "grafos" not in historico
    assert nucleo.MARCADOR_PEDIDO_DE_ANOTACAO in historico


@pytest.mark.parametrize("captura", [False, True])
def test_pedido_misto_nao_toma_o_turno(tmp_path, captura):
    a = athena(tmp_path, captura=captura, resposta="Anotei e pesquisei.")
    texto, desfechos, contexto, _ = falar(a, "Anota que estudo grafos. Pesquisa grafos.")
    assert contexto is not None and "NADA foi gravado" in contexto        # o modelo atende o resto
    assert desfechos[0]["nome"] == "memoria" and desfechos[0]["desfecho"] in ("recusado", "indisponivel")
    assert not fatos(tmp_path) and "Anotei" not in texto                   # "anotei" sem gravação: retido


def test_pedido_misto_executa_a_busca_de_verdade(tmp_path, monkeypatch):
    from athena import ferramentas as fer, rede
    from athena.cerebro import ChamadaFerramenta
    saidas = []
    monkeypatch.setattr(fer, "LER_AUTOMATICO", 0)
    monkeypatch.setattr(fer, "_buscar", lambda lib, tipo, ctx: saidas.append(rede.conteudo(lib, ctx))
                        or [{"title": "t", "href": "https://ge.globo.com/x", "body": "b"}])

    class ComBusca(CerebroFalso):
        def __init__(self):
            super().__init__()
            self.rodadas = [[Evento("ferramentas", [ChamadaFerramenta("buscar_web", {"consulta": "grafos"})])],
                            [Evento("texto", "Achei sobre grafos.")]]

        def conversar(self, mensagens, ferramentas=None, pensar=False):
            self.enviadas.append(mensagens)
            yield from self.rodadas.pop(0)
    cfg = dataclasses.replace(carregar(), pasta_dados=tmp_path, memoria_captura=True)
    a = nucleo.Athena(cfg)
    a.cerebro, a.registro = ComBusca(), s.registro()
    eventos = list(a.responder("não anota que estudo grafos. Pesquisa grafos"))
    assert saidas == ["grafos"] and not fatos(tmp_path)
    assert "Achei sobre grafos." in "".join(e.dado for e in eventos if e.tipo == "texto")


def test_lexico_quebrado_nao_transforma_todo_turno_em_recusa_de_anotacao(tmp_path, monkeypatch):
    a = athena(tmp_path, resposta="Oi!")
    monkeypatch.setattr(pv.lexico, "analisar", lambda *x, **k: (_ for _ in ()).throw(RuntimeError("x")))
    texto, desfechos, contexto, _ = falar(a, "oi, tudo bem?")
    assert contexto is not None and not [d for d in desfechos if d["nome"] == "memoria"]   # turno normal, modelo chamado
    assert texto in ("Oi!", "[Não consegui conferir esta parte da resposta com segurança, então ela não foi exibida.]")
    assert not (tmp_path / "memoria").exists()
