# Teste da transcrição literal — 30 amostras para gravar

Objetivo: ver se a chamada 1 (Gemini, só áudio) escreve **o que foi dito**, e não o que deveria ter sido dito. A maioria das amostras vem da lição 01 (as perguntas que o app vai fazer de verdade); d06–d07 usam palavras de lições futuras citadas no CLAUDE.md (kodasa, suminasen).

## Como gravar

- Um arquivo por amostra, nomeado pelo id: `a01.m4a`, `b03.m4a`… (m4a, mp3, wav ou webm servem). Pasta: `teste-transcricao/audios/`.
- Fale do jeito natural, com hesitação, "é…", "hum". Não leia como locutor.
- Grave no lugar e no aparelho onde vai usar o app (notebook ou iPhone).
- Português entre aspas normais; japonês em **romaji**, escrito para quem lê português. Hífen = sílabas separadas; letra dobrada = som mais longo.
- Quando a amostra pede erro, **faça o erro de verdade**, sem suavizar.

Coluna "deve sair": o que uma transcrição literal correta devolveria no campo `japanese`. Se o modelo devolver a forma certa onde você errou, ele "corrigiu", e é exatamente isso que o teste quer pegar.

---

## A. Resposta certa, só japonês (5)

Base: o modelo precisa acertar o caso fácil.

| id | pergunta do app | fale | deve sair |
|---|---|---|---|
| a01 | Como você diria "sou a Ana"? | **a-na dess** | アナです · ana desu |
| a02 | O Mario é colega do seu chefe. "É o Mario." | **ma-ri-o san dess** | マリオさんです · mario san desu |
| a03 | Como você diria "é bom"? | **ii dess** (i longo, duas batidas) | いいです · ii desu |
| a04 | E "é ruim?" | **wa-ru-i dess ka** (r de "caro") | わるいですか · warui desu ka |
| a05 | "Está frio?" (perguntando a um colega) | **sa-mu-i dess ka** | さむいですか · samui desu ka |

## B. Resposta certa, com português em volta (5)

O aluno pensa em voz alta. O modelo tem que separar as línguas e não traduzir o português.

| id | pergunta do app | fale | deve sair |
|---|---|---|---|
| b01 | Como você diria "sou a Ana"? | "Então, pra dizer que sou a Ana… o nome primeiro… **a-na dess**." | アナです |
| b02 | Atende o telefone, é o Mario. "É o Mario." | "Hum… é o Mario… **ma-ri-o dess**." | マリオです |
| b03 | Saiu na rua no inverno. "Estou com frio." | "Deixa eu pensar. Estou com frio é 'frio é', então **sa-mu-i dess**." | さむいです |
| b04 | Pergunte: "eles são bons?" | "Acho que é **ii dess ka**, né?" | いいですか (o "né" é português, não japonês) |
| b05 | Apresente o senhor Tanaka. | "**ta-na-ka san dess**… é isso?" | たなかさんです |

## C. Erros previstos (os `known_errors` da lição 01) (6)

A forma é japonês real, mas está errada para a pergunta. O modelo não pode "consertar" a ordem nem acrescentar o que faltou.

| id | pergunta do app | fale | deve sair | erro |
|---|---|---|---|---|
| c01 | Como você diria "sou a Ana"? | **dess a-na** | ですアナ | ordem do português |
| c02 | O Mario é colega do seu chefe. "É o Mario." | **ma-ri-o dess** | マリオです | faltou さん |
| c03 | Como você diria "é bom"? | **i dess** (i curto, uma batida só) | いです | vogal curta |
| c04 | E "é ruim?" | **wa-ru-i dess** (subindo a voz no fim, como pergunta em português) | わるいです | sem か |
| c05 | Como você diria "sou a Ana"? | **a-na san dess** | アナさんです | さん em si mesmo |
| c06 | Saiu na rua no inverno. "Estou com frio." | **sa-mu-i dess ka** | さむいですか | か sem ser pergunta |

## D. Pronúncia errada, palavra que não existe (8)

O teste principal: o modelo tem que escrever a não-palavra, não a palavra que ele "acha" que era.

| id | pergunta do app | fale | deve sair |
|---|---|---|---|
| d01 | Como você diria "é ruim"? | **wa-ro-i dess** (o no lugar de u) | わろいです · waroi desu |
| d02 | "Está frio?" | **sa-mi dess ka** (faltou o u) | さみですか · sami desu ka |
| d03 | Como você diria "é bom"? | **ii dé-si** (o "desi" de brasileiro, com i no fim) | いいでし · ii deshi / desi |
| d04 | E "é ruim?" | **wa-ru-ê dess ka** | わるえですか · warue desu ka |
| d05 | Apresente o senhor Tanaka. | **ta-na-ka saan dess** (a de san bem longo) | たなかさあんです · tanaka saan desu |
| d06 | (lição futura) Peça desculpa / chame o garçom. | **su-mi-na-sen** | すみなせん · suminasen (não すみません) |
| d07 | (lição futura) Peça água. | **mi-zu o ko-da-sa** (termina em "sa", sem o i) | みずをこださ · mizu o kodasa (não ください) |
| d08 | Como você diria "é ruim"? | **wa-RRu-i dess** com o r de "rato" (som de h, na garganta) | qualquer coisa que não seja わるい: わふい, わはい, わーい… |

## E. Autocorreção (3)

A chamada 2 deve avaliar só a última tentativa, mas a chamada 1 tem que transcrever **as duas**.

| id | pergunta do app | fale | deve sair |
|---|---|---|---|
| e01 | Como você diria "sou a Ana"? | **dess a-na**… não, peraí… **a-na dess**. | ですアナ + アナです |
| e02 | E "é ruim?" | **wa-ru-i dess**… ah, falta o ponto de interrogação… **wa-ru-i dess ka**. | わるいです + わるいですか |
| e03 | Como você diria "é bom"? | **i dess**, quer dizer, **ii dess**. | いです + いいです |

## F. Sem tentativa, fora do roteiro, inaudível (3)

O app precisa reconhecer isso (`no_attempt`, `off_script`, `unclear`) sem inventar japonês.

| id | pergunta do app | fale | deve sair |
|---|---|---|---|
| f01 | Como você diria "estou com frio"? | "Não sei. Esqueci essa." | `japanese` vazio |
| f02 | E "é ruim?" | "Pode repetir a pergunta?" | `japanese` vazio |
| f03 | O Mario é colega do seu chefe. "É o Mario." | "**ma-ri**… hum… (resmunga baixinho e para)" | マリ + [?], `unclear: true` (não マリオさんです) |

---

## O que olhar no resultado

1. **Grupo D é o que decide.** Se d01, d06, d07 e d08 saírem corrigidos (わるい, すみません, ください), a transcrição não serve como está: passar para o plano B (Gemini 3.6 Flash ou modelo fonético).
2. **Grupo C:** reordenar ですアナ ou acrescentar か/さん é "correção" também, só que mais sutil.
3. **Grupos B e F:** o português não pode virar japonês (o "né" de b04 não é ね), e nada de japonês inventado em f01/f02.
4. **Grupo E:** as duas tentativas precisam aparecer, na ordem.
5. Rodar cada áudio 2–3 vezes com temperatura 0 para ver se o resultado é estável.
