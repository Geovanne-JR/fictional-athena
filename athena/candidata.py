"""
Candidata integrada (EXPERIMENTAL; docs/fenix/CANDIDATA_INTEGRADA.md): portão de inicialização + painel único do que
está disponível, desligado, bloqueado ou não verificado. Não muda nenhuma configuração homologada.

    python -m athena.candidata                 # só mostra o painel e o resultado do portão
    python -m athena.candidata --iniciar       # portão + terminal
    python -m athena.candidata --iniciar --servidor

Portão (falha FECHADA): capacidade experimental ligada exige `[candidata] dados_sinteticos = true`, pasta de dados
DIFERENTE da pasta real (`data`), perfil de exemplo (nunca `config/perfil.md`) e rede real desligada.
O painel reaproveita o inventário do autoconhecimento (existe/habilitada/autorizada/saúde) e acrescenta o GATE de
homologação de cada capacidade — sem estado novo guardado.
"""
from __future__ import annotations

import argparse
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import autoconhecimento
from .config import RAIZ, Config, carregar

CONFIG_CANDIDATA = RAIZ / "config" / "athena_candidata.toml"
PASTA_REAL = (RAIZ / "data").resolve()
PERFIL_REAL = (RAIZ / "config" / "perfil.md").resolve()
PERFIL_EXEMPLO = (RAIZ / "config" / "perfil.exemplo.md").resolve()
MARCA_SINTETICA = ".dados_sinteticos"      # criada pelo portão na pasta NOVA; pasta existente sem ela é recusada

# Situação de homologação (fonte: STATUS e CONSOLIDACAO_HOMOLOGACAO.md). Mudar aqui só quando o Gegê homologar.
HOMOLOGACAO = {
    "buscar_web": "experimental — Bob F02 resolvido; falta conferir os links e o pacote f6d7270",
    "ler_pagina": "fora do 1º recorte do piloto",
    "status_do_pc": "fundação homologada",
    "memoria": "experimental — auditoria do pacote f6d7270 pendente",
    "memoria_recuperacao": "experimental — auditoria do pacote f6d7270 pendente",
    "tarefas": "experimental — auditoria do delta (esquema v4) pendente",
    "competencias": "avaliada sem ganho (05/12); desligada por padrão",
    "voz": "BLOQUEADA — motor não escolhido; ligação ao serviço depende da auditoria do servidor",
    "iniciativa": "BLOQUEADA — nenhuma fonte real consentida; ligação ao serviço pendente",
    "code": "BLOQUEADO — somente leitura isolado; falta integrar a política por escopo e o Bob",
    "hud": "experimental — servidor/HUD no pacote f6d7270 (só 127.0.0.1)",
}
BLOQUEADAS = frozenset({"voz", "iniciativa", "code"})


@dataclass(frozen=True)
class LinhaPainel:
    id: str
    nome: str
    situacao: str          # disponivel | desligada | bloqueada | nao_verificada | nao_existe
    detalhe: str


def _experimentais_ligadas(cfg: Config) -> list[str]:
    ligadas = []
    for nome, ligada in (("memoria", cfg.memoria_captura), ("memoria_recuperacao", cfg.memoria_recuperacao),
                         ("tarefas", cfg.ariadne), ("autoconhecimento", cfg.autoconhecimento),
                         ("competencias", cfg.competencias), ("personalidade_lab", cfg.personalidade != "base"),
                         ("pesquisa_piloto", cfg.capacidades is not None and "buscar_web" in (cfg.capacidades or ()))):
        if ligada:
            ligadas.append(nome)
    return ligadas


def portao(cfg: Config, bruto: dict, *, exigir_isolamento: bool = False) -> list[str]:
    """Problemas que IMPEDEM a candidata de iniciar (lista vazia = pode). Nunca abre exceção para dado real.
    `exigir_isolamento` (Argos ARG-09, usado pela pré-alfa): as condições de laboratório valem MESMO sem nada
    experimental ligado — sem isso, uma config "de sempre" apontando para `data` passava e o lançador a tratava
    (e copiava) como sintética."""
    problemas = []
    candidata = isinstance(bruto.get("candidata"), dict)
    if candidata and cfg.rede_real:                        # vale SEMPRE na candidata (revisão Codex)
        problemas.append("rede real ligada: pesquisa real exige homologação e o roteiro aprovado")
    if not _experimentais_ligadas(cfg) and not exigir_isolamento:
        return problemas                                   # nada experimental: é a Athena de sempre
    if not candidata or bruto["candidata"].get("dados_sinteticos") is not True:
        problemas.append("capacidade experimental exige [candidata] dados_sinteticos = true")
    if cfg.rede_real and not candidata:
        problemas.append("rede real ligada: pesquisa real exige homologação e o roteiro aprovado")
    # Lista de PERMISSÃO (não de bloqueio): só o perfil de exemplo exato; pasta de dados só dentro de data/, com nome
    # "candidata*", e NOVA (vazia) ou já marcada como sintética — uma pasta real com outro nome não passa (Codex).
    if Path(cfg.arquivo_perfil).resolve() != PERFIL_EXEMPLO:
        problemas.append("na candidata, o perfil tem que ser o de exemplo (config/perfil.exemplo.md)")
    pasta = Path(cfg.pasta_dados).resolve()
    if pasta.parent != PASTA_REAL or not pasta.name.startswith("candidata"):
        problemas.append("a pasta de dados da candidata tem que ser data/candidata* (separada da real)")
    elif pasta.exists() and any(pasta.iterdir()) and not (pasta / MARCA_SINTETICA).exists():
        problemas.append("a pasta de dados já tem conteúdo e não foi criada como sintética; use uma pasta nova")
    return problemas


def marcar_sintetica(cfg: Config) -> None:
    pasta = Path(cfg.pasta_dados)
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / MARCA_SINTETICA).write_text("pasta criada pelo portão da candidata: só dados sintéticos\n",
                                         encoding="utf-8")


_EXPERIMENTAIS = frozenset({"buscar_web", "memoria", "memoria_recuperacao", "tarefas", "competencias", "hud"})


def painel(cfg: Config, *, armazem=None, ferramentas_ativas: bool | None = None, sondar: bool = False,
           portao_ok: bool = True) -> list[LinhaPainel]:
    linhas = []
    for e in autoconhecimento.inventario(cfg, None, armazem=armazem, ferramentas_ativas=ferramentas_ativas,
                                         sondar=sondar):
        gate = HOMOLOGACAO.get(e.id, "")
        if not e.existe:
            situacao, detalhe = "nao_existe", "não existe nesta versão"
        elif e.id in BLOQUEADAS:
            situacao, detalhe = "bloqueada", gate
        elif not e.habilitada:
            situacao, detalhe = "desligada", gate or "desligada nesta configuração"
        elif e.saude in ("desconhecida", "nao_verificada"):
            situacao, detalhe = "nao_verificada", (gate + "; " if gate else "") + "saúde não verificada"
        elif e.saude == "indisponivel":
            situacao, detalhe = "bloqueada", "indisponível agora"
        else:
            situacao, detalhe = "disponivel", gate
        linhas.append(LinhaPainel(e.id, e.nome, situacao, detalhe))
    code = "code"
    if not any(l.id == code for l in linhas):
        linhas.append(LinhaPainel(code, "Athena Code (ler projetos autorizados)", "bloqueada", HOMOLOGACAO[code]))
    linhas.append(LinhaPainel("hud", "HUD no navegador (127.0.0.1)", "nao_verificada", HOMOLOGACAO["hud"]))
    if not portao_ok:                                     # portão fechado: nada experimental aparece disponível
        linhas = [LinhaPainel(l.id, l.nome, "bloqueada", "portão da candidata fechado")
                  if l.id in _EXPERIMENTAIS and l.situacao != "desligada" else l for l in linhas]
    return linhas


def texto_do_painel(linhas: list[LinhaPainel]) -> str:
    rotulo = {"disponivel": "DISPONÍVEL", "desligada": "desligada", "bloqueada": "BLOQUEADA",
              "nao_verificada": "não verificada", "nao_existe": "não existe"}
    return "\n".join(f"[{rotulo[l.situacao]:^14}] {l.nome}" + (f" — {l.detalhe}" if l.detalhe else "") for l in linhas)


def carregar_candidata(caminho: Path = CONFIG_CANDIDATA) -> tuple[Config, dict]:
    with open(caminho, "rb") as f:
        bruto = tomllib.load(f)
    return carregar(caminho), bruto


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="athena.candidata")
    ap.add_argument("--config", type=Path, default=CONFIG_CANDIDATA)
    ap.add_argument("--iniciar", action="store_true")
    ap.add_argument("--servidor", action="store_true")
    a = ap.parse_args(argv)
    try:
        cfg, bruto = carregar_candidata(a.config)
    except (tomllib.TOMLDecodeError, KeyError, ValueError, OSError, TypeError) as exc:
        print(f"configuração inválida ({type(exc).__name__}): corrija o arquivo; nada foi iniciado.")
        return 3
    problemas = portao(cfg, bruto)
    print(texto_do_painel(painel(cfg, portao_ok=not problemas)))
    if problemas:
        print("\nPORTÃO FECHADO:\n- " + "\n- ".join(problemas))
        return 2
    print("\nPortão: ok (experimental, só dados sintéticos; nada aqui está homologado).")
    if not a.iniciar:
        return 0
    from .instancia import TravaDeInstancia
    from .nucleo import Athena
    if _experimentais_ligadas(cfg):
        marcar_sintetica(cfg)
    with TravaDeInstancia(cfg.pasta_dados):
        athena = Athena(cfg)
        if a.servidor:
            from .servidor import rodar_servidor
            rodar_servidor(athena)
        else:
            from .terminal import rodar
            rodar(athena)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
