# App de japonês — como funciona (PoC)

Nov 21, 2026 · @Luria

## Visão geral

O app roda uma lição roteirizada no estilo Language Transfer: o roteiro decide tudo o que acontece, e a IA só transcreve e avalia a resposta. A primeira versão é uma prova de conceito no Windows, escrita para rodar depois no iPhone sem reescrever o núcleo.

- **Roteiro rígido:** perguntas, ordem, respostas esperadas e explicações são escritas antes. A IA nunca muda o rumo da lição.
- **Avaliação flexível:** a IA aceita variações válidas da resposta e diz o que exatamente saiu errado.
- **Erro visível:** a transcrição registra o que foi dito, não o que deveria ter sido dito. "kodasa" aparece como "kodasa".
- **Custo baixo:** o áudio do roteiro é gerado uma vez; a avaliação só roda na primeira tentativa; a nova tentativa só é transcrita.
- **Tudo fica registrado:** pergunta, áudio da resposta, transcrição, avaliação e repetição, para uso posterior.

## O que o Language Transfer mostra

O curso não é uma fila de perguntas com uma resposta certa cada: há tipos diferentes de item, e o professor corrige pelo raciocínio do aluno, não só pelo som. Base: transcrição oficial do *Introduction to French*, faixas 1 a 5 (páginas 1–20 do PDF).

| Tipo de item | Exemplo no curso | O que a avaliação precisa |
| --- | --- | --- |
| Repetir | Professor: "gâteau" → aluno: "Gâteau" | Só pronúncia |
| Construir | "I want the cake" → "Je veux le gâteau" | Gramática e pronúncia; aceitar formas equivalentes |
| Derivar | regra -ation → -er: "celebration" → "célébrer", "visitation" → "visiter" | Aplicar uma regra a uma palavra nunca ensinada |
| Transformar | "tu peux" → "peux-tu"; "I want it" → "je le veux", ou "je la veux" se o referente é feminino | A regra e o contexto (a que "it" se refere) |
| Relembrar | "What was I want?" no começo de cada faixa | Resposta já vista, sem dica |
| Pergunta de método | "Where do you start to find *to reserve*?" → "Reservation" | Resposta na língua do aluno, não na estudada |
| Explicação | gênero, etimologia, inversão | Nenhuma; só toca |

Como o professor reage:

- **Sempre repete a forma certa**, inclusive quando o aluno acerta.
- **Diagnostica a regra mal aplicada.** Para "racommender", diz que o aluno lembrou que um E vira A, mas mexeu no E errado.
- **Aceita e corrige ao mesmo tempo.** "Good, but the tu is a longer vowel": a resposta vale, a pronúncia ganha uma nota.
- **Vale a última tentativa.** "Tu veux celevrer… Tu veux célébrer un peu?" e "Le… Je le veux" contam como acerto.
- **Aceita mais de uma resposta.** Pergunta por entonação ("Tu veux?") ou por inversão ("Veux-tu?"); "un peu" no fim ou no meio da frase.
- **Pede nova tentativa antes de dar a resposta.** "Again?": o aluno tenta de novo de memória, em vez de imitar um modelo.

Para o app de japonês, isso vira três mudanças no desenho: cada item ganha um `type` e uma `rule`; a avaliação recebe o que já foi ensinado e classifica o erro (pronúncia, regra, vocabulário, partícula, ordem) e se ele bloqueia ou é só nota; e o feedback sempre termina com a forma certa em áudio. O equivalente japonês das palavras em -ion são os empréstimos em katakana, incluindo os poucos que vieram do português (パン, ボタン).

## Fluxo da lição

Cada item passa pelo mesmo ciclo. Na primeira tentativa a IA transcreve e, se preciso, avalia. Depois de um erro vem uma dica e uma nova tentativa de memória, como o curso faz; essa tentativa só é transcrita e comparada com `expect`, sem avaliação. Se errar de novo, o app toca a forma certa e grava a sua repetição.

&#91;embedded content: um item da lição · 7 passos, 3 decisões\]

Um pedido fora do roteiro ("repete a pergunta") volta ao passo 1. Cada passo grava uma linha no registro da sessão.

## Formato do roteiro

O formato completo agora está em Doc, junto com o schema, um validador e uma lição de exemplo. Onde os nomes de campo deste documento diferem dos da spec (`type` e `rule` aqui, `mode`, `concepts` e `focus` lá), vale a spec.

Em resumo, a spec divide o roteiro em dois arquivos:

- **`curso.yaml`**: o panorama, com conceitos, dependências, vocabulário e o que o português ajuda ou atrapalha em cada um.
- **`licao-NN.yaml`**: passos de quatro tipos (`explain`, `model`, `elicit`, `cue`). Cada pergunta traz contexto, registro, respostas aceitas, andaime para frases longas, erros previstos com diagnóstico, dicas e feedback.

O validador confere, entre outras coisas, que nada é usado antes de ser ensinado, que cada pergunta traz no máximo um conceito novo e que a carga sobe e desce em vez de só subir.

## Componentes

São seis peças, e só duas falam com a nuvem durante a lição (transcrição e avaliação).

| Componente | O que faz | Escolha para a PoC | Quando roda |
| --- | --- | --- | --- |
| Autoria de áudio | Gera um arquivo por segmento `pt`/`ja` do roteiro, com voz pt-BR e voz japonesa nativa | Google Chirp 3 HD, por um script | Uma vez, ao escrever a lição |
| Player | Toca os segmentos em sequência | Áudio do navegador | Na lição, local |
| Captura + VAD | Grava a resposta e detecta quando você terminou | Microfone do navegador + Silero VAD; botão "terminei" como alternativa | Na lição, local |
| Transcrição literal | Escreve o que foi dito, sem corrigir | Gemini 3.1 Flash-Lite (áudio) | Primeira tentativa e nova tentativa |
| Avaliação | Compara a transcrição com o esperado e escreve o feedback | Gemini 3.1 Flash-Lite (texto) | Só quando a transcrição não bate exatamente com uma resposta aceita |
| Registro | Salva perguntas, áudios, transcrições e avaliações | Arquivos locais (JSONL + áudio) | O tempo todo, local |

- **Cache de áudio:** cada arquivo leva o hash do texto e da voz no nome. Editar uma frase do roteiro regenera só aquele arquivo.
- **Feedback falado:** a resposta-modelo já existe em áudio (`model`). A frase curta da IA é lida pela voz do sistema, separando trechos `pt` e `ja` pelo tipo de escrita (kana/kanji vai para a voz japonesa).
- **Atalho que economiza:** se a transcrição em kana bate exatamente com uma resposta de `expect`, o app marca como certa sem chamar a avaliação. Isso corta custo, tempo de espera e o risco da IA inventar um erro.

## As duas chamadas à IA

A transcrição e a avaliação são chamadas separadas por um motivo: se o modelo souber que a resposta esperada é "kudasai", ele tende a ouvir "kudasai". Por isso a chamada 1 recebe só o áudio, e a resposta esperada aparece só na chamada 2. As duas rodam com temperatura 0 e devolvem JSON.

### Chamada 1 — transcrição literal (só o áudio)

```text
Transcreva exatamente o que foi dito neste áudio.
A fala mistura português e japonês; quem fala está aprendendo japonês e comete erros.
- Português: escreva normalmente.
- Japonês: escreva em kana e em romaji exatamente como foi pronunciado,
  mesmo que esteja errado ou não seja uma palavra real.
- Não corrija, não complete, não normalize. Trecho inaudível: [?].
Responda só com o JSON pedido.
```

```json
{
  "full_text": "Então pra pedir eu digo... mizu o kodasa?",
  "japanese": [{ "kana": "みずをこださ", "romaji": "mizu o kodasa" }],
  "unclear": false
}
```

### Chamada 2 — avaliação (só texto)

Entrada: o `type` e a `rule` do item, o que já foi ensinado (`taught`), as respostas aceitas (`expect`), os erros previstos e o JSON da chamada 1. O prompt pede quatro coisas:

- **Avaliar a última tentativa.** Raciocínio em voz alta e autocorreção antes dela não contam contra.
- **Aceitar qualquer forma equivalente**, mesmo fora de `expect`, se estiver certa e couber no que foi ensinado.
- **Explicar o erro pela regra que você parece ter aplicado**, não só pela diferença de som, como o professor faz com "racommender".
- **Separar o que bloqueia do que é nota:** uma vogal curta demais não anula uma frase certa.

O feedback tem até duas frases, em português.

```json
{
  "verdict": "wrong",
  "attempt": "みずをこださ",
  "errors": [
    { "kind": "pronunciation", "said": "こださ", "expected": "ください",
      "rule": null, "blocking": true,
      "note_pt": "Você trocou o u por o e engoliu o i final." }
  ],
  "feedback_pt": "Quase! É ku-da-sa-i: u no começo e i no final."
}
```

`kind` é um de: `pronunciation`, `rule`, `vocabulary`, `particle`, `order`. Quando é `rule`, o campo `rule` diz qual regra foi mal aplicada.

| `verdict` | O que o app faz |
| --- | --- |
| `correct` | Repete a forma certa e segue |
| `correct_with_note` | Aceita, dá a nota (por exemplo, uma vogal) e repete a forma certa |
| `wrong` | Feedback, primeira dica de hints e nova tentativa |
| `no_attempt` | ("não lembro", silêncio) Primeira dica de `hints`; depois, o mesmo caminho da nova tentativa |
| `off_script` | ("repete a pergunta") Toca a pergunta de novo |

## Registro da lição

Cada sessão vira uma pasta: um arquivo JSONL com um evento por linha e os áudios das respostas. O JSONL é gravado linha a linha, então uma lição interrompida não perde o que já aconteceu.

```text
sessions/
  2026-11-22_1930_01-pedidos/
    session.jsonl
    q03_try1.webm
    q03_retry.webm
    q03_repeat.webm
```

```json
{"t":"2026-11-22T19:31:04","item":"q03","kind":"attempt","audio":"q03_try1.webm","transcript":{"kana":"みずをこださ"},"eval":{"verdict":"wrong"}}
{"t":"2026-11-22T19:31:10","item":"q03","kind":"retry","hint":0,"audio":"q03_retry.webm","transcript":{"kana":"みずをくださ"},"match":false}
{"t":"2026-11-22T19:31:18","item":"q03","kind":"repeat","audio":"q03_repeat.webm"}
```

A linha `repeat` guarda só o áudio, sem transcrição nem avaliação. A linha retry guarda a dica usada, a transcrição e se ela bateu com expect. A linha attempt também pode guardar o tempo de cada chamada, para medir a espera. O cabeçalho da sessão registra a lição e a `version` do roteiro, para saber a que pergunta cada resposta se referia mesmo depois de o roteiro mudar.

Usos posteriores:

- **Revisão:** ouvir as próprias tentativas e ver quais erros se repetem.
- **Avaliar as repetições depois**, em lote, quando valer a pena.
- **Revisão espaçada:** perguntas erradas voltam nas lições seguintes.
- **Banco de testes:** suas gravações reais servem para comparar prompts e modelos novos antes de trocar.

## Arquitetura portável

A PoC roda no navegador do Windows (Edge ou Chrome), porque o mesmo código abre depois no Safari do iPhone. O motor da lição é uma máquina de estados em TypeScript que só conversa com quatro interfaces; cada plataforma fornece a sua implementação.

&#91;embedded content: camadas do app · núcleo, adaptadores, serviços\]

- **O que muda entre Windows e iPhone:** só o registro (pasta local no Windows; IndexedDB no iPhone, com botão de exportar) e o acesso à IA (no Windows, chamada direta durante o teste; no iPhone, por um proxy que guarda a chave).
- **Testar sem microfone:** o motor aceita áudios gravados no lugar do microfone, então dá para rodar uma lição inteira com as gravações do teste.
- **App nativo depois:** troca-se só os adaptadores (por exemplo, o reconhecimento de voz da Apple como modo offline). Roteiro, motor e formato do registro continuam os mesmos.

## Plano da PoC, riscos e perguntas em aberto

O primeiro passo é um teste, não o app: se a chamada 1 corrigir seus erros, o resto do desenho muda.

1. **Teste da transcrição literal.** Gravar 20 a 30 tentativas, algumas certas e outras com erros de propósito, e rodar a chamada 1. Critério: "kodasa" sai como "kodasa". Se falhar, o plano B é um modelo fonético (wav2vec2) num servidor.
2. **Uma lição curta** de 10 a 15 itens, escrita no formato do roteiro.
3. **Script de autoria** que gera o áudio da lição.
4. **Motor + tela mínima** no navegador, no Windows.
5. **Uma semana de uso**, depois revisar os registros.

| Risco | O que fazer |
| --- | --- |
| A transcrição corrige os erros | É o que o passo 1 testa; plano B: modelo fonético |
| O VAD corta a resposta nas pausas de raciocínio ("Então para pedir eu digo...") | Silêncio longo para encerrar e botão "terminei"; ajustar com as gravações reais |
| A espera de duas chamadas quebra o ritmo | Medir no passo 4; o atalho de resposta exata pula a chamada 2 |
| A IA inventa um erro que não existe | Chamada 2 só vê texto; `known_errors` no prompt; registro permite auditar |
| Microfone instável no iPhone como app de tela inicial | Rodar numa aba do Safari |

Perguntas em aberto:

- Uma nova tentativa basta, ou vale uma segunda com a dica seguinte de hints? A PoC começa com uma; o registro vai mostrar se a segunda faria diferença.
- As lições serão escritas à mão, ou rascunhadas por IA e revisadas por você?
- Que voz japonesa e que voz pt-BR usar no Chirp 3 HD (ouvir algumas antes)?
