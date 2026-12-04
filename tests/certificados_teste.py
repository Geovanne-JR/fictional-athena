"""Certificados SÓ DE TESTE para o servidor TLS local de test_transporte_restrito.py, gerados na hora
numa pasta temporária (nenhuma chave privada fica no repositório, que é público). Usa o `openssl` do
sistema ou o do Git para Windows; sem ele, quem chama pula os testes de TLS com o motivo explícito."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

HOST = "html.duckduckgo.com"
_CANDIDATOS = (r"C:\Program Files\Git\usr\bin\openssl.exe", r"C:\Program Files\Git\mingw64\bin\openssl.exe",
               "/usr/bin/openssl")


def openssl() -> str | None:
    achado = shutil.which("openssl")
    if achado:
        return achado
    return next((c for c in _CANDIDATOS if Path(c).exists()), None)


def gerar(pasta: Path) -> set[str]:
    """Gera ca, servidor, outro_nome, vencido (se o openssl aceitar datas no passado) e autoassinado.
    Devolve os nomes gerados."""
    exe = openssl()
    if exe is None:
        raise FileNotFoundError("openssl não encontrado")

    def rodar(*args: str) -> bool:
        r = subprocess.run([exe, *args], cwd=pasta, capture_output=True, text=True, timeout=60)
        return r.returncode == 0

    ec = ("-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes")
    if not rodar("req", "-x509", *ec, "-keyout", "ca.key", "-out", "ca.pem", "-subj", "/CN=Athena Teste CA",
                 "-days", "3650", "-addext", "basicConstraints=critical,CA:TRUE",
                 "-addext", "keyUsage=critical,keyCertSign,cRLSign"):
        raise RuntimeError("openssl não gerou a CA de teste")
    gerados = {"ca"}

    def folha(nome: str, san: str, datas: tuple[str, ...], autoassinado: bool = False) -> None:
        (pasta / f"{nome}.ext").write_text(f"subjectAltName=DNS:{san}\nbasicConstraints=CA:FALSE\n"
                                           "extendedKeyUsage=serverAuth\n", encoding="ascii")
        if not rodar("req", "-new", *ec, "-keyout", f"{nome}.key", "-out", f"{nome}.csr", "-subj", f"/CN={san}"):
            return
        assinatura = ("-signkey", f"{nome}.key") if autoassinado else \
            ("-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial")
        if rodar("x509", "-req", "-in", f"{nome}.csr", *assinatura, "-out", f"{nome}.pem", *datas,
                 "-extfile", f"{nome}.ext"):
            gerados.add(nome)

    folha("servidor", HOST, ("-days", "3650"))
    folha("outro_nome", "outro.exemplo.com", ("-days", "3650"))
    folha("vencido", HOST, ("-not_before", "20240101000000Z", "-not_after", "20250101000000Z"))  # OpenSSL >= 3.4
    folha("autoassinado", HOST, ("-days", "3650"), autoassinado=True)
    return gerados
