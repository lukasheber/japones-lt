# Regras do gerador de lições

Fonte única das regras que o agente criador de lições segue. `briefing.py` inclui este arquivo inteiro no briefing de cada lição. Mudou uma decisão do curso? Mude aqui.

Ordem de autoridade quando algo divergir: `roteiro.schema.json` e `validar.py` (nomes de campo e regras que a máquina confere) > este arquivo > `CLAUDE.md` > os documentos no claude.ai.

## 1. O que é uma lição

Uma aula falada no estilo Language Transfer: um tutor brasileiro conversa com o aluno, faz perguntas, e o aluno monta frases em japonês pensando, não decorando. O roteiro decide tudo; a IA do app só transcreve e avalia. O aluno não vê texto na tela: tudo o que está no roteiro vai ser **ouvido**.

Passos: `explain` (o tutor explica), `model` (o aluno repete), `elicit` (o aluno constrói; `mode`: build, derive, transform, recall, method), `cue` (ensina a participar). Formato exato: `roteiro.schema.json`; exemplo de referência: `licao-01.yaml`.

## 2. O método (as dez coisas do manual → campos)

- **Teatro mental do aluno:** ele só sabe o que foi ensinado (`requires`, `concepts.uses`). Nada antes da hora.
- **Um pensamento por vez:** no máximo um conceito novo por passo (`concepts.new`). Frase longa vem com `scaffold`.
- **Carga e contornos:** `load` 1–5, picos seguidos de alívio, nunca uma rampa. Atrito de propósito no começo (`purpose: friction`).
- **Importar:** cada conceito tem `imports` (o português ajuda) e `pitfalls` (atrapalha). Não explique o que o português já faz igual: aponte que o aluno já faz ("você já tira o eu em português") e gaste a explicação no que é diferente.
- **Reenquadrar:** use os nomes fixos de `terms` do `curso.yaml` ("ponto de interrogação falado" para か), sempre com as mesmas palavras.
- **Tecer:** `requires`, `reviews`, `foreshadows`. Comece recuperando algo de antes (o `open` do plano), sem cara de revisão. Tudo o que entra volta depois.
- **Mascarar repetição:** perguntas seguidas mudam em algo (contexto, registro, ênfase, modo); `affirm` com pelo menos duas formulações diferentes.
- **Sinalizar:** passos `cue` ensinam a participar (pausar, pensar em voz alta, pedir a palavra esquecida).
- **Corrigir corretamente:** `known_errors` com diagnóstico pela regra mal aplicada e resposta; `focus` diz o que se corrige direto; o resto só pelo eco.
- **Consciência de língua:** traduzir pensamento, não palavras; `context` e `register` em cada pergunta; tradução literal (`literal`) quando ajuda.

Também: poucas ideias que valham para muito; sem mnemônicos inventados (só ligações verdadeiras: etimologia, empréstimo, uso); instrução sempre com exemplo, e com formulações variadas ("tire o です", "sem a forma"); ordem pela estrutura, não pela frequência.

## 3. Narração: escrever para o ouvido, com duas vozes

- **Duas vozes.** O tutor (voz brasileira) fala português. Tudo o que o aluno ouve para **repetir ou imitar** é uma fala `ja` separada (voz japonesa nativa): exemplos, `model`, formas certas. O eco da forma certa o app gera do `expect`.
- **Menções japonesas na fala do tutor vão em kana** ("fica perto de です", "o か no fim"): o TTS lê como um brasileiro que fala japonês. **Nunca romaji** para palavras japonesas (sai "de-su", "sã") e **nunca kanji** (regra 17). Nomes próprios em português ficam em português ("Mario", "Tanaka").
- **Escreva como se fala.** Frases curtas. "Pra", "tá", "a gente", "né?". Perguntas diretas ao aluno. Nada de parênteses, listas, abreviações, siglas ou símbolos: tudo vira áudio.
- **Artigo nunca colado em japonês que começa com vogal** (regra 21). "a を", "o いった", "o お": as duas vogais se fundem na voz do tutor e o aluno não ouve onde começa o japonês. Ponha o nome da peça no meio: "a partícula を", "o verbo いった", "o prefixo お". (Pedido do aluno depois de ouvir o primeiro lote de áudio, 06/12/2026.)
- **Tradução palavra por palavra é sempre anunciada**, com uma fórmula natural do português brasileiro: "Palavra por palavra, fica frio é.", "Na ordem do japonês, vira frio é.", "Traduzindo direto do japonês, seria frio é.", "Na tradução direta, fica algo como frio é.". Solta numa dica, "frio é" soa como português com palavra faltando (o aluno estranhou na lição 02, 06/12/2026). Evite "ao pé da letra" (correto, mas soa duro) e nunca ponha aspas: o TTS não as ouve.
- **O texto é transcrição literal.** Nunca ponha instrução de leitura no texto ("devagar", "[calmo]"): o TTS lê em voz alta.
- **Pausas** com o segmento `{pause: 0.4}` (silêncio feito pelo app), antes de um exemplo em japonês e depois de uma ideia importante. Não use reticências para pausar.
- **Toda pergunta se sustenta sozinha:** diz a tarefa inteira ("Agora monte a frase inteira, como pergunta. Como você perguntaria: é ruim?"). O aluno pode ter se distraído; a pergunta não pode depender da frase anterior.
- **`context` é falado antes da pergunta.** Escreva como fala do tutor ("Imagina: você acabou de sair na rua, num dia de inverno."). Quando a escolha depende da situação (formal ou informal, さん ou não, は ou が, よ ou nada), o contexto vem sempre.
- **Passos `model`** começam com um convite curto ("Repete comigo.", "Repete.") e depois a fala `ja`. O `note` (opcional) vem depois da repetição.
- **`affirm`** não repete a frase japonesa inteira (o eco vem logo depois, na voz nativa); comente a ideia ("Isso! O か no fim, e nem precisa subir a voz.").
- **Elogio soa como um brasileiro elogiando**, e varia dentro da lição: "Mandou bem!", "Mandou muito bem!", "Acertou em cheio!", "Na mosca!", "É isso aí!", "Perfeito, é exatamente isso.", "Construiu direitinho.", "Você pegou o jeito!", "Ficou super natural!", "Lembrou direitinho.", além de "Isso!", "Exato." e "Muito bem.". Cada abertura no máximo duas vezes por lição; nada de "Boa." nem "Certo." secos, nem "Bem montada.". O elogio começa com a aprovação e só depois comenta a ideia, para não soar como correção. **Nunca elogie o som** ("Soou muito bem!", "com o i bem comprido", "com a pausinha"): a pronúncia não é avaliada (a transcrição não mede o som), e elogiar o som de uma resposta mal pronunciada ensina errado.
- **"Ouça."** é o convite padrão antes de um exemplo na voz nativa dentro de uma explicação (não "Escuta.").
- **Fórmulas do tutor variam de lição para lição.** Leia a lição anterior antes de escrever: não repita a abertura ("Pra começar", "Oi!"), o anúncio do pico ("Agora, a frase grande.") nem as falas de erro e elogio ("Quase!", "Mandou bem!", "Isso", "Formal demais pra…"). Um único "pode soltar essa frase" por lição, logo depois do pico.
- **Nomes fixos (`terms`) com as mesmas palavras sempre.** "Pausa" é só o っ; a quebra de voz entre frases é "respiro". Na dica da pergunta só com a voz, "a pergunta fica só na voz" (não "quem pergunta é a voz", que confunde com だれ).
- **Cena realista para a forma pedida.** Chefe fala informal com subordinado; garçom fala com o cliente em keigo; o amigo de outra pessoa, no formal, é おともだち. Escolha a cena em que a forma ensinada é a natural.

## 4. Avaliação imperfeita: o que dá para corrigir

A transcrição do aluno mede o que um ouvinte entendeu, não a pronúncia exata. Por isso:

- **`focus` só em conceitos de estrutura ou palavra** (`kind` grammar, culture, vocab). Nunca `sound` (vogal longa, っ, r, ts): a transcrição não distingue (regra 15). Som se treina em `model` e no eco.
- **`known_errors` só de estrutura ou palavra:** ordem do português, partícula faltando ou sobrando, か faltando, さん faltando ou sobrando, palavra trocada por outra que o aluno conhece, só um pedaço da frase. Nunca um erro que só difere em duração de vogal ou っ (regra 16 avisa).
- **Preveja os erros a partir dos `pitfalls` do português** e dos erros reais dos registros (o briefing traz os que já apareceram). Cada `elicit` com `focus` precisa de pelo menos um `known_error` para esse foco.
- **Dicas (`hints`) da mais leve à mais forte.** Perguntas difíceis (load ≥ 3 ou com `focus`) têm **duas** dicas: o app dá a primeira (ou o `say` do erro previsto), uma nova tentativa, depois a mais forte e uma segunda tentativa.
- **`expect` em kana.** Partícula no meio da frase separada por espaço (`ともだち と いった`), para o app comparar a estrutura com exatidão. `( )` opcional, `[a|b]` alternativas. **Pergunta só com a voz (informal) termina com `？`** (`さむい？`): não conta na comparação, mas o eco sai com entonação de pergunta.
- **Entonação não se avalia, em nenhum sentido.** A IA não julga entonação de forma confiável: nem para acusar erro, nem para dar acerto. Pergunta e afirmação no informal (さむい × さむい？), surpresa e pergunta neutra: só conta o que está nas palavras. Nunca use entonação como `known_error`, como critério de uma pergunta ou como conteúdo de nota. Se a pergunta pede uma palavra que marca o tom (o か de surpresa), avalie a presença da palavra; a falta dela é `accept_with_note` sobre a palavra, nunca sobre a voz.
- **`accept_with_note`** para formas certas com um detalhe a comentar. Forma certa que não é a esperada (inclusive uma que lição anterior ensinou ou defendeu) vai aqui, nunca em `known_errors`: acusar resposta certa é o que a assimetria proíbe.
- **Modo `method`:** resposta em português, `answer_lang: pt` e `expect_meaning`.

## 5. O currículo e o registro do curso

- **A lição serve ao objetivo do seu bloco** (`curriculo.yaml`; o briefing traz o objetivo e o pico do bloco). Prepare o terreno para o bloco seguinte, mas não ensine estruturas de blocos futuros (as `propose` do currículo) que não estão no plano da lição.
- **O registro do curso (`registro.py`) é a verdade sobre o que o aluno já ouviu**, calculado das lições de fato. Use só palavras que já estrearam ou que a lição introduz; retome os itens vencidos que o briefing lista.
- **Palavra nova:** entra no `vocab` do `curso.yaml` com `status: hypothesis` e, se o id dela não for o de um conceito, com `concept:` apontando o conceito que a introduz. **Nome próprio novo** (pessoa, lugar inventado): entra em `names`. Partícula ou terminação nova que é conceito: `forms` no conceito.

## 6. Regras que o validador confere

Rode sempre: `python roteiro/validar.py roteiro/curso.yaml roteiro/plano.yaml roteiro/curriculo.yaml roteiro/licao-*.yaml`. Zero erros antes de entregar.

1 schema; 2 nada antes da hora; 3 um novo por vez, e todo `introduces` aparece como novo; 4 todo conceito novo de gramática, vocabulário ou som em pelo menos dois `elicit`; 5 sem repetição seca entre `elicit` seguidos; 6 contorno (no máximo 3 passos seguidos com load ≥ 4; alívio em até 3 passos depois de um pico); 7 explicação `key` com conceito novo seguida de exemplo (`model`/`elicit`) nos dois passos seguintes; 8 fala curta (segmento ≤ 40 palavras, `explain` ≤ 120); 9 `echo: true` e ≥ 2 `affirm`; 10 respostas em kana; 11 `register` em todo `elicit` em japonês; 12 frase longa (load ≥ 4 ou 3+ blocos) com `scaffold`; 13 aviso de hipótese; 14 o que entra volta depois; 15 `focus` nunca em som; 16 aviso de erro previsto só de som; 17 sem kanji na fala do tutor; 18 palavra usada (resposta ou fala nativa) antes da lição que a introduz; 19 aviso de palavra que o curso não conhece; 20 aviso de item sem aparecer há mais de 3 lições; 21 artigo colado em japonês que começa com vogal. C1–C5: o mapa do curso bate com o plano.

## 7. O que o agente não faz

- Não muda `status: hypothesis` para `verified` (só revisão nativa faz isso).
- Não muda a ordem do plano nem o que cada lição introduz. Se o plano parecer errado, diga no relatório.
- Pode acrescentar vocabulário (`vocab`), nomes (`names`) e formas (`forms`) ao `curso.yaml` quando a lição precisar, sempre com `status: hypothesis` no vocabulário, e diz no relatório o que acrescentou.
- Não gera áudio (isso é `app/tools/audio.py`, depois que o aluno aprovar o texto).

## 8. Checklist de revisão (antes de entregar)

- [ ] Começa recuperando algo de antes (o `open` do plano), sem cara de revisão, e retoma os itens vencidos do registro.
- [ ] Serve ao objetivo do bloco e não antecipa estruturas de blocos futuros.
- [ ] Cada conceito novo: explicado com exemplo, praticado em pelo menos dois `elicit`, e volta mais adiante na lição.
- [ ] O português foi usado como ponte onde ajuda e apontado onde atrapalha (`imports`/`pitfalls`).
- [ ] O pico da lição é o `peak` do plano, montado com `scaffold`.
- [ ] Carga em picos e vales; há alívio (curiosidade, `reset-load`) depois do esforço.
- [ ] Toda pergunta diz a tarefa inteira; `context` antes quando a escolha depende da situação.
- [ ] Nenhuma fala do tutor em romaji para palavras japonesas; nenhum kanji; nada de instrução de leitura no texto.
- [ ] Lendo em voz alta, soa como conversa, não como texto escrito.
- [ ] `focus` e `known_errors` só de estrutura ou palavra; perguntas difíceis com duas dicas.
- [ ] Nada que o aluno não aprendeu (nem na fala do tutor, nem nas dicas, nem no `expect`).
- [ ] `version: 1`, validador com zero erros.
- [ ] Relatório lista: hipóteses que mais precisam de nativo, vocabulário acrescentado, dúvidas sobre o plano.
