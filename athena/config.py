"""Carrega config/athena.toml num objeto tipado."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    modelo: str
    host: str
    num_ctx: int
    keep_alive: str
    pensar: bool
    amostragem: dict
    orcamento_historico: int
    pasta_dados: Path
    arquivo_persona: Path
    arquivo_perfil: Path
    nome_usuario: str
    temas_vigiados: list[str] = field(default_factory=list)
    ferramentas_ativas: bool = True
    porta_servidor: int = 8765
    sessao_minutos: int = 30
    diario_v1: bool = False  # P-5: diário legado desligado até a persistência segura (F01.2)
    # F03.1 (experimental): captura explícita no armazém canônico. Desligada por padrão; só dados sintéticos.
    memoria_captura: bool = False
    memoria_recuperacao: bool = False   # F03.2 (experimental): até 2 fatos anotados no [contexto]
    canal_memoria: str = "terminal"
    # F07/F-ADR-010 (experimental, padrão desligado; só dados sintéticos): tarefas explícitas e autoconhecimento
    ariadne: bool = False
    autoconhecimento: bool = False
    competencias: bool = False   # F09.2 (experimental): diretiva de competência no [contexto]
    personalidade: str = "base"  # F02 (laboratório): "v03" (v03b), "v04b" (honestidade/contexto), "v04" (+expressividade)
    # Piloto de pesquisa F02 (laboratório). Sem `capacidades` na config (None), vale a fundação:
    # todas as ferramentas registradas, destino escolhido pelo .env, enriquecimento ligado.
    capacidades: frozenset[str] | None = None
    rede_real: bool = False
    busca_destinos: frozenset[str] = frozenset({"duckduckgo"})
    busca_enriquecimento: bool = False
    busca_max_operacoes: int = 4
    busca_referencias: bool = True

    def politica_turno(self):
        """PoliticaTurno do piloto, ou None (fundação). Só a busca textual tem efeito externo
        liberável aqui; ler_pagina/enriquecimento exigem http+dns e ficam de fora no 1º recorte."""
        if self.capacidades is None:
            return None
        from .privacidade import PoliticaTurno
        from .rede import DESTINOS_HTTPS
        efeitos, hosts = set(), set()
        if "buscar_web" in self.capacidades:
            # transporte restrito: a resolução do host fixo (dns) e a requisição (busca) são efeitos reais
            efeitos |= {"busca", "dns"}
            hosts = {DESTINOS_HTTPS[d][0] for d in self.busca_destinos if d in DESTINOS_HTTPS}
        if self.busca_enriquecimento or "ler_pagina" in self.capacidades:
            efeitos |= {"http", "dns"}
        return PoliticaTurno(capacidades=frozenset(self.capacidades), efeitos=frozenset(efeitos),
                             destinos=frozenset(self.busca_destinos), hosts_dns=frozenset(hosts),
                             max_operacoes=self.busca_max_operacoes,
                             rede_real=self.rede_real, referencias=self.busca_referencias)

    @property
    def opcoes_ollama(self) -> dict:
        """Opções enviadas em TODA chamada. Precisam ser idênticas entre chamadas,
        senão o Ollama recarrega o modelo e perde o cache do prompt."""
        return {**self.amostragem, "num_ctx": self.num_ctx}


# Só o que a Athena usa. O .env também guarda chaves de outras ferramentas
# (ex.: BOB_API_KEY, do auditor), e a Athena não precisa recebê-las.
CHAVES_DA_ATHENA = frozenset({"TAVILY_API_KEY", "ATHENA_TOKEN"})


def carregar_env(caminho: Path, permitidas: frozenset[str] = CHAVES_DA_ATHENA) -> None:
    """Lê KEY=VALOR do .env pro ambiente, sem sobrescrever o que já existe e só
    para as chaves permitidas. O .env guarda segredos e fica fora do git."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        if chave.strip() in permitidas:
            os.environ.setdefault(chave.strip(), _valor_env(valor))


def _valor_env(valor: str) -> str:
    """'"tvly-x" # comentário' → 'tvly-x'. Entre aspas vale o que está dentro;
    sem aspas, ' #' começa um comentário."""
    valor = valor.strip()
    if valor[:1] in ("'", '"'):
        fim = valor.find(valor[0], 1)
        return valor[1:fim] if fim != -1 else valor[1:]
    return valor.split(" #", 1)[0].strip()


def carregar(caminho: Path | None = None) -> Config:
    carregar_env(RAIZ / ".env")
    caminho = caminho or RAIZ / "config" / "athena.toml"
    with open(caminho, "rb") as f:
        d = tomllib.load(f)

    perfil = RAIZ / d["persona"]["perfil_usuario"]
    if not perfil.exists():
        perfil = RAIZ / "config" / "perfil.exemplo.md"

    return Config(
        modelo=d["modelo"]["nome"],
        host=d["modelo"]["host"],
        num_ctx=int(d["modelo"]["num_ctx"]),
        keep_alive=str(d["modelo"]["keep_alive"]),
        pensar=bool(d["modelo"].get("pensar", False)),
        amostragem=dict(d.get("amostragem", {})),
        orcamento_historico=int(d["memoria"]["orcamento_historico_tokens"]),
        pasta_dados=RAIZ / d["memoria"]["pasta_dados"],
        arquivo_persona=RAIZ / d["persona"]["arquivo"],
        arquivo_perfil=perfil,
        nome_usuario=d["persona"].get("nome_usuario", "você"),
        temas_vigiados=[t.lower() for t in d["persona"].get("temas_vigiados", [])],
        ferramentas_ativas=bool(d.get("ferramentas", {}).get("ativas", True)),
        porta_servidor=int(d.get("servidor", {}).get("porta", 8765)),
        sessao_minutos=int(d.get("servidor", {}).get("sessao_minutos", 30)),
        diario_v1=d["memoria"].get("diario_v1", False) is True,
        memoria_captura=d["memoria"].get("captura", False) is True,  # só true explícito liga
        # F03.2: contrato "entrega = despacho" ratificado pelo Gegê (04/12/2026, F-ADR-006). Só `true`
        # explícito liga; o padrão continua desligado e só há dados sintéticos até a homologação da memória.
        memoria_recuperacao=d["memoria"].get("recuperacao", False) is True,
        personalidade=(p if (p := d["persona"].get("personalidade")) in ("v03", "v04b", "v04", "v042") else "base"),
        # F07: só `true` explícito liga; as tarefas moram no MESMO armazém da memória (exige a pasta de dados)
        ariadne=(d.get("ariadne") or {}).get("ativa", False) is True if isinstance(d.get("ariadne"), dict) else False,
        autoconhecimento=(d.get("autoconhecimento") or {}).get("ativo", False) is True
        if isinstance(d.get("autoconhecimento"), dict) else False,
        competencias=(d.get("competencias") or {}).get("ativas", False) is True
        if isinstance(d.get("competencias"), dict) else False,
        **_piloto_de_busca(d.get("ferramentas", {})),
    )


_CAPACIDADES_DO_PILOTO = frozenset({"buscar_web"})  # 1º recorte: ler_pagina e status_do_pc não entram


def _piloto_de_busca(fer: dict) -> dict:
    """[ferramentas] capacidades / rede_real e [ferramentas.busca]. Valor estranho fecha (lista vazia,
    rede real desligada), nunca abre. Capacidade fora do 1º recorte é descartada."""
    if "capacidades" not in fer:
        return {}
    caps = fer.get("capacidades")
    caps = frozenset(c for c in caps if isinstance(c, str)) & _CAPACIDADES_DO_PILOTO if isinstance(caps, list) else frozenset()
    busca = fer.get("busca") if isinstance(fer.get("busca"), dict) else {}
    destinos = busca.get("destinos", ["duckduckgo"])
    destinos = frozenset(x for x in destinos if x == "duckduckgo") if isinstance(destinos, list) else frozenset()
    teto = busca.get("max_operacoes_por_turno", 4)
    return {
        "capacidades": caps,
        "rede_real": fer.get("rede_real") is True,
        "busca_destinos": destinos,
        "busca_enriquecimento": False,  # 1º recorte: desligado mesmo se a config pedir
        "busca_max_operacoes": teto if isinstance(teto, int) and not isinstance(teto, bool) and 1 <= teto <= 8 else 1,
        "busca_referencias": busca.get("referencias", True) is not False,
    }
