"""Contrato de serviço do Athena Code para clientes (VS Code no futuro): somente leitura, sem transporte."""
from pathlib import Path

import pytest

import sinteticos as s
from athena import code_servico
from athena.code_servico import ServicoDeCodigo

T, F = "t1", "entender o projeto"


@pytest.fixture
def servico(tmp_path):
    r = tmp_path / "proj"
    (r / "src").mkdir(parents=True)
    (r / "src" / "app.py").write_text('"""App."""\n\ndef f():\n    return 1\n', encoding="utf-8")
    (r / ".env").write_text(f"API_KEY={s.CHAVE_API}\n", encoding="utf-8")
    relogio = {"t": 0.0}
    sv = ServicoDeCodigo(s.registro(), relogio=lambda: relogio["t"])
    resp = sv.atender({"versao": 1, "operacao": "conceder", "raiz": str(r), "turno": T, "finalidade": F,
                       "operacoes": ["listar", "ler", "sugerir"], "escopos": [{"caminho": "", "tipo": "subarvore"}]})
    assert resp["ok"]
    return sv, resp["concessao"], relogio


def pedido(c, op, **kw):
    return {"versao": 1, "operacao": op, "concessao": c, "turno": T, "finalidade": F, **kw}


def test_fluxo_somente_leitura(servico):
    sv, c, _ = servico
    assert sv.atender(pedido(c, "listar"))["arquivos"] == ["src/app.py"]
    ler = sv.atender(pedido(c, "ler", arquivo="src/app.py"))
    assert ler["ok"] and ler["proveniencia"]["dado_nao_confiavel"] is True
    assert sv.atender(pedido(c, "explicar", arquivo="src/app.py"))["estrutura"]["funcoes"][0]["nome"] == "f"
    sug = sv.atender(pedido(c, "sugerir", arquivo="src/app.py", antigo="return 1", novo="return 2"))
    assert sug["ok"] and sug["aplicado"] is False


@pytest.mark.parametrize("ruim", [None, [], {"operacao": "ler"}, {"versao": 2, "operacao": "ler"},
                                  {"versao": 1, "operacao": "executar"}, {"versao": 1, "operacao": "editar"},
                                  {"versao": 1, "operacao": "ler"}])
def test_pedido_malformado_ou_proibido_recusado_sem_traceback(servico, ruim):
    sv, _, _ = servico
    assert sv.atender(ruim)["ok"] is False


def test_conceder_editar_ou_executar_e_recusado(servico, tmp_path):
    sv, _, _ = servico
    r = sv.atender({"versao": 1, "operacao": "conceder", "raiz": str(tmp_path / "proj"), "turno": T, "finalidade": F,
                    "operacoes": ["ler", "executar"], "escopos": [{"caminho": "", "tipo": "subarvore"}]})
    assert r == {"ok": False, "erro": "operacao_bloqueada_nesta_etapa"}


@pytest.mark.parametrize("validade", [1e309, -5, 0, True, "1800", 10 ** 400])
def test_validade_absurda_e_recusada_sem_excecao(servico, tmp_path, validade):
    sv, _, _ = servico
    r = sv.atender({"versao": 1, "operacao": "conceder", "raiz": str(tmp_path / "proj"), "turno": T, "finalidade": F,
                    "operacoes": ["ler"], "escopos": [{"caminho": "", "tipo": "subarvore"}], "validade_s": validade})
    assert r == {"ok": False, "erro": "pedido_invalido"}


def test_credencial_e_revogacao(servico):
    sv, c, _ = servico
    assert sv.atender(pedido(c, "ler", arquivo=".env"))["erro"] == "credencial"
    assert sv.atender(pedido(c, "revogar"))["revogadas"] == 1
    assert sv.atender(pedido(c, "ler", arquivo="src/app.py"))["ok"] is False


def test_expiracao_pelo_relogio_do_servico(servico):
    sv, c, relogio = servico
    relogio["t"] = 10_000
    assert sv.atender(pedido(c, "listar"))["erro"] == "concessao_revogada_ou_expirada"


def test_modulo_nao_abre_porta_nem_escreve():
    import re
    fonte = Path(code_servico.__file__).read_text(encoding="utf-8")
    assert not re.search(r"(?m)^\s*(?:import|from)\s+(?:socket|uvicorn|fastapi|http\.server|subprocess|asyncio)\b", fonte)
    assert not re.search(r"(?<![\w.])open\(|write_text|write_bytes", fonte)
