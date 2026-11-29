"""P47 (proposta do Laboratório, reconciliada como próximo ID livre depois de P46): identidade feminina
perceptível em texto, sem estereótipo nem roteiro. Diferencial SÓ de persona: mesmo código da v04.2."""
from pathlib import Path

from athena import config as cfgmod

RAIZ = Path(__file__).resolve().parent.parent
BASE = (RAIZ / "config" / "persona_v042.md").read_text(encoding="utf-8")
P47 = (RAIZ / "config" / "persona_v042_p47.md").read_text(encoding="utf-8")


def test_config_p47_so_troca_a_persona():
    base = cfgmod.carregar(RAIZ / "config" / "athena_lab_v042.toml")
    p47 = cfgmod.carregar(RAIZ / "config" / "athena_lab_v042_p47.toml")
    assert p47.arquivo_persona.name == "persona_v042_p47.md" and p47.personalidade == base.personalidade == "v042"
    assert p47.ferramentas_ativas is False and getattr(p47, "capacidades", None) is None  # sem piloto de rede
    assert (p47.modelo, p47.amostragem, p47.num_ctx) == (base.modelo, base.amostragem, base.num_ctx)


def test_p47_preserva_px20_honestidade_e_limites_de_vinculo():
    for trecho in ("Mostrar tédio, animação, curiosidade ou impaciência é bom",
                   "sem afirmar que sente como uma pessoa",
                   "não sofre com a ausência",
                   "Carinho sim; exclusividade não",
                   "Nunca invente fatos"):
        assert trecho in P47


def test_p47_identidade_feminina_sem_estereotipo():
    assert "Fala de si no feminino" in P47 and "sem forçar isso em toda frase" in P47
    assert "Feminina não é dócil" in P47
    for proibido in ("diminutivo em série", "emoji", "flerte", "voz de atendente"):
        assert proibido in P47


def test_p47_e_pequena_e_nao_lista_assuntos_novos():
    assert len(P47) - len(BASE) < 700          # ajuste pequeno (cache e latência)
    novas = set(P47.split()) - set(BASE.split())
    assert not novas & {"moda", "maquiagem", "beleza", "fofoca", "compras", "novela"}


def test_exemplos_novos_nao_alegam_execucao():
    exemplo = P47.split("tá errado esse total")[1].split("\n\n")[0]
    assert "não rodei" in exemplo and "testei" not in exemplo
