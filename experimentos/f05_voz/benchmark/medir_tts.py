"""F05 — comparação offline sobre o corpus sintético. Não reproduz áudio."""

from __future__ import annotations

import argparse
import array
import csv
import hashlib
import http.client
import json
import math
import os
import random
import shutil
import statistics
import subprocess
import sys
import threading
import time
import uuid
import wave
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

RAIZ = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(RAIZ))
from athena.voz import Audio, SintetizadorDeTons  # noqa: E402

CORPUS = Path(__file__).with_name("corpus_ptbr.json")
RELOGIO = time.perf_counter
MIB = 2**20
INSTRUCAO_QWEN = (
    "Voz feminina adulta, brasileira, natural e calorosa; fala com clareza, "
    "ritmo tranquilo, leve sorriso na voz; nada robótica."
)
NOTAS = (
    "naturalidade", "identidade", "expressividade", "pronuncia_br", "ritmo_pausas",
    "inteligibilidade", "ausencia_artefatos", "consistencia_entre_emocoes",
)


def ler_json(caminho):
    return json.loads(caminho.read_text(encoding="utf-8-sig"))


def gravar_json(caminho, valor):
    temporario = caminho.with_suffix(".tmp")
    temporario.write_text(
        json.dumps(valor, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8"
    )
    temporario.replace(caminho)


def novo_destino(base, prefixo):
    base = base.resolve()
    if base.is_relative_to(RAIZ):
        raise ValueError("Escolha uma saída fora do repositório.")
    pasta = base / f"{prefixo}-{uuid.uuid4().hex}"
    pasta.mkdir(parents=True, exist_ok=False)
    return pasta


def arquivo_local(pasta, nome):
    caminho = (pasta / nome).resolve()
    if not caminho.is_relative_to(pasta.resolve()) or not caminho.is_file():
        raise ValueError(f"Arquivo local ausente ou fora da pasta: {Path(nome).name}")
    return caminho


def validar_chaves(objeto, aceitas):
    if not isinstance(objeto, dict) or set(objeto).difference(aceitas):
        raise ValueError(f"Esperado objeto com chaves entre {sorted(aceitas)}.")


def pcm16(amostras):
    valores = array.array("h", (
        max(-32768, min(32767, int(float(x) * 32767))) for x in amostras
    ))
    if sys.byteorder != "little":
        valores.byteswap()
    return valores.tobytes()


class Tons:
    entrega = "lote"
    controle_semente = "sem controle exposto"

    def __init__(self):
        self.motor = SintetizadorDeTons()

    def gerar(self, item, estilo, semente, cancelar):
        yield self.motor.sintetizar(item["texto"], estilo, cancelar)


class Kokoro:
    entrega = "segmentos da pipeline"
    controle_semente = "Torch"

    def __init__(self, pasta, voz):
        import torch
        from kokoro import KModel, KPipeline

        self.torch = torch
        modelo = KModel(
            config=str(arquivo_local(pasta, "config.json")),
            model=str(arquivo_local(pasta, "kokoro-v1_0.pth")),
        ).eval().cpu()
        self.pipeline = KPipeline(
            lang_code="p", model=modelo, repo_id="hexgrad/Kokoro-82M", device="cpu"
        )
        self.voz = torch.load(
            arquivo_local(pasta, f"voices/{voz}.pt"), weights_only=True, map_location="cpu"
        )

    def gerar(self, item, estilo, semente, cancelar):
        self.torch.manual_seed(semente)
        for _, _, amostras in self.pipeline(item["texto"], voice=self.voz, speed=1):
            if cancelar.is_set():
                return
            yield Audio(pcm16(amostras.tolist()), 24000)


class QwenDesign:
    entrega = "lote"
    controle_semente = "Torch"

    def __init__(self, pasta):
        import torch
        from qwen_tts import Qwen3TTSModel

        arquivo_local(pasta, "config.json")
        arquivo_local(pasta, "speech_tokenizer/config.json")
        self.torch = torch
        self.modelo = Qwen3TTSModel.from_pretrained(
            str(pasta.resolve()), device_map="cuda:0", dtype=torch.bfloat16
        )

    def gerar(self, item, estilo, semente, cancelar):
        self.torch.manual_seed(semente)
        direcoes = {
            "neutro": "", "alerta": " Tom de alerta, firme e calmo.",
            "casual": " Converse com naturalidade.", "humor": " Use humor sutil.",
            "didatica": " Explique com clareza e pausas de compreensão.",
        }
        ondas, taxa = self.modelo.generate_voice_design(
            text=item["texto"], language="Portuguese",
            instruct=INSTRUCAO_QWEN + direcoes[estilo],
        )
        yield Audio(pcm16(ondas[0]), int(taxa))


class Pocket:
    entrega = "streaming"
    controle_semente = "Torch"

    def __init__(self, pasta, voz, perfil):
        validar_chaves(perfil, {"variante"})
        variante = perfil.get("variante", "portuguese")
        if variante not in {"portuguese", "portuguese_24l"}:
            raise ValueError("Variante portuguesa desconhecida.")
        estado = arquivo_local(pasta, f"voices/{voz}.safetensors")
        cache = (pasta / "hub").resolve()
        if not cache.is_dir():
            raise ValueError("Cache local do Pocket ausente.")
        os.environ["HF_HUB_CACHE"] = str(cache)

        import torch
        from pocket_tts import TTSModel

        self.torch = torch
        self.modelo = TTSModel.load_model(language=variante)
        self.estado = self.modelo.get_state_for_audio_prompt(estado)

    def gerar(self, item, estilo, semente, cancelar):
        self.torch.manual_seed(semente)
        for bloco in self.modelo.generate_audio_stream(
            self.estado, item["texto"], copy_state=True, stop=cancelar
        ):
            yield Audio(pcm16(bloco.detach().cpu().reshape(-1).tolist()), self.modelo.sample_rate)


class Zonos:
    entrega = "streaming HTTP de prefixo"
    controle_semente = "X-Seed conferido"

    def __init__(self, voz, perfil):
        validar_chaves(perfil, {"porta", "parametros", "trechos"})
        self.porta = int(perfil.get("porta", 1919))
        self.voz = voz
        self.parametros = perfil.get("parametros", {})
        validar_chaves(self.parametros, {
            "controls", "speaker_cfg_scale", "controls_cfg_scale", "decoder",
            "steer_hold", "steer_onset_seconds", "steer_ramp_seconds",
            "control_span_follow", "control_span_rate", "text_normalization",
            "stream_codebooks", "stream_codebooks_scope", "silence_prefill_frames",
            "temperature", "top_k", "top_p",
        })
        self.trechos = perfil.get("trechos", {})
        if not isinstance(self.trechos, dict):
            raise ValueError("trechos deve mapear IDs do corpus para intervalos.")
        vozes = self.consultar("/v2/speakers")["speakers"]
        if not any(v["id"] == voz for v in vozes):
            raise ValueError("O servidor não anunciou o ID de voz solicitado.")
        self.capacidades = self.consultar("/v2/capabilities")
        self.modo_trecho = None

    def consultar(self, rota):
        conexao = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=15)
        try:
            conexao.request("GET", rota)
            resposta = conexao.getresponse()
            if resposta.status != 200:
                raise ValueError(f"ZONOS retornou HTTP {resposta.status} em {rota}.")
            return json.loads(resposta.read())
        finally:
            conexao.close()

    def gerar(self, item, estilo, semente, cancelar):
        pedido = dict(
            self.parametros, text=item["texto"], language="pt_br", seed=semente,
            stream=True, format="pcm", stream_decode="prefix",
            speaker_mode="embedding", speaker_embedding_id=self.voz,
        )
        trechos = self.trechos.get(str(item["id"]), [])
        if trechos:
            for trecho in trechos:
                if not 0 <= trecho["start"] < trecho["end"] <= len(item["texto"]):
                    raise ValueError("Intervalo expressivo fora do texto.")
            pedido["control_spans"] = trechos

        conexao = http.client.HTTPConnection("127.0.0.1", self.porta, timeout=60)
        try:
            conexao.request(
                "POST", "/v2/generate", body=json.dumps(pedido).encode(),
                headers={"Content-Type": "application/json"},
            )
            resposta = conexao.getresponse()
            if resposta.status != 200:
                raise ValueError(f"Geração ZONOS recusada, HTTP {resposta.status}.")
            if resposta.getheader("X-Seed") != str(semente):
                raise ValueError("Semente do servidor divergente ou ausente.")
            for cabecalho, esperado in (
                ("X-Audio-Sample-Rate", "44100"), ("X-Audio-Channels", "1"),
                ("X-Audio-Format", "float32"),
            ):
                if resposta.getheader(cabecalho) != esperado:
                    raise ValueError(f"Formato inesperado em {cabecalho}.")
            self.modo_trecho = resposta.getheader("X-Control-Span-Follow")
            sobra = b""
            while not cancelar.is_set():
                parte = resposta.read1(16384)
                if not parte:
                    if sobra:
                        raise ValueError("Amostra float32 truncada.")
                    return
                dados = sobra + parte
                fim = len(dados) - len(dados) % 4
                sobra = dados[fim:]
                if fim:
                    valores = array.array("f")
                    valores.frombytes(dados[:fim])
                    if sys.byteorder != "little":
                        valores.byteswap()
                    yield Audio(pcm16(valores), 44100)
        finally:
            conexao.close()


def criar_motor(a, perfil):
    if a.motor not in {"pocket", "zonos"}:
        validar_chaves(perfil, set())
    if a.motor == "tons":
        return Tons()
    if a.modelo_dir is None or not a.modelo_dir.is_dir():
        raise ValueError("Informe uma pasta com os ativos já disponíveis localmente.")
    if a.motor == "kokoro":
        return Kokoro(a.modelo_dir, a.voz or "pf_dora")
    if a.motor == "qwen-design":
        return QwenDesign(a.modelo_dir)
    if not a.voz:
        raise ValueError("Informe a identidade aprovada em --voz.")
    if a.motor == "pocket":
        return Pocket(a.modelo_dir, a.voz, perfil)
    return Zonos(a.voz, perfil)


def consumir(motor, item, estilo, semente, cancelar, observar=None, guardar=True):
    inicio = RELOGIO()
    primeiro = anterior = taxa = None
    maior_intervalo = 0.0
    tamanho = blocos = 0
    dados = bytearray()
    for audio in motor.gerar(item, estilo, semente, cancelar):
        parte = audio.amostras
        if not parte:
            continue
        if audio.taxa <= 0 or len(parte) % 2 or taxa not in (None, audio.taxa):
            raise ValueError("Bloco PCM16 inválido ou taxa variável.")
        agora = RELOGIO()
        if observar is not None:
            observar(agora, len(parte))
        if primeiro is None:
            primeiro = agora
        if anterior is not None:
            maior_intervalo = max(maior_intervalo, agora - anterior)
        anterior, taxa = agora, int(audio.taxa)
        tamanho += len(parte)
        blocos += 1
        if guardar:
            dados.extend(parte)
    fim = RELOGIO()
    if primeiro is None and not cancelar.is_set():
        raise ValueError("Síntese terminou sem áudio.")
    duracao = tamanho / (2 * taxa) if taxa else 0.0
    total = fim - inicio
    medida = {
        "primeiro_audio_s": primeiro - inicio if primeiro is not None else None,
        "sintese_s": total, "audio_s": duracao, "rtf": total / duracao if duracao else None,
        "blocos": blocos, "taxa": taxa,
        "maior_intervalo_blocos_s": maior_intervalo if blocos > 1 else None,
    }
    if isinstance(motor, Zonos):
        medida["modo_trecho"] = motor.modo_trecho
    return medida, dados


def provar_parada(motor, item, estilo, semente, atraso_s, espera_s):
    cancelar = threading.Event()
    iniciou = threading.Event()
    terminou = threading.Event()
    estado = {}
    blocos = []

    def trabalhar():
        estado["inicio"] = RELOGIO()
        iniciou.set()
        try:
            consumir(
                motor, item, estilo, semente, cancelar,
                observar=lambda instante, tamanho: blocos.append((instante, tamanho)),
                guardar=False,
            )
        except Exception as erro:
            estado["erro"] = type(erro).__name__
        finally:
            estado["fim"] = RELOGIO()
            terminou.set()

    threading.Thread(target=trabalhar, daemon=True).start()
    iniciou.wait()
    prazo = estado["inicio"] + atraso_s
    terminou.wait(max(0.0, prazo - RELOGIO()))
    pedido = RELOGIO()
    if terminou.is_set() or estado.get("fim", math.inf) <= pedido:
        return {"estado": "erro" if "erro" in estado else "terminou_antes",
                "erro": estado.get("erro"), "pedido_s": None}
    cancelar.set()
    if not terminou.wait(espera_s):
        return {"estado": "timeout", "pedido_s": pedido - estado["inicio"],
                "limite_espera_s": espera_s, "retorno_apos_pedido_s": None}
    if estado["fim"] < pedido:
        return {"estado": "erro" if "erro" in estado else "terminou_antes",
                "erro": estado.get("erro"), "pedido_s": None}
    return {
        "estado": "erro" if "erro" in estado else "retornou",
        "erro": estado.get("erro"), "pedido_s": pedido - estado["inicio"],
        "retorno_apos_pedido_s": estado["fim"] - pedido,
        "havia_pcm": any(t < pedido for t, _ in blocos),
        "bytes_apos_pedido": sum(n for t, n in blocos if t >= pedido),
    }


def gravar_wav(caminho, dados, taxa):
    with wave.open(str(caminho), "wb") as arquivo:
        arquivo.setnchannels(1)
        arquivo.setsampwidth(2)
        arquivo.setframerate(taxa)
        arquivo.writeframes(dados)


def distribuicao(valores):
    valores = sorted(v for v in valores if v is not None)
    if not valores:
        return {"n": 0, "p50": None, "p95": None}
    return {"n": len(valores), "p50": statistics.median(valores),
            "p95": valores[math.ceil(0.95 * len(valores)) - 1]}


class Memoria:
    """Amostras de RSS das árvores indicadas, uso do sistema e uso global da GPU."""

    def __init__(self, pids, gpu, intervalo):
        import psutil

        self.ps = psutil
        self.raizes = [psutil.Process(pid) for pid in {os.getpid(), *pids}]
        self.smi = shutil.which("nvidia-smi")
        self.gpu = gpu
        self.intervalo = intervalo
        self.parar = threading.Event()
        self.amostras = []
        self.origem = RELOGIO()
        self.tarefa = threading.Thread(target=self.amostrar, daemon=True)

    def registrar(self, fase):
        ram = None
        processos = {}
        try:
            for raiz in self.raizes:
                for processo in [raiz, *raiz.children(recursive=True)]:
                    processos[processo.pid] = processo
            ram = sum(p.memory_info().rss for p in processos.values()) / MIB
        except self.ps.Error:
            pass
        momento_ram = RELOGIO() - self.origem
        sistema = self.ps.virtual_memory()
        vram = None
        if self.smi:
            try:
                resultado = subprocess.run(
                    [self.smi, "-i", str(self.gpu), "--query-gpu=memory.used",
                     "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=2, check=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                vram = int(resultado.stdout.strip())
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        self.amostras.append({
            "fase": fase, "t_ram_s": momento_ram, "t_vram_s": RELOGIO() - self.origem,
            "ram_arvores_mib": ram, "ram_sistema_mib": (sistema.total - sistema.available) / MIB,
            "vram_gpu_mib": vram,
        })

    def amostrar(self):
        while not self.parar.wait(self.intervalo):
            self.registrar("amostra")

    def __enter__(self):
        self.registrar("antes")
        self.tarefa.start()
        return self

    def __exit__(self, tipo, valor, pilha):
        self.parar.set()
        self.tarefa.join()
        self.registrar("fim")

    def resumo(self):
        resultado = {}
        for campo in ("ram_arvores_mib", "ram_sistema_mib", "vram_gpu_mib"):
            valores = [a[campo] for a in self.amostras if a[campo] is not None]
            antes = self.amostras[0][campo]
            pico = max(valores, default=None)
            resultado[campo] = {
                "antes": antes, "pico_amostrado": pico, "fim": self.amostras[-1][campo],
                "acrescimo_pico": pico - antes if antes is not None and pico is not None else None,
                "amostras_validas": len(valores),
            }
        return resultado


def selecionar_itens(conteudo, ids, limite):
    itens = conteudo["itens"]
    por_id = {str(i["id"]): i for i in itens}
    if len(por_id) != len(itens):
        raise ValueError("O corpus contém ID duplicado.")
    if ids is not None:
        if not isinstance(ids, list) or len({str(i) for i in ids}) != len(ids):
            raise ValueError("A seleção deve ser uma lista sem IDs repetidos.")
        if any(str(i) not in por_id for i in ids):
            raise ValueError("A seleção contém ID ausente no corpus.")
        itens = [por_id[str(i)] for i in ids]
    if limite:
        itens = itens[:limite]
    if not itens:
        raise ValueError("Nenhum item selecionado.")
    return itens


def montar_cego(sessoes, base):
    # Python 3.12 inclui audioop. A conversão só afeta as cópias de escuta.
    import audioop

    tomadas = []
    for sessao in sessoes:
        medidas = ler_json(sessao / "medidas.json")
        if medidas["configuracao"]["interromper_ms"] is not None:
            raise ValueError("Sessão de interrupção não fornece tomadas de escuta.")
        for linha in medidas["itens"]:
            if linha["estado"] == "ok":
                tomadas.append((sessao, medidas["sessao"], linha))
    if not tomadas:
        raise ValueError("Nenhuma tomada completa.")
    random.SystemRandom().shuffle(tomadas)
    destino = novo_destino(base, "lote")
    escuta = destino / "escuta"
    privado = destino / "privado"
    escuta.mkdir()
    privado.mkdir()
    chave = {}
    with (escuta / "ficha.csv").open("w", encoding="utf-8-sig", newline="") as ficha:
        tabela = csv.writer(ficha)
        tabela.writerow(("arquivo", *NOTAS, "instante_defeito_s", "observacao"))
        for sessao, codigo, linha in tomadas:
            origem = arquivo_local(sessao / "audios", linha["arquivo"])
            with wave.open(str(origem), "rb") as onda:
                if (onda.getnchannels(), onda.getsampwidth(), onda.getcomptype()) != (1, 2, "NONE"):
                    raise ValueError("Tomada incompatível com PCM16 mono.")
                taxa = onda.getframerate()
                dados = onda.readframes(onda.getnframes())
            if taxa != 44100:
                dados, _ = audioop.ratecv(dados, 2, 1, taxa, 44100, None)
            nome = f"{uuid.uuid4().hex}.wav"
            gravar_wav(escuta / nome, dados, 44100)
            tabela.writerow([nome] + [""] * (len(NOTAS) + 2))
            chave[nome] = {"sessao": codigo, "tomada": linha["arquivo"], "id": linha["id"],
                           "estilo": linha["estilo"], "semente": linha["semente"]}
    gravar_json(privado / "chave.json", chave)
    return destino


def executar(a):
    perfil = ler_json(a.perfil) if a.perfil else {}
    bruto = CORPUS.read_bytes()
    itens = selecionar_itens(json.loads(bruto), ler_json(a.ids) if a.ids else None, a.limite)
    sementes = [int(s) for s in a.sementes.split(",")]
    if len(set(sementes)) != len(sementes) or not all(0 <= s <= 2**32 - 1 for s in sementes):
        raise ValueError("Use sementes distintas entre 0 e 4294967295.")
    if a.motor == "zonos" and isinstance(perfil, dict):
        conhecidos = {str(i["id"]) for i in json.loads(bruto)["itens"]}
        if set(perfil.get("trechos", {})) - conhecidos:
            raise ValueError("Perfil contém trechos para ID inexistente no corpus.")
    pasta = novo_destino(a.saida, "sessao")
    (pasta / "audios").mkdir()
    configuracao = {
        "motor": a.motor, "voz": a.voz or ("pf_dora" if a.motor == "kokoro" else None),
        "rotulo": a.rotulo, "perfil": perfil, "gemma_declarado": a.gemma,
        "sementes": sementes, "semente_ordem": a.semente, "ciclos": a.ciclos,
        "aquecimentos": a.aquecimentos, "interromper_ms": a.interromper_ms,
        "estilo": a.estilo, "corpus_sha256": hashlib.sha256(bruto).hexdigest(),
        "ids": [i["id"] for i in itens], "gpu": a.gpu, "intervalo_solicitado_s": a.intervalo,
        "quantidade_pids_externos": len(a.pid_motor), "python": sys.version.split()[0],
    }
    gravar_json(pasta / "configuracao.json", configuracao)
    print(f"Sessão: {pasta}", flush=True)
    linhas = []
    ordem = random.Random(a.semente)
    memoria = Memoria(a.pid_motor, a.gpu, a.intervalo)

    def estilo_de(item):
        return a.estilo or ("alerta" if item["categoria"] == "alerta" else "neutro")

    with memoria, (pasta / "andamento.jsonl").open("w", encoding="utf-8") as diario:
        inicio = RELOGIO()
        motor = criar_motor(a, perfil)
        carga = RELOGIO() - inicio
        configuracao.update(entrega=motor.entrega, controle_semente=motor.controle_semente)
        gravar_json(pasta / "configuracao.json", configuracao)
        for n in range(a.aquecimentos):
            item = itens[n % len(itens)]
            consumir(motor, item, estilo_de(item), sementes[0], threading.Event(), guardar=False)
        for ciclo in range(1, a.ciclos + 1):
            pedidos = [(item, semente) for item in itens for semente in sementes]
            ordem.shuffle(pedidos)
            for item, semente in pedidos:
                estilo = estilo_de(item)
                linha = {"id": item["id"], "categoria": item["categoria"], "estilo": estilo,
                         "caracteres": len(item["texto"]), "semente": semente, "ciclo": ciclo,
                         "ordem": len(linhas) + 1, "inicio_s": RELOGIO() - memoria.origem}
                try:
                    if a.interromper_ms is not None:
                        linha.update(provar_parada(
                            motor, item, estilo, semente, a.interromper_ms / 1000, a.espera,
                        ))
                    else:
                        medida, dados = consumir(motor, item, estilo, semente, threading.Event())
                        nome = f"{uuid.uuid4().hex}.wav"
                        gravar_wav(pasta / "audios" / nome, dados, medida["taxa"])
                        linha.update(medida, arquivo=nome, estado="ok")
                except Exception as erro:
                    linha.update(estado="erro", erro=type(erro).__name__)
                    print(f"Falha no item {item['id']}: {erro}", file=sys.stderr)
                linha["fim_s"] = RELOGIO() - memoria.origem
                linhas.append(linha)
                diario.write(json.dumps(linha, ensure_ascii=False) + "\n")
                diario.flush()
                if linha["estado"] == "timeout":
                    break
            if linhas[-1]["estado"] == "timeout":
                break

    completas = [l for l in linhas if l["estado"] == "ok"]
    resumo = {
        "carga_adaptador_s": carga, "planejadas": a.ciclos * len(itens) * len(sementes),
        "tentativas": len(linhas), "completas": len(completas), "memoria": memoria.resumo(),
        "primeiro_audio_s": distribuicao(l["primeiro_audio_s"] for l in completas),
        "sintese_s": distribuicao(l["sintese_s"] for l in completas),
        "rtf": distribuicao(l["rtf"] for l in completas),
        "retorno_apos_pedido_s": distribuicao(
            l["retorno_apos_pedido_s"] for l in linhas if l["estado"] == "retornou"
        ),
    }
    gravar_json(pasta / "medidas.json", {
        "sessao": pasta.name, "configuracao": configuracao, "resumo": resumo, "itens": linhas,
        "amostras_memoria": memoria.amostras,
    })
    gravar_json(pasta / "chave.json", {
        l["arquivo"]: {"id": l["id"], "semente": l["semente"], "ciclo": l["ciclo"]}
        for l in completas
    })
    print(json.dumps(resumo, ensure_ascii=False, indent=2))
    return int(any(l["estado"] in {"erro", "timeout"} for l in linhas))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    acao = ap.add_mutually_exclusive_group(required=True)
    acao.add_argument("--motor", choices=["tons", "kokoro", "qwen-design", "pocket", "zonos"])
    acao.add_argument("--cegar", nargs="+", type=Path, metavar="SESSAO")
    ap.add_argument("--modelo-dir", type=Path)
    ap.add_argument("--voz")
    ap.add_argument("--perfil", type=Path)
    ap.add_argument("--rotulo", default="ensaio")
    ap.add_argument("--saida", type=Path, default=Path.home() / ".athena-voz" / "resultados")
    ap.add_argument("--limite", type=int, default=0)
    ap.add_argument("--ids", type=Path)
    ap.add_argument("--semente", type=int, default=7, help="ordem das tentativas")
    ap.add_argument("--sementes", default="7", help="sementes de síntese separadas por vírgula")
    ap.add_argument("--ciclos", type=int, default=1)
    ap.add_argument("--aquecimentos", type=int, default=0)
    ap.add_argument("--estilo", choices=["neutro", "casual", "didatica", "humor", "alerta"])
    ap.add_argument("--gemma", choices=["nao_informado", "ausente", "residente", "ativo"],
                    default="nao_informado")
    ap.add_argument("--gpu", type=int, default=0)
    ap.add_argument("--pid-motor", type=int, action="append", default=[])
    ap.add_argument("--intervalo", type=float, default=0.25)
    ap.add_argument("--interromper-ms", type=int)
    ap.add_argument("--espera", type=float, default=10.0, help="limite após pedir interrupção")
    a = ap.parse_args()
    if min(a.limite, a.aquecimentos, a.gpu) < 0 or a.ciclos < 1:
        ap.error("Contagem inválida.")
    if not all(math.isfinite(v) and v > 0 for v in (a.intervalo, a.espera)):
        ap.error("Intervalos devem ser positivos e finitos.")
    if a.interromper_ms is not None and a.interromper_ms < 0:
        ap.error("O atraso de interrupção deve ser não negativo.")
    try:
        if a.cegar:
            print(montar_cego(a.cegar, a.saida))
            return 0
        return executar(a)
    except (ValueError, OSError, ImportError, KeyError) as erro:
        print(f"Ensaio interrompido: {erro}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
