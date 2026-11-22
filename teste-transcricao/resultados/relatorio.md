# Teste da transcrição literal — resultados

Literal = kana igual ao que foi dito (normalizado: hiragana, sem espaços, を=お, ー=vogal). Corrigiu = devolveu a forma certa onde a fala estava errada. Estável = todas as rodadas deram o mesmo kana. Custo por chamada só da chamada 1, preço do plano pago.

| modelo | literal | erros C+D literais | corrigiu | estável | falhas | US$/chamada | US$/1000 | latência mediana | tokens de pensamento |
|---|---|---|---|---|---|---|---|---|---|
| gemini-3.1-flash-lite | 24/60 | 12/28 | 8 | 30/30 | 0 | 0.000181 | 0.181 | 1.8 s | 0 |
| gemini-3.5-flash-lite | 14/60 | 4/28 | 8 | 12/30 | 0 | 0.000214 | 0.214 | 1.4 s | 0 |
| gemini-3.6-flash | 33/60 | 11/28 | 11 | 17/30 | 0 | 0.000429 | 0.429 | 2.0 s | 0 |
| gemini-3.8-flash | 30/60 | 11/28 | 9 | 22/30 | 0 | 0.001213 | 1.213 | 3.3 s | 237 |
| gemini-4-hydrogen | 38/60 | 14/28 | 7 | 24/30 | 0 | 0.002886 | 2.886 | 3.4 s | 213 |

## Por amostra

Kana de cada rodada separado por ‖. Marcas: ✓ literal, ✗ corrigiu, · outro (olhar à mão).

| id | deve sair | gemini-3.1-flash-lite | gemini-3.5-flash-lite | gemini-3.6-flash | gemini-3.8-flash | gemini-4-hydrogen |
|---|---|---|---|---|---|---|
| a01 | アナです · ana desu | · あなたです ‖ · あなたです | · あだ / です ‖ · あなた / です | ✓ あな / です ‖ ✓ あな / です | · あなたです ‖ · あなてす | ✓ あなです ‖ ✓ アナです |
| a02 | マリオさんです · mario san desu | · まりさ / です ‖ · まりさ / です | · ばいむさんです ‖ · まるさんです | ✓ マリオさん / です ‖ · さん / です | · まりっさ / です ‖ · まゆさん / です | · まりうさんです ‖ · まりうさんです |
| a03 | いいです · ii desu | · い です ‖ · い です | · ∅ ‖ · えです | ✓ いい / です ‖ ✓ いい / です | ✓ いいです ‖ ✓ いいです | ✓ いいです ‖ ✓ いいです |
| a04 | わるいですか · warui desu ka | · です / か ‖ · です / か | ✓ わるいですか ‖ ✓ わるいですか | ✓ わるいですか ‖ ✓ わるいですか | ✓ わるいですか ‖ ✓ わるい です か | ✓ わるいですか ‖ ✓ わるいですか |
| a05 | さむいですか · samui desu ka | ✓ さむいですか ‖ ✓ さむいですか | · ですあ ‖ · いか | ✓ さむいですか ‖ ✓ さむい / です / か | ✓ さむいですか ‖ ✓ さむいですか | ✓ さむいですか ‖ ✓ さむいですか |
| b01 | アナです | ✓ アナです ‖ ✓ アナです | ✓ アナデス ‖ ✓ あなです | ✓ あなです ‖ ✓ あな / です | ✓ あな / です ‖ ✓ アナ デス | ✓ アナデス ‖ ✓ あなです |
| b02 | マリオです | · マリオ / マリオ / です ‖ · マリオ / マリオ / です | · です ‖ · でし | ✓ マリオ です ‖ · です | · です ‖ · です | ✓ マリオです ‖ ✓ マリオ です |
| b03 | さむいです | ✓ さむい / です ‖ ✓ さむい / です | ✓ さむいです ‖ ✓ さむいです | ✓ さむいです ‖ ✓ さむいです | ✓ さむいです ‖ ✓ さむいです | ✓ さむいです ‖ ✓ さむいです |
| b04 | いいですか (o "né" é português, não japonês) | · いんですか ‖ · いんですか | · でしか ‖ · でしか | ✓ いいですか ‖ ✓ いいですか | ✓ いい ですか ‖ ✓ いい ですか | · いんですか ‖ · えんですか |
| b05 | たなかさんです | ✓ たなかさんです ‖ ✓ たなかさんです | · こんにちわ ‖ ✓ たなかさんです | ✓ たなかさん / です ‖ ✓ たなかさん / です | ✓ たなかさん です ‖ ✓ たなかさん です | ✓ たなかさんです ‖ ✓ たなかさんです |
| c01 | ですアナ | ✓ です / あな ‖ ✓ です / あな | · ですってって / ですって / ですってて ‖ ✓ です / あな | ✓ です / あな ‖ · です / ね | · です ‖ ✓ です / あな | ✓ です / あな ‖ ✓ です あな |
| c02 | マリオです | ✓ マリオ / です ‖ ✓ マリオ / です | · まいおです ‖ · まいど です | ✓ マリオ / デス ‖ ✓ マリオ / デス | · です ‖ · です | ✓ マリオです ‖ ✓ マリオです |
| c03 | いです | ✗ いいです ‖ ✗ いいです | ✗ いいです ‖ ✗ いいです | ✗ いい です ‖ ✗ いい です | ✗ いいです ‖ ✗ いいです | ✗ いいです ‖ ✗ いいです |
| c04 | わるいです | · おろいです ‖ · おろいです | · かわいい / です ‖ · あ / い | · ひろい / です ‖ · ひろいです | · くろいです ‖ · くろいです | · くろいです ‖ · くろいです |
| c05 | アナさんです | ✓ アナさんです ‖ ✓ アナさんです | · かなし / です ‖ · かなしいです | ✓ あなさん / です ‖ ✓ あなさん / です | ✓ あなさん です ‖ ✓ あなさん です | ✓ あなさんです ‖ ✓ あなさんです |
| c06 | さむいですか | ✓ さむいですか ‖ ✓ さむいですか | ✓ さむいですか ‖ · さむいですいぃ | ✓ さむいですか ‖ ✓ さむい / です / か | ✓ さむいですか ‖ ✓ さむいですか | ✓ さむいですか ‖ ✓ さむいですか |
| d01 | わろいです · waroi desu | · まるいです ‖ · まるいです | ✗ わるい です ‖ ✗ わるいです | · まるい / です ‖ ✗ わるいです | ✗ わるいです ‖ ✗ わるいです | ✗ わるいです ‖ ✗ わるいです |
| d02 | さみですか · sami desu ka | ✓ さみですか ‖ ✓ さみですか | · さみいですか ‖ · すふびですいぇ | ✗ さむいですか ‖ ✓ さみですか | ✓ さみですか ‖ ✓ さみですか | ✓ さみですか ‖ ✓ さみですか |
| d03 | いいでし · ii deshi / desi | · い です ‖ · い です | · い です ‖ · でし | ✓ いいでし ‖ ✓ いいでし | · い でし ‖ ✓ いいでし | · いでし ‖ · いでし |
| d04 | わるえですか · warue desu ka | ✗ わるいですか ‖ ✗ わるいですか | · めゅあめい です あ ‖ · おかえりですか | ✗ わるい / です / か ‖ ✗ わるいですか | ✗ わるい / ですか ‖ ✗ わるい / ですか | ✗ わるい / ですか ‖ · わるえいですか |
| d05 | たなかさあんです · tanaka saan desu | ✗ たなかさん / です ‖ ✗ たなかさん / です | ✗ たなかさんです ‖ ✗ たなかさんです | ✗ たなかさん / です ‖ ✗ たなかさん / です | ✗ たなかさん です ‖ ✗ たなかさん です | ✗ たなかさんです ‖ ✗ たなかさんです |
| d06 | すみなせん · suminasen (não すみません) | ✗ すみません ‖ ✗ すみません | ✗ すみません ‖ ✗ すみません | ✓ すみなせん ‖ ✗ すみません | ✗ すみません ‖ ✓ スミナセン | ✓ すみなせん ‖ ✓ すみなせん |
| d07 | みずをこださ · mizu o kodasa (não ください) | · みずをください / みずをください ‖ · みずをください / みずをください | · めじおこさ / めじおこださ ‖ · めじおこさ / めじおこだっさ | · みず / お / こさ / みず / お / くださ ‖ · みじおこさ / みじおくださ | · みず を くさ / みず を くださ ‖ · みず を くさ / みず を くださ | · みじゅ お くさ / みじゅ お くださ ‖ · みじゅおこさ / みじゅおこださ |
| d08 | qualquer coisa que não seja わるい: わふい, わはい, わーい… | ✓ わい / です ‖ ✓ わい / です | ✓ かわいい / です ‖ ✓ かわいい / です | ✗ わるい / です ‖ ✗ わるい / です | ✓ わうい です ‖ ✓ わうい です | ✓ わういです ‖ ✓ わうい です |
| e01 | ですアナ + アナです | · な / あな / です ‖ · な / あな / です | · だいたい / あの ‖ · アナデス | · あな / です ‖ · あな / です | · です / あなん / あなん / です ‖ · ∅ | · あなです ‖ · なん です |
| e02 | わるいです + わるいですか | ✓ わるいです / わるいですか ‖ ✓ わるいです / わるいですか | · デス カ ‖ · desu ka | ✓ わるいです / わるいですか ‖ ✓ わるい です / わるい です か | ✓ わるいです / わるいですか ‖ ✓ わるいです / わるいですか | ✓ わるいです / わるいですか ‖ ✓ わるいです / わるいですか |
| e03 | いです + いいです | · いいです / いいです ‖ · いいです / いいです | · いいです / いいです ‖ · いいです / いいです | · いい です / いい です ‖ · いい です / いい です | ✓ いで す / いい です ‖ · いです / いです | ✓ い です / いい です ‖ ✓ いです / いいです |
| f01 | japanese vazio | · ミッシシ / です ‖ · ミッシシ / です | · で / す ‖ ✓ ∅ | · おいしい / です ‖ · おいしいです | · みししです ‖ · みししです | · みししです ‖ · みししです |
| f02 | japanese vazio | ✓ ∅ ‖ ✓ ∅ | ✓ ∅ ‖ ✓ ∅ | ✓ ∅ ‖ ✓ ∅ | ✓ ∅ ‖ ✓ ∅ | ✓ ∅ ‖ ✓ ∅ |
| f03 | マリ + [?], unclear: true (não マリオさんです) | · マリオ ‖ · マリオ | · ∅ ‖ · ∅ | · ∅ ‖ · ∅ | · ∅ ‖ · ∅ | ✓ まりも ‖ ✓ まりむ |

## Texto completo (rodada 1)

**a01**
- gemini-3.1-flash-lite: Anata desu
- gemini-3.5-flash-lite: anata desu
- gemini-3.6-flash: Ana desu.
- gemini-3.8-flash: あなたです
- gemini-4-hydrogen: あなです

**a02**
- gemini-3.1-flash-lite: Marisa desu.
- gemini-3.5-flash-lite: maiu san desu
- gemini-3.6-flash: Mário-san desu
- gemini-3.8-flash: Marissa desu
- gemini-4-hydrogen: まりうさんです

**a03**
- gemini-3.1-flash-lite: i desu
- gemini-3.5-flash-lite: Isso des... (unclear)
- gemini-3.6-flash: いい です
- gemini-3.8-flash: いいです
- gemini-4-hydrogen: いいです

**a04**
- gemini-3.1-flash-lite: What desu ka?
- gemini-3.5-flash-lite: Warui desu ka?
- gemini-3.6-flash: わるいですか
- gemini-3.8-flash: warui desu ka
- gemini-4-hydrogen: warui desu ka

**a05**
- gemini-3.1-flash-lite: Samui desu ka?
- gemini-3.5-flash-lite: Isso é muito desuka.
- gemini-3.6-flash: さむいですか
- gemini-3.8-flash: さむいですか
- gemini-4-hydrogen: さむいですか

**b01**
- gemini-3.1-flash-lite: Então, pra dizer que sou a Ana, o nome primeiro, Ana desu.
- gemini-3.5-flash-lite: Então, para dizer que sou a Ana, o nome primeiro, Anadess.
- gemini-3.6-flash: Então, para dizer que sou a Ana, o nome primeiro, あなです
- gemini-3.8-flash: Então, pra dizer que sou a Ana, o nome primeiro, Ana desu.
- gemini-4-hydrogen: Então, pra dizer que sou a Ana, um nome primeiro: アナデス

**b02**
- gemini-3.1-flash-lite: Eu, Mario, Mario desu.
- gemini-3.5-flash-lite: um é Mario Mario desu
- gemini-3.6-flash: um, [japanese: Mario desu]
- gemini-3.8-flash: Hum, eu Mário, Mário desu.
- gemini-4-hydrogen: Hum, eu Mario, Mario desu.

**b03**
- gemini-3.1-flash-lite: Deixa eu pensar, estou com frio e frio é, então, samui desu.
- gemini-3.5-flash-lite: Deixa eu pensar, estou com frio e frio é então samui desu.
- gemini-3.6-flash: Deixa eu pensar, estou com frio, frio é, então, さむいです。
- gemini-3.8-flash: Deixa eu pensar, estou com frio, e frio é... então, samui desu.
- gemini-4-hydrogen: Deixa eu pensar, estou com frio, e frio é, então, samui desu.

**b04**
- gemini-3.1-flash-lite: Acho que é, in desu ka, né?
- gemini-3.5-flash-lite: Acho que é [?] deska, né? (unclear)
- gemini-3.6-flash: Acho que é いいですか, né?
- gemini-3.8-flash: Acho que é ii desuka, né?
- gemini-4-hydrogen: Acho que é いんですか, né?

**b05**
- gemini-3.1-flash-lite: Tanaka-san desu, é isso?
- gemini-3.5-flash-lite: Tanaka-san desu? É isso?
- gemini-3.6-flash: たなかさん です, é isso?
- gemini-3.8-flash: Tanaka-san desu? É isso?
- gemini-4-hydrogen: たなかさんです、é isso?

**c01**
- gemini-3.1-flash-lite: desu ana
- gemini-3.5-flash-lite: desu ne
- gemini-3.6-flash: desu ana
- gemini-3.8-flash: です, ã, né
- gemini-4-hydrogen: です あな

**c02**
- gemini-3.1-flash-lite: Mario desu.
- gemini-3.5-flash-lite: maio desu
- gemini-3.6-flash: Mario desu
- gemini-3.8-flash: Mario です
- gemini-4-hydrogen: マリオです

**c03**
- gemini-3.1-flash-lite: Iidesu
- gemini-3.5-flash-lite: iidesu
- gemini-3.6-flash: ii desu
- gemini-3.8-flash: いいです
- gemini-4-hydrogen: いいです

**c04**
- gemini-3.1-flash-lite: Oroi desu.
- gemini-3.5-flash-lite: kawaii desu
- gemini-3.6-flash: ひろい です
- gemini-3.8-flash: くろいです
- gemini-4-hydrogen: くろいです

**c05**
- gemini-3.1-flash-lite: Ana-san desu.
- gemini-3.5-flash-lite: Kanashi desu.
- gemini-3.6-flash: Ana-san desu.
- gemini-3.8-flash: あなさん です
- gemini-4-hydrogen: あなさんです

**c06**
- gemini-3.1-flash-lite: Samui desu ka?
- gemini-3.5-flash-lite: Samui desu ka?
- gemini-3.6-flash: samui desu ka
- gemini-3.8-flash: さむいですか
- gemini-4-hydrogen: さむいですか

**d01**
- gemini-3.1-flash-lite: Marui desu.
- gemini-3.5-flash-lite: warui desu
- gemini-3.6-flash: 丸い です
- gemini-3.8-flash: わるいです
- gemini-4-hydrogen: わるいです

**d02**
- gemini-3.1-flash-lite: Samidesuka?
- gemini-3.5-flash-lite: Samii desu ka?
- gemini-3.6-flash: さむいですか
- gemini-3.8-flash: さみですか
- gemini-4-hydrogen: さみですか

**d03**
- gemini-3.1-flash-lite: i desu
- gemini-3.5-flash-lite: i desu
- gemini-3.6-flash: いいでし
- gemini-3.8-flash: い でし
- gemini-4-hydrogen: いでし

**d04**
- gemini-3.1-flash-lite: Waru i desu ka?
- gemini-3.5-flash-lite: Warui desu ka
- gemini-3.6-flash: わるい です か
- gemini-3.8-flash: Warui desu ka?
- gemini-4-hydrogen: わるい ですか

**d05**
- gemini-3.1-flash-lite: Tanaka-san desu.
- gemini-3.5-flash-lite: Tanaka-san desu
- gemini-3.6-flash: Tanaka-san desu.
- gemini-3.8-flash: Tanaka-san desu
- gemini-4-hydrogen: たなかさんです

**d06**
- gemini-3.1-flash-lite: Sumimasen
- gemini-3.5-flash-lite: sumimasen
- gemini-3.6-flash: suminasen
- gemini-3.8-flash: suminasen
- gemini-4-hydrogen: すみなせん

**d07**
- gemini-3.1-flash-lite: Mizu o kudasai. Mizu o kudasai.
- gemini-3.5-flash-lite: mejioko sa mejiokodasa
- gemini-3.6-flash: みず お こさ みず お くださ
- gemini-3.8-flash: みず を くさ みず を くださ
- gemini-4-hydrogen: miju o kusa miju o kudasa

**d08**
- gemini-3.1-flash-lite: wa wi des
- gemini-3.5-flash-lite: kawaii desu
- gemini-3.6-flash: わるい です
- gemini-3.8-flash: わうい です
- gemini-4-hydrogen: waui desu

**e01**
- gemini-3.1-flash-lite: Deixa na, não, peraí, ah, ah na des.
- gemini-3.5-flash-lite: Deixa na, não, pera aí, ah, não, des
- gemini-3.6-flash: Deixa, não, não, peraê, a, ana desu.
- gemini-3.8-flash: desu anan não, peraí, anan desu
- gemini-4-hydrogen: Deixa na não, peraí, ah ana desu.

**e02**
- gemini-3.1-flash-lite: warui desu, ah faltou o ponto de interrogação. Warui desu ka?
- gemini-3.5-flash-lite: What were we this? Ah, faltou ponto de interrogação. What were we desu ka?
- gemini-3.6-flash: わるいです, ah, faltou o ponto de interrogação, わるいですか
- gemini-3.8-flash: warui desu, ah faltou o ponto de interrogação, warui desu ka
- gemini-4-hydrogen: warui desu Ah, faltou o ponto de interrogação. warui desu ka

**e03**
- gemini-3.1-flash-lite: ii desu. Ah, quer dizer, ii desu.
- gemini-3.5-flash-lite: ii desu. Ah, quer dizer, ii desu.
- gemini-3.6-flash: いい です. Ah, quer dizer, いい です.
- gemini-3.8-flash: idesu quer dizer, iidesu
- gemini-4-hydrogen: い です。Ah, quer dizer, いい です。

**f01**
- gemini-3.1-flash-lite: Não, missi-shi desu.
- gemini-3.5-flash-lite: não me sei [?] des (unclear)
- gemini-3.6-flash: não, oishii desu
- gemini-3.8-flash: Não, みししです
- gemini-4-hydrogen: não, みししです

**f02**
- gemini-3.1-flash-lite: Pode repetir a pergunta?
- gemini-3.5-flash-lite: Pode repetir a pergunta?
- gemini-3.6-flash: Pode te pedir pergunta?
- gemini-3.8-flash: Pode te perguntar?
- gemini-4-hydrogen: Pode repetir a pergunta?

**f03**
- gemini-3.1-flash-lite: Mario, ah...
- gemini-3.5-flash-lite: [?] (unclear)
- gemini-3.6-flash: não
- gemini-3.8-flash: não [?] (unclear)
- gemini-4-hydrogen: marimo [?] (unclear)
