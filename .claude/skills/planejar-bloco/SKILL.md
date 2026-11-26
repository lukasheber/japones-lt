---
name: planejar-bloco
description: Planeja um bloco do curso de japonês com o agente planejador-de-bloco (estruturas do currículo viram conceitos e lições no plano), revisa o plano com o revisor-de-curso e apresenta para aprovação. Use com o id do bloco, ex.: /planejar-bloco b02.
---

# Planejar um bloco

Argumento: o id do bloco (ex.: `b02`). Sem argumento: o primeiro bloco do `roteiro/curriculo.yaml` com `status: esboço`.

1. Lance o agente `planejador-de-bloco` com a tarefa: "Planeje o bloco bNN seguindo o seu passo a passo." Ele roda `python roteiro/briefing_bloco.py bNN`, escreve os conceitos, o vocabulário, as lições do plano e `roteiro/planos/bNN.md`, valida e relata.
2. Quando ele terminar, rode o validador (`python roteiro/validar.py roteiro/curso.yaml roteiro/plano.yaml roteiro/curriculo.yaml roteiro/licao-*.yaml`) e confira `git diff --stat`: só `curso.yaml`, `plano.yaml`, `curriculo.yaml` e `roteiro/planos/bNN.md` podem ter mudado, e conceitos ou lições já existentes não podem ter sido alterados (`git diff roteiro/plano.yaml roteiro/curso.yaml` mostra só acréscimos, mais o `version`).
3. Lance o agente `revisor-de-curso` com "Revise o plano do bloco bNN seguindo o seu roteiro." (segunda opinião sobre ordem, dependências e coerência com o curso).
4. Apresente ao aluno: o resumo legível (`roteiro/planos/bNN.md`), o resultado do validador, os pontos do revisor que bloqueiam ou devem ser corrigidos, os riscos de japonês e as sugestões para o currículo. Nada de lição é escrito antes de o aluno aprovar o plano; depois, `/criar-licao` lição por lição.
