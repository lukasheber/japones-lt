# App de japonês (método Language Transfer)

App pessoal para aprender japonês a partir do português, com lições faladas no estilo Language Transfer: o roteiro decide tudo, e a IA só transcreve e avalia a resposta do aluno. Primeiro uma prova de conceito no navegador do Windows; depois o mesmo código no Safari do iPhone 12+ (sem app nativo, para não pagar a conta de desenvolvedor da Apple).

Este arquivo resume tudo o que foi decidido nas conversas de 21 e 22/11/2026. Os documentos completos estão no claude.ai (links no fim). Onde este arquivo e os documentos divergirem nos nomes de campo, valem `roteiro/roteiro.schema.json` e `roteiro/validar.py`.

## Estrutura

```
roteiro/
  curriculo.yaml        mapa do curso inteiro: objetivo, 10 blocos (~96 lições), estruturas por bloco, fios (rascunho)
  curso.yaml            panorama: conceitos, dependências, transferências do português, vocabulário
  plano.yaml            lições 01–10: o que cada uma introduz, revisita e antecipa
  licao-01.yaml         lição de referência para o gerador (passa no validador)
  regras-do-gerador.md  todas as regras de escrita de lição (fonte única; o briefing inclui inteiro)
  briefing.py           monta o briefing da lição NN para o agente criador de lições
  registro.py           registro do curso: o que cada lição usa de fato (palavras, estreia, vencidos); regras 18–20
  regras-do-planejador.md  regras para transformar um bloco do currículo em conceitos e lições do plano
  briefing_bloco.py     monta o briefing para planejar o bloco bNN
  planos/               resumo legível de cada bloco planejado (para o aluno revisar)
  revisoes/             relatórios do agente revisor-de-curso
  lotes/                relatórios de geração em lote (/gerar-lote)
  roteiro.schema.json   schema de curso, plano e lição
  validar.py            schema + regras do método
  requirements.txt      pyyaml, jsonschema
app/                    fase 1: lição jogável no celular, na rede local
  server.py             HTTPS na rede (8444) + HTTP só no PC (8445); serve public/, lições (YAML → JSON),
                        repassa as chamadas 1 e 2 ao Gemini, grava sessoes/<data>-<aluno>-licao-NN/session.jsonl + áudios;
                        vários alunos pelo nome (sem senha), progresso e comentários em usuarios/ (fora do git);
                        limite diário de chamadas à IA por aluno (--limite, padrão 1500)
  src/engine/           motor sem plataforma: types, ports (Player, Mic, AI, Log), match (comparação), engine
  src/web/              adaptadores do navegador (player, microfone + VAD por energia, servidor), tela
                        (nome, mapa do curso, lição com pausa, fim com nota) e sensei.ts (avatar SVG; a boca
                        mexe enquanto o áudio do tutor toca)
  public/               index.html, app.js (gerado por npm run build), audio/ (gerado pelo script)
  tools/audio.py        autoria do áudio: gerar | recortar | conferir | audicao; config em audio-config.json
  tools/alinhar.py      alinhamento forçado (faster-whisper) para cortar cada fala de um trecho
  tools/tts_lote.py     várias falas numa requisição (Interactions API, dois falantes)
  tools/lote_audio.py   áudio de todas as lições pendentes pelo Batch API: plano, envio, corte local, revisão
  audio-originais/      respostas do TTS inteiras, sem corte, + indice.json (onde cada fala está); fora do git
  test/                 vitest: comparação com transcrições reais e o motor com aluno falso
teste-transcricao/
  amostras.md           as 30 frases gravadas para o teste (+ amostras-extras.json)
  gravador/             servidor HTTPS + página para gravar pelo celular na rede local
  testar.py             chamada 1 em vários modelos Gemini; relatório em resultados/
  escolha.py            teste de escolha forçada (A ou B?); TTS em nativo/tts/
  conclusoes.md         o que o teste mostrou
referencias/
  Thinking-Method-Guidebook-1a-edicao.pdf   manual oficial do método (432 p.)
  Thinking-Method-Guidebook.txt             o mesmo, um parágrafo por linha (para grep)
  LT-japones-aula-teste-faixas-1-8.txt      aula-teste de japonês do LT (base inglês; legenda automática)
  LT-frances-intro-transcricao.pdf          transcrição oficial do Intro to French
```

No `Thinking-Method-Guidebook.txt`: parte 1 ("Ten Things") nas linhas 40–119, parte 2 (ensinar) 120–150, análises de cursos 151–423 (Turco, língua sem parentesco com o inglês, em 346–392), parte 4 (panoramas, escrita, nativos) 424–467.

Validar sempre depois de mexer em qualquer arquivo do roteiro:

```
pip install -r roteiro/requirements.txt
python roteiro/validar.py roteiro/curso.yaml roteiro/plano.yaml roteiro/curriculo.yaml roteiro/licao-*.yaml
```

Planejar um bloco: `/planejar-bloco bNN` (agente `.claude/agents/planejador-de-bloco.md`: estruturas do `curriculo.yaml` viram conceitos no `curso.yaml` e lições no `plano.yaml`, com resumo em `roteiro/planos/bNN.md`; o revisor revisa o plano; nada de lição antes de o aluno aprovar).

Revisar a coerência do curso: `/revisar-curso NN|bNN|curso` (agente `.claude/agents/revisor-de-curso.md`, só lê e escreve relatório em `roteiro/revisoes/`).

Corrigir uma lição: `/corrigir-licao NN` (o criador, em modo correção, aplica o relatório do revisor; valida; o revisor revisa de novo; até 2 rodadas; itens `[humano]` e perguntas ao nativo ficam para o aluno).

Gerar várias lições: `/gerar-lote NN-MM` (em ordem, uma por vez: criar → validar → revisar → corrigir; para o lote se uma lição continuar com item que bloqueia; relatório em `roteiro/lotes/`; áudio e commit só depois da aprovação do aluno).

Criar uma lição: `/criar-licao NN` (agente `.claude/agents/criador-de-licao.md`, que roda `python roteiro/briefing.py NN`, escreve `roteiro/licao-NN.yaml` e valida). O áudio só depois que o aluno aprovar o texto.

Áudio: **sempre guardar o original não cortado** (`app/audio-originais/`, com o índice dos cortes); as peças publicadas saem dele em **Opus** (`.webm`, preferido) e `.m4a` (reserva para navegador sem Opus) e podem ser refeitas com `audio.py recortar` sem gastar cota. O manifest guarda o nome sem extensão; o app escolhe o formato. O áudio da lição 01 ainda é o antigo (.m4a, sem índice): regenerar com `audio.py gerar`.

Repositório: https://github.com/lukasheber/japones-lt (privado). Fora do git: `.env`, originais do áudio (`app/audio-originais/`, ~1 GB), fala gerada na hora (`app/public/audio/live/`), sessões, alunos e gravações da voz do aluno. As peças publicadas das lições (`app/public/audio/`, ~22 MB) estão no git desde 06/12/2026.

Rodar o app (fase 1):

```
cd app && npm install && npm run build && npm test
python app/tools/audio.py gerar        # áudio das lições (Gemini TTS; limite por minuto, é lento)
python app/server.py                   # imprime o endereço https://<ip>:8444 para o celular
```

## O método, no que importa para o código

O manual descreve dez coisas; a spec transforma cada uma em campo ou regra:

- **Teatro mental do aluno:** o aluno só sabe o que foi ensinado. O validador barra uso antes da hora.
- **Um pensamento por vez:** no máximo um conceito novo por pergunta (`concepts.new`). Frase longa vem com `scaffold`.
- **Carga e contornos:** `load` de 1 a 5; picos seguidos de alívio, nunca uma rampa.
- **Importar:** cada conceito tem `imports` (o português ajuda) e `pitfalls` (atrapalha). Não se explica o que o português já faz igual.
- **Reenquadrar:** `terms` com nomes fixos ("ponto de interrogação falado" para か).
- **Tecer:** `requires`, `reviews`, `foreshadows`; tudo que entra volta depois.
- **Mascarar repetição:** várias formulações em `affirm`; perguntas seguidas mudam em algo.
- **Sinalizar:** passos `cue` ensinam a participar (pausar, pensar, soltar a frase).
- **Corrigir corretamente:** `known_errors` com diagnóstico e resposta; `focus` diz o que se corrige direto; o resto só pelo eco.
- **Consciência de língua:** traduzir pensamento, não palavras; `context` e `register` em cada pergunta.

Regras que só o gerador/revisor aplicam: começar recuperando algo de antes; contexto antes da frase quando a escolha depende dele; poucas ideias que valham para muito; sem mnemônicos inventados (só ligações verdadeiras); atrito de propósito no começo; instrução sempre com exemplo; ordem pela estrutura, não pela frequência.

## Formato do roteiro (resumo)

- Lição = passos de quatro tipos: `explain`, `model` (repetir), `elicit` (construir; `mode`: build, derive, transform, recall, method), `cue`.
- Segmentos de fala: `{pt: ...}` ou `{ja: ..., slow: true}`; cada um vira um arquivo de áudio.
- `expect` em kana. `( )` = opcional, `[a|b]` = alternativas, espaços ignorados. `expand()` em `validar.py` gera todas as formas.
- `accept_with_note` (certo, com nota), `known_errors` (`heard`, `diagnosis`, `respond`: hint | reask | scaffold | explain | indirect), `hints` (da mais leve à mais forte), `feedback.echo: true` sempre.
- Modo `method`: resposta em português, `answer_lang: pt` e `expect_meaning`.

## Fluxo de cada item (decidido)

1. Toca a pergunta (áudio pré-gerado).
2. Ouve a resposta (VAD ou botão "terminei"; turn-taking, sem interrupção no MVP).
3. Chamada 1: transcrição literal, só o áudio.
4. Compara local, nesta ordem: `expect` → certo; `accept_with_note` → certo com nota; `known_errors` → resposta prevista. Só se nada bater, chamada 2 (avaliação).
5. Feedback: frase curta + eco da forma certa, sempre.
6. Errou: dica (`hints[0]` ou o `say` do erro previsto; `scaffold` antes, se houver) e nova tentativa de memória. A nova tentativa só é transcrita e comparada com `expect`, sem avaliação.
7. Errou de novo: toca a forma certa e grava a repetição (sem IA). Próxima pergunta.

Erro fora do `focus` e não bloqueante: aceita, e o eco corrige. Pedido fora do roteiro ("repete a pergunta"): volta ao passo 1.

## Avaliação imperfeita (decidido em 22/11/2026, depois do teste da transcrição)

A transcrição mede o que um ouvinte entendeu, não o que foi pronunciado. Teste em `teste-transcricao/` (conclusões em `conclusoes.md`): erros de estrutura sobrevivem à transcrição quase sempre (か, さん, ordem: 10/10 no 3.1 Flash-Lite e no hydrogen, mesmo quando a palavra em volta é mal ouvida); vogal longa nunca sobrevive (いです vira いいです em todos os modelos); erro que vira palavra real é "corrigido" (waroi → わるい). Escolha forçada ("ouviu A ou B?") também não resolve vogal longa de forma confiável. Por isso:

- **Três tipos de checagem, pelo `kind` do conceito:** `grammar` e `culture` = estrutura (presença de か, さん, です, partículas, ordem): confiável, pode ser `focus` e ter correção direta. `vocab` = palavra: comparação tolerante (palavra parecida conta como certa, com eco). `sound` = som (vogal longa, っ, r, ts): nunca é avaliado nem pode ser `focus`; se treina em passos `model` e pelo eco.
- **Assimetria:** deixar passar um erro custa pouco (o eco corrige); acusar uma resposta certa custa a confiança do aluno. Pronúncia nunca é corrigida a partir da transcrição.
- **Passos `model`:** sem avaliação por IA. Depois da repetição, o app toca o áudio nativo e logo em seguida a gravação do aluno, lado a lado, para ele comparar.
- **Comparação por estrutura, não por texto exato:** as peças pedidas estão lá, na ordem, e a palavra principal está perto o bastante. まりうさんです conta como マリオさんです.
- **Palavra longe demais do esperado:** "Não peguei bem, mais uma vez?" (como um ouvinte, sem acusar), uma vez; depois eco e próxima.
- **`known_errors`:** só de estrutura ou palavra. Erro de som não volta da transcrição para ser comparado.
- **Comandos ("repete", "não sei", "dica"):** botões na tela, e também por voz, detectados localmente no `full_text` da chamada 1 (no teste, "Pode repetir a pergunta?" saiu certo em todos os modelos). Se a latência incomodar, reconhecimento de comandos no aparelho (ex.: Vosk em wasm com gramática restrita) rodando em paralelo à chamada 1.
- **Adiado:** modelo fonético ou alinhamento forçado para medir duração de vogal. Só se, depois de uma semana de uso, fizer falta corrigir a pronúncia da palavra-foco.

## As duas chamadas à IA

Separadas de propósito: se o modelo souber que a resposta esperada é "kudasai", tende a ouvir "kudasai". Temperatura 0, saída JSON.

Chamada 1 (só áudio, sem a resposta esperada):

```
Transcreva exatamente o que foi dito neste áudio.
A fala mistura português e japonês; quem fala está aprendendo japonês e comete erros.
- Português: escreva normalmente.
- Japonês: escreva em kana e em romaji exatamente como foi pronunciado,
  mesmo que esteja errado ou não seja uma palavra real.
- Não corrija, não complete, não normalize. Trecho inaudível: [?].
Responda só com o JSON pedido.
```
→ `{"full_text": "...", "japanese": [{"kana": "みずをこださ", "romaji": "mizu o kodasa"}], "unclear": false}`

Chamada 2 (só texto): recebe `prompt`, `context`, `register`, `emphasis`, `focus`, o que já foi ensinado, `expect`, `known_errors` e o JSON da chamada 1. Avalia só a última tentativa (autocorreção não conta contra), aceita formas equivalentes, explica o erro pela regra mal aplicada, separa o que bloqueia do que é nota, feedback em até duas frases em português.
→ `{"verdict": "correct|correct_with_note|wrong|no_attempt|off_script", "attempt": "...", "errors": [{"kind": "pronunciation|rule|vocabulary|particle|order", "said": "...", "expected": "...", "rule": null, "blocking": true, "note_pt": "..."}], "feedback_pt": "..."}`

## Arquitetura e tecnologia (decidido)

- **PoC no navegador** (Edge/Chrome no Windows), mesmo código no Safari do iPhone. Rodar numa aba do Safari, não como app de tela inicial: apps de tela inicial perdem o microfone ao bloquear a tela e têm bugs de permissão.
- **Núcleo em TypeScript:** motor da lição como máquina de estados que não conhece a plataforma. Quatro interfaces: Player, Microfone + VAD, IA, Registro.
- **Player:** Web Audio tocando arquivos pré-gerados.
- **Microfone + VAD:** getUserMedia com `echoCancellation`; Silero VAD em wasm (onnxruntime-web); botão "terminei". Abrir o microfone só no turno do aluno (há relato de áudio degradado no iOS com o microfone aberto). Silêncio para encerrar precisa ser longo: o aluno pensa em voz alta ("Então para pedir eu digo...").
- **IA:** Gemini 3.1 Flash-Lite nas duas chamadas (US$ 0,25/M tokens de texto, 0,50 de áudio, 1,50 de saída, preço de 21/11/2026). No teste da transcrição foi o mais barato (US$ 0,18 por mil chamadas), o único 100% estável entre rodadas e acertou toda a estrutura; ponto fraco: às vezes troca ou perde a palavra principal. Alternativas medidas: 3.6 Flash (US$ 0,43/mil, dobra em 01/2027) e 4 hydrogen (o mais literal, US$ 2,89/mil). Reavaliar com os registros de uso real. Free tier de cerca de 500 requisições/dia (fonte de terceiros; conferir), mas usa os dados para treino. Plano B se a transcrição "corrigir" erros: Gemini 3.6 Flash, ou um modelo fonético (wav2vec2 espeak) num servidor.
- **Não usar** gpt-4o-mini-transcribe nem whisper-1: descontinuados em 26/08/2026, saem da API em 26/02/2027. Transcritores dedicados tendem a limpar o erro, que é justamente o que se quer ver.
- **Chave da API:** no Windows, chamada direta durante o teste; no iPhone, por um proxy (Cloudflare Worker, plano gratuito).
- **TTS do roteiro (decidido em 22/11/2026, depois de pilotos ouvidos pelo aluno):** `gemini-3.8-flash-lite-tts` pela Interactions API (`POST /v1beta/interactions`), dois falantes numa requisição (Tutor = Charon, Nativa = Kore, em `generation_config.speech_config.speakers`), **sem estilo** (a documentação manda testar vazio primeiro; com estilo soou pior), várias falas por requisição (um trecho da lição) e corte por alinhamento forçado (`app/tools/alinhar.py`, faster-whisper "small" no PC). Preço: US$ 6/M tokens de áudio (≈ US$ 0,0015 por 10 s) até 31/12/2026, o dobro depois; uma lição ≈ US$ 0,05. Limite: 100 requisições/dia por modelo, por isso as falas vão juntas. Comparados e descartados: 3.8 Flash (melhor, mas o Lite basta; US$ 9/M), 3.1 Flash TTS (bom, mas pulou uma frase e custa US$ 20/M). Fish Audio (22/11/2026, pilotos s03–s05 com vozes licenciadas): Drama 3 foi o mais limpo (menções em kana naturais, alinhamento 100%), mas custa US$ 50/M bytes (≈ US$ 0,26 por lição; promoção de US$ 10/M até 30/11); s2.1-pro (US$ 15/M, ≈ US$ 0,08 por lição) falou uma palavra que não estava no texto ("Japanese"), e o s2.1-pro-free (mesmo modelo, grátis) trocou a voz japonesa pela do tutor. Escolha final do aluno: Gemini 3.8 Flash-Lite. Chave do Fish em `.env` (`FISH_KEY`), se for preciso testar de novo. Texto é transcrição literal: nunca pôr instrução no texto (o modelo lê em voz alta). A tela não mostra o texto da lição: o app é um tutor falado.
- **TTS do roteiro, depois:** gerado uma vez por script de autoria, Google Chirp 3 HD (pausas, ritmo, pronúncia em IPA/X-SAMPA: bom para o japonês-alvo, que precisa de vogal longa e っ certas). Exige credenciais do Google Cloud (a chave do Gemini não serve) e billing ativo; 1 milhão de caracteres grátis por mês, depois US$ 30/M. Segmento `pt` com voz pt-BR, segmento `ja` com voz japonesa nativa. Arquivo nomeado pelo hash de texto + voz, para regenerar só o que mudou.
- **TTS do feedback improvisado:** vozes do sistema (speechSynthesis), separando trechos por escrita (kana/kanji → voz japonesa).
- **Registro:** uma pasta por sessão, `session.jsonl` (um evento por linha: `attempt`, `retry`, `repeat`) + áudios. Windows: pasta local; iPhone: IndexedDB com botão de exportar. O cabeçalho guarda a lição e a `version` do roteiro.
- **Testar sem microfone:** o motor deve aceitar áudios gravados no lugar do microfone.

## Japonês a partir do português

- **Ajuda:** omissão do sujeito ("Sou o Lee", "É o Mario"); pergunta só com a voz (= informal japonês); o r de "caro" já é o r japonês; "pineu" para "pneu" é a mesma vogal de apoio de ビール e サンドイッチ; presente com valor de futuro; "é que" das perguntas como ponte para が; "este" antes do nome (この); empréstimos パン e ボタン.
- **Atrapalha:** adjetivo depois do nome ("comida boa" → いい たべもの); preposição antes da palavra ("com o amigo" → ともだちと); verbo e objeto no meio; vogal longa sem valor distintivo (ビール/ビル).

## Riscos em aberto

- **Nada foi conferido por nativo.** Todo conceito do `curso.yaml` está `status: hypothesis`. Nunca mudar para `verified` sem revisão nativa. A aula-teste também é hipótese: o autor a publicou para receber correções.
- **Erro já achado na aula-teste:** o こん de こんにちは não é uma forma curta de この; é 今 ("este, atual", como em 今日 e 今晩). Já corrigido no `curso.yaml`.
- **は e が (lições 06–08):** "が = は + よ" é reenquadramento didático, não descrição padrão. Primeira coisa a levar a um nativo.
- **が como "mas" vindo do mesmo contraste:** hipótese; usar como ponte, não como fato histórico.
- **いいです para recusar:** pode ser lido como "sim, tudo bem" ou "não, obrigado"; a lição 01 precisa de contexto claro ou de um aviso.
- **だ informal não está no plano:** o gerador não pode produzir ビュッフェよ, ともだちよ etc. Candidato para a lição 11.
- **Revisão nativa** com situações, não com regras: "seu amigo diz que a comida está boa e você discorda; o que você diz?", não "é certo usar よ aqui?". Os campos `context` servem para isso.

## Escopo e roadmap (decidido em 22/11/2026)

**Escopo (redefinido em 22/11/2026):** um curso autocontido que ensina **como o japonês funciona**, independente do objetivo do aluno: do zero até a base para seguir sozinho. O aluno sai entendendo como os blocos de palavras se juntam e como o japonês se expressa, e consegue montar frases com naturalidade. Não é um curso de nível QECR (A1–B1): vocabulário amplo vem depois, de outros materiais e de prática. Tamanho de referência dos cursos oficiais do Language Transfer: 40 a 110 lições de 5 a 10 minutos de áudio. O mapa do curso inteiro fica em `roteiro/curriculo.yaml` (blocos de ~10 lições, cada um com um objetivo em termos de estrutura); o plano detalhado (`plano.yaml`) é feito bloco a bloco. Gerar lições é um processo (gerador + validador + uso + revisão), não trabalho manual.

**Ferramentas antes de lições:** primeiro a lição 01 jogável no celular, depois gerar mais. O formato ainda muda quando encontra a prática (o teste da transcrição já mudou a s14 da lição 01).

- **Fase 0 — feita.** Método, spec, validador, panorama e plano 01–10, lição 01, teste da transcrição, decisões de avaliação.
- **Fase 1 — lição 01 jogável no celular, na rede local.**
  1. Script de autoria do áudio: escolher vozes ouvindo; conferir vogal longa e っ (o TTS do Gemini fez いです mais longo que いいです); arquivos nomeados por hash de texto + voz.
  2. Motor em TypeScript (máquina de estados sem plataforma): ciclo de cada item, comparação por estrutura, comandos locais.
  3. Página no celular: player, microfone só no turno do aluno (VAD + "terminei"), botões de comando, passo `model` com nativo e aluno lado a lado.
  4. Servidor Python na rede local (cresce a partir do gravador): serve a página por HTTPS, repassa as chamadas ao Gemini (a chave fica no PC) e grava `session.jsonl` + áudios no disco. Substitui, nesta fase, o Cloudflare Worker e o IndexedDB.
- **Fase 2 — usar e ajustar.** Alguns dias com a lição 01; revisar registros; ajustar silêncio do VAD, dicas e feedback; erros reais viram `known_errors`; confirmar o modelo.
- **Fase 3 — lições.** Prompt do gerador (plano + spec + regras + lição 01 de exemplo); lição 02, usar, corrigir o formato se preciso; depois 03–10. Planejar o bloco 11–20 (だ informal entra aqui).
- **Fase 4 — revisão nativa.** Perguntas por situação (campos `context`); `hypothesis` → `verified`; は/が primeiro.
- **Fase 5 — fora de casa.** Site estático (Cloudflare Pages), Worker para a chave, registro em IndexedDB com exportar.

**Primeiro uso no iPhone (22/11/2026, sessão `app/sessoes/20261122-155003-licao-01`):** o fluxo funcionou e prendeu a atenção (nenhum botão usado); VAD bom no iPhone; chamada 1 ≈ 1,9 s, chamada 2 ≈ 1,8 s; 10 de 14 respostas decididas localmente; voz do tutor (Charon) aprovada. Problemas:
- s27: o Flash-Lite ouviu さみですか onde o aluno disse さむいですか; a chamada 2 acusou erro de vocabulário. Acusação falsa, o que a assimetria proíbe.
- s22: a pergunta não tinha áudio gerado e o fallback `speechSynthesis` ficou mudo no iPhone ("ouça" sem som). O feedback da chamada 2 também usa `speechSynthesis` e provavelmente não foi ouvido.
- Frases que misturam português e japonês soam estranhas e distraem: a voz em português pega sotaque japonês na frase inteira ("Isso: たなかさんです" com o "Isso" parecendo japonês).
- A dica do erro previsto em s09 não levou ao さん: testar uma segunda tentativa com uma dica mais forte (o aluno gostou da ideia).
- O roteiro precisa ser reescrito para narração e conversa, não prosa; e cada pergunta precisa se sustentar sozinha (s22 dependia da frase anterior).

**Duas vozes (decidido em 22/11/2026):**
- **Tutor:** voz brasileira, fala português sem sotaque japonês. Pode *mencionar* palavras japonesas nas explicações ("fica perto de です", "o です vai no fim"), **escritas em kana**: no modo de dois falantes do 3.8, o tutor pronuncia como um brasileiro que fala japonês ("dess", sem ler o u) e o resto da frase continua em português natural. Romaji sai lido à portuguesa ("de-su", "sã"): não usar. Essas menções nunca servem de modelo para repetir.
- **Voz japonesa nativa:** tudo o que o aluno ouve para repetir ou imitar (segmentos `ja`, `model`, eco, forma certa) é japonês com sotaque japonês, numa fala separada.
- **Regra do validador (17):** fala `pt` não pode ter kanji (leitura ambígua para o TTS); kana é permitido nas menções.

**Pendências de formato** (resolver na fase 1): `expect` com espaços como fronteira de palavra (わるい です か), para o motor separar peças de estrutura (comparação exata) de palavras (comparação tolerante); a lista de peças de estrutura fica no motor.

Decidido em 22/11/2026: se a nova tentativa falha e há uma dica mais forte (a do erro previsto, depois `hints[0]`, depois `hints[1]`), uma segunda tentativa com ela; depois, a forma certa. Por isso as perguntas difíceis devem ter duas dicas, da mais leve à mais forte.

Áudio (decidido em 26/11 e 05/12/2026): **só quando o aluno pedir, e em lote** (todas as lições sem áudio ou precisando de atualização). O foco agora é gerar as lições; áudio depois. `python app/tools/lote_audio.py plano|enviar|buscar|revisar|aprovar|rejeitar`: Gemini Batch API (metade do preço: US$ 3/M tokens de áudio até 31/12/2026, o dobro depois), **um único job com todas as requisições pendentes** (arquivo JSONL pela Files API); **áudio que já existe é aproveitado, nunca regerado** (inclusive o antigo em .m4a e peças aprovadas de pilotos); sobras pequenas de uma lição viajam na requisição da vizinha; `generateContent` com dois falantes (o Batch não aceita a Interactions API), **uma requisição por lição; se a estimativa pela contagem de palavras passar de 9 minutos, duas** (a saída do modelo para em 16.384 tokens, ~11 min). Uma tag `<long pause>` entre as falas. As pausas sozinhas não separam (há pausas dentro das falas tão longas quanto entre elas). **Corte guiado pelo texto (06/12/2026):** o faster-whisper ouve o original inteiro (guardado em `audio-originais/whisper/`), o texto de todas as falas é alinhado letra a letra com o que ele ouviu (alinhamento global, por causa de frases repetidas) e o corte é o silêncio mais longo entre o fim de uma fala e o começo da próxima, com 150 ms de margem; suspiro/respiração fraca nas pontas é cortado. **O modelo de voz às vezes pula falas** (no primeiro lote, 11 de 1847, em sequência) e o whisper às vezes entra em laço repetindo palavras: o primeiro cortador forçava um corte por fala e, quando faltava fala, cortava em pausas dentro das frases, deslocando as vizinhas em cascata (79 de 96 peças retidas rejeitadas pelo aluno). Fala que não está no áudio, ou que o whisper não confirma (fora japonês curto), fica faltando e vai no próximo envio. `lote_audio.py recortar` refaz os cortes sem API. Segunda revisão (06/12/2026): recorte limpo, 56 de 62 aprovados; com alerta, 6 de 36. Resultado do primeiro lote: 1807 de 1847 falas publicadas. Conferência local sem API; peça sinalizada não é publicada até o aluno ouvir: página `/revisar.html` (fala sozinha e com as vizinhas, aprovar/refazer, comentário; grava em `audio-originais/revisar/decisoes.json`), depois `lote_audio.py aplicar` (ou `aprovar`/`rejeitar` stems). Originais e `jobs.json` em `app/audio-originais/`. Em aberto: a documentação não diz se o lote conta no limite diário nem o limite de tokens na fila para o modelo. `audio.py gerar` (síncrono) continua existindo.

Perguntas em aberto: que vozes do Chirp 3 HD usar (ouvir antes)?

## Convenções

- Documentos e conteúdo das lições em português; nomes de campo e código em inglês; ids em kebab-case.
- `expect`, `heard` e `scaffold.expect` só em kana.
- Toda mudança em lição sobe o `version` dela.
- Rodar o validador antes de considerar qualquer lição pronta.

## Documentos no claude.ai

- App de japonês — como funciona (PoC): https://claude.ai/artifact/Xdbw4y8VUm1Jc4xqzdH2P6
- Spec do roteiro de lições: https://claude.ai/artifact/BoxpKEqZHoVfyCteYfc1Hw
- Plano do curso — lições 1 a 10: https://claude.ai/artifact/1iWPzudm1Mgpd7EzzBT61H
- Projeto "Japanese- Language transfer" no claude.ai: cópias de `roteiro/`.
