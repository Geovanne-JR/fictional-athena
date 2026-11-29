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
from datetime import datetime
from typing import Iterator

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
        if pergunta_sobre_ela(texto):
            avisos.append(
                "ele perguntou sobre o que você é ou sente: responda em uma ou duas frases, do seu jeito, "
                "no presente, sem filosofar sobre corpo, biologia ou processamento. Se ele perguntou a sério "
                "se você é uma IA, confirme com naturalidade numa frase."
            )
        resultados: list[Resultado] = []
        retidas: list[str] = []
        ja_buscado: dict = {}
        ancora = self._ancora_de_busca()
        # "Quando?" logo depois de uma busca: busca de novo, ancorada no assunto (decisão 008).
        seguimento = self._liberada("buscar_web") and ancora is not None and (
            pergunta_de_seguimento(texto) or (self.politica is not None and pede_nova_tentativa(texto)))
        busca_automatica = self._liberada("buscar_web") and (pede_atualidade(texto) or seguimento)
        # Piloto F02: fontes numeradas a partir do que a busca devolveu; a conversa já mostrada (fala dele,
        # respostas conferidas, resultados anteriores) conta como origem conhecida de links.
        fontes = None
        if self.politica is not None and self.politica.referencias and self._liberada("buscar_web"):
            fontes = FontesDoTurno([texto, *(m["content"] for m in self.memoria.mensagens()
                                             if isinstance(m.get("content"), str))])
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
            conversa += [f"você: {r[:200]}" for r in self.memoria.ultimas_respostas(1)]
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
                                 self.memoria.ultimas_respostas(1), agora, bool(self.ferramentas), versao=versao)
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
        contexto = bloco_contexto(agora, descricao, avisos, texto)

        # No histórico fica a mensagem crua; o [contexto] só vai na mensagem atual.
        turno: list[dict] = [{"role": "user", "content": texto}, *busca_feita]
        enviadas: list[dict] = [{"role": "user", "content": f"{contexto}\n\n{texto}"}, *busca_feita]
        resposta_final = ""
        metricas: dict = {}

        repetiu_vazia = False
        for _ in range(MAX_RODADAS_FERRAMENTA + 1):  # +1: a nova tentativa de resposta vazia
            mensagens = [self.system, *self.memoria.mensagens(), *enviadas]
            resposta, chamadas = "", []
            # Fronteira de exibição: a rodada inteira fica retida; no fim é sanitizada e conferida
            # (alegação sem evidência até aqui não sai, nem em rodada intermediária).
            filtro = RetencaoDaRodada(resultados, lambda t: privacidade.sanitizar_saida(t, self.registro), fontes)
            for ev in self.cerebro.conversar(mensagens, self.ferramentas, self.pensar):
                if ev.tipo == "texto":
                    resposta += ev.dado
                    filtro.receber(ev.dado)
                elif ev.tipo == "ferramentas":
                    chamadas = ev.dado
                elif ev.tipo == "metricas":
                    metricas = ev.dado
                elif ev.tipo == "pensamento":
                    yield Evento("pensamento")  # só o sinal: o raciocínio cru não vai para a interface
                else:
                    yield ev
            if pronto := filtro.liberar():
                yield Evento("texto", pronto)
            rodape = ""
            if fontes is not None and not chamadas and filtro.exibido and not filtro.falhou:
                try:  # lista montada dos resultados recebidos; título externo também passa pela sanitização
                    rodape = privacidade.sanitizar_saida(fontes.rodape(filtro.exibido), self.registro)
                except Exception:  # noqa: BLE001 — sem lista é melhor que lista não conferida
                    rodape = ""
                if rodape:
                    yield Evento("texto", rodape)
            retidas += filtro.retidas
            if filtro.falhou:
                retidas.append("verificação")

            if not resposta.strip() and not chamadas and not repetiu_vazia:
                # O modelo às vezes encerra sem gerar nada (visto 1 vez em 10 na
                # validação da persona; não reproduzível). Gera de novo uma vez.
                repetiu_vazia = True
                continue

            msg = {"role": "assistant", "content": filtro.exibido + rodape}  # histórico = o que ele de fato viu
            if chamadas:
                msg["tool_calls"] = [{"function": {"name": c.nome, "arguments": c.argumentos}} for c in chamadas]
            enviadas.append(msg)
            turno.append(msg)
            if not chamadas:
                resposta_final = filtro.exibido + rodape
                break
            for c in chamadas:
                yield self._evento_ferramenta(c.nome, c.argumentos, ctx)
                if self.ferramentas:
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
        return self.cerebro.descarregar()
