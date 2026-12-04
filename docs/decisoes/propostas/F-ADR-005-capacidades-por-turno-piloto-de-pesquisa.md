# F-ADR-005 (PROPOSTA) — Capacidades por turno e transporte restrito no piloto de pesquisa

**Estado:** proposta, não ratificada. Laboratório F02 (`fenix/f02-lab`), 29/11/2026 (revisada no mesmo dia com o transporte restrito). Depende de F-ADR-001 (portão único) e F-ADR-003 (contexto de turno e resultado tipado), ratificadas na F01.

## Problema
`[ferramentas] ativas` liga tudo ou nada: `esquemas()` expõe `status_do_pc`, `buscar_web` e `ler_pagina` juntos. O executor confere existência, argumentos e turno, não capacidade individual. O destino da busca é escolhido pelo ambiente (`TAVILY_API_KEY` → Tavily, com reserva no DuckDuckGo), e o enriquecimento lê páginas automaticamente. Um piloto "só busca textual" não pode ser expresso nem garantido. Além disso, o transporte do ddgs (primp, em Rust) resolve DNS, segue redirecionamentos e lê proxy por conta própria, fora do portão.

## Opções
1. **Filtrar só os esquemas** mostrados ao modelo. Barato, mas não é fronteira: chamada inesperada do modelo, a busca automática do núcleo, o enriquecimento e a reserva continuam passando.
2. **Estado global de política no módulo de rede.** Simples, mas repete o problema do estado global de privacidade que a F01 removeu, e vaza entre testes e instâncias.
3. **Política imutável no `ContextoTurno`** (escolhida). `PoliticaTurno` (capacidades, tipos de efeito, destinos, hosts de DNS, teto, rede real, referências, transporte simulado) é criada da config, entra no contexto em `abrir_turno` (inclusive no contexto fechado) e é conferida nas fronteiras que já existem: executor (`ferramentas.executar`), liberação (`rede.liberar_consulta`, `rede.liberar_url`), DNS (`rede.resolver`) e admissão de efeito (`rede._admitir`, `rede.tentativa`, `rede.tentativa_https`).

Para o transporte: (a) manter o ddgs e aceitar o residual; (b) isolar por firewall/VM (fora do código, configuração global); (c) **transporte restrito só no piloto** (escolhido): o portão resolve o host fixo e emite um `EnderecoBusca` selado com o IP validado; o cliente httpx conecta a esse IP com o nome aprovado no Host/SNI/certificado, sem proxy, sem redirecionamento, sem nova tentativa, com limites de bytes e prazo; parser local. Nenhuma dependência nova (httpx, certifi e lxml já instalados).

## Escolha e porquê
Opção 3 + transporte (c). Reaproveita as fronteiras da F01 sem componente novo; a política viaja com o turno e morre com ele; contexto fechado nunca amplia capacidades; `None` mantém a fundação idêntica (ddgs continua lá, a suíte da fundação passa sem alteração). A autorização continua vindo da config + fala do usuário; resultado de ferramenta nunca alimenta `abrir_turno`. DNS e requisição são efeitos admitidos e contam no teto.

## Limites (não prometer mais que isto)
- O IP aprovado vem do DNS do sistema; DNS e CA comprometidos ao mesmo tempo ficam fora do alcance.
- O comportamento real do provedor com este cliente não foi observado; desafio/recusa viram `INDISPONIVEL` (sem contorno).
- O que já começou não é cancelado ao encerrar o turno (no máximo uma requisição, dentro do prazo).
- Não protege contra código Python arbitrário no processo (mesmo limite da F01).

## Para ratificar
Auditoria de segurança (AGENTS.md: toca rede) do pacote único (H + política + fontes + transporte) e decisão do Gegê. Até lá, `rede_real = false`.
