"""
F04.0 — projeção de PRESENÇA (experimental): transforma as mensagens do canal (os `Evento`s do núcleo no
formato do WebSocket, mais os sinais de ciclo do serviço) num `Quadro` imutável que qualquer cliente
(HUD, terminal, voz futura) pode desenhar. Desenho escolhido em F-ADR-007 (propostas Claude × Codex):

- Dois eixos: SESSÃO (desconhecida, pronta, ocupada, indisponivel) e FASE do turno (ociosa, enviando,
  processando, refletindo, respondendo). "Escuta" NÃO é estado daqui: é o campo de texto focado, estado
  local do cliente (não há microfone).
- Só EVIDÊNCIA vira estado: ferramenta anunciada não é efeito; operação de memória só "feita" com desfecho
  confirmado; queda sem `fim` = conclusão desconhecida; reflexão é um pulso que cede ao próximo evento.
- Escopo por turno: evento com `turno` diferente do atual é ignorado (atrasado); `seq` repetido também.
- O quadro NUNCA carrega texto da conversa, valores da memória nem argumentos de ferramenta; expressões
  e animações são do cliente (o contrato não tem nomes de pose).
Não chama o modelo, não abre rede, não lê dispositivos.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace

SESSOES = ("desconhecida", "pronta", "ocupada", "indisponivel")
FASES = ("ociosa", "enviando", "processando", "refletindo", "respondendo")
OPERACOES_MEMORIA = ("capturar", "esquecer", "corrigir", "consultar")
FALAS = ("ociosa", "sintetizando", "falando", "mudo")                     # estados da voz (athena/voz.py)
DESFECHOS_FALA = ("", "concluida", "cancelada", "falhou", "recusada")
_CAMPOS_FONTE = ("ref", "titulo", "site", "url", "publicada_em", "consultado_em", "origem")


@dataclass(frozen=True)
class OperacaoMemoria:
    operacao: str      # capturar | esquecer | corrigir | consultar | "" (desconhecida: sem `operacao` no evento)
    desfecho: str      # confirmado | recusado | falhou | indisponivel | pendente
    motivo: str = ""

    @property
    def efetivada(self) -> bool:
        """Só desfecho confirmado e sem ressalva conta como feito ("já existia" e consulta não gravam nada)."""
        return self.desfecho == "confirmado" and self.motivo != "ja_existia" and self.operacao in (
            "capturar", "esquecer", "corrigir")


@dataclass(frozen=True)
class ResultadoFerramenta:
    nome: str
    desfecho: str
    motivo: str = ""


@dataclass(frozen=True)
class Quadro:
    sessao: str = "desconhecida"
    fase: str = "ociosa"
    turno: str = ""
    conclusao: str = ""            # "" (em curso/sem turno) | concluido | falhou | desconhecida
    refletindo: bool = False       # pulso: só até o próximo evento de atividade
    ferramentas_anunciadas: tuple[str, ...] = ()           # pedido do modelo, NÃO efeito
    ferramentas: tuple[ResultadoFerramenta, ...] = ()       # desfechos reais
    memoria: tuple[OperacaoMemoria, ...] = ()
    fontes: tuple[dict, ...] = ()
    avisos: tuple[str, ...] = ()
    capacidades: dict = field(default_factory=dict)        # vazio = desconhecidas
    erro: str = ""                                          # escopo do erro: sessao | turno | ""
    recusa: str = ""                                        # "ocupada": o último envio foi recusado (Codex F04.1)
    # F05 (F-ADR-008): estado REAL da voz, de sessão (a fala continua depois do `fim`). "" = sem voz.
    fala: str = ""                                          # "" | ociosa | sintetizando | falando | mudo
    fala_desfecho: str = ""                                 # "" | concluida | cancelada | falhou | recusada
    fala_motivo: str = ""                                   # código fixo (falha_sintese, limite_excedido, ...)

    @property
    def sem_desfecho(self) -> tuple[str, ...]:
        """Ferramentas anunciadas pelo modelo sem desfecho correspondente (correlação por nome, multiconjunto)."""
        restantes = [f.nome for f in self.ferramentas]
        saida = []
        for nome in self.ferramentas_anunciadas:
            if nome in restantes:
                restantes.remove(nome)
            else:
                saida.append(nome)
        return tuple(saida)

    def para_json(self) -> dict:
        d = asdict(self)
        d["sem_desfecho"] = list(self.sem_desfecho)
        d["memoria"] = [dict(asdict(m), efetivada=m.efetivada) for m in self.memoria]
        d["fontes"] = [dict(f) for f in self.fontes]
        return d


def capacidades_de(cfg) -> dict:
    """Retrato do que está CONFIGURADO (não é autorização nem atividade observada)."""
    busca = "desligada"
    if getattr(cfg, "ferramentas_ativas", False) and (getattr(cfg, "capacidades", None) is None
                                                      or "buscar_web" in cfg.capacidades):
        busca = "rede_real" if getattr(cfg, "rede_real", False) else "laboratorio"
    return {"busca": busca, "memoria_captura": bool(getattr(cfg, "memoria_captura", False)),
            "memoria_recuperacao": bool(getattr(cfg, "memoria_recuperacao", False)),
            "microfone": False, "tela": False}


def _escopo(msg: dict) -> str:
    """Escopo do erro: no dado (dict) ou no envelope (o servidor mantém o dado em texto para clientes antigos)."""
    dado = msg.get("dado")
    return str((dado.get("escopo") if isinstance(dado, dict) else None) or msg.get("escopo") or "turno")


class Projecao:
    """Redutor determinístico: `aplicar(msg) -> Quadro`. Mesma sequência → mesmos quadros."""

    def __init__(self) -> None:
        self.quadro = Quadro()
        self._ultimo_seq: dict[str, int] = {}
        self._turnos_vistos: set[str] = set()
        self._revisao_voz = -1
        self._instancia_voz = ""
        self._instancias_velhas: set[str] = set()
        self._sessao_id = ""          # id da sessão anunciado no `inicio` (o quadro só guarda o status)

    def _voz(self, q: Quadro, dado: dict) -> Quadro:
        """Estado da voz (de SESSÃO: vale fora da fase do turno). Revisão monotônica por instância da voz;
        ignorado com a sessão indisponível, de outra sessão ou de outro turno; atividade (sintetizando/falando)
        exige o turno atual (revisão Codex F05)."""
        rev, estado = dado.get("revisao"), dado.get("estado")
        if not isinstance(rev, int) or isinstance(rev, bool) or estado not in FALAS or q.sessao == "indisponivel":
            return q
        instancia = dado.get("instancia") if isinstance(dado.get("instancia"), str) else ""
        if instancia in self._instancias_velhas:
            return q                                                    # instância substituída: atrasada
        # Argos ARG-12: sessão e turno são conferidos ANTES de trocar a instância ativa. Antes, um evento de outro
        # turno (descartado logo depois) já aposentava a instância certa, e a atualização legítima seguinte se perdia.
        turno, sessao = dado.get("turno") or "", dado.get("sessao") or ""
        if (turno and turno != q.turno) or (sessao and self._sessao_id and sessao != self._sessao_id):
            return q
        if estado in ("sintetizando", "falando") and not (turno and turno == q.turno):
            return q
        if instancia != self._instancia_voz:
            if self._instancia_voz:
                self._instancias_velhas.add(self._instancia_voz)
            self._instancia_voz, self._revisao_voz = instancia, -1      # outra instância: revisões recomeçam
        if rev <= self._revisao_voz:
            return q
        self._revisao_voz = rev
        desfecho = dado.get("desfecho") if dado.get("desfecho") in DESFECHOS_FALA else ""
        motivo = dado.get("motivo") if isinstance(dado.get("motivo"), str) else ""
        return replace(q, fala=estado, fala_desfecho=desfecho, fala_motivo=motivo[:40])

    def _fora_do_turno(self, msg: dict) -> bool:
        turno = msg.get("turno")
        if turno is not None and turno != self.quadro.turno:
            return True                                  # evento atrasado de outro turno
        seq = msg.get("seq")
        if isinstance(seq, int):
            chave = self.quadro.turno
            if seq <= self._ultimo_seq.get(chave, -1):
                return True                              # duplicado ou fora de ordem
            self._ultimo_seq[chave] = seq
        return False

    def aplicar(self, msg: dict) -> Quadro:
        q, tipo, dado = self.quadro, msg.get("tipo"), msg.get("dado")
        if tipo == "voz" and isinstance(dado, dict):
            q = self._voz(q, dado)
        elif tipo == "capacidades" and isinstance(dado, dict):
            q = replace(q, capacidades={k: v for k, v in dado.items() if isinstance(k, str)})
        elif tipo == "pronta":
            ocupada = isinstance(dado, dict) and bool(dado.get("ocupada"))
            q = replace(q, sessao="ocupada" if ocupada else "pronta", erro="", recusa=q.recusa if ocupada else "")
        elif tipo == "enviando":                         # o cliente enviou; o serviço ainda não aceitou
            if q.sessao == "pronta" and q.fase in ("ociosa",):
                q = replace(q, fase="enviando")
        elif tipo == "ocupada":                          # recusa temporária DESTA solicitação; o turno atual segue
            q = replace(q, fase="ociosa" if q.fase == "enviando" else q.fase, recusa="ocupada")
        elif tipo == "inicio":
            turno = str((dado or {}).get("turno", "")) if isinstance(dado, dict) else ""
            em_turno = q.fase in ("processando", "refletindo", "respondendo")
            # Revisão Codex: início com outro turno em curso ou repetido (mesmo id) não substitui o quadro.
            if not em_turno and not (turno and turno in self._turnos_vistos):   # id já visto: atrasado/repetido
                if turno:
                    self._turnos_vistos.add(turno)
                self._sessao_id = str(dado.get("sessao") or "") if isinstance(dado, dict) else ""
                # a voz é de sessão: mudo continua mudo; o resto recomeça ociosa (o turno novo invalida a fala velha)
                q = Quadro(sessao="pronta", fase="processando", turno=turno, capacidades=q.capacidades,
                           fala="" if not q.fala else ("mudo" if q.fala == "mudo" else "ociosa"))
        elif tipo == "desconexao" or (tipo == "erro" and _escopo(msg) == "sessao"):
            q = self._encerrar(q, tipo, {"escopo": _escopo(msg)})          # da SESSÃO: vale sempre
        elif tipo in ("fim", "erro"):
            # do TURNO: só se for do turno atual, em ordem (fim/erro atrasado ou repetido é ignorado)
            if q.fase in ("processando", "refletindo", "respondendo") and not self._fora_do_turno(msg):
                q = self._encerrar(q, tipo, {"escopo": _escopo(msg)} if tipo == "erro" else dado)
        elif q.fase in ("processando", "refletindo", "respondendo") and not self._fora_do_turno(msg):
            q = self._no_turno(q, tipo, dado)
        self.quadro = q
        return q

    @staticmethod
    def _encerrar(q: Quadro, tipo: str, dado) -> Quadro:
        em_turno = q.fase in ("processando", "refletindo", "respondendo")
        if tipo == "fim":
            resultado = dado.get("resultado") if isinstance(dado, dict) else None
            conclusao = resultado if resultado in ("concluido", "falhou", "cancelado") else "concluido"
            return replace(q, fase="ociosa", refletindo=False, conclusao=conclusao if em_turno else q.conclusao)
        if tipo == "erro":
            escopo = dado.get("escopo") if isinstance(dado, dict) else None
            if escopo == "sessao":
                return replace(q, sessao="indisponivel", fase="ociosa", refletindo=False, erro="sessao",
                               conclusao="desconhecida" if em_turno else q.conclusao)
            return replace(q, fase="ociosa", refletindo=False, erro="turno",
                           conclusao="falhou" if em_turno else q.conclusao)
        # desconexao: o que já chegou fica; o desfecho do turno passa a ser desconhecido; capacidades também
        return replace(q, sessao="indisponivel", fase="ociosa", refletindo=False, erro="sessao", capacidades={},
                       conclusao="desconhecida" if em_turno else q.conclusao, fala="", fala_desfecho="", fala_motivo="")

    @staticmethod
    def _no_turno(q: Quadro, tipo: str, dado) -> Quadro:
        if tipo == "pensamento":
            return replace(q, refletindo=q.fase != "respondendo", fase="refletindo" if q.fase != "respondendo" else q.fase)
        if tipo == "texto":                              # conteúdo NÃO entra no quadro
            return replace(q, fase="respondendo", refletindo=False)
        if tipo in ("ferramenta", "desfecho", "fontes", "aviso") and q.fase == "refletindo":
            q = replace(q, fase="processando", refletindo=False)   # o pulso cede a qualquer atividade (Codex)
        if tipo == "ferramenta" and isinstance(dado, dict) and isinstance(dado.get("nome"), str):
            return replace(q, refletindo=False, ferramentas_anunciadas=q.ferramentas_anunciadas + (dado["nome"],))
        if tipo == "desfecho" and isinstance(dado, dict):
            nome, desfecho, motivo = (str(dado.get(k) or "") for k in ("nome", "desfecho", "motivo"))
            if nome == "memoria":
                op = dado.get("operacao") if dado.get("operacao") in OPERACOES_MEMORIA else ""
                return replace(q, refletindo=False, memoria=q.memoria + (OperacaoMemoria(op, desfecho, motivo),))
            return replace(q, refletindo=False, ferramentas=q.ferramentas + (ResultadoFerramenta(nome, desfecho, motivo),))
        if tipo == "fontes" and isinstance(dado, list):
            refs, novas = {f.get("ref") for f in q.fontes}, []
            for f in dado:
                if (isinstance(f, dict) and f.get("ref") not in refs and isinstance(f.get("url"), str)
                        and (f["url"] == "" or f["url"].startswith(("https://", "http://")))):
                    refs.add(f.get("ref"))
                    novas.append({k: f.get(k) for k in _CAMPOS_FONTE if k in f} | {"pagina_aberta": False})
            return replace(q, fontes=q.fontes + tuple(novas))
        if tipo == "aviso" and isinstance(dado, str):
            return replace(q, avisos=q.avisos + (dado[:300],))
        return q                                          # tipo desconhecido: ignorado (contrato aditivo)
