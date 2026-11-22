# Spec do roteiro de lições (método Language Transfer)

Nov 22, 2026 · @Luria

## O que o método exige do roteiro

O manual insiste que o método não é um formato de pergunta e resposta: é um jeito de pensar a ordem, as explicações e as correções a partir da cabeça do aluno. Por isso a spec não tenta gerar lições por template. Ela dá ao gerador campos que obrigam essas decisões a ficarem explícitas, e ao validador o que conferir. Fontes: *The Thinking Method Guidebook* (1ª edição), partes 0 a 4, e a aula-teste de japonês (faixas 1–8).

| Princípio do manual | O que significa para o roteiro | Como a spec codifica |
| --- | --- | --- |
| Habitar o teatro mental do aluno | O aluno só sabe o que foi ensinado, quando foi ensinado | O validador calcula o que já foi ensinado e barra qualquer uso antes da hora |
| Um pensamento por vez | O que parece uma ideia costuma ser quatro ou cinco; frases longas se montam por partes | No máximo um conceito novo por pergunta (`concepts.new`); `scaffold` quebra a frase em passos |
| Carga cognitiva e contornos de tensão | Picos e vales, não uma rampa; dificuldade extra de propósito quando serve | `load` de 1 a 5 em cada passo; pico precisa de alívio logo depois; marcação `friction` |
| Importar conhecimento | O que o português já faz igual não se descreve; o que faz parecido se aponta | Cada conceito do curso traz `imports` e `pitfalls` (transferência positiva e negativa) |
| Reenquadrar | Explicar do jeito que serve ao aluno, não como a gramática tradicional explica | `terms`: nomes fixos que o curso usa, como "ponto de interrogação falado" para か |
| Tecer | A ordem é a ferramenta principal: pré-inserir antes, revisitar depois, longe | `requires`, `reviews` e `foreshadows` em cada lição |
| Mascarar repetição | Repetir o tempo todo sem parecer repetição | Várias formulações de `affirm`; perguntas seguidas têm de mudar em algo |
| Sinalizar (*cue*) | Ensinar como participar: pausar, pensar, soltar a frase, não decorar | Passo `cue`; cada fala marcada como essencial, apoio ou curiosidade (`info`) |
| Corrigir corretamente | Saber por que o aluno errou; autocorreção primeiro; corrigir indireto o que não é o foco | `known_errors` com diagnóstico e resposta; `focus` diz o que se corrige diretamente |
| Consciência de língua e de aprendizagem | Traduzir pensamento, não palavras; contexto decide a frase | `context` e `register` em cada pergunta; tradução literal permitida no `prompt` |

## Pipeline de geração

A IA gera lições, mas dentro de uma estrutura que você controla: o panorama e o plano do curso são escritos e revisados antes, porque a ordem é a decisão mais importante do método e não pode ser improvisada lição a lição.

1. **Panorama do curso** (`curso.yaml`). Conceitos, dependências, vocabulário e o que o português ajuda ou atrapalha em cada um. É o "panorama" da parte 4 do manual: feito antes de escrever, e cresce durante o curso.
2. **Plano do curso.** A sequência de lições, cada uma com o que introduz, o que revisita e o que antecipa. É onde a tecelagem acontece; revisado por você.
3. **Geração da lição.** Um modelo recebe esta spec, o `curso.yaml`, o plano e as lições anteriores, e escreve `licao-NN.yaml`.
4. **Validação automática.** O script validar.py confere o schema e as regras da seção "Regras". Se falhar, a lista de erros volta para o gerador.
5. **Revisão humana e nativa.** Você faz a lição como aluno. O nativo recebe as situações de `context` e diz o que falaria, em vez de julgar se a frase está certa (parte 4.3 do manual).
6. **Áudio.** O script de autoria gera os arquivos de cada segmento `pt` e `ja`.
7. **App e registro.** O app toca e avalia. Erros reais que aparecem no registro viram novos `known_errors` na próxima versão da lição.

## Arquivo do curso

O `curso.yaml` é o panorama: tudo o que o curso pode ensinar e o que cada coisa exige antes. As lições só referenciam ids daqui, e é isso que permite ao validador saber o que o aluno já sabe.

```yaml
course: japones-pt
version: 1
base_lang: pt-BR
target_lang: ja
voices:
  pt: pt-BR-Chirp3-HD-XXX        # escolher ouvindo
  ja: ja-JP-Chirp3-HD-XXX
terms:                           # nomes fixos que o curso usa (reenquadramentos)
  - id: spoken-question-mark
    pt: "ponto de interrogação falado"
    for: "か"
concepts:
  - id: desu
    kind: grammar                # grammar | vocab | sound | culture | method
    summary: "です cobre é/sou/está/são no registro formal, e vem no fim"
    requires: []
    imports:                     # o que o português já faz e ajuda
      - "o português já omite o sujeito: 'Sou o Lee', 'É o Mario'"
    pitfalls:                    # o que o português faz e atrapalha
      - "pôr です antes do complemento, na ordem do português"
    status: hypothesis           # hypothesis | verified (conferido com nativo)
  - id: r-tap
    kind: sound
    summary: "o r japonês é o r de 'caro', nunca o de 'rato'"
    requires: []
    imports: ["o r entre vogais do português já é esse som"]
    pitfalls: ["ler ら como o r forte do começo de palavra"]
    status: hypothesis
vocab:
  - id: warui
    ja: "わるい"
    romaji: warui
    pt: "ruim (qualidade, caráter)"
    contrast: "ruim de sabor é まずい"
    connections: ["o vilão Wario: warui + Mario"]
    serves: [r-tap]              # conceitos que esta palavra ajuda a ensinar
```

- **`imports` e `pitfalls`** são o coração da transferência. O gerador usa `imports` para não explicar o que o aluno já faz em português, e `pitfalls` para escrever correções preventivas e `known_errors`.
- **`status`** separa o que foi conferido com nativo do que ainda é hipótese. Uma lição pode usar hipóteses, mas o validador avisa.
- **`serves`** segue o manual: vocabulário é escolhido pelo que ensina (um som, uma estrutura), não por frequência.
- **`connections`** aceita só ligações reais (etimologia, empréstimo, uso). O manual proíbe mnemônicos inventados ("tú soa como *too*") porque ensinam o aluno a procurar ganchos vazios.

## Arquivo da lição

Cada lição é uma sequência de passos de quatro tipos. O cabeçalho diz o que a lição exige de antes, o que introduz, o que revisita e o que só antecipa.

```yaml
lesson: "01"
version: 1
title: "です, か e o que o japonês deixa de fora"
requires: []                    # conceitos que têm de vir de lições anteriores
introduces: [desu, omit-subject, san, ii, long-vowel, warui, r-tap, ka, samui]
reviews: []                     # conceitos antigos costurados nesta lição
foreshadows: [informal]         # mencionados de passagem, ensinados depois
steps:
  - id: s01
    type: explain
    info: key                   # key | support | interest
    purpose: [consciousness]
    load: 1
    say:
      - pt: "Em português, 'sou', 'é', 'está', 'são' são formas do mesmo verbo. Em japonês, tudo isso cabe numa palavra só:"
      - ja: "です"
        slow: true
```

| Tipo | Para quê | O aluno responde? |
| --- | --- | --- |
| `explain` | Explicação, contexto, curiosidade que alivia a carga | Não |
| `model` | Professor apresenta uma palavra ou som; aluno repete | Sim, avaliado só pela pronúncia |
| `elicit` | Aluno constrói a frase. `mode`: `build` (construir), `derive` (aplicar regra a algo novo), `transform` (mudar registro, pergunta, ênfase), `recall` (relembrar sem dica), `method` (resposta em português sobre o raciocínio) | Sim, avaliado pelo sentido, gramática e pronúncia |
| `cue` | Instrução sobre como participar: "solte a frase", "uma parte de cada vez", "não de memória" | Não |

Campos comuns a todos os passos:

- **`say`**: lista de segmentos `{pt: ...}` ou `{ja: ..., slow: true}`. Cada segmento vira um arquivo de áudio.
- **`load`**: carga cognitiva de 1 a 5, como o autor a imagina para um aluno que está acompanhando.
- **`purpose`**: o que o passo faz pelo método: `introduce`, `import`, `reframe`, `weave`, `mask-repetition`, `cue`, `preventive-correction`, `consciousness`, `reset-load`, `friction`. Obriga o gerador a justificar cada passo, como o manual pede ("qual a razão de ser de cada fala?").
- **`info`** (só em `explain`): essencial, apoio ou curiosidade. O áudio pode usar um tom diferente para curiosidades, como o professor faz.

## O item de pergunta em detalhe

O `elicit` carrega quase toda a inteligência do método: em que situação a frase é dita, como montá-la por partes, que erros esperar e por quê, e como responder a cada um. O exemplo abaixo usa o momento mais difícil da aula-teste (faixa 4), em que o aluno junta tudo de uma vez e sai uma "salada".

```yaml
- id: s42
  type: elicit
  mode: build
  concepts: {new: [], uses: [dareka, dokoka, to-with, itta, informal]}
  load: 4
  focus: [order, to-with]            # corrigido diretamente; o resto, só indireto
  register: informal                 # formal | informal
  context: "Você conta a um amigo o que sua irmã fez ontem."
  prompt:
    - pt: "Ela foi a algum lugar com alguém."
  literal: "com alguém, a algum lugar, foi"   # tradução literal, opcional
  scaffold:                          # um pensamento por vez
    - prompt: [{pt: "Primeiro só: com alguém."}]
      expect: ["だれかと"]
    - prompt: [{pt: "Agora: a algum lugar."}]
      expect: ["どこか([に|へ])"]
    - prompt: [{pt: "Por último: foi."}]
      expect: ["いった"]
  expect:
    - "だれかと どこか([に|へ]) いった"
  accept_with_note:
    - form: "だれかと どこか([に|へ]) いきました"
      note: "Certo, mas formal. Com um amigo, いった."
  known_errors:
    - heard: ["どこかと だれか いった"]
      diagnosis: salad               # peças certas fora do lugar: montou tudo de uma vez
      respond: scaffold
      say: [{pt: "As peças estão todas aí, só fora do lugar. Vamos uma de cada vez."}]
    - heard: ["だれと どこ いった"]
      diagnosis: "usou だれ (quem) no lugar de だれか (alguém)"
      respond: hint
      say: [{pt: "だれ é 'quem'. 'Alguém' é a resposta que não responde: だれ mais か."}]
  hints:                             # da mais leve à mais forte
    - pt: "O verbo fica no fim."
    - pt: "'Alguém' é だれか; 'algum lugar' é どこか."
  feedback:
    echo: true                       # sempre toca a forma certa
    affirm:                          # o app escolhe uma, sem repetir a última usada
      - pt: "Isso: com alguém, a algum lugar, foi."
      - pt: "Boa, uma ideia de cada vez."
  after:
    - type: cue
      say: [{pt: "Agora solte essa frase. Não guarde nada."}]
```

| Campo | O que é |
| --- | --- |
| `concepts.new` / `uses` | O que a pergunta introduz (no máximo um) e o que ela usa (tudo já ensinado) |
| `context`, `register`, `emphasis` | A situação que decide a frase. Em japonês isso muda a resposta: です ou não, は ou が, よ ou nada |
| `literal` | Tradução literal na ordem japonesa. O manual a usa no lugar de explicar "sujeito, objeto, verbo" |
| `scaffold` | A frase quebrada em passos, cada um com sua resposta. Usado quando o aluno trava ou faz salada |
| `expect` | Respostas certas em kana. `( )` marca o opcional e `[a\|b]` as alternativas; espaços são ignorados |
| `accept_with_note` | Certo, mas com uma nota (registro, nuance, pronúncia) |
| `known_errors` | Erro previsto: o que se ouve, o diagnóstico e a resposta (`hint`, `reask`, `scaffold`, `explain` ou `indirect`) |
| `focus` | O que esta pergunta está treinando. Erros fora do foco são corrigidos só de forma indireta, pelo eco |
| `feedback.affirm` | Várias formulações do mesmo reforço, para mascarar a repetição |
| `after` | Passos que vêm logo depois, como um `cue` para soltar a frase |

No modo `method`, a resposta é em português: `answer_lang: pt` e `expect_meaning` com o sentido esperado no lugar de `expect`.

## Regras

Parte do método dá para conferir por código; parte só um leitor atento julga. As duas listas vão no prompt do gerador; só a primeira roda no validador. Os números são pontos de partida, para ajustar depois de testar.

**O validador confere:**

1. **Schema.** O arquivo segue `roteiro.schema.json`.
2. **Nada antes da hora.** Todo id em `uses` foi introduzido num passo anterior ou numa lição anterior.
3. **Um novo por vez.** No máximo um conceito em `concepts.new`, e todo conceito de `introduces` aparece como novo em algum passo.
4. **Introduzido é usado.** Cada conceito novo de gramática, vocabulário ou som aparece em pelo menos dois `elicit` depois de introduzido. Notas culturais ficam de fora.
5. **Sem repetição seca.** Duas perguntas seguidas não têm a mesma resposta, a menos que esse seja o ponto (a segunda marcada com `consciousness` ou `reframe`, como "é bom" e "eles são bons", ambas いいです).
6. **Contorno.** No máximo três passos seguidos com `load` 4 ou mais; depois de um pico, um passo com `load` 2 ou menos em até três passos.
7. **Explicação com exemplo.** Um `explain` essencial que introduz conceito é seguido, em até dois passos, por um `model` ou `elicit` que o usa.
8. **Fala curta.** Até 40 palavras por segmento em português e 120 por `explain`.
9. **Feedback.** Todo `elicit` tem `echo: true` e pelo menos duas formulações em `affirm`.
10. **Respostas em kana.** `expect` só tem kana, espaços e os símbolos `( ) [ | ]`.
11. **Registro explícito.** Todo `elicit` em japonês tem `register`.
12. **Frase longa tem andaime.** `load` 4 ou mais, ou três blocos ou mais na resposta, exige `scaffold`.
13. **Hipóteses.** Aviso (não erro) quando a lição usa conceito com `status: hypothesis`.
14. **Tecer entre lições.** No curso inteiro, cada conceito introduzido volta em `reviews` de alguma lição posterior.

**O gerador e o revisor aplicam:**

- **Comece recuperando algo de antes**, sem cara de revisão, como a aula-teste faz ("Como era *comer*?").
- **Não descreva o que o português faz igual.** Aponte que o aluno já faz ("você já tira o 'eu' em português") e gaste a explicação no que é diferente.
- **Contexto antes da frase** sempre que a escolha depende dele: formal ou informal, は ou が, よ ou nada.
- **Prefira poucas ideias que valham para muito**: uma ideia central que cada frase nova reconfirma.
- **Sem mnemônicos inventados.** Só ligações verdadeiras, e só quando ensinam algo além da palavra.
- **Atrito de propósito**, principalmente no começo: perguntas que obrigam a parar e pensar, para o aluno não seguir no automático.
- **Instrução vem com exemplo**, e varia de formulação ("tire o です", "sem a forma") para o aluno guardar a ação, não as palavras.
- **Nas primeiras lições, ensine a participar**: pausar, pensar devagar, falar em voz alta, soltar a frase, pedir a palavra esquecida em vez de travar.
- **A ordem segue a estrutura, não a frequência.** Cumprimentos e números entram quando servem a algo, como こんにちは para ensinar は e この na faixa 8.

## Como o app usa cada campo

O roteiro decide o máximo possível antes da aula, para a IA só entrar quando o aluno faz algo que ninguém previu. Erros previstos são reconhecidos por comparação local, sem chamada de avaliação.

| Situação | O que o app faz |
| --- | --- |
| `explain`, `cue` | Toca `say` e segue |
| `model` | Toca, grava, transcreve e compara com `expect`. Se não bater, toca o modelo de novo uma vez e segue, sem avaliação |
| `elicit`, primeira tentativa | Transcreve (chamada 1) e compara, nesta ordem: `expect` (certo), `accept_with_note` (certo com nota), `known_errors` (erro previsto). Só se nada bater chama a avaliação (chamada 2) |
| Chamada 2 | Recebe `prompt`, `context`, `register`, `emphasis`, `focus`, o que já foi ensinado, `expect` e `known_errors` |
| Erro previsto | Executa o `respond` dele: `hint` (toca o `say` e dá nova tentativa), `scaffold` (percorre os passos, depois pede a frase inteira), `reask` ("pense de novo, não de memória"), `explain` (explica e dá nova tentativa), `indirect` (aceita e corrige só no eco) |
| Erro não previsto | Feedback da chamada 2 e a primeira dica de `hints`; se houver `scaffold`, ele vem antes da dica |
| Erro fora do `focus` e não bloqueante | Aceita; o eco da forma certa corrige |
| Nova tentativa | Transcreve e compara com `expect`. Certo: eco e segue. Errado: eco, repetição gravada, segue |
| Passos do `scaffold` | Cada passo é conferido só por comparação; quem erra um passo ouve a resposta dele e continua |
| Feedback | Sempre o eco (`echo`); uma frase de `affirm` diferente da última usada |
| `after` | Executa os passos listados logo depois do feedback |

## Japonês a partir do português

A aula-teste foi escrita para quem fala inglês, e o método é específico do par de línguas: várias coisas que ela precisa explicar, o português já entrega. Tudo abaixo entra no `curso.yaml` como `status: hypothesis` até passar por um nativo.

| O português ajuda | Como usar |
| --- | --- |
| Já omite o sujeito: "Sou o Lee", e até "É o Mario" ao telefone | Importar direto. O japonês só vai mais longe: omite quase tudo que o contexto dá |
| Pergunta só com a voz | Reenquadrar: o informal pergunta como o português (さむい?); o formal acrescenta o ponto de interrogação falado, か |
| O r entre vogais ("caro") já é o r japonês | O curso em inglês precisa de "entre r e l"; aqui basta apontar o som que o aluno já faz |
| Muita gente pronuncia "pneu" como "pineu" | O japonês faz o mesmo nos empréstimos (ビール, サンドイッチ); ajuda a reconhecer palavras em katakana |
| "Ti" e "di" pronunciados "tchi" e "dji" em boa parte do Brasil | Aproxima ち; conferir com nativo antes de usar |
| Empréstimos do português: パン (pão), ボタン (botão) | Poucos, mas verdadeiros; bons para abrir a conversa sobre katakana |

| O português atrapalha | Como tratar |
| --- | --- |
| Não distingue vogal longa de curta | Atenção explícita desde いい; o contraste ビール (cerveja) e ビル (prédio) da faixa 8 |
| Preposição vem antes ("com o amigo") | Reenquadrar partícula como algo que vem depois da palavra: ともだちと |
| Verbo no meio da frase | Tradução literal no `literal` e `scaffold` nas frases longas |

O que aproveitar da aula-teste:

- **A sequência das faixas 1 a 8** é uma boa base para o plano: です e か; informal tirando forma; よ; いった e と de citação; と de "com" e "e"; だれか, どこか, なにか; verbos em ます e em う; を opcional; は e が; この e おいしい.
- **Reenquadramentos para `terms`**: partículas como pontuação falada; informal é "menos forma"; formalidade como um espectro; が como は mais よ; palavra interrogativa sempre com が.
- **Erros reais para `known_errors`**: salada ao montar a frase inteira de uma vez; だれは no lugar de だれが; です e か em frase informal; さむいか informal mudando a nuance; は numa resposta direta a uma pergunta.
- **Cuidado:** o próprio autor publicou essa aula para receber correção de nativos. As afirmações dela sobre japonês também são hipóteses.
