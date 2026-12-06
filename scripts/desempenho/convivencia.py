"""Mede o Gemma local sob pressão sintética de CPU, sem produzir áudio."""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import multiprocessing
import os
import random
import re
import statistics
import sys
import time
from contextlib import contextmanager
from pathlib import Path

MODELO = "gemma4:12b-it-qat"
CONTEXTO = 4096
LIMITE_SAIDA = 96
SISTEMA = "Responda em português e use apenas as informações do contexto sintético."
CONTEXTO_SINTETICO = "\n".join(
    f"Lote {indice:03d} contém quatro peças azuis e duas peças verdes."
    for indice in range(1, 91)
)
PERGUNTA = (
    "[contexto]\n" + CONTEXTO_SINTETICO + "\n[/contexto]\n"
    "Explique em um parágrafo de cinco frases como conferir a contagem dos lotes."
)
PALAVRA_ENCERRADA = re.compile(r"[^\W_]+(?=[\W_])")
PALAVRA = re.compile(r"[^\W_]+")
CAMPOS_DELTA = ("queda_tokens_pct", "atraso_palavra_ms", "atraso_total_ms")


def conexao():
    return http.client.HTTPConnection("127.0.0.1", 11434, timeout=120)


def consultar(caminho):
    cliente = conexao()
    try:
        cliente.request("GET", caminho)
        resposta = cliente.getresponse()
        if resposta.status != 200:
            raise ValueError(f"Consulta local {caminho} retornou HTTP {resposta.status}.")
        return json.load(resposta)
    finally:
        cliente.close()


def modelo_residente():
    modelos = consultar("/api/ps")["models"]
    if len(modelos) != 1 or modelos[0].get("name") != MODELO:
        raise ValueError("O ensaio exige apenas o modelo previsto residente no Ollama.")
    dados = modelos[0]
    if not dados.get("digest"):
        raise ValueError("Ollama omitiu o digest do modelo residente.")
    return {chave: dados.get(chave) for chave in ("digest", "size_vram", "context_length")}


def medir_requisicao():
    corpo = json.dumps({
        "model": MODELO,
        "messages": [
            {"role": "system", "content": SISTEMA},
            {"role": "user", "content": PERGUNTA},
        ],
        "stream": True,
        "think": False,
        "keep_alive": "5m",
        "options": {
            "temperature": 0,
            "seed": 42,
            "num_ctx": CONTEXTO,
            "num_predict": LIMITE_SAIDA,
        },
    }).encode("utf-8")
    cliente = conexao()
    primeiro_conteudo = primeira_palavra = None
    prefixo = ""
    try:
        inicio = time.perf_counter()
        cliente.request("POST", "/api/chat", body=corpo, headers={"Content-Type": "application/json"})
        resposta = cliente.getresponse()
        if resposta.status != 200:
            raise ValueError(f"Geração local retornou HTTP {resposta.status}. Confira modelo e opções.")
        for linha in resposta:
            if not linha.strip():
                continue
            evento = json.loads(linha)
            decorrido = time.perf_counter() - inicio
            if "error" in evento:
                raise ValueError("Ollama informou erro durante a geração.")
            trecho = evento.get("message", {}).get("content", "")
            if primeiro_conteudo is None and trecho.strip():
                primeiro_conteudo = decorrido
            final = evento.get("done") is True
            if primeira_palavra is None:
                prefixo += trecho
                if PALAVRA_ENCERRADA.search(prefixo) or (final and PALAVRA.search(prefixo)):
                    primeira_palavra = decorrido
            if final:
                quantidade = evento.get("eval_count")
                duracao = evento.get("eval_duration")
                if any(type(valor) is not int or valor <= 0 for valor in (quantidade, duracao)):
                    raise ValueError("Contagem ou duração da geração ausente ou inválida.")
                if primeira_palavra is None or primeiro_conteudo is None:
                    raise ValueError("Geração finalizada sem palavra visível.")
                return {
                    "tokens_s": quantidade * 1_000_000_000 / duracao,
                    "primeiro_conteudo_s": primeiro_conteudo,
                    "primeira_palavra_s": primeira_palavra,
                    "total_s": decorrido,
                    "tokens_saida": quantidade,
                    "avaliacao_ns": duracao,
                    "tokens_entrada_reportados": evento.get("prompt_eval_count"),
                    "entrada_ns": evento.get("prompt_eval_duration"),
                    "carga_ns": evento.get("load_duration"),
                    "termino": evento.get("done_reason"),
                }
        raise ValueError("Fluxo de geração encerrado sem evento final.")
    finally:
        cliente.close()


def ocupar_cpu(parar, pronto):
    bloco = bytes(256 * 1024)
    pronto.set()
    while not parar.is_set():
        for _ in range(16):
            hashlib.sha256(bloco).digest()


@contextmanager
def trabalhadores(quantidade):
    contexto = multiprocessing.get_context("spawn")
    parar = contexto.Event()
    processos = []
    sinais = []
    try:
        for _ in range(quantidade):
            pronto = contexto.Event()
            processo = contexto.Process(target=ocupar_cpu, args=(parar, pronto), daemon=True)
            processo.start()
            processos.append(processo)
            sinais.append(pronto)
        for pronto in sinais:
            if not pronto.wait(30):
                raise ValueError("Um trabalhador não iniciou a tempo.")
        yield processos
    finally:
        parar.set()
        for processo in processos:
            processo.join(3)
            if processo.is_alive():
                processo.terminate()
                processo.join()
            processo.close()


def segundos_cpu(monitores):
    total = 0.0
    for monitor in monitores:
        tempos = monitor.cpu_times()
        total += tempos.user + tempos.system
    return total


def medir_condicao(quantidade):
    import psutil  # Dependência existente da trava da Athena.

    with trabalhadores(quantidade) as processos:
        monitores = [psutil.Process(processo.pid) for processo in processos]
        time.sleep(0.5)
        inicio = time.perf_counter()
        cpu_inicial = segundos_cpu(monitores)
        medida = medir_requisicao()
        cpu_final = segundos_cpu(monitores)
        janela = time.perf_counter() - inicio
        if any(not processo.is_alive() for processo in processos):
            raise ValueError("Um trabalhador encerrou durante a amostra.")
        medida["processos"] = quantidade
        medida["janela_cpu_s"] = janela
        medida["cpu_equivalente"] = (cpu_final - cpu_inicial) / janela
        return medida


def executar(opcoes):
    gerador = random.Random(opcoes.semente)
    plano = []
    for quantidade in opcoes.processos:
        ordens = [indice % 2 == 0 for indice in range(opcoes.pares)]
        gerador.shuffle(ordens)
        plano.extend((quantidade, carga_primeiro) for carga_primeiro in ordens)
    gerador.shuffle(plano)

    versao = consultar("/api/version")["version"]
    residentes = consultar("/api/ps")["models"]
    if any(item.get("name") != MODELO for item in residentes):
        raise ValueError("Há outro modelo residente antes do ensaio.")
    aquecimento = medir_requisicao()
    modelo_inicial = modelo_residente()
    pares = []
    for indice, (quantidade, carga_primeiro) in enumerate(plano, start=1):
        print(f"Par {indice}/{len(plano)}, carga de {quantidade} processo(s).", file=sys.stderr)
        ordem = [quantidade, 0] if carga_primeiro else [0, quantidade]
        medidas = {numero: medir_condicao(numero) for numero in ordem}
        controle, carga = medidas[0], medidas[quantidade]
        deltas = {
            "queda_tokens_pct": 100 * (1 - carga["tokens_s"] / controle["tokens_s"]),
            "atraso_palavra_ms": 1000 * (carga["primeira_palavra_s"] - controle["primeira_palavra_s"]),
            "atraso_total_ms": 1000 * (carga["total_s"] - controle["total_s"]),
        }
        residente = modelo_residente()
        if residente != modelo_inicial:
            raise ValueError("Digest, contexto ou VRAM reportada pelo Ollama mudou durante a série.")
        pares.append({
            "par": indice, "processos": quantidade, "ordem": ordem,
            "controle": controle, "carga": carga, "deltas": deltas,
        })

    resumo = []
    for quantidade in opcoes.processos:
        grupo = [par for par in pares if par["processos"] == quantidade]
        medianas = {
            campo: statistics.median(par["deltas"][campo] for par in grupo)
            for campo in CAMPOS_DELTA
        }
        resumo.append({"processos": quantidade, "pares": len(grupo), "medianas_pareadas": medianas})
    return {
        "formato": 1, "modelo": MODELO, "residencia": modelo_inicial,
        "ollama": versao, "python": sys.version.split()[0], "plataforma": sys.platform,
        "processadores_logicos": os.cpu_count(), "contexto_solicitado": CONTEXTO,
        "limite_saida": LIMITE_SAIDA, "semente_ordem": opcoes.semente,
        "aquecimento_descartado": aquecimento, "pares": pares, "resumo": resumo,
    }


def main():
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--processos", type=int, nargs="+", default=[1, 2, 4])
    analisador.add_argument("--pares", type=int, default=6)
    analisador.add_argument("--semente", type=int, default=42)
    analisador.add_argument("--saida", type=Path)
    opcoes = analisador.parse_args()
    limite = os.cpu_count() or 1
    if len(set(opcoes.processos)) != len(opcoes.processos):
        analisador.error("As quantidades de processos devem ser distintas.")
    if any(numero < 1 or numero > limite for numero in opcoes.processos):
        analisador.error(f"Use entre 1 e {limite} processos por condição.")
    if opcoes.pares < 2 or opcoes.pares % 2:
        analisador.error("Use um número par de pares, pelo menos 2.")
    if opcoes.saida and opcoes.saida.exists():
        analisador.error("Escolha um arquivo de saída novo.")
    try:
        resultado = executar(opcoes)
        texto = json.dumps(resultado, ensure_ascii=False, indent=2, allow_nan=False)
        if opcoes.saida:
            with opcoes.saida.open("x", encoding="utf-8") as arquivo:
                arquivo.write(texto + "\n")
            print(json.dumps(resultado["resumo"], ensure_ascii=False, indent=2))
        else:
            print(texto)
    except (OSError, ValueError, KeyError, http.client.HTTPException) as erro:
        print(f"Ensaio inválido: {erro}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
