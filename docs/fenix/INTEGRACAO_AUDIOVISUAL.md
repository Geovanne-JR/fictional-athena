# Integração audiovisual — guia prático (F12, 05/12/2026)

Para quem vai **ligar** à Athena o que os laboratórios de voz e de identidade visual aprovarem. Nada aqui escolhe voz,
desenha HUD ou muda o avatar: são os **encaixes** que já existem, como usá-los e como desfazer.
Decisão do Gegê (05/12): a avaliação pessoal integrada só acontece **depois** da conclusão audiovisual e da
homologação das capacidades usadas. Até lá: testes automáticos e sintéticos.

| Encaixe | Contrato (código) | Documento | Estado |
|---|---|---|---|
| Imagens e animações | `athena/reacoes.py` (`carregar_manifesto`, `Diretor`) + `athena/recursos/reacoes_manifesto.json` | `CONTRATO_REACOES.md` | pronto; sem arte |
| Motor de voz (TTS) | `athena/voz.py` (`Sintetizador`, `Reprodutor`, `Voz`) | F-ADR-008, `INVESTIGACAO_VOZ_F05.md` | pronto; **não ligado ao servidor** (P3) |
| Reconhecimento de fala (STT) | `athena/audicao.py` (`Reconhecedor`, `FonteDeAudio`, `Escuta`) | F-ADR-015 | contrato + PoC; **sem microfone** (P3) |
| Sincronia áudio ↔ presença | `presenca.py` (campos `fala`, `fala_desfecho`, `fala_motivo`) + `reacoes.Diretor` (camada `audio`) | F-ADR-008 | pronto |
| Interrupção | `Voz.interromper(motivo)`; `Escuta` chama `voz.interromper("usuario_falou")` | F-ADR-015 | pronto (VAD por energia; Silero antes do uso real) |
| Silencioso / discreto | `Voz.silenciar(True)`; `Diretor(discreto=True, movimento_reduzido=...)` | este guia | pronto |

## 1. Imagens e animações aprovadas
1. Coloque os arquivos numa pasta de acervo (ex.: `athena/recursos/acervo/`). Formatos: png/jpg/webp, gif, mp4/webm
   **mudos**; até 50 MB cada; caminhos RELATIVOS, sem `..`, sem `:`.
2. Faça uma CÓPIA do manifesto e preencha `recursos` por expressão (14 IDs estáveis — não crie IDs novos):
   ```json
   {"versao": 1, "transicao_ms": 180, "expressoes": {
     "neutra":      {"recursos": [{"arquivo": "acervo/neutra.webp"}]},
     "falando":     {"recursos": [{"arquivo": "acervo/falando.webm", "repetir": "enquanto_ativo"}],
                     "alternativas": ["neutra"]},
     "confirmacao": {"recursos": [{"arquivo": "acervo/ok_baixa.png", "intensidade": "baixa"},
                                  {"arquivo": "acervo/ok.gif"}], "duracao_ms": 700}}}
   ```
   Expressão sem arte cai nas `alternativas` e, por fim, na ilustração embutida. `movimento_reduzido` prefere imagem
   estática quando existir.
3. **Valide antes de instalar** (somente leitura, mesmo carregador do serviço):
   `.\.venv\Scripts\python scripts\audiovisual\validar_manifesto.py <copia.json> athena\recursos`
   — código 0 = sem diagnóstico. Diagnósticos são códigos (nunca conteúdo).
4. Instale trocando o manifesto pela cópia validada; confira com `python -m athena.admin` (bloco `manifesto_visual`).
5. **Desfazer:** `git checkout -- athena/recursos/reacoes_manifesto.json` e remova a pasta do acervo. Nenhum código muda.
   O repositório é público: arte só entra no git com o "ok" do Gegê; senão, deixe o acervo fora (está no `.gitignore`
   se você criar `athena/recursos/acervo_local/` — acrescente a linha).

## 2. Motor de voz escolhido depois
1. Um adaptador por motor, num arquivo novo (ex.: `athena/voz_motores/<motor>.py`), cumprindo:
   ```python
   class MotorX:
       nome = "motor_x"
       def sintetizar(self, texto: str, estilo: str, cancelar: threading.Event) -> voz.Audio:
           ...  # PCM16 mono; desistir cedo se cancelar.is_set(); estilo ∈ voz.ESTILOS ("neutro", "alerta")
   ```
   Modelo e pesos **fora** do repositório (como o Ollama); nada de download automático.
2. Reprodução: `voz.ReprodutorWindows` (winsound) já existe; outro reprodutor cumpre `Reprodutor.tocar`.
3. O que pode ser falado já está decidido no núcleo: só o canal `resposta`; rodapé e memória **nunca** (lista de
   permissão). Respostas longas/código vão por escrito com frase fixa.
4. Medir antes de escolher: `docs/fenix/INVESTIGACAO_VOZ_F05.md` (corpus de 66 itens). Cabe na VRAM junto com o Gemma?
   (Qwen3-TTS 1.7B não cabe.)
5. Ligar ao servidor = **P3** (Bob) + "ok" do Gegê. **Desfazer:** não instanciar o motor (a voz fica "sem voz").

## 3. Reconhecimento de fala
1. Adaptador cumprindo `audicao.Reconhecedor.transcrever(audio, idioma, cancelar) -> Transcricao` (confiança `None`
   se o motor não informa — nunca inventada).
2. Fonte: só implementação explícita (`FonteDeAudio`). **Microfone real, escuta contínua, gravação ambiental e palavra
   de ativação continuam proibidos** até decisão do Gegê + P3. O modelo de uso é "uma fala por autorização" (botão).
3. Antes do barge-in em áudio real: trocar o VAD por energia pelo Silero VAD (F-ADR-015) e medir.

## 4. Sincronia e interrupção
- A voz publica `EstadoVoz` → a presença guarda `fala`/`fala_desfecho`/`fala_motivo` → o `Diretor` escolhe a camada
  `audio` ("falando") com `PONTE_FALA_MS = 300` entre trechos (a expressão não pisca).
- Interromper: `voz.interromper("usuario_falou")` cancela síntese e reprodução; o HUD recebe `fala_desfecho="cancelada"`.

## 5. Modos silencioso e discreto (exemplo de configuração para a integração P3)
```toml
[audiovisual]            # PROPOSTA: ainda não é lida pelo código; a integração P3 a implementa
voz = "nenhuma"          # nome do adaptador aprovado; "nenhuma" = só texto
modo = "normal"          # normal | discreto | silencioso
movimento_reduzido = false
```
- **silencioso**: `Voz.silenciar(True)` (nada falado; estado `mudo` publicado) + `Diretor(discreto=True)`.
- **discreto**: voz ligada, `Diretor(discreto=True)` → só pulsos de `falha` e `recusa`, intensidade sempre `baixa`.
- **normal**: `Diretor()` padrão.

## 6. Instalação reversível (resumo)
| Passo | Fazer | Desfazer |
|---|---|---|
| Arte | manifesto validado + acervo | `git checkout` do manifesto; apagar acervo |
| Voz | adaptador novo + config | não instanciar (sem voz) |
| Escuta | adaptador novo (sem microfone até o P3) | não instanciar |
| Modo | `[audiovisual] modo` | voltar a `normal` |
Teste de fumaça depois de cada passo: `.\.venv\Scripts\python -m pytest -q tests\test_audiovisual_integracao.py tests\test_reacoes.py tests\test_voz.py tests\test_audicao.py`.
