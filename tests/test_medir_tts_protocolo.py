"""Verifica a semântica do benchmark apenas com PCM sintético."""

import csv
import json
import tempfile
import threading
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from experimentos.f05_voz.benchmark import medir_tts as medir


ITEM = {"id": "teste", "categoria": "casual", "texto": "Tudo certo."}


class FluxoSintetico:
    def gerar(self, item, estilo, semente, cancelar):
        yield medir.Audio(b"", 24000)
        yield medir.Audio(b"\x01\x00" * 120, 24000)
        yield medir.Audio(b"\x02\x00" * 120, 24000)


class TesteMedidor(unittest.TestCase):
    def test_primeiro_pcm_e_fim_sao_instantes_distintos(self):
        with patch.object(medir, "RELOGIO", side_effect=[10, 10.2, 10.4, 10.5]):
            medida, dados = medir.consumir(
                FluxoSintetico(), ITEM, "neutro", 19, threading.Event(),
            )
        self.assertAlmostEqual(medida["primeiro_audio_s"], 0.2)
        self.assertAlmostEqual(medida["sintese_s"], 0.5)
        self.assertAlmostEqual(medida["maior_intervalo_blocos_s"], 0.2)
        self.assertEqual(medida["blocos"], 2)
        self.assertEqual(len(dados), 480)
        self.assertAlmostEqual(medida["audio_s"], 0.01)
        self.assertAlmostEqual(medida["rtf"], 50)

    def test_entrega_inteira_conta_como_um_bloco(self):
        class Lote:
            def gerar(self, item, estilo, semente, cancelar):
                yield medir.Audio(b"\x00\x00" * 8, 8000)

        with patch.object(medir, "RELOGIO", side_effect=[1, 3, 3]):
            medida, _ = medir.consumir(Lote(), ITEM, "neutro", 7, threading.Event())
        self.assertEqual(medida["primeiro_audio_s"], medida["sintese_s"])
        self.assertIsNone(medida["maior_intervalo_blocos_s"])

    def test_pcm_vazio_truncado_ou_com_taxa_variavel_falha(self):
        for blocos in (
            [], [medir.Audio(b"\xff", 24000)],
            [medir.Audio(b"\x00\x00", 24000), medir.Audio(b"\x00\x00", 44100)],
        ):
            class Invalido:
                def gerar(self, item, estilo, semente, cancelar):
                    yield from blocos

            with self.subTest(blocos=blocos), self.assertRaises(ValueError):
                medir.consumir(Invalido(), ITEM, "neutro", 7, threading.Event())

    def test_selecao_preserva_ids_e_rejeita_ausentes(self):
        corpus = {"itens": [ITEM, dict(ITEM, id="outro")]}
        self.assertEqual(medir.selecionar_itens(corpus, ["outro"], 0)[0]["id"], "outro")
        with self.assertRaises(ValueError):
            medir.selecionar_itens(corpus, ["desconhecido"], 0)
        with self.assertRaises(ValueError):
            medir.selecionar_itens(corpus, ["teste", "teste"], 0)

    def test_p95_por_posto_e_ausencia_de_dados(self):
        self.assertEqual(medir.distribuicao(range(1, 21)), {"n": 20, "p50": 10.5, "p95": 19})
        self.assertEqual(medir.distribuicao([None])["n"], 0)
        self.assertEqual(medir.distribuicao([0])["p95"], 0)

    def test_cancelamento_conta_audio_tardio(self):
        class Cooperativo:
            def gerar(self, item, estilo, semente, cancelar):
                if not cancelar.wait(3):
                    raise RuntimeError("Pedido de parada não recebido.")
                yield medir.Audio(b"\x01\x00", 24000)

        linha = medir.provar_parada(Cooperativo(), ITEM, "neutro", 7, 0, 2)
        self.assertEqual(linha["estado"], "retornou")
        self.assertFalse(linha["havia_pcm"])
        self.assertEqual(linha["bytes_apos_pedido"], 2)
        self.assertGreaterEqual(linha["retorno_apos_pedido_s"], 0)

    def test_terminar_antes_do_pedido_nao_mede_parada(self):
        linha = medir.provar_parada(FluxoSintetico(), ITEM, "neutro", 7, 3, 1)
        self.assertEqual(linha["estado"], "terminou_antes")
        self.assertIsNone(linha["pedido_s"])

    def test_lote_cego_mistura_sessoes_e_preserva_a_chave_fora_da_escuta(self):
        with tempfile.TemporaryDirectory() as temporaria:
            base = Path(temporaria)
            sessoes = []
            for codigo, taxa in (("motor_A", 24000), ("motor_B", 44100)):
                sessao = base / codigo
                (sessao / "audios").mkdir(parents=True)
                medir.gravar_wav(sessao / "audios" / "original.wav", b"\x01\x00" * 300, taxa)
                medir.gravar_json(sessao / "medidas.json", {
                    "sessao": codigo, "configuracao": {"interromper_ms": None},
                    "itens": [{"id": "teste", "arquivo": "original.wav", "estado": "ok",
                               "semente": 19, "estilo": "neutro"}],
                })
                sessoes.append(sessao)
            lote = medir.montar_cego(sessoes, base)
            chave = json.loads((lote / "privado" / "chave.json").read_text(encoding="utf-8"))
            escuta = lote / "escuta"
            self.assertEqual({v["sessao"] for v in chave.values()}, {"motor_A", "motor_B"})
            self.assertEqual({p.name for p in escuta.iterdir()}, {*chave, "ficha.csv"})
            with (escuta / "ficha.csv").open(encoding="utf-8-sig", newline="") as ficha:
                self.assertEqual({l["arquivo"] for l in csv.DictReader(ficha)}, set(chave))
            for nome in chave:
                self.assertRegex(nome, r"^[0-9a-f]{32}\.wav$")
                with wave.open(str(escuta / nome), "rb") as onda:
                    self.assertEqual((onda.getnchannels(), onda.getsampwidth()), (1, 2))
                    self.assertEqual(onda.getframerate(), 44100)
                    self.assertGreater(onda.getnframes(), 0)


if __name__ == "__main__":
    unittest.main()
