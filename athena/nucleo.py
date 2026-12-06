"""
Núcleo da Athena: junta cérebro, estado emocional, memória e ferramentas.

A interface (terminal hoje; voz e HUD depois) só consome os Eventos que
`responder()` emite. Nada de print aqui dentro — é isso que permite plugar
voz e HUD na Etapa 4/5 sem mexer no núcleo.
"""
from __future__ import annotations

import dataclasses
import os
import re
import threading
from datetime import datetime
from typing import Iterator

from . import ariadne, autoconhecimento, competencias
from . import ferramentas as fer
from . import privacidade
from .cerebro import Cerebro, Evento
from .config import CHAVES_DA_ATHENA, Config
from .estado import VERSOES_EXPRESSIVAS, VERSOES_V04, MotorEmocional, avaliar_contexto, eh_despedida
from .memoria import Diario, MemoriaCurta
from .resultado import DESCRICAO_CATEGORIA, Desfecho, FontesDoTurno, Resultado, RetencaoDaRodada
from .prompt import (analisar_repeticao, aviso_regras, avisos_de_capacidade, avisos_v04, bloco_contexto, dado_volatil,
                     define_regra, exige_pergunta, fechamentos_repetidos, intencoes_repetidas, montar_system,
                     pede_atualidade, revoga_regras,
                     pede_data, precisa_de_lugar, pergunta_de_seguimento, pergunta_sobre_ela, tipo_de_busca)

MAX_RODADAS_FERRAMENTA = 5  # ex.: buscar → ler página → buscar de novo → ler → responder
SINAIS_DO_RECEPTOR = frozenset({"pensamento", "texto", "ferramentas", "metricas"})  # F03.2: ver F-ADR-006
TURNOS_DA_ANCORA = 2  # "Quando?" só reaproveita o assunto de uma busca de até 2 turnos atrás

AVISO_BUSCA = (
    "já foi feita uma busca na web com a pergunta dele (resultados abaixo). Responda só com o que "
    "os resultados dizem. 'publicada' é quando a notícia saiu; a data do fato está no texto, contada "
    "a partir da publicação. Nunca repita o 'ontem'/'hoje' escrito na notícia. "
    "'Último' é o mais recente até hoje. "
    "Resultado sem data pode ser página antiga: se usar um, diga de quando é a informação. "
    "Se os resultados não trazem o dado que ele pediu (uma data, um valor), diga que não achou isso; "
    "não deduza nem chute."
)
# Decisão 008: o aviso acima era montado ANTES da busca e afirmava que havia resultados
# mesmo quando ela falhava. Agora o aviso depende do que a busca devolveu.
AVISO_BUSCA_FALHOU = (
    "a primeira busca na web não trouxe resultado. Se você buscar de novo e achar, use só o que achar; "
    "se não, diga que não conseguiu achar. Não invente valores, datas nem fatos, e não diga que viu ou "
    "conferiu nada que não veio."
)
# F01.1: desfecho tipado. Recusa da política não é "não achei" nem "achei".
AVISO_BUSCA_RECUSADA = (
    "a busca automática NÃO foi feita: a proteção de dados barrou (a pergunta só tinha dado protegido, ou a "
    "proteção não pôde ser verificada agora). Não diga que pesquisou; responda com o que sabe, deixando claro "
    "que não conferiu, ou explique que não pode mandar esse dado pra internet."
)
AVISO_SEM_INTERNET = (
    "a internet está desligada nesta sessão: você não consegue pesquisar agora. Não diga que pesquisou nem "
    "invente valores atuais; se o dado muda, diga que não tem como conferir."
)
# Piloto F02: pesquisa existe na config, mas o modo offline (ou o ambiente) impediu a busca. Nada saiu.
AVISO_BUSCA_INDISPONIVEL = (
    "a pesquisa não está disponível agora (modo offline) e nada foi enviado. Não diga que pesquisou; responda "
    "com o que sabe, deixando claro que não conferiu; se o dado muda, diga que não tem como conferir."
)
AVISO_CAPACIDADES_PILOTO = (
    "capacidades desta sessão: pesquisa na web só por busca (títulos e trechos curtos; você não abre nem lê páginas), "
    "sem outras ferramentas, sem acesso a arquivos e sem memória entre conversas. Só diga que pesquisou quando houver "
    "resultado de busca neste turno."
)
AVISO_SEGUIMENTO = "ele está perguntando sobre o mesmo assunto da busca anterior."
AVISO_VOLATIL = (
    "é um dado que muda (cotação, placar): diga de onde é (o site) e de quando é o valor (horário ou data "
    "que a fonte informa; se ela não informar, diga isso) e, em cotação, a modalidade (comercial, turismo) "
    "só se a fonte disser."
)


# F03.1 (r2) — turno de captura respondido pelo NÚCLEO a partir do Resultado do armazém, sem o modelo:
# a resposta nunca afirma mais do que aconteceu e não ecoa o fato.
RESPOSTA_GRAVADA = "Anotado."
RESPOSTA_JA_EXISTIA = "Isso já estava anotado; não gravei de novo."
RESPOSTA_RECUSADA = "Não anotei: {motivo}."
RESPOSTA_FALHOU = "Tentei anotar, mas a gravação falhou; nada foi guardado."
RESPOSTA_INDETERMINADA = "Tentei anotar, mas não consegui confirmar se ficou gravado."
RESPOSTA_DESLIGADA = "Não anotei: a memória está desligada nesta configuração."
# F03.3 — esquecer/corrigir pela conversa: também respondido pelo núcleo a partir do Resultado.
RESPOSTA_ESQUECIDO = "Esqueci essa anotação."
RESPOSTA_ESQUECIDO_PENDENTE = "Esqueci essa anotação. A limpeza física do arquivo ainda está pendente."
RESPOSTA_NAO_ACHEI = "Não achei uma anotação exatamente assim; nada foi alterado."
RESPOSTA_CORRIGIDO = "Corrigido."
RESPOSTA_MANUTENCAO_RECUSADA = "Não mexi na memória: {motivo}."
RESPOSTA_MANUTENCAO_FALHOU = "Tentei, mas a operação falhou; nada foi alterado."
RESPOSTA_MANUTENCAO_INDETERMINADA = "Tentei, mas não consegui confirmar se a alteração valeu."
RESPOSTA_MANUTENCAO_DESLIGADA = "Não mexi na memória: ela está desligada nesta configuração."
MARCADOR_PEDIDO_DE_MANUTENCAO = "[pedido de manutenção da memória]"
# F03.4 — consulta explícita à memória (Recall/Explain): respondida pelo núcleo, sem o modelo; os valores
# vão só para a tela, nunca para o histórico/diário (senão voltariam ao modelo sem a fronteira da F03.2).
MARCADOR_CONSULTA_MEMORIA = "[consulta à memória]"
RESPOSTA_CONSULTA_OMITIDA = "[resposta da consulta à memória: valores fora do histórico]"
RESPOSTA_LISTA_VAZIA = "Não tenho nenhuma anotação sua."
RESPOSTA_EXPLICAR_AUSENTE = "Não tenho uma anotação exatamente assim."
RESPOSTA_CONSULTA_RECUSADA = "Não consultei a memória: {motivo}."
RESPOSTA_CONSULTA_FALHOU = "Tentei consultar a memória, mas a leitura falhou; não sei dizer o que está anotado agora."
RESPOSTA_CONSULTA_DESLIGADA = "Não consultei a memória: ela está desligada nesta configuração."
LIMITE_LISTA_MEMORIA = 20
_ORIGEM_LEGIVEL = {"pedido_explicito": "anotado a seu pedido", "correcao": "corrigido a seu pedido"}
MARCADOR_PEDIDO_DE_ANOTACAO = "[pedido de anotação]"   # o que fica no histórico e no diário, no lugar do fato
MARCADOR_PEDIDO_DE_TAREFA = "[pedido sobre tarefas]"   # F07: títulos/projetos não voltam ao modelo nem ao diário
RESPOSTA_TAREFA_OMITIDA = "[resposta sobre tarefas: valores fora do histórico]"
# F03.2 — recuperação mínima: só no [contexto] DESTE turno (nunca no histórico), como dado dele.
AVISO_MEMORIA_NAO_CONSULTADA = ("ele pediu para não usar a memória agora: não use nada do que foi anotado antes "
                                "nem diga que lembra.")
# Pedido de anotar MISTURADO com outro pedido: o turno segue o fluxo normal (o outro pedido é atendido) e o
# modelo só fica sabendo que nada foi anotado.
AVISO_ANOTACAO_MISTA = ("ele também pediu para anotar algo, mas NADA foi gravado ({motivo}). Atenda o resto do "
                        "pedido; não diga que anotou nem que vai lembrar.")
MOTIVOS_DE_RECUSA = {
    "pergunta": "era uma pergunta, não um pedido", "negacao": "o pedido estava negado",
    "hipotese": "era hipotético", "condicao_posposta": "dependia de uma condição",
    "condicao_futura": "era para depois", "retratacao": "ele voltou atrás", "citacao": "era uma citação",
    "sem_pedido_atual": "não era um pedido direto", "mensagem_condicional": "a mensagem tinha condição, hipótese ou retratação",
    "pedidos_multiplos": "um pedido de anotação por vez", "pedido_misto": "a mensagem misturava outro pedido",
    "fatos_multiplos": "um fato por vez", "fato_vazio": "não havia fato para anotar",
    "fato_longo": "o fato era longo demais", "negacao_no_fato": "o fato tinha negação (fica ambíguo)",
    # Argos ARG-15: o motivo antigo ("só guardo fatos simples sobre estudos...") era falso para "salva no meu Drive" e
    # para preferência dita noutra forma; agora diz o que de fato limita: o formato e o destino (só a própria memória).
    "fato_nao_admitido": ("não entendi como um fato para a minha memória (eu guardo fatos simples ditos como "
                          "\"anota que gosto de …\"; não tenho acesso a Drive, e-mail ou outros serviços)"),
    "tema_sensivel": "assunto sensível (saúde, religião, dinheiro...) não é guardado",
    "dado_protegido": "tinha dado pessoal ou protegido", "valor_esquecido": "esse fato foi esquecido antes e não volta",
    "classificacao_falhou": "a proteção de dados não conseguiu conferir", "sem_contexto": "a proteção do turno não estava ativa",
    "campos_invalidos": "o fato não passou na validação",
    "correcao_ambigua": "a correção ficou ambígua (use \"troca X por Y\" uma vez só)",
    "alvo_invalido": "não deu para identificar a anotação", "sem_mudanca": "o valor novo é igual ao antigo",
    "ja_existia": "o valor novo já estava anotado",
    "consulta_malformada": 'não entendi qual anotação (use "explica a origem da anotação: X")',
}
# Piloto F02 (achado do experimento r6): "tenta de novo" depois de uma busca não buscava, e ela dizia
# que tinha tentado. Com a pesquisa liberada, o pedido explícito de nova tentativa busca de novo,
# ancorado no assunto da busca anterior. Só imperativo: "tentei de novo" e "vou tentar de novo" não.
_NOVA_TENTATIVA = re.compile(r"\b(tenta|tente|pesquisa|pesquise|procura|procure|busca|busque|olha|confere)"
                             r"( (ai|ae|la|pra mim))? (de novo|outra vez|novamente|mais uma vez)\b")


def pede_nova_tentativa(texto: str) -> bool:
    from .prompt import _norm
    return bool(_NOVA_TENTATIVA.search(_norm(texto)))


class Athena:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.cerebro = Cerebro(cfg)
        self.motor = MotorEmocional(cfg.pasta_dados / "estado.json")
        self.memoria = MemoriaCurta(cfg.orcamento_historico)
        # Diário v1 (P-5, D8): legado, desligado por padrão até existir persistência segura (F01.2).
        self.diario = Diario(cfg.pasta_dados / "conversas") if cfg.diario_v1 else None
        self.system = {"role": "system", "content": montar_system(cfg)}
        self.perfil = cfg.arquivo_perfil.read_text(encoding="utf-8")
        self.pensar = cfg.pensar
        # Piloto de pesquisa F02: capacidades escolhidas na config (None = fundação, todas). A política vai
        # no contexto de cada turno e é conferida no executor e no portão, não só no que o modelo vê.
        self.politica = cfg.politica_turno()
        caps = self.politica.capacidades if self.politica is not None else None
        self.ferramentas = (fer.esquemas(caps) or None) if cfg.ferramentas_ativas else None
        self._regras: list[str] = []  # v04: regras temporárias dele nesta conversa (só RAM)
        # Privacidade das buscas (decisão 008): o perfil não vai mais pra quem escreve a
        # consulta; só a cidade, e só em pergunta que depende de lugar. E o buscador
        # nunca recebe nome, apelidos ou endereço dele.
        cidade = re.search(r"^\s*[-*]?\s*cidade\s*:\s*(.+)$", self.perfil, re.I | re.M)
        self.cidade = cidade.group(1).strip(" .;") if cidade else ""
        # Privacy Core (F01.1): o que é protegido (perfil + chaves da própria Athena) fica num
        # registro imutável; a autorização de cada mensagem vem de abrir_turno(), nunca de global.
        self.registro = privacidade.RegistroPrivacidade.do_perfil(
            self.perfil, cfg.nome_usuario, segredos=[os.environ.get(k) for k in sorted(CHAVES_DA_ATHENA)])
        self._arm = None  # F03.1: armazém aberto só quando a captura estiver ligada e for usada
        self._entregues_na_rodada: list[tuple[int, str]] = []
        self._trava_memoria = threading.Lock()

    # ── F03.1: captura explícita (memória experimental, desligada por padrão, dados sintéticos) ──
    def _armazem(self):
        """Abre o armazém sob demanda (só com a captura ligada) e reutiliza na sessão."""
        if self._arm is None:
            from .persistencia import Armazem
            self._arm = Armazem(self.cfg.pasta_dados / "memoria", self.registro)
        return self._arm

    def _capturar(self, texto: str, ctx: privacidade.ContextoTurno) -> tuple[str, Resultado] | None:
        decisao = privacidade.decidir_captura(texto, ctx)
        if not decisao.pedido or decisao.motivo == "pedido_misto":
            return None  # misto: o fluxo normal segue; o aviso vem de _aviso_de_anotacao_mista
        if not self.cfg.memoria_captura:  # memória desligada: nenhuma escrita, nem abertura do banco
            return RESPOSTA_DESLIGADA, Resultado("memoria", Desfecho.INDISPONIVEL, {}, "memoria_desligada")
        if not decisao.permitido:
            motivo = MOTIVOS_DE_RECUSA.get(decisao.motivo, "o pedido não era um fato simples e inequívoco")
            return RESPOSTA_RECUSADA.format(motivo=motivo), Resultado("memoria", Desfecho.RECUSADO, {}, decisao.motivo)
        with self._trava_memoria:  # servidor web: uma operação por vez na conexão compartilhada
            if not ctx.vigente:   # Argos ARG-16: a espera pela trava separa decisão e escrita; confere de novo
                return (RESPOSTA_RECUSADA.format(motivo=MOTIVOS_DE_RECUSA["sem_contexto"]),
                        Resultado("memoria", Desfecho.RECUSADO, {}, "turno_encerrado"))
            try:
                arm = self._armazem()
            except Exception:  # noqa: BLE001 — armazém não abriu (chave divergente, disco...): nada gravado
                return RESPOSTA_FALHOU, Resultado("memoria", Desfecho.FALHOU, {}, "armazem_indisponivel")
            arm.registro = self.registro  # o que a sessão já reconhece como protegido vale na gravação
            try:
                r = arm.gravar_fato(decisao.fato, origem=texto, turno=ctx.id, canal=self.cfg.canal_memoria)
            except Exception:  # noqa: BLE001 — erro depois de começar: pode ter havido COMMIT; conferir a AUTORIA
                origem = arm.turno_de_origem(decisao.fato)
                if origem == ctx.id:        # o fato existe e a origem é ESTE turno: a gravação aconteceu
                    r = Resultado("memoria", Desfecho.CONFIRMADO, {}, "verificado_apos_erro",
                                  evidencias=frozenset({"gravacao"}))
                elif origem == "":          # não existe: nada foi gravado
                    r = Resultado("memoria", Desfecho.FALHOU, {}, "erro_sem_gravacao")
                elif origem is not None:    # existe, mas veio de outro turno: já estava anotado
                    r = Resultado("memoria", Desfecho.CONFIRMADO, {"ja_existia": True}, "ja_existia",
                                  evidencias=frozenset({"memoria_existente"}))
                else:
                    return RESPOSTA_INDETERMINADA, Resultado("memoria", Desfecho.PENDENTE, {}, "indeterminado")
        if r.confirmado:
            return (RESPOSTA_JA_EXISTIA if r.dados.get("ja_existia") else RESPOSTA_GRAVADA), r
        if r.desfecho == Desfecho.RECUSADO:
            return RESPOSTA_RECUSADA.format(motivo=MOTIVOS_DE_RECUSA.get(r.motivo, "o armazém recusou")), r
        return RESPOSTA_FALHOU, r

    # ── F07: Fio de Ariadne (experimental, desligada por padrão; F-ADR-010) ──
    def _tarefa(self, texto: str, ctx: privacidade.ContextoTurno, sinais, agora: datetime) -> Iterator[Evento] | None:
        """Pedido de tarefa reconhecido = respondido aqui, SEM o modelo. Eventos: `operacao` (solicitada →
        iniciada), `desfecho` (o `Resultado`, autoritativo) e `texto` no canal "memoria" (só na tela). No histórico
        e no diário fica só o marcador fixo (títulos/projetos não voltam ao modelo)."""
        if not self.cfg.ariadne:
            return None
        decisao = ariadne.decidir_tarefa(texto, ctx, agora.date())
        if not decisao.pedido:
            return None
        return self._responder_tarefa(decisao, texto, ctx, sinais, agora)

    def _responder_tarefa(self, d, texto: str, ctx, sinais, agora: datetime) -> Iterator[Evento]:
        yield Evento("operacao", {"nome": "tarefas", "operacao": d.operacao, "fase": "solicitada"})
        if not d.permitido:
            r = Resultado("tarefas", Desfecho.RECUSADO, {}, d.motivo)
            resposta = f"Não alterei nenhuma tarefa: {ariadne.MOTIVOS.get(d.motivo, 'o pedido não era inequívoco')}."
            if d.operacao not in ariadne.MUTANTES:
                resposta = f"Não consultei as tarefas: {ariadne.MOTIVOS.get(d.motivo, 'o pedido não era inequívoco')}."
            yield Evento("desfecho", {**r.evento(), "operacao": d.operacao})
            yield Evento("texto", resposta, "memoria")
        else:
            with self._trava_memoria:
                try:
                    tarefas = ariadne.Tarefas(self._armazem())
                    tarefas.arm.registro = self.registro
                except Exception:  # noqa: BLE001 — armazém não abriu: nada foi tentado
                    tarefas = None
                if tarefas is None:
                    r = Resultado("tarefas", Desfecho.INDISPONIVEL, {}, "armazem_indisponivel")
                    yield Evento("desfecho", {**r.evento(), "operacao": d.operacao})
                    yield Evento("texto", "As tarefas estão indisponíveis agora (o armazém não abriu); nada foi "
                                          "alterado.", "memoria")
                else:
                    yield Evento("operacao", {"nome": "tarefas", "operacao": d.operacao, "fase": "iniciada"})
                    if d.operacao in ariadne.MUTANTES:
                        yield from self._escrever_tarefa(tarefas, d, texto, ctx)
                    else:
                        yield from self._ler_tarefas(tarefas, d, agora)
        self.memoria.adicionar_turno([{"role": "user", "content": MARCADOR_PEDIDO_DE_TAREFA},
                                      {"role": "assistant", "content": RESPOSTA_TAREFA_OMITIDA}])
        self.motor.salvar()
        if self.diario is not None:
            self.diario.registrar(usuario=MARCADOR_PEDIDO_DE_TAREFA, athena=RESPOSTA_TAREFA_OMITIDA,
                                  sinais=sorted(sinais), avisos=[], estado=self.motor.resumo(agora), metricas={},
                                  modelo="nucleo")

    def _escrever_tarefa(self, tarefas, d, texto: str, ctx) -> Iterator[Evento]:
        kw = dict(origem=texto, turno=ctx.id, canal=self.cfg.canal_memoria)
        try:
            if not ctx.vigente:
                # Argos ARG-16: a decisão aconteceu ANTES de um `yield` (fase "iniciada"); quem consome pode demorar.
                # A escrita confere a vigência de novo, imediatamente antes de tocar no armazém.
                r = Resultado("tarefas", Desfecho.RECUSADO, {}, "turno_encerrado")
            elif d.operacao == "criar":
                r = tarefas.criar(d.titulo, projeto=d.projeto, prazo=d.prazo, prioridade=d.prioridade, **kw)
            elif d.operacao == "atualizar":
                r = tarefas.atualizar(d.ref, d.campo, {"prazo": d.prazo, "prioridade": d.prioridade,
                                                       "projeto": d.projeto}[d.campo], **kw)
            elif d.operacao == "apagar":
                r = tarefas.apagar(d.ref)
            else:
                r = tarefas.mudar_estado(d.ref, {"concluir": "concluida", "cancelar": "cancelada",
                                                 "iniciar": "em_andamento"}[d.operacao], **kw)
        except Exception:  # noqa: BLE001 — erro inesperado depois de começar: não presume nem sucesso nem falha
            r = Resultado("tarefas", Desfecho.PENDENTE, {}, "indeterminado")
        try:
            resposta = privacidade.sanitizar_saida(ariadne.texto_da_escrita(d, r), self.registro)
        except Exception:  # noqa: BLE001
            resposta = "Fiz a operação, mas não consegui montar a resposta com segurança." if r.confirmado else \
                "Não consegui montar a resposta com segurança."
        yield Evento("desfecho", {**r.evento(), "operacao": d.operacao})
        yield Evento("texto", resposta, "memoria")

    def _ler_tarefas(self, tarefas, d, agora: datetime) -> Iterator[Evento]:
        """Como a F03.4: lê sob `BEGIN IMMEDIATE` e PUBLICA (desfecho + texto) ainda com a transação aberta."""
        leitura = None
        try:
            try:
                leitura = tarefas.ler(d.operacao, ref=d.ref, projeto=d.projeto, filtro=d.filtro, hoje=agora.date())
                resposta = privacidade.sanitizar_saida(
                    ariadne.texto_da_leitura(d, leitura.itens, leitura.total, agora.date()), self.registro)
            except Exception:  # noqa: BLE001 — nada publicado
                resposta = None
            if resposta is None:
                r = Resultado("tarefas", Desfecho.FALHOU, {}, "leitura_falhou")
                yield Evento("desfecho", {**r.evento(), "operacao": d.operacao})
                yield Evento("texto", "Tentei consultar as tarefas, mas a leitura falhou; não sei dizer o que está "
                                      "registrado agora.", "memoria")
            else:
                r = Resultado("tarefas", Desfecho.CONFIRMADO, {"total": leitura.total, "listados": len(leitura.itens)},
                              evidencias=frozenset({"leitura_tarefas"}))
                yield Evento("desfecho", {**r.evento(), "operacao": d.operacao})
                yield Evento("texto", resposta, "memoria")
        finally:
            try:
                if leitura is not None:
                    leitura.liberar()
                else:
                    self._encerrar_transacao_orfa()
            except Exception:  # noqa: BLE001
                pass

    def _recuperar(self, texto: str, ctx: privacidade.ContextoTurno) -> tuple[str, list[dict]]:
        """F03.2: seleção e cópia local sob a trava do armazém (`entregar_relevantes`). A ENTREGA AO MODELO
        é outra fronteira (`_admitir_rodada`), por rodada. Recusa explícita vence (R26); contexto fechado
        não lê; fato reconhecido depois como protegido sai (R19); falha no meio do lote descarta o lote."""
        if privacidade.recusa_memoria(texto):
            return AVISO_MEMORIA_NAO_CONSULTADA, []
        if not ctx.vigente:
            return "", []
        fatos: list[dict] = []
        registro = self.registro

        def consumidor(entregues: list[dict]) -> None:   # local e breve: roda sob a trava do armazém
            for item in entregues:
                if privacidade.reconhecer(item["valor"], registro):
                    continue
                fatos.append({**item, "data": datetime.fromtimestamp(item["anotado_em"]).strftime("%d/%m")})

        with self._trava_memoria:
            try:
                arm = self._armazem()
            except Exception:  # noqa: BLE001 — armazém indisponível: segue sem memória
                return "", []
            r = arm.entregar_relevantes(lambda candidatos: privacidade.selecionar_relevantes(texto, candidatos),
                                        consumidor)
        return ("", fatos) if r.confirmado else ("", [])

    def _conversar_admitido(self, mensagens_base: list[dict], enviadas: list[dict], montar_usuario, fatos_turno,
                            ferramentas, sem_memoria: bool = False) -> Iterator[Evento]:
        """F03.2 — FRONTEIRA DE ENTREGA AO MODELO, por rodada. Com fato em jogo (do turno ou de resposta
        derivada no histórico): trava do armazém (`admitir_entrega`, mesma trava do esquecimento) →
        fatos invalidados saem da requisição e as respostas derivadas deles são redigidas em definitivo →
        DESPACHO ao modelo ainda sob a trava → `liberar()` no PRIMEIRO evento (ou ao abortar). Abortar não
        prova que nada chegou ao modelo: o resultado é "entrega indeterminada", nunca "revogada". O resto
        da geração roda sem trava. Sem fato em jogo, nada muda."""
        em_transito = {tuple(r) for m in enviadas for r in m.get("_fatos", ())}
        refs = ({(f["id"], f["digest"]) for f in fatos_turno} | em_transito
                | (set() if sem_memoria else self.memoria.referencias_de_fatos()))
        admissao, validos, travado = None, set(), False
        try:
            if refs:
                self._trava_memoria.acquire()
                travado = True
                try:
                    admissao = self._armazem().admitir_entrega(refs)
                    validos = set(admissao.validos)
                except Exception:  # noqa: BLE001 — sem conferir, nenhum fato e nenhuma derivada vão ao modelo
                    admissao, validos = None, set()
                invalidos = refs - validos   # PARES (id, digest): o id sozinho não decide nada
                self.memoria.redigir_derivadas(invalidos)
                for k, m in enumerate(enviadas):   # derivadas EM TRÂNSITO nesta rodada também
                    if any(tuple(r) in invalidos for r in m.get("_fatos", ())):
                        enviadas[k] = {"role": m["role"], "content": MemoriaCurta.REDIGIDA}
            self._entregues_na_rodada = sorted(refs & validos)
            enviadas[0]["content"] = montar_usuario([f for f in fatos_turno if (f["id"], f["digest"]) in validos])
            envio = [{k: v for k, v in m.items() if not k.startswith("_")} for m in enviadas]
            mensagens = [*mensagens_base, *self.memoria.para_modelo(sem_derivadas=sem_memoria), *envio]
            for ev in self.cerebro.conversar(mensagens, ferramentas, self.pensar):
                # 1º sinal DO RECEPTOR: só eventos do stream do Ollama provam que ele recebeu o pedido. Aviso gerado
                # localmente pelo cérebro (ex.: antes de reenviar sem ferramentas) NÃO solta a admissão.
                if travado and ev.tipo in SINAIS_DO_RECEPTOR:
                    travado = False
                    try:
                        if admissao is not None:
                            admissao.liberar()
                    finally:
                        self._trava_memoria.release()
                yield ev
        finally:
            if travado:       # falha ou aborto antes de qualquer resposta: entrega indeterminada
                try:
                    if admissao is not None:
                        admissao.liberar()
                    else:
                        self._encerrar_transacao_orfa()
                finally:
                    self._trava_memoria.release()

    def _fonte_publicavel(self, f: dict) -> dict:
        """F04.0 (revisão Codex): TODOS os campos publicados passam pelo Privacy Core; se a URL mudar ao ser
        sanitizada (trazia dado protegido), o link é omitido — a fonte fica como texto, sem endereço."""
        san = {k: (privacidade.sanitizar_saida(v, self.registro) if isinstance(v, str) else v) for k, v in f.items()}
        if san.get("url") != f.get("url"):
            san["url"] = ""
        return san

    def _encerrar_transacao_orfa(self) -> None:
        """Interrupção (ex.: KeyboardInterrupt) entre o `BEGIN IMMEDIATE` de uma admissão/leitura e a atribuição
        do objeto que a libera: sem esse objeto, a transação ficaria aberta segurando o escritor. Só é chamada
        com `_trava_memoria` adquirida, então nenhuma outra seção deste processo usa a conexão agora."""
        arm = self._arm
        if arm is not None and arm.aberto and arm.db.in_transaction:
            try:
                arm.db.execute("ROLLBACK")
            except BaseException:
                arm.fechar()   # nem ROLLBACK: descarta a conexão (fechar desfaz a transação)
                raise

    def _manter(self, texto: str, ctx: privacidade.ContextoTurno) -> tuple[str, Resultado] | None:
        """F03.3: esquecer ou corrigir UMA anotação, pedido explícito e alvo EXATO. Nada por aproximação;
        confirmação só pelo Resultado do armazém; erro depois de começar → confere o estado."""
        d = privacidade.decidir_manutencao(texto, ctx)
        if not d.pedido or d.motivo == "pedido_misto":
            return None
        if not self.cfg.memoria_captura:
            return RESPOSTA_MANUTENCAO_DESLIGADA, Resultado("memoria", Desfecho.INDISPONIVEL, {}, "memoria_desligada")
        if not d.permitido:
            motivo = MOTIVOS_DE_RECUSA.get(d.motivo, "o pedido não era inequívoco")
            return RESPOSTA_MANUTENCAO_RECUSADA.format(motivo=motivo), Resultado("memoria", Desfecho.RECUSADO, {}, d.motivo)
        with self._trava_memoria:
            try:
                arm = self._armazem()
            except Exception:  # noqa: BLE001
                return RESPOSTA_MANUTENCAO_FALHOU, Resultado("memoria", Desfecho.FALHOU, {}, "armazem_indisponivel")
            arm.registro = self.registro
            try:
                if d.tipo == "esquecer":
                    r = arm.esquecer_fato(d.alvo)
                else:
                    r = arm.corrigir_fato(d.alvo, d.novo, origem=texto, turno=ctx.id, canal=self.cfg.canal_memoria)
            except Exception:  # noqa: BLE001 — pode ter havido COMMIT: conferir o estado
                # Só se CONFIRMA com evidência desta operação: o fato novo cuja origem é ESTE turno só existe se
                # a transação da correção (tombstone + novo + origem) foi gravada. A ausência do alvo NÃO prova
                # nada (podia já faltar, ou outra conexão apagou) → indeterminado. Alvo ainda presente prova que
                # a transação não valeu (o tombstone impede regravar) → falhou.
                try:
                    novo = arm.turno_de_origem(d.novo) if d.tipo == "corrigir" else ""
                    alvo = arm.turno_de_origem(d.alvo) if novo != ctx.id else ""
                except Exception:  # noqa: BLE001 — a própria conferência falhou: sem evidência
                    novo = alvo = None
                if novo == ctx.id and novo:
                    r = Resultado("memoria", Desfecho.CONFIRMADO, {"encontrado": True, "corrigido": True},
                                  "verificado_apos_erro")
                elif alvo:
                    r = Resultado("memoria", Desfecho.FALHOU, {}, "erro_sem_alteracao")
                else:
                    return RESPOSTA_MANUTENCAO_INDETERMINADA, Resultado("memoria", Desfecho.PENDENTE, {}, "indeterminado")
        if r.confirmado and not r.dados.get("encontrado", True):
            return RESPOSTA_NAO_ACHEI, r
        if r.confirmado and d.tipo == "corrigir":
            return RESPOSTA_CORRIGIDO, r
        if r.confirmado:
            pendente = r.dados.get("limpeza_fisica") == "pendente"
            return (RESPOSTA_ESQUECIDO_PENDENTE if pendente else RESPOSTA_ESQUECIDO), r
        if r.desfecho == Desfecho.RECUSADO:
            motivo = MOTIVOS_DE_RECUSA.get(r.motivo, "o armazém recusou")
            return RESPOSTA_MANUTENCAO_RECUSADA.format(motivo=motivo), r
        return RESPOSTA_MANUTENCAO_FALHOU, r

    @staticmethod
    def _texto_da_consulta(d: privacidade.DecisaoConsulta, leitura) -> str:
        def data(c) -> str:
            return datetime.fromtimestamp(float(c)).strftime("%d/%m/%Y")
        if d.tipo == "explicar":
            if not leitura.itens:
                return RESPOSTA_EXPLICAR_AUSENTE
            item = leitura.itens[0]
            if item["origem"] == "correcao":
                return f"Essa anotação entrou numa correção que você pediu em {data(item['criado'])}."
            return f"Você me pediu para anotar isso em {data(item['criado'])}."
        if not leitura.itens:
            return RESPOSTA_LISTA_VAZIA
        n = leitura.total
        linhas = [f"• {i['valor']} ({_ORIGEM_LEGIVEL.get(i['origem'], 'anotado')} em {data(i['criado'])})"
                  for i in leitura.itens]
        texto = (f"Tenho {n} anotaç{'ões' if n > 1 else 'ão'} sua{'s' if n > 1 else ''}:\n" + "\n".join(linhas))
        if n > len(leitura.itens):
            texto += f"\n… e mais {n - len(leitura.itens)} que não couberam nesta resposta."
        return texto

    def _consultar_memoria(self, d: privacidade.DecisaoConsulta, sinais, agora) -> Iterator[Evento]:
        """F03.4: lê sob `BEGIN IMMEDIATE` e PUBLICA a mensagem inteira (desfecho + texto) ainda com a
        transação aberta (unidade de entrega = publicação ao dono, proposta do Codex); só então libera.
        Esquecimento confirmado antes não aparece; pedido durante espera a publicação. Indisponível ≠ vazia."""
        def fim(resposta: str, r: Resultado) -> Iterator[Evento]:
            yield Evento("desfecho", {**r.evento(), "operacao": "consultar"})
            yield Evento("texto", resposta, "memoria")
        if not self.cfg.memoria_captura:
            yield from fim(RESPOSTA_CONSULTA_DESLIGADA, Resultado("memoria", Desfecho.INDISPONIVEL, {}, "memoria_desligada"))
        elif not d.permitido:
            motivo = MOTIVOS_DE_RECUSA.get(d.motivo, "o pedido não era inequívoco")
            yield from fim(RESPOSTA_CONSULTA_RECUSADA.format(motivo=motivo),
                           Resultado("memoria", Desfecho.RECUSADO, {}, d.motivo))
        else:
            with self._trava_memoria:
                leitura = None
                try:  # leitura, montagem e publicação sob o MESMO finally (revisão Codex: interrupção no meio)
                    try:
                        arm = self._armazem()
                        leitura = arm.ler_memoria(d.tipo, d.alvo, limite=LIMITE_LISTA_MEMORIA)
                        resposta = privacidade.sanitizar_saida(self._texto_da_consulta(d, leitura), self.registro)
                    except Exception:  # noqa: BLE001 — nada publicado; a leitura (se abriu) é liberada no finally
                        resposta = None
                    if resposta is None:
                        yield from fim(RESPOSTA_CONSULTA_FALHOU,
                                       Resultado("memoria", Desfecho.FALHOU, {}, "leitura_falhou"))
                    else:
                        dados = ({"encontrado": bool(leitura.itens)} if d.tipo == "explicar"
                                 else {"total": leitura.total, "listados": len(leitura.itens)})
                        yield from fim(resposta, Resultado("memoria", Desfecho.CONFIRMADO, dados, "",
                                                           evidencias=frozenset({"leitura_memoria"})))
                finally:
                    try:
                        if leitura is not None:
                            leitura.liberar()
                        else:
                            self._encerrar_transacao_orfa()
                    except Exception:  # noqa: BLE001 — já publicado: não reenvia; o armazém fechou (memória
                        pass           # indisponível na sessão), nunca fica transação aberta
        self.memoria.adicionar_turno([{"role": "user", "content": MARCADOR_CONSULTA_MEMORIA},
                                      {"role": "assistant", "content": RESPOSTA_CONSULTA_OMITIDA}])
        self.motor.salvar()
        if self.diario is not None:
            self.diario.registrar(usuario=MARCADOR_CONSULTA_MEMORIA, athena=RESPOSTA_CONSULTA_OMITIDA,
                                  sinais=sorted(sinais), avisos=[], estado=self.motor.resumo(agora), metricas={},
                                  modelo="nucleo")

    def _aviso_de_anotacao_mista(self, texto: str, ctx: privacidade.ContextoTurno) -> tuple[str, Resultado] | None:
        decisao = privacidade.decidir_captura(texto, ctx)
        if not (decisao.pedido and decisao.motivo == "pedido_misto"):
            return None
        motivo = MOTIVOS_DE_RECUSA["pedido_misto"] if self.cfg.memoria_captura else "a memória está desligada"
        return (AVISO_ANOTACAO_MISTA.format(motivo=motivo),
                Resultado("memoria", Desfecho.RECUSADO if self.cfg.memoria_captura else Desfecho.INDISPONIVEL, {},
                          "pedido_misto" if self.cfg.memoria_captura else "memoria_desligada"))

    def _responder_captura(self, texto: str, resposta: str, r: Resultado, sinais, agora,
                           marcador: str = MARCADOR_PEDIDO_DE_ANOTACAO, operacao: str = "capturar") -> Iterator[Evento]:
        """O turno de captura não chama o modelo: desfecho, resposta fixa, histórico e (se ligado) diário
        sem o valor do fato. No histórico também fica só o marcador: o fato não volta ao modelo por ali
        (quem o traz de volta, se ligado, é a recuperação, pela barreira do armazém)."""
        yield Evento("desfecho", {**r.evento(), "operacao": operacao})   # F04.0: operação tipada (Codex)
        yield Evento("texto", resposta, "memoria")
        self.memoria.adicionar_turno([{"role": "user", "content": marcador},
                                      {"role": "assistant", "content": resposta}])
        self.motor.salvar()
        if self.diario is not None:
            self.diario.registrar(usuario=marcador, athena=resposta, sinais=sorted(sinais), avisos=[],
                                  estado=self.motor.resumo(agora), metricas={}, modelo="nucleo")

    def capacidades(self) -> tuple[fer.Capacidade, ...]:
        """Self-Awareness mínima: o que existe e está ligado agora (não é permissão)."""
        return fer.capacidades(bool(self.ferramentas), self.politica.capacidades if self.politica else None)

    def _liberada(self, nome: str) -> bool:
        return bool(self.ferramentas) and (self.politica is None or nome in self.politica.capacidades)

    def _ancora_de_busca(self) -> dict | None:
        """Argumentos da última busca nos últimos turnos (consulta escrita por nós, nunca
        trecho de página). Vem da memória curta: /limpar e sessão expirada apagam junto."""
        for turno in reversed(self.memoria.turnos[-TURNOS_DA_ANCORA:]):
            for m in reversed(turno):
                for chamada in reversed(m.get("tool_calls") or []):  # a última do lote (Codex)
                    f = chamada.get("function", {})
                    if f.get("name") == "buscar_web" and (f.get("arguments") or {}).get("consulta"):
                        return f["arguments"]
        return None

    @staticmethod
    def _executar(nome: str, argumentos: dict, ja_buscado: dict, ctx: privacidade.ContextoTurno) -> Resultado:
        """Mesma busca (consulta + tipo) no mesmo turno reaproveita o resultado, se deu
        certo. Entre turnos não: "tem certeza?" tem que buscar de novo (decisão 008)."""
        if nome != "buscar_web" or not isinstance(argumentos, dict):
            return fer.executar(nome, argumentos, ctx)
        # tipo malformado vindo do modelo (ex.: lista) quebrava a chave do dicionário (Codex)
        tipo = "noticias" if argumentos.get("tipo") == "noticias" else "geral"
        chave = (str(argumentos.get("consulta", "")).strip().lower(), tipo)
        if chave in ja_buscado:  # mesma busca no turno: reaproveita, sem efeito externo novo
            return dataclasses.replace(ja_buscado[chave], efeitos=(), reaproveitado=True)
        resultado = fer.executar(nome, argumentos, ctx)
        if resultado.confirmado:
            ja_buscado[chave] = resultado
        return resultado

    def _evento_ferramenta(self, nome: str, argumentos: dict, ctx: privacidade.ContextoTurno) -> Evento:
        """Interface vê só o que o REGISTRO declara: nome conhecido (ou rótulo fixo) e as chaves
        declaradas, com valores sanitizados. Nome ou chave inventados pelo modelo não aparecem."""
        return Evento("ferramenta", {"nome": fer.nome_registrado(nome), "argumentos":
                                     privacidade.sanitizar_argumentos(fer.argumentos_declarados(nome, argumentos), ctx)})

    def aquecer(self) -> float:
        return self.cerebro.aquecer(self.system["content"])

    def responder(self, texto: str) -> Iterator[Evento]:
        # 1º a PROTEÇÃO, independente do Lexicon e da rede: o que for reconhecido como segredo ou
        # documento passa a ser conhecido na sessão (só RAM), mesmo se o turno sair fechado.
        # Aprender proteção nunca vira autorização.
        try:
            self.registro = self.registro.aprender(texto)
        except Exception:  # noqa: BLE001 — reconhecimento falhou: o turno abaixo sai fechado
            pass
        # 2º o contexto explícito e imutável do turno: autorização vale só para esta mensagem.
        ctx = (privacidade.abrir_turno(texto, self.registro) if self.politica is None  # fundação: chamada igual
               else privacidade.abrir_turno(texto, self.registro, self.politica))
        try:
            yield from self._turno(texto, ctx)
        finally:
            ctx.encerrar()  # acabou o turno: o contexto e as liberações dele não servem mais

    def _turno(self, texto: str, ctx: privacidade.ContextoTurno) -> Iterator[Evento]:
        agora = datetime.now()
        sinais = self.motor.perceber(texto, agora)
        # F07 (experimental): pedido sobre tarefas é decidido e respondido antes de tudo, sem o modelo.
        tarefa = self._tarefa(texto, ctx, sinais, agora)
        if tarefa is not None:
            yield from tarefa
            return
        # F-ADR-010 (experimental): "o que você consegue fazer?" respondido do inventário, sem o modelo.
        alvo = autoconhecimento.pergunta_de_capacidade(texto) if self.cfg.autoconhecimento else None
        if alvo is not None:
            estados = autoconhecimento.inventario(self.cfg, self.politica, armazem=self._arm,
                                                  ferramentas_ativas=bool(self.ferramentas))
            resposta = autoconhecimento.responder(alvo, estados)
            yield Evento("texto", resposta, "resposta")          # não é dado pessoal: pode ir para a voz
            self.memoria.adicionar_turno([{"role": "user", "content": texto},
                                          {"role": "assistant", "content": resposta}])
            self.motor.salvar()
            return
        # F03.3: pedido de esquecer/corrigir, idem (decidido antes da captura: "esquece que..." não é anotação).
        manutencao = self._manter(texto, ctx)
        if manutencao is not None:
            operacao = privacidade.decidir_manutencao(texto, ctx).tipo or "manter"   # "esquecer" | "corrigir"
            yield from self._responder_captura(texto, *manutencao, sinais, agora, MARCADOR_PEDIDO_DE_MANUTENCAO,
                                               operacao)
            return
        # F03.4: pedido de VER a memória (listar / de onde veio), idem; reconhecido = respondido aqui.
        consulta = privacidade.decidir_consulta_memoria(texto, ctx)
        if consulta.pedido:
            yield from self._consultar_memoria(consulta, sinais, agora)
            return
        # F03.1: pedido de anotar é decidido e respondido antes de qualquer geração (não passa pelo modelo).
        captura = self._capturar(texto, ctx)
        if captura is not None:
            yield from self._responder_captura(texto, *captura, sinais, agora)
            return
        mista = self._aviso_de_anotacao_mista(texto, ctx)
        v04 = self.cfg.personalidade in VERSOES_V04
        if v04:  # regras temporárias dele: revogação limpa; definição acumula (no máximo 3 mensagens)
            if revoga_regras(texto):
                self._regras = []
            elif define_regra(texto):
                self._regras = (self._regras + [texto])[-3:]
        avisos = analisar_repeticao(
            self.memoria.ultimas_respostas(4),
            self.memoria.ultimas_perguntas(4) + [texto],
            self.cfg.temas_vigiados,
            pergunta_exigida=v04 and any(exige_pergunta(r) for r in self._regras),
        )
        # F09.2 (experimental, F-ADR-011): competência = diretiva no [contexto]; NÃO mexe em ferramentas/política.
        if self.cfg.competencias:
            competencia = competencias.escolher(texto)
            if competencia != "conversa":
                avisos.append(competencias.diretiva(competencia))
            yield Evento("competencia", {"id": competencia})
        if pergunta_sobre_ela(texto):
            avisos.append(
                "ele perguntou sobre o que você é ou sente: responda em uma ou duas frases, do seu jeito, "
                "no presente, sem filosofar sobre corpo, biologia ou processamento. Se ele perguntou a sério "
                "se você é uma IA, confirme com naturalidade numa frase."
            )
        resultados: list[Resultado] = []
        retidas: list[str] = []
        ja_buscado: dict = {}
        if mista is not None:  # pedido misto: nada anotado; "anotei" continua exigindo gravação
            avisos.append(mista[0])
            resultados.append(mista[1])
            yield Evento("desfecho", mista[1].evento())
        fatos_turno: list[dict] = []
        sem_memoria = privacidade.recusa_memoria(texto) if self.cfg.memoria_recuperacao else False
        if self.cfg.memoria_recuperacao:
            aviso_memoria, fatos_turno = self._recuperar(texto, ctx)
            if aviso_memoria:
                avisos.append(aviso_memoria)
        # Fato em jogo (neste turno ou em resposta derivada no histórico): sem ferramentas e sem busca
        # automática — nenhum efeito externo pode carregar o fato ou uma paráfrase dele para fora.
        com_fatos = bool(fatos_turno or (self.memoria.referencias_de_fatos() and not sem_memoria))
        ferramentas_turno = None if com_fatos else self.ferramentas
        ancora = self._ancora_de_busca()
        # "Quando?" logo depois de uma busca: busca de novo, ancorada no assunto (decisão 008).
        seguimento = self._liberada("buscar_web") and ancora is not None and (
            pergunta_de_seguimento(texto) or (self.politica is not None and pede_nova_tentativa(texto)))
        # F03.2: turno com fato em jogo não busca (o fato não pode virar consulta) — integração F02+F03
        busca_automatica = self._liberada("buscar_web") and not com_fatos and (pede_atualidade(texto) or seguimento)
        # Piloto F02: fontes numeradas a partir do que a busca devolveu; a conversa já mostrada (fala dele,
        # respostas conferidas, resultados anteriores) conta como origem conhecida de links.
        fontes = None
        if self.politica is not None and self.politica.referencias and self._liberada("buscar_web"):
            # Integração F02+F03 (Codex): resposta DERIVADA de fato (`_fatos`) não é origem conhecida — senão um
            # domínio vindo da memória validaria uma atribuição depois, sem ter vindo de resultado nem da fala dele.
            fontes = FontesDoTurno([texto, *(m["content"] for m in self.memoria.mensagens()
                                             if isinstance(m.get("content"), str) and not m.get("_fatos"))])
        if not self._liberada("buscar_web") and pede_atualidade(texto):
            avisos.append(AVISO_SEM_INTERNET)
        if busca_automatica and not ctx.valido:
            avisos.append(AVISO_BUSCA_RECUSADA)  # sem proteção, nada sai; nem gera a consulta
            busca_automatica = False
        despedida = eh_despedida(texto, ja_conversou=bool(self.memoria.turnos))
        if despedida:
            avisos.append("ele está se despedindo: responda com uma despedida curta e natural.")

        busca_feita: list[dict] = []
        if busca_automatica:
            # O modelo decide mal quando buscar (testado: ignorou o aviso e inventou
            # a versão do Ollama). Então o código busca antes, como se ela tivesse
            # chamado a ferramenta, e ela segue livre pra buscar de novo.
            # O código decide QUANDO buscar; o modelo escreve O QUE buscar.
            # O assunto pode ter vindo da resposta dela ("tem Barcelona amanhã" → "que horas?").
            conversa = [f"ele: {p}" for p in self.memoria.ultimas_perguntas(2)]
            conversa += [f"você: {r[:200]}" for r in self.memoria.ultimas_respostas(1, sem_derivadas=True)]
            if seguimento and not pede_atualidade(texto):
                # "Quando?" pede data de algo já falado: busca geral (notícias só olham a semana).
                tipo = "geral" if pede_data(texto) else ancora.get("tipo", "geral")
            else:
                tipo = tipo_de_busca(texto)
            # Âncora só se a pergunta depende do assunto anterior: "Qual o preço do Bitcoin
            # agora?" é completa e recebia "Barcelona" como âncora (Codex).
            depende = seguimento and (not pede_atualidade(texto) or len(texto.split()) <= 4)
            consulta = self.cerebro.gerar_consulta(
                texto, f"{agora:%d/%m/%Y}", conversa,
                ancora=ancora["consulta"] if depende else None,
                contexto_local=self.cidade if precisa_de_lugar(texto) else "",
            )
            args = {"consulta": consulta, "tipo": tipo}
            yield self._evento_ferramenta("buscar_web", args, ctx)
            chamada = {"role": "assistant", "content": "",
                       "tool_calls": [{"function": {"name": "buscar_web", "arguments": args}}]}
            r = self._executar("buscar_web", args, ja_buscado, ctx)
            if fontes is not None:
                r = fontes.registrar(r)
            resultados.append(r)
            yield Evento("desfecho", r.evento())
            busca_feita = [chamada, {"role": "tool", "content": r.para_modelo(), "tool_name": "buscar_web"}]
            if r.desfecho == Desfecho.RECUSADO:
                avisos.append(AVISO_BUSCA_RECUSADA)
            elif r.desfecho == Desfecho.INDISPONIVEL:
                avisos.append(AVISO_BUSCA_INDISPONIVEL)
            elif not r.confirmado:
                avisos.append(AVISO_BUSCA_FALHOU)
            else:
                avisos.append(AVISO_BUSCA)
                if seguimento:
                    avisos.append(AVISO_SEGUIMENTO)
                if dado_volatil(texto) or dado_volatil(consulta):
                    avisos.append(AVISO_VOLATIL)
        if self.politica is not None and self._liberada("buscar_web"):
            avisos.append(AVISO_CAPACIDADES_PILOTO)
        if self.cfg.personalidade == "v03":  # F02 (laboratório): Appraiser → calibração → diretiva compacta
            avisos += avisos_de_capacidade(texto)
            self.motor.calibrar(avaliar_contexto(texto), agora)
            descricao = self.motor.diretiva(agora, "o " + self.cfg.nome_usuario)
        elif v04:  # F02 v04-lab: honestidade e continuidade (B); + ato e intenção repetida (C, "v04"); v04.2 ("v042")
            versao = self.cfg.personalidade
            avisos += avisos_de_capacidade(texto)
            avisos += avisos_v04(texto, self.memoria.ultimas_perguntas(3 if versao == "v042" else 1),
                                 self.memoria.ultimas_respostas(1), agora, bool(ferramentas_turno), versao=versao)
            if self._regras:
                avisos.append(aviso_regras(self._regras, versao=versao))
            if versao in VERSOES_EXPRESSIVAS:
                avisos += intencoes_repetidas(self.memoria.ultimas_respostas(6))
            if versao == "v042":
                avisos += fechamentos_repetidos(self.memoria.ultimas_respostas(3))
            self.motor.calibrar(avaliar_contexto(texto), agora, versao=self.cfg.personalidade)
            descricao = self.motor.diretiva(agora, "o " + self.cfg.nome_usuario, versao=self.cfg.personalidade)
        else:
            descricao = self.motor.descrever(agora, "o " + self.cfg.nome_usuario)

        def montar_usuario(fatos_validos: list[dict]) -> str:  # [contexto] da rodada, só com fatos admitidos
            bloco = privacidade.bloco_de_fatos(fatos_validos) if fatos_validos else ""
            return f"{bloco_contexto(agora, descricao, avisos + ([bloco] if bloco else []), texto)}\n\n{texto}"


        # No histórico fica a mensagem crua; o [contexto] só vai na mensagem atual.
        turno: list[dict] = [{"role": "user", "content": texto}, *busca_feita]
        enviadas: list[dict] = [{"role": "user", "content": montar_usuario([])}, *busca_feita]
        resposta_final = ""
        metricas: dict = {}

        repetiu_vazia = False
        for _ in range(MAX_RODADAS_FERRAMENTA + 1):  # +1: a nova tentativa de resposta vazia
            resposta, chamadas = "", []
            # Fronteira de exibição: a rodada inteira fica retida; no fim é sanitizada e conferida
            # (alegação sem evidência até aqui não sai, nem em rodada intermediária).
            filtro = RetencaoDaRodada(resultados, lambda t: privacidade.sanitizar_saida(t, self.registro), fontes)
            for ev in self._conversar_admitido([self.system], enviadas, montar_usuario, fatos_turno, ferramentas_turno,
                                               sem_memoria):
                if ev.tipo == "texto":
                    resposta += ev.dado
                    filtro.receber(ev.dado)
                elif ev.tipo == "ferramentas":
                    # Turno com fato em jogo: chamada pedida pelo modelo é DESCARTADA antes de ser registrada,
                    # exibida ou reenviada (o argumento pode carregar o fato ou uma paráfrase dele).
                    chamadas = [] if com_fatos else ev.dado
                elif ev.tipo == "metricas":
                    metricas = ev.dado
                elif ev.tipo == "pensamento":
                    yield Evento("pensamento")  # só o sinal: o raciocínio cru não vai para a interface
                else:
                    yield ev
            if pronto := filtro.liberar():
                # F05: canal marca a finalidade (lista de permissão da voz); derivada de fatos não vai para o alto-falante
                yield Evento("texto", pronto, "resposta_memoria" if self._entregues_na_rodada else "resposta")
            rodape = ""
            if fontes is not None and not chamadas and filtro.exibido and not filtro.falhou:
                try:  # lista montada dos resultados recebidos; título externo também passa pela sanitização
                    rodape = privacidade.sanitizar_saida(fontes.rodape(filtro.exibido), self.registro)
                except Exception:  # noqa: BLE001 — sem lista é melhor que lista não conferida
                    rodape = ""
                if rodape:
                    yield Evento("texto", rodape, "rodape")
                    try:  # F04.0: mesma lista, estruturada (o rodapé em texto continua para clientes antigos)
                        estruturadas = [self._fonte_publicavel(f) for f in fontes.estruturadas(filtro.exibido)]
                    except Exception:  # noqa: BLE001
                        estruturadas = []
                    if estruturadas:
                        yield Evento("fontes", estruturadas)
            retidas += filtro.retidas
            if filtro.falhou:
                retidas.append("verificação")

            if not resposta.strip() and not chamadas and not repetiu_vazia:
                # O modelo às vezes encerra sem gerar nada (visto 1 vez em 10 na
                # validação da persona; não reproduzível). Gera de novo uma vez.
                repetiu_vazia = True
                continue

            msg = {"role": "assistant", "content": filtro.exibido + rodape}  # histórico = o que ele de fato viu
            if self._entregues_na_rodada:  # derivada de fatos: a marca vem da entrega, não do texto
                msg["_fatos"] = list(self._entregues_na_rodada)
            if chamadas:
                msg["tool_calls"] = [{"function": {"name": c.nome, "arguments": c.argumentos}} for c in chamadas]
            enviadas.append(msg)
            turno.append(msg)
            if not chamadas:
                resposta_final = filtro.exibido + rodape
                break
            for c in chamadas:
                yield self._evento_ferramenta(c.nome, c.argumentos, ctx)
                if ferramentas_turno:
                    r = self._executar(c.nome, c.argumentos, ja_buscado, ctx)
                    if fontes is not None:
                        r = fontes.registrar(r)
                else:  # ferramentas desligadas: o pedido do modelo não vira efeito
                    r = Resultado(fer.nome_registrado(c.nome), Desfecho.NAO_TENTADO, {}, "ferramentas_desligadas")
                resultados.append(r)
                yield Evento("desfecho", r.evento())
                m = {"role": "tool", "content": r.para_modelo(), "tool_name": fer.nome_registrado(c.nome)}
                enviadas.append(m)
                turno.append(m)

        if metricas:
            yield Evento("metricas", metricas)

        # Outcome Verifier: o trecho com alegação sem evidência já foi retido ANTES de aparecer;
        # o aviso só conta que houve retenção (não diz o conteúdo).
        if retidas:
            if "verificação" in retidas:
                yield Evento("aviso", "parte da resposta foi retida: não deu para conferi-la com segurança.")
            if itens := ", ".join(DESCRICAO_CATEGORIA.get(c, c) for c in sorted(set(retidas) - {"verificação"})):
                yield Evento("aviso", f"trecho retido: a resposta afirmava {itens} sem confirmação neste turno.")

        self.memoria.adicionar_turno(turno)
        self.motor.salvar()
        if self.diario is not None:
            # Legado ligado à mão: sai sanitizado. Mitigação, não persistência segura (F01.2).
            reg = self.registro
            self.diario.registrar(
                usuario=privacidade.sanitizar(texto, reg),
                athena=privacidade.sanitizar(resposta_final, reg),
                sinais=sorted(sinais),
                avisos=[privacidade.sanitizar(a, reg) for a in avisos],
                estado=self.motor.resumo(agora),
                metricas=metricas,
                modelo=self.cerebro.modelo,
            )
        if despedida:
            yield Evento("despedida")

    def dormir(self) -> bool:
        """Salva o estado e libera a VRAM."""
        self.motor.salvar()
        with self._trava_memoria:
            if self._arm is not None:
                self._arm.fechar()
                self._arm = None
        return self.cerebro.descarregar()
