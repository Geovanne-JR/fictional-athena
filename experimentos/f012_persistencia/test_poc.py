"""Prova de conceito F01.2 — mesmos cenários para A (SQLite unificado) e B (SQLite + JSONL v2).
Rodar à parte: python -m pytest experimentos/f012_persistencia -q  (fora da suíte da Athena)."""
import subprocess
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from comum import PontosDeQueda, Queda, ValorEsquecido, bytes_em_disco  # noqa: E402
from hibrido import ArmazemHibrido  # noqa: E402
from unificado import ArmazemUnificado  # noqa: E402

OPCOES = {"A": ArmazemUnificado, "B": ArmazemHibrido}
VALOR, TEXTO = "xadrez sintetico", "anota que meu jogo favorito é xadrez sintetico"
PONTOS = {
    "A": {"gravar": ["gravar:apos_origem", "gravar:antes_commit", "gravar:apos_commit"],
          "esquecer": ["esquecer:apos_tombstone", "esquecer:antes_commit", "esquecer:apos_commit"]},
    "B": {"gravar": ["gravar:apos_origem", "gravar:antes_commit", "gravar:apos_commit"],
          "esquecer": ["esquecer:apos_tombstone", "esquecer:antes_commit", "esquecer:apos_commit_sqlite",
                       "esquecer:apos_tmp", "esquecer:apos_rename"]},
}


def _abrir(op, pasta, queda=None):
    a = OPCOES[op](pasta, queda)
    a.recuperar()
    return a


def _sem_valor_visivel(a, pasta):
    assert a.ler("jogo") is None
    assert all(VALOR not in h for h in a.historico())
    return VALOR.encode() not in bytes_em_disco(pasta)


@pytest.mark.parametrize("op", OPCOES)
def test_ciclo_gravar_ler_esquecer_e_nao_ressuscitar(tmp_path, op):
    a = _abrir(op, tmp_path)
    a.gravar("jogo", VALOR, "t1", TEXTO)
    a.gravar("cor", "azul sintetico", "t2", "minha cor é azul sintetico")
    assert a.ler("jogo") == VALOR and TEXTO in a.historico()
    assert a.esquecer("jogo") and a.ler("jogo") is None and a.ler("cor") == "azul sintetico"
    with pytest.raises(ValorEsquecido):
        a.gravar("outro", "XADREZ  Sintetico", "t3", "de novo")          # equivalente normalizado
    assert len(a.tombstones()) == 1 and a.verificar() == []
    a.esquecer("cor")
    assert len(a.tombstones()) == 2                                       # tombstone anterior preservado
    a.fechar()
    b = _abrir(op, tmp_path)                                              # reinício
    with pytest.raises(ValorEsquecido):
        b.gravar("jogo", VALOR, "t4", "de novo")
    assert b.verificar() == []


@pytest.mark.parametrize("op", OPCOES)
def test_valor_esquecido_nao_fica_em_claro_nos_arquivos(tmp_path, op):
    a = _abrir(op, tmp_path)
    a.gravar("jogo", VALOR, "t1", TEXTO)
    a.esquecer("jogo")
    a.fechar()
    assert _sem_valor_visivel(_abrir(op, tmp_path), tmp_path)


@pytest.mark.parametrize("op", OPCOES)
@pytest.mark.parametrize("operacao", ["gravar", "esquecer"])
def test_rollback_em_processo_em_cada_ponto(tmp_path, op, operacao):
    for i, ponto in enumerate(PONTOS[op][operacao]):
        pasta = tmp_path / str(i)
        if operacao == "esquecer":
            pre = _abrir(op, pasta)
            pre.gravar("jogo", VALOR, "t1", TEXTO)
            pre.fechar()
        a = OPCOES[op](pasta, PontosDeQueda(ponto))
        with pytest.raises(Queda):
            a.gravar("jogo", VALOR, "t1", TEXTO) if operacao == "gravar" else a.esquecer("jogo")
        a.fechar()
        b = _abrir(op, pasta)
        assert b.verificar() == [], (op, ponto)
        if operacao == "esquecer" and ponto in ("esquecer:apos_tombstone", "esquecer:antes_commit"):
            assert b.ler("jogo") == VALOR                      # não comitou: nada mudou
        if operacao == "esquecer" and ponto not in ("esquecer:apos_tombstone", "esquecer:antes_commit"):
            assert _sem_valor_visivel(b, pasta), (op, ponto)   # comitou: recuperação completa a redação


def _cair(op, pasta, operacao, ponto):
    r = subprocess.run([sys.executable, str(Path(__file__).with_name("cenario.py")), op, str(pasta), operacao, ponto],
                       capture_output=True)
    return r.returncode


@pytest.mark.parametrize("op", OPCOES)
@pytest.mark.parametrize("operacao", ["gravar", "esquecer"])
def test_queda_real_de_processo_e_recuperacao(tmp_path, op, operacao):
    for i, ponto in enumerate(PONTOS[op][operacao]):
        pasta = tmp_path / str(i)
        assert _cair(op, pasta, operacao, ponto) == 77, ponto
        b = _abrir(op, pasta)
        assert b.verificar() == [], (op, ponto)
        comitou = ponto.endswith("apos_commit") or ponto in ("esquecer:apos_commit_sqlite", "esquecer:apos_tmp",
                                                             "esquecer:apos_rename")
        if operacao == "gravar":
            assert (b.ler("jogo") == VALOR) == comitou, (op, ponto)
        elif comitou:
            assert _sem_valor_visivel(b, pasta), (op, ponto)
            with pytest.raises(ValorEsquecido):
                b.gravar("jogo", VALOR, "t9", "de novo")
        else:
            assert b.ler("jogo") == VALOR, (op, ponto)


@pytest.mark.parametrize("op", OPCOES)
def test_concorrencia_leitor_nao_ve_valor_depois_do_esquecimento(tmp_path, op):
    escritor = _abrir(op, tmp_path)
    leitor = OPCOES[op](tmp_path)                      # outra conexão, outro "processo lógico"
    esquecidos, violacoes, fim, erros = set(), [], threading.Event(), []

    def ler():
        try:
            while not fim.is_set():
                ja = set(esquecidos)                   # o que JÁ tinha sido esquecido antes desta leitura
                for k in ja:
                    if leitor.ler(k) is not None or any(f"valor{k}" in h.split() for h in leitor.historico()):
                        violacoes.append(k)
        except Exception as exc:  # noqa: BLE001
            erros.append(repr(exc))

    t = threading.Thread(target=ler)
    t.start()
    for i in range(40):
        escritor.gravar(f"k{i}", f"valor{i}", "t", f"anota valor{i}")
        escritor.esquecer(f"k{i}")
        esquecidos.add(i)
    fim.set()
    t.join()
    assert erros == [] and violacoes == [] and escritor.verificar() == []


@pytest.mark.parametrize("op", OPCOES)
def test_chave_hmac_corrompida_nao_e_regenerada(tmp_path, op):
    a = _abrir(op, tmp_path)
    a.gravar("jogo", VALOR, "t1", TEXTO)
    a.fechar()
    (tmp_path / "chave.hmac").write_bytes(b"curta")
    with pytest.raises(RuntimeError):
        OPCOES[op](tmp_path)
