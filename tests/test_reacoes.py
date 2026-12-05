"""F04/F05 (experimental) — contrato de reações: IDs estáveis, prioridade, pulsos, retorno à neutra,
sincronia com a voz e manifesto de recursos com caminhos seguros (F-ADR-008)."""
import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from athena import reacoes as r
from athena.presenca import OperacaoMemoria, Quadro, ResultadoFerramenta
from athena.reacoes import Diretor, carregar_manifesto

RAIZ = Path(__file__).resolve().parent.parent
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
GIF = b"GIF89a" + b"\x00" * 16
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 8


def manifesto(tmp_path, expressoes, arquivos=None, **extra):
    acervo = tmp_path / "acervo"
    acervo.mkdir(exist_ok=True)
    for nome, conteudo in (arquivos or {}).items():
        (acervo / nome).parent.mkdir(parents=True, exist_ok=True)
        (acervo / nome).write_bytes(conteudo)
    arq = tmp_path / "manifesto.json"
    arq.write_text(json.dumps({"versao": 1, "expressoes": expressoes, **extra}), encoding="utf-8")
    return carregar_manifesto(arq, acervo)


def turno(t="t1", **kw):
    return Quadro(sessao="pronta", fase="processando", turno=t, **kw)


# ── prioridade e retorno ──
@pytest.mark.parametrize("quadro, esperado", [
    (Quadro(), ("neutra", "neutra")),
    (Quadro(sessao="pronta", fase="processando", turno="t"), ("foco", "fase")),
    (Quadro(sessao="pronta", fase="refletindo", turno="t"), ("reflexiva", "fase")),
    (Quadro(sessao="pronta", fase="respondendo", turno="t", fala="falando"), ("falando", "audio")),
    (Quadro(sessao="indisponivel", fala="falando"), ("ausente", "erro")),
    (Quadro(sessao="pronta", erro="turno", fala="falando"), ("alerta", "erro")),
    (Quadro(sessao="pronta", fala="sintetizando"), ("neutra", "neutra")),
])
def test_prioridade_das_camadas(quadro, esperado):
    c = Diretor().aplicar(quadro, 0)
    assert (c.expressao, c.camada) == esperado and c.recurso is None


def test_confirmacao_de_memoria_e_pulso_curto_que_volta_a_base():
    d = Diretor()
    d.aplicar(turno(), 0)
    c = d.aplicar(turno(memoria=(OperacaoMemoria("capturar", "confirmado"),)), 100)
    assert (c.expressao, c.camada, c.repetir) == ("confirmacao", "pulso", "uma_vez")
    assert 0 < c.pulso_ate_ms - 100 <= r.PULSO_MS_MAX
    assert d.avancar(c.pulso_ate_ms - 1).expressao == "confirmacao"
    assert d.avancar(c.pulso_ate_ms).expressao == "foco"
    fim = d.aplicar(replace(turno(memoria=(OperacaoMemoria("capturar", "confirmado"),)), fase="ociosa"),
                    c.pulso_ate_ms + 10)
    assert fim.expressao == "neutra"


def test_pulso_dispara_uma_vez_por_evidencia():
    d = Diretor()
    q = turno(memoria=(OperacaoMemoria("capturar", "confirmado"),))
    c = d.aplicar(q, 0)
    assert c.expressao == "confirmacao"
    assert d.aplicar(q, 2000).expressao == "foco"          # mesmo quadro de novo: sem novo pulso


@pytest.mark.parametrize("op, esperado", [
    (OperacaoMemoria("capturar", "confirmado", "ja_existia"), "foco"),   # já existia: não é efeito
    (OperacaoMemoria("consultar", "confirmado"), "foco"),
    (OperacaoMemoria("esquecer", "pendente", "indeterminado"), "foco"),
    (OperacaoMemoria("capturar", "recusado", "tema_sensivel"), "recusa"),
    (OperacaoMemoria("capturar", "falhou"), "falha"),
])
def test_so_desfecho_real_vira_reacao(op, esperado):
    assert Diretor().aplicar(turno(memoria=(op,)), 0).expressao == esperado


def test_anuncio_de_ferramenta_nunca_celebra():
    assert Diretor().aplicar(turno(ferramentas_anunciadas=("buscar_web",)), 0).expressao == "foco"


def test_varias_evidencias_juntas_escolhe_a_mais_prioritaria():
    q = turno(ferramentas=(ResultadoFerramenta("buscar_web", "confirmado"),),
              memoria=(OperacaoMemoria("capturar", "falhou"),), fontes=({"ref": 1, "url": ""},))
    assert Diretor().aplicar(q, 0).expressao == "falha"


def test_pulso_menor_nao_substitui_maior_ativo():
    d = Diretor()
    d.aplicar(turno(memoria=(OperacaoMemoria("capturar", "falhou"),)), 0)
    c = d.aplicar(turno(memoria=(OperacaoMemoria("capturar", "falhou"),), fontes=({"ref": 1, "url": ""},)), 50)
    assert c.expressao == "falha"


def test_pulso_preemptado_pela_fala_e_descartado_nao_volta_depois():
    d = Diretor()
    q = turno(memoria=(OperacaoMemoria("capturar", "confirmado"),))
    d.aplicar(q, 0)
    assert d.aplicar(replace(q, fala="falando"), 100).expressao == "falando"
    assert d.aplicar(replace(q, fala="ociosa"), 200).expressao == "foco"


def test_entre_trechos_a_expressao_nao_pisca_mas_a_ponte_tem_limite():
    d = Diretor()
    base = Quadro(sessao="pronta", turno="t1")
    d.aplicar(replace(base, fala="falando"), 0)
    c = d.aplicar(replace(base, fala="sintetizando"), 1000)
    assert (c.expressao, c.intensidade) == ("falando", "baixa")
    assert d.avancar(1000 + r.PONTE_FALA_MS - 1).expressao == "falando"
    assert d.avancar(1000 + r.PONTE_FALA_MS).expressao == "neutra"      # síntese lenta: não finge fala
    assert d.aplicar(replace(base, fala="ociosa"), 1100).expressao == "neutra"


def test_pulso_nao_dispara_com_erro_ativo():
    c = Diretor().aplicar(turno(erro="turno", memoria=(OperacaoMemoria("capturar", "confirmado"),)), 0)
    assert c.expressao == "alerta"


def test_novo_turno_zera_pulso_e_intencao():
    d = Diretor()
    d.aplicar(turno("t1"), 0)
    d.definir_intencao("curiosa", "media")
    assert d.aplicar(replace(turno("t1"), fase="ociosa"), 10).expressao == "curiosa"
    d.aplicar(turno("t1", memoria=(OperacaoMemoria("capturar", "confirmado"),)), 20)
    assert d.aplicar(replace(turno("t2"), fase="ociosa"), 30).expressao == "neutra"


def test_intencao_desconhecida_e_ignorada():
    d = Diretor()
    d.aplicar(replace(turno(), fase="ociosa"), 0)
    d.definir_intencao("furiosa")
    d.definir_intencao("curiosa", "maxima")
    assert d.avancar(1).expressao == "neutra"


def test_discreto_so_deixa_falha_e_recusa_e_limita_intensidade():
    d = Diretor(discreto=True)
    assert d.aplicar(turno(memoria=(OperacaoMemoria("capturar", "confirmado"),)), 0).expressao == "foco"
    c = d.aplicar(turno(memoria=(OperacaoMemoria("capturar", "confirmado"), OperacaoMemoria("x", "falhou"))), 10)
    assert c.expressao == "falha" and c.intensidade == "baixa"


def test_movimento_reduzido_zera_transicao():
    assert Diretor(movimento_reduzido=True).aplicar(Quadro(), 0).transicao_ms == 0
    assert Diretor().aplicar(Quadro(), 0).transicao_ms == r.TRANSICAO_MS_PADRAO


def test_logica_nao_depende_da_arte(tmp_path):
    m = manifesto(tmp_path, {"foco": {"recursos": [{"arquivo": "foco.png"}]}}, {"foco.png": PNG})
    q = turno(memoria=(OperacaoMemoria("capturar", "confirmado"),))
    com, sem = Diretor(m), Diretor()
    for t, quadro in enumerate([turno(), q, replace(q, fala="falando"), replace(q, fase="ociosa")]):
        a, b = com.aplicar(quadro, t * 300), sem.aplicar(quadro, t * 300)
        assert (a.expressao, a.camada) == (b.expressao, b.camada)


# ── manifesto: recurso, alternativas e ausência ──
def test_manifesto_versionado_carrega_sem_diagnostico_e_tudo_cai_no_embutido():
    m = carregar_manifesto(RAIZ / "athena" / "recursos" / "reacoes_manifesto.json", RAIZ / "athena" / "recursos")
    assert m.diagnosticos == [] and all(m.resolver(i) is None for i in r.IDS)
    assert set(m.alternativas) >= set(r.IDS)


def test_resolver_segue_alternativas_ate_neutra(tmp_path):
    m = manifesto(tmp_path, {"neutra": {"recursos": [{"arquivo": "n.png"}]},
                             "curiosa": {"recursos": [{"arquivo": "c.gif"}]}},
                  {"n.png": PNG, "c.gif": GIF})
    assert m.resolver("fontes").arquivo == "c.gif"          # fontes → curiosa
    assert m.resolver("reflexiva").arquivo == "n.png"       # reflexiva → foco → neutra
    assert m.resolver("neutra").tipo == "imagem"


def test_alternativas_em_ciclo_nao_travam(tmp_path):
    m = manifesto(tmp_path, {"foco": {"alternativas": ["seria"]}, "seria": {"alternativas": ["foco"]}})
    assert m.resolver("foco") is None


def test_intensidade_e_movimento_reduzido_escolhem_a_variante(tmp_path):
    m = manifesto(tmp_path, {"falando": {"recursos": [
        {"arquivo": "f_alta.mp4", "intensidade": "alta"}, {"arquivo": "f.gif"}, {"arquivo": "f.png"}]}},
        {"f_alta.mp4": MP4, "f.gif": GIF, "f.png": PNG})
    assert m.resolver("falando", "alta").arquivo == "f_alta.mp4"
    assert m.resolver("falando", "media").arquivo == "f.gif"
    assert m.resolver("falando", "alta", movimento_reduzido=True).arquivo == "f.png"


def test_diretor_entrega_o_recurso_e_o_modo_de_repeticao(tmp_path):
    m = manifesto(tmp_path, {"confirmacao": {"recursos": [{"arquivo": "ok.gif"}], "duracao_ms": 5000}},
                  {"ok.gif": GIF})
    c = Diretor(m).aplicar(turno(memoria=(OperacaoMemoria("capturar", "confirmado"),)), 0)
    assert c.recurso.arquivo == "ok.gif" and c.repetir == "uma_vez" and c.pulso_ate_ms == r.PULSO_MS_MAX


@pytest.mark.parametrize("arquivo, codigo", [
    ("../fora.png", "caminho_invalido"), ("a/../../fora.png", "caminho_invalido"),
    ("C:/Windows/x.png", "caminho_invalido"), ("/etc/x.png", "caminho_invalido"),
    ("\\\\servidor\\c\\x.png", "caminho_invalido"), ("https://site.com/x.png", "caminho_invalido"),
    ("x.png:fluxo", "caminho_invalido"), ("x.png.", "caminho_invalido"), ("x .png ", "caminho_invalido"),
    ("pasta//x.png", "caminho_invalido"), ("x.svg", "extensao_nao_permitida"), ("x.html", "extensao_nao_permitida"),
    ("nao_existe.png", "recurso_ausente"), ("falso.png", "recurso_corrompido"), ("", "caminho_invalido"),
])
def test_caminhos_perigosos_ou_ruins_sao_rejeitados(tmp_path, arquivo, codigo):
    m = manifesto(tmp_path, {"foco": {"recursos": [{"arquivo": arquivo}]}}, {"falso.png": b"nao sou png"})
    assert m.resolver("foco") is None and f"{codigo}:foco" in m.diagnosticos


def test_tipo_declarado_tem_que_bater_com_a_extensao(tmp_path):
    m = manifesto(tmp_path, {"foco": {"recursos": [{"arquivo": "x.png", "tipo": "video"}]}}, {"x.png": PNG})
    assert "tipo_incompativel:foco" in m.diagnosticos


def test_junction_ou_link_que_escapa_da_raiz_e_rejeitado(tmp_path):
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "x.png").write_bytes(PNG)
    acervo = tmp_path / "acervo"
    acervo.mkdir()
    try:
        import _winapi
        _winapi.CreateJunction(str(fora), str(acervo / "atalho"))
    except (ImportError, OSError):
        try:
            os.symlink(fora, acervo / "atalho", target_is_directory=True)
        except (OSError, NotImplementedError):
            pytest.skip("sem permissão para criar junction/symlink")
    m = manifesto(tmp_path, {"foco": {"recursos": [{"arquivo": "atalho/x.png"}]}})
    assert m.resolver("foco") is None and "fora_da_raiz:foco" in m.diagnosticos


@pytest.mark.parametrize("conteudo, codigo", [
    ("{nao json", "manifesto_ilegivel"), ('{"versao": 2}', "versao_desconhecida"), ("[]", "versao_desconhecida"),
])
def test_manifesto_ruim_vira_manifesto_vazio(tmp_path, conteudo, codigo):
    arq = tmp_path / "m.json"
    arq.write_text(conteudo, encoding="utf-8")
    m = carregar_manifesto(arq, tmp_path)
    assert m.diagnosticos == [codigo] and m.resolver("neutra") is None


def test_manifesto_gigante_nem_e_lido(tmp_path):
    arq = tmp_path / "m.json"
    arq.write_bytes(b" " * (r.MAX_MANIFESTO_BYTES + 1))
    assert carregar_manifesto(arq, tmp_path).diagnosticos == ["manifesto_grande"]


def test_id_desconhecido_e_entradas_ruins_viram_diagnostico_sem_derrubar_o_resto(tmp_path):
    m = manifesto(tmp_path, {"<script>": {}, "sorrindo": {}, "foco": {"recursos": [{"arquivo": "f.png"}]},
                             "seria": {"alternativas": ["inexistente"]}, "falha": {"duracao_ms": "longa"},
                             "curiosa": "x"},
                  {"f.png": PNG})
    assert m.resolver("foco").arquivo == "f.png"
    assert {"id_desconhecido:?", "id_desconhecido:sorrindo", "alternativas_invalidas:seria",
            "duracao_invalida:falha", "entrada_invalida:curiosa"} <= set(m.diagnosticos)


def test_diagnostico_nao_carrega_caminho_nem_conteudo(tmp_path):
    m = manifesto(tmp_path, {"foco": {"recursos": [{"arquivo": "../segredo/meu_diario.png"}]}})
    assert all("diario" not in d and "/" not in d for d in m.diagnosticos)
