"""Valores SINTÉTICOS para os testes da F01.1. Documentos são gerados pelo algoritmo
dos dígitos verificadores a partir de bases inventadas; nenhum valor é de pessoa real."""
from athena.privacidade import RegistroPrivacidade


def cpf(base9: str) -> str:
    d = [int(c) for c in base9]
    for n in (9, 10):
        soma = sum(d[i] * (n + 1 - i) for i in range(n))
        d.append((soma * 10) % 11 % 10)
    s = "".join(map(str, d))
    return f"{s[:3]}.{s[3:6]}.{s[6:9]}-{s[9:]}"


def titulo(base8: str, uf: str = "20") -> str:
    def ajustar(resto):
        return 0 if resto == 10 else (1 if resto == 0 and uf in ("01", "02") else resto)
    dv1 = ajustar(sum(int(base8[i]) * (i + 2) for i in range(8)) % 11)
    dv2 = ajustar((int(uf[0]) * 7 + int(uf[1]) * 8 + dv1 * 9) % 11)
    return f"{base8}{uf}{dv1}{dv2}"


CPF = cpf("529982247")                 # formatado: 529.982.247-25
CPF_CRU = CPF.replace(".", "").replace("-", "")
TITULO = titulo("10234567")
SENHA = "Hx9-kq2-ZZ1"
CHAVE_API = "tvly-FALSA0123456789abcdef"
CARTAO = "4111 1111 1111 1111"          # número de teste público (Luhn válido)
TELEFONE = "(61) 99876-5432"
EMAIL = "fulano.teste@exemplo.com"

PERFIL = (
    "## Perfil do usuário\n"
    "- Nome: Fulano Silva Souza; prefere ser chamado de Fulaninho.\n"
    "- Apelidos: Fufu\n"
    "- Bairro: Vila de Esperança\n"
    "- Endereço: Rua Modelo, 123\n"
    f"- Telefone: {TELEFONE}\n"
    f"- E-mail: {EMAIL}\n"
    "- Cidade: Cidade Teste, UF\n"
)


def registro() -> RegistroPrivacidade:
    return RegistroPrivacidade.do_perfil(PERFIL, "Gegê", segredos=[CHAVE_API])
