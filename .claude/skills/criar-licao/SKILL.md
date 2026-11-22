---
name: criar-licao
description: Cria a lição NN do curso de japonês (método Language Transfer) com o agente criador-de-licao e apresenta o resultado para revisão. Use com o número da lição, ex.: /criar-licao 02.
---

# Criar uma lição

Argumento: o número da lição (ex.: `02`). Sem número, use a primeira lição do `roteiro/plano.yaml` que ainda não tem arquivo `roteiro/licao-NN.yaml`.

1. Confira que a lição está no `roteiro/plano.yaml` e que `roteiro/licao-NN.yaml` ainda não existe. Se já existir, pergunte se é para reescrever (e então suba o `version`) antes de seguir.
2. Lance o agente `criador-de-licao` com a tarefa: "Escreva a lição NN seguindo o seu passo a passo." Ele roda o briefing (`python roteiro/briefing.py NN`), escreve o arquivo, valida e relata.
3. Quando ele terminar, confira você mesmo: rode o validador (`python roteiro/validar.py roteiro/curso.yaml roteiro/plano.yaml roteiro/licao-*.yaml`) e leia o arquivo. Procure, no mínimo: kanji ou romaji de palavra japonesa na fala do tutor, pergunta que não diz a tarefa inteira, conceito usado antes de ser ensinado, `focus` ou `known_errors` de som.
4. Apresente ao aluno: o resumo do agente, o resultado do validador, o que você achou na conferência e as hipóteses que precisam de nativo. O áudio só é gerado depois que o aluno aprovar o texto (`python app/tools/audio.py gerar`).
