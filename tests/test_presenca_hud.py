"""F04.0 — HUD (protótipo com eventos sintéticos): projeção de presença, contrato aditivo do núcleo e
apresentação sem rede/dispositivos. O HUD só pode mostrar o que o núcleo CONFIRMOU."""
import dataclasses
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from athena import presenca
from athena.cerebro import Evento
from athena.presenca import Projecao

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "experimentos" / "f04_hud"))
from roteiros import ROTEIROS  # noqa: E402


def rodar(eventos):
    p = Projecao()
    return [p.aplicar(e) for e in eventos][-1]


def inicio(turno="t1"):
    return [{"tipo": "pronta", "dado": {"ocupada": False}}, {"tipo": "inicio", "dado": {"turno": turno}}]


# ── evidência antes de estado ──
@pytest.mark.parametrize("desfecho, motivo, operacao, efetivada", [
    ("confirmado", "", "capturar", True), ("confirmado", "ja_existia", "capturar", False),
    ("pendente", "indeterminado", "esquecer", False), ("confirmado", "", "consultar", False),
    ("recusado", "tema_sensivel", "capturar", False), ("confirmado", "", "", False),   # sem operação: genérico
])
def test_memoria_so_conta_como_feita_com_confirmacao_e_operacao(desfecho, motivo, operacao, efetivada):
    q = rodar(inicio() + [{"tipo": "desfecho", "dado": {"nome": "memoria", "desfecho": desfecho, "motivo": motivo,
                                                        "operacao": operacao}}])
    assert q.memoria[0].efetivada is efetivada


def test_ferramenta_anunciada_nao_e_efeito():
    q = rodar(inicio() + [{"tipo": "ferramenta", "dado": {"nome": "buscar_web"}}, {"tipo": "texto", "dado": "x"},
                          {"tipo": "fim"}])
    assert q.ferramentas_anunciadas == ("buscar_web",) and q.ferramentas == ()


def test_reflexao_e_pulso_que_cede_ao_texto():
    p = Projecao()
    for e in inicio():
        p.aplicar(e)
    assert p.aplicar({"tipo": "pensamento"}).fase == "refletindo"
    q = p.aplicar({"tipo": "texto", "dado": "a"})
    assert q.fase == "respondendo" and not q.refletindo


def test_queda_no_meio_e_conclusao_desconhecida_e_esquece_capacidades():
    q = rodar([{"tipo": "capacidades", "dado": {"busca": "laboratorio"}}] + inicio() +
              [{"tipo": "texto", "dado": "parcial"}, {"tipo": "desconexao"}])
    assert q.sessao == "indisponivel" and q.conclusao == "desconhecida" and q.capacidades == {}


def test_ocupada_nao_derruba_o_turno_atual_e_evento_de_outro_turno_e_ignorado():
    q = rodar(inicio("t9") + [{"tipo": "texto", "dado": "a", "turno": "t9", "seq": 1}, {"tipo": "ocupada"},
                              {"tipo": "desfecho", "dado": {"nome": "memoria", "desfecho": "confirmado",
                                                            "operacao": "capturar"}, "turno": "t8"}])
    assert q.turno == "t9" and q.fase == "respondendo" and q.memoria == ()


def test_seq_duplicado_e_ignorado():
    q = rodar(inicio() + [{"tipo": "aviso", "dado": "x", "seq": 1}, {"tipo": "aviso", "dado": "x", "seq": 1}])
    assert q.avisos == ("x",)


def test_tipo_desconhecido_e_eventos_fora_de_turno_nao_mudam_nada():
    p = Projecao()
    antes = p.aplicar({"tipo": "pronta"})
    assert p.aplicar({"tipo": "novidade", "dado": 1}) == antes
    assert p.aplicar({"tipo": "texto", "dado": "sem turno"}) == antes    # texto fora de turno não inventa resposta


def test_erro_de_turno_e_de_sessao_tem_escopos_diferentes():
    assert rodar(inicio() + [{"tipo": "erro", "dado": {"escopo": "turno"}}]).sessao == "pronta"
    assert rodar(inicio() + [{"tipo": "erro", "dado": {"escopo": "sessao"}}]).sessao == "indisponivel"


def test_quadro_nunca_carrega_texto_da_conversa_nem_argumentos():
    sentinela = "SENTINELA-gosto-de-xadrez"
    q = rodar(inicio() + [{"tipo": "texto", "dado": sentinela},
                          {"tipo": "ferramenta", "dado": {"nome": "buscar_web", "argumentos": {"consulta": sentinela}}},
                          {"tipo": "pensamento", "dado": sentinela}, {"tipo": "fim"}])
    assert sentinela not in json.dumps(q.para_json(), ensure_ascii=False)


def test_fontes_so_com_link_http_e_sem_duplicar():
    f = {"ref": 1, "titulo": "T", "site": "a.example", "url": "https://a.example/x", "pagina_aberta": True}
    q = rodar(inicio() + [{"tipo": "fontes", "dado": [f, f, {"ref": 2, "url": "javascript:alert(1)"}]}])
    assert len(q.fontes) == 1 and q.fontes[0]["pagina_aberta"] is False   # o quadro não aceita "página aberta"


def test_capacidades_vem_da_config_e_nunca_dizem_microfone_ou_tela():
    from athena.config import carregar
    cfg = carregar(RAIZ / "config" / "athena_lab_web.toml")
    c = presenca.capacidades_de(cfg)
    assert c == {"busca": "desligada", "memoria_captura": False, "memoria_recuperacao": False,
                 "microfone": False, "tela": False}
    c2 = presenca.capacidades_de(dataclasses.replace(cfg, ferramentas_ativas=True, rede_real=True, memoria_captura=True))
    assert c2["busca"] == "rede_real" and c2["memoria_captura"] is True


@pytest.mark.parametrize("nome", sorted(ROTEIROS))
def test_roteiro_e_deterministico(nome):
    eventos = ROTEIROS[nome][1]
    assert [Projecao().aplicar(e) for e in eventos[:1]] and rodar(eventos) == rodar(eventos)


# ── contrato aditivo do núcleo ──
def test_nucleo_emite_fontes_estruturadas_iguais_ao_rodape(tmp_path):
    from test_piloto_pesquisa import Transporte, athena_piloto
    a = athena_piloto(tmp_path, Transporte(), roteiros=[[Evento("texto", "Foi 2 a 1 [1].")]])
    eventos = list(a.responder("qual o placar do jogo de ontem?"))
    fontes = [e.dado for e in eventos if e.tipo == "fontes"]
    rodape = [e.dado for e in eventos if e.tipo == "texto" and "Fontes (" in e.dado]
    assert len(fontes) == 1 and len(rodape) == 1
    assert fontes[0][0]["url"] in rodape[0] and fontes[0][0]["pagina_aberta"] is False


def test_nucleo_marca_a_operacao_de_memoria(tmp_path):
    from test_memoria_manutencao import GRAFOS, athena, falar
    a = athena(tmp_path)
    ops = [falar(a, t)[1][0].get("operacao") for t in
           (f"anota que {GRAFOS}", "lista minhas anotações", f"esquece que {GRAFOS}")]
    assert ops == ["capturar", "consultar", "esquecer"]


# ── apresentação: sem rede, sem dispositivos, sem imagens privadas, replays em dia ──
WEB = RAIZ / "athena" / "web"


def test_replays_versionados_estao_em_dia_com_a_projecao():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gerar", RAIZ / "experimentos" / "f04_hud" / "gerar_replays.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert (WEB / "hud_replays.js").read_text(encoding="utf-8") == mod.gerar()


def test_hud_nao_usa_rede_nem_dispositivos():
    js = (WEB / "hud.js").read_text(encoding="utf-8")
    html = (WEB / "hud.html").read_text(encoding="utf-8")
    proibidos = ("getUserMedia", "getDisplayMedia", "mediaDevices", "fetch(", "XMLHttpRequest",   # WebSocket: test_hud_ao_vivo
                 "sendBeacon", "eval(", "new Function", "localStorage", "geolocation", "Notification")
    assert not [p for p in proibidos if p in js]
    assert "connect-src 'self'" in html and not re.search(r"""(src|href)=["']https?://""", html)


def test_innerhtml_so_com_modelo_constante():
    js = (WEB / "hud.js").read_text(encoding="utf-8")
    usos = [l.strip() for l in js.splitlines() if "innerHTML" in l]
    assert usos == ["av.innerHTML = svgAvatar(pose); // modelo constante (sem dados do quadro)"]


def test_presenca_so_usa_biblioteca_padrao():
    import ast
    arvore = ast.parse((RAIZ / "athena" / "presenca.py").read_text(encoding="utf-8"))
    modulos = {n.module.split(".")[0] if isinstance(n, ast.ImportFrom) else a.name.split(".")[0]
               for n in ast.walk(arvore) if isinstance(n, (ast.Import, ast.ImportFrom))
               for a in (n.names if isinstance(n, ast.Import) else [n])}
    assert modulos <= {"__future__", "dataclasses"}


def test_nenhuma_imagem_do_acervo_no_repositorio():
    rastreados = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True).stdout.split()
    assert not [f for f in rastreados if re.search(r"\.(png|gif|jpe?g|webp)$", f, re.I)]


# ── revisão do Codex (F04.0 r1) ──
@pytest.mark.parametrize("encerramento", [{"tipo": "fim", "turno": "t8"}, {"tipo": "fim", "turno": "t9", "seq": 1},
                                          {"tipo": "erro", "dado": {"escopo": "turno"}, "turno": "t8"}])
def test_encerramento_atrasado_ou_fora_de_ordem_nao_fecha_o_turno_atual(encerramento):
    q = rodar(inicio("t9") + [{"tipo": "texto", "dado": "a", "turno": "t9", "seq": 2}, encerramento])
    assert q.turno == "t9" and q.fase == "respondendo" and q.conclusao == ""


def test_inicio_duplicado_ou_durante_outro_turno_nao_substitui_o_quadro():
    q = rodar(inicio("t9") + [{"tipo": "desfecho", "dado": {"nome": "memoria", "desfecho": "confirmado",
                                                            "operacao": "capturar"}},
                              {"tipo": "inicio", "dado": {"turno": "t8"}}, {"tipo": "inicio", "dado": {"turno": "t9"}}])
    assert q.turno == "t9" and len(q.memoria) == 1


def test_desconexao_vale_mesmo_com_turno_diferente():
    assert rodar(inicio("t9") + [{"tipo": "desconexao", "turno": "t1"}]).sessao == "indisponivel"


def test_reflexao_cede_a_desfecho():
    q = rodar(inicio() + [{"tipo": "pensamento"}, {"tipo": "desfecho", "dado": {"nome": "buscar_web",
                                                                                "desfecho": "confirmado"}}])
    assert q.fase == "processando" and not q.refletindo


def test_sem_desfecho_correlaciona_por_nome():
    q = rodar(inicio() + [{"tipo": "ferramenta", "dado": {"nome": "buscar_web"}},
                          {"tipo": "desfecho", "dado": {"nome": "status_do_pc", "desfecho": "confirmado"}}])
    assert q.sem_desfecho == ("buscar_web",) and q.para_json()["sem_desfecho"] == ["buscar_web"]


def test_fonte_com_dado_protegido_na_url_perde_o_link(tmp_path):
    from test_piloto_pesquisa import Transporte, athena_piloto
    segredo = "sk-SENTINELA1234567890abcdef"
    t = Transporte([{"title": "Placar", "href": f"https://esporte.exemplo.com.br/jogo?token={segredo}", "body": "2 a 1"}])
    a = athena_piloto(tmp_path, t, roteiros=[[Evento("texto", "Foi 2 a 1 [1].")]])
    a.registro = a.registro.aprender(f"minha chave é {segredo}")
    eventos = list(a.responder("qual o placar do jogo de ontem?"))
    publicado = json.dumps([e.dado for e in eventos if e.tipo == "fontes"], ensure_ascii=False)
    assert segredo not in publicado
    assert [e for e in eventos if e.tipo == "fontes"], "o evento fontes precisa existir (senão o teste é vazio)"
    for e in eventos:
        if e.tipo == "fontes":
            assert all(f["url"] in ("",) or segredo not in f["url"] for f in e.dado)


def test_hud_nao_tem_link_clicavel_nem_diz_pronta_sem_sessao():
    js = (WEB / "hud.js").read_text(encoding="utf-8")
    assert 'createElement("a")' not in js and ".href" not in js
    assert '"Aguardando o serviço"' in js


def test_inicio_antigo_com_hud_ocioso_nao_reabre_turno_encerrado():
    q = rodar([{"tipo": "pronta"}, {"tipo": "inicio", "dado": {"turno": "t8"}}, {"tipo": "fim"},
               {"tipo": "inicio", "dado": {"turno": "t9"}}, {"tipo": "texto", "dado": "a"}, {"tipo": "fim"},
               {"tipo": "inicio", "dado": {"turno": "t8"}}])
    assert q.turno == "t9" and q.fase == "ociosa" and q.conclusao == "concluido"
