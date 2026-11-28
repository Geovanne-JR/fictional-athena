"""Partes comuns da prova de conceito F01.2 (NÃO é código produtivo da Athena).

Dados 100% sintéticos. Não importa nada de `athena/` de propósito: as classificações da F01.1
não são tratadas como dados confiáveis aqui. Tombstone = HMAC-SHA256(chave local de 32 bytes,
valor normalizado v1). Quedas: `Queda` (em processo, para rollback) ou os._exit (subprocesso).
"""
from __future__ import annotations

import hashlib
import hmac
import os
from pathlib import Path

NORMALIZACAO = "n1"  # versão da normalização dos tombstones


class Queda(Exception):
    """Interrupção simulada dentro do processo."""


class ValorEsquecido(Exception):
    """Tentativa de regravar um valor com tombstone (sem política nova, não ressuscita)."""


def normalizar(valor: str) -> str:
    return " ".join(valor.casefold().split())


def carregar_chave(pasta: Path) -> bytes:
    """Cria a chave UMA vez (O_EXCL). Chave existente com tamanho errado é erro: nunca regenerar
    (regenerar invalidaria todos os tombstones e permitiria ressuscitar valores)."""
    caminho = pasta / "chave.hmac"
    try:
        fd = os.open(caminho, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        chave = caminho.read_bytes()
        if len(chave) != 32:
            raise RuntimeError("chave HMAC corrompida: recusando abrir (não regenerar)")
        return chave
    try:
        os.write(fd, os.urandom(32))
        os.fsync(fd)
    finally:
        os.close(fd)
    return caminho.read_bytes()


def digest(chave: bytes, valor: str) -> bytes:
    return hmac.new(chave, f"{NORMALIZACAO}:{normalizar(valor)}".encode(), hashlib.sha256).digest()


def fsync_dir(pasta: Path) -> None:
    fd = os.open(pasta, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


class PontosDeQueda:
    """Ponto nomeado onde a execução pode cair. modo='processo' → os._exit(77) (queda real);
    modo='excecao' → Queda (rollback em processo)."""

    def __init__(self, ponto: str | None = None, modo: str = "excecao"):
        self.ponto, self.modo, self.vistos = ponto, modo, []

    def __call__(self, nome: str) -> None:
        self.vistos.append(nome)
        if nome == self.ponto:
            if self.modo == "processo":
                os._exit(77)
            raise Queda(nome)


def bytes_em_disco(pasta: Path) -> bytes:
    """Tudo o que está nos arquivos da pasta (banco, WAL, JSONL, temporários)."""
    return b"".join(p.read_bytes() for p in sorted(pasta.iterdir()) if p.is_file() and p.name != "chave.hmac")
