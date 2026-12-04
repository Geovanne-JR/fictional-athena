"""F04.0 — roteiros SINTÉTICOS de eventos (formato do WebSocket) para o protótipo do HUD. Nada aqui vem de
conversa real; nomes, consultas e links são fictícios (domínios reservados .example). Os ambíguos e
incompletos são o teste decisivo: o HUD precisa mostrar incerteza sem completar a história."""

CAPACIDADES_LAB = {"tipo": "capacidades", "dado": {"busca": "laboratorio", "memoria_captura": True,
                                                    "memoria_recuperacao": False, "microfone": False, "tela": False}}
FONTES = [{"ref": 1, "titulo": "Time A vence por 2 a 1", "site": "esporte.example", "url": "https://esporte.example/jogo",
           "publicada_em": "2026-12-03", "consultado_em": "2026-12-04", "origem": "resultado_de_busca",
           "pagina_aberta": False},
          {"ref": 2, "titulo": "Resumo da rodada", "site": "noticias.example", "url": "https://noticias.example/rodada",
           "publicada_em": "", "consultado_em": "2026-12-04", "origem": "resultado_de_busca", "pagina_aberta": False}]


def _ev(tipo, dado=None, **extra):
    return {"tipo": tipo, "dado": dado, **extra}


def _memoria(operacao, desfecho, motivo=""):
    return _ev("desfecho", {"nome": "memoria", "desfecho": desfecho, "motivo": motivo, "operacao": operacao})


ROTEIROS = {
    "busca_com_fontes": ("Pesquisa confirmada com duas fontes (páginas não abertas).", [
        CAPACIDADES_LAB, _ev("pronta", {"ocupada": False}), _ev("enviando"), _ev("inicio", {"turno": "t1"}),
        _ev("ferramenta", {"nome": "buscar_web"}),
        _ev("desfecho", {"nome": "buscar_web", "desfecho": "confirmado", "motivo": "", "efeitos": {"busca": 1, "dns": 1}}),
        _ev("pensamento"), _ev("texto", "(texto da resposta — não entra no quadro)"), _ev("texto", "(rodapé)"),
        _ev("fontes", FONTES), _ev("fim", {"resultado": "concluido"})]),
    "anotar": ("Anotação confirmada pelo armazém.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t2"}), _memoria("capturar", "confirmado"),
        _ev("texto", "Anotado."), _ev("fim")]),
    "ja_existia": ("Pedido de anotar algo que já estava anotado: nada novo gravado.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t3"}), _memoria("capturar", "confirmado", "ja_existia"),
        _ev("texto", "Isso já estava anotado."), _ev("fim")]),
    "esquecer_indeterminado": ("Esquecimento com erro: o núcleo não sabe se valeu.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t4"}), _memoria("esquecer", "pendente", "indeterminado"),
        _ev("texto", "Tentei, mas não consegui confirmar."), _ev("fim")]),
    "consulta": ("Consulta à memória: leitura, não gravação.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t5"}), _memoria("consultar", "confirmado"),
        _ev("texto", "(lista)"), _ev("fim")]),
    "recusa": ("Anotação recusada (tema sensível).", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t6"}), _memoria("capturar", "recusado", "tema_sensivel"),
        _ev("texto", "Não anotei."), _ev("fim")]),
    "ferramenta_sem_desfecho": ("O modelo pediu uma busca e não veio desfecho: sem confirmação de que a pesquisa aconteceu.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t7"}), _ev("ferramenta", {"nome": "buscar_web"}),
        _ev("texto", "(resposta)"), _ev("fim")]),
    "concorrencia": ("Outro envio durante um turno, evento atrasado de outro turno e evento duplicado.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t9"}), _ev("texto", "(início)", turno="t9", seq=1),
        _ev("ocupada"), _ev("desfecho", {"nome": "memoria", "desfecho": "confirmado", "operacao": "capturar"}, turno="t8"),
        _ev("aviso", "aviso repetido", turno="t9", seq=2), _ev("aviso", "aviso repetido", turno="t9", seq=2),
        _ev("fim", {"resultado": "concluido"})]),
    "queda_no_meio": ("A conexão cai no meio da resposta: conclusão desconhecida.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t10"}), _ev("pensamento"),
        _ev("texto", "(parcial)"), _ev("desconexao")]),
    "erro_de_ferramenta": ("A busca falhou e a resposta seguiu sem fontes.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t11"}), _ev("ferramenta", {"nome": "buscar_web"}),
        _ev("desfecho", {"nome": "buscar_web", "desfecho": "indisponivel", "motivo": "bloqueio_do_provedor"}),
        _ev("texto", "(resposta honesta)"), _ev("fim")]),
    "erro_do_turno": ("O turno terminou com erro do serviço.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t12"}), _ev("erro", {"escopo": "turno"})]),
    "tipo_desconhecido": ("Evento de um tipo futuro é ignorado.", [
        CAPACIDADES_LAB, _ev("pronta"), _ev("inicio", {"turno": "t13"}), _ev("novidade_futura", {"x": 1}),
        _ev("texto", "(resposta)"), _ev("fim")]),
}
