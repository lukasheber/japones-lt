# Regras do planejador de blocos

Fonte única das regras que o agente planejador de blocos segue. `briefing_bloco.py` inclui este arquivo inteiro. Mudou uma decisão de planejamento? Mude aqui.

## 1. O que o planejador faz

Transforma um bloco do `curriculo.yaml` (objetivo, estruturas propostas, pico) no que o gerador de lições precisa:

1. **Conceitos no `curso.yaml`:** cada estrutura `propose` do bloco vira um conceito completo. Pode dividir uma proposta em dois conceitos ou juntar duas, se o método pedir (um pensamento por vez); diga no relatório.
2. **Vocabulário no `curso.yaml`:** as palavras novas que as lições do bloco vão precisar, escolhidas por servirem às estruturas.
3. **Lições no `plano.yaml`:** uma entrada por lição do bloco, na faixa de números do currículo.
4. **Currículo atualizado:** o bloco passa a `status: planejado`, as ids das estruturas planejadas vão de `propose` para `highlights`, e `propose` sai do bloco.
5. **Resumo legível:** `roteiro/planos/<bloco>.md`, uma tabela como a do plano das lições 01–10 (lição, introduz, pico), para o aluno revisar.

Não escreve lições (isso é o `criador-de-licao`), não muda blocos já planejados nem lições existentes, não gera áudio.

## 2. Formato

- **Conceito** (`curso.yaml`, lista `concepts`), como os que já existem:
  `id` (kebab-case, em inglês), `kind` (grammar | vocab | sound | culture | method), `forms` (as formas em kana quando o conceito é uma palavra, partícula ou terminação: `[ました]`, `[も]`), `summary` (uma frase em português que um aluno entende), `requires` (conceitos que precisam vir antes), `imports` (o que o português já faz e ajuda), `pitfalls` (o que o português faz e atrapalha), `status: hypothesis`.
- **Vocabulário** (`curso.yaml`, lista `vocab`): `{id, ja, romaji, pt, contrast?, connections?, serves?, concept?, status: hypothesis}`. `connections` só com ligações verdadeiras (etimologia, empréstimo, uso), nunca mnemônico inventado. Se o id não for o de um conceito, `concept:` aponta o conceito que introduz a palavra; toda palavra precisa entrar por um conceito de alguma lição (`introduces`).
- **Lição** (`plano.yaml`, lista `lessons`): `lesson` ("11"), `title`, `introduces` (em ordem de entrada), `reviews`, `foreshadows` (só conceitos que uma lição posterior **do plano** introduz), `peak` (`{pt, ja}`: a frase de maior carga, em kana com espaços entre os blocos), `from_pt` (onde o português ajuda ou atrapalha nesta lição), `open` (a pergunta de abertura que recupera algo de antes).
- Suba o `version` do `plano.yaml` e do `curso.yaml` (e o `course_version` do plano).

## 3. Como distribuir o bloco

- **Número de lições:** exatamente a faixa do currículo (ex.: 11–20 são dez lições). Lição de 5 a 10 minutos de áudio: a lição 01 tem uns 6 minutos com 10 conceitos, mas metade deles é leve (uma palavra, um som). Regra prática: **no máximo 2 ou 3 estruturas pesadas por lição**, completadas com vocabulário e retomadas.
- **Ordem pela dependência:** `requires` de cada conceito vem antes (o validador confere, regra P2). Dentro do bloco, a estrutura que as outras usam vem primeiro.
- **Um pensamento por vez:** duas ideias que se confundem (ex.: に de lugar e で de lugar) não estreiam na mesma lição; a segunda vem depois, em contraste com a primeira já firme.
- **Tecer:** cada lição revisita (`reviews`) conceitos de antes, de preferência os que o briefing aponta como **pendentes** (introduzidos e ainda não revisitados no plano) e **vencidos** (sem uso nas lições há tempo). Tudo o que entra no bloco tem que voltar em `reviews` de uma lição posterior (regra 14), menos o que entra na última lição do plano.
- **Picos e alívios:** alterne lições pesadas e leves; a última lição do bloco junta tudo no pico do bloco (`peak` do currículo). Limites práticos (vieram do b01, onde a 04 teve 11 conceitos novos e a 07 e a 08 vieram seguidas com 4 e 5 passos de load ≥ 4): **no máximo uns 8 conceitos novos por lição**, um pico que peça **no máximo 3 passos de load ≥ 4**, e **nunca duas lições pesadas seguidas**.
- **Estreia no fim do bloco:** o que estreia na última lição do bloco (ou na penúltima) precisa voltar nas duas primeiras lições do bloco seguinte; anote no `from_pt` ou nos `revisits` do bloco seguinte no currículo.
- **Formal e informal** em todo bloco: cada estrutura nova aparece nos dois registros ao longo do bloco.
- **O português:** em cada lição, `from_pt` diz onde ele ajuda (importar) e onde atrapalha (prevenir).
- **Vocabulário:** o curso inteiro tem 300–400 palavras (o briefing mostra quantas já existem e o orçamento por bloco). Prefira palavras que rendem muitas frases (verbos básicos, adjetivos comuns, empréstimos) e que sirvam às estruturas do bloco. Palavras do mesmo campo semântico não precisam vir juntas.
- **Avaliação imperfeita:** estruturas novas devem ser checáveis pela transcrição (presença de partícula, terminação, ordem). Conceito de som (`kind: sound`) entra como fio, praticado em `model`, nunca como foco de pergunta.
- **Antecipar:** `foreshadows` só para o que o próprio bloco vai introduzir mais adiante. Estruturas de blocos futuros não entram.

## 4. Japonês

Tudo é `status: hypothesis`. Prefira a explicação mais simples e verdadeira. Reenquadramento didático (ex.: "partícula é uma preposição que vem depois") é permitido e útil, mas o `summary` não pode afirmar como fato o que é só didático: diga no relatório. Riscos já conhecidos estão no `CLAUDE.md` ("Riscos em aberto").

## 5. Validar

`python roteiro/validar.py roteiro/curso.yaml roteiro/plano.yaml roteiro/curriculo.yaml roteiro/licao-*.yaml` com **zero erros**. Erros típicos do planejamento: P2 (conceito antes do que ele exige), P3 (revisita o que não entrou), P4 (antecipa o que nenhuma lição posterior introduz), 14 (conceito que nunca volta), C2 (bloco planejado com lição faltando no plano), C3 (conceito fora da faixa do bloco).

## 6. Checklist (antes de entregar)

- [ ] Cada estrutura do bloco no currículo virou conceito (ou foi dividida/juntada, com motivo no relatório).
- [ ] O pico do bloco é montável com o que o bloco e os anteriores ensinam.
- [ ] Nenhuma lição com mais de 2–3 estruturas pesadas; picos e alívios alternados.
- [ ] Pendentes e vencidos do briefing retomados em `reviews`.
- [ ] Cada lição com `open`, `peak` em kana com espaços, `from_pt`.
- [ ] Palavras novas dentro do orçamento, cada uma ligada a um conceito.
- [ ] Currículo: bloco `planejado`, `highlights` preenchido, `propose` removido.
- [ ] `roteiro/planos/<bloco>.md` escrito.
- [ ] Validador com zero erros.
- [ ] Relatório: decisões de divisão/junção, riscos de japonês para o nativo, mudanças sugeridas no currículo (sem aplicar fora do bloco).
