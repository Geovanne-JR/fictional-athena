# F-ADR-001 — Política única de dados e portão de rede

**Data:** 2026-11-27 · **Status:** **VIGENTE** — ratificada em 28/11/2026 (decisão 009) · **Marco:** Fênix F01.1 · **Autor:** Claude Code (implementação) · **Decide:** Gegê

> Numeração provisória, conforme `ARQUITETURA_FENIX.md` §11. Não substitui nem reconstrói as ADRs 009/010 perdidas. Vira ADR numerada só depois da aprovação.

## Problema
Na base `dc4c8cd` a proteção das buscas (ADR 008) dependia de estado global (`_IDENTIFICADORES`, `_PEDIDO_ATUAL`) e só cobria `buscar_web`. Antes de qualquer mudança, 16 defeitos foram reproduzidos offline:
- `ler_pagina` mandava CPF e nome do perfil na URL, e o DNS era consultado com o documento no nome do host. A checagem de destino vinha antes de qualquer checagem de privacidade.
- Pedido explícito liberava CPF. Negação ("não pesquisa Fulano"), hipótese, retratação e palavra parcial ("pesquisador") também liberavam o nome.
- A autorização de um turno valia para chamadas diretas posteriores e para outra thread.
- Senha rotulada e chave de API saíam na consulta. Um número técnico de 11 dígitos era cortado como CPF.
- A mensagem de erro do transporte devolvia o argumento protegido ao modelo.

## Opções
1. **Remendar `proteger_consulta`** e chamá-la também em `ler_pagina`. Continua global, duplica regra por rota e não fecha DNS, redirecionamento nem enriquecimento.
2. **Privacy Core único + portão de rede com liberação selada** (escolhida).
3. **Classificador LLM decide o que sai.** Fica caro, não é determinístico e o modelo passaria a se autorizar, o que contraria P-1/D2.

## Escolha
- `athena/privacidade.py` separa quatro etapas: **reconhecer** (achados com posição, classe e chave de equivalência, sem guardar valor), **classificar** (PESSOAL < SEGREDO < RESTRITO), **autorizar** (`abrir_turno()` gera um `ContextoTurno` imutável) e **decidir** (`decidir_consulta` / `decidir_url`).
- `athena/rede.py` é o portão. Para consultas: Privacy Core → `ConsultaLiberada`. Para URLs: canonicalização com o parser do httpx → Privacy Core sobre várias vistas da URL (decodificada até 2×, `+` como espaço, host IDNA) → DNS → IP público → `UrlLiberada`. A ordem é deliberada: privacidade vem **antes** do DNS.
- Os transportes (Tavily, ddgs, HTTP) só aceitam o objeto selado (`rede.conteudo()` / `rede.destino_http()`). String crua ou liberação forjada levanta `ErroPortao`.
- Cada destino decide de novo: reserva do DuckDuckGo, consulta simplificada, cada salto de redirecionamento e cada URL de enriquecimento. A liberação de um destino não vale para outro. A URL pedida explicitamente pode conter dado pessoal, mas só ela, na forma canônica, e nunca restrito ou segredo.
- Sem contexto, com contexto fechado, com registro ausente ou com falha do reconhecedor, nada sai (falha fechada).
- `@ferramenta` passa a exigir `saida_externa=True/False` (D2). O executor descarta argumentos não declarados, de modo que o modelo não consegue injetar `ctx`.

## Garantias e limites (o que NÃO se promete)
- Restrito (CPF, título, RG/CNH/passaporte rotulados) e segredo (rotulado, credenciais conhecidas, cartão por Luhn, chaves do `.env`, valores vistos na sessão) nunca saem por ferramenta genérica, nem a pedido.
- O reconhecimento cobre as variantes testadas, não toda paráfrase. RG, CNH e passaporte só são reconhecidos quando vêm com rótulo. Texto de alta entropia sem rótulo não é tratado como segredo (evita bloquear SHA e IDs). Nome colado em URL (`fulanosilva`) não é detectado.
- **DNS rebinding:** o IP é validado no portão, mas o httpx resolve o nome de novo ao conectar. Continua sendo um limite conhecido (ADR 002). A correção candidata é conectar no IP validado com `Host` e `sni_hostname`, e precisa de validação ao vivo de TLS e redirecionamento.
- O ddgs abre as próprias conexões. O portão controla o conteúdo enviado, não os hosts que a biblioteca escolhe.
- Com proxy de ambiente (`HTTP(S)_PROXY`), quem resolve o nome é o proxy, e a checagem local de IP não cobre o que ele alcança.
- O gerador de consulta e a conversa usam o Ollama local (`cfg.host`). Ollama remoto está fora deste portão.
- Streaming, histórico HTTP e persistência **não** são cobertos por esta decisão (F01.2).

## Testes
`tests/test_privacidade.py` (94), `tests/test_portao_rede.py` (74), além da migração de `test_continuidade`, `test_ferramentas_web`, `test_tavily` e `test_datas` sem perder nenhuma asserção histórica. Critérios R05–R08 e R33 (parte de logs) da F01.

## Revisão pendente
O AGENTS.md exige o Bob em entrega que toque rede e segredos. A auditoria **não foi feita** e aguarda autorização de custo do Gegê. Teste verde não equivale a aprovação externa.

## Revisão r2 (27/11/2026, após o parecer independente do Codex)
O Codex bloqueou a passagem para F01.2. Correções feitas sem trocar o desenho:
- **DuckDuckGo é DuckDuckGo:** sem `backend`, o `ddgs 9.16.1` usa `auto` e espalha a consulta por Bing, Brave, Google, Yahoo, Yandex, Wikipedia e Grokipedia. Agora o backend é fixo (`duckduckgo`, hosts `html.duckduckgo.com` e `duckduckgo.com`) em texto e notícias. Se o motor não existir na versão instalada, a rota fecha, porque o ddgs cairia sozinho em `auto`. O ddgs registra esse motor com provedor "bing", que é o índice usado pelo DuckDuckGo, mas o host contatado é o do DuckDuckGo.
- **Liberação vinculada:** `ConsultaLiberada`/`UrlLiberada` com identidade por objeto. Cada uma é registrada ao ser emitida, com uma impressão do conteúdo, destino, turno e contexto. O consumo (`rede.conteudo(lib, ctx)` / `rede.destino_http(lib, ctx)`) exige a mesma liberação inalterada, o mesmo contexto (identidade) e turno vigente. Cópia, `dataclasses.replace`, alteração de campo, outro turno, contexto forjado e turno encerrado levantam `ErroPortao`. O núcleo encerra o contexto ao fim de cada resposta, e há expiração de segurança de 900 s. Isso não protege contra código Python arbitrário com acesso ao processo.
- **Proxy:** `trust_env=False` nos dois clientes httpx (Tavily e leitura de página). O ddgs lê `DDGS_PROXY`, e o `primp` (Rust) pode ler proxy do ambiente sem opção para desligar. Como o host é fixo, isso não abre rede interna, mas a consulta passaria pelo proxy do sistema. Fica registrado como limite.
- **Recusa × falha:** `Recusa.tipo` ∈ {privacidade, destino, operacional}. `dns_falhou` agora é falha (`falhou`), não recusa de privacidade. Destino não permitido não fala em proteção de dados.
- **Lexicon indisponível** fecha a rede do turno (R56); a conversa local segue.
- **Histórico HTTP** (`/api/historico`) devolve `disponivel: false` no modo protegido, e a página mantém o que já mostrou. O texto cru fica só na memória local.
- DNS rebinding continua sendo limite conhecido; o controle de destino interno não regrediu (testes `test_destino_interno_sem_regressao` e R06).

## Revisão r3 (27/11/2026, após a revisão diferencial da r2)
- **Vigência por tentativa:** `rede.tentativa(lib, ctx)` é o contrato único antes de CADA efeito externo: cada nova tentativa do DuckDuckGo, cada período da Tavily (semana → mês), cada salto HTTP, cada leitura de enriquecimento. O fallback para o DuckDuckGo e a consulta simplificada também passam por ele, porque emitem liberações novas. O contrato revalida a liberação e marca o início da tentativa sob a mesma trava de `Vigencia.encerrar()`. **Fronteira:** uma tentativa começa quando `iniciar_tentativa()` devolve verdadeiro; depois que `encerrar()` retorna, nenhuma nova começa. A que já começou não é cancelada retroativamente: termina e fica contada (`em_andamento_no_encerramento`). `ErroPortao` deixou de ser `RuntimeError`, para que os laços de reserva não o tratem como "tente de novo".
- **Provedor lógico × destino físico:** a liberação é para o provedor lógico (`tavily`, `duckduckgo`). O destino físico é o que o transporte contata: `api.tavily.com`, e `html.duckduckgo.com`/`duckduckgo.com` com o ddgs em `backend="duckduckgo"`. O ddgs rotula esse motor como provedor "bing" (o índice por trás do DuckDuckGo), mas a consulta só vai aos hosts do DuckDuckGo. Hosts internos de bibliotecas de terceiros não são verificados um a um; a garantia é o backend fixo e a rota fechada se o motor faltar.
- DNS rebinding e proxy lido pelo ddgs/primp continuam como limites registrados; TLS e transporte não foram redesenhados.

## Revisão r4 (27/11/2026) — admissão única de efeitos externos
`rede._admitir(ctx, tipo)` é a **única** porta de efeito externo: a consulta DNS (`liberar_url`), cada chamada de busca e cada requisição HTTP (`tentativa`). O efeito só começa se a vigência admitir sob a trava de `encerrar()`, então um encerramento entre a decisão de privacidade e a resolução já não deixa o DNS sair (achado do parecer). A verificação é **estrutural**: em todos os caminhos normais (DDG geral/notícias, Tavily, fallback, leitura, redirecionamento, enriquecimento), os testes exigem uma admissão ativa em cada primitiva de rede falsa e nenhuma primitiva depois do encerramento (`tests/test_f011_r4.py`).

## Revisão r5 (27/11/2026) — encerramento técnico
- A admissão do DNS está **dentro** de `rede.resolver(host, porta, ctx)`: chamada direta sem contexto de operação vigente não chega ao socket.
- `_admitir` exige um contexto de **operação** (`ctx.para_operacao()`, com diário). O contexto do turno sozinho não faz efeito externo, e nenhuma rota documentada contorna isso.

## Ratificação (28/11/2026)
Ratificada pelo Gegê em 28/11/2026, após o parecer externo do IBM Bob (decisão 009, `docs/auditoria/PARECER_BOB_F01_R4_2026-11-28.md`) sobre o código de `d000a54`.

Bob, critérios C1 (Privacy Core), C2 (Consentimento) e C3 (Admissão central): **verificado no escopo**, sem bloqueador; F01.1: **CONSOLIDAR**.

**Riscos residuais preservados (aceitos, não bloqueiam):**
- RG, CNH e passaporte só são reconhecidos com rótulo; texto de alta entropia sem rótulo não é segredo; nome colado em URL não é detectado.
- Sarcasmo, correferência e paráfrase livre não são tratados; exclusão referencial vira `exclusao_indeterminada` (conservador).
- DNS rebinding: o IP é validado na admissão, mas o httpx resolve de novo.
- Proxy interno do ddgs/primp fica fora do portão; o proxy de ambiente é ignorado pelo httpx (`trust_env=False`).

O arquivo continua em `propostas/` por rastreabilidade: o pacote auditado e outros documentos citam este caminho. A numeração definitiva como ADR fica para decisão do Gegê.
