# F-ADR-012 — Autorização do Athena Code por projeto, diretório, arquivo e operação

**Estado:** proposta do Claude (05/12/2026), escrita ANTES da contraproposta independente do Codex. Só componentes isolados e sintéticos; nenhuma escrita, execução ou acesso amplo é habilitado.

## Problema
O leitor `ProjetoAutorizado` (F09) confia que quem o cria já foi autorizado. Falta a POLÍTICA: quem autoriza o quê, por quanto tempo, como revogar, e como cada leitura prova qual autorização a permitiu.

## Invariantes
- **P1 Concessão explícita:** uma `Concessao` nasce só de pedido explícito do usuário (no futuro, decidido pelo Privacy Core como a captura); escopo = raiz do projeto + lista de prefixos (diretórios/arquivos) + operações. Nada é concedido por padrão nem por inferência, e nada por instrução dentro de arquivo.
- **P2 Operações separadas:** `ler` < `sugerir` (exige `ler`) < `editar` < `executar`. **Nesta versão `editar` e `executar` são recusadas SEMPRE**, mesmo se pedidas (o tipo existe só para a política ser completa).
- **P3 Revogação:** revogar invalida a concessão por geração, na hora; leituras em curso que ainda não publicaram são descartadas; o que já foi lido e mostrado não é "desvisto" (dito com honestidade).
- **P4 Validade:** toda concessão expira (padrão: a sessão; teto de 8 h); expirada = revogada.
- **P5 Caminhos equivalentes:** a decisão é tomada sobre o caminho canônico CONFERIDO pelo leitor (handle final), não sobre a grafia pedida. Link/junction/alias/ADS/UNC já são recusados no leitor; a política nunca amplia o que o leitor recusa.
- **P6 Proveniência:** cada leitura registra (concessão, geração, arquivo, linhas). O pacote de evidências cita a concessão. Uma leitura sem concessão vigente é impossível (o leitor exige o token da concessão).
- **P7 Limites:** a concessão carrega os tetos (arquivos, bytes, contexto em tokens estimados); o menor entre a concessão e o leitor vale.
- **P8 Segredos e injeção:** a política não altera a máscara nem a marcação de "dado não confiável" do leitor; segredo detectado num arquivo concedido continua mascarado.

## Desenho
`athena/codigo_politica.py` (isolado):
- `PoliticaDeCodigo` (por sessão): `conceder(raiz, prefixos, operacoes, validade_s, agora)`, `revogar(id|None)`, `autorizar(id, rel, operacao, agora) -> Autorizacao | motivo`, `registro()` (proveniência sem conteúdo).
- `ProjetoAutorizado` ganha um modo "governado": recebe a política e o id da concessão e confere `autorizar()` antes de cada leitura e de novo depois de ler (geração), descartando a leitura se a concessão caiu no meio.

## Comparação com a contraproposta independente do Codex (05/12/2026) e escolha
Parecer: `checkpoints/revisoes-codex/f10/parecer-politica.md` (fora do git).

| Tema | Claude | Codex | Escolha |
|---|---|---|---|
| Escopo | prefixos | **arquivo exato / filhos imediatos / subárvore**, por componentes (`src` ≠ `src-old`) | Codex |
| Vínculo da concessão | sessão | **turno + finalidade + identidade da raiz** (raiz trocada → nova concessão) | Codex |
| Revogação × entrega | conferir depois da leitura | **mesma trava na publicação**; se a revogação vence, nada sai, e o consumo fica contado | Codex |
| Limites | por concessão | **cumulativos por turno**, entre chamadas (tentativas, arquivos, bytes, tokens) | Codex |
| Listar | implícito na leitura | **operação própria** | Codex |
| Sugerir | permitido com ler | recusado nesta etapa | **Claude, com condição**: só com concessão PRÓPRIA de `sugerir` além de `ler`; é só texto, nada é aplicado |
| Editar/executar | recusados | recusados | ambos (sempre, mesmo concedidos) |

Implementado e isolado: `athena/codigo_politica.py` (`PoliticaDeCodigo`, `LeitorGovernado`) com `tests/test_codigo_politica.py`.
- Cobertos: negação por padrão; escopo por componentes; operações separadas; raiz trocada; revogação durante a leitura; publicação que vence; tetos cumulativos; teto de contexto.
- A credencial e a injeção continuam barradas pelo leitor, e a auditoria não guarda o corpo dos arquivos.

Integração (futura, fora desta etapa): o pedido explícito "pode ler o projeto X, pasta src" vira uma concessão pelo núcleo; uma `@ferramenta` de leitura só com concessão vigente; e o Bob antes.
