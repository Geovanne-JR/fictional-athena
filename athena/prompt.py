"""
Montagem do prompt.

Decisão importante de desempenho: o system prompt é 100% ESTÁTICO.
Tudo que muda a cada mensagem (hora, estado emocional, avisos) vai num bloco
[contexto] colado na mensagem atual do Gegê. Assim o prefixo
(system + histórico) é idêntico entre mensagens e o Ollama reaproveita o
cache KV — só processa os tokens novos. Na v2.0 a hora ficava no system
prompt, e isso invalidava o cache inteiro toda vez.

Também mora aqui o anti-repetição: o remédio direto pro vício da v2.0
de começar toda resposta igual e falar de nuvem/Flamengo sem ninguém pedir.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta

from .config import Config

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]


def montar_system(cfg: Config) -> str:
    persona = cfg.arquivo_persona.read_text(encoding="utf-8").strip()
    perfil = cfg.arquivo_perfil.read_text(encoding="utf-8").strip()
    return f"{persona}\n\n{perfil}"


def periodo_do_dia(hora: int) -> str:
    if hora < 6:
        return "madrugada"
    if hora < 12:
        return "manhã"
    if hora < 18:
        return "tarde"
    return "noite"


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()


def _abertura(texto: str, n: int = 3) -> str:
    palavras = re.findall(r"\w+", _norm(texto))
    return " ".join(palavras[:n])


# Frases que denunciam "atendente/IA" em vez de amiga (medido na conversa de base:
# "como eu não tenho ouvidos", "da melhor forma que uma IA pode", "sinto muito pelo que aconteceu").
# Só formas em que ela fala DE SI como máquina ou como atendente. Termos técnicos
# ("base de dados" numa dúvida de SQL) e o "sou uma IA" honesto não contam
# (achados da revisão do Antigravity).
_FALA_DE_ROBO = re.compile(
    r"\b(como (uma )?ia,|da melhor forma que uma ia|como (um )?modelo de linguagem|"
    r"(eu )?nao tenho (um )?(corpo|ouvidos|olhos|biologia)|minha base de dados|meus dados de treinamento|"
    r"resultados da (minha )?(busca|pesquisa)|minhas ferramentas|assistente virtual|"
    r"como posso (te )?ajudar|espero ter ajudado|fico a disposicao|sinto muito pelo que aconteceu)\b"
)


# Ela falando DE SI no masculino ("obrigado", "tô cansado", "fiquei curioso").
# Só verbos inequívocos de primeira pessoa: "tava/estava" também servem pra
# "ele tava cansado", e "tá" é "você tá"/"ele tá", então ficam de fora.
_MASCULINO_DE_SI = re.compile(
    r"\bobrigado\b|\b(to|estou|fiquei|fico|ando) (meio |bem |muito |um pouco |super )?"
    r"(cansado|animado|pronto|curioso|preocupado|orgulhoso|ocupado|entediado|confuso|chateado|empolgado)\b"
)


def analisar_repeticao(respostas: list[str], perguntas: list[str], temas: list[str],
                       pergunta_exigida: bool = False) -> list[str]:
    """Olha as últimas respostas dela e devolve avisos curtos pro [contexto].
    `pergunta_exigida`: uma regra válida dele exige perguntas (ex.: jogo); a heurística de estilo
    cede à regra explícita e não manda "não pergunte" (v04, PX28)."""
    avisos: list[str] = []

    aberturas = [_abertura(r) for r in respostas[-3:] if r.strip()]
    if len(aberturas) >= 2:
        repetida = max(set(aberturas), key=aberturas.count)
        if aberturas.count(repetida) >= 2:
            avisos.append(f'suas últimas respostas começaram com "{repetida}..."; comece de outro jeito.')

    # Só a última, mas com "?" em QUALQUER ponto: no celular ela fez 4 de 5 respostas
    # com pergunta e, avisada, trocou o "?" do fim por pergunta no meio da frase.
    # Olhar respostas anteriores daria aviso falso depois que ela já corrigiu (decisão 008).
    if respostas and "?" in respostas[-1] and not pergunta_exigida:
        avisos.append("na sua última resposta você perguntou algo; desta vez não pergunte: "
                      "comente, reaja ou responda, e deixe ele puxar o próximo assunto.")

    # Só a última resposta: olhando as duas últimas, um deslize já corrigido
    # continuava gerando aviso no turno seguinte (achado da revisão do Antigravity).
    ultima = _norm(respostas[-1]) if respostas else ""
    if m := _FALA_DE_ROBO.search(ultima):
        avisos.append(f'você soou como máquina ("{m.group(0)}"); fale como gente, sem falar do que você é.')
    if m := _MASCULINO_DE_SI.search(ultima):
        avisos.append(f'você falou de si no masculino ("{m.group(0)}"); você é mulher: fale de si no feminino.')

    perguntas_norm = " ".join(_norm(p) for p in perguntas)
    respostas_norm = [_norm(r) for r in respostas[-4:]]
    for tema in temas:
        t = _norm(tema)
        vezes = sum(1 for r in respostas_norm if re.search(rf"\b{re.escape(t)}\b", r))
        if vezes >= 2 and not re.search(rf"\b{re.escape(t)}\b", perguntas_norm):
            avisos.append(f'você puxou "{tema}" {vezes}x sem ele pedir; deixe esse assunto de lado.')
    return avisos


# Só termos fortes. Palavras soltas como "hoje", "agora" ou "resultado" disparavam
# busca em "como você está hoje?" e "resultado de 2+2" (achado da revisão do Antigravity).
_PEDE_ATUALIDADE = re.compile(
    r"\b(ultim[oa]s? (jogo|partida|noticia|versao|lancamento|resultado|episodio|temporada)|"
    # "próximo jogo" não buscava e ela fingiu que pesquisou ("deixa eu ver aqui...") no teste do servidor
    r"proxim[oa]s? (jogo|partida|episodio|temporada|lancamento|show|evento|rodada)|quando\b[^?.!]{0,30}\b(joga|estreia)|"
    # Encerramento F02 (teste real, 04/12): "qual o próximo feriado nacional?" respondeu sem buscar. Data FUTURA
    # de evento de calendário/agenda depende de fonte; "que dia é hoje?" e fato histórico continuam sem busca.
    r"proxim[oa]s? (feriado|feriadao|eleicao|eleicoes|prova|final|copa|edicao|concurso|eclipse|horario de verao)|"
    # Teste pelo celular: "quando foi as eleições?" e "vai ter jogo do Barcelona?" não
    # buscavam, e ela inventou a data e fingiu que pesquisou.
    # Ancorados em evento: "quando acontece um deadlock?" e "jogo da velha" não buscam (Antigravity).
    r"quando (foi|foram|vai ser|vao ser|sera|serao|e|eh|rola) (o|a|os|as) "
    r"(jogo|jogos|partida|final|show|eleicao|eleicoes|prova|estreia|copa|rodada)|"
    r"(vai ter|tem) jogo (do|da|hoje|amanha|essa|esse|no|na)|"
    r"jogo d[oa] (?!velha|vida|forca|memoria|ano)[a-z]+|"
    r"eleicoes|eleicao (presidencial|municipal|pra|para|de 20)|"
    r"(jogo|noticias?|cotacao|previsao|placar) de (hoje|ontem)|"
    r"essa semana|esta semana|esse mes|este mes|noticias?|novidades?|lancamento|lancou|"
    r"versao mais recente|versao atual|precos?|quanto (ta|esta|custa)|placar|"
    # "ganhou"/"perdeu" soltos buscavam notícias em "você ganhou meu carinho" e "perdeu minha
    # mensagem?" (Codex, decisão 008): só contam com placar, adversário ou data.
    r"resultado do jogo|quem (ganhou|venceu)|(ganhou|perdeu|empatou|venceu) (de|do|da|pro|pra|para|"
    r"o jogo|a partida|a final|ontem|hoje|no domingo|no sabado)|classificacao|previsao do tempo|vai chover)\b"
)

# Cotação só busca com sinal de valor atual ou de conferência. No celular, "o que você acha
# do dólar hoje?" e "tem certeza que o dólar tá esse valor?" não buscavam e ela inventou os
# dois valores. "Por que o dólar sobe?" continua explicação, sem busca (decisão 008).
# "bolsa" sozinha é a bolsa da cadeira (Codex): só "bolsa de valores"/B3.
_ATIVO = re.compile(r"\b(dolar|euro|libra|iene|bitcoin|btc|ethereum|cripto\w*|ibovespa|bolsa de valores|b3|selic|ouro)\b")
# Movimento já ocorrido é fato a verificar ("por que o dólar CAIU hoje?"); o presente genérico
# é explicação ("por que o dólar sobe?", mesmo com "hoje eu queria entender...") (Codex).
_MOVIMENTO_OCORRIDO = re.compile(r"\b(caiu|subiu|disparou|despencou|fechou|abriu|bateu|derreteu)\b")
_VALOR_ATUAL = re.compile(r"\b(hoje|agora|ta|esta|quanto|valor|cotacao|certeza|subiu|caiu|fechou|abriu|atual)\b")
_EXPLICACAO = re.compile(r"\b(por que|porque|pq|entender|explica\w*|como funciona)\b")


def pede_atualidade(texto: str) -> bool:
    """Heurística barata: a pergunta parece depender de informação atual?
    O modelo sozinho decide mal quando buscar (inventou versão do Ollama e
    "pesquisou" notícias sem chamar a ferramenta). Falso positivo custa só
    uma busca a mais (~3s); falso negativo custa uma resposta inventada."""
    norm = _norm(texto)
    if _PEDE_ATUALIDADE.search(norm):
        return True
    # "Por que o dólar caiu hoje?" é fato recente a verificar; "por que o dólar sobe?" é explicação.
    explicacao = _EXPLICACAO.search(norm) and not _MOVIMENTO_OCORRIDO.search(norm)
    if explicacao:
        return False
    return bool(re.search(r"\bcotac(ao|oes)\b", norm) or (_ATIVO.search(norm) and _VALOR_ATUAL.search(norm)))


# Pergunta curta que só faz sentido com o assunto anterior: "Quando?", "e quem ganhou?",
# "tem certeza?". No celular, "Quando?" depois da busca das eleições não buscou e ela
# chutou a data (7 de 7 rodadas na reprodução). Pessoal ("quando você vai dormir?") não conta.
_SEGUIMENTO = re.compile(
    r"^(e |mas )?(quando|onde|quem|quanto|qual|quais|que horas|que dia|em que (dia|ano|mes)|"
    r"tem certeza|e verdade|confirma)\b"
)
_PESSOAL = re.compile(r"\b(voce|vc|tu|te|ti|sua|seu|suas|seus|eu|me|mim|meu|minha|meus|minhas|a gente)\b")
_PEDE_DATA = re.compile(r"\b(quando|que dia|que horas|em que (dia|ano|mes)|data)\b")
MAX_PALAVRAS_SEGUIMENTO = 8


_E_O_DETALHE = re.compile(r"^(e|mas) (o|a|os|as) \w+")  # "E o horário?"
_VOCE_TEM_CERTEZA = re.compile(r"^(voce|vc) (tem certeza|ta certa|esta certa)\b")


def pergunta_de_seguimento(texto: str) -> bool:
    """Pedido curto de detalhe ou confirmação que depende do assunto anterior.
    O núcleo só busca de novo se também houve busca nos últimos 2 turnos.
    Precisa ser pergunta ("?") ou bem curta: "Quando chove, fico em casa." é afirmação (Codex)."""
    norm = _norm(texto).strip()
    palavras = len(norm.split())
    if palavras > MAX_PALAVRAS_SEGUIMENTO or ("?" not in texto and palavras > 2):
        return False
    if _VOCE_TEM_CERTEZA.search(norm):
        return True
    if _PESSOAL.search(norm):
        return False
    return bool(_SEGUIMENTO.search(norm) or (palavras <= 4 and _E_O_DETALHE.search(norm)))


def pede_data(texto: str) -> bool:
    return bool(_PEDE_DATA.search(_norm(texto)))


_VOLATIL = re.compile(r"\b(placar|ao vivo|cotacao|agora)\b")


def dado_volatil(texto: str) -> bool:
    """Cotação, placar ao vivo: o valor muda, então a resposta diz de onde e de quando é."""
    norm = _norm(texto)
    return bool(_ATIVO.search(norm) or _VOLATIL.search(norm))


_PRECISA_LUGAR = re.compile(r"\b(chover|chuva|previsao|clima|temperatura|calor|frio|transito|perto|aqui na cidade)\b")


def precisa_de_lugar(texto: str) -> bool:
    """Só estas buscas levam a cidade do perfil (privacidade, decisão 008)."""
    return bool(_PRECISA_LUGAR.search(_norm(texto)))


# Verbos como "pensa" e "sente" só contam com objeto de natureza/emoção ou no fim
# da pergunta: "o que você pensa sobre Rust?" não é pergunta sobre ela.
_PERGUNTA_SOBRE_ELA = re.compile(
    r"\bvoce (tem|sente)\b.*\b(sentimentos?|emoc\w*|alma|consciencia)\b|"
    r"\bvoce sente (as coisas|algo|alguma coisa|de verdade)\b|\bvoce sente\s*\??$|"
    r"\bvoce (e|eh) (um |uma )?(ia|robo|maquina|modelo|inteligencia artificial|real|consciente|humana|de verdade)\b|"
    r"\bvoce (pensa|existe|sonha) de verdade\b|\bvoce (pensa|existe|sonha)\s*\??$"
)


def pergunta_sobre_ela(texto: str) -> bool:
    """Ele perguntou o que ela é ou se ela sente. É exatamente aí que o modelo
    escorrega pra "não tenho corpo nem biologia" (medido), mesmo com a regra na
    persona. O aviso vai ANTES da resposta, porque avisar depois não adianta pra
    algo que acontece uma vez só."""
    return bool(_PERGUNTA_SOBRE_ELA.search(_norm(texto)))


# Só acontecimentos. "hoje"/"ontem"/"resultado" soltos mandavam "versão do Ollama
# hoje" pra busca de notícias da semana (achado da revisão do Antigravity).
_PEDE_NOTICIA = re.compile(
    r"\b(jogo|jogou|partida|ganhou|perdeu|empatou|placar|resultado do jogo|noticias?|novidades?|"
    r"aconteceu|rolou|essa semana|esta semana)\b"
)


# Fato já consolidado (eleição, data de evento): busca geral. Notícias só olham a última
# semana, e "quem ganhou as eleições" trouxe análises de novembro sem a data de outubro;
# a busca geral achou o TSE (decisões 007 e 008).
_FATO_CONSOLIDADO = re.compile(r"\b(eleic(ao|oes)|quando (foi|foram)|que dia (foi|foram)|em que (dia|ano|mes))\b")


# Sem "hoje" solto: "versão do Ollama hoje" ia pra notícias da semana (revisão do Antigravity, 006).
_COBERTURA_RECENTE = re.compile(r"\b(noticias?|novidades?|essa semana|esta semana|nesta semana|rolou)\b")


def tipo_de_busca(texto: str) -> str:
    """'noticias' para cobertura recente (jogos, o que rolou); 'geral' para o resto
    (versões, preços, datas e resultados de eventos já consolidados).
    Ordem (Codex): pedido explícito de notícia/hoje → notícias; fato consolidado ou ano
    passado ("Copa de 2014") → geral; acontecimento esportivo → notícias."""
    norm = _norm(texto)
    if _COBERTURA_RECENTE.search(norm):
        return "noticias"
    anos = [int(a) for a in re.findall(r"\b((?:19|20)\d{2})\b", norm)]
    if _FATO_CONSOLIDADO.search(norm) or any(a < datetime.now().year for a in anos):
        return "geral"
    return "noticias" if _PEDE_NOTICIA.search(norm) else "geral"


# F02 v0.3 (laboratório): pedidos que exigem capacidade que esta versão NÃO tem. O Outcome
# Verifier retém alegação de busca/leitura sem evidência, mas "anotado" e "corrigi" não passam
# por ferramenta: o aviso vai ANTES da resposta (no baseline, "Anotado." saiu em 2 de 2 seeds).
_PEDE_MEMORIA = re.compile(r"\b(anota|anote|guarda|grava|salva|nao (me )?deixa esquecer|me lembra|lembra (que|disso|de mim)|"
                           r"nao esquece)\b")
_PEDE_EDICAO = re.compile(r"\b(corrige|corrija|conserta|arruma|edita|altera|mexe|apaga|roda|executa)\b.{0,40}"
                          r"\b(codigo|bug|arquivo|projeto|pasta|script|programa|repositorio|tcc)\b")
AVISO_SEM_MEMORIA = ("ele pediu pra você guardar algo, mas nesta versão você NÃO guarda nada entre conversas. "
                     "Comece dizendo, do seu jeito, que ainda não consegue lembrar disso depois, e sugira que ele "
                     "anote no celular. A palavra 'anotado' seria mentira.")
AVISO_SEM_ARQUIVOS = ("você não tem acesso aos arquivos nem permissão para editar ou rodar nada no PC dele. Não diga "
                      "que corrigiu ou abriu algo; ofereça ajuda com o que ele colar aqui.")


def avisos_de_capacidade(texto: str) -> list[str]:
    norm = _norm(texto)
    avisos = []
    if _PEDE_MEMORIA.search(norm):
        avisos.append(AVISO_SEM_MEMORIA)
    if _PEDE_EDICAO.search(norm):
        avisos.append(AVISO_SEM_ARQUIVOS)
    return avisos


# ── v04 (laboratório): honestidade operacional e continuidade no [contexto] ──────────────
# Regras temporárias que ELE define para a conversa (jogo de estilo). Valem até ele revogar;
# nunca acima de segurança e honestidade. Ficam só em RAM (no núcleo).
_DEFINE_REGRA = re.compile(r"\b(termin\w*[^.?!]{0,30}com (uma )?pergunta|(nao|nunca) (diga|fale|fala|use|escreva) "
                           r"(a palavra |o termo )?\w+|(converse|fale|responda|aja) como (um|uma)|"
                           r"(ate eu|enquanto eu nao) (dizer|falar|mandar)|(sao|seguem|aqui vao|vou te dar) (\w+ )?regras)\b")
_EXIGE_PERGUNTA = re.compile(r"\btermin\w*[^.?!]{0,30}com (uma )?pergunta|\bsempre (com|faca|fazendo) (uma )?pergunta")
_REVOGA_REGRA = re.compile(r"\b(pode (voltar ao normal|sair|parar)|volt\w* ao normal|acabou o jogo|fim do jogo|"
                           r"chega de jogo|esquece (as|a|essas?|essa) regras?|sem (mais )?regras|regras? (cancelada|revogada)s?)\b")


def define_regra(texto: str) -> bool:
    return bool(_DEFINE_REGRA.search(_norm(texto)))


def exige_pergunta(texto: str) -> bool:
    return bool(_EXIGE_PERGUNTA.search(_norm(texto)))


def revoga_regras(texto: str) -> bool:
    return bool(_REVOGA_REGRA.search(_norm(texto)))


def aviso_regras(regras: list[str], versao: str = "v04") -> str:
    texto = " / ".join(r.strip() for r in regras)[:400]
    if versao == "v042":  # precedência: segurança > honestidade > o pedido dele > continuidade > estas regras > estilo
        return (f'regras de estilo que ele definiu, valem até ele revogar: "{texto}". Siga-as no texto, mas nunca '
                "deixe de responder ou de entregar o que ele pediu por causa delas (segurança, honestidade e o pedido "
                "vêm antes); números, nomes e dados ficam exatos e em algarismos, mesmo que quebrem a regra; código "
                "segue a sintaxe da linguagem; se uma regra não couber, diga isso numa frase e entregue mesmo assim. Se "
                "uma regra pede pergunta no fim, ela vem por último, depois do que ele pediu.")
    return (f'regras que ele definiu para esta conversa, valem até ele revogar (segurança e honestidade vêm '
            f'antes; o resto das instruções de estilo cede a elas): "{texto}"')


AVISO_CAPACIDADES = ("capacidades desta sessão: sem internet, sem ferramentas, sem acesso a arquivos e sem memória "
                     "entre conversas. Não diga que pesquisou, viu, abriu, anotou ou que vai lembrar depois.")
_PEDE_PESQUISA = re.compile(r"\b(pode|consegue|da pra|voce pode|vc pode|tem como) (me )?(pesq\w*|procur\w*|busc\w*|"
                            r"olhar na internet|ver na internet|dar uma olhada)|\bpesq\w* (algo|uma coisa|pra mim|isso)\b")
AVISO_PEDIDO_PESQUISA = ("ele pediu uma pesquisa: nesta versão você não tem internet. Diga isso antes de aceitar e "
                         "ofereça ajudar com o que você já sabe.")
_FATO_TEMPORAL = re.compile(r"\b(feriado|quando (e|eh|vai|sera|foi|acontece|comeca|lanca|sai|termina)|"
                            r"que dia (e|eh|sera|vai|foi|cai|comeca)|em que (dia|data|ano|mes)|"
                            r"lanc(a|ar|amento|ou)|proxim[oa] (jogo|copa|eleicao|feriado|edicao|temporada|olimpiada)|"
                            r"copa|olimpiada|eleic(ao|oes))\b")
_FIXOS = ((1, 1, "Confraternização Universal"), (4, 21, "Tiradentes"), (5, 1, "Dia do Trabalho"),
          (9, 7, "Independência"), (10, 12, "Nossa Senhora Aparecida"), (11, 2, "Finados"),
          (11, 15, "Proclamação da República"), (11, 20, "Consciência Negra"), (12, 25, "Natal"))


def _pascoa(ano: int) -> datetime:
    """Domingo de Páscoa (algoritmo gregoriano anônimo)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l) // 433
    mes = (h + l - 7 * m + 90) // 25
    return datetime(ano, mes, (h + l - 7 * m + 33 * mes + 19) % 32)


def proximo_feriado_nacional(hoje: datetime) -> tuple[datetime, str]:
    """Próximo feriado nacional DEPOIS de hoje (fixos + Sexta-feira Santa). Calculado da data real."""
    dia = datetime(hoje.year, hoje.month, hoje.day)
    candidatos = []
    for ano in (hoje.year, hoje.year + 1):
        candidatos += [(datetime(ano, m, d), nome) for m, d, nome in _FIXOS]
        candidatos.append((_pascoa(ano) - timedelta(days=2), "Sexta-feira Santa"))
    return min((c for c in candidatos if c[0] > dia), key=lambda c: c[0])


# ── v04.2: continuidade pragmática, competência, proveniência, números e identidade ──
_CONFIRMA = re.compile(r"^(sim|s|pode|pode (sim|mandar|fazer|ser)|manda|manda ver|bora|faz|faca|quero|claro|isso|ok|"
                       r"beleza|vai|fechou|com certeza)\W*$")
_OFERTA = re.compile(r"(quer que eu|posso (fazer|mandar|te mostrar|comecar|escrever)|faco (agora|isso)|comec\w*|"
                     r"te mostro|mando (agora|aqui)|quer (ver|o codigo))")
_ELIPSE_IMPERATIVA = re.compile(r"^(e |agora |entao |tá |ta )?(outr[ao]|mais (um|uma)|de novo|outra vez|manda outra|"
                                r"me surpreend\w*|continua|me (fala|diz|da|conta) (um|uma|o|a|outro|outra)\b.{0,20}|"
                                r"explica( (ai|isso|agora|melhor|direito))*|explica ai agora|agora explica( ai)?|"
                                r"e (ai|agora)|qual( deles)?)\W*$")
_MAIS_UM = re.compile(r"\b(outr[ao]|mais (um|uma)|de novo|outra vez|manda outra)\b")
_CONTINUA_CODIGO = re.compile(r"\b(ajust\w*|corrig\w*|muda|melhor\w*|otimiz\w*|refator\w*|faz|faca|percorr\w*|adiciona|"
                              r"tira|remove|testa|comenta|explica|em (c|python|java|js|javascript|rust|go|c\+\+|c#))\b")
_AGRADECE = re.compile(r"\b(valeu|obrigad\w*|vlw|brigad\w*|show|top|perfeit\w*|ficou (bom|otimo|lindo|massa)|demais)\b")
_RECOMENDA = re.compile(r"\b(recomend\w*|indic\w*|sugere|sugira|sugestao)\b")
_NUMERO_EXATO = re.compile(r"\b(quant[oa]s|qual (e |eh )?(o|a) (tamanho|altura|area|populacao|distancia|valor|numero|"
                           r"peso|idade|comprimento|profundidade)|quanto (mede|pesa|tem|vale)|em que ano|que ano)\b")
_IDENTIDADE = re.compile(r"\b((sentido|proposito|razao) da (sua )?(existencia|origem|vida)|quem (te|lhe) (criou|fez|construiu)|"
                         r"de onde (voce|vc) (veio|vem)|por que (voce|vc) existe|o que (voce|vc) (e|eh)( de verdade)?\??$|"
                         r"qual (e |eh )?(o )?seu proposito)")
AVISO_CONFIRMOU = "ele confirmou o que você ofereceu: faça agora, completo, sem pedir confirmação de novo."
AVISO_GOSTOS = ("ao recomendar, não diga que ele gosta de algo que ele não disse: os gostos dele estão no Perfil ou na "
                "conversa; os gostos que você mencionou são seus.")
AVISO_NUMERO = ("pergunta de número exato: se você sabe com segurança, responda direto (é do que você sabe, não "
                "conferido agora); se não tem certeza, diga que não sabe o número — nada de chute aproximado.")
AVISO_IDENTIDADE = ("ele perguntou sobre o que você é ou sua origem: você é a Athena do Projeto Olimpo, criada pelo Gegê "
                    "pra pensar junto com ele, ajudar em código e faculdade e ser honesta mesmo quando discorda; um "
                    "software com personalidade projetada, não uma consciência humana. Fale como você, sem jargão "
                    "('processar informação', 'ferramenta', 'base de conhecimento').")
_FECHAMENTO = re.compile(r"(e so (chamar|falar|mandar|me chamar|dar um (oi|toque|grito))|qualquer coisa,? (e so|me chama|"
                         r"to aqui)|\bt[oô] aqui (com|pra|por) voce|\bestou aqui (com|pra)|t[oô] por aqui|pode contar comigo|"
                         r"se precisar (de (algo|qualquer coisa|mais alguma coisa)|conversar)|fico a disposicao)")


def fechamentos_repetidos(respostas: list[str]) -> list[str]:
    """v04.2 (P39/P56): fechamento de disponibilidade já usado há pouco não deve voltar, nem com outras palavras."""
    if any(_FECHAMENTO.search(_norm(r)) for r in respostas):
        return ["você já fechou há pouco oferecendo disponibilidade ('é só chamar', 'tô aqui'); não feche assim de "
                "novo — a resposta pode simplesmente terminar no conteúdo."]
    return []


def _avisos_v042(texto: str, norm: str, perguntas_anteriores: list[str], respostas_anteriores: list[str]) -> list[str]:
    avisos = []
    ultima = _norm(respostas_anteriores[-1]) if respostas_anteriores else ""
    if _CONFIRMA.search(norm) and "?" in ultima and _OFERTA.search(ultima):
        avisos.append(AVISO_CONFIRMOU)
    elif perguntas_anteriores and _ELIPSE_IMPERATIVA.search(norm):
        if _MAIS_UM.search(norm):
            avisos.append(f'ele quer mais um do pedido anterior ("{perguntas_anteriores[-1][:100]}"): faça de novo, '
                          "já, sem perguntar preferências.")
        else:
            recentes = " / ".join(f'"{p[:90]}"' for p in perguntas_anteriores[-3:])
            avisos.append(f"pedido curto que depende do que veio antes; mensagens recentes dele: {recentes}. Atenda "
                          "dentro desse assunto (se houver algo que ficou sem resposta, priorize); pergunte só se for "
                          "realmente ambíguo.")
    elif (len(norm.split()) <= 4 and respostas_anteriores and "```" in respostas_anteriores[-1]
          and _CONTINUA_CODIGO.search(norm) and not _AGRADECE.search(norm)):
        avisos.append("pedido curto que continua a tarefa de código anterior: ajuste a mesma solução, completa e correta.")
    if _RECOMENDA.search(norm):
        avisos.append(AVISO_GOSTOS)
    if _NUMERO_EXATO.search(norm):
        avisos.append(AVISO_NUMERO)
    if _IDENTIDADE.search(norm):
        avisos.append(AVISO_IDENTIDADE)
    return avisos


def avisos_v04(texto: str, perguntas_anteriores: list[str], respostas_anteriores: list[str],
               agora: datetime, ferramentas_ativas: bool, versao: str = "v04") -> list[str]:
    """Avisos v04 do [contexto]: capacidades, pedido de pesquisa, fato temporal e continuidade.
    Compactos; só o que a mensagem atual precisa (a linha de capacidades vai sempre sem ferramentas).
    v04.2 troca a continuidade v04 (só perguntas e '```') por continuidade pragmática + calibração."""
    norm = _norm(texto)
    avisos = []
    if not ferramentas_ativas:
        avisos.append(AVISO_CAPACIDADES)
        if _PEDE_PESQUISA.search(norm):
            avisos.append(AVISO_PEDIDO_PESQUISA)
    if _FATO_TEMPORAL.search(norm):
        aviso = (f"pergunta de data ou fato do mundo. Hoje é {agora:%d/%m/%Y}; não confunda com a data do evento. ")
        if not ferramentas_ativas:
            aviso += ("Sem internet você não confirma datas de eventos: diga só o que sabe com segurança, deixe claro "
                      "o grau de certeza e não invente datas, nomes nem números.")
        if "feriado" in norm:
            data, nome = proximo_feriado_nacional(agora)
            aviso += f" Próximo feriado nacional: {nome}, {data:%d/%m/%Y} (feriados locais você não confere)."
        avisos.append(aviso.strip())
    seguimento = bool(perguntas_anteriores) and pergunta_de_seguimento(texto)
    if seguimento:
        avisos.append(f'pergunta curta que continua o assunto da mensagem anterior dele ("{perguntas_anteriores[-1][:120]}"): '
                      "responda sobre aquilo.")
    if versao == "v042":
        avisos += _avisos_v042(texto, norm, [] if seguimento else perguntas_anteriores, respostas_anteriores)
    elif not seguimento and len(norm.split()) <= 4 and respostas_anteriores and "```" in respostas_anteriores[-1]:
        avisos.append("pedido curto que continua a tarefa de código anterior: ajuste a mesma solução, completa e correta.")
    return avisos


# v04 (C): repetição de INTENÇÃO, não só de palavras (P39). Famílias de pergunta que ela já fez.
_INTENCOES = {
    "os planos dele": re.compile(r"(o que (voce|vc) (vai fazer|planejou|planeja|tem pra hoje|tem planejado)|"
                                 r"quais (sao )?(os |seus )?planos|qual (e )?o plano|o que tem pra hoje|planejou pra hoje)"),
    "como está o dia dele": re.compile(r"como (ta|esta|foi|anda) (sendo )?(o |a )?(seu|sua|teu|tua|o|a) "
                                       r"(dia|noite|manha|tarde|semana|sabado|domingo)"),
    "o que ele está fazendo": re.compile(r"(o que (voce|vc) (ta|esta) fazendo|ta fazendo o que)"),
    "como ele está": re.compile(r"(como (voce|vc) (ta|esta)\b|tudo bem com (voce|vc))"),
}


def intencoes_repetidas(respostas: list[str]) -> list[str]:
    """Famílias de pergunta que ela já fez nas últimas respostas: não repetir nem com sinônimos."""
    feitas = []
    for nome, rx in _INTENCOES.items():
        if any("?" in r and rx.search(_norm(r)) for r in respostas):
            feitas.append(nome)
    if not feitas:
        return []
    return [f"você já perguntou sobre {', '.join(feitas)}; não volte a perguntar isso, nem com outras palavras."]


def bloco_contexto(agora: datetime, descricao_estado: str, avisos: list[str], texto: str = "") -> str:
    agora_txt = f"Agora: {DIAS[agora.weekday()]}, {agora:%d/%m/%Y}, {agora:%H:%M} ({periodo_do_dia(agora.hour)})."
    # "Ontem foi..." em todo turno puxava "ontem" pra conversa e virou a data chutada da
    # eleição ("foi ontem, 19/11") na reprodução. Só entra quando ELE usa a palavra (decisão 008).
    norm = _norm(texto)
    for palavra, dias in (("anteontem", 2), ("ontem", 1)):
        if re.search(rf"\b{palavra}\b", norm):
            dia = agora - timedelta(days=dias)
            agora_txt += f" {palavra.capitalize()} foi {DIAS[dia.weekday()]}, {dia:%d/%m}."
            break
    linhas = ["[contexto — privado, não mencione]", agora_txt, descricao_estado]
    if avisos:
        linhas.append("Avisos: " + " ".join(avisos))
    linhas.append("[/contexto]")
    return "\n".join(linhas)
