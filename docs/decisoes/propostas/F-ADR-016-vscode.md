# F-ADR-016 — Athena Code no VS Code: opções de integração

**Estado:** proposta do Claude (05/12/2026). Só um contrato de serviço somente leitura (`athena/code_servico.py`), sem transporte. Dependências da integração real ainda abertas: auditoria do servidor, política F-ADR-012 aprovada, Bob P3 do Code.

## Opções
| Opção | Como | Privacidade | Custo | Modos futuros (colaborativo / delegado) |
|---|---|---|---|---|
| 1. Extensão própria com lógica dentro | TypeScript no VS Code lendo arquivos e chamando o Ollama | lógica de proteção DUPLICADA fora do Python (Privacy Core, verificador, política) | alto; dois lugares a auditar | difícil manter as garantias iguais |
| 2. **Serviço local compartilhado + extensão FINA** | a extensão só mostra e repassa pedidos; o serviço Athena (127.0.0.1, autenticado) decide com a política, o leitor e o núcleo | **uma** fronteira só; nada sai da máquina | médio; reaproveita o servidor e o contrato | o delegado entra no MESMO serviço, com concessões de `editar`/`executar` quando existirem (sandbox + testes + Bob) |
| 3. Protocolo padrão de ferramentas (ex.: MCP) | o VS Code ou outro agente chama ferramentas expostas pela Athena | depende de QUEM chama: um agente em nuvem receberia o conteúdo dos arquivos, e isso viola o "local" | baixo para expor | útil depois, só com cliente LOCAL e as mesmas concessões |
| 4. Cliente existente (web/HUD) | colar trechos e erros no chat atual | o usuário escolhe o que manda; sem leitura de projeto | zero | não cobre leitura nem delegação |

## Escolha proposta
**Opção 2**, com o contrato já testado:
- `ServicoDeCodigo.atender(pedido)` com as operações `conceder`, `revogar`, `listar`, `ler`, `explicar` e `sugerir`;
- editar e executar são recusados;
- tudo passa pela barreira da F-ADR-012;
- pedido malformado é recusado sem traceback.

A **opção 4 já funciona hoje** (colar erro no chat). A **opção 3** fica para depois, só com cliente local.

Ordem futura:
1. Rota autenticada no servidor (127.0.0.1) que chama `atender`, com o Bob.
2. Extensão fina: painel e comando "Athena: explicar este arquivo", pedindo concessão com escopo e finalidade.
3. Modo colaborativo: sugestões em diff, nunca aplicadas sozinhas.
4. Delegado (edição em sandbox + testes) só depois de uma nova F-ADR.

## Testes
`tests/test_code_servico.py`:
- fluxo somente leitura;
- pedidos malformados e proibidos;
- `editar`/`executar` recusados na concessão;
- credencial recusada; revogação; expiração pelo relógio do serviço;
- o módulo não abre porta nem escreve.
