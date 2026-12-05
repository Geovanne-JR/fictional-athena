# Candidata integrada — primeira experiência cotidiana de LABORATÓRIO

**Experimental. Só dados sintéticos. Nada aqui está homologado.** A configuração oficial (`config/athena.toml`) não muda.

## Como iniciar
```
.venv\Scripts\python -m athena.candidata                       # mostra o painel e o resultado do portão
.venv\Scripts\python -m athena.candidata --iniciar             # terminal
.venv\Scripts\python -m athena.candidata --iniciar --servidor  # navegador em http://127.0.0.1:8765 (HUD em /hud)
```
O portão (`athena/candidata.py`) **falha fechado**: com qualquer capacidade experimental ligada, ele exige:
- `[candidata] dados_sinteticos = true`;
- uma pasta de dados SEPARADA da real (`data/candidata_sintetica`, fora do git);
- o perfil de EXEMPLO;
- a rede real desligada.

## O que a candidata reúne (`config/athena_candidata.toml`)
| Capacidade | Na candidata | Gate até homologar |
|---|---|---|
| Personalidade v04.2 | ligada | experimental (laboratório) |
| Pesquisa (piloto DuckDuckGo) | ligada **sem rede real** | conferir os links + pacote `f6d7270` |
| Memória (captura, consulta, esquecer, recuperação) | ligada | pacote `f6d7270` |
| Ariadne (tarefas) | ligada | delta do esquema v4 |
| Autoconhecimento | ligado | revisão do Codex (sem gatilho de Bob) |
| Fragmentada (competências) | **desligada** (avaliada sem ganho) | — |
| HUD | pelo `--servidor` (`/hud`) | pacote `f6d7270` |
| Voz | **bloqueada** (motor não escolhido; não ligada ao serviço) | benchmark + auditoria do servidor |
| Intuition/Sentinela | **bloqueada** (nenhuma fonte real consentida) | 1ª fonte opt-in + Bob |
| Athena Code | **bloqueado** (módulo isolado + política F-ADR-012) | integração + Bob |

O **painel único** (`python -m athena.candidata`) mostra cada capacidade com uma de quatro situações: **disponível**, **desligada**, **bloqueada** ou **não verificada**, além do gate de homologação. Ele vem do MESMO inventário que responde "o que você consegue fazer agora?" no chat; o chat mostra o inventário sem os detalhes de homologação. Não há lista paralela.

## Contratos para voz e identidade visual (frente E)
Conferidos contra o código, com testes em `tests/test_contratos_voz_visual.py`:
- **Motor TTS substituível:** qualquer objeto com `sintetizar(texto, estilo, cancelar)` serve; o controle não muda.
- **Expressividade:** `estilo` chega ao motor (`neutro`/`alerta`; desconhecido cai em `neutro`). Novos estilos são uma extensão aditiva do contrato.
- **Interrupção:** `Voz.interromper()`/`silenciar()`, efetiva em ~12 ms no reprodutor real.
- **Sincronia voz ↔ presença ↔ avatar:** o `Quadro.fala` vem do reprodutor REAL; o `Diretor` mostra `falando` só enquanto o som toca.
- **Imagens e animações aprovadas:** entram pelo manifesto (`athena/recursos/reacoes_manifesto.json`) com os IDs estáveis, que já incluem as 4 poses provisórias do HUD.
- **Incompatibilidade COMPROVADA e corrigida:** o servidor descartava o `canal` dos eventos, e a voz (que só fala o canal `resposta`) ficaria sempre calada. Agora `servidor.mensagem_do_evento` repassa só o rótulo. Isso toca o servidor e entra no delta do Bob.
- **Fica para a integração** (gate do servidor e do design aprovado): o HUD ainda não lê o manifesto, não há comando "parar fala" no WebSocket, e a arte e a voz definitivas vêm dos laboratórios.
