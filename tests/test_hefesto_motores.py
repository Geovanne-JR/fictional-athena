"""Provas sintéticas do inventário vocal, sem motor, áudio ou rede."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

CAMINHO = Path(__file__).resolve().parents[1] / "scripts" / "hefesto" / "motores.py"
ESPECIFICACAO = importlib.util.spec_from_file_location("hefesto_motores", CAMINHO)
motores = importlib.util.module_from_spec(ESPECIFICACAO)
ESPECIFICACAO.loader.exec_module(motores)


def gravar_manifesto(caminho, objeto):
    bruto = json.dumps(objeto, ensure_ascii=False).encode("utf-8")
    caminho.write_bytes(bruto)
    return hashlib.sha256(bruto).hexdigest()


@pytest.fixture
def montagem(tmp_path):
    pacote = tmp_path.resolve() / "pacote"
    pacote.mkdir()
    itens = []
    for nome, papel in (
        ("pesos.bin", "pesos"),
        ("avisos/codigo.txt", "licenca_codigo"),
        ("avisos/pesos.txt", "licenca_pesos"),
    ):
        caminho = pacote / nome
        caminho.parent.mkdir(exist_ok=True)
        conteudo = papel.encode("ascii")
        caminho.write_bytes(conteudo)
        itens.append({
            "caminho": nome, "papel": papel, "bytes": len(conteudo),
            "sha256": hashlib.sha256(conteudo).hexdigest(),
        })
    objeto = {
        "formato": 1, "nome": "motor-sintetico", "versao": "1.0.0",
        "adaptador": "sintetico", "runtime": "cpu", "idiomas": ["pt-BR"],
        "licenca_codigo": "LicenseRef-Teste-Codigo", "licenca_pesos": "LicenseRef-Teste-Pesos",
        "arquivos": itens,
    }
    manifesto = pacote.parent / "manifesto.json"
    digest = gravar_manifesto(manifesto, objeto)
    return pacote, manifesto, objeto, digest


def test_confere_pacote_completo(montagem):
    pacote, manifesto, objeto, digest = montagem
    resultado = motores.verificar(pacote, manifesto, digest)
    assert resultado["sha256_manifesto"] == digest
    assert resultado["quantidade_arquivos"] == 3
    assert resultado["total_bytes"] == sum(item["bytes"] for item in objeto["arquivos"])


def test_recusa_manifesto_trocado_junto_com_o_pacote(montagem):
    pacote, manifesto, objeto, digest = montagem
    (pacote / "pesos.bin").write_bytes(b"outro")
    objeto["arquivos"][0]["sha256"] = hashlib.sha256(b"outro").hexdigest()
    gravar_manifesto(manifesto, objeto)
    with pytest.raises(motores.PacoteInvalido, match="referencia_divergente"):
        motores.verificar(pacote, manifesto, digest)


@pytest.mark.parametrize(("mudanca", "motivo"), [
    ("truncado", "tamanho_divergente"),
    ("mesmo_tamanho", "conteudo_divergente"),
    ("ausente", "arquivo_ausente"),
    ("extra", "arquivo_extra"),
])
def test_recusa_inventario_divergente(montagem, mudanca, motivo):
    pacote, manifesto, _, digest = montagem
    pesos = pacote / "pesos.bin"
    if mudanca == "truncado":
        pesos.write_bytes(b"p")
    elif mudanca == "mesmo_tamanho":
        pesos.write_bytes(b"outro")
    elif mudanca == "ausente":
        pesos.unlink()
    else:
        (pacote / "adicional.bin").write_bytes(b"x")
    with pytest.raises(motores.PacoteInvalido, match=motivo):
        motores.verificar(pacote, manifesto, digest)


@pytest.mark.parametrize("caminho", [
    "../fora", "/fora", "c:/fora", "pasta\\fora", "pesos.bin:fluxo",
    "con.txt", "arquivo.", "pasta//pesos", "Pesos.bin",
])
def test_recusa_nome_nao_portatil(montagem, caminho):
    pacote, manifesto, objeto, _ = montagem
    objeto["arquivos"][0]["caminho"] = caminho
    digest = gravar_manifesto(manifesto, objeto)
    with pytest.raises(motores.PacoteInvalido, match="caminho_invalido|nome_reservado"):
        motores.verificar(pacote, manifesto, digest)


@pytest.mark.parametrize(("campo", "valor"), [
    ("formato", True), ("licenca_pesos", ""), ("runtime", "automatico"),
    ("idiomas", ["pt-BR", "pt-br"]), ("adaptador", "modulo.classe"),
])
def test_recusa_metadados_invalidos(montagem, campo, valor):
    pacote, manifesto, objeto, _ = montagem
    objeto[campo] = valor
    digest = gravar_manifesto(manifesto, objeto)
    with pytest.raises(motores.PacoteInvalido):
        motores.verificar(pacote, manifesto, digest)


def test_exige_texto_da_licenca_dos_pesos(montagem):
    pacote, manifesto, objeto, _ = montagem
    objeto["arquivos"][-1]["papel"] = "recurso"
    digest = gravar_manifesto(manifesto, objeto)
    with pytest.raises(motores.PacoteInvalido, match="papel_obrigatorio_ausente"):
        motores.verificar(pacote, manifesto, digest)


def test_recusa_entrada_repetida(montagem):
    pacote, manifesto, objeto, _ = montagem
    objeto["arquivos"].append(objeto["arquivos"][0].copy())
    digest = gravar_manifesto(manifesto, objeto)
    with pytest.raises(motores.PacoteInvalido, match="arquivo_repetido"):
        motores.verificar(pacote, manifesto, digest)


def test_recusa_chave_json_repetida(montagem):
    pacote, manifesto, _, _ = montagem
    bruto = b'{"formato": 1, "formato": 1}'
    manifesto.write_bytes(bruto)
    with pytest.raises(motores.PacoteInvalido, match="chave_json_repetida"):
        motores.verificar(pacote, manifesto, hashlib.sha256(bruto).hexdigest())


def test_recusa_pasta_vinculada(montagem):
    pacote, manifesto, _, digest = montagem
    externa = pacote.parent / "avisos-externos"
    (pacote / "avisos").rename(externa)
    try:
        (pacote / "avisos").symlink_to(externa, target_is_directory=True)
    except OSError:
        pytest.skip("Criação de link simbólico indisponível neste ambiente.")
    with pytest.raises(motores.PacoteInvalido, match="link_ou_reanalise"):
        motores.verificar(pacote, manifesto, digest)
