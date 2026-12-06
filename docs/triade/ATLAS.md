# Operação Atlas — simplificação arquitetural (06/12/2026)

Ferramenta: `scripts/atlas/analise_estatica.py` (só biblioteca padrão; reexecutável). Critério da operação:
implementar só o que tem benefício DEMONSTRÁVEL e equivalência verificável; não refatorar por estética código
homologado ou congelado em pacote de auditoria (mudar nele exige reauditoria paga).

## 1. Medido
- 613 funções em `athena/`; **nenhum ciclo de importação** (agora garantido por teste, com mutação).
- Maiores: `nucleo._turno` 277 linhas / 99 ramificações / aninhamento 6; `servidor.criar_app` 263 (o `ws` 139);
  `ariadne.decidir_tarefa` 94/55; `privacidade.decidir_captura` 90/52; `lexico.analisar` 77/37;
  `ferramentas._ler_texto` aninhamento 7; `terminal._loop` aninhamento 9.
- Sem uso aparente: 5 constantes (`autoconhecimento.SAUDES`, `candidata.PERFIL_REAL`, `presenca.SESSOES/FASES`,
  `voz.ESTADOS_VOZ`). Nenhuma função de produção sem uso.
- Duplicação real: **seis fontes de verdade sobre capacidades** (ARG-36); dois carregadores do script de backup
  (`admin`, `prealfa`).

## 2. Oportunidades classificadas
| # | Oportunidade | Benefício | Risco | Alcance | Revalidação | Decisão |
|---|---|---|---|---|---|---|
| 1 | Registro único de capacidades (identidade canônica; homologação, disponibilidade, efeito e evidência explícitos) | alto: já causou ARG-14 e ARG-34 | médio (confundir homologação com permissão) | autoconhecimento, candidata, prealfa, prompt, núcleo, verificador | **alta** (núcleo + verificador = reauditoria) | **proposta**; começar por uma matriz em TESTES que cruza as seis fontes |
| 2 | Dividir `_turno` em fases nomeadas | médio (leitura) | **alto** (ordem de operações sensível: sanitizar → verificar → liberar) | núcleo | alta | **não fazer** sem mudança funcional (Claude e Codex) |
| 3 | Extrair o handler `ws` de `criar_app` | médio | médio (sessões, trava, eventos) | servidor | alta | idem |
| 4 | Carregador único do backup | baixo (uma edição em vez de duas) | baixo | admin, prealfa | média (P2-final parte B) | **proposta** para depois do P2-final |
| 5 | Manutenção de memória decidida uma vez (`_manter`) | desconhecido (ganho de tempo não medido) | médio | núcleo, privacidade | alta | proposta, só com medição |
| 6 | Remover as 5 constantes | ~nulo | baixo | 4 módulos (3 congelados) | baixa | **não fazer**: 2 documentam vocabulário/API pública; 3 estão em pacote congelado |
| 7 | Testes redundantes | — | — | — | — | a suíte roda em ~90 s; nenhum teste foi apontado como redundante com evidência; regressões da Argos são intencionais (uma por achado) |

## 3. Resultado
Nenhuma simplificação de produção implementada: as que têm benefício real tocam núcleo/servidor/verificador
(congelados) e as localizadas não têm benefício demonstrável. **Resultado neutro registrado**; o ganho desta frente
é a ferramenta reexecutável e a garantia estrutural "sem ciclo de importação".
