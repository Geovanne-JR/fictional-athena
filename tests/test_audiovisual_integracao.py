"""Preparação da integração audiovisual (F12): validador de manifesto e os contratos que a arte/voz/escuta usarão.
Nada de arte, voz ou modelo real: só arquivos sintéticos mínimos."""
import importlib.util
import json
import threading

from athena import audicao, reacoes, voz
from athena.config import RAIZ

spec = importlib.util.spec_from_file_location("validar_manifesto", RAIZ / "scripts" / "audiovisual" / "validar_manifesto.py")
validar = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validar)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def test_manifesto_atual_do_repositorio_valida_sem_diagnostico():
    texto, codigo = validar.relatorio(RAIZ / "athena" / "recursos" / "reacoes_manifesto.json", RAIZ / "athena" / "recursos")
    assert codigo == 0 and "diagnósticos: nenhum" in texto


def test_manifesto_de_laboratorio_com_arte_e_entrada_ruim(tmp_path):
    (tmp_path / "neutra.png").write_bytes(PNG)
    man = {"versao": 1, "expressoes": {"neutra": {"recursos": [{"arquivo": "neutra.png"}]},
                                       "foco": {"recursos": [{"arquivo": "../fora.png"}]}}}
    (tmp_path / "m.json").write_text(json.dumps(man), encoding="utf-8")
    texto, codigo = validar.relatorio(tmp_path / "m.json", tmp_path)
    assert "neutra       recursos: 1 (imagem)" in texto
    assert codigo == 1 and "fora.png" not in texto                     # diagnóstico por código, nunca o conteúdo


def test_uso_errado_mostra_ajuda():
    assert validar.main([]) == 2


class MotorDeExemplo:
    """O formato que um motor de voz escolhido depois terá de cumprir (athena.voz.Sintetizador)."""
    nome = "exemplo"

    def sintetizar(self, texto, estilo, cancelar):
        return voz.Audio(b"\x00\x00" * 160, 16000, "exemplo")


class ReconhecedorDeExemplo:
    """O formato de um motor de STT escolhido depois (athena.audicao.Reconhecedor)."""
    nome = "exemplo"

    def transcrever(self, audio, idioma, cancelar):
        return audicao.Transcricao("oi", idioma, None)


def test_contratos_de_motor_sao_cumpridos_por_adaptadores_minimos():
    audio = MotorDeExemplo().sintetizar("oi", "neutro", threading.Event())
    assert audio.duracao_s == 0.01
    assert ReconhecedorDeExemplo().transcrever(audio, "pt", threading.Event()).confianca is None


def test_modo_discreto_so_pulsa_falha_e_recusa_e_baixa_intensidade():
    d = reacoes.Diretor(discreto=True)
    q = reacoes.Quadro()
    cena = d.aplicar(q, 0)
    assert cena.intensidade == "baixa"
