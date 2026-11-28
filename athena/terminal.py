"""Interface de terminal da Athena 3.0."""
from __future__ import annotations

import json
import os
import sys

from urllib.parse import urlparse

from rich.console import Console
from rich.markup import escape
from rich.panel import Panel

from . import privacidade
from .nucleo import Athena

AJUDA = """[bold]Comandos[/]
  /estado    mostra o estado interno dela (debug)
  /pensar    liga/desliga o raciocínio estendido (mais lento, mais inteligente)
  /metricas  liga/desliga o tempo de resposta e tokens/s
  /limpar    esquece a conversa atual (o estado emocional continua)
  /sair      encerra"""


def _descrever_ferramenta(dado: dict) -> str:
    args = dado.get("argumentos") or {}
    if dado["nome"] == "buscar_web":
        return f"🔎 buscando: {escape(str(args.get('consulta', '')))}..."
    if dado["nome"] == "ler_pagina":
        return f"📄 lendo {escape(urlparse(str(args.get('url', ''))).netloc)}..."
    return f"⚙ {dado['nome']}..."


def rodar(athena: Athena) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # acentos no PowerShell/CMD
    console = Console()

    console.print(Panel.fit(
        f"[bold magenta]ATHENA 3.0[/] · Projeto Olimpo\n[dim]cérebro: {athena.cerebro.modelo} · "
        f"busca: {'Tavily (+DuckDuckGo de reserva)' if os.environ.get('TAVILY_API_KEY') else 'DuckDuckGo'}[/]",
        border_style="magenta",
    ))

    try:
        instalado = athena.cerebro.modelo_instalado()
    except Exception:  # Ollama fechado: ConnectionError do httpx
        console.print(f"[red]Não consegui falar com o Ollama em {athena.cfg.host}.[/] "
                      "Abra o app Ollama (ou rode [bold]ollama serve[/]) e tente de novo.")
        return
    if not instalado:
        console.print(f"[red]Modelo '{athena.cerebro.modelo}' não encontrado.[/] "
                      f"Rode: [bold]ollama pull {athena.cerebro.modelo}[/]")
        return

    with console.status("acordando a Athena (carregando o modelo na GPU)..."):
        segundos = athena.aquecer()
    gpu = athena.cerebro.uso_de_gpu()
    if gpu is None:
        cor_gpu = "[yellow]GPU: ?[/]"
    elif gpu >= 0.99:
        cor_gpu = "[green]100% na GPU[/]"
    else:
        cor_gpu = f"[red]{gpu:.0%} na GPU — parte está na CPU (vai ficar lento). Rode scripts/diagnostico.py[/]"
    console.print(f"[dim]pronta em {segundos:.1f}s ·[/] {cor_gpu}  [dim]· /ajuda pra comandos[/]\n")

    try:
        _loop(athena, console)
    finally:
        with console.status("liberando a VRAM..."):
            liberou = athena.dormir()
        console.print("[dim]Athena dormindo. VRAM liberada.[/]" if liberou
                      else "[yellow]Não consegui falar com o Ollama pra liberar a VRAM.[/]")


def _loop(athena: Athena, console: Console) -> None:
    nome = athena.cfg.nome_usuario
    mostrar_metricas = True
    while True:
        try:
            texto = console.input(f"[bold cyan]{nome} ›[/] ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not texto:
            continue

        cmd = texto.lower()
        if cmd in ("/sair", "sair"):
            break
        if cmd == "/ajuda":
            console.print(AJUDA)
            continue
        if cmd == "/estado":
            console.print_json(json.dumps(athena.motor.resumo()))
            continue
        if cmd == "/pensar":
            athena.pensar = not athena.pensar
            console.print(f"[dim]raciocínio estendido: {'ligado' if athena.pensar else 'desligado'}[/]")
            continue
        if cmd == "/metricas":
            mostrar_metricas = not mostrar_metricas
            continue
        if cmd == "/limpar":
            athena.memoria.limpar()
            console.print("[dim]conversa esquecida.[/]")
            continue

        console.print("[bold magenta]Athena ›[/] ", end="")
        pensando = False
        tchau = False
        try:
            for ev in athena.responder(texto):
                if ev.tipo == "pensamento":
                    if not pensando:
                        console.print("[dim italic](pensando...)[/] ", end="")
                        pensando = True
                elif ev.tipo == "texto":
                    sys.stdout.write(ev.dado)
                    sys.stdout.flush()
                elif ev.tipo == "ferramenta":
                    console.print(f"[dim]{_descrever_ferramenta(ev.dado)}[/] ", end="", markup=True, highlight=False)
                elif ev.tipo == "despedida":
                    tchau = True
                elif ev.tipo == "aviso":
                    console.print(f"\n[yellow]{ev.dado}[/]")
                elif ev.tipo == "metricas" and mostrar_metricas:
                    m = ev.dado
                    console.print(
                        f"\n[dim]⏱ 1ª palavra {m['primeira_palavra_s']}s · total {m['total_s']}s · "
                        f"{m['tokens_por_s']} tok/s · prompt {m['tokens_prompt']} tok em {m['prompt_s']}s[/]",
                        end="",
                    )
        except KeyboardInterrupt:
            console.print("\n[dim](interrompido)[/]", end="")
        except Exception as exc:
            erro = privacidade.sanitizar(f"{type(exc).__name__}: {exc}", athena.registro)
            console.print(f"\n[red]erro: {escape(erro)}[/]", end="")
        console.print("\n")
        if tchau:
            break
