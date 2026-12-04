"""Plugin pytest: bloqueia qualquer conexão de rede fora do loopback e conta as tentativas."""
import ipaddress
import socket

TENTATIVAS = []
_orig_connect, _orig_connect_ex = socket.socket.connect, socket.socket.connect_ex
_orig_getaddrinfo, _orig_create = socket.getaddrinfo, socket.create_connection


def _local(host) -> bool:
    if host in ("localhost", "", None):
        return True
    try:
        return ipaddress.ip_address(str(host).split("%")[0]).is_loopback
    except ValueError:
        return False


def _barrar(host):
    if not _local(host):
        TENTATIVAS.append(str(host))
        raise OSError(f"rede externa bloqueada no teste: {host}")


def _connect(self, addr):
    if isinstance(addr, tuple):
        _barrar(addr[0])
    return _orig_connect(self, addr)


def _connect_ex(self, addr):
    if isinstance(addr, tuple):
        _barrar(addr[0])
    return _orig_connect_ex(self, addr)


def _getaddrinfo(host, *a, **k):
    _barrar(host)
    return _orig_getaddrinfo(host, *a, **k)


def _create(addr, *a, **k):
    _barrar(addr[0])
    return _orig_create(addr, *a, **k)


socket.socket.connect, socket.socket.connect_ex = _connect, _connect_ex
socket.getaddrinfo, socket.create_connection = _getaddrinfo, _create


def pytest_terminal_summary(terminalreporter):
    terminalreporter.write_line(f"[isolamento] tentativas de rede externa: {len(TENTATIVAS)} {sorted(set(TENTATIVAS))[:5]}")
