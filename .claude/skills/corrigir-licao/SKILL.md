---
name: corrigir-licao
description: Corrige uma lição do curso de japonês a partir do relatório do revisor-de-curso, num ciclo automático (corrigir → validar → revisar de novo, até 2 rodadas), e apresenta o que sobrou para o aluno decidir. Use com o número da lição, ex.: /corrigir-licao 02 (opcional: o caminho de um relatório).
---

# Corrigir uma lição

Argumentos: o número da lição (`02`) e, opcional, o caminho do relatório. Sem relatório: o mais recente de `roteiro/revisoes/NN-*.md`; se não houver nenhum, lance antes o `revisor-de-curso` ("Revise NN seguindo o seu roteiro.").

## Ciclo (no máximo 2 rodadas de correção)

1. **Leia a contagem** do relatório (linha `Contagem: bloqueia=N corrigir=M ...`) e conte, entre os itens B e C, os que **não** têm `[humano]`: são os corrigíveis.
2. Se não houver item corrigível, pare: a lição está pronta para o aluno.
3. Lance o `criador-de-licao` com: "Corrija a lição NN com o relatório <caminho>." (modo correção). Ele aplica, sobe o `version`, valida e relata o que aplicou e o que não aplicou.
4. Rode o validador (`python roteiro/validar.py roteiro/curso.yaml roteiro/plano.yaml roteiro/curriculo.yaml roteiro/licao-*.yaml`). Erro de validação depois da correção conta como item bloqueante na próxima rodada.
5. Confira o `git diff --stat`: só a lição, e no `plano.yaml` só `open`/`reviews`/`foreshadows` de lições sem arquivo. Se algo além disso mudou, desfaça essa parte (`git checkout -- <arquivo>`) e anote.
6. Lance o `revisor-de-curso` de novo ("Revise NN seguindo o seu roteiro."). Novo relatório, nova contagem. Volte ao passo 1 (até 2 rodadas).

## Ao final

Apresente ao aluno: as versões (v1 → vN), os itens aplicados em cada rodada, o que sobrou (`[humano]`, `[plano]` além do permitido, itens que resistiram a 2 rodadas), as mudanças no `plano.yaml` e as perguntas para o nativo. Se ainda houver item que bloqueia, diga claramente que a lição **não** está pronta. O áudio só depois da aprovação do aluno.
