"""F-ADR-013 — restauração de backup sem ressuscitar o que foi esquecido (quando há fonte mais nova). Sintético."""
import importlib.util
import json
import sqlite3
from pathlib import Path

import pytest

import sinteticos as s
from athena.persistencia import Armazem

RAIZ = Path(__file__).resolve().parent.parent
TURNO = "ab12"


def _mod(nome):
    spec = importlib.util.spec_from_file_location(nome, RAIZ / "scripts" / "memoria" / f"{nome}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


bk, rs = _mod("backup_armazem"), _mod("restaurar_armazem")


def anotar(pasta, *valores):
    arm = Armazem(pasta, s.registro())
    for v in valores:
        assert arm.gravar_fato(v, origem=f"anota que {v}", turno=TURNO).confirmado
    arm.fechar()


def esquecer(pasta, valor):
    arm = Armazem(pasta, s.registro())
    assert arm.esquecer(arm.chave_do_fato(valor)).confirmado
    arm.fechar()


def valores(pasta):
    con = sqlite3.connect(Path(pasta) / "memoria.db")
    try:
        return sorted(v for (v,) in con.execute("SELECT valor FROM fatos"))
    finally:
        con.close()


@pytest.fixture
def cenario(tmp_path):
    """Backup ANTES de esquecer 'estou lendo Duna'; o banco atual já esqueceu."""
    atual = tmp_path / "armazem"
    anotar(atual, "gosto de xadrez", "estou lendo Duna")
    backup = Path(bk.fazer_backup(atual, tmp_path / "backups")["pasta"])
    esquecer(atual, "estou lendo Duna")
    return tmp_path, atual, backup


def test_o_risco_e_real_restaurar_sem_fonte_ressuscita_o_esquecido(cenario):
    tmp, atual, backup = cenario
    r = rs.restaurar(backup, tmp / "restaurado", [])
    assert "estou lendo Duna" in valores(tmp / "restaurado") and "VOLTOU" in r["garantia"]


def test_com_a_fonte_mais_nova_o_esquecimento_e_reaplicado(cenario):
    tmp, atual, backup = cenario
    r = rs.restaurar(backup, tmp / "restaurado", [atual])
    assert valores(tmp / "restaurado") == ["gosto de xadrez"] and r["fatos_removidos"] == 1
    arm = Armazem(tmp / "restaurado", s.registro())
    assert arm.gravar_fato("estou lendo Duna", origem="anota", turno=TURNO).motivo == "valor_esquecido"
    assert arm.verificar()["problemas"] == []


def test_fonte_com_outra_chave_hmac_e_recusada_sem_fingir(cenario):
    tmp, atual, backup = cenario
    outra = tmp / "outra"
    anotar(outra, "estou lendo Duna")
    esquecer(outra, "estou lendo Duna")
    r = rs.restaurar(backup, tmp / "restaurado", [outra])
    assert r["fontes_recusadas"] == [{"fonte": "outra", "motivo": "chave_hmac_diferente"}]
    assert "estou lendo Duna" in valores(tmp / "restaurado") and "VOLTOU" in r["garantia"]


def test_backup_adulterado_ou_de_versao_desconhecida_nao_restaura(cenario):
    tmp, atual, backup = cenario
    con = sqlite3.connect(backup / "memoria.db")
    con.execute("UPDATE meta SET valor='99' WHERE chave='esquema_versao'")
    con.commit()
    con.close()
    with pytest.raises(SystemExit, match="adulterado"):
        rs.restaurar(backup, tmp / "restaurado", [atual])
    m = json.loads((backup / "MANIFESTO.json").read_text(encoding="utf-8"))
    m["sha256"]["memoria.db"] = bk._sha256(backup / "memoria.db")
    (backup / "MANIFESTO.json").write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(SystemExit, match="versão de esquema desconhecida"):
        rs.restaurar(backup, tmp / "restaurado", [atual])


@pytest.mark.parametrize("ponto", ["preparo:copiado", "preparo:antes_commit", "preparo:pronto"])
def test_interrupcao_antes_da_troca_deixa_o_destino_intocado(cenario, ponto):
    tmp, atual, backup = cenario
    antes = valores(atual)

    def queda(p):
        if p == ponto:
            raise RuntimeError("queda simulada")
    with pytest.raises(RuntimeError):
        rs.restaurar(backup, atual, [atual], _queda=queda)
    assert valores(atual) == antes and not list(tmp.glob(".restaurando-*"))


def test_sem_fonte_explicita_o_banco_atual_entra_automaticamente(cenario):
    """Revisão Codex: restaurar POR CIMA do atual já usa os tombstones dele, sem depender do operador."""
    tmp, atual, backup = cenario
    r = rs.restaurar(backup, atual, [])
    assert valores(atual) == ["gosto de xadrez"] and r["fontes_usadas"] == 1


def test_banco_e_chave_de_geracoes_diferentes_no_backup_sao_recusados(cenario):
    tmp, atual, backup = cenario
    (backup / "chave.hmac").write_bytes(b"\x01" * 32)
    m = json.loads((backup / "MANIFESTO.json").read_text(encoding="utf-8"))
    m["sha256"]["chave.hmac"] = bk._sha256(backup / "chave.hmac")     # manifesto "consistente" com a chave errada
    (backup / "MANIFESTO.json").write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(SystemExit, match="gerações diferentes"):
        rs.restaurar(backup, tmp / "restaurado", [atual])


def test_athena_rodando_impede_a_restauracao(cenario):
    from athena.instancia import AthenaJaRodando, TravaDeInstancia
    tmp, atual, backup = cenario
    with TravaDeInstancia(atual.parent):
        with pytest.raises(AthenaJaRodando):
            rs.restaurar(backup, atual, [])


def test_queda_no_meio_da_troca_falha_fechado_e_nada_se_perde(cenario):
    tmp, atual, backup = cenario

    def queda(p):
        if p == "troca:banco_publicado":
            raise RuntimeError("queda na troca")
    with pytest.raises(RuntimeError):
        rs.restaurar(backup, atual, [], _queda=queda)
    from athena.persistencia import ErroArmazem
    with pytest.raises(ErroArmazem):                     # banco sem a chave: recusa abrir (não cria vazio)
        Armazem(atual, s.registro())
    assert list(tmp.glob(".restaurando-*")) and list(tmp.glob("armazem.substituido-*"))   # nada perdido


def test_paridade_com_o_esquecer_do_armazem_inclusive_apelidos(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for p in (a, b):
        arm = Armazem(p, s.registro())
        arm.gravar("time", "torço para o time azul", origem="anota", turno=TURNO, apelidos=("clube",))
        arm.gravar_fato("gosto de xadrez", origem="anota que gosto de xadrez", turno=TURNO)
        arm.fechar()
    backup = Path(bk.fazer_backup(a, tmp_path / "bk")["pasta"])
    arm = Armazem(a, s.registro())
    assert arm.esquecer("clube").confirmado                        # esquece pelo APELIDO
    arm.fechar()
    with pytest.raises(SystemExit, match="aceitar-atual-ilegivel"):    # Argos II: b tem OUTRA chave
        rs.restaurar(backup, b, [a])
    rs.restaurar(backup, b, [a], aceitar_atual_ilegivel=True)         # reconhecimento explícito
    for tabela in ("fatos", "apelidos", "origens", "exclusoes"):
        ca, cb = sqlite3.connect(a / "memoria.db"), sqlite3.connect(b / "memoria.db")
        try:
            na = ca.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
            nb = cb.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
        finally:
            ca.close()
            cb.close()
        assert na == nb, tabela


def test_restaurar_por_cima_guarda_o_anterior(cenario):
    tmp, atual, backup = cenario
    r = rs.restaurar(backup, atual, [atual])
    assert (tmp / r["anterior_guardado_em"] / "memoria.db").exists() and valores(atual) == ["gosto de xadrez"]


def test_backup_v3_restaurado_migra_ao_abrir_e_mantem_o_esquecimento(tmp_path):
    atual = tmp_path / "armazem"
    anotar(atual, "gosto de xadrez", "estou lendo Duna")
    arm = Armazem(atual, s.registro())
    for t in ("recibos", "tarefa_campos", "tarefas"):
        arm.db.execute(f"DROP TABLE {t}")
    arm.db.execute("UPDATE meta SET valor='3' WHERE chave='esquema_versao'")
    arm.fechar()
    backup = Path(bk.fazer_backup(atual, tmp_path / "backups")["pasta"])
    esquecer(atual, "estou lendo Duna")                    # abre com o código v4: migra o atual
    rs.restaurar(backup, tmp_path / "restaurado", [atual])
    arm = Armazem(tmp_path / "restaurado", s.registro())   # backup v3 → migra para v4 ao abrir
    assert arm.db.execute("SELECT valor FROM meta WHERE chave='esquema_versao'").fetchone()[0] == "4"
    assert valores(tmp_path / "restaurado") == ["gosto de xadrez"]


def test_auditoria_de_backups_aponta_os_que_contem_esquecidos(cenario):
    tmp, atual, backup = cenario
    r = rs.auditar_backups(tmp / "backups", atual)
    assert r == [{"backup": backup.name, "mesma_chave": True, "contem_esquecidos": 1}]
    assert "Duna" not in json.dumps(r)
