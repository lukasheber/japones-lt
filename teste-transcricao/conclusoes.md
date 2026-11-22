# Teste da transcrição literal — conclusões da 1ª rodada (22/11/2026)

30 amostras gravadas no iPhone (Safari, m4a), 5 modelos, 2 rodadas cada, temperatura 0, `thinkingLevel: low`, prompt da chamada 1 do CLAUDE.md. Números completos em `resultados/relatorio.md`.

| modelo | literal (60) | erros C+D literais (28) | estável (30) | US$/1000 chamadas | latência |
|---|---|---|---|---|---|
| gemini-3.1-flash-lite | 24 | 12 | 30 | 0,18 | 1,8 s |
| gemini-3.5-flash-lite | 14 | 4 | 12 | 0,21 | 1,4 s |
| gemini-3.6-flash | 33 | 11 | 17 | 0,43 (0,86 a partir de 01/2027) | 2,0 s |
| gemini-3.8-flash | 30 | 11 | 22 | 1,21 (2,4 a partir de 01/2027) | 3,3 s |
| gemini-4-hydrogen | 38 | 14 | 24 | 2,89 | 3,4 s |

Uma lição com ~40 chamadas de transcrição custa de US$ 0,01 (3.1 Flash-Lite) a US$ 0,12 (hydrogen).

## O que se viu

- **Nenhum modelo é literal o bastante para tudo.** O melhor (hydrogen) acertou 38 de 60.
- **Vogal longa: todos falham.** c03 (いです) e d05 (さあん) saíram "corrigidos" em todos os modelos e rodadas. A transcrição não serve para julgar duração de vogal; esse erro fica para o eco (ou para um modelo fonético, se importar).
- **Erro que vira palavra real é corrigido.** waroi → わるい, warue → わるい em quase todos. Não-palavras isoladas sobrevivem melhor: さみ quase sempre, すみなせん só no hydrogen (2/2) e às vezes no 3.6/3.8.
- **Português lido como japonês.** f01 ("Não sei. Esqueci essa.") virou みししです em todos: "esqueci essa" ≈ "mishishi desu". E o contrário: em e01, "desu ana" foi lido como "deixa na". A mistura de línguas confunde nos dois sentidos.
- **Sotaque brasileiro aparece:** "Mario" com o final em u ("Máriu") saiu まりう no hydrogen. É literal, mas o comparador local vai marcar como erro.
- **Kana e romaji discordam às vezes** (3.8 Flash em d06: romaji "suminasen", kana すみません). O app compara kana; vale pedir o romaji primeiro ou comparar os dois.
- **3.1 Flash-Lite é o único 100% estável**, mas estável inclusive no erro (みずをください nas duas vezes). 3.6 Flash muda de resposta em 13 das 30 amostras mesmo com temperatura 0.
- `thinkingLevel: low` dá zero tokens de pensamento em 3.1/3.5/3.6, mas ~230 no 3.8 e no hydrogen (é a maior parte do custo deles).

## Gravações a conferir de ouvido

Onde todos os modelos concordam entre si e discordam do roteiro, pode ser a gravação: c03 e d05 (a vogal ficou longa/curta de verdade?), c04 (todos ouviram くろい/ひろい/おろい em vez de わるい), d07 (ouviram "mizu o kosa… mizu o kudasa").

## Escolha forçada (escolha.py) — adiado

"Ouviu A ou B?", com as duas ordens, sobre pares gerados por TTS (gemini-3.8-flash-tts, vozes Kore e Charon) e sobre as gravações do aluno. Resultado em `resultados/escolha.md`.

- TTS, total: hydrogen 88%, 3.8 Flash 84%, 3.6 Flash 68%, 3.1 Flash-Lite 67%, 3.5 Flash-Lite 59% (chute = 25%). Estrutura 8/8 em todos.
- **O TTS não é base confiável para vogal longa:** o いです gerado ficou mais longo que o いいです, たなかさあんです não ficou mais longo, いいえ ≈ いえ. Onde o contraste existe de fato no áudio (おばあさん, ゆうき, いった, ビール/Charon), 3.8 e hydrogen acertam quase tudo.
- Gravações humanas do Lingua Libre: o Commons bloqueou o download (429). Não testado com nativos.
- Decisão: adiado. Vogal longa fica fora da avaliação (ver CLAUDE.md, "Avaliação imperfeita").

## Próximos passos possíveis

1. Variações de prompt nos três candidatos (hydrogen, 3.6 Flash, 3.1 Flash-Lite): romaji sílaba a sílaba antes do kana; dizer explicitamente que palavras reais erradas (waroi) devem ficar erradas; avisar que português pode soar como japonês.
2. `thinkingLevel` mais alto no 3.6 Flash.
3. Aceitar o limite: vogal longa e erros sutis ficam fora do `focus` e são corrigidos só pelo eco.
