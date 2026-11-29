"""
Resultado tipado de operação e verificação de desfecho (F01.1, mínimo).

Self-Awareness operacional aqui é só isto: o que o EXECUTOR confirmou, com
estados distintos. Não é consciência, não é um segundo modelo.

- NAO_TENTADO: nem chegou a ser tentado (ferramentas desligadas, limite...).
- RECUSADO: a política barrou antes do efeito.
- INDISPONIVEL: a capacidade não existe ou está desligada.
- FALHOU: tentou e não deu (erro, vazio).
- PENDENTE: começou e não terminou (reservado; nenhuma ferramenta atual é assíncrona).
- CONFIRMADO: o executor devolveu resultado.

`verificar_afirmacoes` compara o que a resposta AFIRMA ter feito
("pesquisei", "li a página", "conferi o PC") com o que foi confirmado, por
operação (busca não comprova leitura). `RetencaoDaRodada` aplica isso ANTES de
exibir: retém a rodada inteira, sanitiza, verifica e só então entrega.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Callable, Iterable

from . import lexico


class Desfecho(StrEnum):
    NAO_TENTADO = "nao_tentado"
    RECUSADO = "recusado"
    INDISPONIVEL = "indisponivel"
    FALHOU = "falhou"
    PENDENTE = "pendente"
    CONFIRMADO = "confirmado"


OBS_DESFECHO = {
    Desfecho.NAO_TENTADO: "a operação não foi tentada: não diga que fez",
    Desfecho.RECUSADO: ("a operação foi recusada pela política (proteção de dados ou destino não permitido) e NÃO "
                        "foi executada: não diga que fez; explique o motivo sem repetir o dado"),
    Desfecho.INDISPONIVEL: "essa ferramenta não está disponível agora e não foi usada: não diga que usou",
    Desfecho.FALHOU: "a operação falhou: não diga que deu certo e não invente o resultado",
    Desfecho.PENDENTE: "a operação ainda não terminou: não diga que concluiu",
}

# Que evidência cada categoria de afirmação exige (as evidências vêm de ferramentas.interpretar).
# "li a página" exige leitura de fato; busca com só título e trecho não basta.
EXIGE = {"busca": {"busca"}, "leitura": {"leitura"}, "web": {"busca", "leitura"}, "pc": {"pc"},
         "escrita": {"gravacao"}}  # F03.1: "anotei" só com gravação confirmada pelo armazém
DESCRICAO_CATEGORIA = {"busca": "pesquisa", "leitura": "leitura de página", "web": "pesquisa na internet",
                       "pc": "leitura do PC", "escrita": "anotação ou gravação", "qualquer": "verificação"}


@dataclass(frozen=True)
class Resultado:
    ferramenta: str
    desfecho: Desfecho
    dados: dict = field(default_factory=dict, repr=False)
    motivo: str = ""   # rótulo estável, nunca valor
    evidencias: frozenset[str] = frozenset()  # o que este resultado confirmado comprova
    efeitos: tuple[dict, ...] = ()            # efeitos externos admitidos (diário da operação)
    reaproveitado: bool = False               # veio do cache do turno: nenhum efeito externo novo

    @property
    def confirmado(self) -> bool:
        return self.desfecho == Desfecho.CONFIRMADO

    def para_modelo(self) -> str:
        corpo = {"desfecho": self.desfecho.value, **self.dados}
        if not self.confirmado:
            corpo.setdefault("obs", OBS_DESFECHO[self.desfecho])
        return json.dumps(corpo, ensure_ascii=False, default=str)

    def evento(self) -> dict:
        """Só metadados seguros (para interface e log)."""
        evento = {"nome": self.ferramenta, "desfecho": self.desfecho.value, "motivo": self.motivo}
        if self.reaproveitado:
            evento.update(reaproveitado=True, efeitos={}, requisicoes_feitas=0)
            return evento
        if self.efeitos:  # o que de fato saiu, contado na admissão (sem destino nem argumento)
            evento["efeitos"] = {t: sum(1 for e in self.efeitos if e["tipo"] == t)
                                 for t in sorted({e["tipo"] for e in self.efeitos})}
            evento["requisicoes_feitas"] = sum(1 for e in self.efeitos if e["tipo"] == "http")
        return evento


def verificar_afirmacoes(resposta: str, resultados: Iterable[Resultado]) -> tuple[str, ...]:
    """Categorias ('web', 'pc', 'qualquer') que a resposta afirma sem confirmação.
    Sem vocabulário disponível, não há como verificar: devolve vazio (não inventa)."""
    # Recurso versionado ou, se ele falhar, o piso mínimo de verificação: a conferência não some.
    analise = lexico.analisar(resposta or "", lexico.recursos_de_verificacao())
    if not analise.disponivel or not analise.completa:
        raise ValueError("verificação indisponível")  # quem entrega cai na mensagem segura
    confirmados = [r for r in resultados if r.confirmado]
    provas = set().union(*(r.evidencias for r in confirmados)) if confirmados else set()
    faltando = set()
    for e in analise.de(lexico.TipoEvidencia.AFIRMACAO_EXECUCAO):
        if e.categoria == "qualquer":
            if not confirmados:
                faltando.add(e.categoria)
        elif not (EXIGE.get(e.categoria, {e.categoria}) & provas):
            faltando.add(e.categoria)
    return tuple(sorted(faltando))


_FIM_DE_FRASE = re.compile(r"(?<=[.!?…])[\"')\]]*\s+|\n")
MENSAGEM_SEGURA = "[Não consegui conferir esta parte da resposta com segurança, então ela não foi exibida.]"


class RetencaoDaRodada:
    """Fronteira de exibição (F01.1 r3, conservadora): nada do texto do modelo sai durante a
    rodada. No fim dela: (1) junta o texto inteiro; (2) sanitiza o conjunto com o registro de
    proteção (segredo entre frases, CPF partido em pedaços, senha composta); (3) confere as
    alegações operacionais frase a frase contra os resultados reais ATÉ ESTE PONTO; (4) entrega
    só o aprovado. Falha em (2) ou (3) entrega MENSAGEM_SEGURA, nunca o texto cru. Se a rodada
    for interrompida, nada do que foi retido é entregue. Custo aceito: a primeira palavra só
    aparece quando a rodada termina (sem streaming incremental nesta fase)."""

    def __init__(self, resultados: list[Resultado], sanitizar: Callable[[str], str]):
        self._resultados, self._sanitizar = resultados, sanitizar
        self._partes: list[str] = []
        self.retidas: list[str] = []   # categorias retidas (nunca o texto)
        self.falhou = False
        self.exibido = ""

    def receber(self, pedaco: str) -> None:
        self._partes.append(pedaco if isinstance(pedaco, str) else "")

    def liberar(self) -> str:
        texto, self._partes = "".join(self._partes), []
        if not texto:
            return ""
        try:
            limpo = self._sanitizar(texto)
            inicio, aprovadas = 0, []
            for m in [*_FIM_DE_FRASE.finditer(limpo), None]:
                fim = m.end() if m else len(limpo)
                frase = limpo[inicio:fim]
                inicio = fim
                if not frase:
                    continue
                if faltando := verificar_afirmacoes(frase, self._resultados):
                    self.retidas.extend(faltando)
                else:
                    aprovadas.append(frase)
            saida = "".join(aprovadas)
        except Exception:  # noqa: BLE001 — sanitização ou verificação falhou: só a mensagem segura
            self.falhou = True
            saida = MENSAGEM_SEGURA
        self.exibido = saida
        return saida
