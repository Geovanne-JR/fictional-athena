"""
Lançador da CANDIDATA PRÉ-ALFA (EXPERIMENTAL, só dados sintéticos; docs/fenix/PREALFA.md).

    python -m athena.prealfa                     # painel + modalidades + portão (não inicia)
    python -m athena.prealfa --diagnostico       # dependências, Ollama (loopback), GPU, memória — sanitizado
    python -m athena.prealfa --iniciar [--modo terminal|hud]
    python -m athena.prealfa --usar config/OUTRA.toml    # troca o perfil (validado pelo portão); guarda o anterior
    python -m athena.prealfa --voltar            # volta ao perfil anterior

Reaproveita o PORTÃO e o PAINEL da candidata (`athena/candidata.py`, sem alterá-los) e a administração
(`athena/admin.py`). Acrescenta só o que a operação cotidiana pede: verificação antes de iniciar (nada abre sem o
Ollama e o modelo), escolha da modalidade (voz e escuta BLOQUEADAS, com o motivo), instantâneo do armazém SINTÉTICO
antes de cada início (mantém os 3 últimos), troca/volta de perfil e encerramento que diz o que aconteceu.
Nunca libera dado real, rede real, voz, escuta ou o Code: isso continua nos portões de homologação.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tomllib
from pathlib import Path

from . import admin, candidata
from .config import RAIZ

ESTADO = RAIZ / "data" / "candidata_estado.json"          # data/ fica fora do git
INSTANTANEOS = RAIZ / "data" / "candidata_instantaneos"
MANTER_INSTANTANEOS = 3
PASTA_CONFIGS = (RAIZ / "config").resolve()

# Modalidade → (situação, motivo). Voz e escuta só mudam quando o Gegê aprovar o motor E a auditoria (P3).
MODALIDADES = {
    "terminal": ("disponivel", "conversa por texto no terminal"),
    "hud": ("experimental", "servidor local + HUD no navegador (só 127.0.0.1); visual PROVISÓRIO, sem avaliação "
                            "pessoal até a identidade audiovisual ficar pronta"),
    "voz": ("bloqueada", "motor de voz não escolhido pelo laboratório; ligação ao serviço depende do P3"),
    "escuta": ("bloqueada", "motor de reconhecimento não escolhido (F-ADR-015); microfone real desligado por política"),
}
INICIAVEIS = ("terminal", "hud")


# ───────────── perfis: atual e anterior (o "voltar") ─────────────
def _rel(caminho: Path) -> str:
    return Path(caminho).resolve().relative_to(RAIZ.resolve()).as_posix()


def ler_estado(arq: Path = ESTADO) -> dict:
    try:
        estado = json.loads(Path(arq).read_text(encoding="utf-8"))
        return estado if isinstance(estado, dict) else {}
    except (OSError, ValueError):
        return {}


def _gravar_estado(estado: dict, arq: Path = ESTADO) -> None:
    arq = Path(arq)
    arq.parent.mkdir(parents=True, exist_ok=True)
    tmp = arq.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, arq)                                       # troca atômica: nunca um estado pela metade


def problemas_do_perfil(caminho: Path) -> list[str]:
    """Um perfil só vale se estiver em config/, carregar e passar no portão da candidata."""
    caminho = Path(caminho)
    try:
        resolvido = caminho.resolve()
    except OSError:
        return ["caminho inválido"]
    if resolvido.parent != PASTA_CONFIGS or resolvido.suffix != ".toml" or not resolvido.is_file():
        return ["o perfil tem que ser um arquivo .toml existente dentro de config/"]
    try:
        cfg, bruto = candidata.carregar_candidata(resolvido)
    except (tomllib.TOMLDecodeError, KeyError, ValueError, OSError, TypeError) as exc:
        return [f"configuração inválida ({type(exc).__name__})"]
    return candidata.portao(cfg, bruto, exigir_isolamento=True)


def perfil_atual(arq: Path = ESTADO) -> Path:
    atual = ler_estado(arq).get("atual")
    if isinstance(atual, str) and not problemas_do_perfil(RAIZ / atual):
        return RAIZ / atual
    return candidata.CONFIG_CANDIDATA                           # estado ausente/estragado: o padrão, nunca outro


def usar(caminho: Path, arq: Path = ESTADO) -> list[str]:
    if problemas := problemas_do_perfil(caminho):
        return problemas
    anterior = _rel(perfil_atual(arq))
    novo = _rel(caminho)
    if novo != anterior:
        _gravar_estado({"atual": novo, "anterior": anterior}, arq)
    return []


def voltar(arq: Path = ESTADO) -> tuple[str | None, list[str]]:
    estado = ler_estado(arq)
    anterior = estado.get("anterior")
    if not isinstance(anterior, str):
        return None, ["não há perfil anterior registrado"]
    if problemas := problemas_do_perfil(RAIZ / anterior):
        return None, [f"o perfil anterior não passa mais no portão: {p}" for p in problemas]
    _gravar_estado({"atual": anterior, "anterior": _rel(perfil_atual(arq))}, arq)
    return anterior, []


# ───────────── verificação antes de iniciar ─────────────
def verificar_antes(cfg, http_get=None) -> list[str]:
    """O que IMPEDE de iniciar. O terminal homologado chama o modelo logo ao abrir: sem Ollama, nem tenta."""
    impedimentos = [f"dependência ausente: {d}" for d, v in admin.dependencias().items() if v == "AUSENTE"]
    o = admin.ollama(cfg, http_get)
    if o["situacao"] != "disponivel":
        impedimentos.append("Ollama indisponível no 127.0.0.1 — abra o Ollama e tente de novo "
                            f"({o.get('motivo', o['situacao'])})")
    elif not o["modelo_instalado"]:
        impedimentos.append(f"modelo {cfg.modelo} não instalado no Ollama (nenhum download é feito por aqui)")
    return impedimentos


def instantaneo(cfg, destino: Path = INSTANTANEOS, manter: int = MANTER_INSTANTANEOS) -> str | None:
    """Cópia consistente do armazém SINTÉTICO antes de abrir (o caminho de volta se algo der errado)."""
    origem = Path(cfg.pasta_dados) / "memoria"
    if not (origem / "memoria.db").is_file() or not (origem / "chave.hmac").is_file():
        return None
    import importlib.util
    spec = importlib.util.spec_from_file_location("backup_armazem", RAIZ / "scripts" / "memoria" / "backup_armazem.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    feito = mod.fazer_backup(origem, Path(destino))
    antigos = sorted(p for p in Path(destino).iterdir() if p.is_dir() and p.name.startswith("armazem-"))
    for velho in antigos[:-manter]:
        shutil.rmtree(velho, ignore_errors=True)
    return Path(feito["pasta"]).name


def texto_modalidades() -> str:
    rot = {"disponivel": "DISPONÍVEL", "experimental": "experimental", "bloqueada": "BLOQUEADA"}
    return "\n".join(f"[{rot[s]:^14}] {m} — {d}" for m, (s, d) in MODALIDADES.items())


# ───────────── execução ─────────────
def main(argv: list[str] | None = None, *, http_get=None, estado: Path = ESTADO) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="athena.prealfa")
    ap.add_argument("--config", type=Path, help="perfil para esta execução (não muda o perfil atual)")
    ap.add_argument("--iniciar", action="store_true")
    ap.add_argument("--modo", choices=INICIAVEIS, default="terminal")
    ap.add_argument("--diagnostico", action="store_true")
    ap.add_argument("--usar", type=Path)
    ap.add_argument("--voltar", action="store_true")
    a = ap.parse_args(argv)

    if a.usar is not None:
        if problemas := usar(a.usar, estado):
            print("Perfil NÃO trocado:\n- " + "\n- ".join(problemas))
            return 2
        print(f"Perfil atual: {_rel(a.usar)} (o anterior ficou guardado; volte com --voltar).")
        return 0
    if a.voltar:
        anterior, problemas = voltar(estado)
        print(f"Perfil atual: {anterior}" if anterior else "Não voltei:\n- " + "\n- ".join(problemas))
        return 0 if anterior else 2

    caminho = a.config or perfil_atual(estado)
    try:
        cfg, bruto = candidata.carregar_candidata(caminho)
    except (tomllib.TOMLDecodeError, KeyError, ValueError, OSError, TypeError) as exc:
        print(f"configuração inválida ({type(exc).__name__}): corrija o arquivo ou use --voltar; nada foi iniciado.")
        return 3
    if a.diagnostico:
        print(json.dumps(admin._sanitizar_tudo(admin.diagnostico(cfg, http_get)), ensure_ascii=False, indent=1,
                         default=str))
        return 0

    problemas = candidata.portao(cfg, bruto, exigir_isolamento=True)   # ARG-09: laboratório SEMPRE isolado
    print(f"Perfil: {_rel(caminho) if Path(caminho).resolve().is_relative_to(RAIZ.resolve()) else Path(caminho).name}")
    print(candidata.texto_do_painel(candidata.painel(cfg, portao_ok=not problemas)))
    print("\nModalidades:\n" + texto_modalidades())
    if problemas:
        print("\nPORTÃO FECHADO:\n- " + "\n- ".join(problemas))
        return 2
    print("\nPortão: ok (experimental, só dados sintéticos; nada aqui está homologado).")
    if not a.iniciar:
        return 0

    if impedimentos := verificar_antes(cfg, http_get):
        print("\nNÃO INICIEI:\n- " + "\n- ".join(impedimentos))
        return 4
    from .instancia import AthenaJaRodando, TravaDeInstancia
    if candidata._experimentais_ligadas(cfg):
        candidata.marcar_sintetica(cfg)
    try:
        with TravaDeInstancia(cfg.pasta_dados):
            snap = instantaneo(cfg)
            print(f"Instantâneo do armazém sintético: {snap}" if snap else "Armazém sintético ainda vazio.")
            return _rodar(cfg, a.modo, snap)
    except AthenaJaRodando:
        print("Já existe uma Athena rodando com esta pasta de dados. Feche-a antes (python -m athena.admin encerrar).")
        return 2


def _rodar(cfg, modo: str, snap: str | None) -> int:
    from .nucleo import Athena
    try:
        athena = Athena(cfg)
        if modo == "hud":
            from .servidor import rodar_servidor
            rodar_servidor(athena)
        else:
            from .terminal import rodar
            rodar(athena)
        return 0
    except KeyboardInterrupt:
        print("\nEncerrada pelo teclado.")
        return 0
    except Exception as exc:  # noqa: BLE001 — a mensagem diz o caminho de volta; nunca o conteúdo
        print(f"\nA Athena parou por um erro ({type(exc).__name__}). A rodada em curso pode ter se perdido; o resto "
              "do armazém fica como estava.\nCaminhos de volta: `python -m athena.prealfa --voltar` (perfil anterior)"
              + (f"; instantâneo {snap} em data/candidata_instantaneos (restaurar com "
                 "scripts/memoria/restaurar_armazem.py)" if snap else "") + ".")
        return 5


if __name__ == "__main__":
    raise SystemExit(main())
