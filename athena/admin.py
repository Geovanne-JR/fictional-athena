"""
Administração da Athena (EXPERIMENTAL, só leitura e diagnóstico; nenhuma interface visual definitiva).

    python -m athena.admin                    # diagnóstico completo (sanitizado)
    python -m athena.admin perfis             # configs existentes: válidas? experimentais? homologadas?
    python -m athena.admin capacidades [--config X]   # painel único (o mesmo da candidata e do autoconhecimento)
    python -m athena.admin memoria [--config X]       # estado do armazém (SÓ contagens, nunca valores)
    python -m athena.admin backup --destino <pasta fora do repo> [--config X]
    python -m athena.admin encerrar           # como encerrar com segurança e se há uma Athena rodando

Sanitizado: caminhos com a pasta do usuário viram "~"; nada de perfil, .env, valores da memória ou tokens.
O Ollama só é consultado em endereço de LOOPBACK (127.0.0.1/localhost); outro host não é contatado.
"""
from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import re
import shutil
import sqlite3
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import urlparse

from .config import RAIZ, carregar

DEPENDENCIAS = ("ollama", "httpx", "psutil", "fastapi", "uvicorn", "rich")
CONFIGS_HOMOLOGADAS = {"athena.toml"}


def _sanitizar(texto: str) -> str:
    casa = str(Path.home())
    return texto.replace(casa, "~").replace(casa.replace("\\", "/"), "~")


def _sanitizar_tudo(obj):
    """Sanitiza ANTES de serializar (depois do JSON as barras viram \\\\ e a troca falharia — revisão Codex)."""
    if isinstance(obj, str):
        return _sanitizar(obj)
    if isinstance(obj, dict):
        return {k: _sanitizar_tudo(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitizar_tudo(v) for v in obj]
    return obj


def _config(caminho: Path | None):
    return carregar(caminho) if caminho else carregar()


def dependencias() -> dict:
    saida = {"python": platform.python_version()}
    for d in DEPENDENCIAS:
        try:
            saida[d] = importlib.metadata.version(d)
        except importlib.metadata.PackageNotFoundError:
            saida[d] = "AUSENTE"
    return saida


def ollama(cfg, http_get=None) -> dict:
    """Disponibilidade e presença do modelo — só em loopback, com prazo curto. Sem evidência = 'indisponivel'."""
    url = urlparse(cfg.host)
    if url.scheme != "http" or (url.hostname or "") not in ("127.0.0.1", "localhost"):
        return {"situacao": "nao_verificado", "motivo": "host não é loopback: não contatado"}
    try:
        porta = url.port or 11434
    except ValueError:
        return {"situacao": "nao_verificado", "motivo": "porta inválida"}
    base = f"http://127.0.0.1:{porta}"                       # IP literal: o nome não é resolvido nem passa por proxy
    if http_get is None:
        try:
            import httpx
        except ImportError:                                  # Argos ARG-11: dependência ausente não derruba o resto
            return {"situacao": "indisponivel", "motivo": "httpx_ausente"}

        def http_get(u):
            with httpx.Client(trust_env=False, follow_redirects=False, timeout=3.0) as c:   # sem proxy do ambiente
                r = c.get(u)
                r.raise_for_status()                         # Argos ARG-10: HTTP de erro não é "disponível"
                return r.json()
    try:
        versao = http_get(f"{base}/api/version").get("version")
        modelos = {m.get("name") for m in http_get(f"{base}/api/tags").get("models", [])}
    except Exception as exc:  # noqa: BLE001
        return {"situacao": "indisponivel", "motivo": type(exc).__name__}
    if not (isinstance(versao, str) and re.fullmatch(r"[\w.\-+]{1,32}", versao)):
        return {"situacao": "indisponivel", "motivo": "resposta_inesperada"}   # ARG-10: sem versão válida, sem evidência
    presente = cfg.modelo in modelos or f"{cfg.modelo}:latest" in modelos
    return {"situacao": "disponivel", "versao": versao, "modelo": cfg.modelo,
            "modelo_instalado": presente}


def gpu() -> dict:
    try:
        s = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.used,memory.total", "--format=csv,noheader"],
                           capture_output=True, text=True, timeout=10).stdout.strip()
        return {"situacao": "disponivel", "gpu": s} if s else {"situacao": "nao_verificado"}
    except (OSError, subprocess.SubprocessError):
        return {"situacao": "nao_verificado", "motivo": "nvidia-smi ausente"}


def instancia_rodando(pasta: Path) -> bool | None:
    from .instancia import AthenaJaRodando, TravaDeInstancia
    try:
        with TravaDeInstancia(pasta):
            return False
    except AthenaJaRodando:
        return True
    except OSError:
        return None


def perfis(pasta: Path | None = None) -> list[dict]:
    saida = []
    for arq in sorted((pasta or RAIZ / "config").glob("*.toml")):
        item = {"arquivo": arq.name, "homologada": arq.name in CONFIGS_HOMOLOGADAS}
        try:
            with open(arq, "rb") as f:
                bruto = tomllib.load(f)
            cfg = carregar(arq)
            from .candidata import _experimentais_ligadas, portao
            exp = _experimentais_ligadas(cfg)
            lab = isinstance(bruto.get("candidata"), dict)
            # o portão é da CANDIDATA; config antiga de laboratório da F02 que só liga personalidade não passa por ele
            aplica = lab or bool(set(exp) - {"personalidade_lab"})
            item.update(valida=True, experimentais=exp, laboratorio=lab,
                        portao=(portao(cfg, bruto) or "ok") if aplica else "nao_se_aplica (só personalidade de laboratório)")
        except (tomllib.TOMLDecodeError, KeyError, ValueError, OSError, TypeError) as exc:
            item.update(valida=False, motivo=type(exc).__name__)     # nunca o conteúdo da config
        saida.append(item)
    return saida


def memoria(cfg) -> dict:
    """SÓ LEITURA e SÓ contagens. Sem chave e sem abrir o Armazem (que poderia migrar o banco)."""
    db = Path(cfg.pasta_dados) / "memoria" / "memoria.db"
    if not db.exists():
        return {"situacao": "sem_armazem"}
    con = None
    try:
        con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)   # URI escapada: "#" não corta o mode=ro
        tabelas = {t for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}

        def n(t):
            return con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] if t in tabelas else None
        meta = dict(con.execute("SELECT chave, valor FROM meta").fetchall()) if "meta" in tabelas else {}
        versao = meta.get("esquema_versao") if meta.get("esquema_versao") in ("3", "4") else "desconhecida"
        integridade = "ok" if con.execute("PRAGMA quick_check").fetchone()[0] == "ok" else "com_problemas"
        return {"situacao": "ok", "integridade": integridade, "esquema_versao": versao, "fatos": n("fatos"), "tombstones": n("exclusoes"),
                "tarefas": n("tarefas"), "limpezas_pendentes": n("limpezas"),
                "chave_presente": (db.parent / "chave.hmac").exists()}
    except sqlite3.Error as exc:
        return {"situacao": "ilegivel", "motivo": type(exc).__name__}
    finally:
        if con is not None:
            con.close()


def voz_e_visual() -> dict:
    from . import reacoes, voz
    manifesto = reacoes.carregar_manifesto(RAIZ / "athena" / "recursos" / "reacoes_manifesto.json",
                                           RAIZ / "athena" / "recursos")
    return {"voz": {"motor": "nenhum configurado (benchmark pendente)", "estilos": list(voz.ESTILOS),
                    "reprodutor_windows": os.name == "nt", "ligada_ao_servico": False},
            "manifesto_visual": {"diagnosticos": manifesto.diagnosticos,
                                 "expressoes_com_arte": sorted(manifesto.recursos)}}


def diagnostico(cfg, http_get=None) -> dict:
    livre = shutil.disk_usage(Path(cfg.pasta_dados).anchor or ".").free // 2**30
    return {"dependencias": dependencias(), "ollama": ollama(cfg, http_get), "gpu": gpu(),
            "disco_livre_gib": livre, "athena_rodando": instancia_rodando(Path(cfg.pasta_dados)),
            "memoria": memoria(cfg), "voz_e_visual": voz_e_visual(), "perfis": perfis()}


ENCERRAR = ("Para encerrar com segurança: no terminal, /sair ou Ctrl+C (ou despeça-se); no servidor, Ctrl+C na janela "
            "dele. Ao sair, a Athena fecha o armazém e pede ao Ollama para liberar a VRAM — se o Ollama não confirmar, "
            "ela diz que não confirmou. Não há desligamento remoto por aqui, de propósito.")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="athena.admin")
    ap.add_argument("comando", nargs="?", default="diagnostico",
                    choices=["diagnostico", "perfis", "capacidades", "memoria", "backup", "encerrar"])
    ap.add_argument("--config", type=Path)
    ap.add_argument("--destino", type=Path)
    a = ap.parse_args(argv)
    try:
        cfg = _config(a.config)
    except (tomllib.TOMLDecodeError, KeyError, ValueError, OSError, TypeError) as exc:
        print(f"configuração inválida ({type(exc).__name__}): corrija o arquivo; nada foi iniciado.")
        return 3
    if a.comando == "perfis":
        saida = perfis()
    elif a.comando == "capacidades":
        from .candidata import painel, texto_do_painel
        print(texto_do_painel(painel(cfg)))
        return 0
    elif a.comando == "memoria":
        saida = memoria(cfg)
    elif a.comando == "encerrar":
        saida = {"athena_rodando": instancia_rodando(Path(cfg.pasta_dados)), "como": ENCERRAR}
    elif a.comando == "backup":
        if a.destino is None:
            print("informe --destino (uma pasta FORA do repositório)")
            return 2
        destino = a.destino.resolve()
        if destino == RAIZ.resolve() or RAIZ.resolve() in destino.parents:
            print("o destino do backup tem que ficar FORA do repositório")
            return 2
        from .instancia import AthenaJaRodando, TravaDeInstancia
        import importlib.util
        spec = importlib.util.spec_from_file_location("backup_armazem", RAIZ / "scripts" / "memoria" / "backup_armazem.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        try:
            with TravaDeInstancia(Path(cfg.pasta_dados)):    # a trava fica PRESA durante a cópia (Codex)
                saida = mod.fazer_backup(Path(cfg.pasta_dados) / "memoria", destino)
        except (AthenaJaRodando, OSError):
            print("feche a Athena antes do backup (instantâneo consistente); a trava não pôde ser obtida")
            return 2
        saida.pop("sha256", None)
    else:
        saida = diagnostico(cfg)
    print(json.dumps(_sanitizar_tudo(saida), ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
