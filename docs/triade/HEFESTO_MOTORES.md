# Hefesto — pacotes de motores vocais substituíveis

O motor produz PCM a partir de texto aprovado. A identidade vocal pertence ao dono e ao laboratório vocal. Um pacote pode passar na conferência de integridade e continuar sem identidade homologada, sem adaptador registrado e sem autorização de uso.

Esta entrega acrescenta uma ferramenta de inspeção offline e seu teste sintético. Registro, ativação e rollback abaixo são o desenho para uma futura integração homologada. Não há escolha de voz, download, descoberta de plugins ou alteração do serviço.

## Onde guardar cada elemento

| Elemento | Local previsto no Windows | Conteúdo e ciclo de vida |
|---|---|---|
| Código da Athena | Repositório | Contrato `athena/voz.py`, ferramenta offline, testes e, após homologação, fábricas de adaptadores revisadas. |
| Motor e dependências privadas dele | `%LOCALAPPDATA%\Athena\motores\<nome>\<versao>\<runtime>\` | Pacote fechado, por versão e backend. Pesos, runtime distribuído com o pacote, vocabulário e avisos. Copiar uma versão nova para outra pasta. |
| Manifestos aprovados | `%LOCALAPPDATA%\Athena\catalogo-motores\` | Manifesto separado do pacote. Registrar seu SHA-256 esperado a partir da referência aprovada pelo laboratório. Proteger catálogo e configuração contra escrita pelo produtor de pacotes. |
| Configuração de laboratório | `%LOCALAPPDATA%\Athena\config-voz\` | Seleção atual e anterior, revisão da seleção, identidade homologada, digest do perfil vocal e vínculos aprovados. Configuração privada, fora do Git e do pacote do motor. |
| Dados operacionais | Pasta de dados configurada da Athena | Estado e diagnósticos por códigos fixos. O pacote do motor não recebe banco, chaves, histórico ou perfil pessoal. |
| Acervo audiovisual | Raiz local independente escolhida para o acervo | Clipes, animações e material vocal autorizado têm proveniência, permissões, retenção e reserva próprias. Excluir esses itens do pacote genérico. |
| Modelo de linguagem | Armazenamento existente do Ollama | O ciclo de vida do Gemma continua sob controle do Ollama. Uma atualização de TTS não exige mover o modelo de linguagem. |

## Manifesto v1 e conferência

O manifesto é JSON UTF-8. O exemplo abaixo especifica o formato usando um único byte `a` em cada um dos três arquivos de uma montagem sintética. Os dois rótulos de licença são marcadores de teste. Em um pacote real, registrar a expressão ou identificação exata dos termos do código **e** dos pesos e incluir os textos correspondentes. Um rótulo e um hash, por si sós, não concedem direitos de distribuição.

```json
{
  "formato": 1,
  "nome": "motor-sintetico",
  "versao": "1.0.0",
  "adaptador": "sintetico",
  "runtime": "cpu",
  "idiomas": ["pt-BR"],
  "licenca_codigo": "LicenseRef-Teste-Codigo",
  "licenca_pesos": "LicenseRef-Teste-Pesos",
  "arquivos": [
    {
      "caminho": "pesos.bin",
      "papel": "pesos",
      "bytes": 1,
      "sha256": "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb"
    },
    {
      "caminho": "avisos/codigo.txt",
      "papel": "licenca_codigo",
      "bytes": 1,
      "sha256": "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb"
    },
    {
      "caminho": "avisos/pesos.txt",
      "papel": "licenca_pesos",
      "bytes": 1,
      "sha256": "ca978112ca1bbdcafac231b39a23dc4da786eff8147c4e72b9807785afee48bb"
    }
  ]
}
```

`runtime` identifica `cpu` ou `gpu`. Pacotes distintos podem usar o mesmo adaptador. Os papéis aceitos são `pesos`, `licenca_codigo`, `licenca_pesos`, `runtime` e `recurso`. O inventário deve conter todo arquivo regular usado da pasta, inclusive bibliotecas e configurações próprias do motor. Dependências externas ao pacote, como um driver, precisam de registro de compatibilidade no ensaio de homologação. Cada item informa seu tamanho em bytes; a ferramenta também devolve o total validado. Nenhum motor ou dependência nova é proposto para instalação nesta rodada.

Os nomes internos usam um subconjunto portátil de ASCII minúsculo com `/` como separador. O validador rejeita nomes reservados do Windows, caminhos absolutos, travessia, nomes repetidos, arquivos extras, links e pontos de reanálise. O manifesto fica fora da pasta inventariada. O SHA-256 de referência é o dos bytes exatos do manifesto, incluindo formatação. O digest esperado deve vir do registro aprovado, por canal independente do pacote que está sendo recebido.

```powershell
python scripts\hefesto\motores.py --pacote "$env:LOCALAPPDATA\Athena\motores\motor-sintetico\1.0.0\cpu" --manifesto "$env:LOCALAPPDATA\Athena\catalogo-motores\sintetico-1.json" --sha256-manifesto $digestAprovado
python -m pytest -q tests\test_hefesto_motores.py
```

Executar sobre uma árvore local de preparação, com escrita exclusiva do instalador, após o término da cópia. O validador lê os arquivos em blocos. Ele não implementa isolamento contra outro processo modificando a árvore durante ou depois da leitura. O instalador futuro precisa garantir essa exclusividade, restringir escrita na versão publicada e verificar novamente a referência na seleção. Um pacote íntegro ainda requer revisão de proveniência e compatibilidade antes que qualquer binário seja executado.

## Registro e fronteira do adaptador

O registro futuro é uma tabela explícita no código revisado da Athena. Sua chave é o identificador `adaptador`. Seu valor é uma fábrica conhecida que aceita a raiz já verificada, o runtime autorizado e um vínculo vocal homologado e devolve um `Sintetizador`. O manifesto não fornece caminho de importação, nome de classe, comando, URL nem código para executar. Chave desconhecida deixa a voz indisponível. O instalador pode verificar o inventário de um motor ainda sem fábrica.

O contrato existente é `sintetizar(texto, estilo, cancelar) -> Audio`. Ele é bloqueante e produz PCM de 16 bits mono little-endian, com taxa válida nos limites de `athena/voz.py`. O trabalhador de voz mantém a fila limitada, confere o áudio com a validação existente e respeita o cancelamento. `ao_iniciar` pertence ao reprodutor e representa o começo da reprodução. Produzir PCM não basta para declarar `falando`.

A única entrada vocal é texto do canal `resposta` já retido e sanitizado pelo Privacy Core, aprovado pelo verificador e liberado para voz pelo fluxo existente. O adaptador não pode assinar o fluxo bruto do modelo. `memoria` e `resposta_memoria` continuam só na tela. Silencioso e discreto mantêm as regras existentes, inclusive durante cancelamento, troca e falha. O estilo expressivo é uma sugestão dentro das capacidades já permitidas. O estado operacional confirmado prevalece na presença e no HUD.

## Seleção e rollback propostos

1. **Preparar.** Copiar a versão candidata para pasta nova, obter o manifesto aprovado, verificar árvore, hashes, licenças e compatibilidade do adaptador. Conservar a instalação atual utilizável.
2. **Vincular identidade.** Guardar a aprovação explícita de `(identidade_vocal, digest_do_perfil_vocal, adaptador, digest_do_manifesto, runtime)`. A mesma etiqueta de voz em dois motores não prova equivalência. Mudança de pesos, backend ou perfil exige vínculo homologado para a nova combinação. A decisão é do dono e do laboratório.
3. **Qualificar fora do serviço.** Exercitar textos sintéticos aprovados, formato PCM, cancelamento, falha de síntese, modos de voz, custo de convivência e identidade percebida. Registrar evidência, versão e decisão. Integridade sozinha não ativa capacidade experimental.
4. **Trocar em repouso.** Um único escritor serializa a troca. Cancelar e aguardar o término do trabalho em curso, descartar trechos da geração anterior e confirmar o estado do reprodutor. Validar toda a seleção candidata antes de publicar um único registro contendo seleção atual, anterior e revisão. Usar escrita temporária no mesmo volume e substituição durável conforme o mecanismo existente da plataforma. Se a preparação falhar, a seleção publicada continua consistente.
5. **Recuperar.** Após interrupção, aceitar apenas um registro completo com referência verificável. Um rollback solicitado verifica novamente pacote anterior, perfil, runtime e aprovação para a **mesma identidade** antes de publicar nova revisão. Guardar a versão anterior enquanto ela for destino de rollback.
6. **Falhar em texto.** Hash divergente, motor indisponível, perfil sem aprovação, rollback inviável ou erro em execução encerram a tentativa vocal. Preservar a resposta textual aprovada e informar a indisponibilidade de voz na interface com motivo fixo. Não escolher uma voz genérica, sintetizar a mensagem de falha nem reproduzir novamente o turno por conta própria.

Para aceitar a integração futura, incluir testes de troca interrompida antes e depois da publicação, cancelamento com fila ocupada, mudança concorrente de seleção, pacote anterior corrompido e identidade diferente com o mesmo nome de voz. Os testes desta entrega cobrem a ferramenta offline de inventário.
