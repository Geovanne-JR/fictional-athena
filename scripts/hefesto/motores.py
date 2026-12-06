"""Confere um pacote vocal local usando um manifesto previamente aprovado."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import re
import stat
import sys
from pathlib import Path

DIGEST = re.compile(r"[0-9a-f]{64}")
IDENTIFICADOR = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
VERSAO = re.compile(r"[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}")
IDIOMA = re.compile(r"[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*")
SEGMENTO = re.compile(r"[a-z0-9][a-z0-9._-]{0,119}")
RESERVADOS = {"con", "prn", "aux", "nul"} | {
    f"{prefixo}{indice}" for prefixo in ("com", "lpt") for indice in range(1, 10)
}
CAMPOS = {
    "formato", "nome", "versao", "adaptador", "runtime", "idiomas",
    "licenca_codigo", "licenca_pesos", "arquivos",
}
OBRIGATORIOS = {"pesos", "licenca_codigo", "licenca_pesos"}
PAPEIS = OBRIGATORIOS | {"runtime", "recurso"}
LIMITE_MANIFESTO = 4 * 1024 * 1024


class PacoteInvalido(ValueError):
    """O pacote ou a referência fornecida falhou na conferência."""


def exigir(condicao, motivo):
    if not condicao:
        raise PacoteInvalido(motivo)


def corresponde(padrao, valor):
    return isinstance(valor, str) and padrao.fullmatch(valor) is not None


def objeto_sem_repeticao(pares):
    objeto = {}
    for chave, valor in pares:
        exigir(chave not in objeto, "chave_json_repetida")
        objeto[chave] = valor
    return objeto


def conferir_segmento(nome):
    exigir(corresponde(SEGMENTO, nome) and not nome.endswith("."), "caminho_invalido")
    exigir(nome.split(".", 1)[0] not in RESERVADOS, "nome_reservado")


def conferir_objeto(objeto):
    exigir(isinstance(objeto, dict) and set(objeto) == CAMPOS, "campos_do_manifesto")
    exigir(type(objeto["formato"]) is int and objeto["formato"] == 1, "formato_invalido")
    for campo in ("nome", "adaptador"):
        exigir(corresponde(IDENTIFICADOR, objeto[campo]), "identificador_invalido")
    exigir(corresponde(VERSAO, objeto["versao"]), "versao_invalida")
    exigir(objeto["runtime"] in ("cpu", "gpu"), "runtime_invalido")
    idiomas = objeto["idiomas"]
    exigir(isinstance(idiomas, list) and idiomas, "idiomas_invalidos")
    exigir(all(corresponde(IDIOMA, idioma) for idioma in idiomas), "idiomas_invalidos")
    exigir(len({idioma.lower() for idioma in idiomas}) == len(idiomas), "idioma_repetido")
    for campo in ("licenca_codigo", "licenca_pesos"):
        valor = objeto[campo]
        exigir(isinstance(valor, str) and 0 < len(valor) <= 256
               and valor == valor.strip() and valor.isprintable(), "licenca_invalida")

    itens = objeto["arquivos"]
    exigir(isinstance(itens, list) and itens, "inventario_vazio")
    inventario = {}
    papeis = set()
    for item in itens:
        exigir(isinstance(item, dict) and set(item) == {"caminho", "papel", "bytes", "sha256"},
               "campos_do_arquivo")
        caminho = item["caminho"]
        exigir(isinstance(caminho, str), "caminho_invalido")
        for segmento in caminho.split("/"):
            conferir_segmento(segmento)
        exigir(caminho not in inventario, "arquivo_repetido")
        exigir(isinstance(item["papel"], str) and item["papel"] in PAPEIS, "papel_invalido")
        exigir(type(item["bytes"]) is int and item["bytes"] >= 0, "tamanho_invalido")
        exigir(corresponde(DIGEST, item["sha256"]), "hash_invalido")
        inventario[caminho] = item
        papeis.add(item["papel"])
    exigir(OBRIGATORIOS <= papeis, "papel_obrigatorio_ausente")
    return inventario


def estado_sem_link(caminho):
    estado = caminho.lstat()
    reanalise = getattr(estado, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    exigir(not stat.S_ISLNK(estado.st_mode) and not reanalise, "link_ou_reanalise")
    return estado


def caminho_local(caminho):
    exigir(".." not in caminho.parts, "caminho_com_recuo")
    absoluto = caminho.absolute()
    if os.name == "nt":
        exigir(not absoluto.drive.startswith("\\\\"), "raiz_de_rede")
    for pai in reversed(absoluto.parents):
        estado_sem_link(pai)
    estado_sem_link(absoluto)
    return absoluto


def arquivos_locais(raiz):
    pendentes = [raiz]
    while pendentes:
        pasta = pendentes.pop()
        for caminho in pasta.iterdir():
            conferir_segmento(caminho.name)
            estado = estado_sem_link(caminho)
            if stat.S_ISDIR(estado.st_mode):
                pendentes.append(caminho)
            else:
                exigir(stat.S_ISREG(estado.st_mode) and estado.st_nlink == 1,
                       "arquivo_especial_ou_vinculado")
                yield caminho.relative_to(raiz).as_posix(), caminho, estado.st_size


def verificar(pacote: Path, manifesto: Path, sha256_manifesto: str) -> dict:
    exigir(corresponde(DIGEST, sha256_manifesto), "referencia_invalida")
    raiz = caminho_local(pacote)
    referencia = caminho_local(manifesto)
    exigir(raiz.is_dir(), "pacote_invalido")
    exigir(not referencia.is_relative_to(raiz), "manifesto_dentro_do_pacote")
    exigir(referencia.is_file(), "manifesto_invalido")
    with referencia.open("rb") as arquivo:
        bruto = arquivo.read(LIMITE_MANIFESTO + 1)
    exigir(len(bruto) <= LIMITE_MANIFESTO, "manifesto_grande")
    calculado = hashlib.sha256(bruto).hexdigest()
    exigir(hmac.compare_digest(calculado, sha256_manifesto), "referencia_divergente")
    try:
        objeto = json.loads(bruto.decode("utf-8"), object_pairs_hook=objeto_sem_repeticao)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as erro:
        raise PacoteInvalido("json_invalido") from erro
    inventario = conferir_objeto(objeto)
    vistos = set()
    total = 0
    for nome, caminho, tamanho in arquivos_locais(raiz):
        exigir(nome in inventario, "arquivo_extra")
        item = inventario[nome]
        exigir(tamanho == item["bytes"], "tamanho_divergente")
        with caminho.open("rb") as arquivo:
            digest = hashlib.file_digest(arquivo, "sha256").hexdigest()
        exigir(hmac.compare_digest(digest, item["sha256"]), "conteudo_divergente")
        vistos.add(nome)
        total += tamanho
    exigir(vistos == set(inventario), "arquivo_ausente")
    return {
        "nome": objeto["nome"], "versao": objeto["versao"], "runtime": objeto["runtime"],
        "adaptador": objeto["adaptador"], "sha256_manifesto": calculado,
        "quantidade_arquivos": len(vistos), "total_bytes": total,
    }


def main():
    analisador = argparse.ArgumentParser(description=__doc__)
    analisador.add_argument("--pacote", required=True, type=Path)
    analisador.add_argument("--manifesto", required=True, type=Path)
    analisador.add_argument("--sha256-manifesto", required=True)
    opcoes = analisador.parse_args()
    try:
        resultado = verificar(opcoes.pacote, opcoes.manifesto, opcoes.sha256_manifesto)
    except PacoteInvalido as erro:
        print(f"Conferência recusada: {erro}", file=sys.stderr)
        return 1
    except (OSError, ValueError):
        print("Conferência recusada: falha_de_leitura_ou_formato", file=sys.stderr)
        return 1
    print(json.dumps(resultado, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
